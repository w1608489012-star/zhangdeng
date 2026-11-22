"""FILE-CORE01 Qt Quick offscreen checks; these are not visible GUI acceptance."""

import os
from pathlib import Path
import sys
import threading
import time
import unittest
from unittest.mock import patch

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
from domain.file_rename_preview import FileRenamePreviewAdapter  # noqa: E402
from command_nav_bridge import CommandNavigationBridge  # noqa: E402
from file_search_bridge import FileSearchBridge  # noqa: E402
from file_rename_preview_bridge import FileRenamePreviewBridge  # noqa: E402
from file_task_history_bridge import FileTaskHistoryBridge  # noqa: E402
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
        self.rename_adapter = FileRenamePreviewAdapter(
            self.core.tasks, self.core.tasks.store, self.adapter,
            isolated_root=self.core.isolated_root,
        )
        self.addCleanup(self.rename_adapter.close)
        recursive = next(row for row in self.adapter._directories if Path(row.canonical_path).name == "recursive-search")
        self.adapter.select_directory(recursive.selection_index)
        self.shell = ShellBridge(session_mode="isolated_filelab")
        self.shell.navigate("files")
        self.bridge = FileSearchBridge(self.adapter, self.shell)
        self.rename_bridge = FileRenamePreviewBridge(self.rename_adapter, self.bridge, self.shell)
        self.history_bridge = FileTaskHistoryBridge(None)
        self.engine = QQmlEngine()
        context = self.engine.rootContext()
        context.setContextProperty("fileSearch", self.bridge)
        context.setContextProperty("fileRenamePreview", self.rename_bridge)
        context.setContextProperty("fileTaskHistory", self.history_bridge)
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
        self.rename_bridge.shutdown()
        self.bridge.shutdown()
        self.core.close()
        self.engine.deleteLater()
        QTest.qWait(10)

    def _item(self, object_name):
        item = self.page.findChild(QQuickItem, object_name)
        self.assertIsNotNone(item, f"missing QML item {object_name}")
        return item

    def _delegate_item(self, parent, object_name):
        pending = list(parent.childItems())
        while pending:
            item = pending.pop()
            if item.objectName() == object_name:
                return item
            pending.extend(item.childItems())
        self.fail(f"missing delegate item {object_name}")

    def _click(self, item):
        point = item.mapToScene(QPointF(item.width() / 2, item.height() / 2)).toPoint()
        QTest.mouseClick(self.window, Qt.LeftButton, pos=point)
        QTest.qWait(20)

    def _key(self, key, text="", modifiers=Qt.NoModifier):
        QCoreApplication.sendEvent(self.window, QKeyEvent(QEvent.KeyPress, key, modifiers, text))
        QCoreApplication.sendEvent(self.window, QKeyEvent(QEvent.KeyRelease, key, modifiers, text))
        QTest.qWait(10)

    def _type_ascii(self, text):
        for character in text:
            key = (
                Qt.Key_Period if character == "."
                else Qt.Key_Minus if character == "-"
                else getattr(Qt, "Key_" + character.upper())
            )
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
        self.assertEqual(directory_selector.property("count"), 5)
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

    def test_gui_closure02_file_action_controls_fit_programmatic_logic_sizes(self):
        actions = (
            "fileSearchButton", "fileSearchCancelButton",
            "fileSearchPreviousPage", "fileSearchNextPage",
        )
        for width, height, expected_columns in ((900, 650, 2), (1366, 768, 4)):
            self.window.resize(width, height)
            self.page.setWidth(width)
            self.page.setHeight(height)
            QCoreApplication.processEvents()
            QTest.qWait(80)
            grid = self._item("fileSearchActionGrid")
            self.assertEqual(int(grid.property("columns")), expected_columns)
            for name in actions:
                item = self._item(name)
                position = item.mapToItem(grid, 0, 0)
                self.assertGreater(float(item.width()), 0, name)
                self.assertGreater(float(item.height()), 0, name)
                self.assertGreaterEqual(float(position.x()), -0.5, name)
                self.assertGreaterEqual(float(position.y()), -0.5, name)
                self.assertLessEqual(float(position.x() + item.width()), float(grid.width()) + 1, name)
                self.assertLessEqual(float(position.y() + item.height()), float(grid.height()) + 1, name)

            self._item("fileRenameRuleSelector").setProperty("currentIndex", 2)
            QCoreApplication.processEvents()
            rule_grid = self._item("fileRenameRuleGrid")
            for name in ("fileRenameRuleSelector", "fileRenameRuleValue", "fileRenameReplacementValue"):
                item = self._item(name)
                position = item.mapToItem(rule_grid, 0, 0)
                self.assertGreater(float(item.width()), 0, name)
                self.assertGreaterEqual(float(position.x()), -0.5, name)
                self.assertLessEqual(float(position.x() + item.width()), float(rule_grid.width()) + 1, name)

            flow = self._item("fileRenameActionFlow")
            for name in ("fileRenameGenerateButton", "fileRenameCancelButton"):
                item = self._item(name)
                position = item.mapToItem(flow, 0, 0)
                self.assertGreater(float(item.width()), 0, name)
                self.assertGreaterEqual(float(position.x()), -0.5, name)
                self.assertLessEqual(float(position.x() + item.width()), float(flow.width()) + 1, name)

    def test_qml_mouse_preview_and_cancel_at_900x650(self):
        rename_directory = next(
            row for row in self.adapter._directories
            if Path(row.canonical_path).name == "rename-preview"
        )
        self.bridge.selectDirectory(rename_directory.selection_index)
        self.bridge.changed.emit()
        self.assertTrue(self.bridge.selectedRenameEnabled)
        initial_tasks = self._task_count()
        self._click(self._item("fileSearchButton"))
        self._wait_for("completed")
        QTest.qWait(100)
        self.assertEqual(self._task_count(), initial_tasks + 1)
        self.assertNotIn(str(self.core.isolated_root), repr(self.bridge.results))
        for row in self.bridge.results:
            self.assertTrue(row.get("selectable"))
            self.assertIn("selection_key", row)
            self.assertNotIn("directory_id", row)
            self.assertNotIn("task_id", row)
            self.assertNotIn("source_path", row)
        self.assertEqual(self.bridge.results[0]["name"], "alpha.txt")
        result_list = self._item("fileSearchResults")
        checkbox = self._delegate_item(result_list, "fileRenameSelection_0")
        scroll = self._item("fileSearchScrollView")
        flickable = next(item for item in scroll.childItems()
                         if "Flickable" in item.metaObject().className())
        self._scroll_to_item(flickable, checkbox, 600.0)
        self._click(checkbox)
        self.assertEqual(self.rename_bridge.selectedCount, 1)
        generate = self._item("fileRenameGenerateButton")
        self._scroll_to_item(flickable, generate, 600.0)
        self._click(generate)
        self.assertEqual(self.rename_bridge.lifecycle, "awaiting_authorization")
        version = self.rename_bridge.planVersion
        self.assertGreater(version, 0)
        summary = self._item("fileRenamePreviewSummary").property("text")
        self.assertIn(f"临时计划版本 {version}", summary)
        self.assertIn("冲突 0 项", summary)
        self.assertIn("尚未确认", self._item("fileRenamePreviewStatus").property("text"))
        self.assertEqual(self._task_count(), initial_tasks + 2)
        cancel = self._item("fileRenameCancelButton")
        self._scroll_to_item(flickable, cancel, 600.0)
        self._click(cancel)
        self.assertEqual(self.rename_bridge.lifecycle, "cancelled")
        self.assertTrue(self.rename_bridge.cancellationVerified)
        self.assertEqual(self.rename_bridge.planVersion, 0)
        self.assertEqual(self.rename_bridge.historicalPlanVersion, version)
        self.assertFalse(self._item("fileRenamePreviewItems").property("visible"))
        self.assertIn("历史计划", self._item("fileRenamePreviewHistory").property("text"))
        self.assertIn("已核验", self._item("fileRenamePreviewStatus").property("text"))
        self.assertEqual((self.window.width(), self.window.height()), (900, 650))

    def test_qml_mouse_shows_partial_conflict_then_cancels_at_900x650(self):
        rename_directory = next(
            row for row in self.adapter._directories
            if Path(row.canonical_path).name == "rename-preview"
        )
        rename_root = Path(rename_directory.canonical_path)
        self.assertTrue((rename_root / "new-alpha.txt").is_file())
        self.bridge.selectDirectory(rename_directory.selection_index)
        self.bridge.changed.emit()

        initial_tasks = self._task_count()
        self._click(self._item("fileSearchButton"))
        self._wait_for("completed")
        names = [row["name"] for row in self.bridge.results]
        self.assertIn("alpha.txt", names)
        self.assertIn("beta.md", names)
        result_list = self._item("fileSearchResults")
        scroll = self._item("fileSearchScrollView")
        flickable = next(item for item in scroll.childItems()
                         if "Flickable" in item.metaObject().className())
        for name in ("alpha.txt", "beta.md"):
            index = names.index(name)
            checkbox = self._delegate_item(result_list, f"fileRenameSelection_{index}")
            self._scroll_to_item(flickable, checkbox, 570.0)
            self._click(checkbox)
        self.assertEqual(self.rename_bridge.selectedCount, 2)

        generate = self._item("fileRenameGenerateButton")
        self._scroll_to_item(flickable, generate, 570.0)
        rule_value = self._item("fileRenameRuleValue")
        self._click(rule_value)
        self._key(Qt.Key_A, "a", Qt.ControlModifier)
        self._type_ascii("new-")
        self._click(generate)
        self.assertEqual(self.rename_bridge.ruleValue, "new-")
        self.assertEqual(self.rename_bridge.lifecycle, "awaiting_authorization")
        version = self.rename_bridge.planVersion
        self.assertGreater(version, 0)
        self.assertEqual(self.rename_bridge.conflictCount, 1)
        self.assertEqual(self.rename_bridge.omittedCount, 1)
        summary = self._item("fileRenamePreviewSummary").property("text")
        self.assertIn(f"临时计划版本 {version}", summary)
        self.assertIn("冲突 1 项 · 未纳入 1 项", summary)
        self.assertIn("1 项因冲突未纳入", self._item("fileRenamePreviewStatus").property("text"))
        self.assertEqual([item["source_name"] for item in self.rename_bridge.items], ["beta.md"])
        self.assertEqual(self._task_count(), initial_tasks + 2)

        cancel = self._item("fileRenameCancelButton")
        self._scroll_to_item(flickable, cancel, 570.0)
        self._click(cancel)
        self.assertEqual(self.rename_bridge.lifecycle, "cancelled")
        self.assertTrue(self.rename_bridge.cancellationVerified)
        self.assertEqual(self.rename_bridge.planVersion, 0)
        self.assertEqual(self.rename_bridge.historicalPlanVersion, version)
        self.assertFalse(self._item("fileRenamePreviewItems").property("visible"))
        self.assertEqual((self.window.width(), self.window.height()), (900, 650))
        self.assertTrue((rename_root / "alpha.txt").exists())
        self.assertTrue((rename_root / "beta.md").exists())
        self.assertTrue((rename_root / "new-alpha.txt").exists())

    def test_qml_separates_cancelled_history_from_failed_current_preview(self):
        rename_directory = next(
            row for row in self.adapter._directories
            if Path(row.canonical_path).name == "rename-preview"
        )
        self.bridge.selectDirectory(rename_directory.selection_index)
        self.bridge.changed.emit()
        self._click(self._item("fileSearchButton"))
        self._wait_for("completed")
        row = next(item for item in self.bridge.results if item["name"] == "alpha.txt")
        self.bridge.toggleResultSelection(row["selection_key"], True)

        self.rename_bridge.generatePreview()
        self.assertEqual(self.rename_bridge.lifecycle, "awaiting_authorization")
        version = self.rename_bridge.planVersion
        self.assertGreater(version, 0)
        self.assertTrue(self._item("fileRenamePreviewItems").property("visible"))
        self.rename_bridge.cancelPreview()

        self.assertEqual(self.rename_bridge.lifecycle, "cancelled")
        self.assertEqual(self.rename_bridge.planVersion, 0)
        self.assertEqual(self.rename_bridge.historicalPlanVersion, version)
        self.assertFalse(self._item("fileRenamePreviewItems").property("visible"))
        history = self._item("fileRenamePreviewHistory").property("text")
        self.assertIn(f"历史计划版本 {version}", history)
        self.assertIn("取消并核验", history)

        self.rename_bridge.setRule("prefix", "new-", "")
        self.rename_bridge.generatePreview()
        self.assertEqual(self.rename_bridge.lifecycle, "conflict")
        current = self._item("fileRenamePreviewSummary").property("text")
        self.assertIn("本次未生成计划", current)
        self.assertIn("冲突数量未核验", current)
        self.assertNotIn("冲突 0 项", current)
        self.assertFalse(self._item("fileRenamePreviewItems").property("visible"))
        self.assertIn(f"历史计划版本 {version}", self._item("fileRenamePreviewHistory").property("text"))

    def test_qml_unverified_cancel_keeps_current_plan_evidence_visible(self):
        rename_directory = next(
            row for row in self.adapter._directories
            if Path(row.canonical_path).name == "rename-preview"
        )
        self.bridge.selectDirectory(rename_directory.selection_index)
        self.bridge.changed.emit()
        self._click(self._item("fileSearchButton"))
        self._wait_for("completed")
        row = next(item for item in self.bridge.results if item["name"] == "alpha.txt")
        self.bridge.toggleResultSelection(row["selection_key"], True)
        self.rename_bridge.generatePreview()
        self.assertEqual(self.rename_bridge.lifecycle, "awaiting_authorization")
        items_before = self.rename_bridge.items

        with patch.object(self.core.tasks, "cancel_file_plan", return_value=None):
            self.rename_bridge.cancelPreview()

        self.assertEqual(self.rename_bridge.lifecycle, "unknown")
        self.assertFalse(self.rename_bridge.cancellationVerified)
        self.assertTrue(self.rename_bridge.hasCurrentPlan)
        self.assertFalse(self.rename_bridge.canGenerate)
        self.assertEqual(self.rename_bridge.items, items_before)
        self.assertTrue(self._item("fileRenamePreviewItems").property("visible"))
        self.assertIn("当前临时计划版本", self._item("fileRenamePreviewSummary").property("text"))
        self.assertIn("未知", self._item("fileRenamePreviewStatus").property("text"))

    def _scroll_to_item(self, flickable, item, target_y):
        QTest.qWait(30)
        center = item.mapToScene(QPointF(item.width() / 2, item.height() / 2))
        current = float(flickable.property("contentY"))
        maximum = max(0.0, float(flickable.property("contentHeight")) - float(flickable.height()))
        desired = max(0.0, min(maximum, current + center.y() - target_y))
        flickable.setProperty("contentY", desired)
        QTest.qWait(40)

    def test_application_loader_routes_to_the_file_search_page(self):
        engine = QQmlEngine()
        context = engine.rootContext()
        context.setContextProperty("shell", self.shell)
        context.setContextProperty("workspaceCore", self.core)
        command_nav = CommandNavigationBridge(None, self.core, self.shell)
        plan_preview = PlanPreviewBridge(None)
        workspace_history = WorkspaceHistoryBridge(None)
        file_rename_preview = FileRenamePreviewBridge(None)
        file_task_history = FileTaskHistoryBridge(None)
        context.setContextProperty(
            "commandNav", command_nav,
        )
        context.setContextProperty("planPreview", plan_preview)
        context.setContextProperty("workspaceHistory", workspace_history)
        context.setContextProperty("fileSearch", self.bridge)
        context.setContextProperty("fileRenamePreview", file_rename_preview)
        context.setContextProperty("fileTaskHistory", file_task_history)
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
        file_rename_preview.shutdown()
        file_task_history.shutdown()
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
        self.rename_adapter = FileRenamePreviewAdapter(
            self.core.tasks, self.core.tasks.store, self.adapter,
            isolated_root=self.core.isolated_root,
        )
        recursive = next(row for row in self.adapter._directories if Path(row.canonical_path).name == "recursive-search")
        self.adapter.select_directory(recursive.selection_index)
        self.bridge = FileSearchBridge(self.adapter, self.shell)
        self.rename_bridge = FileRenamePreviewBridge(self.rename_adapter, self.bridge, self.shell)
        self.engine.rootContext().setContextProperty("fileSearch", self.bridge)
        self.engine.rootContext().setContextProperty("fileRenamePreview", self.rename_bridge)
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
