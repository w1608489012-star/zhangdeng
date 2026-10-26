"""Measure UI-01 Python import/catalog initialization cost without opening Tk."""

from __future__ import annotations

import os
import statistics
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MODULES = ("super_brain.control_center", "super_brain.settings_gui", "super_brain.app")
RUNS = 9


def measure(module: str) -> list[float]:
    snippet = (
        "import time; start=time.perf_counter(); "
        f"__import__({module!r}); "
        "print((time.perf_counter()-start)*1000)"
    )
    environment = dict(os.environ)
    source = str(ROOT / "src")
    environment["PYTHONPATH"] = source + os.pathsep + environment.get("PYTHONPATH", "")
    values = []
    for _ in range(RUNS):
        output = subprocess.check_output(
            [sys.executable, "-c", snippet], cwd=ROOT, env=environment, text=True,
        )
        values.append(float(output.strip()))
    return values


def main() -> None:
    print(f"Python: {sys.version.split()[0]}")
    print(f"Platform: {sys.platform}")
    print(f"Runs per fresh process: {RUNS}")
    for module in MODULES:
        values = measure(module)
        print(
            f"{module}: median={statistics.median(values):.3f} ms; "
            f"min={min(values):.3f} ms; max={max(values):.3f} ms"
        )
    # The catalog is immutable module metadata; this bounds its lightweight
    # in-process query path without constructing Tk widgets or touching data.
    from super_brain.control_center import search_settings
    import time

    start = time.perf_counter()
    for _ in range(1000):
        search_settings("cpu")
    elapsed = (time.perf_counter() - start) * 1000
    print(f"1000 static setting searches: {elapsed:.3f} ms total; {elapsed / 1000:.4f} ms/query")
    print("Tk window creation and Windows GUI rendering: NOT RUN (no display / non-Windows environment).")


if __name__ == "__main__":
    main()
