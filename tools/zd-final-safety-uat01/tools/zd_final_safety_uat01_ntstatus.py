"""Read-only observer for NtSetInformationFile return values in synthetic tests."""

from __future__ import annotations

import ctypes
import json
import time
from pathlib import Path


_REAL_WINDLL = ctypes.WinDLL
_LOG_PATH: Path | None = None
_CURRENT_TEST: str | None = None
_LOGGING_ERROR: str | None = None
_IO_STATUS_INFORMATION_OFFSET = (
    (ctypes.sizeof(ctypes.c_int32) + ctypes.alignment(ctypes.c_size_t) - 1)
    // ctypes.alignment(ctypes.c_size_t)
) * ctypes.alignment(ctypes.c_size_t)


def install_observer(log_path: str) -> None:
    global _LOG_PATH, _LOGGING_ERROR
    candidate = Path(log_path)
    if not candidate.is_absolute() or not candidate.parent.is_dir():
        raise RuntimeError("diagnostic_log_directory_unavailable")
    _LOG_PATH = candidate
    _LOGGING_ERROR = None
    ctypes.WinDLL = _observed_windll


def set_current_test(name: str | None) -> None:
    global _CURRENT_TEST
    _CURRENT_TEST = name


def logging_error() -> str | None:
    return _LOGGING_ERROR


def restore_observer() -> None:
    ctypes.WinDLL = _REAL_WINDLL
    set_current_test(None)


def _record(row: dict) -> None:
    global _LOGGING_ERROR
    data = {
        "time_unix_ns": time.time_ns(),
        "test": _CURRENT_TEST or "unattributed",
        **row,
    }
    line = json.dumps(data, ensure_ascii=True, sort_keys=True) + "\n"
    try:
        if _LOG_PATH is None:
            raise RuntimeError("diagnostic_log_not_initialized")
        with _LOG_PATH.open("a", encoding="ascii", newline="") as stream:
            stream.write(line)
            stream.flush()
    except Exception as exc:  # Preserve the original native return value; report failure after pytest.
        _LOGGING_ERROR = type(exc).__name__
    try:
        print("RENAME_DIAG " + line.rstrip("\n"), flush=True)
    except Exception as exc:
        _LOGGING_ERROR = _LOGGING_ERROR or type(exc).__name__


class _ForwardedNtSetInformationFile:
    def __init__(self, function, ntdll):
        self._function = function
        self._ntdll = ntdll

    @property
    def argtypes(self):
        return self._function.argtypes

    @argtypes.setter
    def argtypes(self, value):
        self._function.argtypes = value

    @property
    def restype(self):
        return self._function.restype

    @restype.setter
    def restype(self, value):
        self._function.restype = value

    def __call__(self, *args):
        status = int(self._function(*args))
        try:
            io_status_ptr = ctypes.cast(args[1], ctypes.c_void_p).value
            if not io_status_ptr:
                raise RuntimeError("null_io_status_block")
            io_status = int(ctypes.c_int32.from_address(io_status_ptr).value)
            information = int(ctypes.c_size_t.from_address(
                io_status_ptr + _IO_STATUS_INFORMATION_OFFSET
            ).value)
            converter = self._ntdll.RtlNtStatusToDosError
            converter.argtypes = (ctypes.c_int32,)
            converter.restype = ctypes.c_uint32
            win32_error = int(converter(ctypes.c_int32(status).value))
            raw_class = args[4]
            information_class = int(raw_class.value if hasattr(raw_class, "value") else raw_class)
            _record({
                "event": "NtSetInformationFile",
                "file_information_class": information_class,
                "ntstatus": f"0x{status & 0xffffffff:08X}",
                "io_status_block_status": f"0x{io_status & 0xffffffff:08X}",
                "io_status_block_information": information,
                "win32_error": win32_error,
            })
        except Exception as exc:
            _record({
                "event": "NtSetInformationFile",
                "ntstatus": f"0x{status & 0xffffffff:08X}",
                "observer_error": type(exc).__name__,
            })
        return status


class _NtdllProxy:
    def __init__(self, library):
        self._library = library
        self._wrapped = None

    def __getattr__(self, name):
        if name == "NtSetInformationFile":
            if self._wrapped is None:
                self._wrapped = _ForwardedNtSetInformationFile(
                    self._library.NtSetInformationFile, self._library,
                )
            return self._wrapped
        return getattr(self._library, name)


def _observed_windll(name, *args, **kwargs):
    library = _REAL_WINDLL(name, *args, **kwargs)
    normalized = str(name).casefold()
    if normalized == "ntdll" or normalized.endswith("\\ntdll.dll"):
        return _NtdllProxy(library)
    return library
