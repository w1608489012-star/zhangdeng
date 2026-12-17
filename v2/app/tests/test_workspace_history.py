"""Read-only workspace task-history adapter tests using isolated SQLite only."""

import json
from datetime import datetime, timedelta
from pathlib import Path
import sys
import tempfile
import unittest
from uuid import UUID
from unittest.mock import patch

APP_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = APP_ROOT.parents[1]
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))
if str(REPOSITORY_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT / "src"))

from super_brain.automation import WorkspaceService  # noqa: E402
from super_brain.storage import LocalStore  # noqa: E402
from super_brain.tasking import TaskService  # noqa: E402
from domain.plan_preview import PlanPreviewAdapter  # noqa: E402
from domain.workspace_core import WorkspaceEditor, WorkspaceRepository  # noqa: E402
from domain.workspace_history import WorkspaceHistoryAdapter  # noqa: E402


class WorkspaceHistoryTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="core04-history-")
        self.root = Path(self.temporary.name)
        self.store = LocalStore(self.root / "isolated.sqlite3")
        self.tasks = TaskService(self.store, sample_interval_seconds=10)
        self.service = WorkspaceService(self.tasks)
        self.ready_path = self.root / "Synthetic Ready.exe"
        self.blocked_path = self.root / "Synthetic Blocked.exe"
        self.ready_path.write_bytes(b"synthetic non-runnable fixture\n")
        self.blocked_path.write_bytes(b"synthetic blocked fixture\n")
        self.ready_id = self.tasks.register_application(str(self.ready_path))
        self.blocked_id = self.tasks.register_application(str(self.blocked_path))
        self.tasks.set_application_enabled(self.blocked_id, False)
        targets = [("application", self.ready_id), ("application", self.blocked_id)]
        self.workspace_a = self.service.create_workspace("同名合成工作空间", "A", targets)
        self.workspace_b = self.service.create_workspace("同名合成工作空间", "B", targets)
        self.repository = WorkspaceRepository(self.store, self.service)
        self.editor = WorkspaceEditor(self.repository)
        self.assertTrue(self.editor.select_workspace(self.workspace_a))
        self.plan = PlanPreviewAdapter(self.service, self.repository, self.editor)
        self.history = WorkspaceHistoryAdapter(self.store)
        self.history.set_workspace_id(self.workspace_a)

    def tearDown(self):
        try:
            self.plan.shutdown()
        finally:
            self.store.close()
            self.temporary.cleanup()

    def _create_preview(self, *, cancel=False):
        self.assertIsNotNone(self.plan.generate())
        if cancel:
            self.assertTrue(self.plan.cancel())
        run = self.store.workspace_runs(self.workspace_a, limit=1)[0]
        return str(run["run_id"]), str(run["task_id"])

    def test_empty_history_is_scoped_and_refresh_is_read_only(self):
        before = self.store.connection.total_changes
        self.history.set_workspace_id(self.workspace_a)
        self.assertEqual(self.history.runs, ())
        self.assertIn("没有任务记录", self.history.status)
        self.assertTrue(self.history.refresh())
        self.assertEqual(self.history.runs, ())
        self.assertEqual(self.store.connection.total_changes, before)

    def test_same_name_workspaces_are_filtered_by_stable_id(self):
        self.assertEqual(
            self.repository.get_workspace(self.workspace_a).name,
            self.repository.get_workspace(self.workspace_b).name,
        )
        self.assertNotEqual(self.workspace_a, self.workspace_b)
        run_id, _ = self._create_preview(cancel=True)
        self.history.refresh()
        self.assertEqual(len(self.history.runs), 1)
        self.history.set_workspace_id(self.workspace_b)
        self.assertEqual(self.history.runs, ())
        self.assertFalse(self.history.select_run(0))
        self.assertIsNone(self.history.detail)
        self.assertNotIn(run_id, repr(self.history.runs))

    def test_read_only_history_preserves_workspace_editor_draft(self):
        self._create_preview(cancel=True)
        self.editor.edit_description("尚未保存的本地草稿")
        before = self.store.connection.total_changes
        self.history.refresh()
        self.assertTrue(self.history.select_run(0))
        self.assertTrue(self.editor.dirty)
        self.assertEqual(self.editor.draft_description, "尚未保存的本地草稿")
        self.assertEqual(self.store.workspace(self.workspace_a)["description"], "A")
        self.assertEqual(self.store.connection.total_changes, before)

    def test_selection_rechecks_current_workspace_id_not_short_code(self):
        run_id, _ = self._create_preview(cancel=True)
        self.history.refresh()
        self.assertFalse(self.history.select_run(0, expected_workspace_id=self.workspace_b))
        self.assertIsNone(self.history.detail)
        self.assertIn("拒绝显示旧来源", self.history.status)
        self.assertNotIn(run_id, repr(self.history.status))
        self.assertTrue(self.history.select_run(0, expected_workspace_id=self.workspace_a))
        self.assertEqual(self.history.detail.run_id_short, run_id[:8])

    def test_unresolved_preview_is_waiting_authorization_not_authorized(self):
        self._create_preview(cancel=False)
        before = self.store.connection.total_changes
        self.assertTrue(self.history.refresh())
        self.assertEqual(self.history.runs[0].run_state, "awaiting_authorization")
        self.assertEqual(self.history.runs[0].task_state, "awaiting_authorization")
        self.assertTrue(self.history.select_run(0))
        detail = self.history.detail
        self.assertEqual(detail.consistency, "consistent_pending")
        self.assertIn("等待授权", detail.status_text)
        self.assertIn("未获授权", detail.status_text)
        self.assertFalse(detail.cancellation_verified)
        self.assertEqual([item.state for item in detail.items], ["ready", "blocked"])
        self.assertEqual(self.store.connection.total_changes, before)

    def test_cancelled_preview_is_reloaded_and_verified_from_task_run_items_and_audit(self):
        run_id, task_id = self._create_preview(cancel=True)
        before = self.store.connection.total_changes
        self.assertTrue(self.history.refresh())
        self.assertEqual(len(self.history.runs), 1)
        row = self.history.runs[0]
        self.assertEqual(row.run_state, "cancelled")
        self.assertEqual(row.task_state, "cancelled")
        self.assertNotIn(run_id, repr(row.to_dict()))
        self.assertNotIn(task_id, repr(row.to_dict()))
        self.assertTrue(self.history.select_run(0))
        detail = self.history.detail
        self.assertEqual(detail.consistency, "verified_cancelled")
        self.assertTrue(detail.cancellation_verified)
        self.assertIn("已核验取消", detail.status_text)
        self.assertIn("没有执行", detail.status_text)
        self.assertEqual([item.state for item in detail.items], ["not_attempted", "blocked"])
        self.assertEqual(
            {audit.kind for audit in detail.audits},
            {"preview_recorded", "authorization_denied"},
        )
        self.assertTrue(any(event.kind == "preview_created" for event in detail.events))
        self.assertTrue(any(event.kind == "cancelled_before_execution" for event in detail.events))
        self.assertEqual(self.store.connection.total_changes, before)

    def test_cancel_audit_permission_mismatch_is_unknown(self):
        for action, expected_decision in (
            ("workspace_preview", "awaiting_user_confirmation"),
            ("workspace_cancel", "denied"),
        ):
            with self.subTest(action=action):
                _, task_id = self._create_preview(cancel=True)
                audit = self.store.connection.execute(
                    "SELECT action, decision, skill_id, permission FROM permission_audit "
                    "WHERE task_id = ? AND action = ?",
                    (task_id, action),
                ).fetchone()
                self.assertEqual(audit["action"], action)
                self.assertEqual(audit["decision"], expected_decision)
                self.assertEqual(audit["skill_id"], "workspace.launch")
                self.assertEqual(audit["permission"], "workspace.launch")
                self.store.connection.execute(
                    "UPDATE permission_audit SET permission = ? WHERE task_id = ? AND action = ?",
                    ("unrelated.permission", task_id, action),
                )
                self.history.refresh()
                self.assertTrue(self.history.select_run(0))
                detail = self.history.detail
                self.assertFalse(detail.cancellation_verified)
                self.assertEqual(detail.consistency, "unknown")
                self.assertNotIn("已核验取消", detail.status_text)
                self.assertIn("审计", detail.status_text)
                self.assertTrue(any(audit.kind == "unknown" for audit in detail.audits))
                self.store.connection.execute(
                    "UPDATE permission_audit SET permission = ? WHERE task_id = ? AND action = ?",
                    ("workspace.launch", task_id, action),
                )
        self.history.refresh()
        self.assertTrue(self.history.select_run(0))
        self.assertEqual(self.history.detail.consistency, "verified_cancelled")
        self.assertTrue(self.history.detail.cancellation_verified)

    def test_detail_latest_identity_rejects_distinct_full_run_ids_with_same_prefix(self):
        run_b = "a11ce001-0000-4000-8000-000000000002"
        task_b = "b11ce001-0000-4000-8000-000000000002"
        run_a = "a11ce001-0000-4000-8000-000000000001"
        task_a = "b11ce001-0000-4000-8000-000000000001"

        with patch(
            "super_brain.automation.uuid.uuid4",
            side_effect=[UUID(run_b), UUID(task_b)],
        ):
            self.assertIsNotNone(self.plan.generate())
            self.assertTrue(self.plan.cancel())
        self.assertTrue(self.history.refresh())
        self.assertTrue(self.history.select_run(0))
        self.assertEqual(self.history.detail.consistency, "verified_cancelled")

        with patch(
            "super_brain.automation.uuid.uuid4",
            side_effect=[UUID(run_a), UUID(task_a)],
        ):
            self.assertIsNotNone(self.plan.generate())
            self.assertTrue(self.plan.cancel())
        latest_timestamp = datetime.fromisoformat(
            self.store.workspace_run(run_b)["created_at_utc"]
        ) + timedelta(seconds=1)
        self.store.connection.execute(
            "UPDATE workspace_runs SET created_at_utc = ? WHERE run_id = ?",
            (latest_timestamp.isoformat(), run_a),
        )
        before_reads = self.store.connection.total_changes
        self.assertTrue(self.history.refresh())

        self.assertNotEqual(run_a, run_b)
        self.assertEqual(run_a[:8], run_b[:8])
        self.assertEqual(self.history.runs[0].run_state, "cancelled")
        self.assertEqual(self.history.runs[0].run_id_short, run_a[:8])
        self.assertEqual(self.history._entries[0]["run_id"], run_a)
        self.assertEqual(self.history._detail_run_id, run_b)
        self.assertEqual(self.history.detail.consistency, "verified_cancelled")
        self.assertEqual(self.history.detail.run_id_short, run_b[:8])
        self.assertNotIn(run_a, repr(self.history.runs))
        self.assertNotIn(task_a, repr(self.history.runs))
        self.assertNotIn(run_b, repr(self.history.detail))
        self.assertNotIn(task_b, repr(self.history.detail))
        self.assertEqual(self.store.connection.total_changes, before_reads)

        self.assertFalse(self.history.detail_is_latest_for_current_workspace)
        self.assertTrue(self.history.select_run(0))
        self.assertTrue(self.history.detail_is_latest_for_current_workspace)
        self.assertFalse(self.history.select_run(-1))
        self.assertFalse(self.history.detail_is_latest_for_current_workspace)

        self.assertTrue(self.history.set_workspace_id(self.workspace_b))
        self.assertFalse(self.history.detail_is_latest_for_current_workspace)
        self.assertTrue(self.history.set_workspace_id(self.workspace_a))
        with patch.object(self.store, "workspace_run", side_effect=RuntimeError("synthetic detail read failure")):
            self.assertFalse(self.history.select_run(0))
        self.assertFalse(self.history.detail_is_latest_for_current_workspace)

    def test_repeated_read_and_refresh_never_calls_v1_mutators(self):
        self._create_preview(cancel=True)
        before = self.store.connection.total_changes
        with patch.object(self.service, "prepare_launch", side_effect=AssertionError("history must not prepare")) as prepare, \
             patch.object(self.service, "cancel", side_effect=AssertionError("history must not cancel")) as cancel, \
             patch.object(self.service, "approve_launch", side_effect=AssertionError("history must not approve")) as approve, \
             patch.object(self.service, "execute_launch_request", side_effect=AssertionError("history must not execute")) as execute, \
             patch.object(self.store, "permission_audit", side_effect=AssertionError("history must use task-scoped read")) as global_audit:
            for _ in range(3):
                self.assertTrue(self.history.refresh())
                self.assertTrue(self.history.select_run(0))
        prepare.assert_not_called()
        cancel.assert_not_called()
        approve.assert_not_called()
        execute.assert_not_called()
        global_audit.assert_not_called()
        self.assertEqual(self.store.connection.total_changes, before)

    def test_partial_prepare_failure_with_unverifiable_cancel_stays_unknown_in_history(self):
        record = self.store.record_permission_decision

        def fail_preview_audit(**kwargs):
            if kwargs.get("action") == "workspace_preview":
                raise RuntimeError("synthetic partial prepare failure")
            return record(**kwargs)

        with patch.object(self.store, "record_permission_decision", side_effect=fail_preview_audit), \
             patch.object(self.service, "cancel", side_effect=RuntimeError("synthetic cancel unresolved")):
            self.assertIsNone(self.plan.generate())
        self.assertEqual(self.plan.lifecycle, "unknown")
        self.history.refresh()
        self.assertEqual(len(self.history.runs), 1)
        self.assertEqual(self.history.runs[0].consistency, "consistent_pending")
        self.assertTrue(self.history.select_run(0))
        self.assertEqual(self.history.detail.consistency, "unknown")
        self.assertIn("预览审计缺失", self.history.detail.status_text)
        self.assertFalse(self.history.detail.cancellation_verified)
        self.assertNotIn("没有执行", self.history.detail.status_text)

    def test_history_never_exposes_paths_ids_raw_json_or_audit_reason(self):
        run_id, task_id = self._create_preview(cancel=True)
        self.store.connection.execute(
            "UPDATE workspace_run_items SET display_name = ?, target_path = ?, result_detail = ? WHERE run_id = ? AND item_index = 0",
            (str(self.root / "private" / "person.exe"), str(self.root / "private" / "person.exe"), "secret=" + str(self.root), run_id),
        )
        self.store.connection.execute(
            "UPDATE tasks SET result_json = ?, failure_reason = ? WHERE task_id = ?",
            (json.dumps({"secret_path": str(self.root)}), str(self.root), task_id),
        )
        self.store.connection.execute(
            "UPDATE task_events SET details_json = ? WHERE task_id = ?",
            (json.dumps({"private_path": str(self.root)}), task_id),
        )
        self.store.connection.execute(
            "UPDATE permission_audit SET reason = ?, details_json = ? WHERE task_id = ?",
            (str(self.root), json.dumps({"private_path": str(self.root)}), task_id),
        )
        before = self.store.connection.total_changes
        self.history.refresh()
        self.assertTrue(self.history.select_run(0))
        encoded = repr({"runs": [row.to_dict() for row in self.history.runs], "detail": self.history.detail.to_dict()})
        for forbidden in (str(self.root), run_id, task_id, "target_path", "target_id", "result_detail", "details_json", "result_json", "failure_reason", "secret_path", "secret="):
            self.assertNotIn(forbidden, encoded)
        self.assertEqual(self.store.connection.total_changes, before)

    def test_missing_task_or_run_is_unknown_not_success(self):
        self._create_preview(cancel=True)
        with patch.object(self.store, "get_task", return_value=None):
            self.history.refresh()
            self.assertEqual(self.history.runs[0].consistency, "unknown")
            self.assertIn("需核查", self.history.runs[0].status_text)
        with patch.object(self.store, "workspace_run", return_value=None):
            self.assertTrue(self.history.select_run(0))
            self.assertEqual(self.history.detail.consistency, "unknown")
            self.assertIn("需核查", self.history.status)

    def test_missing_cancel_audit_does_not_claim_verified_cancellation(self):
        _, task_id = self._create_preview(cancel=True)
        self.store.connection.execute(
            "DELETE FROM permission_audit WHERE task_id = ? AND action = 'workspace_cancel'", (task_id,),
        )
        before = self.store.connection.total_changes
        self.history.refresh()
        self.assertTrue(self.history.select_run(0))
        self.assertFalse(self.history.detail.cancellation_verified)
        self.assertEqual(self.history.detail.consistency, "unknown")
        self.assertIn("审计证据不足", self.history.detail.status_text)
        self.assertNotIn("已核验取消", self.history.detail.status_text)
        self.assertEqual(self.store.connection.total_changes, before)

    def test_task_run_conflict_and_unknown_state_remain_unknown(self):
        self._create_preview(cancel=True)
        original_get_task = self.store.get_task

        def conflicting_task(task_id):
            row = dict(original_get_task(task_id))
            row["status"] = "awaiting_authorization"
            return row

        with patch.object(self.store, "get_task", side_effect=conflicting_task):
            self.history.refresh()
            self.assertEqual(self.history.runs[0].consistency, "unknown")
            self.assertIn("需核查", self.history.runs[0].status_text)
        original_runs = self.store.workspace_runs
        with patch.object(self.store, "workspace_runs", side_effect=lambda workspace_id, limit: [dict(original_runs(workspace_id, limit)[0], state="future_state")]):
            self.history.set_workspace_id("another-refresh")
            self.history.set_workspace_id(self.workspace_a)
            self.assertEqual(self.history.runs[0].run_state, "unknown")
            self.assertEqual(self.history.runs[0].consistency, "unknown")

    def test_invalid_timestamp_or_mismatched_preview_version_is_unknown(self):
        run_id, task_id = self._create_preview(cancel=True)
        self.store.connection.execute(
            "UPDATE workspace_runs SET created_at_utc = 'not-a-time' WHERE run_id = ?", (run_id,),
        )
        self.history.refresh()
        self.assertEqual(self.history.runs[0].consistency, "unknown")
        self.assertIn("时间", self.history.runs[0].status_text)
        event = self.store.connection.execute(
            "SELECT id, details_json FROM task_events WHERE task_id = ? AND event_name = 'workspace_plan_previewed'",
            (task_id,),
        ).fetchone()
        details = json.loads(event["details_json"])
        details["workspace_version"] += 10
        self.store.connection.execute(
            "UPDATE task_events SET details_json = ? WHERE id = ?", (json.dumps(details), event["id"]),
        )
        self.store.connection.execute(
            "UPDATE workspace_runs SET created_at_utc = ? WHERE run_id = ?",
            ("2026-11-16T10:00:00+00:00", run_id),
        )
        self.history.refresh()
        self.assertEqual(self.history.runs[0].consistency, "unknown")
        self.assertTrue(self.history.select_run(0))
        self.assertIn("版本", self.history.detail.status_text)
        self.assertFalse(self.history.detail.cancellation_verified)

    def test_audit_limit_overflow_is_marked_incomplete(self):
        _, task_id = self._create_preview(cancel=True)
        for index in range(25):
            self.store.connection.execute(
                "INSERT INTO permission_audit(task_id, skill_id, permission, target_id, action, decision, reason, occurred_at_utc, details_json) VALUES (?, 'test', 'test', NULL, ?, 'denied', '', ?, '{}')",
                (task_id, f"synthetic_{index}", f"2026-11-16T00:00:{index:02d}+00:00"),
            )
        before = self.store.connection.total_changes
        self.history.refresh()
        self.assertTrue(self.history.select_run(0))
        self.assertEqual(self.history.detail.consistency, "unknown")
        self.assertIn("审计记录数量超过安全读取上限", self.history.detail.status_text)
        self.assertFalse(self.history.detail.cancellation_verified)
        self.assertEqual(self.store.connection.total_changes, before)

    def test_incompatible_state_timestamps_and_execution_evidence_are_unknown(self):
        run_id, _ = self._create_preview(cancel=False)
        self.store.connection.execute(
            "UPDATE workspace_runs SET ended_at_utc = ? WHERE run_id = ?",
            ("2026-11-16T10:00:00+00:00", run_id),
        )
        self.history.refresh()
        self.assertEqual(self.history.runs[0].consistency, "unknown")
        self.assertTrue(self.history.select_run(0))
        self.assertIn("task/run 结束时间", self.history.detail.status_text)
        self.plan.cancel()
        self.history.refresh()
        self.store.connection.execute(
            "UPDATE workspace_run_items SET state = 'completed' WHERE run_id = ? AND item_index = 0",
            (run_id,),
        )
        self.history.refresh()
        self.assertTrue(self.history.select_run(0))
        self.assertEqual(self.history.detail.consistency, "unknown")
        self.assertFalse(self.history.detail.cancellation_verified)
        self.assertNotIn("没有执行", self.history.detail.status_text)

    def test_malformed_event_details_or_item_order_are_unknown(self):
        run_id, task_id = self._create_preview(cancel=True)
        self.store.connection.execute(
            "UPDATE task_events SET details_json = '{bad json' WHERE task_id = ? AND event_name = 'workspace_plan_previewed'",
            (task_id,),
        )
        self.history.refresh()
        self.assertTrue(self.history.select_run(0))
        self.assertEqual(self.history.detail.consistency, "unknown")
        self.assertIn("记录内容", self.history.detail.status_text)
        self.store.connection.execute(
            "UPDATE workspace_run_items SET item_index = 5 WHERE run_id = ? AND item_index = 0", (run_id,),
        )
        self.history.refresh()
        self.assertTrue(self.history.select_run(0))
        self.assertEqual(self.history.detail.consistency, "unknown")


if __name__ == "__main__":
    unittest.main()

