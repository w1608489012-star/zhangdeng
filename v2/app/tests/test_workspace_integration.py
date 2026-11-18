"""Cross-module workspace/plan/history regression tests with isolated SQLite."""

from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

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


class WorkspaceIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="integration-fix01-")
        self.root = Path(self.temporary.name)
        self.store = LocalStore(self.root / "isolated.sqlite3")
        self.tasks = TaskService(self.store, sample_interval_seconds=10)
        self.service = WorkspaceService(self.tasks)
        ready = self.root / "Synthetic Target.exe"
        ready.write_bytes(b"synthetic non-runnable integration target\n")
        target_id = self.tasks.register_application(str(ready))
        targets = [("application", target_id)]
        self.workspace_a = self.service.create_workspace(
            "同名合成空间", "空间 A", targets,
        )
        self.workspace_b = self.service.create_workspace(
            "同名合成空间", "空间 B", targets,
        )
        self.repository = WorkspaceRepository(self.store, self.service)
        self.editor = WorkspaceEditor(self.repository)
        self.assertTrue(self.editor.select_workspace(self.workspace_a))
        self.core = WorkspaceCoreBridge(self.editor, tasks=self.tasks)
        self.plan_adapter = PlanPreviewAdapter(self.service, self.repository, self.editor)
        self.plan_bridge = PlanPreviewBridge(self.plan_adapter)
        self.history_adapter = WorkspaceHistoryAdapter(self.store)
        self.history_bridge = WorkspaceHistoryBridge(self.history_adapter)
        self.coordinator = WorkspaceCoordinator(
            self.editor,
            self.plan_adapter,
            self.history_bridge,
            plan_view_changed=self.plan_bridge.notify_changed,
        )
        self.core.set_coordinator(self.coordinator)
        self.plan_bridge.set_coordinator(self.coordinator)
        self.history_bridge.setWorkspaceId(self.workspace_a)
        self.core.changed.connect(
            lambda: self.history_bridge.setWorkspaceId(self.core.selectedId)
        )
        self.navigator = CommandNavigation(
            QuickCommandService(self.tasks), self.repository, self.editor,
            workspace_coordinator=self.coordinator,
        )
        self.command_bridge = CommandNavigationBridge(
            self.navigator, self.core, ShellBridge(),
        )

    def tearDown(self):
        try:
            self.plan_adapter.shutdown()
        finally:
            self.core.close()
            self.store.close()
            self.temporary.cleanup()

    def _select_search_result(self, workspace_id):
        self.navigator.open_palette("workspace")
        self.navigator.search("同名合成空间")
        index = next(
            i for i, result in enumerate(self.navigator.results)
            if result.workspace_id == workspace_id
        )
        self.navigator.select_index(index)
        return self.navigator.selected_command_id

    def test_workspace_list_cannot_switch_away_from_unresolved_plan_and_draft(self):
        self.plan_adapter.generate()
        self.editor.edit_description("保留的 A 草稿")
        before = self.store.connection.total_changes
        with patch.object(
            self.service, "cancel", side_effect=AssertionError("selection must not cancel")
        ) as cancel:
            self.core.selectWorkspace(self.workspace_b)
        cancel.assert_not_called()
        self.assertEqual(self.editor.selected_workspace_id, self.workspace_a)
        self.assertEqual(self.editor.draft_description, "保留的 A 草稿")
        self.assertEqual(self.editor.saved.description, "空间 A")
        self.assertEqual(self.plan_adapter.lifecycle, "awaiting_authorization")
        self.assertIn("计划", self.core.status)
        self.assertEqual(self.store.connection.total_changes, before)

    def test_ctrl_k_uses_same_guard_and_preserves_search_context(self):
        self.plan_adapter.generate()
        self.editor.edit_description("Ctrl K 保留的 A 草稿")
        command_id = self._select_search_result(self.workspace_b)
        before = self.store.connection.total_changes
        self.command_bridge.confirmSelection()
        self.assertEqual(self.editor.selected_workspace_id, self.workspace_a)
        self.assertEqual(self.editor.draft_description, "Ctrl K 保留的 A 草稿")
        self.assertEqual(self.navigator.query, "同名合成空间")
        self.assertEqual(self.navigator.source_route, "workspace")
        self.assertEqual(self.navigator.selected_command_id, command_id)
        self.assertEqual(self.navigator.selected_workspace_id, self.workspace_b)
        self.assertFalse(self.command_bridge.returnAvailable)
        self.assertIn("计划", self.navigator.status)
        self.assertEqual(self.plan_adapter.lifecycle, "awaiting_authorization")
        self.assertEqual(self.store.connection.total_changes, before)

    def test_verified_cancel_clears_obsolete_unresolved_plan_switch_warning(self):
        self.plan_bridge.generate()
        self.assertFalse(self.core.selectWorkspace(self.workspace_b))
        self.assertIn("存在未解决的启动前计划", self.core.status)

        self.plan_bridge.cancelPlan()

        self.assertEqual(self.plan_adapter.lifecycle, "cancelled")
        self.assertFalse(self.core.status.startswith("存在未解决的启动前计划"))
        self.assertTrue(self.history_adapter.select_run(0, expected_workspace_id=self.workspace_a))
        self.assertEqual(self.history_adapter.detail.consistency, "verified_cancelled")

    def test_unknown_cancel_remains_a_switch_blocker_without_retry(self):
        self.plan_adapter.generate()
        with patch.object(
            self.service, "cancel", side_effect=RuntimeError("synthetic cancel uncertainty")
        ) as cancel:
            self.assertFalse(self.plan_adapter.cancel())
            self.assertEqual(self.plan_adapter.lifecycle, "unknown")
            before_switch = self.store.connection.total_changes
            self.core.selectWorkspace(self.workspace_b)
            self.assertEqual(self.editor.selected_workspace_id, self.workspace_a)
            self.assertIn("计划", self.core.status)
            self.assertEqual(self.store.connection.total_changes, before_switch)
            self.assertEqual(cancel.call_count, 1)

    def test_verified_cancel_allows_switch_clears_current_plan_but_keeps_history(self):
        self.plan_bridge.generate()
        self.plan_bridge.cancelPlan()
        self.assertEqual(self.plan_adapter.lifecycle, "cancelled")
        self.assertEqual(len(self.history_adapter.runs), 1)
        self.core.selectWorkspace(self.workspace_b)
        self.assertEqual(self.editor.selected_workspace_id, self.workspace_b)
        self.assertFalse(self.plan_bridge.hasPreview)
        self.assertEqual(self.plan_bridge.workspaceIdShort, "")
        self.assertEqual(self.history_bridge.runs, [])
        self.core.selectWorkspace(self.workspace_a)
        self.assertEqual(self.editor.selected_workspace_id, self.workspace_a)
        self.assertEqual(len(self.history_bridge.runs), 1)
        self.assertTrue(self.history_adapter.select_run(0, expected_workspace_id=self.workspace_a))
        self.assertEqual(self.history_bridge.detailConsistency, "verified_cancelled")
        self.assertEqual(self.store.workspace_runs(self.workspace_a, limit=10)[0]["state"], "cancelled")

    def test_explicit_generate_and_cancel_synchronize_history_without_manual_refresh(self):
        self.assertEqual(self.history_bridge.runs, [])
        self.plan_bridge.generate()
        self.assertEqual(len(self.history_bridge.runs), 1)
        self.assertEqual(self.history_bridge.runs[0]["run_state"], "awaiting_authorization")
        self.assertEqual(self.history_bridge.runs[0]["task_state"], "awaiting_authorization")
        run_id = self.history_bridge.runs[0]["run_id_short"]
        after_first_generate = self.store.connection.total_changes

        self.plan_bridge.generate()
        self.assertEqual(self.store.connection.total_changes, after_first_generate)
        self.assertEqual(len(self.store.workspace_runs(self.workspace_a, limit=10)), 1)
        self.assertEqual(len(self.history_bridge.runs), 1)

        self.plan_bridge.cancelPlan()
        self.assertEqual(len(self.history_bridge.runs), 1)
        self.assertEqual(self.history_bridge.runs[0]["run_id_short"], run_id)
        self.assertEqual(self.history_bridge.runs[0]["run_state"], "cancelled")
        self.assertTrue(self.history_adapter.select_run(0, expected_workspace_id=self.workspace_a))
        self.assertEqual(self.history_bridge.detailConsistency, "verified_cancelled")
        self.assertTrue(self.history_bridge.cancellationVerified)

    def test_partial_preview_write_with_uncertain_cancel_syncs_unknown_history(self):
        original_record = self.store.record_permission_decision

        def fail_preview_audit(**kwargs):
            if kwargs.get("action") == "workspace_preview":
                raise RuntimeError("synthetic preview audit failure")
            return original_record(**kwargs)

        with patch.object(
            self.store, "record_permission_decision", side_effect=fail_preview_audit,
        ), patch.object(
            self.service, "cancel", side_effect=RuntimeError("synthetic cancel uncertainty"),
        ) as cancel:
            self.plan_bridge.generate()

        cancel.assert_called_once()
        self.assertEqual(self.plan_adapter.lifecycle, "unknown")
        self.assertEqual(len(self.history_bridge.runs), 1)
        self.assertTrue(self.history_adapter.select_run(0, expected_workspace_id=self.workspace_a))
        self.assertEqual(self.history_adapter.detail.consistency, "unknown")
        self.assertFalse(self.history_adapter.detail.cancellation_verified)
        self.assertNotIn("没有执行", self.history_adapter.detail.status_text)


if __name__ == "__main__":
    unittest.main()

