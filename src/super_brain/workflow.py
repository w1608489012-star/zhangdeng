"""Persistent local workflows built only from reviewed, structured built-ins.

Workflow runs are immutable snapshots. SQLite transactions claim one step at a
time, while WorkerFileLock records the live executor. Waiting for a person never
holds either a database write transaction or a worker lock.
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Mapping

from .automation import WorkspaceLaunchPreview, WorkspacePlanItem, WorkspaceService
from .config import MonitorConfig
from .coordination import CoordinationService
from .launcher import WindowsApplicationLauncher
from .permissions import PermissionDenied
from .resource_policy import DeviceHealthSnapshot
from .storage import LocalStore
from .tasking import TaskService
from .trends import TrendAnalyzer
from .worker_lock import WorkerFileLock

WORKFLOW_SKILL_ID = "workflow.engine"
WORKFLOW_PERMISSION = "workflow.execute"
MAX_STEPS = 8
MIN_STEPS = 2
MAX_ACTIVE_RUNS = 4
MAX_READONLY_ATTEMPTS = 2
APPROVAL_TTL_SECONDS = 3600
ACTIVE_RUN_STATES = ("queued", "running", "awaiting_approval")
TERMINAL_RUN_STATES = ("completed", "failed", "cancelled", "skipped", "unknown", "needs_review")
READONLY_STEP_TYPES = {"device_status", "diagnostic_summary", "workspace_check", "authorized_targets_check"}


class WorkflowValidationError(ValueError):
    """A workflow definition is outside the closed built-in vocabulary."""


class WorkflowAuthorizationError(PermissionError):
    """The current workflow, skill, or underlying target is no longer authorized."""


@contextmanager
def _immediate(connection: sqlite3.Connection):
    if connection.in_transaction:
        raise RuntimeError("工作流事务不能嵌套")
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
    # Workflow revocation is fenced against run creation using durable audit
    # order. Sub-second timestamps avoid ambiguity when a run and a disable
    # transition happen within the same wall-clock second.
    return instant.isoformat(timespec="microseconds")


def _parse_utc(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        raise ValueError("时间必须包含时区")
    return parsed.astimezone(timezone.utc)


def _text(value: Any, label: str, maximum: int, *, empty: bool = False) -> str:
    if not isinstance(value, str):
        raise WorkflowValidationError(f"{label}必须是文本")
    result = value.strip()
    if (not result and not empty) or len(result) > maximum or "\x00" in result:
        raise WorkflowValidationError(f"{label}不能为空且不得超过 {maximum} 个字符")
    return result


def validate_definition(definition: Mapping[str, Any], store: LocalStore) -> dict[str, Any]:
    """Return a canonical JSON definition; arbitrary code and extra keys fail closed."""
    if not isinstance(definition, Mapping) or set(definition) != {"on_failure", "steps"}:
        raise WorkflowValidationError("工作流必须只包含 on_failure 与 steps")
    if definition.get("on_failure") != "stop":
        raise WorkflowValidationError("本批固定采用失败后停止策略")
    source_steps = definition.get("steps")
    if not isinstance(source_steps, (list, tuple)) or not MIN_STEPS <= len(source_steps) <= MAX_STEPS:
        raise WorkflowValidationError(f"每条工作流必须包含 {MIN_STEPS} 至 {MAX_STEPS} 个步骤")

    normalized: list[dict[str, Any]] = []
    identifiers: set[str] = set()
    for source in source_steps:
        if not isinstance(source, Mapping):
            raise WorkflowValidationError("每个步骤必须是结构化对象")
        kind = source.get("type")
        step_id = _text(source.get("id"), "步骤标识", 40)
        if re.fullmatch(r"[A-Za-z0-9_-]+", step_id) is None:
            raise WorkflowValidationError("步骤标识只允许英文字母、数字、下划线和短横线")
        if step_id in identifiers:
            raise WorkflowValidationError("步骤标识必须唯一")
        identifiers.add(step_id)
        item: dict[str, Any]
        if kind in {"device_status", "diagnostic_summary", "execution_summary"}:
            if set(source) != {"id", "type"}:
                raise WorkflowValidationError(f"{kind} 步骤不接受额外字段")
            item = {"id": step_id, "type": str(kind)}
        elif kind in {"workspace_check", "authorized_targets_check", "workspace_launch"}:
            if set(source) != {"id", "type", "workspace_id"}:
                raise WorkflowValidationError(f"{kind} 步骤字段无效")
            workspace_id = _text(source.get("workspace_id"), "工作空间编号", 80)
            workspace = store.workspace(workspace_id)
            if workspace is None:
                raise WorkflowValidationError("引用的工作空间不存在")
            if kind == "workspace_launch" and not bool(workspace["enabled"]):
                raise WorkflowValidationError("待启动的工作空间已停用")
            item = {"id": step_id, "type": str(kind), "workspace_id": workspace_id}
        elif kind == "approval":
            if set(source) != {"id", "type", "workspace_id", "prompt"}:
                raise WorkflowValidationError("审批步骤必须包含工作空间编号和提示语")
            workspace_id = _text(source.get("workspace_id"), "工作空间编号", 80)
            workspace = store.workspace(workspace_id)
            if workspace is None or not bool(workspace["enabled"]):
                raise WorkflowValidationError("审批目标工作空间不存在或已停用")
            item = {
                "id": step_id, "type": "approval", "workspace_id": workspace_id,
                "prompt": _text(source.get("prompt"), "审批提示", 300),
            }
        elif kind in {"notification", "record_event"}:
            content_key = "message" if kind == "notification" else "note"
            if set(source) != {"id", "type", "title", content_key}:
                raise WorkflowValidationError(f"{kind} 步骤字段无效")
            item = {
                "id": step_id, "type": str(kind),
                "title": _text(source.get("title"), "标题", 100),
                content_key: _text(source.get(content_key), "内容", 1000),
            }
        else:
            raise WorkflowValidationError("步骤类型不在已审核的本地技能清单中")
        normalized.append(item)

    for index, step in enumerate(normalized):
        if step["type"] == "workspace_launch":
            if index == 0:
                raise WorkflowValidationError("工作空间启动前必须紧邻一个人工审批步骤")
            approval = normalized[index - 1]
            if approval["type"] != "approval" or approval["workspace_id"] != step["workspace_id"]:
                raise WorkflowValidationError("工作空间启动必须紧邻审批同一工作空间的步骤")
        if step["type"] == "approval":
            if index + 1 >= len(normalized):
                raise WorkflowValidationError("审批步骤后必须有对应工作空间启动步骤")
            launch = normalized[index + 1]
            if launch["type"] != "workspace_launch" or launch["workspace_id"] != step["workspace_id"]:
                raise WorkflowValidationError("本批审批仅可批准其紧邻的同一工作空间启动计划")
    return {"on_failure": "stop", "steps": normalized}


def _workflow_dict(row: sqlite3.Row | Mapping[str, Any]) -> dict[str, Any]:
    result = dict(row)
    try:
        result["definition"] = json.loads(str(result["definition_json"]))
        result["definition_error"] = None
    except (KeyError, TypeError, ValueError, json.JSONDecodeError):
        result["definition"] = {"steps": []}
        result["definition_error"] = "definition_json_invalid"
    return result


def _run_dict(row: sqlite3.Row | Mapping[str, Any]) -> dict[str, Any]:
    result = dict(row)
    for target, source in (("definition", "definition_json"), ("result", "result_json")):
        try:
            result[target] = json.loads(str(result[source])) if result.get(source) else None
        except (KeyError, TypeError, ValueError, json.JSONDecodeError):
            result[target] = {"state": "unknown"}
    return result


def _event_tx(
    connection: sqlite3.Connection, run_id: str, state: str, event_name: str,
    *, step_id: str | None = None, previous_state: str | None = None,
    worker_id: str | None = None, details: Mapping[str, Any] | None = None,
) -> None:
    connection.execute(
        """INSERT INTO workflow_events
           (run_id, step_id, previous_state, state, event_name, executor_identity,
            occurred_at_utc, details_json)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (run_id, step_id, previous_state, state, event_name, worker_id, _utc_iso(), _json(dict(details or {}))),
    )


class WorkflowService:
    """Versioned definitions, run snapshots, one-shot approvals, and recovery."""

    def __init__(self, store: LocalStore, tasks: TaskService | None = None) -> None:
        self.store = store
        self.tasks = tasks or TaskService(store, 10)

    def create_workflow(
        self, name: str, description: str, definition: Mapping[str, Any],
    ) -> str:
        name = _text(name, "工作流名称", 100)
        description = _text(description, "工作流说明", 500, empty=True)
        normalized = validate_definition(definition, self.store)
        now = _utc_iso()
        workflow_id = str(uuid.uuid4())
        with _immediate(self.store.connection):
            self._require_skill_tx()
            self.store.connection.execute(
                """INSERT INTO workflows
                   (workflow_id, name, description, version, enabled, created_at_utc, updated_at_utc)
                   VALUES (?, ?, ?, 1, 0, ?, ?)""",
                (workflow_id, name, description, now, now),
            )
            self.store.connection.execute(
                "INSERT INTO workflow_versions(workflow_id, version, definition_json, created_at_utc) VALUES (?, 1, ?, ?)",
                (workflow_id, _json(normalized), now),
            )
            self._config_event_tx(workflow_id, 1, "created", {"step_count": len(normalized["steps"])})
        self.store.notify_scenario_target_state_changed()
        return workflow_id

    def update_workflow(
        self, workflow_id: str, expected_version: int, name: str, description: str,
        definition: Mapping[str, Any],
    ) -> int:
        name = _text(name, "工作流名称", 100)
        description = _text(description, "工作流说明", 500, empty=True)
        now = _utc_iso()
        with _immediate(self.store.connection):
            self._require_skill_tx()
            row = self.store.connection.execute(
                "SELECT * FROM workflows WHERE workflow_id = ? AND deleted_at_utc IS NULL", (workflow_id,),
            ).fetchone()
            if row is None or int(row["version"]) != expected_version:
                raise WorkflowAuthorizationError("工作流已删除或定义版本已变化")
            normalized = validate_definition(definition, self.store)
            version = expected_version + 1
            self.store.connection.execute(
                """UPDATE workflows SET name = ?, description = ?, version = ?, enabled = 0,
                       authorized_version = NULL, updated_at_utc = ?
                   WHERE workflow_id = ? AND version = ?""",
                (name, description, version, now, workflow_id, expected_version),
            )
            self.store.connection.execute(
                "INSERT INTO workflow_versions(workflow_id, version, definition_json, created_at_utc) VALUES (?, ?, ?, ?)",
                (workflow_id, version, _json(normalized), now),
            )
            self._invalidate_workflow_runs_tx(
                workflow_id, "workflow_version_changed", at=now,
            )
            self._config_event_tx(workflow_id, version, "definition_updated_approval_invalidated",
                                  {"previous_version": expected_version, "step_count": len(normalized["steps"])})
        self.store.notify_scenario_target_state_changed()
        return version

    def copy_workflow(self, workflow_id: str, name: str | None = None) -> str:
        current = self.get_workflow(workflow_id)
        if current is None:
            raise ValueError("工作流不存在")
        return self.create_workflow(
            name or f"{current['name']}（副本）", str(current["description"]), current["definition"],
        )

    def set_workflow_enabled(
        self, workflow_id: str, enabled: bool, expected_version: int, *, user_confirmed: bool,
    ) -> None:
        if type(enabled) is not bool or not user_confirmed:
            raise WorkflowAuthorizationError("启用或停用工作流需要用户明确确认")
        now = _utc_iso()
        with _immediate(self.store.connection):
            row = self.store.connection.execute(
                "SELECT * FROM workflows WHERE workflow_id = ? AND deleted_at_utc IS NULL", (workflow_id,),
            ).fetchone()
            if row is None or int(row["version"]) != expected_version:
                raise WorkflowAuthorizationError("工作流版本已变化；请重新检查步骤与影响")
            if enabled:
                self._require_skill_tx()
                definition = validate_definition(
                    json.loads(str(self.store.connection.execute(
                        "SELECT definition_json FROM workflow_versions WHERE workflow_id = ? AND version = ?",
                        (workflow_id, expected_version),
                    ).fetchone()[0])),
                    self.store,
                )
            else:
                definition = None
            self.store.connection.execute(
                "UPDATE workflows SET enabled = ?, authorized_version = ?, updated_at_utc = ? WHERE workflow_id = ?",
                (int(enabled), expected_version if enabled else None, now, workflow_id),
            )
            if not enabled:
                self._invalidate_workflow_runs_tx(workflow_id, "workflow_disabled", at=now)
            self._config_event_tx(
                workflow_id, expected_version, "enabled" if enabled else "disabled",
                {"user_confirmed": True, "step_count": len(definition["steps"]) if definition else None},
            )
        self.store.notify_scenario_target_state_changed()

    def delete_workflow(self, workflow_id: str, expected_version: int, *, user_confirmed: bool) -> None:
        if not user_confirmed:
            raise WorkflowAuthorizationError("删除工作流配置需要用户确认")
        now = _utc_iso()
        with _immediate(self.store.connection):
            row = self.store.connection.execute(
                "SELECT version FROM workflows WHERE workflow_id = ? AND deleted_at_utc IS NULL", (workflow_id,),
            ).fetchone()
            if row is None or int(row["version"]) != expected_version:
                raise WorkflowAuthorizationError("工作流版本已变化")
            self.store.connection.execute(
                """UPDATE workflows SET enabled = 0, authorized_version = NULL, deleted_at_utc = ?,
                       updated_at_utc = ? WHERE workflow_id = ?""",
                (now, now, workflow_id),
            )
            self._invalidate_workflow_runs_tx(workflow_id, "workflow_deleted", at=now)
            self._config_event_tx(workflow_id, expected_version, "deleted_soft", {"history_retained": True})
        self.store.notify_scenario_target_state_changed()

    def get_workflow(self, workflow_id: str) -> dict[str, Any] | None:
        row = self.store.connection.execute(
            """SELECT w.*, v.definition_json FROM workflows w JOIN workflow_versions v
                   ON v.workflow_id = w.workflow_id AND v.version = w.version
               WHERE w.workflow_id = ? AND w.deleted_at_utc IS NULL""",
            (workflow_id,),
        ).fetchone()
        return _workflow_dict(row) if row else None

    def list_workflows(
        self, *, include_deleted: bool = False, limit: int | None = None,
    ) -> list[dict[str, Any]]:
        sql = """SELECT w.*, v.definition_json FROM workflows w JOIN workflow_versions v
                 ON v.workflow_id = w.workflow_id AND v.version = w.version"""
        if not include_deleted:
            sql += " WHERE w.deleted_at_utc IS NULL"
        sql += " ORDER BY w.name COLLATE NOCASE, w.workflow_id"
        params: tuple[int, ...] = ()
        if limit is not None:
            bounded = max(1, min(int(limit), 100))
            sql += " LIMIT ?"
            params = (bounded,)
        return [_workflow_dict(row) for row in self.store.connection.execute(sql, params).fetchall()]

    def definition_versions(self, workflow_id: str) -> list[dict[str, Any]]:
        rows = self.store.connection.execute(
            "SELECT version, definition_json, created_at_utc FROM workflow_versions WHERE workflow_id = ? ORDER BY version",
            (workflow_id,),
        ).fetchall()
        result = []
        for row in rows:
            try:
                definition = json.loads(str(row["definition_json"]))
            except (TypeError, ValueError, json.JSONDecodeError):
                definition = {"state": "unknown"}
            result.append({"version": int(row["version"]), "definition": definition,
                           "created_at_utc": str(row["created_at_utc"])})
        return result

    def start_run(
        self, workflow_id: str, *, expected_version: int, user_confirmed: bool,
        trigger: str = "manual",
    ) -> str:
        if trigger != "manual":
            raise WorkflowAuthorizationError("自动化触发必须通过已授权的自动化规则入口")
        if type(expected_version) is not int or expected_version < 1 or not user_confirmed:
            raise WorkflowAuthorizationError("运行工作流需要对预览中的定义版本明确确认")
        now = _utc_iso()
        run_id = str(uuid.uuid4())
        with _immediate(self.store.connection):
            self._require_skill_tx()
            workflow = self.store.connection.execute(
                """SELECT w.*, v.definition_json FROM workflows w JOIN workflow_versions v
                       ON v.workflow_id = w.workflow_id AND v.version = w.version
                   WHERE w.workflow_id = ? AND w.deleted_at_utc IS NULL""",
                (workflow_id,),
            ).fetchone()
            if (workflow is None or not bool(workflow["enabled"])
                    or workflow["authorized_version"] != workflow["version"]
                    or int(workflow["version"]) != expected_version):
                raise WorkflowAuthorizationError("工作流未启用或当前版本尚未由用户确认")
            definition = validate_definition(json.loads(str(workflow["definition_json"])), self.store)
            return self._create_run_tx(
                workflow, definition, run_id=run_id, source_kind="manual", source_id=run_id,
            )

    def start_from_automation(self, *, rule_run_id: str) -> str:
        """Create an idempotent workflow run for one already-claimed rule occurrence."""
        existing = self.store.connection.execute(
            "SELECT run_id FROM workflow_runs WHERE source_kind = 'automation' AND source_id = ?",
            (rule_run_id,),
        ).fetchone()
        if existing is not None:
            return str(existing["run_id"])
        now = _utc_iso()
        with _immediate(self.store.connection):
            existing = self.store.connection.execute(
                "SELECT run_id FROM workflow_runs WHERE source_kind = 'automation' AND source_id = ?",
                (rule_run_id,),
            ).fetchone()
            if existing is not None:
                return str(existing["run_id"])
            automation_run = self.store.connection.execute(
                "SELECT * FROM automation_runs WHERE run_id = ? AND state = 'running'", (rule_run_id,),
            ).fetchone()
            if automation_run is None:
                raise WorkflowAuthorizationError("自动化规则尚未通过执行权限关口")
            try:
                actual_action_type = automation_run["action_type_v8"]
            except (KeyError, IndexError):
                actual_action_type = automation_run["action_type"]
            if actual_action_type != "start_workflow":
                raise WorkflowAuthorizationError("该规则运行没有通过工作流动作权限关口")
            rule = self.store.connection.execute(
                "SELECT * FROM automation_rules WHERE rule_id = ?", (automation_run["rule_id"],),
            ).fetchone()
            settings = self.store.connection.execute(
                "SELECT enabled FROM automation_settings WHERE singleton_id = 1"
            ).fetchone()
            if (rule is None or rule["deleted_at_utc"] is not None or not bool(rule["enabled"])
                    or int(rule["version"]) != int(automation_run["rule_version"])
                    or rule["authorized_version"] != rule["version"]
                    or settings is None or not bool(settings["enabled"])):
                raise WorkflowAuthorizationError("自动化规则已停用或授权已撤销")
            try:
                rule_definition = json.loads(str(rule["definition_json"]))
                action = rule_definition["action"]
            except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
                raise WorkflowAuthorizationError("自动化工作流动作记录无效") from exc
            if (not isinstance(action, dict) or action.get("type") != "start_workflow"
                    or action.get("workflow_id") is None or action.get("workflow_version") is None):
                raise WorkflowAuthorizationError("自动化规则未绑定有效工作流")
            self._require_skill_tx()
            workflow = self.store.connection.execute(
                """SELECT w.*, v.definition_json FROM workflows w JOIN workflow_versions v
                       ON v.workflow_id = w.workflow_id AND v.version = w.version
                   WHERE w.workflow_id = ? AND w.deleted_at_utc IS NULL""",
                (str(action["workflow_id"]),),
            ).fetchone()
            if (workflow is None or not bool(workflow["enabled"])
                    or workflow["authorized_version"] != workflow["version"]
                    or int(workflow["version"]) != int(action["workflow_version"])):
                raise WorkflowAuthorizationError("规则所指工作流已停用、改版或授权失效")
            definition = validate_definition(json.loads(str(workflow["definition_json"])), self.store)
            run_id = str(uuid.uuid4())
            return self._create_run_tx(
                workflow, definition, run_id=run_id, source_kind="automation", source_id=rule_run_id,
                source_rule_id=str(rule["rule_id"]), source_rule_version=int(rule["version"]),
                source_rule_run_id=rule_run_id,
            )

    def _create_run_tx(
        self, workflow: sqlite3.Row | Mapping[str, Any], definition: Mapping[str, Any], *,
        run_id: str, source_kind: str, source_id: str, source_rule_id: str | None = None,
        source_rule_version: int | None = None, source_rule_run_id: str | None = None,
    ) -> str:
        active = self.store.connection.execute(
            "SELECT COUNT(*) FROM workflow_runs WHERE state IN ('queued','running','awaiting_approval')"
        ).fetchone()[0]
        if int(active) >= MAX_ACTIVE_RUNS:
            raise WorkflowAuthorizationError("本地活动工作流已达到有限队列上限，请稍后重试")
        if source_kind == "manual":
            duplicate = self.store.connection.execute(
                """SELECT 1 FROM workflow_runs WHERE workflow_id = ?
                   AND state IN ('queued','running','awaiting_approval') LIMIT 1""",
                (workflow["workflow_id"],),
            ).fetchone()
            if duplicate is not None:
                raise WorkflowAuthorizationError("该工作流已有活动运行，不能重复启动")
        timestamp = _utc_iso()
        version = int(workflow["version"])
        definition_json = _json(definition)
        self.store.connection.execute(
            """INSERT INTO workflow_runs
               (run_id, workflow_id, workflow_name, workflow_version, definition_json,
                source_kind, source_id, source_rule_id, source_rule_version, source_rule_run_id,
                state, created_at_utc)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'queued', ?)""",
            (run_id, workflow["workflow_id"], workflow["name"], version, definition_json,
             source_kind, source_id, source_rule_id, source_rule_version, source_rule_run_id, timestamp),
        )
        self.store.connection.execute(
            """INSERT INTO workflow_config_events
               (workflow_id, workflow_version, event_name, occurred_at_utc, details_json)
               VALUES (?, ?, 'run_authorization_boundary', ?, ?)""",
            (workflow["workflow_id"], version, timestamp, _json({"run_id": run_id})),
        )
        for order, step in enumerate(definition["steps"]):
            self.store.connection.execute(
                """INSERT INTO workflow_run_steps
                   (run_id, step_id, step_order, workflow_version, step_type, step_json, state)
                   VALUES (?, ?, ?, ?, ?, ?, 'pending')""",
                (run_id, step["id"], order, version, step["type"], _json(step)),
            )
        _event_tx(self.store.connection, run_id, "queued", "run_created", details={
            "source_kind": source_kind, "workflow_version": version,
            "step_count": len(definition["steps"]),
        })
        return run_id

    def run(self, run_id: str) -> dict[str, Any] | None:
        row = self.store.connection.execute("SELECT * FROM workflow_runs WHERE run_id = ?", (run_id,)).fetchone()
        if row is None:
            return None
        result = _run_dict(row)
        result["steps"] = self.run_steps(run_id)
        return result

    def list_runs(
        self, workflow_id: str | None = None, limit: int = 100, *,
        connection: sqlite3.Connection | None = None, summary_only: bool = False,
    ) -> list[dict[str, Any]]:
        limit = max(1, min(int(limit), 500))
        db = connection or self.store.connection
        columns = (
            "run_id, workflow_id, workflow_version, state, created_at_utc, started_at_utc, ended_at_utc"
            if summary_only else "*"
        )
        if workflow_id is None:
            rows = db.execute(
                f"SELECT {columns} FROM workflow_runs ORDER BY created_at_utc DESC, run_id DESC LIMIT ?", (limit,),
            ).fetchall()
        else:
            rows = db.execute(
                f"SELECT {columns} FROM workflow_runs WHERE workflow_id = ? "
                "ORDER BY created_at_utc DESC, run_id DESC LIMIT ?",
                (workflow_id, limit),
            ).fetchall()
        return [dict(row) if summary_only else _run_dict(row) for row in rows]

    def attention_run_state(
        self, run_id: str, *, connection: sqlite3.Connection | None = None,
    ) -> dict[str, Any] | None:
        """Read only bounded workflow state fields for the proactive inbox."""
        if not isinstance(run_id, str) or not 1 <= len(run_id) <= 64:
            return None
        db = connection or self.store.connection
        row = db.execute(
            "SELECT run_id, workflow_id, workflow_version, state, created_at_utc, started_at_utc, ended_at_utc "
            "FROM workflow_runs WHERE run_id = ?", (run_id,),
        ).fetchone()
        return dict(row) if row is not None else None

    def latest_attention_event_time(
        self, run_id: str, *, connection: sqlite3.Connection | None = None,
    ) -> str | None:
        """Return the newest state-event timestamp without reading event details."""
        if not isinstance(run_id, str) or not 1 <= len(run_id) <= 64:
            return None
        db = connection or self.store.connection
        row = db.execute(
            "SELECT occurred_at_utc FROM workflow_events WHERE run_id = ? "
            "ORDER BY event_id DESC LIMIT 1", (run_id,),
        ).fetchone()
        return str(row[0]) if row is not None and isinstance(row[0], str) else None

    def run_steps(self, run_id: str) -> list[dict[str, Any]]:
        result = []
        for row in self.store.connection.execute(
            "SELECT * FROM workflow_run_steps WHERE run_id = ? ORDER BY step_order", (run_id,),
        ).fetchall():
            item = dict(row)
            try:
                item["step"] = json.loads(str(item["step_json"]))
            except (TypeError, ValueError, json.JSONDecodeError):
                item["step"] = {"id": item["step_id"], "type": item["step_type"], "state": "unknown"}
            try:
                item["result"] = json.loads(str(item["result_json"])) if item["result_json"] else None
            except (TypeError, ValueError, json.JSONDecodeError):
                item["result"] = {"state": "unknown"}
            result.append(item)
        return result

    def events(self, run_id: str) -> list[dict[str, Any]]:
        return [dict(row) for row in self.store.connection.execute(
            "SELECT * FROM workflow_events WHERE run_id = ? ORDER BY occurred_at_utc, event_id", (run_id,),
        ).fetchall()]

    def pending_approvals(self, *, now_epoch: float | None = None) -> list[dict[str, Any]]:
        now = _utc_iso(now_epoch)
        expired = self.store.connection.execute(
            "SELECT approval_id, run_id, step_id FROM workflow_approvals WHERE status = 'pending' AND expires_at_utc <= ?",
            (now,),
        ).fetchall()
        if expired:
            with _immediate(self.store.connection):
                for approval in expired:
                    changed = self.store.connection.execute(
                        """UPDATE workflow_approvals SET status = 'expired', decided_at_utc = ?,
                               decision_reason = 'approval_expired'
                           WHERE approval_id = ? AND status = 'pending'""",
                        (now, approval["approval_id"]),
                    ).rowcount
                    if not changed:
                        continue
                    self.store.connection.execute(
                        """UPDATE workflow_run_steps SET state = 'needs_review', ended_at_utc = ?,
                               failure_reason = 'approval_expired', verification_status = 'required'
                           WHERE run_id = ? AND step_id = ? AND state = 'awaiting_approval'""",
                        (now, approval["run_id"], approval["step_id"]),
                    )
                    self._cancel_pending_steps_tx(str(approval["run_id"]), now)
                    self.store.connection.execute(
                        """UPDATE workflow_runs SET state = 'needs_review', ended_at_utc = ?,
                               owner_worker_id = NULL, failure_reason = 'approval_expired'
                           WHERE run_id = ? AND state = 'awaiting_approval'""",
                        (now, approval["run_id"]),
                    )
                    _event_tx(
                        self.store.connection, str(approval["run_id"]), "needs_review",
                        "approval_expired", step_id=str(approval["step_id"]),
                        previous_state="awaiting_approval",
                        details={"approval_id": str(approval["approval_id"])},
                    )
        rows = self.store.connection.execute(
            """SELECT a.*, r.workflow_name, r.workflow_version, s.step_order, s.step_json
               FROM workflow_approvals a JOIN workflow_runs r ON r.run_id = a.run_id
               JOIN workflow_run_steps s ON s.run_id = a.run_id AND s.step_id = a.step_id
               WHERE a.status = 'pending' AND a.expires_at_utc > ? AND r.state = 'awaiting_approval'
               ORDER BY a.requested_at_utc, a.approval_id""",
            (now,),
        ).fetchall()
        return [_approval_dict(row) for row in rows]

    def decide_approval(
        self, approval_id: str, *, approved: bool, decided_by: str = "user",
        now_epoch: float | None = None,
    ) -> str:
        if type(approved) is not bool:
            raise ValueError("审批结果必须是批准或拒绝")
        actor = _text(decided_by, "审批者", 80)
        now = _utc_iso(now_epoch)
        invalid_reason: str | None = None
        run_id: str | None = None
        with _immediate(self.store.connection):
            approval = self.store.connection.execute(
                "SELECT * FROM workflow_approvals WHERE approval_id = ?", (approval_id,),
            ).fetchone()
            if approval is None or approval["status"] != "pending" or approval["consumed_at_utc"] is not None:
                if approval is not None and approval["status"] in {"cancelled", "superseded"}:
                    reason = str(approval["decision_reason"] or "authorization_changed")
                    raise WorkflowAuthorizationError(
                        f"该审批已因工作流授权变化而失效（{reason}）；请重新预览并确认当前完整计划"
                    )
                raise WorkflowAuthorizationError("审批不存在、已处理或已被消费")
            run = self.store.connection.execute(
                "SELECT * FROM workflow_runs WHERE run_id = ?", (approval["run_id"],),
            ).fetchone()
            step = self.store.connection.execute(
                "SELECT * FROM workflow_run_steps WHERE run_id = ? AND step_id = ?",
                (approval["run_id"], approval["step_id"]),
            ).fetchone()
            if run is None or step is None or run["state"] != "awaiting_approval" or step["state"] != "awaiting_approval":
                raise WorkflowAuthorizationError("该工作流已不再等待此审批")
            run_id = str(approval["run_id"])
            invalid_reason = self._run_authorization_failure_tx(run)
            if invalid_reason is not None:
                self._stop_run_for_authorization_tx(
                    run, invalid_reason, event_name="approval_rejected_after_authorization_change",
                )
            elif str(approval["expires_at_utc"]) <= now:
                self.store.connection.execute(
                    "UPDATE workflow_approvals SET status = 'expired', decided_at_utc = ?, decided_by = ? WHERE approval_id = ?",
                    (now, actor, approval_id),
                )
                self.store.connection.execute(
                    """UPDATE workflow_run_steps SET state = 'needs_review', ended_at_utc = ?,
                           failure_reason = 'approval_expired', verification_status = 'required'
                       WHERE run_id = ? AND step_id = ?""",
                    (now, approval["run_id"], approval["step_id"]),
                )
                self.store.connection.execute(
                    "UPDATE workflow_runs SET state = 'needs_review', ended_at_utc = ?, owner_worker_id = NULL, failure_reason = 'approval_expired' WHERE run_id = ?",
                    (now, approval["run_id"]),
                )
                self._cancel_pending_steps_tx(str(approval["run_id"]), now)
                _event_tx(self.store.connection, str(approval["run_id"]), "needs_review", "approval_expired",
                          step_id=str(approval["step_id"]), previous_state="awaiting_approval",
                          details={"approval_id": approval_id})
            elif approved:
                self.store.connection.execute(
                    """UPDATE workflow_approvals SET status = 'approved', decided_at_utc = ?, decided_by = ?
                       WHERE approval_id = ? AND status = 'pending' AND consumed_at_utc IS NULL""",
                    (now, actor, approval_id),
                )
                self.store.connection.execute(
                    """UPDATE workflow_run_steps SET state = 'completed', ended_at_utc = ?,
                           result_json = ?, verification_status = 'confirmed'
                       WHERE run_id = ? AND step_id = ?""",
                    (now, _json({"approval_id": approval_id, "decision": "approved"}),
                     approval["run_id"], approval["step_id"]),
                )
                self.store.connection.execute(
                    "UPDATE workflow_runs SET state = 'queued', owner_worker_id = NULL, failure_reason = NULL WHERE run_id = ?",
                    (approval["run_id"],),
                )
                _event_tx(self.store.connection, str(approval["run_id"]), "queued", "approval_approved",
                          step_id=str(approval["step_id"]), previous_state="awaiting_approval",
                          details={"approval_id": approval_id, "decided_by": actor})
            else:
                self.store.connection.execute(
                    """UPDATE workflow_approvals SET status = 'rejected', decided_at_utc = ?, decided_by = ?,
                           decision_reason = 'user_rejected' WHERE approval_id = ?""",
                    (now, actor, approval_id),
                )
                self.store.connection.execute(
                    """UPDATE workflow_run_steps SET state = 'cancelled', ended_at_utc = ?,
                           result_json = ?, verification_status = 'not_required'
                       WHERE run_id = ? AND step_id = ?""",
                    (now, _json({"approval_id": approval_id, "decision": "rejected"}),
                     approval["run_id"], approval["step_id"]),
                )
                self._cancel_pending_steps_tx(str(approval["run_id"]), now)
                self.store.connection.execute(
                    "UPDATE workflow_runs SET state = 'cancelled', ended_at_utc = ?, owner_worker_id = NULL, failure_reason = 'approval_rejected' WHERE run_id = ?",
                    (now, approval["run_id"]),
                )
                _event_tx(self.store.connection, str(approval["run_id"]), "cancelled", "approval_rejected",
                          step_id=str(approval["step_id"]), previous_state="awaiting_approval",
                          details={"approval_id": approval_id, "decided_by": actor})
        if invalid_reason is not None:
            raise WorkflowAuthorizationError(
                f"审批不能继续：工作流授权已失效（{invalid_reason}）；请对当前完整计划重新预览并确认"
            )
        assert run_id is not None
        return run_id

    def cancel(self, run_id: str) -> str:
        now = _utc_iso()
        with _immediate(self.store.connection):
            run = self.store.connection.execute("SELECT * FROM workflow_runs WHERE run_id = ?", (run_id,)).fetchone()
            if run is None:
                raise ValueError("工作流运行记录不存在")
            state = str(run["state"])
            if state in TERMINAL_RUN_STATES:
                raise WorkflowAuthorizationError("该工作流运行已经结束")
            if state in {"queued", "awaiting_approval"}:
                self.store.connection.execute(
                    "UPDATE workflow_approvals SET status = 'cancelled', decided_at_utc = ?, decision_reason = 'workflow_cancelled' WHERE run_id = ? AND status = 'pending'",
                    (now, run_id),
                )
                self._cancel_pending_steps_tx(run_id, now)
                self.store.connection.execute(
                    "UPDATE workflow_runs SET state = 'cancelled', cancel_requested = 1, ended_at_utc = ?, owner_worker_id = NULL WHERE run_id = ?",
                    (now, run_id),
                )
                _event_tx(self.store.connection, run_id, "cancelled", "run_cancelled_before_next_step",
                          previous_state=state, details={"unstarted_steps_cancelled": True})
                return "cancelled"
            self.store.connection.execute(
                "UPDATE workflow_runs SET cancel_requested = 1 WHERE run_id = ? AND state = 'running'", (run_id,),
            )
            running = self.store.connection.execute(
                "SELECT result_json FROM workflow_run_steps WHERE run_id = ? AND step_type = 'workspace_launch' AND state = 'running'",
                (run_id,),
            ).fetchone()
            if running is not None and running["result_json"]:
                try:
                    result = json.loads(str(running["result_json"]))
                    workspace_run_id = result.get("workspace_run_id") if isinstance(result, dict) else None
                except (TypeError, ValueError, json.JSONDecodeError):
                    workspace_run_id = None
                if workspace_run_id:
                    self.store.connection.execute(
                        "UPDATE workspace_runs SET cancellation_requested = 1 WHERE run_id = ?",
                        (workspace_run_id,),
                    )
            _event_tx(self.store.connection, run_id, "running", "cancel_requested",
                      previous_state="running", details={"current_step_may_finish": True})
            return "cancel_requested"

    def recover_abandoned(self) -> list[str]:
        """Recover only runs whose recorded OS lock is proven dead."""
        candidates = self.store.connection.execute(
            "SELECT run_id, owner_worker_id FROM workflow_runs WHERE state = 'running'"
        ).fetchall()
        recovered: list[str] = []
        for candidate in candidates:
            worker_id = candidate["owner_worker_id"]
            if not isinstance(worker_id, str):
                run_id = str(candidate["run_id"])
                with _immediate(self.store.connection):
                    current = self.store.connection.execute(
                        "SELECT state FROM workflow_runs WHERE run_id = ? AND state = 'running' AND owner_worker_id IS NULL",
                        (run_id,),
                    ).fetchone()
                    if current is None:
                        continue
                    now = _utc_iso()
                    step = self.store.connection.execute(
                        """SELECT * FROM workflow_run_steps WHERE run_id = ?
                           AND state IN ('claimed','running') ORDER BY step_order LIMIT 1""", (run_id,),
                    ).fetchone()
                    if step is not None:
                        self.store.connection.execute(
                            """UPDATE workflow_run_steps SET state = 'needs_review', ended_at_utc = ?,
                                   failure_reason = 'worker_owner_missing', verification_status = 'required'
                               WHERE run_id = ? AND step_id = ?""", (now, run_id, step["step_id"]),
                        )
                        self._skip_remaining_steps_tx(run_id, str(step["step_id"]), now)
                    self.store.connection.execute(
                        """UPDATE workflow_runs SET state = 'needs_review', ended_at_utc = ?,
                               failure_reason = 'worker_owner_missing' WHERE run_id = ?""", (now, run_id),
                    )
                    _event_tx(self.store.connection, run_id, "needs_review", "worker_identity_missing",
                              previous_state="running", details={"result": "unknown"})
                recovered.append(run_id)
                continue
            try:
                live = WorkerFileLock.owner_is_live(self.store.database_path, worker_id)
            except ValueError:
                live = None
            if live is not False:
                continue
            run_id = str(candidate["run_id"])
            with _immediate(self.store.connection):
                run = self.store.connection.execute(
                    "SELECT * FROM workflow_runs WHERE run_id = ? AND state = 'running' AND owner_worker_id = ?",
                    (run_id, worker_id),
                ).fetchone()
                if run is None or WorkerFileLock.owner_is_live(self.store.database_path, worker_id) is not False:
                    continue
                step = self.store.connection.execute(
                    """SELECT * FROM workflow_run_steps WHERE run_id = ?
                       AND state IN ('claimed','running') ORDER BY step_order LIMIT 1""", (run_id,),
                ).fetchone()
                now = _utc_iso()
                authorization_failure = self._run_authorization_failure_tx(run)
                if authorization_failure is not None:
                    if step is None or step["state"] == "claimed":
                        self._stop_run_for_authorization_tx(
                            run, authorization_failure,
                            current_step_id=str(step["step_id"]) if step is not None else None,
                            stop_running_step=step is not None,
                        )
                        recovered.append(run_id)
                        continue
                    if step["step_type"] in {"notification", "record_event", "execution_summary"}:
                        activity = self.store.connection.execute(
                            "SELECT 1 FROM workflow_activities WHERE run_id = ? AND step_id = ?",
                            (run_id, step["step_id"]),
                        ).fetchone()
                    else:
                        activity = None
                    if activity is not None:
                        self.store.connection.execute(
                            """UPDATE workflow_run_steps SET state = 'completed', ended_at_utc = ?,
                                   result_json = ?, verification_status = 'confirmed'
                               WHERE run_id = ? AND step_id = ? AND state = 'running'""",
                            (now, _json({"activity_persisted_before_authorization_revocation": True}),
                             run_id, step["step_id"]),
                        )
                        self._stop_run_for_authorization_tx(run, authorization_failure)
                        _event_tx(
                            self.store.connection, run_id, "skipped",
                            "recovery_preserved_persisted_step_after_authorization_revocation",
                            step_id=str(step["step_id"]), previous_state="running",
                            details={"reason": authorization_failure, "old_worker_id": worker_id},
                        )
                    else:
                        state = self._mark_needs_review_tx(
                            run_id, step, worker_id, now,
                            failure_reason="workflow_authorization_revoked_result_unknown",
                        )
                        self.store.connection.execute(
                            """UPDATE workflow_approvals SET status = ?, decided_at_utc = ?,
                                   decided_by = 'system', decision_reason = ?
                               WHERE run_id = ? AND status IN ('pending','approved')
                                 AND consumed_at_utc IS NULL""",
                            ("superseded" if authorization_failure == "workflow_version_changed" else "cancelled",
                             now, authorization_failure, run_id),
                        )
                        _event_tx(
                            self.store.connection, run_id, state,
                            "recovery_stopped_after_authorization_revocation",
                            step_id=str(step["step_id"]), previous_state="running",
                            details={"reason": authorization_failure, "old_worker_id": worker_id,
                                     "result": "unknown"},
                        )
                    recovered.append(run_id)
                    continue
                if step is None:
                    pending = int(self.store.connection.execute(
                        "SELECT COUNT(*) FROM workflow_run_steps WHERE run_id = ? AND state = 'pending'",
                        (run_id,),
                    ).fetchone()[0])
                    state = "queued" if pending else "completed"
                    self.store.connection.execute(
                        """UPDATE workflow_runs SET state = ?, owner_worker_id = ?,
                               ended_at_utc = CASE WHEN ? = 'completed' THEN ? ELSE ended_at_utc END
                           WHERE run_id = ?""",
                        (state, None, state, now, run_id),
                    )
                    _event_tx(self.store.connection, run_id, state, "recovered_owner_without_active_step",
                              previous_state="running", details={"old_worker_id": worker_id,
                                                                "pending_steps": pending})
                elif step["state"] == "claimed":
                    self.store.connection.execute(
                        """UPDATE workflow_run_steps SET state = 'pending', executor_identity = NULL
                           WHERE run_id = ? AND step_id = ?""", (run_id, step["step_id"]),
                    )
                    self.store.connection.execute(
                        "UPDATE workflow_runs SET state = 'queued', owner_worker_id = NULL WHERE run_id = ?", (run_id,),
                    )
                    state = "queued"
                    _event_tx(self.store.connection, run_id, state, "recovered_before_action_started",
                              step_id=str(step["step_id"]), previous_state="running",
                              details={"old_worker_id": worker_id})
                elif step["step_type"] in {"notification", "record_event", "execution_summary"}:
                    activity = self.store.connection.execute(
                        "SELECT 1 FROM workflow_activities WHERE run_id = ? AND step_id = ?",
                        (run_id, step["step_id"]),
                    ).fetchone()
                    if activity is not None:
                        self.store.connection.execute(
                            """UPDATE workflow_run_steps SET state = 'completed', ended_at_utc = ?,
                                   verification_status = 'confirmed'
                               WHERE run_id = ? AND step_id = ?""", (now, run_id, step["step_id"]),
                        )
                        self.store.connection.execute(
                            "UPDATE workflow_runs SET state = 'queued', owner_worker_id = NULL WHERE run_id = ?",
                            (run_id,),
                        )
                        state = "queued"
                        event_name = "local_activity_reconciled_without_replay"
                    elif int(step["attempt_count"]) < MAX_READONLY_ATTEMPTS:
                        self.store.connection.execute(
                            """UPDATE workflow_run_steps SET state = 'pending', executor_identity = NULL,
                                   ended_at_utc = ?, verification_status = 'unknown'
                               WHERE run_id = ? AND step_id = ?""", (now, run_id, step["step_id"]),
                        )
                        self.store.connection.execute(
                            "UPDATE workflow_runs SET state = 'queued', owner_worker_id = NULL WHERE run_id = ?",
                            (run_id,),
                        )
                        state = "queued"
                        event_name = "idempotent_local_step_safe_retry_queued"
                    else:
                        state = self._mark_needs_review_tx(run_id, step, worker_id, now)
                        event_name = "worker_exit_requires_manual_review"
                    _event_tx(self.store.connection, run_id, state, event_name,
                              step_id=str(step["step_id"]), previous_state="running",
                              details={"old_worker_id": worker_id,
                                       "activity_already_persisted": activity is not None})
                elif step["step_type"] == "approval":
                    self.store.connection.execute(
                        """UPDATE workflow_run_steps SET state = 'pending', executor_identity = NULL,
                               ended_at_utc = ?, verification_status = 'unknown'
                           WHERE run_id = ? AND step_id = ?""", (now, run_id, step["step_id"]),
                    )
                    self.store.connection.execute(
                        "UPDATE workflow_runs SET state = 'queued', owner_worker_id = NULL WHERE run_id = ?",
                        (run_id,),
                    )
                    state = "queued"
                    _event_tx(self.store.connection, run_id, state, "approval_preview_recreated_after_crash",
                              step_id=str(step["step_id"]), previous_state="running",
                              details={"old_worker_id": worker_id, "external_action_started": False})
                elif step["step_type"] in READONLY_STEP_TYPES and int(step["attempt_count"]) < MAX_READONLY_ATTEMPTS:
                    self.store.connection.execute(
                        """UPDATE workflow_run_steps SET state = 'pending', executor_identity = NULL,
                               ended_at_utc = ?, verification_status = 'unknown'
                           WHERE run_id = ? AND step_id = ?""", (now, run_id, step["step_id"]),
                    )
                    self.store.connection.execute(
                        "UPDATE workflow_runs SET state = 'queued', owner_worker_id = NULL WHERE run_id = ?", (run_id,),
                    )
                    state = "queued"
                    _event_tx(self.store.connection, run_id, state, "readonly_step_safe_retry_queued",
                              step_id=str(step["step_id"]), previous_state="running",
                              details={"old_worker_id": worker_id, "attempt_count": int(step["attempt_count"])})
                else:
                    state = self._mark_needs_review_tx(run_id, step, worker_id, now)
                    _event_tx(self.store.connection, run_id, state, "worker_exit_requires_manual_review",
                              step_id=str(step["step_id"]), previous_state="running",
                              details={"old_worker_id": worker_id, "side_effect_may_have_started": True})
                recovered.append(run_id)
        return recovered

    def _mark_needs_review_tx(
        self, run_id: str, step: sqlite3.Row, worker_id: str, now: str,
        *, failure_reason: str = "worker_exit_result_unknown",
    ) -> str:
        self.store.connection.execute(
            """UPDATE workflow_run_steps SET state = 'needs_review', ended_at_utc = ?,
                   failure_reason = ?, verification_status = 'required'
               WHERE run_id = ? AND step_id = ?""", (now, failure_reason, run_id, step["step_id"]),
        )
        self._skip_remaining_steps_tx(run_id, str(step["step_id"]), now)
        self.store.connection.execute(
            """UPDATE workflow_runs SET state = 'needs_review', owner_worker_id = NULL,
                   ended_at_utc = ?, failure_reason = ? WHERE run_id = ?""",
            (now, failure_reason, run_id),
        )
        return "needs_review"

    def pending_runs(self) -> list[str]:
        return [str(row[0]) for row in self.store.connection.execute(
            "SELECT run_id FROM workflow_runs WHERE state = 'queued' ORDER BY created_at_utc, run_id"
        ).fetchall()]

    def workflow_activities(self, limit: int = 100) -> list[dict[str, Any]]:
        return [dict(row) for row in self.store.connection.execute(
            "SELECT * FROM workflow_activities ORDER BY created_at_utc DESC, activity_id DESC LIMIT ?",
            (max(1, min(int(limit), 500)),),
        ).fetchall()]

    def activities_for_run(self, run_id: str) -> list[dict[str, Any]]:
        return [dict(row) for row in self.store.connection.execute(
            """SELECT * FROM workflow_activities WHERE run_id = ?
               ORDER BY created_at_utc, activity_id""",
            (run_id,),
        ).fetchall()]

    def _require_skill_tx(self) -> None:
        row = self.store.connection.execute(
            "SELECT enabled FROM skills WHERE skill_id = ?", (WORKFLOW_SKILL_ID,),
        ).fetchone()
        if row is None or not bool(row["enabled"]):
            raise WorkflowAuthorizationError("工作流技能已停用")

    def _run_authorization_failure_tx(self, run: sqlite3.Row) -> str | None:
        """Check authorization against live configuration inside a write transaction.

        The run snapshot remains immutable for audit, but it is not a durable
        grant. Invalidation events also fence a run if a workflow is disabled
        and then re-enabled before the next worker checkpoint.
        """
        skill = self.store.connection.execute(
            "SELECT enabled FROM skills WHERE skill_id = ?", (WORKFLOW_SKILL_ID,),
        ).fetchone()
        if skill is None or not bool(skill["enabled"]):
            return "workflow_skill_disabled"
        workflow = self.store.connection.execute(
            "SELECT version, enabled, authorized_version, deleted_at_utc FROM workflows WHERE workflow_id = ?",
            (run["workflow_id"],),
        ).fetchone()
        if workflow is None or workflow["deleted_at_utc"] is not None:
            return "workflow_deleted"
        version = int(run["workflow_version"])
        if int(workflow["version"]) != version:
            return "workflow_version_changed"
        if not bool(workflow["enabled"]):
            return "workflow_disabled"
        if workflow["authorized_version"] is None or int(workflow["authorized_version"]) != version:
            return "workflow_authorization_revoked"
        boundary = self.store.connection.execute(
            """SELECT event_id FROM workflow_config_events WHERE workflow_id = ?
               AND event_name = 'run_authorization_boundary' AND details_json = ?
               ORDER BY event_id DESC LIMIT 1""",
            (run["workflow_id"], _json({"run_id": str(run["run_id"])})),
        ).fetchone()
        if boundary is not None:
            revoked = self.store.connection.execute(
                """SELECT event_name FROM workflow_config_events
                   WHERE workflow_id = ? AND event_id > ?
                     AND event_name IN ('disabled', 'definition_updated_approval_invalidated', 'deleted_soft')
                   ORDER BY event_id LIMIT 1""",
                (run["workflow_id"], boundary["event_id"]),
            ).fetchone()
        else:
            # Legacy v8 runs predate this event-ID boundary. Their timestamps
            # may have second precision (or come from a clock change), so any
            # matching invalidation in their workflow history fails closed.
            revoked = self.store.connection.execute(
                """SELECT event_name FROM workflow_config_events
                   WHERE workflow_id = ?
                     AND event_name IN ('disabled', 'definition_updated_approval_invalidated', 'deleted_soft')
                   ORDER BY event_id LIMIT 1""",
                (run["workflow_id"],),
            ).fetchone()
        if revoked is not None:
            return {
                "disabled": "workflow_disabled",
                "definition_updated_approval_invalidated": "workflow_version_changed",
                "deleted_soft": "workflow_deleted",
            }.get(str(revoked["event_name"]), "workflow_authorization_revoked")
        if run["source_kind"] == "automation" and not WorkflowRunner._automation_source_active_tx(
            self.store.connection, run,
        ):
            return "automation_rule_disabled_or_revoked"
        return None

    def _stop_run_for_authorization_tx(
        self, run: sqlite3.Row, reason: str, *, event_name: str = "workflow_authorization_revoked",
        current_step_id: str | None = None, stop_running_step: bool = False,
    ) -> None:
        """Stop work that has not crossed its action commit point; retain history."""
        connection = self.store.connection
        now = _utc_iso()
        approval_status = "superseded" if reason == "workflow_version_changed" else "cancelled"
        connection.execute(
            """UPDATE workflow_approvals SET status = ?, decided_at_utc = ?, decided_by = 'system',
                   decision_reason = ?
               WHERE run_id = ? AND status IN ('pending','approved') AND consumed_at_utc IS NULL""",
            (approval_status, now, reason, run["run_id"]),
        )
        self._cancel_pending_steps_tx(str(run["run_id"]), now)
        if stop_running_step and current_step_id is not None:
            connection.execute(
                """UPDATE workflow_run_steps SET state = 'cancelled', ended_at_utc = ?,
                       failure_reason = ?, verification_status = 'not_required'
                   WHERE run_id = ? AND step_id = ? AND state IN ('claimed','running')""",
                (now, reason, run["run_id"], current_step_id),
            )
        connection.execute(
            """UPDATE workflow_runs SET state = 'skipped', ended_at_utc = ?, owner_worker_id = NULL,
                   failure_reason = ? WHERE run_id = ? AND state IN ('queued','running','awaiting_approval')""",
            (now, reason, run["run_id"]),
        )
        _event_tx(
            connection, str(run["run_id"]), "skipped", event_name,
            step_id=current_step_id, previous_state=str(run["state"]),
            details={"reason": reason, "unstarted_steps_cancelled": True},
        )

    def _invalidate_workflow_runs_tx(self, workflow_id: str, reason: str, *, at: str) -> None:
        """Atomically invalidate unstarted runs while letting committed work finish."""
        connection = self.store.connection
        rows = connection.execute(
            """SELECT * FROM workflow_runs WHERE workflow_id = ?
               AND state IN ('queued','running','awaiting_approval')""",
            (workflow_id,),
        ).fetchall()
        for run in rows:
            run_id = str(run["run_id"])
            if run["state"] in {"queued", "awaiting_approval"}:
                self._stop_run_for_authorization_tx(run, reason)
                continue
            active = connection.execute(
                """SELECT step_id, step_type, state FROM workflow_run_steps WHERE run_id = ?
                   AND state IN ('claimed','running','awaiting_approval') ORDER BY step_order LIMIT 1""",
                (run_id,),
            ).fetchone()
            can_finish = active is not None and active["state"] == "running"
            if active is not None and active["step_type"] == "workspace_launch" and active["state"] == "running":
                consumed = connection.execute(
                    """SELECT 1 FROM workflow_approvals WHERE run_id = ? AND consumed_at_utc IS NOT NULL
                       AND step_id = (SELECT step_id FROM workflow_run_steps WHERE run_id = ?
                           AND step_order = (SELECT step_order - 1 FROM workflow_run_steps
                               WHERE run_id = ? AND step_id = ?)) LIMIT 1""",
                    (run_id, run_id, run_id, active["step_id"]),
                ).fetchone()
                can_finish = consumed is not None
            if active is not None and active["step_type"] == "approval":
                can_finish = False
            if not can_finish:
                self._stop_run_for_authorization_tx(
                    run, reason, current_step_id=str(active["step_id"]) if active else None,
                    stop_running_step=active is not None,
                )
                continue
            # The current operation has already entered its commit region. Do
            # not report cancellation of it; the next claim rechecks this
            # workflow under BEGIN IMMEDIATE and will stop the remaining plan.
            connection.execute(
                """UPDATE workflow_approvals SET status = ?, decided_at_utc = ?, decided_by = 'system',
                       decision_reason = ?
                   WHERE run_id = ? AND status IN ('pending','approved') AND consumed_at_utc IS NULL""",
                ("superseded" if reason == "workflow_version_changed" else "cancelled", at, reason, run_id),
            )
            _event_tx(
                connection, run_id, "running", "workflow_authorization_revoked_current_step_may_finish",
                step_id=str(active["step_id"]), previous_state="running",
                details={"reason": reason, "next_unstarted_step_blocked": True},
            )

    def _config_event_tx(self, workflow_id: str, version: int, event: str, details: Mapping[str, Any]) -> None:
        self.store.connection.execute(
            """INSERT INTO workflow_config_events
               (workflow_id, workflow_version, event_name, occurred_at_utc, details_json)
               VALUES (?, ?, ?, ?, ?)""",
            (workflow_id, version, event, _utc_iso(), _json(dict(details))),
        )

    def _cancel_pending_steps_tx(self, run_id: str, now: str) -> None:
        self.store.connection.execute(
            """UPDATE workflow_run_steps SET state = 'cancelled', ended_at_utc = ?,
                   verification_status = 'not_required'
               WHERE run_id = ? AND state IN ('pending','claimed','awaiting_approval')""",
            (now, run_id),
        )

    def _skip_remaining_steps_tx(self, run_id: str, failed_step_id: str, now: str) -> None:
        failed_order = self.store.connection.execute(
            "SELECT step_order FROM workflow_run_steps WHERE run_id = ? AND step_id = ?",
            (run_id, failed_step_id),
        ).fetchone()
        if failed_order is None:
            return
        self.store.connection.execute(
            """UPDATE workflow_run_steps SET state = 'skipped', ended_at_utc = ?,
                   failure_reason = 'earlier_step_not_completed'
               WHERE run_id = ? AND step_order > ? AND state = 'pending'""",
            (now, run_id, failed_order["step_order"]),
        )


def _approval_dict(row: sqlite3.Row | Mapping[str, Any]) -> dict[str, Any]:
    result = dict(row)
    for target, source in (("target", "target_json"), ("required_permissions", "required_permissions_json")):
        try:
            result[target] = json.loads(str(result[source]))
        except (KeyError, TypeError, ValueError, json.JSONDecodeError):
            result[target] = {"state": "unknown"} if target == "target" else []
    try:
        result["step"] = json.loads(str(result["step_json"])) if result.get("step_json") else {}
    except (TypeError, ValueError, json.JSONDecodeError):
        result["step"] = {"state": "unknown"}
    return result


class WorkflowRunner:
    """Single-run executor. A process lock plus SQLite ownership fences every commit."""

    def __init__(
        self, database_path: Path, *, sample_interval_seconds: int = 10,
        launcher: Any | None = None, approval_ttl_seconds: int = APPROVAL_TTL_SECONDS,
    ) -> None:
        self.database_path = Path(database_path)
        self.sample_interval_seconds = max(1, int(sample_interval_seconds))
        self.launcher = launcher or WindowsApplicationLauncher()
        self.approval_ttl_seconds = max(60, min(int(approval_ttl_seconds), 86400))

    def run_to_checkpoint(self, run_id: str) -> dict[str, Any]:
        """Run until completion, a durable approval checkpoint, or a safe stop."""
        store = LocalStore(self.database_path)
        tasks = TaskService(store, self.sample_interval_seconds)
        service = WorkflowService(store, tasks)
        lock = WorkerFileLock(self.database_path)
        generation: int | None = None
        active_step: dict[str, Any] | None = None
        try:
            if not lock.acquire():
                return {"run_id": run_id, "state": "owned_elsewhere"}
            generation = self._claim_run(service, run_id, lock)
            if generation is None:
                return self._state_summary(service, run_id)
            while True:
                claim = self._claim_next_step(service, run_id, lock, generation)
                if claim is None:
                    return self._state_summary(service, run_id)
                active_step = claim
                if not self._begin_step(service, run_id, active_step, lock, generation):
                    return self._state_summary(service, run_id)
                kind = str(active_step["type"])
                if kind == "approval":
                    preview = WorkspaceService(tasks).prepare_launch(str(active_step["workspace_id"]))
                    self._await_approval(service, run_id, active_step, preview, lock, generation)
                    return self._state_summary(service, run_id)
                if kind in {"notification", "record_event", "execution_summary"}:
                    self._commit_local_activity(service, run_id, active_step, lock, generation)
                    active_step = None
                    continue
                if kind == "workspace_launch":
                    disposition = self._execute_workspace_launch(
                        service, tasks, run_id, active_step, lock, generation,
                    )
                    if disposition == "awaiting_approval":
                        return self._state_summary(service, run_id)
                    active_step = None
                    continue
                result = self._execute_readonly(tasks, active_step)
                self._finish_step(service, run_id, active_step, lock, generation,
                                  state="completed", result=result, verification="confirmed")
                active_step = None
        except BaseException as exc:
            # Do not persist arbitrary exception text. Once a workspace launch
            # request was issued, its outcome is uncertain and is never replayed.
            if active_step is not None:
                current = self._step_marker(store, run_id, str(active_step["id"]))
                launched = bool(current and current.get("workspace_run_id"))
                state = "needs_review" if active_step.get("type") == "workspace_launch" and launched else "failed"
                reason = "external_operation_result_unknown" if state == "needs_review" else _error_category(exc)
                self._finish_step(
                    service, run_id, active_step, lock, generation or -1, state=state,
                    result={"state": "unknown"} if state == "needs_review" else {"error_category": reason},
                    failure_reason=reason, verification="required" if state == "needs_review" else "confirmed",
                )
            return self._state_summary(service, run_id)
        finally:
            lock.release()
            store.close()

    def _claim_run(self, service: WorkflowService, run_id: str, lock: WorkerFileLock) -> int | None:
        connection = service.store.connection
        with _immediate(connection):
            row = connection.execute("SELECT * FROM workflow_runs WHERE run_id = ?", (run_id,)).fetchone()
            if row is None or row["state"] != "queued":
                return None
            if bool(row["cancel_requested"]):
                now = _utc_iso()
                service._cancel_pending_steps_tx(run_id, now)
                connection.execute(
                    "UPDATE workflow_runs SET state = 'cancelled', ended_at_utc = ? WHERE run_id = ?",
                    (now, run_id),
                )
                _event_tx(connection, run_id, "cancelled", "cancelled_before_claim", previous_state="queued")
                return None
            reason = service._run_authorization_failure_tx(row)
            if reason is not None:
                self._terminal_unstarted_tx(service, row, "skipped", reason)
                return None
            admission = CoordinationService.claim_job_tx(
                connection, "workflow", run_id, owner_id=lock.worker_id,
                max_sample_age_seconds=max(15, service.tasks.sample_interval_seconds * 3),
            )
            if not admission.admitted:
                return None
            generation = int(row["ownership_generation"]) + 1
            timestamp = _utc_iso()
            connection.execute(
                """UPDATE workflow_runs SET state = 'running', owner_worker_id = ?, ownership_generation = ?,
                       started_at_utc = COALESCE(started_at_utc, ?), failure_reason = NULL
                   WHERE run_id = ? AND state = 'queued'""",
                (lock.worker_id, generation, timestamp, run_id),
            )
            _event_tx(connection, run_id, "running", "run_claimed",
                      previous_state="queued", worker_id=lock.worker_id,
                      details={"claim_point": "sqlite_immediate_transaction", "generation": generation})
            return generation

    @staticmethod
    def _terminal_unstarted_tx(
        service: WorkflowService, row: sqlite3.Row, state: str, reason: str,
    ) -> None:
        if state == "skipped":
            service._stop_run_for_authorization_tx(row, reason, event_name="run_start_rejected")
            return
        run_id = str(row["run_id"])
        now = _utc_iso()
        service._cancel_pending_steps_tx(run_id, now)
        service.store.connection.execute(
            "UPDATE workflow_runs SET state = ?, ended_at_utc = ?, failure_reason = ? WHERE run_id = ?",
            (state, now, reason, run_id),
        )
        _event_tx(service.store.connection, run_id, state, "run_start_rejected", previous_state="queued",
                  details={"reason": reason})

    @staticmethod
    def _automation_source_active_tx(connection: sqlite3.Connection, run: sqlite3.Row) -> bool:
        rule = connection.execute(
            "SELECT * FROM automation_rules WHERE rule_id = ?", (run["source_rule_id"],),
        ).fetchone()
        settings = connection.execute(
            "SELECT enabled FROM automation_settings WHERE singleton_id = 1"
        ).fetchone()
        skill = connection.execute(
            "SELECT enabled FROM skills WHERE skill_id = 'automation.rules'"
        ).fetchone()
        return bool(
            rule is not None and rule["deleted_at_utc"] is None and bool(rule["enabled"])
            and int(rule["version"]) == int(run["source_rule_version"])
            and rule["authorized_version"] == rule["version"]
            and settings is not None and bool(settings["enabled"])
            and skill is not None and bool(skill["enabled"])
        )

    def _claim_next_step(
        self, service: WorkflowService, run_id: str, lock: WorkerFileLock, generation: int,
    ) -> dict[str, Any] | None:
        connection = service.store.connection
        with _immediate(connection):
            run = self._owned_run_tx(connection, run_id, lock, generation)
            if run is None:
                return None
            if bool(run["cancel_requested"]):
                now = _utc_iso()
                service._cancel_pending_steps_tx(run_id, now)
                connection.execute(
                    "UPDATE workflow_runs SET state = 'cancelled', ended_at_utc = ?, owner_worker_id = NULL WHERE run_id = ?",
                    (now, run_id),
                )
                _event_tx(connection, run_id, "cancelled", "cancelled_after_current_step",
                          previous_state="running", worker_id=lock.worker_id,
                          details={"remaining_steps_cancelled": True})
                return None
            reason = service._run_authorization_failure_tx(run)
            if reason is not None:
                service._stop_run_for_authorization_tx(run, reason)
                return None
            step = connection.execute(
                "SELECT * FROM workflow_run_steps WHERE run_id = ? AND state = 'pending' ORDER BY step_order LIMIT 1",
                (run_id,),
            ).fetchone()
            if step is None:
                now = _utc_iso()
                connection.execute(
                    "UPDATE workflow_runs SET state = 'completed', ended_at_utc = ?, owner_worker_id = NULL, result_json = ? WHERE run_id = ?",
                    (now, _json({"all_steps_completed": True}), run_id),
                )
                _event_tx(connection, run_id, "completed", "run_completed",
                          previous_state="running", worker_id=lock.worker_id,
                          details={"all_steps_completed": True})
                return None
            connection.execute(
                """UPDATE workflow_run_steps SET state = 'claimed', executor_identity = ?, ownership_generation = ?
                   WHERE run_id = ? AND step_id = ? AND state = 'pending'""",
                (lock.worker_id, generation, run_id, step["step_id"]),
            )
            _event_tx(connection, run_id, "claimed", "step_claimed", step_id=str(step["step_id"]),
                      previous_state="pending", worker_id=lock.worker_id,
                      details={"step_order": int(step["step_order"]), "step_type": str(step["step_type"]),
                               "generation": generation})
            return json.loads(str(step["step_json"]))

    def _begin_step(
        self, service: WorkflowService, run_id: str, step: Mapping[str, Any],
        lock: WorkerFileLock, generation: int,
    ) -> bool:
        connection = service.store.connection
        with _immediate(connection):
            run = self._owned_run_tx(connection, run_id, lock, generation)
            row = connection.execute(
                "SELECT state, step_order FROM workflow_run_steps WHERE run_id = ? AND step_id = ?",
                (run_id, step["id"]),
            ).fetchone()
            if run is None or row is None or row["state"] != "claimed":
                return False
            reason = service._run_authorization_failure_tx(run)
            if reason is not None:
                service._stop_run_for_authorization_tx(
                    run, reason, current_step_id=str(step["id"]), stop_running_step=True,
                )
                return False
            if bool(run["cancel_requested"]):
                now = _utc_iso()
                connection.execute(
                    "UPDATE workflow_run_steps SET state = 'cancelled', ended_at_utc = ? WHERE run_id = ? AND step_id = ?",
                    (now, run_id, step["id"]),
                )
                service._cancel_pending_steps_tx(run_id, now)
                connection.execute(
                    "UPDATE workflow_runs SET state = 'cancelled', ended_at_utc = ?, owner_worker_id = NULL WHERE run_id = ?",
                    (now, run_id),
                )
                _event_tx(connection, run_id, "cancelled", "cancelled_before_step_execution",
                          step_id=str(step["id"]), previous_state="claimed", worker_id=lock.worker_id)
                return False
            connection.execute(
                """UPDATE workflow_run_steps SET state = 'running', attempt_count = attempt_count + 1,
                       started_at_utc = COALESCE(started_at_utc, ?)
                   WHERE run_id = ? AND step_id = ? AND state = 'claimed'""",
                (_utc_iso(), run_id, step["id"]),
            )
            _event_tx(connection, run_id, "running", "step_execution_started", step_id=str(step["id"]),
                      previous_state="claimed", worker_id=lock.worker_id,
                      details={"step_order": int(row["step_order"]), "step_type": str(step["type"])})
            return True

    def _await_approval(
        self, service: WorkflowService, run_id: str, step: Mapping[str, Any],
        preview: WorkspaceLaunchPreview, lock: WorkerFileLock, generation: int,
    ) -> None:
        target = _approval_target(preview, str(step["prompt"]))
        permissions = _required_permissions(preview)
        workflow_version = int(service.store.connection.execute(
            "SELECT workflow_version FROM workflow_runs WHERE run_id = ?", (run_id,),
        ).fetchone()[0])
        plan_version = _plan_version(workflow_version, target, permissions)
        now = _utc_iso()
        expires = _utc_iso(time.time() + self.approval_ttl_seconds)
        approval_id = str(uuid.uuid4())
        connection = service.store.connection
        with _immediate(connection):
            run = self._owned_run_tx(connection, run_id, lock, generation)
            current = connection.execute(
                "SELECT state FROM workflow_run_steps WHERE run_id = ? AND step_id = ?",
                (run_id, step["id"]),
            ).fetchone()
            if run is None or current is None or current["state"] != "running":
                raise WorkflowAuthorizationError("工作流审批检查点已失去执行所有权")
            reason = service._run_authorization_failure_tx(run)
            if reason is not None:
                service._stop_run_for_authorization_tx(
                    run, reason, current_step_id=str(step["id"]), stop_running_step=True,
                )
                return
            connection.execute(
                """INSERT INTO workflow_approvals
                   (approval_id, run_id, step_id, workflow_version, plan_version, target_json,
                    required_permissions_json, status, requested_at_utc, expires_at_utc)
                   VALUES (?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?)""",
                (approval_id, run_id, step["id"], workflow_version, plan_version,
                 _json(target), _json(permissions), now, expires),
            )
            connection.execute(
                """UPDATE workflow_run_steps SET state = 'awaiting_approval', ended_at_utc = NULL,
                       result_json = ?, verification_status = 'required'
                   WHERE run_id = ? AND step_id = ?""",
                (_json({"approval_id": approval_id, "plan_version": plan_version}), run_id, step["id"]),
            )
            connection.execute(
                "UPDATE workflow_runs SET state = 'awaiting_approval', owner_worker_id = NULL WHERE run_id = ?",
                (run_id,),
            )
            _event_tx(connection, run_id, "awaiting_approval", "approval_checkpoint_created",
                      step_id=str(step["id"]), previous_state="running",
                      details={"approval_id": approval_id, "plan_version": plan_version,
                               "required_permissions": permissions, "expires_at_utc": expires})

    def _execute_readonly(self, tasks: TaskService, step: Mapping[str, Any]) -> dict[str, Any]:
        kind = step["type"]
        if kind == "device_status":
            snapshot: DeviceHealthSnapshot = tasks.device_status.current()
            sample = tasks.store.latest_sample()
            return {
                "state": snapshot.state, "observed_at_utc": snapshot.observed_at_utc.isoformat()
                if snapshot.observed_at_utc else None, "age_seconds": snapshot.age_seconds,
                "reason": snapshot.reason,
                "metrics": ({"cpu_percent": sample["cpu_percent"],
                             "cpu_frequency_ghz": sample["cpu_frequency_ghz"],
                             "memory_percent": sample["memory_percent"],
                             "power_state": sample["power_state"],
                             "sample_time_utc": sample["collected_at_utc"]} if sample else None),
            }
        if kind == "diagnostic_summary":
            summary = TrendAnalyzer(tasks.store, tasks.sample_interval_seconds).summarize()
            return {
                "sample_count": summary["sample_count"],
                "first_sample": summary["first_sample"], "last_sample": summary["last_sample"],
                "event_count": summary["event_count"],
                "cpu_percent": summary["cpu_percent"],
                "cpu_frequency_ghz": summary["cpu_frequency_ghz"],
                "memory_percent": summary["memory_percent"],
                "findings": summary["findings"][:20],
                "source": "local_sqlite_history; rule_based_not_prediction",
            }
        if kind == "workspace_check":
            workspace = tasks.store.workspace(str(step["workspace_id"]))
            if workspace is None:
                return {"exists": False, "state": "missing"}
            items = tasks.store.workspace_items(str(step["workspace_id"]))
            return {"exists": True, "enabled": bool(workspace["enabled"]),
                    "version": int(workspace["version"]), "item_count": len(items),
                    "name": str(workspace["name"])}
        if kind == "authorized_targets_check":
            workspace = tasks.store.workspace(str(step["workspace_id"]))
            if workspace is None:
                return {"exists": False, "targets": []}
            targets: list[dict[str, Any]] = []
            for item in tasks.store.workspace_items(str(step["workspace_id"])):
                target = {"target_type": str(item["target_type"]), "target_id": int(item["target_id"])}
                try:
                    if item["target_type"] == "application":
                        checked = tasks.permissions.check_application_launch("app.launch", int(item["target_id"]))
                        target.update({"authorized": True, "display_name": checked.display_name,
                                       "target_path": checked.executable_path})
                    else:
                        path, _ = tasks.permissions.check_file_directory(
                            "filesystem.open_directory", int(item["target_id"]), "filesystem.open_directory",
                        )
                        target.update({"authorized": True, "target_path": str(path)})
                except (PermissionDenied, ValueError, OSError) as exc:
                    target.update({"authorized": False, "reason_category": _error_category(exc)})
                targets.append(target)
            return {"exists": True, "workspace_enabled": bool(workspace["enabled"]),
                    "targets": targets, "all_authorized": bool(targets) and all(t["authorized"] for t in targets)}
        raise WorkflowValidationError("只读工作流步骤类型无效")

    def _commit_local_activity(
        self, service: WorkflowService, run_id: str, step: Mapping[str, Any],
        lock: WorkerFileLock, generation: int,
    ) -> None:
        connection = service.store.connection
        with _immediate(connection):
            run = self._owned_run_tx(connection, run_id, lock, generation)
            if run is None:
                return
            reason = service._run_authorization_failure_tx(run)
            if reason is not None:
                service._stop_run_for_authorization_tx(
                    run, reason, current_step_id=str(step["id"]), stop_running_step=True,
                )
                return
            row = connection.execute(
                "SELECT state FROM workflow_run_steps WHERE run_id = ? AND step_id = ?",
                (run_id, step["id"]),
            ).fetchone()
            if row is None or row["state"] != "running":
                return
            kind = str(step["type"])
            if kind == "notification":
                activity_type, title, content = "notification", str(step["title"]), str(step["message"])
                source_run_id = run["source_rule_run_id"]
                if run["source_kind"] == "automation" and source_run_id:
                    source = connection.execute(
                        "SELECT trigger_kind, trigger_evidence_json FROM automation_runs WHERE run_id = ?",
                        (source_run_id,),
                    ).fetchone()
                    try:
                        evidence = json.loads(str(source["trigger_evidence_json"])) if source else {}
                    except (TypeError, ValueError, json.JSONDecodeError):
                        evidence = {}
                    event_type = evidence.get("event") if isinstance(evidence, dict) else None
                    if (source is not None and source["trigger_kind"] == "device_event"
                            and event_type in {"severe_anomaly_started", "severe_anomaly_ended", "power_changed"}
                            and CoordinationService.link_device_event_tx(
                                connection, str(event_type), source_kind="workflow", source_id=run_id,
                                occurred_at_utc=str(evidence.get("timestamp_utc", _utc_iso())),
                            )):
                        activity_type = "record_event"
                        title = "设备提醒已归并"
                        content = "此设备事件已在统一提醒中分组展示；工作流步骤执行结果仍保存在本地历史。"
            elif kind == "record_event":
                activity_type, title, content = "record_event", str(step["title"]), str(step["note"])
            else:
                rows = connection.execute(
                    """SELECT state, COUNT(*) AS amount FROM workflow_run_steps
                       WHERE run_id = ? AND step_order < (SELECT step_order FROM workflow_run_steps WHERE run_id = ? AND step_id = ?)
                       GROUP BY state""",
                    (run_id, run_id, step["id"]),
                ).fetchall()
                counts = {str(item["state"]): int(item["amount"]) for item in rows}
                total = int(connection.execute(
                    "SELECT COUNT(*) FROM workflow_run_steps WHERE run_id = ?", (run_id,),
                ).fetchone()[0])
                title = "工作流执行摘要"
                content = f"已完成 {counts.get('completed', 0)} 步；失败 {counts.get('failed', 0)} 步；共 {total} 步。"
                activity_type = "summary"
            now = _utc_iso()
            connection.execute(
                """INSERT OR IGNORE INTO workflow_activities
                   (run_id, step_id, activity_type, title, content, created_at_utc)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (run_id, step["id"], activity_type, title[:100], content[:1000], now),
            )
            result = ({"activity_type": "summary", "step_count": total, "persisted": True}
                      if kind == "execution_summary" else {"activity_type": activity_type, "persisted": True})
            connection.execute(
                """UPDATE workflow_run_steps SET state = 'completed', ended_at_utc = ?, result_json = ?,
                       verification_status = 'confirmed'
                   WHERE run_id = ? AND step_id = ? AND state = 'running'""",
                (now, _json(result), run_id, step["id"]),
            )
            _event_tx(connection, run_id, "completed", "local_activity_saved", step_id=str(step["id"]),
                      previous_state="running", worker_id=lock.worker_id,
                      details={"activity_type": activity_type})

    def _execute_workspace_launch(
        self, service: WorkflowService, tasks: TaskService, run_id: str,
        step: Mapping[str, Any], lock: WorkerFileLock, generation: int,
    ) -> str:
        store = service.store
        # Do not even refresh a stale approved plan. This gate is advisory for
        # early rejection; _consume_approval below is the authoritative,
        # transactionally serialized commit point immediately before launch.
        with _immediate(store.connection):
            owned = self._owned_run_tx(store.connection, run_id, lock, generation)
            current = store.connection.execute(
                "SELECT state FROM workflow_run_steps WHERE run_id = ? AND step_id = ?",
                (run_id, step["id"]),
            ).fetchone()
            if owned is None or current is None or current["state"] != "running":
                return "finished"
            reason = service._run_authorization_failure_tx(owned)
            if reason is not None:
                service._stop_run_for_authorization_tx(
                    owned, reason, current_step_id=str(step["id"]), stop_running_step=True,
                )
                return "finished"
        prior = store.connection.execute(
            "SELECT step_id, step_json FROM workflow_run_steps WHERE run_id = ? AND step_order = "
            "(SELECT step_order - 1 FROM workflow_run_steps WHERE run_id = ? AND step_id = ?)",
            (run_id, run_id, step["id"]),
        ).fetchone()
        if prior is None:
            raise WorkflowAuthorizationError("工作空间启动缺少紧邻的人工审批步骤")
        approval_row = store.connection.execute(
            """SELECT * FROM workflow_approvals WHERE run_id = ? AND step_id = ?
               ORDER BY requested_at_utc DESC LIMIT 1""",
            (run_id, prior["step_id"]),
        ).fetchone()
        if (approval_row is None or approval_row["status"] != "approved"
                or approval_row["consumed_at_utc"] is not None):
            raise WorkflowAuthorizationError("工作空间审批尚未批准、已过期或已被使用")
        try:
            approved_target = json.loads(str(approval_row["target_json"]))
            required = json.loads(str(approval_row["required_permissions_json"]))
        except (TypeError, ValueError, json.JSONDecodeError) as exc:
            raise WorkflowAuthorizationError("审批计划记录损坏") from exc
        run = store.connection.execute(
            "SELECT workflow_version FROM workflow_runs WHERE run_id = ?", (run_id,),
        ).fetchone()
        if run is None or int(approval_row["workflow_version"]) != int(run["workflow_version"]):
            raise WorkflowAuthorizationError("审批绑定的执行计划版本已变化")
        if _plan_version(int(run["workflow_version"]), approved_target, required) != approval_row["plan_version"]:
            raise WorkflowAuthorizationError("审批计划校验值不匹配")

        # Generate a fresh, actual preview before consuming approval. This
        # rechecks the workspace, current app paths, directory grants, and skill.
        workspace = WorkspaceService(tasks)
        current_preview = workspace.prepare_launch(str(step["workspace_id"]))
        current_target = _approval_target(current_preview, str(approved_target.get("prompt", "")))
        current_permissions = _required_permissions(current_preview)
        changed = (
            _plan_comparison(current_target) != _plan_comparison(approved_target)
            or current_permissions != required
        )
        expired = _utc_iso() >= str(approval_row["expires_at_utc"])
        if changed or expired:
            self._discard_preview(workspace, approved_target)
            self._supersede_and_reapprove(
                service, run_id, step, prior, current_preview, lock, generation,
                old_approval_id=str(approval_row["approval_id"]),
            )
            return "awaiting_approval"

        self._discard_preview(workspace, approved_target)
        consumption = self._consume_approval(service, run_id, step, approval_row, lock, generation)
        if consumption == "revoked":
            self._discard_preview(workspace, current_target)
            return "finished"
        if consumption != "consumed":
            self._discard_preview(workspace, current_target)
            raise WorkflowAuthorizationError("审批无法以一次性方式领取")
        request = workspace.approve_launch(current_preview, user_confirmed=True)
        if request is None:
            self._finish_step(service, run_id, step, lock, generation, state="cancelled",
                              result={"category": "workspace_confirmation_cancelled"})
            return "cancelled"
        self._write_step_marker(
            service, run_id, step, lock, generation,
            {"approval_id": approval_row["approval_id"], "workspace_run_id": request.run_id,
             "child_task_id": request.task_id, "phase": "workspace_launch_authorized"},
        )
        outcome = workspace.execute_launch_request(request, self.launcher)
        run_items = [dict(item) for item in store.workspace_run_items(request.run_id)]
        unknown = any(str(item["state"]) == "unknown" for item in run_items)
        result = {
            "workspace_run_id": request.run_id, "state": outcome.get("state", "unknown"),
            "items": {key: int(value) for key, value in outcome.get("items", {}).items()},
            "unknown_items": sum(1 for item in run_items if item["state"] == "unknown"),
        }
        if unknown:
            self._finish_step(service, run_id, step, lock, generation, state="needs_review", result=result,
                              failure_reason="workspace_item_result_unknown", verification="required")
        elif outcome.get("state") == "completed":
            self._finish_step(service, run_id, step, lock, generation, state="completed", result=result,
                              verification="confirmed")
        elif outcome.get("state") == "cancelled":
            self._finish_step(service, run_id, step, lock, generation, state="cancelled", result=result)
        else:
            self._finish_step(service, run_id, step, lock, generation, state="failed", result=result,
                              failure_reason="workspace_launch_failed")
        return "finished"

    @staticmethod
    def _discard_preview(workspace: WorkspaceService, target: Mapping[str, Any]) -> None:
        try:
            preview = _preview_from_target(target)
            workspace.approve_launch(preview, user_confirmed=False)
        except (ValueError, PermissionDenied, KeyError, TypeError):
            # A stale preview remains only as an unapproved local audit item.
            pass

    def _supersede_and_reapprove(
        self, service: WorkflowService, run_id: str, launch_step: Mapping[str, Any],
        approval_step: sqlite3.Row, preview: WorkspaceLaunchPreview,
        lock: WorkerFileLock, generation: int, *, old_approval_id: str,
    ) -> None:
        store = service.store
        workflow_version = int(store.connection.execute(
            "SELECT workflow_version FROM workflow_runs WHERE run_id = ?", (run_id,),
        ).fetchone()[0])
        approval_definition = json.loads(str(approval_step["step_json"]))
        target = _approval_target(preview, str(approval_definition["prompt"]))
        permissions = _required_permissions(preview)
        plan_version = _plan_version(workflow_version, target, permissions)
        now = _utc_iso()
        approval_id = str(uuid.uuid4())
        connection = store.connection
        with _immediate(connection):
            if self._owned_run_tx(connection, run_id, lock, generation) is None:
                raise WorkflowAuthorizationError("重新审批时执行所有权已失效")
            connection.execute(
                """UPDATE workflow_approvals SET status = 'superseded',
                       decision_reason = 'plan_changed_or_expired'
                   WHERE approval_id = ? AND status = 'approved' AND consumed_at_utc IS NULL""",
                (old_approval_id,),
            )
            connection.execute(
                """INSERT INTO workflow_approvals
                   (approval_id, run_id, step_id, workflow_version, plan_version, target_json,
                    required_permissions_json, status, requested_at_utc, expires_at_utc)
                   VALUES (?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?)""",
                (approval_id, run_id, approval_step["step_id"], workflow_version, plan_version,
                 _json(target), _json(permissions), now, _utc_iso(time.time() + self.approval_ttl_seconds)),
            )
            connection.execute(
                """UPDATE workflow_run_steps SET state = 'awaiting_approval', ended_at_utc = NULL,
                       result_json = ?, verification_status = 'required'
                   WHERE run_id = ? AND step_id = ?""",
                (_json({"approval_id": approval_id, "plan_version": plan_version,
                        "reason": "plan_changed_or_expired"}), run_id, approval_step["step_id"]),
            )
            connection.execute(
                """UPDATE workflow_run_steps SET state = 'pending', ended_at_utc = NULL,
                       executor_identity = NULL, result_json = NULL, failure_reason = NULL
                   WHERE run_id = ? AND step_id = ?""",
                (run_id, launch_step["id"]),
            )
            connection.execute(
                "UPDATE workflow_runs SET state = 'awaiting_approval', owner_worker_id = NULL WHERE run_id = ?",
                (run_id,),
            )
            _event_tx(connection, run_id, "awaiting_approval", "material_plan_change_requires_new_approval",
                      step_id=str(approval_step["step_id"]), previous_state="running",
                      details={"approval_id": approval_id, "superseded_approval_id": old_approval_id,
                               "new_plan_version": plan_version})

    def _consume_approval(
        self, service: WorkflowService, run_id: str, step: Mapping[str, Any],
        approval: sqlite3.Row, lock: WorkerFileLock, generation: int,
    ) -> str:
        connection = service.store.connection
        now = _utc_iso()
        with _immediate(connection):
            run = connection.execute("SELECT * FROM workflow_runs WHERE run_id = ?", (run_id,)).fetchone()
            if run is None:
                return "unavailable"
            reason = service._run_authorization_failure_tx(run)
            if reason is not None:
                if run["state"] in ACTIVE_RUN_STATES:
                    service._stop_run_for_authorization_tx(
                        run, reason, current_step_id=str(step["id"]), stop_running_step=True,
                    )
                return "revoked"
            if self._owned_run_tx(connection, run_id, lock, generation) is None:
                return "unavailable"
            current = connection.execute(
                "SELECT state FROM workflow_run_steps WHERE run_id = ? AND step_id = ?",
                (run_id, step["id"]),
            ).fetchone()
            if current is None or current["state"] != "running":
                return "unavailable"
            row = connection.execute(
                "SELECT * FROM workflow_approvals WHERE approval_id = ?", (approval["approval_id"],),
            ).fetchone()
            if (row is None or row["status"] != "approved" or row["consumed_at_utc"] is not None
                    or str(row["expires_at_utc"]) <= now
                    or int(row["workflow_version"]) != int(run["workflow_version"])
                    or row["plan_version"] != approval["plan_version"]):
                return "unavailable"
            changed = connection.execute(
                """UPDATE workflow_approvals SET consumed_at_utc = ?
                   WHERE approval_id = ? AND consumed_at_utc IS NULL""",
                (now, row["approval_id"]),
            ).rowcount
            if not changed:
                return "unavailable"
            # This transaction commit is the authorization submission point.
            # A revocation committed before it blocks this launch. A later
            # revocation blocks every later step, while this one launch may
            # finish and must record its actual result.
            _event_tx(connection, run_id, "running", "approval_consumed_once", step_id=str(step["id"]),
                      previous_state="running", worker_id=lock.worker_id,
                      details={"approval_id": row["approval_id"], "operation": "workspace.launch",
                               "commit_point": "sqlite_immediate_transaction_commit"})
            return "consumed"

    def _write_step_marker(
        self, service: WorkflowService, run_id: str, step: Mapping[str, Any],
        lock: WorkerFileLock, generation: int, marker: Mapping[str, Any],
    ) -> None:
        connection = service.store.connection
        with _immediate(connection):
            if self._owned_run_tx(connection, run_id, lock, generation) is None:
                raise WorkflowAuthorizationError("外部操作前执行所有权已失效")
            row = connection.execute(
                "SELECT state FROM workflow_run_steps WHERE run_id = ? AND step_id = ?",
                (run_id, step["id"]),
            ).fetchone()
            if row is None or row["state"] != "running":
                raise WorkflowAuthorizationError("外部操作步骤不再处于运行状态")
            connection.execute(
                "UPDATE workflow_run_steps SET result_json = ? WHERE run_id = ? AND step_id = ?",
                (_json(dict(marker)), run_id, step["id"]),
            )
            _event_tx(connection, run_id, "running", "external_workspace_request_authorized",
                      step_id=str(step["id"]), previous_state="running", worker_id=lock.worker_id,
                      details={"phase": "authorization_issued", "workspace_run_id": marker.get("workspace_run_id")})

    def _finish_step(
        self, service: WorkflowService, run_id: str, step: Mapping[str, Any],
        lock: WorkerFileLock, generation: int, *, state: str, result: Mapping[str, Any],
        failure_reason: str | None = None, verification: str = "not_required",
    ) -> bool:
        connection = service.store.connection
        now = _utc_iso()
        with _immediate(connection):
            if self._owned_run_tx(connection, run_id, lock, generation) is None:
                return False
            row = connection.execute(
                "SELECT state FROM workflow_run_steps WHERE run_id = ? AND step_id = ?",
                (run_id, step["id"]),
            ).fetchone()
            if row is None or row["state"] != "running":
                return False
            connection.execute(
                """UPDATE workflow_run_steps SET state = ?, ended_at_utc = ?, result_json = ?,
                       failure_reason = ?, verification_status = ?
                   WHERE run_id = ? AND step_id = ? AND state = 'running'""",
                (state, now, _json(dict(result)), failure_reason, verification, run_id, step["id"]),
            )
            _event_tx(connection, run_id, state, f"step_{state}", step_id=str(step["id"]),
                      previous_state="running", worker_id=lock.worker_id,
                      details={"step_type": str(step["type"]), "failure_reason": failure_reason,
                               "verification_status": verification})
            if state in {"failed", "needs_review"}:
                service._skip_remaining_steps_tx(run_id, str(step["id"]), now)
                run_state = "needs_review" if state == "needs_review" else "failed"
                connection.execute(
                    """UPDATE workflow_runs SET state = ?, ended_at_utc = ?, owner_worker_id = NULL,
                           failure_reason = ? WHERE run_id = ?""",
                    (run_state, now, failure_reason, run_id),
                )
                _event_tx(connection, run_id, run_state, "run_stopped_after_step_failure",
                          step_id=str(step["id"]), previous_state="running", worker_id=lock.worker_id,
                          details={"failure_reason": failure_reason})
            elif state == "cancelled":
                service._cancel_pending_steps_tx(run_id, now)
                connection.execute(
                    "UPDATE workflow_runs SET state = 'cancelled', ended_at_utc = ?, owner_worker_id = NULL WHERE run_id = ?",
                    (now, run_id),
                )
                _event_tx(connection, run_id, "cancelled", "run_cancelled_by_step",
                          step_id=str(step["id"]), previous_state="running", worker_id=lock.worker_id)
            return True

    def _owned_run_tx(
        self, connection: sqlite3.Connection, run_id: str, lock: WorkerFileLock, generation: int,
    ) -> sqlite3.Row | None:
        if not lock.held:
            return None
        row = connection.execute("SELECT * FROM workflow_runs WHERE run_id = ?", (run_id,)).fetchone()
        if (row is None or row["state"] != "running" or row["owner_worker_id"] != lock.worker_id
                or int(row["ownership_generation"]) != generation):
            return None
        return row

    @staticmethod
    def _state_summary(service: WorkflowService, run_id: str) -> dict[str, Any]:
        result = service.run(run_id)
        if result is None:
            return {"run_id": run_id, "state": "unknown"}
        return {"run_id": run_id, "state": result["state"],
                "current_step": next((item["step_id"] for item in result["steps"]
                                      if item["state"] in {"claimed", "running", "awaiting_approval"}), None)}

    @staticmethod
    def _step_marker(store: LocalStore, run_id: str, step_id: str) -> dict[str, Any] | None:
        row = store.connection.execute(
            "SELECT result_json FROM workflow_run_steps WHERE run_id = ? AND step_id = ?",
            (run_id, step_id),
        ).fetchone()
        if row is None or not row["result_json"]:
            return None
        try:
            value = json.loads(str(row["result_json"]))
        except (TypeError, ValueError, json.JSONDecodeError):
            return None
        return value if isinstance(value, dict) else None


def _approval_target(preview: WorkspaceLaunchPreview, prompt: str) -> dict[str, Any]:
    return {
        "operation": "workspace.launch", "prompt": prompt,
        "workspace_id": preview.workspace_id, "workspace_name": preview.workspace_name,
        "workspace_version": preview.workspace_version, "device_state": preview.device_state,
        "device_warning": preview.device_warning,
        "items": [
            {"item_index": item.item_index, "target_type": item.target_type,
             "target_id": item.target_id, "display_name": item.display_name,
             "target_path": item.target_path, "state": item.state,
             "result_category": item.result_category, "result_detail": item.result_detail}
            for item in preview.items
        ],
        "preview_run_id": preview.run_id, "preview_task_id": preview.task_id,
    }


def _preview_from_target(target: Mapping[str, Any]) -> WorkspaceLaunchPreview:
    items = tuple(
        WorkspacePlanItem(
            item_index=int(item["item_index"]), target_type=str(item["target_type"]),
            target_id=int(item["target_id"]), display_name=str(item["display_name"]),
            target_path=str(item["target_path"]), state=str(item["state"]),
            result_category=item.get("result_category"), result_detail=str(item.get("result_detail", "")),
        )
        for item in target["items"]
    )
    return WorkspaceLaunchPreview(
        run_id=str(target["preview_run_id"]), task_id=str(target["preview_task_id"]),
        workspace_id=str(target["workspace_id"]), workspace_name=str(target["workspace_name"]),
        workspace_version=int(target["workspace_version"]), device_state=str(target["device_state"]),
        device_warning=str(target["device_warning"]), items=items,
    )


def _required_permissions(preview: WorkspaceLaunchPreview) -> list[str]:
    permissions = {WORKFLOW_PERMISSION, "workspace.launch"}
    for item in preview.items:
        if item.target_type == "application":
            permissions.add("application.launch")
        elif item.target_type == "directory":
            permissions.add("filesystem.open_directory")
    return sorted(permissions)


def _plan_comparison(target: Mapping[str, Any]) -> dict[str, Any]:
    """Exclude only generated preview IDs; retain every visible target and path."""
    return {key: target.get(key) for key in (
        "operation", "prompt", "workspace_id", "workspace_name", "workspace_version",
        "device_state", "device_warning", "items",
    )}


def _plan_version(workflow_version: int, target: Mapping[str, Any], permissions: list[str]) -> str:
    value = _json({"workflow_version": workflow_version,
                   "target": _plan_comparison(target), "required_permissions": permissions})
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _error_category(exc: BaseException) -> str:
    if isinstance(exc, PermissionDenied):
        return "permission_denied"
    if isinstance(exc, TimeoutError):
        return "operation_timeout"
    if isinstance(exc, WorkflowAuthorizationError):
        return "authorization_recheck_failed"
    if isinstance(exc, WorkflowValidationError):
        return "invalid_workflow_step"
    if isinstance(exc, sqlite3.Error):
        return "local_database_error"
    if isinstance(exc, OSError):
        return "local_operation_error"
    return "local_step_error"

