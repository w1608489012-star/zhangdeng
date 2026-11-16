"""Regression: disposable SQLite journals must release handles for NTFS cleanup."""
from __future__ import annotations
import secrets
import tempfile
import unittest
from pathlib import Path
from tools.windows_ntfs_probe_v05 import (
    MARKER, PREFIX, OwnedCase, sqlite_recovery_semantics,
)


class SqliteHandleCleanupV08(unittest.TestCase):
    def test_temp_db_unlinkable_immediately_after_journal_check(self):
        # The case is synthetic and allocated inside a new tool-owned directory.
        # On Windows this fails if sqlite3.Connection is not explicitly closed.
        with tempfile.TemporaryDirectory(prefix=PREFIX) as dirname:
            root = Path(dirname)
            marker = secrets.token_hex(24)
            (root / MARKER).write_text(marker, encoding='ascii')
            case = OwnedCase(root, 'synthetic_sqlite_case', marker)
            sqlite_recovery_semantics(case)
            db = case.path('lab_only.sqlite3')
            self.assertTrue(db.exists())
            db.unlink()
            self.assertFalse(db.exists())


if __name__ == '__main__':
    unittest.main()
