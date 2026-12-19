import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

import clip_review
from publish_shorts import PublishError, clips_at


class EditorialSelectionTests(unittest.TestCase):
    def test_clipper_loads_both_face_detection_models(self):
        from auto_clipper_cli import eye_cascade, face_cascade

        self.assertFalse(face_cascade.empty())
        self.assertFalse(eye_cascade.empty())

    def test_edit_loop_stops_on_plateau_and_caps_improving_cuts(self):
        for scores, expected, attempts in [([65, 65], 65, 2), ([61, 62, 63, 64], 63, 3)]:
            technical = clip_review.TechnicalReview(duration=45, score=100)
            original = clip_review.ClipReview("clip.mp4", [], technical, score=60)
            remaining = iter(scores)

            def edit(ffmpeg, folder, item, window, references):
                score = next(remaining)
                if score <= item.score:
                    return item
                return clip_review.ClipReview(item.filename, [], technical, score=score)

            with patch.object(clip_review, "_edit_window", return_value=(0, 30)), \
                    patch.object(clip_review, "_try_editorial_cut", side_effect=edit) as cut:
                result = clip_review._edit_until_ready("ffmpeg", Path("."), original, [])
            self.assertEqual((result.verdict, result.score, cut.call_count), ("Ready", expected, attempts))

    def test_sustained_gameplay_motion_keeps_distinct_activity_peaks(self):
        frames = np.zeros((40, 12, 20), dtype=np.uint8)
        for index in range(1, len(frames)):
            frames[index] = frames[index - 1]
            changed = 144 if 27 <= index <= 30 else 96
            frames[index].flat[:changed] ^= 255
        activity, _ = clip_review._activity(clip_review.TechnicalReview(frames=frames))
        self.assertLess(np.median(activity), 0.85)
        self.assertGreater(np.max(activity) - np.median(activity), 0.12)

    def test_automatic_cut_uses_activity_and_preserves_subtitle_cues(self):
        frames = np.empty((90, 8, 8), dtype=np.uint8)
        technical = clip_review.TechnicalReview(duration=45, frames=frames)
        item = clip_review.ClipReview("clip.mp4", [(8, 10, "Opening dialogue"), (33, 36, "Reaction")], technical)
        activity = np.full(90, 0.1)
        activity[22] = 0.9
        activity[64] = 0.85
        with patch.object(clip_review, "_activity", return_value=(activity, np.zeros(90, dtype=bool))):
            window = clip_review._edit_window(item)
        self.assertIsNotNone(window)
        start, end = window
        self.assertLessEqual(start, 11)
        self.assertLess(11 - start, 5)
        self.assertGreater(end, 32)
        self.assertGreaterEqual(end - start, 20)
        self.assertFalse(any(s < start < e or s < end < e for s, e, _ in item.cues))

    def test_only_passing_clips_without_edits_reach_uploader(self):
        passing = dict(hook=8, pacing=7, framing=7, payoff=8, reason="Clear action.")
        reviews = {
            "null.mp4": dict(passing, edit=None),
            "none.mp4": dict(passing, edit=" None. "),
            "empty.mp4": dict(passing, edit="empty"),
            "ready.mp4": dict(passing, edit="The clip is ready to post."),
            "needs_trim.mp4": dict(passing, edit="Trim the pause at 00:02."),
            "weak_hook.mp4": dict(passing, hook=5, edit=None),
            "missing_edit.mp4": passing,
        }
        responses = [{"message": {"content": json.dumps(review)}} for review in reviews.values()]

        def mark_borderline(item):
            item.borderline = True

        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            for filename in reviews:
                (folder / filename).touch()
            with (
                patch.object(clip_review, "_technical_review", return_value=clip_review.TechnicalReview(score=100)),
                patch.object(clip_review, "_fast_review", side_effect=mark_borderline),
                patch.object(clip_review, "_local_models", return_value=[{"name": clip_review.MODEL}]),
                patch.object(clip_review, "_sample_frames", return_value=[np.zeros((8, 8, 3), dtype=np.uint8)] * 3),
                patch.object(clip_review, "_ollama", side_effect=responses),
            ):
                clip_review.write_clip_review("ffmpeg", folder, [(name, []) for name in reviews])

            self.assertEqual(
                {r["file"] for r in json.loads((folder / "CLIP_SELECTION.json").read_text())["ready"]},
                {"null.mp4", "none.mp4", "empty.mp4", "ready.mp4"},
            )


            self.assertEqual([p.name for p, _ in clips_at(folder)], ["null.mp4", "none.mp4"])
            self.assertTrue((folder / "TOP_2.txt").is_file())

    def test_current_reserves_and_review_gate(self):
        from clip_selection import file_revision, write_selection
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            files = [root / f"{i}.mp4" for i in range(5)]
            for file in files:
                file.write_bytes(file.name.encode())
            ready = [dict(file=f.name, **file_revision(f.stat())) for f in files]
            with self.assertRaises(PublishError):
                clips_at(root)
            write_selection(root, ready, reviewing=True)
            with self.assertRaises(PublishError):
                clips_at(root)
            write_selection(root, ready)
            files[0].unlink()
            files[1].write_bytes(b"changed")
            self.assertEqual([f for f, _ in clips_at(root)], files[2:4])
            self.assertEqual(clips_at(files[4])[0][0], files[4])
            with self.assertRaises(PublishError):
                clips_at(files[1])

    def test_hook_preference(self):
        from shortlist import picks
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "CLIP_REVIEW.txt").write_text("1. READY | a.mp4\n   Opening activity: 00:04.0\n2. READY | b.mp4\n   Opening activity: 00:00.5")
            self.assertEqual(picks(root, ["a.mp4", "b.mp4"]), ["b.mp4", "a.mp4"])
            self.assertEqual(picks(root, []), [])

if __name__ == "__main__":
    unittest.main()
