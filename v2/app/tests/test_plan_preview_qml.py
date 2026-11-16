"""Offscreen QQuickWindow coverage for the CORE03 plan area; not manual GUI UAT."""

import os
from pathlib import Path
import sys
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QObject, QCoreApplication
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
from plan_preview_bridge import PlanPreviewBridge  # noqa: E402
from workspace_history_bridge import WorkspaceHistoryBridge  # noqa: E402
from domain.workspace_history import WorkspaceHistoryAdapter  # noqa: E402
from shell_bridge import ShellBridge  # noqa: E402
from workspace_core_bridge import WorkspaceCoreBridge  # noqa: E402
from domain.workspace_core import WorkspaceEditor, WorkspaceRepository  # noqa: E402


class PlanPreviewQmlSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        QQuickStyle.setStyle("Basic")
        cls.app = QGuiApplication.instance() or QGuiApplication([])

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="core03-plan-qml-")
        root = Path(self.temporary.name)
        self.store = LocalStore(root / "isolated.sqlite3")
        self.tasks = TaskService(self.store, sample_interval_seconds=10)
        self.service = WorkspaceService(self.tasks)
        ready_path = root / "Synthetic Ready.exe"
        blocked_path = root / "Synthetic Blocked.exe"
        ready_path.write_bytes(b"synthetic non-runnable fixture\n")
        blocked_path.write_bytes(b"synthetic blocked fixture\n")
        ready_id = self.tasks.register_application(str(ready_path))
        blocked_id = self.tasks.register_application(str(blocked_path))
        self.tasks.set_application_enabled(blocked_id, False)
        workspace_id = self.service.create_workspace(
            "合成计划界面样例", "仅用于离屏界面状态测试。",
            [("application", ready_id), ("application", blocked_id)],
        )
        repository = WorkspaceRepository(self.store, self.service)
        editor = WorkspaceEditor(repository)
        self.assertTrue(editor.select_workspace(workspace_id))
        self.core = WorkspaceCoreBridge(editor, tasks=self.tasks)
        self.shell = ShellBridge()
        self.navigator = CommandNavigation(
            QuickCommandService(self.tasks), repository, editor,
        )
        self.command_nav = CommandNavigationBridge(self.navigator, self.core, self.shell)
        self.plan_adapter = PlanPreviewAdapter(self.service, repository, editor)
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
        QTest.qWait(50)

    def tearDown(self):
        if getattr(self, "window", None) is not None:
            self.window.close()
        if getattr(self, "engine", None) is not None:
            self.engine.clearComponentCache()
            self.engine.deleteLater()
        QCoreApplication.processEvents()
        if getattr(self, "plan_preview", None) is not None:
            self.plan_preview.shutdown()
        if getattr(self, "core", None) is not None:
            self.core.close()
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

    def test_page_does_not_generate_until_explicit_click_then_shows_v1_states(self):
        self.assertEqual(self.store.list_tasks(limit=10), [])
        self.assertEqual(self.store.workspace_runs(limit=10), [])
        generate = self.find("generateLaunchPlan")
        self.assertTrue(generate.property("enabled"))
        generate.click()
        QCoreApplication.processEvents()
        QTest.qWait(40)

        self.assertEqual(len(self.store.list_tasks(limit=10)), 1)
        self.assertEqual(len(self.store.workspace_runs(limit=10)), 1)
        self.assertEqual([row["state"] for row in self.plan_preview.items], ["ready", "blocked"])
        self.assertIsNotNone(self.find("planItem_1"))
        self.assertIsNotNone(self.find("planItem_2"))
        self.assertEqual(self.find("planItemState_2").property("text"), "blocked · preflight_blocked")
        self.assertIn("逐项计划和权限审计", self.find("planSideEffectNotice").property("text"))
        self.assertEqual(self.find("planExecutionDisabledNotice").property("text"), "CORE03 不接入执行")
        self.assertNotIn(str(Path(self.temporary.name)), repr(self.plan_preview.items))

    def test_dirty_draft_is_excluded_and_cancel_feedback_is_visible(self):
        self.core.editName("未保存界面草稿")
        self.find("generateLaunchPlan").click()
        QCoreApplication.processEvents()
        self.assertTrue(self.plan_preview.draftExcluded)
        self.assertTrue(self.find("planDraftExcludedNotice").property("visible"))

        self.find("cancelLaunchPlan").click()
        QCoreApplication.processEvents()
        self.assertEqual(self.store.list_tasks(limit=1)[0]["status"], "cancelled")
        self.assertEqual(self.store.workspace_runs(limit=1)[0]["state"], "cancelled")
        self.assertIn("已核验取消", self.find("planPreviewStatus").property("text"))
        self.assertEqual(self.core.draftName, "未保存界面草稿")
        self.assertTrue(self.core.dirty)

    def test_leaving_workspace_page_cancels_pending_plan(self):
        self.find("generateLaunchPlan").click()
        QCoreApplication.processEvents()
        self.assertEqual(self.plan_preview.lifecycle, "awaiting_authorization")
        self.shell.navigate("home")
        QCoreApplication.processEvents()
        QTest.qWait(50)
        self.assertEqual(self.store.list_tasks(limit=1)[0]["status"], "cancelled")
        self.assertEqual(self.store.workspace_runs(limit=1)[0]["state"], "cancelled")
        self.assertEqual(self.plan_preview.lifecycle, "cancelled")

    def test_return_to_search_cancels_plan_and_preserves_query_source_and_draft(self):
        self.command_nav.openPalette("home")
        self.command_nav.updateQuery("合成计划界面样例")
        index = next(
            index for index, row in enumerate(self.navigator.results)
            if row.workspace_id == self.core.selectedId
        )
        self.command_nav.selectResult(index)
        self.command_nav.confirmSelection()
        QCoreApplication.processEvents()

        self.core.editName("搜索返回时保留的草稿")
        self.find("generateLaunchPlan").click()
        QCoreApplication.processEvents()
        self.assertTrue(self.plan_preview.draftExcluded)
        self.find("refreshWorkspaceHistory").click()
        QCoreApplication.processEvents()
        self.find("selectHistoryRun_0").click()
        QCoreApplication.processEvents()
        self.assertTrue(self.workspace_history.hasSelection)
        self.assertIn("等待授权", self.workspace_history.detailStatus)

        self.find("returnToCommandSearch").click()
        QCoreApplication.processEvents()
        QTest.qWait(50)

        self.assertEqual(self.shell.currentPage, "home")
        self.assertTrue(self.command_nav.paletteOpen)
        self.assertEqual(self.command_nav.query, "合成计划界面样例")
        self.assertEqual(self.command_nav.selectedWorkspaceId, self.core.selectedId)
        self.assertEqual(self.core.draftName, "搜索返回时保留的草稿")
        self.assertTrue(self.core.dirty)
        self.assertEqual(self.store.list_tasks(limit=1)[0]["status"], "cancelled")
        self.assertEqual(self.store.workspace_runs(limit=1)[0]["state"], "cancelled")


if __name__ == "__main__":
    unittest.main()
