from pathlib import Path
from datetime import datetime, timezone
import json, tempfile, unittest, contextlib, io
from unittest.mock import patch
import editorial as e
import auto_clipper_cli as app
import publish_shorts as uploader
import clip_review
import numpy as np

class EditingTests(unittest.TestCase):
    def test_hook_and_highlight(self):
        with tempfile.TemporaryDirectory() as temp:
            ass = Path(temp) / "captions.ass"
            app.generate_ass([(0, 3, "Go to the bank")], 0, 46, str(ass))
            text = ass.read_text(encoding="utf8")
            self.assertIn("0:00:00.00,0:00:02.00", text)
            self.assertIn("THE BANK PLAN", text)
            self.assertIn(r"{\1c&H00E3FF&}BANK", text)

    def test_moving_duplicate(self):
        import clip_review as review
        import numpy as np
        rng = np.random.default_rng(7)
        def signature():
            return review._duplicate_signatures(rng.integers(0, 256, (24, 48, 48), dtype=np.uint8))
        first = signature()
        self.assertTrue(review._is_duplicate(first, first))
        self.assertFalse(review._is_duplicate(first, signature()))

    def test_clock(self):
        now = datetime(2026,12,31,19,tzinfo=uploader.DHAKA)
        for platform,hours in e.HOURS.items():
            for i,h in enumerate(hours):
                d=e.slot(now,platform,i)
                self.assertEqual((d.year,d.day,d.hour),(2027,1,h))

    def test_titles(self):
        used=set()
        for i in range(10):
            title=app.generate_short_title(["The bank vault"],i,"GTA 6",used)
            used.add(app.title_key(title))
        self.assertEqual(len(used),10)
        self.assertEqual(e.hook_for([(0,2,"a plane")]),"TIME TO FLY?")
        self.assertNotIn("bank", e.hook_for([]).lower())

    def test_timing(self):
        self.assertEqual(e.retime([(102,104,'hi')],100,146,0,0.5),[(101.5,103.5,'hi')])
        self.assertNotIn("select=",e.filters(0,0,None,46)[0])

    def run_batch(self, peaks, expected, *, fail=None, reject=None):
        # Keep the real window scorer, global optimizer, review writer and uploader gate.
        signal = np.zeros(600)
        for start, strength in peaks:
            signal[start:start+46] = strength
        scanned, attempts, intermediates = [], [], []
        windows = app._caption_windows

        def track_windows(*args):
            for window in windows(*args):
                scanned.append(window[0])
                yield window

        def temporary_file(folder, name):
            path = Path(folder) / name
            path.write_bytes(b"temporary")
            intermediates.append(path)
            return str(path)

        def export(url, start, end, cues, gaming, folder, name):
            self.assertEqual(scanned, list(range(0, 555, 2)))
            self.assertTrue(all(not path.exists() for path in intermediates))
            self.assertEqual(end-start, 46)
            attempts.append(start)
            (Path(folder)/name).write_bytes(name.encode())
            if start == fail:
                return None  # Even a partial output must disappear.
            return [(0, 1, "BANK")]

        def verdict(item):
            item.verdict = "Skip" if item.filename.startswith(f"Short_{reject}_") else "Ready"
            item.borderline = False

        log = io.StringIO()
        with tempfile.TemporaryDirectory() as temp, contextlib.redirect_stdout(log), patch.multiple(
            app, __file__=str(Path(temp)/"app.py"), YTDLP=__file__, FFMPEG=__file__,
            get_video_info=lambda url: ("GTA 6", "Gaming", 600),
            download_captions=lambda url,d: (temporary_file(d, "captions.en.vtt"), "en"),
            parse_vtt=lambda *a,**kw: [(0, 3, "bank")],
            download_preview=lambda url,d: temporary_file(d, "preview.mp4"),
            _preview_activity=lambda *a: (signal, signal, np.zeros(600, dtype=bool)),
            _caption_windows=track_windows, export_clip=export,
        ), patch.object(clip_review, "_technical_review", return_value=clip_review.TechnicalReview(score=100)), \
             patch.object(clip_review, "_fast_review", side_effect=verdict):
            app.run_full_pipeline("https://example.invalid")
            root = Path(temp)/"generated_shorts"
            folder, = root.iterdir()
            files = sorted(folder.rglob("*.mp4"))
            self.assertEqual(len(files), len(expected))
            self.assertTrue(all(f.parent == folder for f in files))
            self.assertFalse(any(f.is_dir() for f in folder.iterdir()))
            rows = json.loads((folder/"UPLOAD_READY.json").read_text(encoding="utf8"))["shorts"]
            self.assertEqual([row["source_start_seconds"] for row in rows], expected)
            names = [f.name for f in files]
            self.assertEqual([row["file"] for row in rows], names)
            for doc in ("TOP_2.txt", "UPLOAD_READY.txt"):
                lines = (folder/doc).read_text(encoding="utf8").splitlines()
                self.assertEqual(sorted(line.removeprefix("VIDEO FILE: ") for line in lines
                                        if line.endswith(".mp4")), names)
            if expected:
                self.assertEqual([f for f, _ in uploader.clips_at(folder)], files)
            else:
                with self.assertRaises(uploader.PublishError):
                    uploader.clips_at(folder)
        return attempts, log.getvalue()

    peaks = [(0, .5), (250, .6), (440, .9), (554, 1.)]

    def test_late_winners_after_full_scan(self):
        attempts, _ = self.run_batch(self.peaks, [440, 554])
        self.assertEqual(attempts, [440, 554])

    def test_failed_export_never_retried(self):
        attempts, log = self.run_batch(self.peaks, [554], fail=440)
        self.assertEqual(attempts, [440, 554])
        self.assertIn("Export failed", log)

    def test_rejection_leaves_no_held_copy(self):
        attempts, log = self.run_batch(self.peaks, [440], reject="02")
        self.assertEqual(attempts, [440, 554])
        self.assertIn("Excluded by review", log)

    def test_no_filler(self):
        for expected in ([], [554]):
            attempts, log = self.run_batch([(s, 1.) for s in expected], expected)
            self.assertEqual(attempts, expected)
            self.assertIn("No filler", log)

    def test_caption_fallback_and_short_boundary(self):
        with patch.object(app, "download_preview", side_effect=RuntimeError("offline")):
            moments = app.select_local_moments("local", [], 90, 45, 0, sound_reactions=[40, 88])
        self.assertEqual(moments, [(0, 45), (45, 90)])
        self.assertEqual(app.find_best_moments([], 44, 45, sound_reactions=[40]), [])

    def test_best_pair_beats_overlapping_single(self):
        candidates = [(0, .8), (24, 1.), (46, .8)]
        self.assertEqual(app._select_non_overlapping(candidates, 46, .2), [(0, 46), (46, 92)])

    def test_single_attempt_download_and_render(self):
        with tempfile.TemporaryDirectory() as d, patch.object(app.subprocess, "run") as run:
            run.return_value.returncode = 1
            run.return_value.stdout = run.return_value.stderr = ""
            with self.assertRaises(RuntimeError):
                app.download_clip("local", 0, 46, d)
            run.assert_called_once()
            with patch.object(app, "_run_render", return_value=(1, True, ["stall"])) as render:
                self.assertEqual(app.render_short("source", "", "unused", d, 46), "stall")
                render.assert_called_once()
