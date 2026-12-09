"""Controlled API-result injection for EXECUTION-FIX01 _confirm_absent.

This is not a formal pytest test and does not issue real filesystem operations.
It exercises status classification, requested access, and owned-handle cleanup.
"""
from __future__ import annotations

import ctypes
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from v2.app.domain import file_organization_windows as native


if os.name != "nt" or not hasattr(native.WindowsFileSystem, "_confirm_absent"):
    raise SystemExit("Windows native module unavailable; no probe recorded")


class InjectedFileSystem:
    _confirm_absent = native.WindowsFileSystem._confirm_absent
    _nt_error = native.WindowsFileSystem._nt_error
    _check_nt = native.WindowsFileSystem._check_nt
    _check_sync_result = native.WindowsFileSystem._check_sync_result

    def __init__(self, status: int, iosb_status: int, handle_value: int,
                 close_ok: bool = True) -> None:
        self.status = status
        self.iosb_status = iosb_status
        self.handle_value = handle_value
        self.close_ok = close_ok
        self.close_calls = 0
        self.request: dict[str, int] = {}
        self.ntdll = SimpleNamespace(
            NtCreateFile=self._create,
            RtlNtStatusToDosError=lambda _status: 0,
        )
        self.kernel32 = SimpleNamespace(CloseHandle=self._close)

    def _create(self, *args: Any) -> int:
        self.request["desired_access"] = int(args[1])
        self.request["create_options"] = int(args[8])
        oa = ctypes.cast(args[2], ctypes.POINTER(native._OBJECT_ATTRIBUTES)).contents
        self.request["root_directory"] = int(oa.RootDirectory or 0)
        out = ctypes.cast(args[0], ctypes.POINTER(native._HANDLE)).contents
        out.value = self.handle_value
        iosb = ctypes.cast(args[3], ctypes.POINTER(native._IO_STATUS_BLOCK)).contents
        iosb.Status = self.iosb_status
        return self.status

    def _close(self, _handle: ctypes.c_void_p) -> bool:
        self.close_calls += 1
        if not self.close_ok:
            ctypes.set_last_error(5)
        return self.close_ok


parent = SimpleNamespace(handle=SimpleNamespace(value=0x4567))
results: list[dict[str, Any]] = []


def record(name: str, fs: InjectedFileSystem, expected: str,
           expected_ntstatus: int | None = None, close_count: int = 0) -> None:
    outcome = "returned_absent" if expected == "absent" else (
        "returned_present" if expected == "present" else "raised"
    )
    error: BaseException | None = None
    value: bool | None = None
    try:
        value = bool(fs._confirm_absent(parent, "synthetic.txt"))
    except BaseException as exc:
        error = exc

    if expected == "absent" and (error is not None or value is not True):
        raise AssertionError(f"{name}: expected confirmed absence; got {error!r}, {value!r}")
    if expected == "present" and (error is not None or value is not False):
        raise AssertionError(f"{name}: expected existing object; got {error!r}, {value!r}")
    if expected == "raise" and error is None:
        raise AssertionError(f"{name}: expected fail-closed exception")
    if expected_ntstatus is not None and getattr(error, "ntstatus", None) != (expected_ntstatus & 0xFFFFFFFF):
        raise AssertionError(f"{name}: wrong NTSTATUS {getattr(error, 'ntstatus', None)!r}")
    if fs.close_calls != close_count:
        raise AssertionError(f"{name}: CloseHandle called {fs.close_calls}, expected {close_count}")
    if fs.request.get("desired_access") != (native._FILE_READ_ATTRIBUTES | native._SYNCHRONIZE):
        raise AssertionError(f"{name}: requested access was not minimum metadata+SYNCHRONIZE")
    if fs.request.get("desired_access") & (native._FILE_WRITE_DATA | native._DELETE | native._FILE_ADD_FILE):
        raise AssertionError(f"{name}: absence check requested unrelated write/delete access")
    if fs.request.get("create_options") != (
        native._FILE_OPEN_REPARSE_POINT | native._FILE_SYNCHRONOUS_IO_NONALERT
    ):
        raise AssertionError(f"{name}: create options changed")
    results.append({
        "case": name,
        "outcome": outcome,
        "value": value,
        "exception_type": type(error).__name__ if error else None,
        "ntstatus": getattr(error, "ntstatus", None) if error else None,
        "out_handle_value": fs.handle_value,
        "iosb_status": fs.iosb_status & 0xFFFFFFFF,
        "close_calls": fs.close_calls,
        "close_latch_tripped": native.PROCESS_SAFETY_LATCH.latched,
        "desired_access": fs.request["desired_access"],
        "create_options": fs.request["create_options"],
        "root_directory": fs.request["root_directory"],
        "evidence_kind": "synthetic NtCreateFile result injection; no real file operation",
    })


record(
    "name_not_found_unchanged_iosb_success_is_absent",
    InjectedFileSystem(native._STATUS_OBJECT_NAME_NOT_FOUND, native._STATUS_SUCCESS, 0),
    "absent",
)
record(
    "path_not_found_iosb_matches_is_absent",
    InjectedFileSystem(native._STATUS_OBJECT_PATH_NOT_FOUND, native._STATUS_OBJECT_PATH_NOT_FOUND, 0),
    "absent",
)
record(
    "path_not_found_unchanged_iosb_success_is_absent",
    InjectedFileSystem(native._STATUS_OBJECT_PATH_NOT_FOUND, native._STATUS_SUCCESS, 0),
    "absent",
)
record(
    "existing_file_success_handle_is_closed_once",
    InjectedFileSystem(native._STATUS_SUCCESS, native._STATUS_SUCCESS, 0x1234),
    "present", close_count=1,
)
record(
    "access_denied_is_not_absent",
    InjectedFileSystem(ctypes.c_long(0xC0000022).value, native._STATUS_SUCCESS, 0),
    "raise", expected_ntstatus=0xC0000022,
)
record(
    "invalid_handle_is_not_absent",
    InjectedFileSystem(ctypes.c_long(0xC0000008).value, native._STATUS_SUCCESS, 0),
    "raise", expected_ntstatus=0xC0000008,
)
record(
    "other_native_failure_is_not_absent",
    InjectedFileSystem(ctypes.c_long(0xC0000185).value, native._STATUS_SUCCESS, 0),
    "raise", expected_ntstatus=0xC0000185,
)
record(
    "unexpected_status_with_handle_closes_once_then_fails",
    InjectedFileSystem(ctypes.c_long(0xC0000022).value, native._STATUS_SUCCESS, 0x2345),
    "raise", expected_ntstatus=0xC0000022, close_count=1,
)
record(
    "not_found_with_unexpected_handle_closes_once_then_fails",
    InjectedFileSystem(native._STATUS_OBJECT_NAME_NOT_FOUND, native._STATUS_SUCCESS, 0x3456),
    "raise", expected_ntstatus=native._STATUS_OBJECT_NAME_NOT_FOUND, close_count=1,
)
record(
    "not_found_with_unexpected_iosb_status_is_not_absent",
    InjectedFileSystem(native._STATUS_OBJECT_NAME_NOT_FOUND,
                       ctypes.c_long(0xC0000022).value, 0),
    "raise", expected_ntstatus=0xC0000022,
)
record(
    "success_without_handle_is_unknown",
    InjectedFileSystem(native._STATUS_SUCCESS, native._STATUS_SUCCESS, 0),
    "raise",
)
record(
    "success_iosb_mismatch_closes_handle_then_fails",
    InjectedFileSystem(native._STATUS_SUCCESS, ctypes.c_long(0xC0000022).value, 0x4567),
    "raise", expected_ntstatus=0xC0000022, close_count=1,
)

# Last case intentionally trips the process-lifetime latch. It runs after all
# other cases; the test process then exits and no retry/reset is attempted.
fs = InjectedFileSystem(native._STATUS_OBJECT_NAME_NOT_FOUND, native._STATUS_SUCCESS,
                        0x5678, close_ok=False)
close_error: BaseException | None = None
try:
    fs._confirm_absent(parent, "synthetic.txt")
except BaseException as exc:
    close_error = exc
if not isinstance(close_error, native.FileHandleReleaseError):
    raise AssertionError(f"close failure did not propagate FileHandleReleaseError: {close_error!r}")
if fs.close_calls != 1 or not native.PROCESS_SAFETY_LATCH.latched:
    raise AssertionError("close failure was retried or did not trip process safety latch")
try:
    native.PROCESS_SAFETY_LATCH.require_clear()
except native.FileOrganizationWindowsError:
    pass
else:
    raise AssertionError("latched process allowed another operation")
results.append({
    "case": "unexpected_handle_close_failure_latches_process_once",
    "outcome": "raised_and_latched",
    "value": None,
    "exception_type": type(close_error).__name__,
    "ntstatus": getattr(close_error, "ntstatus", None),
    "winerror": getattr(close_error, "winerror", None),
    "out_handle_value": fs.handle_value,
    "iosb_status": fs.iosb_status & 0xFFFFFFFF,
    "close_calls": fs.close_calls,
    "close_latch_tripped": native.PROCESS_SAFETY_LATCH.latched,
    "desired_access": fs.request["desired_access"],
    "create_options": fs.request["create_options"],
    "root_directory": fs.request["root_directory"],
    "evidence_kind": "synthetic CloseHandle failure injection; no real handle was allocated",
    "retry_or_reset": False,
})

payload = {
    "schema": "file-organize-execution-fix01-confirm-absent-probe-v1",
    "status": "PASS_SYNTHETIC_INJECTION_ONLY",
    "baseline_commit": subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=Path(__file__).resolve().parents[3],
        check=True, capture_output=True, text=True,
    ).stdout.strip(),
    "tested_source_sha256": hashlib.sha256(Path(native.__file__).read_bytes()).hexdigest(),
    "working_tree_state_for_source": "modified_candidate_based_on_baseline",
    "utc_timestamp": datetime.now(timezone.utc).isoformat(),
    "cases": results,
    "real_native_cross_directory_operation": "ENV_BLOCKED_NOT_RUN",
    "notes": [
        "All NtCreateFile and CloseHandle results in this probe were injected; it did not touch the filesystem.",
        "This probe does not replace Google standard non-AppContainer Windows native revalidation.",
        "The safety latch is process-lifetime and was not reset; the process exits after evidence is written.",
    ],
}
out_path = Path(__file__).with_name("evidence") / "fix01-confirm-absent-injected-20261209-final.json"
if out_path.exists():
    raise SystemExit(f"Refusing to overwrite existing evidence: {out_path}")
out_path.parent.mkdir(parents=True, exist_ok=True)
out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"status": payload["status"], "cases": len(results), "evidence": str(out_path)},
                 ensure_ascii=False))
