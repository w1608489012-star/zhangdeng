import hashlib
import argparse
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
APP_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP_ROOT))
sys.path.insert(0, str(APP_ROOT.parents[1] / "src"))

from PySide6.QtCore import QCoreApplication
from PySide6.QtGui import QGuiApplication
from PySide6.QtTest import QTest
from super_brain.models import AnomalyEvent, Sample
from super_brain.storage import LocalStore

from device_history_bridge import DeviceHistoryBridge
from device_monitor_bridge import DeviceMonitorBridge
from domain.device_history import DeviceHistoryService, ReadOnlyLocalStore
from domain.device_monitor import DeviceMonitorSession, ManualObservationPartialSave
from main import parse_window_size


class VisibleWindowSizeTests(unittest.TestCase):
    def test_controlled_window_sizes_are_parsed_as_logical_dimensions(self):
        self.assertEqual(parse_window_size("900x650"), (900, 650))
        self.assertEqual(parse_window_size("1366×768"), (1366, 768))
        self.assertEqual(parse_window_size(" 900 X 650 "), (900, 650))

    def test_invalid_or_too_small_window_size_is_rejected(self):
        for value in ("900", "abcx650", "0x650", "600x400"):
            with self.subTest(value=value), self.assertRaises(argparse.ArgumentTypeError):
                parse_window_size(value)


class SequencedFacts:
    def __init__(self, snapshots):
        self.snapshots = list(snapshots)
        self.calls = 0

    def reset(self):
        pass

    def sample(self):
        raise AssertionError("profile refresh must not sample or start monitoring")

    def device_facts(self):
        value = self.snapshots[self.calls]
        self.calls += 1
        if isinstance(value, Exception):
            raise value
        return value


def _sample(seconds, *, cpu=20.0, memory=40.0, frequency=2.0, power="plugged_in", reasons=None):
    return Sample(
        collected_at=datetime(2026, 11, 18, tzinfo=timezone.utc) + timedelta(seconds=seconds),
        monotonic_seconds=float(seconds),
        cpu_name="Synthetic CPU",
        cpu_percent=cpu,
        cpu_frequency_ghz=frequency,
        memory_total_bytes=8 * 1024**3,
        memory_percent=memory,
        power_state=power,
        unavailable_reasons=reasons or {},
    )


class DeviceProfileFreshnessTests(unittest.TestCase):
    def test_partial_missing_same_changed_failure_and_recovery_are_distinguished(self):
        sampler = SequencedFacts([
            {
                "manufacturer": ("Synthetic vendor A", "Synthetic platform API"),
                "cpu_name": ("Synthetic CPU A", "Synthetic platform API"),
            },
            {"cpu_name": ("Synthetic CPU A", "Synthetic platform API")},
            {"manufacturer": ("Synthetic vendor A", "Synthetic platform API")},
            {"manufacturer": ("Synthetic vendor B", "Synthetic platform API")},
            {},
            RuntimeError("synthetic read failure"),
            {"manufacturer": ("Synthetic vendor B", "Synthetic platform API")},
        ])
        with tempfile.TemporaryDirectory(prefix="zd-device-core02-profile-") as temp:
            session = DeviceMonitorSession(Path(temp) / "isolated.sqlite3", sampler_factory=lambda: sampler)
            try:
                first, inserted = session.refresh_automatic_facts()
                manufacturer = _fact(first, "manufacturer")
                self.assertEqual(manufacturer["refresh_state"], "current_new")
                self.assertEqual(inserted, 2)

                second, _ = session.refresh_automatic_facts()
                manufacturer = _fact(second, "manufacturer")
                self.assertEqual(manufacturer["refresh_state"], "historical_unverified")
                self.assertEqual(manufacturer["value"], "Synthetic vendor A")
                self.assertEqual(manufacturer["source"], "Synthetic platform API")
                self.assertNotEqual(manufacturer["observed_at"], manufacturer["recorded_at"])
                self.assertEqual(_fact(second, "cpu_name")["refresh_state"], "current_unchanged")

                third, inserted = session.refresh_automatic_facts()
                self.assertEqual(_fact(third, "manufacturer")["refresh_state"], "current_unchanged")
                self.assertEqual(inserted, 0)

                fourth, inserted = session.refresh_automatic_facts()
                self.assertEqual(_fact(fourth, "manufacturer")["refresh_state"], "current_changed")
                self.assertEqual(_fact(fourth, "manufacturer")["value"], "Synthetic vendor B")
                self.assertEqual(inserted, 1)

                fifth, _ = session.refresh_automatic_facts()
                self.assertEqual(_fact(fifth, "manufacturer")["refresh_state"], "historical_unverified")
                self.assertEqual(_fact(fifth, "system_model")["refresh_state"], "unavailable")

                with self.assertRaisesRegex(RuntimeError, "synthetic read failure"):
                    session.refresh_automatic_facts()
                after_failure = session.latest_automatic_facts_unverified()
                self.assertTrue(after_failure)
                self.assertTrue(all(row["refresh_state"] == "historical_unverified" for row in after_failure))

                seventh, _ = session.refresh_automatic_facts()
                self.assertEqual(_fact(seventh, "manufacturer")["refresh_state"], "current_unchanged")
                self.assertEqual(sampler.calls, 7, "one hardware read per refresh; no verification reread")
            finally:
                session.close()

    def test_refresh_error_bridge_marks_previous_values_unverified(self):
        sampler = SequencedFacts([
            {"manufacturer": ("Synthetic vendor", "Synthetic platform API")},
            RuntimeError("read failed"),
        ])
        with tempfile.TemporaryDirectory(prefix="zd-device-core02-profile-bridge-") as temp:
            bridge = DeviceMonitorBridge(
                enabled=True,
                database_path=Path(temp) / "isolated.sqlite3",
                sampler_factory=lambda: sampler,
            )
            try:
                bridge.refreshProfile()
                self.assertEqual(_fact(bridge.profileFacts, "manufacturer")["refresh_state"], "current_new")
                bridge.refreshProfile()
                self.assertIn("刷新失败", bridge.profileStatus)
                self.assertIn("未经本次确认", bridge.profileStatus)
                self.assertEqual(_fact(bridge.profileFacts, "manufacturer")["refresh_state"], "historical_unverified")
                self.assertEqual(sampler.calls, 2)
            finally:
                bridge.shutdown()


class HealthRecordTests(unittest.TestCase):
    def test_manual_observation_and_note_save_then_reread_with_source_and_time(self):
        sampler = SequencedFacts([{}])
        with tempfile.TemporaryDirectory(prefix="zd-device-core02-health-") as temp:
            session = DeviceMonitorSession(Path(temp) / "isolated.sqlite3", sampler_factory=lambda: sampler)
            try:
                case_id = session.create_manual_observation(
                    "风扇声音观察",
                    "性能观察",
                    "空闲时听到风扇声音变化。",
                    "用户复测后声音仍可听到。",
                )
                case = next(row for row in session.store.health_cases() if int(row["id"]) == case_id)
                notes = session.store.health_notes(case_id)
                self.assertEqual(case["status"], "open")
                self.assertEqual(case["provenance"], "manual")
                self.assertEqual(case["evidence_source"], "用户在 V2 隔离设备实验中的人工观察")
                self.assertEqual(case["details"], "空闲时听到风扇声音变化。")
                self.assertEqual(notes[0]["content"], "用户复测后声音仍可听到。")
                self.assertEqual(notes[0]["provenance"], "manual")
                self.assertEqual(notes[0]["note_kind"], "observation")
                self.assertTrue(case["created_at_utc"])
                self.assertTrue(notes[0]["created_at_utc"])
                self.assertNotEqual(case_id, 0)
            finally:
                session.close()

    def test_note_failure_preserves_case_and_reports_partial_save(self):
        with tempfile.TemporaryDirectory(prefix="zd-device-core02-health-partial-") as temp:
            session = DeviceMonitorSession(Path(temp) / "isolated.sqlite3", sampler_factory=lambda: SequencedFacts([{}]))
            try:
                with patch.object(session.store, "add_health_note", side_effect=OSError("synthetic write failure")):
                    with self.assertRaises(ManualObservationPartialSave) as caught:
                        session.create_manual_observation("观察", "其他", "内容", "笔记")
                cases = session.store.health_cases()
                self.assertEqual(len(cases), 1)
                self.assertEqual(int(cases[0]["id"]), caught.exception.case_id)
                self.assertEqual(cases[0]["status"], "open")
            finally:
                session.close()

    def test_invalid_manual_record_does_not_write(self):
        with tempfile.TemporaryDirectory(prefix="zd-device-core02-health-invalid-") as temp:
            session = DeviceMonitorSession(Path(temp) / "isolated.sqlite3", sampler_factory=lambda: SequencedFacts([{}]))
            try:
                before = session.store.connection.total_changes
                with self.assertRaises(ValueError):
                    session.create_manual_observation("", "其他", "内容", "笔记")
                self.assertEqual(session.store.connection.total_changes, before)
                self.assertEqual(session.store.health_cases(), [])
            finally:
                session.close()


class DeviceHistoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QGuiApplication.instance() or QGuiApplication([])

    def _populate_history(self, path):
        store = LocalStore(path)
        base = datetime(2026, 11, 18, tzinfo=timezone.utc)
        store.record_sample(_sample(0, cpu=20.0, memory=40.0, frequency=None, power="plugged_in",
                                    reasons={"cpu_frequency_ghz": "Synthetic missing frequency"}))
        store.record_sample(_sample(10, cpu=None, memory=42.0, frequency=2.4, power="plugged_in",
                                    reasons={"cpu_percent": "Synthetic permission limitation"}))
        store.record_sample(_sample(40, cpu=60.0, memory=44.0, frequency=2.8, power="unplugged"))
        store.record_sample(_sample(50, cpu=55.0, memory=46.0, frequency=2.7, power="unplugged"))
        case_id = store.create_health_case(
            "规则候选观察", "suspected_cpu_throttling", provenance="inferred",
            evidence_source="V1 本地规则候选", details="不是故障诊断",
        )
        store.add_health_note(
            case_id, "observation", "规则事件关联记录",
            provenance="inferred", evidence_source="V1 本地监测",
        )
        store.begin_event(AnomalyEvent(
            started_at=base + timedelta(seconds=40),
            detected_at=base + timedelta(seconds=45),
            evidence={"synthetic": True, "detail": "not exported to QML"},
        ))
        manual_id = store.create_health_case(
            "人工观察", "其他", provenance="manual",
            evidence_source="用户人工记录", details="合成测试观察",
        )
        store.add_health_note(
            manual_id, "observation", "合成测试笔记",
            provenance="manual", evidence_source="用户人工记录",
        )
        store.close()
        return manual_id, case_id

    def test_trend_summary_covers_gaps_missing_invalid_and_candidate_events(self):
        with tempfile.TemporaryDirectory(prefix="zd-device-core02-trend-") as temp:
            path = Path(temp) / "isolated.sqlite3"
            manual_id, inferred_id = self._populate_history(path)
            result = DeviceHistoryService(path, sample_interval_seconds=10).load_snapshot()
            summary = result["summary"]
            self.assertEqual(summary["sample_count"], 4)
            self.assertEqual(summary["first_sample"], "2026-11-18T00:00:00+00:00")
            self.assertEqual(summary["last_sample"], "2026-11-18T00:00:50+00:00")
            self.assertEqual(summary["cpu_percent"]["count"], 3)
            self.assertEqual(summary["memory_percent"]["count"], 4)
            self.assertEqual(summary["cpu_frequency_ghz"]["count"], 3)
            self.assertEqual(summary["missing_counts"]["cpu_percent"], 1)
            self.assertEqual(summary["missing_counts"]["cpu_frequency_ghz"], 1)
            self.assertEqual(summary["gap_count"], 1)
            self.assertEqual(summary["power_change_count"], 1)
            self.assertEqual(summary["event_count"], 1)
            self.assertTrue(summary["candidate_events"][0]["label"].endswith("未确诊硬件故障"))
            self.assertNotIn("start_evidence_json", summary["candidate_events"][0])
            cases = result["health_cases"]
            manual = next(row for row in cases if row["title"] == "人工观察")
            inferred = next(row for row in cases if row["title"] == "规则候选观察")
            self.assertEqual(manual["provenance"], "manual")
            self.assertEqual(inferred["provenance"], "inferred")
            detail = DeviceHistoryService(path).load_case_detail(manual_id)
            self.assertEqual(detail["case"]["provenance"], "manual")
            self.assertEqual(detail["notes"][0]["content"], "合成测试笔记")

            self.assertFalse(detail["occurrences"])
            candidate_detail = DeviceHistoryService(path).load_case_detail(inferred_id)
            self.assertTrue(candidate_detail["occurrences"][0]["linked_candidate_event"])
            self.assertNotIn("evidence_json", candidate_detail["occurrences"][0])

    def test_read_only_history_does_not_change_sqlite_and_connection_cannot_write(self):
        with tempfile.TemporaryDirectory(prefix="zd-device-core02-readonly-") as temp:
            path = Path(temp) / "isolated.sqlite3"
            store = LocalStore(path)
            store.record_sample(_sample(0))
            store.close()
            before = hashlib.sha256(path.read_bytes()).hexdigest()
            result = DeviceHistoryService(path).load_snapshot()
            after = hashlib.sha256(path.read_bytes()).hexdigest()
            self.assertEqual(before, after)
            self.assertEqual(result["summary"]["sample_count"], 1)
            readonly = ReadOnlyLocalStore.open_existing(path)
            try:
                self.assertEqual(readonly.connection.execute("PRAGMA query_only").fetchone()[0], 1)
                with self.assertRaises(Exception):
                    readonly.connection.execute("DELETE FROM samples")
                self.assertEqual(readonly.connection.total_changes, 0)
            finally:
                readonly.close()

    def test_long_history_is_streamed_and_presented_with_bounded_points(self):
        with tempfile.TemporaryDirectory(prefix="zd-device-core02-long-history-") as temp:
            path = Path(temp) / "isolated.sqlite3"
            store = LocalStore(path)
            base = datetime(2026, 11, 1, tzinfo=timezone.utc)
            rows = []
            for i in range(12000):
                stamp = (base + timedelta(seconds=i * 10)).isoformat(timespec="seconds")
                rows.append((stamp, "Synthetic CPU", float(i % 100), 2.0, 8 * 1024**3,
                             40.0, "plugged_in", "{}"))
            with store.connection:
                store.connection.executemany(
                    """INSERT INTO samples (
                        collected_at_utc, cpu_name, cpu_percent, cpu_frequency_ghz,
                        memory_total_bytes, memory_percent, power_state, unavailable_reasons_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                    rows,
                )
            store.close()
            result = DeviceHistoryService(path).load_snapshot()
            self.assertEqual(result["summary"]["sample_count"], 12000)
            self.assertEqual(len(result["summary"]["sample_series"]), 1000)
            self.assertTrue(result["summary"]["sample_series_limited"])
            self.assertGreaterEqual(result["summary"]["read_duration_ms"], 0.0)
            self.assertLessEqual(len(result["health_cases"]), 100)

    def test_history_bridge_reads_in_worker_and_non_lab_mode_does_not_read(self):
        with tempfile.TemporaryDirectory(prefix="zd-device-core02-bridge-") as temp:
            path = Path(temp) / "isolated.sqlite3"
            store = LocalStore(path)
            store.record_sample(_sample(0))
            store.close()
            bridge = DeviceHistoryBridge(enabled=True, database_path=path, synthetic_fixture=True)
            try:
                started = time.perf_counter()
                bridge.refresh()
                elapsed = time.perf_counter() - started
                self.assertTrue(bridge.loading)
                self.assertLess(elapsed, 1.0)
                deadline = time.monotonic() + 8
                while bridge.loading and time.monotonic() < deadline:
                    QTest.qWait(5)
                    QCoreApplication.processEvents()
                self.assertFalse(bridge.loading)
                self.assertEqual(bridge.trendSummary["sample_count"], 1)
                self.assertIn("刷新完成", bridge.status)
                self.assertEqual(bridge.sourceLabel, "合成测试夹具")
            finally:
                bridge.shutdown()
                self.assertTrue(bridge._thread is None or not bridge._thread.isRunning(),
                                "history worker must stop before shutdown completes")
                QCoreApplication.processEvents()

        disabled = DeviceHistoryBridge(enabled=False, database_path=None)
        try:
            disabled.refresh()
            self.assertFalse(disabled.enabled)
            self.assertFalse(disabled.loading)
            self.assertIn("未启用", disabled.status)
        finally:
            disabled.shutdown()

    def test_disabled_device_bridge_does_not_instantiate_sampler_or_write(self):
        calls = []
        bridge = DeviceMonitorBridge(enabled=False, database_path=None,
                                     sampler_factory=lambda: calls.append("constructed"))
        try:
            bridge.startMonitoring()
            bridge.refreshProfile()
            self.assertEqual(bridge.createManualObservation("title", "其他", "d", "n"), 0)
            self.assertEqual(calls, [])
            self.assertEqual(bridge.sampleCount, 0)
        finally:
            bridge.shutdown()


def _fact(facts, key):
    return next(row for row in facts if row["key"] == key)


if __name__ == "__main__":
    unittest.main()
