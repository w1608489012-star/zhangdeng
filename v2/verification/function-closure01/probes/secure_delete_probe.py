from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[4]
APP = ROOT / "v2" / "app"
sys.path.insert(0, str(APP))

from domain.data_migration import ProfileMigrationService

BASELINE = "3bcd3d27855ca5ff62b2d9d3f9aed725bc5d33ce"
MARKER = ("SYNTHETIC_INDEXED_BODY_DO_NOT_RETAIN_" + "x" * 2400).encode("ascii")
MARKER_SENTINEL = b"SYNTHETIC_INDEXED_BODY_DO_NOT_RETAIN_"


def load_baseline_service(folder: Path):
    raw = subprocess.run(
        ["git", "show", f"{BASELINE}:v2/app/domain/data_migration.py"],
        cwd=ROOT, check=True, capture_output=True,
    ).stdout
    module_path = folder / "baseline_data_migration.py"
    module_path.write_bytes(raw)
    spec = importlib.util.spec_from_file_location("baseline_data_migration", module_path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module.ProfileMigrationService


def make_db(path: Path) -> None:
    connection = sqlite3.connect(path)
    try:
        connection.execute("PRAGMA page_size=512")
        connection.execute("PRAGMA secure_delete=OFF")
        connection.executescript("""
            CREATE TABLE flash_notes (
                note_id TEXT PRIMARY KEY, title TEXT NOT NULL, body TEXT NOT NULL
            );
            CREATE TABLE directory_index_consents (
                directory_id INTEGER PRIMARY KEY, state TEXT NOT NULL
            );
            CREATE TABLE indexed_text_files (
                directory_id INTEGER NOT NULL, relative_path TEXT NOT NULL,
                file_name TEXT NOT NULL, body TEXT NOT NULL, identity_json TEXT NOT NULL,
                file_size INTEGER NOT NULL, modified_ns INTEGER NOT NULL,
                indexed_at_utc TEXT NOT NULL,
                PRIMARY KEY(directory_id, relative_path)
            );
            PRAGMA user_version=7;
        """)
        connection.execute("INSERT INTO flash_notes VALUES (?,?,?)", ("note-1", "keep", "KEEP_NOTE_BODY"))
        connection.execute("INSERT INTO directory_index_consents VALUES (?,?)", (1, "complete"))
        connection.execute(
            "INSERT INTO indexed_text_files VALUES (?,?,?,?,?,?,?,?)",
            (1, "synthetic.txt", "synthetic.txt", MARKER.decode("ascii"), "{}", len(MARKER), 1, "2026-12-08T00:00:00Z"),
        )
        connection.commit()
    finally:
        connection.close()


def run_one(service_type, path: Path, *, force_default_off: bool = False) -> dict[str, object]:
    make_db(path)
    before = hashlib.sha256(path.read_bytes()).hexdigest()
    original_connect = sqlite3.connect
    observed_settings: list[int] = []

    def tracked_connect(*args, **kwargs):
        connection = original_connect(*args, **kwargs)
        if force_default_off:
            connection.execute("PRAGMA secure_delete=OFF")
        observed_settings.append(int(connection.execute("PRAGMA secure_delete").fetchone()[0]))
        return connection

    sqlite3.connect = tracked_connect
    try:
        facts = service_type._normalize_private_authorizations(path)
    finally:
        sqlite3.connect = original_connect
    after_bytes = path.read_bytes()
    verify = sqlite3.connect(path)
    try:
        result = {
            "normalization": facts,
            "effective_secure_delete_when_target_opened": observed_settings,
            "synthetic_body_sentinel_remaining_in_active_database": MARKER_SENTINEL in after_bytes,
            "notes_count": int(verify.execute("SELECT COUNT(*) FROM flash_notes").fetchone()[0]),
            "notes_body": str(verify.execute("SELECT body FROM flash_notes").fetchone()[0]),
            "consent_count": int(verify.execute("SELECT COUNT(*) FROM directory_index_consents").fetchone()[0]),
            "indexed_file_count": int(verify.execute("SELECT COUNT(*) FROM indexed_text_files").fetchone()[0]),
            "user_version": int(verify.execute("PRAGMA user_version").fetchone()[0]),
            "database_file_sha256_before_after": [before, hashlib.sha256(after_bytes).hexdigest()],
            "journal_sidecars_after_close": sorted(p.name for p in path.parent.glob(path.name + "-*")),
            "quick_check": [str(row[0]) for row in verify.execute("PRAGMA quick_check").fetchall()],
        }
        return result
    finally:
        verify.close()


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="zd-fc01-secure-delete-") as temp:
        folder = Path(temp)
        baseline = load_baseline_service(folder)
        red = run_one(baseline, folder / "red.sqlite3", force_default_off=True)
        green = run_one(ProfileMigrationService, folder / "green.sqlite3")
        compile_db = sqlite3.connect(":memory:")
        try:
            compile_options = [str(row[0]) for row in compile_db.execute(
                "PRAGMA compile_options").fetchall() if "SECURE_DELETE" in str(row[0])]
        finally:
            compile_db.close()
        output = {
            "probe": "FC01-D active target private database secure_delete",
            "baseline_commit": BASELINE,
            "sqlite_version": sqlite3.sqlite_version,
            "sqlite_compile_options": compile_options,
            "red_default_off_contract_fail": (
                red["effective_secure_delete_when_target_opened"] == [0]
                and red["synthetic_body_sentinel_remaining_in_active_database"]
            ),
            "synthetic_only": True,
            "red": red,
            "green": green,
            "green_contract_pass": (
                green["normalization"].get("secure_delete_enabled") is True
                and not green["synthetic_body_sentinel_remaining_in_active_database"]
                and green["notes_count"] == 1
                and green["notes_body"] == "KEEP_NOTE_BODY"
                and green["consent_count"] == 0
                and green["indexed_file_count"] == 0
                and green["user_version"] == 7
                and green["quick_check"] == ["ok"]
            ),
        }
        print(json.dumps(output, ensure_ascii=False, indent=2, sort_keys=True))
        if output["red_default_off_contract_fail"] is not True or output["green_contract_pass"] is not True:
            raise SystemExit(1)


if __name__ == "__main__":
    main()
