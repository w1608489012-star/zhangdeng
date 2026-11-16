from __future__ import annotations

import sqlite3
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch


APP_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = APP_ROOT.parents[1]
V1_SOURCE = REPOSITORY_ROOT / "src"
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))
if str(V1_SOURCE) not in sys.path:
    sys.path.insert(0, str(V1_SOURCE))

from super_brain.automation import WorkspaceService  # noqa: E402
from super_brain.storage import LocalStore  # noqa: E402
from super_brain.tasking import TaskService  # noqa: E402
from domain.workspace_core import (  # noqa: E402
    WorkspaceEditor,
    WorkspaceRepository,
)
from workspace_core_bridge import create_isolated_bridge  # noqa: E402


class WorkspaceCoreTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="workspace-core01-")
        self.root = Path(self.temporary.name)
        self.stores: list[LocalStore] = []
        self.store, self.tasks, self.service = self.make_services(self.root / "isolated.sqlite3")
        self.first_id = self.service.create_workspace("同名工作空间", "第一条合成记录", [])
        self.second_id = self.service.create_workspace("同名工作空间", "第二条合成记录", [])
        self.repository = WorkspaceRepository(self.store, self.service)
        self.editor = WorkspaceEditor(self.repository)
        self.assertTrue(self.editor.select_workspace(self.first_id))

    def tearDown(self):
        for store in reversed(self.stores):
            try:
                store.close()
            except sqlite3.Error:
                pass
        self.temporary.cleanup()

    def make_services(self, path: Path):
        store = LocalStore(path)
        self.stores.append(store)
        tasks = TaskService(store, sample_interval_seconds=10)
        service = WorkspaceService(tasks)
        return store, tasks, service

    def competitor(self):
        return self.make_services(self.root / "isolated.sqlite3")

    def test_empty_list_has_no_selection_and_does_not_create_data(self):
        empty_store, _tasks, empty_service = self.make_services(self.root / "empty.sqlite3")
        editor = WorkspaceEditor(WorkspaceRepository(empty_store, empty_service))
        self.assertEqual(editor.workspaces, ())
        self.assertIsNone(editor.selected_workspace_id)
        self.assertIn("没有工作空间", editor.status)

    def test_two_same_named_workspaces_keep_distinct_stable_ids(self):
        rows = self.repository.list_workspaces()
        selected = [row for row in rows if row.name == "同名工作空间"]
        self.assertEqual(len(selected), 2)
        self.assertEqual({row.workspace_id for row in selected}, {self.first_id, self.second_id})
        self.assertNotEqual(selected[0].workspace_id, selected[1].workspace_id)
        self.assertEqual({row.version for row in selected}, {1})
        self.assertTrue(all(row.items == () for row in selected))

    def test_select_and_reselect_loads_current_service_snapshot(self):
        self.assertTrue(self.editor.select_workspace(self.second_id))
        self.assertEqual(self.editor.selected_workspace_id, self.second_id)
        self.assertEqual(self.editor.saved_description, "第二条合成记录")
        self.assertFalse(self.editor.dirty)
        self.assertTrue(self.editor.select_workspace(self.first_id))
        self.assertEqual(self.editor.selected_workspace_id, self.first_id)
        self.assertEqual(self.editor.saved_description, "第一条合成记录")

    def test_selecting_same_clean_id_reloads_external_version(self):
        _other_store, _other_tasks, other_service = self.competitor()
        other_service.update_workspace(self.first_id, "同一 ID 的新名称", "外部 v2", [])

        self.assertTrue(self.editor.select_workspace(self.first_id))
        self.assertEqual(self.editor.selected_workspace_id, self.first_id)
        self.assertEqual(self.editor.version, 2)
        self.assertEqual(self.editor.saved_name, "同一 ID 的新名称")
        self.assertEqual(self.editor.saved_description, "外部 v2")
        self.assertEqual(self.editor.draft_description, "外部 v2")
        self.assertFalse(self.editor.dirty)

    def test_same_id_external_update_rejects_selection_and_preserves_dirty_draft(self):
        self.editor.edit_description("未保存本地草稿")
        _other_store, _other_tasks, other_service = self.competitor()
        other_service.update_workspace(self.first_id, "外部名称", "外部 v2", [])

        self.assertFalse(self.editor.select_workspace(self.first_id))
        self.assertEqual(self.editor.selected_workspace_id, self.first_id)
        self.assertEqual(self.editor.version, 1)
        self.assertEqual(self.editor.saved_description, "第一条合成记录")
        self.assertEqual(self.editor.draft_description, "未保存本地草稿")
        self.assertTrue(self.editor.dirty)
        self.assertTrue(self.editor.stale)
        self.assertIn("版本", self.editor.status)
        self.assertIn("草稿仍保留", self.editor.status)

    def test_dirty_selection_refusal_preserves_the_draft(self):
        self.editor.edit_name("本地草稿")
        self.assertFalse(self.editor.select_workspace(self.second_id))
        self.assertEqual(self.editor.selected_workspace_id, self.first_id)
        self.assertEqual(self.editor.draft_name, "本地草稿")
        self.assertTrue(self.editor.dirty)
        self.assertIn("草稿", self.editor.status)

    def test_save_updates_v1_service_and_reloads_new_version(self):
        self.editor.edit_name("已保存名称")
        self.editor.edit_description("已保存说明")
        self.assertTrue(self.editor.save())
        self.assertFalse(self.editor.dirty)
        self.assertEqual(self.editor.version, 2)
        row = self.store.workspace(self.first_id)
        self.assertEqual((row["name"], row["description"], row["version"]), ("已保存名称", "已保存说明", 2))
        service_snapshot = next(x for x in self.service.list_workspaces() if x["workspace_id"] == self.first_id)
        self.assertEqual((service_snapshot["name"], service_snapshot["description"]), ("已保存名称", "已保存说明"))

    def test_unchanged_save_does_not_call_v1_update_or_increment_version(self):
        with patch.object(self.service, "update_workspace", wraps=self.service.update_workspace) as update:
            self.assertTrue(self.editor.save())
        update.assert_not_called()
        self.assertEqual(self.editor.version, 1)
        self.assertFalse(self.editor.dirty)
        self.assertIn("没有变化", self.editor.status)

    def test_empty_name_is_rejected_without_touching_database_or_draft(self):
        self.editor.edit_name("   ")
        self.assertFalse(self.editor.save())
        self.assertEqual(self.store.workspace(self.first_id)["version"], 1)
        self.assertEqual(self.store.workspace(self.first_id)["name"], "同名工作空间")
        self.assertEqual(self.editor.draft_name, "   ")
        self.assertTrue(self.editor.dirty)
        self.assertIn("不能为空", self.editor.status)

    def test_external_version_change_rejects_stale_save_and_keeps_draft(self):
        self.editor.edit_name("本地草稿")
        _other_store, _other_tasks, other_service = self.competitor()
        other_service.update_workspace(self.first_id, "另一窗口的新名称", "远端", [])
        self.assertFalse(self.editor.save())
        self.assertEqual(self.store.workspace(self.first_id)["name"], "另一窗口的新名称")
        self.assertEqual(self.store.workspace(self.first_id)["version"], 2)
        self.assertEqual(self.editor.draft_name, "本地草稿")
        self.assertTrue(self.editor.dirty)
        self.assertIn("版本", self.editor.status)

    def test_deleted_workspace_conflict_preserves_draft(self):
        self.editor.edit_description("待保存草稿")
        _other_store, _other_tasks, other_service = self.competitor()
        other_service.delete_workspace(self.first_id)
        self.assertFalse(self.editor.save())
        self.assertEqual(self.editor.draft_description, "待保存草稿")
        self.assertTrue(self.editor.dirty)
        self.assertIn("删除", self.editor.status)
        self.assertIsNone(self.store.workspace(self.first_id))

    def test_disabled_workspace_conflict_preserves_draft(self):
        self.editor.edit_name("待保存草稿")
        _other_store, _other_tasks, other_service = self.competitor()
        other_service.set_workspace_enabled(self.first_id, False)
        self.assertFalse(self.editor.save())
        self.assertEqual(self.editor.draft_name, "待保存草稿")
        self.assertTrue(self.editor.dirty)
        self.assertIn("停用", self.editor.status)

    def test_persistence_failure_is_sanitized_and_preserves_draft(self):
        self.editor.edit_name("保存失败后保留")
        with patch.object(
            self.service,
            "update_workspace",
            side_effect=sqlite3.OperationalError("locked C:\\Users\\private\\workspace.sqlite3"),
        ):
            self.assertFalse(self.editor.save())
        self.assertTrue(self.editor.dirty)
        self.assertEqual(self.editor.draft_name, "保存失败后保留")
        self.assertEqual(self.store.workspace(self.first_id)["version"], 1)
        self.assertIn("数据库", self.editor.status)
        self.assertNotIn("C:\\Users", self.editor.status)
        self.assertNotIn("workspace.sqlite3", self.editor.status)

    def test_error_after_v1_commit_keeps_draft_and_requires_reload(self):
        self.editor.edit_name("提交后反馈异常")
        update = self.service.update_workspace

        def commit_then_raise(*args, **kwargs):
            update(*args, **kwargs)
            raise RuntimeError("synthetic post-commit callback failure")

        with patch.object(self.service, "update_workspace", side_effect=commit_then_raise):
            self.assertFalse(self.editor.save())
        self.assertEqual(self.store.workspace(self.first_id)["version"], 2)
        self.assertEqual(self.store.workspace(self.first_id)["name"], "提交后反馈异常")
        self.assertEqual(self.editor.draft_name, "提交后反馈异常")
        self.assertTrue(self.editor.dirty)
        self.assertTrue(self.editor.stale)
        self.assertIn("重新读取", self.editor.status)

    def test_explicit_discard_and_reload_is_required_before_draft_is_dropped(self):
        self.editor.edit_name("保留直到显式丢弃")
        _other_store, _other_tasks, other_service = self.competitor()
        other_service.update_workspace(self.first_id, "更新后的已保存名称", "", [])
        self.assertFalse(self.editor.reload_selected())
        self.assertEqual(self.editor.draft_name, "保留直到显式丢弃")
        self.assertTrue(self.editor.discard_and_reload())
        self.assertEqual(self.editor.draft_name, "更新后的已保存名称")
        self.assertEqual(self.editor.version, 2)
        self.assertFalse(self.editor.dirty)

    def test_commit_reopens_with_saved_name_and_version(self):
        self.editor.edit_name("关库后再次读取")
        self.assertTrue(self.editor.save())
        self.store.close()
        self.stores.remove(self.store)
        reopened, _tasks, service = self.make_services(self.root / "isolated.sqlite3")
        snapshot = WorkspaceRepository(reopened, service).get_workspace(self.first_id)
        self.assertEqual(snapshot.name, "关库后再次读取")
        self.assertEqual(snapshot.version, 2)

    def test_repository_holds_sqlite_write_transaction_through_v1_service_call(self):
        other_store, _other_tasks, _other_service = self.competitor()

        class ObservedWorkspaceService(WorkspaceService):
            def __init__(inner_self, tasks, competitor_store):
                super().__init__(tasks)
                inner_self.competitor_store = competitor_store
                inner_self.compare_transaction_open = False
                inner_self.competitor_writer_blocked = False

            def update_workspace(inner_self, workspace_id, name, description, items):
                inner_self.compare_transaction_open = inner_self.store.connection.in_transaction
                inner_self.competitor_store.connection.execute("PRAGMA busy_timeout = 50")
                with self.assertRaises(sqlite3.OperationalError):
                    inner_self.competitor_store.connection.execute("BEGIN IMMEDIATE")
                inner_self.competitor_writer_blocked = True
                inner_self.competitor_store.connection.rollback()
                return super().update_workspace(workspace_id, name, description, items)

        observed = ObservedWorkspaceService(self.tasks, other_store)
        atomic_editor = WorkspaceEditor(WorkspaceRepository(self.store, observed))
        atomic_editor.select_workspace(self.first_id)
        atomic_editor.edit_name("事务保护保存")
        self.assertTrue(atomic_editor.save())
        self.assertTrue(observed.compare_transaction_open)
        self.assertTrue(observed.competitor_writer_blocked)
        self.assertEqual(self.store.workspace(self.first_id)["version"], 2)
        self.assertEqual(self.store.workspace(self.first_id)["name"], "事务保护保存")

    def test_adapter_rejects_cross_thread_store_access(self):
        outcome = []

        def read_on_other_thread():
            try:
                self.repository.list_workspaces()
            except Exception as exc:  # capture the boundary error for assertion
                outcome.append(exc)

        worker = threading.Thread(target=read_on_other_thread)
        worker.start()
        worker.join(timeout=2)
        self.assertFalse(worker.is_alive())
        self.assertEqual(len(outcome), 1)
        self.assertIn("线程", str(outcome[0]))

    def test_service_target_path_is_never_exposed_in_snapshot_or_error(self):
        synthetic_executable = self.root / "Synthetic Editor.exe"
        synthetic_executable.write_bytes(b"synthetic fixture; never executed")
        application_id = self.tasks.register_application(str(synthetic_executable))
        workspace_id = self.service.create_workspace(
            "含合成登记目标", "合成", [("application", application_id)],
        )
        snapshot = self.repository.get_workspace(workspace_id)
        self.assertEqual(snapshot.items[0].target_id, application_id)
        self.assertEqual(snapshot.items[0].target_type, "application")
        self.assertEqual(snapshot.items[0].state, "available")
        self.assertNotIn(str(synthetic_executable), repr(snapshot))
        self.assertNotIn("target_path", repr(snapshot))
        editor = WorkspaceEditor(self.repository)
        self.assertTrue(editor.select_workspace(workspace_id))
        editor.edit_name("保持目标身份")
        self.assertTrue(editor.save())
        reloaded = self.repository.get_workspace(workspace_id)
        self.assertEqual(reloaded.items, snapshot.items)
        self.tasks.set_application_enabled(application_id, False)
        disabled_snapshot = self.repository.get_workspace(workspace_id)
        self.assertFalse(disabled_snapshot.items[0].enabled)
        self.assertEqual(disabled_snapshot.items[0].state, "disabled")

    def test_isolated_bridge_factory_creates_only_temporary_synthetic_rows(self):
        bridge = create_isolated_bridge(REPOSITORY_ROOT)
        resource = bridge._isolated_resource
        try:
            self.assertTrue(bridge.enabled)
            self.assertEqual(len(bridge.workspaces), 2)
            self.assertNotEqual(
                bridge.workspaces[0]["workspace_id"],
                bridge.workspaces[1]["workspace_id"],
            )
            database = Path(resource.store.database_path)
            self.assertEqual(database.parent, Path(resource.temporary_directory.name))
            self.assertTrue(database.is_file())
            self.assertTrue(all(not row["items"] for row in bridge.workspaces))
        finally:
            bridge.close()


if __name__ == "__main__":
    unittest.main()
