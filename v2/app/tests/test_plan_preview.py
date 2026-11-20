"""Isolated V1 plan-preview lifecycle tests; no real target is executed."""

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from uuid import UUID
from unittest.mock import patch


APP_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = APP_ROOT.parents[1]
V1_SOURCE = REPOSITORY_ROOT / "src"
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))
if str(V1_SOURCE) not in sys.path:
    sys.path.insert(0, str(V1_SOURCE))

from super_brain.automation import WorkspacePlanItem, WorkspaceService  # noqa: E402
from super_brain.permissions import PermissionDenied  # noqa: E402
from super_brain.storage import LocalStore  # noqa: E402
from super_brain.tasking import TaskService  # noqa: E402
from domain.plan_preview import PlanPreviewAdapter  # noqa: E402
from domain.workspace_core import WorkspaceEditor, WorkspaceRepository  # noqa: E402
from domain.workspace_coordination import WorkspaceCoordinator  # noqa: E402
from workspace_core_bridge import create_isolated_bridge  # noqa: E402


class PlanPreviewTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="core03-plan-preview-")
        self.root = Path(self.temporary.name)
        self.store = LocalStore(self.root / "isolated.sqlite3")
        self.tasks = TaskService(self.store, sample_interval_seconds=10)
        self.service = WorkspaceService(self.tasks)
        self.ready_path = self.root / "Synthetic Ready.exe"
        self.blocked_path = self.root / "Synthetic Blocked.exe"
        self.ready_path.write_bytes(b"synthetic non-runnable placeholder\n")
        self.blocked_path.write_bytes(b"synthetic blocked placeholder\n")
        self.ready_id = self.tasks.register_application(str(self.ready_path))
        self.blocked_id = self.tasks.register_application(str(self.blocked_path))
        self.tasks.set_application_enabled(self.blocked_id, False)
        self.workspace_id = self.service.create_workspace(
            "合成计划工作空间", "只用于 CORE03 隔离测试。",
            [("application", self.ready_id), ("application", self.blocked_id)],
        )
        self.repository = WorkspaceRepository(self.store, self.service)
        self.editor = WorkspaceEditor(self.repository)
        self.assertTrue(self.editor.select_workspace(self.workspace_id))
        self.adapter = PlanPreviewAdapter(self.service, self.repository, self.editor)

    def tearDown(self):
        try:
            self.adapter.shutdown()
        finally:
            self.store.close()
            self.temporary.cleanup()

    def _counts(self):
        return (
            len(self.store.list_tasks(limit=10000)),
            len(self.store.workspace_runs(limit=10000)),
            len(self.store.permission_audit(limit=10000)),
        )

    def test_generation_is_explicit_idempotent_and_cancel_is_audited_without_execution(self):
        before = self._counts()
        before_changes = self.store.connection.total_changes
        real_prepare = self.service.prepare_launch
        with patch.object(self.service, "prepare_launch", wraps=real_prepare) as prepare, \
             patch.object(self.service, "approve_launch", side_effect=AssertionError("must not approve")) as approve, \
             patch.object(self.service, "execute_launch_request", side_effect=AssertionError("must not execute")) as execute, \
             patch.object(self.tasks.permissions, "issue_local_operation", side_effect=AssertionError("must not issue authorization")) as issue, \
             patch.object(self.tasks, "prepare_launch", side_effect=AssertionError("must not create application execution preview")) as task_preview:
            view = self.adapter.generate()
            second_view = self.adapter.generate()
            generated_task = self.store.list_tasks(limit=1)[0]
            generated_run = self.store.workspace_runs(limit=1)[0]
            generated_items = self.store.workspace_run_items(generated_run["run_id"])
            self.assertEqual(generated_task["status"], "awaiting_authorization")
            self.assertEqual(generated_run["state"], "awaiting_authorization")
            self.assertIsNone(generated_run["confirmed_at_utc"])
            self.assertIsNone(generated_run["started_at_utc"])
            self.assertEqual([row["state"] for row in generated_items], ["ready", "blocked"])
            self.assertGreater(self.store.connection.total_changes, before_changes)
            self.assertTrue(self.adapter.cancel())
            self.assertFalse(self.adapter.cancel())

        prepare.assert_called_once_with(self.workspace_id, expected_version=1)
        approve.assert_not_called()
        execute.assert_not_called()
        issue.assert_not_called()
        task_preview.assert_not_called()
        self.assertEqual(before[0], 0)
        self.assertEqual(self._counts()[0], 1)
        self.assertEqual(self._counts()[1], 1)
        self.assertEqual(view.workspace_version, 1)
        self.assertEqual([item.state for item in view.items], ["ready", "blocked"])
        self.assertIn("目标授权或权限预检未通过", view.items[1].status_text)
        self.assertEqual(second_view.items, view.items)
        self.assertEqual(self.adapter.lifecycle, "cancelled")
        self.assertEqual(self.adapter._verified_items[0].state, "not_attempted")
        self.assertEqual(self.adapter._verified_items[1].state, "blocked")
        self.assertIn("上次计划已核验取消", self.adapter.status)
        self.assertIn("不会再次调用", self.adapter.status)
        self.assertNotIn(str(self.root), repr(view.to_dict()))
        for forbidden in ("target_path", "task_id", "run_id", "authorization"):
            self.assertNotIn(forbidden, view.to_dict())
        task = self.store.list_tasks(limit=10)[0]
        run = self.store.workspace_runs(limit=10)[0]
        self.assertEqual(task["status"], "cancelled")
        self.assertEqual(run["state"], "cancelled")
        audit = [row for row in self.store.permission_audit(100) if row["task_id"] == task["task_id"]]
        self.assertTrue(any(row["action"] == "workspace_preview" for row in audit))
        self.assertTrue(any(row["action"] == "workspace_cancel" and row["decision"] == "denied" for row in audit))

    def test_unknown_plan_owner_is_compared_with_full_selected_workspace_id(self):
        workspace_a = "c0ffee01-0000-4000-8000-000000000001"
        workspace_b = "c0ffee01-0000-4000-8000-000000000002"
        targets = [("application", self.ready_id), ("application", self.blocked_id)]
        with patch(
            "super_brain.automation.uuid.uuid4",
            side_effect=[UUID(workspace_a), UUID(workspace_b)],
        ):
            self.service.create_workspace("合成空间 A", "Owner A", targets)
            self.service.create_workspace("合成空间 B", "Selected B", targets)
        self.assertNotEqual(workspace_a, workspace_b)
        self.assertEqual(workspace_a[:8], workspace_b[:8])
        self.assertTrue(self.editor.refresh_workspaces())
        self.assertTrue(self.editor.select_workspace(workspace_a))

        self.assertIsNotNone(self.adapter.generate())
        self.assertEqual(self.adapter.owner_workspace_id, workspace_a)
        self.assertTrue(self.adapter.belongs_to_selected_workspace)
        self.assertEqual(self.adapter.view.workspace_id_short, workspace_a[:8])
        with patch.object(self.service, "cancel", side_effect=RuntimeError("synthetic cancellation uncertainty")):
            self.adapter.cancel()
        self.assertEqual(self.adapter.lifecycle, "unknown")

        coordinator = WorkspaceCoordinator(self.editor, self.adapter)
        self.assertFalse(coordinator.select_workspace(workspace_b))
        self.assertEqual(self.editor.selected_workspace_id, workspace_a)
        self.assertTrue(self.adapter.belongs_to_selected_workspace)

        # Model an already inconsistent in-memory view only after proving the
        # real coordinator guard rejects this switch; production routing stays guarded.
        self.assertTrue(self.editor.select_workspace(workspace_b))
        self.assertEqual(self.adapter.view.workspace_id_short, workspace_b[:8])
        before = self.store.connection.total_changes
        self.assertFalse(self.adapter.belongs_to_selected_workspace)
        self.assertEqual(self.store.connection.total_changes, before)

    def test_dirty_draft_previews_only_saved_version_and_marks_exclusion(self):
        self.editor.edit_name("未保存的合成草稿")
        view = self.adapter.generate()
        self.assertIsNotNone(view)
        self.assertTrue(view.draft_excluded)
        self.assertEqual(view.workspace_name, "合成计划工作空间")
        self.assertEqual(view.workspace_version, 1)
        self.assertEqual(self.store.workspace(self.workspace_id)["name"], "合成计划工作空间")
        self.assertIn("未保存草稿不在计划中", self.adapter.status)

    def test_empty_workspace_is_rejected_before_any_plan_task_or_run(self):
        empty_id = self.service.create_workspace("空合成空间", "无目标。", [])
        self.assertTrue(self.editor.select_workspace(empty_id))
        before = self._counts()
        self.assertIsNone(self.adapter.generate())
        self.assertEqual(self._counts(), before)
        self.assertIn("没有登记目标", self.adapter.status)

    def test_disabled_workspace_is_rejected_without_records(self):
        self.service.set_workspace_enabled(self.workspace_id, False)
        before = self._counts()
        self.assertIsNone(self.adapter.generate())
        self.assertEqual(self._counts(), before)
        self.assertIn("已停用", self.adapter.status)

    def test_deleted_workspace_is_rejected_without_records(self):
        self.service.delete_workspace(self.workspace_id)
        before = self._counts()
        self.assertIsNone(self.adapter.generate())
        self.assertEqual(self._counts(), before)
        self.assertIn("已删除", self.adapter.status)

    def test_version_conflict_is_rejected_without_records_and_preserves_draft(self):
        self.editor.edit_description("保留的草稿")
        self.service.update_workspace(
            self.workspace_id, "外部新版", "数据库版本 2",
            [("application", self.ready_id), ("application", self.blocked_id)],
        )
        before = self._counts()
        self.assertIsNone(self.adapter.generate())
        self.assertEqual(self._counts(), before)
        self.assertEqual(self.editor.draft_description, "保留的草稿")
        self.assertIn("版本不一致", self.adapter.status)

    def test_recheck_marks_plan_stale_after_version_or_permission_change(self):
        self.assertIsNotNone(self.adapter.generate())
        self.tasks.set_application_enabled(self.ready_id, False)
        self.assertFalse(self.adapter.recheck())
        self.assertEqual(self.adapter.lifecycle, "stale")
        self.assertIn("可能过期", self.adapter.status)
        self.assertTrue(self.adapter.cancel())

    def test_cancel_error_after_commit_is_verified_from_persisted_records(self):
        self.adapter.generate()
        real_cancel = self.service.cancel

        def cancel_then_raise(run_id):
            real_cancel(run_id)
            raise RuntimeError("synthetic post-commit callback error")

        with patch.object(self.service, "cancel", side_effect=cancel_then_raise) as cancel:
            self.assertTrue(self.adapter.cancel())
        cancel.assert_called_once()
        self.assertEqual(self.adapter.lifecycle, "cancelled")
        self.assertIn("接口曾返回异常", self.adapter.status)

    def test_unverified_cancel_becomes_unknown_and_is_not_retried(self):
        self.adapter.generate()
        with patch.object(self.service, "cancel", side_effect=RuntimeError("synthetic cancel failure")) as cancel:
            self.assertFalse(self.adapter.cancel())
            self.assertFalse(self.adapter.recheck())
            self.adapter.shutdown()
        cancel.assert_called_once()
        self.assertEqual(self.adapter.lifecycle, "unknown")
        self.assertFalse(self.adapter.can_generate)
        self.assertIn("UNKNOWN / 需核查", self.adapter.status)

    def test_page_leave_cancels_an_unresolved_preview(self):
        self.adapter.generate()
        self.adapter.leave_page()
        self.assertEqual(self.adapter.lifecycle, "cancelled")
        task = self.store.list_tasks(limit=1)[0]
        run = self.store.workspace_runs(limit=1)[0]
        self.assertEqual(task["status"], "cancelled")
        self.assertEqual(run["state"], "cancelled")

    def test_page_leave_attempts_best_effort_cancel_for_unknown_not_yet_attempted(self):
        with patch.object(self.adapter, "_matches_created_records", return_value=False):
            self.adapter.generate()
        self.assertEqual(self.adapter.lifecycle, "unknown")
        self.assertFalse(self.adapter._cancel_attempted)
        self.adapter.leave_page()
        self.assertEqual(self.adapter.lifecycle, "cancelled")

    def test_partial_prepare_failure_is_inspected_and_safely_cancelled(self):
        record = self.store.record_permission_decision

        def fail_plan_audit(**kwargs):
            if kwargs.get("action") == "workspace_preview":
                raise RuntimeError("synthetic audit failure C:\\synthetic\\private.exe")
            return record(**kwargs)

        with patch.object(self.store, "record_permission_decision", side_effect=fail_plan_audit):
            self.assertIsNone(self.adapter.generate())
        self.assertEqual(self.adapter.lifecycle, "partial_cancelled")
        self.assertIn("部分写入", self.adapter.status)
        self.assertNotIn(str(self.root), self.adapter.status)
        self.assertEqual(len(self.store.list_tasks(limit=10)), 1)
        self.assertEqual(self.store.list_tasks(limit=1)[0]["status"], "cancelled")
        self.assertEqual(self.store.workspace_runs(limit=1)[0]["state"], "cancelled")
        self.assertTrue(any(
            row["action"] == "workspace_cancel"
            for row in self.store.permission_audit(100)
        ))

    def test_partial_prepare_failure_with_unverified_cleanup_locks_future_plans(self):
        record = self.store.record_permission_decision

        def fail_plan_audit(**kwargs):
            if kwargs.get("action") == "workspace_preview":
                raise RuntimeError("synthetic post-write failure")
            return record(**kwargs)

        with patch.object(self.store, "record_permission_decision", side_effect=fail_plan_audit), \
             patch.object(self.service, "cancel", side_effect=RuntimeError("cleanup unavailable")) as cancel:
            self.assertIsNone(self.adapter.generate())
            self.assertFalse(self.adapter.recheck())
        cancel.assert_called_once()
        self.assertEqual(self.adapter.lifecycle, "unknown")
        self.assertFalse(self.adapter.can_generate)
        self.assertIn("发现 1 个 task、1 个 run", self.adapter.status)

    def test_path_and_raw_v1_details_are_never_in_display_dto(self):
        private_path = str(self.root / "private" / "synthetic.exe")
        raw = WorkspacePlanItem(
            0, "application", self.ready_id, private_path, private_path,
            "blocked", "preflight_blocked", "denied at " + private_path,
        )
        safe = self.adapter._view_item(raw).to_dict()
        self.assertNotIn(private_path, repr(safe))
        self.assertNotIn("target_id", safe)
        self.assertNotIn("target_path", safe)
        self.assertNotIn("result_detail", safe)

    def test_explicit_plan_lab_factory_preserves_default_two_empty_workspaces(self):
        default_bridge = create_isolated_bridge(REPOSITORY_ROOT)
        plan_bridge = create_isolated_bridge(REPOSITORY_ROOT, include_plan_fixture=True)
        default_resource = default_bridge._isolated_resource
        plan_resource = plan_bridge._isolated_resource
        try:
            self.assertEqual(len(default_bridge.workspaces), 2)
            self.assertTrue(all(not row["items"] for row in default_bridge.workspaces))
            self.assertEqual(len(plan_bridge.workspaces), 3)
            self.assertEqual(plan_bridge.editor.saved.name, "合成启动前计划样例")
            self.assertEqual([item.state for item in plan_bridge.editor.selected_items], ["available", "disabled"])
            target_rows = plan_resource.store.application_targets()
            self.assertTrue(all(Path(row["executable_path"]).parent == Path(plan_resource.temporary_directory.name) / "synthetic-plan-targets" for row in target_rows))
        finally:
            default_bridge.close()
            plan_bridge.close()
        self.assertFalse(Path(default_resource.temporary_directory.name).exists())
        self.assertFalse(Path(plan_resource.temporary_directory.name).exists())

    def test_dev_plan_lab_cli_requires_isolated_database_flag(self):
        import main

        with patch.object(sys, "argv", ["main.py", "--dev-plan-lab"]):
            with self.assertRaises(SystemExit) as raised:
                main.main()
        self.assertEqual(raised.exception.code, 2)

    def test_default_main_import_does_not_load_v1_service_package(self):
        environment = os.environ.copy()
        environment.pop("PYTHONUTF8", None)
        environment["PYTHONPATH"] = str(APP_ROOT)
        command = [
            sys.executable,
            "-c",
            "import main,sys; loaded=[n for n in sys.modules if n=='super_brain' or n.startswith('super_brain.')]; print(len(loaded)); assert not loaded",
        ]
        result = subprocess.run(
            command, cwd=APP_ROOT, env=environment, capture_output=True,
            text=True, encoding="utf-8", timeout=15, shell=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "0")


if __name__ == "__main__":
    unittest.main()
