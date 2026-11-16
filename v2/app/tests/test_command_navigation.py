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
from super_brain.quick_commands import (  # noqa: E402
    MAX_RESULTS,
    QuickCommand,
    QuickCommandService,
)
from super_brain.storage import LocalStore  # noqa: E402
from super_brain.tasking import TaskService  # noqa: E402
from domain.command_navigation import CommandNavigation  # noqa: E402
from domain.workspace_core import WorkspaceEditor, WorkspaceRepository  # noqa: E402


class StaticProvider:
    def __init__(self, commands):
        self._commands = tuple(commands)
        self.catalog_notice = ""

    def commands(self):
        return self._commands


class CommandNavigationTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="core02-command-nav-")
        self.root = Path(self.temporary.name)
        self.stores: list[LocalStore] = []
        self.store, self.tasks, self.workspaces = self.make_services()
        self.first_id = self.workspaces.create_workspace("同名工作空间", "合成记录甲", [])
        self.second_id = self.workspaces.create_workspace("同名工作空间", "合成记录乙", [])
        self.repository = WorkspaceRepository(self.store, self.workspaces)
        self.editor = WorkspaceEditor(self.repository)
        self.editor.select_workspace(self.first_id)
        self.commands = QuickCommandService(self.tasks)
        self.navigation = CommandNavigation(self.commands, self.repository, self.editor)

    def tearDown(self):
        for store in reversed(self.stores):
            try:
                store.close()
            except sqlite3.Error:
                pass
        self.temporary.cleanup()

    def make_services(self):
        store = LocalStore(self.root / "isolated.sqlite3")
        self.stores.append(store)
        tasks = TaskService(store, sample_interval_seconds=10)
        return store, tasks, WorkspaceService(tasks)

    def make_competitor(self):
        store = LocalStore(self.root / "isolated.sqlite3")
        self.stores.append(store)
        tasks = TaskService(store, sample_interval_seconds=10)
        return store, tasks, WorkspaceService(tasks)

    def results_for_both(self):
        return self.navigation.search("同名工作空间")

    def index_of(self, workspace_id):
        return next(
            index for index, result in enumerate(self.navigation.results)
            if result.workspace_id == workspace_id
        )

    def test_empty_query_has_explicit_state_and_chinese_alias_uses_v1_search(self):
        self.assertEqual(self.navigation.search(""), ())
        self.assertEqual(self.navigation.selected_index, -1)
        self.assertIn("空查询", self.navigation.status)
        self.assertEqual(self.navigation.search("完全不存在的合成能力"), ())
        self.assertIn("没有匹配", self.navigation.status)
        rows = self.navigation.search("搜索文件")
        self.assertTrue(any(row.command_id == "skill.file.search" for row in rows))
        self.assertTrue(all(not row.is_workspace for row in rows))

    def test_v1_catalog_search_is_in_memory_and_does_not_write_sqlite(self):
        before = self.store.connection.total_changes
        with patch.object(self.commands, "refresh", wraps=self.commands.refresh) as refresh:
            self.navigation.search("工作空间")
        refresh.assert_not_called()
        self.assertEqual(self.store.connection.total_changes, before)
        self.assertEqual(self.navigation.commands, self.commands)

    def test_adapter_rejects_a_separate_task_service_even_when_store_is_shared(self):
        other_tasks = TaskService(self.store, sample_interval_seconds=10)
        other_commands = QuickCommandService(other_tasks)
        with self.assertRaisesRegex(ValueError, "share TaskService"):
            CommandNavigation(other_commands, self.repository, self.editor)

    def test_same_named_workspaces_keep_distinct_ids_versions_and_non_executable_state(self):
        rows = self.results_for_both()
        workspaces = [row for row in rows if row.is_workspace]
        self.assertEqual({row.workspace_id for row in workspaces}, {self.first_id, self.second_id})
        self.assertEqual(len(workspaces), 2)
        self.assertNotEqual(workspaces[0].command_id, workspaces[1].command_id)
        self.assertTrue(all(row.version == 1 for row in workspaces))
        self.assertTrue(all(not row.catalog_enabled for row in workspaces))
        self.assertTrue(all("不可启动" in row.to_dict()["availability"] for row in workspaces))
        self.assertEqual(
            {row.workspace_id_short for row in workspaces},
            {self.first_id[:8], self.second_id[:8]},
        )
        self.assertTrue(all("target_path" not in row.to_dict() for row in workspaces))

    def test_v1_search_result_cap_is_reported_without_reimplementing_matching(self):
        rows = [
            QuickCommand(
                command_id=f"synthetic:{index}",
                name=f"合成目标 {index:02d}",
                purpose="合成上限验证",
                module="测试目录",
                aliases=("命中目标",),
                action="synthetic_unconnected",
            )
            for index in range(MAX_RESULTS + 12)
        ]
        bounded = QuickCommandService(self.tasks, providers=(StaticProvider(rows),))
        navigation = CommandNavigation(bounded, self.repository, self.editor)
        matched = navigation.search("命中目标")
        self.assertEqual(len(matched), MAX_RESULTS)
        self.assertIn(str(MAX_RESULTS), navigation.status)
        self.assertIn("可能还有更多", navigation.status)

    def test_path_like_catalog_labels_are_sanitized_before_qml_dto(self):
        command = QuickCommand(
            command_id="synthetic:path-label",
            name="C:\\Users\\private\\Synthetic Report.exe",
            purpose="synthetic only",
            module="测试目录",
            aliases=("Synthetic Report",),
            action="application",
            target_type="application",
            target_id="C:\\Users\\private\\Synthetic Report.exe",
        )
        service = QuickCommandService(self.tasks, providers=(StaticProvider([command]),))
        navigation = CommandNavigation(service, self.repository, self.editor)
        result = navigation.search("Synthetic Report")[0]
        payload = result.to_dict()
        self.assertEqual(result.name, "Synthetic Report.exe")
        self.assertNotIn("C:\\Users", repr(payload))
        self.assertNotIn(str(self.root), repr(payload))

    def test_empty_target_workspace_is_viewable_but_never_executable(self):
        self.navigation.search("同名工作空间")
        self.navigation.select_index(self.index_of(self.second_id))
        selected = self.navigation.selected_result
        self.assertFalse(selected.catalog_enabled)
        before = self.store.connection.total_changes
        with patch.object(
            self.commands.workspaces, "prepare_launch", side_effect=AssertionError("must not prepare")
        ) as prepare, patch.object(
            self.commands.workspaces, "approve_launch", side_effect=AssertionError("must not approve")
        ) as approve, patch.object(
            self.commands.workspaces, "execute_launch_request", side_effect=AssertionError("must not execute")
        ) as execute:
            decision = self.navigation.confirm_selection()
        prepare.assert_not_called()
        approve.assert_not_called()
        execute.assert_not_called()
        self.assertTrue(decision.navigated)
        self.assertEqual(decision.workspace_id, self.second_id)
        self.assertEqual(self.editor.selected_workspace_id, self.second_id)
        self.assertTrue(self.editor.saved.enabled)
        self.assertEqual(self.editor.saved.items, ())
        self.assertEqual(self.store.connection.total_changes, before)
        self.assertIn("不能启动", decision.message)
        self.assertIn("不申请授权或执行", decision.message)

    def test_prepare_intent_only_locates_workspace_configuration(self):
        rows = self.navigation.search("准备同名工作空间")
        workspaces = [row for row in rows if row.is_workspace]
        self.assertEqual(len(workspaces), 2)
        self.navigation.select_index(self.index_of(self.second_id))
        with patch.object(
            self.commands.workspaces, "prepare_launch", side_effect=AssertionError("must not prepare")
        ) as prepare, patch.object(
            self.commands.workspaces, "approve_launch", side_effect=AssertionError("must not approve")
        ) as approve, patch.object(
            self.commands.workspaces, "execute_launch_request", side_effect=AssertionError("must not execute")
        ) as execute:
            decision = self.navigation.confirm_selection()
        prepare.assert_not_called()
        approve.assert_not_called()
        execute.assert_not_called()
        self.assertTrue(decision.navigated)
        self.assertIn("只定位", decision.message)
        self.assertIn("不执行", decision.message)

    def test_selection_rechecks_version_and_refuses_old_result(self):
        self.results_for_both()
        self.navigation.select_index(self.index_of(self.second_id))
        _other_store, _other_tasks, other_service = self.make_competitor()
        other_service.update_workspace(self.second_id, "同名工作空间", "外部更新", [])
        decision = self.navigation.confirm_selection()
        self.assertFalse(decision.navigated)
        self.assertEqual(self.editor.selected_workspace_id, self.first_id)
        self.assertIn("版本已更新", decision.message)
        refreshed = next(row for row in self.navigation.results if row.workspace_id == self.second_id)
        self.assertEqual(refreshed.version, 2)
        self.assertEqual(self.navigation.selected_command_id, refreshed.command_id)

    def test_navigation_to_same_selected_id_loads_confirmed_external_version(self):
        _other_store, _other_tasks, other_service = self.make_competitor()
        other_service.update_workspace(self.first_id, "同 ID 外部更新", "确认版本 v2", [])

        self.navigation.open_palette("home")
        self.navigation.search("同 ID 外部更新")
        self.navigation.select_index(self.index_of(self.first_id))
        selected_command_id = self.navigation.selected_command_id
        decision = self.navigation.confirm_selection()

        self.assertTrue(decision.navigated)
        self.assertEqual(self.editor.selected_workspace_id, self.first_id)
        self.assertEqual(self.editor.version, 2)
        self.assertEqual(self.editor.saved_description, "确认版本 v2")
        self.assertIn("v2", decision.message)
        self.assertEqual(self.navigation.query, "同 ID 外部更新")
        self.assertEqual(self.navigation.selected_command_id, selected_command_id)
        self.assertEqual(self.navigation.source_route, "home")

    def test_same_id_external_update_with_dirty_draft_is_conflict_not_success(self):
        self.editor.edit_description("未保存草稿不得覆盖")
        _other_store, _other_tasks, other_service = self.make_competitor()
        other_service.update_workspace(self.first_id, "同 ID 外部更新", "外部 v2", [])

        self.navigation.open_palette("home")
        self.navigation.search("同 ID 外部更新")
        self.navigation.select_index(self.index_of(self.first_id))
        decision = self.navigation.confirm_selection()

        self.assertFalse(decision.navigated)
        self.assertEqual(self.editor.selected_workspace_id, self.first_id)
        self.assertEqual(self.editor.version, 1)
        self.assertEqual(self.editor.saved_description, "合成记录甲")
        self.assertEqual(self.editor.draft_description, "未保存草稿不得覆盖")
        self.assertTrue(self.editor.dirty)
        self.assertTrue(self.editor.stale)
        self.assertIn("版本", decision.message)
        self.assertIn("草稿", decision.message)
        self.assertEqual(self.navigation.query, "同 ID 外部更新")
        self.assertEqual(self.navigation.source_route, "home")

    def test_navigation_rejects_version_change_between_confirmation_and_editor_load(self):
        self.results_for_both()
        self.navigation.select_index(self.index_of(self.second_id))
        _other_store, _other_tasks, other_service = self.make_competitor()
        select_workspace = self.editor.select_workspace

        def update_before_editor_reads(workspace_id):
            other_service.update_workspace(
                workspace_id, "选择期间又更新", "外部 v2", [],
            )
            return select_workspace(workspace_id)

        with patch.object(self.editor, "select_workspace", side_effect=update_before_editor_reads):
            decision = self.navigation.confirm_selection()

        self.assertFalse(decision.navigated)
        self.assertIn("版本", decision.message)
        self.assertEqual(self.editor.selected_workspace_id, self.second_id)
        self.assertEqual(self.editor.version, 2)
        self.assertEqual(self.editor.saved_description, "外部 v2")
        self.assertEqual(self.navigation.query, "同名工作空间")
        self.assertEqual(self.navigation.selected_workspace_id, self.second_id)

    def test_deleted_result_is_rejected_and_not_navigated_to(self):
        self.results_for_both()
        self.navigation.select_index(self.index_of(self.second_id))
        _other_store, _other_tasks, other_service = self.make_competitor()
        other_service.delete_workspace(self.second_id)
        decision = self.navigation.confirm_selection()
        self.assertFalse(decision.navigated)
        self.assertIn("已删除", decision.message)
        self.assertEqual(self.editor.selected_workspace_id, self.first_id)
        self.assertFalse(any(row.workspace_id == self.second_id for row in self.navigation.results))
        self.assertEqual(self.navigation.selected_workspace_id, self.second_id)

    def test_currently_disabled_workspace_can_only_be_opened_read_only(self):
        _other_store, _other_tasks, other_service = self.make_competitor()
        other_service.set_workspace_enabled(self.second_id, False)
        self.navigation.open_palette("home")
        self.navigation.search("同名工作空间")
        result = next(row for row in self.navigation.results if row.workspace_id == self.second_id)
        self.assertFalse(result.catalog_enabled)
        self.navigation.select_index(self.index_of(self.second_id))
        decision = self.navigation.confirm_selection()
        self.assertTrue(decision.navigated)
        self.assertEqual(self.editor.selected_workspace_id, self.second_id)
        self.assertFalse(self.editor.saved.enabled)
        self.assertIn("只读查看", decision.message)
        self.assertFalse(self.editor.save())

    def test_disabled_or_changed_target_after_search_requires_fresh_selection(self):
        self.results_for_both()
        self.navigation.select_index(self.index_of(self.second_id))
        _other_store, _other_tasks, other_service = self.make_competitor()
        other_service.set_workspace_enabled(self.second_id, False)
        decision = self.navigation.confirm_selection()
        self.assertFalse(decision.navigated)
        self.assertIn("版本已更新", decision.message)
        self.assertEqual(self.editor.selected_workspace_id, self.first_id)

    def test_dirty_workspace_draft_blocks_navigation_to_a_different_id(self):
        self.editor.edit_name("未保存的甲工作空间草稿")
        self.results_for_both()
        self.navigation.select_index(self.index_of(self.second_id))
        decision = self.navigation.confirm_selection()
        self.assertFalse(decision.navigated)
        self.assertEqual(self.editor.selected_workspace_id, self.first_id)
        self.assertEqual(self.editor.draft_name, "未保存的甲工作空间草稿")
        self.assertTrue(self.editor.dirty)
        self.assertIn("未保存草稿", decision.message)

    def test_non_workspace_commands_are_never_routed_or_executed(self):
        self.navigation.search("搜索文件")
        index = next(
            index for index, row in enumerate(self.navigation.results)
            if row.command_id == "skill.file.search"
        )
        self.navigation.select_index(index)
        before = self.store.connection.total_changes
        with patch.object(
            self.commands.workspaces, "prepare_launch", side_effect=AssertionError("must not prepare")
        ) as prepare, patch.object(
            self.commands.workspaces, "approve_launch", side_effect=AssertionError("must not approve")
        ) as approve, patch.object(
            self.commands.workspaces, "execute_launch_request", side_effect=AssertionError("must not execute")
        ) as execute:
            decision = self.navigation.confirm_selection()
        prepare.assert_not_called()
        approve.assert_not_called()
        execute.assert_not_called()
        self.assertFalse(decision.navigated)
        self.assertIn("本批未接入", decision.message)
        self.assertIn("没有执行", decision.message)
        self.assertEqual(self.editor.selected_workspace_id, self.first_id)
        self.assertEqual(self.store.connection.total_changes, before)

    def test_confirm_without_explicit_selection_does_not_choose_first_result(self):
        self.results_for_both()
        self.assertEqual(self.navigation.selected_index, -1)
        decision = self.navigation.confirm_selection()
        self.assertFalse(decision.navigated)
        self.assertIn("明确选择", decision.message)

    def test_cross_thread_search_is_rejected_before_using_core_services(self):
        outcomes = []

        def search_from_worker():
            try:
                self.navigation.search("工作空间")
            except Exception as exc:
                outcomes.append(exc)

        before = self.store.connection.total_changes
        worker = threading.Thread(target=search_from_worker)
        worker.start()
        worker.join(timeout=2)
        self.assertFalse(worker.is_alive())
        self.assertEqual(len(outcomes), 1)
        self.assertIn("界面线程", str(outcomes[0]))
        self.assertEqual(self.store.connection.total_changes, before)


if __name__ == "__main__":
    unittest.main()
