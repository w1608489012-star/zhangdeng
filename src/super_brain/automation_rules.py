"""Versioned offline automation rules with durable scheduling and safe recovery."""

from __future__ import annotations

import json
import math
import queue
import sqlite3
import threading
import time
import uuid
from contextlib import contextmanager
from datetime import date, datetime, time as wall_time, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Mapping

from .config import MonitorConfig
from .coordination import CoordinationService
from .models import Sample
from .skills import SkillRegistry
from .storage import LocalStore
from .tasking import TaskService
from .trends import TrendAnalyzer
from .worker_lock import WorkerFileLock

RULE_SKILL_ID = "automation.rules"
RUN_GRACE_SECONDS = 20
DEVICE_FRESHNESS_MULTIPLIER = 3
DEVICE_CLOCK_FUTURE_TOLERANCE_SECONDS = 5
ACTIVE_RUN_STATES = ("queued", "claimed", "running", "awaiting_confirmation")
TERMINAL_RUN_STATES = ("completed", "failed", "cancelled", "skipped", "missed", "unknown")


class RuleValidationError(ValueError):
    pass


class RuleAuthorizationError(PermissionError):
    pass


@contextmanager
def _immediate(connection: sqlite3.Connection):
    if connection.in_transaction:
        raise RuntimeError("自动化事务不能嵌套到其他数据库事务中")
    connection.execute("BEGIN IMMEDIATE")
    try:
        yield
        connection.commit()
    except BaseException:
        connection.rollback()
        raise


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _utc_iso(epoch: float | None = None) -> str:
    instant = datetime.now(timezone.utc) if epoch is None else datetime.fromtimestamp(epoch, timezone.utc)
    return instant.isoformat(timespec="seconds")


def _parse_utc(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        raise ValueError("时间必须带有时区")
    return parsed.astimezone(timezone.utc)


def _bounded_text(value: Any, label: str, maximum: int, *, empty: bool = False) -> str:
    if not isinstance(value, str):
        raise RuleValidationError(f"{label}必须是文本")
    result = value.strip()
    if (not result and not empty) or len(result) > maximum or "\x00" in result:
        raise RuleValidationError(f"{label}不能为空且不能超过 {maximum} 个字符")
    return result


def _local_epoch(when: datetime) -> float | None:
    """Convert a naive local wall time using the OS timezone, rejecting DST gaps."""
    if when.tzinfo is not None:
        raise ValueError("本机日程时间必须是无时区本地时间")
    parts = (when.year, when.month, when.day, when.hour, when.minute, 0, -1, -1, -1)
    try:
        epoch = time.mktime(parts)
        roundtrip = datetime.fromtimestamp(epoch)
    except (OverflowError, OSError, ValueError):
        return None
    # mktime normalizes a nonexistent spring-forward time. Do not silently fire
    # at a different wall time; persist that occurrence as skipped instead.
    if roundtrip.replace(second=0, microsecond=0) != when.replace(second=0, microsecond=0):
        return None
    return epoch


def _local_wakeup_epoch(when: datetime) -> float | None:
    """Choose a wake time at/after a wall-clock occurrence, even inside a DST gap."""
    valid = _local_epoch(when)
    if valid is not None:
        return valid
    if when.tzinfo is not None:
        return None
    parts = (when.year, when.month, when.day, when.hour, when.minute, 0, -1, -1, -1)
    try:
        normalized = time.mktime(parts)
        normalized_local = datetime.fromtimestamp(normalized)
    except (OverflowError, OSError, ValueError):
        return None
    if normalized_local.replace(second=0, microsecond=0) <= when.replace(second=0, microsecond=0):
        end_of_day = datetime.combine(when.date(), wall_time(23, 59))
        return _local_epoch(end_of_day)
    return normalized


def local_timezone_label() -> str:
    try:
        return time.tzname[time.localtime().tm_isdst > 0]
    except (IndexError, OSError, ValueError):
        return "本机时区"


def _parse_schedule_date_time(trigger: Mapping[str, Any]) -> tuple[date, wall_time] | None:
    kind = trigger.get("schedule_kind")
    if kind == "once":
        parsed = datetime.strptime(str(trigger["local_datetime"]), "%Y-%m-%dT%H:%M")
        return parsed.date(), parsed.time()
    parsed_time = datetime.strptime(str(trigger["local_time"]), "%H:%M").time()
    return None, parsed_time


def validate_definition(definition: Mapping[str, Any], store: LocalStore) -> dict[str, Any]:
    """Validate a small, closed JSON vocabulary. No code or command fields exist."""
    if not isinstance(definition, Mapping) or set(definition) != {"trigger", "action", "concurrency"}:
        raise RuleValidationError("规则必须只包含 trigger、action 和 concurrency 三部分")
    trigger = definition["trigger"]
    action = definition["action"]
    concurrency = definition["concurrency"]
    if not isinstance(trigger, Mapping) or not isinstance(action, Mapping) or not isinstance(concurrency, Mapping):
        raise RuleValidationError("触发器、动作与并发策略必须是结构化对象")

    trigger_type = trigger.get("type")
    normalized_trigger: dict[str, Any]
    if trigger_type == "manual":
        if set(trigger) != {"type"}:
            raise RuleValidationError("手动触发器不接受额外字段")
        normalized_trigger = {"type": "manual"}
    elif trigger_type == "schedule":
        kind = trigger.get("schedule_kind")
        if trigger.get("timezone", "local") != "local":
            raise RuleValidationError("本批仅支持随操作系统变化的本机时区")
        if kind == "once":
            if set(trigger) != {"type", "schedule_kind", "local_datetime", "timezone"}:
                raise RuleValidationError("一次性日程字段无效")
            try:
                parsed = datetime.strptime(str(trigger["local_datetime"]), "%Y-%m-%dT%H:%M")
            except (KeyError, ValueError, TypeError) as exc:
                raise RuleValidationError("一次性日程应使用 YYYY-MM-DDTHH:MM 本地时间") from exc
            if parsed.strftime("%Y-%m-%dT%H:%M") != trigger["local_datetime"]:
                raise RuleValidationError("一次性日程时间格式无效")
            normalized_trigger = {
                "type": "schedule", "schedule_kind": "once",
                "local_datetime": parsed.strftime("%Y-%m-%dT%H:%M"), "timezone": "local",
            }
        elif kind in {"daily", "weekly"}:
            expected = {"type", "schedule_kind", "local_time", "timezone"}
            if kind == "weekly":
                expected.add("weekdays")
            if set(trigger) != expected:
                raise RuleValidationError("重复日程字段无效")
            try:
                local_time = datetime.strptime(str(trigger["local_time"]), "%H:%M").strftime("%H:%M")
            except (KeyError, ValueError, TypeError) as exc:
                raise RuleValidationError("日程时间应使用 24 小时制 HH:MM") from exc
            normalized_trigger = {
                "type": "schedule", "schedule_kind": kind,
                "local_time": local_time, "timezone": "local",
            }
            if kind == "weekly":
                weekdays = trigger.get("weekdays")
                if (not isinstance(weekdays, (list, tuple)) or not weekdays
                        or any(type(day) is not int or not 0 <= day <= 6 for day in weekdays)):
                    raise RuleValidationError("每周日期必须是 0 至 6 的非空列表（周一为 0）")
                normalized_trigger["weekdays"] = sorted(set(weekdays))
        else:
            raise RuleValidationError("不支持的时间触发类型")
    elif trigger_type == "device_event":
        if set(trigger) != {"type", "event"} or trigger.get("event") not in {
            "severe_anomaly_started", "severe_anomaly_ended", "power_changed",
        }:
            raise RuleValidationError("设备事件必须是持续异常开始、异常解除或已知供电状态变化")
        normalized_trigger = {"type": "device_event", "event": str(trigger["event"])}
    else:
        raise RuleValidationError("不支持的触发器类型")

    action_type = action.get("type")
    if action_type in {"notification", "record_event"}:
        expected = {"type", "title", "message" if action_type == "notification" else "note"}
        if set(action) != expected:
            raise RuleValidationError("提醒 / 记录动作字段无效")
        normalized_action = {"type": action_type, "title": _bounded_text(action.get("title"), "标题", 100)}
        field = "message" if action_type == "notification" else "note"
        normalized_action[field] = _bounded_text(action.get(field), "内容", 1000)
    elif action_type == "diagnostic_summary":
        if set(action) != {"type"}:
            raise RuleValidationError("诊断摘要动作不接受额外字段")
        normalized_action = {"type": "diagnostic_summary"}
    elif action_type == "workspace_confirmation":
        if set(action) != {"type", "workspace_id"}:
            raise RuleValidationError("工作空间确认动作字段无效")
        workspace_id = _bounded_text(action.get("workspace_id"), "工作空间编号", 80)
        workspace = store.workspace(workspace_id)
        if workspace is None or not bool(workspace["enabled"]):
            raise RuleValidationError("目标工作空间不存在或已停用")
        normalized_action = {"type": "workspace_confirmation", "workspace_id": workspace_id}
    elif action_type == "start_workflow":
        if set(action) != {"type", "workflow_id", "workflow_version"}:
            raise RuleValidationError("工作流启动动作必须包含工作流编号和定义版本")
        workflow_id = _bounded_text(action.get("workflow_id"), "工作流编号", 80)
        version = action.get("workflow_version")
        if type(version) is not int or version < 1:
            raise RuleValidationError("工作流版本必须是正整数")
        workflow = store.connection.execute(
            "SELECT * FROM workflows WHERE workflow_id = ? AND deleted_at_utc IS NULL", (workflow_id,),
        ).fetchone()
        if (workflow is None or not bool(workflow["enabled"])
                or int(workflow["version"]) != version or workflow["authorized_version"] != version):
            raise RuleValidationError("自动化规则只能引用已启用且版本已确认的工作流")
        normalized_action = {
            "type": "start_workflow", "workflow_id": workflow_id, "workflow_version": version,
        }
    else:
        raise RuleValidationError("动作必须是本地提醒、记录、只读诊断摘要或工作空间待确认请求")

    if set(concurrency) != {"policy", "cooldown_seconds"}:
        raise RuleValidationError("并发策略字段无效")
    policy = concurrency.get("policy")
    cooldown = concurrency.get("cooldown_seconds")
    if policy not in {"skip", "queue_one"}:
        raise RuleValidationError("并发策略必须为 skip 或 queue_one")
    if type(cooldown) is not int or not 0 <= cooldown <= 86400:
        raise RuleValidationError("冷却时间必须是 0 至 86400 秒的整数")
    return {
        "trigger": normalized_trigger,
        "action": normalized_action,
        "concurrency": {"policy": policy, "cooldown_seconds": cooldown},
    }


def _rule_dict(row: sqlite3.Row) -> dict[str, Any]:
    result = dict(row)
    if result.get("action_type_v8"):
        result["action_type"] = result["action_type_v8"]
    try:
        result["definition"] = json.loads(str(result["definition_json"]))
        result["definition_error"] = None
    except (TypeError, ValueError, json.JSONDecodeError):
        result["definition"] = {}
        result["definition_error"] = "definition_json_invalid"
    try:
        result["authorization_scope"] = (
            json.loads(str(result["authorization_scope_json"]))
            if result["authorization_scope_json"] else None
        )
    except (TypeError, ValueError, json.JSONDecodeError):
        result["authorization_scope"] = None
        result["definition_error"] = "authorization_scope_invalid"
    return result


class AutomationRuleService:
    """Rule configuration, two-level authorization and durable run transitions."""

    def __init__(
        self, store: LocalStore, tasks: TaskService | None = None,
        config: MonitorConfig | None = None,
    ) -> None:
        self.store = store
        self.tasks = tasks or TaskService(store, (config or MonitorConfig()).sample_interval_seconds)
        self.config = config or MonitorConfig(sample_interval_seconds=self.tasks.sample_interval_seconds)
        self.registry = SkillRegistry(store)
        self._worker_lock = WorkerFileLock(self.database_path)
        self._owned_run_ids: set[str] = set()

    @property
    def database_path(self) -> Path:
        return self.store.database_path

    def _release_owned_run(self, run_id: str) -> None:
        self._owned_run_ids.discard(run_id)
        if not self._owned_run_ids:
            self._worker_lock.release()

    def _prune_owned_run_ids(self) -> None:
        """Drop runs another service has already made terminal or reassigned."""
        try:
            for run_id in tuple(self._owned_run_ids):
                row = self.store.connection.execute(
                    "SELECT state FROM automation_runs WHERE run_id = ?", (run_id,),
                ).fetchone()
                if (row is None or row["state"] not in {"claimed", "running"}
                        or _run_worker_id_tx(self.store.connection, run_id) != self._worker_lock.worker_id):
                    self._owned_run_ids.discard(run_id)
        except sqlite3.Error:
            # Keep the process lock if ownership cannot be verified.
            return
        if not self._owned_run_ids:
            self._worker_lock.release()

    def release_worker_after_shutdown(self) -> None:
        """Release this worker's process locks after its runtime has stopped."""
        self._owned_run_ids.clear()
        self._worker_lock.release()

    def global_enabled(self) -> bool:
        row = self.store.connection.execute(
            "SELECT enabled FROM automation_settings WHERE singleton_id = 1"
        ).fetchone()
        return bool(row and row["enabled"])

    def set_global_enabled(self, enabled: bool, *, user_confirmed: bool) -> None:
        if type(enabled) is not bool or not user_confirmed:
            raise RuleAuthorizationError("自动化总开关变更需要用户明确确认")
        timestamp = _utc_iso()
        with _immediate(self.store.connection):
            self.store.connection.execute(
                "UPDATE automation_settings SET enabled = ?, updated_at_utc = ? WHERE singleton_id = 1",
                (int(enabled), timestamp),
            )
            if not enabled:
                rows = self.store.connection.execute(
                    "SELECT run_id, state FROM automation_runs "
                    "WHERE state IN ('queued', 'claimed', 'awaiting_confirmation')"
                ).fetchall()
                for row in rows:
                    target_state = "cancelled" if row["state"] == "awaiting_confirmation" else "skipped"
                    _transition_run_tx(
                        self.store.connection, str(row["run_id"]), target_state,
                        "automation_globally_disabled", {"reason": "automation_disabled"},
                        ended_at_utc=timestamp,
                    )
                    if row["state"] == "awaiting_confirmation":
                        self.store.connection.execute(
                            "UPDATE automation_activities SET acknowledged_at_utc = ? WHERE run_id = ?",
                            (timestamp, row["run_id"]),
                        )
                self.store.connection.execute(
                    """INSERT INTO automation_rule_audit
                       (rule_id, rule_version, event_name, occurred_at_utc, details_json)
                       VALUES ('system', 1, ?, ?, '{}')""",
                    ("automation_enabled" if enabled else "automation_disabled", timestamp),
                )

    def create_rule(self, name: str, description: str, definition: Mapping[str, Any]) -> str:
        name = _bounded_text(name, "规则名称", 100)
        description = _bounded_text(description, "规则说明", 500, empty=True)
        normalized = validate_definition(definition, self.store)
        timestamp = _utc_iso()
        rule_id = str(uuid.uuid4())
        trigger = normalized["trigger"]
        action = normalized["action"]
        concurrency = normalized["concurrency"]
        stored_action_type = _legacy_action_type(str(action["type"]))
        with _immediate(self.store.connection):
            self._require_rule_skill_enabled()
            # Revalidate target existence while holding the same SQLite writer
            # reservation that stores the rule definition.
            normalized = validate_definition(normalized, self.store)
            self.store.connection.execute(
                """INSERT INTO automation_rules
                   (rule_id, name, description, definition_json, trigger_type, action_type,
                    concurrency_policy, cooldown_seconds, version, enabled, created_at_utc, updated_at_utc,
                    action_type_v8)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, 0, ?, ?, ?)""",
                (rule_id, name, description, _json(normalized), trigger["type"], stored_action_type,
                 concurrency["policy"], concurrency["cooldown_seconds"], timestamp, timestamp, action["type"]),
            )
            if trigger["type"] == "schedule":
                self.store.connection.execute(
                    "INSERT INTO automation_schedule_state(rule_id, updated_at_utc) VALUES (?, ?)",
                    (rule_id, timestamp),
                )
            _audit_rule_tx(self.store.connection, rule_id, 1, "rule_created", action["type"], None, timestamp)
        return rule_id

    def update_rule(
        self, rule_id: str, expected_version: int, name: str, description: str,
        definition: Mapping[str, Any],
    ) -> int:
        name = _bounded_text(name, "规则名称", 100)
        description = _bounded_text(description, "规则说明", 500, empty=True)
        timestamp = _utc_iso()
        with _immediate(self.store.connection):
            row = self.store.connection.execute(
                "SELECT * FROM automation_rules WHERE rule_id = ? AND deleted_at_utc IS NULL", (rule_id,),
            ).fetchone()
            if row is None or int(row["version"]) != expected_version:
                raise RuleAuthorizationError("规则已删除或版本已变化；旧审批不能用于新版本")
            normalized = validate_definition(definition, self.store)
            action = normalized["action"]
            concurrency = normalized["concurrency"]
            version = expected_version + 1
            stored_action_type = _legacy_action_type(str(action["type"]))
            self.store.connection.execute(
                """UPDATE automation_rules SET name = ?, description = ?, definition_json = ?,
                       trigger_type = ?, action_type = ?, action_type_v8 = ?, concurrency_policy = ?, cooldown_seconds = ?,
                       version = ?, enabled = 0, authorized_version = NULL, authorization_scope_json = NULL,
                       enabled_at_utc = NULL, updated_at_utc = ?
                   WHERE rule_id = ? AND version = ?""",
                (name, description, _json(normalized), normalized["trigger"]["type"], stored_action_type,
                 action["type"],
                 concurrency["policy"], concurrency["cooldown_seconds"], version, timestamp,
                 rule_id, expected_version),
            )
            self.store.connection.execute(
                """INSERT INTO automation_schedule_state(rule_id, last_occurrence_key, last_due_at_utc, updated_at_utc)
                   VALUES (?, NULL, NULL, ?)
                   ON CONFLICT(rule_id) DO UPDATE SET last_occurrence_key = NULL,
                       last_due_at_utc = NULL, updated_at_utc = excluded.updated_at_utc""",
                (rule_id, timestamp),
            )
            self._invalidate_unstarted_runs_tx(rule_id, expected_version, "rule_version_changed")
            _audit_rule_tx(self.store.connection, rule_id, version, "rule_updated_approval_invalidated",
                           action["type"], None, timestamp)
        return version

    def set_rule_enabled(
        self, rule_id: str, enabled: bool, expected_version: int, *, user_confirmed: bool,
    ) -> None:
        if type(enabled) is not bool or not user_confirmed:
            raise RuleAuthorizationError("规则授权变更需要用户明确确认")
        timestamp = _utc_iso()
        with _immediate(self.store.connection):
            row = self.store.connection.execute(
                "SELECT * FROM automation_rules WHERE rule_id = ? AND deleted_at_utc IS NULL", (rule_id,),
            ).fetchone()
            if row is None or int(row["version"]) != expected_version:
                raise RuleAuthorizationError("规则版本已变化；请重新查看授权范围")
            if enabled:
                if not self.global_enabled():
                    raise RuleAuthorizationError("自动化总开关已关闭")
                self._require_rule_skill_enabled()
                definition = validate_definition(json.loads(str(row["definition_json"])), self.store)
                scope = _authorization_scope(definition["action"])
                self.store.connection.execute(
                    """UPDATE automation_rules SET enabled = 1, authorized_version = ?,
                           authorization_scope_json = ?, enabled_at_utc = ?, updated_at_utc = ?
                       WHERE rule_id = ? AND version = ?""",
                    (expected_version, _json(scope), timestamp, timestamp, rule_id, expected_version),
                )
                self.store.connection.execute(
                    """INSERT INTO automation_schedule_state(rule_id, last_occurrence_key, last_due_at_utc, updated_at_utc)
                       VALUES (?, NULL, NULL, ?)
                       ON CONFLICT(rule_id) DO UPDATE SET last_occurrence_key = NULL,
                           last_due_at_utc = NULL, updated_at_utc = excluded.updated_at_utc""",
                    (rule_id, timestamp),
                )
                event = "rule_enabled_authorized"
            else:
                self.store.connection.execute(
                    """UPDATE automation_rules SET enabled = 0, authorized_version = NULL,
                           authorization_scope_json = NULL, updated_at_utc = ?
                       WHERE rule_id = ? AND version = ?""",
                    (timestamp, rule_id, expected_version),
                )
                self._invalidate_unstarted_runs_tx(rule_id, expected_version, "rule_disabled")
                scope = None
                event = "rule_disabled_authorization_revoked"
            _audit_rule_tx(
                self.store.connection, rule_id, expected_version, event, _action_type_from_row(row),
                _json(scope) if scope is not None else None, timestamp,
            )

    def delete_rule(self, rule_id: str, expected_version: int, *, user_confirmed: bool) -> None:
        if not user_confirmed:
            raise RuleAuthorizationError("删除自动化规则需要用户确认")
        timestamp = _utc_iso()
        with _immediate(self.store.connection):
            row = self.store.connection.execute(
                "SELECT * FROM automation_rules WHERE rule_id = ? AND deleted_at_utc IS NULL", (rule_id,),
            ).fetchone()
            if row is None or int(row["version"]) != expected_version:
                raise RuleAuthorizationError("规则已删除或版本已变化")
            self.store.connection.execute(
                """UPDATE automation_rules SET deleted_at_utc = ?, enabled = 0,
                       authorized_version = NULL, authorization_scope_json = NULL,
                       version = version + 1, updated_at_utc = ? WHERE rule_id = ?""",
                (timestamp, timestamp, rule_id),
            )
            self._invalidate_unstarted_runs_tx(rule_id, expected_version, "rule_deleted")
            _audit_rule_tx(self.store.connection, rule_id, expected_version + 1,
                           "rule_deleted_history_retained", _action_type_from_row(row), None, timestamp)

    def get_rule(self, rule_id: str) -> dict[str, Any] | None:
        row = self.store.connection.execute(
            "SELECT * FROM automation_rules WHERE rule_id = ? AND deleted_at_utc IS NULL", (rule_id,),
        ).fetchone()
        return _rule_dict(row) if row else None

    def list_rules(self, *, include_deleted: bool = False) -> list[dict[str, Any]]:
        sql = "SELECT * FROM automation_rules"
        if not include_deleted:
            sql += " WHERE deleted_at_utc IS NULL"
        sql += " ORDER BY name COLLATE NOCASE, rule_id"
        return [_rule_dict(row) for row in self.store.connection.execute(sql).fetchall()]

    def list_runs(self, rule_id: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        limit = max(1, min(int(limit), 500))
        if rule_id is None:
            rows = self.store.connection.execute(
                "SELECT * FROM automation_runs ORDER BY triggered_at_utc DESC, run_id DESC LIMIT ?", (limit,),
            ).fetchall()
        else:
            rows = self.store.connection.execute(
                "SELECT * FROM automation_runs WHERE rule_id = ? "
                "ORDER BY triggered_at_utc DESC, run_id DESC LIMIT ?", (rule_id, limit),
            ).fetchall()
        return [_run_dict(row) for row in rows]

    def run(self, run_id: str) -> dict[str, Any] | None:
        row = self.store.connection.execute(
            "SELECT * FROM automation_runs WHERE run_id = ?", (run_id,),
        ).fetchone()
        return _run_dict(row) if row else None

    def run_events(self, run_id: str) -> list[dict[str, Any]]:
        return [dict(row) for row in self.store.connection.execute(
            "SELECT * FROM automation_run_events WHERE run_id = ? ORDER BY occurred_at_utc, event_id",
            (run_id,),
        ).fetchall()]

    def activities(
        self, limit: int = 100, *, unacknowledged_only: bool = False,
        connection: sqlite3.Connection | None = None, summary_only: bool = False,
    ) -> list[dict[str, Any]]:
        limit = max(1, min(int(limit), 500))
        db = connection or self.store.connection
        if summary_only:
            sql = (
                "SELECT a.activity_id, a.run_id, a.activity_type, a.created_at_utc, "
                "a.acknowledged_at_utc, r.state AS run_state, r.triggered_at_utc "
                "FROM automation_activities AS a LEFT JOIN automation_runs AS r ON r.run_id = a.run_id"
            )
        else:
            sql = "SELECT * FROM automation_activities"
        if unacknowledged_only:
            sql += " WHERE a.acknowledged_at_utc IS NULL" if summary_only else " WHERE acknowledged_at_utc IS NULL"
        sql += (" ORDER BY a.created_at_utc DESC, a.activity_id DESC LIMIT ?" if summary_only
                else " ORDER BY created_at_utc DESC, activity_id DESC LIMIT ?")
        return [dict(row) for row in db.execute(sql, (limit,)).fetchall()]

    def attention_activity(
        self, activity_id: int, *, connection: sqlite3.Connection | None = None,
    ) -> dict[str, Any] | None:
        """Read safe activity/run status fields without loading user text or payloads."""
        if type(activity_id) is not int or activity_id < 1:
            return None
        db = connection or self.store.connection
        row = db.execute(
            "SELECT a.activity_id, a.run_id, a.activity_type, a.created_at_utc, "
            "a.acknowledged_at_utc, r.state AS run_state, r.triggered_at_utc "
            "FROM automation_activities AS a LEFT JOIN automation_runs AS r ON r.run_id = a.run_id "
            "WHERE a.activity_id = ?", (activity_id,),
        ).fetchone()
        return dict(row) if row is not None else None

    def acknowledge_activity(self, activity_id: int) -> None:
        with self.store.connection:
            self.store.connection.execute(
                "UPDATE automation_activities SET acknowledged_at_utc = ? WHERE activity_id = ?",
                (_utc_iso(), activity_id),
            )

    def audit_rule_history(self, rule_id: str, limit: int = 100) -> list[dict[str, Any]]:
        return [dict(row) for row in self.store.connection.execute(
            "SELECT * FROM automation_rule_audit WHERE rule_id = ? ORDER BY occurred_at_utc DESC, audit_id DESC LIMIT ?",
            (rule_id, max(1, min(int(limit), 500))),
        ).fetchall()]

    def request_manual_run(self, rule_id: str) -> str:
        with _immediate(self.store.connection):
            row = self._authorized_rule_tx(rule_id, require_enabled=True)
            run_id, created = _insert_occurrence_tx(
                self.store.connection, row, trigger_kind="manual",
                dedupe_key=f"manual:{uuid.uuid4()}", scheduled_for_utc=None,
                evidence={"source": "user_interface"}, event_name="manual_run_requested",
            )
            if not created and run_id:
                return run_id
            return run_id

    def has_enabled_device_rules(self) -> bool:
        if not self.global_enabled():
            return False
        return self.store.connection.execute(
            """SELECT 1 FROM automation_rules WHERE enabled = 1 AND authorized_version = version
               AND deleted_at_utc IS NULL AND trigger_type = 'device_event' LIMIT 1"""
        ).fetchone() is not None

    def runtime_needed(self) -> bool:
        if not self.global_enabled():
            return False
        row = self.store.connection.execute(
            """SELECT r.*, s.last_occurrence_key FROM automation_rules r
               LEFT JOIN automation_schedule_state s ON s.rule_id = r.rule_id
               WHERE r.enabled = 1 AND r.authorized_version = r.version AND r.deleted_at_utc IS NULL"""
        ).fetchall()
        has_live_rule = False
        for item in row:
            trigger_type = str(item["trigger_type"])
            if trigger_type in {"manual", "device_event"}:
                has_live_rule = True
                break
            try:
                trigger = json.loads(str(item["definition_json"]))["trigger"]
            except (KeyError, TypeError, ValueError, json.JSONDecodeError):
                continue
            if trigger.get("schedule_kind") in {"daily", "weekly"} or (
                trigger.get("schedule_kind") == "once" and item["last_occurrence_key"] is None
            ):
                has_live_rule = True
                break
        queued = self.store.connection.execute(
            "SELECT 1 FROM automation_runs WHERE state = 'queued' LIMIT 1"
        ).fetchone()
        return has_live_rule or queued is not None

    def has_queued_workflows(self) -> bool:
        return self.store.connection.execute(
            """SELECT 1 FROM workflow_runs w WHERE w.state='queued' AND
                 (w.source_kind='manual' OR EXISTS (
                    SELECT 1 FROM coordination_settings c WHERE c.singleton_id=1 AND c.enabled=1
                 )) LIMIT 1"""
        ).fetchone() is not None

    def next_queued_workflow(self) -> str | None:
        row = self.store.connection.execute(
            """SELECT w.run_id FROM workflow_runs w WHERE w.state='queued' AND
                 (w.source_kind='manual' OR EXISTS (
                    SELECT 1 FROM coordination_settings c WHERE c.singleton_id=1 AND c.enabled=1
                 )) ORDER BY w.created_at_utc, w.run_id LIMIT 1"""
        ).fetchone()
        return str(row["run_id"]) if row is not None else None

    def has_queued_automation_work(self) -> bool:
        return self.store.connection.execute(
            "SELECT 1 FROM coordination_jobs WHERE source_kind='automation' AND state='queued' LIMIT 1"
        ).fetchone() is not None

    def process_due_schedules(self, now_epoch: float, activation_epoch: float) -> int:
        created = 0
        now_local_date = datetime.fromtimestamp(now_epoch).date()
        with _immediate(self.store.connection):
            rows = self.store.connection.execute(
                """SELECT r.*, s.last_occurrence_key FROM automation_rules r
                   LEFT JOIN automation_schedule_state s ON s.rule_id = r.rule_id
                   WHERE r.enabled = 1 AND r.authorized_version = r.version
                     AND r.deleted_at_utc IS NULL AND r.trigger_type = 'schedule'
                   ORDER BY r.rule_id"""
            ).fetchall()
            for row in rows:
                try:
                    definition = json.loads(str(row["definition_json"]))
                    trigger = definition["trigger"]
                    schedule_kind = trigger["schedule_kind"]
                    if schedule_kind == "once":
                        key, due_epoch = self._once_occurrence(trigger)
                        if row["last_occurrence_key"] is not None:
                            continue
                        if due_epoch is None:
                            local_due = datetime.strptime(str(trigger["local_datetime"]), "%Y-%m-%dT%H:%M")
                            if local_due <= datetime.fromtimestamp(now_epoch):
                                self._record_schedule_occurrence_tx(
                                    row, key, None, "missed", "dst_nonexistent_local_time",
                                )
                                self._advance_schedule_state_tx(str(row["rule_id"]), key, None)
                                created += 1
                            continue
                        enabled_at = _parse_utc(str(row["enabled_at_utc"])).timestamp()
                        if due_epoch <= now_epoch:
                            if due_epoch < enabled_at:
                                state, reason = "skipped", "scheduled_before_rule_authorized"
                            elif due_epoch < activation_epoch or now_epoch - due_epoch > RUN_GRACE_SECONDS:
                                state, reason = "missed", "not_replayed_after_downtime_or_late_wakeup"
                            else:
                                state, reason = "queued", None
                            self._record_schedule_occurrence_tx(row, key, due_epoch, state, reason)
                            self._advance_schedule_state_tx(str(row["rule_id"]), key, due_epoch)
                            if state == "queued":
                                created += 1
                        continue

                    schedule_time = datetime.strptime(trigger["local_time"], "%H:%M").time()
                    enabled_at = _parse_utc(str(row["enabled_at_utc"])).timestamp()
                    enabled_local_date = datetime.fromtimestamp(enabled_at).date()
                    cursor_key = row["last_occurrence_key"]
                    if cursor_key:
                        start_date = date.fromisoformat(str(cursor_key)) + timedelta(days=1)
                    else:
                        start_date = enabled_local_date
                    if start_date > now_local_date:
                        continue
                    days = (now_local_date - start_date).days
                    if days > 7300:
                        # Bound recovery work for an accidentally ancient profile;
                        # one summary occurrence records that older dates were skipped.
                        old_start = start_date
                        start_date = now_local_date - timedelta(days=7300)
                        self._record_schedule_occurrence_tx(
                            row, f"range:{old_start.isoformat()}:{start_date.isoformat()}", None,
                            "missed", "missed_range_summarized",
                        )
                        cursor_key = (start_date - timedelta(days=1)).isoformat()
                    weekdays = set(trigger.get("weekdays", []))
                    current_day = start_date
                    while current_day <= now_local_date:
                        key = current_day.isoformat()
                        if schedule_kind == "weekly" and current_day.weekday() not in weekdays:
                            current_day += timedelta(days=1)
                            continue
                        due_epoch = _local_epoch(datetime.combine(current_day, schedule_time))
                        if due_epoch is None:
                            self._record_schedule_occurrence_tx(
                                row, key, None, "missed", "dst_nonexistent_local_time",
                            )
                            self._advance_schedule_state_tx(str(row["rule_id"]), key, None)
                            created += 1
                            current_day += timedelta(days=1)
                            continue
                        if due_epoch > now_epoch:
                            break
                        if due_epoch < enabled_at:
                            self._advance_schedule_state_tx(str(row["rule_id"]), key, due_epoch)
                        else:
                            if due_epoch < activation_epoch or now_epoch - due_epoch > RUN_GRACE_SECONDS:
                                state, reason = "missed", "not_replayed_after_downtime_or_late_wakeup"
                            else:
                                state, reason = "queued", None
                            self._record_schedule_occurrence_tx(row, key, due_epoch, state, reason)
                            self._advance_schedule_state_tx(str(row["rule_id"]), key, due_epoch)
                            if state == "queued":
                                created += 1
                        current_day += timedelta(days=1)
                except (KeyError, ValueError, TypeError, json.JSONDecodeError, OverflowError):
                    self._audit_rule_tx(str(row["rule_id"]), int(row["version"]), "invalid_schedule_skipped",
                                        _action_type_from_row(row), None, {"reason": "invalid_persisted_schedule"})
        return created

    def _once_occurrence(self, trigger: Mapping[str, Any]) -> tuple[str, float | None]:
        local_datetime = datetime.strptime(str(trigger["local_datetime"]), "%Y-%m-%dT%H:%M")
        key = f"once:{local_datetime.strftime('%Y-%m-%dT%H:%M')}"
        return key, _local_epoch(local_datetime)

    def _record_schedule_occurrence_tx(
        self, row: sqlite3.Row, key: str, due_epoch: float | None, state: str, reason: str | None,
    ) -> str:
        run_id, created = _insert_occurrence_tx(
            self.store.connection, row, trigger_kind="schedule", dedupe_key=f"schedule:{key}",
            scheduled_for_utc=_utc_iso(due_epoch) if due_epoch is not None else None,
            evidence={"local_occurrence_key": key, "reason": reason} if reason else {"local_occurrence_key": key},
            initial_state=state, event_name=("scheduled_run_queued" if state == "queued" else
                                             "scheduled_occurrence_missed" if state == "missed" else
                                             "scheduled_occurrence_skipped"),
            failure_reason=reason,
        )
        return run_id

    def _advance_schedule_state_tx(self, rule_id: str, key: str, due_epoch: float | None) -> None:
        timestamp = _utc_iso()
        self.store.connection.execute(
            """UPDATE automation_schedule_state SET last_occurrence_key = ?, last_due_at_utc = ?,
                   updated_at_utc = ? WHERE rule_id = ?""",
            (key, _utc_iso(due_epoch) if due_epoch is not None else None, timestamp, rule_id),
        )

    def scheduler_wait_seconds(self, now_epoch: float) -> float | None:
        rows = self.store.connection.execute(
            """SELECT r.definition_json, r.enabled_at_utc, s.last_occurrence_key
               FROM automation_rules r LEFT JOIN automation_schedule_state s ON s.rule_id = r.rule_id
               WHERE r.enabled = 1 AND r.authorized_version = r.version AND r.deleted_at_utc IS NULL
                 AND r.trigger_type = 'schedule'"""
        ).fetchall()
        next_epochs: list[float] = []
        today = datetime.fromtimestamp(now_epoch).date()
        for row in rows:
            try:
                trigger = json.loads(str(row["definition_json"]))["trigger"]
                kind = trigger["schedule_kind"]
                if kind == "once":
                    if row["last_occurrence_key"] is None:
                        _, due = self._once_occurrence(trigger)
                        if due is None:
                            local_due = datetime.strptime(str(trigger["local_datetime"]), "%Y-%m-%dT%H:%M")
                            if local_due > datetime.fromtimestamp(now_epoch):
                                due = _local_wakeup_epoch(local_due)
                        if due is not None and due > now_epoch:
                            next_epochs.append(due)
                    continue
                schedule_time = datetime.strptime(trigger["local_time"], "%H:%M").time()
                cursor = date.fromisoformat(str(row["last_occurrence_key"])) if row["last_occurrence_key"] else None
                start = max(today, cursor + timedelta(days=1) if cursor else today)
                enabled_at = _parse_utc(str(row["enabled_at_utc"])).timestamp()
                if not cursor and datetime.fromtimestamp(enabled_at).date() > start:
                    start = datetime.fromtimestamp(enabled_at).date()
                weekdays = set(trigger.get("weekdays", []))
                for offset in range(0, 15):
                    candidate = start + timedelta(days=offset)
                    if candidate < datetime.fromtimestamp(enabled_at).date():
                        continue
                    if kind == "weekly" and candidate.weekday() not in weekdays:
                        continue
                    due = _local_epoch(datetime.combine(candidate, schedule_time))
                    if due is not None and due > now_epoch and due >= enabled_at:
                        next_epochs.append(due)
                        break
            except (KeyError, ValueError, TypeError, json.JSONDecodeError, OverflowError):
                continue
        if not next_epochs:
            return None
        return max(1.0, min(60.0, min(next_epochs) - now_epoch))

    def request_device_observation(
        self, previous: Mapping[str, Any] | None, sample: Sample, transition: Any,
        *, now_epoch: float | None = None,
    ) -> int:
        """Create eligible device runs from a fresh, verified monitor transition."""
        now_epoch = time.time() if now_epoch is None else now_epoch
        candidates = _verified_device_events(
            previous, sample, transition, now_epoch=now_epoch,
            freshness_seconds=max(self.config.sample_interval_seconds * DEVICE_FRESHNESS_MULTIPLIER, 30),
            observation_window_seconds=self.config.observation_window_seconds,
            sample_interval_seconds=self.config.sample_interval_seconds,
            max_frequency_ghz=self.config.max_frequency_ghz,
            min_average_cpu_percent=self.config.min_average_cpu_percent,
        )
        count = 0
        with _immediate(self.store.connection):
            if not self.global_enabled():
                return 0
            rules = self.store.connection.execute(
                """SELECT * FROM automation_rules WHERE enabled = 1 AND authorized_version = version
                   AND deleted_at_utc IS NULL AND trigger_type = 'device_event'"""
            ).fetchall()
            for row in rules:
                try:
                    if _sample_epoch(sample) is None or _sample_epoch(sample) < _parse_utc(str(row["enabled_at_utc"])).timestamp():
                        continue
                except (ValueError, TypeError):
                    continue
                try:
                    definition = json.loads(str(row["definition_json"]))
                    wanted = definition["trigger"]["event"]
                except (KeyError, ValueError, TypeError, json.JSONDecodeError):
                    self._audit_rule_tx(str(row["rule_id"]), int(row["version"]), "device_event_unknown",
                                        _action_type_from_row(row), None, {"reason": "invalid_rule_definition"})
                    continue
                candidate = candidates.get(wanted)
                if candidate is None:
                    continue
                event_key, evidence = candidate
                run_id, created = _insert_occurrence_tx(
                    self.store.connection, row, trigger_kind="device_event",
                    dedupe_key=f"device:{event_key}", scheduled_for_utc=None,
                    evidence=evidence, event_name="verified_device_event_queued",
                )
                if created:
                    CoordinationService.link_device_event_tx(
                        self.store.connection, str(evidence.get("event", "")),
                        source_kind="automation", source_id=run_id,
                        occurred_at_utc=str(evidence.get("timestamp_utc", _utc_iso())),
                    )
                count += int(created)
        return count

    def _authorized_rule_tx(self, rule_id: str, *, require_enabled: bool = True) -> sqlite3.Row:
        row = self.store.connection.execute(
            "SELECT * FROM automation_rules WHERE rule_id = ? AND deleted_at_utc IS NULL", (rule_id,),
        ).fetchone()
        if row is None:
            raise RuleAuthorizationError("自动化规则不存在")
        if require_enabled and (not bool(row["enabled"]) or row["authorized_version"] != row["version"]):
            raise RuleAuthorizationError("规则未启用或当前版本尚未授权")
        if not self.global_enabled():
            raise RuleAuthorizationError("自动化总开关已关闭")
        self._require_rule_skill_enabled()
        return row

    def _require_rule_skill_enabled(self) -> None:
        try:
            self.tasks.router.resolve(RULE_SKILL_ID)
        except (ValueError, PermissionError) as exc:
            raise RuleAuthorizationError("自动化技能已停用或没有注册") from exc

    def _invalidate_unstarted_runs_tx(self, rule_id: str, version: int, reason: str) -> None:
        rows = self.store.connection.execute(
            """SELECT run_id FROM automation_runs WHERE rule_id = ? AND rule_version = ?
               AND state IN ('queued', 'claimed', 'awaiting_confirmation')""", (rule_id, version),
        ).fetchall()
        for row in rows:
            current = self.store.connection.execute(
                "SELECT state FROM automation_runs WHERE run_id = ?", (row["run_id"],),
            ).fetchone()
            target = "cancelled" if current is not None and current["state"] == "awaiting_confirmation" else "skipped"
            _transition_run_tx(self.store.connection, str(row["run_id"]), target,
                               "unstarted_run_invalidated", {"reason": reason}, ended_at_utc=_utc_iso())
            if target == "cancelled":
                self.store.connection.execute(
                    "UPDATE automation_activities SET acknowledged_at_utc = ? WHERE run_id = ?",
                    (_utc_iso(), row["run_id"]),
                )

    def _audit_rule_tx(
        self, rule_id: str, version: int, event: str, action_type: str | None,
        scope_json: str | None, details: Mapping[str, Any],
    ) -> None:
        timestamp = _utc_iso()
        self.store.connection.execute(
            """INSERT INTO automation_rule_audit
               (rule_id, rule_version, event_name, action_type, authorization_scope_json,
                occurred_at_utc, details_json) VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (rule_id, version, event, action_type, scope_json, timestamp, _json(details)),
        )

    def _audit_rule(self, rule_id: str, version: int, event: str, action_type: str | None,
                    details: Mapping[str, Any]) -> None:
        with _immediate(self.store.connection):
            self._audit_rule_tx(rule_id, version, event, action_type, None, details)

    def claim_next(self, *, now_epoch: float | None = None) -> str | None:
        timestamp = _utc_iso(now_epoch)
        self._prune_owned_run_ids()
        if not self._worker_lock.acquire():
            return None
        claimed_run_id: str | None = None
        try:
            with _immediate(self.store.connection):
                if not self.global_enabled():
                    return None
                # rowid is SQLite's insertion order for this append-only log. It
                # preserves FIFO even when wall-clock values share a second or
                # the system clock is adjusted backwards.
                queued = self.store.connection.execute(
                    "SELECT rowid AS queue_order, * FROM automation_runs "
                    "WHERE state = 'queued' ORDER BY rowid"
                ).fetchall()
                for run in queued:
                    rule = self.store.connection.execute(
                        "SELECT * FROM automation_rules WHERE rule_id = ?", (run["rule_id"],),
                    ).fetchone()
                    if (rule is None or rule["deleted_at_utc"] is not None or not bool(rule["enabled"])
                            or rule["authorized_version"] != rule["version"]
                            or int(run["rule_version"]) != int(rule["version"])):
                        _transition_run_tx(self.store.connection, str(run["run_id"]), "skipped",
                                           "claim_rejected_stale_rule", {"reason": "rule_not_currently_authorized"})
                        continue
                    skill = self.store.connection.execute(
                        "SELECT enabled FROM skills WHERE skill_id = ?", (RULE_SKILL_ID,),
                    ).fetchone()
                    if skill is None or not bool(skill["enabled"]):
                        _transition_run_tx(self.store.connection, str(run["run_id"]), "skipped",
                                           "claim_rejected_disabled_skill", {"reason": "automation_skill_disabled"})
                        continue
                    # The insertion transaction enforces a bounded queue. This
                    # second check serializes claims across connections and
                    # processes: a queued successor cannot run beside a
                    # claimed, running, or awaiting-confirmation occurrence.
                    active = self.store.connection.execute(
                        "SELECT 1 FROM automation_runs WHERE rule_id = ? "
                        "AND state IN ('claimed', 'running', 'awaiting_confirmation') LIMIT 1",
                        (run["rule_id"],),
                    ).fetchone()
                    if active is not None:
                        continue
                    admission = CoordinationService.claim_job_tx(
                        self.store.connection, "automation", str(run["run_id"]),
                        owner_id=self._worker_lock.worker_id,
                        max_sample_age_seconds=max(15, self.config.sample_interval_seconds * 3),
                    )
                    if not admission.admitted:
                        # Later automation occurrences have the same priority
                        # and a later queue order, so none can bypass this one.
                        break
                    claimed_run_id = str(run["run_id"])
                    _transition_run_tx(
                        self.store.connection, claimed_run_id, "claimed", "run_claimed",
                        {"claim_point": "sqlite_immediate_transaction",
                         "worker_id": self._worker_lock.worker_id},
                        claimed_at_utc=timestamp,
                    )
                    break
            if claimed_run_id is not None:
                self._owned_run_ids.add(claimed_run_id)
            return claimed_run_id
        except BaseException:
            if not self._owned_run_ids:
                self._worker_lock.release()
            raise
        finally:
            if claimed_run_id is None and not self._owned_run_ids:
                self._worker_lock.release()

    def begin_action(self, run_id: str, *, now_epoch: float | None = None) -> dict[str, Any] | None:
        timestamp = _utc_iso(now_epoch)
        release_after = False
        with _immediate(self.store.connection):
            run = self.store.connection.execute(
                "SELECT * FROM automation_runs WHERE run_id = ?", (run_id,),
            ).fetchone()
            if run is None or run["state"] != "claimed":
                release_after = run_id in self._owned_run_ids
            elif _run_worker_id_tx(self.store.connection, run_id) != self._worker_lock.worker_id:
                return None
            elif not self._worker_lock.held:
                # The durable record names this service, but its process lock
                # is no longer held. It cannot safely resume the action.
                release_after = True
            else:
                rule = self.store.connection.execute(
                    "SELECT * FROM automation_rules WHERE rule_id = ?", (run["rule_id"],),
                ).fetchone()
                skill = self.store.connection.execute(
                    "SELECT enabled FROM skills WHERE skill_id = ?", (RULE_SKILL_ID,),
                ).fetchone()
                if (not self.global_enabled() or rule is None or rule["deleted_at_utc"] is not None
                        or not bool(rule["enabled"]) or rule["version"] != run["rule_version"]
                        or rule["authorized_version"] != rule["version"]
                        or skill is None or not bool(skill["enabled"])):
                    _transition_run_tx(self.store.connection, run_id, "skipped",
                                       "action_gate_rejected", {"reason": "authorization_or_rule_state_changed"})
                    release_after = True
                else:
                    try:
                        definition = validate_definition(json.loads(str(rule["definition_json"])), self.store)
                        scope = json.loads(str(rule["authorization_scope_json"]))
                        if scope != _authorization_scope(definition["action"]):
                            raise RuleAuthorizationError("rule scope changed")
                    except (KeyError, ValueError, TypeError, json.JSONDecodeError, RuleValidationError):
                        _transition_run_tx(self.store.connection, run_id, "skipped",
                                           "action_gate_rejected", {"reason": "rule_definition_or_scope_invalid"})
                        release_after = True
                    else:
                        if definition["action"]["type"] == "workspace_confirmation":
                            workspace = self.store.workspace(str(definition["action"]["workspace_id"]))
                            workspace_skill = self.store.connection.execute(
                                "SELECT enabled FROM skills WHERE skill_id = 'workspace.launch'"
                            ).fetchone()
                            if (workspace is None or not bool(workspace["enabled"])
                                    or workspace_skill is None or not bool(workspace_skill["enabled"])):
                                _transition_run_tx(self.store.connection, run_id, "failed",
                                                   "workspace_target_unavailable",
                                                   {"reason": "workspace_or_skill_unavailable"},
                                                   failure_reason="workspace_or_skill_unavailable")
                                release_after = True
                            else:
                                _transition_run_tx(self.store.connection, run_id, "running", "action_started",
                                                   {"action_type": definition["action"]["type"],
                                                    "worker_id": self._worker_lock.worker_id},
                                                   action_started_at_utc=timestamp)
                                return {**_run_dict(run), "definition": definition,
                                        "action": definition["action"]}
                        elif definition["action"]["type"] == "start_workflow":
                            workflow = self.store.connection.execute(
                                """SELECT * FROM workflows WHERE workflow_id = ? AND deleted_at_utc IS NULL""",
                                (definition["action"]["workflow_id"],),
                            ).fetchone()
                            workflow_skill = self.store.connection.execute(
                                "SELECT enabled FROM skills WHERE skill_id = 'workflow.engine'"
                            ).fetchone()
                            if (workflow is None or not bool(workflow["enabled"])
                                    or int(workflow["version"]) != int(definition["action"]["workflow_version"])
                                    or workflow["authorized_version"] != workflow["version"]
                                    or workflow_skill is None or not bool(workflow_skill["enabled"])):
                                _transition_run_tx(
                                    self.store.connection, run_id, "skipped", "workflow_target_unavailable",
                                    {"reason": "workflow_or_skill_not_authorized"},
                                    failure_reason="workflow_target_unavailable",
                                )
                                release_after = True
                            else:
                                _transition_run_tx(
                                    self.store.connection, run_id, "running", "action_started",
                                    {"action_type": "start_workflow", "workflow_id": workflow["workflow_id"],
                                     "workflow_version": int(workflow["version"]),
                                     "worker_id": self._worker_lock.worker_id},
                                    action_started_at_utc=timestamp,
                                )
                                return {**_run_dict(run), "definition": definition,
                                        "action": definition["action"]}
                        else:
                            _transition_run_tx(self.store.connection, run_id, "running", "action_started",
                                               {"action_type": definition["action"]["type"],
                                                "worker_id": self._worker_lock.worker_id},
                                               action_started_at_utc=timestamp)
                            return {**_run_dict(run), "definition": definition,
                                    "action": definition["action"]}
        if release_after:
            self._release_owned_run(run_id)
        return None

    def execute_action(self, run_id: str) -> None:
        claimed = self.begin_action(run_id)
        if claimed is None:
            return
        action = claimed["action"]
        try:
            if action["type"] == "notification":
                evidence = claimed.get("trigger_evidence", {})
                event_type = evidence.get("event") if isinstance(evidence, Mapping) else None
                grouped = (claimed.get("trigger_kind") == "device_event" and event_type in {
                    "severe_anomaly_started", "severe_anomaly_ended", "power_changed",
                })
                if grouped:
                    title = "设备提醒已归并"
                    content = "此设备事件已在统一提醒中分组展示；规则运行结果仍保存在本地历史。"
                    payload = {"alert_grouped": True, "event_type": event_type}
                else:
                    title, content = action["title"], action["message"]
                    payload = {"presentation": "persistent_in_app_activity"}
                state = "completed"
            elif action["type"] == "record_event":
                title, content = action["title"], action["note"]
                payload = {"recorded_locally": True}
                state = "completed"
            elif action["type"] == "diagnostic_summary":
                content = TrendAnalyzer(self.store, self.config.sample_interval_seconds).format_text()
                title, payload, state = "自动化只读设备诊断摘要", {"source": "local_health_history"}, "completed"
            elif action["type"] == "workspace_confirmation":
                title = "等待用户确认的工作空间启动"
                content = "规则只创建了待审阅请求；实际启动仍需查看完整计划并通过原有权限关口。"
                payload = {"workspace_id": action["workspace_id"]}
                state = "awaiting_confirmation"
            elif action["type"] == "start_workflow":
                from .workflow import WorkflowService

                workflow_run_id = WorkflowService(self.store, self.tasks).start_from_automation(
                    rule_run_id=run_id,
                )
                title = "本地工作流已排入执行"
                content = "规则已创建唯一的版本化工作流运行；底层权限仍会逐项复核。"
                payload = {"workflow_run_id": workflow_run_id}
                state = "completed"
            else:
                raise RuleValidationError("运行记录中的动作类型无效")
            activity_type = (
                "record_event" if action["type"] == "start_workflow"
                or (action["type"] == "notification" and payload.get("alert_grouped"))
                else action["type"]
            )
            self._finish_action_with_activity(
                run_id, state, activity_type, title, content, payload,
                recorded_action_type=str(action["type"]),
            )
        except Exception:
            # Do not copy exception text into logs: it may contain user-authored
            # rule content. The durable state is a category only.
            failed = False
            with _immediate(self.store.connection):
                row = self.store.connection.execute(
                    "SELECT state FROM automation_runs WHERE run_id = ?", (run_id,),
                ).fetchone()
                if (row is not None and row["state"] == "running" and self._worker_lock.held
                        and _run_worker_id_tx(self.store.connection, run_id) == self._worker_lock.worker_id):
                    _transition_run_tx(
                        self.store.connection, run_id, "failed", "action_failed",
                        {"failure_category": "local_action_error",
                         "worker_id": self._worker_lock.worker_id}, failure_reason="local_action_error",
                    )
                    failed = True
            if failed:
                self._release_owned_run(run_id)

    def _finish_action_with_activity(
        self, run_id: str, state: str, action_type: str, title: str,
        content: str, payload: Mapping[str, Any], *, recorded_action_type: str | None = None,
    ) -> None:
        actual_action_type = recorded_action_type or action_type
        timestamp = _utc_iso()
        finished = False
        with _immediate(self.store.connection):
            run = self.store.connection.execute(
                "SELECT state FROM automation_runs WHERE run_id = ?", (run_id,),
            ).fetchone()
            if (run is not None and run["state"] == "running" and self._worker_lock.held
                    and _run_worker_id_tx(self.store.connection, run_id) == self._worker_lock.worker_id):
                self.store.connection.execute(
                    """INSERT OR IGNORE INTO automation_activities
                       (run_id, activity_type, title, content, payload_json, created_at_utc)
                       VALUES (?, ?, ?, ?, ?, ?)""",
                    (run_id, action_type, title, content[:20000], _json(payload), timestamp),
                )
                _transition_run_tx(
                    self.store.connection, run_id, state,
                    "user_confirmation_requested" if state == "awaiting_confirmation" else "action_completed",
                    {"action_type": actual_action_type, "activity_persisted": True,
                     "worker_id": self._worker_lock.worker_id},
                    result={"action_type": actual_action_type, "activity_persisted": True,
                            **dict(payload)},
                    ended_at_utc=timestamp if state != "awaiting_confirmation" else None,
                )
                finished = True
        if finished:
            self._release_owned_run(run_id)

    def resolve_workspace_request(
        self, run_id: str, *, accepted: bool, workspace_run_id: str | None = None,
    ) -> None:
        timestamp = _utc_iso()
        release_after = False
        with _immediate(self.store.connection):
            run = self.store.connection.execute(
                "SELECT * FROM automation_runs WHERE run_id = ?", (run_id,),
            ).fetchone()
            if run is None or run["state"] not in {"awaiting_confirmation", "running"} \
                    or run["action_type"] != "workspace_confirmation":
                raise RuleAuthorizationError("该工作空间请求已处理或状态未知")
            if (run["state"] == "running" and
                    (not self._worker_lock.held
                     or _run_worker_id_tx(self.store.connection, run_id) != self._worker_lock.worker_id)):
                raise RuleAuthorizationError("工作空间请求正在由另一执行服务处理")
            if accepted and run["state"] != "running":
                raise RuleAuthorizationError("工作空间请求尚未通过执行前授权复核")
            if accepted and (not self._worker_lock.held
                    or _run_worker_id_tx(self.store.connection, run_id) != self._worker_lock.worker_id):
                raise RuleAuthorizationError("工作空间请求执行权已失效；请重新预览并确认")
            release_after = (
                run["state"] == "running" and self._worker_lock.held
                and _run_worker_id_tx(self.store.connection, run_id) == self._worker_lock.worker_id
            )
            state = "completed" if accepted else "cancelled"
            result = {"workspace_run_id": workspace_run_id} if accepted and workspace_run_id else {
                "user_confirmation": "accepted" if accepted else "declined"
            }
            _transition_run_tx(self.store.connection, run_id, state,
                               "workspace_plan_approved" if accepted else "workspace_request_declined",
                               {"workspace_run_id": workspace_run_id} if workspace_run_id else {},
                               result=result, ended_at_utc=timestamp)
            self.store.connection.execute(
                "UPDATE automation_activities SET acknowledged_at_utc = ? WHERE run_id = ?",
                (timestamp, run_id),
            )
        if release_after:
            self._release_owned_run(run_id)

    def fail_workspace_request(self, run_id: str, category: str) -> None:
        safe_categories = {"authorization_failed", "workspace_changed", "request_submission_failed"}
        category = category if category in safe_categories else "request_failed"
        timestamp = _utc_iso()
        with _immediate(self.store.connection):
            run = self.store.connection.execute(
                "SELECT state FROM automation_runs WHERE run_id = ? AND action_type = 'workspace_confirmation'",
                (run_id,),
            ).fetchone()
            if run is None or run["state"] not in {"awaiting_confirmation", "running"}:
                raise RuleAuthorizationError("该工作空间请求已结束")
            if (run["state"] == "running" and
                    (not self._worker_lock.held
                     or _run_worker_id_tx(self.store.connection, run_id) != self._worker_lock.worker_id)):
                raise RuleAuthorizationError("工作空间请求正在由另一执行服务处理")
            _transition_run_tx(
                self.store.connection, run_id, "failed", "workspace_request_failed",
                {"failure_category": category}, failure_reason=category,
                result={"failure_category": category}, ended_at_utc=timestamp,
            )
            self.store.connection.execute(
                "UPDATE automation_activities SET acknowledged_at_utc = ? WHERE run_id = ?",
                (timestamp, run_id),
            )
        self._release_owned_run(run_id)

    def authorize_workspace_confirmation(self, run_id: str) -> dict[str, Any] | None:
        """Commit the user's final confirmation before entering the base skill gate."""
        try:
            return self._authorize_workspace_confirmation(run_id)
        except BaseException:
            if run_id in self._owned_run_ids:
                self._release_owned_run(run_id)
            raise

    def _authorize_workspace_confirmation(self, run_id: str) -> dict[str, Any] | None:
        with _immediate(self.store.connection):
            run = self.store.connection.execute(
                "SELECT * FROM automation_runs WHERE run_id = ?", (run_id,),
            ).fetchone()
            if run is None or run["state"] != "awaiting_confirmation" \
                    or run["action_type"] != "workspace_confirmation":
                raise RuleAuthorizationError("工作空间请求已处理或已撤销")
            rule = self.store.connection.execute(
                "SELECT * FROM automation_rules WHERE rule_id = ?", (run["rule_id"],),
            ).fetchone()
            if (not self.global_enabled() or rule is None or rule["deleted_at_utc"] is not None
                    or not bool(rule["enabled"]) or rule["version"] != run["rule_version"]
                    or rule["authorized_version"] != rule["version"]):
                _transition_run_tx(self.store.connection, run_id, "cancelled",
                                   "workspace_request_rule_revoked", {"reason": "rule_no_longer_authorized"},
                                   failure_reason="rule_no_longer_authorized", ended_at_utc=_utc_iso())
                self.store.connection.execute(
                    "UPDATE automation_activities SET acknowledged_at_utc = ? WHERE run_id = ?",
                    (_utc_iso(), run_id),
                )
                return None
            rule_skill = self.store.connection.execute(
                "SELECT enabled FROM skills WHERE skill_id = ?", (RULE_SKILL_ID,),
            ).fetchone()
            workspace_skill = self.store.connection.execute(
                "SELECT enabled FROM skills WHERE skill_id = 'workspace.launch'"
            ).fetchone()
            try:
                definition = validate_definition(json.loads(str(rule["definition_json"])), self.store)
                workspace_id = str(definition["action"]["workspace_id"])
                workspace = self.store.workspace(workspace_id)
            except (KeyError, ValueError, TypeError, json.JSONDecodeError, RuleValidationError):
                definition, workspace = None, None
            if (rule_skill is None or not bool(rule_skill["enabled"])
                    or workspace_skill is None or not bool(workspace_skill["enabled"])
                    or workspace is None or not bool(workspace["enabled"])):
                _transition_run_tx(self.store.connection, run_id, "cancelled",
                                   "workspace_request_target_unavailable", {"reason": "skill_or_workspace_unavailable"},
                                   failure_reason="skill_or_workspace_unavailable", ended_at_utc=_utc_iso())
                self.store.connection.execute(
                    "UPDATE automation_activities SET acknowledged_at_utc = ? WHERE run_id = ?",
                    (_utc_iso(), run_id),
                )
                return None
            activity = self.store.connection.execute(
                "SELECT payload_json FROM automation_activities WHERE run_id = ?", (run_id,),
            ).fetchone()
            if activity is None:
                raise RuleAuthorizationError("待确认请求记录缺失；没有启动工作空间")
            try:
                payload = json.loads(str(activity["payload_json"]))
            except (ValueError, TypeError, json.JSONDecodeError) as exc:
                raise RuleAuthorizationError("待确认请求证据无效；没有启动工作空间") from exc
            if payload.get("workspace_id") != definition["action"].get("workspace_id"):
                raise RuleAuthorizationError("请求目标与当前规则不一致；没有启动工作空间")
            if not self._worker_lock.acquire():
                raise RuleAuthorizationError("工作空间执行协调锁不可用；没有启动工作空间")
            self._owned_run_ids.add(run_id)
            _transition_run_tx(
                self.store.connection, run_id, "running", "workspace_user_confirmation_committed",
                {"authorization_boundary": "user_confirmation_before_workspace_skill",
                 "worker_id": self._worker_lock.worker_id},
            )
            return definition["action"]

    def acknowledge_recovered_activity(self, run_id: str) -> bool:
        with _immediate(self.store.connection):
            activity = self.store.connection.execute(
                "SELECT activity_type FROM automation_activities WHERE run_id = ?", (run_id,),
            ).fetchone()
            run = self.store.connection.execute(
                "SELECT state FROM automation_runs WHERE run_id = ?", (run_id,),
            ).fetchone()
            if activity is None or run is None or run["state"] != "running":
                return False
            state = "awaiting_confirmation" if activity["activity_type"] == "workspace_confirmation" else "completed"
            _transition_run_tx(self.store.connection, run_id, state, "activity_reconciled_after_restart",
                               {"activity_persisted": True}, result={"activity_persisted": True},
                               ended_at_utc=None if state == "awaiting_confirmation" else _utc_iso())
            return True

    def recover_incomplete(self, activation_epoch: float) -> None:
        """Recover only runs whose worker death is proven by its OS lock."""
        timestamp = _utc_iso()
        abandoned_worker_ids: set[str] = set()
        recovered_run_ids: set[str] = set()
        with _immediate(self.store.connection):
            queued = self.store.connection.execute(
                "SELECT * FROM automation_runs WHERE state = 'queued'"
            ).fetchall()
            for run in queued:
                if run["trigger_kind"] == "schedule" and run["scheduled_for_utc"]:
                    try:
                        due = _parse_utc(str(run["scheduled_for_utc"])).timestamp()
                    except (ValueError, TypeError):
                        due = 0
                    if due < activation_epoch:
                        _transition_run_tx(
                            self.store.connection, str(run["run_id"]), "missed",
                            "scheduled_run_missed_during_shutdown", {"reason": "no_replay_after_restart"},
                            ended_at_utc=timestamp,
                        )
            rows = self.store.connection.execute(
                "SELECT * FROM automation_runs WHERE state IN ('claimed', 'running')"
            ).fetchall()
            for run in rows:
                run_id = str(run["run_id"])
                owner_id = _run_worker_id_tx(self.store.connection, run_id)
                if owner_id is None:
                    # Schema-v7 records created before worker identities cannot
                    # safely distinguish a crashed worker from another live
                    # service. Preserve their state and evidence for review.
                    self._record_recovery_deferred_tx(
                        run_id, str(run["state"]), "worker_owner_unavailable", timestamp,
                    )
                    continue
                alive = WorkerFileLock.owner_is_live(self.database_path, owner_id)
                if alive is True:
                    # Another service still owns this task. Do not change any
                    # status it may still need in order to commit its result.
                    continue
                if alive is None:
                    self._record_recovery_deferred_tx(
                        run_id, str(run["state"]), "worker_liveness_unverifiable", timestamp,
                    )
                    continue
                abandoned_worker_ids.add(owner_id)
                recovered_run_ids.add(run_id)
                if run["state"] == "claimed":
                    _transition_run_tx(
                        self.store.connection, run_id, "skipped", "recovered_before_action_start",
                        {"reason": "action_was_not_started", "abandoned_worker_id": owner_id},
                        ended_at_utc=timestamp,
                    )
                    continue
                activity = self.store.connection.execute(
                    "SELECT activity_type FROM automation_activities WHERE run_id = ?", (run_id,),
                ).fetchone()
                if activity is not None:
                    recovered_state = "awaiting_confirmation" if activity["activity_type"] == "workspace_confirmation" else "completed"
                    _transition_run_tx(
                        self.store.connection, run_id, recovered_state, "activity_reconciled_after_restart",
                        {"activity_persisted": True, "abandoned_worker_id": owner_id},
                        result={"activity_persisted": True},
                        ended_at_utc=None if recovered_state == "awaiting_confirmation" else timestamp,
                    )
                elif run["action_type"] == "diagnostic_summary" and self._can_safe_retry_readonly_tx(run):
                    _transition_run_tx(
                        self.store.connection, run_id, "queued", "safe_readonly_action_requeued",
                        {"action_type": "diagnostic_summary", "no_external_side_effect": True,
                         "abandoned_worker_id": owner_id},
                        ended_at_utc=None,
                    )
                else:
                    _transition_run_tx(
                        self.store.connection, run_id, "unknown", "action_outcome_unknown_after_restart",
                        {"reason": "action_started_without_durable_result", "automatic_retry": False,
                         "abandoned_worker_id": owner_id},
                        failure_reason="action_outcome_unknown", ended_at_utc=timestamp,
                    )
        for run_id in recovered_run_ids:
            self._release_owned_run(run_id)
        for worker_id in abandoned_worker_ids:
            WorkerFileLock.remove_dead_owner_file(self.database_path, worker_id)

    def _record_recovery_deferred_tx(
        self, run_id: str, state: str, reason: str, timestamp: str,
    ) -> None:
        latest = self.store.connection.execute(
            "SELECT event_name FROM automation_run_events WHERE run_id = ? "
            "ORDER BY event_id DESC LIMIT 1", (run_id,),
        ).fetchone()
        if latest is not None and latest["event_name"] == "recovery_deferred_safety_check":
            return
        self.store.connection.execute(
            """INSERT INTO automation_run_events
               (run_id, previous_state, state, event_name, occurred_at_utc, details_json)
               VALUES (?, ?, ?, 'recovery_deferred_safety_check', ?, ?)""",
            (run_id, state, state, timestamp, _json({"reason": reason, "state_unchanged": True})),
        )

    def _can_safe_retry_readonly_tx(self, run: sqlite3.Row) -> bool:
        rule = self.store.connection.execute(
            "SELECT enabled, version, authorized_version, deleted_at_utc FROM automation_rules WHERE rule_id = ?",
            (run["rule_id"],),
        ).fetchone()
        skill = self.store.connection.execute("SELECT enabled FROM skills WHERE skill_id = ?", (RULE_SKILL_ID,)).fetchone()
        return bool(
            self.global_enabled() and rule and rule["enabled"] and rule["deleted_at_utc"] is None
            and rule["version"] == run["rule_version"] and rule["authorized_version"] == rule["version"]
            and skill and skill["enabled"]
        )

    def _activity(self, run_id: str) -> dict[str, Any] | None:
        row = self.store.connection.execute(
            "SELECT * FROM automation_activities WHERE run_id = ?", (run_id,),
        ).fetchone()
        return dict(row) if row else None

    def next_local_occurrence(self, rule_id: str, now_epoch: float | None = None) -> float | None:
        row = self.store.connection.execute(
            """SELECT r.definition_json, r.enabled_at_utc, s.last_occurrence_key
               FROM automation_rules r LEFT JOIN automation_schedule_state s ON s.rule_id = r.rule_id
               WHERE r.rule_id = ? AND r.enabled = 1 AND r.deleted_at_utc IS NULL""",
            (rule_id,),
        ).fetchone()
        if row is None:
            return None
        now_epoch = time.time() if now_epoch is None else now_epoch
        try:
            trigger = json.loads(str(row["definition_json"]))["trigger"]
            kind = trigger["schedule_kind"]
            if kind == "once":
                if row["last_occurrence_key"] is not None:
                    return None
                _, due = self._once_occurrence(trigger)
                return due if due is not None and due > now_epoch else None
            local_now = datetime.fromtimestamp(now_epoch)
            schedule_time = datetime.strptime(trigger["local_time"], "%H:%M").time()
            current_date = local_now.date()
            cursor = date.fromisoformat(str(row["last_occurrence_key"])) if row["last_occurrence_key"] else None
            start_date = max(current_date, cursor + timedelta(days=1) if cursor else current_date)
            enabled_at = _parse_utc(str(row["enabled_at_utc"])).timestamp()
            if not cursor:
                start_date = max(start_date, datetime.fromtimestamp(enabled_at).date())
            weekdays = set(trigger.get("weekdays", []))
            for offset in range(0, 15):
                candidate = start_date + timedelta(days=offset)
                if kind == "weekly" and candidate.weekday() not in weekdays:
                    continue
                due = _local_epoch(datetime.combine(candidate, schedule_time))
                if due is not None and due > now_epoch and due >= enabled_at:
                    return due
        except (KeyError, ValueError, TypeError, json.JSONDecodeError, OverflowError):
            return None
        return None

    def _can_safe_retry_readonly(self, run_id: str) -> bool:
        run = self.store.connection.execute(
            "SELECT * FROM automation_runs WHERE run_id = ?", (run_id,),
        ).fetchone()
        return bool(run and self._can_safe_retry_readonly_tx(run))

    def runtime_has_any_enabled_rule(self) -> bool:
        return self.runtime_needed()

    def insert_runtime_overflow_audit(self, count: int) -> None:
        if count <= 0:
            return
        with _immediate(self.store.connection):
            self.store.connection.execute(
                """INSERT INTO automation_rule_audit
                   (rule_id, rule_version, event_name, occurred_at_utc, details_json)
                   VALUES ('system', 1, 'device_event_queue_overflow', ?, ?)""",
                (_utc_iso(), _json({"dropped_observations": count})),
            )

    def workflow_run_for_automation(self, rule_run_id: str) -> dict[str, Any] | None:
        row = self.store.connection.execute(
            "SELECT * FROM workflow_runs WHERE source_kind = 'automation' AND source_id = ?",
            (rule_run_id,),
        ).fetchone()
        if row is None:
            return None
        try:
            result = dict(row)
            result["result"] = json.loads(str(row["result_json"])) if row["result_json"] else None
            return result
        except (TypeError, ValueError, json.JSONDecodeError):
            return {**dict(row), "result": {"state": "unknown"}}


def _authorization_scope(action: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "skill_id": RULE_SKILL_ID,
        "permission": "automation.rules",
        "action_type": action["type"],
        "workspace_id": action.get("workspace_id"),
        "workflow_id": action.get("workflow_id"),
        "workflow_version": action.get("workflow_version"),
    }


def _legacy_action_type(action_type: str) -> str:
    """Keep v7 constrained columns valid; v8 columns hold the actual action."""
    if action_type == "start_workflow":
        return "record_event"
    return action_type


def _action_type_from_row(row: Mapping[str, Any]) -> str:
    try:
        actual = row["action_type_v8"]
    except (KeyError, IndexError):
        actual = None
    return str(actual or row["action_type"])


def _audit_rule_tx(
    connection: sqlite3.Connection, rule_id: str, version: int, event: str,
    action_type: str | None, scope_json: str | None, timestamp: str,
) -> None:
    connection.execute(
        """INSERT INTO automation_rule_audit
           (rule_id, rule_version, event_name, action_type, authorization_scope_json,
            occurred_at_utc, details_json) VALUES (?, ?, ?, ?, ?, ?, '{}')""",
        (rule_id, version, event, action_type, scope_json, timestamp),
    )


def _run_worker_id_tx(connection: sqlite3.Connection, run_id: str) -> str | None:
    """Read the latest durable claim owner; older schema-v7 rows may lack one."""
    row = connection.execute(
        """SELECT details_json FROM automation_run_events
           WHERE run_id = ? AND event_name IN ('run_claimed', 'workspace_user_confirmation_committed')
           ORDER BY event_id DESC LIMIT 1""",
        (run_id,),
    ).fetchone()
    if row is None:
        return None
    try:
        details = json.loads(str(row["details_json"]))
    except (TypeError, ValueError, json.JSONDecodeError):
        return None
    worker_id = details.get("worker_id") if isinstance(details, dict) else None
    if (not isinstance(worker_id, str) or len(worker_id) != 32
            or any(character not in "0123456789abcdef" for character in worker_id)):
        return None
    return worker_id


def _transition_run_tx(
    connection: sqlite3.Connection, run_id: str, state: str, event_name: str,
    details: Mapping[str, Any], *, result: Mapping[str, Any] | None = None,
    failure_reason: str | None = None, claimed_at_utc: str | None = None,
    action_started_at_utc: str | None = None, ended_at_utc: str | None = None,
) -> None:
    row = connection.execute("SELECT state FROM automation_runs WHERE run_id = ?", (run_id,)).fetchone()
    if row is None:
        return
    previous = str(row["state"])
    connection.execute(
        """UPDATE automation_runs SET state = ?, result_json = COALESCE(?, result_json),
               failure_reason = COALESCE(?, failure_reason),
               claimed_at_utc = COALESCE(?, claimed_at_utc),
               action_started_at_utc = COALESCE(?, action_started_at_utc),
               ended_at_utc = COALESCE(?, ended_at_utc) WHERE run_id = ?""",
        (state, _json(result) if result is not None else None, failure_reason,
         claimed_at_utc, action_started_at_utc, ended_at_utc, run_id),
    )
    connection.execute(
        """INSERT INTO automation_run_events
           (run_id, previous_state, state, event_name, occurred_at_utc, details_json)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (run_id, previous, state, event_name, _utc_iso(), _json(details)),
    )


def _insert_occurrence_tx(
    connection: sqlite3.Connection, rule: sqlite3.Row, *, trigger_kind: str,
    dedupe_key: str, scheduled_for_utc: str | None, evidence: Mapping[str, Any],
    event_name: str, initial_state: str = "queued", failure_reason: str | None = None,
) -> tuple[str, bool]:
    existing = connection.execute(
        "SELECT run_id FROM automation_runs WHERE rule_id = ? AND dedupe_key = ?",
        (rule["rule_id"], dedupe_key),
    ).fetchone()
    if existing is not None:
        return str(existing["run_id"]), False
    now = _utc_iso()
    concurrency = str(rule["concurrency_policy"])
    cooldown = int(rule["cooldown_seconds"])
    state = initial_state
    reason = failure_reason
    if initial_state == "queued":
        active = connection.execute(
            "SELECT COUNT(*) AS amount FROM automation_runs WHERE rule_id = ? AND state IN "
            "('queued','claimed','running','awaiting_confirmation')", (rule["rule_id"],),
        ).fetchone()
        if int(active["amount"]) > 0:
            queued = connection.execute(
                "SELECT COUNT(*) AS amount FROM automation_runs WHERE rule_id = ? AND state = 'queued'",
                (rule["rule_id"],),
            ).fetchone()
            if concurrency == "skip" or int(queued["amount"]) >= 1:
                state, reason = "skipped", "concurrency_policy"
        if state == "queued" and cooldown:
            prior = connection.execute(
                """SELECT triggered_at_utc FROM automation_runs WHERE rule_id = ?
                   AND state IN ('queued','claimed','running','awaiting_confirmation','completed','failed','unknown')
                   ORDER BY triggered_at_utc DESC LIMIT 1""",
                (rule["rule_id"],),
            ).fetchone()
            if prior is not None:
                try:
                    elapsed = (datetime.now(timezone.utc) - _parse_utc(str(prior["triggered_at_utc"]))).total_seconds()
                except ValueError:
                    elapsed = 0
                if elapsed < cooldown:
                    state, reason = "skipped", "cooldown_active"
    run_id = str(uuid.uuid4())
    ended_at = now if state in TERMINAL_RUN_STATES else None
    connection.execute(
        """INSERT INTO automation_runs
           (run_id, rule_id, rule_name, rule_version, trigger_kind, dedupe_key,
            scheduled_for_utc, triggered_at_utc, action_type, state,
            trigger_evidence_json, failure_reason, ended_at_utc, action_type_v8)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (run_id, rule["rule_id"], rule["name"], int(rule["version"]), trigger_kind,
         dedupe_key, scheduled_for_utc, now, _legacy_action_type(_action_type_from_row(rule)), state,
         _json(evidence), reason, ended_at, _action_type_from_row(rule)),
    )
    connection.execute(
        """INSERT INTO automation_run_events
           (run_id, previous_state, state, event_name, occurred_at_utc, details_json)
           VALUES (?, NULL, ?, ?, ?, ?)""",
        (run_id, state, event_name if state == "queued" else
         ("occurrence_skipped" if state == "skipped" else "scheduled_occurrence_missed"),
         now, _json({"trigger_kind": trigger_kind, "reason": reason} if reason else {
             "trigger_kind": trigger_kind
         })),
    )
    return run_id, True


def _run_dict(row: sqlite3.Row) -> dict[str, Any]:
    result = dict(row)
    result["action_type"] = str(result.get("action_type_v8") or result.get("action_type"))
    try:
        result["trigger_evidence"] = json.loads(str(result["trigger_evidence_json"]))
    except (TypeError, ValueError, json.JSONDecodeError):
        result["trigger_evidence"] = {"state": "unknown"}
    try:
        result["result"] = json.loads(str(result["result_json"])) if result["result_json"] else None
    except (TypeError, ValueError, json.JSONDecodeError):
        result["result"] = {"state": "unknown"}
    return result


def _sample_epoch(value: Any) -> float | None:
    if isinstance(value, Sample):
        return value.collected_at.astimezone(timezone.utc).timestamp()
    if isinstance(value, Mapping):
        raw = value.get("collected_at_utc", value.get("timestamp_utc"))
        try:
            return _parse_utc(str(raw)).timestamp()
        except (TypeError, ValueError):
            return None
    return None


def _sample_value(value: Any, key: str) -> Any:
    if isinstance(value, Sample):
        names = {"power_state": "power_state", "cpu_percent": "cpu_percent",
                 "cpu_frequency_ghz": "cpu_frequency_ghz"}
        return getattr(value, names.get(key, key), None)
    if isinstance(value, Mapping):
        return value.get(key)
    return None


def _verified_device_events(
    previous: Mapping[str, Any] | None, sample: Sample, transition: Any, *, now_epoch: float,
    freshness_seconds: int, observation_window_seconds: int, sample_interval_seconds: int,
    max_frequency_ghz: float, min_average_cpu_percent: float,
) -> dict[str, tuple[str, dict[str, Any]]]:
    result: dict[str, tuple[str, dict[str, Any]]] = {}
    current_epoch = _sample_epoch(sample)
    if current_epoch is None or not -DEVICE_CLOCK_FUTURE_TOLERANCE_SECONDS <= now_epoch - current_epoch <= freshness_seconds:
        return result
    current_stamp = sample.timestamp_utc
    start = getattr(transition, "started", None)
    if start is not None:
        evidence = getattr(start, "evidence", None)
        try:
            samples = evidence["samples"]
            parsed_samples = [
                (
                    _parse_utc(str(item["timestamp_utc"])).timestamp(),
                    float(item["cpu_percent"]),
                    float(item["cpu_frequency_ghz"]),
                    item["power_state"],
                )
                for item in samples
            ]
            span = parsed_samples[-1][0] - parsed_samples[0][0]
            expected_sample_count = int(evidence["sample_count"])
            evidence_window = int(evidence["observation_window_seconds"])
            frequency_threshold = float(evidence["frequency_threshold_ghz"])
            cpu_threshold = float(evidence["average_cpu_threshold_percent"])
            average_cpu = float(evidence["average_cpu_percent"])
            minimum_frequency = float(evidence["minimum_frequency_ghz"])
            evidence_detected = start.detected_at.astimezone(timezone.utc).timestamp()
            calculated_average = sum(item[1] for item in parsed_samples) / len(parsed_samples)
            calculated_minimum = min(item[2] for item in parsed_samples)
            timestamps_valid = all(
                current_epoch - (observation_window_seconds + sample_interval_seconds * 2 + 2)
                <= item[0] <= current_epoch + DEVICE_CLOCK_FUTURE_TOLERANCE_SECONDS
                for item in parsed_samples
            ) and all(
                later[0] > earlier[0]
                and later[0] - earlier[0] <= sample_interval_seconds * 1.5 + 2
                for earlier, later in zip(parsed_samples, parsed_samples[1:])
            )
            values_valid = all(
                math.isfinite(number)
                for item in parsed_samples for number in (item[1], item[2])
            ) and all(
                0 <= item[1] <= 100 and 0.1 <= item[2] <= 10
                and item[3] == "plugged_in"
                and item[2] <= max_frequency_ghz
                for item in parsed_samples
            )
            current_cpu = _sample_value(sample, "cpu_percent")
            current_frequency = _sample_value(sample, "cpu_frequency_ghz")
            current_power = _sample_value(sample, "power_state")
            current_matches_evidence = (
                current_cpu is not None and current_frequency is not None
                and current_power == "plugged_in"
                and math.isclose(float(current_cpu), parsed_samples[-1][1], abs_tol=0.001)
                and math.isclose(float(current_frequency), parsed_samples[-1][2], abs_tol=0.0001)
                and parsed_samples[-1][0] == current_epoch
            )
            valid = (
                isinstance(evidence, Mapping)
                and isinstance(samples, list)
                and len(parsed_samples) >= math.ceil(
                    observation_window_seconds / sample_interval_seconds
                ) + 1
                and expected_sample_count == len(parsed_samples)
                and evidence_window == observation_window_seconds
                and span >= observation_window_seconds - 2
                and timestamps_valid
                and values_valid
                and current_matches_evidence
                and abs(evidence_detected - current_epoch) <= 2
                and math.isclose(frequency_threshold, max_frequency_ghz, abs_tol=0.0001)
                and math.isclose(cpu_threshold, min_average_cpu_percent, abs_tol=0.001)
                and math.isclose(round(calculated_average, 3), round(average_cpu, 3), abs_tol=0.001)
                and math.isclose(round(calculated_minimum, 4), round(minimum_frequency, 4), abs_tol=0.0001)
                and evidence.get("rule") == "suspected_cpu_throttling"
                and evidence.get("power_state") == "plugged_in"
                and minimum_frequency <= max_frequency_ghz
                and average_cpu >= min_average_cpu_percent
            )
        except (AttributeError, IndexError, KeyError, TypeError, ValueError, OverflowError):
            valid = False
        if valid:
            event_key = f"severe-start:{start.detected_at.astimezone(timezone.utc).isoformat(timespec='seconds')}"
            result["severe_anomaly_started"] = (event_key, {
                "event": "severe_anomaly_started", "timestamp_utc": current_stamp,
                "rule": "suspected_cpu_throttling", "sample_fresh": True,
                "average_cpu_percent": round(float(evidence["average_cpu_percent"]), 3),
                "minimum_frequency_ghz": round(float(evidence["minimum_frequency_ghz"]), 4),
                "sample_count": int(evidence["sample_count"]),
            })
    ended = getattr(transition, "ended_at", None)
    end_evidence = getattr(transition, "end_evidence", None)
    if ended is not None:
        pwr = _sample_value(sample, "power_state")
        cpu = _sample_value(sample, "cpu_percent")
        freq = _sample_value(sample, "cpu_frequency_ghz")
        try:
            end_evidence_valid = (
                isinstance(end_evidence, Mapping)
                and end_evidence.get("timestamp_utc") == current_stamp
                and end_evidence.get("power_state") == pwr
                and math.isclose(float(end_evidence.get("cpu_percent")), float(cpu), abs_tol=0.001)
                and math.isclose(float(end_evidence.get("cpu_frequency_ghz")), float(freq), abs_tol=0.0001)
            )
        except (TypeError, ValueError, OverflowError):
            end_evidence_valid = False
        if (ended.timestamp_utc == current_stamp
                and pwr in {"plugged_in", "unplugged"} and cpu is not None and freq is not None
                and end_evidence_valid):
            event_key = f"severe-end:{ended.timestamp_utc}"
            result["severe_anomaly_ended"] = (event_key, {
                "event": "severe_anomaly_ended", "timestamp_utc": current_stamp,
                "power_state": pwr, "cpu_percent": round(float(cpu), 3),
                "cpu_frequency_ghz": round(float(freq), 4), "evidence_valid": True,
            })
    previous_epoch = _sample_epoch(previous)
    if previous is not None and previous_epoch is not None:
        old_state = _sample_value(previous, "power_state")
        new_state = _sample_value(sample, "power_state")
        age_old, age_new = now_epoch - previous_epoch, now_epoch - current_epoch
        if (old_state in {"plugged_in", "unplugged"} and new_state in {"plugged_in", "unplugged"}
                and old_state != new_state and -DEVICE_CLOCK_FUTURE_TOLERANCE_SECONDS <= age_old <= freshness_seconds
                and -DEVICE_CLOCK_FUTURE_TOLERANCE_SECONDS <= age_new <= freshness_seconds):
            result["power_changed"] = (
                f"power:{_sample_epoch(sample):.3f}:{old_state}:{new_state}",
                {"event": "power_changed", "timestamp_utc": current_stamp,
                 "from": old_state, "to": new_state, "previous_sample_fresh": True},
            )
    return result


class AutomationRuleRuntime:
    """One dormant-when-unused scheduler thread with its own SQLite connection."""

    def __init__(
        self, service: AutomationRuleService, config: MonitorConfig,
        on_workflow_queued: Callable[[str], None] | None = None,
        on_state_changed: Callable[[], None] | None = None,
    ) -> None:
        self.service = service
        self.config = config
        self.on_workflow_queued = on_workflow_queued
        self.on_state_changed = on_state_changed
        self.database_path = service.database_path
        self._lock = threading.RLock()
        self._wake = threading.Event()
        self._desired = False
        self._thread: threading.Thread | None = None
        self._device_events: queue.Queue[tuple[dict[str, Any] | None, Sample, Any]] = queue.Queue(maxsize=64)
        self._overflow_count = 0
        self._activation_epoch = 0.0
        self._generation = 0

    @property
    def is_alive(self) -> bool:
        with self._lock:
            return self._thread is not None and self._thread.is_alive()

    def refresh(self) -> None:
        should_run = self.service.runtime_needed() or (
            self.on_workflow_queued is not None and self.service.has_queued_workflows()
        )
        with self._lock:
            if should_run != self._desired:
                self._generation += 1
                if should_run:
                    self._activation_epoch = time.time()
            self._desired = should_run
            if should_run:
                if self._thread is None or not self._thread.is_alive():
                    self._thread = threading.Thread(
                        target=self._run, name="SuperBrainAutomationScheduler", daemon=False,
                    )
                    self._thread.start()
                self._wake.set()
            else:
                self._wake.set()
        if not should_run:
            self._clear_device_events()

    def stop(self) -> None:
        with self._lock:
            if self._desired:
                self._generation += 1
            self._desired = False
            self._wake.set()
        self._clear_device_events()

    def wake(self) -> None:
        self._wake.set()

    def submit_device_observation(
        self, previous: Mapping[str, Any] | None, sample: Sample, transition: Any,
    ) -> bool:
        if not self.service.has_enabled_device_rules():
            return False
        try:
            compact_previous = dict(previous) if previous is not None else None
            self._device_events.put_nowait((compact_previous, sample, transition))
        except queue.Full:
            with self._lock:
                self._overflow_count += 1
            self._wake.set()
            return False
        self._wake.set()
        return True

    def _clear_device_events(self) -> None:
        while True:
            try:
                self._device_events.get_nowait()
            except queue.Empty:
                return
            else:
                self._device_events.task_done()

    def _run(self) -> None:
        worker_store: LocalStore | None = None
        worker_service: AutomationRuleService | None = None
        generation = self._generation
        try:
            worker_store = LocalStore(self.database_path)
            service = AutomationRuleService(worker_store, config=self.config)
            worker_service = service
            activation_epoch = self._activation_epoch
            service.recover_incomplete(activation_epoch)
            while self._should_continue():
                try:
                    self._wake.clear()
                    overflow = self._take_overflow_count()
                    if overflow:
                        service.insert_runtime_overflow_audit(overflow)
                    self._drain_device_events(service)
                    activation_epoch = self._activation_time()
                    service.process_due_schedules(time.time(), activation_epoch)
                    if not self._should_continue():
                        break
                    run_id = service.claim_next()
                    if run_id:
                        try:
                            service.execute_action(run_id)
                        finally:
                            if self.on_state_changed is not None:
                                try:
                                    self.on_state_changed()
                                except Exception:
                                    pass
                        if self.on_workflow_queued is not None:
                            queued = service.workflow_run_for_automation(run_id)
                            if queued is not None and queued.get("state") == "queued":
                                try:
                                    self.on_workflow_queued(str(queued["run_id"]))
                                except Exception:
                                    # The durable run remains queued for startup recovery.
                                    pass
                        continue
                    has_dispatchable_workflow = (
                        self.on_workflow_queued is not None and service.has_queued_workflows()
                    )
                    if has_dispatchable_workflow:
                        workflow_id = service.next_queued_workflow()
                        if workflow_id is not None:
                            try:
                                self.on_workflow_queued(workflow_id)
                            except Exception:
                                pass
                            # Wait only while a durable workflow is queued.
                            # No database transaction or execution worker is held.
                            self._wake.wait(timeout=5.0)
                            continue
                    if not service.runtime_has_any_enabled_rule():
                        with self._lock:
                            if generation == self._generation:
                                self._desired = False
                                break
                        continue
                    timeout = service.scheduler_wait_seconds(time.time())
                    if service.has_queued_automation_work():
                        timeout = 5.0 if timeout is None else min(timeout, 5.0)
                    # Time-change detection is bounded to one low-cost check per
                    # minute while a real schedule exists. Event-only rules sleep
                    # until the monitor or user explicitly signals this thread.
                    self._wake.wait(timeout=timeout)
                except Exception:
                    # Keep the UI and monitor independent of scheduler faults.
                    # Back off instead of spinning; no exception text is logged.
                    self._wake.clear()
                    self._wake.wait(timeout=5.0)
        except Exception:
            with self._lock:
                if generation == self._generation:
                    self._desired = False
        finally:
            if worker_service is not None:
                worker_service.release_worker_after_shutdown()
            if worker_store is not None:
                worker_store.close()
            with self._lock:
                current = threading.current_thread()
                if self._thread is current:
                    self._thread = None
                if self._desired and (self._thread is None or not self._thread.is_alive()):
                    self._activation_epoch = time.time()
                    thread = threading.Thread(
                        target=self._run, name="SuperBrainAutomationScheduler", daemon=False,
                    )
                    self._thread = thread
                    thread.start()

    def _should_continue(self) -> bool:
        with self._lock:
            return self._desired

    def _activation_time(self) -> float:
        with self._lock:
            return self._activation_epoch

    def _take_overflow_count(self) -> int:
        with self._lock:
            count, self._overflow_count = self._overflow_count, 0
            return count

    def _drain_device_events(self, service: AutomationRuleService) -> None:
        while True:
            try:
                previous, sample, transition = self._device_events.get_nowait()
            except queue.Empty:
                return
            try:
                service.request_device_observation(previous, sample, transition)
            finally:
                self._device_events.task_done()
