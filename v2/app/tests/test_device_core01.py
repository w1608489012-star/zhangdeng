import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from datetime import datetime, timezone

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parents[1] / "src"))

from PySide6.QtGui import QGuiApplication
from PySide6.QtTest import QTest
from super_brain.device_profile import TARGET_MODEL_KEY
from super_brain.models import Sample
from super_brain.storage import LocalStore
from device_monitor_bridge import DeviceMonitorBridge


class SyntheticSampler:
    def __init__(self):
        self.calls = 0
        self.reset_calls = 0

    def reset(self):
        self.reset_calls += 1

    def sample(self):
        self.calls += 1
        return Sample(
            collected_at=datetime.now(timezone.utc),
            monotonic_seconds=time.monotonic(),
            cpu_name="Synthetic CPU",
            cpu_percent=31.5,
            cpu_frequency_ghz=2.4,
            memory_total_bytes=8 * 1024**3,
            memory_percent=42.0,
            power_state="plugged_in",
            unavailable_reasons={},
        )

    def device_facts(self):
        return {
            "operating_system": ("Synthetic OS", "Synthetic platform API"),
            "architecture": ("x86_64", "Synthetic platform API"),
            "physical_memory_bytes": (8 * 1024**3, "Synthetic memory API"),
            "system_model": ("Synthetic Model", "Synthetic device API"),
        }


class UnavailableSampler:
    def reset(self):
        pass

    def sample(self):
        return Sample(
            collected_at=datetime.now(timezone.utc),
            monotonic_seconds=time.monotonic(),
            cpu_percent=None,
            cpu_frequency_ghz=None,
            memory_total_bytes=None,
            memory_percent=None,
            power_state="unknown",
            unavailable_reasons={
                "cpu_percent": "synthetic CPU API unavailable",
                "cpu_frequency_ghz": "synthetic frequency API unavailable",
                "memory": "synthetic memory API unavailable",
                "power_state": "synthetic power API unavailable",
            },
        )

    def device_facts(self):
        return {}


class FailingSampler:
    def reset(self):
        pass

    def sample(self):
        raise OSError("synthetic sampler failure")

    def device_facts(self):
        return {}


class DeviceMonitorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QGuiApplication.instance() or QGuiApplication([])

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="v2-device-core01-test-")
        self.database = Path(self.temporary.name) / "isolated.sqlite3"

    def tearDown(self):
        self.temporary.cleanup()

    def make_bridge(self, sampler_factory, *, interval_ms=20):
        return DeviceMonitorBridge(
            enabled=True,
            database_path=self.database,
            sampler_factory=sampler_factory,
            sample_interval_seconds=10,
            timer_interval_ms=interval_ms,
        )

    def test_no_hardware_or_database_open_until_explicit_user_action(self):
        factory_calls = []
        bridge = self.make_bridge(lambda: factory_calls.append("created") or SyntheticSampler())
        self.assertEqual(factory_calls, [])
        self.assertFalse(self.database.exists())
        self.assertFalse(bridge.timerActive)
        self.assertEqual(bridge.sampleCount, 0)
        bridge.shutdown()

    def test_start_pause_resume_uses_one_timer_and_pause_adds_no_samples(self):
        sampler = SyntheticSampler()
        bridge = self.make_bridge(lambda: sampler)
        timer_identity = id(bridge._timer)
        bridge.startMonitoring()
        self.assertTrue(bridge.timerActive)
        self.assertEqual(bridge.sampleCount, 0)
        QTest.qWait(95)
        first_count = bridge.sampleCount
        self.assertGreaterEqual(first_count, 2)
        self.assertEqual(bridge.timerCount, 1)
        self.assertIs(bridge._session.monitor.store, bridge._session.profile.store)

        bridge.pauseMonitoring()
        self.assertFalse(bridge.timerActive)
        paused_count = bridge.sampleCount
        QTest.qWait(70)
        self.assertEqual(bridge.sampleCount, paused_count)

        bridge.startMonitoring()
        self.assertEqual(id(bridge._timer), timer_identity)
        self.assertEqual(bridge.timerCount, 1)
        QTest.qWait(55)
        self.assertGreater(bridge.sampleCount, paused_count)
        bridge.pauseMonitoring()
        saved_count = bridge.sampleCount
        db_path = self.database
        bridge.shutdown()
        bridge.shutdown()
        self.assertFalse(bridge.timerActive)
        QTest.qWait(60)
        self.assertEqual(bridge.sampleCount, saved_count)

        check = LocalStore(db_path)
        try:
            self.assertEqual(check.sample_aggregates()["total"], saved_count)
        finally:
            check.close()

    def test_missing_metrics_remain_unavailable_instead_of_zero(self):
        bridge = self.make_bridge(UnavailableSampler, interval_ms=15)
        bridge.startMonitoring()
        QTest.qWait(45)
        self.assertEqual(bridge.cpuText, "不可用")
        self.assertNotIn("0.0%", bridge.cpuText)
        self.assertIn("CPU 使用率", bridge.unavailableSummary)
        self.assertEqual(bridge.powerText, "未知")
        bridge.shutdown()

    def test_sampler_exception_stops_timer_and_preserves_unknown_status(self):
        bridge = self.make_bridge(FailingSampler, interval_ms=15)
        bridge.startMonitoring()
        QTest.qWait(50)
        self.assertEqual(bridge.state, "failed")
        self.assertFalse(bridge.timerActive)
        self.assertEqual(bridge.sampleCount, 0)
        self.assertIn("采样失败", bridge.statusSummary)
        bridge.shutdown()

    def test_profile_refresh_preserves_sources_and_marks_missing_facts_unknown(self):
        sampler = SyntheticSampler()
        bridge = self.make_bridge(lambda: sampler)
        self.assertEqual(bridge.profileFacts, [])
        bridge.refreshProfile()
        self.assertGreaterEqual(len(bridge.profileFacts), 1)
        self.assertTrue(any(row["provenance"] == "automatic" for row in bridge.profileFacts))
        self.assertTrue(all(row["provenance"] in {"automatic", "unknown"} for row in bridge.profileFacts))
        automatic = [row for row in bridge.profileFacts if row["provenance"] == "automatic"]
        self.assertTrue(all("source_label" in row for row in automatic))
        unavailable = [row for row in bridge.profileFacts if row["provenance"] == "unknown"]
        self.assertTrue(unavailable)
        self.assertTrue(all(row["refresh_state"] == "unavailable" for row in unavailable))
        self.assertNotIn(TARGET_MODEL_KEY, {row["key"] for row in bridge.profileFacts})
        self.assertEqual(sampler.calls, 0)
        bridge.shutdown()


if __name__ == "__main__":
    unittest.main()

