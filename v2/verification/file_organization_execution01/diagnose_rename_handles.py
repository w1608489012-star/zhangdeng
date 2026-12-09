from __future__ import annotations

import ctypes
import json
import os
import sys
import uuid
from types import SimpleNamespace
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from v2.app.domain.file_organization_windows import (  # noqa: E402
    WindowsFileSystem,
    _FILE_RENAME_INFORMATION_CLASS10,
    _HANDLE,
    _IO_STATUS_BLOCK,
)
from src.super_brain.file_operations import (  # noqa: E402
    directory_identity as v1_directory_identity,
    file_identity as v1_file_identity,
    rename_without_replacement as v1_rename_without_replacement,
)


ROOT = Path(r"D:\codex\handoff\file-organize-execution01-isolation\volume-d")
RUN = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-rename-diff-" + uuid.uuid4().hex[:8]
BASE = ROOT / RUN
KERNEL = ctypes.WinDLL("kernel32", use_last_error=True)
NTDLL = ctypes.WinDLL("ntdll")
KERNEL.CreateFileW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32,
                               _HANDLE, ctypes.c_uint32, ctypes.c_uint32, _HANDLE]
KERNEL.CreateFileW.restype = _HANDLE
KERNEL.CloseHandle.argtypes = [_HANDLE]
KERNEL.CloseHandle.restype = ctypes.c_int
KERNEL.GetFileType.argtypes = [_HANDLE]
KERNEL.GetFileType.restype = ctypes.c_uint32
KERNEL.SetFileInformationByHandle.argtypes = [_HANDLE, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32]
KERNEL.SetFileInformationByHandle.restype = ctypes.c_int
NTDLL.NtSetInformationFile.restype = ctypes.c_long
NTDLL.NtSetInformationFile.argtypes = [_HANDLE, ctypes.POINTER(_IO_STATUS_BLOCK),
                                       ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32]
NTDLL.NtQueryInformationFile.restype = ctypes.c_long
NTDLL.NtQueryInformationFile.argtypes = [_HANDLE, ctypes.POINTER(_IO_STATUS_BLOCK),
                                         ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int]

GENERIC = 0x10000000
DELETE = 0x00010000
READ_ATTRIBUTES = 0x00000080
ADD_FILE = 0x00000002
SYNCHRONIZE = 0x00100000
SHARE_ALL = 0x1 | 0x2 | 0x4
OPEN_EXISTING = 3
FILE_ATTRIBUTE_NORMAL = 0x80
BACKUP_SEMANTICS = 0x02000000
OPEN_REPARSE_POINT = 0x00200000
FILE_RENAME_INFORMATION = 10
_FILE_ACCESS_INFORMATION_CLASS = 8
INVALID_HANDLE = ctypes.c_void_p(-1).value


def win32_open(path: Path, access: int, *, directory: bool = False, open_reparse: bool = True):
    flags = FILE_ATTRIBUTE_NORMAL | (OPEN_REPARSE_POINT if open_reparse else 0)
    if directory:
        flags |= BACKUP_SEMANTICS
    handle = KERNEL.CreateFileW(str(path), access, SHARE_ALL, None, OPEN_EXISTING, flags, None)
    if handle in (None, INVALID_HANDLE):
        raise ctypes.WinError(ctypes.get_last_error())
    return handle


def close_win32(handle) -> None:
    if handle:
        if not KERNEL.CloseHandle(handle):
            raise ctypes.WinError(ctypes.get_last_error())


def call_relative_rename(source_handle: int, parent_handle: int | None, target_name: str,
                         *, api: str = "nt") -> dict[str, object]:
    encoded = target_name.encode("utf-16-le")
    base_size = _FILE_RENAME_INFORMATION_CLASS10.FileName.offset
    # Microsoft specifies sizeof(FILE_RENAME_INFORMATION) plus the filename
    # bytes. Preserve the flexible-array offset while meeting that minimum.
    buffer_length = max(base_size + len(encoded), ctypes.sizeof(_FILE_RENAME_INFORMATION_CLASS10) + len(encoded))
    raw = ctypes.create_string_buffer(buffer_length)
    info = ctypes.cast(raw, ctypes.POINTER(_FILE_RENAME_INFORMATION_CLASS10)).contents
    info.ReplaceIfExists = 0
    info.RootDirectory = _HANDLE(parent_handle) if parent_handle else None
    info.FileNameLength = len(encoded)
    ctypes.memmove(ctypes.addressof(raw) + base_size, encoded, len(encoded))
    iosb = _IO_STATUS_BLOCK()
    if api == "nt":
        status = int(NTDLL.NtSetInformationFile(_HANDLE(source_handle), ctypes.byref(iosb),
                                                 ctypes.byref(raw), buffer_length,
                                                 FILE_RENAME_INFORMATION))
        result = {"ntstatus": status & 0xFFFFFFFF,
                  "iosb_status": int(iosb.Status) & 0xFFFFFFFF,
                  "iosb_information": int(iosb.Information)}
    else:
        ok = bool(KERNEL.SetFileInformationByHandle(_HANDLE(source_handle), 3,
                                                      ctypes.byref(raw), buffer_length))
        result = {"api": "SetFileInformationByHandle(FileRenameInfo=3)", "success": ok,
                  "winerror": 0 if ok else ctypes.get_last_error()}
    result.update({
        "source_type": int(KERNEL.GetFileType(_HANDLE(source_handle))),
        "parent_type": int(KERNEL.GetFileType(_HANDLE(parent_handle))) if parent_handle else None,
        "root_field_matches_parent": int(info.RootDirectory or 0) == (int(parent_handle) if parent_handle else 0),
        "root_offset": _FILE_RENAME_INFORMATION_CLASS10.RootDirectory.offset,
        "name_length_offset": _FILE_RENAME_INFORMATION_CLASS10.FileNameLength.offset,
        "name_offset": base_size,
        "buffer_length": buffer_length,
        "minimum_documented_buffer_length": ctypes.sizeof(_FILE_RENAME_INFORMATION_CLASS10) + len(encoded),
        "buffer_prefix_hex": bytes(raw[:base_size]).hex(),
    })
    return result


def call_class65(source_handle: int, parent_handle: int, target_name: str) -> dict[str, object]:
    encoded = target_name.encode("utf-16-le")
    class65 = type("FILE_RENAME_INFORMATION_EX", (ctypes.Structure,), {
        "_fields_": [("Flags", ctypes.c_uint32), ("RootDirectory", _HANDLE),
                     ("FileNameLength", ctypes.c_uint32), ("FileName", ctypes.c_wchar * 260)],
    })
    base_size = class65.FileName.offset
    buffer_length = ctypes.sizeof(class65)
    raw = ctypes.create_string_buffer(buffer_length)
    info = ctypes.cast(raw, ctypes.POINTER(class65)).contents
    info.Flags = 0  # no replace; not a retry or fallback for another file
    info.RootDirectory = _HANDLE(parent_handle)
    info.FileNameLength = len(encoded)
    ctypes.memmove(ctypes.addressof(raw) + base_size, encoded, len(encoded))
    iosb = _IO_STATUS_BLOCK()
    status = int(NTDLL.NtSetInformationFile(_HANDLE(source_handle), ctypes.byref(iosb),
                                             ctypes.byref(raw), buffer_length, 65))
    return {"ntstatus": status & 0xFFFFFFFF,
            "iosb_status": int(iosb.Status) & 0xFFFFFFFF,
            "iosb_information": int(iosb.Information),
            "root_offset": class65.RootDirectory.offset,
            "filename_length_offset": class65.FileNameLength.offset,
            "filename_offset": base_size,
            "buffer_length": buffer_length,
            "root_field_matches_parent": int(info.RootDirectory or 0) == parent_handle}


def query_access_mask(handle: int) -> dict[str, object]:
    class _FILE_ACCESS_INFORMATION(ctypes.Structure):
        _fields_ = [("AccessFlags", ctypes.c_uint32)]
    info = _FILE_ACCESS_INFORMATION()
    iosb = _IO_STATUS_BLOCK()
    status = int(NTDLL.NtQueryInformationFile(_HANDLE(handle), ctypes.byref(iosb),
                                               ctypes.byref(info), ctypes.sizeof(info),
                                               _FILE_ACCESS_INFORMATION_CLASS))
    return {"ntstatus": status & 0xFFFFFFFF,
            "iosb_status": int(iosb.Status) & 0xFFFFFFFF,
            "access_flags": int(info.AccessFlags)}


def one_case(fs: WindowsFileSystem, label: str, *, source_native: bool, parent_native: bool,
             native_share: int = 0x1, source_open_reparse: bool = True,
             parent_open_reparse: bool = True) -> dict[str, object]:
    case_root = BASE / label
    source_dir = case_root / "source"
    target_dir = case_root / "target"
    source_dir.mkdir(parents=True)
    target_dir.mkdir()
    source = source_dir / "payload.txt"
    target = target_dir / "renamed.txt"
    source.write_bytes((label + " isolated payload\r\n").encode())
    parent_chain = None
    source_parent_chain = None
    source_handle = None
    parent_handle = None
    result: dict[str, object] = {
        "label": label,
        "source_native": source_native,
        "parent_native": parent_native,
        "native_share": native_share,
        "source_before_sha256": __import__("hashlib").sha256(source.read_bytes()).hexdigest(),
    }
    try:
        parent_chain = fs.open_directory(str(target_dir), leaf_access=ADD_FILE)
        source_parent_chain = fs.open_directory(str(source_dir))
        entries = fs.enumerate_directory(source_parent_chain)
        expected = next(entry.identity for entry in entries if entry.name == source.name)
        if source_native:
            source_handle = fs._open_relative(
                source_parent_chain.handle, source.name,
                DELETE | READ_ATTRIBUTES | SYNCHRONIZE, native_share, 1,
                0x00200000 | 0x40 | 0x20, label="diff-source",
            )
        else:
            source_handle = win32_open(source, DELETE | READ_ATTRIBUTES | SYNCHRONIZE,
                                       open_reparse=source_open_reparse)
            source_parent_chain.close()
            source_parent_chain = None
        if parent_native:
            parent_handle = parent_chain.handle
        else:
            parent_handle = win32_open(target_dir, READ_ATTRIBUTES | ADD_FILE | SYNCHRONIZE,
                                       directory=True, open_reparse=parent_open_reparse)
            parent_chain.close()
            parent_chain = None
        source_value = source_handle.value if hasattr(source_handle, "value") else int(source_handle)
        parent_value = parent_handle.value if hasattr(parent_handle, "value") else int(parent_handle)
        result["source_identity_before"] = fs.identity(SimpleNamespace(value=source_value))
        result["parent_identity_before"] = fs.identity(SimpleNamespace(value=parent_value))
        result["source_access"] = query_access_mask(source_value)
        result["parent_access"] = query_access_mask(parent_value)
        result["native_status"] = call_relative_rename(
            source_value, parent_value, target.name,
        )
    except Exception as exc:
        result["diagnostic_error"] = f"{type(exc).__name__}: {exc}"
        result["source_exists_after"] = source.exists()
        result["target_exists_after"] = target.exists()
    finally:
        for handle in (source_handle,):
            if handle is not None:
                try:
                    handle.close() if hasattr(handle, "close") else close_win32(handle)
                except Exception as exc:
                    result.setdefault("close_errors", []).append(str(exc))
        if parent_handle is not None and not hasattr(parent_handle, "close"):
            try:
                close_win32(parent_handle)
            except Exception as exc:
                result.setdefault("close_errors", []).append(str(exc))
        for chain in (parent_chain, source_parent_chain):
            if chain is not None:
                try:
                    chain.close()
                except Exception as exc:
                    result.setdefault("close_errors", []).append(str(exc))
    result["source_exists_after"] = source.exists()
    result["target_exists_after"] = target.exists()
    try:
        result["target_sha256"] = (__import__("hashlib").sha256(target.read_bytes()).hexdigest()
                                    if target.exists() else None)
        result["source_sha256_after"] = (__import__("hashlib").sha256(source.read_bytes()).hexdigest()
                                          if source.exists() else None)
    except Exception as exc:
        result["post_read_error"] = f"{type(exc).__name__}: {exc}"
    return result


def main() -> int:
    BASE.mkdir(parents=True, exist_ok=False)
    fs = WindowsFileSystem()
    results = []
    for args in (
        ("v2_source_v2_parent", True, True, 0x1 | 0x2 | 0x4),
        ("win32_source_v2_parent", False, True, SHARE_ALL),
        ("v2_source_win32_parent", True, False, SHARE_ALL),
        ("v2_source_share_read", True, True, 0x1),
        ("win32_source_win32_parent", False, False, SHARE_ALL),
    ):
        label, source_native, parent_native, share = args
        results.append(one_case(fs, label, source_native=source_native,
                                parent_native=parent_native, native_share=share))
    v1_root = BASE / "v1_helper"
    v1_source_dir = v1_root / "source"
    v1_source_dir.mkdir(parents=True)
    v1_source = v1_source_dir / "payload.txt"
    v1_target = v1_source_dir / "renamed.txt"
    v1_source.write_bytes(b"V1 helper isolated payload\r\n")
    v1_case: dict[str, object] = {
        "source_before_sha256": __import__("hashlib").sha256(v1_source.read_bytes()).hexdigest(),
    }
    try:
        v1_rename_without_replacement(
            v1_source, v1_target,
            source_identity=v1_file_identity(v1_source),
            parent_identity=v1_directory_identity(v1_source.parent),
        )
        v1_case["result"] = "succeeded"
    except Exception as exc:
        v1_case["result"] = f"{type(exc).__name__}: {exc}"
    v1_case["source_exists_after"] = v1_source.exists()
    v1_case["target_exists_after"] = v1_target.exists()
    v1_case["source_sha256_after"] = (__import__("hashlib").sha256(v1_source.read_bytes()).hexdigest()
                                       if v1_source.exists() else None)
    v1_case["target_sha256_after"] = (__import__("hashlib").sha256(v1_target.read_bytes()).hexdigest()
                                       if v1_target.exists() else None)
    null_root_dir = BASE / "null_root_same_directory"
    null_root_dir.mkdir()
    null_root_source = null_root_dir / "payload.txt"
    null_root_target = null_root_dir / "renamed.txt"
    null_root_source.write_bytes(b"Null root isolated payload\r\n")
    null_source_handle = win32_open(null_root_source, DELETE | READ_ATTRIBUTES | SYNCHRONIZE)
    try:
        null_result = call_relative_rename(int(null_source_handle), None, null_root_target.name)
    finally:
        close_win32(null_source_handle)
    null_root_case = {
        "native_status": null_result,
        "source_exists_after": null_root_source.exists(),
        "target_exists_after": null_root_target.exists(),
        "source_sha256_after": (__import__("hashlib").sha256(null_root_source.read_bytes()).hexdigest()
                                 if null_root_source.exists() else None),
        "target_sha256_after": (__import__("hashlib").sha256(null_root_target.read_bytes()).hexdigest()
                                 if null_root_target.exists() else None),
    }
    compat_dir = BASE / "win32_set_file_info"
    compat_dir.mkdir()
    compat_source = compat_dir / "payload.txt"
    compat_target = compat_dir / "renamed.txt"
    compat_source.write_bytes(b"Win32 SetFileInformationByHandle isolated payload\r\n")
    compat_source_handle = win32_open(compat_source, DELETE | READ_ATTRIBUTES | SYNCHRONIZE)
    compat_parent_handle = win32_open(compat_dir, READ_ATTRIBUTES | ADD_FILE | SYNCHRONIZE, directory=True)
    try:
        compat_result = call_relative_rename(int(compat_source_handle), int(compat_parent_handle),
                                             compat_target.name, api="win32")
    finally:
        close_win32(compat_parent_handle)
        close_win32(compat_source_handle)
    compat_case = {
        "api_result": compat_result,
        "source_exists_after": compat_source.exists(),
        "target_exists_after": compat_target.exists(),
        "source_sha256_after": (__import__("hashlib").sha256(compat_source.read_bytes()).hexdigest()
                                 if compat_source.exists() else None),
        "target_sha256_after": (__import__("hashlib").sha256(compat_target.read_bytes()).hexdigest()
                                 if compat_target.exists() else None),
    }
    minimal_root = BASE / "minimal_win32_cross_directory"
    minimal_source_dir = minimal_root / "source"
    minimal_target_dir = minimal_root / "target"
    minimal_source_dir.mkdir(parents=True)
    minimal_target_dir.mkdir()
    minimal_source = minimal_source_dir / "payload.txt"
    minimal_target = minimal_target_dir / "renamed.txt"
    minimal_source.write_bytes(b"Minimal Win32 cross-directory isolated payload\r\n")
    minimal_before = __import__("hashlib").sha256(minimal_source.read_bytes()).hexdigest()
    minimal_source_handle = win32_open(minimal_source, DELETE | READ_ATTRIBUTES | SYNCHRONIZE)
    minimal_parent_handle = win32_open(
        minimal_target_dir, READ_ATTRIBUTES | ADD_FILE | 0x20 | SYNCHRONIZE, directory=True
    )
    try:
        minimal_result = call_relative_rename(int(minimal_source_handle), int(minimal_parent_handle),
                                              minimal_target.name)
    finally:
        close_win32(minimal_parent_handle)
        close_win32(minimal_source_handle)
    minimal_case = {
        "source_before_sha256": minimal_before,
        "api_result": minimal_result,
        "source_exists_after": minimal_source.exists(),
        "target_exists_after": minimal_target.exists(),
        "source_sha256_after": (__import__("hashlib").sha256(minimal_source.read_bytes()).hexdigest()
                                 if minimal_source.exists() else None),
        "target_sha256_after": (__import__("hashlib").sha256(minimal_target.read_bytes()).hexdigest()
                                 if minimal_target.exists() else None),
    }
    flag_cases = []
    for label, source_reparse, parent_reparse in (
        ("both_without_open_reparse", False, False),
        ("source_without_open_reparse", False, True),
        ("parent_without_open_reparse", True, False),
    ):
        flag_cases.append(one_case(
            fs, label, source_native=False, parent_native=False, native_share=SHARE_ALL,
            source_open_reparse=source_reparse, parent_open_reparse=parent_reparse,
        ))
    class65_dir = BASE / "class65_diagnostic"
    class65_source_dir = class65_dir / "source"
    class65_target_dir = class65_dir / "target"
    class65_source_dir.mkdir(parents=True)
    class65_target_dir.mkdir()
    class65_source = class65_source_dir / "payload.txt"
    class65_target = class65_target_dir / "renamed.txt"
    class65_source.write_bytes(b"Class 65 independent diagnostic payload\r\n")
    class65_before = __import__("hashlib").sha256(class65_source.read_bytes()).hexdigest()
    class65_source_handle = win32_open(class65_source, DELETE | READ_ATTRIBUTES | SYNCHRONIZE,
                                       open_reparse=False)
    class65_parent_handle = win32_open(
        class65_target_dir, READ_ATTRIBUTES | ADD_FILE | 0x20 | SYNCHRONIZE,
        directory=True, open_reparse=False,
    )
    try:
        class65_result = call_class65(int(class65_source_handle), int(class65_parent_handle),
                                      class65_target.name)
    finally:
        close_win32(class65_parent_handle)
        close_win32(class65_source_handle)
    class65_case = {
        "source_before_sha256": class65_before,
        "api_result": class65_result,
        "source_exists_after": class65_source.exists(),
        "target_exists_after": class65_target.exists(),
        "source_sha256_after": (__import__("hashlib").sha256(class65_source.read_bytes()).hexdigest()
                                 if class65_source.exists() else None),
        "target_sha256_after": (__import__("hashlib").sha256(class65_target.read_bytes()).hexdigest()
                                 if class65_target.exists() else None),
    }
    payload = {
        "run_id": RUN,
        "base": str(BASE),
        "native_api": "NtSetInformationFile(FileRenameInformation=10), no overwrite, relative leaf name",
        "cases": results,
        "v1_existing_helper": v1_case,
        "same_directory_null_root": null_root_case,
        "set_file_information_by_handle_diagnostic": compat_case,
        "minimal_win32_cross_directory_no_other_handles": minimal_case,
        "open_reparse_flag_matrix": flag_cases,
        "class65_independent_diagnostic": class65_case,
        "limits": ["synthetic files only", "no original UNKNOWN plan retried", "no directory cleanup"],
    }
    output = Path(__file__).resolve().parent / "evidence" / f"rename-handle-differential-{RUN}.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    serialized = json.dumps(payload, indent=2, default=str)
    output.write_text(serialized, encoding="utf-8")
    print(serialized)
    return 0 if all(x.get("native_status", {}).get("ntstatus") == 0 for x in results) else 2


if __name__ == "__main__":
    raise SystemExit(main())
