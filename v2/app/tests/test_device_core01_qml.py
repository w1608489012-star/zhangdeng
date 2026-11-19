import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from datetime import datetime, timezone

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
APP_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP_ROOT))
sys.path.insert(0, str(APP_ROOT.parents[1] / "src"))

from PySide6.QtCore import QObject, QCoreApplication
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuickControls2 import QQuickStyle
from PySide6.QtTest import QTest
from super_brain.models import Sample

from shell_bridge import ShellBridge
from command_nav_bridge import CommandNavigationBridge
from plan_preview_bridge import PlanPreviewBridge
from workspace_history_bridge import WorkspaceHistoryBridge
from workspace_core_bridge import WorkspaceCoreBridge
from file_search_bridge import FileSearchBridge
from file_rename_preview_bridge import FileRenamePreviewBridge
from file_task_history_bridge import FileTaskHistoryBridge
from device_monitor_bridge import DeviceMonitorBridge
from device_core04_bridge import DeviceCore04Bridge


class SyntheticSampler:
    def reset(self):
        pass

    def sample(self):
        return Sample(
            collected_at=datetime.now(timezone.utc),
            monotonic_seconds=time.monotonic(),
            cpu_percent=31.5,
            cpu_frequency_ghz=2.4,
            memory_total_bytes=8 * 1024**3,
            memory_percent=42.0,
            power_state="plugged_in",
            unavailable_reasons={},
        )

    def device_facts(self):
        return {}


class DevicePageQmlTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        QQuickStyle.setStyle("Basic")
        cls.app = QGuiApplication.instance() or QGuiApplication([])

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="v2-device-qml-")
        self.shell = ShellBridge(session_mode="isolated_devicelab")
        self.core = WorkspaceCoreBridge()
        self.command = CommandNavigationBridge(None, self.core, self.shell)
        self.plan = PlanPreviewBridge(None)
        self.history = WorkspaceHistoryBridge(None)
        self.search = FileSearchBridge(None, self.shell)
        self.rename = FileRenamePreviewBridge(None, self.search, self.shell)
        self.file_history = FileTaskHistoryBridge(None, self.search)
        self.device = DeviceMonitorBridge(
            enabled=True,
            database_path=Path(self.temporary.name) / "device.sqlite3",
            sampler_factory=SyntheticSampler,
            timer_interval_ms=20,
        )
        self.device_core04 = DeviceCore04Bridge(None)
        self.shell.attach_device_monitor(self.device)
        self.engine = QQmlApplicationEngine()
        context = self.engine.rootContext()
        context.setContextProperty("shell", self.shell)
        context.setContextProperty("workspaceCore", self.core)
        context.setContextProperty("commandNav", self.command)
        context.setContextProperty("planPreview", self.plan)
        context.setContextProperty("workspaceHistory", self.history)
        context.setContextProperty("fileSearch", self.search)
        context.setContextProperty("fileRenamePreview", self.rename)
        context.setContextProperty("fileTaskHistory", self.file_history)
        context.setContextProperty("deviceCore04", self.device_core04)
        self.engine.load((APP_ROOT / "qml" / "App.qml").as_uri())
        self.assertTrue(self.engine.rootObjects(), "App.qml did not create a QQuickWindow")
        self.window = self.engine.rootObjects()[0]
        self.window.show()
        QCoreApplication.processEvents()

    def tearDown(self):
        self.device.shutdown()
        self.device_core04.shutdown()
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

    def test_device_page_controls_and_metrics_follow_shared_status_source(self):
        self.shell.navigate("device")
        QCoreApplication.processEvents()
        self.assertIsNotNone(self.find("deviceMonitorCard"))
        self.assertTrue(self.find("deviceStartButton").property("enabled"))
        self.assertFalse(self.find("devicePauseButton").property("enabled"))
        self.assertEqual(self.find("deviceMetricValue_cpu").property("text"), "等待采样")

        self.shell.startDeviceMonitoring()
        QTest.qWait(65)
        QCoreApplication.processEvents()
        self.assertEqual(self.find("deviceMetricValue_cpu").property("text"), "31.5%")
        self.assertEqual(self.shell.deviceSampleCount, self.device.sampleCount)
        self.assertTrue(self.find("devicePauseButton").property("enabled"))

        self.shell.navigate("home")
        QCoreApplication.processEvents()
        self.assertIn("监测中", self.find("homeDeviceSummary").property("text"))
        self.shell.pauseDeviceMonitoring()
        self.assertFalse(self.shell.deviceMonitoring)
        self.assertIn("已暂停", self.shell.deviceStatusSummary)
        self.device.shutdown()

    def test_device_page_minimum_window_retains_core_controls_and_scroll_container(self):
        self.shell.navigate("device")
        self.window.resize(900, 650)
        QCoreApplication.processEvents()

        self.assertEqual(self.window.width(), 900)
        self.assertEqual(self.window.height(), 650)
        self.assertTrue(self.find("deviceStartButton").property("enabled"))
        self.assertTrue(self.find("deviceMetricGrid").isVisible())
        self.assertTrue(self.find("deviceProfileCard").isVisible())
        self.assertTrue(self.find("deviceSafetyNotice").isVisible())


if __name__ == "__main__":
    unittest.main()
