from __future__ import annotations
import contextlib
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from types import SimpleNamespace

REPO = Path(r"D:\codex\zhangdeng-final-batch05-layout-redesign-implement01")
sys.path.insert(0, str(REPO / "v2"))
from app.domain.file_organization_executor import (
    FileOrganizationExecutionError, FileOrganizationExecutor, _recovery_row_sha256,
    _RECOVERY_ITEM_FIELDS, _RECOVERY_PLAN_FIELDS,
)
from app.domain.file_organization_permissions import FileOrganizationPermissions
from app.domain.file_organization_plan import FileOrganizationPlanner, FileOrganizationPlanError
from app.domain.file_organization_plan import _required_destination_free_bytes
from app.domain.file_organization_store import FileOrganizationStore, FileOrganizationStoreError, StoreOutcomeUnknown
from app.domain.file_organization_bridge import FileOrganizationBridge
from app.domain.file_organization_windows import (
    PROCESS_SAFETY_LATCH, FileHandleReleaseError, FileIdentity,
    FileOrganizationWindowsError, WindowsFileSystem, _OwnedHandle,
)

RESULTS = []

def check(name, condition, details=""):
    RESULTS.append({"check": name, "result": "PASS" if condition else "FAIL", "details": details})
    if not condition:
        raise AssertionError(name + ": " + details)

class MemStore:
    def __init__(self, profile_id="synthetic-profile"):
        self.profile_id = profile_id
        self._lock = threading.RLock()
        self.conn = sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript("""
          CREATE TABLE organize_plans(plan_id TEXT, profile_id TEXT, state TEXT,
             ticket_hash_sha256 TEXT, expires_at_utc TEXT, plan_digest_sha256 TEXT,
             skill_revision INTEGER, cancel_requested_at_utc TEXT);
          CREATE TABLE organize_plan_items(item_id TEXT, plan_id TEXT, state TEXT, phase TEXT,
             side_effect_code TEXT, created_directory_identity_json TEXT,
             destination_file_identity_json TEXT, source_sha256 TEXT, destination_sha256 TEXT,
             bytes_copied INTEGER, error_class TEXT, error_code TEXT,
             operation_finished_at_utc TEXT, updated_at_utc TEXT);
          CREATE TABLE organize_audit(audit_id INTEGER PRIMARY KEY AUTOINCREMENT, profile_id TEXT,
             plan_id TEXT, item_id TEXT, actor_kind TEXT, action TEXT, decision TEXT,
             occurred_at_utc TEXT, details_json TEXT);
        """)

    @contextlib.contextmanager
    def transaction(self):
        with self._lock:
            self.conn.execute("BEGIN IMMEDIATE")
            try:
                yield self.conn
                self.conn.execute("COMMIT")
            except BaseException:
                self.conn.execute("ROLLBACK")
                raise

    def query(self, sql, params=()):
        with self._lock:
            return list(self.conn.execute(sql, params).fetchall())

    @property
    def faulted(self):
        return False

class PlannerGate:
    def __init__(self, store):
        self.store = store
        self.profile_id = store.profile_id

class RecoveryPermissions:
    SOURCE = "filesystem.organize_source"
    DESTINATION = "filesystem.organize_dest"

class RecoveryStore:
    def __init__(self, plan, items, auth_rows, audit_rows=(), progress_rows=()):
        self.profile_id = "synthetic-profile"
        self.plan = dict(plan)
        self.items = tuple(dict(item) for item in items)
        self.auth_rows = list(auth_rows)
        self.audit_rows = list(audit_rows)
        self.progress_rows = list(progress_rows)
        self.write_count = 0

    def query(self, sql, params=()):
        if "FROM organize_grants g" in sql:
            return list(self.auth_rows)
        if "action='file_operation_progress'" in sql:
            return list(self.progress_rows)
        if "FROM organize_plans WHERE profile_id=?" in sql:
            return [{"plan_id": self.plan["plan_id"]}]
        return list(self.audit_rows)

class RecoveryPlanner:
    def __init__(self, store):
        self.store = store
        self.permissions = RecoveryPermissions()

    def _load_plan(self, plan_id):
        if hasattr(self.store, "db"):
            plan = self.store.db.execute("SELECT * FROM organize_plans WHERE plan_id=?", (plan_id,)).fetchone()
            items = self.store.db.execute("SELECT * FROM organize_plan_items WHERE plan_id=? ORDER BY ordinal",
                                          (plan_id,)).fetchall()
            if plan is None:
                raise FileOrganizationExecutionError("synthetic plan not found")
            return dict(plan), tuple(dict(item) for item in items)
        if plan_id != self.store.plan["plan_id"]:
            raise FileOrganizationExecutionError("synthetic plan not found")
        return dict(self.store.plan), tuple(dict(item) for item in self.store.items)

    @staticmethod
    def _snapshots_from_plan(plan, *, connection=None):
        if connection is None or not connection.in_transaction:
            raise AssertionError("reviewer confirmation must verify snapshots in its transaction")
        item = connection.execute(
            "SELECT source_root_volume_hex,source_root_file_id_hex,"
            "destination_root_volume_hex,destination_root_file_id_hex "
            "FROM organize_plan_items WHERE plan_id=? ORDER BY ordinal LIMIT 1",
            (plan["plan_id"],),
        ).fetchone()
        if item is None:
            raise FileOrganizationExecutionError("synthetic plan has no identity snapshots")
        return (
            SimpleNamespace(volume_serial_hex=str(item["source_root_volume_hex"]),
                            file_id_hex=str(item["source_root_file_id_hex"])),
            SimpleNamespace(volume_serial_hex=str(item["destination_root_volume_hex"]),
                            file_id_hex=str(item["destination_root_file_id_hex"])),
        )

    @staticmethod
    def _assert_grants_current(connection, _source, _destination, **_):
        if not connection.in_transaction:
            raise AssertionError("grant review left the reviewer confirmation transaction")

class RecoveryDbStore(RecoveryStore):
    def __init__(self, plan, items, auth_rows, audit_rows=(), progress_rows=()):
        super().__init__(plan, items, auth_rows, audit_rows, progress_rows)
        self.db = sqlite3.connect(":memory:", isolation_level=None)
        self.db.row_factory = sqlite3.Row
        plan_columns = ",".join(f"{name} BLOB" for name in _RECOVERY_PLAN_FIELDS)
        item_columns = ",".join(f"{name} BLOB" for name in _RECOVERY_ITEM_FIELDS)
        self.db.execute(f"CREATE TABLE organize_plans ({plan_columns})")
        self.db.execute(f"CREATE TABLE organize_plan_items ({item_columns})")
        self.db.execute("CREATE TABLE organize_audit(audit_id INTEGER PRIMARY KEY AUTOINCREMENT,"
                        "profile_id TEXT,plan_id TEXT,item_id TEXT,actor_kind TEXT,action TEXT,"
                        "decision TEXT,occurred_at_utc TEXT,details_json TEXT)")
        names = ",".join(_RECOVERY_PLAN_FIELDS)
        marks = ",".join("?" for _ in _RECOVERY_PLAN_FIELDS)
        self.db.execute(f"INSERT INTO organize_plans({names}) VALUES({marks})",
                        tuple(self.plan[name] for name in _RECOVERY_PLAN_FIELDS))
        names = ",".join(_RECOVERY_ITEM_FIELDS)
        marks = ",".join("?" for _ in _RECOVERY_ITEM_FIELDS)
        for item in self.items:
            self.db.execute(f"INSERT INTO organize_plan_items({names}) VALUES({marks})",
                            tuple(item[name] for name in _RECOVERY_ITEM_FIELDS))

    @contextlib.contextmanager
    def transaction(self):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield self.db
            self.db.execute("COMMIT")
        except BaseException:
            if self.db.in_transaction:
                self.db.execute("ROLLBACK")
            raise

    def query(self, sql, params=()):
        if "FROM organize_grants g" in sql:
            return list(self.auth_rows)
        if "action='file_operation_progress'" in sql:
            return list(self.progress_rows)
        if "FROM organize_plans WHERE profile_id=?" in sql:
            return [{"plan_id": row[0]} for row in self.db.execute(
                "SELECT plan_id FROM organize_plans WHERE profile_id=? AND state IN "
                "('running','cancel_requested','unknown','needs_manual') ORDER BY plan_id", params).fetchall()]
        return list(self.audit_rows)

class RecoveryDirectory:
    def __init__(self, role, identity, fs):
        self.role = role
        self.identity_value = identity
        self.handle = object()
        self.handles = [self.handle]
        self.verified = type("Verified", (), {"identity": identity})()
        self.path = "C:\\synthetic\\" + role
        self._closed = False
        self._fs = fs

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self._closed = True
        return False

    def close(self):
        self._closed = True

class RecoveryFile:
    def __init__(self, identity, data=b"abc"):
        self.identity = identity
        self.data = data
        self.offset = 0

    def __enter__(self): return self
    def __exit__(self, *_): return False

class RecoveryFS:
    def __init__(self, source_root_id, destination_root_id, *, source_entries=(),
                 destination_entries=(), category_entries=(), open_error=False,
                 source_file_id=None, target_file_id=None, category_id=None):
        self.source_root_id = source_root_id
        self.destination_root_id = destination_root_id
        self.entries = {"source": list(source_entries), "destination": list(destination_entries),
                        "destination-category": list(category_entries)}
        self.open_error = open_error
        self.source_file_id = source_file_id
        self.target_file_id = target_file_id
        self.category_id = category_id
        self.open_count = 0
        self.content_read_count = 0
        self.file_changes = 0
        self.trace = []

    def open_directory(self, path, expected):
        if self.open_error:
            raise PermissionError("synthetic metadata access denied")
        self.open_count += 1
        if path.endswith("source"):
            role, actual = "source", self.source_root_id
        else:
            role, actual = "destination", self.destination_root_id
        if expected != actual:
            raise FileOrganizationWindowsError("directory identity changed")
        return RecoveryDirectory(role, actual, self)

    def open_directory_relative(self, root, parts, expected, **_):
        if root.role != "destination" or tuple(parts) != ("category",) or expected != self.category_id:
            raise FileOrganizationWindowsError("relative directory identity changed")
        self.open_count += 1
        return RecoveryDirectory("destination-category", expected, self)

    def enumerate_directory(self, directory):
        return list(self.entries[directory.role])

    @staticmethod
    def directory_case_sensitive(_handle):
        return False

    def open_file(self, parent, name, expected, _access):
        if parent.role == "source":
            actual = self.source_file_id
        else:
            actual = self.target_file_id
        self.trace.append({"operation": "open_file", "role": parent.role, "name": name,
                           "expected": expected.__dict__,
                           "actual": actual.__dict__ if actual else None})
        if expected != actual or name not in {"source.txt", "target.txt"}:
            raise FileOrganizationWindowsError("file identity changed")
        return RecoveryFile(actual)

    def file_facts(self, handle):
        self.trace.append({"operation": "file_facts", "size": len(handle.data), "modified_ns": 0})
        return {"size": len(handle.data), "modified_ns": 0}

    def _read(self, handle, size):
        self.content_read_count += 1
        result = handle.data[handle.offset:handle.offset + size]
        handle.offset += len(result)
        self.trace.append({"operation": "read", "returned_bytes": len(result)})
        return result

    @staticmethod
    def identity(handle):
        return handle.identity

def test_profile_gate():
    store = MemStore()
    store.conn.execute("INSERT INTO organize_plans VALUES(?,?,?,?,?,?,?,?)",
                       ("blocked-plan", store.profile_id, "unknown", None, "", "0" * 64, 0, None))
    planner = object.__new__(FileOrganizationPlanner)
    planner.store = store
    planner._assert_profile_recovery_clear()
    raise AssertionError("profile gate did not reject unresolved plan")

def run_profile_gate():
    store = MemStore()
    store.conn.execute("INSERT INTO organize_plans VALUES(?,?,?,?,?,?,?,?)",
                       ("blocked-plan", store.profile_id, "unknown", None, "", "0" * 64, 0, None))
    planner = object.__new__(FileOrganizationPlanner)
    planner.store = store
    try:
        planner._assert_profile_recovery_clear()
        raise AssertionError("unresolved plan was accepted")
    except FileOrganizationPlanError:
        check("profile gate rejects unresolved state", True, "unknown blocks same-profile planning/ticket path")
    store.conn.execute("UPDATE organize_plans SET state='partial'")
    planner._assert_profile_recovery_clear()
    check("profile gate permits clear profile", True, "no unresolved state remains")
    store.conn.execute("UPDATE organize_plans SET state='unknown'")
    planner = object.__new__(FileOrganizationPlanner)
    planner.store = store
    executor = object.__new__(FileOrganizationExecutor)
    executor.store = store
    executor.planner = planner
    executor._enabled = True
    executor._latched_reason = None
    executor._lock = threading.RLock()
    executor._active = {}
    blocked = []
    for name, operation in (
        ("planning", lambda: planner.prepare_from_search(object(), "s", "d")),
        ("final ticket", lambda: planner.prepare_final_ticket("blocked-plan", user_confirmed=True)),
        ("execution", lambda: executor.execute("blocked-plan", "0" * 64, user_confirmed=True)),
        ("claim", lambda: executor._claim("blocked-plan", "0" * 64)),
    ):
        try:
            operation()
        except (FileOrganizationPlanError, FileOrganizationExecutionError):
            blocked.append(name)
    check("profile gate covers planning, ticket, execution and claim", set(blocked) ==
          {"planning", "final ticket", "execution", "claim"}, json.dumps(blocked))

def test_profile_restart_child(db_path):
    class PersistedStore:
        profile_id = "synthetic-profile"
        faulted = False
        def query(self, sql, params=()):
            db = sqlite3.connect(str(db_path))
            db.row_factory = sqlite3.Row
            try: return list(db.execute(sql, params).fetchall())
            finally: db.close()
    planner = object.__new__(FileOrganizationPlanner)
    planner.store = PersistedStore()
    blocked = False
    try: planner._assert_profile_recovery_clear()
    except FileOrganizationPlanError: blocked = True
    check("restarted process retains persisted unresolved profile block", blocked,
          "fresh Python process reopened the same SQLite profile and rejected new planning")

def test_profile_gate_restart(root):
    db_path = root / "profile-restart.sqlite3"
    db = sqlite3.connect(str(db_path))
    try:
        db.execute("CREATE TABLE organize_plans(plan_id TEXT,profile_id TEXT,state TEXT)")
        db.execute("INSERT INTO organize_plans VALUES('persisted-unknown','synthetic-profile','unknown')")
        db.commit()
    finally:
        db.close()
    env = dict(os.environ)
    env["PYTHONPATH"] = str(REPO / "v2")
    run = subprocess.run([sys.executable, "-X", "utf8", str(Path(__file__)),
                          "profile_restart_child", str(db_path)],
                         capture_output=True, text=True, encoding="utf-8", timeout=15, env=env)
    child = json.loads(run.stdout) if run.returncode == 0 else {}
    child_results = child.get("results", [])
    check("profile block survives actual interpreter restart",
          run.returncode == 0 and len(child_results) == 1 and
          child_results[0].get("result") == "PASS",
          json.dumps({"returncode": run.returncode, "stdout": run.stdout,
                      "stderr": run.stderr}, ensure_ascii=False))

class SnapshotPlanner:
    def _recompute_plan_digest(self, plan, items, *, connection=None):
        if connection is None:
            raise AssertionError("digest read bypassed the active transaction")
        return plan["plan_digest_sha256"]
    def _snapshots_from_plan(self, plan, *, connection=None):
        if connection is None:
            raise AssertionError("snapshot read bypassed the active transaction")
        return object(), object()
    def _assert_grants_current(self, connection, source, destination, **kwargs):
        if not connection.in_transaction:
            raise AssertionError("grant check left the protected transaction")

class DiskStore:
    def __init__(self, path):
        self.path = str(path)
        self.profile_id = "synthetic-profile"
        self._lock = threading.RLock()
        c = sqlite3.connect(self.path)
        c.execute("PRAGMA journal_mode=WAL")
        c.executescript("""
          CREATE TABLE organize_plans(plan_id TEXT, profile_id TEXT, state TEXT,
             ticket_hash_sha256 TEXT, expires_at_utc TEXT, plan_digest_sha256 TEXT,
             skill_revision INTEGER, cancel_requested_at_utc TEXT);
          CREATE TABLE organize_plan_items(item_id TEXT, plan_id TEXT, state TEXT, ordinal INTEGER);
          CREATE TABLE write_probe(value TEXT);
          CREATE TABLE organize_grants(grant_id TEXT PRIMARY KEY,profile_id TEXT,revision INTEGER,
            enabled INTEGER,permission_id TEXT,directory_id TEXT,revoked_at_utc TEXT);
          CREATE TABLE organize_audit(audit_id INTEGER PRIMARY KEY AUTOINCREMENT,profile_id TEXT,
            plan_id TEXT,item_id TEXT,actor_kind TEXT,action TEXT,decision TEXT,
            occurred_at_utc TEXT,details_json TEXT);
          CREATE TRIGGER revoke_active_plan AFTER UPDATE OF enabled ON organize_grants
          WHEN NEW.enabled=0 BEGIN
            UPDATE organize_plans SET state='cancel_requested' WHERE profile_id=NEW.profile_id AND state='running';
          END;
        """)
        c.execute("INSERT INTO organize_plans VALUES('p','synthetic-profile','running',?,?,'digest',1,NULL)",
                  ("a" * 64, "2099-01-01T00:00:00Z"))
        c.execute("INSERT INTO organize_plan_items VALUES('i','p','running',0)")
        c.execute("INSERT INTO organize_grants VALUES('g','synthetic-profile',1,1,"
                  "'filesystem.organize_source','dir',NULL)")
        c.commit()
        c.close()
    @contextlib.contextmanager
    def transaction(self):
        with self._lock:
            c = sqlite3.connect(self.path, timeout=0.5, isolation_level=None)
            c.row_factory = sqlite3.Row
            try:
                c.execute("PRAGMA busy_timeout=500")
                c.execute("BEGIN IMMEDIATE")
                yield c
                c.execute("COMMIT")
            except BaseException:
                if c.in_transaction:
                    c.execute("ROLLBACK")
                raise
            finally:
                c.close()

    def query(self, sql, params=()):
        with self._lock:
            c = sqlite3.connect(self.path, timeout=0.5, isolation_level=None)
            c.row_factory = sqlite3.Row
            try:
                c.execute("PRAGMA busy_timeout=500")
                return list(c.execute(sql, params).fetchall())
            finally:
                c.close()

def test_chunk_guard_transaction_boundary(root):
    db = root / "chunk-guard.sqlite3"
    store = DiskStore(db)
    executor = object.__new__(FileOrganizationExecutor)
    executor.store = store
    executor.planner = SnapshotPlanner()
    executor._latched_reason = None
    executor._lock = threading.RLock()
    executor._active = {}
    # Negative-control: show that this writer probe detects a held BEGIN IMMEDIATE.
    holder = sqlite3.connect(str(db), timeout=0.1, isolation_level=None)
    holder.execute("BEGIN IMMEDIATE")
    neg = {}
    def negative_writer():
        c = sqlite3.connect(str(db), timeout=0.1, isolation_level=None)
        try:
            c.execute("BEGIN IMMEDIATE")
            neg["unexpected"] = True
            c.execute("ROLLBACK")
        except sqlite3.OperationalError as exc:
            neg["blocked"] = "locked" in str(exc).casefold() or "busy" in str(exc).casefold()
        finally:
            c.close()
    t = threading.Thread(target=negative_writer)
    t.start(); t.join(2)
    holder.execute("ROLLBACK"); holder.close()
    check("writer probe negative self-test", neg.get("blocked") is True,
          "second independent connection is blocked while a write transaction is deliberately held")
    guard = executor._chunk_guard("p", "i", "a" * 64)
    guard.__enter__()
    outcome = {}
    def candidate_writer():
        c = sqlite3.connect(str(db), timeout=0.2, isolation_level=None)
        try:
            c.execute("PRAGMA busy_timeout=200")
            c.execute("BEGIN IMMEDIATE")
            c.execute("INSERT INTO write_probe VALUES('revocation-writer')")
            c.execute("COMMIT")
            outcome["committed"] = True
        except Exception as exc:
            outcome["error"] = type(exc).__name__ + ":" + str(exc)
            if c.in_transaction:
                c.execute("ROLLBACK")
        finally:
            c.close()
    writer = threading.Thread(target=candidate_writer)
    writer.start(); writer.join(2)
    guard.__exit__(None, None, None)
    check("short transaction allows concurrent revocation writer", outcome.get("committed") is True,
          json.dumps(outcome, ensure_ascii=False))
    check("transaction guard released before filesystem body", not writer.is_alive(),
          "writer completed while the guard context was yielded")
    cancel_event = threading.Event()
    io_started = threading.Event()
    release_io = threading.Event()
    revoke_done = threading.Event()
    io_result = {}
    revoke_result = {}
    callback_facts = []
    executor._active = {"p": cancel_event}
    def committed_callback(plan_ids):
        enabled = store.query("SELECT enabled FROM organize_grants WHERE grant_id='g'")[0]["enabled"]
        callback_facts.append({"plan_ids": plan_ids, "grant_enabled_after_commit": int(enabled)})
        executor.notify_authorization_changed(plan_ids)
    permissions = FileOrganizationPermissions(store, change_callback=committed_callback)
    def held_filesystem_operation():
        try:
            with executor._chunk_guard("p", "i", "a" * 64, cancel_event=cancel_event,
                                       deadline=time.monotonic() + 10.0):
                io_started.set()
                io_result["completed_current_atomic_step"] = release_io.wait(3.0)
            try:
                with executor._chunk_guard("p", "i", "a" * 64, cancel_event=cancel_event,
                                           deadline=time.monotonic() + 10.0):
                    io_result["next_step_started"] = True
            except FileOrganizationExecutionError:
                io_result["next_step_rejected"] = True
        except BaseException as exc:
            io_result["error"] = type(exc).__name__ + ":" + str(exc)
    def revoke_during_io():
        try:
            revoke_result["revoked"] = permissions.revoke_grant("g", user_confirmed=True)
        except BaseException as exc:
            revoke_result["error"] = type(exc).__name__ + ":" + str(exc)
        finally:
            revoke_done.set()
    io_thread = threading.Thread(target=held_filesystem_operation, name="synthetic-filesystem-step")
    io_thread.start()
    entered = io_started.wait(2.0)
    revoke_thread = threading.Thread(target=revoke_during_io, name="synthetic-revocation")
    revoke_thread.start()
    revoked_before_io_release = revoke_done.wait(2.0) if entered else False
    cancel_set_before_io_release = cancel_event.is_set() and not release_io.is_set()
    release_io.set()
    io_thread.join(3.0); revoke_thread.join(3.0)
    check("grant revocation commits during blocked I/O and stops next step",
          entered and revoked_before_io_release and cancel_set_before_io_release and
          revoke_result.get("revoked") is True and
          callback_facts == [{"plan_ids": ("p",), "grant_enabled_after_commit": 0}] and
          io_result.get("completed_current_atomic_step") is True and
          io_result.get("next_step_rejected") is True and
          io_result.get("next_step_started") is not True and
          not io_thread.is_alive() and not revoke_thread.is_alive(),
          json.dumps({"entered_io": entered, "revoked_before_io_release": revoked_before_io_release,
                      "cancel_set_before_io_release": cancel_set_before_io_release,
                      "revoke": revoke_result, "callback": callback_facts, "io": io_result,
                      "threads_alive": [io_thread.is_alive(), revoke_thread.is_alive()]},
                     ensure_ascii=False))

class PermissionTestStore:
    def __init__(self):
        self.profile_id = "synthetic-profile"
        self.conn = sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript("""
          CREATE TABLE organize_plans(plan_id TEXT PRIMARY KEY,state TEXT NOT NULL);
          CREATE TABLE organize_grants(grant_id TEXT PRIMARY KEY,profile_id TEXT,revision INTEGER,
            enabled INTEGER,permission_id TEXT,directory_id TEXT,revoked_at_utc TEXT);
          CREATE TABLE organize_audit(audit_id INTEGER PRIMARY KEY AUTOINCREMENT,profile_id TEXT,
            plan_id TEXT,actor_kind TEXT,action TEXT,decision TEXT,occurred_at_utc TEXT,details_json TEXT);
          INSERT INTO organize_plans VALUES('p','running');
          INSERT INTO organize_grants VALUES('g','synthetic-profile',1,1,
            'filesystem.organize_source','dir',NULL);
          CREATE TRIGGER revoke_interrupts_active_plan AFTER UPDATE OF enabled ON organize_grants
          WHEN NEW.enabled=0 BEGIN
            UPDATE organize_plans SET state='cancel_requested' WHERE plan_id='p' AND state='running';
          END;
        """)

    @contextlib.contextmanager
    def transaction(self):
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            yield self.conn
            self.conn.execute("COMMIT")
        except BaseException:
            if self.conn.in_transaction: self.conn.execute("ROLLBACK")
            raise

def test_listener():
    event = threading.Event()
    other_event = threading.Event()
    executor = object.__new__(FileOrganizationExecutor)
    executor._lock = threading.RLock()
    executor._active = {"p": event, "p2": other_event}
    store = PermissionTestStore()
    permissions = FileOrganizationPermissions(store)
    observations = []
    def callback(plan_ids):
        observations.append({"plan_ids": plan_ids, "transaction_active": store.conn.in_transaction})
        executor.notify_authorization_changed(plan_ids)
    permissions.add_change_listener(callback)
    revoked = permissions.revoke_grant("g", user_confirmed=True)
    plan_state = store.conn.execute("SELECT state FROM organize_plans WHERE plan_id='p'").fetchone()[0]
    missing_rejected = False
    try: permissions.revoke_grant("missing", user_confirmed=True)
    except PermissionError: missing_rejected = True
    check("real revoke commits before notifying and cancels active plan",
          revoked and event.is_set() and plan_state == "cancel_requested" and
          len(observations) == 1 and observations[0]["plan_ids"] == ("p",) and
          observations[0]["transaction_active"] is False,
          json.dumps({"revoked": revoked, "event_set": event.is_set(), "plan_state": plan_state,
                      "notifications": observations}))
    check("failed revoke emits no cancellation notification",
          missing_rejected and len(observations) == 1 and not other_event.is_set(),
          json.dumps({"missing_rejected": missing_rejected, "notifications": len(observations),
                      "unrelated_event_set": other_event.is_set()}))
    store.conn.close()

def test_row_snapshot():
    item = {name: None for name in _RECOVERY_ITEM_FIELDS}
    item.update(item_id="i", plan_id="p", ordinal=0, operation_mode="same_volume_move",
                state="running", side_effect_code="intent_recorded")
    first = _recovery_row_sha256(item, _RECOVERY_ITEM_FIELDS)
    item["side_effect_code"] = "temp_cleanup_requested"
    second = _recovery_row_sha256(item, _RECOVERY_ITEM_FIELDS)
    check("recovery snapshot detects ledger changes", first != second,
          "side-effect mutation invalidates the reviewer observation fingerprint")

def recovery_fixture(outcome_case):
    src_root = FileIdentity("0000000000000001", "1" * 32)
    dst_root = FileIdentity("0000000000000002", "2" * 32)
    src_file = FileIdentity(src_root.volume_serial_hex, "3" * 32)
    category_id = FileIdentity(dst_root.volume_serial_hex, "4" * 32)
    target_id = FileIdentity(dst_root.volume_serial_hex, "5" * 32)
    plan = {name: None for name in _RECOVERY_PLAN_FIELDS}
    plan.update(plan_id="recovery-plan", profile_id="synthetic-profile", state="unknown",
                schema_version=1, plan_digest_sha256="a" * 64,
                source_directory_id="source-dir", destination_directory_id="destination-dir",
                source_grant_id="source-grant", destination_grant_id="destination-grant",
                source_grant_revision=1, destination_grant_revision=1,
                source_recursive_scope=0, destination_recursive_scope=1, skill_revision=1,
                rule_version="synthetic", created_at_utc="2026-01-01T00:00:00Z",
                expires_at_utc="2099-01-01T00:00:00Z")
    item = {name: None for name in _RECOVERY_ITEM_FIELDS}
    item.update(item_id="item-1", plan_id=plan["plan_id"], ordinal=0,
                operation_mode="same_volume_move", state="unknown", phase="moving",
                source_relative_parts_json='["source.txt"]',
                target_relative_parts_json='["category","target.txt"]',
                source_root_volume_hex=src_root.volume_serial_hex,
                source_root_file_id_hex=src_root.file_id_hex,
                source_parent_volume_hex=src_root.volume_serial_hex,
                source_parent_file_id_hex=src_root.file_id_hex,
                source_file_volume_hex=src_file.volume_serial_hex,
                source_file_id_hex=src_file.file_id_hex,
                source_size_bytes=3, source_modified_ns=0,
                destination_root_volume_hex=dst_root.volume_serial_hex,
                destination_root_file_id_hex=dst_root.file_id_hex,
                side_effect_code="intent_recorded", bytes_copied=0)
    source_entry = type("Entry", (), {"name": "source.txt", "identity": src_file,
                                       "is_directory": False, "attributes": 0})()
    category_entry = type("Entry", (), {"name": "category", "identity": category_id,
                                         "is_directory": True, "attributes": 0})()
    target_entry = type("Entry", (), {"name": "target.txt", "identity": src_file,
                                       "is_directory": False, "attributes": 0})()
    temp_entry = type("Entry", (), {"name": ".organize-temp", "identity": target_id,
                                     "is_directory": False, "attributes": 0})()
    source_entries = [source_entry]
    destination_entries = []
    category_entries = []
    progress_rows = []
    open_error = False
    content_mode = False
    if outcome_case == "target_only":
        source_entries = []
        destination_entries = [category_entry]
        category_entries = [target_entry]
        item["destination_parent_volume_hex"] = category_id.volume_serial_hex
        item["destination_parent_file_id_hex"] = category_id.file_id_hex
    elif outcome_case == "temp_only":
        destination_entries = [category_entry]
        category_entries = [temp_entry]
        item["destination_parent_volume_hex"] = category_id.volume_serial_hex
        item["destination_parent_file_id_hex"] = category_id.file_id_hex
        item["temp_leaf_name"] = ".organize-temp"
        item["side_effect_code"] = "temp_data_written"
        progress_rows = [{"item_id": "item-1", "decision": "temp_created",
                          "details_json": json.dumps({"file_identity": target_id.__dict__})}]
    elif outcome_case == "identity_changed":
        source_entries = [type("Entry", (), {"name": "source.txt",
            "identity": FileIdentity(src_root.volume_serial_hex, "9" * 32),
            "is_directory": False, "attributes": 0})()]
    elif outcome_case == "ambiguous":
        item["side_effect_code"] = "temp_data_written"
    elif outcome_case == "unreadable":
        open_error = True
    elif outcome_case == "source_and_target":
        content_mode = True
        item["operation_mode"] = "cross_volume_copy_keep_source"
        item["source_sha256"] = hashlib.sha256(b"abc").hexdigest()
        item["destination_file_identity_json"] = json.dumps(target_id.__dict__)
        item["destination_parent_volume_hex"] = category_id.volume_serial_hex
        item["destination_parent_file_id_hex"] = category_id.file_id_hex
        destination_entries = [category_entry]
        category_entries = [type("Entry", (), {"name": "target.txt", "identity": target_id,
            "is_directory": False, "attributes": 0})()]
    auth_rows = [
        {"grant_id": "source-grant", "permission_id": RecoveryPermissions.SOURCE,
         "directory_id": "source-dir", "revision": 1, "recursive_scope": 0,
         "grant_enabled": 1, "revoked_at_utc": None, "canonical_path": "C:\\synthetic\\source",
         "volume_serial_hex": src_root.volume_serial_hex, "file_id_hex": src_root.file_id_hex,
         "directory_enabled": 1, "skill_enabled": 1},
        {"grant_id": "destination-grant", "permission_id": RecoveryPermissions.DESTINATION,
         "directory_id": "destination-dir", "revision": 1, "recursive_scope": 1,
         "grant_enabled": 1, "revoked_at_utc": None, "canonical_path": "C:\\synthetic\\destination",
         "volume_serial_hex": dst_root.volume_serial_hex, "file_id_hex": dst_root.file_id_hex,
         "directory_enabled": 1, "skill_enabled": 1},
    ]
    if outcome_case == "access_denied":
        auth_rows = auth_rows[:1]
    store = RecoveryStore(plan, [item], auth_rows, progress_rows=progress_rows)
    planner = RecoveryPlanner(store)
    fs = RecoveryFS(src_root, dst_root, source_entries=source_entries,
                    destination_entries=destination_entries, category_entries=category_entries,
                    open_error=open_error, source_file_id=src_file,
                    target_file_id=target_id if content_mode else src_file,
                    category_id=category_id)
    executor = object.__new__(FileOrganizationExecutor)
    executor.store, executor.planner, executor.fs = store, planner, fs
    executor._lock = threading.RLock()
    executor._active = {}
    executor._latched_reason = None
    return executor, store, fs

def test_recovery_outcome_matrix():
    expected = {
        "observed_no_effect": "observed_no_effect",
        "source_and_target": "observed_source_and_target",
        "target_only": "observed_target_only",
        "temp_only": "observed_temp_only",
        "identity_changed": "identity_changed",
        "access_denied": "access_denied",
        "unreadable": "unreadable",
        "ambiguous": "ambiguous",
    }
    all_good = True
    observed = []
    for case, expected_outcome in expected.items():
        executor, store, fs = recovery_fixture(case)
        result = executor._observe_recovery_plan("recovery-plan")
        actual = str(result.get("outcome"))
        expected_handles = 0 if case == "access_denied" else (0 if case == "unreadable" else None)
        check(f"recovery outcome {case}", actual == expected_outcome and
              (expected_handles is None or result["handles_opened"] == expected_handles) and
              result["database_changed"] is False and result["filesystem_changed"] is False and
              store.write_count == 0 and fs.file_changes == 0,
              json.dumps({"expected": expected_outcome, "actual": actual,
                          "handles_opened": result.get("handles_opened"),
                          "content_read": result.get("file_contents_read"),
                          "observer_items": result.get("items"), "observer_reason": result.get("reason"),
                          "reads": fs.content_read_count, "trace": fs.trace, "db_writes": store.write_count,
                          "file_changes": fs.file_changes}, ensure_ascii=False))
        observed.append(actual)
        all_good = all_good and actual == expected_outcome
    check("all eight recovery classifications are covered", len(observed) == 8 and
          set(observed) == set(expected.values()), json.dumps(observed))

def test_recovery_reviewer_audit():
    executor, seed, fs = recovery_fixture("observed_no_effect")
    store = RecoveryDbStore(seed.plan, seed.items, seed.auth_rows)
    executor.store = store
    executor.planner = RecoveryPlanner(store)
    stale = executor._observe_recovery_plan("recovery-plan")
    executor._active["recovery-plan"] = threading.Event()
    active_rejected = False
    try:
        executor.confirm_recovery_review("recovery-plan", "maintain_block",
            stale["evidence_sha256"], user_confirmed=True)
    except FileOrganizationExecutionError:
        active_rejected = True
    executor._active.clear()
    audit_after_active = store.db.execute("SELECT COUNT(*) FROM organize_audit").fetchone()[0]
    store.db.execute("UPDATE organize_plans SET terminal_detail_safe='concurrent ledger change' "
                     "WHERE plan_id='recovery-plan'")
    stale_rejected = False
    try:
        executor.confirm_recovery_review("recovery-plan", "maintain_block",
            stale["evidence_sha256"], user_confirmed=True)
    except FileOrganizationExecutionError:
        stale_rejected = True
    audit_after_stale = store.db.execute("SELECT COUNT(*) FROM organize_audit").fetchone()[0]
    fresh = executor._observe_recovery_plan("recovery-plan")
    confirmation_required = False
    try:
        executor.confirm_recovery_review("recovery-plan", "maintain_block",
            fresh["evidence_sha256"], user_confirmed=False)
    except FileOrganizationExecutionError:
        confirmation_required = True
    result = executor.confirm_recovery_review("recovery-plan", "maintain_block",
        fresh["evidence_sha256"], user_confirmed=True)
    plan_state = store.db.execute("SELECT state FROM organize_plans WHERE plan_id='recovery-plan'").fetchone()[0]
    audit = store.db.execute("SELECT actor_kind,action,decision,details_json FROM organize_audit").fetchall()
    check("review evidence is one-shot and requires explicit user confirmation",
          active_rejected and audit_after_active == 0 and stale_rejected and audit_after_stale == 0 and confirmation_required and
          result["audit_recorded"] and result["filesystem_changed"] is False,
          json.dumps({"active_rejected": active_rejected, "audit_after_active": audit_after_active,
                      "stale_rejected": stale_rejected, "audit_after_stale": audit_after_stale,
                      "confirmation_required": confirmation_required, "result": result}))
    check("maintain-block appends reviewer audit without resolving plan",
          plan_state == "unknown" and len(audit) == 1 and audit[0]["actor_kind"] == "recovery_reviewer"
          and audit[0]["action"] == "recovery_review_confirmed"
          and audit[0]["decision"] == "maintain_block" and fs.file_changes == 0,
          json.dumps({"plan_state": plan_state, "audit_count": len(audit),
                      "actor": audit[0]["actor_kind"] if audit else None,
                      "file_changes": fs.file_changes}))

def test_recovery_accept_observed_facts():
    executor, seed, fs = recovery_fixture("observed_no_effect")
    store = RecoveryDbStore(seed.plan, seed.items, seed.auth_rows)
    executor.store = store
    executor.planner = RecoveryPlanner(store)
    observed = executor._observe_recovery_plan("recovery-plan")
    result = executor.confirm_recovery_review("recovery-plan", "accept_observed_facts",
        observed["evidence_sha256"], user_confirmed=True)
    plan_state = store.db.execute(
        "SELECT state FROM organize_plans WHERE plan_id='recovery-plan'").fetchone()[0]
    item = store.db.execute(
        "SELECT state,phase,side_effect_code FROM organize_plan_items WHERE item_id='item-1'").fetchone()
    audit = store.db.execute(
        "SELECT actor_kind,action,decision,details_json FROM organize_audit").fetchone()
    details = json.loads(audit["details_json"]) if audit else {}
    check("reviewer accepts only observed no-effect facts and settles transactionally",
          result["audit_recorded"] and result["plan_state_changed"] and
          result["filesystem_changed"] is False and result["profile_blocked"] is False and
          plan_state == "failed" and item["state"] == "failed_no_effect" and
          item["phase"] == "terminal" and item["side_effect_code"] == "none" and
          audit["actor_kind"] == "recovery_reviewer" and
          audit["action"] == "recovery_review_confirmed" and
          audit["decision"] == "accept_observed_facts" and
          details["execution_resumed"] is False and details["automatic_retry"] is False and
          details["compensation_attempted"] is False and fs.file_changes == 0,
          json.dumps({"result": result, "plan_state": plan_state, "item": dict(item),
                      "audit": dict(audit) if audit else None,
                      "file_changes": fs.file_changes}, ensure_ascii=False))

class FakeRows:
    def __init__(self, values): self.values = values
    def fetchall(self): return self.values
    def fetchone(self): return self.values[0] if self.values else None

class FakeValidationConnection:
    def __init__(self, integrity_rows):
        self.integrity_rows = integrity_rows
        self.seen = []
    def execute(self, sql):
        self.seen.append(sql)
        if sql == "PRAGMA integrity_check": return FakeRows(self.integrity_rows)
        if sql == "PRAGMA foreign_key_check": return FakeRows([])
        raise AssertionError("unexpected SQL " + sql)

def test_integrity_check():
    orig_sig = FileOrganizationStore.__dict__["_schema_signature"]
    orig_expected = FileOrganizationStore.__dict__["_expected_schema_signature"]
    FileOrganizationStore._schema_signature = classmethod(lambda cls, conn: ("same",))
    FileOrganizationStore._expected_schema_signature = classmethod(lambda cls: ("same",))
    try:
        ok = FakeValidationConnection([("ok",)])
        FileOrganizationStore._validate_schema(ok)
        check("full integrity check positive", "PRAGMA integrity_check" in ok.seen and
              "PRAGMA quick_check(1)" not in ok.seen, repr(ok.seen))
        bad = FakeValidationConnection([("ok",), ("extra diagnostic",)])
        rejected = False
        try: FileOrganizationStore._validate_schema(bad)
        except FileOrganizationStoreError: rejected = True
        check("integrity check rejects additional diagnostics", rejected, "multi-row result fails closed")
    finally:
        FileOrganizationStore._schema_signature = orig_sig
        FileOrganizationStore._expected_schema_signature = orig_expected

def test_actual_sidecar_initialization(root):
    with tempfile.TemporaryDirectory(prefix="sidecar-init-", dir=str(root)) as td:
        path = Path(td) / FileOrganizationStore.DATABASE_NAME
        store = FileOrganizationStore(path, "synthetic-profile")
        mode = store.query("PRAGMA journal_mode")[0][0]
        integrity = store.query("PRAGMA integrity_check")[0][0]
        before_close = not store.faulted
        store.checkpoint_and_close()
        check("real synthetic sidecar initializes with WAL and full integrity check",
              mode.casefold() == "wal" and integrity.casefold() == "ok" and before_close and
              store._closed and not store.faulted,
              json.dumps({"journal_mode": mode, "integrity": integrity,
                          "closed": store._closed, "faulted": store.faulted}))

class FakeCheckpointConnection:
    def __init__(self, row): self.row = row; self.closed = 0
    def execute(self, sql):
        if sql == "PRAGMA wal_checkpoint(TRUNCATE)": return FakeRows([self.row])
        raise AssertionError("checkpoint should reject before later SQL")
    def close(self): self.closed += 1

def test_negative_checkpoint():
    for label, row in (("log_frames", (0, -1, 0)), ("checkpointed_frames", (0, 1, -1))):
        store = object.__new__(FileOrganizationStore)
        store._closed = False; store._fault = None; store._active_connections = 0
        store._checkpointing = False; store._lock = threading.RLock()
        connection = FakeCheckpointConnection(row)
        store._connect_raw = lambda connection=connection: connection
        rejected = False
        try: store.checkpoint_and_close()
        except StoreOutcomeUnknown: rejected = True
        check(f"negative WAL {label} fails closed", rejected and store.faulted and connection.closed == 1,
              json.dumps({"row": row, "rejected": rejected, "faulted": store.faulted,
                          "close_count": connection.closed}))

def test_bridge_latch_close():
    class Exec:
        active_count = 0
        latched = True
        status = "执行状态未能确认；本进程已停止后续文件操作。"
    bridge = FileOrganizationBridge(executor=Exec())
    allowed = bridge.prepareClose()
    check("latched idle bridge permits app exit and reports lock", allowed is True and
          bridge.statusCode == "execution_locked_until_exit" and "停止" in bridge.statusText,
          bridge.statusText)

def test_record_item_cleanup_guard():
    store = MemStore()
    store.conn.execute("INSERT INTO organize_plan_items(item_id,plan_id,state,side_effect_code) "
                       "VALUES('i','p','running','intent_recorded')")
    executor = object.__new__(FileOrganizationExecutor)
    executor.store = store
    executor._latched_reason = None
    executor._lock = threading.RLock()
    executor._active = {}
    executor._record_item_outcome("p", "i",
        {"state": "failed_no_effect", "side_effect": "temp_cleanup_requested"}, RuntimeError("synthetic"))
    row = store.conn.execute("SELECT state,side_effect_code FROM organize_plan_items WHERE item_id='i'").fetchone()
    check("unconfirmed temp cleanup cannot become failed_no_effect",
          row["state"] == "unknown" and row["side_effect_code"] == "temp_cleanup_requested",
          f"state={row['state']}; side_effect={row['side_effect_code']}")

def test_batch_timeout(root):
    store = MemStore()
    store.conn.execute("INSERT INTO organize_plans VALUES(?,?,?,?,?,?,?,?)",
                       ("p", store.profile_id, "running", None, "", "0" * 64, 0, None))
    executor = object.__new__(FileOrganizationExecutor)
    executor.store = store
    executor._lock = threading.RLock()
    executor._active = {}
    executor._latched_reason = None
    executor._record_batch_timeout("p")
    executor._record_batch_timeout("p")
    state = store.conn.execute("SELECT state FROM organize_plans WHERE plan_id='p'").fetchone()[0]
    count = store.conn.execute("SELECT COUNT(*) FROM organize_audit WHERE action='batch_deadline_reached'").fetchone()[0]
    check("deadline recorded once without retry", state == "cancel_requested" and count == 1,
          f"state={state}; timeout_audit_count={count}")
    before = FileOrganizationExecutor._require_before_deadline
    accepted_early = rejected_at_deadline = False
    try:
        before(time.monotonic() + 1.0)
        accepted_early = True
        try: before(time.monotonic() - 1.0)
        except FileOrganizationExecutionError: rejected_at_deadline = True
    except Exception:
        pass
    check("monotonic deadline accepts pre-deadline and rejects expired work",
          accepted_early and rejected_at_deadline,
          "deterministic past-deadline check stops the next guarded operation")

def test_latch_child():
    close_attempts = []
    handle = _OwnedHandle(0x1234, "synthetic-close-fault",
                          lambda raw: close_attempts.append(int(raw.value)) or False)
    close_failed = False
    try: handle.close()
    except FileHandleReleaseError: close_failed = True
    repeat_rejected = False
    try: handle.close()
    except FileHandleReleaseError: repeat_rejected = True
    check("simulated native close failure latches without retry or false release",
          close_failed and repeat_rejected and close_attempts == [0x1234] and
          not handle.closed and PROCESS_SAFETY_LATCH.latched,
          json.dumps({"close_failed": close_failed, "repeat_rejected": repeat_rejected,
                      "close_attempt_count": len(close_attempts), "closed": handle.closed,
                      "process_latched": PROCESS_SAFETY_LATCH.latched}))
    PROCESS_SAFETY_LATCH.trip("synthetic latch proof")
    class Trap:
        profile_id = "synthetic"
        faulted = False
        touched = False
        @property
        def active_count(self): return 0
        def __getattr__(self, name):
            self.touched = True
            raise AssertionError("plan/store was touched before global latch rejection")
    results = []
    for n in range(2):
        ex = object.__new__(FileOrganizationExecutor)
        ex._latched_reason = None
        ex._enabled = True
        ex._lock = threading.RLock()
        ex._active = {}
        ex.planner = Trap()
        ex.store = Trap()
        try: ex.execute("never-read", "0" * 64, user_confirmed=True)
        except FileOrganizationExecutionError as exc: results.append("rejected:" + str(exc))
    check("process latch survives executor reconstruction", len(results) == 2 and
          all(x.startswith("rejected:") for x in results),
          "two independently created executors rejected before planner/store access")

def test_native_probe(root):
    temp = tempfile.TemporaryDirectory(dir=str(root))
    path = Path(temp.name)
    try:
        child_path = path / "child"
        child_path.mkdir()
        fs = WindowsFileSystem()
        try:
            opened = fs.open_directory(str(path))
        except PermissionError as exc:
            RESULTS.append({"check": "native root identity and volume free-space probe",
                            "result": "ENV-BLOCKED", "details": type(exc).__name__ + ":" + str(exc)})
            return
        except FileOrganizationWindowsError as exc:
            if getattr(exc, "winerror", None) in {5, 50, 1}:
                RESULTS.append({"check": "native root identity and volume free-space probe",
                                "result": "ENV-BLOCKED", "details": type(exc).__name__ + ":" + str(exc)})
                return
            raise
        with opened as directory:
            identity = fs.identity(directory.handle)
            free = fs.volume_free_bytes(directory)
            check("native root identity and volume free-space probe",
                  identity == directory.verified.identity and free >= 0,
                  f"identity_match={identity == directory.verified.identity}; free_bytes={free}")
            with fs.open_directory_relative(directory, ("child",)) as child:
                child_match = fs.identity(child.handle) == child.verified.identity
            wrong_identity_rejected = False
            try:
                fs.open_directory_relative(directory, ("child",),
                    FileIdentity(identity.volume_serial_hex, "f" * 32))
            except FileOrganizationWindowsError:
                wrong_identity_rejected = True
            check("native single-component relative root identity verification",
                  child_match and wrong_identity_rejected,
                  json.dumps({"child_identity_match": child_match,
                              "wrong_identity_rejected": wrong_identity_rejected}))
            identity_cases = path / "identity-cases"
            identity_cases.mkdir()
            authorized = identity_cases / "authorized-root"
            (authorized / "branch" / "leaf").mkdir(parents=True)
            with fs.open_directory(str(authorized)) as authorized_handle:
                authorized_identity = authorized_handle.verified.identity
            moved_authorized = identity_cases / "authorized-root-old"
            authorized.rename(moved_authorized)
            (authorized / "branch" / "leaf").mkdir(parents=True)
            root_replacement_rejected = False
            try: fs.open_directory(str(authorized), authorized_identity)
            except FileOrganizationWindowsError: root_replacement_rejected = True

            branch_root = identity_cases / "branch-root"
            (branch_root / "branch" / "leaf").mkdir(parents=True)
            with fs.open_directory(str(branch_root)) as branch_handle:
                branch_root_identity = branch_handle.verified.identity
                with fs.open_directory_relative(branch_handle, ("branch", "leaf")) as leaf_handle:
                    old_leaf_identity = leaf_handle.verified.identity
            (branch_root / "branch").rename(branch_root / "branch-old")
            (branch_root / "branch" / "leaf").mkdir(parents=True)
            ancestor_replacement_rejected = False
            with fs.open_directory(str(branch_root), branch_root_identity) as branch_handle:
                try:
                    fs.open_directory_relative(branch_handle, ("branch", "leaf"), old_leaf_identity)
                except FileOrganizationWindowsError:
                    ancestor_replacement_rejected = True

            file_parent_path = identity_cases / "file-parent"
            file_parent_path.mkdir()
            original_file = file_parent_path / "source.bin"
            original_file.write_bytes(b"original authorized synthetic bytes")
            with fs.open_directory(str(file_parent_path)) as file_parent:
                with fs.open_file(file_parent, original_file.name, None, 0x80 | 0x100000) as original_handle:
                    old_file_identity = fs.identity(original_handle)
                original_file.rename(file_parent_path / "old.bin")
                original_file.write_bytes(b"replacement synthetic bytes")
                file_replacement_rejected = False
                try:
                    fs.open_file(file_parent, original_file.name, old_file_identity, 0x80 | 0x100000)
                except FileOrganizationWindowsError:
                    file_replacement_rejected = True
            check("native synthetic root, ancestor and source-file replacement are rejected",
                  root_replacement_rejected and ancestor_replacement_rejected and file_replacement_rejected,
                  json.dumps({"authorized_root_replaced": root_replacement_rejected,
                              "intermediate_ancestor_replaced": ancestor_replacement_rejected,
                              "source_file_replaced": file_replacement_rejected}, ensure_ascii=False))
            threshold = _required_destination_free_bytes(1024)
            class SpaceFS:
                def __init__(self, available): self.available = available
                def volume_free_bytes(self, _directory):
                    if isinstance(self.available, Exception): raise self.available
                    return self.available
            planner = object.__new__(FileOrganizationPlanner)
            planner.fs = SpaceFS(threshold)
            planner._require_destination_space(object(), 1024)
            enough_accepted = True
            planner.fs = SpaceFS(threshold - 1)
            insufficient_rejected = False
            try: planner._require_destination_space(object(), 1024)
            except FileOrganizationPlanError: insufficient_rejected = True
            planner.fs = SpaceFS(OSError("synthetic free-space query failure"))
            query_failure_rejected = False
            try: planner._require_destination_space(object(), 1024)
            except OSError: query_failure_rejected = True
            check("destination-space threshold and query failure fail closed",
                  enough_accepted and insufficient_rejected and query_failure_rejected,
                  json.dumps({"threshold": threshold, "enough_accepted": enough_accepted,
                              "insufficient_rejected": insufficient_rejected,
                              "query_failure_rejected": query_failure_rejected}))
        source_path = path / "move-source"
        destination_path = path / "move-destination"
        source_path.mkdir()
        destination_path.mkdir()
        payload = b"synthetic same-volume move verification\\n" * 1024
        source_file = source_path / "source.bin"
        target_file = destination_path / "target.bin"
        source_file.write_bytes(payload)
        try:
            with fs.open_directory(str(source_path)) as source_parent, \
                 fs.open_directory(str(destination_path), leaf_access=0x2) as target_parent:
                with fs.open_file(source_parent, source_file.name, None, 0x80 | 0x100000) as source_handle:
                    source_identity = fs.identity(source_handle)
                    source_facts = fs.file_facts(source_handle)
                moved_identity = fs.move_same_volume(
                    source_parent, source_file.name, source_identity, target_parent, target_file.name,
                    expected_size=source_facts["size"], expected_modified_ns=source_facts["modified_ns"],
                )
                absent = fs._confirm_absent(source_parent, source_file.name)
                with fs.open_file(target_parent, target_file.name, source_identity,
                                  0x80 | 0x100000) as target_handle:
                    target_identity = fs.identity(target_handle)
                    target_facts = fs.file_facts(target_handle)
            actual_hash = hashlib.sha256(target_file.read_bytes()).hexdigest()
            check("native synthetic same-volume move preserves identity and bytes",
                  absent and moved_identity == source_identity == target_identity and
                  source_facts == target_facts and target_file.read_bytes() == payload and
                  actual_hash == hashlib.sha256(payload).hexdigest() and not source_file.exists(),
                  json.dumps({"source_absent": absent, "source_identity": source_identity.__dict__,
                              "moved_identity": moved_identity.__dict__,
                              "target_identity": target_identity.__dict__,
                              "facts_equal": source_facts == target_facts,
                              "sha256": actual_hash, "source_exists": source_file.exists()},
                             ensure_ascii=False))
        except (PermissionError, OSError, FileOrganizationWindowsError) as exc:
            code = getattr(exc, "winerror", None)
            status = getattr(exc, "ntstatus", None)
            if code in {1, 5, 50} or status in {0xC0000005, 0xC0000008, 0xC0000022}:
                RESULTS.append({"check": "native synthetic same-volume move preserves identity and bytes",
                                "result": "ENV-BLOCKED",
                                "details": json.dumps({"type": type(exc).__name__, "winerror": code,
                                                       "ntstatus": status, "message": str(exc),
                                                       "handle_diagnostics": getattr(exc, "handle_diagnostics", None),
                                                       "source_still_exists": source_file.exists(),
                                                       "target_exists": target_file.exists()},
                                                      ensure_ascii=False)})
            else:
                raise
    finally:
        temp.cleanup()

def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "logical"
    with tempfile.TemporaryDirectory(prefix="central-fix01-probe-", dir=r"D:\codex\handoff") as td:
        root = Path(td)
        if mode == "latch":
            test_latch_child()
        elif mode == "native":
            test_native_probe(root)
        elif mode == "profile_restart_child":
            test_profile_restart_child(Path(sys.argv[2]))
        else:
            run_profile_gate()
            test_profile_gate_restart(root)
            test_chunk_guard_transaction_boundary(root)
            test_listener()
            test_row_snapshot()
            test_recovery_outcome_matrix()
            test_recovery_reviewer_audit()
            test_recovery_accept_observed_facts()
            test_integrity_check()
            test_actual_sidecar_initialization(root)
            test_negative_checkpoint()
            test_bridge_latch_close()
            test_batch_timeout(root)
            test_record_item_cleanup_guard()
    payload = json.dumps({"mode": mode, "results": RESULTS}, ensure_ascii=False, indent=2) + "\n"
    evidence_json = os.environ.get("CENTRAL_FIX01_JSON")
    if evidence_json:
        Path(evidence_json).write_text(payload, encoding="utf-8")
    print(payload, end="")

if __name__ == "__main__":
    main()
