"""Controlled NtSetInformationFile RootDirectory contrast on a temporary NTFS dir.

Does not import or modify V1. Recreates the V1 handle/access flags and structure
layout, then compares RootDirectory=parent vs RootDirectory=NULL variants.
"""
from __future__ import annotations

import ctypes
import json
import os
import tempfile
from ctypes import wintypes
from datetime import datetime, timezone, timedelta
from pathlib import Path

SW = timezone(timedelta(hours=8))


def now() -> str:
    return datetime.now(SW).strftime("%Y-%m-%d %H:%M:%S %z") + " Asia/Shanghai (UTC+8)"


def run_variant(directory: Path, source_name: str, dest_name: str, mode: str) -> dict:
    source = directory / source_name
    dest = directory / dest_name
    source.write_bytes(b"track-x01-v03b-contrast\n")
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    ntdll = ctypes.WinDLL("ntdll")

    class FILE_RENAME_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("ReplaceIfExists", ctypes.c_ubyte),
            ("RootDirectory", wintypes.HANDLE),
            ("FileNameLength", wintypes.DWORD),
            ("FileName", wintypes.WCHAR * 1),
        ]

    class IO_STATUS_BLOCK(ctypes.Structure):
        _fields_ = [
            ("Status", wintypes.LONG),
            ("Information", ctypes.c_size_t),
        ]

    create_file = kernel32.CreateFileW
    create_file.argtypes = (
        wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
        wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE,
    )
    create_file.restype = wintypes.HANDLE
    close_handle = kernel32.CloseHandle
    close_handle.argtypes = (wintypes.HANDLE,)
    close_handle.restype = wintypes.BOOL
    nt_set_info = ntdll.NtSetInformationFile
    nt_set_info.argtypes = (
        wintypes.HANDLE, ctypes.POINTER(IO_STATUS_BLOCK), wintypes.LPVOID,
        wintypes.ULONG, ctypes.c_int,
    )
    nt_set_info.restype = wintypes.LONG
    status_to_dos = ntdll.RtlNtStatusToDosError
    status_to_dos.argtypes = (wintypes.LONG,)
    status_to_dos.restype = wintypes.ULONG

    share = 0x1 | 0x2 | 0x4
    open_existing = 3
    open_reparse_point = 0x00200000
    backup_semantics = 0x02000000
    file_read_attributes = 0x80
    file_add_file = 0x2
    synchronize = 0x00100000
    delete_access = 0x00010000
    invalid = ctypes.c_void_p(-1).value

    source_handle = create_file(
        str(source), delete_access | file_read_attributes, share, None,
        open_existing, open_reparse_point, None,
    )
    if source_handle == invalid:
        return {"mode": mode, "ok": False, "stage": "CreateFileW-source", "winerror": ctypes.get_last_error()}
    parent_handle = create_file(
        str(directory), file_read_attributes | file_add_file | synchronize, share, None,
        open_existing, open_reparse_point | backup_semantics, None,
    )
    if parent_handle == invalid:
        err = ctypes.get_last_error()
        close_handle(source_handle)
        return {"mode": mode, "ok": False, "stage": "CreateFileW-parent", "winerror": err}

    if mode == "v1_root_parent_relative_name":
        filename_text = dest_name
        root = parent_handle
    elif mode == "doc_root_null_relative_name":
        filename_text = dest_name
        root = wintypes.HANDLE()  # NULL
    elif mode == "doc_root_null_full_path":
        filename_text = str(dest)
        root = wintypes.HANDLE()
    else:
        close_handle(parent_handle)
        close_handle(source_handle)
        return {"mode": mode, "ok": False, "stage": "unknown-mode"}

    encoded = filename_text.encode("utf-16-le")
    name_offset = FILE_RENAME_INFORMATION.FileName.offset
    buffer_size = name_offset + len(encoded)
    buffer = ctypes.create_string_buffer(buffer_size)
    info = FILE_RENAME_INFORMATION()
    info.ReplaceIfExists = 0
    info.RootDirectory = root
    info.FileNameLength = len(encoded)
    ctypes.memmove(ctypes.addressof(buffer), ctypes.addressof(info), name_offset)
    ctypes.memmove(ctypes.addressof(buffer) + name_offset, encoded, len(encoded))
    io_status = IO_STATUS_BLOCK()
    status = int(nt_set_info(source_handle, ctypes.byref(io_status), buffer, buffer_size, 10))
    failed_status = status if status != 0 else int(io_status.Status)
    dos = int(status_to_dos(failed_status)) if failed_status else 0
    close_handle(parent_handle)
    close_handle(source_handle)
    exists_source = source.exists()
    exists_dest = dest.exists()
    return {
        "mode": mode,
        "ok": status == 0 and int(io_status.Status) == 0,
        "ntstatus": failed_status if failed_status else 0,
        "ntstatus_hex": f"0x{failed_status & 0xFFFFFFFF:08X}" if failed_status else "0x00000000",
        "winerror": dos if failed_status else 0,
        "source_exists_after": exists_source,
        "dest_exists_after": exists_dest,
        "filename_form": "full_path" if mode.endswith("full_path") else "relative_name",
        "root_directory": "parent_handle" if mode.startswith("v1_") else "NULL",
    }


def main() -> int:
    temp_root = Path(os.environ.get("TEMP") or os.environ.get("TMP") or r"C:\Users\16084\AppData\Local\Temp")
    probe = temp_root / "track-x01-v03b-ntfs-probe"
    fs = None
    try:
        import ctypes
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        buf = ctypes.create_unicode_buffer(32)
        kernel32.GetVolumePathNameW.argtypes = [wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD]
        kernel32.GetVolumePathNameW.restype = wintypes.BOOL
        kernel32.GetVolumeInformationW.argtypes = [
            wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD),
            ctypes.POINTER(wintypes.DWORD), ctypes.POINTER(wintypes.DWORD), wintypes.LPWSTR, wintypes.DWORD,
        ]
        kernel32.GetVolumeInformationW.restype = wintypes.BOOL
        vol = ctypes.create_unicode_buffer(8)
        kernel32.GetVolumePathNameW(str(temp_root), vol, 8)
        fsbuf = ctypes.create_unicode_buffer(32)
        kernel32.GetVolumeInformationW(vol.value, None, 0, None, None, None, fsbuf, 32)
        fs = fsbuf.value
    except Exception as exc:  # noqa: BLE001
        fs = f"error:{exc}"
    report = {
        "check": "TRACK_X01_V03B_ROOTDIRECTORY_CONTRAST",
        "started_at": now(),
        "temp_root": str(temp_root),
        "filesystem": fs,
        "variants": [],
    }
    if fs != "NTFS":
        report["status"] = "BLOCKED_NOT_NTFS"
        Path(r"D:\codex\zhangdeng-track-x01\v2\construction\track-x01-evidence\v03b_rootdirectory_contrast.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 2
    with tempfile.TemporaryDirectory(prefix="v03b-rd-", dir=str(temp_root)) as raw:
        directory = Path(raw)
        modes = [
            "v1_root_parent_relative_name",
            "doc_root_null_relative_name",
            "doc_root_null_full_path",
        ]
        for i, mode in enumerate(modes):
            sub = directory / f"case{i}"
            sub.mkdir()
            report["variants"].append(run_variant(sub, f"src{i}.txt", f"dst{i}.txt", mode))
    report["finished_at"] = now()
    v1 = next(v for v in report["variants"] if v["mode"] == "v1_root_parent_relative_name")
    nulls = [v for v in report["variants"] if v["mode"].startswith("doc_root_null")]
    report["interpretation"] = {
        "v1_style_ok": v1.get("ok"),
        "v1_style_ntstatus": v1.get("ntstatus_hex"),
        "any_null_root_ok": any(v.get("ok") for v in nulls),
        "null_root_results": {v["mode"]: {"ok": v.get("ok"), "ntstatus": v.get("ntstatus_hex")} for v in nulls},
        "root_directory_nonnull_is_sufficient_cause": bool(
            (not v1.get("ok")) and v1.get("ntstatus") == 0xC0000008 and any(v.get("ok") for v in nulls)
        ),
        "note": "CONFIRMED only if V1-style fails with 0xC0000008 while a NULL-root variant succeeds on the same desktop, handles, and access flags.",
    }
    out = Path(r"D:\codex\zhangdeng-track-x01\v2\construction\track-x01-evidence\v03b_rootdirectory_contrast.json")
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"wrote": str(out), "interpretation": report["interpretation"], "variants": report["variants"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
