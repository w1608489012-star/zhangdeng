"""Programmatic QQuickWindow coverage for V1-backed isolated configuration UI."""

import os
from pathlib import Path
import sys
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QObject, QCoreApplication
from PySide6.QtGui import QColor, QGuiApplication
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
from domain.workspace_core import WorkspaceEditor, WorkspaceRepository  # noqa: E402
from domain.command_navigation import CommandNavigation  # noqa: E402
from shell_bridge import ShellBridge  # noqa: E402
from command_nav_bridge import CommandNavigationBridge  # noqa: E402
from plan_preview_bridge import PlanPreviewBridge  # noqa: E402
from workspace_history_bridge import WorkspaceHistoryBridge  # noqa: E402
from workspace_core_bridge import WorkspaceCoreBridge  # noqa: E402


class WorkspaceCoreQmlSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        QQuickStyle.setStyle("Basic")
        cls.app = QGuiApplication.instance() or QGuiApplication([])

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="workspace-core-qml01-")
        self.addCleanup(self.temporary.cleanup)
        self.store = LocalStore(Path(self.temporary.name) / "isolated.sqlite3")
        self.addCleanup(self.store.close)
        self.tasks = TaskService(self.store, sample_interval_seconds=10)
        self.service = WorkspaceService(self.tasks)
        self.first_id = self.service.create_workspace("合成空间甲", "说明甲", [])
        self.second_id = self.service.create_workspace("合成空间乙", "说明乙", [])
        self.core = WorkspaceCoreBridge(
            WorkspaceEditor(WorkspaceRepository(self.store, self.service))
        )
        self.addCleanup(self.core.close)
        self.shell = ShellBridge()
        self.command_nav = CommandNavigationBridge(
            CommandNavigation(
                QuickCommandService(self.tasks),
                self.core.editor.repository,
                self.core.editor,
            ),
            self.core,
            self.shell,
        )
        self.plan_preview = PlanPreviewBridge()
        self.workspace_history = WorkspaceHistoryBridge()
        self.engine = QQmlApplicationEngine()
        self.addCleanup(self._cleanup_engine)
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
        self.assertEqual(
            self.qml_warnings,
            [],
            "QML emitted warnings: " + " | ".join(self.qml_warnings),
        )
        self.assertTrue(
            self.engine.rootObjects(),
            "App.qml failed to create a QQuickWindow: " + " | ".join(self.qml_warnings),
        )
        self.window = self.engine.rootObjects()[0]
        self.window.show()
        self.shell.navigate("workspace")
        QCoreApplication.processEvents()
        QTest.qWait(40)

    def _cleanup_engine(self):
        if getattr(self, "window", None) is not None:
            self.window.close()
        if getattr(self, "engine", None) is not None:
            self.engine.clearComponentCache()
            self.engine.deleteLater()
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
        self.assertIsNotNone(item, f"QML object not found: {name}")
        return item

    def test_qquick_window_binds_v1_list_stable_selection_and_versioned_save(self):
        self.assertTrue(self.core.enabled)
        self.assertEqual(len(self.core.workspaces), 2)
        self.assertNotEqual(self.first_id, self.second_id)
        self.find("workspaceCorePage")
        self.find("coreWorkspace_" + self.first_id)
        self.find("coreWorkspace_" + self.second_id)
        self.assertIn(self.core.selectedId, {self.first_id, self.second_id})

        self.core.selectWorkspace(self.second_id)
        QCoreApplication.processEvents()
        self.assertEqual(self.core.selectedId, self.second_id)
        self.assertEqual(self.find("coreWorkspaceNameInput").property("text"), "合成空间乙")
        selected_row = self.find("coreWorkspace_" + self.second_id)
        unselected_row = self.find("coreWorkspace_" + self.first_id)
        selected_background = self.find("coreWorkspaceBackground_" + self.second_id)
        unselected_background = self.find("coreWorkspaceBackground_" + self.first_id)
        self.assertTrue(selected_row.property("highlighted"))
        self.assertIn("已选中", str(selected_row.property("accessibleLabel")))
        self.assertGreater(QColor(selected_background.property("color")).alpha(), 0)
        self.assertEqual(QColor(unselected_background.property("color")).alpha(), 0)

        self.core.editName("合成空间乙 已保存")
        QCoreApplication.processEvents()
        self.assertTrue(self.core.dirty)
        self.assertEqual(self.find("coreDirtyState").property("text"), "草稿未保存")
        self.core.saveWorkspace()
        QCoreApplication.processEvents()
        self.assertFalse(self.core.dirty)
        self.assertEqual(self.core.version, 2)
        self.assertEqual(self.store.workspace(self.second_id)["name"], "合成空间乙 已保存")
        self.assertIn("重新读取 v2", self.core.status)

        for width, expected_columns in ((900, 1), (1366, 2)):
            self.window.setWidth(width)
            self.window.setHeight(650 if width == 900 else 768)
            QCoreApplication.processEvents()
            QTest.qWait(40)
            grid = self.find("workspaceCoreGrid")
            list_card = self.find("coreWorkspaceListCard")
            editor_card = self.find("coreWorkspaceEditorCard")
            self.assertEqual(int(grid.property("columns")), expected_columns)
            if expected_columns == 2:
                ratio = list_card.width() / (list_card.width() + editor_card.width())
                self.assertLessEqual(abs(ratio - 0.36), 0.02, f"wide layout ratio: {ratio:.3f}")
            else:
                self.assertLessEqual(abs(list_card.width() - editor_card.width()), 1)


if __name__ == "__main__":
    unittest.main()
