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
    ALLOWED_TYPES = frozenset({"device_status", "diagnostic_summary", "execution_summary"})

    def __init__(self, database_path: str | Path) -> None:
        self._approved_snapshots: dict[str, tuple[str, int, tuple[tuple[str, str], ...]]] = {}
        super().__init__(Path(database_path), launcher=_DenyAllLauncher())

    @classmethod
    def _approved_definition(cls, definition: Any, store: Any) -> dict[str, Any] | None:
        if not isinstance(definition, dict) or set(definition) != {"on_failure", "steps"}:
            return None
        steps = definition.get("steps")
        if not isinstance(steps, list) or not 2 <= len(steps) <= 8:
            return None
        if any(not isinstance(step, dict) or set(step) != {"id", "type"}
               or step.get("type") not in cls.ALLOWED_TYPES for step in steps):
            return None
        try:
            canonical = validate_definition(definition, store)
        except Exception:
            return None
        return canonical if canonical == definition else None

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
        if str(row["source_kind"]) != "manual":
            self._cancel_before_dispatch(service, run_id)
            return None
        definition = self._decode(row["definition_json"])
        canonical = self._approved_definition(definition, service.store)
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
        expected = tuple((str(step["id"]), str(step["type"])) for step in canonical["steps"])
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
            actual.append((str(item["step_id"]), str(item["step_type"])))
        if tuple(actual) != expected:
            self._cancel_before_dispatch(service, run_id)
            return None
        self._approved_snapshots[run_id] = (str(row["workflow_id"]), int(row["workflow_version"]), expected)
        return super()._claim_run(service, run_id, lock)

    def _begin_step(self, service: WorkflowService, run_id: str, step: Mapping[str, Any],
                    lock: Any, generation: int) -> bool:
        approved = self._approved_snapshots.get(run_id)
        connection = service.store.connection
        row = connection.execute(
            "SELECT workflow_id, workflow_version FROM workflow_runs WHERE run_id = ?", (run_id,),
        ).fetchone()
        step_row = connection.execute(
            "SELECT step_id, workflow_version, step_type, step_json FROM workflow_run_steps "
            "WHERE run_id = ? AND step_id = ?", (run_id, str(step.get("id", ""))),
        ).fetchone()
        current_step = self._decode(step_row["step_json"]) if step_row is not None else None
        expected = None
        if approved is not None:
            expected = next((entry for entry in approved[2] if entry[0] == str(step.get("id", ""))), None)
        valid = bool(
            approved is not None and row is not None and step_row is not None and expected is not None
            and (str(row["workflow_id"]), int(row["workflow_version"])) == approved[:2]
            and str(step.get("type", "")) in self.ALLOWED_TYPES
            and dict(step) == {"id": expected[0], "type": expected[1]}
            and (str(step_row["step_id"]), str(step_row["step_type"]), int(step_row["workflow_version"]))
                == (expected[0], expected[1], approved[1])
            and current_step == {"id": expected[0], "type": expected[1]}
        )
        if not valid:
            self._cancel_before_dispatch(service, run_id)
            # V1 owns the durable cancellation and step transition. Its
            # _begin_step sees cancel_requested and will not execute the step.
        return super()._begin_step(service, run_id, step, lock, generation)

    def _execute_readonly(self, tasks: Any, step: Mapping[str, Any]) -> dict[str, Any]:
        if (step.get("type") not in {"device_status", "diagnostic_summary"}
                or set(step) != {"id", "type"}):
            raise WorkflowAuthorizationError("此隔离模式拒绝未批准的只读步骤")
        return super()._execute_readonly(tasks, step)

    def _commit_local_activity(self, service: WorkflowService, run_id: str,
                               step: Mapping[str, Any], lock: Any, generation: int) -> None:
        if step.get("type") != "execution_summary" or set(step) != {"id", "type"}:
            raise WorkflowAuthorizationError("此隔离模式仅允许写入 V1 本地执行摘要")
        super()._commit_local_activity(service, run_id, step, lock, generation)

    def _execute_workspace_launch(self, *_args: Any, **_kwargs: Any) -> str:
        raise WorkflowAuthorizationError("此隔离模式禁止工作空间启动")

    def _await_approval(self, *_args: Any, **_kwargs: Any) -> None:
        raise WorkflowAuthorizationError("此隔离模式禁止工作流审批执行")
