"""SQLite-backed task coordination, conservative resource admission, and alert state."""

from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Mapping

from .resource_policy import DeviceHealthSnapshot, DeviceStatusProvider
from .storage import LocalStore, P0_QUEUE_RESERVE

PRIORITY = {"user": 0, "assistant_automation": 1, "assistant_background": 2}
ACTIVE_STATES = ("claimed", "running")
QUEUE_STATES = ("queued", "deferred")


@contextmanager
def _immediate(connection: sqlite3.Connection):
    """Serialize coordinator read-check-write transitions across SQLite clients."""
    connection.execute("BEGIN IMMEDIATE")
    try:
        yield
    except BaseException:
        connection.rollback()
        raise
    else:
        connection.commit()


class SchedulingWait(RuntimeError):
    """The job remains durable and queued; no action was claimed or attempted."""

    def __init__(self, message: str, reason_code: str = "scheduler_wait") -> None:
        super().__init__(message)
        self.reason_code = reason_code


@dataclass(frozen=True)
class ResourceDeclaration:
    origin: str
    priority: int
    essential: bool
    cpu_load: str
    memory_load: str
    disk_io_load: str
    may_defer: bool
    safe_cancel: bool
    expiry_condition: str
    expires_at_utc: str | None = None

    def validate(self) -> None:
        if (self.origin not in PRIORITY or type(self.priority) is not int
                or self.priority != PRIORITY[self.origin]):
            raise ValueError("任务优先级必须由可信来源决定")
        if type(self.essential) is not bool or type(self.may_defer) is not bool or type(self.safe_cancel) is not bool:
            raise ValueError("资源声明布尔字段类型无效")
        if any(value not in {"low", "medium", "high"} for value in
               (self.cpu_load, self.memory_load, self.disk_io_load)):
            raise ValueError("资源负担必须为 low、medium 或 high")
        if self.may_defer and (self.origin != "assistant_background" or self.essential):
            raise ValueError("只有助手非必要后台任务可以声明允许暂缓")
        if not self.expiry_condition or len(self.expiry_condition) > 80:
            raise ValueError("等待失效条件无效")
        if self.expires_at_utc is not None:
            stamp = datetime.fromisoformat(self.expires_at_utc)
            if stamp.tzinfo is None:
                raise ValueError("失效时间必须包含时区")


@dataclass(frozen=True)
class Admission:
    admitted: bool
    reason_code: str
    explanation: str
    device_state: str


class CoordinationService:
    """Coordinates all existing claim paths using the same immediate transaction."""

    def __init__(self, store: LocalStore, *, sample_interval_seconds: int = 10) -> None:
        self.store = store
        self.sample_interval_seconds = max(1, int(sample_interval_seconds))
        self.max_sample_age = max(15, self.sample_interval_seconds * 3)

    @property
    def enabled(self) -> bool:
        row = self.store.connection.execute(
            "SELECT enabled FROM coordination_settings WHERE singleton_id = 1"
        ).fetchone()
        return bool(row and row[0])

    @staticmethod
    def _snapshot_tx(connection: sqlite3.Connection, max_age: int) -> DeviceHealthSnapshot:
        return DeviceStatusProvider.current_from_connection(
            connection, max_age_seconds=max_age,
        )

    def record_device_event(
        self, event_type: str, *, source_kind: str, source_id: str,
        occurred_at_utc: str,
    ) -> bool:
        """Atomically link one verified event from a non-domain transaction caller."""
        with _immediate(self.store.connection):
            return self.link_device_event_tx(
                self.store.connection, event_type, source_kind=source_kind,
                source_id=source_id, occurred_at_utc=occurred_at_utc,
            )

    @staticmethod
    def link_device_event_tx(
        connection: sqlite3.Connection, event_type: str, *,
        source_kind: str, source_id: str, occurred_at_utc: str,
    ) -> bool:
        """Fold rule/workflow references for one verified event into one alert group."""
        if event_type in {"severe_anomaly_started", "severe_anomaly_ended"}:
            dedupe_key, title = "device:suspected_cpu_throttling", "疑似持续异常降频"
        elif event_type == "power_changed":
            dedupe_key, title = "device:power_changed", "电源连接状态变化"
        else:
            return False
        alert = connection.execute(
            "SELECT alert_id FROM coordination_alerts WHERE dedupe_key = ?", (dedupe_key,),
        ).fetchone()
        if alert is None:
            cursor = connection.execute(
                """INSERT INTO coordination_alerts
                   (dedupe_key, category, title, state, first_seen_at_utc, last_seen_at_utc,
                    current_evidence_id, evidence_state, reason_code)
                   VALUES (?, 'device_health', ?, 'new', ?, ?, ?, 'valid', 'verified_device_event')""",
                (dedupe_key, title, occurred_at_utc, occurred_at_utc,
                 source_id if dedupe_key == "device:power_changed" and source_kind == "device_monitor" else None),
            )
            alert_id = int(cursor.lastrowid)
            event = "created"
        else:
            alert_id = int(alert["alert_id"])
            event = "deduplicated"
        exists = connection.execute(
            """SELECT 1 FROM coordination_alert_events
               WHERE alert_id = ? AND source_kind = ? AND source_id = ? LIMIT 1""",
            (alert_id, source_kind, source_id),
        ).fetchone()
        if exists is None:
            connection.execute(
                """INSERT INTO coordination_alert_events
                   (alert_id, event_type, occurred_at_utc, reason_code, source_kind, source_id)
                   VALUES (?, ?, ?, 'verified_device_event', ?, ?)""",
                (alert_id, event, occurred_at_utc, source_kind, source_id),
            )
            if dedupe_key == "device:power_changed" and source_kind == "device_monitor":
                connection.execute(
                    """UPDATE coordination_alerts SET state='new',
                           occurrence_count=occurrence_count + CASE
                               WHEN current_evidence_id IS NOT NULL AND current_evidence_id <> ? THEN 1 ELSE 0 END,
                           current_evidence_id=?, first_seen_at_utc=CASE WHEN current_evidence_id IS NULL THEN ? ELSE first_seen_at_utc END,
                           last_seen_at_utc=?, evidence_state='valid', reason_code='verified_power_state_change'
                       WHERE alert_id=?""",
                    (source_id, source_id, occurred_at_utc, occurred_at_utc, alert_id),
                )
            else:
                connection.execute(
                    "UPDATE coordination_alerts SET last_seen_at_utc=? WHERE alert_id=?",
                    (occurred_at_utc, alert_id),
                )
        return True

    @staticmethod
    def _decision_tx(
        connection: sqlite3.Connection, queue_id: int, decision: str,
        reason_code: str, explanation: str, device_state: str,
    ) -> None:
        now = _utc_now()
        row = connection.execute(
            "SELECT latest_decision, wait_reason FROM coordination_jobs WHERE queue_id = ?",
            (queue_id,),
        ).fetchone()
        if row is None:
            return
        changed = row["latest_decision"] != decision or row["wait_reason"] != explanation
        connection.execute(
            "UPDATE coordination_jobs SET latest_decision = ?, wait_reason = ?, updated_at_utc = ? WHERE queue_id = ?",
            (decision, explanation or None, now, queue_id),
        )
        if changed:
            connection.execute(
                """INSERT INTO coordination_decisions
                   (queue_id, decision, reason_code, occurred_at_utc, details_json)
                   VALUES (?, ?, ?, ?, ?)""",
                (queue_id, decision, reason_code, now,
                 _json({"explanation": explanation, "device_state": device_state})),
            )

    @staticmethod
    def _expire_waiting_job_tx(
        connection: sqlite3.Connection, row: sqlite3.Row, occurred_at: str,
    ) -> None:
        """Expire a durable unstarted source and queue row in the same transaction."""
        source_kind, source_id = str(row["source_kind"]), str(row["source_id"])
        if source_kind == "task":
            task = connection.execute(
                "SELECT status, execution_attempted_at_utc FROM tasks WHERE task_id = ?",
                (source_id,),
            ).fetchone()
            if (task is not None and task["status"] in {"pending", "awaiting_authorization", "deferred"}
                    and task["execution_attempted_at_utc"] is None):
                previous = str(task["status"])
                connection.execute(
                    "UPDATE tasks SET status='failed', ended_at_utc=?, failure_reason='queue_wait_expired' WHERE task_id=?",
                    (occurred_at, source_id),
                )
                connection.execute(
                    """INSERT INTO task_events(task_id,previous_status,status,event_name,occurred_at_utc,details_json)
                       VALUES (?,?,'failed','coordination_wait_expired',?,'{"reason":"queue_wait_expired"}')""",
                    (source_id, previous, occurred_at),
                )
        elif source_kind == "automation":
            run = connection.execute(
                "SELECT state FROM automation_runs WHERE run_id = ?", (source_id,),
            ).fetchone()
            if run is not None and run["state"] == "queued":
                connection.execute(
                    "UPDATE automation_runs SET state='failed', ended_at_utc=?, failure_reason='queue_wait_expired' WHERE run_id=?",
                    (occurred_at, source_id),
                )
                connection.execute(
                    """INSERT INTO automation_run_events(run_id,previous_state,state,event_name,occurred_at_utc,details_json)
                       VALUES (?,?,'failed','coordination_wait_expired',?,'{"reason":"queue_wait_expired"}')""",
                    (source_id, str(run["state"]), occurred_at),
                )
        elif source_kind == "workflow":
            run = connection.execute(
                "SELECT state FROM workflow_runs WHERE run_id = ?", (source_id,),
            ).fetchone()
            if run is not None and run["state"] == "queued":
                connection.execute(
                    "UPDATE workflow_runs SET state='failed', ended_at_utc=?, failure_reason='queue_wait_expired' WHERE run_id=?",
                    (occurred_at, source_id),
                )
                connection.execute(
                    """INSERT INTO workflow_events(run_id,previous_state,state,event_name,occurred_at_utc,details_json)
                       VALUES (?,?,'failed','coordination_wait_expired',?,'{"reason":"queue_wait_expired"}')""",
                    (source_id, str(run["state"]), occurred_at),
                )
        connection.execute(
            """UPDATE coordination_jobs SET state='expired', ended_at_utc=?, owner_id=NULL,
                   wait_reason='等待条件已失效', latest_decision='expired', updated_at_utc=? WHERE queue_id=?""",
            (occurred_at, occurred_at, int(row["queue_id"])),
        )
        connection.execute(
            """INSERT INTO coordination_decisions(queue_id,decision,reason_code,occurred_at_utc,details_json)
               VALUES (?,'expired','wait_condition_expired',?,'{}')""",
            (int(row["queue_id"]), occurred_at),
        )

    @staticmethod
    def _trusted_declaration_error_tx(
        connection: sqlite3.Connection, row: sqlite3.Row,
    ) -> str | None:
        """Reject resource metadata that is inconsistent with its trusted source.

        Stored task declarations may raise estimated load above the source floor,
        but cannot lower it, change origin/priority, or make unrelated work deferrable.
        """
        origin = str(row["origin"])
        priority = row["priority"]
        if (origin not in PRIORITY or type(priority) is not int
                or priority != PRIORITY[origin]):
            return "任务来源与可信优先级不一致"
        kind, source_id, job_type = str(row["source_kind"]), str(row["source_id"]), str(row["job_type"])
        if kind == "task":
            source = connection.execute(
                "SELECT t.origin, t.skill_id, s.essential, s.high_resource FROM tasks t "
                "JOIN skills s ON s.skill_id=t.skill_id WHERE t.task_id=?", (source_id,),
            ).fetchone()
            if source is None:
                return "任务资源声明缺少可信技能记录"
            expected_origin = "user" if source["origin"] == "user" else "assistant_background"
            essential = bool(source["essential"])
            if origin != expected_origin or bool(row["essential"]) != essential:
                return "任务资源来源或必要性与任务及技能记录不一致"
            floor = _trusted_resource_floor(job_type, high_resource=bool(source["high_resource"]))
            if bool(row["may_defer"]) and (origin != "assistant_background" or essential):
                return "只有非必要助手后台任务可以暂缓"
        elif kind == "automation":
            source = connection.execute(
                "SELECT action_type_v8, action_type FROM automation_runs WHERE run_id=?", (source_id,),
            ).fetchone()
            if source is None or origin != "assistant_automation" or bool(row["essential"]) is not True:
                return "自动化任务资源声明与可信来源不一致"
            action = str(source["action_type_v8"] or source["action_type"])
            floor = _trusted_resource_floor(action)
            if bool(row["may_defer"]):
                return "自动化执行不能声明为非必要后台任务"
        elif kind == "workflow":
            source = connection.execute(
                "SELECT source_kind FROM workflow_runs WHERE run_id=?", (source_id,),
            ).fetchone()
            if source is None:
                return "工作流资源声明缺少可信运行记录"
            expected_origin = "user" if source["source_kind"] == "manual" else "assistant_automation"
            if (origin != expected_origin or bool(row["essential"]) is not True
                    or bool(row["may_defer"])):
                return "工作流资源声明与可信触发来源不一致"
            floor = _trusted_resource_floor("workflow.run")
        elif kind == "maintenance":
            if job_type != "health.diagnostic_summary":
                return "后台任务不在本批审核过的只读维护清单中"
            if origin == "user":
                if (int(row["priority"]) != 0 or not bool(row["essential"])
                        or bool(row["may_defer"])):
                    return "用户主动请求的摘要必须保持 P0 且不能被后台策略暂缓"
            elif (origin != "assistant_background" or int(row["priority"]) != 2
                    or bool(row["essential"]) or not bool(row["may_defer"])):
                return "后台摘要的来源、优先级或暂缓声明不一致"
            floor = _trusted_resource_floor(job_type)
        else:
            return "未知任务来源类型"
        ranks = {"low": 0, "medium": 1, "high": 2}
        if any(ranks.get(str(row[name]), -1) < ranks[minimum]
               for name, minimum in zip(("cpu_load", "memory_load", "disk_io_load"), floor)):
            return "任务声明低于技能或操作的可信资源估算"
        return None

    @staticmethod
    def claim_job_tx(
        connection: sqlite3.Connection,
        source_kind: str,
        source_id: str,
        *,
        owner_id: str,
        max_sample_age_seconds: int = 30,
    ) -> Admission:
        """Claim the next eligible job only when this caller is the global head.

        The caller must hold BEGIN IMMEDIATE from before authorization validation
        through the domain's state transition. SQLite serializes separate service
        instances and processes at this commit point.
        """
        row = connection.execute(
            "SELECT * FROM coordination_jobs WHERE source_kind = ? AND source_id = ?",
            (source_kind, source_id),
        ).fetchone()
        if row is None:
            return Admission(False, "queue_entry_missing", "队列记录缺失，安全拒绝本次领取。", "unknown")
        if row["state"] != "queued":
            return Admission(False, "job_not_queued", "任务当前不在可领取队列中。", "unknown")
        settings = connection.execute(
            "SELECT * FROM coordination_settings WHERE singleton_id = 1"
        ).fetchone()
        if settings is None:
            return Admission(False, "coordinator_settings_missing", "协调器设置缺失，安全拒绝本次领取。", "unknown")
        coordinator_enabled = bool(settings["enabled"])
        now = _utc_now()

        # Expiration and invalid declarations are cleaned under the same
        # BEGIN IMMEDIATE transaction as the claim. A stale or corrupt queue
        # head must never block unrelated work until a GUI recheck happens.
        expiring = connection.execute(
            """SELECT * FROM coordination_jobs WHERE state='queued'
                 AND expires_at_utc IS NOT NULL AND expires_at_utc <= ?
               ORDER BY priority, queue_order""",
            (now,),
        ).fetchall()
        for expired in expiring:
            CoordinationService._expire_waiting_job_tx(connection, expired, now)

        row = connection.execute(
            "SELECT * FROM coordination_jobs WHERE source_kind = ? AND source_id = ?",
            (source_kind, source_id),
        ).fetchone()
        if row is None:
            return Admission(False, "queue_entry_missing", "队列记录缺失，安全拒绝本次领取。", "unknown")
        if row["state"] != "queued":
            if row["state"] == "expired":
                return Admission(False, "wait_condition_expired", "任务等待条件已失效，不会执行。", "unknown")
            if row["latest_decision"] == "needs_review":
                return Admission(False, "resource_declaration_invalid",
                                 str(row["wait_reason"] or "资源声明无效，任务已隔离等待人工核查。"), "unknown")
            return Admission(False, "job_not_queued", "任务当前不在可领取队列中。", "unknown")

        # Only declarations that can precede this request can block it. Any
        # invalid one is moved to a durable, non-claimable review state while
        # this writer transaction excludes other LocalStore instances.
        predecessors = connection.execute(
            """SELECT * FROM coordination_jobs WHERE state='queued'
                 AND (priority < ? OR (priority = ? AND queue_order <= ?))
               ORDER BY priority, queue_order""",
            (int(row["priority"]), int(row["priority"]), int(row["queue_order"])),
        ).fetchall()
        requested_declaration_error: str | None = None
        for predecessor in predecessors:
            try:
                declaration_error = CoordinationService._trusted_declaration_error_tx(connection, predecessor)
            except (TypeError, ValueError, OverflowError, KeyError, IndexError):
                declaration_error = "任务资源声明格式异常，无法安全核验"
            if declaration_error is None:
                continue
            explanation = f"任务资源声明无效，已隔离并转入人工核查：{declaration_error}"
            connection.execute(
                """UPDATE coordination_jobs SET state='needs_review', ended_at_utc=?, owner_id=NULL,
                       updated_at_utc=? WHERE queue_id=? AND state='queued'""",
                (now, now, int(predecessor["queue_id"])),
            )
            CoordinationService._decision_tx(
                connection, int(predecessor["queue_id"]), "needs_review",
                "resource_declaration_invalid", explanation, "unknown",
            )
            if (predecessor["source_kind"], predecessor["source_id"]) == (source_kind, source_id):
                requested_declaration_error = explanation

        if requested_declaration_error is not None:
            return Admission(False, "resource_declaration_invalid", requested_declaration_error, "unknown")
        row = connection.execute(
            "SELECT * FROM coordination_jobs WHERE source_kind=? AND source_id=?",
            (source_kind, source_id),
        ).fetchone()
        if row is None or row["state"] != "queued":
            return Admission(False, "job_not_queued", "任务在队列复核中已失效，未执行。", "unknown")
        if not coordinator_enabled and row["origin"] != "user":
            CoordinationService._decision_tx(
                connection, int(row["queue_id"]), "wait_disabled", "coordinator_disabled",
                "全局任务协调已停用，任务仍保留在本地队列。", "unknown",
            )
            return Admission(False, "coordinator_disabled", "全局任务协调已停用，任务仍保留在本地队列。", "unknown")

        snapshot = CoordinationService._snapshot_tx(connection, max_sample_age_seconds)
        CoordinationService._release_recovered_deferred_tx(connection, snapshot, max_sample_age_seconds)
        row = connection.execute(
            "SELECT * FROM coordination_jobs WHERE source_kind = ? AND source_id = ?",
            (source_kind, source_id),
        ).fetchone()
        if row is None or row["state"] != "queued":
            return Admission(False, "resource_deferred", "设备证据确认严重异常，任务已暂缓等待复核。", snapshot.state)

        highest = connection.execute(
            """SELECT source_kind, source_id, queue_id FROM coordination_jobs
               WHERE state = 'queued' ORDER BY priority ASC, queue_order ASC LIMIT 1"""
        ).fetchone()
        if highest is None or (highest["source_kind"], highest["source_id"]) != (source_kind, source_id):
            reason = "更高优先级或更早入队的任务正在等待。"
            CoordinationService._decision_tx(
                connection, int(row["queue_id"]), "wait_priority", "higher_priority_waiting",
                reason, snapshot.state,
            )
            return Admission(False, "higher_priority_waiting", reason, snapshot.state)

        high_resource = any(row[name] == "high" for name in ("cpu_load", "memory_load", "disk_io_load"))
        if (int(row["priority"]) == 2 and not bool(row["essential"]) and bool(row["may_defer"])
                and high_resource and snapshot.state == "severe"):
            reason = "有效设备证据确认严重异常；非必要高资源后台任务已暂缓。"
            connection.execute(
                "UPDATE coordination_jobs SET state = 'deferred', updated_at_utc = ? WHERE queue_id = ?",
                (now, row["queue_id"]),
            )
            CoordinationService._decision_tx(
                connection, int(row["queue_id"]), "deferred_resource", "confirmed_severe_device_state",
                reason, snapshot.state,
            )
            return Admission(False, "confirmed_severe_device_state", reason, snapshot.state)

        active_count = int(connection.execute(
            "SELECT COUNT(*) FROM coordination_jobs WHERE state IN ('claimed','running')"
        ).fetchone()[0])
        if active_count >= int(settings["max_active"]):
            reason = "本地任务并发名额已满，等待现有任务结束。"
            CoordinationService._decision_tx(
                connection, int(row["queue_id"]), "wait_capacity", "active_limit_reached", reason, snapshot.state,
            )
            return Admission(False, "active_limit_reached", reason, snapshot.state)
        if coordinator_enabled and row["origin"] == "assistant_background":
            background_count = int(connection.execute(
                """SELECT COUNT(*) FROM coordination_jobs
                   WHERE origin = 'assistant_background' AND state IN ('claimed','running')"""
            ).fetchone()[0])
            if background_count >= int(settings["max_background"]):
                reason = "助手后台任务并发名额已满，等待后台任务结束。"
                CoordinationService._decision_tx(
                    connection, int(row["queue_id"]), "wait_background_capacity",
                    "background_limit_reached", reason, snapshot.state,
                )
                return Admission(False, "background_limit_reached", reason, snapshot.state)

        connection.execute(
            """UPDATE coordination_jobs SET state = 'claimed', owner_id = ?, latest_decision = 'claimed',
                   ownership_generation = ownership_generation + 1,
                   attempt_count = attempt_count + 1,
                   wait_reason = NULL, updated_at_utc = ? WHERE queue_id = ? AND state = 'queued'""",
            (owner_id, now, row["queue_id"]),
        )
        connection.execute(
            """INSERT INTO coordination_decisions
               (queue_id, decision, reason_code, occurred_at_utc, details_json)
               VALUES (?, 'claimed', 'priority_and_resource_admitted', ?, ?)""",
            (row["queue_id"], now,
             _json({"priority": int(row["priority"]), "owner_id": owner_id,
                    "device_state": snapshot.state, "device_reason": snapshot.reason})),
        )
        return Admission(True, "claimed", "任务通过队列优先级、并发与资源准入检查。", snapshot.state)

    @staticmethod
    def _release_recovered_deferred_tx(
        connection: sqlite3.Connection, snapshot: DeviceHealthSnapshot, max_age: int,
    ) -> int:
        rows = connection.execute(
            "SELECT * FROM coordination_jobs WHERE state = 'deferred' AND priority = 2"
        ).fetchall()
        if not rows:
            return 0
        if snapshot.state != "normal" or not _two_normal_samples(connection, max_age):
            return 0
        now = _utc_now()
        released = 0
        settings = connection.execute(
            "SELECT queue_capacity FROM coordination_settings WHERE singleton_id = 1"
        ).fetchone()
        if settings is None:
            return 0
        queue_capacity = int(settings["queue_capacity"])
        for row in rows:
            if bool(row["essential"]) or not bool(row["may_defer"]):
                continue
            queued_count = int(connection.execute(
                """SELECT COUNT(*) FROM coordination_jobs
                   WHERE state IN ('queued','deferred','waiting_authorization','waiting_approval')
                     AND queue_id <> ?""", (row["queue_id"],),
            ).fetchone()[0])
            if queued_count >= queue_capacity:
                CoordinationService._decision_tx(
                    connection, int(row["queue_id"]), "wait_capacity", "queue_capacity_reached",
                    "设备状态已恢复，但队列容量已满；任务保留暂缓状态。", snapshot.state,
                )
                continue
            connection.execute(
                """UPDATE coordination_jobs SET state = 'queued', queue_order = ?, enqueued_at_utc = ?,
                       wait_reason = NULL, latest_decision = 'resource_recovered_requeued', updated_at_utc = ?
                   WHERE queue_id = ? AND state = 'deferred'""",
                (int(connection.execute("SELECT COALESCE(MAX(queue_order),0)+1 FROM coordination_jobs").fetchone()[0]),
                 now, now, row["queue_id"]),
            )
            connection.execute(
                """INSERT INTO coordination_decisions
                   (queue_id, decision, reason_code, occurred_at_utc, details_json)
                   VALUES (?, 'requeued', 'two_fresh_normal_samples', ?, '{}')""",
                (row["queue_id"], now),
            )
            released += 1
        return released

    def recheck_waiting(self) -> dict[str, int | str]:
        connection = self.store.connection
        now = _utc_now()
        with _immediate(connection):
            expiring = connection.execute(
                """SELECT * FROM coordination_jobs
                     WHERE state IN ('queued','deferred','waiting_authorization','waiting_approval')
                       AND expires_at_utc IS NOT NULL AND expires_at_utc <= ?
                     ORDER BY queue_order""",
                (now,),
            ).fetchall()
            for expired in expiring:
                self._expire_waiting_job_tx(connection, expired, now)
            snapshot = self._snapshot_tx(connection, self.max_sample_age)
            released = self._release_recovered_deferred_tx(connection, snapshot, self.max_sample_age)
            # Do not mark tasks complete when the sample is missing, stale, or malformed.
            if snapshot.state == "unknown":
                unknown_reason = f"设备状态未知，等待新鲜证据：{snapshot.reason}"
                connection.execute(
                    """UPDATE coordination_jobs SET wait_reason = ?, latest_decision = 'device_unknown', updated_at_utc = ?
                       WHERE state = 'deferred' AND priority = 2
                         AND (latest_decision <> 'device_unknown' OR wait_reason <> ?)""",
                    (unknown_reason, now, unknown_reason),
                )
            return {
                "device_state": snapshot.state, "reason": snapshot.reason,
                "released": released, "expired": len(expiring),
            }

    def set_enabled(self, enabled: bool) -> None:
        if type(enabled) is not bool:
            raise ValueError("协调器开关必须为布尔值")
        now = _utc_now()
        with _immediate(self.store.connection):
            self.store.connection.execute(
                "UPDATE coordination_settings SET enabled = ?, updated_at_utc = ? WHERE singleton_id = 1",
                (int(enabled), now),
            )
            self.store.connection.execute(
                """INSERT INTO coordination_decisions(queue_id, decision, reason_code, occurred_at_utc, details_json)
                   SELECT queue_id, ?, 'coordinator_setting_changed', ?, '{}' FROM coordination_jobs
                   WHERE state = 'queued'""",
                ("coordinator_enabled" if enabled else "coordinator_disabled", now),
            )

    def create_diagnostic_summary_job(self, *, expires_in_seconds: int = 86400) -> str:
        """Queue the user's explicitly requested summary as a P0 task."""
        if type(expires_in_seconds) is not int or not 60 <= expires_in_seconds <= 7 * 86400:
            raise ValueError("本地诊断任务等待时限必须为 60 秒到 7 天")
        job_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc)
        declaration = ResourceDeclaration(
            origin="user", priority=0, essential=True,
            cpu_load="medium", memory_load="low", disk_io_load="low",
            may_defer=False, safe_cancel=True, expiry_condition="task_not_started",
            expires_at_utc=(now + timedelta(seconds=expires_in_seconds)).isoformat(timespec="seconds"),
        )
        declaration.validate()
        self._enqueue_maintenance(job_id, "health.diagnostic_summary", declaration, now.isoformat(timespec="seconds"))
        return job_id

    def create_background_diagnostic_summary_job(self, *, expires_in_seconds: int = 86400) -> str:
        """Queue the reviewed read-only maintenance summary as deferrable P2 work."""
        if type(expires_in_seconds) is not int or not 60 <= expires_in_seconds <= 7 * 86400:
            raise ValueError("本地诊断任务等待时限必须为 60 秒到 7 天")
        job_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc)
        declaration = ResourceDeclaration(
            origin="assistant_background", priority=2, essential=False,
            cpu_load="medium", memory_load="low", disk_io_load="low",
            may_defer=True, safe_cancel=True, expiry_condition="task_not_started",
            expires_at_utc=(now + timedelta(seconds=expires_in_seconds)).isoformat(timespec="seconds"),
        )
        declaration.validate()
        self._enqueue_maintenance(job_id, "health.diagnostic_summary", declaration, now.isoformat(timespec="seconds"))
        return job_id

    def _enqueue_maintenance(
        self, job_id: str, job_type: str, declaration: ResourceDeclaration, created_at: str,
    ) -> None:
        declaration.validate()
        now = _utc_now()
        with _immediate(self.store.connection):
            settings = self.store.connection.execute(
                "SELECT queue_capacity FROM coordination_settings WHERE singleton_id = 1"
            ).fetchone()
            queued = int(self.store.connection.execute(
                "SELECT COUNT(*) FROM coordination_jobs WHERE state IN ('queued','deferred','waiting_authorization','waiting_approval')"
            ).fetchone()[0])
            reserve = P0_QUEUE_RESERVE if declaration.priority == 0 else 0
            if settings is None or queued >= int(settings["queue_capacity"]) + reserve:
                raise ValueError("本地任务队列已达到容量上限")
            order = int(self.store.connection.execute(
                "SELECT COALESCE(MAX(queue_order),0)+1 FROM coordination_jobs"
            ).fetchone()[0])
            self.store.connection.execute(
                """INSERT INTO coordination_jobs (
                       queue_order, source_kind, source_id, job_type, origin, priority, essential,
                       cpu_load, memory_load, disk_io_load, may_defer, safe_cancel, expiry_condition,
                       expires_at_utc, state, latest_decision, created_at_utc, enqueued_at_utc, updated_at_utc
                   ) VALUES (?, 'maintenance', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'queued', 'queued', ?, ?, ?)""",
                (order, job_id, job_type, declaration.origin, declaration.priority, int(declaration.essential),
                 declaration.cpu_load, declaration.memory_load, declaration.disk_io_load,
                 int(declaration.may_defer), int(declaration.safe_cancel), declaration.expiry_condition,
                 declaration.expires_at_utc, created_at, created_at, now),
            )
            self.store.connection.execute(
                """INSERT INTO coordination_decisions
                   (queue_id, decision, reason_code, occurred_at_utc, details_json)
                   SELECT queue_id, 'queued', 'maintenance_job_created', ?, '{"job_type":"health.diagnostic_summary"}'
                     FROM coordination_jobs WHERE source_kind = 'maintenance' AND source_id = ?""",
                (now, job_id),
            )

    def claim_maintenance_job(self, job_id: str, owner_id: str) -> Admission:
        with _immediate(self.store.connection):
            return self.claim_job_tx(
                self.store.connection, "maintenance", job_id, owner_id=owner_id,
                max_sample_age_seconds=self.max_sample_age,
            )

    def finish_maintenance_job(
        self, job_id: str, *, owner_id: str, ownership_generation: int, state: str,
        result: Mapping[str, Any] | None = None, reason_code: str | None = None,
    ) -> bool:
        if state not in {"completed", "failed", "cancelled", "unknown"}:
            raise ValueError("maintenance task result state is invalid")
        if type(ownership_generation) is not int or ownership_generation < 1:
            raise ValueError("maintenance execution generation is invalid")
        now = _utc_now()
        with _immediate(self.store.connection):
            row = self.store.connection.execute(
                "SELECT queue_id, state, owner_id, ownership_generation FROM coordination_jobs WHERE source_kind = 'maintenance' AND source_id = ?",
                (job_id,),
            ).fetchone()
            if (row is None or row["state"] not in {"claimed", "running"}
                    or row["owner_id"] != owner_id
                    or int(row["ownership_generation"]) != ownership_generation):
                if row is not None:
                    self.store.connection.execute(
                        """INSERT INTO coordination_decisions
                           (queue_id, decision, reason_code, occurred_at_utc, details_json)
                           VALUES (?, 'stale_owner_rejected', 'ownership_fence_mismatch', ?, ?)""",
                        (row["queue_id"], now,
                         _json({"provided_generation": ownership_generation,
                                "current_generation": int(row["ownership_generation"])})),
                    )
                return False
            cursor = self.store.connection.execute(
                """UPDATE coordination_jobs SET state = ?, ended_at_utc = ?, updated_at_utc = ?,
                       owner_id = NULL, latest_decision = ?, wait_reason = ?, result_json = ?
                   WHERE queue_id = ? AND owner_id = ? AND ownership_generation = ?
                     AND state IN ('claimed','running')""",
                (state, now, now, state, reason_code,
                 _json(dict(result or {})), row["queue_id"], owner_id, ownership_generation),
            )
            if cursor.rowcount != 1:
                return False
            self.store.connection.execute(
                """INSERT INTO coordination_decisions
                   (queue_id, decision, reason_code, occurred_at_utc, details_json)
                   VALUES (?, ?, ?, ?, ?)""",
                (row["queue_id"], state, reason_code or state, now, _json(dict(result or {}))),
            )
            return True

    def recover_abandoned_maintenance(self, *, max_attempts: int = 2) -> dict[str, int]:
        """Recover read-only summaries only while the application instance lock is held.

        A claimed/running summary has no external side effect. One bounded retry is
        allowed; after that its result is explicitly unknown for manual review.
        Owner identity is cleared transactionally, fencing any stale worker.
        """
        if type(max_attempts) is not int or not 1 <= max_attempts <= 3:
            raise ValueError("维护任务恢复次数必须在 1 到 3 次之间")
        recovered = unknown = 0
        now = _utc_now()
        connection = self.store.connection
        with _immediate(connection):
            rows = connection.execute(
                """SELECT * FROM coordination_jobs WHERE source_kind = 'maintenance'
                     AND state IN ('claimed','running') ORDER BY queue_order"""
            ).fetchall()
            for row in rows:
                queue_id = int(row["queue_id"])
                if int(row["attempt_count"]) < max_attempts:
                    order = int(connection.execute(
                        "SELECT COALESCE(MAX(queue_order),0)+1 FROM coordination_jobs"
                    ).fetchone()[0])
                    connection.execute(
                        """UPDATE coordination_jobs SET state = 'queued', owner_id = NULL,
                               queue_order = ?, enqueued_at_utc = ?, latest_decision = 'recovered_retry',
                               wait_reason = '只读摘要执行者异常退出；等待重新准入', updated_at_utc = ?
                           WHERE queue_id = ? AND state IN ('claimed','running')""",
                        (order, now, now, queue_id),
                    )
                    decision, reason = "recovered_retry", "read_only_summary_bounded_retry"
                    recovered += 1
                else:
                    connection.execute(
                        """UPDATE coordination_jobs SET state = 'unknown', owner_id = NULL,
                               ended_at_utc = ?, latest_decision = 'needs_manual_review',
                               wait_reason = '已达到只读任务恢复次数上限；结果待人工复核', updated_at_utc = ?
                           WHERE queue_id = ? AND state IN ('claimed','running')""",
                        (now, now, queue_id),
                    )
                    decision, reason = "needs_review", "maintenance_retry_limit_reached"
                    unknown += 1
                connection.execute(
                    """INSERT INTO coordination_decisions
                       (queue_id, decision, reason_code, occurred_at_utc, details_json)
                       VALUES (?, ?, ?, ?, ?)""",
                    (queue_id, decision, reason, now,
                     _json({"previous_owner_id": row["owner_id"], "attempt_count": int(row["attempt_count"])})),
                )
        return {"requeued": recovered, "unknown": unknown}

    def cancel_job(self, job_id: str) -> bool:
        now = _utc_now()
        with _immediate(self.store.connection):
            row = self.store.connection.execute(
                "SELECT * FROM coordination_jobs WHERE source_id = ?",
                (job_id,),
            ).fetchone()
            if row is None or row["state"] not in {
                "queued", "deferred", "waiting_authorization", "waiting_approval",
            }:
                return False
            source_kind = str(row["source_kind"])
            if source_kind == "task":
                task = self.store.connection.execute(
                    "SELECT * FROM tasks WHERE task_id = ?", (job_id,),
                ).fetchone()
                if (task is None or task["status"] not in {"pending", "awaiting_authorization", "deferred"}
                        or task["execution_attempted_at_utc"] is not None):
                    return False
                self.store.connection.execute(
                    """UPDATE tasks SET status = 'cancelled', authorization_decision = 'denied',
                           ended_at_utc = ?, failure_reason = NULL WHERE task_id = ?""",
                    (now, job_id),
                )
                self.store.connection.execute(
                    """INSERT INTO task_events(task_id,previous_status,status,event_name,occurred_at_utc,details_json)
                       VALUES (?,?,'cancelled','coordination_user_cancelled',?,'{}')""",
                    (job_id, task["status"], now),
                )
                self.store.connection.execute(
                    """UPDATE file_operation_plans SET state = 'cancelled', ended_at_utc = ?,
                           summary_json = '{"cancelled_by_user":true}' WHERE task_id = ? AND state IN ('awaiting_authorization','pending')""",
                    (now, job_id),
                )
                self.store.connection.execute(
                    """UPDATE file_operation_items SET state = 'not_attempted',
                           result_json = '{"reason":"cancelled_before_execution"}'
                       WHERE task_id = ? AND state = 'pending'""",
                    (job_id,),
                )
                self.store.connection.execute(
                    """UPDATE workspace_runs SET state = 'cancelled', cancellation_requested = 1,
                           ended_at_utc = ?, summary_json = '{"cancelled_by_user":true}'
                       WHERE task_id = ? AND state IN ('awaiting_authorization','pending')""",
                    (now, job_id),
                )
                self.store.connection.execute(
                    """UPDATE workspace_run_items SET state = 'not_attempted',
                           result_category = 'cancelled_before_execution', result_detail = '用户取消了尚未领取的任务。'
                       WHERE run_id = (SELECT run_id FROM workspace_runs WHERE task_id = ?)
                         AND state IN ('ready','blocked')""",
                    (job_id,),
                )
            elif source_kind == "workflow":
                run = self.store.connection.execute(
                    "SELECT state FROM workflow_runs WHERE run_id = ?", (job_id,),
                ).fetchone()
                if run is None or run["state"] not in {"queued", "awaiting_approval"}:
                    return False
                self.store.connection.execute(
                    "UPDATE workflow_approvals SET status = 'cancelled', decided_at_utc = ?, decided_by = 'user', decision_reason = 'coordination_cancelled' WHERE run_id = ? AND status = 'pending'",
                    (now, job_id),
                )
                self.store.connection.execute(
                    "UPDATE workflow_run_steps SET state = 'cancelled', ended_at_utc = ? WHERE run_id = ? AND state IN ('pending','claimed','awaiting_approval')",
                    (now, job_id),
                )
                self.store.connection.execute(
                    "UPDATE workflow_runs SET state = 'cancelled', cancel_requested = 1, ended_at_utc = ?, owner_worker_id = NULL WHERE run_id = ?",
                    (now, job_id),
                )
                self.store.connection.execute(
                    """INSERT INTO workflow_events(run_id,previous_state,state,event_name,occurred_at_utc,details_json)
                       VALUES (?,?,'cancelled','coordination_user_cancelled',?,'{}')""",
                    (job_id, run["state"], now),
                )
            elif source_kind == "automation":
                run = self.store.connection.execute(
                    "SELECT state FROM automation_runs WHERE run_id = ?", (job_id,),
                ).fetchone()
                if run is None or run["state"] != "queued":
                    return False
                self.store.connection.execute(
                    "UPDATE automation_runs SET state = 'cancelled', ended_at_utc = ?, failure_reason = 'user_cancelled_before_start' WHERE run_id = ?",
                    (now, job_id),
                )
                self.store.connection.execute(
                    """INSERT INTO automation_run_events(run_id,previous_state,state,event_name,occurred_at_utc,details_json)
                       VALUES (?,?,'cancelled','coordination_user_cancelled',?,'{}')""",
                    (job_id, run["state"], now),
                )
                self.store.connection.execute(
                    "UPDATE automation_activities SET acknowledged_at_utc = ? WHERE run_id = ?",
                    (now, job_id),
                )
            else:
                if row["state"] not in {"queued", "deferred"}:
                    return False
                self.store.connection.execute(
                    "UPDATE coordination_jobs SET state = 'cancelled', ended_at_utc = ?, wait_reason = '用户取消', updated_at_utc = ? WHERE queue_id = ?",
                    (now, now, row["queue_id"]),
                )
            self.store.connection.execute(
                """INSERT INTO coordination_decisions
                   (queue_id, decision, reason_code, occurred_at_utc, details_json)
                   VALUES (?, 'cancelled', 'user_cancelled_before_start', ?, '{}')""",
                (row["queue_id"], now),
            )
            return True

    def list_jobs(self, limit: int = 200) -> list[dict[str, Any]]:
        amount = max(1, min(int(limit), 1000))
        rows = self.store.connection.execute(
            """SELECT *,
                      CASE WHEN state IN ('queued','deferred','waiting_authorization','waiting_approval')
                                 AND julianday('now') - julianday(enqueued_at_utc) >= 0.25
                           THEN '等待超过 6 小时；请检查授权、状态或取消任务' ELSE NULL END AS long_wait_reason
                 FROM coordination_jobs
               ORDER BY CASE WHEN state IN ('queued','deferred','claimed','running') THEN 0 ELSE 1 END,
                        priority, queue_order ASC LIMIT ?""",
            (amount,),
        ).fetchall()
        return [dict(row) for row in rows]

    def decisions(self, job_id: int, limit: int = 50) -> list[dict[str, Any]]:
        rows = self.store.connection.execute(
            """SELECT d.* FROM coordination_decisions d JOIN coordination_jobs j USING(queue_id)
               WHERE j.source_id = ? ORDER BY d.decision_id DESC LIMIT ?""",
            (job_id, max(1, min(int(limit), 200))),
        ).fetchall()
        return [dict(row) for row in rows]

    def refresh_device_alert(self) -> dict[str, Any]:
        now_dt = datetime.now(timezone.utc)
        now = now_dt.isoformat(timespec="seconds")
        dedupe = "device:suspected_cpu_throttling"
        notify = False
        with _immediate(self.store.connection):
            snapshot = self._snapshot_tx(self.store.connection, self.max_sample_age)
            alert = self.store.connection.execute(
                "SELECT * FROM coordination_alerts WHERE dedupe_key = ?", (dedupe,),
            ).fetchone()
            if snapshot.state == "severe":
                evidence_id = str(snapshot.anomaly_event_id or snapshot.observed_at_utc or "unknown")
                if alert is None:
                    cursor = self.store.connection.execute(
                        """INSERT INTO coordination_alerts
                           (dedupe_key, category, title, state, first_seen_at_utc, last_seen_at_utc,
                            last_notified_at_utc, current_evidence_id, evidence_state, reason_code)
                           VALUES (?, 'device_health', '疑似持续异常降频', 'new', ?, ?, ?, ?, 'valid', 'confirmed_rule_evidence')""",
                        (dedupe, now, now, now, evidence_id),
                    )
                    alert_id = int(cursor.lastrowid)
                    notify = True
                    self.store.connection.execute(
                        """INSERT INTO coordination_alert_events
                           (alert_id, event_type, occurred_at_utc, reason_code, source_kind, source_id)
                           VALUES (?, 'created', ?, 'confirmed_rule_evidence', 'device_monitor', ?)""",
                        (alert_id, now, evidence_id),
                    )
                else:
                    alert_id = int(alert["alert_id"])
                    silence_until = _parse_utc(alert["silence_until_utc"])
                    silent = silence_until is not None and silence_until > now_dt
                    prior_state = str(alert["state"])
                    previous_evidence_id = alert["current_evidence_id"]
                    new_occurrence = (
                        prior_state == "resolved"
                        or (previous_evidence_id is not None and str(previous_evidence_id) != evidence_id)
                    )
                    expired_silence = silence_until is not None and silence_until <= now_dt
                    elapsed_notice = _age_seconds(alert["last_notified_at_utc"], now_dt)
                    cooldown_elapsed = elapsed_notice is None or elapsed_notice >= 300
                    notify = not silent and cooldown_elapsed and (
                        new_occurrence or prior_state in {"new", "ongoing", "unknown", "silenced"}
                    )
                    if silent:
                        state = "silenced"
                    elif new_occurrence:
                        state = "new"
                    elif prior_state == "new" and (_age_seconds(alert["first_seen_at_utc"], now_dt) or 0) >= 300:
                        state = "ongoing"
                    elif prior_state in {"unknown", "silenced"} or expired_silence:
                        state = "ongoing"
                    else:
                        state = prior_state
                    self.store.connection.execute(
                        """UPDATE coordination_alerts SET state = ?,
                               occurrence_count = occurrence_count + ?, last_seen_at_utc = ?,
                               current_evidence_id = ?, evidence_state = 'valid', reason_code = ?,
                               resolved_at_utc = NULL,
                               last_notified_at_utc = CASE WHEN ? THEN ? ELSE last_notified_at_utc END
                           WHERE alert_id = ?""",
                        (state, int(new_occurrence), now, evidence_id, "confirmed_rule_evidence",
                         int(notify), now, alert_id),
                    )
                    if previous_evidence_id != evidence_id:
                        self.store.connection.execute(
                            """INSERT INTO coordination_alert_events
                               (alert_id, event_type, occurred_at_utc, reason_code, source_kind, source_id)
                               VALUES (?, 'deduplicated', ?, 'confirmed_rule_evidence', 'device_monitor', ?)""",
                            (alert_id, now, evidence_id),
                        )
            elif alert is not None and alert["state"] != "resolved":
                if snapshot.state == "unknown":
                    if alert["state"] != "unknown":
                        self.store.connection.execute(
                            "UPDATE coordination_alerts SET state = 'unknown', evidence_state = 'unknown', reason_code = ? WHERE alert_id = ?",
                            ("device_evidence_unknown", alert["alert_id"]),
                        )
                        self.store.connection.execute(
                            """INSERT INTO coordination_alert_events
                               (alert_id, event_type, occurred_at_utc, reason_code, source_kind, source_id)
                               VALUES (?, 'unknown', ?, 'device_evidence_unknown', 'device_monitor', ?)""",
                            (alert["alert_id"], now, snapshot.reason[:80]),
                        )
                elif _two_normal_samples(self.store.connection, self.max_sample_age):
                    self.store.connection.execute(
                        """UPDATE coordination_alerts SET state = 'resolved', evidence_state = 'valid',
                               resolved_at_utc = ?, reason_code = 'two_fresh_normal_samples'
                           WHERE alert_id = ?""",
                        (now, alert["alert_id"]),
                    )
                    self.store.connection.execute(
                        """INSERT INTO coordination_alert_events
                           (alert_id, event_type, occurred_at_utc, reason_code, source_kind, source_id)
                           VALUES (?, 'resolved', ?, 'two_fresh_normal_samples', 'device_monitor', ?)""",
                        (alert["alert_id"], now, str(snapshot.observed_at_utc or "unknown")),
                    )
                    notify = True
            result = self.store.connection.execute(
                "SELECT * FROM coordination_alerts WHERE dedupe_key = ?", (dedupe,),
            ).fetchone()
        return {"snapshot": snapshot, "alert": dict(result) if result else None, "notify": notify}

    def acknowledge_alert(self, alert_id: int) -> None:
        now = _utc_now()
        with _immediate(self.store.connection):
            row = self.store.connection.execute("SELECT state FROM coordination_alerts WHERE alert_id = ?", (alert_id,)).fetchone()
            if row is None or row["state"] == "resolved":
                raise ValueError("告警不存在或已解除")
            self.store.connection.execute(
                "UPDATE coordination_alerts SET state = 'acknowledged', acknowledged_at_utc = ? WHERE alert_id = ?",
                (now, alert_id),
            )
            self._alert_event(alert_id, "acknowledged", "user_acknowledged", "user", str(alert_id), now)

    def silence_alert(self, alert_id: int, seconds: int) -> None:
        if type(seconds) is not int or not 60 <= seconds <= 7 * 86400:
            raise ValueError("告警静默时长必须为 60 秒到 7 天")
        now_dt = datetime.now(timezone.utc)
        now = now_dt.isoformat(timespec="seconds")
        until = (now_dt + timedelta(seconds=seconds)).isoformat(timespec="seconds")
        with _immediate(self.store.connection):
            row = self.store.connection.execute("SELECT state FROM coordination_alerts WHERE alert_id = ?", (alert_id,)).fetchone()
            if row is None or row["state"] == "resolved":
                raise ValueError("告警不存在或已解除")
            self.store.connection.execute(
                "UPDATE coordination_alerts SET state = 'silenced', silence_until_utc = ? WHERE alert_id = ?",
                (until, alert_id),
            )
            self._alert_event(alert_id, "silenced", "user_silenced_temporarily", "user", str(alert_id), now)

    def list_alerts(self, limit: int = 100) -> list[dict[str, Any]]:
        rows = self.store.connection.execute(
            "SELECT * FROM coordination_alerts ORDER BY last_seen_at_utc DESC, alert_id DESC LIMIT ?",
            (max(1, min(int(limit), 500)),),
        ).fetchall()
        return [dict(row) for row in rows]

    def _alert_event(
        self, alert_id: int, event: str, reason: str, source_kind: str, source_id: str, now: str,
    ) -> None:
        self.store.connection.execute(
            """INSERT INTO coordination_alert_events
               (alert_id, event_type, occurred_at_utc, reason_code, source_kind, source_id)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (alert_id, event, now, reason, source_kind, source_id),
        )


def execute_diagnostic_summary_job(
    database_path: str | Path, job_id: str, sample_interval_seconds: int = 10,
) -> dict[str, Any]:
    """Execute one real local read-only history summary and persist only its category."""
    from .trends import TrendAnalyzer

    store = LocalStore(Path(database_path))
    worker_id = uuid.uuid4().hex
    try:
        service = CoordinationService(store, sample_interval_seconds=sample_interval_seconds)
        with _immediate(store.connection):
            admission = service.claim_job_tx(
                store.connection, "maintenance", job_id, owner_id=worker_id,
                max_sample_age_seconds=service.max_sample_age,
            )
            if not admission.admitted:
                return {"state": "waiting", "reason_code": admission.reason_code,
                        "wait_reason": admission.explanation}
            cursor = store.connection.execute(
                "UPDATE coordination_jobs SET state = 'running', started_at_utc = ? WHERE source_kind = 'maintenance' AND source_id = ? AND state = 'claimed' AND owner_id = ?",
                (_utc_now(), job_id, worker_id),
            )
            if cursor.rowcount != 1:
                return {"state": "waiting", "reason_code": "ownership_lost",
                        "wait_reason": "任务执行所有权已变化，摘要未开始。"}
            generation_row = store.connection.execute(
                "SELECT ownership_generation FROM coordination_jobs WHERE source_kind='maintenance' AND source_id=? AND owner_id=?",
                (job_id, worker_id),
            ).fetchone()
            if generation_row is None:
                return {"state": "waiting", "reason_code": "ownership_lost",
                        "wait_reason": "无法确认摘要任务所有权代次；任务未开始。"}
            generation = int(generation_row["ownership_generation"])
        try:
            summary = TrendAnalyzer(store, sample_interval_seconds).format_text()
        except Exception:
            persisted = service.finish_maintenance_job(
                job_id, owner_id=worker_id, ownership_generation=generation,
                state="failed", reason_code="summary_generation_failed",
            )
            if not persisted:
                return {"state": "unknown", "reason_code": "ownership_lost",
                        "wait_reason": "生成异常后执行者已失去所有权；当前任务状态待复核。"}
            return {"state": "failed", "reason_code": "summary_generation_failed"}
        persisted = service.finish_maintenance_job(
            job_id, owner_id=worker_id, ownership_generation=generation, state="completed",
            result={"summary_generated": True, "offline": True},
        )
        if not persisted:
            return {"state": "unknown", "reason_code": "ownership_lost",
                    "wait_reason": "摘要已生成，但当前执行者已失去所有权；结果待队列复核。"}
        return {"state": "completed", "summary": summary}
    finally:
        store.close()


def _trusted_resource_floor(
    job_type: str, *, high_resource: bool = False,
) -> tuple[str, str, str]:
    floors = {
        "app.launch": ("low", "low", "low"),
        "file.search": ("medium", "low", "low"),
        "file.rename": ("medium", "low", "medium"),
        "workspace.launch": ("medium", "low", "low"),
        "filesystem.open_directory": ("low", "low", "low"),
        "clipboard.transform_text": ("low", "low", "low"),
        "automation.rule": ("low", "low", "low"),
        "notification": ("low", "low", "low"),
        "record_event": ("low", "low", "low"),
        "workspace_confirmation": ("low", "low", "low"),
        "start_workflow": ("medium", "low", "low"),
        "diagnostic_summary": ("medium", "low", "low"),
        "health.diagnostic_summary": ("medium", "low", "low"),
        "workflow.run": ("medium", "low", "low"),
    }
    floor = floors.get(job_type, ("low", "low", "low"))
    if not high_resource:
        return floor
    rank = {"low": 0, "medium": 1, "high": 2}
    return tuple(
        "high" if index < 2 else value
        for index, value in enumerate(floor)
    )  # type: ignore[return-value]


def _two_normal_samples(connection: sqlite3.Connection, max_age_seconds: int) -> bool:
    rows = connection.execute(
        "SELECT collected_at_utc, cpu_percent, cpu_frequency_ghz, power_state FROM samples ORDER BY collected_at_utc DESC, id DESC LIMIT 2"
    ).fetchall()
    if len(rows) < 2:
        return False
    now = datetime.now(timezone.utc)
    parsed: list[datetime] = []
    for row in rows:
        try:
            stamp = datetime.fromisoformat(str(row["collected_at_utc"])).astimezone(timezone.utc)
            cpu = float(row["cpu_percent"])
            frequency = float(row["cpu_frequency_ghz"])
        except (TypeError, ValueError, OverflowError):
            return False
        age = (now - stamp).total_seconds()
        if age < 0 or age > max_age_seconds or not (0 <= cpu <= 100 and 0.1 <= frequency <= 10):
            return False
        if row["power_state"] not in {"plugged_in", "unplugged"}:
            return False
        if row["power_state"] == "plugged_in" and cpu >= 10 and frequency <= 0.60:
            return False
        parsed.append(stamp)
    return parsed[0] > parsed[1]


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _parse_utc(value: Any) -> datetime | None:
    if value is None:
        return None
    try:
        return datetime.fromisoformat(str(value)).astimezone(timezone.utc)
    except (TypeError, ValueError):
        return None


def _age_seconds(value: Any, now: datetime) -> float | None:
    stamp = _parse_utc(value)
    return None if stamp is None else max(0.0, (now - stamp).total_seconds())


def _json(value: Mapping[str, Any]) -> str:
    return json.dumps(dict(value), ensure_ascii=False, sort_keys=True)
