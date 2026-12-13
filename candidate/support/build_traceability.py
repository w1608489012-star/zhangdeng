"""Build candidate-only coverage/proposal artifacts from actual collected nodes."""
from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PRODUCT = Path(r"D:\codex\zhangdeng-final-batch05-layout-redesign-implement01")
RUNS = ROOT / "evidence" / "runs"
NATIVE_MANIFEST = ROOT / "candidate" / "contracts" / "native_candidate_nodes.json"


def _sha(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def _json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _write_csv(path: Path, rows: list[dict[str, object]]) -> None:
    if not rows:
        raise RuntimeError(f"refusing to create empty traceability table: {path}")
    with path.open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def _latest_passing_run() -> tuple[dict[str, object], list[str]]:
    candidates = []
    for report_path in RUNS.glob("*/run.json"):
        report = _json(report_path)
        if report.get("status") == "PASS" and report.get("scorer_status") == "PASS":
            node_path = report_path.parent / "collected_nodes.txt"
            if node_path.is_file():
                candidates.append((float(report.get("finished_epoch", 0)), report, node_path))
    if not candidates:
        raise RuntimeError("no actual passing portable candidate run with collected node IDs")
    _, report, node_path = max(candidates, key=lambda row: row[0])
    nodes = node_path.read_text(encoding="utf-8").splitlines()
    if not nodes or len(nodes) != len(set(nodes)):
        raise RuntimeError("latest passing run has empty or duplicate node IDs")
    return report, nodes


def _write_contract_csv() -> None:
    contracts = _json(ROOT / "candidate" / "contracts" / "security_contracts_14.json")["contracts"]
    native_ids = set(_json(NATIVE_MANIFEST)["nodeids"])
    rows = []
    for contract in contracts:
        portable = contract["portable_nodes"]
        native = contract["native_nodes"]
        if not portable and not native:
            status = "GAP: no linked candidate node"
        elif native:
            status = "PORTABLE CANDIDATE; NATIVE NODES COLLECTED / NOT RUN"
            if any(node not in native_ids for node in native):
                status = "ERROR: native traceability reference is not collected"
        else:
            status = "PORTABLE CANDIDATE ONLY; no native operation evidence"
        rows.append({
            "contract_id": contract["id"], "requirement": contract["requirement"],
            "portable_candidate_nodes": "; ".join(portable) or "none",
            "native_candidate_nodes": "; ".join(native) or "none",
            "candidate_status": status,
            "formal_approved_node_count": 0,
            "evidence_limit": "Unapproved candidate. Native collection is not native execution; no formal release evidence.",
        })
    _write_csv(ROOT / "security_contract_coverage.csv", rows)


def _write_fault_csv() -> None:
    cases = _json(ROOT / "candidate" / "contracts" / "fault_recovery_11.json")["cases"]
    rows = []
    for case in cases:
        rows.append({
            "fault_id": case["id"], "boundary": case["boundary"],
            "injection": case["injection"], "required_observation": case["required_observation"],
            "actual_candidate_nodes": "; ".join(case["candidate_nodes"]) or "none",
            "proposed_unbuilt_node": case.get("proposed_native_node_id", "none"),
            "evidence_kind": case["evidence_kind"],
            "actual_status": case["candidate_status"],
            "safety_rule": "No automatic retry, resume, rollback, or cleanup; retain UNKNOWN when unresolved.",
        })
    _write_csv(ROOT / "fault_recovery_coverage.csv", rows)


def _write_recovery_csv() -> None:
    observations = _json(ROOT / "candidate" / "contracts" / "recovery_observations_8.json")["observations"]
    rows = []
    for observation in observations:
        rows.append({
            "observation_id": observation["id"], "outcome": observation["outcome"],
            "must_prove": observation["must_prove"],
            "candidate_node": observation.get("candidate_node", "none"),
            "native_candidate_nodes": "; ".join(observation.get("native_candidate_nodes", [])) or "none",
            "writes_allowed": observation["writes_allowed"],
            "automatic_action": observation["automatic_action"],
            "actual_status": observation["candidate_status"],
            "release_status": "NOT CLOSED; manual review only; no automatic action",
        })
    _write_csv(ROOT / "recovery_observations_coverage.csv", rows)


def main() -> dict[str, object]:
    report, nodes = _latest_passing_run()
    harness_files = {"test_candidate_scorer_guard.py", "test_candidate_traceability_matrices.py"}
    harness = [node for node in nodes if Path(node.split("::", 1)[0]).name in harness_files]
    functional = [node for node in nodes if node not in harness]
    if len(functional) + len(harness) != len(nodes):
        raise RuntimeError("candidate node partition does not reconcile")
    native_nodes = _json(NATIVE_MANIFEST)["nodeids"]
    native_test_file = ROOT / "candidate" / "native_tests" / "test_file_organization_native_windows_candidate.py"
    if not native_nodes or len(native_nodes) != len(set(native_nodes)):
        raise RuntimeError("native candidate node manifest missing/duplicate")

    modules = [
        ("v2/app/domain/file_organization_bridge.py", "默认关闭、隔离前置、取消/恢复入口",
         "SEC-10,SEC-12,SEC-14", "test_executor_and_bridge_remain_closed_by_default;test_execution_enablement_requires_isolation_before_native_calls;test_request_cancel_requires_confirmation_and_signals_active_worker",
         "No approved scope explicitly references this module", "Candidate service contracts; no FilesPage/main.py integration", "contract01; native GUI stays separate", "Synthetic profile/SQLite only", "Python 3.12.4; formal GUI tests not authorized"),
        ("v2/app/domain/file_organization_executor.py", "执行状态、逐项副作用、未知结果、进程锁存与取消",
         "SEC-05,SEC-06,SEC-07,SEC-08,SEC-10,SEC-11,SEC-12,SEC-14", "test_unknown_operation_result_is_not_downgraded_to_no_effect;test_process_subprocess_latch_survives_executor_reconstruction;test_profile_recovery_gate_blocks_every_unresolved_state;test_authorization_change_broadcasts_and_blocks_later_steps_in_two_executors",
         "No approved scope explicitly references this module", "Synthetic SQLite and latch subprocess evidence; not file execution", "contract01; missing native FR crash hooks remain open", "Synthetic DB; no real user files", "Native standard Windows for execution boundaries"),
        ("v2/app/domain/file_organization_permissions.py", "独立授权、递归范围版本及撤权通知",
         "SEC-01,SEC-02,SEC-09,SEC-14", "test_source_and_destination_grants_are_independent;test_search_authority_does_not_create_organize_grant;test_permission_changes_require_confirmation_and_valid_proof;test_recursive_scope_is_grant_scoped_and_revisioned;test_revoke_commits_invalidation_before_listener;test_revoke_of_running_plan_requests_cancel_and_notifies;test_authorization_change_broadcasts_and_blocks_later_steps_in_two_executors",
         "No approved scope explicitly references this module", "Real product permission methods; multi-thread synthetic SQLite barrier, not multi-process linearization", "contract01; native process-specific coverage pending", "Synthetic VerifiedDirectory tokens never reach file APIs", "Two independent native processes for remaining linearization gates"),
        ("v2/app/domain/file_organization_plan.py", "计划预检、路径组件、容量、身份摘要、授权快照与TTL",
         "SEC-03,SEC-09,SEC-10", "test_identity_mapping_preserves_full_128_bit_file_id;test_relative_components_reject_traversal_and_separators;test_persisted_time_requires_explicit_timezone;test_plan_digest_binds_grant_identity_revision_scope_and_ttl;test_recovery_gate_prevents_ticket_preparation",
         "No approved scope explicitly references this module", "Portable identities and synthetic plan facts; no NTFS identity proof", "contract01; native identity cases pending", "Synthetic IDs and SQLite", "Standard Windows NTFS"),
        ("v2/app/domain/file_organization_store.py", "隔离sidecar、WAL/FULL、约束、事务及profile未决计划门",
         "SEC-11,SEC-13,SEC-14", "test_store_enforces_wal_full_sync_and_foreign_keys;test_schema_rejects_invalid_state_phase_and_side_effect;test_transaction_exception_rolls_back_database_facts;test_fr01_real_executor_claim_interrupted_before_commit;test_fr08_child_exit_preserves_unknown_in_synthetic_sqlite_only;test_negative_wal_checkpoint_frames_latch_unknown_store;test_corrupted_sidecar_is_rejected_at_startup_integrity_check",
         "No approved scope explicitly references this module", "Isolated synthetic SQLite and real child exit; no product side effects", "contract01; native profile restart acceptance pending", "Unique candidate-owned synthetic profile per test", "Python 3.12.4; profile-level Windows restart remains pending"),
        ("v2/app/domain/file_organization_windows.py", "可信目录句柄、稳定身份、路径组件、重解析拒绝和文件原语",
         "SEC-03,SEC-04,SEC-05,SEC-06,SEC-07,SEC-08,SEC-12", "test_identity_mapping_preserves_full_128_bit_file_id;test_relative_components_reject_traversal_and_separators;test_safety_latch_is_monotonic_without_reset_api;test_native_same_volume_move_identity_hash_and_no_overwrite;test_native_same_parent_move_is_rejected_without_side_effect;test_native_temp_cleanup_is_identity_bound_and_confirmed;test_native_junction_is_rejected_at_each_directory_boundary;test_native_cross_volume_copy_2800000_bytes_retains_source;test_native_cross_volume_cancel_after_first_chunk_cleans_only_owned_temp;test_native_injected_write_failure_cleans_only_unpublished_temp;test_native_real_process_crash_boundary_is_observed_without_recovery",
         "No approved scope explicitly references this module", "Portable checks passed; exact native IDs collected only, native bodies not run", "contract01 plus separate native_windows01 proposal", "Native candidate requires fresh marked synthetic NTFS roots; cross-volume and reparse operations are separately gated", "Standard non-elevated non-AppContainer Windows; local NTFS; second NTFS volume for cross-volume cases"),
    ]
    module_rows = []
    node_set = set(nodes)
    native_set = set(native_nodes)
    for module, responsibility, contracts, refs, approved, evidence, scope, boundary, environment in modules:
        references = refs.split(";")
        found = []
        missing = []
        for reference in references:
            matches = [node for node in node_set if node.split("::", 1)[-1] == reference
                       or node.split("::", 1)[-1].startswith(reference + "[")]
            matches += [node for node in native_set if node.split("::", 1)[-1] == reference
                        or node.split("::", 1)[-1].startswith(reference + "[")]
            (found if matches else missing).append(reference)
        module_rows.append({
            "product_module": module, "responsibility": responsibility, "v2_1_contracts": contracts,
            "candidate_nodes": "; ".join(found), "missing_trace_references": "; ".join(missing) or "none",
            "formal_approved_coverage": approved, "candidate_evidence_and_gap": evidence,
            "proposed_scope": scope, "safety_boundary": boundary, "required_environment": environment,
        })
    if any(row["missing_trace_references"] != "none" for row in module_rows):
        raise RuntimeError("module-to-node traceability has unresolved node references")
    _write_csv(ROOT / "module_coverage_matrix.csv", module_rows)
    _write_contract_csv()
    _write_fault_csv()
    _write_recovery_csv()

    source_paths = [row[0] for row in modules]
    product_hashes = {path: _sha(PRODUCT.joinpath(*path.split("/"))) for path in source_paths}
    candidate_hashes = {
        path.relative_to(ROOT).as_posix(): _sha(path)
        for path in sorted((ROOT / "candidate").rglob("*"))
        if path.is_file() and not path.is_symlink() and path.suffix in {".py", ".json"}
        and "__pycache__" not in path.parts
        and path.name != "proposed_formal_scopes.json"
    }
    proposal = {
        "proposal_only": True, "formal_approval_status": "NOT_APPROVED",
        "product_identity": report["product_identity"],
        "portable_candidate_node_count": len(nodes),
        "functional_contract_recovery_node_count": len(functional),
        "test_harness_self_test_node_count": len(harness),
        "native_candidate_node_count": len(native_nodes),
        "native_candidate_status": "COLLECTED_NOT_RUN",
        "proposed_scopes": [
            {"name": "file_organization_contract01", "purpose": "Portable product-contract and synthetic sidecar recovery candidate",
             "candidate_node_count": len(functional), "candidate_node_ids": functional,
             "candidate_file_paths": ["candidate/tests/test_file_organization_contracts_candidate.py",
                                      "candidate/tests/test_file_organization_process_recovery_candidate.py",
                                      "candidate/tests/test_file_organization_central_fix01_candidate.py"],
             "product_source_dependencies_sha256": product_hashes,
             "promotion_note": "Unapproved package-local IDs; review and freeze IDs after any approved in-product move."},
            {"name": "file_organization_test_harness01", "purpose": "Scorer and traceability integrity self-tests; not product behavior",
             "candidate_node_count": len(harness), "candidate_node_ids": harness,
             "candidate_file_paths": ["candidate/tests/test_candidate_scorer_guard.py",
                                      "candidate/tests/test_candidate_traceability_matrices.py"],
             "product_source_dependencies_sha256": {},
             "promotion_note": "May remain outside EE01 as candidate-package self-test."},
            {"name": "file_organization_native_windows01", "purpose": "Handle-relative NTFS operation candidates",
             "candidate_node_count": len(native_nodes), "candidate_node_ids": native_nodes,
             "candidate_file_paths": ["candidate/native_tests/test_file_organization_native_windows_candidate.py"],
             "product_source_dependencies_sha256": product_hashes,
             "status": "COLLECTED_NOT_RUN; native environment preflight required",
             "promotion_note": "Requires separate scope approval, exact candidate pins and standard non-elevated non-AppContainer Windows; cross-volume node also requires second local NTFS volume."},
        ],
        "candidate_source_hashes_sha256": candidate_hashes,
        "approved_catalog_changed": False, "approved_nodes_changed": False,
        "runner_changed": False, "official_pins_changed": False,
    }
    output = ROOT / "candidate" / "contracts" / "proposed_formal_scopes.json"
    output.write_text(json.dumps(proposal, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return {"portable_nodes": len(nodes), "functional_nodes": len(functional), "harness_nodes": len(harness),
            "native_collected_nodes": len(native_nodes), "latest_run": report["run_id"],
            "product_source_hashes": product_hashes, "candidate_hashes": candidate_hashes}


if __name__ == "__main__":
    print(json.dumps(main(), ensure_ascii=False, indent=2))
