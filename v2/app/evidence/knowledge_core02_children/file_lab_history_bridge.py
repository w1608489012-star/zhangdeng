"""Reviewed isolated child check for FILE-LAB bridge initialization."""
from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve()
APP_ROOT = HERE.parents[2]
REPOSITORY_ROOT = HERE.parents[4]
sys.path[:0] = [str(APP_ROOT), str(REPOSITORY_ROOT / "src")]

from PySide6.QtGui import QGuiApplication  # noqa: E402
from PySide6.QtQml import QQmlApplicationEngine  # noqa: E402
import main  # noqa: E402

original_load = QQmlApplicationEngine.load


def inspect_context(engine, *args):
    result = original_load(engine, *args)
    history = engine.rootContext().contextProperty("fileTaskHistory")
    assert history.enabled
    assert history.entries == []
    assert not hasattr(history, "execute")
    assert not hasattr(history, "approve")
    assert "domain.file_task_history" in sys.modules
    return result


with (
    patch.object(sys, "argv", ["main.py", "--dev-isolated-db", "--dev-file-lab"]),
    patch.object(QGuiApplication, "exec", return_value=0),
    patch.object(QQmlApplicationEngine, "load", inspect_context),
):
    assert main.main() == 0
print("explicit_file_lab_history_bridge=PASS")
