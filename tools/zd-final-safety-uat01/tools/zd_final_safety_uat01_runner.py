from __future__ import annotations

import ctypes
import hashlib
import json
import os
import platform
import re
import sys
import tempfile
import uuid
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
from io import StringIO
from pathlib import Path, PurePosixPath


PRODUCT_SOURCE_SHA = "f74aa2d29d97f8334e9f199aed30787d4922ccf6"
EXPECTED_TOOL_VERSION = "1.0.0"
EXPECTED_ACCOUNT = "zhangdeng-uat"
TEST_CLASS = "FileSkillsTests"
TEST_NAMES = (
    "test_rename_rules_preserve_extensions_and_preview_matches_result",
    "test_duplicate_confirmed_request_is_rejected_and_written_once",
    "test_concurrent_repeated_request_claims_only_once",
    "test_partial_failure_records_each_item_and_stops_after_permission_revoke",
    "test_recovery_requires_inspection_and_fresh_confirmation",
    "test_permission_revoke_waits_until_current_file_operation_finishes",
    "test_cross_service_revocation_timeout_does_not_claim_success",
)
MANIFEST_NAME = "BUNDLE-SHA256SUMS.txt"
METADATA_NAME = "BUILD-METADATA.json"
REPARSE_ATTRIBUTE = 0x0400
DRIVE_FIXED = 3


class PreflightBlocked(RuntimeError):
    pass


def policy_blockers(
    *, account_matches: bool, elevated: bool, app_container: bool,
    administrator_sid_present: bool, integrity_rid: int, pointer_bits: int,
) -> list[str]:
    issues = []
    if not account_matches:
        issues.append("wrong_account")
    if elevated:
        issues.append("elevated_token")
    if app_container:
        issues.append("app_container")
    if administrator_sid_present:
        issues.append("administrator_membership")
    if not (0x2000 <= integrity_rid < 0x3000):
        issues.append("not_medium_integrity")
    if pointer_bits != 64:
        issues.append("not_64_bit_process")
    return issues


def paths_overlap(left: str, right: str) -> bool:
    import ntpath

    a = ntpath.normcase(ntpath.abspath(left)).rstrip("\\/")
    b = ntpath.normcase(ntpath.abspath(right)).rstrip("\\/")
    try:
        common = ntpath.commonpath((a, b)).rstrip("\\/")
    except ValueError:
        return False
    return common == a or common == b


def _windows_apis():
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    kernel32.GetFileAttributesW.argtypes = (wintypes.LPCWSTR,)
    kernel32.GetFileAttributesW.restype = wintypes.DWORD
    kernel32.GetDriveTypeW.argtypes = (wintypes.LPCWSTR,)
    kernel32.GetDriveTypeW.restype = wintypes.UINT
    kernel32.GetVolumePathNameW.argtypes = (wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD)
    kernel32.GetVolumePathNameW.restype = wintypes.BOOL
    kernel32.GetVolumeInformationW.argtypes = (
        wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD),
        ctypes.POINTER(wintypes.DWORD), ctypes.POINTER(wintypes.DWORD), wintypes.LPWSTR,
        wintypes.DWORD,
    )
    kernel32.GetVolumeInformationW.restype = wintypes.BOOL
    kernel32.LocalFree.argtypes = (ctypes.c_void_p,)
    kernel32.LocalFree.restype = ctypes.c_void_p
    kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
    kernel32.CloseHandle.restype = wintypes.BOOL
    advapi32.OpenProcessToken.argtypes = (wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE))
    advapi32.OpenProcessToken.restype = wintypes.BOOL
    advapi32.GetTokenInformation.argtypes = (
        wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD),
    )
    advapi32.GetTokenInformation.restype = wintypes.BOOL
    advapi32.CreateWellKnownSid.argtypes = (ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(wintypes.DWORD))
    advapi32.CreateWellKnownSid.restype = wintypes.BOOL
    advapi32.EqualSid.argtypes = (ctypes.c_void_p, ctypes.c_void_p)
    advapi32.EqualSid.restype = wintypes.BOOL
    advapi32.GetSidSubAuthorityCount.argtypes = (ctypes.c_void_p,)
    advapi32.GetSidSubAuthorityCount.restype = ctypes.POINTER(ctypes.c_ubyte)
    advapi32.GetSidSubAuthority.argtypes = (ctypes.c_void_p, wintypes.DWORD)
    advapi32.GetSidSubAuthority.restype = ctypes.POINTER(wintypes.DWORD)
    advapi32.ConvertSidToStringSidW.argtypes = (ctypes.c_void_p, ctypes.POINTER(wintypes.LPWSTR))
    advapi32.ConvertSidToStringSidW.restype = wintypes.BOOL
    advapi32.GetUserNameW.argtypes = (wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD))
    advapi32.GetUserNameW.restype = wintypes.BOOL
    advapi32.GetNamedSecurityInfoW.argtypes = (
        wintypes.LPWSTR, ctypes.c_int, wintypes.DWORD,
        ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(ctypes.c_void_p),
        ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(ctypes.c_void_p),
        ctypes.POINTER(ctypes.c_void_p),
    )
    advapi32.GetNamedSecurityInfoW.restype = wintypes.DWORD
    return kernel32, advapi32


def _token_info(advapi32, token, information_class: int):
    from ctypes import wintypes

    size = wintypes.DWORD()
    ctypes.set_last_error(0)
    advapi32.GetTokenInformation(token, information_class, None, 0, ctypes.byref(size))
    if size.value <= 0:
        raise ctypes.WinError(ctypes.get_last_error())
    buffer = ctypes.create_string_buffer(size.value)
    if not advapi32.GetTokenInformation(token, information_class, buffer, size.value, ctypes.byref(size)):
        raise ctypes.WinError(ctypes.get_last_error())
    return buffer


def _sid_text(advapi32, sid) -> str:
    from ctypes import wintypes

    value = wintypes.LPWSTR()
    if not advapi32.ConvertSidToStringSidW(sid, ctypes.byref(value)):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return value.value or ""
    finally:
        ctypes.WinDLL("kernel32", use_last_error=True).LocalFree(ctypes.cast(value, ctypes.c_void_p))


def read_token_evidence() -> dict:
    from ctypes import wintypes

    kernel32, advapi32 = _windows_apis()
    token = wintypes.HANDLE()
    if not advapi32.OpenProcessToken(kernel32.GetCurrentProcess(), 0x0008, ctypes.byref(token)):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        elevation = _token_info(advapi32, token, 20)
        app_container = _token_info(advapi32, token, 29)
        user_info = _token_info(advapi32, token, 1)
        user_sid = ctypes.c_void_p.from_buffer(user_info).value
        name_buffer = ctypes.create_unicode_buffer(256)
        name_len = wintypes.DWORD(len(name_buffer))
        if not advapi32.GetUserNameW(name_buffer, ctypes.byref(name_len)):
            raise ctypes.WinError(ctypes.get_last_error())
        account_matches = name_buffer.value.casefold() == EXPECTED_ACCOUNT

        admin_sid_buffer = ctypes.create_string_buffer(68)
        admin_sid_size = wintypes.DWORD(len(admin_sid_buffer))
        if not advapi32.CreateWellKnownSid(26, None, admin_sid_buffer, ctypes.byref(admin_sid_size)):
            raise ctypes.WinError(ctypes.get_last_error())
        groups_buffer = _token_info(advapi32, token, 2)

        class SidAndAttributes(ctypes.Structure):
            _fields_ = [("sid", ctypes.c_void_p), ("attributes", wintypes.DWORD)]

        class TokenGroupsHead(ctypes.Structure):
            _fields_ = [("group_count", wintypes.DWORD), ("groups", SidAndAttributes * 1)]

        group_count = TokenGroupsHead.from_buffer(groups_buffer).group_count
        group_offset = TokenGroupsHead.groups.offset
        groups = (SidAndAttributes * group_count).from_buffer(groups_buffer, group_offset)
        admin_sid_present = any(
            bool(advapi32.EqualSid(group.sid, ctypes.cast(admin_sid_buffer, ctypes.c_void_p)))
            for group in groups
        )

        integrity_buffer = _token_info(advapi32, token, 25)
        integrity_sid = SidAndAttributes.from_buffer(integrity_buffer).sid
        count_ptr = advapi32.GetSidSubAuthorityCount(integrity_sid)
        if not count_ptr or count_ptr.contents.value == 0:
            raise RuntimeError("integrity_sid_invalid")
        integrity_rid = int(advapi32.GetSidSubAuthority(integrity_sid, count_ptr.contents.value - 1).contents.value)
        blocker_codes = policy_blockers(
            account_matches=account_matches,
            elevated=bool(wintypes.DWORD.from_buffer(elevation).value),
            app_container=bool(wintypes.BOOL.from_buffer(app_container).value),
            administrator_sid_present=admin_sid_present,
            integrity_rid=integrity_rid,
            pointer_bits=ctypes.sizeof(ctypes.c_void_p) * 8,
        )
        return {
            "account_matches_target": account_matches,
            "is_elevated": bool(wintypes.DWORD.from_buffer(elevation).value),
            "is_app_container": bool(wintypes.BOOL.from_buffer(app_container).value),
            "administrator_sid_present": admin_sid_present,
            "integrity_rid": integrity_rid,
            "pointer_bits": ctypes.sizeof(ctypes.c_void_p) * 8,
            "blocker_codes": blocker_codes,
            "user_sid": _sid_text(advapi32, user_sid),
        }
    finally:
        kernel32.CloseHandle(token)


def _component_paths(path: str) -> list[str]:
    import ntpath

    absolute = ntpath.abspath(path)
    drive, tail = ntpath.splitdrive(absolute)
    if not drive or not tail.startswith("\\") or absolute.startswith("\\\\"):
        raise PreflightBlocked("temp_path_not_local_drive")
    parts = [drive + "\\"]
    current = drive + "\\"
    for part in [p for p in tail.split("\\") if p]:
        current = ntpath.join(current, part)
        parts.append(current)
    return parts


def assert_no_reparse_components(path: str) -> None:
    kernel32, _ = _windows_apis()
    invalid = 0xFFFFFFFF
    for component in _component_paths(path):
        attributes = int(kernel32.GetFileAttributesW(component))
        if attributes == invalid:
            raise PreflightBlocked("temp_path_component_unavailable")
        if attributes & REPARSE_ATTRIBUTE:
            raise PreflightBlocked("temp_path_contains_reparse_point")


def volume_evidence(path: str) -> dict:
    from ctypes import wintypes

    kernel32, _ = _windows_apis()
    volume_root = ctypes.create_unicode_buffer(32768)
    if not kernel32.GetVolumePathNameW(path, volume_root, len(volume_root)):
        raise PreflightBlocked("temp_volume_unavailable")
    drive_type = int(kernel32.GetDriveTypeW(volume_root.value))
    fs_name = ctypes.create_unicode_buffer(64)
    serial = wintypes.DWORD()
    max_component = wintypes.DWORD()
    flags = wintypes.DWORD()
    if not kernel32.GetVolumeInformationW(
        volume_root.value, None, 0, ctypes.byref(serial), ctypes.byref(max_component),
        ctypes.byref(flags), fs_name, len(fs_name),
    ):
        raise PreflightBlocked("temp_volume_metadata_unavailable")
    return {"drive_type": drive_type, "filesystem": fs_name.value.upper()}


def assert_owned_by_current_user(path: str, expected_sid: str) -> None:
    from ctypes import wintypes

    _, advapi32 = _windows_apis()
    owner = ctypes.c_void_p()
    group = ctypes.c_void_p()
    dacl = ctypes.c_void_p()
    sacl = ctypes.c_void_p()
    descriptor = ctypes.c_void_p()
    # SE_FILE_OBJECT=1, OWNER_SECURITY_INFORMATION=1.
    result = int(advapi32.GetNamedSecurityInfoW(
        str(path), 1, 1, ctypes.byref(owner), ctypes.byref(group), ctypes.byref(dacl),
        ctypes.byref(sacl), ctypes.byref(descriptor),
    ))
    if result != 0:
        raise PreflightBlocked("isolated_directory_owner_unavailable")
    try:
        if _sid_text(advapi32, owner) != expected_sid:
            raise PreflightBlocked("isolated_directory_not_owned_by_current_user")
    finally:
        kernel32, _ = _windows_apis()
        if descriptor:
            kernel32.LocalFree(descriptor)


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def parse_bundle_manifest(raw_lines: list[str]) -> dict[str, str]:
    declared: dict[str, str] = {}
    for line in raw_lines:
        if not line.strip():
            continue
        match = re.fullmatch(r"([0-9a-f]{64})  ([^\r\n]+)", line)
        if not match:
            raise PreflightBlocked("bundle_manifest_syntax_invalid")
        digest, relative = match.groups()
        posix = PurePosixPath(relative)
        raw_parts = relative.split("/")
        if (
            not relative or posix.is_absolute() or ".." in raw_parts or "." in raw_parts
            or "" in raw_parts or "\\" in relative or ":" in relative or "\x00" in relative
            or relative in declared
        ):
            raise PreflightBlocked("bundle_manifest_path_invalid")
        declared[relative] = digest
    if not declared:
        raise PreflightBlocked("bundle_manifest_empty")
    return declared


def verify_bundle() -> dict:
    if not getattr(sys, "frozen", False):
        raise PreflightBlocked("tester_must_be_frozen_executable")
    program_root = Path(sys.executable).resolve().parent
    metadata_path = program_root / METADATA_NAME
    manifest_path = program_root / MANIFEST_NAME
    try:
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise PreflightBlocked("build_metadata_invalid") from exc
    if metadata.get("product_source_sha") != PRODUCT_SOURCE_SHA:
        raise PreflightBlocked("product_source_sha_mismatch")
    if metadata.get("tool_version") != EXPECTED_TOOL_VERSION:
        raise PreflightBlocked("tool_version_mismatch")
    if not re.fullmatch(r"[0-9a-f]{40}", str(metadata.get("tool_source_sha", ""))):
        raise PreflightBlocked("tool_source_sha_invalid")
    try:
        raw_lines = manifest_path.read_text(encoding="ascii").splitlines()
    except Exception as exc:
        raise PreflightBlocked("bundle_manifest_unavailable") from exc
    declared = parse_bundle_manifest(raw_lines)
    actual: set[str] = set()
    for directory, dirnames, filenames in os.walk(program_root, followlinks=False):
        directory_path = Path(directory)
        for name in list(dirnames):
            full = directory_path / name
            if getattr(full.lstat(), "st_file_attributes", 0) & REPARSE_ATTRIBUTE:
                raise PreflightBlocked("tool_bundle_contains_reparse_point")
        for name in filenames:
            full = directory_path / name
            if getattr(full.lstat(), "st_file_attributes", 0) & REPARSE_ATTRIBUTE:
                raise PreflightBlocked("tool_bundle_contains_reparse_point")
            relative = full.relative_to(program_root).as_posix()
            if relative != MANIFEST_NAME:
                actual.add(relative)
    if actual != set(declared):
        raise PreflightBlocked("bundle_manifest_file_set_mismatch")
    for relative, expected in declared.items():
        if _file_sha256(program_root.joinpath(*PurePosixPath(relative).parts)) != expected:
            raise PreflightBlocked("bundle_file_hash_mismatch")
    if metadata.get("bundle_scope") != "seven isolated Windows native file-operation tests; no product EXE" :
        raise PreflightBlocked("bundle_scope_mismatch")
    return metadata


def _temp_base() -> str:
    import ntpath

    temp = os.environ.get("TEMP", "")
    tmp = os.environ.get("TMP", "")
    if not temp or not tmp:
        raise PreflightBlocked("temp_or_tmp_missing")
    if ntpath.normcase(ntpath.abspath(temp)) != ntpath.normcase(ntpath.abspath(tmp)):
        raise PreflightBlocked("temp_and_tmp_differ")
    candidate = ntpath.abspath(temp)
    if not os.path.isdir(candidate):
        raise PreflightBlocked("temp_directory_missing")
    assert_no_reparse_components(candidate)
    evidence = volume_evidence(candidate)
    if evidence["drive_type"] != DRIVE_FIXED or evidence["filesystem"] != "NTFS":
        raise PreflightBlocked("temp_volume_not_local_ntfs")
    return candidate


def _prepare_isolated_root(temp_base: str, old_local_app_data: str, user_sid: str) -> tuple[Path, dict]:
    import ntpath

    protected_data = ntpath.join(old_local_app_data, "SuperBrain")
    for _ in range(5):
        root = ntpath.join(temp_base, "Zhangdeng-Safety-UAT-" + uuid.uuid4().hex)
        if paths_overlap(root, protected_data):
            raise PreflightBlocked("isolation_path_overlaps_default_data")
        if os.path.lexists(root):
            continue
        try:
            os.mkdir(root)
            break
        except FileExistsError:
            continue
    else:
        raise PreflightBlocked("unique_test_directory_unavailable")
    assert_no_reparse_components(root)
    assert_owned_by_current_user(root, user_sid)
    root_path = Path(root)
    dirs = {name: root_path / name for name in ("Temp", "LocalAppData", "RoamingAppData", "Profile", "Logs")}
    for path in dirs.values():
        path.mkdir()
        assert_no_reparse_components(str(path))
        if paths_overlap(str(path), protected_data):
            raise PreflightBlocked("isolation_child_overlaps_default_data")
    return root_path, {key: str(value) for key, value in dirs.items()}


def _redact(text: str, roots: list[str]) -> str:
    result = text
    for value in sorted((v for v in roots if v), key=len, reverse=True):
        result = result.replace(value, "<ISOLATED>")
        result = result.replace(value.lower(), "<ISOLATED>")
    return result


class _ResultCollector:
    def __init__(self, observer):
        self.observer = observer
        self.collected: list[str] = []
        self.outcomes: dict[str, str] = {}
        self.exit_status = None

    def pytest_collection_finish(self, session):
        self.collected = [item.name for item in session.items]

    def pytest_runtest_logreport(self, report):
        name = report.nodeid.rsplit("::", 1)[-1]
        if name not in TEST_NAMES:
            return
        if report.when == "setup" and report.failed:
            self.outcomes[name] = "FAIL"
        elif report.when == "call":
            self.outcomes[name] = {"passed": "PASS", "failed": "FAIL", "skipped": "NOT-TESTED"}.get(report.outcome, "NOT-TESTED")
        elif report.when == "teardown" and report.failed:
            self.outcomes[name] = "FAIL"

    def pytest_runtest_logstart(self, nodeid, location):
        self.observer.set_current_test(nodeid.rsplit("::", 1)[-1])

    def pytest_runtest_logfinish(self, nodeid, location):
        self.observer.set_current_test(None)

    def pytest_sessionfinish(self, session, exitstatus):
        self.exit_status = int(exitstatus)


def _write_text(path: Path, content: str) -> None:
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(content)


def _run_seven(metadata: dict, root: Path, dirs: dict, token: dict, volume: dict) -> int:
    import importlib

    old_cwd = os.getcwd()
    keys = ("TEMP", "TMP", "TMPDIR", "LOCALAPPDATA", "APPDATA", "USERPROFILE", "HOME", "XDG_CONFIG_HOME", "XDG_CACHE_HOME", "PYTHONPATH", "PYTHONDONTWRITEBYTECODE", "PYTHONNOUSERSITE", "PYTEST_DISABLE_PLUGIN_AUTOLOAD", "PYTEST_ADDOPTS", "ZD_RENAME_DIAG_LOG")
    old_env = {key: os.environ.get(key) for key in keys}
    test_log = root / "Logs" / "pytest-output.txt"
    ntstatus_log = root / "Logs" / "ntstatus.jsonl"
    source_root = Path(getattr(sys, "_MEIPASS", "")) / "zd_source"
    source_dir = source_root / "src"
    test_file = source_root / "tests" / "test_v03b.py"
    if not source_dir.is_dir() or not test_file.is_file():
        raise PreflightBlocked("bundled_test_source_missing")
    local_paths = [dirs["Temp"], dirs["LocalAppData"], dirs["RoamingAppData"], dirs["Profile"], dirs["Logs"]]
    sanitized_roots = [
        str(root), str(Path(sys.executable).resolve().parent),
        *(old_env.get(key) or "" for key in ("TEMP", "TMP", "LOCALAPPDATA", "APPDATA", "USERPROFILE", "HOME")),
    ]
    output = StringIO()
    result_rows = [{"test": name, "status": "NOT-TESTED"} for name in TEST_NAMES]
    collector = None
    observer = None
    final = "BLOCKED"
    error_code = None
    try:
        os.environ["TEMP"] = dirs["Temp"]
        os.environ["TMP"] = dirs["Temp"]
        os.environ["TMPDIR"] = dirs["Temp"]
        os.environ["LOCALAPPDATA"] = dirs["LocalAppData"]
        os.environ["APPDATA"] = dirs["RoamingAppData"]
        os.environ["USERPROFILE"] = dirs["Profile"]
        os.environ["HOME"] = dirs["Profile"]
        os.environ["XDG_CONFIG_HOME"] = dirs["Profile"]
        os.environ["XDG_CACHE_HOME"] = dirs["Profile"]
        os.environ["PYTHONPATH"] = str(source_dir)
        os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
        os.environ["PYTHONNOUSERSITE"] = "1"
        os.environ["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
        os.environ.pop("PYTEST_ADDOPTS", None)
        os.environ["ZD_RENAME_DIAG_LOG"] = str(ntstatus_log)
        os.chdir(root)
        tempfile.tempdir = None
        if os.path.normcase(os.path.abspath(tempfile.gettempdir())) != os.path.normcase(os.path.abspath(dirs["Temp"])):
            raise PreflightBlocked("python_tempdir_not_isolated")
        for path in local_paths:
            if not paths_overlap(path, str(root)):
                raise PreflightBlocked("isolated_environment_path_escape")
        if paths_overlap(str(root), os.path.join(old_env.get("LOCALAPPDATA") or "", "SuperBrain")):
            raise PreflightBlocked("isolation_path_overlaps_default_data")
        sys.path.insert(0, str(source_dir))
        sys.path.insert(0, str(source_root))
        pytest = importlib.import_module("pytest")
        observer = importlib.import_module("zd_final_safety_uat01_ntstatus")
        collector = _ResultCollector(observer)
        observer.install_observer(str(ntstatus_log))
        ids = [f"{test_file}::{TEST_CLASS}::{name}" for name in TEST_NAMES]
        args = ["-q", "-ra", "-p", "no:cacheprovider", "--rootdir", str(root), *ids]
        with redirect_stdout(output), redirect_stderr(output):
            exit_code = int(pytest.main(args, plugins=[collector]))
        if collector.collected != list(TEST_NAMES):
            error_code = "test_collection_mismatch"
        elif collector.exit_status not in (0, 1, 2, 3, 4, 5):
            error_code = "pytest_exit_status_invalid"
        elif observer.logging_error() is not None:
            error_code = "ntstatus_logging_failed"
        else:
            for index, name in enumerate(TEST_NAMES):
                result_rows[index]["status"] = collector.outcomes.get(name, "NOT-TESTED")
            statuses = [row["status"] for row in result_rows]
            if exit_code == 0 and statuses == ["PASS"] * len(TEST_NAMES):
                final = "PASS"
            elif "FAIL" in statuses or exit_code not in (0,):
                final = "FAIL"
            else:
                final = "BLOCKED"
    except BaseException as exc:
        error_code = exc.args[0] if isinstance(exc, PreflightBlocked) and exc.args else type(exc).__name__
        final = "BLOCKED"
        output.write(f"RUNNER_ERROR={type(exc).__name__}: {exc}\n")
    finally:
        try:
            if observer is not None:
                observer.restore_observer()
        except Exception:
            pass
        os.chdir(old_cwd)
        tempfile.tempdir = None
        for key, value in old_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    if collector is not None:
        for index, name in enumerate(TEST_NAMES):
            result_rows[index]["status"] = collector.outcomes.get(name, "NOT-TESTED")
        if any(row["status"] == "FAIL" for row in result_rows):
            final = "FAIL"
        elif final == "PASS" and any(row["status"] != "PASS" for row in result_rows):
            final = "BLOCKED"
    log_content = _redact(output.getvalue(), sanitized_roots)
    try:
        _write_text(test_log, log_content)
        if not ntstatus_log.exists():
            _write_text(ntstatus_log, "")
    except Exception:
        final = "BLOCKED"
        error_code = error_code or "evidence_write_failed"
    summary = {
        "result": final,
        "product_source_sha": PRODUCT_SOURCE_SHA,
        "tool_source_sha": metadata.get("tool_source_sha"),
        "windows_version": platform.win32_ver()[0],
        "windows_build": sys.getwindowsversion().build,
        "python_version": sys.version.split()[0],
        "process_bits": ctypes.sizeof(ctypes.c_void_p) * 8,
        "target_account_match": token["account_matches_target"],
        "is_elevated": token["is_elevated"],
        "is_app_container": token["is_app_container"],
        "administrator_sid_present": token["administrator_sid_present"],
        "integrity_rid": f"0x{token['integrity_rid']:04X}",
        "filesystem": volume["filesystem"],
        "drive_type": "fixed" if volume["drive_type"] == DRIVE_FIXED else "other",
        "tests": result_rows,
        "error_code": error_code,
        "ntstatus_log": "Logs/ntstatus.jsonl",
        "pytest_log": "Logs/pytest-output.txt",
        "private_paths_recorded": False,
    }
    _write_text(root / "RESULT.json", json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    print(f"RESULT={final}")
    for row in result_rows:
        print(f"{row['status']}  {row['test']}")
    if error_code:
        print(f"DETAIL={error_code}")
    print(f"EVIDENCE_DIR={root}")
    print("USER_DATA=not accessed; test data is synthetic and isolated")
    return 0 if final == "PASS" else (3 if final == "BLOCKED" else 1)


class _PackagedCollectionVerifier:
    def __init__(self):
        self.collected: list[str] = []
        self.collection_errors: list[str] = []

    def pytest_collection_finish(self, session):
        self.collected = [item.name for item in session.items]

    def pytest_collectreport(self, report):
        if report.failed:
            self.collection_errors.append(str(report.longrepr))

    def pytest_internalerror(self, excrepr, excinfo):
        self.collection_errors.append(str(excrepr))


def verify_packaged_test_collection() -> int:
    """Collect the seven bundled tests without running test bodies or safety preflight."""
    try:
        metadata = verify_bundle()
        source_root = Path(getattr(sys, "_MEIPASS", "")) / "zd_source"
        source_dir = source_root / "src"
        test_file = source_root / "tests" / "test_v03b.py"
        if not source_dir.is_dir() or not test_file.is_file():
            raise PreflightBlocked("bundled_test_source_missing")

        os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
        os.environ["PYTHONNOUSERSITE"] = "1"
        os.environ["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
        os.environ.pop("PYTEST_ADDOPTS", None)
        sys.path.insert(0, str(source_dir))
        sys.path.insert(0, str(source_root))

        import importlib

        pytest = importlib.import_module("pytest")
        verifier = _PackagedCollectionVerifier()
        node_ids = [
            f"{test_file}::{TEST_CLASS}::{name}"
            for name in TEST_NAMES
        ]
        args = [
            "--collect-only",
            "-q",
            "-p",
            "no:cacheprovider",
            "--rootdir",
            str(source_root),
            *node_ids,
        ]
        output = StringIO()
        with redirect_stdout(output), redirect_stderr(output):
            exit_code = int(pytest.main(args, plugins=[verifier]))

        captured = output.getvalue()
        errors = "\n".join(verifier.collection_errors)
        import_errors = re.findall(
            r"(?m)^(?:E\s+)?(?:ModuleNotFoundError|ImportError)(?::.*)?$",
            errors + "\n" + captured,
        )
        succeeded = (
            exit_code == 0
            and verifier.collected == list(TEST_NAMES)
            and not verifier.collection_errors
            and not import_errors
        )

        print(f"PRODUCT_SOURCE_SHA={PRODUCT_SOURCE_SHA}")
        print(f"TESTER_SOURCE_SHA={metadata['tool_source_sha']}")
        print(f"COLLECTED_TESTS={len(verifier.collected)}/{len(TEST_NAMES)}")
        for name in verifier.collected:
            print(f"COLLECTED={name}")
        print(f"IMPORT_ERRORS={len(import_errors)}")
        print("TESTS_EXECUTED=NO")
        if captured:
            print("PYTEST_OUTPUT_BEGIN")
            print(captured, end="" if captured.endswith("\n") else "\n")
            print("PYTEST_OUTPUT_END")
        if succeeded:
            print("PACKAGED_TEST_COLLECTION=PASS")
            return 0

        print(f"PACKAGED_TEST_COLLECTION=FAIL; PYTEST_EXIT={exit_code}")
        if verifier.collection_errors:
            print(f"COLLECTION_ERRORS={len(verifier.collection_errors)}")
        return 1
    except BaseException as exc:
        print(f"PACKAGED_TEST_COLLECTION=FAIL; ERROR={type(exc).__name__}: {exc}")
        print("COLLECTED_TESTS=0/7")
        print("IMPORT_ERRORS=unknown")
        print("TESTS_EXECUTED=NO")
        return 1


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv not in ([], ["--self-check"], ["--verify-test-collection"]):
        print("用法：直接启动本工具运行七项隔离测试；构建检查可用 --self-check；仅收集测试可用 --verify-test-collection。")
        return 3
    if argv == ["--verify-test-collection"]:
        return verify_packaged_test_collection()
    try:
        metadata = verify_bundle()
    except Exception as exc:
        print(f"RESULT=BLOCKED\nDETAIL={type(exc).__name__}")
        return 3
    print(f"PRODUCT_SOURCE_SHA={PRODUCT_SOURCE_SHA}")
    print(f"TESTER_SOURCE_SHA={metadata['tool_source_sha']}")
    print(f"TESTER_VERSION={metadata.get('tool_version')}")
    if argv == ["--self-check"]:
        print("SELF_CHECK=PASS; NO TESTS RUN")
        return 0

    run_root = None
    try:
        if os.name != "nt" or sys.getwindowsversion().build < 22000:
            raise PreflightBlocked("Windows_11_or_later_required")
        if os.environ.get("TEMP") is None or os.environ.get("TMP") is None:
            raise PreflightBlocked("temp_or_tmp_missing")
        token = read_token_evidence()
        if token["blocker_codes"]:
            raise PreflightBlocked("token_gate:" + ",".join(token["blocker_codes"]))
        old_local = os.environ.get("LOCALAPPDATA", "")
        if not old_local:
            raise PreflightBlocked("localappdata_missing")
        assert_no_reparse_components(old_local)
        temp_base = _temp_base()
        volume = volume_evidence(temp_base)
        run_root, dirs = _prepare_isolated_root(temp_base, old_local, token["user_sid"])
        _run_marker = run_root / ".created-by-this-run"
        _write_text(_run_marker, "ZD-FINAL-SAFETY-UAT01\n")
        assert_no_reparse_components(str(run_root))
        code = _run_seven(metadata, run_root, dirs, token, volume)
        return code
    except PreflightBlocked as exc:
        print(f"RESULT=BLOCKED\nDETAIL={exc.args[0] if exc.args else 'preflight_failed'}")
        if run_root:
            try:
                _write_text(run_root / "RESULT.json", json.dumps({"result":"BLOCKED","detail":exc.args[0] if exc.args else "preflight_failed","product_source_sha":PRODUCT_SOURCE_SHA,"private_paths_recorded":False}, indent=2) + "\n")
                print(f"EVIDENCE_DIR={run_root}")
            except Exception:
                pass
        return 3
    except KeyboardInterrupt:
        print("RESULT=BLOCKED\nDETAIL=cancelled_by_user; partial synthetic evidence retained")
        return 3
    except Exception as exc:
        print(f"RESULT=BLOCKED\nDETAIL={type(exc).__name__}")
        return 3
    finally:
        if run_root is not None:
            print("隔离日志保留在本次新建目录中；本工具不会自动清理。")


if __name__ == "__main__":
    exit_code = main()
    if getattr(sys, "frozen", False) and not any(arg in sys.argv for arg in ("--self-check", "--verify-test-collection")):
        try:
            input("按 Enter 关闭窗口（隔离证据已保留）")
        except EOFError:
            pass
    raise SystemExit(exit_code)
