"""Narrow execution fence for the explicit isolated workflow manual-run lab.

The V1 runner remains the only executor.  This subclass checks the immutable
run snapshot before it is claimed and again immediately before each step.  Any
step outside the small local vocabulary is durably cancelled before dispatch.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping

from super_brain.workflow import (
    WorkflowAuthorizationError,
    WorkflowRunner,
    WorkflowService,
    validate_definition,
)


class _DenyAllLauncher:
    """A second hard stop: this lab can never launch an application."""

    def launch(self, _authorization: Any) -> Any:
        raise WorkflowAuthorizationError("手动工作流实验禁止外部程序启动")


class ApprovedWorkflowRunner(WorkflowRunner):
    # notification and record_event are V1 local SQLite activity steps. They do
    # not call Windows notification APIs, open files, or launch programs.
    ALLOWED_TYPES = frozenset({
        "device_status", "diagnostic_summary", "execution_summary",
        "notification", "record_event",
    })

    CROSS_MODULE_TYPES = frozenset({
        "workspace_check", "authorized_targets_check", "approval", "workspace_launch",
    })

    def __init__(self, database_path: str | Path, *, cross_module_enabled: bool = False,
                 automation_source_enabled: bool = False, launcher: Any | None = None) -> None:
        self.cross_module_enabled = bool(cross_module_enabled)
        self.automation_source_enabled = bool(automation_source_enabled)
        self._allowed_types = set(self.ALLOWED_TYPES)
        if self.cross_module_enabled:
            self._allowed_types.update(self.CROSS_MODULE_TYPES)
        self._approved_snapshots: dict[str, tuple[str, int, tuple[tuple[str, str], ...]]] = {}
        # The default remains a hard deny. A real launcher must be explicitly
        # supplied by the persistent V2 user-application authorization adapter.
        super().__init__(Path(database_path), launcher=launcher or _DenyAllLauncher())

    @staticmethod
    def _approved_definition(definition: Any, store: Any, *,
                             cross_module_enabled: bool = False) -> dict[str, Any] | None:
        if not isinstance(definition, dict) or set(definition) != {"on_failure", "steps"}:
            return None
        steps = definition.get("steps")
        if not isinstance(steps, list) or not 2 <= len(steps) <= 8:
            return None
        allowed_types = set(ApprovedWorkflowRunner.ALLOWED_TYPES)
        if cross_module_enabled:
            allowed_types.update(ApprovedWorkflowRunner.CROSS_MODULE_TYPES)
        if any(not isinstance(step, dict) or step.get("type") not in allowed_types for step in steps):
            return None
        try:
            canonical = validate_definition(definition, store)
        except Exception:
            return None
        if canonical != definition:
            return None
        if not cross_module_enabled and any(
                step.get("type") in ApprovedWorkflowRunner.CROSS_MODULE_TYPES for step in steps):
            return None
        # Workspace launch may only occur in the exact V1 approval pair. The
        # V1 validator enforces adjacency and shared workspace identity.
        launches = [step for step in steps if step.get("type") == "workspace_launch"]
        if launches and (not cross_module_enabled or len(launches) != 1):
            return None
        if any(step.get("type") == "approval" for step in steps) and not launches:
            return None
        return canonical

    @staticmethod
    def _decode(value: Any) -> dict[str, Any] | None:
        try:
            result = json.loads(str(value))
        except (TypeError, ValueError, json.JSONDecodeError):
            return None
        return result if isinstance(result, dict) else None

    def _cancel_before_dispatch(self, service: WorkflowService, run_id: str) -> None:
        row = service.store.connection.execute(
            "SELECT state FROM workflow_runs WHERE run_id = ?", (run_id,),
        ).fetchone()
        if row is not None and str(row["state"]) in {"queued", "running", "awaiting_approval"}:
            try:
                service.cancel(run_id)
            except WorkflowAuthorizationError:
                # A concurrent terminal transition is re-read by the caller;
                # it is never treated as a successful run by this guard.
                pass

    def _claim_run(self, service: WorkflowService, run_id: str, lock: Any) -> int | None:
        connection = service.store.connection
        row = connection.execute("SELECT * FROM workflow_runs WHERE run_id = ?", (run_id,)).fetchone()
        if row is None:
            return None
        source_kind = str(row["source_kind"])
        if source_kind != "manual" and not (
                source_kind == "automation" and self.automation_source_enabled
                and self._automation_provenance_matches(service, row)):
            self._cancel_before_dispatch(service, run_id)
            return None
        definition = self._decode(row["definition_json"])
        canonical = self._approved_definition(
            definition, service.store, cross_module_enabled=self.cross_module_enabled,
        )
        if canonical is None:
            self._cancel_before_dispatch(service, run_id)
            return None
        current = service.get_workflow(str(row["workflow_id"]))
        if (current is None or not bool(current["enabled"])
                or current.get("authorized_version") != int(row["workflow_version"])
                or int(current["version"]) != int(row["workflow_version"])
                or current.get("definition") != canonical):
            self._cancel_before_dispatch(service, run_id)
            return None
        step_rows = connection.execute(
            "SELECT step_id, workflow_version, step_type, step_json FROM workflow_run_steps "
            "WHERE run_id = ? ORDER BY step_order", (run_id,),
        ).fetchall()
        # Persist an exact, canonical signature for every step. Cross-module
        # approval/launch steps carry target identity and prompt fields that
        # must remain bound to the immutable V1 run snapshot.
        expected = tuple(
            (str(step["id"]), json.dumps(step, ensure_ascii=False, sort_keys=True, separators=(",", ":")))
            for step in canonical["steps"]
        )
        actual: list[tuple[str, str]] = []
        if len(step_rows) != len(expected):
            self._cancel_before_dispatch(service, run_id)
            return None
        for item, approved in zip(step_rows, canonical["steps"]):
            step_json = self._decode(item["step_json"])
            if (int(item["workflow_version"]) != int(row["workflow_version"])
                    or str(item["step_id"]) != str(approved["id"])
                    or str(item["step_type"]) != str(approved["type"])
                    or step_json != approved):
                self._cancel_before_dispatch(service, run_id)
                return None
            actual.append((str(item["step_id"]), json.dumps(
                step_json, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
            )))
        if tuple(actual) != expected:
            self._cancel_before_dispatch(service, run_id)
            return None
        self._approved_snapshots[run_id] = (str(row["workflow_id"]), int(row["workflow_version"]), expected)
        return super()._claim_run(service, run_id, lock)

    def _automation_provenance_matches(self, service: WorkflowService, workflow_run: Mapping[str, Any]) -> bool:
        """Require a completed, authorized V1 rule occurrence and its exact V1 link facts."""
        if not self.automation_source_enabled:
            return False
        workflow_run = dict(workflow_run)
        connection = service.store.connection
        source_run_id = str(workflow_run.get("source_id", ""))
        rule_run_id = str(workflow_run.get("source_rule_run_id", ""))
        rule_id = str(workflow_run.get("source_rule_id", ""))
        if (not source_run_id or source_run_id != rule_run_id or not rule_id
                or str(workflow_run.get("source_kind")) != "automation"):
            return False
        automation_run = connection.execute(
            "SELECT * FROM automation_runs WHERE run_id=?", (source_run_id,),
        ).fetchone()
        rule = connection.execute(
            "SELECT * FROM automation_rules WHERE rule_id=?", (rule_id,),
        ).fetchone()
        settings = connection.execute(
            "SELECT enabled FROM automation_settings WHERE singleton_id=1",
        ).fetchone()
        skill = connection.execute(
            "SELECT enabled FROM skills WHERE skill_id='automation.rules'",
        ).fetchone()
        activities = connection.execute(
            "SELECT activity_type,payload_json FROM automation_activities WHERE run_id=? LIMIT 2",
            (source_run_id,),
        ).fetchall()
        source_links = connection.execute(
            "SELECT run_id FROM workflow_runs WHERE source_kind='automation' AND source_id=? LIMIT 2",
            (source_run_id,),
        ).fetchall()
        if (automation_run is None or rule is None or settings is None or not bool(settings["enabled"])
                or skill is None or not bool(skill["enabled"]) or len(activities) != 1
                or len(source_links) != 1 or str(source_links[0]["run_id"]) != str(workflow_run["run_id"])):
            return False
        if (str(automation_run["state"]) != "completed"
                or str(automation_run["rule_id"]) != rule_id
                or int(automation_run["rule_version"]) != int(workflow_run.get("source_rule_version") or 0)
                or int(rule["version"]) != int(automation_run["rule_version"])
                or rule["authorized_version"] != rule["version"]
                or not bool(rule["enabled"]) or rule["deleted_at_utc"] is not None
                or int(workflow_run.get("source_rule_version") or 0) != int(rule["version"])):
            return False
        try:
            from super_brain.automation_rules import validate_definition as validate_automation_definition
            definition = json.loads(str(rule["definition_json"]))
            canonical_rule = validate_automation_definition(definition, service.store)
            result = json.loads(str(automation_run["result_json"] or "{}"))
            payload = json.loads(str(activities[0]["payload_json"] or "{}"))
            trigger_evidence = json.loads(str(automation_run["trigger_evidence_json"] or "{}"))
        except Exception:
            return False
        action = canonical_rule.get("action", {})
        trigger = canonical_rule.get("trigger", {})
        workflow_definition = self._decode(workflow_run["definition_json"])
        if (canonical_rule != definition or set(action) != {"type", "workflow_id", "workflow_version"}
                or action.get("type") != "start_workflow"
                or action.get("workflow_id") != str(workflow_run["workflow_id"])
                or type(action.get("workflow_version")) is not int
                or action.get("workflow_version") != int(workflow_run["workflow_version"])
                or result.get("action_type") != "start_workflow"
                or str(activities[0]["activity_type"]) != "record_event"
                or payload != {"workflow_run_id": str(workflow_run["run_id"])}
                or str(workflow_run.get("source_id")) != source_run_id
                or workflow_definition is None):
            return False
        trigger_kind = str(automation_run["trigger_kind"])
        if trigger_kind == "manual":
            if trigger != {"type": "manual"} or trigger_evidence != {"source": "user_interface"}:
                return False
        elif trigger_kind == "schedule":
            occurrence = str(automation_run["dedupe_key"] or "")
            if (trigger.get("type") != "schedule" or not occurrence.startswith("schedule:")
                    or trigger_evidence.get("local_occurrence_key") != occurrence[len("schedule:"):]):
                return False
        else:
            return False
        current_workflow = service.get_workflow(str(workflow_run["workflow_id"]))
        return bool(
            current_workflow is not None and bool(current_workflow["enabled"])
            and current_workflow.get("authorized_version") == int(workflow_run["workflow_version"])
            and int(current_workflow["version"]) == int(workflow_run["workflow_version"])
            and current_workflow.get("definition") == workflow_definition
        )

    def _matches_approved_step(self, run_id: str, step: Mapping[str, Any]) -> bool:
        approved = self._approved_snapshots.get(run_id)
        if approved is None:
            return False
        step_id = str(step.get("id", ""))
        expected = next((entry for entry in approved[2] if entry[0] == step_id), None)
        if expected is None:
            return False
        try:
            return dict(step) == json.loads(expected[1])
        except (TypeError, ValueError, json.JSONDecodeError):
            return False

    def _begin_step(self, service: WorkflowService, run_id: str, step: Mapping[str, Any],
                    lock: Any, generation: int) -> bool:
        approved = self._approved_snapshots.get(run_id)
        connection = service.store.connection
        row = connection.execute(
            "SELECT * FROM workflow_runs WHERE run_id = ?", (run_id,),
        ).fetchone()
        step_row = connection.execute(
            "SELECT step_id, workflow_version, step_type, step_json FROM workflow_run_steps "
            "WHERE run_id = ? AND step_id = ?", (run_id, str(step.get("id", ""))),
        ).fetchone()
        current_step = self._decode(step_row["step_json"]) if step_row is not None else None
        expected = None
        if approved is not None:
            expected = next((entry for entry in approved[2] if entry[0] == str(step.get("id", ""))), None)
        source_valid = bool(row is not None and (
            str(row["source_kind"]) == "manual"
            or (str(row["source_kind"]) == "automation" and self.automation_source_enabled
                and self._automation_provenance_matches(service, row))
        ))
        valid = bool(
            source_valid
            and
            approved is not None and row is not None and step_row is not None and expected is not None
            and (str(row["workflow_id"]), int(row["workflow_version"])) == approved[:2]
            and str(step.get("type", "")) in self._allowed_types
            and self._matches_approved_step(run_id, step)
            and (str(step_row["step_id"]), str(step_row["step_type"]), int(step_row["workflow_version"]))
                == (expected[0], str(step.get("type", "")), approved[1])
            and current_step == dict(step)
        )
        if not valid:
            self._cancel_before_dispatch(service, run_id)
            # V1 owns the durable cancellation and step transition. Its
            # _begin_step sees cancel_requested and will not execute the step.
        return super()._begin_step(service, run_id, step, lock, generation)

    def _execute_readonly(self, tasks: Any, step: Mapping[str, Any]) -> dict[str, Any]:
        kind = str(step.get("type", ""))
        if kind in {"device_status", "diagnostic_summary"} and set(step) == {"id", "type"}:
            return super()._execute_readonly(tasks, step)
        if self.cross_module_enabled and kind in {"workspace_check", "authorized_targets_check"}:
            return super()._execute_readonly(tasks, step)
        raise WorkflowAuthorizationError("此隔离模式拒绝未批准的只读步骤")

    def _commit_local_activity(self, service: WorkflowService, run_id: str,
                               step: Mapping[str, Any], lock: Any, generation: int) -> None:
        kind = str(step.get("type", ""))
        valid = (
            kind == "execution_summary" and set(step) == {"id", "type"}
        ) or (
            kind == "notification" and set(step) == {"id", "type", "title", "message"}
        ) or (
            kind == "record_event" and set(step) == {"id", "type", "title", "note"}
        )
        if not valid:
            raise WorkflowAuthorizationError("此隔离模式拒绝不符合 V1 本地活动字段合同的步骤")
        super()._commit_local_activity(service, run_id, step, lock, generation)

    def _execute_workspace_launch(self, *args: Any, **kwargs: Any) -> str:
        if not self.cross_module_enabled or isinstance(self.launcher, _DenyAllLauncher):
            raise WorkflowAuthorizationError("工作空间启动未通过持久会话的 V2 应用身份执行门")
        if len(args) < 4 or not isinstance(args[2], str) or not isinstance(args[3], Mapping):
            raise WorkflowAuthorizationError("工作空间启动缺少可核验的运行或步骤身份")
        run_id, step = args[2], args[3]
        if (step.get("type") != "workspace_launch"
                or set(step) != {"id", "type", "workspace_id"}
                or not self._matches_approved_step(run_id, step)):
            raise WorkflowAuthorizationError("工作空间启动步骤与本次已核验的运行快照不一致")
        return super()._execute_workspace_launch(*args, **kwargs)

    def _await_approval(self, *args: Any, **kwargs: Any) -> None:
        if not self.cross_module_enabled:
            raise WorkflowAuthorizationError("此隔离模式禁止工作流审批执行")
        if len(args) < 3 or not isinstance(args[1], str) or not isinstance(args[2], Mapping):
            raise WorkflowAuthorizationError("审批步骤缺少可核验的运行或步骤身份")
        run_id, step = args[1], args[2]
        if (step.get("type") != "approval"
                or set(step) != {"id", "type", "workspace_id", "prompt"}
                or not self._matches_approved_step(run_id, step)):
            raise WorkflowAuthorizationError("审批步骤与本次已核验的运行快照不一致")
        return super()._await_approval(*args, **kwargs)
