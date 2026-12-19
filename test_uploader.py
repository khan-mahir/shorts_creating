import unittest
from unittest.mock import Mock

from publish_shorts import APIError, advance_instagram, drop_saved_limits, failed_batches


class UploadRecoveryTests(unittest.TestCase):
    def test_existing_published_job_and_quota_failure_are_excluded(self):
        def job(status, detail=""):
            return {
                "checksum": "identical",
                "targets": {"instagram": "account", "youtube": "channel"},
                "platforms": {
                    "instagram": {"status": status},
                    "youtube": {"status": "error", "detail": detail},
                },
            }

        jobs = {"first": job("error", "uploadLimitExceeded"), "second": job("published", "quotaExceeded")}
        ledger = {"jobs": jobs, "batches": [{"label": "saved", "jobs": list(jobs)}]}
        self.assertTrue(drop_saved_limits(ledger))
        self.assertEqual(failed_batches(ledger), [])
        self.assertEqual(jobs["first"]["platforms"]["youtube"]["status"], "dropped")
        self.assertEqual(jobs["first"]["platforms"]["instagram"]["status"], "error")

    def test_instagram_recovery_waits_before_creating_a_container(self):
        api = Mock()
        api.container_status.return_value = "ERROR_2207032"
        job = {"publish_at": "2025-01-01T00:00:00+00:00"}
        state = {"container": "old", "uploaded_at": job["publish_at"]}
        retry = advance_instagram(api, job, state, Mock())
        self.assertIsNotNone(retry)
        self.assertNotIn("container", state)
        self.assertNotIn("uploaded_at", state)
        self.assertEqual(advance_instagram(api, job, state, Mock()), retry)
        api.start_reel.assert_not_called()
        api.publish_reel.assert_not_called()

    def test_publishing_limit_stops_retries(self):
        api = Mock()
        api.container_status.side_effect = APIError(400, {"error": {"error_subcode": 2207042}})
        state = {"container": "old"}
        job = {"publish_at": "2025-01-01T00:00:00+00:00"}
        self.assertIsNone(advance_instagram(api, job, state, Mock()))
        self.assertEqual(state["status"], "dropped")

    def test_transfer_error_can_still_finish_without_a_second_upload(self):
        from unittest.mock import patch
        api = Mock()
        api.start_reel.return_value = "123"
        api.upload_reel.side_effect = APIError(400, {"debug_info": {
            "retriable": False, "message": "Request processing failed"}})
        api.container_status.side_effect = ["IN_PROGRESS", "FINISHED"]
        job = {"publish_at": "2025-01-01T00:00:00+00:00", "instagram_caption": "caption", "size": 10}
        state = {}
        with patch("publish_shorts.original_file"):
            self.assertIsNotNone(advance_instagram(api, job, state, Mock()))
            self.assertIsNotNone(advance_instagram(api, job, state, Mock()))
            api.publish_reel.assert_not_called()
            self.assertIsNone(advance_instagram(api, job, state, Mock()))
        api.upload_reel.assert_called_once()
        api.publish_reel.assert_called_once_with("123")
        self.assertEqual(state["status"], "published")

    def test_stalled_or_expired_container_is_replaced_with_backoff(self):
        for status in ("IN_PROGRESS", "EXPIRED"):
            api = Mock()
            api.container_status.return_value = status
            job = {"publish_at": "2025-01-01T00:00:00+00:00"}
            state = {"container": "old", "verify_until": job["publish_at"]}
            self.assertIsNotNone(advance_instagram(api, job, state, Mock()))
            self.assertNotIn("container", state)
            self.assertEqual(state["container_retries"], 1)
            api.upload_reel.assert_not_called()
            api.publish_reel.assert_not_called()

    def test_publication_error_rechecks_status_before_retry(self):
        api = Mock()
        api.container_status.side_effect = ["FINISHED", "PUBLISHED"]
        api.publish_reel.side_effect = APIError(400, {"error": {"error_subcode": 33}})
        job = {"publish_at": "2025-01-01T00:00:00+00:00"}
        state = {"container": "old", "uploaded_at": job["publish_at"]}
        self.assertIsNotNone(advance_instagram(api, job, state, Mock()))
        self.assertIsNone(advance_instagram(api, job, state, Mock()))
        api.publish_reel.assert_called_once()
        self.assertEqual(state["status"], "published")

    def test_exhausted_replacements_stop_the_queue_for_this_reel(self):
        api = Mock()
        api.container_status.return_value = "IN_PROGRESS"
        job = {"publish_at": "2025-01-01T00:00:00+00:00"}
        state = {"container": "old", "verify_until": job["publish_at"], "container_retries": 3}
        self.assertIsNone(advance_instagram(api, job, state, Mock()))
        self.assertEqual(state["status"], "error")
        api.start_reel.assert_not_called()
