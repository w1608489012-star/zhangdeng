"""FILE-CORE01 Qt Quick offscreen checks; these are not visible GUI acceptance."""

import os
from pathlib import Path
import sys
import threading
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_BACKEND", "software")

APP_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = APP_ROOT.parents[1]
V1_SOURCE = REPOSITORY_ROOT / "src"
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))
if str(V1_SOURCE) not in sys.path:
    sys.path.insert(0, str(V1_SOURCE))

from PySide6.QtCore import QCoreApplication, QEvent, QPointF, Qt, QUrl  # noqa: E402
from PySide6.QtGui import QGuiApplication, QKeyEvent  # noqa: E402
from PySide6.QtQml import QQmlComponent, QQmlEngine  # noqa: E402
from PySide6.QtQuick import QQuickItem, QQuickWindow  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from domain.file_search import FileSearchAdapter  # noqa: E402
from command_nav_bridge import CommandNavigationBridge  # noqa: E402
from file_search_bridge import FileSearchBridge  # noqa: E402
from plan_preview_bridge import PlanPreviewBridge  # noqa: E402
from shell_bridge import ShellBridge  # noqa: E402
from workspace_history_bridge import WorkspaceHistoryBridge  # noqa: E402
from workspace_core_bridge import create_isolated_bridge  # noqa: E402


class FileSearchModeIsolationTests(unittest.TestCase):
    def test_file_page_has_an_explicit_search_action_instead_of_placeholder(self):
        source = (APP_ROOT / "qml" / "pages" / "FilesPage.qml").read_text(encoding="utf-8")
        self.assertIn('objectName: "fileSearchButton"', source)
        self.assertIn('objectName: "fileSearchResults"', source)
        self.assertIn('objectName: "fileSearchCancelButton"', source)

    def test_default_demo_bridge_has_no_directory_service_or_search_action(self):
        shell = ShellBridge(session_mode="demo")
        bridge = FileSearchBridge(None, shell)
        self.assertFalse(bridge.enabled)
        self.assertEqual(bridge.directories, [])
        self.assertFalse(bridge.canSearch)
        self.assertFalse(bridge.canCancel)
        self.assertIn("当前没有读取任何目录", bridge.status)
        bridge.refreshDirectories()
        self.assertEqual(bridge.directories, [])
        bridge.shutdown()


class FileSearchQmlTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QGuiApplication.instance() or QGuiApplication(["file-search-qml-tests"])

    def setUp(self):
        self.core = create_isolated_bridge(REPOSITORY_ROOT, include_file_fixture=True)
        self.addCleanup(self.core.close)
        self.adapter = FileSearchAdapter(
            self.core.tasks, self.core.tasks.store,
            isolated_root=self.core.isolated_root,
            database_path=self.core.isolated_database_path,
        )
        self.addCleanup(self.adapter.close)
        recursive = next(row for row in self.adapter._directories if Path(row.canonical_path).name == "recursive-search")
        self.adapter.select_directory(recursive.selection_index)
        self.shell = ShellBridge(session_mode="isolated_filelab")
        self.shell.navigate("files")
        self.bridge = FileSearchBridge(self.adapter, self.shell)
        self.engine = QQmlEngine()
        context = self.engine.rootContext()
        context.setContextProperty("fileSearch", self.bridge)
        component = QQmlComponent(
            self.engine,
            QUrl.fromLocalFile(str(APP_ROOT / "qml" / "pages" / "FilesPage.qml")),
        )
        self.component = component
        self.page = component.create(context)
        if self.page is None:
            errors = "\n".join(error.toString() for error in component.errors())
            self.fail("FilesPage.qml did not load:\n" + errors)
        self.window = QQuickWindow()
        self.page.setParentItem(self.window.contentItem())
        self.window.resize(900, 650)
        self.page.setWidth(900)
        self.page.setHeight(650)
        self.window.show()
        QTest.qWait(100)

    def tearDown(self):
        self.window.close()
        self.bridge.shutdown()
        self.core.close()
        self.engine.deleteLater()
        QTest.qWait(10)

    def _item(self, object_name):
        item = self.page.findChild(QQuickItem, object_name)
        self.assertIsNotNone(item, f"missing QML item {object_name}")
        return item

    def _click(self, item):
        point = item.mapToScene(QPointF(item.width() / 2, item.height() / 2)).toPoint()
        QTest.mouseClick(self.window, Qt.LeftButton, pos=point)
        QTest.qWait(20)

    def _key(self, key, text=""):
        QCoreApplication.sendEvent(self.window, QKeyEvent(QEvent.KeyPress, key, Qt.NoModifier, text))
        QCoreApplication.sendEvent(self.window, QKeyEvent(QEvent.KeyRelease, key, Qt.NoModifier, text))
        QTest.qWait(10)

    def _type_ascii(self, text):
        for character in text:
            key = Qt.Key_Period if character == "." else getattr(Qt, "Key_" + character.upper())
            self._key(key, character)

    def _wait_for(self, state, timeout=5):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline and self.bridge.lifecycle != state:
            QTest.qWait(20)
        self.assertEqual(self.bridge.lifecycle, state, self.bridge.status)

    def _task_count(self):
        return int(self.core.tasks.store.connection.execute("SELECT count(*) FROM tasks").fetchone()[0])

    def test_qml_mouse_search_displays_safe_result_at_900_and_1366_widths(self):
        self.assertTrue(self.window.isVisible())
        self.assertEqual((self.window.width(), self.window.height()), (900, 650))
        search = self._item("fileSearchButton")
        keyword = self._item("fileSearchKeywordInput")
        extension = self._item("fileSearchExtensionInput")
        directory_selector = self._item("fileSearchDirectorySelector")
        self.assertEqual(directory_selector.property("count"), 4)
        initial_tasks = self._task_count()
        self._click(self._item("fileSearchRefreshButton"))
        self.assertEqual(self._task_count(), initial_tasks, "refreshing authorization is read-only")
        self._click(keyword)
        self._type_ascii("report")
        self._click(extension)
        self._type_ascii(".txt")
        self.assertEqual(self._task_count(), initial_tasks, "typing and viewing must not prepare a task")
        self._click(search)
        self._wait_for("completed")
        self.assertEqual(self._task_count(), initial_tasks + 1)
        self.assertTrue(any(row["name"] == "report-fixture.txt" for row in self.bridge.results))
        self.assertIsNotNone(self._item("fileSearchResults"))
        self.bridge.updateKeyword("")
        self.bridge.updateExtensionFilter("")
        self.assertEqual(self._task_count(), initial_tasks + 1)
        self.bridge.search()
        self._wait_for("completed")
        QTest.qWait(120)
        self.assertEqual(self._task_count(), initial_tasks + 2)
        self.assertEqual(len(self.bridge.results), 20)
        scroll = self._item("fileSearchScrollView")
        result_list = self._item("fileSearchResults")
        self.assertGreater(float(scroll.property("contentHeight")), float(scroll.height()))
        self.assertGreater(float(result_list.property("contentHeight")), float(result_list.height()))
        self.window.resize(1366, 768)
        self.page.setWidth(1366)
        self.page.setHeight(768)
        QTest.qWait(80)
        self.assertEqual((self.window.width(), self.window.height()), (1366, 768))
        self.assertGreater(float(scroll.property("contentHeight")), float(scroll.height()))
        self.assertGreater(float(result_list.property("contentHeight")), float(result_list.height()))

    def test_qml_keyboard_enter_submits_only_after_explicit_keypress(self):
        keyword = self._item("fileSearchKeywordInput")
        keyword.forceActiveFocus()
        self._click(keyword)
        self._type_ascii("report")
        initial_tasks = self._task_count()
        self.assertEqual(initial_tasks, 0)
        self._key(Qt.Key_Return, "\r")
        self._wait_for("completed")
        self.assertEqual(self._task_count(), initial_tasks + 1)
        self.assertTrue(self.bridge.results)

    def test_application_loader_routes_to_the_file_search_page(self):
        engine = QQmlEngine()
        context = engine.rootContext()
        context.setContextProperty("shell", self.shell)
        context.setContextProperty("workspaceCore", self.core)
        command_nav = CommandNavigationBridge(None, self.core, self.shell)
        plan_preview = PlanPreviewBridge(None)
        workspace_history = WorkspaceHistoryBridge(None)
        context.setContextProperty(
            "commandNav", command_nav,
        )
        context.setContextProperty("planPreview", plan_preview)
        context.setContextProperty("workspaceHistory", workspace_history)
        context.setContextProperty("fileSearch", self.bridge)
        component = QQmlComponent(engine, QUrl.fromLocalFile(str(APP_ROOT / "qml" / "App.qml")))
        root = component.create(context)
        if root is None:
            errors = "\n".join(error.toString() for error in component.errors())
            self.fail("App.qml did not load:\n" + errors)
        self.shell.navigate("home")
        root.show()
        self.shell.navigate("files")
        QTest.qWait(150)
        self.assertIsNotNone(root.findChild(QQuickItem, "fileSearchButton"))
        self.assertIsNotNone(root.findChild(QQuickItem, "fileSearchResultsCard"))
        root.close()
        root.deleteLater()
        engine.clearComponentCache()
        engine.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        QCoreApplication.processEvents()
        QTest.qWait(10)

    def test_qml_cancel_button_shows_request_then_verified_terminal_state(self):
        started = threading.Event()
        release = threading.Event()

        def gated_worker(database_path, interval, request, cancel_event):
            started.set()
            if not release.wait(5):
                raise TimeoutError("synthetic QML cancel gate timed out")
            from super_brain.tasking import execute_file_search_and_audit
            return execute_file_search_and_audit(database_path, interval, request, cancel_event)

        self.bridge.shutdown()
        self.adapter.close()
        self.adapter = FileSearchAdapter(
            self.core.tasks, self.core.tasks.store,
            isolated_root=self.core.isolated_root,
            database_path=self.core.isolated_database_path,
            worker_fn=gated_worker,
        )
        recursive = next(row for row in self.adapter._directories if Path(row.canonical_path).name == "recursive-search")
        self.adapter.select_directory(recursive.selection_index)
        self.bridge = FileSearchBridge(self.adapter, self.shell)
        self.engine.rootContext().setContextProperty("fileSearch", self.bridge)
        self.assertTrue(self.bridge.adapter.start_search())
        self.bridge.changed.emit()
        self.assertTrue(started.wait(2))
        cancel = self._item("fileSearchCancelButton")
        self._click(cancel)
        self.assertEqual(self.bridge.lifecycle, "cancelling")
        self.assertNotIn("已取消并由 V1", self.bridge.status)
        release.set()
        self._wait_for("cancelled")
        self.assertIn("已取消并由 V1", self.bridge.status)


if __name__ == "__main__":
    unittest.main()
