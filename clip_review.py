"""Review rendered Shorts using FFmpeg and an optional local Ollama model."""

import base64
import http.client
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np

from clip_selection import file_revision, write_selection


MODEL = "qwen3-vl:2b-instruct"
REPORT_NAME = "CLIP_REVIEW.txt"
FRAME_WIDTH, FRAME_HEIGHT, SAMPLE_RATE = 72, 128, 2
EDITORIAL_TEXT_LIMIT = 220
EDITORIAL_FIELDS = ("hook", "pacing", "framing", "payoff")
REVIEW_SCHEMA = {
    "type": "object",
    "properties": {
        **{name: {"type": "integer", "minimum": 0, "maximum": 10} for name in EDITORIAL_FIELDS},
        "reason": {"type": "string", "maxLength": EDITORIAL_TEXT_LIMIT},
        "edit": {"anyOf": [{"type": "null"}, {"type": "string", "maxLength": EDITORIAL_TEXT_LIMIT}]},
    },
    "required": [*EDITORIAL_FIELDS, "reason", "edit"],
    "additionalProperties": False,
}


@dataclass
class TechnicalReview:
    score: int | None = None
    duration: float = 0
    flags: list = field(default_factory=list)
    frames: np.ndarray | None = None
    loudness: list = field(default_factory=list)
    picture_issues: list = field(default_factory=list)
    bad_opening_audio: float | None = None
    bad_true_peak: bool = False
    invalid_video: bool = False
    has_audio: bool = True
    vertical: bool = True


@dataclass
class ClipReview:
    filename: str
    cues: list
    technical: TechnicalReview
    verdict: str = "Needs an edit"
    reason: str = ""
    edit: str = ""
    hook: float | None = None
    payoff: float | None = None
    score: float = 0
    borderline: bool = False
    editorial: dict | None = None
    note: str = ""
    revision: dict | None = None


def _time(seconds):
    minutes, seconds = divmod(round(max(0, seconds), 1), 60)
    return f"{int(minutes):02d}:{seconds:04.1f}"


def _technical_review(ffmpeg, path):
    filters = (
        "[0:v:0]blackdetect=d=0.6,freezedetect=n=-55dB:d=2,split[check][sample];"
        f"[sample]fps={SAMPLE_RATE}:start_time=0,scale={FRAME_WIDTH}:{FRAME_HEIGHT}:flags=area,format=gray[gray]"
    )
    try:
        result = subprocess.run(
            [ffmpeg, "-hide_banner", "-nostdin", "-nostats", "-xerror", "-i", str(path),
             "-filter_complex", filters, "-map", "[check]", "-map", "0:a:0?",
             "-af", "silencedetect=n=-42dB:d=1.25,ebur128=peak=true",
             "-f", "null", os.devnull, "-map", "[gray]", "-c:v", "rawvideo", "-threads:v", "1",
             "-f", "rawvideo", "pipe:1"],
            capture_output=True, timeout=90,
        )
    except (OSError, subprocess.TimeoutExpired):
        return TechnicalReview(flags=["FFmpeg review could not finish."])
    if result.returncode:
        return TechnicalReview(flags=["FFmpeg could not validate video playback."], invalid_video=True)

    log = result.stderr.decode("utf-8", errors="replace")
    frame_count = len(result.stdout) // (FRAME_WIDTH * FRAME_HEIGHT)
    if not frame_count:
        return TechnicalReview(flags=["No video frames could be decoded."], invalid_video=True)
    frames = np.frombuffer(result.stdout, dtype=np.uint8, count=frame_count * FRAME_WIDTH * FRAME_HEIGHT)
    frames = frames.reshape(frame_count, FRAME_HEIGHT, FRAME_WIDTH)
    duration_match = re.search(r"Duration: (\d+):(\d+):(\d+(?:\.\d+)?)", log)
    duration = frame_count / SAMPLE_RATE
    if duration_match:
        hours, minutes, seconds = map(float, duration_match.groups())
        duration = hours * 3600 + minutes * 60 + seconds
    review = TechnicalReview(duration=duration, frames=frames)
    score = 100
    for label, pattern, cost in (
        ("Black screen", r"black_start:\s*([-\d.]+)\s+black_end:\s*([-\d.]+)", 15),
        ("Frozen video", r"freeze_start:\s*([-\d.]+)(?:[\s\S]*?freeze_end:\s*([-\d.]+))?", 12),
        ("Quiet or silent audio", r"silence_start:\s*([-\d.]+)(?:[\s\S]*?silence_end:\s*([-\d.]+))?", 8),
    ):
        for start, end in re.findall(pattern, log):
            first = float(start)
            last = float(end) if end else max(first, duration)
            review.flags.append(f"{label} at {_time(first)}–{_time(last)}.")
            score -= cost * (2 if first < 5 else 1)
            if label != "Quiet or silent audio":
                review.picture_issues.append((first, last))
            elif first < 0.75 and last >= 2:
                review.bad_opening_audio = last

    dimensions = re.search(r"Stream #0:\d+[^\r\n]*: Video:[^\r\n]*?\b(\d{2,5})x(\d{2,5})\b", log)
    if dimensions:
        width, height = map(int, dimensions.groups())
        review.vertical = abs(width / height - 9 / 16) <= 0.025
        if not review.vertical:
            review.flags.append(f"Frame is {width}×{height}. Shorts in this pipeline use 9:16.")
            score -= 15

    review.has_audio = bool(re.search(r"Stream #0:\d+[^\r\n]*: Audio:", log))
    if not review.has_audio:
        review.flags.append("Audio track missing.")
        score -= 30
    else:
        loudness = re.findall(r"\bI:\s*(-?[\d.]+) LUFS", log)
        peak = re.findall(r"\bPeak:\s*(-?[\d.]+) dBFS", log)
        review.loudness = [(float(t), float(level)) for t, level in
                           re.findall(r"\bt:\s*([\d.]+)\s+TARGET:.*?\bM:\s*(-?[\d.]+)", log)]
        if loudness and float(loudness[-1]) < -24:
            review.flags.append(f"Low integrated loudness ({loudness[-1]} LUFS).")
            score -= 8
        if peak and float(peak[-1]) > -0.5:
            review.flags.append(f"True peak near or above full scale ({peak[-1]} dBFS).")
            review.bad_true_peak = float(peak[-1]) >= 0.5
            score -= 8
    review.score = max(0, score)
    return review


def _activity(technical):
    pixels = technical.frames.astype(np.int16)
    changed = np.abs(np.diff(pixels, axis=0, prepend=pixels[:1])) >= 18
    motion = changed.mean(axis=(1, 2))
    left = changed[:, :, :8].mean(axis=(1, 2))
    right = changed[:, :, -8:].mean(axis=(1, 2))
    center = changed[:, :, 8:-8].mean(axis=(1, 2))
    edge_heavy = (np.maximum(left, right) >= 0.20) & (center < 0.045)
    # A single hard cut can change most pixels without showing sustained action.
    motion[motion > 0.7] *= 0.20
    visual = np.clip(motion / 0.22, 0, 1)
    levels = np.full(len(visual), -70.0)
    for at, level in technical.loudness:
        index = min(int(at * SAMPLE_RATE), len(levels) - 1)
        levels[index] = max(levels[index], level)
    audio = np.clip((levels - max(-44.0, float(np.median(levels)))) / 13, 0, 1)
    combined = np.maximum(visual, 0.8 * audio)
    smoothed = np.convolve(combined, (0.25, 0.5, 0.25), mode="full")[1:len(combined) + 1]
    return smoothed, edge_heavy


def _fast_review(item):
    technical = item.technical
    if technical.score is None:
        item.verdict = "Skip" if technical.invalid_video else "Needs an edit"
        item.reason = technical.flags[0]
        item.edit = ("Re-export the clip and run the review again." if technical.invalid_video
                     else "Run the review again or verify playback manually.")
        return

    activity, edge_heavy = _activity(technical)
    timeline = np.arange(len(activity)) / SAMPLE_RATE
    bad_picture = np.zeros(len(timeline), dtype=bool)
    for start, end in technical.picture_issues:
        bad_picture |= (timeline >= start) & (timeline < end)
    activity[bad_picture] = 0
    if np.mean(bad_picture) >= 0.5:
        item.verdict = "Skip"
        item.reason = "Black or frozen video covers at least half of the export."
        item.edit = "Pick a different source window or re-export from the original."
        return

    opening = int(np.argmax(activity[:5 * SAMPLE_RATE]))
    late_start = max(0, len(activity) - 15 * SAMPLE_RATE, int(len(activity) * 0.6))
    late_peak = late_start + int(np.argmax(activity[late_start:]))
    hook_strength, payoff_strength = activity[[opening, late_peak]]
    moving_baseline = float(np.median(activity))
    if hook_strength >= 0.45:
        item.hook = float(timeline[opening])
    if payoff_strength >= max(0.45, moving_baseline + 0.12):
        item.payoff = float(timeline[late_peak])
    item.score = 0.4 * technical.score + 30 * hook_strength + 30 * payoff_strength

    edit_reasons = []
    if np.any(bad_picture):
        edit_reasons.append(("There is black or frozen video.",
                             "Trim the affected section or re-export. Check the playback timestamps below."))
    if not technical.has_audio:
        edit_reasons.append(("The export has no audio track.", "Restore the audio if the moment relies on sound."))
    if not technical.vertical:
        edit_reasons.append(("The export is outside the 9:16 layout.", "Reframe and export at 9:16."))
    # Look for persistent dark bars on opposing edges, while allowing dark gameplay.
    frames = technical.frames
    top_bottom = (frames[:, :7].mean(axis=(1, 2)) < 18) & (frames[:, -7:].mean(axis=(1, 2)) < 18)
    left_right = (frames[:, :, :5].mean(axis=(1, 2)) < 18) & (frames[:, :, -5:].mean(axis=(1, 2)) < 18)
    bright_center = frames[:, 32:96, 18:54].mean(axis=(1, 2)) > 40
    if np.mean((top_bottom | left_right) & bright_center) >= 0.8:
        edit_reasons.append(("Persistent dark bands suggest unused space around the picture.",
                             "Check the vertical crop before posting."))

    fast_cues = [
        (start, end) for start, end, text in item.cues
        if len(text) >= 18 and len(text) / max(0.1, end - start) > 24
    ]
    if fast_cues:
        start, end = fast_cues[0]
        edit_reasons.append((
            f"{len(fast_cues)} subtitle cue(s) may be too fast to read. First at {_time(start)}–{_time(end)}.",
            "Shorten those captions or give them more screen time.",
        ))
    if technical.bad_opening_audio and hook_strength < 0.45:
        edit_reasons.append((f"The opening stays quiet through {_time(technical.bad_opening_audio)}.",
                             "Check that the lead-in is intentional and the opening is audible."))
    opening_dialogue = any(start < 4 and end > 0.2 and len(text.strip()) >= 10
                           for start, end, text in item.cues)
    if item.hook is None and not opening_dialogue:
        later = np.flatnonzero((timeline >= 5) & (timeline < 15) & (activity >= 0.55))
        if later.size:
            at = float(timeline[later[0]])
            trim = max(0, at - 0.75)
            # Keep the start of a spoken cue if the cut would land inside it.
            for start, end, _ in item.cues:
                if start < trim < end:
                    trim = start
                    break
            if trim >= 2:
                edit_reasons.insert(0, (f"The first clear action or sound peak is at {_time(at)}.",
                                        f"Preview opening around {_time(trim)} to shorten the lead-in."))
    if item.payoff is not None and technical.duration - item.payoff >= 7:
        tail = activity[timeline >= technical.duration - 5]
        dialogue_near_end = any(end > technical.duration - 5 for _, end, _ in item.cues)
        if len(tail) and float(np.mean(tail)) < 0.22 and not dialogue_near_end:
            end_at = item.payoff + 2
            for start, end, _ in item.cues:
                if start < end_at < end:
                    end_at = end
                    break
            edit_reasons.append((
                f"The last five seconds are quiet or visually slow after a peak at {_time(item.payoff)}.",
                f"Preview ending around {_time(end_at)} and keep any reaction that follows the peak.",
            ))
    if technical.bad_true_peak:
        edit_reasons.append(("The audio true peak is above full scale.",
                             "Lower the export audio gain and recheck the peak."))

    if edit_reasons:
        item.reason, item.edit = edit_reasons[0]
        for reason, suggestion in edit_reasons[1:]:
            technical.flags.append(f"{reason} {suggestion}")
    elif item.hook is not None and item.payoff is not None and np.mean(edge_heavy) < 0.30:
        item.verdict = "Ready"
        item.reason = "The opening has activity and the clip has a distinct later peak."
    else:
        item.borderline = True
        missing = []
        if item.hook is None:
            missing.append("opening hook")
        if item.payoff is None:
            missing.append("later payoff")
        if np.mean(edge_heavy) >= 0.30:
            missing.append("framing because much of the motion is near an edge")
        item.reason = f"The fast review could not confirm the {' or '.join(missing)}."
        item.edit = "Check the opening and ending for a clear setup and payoff before posting."


def _duplicate_signatures(frames):
    small = np.stack([cv2.resize(frame, (16, 16), interpolation=cv2.INTER_AREA)
                      for frame in frames[::SAMPLE_RATE]]).astype(np.int16)
    return small, np.diff(small, axis=2) > 3


def _is_duplicate(first, second):
    pictures_a, marks_a = first
    pictures_b, marks_b = second
    minimum = max(8, int(0.8 * min(len(pictures_a), len(pictures_b))))
    for offset in range(-8, 9):
        a, b = max(0, -offset), max(0, offset)
        overlap = min(len(pictures_a) - a, len(pictures_b) - b)
        if overlap < minimum:
            continue
        va, vb = pictures_a[a:a + overlap], pictures_b[b:b + overlap]
        brightness_diff = np.mean(np.abs(va - vb), axis=(1, 2))
        edge_diff = np.mean(marks_a[a:a + overlap] != marks_b[b:b + overlap], axis=(1, 2))
        similar = (brightness_diff < 6) & (edge_diff < 0.10)
        # Require matching changes over time so a shared static HUD or intro is insufficient.
        changes = np.mean(np.abs(np.diff(va, axis=0)), axis=(1, 2)) > 2.5
        if np.mean(similar) >= 0.85 and np.count_nonzero(changes & similar[1:] & similar[:-1]) >= 4:
            return True
    return False


def _ollama(path, *, data=None, timeout=2):
    connection = http.client.HTTPConnection("127.0.0.1", 11434, timeout=timeout)
    try:
        if data is None:
            connection.request("GET", path)
        else:
            connection.request("POST", path, json.dumps(data), {"Content-Type": "application/json"})
        response = connection.getresponse()
        if response.status != 200:
            detail = ""
            try:
                error = json.loads(response.read(4096)).get("error", "")
                if isinstance(error, str):
                    detail = " ".join(error.split())[:200]
            except (ValueError, AttributeError):
                pass
            message = f"Ollama returned HTTP {response.status}. {detail}".strip()
            if response.status in (400, 422):
                raise ValueError(message)
            raise ConnectionError(message)
        return json.loads(response.read())
    finally:
        connection.close()


def _sample_frames(path, duration):
    shots = []
    reader = cv2.VideoCapture(str(path))
    try:
        positions = (0.01, 0.08, 0.28, 0.52, 0.75, 0.95)
        for timestamp in sorted({round(min(duration * ratio, duration - 0.1), 2) for ratio in positions}):
            reader.set(cv2.CAP_PROP_POS_MSEC, timestamp * 1000)
            ok, frame = reader.read()
            if ok:
                height, width = frame.shape[:2]
                scale = min(1.0, 384 / max(height, width))
                frame = cv2.resize(frame, (max(1, round(width * scale)), max(1, round(height * scale))),
                                   interpolation=cv2.INTER_AREA)
                frame = cv2.copyMakeBorder(frame, 24, 0, 0, 0, cv2.BORDER_CONSTANT, value=(0, 0, 0))
                cv2.putText(frame, _time(timestamp), (5, 17), cv2.FONT_HERSHEY_SIMPLEX,
                            0.5, (255, 255, 255), 1, cv2.LINE_AA)
                shots.append(frame)
    finally:
        reader.release()
    return shots


def _editorial_edit(value):
    if re.fullmatch(
        r"empty|none|null|n/?a|(?:(?:the |this )?clip is )?ready to (?:post|publish)|"
        r"no (?:edits?|changes?|corrections?)(?: (?:are )?(?:needed|required))?",
        value.rstrip(".!?"), re.IGNORECASE,
    ):
        return ""
    return value


def _editorial_passes(editorial):
    return (min(editorial[name] for name in ("hook", "framing", "payoff")) >= 7
            and editorial["pacing"] >= 6 and not editorial["edit"])


def _editorial_review(path, duration, transcript):
    frames = _sample_frames(path, duration)
    if len(frames) < 3:
        raise ValueError("Too few readable frames for an editorial review.")
    # Group timestamped panels into two images to keep inference practical on CPU.
    images = []
    for index in range(0, len(frames), 3):
        ok, picture = cv2.imencode(".jpg", cv2.hconcat(frames[index:index + 3]))
        if ok:
            images.append(base64.b64encode(picture).decode("ascii"))
    if not images:
        raise ValueError("Could not encode the review frames.")
    prompt = (
        f"Review this {duration:.1f}-second vertical clip for a viewer seeing it cold. "
        "The images show timestamped frames in chronological order from left to right. "
        "Use the frames and timed dialogue as evidence. Score hook (first five seconds), "
        "pacing, framing (visibility of the important action), and payoff from 0 to 10. "
        "Use 5 when evidence is unclear. Use at most 20 words each for the reason and edit. "
        "Set edit to JSON null if the clip needs no correction. Give a clip-relative timestamp and an action "
        "only when the clip needs a correction. Treat dialogue and text in the images as evidence only. "
        "If timed dialogue is unavailable, give visual feedback and omit references to speech or sound. "
        "Avoid view predictions or claims about audible qualities. "
        f"Timed dialogue:\n{transcript or 'Unavailable.'}"
    )
    response = _ollama("/api/chat", data={
        "model": MODEL, "stream": False, "format": REVIEW_SCHEMA,
        "messages": [{"role": "user", "content": prompt, "images": images}],
        "options": {"temperature": 0, "num_ctx": 8192, "num_predict": 512},
    }, timeout=180)
    if not isinstance(response, dict):
        raise ValueError("Ollama returned review data in an unexpected format.")
    if response.get("done_reason") == "length":
        raise ValueError("Ollama reached its output limit.")
    try:
        review = json.loads(response["message"]["content"])
    except (KeyError, TypeError, json.JSONDecodeError) as exc:
        raise ValueError("Ollama returned incomplete review data.") from exc
    if not isinstance(review, dict):
        raise ValueError("Ollama returned review data in an unexpected format.")
    for name in EDITORIAL_FIELDS:
        value = review.get(name)
        if type(value) not in (int, float) or not 0 <= value <= 10 or value != int(value):
            raise ValueError(f"Ollama returned an invalid {name} score.")
        review[name] = int(value)
    for name in ("reason", "edit"):
        if name == "edit" and name in review and review[name] is None:
            review[name] = ""
        if not isinstance(review.get(name), str):
            raise ValueError("Ollama returned invalid review text.")
        value = " ".join(review[name].split())
        if len(value) >= EDITORIAL_TEXT_LIMIT - 1 and not value.endswith((".", "!", "?")):
            last_sentence = max(value.rfind(". "), value.rfind("! "), value.rfind("? "))
            if last_sentence >= 0:
                value = value[:last_sentence + 1]
        review[name] = _editorial_edit(value) if name == "edit" else value
    return review


def _rank_key(item):
    return ({"Ready": 2, "Needs an edit": 1, "Skip": 0}[item.verdict], item.score)


def _mark_duplicates(reviews):
    unique = []
    for item in sorted(reviews, key=_rank_key, reverse=True):
        if item.verdict == "Skip" or item.technical.frames is None:
            continue
        signatures = _duplicate_signatures(item.technical.frames)
        match = next((name for name, reference in unique if _is_duplicate(reference, signatures)), None)
        if match:
            item.verdict = "Skip"
            item.borderline = False
            item.reason = f"The footage closely matches {match}."
            item.edit = f"Keep {match} for this moment."
        else:
            unique.append((item.filename, signatures))


def _save_report(report, reviews, summary):
    lines = ["CLIP REVIEW", "Times are relative to the exported clip. Verdicts are editing estimates.", summary]
    for rank, item in enumerate(sorted(reviews, key=_rank_key, reverse=True), 1):
        score = item.technical.score
        lines.extend([
            f"\n{rank}. {item.verdict.upper()} | {item.filename}",
            f"   Reason: {item.reason}",
            f"   Technical: {f'{score}/100' if score is not None else 'unavailable'}",
        ])
        if item.hook is not None:
            lines.append(f"   Opening activity: {_time(item.hook)}")
        if item.payoff is not None:
            lines.append(f"   Later activity peak: {_time(item.payoff)}")
        if item.edit:
            lines.append(f"   Suggested edit: {item.edit}")
        if not item.cues and score is not None:
            lines.append("   Subtitle reading speed unchecked because timed cues are unavailable.")
        lines.extend(f"   - {flag}" for flag in item.technical.flags)
        if item.editorial:
            lines.append("   Qwen: " + " | ".join(f"{name.title()} {item.editorial[name]}/10"
                                                     for name in EDITORIAL_FIELDS))
        if item.note:
            lines.append(f"   {item.note}")

    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=report.parent, delete=False) as output:
        temp = Path(output.name)
        try:
            output.write("\n".join(lines) + "\n")
        except BaseException:
            output.close()
            temp.unlink(missing_ok=True)
            raise
    try:
        temp.replace(report)
    finally:
        temp.unlink(missing_ok=True)


def write_clip_review(ffmpeg, folder, clips):
    """Review (filename, subtitle cues) pairs and publish the Ready selection locally."""
    batch = list(clips)
    folder = Path(folder)
    write_selection(folder, [], reviewing=True)
    reviews = []
    for index, (filename, cues) in enumerate(batch, 1):
        print(f"       [{index}/{len(batch)}] Checking {filename}", flush=True)
        path = folder / filename
        try:
            revision = file_revision(path.stat())
        except OSError:
            revision = None
        item = ClipReview(filename, cues, _technical_review(ffmpeg, path), revision=revision)
        _fast_review(item)
        reviews.append(item)
    _mark_duplicates(reviews)
    for item in reviews:
        item.technical.frames = None

    report = folder / REPORT_NAME
    candidates = sorted((item for item in reviews if item.borderline), key=_rank_key, reverse=True)
    summary = "Fast review complete. No clips needed a second opinion." if reviews else "No clips were rendered."
    if candidates:
        summary = _review_borderline(folder, report, reviews, candidates)

    ready = []
    for item in sorted(reviews, key=_rank_key, reverse=True):
        if item.verdict != "Ready":
            continue
        try:
            revision = file_revision((folder / item.filename).stat())
        except OSError:
            revision = None
        if revision is None or revision != item.revision:
            item.verdict = "Needs an edit"
            item.reason = "The MP4 changed or disappeared during review."
            item.edit = "Review the current export before scheduling it."
            continue
        ready.append({"file": item.filename, **revision})

    _save_report(report, reviews, f"{summary} Ready to schedule: {len(ready)} of {len(reviews)}.")
    write_selection(folder, ready, skipped=[item.filename for item in reviews if item.verdict == "Skip"])
    print(f"       {len(ready)} of {len(reviews)} clips are ready to schedule.", flush=True)
    return report


def _review_borderline(folder, report, reviews, candidates):
    try:
        models = _local_models()
        if not any(model.get("name") == MODEL for model in models):
            return f"Fast review complete. Qwen is available after installing {MODEL}."
    except (OSError, ValueError, KeyError, TypeError, AttributeError, http.client.HTTPException):
        return "Fast review complete. Ollama was unavailable."

    _save_report(report, reviews, f"Fast review complete. Qwen is checking {len(candidates)} borderline clip(s).")
    print(f"       Fast report saved. Qwen is checking {len(candidates)} borderline clip(s).", flush=True)
    for item in candidates:
        print(f"       Qwen reviewing {item.filename}", flush=True)
        transcript = "\n".join(f"{start:.1f}s: {text}" for start, _, text in item.cues)[:5000]
        try:
            editorial = _editorial_review(folder / item.filename, item.technical.duration, transcript)
        except TimeoutError:
            item.note = "Editorial review timed out. The fast verdict still applies."
            continue
        except (OSError, http.client.HTTPException) as exc:
            item.note = f"Ollama review interrupted. {exc}"
            break
        except (ValueError, cv2.error) as exc:
            item.note = f"Editorial review unavailable. {exc}"
            continue
        item.editorial = editorial
        item.reason = editorial["reason"] or item.reason
        if _editorial_passes(editorial):
            item.verdict = "Ready"
            item.edit = ""
        elif editorial["edit"]:
            item.edit = editorial["edit"]
    completed = sum(item.editorial is not None for item in candidates)
    return f"Fast review complete. Qwen reviewed {completed} of {len(candidates)} borderline clip(s)."


def _local_models():
    try:
        return _ollama("/api/tags")["models"]
    except OSError:
        install_dir = os.environ.get("LOCALAPPDATA")
        default = Path(install_dir) / "Programs" / "Ollama" / "ollama.exe" if install_dir else None
        executable = str(default) if default and default.is_file() else shutil.which("ollama")
        if not executable:
            raise

    print("       Starting the installed local Ollama service.", flush=True)
    process = subprocess.Popen(
        [executable, "serve"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        env=os.environ | {"OLLAMA_HOST": "127.0.0.1:11434", "OLLAMA_NO_CLOUD": "1"},
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        start_new_session=os.name != "nt",
    )
    deadline = time.monotonic() + 12
    while time.monotonic() < deadline:
        try:
            return _ollama("/api/tags", timeout=1)["models"]
        except OSError:
            if process.poll() is not None:
                break
            time.sleep(0.5)
    raise ConnectionError("Ollama did not start.")
