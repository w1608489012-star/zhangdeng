from __future__ import annotations
import ctypes
import json
import os
import sys
import time
from pathlib import Path

LOG_PATH = os.environ.get("ZD_RENAME_DIAG_LOG")
if not LOG_PATH:
    raise SystemExit("Set ZD_RENAME_DIAG_LOG to a file inside the unique UAT temp directory.")
log_path = Path(LOG_PATH)
log_path.parent.mkdir(parents=True, exist_ok=True)
_real_windll = ctypes.WinDLL
_io_status_offset = (
    (ctypes.sizeof(ctypes.c_int32) + ctypes.alignment(ctypes.c_size_t) - 1)
    // ctypes.alignment(ctypes.c_size_t)
) * ctypes.alignment(ctypes.c_size_t)

def record(row: dict) -> None:
    with log_path.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
    print("RENAME_DIAG " + json.dumps(row, ensure_ascii=False, sort_keys=True), flush=True)

class ForwardedNtSetInformationFile:
    def __init__(self, function, ntdll):
        self._function = function
        self._ntdll = ntdll
    @property
    def argtypes(self): return self._function.argtypes
    @argtypes.setter
    def argtypes(self, value): self._function.argtypes = value
    @property
    def restype(self): return self._function.restype
    @restype.setter
    def restype(self, value): self._function.restype = value
    def __call__(self, *args):
        status = int(self._function(*args))
        io_ptr = ctypes.cast(args[1], ctypes.c_void_p).value
        io_status = int(ctypes.c_int32.from_address(io_ptr).value)
        information = int(ctypes.c_size_t.from_address(io_ptr + _io_status_offset).value)
        dos = int(self._ntdll.RtlNtStatusToDosError(ctypes.c_int32(status).value))
        record({
            "event": "NtSetInformationFile",
            "file_information_class": int(args[4]),
            "ntstatus": f"0x{status & 0xffffffff:08X}",
            "io_status_block_status": f"0x{io_status & 0xffffffff:08X}",
            "io_status_block_information": information,
            "win32_error": dos,
            "status_semantics": "raw return and IO_STATUS_BLOCK captured; handles and paths omitted",
        })
        return status

class NtdllProxy:
    def __init__(self, library):
        self._library = library
        self._wrapped = None
    def __getattr__(self, name):
        if name == "NtSetInformationFile":
            if self._wrapped is None:
                self._wrapped = ForwardedNtSetInformationFile(self._library.NtSetInformationFile, self._library)
            return self._wrapped
        return getattr(self._library, name)

def observed_windll(name, *args, **kwargs):
    library = _real_windll(name, *args, **kwargs)
    if str(name).lower() == "ntdll":
        return NtdllProxy(library)
    return library

ctypes.WinDLL = observed_windll
if __name__ == "__main__":
    try:
        import pytest
    except ImportError as exc:
        raise SystemExit(f"pytest is unavailable; do not install during UAT: {exc}")
    record({
        "event": "diagnostic_start",
        "python": sys.version.split()[0],
        "pointer_bits": ctypes.sizeof(ctypes.c_void_p) * 8,
        "windows_build": sys.getwindowsversion().build,
        "time_local": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "source_sha_note": "verify with git rev-parse HEAD before running; expected 642ce369793429629a29170f8dd5978396dc5760 (product code)",
    })
    result = int(pytest.main(sys.argv[1:]))
    record({"event": "diagnostic_end", "pytest_exit_code": result})
    raise SystemExit(result)
