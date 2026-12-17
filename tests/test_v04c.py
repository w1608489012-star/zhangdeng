from __future__ import annotations

import json
import multiprocessing
import shutil
import sqlite3
import tempfile
import threading
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

from super_brain.coordination import (
    CoordinationService,
    ResourceDeclaration,
    SchedulingWait,
    execute_diagnostic_summary_job,
)
from super_brain.file_operations import FileSearchOptions
from super_brain.models import AnomalyEvent, Sample
from super_brain.skills import SkillRegistry
from super_brain.storage import LocalStore
from super_brain.tasking import TaskService, execute_file_search_and_audit
from super_brain.workflow import WorkflowRunner, WorkflowService

ROOT = Path(__file__).resolve().parents[1]
V8_FIXTURE = ROOT / "tests" / "fixtures" / "sb004b-schema-v8.sqlite3"


def iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec="seconds")


def _claim_background_in_process(database: str, job_id: str, barrier, output_queue) -> None:
    local = LocalStore(Path(database))
    try:
        barrier.wait(timeout=10)
        result = CoordinationService(local).claim_maintenance_job(job_id, uuid.uuid4().hex)
        output_queue.put(result.admitted)
    except BaseException as exc:
        output_queue.put(f"error:{type(exc).__name__}")
    finally:
        local.close()


class FailingV9Store(LocalStore):
    def _create_v9_schema(self) -> None:
        super()._create_v9_schema()
        raise sqlite3.OperationalError("injected v9 migration failure")


class SB004CTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.database = Path(self.temporary.name) / "sb.sqlite3"
        self.store = LocalStore(self.database)
        SkillRegistry(self.store)
        self.coordinator = CoordinationService(self.store, sample_interval_seconds=10)

    def tearDown(self) -> None:
        self.store.close()
        self.temporary.cleanup()

    def _user_task(self, task_id: str) -> None:
        self.store.create_task(task_id, "file.search", origin="user", target_path="C:\\Fixture")
        self.store.transition_task(task_id, "awaiting_authorization", event_name="test_preview")
        self.store.transition_task(
            task_id, "pending", event_name="test_user_approved",
            authorization_decision="approved",
        )

    def _automation_run(self, run_id: str) -> None:
        now = iso(datetime.now(timezone.utc))
        with self.store.connection:
            self.store.connection.execute(
                """INSERT INTO automation_runs
                   (run_id,rule_id,rule_name,rule_version,trigger_kind,dedupe_key,triggered_at_utc,
                    action_type,state,trigger_evidence_json,action_type_v8)
                   VALUES (?, 'test-rule', 'test', 1, 'manual', ?, ?, 'record_event', 'queued', '{}', 'record_event')""",
                (run_id, f"test:{run_id}", now),
            )

    def _claim(self, kind: str, source_id: str, owner: str = "test-worker"):
        with self.store.connection:
            return CoordinationService.claim_job_tx(
                self.store.connection, kind, source_id, owner_id=owner,
                max_sample_age_seconds=self.coordinator.max_sample_age,
            )

    def _enqueue_high_background(self, job_id: str) -> None:
        now = datetime.now(timezone.utc)
        declaration = ResourceDeclaration(
            origin="assistant_background", priority=2, essential=False,
            cpu_load="high", memory_load="medium", disk_io_load="low",
            may_defer=True, safe_cancel=True, expiry_condition="test_not_started",
            expires_at_utc=iso(now + timedelta(hours=1)),
        )
        self.coordinator._enqueue_maintenance(
            job_id, "health.diagnostic_summary", declaration,
            iso(now),
        )

    def _severe_device_evidence(self, *, sample_time: datetime | None = None) -> int:
        now = datetime.now(timezone.utc)
        sample_time = sample_time or now - timedelta(seconds=3)
        self.store.record_sample(Sample(
            sample_time, 1.0, cpu_name="fixture", cpu_percent=25.0,
            cpu_frequency_ghz=0.4, memory_total_bytes=16 * 1024**3,
            memory_percent=35.0, power_state="plugged_in",
        ))
        return self.store.begin_event(AnomalyEvent(
            now - timedelta(seconds=63), sample_time,
            {"rule": "suspected_cpu_throttling", "average_cpu_percent": 20.0,
             "average_cpu_threshold_percent": 10.0, "minimum_frequency_ghz": 0.4,
             "frequency_threshold_ghz": 0.6},
        ))

    def test_priority_order_is_p0_then_p1_then_p2_with_stable_fifo(self) -> None:
        self._user_task("p0-first")
        self._user_task("p0-second")
        self._automation_run("p1-rule-run")
        p2_id = self.coordinator.create_background_diagnostic_summary_job()

        self.assertEqual(self._claim("automation", "p1-rule-run").reason_code, "higher_priority_waiting")
        self.assertEqual(self._claim("maintenance", p2_id).reason_code, "higher_priority_waiting")
        self.assertEqual(self._claim("task", "p0-second").reason_code, "higher_priority_waiting")
        self.assertTrue(self._claim("task", "p0-first").admitted)
        self.assertTrue(self._claim("task", "p0-second").admitted)
        self.assertTrue(self._claim("automation", "p1-rule-run").admitted)
        self.assertTrue(self._claim("maintenance", p2_id).admitted)

    def test_user_requested_summary_is_p0_and_cannot_be_deferred_as_background(self) -> None:
        self._automation_run("summary-p1")
        job_id = self.coordinator.create_diagnostic_summary_job()
        row = self.store.connection.execute(
            "SELECT origin,priority,essential,may_defer FROM coordination_jobs WHERE source_id=?",
            (job_id,),
        ).fetchone()
        self.assertEqual((row["origin"], row["priority"], row["essential"], row["may_defer"]),
                         ("user", 0, 1, 0))
        self.assertEqual(self._claim("automation", "summary-p1").reason_code, "higher_priority_waiting")
        self.assertTrue(self._claim("maintenance", job_id).admitted)

    def test_real_manual_workflow_obeys_user_queue_and_then_executes(self) -> None:
        self._user_task("older-user-task")
        workflows = WorkflowService(self.store, TaskService(self.store, 10))
        workflow_id = workflows.create_workflow("只读检查", "协调器测试", {
            "on_failure": "stop",
            "steps": [
                {"id": "device", "type": "device_status"},
                {"id": "summary", "type": "diagnostic_summary"},
                {"id": "result", "type": "execution_summary"},
            ],
        })
        workflows.set_workflow_enabled(workflow_id, True, 1, user_confirmed=True)
        run_id = workflows.start_run(workflow_id, expected_version=1, user_confirmed=True)
        runner = WorkflowRunner(self.database)
        waiting = runner.run_to_checkpoint(run_id)
        self.assertEqual(waiting["state"], "queued")
        self.assertEqual(self.store.connection.execute(
            "SELECT state FROM coordination_jobs WHERE source_kind='workflow' AND source_id=?",
            (run_id,),
        ).fetchone()[0], "queued")

        self.assertTrue(self.coordinator.cancel_job("older-user-task"))
        completed = runner.run_to_checkpoint(run_id)
        self.assertEqual(completed["state"], "completed")
        self.assertEqual(self.store.connection.execute(
            "SELECT state FROM coordination_jobs WHERE source_kind='workflow' AND source_id=?",
            (run_id,),
        ).fetchone()[0], "completed")

    def test_queue_limit_and_active_capacity_are_enforced_atomically(self) -> None:
        self._user_task("first")
        self._user_task("second")
        with self.store.connection:
            self.store.connection.execute(
                "UPDATE coordination_settings SET max_active = 1 WHERE singleton_id = 1"
            )
        self.assertTrue(self._claim("task", "first").admitted)
        blocked = self._claim("task", "second")
        self.assertFalse(blocked.admitted)
        self.assertEqual(blocked.reason_code, "active_limit_reached")
        row = self.store.connection.execute(
            "SELECT state FROM coordination_jobs WHERE source_id='second'"
        ).fetchone()
        self.assertEqual(row[0], "queued")

    def test_pending_queue_capacity_counts_deferred_and_authorization_waits(self) -> None:
        with self.store.connection:
            self.store.connection.execute(
                "UPDATE coordination_settings SET queue_capacity=16 WHERE singleton_id=1"
            )
        for index in range(16):
            self.coordinator.create_background_diagnostic_summary_job()
        with self.assertRaisesRegex(ValueError, "队列已达到容量上限"):
            self.coordinator.create_background_diagnostic_summary_job()

    def test_inconsistent_resource_metadata_cannot_claim_or_self_promote(self) -> None:
        self._user_task("metadata-tamper")
        with self.store.connection:
            self.store.connection.execute(
                "UPDATE coordination_jobs SET priority=1 WHERE source_kind='task' AND source_id='metadata-tamper'"
            )
        admission = self._claim("task", "metadata-tamper")
        self.assertFalse(admission.admitted)
        self.assertEqual(admission.reason_code, "resource_declaration_invalid")
        row = self.store.connection.execute(
            "SELECT state,latest_decision FROM coordination_jobs WHERE source_id='metadata-tamper'"
        ).fetchone()
        self.assertEqual((row["state"], row["latest_decision"]), ("needs_review", "needs_review"))
        audit = self.store.connection.execute(
            "SELECT reason_code FROM coordination_decisions WHERE queue_id=(SELECT queue_id FROM coordination_jobs WHERE source_id='metadata-tamper') ORDER BY decision_id DESC LIMIT 1"
        ).fetchone()
        self.assertEqual(audit[0], "resource_declaration_invalid")

    def test_cross_process_claim_cleans_expired_user_head_atomically(self) -> None:
        self._user_task("expired-user-head")
        later = self.coordinator.create_background_diagnostic_summary_job()
        expired_at = iso(datetime.now(timezone.utc) - timedelta(minutes=2))
        with self.store.connection:
            self.store.connection.execute(
                "UPDATE coordination_jobs SET expires_at_utc=? WHERE source_kind='task' AND source_id='expired-user-head'",
                (expired_at,),
            )

        context = multiprocessing.get_context("spawn")
        barrier = context.Barrier(1)
        output_queue = context.Queue()
        process = context.Process(
            target=_claim_background_in_process,
            args=(str(self.database), later, barrier, output_queue),
        )
        try:
            process.start()
            self.assertTrue(output_queue.get(timeout=15))
            process.join(timeout=15)
            self.assertEqual(process.exitcode, 0)
        finally:
            if process.is_alive():
                process.terminate()
                process.join(timeout=5)
            output_queue.close()
            output_queue.join_thread()
        expired = self.store.connection.execute(
            "SELECT state FROM coordination_jobs WHERE source_id='expired-user-head'"
        ).fetchone()
        task = self.store.get_task("expired-user-head")
        decision = self.store.connection.execute(
            "SELECT reason_code FROM coordination_decisions WHERE queue_id=(SELECT queue_id FROM coordination_jobs WHERE source_id='expired-user-head') ORDER BY decision_id DESC LIMIT 1"
        ).fetchone()
        self.assertEqual(expired[0], "expired")
        self.assertEqual(task["status"], "failed")
        self.assertEqual(task["failure_reason"], "queue_wait_expired")
        self.assertEqual(decision[0], "wait_condition_expired")

    def test_cross_process_claim_quarantines_invalid_queue_head_once(self) -> None:
        self._user_task("invalid-user-head")
        later = self.coordinator.create_background_diagnostic_summary_job()
        with self.store.connection:
            self.store.connection.execute(
                "UPDATE coordination_jobs SET priority=1 WHERE source_kind='task' AND source_id='invalid-user-head'"
            )

        context = multiprocessing.get_context("spawn")
        barrier = context.Barrier(2)
        output_queue = context.Queue()
        processes = [context.Process(
            target=_claim_background_in_process,
            args=(str(self.database), later, barrier, output_queue),
        ) for _ in range(2)]
        try:
            for process in processes:
                process.start()
            outcomes = [output_queue.get(timeout=15) for _ in processes]
            for process in processes:
                process.join(timeout=15)
            self.assertTrue(all(process.exitcode == 0 for process in processes), outcomes)
            self.assertEqual(outcomes.count(True), 1)
        finally:
            for process in processes:
                if process.is_alive():
                    process.terminate()
                    process.join(timeout=5)
            output_queue.close()
            output_queue.join_thread()
        quarantined = self.store.connection.execute(
            "SELECT state,latest_decision,wait_reason FROM coordination_jobs WHERE source_id='invalid-user-head'"
        ).fetchone()
        decisions = int(self.store.connection.execute(
            "SELECT COUNT(*) FROM coordination_decisions WHERE queue_id=(SELECT queue_id FROM coordination_jobs WHERE source_id='invalid-user-head') AND reason_code='resource_declaration_invalid'"
        ).fetchone()[0])
        self.assertEqual(quarantined["state"], "needs_review")
        self.assertEqual(quarantined["latest_decision"], "needs_review")
        self.assertIn("已隔离", quarantined["wait_reason"])
        self.assertEqual(decisions, 1)

    def test_concurrent_p0_admission_uses_bounded_reserve_without_raw_sql_error(self) -> None:
        with self.store.connection:
            self.store.connection.execute(
                "UPDATE coordination_settings SET queue_capacity=16 WHERE singleton_id=1"
            )
        for _ in range(16):
            self.coordinator.create_background_diagnostic_summary_job()
        for task_id in ("p0-existing-a", "p0-existing-b", "p0-existing-c"):
            self.store.create_task(task_id, "file.search", origin="user", target_path="C:\\Fixture")

        barrier = threading.Barrier(2)

        def add_user_task(task_id: str) -> tuple[str, bool, str]:
            local = LocalStore(self.database)
            try:
                barrier.wait(timeout=5)
                try:
                    local.create_task(task_id, "file.search", origin="user", target_path="C:\\Fixture")
                    return task_id, True, "accepted"
                except ValueError as exc:
                    return task_id, False, str(exc)
            finally:
                local.close()

        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(add_user_task, ("p0-race-a", "p0-race-b")))
        self.assertEqual(sum(accepted for _, accepted, _ in outcomes), 1, outcomes)
        denied = next(result for result in outcomes if not result[1])
        self.assertIn("队列已满", denied[2])
        total = int(self.store.connection.execute(
            "SELECT COUNT(*) FROM coordination_jobs WHERE state IN ('queued','deferred','waiting_authorization','waiting_approval')"
        ).fetchone()[0])
        self.assertEqual(total, 20)  # configured 16 plus the fixed four-entry P0 reserve
        for task_id, accepted, _ in outcomes:
            task = self.store.get_task(task_id)
            self.assertEqual(task is not None, accepted)

    def test_disabled_coordinator_preserves_user_tasks_but_holds_assistant_work(self) -> None:
        self._user_task("disabled-user")
        self._automation_run("disabled-automation")
        self.coordinator.set_enabled(False)
        self.assertTrue(self._claim("task", "disabled-user").admitted)
        admission = self._claim("automation", "disabled-automation")
        self.assertFalse(admission.admitted)
        self.assertEqual(admission.reason_code, "coordinator_disabled")

    def test_disabling_assistant_scheduling_does_not_bypass_active_limit_for_p0(self) -> None:
        with self.store.connection:
            self.store.connection.execute(
                "UPDATE coordination_settings SET max_active=1 WHERE singleton_id=1"
            )
        p2_id = self.coordinator.create_background_diagnostic_summary_job()
        self.assertTrue(self.coordinator.claim_maintenance_job(p2_id, "active-p2").admitted)
        self._user_task("p0-after-disable")
        self.coordinator.set_enabled(False)
        admission = self._claim("task", "p0-after-disable")
        self.assertFalse(admission.admitted)
        self.assertEqual(admission.reason_code, "active_limit_reached")

    def test_expired_unstarted_task_is_failed_and_audited(self) -> None:
        self._user_task("expires")
        old = iso(datetime.now(timezone.utc) - timedelta(seconds=1))
        with self.store.connection:
            self.store.connection.execute(
                "UPDATE coordination_jobs SET expires_at_utc = ? WHERE source_kind='task' AND source_id='expires'",
                (old,),
            )
        admission = self._claim("task", "expires")
        self.assertFalse(admission.admitted)
        self.assertEqual(admission.reason_code, "wait_condition_expired")
        self.assertEqual(self.store.get_task("expires")["status"], "failed")
        self.assertEqual(self.store.get_task("expires")["failure_reason"], "queue_wait_expired")
        self.assertEqual(self.store.connection.execute(
            "SELECT state FROM coordination_jobs WHERE source_id='expires'"
        ).fetchone()[0], "expired")
        self.assertEqual(self.store.connection.execute(
            "SELECT event_name FROM task_events WHERE task_id='expires' ORDER BY id DESC LIMIT 1"
        ).fetchone()[0], "coordination_wait_expired")

    def test_recheck_expires_queued_work_even_when_coordinator_is_disabled(self) -> None:
        self._automation_run("expires-while-disabled")
        old = iso(datetime.now(timezone.utc) - timedelta(seconds=1))
        with self.store.connection:
            self.store.connection.execute(
                "UPDATE coordination_jobs SET expires_at_utc=? WHERE source_kind='automation' AND source_id=?",
                (old, "expires-while-disabled"),
            )
        self.coordinator.set_enabled(False)
        result = self.coordinator.recheck_waiting()
        self.assertEqual(result["expired"], 1)
        self.assertEqual(self.store.connection.execute(
            "SELECT state FROM coordination_jobs WHERE source_id='expires-while-disabled'"
        ).fetchone()[0], "expired")
        run = self.store.connection.execute(
            "SELECT state,failure_reason FROM automation_runs WHERE run_id='expires-while-disabled'"
        ).fetchone()
        self.assertEqual((run["state"], run["failure_reason"]), ("failed", "queue_wait_expired"))
        self.assertFalse(self.store.connection.execute(
            "SELECT 1 FROM automation_runs WHERE run_id='expires-while-disabled' AND state='queued'"
        ).fetchone())

    def test_cross_service_claim_race_has_exactly_one_winner(self) -> None:
        self._user_task("race")
        barrier = threading.Barrier(2)

        def contender() -> bool:
            local = LocalStore(self.database)
            try:
                barrier.wait(timeout=5)
                local.connection.execute("BEGIN IMMEDIATE")
                result = CoordinationService.claim_job_tx(
                    local.connection, "task", "race", owner_id=uuid.uuid4().hex,
                )
                local.connection.commit()
                return result.admitted
            finally:
                local.close()

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: contender(), range(2)))
        self.assertEqual(sum(results), 1)

    def test_cross_service_maintenance_claim_uses_atomic_admission(self) -> None:
        job_id = self.coordinator.create_background_diagnostic_summary_job()
        barrier = threading.Barrier(2)

        def contender(owner: str) -> bool:
            local = LocalStore(self.database)
            try:
                service = CoordinationService(local)
                barrier.wait(timeout=5)
                return service.claim_maintenance_job(job_id, owner).admitted
            finally:
                local.close()

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(contender, ("maintenance-a", "maintenance-b")))
        self.assertEqual(results.count(True), 1)
        row = self.store.connection.execute(
            "SELECT state,owner_id,ownership_generation FROM coordination_jobs WHERE source_id=?",
            (job_id,),
        ).fetchone()
        self.assertEqual(row["state"], "claimed")
        self.assertIn(row["owner_id"], {"maintenance-a", "maintenance-b"})
        self.assertEqual(row["ownership_generation"], 1)

    def test_two_processes_cannot_claim_same_coordinator_job(self) -> None:
        job_id = self.coordinator.create_background_diagnostic_summary_job()
        context = multiprocessing.get_context("spawn")
        barrier = context.Barrier(2)
        output_queue = context.Queue()
        processes = [context.Process(
            target=_claim_background_in_process,
            args=(str(self.database), job_id, barrier, output_queue),
        ) for _ in range(2)]
        try:
            for process in processes:
                process.start()
            results = [output_queue.get(timeout=15) for _ in processes]
            for process in processes:
                process.join(timeout=15)
            self.assertTrue(all(process.exitcode == 0 for process in processes))
            self.assertFalse(any(isinstance(item, str) for item in results), results)
            self.assertEqual(results.count(True), 1)
            self.assertEqual(results.count(False), 1)
        finally:
            for process in processes:
                if process.is_alive():
                    process.terminate()
                process.join(timeout=2)
            output_queue.close()

    def test_scheduling_wait_does_not_fail_or_consume_user_file_request(self) -> None:
        root = Path(self.temporary.name) / "search-root"
        root.mkdir()
        (root / "fixture.txt").write_text("metadata fixture", encoding="utf-8")
        tasks = TaskService(self.store, sample_interval_seconds=10)
        directory_id = tasks.register_file_directory(str(root), allow_search=True, allow_rename=False)
        self._user_task("older-p0")
        request = tasks.prepare_file_search(directory_id, FileSearchOptions(keyword="fixture"))
        task_id = request.authorization.task_id
        with self.assertRaises(SchedulingWait) as raised:
            execute_file_search_and_audit(self.database, 10, request)
        task = self.store.get_task(task_id)
        self.assertEqual(task["status"], "pending")
        self.assertIsNone(task["execution_attempted_at_utc"])
        self.assertEqual(self.store.connection.execute(
            "SELECT state FROM coordination_jobs WHERE source_id=?", (task_id,),
        ).fetchone()[0], "queued")

        self.assertTrue(self.coordinator.cancel_job("older-p0"))
        result = execute_file_search_and_audit(self.database, 10, request)
        self.assertEqual([hit.name for hit in result.hits], ["fixture.txt"])
        self.assertEqual(self.store.get_task(task_id)["status"], "completed")

    def test_severe_evidence_defers_only_nonessential_high_resource_background(self) -> None:
        self._severe_device_evidence()
        job_id = "controlled-scheduler-simulation"
        self._enqueue_high_background(job_id)
        admission = self.coordinator.claim_maintenance_job(job_id, "simulated-worker")
        self.assertFalse(admission.admitted)
        self.assertEqual(admission.reason_code, "confirmed_severe_device_state")
        row = self.store.connection.execute(
            "SELECT state,wait_reason FROM coordination_jobs WHERE source_id=?", (job_id,),
        ).fetchone()
        self.assertEqual(row["state"], "deferred")
        self.assertIn("严重异常", row["wait_reason"])
        user_job = self.coordinator.create_diagnostic_summary_job()
        user_admission = self.coordinator.claim_maintenance_job(user_job, "user-worker")
        self.assertTrue(user_admission.admitted)
        self.assertEqual(user_admission.device_state, "severe")
        # The simulated high-resource job is never executed and performs no load.

    def test_deferred_background_work_rechecks_after_two_fresh_normal_samples(self) -> None:
        event_id = self._severe_device_evidence()
        job_id = "controlled-recovery-simulation"
        self._enqueue_high_background(job_id)
        self.assertFalse(self.coordinator.claim_maintenance_job(job_id, "worker").admitted)
        now = datetime.now(timezone.utc)
        self.store.end_event(event_id, now - timedelta(seconds=2), {"reason": "fixture_recovery"})
        for age in (2, 1):
            stamp = now - timedelta(seconds=age)
            self.store.record_sample(Sample(
                stamp, float(age), cpu_name="fixture", cpu_percent=20.0,
                cpu_frequency_ghz=2.6, memory_total_bytes=16 * 1024**3,
                memory_percent=35.0, power_state="plugged_in",
            ))
        result = self.coordinator.recheck_waiting()
        self.assertEqual(result["device_state"], "normal")
        self.assertEqual(result["released"], 1)
        self.assertTrue(self.coordinator.claim_maintenance_job(job_id, "worker-2").admitted)

    def test_unknown_device_state_is_not_promoted_to_severe_or_fake_normal(self) -> None:
        self._severe_device_evidence(sample_time=datetime.now(timezone.utc) - timedelta(seconds=40))
        job_id = "unknown-state-background"
        self._enqueue_high_background(job_id)
        admission = self.coordinator.claim_maintenance_job(job_id, "worker")
        self.assertTrue(admission.admitted)
        self.assertEqual(admission.device_state, "unknown")
        row = self.store.connection.execute(
            "SELECT latest_decision FROM coordination_jobs WHERE source_id=?", (job_id,),
        ).fetchone()
        self.assertEqual(row[0], "claimed")

    def test_alerts_dedupe_silence_unknown_and_require_evidence_to_resolve(self) -> None:
        event_id = self._severe_device_evidence()
        first = self.coordinator.refresh_device_alert()
        self.assertTrue(first["notify"])
        alert_id = int(first["alert"]["alert_id"])
        second = self.coordinator.refresh_device_alert()
        self.assertFalse(second["notify"])
        self.assertEqual(second["alert"]["occurrence_count"], 1)
        with self.store.connection:
            self.store.connection.execute(
                "UPDATE coordination_alerts SET last_notified_at_utc=? WHERE alert_id=?",
                (iso(datetime.now(timezone.utc) - timedelta(seconds=301)), alert_id),
            )
        reminder = self.coordinator.refresh_device_alert()
        self.assertTrue(reminder["notify"])
        self.assertEqual(reminder["alert"]["occurrence_count"], 1)
        self.coordinator.silence_alert(alert_id, 60)
        silenced = self.coordinator.refresh_device_alert()
        self.assertEqual(silenced["alert"]["state"], "silenced")

        stale_stamp = datetime.now(timezone.utc) - timedelta(seconds=40)
        self.coordinator.max_sample_age = 10
        with self.store.connection:
            self.store.connection.execute(
                "UPDATE samples SET collected_at_utc = ? WHERE id = (SELECT MAX(id) FROM samples)",
                (iso(stale_stamp),),
            )
        unknown = self.coordinator.refresh_device_alert()
        self.assertEqual(unknown["snapshot"].state, "unknown")
        self.assertEqual(unknown["alert"]["state"], "unknown")

        now = datetime.now(timezone.utc)
        self.store.end_event(event_id, now - timedelta(seconds=2), {"reason": "fixture_recovery"})
        for age in (2, 1):
            self.store.record_sample(Sample(
                now - timedelta(seconds=age), float(age), cpu_name="fixture",
                cpu_percent=20.0, cpu_frequency_ghz=2.6,
                memory_total_bytes=16 * 1024**3, memory_percent=35.0,
                power_state="plugged_in",
            ))
        resolved = self.coordinator.refresh_device_alert()
        self.assertEqual(resolved["alert"]["state"], "resolved")
        self.assertEqual(resolved["alert"]["evidence_state"], "valid")
        self.assertTrue(resolved["notify"])

    def test_rules_and_workflows_link_the_same_device_event_into_one_alert_group(self) -> None:
        with self.store.connection:
            for source, kind in (("automation", "severe_anomaly_started"),
                                 ("workflow", "severe_anomaly_started"),
                                 ("device_monitor", "severe_anomaly_ended")):
                self.assertTrue(CoordinationService.link_device_event_tx(
                    self.store.connection, kind, source_kind=source,
                    source_id=f"{source}-event", occurred_at_utc=iso(datetime.now(timezone.utc)),
                ))
        self.assertEqual(self.store.connection.execute(
            "SELECT COUNT(*) FROM coordination_alerts WHERE dedupe_key='device:suspected_cpu_throttling'"
        ).fetchone()[0], 1)
        self.assertEqual(self.store.connection.execute(
            "SELECT COUNT(*) FROM coordination_alert_events e JOIN coordination_alerts a USING(alert_id) "
            "WHERE a.dedupe_key='device:suspected_cpu_throttling'"
        ).fetchone()[0], 3)

    def test_verified_power_change_is_recorded_once_and_rule_sources_join_it(self) -> None:
        occurred = iso(datetime.now(timezone.utc))
        with self.store.connection:
            self.assertTrue(CoordinationService.link_device_event_tx(
                self.store.connection, "power_changed", source_kind="device_monitor",
                source_id="power:sample-2", occurred_at_utc=occurred,
            ))
            self.assertTrue(CoordinationService.link_device_event_tx(
                self.store.connection, "power_changed", source_kind="automation",
                source_id="rule-run-1", occurred_at_utc=occurred,
            ))
        alert = self.store.connection.execute(
            "SELECT state,occurrence_count,current_evidence_id FROM coordination_alerts WHERE dedupe_key='device:power_changed'"
        ).fetchone()
        self.assertEqual((alert["state"], alert["occurrence_count"], alert["current_evidence_id"]),
                         ("new", 1, "power:sample-2"))
        self.assertEqual(self.store.connection.execute(
            "SELECT COUNT(*) FROM coordination_alerts WHERE dedupe_key='device:power_changed'"
        ).fetchone()[0], 1)

    def test_real_local_readonly_summary_job_is_claimed_executed_and_audited(self) -> None:
        job_id = self.coordinator.create_background_diagnostic_summary_job()
        result = execute_diagnostic_summary_job(self.database, job_id, 10)
        self.assertEqual(result["state"], "completed")
        self.assertIn("历史趋势", result["summary"])
        row = self.store.connection.execute(
            "SELECT state,result_json,owner_id FROM coordination_jobs WHERE source_id=?", (job_id,),
        ).fetchone()
        self.assertEqual(row["state"], "completed")
        self.assertIsNone(row["owner_id"])
        self.assertTrue(json.loads(row["result_json"])["summary_generated"])

    def test_maintenance_owner_fencing_recovery_and_bounded_retry(self) -> None:
        job_id = self.coordinator.create_background_diagnostic_summary_job()
        first = self.coordinator.claim_maintenance_job(job_id, "old-worker")
        self.assertTrue(first.admitted)
        row = self.store.connection.execute(
            "SELECT ownership_generation,attempt_count FROM coordination_jobs WHERE source_id=?", (job_id,),
        ).fetchone()
        self.assertEqual((row["ownership_generation"], row["attempt_count"]), (1, 1))
        self.assertFalse(self.coordinator.finish_maintenance_job(
            job_id, owner_id="stale-worker", ownership_generation=1,
            state="completed", result={"summary_generated": True},
        ))
        recovered = self.coordinator.recover_abandoned_maintenance()
        self.assertEqual(recovered, {"requeued": 1, "unknown": 0})
        second = self.coordinator.claim_maintenance_job(job_id, "old-worker")
        self.assertTrue(second.admitted)
        row = self.store.connection.execute(
            "SELECT ownership_generation,attempt_count FROM coordination_jobs WHERE source_id=?", (job_id,),
        ).fetchone()
        self.assertEqual((row["ownership_generation"], row["attempt_count"]), (2, 2))
        self.assertFalse(self.coordinator.finish_maintenance_job(
            job_id, owner_id="old-worker", ownership_generation=1,
            state="completed", result={"summary_generated": True},
        ))
        self.assertEqual(self.store.connection.execute(
            "SELECT COUNT(*) FROM coordination_decisions WHERE queue_id=(SELECT queue_id FROM coordination_jobs WHERE source_id=?) AND decision='stale_owner_rejected'",
            (job_id,),
        ).fetchone()[0], 2)
        self.assertTrue(self.coordinator.finish_maintenance_job(
            job_id, owner_id="old-worker", ownership_generation=2,
            state="completed", result={"summary_generated": True},
        ))
        self.assertEqual(self.store.connection.execute(
            "SELECT state FROM coordination_jobs WHERE source_id=?", (job_id,),
        ).fetchone()[0], "completed")

        final_job = self.coordinator.create_background_diagnostic_summary_job()
        self.assertTrue(self.coordinator.claim_maintenance_job(final_job, "crashed-worker").admitted)
        with self.store.connection:
            self.store.connection.execute(
                "UPDATE coordination_jobs SET attempt_count=2 WHERE source_id=?", (final_job,),
            )
        result = self.coordinator.recover_abandoned_maintenance()
        self.assertEqual(result, {"requeued": 0, "unknown": 1})
        self.assertEqual(self.store.connection.execute(
            "SELECT state,owner_id FROM coordination_jobs WHERE source_id=?", (final_job,),
        ).fetchone()[:], ("unknown", None))

    def test_resource_declarations_cannot_self_promote_priority_or_network(self) -> None:
        with self.assertRaises(ValueError):
            ResourceDeclaration(
                origin="assistant_background", priority=0, essential=False,
                cpu_load="high", memory_load="low", disk_io_load="low",
                may_defer=True, safe_cancel=True, expiry_condition="test",
            ).validate()
        with self.assertRaises(ValueError):
            ResourceDeclaration(
                origin="assistant_automation", priority=1, essential=False,
                cpu_load="low", memory_load="low", disk_io_load="low",
                may_defer=True, safe_cancel=True, expiry_condition="test",
            ).validate()

    def test_cancel_unstarted_task_persists_status_and_audit_without_touching_processes(self) -> None:
        self._user_task("cancel-me")
        self.assertTrue(self.coordinator.cancel_job("cancel-me"))
        task = self.store.get_task("cancel-me")
        self.assertEqual(task["status"], "cancelled")
        job = self.store.connection.execute(
            "SELECT state FROM coordination_jobs WHERE source_id='cancel-me'"
        ).fetchone()
        self.assertEqual(job[0], "cancelled")
        self.assertFalse(self.coordinator.cancel_job("cancel-me"))


class SB004CMigrationTests(unittest.TestCase):
    def test_real_v8_fixture_upgrades_to_v10_and_preserves_history(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "historical.sqlite3"
            shutil.copy2(V8_FIXTURE, database)
            original = sqlite3.connect(database)
            self.assertEqual(original.execute("PRAGMA user_version").fetchone()[0], 8)
            expected = {
                table: original.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                for table in ("samples", "anomaly_events", "health_cases", "health_notes", "tasks",
                              "automation_rules", "automation_runs", "workflows", "workflow_runs")
            }
            original.close()
            upgraded = LocalStore(database)
            try:
                self.assertEqual(upgraded.schema_version, 12)
                for table, count in expected.items():
                    self.assertEqual(upgraded.connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0], count)
                legacy = upgraded.connection.execute(
                    "SELECT priority,essential,state FROM coordination_jobs WHERE source_id='fixture-task'"
                ).fetchone()
                self.assertEqual((legacy["priority"], legacy["essential"], legacy["state"]), (0, 1, "queued"))
                self.assertEqual(upgraded.connection.execute(
                    "SELECT state FROM workflow_runs WHERE run_id='fixture-workflow-run'"
                ).fetchone()[0], "completed")
            finally:
                upgraded.close()

    def test_v9_migration_failure_rolls_back_schema_version_and_tables(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "rollback.sqlite3"
            shutil.copy2(V8_FIXTURE, database)
            with self.assertRaises(sqlite3.OperationalError):
                FailingV9Store(database)
            connection = sqlite3.connect(database)
            try:
                self.assertEqual(connection.execute("PRAGMA user_version").fetchone()[0], 8)
                names = {row[0] for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                )}
                self.assertNotIn("coordination_jobs", names)
                self.assertNotIn("coordination_alerts", names)
                self.assertEqual(connection.execute("SELECT COUNT(*) FROM samples").fetchone()[0], 1)
            finally:
                connection.close()

    def test_existing_v11_reinstalls_bounded_p0_reserve_without_schema_bump(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "existing-v10.sqlite3"
            initial = LocalStore(database)
            SkillRegistry(initial)
            initial.close()

            # Emulate a file carrying the original single-capacity queue
            # triggers. Opening it must replace only those policy triggers.
            connection = sqlite3.connect(database)
            try:
                connection.execute("DROP TRIGGER coordination_queue_capacity_insert")
                connection.execute("DROP TRIGGER coordination_queue_capacity_update")
                connection.execute(
                    """CREATE TRIGGER coordination_queue_capacity_insert BEFORE INSERT ON coordination_jobs
                       WHEN NEW.state IN ('queued','deferred','waiting_authorization','waiting_approval') AND
                         (SELECT COUNT(*) FROM coordination_jobs WHERE state IN ('queued','deferred','waiting_authorization','waiting_approval')) >=
                         (SELECT queue_capacity FROM coordination_settings WHERE singleton_id=1)
                       BEGIN SELECT RAISE(ABORT, 'coordination_queue_full'); END"""
                )
                connection.execute(
                    """CREATE TRIGGER coordination_queue_capacity_update BEFORE UPDATE OF state ON coordination_jobs
                       WHEN NEW.state IN ('queued','deferred','waiting_authorization','waiting_approval')
                         AND OLD.state NOT IN ('queued','deferred','waiting_authorization','waiting_approval') AND
                         (SELECT COUNT(*) FROM coordination_jobs WHERE state IN ('queued','deferred','waiting_authorization','waiting_approval')) >=
                         (SELECT queue_capacity FROM coordination_settings WHERE singleton_id=1)
                       BEGIN SELECT RAISE(ABORT, 'coordination_queue_full'); END"""
                )
                connection.commit()
                self.assertEqual(connection.execute("PRAGMA user_version").fetchone()[0], 12)
            finally:
                connection.close()

            upgraded = LocalStore(database)
            try:
                SkillRegistry(upgraded)
                with upgraded.connection:
                    upgraded.connection.execute(
                        "UPDATE coordination_settings SET queue_capacity=16 WHERE singleton_id=1"
                    )
                service = CoordinationService(upgraded)
                for _ in range(16):
                    service.create_background_diagnostic_summary_job()
                upgraded.create_task("p0-after-v10-reopen", "file.search", origin="user", target_path="C:\\Fixture")
                self.assertEqual(upgraded.schema_version, 12)
                self.assertEqual(upgraded.connection.execute(
                    "SELECT state FROM coordination_jobs WHERE source_id='p0-after-v10-reopen'"
                ).fetchone()[0], "waiting_authorization")
            finally:
                upgraded.close()

    def test_new_runtime_module_has_no_network_or_os_process_control_imports(self) -> None:
        for name in ("coordination.py", "coordination_gui.py"):
            source = (ROOT / "src" / "super_brain" / name).read_text(encoding="utf-8")
            lowered = source.casefold()
            self.assertNotIn("import socket", lowered)
            self.assertNotIn("import requests", lowered)
            self.assertNotIn("import subprocess", lowered)
            self.assertNotIn("os.kill", lowered)
            self.assertNotIn("psutil", lowered)


if __name__ == "__main__":
    unittest.main()
