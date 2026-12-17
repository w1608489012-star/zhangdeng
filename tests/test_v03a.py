from __future__ import annotations

import json
import re
import sqlite3
import sys
import tempfile
import threading
import unittest
from contextlib import closing
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from super_brain.applications import ApplicationRegistry
from super_brain.launcher import LaunchOutcome, WindowsApplicationLauncher
from super_brain.models import AnomalyEvent, Sample
from super_brain.permissions import AuthorizedApplicationLaunch, PermissionDenied
from super_brain.resource_policy import (
    DeviceHealthSnapshot,
    DeviceStatusProvider,
    evaluate_resource_policy,
)
from super_brain.session import open_monitor_store
from super_brain.skills import SkillManifest, SkillRegistry
from super_brain.storage import LocalStore
from super_brain.single_instance import SingleInstanceGuard
from super_brain.tasking import TaskService


class V3FixtureStore(LocalStore):
    """Open a realistic schema-v3 fixture without applying the new v4 step."""

    def _migrate(self) -> None:
        version = self.schema_version
        self.connection.execute("BEGIN IMMEDIATE")
        try:
            if version < 3:
                if version == 0:
                    self._create_v1_schema()
                if version < 2:
                    self._create_v2_schema()
                    self._backfill_v1_events()
                self._create_v3_schema()
            self.connection.execute("PRAGMA user_version = 3")
            self.connection.commit()
        except BaseException:
            self.connection.rollback()
            raise


class V4FixtureStore(LocalStore):
    """Open the confirmed SB-003A schema-v4 layout without applying V0.3B."""

    def _migrate(self) -> None:
        version = self.schema_version
        self.connection.execute("BEGIN IMMEDIATE")
        try:
            if version < 3:
                if version == 0:
                    self._create_v1_schema()
                if version < 2:
                    self._create_v2_schema()
                    self._backfill_v1_events()
                self._create_v3_schema()
            if version < 4:
                self._create_v4_schema()
            self.connection.execute("PRAGMA user_version = 4")
            self.connection.commit()
        except BaseException:
            self.connection.rollback()
            raise


class FailingV4MigrationStore(LocalStore):
    def _create_v4_schema(self) -> None:
        super()._create_v4_schema()
        raise sqlite3.OperationalError("injected V0.3A-FIX-03 migration failure")


class FailingV5MigrationStore(LocalStore):
    def _create_v5_schema(self) -> None:
        super()._create_v5_schema()
        raise sqlite3.OperationalError("injected SB-003B migration failure")


class FailingV3MigrationStore(LocalStore):
    def _create_v3_schema(self) -> None:
        super()._create_v3_schema()
        raise sqlite3.OperationalError("injected V3A migration failure")


def _make_v2_database(database: Path) -> None:
    """Create representative V0.2 history, then remove only V0.3 tables."""
    store = LocalStore(database)
    timestamp = datetime.now(timezone.utc)
    store.record_sample(Sample(
        collected_at=timestamp,
        monotonic_seconds=10.0,
        cpu_name="Preserved test CPU",
        cpu_percent=17.0,
        cpu_frequency_ghz=1.4,
        memory_total_bytes=16 * 1024**3,
        memory_percent=38.0,
        power_state="plugged_in",
    ))
    store.record_device_fact(
        "cpu_name", "Preserved test CPU", provenance="automatic",
        evidence_source="migration fixture", recorded_at=timestamp,
    )
    case_id = store.create_health_case(
        "Preserved health case", "test_case", evidence_source="migration fixture",
    )
    store.add_health_note(case_id, "question", "Preserved question")
    store.add_diagnostic_record(
        "fixture", "Preserved diagnostic", evidence_source="migration fixture",
        health_case_id=case_id,
    )
    store.close()

    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute("DROP TRIGGER IF EXISTS delete_workspace_favorite")
        # Scenario cards and their v12 advice state were introduced long after
        # this helper's schema-v2 baseline and must not masquerade as v2 tables.
        connection.execute("DROP TABLE scenario_advice_state")
        connection.execute("DROP TABLE scenario_advice_settings")
        connection.execute("DROP TABLE scenario_card_audit")
        connection.execute("DROP TABLE scenario_card_items")
        connection.execute("DROP TABLE scenario_cards")
        for table in (
            "workflow_activities", "workflow_approvals", "workflow_events",
            "workflow_run_steps", "workflow_versions", "workflow_config_events",
            "workflow_runs", "workflows",
            "automation_activities", "automation_run_events", "automation_runs",
            "automation_schedule_state", "automation_rule_audit", "automation_rules",
            "automation_settings",
            "workspace_run_items", "workspace_runs", "workspace_items", "workspaces", "favorites",
            "file_recovery_records", "file_operation_items", "file_operation_plans",
            "file_directory_grants", "file_directories",
            "permission_audit", "task_events", "permission_grants", "tasks",
            "application_targets", "skills",
        ):
            connection.execute(f"DROP TABLE {table}")
        connection.execute("PRAGMA user_version = 2")


def _make_v4_database_with_history(database: Path, executable: Path) -> str:
    _make_v2_database(database)
    store = V4FixtureStore(database)
    try:
        store.upsert_builtin_skill(
            skill_id="app.launch", name="Authorized application launch", version="0.3.0",
            purpose="Baseline skill", permissions=["application.launch"],
            requires_network=False, essential=True, high_resource=False,
        )
        target_id = ApplicationRegistry(store).register(executable)
        task_id = "baseline-v4-task"
        store.create_task(task_id, "app.launch", origin="user", target_id=target_id,
                          target_path=str(executable.resolve()))
        store.transition_task(task_id, "awaiting_authorization", event_name="v4_preview")
        store.record_permission_decision(
            task_id=task_id, skill_id="app.launch", permission="application.launch",
            target_id=target_id, action="user_confirmation", decision="approved",
            reason="baseline history",
        )
        store.transition_task(
            task_id, "pending", event_name="v4_approved", authorization_decision="approved",
        )
        return task_id
    finally:
        store.close()


class V03AMigrationTests(unittest.TestCase):
    def test_v4_to_v5_migration_preserves_sb003a_database_history(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            database = root / "sb003a-v4.sqlite3"
            executable = root / "Baseline App.exe"
            executable.write_bytes(b"temporary baseline fixture")
            task_id = _make_v4_database_with_history(database, executable)

            migrated = LocalStore(database)
            try:
                self.assertEqual(migrated.schema_version, 12)
                self.assertEqual(migrated.sample_count(), 1)
                self.assertEqual(migrated.latest_sample()["cpu_name"], "Preserved test CPU")
                self.assertEqual(migrated.latest_device_facts()[0]["fact_value"], "Preserved test CPU")
                self.assertEqual(migrated.health_notes(1)[0]["content"], "Preserved question")
                task = migrated.get_task(task_id)
                self.assertEqual(task["status"], "pending")
                self.assertEqual(task["authorization_decision"], "approved")
                self.assertEqual(len(migrated.permission_audit(20)), 2)
                for table in (
                    "file_directories", "file_directory_grants", "file_operation_plans",
                    "file_operation_items", "file_recovery_records",
                ):
                    self.assertIsNotNone(migrated.connection.execute(
                        "SELECT 1 FROM sqlite_master WHERE type='table' AND name = ?", (table,),
                    ).fetchone())
            finally:
                migrated.close()

    def test_v4_to_v5_migration_failure_rolls_back_and_preserves_history(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            database = root / "sb003a-v4.sqlite3"
            executable = root / "Baseline App.exe"
            executable.write_bytes(b"temporary baseline fixture")
            task_id = _make_v4_database_with_history(database, executable)
            with self.assertRaisesRegex(sqlite3.OperationalError, "injected SB-003B migration failure"):
                FailingV5MigrationStore(database)
            with closing(sqlite3.connect(database)) as connection:
                self.assertEqual(connection.execute("PRAGMA user_version").fetchone()[0], 4)
                self.assertEqual(connection.execute("SELECT COUNT(*) FROM samples").fetchone()[0], 1)
                self.assertEqual(connection.execute(
                    "SELECT status FROM tasks WHERE task_id = ?", (task_id,),
                ).fetchone()[0], "pending")
                self.assertIsNone(connection.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='file_directories'"
                ).fetchone())

    def test_v2_migration_preserves_all_sample_and_health_history(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            database = Path(temporary) / "v2.sqlite3"
            _make_v2_database(database)
            store = LocalStore(database)
            try:
                self.assertEqual(store.schema_version, 12)
                self.assertEqual(store.sample_count(), 1)
                self.assertEqual(store.latest_sample()["cpu_name"], "Preserved test CPU")
                self.assertEqual(store.latest_device_facts()[0]["fact_value"], "Preserved test CPU")
                cases = store.health_cases()
                self.assertEqual(len(cases), 1)
                notes = store.health_notes(int(cases[0]["id"]))
                self.assertEqual(notes[0]["content"], "Preserved question")
                self.assertIsNone(notes[0]["resolved_at_utc"])
                self.assertEqual(store.diagnostic_records()[0]["result"], "Preserved diagnostic")
                for table in ("skills", "application_targets", "permission_grants", "tasks", "task_events", "permission_audit"):
                    self.assertIsNotNone(store.connection.execute(
                        "SELECT 1 FROM sqlite_master WHERE type='table' AND name = ?", (table,),
                    ).fetchone())
            finally:
                store.close()

    def test_v3_to_v4_migration_preserves_task_and_monitor_history(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            database = Path(temporary) / "v3.sqlite3"
            executable = Path(temporary) / "Existing App.exe"
            executable.write_bytes(b"existing v3 application")
            _make_v2_database(database)
            store = V3FixtureStore(database)
            try:
                service = TaskService(store, sample_interval_seconds=10)
                target_id = service.register_application(str(executable))
                preview = service.prepare_launch("app.launch", target_id)
                request = service.approve_launch(
                    preview.task_id, user_confirmed=True,
                    acknowledged_device_state=preview.device_status.state,
                ).request
                self.assertIsNotNone(request)
                self.assertEqual(store.schema_version, 3)
            finally:
                store.close()

            migrated = LocalStore(database)
            try:
                self.assertEqual(migrated.schema_version, 12)
                self.assertEqual(migrated.sample_count(), 1)
                task = migrated.get_task(preview.task_id)
                self.assertEqual(task["status"], "pending")
                self.assertIsNone(task["execution_attempted_at_utc"])
                self.assertEqual(len(migrated.task_events(preview.task_id)), 3)
                self.assertEqual(migrated.latest_device_facts()[0]["fact_value"], "Preserved test CPU")
            finally:
                migrated.close()

    def test_v3_to_v4_migration_failure_rolls_back_column_and_preserves_rows(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            database = Path(temporary) / "v3.sqlite3"
            _make_v2_database(database)
            v3 = V3FixtureStore(database)
            v3.close()
            with self.assertRaisesRegex(sqlite3.OperationalError, "injected V0.3A-FIX-03 migration failure"):
                FailingV4MigrationStore(database)
            with closing(sqlite3.connect(database)) as connection:
                self.assertEqual(connection.execute("PRAGMA user_version").fetchone()[0], 3)
                self.assertEqual(connection.execute("SELECT COUNT(*) FROM samples").fetchone()[0], 1)
                self.assertEqual(connection.execute("SELECT COUNT(*) FROM device_facts").fetchone()[0], 1)
                self.assertEqual(connection.execute("SELECT COUNT(*) FROM health_notes").fetchone()[0], 1)
                columns = {row[1] for row in connection.execute("PRAGMA table_info(tasks)")}
                self.assertNotIn("execution_attempted_at_utc", columns)

    def test_v3_migration_failure_rolls_back_new_schema_and_preserves_v2_rows(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            database = Path(temporary) / "v2.sqlite3"
            _make_v2_database(database)
            with self.assertRaisesRegex(sqlite3.OperationalError, "injected V3A migration failure"):
                FailingV3MigrationStore(database)
            with closing(sqlite3.connect(database)) as connection:
                self.assertEqual(connection.execute("PRAGMA user_version").fetchone()[0], 2)
                self.assertEqual(connection.execute("SELECT COUNT(*) FROM samples").fetchone()[0], 1)
                self.assertEqual(connection.execute("SELECT COUNT(*) FROM device_facts").fetchone()[0], 1)
                self.assertEqual(connection.execute("SELECT COUNT(*) FROM health_notes").fetchone()[0], 1)
                self.assertIsNone(connection.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='tasks'"
                ).fetchone())


class TaskExecutionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.database = Path(self.temporary.name) / "tasks.sqlite3"
        self.store = LocalStore(self.database)
        self.service = TaskService(self.store, sample_interval_seconds=10)
        self.executable = Path(self.temporary.name) / "Approved App.exe"
        self.executable.write_bytes(b"test executable image")
        self.target_id = self.service.applications.register(self.executable)

    def tearDown(self) -> None:
        self.store.close()
        guard = getattr(self, "_recovery_guard", None)
        if guard is not None:
            guard.release()
        self.temporary.cleanup()

    def _prepare(self):
        return self.service.prepare_launch("app.launch", self.target_id)

    def _approve(self, preview):
        return self.service.approve_launch(
            preview.task_id,
            user_confirmed=True,
            acknowledged_device_state=preview.device_status.state,
        )

    def test_builtin_registry_and_exact_command_route_have_no_dynamic_code(self) -> None:
        registered = self.service.skills.list()
        self.assertEqual(
            [item.manifest.skill_id for item in registered],
            ["app.launch", "file.search", "file.rename", "workspace.launch",
             "filesystem.open_directory", "clipboard.transform_text", "automation.rules",
             "workflow.engine", "desktop.window.switch"],
        )
        self.assertEqual(self.service.router.resolve("启动应用").manifest.skill_id, "app.launch")
        self.assertEqual(self.service.router.resolve("搜索文件").manifest.skill_id, "file.search")
        self.assertEqual(self.service.router.resolve("重命名文件").manifest.skill_id, "file.rename")
        with self.assertRaisesRegex(ValueError, "无法识别命令"):
            self.service.prepare_launch("launch anything from the shell", self.target_id)

        self.service.skills.set_enabled("app.launch", False)
        with self.assertRaisesRegex(ValueError, "技能已停用"):
            self._prepare()
        failed = self.store.list_tasks(1)[0]
        self.assertEqual(failed["status"], "failed")
        self.assertEqual(failed["authorization_decision"], "denied")
        self.assertEqual(len(self.store.application_targets()), 1)
        self.assertTrue(any(row["decision"] == "disabled" for row in self.store.permission_audit()))
        with self.assertRaisesRegex(ValueError, "拒绝注册声明联网"):
            self.store.upsert_builtin_skill(
                skill_id="test.online", name="online", version="0",
                purpose="must be rejected", permissions=["network"],
                requires_network=True, essential=True, high_resource=False,
            )
        with self.assertRaisesRegex(ValueError, "拒绝注册声明联网"):
            self.store.upsert_builtin_skill(
                skill_id="test.network.permission", name="network permission", version="0",
                purpose="permission field must also be rejected", permissions=["network.http"],
                requires_network=False, essential=True, high_resource=False,
            )

    def test_preview_requires_this_run_confirmation_and_records_process_distinction(self) -> None:
        preview = self._prepare()
        self.assertEqual(preview.application.executable_path, str(self.executable.resolve()))
        self.assertTrue(preview.resource_decision.warn_user)  # no sample yet: explicitly unknown
        approval = self._approve(preview)
        self.assertIsNotNone(approval.request)
        with self.assertRaises(TypeError):
            approval.request.authorization.application.file_identity["size"] = -1
        self.assertEqual(self.store.get_task(preview.task_id)["status"], "pending")

        class AcceptedButNotObserved:
            def launch(self, authorization: AuthorizedApplicationLaunch) -> LaunchOutcome:
                self.assert_path = authorization.application.executable_path
                if not authorization.user_confirmed:
                    raise AssertionError("launcher received unconfirmed authorization")
                return LaunchOutcome(True, False, 4242, "请求已接受，但未确认进程运行。")

        launcher = AcceptedButNotObserved()
        outcome = self.service.execute_launch_request(approval.request, launcher)
        self.assertEqual(launcher.assert_path, str(self.executable.resolve()))
        self.assertEqual(self.store.get_task(preview.task_id)["status"], "running")
        self.service.finish_launch(preview.task_id, outcome)
        task = self.store.get_task(preview.task_id)
        result = json.loads(task["result_json"])
        self.assertEqual(task["status"], "failed")
        self.assertTrue(result["launch_request"] == "submitted")
        self.assertFalse(result["process_confirmed_running"])
        self.assertIn("未确认目标进程", task["failure_reason"])
        self.assertEqual(task["authorization_decision"], "approved")
        self.assertEqual([event["status"] for event in self.store.task_events(preview.task_id)], [
            "pending", "awaiting_authorization", "pending", "running", "failed",
        ])

    def test_confirmed_running_process_is_the_only_completed_launch(self) -> None:
        preview = self._prepare()
        request = self._approve(preview).request

        class RunningLauncher:
            def launch(self, authorization: AuthorizedApplicationLaunch) -> LaunchOutcome:
                return LaunchOutcome(True, True, 4243, "initially observed running")

        outcome = self.service.execute_launch_request(request, RunningLauncher())
        self.service.finish_launch(preview.task_id, outcome)
        task = self.store.get_task(preview.task_id)
        self.assertEqual(task["status"], "completed")
        self.assertIsNone(task["failure_reason"])
        self.assertTrue(json.loads(task["result_json"])["process_confirmed_running"])

    def test_permission_revoked_after_approval_stops_before_launcher(self) -> None:
        preview = self._prepare()
        request = self._approve(preview).request
        self.service.set_application_enabled(self.target_id, False)

        class CountingLauncher:
            calls = 0

            def launch(self, authorization: AuthorizedApplicationLaunch) -> LaunchOutcome:
                self.calls += 1
                return LaunchOutcome(True, True, 5001, "must not be called")

        launcher = CountingLauncher()
        with self.assertRaisesRegex(PermissionDenied, "授权已撤销"):
            self.service.execute_launch_request(request, launcher)
        self.assertEqual(launcher.calls, 0)
        task = self.store.get_task(preview.task_id)
        self.assertEqual(task["status"], "failed")
        self.assertEqual(task["authorization_decision"], "denied")
        self.assertIsNotNone(task["execution_attempted_at_utc"])
        self.assertTrue(any(
            row["action"] == "execution_gate" and row["decision"] == "denied"
            for row in self.store.permission_audit(10)
        ))

    def test_skill_disabled_after_approval_stops_before_launcher(self) -> None:
        preview = self._prepare()
        request = self._approve(preview).request
        self.service.set_skill_enabled("app.launch", False)

        class CountingLauncher:
            calls = 0

            def launch(self, authorization: AuthorizedApplicationLaunch) -> LaunchOutcome:
                self.calls += 1
                return LaunchOutcome(True, True, 5002, "must not be called")

        launcher = CountingLauncher()
        with self.assertRaisesRegex(PermissionDenied, "技能已停用"):
            self.service.execute_launch_request(request, launcher)
        self.assertEqual(launcher.calls, 0)
        self.assertEqual(self.store.get_task(preview.task_id)["status"], "failed")

    def test_executable_replaced_after_approval_stops_before_launcher(self) -> None:
        preview = self._prepare()
        request = self._approve(preview).request
        self.executable.write_bytes(b"replacement after explicit user approval")

        class CountingLauncher:
            calls = 0

            def launch(self, authorization: AuthorizedApplicationLaunch) -> LaunchOutcome:
                self.calls += 1
                return LaunchOutcome(True, True, 5003, "must not be called")

        launcher = CountingLauncher()
        with self.assertRaisesRegex(PermissionDenied, "目标文件复核失败"):
            self.service.execute_launch_request(request, launcher)
        self.assertEqual(launcher.calls, 0)
        self.assertEqual(self.store.get_task(preview.task_id)["status"], "failed")

    def test_changed_task_state_after_approval_stops_before_launcher(self) -> None:
        preview = self._prepare()
        request = self._approve(preview).request
        self.service.fail_launch(preview.task_id, "test task changed before queued request ran")

        class CountingLauncher:
            calls = 0

            def launch(self, authorization: AuthorizedApplicationLaunch) -> LaunchOutcome:
                self.calls += 1
                return LaunchOutcome(True, True, 5004, "must not be called")

        launcher = CountingLauncher()
        with self.assertRaisesRegex(PermissionDenied, "任务状态已变化"):
            self.service.execute_launch_request(request, launcher)
        self.assertEqual(launcher.calls, 0)
        self.assertEqual(self.store.get_task(preview.task_id)["status"], "failed")

    def test_concurrent_duplicate_submission_launches_at_most_once(self) -> None:
        preview = self._prepare()
        request = self._approve(preview).request

        class BlockingLauncher:
            def __init__(self) -> None:
                self.calls = 0
                self.entered = threading.Event()
                self.release = threading.Event()
                self.lock = threading.Lock()

            def launch(self, authorization: AuthorizedApplicationLaunch) -> LaunchOutcome:
                with self.lock:
                    self.calls += 1
                self.entered.set()
                if not self.release.wait(3):
                    raise TimeoutError("test launcher was not released")
                return LaunchOutcome(True, True, 5005, "confirmed by concurrent test double")

        launcher = BlockingLauncher()
        competing_service = TaskService(self.store, sample_interval_seconds=10)
        with ThreadPoolExecutor(max_workers=2) as executor:
            first = executor.submit(self.service.execute_launch_request, request, launcher)
            self.assertTrue(launcher.entered.wait(3), "first launcher did not start")
            duplicate = executor.submit(competing_service.execute_launch_request, request, launcher)
            try:
                # A second TaskService has an independent in-process lock. The persisted
                # SQLite one-shot claim must reject it while the first launcher is blocked.
                with self.assertRaisesRegex(PermissionDenied, "一次性启动授权"):
                    duplicate.result(timeout=3)
            finally:
                launcher.release.set()
            outcome = first.result(timeout=3)
        self.assertEqual(launcher.calls, 1)
        self.assertTrue(outcome.process_confirmed_running)
        self.service.finish_launch(preview.task_id, outcome)
        self.assertEqual(self.store.get_task(preview.task_id)["status"], "completed")
        duplicate_audits = [
            row for row in self.store.permission_audit(20)
            if row["action"] == "duplicate_submission"
        ]
        self.assertEqual(len(duplicate_audits), 1)

    def test_restart_recovers_pending_confirmation_and_running_task_without_guessing(self) -> None:
        running_preview = self._prepare()
        approved_request = self._approve(running_preview).request

        class StartedLauncher:
            def launch(self, authorization: AuthorizedApplicationLaunch) -> LaunchOutcome:
                return LaunchOutcome(True, True, 4999, "simulated started before process crash")

        self.service.execute_launch_request(approved_request, StartedLauncher())
        second_executable = Path(self.temporary.name) / "Second App.exe"
        second_executable.write_bytes(b"second test executable")
        second_target = self.service.applications.register(second_executable)
        awaiting_preview = self.service.prepare_launch("app.launch", second_target)
        third_executable = Path(self.temporary.name) / "Third App.exe"
        third_executable.write_bytes(b"third test executable")
        third_target = self.service.register_application(str(third_executable))
        unclaimed_preview = self.service.prepare_launch("app.launch", third_target)
        unclaimed_request = self._approve(unclaimed_preview).request
        self.assertIsNotNone(unclaimed_request)

        self.store.close()  # simulate process exit before the tasks could be finalized
        guard = SingleInstanceGuard("Local\\SuperBrain.V03A.RecoveryTest", Path(self.temporary.name) / "lock")
        self.assertTrue(guard.acquire())
        self._recovery_guard = guard
        self.store = open_monitor_store(self.database, guard)

        running = self.store.get_task(running_preview.task_id)
        awaiting = self.store.get_task(awaiting_preview.task_id)
        unclaimed = self.store.get_task(unclaimed_preview.task_id)
        self.assertEqual(running["status"], "failed")
        self.assertEqual(running["authorization_decision"], "approved")
        self.assertIn("最终状态未知", running["failure_reason"])
        self.assertEqual(json.loads(running["result_json"])["launch_request"], "unknown")
        self.assertEqual(awaiting["status"], "cancelled")
        self.assertEqual(awaiting["authorization_decision"], "not_granted")
        self.assertIsNone(awaiting["failure_reason"])
        self.assertEqual(unclaimed["status"], "cancelled")
        self.assertEqual(unclaimed["authorization_decision"], "approved")
        self.assertEqual(json.loads(unclaimed["result_json"])["launch_request"], "not_submitted")
        self.assertEqual(len(self.store.task_events(running_preview.task_id)), 5)
        self.assertEqual(len(self.store.task_events(awaiting_preview.task_id)), 3)
        self.assertEqual(len(self.store.task_events(unclaimed_preview.task_id)), 4)
        self.assertEqual(len(self.store.application_targets()), 3)
        self.assertGreaterEqual(len(self.store.permission_audit()), 4)

        recovered_service = TaskService(self.store, sample_interval_seconds=10)

        class CountingLauncher:
            calls = 0

            def launch(self, authorization: AuthorizedApplicationLaunch) -> LaunchOutcome:
                self.calls += 1
                return LaunchOutcome(True, True, 6001, "must not be relaunched")

        launcher = CountingLauncher()
        with self.assertRaisesRegex(PermissionDenied, "一次性启动授权"):
            recovered_service.execute_launch_request(approved_request, launcher)
        with self.assertRaisesRegex(PermissionDenied, "任务状态已变化"):
            recovered_service.execute_launch_request(unclaimed_request, launcher)
        self.assertEqual(launcher.calls, 0)

    def test_declining_confirmation_cancels_without_starting(self) -> None:
        preview = self._prepare()
        result = self.service.approve_launch(
            preview.task_id, user_confirmed=False,
            acknowledged_device_state=preview.device_status.state,
        )
        self.assertIsNone(result.request)
        self.assertEqual(self.store.get_task(preview.task_id)["status"], "cancelled")
        self.assertEqual(self.store.get_task(preview.task_id)["authorization_decision"], "denied")
        self.assertEqual(self.store.permission_audit(1)[0]["decision"], "denied")

    def test_disabled_authorization_between_preview_and_execution_is_rejected(self) -> None:
        preview = self._prepare()
        self.store.set_application_enabled(self.target_id, False)
        with self.assertRaisesRegex(ValueError, "授权或目标.*变化"):
            self._approve(preview)
        task = self.store.get_task(preview.task_id)
        self.assertEqual(task["status"], "failed")
        self.assertEqual(task["authorization_decision"], "denied")
        self.assertEqual(len(self.store.application_targets()), 1)  # revoke is not delete

    def test_changed_executable_after_preview_is_rejected_and_logged(self) -> None:
        preview = self._prepare()
        self.executable.write_bytes(b"replaced executable file with different identity")
        with self.assertRaisesRegex(ValueError, "应用文件自登记后发生变化"):
            self._approve(preview)
        self.assertEqual(self.store.get_task(preview.task_id)["status"], "failed")
        self.assertEqual(self.store.permission_audit(1)[0]["decision"], "denied")

    def test_corrupt_event_evidence_does_not_interrupt_task_preview(self) -> None:
        now = datetime.now(timezone.utc).replace(microsecond=0)
        self.store.record_sample(Sample(
            collected_at=now, monotonic_seconds=1.0, cpu_name="synthetic",
            cpu_percent=20.0, cpu_frequency_ghz=0.4,
            memory_total_bytes=16 * 1024**3, memory_percent=40.0,
            power_state="plugged_in",
        ))
        event_id = self.store.begin_event(AnomalyEvent(
            now - timedelta(seconds=60), now,
            {
                "rule": "suspected_cpu_throttling",
                "average_cpu_percent": 20.0,
                "average_cpu_threshold_percent": 10.0,
                "minimum_frequency_ghz": 0.4,
                "frequency_threshold_ghz": 0.6,
            },
        ))
        with self.store.connection:
            self.store.connection.execute(
                "UPDATE anomaly_events SET start_evidence_json = ? WHERE id = ?",
                (json.dumps({"rule": "suspected_cpu_throttling", "frequency_threshold_ghz": "bad"}), event_id),
            )

        preview = self._prepare()
        self.assertEqual(preview.device_status.state, "unknown")
        self.assertTrue(preview.resource_decision.warn_user)
        self.service.approve_launch(
            preview.task_id, user_confirmed=False,
            acknowledged_device_state=preview.device_status.state,
        )

    def test_launch_failure_is_recorded_with_reason(self) -> None:
        preview = self._prepare()
        request = self._approve(preview).request

        class BrokenLauncher:
            calls = 0

            def launch(self, authorization: AuthorizedApplicationLaunch) -> LaunchOutcome:
                self.calls += 1
                raise OSError("injected CreateProcessW error 5")

        launcher = BrokenLauncher()
        with self.assertRaisesRegex(OSError, "CreateProcessW error 5"):
            self.service.execute_launch_request(request, launcher)
        self.service.fail_launch(preview.task_id, "injected CreateProcessW error 5")
        with self.assertRaisesRegex(PermissionDenied, "一次性启动授权"):
            self.service.execute_launch_request(request, launcher)
        self.assertEqual(launcher.calls, 1)
        task = self.store.get_task(preview.task_id)
        self.assertEqual(task["status"], "failed")
        self.assertIn("error 5", task["failure_reason"])
        self.assertIsNotNone(task["started_at_utc"])
        self.assertIsNotNone(task["ended_at_utc"])

    def test_duplicate_launch_is_rejected_and_running_task_cannot_be_cancelled(self) -> None:
        preview = self._prepare()
        with self.assertRaisesRegex(ValueError, "已有待执行或运行中的启动任务"):
            self._prepare()
        request = self._approve(preview).request
        self.assertIsNotNone(request)

        class RunningLauncher:
            def launch(self, authorization: AuthorizedApplicationLaunch) -> LaunchOutcome:
                return LaunchOutcome(True, True, 5000, "simulated running application")

        outcome = self.service.execute_launch_request(request, RunningLauncher())
        with self.assertRaisesRegex(ValueError, "不能取消系统中的应用进程"):
            self.service.cancel_task(preview.task_id)
        self.service.finish_launch(preview.task_id, outcome)
        self.assertEqual(self.store.get_task(preview.task_id)["status"], "completed")

    def test_permission_rechecks_skill_state_and_unknown_targets_are_not_launched(self) -> None:
        preview = self._prepare()
        self.service.skills.set_enabled("app.launch", False)
        with self.assertRaisesRegex(ValueError, "技能已停用"):
            self._approve(preview)
        self.assertEqual(self.store.get_task(preview.task_id)["status"], "failed")

        self.service.skills.set_enabled("app.launch", True)
        with self.assertRaisesRegex(ValueError, "未登记或已不存在"):
            self.service.prepare_launch("app.launch", 999999)
        task = self.store.list_tasks(1)[0]
        self.assertEqual(task["status"], "failed")

    def test_windows_launcher_refuses_non_windows_without_starting_any_process(self) -> None:
        preview = self._prepare()
        authorization = self._approve(preview).request.authorization
        with mock.patch.object(sys, "platform", "linux"):
            with self.assertRaisesRegex(OSError, "仅支持 Windows"):
                WindowsApplicationLauncher().launch(authorization)

    def test_launcher_rejects_raw_paths_and_unconfirmed_authorizations(self) -> None:
        preview = self._prepare()
        authorization = self._approve(preview).request.authorization
        launcher = WindowsApplicationLauncher()
        with self.assertRaisesRegex(PermissionDenied, "统一权限服务签发"):
            launcher.launch(str(self.executable))  # type: ignore[arg-type]
        unconfirmed = AuthorizedApplicationLaunch(
            authorization.task_id, authorization.skill_id, authorization.permission,
            authorization.application, False, object(),
        )
        with self.assertRaisesRegex(PermissionDenied, "未完成本次确认"):
            launcher.launch(unconfirmed)

    def test_runtime_contains_no_dynamic_evaluation_or_shell_command_execution(self) -> None:
        source_root = Path(__file__).resolve().parents[1] / "src" / "super_brain"
        for source in source_root.glob("*.py"):
            content = source.read_text(encoding="utf-8")
            self.assertIsNone(re.search(r"\b(?:eval|exec)\s*\(", content), source.name)
            self.assertIsNone(re.search(r"shell\s*=\s*True", content), source.name)


class ResourceCoordinationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.store = LocalStore(Path(self.temporary.name) / "resource.sqlite3")
        self.now = datetime.now(timezone.utc).replace(microsecond=0)

    def tearDown(self) -> None:
        self.store.close()
        self.temporary.cleanup()

    def _sample(self, *, at: datetime | None = None, cpu: float | None = 20.0,
                frequency: float | None = 0.4, power: str = "plugged_in") -> None:
        self.store.record_sample(Sample(
            collected_at=at or self.now,
            monotonic_seconds=60.0,
            cpu_name="synthetic",
            cpu_percent=cpu,
            cpu_frequency_ghz=frequency,
            memory_total_bytes=16 * 1024**3,
            memory_percent=40.0,
            power_state=power,
        ))

    def _active_event(self) -> int:
        return self.store.begin_event(AnomalyEvent(
            self.now - timedelta(seconds=60), self.now,
            {
                "rule": "suspected_cpu_throttling",
                "average_cpu_percent": 20.0,
                "average_cpu_threshold_percent": 10.0,
                "minimum_frequency_ghz": 0.4,
                "frequency_threshold_ghz": 0.6,
            },
        ))

    def _background_manifest(self, *, essential: bool = False, high_resource: bool = True) -> SkillManifest:
        return SkillManifest(
            "test.background", "测试后台任务", "test", "仅用于资源策略测试",
            (), requires_network=False, essential=essential, high_resource=high_resource,
        )

    def test_fresh_sample_and_existing_active_rule_confirm_severe_state(self) -> None:
        self._sample()
        self._active_event()
        snapshot = DeviceStatusProvider(self.store, 10).current(now=self.now + timedelta(seconds=1))
        self.assertEqual(snapshot.state, "severe")
        self.assertIn("共同确认", snapshot.reason)

    def test_stale_missing_and_invalid_samples_remain_unknown(self) -> None:
        provider = DeviceStatusProvider(self.store, 10)
        self._sample(at=self.now - timedelta(minutes=2))
        stale = provider.current(now=self.now)
        self.assertEqual(stale.state, "unknown")
        self.assertIn("过期", stale.reason)

        self.store.record_sample(Sample(
            collected_at=self.now, monotonic_seconds=70.0,
            cpu_percent=20.0, cpu_frequency_ghz=None,
            memory_total_bytes=16 * 1024**3, memory_percent=40.0,
            power_state="unknown",
        ))
        missing = provider.current(now=self.now + timedelta(seconds=1))
        self.assertEqual(missing.state, "unknown")
        self.assertIn("缺少有效", missing.reason)

    def test_damaged_or_wrongly_typed_event_evidence_is_unknown(self) -> None:
        self._sample()
        event_id = self._active_event()
        malformed_evidence = (
            "{not-json",
            json.dumps(["wrong top-level type"]),
            json.dumps({"rule": "suspected_cpu_throttling"}),
            json.dumps({
                "rule": "suspected_cpu_throttling",
                "average_cpu_percent": 20.0,
                "average_cpu_threshold_percent": 10.0,
                "minimum_frequency_ghz": 0.4,
                "frequency_threshold_ghz": "0.6",
            }),
            json.dumps({
                "rule": "suspected_cpu_throttling",
                "average_cpu_percent": True,
                "average_cpu_threshold_percent": 10.0,
                "minimum_frequency_ghz": 0.4,
                "frequency_threshold_ghz": 0.6,
            }),
        )
        provider = DeviceStatusProvider(self.store, 10)
        for payload in malformed_evidence:
            with self.subTest(payload=payload), self.store.connection:
                self.store.connection.execute(
                    "UPDATE anomaly_events SET start_evidence_json = ? WHERE id = ?",
                    (payload, event_id),
                )
                snapshot = provider.current(now=self.now + timedelta(seconds=1))
            self.assertEqual(snapshot.state, "unknown")
            self.assertIn("历史异常证据", snapshot.reason)

    def test_only_background_nonessential_high_resource_tasks_defer(self) -> None:
        severe = DeviceHealthSnapshot("severe", self.now, 1.0, "existing rule confirmed")
        heavy = self._background_manifest(essential=False, high_resource=True)
        decision = evaluate_resource_policy(heavy, origin="assistant_background", device_status=severe)
        self.assertTrue(decision.defer)

        essential = self._background_manifest(essential=True, high_resource=True)
        self.assertFalse(evaluate_resource_policy(
            essential, origin="assistant_background", device_status=severe,
        ).defer)
        light = self._background_manifest(essential=False, high_resource=False)
        self.assertFalse(evaluate_resource_policy(
            light, origin="assistant_background", device_status=severe,
        ).defer)

        user_decision = evaluate_resource_policy(heavy, origin="user", device_status=severe)
        self.assertFalse(user_decision.defer)
        self.assertTrue(user_decision.warn_user)

    def test_unknown_state_never_auto_defers_and_deferred_task_can_be_released(self) -> None:
        manifest = self._background_manifest()
        unknown = DeviceHealthSnapshot("unknown", None, None, "sample missing")
        decision = evaluate_resource_policy(
            manifest, origin="assistant_background", device_status=unknown,
        )
        self.assertFalse(decision.defer)
        self.assertTrue(decision.warn_user)

        service = TaskService(self.store, 10)
        self.store.upsert_builtin_skill(
            skill_id=manifest.skill_id, name=manifest.name, version=manifest.version,
            purpose=manifest.purpose, permissions=list(manifest.permissions),
            requires_network=False, essential=manifest.essential,
            high_resource=manifest.high_resource,
        )
        service.skills._manifests[manifest.skill_id] = manifest
        self._sample()
        self._active_event()
        task_id, task_decision = service.create_background_task(manifest.skill_id)
        self.assertTrue(task_decision.defer)
        self.assertEqual(self.store.get_task(task_id)["status"], "deferred")

        event_id = int(self.store.recent_events(1)[0]["id"])
        self.store.end_event(event_id, self.now + timedelta(seconds=2), {"reason": "recovered"})
        self._sample(at=self.now + timedelta(seconds=2), frequency=1.2)
        released = service.reevaluate_deferred_task(task_id)
        self.assertFalse(released.defer)
        self.assertEqual(self.store.get_task(task_id)["status"], "pending")

    def test_disabled_background_skill_cannot_be_scheduled_or_released(self) -> None:
        manifest = self._background_manifest()
        service = TaskService(self.store, 10)
        self.store.upsert_builtin_skill(
            skill_id=manifest.skill_id, name=manifest.name, version=manifest.version,
            purpose=manifest.purpose, permissions=list(manifest.permissions),
            requires_network=False, essential=manifest.essential,
            high_resource=manifest.high_resource,
        )
        service.skills._manifests[manifest.skill_id] = manifest
        self._sample()
        self._active_event()
        task_id, decision = service.create_background_task(manifest.skill_id)
        self.assertTrue(decision.defer)
        self.store.set_skill_enabled(manifest.skill_id, False)
        with self.assertRaisesRegex(ValueError, "已停用"):
            service.create_background_task(manifest.skill_id)
        released = service.reevaluate_deferred_task(task_id)
        self.assertFalse(released.defer)
        self.assertIn("已停用", released.reason)
        self.assertEqual(self.store.get_task(task_id)["status"], "failed")


if __name__ == "__main__":
    unittest.main()
