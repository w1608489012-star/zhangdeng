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
    EXTENDED_LOCAL_ACTIONS = frozenset({"notification", "workspace_confirmation"})
    APPROVED_KINDS = frozenset({"once", "daily", "weekly"})
    GUARD_PREFIX = "v2_product_realuse11_"

    def __init__(self, store, tasks=None, config=None, *, workflow_link_enabled: bool = False,
                 extended_actions_enabled: bool = False, device_events_enabled: bool = False) -> None:
        super().__init__(store, tasks, config, workflow_link_enabled=workflow_link_enabled)
        self.workflow_link_enabled = bool(workflow_link_enabled)
        self.extended_actions_enabled = bool(extended_actions_enabled)
        self.device_events_enabled = bool(device_events_enabled)
        self._armed_schedule: dict[str, Any] | None = None
        self._armed_device_event: dict[str, Any] | None = None
        self._guards_ready = False
        self._install_or_verify_guards()

    @property
    def dispatchable_actions(self) -> frozenset[str]:
        actions = set(super().dispatchable_actions)
        if self.extended_actions_enabled:
            actions.update(self.EXTENDED_LOCAL_ACTIONS)
        return frozenset(actions)

    def _guard_sql(self) -> dict[str, str]:
        cls = type(self)
        actions = set(self.APPROVED_ACTIONS)
        if self.extended_actions_enabled:
            actions.update(self.EXTENDED_LOCAL_ACTIONS)
        if self.workflow_link_enabled:
            actions.add("start_workflow")
        action_literals = ",".join("'" + item + "'" for item in sorted(actions))
        trigger_literals = "'manual','schedule','device_event'" if self.device_events_enabled else "'manual','schedule'"
        valid_rule = """json_valid(NEW.definition_json) != 1 OR
            json_extract(NEW.definition_json, '$.trigger.type') NOT IN ({triggers}) OR
            json_extract(NEW.definition_json, '$.action.type') NOT IN ({actions}) OR
            NEW.action_type_v8 NOT IN ({actions}) OR
            (json_extract(NEW.definition_json, '$.action.type')='start_workflow' AND NOT EXISTS (
              SELECT 1 FROM workflows w WHERE w.workflow_id=json_extract(NEW.definition_json, '$.action.workflow_id')
                AND w.deleted_at_utc IS NULL AND w.enabled=1
                AND w.version=json_extract(NEW.definition_json, '$.action.workflow_version')
                AND w.authorized_version=w.version
            )) OR
            (json_extract(NEW.definition_json, '$.trigger.type')='schedule' AND
             (json_extract(NEW.definition_json, '$.trigger.schedule_kind') NOT IN ('once','daily','weekly') OR
              json_extract(NEW.definition_json, '$.trigger.timezone') IS NOT 'local')) OR
            (json_extract(NEW.definition_json, '$.trigger.type')='device_event' AND
             json_extract(NEW.definition_json, '$.trigger.event') NOT IN
              ('severe_anomaly_started','severe_anomaly_ended','power_changed'))"""
        valid_rule = valid_rule.format(actions=action_literals, triggers=trigger_literals)
        run_triggers = "'manual','schedule','device_event'" if self.device_events_enabled else "'manual','schedule'"
        valid_run = """NEW.trigger_kind NOT IN ({triggers}) OR
            NEW.action_type_v8 NOT IN ({actions}) OR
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
                      AND json_extract(r.definition_json, '$.trigger.schedule_kind') IN ('once','daily','weekly')) OR
                     (NEW.trigger_kind='device_event' AND r.trigger_type='device_event'
                      AND json_extract(r.definition_json, '$.trigger.type')='device_event'
                      AND json_extract(r.definition_json, '$.trigger.event') IN
                        ('severe_anomaly_started','severe_anomaly_ended','power_changed')))
            )""".format(actions=action_literals, triggers=run_triggers)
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
        self.validate_database_scope()
        if existing and (set(existing) != set(expected) or any(
            self._normalize_sql(existing.get(name, "")) != self._normalize_sql(expected[name]) for name in expected
        )):
            # These are V2-owned guard triggers. Replace only after the entire
            # current rule set has been checked against this session's scope.
            with _immediate(connection):
                for name in names:
                    connection.execute(f"DROP TRIGGER IF EXISTS {name}")
            existing = {}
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
                raw_definition = json.loads(str(row["definition_json"]))
                if (not self.workflow_link_enabled
                        and isinstance(raw_definition, dict)
                        and isinstance(raw_definition.get("action"), dict)
                        and raw_definition["action"].get("type") == "start_workflow"):
                    action = raw_definition["action"]
                    trigger = raw_definition.get("trigger", {})
                    if (set(action) != {"type", "workflow_id", "workflow_version"}
                            or not isinstance(action.get("workflow_id"), str)
                            or type(action.get("workflow_version")) is not int
                            or trigger.get("type") not in {"manual", "schedule"}):
                        raise ValueError("invalid stored workflow binding")
                    # Stored definitions remain browsable while the explicit
                    # link permit is off; the narrower trigger and the V2
                    # adapter both reject new or executable workflow actions.
                    continue
                definition = validate_definition(raw_definition, self.store)
                trigger = definition["trigger"]
                action = definition["action"]
                allowed_triggers = {"manual", "schedule"}
                if self.device_events_enabled:
                    allowed_triggers.add("device_event")
                if (definition.get("concurrency", {}).get("policy") not in {"skip", "queue"}
                        or action.get("type") not in self.dispatchable_actions
                        or str(row["action_type_v8"]) != str(action["type"])
                        or str(row["trigger_type"]) != str(trigger["type"])
                        or trigger["type"] not in allowed_triggers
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
                or snapshot.get("definition", {}).get("action", {}).get("type") not in self.dispatchable_actions
                or not occurrence_key):
            raise ValueError("定时派发不符合已批准范围")
        action = snapshot["definition"]["action"]
        if action.get("type") == "start_workflow":
            binding = snapshot.get("workflow_binding")
            if (not self.workflow_link_enabled or not isinstance(binding, dict)
                    or not binding.get("available") or binding.get("workflow_id") != action.get("workflow_id")
                    or binding.get("version") != action.get("workflow_version")
                    or not self._workflow_binding_is_current(binding)):
                raise ValueError("工作流绑定身份、版本或授权在定时派发前已变化")
        self._armed_schedule = {**deepcopy(snapshot), "run_id": str(run_id),
                                "occurrence_key": str(occurrence_key)}

    def _workflow_binding_is_current(self, binding: dict[str, Any]) -> bool:
        try:
            row = self.store.connection.execute(
                "SELECT workflow_id,name,version,enabled,authorized_version,deleted_at_utc "
                "FROM workflows WHERE workflow_id=?", (str(binding["workflow_id"]),),
            ).fetchone()
            version = int(binding["version"])
            definition_row = self.store.connection.execute(
                "SELECT definition_json FROM workflow_versions WHERE workflow_id=? AND version=?",
                (str(binding["workflow_id"]), version),
            ).fetchone()
            definition = json.loads(str(definition_row["definition_json"])) if definition_row else None
            return bool(
                row is not None and definition_row is not None and row["deleted_at_utc"] is None
                and bool(row["enabled"]) and int(row["version"]) == version
                and row["authorized_version"] == version
                and str(row["name"]) == str(binding["name"])
                and definition == binding["definition"]
            )
        except Exception:
            return False

    def claim_next(self, *, now_epoch: float | None = None):
        event = self._armed_device_event
        if event is not None:
            if not self._guards_ready or not self._guards_present():
                return None
            rows = self.store.connection.execute(
                "SELECT run_id FROM automation_runs WHERE state='queued' ORDER BY rowid LIMIT 501"
            ).fetchall()
            queued_ids = [str(row["run_id"]) for row in rows]
            if (len(rows) > 500 or not queued_ids or queued_ids[0] != event["run_id"]
                    or any(run_id not in event["allowed_queued_ids"] for run_id in queued_ids)):
                return None
            run = self.store.connection.execute(
                "SELECT * FROM automation_runs WHERE run_id=?", (event["run_id"],),
            ).fetchone()
            evidence = json.loads(str(run["trigger_evidence_json"] or "{}")) if run else {}
            if (run is None or str(run["rule_id"]) != event["rule_id"]
                    or int(run["rule_version"]) != int(event["version"])
                    or str(run["trigger_kind"]) != "device_event"
                    or str(run["dedupe_key"]) != event["dedupe_key"]
                    or str(run["action_type_v8"] or run["action_type"])
                    != str(event["definition"]["action"]["type"])
                    or evidence != event["evidence"]):
                return None
            return AutomationRuleService.claim_next(self, now_epoch=now_epoch)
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

    def arm_device_event_dispatch(self, *, run_id: str, snapshot: dict[str, Any],
                                  evidence: dict[str, Any], dedupe_key: str,
                                  allowed_queued_ids: list[str]) -> None:
        if not self._guards_ready or not self._guards_present():
            raise RuntimeError("自动化隔离约束不可用")
        definition = snapshot.get("definition") if isinstance(snapshot, dict) else None
        if (not self.device_events_enabled or not run_id or not isinstance(definition, dict)
                or definition.get("trigger", {}).get("type") != "device_event"
                or definition.get("action", {}).get("type") not in self.dispatchable_actions
                or not isinstance(evidence, dict)
                or evidence.get("event") != definition["trigger"].get("event")
                or not str(dedupe_key).startswith("device:")
                or not str(run_id) in {str(item) for item in allowed_queued_ids}):
            raise ValueError("设备事件派发不符合当前 V2 授权快照")
        self._armed_device_event = {
            "run_id": str(run_id), "rule_id": str(snapshot["rule_id"]),
            "version": int(snapshot["version"]), "definition": deepcopy(definition),
            "evidence": deepcopy(evidence), "dedupe_key": str(dedupe_key),
            "allowed_queued_ids": tuple(str(item) for item in allowed_queued_ids),
        }

    def disarm_device_event_dispatch(self) -> None:
        self._armed_device_event = None

    def begin_action(self, run_id: str, *, now_epoch: float | None = None):
        event = self._armed_device_event
        if event is not None:
            try:
                claimed = AutomationRuleService.begin_action(self, run_id, now_epoch=now_epoch)
            except RuleAuthorizationError:
                if (event["run_id"] != str(run_id) or run_id not in self._owned_run_ids
                        or not self._worker_lock.held):
                    raise
                self._reject_device_dispatch(str(run_id))
                return None
            if claimed is None:
                return None
            evidence = claimed.get("trigger_evidence") or {}
            valid = bool(
                self._guards_ready and self._guards_present()
                and str(claimed.get("run_id")) == event["run_id"] == str(run_id)
                and str(claimed.get("rule_id")) == event["rule_id"]
                and int(claimed.get("rule_version", 0)) == int(event["version"])
                and claimed.get("trigger_kind") == "device_event"
                and claimed.get("definition") == event["definition"]
                and claimed.get("action") == event["definition"].get("action")
                and claimed.get("action", {}).get("type") in self.dispatchable_actions
                and evidence == event["evidence"]
            )
            live = self.store.connection.execute(
                "SELECT version,definition_json,enabled,authorized_version,deleted_at_utc "
                "FROM automation_rules WHERE rule_id=?", (event["rule_id"],),
            ).fetchone()
            if live is not None:
                try:
                    current = validate_definition(json.loads(str(live["definition_json"])), self.store)
                except Exception:
                    valid = False
                else:
                    valid = bool(valid and int(live["version"]) == int(event["version"])
                                 and bool(live["enabled"]) and live["authorized_version"] == int(event["version"])
                                 and live["deleted_at_utc"] is None and current == event["definition"]
                                 and self.global_enabled())
            else:
                valid = False
            if valid:
                self._armed_device_event = None
                return claimed
            self._reject_device_dispatch(str(run_id))
            return None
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
            and claimed.get("action", {}).get("type") in self.dispatchable_actions
            and isinstance(evidence, dict)
            and evidence.get("local_occurrence_key") == armed["occurrence_key"]
        )
        if valid and armed["definition"]["action"]["type"] == "start_workflow":
            valid = self._workflow_binding_is_current(armed.get("workflow_binding", {}))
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

    def _reject_device_dispatch(self, run_id: str) -> None:
        with _immediate(self.store.connection):
            row = self.store.connection.execute(
                "SELECT state FROM automation_runs WHERE run_id=?", (run_id,),
            ).fetchone()
            if (row is None or row["state"] != "running" or not self._worker_lock.held
                    or run_id not in self._owned_run_ids
                    or _run_worker_id_tx(self.store.connection, run_id) != self._worker_lock.worker_id):
                raise RuntimeError("拒绝不匹配的设备事件运行，但当前 worker 已不再持有该任务")
            _transition_run_tx(
                self.store.connection, run_id, "skipped", "v2_device_event_dispatch_rejected",
                {"external_action_dispatched": False}, ended_at_utc=_utc_iso(),
            )
        self._release_owned_run(run_id)
        self._armed_device_event = None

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

    def _read_unacknowledged_workflow_request(
        self, connection: sqlite3.Connection, automation_run_id: str, expected: dict[str, Any],
    ) -> dict[str, str] | None:
        """Find a V1 workflow request committed before its automation response was lost."""
        links = connection.execute(
            "SELECT * FROM workflow_runs WHERE source_kind='automation' AND source_id=? "
            "ORDER BY rowid LIMIT 2", (str(automation_run_id),),
        ).fetchall()
        if not links:
            return None
        if len(links) != 1 or not self.workflow_link_enabled:
            raise RuntimeError("automation-to-workflow link is missing, duplicated, or not licensed")
        link = dict(links[0])
        binding = expected.get("workflow_binding")
        definition = binding.get("definition") if isinstance(binding, dict) else None
        if (not isinstance(binding, dict) or not binding.get("available")
                or str(link["workflow_id"]) != str(binding.get("workflow_id"))
                or int(link["workflow_version"]) != int(binding.get("version", 0))
                or str(link["source_rule_id"]) != str(expected["rule_id"])
                or int(link["source_rule_version"]) != int(expected["version"])
                or str(link["source_rule_run_id"]) != str(automation_run_id)
                or json.loads(str(link["definition_json"])) != definition):
            raise RuntimeError("unacknowledged workflow request differs from the authorized binding")
        steps = connection.execute(
            "SELECT step_id,step_order,workflow_version,step_type,step_json,state "
            "FROM workflow_run_steps WHERE run_id=? ORDER BY step_order", (str(link["run_id"]),),
        ).fetchall()
        expected_steps = definition.get("steps", []) if isinstance(definition, dict) else []
        if len(steps) != len(expected_steps) or any(
            int(item["step_order"]) != index
            or int(item["workflow_version"]) != int(binding["version"])
            or str(item["step_id"]) != str(step.get("id"))
            or str(item["step_type"]) != str(step.get("type"))
            or json.loads(str(item["step_json"])) != step
            or str(item["state"]) not in {"pending", "running", "completed", "failed", "cancelled", "skipped", "unknown"}
            for index, (item, step) in enumerate(zip(steps, expected_steps))
        ):
            raise RuntimeError("unacknowledged V1 workflow step snapshot is incomplete or mismatched")
        events = connection.execute(
            "SELECT event_name,state FROM workflow_events WHERE run_id=? ORDER BY rowid",
            (str(link["run_id"]),),
        ).fetchall()
        if not events or str(events[0]["event_name"]) != "run_created" or str(events[0]["state"]) != "queued":
            raise RuntimeError("unacknowledged V1 workflow has no matching creation event")
        step_states = {str(item["state"]) for item in steps}
        if str(link["state"]) == "queued" and (
                [str(item["event_name"]) for item in events] != ["run_created"]
                or step_states != {"pending"}):
            raise RuntimeError("queued unacknowledged workflow has unexpected execution facts")
        if str(link["state"]) == "cancelled" and (
                [str(item["event_name"]) for item in events]
                != ["run_created", "run_cancelled_before_next_step"]
                or str(events[-1]["state"]) != "cancelled"
                or step_states != {"cancelled"}):
            raise RuntimeError("cancelled unacknowledged workflow has unexpected step facts")
        if connection.execute(
            "SELECT COUNT(*) FROM workflow_activities WHERE run_id=?", (str(link["run_id"]),),
        ).fetchone()[0]:
            raise RuntimeError("unacknowledged nonterminal workflow unexpectedly has an activity")
        return {"run_id": str(link["run_id"]), "state": str(link["state"])}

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
                    or str(run["state"]) not in {"queued", "claimed", "running", "awaiting_confirmation", "completed", "failed", "skipped", "cancelled", "missed", "unknown"}):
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
            if state == "awaiting_confirmation" and names != [
                    "scheduled_run_queued", "run_claimed", "action_started", "user_confirmation_requested"]:
                raise RuntimeError("workspace request event sequence is incomplete or contradictory")
            if state == "failed" and names != [
                    "scheduled_run_queued", "run_claimed", "action_started", "action_failed"]:
                raise RuntimeError("failed occurrence event sequence is incomplete or contradictory")
            if state == "skipped" and not (
                    names == ["scheduled_occurrence_skipped"]
                    or names == ["scheduled_run_queued", "run_claimed", "action_started",
                                 "v2_schedule_dispatch_rejected"]):
                raise RuntimeError("skipped occurrence event sequence is unknown")
            workflow_run_id = ""
            workflow_request_state = ""
            if state in {"completed", "awaiting_confirmation"}:
                action_type = expected["definition"]["action"]["type"]
                expected_activity = ("record_event" if action_type == "start_workflow" else action_type)
                if (not activity or activity["run_id"] != run_id
                        or activity["activity_type"] != expected_activity
                        or names[-1:] != (["user_confirmation_requested"] if state == "awaiting_confirmation"
                                          else ["action_completed"])):
                    raise RuntimeError("V1 completion, event, and activity facts disagree")
                result = json.loads(str(run["result_json"] or "{}"))
                if result.get("activity_persisted") is not True:
                    raise RuntimeError("V1 result does not prove an activity write")
                if action_type == "record_event":
                    action = expected["definition"]["action"]
                    if activity["title"] != action["title"] or activity["content"] != action["note"]:
                        raise RuntimeError("V1 event content differs from the authorized local action")
                elif action_type == "notification":
                    action = expected["definition"]["action"]
                    if (activity["title"] != action["title"]
                            or activity["content"] != action["message"]
                            or json.loads(str(activity["payload_json"] or "{}"))
                            != {"presentation": "persistent_in_app_activity"}):
                        raise RuntimeError("V1 notification activity differs from authorized in-app content")
                elif action_type == "workspace_confirmation":
                    action = expected["definition"]["action"]
                    if (state != "awaiting_confirmation" or activity["title"] != "等待用户确认的工作空间启动"
                            or json.loads(str(activity["payload_json"] or "{}"))
                            != {"workspace_id": action["workspace_id"]}):
                        raise RuntimeError("V1 workspace confirmation request differs from authorized target")
                elif action_type == "start_workflow":
                    try:
                        payload = json.loads(str(activity["payload_json"]))
                    except (TypeError, ValueError, json.JSONDecodeError) as exc:
                        raise RuntimeError("V1 workflow request activity payload is invalid") from exc
                    workflow_run_id = str(payload.get("workflow_run_id", ""))
                    links = connection.execute(
                        "SELECT * FROM workflow_runs WHERE source_kind='automation' AND source_id=? ORDER BY rowid LIMIT 2",
                        (run_id,),
                    ).fetchall()
                    binding = expected.get("workflow_binding")
                    if (not self.workflow_link_enabled or len(links) != 1 or not workflow_run_id
                            or str(links[0]["run_id"]) != workflow_run_id
                            or not isinstance(binding, dict) or not binding.get("available")
                            or str(links[0]["workflow_id"]) != str(binding["workflow_id"])
                            or int(links[0]["workflow_version"]) != int(binding["version"])
                            or str(links[0]["source_rule_id"]) != str(expected["rule_id"])
                            or int(links[0]["source_rule_version"]) != int(expected["version"])
                            or str(links[0]["source_rule_run_id"]) != run_id
                            or str(links[0]["state"]) != "queued"
                            or payload != {"workflow_run_id": workflow_run_id}):
                        raise RuntimeError("V1 workflow linkage is missing, ambiguous, or mismatched")
                    steps = connection.execute(
                        "SELECT step_id,step_order,workflow_version,step_type,step_json,state "
                        "FROM workflow_run_steps WHERE run_id=? ORDER BY step_order", (workflow_run_id,),
                    ).fetchall()
                    definition = binding["definition"]
                    if len(steps) != len(definition.get("steps", [])) or any(
                        int(item["step_order"]) != index
                        or int(item["workflow_version"]) != int(binding["version"])
                        or str(item["step_id"]) != str(step.get("id"))
                        or str(item["step_type"]) != str(step.get("type"))
                        or json.loads(str(item["step_json"])) != step
                        or str(item["state"]) != "pending"
                        for index, (item, step) in enumerate(zip(steps, definition.get("steps", [])))
                    ):
                        raise RuntimeError("V1 workflow step snapshot differs from the authorized definition")
                    workflow_events = connection.execute(
                        "SELECT event_name,state FROM workflow_events WHERE run_id=? ORDER BY rowid",
                        (workflow_run_id,),
                    ).fetchall()
                    if len(workflow_events) != 1 or workflow_events[0]["event_name"] != "run_created" or workflow_events[0]["state"] != "queued":
                        raise RuntimeError("V1 workflow request has an inconsistent creation event")
            elif expected["definition"]["action"]["type"] == "start_workflow":
                request = self._read_unacknowledged_workflow_request(connection, run_id, expected)
                if request is not None:
                    workflow_run_id = request["run_id"]
                    workflow_request_state = request["state"]
            elif state in {"queued", "missed", "skipped", "cancelled"} and activity is not None:
                raise RuntimeError("non-completed schedule unexpectedly has an activity")
            return {"run": run, "events": events, "activity": activity,
                    "occurrenceKey": occurrence, "workflowRunId": workflow_run_id,
                    "workflowRequestState": workflow_request_state}
        finally:
            connection.rollback()
            connection.close()
