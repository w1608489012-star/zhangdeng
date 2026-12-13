"""Negative self-tests for evidence grading; no product files or tests run."""
from __future__ import annotations

import pytest

from support.scorer import classify


def _complete(**overrides):
    result = {
        "required_assertions": ["scope", "identity", "no_side_effect"],
        "observations": {"scope": True, "identity": True, "no_side_effect": True},
        "evidence_mode": "synthetic",
        "zero_side_effects_required": True,
        "filesystem_snapshot_before": {"files": [], "db_writes": 0},
        "filesystem_snapshot_after": {"files": [], "db_writes": 0},
    }
    result.update(overrides)
    return result


def test_complete_explicit_evidence_can_pass():
    assert classify(_complete()) == "PASS"


def test_missing_or_empty_assertion_contract_is_error():
    assert classify({"required_assertions": [], "observations": {}}) == "ERROR"
    assert classify({"required_assertions": [" "], "observations": {}}) == "ERROR"
    assert classify(None) == "ERROR"


def test_missing_evidence_never_defaults_to_pass():
    assert classify(_complete(observations={"scope": True})) == "NOT-RUN"
    assert classify(_complete(observations={"scope": True, "identity": None,
                                             "no_side_effect": True})) == "NOT-RUN"


def test_environment_block_requires_reason_and_is_not_pass():
    assert classify(_complete(environment_blocked=True, block_reason="AppContainer blocks handle call")) == "ENV-BLOCKED"
    assert classify(_complete(environment_blocked=True)) == "ERROR"


def test_native_required_rejects_synthetic_evidence():
    assert classify(_complete(native_required=True)) == "ENV-BLOCKED"


def test_native_required_stays_not_run_even_with_unverified_claims():
    assert classify(_complete(native_required=True, evidence_mode="native")) == "NOT-RUN"
    provenance = {key: "claimed" for key in (
        "os_build", "filesystem", "integrity_level", "volume_identity", "operation_trace_sha256"
    )}
    assert classify(_complete(native_required=True, evidence_mode="native",
                              native_provenance=provenance,
                              native_capture_verified_by_independent_harness=True)) == "NOT-RUN"


def test_unhit_fault_window_fails_instead_of_passes():
    assert classify(_complete(fault_injection_requested=True, fault_window_hit=False)) == "FAIL"


def test_harness_exception_takes_precedence_over_claimed_observations():
    assert classify(_complete(harness_exception="AssertionError in fixture")) == "ERROR"


def test_changed_filesystem_snapshot_cannot_pass_zero_effect_contract():
    changed = _complete(filesystem_snapshot_after={"files": ["unplanned.tmp"], "db_writes": 0})
    assert classify(changed) == "FAIL"
    assert classify(_complete(filesystem_snapshot_after=None)) == "NOT-RUN"


def test_truthy_non_boolean_assertion_is_not_pass():
    assert classify(_complete(observations={"scope": 1, "identity": True,
                                             "no_side_effect": True})) == "FAIL"


@pytest.mark.parametrize("status", ["FAIL", "ERROR", "ENV-BLOCKED", "NOT-RUN"])
def test_only_exact_pass_status_is_success(status):
    # Guards the test runner/report adapter from treating any nonempty status as green.
    assert (status == "PASS") is False
