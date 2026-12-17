from __future__ import annotations

import ctypes
from ctypes import wintypes
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import shutil
import sys
import tempfile
import time

HERE = Path(__file__).resolve()
APP_ROOT = HERE.parents[2] / "app"
V1_SRC = HERE.parents[3] / "src"
sys.path.insert(0, str(APP_ROOT))
sys.path.insert(0, str(V1_SRC))

from domain.device_history import DeviceHistoryService  # noqa: E402
from super_brain.models import Sample  # noqa: E402
from super_brain.storage import LocalStore  # noqa: E402


class _ProcessMemoryCountersEx(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
        ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t),
        ("PrivateUsage", ctypes.c_size_t),
    ]


class _FileTime(ctypes.Structure):
    _fields_ = [("low", wintypes.DWORD), ("high", wintypes.DWORD)]


def _resources() -> dict:
    if sys.platform != "win32":
        return {}
    kernel32 = ctypes.WinDLL("kernel32.dll", use_last_error=True)
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    handle = kernel32.GetCurrentProcess()
    counters = _ProcessMemoryCountersEx()
    counters.cb = ctypes.sizeof(counters)
    psapi = ctypes.WinDLL("Psapi.dll", use_last_error=True)
    psapi.GetProcessMemoryInfo.argtypes = [
        wintypes.HANDLE,
        ctypes.POINTER(_ProcessMemoryCountersEx),
        wintypes.DWORD,
    ]
    psapi.GetProcessMemoryInfo.restype = wintypes.BOOL
    ok = psapi.GetProcessMemoryInfo(handle, ctypes.byref(counters), counters.cb)
    created, exited, kernel, user = _FileTime(), _FileTime(), _FileTime(), _FileTime()
    kernel32.GetProcessTimes.argtypes = [
        wintypes.HANDLE,
        ctypes.POINTER(_FileTime), ctypes.POINTER(_FileTime),
        ctypes.POINTER(_FileTime), ctypes.POINTER(_FileTime),
    ]
    kernel32.GetProcessTimes.restype = wintypes.BOOL
    kernel32.GetProcessTimes(
        handle, ctypes.byref(created), ctypes.byref(exited), ctypes.byref(kernel), ctypes.byref(user)
    )
    to_seconds = lambda value: ((value.high << 32) | value.low) / 10_000_000
    return {
        "process_resource_api_ok": bool(ok),
        "process_peak_working_set_bytes": int(counters.PeakWorkingSetSize) if ok else None,
        "process_working_set_bytes": int(counters.WorkingSetSize) if ok else None,
        "process_cpu_seconds": to_seconds(kernel) + to_seconds(user),
    }


SAMPLE_COUNT = 12_000
start = datetime(2026, 11, 18, tzinfo=timezone.utc)
temporary = Path(tempfile.mkdtemp(prefix="device-core03-perf-"))
store = None
try:
    before = _resources()
    database = temporary / "synthetic-isolated.sqlite3"
    store = LocalStore(database)
    for index in range(SAMPLE_COUNT):
        collected = start + timedelta(seconds=index * 10)
        store.record_sample(Sample(
            collected_at=collected,
            monotonic_seconds=float(index * 10),
            cpu_name="Synthetic CPU",
            cpu_percent=float(index % 100),
            cpu_frequency_ghz=2.4,
            memory_total_bytes=8 * 1024**3,
            memory_percent=float(index % 80),
            power_state="plugged_in" if index % 1200 < 600 else "unplugged",
        ))
    store.close()
    store = None
    started = time.perf_counter()
    snapshot = DeviceHistoryService(database).load_snapshot()
    wall_ms = (time.perf_counter() - started) * 1000
    summary = snapshot["summary"]
    after = _resources()
    print(json.dumps({
        "dataset": "synthetic temporary SQLite",
        "sample_count": summary["sample_count"],
        "display_points": summary["sample_series_count"],
        "display_point_limit": 1000,
        "series_limited": summary["sample_series_limited"],
        "service_reported_read_ms": summary["read_duration_ms"],
        "measured_load_snapshot_ms": wall_ms,
        "process_peak_working_set_bytes": after.get("process_peak_working_set_bytes"),
        "process_cpu_delta_seconds": round(
            after.get("process_cpu_seconds", 0) - before.get("process_cpu_seconds", 0), 4
        ),
        "application_window_or_rendering": "not run; programmatic read only",
    }, ensure_ascii=False, separators=(",", ":")), flush=True)
finally:
    if store is not None:
        store.close()
    for attempt in range(12):
        try:
            shutil.rmtree(temporary)
            break
        except PermissionError:
            if attempt == 11:
                raise
            time.sleep(0.1)
