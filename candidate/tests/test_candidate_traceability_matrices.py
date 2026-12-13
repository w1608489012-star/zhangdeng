"""Protect completeness of the unapproved contracts and fault matrices."""
from __future__ import annotations

import json
import os
from pathlib import Path


def _read(name):
    root = Path(__file__).resolve().parents[1] / "contracts"
    return json.loads((root / name).read_text(encoding="utf-8"))


def _actual_candidate_nodes(request):
    return {item.nodeid for item in request.session.items}


def _name_is_collected(name, nodeids):
    return any(node.split("::", 1)[-1] == name
               or node.split("::", 1)[-1].startswith(name + "[") for node in nodeids)


def test_fourteen_security_contracts_are_present_and_uniquely_named(request):
    document = _read("security_contracts_14.json")
    entries = document["contracts"]
    assert len(entries) == 14
    assert [entry["id"] for entry in entries] == [f"SEC-{i:02d}" for i in range(1, 15)]
    assert all(entry["requirement"].strip() for entry in entries)
    assert all(entry["status"] in {
        "partial_candidate", "native_required_env_blocked", "native_candidate_collected_not_run",
        "partial_candidate_threaded_synthetic", "partial_candidate_native_cleanup_not_run",
    } for entry in entries)
    assert document["formal_status"] == "PROPOSED_NOT_APPROVED"
    actual = _actual_candidate_nodes(request)
    manifest_path = os.environ.get("ZD_FO_COLLECTED_NODE_PATH", "")
    assert manifest_path, "runner must provide the exact collect-only node manifest"
    manifest = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
    assert set(manifest["nodeids"]) == actual
    assert len(manifest["nodeids"]) == len(actual)
    native_path = Path(__file__).resolve().parents[1] / "contracts" / "native_candidate_nodes.json"
    native_nodes = set(json.loads(native_path.read_text(encoding="utf-8"))["nodeids"])
    for entry in entries:
        for name in entry["portable_nodes"]:
            assert _name_is_collected(name, actual), f"{entry['id']} references missing portable node {name}"
        for name in entry["native_nodes"]:
            assert name in native_nodes, f"{entry['id']} references missing native node {name}"


def test_eleven_fault_boundaries_are_distinct_and_have_evidence_modes(request):
    document = _read("fault_recovery_11.json")
    entries = document["cases"]
    assert len(entries) == 11
    assert [entry["id"] for entry in entries] == [f"FR-{i:02d}" for i in range(1, 12)]
    assert len({entry["boundary"] for entry in entries}) == 11
    assert all(entry["injection"] and entry["required_observation"] and
               entry["evidence_kind"] and entry["candidate_status"] and
               entry["proposed_native_node_id"] for entry in entries)
    assert len({entry["proposed_native_node_id"] for entry in entries}) == 11
    assert "Real child process exits" in entries[0]["injection"]
    assert all(entry.get("evidence_mode") for entry in entries)
    assert entries[1]["evidence_mode"] == "NATIVE_PROCESS_CRASH_COLLECTED_NOT_RUN"
    assert document["no_automatic_retry_resume_rollback_or_cleanup"] is True
    actual = _actual_candidate_nodes(request)
    native_path = Path(__file__).resolve().parents[1] / "contracts" / "native_candidate_nodes.json"
    native_nodes = set(json.loads(native_path.read_text(encoding="utf-8"))["nodeids"])
    for entry in entries:
        for reference in entry["candidate_nodes"]:
            present = (_name_is_collected(reference, actual) if not reference.startswith("candidate/native_tests/")
                       else reference in native_nodes)
            assert present, f"{entry['id']} references missing candidate node {reference}"


def test_eight_recovery_observations_are_read_only_and_non_automatic(request):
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
    assert all(entry["candidate_node"] and entry["candidate_status"] for entry in entries)
    actual = _actual_candidate_nodes(request)
    native_path = Path(__file__).resolve().parents[1] / "contracts" / "native_candidate_nodes.json"
    native_nodes = set(json.loads(native_path.read_text(encoding="utf-8"))["nodeids"])
    for entry in entries:
        references = [value.strip() for value in entry["candidate_node"].split(";") if value.strip()]
        assert references, entry["id"]
        for reference in references:
            assert _name_is_collected(reference, actual), (entry["id"], reference)
        for reference in entry.get("native_candidate_nodes", []):
            assert reference in native_nodes, (entry["id"], reference)
    assert document["status"] == "PROPOSED_NOT_APPROVED"
