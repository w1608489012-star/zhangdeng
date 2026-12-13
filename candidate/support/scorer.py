"""Strict evidence classifier for the unapproved TG01 test candidate."""
from __future__ import annotations

from typing import Any


def classify(evidence: dict[str, Any]) -> str:
    """Missing evidence and synthetic observations can never become PASS."""
    if not isinstance(evidence, dict):
        return "ERROR"
    if evidence.get("harness_exception"):
        return "ERROR"
    required = evidence.get("required_assertions")
    if (not isinstance(required, list) or not required
            or any(not isinstance(name, str) or not name.strip() for name in required)
            or len(set(required)) != len(required)):
        return "ERROR"
    if evidence.get("environment_blocked") is True:
        if not isinstance(evidence.get("block_reason"), str) or not evidence["block_reason"].strip():
            return "ERROR"
        return "ENV-BLOCKED"
    if evidence.get("native_required") is True:
        if evidence.get("evidence_mode") != "native":
            return "ENV-BLOCKED"
        # This portable candidate has no trusted native capture verifier. A
        # native claim must be adjudicated separately, never by this scorer.
        return "NOT-RUN"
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
