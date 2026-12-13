"""No-subprocess positive/negative exercise of the staged plugin proposal."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sys
import time
import uuid
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
PYTHON = Path(r"D:\codex\skill-core01-validation01-env01\venv\Scripts\python.exe")


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> dict[str, object]:
    if Path(sys.executable).resolve() != PYTHON.resolve():
        raise RuntimeError("plugin proposal self-test requires the approved Python venv")
    collection = json.loads((ROOT / "candidate/contracts/formal_staging_collection.json").read_text(encoding="utf-8"))
    stage = Path(collection["stage_path"])
    plugin_path = stage / "v2/app/evidence/knowledge_core02_test_safety.py"
    spec = importlib.util.spec_from_file_location("tg01_proposed_safety", plugin_path)
    if spec is None or spec.loader is None:
        raise RuntimeError("staged plugin proposal cannot be imported")
    plugin = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(plugin)

    run_id = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()) + "-" + uuid.uuid4().hex[:8]
    evidence = ROOT / "evidence" / "plugin_policy_selftests" / run_id
    evidence.mkdir(parents=True, exist_ok=False)
    test_root = evidence / "synthetic-root"
    test_root.mkdir()
    run_marker = uuid.uuid4().hex
    (test_root / ".zd-tg01-owned").write_text(run_marker, encoding="ascii")
    native_marker = uuid.uuid4().hex
    (test_root / ".zd-tg01-native-owned").write_text(native_marker, encoding="ascii")
    case = test_root / ("case-" + uuid.uuid4().hex)
    case.mkdir()
    profile_id = "tg01-" + uuid.uuid4().hex
    plan_id = "tg01-" + uuid.uuid4().hex
    ticket_hash = "a" * 64

    env_snapshot = dict(os.environ)
    os.environ.update({
        "QT_QPA_PLATFORM": "offscreen",
        "ZD_PRODUCT_REPO": r"D:\codex\zhangdeng-final-batch05-layout-redesign-implement01",
        "ZD_FO_EVIDENCE_ROOT": str(evidence),
        "ZD_FO_TEST_ROOT": str(test_root),
        "ZD_FO_TEST_MARKER": run_marker,
        "ZD_TG01_NATIVE_SOURCE_ROOT": str(stage),
        "ZD_TG01_NATIVE_SOURCE_SHA256_JSON": json.dumps(
            collection["formal_target_sha256_subset"], sort_keys=True, separators=(",", ":")
        ),
        "ZD_TG01_PRODUCT_IDENTITY_JSON": json.dumps({
            "HEAD": "bd95b204bd07f3ff225e1f6ab881805b7fc9f3f8",
            "tree": "25fa3bf5b5d0da25950f49086d28e1ea5d0e76ea",
            "parent": "cc6a42ac2105b95cbec4724f590dc262d2968141",
            "app_tree": "eb2eeafba489b27647fdec42fa2ce5938899efdd",
        }, sort_keys=True, separators=(",", ":")),
        "ZD_FO_NATIVE_ROOT": str(test_root),
        "ZD_FO_NATIVE_MARKER": native_marker,
        "ZD_FO_NATIVE_CROSS_ROOT": str(test_root / "same-volume-cross-root"),
        "ZD_FO_NATIVE_CROSS_MARKER": uuid.uuid4().hex,
        "ZD_FO_NATIVE_CROSS_ROOT_PARENT": str(test_root),
    })
    cross_root = Path(os.environ["ZD_FO_NATIVE_CROSS_ROOT"])
    cross_root.mkdir()
    (cross_root / ".zd-tg01-native-owned").write_text(os.environ["ZD_FO_NATIVE_CROSS_MARKER"], encoding="ascii")

    def kwargs(timeout: int, *, shell: bool = False, cwd: Path | None = None):
        return {"cwd": str(cwd or stage), "shell": shell, "capture_output": True,
                "text": True, "encoding": "utf-8", "timeout": timeout}

    latch = stage / "v2/app/evidence/knowledge_core02_children/file_org_latch_child.py"
    sidecar = stage / "v2/app/evidence/knowledge_core02_children/file_org_sidecar_crash_child.py"
    native = stage / "v2/app/evidence/knowledge_core02_children/file_org_native_crash_child.py"
    junction = stage / "v2/app/evidence/knowledge_core02_children/file_org_junction_child.py"
    valid_latch = [str(PYTHON), str(latch), "--root", str(case), "--marker", run_marker,
                   "--profile-id", profile_id]
    valid_sidecar = [str(PYTHON), str(sidecar), "--root", str(case), "--marker", run_marker,
                     "--profile-id", profile_id, "--plan-id", plan_id,
                     "--scenario", "claim_precommit", "--ticket-hash", ticket_hash]
    valid_uuid_sidecar = valid_sidecar.copy()
    valid_uuid_sidecar[valid_uuid_sidecar.index("--plan-id") + 1] = str(uuid.uuid4())
    valid_crash = [str(PYTHON), str(native), "--scenario", "before_same_volume_move",
                   "--root", str(test_root), "--marker", native_marker,
                   "--case-name", "crash-" + uuid.uuid4().hex]
    valid_import_smoke = [str(PYTHON), str(native), "--import-smoke"]
    valid_junction = [str(PYTHON), str(junction), "--root", str(test_root),
                      "--marker", native_marker, "--case-name", "junction-root-" + uuid.uuid4().hex,
                      "--placement", "root"]

    observations: list[dict[str, object]] = []

    def check(name: str, command, options, expected: bool, *, evidence_kind: str = "actual filesystem state"):
        observed = bool(plugin._safe_child(command, options))
        observations.append({"case": name, "expected_allow": expected, "observed_allow": observed,
                             "status": "PASS" if observed is expected else "FAIL",
                             "evidence_kind": evidence_kind})

    try:
        check("valid fixed latch helper", valid_latch, kwargs(15), True)
        check("valid sidecar claim boundary", valid_sidecar, kwargs(20), True)
        check("valid product UUID plan id", valid_uuid_sidecar, kwargs(20), True)
        check("valid native crash fixed scenario", valid_crash, kwargs(40), True)
        check("valid native helper import-only smoke", valid_import_smoke, kwargs(40), True)
        check("valid fixed Junction placement", valid_junction, kwargs(15), True)
        check("reject shell invocation", valid_latch, kwargs(15, shell=True), False)
        check("reject unexpected environment override", valid_latch,
              {**kwargs(15), "env": {"QT_QPA_PLATFORM": "offscreen", "PATH": "unreviewed"}}, False)
        check("reject non-pinned interpreter", [str(stage / "python.exe"), *valid_latch[1:]], kwargs(15), False)
        check("reject wrong cwd", valid_latch, kwargs(15, cwd=evidence), False)
        check("reject helper path alias", [str(PYTHON), str(case / latch.name), *valid_latch[2:]], kwargs(15), False)
        check("reject extra helper flag", valid_latch + ["--extra"], kwargs(15), False)
        check("reject malformed profile id", valid_latch[:-1] + ["tg01-NOT-LOWERCASE"], kwargs(15), False)
        check("reject UUID used as profile id",
              valid_latch[:-1] + [str(uuid.uuid4())], kwargs(15), False)
        invalid_uuid_sidecar = valid_uuid_sidecar.copy()
        invalid_uuid_sidecar[invalid_uuid_sidecar.index("--plan-id") + 1] = "not-a-uuid"
        check("reject invalid UUID plan id", invalid_uuid_sidecar, kwargs(20), False)
        wrong_position_sidecar = valid_uuid_sidecar.copy()
        plan_flag = wrong_position_sidecar.index("--plan-id")
        profile_flag = wrong_position_sidecar.index("--profile-id")
        wrong_position_sidecar[profile_flag:profile_flag + 2], wrong_position_sidecar[plan_flag:plan_flag + 2] = (
            wrong_position_sidecar[plan_flag:plan_flag + 2],
            wrong_position_sidecar[profile_flag:profile_flag + 2],
        )
        check("reject swapped profile and plan argument positions", wrong_position_sidecar, kwargs(20), False)
        check("reject sidecar path outside owned synthetic root",
              valid_uuid_sidecar[:3] + [str(Path.home() / ("case-" + uuid.uuid4().hex))]
              + valid_uuid_sidecar[4:], kwargs(20), False)
        check("reject user-profile path escape", [str(PYTHON), str(latch), "--root",
              str(Path.home() / ("case-" + uuid.uuid4().hex)), "--marker", run_marker,
              "--profile-id", profile_id], kwargs(15), False)
        os.environ["ZD_FO_TEST_MARKER"] = "f" * 32
        check("reject marker mismatch", valid_latch, kwargs(15), False)
        # Restore the valid marker environment after the negative case.
        os.environ["ZD_FO_TEST_MARKER"] = run_marker
        os.environ["ZD_TG01_NATIVE_SOURCE_SHA256_JSON"] = json.dumps(
            collection["formal_target_sha256_subset"], sort_keys=True, separators=(",", ":")
        )
        check("reject unlisted crash scenario", valid_crash[:3] + ["unknown"] + valid_crash[4:], kwargs(40), False)
        check("reject same-volume cross-volume pair", [str(PYTHON), str(native), "--scenario",
              "during_cross_volume_chunk", "--root", str(test_root), "--marker", native_marker,
              "--case-name", "crash-" + uuid.uuid4().hex, "--cross-root", str(cross_root),
              "--cross-marker", os.environ["ZD_FO_NATIVE_CROSS_MARKER"]], kwargs(40), False)
        original_no_reparse = plugin._tg01_no_reparse
        with patch.object(plugin, "_tg01_no_reparse", return_value=False):
            check("reject reparse ancestry", valid_latch, kwargs(15), False,
                  evidence_kind="simulated fail-closed branch; no Junction creation")
        # Verify helper-hash mismatch fails closed without touching the helper file.
        with patch.object(plugin, "_sha256", return_value="0" * 64):
            check("reject helper hash mismatch", valid_latch, kwargs(15), False,
                  evidence_kind="simulated hash mismatch; helper file unchanged")
    finally:
        os.environ.clear()
        os.environ.update(env_snapshot)

    status = "PASS" if all(row["status"] == "PASS" for row in observations) else "FAIL"
    payload = {
        "status": status,
        "proposal_only": True,
        "subprocesses_created": False,
        "file_operation_helpers_executed": False,
        "product_repo_or_official_plugin_modified": False,
        "stage_path": str(stage),
        "proposal_plugin_sha256": _sha(plugin_path),
        "positive_cases": sum(bool(row["expected_allow"]) for row in observations),
        "negative_cases": sum(not bool(row["expected_allow"]) for row in observations),
        "observations": observations,
        "evidence_directory": str(evidence),
    }
    result_path = evidence / "plugin_policy_selftest.json"
    result_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (ROOT / "candidate/contracts/plugin_policy_selftest.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    if status != "PASS":
        raise RuntimeError(f"plugin policy self-test failed; evidence: {result_path}")
    return payload


if __name__ == "__main__":
    print(json.dumps(main(), ensure_ascii=False, indent=2))
