"""Offscreen FILE-HISTORY01 interaction checks; not visible GUI acceptance."""

import os
from pathlib import Path
import sys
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

from PySide6.QtCore import QPointF, Qt, QUrl  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402
from PySide6.QtQml import QQmlComponent, QQmlEngine  # noqa: E402
from PySide6.QtQuick import QQuickItem, QQuickWindow  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from domain.file_search import FileSearchAdapter  # noqa: E402
from domain.file_rename_preview import FileRenamePreviewAdapter  # noqa: E402
from domain.file_task_history import FileTaskHistoryAdapter  # noqa: E402
from file_search_bridge import FileSearchBridge  # noqa: E402
from file_rename_preview_bridge import FileRenamePreviewBridge  # noqa: E402
from file_task_history_bridge import FileTaskHistoryBridge  # noqa: E402
from shell_bridge import ShellBridge  # noqa: E402
from workspace_core_bridge import create_isolated_bridge  # noqa: E402


class FileTaskHistoryQmlTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QGuiApplication.instance() or QGuiApplication(["file-task-history-qml-tests"])

    def setUp(self):
        self.core = create_isolated_bridge(REPOSITORY_ROOT, include_file_fixture=True)
        self.search_adapter = FileSearchAdapter(
            self.core.tasks, self.core.tasks.store,
            isolated_root=self.core.isolated_root,
            database_path=self.core.isolated_database_path,
        )
        rename_scope = next(row for row in self.search_adapter._directories
                            if Path(row.canonical_path).name == "rename-preview")
        self.search_adapter.select_directory(rename_scope.selection_index)
        self.rename_adapter = FileRenamePreviewAdapter(
            self.core.tasks, self.core.tasks.store, self.search_adapter,
            isolated_root=self.core.isolated_root,
        )
        self.history_adapter = FileTaskHistoryAdapter(
            self.core.tasks.store, self.search_adapter,
            isolated_root=self.core.isolated_root,
        )
        self.shell = ShellBridge(session_mode="isolated_filelab")
        self.shell.navigate("files")
        self.search_bridge = FileSearchBridge(self.search_adapter, self.shell)
        self.rename_bridge = FileRenamePreviewBridge(
            self.rename_adapter, self.search_bridge, self.shell,
        )
        self.history_bridge = FileTaskHistoryBridge(self.history_adapter)
        self.engine = QQmlEngine()
        self.qml_warnings = []
        self.engine.warnings.connect(self.qml_warnings.extend)
        context = self.engine.rootContext()
        context.setContextProperty("fileSearch", self.search_bridge)
        context.setContextProperty("fileRenamePreview", self.rename_bridge)
        context.setContextProperty("fileTaskHistory", self.history_bridge)
        component = QQmlComponent(
            self.engine, QUrl.fromLocalFile(str(APP_ROOT / "qml" / "pages" / "FilesPage.qml")),
        )
        self.component = component
        self.page = component.create(context)
        if self.page is None:
            errors = "\n".join(error.toString() for error in component.errors())
            self.fail("FilesPage.qml did not load:\n" + errors)
        self.window = QQuickWindow()
        self.window.resize(900, 650)
        self.page.setParentItem(self.window.contentItem())
        self.page.setWidth(900)
        self.page.setHeight(650)
        self.window.show()
        QTest.qWait(100)

    def tearDown(self):
        self.window.close()
        self.history_bridge.shutdown()
        self.rename_bridge.shutdown()
        self.search_bridge.shutdown()
        self.core.close()
        self.engine.deleteLater()
        QTest.qWait(20)

    def _item(self, name):
        item = self.page.findChild(QQuickItem, name)
        self.assertIsNotNone(item, f"missing QML item {name}")
        return item

    def _delegate(self, parent, name):
        pending = list(parent.childItems())
        while pending:
            item = pending.pop()
            if item.objectName() == name:
                return item
            pending.extend(item.childItems())
        self.fail(f"missing delegate item {name}")

    def _scroll_to_history(self):
        scroll = self._item("fileSearchScrollView")
        flickable = next(
            item for item in scroll.childItems()
            if "Flickable" in item.metaObject().className()
        )
        maximum = max(
            0.0, float(flickable.property("contentHeight")) - float(flickable.height()),
        )
        flickable.setProperty("contentY", maximum)
        QTest.qWait(80)
        return flickable

    def _click(self, item):
        point = item.mapToScene(QPointF(item.width() / 2, item.height() / 2)).toPoint()
        QTest.mouseClick(self.window, Qt.LeftButton, pos=point)
        QTest.qWait(40)

    def _make_history(self):
        self.assertTrue(self.search_adapter.start_search())
        deadline = time.monotonic() + 5
        while self.search_adapter.busy and time.monotonic() < deadline:
            self.search_adapter.poll()
            QTest.qWait(5)
        self.search_adapter.poll()
        self.assertEqual(self.search_adapter.lifecycle, "completed", self.search_adapter.status)
        rows = {row["name"]: row for row in self.search_adapter.results}
        self.assertTrue(self.search_adapter.toggle_result_selection(
            rows["alpha.txt"]["selection_key"], True,
        ))
        self.assertTrue(self.rename_adapter.set_rule("prefix", "copy-", ""))
        self.assertTrue(self.rename_adapter.generate_preview(), self.rename_adapter.status)
        self.assertTrue(self.rename_adapter.cancel_preview(), self.rename_adapter.status)

    def test_empty_history_detail_does_not_assign_undefined_to_text(self):
        QTest.qWait(40)
        warnings = [warning.toString() for warning in self.qml_warnings]
        undefined_text_warnings = [
            warning for warning in warnings
            if "Unable to assign [undefined] to QString" in warning
            and "FilesPage.qml" in warning
        ]
        self.assertEqual(undefined_text_warnings, [])
        self.assertEqual(self._item("fileTaskHistoryDetailNotice").property("text"), "")

    def test_refresh_and_history_selection_are_reachable_at_both_target_sizes(self):
        self._make_history()
        changes_before = self.core.tasks.store.connection.total_changes
        self._scroll_to_history()
        self.assertTrue(self._item("fileTaskHistoryRefreshButton").isVisible())
        self._click(self._item("fileTaskHistoryRefreshButton"))
        self.assertEqual(len(self.history_bridge.entries), 2)
        self.assertEqual(self.core.tasks.store.connection.total_changes, changes_before)
        self.assertTrue(self._item("fileTaskHistoryEntries").isVisible())

        self._scroll_to_history()
        entry = self._delegate(self._item("fileTaskHistoryEntries"), "fileTaskHistoryEntry_0")
        self.assertTrue(entry.isVisible())
        self._click(entry)
        self.assertTrue(
            self.history_bridge.selectedDetail,
            f"entry_click_no_selection geometry={(entry.x(), entry.y(), entry.width(), entry.height())} "
            f"scene={entry.mapToScene(QPointF(entry.width() / 2, entry.height() / 2))} "
            f"window={(self.window.width(), self.window.height())} enabled={entry.isEnabled()} "
            f"status={self.history_bridge.status}",
        )
        self.assertTrue(self._item("fileTaskHistoryDetail").isVisible())
        count_text = self._item("fileTaskHistoryDetailCounts").property("text")
        if self.history_bridge.selectedDetail["kind"] == "文件搜索":
            self.assertIn("匹配结果", count_text)
            self.assertIn("不适用（搜索任务）", count_text)
        else:
            self.assertIn("预览条目", count_text)
            self.assertIn("计划 已取消", count_text)
        self.assertEqual(self.core.tasks.store.connection.total_changes, changes_before)
        self.assertNotIn(str(self.core.isolated_root), repr(self.history_bridge.selectedDetail))
        self.assertNotIn("task_id", repr(self.history_bridge.selectedDetail))
        self.assertNotIn("plan_id", repr(self.history_bridge.selectedDetail))

        self.window.resize(1366, 768)
        self.page.setWidth(1366)
        self.page.setHeight(768)
        QTest.qWait(80)
        self._scroll_to_history()
        entry = self._delegate(self._item("fileTaskHistoryEntries"), "fileTaskHistoryEntry_0")
        entry.forceActiveFocus()
        QTest.keyClick(self.window, Qt.Key_Space)
        QTest.qWait(50)
        self.assertTrue(self.history_bridge.selectedDetail)
        self.assertEqual((self.window.width(), self.window.height()), (1366, 768))

        clear = self._item("fileTaskHistoryClearSelectionButton")
        clear.forceActiveFocus()
        QTest.keyClick(self.window, Qt.Key_Space)
        QTest.qWait(50)
        self.assertEqual(self.history_bridge.selectedDetail, {})
        self.assertEqual(self.core.tasks.store.connection.total_changes, changes_before)


if __name__ == "__main__":
    unittest.main()
