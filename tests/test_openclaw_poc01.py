from __future__ import annotations

import json
import threading

import pytest

from super_brain.ai_core import PLAN_PROTOCOL_V2, TOOL_DEVICE_HEALTH
from super_brain.openclaw_poc import (
    GatewayRunSnapshot,
    OpenClawPOCError,
    OpenClawPlanAdapter,
)


def _plan(**extra: object) -> str:
    document: dict[str, object] = {
        "version": PLAN_PROTOCOL_V2,
        "goal_summary": "检查本地电脑状态",
        "steps": [{"id": "s1", "tool": TOOL_DEVICE_HEALTH, "reason": "读取已有状态"}],
        "limitations": "仅为建议，未读取或执行",
    }
    document.update(extra)
    return json.dumps(document, ensure_ascii=False)


class SimulatedGateway:
    """In-memory Gateway contract fixture; no socket, model, or process."""

    def __init__(self, snapshot: GatewayRunSnapshot | None = None):
        self.snapshot = snapshot or GatewayRunSnapshot("ok", _plan())
        self.calls: list[tuple[str, dict[str, object]]] = []
        self.offline = False
        self.cancel_after_wait = False
        self.cancel_event: threading.Event | None = None
        self.wait_cancel_event: threading.Event | None = None
        self.run_id = "run-001"

    def start_agent(self, **params: object) -> str:
        self.calls.append(("agent", dict(params)))
        if self.offline:
            raise ConnectionError("private transport details must not be surfaced")
        return self.run_id

    def wait_agent(
        self, *, run_id: str, timeout_ms: int,
        cancel_event: threading.Event | None,
    ) -> GatewayRunSnapshot:
        self.wait_cancel_event = cancel_event
        self.calls.append(("agent.wait", {"run_id": run_id, "timeout_ms": timeout_ms}))
        if self.cancel_after_wait and self.cancel_event is not None:
            self.cancel_event.set()
        return self.snapshot

    def abort_run(self, *, run_id: str) -> bool:
        self.calls.append(("sessions.abort", {"run_id": run_id}))
        return True


def _adapter(gateway: SimulatedGateway, *, enabled: bool = True) -> OpenClawPlanAdapter:
    return OpenClawPlanAdapter(
        gateway,
        agent_id="zhangdeng-poc",
        session_key="openclaw-poc01",
        enabled=enabled,
        run_timeout_seconds=10,
        wait_timeout_ms=50,
    )


def _propose(adapter: OpenClawPlanAdapter, *, request_id: str = "req-001"):
    return adapter.propose(
        "检查电脑状态",
        request_id=request_id,
        core_revision=4,
        local_ai_revision=2,
    )


def test_valid_plan_uses_one_agent_then_wait_and_returns_suggestion_only():
    gateway = SimulatedGateway()
    suggestion = _propose(_adapter(gateway))

    assert suggestion.plan.version == PLAN_PROTOCOL_V2
    assert suggestion.origin == "openclaw-poc01"
    assert [method for method, _ in gateway.calls] == ["agent", "agent.wait"]
    start = gateway.calls[0][1]
    assert start["agent_id"] == "zhangdeng-poc"
    assert start["session_key"] == "openclaw-poc01"
    assert start["idempotency_key"] == "req-001"
    assert start["deliver"] is False
    assert not hasattr(suggestion, "approval")
    assert not hasattr(suggestion, "tool_facts")


def test_adapter_is_disabled_by_default():
    gateway = SimulatedGateway()
    with pytest.raises(OpenClawPOCError, match="disabled"):
        _propose(_adapter(gateway, enabled=False))
    assert gateway.calls == []


def test_illegal_plan_tool_is_rejected_by_existing_ac_plan_v2_parser():
    gateway = SimulatedGateway(GatewayRunSnapshot("ok", _plan_with_tool("shell.execute")))
    with pytest.raises(OpenClawPOCError, match="plan_invalid:tool_not_allowed"):
        _propose(_adapter(gateway))


def _plan_with_tool(tool: str) -> str:
    return json.dumps({
        "version": PLAN_PROTOCOL_V2,
        "goal_summary": "检查本地电脑状态",
        "steps": [{"id": "s1", "tool": tool, "reason": "读取已有状态"}],
        "limitations": "仅为建议，未执行",
    }, ensure_ascii=False)


def test_model_tool_activity_is_rejected_even_if_final_plan_is_valid():
    gateway = SimulatedGateway(GatewayRunSnapshot(
        "ok", _plan(), tool_events=({"name": "exec", "event": "call"},),
    ))
    with pytest.raises(OpenClawPOCError, match="tool_activity_forbidden"):
        _propose(_adapter(gateway))


def test_forged_authorized_field_is_rejected_and_never_becomes_authorization():
    gateway = SimulatedGateway(GatewayRunSnapshot("ok", _plan(authorized=True)))
    with pytest.raises(OpenClawPOCError, match="plan_invalid:root_fields_invalid"):
        _propose(_adapter(gateway))


def test_gateway_offline_fails_once_without_automatic_retry():
    gateway = SimulatedGateway()
    gateway.offline = True
    with pytest.raises(OpenClawPOCError, match="gateway_unavailable"):
        _propose(_adapter(gateway))
    assert [method for method, _ in gateway.calls] == ["agent"]
    assert "private transport details" not in str(gateway.calls)


def test_wait_timeout_aborts_exact_run_without_resubmitting():
    gateway = SimulatedGateway(GatewayRunSnapshot("timeout"))
    with pytest.raises(OpenClawPOCError, match="wait_timeout"):
        _propose(_adapter(gateway))
    assert [method for method, _ in gateway.calls] == ["agent", "agent.wait", "sessions.abort"]
    assert gateway.calls[-1][1] == {"run_id": "run-001"}


def test_cancellation_aborts_exact_run_and_discards_reply():
    gateway = SimulatedGateway()
    cancel_event = threading.Event()
    gateway.cancel_event = cancel_event
    gateway.cancel_after_wait = True
    adapter = _adapter(gateway)
    with pytest.raises(OpenClawPOCError, match="cancelled"):
        adapter.propose(
            "检查电脑状态", request_id="req-001", core_revision=4,
            local_ai_revision=2, cancel_event=cancel_event,
        )
    assert [method for method, _ in gateway.calls] == ["agent", "agent.wait", "sessions.abort"]
    assert gateway.wait_cancel_event is cancel_event


def test_duplicate_request_is_rejected_before_a_second_agent_run():
    gateway = SimulatedGateway()
    adapter = _adapter(gateway)
    _propose(adapter)
    with pytest.raises(OpenClawPOCError, match="duplicate_request"):
        _propose(adapter)
    assert [method for method, _ in gateway.calls].count("agent") == 1


def test_second_agent_request_is_blocked_when_gateway_replays_a_run_id():
    gateway = SimulatedGateway()
    adapter = _adapter(gateway)
    _propose(adapter, request_id="req-001")
    with pytest.raises(OpenClawPOCError, match="duplicate_run"):
        _propose(adapter, request_id="req-002")
    assert [method for method, _ in gateway.calls].count("agent") == 2
    assert [method for method, _ in gateway.calls].count("agent.wait") == 1

