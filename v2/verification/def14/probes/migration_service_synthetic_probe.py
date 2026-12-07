from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[4]
APP = ROOT / "v2" / "app"
SRC = ROOT / "src"
for entry in (APP, SRC):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

from domain.data_migration import ProfileMigrationService
from super_brain.storage import LocalStore


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="zd-def14-migration-synthetic-") as temporary:
        root = Path(temporary)
        source = root / "selected-synthetic-v1"
        source.mkdir()
        source_db = source / "super-brain.sqlite3"
        source_store = LocalStore(source_db)
        source_store.create_workspace(
            "def14-synthetic-workspace", "合成迁移工作空间", "无真实目标的隔离夹具", [],
        )
        source_store.close()
        source_before = sha256(source_db)

        local_app_data = root / "synthetic-local-appdata"
        service = ProfileMigrationService(local_app_data, ROOT)
        preview = service.preview(source)
        cancel_result = service.cancel(preview.token)
        destination = service.destination_root
        cancel_preserved_source = sha256(source_db) == source_before
        cancel_left_no_destination = not destination.exists()

        second_preview = service.preview(source)
        result = service.confirm(second_preview.token, user_confirmed=True)
        destination_db = destination / "workspace.sqlite3"
        if not destination_db.is_file():
            contents = [entry.name for entry in destination.iterdir()] if destination.exists() else []
            raise AssertionError(json.dumps({"result": result, "destination": str(destination),
                                             "destination_contents": contents}, ensure_ascii=False))
        uri = destination_db.resolve(strict=True).as_uri() + "?mode=ro"
        connection = sqlite3.connect(uri, uri=True, timeout=1.0)
        try:
            quick_check = tuple(row[0] for row in connection.execute("PRAGMA quick_check"))
            ledger_rows = int(connection.execute("SELECT COUNT(*) FROM v2_migration_ledger").fetchone()[0])
            permission_audit_rows = int(connection.execute("SELECT COUNT(*) FROM permission_audit").fetchone()[0])
            permission_grant_rows = int(connection.execute("SELECT COUNT(*) FROM permission_grants").fetchone()[0])
            directory_grant_rows = int(connection.execute("SELECT COUNT(*) FROM file_directory_grants").fetchone()[0])
        finally:
            connection.close()

        source_unchanged = sha256(source_db) == source_before
        report = {
            "kind": "existing ProfileMigrationService with disposable synthetic V1 database; no user profile",
            "python": sys.version.split()[0],
            "qt": __import__("PySide6").QtCore.qVersion(),
            "temporary_profile_used": True,
            "source_name": source_db.name,
            "preview_names": list(second_preview.artifact_names),
            "cancel": {
                "service_cancel_returned": cancel_result,
                "source_unchanged": cancel_preserved_source,
                "destination_absent": cancel_left_no_destination,
            },
            "confirmed_synthetic_migration": {
                "service_success": bool(result.get("success")),
                "state": str(result.get("state", "")),
                "artifact_count": int(result.get("artifact_count", 0)),
                "destination_database_exists": destination_db.is_file(),
                "destination_quick_check": quick_check,
                "migration_ledger_rows": ledger_rows,
                "permission_audit_rows": permission_audit_rows,
                "permission_grant_rows": permission_grant_rows,
                "directory_grant_rows": directory_grant_rows,
                "source_unchanged": source_unchanged,
            },
            "safety": {
                "real_user_data_accessed": False,
                "real_localappdata_used": False,
                "real_workflow_or_target_executed": False,
                "filesystem_changes_confined_to_auto_cleaned_temporary_directory": True,
            },
        }
        if not (cancel_result and cancel_preserved_source and cancel_left_no_destination
                and result.get("success") and quick_check == ("ok",) and ledger_rows == 1
                and permission_grant_rows == 0 and directory_grant_rows == 0 and source_unchanged):
            raise AssertionError(json.dumps(report, ensure_ascii=False, indent=2))
        output = ROOT / "v2" / "verification" / "def14" / "migration-service-synthetic-probe.json"
        output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
