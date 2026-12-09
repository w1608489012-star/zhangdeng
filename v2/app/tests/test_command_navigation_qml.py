"""Offscreen Qt key-event and navigation-context checks; not manual GUI UAT."""

import os
from pathlib import Path
import sys
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QObject, QCoreApplication, QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QGuiApplication, QKeyEvent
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
from plan_preview_bridge import PlanPreviewBridge  # noqa: E402
from workspace_history_bridge import WorkspaceHistoryBridge  # noqa: E402
from domain.command_navigation import CommandNavigation  # noqa: E402
from domain.workspace_core import WorkspaceEditor, WorkspaceRepository  # noqa: E402
from shell_bridge import ShellBridge  # noqa: E402
from workspace_core_bridge import WorkspaceCoreBridge  # noqa: E402


class CommandNavigationQmlSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        QQuickStyle.setStyle("Basic")
        cls.app = QGuiApplication.instance() or QGuiApplication([])

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="core02-command-qml-")
        self.addCleanup(self.temporary.cleanup)
        self.store = LocalStore(Path(self.temporary.name) / "isolated.sqlite3")
        self.addCleanup(self.store.close)
        self.tasks = TaskService(self.store, sample_interval_seconds=10)
        self.workspace_service = WorkspaceService(self.tasks)
        self.first_id = self.workspace_service.create_workspace("同名研究空间", "合成甲", [])
        self.second_id = self.workspace_service.create_workspace("同名研究空间", "合成乙", [])
        repository = WorkspaceRepository(self.store, self.workspace_service)
        editor = WorkspaceEditor(repository)
        editor.select_workspace(self.first_id)
        self.core = WorkspaceCoreBridge(editor, tasks=self.tasks)
        self.addCleanup(self.core.close)
        self.shell = ShellBridge()
        navigation = CommandNavigation(
            QuickCommandService(self.tasks), repository, editor,
        )
        self.command_nav = CommandNavigationBridge(navigation, self.core, self.shell)
        self.plan_preview = PlanPreviewBridge()
        self.workspace_history = WorkspaceHistoryBridge()
        self.engine = QQmlApplicationEngine()
        self.qml_warnings = []
        self.engine.warnings.connect(
            lambda warnings: self.qml_warnings.extend(warning.toString() for warning in warnings)
        )
        self.addCleanup(self._cleanup_engine)
        self.engine.rootContext().setContextProperty("shell", self.shell)
        self.engine.rootContext().setContextProperty("workspaceCore", self.core)
        self.engine.rootContext().setContextProperty("commandNav", self.command_nav)
        self.engine.rootContext().setContextProperty("planPreview", self.plan_preview)
        self.engine.rootContext().setContextProperty("workspaceHistory", self.workspace_history)
        self.engine.addImportPath(str(APP_ROOT / "qml"))
        self.engine.load((APP_ROOT / "qml" / "App.qml").as_uri())
        self.assertEqual(self.qml_warnings, [], "QML warnings: " + " | ".join(self.qml_warnings))
        self.assertTrue(
            self.engine.rootObjects(),
            "App.qml failed to create a QQuickWindow: " + " | ".join(self.qml_warnings),
        )
        self.window = self.engine.rootObjects()[0]
        self.window.show()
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
        item = self.find_optional(name)
        self.assertIsNotNone(item, f"QML object not found: {name}")
        return item

    def find_optional(self, name):
        item = self.window.findChild(QObject, name)
        if item is None:
            stack = [self.window.contentItem()]
            while stack and item is None:
                candidate = stack.pop()
                if candidate.objectName() == name:
                    item = candidate
                    break
                stack.extend(candidate.childItems())
        return item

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

    def test_ctrl_k_escape_and_focus_restore_with_real_qt_key_events(self):
        top_search = self.find("topSearchButton")
        top_search.forceActiveFocus()
        QCoreApplication.processEvents()
        self.assertTrue(top_search.property("activeFocus"))

        QTest.keyClick(self.window, Qt.Key_K, Qt.ControlModifier)
        QCoreApplication.processEvents()
        QTest.qWait(30)
        self.assertTrue(self.command_nav.paletteOpen)
        search_input = self.find("commandSearchInput")
        self.assertTrue(search_input.property("activeFocus"))

        QTest.keyClick(self.window, Qt.Key_Escape)
        QCoreApplication.processEvents()
        QTest.qWait(30)
        self.assertFalse(self.command_nav.paletteOpen)
        self.assertFalse(self.find("commandPalette").property("visible"))
        self.assertTrue(top_search.property("activeFocus"))

    def test_key_search_select_enter_and_return_preserve_workspace_context(self):
        top_search = self.find("topSearchButton")
        top_search.forceActiveFocus()
        QTest.keyClick(self.window, Qt.Key_K, Qt.ControlModifier)
        QCoreApplication.processEvents()
        search_input = self.find("commandSearchInput")
        self.type_text("同名研究空间")
        QCoreApplication.processEvents()
        QTest.qWait(25)

        self.assertEqual(self.command_nav.resultCount, 2)
        self.assertEqual(self.command_nav.selectedIndex, -1)
        target_index = next(
            index for index, row in enumerate(self.command_nav.navigator.results)
            if row.workspace_id == self.second_id
        )
        for _ in range(target_index + 1):
            QTest.keyClick(self.window, Qt.Key_Down)
        QCoreApplication.processEvents()
        self.assertEqual(self.command_nav.selectedWorkspaceId, self.second_id)

        QTest.keyClick(self.window, Qt.Key_Return)
        QCoreApplication.processEvents()
        QTest.qWait(40)
        self.assertFalse(self.command_nav.paletteOpen)
        self.assertEqual(self.shell.currentPage, "workspace")
        self.assertEqual(self.core.selectedId, self.second_id)
        self.find("workspaceCorePage")
        self.assertTrue(self.find("returnToCommandSearch").property("visible"))

        return_button = self.find("returnToCommandSearch")
        return_button.click()
        QCoreApplication.processEvents()
        QTest.qWait(30)
        self.assertEqual(self.shell.currentPage, "home")
        self.assertTrue(self.command_nav.paletteOpen)
        self.assertEqual(self.command_nav.query, "同名研究空间")
        self.assertEqual(self.command_nav.selectedWorkspaceId, self.second_id)
        self.assertEqual(self.command_nav.resultCount, 2)
        self.assertEqual(self.find("commandSearchInput").property("text"), "同名研究空间")

    def test_mouse_click_on_a_result_opens_that_exact_workspace_configuration(self):
        self.command_nav.openPalette("home")
        self.command_nav.updateQuery("同名研究空间")
        self.assertEqual(self.command_nav.resultCount, 2)
        result_button = None
        for _ in range(40):
            QCoreApplication.processEvents()
            result_button = self.find_optional("commandResult_0")
            if result_button is not None:
                break
            QTest.qWait(25)
        target = self.command_nav.navigator.results[0]
        self.assertIsNotNone(result_button, "QML result delegate did not appear after 1 second")
        point = result_button.mapToScene(
            QPointF(result_button.width() / 2, result_button.height() / 2)
        )
        QTest.mouseClick(
            self.window,
            Qt.LeftButton,
            Qt.NoModifier,
            QPoint(round(point.x()), round(point.y())),
        )
        QCoreApplication.processEvents()
        QTest.qWait(35)
        self.assertFalse(self.command_nav.paletteOpen)
        self.assertEqual(self.shell.currentPage, "workspace")
        self.assertEqual(self.core.selectedId, target.workspace_id)


if __name__ == "__main__":
    unittest.main()
