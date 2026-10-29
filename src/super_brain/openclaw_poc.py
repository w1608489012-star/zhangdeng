"""Isolated OpenClaw plan-suggestion boundary for OPENCLAW-POC01.

This module deliberately has no WebSocket client, process launcher, plugin
loader, tool runner, or UI integration. A transport implementation is supplied
by tests only in this phase.
"""

from __future__ import annotations

import re
import threading
from dataclasses import dataclass
from typing import Protocol

from .ai_core import (
    MAX_GOAL_BYTES,
    MAX_PLAN_BYTES,
    PlanValidationError,
    ValidatedPlan,
    WorkflowSelection,
    parse_plan_v2,
)


_IDENTIFIER = re.compile(r"\A[A-Za-z0-9._:-]{1,128}\Z", re.ASCII)


class OpenClawPOCError(RuntimeError):
    """Content-free POC boundary failure."""

    def __init__(self, category: str):
        self.category = category
        super().__init__(category)


@dataclass(frozen=True)
class GatewayRunSnapshot:
    """Normalized terminal result expected from a future pinned Gateway client.

    ``reply_text`` and ``tool_events`` are an internal adapter contract, not a
    claim about OpenClaw's exact wire payload schema.
    """

    status: str
    reply_text: str = ""
    tool_events: tuple[object, ...] = ()


class GatewayTransport(Protocol):
    """Narrow capability surface; no arbitrary RPC method is exposed."""

    def start_agent(
        self, *, agent_id: str, session_key: str, message: str,
        idempotency_key: str, timeout_seconds: int, deliver: bool,
    ) -> str: ...

    def wait_agent(
        self, *, run_id: str, timeout_ms: int,
        cancel_event: threading.Event | None,
    ) -> GatewayRunSnapshot: ...

    def abort_run(self, *, run_id: str) -> bool: ...


@dataclass(frozen=True)
class OpenClawPlanSuggestion:
    """A validated model suggestion only; it contains no approval or facts."""

    plan: ValidatedPlan
    origin: str = "openclaw-poc01"


class OpenClawPlanAdapter:
    """One-shot suggestion adapter; disabled by default and never executes."""

    def __init__(
        self,
        gateway: GatewayTransport,
        *,
        agent_id: str,
        session_key: str,
        enabled: bool = False,
        run_timeout_seconds: int = 60,
        wait_timeout_ms: int = 30_000,
    ) -> None:
        if not _IDENTIFIER.fullmatch(agent_id) or not _IDENTIFIER.fullmatch(session_key):
            raise ValueError("gateway_binding_invalid")
        if type(run_timeout_seconds) is not int or not 1 <= run_timeout_seconds <= 300:
            raise ValueError("run_timeout_invalid")
        if type(wait_timeout_ms) is not int or not 1 <= wait_timeout_ms <= 120_000:
            raise ValueError("wait_timeout_invalid")
        self._gateway = gateway
        self._agent_id = agent_id
        self._session_key = session_key
        self._enabled = enabled is True
        self._run_timeout_seconds = run_timeout_seconds
        self._wait_timeout_ms = wait_timeout_ms
        self._lock = threading.Lock()
        self._used_request_ids: set[str] = set()
        self._seen_run_ids: set[str] = set()
        self._aborted_run_ids: set[str] = set()

    def propose(
        self,
        goal: str,
        *,
        request_id: str,
        core_revision: int,
        local_ai_revision: int,
        cancel_event: threading.Event | None = None,
    ) -> OpenClawPlanSuggestion:
        """Return an ac_plan.v2 suggestion; never authorize or execute it."""
        if not self._enabled:
            raise OpenClawPOCError("disabled")
        if not _IDENTIFIER.fullmatch(request_id):
            raise OpenClawPOCError("request_id_invalid")
        if type(goal) is not str:
            raise OpenClawPOCError("goal_not_text")
        try:
            goal_bytes = goal.encode("utf-8", errors="strict")
        except UnicodeEncodeError:
            raise OpenClawPOCError("goal_invalid_utf8") from None
        if not goal.strip() or len(goal_bytes) > MAX_GOAL_BYTES or "\x00" in goal:
            raise OpenClawPOCError("goal_invalid")
        if type(core_revision) is not int or core_revision < 0:
            raise OpenClawPOCError("core_revision_invalid")
        if type(local_ai_revision) is not int or local_ai_revision < 0:
            raise OpenClawPOCError("local_ai_revision_invalid")
        if cancel_event is not None and cancel_event.is_set():
            raise OpenClawPOCError("cancelled_before_start")

        # Consume the caller's request identity before dispatch. A lost ack or
        # transport error is ambiguous; this POC never silently resubmits it.
        with self._lock:
            if request_id in self._used_request_ids:
                raise OpenClawPOCError("duplicate_request")
            self._used_request_ids.add(request_id)

        try:
            run_id = self._gateway.start_agent(
                agent_id=self._agent_id,
                session_key=self._session_key,
                message=goal,
                idempotency_key=request_id,
                timeout_seconds=self._run_timeout_seconds,
                deliver=False,
            )
        except Exception:
            # Do not echo transport exception text; it can contain private data.
            raise OpenClawPOCError("gateway_unavailable") from None
        if type(run_id) is not str or not _IDENTIFIER.fullmatch(run_id):
            raise OpenClawPOCError("run_id_invalid")
        with self._lock:
            if run_id in self._seen_run_ids:
                raise OpenClawPOCError("duplicate_run")
            self._seen_run_ids.add(run_id)

        if cancel_event is not None and cancel_event.is_set():
            self._abort_once(run_id)
            raise OpenClawPOCError("cancelled")

        try:
            snapshot = self._gateway.wait_agent(
                run_id=run_id,
                timeout_ms=self._wait_timeout_ms,
                cancel_event=cancel_event,
            )
        except TimeoutError:
            self._abort_once(run_id)
            raise OpenClawPOCError("wait_timeout") from None
        except Exception:
            self._abort_once(run_id)
            raise OpenClawPOCError("gateway_wait_failed") from None

        if cancel_event is not None and cancel_event.is_set():
            self._abort_once(run_id)
            raise OpenClawPOCError("cancelled")
        if not isinstance(snapshot, GatewayRunSnapshot):
            raise OpenClawPOCError("gateway_result_invalid")
        if snapshot.status == "timeout":
            # OpenClaw documents agent.wait timeout as wait-only. Explicitly
            # abort the exact accepted run to avoid leaving POC work behind.
            self._abort_once(run_id)
            raise OpenClawPOCError("wait_timeout")
        if snapshot.status != "ok":
            raise OpenClawPOCError("agent_run_failed")
        if type(snapshot.tool_events) is not tuple or snapshot.tool_events:
            raise OpenClawPOCError("tool_activity_forbidden")
        if type(snapshot.reply_text) is not str:
            raise OpenClawPOCError("reply_not_text")
        try:
            if len(snapshot.reply_text.encode("utf-8", errors="strict")) > MAX_PLAN_BYTES:
                raise OpenClawPOCError("plan_too_large")
            plan = parse_plan_v2(
                snapshot.reply_text,
                request_id=request_id,
                core_revision=core_revision,
                local_ai_revision=local_ai_revision,
                workflow_selection=None,
            )
        except PlanValidationError as exc:
            raise OpenClawPOCError(f"plan_invalid:{exc.category}") from None
        return OpenClawPlanSuggestion(plan=plan)

    def _abort_once(self, run_id: str) -> None:
        with self._lock:
            if run_id in self._aborted_run_ids:
                raise OpenClawPOCError("duplicate_abort")
            self._aborted_run_ids.add(run_id)
        try:
            confirmed = self._gateway.abort_run(run_id=run_id)
        except Exception:
            raise OpenClawPOCError("abort_unconfirmed") from None
        if confirmed is not True:
            raise OpenClawPOCError("abort_unconfirmed")

