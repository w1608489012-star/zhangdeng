"""Reviewed isolated child check for FILE-LAB adapter initialization."""
from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve()
APP_ROOT = HERE.parents[2]
REPOSITORY_ROOT = HERE.parents[4]
sys.path[:0] = [str(APP_ROOT), str(REPOSITORY_ROOT / "src")]

import main  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402
from domain.file_search import FileSearchAdapter  # noqa: E402
from domain.file_rename_preview import FileRenamePreviewAdapter  # noqa: E402

with (
    patch.object(sys, "argv", ["main.py", "--dev-isolated-db", "--dev-file-lab"]),
    patch.object(QGuiApplication, "exec", return_value=0),
    patch("domain.file_search.FileSearchAdapter", wraps=FileSearchAdapter) as search_factory,
    patch("domain.file_rename_preview.FileRenamePreviewAdapter", wraps=FileRenamePreviewAdapter) as rename_factory,
):
    assert main.main() == 0
    search_factory.assert_called_once()
    rename_factory.assert_called_once()
print("isolated_file_lab_initialization=PASS")
