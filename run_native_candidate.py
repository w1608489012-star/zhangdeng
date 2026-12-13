"""Preflight or run only the separate, unapproved Windows-native candidate suite.

No test runs unless --enable-native is provided and a standard, non-elevated,
non-AppContainer Windows process is positively verified. All writes are in new
run-owned synthetic roots. Roots and logs are preserved, including on failure.
"""
from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import time
import uuid

BASE = Path(__file__).resolve().parent
PRODUCT = Path(r"D:\codex\zhangdeng-final-batch05-layout-redesign-implement01")
CANDIDATE = BASE / "candidate"
TEST = CANDIDATE / "native_tests" / "test_file_organization_native_windows_candidate.py"
NATIVE_SOURCE_FILES = (
    TEST,
    CANDIDATE / "native_tests" / "native_support.py",
    CANDIDATE / "helpers" / "file_org_native_crash_child.py",
    CANDIDATE / "helpers" / "file_org_junction_child.py",
    CANDIDATE / "contracts" / "product_source_pins.json",
)
EXPECTED_PYTHON = Path(r"D:\codex\skill-core01-validation01-env01\venv\Scripts\python.exe")
EXPECTED_PRODUCT = {
    "HEAD": "bd95b204bd07f3ff225e1f6ab881805b7fc9f3f8",
    "tree": "25fa3bf5b5d0da25950f49086d28e1ea5d0e76ea",
    "parent": "cc6a42ac2105b95cbec4724f590dc262d2968141",
    "app_tree": "eb2eeafba489b27647fdec42fa2ce5938899efdd",
}


def _sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def _native_source_hashes() -> dict[str, str]:
    return {path.relative_to(BASE).as_posix(): _sha(path) for path in NATIVE_SOURCE_FILES}


def _runner_environment(baseline: dict[str, str]) -> dict[str, str]:
    env = os.environ.copy()
    env.update({
        "ZD_PRODUCT_REPO": str(PRODUCT),
        "ZD_TG01_HELPER_ROOT": str(CANDIDATE / "helpers"),
        "ZD_TG01_NATIVE_SOURCE_ROOT": str(BASE),
        "ZD_TG01_NATIVE_SOURCE_SHA256_JSON": json.dumps(
            _native_source_hashes(), sort_keys=True, separators=(",", ":")
        ),
        "ZD_TG01_PRODUCT_IDENTITY_JSON": json.dumps(
            baseline, sort_keys=True, separators=(",", ":")
        ),
        "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONUTF8": "1",
        "QT_QPA_PLATFORM": "offscreen",
        "QT_QUICK_BACKEND": "software",
        "PYTHONPATH": os.pathsep.join((str(BASE), str(CANDIDATE), str(PRODUCT / "v2" / "app"))),
    })
    env.pop("PYTEST_ADDOPTS", None)
    env.pop("PYTEST_PLUGINS", None)
    return env


def _child_import_smoke(baseline: dict[str, str]) -> dict[str, object]:
    helper = CANDIDATE / "helpers" / "file_org_native_crash_child.py"
    env = _runner_environment(baseline)
    evidence_dir = BASE / "evidence" / "native_child_import_smoke"
    evidence_dir.mkdir(parents=True, exist_ok=True)
    run_id = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()) + "-" + uuid.uuid4().hex[:8]
    run_dir = evidence_dir / run_id
    run_dir.mkdir(exist_ok=False)
    completed = subprocess.run(
        [sys.executable, str(helper), "--import-smoke"], cwd=PRODUCT, env=env, shell=False,
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=40,
    )
    (run_dir / "stdout.log").write_text(completed.stdout, encoding="utf-8")
    (run_dir / "stderr.log").write_text(completed.stderr, encoding="utf-8")
    payload = {
        "status": "PASS" if completed.returncode == 0 and "import_smoke_passed" in completed.stdout else "FAIL",
        "exit_code": completed.returncode,
        "python": sys.executable,
        "candidate_repository": str(BASE),
        "product_identity": baseline,
        "candidate_source_sha256": _native_source_hashes(),
        "helper_sha256": _sha(helper),
        "no_native_root_or_file_operation_arguments": True,
        "evidence_directory": str(run_dir),
        "stdout_contains_import_smoke_passed": "import_smoke_passed" in completed.stdout,
        "filesystem_calls": 0,
    }
    (run_dir / "result.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return payload


def _product_identity() -> dict[str, str]:
    actual = {}
    for key, rev in (("HEAD", "HEAD"), ("tree", "HEAD^{tree}"),
                     ("parent", "HEAD^"), ("app_tree", "HEAD:v2/app")):
        actual[key] = subprocess.run(
            ["git", "-C", str(PRODUCT), "rev-parse", rev], check=True,
            capture_output=True, text=True, encoding="utf-8", shell=False,
        ).stdout.strip()
    dirty = subprocess.run(
        ["git", "-C", str(PRODUCT), "status", "--porcelain=v1"], check=True,
        capture_output=True, text=True, encoding="utf-8", shell=False,
    ).stdout
    if actual != EXPECTED_PRODUCT or dirty.strip():
        raise RuntimeError("product repository identity or clean-worktree gate failed")
    return actual


def _token_facts() -> dict[str, object]:
    if os.name != "nt":
        return {"queryable": False, "reason": "not a Windows process"}
    advapi = ctypes.WinDLL("advapi32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.GetCurrentProcess.restype = ctypes.c_void_p
    advapi.OpenProcessToken.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(ctypes.c_void_p)]
    advapi.OpenProcessToken.restype = ctypes.c_int
    advapi.GetTokenInformation.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p,
                                           ctypes.c_ulong, ctypes.POINTER(ctypes.c_ulong)]
    advapi.GetTokenInformation.restype = ctypes.c_int
    kernel.CloseHandle.argtypes = [ctypes.c_void_p]
    kernel.CloseHandle.restype = ctypes.c_int
    token = ctypes.c_void_p()
    TOKEN_QUERY = 0x0008
    if not advapi.OpenProcessToken(kernel.GetCurrentProcess(), TOKEN_QUERY, ctypes.byref(token)):
        return {"queryable": False, "reason": f"OpenProcessToken Win32={ctypes.get_last_error()}"}
    try:
        def info(class_id: int) -> int:
            value = ctypes.c_ulong()
            returned = ctypes.c_ulong()
            ok = advapi.GetTokenInformation(
                token, class_id, ctypes.byref(value), ctypes.sizeof(value), ctypes.byref(returned)
            )
            if not ok:
                raise OSError(ctypes.get_last_error(), f"GetTokenInformation({class_id}) failed")
            return int(value.value)
        return {
            "queryable": True,
            "elevated": bool(info(20)),  # TokenElevation
            "is_app_container": bool(info(29)),  # TokenIsAppContainer
        }
    except OSError as exc:
        return {"queryable": False, "reason": f"{type(exc).__name__}: {exc}"}
    finally:
        kernel.CloseHandle(token)


def _volume_facts(path: Path) -> dict[str, object]:
    if os.name != "nt":
        return {"queryable": False, "reason": "not a Windows process"}
    drive, _ = os.path.splitdrive(str(path.absolute()))
    if not drive:
        return {"queryable": False, "reason": "path has no local drive"}
    root = drive + "\\"
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.GetDriveTypeW.argtypes = [ctypes.c_wchar_p]
    kernel.GetDriveTypeW.restype = ctypes.c_uint
    kernel.GetVolumeInformationW.argtypes = [
        ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint, ctypes.POINTER(ctypes.c_ulong),
        ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_ulong), ctypes.c_wchar_p, ctypes.c_uint,
    ]
    kernel.GetVolumeInformationW.restype = ctypes.c_int
    drive_type = kernel.GetDriveTypeW(ctypes.c_wchar_p(root))
    fsname = ctypes.create_unicode_buffer(64)
    serial = ctypes.c_ulong()
    max_component = ctypes.c_ulong()
    flags = ctypes.c_ulong()
    ok = kernel.GetVolumeInformationW(
        ctypes.c_wchar_p(root), None, 0, ctypes.byref(serial), ctypes.byref(max_component),
        ctypes.byref(flags), fsname, len(fsname),
    )
    return {
        "queryable": bool(ok),
        "drive": drive,
        "drive_type": int(drive_type),
        "filesystem": fsname.value.upper() if ok else None,
        "serial_32_hex": f"{serial.value:08x}" if ok else None,
        "winerror": None if ok else ctypes.get_last_error(),
    }


def _assert_no_reparse(path: Path) -> None:
    current = path.absolute()
    while True:
        info = current.lstat()
        if current.is_symlink() or getattr(info, "st_file_attributes", 0) & 0x400:
            raise RuntimeError(f"reparse point in native root ancestry: {current}")
        if current.parent == current:
            break
        current = current.parent


def _within(path: Path, root: Path) -> bool:
    try:
        path.absolute().relative_to(root.absolute())
        return True
    except ValueError:
        return False


def _block_reason(token: dict[str, object], volume: dict[str, object]) -> str | None:
    if sys.executable.casefold() != str(EXPECTED_PYTHON).casefold():
        return "wrong Python interpreter; native run requires the approved venv"
    if sys.version_info[:3] != (3, 12, 4):
        return "native run requires the approved Python 3.12.4 environment"
    if os.name != "nt":
        return "native Windows APIs are unavailable on this host"
    if not token.get("queryable"):
        return str(token.get("reason", "process token state unknown"))
    if token.get("elevated") is True:
        return "elevated process is prohibited"
    if token.get("is_app_container") is True:
        return "AppContainer process cannot establish the approved native-test boundary"
    if token.get("is_app_container") is not False:
        return "AppContainer state is unknown"
    if not volume.get("queryable") or volume.get("drive_type") != 3 or volume.get("filesystem") != "NTFS":
        return "primary volume is not positively verified as local fixed NTFS"
    return None


def _create_owned_root(path: Path, run_token: str, *, portable_marker: bool = False) -> str:
    if path.exists() or path.is_symlink():
        raise RuntimeError(f"refusing to reuse existing native root: {path}")
    _assert_no_reparse(path.parent)
    path.mkdir()
    marker_text = uuid.uuid4().hex
    (path / ".zd-tg01-native-owned").write_text(marker_text, encoding="ascii", newline="")
    if portable_marker:
        (path / ".zd-tg01-owned").write_text(run_token, encoding="ascii", newline="")
    return marker_text


def _snapshot_tree(root: Path) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    pending = [root]
    while pending:
        current = pending.pop()
        for child in sorted(current.iterdir(), key=lambda value: value.name.casefold()):
            info = child.lstat()
            attrs = getattr(info, "st_file_attributes", 0)
            if child.is_symlink() or attrs & 0x400:
                rows.append({"path": child.relative_to(root).as_posix(), "kind": "reparse",
                             "attributes": attrs, "link_target": os.readlink(child) if child.is_symlink() else None})
            elif child.is_dir():
                rows.append({"path": child.relative_to(root).as_posix(), "kind": "directory"})
                pending.append(child)
            elif child.is_file():
                rows.append({"path": child.relative_to(root).as_posix(), "kind": "file",
                             "size": info.st_size, "sha256": _sha(child)})
            else:
                rows.append({"path": child.relative_to(root).as_posix(), "kind": "other"})
    return sorted(rows, key=lambda row: str(row["path"]).casefold())


def _save_preflight(gate: dict[str, object]) -> Path:
    folder = BASE / "evidence" / "native_preflight"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / (time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()) + "-" + uuid.uuid4().hex[:8] + ".json")
    target.write_text(json.dumps(gate, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return target


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--enable-native", action="store_true",
                        help="explicitly permit isolated synthetic file operations")
    parser.add_argument("--collect-only", action="store_true",
                        help="collect exact native candidate node IDs; never run test bodies")
    parser.add_argument("--child-import-smoke", action="store_true",
                        help="verify the fixed Junction child imports and parses help only; no file operations")
    parser.add_argument("--cross-volume-parent", type=Path,
                        help="existing empty-risk-tolerant parent on a second local NTFS volume; only a unique synthetic child is created")
    args = parser.parse_args()
    if sum((args.enable_native, args.collect_only, args.child_import_smoke)) > 1:
        parser.error("--enable-native, --collect-only and --child-import-smoke are separate modes")

    baseline = _product_identity()
    if args.child_import_smoke:
        result = _child_import_smoke(baseline)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0 if result["status"] == "PASS" else 2
    token = _token_facts()
    primary_volume = _volume_facts(BASE)
    reason = _block_reason(token, primary_volume)
    cross_volume = None
    if args.cross_volume_parent is not None:
        parent = args.cross_volume_parent.absolute()
        if not parent.is_dir() or parent.is_symlink():
            reason = reason or "cross-volume parent must already exist as a regular directory"
        else:
            _assert_no_reparse(parent)
            if _within(parent, PRODUCT) or _within(parent, Path.home()):
                reason = reason or "cross-volume parent is inside product checkout or user profile"
            cross_volume = _volume_facts(parent)
            if (not cross_volume.get("queryable") or cross_volume.get("drive_type") != 3
                    or cross_volume.get("filesystem") != "NTFS"):
                reason = reason or "cross-volume parent is not a verified local fixed NTFS volume"
            elif cross_volume.get("serial_32_hex") == primary_volume.get("serial_32_hex"):
                reason = reason or "cross-volume parent is on the primary volume"

    gate = {
        "python": sys.executable, "python_version": sys.version,
        "platform": platform.platform(), "windows_version": platform.version(),
        "architecture": platform.machine(), "token": token,
        "primary_volume": primary_volume, "cross_volume": cross_volume,
        "product_identity": baseline, "product_worktree_clean": True,
        "native_test_file_sha256": _sha(TEST),
        "native_candidate_runner_sha256": _sha(BASE / "run_native_candidate.py"),
        "native_candidate_source_sha256": _native_source_hashes(),
        "native_enabled_switch": args.enable_native,
    }
    if args.collect_only:
        collect_id = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()) + "-" + uuid.uuid4().hex[:8]
        collect_dir = BASE / "evidence" / "native_collection" / collect_id
        collect_dir.mkdir(parents=True, exist_ok=False)
        env = _runner_environment(baseline)
        collect = subprocess.run(
            [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", "--collect-only", "-q",
             "--confcutdir", str(CANDIDATE / "native_tests"), "--import-mode=importlib", str(TEST)],
            cwd=BASE, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=120, shell=False,
        )
        (collect_dir / "collection.stdout.log").write_text(collect.stdout, encoding="utf-8")
        (collect_dir / "collection.stderr.log").write_text(collect.stderr, encoding="utf-8")
        nodes = [line.strip() for line in collect.stdout.splitlines() if "::" in line]
        node_manifest = {
            "status": "COLLECTED_NOT_RUN" if collect.returncode == 0 and nodes and len(nodes) == len(set(nodes)) else "COLLECTION_ERROR",
            "nodeids": nodes, "count": len(nodes), "product_identity": baseline,
            "native_test_file_sha256": _sha(TEST),
            "native_candidate_runner_sha256": _sha(BASE / "run_native_candidate.py"),
            "native_candidate_source_sha256": _native_source_hashes(),
            "collect_exit_code": collect.returncode,
            "collection_directory": str(collect_dir), "test_bodies_run": False,
        }
        (collect_dir / "collection.json").write_text(
            json.dumps(node_manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        if node_manifest["status"] == "COLLECTED_NOT_RUN":
            (BASE / "candidate" / "contracts" / "native_candidate_nodes.json").write_text(
                json.dumps(node_manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
            )
        gate.update(status=node_manifest["status"], collect_exit_code=collect.returncode,
                    collected_node_count=len(nodes), collected_node_ids=nodes,
                    collection_directory=str(collect_dir), test_bodies_run=False)
        gate["preflight_record"] = str(_save_preflight(gate))
        print(json.dumps({key: gate[key] for key in (
            "status", "python", "python_version", "platform", "token", "primary_volume",
            "product_identity", "collected_node_count", "collection_directory", "test_bodies_run",
            "preflight_record",
        )}, indent=2, ensure_ascii=False))
        return 0 if node_manifest["status"] == "COLLECTED_NOT_RUN" else 2
    if not args.enable_native:
        gate.update(status="NOT-RUN", reason="preflight only; pass --enable-native for synthetic native operations")
        gate["preflight_record"] = str(_save_preflight(gate))
        print(json.dumps(gate, indent=2, ensure_ascii=False))
        return 0
    if reason:
        gate.update(status="ENV-BLOCKED", reason=reason,
                    file_operations_started=False)
        gate["preflight_record"] = str(_save_preflight(gate))
        print(json.dumps(gate, indent=2, ensure_ascii=False))
        return 0

    run_id = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()) + "-" + uuid.uuid4().hex[:8]
    evidence_dir = BASE / "evidence" / "native_runs" / run_id
    evidence_dir.mkdir(parents=True, exist_ok=False)
    run_token = uuid.uuid4().hex
    primary_root = evidence_dir / "synthetic-root"
    primary_marker = _create_owned_root(primary_root, run_token, portable_marker=True)
    cross_root = None
    cross_marker = None
    if args.cross_volume_parent is not None:
        cross_root = args.cross_volume_parent.absolute() / f"zd-tg01-native-{run_id}"
        cross_marker = _create_owned_root(cross_root, run_token)
    before_snapshot = {"primary": _snapshot_tree(primary_root),
                       "cross_volume": _snapshot_tree(cross_root) if cross_root else None}

    env = _runner_environment(baseline)
    env.update({
        "ZD_FO_TEST_ROOT": str(primary_root),
        "ZD_FO_TEST_MARKER": run_token,
        "ZD_FO_EVIDENCE_ROOT": str(evidence_dir),
        "ZD_FO_NODE_EVIDENCE_PATH": str(evidence_dir / "pytest-node-results.jsonl"),
        "ZD_FO_NATIVE_ENABLE": "1",
        "ZD_FO_NATIVE_ROOT": str(primary_root),
        "ZD_FO_NATIVE_MARKER": primary_marker,
        "ZD_FO_NATIVE_CROSS_ROOT": str(cross_root) if cross_root else "",
        "ZD_FO_NATIVE_CROSS_MARKER": cross_marker or "",
        "ZD_FO_NATIVE_CROSS_ROOT_PARENT": (
            str(args.cross_volume_parent.absolute()) if args.cross_volume_parent is not None else ""
        ),
    })
    common = [sys.executable, "-m", "pytest", "-p", "no:cacheprovider",
              "-p", "support.pytest_evidence_plugin", "--confcutdir",
              str(CANDIDATE / "native_tests"), "--import-mode=importlib"]
    collect = subprocess.run(common + ["--collect-only", "-q", str(TEST)], cwd=BASE, env=env,
                             capture_output=True, text=True, encoding="utf-8", errors="replace",
                             timeout=120, shell=False)
    (evidence_dir / "collection.stdout.log").write_text(collect.stdout, encoding="utf-8")
    (evidence_dir / "collection.stderr.log").write_text(collect.stderr, encoding="utf-8")
    nodes = [line.strip() for line in collect.stdout.splitlines() if "::" in line]
    (evidence_dir / "collected_nodes.txt").write_text("\n".join(nodes) + ("\n" if nodes else ""), encoding="utf-8")
    if collect.returncode != 0 or not nodes:
        status, run_code, out, err = "ERROR", 2, "", "native candidate collection failed; no body run"
    else:
        manifest_path = BASE / "candidate" / "contracts" / "native_candidate_nodes.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.is_file() else {}
        if (manifest.get("status") != "COLLECTED_NOT_RUN"
                or manifest.get("nodeids") != nodes
                or manifest.get("native_test_file_sha256") != _sha(TEST)
                or manifest.get("native_candidate_source_sha256") != _native_source_hashes()
                or manifest.get("product_identity") != baseline):
            status, run_code, out, err = "ERROR", 2, "", (
                "native node manifest, test-file identity, or product identity changed; no body run"
            )
        else:
            result = subprocess.run(common + ["-q", "--strict-markers", str(TEST)], cwd=BASE, env=env,
                                    capture_output=True, text=True, encoding="utf-8", errors="replace",
                                    timeout=600, shell=False)
            out, err, run_code = result.stdout, result.stderr, result.returncode
            reports = []
            report_path = evidence_dir / "pytest-node-results.jsonl"
            if report_path.is_file() and not report_path.is_symlink():
                for line in report_path.read_text(encoding="utf-8").splitlines():
                    reports.append(json.loads(line))
            from candidate.support.scorer import classify_run
            status = classify_run(nodes, reports, run_code)
    (evidence_dir / "pytest.stdout.log").write_text(out, encoding="utf-8")
    (evidence_dir / "pytest.stderr.log").write_text(err, encoding="utf-8")
    try:
        after_snapshot = {"primary": _snapshot_tree(primary_root),
                          "cross_volume": _snapshot_tree(cross_root) if cross_root else None}
    except Exception as exc:
        after_snapshot = {"snapshot_error": f"{type(exc).__name__}: {exc}"}
        status = "ERROR"
    gate.update({
        "run_id": run_id, "status": status, "exit_code": run_code,
        "evidence_directory": str(evidence_dir),
        "primary_root": str(primary_root), "primary_marker": primary_marker,
        "cross_volume_root": str(cross_root) if cross_root else None,
        "cross_volume_marker": cross_marker,
        "collected_node_count": len(nodes), "collected_node_ids": nodes,
        "test_process_exit_code": run_code,
        "synthetic_roots_preserved": True,
        "automatic_cleanup": False,
        "file_operations_started": True,
        "filesystem_snapshot_before": before_snapshot,
        "filesystem_snapshot_after": after_snapshot,
    })
    (evidence_dir / "run.json").write_text(json.dumps(gate, indent=2, ensure_ascii=False) + "\n",
                                            encoding="utf-8")
    print(json.dumps({key: gate.get(key) for key in (
        "run_id", "status", "exit_code", "python", "python_version", "token",
        "primary_volume", "cross_volume", "collected_node_count", "test_process_exit_code",
        "evidence_directory", "synthetic_roots_preserved", "automatic_cleanup",
    )}, indent=2, ensure_ascii=False))
    return 0 if status == "PASS" else (1 if status == "FAIL" else 2)


if __name__ == "__main__":
    raise SystemExit(main())
