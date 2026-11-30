from __future__ import annotations

import ctypes
from ctypes import wintypes
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from urllib.parse import quote

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
APP_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = APP_ROOT.parents[1]
sys.path.insert(0, str(APP_ROOT))
sys.path.insert(0, str(REPOSITORY_ROOT / "src"))

from PySide6.QtGui import QGuiApplication
from super_brain.models import Sample
from super_brain.sampler import create_system_sampler
from super_brain.storage import LocalStore

from device_history_bridge import DeviceHistoryBridge
from device_monitor_bridge import DeviceMonitorBridge
from domain.device_core04 import (
    DeviceCore04Adapter, MAX_REPORT_CASES, MAX_REPORT_EVENTS, MAX_REPORT_NOTES,
    MAX_REPORT_SAMPLES, _health_report_html,
)
from domain.device_history import DeviceHistoryService, MAX_HISTORY_EVENTS, MAX_HISTORY_SAMPLES
from domain.device_history_cleanup import DeviceHistoryCleanupService
from domain.device_monitor import DeviceMonitorSession
from domain.device_monitor_preferences import DeviceMonitorPreferenceStore
from main import resolve_session_mode


class _FixedSampler:
    def __init__(self, *, facts=None):
        self.facts = facts or {
            "operating_system": ("Synthetic OS", "synthetic test sampler"),
            "architecture": ("SyntheticArch", "synthetic test sampler"),
        }
        self.resets = 0
        self.samples = 0

    def reset(self):
        self.resets += 1

    def sample(self):
        self.samples += 1
        return Sample(
            collected_at=datetime.now(timezone.utc),
            monotonic_seconds=time.monotonic(),
            cpu_name=None,
            cpu_percent=20.0 + self.samples,
            cpu_frequency_ghz=None,
            memory_total_bytes=8 * 1024**3,
            memory_percent=40.0,
            power_state="unknown",
            unavailable_reasons={"cpu_frequency_ghz": "synthetic metric unavailable"},
        )

    def device_facts(self):
        return dict(self.facts)


def _database_count(path: Path, table: str) -> int:
    uri = "file:" + quote(path.resolve().as_posix(), safe="/:") + "?mode=ro"
    connection = sqlite3.connect(uri, uri=True)
    try:
        return int(connection.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0])
    finally:
        connection.close()


def _working_set_bytes() -> int | None:
    if os.name != "nt":
        return None

    class PROCESS_MEMORY_COUNTERS_EX(ctypes.Structure):
        _fields_ = [
            ("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
            ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
            ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
            ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t),
            ("PrivateUsage", ctypes.c_size_t),
        ]

    counters = PROCESS_MEMORY_COUNTERS_EX()
    counters.cb = ctypes.sizeof(counters)
    psapi = ctypes.WinDLL("psapi", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    process = kernel32.GetCurrentProcess()
    function = psapi.GetProcessMemoryInfo
    function.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESS_MEMORY_COUNTERS_EX), wintypes.DWORD]
    function.restype = wintypes.BOOL
    if not function(process, ctypes.byref(counters), counters.cb):
        return None
    return int(counters.WorkingSetSize)


class ProductRealUse09Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QGuiApplication.instance() or QGuiApplication([])

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="v2-product-realuse09-")
        self.root = Path(self.temp.name)
        self.database = self.root / "isolated.sqlite3"
        LocalStore(self.database).close()

    def tearDown(self):
        self.temp.cleanup()

    def test_device_lab_joins_only_the_explicit_persistent_workspace_session(self):
        self.assertEqual(resolve_session_mode(isolated_db=False, plan_lab=False), "demo")
        self.assertEqual(
            resolve_session_mode(isolated_db=True, plan_lab=False, device_lab=True),
            "isolated_devicelab",
        )
        self.assertEqual(
            resolve_session_mode(
                isolated_db=True, plan_lab=False, device_lab=True,
                workspace_user_app_lab=True, persistent_app_workspace_lab=True,
            ),
            "isolated_persistent_app_workspace",
        )
        with self.assertRaisesRegex(ValueError, "persistent-app-workspace"):
            resolve_session_mode(
                isolated_db=True, plan_lab=False, device_lab=True,
                persistent_app_workspace_lab=True,
            )
        with self.assertRaisesRegex(ValueError, "mutually exclusive"):
            resolve_session_mode(
                isolated_db=True, plan_lab=True, device_lab=True,
            )

    def test_sampling_interval_persists_without_starting_a_sampler_or_timer(self):
        preferences = DeviceMonitorPreferenceStore(self.root)
        self.assertEqual(preferences.load().status, "missing")
        self.assertTrue(preferences.save(60))
        self.assertEqual(preferences.load().interval_seconds, 60)
        self.assertEqual(DeviceMonitorPreferenceStore(self.root).load().interval_seconds, 60)
        self.assertFalse(preferences.save(4))

        sampler = _FixedSampler()
        bridge = DeviceMonitorBridge(
            enabled=True, database_path=self.database, isolated_root=self.root,
            sampler_factory=lambda: sampler, preference_store=preferences,
            persistent_session=True, sample_interval_seconds=60, timer_interval_ms=3_600_000,
        )
        try:
            self.assertFalse(bridge.monitoring)
            self.assertFalse(bridge.timerActive)
            self.assertEqual(bridge.timerCount, 1)
            self.assertEqual(bridge.sampleCount, 0)
            self.assertIsNone(bridge._session)
            self.assertEqual(sampler.samples, 0)
            self.assertEqual(_database_count(self.database, "samples"), 0)
            self.assertTrue(bridge.setSampleInterval(300))
            self.assertEqual(preferences.load().interval_seconds, 300)
            self.assertEqual(DeviceMonitorPreferenceStore(self.root).load().interval_seconds, 300)
            self.assertEqual(sampler.samples, 0)
            self.assertEqual(_database_count(self.database, "samples"), 0)
        finally:
            bridge.shutdown()

    def test_v1_sampler_profile_health_and_history_survive_a_reopened_session(self):
        sampler = _FixedSampler()
        monitor = DeviceMonitorBridge(
            enabled=True, database_path=self.database, isolated_root=self.root,
            sampler_factory=lambda: sampler, persistent_session=True, timer_interval_ms=3_600_000,
        )
        monitor.startMonitoring()
        self.assertTrue(monitor.monitoring)
        monitor._on_timeout()
        self.assertEqual(monitor.sampleCount, 1)
        monitor.pauseMonitoring()
        self.assertFalse(monitor.monitoring)
        monitor.startMonitoring()
        monitor._on_timeout()
        monitor.pauseMonitoring()
        self.assertEqual(_database_count(self.database, "samples"), 2)

        monitor.refreshProfile()
        facts = {item["key"]: item for item in monitor.profileFacts}
        self.assertIn("operating_system", facts)
        self.assertEqual(facts["operating_system"]["refresh_state"], "current_new")
        self.assertTrue(monitor.createManualObservation(
            "合成观察", "temperature", "合成测试描述", "仅用于隔离测试的观察笔记",
        ))
        case_id = monitor.take_last_created_case_id()
        self.assertIsInstance(case_id, int)
        self.assertTrue(monitor.append_health_note_internal(case_id, "question", "合成待确认问题"))
        monitor.shutdown()

        reopened = DeviceHistoryService(self.database, sample_interval_seconds=10).load_snapshot()
        self.assertEqual(reopened["summary"]["sample_count"], 2)
        self.assertEqual(len(reopened["health_cases"]), 1)
        self.assertEqual(reopened["health_cases"][0]["provenance"], "manual")
        self.assertEqual(reopened["summary"]["source_mode"], "真实隔离设备实验")

        second_sampler = _FixedSampler()
        second = DeviceMonitorBridge(
            enabled=True, database_path=self.database, isolated_root=self.root,
            sampler_factory=lambda: second_sampler, persistent_session=True,
        )
        try:
            self.assertFalse(second.monitoring)
            self.assertEqual(second.sampleCount, 0)
            self.assertIsNone(second._session)
            self.assertEqual(second_sampler.samples, 0)
            self.assertEqual(_database_count(self.database, "samples"), 2)
        finally:
            second.shutdown()

    def test_missing_profile_fact_remains_historical_not_currently_verified(self):
        sampler = _FixedSampler()
        session = DeviceMonitorSession(self.database, sampler_factory=lambda: sampler)
        try:
            first, _ = session.refresh_automatic_facts()
            self.assertEqual(next(row for row in first if row["key"] == "operating_system")["refresh_state"], "current_new")
            sampler.facts = {}
            second, _ = session.refresh_automatic_facts()
            os_fact = next(row for row in second if row["key"] == "operating_system")
            self.assertEqual(os_fact["refresh_state"], "historical_unverified")
            self.assertEqual(os_fact["value"], "Synthetic OS")
            self.assertEqual(os_fact["recorded_at"], next(row for row in first if row["key"] == "operating_system")["recorded_at"])
        finally:
            session.close()

    def test_user_selected_report_exports_are_exclusive_and_do_not_create_lab_output(self):
        adapter = DeviceCore04Adapter(isolated_root=self.root, database_path=self.database)
        snapshot = adapter.run_local_diagnostics(threading.Event())
        selected_dir = self.root / "user-selected-export"
        selected_dir.mkdir()
        zip_path = selected_dir / "synthetic-diagnostics.zip"
        package = adapter.export_diagnostic_package(
            snapshot, confirmed=True, destination_path=zip_path,
        )
        self.assertEqual(package["filename"], zip_path.name)
        self.assertTrue(zip_path.is_file())
        self.assertFalse(adapter.output_dir.exists())
        original_zip = zip_path.read_bytes()
        with self.assertRaises(FileExistsError):
            adapter.export_diagnostic_package(
                snapshot, confirmed=True, destination_path=zip_path,
            )
        self.assertEqual(zip_path.read_bytes(), original_zip)

        health_path = selected_dir / "synthetic-health.html"
        token, preview = adapter.preview_health_report(threading.Event())
        self.assertIn("scope", preview)
        health = adapter.export_health_report(
            token, confirmed=True, destination_path=health_path,
        )
        self.assertEqual(health["filename"], health_path.name)
        self.assertTrue(health_path.is_file())
        original_html = health_path.read_bytes()
        self.assertIn(b"<!doctype html>", original_html.lower())
        next_token, _ = adapter.preview_health_report(threading.Event())
        with self.assertRaises(FileExistsError):
            adapter.export_health_report(next_token, confirmed=True, destination_path=health_path)
        self.assertEqual(health_path.read_bytes(), original_html)

        panel = (APP_ROOT / "qml" / "pages" / "DeviceSelfCheckPanel.qml").read_text(encoding="utf-8")
        self.assertIn('title: "创建脱敏分享诊断包？"', panel)
        self.assertIn('title: "生成本机完整健康报告？"', panel)
        self.assertIn("不上传，并独占新建、不覆盖已有文件", panel)

    def test_large_history_reads_are_bounded_and_report_limits_are_honest(self):
        start = datetime.now(timezone.utc) - timedelta(days=2)
        samples = []
        for index in range(MAX_HISTORY_SAMPLES + 5):
            moment = (start + timedelta(seconds=index * 10)).isoformat(timespec="seconds")
            samples.append((moment, None, 30.0, 2.2, 8 * 1024**3, 45.0, "plugged_in", "{}"))
        events = []
        for index in range(MAX_HISTORY_EVENTS + 5):
            moment = (start + timedelta(seconds=index * 2)).isoformat(timespec="seconds")
            events.append(("cpu_candidate", moment, moment, None, "ended", "{}", "{}"))
        connection = sqlite3.connect(self.database)
        try:
            connection.executemany(
                "INSERT INTO samples (collected_at_utc,cpu_name,cpu_percent,cpu_frequency_ghz,"
                "memory_total_bytes,memory_percent,power_state,unavailable_reasons_json) VALUES (?,?,?,?,?,?,?,?)",
                samples,
            )
            connection.executemany(
                "INSERT INTO anomaly_events (rule_name,started_at_utc,detected_at_utc,ended_at_utc,status,"
                "start_evidence_json,end_evidence_json) VALUES (?,?,?,?,?,?,?)",
                events,
            )
            connection.execute(
                "INSERT INTO health_cases (category,title,status,provenance,evidence_source,details,"
                "created_at_utc,updated_at_utc) VALUES ('synthetic','synthetic','open','manual','synthetic','',?,?)",
                (start.isoformat(), start.isoformat()),
            )
            case_id = int(connection.execute("SELECT last_insert_rowid()").fetchone()[0])
            connection.executemany(
                "INSERT INTO health_notes (health_case_id,note_kind,content,provenance,evidence_source,created_at_utc) "
                "VALUES (?, 'question', 'synthetic', 'manual', 'synthetic', ?)",
                [(case_id, (start + timedelta(seconds=index)).isoformat())
                 for index in range(MAX_REPORT_NOTES + 2)],
            )
            connection.commit()
        finally:
            connection.close()

        started = time.perf_counter()
        snapshot = DeviceHistoryService(self.database).load_snapshot()
        query_ms = (time.perf_counter() - started) * 1000.0
        summary = snapshot["summary"]
        self.assertEqual(summary["sample_count"], MAX_HISTORY_SAMPLES)
        self.assertTrue(summary["history_sample_limited"])
        self.assertTrue(summary["history_event_limited"])
        self.assertLessEqual(len(summary["sample_series"]), 1000)
        self.assertIn("仅分析最近", summary["formatted_text"])
        self.assertLess(query_ms, 15_000)

        adapter = DeviceCore04Adapter(isolated_root=self.root, database_path=self.database)
        _token, preview = adapter.preview_health_report(threading.Event())
        self.assertTrue(preview["sampleTotalAtLeast"])
        self.assertEqual(preview["sampleLimit"], MAX_REPORT_SAMPLES)
        self.assertTrue(preview["candidateEventStatusesLimited"])
        self.assertTrue(preview["healthCounts"]["questionsWindowLimited"])
        self.assertEqual(preview["healthCounts"]["total"], 1)
        document = _health_report_html(preview)
        self.assertIn("至少 5000 条", document)
        self.assertIn("候选事件状态最多统计最近 10000 条事件", document)
        self.assertIn("问题计数限最近 5000 条笔记", document)

    def test_history_cleanup_cancel_and_confirm_touch_only_previewed_samples(self):
        old = (datetime.now(timezone.utc) - timedelta(days=500)).isoformat(timespec="seconds")
        recent = datetime.now(timezone.utc).isoformat(timespec="seconds")
        store = LocalStore(self.database)
        try:
            for value in (old, old, old, recent):
                store.record_sample(Sample(
                    collected_at=datetime.fromisoformat(value), monotonic_seconds=1.0,
                    cpu_name=None, cpu_percent=10.0, cpu_frequency_ghz=None,
                    memory_total_bytes=1024, memory_percent=10.0, power_state="unknown",
                    unavailable_reasons={},
                ))
            store.record_device_fact("architecture", "synthetic", provenance="manual", evidence_source="synthetic")
        finally:
            store.close()
        cleanup = DeviceHistoryCleanupService(self.database, self.root)
        before_samples = _database_count(self.database, "samples")
        before_facts = _database_count(self.database, "device_facts")
        cancelled = cleanup.preview(365)
        self.assertEqual(cancelled["count"], 3)
        self.assertEqual(cleanup.confirm(cancelled["token"], confirmed=False)["status"], "cancelled")
        self.assertEqual(_database_count(self.database, "samples"), before_samples)

        preview = cleanup.preview(365)
        result = cleanup.confirm(preview["token"], confirmed=True)
        self.assertEqual(result["status"], "verified")
        self.assertEqual(result["deleted"], 3)
        self.assertEqual(_database_count(self.database, "samples"), 1)
        self.assertEqual(_database_count(self.database, "device_facts"), before_facts)
        self.assertTrue(cleanup.can_close())

    def test_cleanup_unknown_blocks_interval_change_until_readonly_recheck(self):
        store = LocalStore(self.database)
        try:
            store.record_sample(Sample(
                collected_at=datetime.now(timezone.utc) - timedelta(days=500),
                monotonic_seconds=1.0, cpu_name=None, cpu_percent=10.0,
                cpu_frequency_ghz=None, memory_total_bytes=1024, memory_percent=10.0,
                power_state="unknown", unavailable_reasons={},
            ))
        finally:
            store.close()
        bridge = DeviceMonitorBridge(
            enabled=True, database_path=self.database, isolated_root=self.root,
            sampler_factory=lambda: _FixedSampler(), persistent_session=True,
        )
        try:
            preview = bridge.previewHistoryCleanup(365)
            module = sys.modules["domain.device_history_cleanup"]
            original_connect = module.sqlite3.connect

            class CommitThenRaise:
                def __init__(self, connection):
                    self._connection = connection

                def __getattr__(self, name):
                    return getattr(self._connection, name)

                def commit(self):
                    self._connection.commit()
                    raise OSError("injected commit response loss")

            def inject_commit_loss(*args, **kwargs):
                connection = original_connect(*args, **kwargs)
                if kwargs.get("isolation_level") is None:
                    return CommitThenRaise(connection)
                return connection

            with patch.object(module.sqlite3, "connect", side_effect=inject_commit_loss):
                outcome = bridge.confirmHistoryCleanup(preview["token"], True)
            self.assertEqual(outcome["status"], "unknown")
            self.assertTrue(bridge.historyCleanupUnknown)
            self.assertFalse(bridge.prepareClose())
            self.assertFalse(bridge.setSampleInterval(60))
            self.assertEqual(bridge.intervalSeconds, 10)
            self.assertEqual(_database_count(self.database, "samples"), 0)
            self.assertEqual(bridge.recheckHistoryCleanup()["status"], "committed")
            self.assertFalse(bridge.historyCleanupUnknown)
            self.assertTrue(bridge.prepareClose())
        finally:
            bridge.shutdown()

    def test_real_readonly_sample_history_query_and_resource_observations(self):
        before = _working_set_bytes()
        bridge = DeviceMonitorBridge(
            enabled=True, database_path=self.database, isolated_root=self.root,
            sampler_factory=create_system_sampler, persistent_session=True,
            timer_interval_ms=3_600_000,
        )
        start_begin = time.perf_counter()
        bridge.startMonitoring()
        start_ms = (time.perf_counter() - start_begin) * 1000.0
        after_start = _working_set_bytes()
        sample_ok = bridge.state in {"waiting", "monitoring"}
        if sample_ok:
            bridge._on_timeout()
        sample_ms = bridge.lastSampleDurationMs
        after_sample = _working_set_bytes()
        bridge.pauseMonitoring()
        after_pause = _working_set_bytes()

        query_begin = time.perf_counter()
        snapshot = DeviceHistoryService(self.database).load_snapshot()
        query_ms = (time.perf_counter() - query_begin) * 1000.0
        release_begin = time.perf_counter()
        bridge.shutdown()
        release_ms = (time.perf_counter() - release_begin) * 1000.0
        after_close = _working_set_bytes()
        self.assertTrue(sample_ok, bridge.status)
        self.assertEqual(snapshot["summary"]["sample_count"], 1)
        self.assertFalse(bridge.timerActive)
        self.assertTrue(bridge._closed)
        self.assertGreaterEqual(sample_ms, 0.0)
        self.assertLess(query_ms, 15_000)

        evidence = {
            "schema_version": 1,
            "mode": "isolated persistent device session; read-only Windows sampler",
            "python_version": sys.version.split()[0],
            "platform": sys.platform,
            "monitor_start_ms": round(start_ms, 3),
            "sample_duration_ms": round(sample_ms, 3),
            "history_query_ms": round(query_ms, 3),
            "shutdown_release_ms": round(release_ms, 3),
            "working_set_bytes": {
                "before": before, "after_start": after_start,
                "after_sample": after_sample, "after_pause": after_pause,
                "after_close": after_close,
            },
            "sample_count": snapshot["summary"]["sample_count"],
            "history_rows_scanned_cap": MAX_HISTORY_SAMPLES,
            "chart_points_cap": 1000,
            "notes": "One explicit local read-only sample; no identifiers or raw device facts recorded.",
        }
        evidence_path = REPOSITORY_ROOT / "v2" / "tools" / "evidence" / "product-realuse09-performance.json"
        evidence_path.parent.mkdir(parents=True, exist_ok=True)
        evidence_path.write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    def test_qml_interval_display_and_history_limit_notices_match_actual_ranges(self):
        live = (APP_ROOT / "qml" / "pages" / "DeviceLivePanel.qml").read_text(encoding="utf-8")
        self.assertIn("textRole: \"display\"", live)
        self.assertIn("displayText: model[currentIndex].display", live)
        self.assertNotIn('displayText: "每 " + shell.deviceIntervalSeconds + " 秒"', live)
        self.assertIn("deviceMonitor.intervalPreferenceStatus", live)
        self.assertNotIn("shell.deviceIntervalPreferenceStatus", live)
        trends = (APP_ROOT / "qml" / "pages" / "DeviceTrendsPanel.qml").read_text(encoding="utf-8")
        self.assertIn("deviceTrendSampleLimitNotice", trends)
        self.assertIn("deviceTrendEventLimitNotice", trends)
        self.assertIn("最近最多 ", trends)
        self.assertIn("deviceMonitor.historyCleanupPreview", trends)
        self.assertIn('String((root.lab.preview || ({})).minimized_text || "")',
                      (APP_ROOT / "qml" / "pages" / "WindowSwitchPage.qml").read_text(encoding="utf-8"))
        from domain.device_core04 import DeviceCore04Adapter
        preview = DeviceCore04Adapter.diagnostic_package_preview()
        self.assertEqual(preview["includedCategoriesText"], "；".join(preview["includedCategories"]))
        self.assertEqual(preview["excludedCategoriesText"], "；".join(preview["excludedCategories"]))
        self.assertIn("diagnosticPackagePreview.includedCategoriesText",
                      (APP_ROOT / "qml" / "pages" / "DeviceSelfCheckPanel.qml").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
