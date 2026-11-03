"""Create synthetic schema-v12/v3/v1 data only inside the G6A smoke sandbox.

This helper refuses non-Windows platforms and refuses to run unless the parent
PowerShell launcher supplied a fresh, marked path beneath the user's TEMP.
It never chooses or opens the normal %LOCALAPPDATA% directory on its own.
"""

from __future__ import annotations

import json
import os
import sqlite3
import sys
import tempfile
import uuid
from pathlib import Path

from super_brain.config import default_data_dir
from super_brain.personal_knowledge import PersonalKnowledgeService
from super_brain.personal_skill_templates import PersonalSkillTemplateStore
from super_brain.storage import LocalStore

MARKER_NAME = ".superbrain-g6a-test-owned"
MARKER_TEXT = "SB-008B-G6A isolated synthetic test data; not user production data.\n"


def _within(child: Path, parent: Path) -> bool:
    try:
        child.resolve(strict=True).relative_to(parent.resolve(strict=True))
        return True
    except (OSError, ValueError):
        return False


def _planned_within(child: Path, parent: Path) -> bool:
    try:
        child.resolve(strict=False).relative_to(parent.resolve(strict=True))
        return True
    except (OSError, ValueError):
        return False


def seed() -> dict[str, object]:
    if sys.platform != "win32":
        raise RuntimeError("This seed helper is only for a Windows isolated smoke test.")
    local_app_data = os.environ.get("LOCALAPPDATA")
    test_root_value = os.environ.get("SB_G6A_TEST_ROOT")
    if not local_app_data or not test_root_value:
        raise RuntimeError("Isolated test environment variables are missing.")

    temp_root = Path(tempfile.gettempdir())
    test_root = Path(test_root_value)
    marker = test_root / MARKER_NAME
    if not _within(test_root, temp_root) or not marker.is_file():
        raise RuntimeError("Test root is not a marked directory beneath the system TEMP folder.")
    if marker.read_text(encoding="utf-8") != MARKER_TEXT:
        raise RuntimeError("Test root marker does not match; refusing to write.")
    local_app_data_path = Path(local_app_data)
    if (local_app_data_path.exists() or local_app_data_path.is_symlink()
            or not _planned_within(local_app_data_path, test_root)):
        raise RuntimeError("LOCALAPPDATA does not resolve inside the isolated test root.")

    data_dir = default_data_dir()
    expected = Path(local_app_data) / "SuperBrain"
    if data_dir.resolve(strict=False) != expected.resolve(strict=False):
        raise RuntimeError("Application data path does not match this process's isolated LOCALAPPDATA.")
    if data_dir.exists() or data_dir.is_symlink():
        raise RuntimeError("Isolated application data directory already exists; refusing to reuse it.")
    local_app_data_path.mkdir(parents=False, exist_ok=False)
    if local_app_data_path.is_symlink() or not _within(local_app_data_path, test_root):
        raise RuntimeError("Isolated LOCALAPPDATA path changed or escaped the test root.")
    data_dir.mkdir(parents=False, exist_ok=False)

    main_database = data_dir / "super-brain.sqlite3"
    store = LocalStore(main_database)
    try:
        if store.schema_version != 12:
            raise RuntimeError("Synthetic main database did not initialize at schema v12.")
    finally:
        store.close()

    private_service = PersonalKnowledgeService(main_database, data_dir)
    private_service.save_note(
        "G6A 合成测试闪记", "SYNTHETIC G6A TEST NOTE — do not use real personal content.",
        ("G6A",), note_id=str(uuid.uuid4()),
    )
    connection = sqlite3.connect(private_service.database_path)
    try:
        private_version = int(connection.execute("PRAGMA user_version").fetchone()[0])
    finally:
        connection.close()

    template_store = PersonalSkillTemplateStore(data_dir)
    with template_store._lock:
        template_store._write_locked([])
    template_payload = json.loads(template_store.path.read_text(encoding="utf-8"))
    template_version = template_payload.get("schema_version")
    if template_version != 1:
        raise RuntimeError("Synthetic skill template file did not initialize at version 1.")

    files = (main_database, private_service.database_path, template_store.path)
    if not all(_within(path, test_root) for path in files):
        raise RuntimeError("A synthetic data file escaped the isolated test root.")
    return {
        "main_schema": 12,
        "private_schema": private_version,
        "template_schema": template_version,
        "synthetic_note_created": True,
        "all_test_files_inside_temp_sandbox": True,
    }


def main() -> int:
    try:
        result = seed()
    except Exception as exc:
        print(json.dumps({"status": "BLOCKED", "reason_category": type(exc).__name__}))
        return 2
    print(json.dumps({"status": "READY", **result}, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
