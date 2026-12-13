"""Protect completeness of the unapproved contracts and fault matrices."""
from __future__ import annotations

import json
from pathlib import Path


def _read(name):
    root = Path(__file__).resolve().parents[1] / "contracts"
    return json.loads((root / name).read_text(encoding="utf-8"))


def test_fourteen_security_contracts_are_present_and_uniquely_named():
    document = _read("security_contracts_14.json")
    entries = document["contracts"]
    assert len(entries) == 14
    assert [entry["id"] for entry in entries] == [f"SEC-{i:02d}" for i in range(1, 15)]
    assert all(entry["requirement"].strip() for entry in entries)
    assert all(entry["status"] == "partial_candidate" or
               entry["status"] == "native_required_env_blocked" for entry in entries)
    assert document["formal_status"] == "PROPOSED_NOT_APPROVED"


def test_eleven_fault_boundaries_are_distinct_and_have_evidence_modes():
    document = _read("fault_recovery_11.json")
    entries = document["cases"]
    assert len(entries) == 11
    assert [entry["id"] for entry in entries] == [f"FR-{i:02d}" for i in range(1, 12)]
    assert len({entry["boundary"] for entry in entries}) == 11
    assert all(entry["injection"] and entry["required_observation"] and
               entry["evidence_kind"] and entry["candidate_nodes"] for entry in entries)
    assert "Real child process exits" in entries[0]["injection"]
    assert "native required" in entries[1]["evidence_kind"]
    assert document["no_automatic_retry_resume_rollback_or_cleanup"] is True


def test_eight_recovery_observations_are_read_only_and_non_automatic():
    document = _read("recovery_observations_8.json")
    entries = document["observations"]
    expected = {
        "observed_no_effect", "observed_source_and_target", "observed_target_only",
        "observed_temp_only", "identity_changed", "access_denied", "unreadable", "ambiguous",
    }
    assert len(entries) == 8
    assert {entry["outcome"] for entry in entries} == expected
    assert all(entry["writes_allowed"] is False and entry["automatic_action"] is False
               for entry in entries)
    assert document["status"] == "PROPOSED_NOT_APPROVED"
