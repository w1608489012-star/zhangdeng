from __future__ import annotations

import multiprocessing
import os
import sqlite3
import tempfile
import unittest
import uuid
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from super_brain.models import AnomalyEvent
from super_brain.session import open_monitor_store
from super_brain.single_instance import SingleInstanceGuard


def _hold_active_instance(
    mutex_name: str,
    lock_path: str,
    database_path: str,
    ready: multiprocessing.synchronize.Event,
    release: multiprocessing.synchronize.Event,
) -> None:
    guard = SingleInstanceGuard(mutex_name, Path(lock_path))
    if not guard.acquire():
        os._exit(21)
    store = open_monitor_store(Path(database_path), guard)
    now = datetime.now(timezone.utc)
    store.begin_event(AnomalyEvent(now, now, {"cpu_frequency_ghz": 0.4}))
    ready.set()
    if not release.wait(15):
        os._exit(22)
    store.close()
    guard.release()


def _crash_with_active_event(
    mutex_name: str,
    lock_path: str,
    database_path: str,
    ready: multiprocessing.synchronize.Event,
) -> None:
    guard = SingleInstanceGuard(mutex_name, Path(lock_path))
    if not guard.acquire():
        os._exit(31)
    store = open_monitor_store(Path(database_path), guard)
    now = datetime.now(timezone.utc)
    store.begin_event(AnomalyEvent(now, now, {"cpu_frequency_ghz": 0.4}))
    ready.set()
    os._exit(37)


class SingleInstanceRegressionTests(unittest.TestCase):
    def _name(self) -> str:
        return f"Local\\OpenAI.SuperBrain.Tests.{uuid.uuid4().hex}"

    def test_second_process_cannot_mark_current_session_interrupted(self) -> None:
        context = multiprocessing.get_context("spawn")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            database = root / "db.sqlite3"
            lock_path = root / "instance.lock"
            mutex_name = self._name()
            ready, release = context.Event(), context.Event()
            process = context.Process(
                target=_hold_active_instance,
                args=(mutex_name, str(lock_path), str(database), ready, release),
            )
            process.start()
            try:
                self.assertTrue(ready.wait(10), "first process did not acquire the lock")
                second = SingleInstanceGuard(mutex_name, lock_path)
                self.assertFalse(second.acquire())
                with self.assertRaises(RuntimeError):
                    open_monitor_store(database, second)
                with closing(sqlite3.connect(f"{database.as_uri()}?mode=ro", uri=True)) as readonly:
                    status, ended_at = readonly.execute(
                        "SELECT status, ended_at_utc FROM anomaly_events ORDER BY id DESC LIMIT 1"
                    ).fetchone()
                self.assertEqual(status, "active")
                self.assertIsNone(ended_at)
            finally:
                release.set()
                process.join(10)
                if process.is_alive():
                    process.terminate()
                    process.join(5)

    def test_abnormal_process_exit_releases_lock_then_recovers_event(self) -> None:
        context = multiprocessing.get_context("spawn")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            database = root / "db.sqlite3"
            lock_path = root / "instance.lock"
            mutex_name = self._name()
            ready = context.Event()
            process = context.Process(
                target=_crash_with_active_event,
                args=(mutex_name, str(lock_path), str(database), ready),
            )
            process.start()
            try:
                self.assertTrue(ready.wait(10), "crashing process did not persist its active event")
                process.join(10)
                self.assertFalse(process.is_alive(), "crashing process failed to exit")
                self.assertEqual(process.exitcode, 37)
            finally:
                if process.is_alive():
                    process.terminate()
                    process.join(5)

            restarted = SingleInstanceGuard(mutex_name, lock_path)
            self.assertTrue(restarted.acquire())
            store = open_monitor_store(database, restarted)
            event = store.recent_events(1)[0]
            self.assertEqual(event["status"], "interrupted")
            self.assertIsNone(event["ended_at_utc"])
            store.close()
            restarted.release()

    def test_normal_shutdown_preserves_end_time_and_allows_restart(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            database = root / "db.sqlite3"
            lock_path = root / "instance.lock"
            mutex_name = self._name()
            first = SingleInstanceGuard(mutex_name, lock_path)
            self.assertTrue(first.acquire())
            store = open_monitor_store(database, first)
            now = datetime.now(timezone.utc)
            event_id = store.begin_event(AnomalyEvent(now, now, {"cpu_frequency_ghz": 0.4}))
            ended_at = datetime.now(timezone.utc)
            store.end_event(event_id, ended_at, {"reason": "power_unplugged"})
            store.close()
            first.release()

            restarted = SingleInstanceGuard(mutex_name, lock_path)
            self.assertTrue(restarted.acquire())
            reopened = open_monitor_store(database, restarted)
            event = reopened.recent_events(1)[0]
            self.assertEqual(event["status"], "ended")
            self.assertEqual(event["ended_at_utc"], ended_at.isoformat(timespec="seconds"))
            reopened.close()
            restarted.release()


if __name__ == "__main__":
    unittest.main()
