"""Portable regression candidates for the six CENTRAL-FIX01 responsibilities."""
from __future__ import annotations

from contextlib import nullcontext
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import threading
from types import SimpleNamespace

import pytest

from domain.file_organization_bridge import FileOrganizationBridge
from domain.file_organization_executor import (
    FileOrganizationExecutionError,
    FileOrganizationExecutor,
    MAX_BATCH_SECONDS,
    _StopPlan,
)
from domain.file_organization_permissions import FileOrganizationPermissions
from domain.file_organization_plan import FileOrganizationPlanner
from domain.file_organization_plan import FileOrganizationPlanError
from domain.file_organization_store import (
    FileOrganizationStore,
    PROCESS_INSTANCE,
    StoreOutcomeUnknown,
)
from domain.file_organization_windows import (
    DirectoryEntry,
    FileIdentity,
    SafetyLatch,
    WindowsFileSystem,
)


def _stamp():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _identity_json(identity: FileIdentity) -> str:
    return json.dumps(identity.__dict__, sort_keys=True, separators=(",", ":"))


@dataclass
class _SyntheticChain:
    kind: str
    identity: FileIdentity
    parts: tuple[str, ...] = ()
    handles: tuple[object, ...] = ()
    handle: object | None = None
    verified: object | None = None
    _closed: bool = False

    def __post_init__(self):
        if not self.handles:
            self.handles = (object(),)
        if self.handle is None:
            self.handle = SimpleNamespace(value=id(self))
        if self.verified is None:
            self.verified = SimpleNamespace(identity=self.identity)

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        self.close()

    def close(self):
        self._closed = True


class _SyntheticFile:
    def __init__(self, identity, data, modified_ns=0):
        self.identity = identity
        self.data = data
        self.modified_ns = modified_ns
        self.offset = 0

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return None


class _RecoveryFactsFilesystem:
    """Returns only named synthetic metadata facts; product code classifies them."""

    def __init__(self, source, destination, *, source_entries=(), category=False,
                 destination_entries=(), file_data=None, unreadable=False):
        self.source = source
        self.destination = destination
        self.source_entries = tuple(source_entries)
        self.category = category
        self.destination_entries = tuple(destination_entries)
        self.file_data = dict(file_data or {})
        self.unreadable = unreadable
        self.opened_roots = 0

    def open_directory(self, _path, expected):
        if self.unreadable:
            raise PermissionError("synthetic metadata access denied")
        self.opened_roots += 1
        if self.source == self.destination and expected == self.source:
            kind = "source" if self.opened_roots % 2 == 1 else "destination"
        elif expected == self.source:
            kind = "source"
        elif expected == self.destination:
            kind = "destination"
        else:
            raise OSError("synthetic root identity mismatch")
        return _SyntheticChain(kind, expected)

    def verify_directory(self, path):
        from domain.file_organization_windows import VerifiedDirectory, _VERIFIED_DIRECTORY_TOKEN
        identity = self.source if "source" in str(path).casefold() else self.destination
        return VerifiedDirectory(str(path), identity, "NTFS", _VERIFIED_DIRECTORY_TOKEN)

    def open_directory_relative(self, root, parts, expected, **_kwargs):
        if self.unreadable:
            raise PermissionError("synthetic metadata access denied")
        if not parts:
            raise OSError("relative open requires a child component")
        if root.kind == "destination" and expected != self.destination and expected.file_id_hex != "c" * 32:
            raise OSError("synthetic child identity mismatch")
        return _SyntheticChain(root.kind, expected, tuple(parts))

    def enumerate_directory(self, directory):
        if self.unreadable:
            raise PermissionError("synthetic enumeration denied")
        if directory.kind == "source":
            return self.source_entries
        if not directory.parts:
            return self.category
        return self.destination_entries

    @staticmethod
    def directory_case_sensitive(_handle):
        return False

    def open_file(self, _directory, _name, expected, _access):
        data = self.file_data.get(expected.file_id_hex, b"")
        return _SyntheticFile(expected, data)

    @staticmethod
    def file_facts(handle):
        return {"size": len(handle.data), "modified_ns": handle.modified_ns}

    @staticmethod
    def identity(handle):
        return handle.identity

    @staticmethod
    def _check_component(value):
        return WindowsFileSystem._check_component(value)

    @staticmethod
    def _read(handle, size):
        block = handle.data[handle.offset:handle.offset + size]
        handle.offset += len(block)
        return block


def _entry(name, identity, *, directory=False):
    return DirectoryEntry(name, identity, 0x10 if directory else 0, 0,
                          directory, 0, 0)


def _recovery_case(store, permissions, source, destination,
                   seed_plan_factory, seed_item_factory, case):
    plan_id = seed_plan_factory(store, source, destination, "unknown")
    item_id = seed_item_factory(store, plan_id, source, destination, state="unknown")
    # Synthetic same-process owner evidence mirrors the executor's _claim record.
    with store.transaction() as connection:
        connection.execute(
            "INSERT INTO organize_execution_owners VALUES (?,?,?)",
            (plan_id, PROCESS_INSTANCE, os.getpid()),
        )
    row = store.query("SELECT * FROM organize_plan_items WHERE item_id=?", (item_id,))[0]
    source_file = FileIdentity(str(row["source_file_volume_hex"]), str(row["source_file_id_hex"]))
    changed_source = FileIdentity(source_file.volume_serial_hex, "e" * 32)
    folder_id = FileIdentity(destination.volume_serial_hex, "c" * 32)
    source_entry = _entry("source.txt", source_file)
    source_entries = (source_entry,)
    category_entries = ()
    destination_entries = ()
    file_data = {}
    updates = {"operation_started_at_utc": _stamp()}

    if case == "no_effect":
        source_entries = (source_entry,)
    elif case == "source_and_target":
        payload = b"synthetic cross-volume verified copy"
        target_id = FileIdentity(destination.volume_serial_hex, "d" * 32)
        source_entries = (source_entry,)
        category_entries = (_entry("Sorted", folder_id, directory=True),)
        destination_entries = (_entry("source.txt", target_id),)
        file_data[source_file.file_id_hex] = payload
        file_data[target_id.file_id_hex] = payload
        updates.update(
            operation_mode="cross_volume_copy_keep_source",
            source_size_bytes=len(payload),
            source_sha256=hashlib.sha256(payload).hexdigest(),
            destination_file_identity_json=_identity_json(target_id),
                destination_parent_volume_hex=folder_id.volume_serial_hex,
                destination_parent_file_id_hex=folder_id.file_id_hex,
                created_directory_identity_json=_identity_json(folder_id),
            side_effect_code="cross_volume_copy_published_source_retained",
        )
    elif case == "target_only":
        source_entries = ()
        category_entries = (_entry("Sorted", folder_id, directory=True),)
        destination_entries = (_entry("source.txt", source_file),)
        updates.update(
            operation_mode="same_volume_move",
            destination_parent_volume_hex=folder_id.volume_serial_hex,
            destination_parent_file_id_hex=folder_id.file_id_hex,
            created_directory_identity_json=_identity_json(folder_id),
            side_effect_code="same_volume_move_published",
        )
        # A same-root fixture is required so both root identity snapshots match.
        if ((source.volume_serial_hex, source.file_id_hex)
                != (destination.volume_serial_hex, destination.file_id_hex)):
            raise AssertionError("target_only case requires same_root_services")
    elif case == "temp_only":
        temp_id = FileIdentity(destination.volume_serial_hex, "f" * 32)
        source_entries = (source_entry,)
        category_entries = (_entry("Sorted", folder_id, directory=True),)
        temp_name = ".zd-org-tmp-synthetic.partial"
        destination_entries = (_entry(temp_name, temp_id),)
        updates.update(
            operation_mode="cross_volume_copy_keep_source",
            destination_parent_volume_hex=folder_id.volume_serial_hex,
            destination_parent_file_id_hex=folder_id.file_id_hex,
            created_directory_identity_json=_identity_json(folder_id),
            temp_leaf_name=temp_name,
            side_effect_code="temp_data_written",
        )
        with store.transaction() as connection:
            connection.execute(
                "INSERT INTO organize_audit(profile_id,plan_id,item_id,actor_kind,action,decision,"
                "occurred_at_utc,details_json) VALUES (?,?,?,'system','file_operation_progress',"
                "'temp_created',?,?)",
                (store.profile_id, plan_id, item_id, _stamp(),
                 json.dumps({"file_identity": temp_id.__dict__},
                            sort_keys=True, separators=(",", ":"))),
            )
    elif case == "identity_changed":
        source_entries = (_entry("source.txt", changed_source),)
    elif case == "unreadable":
        source_entries = (source_entry,)
    elif case == "ambiguous":
        if ((source.volume_serial_hex, source.file_id_hex)
                != (destination.volume_serial_hex, destination.file_id_hex)):
            raise AssertionError("ambiguous same-volume case requires same_root_services")
        source_entries = (source_entry,)
        category_entries = (_entry("Sorted", folder_id, directory=True),)
        destination_entries = (_entry("source.txt", source_file),)
        updates.update(
            operation_mode="same_volume_move",
            destination_parent_volume_hex=folder_id.volume_serial_hex,
            destination_parent_file_id_hex=folder_id.file_id_hex,
            created_directory_identity_json=_identity_json(folder_id),
            side_effect_code="same_volume_move_published",
        )
    elif case == "access_denied":
        source_entries = (source_entry,)
    else:
        raise ValueError(case)

    if updates:
        assignments = ",".join(f"{name}=?" for name in updates)
        with store.transaction() as connection:
            connection.execute(
                f"UPDATE organize_plan_items SET {assignments} WHERE item_id=?",
                (*updates.values(), item_id),
            )
    if case == "access_denied":
        permissions.revoke_grant(source.grant_id, user_confirmed=True)
    fs = _RecoveryFactsFilesystem(
        FileIdentity(source.volume_serial_hex, source.file_id_hex),
        FileIdentity(destination.volume_serial_hex, destination.file_id_hex),
        source_entries=source_entries, category=category_entries,
        destination_entries=destination_entries, file_data=file_data,
        unreadable=(case == "unreadable"),
    )
    executor = FileOrganizationExecutor(
        FileOrganizationPlanner(store, permissions, fs), fs, store
    )
    return plan_id, item_id, executor, fs


@pytest.mark.parametrize(
    "case,expected",
    [
        ("no_effect", "observed_no_effect"),
        ("source_and_target", "observed_source_and_target"),
        ("target_only", "observed_target_only"),
        ("temp_only", "observed_temp_only"),
        ("identity_changed", "identity_changed"),
        ("access_denied", "access_denied"),
        ("unreadable", "unreadable"),
        ("ambiguous", "ambiguous"),
    ],
)
def test_real_product_recovery_observer_classifies_synthetic_facts(
    recovery_services, same_root_services, seed_plan_factory, seed_item_factory, case, expected
):
    service_set = same_root_services if case in {"target_only", "ambiguous"} else recovery_services
    store, permissions, source, destination = service_set
    plan_id, _item_id, executor, fs = _recovery_case(
        store, permissions, source, destination, seed_plan_factory, seed_item_factory, case
    )
    result = executor.inspect_incomplete_readonly(plan_id)
    assert len(result) == 1
    assert result[0]["outcome"] == expected
    assert result[0]["automatic_resume"] is False
    assert result[0]["filesystem_changed"] is False
    assert result[0]["database_changed"] is False
    if case == "access_denied":
        assert result[0]["handles_opened"] == 0
        assert fs.opened_roots == 0
    if case == "source_and_target":
        assert result[0]["file_contents_read"] is True
        assert result[0]["items"][0]["target_sha256_verified"] is True


@pytest.mark.parametrize("decision", ["maintain_block", "accept_observed_facts"])
def test_confirm_recovery_review_requires_actual_observation_and_audits(
    recovery_services, seed_plan_factory, seed_item_factory, decision
):
    store, permissions, source, destination = recovery_services
    plan_id, item_id, executor, _fs = _recovery_case(
        store, permissions, source, destination, seed_plan_factory, seed_item_factory, "no_effect"
    )
    observation = executor.inspect_incomplete_readonly(plan_id)[0]
    result = executor.confirm_recovery_review(
        plan_id, decision, observation["evidence_sha256"], user_confirmed=True
    )
    assert result["audit_recorded"] is True
    assert result["filesystem_changed"] is False
    assert result["profile_blocked"] is (decision == "maintain_block")
    audit = store.query(
        "SELECT actor_kind,action,decision,details_json FROM organize_audit "
        "WHERE plan_id=? AND action='recovery_review_confirmed'", (plan_id,)
    )
    assert len(audit) == 1
    assert audit[0]["actor_kind"] == "recovery_reviewer"
    assert json.loads(audit[0]["details_json"])["automatic_retry"] is False
    row = store.query("SELECT state FROM organize_plans WHERE plan_id=?", (plan_id,))[0]
    item = store.query("SELECT state FROM organize_plan_items WHERE item_id=?", (item_id,))[0]
    if decision == "maintain_block":
        assert row["state"] == "unknown"
        assert item["state"] == "unknown"
    else:
        assert row["state"] == "failed"
        assert item["state"] == "failed_no_effect"
        FileOrganizationPlanner(store, permissions, _fs)._assert_profile_recovery_clear()


def test_recovery_review_rejects_stale_digest_and_unconfirmed_decision(
    recovery_services, seed_plan_factory, seed_item_factory
):
    store, permissions, source, destination = recovery_services
    plan_id, item_id, executor, _fs = _recovery_case(
        store, permissions, source, destination, seed_plan_factory, seed_item_factory, "no_effect"
    )
    observation = executor.inspect_incomplete_readonly(plan_id)[0]
    with pytest.raises(FileOrganizationExecutionError):
        executor.confirm_recovery_review(
            plan_id, "maintain_block", observation["evidence_sha256"], user_confirmed=False
        )
    with store.transaction() as connection:
        connection.execute(
            "UPDATE organize_plan_items SET side_effect_code='intent_recorded' WHERE item_id=?",
            (item_id,),
        )
    with pytest.raises(FileOrganizationExecutionError, match="只读事实已变化"):
        executor.confirm_recovery_review(
            plan_id, "maintain_block", observation["evidence_sha256"], user_confirmed=True
        )
    assert store.query("SELECT state FROM organize_plans WHERE plan_id=?", (plan_id,))[0]["state"] == "unknown"
    assert store.query(
        "SELECT audit_id FROM organize_audit WHERE plan_id=? AND action='recovery_review_confirmed'",
        (plan_id,),
    ) == []


def test_recovery_review_does_not_accept_ambiguous_observation(
    same_root_services, seed_plan_factory, seed_item_factory
):
    store, permissions, source, destination = same_root_services
    plan_id, _item_id, executor, _fs = _recovery_case(
        store, permissions, source, destination, seed_plan_factory, seed_item_factory, "ambiguous"
    )
    observation = executor.inspect_incomplete_readonly(plan_id)[0]
    assert observation["outcome"] == "ambiguous"
    # The read-only observer can describe facts without authorizing recovery.
    # The actual review entry point must accept a valid current-process owner
    # before issuing a one-time review grant.
    positive_review = executor.recovery_review.inspect(plan_id, user_confirmed=True)
    assert positive_review["outcome"] == "ambiguous"
    assert positive_review["can_accept"] is False
    with pytest.raises(FileOrganizationExecutionError, match="现场仍有临时对象或歧义；必须保持 Profile 阻断"):
        executor.confirm_recovery_review(
            plan_id, "accept_observed_facts", observation["evidence_sha256"], user_confirmed=True
        )
    assert store.query("SELECT state FROM organize_plans WHERE plan_id=?", (plan_id,))[0]["state"] == "unknown"
    assert store.query(
        "SELECT audit_id FROM organize_audit WHERE plan_id=? AND action='recovery_review_confirmed'",
        (plan_id,),
    ) == []

    missing_id, _item_id, missing_executor, _missing_fs = _recovery_case(
        store, permissions, source, destination, seed_plan_factory, seed_item_factory, "no_effect"
    )
    with store.transaction() as connection:
        connection.execute("DELETE FROM organize_execution_owners WHERE plan_id=?", (missing_id,))
    with pytest.raises(FileOrganizationExecutionError, match="历史执行进程身份记录缺失"):
        missing_executor.recovery_review.inspect(missing_id, user_confirmed=True)
    assert store.query("SELECT audit_id FROM organize_audit WHERE plan_id=?", (missing_id,)) == []

    invalid_id, _item_id, invalid_executor, _invalid_fs = _recovery_case(
        store, permissions, source, destination, seed_plan_factory, seed_item_factory, "no_effect"
    )
    with store.transaction() as connection:
        connection.execute(
            "UPDATE organize_execution_owners SET process_instance=? WHERE plan_id=?",
            ("0" * 32, invalid_id),
        )
    with pytest.raises(FileOrganizationExecutionError, match="无法确认原执行进程已退出"):
        invalid_executor.recovery_review.inspect(invalid_id, user_confirmed=True)
    assert store.query("SELECT audit_id FROM organize_audit WHERE plan_id=?", (invalid_id,)) == []


def test_batch_monotonic_deadline_is_120_seconds_and_timeout_audit_is_unique(
    services, seed_plan_factory, monkeypatch
):
    import domain.file_organization_executor as executor_module

    store, permissions, _source, _destination = services
    plan_id = seed_plan_factory(store, *_source_dest(permissions), "running")
    clock = {"now": 10.0}
    fake_time = SimpleNamespace(monotonic=lambda: clock["now"])
    monkeypatch.setattr(executor_module, "time", fake_time)
    assert MAX_BATCH_SECONDS == 120.0
    FileOrganizationExecutor._require_before_deadline(130.1)
    clock["now"] = 130.0
    with pytest.raises(_StopPlan):
        FileOrganizationExecutor._require_before_deadline(130.0)
    executor = FileOrganizationExecutor(
        FileOrganizationPlanner(store, permissions, _RecoveryFactsFilesystem(
            FileIdentity("0000000000000001", "1" * 32),
            FileIdentity("0000000000000002", "2" * 32),
        )), _RecoveryFactsFilesystem(
            FileIdentity("0000000000000001", "1" * 32),
            FileIdentity("0000000000000002", "2" * 32),
        ), store,
    )
    executor._record_batch_timeout(plan_id)
    executor._record_batch_timeout(plan_id)
    assert len(store.query(
        "SELECT audit_id FROM organize_audit WHERE plan_id=? AND action='batch_deadline_reached'",
        (plan_id,),
    )) == 1
    plan = store.query("SELECT state FROM organize_plans WHERE plan_id=?", (plan_id,))[0]
    assert plan["state"] == "cancel_requested"


def _source_dest(permissions):
    rows = permissions.store.query(
        "SELECT grant_id,permission_id FROM organize_grants ORDER BY permission_id"
    )
    by_role = {str(row["permission_id"]): str(row["grant_id"]) for row in rows}
    source = permissions.snapshot(by_role[permissions.SOURCE], permissions.SOURCE)
    destination = permissions.snapshot(by_role[permissions.DESTINATION], permissions.DESTINATION)
    return source, destination


def test_temp_cleanup_requested_is_unknown_not_failed_no_effect(
    services, seed_plan_factory, seed_item_factory, monkeypatch
):
    import domain.file_organization_executor as executor_module

    store, permissions, source, destination = services
    plan_id = seed_plan_factory(store, source, destination, "running")
    item_id = seed_item_factory(store, plan_id, source, destination, state="running")
    safe_latch = SafetyLatch()
    monkeypatch.setattr(executor_module, "PROCESS_SAFETY_LATCH", safe_latch)
    fs = _RecoveryFactsFilesystem(
        FileIdentity(source.volume_serial_hex, source.file_id_hex),
        FileIdentity(destination.volume_serial_hex, destination.file_id_hex),
    )
    executor = FileOrganizationExecutor(FileOrganizationPlanner(store, permissions, fs), fs, store)
    error = RuntimeError("synthetic cleanup is still pending")
    error.operation_result = {"state": "failed_no_effect", "side_effect": "temp_cleanup_requested"}
    executor._record_item_outcome(
        plan_id, item_id, executor._outcome_from_exception(error), error
    )
    row = store.query(
        "SELECT state,side_effect_code FROM organize_plan_items WHERE item_id=?", (item_id,)
    )[0]
    assert tuple(row) == ("unknown", "temp_cleanup_requested")
    assert executor.latched and safe_latch.latched


def test_negative_wal_checkpoint_frames_latch_unknown_store(test_root, monkeypatch):
    from domain.file_organization_store import StoreOutcomeUnknown

    profile_dir = test_root / "negative-wal-frames"
    profile_dir.mkdir()
    store = FileOrganizationStore(profile_dir / FileOrganizationStore.DATABASE_NAME, "tg01-wal")
    original_connect = store._connect_raw

    class _Cursor:
        def fetchone(self):
            return (0, -1, -1)

    class _ConnectionProxy:
        def __init__(self, connection):
            self.connection = connection

        def execute(self, sql, *args):
            if sql.casefold().startswith("pragma wal_checkpoint"):
                return _Cursor()
            return self.connection.execute(sql, *args)

        def close(self):
            self.connection.close()

    monkeypatch.setattr(store, "_connect_raw",
                        lambda: _ConnectionProxy(original_connect()))
    with pytest.raises(StoreOutcomeUnknown):
        store.checkpoint_and_close()
    assert store.faulted is True
    assert store._checkpointing is False


def test_corrupted_sidecar_is_rejected_at_startup_integrity_check(test_root):
    profile_dir = test_root / "corrupt-sidecar"
    profile_dir.mkdir()
    path = profile_dir / FileOrganizationStore.DATABASE_NAME
    path.write_bytes(b"this is not a sqlite database")
    with pytest.raises((sqlite3.DatabaseError, StoreOutcomeUnknown)):
        FileOrganizationStore(path, "tg01-corrupt")


def test_bridge_prepare_close_distinguishes_clean_busy_and_latched_states(
    services, monkeypatch
):
    import domain.file_organization_executor as executor_module

    store, permissions, source, destination = services
    safe_latch = SafetyLatch()
    monkeypatch.setattr(executor_module, "PROCESS_SAFETY_LATCH", safe_latch)
    fs = _RecoveryFactsFilesystem(
        FileIdentity(source.volume_serial_hex, source.file_id_hex),
        FileIdentity(destination.volume_serial_hex, destination.file_id_hex),
    )
    planner = FileOrganizationPlanner(store, permissions, fs)
    executor = FileOrganizationExecutor(
        planner, fs, store, execution_enabled=True, controlled_validation=True,
        isolated_profile_id=store.profile_id,
        allowed_roots=[
            store.query("SELECT canonical_path FROM organize_directories WHERE directory_id=?",
                        (source.directory_id,))[0][0],
            store.query("SELECT canonical_path FROM organize_directories WHERE directory_id=?",
                        (destination.directory_id,))[0][0],
        ],
    )
    bridge = FileOrganizationBridge(planner, executor)
    assert bridge.prepareClose() is True

    event = threading.Event()
    executor._active["tg01-close-guard"] = event
    assert bridge.prepareClose() is False
    assert bridge.statusCode == "close_blocked"
    assert "等待结果确认" in bridge.statusText
    del executor._active["tg01-close-guard"]

    executor._latch("synthetic handle state unknown")
    assert bridge.prepareClose() is True
    assert bridge.statusCode == "execution_locked_until_exit"
    assert "本进程已停止后续文件操作" in bridge.statusText


def test_revocation_failure_never_notifies_and_keeps_grant_enabled(test_root, grant_factory):
    profile_dir = test_root / "revoke-failure"
    profile_dir.mkdir()
    store = FileOrganizationStore(profile_dir / FileOrganizationStore.DATABASE_NAME, "tg01-revoke")
    permissions = FileOrganizationPermissions(store)
    permissions.set_skill_enabled(True, user_confirmed=True)
    source = permissions.grant_directory(
        grant_factory("revoke-failure-source"), permissions.SOURCE,
        recursive_scope=True, user_confirmed=True,
    )
    notifications = []
    permissions.add_change_listener(notifications.append)
    original_connect = store._connect_raw

    def deny_commit():
        connection = original_connect()
        connection.set_authorizer(
            lambda action, arg1, _arg2, _db, _source: (
                sqlite3.SQLITE_DENY
                if action == sqlite3.SQLITE_TRANSACTION and arg1 == "COMMIT"
                else sqlite3.SQLITE_OK
            )
        )
        return connection

    store._connect_raw = deny_commit
    with pytest.raises(StoreOutcomeUnknown):
        permissions.revoke_grant(source.grant_id, user_confirmed=True)
    assert notifications == []
    with sqlite3.connect(store.path) as connection:
        row = connection.execute(
            "SELECT enabled,revoked_at_utc FROM organize_grants WHERE grant_id=?",
            (source.grant_id,),
        ).fetchone()
        assert row == (1, None)
    assert store.faulted is True


def _seed_running_guard_plan(store, permissions, source, destination, seed_plan_factory,
                             seed_item_factory):
    from _synthetic_plan import prepare_ready_plan
    plan_id, ticket_hash, planner = prepare_ready_plan(store, permissions, source, destination)
    fs = planner.fs
    item_id = str(store.query(
        "SELECT item_id FROM organize_plan_items WHERE plan_id=? ORDER BY ordinal LIMIT 1",
        (plan_id,),
    )[0][0])
    with store.transaction() as connection:
        connection.execute("UPDATE organize_plans SET state='running' WHERE plan_id=?", (plan_id,))
        connection.execute(
            "UPDATE organize_plan_items SET state='running',phase='copying' WHERE item_id=?",
            (item_id,),
        )
    plan, items = planner._load_plan(plan_id)
    assert planner._recompute_plan_digest(plan, items) == str(plan["plan_digest_sha256"])
    return plan_id, item_id, ticket_hash, fs, planner


@pytest.mark.parametrize("mutation", ["revoke", "disable_directory", "disable_skill", "narrow_scope"])
def test_authorization_change_broadcasts_and_blocks_later_steps_in_two_executors(
    recovery_services, grant_factory, seed_plan_factory, seed_item_factory, mutation
):
    store, permissions, source, destination = recovery_services
    plan_id, item_id, ticket_hash, fs, planner = _seed_running_guard_plan(
        store, permissions, source, destination, seed_plan_factory, seed_item_factory
    )
    first = FileOrganizationExecutor(planner, fs, store)
    second = FileOrganizationExecutor(planner, fs, store)
    first_event, second_event = threading.Event(), threading.Event()
    first._active[plan_id] = first_event
    second._active[plan_id] = second_event

    # Exercise the actual concurrency boundary: the first guarded synthetic I/O
    # step is in flight while the permission mutation commits on another thread
    # of control. The next chunk must not start after the committed invalidation.
    io_started = threading.Event()
    release_io = threading.Event()
    worker_result: dict[str, object] = {"completed_io_steps": 0, "next_step_opened": False}

    def worker() -> None:
        try:
            with first._chunk_guard(plan_id, item_id, ticket_hash, cancel_event=first_event):
                worker_result["completed_io_steps"] = int(worker_result["completed_io_steps"]) + 1
                io_started.set()
                if not release_io.wait(timeout=5):
                    worker_result["worker_error"] = "bounded synthetic I/O barrier timed out"
                    return
            # This is the next operation boundary. It must observe either the
            # listener cancellation or the durable plan invalidation.
            worker_result["next_step_attempted"] = True
            with first._chunk_guard(plan_id, item_id, ticket_hash, cancel_event=first_event):
                worker_result["next_step_opened"] = True
        except (FileOrganizationExecutionError, _StopPlan) as exc:
            worker_result["stop_type"] = type(exc).__name__
        except BaseException as exc:  # surfaced below; never converted to product denial
            worker_result["worker_error"] = f"{type(exc).__name__}: {exc}"

    worker_thread = threading.Thread(target=worker, name="tg01-revoke-during-synthetic-io", daemon=True)
    worker_thread.start()
    assert io_started.wait(timeout=5), "worker did not enter the first guarded I/O step"

    try:
        if mutation == "revoke":
            permissions.revoke_grant(source.grant_id, user_confirmed=True)
        elif mutation == "disable_directory":
            permissions.set_directory_enabled(source.directory_id, False, user_confirmed=True)
        elif mutation == "disable_skill":
            permissions.set_skill_enabled(False, user_confirmed=True)
        else:
            from domain.file_organization_windows import VerifiedDirectory, _VERIFIED_DIRECTORY_TOKEN
            rows = store.query(
                "SELECT canonical_path FROM organize_directories WHERE directory_id=?",
                (source.directory_id,),
            )
            proof = VerifiedDirectory(
                str(rows[0]["canonical_path"]),
                FileIdentity(source.volume_serial_hex, source.file_id_hex),
                "NTFS", _VERIFIED_DIRECTORY_TOKEN,
            )
            permissions.grant_directory(
                proof, permissions.SOURCE, recursive_scope=False, user_confirmed=True
            )
    finally:
        release_io.set()
        worker_thread.join(timeout=5)

    assert not worker_thread.is_alive(), "worker did not leave the guarded I/O boundary"
    assert "worker_error" not in worker_result, worker_result.get("worker_error")
    assert worker_result["completed_io_steps"] == 1
    assert worker_result.get("next_step_attempted") is True
    assert worker_result["next_step_opened"] is False
    assert worker_result.get("stop_type") in {"FileOrganizationExecutionError", "_StopPlan"}

    with sqlite3.connect(store.path) as connection:
        grant = connection.execute(
            "SELECT enabled,revision,recursive_scope FROM organize_grants WHERE grant_id=?",
            (source.grant_id,),
        ).fetchone()
        assert grant is not None
        assert grant[0] == 0 or grant[2] == 0 or mutation == "disable_skill"

    # These permission changes commit plan invalidation and notify both live
    # executor instances while the worker is held inside the first I/O step.
    assert first_event.is_set() and second_event.is_set()


