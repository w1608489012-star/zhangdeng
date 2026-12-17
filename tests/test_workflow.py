from __future__ import annotations

import json
import multiprocessing
import os
import sqlite3
import tempfile
import threading
import time
import unittest
import ast
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from super_brain.automation import WorkspaceService
from super_brain.automation_rules import (
    AutomationRuleService,
    RuleValidationError,
)
from super_brain.config import MonitorConfig
from super_brain.file_operations import RenameRule
from super_brain.launcher import LaunchOutcome
from super_brain.models import Sample
from super_brain.storage import LocalStore
from super_brain.tasking import TaskService
from super_brain.worker_lock import WorkerFileLock
from super_brain.workflow import (
    MAX_READONLY_ATTEMPTS,
    WorkflowAuthorizationError,
    WorkflowRunner,
    WorkflowService,
    WorkflowValidationError,
)
from super_brain.workflow_examples import (
    device_health_example,
    local_health_followup_example,
    workspace_review_example,
)


def _read_definition() -> dict[str, Any]:
    return {
        "on_failure": "stop",
        "steps": [
            {"id": "device", "type": "device_status"},
            {"id": "diagnostics", "type": "diagnostic_summary"},
            {"id": "summary", "type": "execution_summary"},
        ],
    }


def _approval_definition(workspace_id: str) -> dict[str, Any]:
    return {
        "on_failure": "stop",
        "steps": [
            {"id": "check", "type": "workspace_check", "workspace_id": workspace_id},
            {"id": "approve", "type": "approval", "workspace_id": workspace_id,
             "prompt": "核对工作空间计划后是否启动？"},
            {"id": "launch", "type": "workspace_launch", "workspace_id": workspace_id},
            {"id": "summary", "type": "execution_summary"},
        ],
    }


def _run_process(database_path: str, run_id: str, barrier, result_queue) -> None:
    try:
        barrier.wait(timeout=5)
        result_queue.put(WorkflowRunner(Path(database_path)).run_to_checkpoint(run_id)["state"])
    except BaseException as exc:
        result_queue.put(f"error:{type(exc).__name__}")


def _crash_active_step(
    database_path: str, run_id: str, step_id: str, completed_step_ids: tuple[str, ...] = (),
) -> None:
    """Record a running owner and exit without releasing its OS file lock."""
    path = Path(database_path)
    store = LocalStore(path)
    lock = WorkerFileLock(path)
    if not lock.acquire():
        os._exit(31)
    connection = store.connection
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    connection.execute("BEGIN IMMEDIATE")
    connection.execute(
        """UPDATE workflow_runs SET state = 'running', owner_worker_id = ?,
               ownership_generation = 1, started_at_utc = ? WHERE run_id = ?""",
        (lock.worker_id, now, run_id),
    )
    for completed_id in completed_step_ids:
        row = connection.execute(
            "SELECT step_json FROM workflow_run_steps WHERE run_id = ? AND step_id = ?",
            (run_id, completed_id),
        ).fetchone()
        step = json.loads(str(row["step_json"]))
        connection.execute(
            """UPDATE workflow_run_steps SET state = 'completed', ended_at_utc = ?,
                   executor_identity = ?, ownership_generation = 1, attempt_count = 1,
                   result_json = ?, verification_status = 'confirmed'
               WHERE run_id = ? AND step_id = ?""",
            (now, lock.worker_id, json.dumps({"recovered_fixture": True}), run_id, completed_id),
        )
        if step["type"] == "notification":
            connection.execute(
                """INSERT INTO workflow_activities
                   (run_id, step_id, activity_type, title, content, created_at_utc)
                   VALUES (?, ?, 'notification', ?, ?, ?)""",
                (run_id, completed_id, step["title"], step["message"], now),
            )
    connection.execute(
        """UPDATE workflow_run_steps SET state = 'running', executor_identity = ?,
               ownership_generation = 1, attempt_count = 1, started_at_utc = ?
           WHERE run_id = ? AND step_id = ?""",
        (lock.worker_id, now, run_id, step_id),
    )
    connection.commit()
    # This emulates abrupt process death. Python cleanup does not run; the OS
    # releases the advisory file lock as the process exits.
    os._exit(0)


class FakeLauncher:
    def __init__(self) -> None:
        self.calls: list[str] = []

    def launch(self, authorization) -> LaunchOutcome:
        self.calls.append(str(authorization.application.executable_path))
        return LaunchOutcome(True, True, 456, "fixture process confirmed")


class V7FixtureStore(LocalStore):
    """Create the actual schema-v7 tables without applying the v8 migration."""

    def _migrate(self) -> None:
        version = self.schema_version
        self.connection.execute("BEGIN IMMEDIATE")
        try:
            if version == 0:
                self._create_v1_schema()
            if version < 2:
                self._create_v2_schema()
                self._backfill_v1_events()
            if version < 3:
                self._create_v3_schema()
            if version < 4:
                self._create_v4_schema()
            if version < 5:
                self._create_v5_schema()
            if version < 6:
                self._create_v6_schema()
            if version < 7:
                self._create_v7_schema()
            self.connection.execute("PRAGMA user_version = 7")
            self.connection.commit()
        except BaseException:
            self.connection.rollback()
            raise


class FailingV8MigrationStore(LocalStore):
    def _create_v8_schema(self) -> None:
        super()._create_v8_schema()
        raise sqlite3.OperationalError("injected v8 migration failure")


class WorkflowTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.database = self.root / "super-brain.sqlite3"
        self.store = LocalStore(self.database)
        self.tasks = TaskService(self.store, 10)
        self.service = WorkflowService(self.store, self.tasks)

    def tearDown(self) -> None:
        self.store.close()
        self.temporary.cleanup()

    def create_workflow(self, definition=None, name="测试工作流") -> str:
        workflow_id = self.service.create_workflow(name, "测试定义", definition or _read_definition())
        self.service.set_workflow_enabled(workflow_id, True, 1, user_confirmed=True)
        return workflow_id

    def start_run(self, workflow_id: str, expected_version: int = 1) -> str:
        return self.service.start_run(
            workflow_id, expected_version=expected_version, user_confirmed=True,
        )

    def create_workspace(self) -> tuple[str, int, Path]:
        executable = self.root / "WorkflowFixture.exe"
        executable.write_bytes(b"fixture executable; never launched by the operating system")
        app_id = self.tasks.register_application(str(executable))
        workspace_id = WorkspaceService(self.tasks).create_workspace(
            "工作流测试工作空间", "临时测试配置", [("application", app_id)],
        )
        return workspace_id, app_id, executable

    def test_create_edit_copy_and_soft_delete_preserve_versions(self) -> None:
        workflow_id = self.service.create_workflow("巡查", "原始说明", _read_definition())
        row = self.service.get_workflow(workflow_id)
        self.assertFalse(row["enabled"])
        copied = self.service.copy_workflow(workflow_id, "巡查副本")
        self.assertNotEqual(copied, workflow_id)
        self.assertEqual(self.service.get_workflow(copied)["definition"], _read_definition())
        updated = self.service.update_workflow(
            workflow_id, 1, "巡查 2", "新版本", {
                "on_failure": "stop",
                "steps": [
                    {"id": "device", "type": "device_status"},
                    {"id": "event", "type": "record_event", "title": "巡查", "note": "已执行"},
                ],
            },
        )
        self.assertEqual(updated, 2)
        self.assertFalse(self.service.get_workflow(workflow_id)["enabled"])
        self.assertEqual([v["version"] for v in self.service.definition_versions(workflow_id)], [1, 2])
        self.service.delete_workflow(workflow_id, 2, user_confirmed=True)
        self.assertIsNone(self.service.get_workflow(workflow_id))
        self.assertEqual(len(self.service.definition_versions(workflow_id)), 2)

    def test_definition_vocabulary_and_step_limit_fail_closed(self) -> None:
        invalid = _read_definition()
        invalid["steps"][0]["shell"] = "must never run"
        with self.assertRaises(WorkflowValidationError):
            self.service.create_workflow("拒绝外部命令", "", invalid)
        invalid = {"on_failure": "stop", "steps": [
            {"id": "a", "type": "device_status"},
            {"id": "b", "type": "device_status"},
            {"id": "c", "type": "device_status"},
            {"id": "d", "type": "device_status"},
            {"id": "e", "type": "device_status"},
            {"id": "f", "type": "device_status"},
            {"id": "g", "type": "device_status"},
            {"id": "h", "type": "device_status"},
            {"id": "i", "type": "device_status"},
        ]}
        with self.assertRaises(WorkflowValidationError):
            self.service.create_workflow("拒绝过多步骤", "", invalid)
        with self.assertRaises(WorkflowValidationError):
            self.service.create_workflow("拒绝循环策略", "", {"on_failure": "continue", "steps": _read_definition()["steps"]})

    def test_sequential_real_steps_save_local_notification_and_result(self) -> None:
        secret = "workflow-private-fixture-message"
        definition = {
            "on_failure": "stop",
            "steps": [
                {"id": "device", "type": "device_status"},
                {"id": "notice", "type": "notification", "title": "本地提醒", "message": secret},
                {"id": "summary", "type": "execution_summary"},
            ],
        }
        workflow_id = self.create_workflow(definition)
        run_id = self.start_run(workflow_id)
        result = WorkflowRunner(self.database).run_to_checkpoint(run_id)
        self.assertEqual(result["state"], "completed")
        run = self.service.run(run_id)
        self.assertEqual([step["state"] for step in run["steps"]], ["completed"] * 3)
        self.assertEqual([step["workflow_version"] for step in run["steps"]], [1, 1, 1])
        activities = self.service.workflow_activities()
        self.assertEqual([row["activity_type"] for row in activities], ["summary", "notification"])
        audit = " ".join(row["details_json"] for row in self.service.events(run_id))
        self.assertNotIn(secret, audit)

    def test_failure_stops_later_steps_and_records_failure_category(self) -> None:
        workflow_id = self.create_workflow(_read_definition())
        run_id = self.start_run(workflow_id)
        runner = WorkflowRunner(self.database)

        def fail(_tasks, _step):
            raise OSError("fixture failure with path detail that must not be copied")

        runner._execute_readonly = fail
        result = runner.run_to_checkpoint(run_id)
        self.assertEqual(result["state"], "failed")
        steps = self.service.run_steps(run_id)
        self.assertEqual([step["state"] for step in steps], ["failed", "skipped", "skipped"])
        events = self.service.events(run_id)
        self.assertNotIn("fixture failure with path detail", " ".join(row["details_json"] for row in events))

    def test_queued_run_snapshot_is_retained_but_definition_edit_invalidates_authority(self) -> None:
        workflow_id = self.create_workflow(_read_definition())
        run_id = self.start_run(workflow_id)
        self.service.update_workflow(
            workflow_id, 1, "改版", "新计划", {
                "on_failure": "stop",
                "steps": [
                    {"id": "new-a", "type": "device_status"},
                    {"id": "new-b", "type": "execution_summary"},
                ],
            },
        )
        self.assertEqual(self.service.run(run_id)["workflow_version"], 1)
        self.assertEqual(self.service.run(run_id)["definition"], _read_definition())
        self.assertEqual(self.service.run(run_id)["state"], "skipped")
        self.assertEqual(WorkflowRunner(self.database).run_to_checkpoint(run_id)["state"], "skipped")
        self.assertEqual([step["step_id"] for step in self.service.run_steps(run_id)],
                         ["device", "diagnostics", "summary"])
        self.assertEqual([step["state"] for step in self.service.run_steps(run_id)], ["cancelled"] * 3)
        self.assertEqual(self.service.get_workflow(workflow_id)["version"], 2)

    def test_queued_run_is_invalidated_immediately_when_workflow_is_disabled(self) -> None:
        workflow_id = self.create_workflow(_read_definition())
        run_id = self.start_run(workflow_id)
        self.service.set_workflow_enabled(workflow_id, False, 1, user_confirmed=True)
        self.assertEqual(self.service.run(run_id)["state"], "skipped")
        self.assertEqual([step["state"] for step in self.service.run_steps(run_id)], ["cancelled"] * 3)
        self.assertEqual(WorkflowRunner(self.database).run_to_checkpoint(run_id)["state"], "skipped")

    def test_current_readonly_step_may_finish_but_disable_blocks_later_steps_even_after_reenable(self) -> None:
        workflow_id = self.create_workflow(_read_definition())
        run_id = self.start_run(workflow_id)
        runner = WorkflowRunner(self.database)
        original = runner._execute_readonly

        def disable_then_reenable(tasks, step):
            result = original(tasks, step)
            if step["id"] == "device":
                other = LocalStore(self.database)
                try:
                    service = WorkflowService(other)
                    service.set_workflow_enabled(workflow_id, False, 1, user_confirmed=True)
                    service.set_workflow_enabled(workflow_id, True, 1, user_confirmed=True)
                finally:
                    other.close()
            return result

        runner._execute_readonly = disable_then_reenable
        self.assertEqual(runner.run_to_checkpoint(run_id)["state"], "skipped")
        self.assertEqual([step["state"] for step in self.service.run_steps(run_id)],
                         ["completed", "cancelled", "cancelled"])
        self.assertTrue(any(
            event["event_name"] == "workflow_authorization_revoked_current_step_may_finish"
            for event in self.service.events(run_id)
        ))

    def test_recovery_does_not_requeue_a_run_revoked_while_its_owner_was_abandoned(self) -> None:
        workflow_id = self.create_workflow(_read_definition())
        run_id = self.start_run(workflow_id)
        context = multiprocessing.get_context("spawn")
        process = context.Process(target=_crash_active_step, args=(str(self.database), run_id, "device"))
        process.start()
        process.join(timeout=10)
        self.assertFalse(process.is_alive())
        self.assertEqual(process.exitcode, 0)
        self.service.set_workflow_enabled(workflow_id, False, 1, user_confirmed=True)
        self.assertEqual(self.service.recover_abandoned(), [run_id])
        self.assertEqual(self.service.run(run_id)["state"], "needs_review")
        self.assertEqual(self.service.run_steps(run_id)[0]["verification_status"], "required")
        self.assertNotIn(run_id, self.service.pending_runs())
        self.assertEqual(WorkflowRunner(self.database).run_to_checkpoint(run_id)["state"], "needs_review")

    def test_approval_and_disable_concurrent_across_services_never_launches(self) -> None:
        workspace_id, _app_id, _exe = self.create_workspace()
        workflow_id = self.create_workflow(_approval_definition(workspace_id))
        run_id = self.start_run(workflow_id)
        launcher = FakeLauncher()
        WorkflowRunner(self.database, launcher=launcher).run_to_checkpoint(run_id)
        approval_id = self.service.pending_approvals()[0]["approval_id"]
        barrier = threading.Barrier(3)
        results: list[str] = []
        result_lock = threading.Lock()

        def decide() -> None:
            other = LocalStore(self.database)
            try:
                barrier.wait(timeout=5)
                WorkflowService(other).decide_approval(approval_id, approved=True)
                value = "approved"
            except WorkflowAuthorizationError:
                value = "approval_rejected_after_disable"
            except BaseException as exc:  # Make worker failures visible to the assertion below.
                value = f"error:{type(exc).__name__}"
            finally:
                other.close()
            with result_lock:
                results.append(value)

        def disable() -> None:
            other = LocalStore(self.database)
            try:
                barrier.wait(timeout=5)
                WorkflowService(other).set_workflow_enabled(
                    workflow_id, False, 1, user_confirmed=True,
                )
                value = "disabled"
            except BaseException as exc:
                value = f"error:{type(exc).__name__}"
            finally:
                other.close()
            with result_lock:
                results.append(value)

        threads = [threading.Thread(target=decide), threading.Thread(target=disable)]
        for thread in threads:
            thread.start()
        barrier.wait(timeout=5)
        for thread in threads:
            thread.join(timeout=10)
            self.assertFalse(thread.is_alive())
        self.assertEqual(len(results), 2)
        self.assertNotIn("error:OperationalError", results)
        self.assertIn("disabled", results)
        self.assertIn(results[0] if results[0] != "disabled" else results[1],
                      {"approved", "approval_rejected_after_disable"})
        self.assertEqual(self.service.get_workflow(workflow_id)["enabled"], False)
        self.assertEqual(self.service.run(run_id)["state"], "skipped")
        self.assertEqual(self.store.connection.execute(
            "SELECT status FROM workflow_approvals WHERE approval_id = ?", (approval_id,),
        ).fetchone()[0], "cancelled")
        self.assertEqual(WorkflowRunner(self.database, launcher=launcher).run_to_checkpoint(run_id)["state"],
                         "skipped")
        self.assertEqual(launcher.calls, [])

    def test_definition_edit_supersedes_waiting_approval_and_old_decision_fails(self) -> None:
        workspace_id, _app_id, _exe = self.create_workspace()
        workflow_id = self.create_workflow(_approval_definition(workspace_id))
        run_id = self.start_run(workflow_id)
        WorkflowRunner(self.database).run_to_checkpoint(run_id)
        approval = self.service.pending_approvals()[0]
        self.service.update_workflow(
            workflow_id, 1, "改版审批", "新计划", {
                "on_failure": "stop",
                "steps": [
                    {"id": "new-device", "type": "device_status"},
                    {"id": "new-summary", "type": "execution_summary"},
                ],
            },
        )
        self.assertEqual(self.service.run(run_id)["state"], "skipped")
        self.assertEqual(self.store.connection.execute(
            "SELECT status FROM workflow_approvals WHERE approval_id = ?", (approval["approval_id"],),
        ).fetchone()[0], "superseded")
        self.assertEqual(self.service.pending_approvals(), [])
        with self.assertRaisesRegex(WorkflowAuthorizationError, "重新预览并确认"):
            self.service.decide_approval(approval["approval_id"], approved=True)

    def test_approval_decision_rechecks_live_version_inside_its_transaction(self) -> None:
        workspace_id, _app_id, _exe = self.create_workspace()
        workflow_id = self.create_workflow(_approval_definition(workspace_id))
        run_id = self.start_run(workflow_id)
        WorkflowRunner(self.database).run_to_checkpoint(run_id)
        approval = self.service.pending_approvals()[0]
        # Simulate a concurrent service that changed the live version without
        # first updating this pending approval row.
        with self.store.connection:
            self.store.connection.execute(
                "UPDATE workflows SET version = 2, enabled = 1, authorized_version = 2 WHERE workflow_id = ?",
                (workflow_id,),
            )
        with self.assertRaisesRegex(WorkflowAuthorizationError, "当前完整计划"):
            self.service.decide_approval(approval["approval_id"], approved=True)
        self.assertEqual(self.service.run(run_id)["state"], "skipped")
        self.assertEqual(self.store.connection.execute(
            "SELECT status FROM workflow_approvals WHERE approval_id = ?", (approval["approval_id"],),
        ).fetchone()[0], "superseded")

    def test_workspace_launch_rechecks_workflow_after_preview_before_commit_point(self) -> None:
        workspace_id, _app_id, _exe = self.create_workspace()
        workflow_id = self.create_workflow(_approval_definition(workspace_id))
        run_id = self.start_run(workflow_id)
        launcher = FakeLauncher()
        runner = WorkflowRunner(self.database, launcher=launcher)
        runner.run_to_checkpoint(run_id)
        approval = self.service.pending_approvals()[0]
        self.service.decide_approval(approval["approval_id"], approved=True)
        original = WorkspaceService.prepare_launch

        def revoke_after_preview(workspace, target_workspace_id):
            preview = original(workspace, target_workspace_id)
            other = LocalStore(self.database)
            try:
                WorkflowService(other).set_workflow_enabled(
                    workflow_id, False, 1, user_confirmed=True,
                )
            finally:
                other.close()
            return preview

        WorkspaceService.prepare_launch = revoke_after_preview
        try:
            result = runner.run_to_checkpoint(run_id)
        finally:
            WorkspaceService.prepare_launch = original
        self.assertEqual(result["state"], "skipped")
        self.assertEqual(launcher.calls, [])
        self.assertEqual(self.store.connection.execute(
            "SELECT consumed_at_utc FROM workflow_approvals WHERE approval_id = ?",
            (approval["approval_id"],),
        ).fetchone()[0], None)

    def test_disable_after_launch_commit_point_allows_current_step_and_blocks_summary(self) -> None:
        workspace_id, _app_id, executable = self.create_workspace()
        workflow_id = self.create_workflow(_approval_definition(workspace_id))
        run_id = self.start_run(workflow_id)
        launcher = FakeLauncher()
        runner = WorkflowRunner(self.database, launcher=launcher)
        runner.run_to_checkpoint(run_id)
        approval = self.service.pending_approvals()[0]
        self.service.decide_approval(approval["approval_id"], approved=True)
        original = WorkspaceService.execute_launch_request

        def disable_after_commit(workspace, request, active_launcher):
            other = LocalStore(self.database)
            try:
                WorkflowService(other).set_workflow_enabled(
                    workflow_id, False, 1, user_confirmed=True,
                )
            finally:
                other.close()
            return original(workspace, request, active_launcher)

        WorkspaceService.execute_launch_request = disable_after_commit
        try:
            result = runner.run_to_checkpoint(run_id)
        finally:
            WorkspaceService.execute_launch_request = original
        self.assertEqual(result["state"], "skipped")
        self.assertEqual(len(launcher.calls), 1)
        self.assertTrue(Path(launcher.calls[0]).samefile(executable))
        self.assertEqual([step["state"] for step in self.service.run_steps(run_id)],
                         ["completed", "completed", "completed", "cancelled"])
        self.assertTrue(any(
            event["event_name"] == "workflow_authorization_revoked_current_step_may_finish"
            for event in self.service.events(run_id)
        ))

    def test_manual_preview_confirmation_is_bound_to_the_displayed_version(self) -> None:
        workflow_id = self.create_workflow(_read_definition())
        shown_version = int(self.service.get_workflow(workflow_id)["version"])
        self.service.update_workflow(
            workflow_id, shown_version, "新版本", "新计划", {
                "on_failure": "stop",
                "steps": [
                    {"id": "one", "type": "device_status"},
                    {"id": "two", "type": "execution_summary"},
                ],
            },
        )
        self.service.set_workflow_enabled(workflow_id, True, shown_version + 1, user_confirmed=True)
        with self.assertRaises(WorkflowAuthorizationError):
            self.service.start_run(
                workflow_id, expected_version=shown_version, user_confirmed=True,
            )
        run_id = self.service.start_run(
            workflow_id, expected_version=shown_version + 1, user_confirmed=True,
        )
        self.assertEqual(self.service.run(run_id)["workflow_version"], shown_version + 1)

    def test_two_processes_cannot_execute_the_same_step(self) -> None:
        workflow_id = self.create_workflow({
            "on_failure": "stop",
            "steps": [
                {"id": "event", "type": "record_event", "title": "一次", "note": "每次只保存一次"},
                {"id": "summary", "type": "execution_summary"},
            ],
        })
        run_id = self.start_run(workflow_id)
        context = multiprocessing.get_context("spawn")
        barrier = context.Barrier(3)
        results = context.Queue()
        processes = [
            context.Process(target=_run_process, args=(str(self.database), run_id, barrier, results))
            for _ in range(2)
        ]
        for process in processes:
            process.start()
        barrier.wait(timeout=5)
        for process in processes:
            process.join(timeout=10)
            self.assertFalse(process.is_alive())
            self.assertEqual(process.exitcode, 0)
        states = [results.get(timeout=2), results.get(timeout=2)]
        self.assertTrue(all(state in {"completed", "running", "queued"} for state in states))
        self.assertEqual(self.service.run(run_id)["state"], "completed")
        self.assertEqual(self.store.connection.execute(
            "SELECT COUNT(*) FROM workflow_activities WHERE run_id = ? AND step_id = 'event'", (run_id,),
        ).fetchone()[0], 1)
        self.assertEqual(self.store.connection.execute(
            "SELECT COUNT(*) FROM workflow_events WHERE run_id = ? AND event_name = 'step_execution_started' AND step_id = 'event'",
            (run_id,),
        ).fetchone()[0], 1)

    def test_live_owner_is_not_recovered_and_dead_readonly_owner_is_requeued(self) -> None:
        workflow_id = self.create_workflow(_read_definition())
        run_id = self.start_run(workflow_id)
        lock = WorkerFileLock(self.database)
        self.assertTrue(lock.acquire())
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with self.store.connection:
            self.store.connection.execute(
                """UPDATE workflow_runs SET state='running', owner_worker_id=?, ownership_generation=1,
                       started_at_utc=? WHERE run_id=?""", (lock.worker_id, now, run_id),
            )
            self.store.connection.execute(
                """UPDATE workflow_run_steps SET state='running', executor_identity=?, ownership_generation=1,
                       attempt_count=1, started_at_utc=? WHERE run_id=? AND step_id='device'""",
                (lock.worker_id, now, run_id),
            )
        self.assertEqual(self.service.recover_abandoned(), [])
        self.assertEqual(self.service.run(run_id)["state"], "running")
        lock.release()
        self.assertEqual(self.service.recover_abandoned(), [run_id])
        self.assertEqual(self.service.run(run_id)["state"], "queued")
        self.assertEqual(self.service.run_steps(run_id)[0]["attempt_count"], 1)
        self.assertLessEqual(MAX_READONLY_ATTEMPTS, 2)

    def test_abrupt_external_step_exit_becomes_needs_review_without_retry(self) -> None:
        workspace_id, _app_id, _exe = self.create_workspace()
        workflow_id = self.create_workflow(_approval_definition(workspace_id))
        run_id = self.start_run(workflow_id)
        context = multiprocessing.get_context("spawn")
        process = context.Process(
            target=_crash_active_step, args=(str(self.database), run_id, "launch", ("check", "approve")),
        )
        process.start()
        process.join(timeout=10)
        self.assertFalse(process.is_alive())
        self.assertEqual(process.exitcode, 0)
        self.assertEqual(self.service.recover_abandoned(), [run_id])
        self.assertEqual(self.service.run(run_id)["state"], "needs_review")
        self.assertEqual(self.service.run_steps(run_id)[2]["verification_status"], "required")
        launcher = FakeLauncher()
        self.assertEqual(WorkflowRunner(self.database, launcher=launcher).run_to_checkpoint(run_id)["state"],
                         "needs_review")
        self.assertEqual(launcher.calls, [])

    def test_recovery_does_not_repeat_a_durable_completed_step(self) -> None:
        workflow_id = self.create_workflow({
            "on_failure": "stop",
            "steps": [
                {"id": "event", "type": "notification", "title": "一次提醒", "message": "内容"},
                {"id": "device", "type": "device_status"},
                {"id": "summary", "type": "execution_summary"},
            ],
        })
        run_id = self.start_run(workflow_id)
        context = multiprocessing.get_context("spawn")
        process = context.Process(
            target=_crash_active_step, args=(str(self.database), run_id, "device", ("event",)),
        )
        process.start()
        process.join(timeout=10)
        self.assertEqual(process.exitcode, 0)
        self.assertEqual(self.service.recover_abandoned(), [run_id])
        self.assertEqual(WorkflowRunner(self.database).run_to_checkpoint(run_id)["state"], "completed")
        self.assertEqual(self.store.connection.execute(
            "SELECT COUNT(*) FROM workflow_activities WHERE run_id = ? AND step_id = 'event'", (run_id,),
        ).fetchone()[0], 1)

    def test_approval_pauses_releases_worker_and_resumes_through_workspace_service(self) -> None:
        workspace_id, _app_id, executable = self.create_workspace()
        workflow_id = self.create_workflow(_approval_definition(workspace_id))
        run_id = self.start_run(workflow_id)
        launcher = FakeLauncher()
        result = WorkflowRunner(self.database, launcher=launcher).run_to_checkpoint(run_id)
        self.assertEqual(result["state"], "awaiting_approval")
        self.assertEqual(self.service.run_steps(run_id)[1]["state"], "awaiting_approval")
        pending = self.service.pending_approvals()
        self.assertEqual(len(pending), 1)
        approval = pending[0]
        self.assertEqual(approval["run_id"], run_id)
        self.assertIn("workspace.launch", approval["required_permissions"])
        self.assertIn("application.launch", approval["required_permissions"])
        self.assertTrue(Path(approval["target"]["items"][0]["target_path"]).samefile(executable))
        claim_event = next(event for event in self.service.events(run_id) if event["event_name"] == "run_claimed")
        owner_id = str(claim_event["executor_identity"])
        self.assertFalse(WorkerFileLock.owner_is_live(self.database, owner_id))

        self.service.decide_approval(approval["approval_id"], approved=True)
        with self.assertRaises(WorkflowAuthorizationError):
            self.service.decide_approval(approval["approval_id"], approved=True)
        final = WorkflowRunner(self.database, launcher=launcher).run_to_checkpoint(run_id)
        self.assertEqual(final["state"], "completed")
        self.assertEqual(len(launcher.calls), 1)
        self.assertTrue(Path(launcher.calls[0]).samefile(executable))
        self.assertTrue(self.store.connection.execute(
            "SELECT consumed_at_utc FROM workflow_approvals WHERE approval_id = ?",
            (approval["approval_id"],),
        ).fetchone()[0])

    def test_rejecting_approval_cancels_without_launch(self) -> None:
        workspace_id, _app_id, _exe = self.create_workspace()
        workflow_id = self.create_workflow(_approval_definition(workspace_id))
        run_id = self.start_run(workflow_id)
        runner = WorkflowRunner(self.database, launcher=FakeLauncher())
        runner.run_to_checkpoint(run_id)
        approval = self.service.pending_approvals()[0]
        self.service.decide_approval(approval["approval_id"], approved=False)
        self.assertEqual(self.service.run(run_id)["state"], "cancelled")
        self.assertEqual(self.service.run_steps(run_id)[2]["state"], "cancelled")
        self.assertEqual(runner.run_to_checkpoint(run_id)["state"], "cancelled")

    def test_approval_expiration_is_not_treated_as_approval(self) -> None:
        workspace_id, _app_id, _exe = self.create_workspace()
        workflow_id = self.create_workflow(_approval_definition(workspace_id))
        run_id = self.start_run(workflow_id)
        WorkflowRunner(self.database).run_to_checkpoint(run_id)
        approval = self.service.pending_approvals()[0]
        self.assertEqual(self.service.pending_approvals(now_epoch=time.time() + 7200), [])
        self.assertEqual(self.service.run(run_id)["state"], "needs_review")
        row = self.store.connection.execute(
            "SELECT status FROM workflow_approvals WHERE approval_id = ?", (approval["approval_id"],),
        ).fetchone()
        self.assertEqual(row["status"], "expired")

    def test_cancelling_at_approval_cancels_checkpoint_and_cannot_resume(self) -> None:
        workspace_id, _app_id, _exe = self.create_workspace()
        workflow_id = self.create_workflow(_approval_definition(workspace_id))
        run_id = self.start_run(workflow_id)
        WorkflowRunner(self.database).run_to_checkpoint(run_id)
        approval = self.service.pending_approvals()[0]
        self.assertEqual(self.service.cancel(run_id), "cancelled")
        with self.assertRaises(WorkflowAuthorizationError):
            self.service.decide_approval(approval["approval_id"], approved=True)
        row = self.store.connection.execute(
            "SELECT status FROM workflow_approvals WHERE approval_id = ?", (approval["approval_id"],),
        ).fetchone()
        self.assertEqual(row["status"], "cancelled")
        self.assertEqual(self.service.run(run_id)["state"], "cancelled")

    def test_active_run_limit_and_pending_runs_survive_service_reopen(self) -> None:
        workflows = [
            self.create_workflow(_read_definition(), f"队列{index}")
            for index in range(5)
        ]
        run_ids = [self.start_run(workflow_id) for workflow_id in workflows[:4]]
        with self.assertRaises(WorkflowAuthorizationError):
            self.start_run(workflows[4])
        self.assertEqual(set(self.service.pending_runs()), set(run_ids))
        self.store.close()
        reopened = LocalStore(self.database)
        try:
            recovered_service = WorkflowService(reopened)
            self.assertEqual(set(recovered_service.pending_runs()), set(run_ids))
            self.assertEqual(recovered_service.run(run_ids[0])["workflow_version"], 1)
        finally:
            reopened.close()

    def test_permission_revoked_after_approval_requests_new_plan_and_does_not_launch(self) -> None:
        workspace_id, app_id, _exe = self.create_workspace()
        workflow_id = self.create_workflow(_approval_definition(workspace_id))
        run_id = self.start_run(workflow_id)
        launcher = FakeLauncher()
        runner = WorkflowRunner(self.database, launcher=launcher)
        runner.run_to_checkpoint(run_id)
        first = self.service.pending_approvals()[0]
        self.service.decide_approval(first["approval_id"], approved=True)
        self.tasks.set_application_enabled(app_id, False)
        result = runner.run_to_checkpoint(run_id)
        self.assertEqual(result["state"], "awaiting_approval")
        self.assertEqual(launcher.calls, [])
        approvals = self.service.pending_approvals()
        self.assertEqual(len(approvals), 1)
        self.assertNotEqual(approvals[0]["approval_id"], first["approval_id"])
        self.assertEqual(approvals[0]["target"]["items"][0]["state"], "blocked")
        self.assertEqual(self.store.connection.execute(
            "SELECT status FROM workflow_approvals WHERE approval_id = ?", (first["approval_id"],),
        ).fetchone()[0], "superseded")

    def test_cancel_stops_unstarted_steps_after_current_readonly_step(self) -> None:
        workflow_id = self.create_workflow(_read_definition())
        run_id = self.start_run(workflow_id)
        runner = WorkflowRunner(self.database)
        original = runner._execute_readonly
        visited: list[str] = []

        def execute(tasks, step):
            value = original(tasks, step)
            visited.append(str(step["id"]))
            if step["id"] == "device":
                other = LocalStore(self.database)
                try:
                    WorkflowService(other).cancel(run_id)
                finally:
                    other.close()
            return value

        runner._execute_readonly = execute
        self.assertEqual(runner.run_to_checkpoint(run_id)["state"], "cancelled")
        self.assertEqual(visited, ["device"])
        self.assertEqual([step["state"] for step in self.service.run_steps(run_id)],
                         ["completed", "cancelled", "cancelled"])

    def test_stale_owner_cannot_commit_success(self) -> None:
        workflow_id = self.create_workflow(_read_definition())
        run_id = self.start_run(workflow_id)
        runner = WorkflowRunner(self.database)
        original = runner._execute_readonly

        def replace_owner(tasks, step):
            value = original(tasks, step)
            other = LocalStore(self.database)
            try:
                with other.connection:
                    other.connection.execute(
                        "UPDATE workflow_runs SET owner_worker_id = ? WHERE run_id = ?",
                        ("0" * 32, run_id),
                    )
            finally:
                other.close()
            return value

        runner._execute_readonly = replace_owner
        runner.run_to_checkpoint(run_id)
        self.assertEqual(self.service.run_steps(run_id)[0]["state"], "running")
        self.assertNotEqual(self.service.run(run_id)["state"], "completed")
        self.assertEqual(self.service.recover_abandoned(), [run_id])
        # The abandoned step is read only, so recovery may safely queue one
        # bounded retry after fencing the stale owner.
        self.assertEqual(self.service.run(run_id)["state"], "queued")
        self.assertEqual(WorkflowRunner(self.database).run_to_checkpoint(run_id)["state"], "completed")

    def test_disabling_engine_skill_blocks_a_queued_run(self) -> None:
        workflow_id = self.create_workflow(_read_definition())
        run_id = self.start_run(workflow_id)
        self.store.set_skill_enabled("workflow.engine", False)
        self.assertEqual(WorkflowRunner(self.database).run_to_checkpoint(run_id)["state"], "skipped")
        self.assertEqual([step["state"] for step in self.service.run_steps(run_id)], ["cancelled"] * 3)

    def test_two_concrete_builtin_demo_workflows_validate(self) -> None:
        for factory in (device_health_example, local_health_followup_example):
            name, description, definition = factory()
            workflow_id = self.service.create_workflow(name, description, definition)
            self.assertEqual(len(self.service.get_workflow(workflow_id)["definition"]["steps"]),
                             len(definition["steps"]))
        workspace_id, _app_id, _exe = self.create_workspace()
        name, description, definition = workspace_review_example(workspace_id)
        workspace_workflow = self.service.create_workflow(name, description, definition)
        self.assertEqual(self.service.get_workflow(workspace_workflow)["definition"], definition)

    def test_rule_action_creates_one_snapshot_and_rule_revocation_blocks_queued_steps(self) -> None:
        workflow_id = self.create_workflow(_read_definition())
        rules = AutomationRuleService(self.store, self.tasks, MonitorConfig())
        rule_id = rules.create_rule("启动巡查", "测试规则", {
            "trigger": {"type": "manual"},
            "action": {"type": "start_workflow", "workflow_id": workflow_id, "workflow_version": 1},
            "concurrency": {"policy": "skip", "cooldown_seconds": 0},
        })
        rules.set_rule_enabled(rule_id, True, 1, user_confirmed=True)
        rule_run_id = rules.request_manual_run(rule_id)
        self.assertEqual(rules.claim_next(), rule_run_id)
        rules.execute_action(rule_run_id)
        started = rules.workflow_run_for_automation(rule_run_id)
        self.assertEqual(started["state"], "queued")
        self.assertEqual(started["workflow_version"], 1)
        self.assertEqual(started["source_rule_run_id"], rule_run_id)
        self.assertEqual(self.service.start_from_automation(rule_run_id=rule_run_id), started["run_id"])

        rules.set_rule_enabled(rule_id, False, 1, user_confirmed=True)
        self.assertEqual(WorkflowRunner(self.database).run_to_checkpoint(started["run_id"])["state"], "skipped")
        self.assertEqual(self.service.run_steps(started["run_id"])[0]["state"], "cancelled")
        stored = self.store.connection.execute(
            "SELECT action_type, action_type_v8 FROM automation_runs WHERE run_id = ?", (rule_run_id,),
        ).fetchone()
        self.assertEqual(stored["action_type"], "record_event")
        self.assertEqual(stored["action_type_v8"], "start_workflow")

    def test_automation_workflow_start_rejects_an_action_column_mismatch(self) -> None:
        workflow_id = self.create_workflow(_read_definition())
        rules = AutomationRuleService(self.store, self.tasks, MonitorConfig())
        rule_id = rules.create_rule("校验动作绑定", "测试规则", {
            "trigger": {"type": "manual"},
            "action": {"type": "start_workflow", "workflow_id": workflow_id, "workflow_version": 1},
            "concurrency": {"policy": "skip", "cooldown_seconds": 0},
        })
        rules.set_rule_enabled(rule_id, True, 1, user_confirmed=True)
        rule_run_id = rules.request_manual_run(rule_id)
        self.assertEqual(rules.claim_next(), rule_run_id)
        with self.store.connection:
            self.store.connection.execute(
                "UPDATE automation_runs SET action_type_v8 = 'notification' WHERE run_id = ?",
                (rule_run_id,),
            )
        rules.execute_action(rule_run_id)
        self.assertEqual(rules.run(rule_run_id)["state"], "failed")
        self.assertIsNone(rules.workflow_run_for_automation(rule_run_id))


class WorkflowMigrationTests(unittest.TestCase):
    def _make_v7_database(self, database: Path) -> tuple[str, str]:
        store = V7FixtureStore(database)
        store.record_sample(Sample(
            collected_at=datetime.now(timezone.utc), monotonic_seconds=1.0,
            cpu_name="v7 fixture CPU", cpu_percent=12.0, cpu_frequency_ghz=1.2,
            memory_total_bytes=16 * 1024**3, memory_percent=25.0, power_state="plugged_in",
        ))
        case_id = store.create_health_case("v7 故障档案", "fixture", evidence_source="v7 test")
        store.add_health_note(case_id, "question", "keep v7 question")
        tasks = TaskService(store, 10)
        executable = database.parent / "retained-application.exe"
        executable.write_bytes(b"v7 migration fixture; never launched")
        app_id = tasks.register_application(str(executable))
        folder = database.parent / "retained-directory"
        folder.mkdir()
        source = folder / "before.txt"
        source.write_text("file history fixture", encoding="utf-8")
        directory_id = tasks.register_file_directory(
            str(folder), allow_search=True, allow_rename=True, allow_open_directory=True,
        )
        workspaces = WorkspaceService(tasks)
        workspace_id = workspaces.create_workspace("保留的历史工作空间", "v7 workspace", [
            ("application", app_id),
        ])
        favorite_app = workspaces.add_favorite("application", app_id)
        favorite_workspace = workspaces.add_favorite("workspace", workspace_id)
        rename_preview = tasks.prepare_file_rename(
            directory_id, [str(source)], RenameRule("prefix", "legacy-"),
        )
        rule_id, run_id = "legacy-rule", "legacy-rule-run"
        timestamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
        definition = {
            "trigger": {"type": "manual"},
            "action": {"type": "notification", "title": "历史提醒", "message": "历史内容"},
            "concurrency": {"policy": "skip", "cooldown_seconds": 0},
        }
        with store.connection:
            store.connection.execute(
                """INSERT INTO automation_rules
                   (rule_id, name, description, definition_json, trigger_type, action_type,
                    concurrency_policy, cooldown_seconds, version, enabled, created_at_utc, updated_at_utc)
                   VALUES (?, ?, ?, ?, 'manual', 'notification', 'skip', 0, 1, 1, ?, ?)""",
                (rule_id, "历史规则", "v7", json.dumps(definition), timestamp, timestamp),
            )
            store.connection.execute(
                """INSERT INTO automation_runs
                   (run_id, rule_id, rule_name, rule_version, trigger_kind, dedupe_key,
                    triggered_at_utc, action_type, state, trigger_evidence_json, ended_at_utc)
                   VALUES (?, ?, ?, 1, 'manual', ?, ?, 'notification', 'completed', '{}', ?)""",
                (run_id, rule_id, "历史规则", "manual:fixture", timestamp, timestamp),
            )
            store.connection.execute(
                """INSERT INTO automation_run_events
                   (run_id, previous_state, state, event_name, occurred_at_utc, details_json)
                   VALUES (?, 'running', 'completed', 'action_completed', ?, '{}')""",
                (run_id, timestamp),
            )
        store.close()
        return case_id, run_id, {
            "app_id": app_id, "directory_id": directory_id, "workspace_id": workspace_id,
            "favorite_ids": (favorite_app, favorite_workspace),
            "rename_task_id": str(rename_preview.task_id),
        }

    def test_real_v7_upgrade_preserves_history_and_adds_workflow_tables(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            database = Path(temporary) / "v7.sqlite3"
            case_id, rule_run_id, legacy = self._make_v7_database(database)
            migrated = LocalStore(database)
            try:
                self.assertEqual(migrated.schema_version, 12)
                self.assertEqual(migrated.sample_count(), 1)
                self.assertEqual(migrated.health_notes(case_id)[0]["content"], "keep v7 question")
                self.assertIsNotNone(migrated.get_application_target(legacy["app_id"]))
                self.assertTrue(migrated.has_permission_grant(
                    "app.launch", "application.launch", legacy["app_id"],
                ))
                self.assertIsNotNone(migrated.get_file_directory(legacy["directory_id"]))
                self.assertEqual(migrated.workspace(legacy["workspace_id"])["description"], "v7 workspace")
                migrated_workspaces = WorkspaceService(TaskService(migrated, 10)).list_workspaces()
                self.assertEqual(len(migrated_workspaces), 1)
                self.assertEqual(migrated_workspaces[0]["workspace_id"], legacy["workspace_id"])
                self.assertEqual(len(migrated_workspaces[0]["items"]), 1)
                self.assertEqual(migrated_workspaces[0]["items"][0]["target_id"], legacy["app_id"])
                self.assertEqual(
                    {int(row["favorite_id"]) for row in migrated.favorites()},
                    set(legacy["favorite_ids"]),
                )
                self.assertEqual(migrated.file_operation_plan(legacy["rename_task_id"])["state"],
                                 "awaiting_authorization")
                self.assertEqual(migrated.file_operation_items(legacy["rename_task_id"])[0]["state"], "pending")
                self.assertIsNotNone(migrated.connection.execute(
                    "SELECT 1 FROM automation_runs WHERE run_id = ?", (rule_run_id,),
                ).fetchone())
                self.assertEqual(migrated.connection.execute(
                    "SELECT action_type_v8 FROM automation_runs WHERE run_id = ?", (rule_run_id,),
                ).fetchone()[0], "notification")
                for table in (
                    "workflows", "workflow_versions", "workflow_runs", "workflow_run_steps",
                    "workflow_approvals", "workflow_events", "workflow_activities",
                ):
                    self.assertIsNotNone(migrated.connection.execute(
                        "SELECT 1 FROM sqlite_master WHERE type='table' AND name = ?", (table,),
                    ).fetchone())
                self.assertEqual(migrated.connection.execute("PRAGMA foreign_key_check").fetchall(), [])
            finally:
                migrated.close()

    def test_v7_to_v8_failure_rolls_back_tables_columns_and_history(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            database = Path(temporary) / "v7-fail.sqlite3"
            _case_id, _rule_run_id, legacy = self._make_v7_database(database)
            with self.assertRaisesRegex(sqlite3.OperationalError, "injected v8 migration failure"):
                FailingV8MigrationStore(database)
            with closing(sqlite3.connect(database)) as connection:
                self.assertEqual(connection.execute("PRAGMA user_version").fetchone()[0], 7)
                self.assertEqual(connection.execute("SELECT COUNT(*) FROM samples").fetchone()[0], 1)
                self.assertEqual(connection.execute("SELECT COUNT(*) FROM automation_runs").fetchone()[0], 1)
                self.assertEqual(connection.execute("SELECT COUNT(*) FROM favorites").fetchone()[0], 2)
                self.assertEqual(connection.execute("SELECT COUNT(*) FROM file_operation_plans").fetchone()[0], 1)
                self.assertIsNone(connection.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='workflows'",
                ).fetchone())
                columns = {row[1] for row in connection.execute("PRAGMA table_info(automation_runs)")}
                self.assertNotIn("action_type_v8", columns)


class WorkflowArchitectureTests(unittest.TestCase):
    def test_gui_shutdown_and_workflow_polling_do_not_wait_on_workers(self) -> None:
        gui_path = Path(__file__).parents[1] / "src" / "super_brain" / "workflow_gui.py"
        app_path = Path(__file__).parents[1] / "src" / "super_brain" / "app.py"
        gui_source = gui_path.read_text(encoding="utf-8")
        app_source = app_path.read_text(encoding="utf-8")
        self.assertNotIn("future.result(", gui_source)
        close_start = app_source.index("    def close(self) -> None:")
        close_end = app_source.index("    @staticmethod\n    def _disable_widget_tree", close_start)
        close_body = app_source[close_start:close_end]
        self.assertNotIn("future.result(", close_body)
        self.assertNotIn(".join(", close_body)
        self.assertIn("shutdown(wait=False, cancel_futures=False)", close_body)
        self.assertIn("after(5000, self._poll)", gui_source)

    def test_workflow_engine_has_no_network_or_dynamic_code_execution_path(self) -> None:
        package = Path(__file__).parents[1] / "src" / "super_brain"
        modules = ("workflow.py", "workflow_gui.py", "workflow_examples.py")
        forbidden_import_roots = {"http", "urllib", "requests", "socket", "subprocess", "websocket"}
        for filename in modules:
            tree = ast.parse((package / filename).read_text(encoding="utf-8"))
            imports = {
                alias.name.split(".", 1)[0]
                for node in ast.walk(tree)
                if isinstance(node, (ast.Import, ast.ImportFrom))
                for alias in node.names
            }
            self.assertFalse(imports & forbidden_import_roots, (filename, imports))
            calls = [node for node in ast.walk(tree) if isinstance(node, ast.Call)]
            forbidden = [
                node for node in calls
                if isinstance(node.func, ast.Name) and node.func.id in {"eval", "exec", "compile"}
                or isinstance(node.func, ast.Attribute) and node.func.attr in {"Popen", "system"}
            ]
            self.assertEqual(forbidden, [], filename)


if __name__ == "__main__":
    unittest.main()
