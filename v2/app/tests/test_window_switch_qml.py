"""Offscreen QML contract tests; these do not count as visible desktop acceptance."""
from __future__ import annotations

import os
from pathlib import Path
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QObject, QCoreApplication, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuickControls2 import QQuickStyle
from PySide6.QtTest import QTest

from command_nav_bridge import CommandNavigationBridge
from domain.window_switch_lab import WindowSwitchLabAdapter
from main import resolve_session_mode
from plan_preview_bridge import PlanPreviewBridge
from shell_bridge import ShellBridge
from window_switch_bridge import WindowSwitchLabBridge
from workspace_core_bridge import WorkspaceCoreBridge, create_isolated_bridge
from workspace_history_bridge import WorkspaceHistoryBridge


APP_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = APP_ROOT.parents[1]
QML_FILE = APP_ROOT / "qml" / "App.qml"


class WindowSwitchQmlTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        QQuickStyle.setStyle("Basic")
        cls.app = QGuiApplication.instance() or QGuiApplication([])

    def setUp(self):
        self.core = create_isolated_bridge(REPOSITORY_ROOT, include_window_fixture=True)
        self.adapter = WindowSwitchLabAdapter(
            self.core.tasks, isolated_root=self.core.isolated_root,
            fixture=self.core._window_fixture,
        )
        self.shell = ShellBridge(resolve_session_mode(
            isolated_db=True, plan_lab=False, window_lab=True,
        ))
        self.bridge = WindowSwitchLabBridge(self.adapter, self.shell)
        self.command = CommandNavigationBridge(workspace_core=self.core, shell=self.shell)
        self.engine = QQmlApplicationEngine()
        self.warnings = []
        self.engine.warnings.connect(lambda warnings: self.warnings.extend(w.toString() for w in warnings))
        for name, value in (
            ("shell", self.shell), ("workspaceCore", self.core),
            ("commandNav", self.command), ("planPreview", PlanPreviewBridge()),
            ("workspaceHistory", WorkspaceHistoryBridge()), ("windowSwitchLab", self.bridge),
        ):
            self.engine.rootContext().setContextProperty(name, value)
        self.engine.addImportPath(str(APP_ROOT / "qml"))
        self.engine.load(QML_FILE.as_uri())
        self.assertTrue(self.engine.rootObjects(), "QML load: " + " | ".join(self.warnings))
        self.window = self.engine.rootObjects()[0]
        self.window.show()
        QCoreApplication.processEvents()
        QTest.qWait(20)

    def tearDown(self):
        self.window.close()
        self.engine.clearComponentCache()
        self.engine.deleteLater()
        self.adapter.close()
        self.core.close()
        QCoreApplication.processEvents()

    def find(self, name):
        item = self.window.findChild(QObject, name)
        if item is None:
            stack = [self.window.contentItem()]
            while stack and item is None:
                candidate = stack.pop()
                if candidate.objectName() == name:
                    item = candidate
                    break
                stack.extend(candidate.childItems())
        self.assertIsNotNone(item, f"QML object not found: {name}; warnings={self.warnings}")
        return item

    def open_lab_page(self):
        self.shell.navigate("apps")
        QCoreApplication.processEvents()
        self.find("openRunningWindows").click()
        QCoreApplication.processEvents()
        QTest.qWait(30)
        self.find("runningWindowsPage")
        self.assertTrue(self.adapter._active)

    def test_click_path_refreshes_fixed_window_rows_and_read_only_workspace_view(self):
        self.open_lab_page()
        self.find("refreshSyntheticWindows").click()
        QCoreApplication.processEvents()
        self.assertEqual(len(self.adapter.window_rows), 4)
        self.assertEqual(len(self.adapter.workspace_rows), 2)
        self.assertEqual(self.adapter.workspace_rows[0]["status"], "present")
        self.assertEqual(self.adapter.backend_activation_count, 0)
        self.assertNotIn("executable_path", self.adapter.window_rows[0])

    def test_window_lab_geometry_at_two_logic_sizes_is_programmatic_only(self):
        self.open_lab_page()
        page = self.find("runningWindowsPage")
        scroll = self.find("runningWindowsScrollView")
        for width, height in ((900, 650), (1366, 768)):
            self.window.resize(width, height)
            QCoreApplication.processEvents()
            QTest.qWait(20)
            self.assertEqual((self.window.width(), self.window.height()), (width, height))
            self.assertGreater(page.width(), 0)
            self.assertGreater(page.height(), 0)
            self.assertGreater(scroll.width(), 0)
            self.assertGreater(scroll.height(), 0)
            self.assertTrue(self.find("refreshSyntheticWindows").isEnabled())
            self.assertGreater(self.find("refreshSyntheticWindows").width(), 0)
        # These geometry assertions exercise only QML's offscreen logical sizing;
        # they are not a visual clipping or Windows desktop acceptance result.

    def test_confirmation_dialog_requires_explicit_click_and_cancel_is_memory_only(self):
        self.open_lab_page()
        self.find("refreshSyntheticWindows").click()
        QCoreApplication.processEvents()
        row = next(row for row in self.adapter.window_rows if row["operable"])
        self.adapter.select_window(row["token"])
        self.bridge.changed.emit()
        QCoreApplication.processEvents()
        before = self.core.tasks.store.connection.total_changes
        self.find("prepareWindowSwitchPreview").click()
        QCoreApplication.processEvents()
        dialog = self.find("windowSwitchConfirmationDialog")
        self.assertTrue(dialog.property("visible"))
        self.assertEqual(self.adapter.backend_activation_count, 0)
        self.find("cancelWindowSwitchConfirmation").click()
        QCoreApplication.processEvents()
        self.assertEqual(self.core.tasks.store.connection.total_changes, before)
        self.assertEqual(self.adapter.backend_activation_count, 0)

    def test_confirm_button_runs_only_fixed_substitute_then_audited_history(self):
        self.open_lab_page()
        self.find("refreshSyntheticWindows").click()
        QCoreApplication.processEvents()
        row = next(row for row in self.adapter.window_rows if row["operable"])
        self.adapter.select_window(row["token"])
        self.bridge.changed.emit()
        QCoreApplication.processEvents()
        self.find("prepareWindowSwitchPreview").click()
        QCoreApplication.processEvents()
        self.find("confirmSyntheticWindowSwitch").click()
        QCoreApplication.processEvents()
        self.assertEqual(self.adapter.backend_activation_count, 1)
        self.assertEqual(self.adapter.history_rows[0]["verification"], "verified_simulated_result")
        self.assertEqual(self.adapter.last_result["state"], "verified_simulated_result")
        task = self.core.tasks.store.connection.execute(
            "SELECT status FROM tasks WHERE skill_id='desktop.window.switch'"
        ).fetchone()
        self.assertEqual(task["status"], "completed")

    def test_escape_dismisses_confirmation_without_creating_database_facts(self):
        self.open_lab_page()
        self.find("refreshSyntheticWindows").click()
        QCoreApplication.processEvents()
        row = next(row for row in self.adapter.window_rows if row["operable"])
        self.adapter.select_window(row["token"])
        self.bridge.changed.emit()
        QCoreApplication.processEvents()
        before = self.core.tasks.store.connection.total_changes
        self.find("prepareWindowSwitchPreview").click()
        QCoreApplication.processEvents()
        self.assertTrue(self.find("windowSwitchConfirmationDialog").property("visible"))
        QTest.keyClick(self.window, Qt.Key_Escape)
        QCoreApplication.processEvents()
        self.assertFalse(self.adapter.preview_open)
        self.assertEqual(self.core.tasks.store.connection.total_changes, before)
        self.assertEqual(self.adapter.backend_activation_count, 0)

