"""Independent SB-004C queue admission regression tests.
Run: PYTHONPATH=src python /path/to/SB-004C-independent-regressions.py
These tests are deliberately failing on the original submitted SB-004C code.
They use disposable SQLite files and do not touch Windows or user files.
"""
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from super_brain.coordination import CoordinationService
from super_brain.skills import SkillRegistry
from super_brain.storage import LocalStore


def iso(value):
    return value.astimezone(timezone.utc).isoformat(timespec="seconds")


class QueueAdmissionRegressions(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = LocalStore(Path(self.tmp.name) / "test.sqlite3")
        SkillRegistry(self.store)
        self.coordinator = CoordinationService(self.store)

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def user_task(self, task_id):
        self.store.create_task(task_id, "file.search", origin="user", target_path="C:\\Fixture")
        self.store.transition_task(task_id, "awaiting_authorization", event_name="independent_preview")
        self.store.transition_task(task_id, "pending", event_name="independent_approved", authorization_decision="approved")

    def p2(self):
        return self.coordinator.create_background_diagnostic_summary_job()

    def claim_p2(self, job_id):
        return self.coordinator.claim_maintenance_job(job_id, "isolated-worker")

    def test_expired_p0_head_does_not_block_valid_p2_claim(self):
        self.user_task("expired-p0")
        later = self.p2()
        expired = iso(datetime.now(timezone.utc) - timedelta(minutes=2))
        with self.store.connection:
            self.store.connection.execute("UPDATE coordination_jobs SET expires_at_utc=? WHERE source_kind='task' AND source_id='expired-p0'", (expired,))
        outcome = self.claim_p2(later)
        self.assertTrue(outcome.admitted, f"Expired queue head blocks valid job: {outcome.reason_code}")
        row = self.store.connection.execute("SELECT state FROM coordination_jobs WHERE source_kind='task' AND source_id='expired-p0'").fetchone()
        self.assertEqual(row[0], "expired")

    def test_rejected_invalid_queue_head_does_not_starve_unrelated_p2(self):
        self.user_task("invalid-p0")
        later = self.p2()
        with self.store.connection:
            self.store.connection.execute("UPDATE coordination_jobs SET priority=1 WHERE source_kind='task' AND source_id='invalid-p0'")
        # The invalid head should be rejected without permitting it to execute.
        # However, it must not remain an unserviceable head that indefinitely blocks other jobs.
        outcome = self.coordinator.claim_maintenance_job(later, "worker-after-invalid")
        self.assertTrue(outcome.admitted, f"Invalid queue head starves other work: {outcome.reason_code}")

    def test_p2_saturated_queue_does_not_raw_crash_new_user_p0(self):
        with self.store.connection:
            self.store.connection.execute("UPDATE coordination_settings SET queue_capacity=16 WHERE singleton_id=1")
        for _ in range(16):
            self.p2()
        try:
            self.user_task("user-p0")
        except sqlite3.IntegrityError as exc:
            self.fail(f"New P0 request failed with raw SQLite error while P2 filled capacity: {exc}")
        p0 = self.store.connection.execute("SELECT state FROM coordination_jobs WHERE source_kind='task' AND source_id='user-p0'").fetchone()
        self.assertIsNotNone(p0, "User P0 request should have a durable state or a safe explicit capacity result")


if __name__ == "__main__":
    unittest.main(verbosity=2)
