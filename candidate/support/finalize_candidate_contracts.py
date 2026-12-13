"""Refresh candidate-only whitelist and formal-path proposal metadata."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PRODUCT = Path(r"D:\codex\zhangdeng-final-batch05-layout-redesign-implement01")
CONTRACTS = ROOT / "candidate/contracts"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path: Path, payload: object) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def main() -> dict[str, object]:
    formal = load(CONTRACTS / "formal_staging_collection.json")
    plugin_selftest = load(CONTRACTS / "plugin_policy_selftest.json")
    old = load(CONTRACTS / "security_plugin_helper_whitelist_proposal.json")
    proposal_plugin = ROOT / "candidate/proposals/knowledge_core02_test_safety_tg01_proposal.py"
    proposal_diff = ROOT / "candidate/proposals/knowledge_core02_test_safety_tg01.patch"
    official = PRODUCT / "v2/app/evidence/knowledge_core02_test_safety.py"
    native_manifest = load(CONTRACTS / "native_candidate_nodes.json")

    if formal.get("status") != "ISOLATED_FORMAL_PATH_ADAPTATION_COLLECTED_NOT_RUN":
        raise RuntimeError("formal staging has no current successful collection record")
    if plugin_selftest.get("status") != "PASS" or plugin_selftest.get("subprocesses_created") is not False:
        raise RuntimeError("plugin whitelist negative/positive self-test is not a valid PASS")
    if native_manifest.get("count") != 16 or native_manifest.get("status") != "COLLECTED_NOT_RUN":
        raise RuntimeError("native node identity is not the exact unrun 16-node candidate")

    helper_specs = [
        {
            "candidate_source": f"candidate/helpers/{name}",
            "candidate_source_sha256": sha(ROOT / "candidate/helpers" / name),
            "proposed_trusted_target": f"v2/app/evidence/knowledge_core02_children/{name}",
            "timeout_seconds": timeout,
            "argv_contract": argv,
            "cwd": "exact product repository root",
            "shell": False,
            "kwargs": ["capture_output=True", "text=True", "encoding='utf-8'"],
            "environment": "inherit exact reviewed test environment; QT_QPA_PLATFORM=offscreen; no per-child override",
            "approval": approval,
        }
        for name, timeout, argv, approval in (
            ("file_org_latch_child.py", 15,
             "--root case-<32hex> --marker <run marker> --profile-id tg01-<32lowerhex>",
             "CONDITIONAL_APPROVAL: exact hash/path/profile/root checks; portable 55/55 candidate pass"),
            ("file_org_sidecar_crash_child.py", 20,
             "--profile-id tg01-<32 lowercase hex>; --plan-id tg01-<32 lowercase hex> OR canonical lowercase UUID; claim_precommit requires a 64-lowercase-hex ticket hash; preserve_unknown forbids the ticket hash",
             "CONDITIONAL_APPROVAL: exact hash/path/argv and marker-bound isolated sidecar"),
            ("file_org_native_crash_child.py", 40,
             "--import-smoke as the sole argument OR one of six fixed crash scenarios; cross root only on three cross-volume scenarios",
             "CONDITIONAL_APPROVAL: source identity bound; native 16 nodes remain HELD until standard Windows 16/16"),
            ("file_org_junction_child.py", 15,
             "--root <marked native root> --marker <native marker> --case-name junction-<placement>-<32hex> --placement <fixed enum>",
             "CONDITIONAL_APPROVAL: fixed Win32 helper replaces cmd.exe; native behavior remains HELD"),
        )
    ]
    helper_hashes = {Path(spec["candidate_source"]).name: spec["candidate_source_sha256"] for spec in helper_specs}
    old["approval_status"] = "PROPOSAL_ONLY_NOT_APPROVED"
    old["purpose"] = "Exact, review-only subprocess allowlist proposal for TG01 FIX02/MICROFIX01; no official plugin or product repo file was changed."
    old["existing_trusted_plugin"]["sha256"] = sha(official)
    old["existing_trusted_plugin"]["status"] = "unchanged; FIX02 bytes exist only in isolated candidate copy and require separate approval"
    old["python_helpers"] = helper_specs
    old["junction_creation_process"] = {
        "candidate_location": "candidate/native_tests/test_file_organization_native_windows_candidate.py::_create_fixed_junction",
        "implementation": "fixed Python helper using Win32 DeviceIoControl(FSCTL_SET_REPARSE_POINT), no cmd.exe or shell",
        "helper_sha256": helper_hashes["file_org_junction_child.py"],
        "argv_contract": "exact fixed option sequence; only four enum placements; fresh marker-bound root; target remains within case root",
        "result_check": "exit 0 plus actual reparse attribute and IO_REPARSE_TAG_MOUNT_POINT; exit 20 only for explicit unsupported prerequisite; helper/program errors FAIL",
        "native_status": "COLLECTED_NOT_RUN; AppContainer preflight is ENV-BLOCKED; 4 Junction nodes remain unexecuted until a legal standard Windows run",
    }
    old["test_candidate_proposal"] = {
        "candidate_copy": "candidate/proposals/knowledge_core02_test_safety_tg01_proposal.py",
        "minimal_diff": "candidate/proposals/knowledge_core02_test_safety_tg01.patch",
        "proposal_sha256": sha(proposal_plugin),
        "diff_sha256": sha(proposal_diff),
        "positive_negative_selftest": {
            "result": plugin_selftest["status"],
            "positive_cases": plugin_selftest["positive_cases"],
            "negative_cases": plugin_selftest["negative_cases"],
            "subprocesses_created": False,
            "evidence": plugin_selftest["evidence_directory"],
        },
        "official_plugin_changed": False,
        "approval": "NOT_REQUESTED_NOT_APPROVED",
    }
    write(CONTRACTS / "security_plugin_helper_whitelist_proposal.json", old)

    target_mapping = {
        "candidate/tests/conftest.py": "v2/app/tests/file_organization/conftest.py",
        "candidate/_synthetic_plan.py": "v2/app/tests/file_organization/_synthetic_plan.py",
        "candidate/tests/test_file_organization_contracts_candidate.py": "v2/app/tests/file_organization/test_file_organization_contracts.py",
        "candidate/tests/test_file_organization_central_fix01_candidate.py": "v2/app/tests/file_organization/test_file_organization_central_fix01.py",
        "candidate/tests/test_file_organization_process_recovery_candidate.py": "v2/app/tests/file_organization/test_file_organization_process_recovery.py",
        "candidate/native_tests/native_support.py": "v2/app/tests/file_organization_native/native_support.py",
        "candidate/native_tests/test_file_organization_native_windows_candidate.py": "v2/app/tests/file_organization_native/test_file_organization_native_windows_candidate.py",
        "candidate/helpers/file_org_latch_child.py": "v2/app/evidence/knowledge_core02_children/file_org_latch_child.py",
        "candidate/helpers/file_org_sidecar_crash_child.py": "v2/app/evidence/knowledge_core02_children/file_org_sidecar_crash_child.py",
        "candidate/helpers/file_org_native_crash_child.py": "v2/app/evidence/knowledge_core02_children/file_org_native_crash_child.py",
        "candidate/helpers/file_org_junction_child.py": "v2/app/evidence/knowledge_core02_children/file_org_junction_child.py",
        "candidate/contracts/product_source_pins.json": "v2/app/evidence/knowledge_core02_children/product_source_pins.json",
    }
    source_target_rows = []
    for source, target in target_mapping.items():
        actual = formal["formal_target_sha256"].get(target)
        source_path = ROOT.joinpath(*source.split("/"))
        source_hash = sha(source_path)
        if source in {"candidate/native_tests/native_support.py",
                      "candidate/native_tests/test_file_organization_native_windows_candidate.py",
                      "candidate/helpers/file_org_native_crash_child.py",
                      "candidate/helpers/file_org_junction_child.py",
                      "candidate/contracts/product_source_pins.json"}:
            if actual != source_hash:
                raise RuntimeError(f"native staged target hash is not byte-identical: {source} -> {target}")
        elif source.startswith("candidate/helpers/"):
            if actual != source_hash:
                raise RuntimeError(f"helper staged target hash is not byte-identical: {source} -> {target}")
        source_target_rows.append({"candidate_source": source, "proposed_target": target,
                                   "candidate_sha256": source_hash, "isolated_stage_sha256": actual,
                                   "byte_identical_in_stage": actual == source_hash})

    dependencies = {
        "status": "PROPOSAL_ONLY_NOT_APPROVED",
        "product_identity": formal["product_identity"],
        "official_target_paths": target_mapping,
        "isolated_stage_sha256": {target: formal["formal_target_sha256"].get(target)
                                   for target in target_mapping.values()},
        "source_target_identity": source_target_rows,
        "scope_node_ids": formal["formal_scope_proposal"],
        "functional_nodes": 55,
        "native_nodes": 16,
        "harness_nodes": 21,
        "harness_scope": "candidate-only, outside product EE01; no formal product target proposed",
        "test_bodies_run": False,
        "approved_catalog_modified": False,
        "approved_nodes_modified": False,
        "pins_synchronized": False,
        "official_plugin_modified": False,
    }
    write(CONTRACTS / "formal_path_dependencies.json", dependencies)
    return {
        "whitelist_status": old["approval_status"],
        "helper_count": len(helper_specs),
        "formal_target_count": len(target_mapping),
        "native_source_byte_identity_count": sum(bool(row["byte_identical_in_stage"]) for row in source_target_rows),
        "formal_contract_nodes": dependencies["functional_nodes"],
        "native_nodes": dependencies["native_nodes"],
        "harness_nodes": dependencies["harness_nodes"],
    }


if __name__ == "__main__":
    print(json.dumps(main(), ensure_ascii=False, indent=2))
