from __future__ import annotations

import re
import tempfile
import threading
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from super_brain.config import MonitorConfig
from super_brain.models import Sample
from super_brain.monitor import MonitorController
from super_brain.storage import LocalStore


class RepeatingSampler:
    def __init__(self) -> None:
        self.offset = 0

    def reset(self) -> None:
        self.offset = 0

    def sample(self) -> Sample:
        offset = self.offset
        self.offset += 10
        return Sample(
            collected_at=datetime(2026, 10, 22, tzinfo=timezone.utc) + timedelta(seconds=offset),
            monotonic_seconds=float(offset),
            cpu_percent=1.0,
            cpu_frequency_ghz=0.8,
            memory_total_bytes=16 * 1024**3,
            memory_percent=40.0,
            power_state="plugged_in",
        )


class LifecycleAndOfflineTests(unittest.TestCase):
    def test_100_samples_close_cleanly_without_worker_threads_and_reopen(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            database = Path(temporary) / "db.sqlite3"
            store = LocalStore(database)
            controller = MonitorController(store, RepeatingSampler(), MonitorConfig())
            threads_before = {thread.ident for thread in threading.enumerate()}
            controller.start()
            for _ in range(100):
                controller.tick()
            controller.close()
            threads_after = {thread.ident for thread in threading.enumerate()}
            self.assertEqual(threads_after, threads_before)
            reopened = LocalStore(database)
            self.assertEqual(reopened.sample_count(), 100)
            reopened.close()

    def test_runtime_sources_contain_no_network_or_child_process_imports(self) -> None:
        source_root = Path(__file__).resolve().parents[1] / "src" / "super_brain"
        forbidden = re.compile(
            r"^\s*(?:from\s+(?:socket|urllib|requests|httpx|subprocess|multiprocessing)\b"
            r"|import\s+(?:socket|urllib|requests|httpx|subprocess|multiprocessing)\b)",
            re.MULTILINE,
        )
        for source in source_root.glob("*.py"):
            self.assertIsNone(forbidden.search(source.read_text(encoding="utf-8")), source.name)


if __name__ == "__main__":
    unittest.main()
