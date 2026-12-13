"""Fail-closed evidence classifiers for the unapproved TG01 candidate."""
from __future__ import annotations

from typing import Any


def classify(evidence: dict[str, Any]) -> str:
    """Classify one explicit evidence record; claimed booleans alone are insufficient."""
    if not isinstance(evidence, dict) or evidence.get("harness_exception"):
        return "ERROR"
    required = evidence.get("required_assertions")
    if (not isinstance(required, list) or not required
            or any(type(name) is not str or not name.strip() for name in required)
            or len(set(required)) != len(required)):
        return "ERROR"
    if "expected_exception_type" in evidence:
        expected = evidence.get("expected_exception_type")
        observed = evidence.get("observed_exception_type")
        if not isinstance(expected, str) or not expected or not isinstance(observed, str):
            return "NOT-RUN"
        if expected != observed:
            return "FAIL"
    if evidence.get("no_automatic_recovery") is True:
        for key in ("automatic_retry", "automatic_resume", "automatic_rollback", "automatic_cleanup"):
            if evidence.get(key) is not False:
                return "FAIL" if key in evidence else "NOT-RUN"
    expected_counts = evidence.get("expected_counts")
    if expected_counts is not None:
        observed_counts = evidence.get("observed_counts")
        if not isinstance(expected_counts, dict) or not isinstance(observed_counts, dict):
            return "NOT-RUN"
        if expected_counts != observed_counts:
            return "FAIL"
    if evidence.get("environment_blocked") is True:
        return ("ENV-BLOCKED" if isinstance(evidence.get("block_reason"), str)
                and evidence["block_reason"].strip() else "ERROR")
    if evidence.get("native_required") is True:
        # This scorer has no independent verifier for native evidence.
        return "NOT-RUN" if evidence.get("evidence_mode") == "native" else "ENV-BLOCKED"
    observations = evidence.get("observations")
    if not isinstance(observations, dict):
        return "NOT-RUN"
    if any(name not in observations or observations[name] is None for name in required):
        return "NOT-RUN"
    if evidence.get("fault_injection_requested") is True and evidence.get("fault_window_hit") is not True:
        return "FAIL"
    if any(observations[name] is not True for name in required):
        return "FAIL"
    if evidence.get("zero_side_effects_required") is True:
        before = evidence.get("filesystem_snapshot_before")
        after = evidence.get("filesystem_snapshot_after")
        if before is None or after is None:
            return "NOT-RUN"
        if before != after:
            return "FAIL"
    return "PASS"


def classify_run(expected_nodeids: list[str], reports: list[dict[str, Any]],
                 exit_code: int, *, harness_exception: str | None = None) -> str:
    """Require an exact node set and real pytest setup/call/teardown reports."""
    if harness_exception or type(exit_code) is not int:
        return "ERROR"
    if (not isinstance(expected_nodeids, list) or not expected_nodeids
            or any(type(node) is not str or not node for node in expected_nodeids)
            or len(set(expected_nodeids)) != len(expected_nodeids)
            or not isinstance(reports, list)):
        return "ERROR"
    by_node: dict[str, dict[str, str]] = {}
    errors = False
    failures = False
    skipped = False
    for report in reports:
        if not isinstance(report, dict):
            return "ERROR"
        node = report.get("nodeid")
        phase = report.get("when")
        outcome = report.get("outcome")
        if (type(node) is not str or not node
                or type(phase) is not str or phase not in ("setup", "call", "teardown")
                or type(outcome) is not str or outcome not in ("passed", "failed", "skipped")):
            return "ERROR"
        phases = by_node.setdefault(node, {})
        if phase in phases:
            return "ERROR"
        phases[phase] = outcome
        if outcome == "failed" and phase in {"setup", "teardown"}:
            errors = True
        elif outcome == "failed" and phase == "call":
            failures = True
        skipped |= outcome == "skipped"
    if set(by_node) != set(expected_nodeids):
        return "ERROR"
    if any(set(phases) != {"setup", "call", "teardown"} for phases in by_node.values()):
        return "ERROR"
    if errors:
        return "ERROR"
    if failures:
        return "FAIL"
    if skipped or any(phases.get("call") != "passed" for phases in by_node.values()):
        return "NOT-RUN" if not failures else "FAIL"
    if any(phases.get("setup") not in {None, "passed"}
           or phases.get("teardown") not in {None, "passed"}
           for phases in by_node.values()):
        return "ERROR"
    if exit_code != 0:
        return "ERROR"
    return "PASS"
