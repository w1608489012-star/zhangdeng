"""Subprocess crash boundaries over test-owned sidecar files only."""
from __future__ import annotations

import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import uuid

from domain.file_organization_permissions import FileOrganizationPermissions
from domain.file_organization_store import FileOrganizationStore


def _valid_claim_fixture(store, source, destination):
    """Create a ready plan through actual planning/review/confirmation methods."""
    from _synthetic_plan import prepare_ready_plan
    plan_id, ticket_hash, planner = prepare_ready_plan(
        store, FileOrganizationPermissions(store), source, destination
    )
    plan, items = planner._load_plan(plan_id)
    assert str(plan["state"]) == "ready"
    assert str(plan["ticket_hash_sha256"]) == ticket_hash
    assert items and str(items[0]["state"]) == "planned"
    return plan_id, ticket_hash


def _create_profile(test_root, subdir, profile_id):
    case_dir = test_root / subdir
    case_dir.mkdir()
    profile_dir = case_dir / profile_id
    profile_dir.mkdir()
    return FileOrganizationStore(profile_dir / FileOrganizationStore.DATABASE_NAME, profile_id)


def test_fr01_real_executor_claim_interrupted_before_commit(
    test_root, grant_factory
):
    profile_id = "tg01-" + uuid.uuid4().hex
    store = _create_profile(test_root, "profile-fr01-claim", profile_id)
    permissions = FileOrganizationPermissions(store)
    permissions.set_skill_enabled(True, user_confirmed=True)
    source = permissions.grant_directory(
        grant_factory("fr01-source"), permissions.SOURCE,
        recursive_scope=True, user_confirmed=True,
    )
    destination = permissions.grant_directory(
        grant_factory("fr01-destination", volume=source.volume_serial_hex),
        permissions.DESTINATION, recursive_scope=True, user_confirmed=True,
    )
    plan_id, ticket_hash = _valid_claim_fixture(store, source, destination)
    sidecar = store.path
    store.checkpoint_and_close()

    helper = Path(os.environ["ZD_TG01_HELPER_ROOT"]) / "file_org_sidecar_crash_child.py"
    command = [
        sys.executable, str(helper), "--root", str(test_root),
        "--marker", os.environ["ZD_FO_TEST_MARKER"],
        "--profile-id", profile_id, "--plan-id", plan_id,
        "--scenario", "claim_precommit", "--ticket-hash", ticket_hash,
    ]
    child = subprocess.run(
        command, cwd=Path(os.environ["ZD_PRODUCT_REPO"]), shell=False,
        capture_output=True, text=True, encoding="utf-8", timeout=20,
    )
    assert child.returncode == 79, child.stderr
    boundary = test_root / ".tg01-fr01-claim-boundary-hit"
    assert boundary.is_file()
    assert boundary.read_text(encoding="ascii") == (
        "executor._claim UPDATE reached before transaction commit"
    )
    # Independent SQLite and product-store reads prove the actual _claim
    # transaction did not persist a partial running claim.
    with sqlite3.connect(sidecar) as connection:
        plan = connection.execute(
            "SELECT state,claimed_at_utc FROM organize_plans WHERE plan_id=?", (plan_id,)
        ).fetchone()
        claimed_audits = connection.execute(
            "SELECT COUNT(*) FROM organize_audit WHERE plan_id=? "
            "AND action='execution_ticket_claimed'", (plan_id,)
        ).fetchone()[0]
        assert plan == ("ready", None)
        assert claimed_audits == 0
    reopened = FileOrganizationStore(sidecar, profile_id)
    try:
        observed = reopened.query(
            "SELECT state,claimed_at_utc FROM organize_plans WHERE plan_id=?", (plan_id,)
        )[0]
        assert (observed["state"], observed["claimed_at_utc"]) == ("ready", None)
    finally:
        reopened.checkpoint_and_close()


def test_fr08_child_exit_preserves_unknown_in_synthetic_sqlite_only(
    test_root, grant_factory, seed_plan_factory, seed_item_factory
):
    profile_id = "tg01-" + uuid.uuid4().hex
    store = _create_profile(test_root, "profile-fr08-unknown", profile_id)
    permissions = FileOrganizationPermissions(store)
    permissions.set_skill_enabled(True, user_confirmed=True)
    source = permissions.grant_directory(
        grant_factory("fr08-source"), permissions.SOURCE,
        recursive_scope=True, user_confirmed=True,
    )
    destination = permissions.grant_directory(
        grant_factory("fr08-destination", volume="0000000000000002"),
        permissions.DESTINATION, recursive_scope=False, user_confirmed=True,
    )
    plan_id = seed_plan_factory(store, source, destination, "unknown")
    seed_item_factory(store, plan_id, source, destination, state="unknown")
    sidecar = store.path
    store.checkpoint_and_close()

    helper = Path(os.environ["ZD_TG01_HELPER_ROOT"]) / "file_org_sidecar_crash_child.py"
    command = [
        sys.executable, str(helper), "--root", str(test_root),
        "--marker", os.environ["ZD_FO_TEST_MARKER"],
        "--profile-id", profile_id, "--plan-id", plan_id,
        "--scenario", "preserve_unknown",
    ]
    child = subprocess.run(
        command, cwd=Path(os.environ["ZD_PRODUCT_REPO"]), shell=False,
        capture_output=True, text=True, encoding="utf-8", timeout=20,
    )
    assert child.returncode == 79, child.stderr
    boundary = test_root / ".tg01-fr08-unknown-boundary-hit"
    assert boundary.is_file()
    assert "not a product recovery action" in boundary.read_text(encoding="ascii")
    with sqlite3.connect(sidecar) as connection:
        plan = connection.execute(
            "SELECT state FROM organize_plans WHERE plan_id=?", (plan_id,)
        ).fetchone()
        assert plan == ("unknown",)
        assert connection.execute(
            "SELECT COUNT(*) FROM organize_audit WHERE plan_id=? AND action='plan_execution_finished'",
            (plan_id,),
        ).fetchone()[0] == 0
