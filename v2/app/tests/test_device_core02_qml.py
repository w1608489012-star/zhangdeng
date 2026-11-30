import os
import sqlite3
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
APP_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP_ROOT))
sys.path.insert(0, str(APP_ROOT.parents[1] / "src"))

from PySide6.QtCore import QObject, QCoreApplication, QPoint, QPointF, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuickControls2 import QQuickStyle
from PySide6.QtTest import QTest

from command_nav_bridge import CommandNavigationBridge
from device_history_bridge import DeviceHistoryBridge
from device_monitor_bridge import DeviceMonitorBridge
from device_core04_bridge import DeviceCore04Bridge
from domain.device_history import ReadOnlyLocalStore
from domain.device_core04 import DeviceCore04Adapter
from file_rename_preview_bridge import FileRenamePreviewBridge
from file_search_bridge import FileSearchBridge
from file_task_history_bridge import FileTaskHistoryBridge
from plan_preview_bridge import PlanPreviewBridge
from shell_bridge import ShellBridge
from workspace_core_bridge import WorkspaceCoreBridge
from super_brain.models import Sample
from super_brain.storage import LocalStore
from workspace_history_bridge import WorkspaceHistoryBridge


class _NoReadSampler:
    def __init__(self):
        self.sample_calls = 0
        self.fact_calls = 0

    def reset(self):
        pass

    def sample(self):
        self.sample_calls += 1
        raise AssertionError("manual notes must not start monitoring")

    def device_facts(self):
        self.fact_calls += 1
        raise AssertionError("manual notes must not refresh device facts")


class _ProfileSampler:
    def __init__(self):
        self.reads = iter((
            {"manufacturer": ("Synthetic vendor", "Synthetic source")},
            {},
        ))

    def reset(self):
        pass

    def sample(self):
        raise AssertionError("profile refresh must not start sampling")

    def device_facts(self):
        return next(self.reads)


class DeviceCore02QmlTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        QQuickStyle.setStyle("Basic")
        cls.app = QGuiApplication.instance() or QGuiApplication([])

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="v2-device-core02-qml-")
        self.database_path = Path(self.temporary.name) / "isolated.sqlite3"
        LocalStore(self.database_path).close()
        self.shell = ShellBridge(session_mode="isolated_devicelab")
        self.core = WorkspaceCoreBridge()
        self.command = CommandNavigationBridge(None, self.core, self.shell)
        self.plan = PlanPreviewBridge(None)
        self.workspace_history = WorkspaceHistoryBridge(None)
        self.search = FileSearchBridge(None, self.shell)
        self.rename = FileRenamePreviewBridge(None, self.search, self.shell)
        self.file_history = FileTaskHistoryBridge(None, self.search)
        self.sampler_instances = []
        def sampler_factory():
            sampler = _NoReadSampler()
            self.sampler_instances.append(sampler)
            return sampler
        self.device = DeviceMonitorBridge(
            enabled=True,
            database_path=self.database_path,
            sampler_factory=sampler_factory,
        )
        self.history = DeviceHistoryBridge(enabled=True, database_path=self.database_path)
        self.device_core04 = DeviceCore04Bridge(DeviceCore04Adapter(
            isolated_root=Path(self.temporary.name), database_path=self.database_path,
        ))
        self.shell.attach_device_monitor(self.device)
        self.shell.attach_device_history(self.history)
        self.engine = QQmlApplicationEngine()
        self.qml_warnings = []
        self.engine.warnings.connect(lambda errors: self.qml_warnings.extend(error.toString() for error in errors))
        context = self.engine.rootContext()
        context.setContextProperty("shell", self.shell)
        context.setContextProperty("workspaceCore", self.core)
        context.setContextProperty("commandNav", self.command)
        context.setContextProperty("planPreview", self.plan)
        context.setContextProperty("workspaceHistory", self.workspace_history)
        context.setContextProperty("fileSearch", self.search)
        context.setContextProperty("fileRenamePreview", self.rename)
        context.setContextProperty("fileTaskHistory", self.file_history)
        context.setContextProperty("deviceCore04", self.device_core04)
        context.setContextProperty("deviceMonitor", self.device)
        self.engine.load((APP_ROOT / "qml" / "App.qml").as_uri())
        self.assertTrue(self.engine.rootObjects(), "App.qml did not create a QQuickWindow")
        self.window = self.engine.rootObjects()[0]
        self._device_qml_refs = {}
        self._device_page_ref = None
        self.window.show()
        QCoreApplication.processEvents()

    def tearDown(self):
        self.history.shutdown()
        self.device_core04.shutdown()
        self.device.shutdown()
        self.window.close()
        self.engine.clearComponentCache()
        self.engine.deleteLater()
        self.core.close()
        QCoreApplication.processEvents()
        self.temporary.cleanup()

    def find(self, name):
        if self.shell.currentPage == "device":
            loader = self.window.findChild(QObject, "pageLoader")
            deadline = time.monotonic() + 2
            page = loader.property("item") if loader is not None else None
            while (page is None or page.objectName() != "devicePage") and time.monotonic() < deadline:
                QCoreApplication.processEvents()
                QTest.qWait(2)
                page = loader.property("item") if loader is not None else None
            # Keep a Python reference to the active Loader item. The QML
            # Loader owns it; retaining the wrapper avoids PySide handing a
            # short-lived wrapper for a child while a queued onLoaded callback
            # is still settling.
            self._device_page_ref = page
            QCoreApplication.processEvents()
            QTest.qWait(2)
            current = page.findChild(QObject, name) if page is not None else None
            if current is not None:
                self._device_qml_refs[name] = current
                return current
        item = self.window.findChild(QObject, name)
        if item is None:
            stack = [self.window.contentItem()]
            while stack and item is None:
                current = stack.pop()
                if current.objectName() == name:
                    item = current
                    break
                stack.extend(current.childItems())
        self.assertIsNotNone(item, "QML object not found: " + name)
        return item

    def click_item(self, item):
        point = item.mapToScene(QPointF(item.width() / 2, item.height() / 2))
        target_window = item.window() or self.window
        QTest.mouseClick(
            target_window,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            QPoint(round(point.x()), round(point.y())),
        )
        QCoreApplication.processEvents()

    def _health_database_snapshot(self):
        store = ReadOnlyLocalStore.open_existing(self.database_path)
        connection = store.connection
        try:
            cases = connection.execute(
                "SELECT id, status, updated_at_utc, resolved_at_utc FROM health_cases ORDER BY id"
            ).fetchall()
            notes = connection.execute(
                "SELECT id, health_case_id, note_kind, content, resolved_at_utc "
                "FROM health_notes ORDER BY id"
            ).fetchall()
            return tuple(cases), tuple(notes)
        finally:
            store.close()

    def wait_history(self):
        QCoreApplication.processEvents()
        deadline = time.monotonic() + 8
        while self.history.loading and time.monotonic() < deadline:
            QTest.qWait(5)
            QCoreApplication.processEvents()
        thread = self.history._thread
        self.assertFalse(self.history.loading, f"history reader did not finish: status={self.history.status!r} pending_refresh={self.history._pending_refresh} pending_case={self.history._pending_case_id} thread_running={thread.isRunning() if thread else None}")

    def test_manual_record_visible_save_reread_detail_and_clear_on_tab_change(self):
        self.shell.navigate("device")
        sections = self.find("deviceSectionTabs")
        sections.setProperty("currentIndex", 2)
        QCoreApplication.processEvents()
        self.wait_history()

        title = self.find("deviceObservationTitle")
        title.setProperty("text", "风扇观察")
        self.find("deviceObservationDetails").setProperty("text", "空闲时听到合成测试风扇声。")
        self.find("deviceObservationNote").setProperty("text", "再次观察时声音仍存在。")
        QCoreApplication.processEvents()
        save = self.find("deviceObservationSaveButton")
        ancestors=[]; current=save
        while current is not None:
            ancestors.append((current.objectName(), current.isEnabled(), current.property("enabled")))
            current=current.parentItem()
        self.assertTrue(save.property("enabled"), f"mode={self.shell.deviceHistoryEnabled} loading={self.shell.deviceHistoryLoading} title_len={len(title.property('text'))} details_len={len(self.find('deviceObservationDetails').property('text'))} note_len={len(self.find('deviceObservationNote').property('text'))} ancestors={ancestors} formValid={save.property('formValid')} modeAllowsSave={save.property('modeAllowsSave')}")
        self.click_item(save)

        self.wait_history()
        self.assertEqual(len(self.history.healthCases), 1)
        row = self.history.healthCases[0]
        self.assertEqual(row["title"], "风扇观察")
        self.assertEqual(row["provenance"], "manual")
        self.assertEqual(row["status_label"], "待观察")
        self.assertNotIn("id", row)
        self.assertTrue(self.history.selectedHealthDetail)
        detail_case = self.history.selectedHealthDetail["case"]
        self.assertEqual(detail_case["title"], "风扇观察")
        self.assertNotIn("id", detail_case)
        self.assertTrue(self.find("deviceHealthDetailCard").isVisible())
        self.assertEqual(title.property("text"), "")
        self.assertTrue(self.sampler_instances)
        self.assertEqual(self.sampler_instances[0].sample_calls, 0)
        self.assertEqual(self.sampler_instances[0].fact_calls, 0)

        sections.setProperty("currentIndex", 1)
        QCoreApplication.processEvents()
        self.assertFalse(self.history.selectedHealthDetail)
        self.assertFalse(self.find("deviceHealthDetailCard").isVisible())
        self.history.shutdown()
        self.device.shutdown()

    def test_trend_panel_is_reachable_and_default_mode_never_enables_history(self):
        self.shell.navigate("device")
        self.find("deviceSectionTabs").setProperty("currentIndex", 1)
        QCoreApplication.processEvents()
        self.wait_history()
        self.assertTrue(self.find("deviceTrendsPanel").isVisible())
        self.assertTrue(self.find("deviceHistoryRefreshButton").property("enabled"))

        default_shell = ShellBridge(session_mode="demo")
        default_history = DeviceHistoryBridge(enabled=False, database_path=None)
        default_shell.attach_device_history(default_history)
        self.assertFalse(default_shell.deviceHistoryEnabled)
        self.assertFalse(default_history.loading)
        default_history.shutdown()

    def test_trend_chart_positions_points_by_real_timestamps(self):
        self.shell.navigate("device")
        self.find("deviceSectionTabs").setProperty("currentIndex", 1)
        QCoreApplication.processEvents()
        self.wait_history()
        chart = self.find("deviceCpuTrendChart")
        chart.setProperty("renderEnabled", False)  # offscreen binding test, not rasterization
        chart.setProperty("points", [
            {"timestamp_epoch": 100.0, "timestamp_valid": True, "cpu_percent": 10.0,
             "break_before_cpu_percent": False},
            {"timestamp_epoch": 120.0, "timestamp_valid": True, "cpu_percent": 20.0,
             "break_before_cpu_percent": False},
            {"timestamp_epoch": 200.0, "timestamp_valid": True, "cpu_percent": 30.0,
             "break_before_cpu_percent": False},
        ])
        QCoreApplication.processEvents()
        positions = chart.property("normalizedTimePositions").toVariant()
        self.assertEqual(len(positions), 3)
        self.assertAlmostEqual(float(positions[0]), 0.0)
        self.assertAlmostEqual(float(positions[1]), 0.2)
        self.assertAlmostEqual(float(positions[2]), 1.0)
        self.assertEqual(float(chart.property("timeRangeStart")), 100.0)
        self.assertEqual(float(chart.property("timeRangeEnd")), 200.0)

    def test_health_question_confirmation_cancel_and_resolution_are_separate(self):
        self.shell.navigate("device")
        self.find("deviceSectionTabs").setProperty("currentIndex", 2)
        QCoreApplication.processEvents()
        self.assertTrue(self.shell.saveDeviceObservation(
            "合成问题记录", "性能观察", "观察到合成设备状态变化。", "初次人工观察。"
        ))
        self.wait_history()
        detail = self.history.selectedHealthDetail
        self.assertTrue(detail)
        self.assertNotIn("id", detail["case"])

        kind = self.find("deviceHealthNoteKind")
        kind.setProperty("currentIndex", 3)
        self.find("deviceHealthContinueNoteText").setProperty("text", "是否需要进一步观察？")
        QCoreApplication.processEvents()
        note_save = self.find("deviceHealthContinueNoteSaveButton")
        self.assertTrue(note_save.property("enabled"),
                        f"selected={self.history.selectedHealthToken!r} loading={self.history.loading} text_len={len(self.find('deviceHealthContinueNoteText').property('text'))}")
        previous_status = self.shell.deviceHealthOperationStatus
        note_save.clicked.emit()
        QCoreApplication.processEvents()
        self.assertNotEqual(self.shell.deviceHealthOperationStatus, previous_status,
                            "QML note action did not reach the isolated write bridge")
        self.wait_history()
        detail = self.history.selectedHealthDetail
        self.assertEqual(self.history.healthCases[0]["status"], "open")
        self.assertIn("question", [note["note_kind"] for note in detail["notes"]],
                      f"operation_status={self.shell.deviceHealthOperationStatus!r} history_status={self.history.status!r} notes={detail['notes']!r}")
        question = next(note for note in detail["notes"] if note["note_kind"] == "question")
        self.assertTrue(question["pending_confirmation"])
        self.assertNotIn("id", question)
        self.assertTrue(question["token"])

        case_count_before = len(detail["notes"])
        confirm_button = self.find("deviceHealthConfirmQuestionButton_" + question["token"])
        before_cancel = self._health_database_snapshot()
        confirm_button.clicked.emit()
        QCoreApplication.processEvents()
        confirm_dialog = self.find("deviceHealthConfirmQuestionDialog")
        button_point = confirm_button.mapToScene(QPointF(confirm_button.width() / 2, confirm_button.height() / 2))
        self.assertTrue(confirm_dialog.property("visible"),
                        f"confirm button not activated y={button_point.y()} window={self.window.height()} scroll={self.find('deviceHealthVerticalScrollBar').property('position')} visible={confirm_button.isVisible()} enabled={confirm_button.isEnabled()}")
        self.find("deviceHealthConfirmCancelButton").clicked.emit()
        QCoreApplication.processEvents()
        self.assertFalse(confirm_dialog.property("visible"))
        self.assertEqual(self._health_database_snapshot(), before_cancel,
                         "取消确认对话框不得改动 SQLite 事实")
        self.assertEqual(len(self.history.selectedHealthDetail["notes"]), case_count_before)
        pending = next(note for note in self.history.selectedHealthDetail["notes"]
                       if note["note_kind"] == "question")
        self.assertTrue(pending["pending_confirmation"])

        self.find("deviceHealthConfirmQuestionButton_" + pending["token"]).clicked.emit()
        QCoreApplication.processEvents()
        self.find("deviceHealthConfirmAcceptButton").clicked.emit()
        QCoreApplication.processEvents()
        self.wait_history()
        detail = self.history.selectedHealthDetail
        confirmed = next(note for note in detail["notes"] if note["note_kind"] == "question")
        self.assertFalse(confirmed["pending_confirmation"])
        self.assertEqual(detail["case"]["status"], "open")

        self.find("deviceHealthResolveCaseButton").clicked.emit()
        QCoreApplication.processEvents()
        self.assertTrue(self.find("deviceHealthResolveCaseDialog").property("visible"))
        self.find("deviceHealthResolveAcceptButton").clicked.emit()
        QCoreApplication.processEvents()
        self.wait_history()
        detail = self.history.selectedHealthDetail
        self.assertEqual(detail["case"]["status"], "resolved")
        self.assertFalse(next(note for note in detail["notes"] if note["note_kind"] == "question")
                         ["pending_confirmation"])
        self.assertIn("已解决", detail["case"]["status_label"])

    def test_trend_panel_renders_real_v1_summary_and_keeps_missing_values_as_gaps(self):
        base = datetime(2026, 11, 18, tzinfo=timezone.utc)
        store = LocalStore(self.database_path)
        store.record_sample(Sample(
            collected_at=base, monotonic_seconds=0.0, cpu_name="Synthetic CPU",
            cpu_percent=20.0, cpu_frequency_ghz=None, memory_total_bytes=8 * 1024**3,
            memory_percent=40.0, power_state="plugged_in",
            unavailable_reasons={"cpu_frequency_ghz": "synthetic missing"},
        ))
        store.record_sample(Sample(
            collected_at=base + timedelta(seconds=40), monotonic_seconds=40.0,
            cpu_name="Synthetic CPU", cpu_percent=None, cpu_frequency_ghz=2.4,
            memory_total_bytes=8 * 1024**3, memory_percent=44.0,
            power_state="unplugged", unavailable_reasons={"cpu_percent": "synthetic missing"},
        ))
        store.close()

        self.history.shutdown()
        self.history = DeviceHistoryBridge(
            enabled=True, database_path=self.database_path, synthetic_fixture=True
        )
        self.shell.attach_device_history(self.history)
        self.shell.navigate("device")
        # Offscreen tests verify data/axis bindings, not Canvas rasterization.
        for chart_name in ("deviceCpuTrendChart", "deviceMemoryTrendChart", "deviceFrequencyTrendChart"):
            self.find(chart_name).setProperty("renderEnabled", False)
        self.find("deviceSectionTabs").setProperty("currentIndex", 1)
        self.wait_history()

        self.assertEqual(self.shell.deviceTrendSummary["sample_count"], 2)
        self.assertIn("合成测试夹具", self.shell.deviceHistorySourceLabel)
        self.assertIn("CPU 有效 1 / 缺失 1", self.find("deviceTrendDataCounts").property("text"))
        self.assertEqual(self.shell.deviceTrendSummary["sample_series"][1]["cpu_percent"], None)
        self.assertTrue(self.find("deviceCpuTrendChart").isVisible())
        self.assertFalse(self.find("deviceFrequencyUnavailableCard").isVisible())

    def test_trend_sample_limit_notice_tracks_sample_series_not_health_list(self):
        self.shell.navigate("device")
        self.find("deviceSectionTabs").setProperty("currentIndex", 1)
        QCoreApplication.processEvents()
        self.wait_history()
        notice = self.find("deviceTrendSampleLimitNotice")
        scenarios = (
            (True, False, True),
            (False, True, False),
            (True, True, True),
            (False, False, False),
        )
        for sample_limited, health_limited, expected in scenarios:
            self.history._summary = {"sample_series_limited": sample_limited}
            self.history._health_cases_limited = health_limited
            self.history.changed.emit()
            QCoreApplication.processEvents()
            self.assertEqual(
                notice.property("visible"), expected,
                f"sample_limited={sample_limited} health_limited={health_limited}",
            )

    def test_device_page_and_live_panel_object_names_are_unique(self):
        self.shell.navigate("device")
        QCoreApplication.processEvents()
        matches = self.window.findChildren(QObject, "devicePage")
        self.assertEqual(len(matches), 1)
        self.assertIsNotNone(self.window.findChild(QObject, "deviceLivePanel"))
        tabs = self.find("deviceSectionTabs")
        tabs.setProperty("currentIndex", 0)
        QCoreApplication.processEvents()
        self.assertTrue(str(self.find("deviceIntervalLabel").property("text")))
        tabs.setProperty("currentIndex", 1)
        QCoreApplication.processEvents()
        self.wait_history()
        cleanup = self.find("deviceHistoryCleanupConfirmation")
        cleanup.open()
        QCoreApplication.processEvents()
        cleanup_summary = self.find("deviceHistoryCleanupConfirmationSummary")
        self.assertIn("未知时间", str(cleanup_summary.property("text")))
        cleanup.close()
        tabs.setProperty("currentIndex", 3)
        QCoreApplication.processEvents()
        package = self.find("diagnosticPackageConfirm")
        package.open()
        QCoreApplication.processEvents()
        included = self.find("diagnosticPackageIncludedCategories")
        excluded = self.find("diagnosticPackageExcludedCategories")
        self.assertTrue(str(included.property("text")).startswith("包含："))
        self.assertTrue(str(excluded.property("text")).startswith("排除："))
        package.close()
        context = self.engine.rootContext()
        context.setContextProperty("deviceMonitor", None)
        context.setContextProperty("deviceCore04", None)
        QCoreApplication.processEvents()
        self.assertTrue(str(self.find("deviceIntervalLabel").property("text")))
        self.assertIn("未接入", str(self.find("localDeviceDiagnosticsStatus").property("text")))
        self.assertFalse(any("TypeError" in warning or "Unable to assign undefined" in warning
                             for warning in self.qml_warnings), self.qml_warnings)

    def test_route_leave_invalidates_inflight_health_detail_and_confirmation_dialog(self):
        entered = threading.Event()
        release = threading.Event()
        service_module = __import__("domain.device_history", fromlist=["DeviceHistoryService"])
        original = service_module.DeviceHistoryService.load_case_detail

        def delayed_detail(service, case_id):
            entered.set()
            release.wait(3)
            return original(service, case_id)

        self.shell.navigate("device")
        self.find("deviceSectionTabs").setProperty("currentIndex", 2)
        QCoreApplication.processEvents()
        self.assertTrue(self.shell.saveDeviceObservation(
            "合成记录", "性能观察", "合成说明", "合成观察笔记",
        ))
        self.wait_history()
        store = ReadOnlyLocalStore.open_existing(self.database_path)
        try:
            numeric_id = int(store.connection.execute(
                "SELECT id FROM health_cases ORDER BY id DESC LIMIT 1"
            ).fetchone()[0])
        finally:
            store.close()
        writable = LocalStore(self.database_path)
        note_id = writable.add_health_note(
            numeric_id, "question", "合成待确认问题", evidence_source="synthetic",
        )
        writable.close()
        self.history.refresh()
        self.wait_history()
        token = self.history.healthCases[0]["token"]

        with patch.object(service_module.DeviceHistoryService, "load_case_detail", delayed_detail):
            self.history.selectHealthCase(token)
            self.assertTrue(entered.wait(2))
            self.shell.navigate("home")
            QCoreApplication.processEvents()
            self.assertFalse(self.history._view_active)
            self.assertFalse(self.history.selectedHealthDetail)
            release.set()
            self.wait_history()
            QCoreApplication.processEvents()
            self.assertFalse(self.history.selectedHealthDetail)
            self.assertEqual(self.history.selectedHealthToken, "")

    def test_confirmation_dialog_closes_when_selected_identity_is_cleared(self):
        self.shell.navigate("device")
        self.find("deviceSectionTabs").setProperty("currentIndex", 2)
        QCoreApplication.processEvents()
        self.assertTrue(self.shell.saveDeviceObservation(
            "合成问题", "其他", "合成详情", "初次观察",
        ))
        self.wait_history()
        writable = LocalStore(self.database_path)
        actual_id = int(writable.connection.execute(
            "SELECT id FROM health_cases ORDER BY id DESC LIMIT 1"
        ).fetchone()[0])
        writable.add_health_note(actual_id, "question", "合成待确认", evidence_source="synthetic")
        writable.close()
        self.history.refresh()
        self.wait_history()
        token = self.history.healthCases[0]["token"]
        self.history.selectHealthCase(token)
        self.wait_history()
        question = next(note for note in self.history.selectedHealthDetail["notes"]
                        if note["note_kind"] == "question")
        before = self._health_database_snapshot()
        self.find("deviceHealthConfirmQuestionButton_" + question["token"]).clicked.emit()
        QCoreApplication.processEvents()
        dialog = self.find("deviceHealthConfirmQuestionDialog")
        self.assertTrue(dialog.property("visible"))
        self.history.clearHealthDetail()
        QCoreApplication.processEvents()
        self.assertFalse(dialog.property("visible"))
        self.assertEqual(self._health_database_snapshot(), before)

    def test_health_note_drafts_stay_bound_to_each_case_across_selection_and_route(self):
        self.shell.navigate("device")
        self.find("deviceSectionTabs").setProperty("currentIndex", 2)
        QCoreApplication.processEvents()
        self.wait_history()
        self.assertTrue(self.shell.saveDeviceObservation(
            "合成记录 A", "其他", "详情 A", "观察 A",
        ))
        self.wait_history()
        self.assertTrue(self.shell.saveDeviceObservation(
            "合成记录 B", "其他", "详情 B", "观察 B",
        ))
        self.wait_history()
        rows = {row["title"]: row["token"] for row in self.history.healthCases}
        self.history.selectHealthCase(rows["合成记录 A"])
        self.wait_history()
        text = self.find("deviceHealthContinueNoteText")
        text.setProperty("text", "A 的合成暂存草稿")
        self.assertEqual(self.history.healthNoteDraft(rows["合成记录 A"]), "A 的合成暂存草稿")

        self.history.selectHealthCase(rows["合成记录 B"])
        self.wait_history()
        self.assertEqual(text.property("text"), "", "case B must not inherit case A draft")
        text.setProperty("text", "B 的合成暂存草稿")
        self.assertEqual(self.history.healthNoteDraft(rows["合成记录 A"]), "A 的合成暂存草稿")
        self.assertEqual(self.history.healthNoteDraft(rows["合成记录 B"]), "B 的合成暂存草稿")

        self.shell.navigate("home")
        QCoreApplication.processEvents()
        self.shell.navigate("device")
        self.find("deviceSectionTabs").setProperty("currentIndex", 2)
        QCoreApplication.processEvents()
        self.wait_history()
        token_a = next(row["token"] for row in self.history.healthCases
                       if row["title"] == "合成记录 A")
        self.assertEqual(self.history.healthNoteDraft(token_a), "A 的合成暂存草稿",
                         f"view={self.history._view_active} drafts={self.history._health_note_drafts!r} case_ids={self.history._case_ids!r}")
        self.history.selectHealthCase(token_a)
        self.wait_history()
        self.assertEqual(self.find("deviceHealthContinueNoteText").property("text"), "A 的合成暂存草稿")

    def test_device_page_leave_expires_health_report_confirmation_token(self):
        self.shell.navigate("device")
        self.find("deviceSectionTabs").setProperty("currentIndex", 3)
        QCoreApplication.processEvents()
        self.assertTrue(self.device_core04.pageActive)
        self.assertTrue(self.device_core04.previewHealthReport())
        deadline = time.monotonic() + 8
        while self.device_core04.busy and time.monotonic() < deadline:
            QTest.qWait(5)
            QCoreApplication.processEvents()
        self.assertFalse(self.device_core04.busy)
        token = self.device_core04.healthReportPreviewToken
        self.assertTrue(token)
        self.find("confirmDeviceHealthReport").clicked.emit()
        QCoreApplication.processEvents()
        dialog = self.find("healthReportConfirm")
        self.assertTrue(dialog.property("visible"))

        self.shell.navigate("home")
        QCoreApplication.processEvents()
        self.assertFalse(self.device_core04.pageActive)
        self.assertEqual(self.device_core04.healthReportPreviewToken, "")
        self.device_core04.createHealthReportForToken(token, True)
        self.assertFalse(self.device_core04._adapter.output_dir.exists())
        self.assertFalse(dialog.property("visible"))

    def test_qml_profile_marks_stored_fact_unverified_when_next_read_is_missing(self):
        self.device.shutdown()
        self.device = DeviceMonitorBridge(
            enabled=True,
            database_path=self.database_path,
            sampler_factory=_ProfileSampler,
        )
        self.shell.attach_device_monitor(self.device)
        self.shell.navigate("device")

        self.shell.refreshDeviceProfile()
        QCoreApplication.processEvents()
        fresh = self.find("deviceProfileFreshness_manufacturer")
        self.assertIn("本次读取成功", fresh.property("text"))
        self.assertIn("首次记录", fresh.property("text"))

        self.shell.refreshDeviceProfile()
        QCoreApplication.processEvents()
        stale = self.find("deviceProfileFreshness_manufacturer")
        self.assertIn("历史值", stale.property("text"))
        self.assertIn("本次未取得", stale.property("text"))


if __name__ == "__main__":
    unittest.main()
