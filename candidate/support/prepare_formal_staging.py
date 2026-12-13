"""Build a disposable staged product copy and recollect proposed formal IDs."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import sys
import tarfile
import time
import uuid

ROOT = Path(__file__).resolve().parents[2]
PRODUCT = Path(r"D:\codex\zhangdeng-final-batch05-layout-redesign-implement01")
PYTHON = Path(r"D:\codex\skill-core01-validation01-env01\venv\Scripts\python.exe")
IDENTITY = {
    "HEAD": "bd95b204bd07f3ff225e1f6ab881805b7fc9f3f8",
    "tree": "25fa3bf5b5d0da25950f49086d28e1ea5d0e76ea",
    "parent": "cc6a42ac2105b95cbec4724f590dc262d2968141",
    "app_tree": "eb2eeafba489b27647fdec42fa2ce5938899efdd",
}
PORTABLE_NAMES = (
    "test_file_organization_contracts_candidate.py",
    "test_file_organization_central_fix01_candidate.py",
    "test_file_organization_process_recovery_candidate.py",
)
NATIVE_NAMES = ("native_support.py", "test_file_organization_native_windows_candidate.py")


def sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def git(*args: str) -> str:
    return subprocess.run(["git", "-C", str(PRODUCT), *args], check=True,
                          capture_output=True, text=True, encoding="utf-8",
                          shell=False).stdout.strip()


def _copy_file(source: Path, target: Path) -> None:
    if not source.is_file() or source.is_symlink():
        raise RuntimeError(f"refusing missing/redirected source: {source}")
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)
    if sha(source) != sha(target):
        raise RuntimeError(f"staging copy hash mismatch: {source}")


def _extract_tracked_app(stage: Path) -> Path:
    archive_path = stage.parent / "product-app.git-archive.tar"
    app_target = stage / "v2" / "app"
    if archive_path.exists() or app_target.exists():
        raise RuntimeError("refusing to reuse an existing staged archive or product tree")
    with archive_path.open("xb") as archive_stream:
        subprocess.run(["git", "-C", str(PRODUCT), "archive", "--format=tar", "HEAD", "v2/app"],
                       check=True, stdout=archive_stream, stderr=subprocess.PIPE, shell=False)
    app_target.mkdir(parents=True)
    with tarfile.open(archive_path, "r:") as archive:
        for member in archive:
            name = PurePosixPath(member.name)
            if name.is_absolute() or ".." in name.parts or not name.parts or name.parts[0] != "v2":
                raise RuntimeError(f"unsafe git archive member: {member.name}")
            if member.issym() or member.islnk() or not (member.isfile() or member.isdir()):
                raise RuntimeError(f"unsupported git archive member type: {member.name}")
            target = stage.joinpath(*name.parts)
            if member.isdir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            if name.parts[:2] != ("v2", "app"):
                raise RuntimeError(f"archive included an out-of-scope path: {member.name}")
            target.parent.mkdir(parents=True, exist_ok=True)
            source = archive.extractfile(member)
            if source is None:
                raise RuntimeError(f"archive file cannot be read: {member.name}")
            with source, target.open("xb") as output:
                shutil.copyfileobj(source, output)
    archive_path.unlink()
    return app_target


def main() -> dict[str, object]:
    if Path(sys.executable).resolve() != PYTHON.resolve():
        raise RuntimeError(f"wrong interpreter: {sys.executable}")
    expected = {
        "HEAD": git("rev-parse", "HEAD"), "tree": git("rev-parse", "HEAD^{tree}"),
        "parent": git("rev-parse", "HEAD^"), "app_tree": git("rev-parse", "HEAD:v2/app"),
    }
    if expected != IDENTITY or git("status", "--porcelain=v1"):
        raise RuntimeError(f"product identity/worktree changed: {expected}")
    run_id = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()) + "-" + uuid.uuid4().hex[:8]
    evidence = ROOT / "evidence" / "formal_admission" / run_id
    stage = evidence / "stage"
    evidence.mkdir(parents=True, exist_ok=False)
    app = _extract_tracked_app(stage)

    portable = stage / "v2/app/tests/file_organization"
    native = stage / "v2/app/tests/file_organization_native"
    helpers = stage / "v2/app/evidence/knowledge_core02_children"
    _copy_file(ROOT / "candidate/tests/conftest.py", portable / "conftest.py")
    _copy_file(ROOT / "candidate/_synthetic_plan.py", portable / "_synthetic_plan.py")
    for name in PORTABLE_NAMES:
        target = {
            "test_file_organization_contracts_candidate.py": "test_file_organization_contracts.py",
            "test_file_organization_central_fix01_candidate.py": "test_file_organization_central_fix01.py",
            "test_file_organization_process_recovery_candidate.py": "test_file_organization_process_recovery.py",
        }[name]
        _copy_file(ROOT / "candidate/tests" / name, portable / target)
    _copy_file(ROOT / "candidate/native_tests/native_support.py", native / "native_support.py")
    _copy_file(ROOT / "candidate/native_tests/test_file_organization_native_windows_candidate.py",
               native / "test_file_organization_native_windows_candidate.py")
    for name in ("file_org_latch_child.py", "file_org_sidecar_crash_child.py",
                 "file_org_native_crash_child.py", "file_org_junction_child.py"):
        _copy_file(ROOT / "candidate/helpers" / name, helpers / name)
    _copy_file(ROOT / "candidate/contracts/product_source_pins.json", helpers / "product_source_pins.json")
    proposal_plugin = ROOT / "candidate/proposals/knowledge_core02_test_safety_tg01_proposal.py"
    _copy_file(proposal_plugin, stage / "v2/app/evidence/knowledge_core02_test_safety.py")

    env = os.environ.copy()
    env.update({
        "ZD_PRODUCT_REPO": str(PRODUCT),
        "ZD_TG01_HELPER_ROOT": str(helpers),
        "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONUTF8": "1",
        "QT_QPA_PLATFORM": "offscreen",
        "QT_QUICK_BACKEND": "software",
        "PYTHONPATH": os.pathsep.join((str(app), str(stage / "v2/app/evidence"))),
    })
    env.pop("PYTEST_ADDOPTS", None)
    env.pop("PYTEST_PLUGINS", None)
    portable_files = [portable / name for name in (
        "test_file_organization_contracts.py",
        "test_file_organization_central_fix01.py",
        "test_file_organization_process_recovery.py",
    )]
    results = {}
    for label, test_root, files, expected_count in (
        ("portable_product_contract", portable, portable_files, 55),
        ("native_windows_candidate", native, [native / "test_file_organization_native_windows_candidate.py"], 16),
    ):
        command = [str(PYTHON), "-m", "pytest", "-p", "no:cacheprovider",
                   "-p", "knowledge_core02_test_safety", "--collect-only", "-q",
                   "--confcutdir", str(test_root), "--import-mode=importlib",
                   *(str(path) for path in files)]
        completed = subprocess.run(command, cwd=stage, env=env, shell=False,
                                   capture_output=True, text=True, encoding="utf-8",
                                   errors="replace", timeout=180)
        (evidence / f"{label}.stdout.log").write_text(completed.stdout, encoding="utf-8")
        (evidence / f"{label}.stderr.log").write_text(completed.stderr, encoding="utf-8")
        nodeids = [line.strip() for line in completed.stdout.splitlines() if "::" in line]
        unique = len(nodeids) == len(set(nodeids))
        status = "COLLECTED_NOT_RUN" if completed.returncode == 0 and len(nodeids) == expected_count and unique else "COLLECTION_ERROR"
        results[label] = {
            "status": status, "expected_count": expected_count, "count": len(nodeids),
            "unique": unique, "exit_code": completed.returncode, "nodeids": nodeids,
            "command": command,
        }
        if status != "COLLECTED_NOT_RUN":
            raise RuntimeError(f"formal path collection failed: {label}: {completed.stderr[-2000:]}")

    target_hashes = {}
    staged_roots = (
        stage / "v2/app/tests/file_organization",
        stage / "v2/app/tests/file_organization_native",
        stage / "v2/app/evidence/knowledge_core02_children",
    )
    staged_files = [path for staged_root in staged_roots for path in staged_root.rglob("*") if path.is_file()]
    for path in sorted(staged_files):
        target_hashes[path.relative_to(stage).as_posix()] = sha(path)
    payload = {
        "status": "ISOLATED_FORMAL_PATH_ADAPTATION_COLLECTED_NOT_RUN",
        "product_identity": expected,
        "candidate_git_identity": {
            "head": subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"],
                                    check=True, capture_output=True, text=True, encoding="utf-8", shell=False).stdout.strip(),
        },
        "stage_path": str(stage), "stage_is_untracked_disposable_copy": True,
        "source_archive": "git archive of approved product HEAD:v2/app; no worktree copy",
        "plugin_copy": "isolated proposed diff only; real product plugin remains unchanged",
        "results": results,
        "formal_target_sha256": target_hashes,
        "formal_target_sha256_subset": {
            path: target_hashes[path] for path in (
                "v2/app/tests/file_organization_native/test_file_organization_native_windows_candidate.py",
                "v2/app/tests/file_organization_native/native_support.py",
                "v2/app/evidence/knowledge_core02_children/file_org_native_crash_child.py",
                "v2/app/evidence/knowledge_core02_children/file_org_junction_child.py",
                "v2/app/evidence/knowledge_core02_children/product_source_pins.json",
            )
        },
        "formal_scope_proposal": {
            "file_organization_contract01": results["portable_product_contract"]["nodeids"],
            "file_organization_native_windows01": results["native_windows_candidate"]["nodeids"],
            "file_organization_test_harness01": "21 candidate-only nodes remain outside product EE01",
        },
        "test_bodies_run": False,
        "formal_approved_nodes_created": False,
    }
    (evidence / "formal_collection.json").write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (ROOT / "candidate/contracts/formal_staging_collection.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return payload


if __name__ == "__main__":
    print(json.dumps(main(), ensure_ascii=False, indent=2))
