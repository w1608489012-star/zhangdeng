from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
APP_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP_ROOT))
sys.path.insert(0, str(APP_ROOT.parents[1] / "src"))

from PySide6.QtGui import QGuiApplication
from super_brain.models import Sample
from super_brain.storage import LocalStore

from device_history_bridge import DeviceHistoryBridge
from device_monitor_bridge import DeviceMonitorBridge
from shell_bridge import ShellBridge
from domain.device_history import DeviceHistoryService, _chart_series
from domain.device_monitor import DeviceMonitorSession


class DeviceCore03RedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QGuiApplication.instance() or QGuiApplication([])

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="v2-device-core03-red-")
        self.database = Path(self.temp.name) / "isolated.sqlite3"
        LocalStore(self.database).close()

    def tearDown(self):
        self.temp.cleanup()

    def _detail(self, case_id: int, title: str) -> dict:
        return {"case": {"id": case_id, "title": title}, "notes": [], "occurrences": []}

    def test_clearing_inflight_detail_must_invalidate_late_result(self):
        bridge = DeviceHistoryBridge(enabled=True, database_path=self.database)
        bridge._request_id = 7
        bridge._active_request_id = 7
        bridge._worker = SimpleNamespace(kind="detail")
        bridge._active_token = "opaque-A"
        bridge._loading = True
        bridge._selected_token = "opaque-A"
        request_generation = bridge._generation
        request_epoch = bridge._selection_epoch

        bridge.clearHealthDetail()
        bridge._on_worker_finished(
            7, request_generation, request_epoch, "detail", self._detail(51, "过期详情"), ""
        )

        self.assertEqual(bridge.selectedHealthDetail, {}, "清空后迟到详情不得重新出现")
        bridge.shutdown()

    def test_old_case_detail_must_not_replace_new_selection(self):
        bridge = DeviceHistoryBridge(enabled=True, database_path=self.database)
        bridge._request_id = 8
        bridge._active_request_id = 8
        bridge._worker = SimpleNamespace(kind="detail")
        bridge._active_token = "token-A"
        bridge._loading = True
        bridge._case_ids = {
            "token-A": (61, bridge._generation), "token-B": (62, bridge._generation)
        }
        bridge._selected_token = "token-A"
        request_generation = bridge._generation
        request_epoch = bridge._selection_epoch
        bridge.selectHealthCase("token-B")
        started = []
        bridge._start_worker = lambda *args, **kwargs: started.append((args, kwargs))

        bridge._on_worker_finished(
            8, request_generation, request_epoch, "detail", self._detail(61, "A 的旧详情"), ""
        )

        self.assertEqual(bridge.selectedHealthDetail, {}, "A 的旧请求不得覆盖当前选择 B")
        self.assertEqual(bridge.selectedHealthToken, "token-B")
        self.assertEqual(len(started), 1)
        self.assertEqual(started[0][0][:2], ("detail", 62))
        bridge.shutdown()

    def test_new_refresh_generation_discards_old_snapshot_and_restarts_latest(self):
        bridge = DeviceHistoryBridge(enabled=True, database_path=self.database)
        bridge._health_cases = [{"title": "旧列表"}]
        bridge._request_id = 9
        bridge._active_request_id = 9
        bridge._worker = SimpleNamespace(kind="snapshot")
        bridge._active_token = ""
        bridge._loading = True
        request_generation = bridge._generation
        request_epoch = bridge._selection_epoch
        started = []
        bridge._start_worker = lambda *args, **kwargs: started.append((args, kwargs))

        bridge.refresh()
        bridge._on_worker_finished(
            9, request_generation, request_epoch, "snapshot",
            {"health_cases": [{"id": 99, "title": "迟到列表"}], "summary": {}}, "",
        )

        self.assertEqual(bridge.healthCases[0]["title"], "旧列表")
        self.assertEqual(started[0][0], ("snapshot", None))
        bridge.shutdown()

    def test_trend_series_keeps_real_time_coordinates_and_gap_after_downsampling(self):
        store = LocalStore(self.database)
        start = datetime(2026, 11, 19, tzinfo=timezone.utc)
        for index in range(1001):
            seconds = index * 10 + (120 if index >= 600 else 0)
            cpu = None if index == 500 else 20.0 + (index % 5)
            sample = Sample(
                collected_at=start + timedelta(seconds=seconds),
                monotonic_seconds=float(seconds),
                cpu_name="Synthetic CPU",
                cpu_percent=cpu,
                cpu_frequency_ghz=2.4,
                memory_total_bytes=8 * 1024**3,
                memory_percent=45.0,
                power_state="plugged_in",
                unavailable_reasons={"cpu_percent": "synthetic missing"} if cpu is None else {},
            )
            store.record_sample(sample)
        store.close()

        summary = DeviceHistoryService(self.database).load_snapshot()["summary"]
        series = summary["sample_series"]
        self.assertEqual(len(series), 1000)
        self.assertTrue(all("timestamp_epoch" in point for point in series))
        self.assertTrue(all("break_before_cpu_percent" in point for point in series))
        skipped_missing = next(point for point in series if point["time"] == (start + timedelta(seconds=5010)).isoformat())
        self.assertTrue(skipped_missing["break_before_cpu_percent"],
                        "下采样漏过的 CPU 缺失样本必须保留断点")
        self.assertFalse(skipped_missing["break_before_memory_percent"],
                         "CPU 缺失不应误断连续有效的内存序列")
        after_gap = next(point for point in series if point["time"] == (start + timedelta(seconds=6120)).isoformat())
        self.assertTrue(after_gap["break_before_memory_percent"], "原始采样空档应在图中断线")
        self.assertEqual(summary["sample_count"], 1001)
        self.assertEqual(summary["sample_series_limited"], True)

    def test_chart_series_breaks_repeated_and_invalid_timestamps(self):
        base = datetime(2026, 11, 19, tzinfo=timezone.utc)
        def row(time_value):
            return {
                "collected_at_utc": time_value,
                "cpu_percent": 20.0,
                "cpu_frequency_ghz": None,
                "memory_percent": 40.0,
                "power_state": "plugged_in",
            }
        series = _chart_series([
            row(base.isoformat()),
            row(base.isoformat()),
            row("not-a-timestamp"),
        ], 3, 10)
        self.assertFalse(series[0]["break_before_cpu_percent"])
        self.assertTrue(series[1]["break_before_cpu_percent"])
        self.assertFalse(series[1]["timestamp_epoch"] is None)
        self.assertFalse(series[2]["timestamp_valid"])
        self.assertIsNone(series[2]["timestamp_epoch"])

    def test_health_note_append_confirmation_and_resolution_are_distinct(self):
        session = DeviceMonitorSession(self.database, sampler_factory=lambda: None)
        try:
            case_id = session.create_manual_observation(
                "合成观察", "性能观察", "合成问题描述", "初始观察"
            )
            observation_id = session.append_health_note(case_id, "observation", "持续观察")
            action_id = session.append_health_note(case_id, "action", "已人工重新插拔电源线")
            result_id = session.append_health_note(case_id, "result", "观察结果未变化")
            question_id = session.append_health_note(case_id, "question", "是否仍有异常？")

            with self.assertRaises(ValueError):
                session.confirm_health_question(case_id, observation_id)
            with self.assertRaises(ValueError):
                session.confirm_health_question(case_id + 100, question_id)
            self.assertEqual(session.confirm_health_question(case_id, question_id), "confirmed")
            self.assertEqual(session.confirm_health_question(case_id, question_id), "already_confirmed")

            session.append_health_note(case_id, "question", "另一个问题仍待确认")
            before_resolved = session.store.connection.execute(
                "SELECT resolved_at_utc FROM health_cases WHERE id = ?", (case_id,)
            ).fetchone()[0]
            self.assertIsNone(before_resolved)
            self.assertEqual(session.resolve_health_case(case_id), "resolved")
            first_resolved_at = session.store.connection.execute(
                "SELECT resolved_at_utc FROM health_cases WHERE id = ?", (case_id,)
            ).fetchone()[0]
            self.assertTrue(first_resolved_at)
            self.assertEqual(session.resolve_health_case(case_id), "already_resolved")
            self.assertEqual(session.store.connection.execute(
                "SELECT resolved_at_utc FROM health_cases WHERE id = ?", (case_id,)
            ).fetchone()[0], first_resolved_at)
            questions = session.store.connection.execute(
                "SELECT content, resolved_at_utc FROM health_notes WHERE health_case_id = ? AND note_kind = 'question'",
                (case_id,),
            ).fetchall()
            states = {row[0]: row[1] for row in questions}
            self.assertIsNotNone(states["是否仍有异常？"])
            self.assertIsNone(states["另一个问题仍待确认"])
            rows = session.store.health_notes(case_id)
            self.assertEqual(len(rows), 6)
            self.assertEqual({row["note_kind"] for row in rows}, {"observation", "action", "result", "question"})
            self.assertIn(observation_id, [row["id"] for row in rows])
            self.assertIn(action_id, [row["id"] for row in rows])
            self.assertIn(result_id, [row["id"] for row in rows])
        finally:
            session.close()

    def test_bridge_rechecks_commit_after_errors_without_duplicate_write(self):
        monitor = DeviceMonitorBridge(
            enabled=True, database_path=self.database, sampler_factory=lambda: None
        )
        try:
            self.assertTrue(monitor.createManualObservation("Synthetic", "Other", "details", "observation"))
            case_id = monitor.take_last_created_case_id()
            self.assertIsNotNone(case_id)
            session = monitor._ensure_session()
            original_append = session.append_health_note

            def commit_then_raise(case, kind, content):
                original_append(case, kind, content)
                raise OSError("synthetic post-commit interruption")

            with patch.object(session, "append_health_note", side_effect=commit_then_raise):
                self.assertTrue(monitor.append_health_note_internal(case_id, "question", "Synthetic question"))
            self.assertIn("重新读取", monitor.healthOperationStatus)
            self.assertEqual(session.store.connection.execute(
                "SELECT COUNT(*) FROM health_notes WHERE health_case_id = ? AND content = ?",
                (case_id, "Synthetic question"),
            ).fetchone()[0], 1)
            question_id = int(session.store.connection.execute(
                "SELECT id FROM health_notes WHERE health_case_id = ? AND content = ?",
                (case_id, "Synthetic question"),
            ).fetchone()[0])

            original_confirm = session.confirm_health_question

            def confirm_then_raise(case, note):
                original_confirm(case, note)
                raise OSError("synthetic confirmation reply interruption")

            with patch.object(session, "confirm_health_question", side_effect=confirm_then_raise):
                self.assertTrue(monitor.confirm_health_question_internal(case_id, question_id))
            self.assertIn("重新读取", monitor.healthOperationStatus)
            self.assertEqual(session.store.connection.execute(
                "SELECT COUNT(*) FROM health_notes WHERE id = ? AND resolved_at_utc IS NOT NULL",
                (question_id,),
            ).fetchone()[0], 1)
        finally:
            monitor.shutdown()

    def test_non_lab_bridge_rejects_health_writes_without_creating_database(self):
        path = Path(self.temp.name) / "demo-must-not-exist.sqlite3"
        monitor = DeviceMonitorBridge(enabled=False, database_path=None, sampler_factory=lambda: None)
        try:
            self.assertFalse(monitor.append_health_note_internal(1, "question", "blocked"))
            self.assertFalse(monitor.confirm_health_question_internal(1, 1))
            self.assertFalse(monitor.resolve_health_case_internal(1))
            self.assertFalse(path.exists())
        finally:
            monitor.shutdown()

    def test_history_updates_use_dedicated_shell_notification(self):
        shell = ShellBridge()
        history = DeviceHistoryBridge(enabled=False, database_path=None)
        shell.attach_device_history(history)
        shell_updates = []
        history_updates = []
        shell.changed.connect(lambda: shell_updates.append(True))
        shell.deviceHistoryChanged.connect(lambda: history_updates.append(True))
        try:
            history.changed.emit()
            self.assertEqual(history_updates, [True])
            self.assertEqual(shell_updates, [],
                             "history refresh must not invalidate unrelated shell bindings")
        finally:
            history.shutdown()
    def test_history_completion_is_not_published_before_worker_thread_stops(self):
        bridge = DeviceHistoryBridge(enabled=True, database_path=self.database)
        completed_thread_states = []

        def observe_completion():
            if not bridge.loading:
                thread = bridge._thread
                completed_thread_states.append(thread.isRunning() if thread is not None else False)

        bridge.changed.connect(observe_completion)
        try:
            bridge.refresh()
            deadline = time.monotonic() + 5
            while bridge.loading and time.monotonic() < deadline:
                self.app.processEvents()
                time.sleep(0.002)
            self.app.processEvents()
            self.assertFalse(bridge.loading, "history refresh did not finish")
            self.assertTrue(completed_thread_states)
            self.assertFalse(any(completed_thread_states),
                             "QML completion notification must follow worker thread exit")
        finally:
            bridge.shutdown()
    def test_history_worker_starter_exists_and_closes_without_restarting(self):
        bridge = DeviceHistoryBridge(enabled=True, database_path=self.database)
        try:
            self.assertTrue(callable(getattr(bridge, "_start_worker", None)),
                            "history refresh needs its dedicated worker starter")
            bridge.refresh()
            deadline = time.monotonic() + 5
            while bridge.loading and time.monotonic() < deadline:
                self.app.processEvents()
                time.sleep(0.002)
            self.app.processEvents()
            self.assertFalse(bridge.loading)
            self.assertEqual(bridge._thread_pool.activeThreadCount(), 0,
                             "completion is published only after the pool worker stops")
        finally:
            bridge.shutdown()
            self.assertFalse(bridge._thread is not None and bridge._thread.isRunning())
    def test_repeated_history_refreshes_dispatch_once_and_finish_cleanly(self):
        calls = []

        class CountingHistory:
            def __init__(self, _path, cancel_event=None):
                self.cancel_event = cancel_event
                calls.append("open")

            def load_snapshot(self):
                return {
                    "summary": {"sample_count": 0, "read_duration_ms": 0.0},
                    "health_cases": [],
                    "health_case_total": 0,
                    "health_cases_limited": False,
                }

            def load_case_detail(self, _case_id):
                raise AssertionError("snapshot refresh must not load a case detail")

        bridge = DeviceHistoryBridge(enabled=True, database_path=self.database)
        try:
            with patch("device_history_bridge.DeviceHistoryService", CountingHistory):
                for _ in range(8):
                    bridge.refresh()
                    deadline = time.monotonic() + 5
                    while bridge.loading and time.monotonic() < deadline:
                        self.app.processEvents()
                        time.sleep(0.002)
                    self.assertFalse(bridge.loading, "history refresh did not finish")
                    if bridge._thread is not None:
                        self.assertTrue(bridge._thread.wait(1000), "worker thread did not stop")
                    self.app.processEvents()
            self.assertEqual(len(calls), 8, "each request must start exactly one reader")
        finally:
            bridge.shutdown()
    def test_expired_opaque_tokens_cannot_resolve_to_another_record(self):
        bridge = DeviceHistoryBridge(enabled=True, database_path=self.database)
        bridge._case_ids = {"opaque-case-A": (71, bridge._generation)}
        bridge._note_ids = {"opaque-note-A": (91, 71, bridge._generation, "opaque-case-A")}
        bridge._selected_token = "opaque-case-A"
        bridge._selected_detail = {"case": {"title": "synthetic"}}
        self.assertEqual(bridge.case_id_for_token("opaque-case-A"), 71)
        self.assertEqual(bridge.note_id_for_token("opaque-case-A", "opaque-note-A"), (91, 71))
        bridge.refresh()
        self.assertIsNone(bridge.case_id_for_token("opaque-case-A"))
        self.assertIsNone(bridge.note_id_for_token("opaque-case-A", "opaque-note-A"))
        bridge.shutdown()

    def test_invalid_notes_and_resolved_cases_do_not_write(self):
        session = DeviceMonitorSession(self.database, sampler_factory=lambda: None)
        try:
            case_id = session.create_manual_observation("合成观察", "其他", "内容", "记录")
            before = session.store.connection.total_changes
            for kind, content in (("question", "  "), ("not-a-kind", "文本")):
                with self.assertRaises(ValueError):
                    session.append_health_note(case_id, kind, content)
            self.assertEqual(session.store.connection.total_changes, before)
            session.resolve_health_case(case_id)
            before = session.store.connection.total_changes
            with self.assertRaises(ValueError):
                session.append_health_note(case_id, "observation", "不应写入已解决记录")
            self.assertEqual(session.store.connection.total_changes, before)
        finally:
            session.close()


if __name__ == "__main__":
    unittest.main()
