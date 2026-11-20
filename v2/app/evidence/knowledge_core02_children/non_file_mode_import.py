"""Reviewed isolated child check for V2 mode-specific import boundaries."""
from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve()
APP_ROOT = HERE.parents[2]
REPOSITORY_ROOT = HERE.parents[4]
sys.path[:0] = [str(APP_ROOT), str(REPOSITORY_ROOT / "src")]

from PySide6.QtGui import QGuiApplication  # noqa: E402
import main  # noqa: E402

with patch.object(QGuiApplication, "exec", return_value=0):
    assert main.main() == 0
assert "domain.file_task_history" not in sys.modules
print("non_file_mode_history_adapter_import=ABSENT")
