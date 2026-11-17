"""Read-only, process-local tracing for selected V03B Windows API calls.

Run from the repository root with one unittest method name and
ZD_V03B_TRACE_LOG pointing to a new, controlled temporary JSONL file. Paths,
handles, task IDs, and file identities are deliberately not recorded. Each
wrapped call forwards the original arguments and return value unchanged.
"""

from __future__ import annotations

import ctypes
import json
import os
import subprocess
import sys
import threading
import unittest
from pathlib import Path
from typing import Any


EXPECTED_BLOBS = {
    "src/super_brain/file_operations.py": "ede31e80300b7c4e62bc92016a5c2e67aee431c0",
    "tests/test_v03b.py": "ad7904a349e5156cd197039a69c3c3195646dbe5",
}
TRACKED_KERNEL32 = {
    "CreateFileW",
    "GetFileInformationByHandle",
    "DuplicateHandle",
}
_lock = threading.Lock()
_sequence = 0
_log_path: Path
_real_windll = ctypes.WinDLL
_real_fstat = os.fstat
_opened_handles: dict[int, list[int]] = {}
_current_test: str | None = None


def _record(api: str, context: str, **facts: Any) -> None:
    global _sequence
    with _lock:
        _sequence += 1
        row = {"seq": _sequence, "test": _current_test, "api": api, "context": context, **facts}
        with _log_path.open("a", encoding="utf-8", newline="\n") as stream:
            stream.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")


def _context() -> str | None:
    frame = sys._getframe(1)
    while frame is not None:
        name = frame.f_code.co_name
        if name in {"_windows_rename_by_handle", "_stat_for_windows_handle"}:
            return name
        frame = frame.f_back
    return None


class _FunctionProxy:
    def __init__(self, function: Any, name: str) -> None:
        object.__setattr__(self, "_function", function)
        object.__setattr__(self, "_name", name)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._function, name)

    def __setattr__(self, name: str, value: Any) -> None:
        setattr(self._function, name, value)

    def __call__(self, *args: Any) -> Any:
        context = _context()
        result = self._function(*args)
        if context is None:
            return result

        name = self._name
        if name == "CreateFileW":
            invalid = ctypes.c_void_p(-1).value
            failed = result is None or int(result) == invalid
            facts = {"ok": not failed}
            if failed:
                facts["win32_error"] = int(ctypes.get_last_error())
            else:
                handle = int(result.value if hasattr(result, "value") else result)
                opened = _opened_handles.setdefault(threading.get_ident(), [])
                if len(opened) >= 2:
                    opened.clear()
                opened.append(handle)
            _record(name, context, **facts)
        elif name in {"GetFileInformationByHandle", "DuplicateHandle"}:
            ok = bool(result)
            facts = {"ok": ok}
            if not ok:
                facts["win32_error"] = int(ctypes.get_last_error())
            _record(name, context, **facts)
        elif name == "NtSetInformationFile":
            status = int(result) & 0xFFFFFFFF
            io_status = getattr(args[1], "_obj", None) if len(args) > 1 else None
            if io_status is None and len(args) > 1:
                try:
                    io_status = args[1].contents
                except (AttributeError, ValueError):
                    io_status = None
            facts = {"ntstatus": f"0x{status:08X}"}
            if io_status is not None:
                facts["io_status_block_status"] = f"0x{int(io_status.Status) & 0xFFFFFFFF:08X}"
                facts["io_status_block_information"] = int(io_status.Information)
            thread_id = threading.get_ident()
            opened = _opened_handles.get(thread_id, [])
            source_handle = int(args[0].value if hasattr(args[0], "value") else args[0])
            facts["source_handle_matches_opened_source"] = bool(opened) and source_handle == opened[0]
            info_class = int(args[4]) if len(args) > 4 else None
            facts["file_information_class"] = info_class
            try:
                buffer_address = ctypes.addressof(args[2])
                handle_alignment = ctypes.alignment(ctypes.c_void_p)
                root_offset = ((ctypes.sizeof(ctypes.c_ubyte) + handle_alignment - 1)
                               // handle_alignment) * handle_alignment
                root_value = ctypes.c_void_p.from_address(buffer_address + root_offset).value
                length_offset = root_offset + ctypes.sizeof(ctypes.c_void_p)
                facts["root_directory_matches_opened_parent"] = (
                    len(opened) > 1 and root_value == opened[1]
                )
                facts["replace_if_exists"] = bool(
                    ctypes.c_ubyte.from_address(buffer_address).value
                )
                facts["filename_length_bytes"] = int(
                    ctypes.c_uint32.from_address(buffer_address + length_offset).value
                )
            except (AttributeError, TypeError, ValueError):
                facts["rename_information_probe"] = "unavailable"
            _record(name, context, **facts)
            if status != 0 and len(opened) >= 2:
                kernel32 = _real_windll("kernel32", use_last_error=True)
                get_info = kernel32.GetFileInformationByHandle
                from ctypes import wintypes

                get_info.argtypes = (wintypes.HANDLE, wintypes.LPVOID)
                get_info.restype = wintypes.BOOL
                for role, handle in zip(("source", "parent"), opened[:2]):
                    buffer = ctypes.create_string_buffer(52)
                    ok = bool(get_info(handle, buffer))
                    _record("post_nt_handle_probe", context, role=role, ok=ok,
                            **({} if ok else {"win32_error": int(ctypes.get_last_error())}))
            _opened_handles.pop(thread_id, None)
        elif name == "RtlNtStatusToDosError":
            status = int(args[0]) & 0xFFFFFFFF if args else None
            _record(name, context, ntstatus=f"0x{status:08X}" if status is not None else None,
                    win32_error=int(result))
        return result


class _LibraryProxy:
    def __init__(self, library: Any, library_name: str) -> None:
        object.__setattr__(self, "_library", library)
        object.__setattr__(self, "_library_name", library_name)

    def __getattr__(self, name: str) -> Any:
        function = getattr(self._library, name)
        if (
            self._library_name == "kernel32" and name in TRACKED_KERNEL32
        ) or (
            self._library_name == "ntdll" and name in {"NtSetInformationFile", "RtlNtStatusToDosError"}
        ):
            return _FunctionProxy(function, name)
        return function


def _observed_windll(name: Any, *args: Any, **kwargs: Any) -> Any:
    library = _real_windll(name, *args, **kwargs)
    base = str(name).replace("/", "\\").rsplit("\\", 1)[-1].casefold()
    if base.endswith(".dll"):
        base = base[:-4]
    if base in {"kernel32", "ntdll"}:
        return _LibraryProxy(library, base)
    return library


def _observed_open_osfhandle(handle: int, flags: int) -> int:
    context = _context()
    try:
        result = _real_open_osfhandle(handle, flags)
    except OSError as exc:
        if context is not None:
            _record("open_osfhandle", context, ok=False,
                    win32_error=getattr(exc, "winerror", None), errno=exc.errno)
        raise
    if context is not None:
        _record("open_osfhandle", context, ok=True)
    return result


def _observed_fstat(fd: int) -> os.stat_result:
    context = _context()
    try:
        result = _real_fstat(fd)
    except OSError as exc:
        if context is not None:
            _record("fstat", context, ok=False,
                    win32_error=getattr(exc, "winerror", None), errno=exc.errno)
        raise
    if context is not None:
        _record("fstat", context, ok=True)
    return result


def main() -> int:
    global _log_path, _real_open_osfhandle
    if len(sys.argv) != 2:
        print(json.dumps({"error": "expected one unittest method name"}))
        return 2
    log_value = os.environ.get("ZD_V03B_TRACE_LOG")
    if not log_value:
        print(json.dumps({"error": "ZD_V03B_TRACE_LOG is required"}))
        return 2
    root = Path.cwd()
    _log_path = Path(log_value)
    if _log_path.exists():
        print(json.dumps({"error": "trace log already exists"}))
        return 2
    _log_path.parent.mkdir(parents=True, exist_ok=True)

    blobs = {}
    for path in EXPECTED_BLOBS:
        blobs[path] = subprocess.check_output(
            ["git", "rev-parse", f"HEAD:{path}"], cwd=root, text=True,
        ).strip()
    if blobs != EXPECTED_BLOBS:
        print(json.dumps({"error": "source or test blob differs from diagnostic baseline"}))
        return 3

    sys.path.insert(0, str(root / "src"))
    sys.path.insert(0, str(root / "tests"))
    ctypes.WinDLL = _observed_windll
    import msvcrt

    _real_open_osfhandle = msvcrt.open_osfhandle
    msvcrt.open_osfhandle = _observed_open_osfhandle
    os.fstat = _observed_fstat

    import test_v03b

    all_tests = sys.argv[1] == "--all"
    if all_tests:
        suite = unittest.defaultTestLoader.loadTestsFromTestCase(test_v03b.FileSkillsTests)
    else:
        suite = unittest.defaultTestLoader.loadTestsFromName(
            f"FileSkillsTests.{sys.argv[1]}", test_v03b,
        )

    class TracedResult(unittest.TextTestResult):
        def startTest(self, test: unittest.TestCase) -> None:
            global _current_test
            _current_test = test._testMethodName
            super().startTest(test)

        def stopTest(self, test: unittest.TestCase) -> None:
            global _current_test
            super().stopTest(test)
            _current_test = None

    result = unittest.TextTestRunner(
        stream=open(os.devnull, "w", encoding="utf-8"), verbosity=0,
        resultclass=TracedResult,
    ).run(suite)
    print(json.dumps({
        "test": "all" if all_tests else sys.argv[1],
        "run": result.testsRun,
        "failures": len(result.failures),
        "errors": len(result.errors),
        "skipped": len(result.skipped),
        "successes": result.testsRun - len(result.failures) - len(result.errors) - len(result.skipped),
        "trace_events": _sequence,
    }, sort_keys=True))
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
