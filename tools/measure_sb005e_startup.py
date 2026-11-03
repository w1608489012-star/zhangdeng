"""Reproducible, local-only SB-005E import and module-initialization timings.

This is a development measurement helper. It never opens the user's database;
each diagnostic sample uses a fresh temporary schema-v10 database.
"""

from __future__ import annotations

import argparse
import os
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"


def _timed_module_import(module_name: str) -> float:
    env = os.environ.copy()
    prior = env.get("PYTHONPATH")
    env["PYTHONPATH"] = str(SRC) if not prior else os.pathsep.join((str(SRC), prior))
    code = (
        "import importlib, time; started=time.perf_counter(); "
        f"importlib.import_module({module_name!r}); "
        "print((time.perf_counter()-started)*1000)"
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=ROOT,
        env=env,
        check=True,
        stdout=subprocess.PIPE,
        text=True,
        stderr=subprocess.DEVNULL,
    )
    return float(result.stdout.strip())


def _timed_diagnostics_initialization() -> float:
    # Imports are outside the timed interval: this measures local database,
    # built-in skill initialization, service construction and one read-only run.
    from super_brain.config import write_default_config
    from super_brain.diagnostics import DiagnosticsService
    from super_brain.storage import LocalStore
    from super_brain.tasking import TaskService

    with tempfile.TemporaryDirectory(prefix="sb005e-measure-") as temporary:
        data_dir = Path(temporary)
        write_default_config(data_dir / "config.ini")
        started = time.perf_counter()
        store = LocalStore(data_dir / "super-brain.sqlite3")
        try:
            TaskService(store, 10)
            DiagnosticsService(store, data_dir).run()
        finally:
            store.close()
        return (time.perf_counter() - started) * 1000


def _summary(label: str, values: list[float]) -> None:
    print(
        f"{label}: n={len(values)}, median={statistics.median(values):.1f} ms, "
        f"min={min(values):.1f} ms, max={max(values):.1f} ms"
    )
    print("  samples_ms=" + ", ".join(f"{value:.1f}" for value in values))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples", type=int, default=9)
    args = parser.parse_args()
    if not 3 <= args.samples <= 30:
        parser.error("--samples must be between 3 and 30")
    sys.path.insert(0, str(SRC))
    print(f"Environment: {sys.version.split()[0]} / {sys.platform}")
    print("Fresh subprocess; import interval excludes interpreter startup:")
    _summary("super_brain.app import", [
        _timed_module_import("super_brain.app") for _ in range(args.samples)
    ])
    _summary("super_brain.navigation_gui import", [
        _timed_module_import("super_brain.navigation_gui") for _ in range(args.samples)
    ])
    print("Fresh temp schema-v10 DB; includes store, skill and one diagnostics initialization/run:")
    _summary(
        "diagnostics initialization",
        [_timed_diagnostics_initialization() for _ in range(args.samples)],
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
