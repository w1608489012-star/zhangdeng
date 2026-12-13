"""Record pytest's actual node phase outcomes to a run-owned evidence file."""
from __future__ import annotations

import json
import os
from pathlib import Path

_TARGET: Path | None = None


def pytest_configure(config):
    global _TARGET
    raw = os.environ.get("ZD_FO_NODE_EVIDENCE_PATH", "")
    root = Path(os.environ.get("ZD_FO_EVIDENCE_ROOT", "")).resolve()
    if not raw or not root.is_dir():
        raise RuntimeError("node evidence output must be explicitly rooted in a run directory")
    target = Path(raw).resolve()
    if target.parent != root or target.name != "pytest-node-results.jsonl":
        raise RuntimeError("node evidence output escapes the current candidate run")
    if target.exists() or target.is_symlink():
        raise RuntimeError("node evidence output must be a new regular file")
    _TARGET = target


def pytest_runtest_logreport(report):
    target = _TARGET
    if target is None:
        return
    record = {
        "nodeid": report.nodeid,
        "when": report.when,
        "outcome": report.outcome,
        "duration_seconds": float(report.duration),
        "longrepr_type": type(report.longrepr).__name__ if report.failed else None,
        "wasxfail": bool(getattr(report, "wasxfail", False)),
    }
    with target.open("a", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(record, sort_keys=True, ensure_ascii=False) + "\n")
