"""Run the exact FR-01 node through a stage-bound copy of the proposed guard."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import uuid

ROOT = Path(__file__).resolve().parents[2]
PRODUCT = Path(r"D:\codex\zhangdeng-final-batch05-layout-redesign-implement01")
PYTHON = Path(r"D:\codex\skill-core01-validation01-env01\venv\Scripts\python.exe")
NODE = "test_fr01_real_executor_claim_interrupted_before_commit"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git(repo: Path, *args: str) -> str:
    result = subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True,
                            text=True, encoding="utf-8", shell=False)
    return result.stdout.strip()


def ensure_plain_path(path: Path) -> None:
    current = path.absolute()
    chain = []
    while True:
        info = current.lstat()
        if current.is_symlink() or getattr(info, "st_file_attributes", 0) & 0x400:
            raise RuntimeError(f"reparse point in evidence path ancestry: {current}")
        chain.append(str(current))
        if current.parent == current:
            break
        current = current.parent


def main() -> dict[str, object]:
    if Path(sys.executable).resolve() != PYTHON.resolve():
        raise RuntimeError("FR-01 guarded staging run requires the pinned Python venv")
    expected_product = {
        "HEAD": "bd95b204bd07f3ff225e1f6ab881805b7fc9f3f8",
        "tree": "25fa3bf5b5d0da25950f49086d28e1ea5d0e76ea",
        "parent": "cc6a42ac2105b95cbec4724f590dc262d2968141",
        "app_tree": "eb2eeafba489b27647fdec42fa2ce5938899efdd",
    }
    product_identity = {
        "HEAD": git(PRODUCT, "rev-parse", "HEAD"),
        "tree": git(PRODUCT, "rev-parse", "HEAD^{tree}"),
        "parent": git(PRODUCT, "rev-parse", "HEAD^"),
        "app_tree": git(PRODUCT, "rev-parse", "HEAD:v2/app"),
    }
    if product_identity != expected_product or git(PRODUCT, "status", "--porcelain=v1"):
        raise RuntimeError(f"product identity/worktree changed: {product_identity}")

    candidate_test = ROOT / "candidate/tests/test_file_organization_process_recovery_candidate.py"
    committed_test = subprocess.run(
        ["git", "-C", str(ROOT), "show", "HEAD:candidate/tests/test_file_organization_process_recovery_candidate.py"],
        check=True, capture_output=True, shell=False,
    ).stdout
    if hashlib.sha256(committed_test).hexdigest() != sha(candidate_test):
        raise RuntimeError("FR-01 test file differs from the frozen candidate commit")

    collection = json.loads((ROOT / "candidate/contracts/formal_staging_collection.json").read_text(encoding="utf-8"))
    stage = Path(collection["stage_path"])
    plugin = stage / "v2/app/evidence/knowledge_core02_test_safety.py"
    proposal = ROOT / "candidate/proposals/knowledge_core02_test_safety_tg01_proposal.py"
    if not plugin.is_file() or plugin.is_symlink() or sha(plugin) != sha(proposal):
        raise RuntimeError("staged plugin is not an untouched copy of the generated proposal")
    original_plugin_hash = sha(plugin)
    plugin_text = plugin.read_text(encoding="utf-8")
    repo_anchor = "REPOSITORY_ROOT = Path(__file__).resolve().parents[3]"
    child_anchor = 'CHILD_ROOT = APP_ROOT / "evidence" / "knowledge_core02_children"'
    if plugin_text.count(repo_anchor) != 1 or plugin_text.count(child_anchor) != 1:
        raise RuntimeError("staged plugin path anchors are not unique")
    run_id = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()) + "-" + uuid.uuid4().hex[:8]
    # Keep the synthetic profile sidecar and its SQLite -wal/-shm siblings
    # below the legacy Windows path ceiling; the long-path first attempt is
    # preserved separately as a runner setup failure.
    evidence = Path(r"D:\codex\handoff\TG01-MICROFIX01") / run_id
    test_evidence = evidence / "test-evidence"
    test_evidence.mkdir(parents=True, exist_ok=False)
    ensure_plain_path(evidence)
    plugin_stage = evidence / "plugin-stage"
    plugin_stage.mkdir()
    plugin_text = plugin_text.replace(repo_anchor, f"REPOSITORY_ROOT = Path({str(PRODUCT)!r})", 1)
    plugin_text = plugin_text.replace(child_anchor, f"CHILD_ROOT = Path({str(ROOT / 'candidate' / 'helpers')!r})", 1)
    isolated_plugin = plugin_stage / "knowledge_core02_test_safety.py"
    isolated_plugin.write_text(plugin_text, encoding="utf-8", newline="\n")
    stage_binding_hash = sha(isolated_plugin)
    plugin_evidence = ROOT / "evidence" / "microfix01_guardedpopen_plugins" / run_id
    plugin_evidence.mkdir(parents=True, exist_ok=False)
    archived_plugin = plugin_evidence / "knowledge_core02_test_safety_stage_binding.py"
    archived_plugin.write_bytes(isolated_plugin.read_bytes())
    if sha(archived_plugin) != stage_binding_hash:
        raise RuntimeError("archived stage-bound plugin differs from the executed plugin")
    root = evidence / "synthetic-root"
    root.mkdir()
    marker = uuid.uuid4().hex
    (root / ".zd-tg01-owned").write_text(marker, encoding="ascii", newline="")

    env = os.environ.copy()
    env.update({
        "QT_QPA_PLATFORM": "offscreen",
        "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONUTF8": "1",
        "ZD_PRODUCT_REPO": str(PRODUCT),
        "ZD_FO_EVIDENCE_ROOT": str(evidence),
        "ZD_FO_TEST_ROOT": str(root),
        "ZD_FO_TEST_MARKER": marker,
        "ZD_TG01_HELPER_ROOT": str(ROOT / "candidate/helpers"),
        "PYTHONPATH": os.pathsep.join((
            str(PRODUCT / "v2/app"), str(plugin_stage), str(ROOT / "candidate"),
            str(ROOT / "candidate/support"),
        )),
    })
    env.pop("PYTEST_ADDOPTS", None)
    env.pop("PYTEST_PLUGINS", None)
    test_file = ROOT / "candidate/tests/test_file_organization_process_recovery_candidate.py"
    command = [str(PYTHON), "-m", "pytest", "-p", "no:cacheprovider",
               "-p", "knowledge_core02_test_safety", "--confcutdir", str(ROOT / "candidate/tests"),
               "--import-mode=importlib", "-q", f"{test_file}::{NODE}"]
    completed = subprocess.run(command, cwd=PRODUCT, env=env, shell=False,
                               capture_output=True, text=True, encoding="utf-8", errors="replace",
                               timeout=150)
    (evidence / "stdout.log").write_text(completed.stdout, encoding="utf-8")
    (evidence / "stderr.log").write_text(completed.stderr, encoding="utf-8")
    status = "PASS" if completed.returncode == 0 and "1 passed" in completed.stdout else "FAIL"
    payload = {
        "status": status,
        "test_node": f"candidate/tests/test_file_organization_process_recovery_candidate.py::{NODE}",
        "test_source_sha256": sha(test_file),
        "proposal_plugin_original_sha256": original_plugin_hash,
        "proposal_plugin_stage_binding_sha256": stage_binding_hash,
        "stage_binding_plugin_path": str(isolated_plugin),
        "stage_binding_plugin_evidence_copy": str(archived_plugin.relative_to(ROOT).as_posix()),
        "stage_binding_plugin_evidence_copy_sha256": sha(archived_plugin),
        "stage_only_bindings": {
            "REPOSITORY_ROOT": str(PRODUCT),
            "CHILD_ROOT": str(ROOT / "candidate/helpers"),
            "product_candidate_plugin_and_official_plugin_unchanged": True,
        },
        "product_identity": product_identity,
        "product_worktree_clean": True,
        "candidate_head": git(ROOT, "rev-parse", "HEAD"),
        "candidate_test_matches_HEAD": True,
        "candidate_worktree_had_authorized_microfix_changes": True,
        "actual_guarded_popen_path": True,
        "fr01_real_executor_claim_boundary_test": True,
        "subprocess_command": command,
        "subprocess_cwd": str(PRODUCT),
        "subprocess_shell": False,
        "pytest_exit_code": completed.returncode,
        "stdout": completed.stdout,
        "stderr": completed.stderr,
        "synthetic_root": str(root),
        "evidence_directory": str(evidence),
    }
    (evidence / "guardedpopen_fr01.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    if status != "PASS":
        raise RuntimeError(f"staged GuardedPopen FR-01 failed; evidence preserved at {evidence}")
    return payload


if __name__ == "__main__":
    print(json.dumps(main(), indent=2, ensure_ascii=False))
