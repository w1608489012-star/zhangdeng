"""Real subprocess termination against test-owned SQLite sidecars only."""
from __future__ import annotations

from pathlib import Path
import subprocess
import sys

from domain.file_organization_store import FileOrganizationStore


def _child_code(app_root: str, database_path: str, profile_id: str, sql: str) -> str:
    return (
        "import os,sys; sys.path.insert(0, " + repr(app_root) + "); "
        "from domain.file_organization_store import FileOrganizationStore; "
        "store=FileOrganizationStore(" + repr(database_path) + ", " + repr(profile_id) + "); "
        "connection=store._connect_raw(); connection.execute('BEGIN IMMEDIATE'); "
        "connection.execute(" + repr(sql) + "); os._exit(79)"
    )


def _run_crashing_child(app_root: Path, database_path: Path, profile_id: str, sql: str):
    return subprocess.run(
        [sys.executable, "-c", _child_code(str(app_root), str(database_path), profile_id, sql)],
        capture_output=True, text=True, encoding="utf-8", timeout=20,
    )


def test_os_exit_rolls_back_uncommitted_sidecar_transaction(test_root):
    profile_dir = test_root / "profile-real-process-crash"
    profile_dir.mkdir()
    sidecar = profile_dir / FileOrganizationStore.DATABASE_NAME
    store = FileOrganizationStore(sidecar, "crash-profile")
    initial = int(store.query("SELECT revision FROM organize_skill_state WHERE skill_id='file.organize'")[0][0])
    store.checkpoint_and_close()

    app_root = Path(__import__("os").environ["ZD_PRODUCT_REPO"]) / "v2" / "app"
    child = _run_crashing_child(
        app_root, sidecar, "crash-profile",
        "UPDATE organize_skill_state SET revision=revision+1 WHERE skill_id='file.organize'",
    )
    assert child.returncode == 79, child.stderr

    reopened = FileOrganizationStore(sidecar, "crash-profile")
    try:
        after = int(reopened.query(
            "SELECT revision FROM organize_skill_state WHERE skill_id='file.organize'"
        )[0][0])
        assert after == initial
    finally:
        reopened.checkpoint_and_close()


def test_process_exit_cannot_commit_false_resolution_of_unknown(test_root, grant_factory,
                                                                seed_plan_factory):
    # The child modifies only this synthetic sidecar and exits before COMMIT.
    from domain.file_organization_permissions import FileOrganizationPermissions
    profile_dir = test_root / "profile-unknown-process-crash"
    profile_dir.mkdir()
    store = FileOrganizationStore(profile_dir / FileOrganizationStore.DATABASE_NAME,
                                  "unknown-crash-profile")
    permissions = FileOrganizationPermissions(store)
    permissions.set_skill_enabled(True, user_confirmed=True)
    source = permissions.grant_directory(grant_factory("unknown-crash-source"), permissions.SOURCE,
                                         recursive_scope=True, user_confirmed=True)
    destination = permissions.grant_directory(
        grant_factory("unknown-crash-destination", volume="0000000000000002"),
        permissions.DESTINATION, recursive_scope=False, user_confirmed=True)
    plan_id = seed_plan_factory(store, source, destination, "unknown")
    sidecar = store.path
    profile_id = store.profile_id
    store.checkpoint_and_close()

    app_root = Path(__import__("os").environ["ZD_PRODUCT_REPO"]) / "v2" / "app"
    child = _run_crashing_child(
        app_root, sidecar, profile_id,
        "UPDATE organize_plans SET state='succeeded' WHERE plan_id=" + repr(plan_id),
    )
    assert child.returncode == 79, child.stderr

    reopened = FileOrganizationStore(sidecar, profile_id)
    try:
        row = reopened.query("SELECT state FROM organize_plans WHERE plan_id=?", (plan_id,))[0]
        assert row["state"] == "unknown"
        assert reopened.query(
            "SELECT audit_id FROM organize_audit WHERE plan_id=? AND action='plan_execution_finished'",
            (plan_id,),
        ) == []
    finally:
        reopened.checkpoint_and_close()
