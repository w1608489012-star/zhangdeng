"""Fail-closed safety guard for the reviewed KNOWLEDGE-CORE02-FIX01 tests."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading

import pytest


REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
APP_ROOT = REPOSITORY_ROOT / "v2" / "app"
V09_ROOT = Path(
    r"D:\codex\zhangdeng-v2-workspace-core01\v2\experiments\V09\zhangdeng_v2_archlab"
)
CHILD_ROOT = APP_ROOT / "evidence" / "knowledge_core02_children"
HELPER_HASHES = {
    "non_file_mode_import.py": "3e2f9076133e1525f6a01b4299c3e46537cf8ab441370caed326c59f3202ce60",
    "file_lab_history_bridge.py": "bf748561ea528de12745ac3514d0b8d105685274324edaeaeb2f88b26e23a650",
    "file_lab_adapter_init.py": "7fb9413f95d1b34f607aed4272345cbfee91df266b49d39194a4d1a697978f0f",
    "product_realuse04_reopen.py": "392950e1da5c3d813ffb64ce1467f872059502c81019858b9bb80db57614f556",
    "product_realuse05_window.py": "449b80a473e5b05e9a716c05a3eab91e6c2c1b79dcee0d7f675b8ba4f0c663ae",
    "final_batch01_migration_conpty.py": "c8af1c0edf1b95903e25b6ca20e1378ac11b4744613b604b50d5bef18b517a1b",
    "pfd_startup_lock_child.py": "2b51f4996033e18803f1dafcfa97a12eb1e4f6469735105682b29989a1f19b8b",
}
FINAL_BATCH01_MAIN_SHA256 = "f8ce6415e8d60a073086567abf3de276d98388cbe731613bcd186a70bcfe16c3"
PLAN_IMPORT_CODE_SHA256 = "6a5a2b528467659b77d0432f168bccee130e790ec6b13d5bc323adb92785d044"
V09_CRASH_WORKER_SHA256 = "a6e33d2a0f170f9b1fb3f34f2c6b3ff091e4837d8bab563f9b33d1b19c22bf96"
V09_NTFS_PROBE_SHA256 = "d114dc7efdc8d629917e4a4b2d799ba978d83f94a1ab8ddaa4d7262ffdc417d2"
_NON_FILE_ARGS = {
    (),
    ("--dev-isolated-db",),
    ("--dev-isolated-db", "--dev-plan-lab"),
}


def _blocked(action: str):
    def fail(*_args, **_kwargs):
        raise RuntimeError(f"KNOWLEDGE-CORE02-FIX01 test safety guard blocked {action}")
    return fail


def _sha256(path: Path) -> str | None:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


def _normalized(path: object) -> str:
    return os.path.normcase(os.path.abspath(str(path)))


def _environment_matches(env: object, delta: dict[str, str | None]) -> bool:
    if env is None:
        actual = dict(os.environ)
    elif isinstance(env, dict) and all(isinstance(k, str) for k in env):
        actual = dict(env)
    else:
        return False
    expected = dict(os.environ)
    for key, value in delta.items():
        if value is None:
            expected.pop(key, None)
        else:
            expected[key] = value
    return actual == expected and str(actual.get("QT_QPA_PLATFORM", "")).casefold() == "offscreen"


def _safe_kwargs(kwargs: dict, *, timeout: int, env_delta: dict[str, str | None] | None) -> bool:
    allowed = {"cwd", "env", "capture_output", "text", "encoding", "timeout", "shell"}
    if set(kwargs) - allowed:
        return False
    if kwargs.get("shell", False) is not False:
        return False
    if kwargs.get("capture_output") is not True or kwargs.get("text") is not True:
        return False
    if kwargs.get("timeout") != timeout:
        return False
    if "encoding" in kwargs and kwargs["encoding"] != "utf-8":
        return False
    if env_delta is None:
        return kwargs.get("env") is None and str(os.environ.get("QT_QPA_PLATFORM", "")).casefold() == "offscreen"
    return _environment_matches(kwargs.get("env"), env_delta)


"""Proposed exact TG01 helper gate inserted into an isolated plugin copy."""
import json
import re
from pathlib import Path

TG01_HELPER_HASHES = {'file_org_latch_child.py': 'e24f5bab2106e8e89f648f91799fb1564dba79de0b0e27800e06a11224b1b03e', 'file_org_sidecar_crash_child.py': '6a4b39eb22a2cd1eb9281e541acd72e018534af4f87f7807908b88d3e0ce90ea', 'file_org_native_crash_child.py': '89350cc8ed44fb68b61750b2383b5de17c83d3022dec1d0a2b81957684f423d2', 'file_org_junction_child.py': 'd5e79cb6d85c5d4e462e2d0306bb3cecfee5e3d9615517af1c4f01423cd35114'}
TG01_CANDIDATE_SOURCE_HASHES = {'candidate/native_tests/test_file_organization_native_windows_candidate.py': '78a1448d3d9ff1b01c377bcddfe65daf42e4a98f306e4368cd59e5bc9cfb52a9', 'candidate/native_tests/native_support.py': 'a6b93566a9d2e440c51f8b7283c676d579277cadd34531e0e5945fe9a629afac', 'candidate/helpers/file_org_native_crash_child.py': '89350cc8ed44fb68b61750b2383b5de17c83d3022dec1d0a2b81957684f423d2', 'candidate/helpers/file_org_junction_child.py': 'd5e79cb6d85c5d4e462e2d0306bb3cecfee5e3d9615517af1c4f01423cd35114', 'candidate/contracts/product_source_pins.json': '4f15b9558a167e30f52242c7ce18a98de5f7d3f86b44cfaeab80f865919d9246'}
TG01_FORMAL_SOURCE_HASHES = {'v2/app/tests/file_organization_native/test_file_organization_native_windows_candidate.py': '78a1448d3d9ff1b01c377bcddfe65daf42e4a98f306e4368cd59e5bc9cfb52a9', 'v2/app/tests/file_organization_native/native_support.py': 'a6b93566a9d2e440c51f8b7283c676d579277cadd34531e0e5945fe9a629afac', 'v2/app/evidence/knowledge_core02_children/file_org_native_crash_child.py': '89350cc8ed44fb68b61750b2383b5de17c83d3022dec1d0a2b81957684f423d2', 'v2/app/evidence/knowledge_core02_children/file_org_junction_child.py': 'd5e79cb6d85c5d4e462e2d0306bb3cecfee5e3d9615517af1c4f01423cd35114', 'v2/app/evidence/knowledge_core02_children/product_source_pins.json': '1eabde72a3d41b11460f79b9fe1e0eff551f7ff403b1841cf270b63d235c150a'}
TG01_FROZEN_PRODUCT_IDENTITY = {
    "HEAD": "e027890c030196eebb81fba173b2d7036d3300de",
    "tree": "1942693c2e28d757673b81ee72893e880a6a40ed",
    "parent": "484d9bd2e7f2f9d9f916625898968a44c187cd3f",
    "app_tree": "7008d833702e4e536131041ac4c744209e8c76c8",
}
TG01_PROFILE = re.compile(r"^tg01-[0-9a-f]{32}$")
TG01_MARKER = re.compile(r"^[0-9a-f]{32}$")
TG01_PLAN = re.compile(
    r"^(?:tg01-[0-9a-f]{32}|[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})$"
)
TG01_EXPECTED_PYTHON = Path(r"D:\codex\skill-core01-validation01-env01\venv\Scripts\python.exe")
TG01_PRODUCT_ROOT = Path(r"D:\codex\zhangdeng-final-batch05-layout-redesign-implement01")
TG01_SCENARIOS = {
    "before_same_volume_move", "after_same_volume_move",
    "after_category_directory_create", "during_cross_volume_chunk",
    "after_temp_verify_before_publish", "after_cross_volume_publish",
}
TG01_CROSS_SCENARIOS = {
    "during_cross_volume_chunk", "after_temp_verify_before_publish",
    "after_cross_volume_publish",
}
TG01_PLACEMENTS = {"root", "intermediate", "leaf-parent", "destination-category"}


def _tg01_inside(path, parent):
    try:
        Path(path).absolute().relative_to(Path(parent).absolute())
        return True
    except (ValueError, OSError):
        return False


def _tg01_no_reparse(path):
    try:
        current = Path(path).absolute()
        while True:
            info = current.lstat()
            if current.is_symlink() or getattr(info, "st_file_attributes", 0) & 0x400:
                return False
            if current.parent == current:
                return True
            current = current.parent
    except (OSError, ValueError):
        return False


def _tg01_run_root():
    try:
        root = Path(os.environ["ZD_FO_TEST_ROOT"]).absolute()
        evidence = Path(os.environ["ZD_FO_EVIDENCE_ROOT"]).absolute()
        marker_text = os.environ["ZD_FO_TEST_MARKER"]
        marker = root / ".zd-tg01-owned"
        if (not TG01_MARKER.fullmatch(marker_text) or root.parent != evidence
                or not root.is_dir() or marker.is_symlink() or not marker.is_file()
                or marker.read_text(encoding="ascii") != marker_text
                or _tg01_inside(evidence, REPOSITORY_ROOT)
                or _tg01_inside(REPOSITORY_ROOT, evidence)
                or _tg01_inside(evidence, Path.home())
                or _tg01_inside(Path.home(), evidence)
                or not _tg01_no_reparse(evidence)):
            return None
        return root
    except (KeyError, OSError, ValueError):
        return None


def _tg01_owned_case(root):
    run_root = _tg01_run_root()
    return bool(run_root and Path(root).absolute() != run_root
                and _tg01_inside(root, run_root)
                and re.fullmatch(r"case-[0-9a-f]{32}", Path(root).name)
                and Path(root).is_dir() and _tg01_no_reparse(root))


def _tg01_native_root(root, marker, root_env, marker_env):
    try:
        expected = Path(os.environ[root_env]).absolute()
        marker_value = os.environ[marker_env]
        native_marker = expected / ".zd-tg01-native-owned"
        if root_env == "ZD_FO_NATIVE_CROSS_ROOT":
            parent = Path(os.environ["ZD_FO_NATIVE_CROSS_ROOT_PARENT"]).absolute()
            in_scope = (expected.parent == parent
                        and not _tg01_inside(parent, REPOSITORY_ROOT)
                        and not _tg01_inside(REPOSITORY_ROOT, parent)
                        and not _tg01_inside(parent, Path.home())
                        and not _tg01_inside(Path.home(), parent)
                        and _tg01_no_reparse(parent))
        else:
            in_scope = _tg01_inside(expected, Path(os.environ["ZD_FO_TEST_ROOT"]))
        return bool(_tg01_run_root() and Path(root).absolute() == expected
                    and in_scope
                    and TG01_MARKER.fullmatch(marker_value) and marker == marker_value
                    and expected.is_dir() and native_marker.is_file()
                    and not native_marker.is_symlink()
                    and native_marker.read_text(encoding="ascii") == marker_value
                    and _tg01_no_reparse(expected))
    except (KeyError, OSError, ValueError):
        return False


def _tg01_source_map_ok():
    try:
        source_root = Path(os.environ["ZD_TG01_NATIVE_SOURCE_ROOT"]).absolute()
        source_map = json.loads(os.environ["ZD_TG01_NATIVE_SOURCE_SHA256_JSON"])
        identity = json.loads(os.environ["ZD_TG01_PRODUCT_IDENTITY_JSON"])
        if identity != TG01_FROZEN_PRODUCT_IDENTITY:
            return False
        if source_map not in (TG01_CANDIDATE_SOURCE_HASHES, TG01_FORMAL_SOURCE_HASHES):
            return False
        if _normalized(source_root) != _normalized(REPOSITORY_ROOT):
            return False
        return all(_sha256(source_root / Path(*rel.split("/"))) == digest
                   for rel, digest in source_map.items())
    except (KeyError, OSError, ValueError, TypeError, json.JSONDecodeError):
        return False


def _tg01_kwargs_ok(kwargs, timeout):
    return (_normalized(kwargs.get("cwd", "")) == _normalized(REPOSITORY_ROOT)
            and _safe_kwargs(kwargs, timeout=timeout, env_delta=None)
            and kwargs.get("shell", False) is False
            and kwargs.get("encoding", "utf-8") == "utf-8")


def _tg01_runtime_identity_ok(command):
    try:
        return (_normalized(command[0]) == _normalized(TG01_EXPECTED_PYTHON)
                and _normalized(sys.executable) == _normalized(TG01_EXPECTED_PYTHON)
                and _normalized(os.environ.get("ZD_PRODUCT_REPO", ""))
                == _normalized(TG01_PRODUCT_ROOT))
    except (IndexError, OSError, TypeError):
        return False


def _tg01_child_allowed(command, kwargs):
    if not isinstance(command, (list, tuple)) or len(command) < 2:
        return False
    name = Path(str(command[1])).name
    if name not in TG01_HELPER_HASHES:
        return False
    helper = CHILD_ROOT / name
    if (not _tg01_runtime_identity_ok(command)
            or _normalized(command[1]) != _normalized(helper)
            or _sha256(helper) != TG01_HELPER_HASHES[name]):
        return False
    args = [str(item) for item in command[2:]]

    if name == "file_org_latch_child.py":
        if len(args) != 6 or not _tg01_kwargs_ok(kwargs, 15):
            return False
        if args[0] != "--root" or args[2] != "--marker" or args[4] != "--profile-id":
            return False
        return (_tg01_owned_case(args[1])
                and args[3] == os.environ.get("ZD_FO_TEST_MARKER")
                and TG01_PROFILE.fullmatch(args[5]) is not None)

    if name == "file_org_sidecar_crash_child.py":
        if not _tg01_kwargs_ok(kwargs, 20):
            return False
        if len(args) not in (10, 12) or args[:2] != ["--root", args[1]]:
            return False
        if (args[2] != "--marker" or args[3] != os.environ.get("ZD_FO_TEST_MARKER")
                or args[4] != "--profile-id" or not TG01_PROFILE.fullmatch(args[5])
                or args[6] != "--plan-id" or not TG01_PLAN.fullmatch(args[7])
                or args[8] != "--scenario" or not _tg01_owned_case(args[1])):
            return False
        if args[9] == "claim_precommit":
            return (len(args) == 12 and args[10] == "--ticket-hash"
                    and re.fullmatch(r"[0-9a-f]{64}", args[11]) is not None)
        return args[9] == "preserve_unknown" and len(args) == 10

    if not _tg01_kwargs_ok(kwargs, 40 if name == "file_org_native_crash_child.py" else 15):
        return False
    if not _tg01_source_map_ok():
        return False

    if name == "file_org_native_crash_child.py":
        if args == ["--import-smoke"]:
            return _tg01_kwargs_ok(kwargs, 40) and _tg01_source_map_ok()
        if len(args) not in (8, 12) or args[0] != "--scenario":
            return False
        scenario = args[1]
        try:
            root_i, marker_i, case_i = args.index("--root"), args.index("--marker"), args.index("--case-name")
            root, marker, case = args[root_i + 1], args[marker_i + 1], args[case_i + 1]
        except (ValueError, IndexError):
            return False
        if (scenario not in TG01_SCENARIOS or not TG01_MARKER.fullmatch(marker)
                or not re.fullmatch(r"crash-[0-9a-f]{32}", case)
                or not _tg01_native_root(root, marker, "ZD_FO_NATIVE_ROOT", "ZD_FO_NATIVE_MARKER")):
            return False
        if scenario in TG01_CROSS_SCENARIOS:
            if len(args) != 12 or args[-4:-2] != ["--cross-root", args[-3]] or args[-2] != "--cross-marker":
                return False
            cross_root, cross_marker = args[-3], args[-1]
            if not _tg01_native_root(cross_root, cross_marker,
                                     "ZD_FO_NATIVE_CROSS_ROOT", "ZD_FO_NATIVE_CROSS_MARKER"):
                return False
            try:
                return Path(root).stat().st_dev != Path(cross_root).stat().st_dev
            except OSError:
                return False
        return len(args) == 8

    if len(args) != 8 or args[0] != "--root" or args[2] != "--marker" or args[4] != "--case-name" or args[6] != "--placement":
        return False
    root, marker, case, placement = args[1], args[3], args[5], args[7]
    return (placement in TG01_PLACEMENTS
            and re.fullmatch(r"junction-" + re.escape(placement) + r"-[0-9a-f]{32}", case) is not None
            and _tg01_native_root(root, marker, "ZD_FO_NATIVE_ROOT", "ZD_FO_NATIVE_MARKER"))


def _safe_child(command, kwargs) -> bool:
    """Match a small command allowlist by executable, path/hash, args, cwd and env."""
    if not isinstance(command, (list, tuple)) or not command:
        return False
    if len(command) >= 2 and Path(str(command[1])).name in TG01_HELPER_HASHES:
        return _tg01_child_allowed(command, kwargs)
    if _normalized(command[0]) != _normalized(sys.executable):
        return False

    # Direct product-entry bootstrap probe: imports the real module graph, then
    # intentionally exits at argparse without creating a Qt application/window.
    main_script = APP_ROOT / "main.py"
    if (len(command) == 4 and command[1] == "-B"
            and _normalized(command[2]) == _normalized(main_script)
            and _sha256(main_script) == FINAL_BATCH01_MAIN_SHA256
            and command[3] == "--batch01-import-probe"):
        return (
            _normalized(kwargs.get("cwd", "")) == _normalized(REPOSITORY_ROOT)
            and _safe_kwargs(kwargs, timeout=15, env_delta={"PYTHONPATH": None})
        )

    # Exact synthetic migration invocation through a private ConPTY helper.
    migration_helper = CHILD_ROOT / "final_batch01_migration_conpty.py"
    if (len(command) == 5 and _normalized(command[1]) == _normalized(migration_helper)
            and _sha256(migration_helper) == HELPER_HASHES["final_batch01_migration_conpty.py"]):
        try:
            source = Path(str(command[2]))
            local_app_data = Path(str(command[3]))
            temp_root = Path(tempfile.gettempdir()).resolve(strict=True)
            source_root = source.parent.resolve(strict=True)
            local_root = local_app_data.parent.resolve(strict=True)
            marker = source_root / ".final-batch01-cli-source-marker"
            for candidate in (source, local_app_data, source_root):
                current = candidate
                while True:
                    info = current.lstat()
                    if current.is_symlink() or getattr(info, "st_file_attributes", 0) & 0x400:
                        return False
                    if current == temp_root or current.parent == current:
                        break
                    current = current.parent
            return (
                source_root == local_root and source_root.parent == temp_root
                and source_root.name.startswith("b01-")
                and source.name == "selected-v1" and local_app_data.name == "local-app-data"
                and marker.is_file() and marker.read_text(encoding="ascii") == str(command[4])
                and len(str(command[4])) == 48
                and _normalized(kwargs.get("cwd", "")) == _normalized(REPOSITORY_ROOT)
                and _safe_kwargs(kwargs, timeout=50, env_delta=None)
            )
        except (OSError, ValueError):
            return False

    # Reviewed bounded inline import check. Any code or argument change fails closed.
    if (len(command) == 3 and command[1] == "-c"
            and hashlib.sha256(str(command[2]).encode("utf-8")).hexdigest() == PLAN_IMPORT_CODE_SHA256):
        return (
            _normalized(kwargs.get("cwd", "")) == _normalized(APP_ROOT)
            and _safe_kwargs(kwargs, timeout=15, env_delta={
                "PYTHONUTF8": None,
                "PYTHONPATH": str(APP_ROOT),
            })
        )

    # Reviewed V09 process-crash fixture; only a random test-owned temp root,
    # its secret marker and one enumerated crash point are passed to the worker.
    if (len(command) == 7 and command[1] == "-c"
            and hashlib.sha256(str(command[2]).encode("utf-8")).hexdigest() == V09_CRASH_WORKER_SHA256
            and command[6] in {"before_link", "post_link", "after_result"}
            and _normalized(kwargs.get("cwd", "")) == _normalized(V09_ROOT)
            and _safe_kwargs(kwargs, timeout=10, env_delta=None)):
        try:
            root = Path(str(command[3])).resolve(strict=True)
            expected_parent = Path(tempfile.gettempdir()).resolve(strict=True)
            marker = root / ".zhangdeng-v04-disposable-marker"
            return (
                root.parent == expected_parent
                and root.name.startswith("zhangdeng-v2-v04-disposable-")
                and marker.is_file()
                and marker.read_text(encoding="ascii") == str(command[4])
                and len(str(command[4])) == 48
                and len(str(command[5])) == 32
            )
        except (OSError, ValueError):
            return False

    # V09 probe accepts no CLI path, creates only its own random temporary root,
    # and is pinned by both its trusted absolute path and checked-in source hash.
    probe = V09_ROOT / "tools" / "windows_ntfs_probe_v05.py"
    if (len(command) == 2 and _normalized(command[1]) == _normalized(probe)
            and _sha256(probe) == V09_NTFS_PROBE_SHA256):
        return _safe_kwargs(kwargs, timeout=15, env_delta=None)

    # Reviewed V2 helper scripts; only these exact source blobs and documented
    # flag tuples may be run. The child inherits the selected isolated test roots.
    if len(command) >= 2:
        # The PFD lock child has one explicitly approved interpreter form:
        # [the exact current interpreter, "-B", the pinned helper, 4 fixed args].
        # No other interpreter options or helper may use this form.
        pfd_no_bytecode_form = (
            len(command) >= 3 and command[0] == sys.executable and command[1] == "-B"
        )
        script_index = 2 if pfd_no_bytecode_form else 1
        if script_index >= len(command):
            return False
        script = Path(str(command[script_index]))
        for name, digest in HELPER_HASHES.items():
            trusted = CHILD_ROOT / name
            if _normalized(script) != _normalized(trusted) or _sha256(trusted) != digest:
                continue
            if (name == "pfd_startup_lock_child.py") != pfd_no_bytecode_form:
                return False
            extra = tuple(str(x) for x in command[script_index + 1:])
            if name == "non_file_mode_import.py" and extra not in _NON_FILE_ARGS:
                return False
            if name == "pfd_startup_lock_child.py":
                if len(extra) != 4:
                    return False
                app_root, src_root, local_app_data, marker_token = extra
                if (_normalized(app_root) != _normalized(APP_ROOT)
                        or _normalized(src_root) != _normalized(REPOSITORY_ROOT / "src")
                        or not re.fullmatch(r"[0-9a-f]{48}", marker_token)):
                    return False
                try:
                    temp_root = Path(tempfile.gettempdir()).resolve(strict=True)
                    local_root = Path(local_app_data)
                    resolved_local = local_root.resolve(strict=True)
                    if (local_root.name != "LocalAppData" or not resolved_local.is_dir()
                            or not resolved_local.is_relative_to(temp_root)):
                        return False
                    current = local_root
                    while True:
                        info = current.lstat()
                        if current.is_symlink() or getattr(info, "st_file_attributes", 0) & 0x400:
                            return False
                        if current == temp_root:
                            break
                        if current.parent == current:
                            return False
                        current = current.parent
                    marker = resolved_local.parent / ".pfd-startup-lock-owned"
                    marker_info = marker.lstat()
                    if (marker.is_symlink() or getattr(marker_info, "st_file_attributes", 0) & 0x400
                            or not marker.is_file()
                            or marker.read_text(encoding="ascii") != marker_token):
                        return False
                except (OSError, ValueError):
                    return False
                return (
                    _normalized(kwargs.get("cwd", "")) == _normalized(REPOSITORY_ROOT)
                    and _safe_kwargs(kwargs, timeout=30, env_delta={
                        "QT_QPA_PLATFORM": "offscreen",
                        "QT_QUICK_BACKEND": "software",
                        "PYTHONUTF8": "0",
                        "PYTHONIOENCODING": "utf-8",
                    })
                )
            if name == "product_realuse04_reopen.py":
                if len(extra) != 1:
                    return False
                try:
                    raw_root = Path(extra[0])
                    for part in (raw_root, *raw_root.parents):
                        info = part.lstat()
                        if part.is_symlink() or getattr(info, "st_file_attributes", 0) & 0x400:
                            return False
                    test_root = raw_root.resolve(strict=True)
                    temp_root = Path(tempfile.gettempdir()).resolve(strict=True)
                    evidence_root = REPOSITORY_ROOT / "v2" / "tools" / "evidence"
                    system_temp = test_root.is_relative_to(temp_root)
                    repository_temp = (
                        test_root.name == "product-realuse04-localappdata"
                        and test_root.parent.parent == evidence_root
                        and test_root.parent.name.startswith("product-realuse04-")
                    )
                    if (not test_root.is_dir() or test_root.name != "product-realuse04-localappdata"
                            or not (system_temp or repository_temp)):
                        return False
                except (OSError, ValueError):
                    return False
            elif name != "non_file_mode_import.py" and extra:
                return False
            expected = {
                "QT_QPA_PLATFORM": "offscreen",
                "QT_QUICK_BACKEND": "software",
                "PYTHONUTF8": "0",
                "PYTHONIOENCODING": "utf-8",
            }
            return (
                _normalized(kwargs.get("cwd", "")) == _normalized(REPOSITORY_ROOT)
                and _safe_kwargs(kwargs, timeout=30, env_delta=expected)
            )
    return False


def _reviewed_run_ticket(command, kwargs):
    """Authorize only an exact reviewed subprocess.run shape and timeout."""
    if not _safe_child(command, kwargs):
        return None
    popen_kwargs = {
        key: kwargs[key]
        for key in ("cwd", "env", "shell", "text", "encoding")
        if key in kwargs
    }
    if kwargs.get("capture_output") is True:
        popen_kwargs["stdout"] = subprocess.PIPE
        popen_kwargs["stderr"] = subprocess.PIPE
    return {
        "command": tuple(str(value) for value in command),
        "popen_kwargs": popen_kwargs,
        "consumed": False,
    }


def _safe_popen_from_run(command, kwargs, ticket):
    """Consume one exact Popen call created by an already reviewed run call."""
    if not isinstance(ticket, dict) or ticket.get("consumed"):
        return False
    if tuple(str(value) for value in command) != ticket.get("command"):
        return False
    if kwargs != ticket.get("popen_kwargs"):
        return False
    ticket["consumed"] = True
    return True


def _reviewed_realuse05_window_popen(command, kwargs):
    """Permit only two pinned harmless HWND fixtures from the reviewed Python runtimes."""
    if os.name != "nt" or not isinstance(command, (list, tuple)) or len(command) != 4:
        return False
    if tuple(command[2:]) not in {("--window-fixture", "A"), ("--window-fixture", "B")}:
        return False
    helper = CHILD_ROOT / "product_realuse05_window.py"
    if (_normalized(command[1]) != _normalized(helper)
            or _sha256(helper) != HELPER_HASHES["product_realuse05_window.py"]):
        return False
    approved_executables = {
        _normalized(sys.executable),
        _normalized(Path(sys.executable).with_name("pythonw.exe")),
    }
    return (
        _normalized(command[0]) in approved_executables
        and kwargs == {
            "cwd": str(APP_ROOT), "shell": False, "creationflags": 0x08000000,
            "stdout": subprocess.PIPE, "stderr": subprocess.PIPE,
        }
    )
def pytest_configure(config):
    if str(os.environ.get("QT_QPA_PLATFORM", "")).casefold() != "offscreen":
        raise pytest.UsageError(
            "Set QT_QPA_PLATFORM=offscreen before collecting the reviewed test whitelist."
        )
    # Importing tkinter is safe; creating a native Tk/Toplevel window is not.
    try:
        import tkinter
        original_tk = tkinter.Tk
        original_toplevel = tkinter.Toplevel

        class BlockedTk(original_tk):
            def __init__(self, *_args, **_kwargs):
                raise RuntimeError("KNOWLEDGE-CORE02-FIX01 guard blocked tkinter.Tk visible window")

        class BlockedToplevel(original_toplevel):
            def __init__(self, *_args, **_kwargs):
                raise RuntimeError("KNOWLEDGE-CORE02-FIX01 guard blocked tkinter.Toplevel visible window")

        tkinter.Tk = BlockedTk
        tkinter.Toplevel = BlockedToplevel
        try:
            import _tkinter
            _tkinter.create = _blocked("_tkinter native window")
        except ImportError:
            pass
    except ImportError:
        pass

    if os.name == "nt" and hasattr(sys, "getwindowsversion"):
        import platform
        windows_version = sys.getwindowsversion()

        def native_windows_version():
            release = f"{windows_version.major}.{windows_version.minor}"
            version = f"{windows_version.major}.{windows_version.minor}.{windows_version.build}"
            return release, version, "", ""

        platform.win32_ver = native_windows_version

    import webbrowser
    webbrowser.open = _blocked("web browser launch")
    os.system = _blocked("operating-system shell")
    os.popen = _blocked("operating-system shell pipe")
    if hasattr(os, "startfile"):
        os.startfile = _blocked("file association / program launch")

    import socket
    socket.create_connection = _blocked("network connection")
    original_socket = socket.socket

    class GuardedSocket(original_socket):
        def connect(self, *_args, **_kwargs):
            raise RuntimeError("KNOWLEDGE-CORE02-FIX01 guard blocked network socket connect")

        def connect_ex(self, *_args, **_kwargs):
            raise RuntimeError("KNOWLEDGE-CORE02-FIX01 guard blocked network socket connect")

    socket.socket = GuardedSocket
    original_run = subprocess.run
    original_popen = subprocess.Popen
    run_authorization = threading.local()

    class GuardedPopen(original_popen):
        def __init__(self, args, *positional, **kwargs):
            if positional or not (
                _safe_popen_from_run(args, kwargs, getattr(run_authorization, "ticket", None))
                or _reviewed_realuse05_window_popen(args, kwargs)
            ):
                raise RuntimeError("KNOWLEDGE-CORE02-FIX01 guard blocked an unreviewed child process")
            child_kwargs = dict(kwargs)
            if child_kwargs.get("env") is None:
                child_kwargs["env"] = dict(os.environ)
            child_env = dict(child_kwargs["env"])
            trusted_helpers = ({_normalized(CHILD_ROOT / name) for name in HELPER_HASHES}
                               | {_normalized(CHILD_ROOT / name) for name in TG01_HELPER_HASHES})
            if (isinstance(args, (list, tuple)) and len(args) >= 2
                    and _normalized(args[1]) in trusted_helpers):
                pyside_paths = [item for item in sys.path if (Path(item) / "PySide6").is_dir()]
                if pyside_paths:
                    inherited = str(child_env.get("PYTHONPATH", ""))
                    child_env["PYTHONPATH"] = os.pathsep.join(
                        ([inherited] if inherited else []) + pyside_paths
                    )
            child_kwargs["env"] = child_env
            super().__init__(args, *positional, **child_kwargs)

    def guarded_run(*popenargs, **kwargs):
        if len(popenargs) != 1 or getattr(run_authorization, "ticket", None) is not None:
            raise RuntimeError("KNOWLEDGE-CORE02-FIX01 guard blocked an unreviewed child process")
        ticket = _reviewed_run_ticket(popenargs[0], kwargs)
        if ticket is None:
            raise RuntimeError("KNOWLEDGE-CORE02-FIX01 guard blocked an unreviewed child process")
        run_authorization.ticket = ticket
        try:
            result = original_run(*popenargs, **kwargs)
        finally:
            run_authorization.ticket = None
        if not ticket["consumed"]:
            raise RuntimeError("KNOWLEDGE-CORE02-FIX01 guard blocked an unverified run process")
        return result

    subprocess.Popen = GuardedPopen
    subprocess.run = guarded_run
