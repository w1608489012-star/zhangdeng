from __future__ import annotations

import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from PySide6 import __version__ as pyside_version
from PySide6.QtCore import qVersion


ROOT = Path(__file__).resolve().parents[3]
PYTHON = Path(sys.executable)
QMLLINT = PYTHON.parent.parent / "Lib/site-packages/PySide6/qmllint.exe"
OUTPUT = Path(__file__).with_name("static_validation_results.txt")
ENV = os.environ.copy()
ENV["PYTHONUTF8"] = "1"
checks = []


def run(label: str, argv: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(argv, cwd=ROOT, env=ENV, capture_output=True,
                          text=True, encoding="utf-8", errors="replace", timeout=90)


checks.append(("git diff --check", run("diff-check", ["git", "diff", "--check"])))
checks.append(("Python bytecode compile (not pytest)", run("py_compile", [
    str(PYTHON), "-m", "py_compile",
    "v2/app/domain/favorites.py",
    "v2/app/domain/ui_feature_commands.py",
    "v2/construction/def09_evidence/build_def09_matrix.py",
    "v2/construction/def09_evidence/run_static_checks.py",
    "v2/construction/def09_evidence/runtime_probe/run_status_probe.py",
    "v2/construction/def09_evidence/runtime_probe/run_all_status_probes.py",
])))
checks.append(("qmllint AllFeaturesPage.qml", run("qmllint", [
    str(QMLLINT), "v2/app/qml/pages/AllFeaturesPage.qml",
])))

lines = [
    "DEF-09 targeted static checks",
    f"utc={datetime.now(timezone.utc).isoformat()}",
    f"python={sys.version.split()[0]} path={PYTHON}",
    f"pyside6={pyside_version} qt={qVersion()}",
    "scope=syntax/lint only; no formal pytest, EE01 or static_only execution",
]
failed = False
for label, result in checks:
    warning_count = len(re.findall(r"(?m)^Warning:", result.stdout + result.stderr))
    lines.extend([
        f"\n=== {label} exit={result.returncode} warnings={warning_count} ===",
        result.stdout.rstrip(),
        result.stderr.rstrip(),
    ])
    if result.returncode:
        failed = True
OUTPUT.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
print(f"result_file={OUTPUT}")
for label, result in checks:
    warning_count = len(re.findall(r"(?m)^Warning:", result.stdout + result.stderr))
    print(f"CHECK {label}: exit={result.returncode} warnings={warning_count}")
if failed:
    raise SystemExit(1)
