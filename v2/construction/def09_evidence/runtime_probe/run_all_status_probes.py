from __future__ import annotations

import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from PySide6 import __version__ as pyside_version
from PySide6.QtCore import qVersion


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
OUTPUT = HERE.parent / "runtime_probe_results.txt"
ENV = os.environ.copy()
ENV["QT_QPA_PLATFORM"] = "offscreen"
ENV["QT_QUICK_CONTROLS_STYLE"] = "Basic"
lines = [
    "DEF-09 offscreen QML state probe",
    f"utc={datetime.now(timezone.utc).isoformat()}",
    f"python={sys.version.split()[0]}",
    f"pyside6={pyside_version}",
    f"qt={qVersion()}",
    "mode=offscreen isolated synthetic QObject bridges; no formal app DB or real user data",
    "catalog=43 stable feature IDs per profile",
]
failed = False
for profile in ("nominal", "service_failures", "mixed_connectivity"):
    result = subprocess.run(
        [sys.executable, str(HERE / "run_status_probe.py"), profile],
        cwd=ROOT, env=ENV, capture_output=True, text=True, encoding="utf-8",
        errors="backslashreplace", timeout=60,
    )
    lines.append(f"\n=== profile={profile} exit={result.returncode} ===")
    lines.extend(result.stdout.splitlines())
    if result.stderr:
        lines.append("STDERR:")
        lines.extend(result.stderr.splitlines())
    if result.returncode:
        failed = True
OUTPUT.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
print(f"result_file={OUTPUT}")
print(f"profiles=3 failed={failed}")
print(f"matrix_rows={sum(1 for line in lines if line.startswith('PROBE MATRIX '))}")
print(f"runtime_cases={sum(1 for line in lines if line.startswith('PROBE STATUS '))}")
print(f"qml_warnings={sum(1 for line in lines if line.startswith('QML_WARNING '))}")
print(f"result_sha256={__import__('hashlib').sha256(OUTPUT.read_bytes()).hexdigest()}")
if failed:
    raise SystemExit(1)
