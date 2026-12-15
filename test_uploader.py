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
