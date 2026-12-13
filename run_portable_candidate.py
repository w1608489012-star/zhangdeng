"""Run only the external, unapproved TG01 portable candidate tests.

This runner never executes native file-operation tests, formal test scopes,
EE01, or static_only. It creates a fresh marked synthetic root and preserves
it and all logs for review; there is no automatic cleanup path.
"""
from __future__ import annotations

import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import time
import uuid


BASE = Path(__file__).resolve().parent
CANDIDATE = BASE / "candidate"
sys.path.insert(0, str(CANDIDATE))
from support.scorer import classify_run

TEST_DIR = CANDIDATE / "tests"
PRODUCT = Path(r"D:\codex\zhangdeng-final-batch05-layout-redesign-implement01")
EXPECTED = {
    "HEAD": "bd95b204bd07f3ff225e1f6ab881805b7fc9f3f8",
    "tree": "25fa3bf5b5d0da25950f49086d28e1ea5d0e76ea",
    "parent": "cc6a42ac2105b95cbec4724f590dc262d2968141",
    "app_tree": "eb2eeafba489b27647fdec42fa2ce5938899efdd",
}
EXPECTED_PYTHON = Path(r"D:\codex\skill-core01-validation01-env01\venv\Scripts\python.exe")
DESIGN = PRODUCT / "v2" / "verification" / "function-closure03" / "FILE_ORGANIZATION_EXECUTION_DESIGN_V2_1.md"
EXPECTED_DESIGN_SHA256 = "11be717596399327ed37ce267e3b2481e433626352d4d8438a89a2551dcfd511"
PORTABLE_TESTS = sorted(str(path) for path in TEST_DIR.glob("test_*.py"))


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def candidate_source_hashes() -> dict[str, str]:
    """Bind a candidate run to its exact Python and JSON test/contract bytes."""
    paths = {
        path for path in CANDIDATE.rglob("*")
        if path.is_file() and not path.is_symlink()
        and path.suffix.casefold() in {".py", ".json"}
        and "__pycache__" not in path.parts
        and path.name != "proposed_formal_scopes.json"
    }
    paths.update({BASE / "run_portable_candidate.py", BASE / "run_native_candidate.py"})
    return {
        path.relative_to(BASE).as_posix(): sha256(path)
        for path in sorted(paths) if path.is_file() and not path.is_symlink()
    }


def assert_clean_product_identity() -> dict[str, str]:
    values = {}
    for key, rev in (("HEAD", "HEAD"), ("tree", "HEAD^{tree}"),
                     ("parent", "HEAD^"), ("app_tree", "HEAD:v2/app")):
        value = subprocess.run(["git", "-C", str(PRODUCT), "rev-parse", rev], check=True,
                               capture_output=True, text=True, encoding="utf-8", shell=False).stdout.strip()
        values[key] = value
        if value != EXPECTED[key]:
            raise RuntimeError(f"product {key} changed: expected {EXPECTED[key]}, got {value}")
    status = subprocess.run(["git", "-C", str(PRODUCT), "status", "--porcelain=v1"], check=True,
                            capture_output=True, text=True, encoding="utf-8", shell=False).stdout
    if status.strip():
        raise RuntimeError("product worktree is not clean")
    return values


def create_marked_synthetic_root(evidence_dir: Path) -> tuple[Path, str]:
    root = evidence_dir / "synthetic-root"
    root.mkdir(mode=0o700, exist_ok=False)
    marker_value = uuid.uuid4().hex
    marker = root / ".zd-tg01-owned"
    with marker.open("x", encoding="ascii", newline="") as stream:
        stream.write(marker_value)
    if list(root.iterdir()) != [marker]:
        raise RuntimeError("fresh synthetic root contains unexpected entries")
    # Refuse any reparse point from the synthetic root through the volume root.
    current = root
    stop = BASE
    while True:
        info = current.lstat()
        if current.is_symlink() or getattr(info, "st_file_attributes", 0) & 0x400:
            raise RuntimeError(f"synthetic root ancestry contains a reparse point: {current}")
        if current == stop:
            break
        if current.parent == current:
            raise RuntimeError("cannot establish synthetic root ancestry")
        current = current.parent
    return root, marker_value


def snapshot_synthetic_root(root: Path) -> list[dict[str, object]]:
    result = []
    for path in sorted(root.rglob("*"), key=lambda item: item.relative_to(root).as_posix().casefold()):
        info = path.lstat()
        attrs = getattr(info, "st_file_attributes", 0)
        if path.is_symlink() or attrs & 0x400:
            raise RuntimeError(f"candidate synthetic root contains a reparse object: {path}")
        entry: dict[str, object] = {
            "relative_path": path.relative_to(root).as_posix(),
            "kind": "directory" if path.is_dir() else "file",
            "size": info.st_size,
        }
        if path.is_file():
            entry["sha256"] = sha256(path)
        result.append(entry)
    return result


def main() -> int:
    if Path(sys.executable).resolve() != EXPECTED_PYTHON.resolve():
        raise SystemExit(f"wrong interpreter: {sys.executable}")
    if not PRODUCT.is_dir() or not CANDIDATE.is_dir():
        raise SystemExit("candidate or product repository is missing")
    if CANDIDATE.is_relative_to(PRODUCT) or PRODUCT.is_relative_to(CANDIDATE):
        raise SystemExit("candidate and product repository must be separate")
    baseline = assert_clean_product_identity()
    if sha256(DESIGN) != EXPECTED_DESIGN_SHA256:
        raise SystemExit("authoritative V2.1 design digest mismatch")
    if not PORTABLE_TESTS:
        raise SystemExit("candidate test list is empty; refusing to report a pass")
    candidate_hashes_before = candidate_source_hashes()

    run_id = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()) + "-" + uuid.uuid4().hex[:8]
    evidence_dir = BASE / "evidence" / "runs" / run_id
    evidence_dir.mkdir(parents=True, exist_ok=False)
    root, marker = create_marked_synthetic_root(evidence_dir)
    env = os.environ.copy()
    env.update({
        "ZD_PRODUCT_REPO": str(PRODUCT),
        "ZD_TG01_HELPER_ROOT": str(CANDIDATE / "helpers"),
        "ZD_FO_TEST_ROOT": str(root),
        "ZD_FO_TEST_MARKER": marker,
        "ZD_FO_EVIDENCE_ROOT": str(evidence_dir),
        "ZD_FO_NODE_EVIDENCE_PATH": str(evidence_dir / "pytest-node-results.jsonl"),
        "ZD_FO_COLLECTED_NODE_PATH": str(evidence_dir / "collected_node_manifest.json"),
        "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONUTF8": "1",
        "PYTHONPATH": str(CANDIDATE),
    })
    env.pop("PYTEST_ADDOPTS", None)
    env.pop("PYTEST_PLUGINS", None)

    common = [sys.executable, "-m", "pytest", "-p", "no:cacheprovider",
              "-p", "support.pytest_evidence_plugin",
              "--confcutdir", str(TEST_DIR), "--import-mode=importlib"]
    collection_command = common + ["--collect-only", "-q"] + PORTABLE_TESTS
    started = time.time()
    events = []
    collection = subprocess.run(collection_command, cwd=str(BASE), env=env, capture_output=True,
                                text=True, encoding="utf-8", errors="replace", timeout=120, shell=False)
    (evidence_dir / "collection.stdout.log").write_text(collection.stdout, encoding="utf-8")
    (evidence_dir / "collection.stderr.log").write_text(collection.stderr, encoding="utf-8")
    if collection.returncode != 0 or "no tests collected" in collection.stdout.casefold():
        status, code = "ERROR", collection.returncode or 2
        run_stdout = ""
        run_stderr = "collection failed; test body was not run"
    else:
        nodes = [line.strip() for line in collection.stdout.splitlines()
                 if "::" in line and not line.lstrip().startswith("<")]
        if not nodes:
            status, code = "ERROR", 2
            run_stdout = ""
            run_stderr = "node list is empty; test body was not run"
        else:
            (evidence_dir / "collected_nodes.txt").write_text("\n".join(nodes) + "\n", encoding="utf-8")
            (evidence_dir / "collected_node_manifest.json").write_text(
                json.dumps({"nodeids": nodes, "count": len(nodes)}, indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
            command = common + ["-q", "--strict-markers"] + PORTABLE_TESTS
            result = subprocess.run(command, cwd=str(BASE), env=env, capture_output=True,
                                    text=True, encoding="utf-8", errors="replace", timeout=300, shell=False)
            run_stdout, run_stderr, code = result.stdout, result.stderr, result.returncode
            event_path = evidence_dir / "pytest-node-results.jsonl"
            events = []
            if event_path.is_file() and not event_path.is_symlink():
                for line in event_path.read_text(encoding="utf-8").splitlines():
                    events.append(json.loads(line))
            status = classify_run(nodes, events, code)
            if status == "PASS":
                code = 0
            elif status == "FAIL":
                code = 1
            else:
                code = 2
    (evidence_dir / "pytest.stdout.log").write_text(run_stdout, encoding="utf-8")
    (evidence_dir / "pytest.stderr.log").write_text(run_stderr, encoding="utf-8")
    post_status = subprocess.run(["git", "-C", str(PRODUCT), "status", "--porcelain=v1"], check=True,
                                 capture_output=True, text=True, encoding="utf-8", shell=False).stdout
    try:
        post_identity = assert_clean_product_identity()
    except Exception as exc:
        post_identity = {"error": f"{type(exc).__name__}: {exc}"}
    if post_status.strip() or post_identity != baseline:
        status, code = "ERROR", 2
        run_stderr += "\nproduct worktree or identity changed during candidate test run"
        (evidence_dir / "pytest.stderr.log").write_text(run_stderr, encoding="utf-8")
    candidate_hashes_after = candidate_source_hashes()
    if candidate_hashes_after != candidate_hashes_before:
        status, code = "ERROR", 2
        run_stderr += "\ncandidate Python/JSON sources changed during candidate test run"
        (evidence_dir / "pytest.stderr.log").write_text(run_stderr, encoding="utf-8")
    root_present = root.is_dir()
    root_marker_valid = (root_present and (root / ".zd-tg01-owned").is_file()
                         and (root / ".zd-tg01-owned").read_text(encoding="ascii") == marker)
    try:
        root_snapshot = snapshot_synthetic_root(root) if root_present else []
    except Exception as exc:
        root_snapshot = [{"snapshot_error": f"{type(exc).__name__}: {exc}"}]
        status, code = "ERROR", 2
    if not root_present or not root_marker_valid:
        status, code = "ERROR", 2
        run_stderr += "\nsynthetic root or ownership marker unavailable after test run"
        (evidence_dir / "pytest.stderr.log").write_text(run_stderr, encoding="utf-8")
    report = {
        "run_id": run_id, "status": status, "exit_code": code,
        "started_epoch": started, "finished_epoch": time.time(),
        "product_identity": baseline, "design_sha256": EXPECTED_DESIGN_SHA256,
        "product_identity_after": post_identity,
        "python_executable": sys.executable, "python_version": sys.version,
        "platform": platform.platform(), "pytest_version": importlib.metadata.version("pytest"),
        "pyside6_version": importlib.metadata.version("PySide6"),
        "qt_version": __import__("PySide6.QtCore", fromlist=["qVersion"]).qVersion(),
        "candidate_test_files": [str(Path(path).relative_to(BASE)) for path in PORTABLE_TESTS],
        "candidate_source_hashes_sha256": candidate_hashes_before,
        "candidate_sources_unchanged_during_run": candidate_hashes_after == candidate_hashes_before,
        "native_tests_run": False, "formal_approved_scopes_run": False,
        "synthetic_root": str(root), "synthetic_root_preserved": True,
        "synthetic_root_present_after": root_present,
        "synthetic_root_marker_valid_after": root_marker_valid,
        "synthetic_root_snapshot": root_snapshot,
        "evidence_directory": str(evidence_dir),
        "scopes": "candidate-only; not in approved_nodes.json/test_scopes.json",
        "collection_exit_code": collection.returncode,
        "collected_node_count": len(nodes) if collection.returncode == 0 else 0,
        "node_outcome_records": len(events) if collection.returncode == 0 else 0,
        "scorer_status": status,
        "test_exit_code": code,
        "pin_sync_performed": False,
    }
    (evidence_dir / "run.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n",
                                             encoding="utf-8")
    print(json.dumps({key: report.get(key) for key in (
        "run_id", "status", "exit_code", "product_identity", "product_identity_after",
        "python_executable", "python_version", "pytest_version", "pyside6_version", "qt_version",
        "collected_node_count", "node_outcome_records", "scopes", "evidence_directory",
        "synthetic_root_preserved", "pin_sync_performed",
        "candidate_sources_unchanged_during_run",
    )}, indent=2, ensure_ascii=False))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
