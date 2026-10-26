"""Repeatable Linux observation of G5 lazy import and idle service construction.

This deliberately performs no TCP request, opens no existing user database,
and does not construct a Tk window. It is a development-environment check,
not a Windows or target-hardware performance result.
"""

from __future__ import annotations

import json
import os
import statistics
import subprocess
import sys


CHILD = r'''
import json, sys, tempfile, threading, time
from pathlib import Path

threads_before = len(threading.enumerate())
start = time.perf_counter()
import super_brain.app
app_import_ms = (time.perf_counter() - start) * 1000
local_ai_lazy_before_open = "super_brain.local_ai" not in sys.modules
threads_after_app_import = len(threading.enumerate())

start = time.perf_counter()
from super_brain.local_ai import LocalAIService
local_ai_import_ms = (time.perf_counter() - start) * 1000

with tempfile.TemporaryDirectory(prefix="sb-g5-measure-") as directory:
    database_path = Path(directory) / "must-not-be-opened.sqlite3"
    start = time.perf_counter()
    service = LocalAIService(database_path, 10)
    service_init_ms = (time.perf_counter() - start) * 1000
    assert not database_path.exists()
    assert service.enabled is False and service.busy is False
    threads_after_service_init = len(threading.enumerate())

print(json.dumps({
    "app_import_ms": round(app_import_ms, 3),
    "local_ai_lazy_before_open": local_ai_lazy_before_open,
    "local_ai_import_ms": round(local_ai_import_ms, 3),
    "idle_service_init_ms": round(service_init_ms, 3),
    "database_created_by_idle_service": database_path.exists(),
    "threads_before": threads_before,
    "threads_after_app_import": threads_after_app_import,
    "threads_after_service_init": threads_after_service_init,
}, sort_keys=True))
'''


def main() -> None:
    env = dict(os.environ)
    env["PYTHONPATH"] = "src"
    records = []
    for _ in range(9):
        result = subprocess.run(
            [sys.executable, "-c", CHILD], check=True, capture_output=True,
            text=True, env=env,
        )
        records.append(json.loads(result.stdout))
    fields = ("app_import_ms", "local_ai_import_ms", "idle_service_init_ms")
    summary = {
        field: {
            "median_ms": round(statistics.median(row[field] for row in records), 3),
            "max_ms": round(max(row[field] for row in records), 3),
        }
        for field in fields
    }
    print(json.dumps({"runs": records, "summary": summary}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
