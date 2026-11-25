"""Narrow V1-backed scheduler admission for persistent V2 automation rules.

V1 owns occurrence calculations, deduplication, coordination, worker locking,
state transitions and local action execution.  This class only pins the V2
allowlist at the existing V1 dispatch seam and installs verified constraints
inside the dedicated V2 database.
"""
from __future__ import annotations

from copy import deepcopy
import json
import re
import sqlite3
from pathlib import Path
from typing import Any

from domain.automation_manual_execution import ManualAutomationRuleService
from super_brain.automation_rules import (
    AutomationRuleService, RuleAuthorizationError, _authorization_scope, _local_epoch,
    _immediate, _parse_utc, _run_worker_id_tx, _transition_run_tx, _utc_iso, validate_definition,
)


class PersistentScheduleAutomationService(ManualAutomationRuleService):
    """V1 scheduler/worker with a V2-local action and schedule gate."""

    APPROVED_ACTIONS = frozenset({"record_event", "diagnostic_summary"})
    APPROVED_KINDS = frozenset({"once", "daily", "weekly"})
    GUARD_PREFIX = "v2_product_realuse11_"

    def __init__(self, store, tasks=None, config=None) -> None:
        super().__init__(store, tasks, config)
        self._armed_schedule: dict[str, Any] | None = None
        self._guards_ready = False
        self._install_or_verify_guards()

    @classmethod
    def _guard_sql(cls) -> dict[str, str]:
        valid_rule = """json_valid(NEW.definition_json) != 1 OR
            json_extract(NEW.definition_json, '$.trigger.type') NOT IN ('manual','schedule') OR
            json_extract(NEW.definition_json, '$.action.type') NOT IN ('record_event','diagnostic_summary') OR
            NEW.action_type_v8 NOT IN ('record_event','diagnostic_summary') OR
            (json_extract(NEW.definition_json, '$.trigger.type')='schedule' AND
             (json_extract(NEW.definition_json, '$.trigger.schedule_kind') NOT IN ('once','daily','weekly') OR
              json_extract(NEW.definition_json, '$.trigger.timezone') IS NOT 'local'))"""
        valid_run = """NEW.trigger_kind NOT IN ('manual','schedule') OR
            NEW.action_type_v8 NOT IN ('record_event','diagnostic_summary') OR
            NOT EXISTS (
              SELECT 1 FROM automation_rules r
              WHERE r.rule_id=NEW.rule_id AND r.deleted_at_utc IS NULL
                AND r.enabled=1 AND r.authorized_version=r.version
                AND r.version=NEW.rule_version AND r.action_type_v8=NEW.action_type_v8
                AND json_extract(r.definition_json, '$.action.type')=NEW.action_type_v8
                AND ((NEW.trigger_kind='manual' AND r.trigger_type='manual'
                      AND json_extract(r.definition_json, '$.trigger.type')='manual') OR
                     (NEW.trigger_kind='schedule' AND r.trigger_type='schedule'
                      AND json_extract(r.definition_json, '$.trigger.type')='schedule'
                      AND json_extract(r.definition_json, '$.trigger.schedule_kind') IN ('once','daily','weekly')))
            )"""
        return {
            cls.GUARD_PREFIX + "rule_insert": f"""CREATE TRIGGER {cls.GUARD_PREFIX}rule_insert
                BEFORE INSERT ON automation_rules WHEN ({valid_rule})
                BEGIN SELECT RAISE(ABORT, 'v2 automation rule scope rejected'); END""",
            cls.GUARD_PREFIX + "rule_update": f"""CREATE TRIGGER {cls.GUARD_PREFIX}rule_update
                BEFORE UPDATE OF definition_json, trigger_type, action_type_v8 ON automation_rules
                WHEN ({valid_rule})
                BEGIN SELECT RAISE(ABORT, 'v2 automation rule scope rejected'); END""",
            cls.GUARD_PREFIX + "run_insert": f"""CREATE TRIGGER {cls.GUARD_PREFIX}run_insert
                BEFORE INSERT ON automation_runs WHEN ({valid_run})
                BEGIN SELECT RAISE(ABORT, 'v2 automation run scope rejected'); END""",
            cls.GUARD_PREFIX + "run_identity": f"""CREATE TRIGGER {cls.GUARD_PREFIX}run_identity
                BEFORE UPDATE OF run_id, rule_id, rule_version, trigger_kind, dedupe_key, action_type_v8
                ON automation_runs WHEN NEW.run_id!=OLD.run_id OR NEW.rule_id!=OLD.rule_id OR
                  NEW.rule_version!=OLD.rule_version OR NEW.trigger_kind!=OLD.trigger_kind OR
                  NEW.dedupe_key!=OLD.dedupe_key OR NEW.action_type_v8!=OLD.action_type_v8
                BEGIN SELECT RAISE(ABORT, 'v2 automation run identity immutable'); END""",
            cls.GUARD_PREFIX + "run_no_delete": f"""CREATE TRIGGER {cls.GUARD_PREFIX}run_no_delete
                BEFORE DELETE ON automation_runs
                BEGIN SELECT RAISE(ABORT, 'v2 automation run history append only'); END""",
        }

    @staticmethod
    def _normalize_sql(value: str) -> str:
        return re.sub(r"\s+", " ", str(value or "")).strip().rstrip(";").casefold()

    def _install_or_verify_guards(self) -> None:
        connection = self.store.connection
        expected = self._guard_sql()
        names = tuple(expected)
        placeholders = ",".join("?" for _ in names)
        existing = {str(row["name"]): str(row["sql"] or "") for row in connection.execute(
            f"SELECT name,sql FROM sqlite_master WHERE type='trigger' AND name IN ({placeholders})", names,
        ).fetchall()}
        if existing and (set(existing) != set(expected) or any(
            self._normalize_sql(existing[name]) != self._normalize_sql(expected[name]) for name in expected
        )):
            raise RuntimeError("持久化自动化隔离约束缺失或已改变；执行保持关闭")
        self.validate_database_scope()
        if not existing:
            with _immediate(connection):
                for statement in expected.values():
                    connection.execute(statement)
        actual = {str(row["name"]): str(row["sql"] or "") for row in connection.execute(
            f"SELECT name,sql FROM sqlite_master WHERE type='trigger' AND name IN ({placeholders})", names,
        ).fetchall()}
        self._guards_ready = bool(set(actual) == set(expected) and all(
            self._normalize_sql(actual[name]) == self._normalize_sql(expected[name]) for name in expected
        ))
        if not self._guards_ready:
            raise RuntimeError("持久化自动化隔离约束安装后核验失败")

    def _guards_present(self) -> bool:
        expected = self._guard_sql()
        names = tuple(expected)
        placeholders = ",".join("?" for _ in names)
        try:
            actual = {str(row["name"]): str(row["sql"] or "") for row in self.store.connection.execute(
                f"SELECT name,sql FROM sqlite_master WHERE type='trigger' AND name IN ({placeholders})", names,
            ).fetchall()}
            return set(actual) == set(expected) and all(
                self._normalize_sql(actual[name]) == self._normalize_sql(expected[name]) for name in expected
            )
        except sqlite3.Error:
            return False

    def validate_database_scope(self) -> None:
        rules = self.store.connection.execute(
            "SELECT rule_id,definition_json,trigger_type,action_type_v8 FROM automation_rules "
            "ORDER BY rowid LIMIT 1001"
        ).fetchall()
        if len(rules) > 1000:
            raise RuntimeError("持久化规则超过核验上限；自动执行保持关闭")
        for row in rules:
            try:
                definition = validate_definition(json.loads(str(row["definition_json"])), self.store)
                trigger = definition["trigger"]
                action = definition["action"]
                if (definition.get("concurrency", {}).get("policy") not in {"skip", "queue"}
                        or action.get("type") not in self.APPROVED_ACTIONS
                        or str(row["action_type_v8"]) != str(action["type"])
                        or str(row["trigger_type"]) != str(trigger["type"])
                        or (trigger["type"] == "schedule" and trigger.get("schedule_kind") not in self.APPROVED_KINDS)):
                    raise ValueError("outside allowlist")
            except Exception as exc:
                raise RuntimeError("存在超出本批触发或动作范围的规则；执行保持关闭") from exc
        runs = self.store.connection.execute(
            "SELECT run_id,trigger_kind,action_type_v8 FROM automation_runs ORDER BY rowid LIMIT 5001"
        ).fetchall()
        if len(runs) > 5000:
            raise RuntimeError("自动化运行历史超过有界核验上限；执行保持关闭")

    def arm_scheduled_dispatch(self, *, run_id: str, snapshot: dict[str, Any], occurrence_key: str) -> None:
        if not self._guards_ready or not self._guards_present():
            raise RuntimeError("自动化隔离约束不可用")
        if (not run_id or not isinstance(snapshot, dict)
                or snapshot.get("definition", {}).get("trigger", {}).get("type") != "schedule"
                or snapshot.get("definition", {}).get("action", {}).get("type") not in self.APPROVED_ACTIONS
                or not occurrence_key):
            raise ValueError("定时派发不符合已批准范围")
        self._armed_schedule = {**deepcopy(snapshot), "run_id": str(run_id),
                                "occurrence_key": str(occurrence_key)}

    def claim_next(self, *, now_epoch: float | None = None):
        armed = self._armed_schedule
        if armed is None:
            return super().claim_next(now_epoch=now_epoch)
        if not self._guards_ready or not self._guards_present():
            return None
        rows = self.store.connection.execute(
            "SELECT run_id FROM automation_runs WHERE state='queued' ORDER BY rowid LIMIT 2"
        ).fetchall()
        if not rows or str(rows[0]["run_id"]) != armed["run_id"]:
            return None
        run = self.store.connection.execute(
            "SELECT * FROM automation_runs WHERE run_id=?", (armed["run_id"],),
        ).fetchone()
        if (run is None or str(run["rule_id"]) != str(armed["rule_id"])
                or int(run["rule_version"]) != int(armed["version"])
                or str(run["trigger_kind"]) != "schedule"
                or str(run["dedupe_key"]) != "schedule:" + armed["occurrence_key"]
                or str(run["action_type_v8"] or run["action_type"])
                != str(armed["definition"]["action"]["type"])):
            return None
        return AutomationRuleService.claim_next(self, now_epoch=now_epoch)

    def begin_action(self, run_id: str, *, now_epoch: float | None = None):
        if self._armed_schedule is None:
            return super().begin_action(run_id, now_epoch=now_epoch)
        armed = self._armed_schedule
        try:
            claimed = AutomationRuleService.begin_action(self, run_id, now_epoch=now_epoch)
        except RuleAuthorizationError:
            raise
        if claimed is None:
            return None
        evidence = claimed.get("trigger_evidence") or {}
        valid = bool(
            self._guards_ready and self._guards_present()
            and str(claimed.get("run_id")) == armed["run_id"] == str(run_id)
            and str(claimed.get("rule_id")) == str(armed["rule_id"])
            and int(claimed.get("rule_version", 0)) == int(armed["version"])
            and claimed.get("trigger_kind") == "schedule"
            and claimed.get("definition") == armed["definition"]
            and claimed.get("action") == armed["definition"].get("action")
            and claimed.get("action", {}).get("type") in self.APPROVED_ACTIONS
            and isinstance(evidence, dict)
            and evidence.get("local_occurrence_key") == armed["occurrence_key"]
        )
        if valid:
            live = self.store.connection.execute(
                "SELECT * FROM automation_rules WHERE rule_id=? AND deleted_at_utc IS NULL",
                (armed["rule_id"],),
            ).fetchone()
            if live is not None:
                try:
                    current = validate_definition(json.loads(str(live["definition_json"])), self.store)
                    scope = json.loads(str(live["authorization_scope_json"] or "null"))
                except Exception:
                    valid = False
                else:
                    valid = bool(
                        int(live["version"]) == int(armed["version"])
                        and bool(live["enabled"]) and live["authorized_version"] == int(armed["version"])
                        and current == armed["definition"]
                        and scope == _authorization_scope(current["action"])
                        and self.global_enabled()
                    )
            else:
                valid = False
        if valid:
            self._armed_schedule = None
            return claimed
        self._reject_schedule_dispatch(str(run_id))
        return None

    def _reject_schedule_dispatch(self, run_id: str) -> None:
        with _immediate(self.store.connection):
            row = self.store.connection.execute(
                "SELECT state FROM automation_runs WHERE run_id=?", (run_id,),
            ).fetchone()
            if (row is None or row["state"] != "running" or not self._worker_lock.held
                    or run_id not in self._owned_run_ids
                    or _run_worker_id_tx(self.store.connection, run_id) != self._worker_lock.worker_id):
                raise RuntimeError("拒绝不匹配的运行，但当前 worker 已不再持有该任务")
            _transition_run_tx(
                self.store.connection, run_id, "skipped", "v2_schedule_dispatch_rejected",
                {"external_action_dispatched": False}, ended_at_utc=_utc_iso(),
            )
        self._release_owned_run(run_id)
        self._armed_schedule = None

    def read_run_facts(self, run_id: str, *, expected: dict[str, Any]) -> dict[str, Any]:
        path = Path(self.store.database_path).resolve(strict=True)
        connection = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=0.5)
        connection.row_factory = sqlite3.Row
        try:
            connection.execute("BEGIN")
            run_row = connection.execute("SELECT * FROM automation_runs WHERE run_id=?", (run_id,)).fetchone()
            if run_row is None:
                raise RuntimeError("V1 scheduled run row is missing")
            run = dict(run_row)
            events = [dict(row) for row in connection.execute(
                "SELECT * FROM automation_run_events WHERE run_id=? ORDER BY event_id", (run_id,),
            ).fetchall()]
            activity_row = connection.execute(
                "SELECT * FROM automation_activities WHERE run_id=?", (run_id,),
            ).fetchone()
            activity = dict(activity_row) if activity_row else None
            evidence = json.loads(str(run["trigger_evidence_json"] or "{}"))
            trigger = expected["definition"]["trigger"]
            if trigger["schedule_kind"] == "once":
                occurrence = "once:" + trigger["local_datetime"]
                due_epoch = self._once_occurrence(trigger)[1]
            else:
                occurrence = str(run["dedupe_key"])[len("schedule:"):]
                from datetime import date, datetime
                from datetime import time as wall_time
                try:
                    occurrence_day = date.fromisoformat(occurrence)
                    if (trigger["schedule_kind"] == "weekly"
                            and occurrence_day.weekday() not in set(trigger.get("weekdays", []))):
                        raise ValueError("weekly occurrence is outside the authorized weekday set")
                    scheduled_local = datetime.combine(
                        occurrence_day, wall_time.fromisoformat(trigger["local_time"]),
                    )
                except (KeyError, TypeError, ValueError) as exc:
                    raise RuntimeError("V1 occurrence date or local time is invalid") from exc
                due_epoch = _local_epoch(scheduled_local)
            if (str(run["rule_id"]) != str(expected["rule_id"])
                    or int(run["rule_version"]) != int(expected["version"])
                    or str(run["trigger_kind"]) != "schedule"
                    or str(run["action_type_v8"] or run["action_type"])
                    != expected["definition"]["action"]["type"]
                    or str(run["dedupe_key"]) != "schedule:" + occurrence
                    or evidence.get("local_occurrence_key") != occurrence
                    or str(run["state"]) not in {"queued", "claimed", "running", "completed", "failed", "skipped", "cancelled", "missed", "unknown"}):
                raise RuntimeError("V1 scheduled run identity or state mismatch")
            names = [str(event["event_name"]) for event in events]
            state = str(run["state"])
            rule = connection.execute(
                "SELECT enabled_at_utc FROM automation_rules WHERE rule_id=?",
                (str(expected["rule_id"]),),
            ).fetchone()
            if rule is None:
                raise RuntimeError("authorized V1 rule fact is missing")
            enabled_epoch = _parse_utc(str(rule["enabled_at_utc"])).timestamp()
            triggered_epoch = _parse_utc(str(run["triggered_at_utc"])).timestamp()
            scheduled_value = run["scheduled_for_utc"]
            if ((due_epoch is None) != (scheduled_value is None)
                    or (due_epoch is not None and abs(float(due_epoch) - _parse_utc(str(scheduled_value)).timestamp()) > 0.001)
                    or (due_epoch is not None and (due_epoch < enabled_epoch or due_epoch > triggered_epoch))
                    or not events):
                raise RuntimeError("V1 scheduled time or authorization boundary does not match its definition")
            if state == "queued" and (names != ["scheduled_run_queued"]
                                       or str(events[0]["state"]) != "queued"):
                raise RuntimeError("queued occurrence event facts disagree")
            if state == "missed" and (names != ["scheduled_occurrence_missed"]
                                       or str(events[0]["state"]) != "missed"):
                raise RuntimeError("missed occurrence event facts disagree")
            if state == "completed" and names != [
                    "scheduled_run_queued", "run_claimed", "action_started", "action_completed"]:
                raise RuntimeError("completed occurrence event sequence is incomplete or contradictory")
            if state == "failed" and names != [
                    "scheduled_run_queued", "run_claimed", "action_started", "action_failed"]:
                raise RuntimeError("failed occurrence event sequence is incomplete or contradictory")
            if state == "skipped" and not (
                    names == ["scheduled_occurrence_skipped"]
                    or names == ["scheduled_run_queued", "run_claimed", "action_started",
                                 "v2_schedule_dispatch_rejected"]):
                raise RuntimeError("skipped occurrence event sequence is unknown")
            if state == "completed":
                if (not activity or activity["run_id"] != run_id
                        or activity["activity_type"] != expected["definition"]["action"]["type"]
                        or names[-1:] != ["action_completed"]):
                    raise RuntimeError("V1 completion, event, and activity facts disagree")
                result = json.loads(str(run["result_json"] or "{}"))
                if result.get("activity_persisted") is not True:
                    raise RuntimeError("V1 result does not prove an activity write")
                if expected["definition"]["action"]["type"] == "record_event":
                    action = expected["definition"]["action"]
                    if activity["title"] != action["title"] or activity["content"] != action["note"]:
                        raise RuntimeError("V1 event content differs from the authorized local action")
            elif state in {"queued", "missed", "skipped", "cancelled"} and activity is not None:
                raise RuntimeError("non-completed schedule unexpectedly has an activity")
            return {"run": run, "events": events, "activity": activity,
                    "occurrenceKey": occurrence}
        finally:
            connection.rollback()
            connection.close()
