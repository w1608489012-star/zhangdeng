"""Offscreen QQuickWindow integration checks; not visible GUI acceptance."""

import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QObject, QCoreApplication, QEvent, QPoint, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QGuiApplication, QKeyEvent  # noqa: E402
from PySide6.QtQml import QQmlApplicationEngine  # noqa: E402
from PySide6.QtQuickControls2 import QQuickStyle  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

APP_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = APP_ROOT.parents[1]
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))
if str(REPOSITORY_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT / "src"))

from super_brain.automation import WorkspaceService  # noqa: E402
from super_brain.quick_commands import QuickCommandService  # noqa: E402
from super_brain.storage import LocalStore  # noqa: E402
from super_brain.tasking import TaskService  # noqa: E402
from command_nav_bridge import CommandNavigationBridge  # noqa: E402
from domain.command_navigation import CommandNavigation  # noqa: E402
from domain.plan_preview import PlanPreviewAdapter  # noqa: E402
from domain.workspace_core import WorkspaceEditor, WorkspaceRepository  # noqa: E402
from domain.workspace_coordination import WorkspaceCoordinator  # noqa: E402
from domain.workspace_history import WorkspaceHistoryAdapter  # noqa: E402
from plan_preview_bridge import PlanPreviewBridge  # noqa: E402
from shell_bridge import ShellBridge  # noqa: E402
from workspace_core_bridge import WorkspaceCoreBridge  # noqa: E402
from workspace_history_bridge import WorkspaceHistoryBridge  # noqa: E402


class WorkspaceIntegrationQmlTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        QQuickStyle.setStyle("Basic")
        cls.app = QGuiApplication.instance() or QGuiApplication([])

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="integration-fix01-qml-")
        root = Path(self.temporary.name)
        self.store = LocalStore(root / "isolated.sqlite3")
        self.tasks = TaskService(self.store, sample_interval_seconds=10)
        self.service = WorkspaceService(self.tasks)
        ready = root / "Synthetic Target.exe"
        ready.write_bytes(b"synthetic non-runnable integration target\n")
        target_id = self.tasks.register_application(str(ready))
        targets = [("application", target_id)]
        self.workspace_a = self.service.create_workspace("同名合成空间", "空间 A", targets)
        self.workspace_b = self.service.create_workspace("同名合成空间", "空间 B", targets)
        self.repository = WorkspaceRepository(self.store, self.service)
        self.editor = WorkspaceEditor(self.repository)
        self.assertTrue(self.editor.select_workspace(self.workspace_a))
        self.core = WorkspaceCoreBridge(self.editor, tasks=self.tasks)
        self.shell = ShellBridge()
        self.plan_adapter = PlanPreviewAdapter(self.service, self.repository, self.editor)
        self.plan_preview = PlanPreviewBridge(self.plan_adapter)
        self.history_adapter = WorkspaceHistoryAdapter(self.store)
        self.workspace_history = WorkspaceHistoryBridge(self.history_adapter)
        self.coordinator = WorkspaceCoordinator(
            self.editor,
            self.plan_adapter,
            self.workspace_history,
            plan_view_changed=self.plan_preview.notify_changed,
            workspace_status_changed=self.core.changed.emit,
        )
        self.core.set_coordinator(self.coordinator)
        self.plan_preview.set_coordinator(self.coordinator)
        self.navigator = CommandNavigation(
            QuickCommandService(self.tasks), self.repository, self.editor,
            workspace_coordinator=self.coordinator,
        )
        self.command_nav = CommandNavigationBridge(self.navigator, self.core, self.shell)
        self.engine = QQmlApplicationEngine()
        self.qml_warnings = []
        self.engine.warnings.connect(
            lambda warnings: self.qml_warnings.extend(warning.toString() for warning in warnings)
        )
        self.engine.rootContext().setContextProperty("shell", self.shell)
        self.engine.rootContext().setContextProperty("workspaceCore", self.core)
        self.engine.rootContext().setContextProperty("commandNav", self.command_nav)
        self.engine.rootContext().setContextProperty("planPreview", self.plan_preview)
        self.engine.rootContext().setContextProperty("workspaceHistory", self.workspace_history)
        self.engine.addImportPath(str(APP_ROOT / "qml"))
        self.engine.load((APP_ROOT / "qml" / "App.qml").as_uri())
        self.assertEqual(self.qml_warnings, [], "QML warnings: " + " | ".join(self.qml_warnings))
        self.assertTrue(self.engine.rootObjects(), "App.qml failed to load a QQuickWindow")
        self.window = self.engine.rootObjects()[0]
        self.window.show()
        self.shell.navigate("workspace")
        QCoreApplication.processEvents()
        QTest.qWait(40)

    def tearDown(self):
        if getattr(self, "plan_adapter", None) is not None:
            self.plan_adapter.shutdown()
        if getattr(self, "window", None) is not None:
            self.window.close()
        QCoreApplication.processEvents()
        if getattr(self, "engine", None) is not None:
            self.engine.clearComponentCache()
            self.engine.deleteLater()
            QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
            QCoreApplication.processEvents()
        if getattr(self, "store", None) is not None:
            self.store.close()
        if getattr(self, "temporary", None) is not None:
            self.temporary.cleanup()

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
        self.assertIsNotNone(item, f"QML object not found: {name}")
        return item

    def click(self, name):
        item = self.find(name)
        point = item.mapToScene(QPointF(item.width() / 2, item.height() / 2))
        QTest.mouseClick(
            self.window,
            Qt.LeftButton,
            Qt.NoModifier,
            QPoint(round(point.x()), round(point.y())),
        )
        QCoreApplication.processEvents()

    def type_text(self, value):
        for character in value:
            QCoreApplication.sendEvent(
                self.window,
                QKeyEvent(QEvent.KeyPress, Qt.Key_unknown, Qt.NoModifier, character),
            )
            QCoreApplication.sendEvent(
                self.window,
                QKeyEvent(QEvent.KeyRelease, Qt.Key_unknown, Qt.NoModifier, character),
            )

    def test_workspace_list_click_is_blocked_by_a_pending_plan(self):
        self.click("generateLaunchPlan")
        QCoreApplication.processEvents()
        self.assertEqual(self.plan_adapter.lifecycle, "awaiting_authorization")
        self.click("coreWorkspace_" + self.workspace_b)
        QCoreApplication.processEvents()
        self.assertEqual(self.core.selectedId, self.workspace_a)
        self.assertEqual(self.plan_adapter.view.workspace_id_short, self.workspace_a[:8])
        self.assertIn("计划", self.core.status)
        self.assertEqual(len(self.store.workspace_runs(self.workspace_a, limit=10)), 1)
        self.assertEqual(len(self.store.workspace_runs(self.workspace_b, limit=10)), 0)

    def test_ctrl_k_click_is_blocked_and_search_context_remains(self):
        self.click("generateLaunchPlan")
        QCoreApplication.processEvents()
        self.click("topSearchButton")
        QCoreApplication.processEvents()
        search = self.find("commandSearchInput")
        search.forceActiveFocus()
        self.type_text("同名合成空间")
        QCoreApplication.processEvents()
        target_index = next(
            i for i, result in enumerate(self.navigator.results)
            if result.workspace_id == self.workspace_b
        )
        for _ in range(target_index + 1):
            QTest.keyClick(self.window, Qt.Key_Down)
        self.assertEqual(self.navigator.selected_workspace_id, self.workspace_b)
        QTest.keyClick(self.window, Qt.Key_Return)
        QCoreApplication.processEvents()
        self.assertEqual(self.core.selectedId, self.workspace_a)
        self.assertTrue(self.command_nav.paletteOpen)
        self.assertEqual(self.navigator.query, "同名合成空间")
        self.assertEqual(self.navigator.source_route, "workspace")
        self.assertEqual(self.navigator.selected_workspace_id, self.workspace_b)
        self.assertIn("计划", self.navigator.status)

    def test_generate_and_cancel_clicks_refresh_history_without_refresh_button(self):
        self.assertEqual(self.workspace_history.runs, [])
        self.click("generateLaunchPlan")
        QCoreApplication.processEvents()
        QTest.qWait(30)
        self.assertEqual(len(self.workspace_history.runs), 1)
        self.assertEqual(self.workspace_history.runs[0]["run_state"], "awaiting_authorization")
        self.click("cancelLaunchPlan")
        QCoreApplication.processEvents()
        QTest.qWait(30)
        self.assertEqual(len(self.workspace_history.runs), 1)
        self.assertEqual(self.workspace_history.runs[0]["run_state"], "cancelled")
        self.assertTrue(self.history_adapter.select_run(0, expected_workspace_id=self.workspace_a))
        self.assertEqual(self.history_adapter.detail.consistency, "verified_cancelled")

    def test_verified_cancel_clears_obsolete_switch_warning_in_visible_status_notice(self):
        self.click("generateLaunchPlan")
        self.core.selectWorkspace(self.workspace_b)
        QCoreApplication.processEvents()
        notice = self.find("coreWorkspaceStatus")
        self.assertIn("存在未解决的启动前计划", notice.property("text"))

        self.plan_preview.cancelPlan()
        QCoreApplication.processEvents()
        QTest.qWait(30)

        self.assertNotIn("存在未解决的启动前计划", notice.property("text"))
        self.assertIn("已核验取消", notice.property("text"))

    def test_leaving_workspace_cancels_once_and_reentry_reads_history_by_id(self):
        self.click("generateLaunchPlan")
        self.assertEqual(self.plan_adapter.lifecycle, "awaiting_authorization")
        with patch.object(self.service, "cancel", wraps=self.service.cancel) as cancel:
            self.shell.navigate("home")
            QCoreApplication.processEvents()
            QTest.qWait(30)
            self.assertEqual(self.plan_adapter.lifecycle, "cancelled")
            self.assertEqual(cancel.call_count, 1)
            self.shell.navigate("workspace")
            QCoreApplication.processEvents()
            QTest.qWait(40)
            self.assertEqual(self.core.selectedId, self.workspace_a)
            self.assertEqual(len(self.workspace_history.runs), 1)
            self.assertEqual(self.workspace_history.runs[0]["run_state"], "cancelled")
            self.assertEqual(cancel.call_count, 1)
        self.assertTrue(self.history_adapter.select_run(0, expected_workspace_id=self.workspace_a))
        self.assertEqual(self.history_adapter.detail.consistency, "verified_cancelled")


if __name__ == "__main__":
    unittest.main()

