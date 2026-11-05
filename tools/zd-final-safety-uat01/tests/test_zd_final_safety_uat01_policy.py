from __future__ import annotations

import sys
from pathlib import Path
import ctypes


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from zd_final_safety_uat01_runner import (
    PreflightBlocked,
    TEST_NAMES,
    parse_bundle_manifest,
    paths_overlap,
    policy_blockers,
)
import zd_final_safety_uat01_ntstatus as ntstatus


def test_policy_accepts_only_exact_target_profile():
    assert policy_blockers(
        account_matches=True,
        elevated=False,
        app_container=False,
        administrator_sid_present=False,
        integrity_rid=0x2000,
        pointer_bits=64,
    ) == []


def test_policy_rejects_filtered_admin_sid_even_when_not_elevated():
    assert "administrator_membership" in policy_blockers(
        account_matches=True,
        elevated=False,
        app_container=False,
        administrator_sid_present=True,
        integrity_rid=0x2000,
        pointer_bits=64,
    )


def test_policy_rejects_wrong_account_elevation_lowbox_low_integrity_and_x86():
    blockers = policy_blockers(
        account_matches=False,
        elevated=True,
        app_container=True,
        administrator_sid_present=False,
        integrity_rid=0x1000,
        pointer_bits=32,
    )
    assert set(blockers) == {
        "wrong_account", "elevated_token", "app_container",
        "not_medium_integrity", "not_64_bit_process",
    }


def test_path_overlap_uses_component_boundaries_and_windows_drive_rules():
    assert paths_overlap(r"C:\Users\UAT\Temp\run1", r"C:\Users\UAT\Temp")
    assert paths_overlap(r"C:\Users\UAT\Local\SuperBrain", r"C:\Users\UAT\Local\SuperBrain")
    assert not paths_overlap(r"C:\Users\UAT\Local\SuperBrain-old", r"C:\Users\UAT\Local\SuperBrain")
    assert not paths_overlap(r"D:\UAT\Temp\run1", r"C:\Users\UAT\Local\SuperBrain")


def test_exact_seven_test_names_are_unique():
    assert len(TEST_NAMES) == 7
    assert len(set(TEST_NAMES)) == 7


def test_bundle_manifest_accepts_plus_in_normal_windows_resource_paths():
    digest = "a" * 64
    assert parse_bundle_manifest([f"{digest}  _internal/tzdata/Etc/GMT+1"])[
        "_internal/tzdata/Etc/GMT+1"
    ] == digest


def test_bundle_manifest_rejects_escape_absolute_drive_and_duplicate_paths():
    digest = "b" * 64
    for relative in ("../escape", "/absolute", "C:/drive", "folder\\file", "folder//file"):
        try:
            parse_bundle_manifest([f"{digest}  {relative}"])
        except PreflightBlocked as exc:
            assert str(exc) == "bundle_manifest_path_invalid"
        else:
            raise AssertionError(f"unsafe manifest path accepted: {relative}")
    try:
        parse_bundle_manifest([f"{digest}  file.bin", f"{digest}  file.bin"])
    except PreflightBlocked as exc:
        assert str(exc) == "bundle_manifest_path_invalid"
    else:
        raise AssertionError("duplicate manifest entry was accepted")


class _FakeFunction:
    argtypes = None
    restype = None

    def __init__(self, result):
        self.result = result
        self.calls = 0

    def __call__(self, *args):
        self.calls += 1
        return self.result


class _FakeNtdll:
    def __init__(self):
        self.RtlNtStatusToDosError = _FakeFunction(6)


def test_status_observer_records_native_values_without_changing_return(tmp_path, monkeypatch):
    class IoStatusBlock(ctypes.Structure):
        _fields_ = [("Status", ctypes.c_int32), ("Information", ctypes.c_size_t)]

    log = tmp_path / "status.jsonl"
    io_status = IoStatusBlock(-1073741816, 17)
    native = _FakeFunction(-1073741816)
    observer = ntstatus._ForwardedNtSetInformationFile(native, _FakeNtdll())
    monkeypatch.setattr(ntstatus, "_LOG_PATH", log)
    monkeypatch.setattr(ntstatus, "_CURRENT_TEST", "synthetic_test")
    monkeypatch.setattr(ntstatus, "_LOGGING_ERROR", None)

    result = observer(None, ctypes.byref(io_status), None, None, ctypes.c_int(3))

    assert result == -1073741816
    assert native.calls == 1
    row = __import__("json").loads(log.read_text(encoding="ascii"))
    assert row["test"] == "synthetic_test"
    assert row["ntstatus"] == "0xC0000008"
    assert row["io_status_block_status"] == "0xC0000008"
    assert row["io_status_block_information"] == 17
    assert row["win32_error"] == 6


def test_status_observer_logging_failure_does_not_replace_native_result(tmp_path, monkeypatch):
    native = _FakeFunction(-1073741816)
    observer = ntstatus._ForwardedNtSetInformationFile(native, _FakeNtdll())
    monkeypatch.setattr(ntstatus, "_LOG_PATH", tmp_path / "absent" / "status.jsonl")
    monkeypatch.setattr(ntstatus, "_CURRENT_TEST", "synthetic_test")
    monkeypatch.setattr(ntstatus, "_LOGGING_ERROR", None)

    class IoStatusBlock(ctypes.Structure):
        _fields_ = [("Status", ctypes.c_int32), ("Information", ctypes.c_size_t)]

    result = observer(None, ctypes.byref(IoStatusBlock(-1073741816, 0)), None, None, ctypes.c_int(3))

    assert result == -1073741816
    assert native.calls == 1
    assert ntstatus.logging_error() == "FileNotFoundError"
