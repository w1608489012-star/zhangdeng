"""V2 one-shot dispatch gate around the existing V1 automation worker service."""

from __future__ import annotations

from copy import deepcopy
import json
from typing import Any

from super_brain.automation_rules import (
    AutomationRuleService,
    RuleAuthorizationError,
    _utc_iso,
    _immediate,
    _authorization_scope,
    _run_worker_id_tx,
    _transition_run_tx,
    validate_definition,
)


class ManualAutomationRuleService(AutomationRuleService):
    """Use V1 locking, claim and execution while pinning one approved dispatch."""

    APPROVED_ACTIONS = frozenset({"record_event", "diagnostic_summary"})

    def __init__(self, store, tasks=None, config=None, *, workflow_link_enabled: bool = False) -> None:
        if type(workflow_link_enabled) is not bool:
            raise ValueError("workflow_link_enabled must be an explicit boolean")
        super().__init__(store, tasks, config)
        self.workflow_link_enabled = workflow_link_enabled
        self._approved_dispatch: dict[str, Any] | None = None
        self.dispatch_rejection = ""

    @property
    def dispatchable_actions(self) -> frozenset[str]:
        """Keep workflow dispatch behind the explicit V2 cross-module permit."""
        if not self.workflow_link_enabled:
            return self.APPROVED_ACTIONS
        return self.APPROVED_ACTIONS | {"start_workflow"}

    def arm_dispatch(self, *, run_id: str, rule_id: str, version: int,
                     definition: dict[str, Any]) -> None:
        action = (definition.get("action") if isinstance(definition, dict) else None)
        if (not run_id or not rule_id or type(version) is not int
                or not isinstance(definition, dict)
                or definition.get("trigger") != {"type": "manual"}
                or not isinstance(action, dict)
                or action.get("type") not in self.dispatchable_actions):
            raise ValueError("manual dispatch definition is outside the approved local action set")
        if (action.get("type") == "start_workflow"
                and not self._workflow_action_is_current(action)):
            raise ValueError("workflow link is not enabled, authorized, or current")
        self._approved_dispatch = {
            "run_id": run_id,
            "rule_id": rule_id,
            "version": version,
            "definition": deepcopy(definition),
        }
        self.dispatch_rejection = ""

    def disarm_dispatch(self) -> None:
        self._approved_dispatch = None

    def claim_next(self, *, now_epoch: float | None = None):
        """Refuse V1's global FIFO claim unless its queue is exactly this preview."""
        approved = self._approved_dispatch
        if approved is None:
            return None
        rows = self.store.connection.execute(
            "SELECT run_id FROM automation_runs WHERE state='queued' ORDER BY rowid LIMIT 2"
        ).fetchall()
        if len(rows) != 1 or str(rows[0]["run_id"]) != approved["run_id"]:
            return None
        return super().claim_next(now_epoch=now_epoch)

    def begin_action(self, run_id: str, *, now_epoch: float | None = None):
        # V1 rechecks the current version, authorization scope, global gate,
        # rule gate and worker lock in its own transaction. The returned action
        # is the exact snapshot V1 is about to dispatch.
        try:
            claimed = super().begin_action(run_id, now_epoch=now_epoch)
        except RuleAuthorizationError:
            # A V1 authorization refusal can leave this worker's run claimed,
            # before the action has started. If it is the exact armed run and
            # this service still owns its lock, durably reject it without
            # dispatching. Do not reinterpret storage or runtime failures.
            approved = self._approved_dispatch
            if (approved is None or approved["run_id"] != str(run_id)
                    or run_id not in self._owned_run_ids or not self._worker_lock.held):
                raise
            self._reject_dispatch(run_id, "v1_authorization_rejected_before_dispatch")
            return None
        if claimed is None:
            return None
        approved = self._approved_dispatch
        definition = claimed.get("definition")
        valid = bool(
            approved
            and str(claimed.get("run_id")) == approved["run_id"] == str(run_id)
            and str(claimed.get("rule_id")) == approved["rule_id"]
            and int(claimed.get("rule_version", 0)) == approved["version"]
            and claimed.get("trigger_kind") == "manual"
            and definition == approved["definition"]
            and isinstance(definition, dict)
            and definition.get("trigger") == {"type": "manual"}
            and isinstance(claimed.get("action"), dict)
            and claimed["action"] == definition.get("action")
            and claimed["action"].get("type") in self.dispatchable_actions
        )
        if valid:
            valid = self._live_dispatch_matches(approved, claimed, str(run_id))
        # This gate executes after V1 has atomically moved the run to running,
        # but before AutomationRuleService.execute_action dispatches anything.
        # A mismatch is durably rejected through V1's transition helper and
        # releases this service's own claimed worker lock.
        if valid:
            self._approved_dispatch = None
            return claimed
        self._reject_dispatch(run_id, "manual_scope_or_confirmed_definition_mismatch")
        return None

    def _live_dispatch_matches(self, approved: dict[str, Any], claimed: dict[str, Any],
                               run_id: str) -> bool:
        settings = self.store.connection.execute(
            "SELECT enabled FROM automation_settings WHERE singleton_id=1"
        ).fetchone()
        rule = self.store.connection.execute(
            "SELECT * FROM automation_rules WHERE rule_id=? AND deleted_at_utc IS NULL",
            (approved["rule_id"],),
        ).fetchone()
        run = self.store.connection.execute(
            "SELECT * FROM automation_runs WHERE run_id=?", (run_id,),
        ).fetchone()
        if settings is None or not bool(settings["enabled"]) or rule is None or run is None:
            return False
        try:
            live_definition = validate_definition(json.loads(str(rule["definition_json"])), self.store)
            live_scope = json.loads(str(rule["authorization_scope_json"] or "null"))
            run_evidence = json.loads(str(run["trigger_evidence_json"] or "{}"))
        except (ValueError, TypeError, json.JSONDecodeError):
            return False
        action = live_definition.get("action", {}) if isinstance(live_definition, dict) else {}
        if (action.get("type") == "start_workflow"
                and not self._workflow_action_is_current(action)):
            return False
        return bool(
            str(rule["rule_id"]) == approved["rule_id"]
            and int(rule["version"]) == approved["version"]
            and bool(rule["enabled"])
            and rule["authorized_version"] == approved["version"]
            and live_definition == approved["definition"]
            and live_definition.get("trigger") == {"type": "manual"}
            and live_definition.get("action", {}).get("type") in self.dispatchable_actions
            and live_scope == _authorization_scope(live_definition["action"])
            and str(run["run_id"]) == run_id
            and str(run["rule_id"]) == approved["rule_id"]
            and int(run["rule_version"]) == approved["version"]
            and str(run["trigger_kind"]) == "manual"
            and str(run["action_type_v8"] or run["action_type"])
            == approved["definition"]["action"]["type"]
            and run_evidence == {"source": "user_interface"}
            and str(run["state"]) == "running"
            and self._worker_lock.held
            and run_id in self._owned_run_ids
            and _run_worker_id_tx(self.store.connection, run_id) == self._worker_lock.worker_id
        )

    def _workflow_action_is_current(self, action: dict[str, Any]) -> bool:
        """Recheck the exact V1 workflow version and its independent authorization."""
        if (not self.workflow_link_enabled or not isinstance(action, dict)
                or set(action) != {"type", "workflow_id", "workflow_version"}
                or action.get("type") != "start_workflow"
                or not isinstance(action.get("workflow_id"), str)
                or type(action.get("workflow_version")) is not int
                or action["workflow_version"] < 1):
            return False
        try:
            from super_brain.workflow import WorkflowService, validate_definition as validate_workflow

            workflow = WorkflowService(self.store, self.tasks).get_workflow(action["workflow_id"])
            if (workflow is None or workflow.get("definition_error") is not None
                    or not bool(workflow.get("enabled"))
                    or workflow.get("authorized_version") != action["workflow_version"]
                    or type(workflow.get("version")) is not int
                    or workflow["version"] != action["workflow_version"]):
                return False
            definition = workflow.get("definition")
            return validate_workflow(definition, self.store) == definition
        except Exception:
            return False

    def _reject_dispatch(self, run_id: str, reason: str) -> None:
        try:
            with _immediate(self.store.connection):
                row = self.store.connection.execute(
                    "SELECT state FROM automation_runs WHERE run_id = ?", (run_id,),
                ).fetchone()
                if (row is not None and row["state"] in {"claimed", "running"}
                        and self._worker_lock.held and run_id in self._owned_run_ids):
                    _transition_run_tx(
                        self.store.connection, run_id, "skipped",
                        "v2_manual_dispatch_rejected",
                        {"reason": reason, "external_action_dispatched": False},
                        ended_at_utc=_utc_iso(),
                    )
                else:
                    raise RuntimeError("dispatch rejection no longer owns a pre-action run")
            self._release_owned_run(run_id)
            self._approved_dispatch = None
            self.dispatch_rejection = "dispatch_rejected"
        except Exception:
            # Keep both the ownership lock and approval context if rejection
            # cannot be durably recorded and independently verified.
            self.dispatch_rejection = "dispatch_rejection_unverified"

