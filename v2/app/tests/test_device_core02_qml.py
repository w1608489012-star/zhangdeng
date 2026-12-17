import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone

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
        self.shell.attach_device_monitor(self.device)
        self.shell.attach_device_history(self.history)
        self.engine = QQmlApplicationEngine()
        context = self.engine.rootContext()
        context.setContextProperty("shell", self.shell)
        context.setContextProperty("workspaceCore", self.core)
        context.setContextProperty("commandNav", self.command)
        context.setContextProperty("planPreview", self.plan)
        context.setContextProperty("workspaceHistory", self.workspace_history)
        context.setContextProperty("fileSearch", self.search)
        context.setContextProperty("fileRenamePreview", self.rename)
        context.setContextProperty("fileTaskHistory", self.file_history)
        self.engine.load((APP_ROOT / "qml" / "App.qml").as_uri())
        self.assertTrue(self.engine.rootObjects(), "App.qml did not create a QQuickWindow")
        self.window = self.engine.rootObjects()[0]
        self.window.show()
        QCoreApplication.processEvents()

    def tearDown(self):
        self.history.shutdown()
        self.device.shutdown()
        self.window.close()
        self.engine.clearComponentCache()
        self.engine.deleteLater()
        self.core.close()
        QCoreApplication.processEvents()
        self.temporary.cleanup()

    def find(self, name):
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
        QTest.mouseClick(
            self.window,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            QPoint(round(point.x()), round(point.y())),
        )
        QCoreApplication.processEvents()

    def wait_history(self):
        deadline = time.monotonic() + 8
        while self.history.loading and time.monotonic() < deadline:
            QTest.qWait(5)
            QCoreApplication.processEvents()
        self.assertFalse(self.history.loading, "history reader did not finish")

    def test_manual_record_visible_save_reread_detail_and_clear_on_tab_change(self):
        self.shell.navigate("device")
        sections = self.find("deviceSectionTabs")
        sections.setProperty("currentIndex", 2)
        QCoreApplication.processEvents()

        title = self.find("deviceObservationTitle")
        title.setProperty("text", "风扇观察")
        self.find("deviceObservationDetails").setProperty("text", "空闲时听到合成测试风扇声。")
        self.find("deviceObservationNote").setProperty("text", "再次观察时声音仍存在。")
        save = self.find("deviceObservationSaveButton")
        self.assertTrue(save.property("enabled"))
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
        self.assertTrue(self.find("deviceTrendsPanel").isVisible())
        self.assertTrue(self.find("deviceHistoryRefreshButton").property("enabled"))

        default_shell = ShellBridge(session_mode="demo")
        default_history = DeviceHistoryBridge(enabled=False, database_path=None)
        default_shell.attach_device_history(default_history)
        self.assertFalse(default_shell.deviceHistoryEnabled)
        self.assertFalse(default_history.loading)
        default_history.shutdown()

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
        self.find("deviceSectionTabs").setProperty("currentIndex", 1)
        self.wait_history()

        self.assertEqual(self.shell.deviceTrendSummary["sample_count"], 2)
        self.assertIn("合成测试夹具", self.shell.deviceHistorySourceLabel)
        self.assertIn("CPU 有效 1 / 缺失 1", self.find("deviceTrendDataCounts").property("text"))
        self.assertEqual(self.shell.deviceTrendSummary["sample_series"][1]["cpu_percent"], None)
        self.assertTrue(self.find("deviceCpuTrendChart").isVisible())
        self.assertFalse(self.find("deviceFrequencyUnavailableCard").isVisible())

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
