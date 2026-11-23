"""Narrow V1-backed gate for one authorized local one-time schedule.

This module deliberately does not implement a scheduler or an execution queue.
The V1 AutomationRuleService owns occurrence deduplication, resource admission,
worker locking, state transitions, and the actual local action.  Temporary
SQLite constraints keep V1's global scan and FIFO claim inside this lab's
single-rule contract.
"""

from __future__ import annotations

from copy import deepcopy
import ctypes
import json
import os
import re
import sqlite3
from pathlib import Path
import time
from typing import Any

from super_brain.automation_rules import AutomationRuleService, RuleAuthorizationError, _immediate


class OnceScheduleAutomationService(AutomationRuleService):
    """Run only one exact schedule occurrence through V1's real worker path."""

    APPROVED_ACTIONS = frozenset({"record_event", "diagnostic_summary"})
    _GUARD_INDEX = "v2_once_schedule_single_active"
    _GUARD_NAMES = (
        "v2_once_schedule_rule_insert",
        "v2_once_schedule_rule_update",
        "v2_once_schedule_run_insert",
        "v2_once_schedule_run_update",
        "v2_once_schedule_run_delete",
    )

    def __init__(self, store, tasks=None, config=None) -> None:
        super().__init__(store, tasks, config)
        self._armed: dict[str, Any] | None = None
        self._guard_ready = False
        self._ensure_isolated_guards()

    def _ensure_isolated_guards(self) -> None:
        """Install and verify narrow constraints in the disposable SQLite file."""
        connection = self.store.connection
        expected = self._guard_sql()
        names = tuple(expected)
        placeholders = ",".join("?" for _ in names)
        existing = {
            str(row["name"]): str(row["sql"] or "")
            for row in connection.execute(
                f"SELECT name, sql FROM sqlite_master WHERE name IN ({placeholders})", names,
            ).fetchall()
        }
        if not existing:
            if connection.execute(
                "SELECT 1 FROM automation_rules WHERE trigger_type='schedule' LIMIT 1"
            ).fetchone() is not None or connection.execute(
                "SELECT 1 FROM automation_runs LIMIT 1"
            ).fetchone() is not None:
                raise RuntimeError("自动化实验库已有日程或运行事实；拒绝安装新约束")
            with _immediate(connection):
                for statement in expected.values():
                    connection.execute(statement)
        elif set(existing) != set(expected) or any(
            self._normalize_sql(existing[name]) != self._normalize_sql(expected[name])
            for name in expected
        ):
            raise RuntimeError("一次性日程隔离约束缺失或被改变；自动处理保持关闭")
        self._guard_ready = self._guards_present()
        if not self._guard_ready:
            raise RuntimeError("隔离日程约束未完整安装；自动处理保持关闭")
        self._validate_existing_rows()

    @staticmethod
    def _normalize_sql(value: str) -> str:
        return re.sub(r"\s+", " ", value).strip().rstrip(";").casefold()

    def _guard_sql(self) -> dict[str, str]:
        valid_schedule = """json_valid(NEW.definition_json) != 1 OR
            json_extract(NEW.definition_json, '$.trigger.type') IS NOT 'schedule' OR
            json_extract(NEW.definition_json, '$.trigger.schedule_kind') IS NOT 'once' OR
            json_extract(NEW.definition_json, '$.trigger.timezone') IS NOT 'local' OR
            json_extract(NEW.definition_json, '$.action.type') NOT IN ('record_event','diagnostic_summary') OR
            NEW.action_type_v8 NOT IN ('record_event','diagnostic_summary')"""
        valid_occurrence = """NEW.trigger_kind IS NOT 'schedule' OR
            NEW.state NOT IN ('queued','missed','skipped') OR
            NEW.action_type_v8 NOT IN ('record_event','diagnostic_summary') OR
            NOT EXISTS (
                SELECT 1 FROM automation_rules r
                WHERE r.rule_id=NEW.rule_id AND r.trigger_type='schedule'
                  AND r.deleted_at_utc IS NULL AND r.enabled=1
                  AND r.authorized_version=r.version AND r.version=NEW.rule_version
                  AND r.action_type_v8=NEW.action_type_v8
                  AND json_extract(r.definition_json, '$.trigger.schedule_kind')='once'
                  AND NEW.dedupe_key=('schedule:once:' || json_extract(r.definition_json, '$.trigger.local_datetime'))
                  AND json_extract(NEW.trigger_evidence_json, '$.local_occurrence_key')=
                      ('once:' || json_extract(r.definition_json, '$.trigger.local_datetime'))
            )"""
        return {
            self._GUARD_INDEX: (
                f"CREATE UNIQUE INDEX {self._GUARD_INDEX} ON automation_rules(trigger_type) "
                "WHERE trigger_type='schedule'"
            ),
            self._GUARD_NAMES[0]: f"""CREATE TRIGGER {self._GUARD_NAMES[0]}
                BEFORE INSERT ON automation_rules
                WHEN NEW.trigger_type='schedule' AND ({valid_schedule})
                BEGIN SELECT RAISE(ABORT, 'v2 once schedule scope rejected'); END""",
            self._GUARD_NAMES[1]: f"""CREATE TRIGGER {self._GUARD_NAMES[1]}
                BEFORE UPDATE OF trigger_type, definition_json, action_type_v8, deleted_at_utc ON automation_rules
                WHEN (OLD.trigger_type='schedule' AND NEW.trigger_type!='schedule') OR
                     (NEW.trigger_type='schedule' AND NEW.deleted_at_utc IS NULL AND ({valid_schedule})) OR
                     (OLD.trigger_type='schedule' AND NEW.definition_json!=OLD.definition_json AND
                      EXISTS (SELECT 1 FROM automation_schedule_state s WHERE s.rule_id=OLD.rule_id
                              AND s.last_occurrence_key IS NOT NULL))
                BEGIN SELECT RAISE(ABORT, 'v2 once schedule scope rejected'); END""",
            self._GUARD_NAMES[2]: f"""CREATE TRIGGER {self._GUARD_NAMES[2]}
                BEFORE INSERT ON automation_runs WHEN {valid_occurrence}
                BEGIN SELECT RAISE(ABORT, 'v2 once schedule run scope rejected'); END""",
            self._GUARD_NAMES[3]: f"""CREATE TRIGGER {self._GUARD_NAMES[3]}
                BEFORE UPDATE OF run_id, rule_id, rule_version, trigger_kind, dedupe_key, action_type_v8
                ON automation_runs
                WHEN NEW.run_id!=OLD.run_id OR NEW.rule_id!=OLD.rule_id OR
                     NEW.rule_version!=OLD.rule_version OR NEW.trigger_kind!=OLD.trigger_kind OR
                     NEW.dedupe_key!=OLD.dedupe_key OR NEW.action_type_v8!=OLD.action_type_v8
                BEGIN SELECT RAISE(ABORT, 'v2 once schedule run identity is immutable'); END""",
            self._GUARD_NAMES[4]: f"""CREATE TRIGGER {self._GUARD_NAMES[4]}
                BEFORE DELETE ON automation_runs
                BEGIN SELECT RAISE(ABORT, 'v2 once schedule run history is append-only'); END""",
        }

    def _validate_existing_rows(self) -> None:
        schedule_rows = self.store.connection.execute(
            "SELECT rule_id FROM automation_rules WHERE trigger_type='schedule' "
            "AND deleted_at_utc IS NULL ORDER BY rule_id LIMIT 2"
        ).fetchall()
        if len(schedule_rows) > 1:
            raise RuntimeError("自动化实验库存在多条有效日程；自动处理保持关闭")
        rows = self.store.connection.execute(
            "SELECT run_id, rule_id, rule_version, trigger_kind, dedupe_key, action_type_v8, action_type "
            "FROM automation_runs ORDER BY rowid LIMIT 5001"
        ).fetchall()
        if len(rows) > 5000:
            raise RuntimeError("自动化运行历史超过有界核验上限；自动处理保持关闭")
        for run in rows:
            rule = self.get_rule(str(run["rule_id"]))
            if (rule is None or not self._valid_definition(rule["definition"])
                    or str(run["trigger_kind"]) != "schedule"
                    or int(run["rule_version"]) != int(rule["version"])
                    or str(run["action_type_v8"] or run["action_type"])
                    != str(rule["definition"]["action"]["type"])
                    or str(run["dedupe_key"]) != "schedule:once:" + rule["definition"]["trigger"]["local_datetime"]):
                raise RuntimeError("自动化队列存在未获准的运行事实；自动处理保持关闭")

    def _valid_definition(self, definition: Any) -> bool:
        if not isinstance(definition, dict):
            return False
        trigger = definition.get("trigger")
        action = definition.get("action")
        if not isinstance(trigger, dict) or not isinstance(action, dict):
            return False
        try:
            from domain.automation_rule_lab import AutomationRuleLabAdapter
            from super_brain.automation_rules import validate_definition
            normalized = validate_definition(definition, self.store)
            return bool(normalized == definition
                        and AutomationRuleLabAdapter._is_allowed_once_schedule(trigger)
                        and action.get("type") in self.APPROVED_ACTIONS)
        except Exception:
            return False

    def _guards_present(self) -> bool:
        try:
            expected = self._guard_sql()
            names = tuple(expected)
            placeholders = ",".join("?" for _ in names)
            actual = {
                str(row["name"]): str(row["sql"] or "")
                for row in self.store.connection.execute(
                    f"SELECT name, sql FROM sqlite_master WHERE name IN ({placeholders})", names,
                ).fetchall()
            }
            return bool(set(actual) == set(expected) and all(
                self._normalize_sql(actual[name]) == self._normalize_sql(expected[name])
                for name in expected
            ))
        except sqlite3.Error:
            return False
    def assert_scope(self, rule_id: str, version: int, definition: dict[str, Any]) -> None:
        if not self._guard_ready or not self._guards_present():
            raise RuntimeError("自动处理安全约束缺失")
        rows = self.store.connection.execute(
            "SELECT * FROM automation_rules WHERE trigger_type='schedule' "
            "AND deleted_at_utc IS NULL ORDER BY rule_id LIMIT 2"
        ).fetchall()
        if len(rows) != 1:
            raise RuntimeError("自动处理要求数据库内只有一条有效定时规则")
        row = rows[0]
        try:
            live = self.get_rule(str(row["rule_id"]))
        except sqlite3.Error:
            raise
        if (live is None or str(row["rule_id"]) != str(rule_id)
                or int(row["version"]) != int(version)
                or live["definition"] != definition
                or live["definition"]["trigger"] != {
                    "type": "schedule", "schedule_kind": "once",
                    "local_datetime": definition["trigger"]["local_datetime"], "timezone": "local",
                }
                or live["definition"].get("action", {}).get("type") not in self.APPROVED_ACTIONS
                or not self._valid_definition(live["definition"])
                or not bool(row["enabled"]) or row["authorized_version"] != int(version)
                or not self.global_enabled()):
            raise RuntimeError("当前日程身份、版本、定义或授权不匹配")
        self._validate_existing_rows()

    def _queued_ids(self) -> list[str]:
        rows = self.store.connection.execute(
            "SELECT run_id FROM automation_runs WHERE state='queued' ORDER BY rowid LIMIT 3"
        ).fetchall()
        return [str(row["run_id"]) for row in rows]

    def arm_schedule(self, *, run_id: str, rule_id: str, version: int,
                     definition: dict[str, Any]) -> None:
        if (not run_id or not rule_id or type(version) is not int
                or not isinstance(definition, dict)
                or definition.get("trigger", {}).get("type") != "schedule"
                or definition.get("trigger", {}).get("schedule_kind") != "once"
                or definition.get("action", {}).get("type") not in self.APPROVED_ACTIONS):
            raise ValueError("只接受精确的一次性本地日程派发")
        self.assert_scope(rule_id, version, definition)
        self._armed = {"run_id": run_id, "rule_id": rule_id,
                       "version": version, "definition": deepcopy(definition)}

    def disarm_schedule(self) -> None:
        self._armed = None

    def claim_next(self, *, now_epoch: float | None = None):
        armed = self._armed
        if armed is None or not self._guards_present():
            return None
        if self._queued_ids() != [armed["run_id"]]:
            return None
        run = self.store.connection.execute(
            "SELECT * FROM automation_runs WHERE run_id=?", (armed["run_id"],),
        ).fetchone()
        if (run is None or run["trigger_kind"] != "schedule"
                or str(run["rule_id"]) != armed["rule_id"]
                or int(run["rule_version"]) != armed["version"]
                or str(run["action_type_v8"] or run["action_type"])
                != armed["definition"]["action"]["type"]):
            return None
        claimed = super().claim_next(now_epoch=now_epoch)
        if claimed is not None and str(claimed) != armed["run_id"]:
            self.disarm_schedule()
            return None
        return claimed

    def begin_action(self, run_id: str, *, now_epoch: float | None = None):
        try:
            claimed = super().begin_action(run_id, now_epoch=now_epoch)
        except RuleAuthorizationError:
            raise
        if claimed is None:
            return None
        armed = self._armed
        evidence = claimed.get("trigger_evidence") or {}
        valid = bool(
            armed and str(claimed.get("run_id")) == armed["run_id"] == str(run_id)
            and str(claimed.get("rule_id")) == armed["rule_id"]
            and int(claimed.get("rule_version", 0)) == armed["version"]
            and claimed.get("trigger_kind") == "schedule"
            and claimed.get("definition") == armed["definition"]
            and claimed.get("action") == armed["definition"].get("action")
            and claimed.get("action", {}).get("type") in self.APPROVED_ACTIONS
            and isinstance(evidence, dict)
            and evidence.get("local_occurrence_key") == (
                "once:" + armed["definition"]["trigger"]["local_datetime"]
            )
            and self._guards_present()
        )
        try:
            self.assert_scope(armed["rule_id"], armed["version"], armed["definition"]) if valid else None
        except Exception:
            valid = False
        if valid:
            self._armed = None
            return claimed
        self._reject_unapproved_dispatch(str(run_id))
        return None

    def _reject_unapproved_dispatch(self, run_id: str) -> None:
        from super_brain.automation_rules import _run_worker_id_tx, _transition_run_tx, _utc_iso

        with _immediate(self.store.connection):
            row = self.store.connection.execute(
                "SELECT state FROM automation_runs WHERE run_id=?", (run_id,),
            ).fetchone()
            if (row is None or row["state"] != "running" or not self._worker_lock.held
                    or run_id not in self._owned_run_ids
                    or _run_worker_id_tx(self.store.connection, run_id) != self._worker_lock.worker_id):
                raise RuntimeError("自动化派发不匹配且无法安全终止")
            _transition_run_tx(
                self.store.connection, run_id, "skipped", "v2_schedule_dispatch_rejected",
                {"external_action_dispatched": False}, ended_at_utc=_utc_iso(),
            )
        self._release_owned_run(run_id)

    def read_run_facts(self, run_id: str, *, expected: dict[str, Any]) -> dict[str, Any]:
        """Read committed run facts using a separate read-only SQLite connection."""
        path = Path(self.database_path).resolve(strict=True)
        connection = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=0.5)
        connection.row_factory = sqlite3.Row
        try:
            connection.execute("BEGIN")
            run_row = connection.execute(
                "SELECT * FROM automation_runs WHERE run_id=?", (str(run_id),),
            ).fetchone()
            if run_row is None:
                raise RuntimeError("日程运行记录缺失")
            run = dict(run_row)
            events = [dict(row) for row in connection.execute(
                "SELECT * FROM automation_run_events WHERE run_id=? ORDER BY event_id", (str(run_id),),
            ).fetchall()]
            activity_row = connection.execute(
                "SELECT * FROM automation_activities WHERE run_id=?", (str(run_id),),
            ).fetchone()
            schedule = connection.execute(
                "SELECT last_occurrence_key FROM automation_schedule_state WHERE rule_id=?",
                (expected["rule_id"],),
            ).fetchone()
            activity = dict(activity_row) if activity_row is not None else None
            evidence = json.loads(str(run["trigger_evidence_json"]))
            if (str(run["rule_id"]) != expected["rule_id"]
                    or int(run["rule_version"]) != int(expected["version"])
                    or str(run["trigger_kind"]) != "schedule"
                    or str(run["action_type_v8"] or run["action_type"])
                    != expected["definition"]["action"]["type"]
                    or str(run["dedupe_key"]) != "schedule:once:" + expected["definition"]["trigger"]["local_datetime"]
                    or evidence.get("local_occurrence_key") != "once:" + expected["definition"]["trigger"]["local_datetime"]
                    or schedule is None
                    or schedule["last_occurrence_key"] != "once:" + expected["definition"]["trigger"]["local_datetime"]):
                raise RuntimeError("日程运行与 V1 occurrence 身份、版本或去重事实不一致")
            state = str(run["state"])
            names = [str(event["event_name"]) for event in events]
            action = expected["definition"]["action"]
            if state == "completed":
                if (names != ["scheduled_run_queued", "run_claimed", "action_started", "action_completed"]
                        or not activity or activity["run_id"] != run_id
                        or activity["activity_type"] != action["type"]):
                    raise RuntimeError("V1 完成状态与精确事件顺序、活动事实不一致")
                payload = json.loads(str(activity["payload_json"] or "{}"))
                result = json.loads(str(run["result_json"] or "{}"))
                if not result.get("activity_persisted") or result.get("action_type") != action["type"]:
                    raise RuntimeError("V1 运行结果摘要与动作类型不一致")
                if action["type"] == "record_event" and (
                    activity["title"] != action["title"] or activity["content"] != action["note"]
                    or payload.get("recorded_locally") is not True
                ):
                    raise RuntimeError("隔离本地活动内容与已授权动作定义不一致")
                if (connection.execute("SELECT 1 FROM workflow_runs LIMIT 1").fetchone()
                        or connection.execute("SELECT 1 FROM workspace_runs LIMIT 1").fetchone()):
                    raise RuntimeError("隔离运行出现了非许可的工作流或工作空间运行")
            elif state == "queued":
                if names != ["scheduled_run_queued"] or activity is not None:
                    raise RuntimeError("等待准入的日程记录存在不一致事件或活动")
            elif state == "missed":
                if (not names or names[0] not in {"scheduled_occurrence_missed", "scheduled_occurrence_skipped"}
                        or activity is not None or "action_started" in names):
                    raise RuntimeError("错过状态缺少 V1 日程事实或意外出现动作活动")
            elif state == "skipped":
                if (not names or "action_started" in names or "action_completed" in names
                        or activity is not None):
                    raise RuntimeError("跳过状态包含执行事实或缺少事件")
            elif state in {"claimed", "running"}:
                if "run_claimed" not in names or activity is not None:
                    raise RuntimeError("活动运行状态与 V1 领取事实不一致")
            elif state == "failed":
                if "action_failed" not in names and "action_started" not in names:
                    raise RuntimeError("失败状态缺少 V1 动作事件")
            elif state == "cancelled":
                if "action_started" in names or activity is not None:
                    raise RuntimeError("取消状态存在动作已派发的矛盾事实")
            return {"run": run, "events": events, "activity": activity,
                    "occurrenceKey": str(schedule["last_occurrence_key"])}
        finally:
            connection.close()

    def process_once(self, *, rule_id: str, version: int, definition: dict[str, Any],
                     now_epoch: float, activation_epoch: float,
                     timezone_signature: tuple[Any, ...], current_timezone_signature: tuple[Any, ...]) -> dict[str, Any]:
        """Process one allowed due occurrence; the caller runs this off the GUI thread."""
        expected = {"rule_id": str(rule_id), "version": int(version),
                    "definition": deepcopy(definition)}
        run_id = ""
        if timezone_signature != current_timezone_signature:
            return {"status": "timezone_changed", "runId": ""}
        try:
            live_rule = self.get_rule(str(rule_id))
            if (live_rule is None or int(live_rule["version"]) != int(version)
                    or live_rule["definition"] != definition):
                return {"status": "authorization_changed", "runId": ""}
            if (not self.global_enabled() or not bool(live_rule["enabled"])
                    or live_rule["authorized_version"] != int(version)):
                # Never scan or claim while authorization is off. If V1 has
                # already recorded an occurrence, expose its read-only state.
                occurrence = self.store.connection.execute(
                    "SELECT run_id FROM automation_runs WHERE rule_id=? AND dedupe_key=?",
                    (str(rule_id), "schedule:once:" + definition["trigger"]["local_datetime"]),
                ).fetchone()
                if occurrence is None:
                    return {"status": "waiting_authorization", "runId": ""}
                facts = self.read_run_facts(str(occurrence["run_id"]), expected=expected)
                return {"status": str(facts["run"]["state"]),
                        "runId": str(occurrence["run_id"]), "facts": facts}
            self.assert_scope(rule_id, version, definition)
            all_active_rules = self.store.connection.execute(
                "SELECT rule_id, definition_json FROM automation_rules "
                "WHERE trigger_type='schedule' AND deleted_at_utc IS NULL ORDER BY rule_id LIMIT 2"
            ).fetchall()
            if len(all_active_rules) != 1 or str(all_active_rules[0]["rule_id"]) != str(rule_id):
                return {"status": "blocked_scope", "runId": ""}
            # Existing active/queued facts are admitted only if they are the
            # one V1 occurrence for this exact once schedule.
            queued_rows = self.store.connection.execute(
                "SELECT * FROM automation_runs WHERE state='queued' ORDER BY rowid LIMIT 3"
            ).fetchall()
            run_id = ""
            if queued_rows:
                if len(queued_rows) != 1:
                    return {"status": "blocked_queue", "runId": ""}
                candidate = queued_rows[0]
                try:
                    facts = self.read_run_facts(str(candidate["run_id"]), expected=expected)
                except Exception:
                    return {"status": "blocked_queue", "runId": ""}
                if (str(candidate["state"]) != "queued"
                        or str(facts["run"]["state"]) != "queued"):
                    return {"status": "blocked_queue", "runId": ""}
                run_id = str(candidate["run_id"])
            else:
                before_ids = {str(row[0]) for row in self.store.connection.execute(
                    "SELECT run_id FROM automation_runs ORDER BY rowid LIMIT 5001"
                ).fetchall()}
                if len(before_ids) > 5000:
                    return {"status": "blocked_evidence_limit", "runId": ""}
                if self.store.connection.execute(
                    "SELECT 1 FROM coordination_jobs WHERE state='queued' LIMIT 1"
                ).fetchone() is not None:
                    return {"status": "waiting_resource", "runId": ""}
                self.process_due_schedules(now_epoch, activation_epoch)
                after_rows = self.store.connection.execute(
                    "SELECT * FROM automation_runs ORDER BY rowid LIMIT 5001"
                ).fetchall()
                if len(after_rows) > 5000:
                    return {"status": "unknown", "runId": ""}
                new_rows = [row for row in after_rows if str(row["run_id"]) not in before_ids]
                expected_key = "schedule:once:" + definition["trigger"]["local_datetime"]
                candidates = [row for row in new_rows if (
                    str(row["rule_id"]) == rule_id and int(row["rule_version"]) == version
                    and str(row["trigger_kind"]) == "schedule" and str(row["dedupe_key"]) == expected_key
                    and str(row["action_type_v8"] or row["action_type"]) == definition["action"]["type"]
                )]
                if len(new_rows) != len(candidates) or len(candidates) > 1:
                    return {"status": "unknown", "runId": ""}
                if not candidates:
                    schedule_state = self.store.connection.execute(
                        "SELECT last_occurrence_key FROM automation_schedule_state WHERE rule_id=?", (rule_id,),
                    ).fetchone()
                    if schedule_state and schedule_state["last_occurrence_key"] == "once:" + definition["trigger"]["local_datetime"]:
                        row = self.store.connection.execute(
                            "SELECT run_id FROM automation_runs WHERE rule_id=? AND dedupe_key=?",
                            (rule_id, expected_key),
                        ).fetchone()
                        if row:
                            run_id = str(row["run_id"])
                        else:
                            return {"status": "unknown", "runId": ""}
                    else:
                        return {"status": "waiting_time", "runId": ""}
                else:
                    run_id = str(candidates[0]["run_id"])
            facts = self.read_run_facts(run_id, expected=expected)
            state = str(facts["run"]["state"])
            if state == "missed":
                return {"status": "missed", "runId": run_id, "facts": facts}
            if state in {"completed", "failed", "skipped", "cancelled"}:
                return {"status": state, "runId": run_id, "facts": facts}
            if state != "queued":
                return {"status": "unknown", "runId": run_id, "facts": facts}
            if self._queued_ids() != [run_id]:
                return {"status": "blocked_queue", "runId": run_id, "facts": facts}
            self.arm_schedule(run_id=run_id, rule_id=rule_id, version=version, definition=definition)
            claimed_id = self.claim_next(now_epoch=now_epoch)
            if claimed_id is None:
                self.disarm_schedule()
                fresh = self.read_run_facts(run_id, expected=expected)
                new_state = str(fresh["run"]["state"])
                if new_state == "queued":
                    return {"status": "waiting_resource", "runId": run_id, "facts": fresh}
                if new_state in {"missed", "skipped", "cancelled"}:
                    return {"status": new_state, "runId": run_id, "facts": fresh}
                return {"status": "unknown", "runId": run_id, "facts": fresh}
            if str(claimed_id) != run_id:
                self.disarm_schedule()
                return {"status": "unknown", "runId": run_id}
            self.execute_action(run_id)
            facts = self.read_run_facts(run_id, expected=expected)
            final_state = str(facts["run"]["state"])
            if final_state == "completed":
                return {"status": "completed", "runId": run_id, "facts": facts}
            if final_state in {"failed", "skipped", "cancelled", "missed"}:
                return {"status": final_state, "runId": run_id, "facts": facts}
            return {"status": "unknown", "runId": run_id, "facts": facts}
        except Exception as exc:
            self.disarm_schedule()
            return {"status": "unknown", "runId": run_id,
                    "diagnostic": type(exc).__name__}


def local_timezone_signature() -> tuple[Any, ...]:
    """Identify the OS-selected local zone, not just its current UTC offset."""
    if os.name == "nt":
        class _SystemTime(ctypes.Structure):
            _fields_ = [("wYear", ctypes.c_ushort), ("wMonth", ctypes.c_ushort),
                        ("wDayOfWeek", ctypes.c_ushort), ("wDay", ctypes.c_ushort),
                        ("wHour", ctypes.c_ushort), ("wMinute", ctypes.c_ushort),
                        ("wSecond", ctypes.c_ushort), ("wMilliseconds", ctypes.c_ushort)]

        class _DynamicTimeZoneInformation(ctypes.Structure):
            _fields_ = [
                ("Bias", ctypes.c_long), ("StandardName", ctypes.c_wchar * 32),
                ("StandardDate", _SystemTime), ("StandardBias", ctypes.c_long),
                ("DaylightName", ctypes.c_wchar * 32), ("DaylightDate", _SystemTime),
                ("DaylightBias", ctypes.c_long), ("TimeZoneKeyName", ctypes.c_wchar * 128),
                ("DynamicDaylightTimeDisabled", ctypes.c_ubyte),
            ]

        info = _DynamicTimeZoneInformation()
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        query = kernel32.GetDynamicTimeZoneInformation
        query.argtypes = [ctypes.POINTER(_DynamicTimeZoneInformation)]
        query.restype = ctypes.c_ulong
        zone_id = int(query(ctypes.byref(info)))
        key_name = str(info.TimeZoneKeyName).strip()
        if zone_id == 0xFFFFFFFF or not key_name:
            raise RuntimeError("Windows 本机时区身份无法核验")
        return (key_name, int(info.Bias), int(info.StandardBias), int(info.DaylightBias),
                int(info.DynamicDaylightTimeDisabled))
    # Non-Windows source/test hosts do not have the Windows time-zone key API.
    # Include TZ when supplied and retain the complete stdlib local signature.
    return (os.environ.get("TZ", ""), tuple(time.tzname), int(time.timezone),
            int(time.altzone), int(time.daylight))
