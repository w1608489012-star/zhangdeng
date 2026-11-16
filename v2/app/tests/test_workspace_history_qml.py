"""Offscreen QQuickWindow tests for CORE04 history; not manual GUI acceptance."""

import os
from pathlib import Path
import sys
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QObject, QCoreApplication, QPoint, QPointF
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuickControls2 import QQuickStyle
from PySide6.QtTest import QTest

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
from domain.workspace_history import WorkspaceHistoryAdapter  # noqa: E402
from plan_preview_bridge import PlanPreviewBridge  # noqa: E402
from shell_bridge import ShellBridge  # noqa: E402
from workspace_core_bridge import WorkspaceCoreBridge  # noqa: E402
from workspace_history_bridge import WorkspaceHistoryBridge  # noqa: E402


class WorkspaceHistoryQmlTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        QQuickStyle.setStyle("Basic")
        cls.app = QGuiApplication.instance() or QGuiApplication([])

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="core04-history-qml-")
        self.root_path = Path(self.temporary.name)
        self.store = LocalStore(self.root_path / "isolated.sqlite3")
        self.tasks = TaskService(self.store, sample_interval_seconds=10)
        self.service = WorkspaceService(self.tasks)
        ready_path = self.root_path / "Synthetic Ready.exe"
        blocked_path = self.root_path / "Synthetic Blocked.exe"
        ready_path.write_bytes(b"synthetic non-runnable fixture\n")
        blocked_path.write_bytes(b"synthetic blocked fixture\n")
        ready_id = self.tasks.register_application(str(ready_path))
        blocked_id = self.tasks.register_application(str(blocked_path))
        self.tasks.set_application_enabled(blocked_id, False)
        self.workspace_id = self.service.create_workspace(
            "CORE04 合成历史空间", "只供离屏历史验收。",
            [("application", ready_id), ("application", blocked_id)],
        )
        self.repository = WorkspaceRepository(self.store, self.service)
        self.editor = WorkspaceEditor(self.repository)
        self.editor.select_workspace(self.workspace_id)
        self.core = WorkspaceCoreBridge(self.editor, tasks=self.tasks)
        self.shell = ShellBridge()
        self.command_nav = CommandNavigationBridge(
            CommandNavigation(QuickCommandService(self.tasks), self.repository, self.editor),
            self.core,
            self.shell,
        )
        self.plan_adapter = PlanPreviewAdapter(self.service, self.repository, self.editor)
        self.plan_preview = PlanPreviewBridge(self.plan_adapter)
        self.history_adapter = WorkspaceHistoryAdapter(self.store)
        self.workspace_history = WorkspaceHistoryBridge(self.history_adapter)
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
        self.assertTrue(self.engine.rootObjects(), "App.qml did not create a QQuickWindow")
        self.window = self.engine.rootObjects()[0]
        self.window.show()
        self.shell.navigate("workspace")
        QCoreApplication.processEvents()
        QTest.qWait(60)

    def tearDown(self):
        if getattr(self, "window", None) is not None:
            self.window.close()
        if getattr(self, "engine", None) is not None:
            self.engine.clearComponentCache()
            self.engine.deleteLater()
        QCoreApplication.processEvents()
        if getattr(self, "plan_preview", None) is not None:
            self.plan_preview.shutdown()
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

    def test_history_refresh_and_detail_are_read_only_after_verified_cancel(self):
        self.assertTrue(self.workspace_history.enabled)
        self.assertEqual(self.workspace_history.runs, [])
        self.assertEqual(self.store.workspace_runs(self.workspace_id, limit=20), [])
        initial_changes = self.store.connection.total_changes
        self.find("refreshWorkspaceHistory").click()
        QCoreApplication.processEvents()
        self.assertEqual(self.store.connection.total_changes, initial_changes)

        self.find("generateLaunchPlan").click()
        QCoreApplication.processEvents()
        self.find("cancelLaunchPlan").click()
        QCoreApplication.processEvents()
        changes_after_cancel = self.store.connection.total_changes
        self.assertEqual(len(self.store.workspace_runs(self.workspace_id, limit=20)), 1)
        self.find("refreshWorkspaceHistory").click()
        QCoreApplication.processEvents()
        self.assertEqual(self.store.connection.total_changes, changes_after_cancel)
        self.assertEqual(len(self.workspace_history.runs), 1)
        self.assertIsNotNone(self.find("historyRunRow_0"))

        self.find("selectHistoryRun_0").click()
        QCoreApplication.processEvents()
        self.assertTrue(self.workspace_history.hasSelection)
        self.assertEqual(self.history_adapter.detail.consistency, "verified_cancelled")
        self.assertIn("已核验取消", self.find("historyDetailStatus").property("text"))
        self.assertIn("没有执行", self.find("historyDetailStatus").property("text"))
        self.assertEqual(self.find("historyItem_1").property("text").split(" · ")[3], "not_attempted")
        self.assertEqual(self.find("historyItem_2").property("text").split(" · ")[3], "blocked")
        self.assertIn("预执行取消时由 V1 拒绝授权", self.find("historyAudit_authorization_denied").property("text"))
        self.assertEqual(self.store.connection.total_changes, changes_after_cancel)
        self.assertNotIn(str(self.root_path), repr(self.workspace_history.runs))

    def test_pending_plan_appears_as_waiting_authorization_and_missing_audit_is_unknown(self):
        self.find("generateLaunchPlan").click()
        QCoreApplication.processEvents()
        baseline = self.store.connection.total_changes
        self.find("refreshWorkspaceHistory").click()
        QCoreApplication.processEvents()
        self.find("selectHistoryRun_0").click()
        QCoreApplication.processEvents()
        status = self.find("historyDetailStatus").property("text")
        self.assertIn("等待授权", status)
        self.assertIn("未获授权", status)
        self.assertFalse(self.workspace_history.cancellationVerified)
        self.assertEqual(self.store.connection.total_changes, baseline)

        task_id = str(self.store.workspace_runs(self.workspace_id, limit=1)[0]["task_id"])
        self.store.connection.execute(
            "DELETE FROM permission_audit WHERE task_id = ? AND action = 'workspace_preview'",
            (task_id,),
        )
        changed_baseline = self.store.connection.total_changes
        self.find("refreshWorkspaceHistory").click()
        QCoreApplication.processEvents()
        self.find("selectHistoryRun_0").click()
        QCoreApplication.processEvents()
        status = self.find("historyDetailStatus").property("text")
        self.assertIn("需核查", status)
        self.assertIn("预览审计缺失", status)
        self.assertNotIn("预览审计已记录", status)
        self.assertEqual(self.store.connection.total_changes, changed_baseline)

    def test_900_by_650_scroll_view_contains_history_region(self):
        self.window.setWidth(900)
        self.window.setHeight(650)
        QCoreApplication.processEvents()
        QTest.qWait(40)
        scroll = self.find("workspaceCoreScrollView")
        grid = self.find("workspaceCoreGrid")
        card = self.find("workspaceHistoryCard")
        self.assertEqual(grid.property("columns"), 1)
        self.assertGreater(scroll.property("contentHeight"), scroll.height())
        self.assertGreaterEqual(card.height(), 0)
        self.assertTrue(card.isVisible())
        self.assertTrue(self.find("refreshWorkspaceHistory").isEnabled())
        # Drive the real Quick ScrollView's content offset to its lower bound and
        # assert the history section is inside the viewport after scrolling.
        content = scroll.property("contentItem")
        content_properties = []
        if content is not None and hasattr(content, "metaObject"):
            meta = content.metaObject()
            content_properties = [
                meta.property(i).name() for i in range(meta.propertyOffset(), meta.propertyCount())
            ]
        self.assertIsNotNone(content)
        self.assertIn("contentY", content_properties)
        card_y_before = card.mapToItem(self.window.contentItem(), QPointF(0, 0)).y()
        viewport_y = scroll.mapToItem(self.window.contentItem(), QPointF(0, 0)).y()
        content_height = float(scroll.property("contentHeight"))
        target_y = max(0.0, content_height - float(scroll.height()))
        content.setProperty("contentY", target_y)
        QCoreApplication.processEvents()
        QTest.qWait(30)
        card_y_after = card.mapToItem(self.window.contentItem(), QPointF(0, 0)).y()
        self.assertLess(card_y_after, card_y_before)
        self.assertGreaterEqual(card_y_after + card.height(), viewport_y)
        self.assertLess(card_y_after, viewport_y + scroll.height())


if __name__ == "__main__":
    unittest.main()
