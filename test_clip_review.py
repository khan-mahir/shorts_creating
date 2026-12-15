import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

import clip_review
from publish_shorts import clips_at


class EditorialSelectionTests(unittest.TestCase):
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
                {path.name for path, _ in clips_at(folder)},
                {"null.mp4", "none.mp4", "empty.mp4", "ready.mp4"},
            )


if __name__ == "__main__":
    unittest.main()
