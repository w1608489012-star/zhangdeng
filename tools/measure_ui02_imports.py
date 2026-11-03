"""Measure UI-02 import and static preference/catalog costs without opening Tk."""

from __future__ import annotations

import os
import statistics
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
MODULES = (
    "super_brain.control_center",
    "super_brain.ui_preferences",
    "super_brain.settings_gui",
    "super_brain.quick_control_gui",
    "super_brain.app",
)
RUNS = 9


def measure(module: str) -> list[float]:
    snippet = (
        "import time; start=time.perf_counter(); "
        f"__import__({module!r}); "
        "print((time.perf_counter()-start)*1000)"
    )
    environment = dict(os.environ)
    environment["PYTHONPATH"] = str(ROOT / "src") + os.pathsep + environment.get("PYTHONPATH", "")
    return [
        float(subprocess.check_output(
            [sys.executable, "-c", snippet], cwd=ROOT, env=environment, text=True,
        ).strip())
        for _ in range(RUNS)
    ]


def main() -> None:
    print(f"Python: {sys.version.split()[0]}")
    print(f"Platform: {sys.platform}")
    print(f"Fresh processes per module: {RUNS}")
    for module in MODULES:
        values = measure(module)
        print(f"{module}: median={statistics.median(values):.3f} ms; min={min(values):.3f} ms; max={max(values):.3f} ms")
    from super_brain.ui_preferences import DEFAULT_PREFERENCES, decode_preferences, encode_preferences
    from super_brain.control_center import search_settings

    raw = encode_preferences(DEFAULT_PREFERENCES)
    start = time.perf_counter()
    for _ in range(10000):
        decode_preferences(raw)
    elapsed = (time.perf_counter() - start) * 1000
    print(f"10000 bounded preference decodes: {elapsed:.3f} ms total; {elapsed / 10000:.4f} ms/decode")
    start = time.perf_counter()
    for _ in range(10000):
        search_settings("深色主题")
    elapsed = (time.perf_counter() - start) * 1000
    print(f"10000 static setting searches: {elapsed:.3f} ms total; {elapsed / 10000:.4f} ms/query")
    print("Tk window creation, focus, and Windows GUI rendering: NOT RUN in this headless Linux environment.")


if __name__ == "__main__":
    main()
