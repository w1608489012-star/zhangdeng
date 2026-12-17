from __future__ import annotations

import json
import os
import sqlite3
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from super_brain.automation import WorkspaceService
from super_brain.automation_rules import (
    AutomationRuleRuntime,
    AutomationRuleService,
    RuleAuthorizationError,
    RuleValidationError,
    _local_epoch,
    _local_wakeup_epoch,
)
from super_brain.automation_rules_gui import _action_description, _trigger_description
from super_brain.config import MonitorConfig
from super_brain.file_operations import RenameRule
from super_brain.models import AnomalyEvent, Sample
from super_brain.rules import CpuThrottlingRule, RuleTransition
from super_brain.storage import LocalStore
from super_brain.tasking import TaskService


def _manual_definition(*, policy: str = "skip", cooldown: int = 0, message: str = "已完成"):
    return {
        "trigger": {"type": "manual"},
        "action": {"type": "notification", "title": "本地提醒", "message": message},
        "concurrency": {"policy": policy, "cooldown_seconds": cooldown},
    }


def _schedule_definition(kind: str, when: datetime, weekdays: list[int] | None = None):
    trigger = {"type": "schedule", "schedule_kind": kind, "timezone": "local"}
    if kind == "once":
        trigger["local_datetime"] = when.strftime("%Y-%m-%dT%H:%M")
    else:
        trigger["local_time"] = when.strftime("%H:%M")
    if kind == "weekly":
        trigger["weekdays"] = weekdays or [when.weekday()]
    return {
        "trigger": trigger,
        "action": {"type": "record_event", "title": "时间事件", "note": "按时记录"},
        "concurrency": {"policy": "skip", "cooldown_seconds": 0},
    }


def _sample(at: datetime, *, power: str = "plugged_in", cpu: float | None = 20,
            frequency: float | None = 0.4) -> Sample:
    return Sample(
        collected_at=at, monotonic_seconds=at.timestamp(), cpu_name="fixture CPU",
        cpu_percent=cpu, cpu_frequency_ghz=frequency,
        memory_total_bytes=16 * 1024**3, memory_percent=25, power_state=power,
    )


class V6FixtureStore(LocalStore):
    """Build the actual schema-v6 layout without applying the v7 migration."""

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
            self.connection.execute("PRAGMA user_version = 6")
            self.connection.commit()
        except BaseException:
            self.connection.rollback()
            raise


class FailingV7MigrationStore(LocalStore):
    def _create_v7_schema(self) -> None:
        super()._create_v7_schema()
        raise sqlite3.OperationalError("injected v7 migration failure")


class AutomationRuleTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.database = Path(self.temporary.name) / "automation.sqlite3"
        self.store = LocalStore(self.database)
        self.tasks = TaskService(self.store, sample_interval_seconds=10)
        self.service = AutomationRuleService(self.store, self.tasks, MonitorConfig())

    def tearDown(self) -> None:
        self.store.close()
        self.temporary.cleanup()

    def create_enabled(self, definition=None, name="规则") -> str:
        rule_id = self.service.create_rule(name, "测试规则", definition or _manual_definition())
        self.service.set_rule_enabled(rule_id, True, 1, user_confirmed=True)
        return rule_id

    def test_crud_defaults_disabled_and_edit_invalidates_old_version(self) -> None:
        rule_id = self.service.create_rule("规则 A", "说明", _manual_definition())
        rule = self.service.get_rule(rule_id)
        self.assertFalse(rule["enabled"])
        self.assertIsNone(rule["authorized_version"])
        with self.assertRaises(RuleAuthorizationError):
            self.service.request_manual_run(rule_id)
        self.service.set_rule_enabled(rule_id, True, 1, user_confirmed=True)
        run_id = self.service.request_manual_run(rule_id)

        version = self.service.update_rule(
            rule_id, 1, "规则 A 改版", "新说明", _manual_definition(message="新内容"),
        )
        self.assertEqual(version, 2)
        self.assertFalse(self.service.get_rule(rule_id)["enabled"])
        self.assertEqual(self.service.run(run_id)["state"], "skipped")
        with self.assertRaises(RuleAuthorizationError):
            self.service.set_rule_enabled(rule_id, True, 1, user_confirmed=True)
        self.service.set_rule_enabled(rule_id, True, 2, user_confirmed=True)
        new_run = self.service.request_manual_run(rule_id)
        self.assertNotEqual(run_id, new_run)
        self.service.delete_rule(rule_id, 2, user_confirmed=True)
        self.assertIsNone(self.service.get_rule(rule_id))
        self.assertEqual(len(self.service.list_runs(rule_id)), 2)

    def test_structured_vocabulary_rejects_shell_code_and_unknown_fields(self) -> None:
        definition = _manual_definition()
        definition["action"]["shell"] = "touch should-never-run"
        with self.assertRaises(RuleValidationError):
            self.service.create_rule("拒绝 shell", "", definition)
        with self.assertRaises(RuleValidationError):
            self.service.create_rule("拒绝 python", "", {
                "trigger": {"type": "manual", "python": "__import__('os').system('x')"},
                "action": {"type": "diagnostic_summary"},
                "concurrency": {"policy": "skip", "cooldown_seconds": 0},
            })

    def test_rule_permission_and_builtin_skill_are_independent_gates(self) -> None:
        rule_id = self.create_enabled()
        self.store.set_skill_enabled("automation.rules", False)
        with self.assertRaisesRegex(RuleAuthorizationError, "已停用"):
            self.service.request_manual_run(rule_id)
        self.store.set_skill_enabled("automation.rules", True)
        run_id = self.service.request_manual_run(rule_id)
        self.store.set_skill_enabled("automation.rules", False)
        self.assertIsNone(self.service.claim_next())
        self.assertEqual(self.service.run(run_id)["state"], "skipped")

    def test_global_disable_stops_queued_run_and_requires_explicit_reenable(self) -> None:
        rule_id = self.create_enabled()
        run_id = self.service.request_manual_run(rule_id)
        with self.assertRaises(RuleAuthorizationError):
            self.service.set_global_enabled(False, user_confirmed=False)
        self.service.set_global_enabled(False, user_confirmed=True)
        self.assertEqual(self.service.run(run_id)["state"], "skipped")
        self.assertIsNone(self.service.claim_next())
        self.service.set_global_enabled(True, user_confirmed=True)
        first = self.service.request_manual_run(rule_id)
        second = self.service.request_manual_run(rule_id)
        self.assertNotEqual(first, second)

    def test_action_is_claimed_started_and_confirmed_as_distinct_audited_states(self) -> None:
        rule_id = self.create_enabled()
        run_id = self.service.request_manual_run(rule_id)
        self.assertEqual(self.service.run(run_id)["state"], "queued")
        self.assertEqual(self.service.claim_next(), run_id)
        self.assertEqual(self.service.run(run_id)["state"], "claimed")
        self.service.execute_action(run_id)
        run = self.service.run(run_id)
        self.assertEqual(run["state"], "completed")
        events = self.service.run_events(run_id)
        self.assertEqual([event["state"] for event in events], ["queued", "claimed", "running", "completed"])
        self.assertIsNone(events[0]["previous_state"])

    def test_authentication_revocation_after_claim_blocks_action(self) -> None:
        rule_id = self.create_enabled()
        run_id = self.service.request_manual_run(rule_id)
        self.assertEqual(self.service.claim_next(), run_id)
        self.service.set_rule_enabled(rule_id, False, 1, user_confirmed=True)
        self.assertEqual(self.service.run(run_id)["state"], "skipped")
        self.service.execute_action(run_id)
        self.assertEqual(self.service.activities(), [])

    def test_skill_disable_after_claim_blocks_at_final_action_gate(self) -> None:
        rule_id = self.create_enabled()
        run_id = self.service.request_manual_run(rule_id)
        self.assertEqual(self.service.claim_next(), run_id)
        self.store.set_skill_enabled("automation.rules", False)
        self.service.execute_action(run_id)
        self.assertEqual(self.service.run(run_id)["state"], "skipped")
        self.assertEqual(self.service.activities(), [])

    def test_notification_content_is_not_copied_to_execution_audit(self) -> None:
        secret = "PRIVATE-TEST-CONTENT-84217"
        rule_id = self.create_enabled(_manual_definition(message=secret))
        run_id = self.service.request_manual_run(rule_id)
        self.assertEqual(self.service.claim_next(), run_id)
        self.service.execute_action(run_id)
        audit_text = " ".join(
            str(row[key]) for row in self.service.run_events(run_id)
            for key in ("details_json", "event_name")
        )
        audit_text += " " + " ".join(
            str(row[key]) for row in self.service.audit_rule_history(rule_id)
            for key in ("details_json", "event_name")
        )
        self.assertNotIn(secret, audit_text)
        self.assertEqual(self.service.activities()[0]["content"], secret)

    def test_deduplication_queue_one_and_cooldown_are_bounded(self) -> None:
        queue_rule = self.create_enabled(_manual_definition(policy="queue_one"), "queue")
        first = self.service.request_manual_run(queue_rule)
        duplicate = self.service.run(first)["dedupe_key"]
        self.assertEqual(self.service.run(first)["state"], "queued")
        claimed = self.service.claim_next()
        self.assertEqual(claimed, first)
        second = self.service.request_manual_run(queue_rule)
        third = self.service.request_manual_run(queue_rule)
        self.assertEqual(self.service.run(second)["state"], "queued")
        self.assertEqual(self.service.run(third)["state"], "skipped")
        self.assertNotEqual(duplicate, self.service.run(second)["dedupe_key"])
        self.service.execute_action(first)
        self.assertEqual(self.service.claim_next(), second)
        self.service.execute_action(second)

        cooldown_rule = self.create_enabled(
            _manual_definition(policy="queue_one", cooldown=3600), "cooldown",
        )
        first_cooldown = self.service.request_manual_run(cooldown_rule)
        self.assertEqual(self.service.claim_next(), first_cooldown)
        self.service.execute_action(first_cooldown)
        following = self.service.request_manual_run(cooldown_rule)
        self.assertEqual(self.service.run(following)["state"], "skipped")
        self.assertEqual(self.service.run(following)["failure_reason"], "cooldown_active")
        self.assertIsNotNone(self.service.run(following)["ended_at_utc"])

        with self.store.connection:
            self.store.connection.execute(
                "UPDATE automation_runs SET triggered_at_utc = ? WHERE run_id = ?",
                ((datetime.now(timezone.utc) + timedelta(hours=1)).isoformat(), first_cooldown),
            )
        backwards_clock = self.service.request_manual_run(cooldown_rule)
        self.assertEqual(self.service.run(backwards_clock)["state"], "skipped")
        self.assertEqual(self.service.run(backwards_clock)["failure_reason"], "cooldown_active")

    def test_two_store_instances_atomically_claim_one_run(self) -> None:
        rule_id = self.create_enabled(_manual_definition(policy="queue_one"))
        run_id = self.service.request_manual_run(rule_id)
        barrier = threading.Barrier(2)

        def claim_from_own_connection() -> str | None:
            store = LocalStore(self.database)
            try:
                service = AutomationRuleService(store, TaskService(store, 10), MonitorConfig())
                barrier.wait(timeout=3)
                return service.claim_next()
            finally:
                store.close()

        with ThreadPoolExecutor(max_workers=2) as executor:
            outcomes = list(executor.map(lambda _: claim_from_own_connection(), range(2)))
        self.assertEqual(outcomes.count(run_id), 1)
        self.assertEqual(outcomes.count(None), 1)
        self.assertEqual(self.service.run(run_id)["state"], "claimed")

    def test_process_restart_marks_late_once_schedule_missed_without_replay(self) -> None:
        future_local = datetime.fromtimestamp(time.time() + 120).replace(second=0, microsecond=0)
        definition = _schedule_definition("once", future_local)
        rule_id = self.service.create_rule("一次计划", "", definition)
        self.service.set_rule_enabled(rule_id, True, 1, user_confirmed=True)
        due = self.service.next_local_occurrence(rule_id, time.time())
        self.assertIsNotNone(due)
        activation = due + 1
        self.assertEqual(self.service.process_due_schedules(due + 2, activation), 0)
        rows = self.service.list_runs(rule_id)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["state"], "missed")
        self.assertEqual(self.service.process_due_schedules(due + 5, activation), 0)
        self.assertEqual(len(self.service.list_runs(rule_id)), 1)

    def test_daily_and_weekly_next_local_occurrence(self) -> None:
        now = datetime.now().replace(second=0, microsecond=0)
        future = now + timedelta(minutes=5)
        daily = self.service.create_rule(
            "每日", "", _schedule_definition("daily", future),
        )
        weekly = self.service.create_rule(
            "每周", "", _schedule_definition("weekly", future, [future.weekday()]),
        )
        self.service.set_rule_enabled(daily, True, 1, user_confirmed=True)
        self.service.set_rule_enabled(weekly, True, 1, user_confirmed=True)
        daily_due = self.service.next_local_occurrence(daily, time.time())
        weekly_due = self.service.next_local_occurrence(weekly, time.time())
        self.assertIsNotNone(daily_due)
        self.assertIsNotNone(weekly_due)
        self.assertEqual(datetime.fromtimestamp(daily_due).date(), future.date())
        self.assertEqual(datetime.fromtimestamp(weekly_due).date(), future.date())

    def test_dst_gap_is_not_normalized_and_fold_occurrence_is_stable(self) -> None:
        if not hasattr(time, "tzset"):
            self.skipTest("当前平台不能临时设置进程时区")
        original = os.environ.get("TZ")
        try:
            os.environ["TZ"] = "America/New_York"
            time.tzset()
            now_local = datetime.now()
            year = now_local.year
            spring = datetime(year, 3, 1)
            while spring.weekday() != 6:
                spring += timedelta(days=1)
            spring += timedelta(days=7)  # second Sunday in March
            if spring.date() <= now_local.date():
                year += 1
                spring = datetime(year, 3, 1)
                while spring.weekday() != 6:
                    spring += timedelta(days=1)
                spring += timedelta(days=7)
            future_gap_time = datetime.combine(spring.date(), datetime.min.time()).replace(hour=2, minute=30)
            once_gap = self.service.create_rule(
                "未来 DST 不存在的一次日程", "", _schedule_definition("once", future_gap_time),
            )
            self.service.set_rule_enabled(once_gap, True, 1, user_confirmed=True)
            now_epoch = time.time()
            self.assertEqual(self.service.process_due_schedules(now_epoch, now_epoch), 0)
            self.assertEqual(self.service.list_runs(once_gap), [])
            wake_epoch = _local_wakeup_epoch(future_gap_time)
            self.assertIsNotNone(wake_epoch)
            self.assertEqual(self.service.process_due_schedules(wake_epoch + 1, now_epoch), 1)
            self.assertEqual(self.service.list_runs(once_gap)[0]["failure_reason"],
                             "dst_nonexistent_local_time")

            nonexistent = datetime(2026, 3, 8, 2, 30)
            self.assertIsNone(_local_epoch(nonexistent))
            ambiguous = datetime(2026, 11, 1, 1, 30)
            first = _local_epoch(ambiguous)
            second = _local_epoch(ambiguous)
            self.assertIsNotNone(first)
            self.assertEqual(first, second)
            self.assertEqual(datetime.fromtimestamp(first).replace(second=0, microsecond=0), ambiguous)
        finally:
            if original is None:
                os.environ.pop("TZ", None)
            else:
                os.environ["TZ"] = original
            time.tzset()

    def test_dst_gap_is_recorded_missed_and_fall_fold_is_deduplicated(self) -> None:
        if not hasattr(time, "tzset"):
            self.skipTest("当前平台不能临时设置进程时区")
        original = os.environ.get("TZ")
        try:
            os.environ["TZ"] = "America/New_York"
            time.tzset()
            gap_rule = self.service.create_rule(
                "DST 春季跳时", "", _schedule_definition("daily", datetime(2027, 3, 14, 2, 30)),
            )
            self.service.set_rule_enabled(gap_rule, True, 1, user_confirmed=True)
            gap_enabled = time.mktime((2027, 3, 13, 0, 0, 0, -1, -1, -1))
            with self.store.connection:
                self.store.connection.execute(
                    "UPDATE automation_rules SET enabled_at_utc=? WHERE rule_id=?",
                    (datetime.fromtimestamp(gap_enabled, timezone.utc).isoformat(), gap_rule),
                )
                self.store.connection.execute(
                    "UPDATE automation_schedule_state SET last_occurrence_key='2027-03-13' WHERE rule_id=?",
                    (gap_rule,),
                )
            after_gap = time.mktime((2027, 3, 14, 3, 0, 0, -1, -1, -1))
            self.assertEqual(self.service.process_due_schedules(after_gap, gap_enabled), 1)
            gap_runs = self.service.list_runs(gap_rule)
            self.assertEqual(len(gap_runs), 1)
            self.assertEqual(gap_runs[0]["state"], "missed")
            self.assertEqual(gap_runs[0]["failure_reason"], "dst_nonexistent_local_time")

            fold_rule = self.service.create_rule(
                "DST 秋季回拨", "", _schedule_definition("daily", datetime(2027, 11, 7, 1, 30)),
            )
            self.service.set_rule_enabled(fold_rule, True, 1, user_confirmed=True)
            fold_enabled = time.mktime((2027, 11, 6, 0, 0, 0, -1, -1, -1))
            with self.store.connection:
                self.store.connection.execute(
                    "UPDATE automation_rules SET enabled_at_utc=? WHERE rule_id=?",
                    (datetime.fromtimestamp(fold_enabled, timezone.utc).isoformat(), fold_rule),
                )
                self.store.connection.execute(
                    "UPDATE automation_schedule_state SET last_occurrence_key='2027-11-06' WHERE rule_id=?",
                    (fold_rule,),
                )
            fold_due = _local_epoch(datetime(2027, 11, 7, 1, 30))
            self.assertIsNotNone(fold_due)
            self.service.process_due_schedules(fold_due + 2, fold_enabled)
            self.service.process_due_schedules(fold_due + 3602, fold_enabled)
            self.assertEqual(len(self.service.list_runs(fold_rule)), 1)
        finally:
            if original is None:
                os.environ.pop("TZ", None)
            else:
                os.environ["TZ"] = original
            time.tzset()

    def test_device_event_requires_fresh_valid_anomaly_evidence(self) -> None:
        definition = {
            "trigger": {"type": "device_event", "event": "severe_anomaly_started"},
            "action": {"type": "record_event", "title": "异常", "note": "已识别"},
            "concurrency": {"policy": "skip", "cooldown_seconds": 0},
        }
        rule_id = self.create_enabled(definition)
        now = datetime.now(timezone.utc).replace(microsecond=0)
        rule_engine = CpuThrottlingRule(MonitorConfig())
        transition = RuleTransition()
        sample = _sample(now)
        for index in range(7):
            sample = _sample(now - timedelta(seconds=60 - index * 10))
            sample = Sample(
                collected_at=sample.collected_at, monotonic_seconds=float(index * 10),
                cpu_name=sample.cpu_name, cpu_percent=sample.cpu_percent,
                cpu_frequency_ghz=sample.cpu_frequency_ghz,
                memory_total_bytes=sample.memory_total_bytes, memory_percent=sample.memory_percent,
                power_state=sample.power_state,
            )
            transition = rule_engine.ingest(sample)
        self.assertIsNotNone(transition.started)
        evidence = transition.started.evidence
        malformed = dict(evidence)
        malformed["observation_window_seconds"] = 1
        invalid_transition = RuleTransition(started=AnomalyEvent(
            started_at=transition.started.started_at,
            detected_at=transition.started.detected_at, evidence=malformed,
        ))
        self.assertEqual(self.service.request_device_observation(None, sample, invalid_transition), 0)
        self.assertEqual(
            self.service.request_device_observation(None, _sample(now, power="unknown"), transition), 0,
        )
        self.assertEqual(
            self.service.request_device_observation(None, _sample(now, frequency=2.4), transition), 0,
        )
        self.assertEqual(self.service.request_device_observation(None, sample, transition), 1)
        self.assertEqual(self.service.request_device_observation(None, sample, transition), 0)
        self.assertEqual(len(self.service.list_runs(rule_id)), 1)
        stale = _sample(now - timedelta(minutes=2))
        self.assertEqual(self.service.request_device_observation(None, stale, transition, now_epoch=now.timestamp()), 0)

    def test_device_evidence_unknown_power_and_power_change_requires_two_fresh_samples(self) -> None:
        rule_id = self.service.create_rule("供电变化", "", {
            "trigger": {"type": "device_event", "event": "power_changed"},
            "action": {"type": "record_event", "title": "供电", "note": "状态变化"},
            "concurrency": {"policy": "skip", "cooldown_seconds": 0},
        })
        self.service.set_rule_enabled(rule_id, True, 1, user_confirmed=True)
        now = datetime.now(timezone.utc).replace(microsecond=0)
        sample = _sample(now, power="unplugged")
        previous = _sample(now - timedelta(seconds=10), power="unknown")
        self.assertEqual(self.service.request_device_observation(previous, sample, RuleTransition()), 0)
        previous = _sample(now - timedelta(seconds=10), power="plugged_in")
        self.assertEqual(self.service.request_device_observation(previous, sample, RuleTransition()), 1)
        self.assertEqual(self.service.list_runs(rule_id)[0]["state"], "queued")

    def test_anomaly_end_requires_matching_fresh_known_evidence(self) -> None:
        rule_id = self.service.create_rule("异常解除", "", {
            "trigger": {"type": "device_event", "event": "severe_anomaly_ended"},
            "action": {"type": "record_event", "title": "解除", "note": "状态恢复"},
            "concurrency": {"policy": "skip", "cooldown_seconds": 0},
        })
        self.service.set_rule_enabled(rule_id, True, 1, user_confirmed=True)
        now = datetime.now(timezone.utc).replace(microsecond=0)
        sample = _sample(now, power="unplugged", frequency=2.4)
        end = RuleTransition(
            ended_at=sample, end_reason="power_unplugged",
            end_evidence={"timestamp_utc": sample.timestamp_utc, "power_state": "unplugged",
                          "cpu_percent": 20, "cpu_frequency_ghz": 2.4},
        )
        self.assertEqual(self.service.request_device_observation(None, sample, end), 1)
        stale_evidence = RuleTransition(
            ended_at=sample,
            end_evidence={"timestamp_utc": (now - timedelta(seconds=1)).isoformat(),
                          "power_state": "unplugged", "cpu_percent": 20,
                          "cpu_frequency_ghz": 2.4},
        )
        self.assertEqual(self.service.request_device_observation(None, sample, stale_evidence), 0)
        self.assertEqual(len(self.service.list_runs(rule_id)), 1)

    def test_workspace_rule_only_creates_confirmable_request_and_revocation_invalidates(self) -> None:
        workspace_id = WorkspaceService(self.tasks).create_workspace("空工作空间", "", [])
        definition = {
            "trigger": {"type": "manual"},
            "action": {"type": "workspace_confirmation", "workspace_id": workspace_id},
            "concurrency": {"policy": "skip", "cooldown_seconds": 0},
        }
        rule_id = self.create_enabled(definition)
        run_id = self.service.request_manual_run(rule_id)
        self.assertEqual(self.service.claim_next(), run_id)
        self.service.execute_action(run_id)
        self.assertEqual(self.service.run(run_id)["state"], "awaiting_confirmation")
        self.assertEqual(self.store.workspace_runs(), [])
        self.service.set_rule_enabled(rule_id, False, 1, user_confirmed=True)
        with self.assertRaises(RuleAuthorizationError):
            self.service.authorize_workspace_confirmation(run_id)
        self.assertEqual(self.store.workspace_runs(), [])

    def test_crash_recovery_does_not_replay_side_effects_but_readonly_action_is_requeued(self) -> None:
        rule_id = self.create_enabled(_manual_definition(), "notify")
        uncertain = self.service.request_manual_run(rule_id)
        self.service.claim_next()
        self.assertIsNotNone(self.service.begin_action(uncertain))
        # Simulate abrupt worker death: the OS process lock disappears, while
        # the durable run is left exactly as it was at action start.
        self.service._worker_lock.release()
        self.service.recover_incomplete(time.time())
        self.assertEqual(self.service.run(uncertain)["state"], "unknown")
        self.assertIsNone(self.service.claim_next())

        readonly = self.service.create_rule("只读诊断", "", {
            "trigger": {"type": "manual"}, "action": {"type": "diagnostic_summary"},
            "concurrency": {"policy": "skip", "cooldown_seconds": 0},
        })
        self.service.set_rule_enabled(readonly, True, 1, user_confirmed=True)
        readonly_run = self.service.request_manual_run(readonly)
        self.service.claim_next()
        self.assertIsNotNone(self.service.begin_action(readonly_run))
        self.service._worker_lock.release()
        self.service.recover_incomplete(time.time())
        self.assertEqual(self.service.run(readonly_run)["state"], "queued")

    def test_runtime_is_dormant_without_rules_and_stops_without_blocking(self) -> None:
        runtime = AutomationRuleRuntime(self.service, MonitorConfig())
        runtime.refresh()
        self.assertFalse(runtime.is_alive)
        rule_id = self.create_enabled()
        runtime.refresh()
        deadline = time.monotonic() + 2
        while not runtime.is_alive and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertTrue(runtime.is_alive)
        runtime.stop()
        deadline = time.monotonic() + 2
        while runtime.is_alive and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertFalse(runtime.is_alive)
        self.service.set_rule_enabled(rule_id, False, 1, user_confirmed=True)


class AutomationMigrationTests(unittest.TestCase):
    def test_real_v6_database_upgrade_preserves_history_and_adds_v7_tables(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            database = Path(temporary) / "v6.sqlite3"
            old = V6FixtureStore(database)
            old.record_sample(_sample(datetime.now(timezone.utc)))
            case_id = old.create_health_case("v6 health", "fixture", evidence_source="migration")
            old.add_health_note(case_id, "question", "keep this question")
            executable = Path(temporary) / "Legacy.exe"
            executable.write_bytes(b"migration fixture only")
            folder = Path(temporary) / "files"
            folder.mkdir()
            source = folder / "note.txt"
            source.write_text("fixture", encoding="utf-8")
            from super_brain.skills import BUILTIN_SKILLS
            with patch(
                "super_brain.skills.BUILTIN_SKILLS",
                tuple(skill for skill in BUILTIN_SKILLS if skill.skill_id != "automation.rules"),
            ):
                tasks = TaskService(old, 10)
            app_id = tasks.register_application(str(executable))
            app_preview = tasks.prepare_launch("app.launch", app_id)
            app_request = tasks.approve_launch(
                app_preview.task_id, user_confirmed=True,
                acknowledged_device_state=app_preview.device_status.state,
            ).request
            workspace_service = WorkspaceService(tasks)
            workspace_id = workspace_service.create_workspace(
                "保留工作空间", "v6 内容", [("application", app_id)],
            )
            favorite_id = workspace_service.add_favorite("application", app_id)
            workspace_preview = workspace_service.prepare_launch(workspace_id)
            workspace_request = workspace_service.approve_launch(
                workspace_preview, user_confirmed=True,
            )
            directory_id = tasks.register_file_directory(
                str(folder), allow_search=True, allow_rename=True,
            )
            rename_preview = tasks.prepare_file_rename(
                directory_id, [str(source)], RenameRule("prefix", "old-"),
            )
            rename_request = tasks.approve_file_rename(rename_preview.task_id, user_confirmed=True)
            self.assertIsNotNone(app_request)
            self.assertIsNotNone(workspace_request)
            self.assertIsNotNone(rename_request)
            old.close()

            migrated = LocalStore(database)
            try:
                self.assertEqual(migrated.schema_version, 12)
                self.assertEqual(migrated.sample_count(), 1)
                self.assertEqual(migrated.health_notes(case_id)[0]["content"], "keep this question")
                self.assertIsNotNone(migrated.get_task(app_preview.task_id))
                self.assertEqual(migrated.get_task(app_preview.task_id)["status"], "pending")
                self.assertIsNotNone(migrated.application_targets()[0])
                self.assertTrue(migrated.has_permission_grant("app.launch", "application.launch", app_id))
                self.assertEqual(migrated.workspace(workspace_id)["description"], "v6 内容")
                self.assertEqual(migrated.favorites()[0]["favorite_id"], favorite_id)
                self.assertEqual(migrated.file_operation_plan(rename_preview.task_id)["state"], "pending")
                self.assertEqual(migrated.file_operation_items(rename_preview.task_id)[0]["state"], "pending")
                for table in ("automation_settings", "automation_rules", "automation_rule_audit",
                              "automation_schedule_state", "automation_runs", "automation_run_events",
                              "automation_activities"):
                    self.assertIsNotNone(migrated.connection.execute(
                        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,),
                    ).fetchone())
                self.assertEqual(migrated.connection.execute("PRAGMA foreign_key_check").fetchall(), [])
            finally:
                migrated.close()

    def test_failed_v7_migration_rolls_back_tables_version_and_existing_history(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            database = Path(temporary) / "v6-failure.sqlite3"
            old = V6FixtureStore(database)
            old.record_sample(_sample(datetime.now(timezone.utc)))
            old.close()
            with self.assertRaisesRegex(sqlite3.OperationalError, "injected v7 migration failure"):
                FailingV7MigrationStore(database)
            with closing(sqlite3.connect(database)) as connection:
                self.assertEqual(connection.execute("PRAGMA user_version").fetchone()[0], 6)
                self.assertEqual(connection.execute("SELECT COUNT(*) FROM samples").fetchone()[0], 1)
                self.assertIsNone(connection.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='automation_rules'",
                ).fetchone())


class AutomationSourceSafetyTests(unittest.TestCase):
    def test_authorization_preview_names_exact_schedule_and_action_effect(self) -> None:
        trigger = {"trigger": {"type": "schedule", "schedule_kind": "daily", "local_time": "07:45"}}
        action = {"type": "notification", "title": "课堂提醒", "message": "打开学习计划"}
        self.assertIn("每天 07:45", _trigger_description(trigger))
        self.assertIn("本机时区", _trigger_description(trigger))
        self.assertIn("打开学习计划", _action_description(action))
        workspace = {"type": "workspace_confirmation", "workspace_id": "workspace-123"}
        self.assertIn("不直接启动", _action_description(workspace))

    def test_runtime_uses_no_network_shell_or_dynamic_code_imports(self) -> None:
        source = Path(__file__).parents[1] / "src" / "super_brain" / "automation_rules.py"
        contents = source.read_text(encoding="utf-8")
        for forbidden in ("import requests", "import urllib", "import socket", "import subprocess",
                          "shell=True", "eval(", "exec("):
            self.assertNotIn(forbidden, contents)

    def test_rule_window_close_has_no_future_wait_or_worker_join(self) -> None:
        source = Path(__file__).parents[1] / "src" / "super_brain" / "automation_rules_gui.py"
        contents = source.read_text(encoding="utf-8")
        close_body = contents.split("    def close(self) -> None:", 1)[1].split("\n\ndef _reverse", 1)[0]
        self.assertNotIn(".result(", close_body)
        self.assertNotIn(".join(", close_body)
        self.assertNotIn(".shutdown(wait=True", close_body)


if __name__ == "__main__":
    unittest.main()
