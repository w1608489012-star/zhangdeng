"""Portable synthetic contract probes; not approved EE01/formal nodes."""
from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sqlite3
import os
import subprocess
import sys
import threading
import uuid

import pytest

from domain.file_organization_bridge import FileOrganizationBridge
from domain.file_organization_executor import (
    FileOrganizationExecutionError,
    FileOrganizationExecutor,
)
from domain.file_organization_permissions import (
    FileOrganizationAuthorizationError,
    FileOrganizationPermissions,
    GrantSnapshot,
)
from domain.file_organization_plan import (
    FileOrganizationPlanError,
    FileOrganizationPlanner,
    PLAN_TTL_SECONDS,
    _native_file_identity,
    _parse_utc,
    _required_destination_free_bytes,
    _safe_parts,
)
from domain.file_organization_store import FileOrganizationStore
from domain.file_organization_windows import (
    FileIdentity,
    FileOrganizationWindowsError,
    FileIdentity as NativeFileIdentity,
    SafetyLatch,
    WindowsFileSystem,
)


class _NoNativeFilesystem:
    """Fail on every filesystem operation; these tests are DB/contract only."""

    def __init__(self):
        self.open_calls = 0
        self.verify_calls = 0
        self.unknown_calls: list[str] = []

    def open_directory(self, *_args, **_kwargs):
        self.open_calls += 1
        raise AssertionError("portable candidate attempted native directory access")

    def verify_directory(self, *_args, **_kwargs):
        self.verify_calls += 1
        raise AssertionError("portable candidate attempted native directory access")

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        self.unknown_calls.append(name)
        raise AssertionError(f"portable candidate attempted undeclared native method: {name}")

    @staticmethod
    def _check_component(value):
        return WindowsFileSystem._check_component(value)


def _planner(store, permissions):
    return FileOrganizationPlanner(store, permissions, _NoNativeFilesystem())


def test_store_enforces_wal_full_sync_and_foreign_keys(make_store, test_root):
    store = make_store(test_root)
    connection = store._connect_raw()
    try:
        assert connection.execute("PRAGMA journal_mode").fetchone()[0].casefold() == "wal"
        assert connection.execute("PRAGMA synchronous").fetchone()[0] == 2
        assert connection.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        assert connection.execute("PRAGMA busy_timeout").fetchone()[0] == 5000
    finally:
        connection.close()


def test_sidecar_path_contract_rejects_relative_and_wrong_leaf(test_root):
    with pytest.raises(ValueError):
        FileOrganizationStore(Path("relative.sqlite3"), "profile")
    wrong = test_root / "profile" / "other.sqlite3"
    wrong.parent.mkdir()
    with pytest.raises(ValueError):
        FileOrganizationStore(wrong, "profile")


def test_transaction_exception_rolls_back_database_facts(make_store, test_root):
    store = make_store(test_root)
    before = store.query("SELECT enabled,revision FROM organize_skill_state WHERE skill_id='file.organize'")[0]
    with pytest.raises(RuntimeError, match="injected transaction error"):
        with store.transaction() as connection:
            connection.execute("UPDATE organize_skill_state SET enabled=0,revision=revision+1")
            raise RuntimeError("injected transaction error")
    after = store.query("SELECT enabled,revision FROM organize_skill_state WHERE skill_id='file.organize'")[0]
    assert tuple(after) == tuple(before) == (0, 1)


def test_schema_rejects_invalid_state_phase_and_side_effect(services, seed_plan_factory,
                                                            seed_item_factory):
    store, _permissions, source, destination = services
    plan_id = seed_plan_factory(store, source, destination, "running")
    seed_item_factory(store, plan_id, source, destination, state="running")
    with pytest.raises(sqlite3.IntegrityError):
        with store.transaction() as connection:
            connection.execute("UPDATE organize_plans SET state='done-ish' WHERE plan_id=?", (plan_id,))
    with pytest.raises(sqlite3.IntegrityError):
        with store.transaction() as connection:
            connection.execute("UPDATE organize_plan_items SET phase='resume' WHERE plan_id=?", (plan_id,))
    with pytest.raises(sqlite3.IntegrityError):
        with store.transaction() as connection:
            connection.execute("UPDATE organize_plan_items SET side_effect_code='deleted_source' WHERE plan_id=?",
                               (plan_id,))


def test_source_and_destination_grants_are_independent(services):
    _store, permissions, source, destination = services
    assert source.permission_id == permissions.SOURCE
    assert destination.permission_id == permissions.DESTINATION
    assert source.grant_id != destination.grant_id
    assert permissions.snapshot(source.grant_id, permissions.SOURCE) == source
    assert permissions.snapshot(destination.grant_id, permissions.DESTINATION) == destination
    with pytest.raises(FileOrganizationAuthorizationError):
        permissions.snapshot(source.grant_id, permissions.DESTINATION)


def test_search_authority_does_not_create_organize_grant(
    services, planner_factory, grant_factory, monkeypatch
):
    store, permissions, source, destination = services
    # A structurally valid accepted search session is independent of the
    # file.organize grants. Revoke only the source-role grant before planning.
    root_rows = store.query(
        "SELECT canonical_path FROM organize_directories WHERE directory_id=?",
        (source.directory_id,),
    )
    assert root_rows
    search_identity = NativeFileIdentity(source.volume_serial_hex, source.file_id_hex)

    class AcceptedSearchSession:
        organization_plan_state = "ready"
        organization_plan = ({"item_id": "search-item-1", "included": True, "state": "ready"},)
        _organization_plan_expires_at = __import__("time").monotonic() + 60.0
        _organization_plan_future = None

        def __init__(self):
            self._organization_plan_context = {
                "root": str(root_rows[0]["canonical_path"]),
                "root_identity": search_identity,
                "items": ({"item_id": "search-item-1", "source_parts": ("synthetic.txt",)},),
            }

        def _organization_plan_authorization_is_current(self, context):
            return context is self._organization_plan_context

    search_session = AcceptedSearchSession()
    assert search_session._organization_plan_authorization_is_current(
        search_session._organization_plan_context
    )
    assert permissions.revoke_grant(source.grant_id, user_confirmed=True)
    fs = _NoNativeFilesystem()
    planner = FileOrganizationPlanner(store, permissions, fs)

    def counts():
        return {
            "grants": int(store.query("SELECT COUNT(*) AS n FROM organize_grants")[0]["n"]),
            "plans": int(store.query("SELECT COUNT(*) AS n FROM organize_plans")[0]["n"]),
        }

    before = counts()
    before_fs = (fs.open_calls, fs.verify_calls, len(fs.unknown_calls))
    with pytest.raises(FileOrganizationAuthorizationError):
        planner.prepare_from_search(search_session, source.grant_id, destination.grant_id)
    after = counts()
    assert after == before
    assert (fs.open_calls, fs.verify_calls, len(fs.unknown_calls)) == before_fs

    # Negative control: the same invariant assertion rejects a simulated
    # unauthorized grant appearing in the isolated sidecar.
    def assert_no_growth(expected, actual):
        assert actual["grants"] == expected["grants"]
        assert actual["plans"] == expected["plans"]

    assert_no_growth(before, after)
    permissions.grant_directory(
        grant_factory("negative-control"), permissions.SOURCE,
        recursive_scope=False, user_confirmed=True,
    )
    with pytest.raises(AssertionError):
        assert_no_growth(before, counts())


def test_no_native_filesystem_double_rejects_unknown_method():
    fs = _NoNativeFilesystem()
    for method_name in ("open_file", "enumerate_directory", "move_same_volume",
                        "copy_cross_volume", "cleanup_temp"):
        with pytest.raises(AssertionError, match="undeclared native method"):
            getattr(fs, method_name)()
    assert fs.unknown_calls == [
        "open_file", "enumerate_directory", "move_same_volume", "copy_cross_volume", "cleanup_temp"
    ]


def test_permission_changes_require_confirmation_and_valid_proof(services, grant_factory):
    _store, permissions, _source, _destination = services
    with pytest.raises(FileOrganizationAuthorizationError):
        permissions.set_skill_enabled(False)
    with pytest.raises(FileOrganizationAuthorizationError):
        permissions.grant_directory(grant_factory("not-confirmed"), permissions.SOURCE,
                                    recursive_scope=True, user_confirmed=False)
    proof = grant_factory("forged")
    forged = type(proof)(proof.canonical_path, proof.identity, proof.filesystem_kind, object())
    with pytest.raises(FileOrganizationAuthorizationError):
        permissions.grant_directory(forged, permissions.SOURCE,
                                    recursive_scope=True, user_confirmed=True)


def test_recursive_scope_is_grant_scoped_and_revisioned(services, grant_factory):
    _store, permissions, source, _destination = services
    verified = grant_factory("scope-change")
    first = permissions.grant_directory(verified, permissions.SOURCE,
                                        recursive_scope=True, user_confirmed=True)
    second = permissions.grant_directory(verified, permissions.SOURCE,
                                         recursive_scope=False, user_confirmed=True)
    assert first.grant_id == second.grant_id
    assert second.revision == first.revision + 1
    assert second.recursive_scope is False
    assert permissions.snapshot(second.grant_id, permissions.SOURCE).recursive_scope is False


def test_revoke_commits_invalidation_before_listener(services, seed_plan_factory):
    store, permissions, source, destination = services
    plan_id = seed_plan_factory(store, source, destination, "planned")
    observed = []

    def listener(plan_ids):
        assert plan_id in plan_ids
        row = store.query("SELECT state FROM organize_plans WHERE plan_id=?", (plan_id,))[0]
        observed.append((row["state"], "plan_invalidated" in {
            value["action"] for value in store.query(
                "SELECT action FROM organize_audit WHERE plan_id=?", (plan_id,))
        }))

    permissions.add_change_listener(listener)
    assert permissions.revoke_grant(source.grant_id, user_confirmed=True) is True
    assert observed == [("invalidated", True)]
    with pytest.raises(FileOrganizationAuthorizationError):
        permissions.snapshot(source.grant_id, permissions.SOURCE)


def test_revoke_of_running_plan_requests_cancel_and_notifies(services, seed_plan_factory):
    store, permissions, source, destination = services
    plan_id = seed_plan_factory(store, source, destination, "running")
    notifications = []
    permissions.add_change_listener(notifications.append)
    assert permissions.revoke_grant(source.grant_id, user_confirmed=True)
    state = store.query("SELECT state FROM organize_plans WHERE plan_id=?", (plan_id,))[0]["state"]
    assert state == "cancel_requested"
    assert notifications == [(plan_id,)]


def test_profile_identity_isolation(make_store, test_root, services):
    _first_store, permissions, source, _destination = services
    other_dir = test_root / "other-profile"
    other_dir.mkdir()
    other_store = FileOrganizationStore(other_dir / FileOrganizationStore.DATABASE_NAME,
                                        "other-profile")
    try:
        other_permissions = FileOrganizationPermissions(other_store)
        with pytest.raises(FileOrganizationAuthorizationError):
            other_permissions.snapshot(source.grant_id, other_permissions.SOURCE)
    finally:
        other_store.checkpoint_and_close()


def test_identity_mapping_preserves_full_128_bit_file_id():
    from types import SimpleNamespace
    identity = _native_file_identity(SimpleNamespace(device=0x1234, inode=(1 << 128) - 1))
    assert identity.volume_serial_hex == "0000000000001234"
    assert identity.file_id_hex == "ff" * 16
    with pytest.raises(FileOrganizationPlanError):
        _native_file_identity(SimpleNamespace(device=0x1234, inode=1 << 128))
    with pytest.raises(ValueError):
        FileIdentity("1", "2" * 32)


def test_relative_components_reject_traversal_and_separators():
    fs = _NoNativeFilesystem()
    assert _safe_parts(["Reports", "2026.txt"], fs) == ("Reports", "2026.txt")
    for parts in (("..",), ("a\\b",), ("C:drive-relative",), ("",)):
        with pytest.raises((ValueError, FileOrganizationPlanError, OSError)):
            _safe_parts(parts, fs)


def test_persisted_time_requires_explicit_timezone():
    assert _parse_utc("2026-12-13T00:00:00Z") == datetime(2026, 12, 13, tzinfo=timezone.utc)
    assert _parse_utc("2026-12-13T08:00:00+08:00") == datetime(2026, 12, 13, tzinfo=timezone.utc)
    for value in ("", " 2026-12-13T00:00:00Z", "2026-12-13T00:00:00", "not-a-time"):
        with pytest.raises((ValueError, TypeError)):
            _parse_utc(value)


def test_destination_space_margin_is_explicit_and_does_not_overclaim():
    assert _required_destination_free_bytes(0) == 0
    assert _required_destination_free_bytes(1) == 1 + 64 * 1024 * 1024
    planned = 2 * 1024 * 1024 * 1024
    assert _required_destination_free_bytes(planned) == planned + (planned * 5 + 99) // 100


def test_plan_digest_binds_grant_identity_revision_scope_and_ttl():
    source = GrantSnapshot("src-grant", "profile", "filesystem.organize_source", "src-dir",
                          "0000000000000001", "1" * 32, 4, True)
    destination = GrantSnapshot("dst-grant", "profile", "filesystem.organize_dest", "dst-dir",
                                "0000000000000002", "2" * 32, 7, False)
    identity = NativeFileIdentity("0000000000000001", "3" * 32)
    dest_identity = NativeFileIdentity("0000000000000002", "4" * 32)
    item = {"item_id": "item", "ordinal": 0, "operation_mode": "cross_volume_copy_keep_source",
            "state": "planned", "source_parts": ("a.txt",), "target_parts": ("Text", "a.txt"),
            "source_root_identity": identity, "source_parent_identity": identity,
            "source_file_identity": identity, "source_size": 1, "source_modified_ns": 2,
            "destination_root_identity": dest_identity, "destination_parent_identity": dest_identity}
    created = datetime(2026, 12, 13, tzinfo=timezone.utc)
    expires = created + timedelta(seconds=PLAN_TTL_SECONDS)
    base = FileOrganizationPlanner._digest_payload("plan", source, destination, 3, created, expires, (item,))
    changed_scope = FileOrganizationPlanner._digest_payload("plan", replace(source, recursive_scope=False), destination,
                                                            3, created, expires, (item,))
    changed_revision = FileOrganizationPlanner._digest_payload("plan", replace(source, revision=5), destination,
                                                               3, created, expires, (item,))
    changed_operation = FileOrganizationPlanner._digest_payload(
        "plan", source, destination, 3, created, expires,
        ({**item, "operation_mode": "same_volume_move"},),
    )
    assert base["expires_at_utc"] == expires.isoformat(timespec="milliseconds").replace("+00:00", "Z")
    assert base["source"]["recursive_scope"] is True
    assert base["source"]["revision"] == 4
    assert changed_scope["source"]["recursive_scope"] is False
    assert changed_revision["source"]["revision"] == 5
    assert base != changed_scope
    assert changed_operation != base


@pytest.mark.parametrize("state", ["running", "cancel_requested", "unknown", "needs_manual"])
def test_profile_recovery_gate_blocks_every_unresolved_state(services, planner_factory,
                                                            seed_plan_factory, state):
    store, permissions, source, destination = services
    plan_id = seed_plan_factory(store, source, destination, state)
    planner = planner_factory(store, permissions)
    with pytest.raises(FileOrganizationPlanError, match="待人工核验"):
        planner._assert_profile_recovery_clear()
    assert store.query("SELECT state FROM organize_plans WHERE plan_id=?", (plan_id,))[0]["state"] == state


def test_profile_gate_allows_terminal_history(services, planner_factory, seed_plan_factory):
    store, permissions, source, destination = services
    seed_plan_factory(store, source, destination, "succeeded")
    planner_factory(store, permissions)._assert_profile_recovery_clear()


def test_recovery_observer_refuses_to_open_roots_after_revocation(
    services, planner_factory, seed_plan_factory, seed_item_factory
):
    store, permissions, source, destination = services
    plan_id = seed_plan_factory(store, source, destination, "unknown")
    seed_item_factory(store, plan_id, source, destination, state="unknown")
    fs = _NoNativeFilesystem()
    planner = FileOrganizationPlanner(store, permissions, fs)
    executor = FileOrganizationExecutor(planner, fs, store)
    permissions.revoke_grant(source.grant_id, user_confirmed=True)
    before = (
        tuple(store.query("SELECT state FROM organize_plans WHERE plan_id=?", (plan_id,))[0]),
        len(store.query("SELECT audit_id FROM organize_audit WHERE plan_id=?", (plan_id,))),
    )
    result = executor.inspect_incomplete_readonly(plan_id)
    after = (
        tuple(store.query("SELECT state FROM organize_plans WHERE plan_id=?", (plan_id,))[0]),
        len(store.query("SELECT audit_id FROM organize_audit WHERE plan_id=?", (plan_id,))),
    )
    assert result[0]["outcome"] == "access_denied"
    assert result[0]["automatic_resume"] is False
    assert result[0]["handles_opened"] == 0
    assert fs.open_calls == 0
    assert before == after


def test_recovery_gate_prevents_ticket_preparation(services, planner_factory,
                                                  seed_plan_factory):
    store, permissions, source, destination = services
    plan_id = seed_plan_factory(store, source, destination, "unknown")
    fs = _NoNativeFilesystem()
    planner = FileOrganizationPlanner(store, permissions, fs)
    with pytest.raises(FileOrganizationPlanError, match="待人工核验"):
        planner.prepare_final_ticket(plan_id, user_confirmed=True)
    assert fs.open_calls == fs.verify_calls == 0


def test_user_confirmation_guards_have_no_filesystem_calls(services, planner_factory):
    store, permissions, _source, _destination = services
    fs = _NoNativeFilesystem()
    planner = FileOrganizationPlanner(store, permissions, fs)
    executor = FileOrganizationExecutor(planner, fs, store)
    with pytest.raises(FileOrganizationPlanError, match="未确认"):
        planner.review_plan("not-a-plan", user_confirmed=False)
    with pytest.raises(FileOrganizationPlanError, match="最终执行确认"):
        planner.prepare_final_ticket("not-a-plan", user_confirmed=False)
    with pytest.raises(FileOrganizationExecutionError, match="明确确认"):
        executor.execute("not-a-plan", "0" * 64, user_confirmed=False)
    assert fs.open_calls == fs.verify_calls == 0


def test_request_cancel_requires_confirmation_and_signals_active_worker(
    services, planner_factory, monkeypatch
):
    store, permissions, _source, _destination = services
    fs = _NoNativeFilesystem()
    planner = FileOrganizationPlanner(store, permissions, fs)
    executor = FileOrganizationExecutor(planner, fs, store)
    event = threading.Event()
    calls = []
    executor._active["synthetic-active"] = event
    monkeypatch.setattr(planner, "cancel_plan",
                        lambda plan_id, *, user_confirmed: calls.append((plan_id, user_confirmed)) or True)
    with pytest.raises(FileOrganizationExecutionError, match="明确确认"):
        executor.request_cancel("synthetic-active", user_confirmed=False)
    assert calls == [] and not event.is_set()
    assert executor.request_cancel("synthetic-active", user_confirmed=True) is True
    assert calls == [("synthetic-active", True)] and event.is_set()
    assert fs.open_calls == fs.verify_calls == 0


def test_executor_and_bridge_remain_closed_by_default(services, planner_factory):
    store, permissions, _source, _destination = services
    fs = _NoNativeFilesystem()
    planner = FileOrganizationPlanner(store, permissions, fs)
    executor = FileOrganizationExecutor(planner, fs, store)
    assert executor.enabled is False
    assert "关闭" in executor.status
    with pytest.raises(FileOrganizationExecutionError, match="当前关闭"):
        executor.execute("not-a-plan", "0" * 64, user_confirmed=True)
    bridge = FileOrganizationBridge()
    assert bridge.connected is False
    assert bridge.executionEnabled is False
    assert bridge.statusCode == "unavailable"
    assert fs.open_calls == fs.verify_calls == 0


def test_execution_enablement_requires_isolation_before_native_calls(services):
    store, permissions, _source, _destination = services
    fs = _NoNativeFilesystem()
    planner = FileOrganizationPlanner(store, permissions, fs)
    with pytest.raises(FileOrganizationExecutionError, match="明确隔离"):
        FileOrganizationExecutor(planner, fs, store, execution_enabled=True)
    with pytest.raises(FileOrganizationExecutionError, match="白名单"):
        FileOrganizationExecutor(planner, fs, store, execution_enabled=True,
                                 controlled_validation=True, isolated_profile_id=store.profile_id)
    assert fs.verify_calls == 0


def test_unknown_operation_result_is_not_downgraded_to_no_effect(services, planner_factory):
    store, permissions, _source, _destination = services
    executor = FileOrganizationExecutor(planner_factory(store, permissions), _NoNativeFilesystem(), store)
    unknown = executor._outcome_from_exception(
        FileOrganizationWindowsError("unknown close state", outcome_unknown=True)
    )
    ordinary = executor._outcome_from_exception(OSError("ordinary precondition failed"))
    assert unknown == {"state": "unknown", "side_effect": "unknown"}
    assert ordinary == {"state": "failed_no_effect", "side_effect": "none"}


def test_safety_latch_is_monotonic_without_reset_api():
    latch = SafetyLatch()
    assert latch.latched is False
    latch.trip("synthetic unknown handle state")
    latch.trip("later reason must not clear the first")
    assert latch.latched is True
    assert latch.reason == "synthetic unknown handle state"
    with pytest.raises(FileOrganizationWindowsError, match="process exits"):
        latch.require_clear()
    assert not any(name in {"clear", "reset", "unlock"} for name in dir(latch))


def test_process_subprocess_latch_survives_executor_reconstruction(test_root):
    helper = Path(os.environ["ZD_TG01_HELPER_ROOT"]) / "file_org_latch_child.py"
    marker = os.environ["ZD_FO_TEST_MARKER"]
    profile_id = "tg01-" + uuid.uuid4().hex
    command = [sys.executable, str(helper), "--root", str(test_root), "--marker", marker,
               "--profile-id", profile_id]
    result = subprocess.run(
        command, cwd=Path(os.environ["ZD_PRODUCT_REPO"]), shell=False,
        capture_output=True, text=True, encoding="utf-8", timeout=15,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "isolated-child-latch=locked"
