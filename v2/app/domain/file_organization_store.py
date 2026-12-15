"""Profile-local V2 file-organization sidecar.

This store never opens the V1 database. Callers must pass an explicitly
isolated profile path until a separate product-opening order is issued.
"""
from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
import re
import os
import uuid
import sqlite3
import threading
from typing import Iterator


PROCESS_INSTANCE = uuid.uuid4().hex


class FileOrganizationStoreError(RuntimeError):
    pass


class StoreOutcomeUnknown(FileOrganizationStoreError):
    """A commit/rollback/checkpoint result could not be established."""


class FileOrganizationStore:
    SCHEMA_VERSION = 2
    DATABASE_NAME = "file_organize_v1.sqlite3"
    _SCHEMA_SQL = r"""
CREATE TABLE organize_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
-- schema_version=1; profile_id 必须与当前 V2 profile identity 精确匹配。

CREATE TABLE organize_skill_state (
    skill_id TEXT PRIMARY KEY CHECK (skill_id = 'file.organize'),
    enabled INTEGER NOT NULL CHECK (enabled IN (0, 1)),
    revision INTEGER NOT NULL CHECK (revision >= 1),
    updated_at_utc TEXT NOT NULL
);

CREATE TABLE organize_directories (
    directory_id TEXT PRIMARY KEY,
    profile_id TEXT NOT NULL,
    canonical_path TEXT NOT NULL,
    volume_serial_hex TEXT NOT NULL CHECK (length(volume_serial_hex) = 16),
    file_id_hex TEXT NOT NULL CHECK (length(file_id_hex) = 32),
    identity_format INTEGER NOT NULL CHECK (identity_format = 1),
    filesystem_kind TEXT NOT NULL,
    enabled INTEGER NOT NULL CHECK (enabled IN (0, 1)),
    revision INTEGER NOT NULL CHECK (revision >= 1),
    created_at_utc TEXT NOT NULL,
    updated_at_utc TEXT NOT NULL,
    UNIQUE (profile_id, volume_serial_hex, file_id_hex)
);

CREATE TABLE organize_grants (
    grant_id TEXT PRIMARY KEY,
    profile_id TEXT NOT NULL,
    skill_id TEXT NOT NULL CHECK (skill_id = 'file.organize'),
    permission_id TEXT NOT NULL CHECK (
        permission_id IN ('filesystem.organize_source', 'filesystem.organize_dest')
    ),
    directory_id TEXT NOT NULL REFERENCES organize_directories(directory_id),
    recursive_scope INTEGER NOT NULL CHECK (recursive_scope IN (0, 1)),
    enabled INTEGER NOT NULL CHECK (enabled IN (0, 1)),
    revision INTEGER NOT NULL CHECK (revision >= 1),
    granted_at_utc TEXT NOT NULL,
    revoked_at_utc TEXT,
    UNIQUE (profile_id, skill_id, permission_id, directory_id)
);

CREATE TABLE organize_plans (
    plan_id TEXT PRIMARY KEY,
    profile_id TEXT NOT NULL,
    state TEXT NOT NULL CHECK (state IN (
        'planned','reviewed','ready','running','cancel_requested','succeeded',
        'partial','failed','cancelled','invalidated','unknown','needs_manual'
    )),
    schema_version INTEGER NOT NULL CHECK (schema_version = 1),
    plan_digest_sha256 TEXT NOT NULL CHECK (length(plan_digest_sha256) = 64),
    source_directory_id TEXT NOT NULL REFERENCES organize_directories(directory_id),
    destination_directory_id TEXT NOT NULL REFERENCES organize_directories(directory_id),
    source_grant_id TEXT NOT NULL REFERENCES organize_grants(grant_id),
    destination_grant_id TEXT NOT NULL REFERENCES organize_grants(grant_id),
    source_grant_revision INTEGER NOT NULL CHECK (source_grant_revision >= 1),
    destination_grant_revision INTEGER NOT NULL CHECK (destination_grant_revision >= 1),
    source_recursive_scope INTEGER NOT NULL CHECK (source_recursive_scope IN (0, 1)),
    destination_recursive_scope INTEGER NOT NULL CHECK (destination_recursive_scope IN (0, 1)),
    skill_revision INTEGER NOT NULL CHECK (skill_revision >= 1),
    rule_version TEXT NOT NULL,
    created_at_utc TEXT NOT NULL,
    expires_at_utc TEXT NOT NULL,
    first_confirmed_at_utc TEXT,
    final_confirmed_at_utc TEXT,
    ticket_hash_sha256 TEXT UNIQUE,
    claimed_at_utc TEXT,
    cancel_requested_at_utc TEXT,
    invalidation_reason_code TEXT,
    terminal_reason_code TEXT,
    terminal_detail_safe TEXT,
    CHECK (claimed_at_utc IS NULL OR ticket_hash_sha256 IS NOT NULL)
);

CREATE TABLE organize_plan_items (
    item_id TEXT PRIMARY KEY,
    plan_id TEXT NOT NULL REFERENCES organize_plans(plan_id),
    ordinal INTEGER NOT NULL CHECK (ordinal >= 0),
    operation_mode TEXT NOT NULL CHECK (operation_mode IN ('same_volume_move','cross_volume_copy_keep_source')),
    state TEXT NOT NULL CHECK (state IN (
        'planned','skipped_conflict','skipped_by_user','not_attempted','running',
        'succeeded_move','succeeded_copy_source_retained','failed_no_effect','unknown','needs_manual'
    )),
    phase TEXT NOT NULL CHECK (phase IN (
        'not_started','preflight','creating_directory','moving','creating_temp','copying',
        'flushing_temp','verifying_temp','publishing','cleaning_temp','terminal'
    )),
    source_relative_parts_json TEXT NOT NULL,
    target_relative_parts_json TEXT NOT NULL,
    source_root_volume_hex TEXT NOT NULL,
    source_root_file_id_hex TEXT NOT NULL,
    source_parent_volume_hex TEXT NOT NULL,
    source_parent_file_id_hex TEXT NOT NULL,
    source_file_volume_hex TEXT NOT NULL,
    source_file_id_hex TEXT NOT NULL,
    source_size_bytes INTEGER NOT NULL CHECK (source_size_bytes >= 0),
    source_modified_ns INTEGER NOT NULL,
    destination_root_volume_hex TEXT NOT NULL,
    destination_root_file_id_hex TEXT NOT NULL,
    destination_parent_volume_hex TEXT,
    destination_parent_file_id_hex TEXT,
    created_directory_identity_json TEXT,
    source_sha256 TEXT,
    destination_file_identity_json TEXT,
    destination_sha256 TEXT,
    temp_leaf_name TEXT,
    bytes_copied INTEGER NOT NULL DEFAULT 0 CHECK (bytes_copied >= 0),
    operation_started_at_utc TEXT,
    operation_finished_at_utc TEXT,
    side_effect_code TEXT NOT NULL DEFAULT 'none' CHECK (side_effect_code IN (
        'none','intent_recorded','directory_created','temp_created','temp_data_written',
        'temp_flushed','same_volume_move_published','cross_volume_copy_published_source_retained',
        'temp_cleanup_requested','temp_cleanup_confirmed','temp_cleanup_failed','unknown'
    )),
    error_class TEXT,
    error_code TEXT,
    updated_at_utc TEXT NOT NULL,
    UNIQUE (plan_id, ordinal),
    UNIQUE (plan_id, item_id)
);

CREATE TABLE organize_audit (
    audit_id INTEGER PRIMARY KEY AUTOINCREMENT,
    profile_id TEXT NOT NULL,
    plan_id TEXT REFERENCES organize_plans(plan_id),
    item_id TEXT REFERENCES organize_plan_items(item_id),
    actor_kind TEXT NOT NULL CHECK (actor_kind IN ('user','system','recovery_reviewer')),
    action TEXT NOT NULL,
    decision TEXT NOT NULL,
    occurred_at_utc TEXT NOT NULL,
    details_json TEXT NOT NULL CHECK (json_valid(details_json) = 1)
);

CREATE INDEX organize_items_plan_state_idx ON organize_plan_items(plan_id, state, ordinal);
CREATE INDEX organize_audit_plan_time_idx ON organize_audit(plan_id, occurred_at_utc, audit_id);

-- Service transaction must validate both grant roles/profile/directory/enabled/revision/scope
-- before INSERT and before issuing/consuming a ticket. Existing plans never refresh snapshots.
CREATE TRIGGER validate_plan_grants_before_insert
BEFORE INSERT ON organize_plans
WHEN NOT EXISTS (
    SELECT 1 FROM organize_grants g
    WHERE g.grant_id = NEW.source_grant_id
      AND g.profile_id = NEW.profile_id
      AND g.skill_id = 'file.organize'
      AND g.permission_id = 'filesystem.organize_source'
      AND g.directory_id = NEW.source_directory_id
      AND g.enabled = 1 AND g.revoked_at_utc IS NULL
      AND g.revision = NEW.source_grant_revision
      AND g.recursive_scope = NEW.source_recursive_scope
      AND EXISTS (
          SELECT 1 FROM organize_directories d
          WHERE d.directory_id = g.directory_id
            AND d.profile_id = NEW.profile_id
            AND d.enabled = 1
      )
) OR NOT EXISTS (
    SELECT 1 FROM organize_grants g
    WHERE g.grant_id = NEW.destination_grant_id
      AND g.profile_id = NEW.profile_id
      AND g.skill_id = 'file.organize'
      AND g.permission_id = 'filesystem.organize_dest'
      AND g.directory_id = NEW.destination_directory_id
      AND g.enabled = 1 AND g.revoked_at_utc IS NULL
      AND g.revision = NEW.destination_grant_revision
      AND g.recursive_scope = NEW.destination_recursive_scope
      AND EXISTS (
          SELECT 1 FROM organize_directories d
          WHERE d.directory_id = g.directory_id
            AND d.profile_id = NEW.profile_id
            AND d.enabled = 1
      )
)
OR NOT EXISTS (
    SELECT 1 FROM organize_skill_state s
    WHERE s.skill_id = 'file.organize'
      AND s.enabled = 1
      AND s.revision = NEW.skill_revision
)
BEGIN
    SELECT RAISE(ABORT, 'plan_grant_snapshot_mismatch');
END;

CREATE TRIGGER keep_plan_authorization_snapshot_immutable
BEFORE UPDATE OF profile_id, plan_digest_sha256, source_directory_id, destination_directory_id,
                 source_grant_id, destination_grant_id, source_grant_revision,
                 destination_grant_revision, source_recursive_scope, destination_recursive_scope,
                 skill_revision ON organize_plans
WHEN OLD.profile_id IS NOT NEW.profile_id
  OR OLD.plan_digest_sha256 IS NOT NEW.plan_digest_sha256
  OR OLD.source_directory_id IS NOT NEW.source_directory_id
  OR OLD.destination_directory_id IS NOT NEW.destination_directory_id
  OR OLD.source_grant_id IS NOT NEW.source_grant_id
  OR OLD.destination_grant_id IS NOT NEW.destination_grant_id
  OR OLD.source_grant_revision IS NOT NEW.source_grant_revision
  OR OLD.destination_grant_revision IS NOT NEW.destination_grant_revision
  OR OLD.source_recursive_scope IS NOT NEW.source_recursive_scope
  OR OLD.destination_recursive_scope IS NOT NEW.destination_recursive_scope
  OR OLD.skill_revision IS NOT NEW.skill_revision
BEGIN
    SELECT RAISE(ABORT, 'plan_authorization_snapshot_immutable');
END;

CREATE TRIGGER invalidate_plans_after_grant_change
AFTER UPDATE OF profile_id, skill_id, permission_id, directory_id, recursive_scope,
                enabled, revision, revoked_at_utc ON organize_grants
WHEN OLD.profile_id IS NOT NEW.profile_id
  OR OLD.skill_id IS NOT NEW.skill_id
  OR OLD.permission_id IS NOT NEW.permission_id
  OR OLD.directory_id IS NOT NEW.directory_id
  OR OLD.recursive_scope IS NOT NEW.recursive_scope
  OR OLD.enabled IS NOT NEW.enabled
  OR OLD.revision IS NOT NEW.revision
  OR OLD.revoked_at_utc IS NOT NEW.revoked_at_utc
BEGIN
    UPDATE organize_plans
       SET state = CASE WHEN state = 'running' THEN 'cancel_requested' ELSE 'invalidated' END,
           invalidation_reason_code = 'grant_changed',
           cancel_requested_at_utc = CASE
               WHEN state = 'running' THEN strftime('%Y-%m-%dT%H:%M:%fZ','now')
               ELSE cancel_requested_at_utc END
     WHERE (source_grant_id = NEW.grant_id OR destination_grant_id = NEW.grant_id)
       AND state IN ('planned','reviewed','ready','running');
    -- The service transaction reads affected plans and appends one audit row per state change.
    -- If audit persistence fails, that grant mutation transaction must roll back.
END;

CREATE TRIGGER invalidate_plans_after_skill_change
AFTER UPDATE OF enabled, revision ON organize_skill_state
WHEN OLD.enabled IS NOT NEW.enabled OR OLD.revision IS NOT NEW.revision
BEGIN
    UPDATE organize_plans
       SET state = CASE WHEN state = 'running' THEN 'cancel_requested' ELSE 'invalidated' END,
           invalidation_reason_code = 'skill_changed',
           cancel_requested_at_utc = CASE
               WHEN state = 'running' THEN strftime('%Y-%m-%dT%H:%M:%fZ','now')
               ELSE cancel_requested_at_utc END
     WHERE state IN ('planned','reviewed','ready','running');
    -- The service transaction appends the corresponding audit rows and signals active workers.
END;
"""


    _SCHEMA_V1 = _SCHEMA_SQL
    _SCHEMA_SQL = (_SCHEMA_V1
        .replace("'partial','failed','cancelled','invalidated','unknown','needs_manual'",
                 "'partial','failed','cancelled','invalidated','unknown','needs_manual','archived_unresolved'")
        .replace("schema_version INTEGER NOT NULL CHECK (schema_version = 1)",
                 "schema_version INTEGER NOT NULL CHECK (schema_version IN (1,2))")) + """
CREATE TABLE organize_recovery_grants (
    grant_id TEXT PRIMARY KEY, profile_id TEXT NOT NULL, plan_id TEXT NOT NULL REFERENCES organize_plans(plan_id),
    permission_id TEXT NOT NULL CHECK(permission_id='filesystem.organize_recovery_inspect'),
    revision INTEGER NOT NULL CHECK(revision=1), source_directory_id TEXT NOT NULL,
    destination_directory_id TEXT NOT NULL, source_volume TEXT NOT NULL, source_file_id TEXT NOT NULL,
    destination_volume TEXT NOT NULL, destination_file_id TEXT NOT NULL,
    issued_at REAL NOT NULL, expires_at REAL NOT NULL CHECK(expires_at>issued_at AND expires_at<=issued_at+120),
    process_instance TEXT NOT NULL
);
CREATE TABLE organize_recovery_revocations (
    grant_id TEXT PRIMARY KEY REFERENCES organize_recovery_grants(grant_id), revoked_at REAL NOT NULL
);
CREATE TABLE organize_recovery_uses (
    grant_id TEXT PRIMARY KEY REFERENCES organize_recovery_grants(grant_id), used_at REAL NOT NULL
);
CREATE TABLE organize_execution_owners (
    plan_id TEXT PRIMARY KEY REFERENCES organize_plans(plan_id), process_instance TEXT NOT NULL,
    process_id INTEGER NOT NULL CHECK(process_id>0)
);
CREATE TRIGGER immutable_recovery_grants BEFORE UPDATE ON organize_recovery_grants
BEGIN SELECT RAISE(ABORT,'immutable_recovery_grant'); END;
CREATE TRIGGER no_delete_recovery_grants BEFORE DELETE ON organize_recovery_grants
BEGIN SELECT RAISE(ABORT,'immutable_recovery_grant'); END;
CREATE TRIGGER no_delete_recovery_revocations BEFORE DELETE ON organize_recovery_revocations
BEGIN SELECT RAISE(ABORT,'immutable_recovery_revocation'); END;
CREATE TRIGGER no_update_recovery_revocations BEFORE UPDATE ON organize_recovery_revocations
BEGIN SELECT RAISE(ABORT,'immutable_recovery_revocation'); END;
"""

    def _upgrade_v1(self, connection: sqlite3.Connection) -> None:
        reference = sqlite3.connect(":memory:")
        try:
            for statement in self._iter_sql(self._SCHEMA_V1):
                reference.execute(statement)
            if self._schema_signature(reference) != self._schema_signature(connection):
                raise FileOrganizationStoreError("legacy schema differs from approved v1")
        finally:
            reference.close()
        connection.execute("PRAGMA foreign_keys=OFF")
        connection.execute("PRAGMA legacy_alter_table=ON")
        try:
            connection.execute("BEGIN IMMEDIATE")
            triggers = connection.execute("SELECT name FROM sqlite_master WHERE type='trigger'").fetchall()
            for row in triggers:
                name = str(row[0])
                if not re.fullmatch(r"[a-z_]+", name):
                    raise FileOrganizationStoreError("unexpected trigger name")
                connection.execute("DROP TRIGGER " + name)
            statements = list(self._iter_sql(self._SCHEMA_SQL))
            plan_sql = next(x for x in statements if x.startswith("CREATE TABLE organize_plans ("))
            connection.execute(plan_sql.replace("CREATE TABLE organize_plans (", "CREATE TABLE organize_plans_v2 (", 1))
            connection.execute("INSERT INTO organize_plans_v2 SELECT * FROM organize_plans")
            connection.execute("DROP TABLE organize_plans")
            connection.execute("ALTER TABLE organize_plans_v2 RENAME TO organize_plans")
            for statement in statements:
                if "CREATE TRIGGER " in statement or statement.startswith("CREATE TABLE organize_recovery_") or statement.startswith("CREATE TABLE organize_execution_owners"):
                    connection.execute(statement)
            connection.execute("UPDATE organize_meta SET value='2' WHERE key='schema_version'")
            if connection.execute("PRAGMA foreign_key_check").fetchone() is not None:
                raise FileOrganizationStoreError("migration foreign key check failed")
            connection.execute("COMMIT")
        except BaseException:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            raise
        finally:
            connection.execute("PRAGMA legacy_alter_table=OFF")
            connection.execute("PRAGMA foreign_keys=ON")

    def __init__(self, database_path: str | Path, profile_id: str) -> None:
        if not profile_id or not profile_id.strip():
            raise ValueError("profile_id is required")
        self.path = Path(database_path)
        if not self.path.is_absolute() or self.path.name != self.DATABASE_NAME:
            raise ValueError("sidecar path must be an absolute file_organize_v1.sqlite3 path")
        if not self.path.parent.is_dir():
            raise FileOrganizationStoreError("profile directory must already exist")
        self._check_path(self.path)
        self._new_sidecar = not self.path.exists()
        if self._new_sidecar:
            try:
                # Exclusive creation prevents following an existing link at
                # the leaf. If the process stops now, the next run sees an
                # incomplete sidecar and fails closed rather than rebuilding.
                with self.path.open("xb"):
                    pass
            except FileExistsError as exc:
                raise FileOrganizationStoreError("sidecar appeared during initialization") from exc
        self.profile_id = profile_id
        self._lock = threading.RLock()
        self._active_connections = 0
        self._checkpointing = False
        self._closed = False
        self._fault: str | None = None
        self.initialize()

    @staticmethod
    def _check_path(path: Path) -> None:
        # Do not resolve/follow the sidecar before the V2 handle layer has
        # verified the profile path. Reject obvious link/reparse objects.
        try:
            info = path.lstat()
        except FileNotFoundError:
            return
        attrs = getattr(info, "st_file_attributes", 0)
        if path.is_symlink() or attrs & 0x400:  # FILE_ATTRIBUTE_REPARSE_POINT
            raise FileOrganizationStoreError("sidecar reparse point is not supported")

    def _connect_raw(self) -> sqlite3.Connection:
        self._check_path(self.path)
        connection = sqlite3.connect(str(self.path), timeout=5.0, isolation_level=None)
        connection.row_factory = sqlite3.Row
        try:
            if self._new_sidecar:
                mode = str(connection.execute("PRAGMA journal_mode=WAL").fetchone()[0]).casefold()
            else:
                mode = str(connection.execute("PRAGMA journal_mode").fetchone()[0]).casefold()
            if mode != "wal":
                raise FileOrganizationStoreError("SQLite WAL mode was not established")
            connection.execute("PRAGMA synchronous=FULL")
            connection.execute("PRAGMA foreign_keys=ON")
            connection.execute("PRAGMA busy_timeout=5000")
            if int(connection.execute("PRAGMA synchronous").fetchone()[0]) != 2:
                raise FileOrganizationStoreError("SQLite synchronous=FULL was not established")
            if int(connection.execute("PRAGMA foreign_keys").fetchone()[0]) != 1:
                raise FileOrganizationStoreError("SQLite foreign_keys was not established")
            if int(connection.execute("PRAGMA busy_timeout").fetchone()[0]) != 5000:
                raise FileOrganizationStoreError("SQLite busy_timeout was not established")
            return connection
        except Exception:
            connection.close()
            raise

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            if self._closed or self._fault or self._checkpointing:
                raise FileOrganizationStoreError(self._fault or "sidecar is closed or checkpointing")
            self._active_connections += 1
        connection: sqlite3.Connection | None = None
        try:
            connection = self._connect_raw()
            yield connection
        finally:
            close_error: Exception | None = None
            if connection is not None:
                try:
                    connection.close()
                except Exception as exc:  # sqlite close result is part of the safety contract
                    close_error = exc
            with self._lock:
                self._active_connections -= 1
                if close_error is not None:
                    self._fault = f"connection close outcome unknown: {type(close_error).__name__}"
            if close_error is not None:
                raise StoreOutcomeUnknown(self._fault or "connection close outcome unknown") from close_error

    @staticmethod
    def _iter_sql(script: str) -> Iterator[str]:
        pending = ""
        for line in script.splitlines():
            pending += line + "\n"
            if sqlite3.complete_statement(pending):
                statement = pending.strip()
                pending = ""
                if statement:
                    yield statement
        if pending.strip():
            raise FileOrganizationStoreError("incomplete V2.1 schema statement")

    @classmethod
    def _schema_signature(cls, connection: sqlite3.Connection) -> tuple[tuple[str, str, str, str], ...]:
        rows = connection.execute(
            "SELECT type,name,tbl_name,sql FROM sqlite_master "
            "WHERE name NOT LIKE 'sqlite_%' ORDER BY type,name"
        ).fetchall()
        return tuple((str(row[0]), str(row[1]), str(row[2]),
                      re.sub(r"\s+", " ", str(row[3] or "")).replace('"organize_plans"', "organize_plans").strip()) for row in rows)

    @classmethod
    def _expected_schema_signature(cls) -> tuple[tuple[str, str, str, str], ...]:
        reference = sqlite3.connect(":memory:")
        try:
            for statement in cls._iter_sql(cls._SCHEMA_SQL):
                reference.execute(statement)
            return cls._schema_signature(reference)
        finally:
            reference.close()

    @classmethod
    def _validate_schema(cls, connection: sqlite3.Connection) -> None:
        if cls._schema_signature(connection) != cls._expected_schema_signature():
            raise FileOrganizationStoreError("sidecar schema objects differ from the approved V2.1 schema")
        integrity = connection.execute("PRAGMA integrity_check").fetchall()
        if len(integrity) != 1 or str(integrity[0][0]).casefold() != "ok":
            raise FileOrganizationStoreError("sidecar integrity check failed")
        foreign_keys = connection.execute("PRAGMA foreign_key_check").fetchone()
        if foreign_keys is not None:
            raise FileOrganizationStoreError("sidecar contains a foreign-key violation")

    def initialize(self) -> None:
        with self._connection() as connection:
            existing = connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            ).fetchall()
            if not existing:
                if not self._new_sidecar:
                    raise FileOrganizationStoreError("existing sidecar has no schema; fail-closed")
                connection.execute("BEGIN IMMEDIATE")
                try:
                    for statement in self._iter_sql(self._SCHEMA_SQL):
                        connection.execute(statement)
                    connection.execute(
                        "INSERT INTO organize_meta(key,value) VALUES ('schema_version','2'),('profile_id',?)",
                        (self.profile_id,),
                    )
                    connection.execute(
                        "INSERT INTO organize_skill_state(skill_id,enabled,revision,updated_at_utc) "
                        "VALUES ('file.organize',0,1,strftime('%Y-%m-%dT%H:%M:%fZ','now'))"
                    )
                    connection.execute("COMMIT")
                    self._new_sidecar = False
                except Exception:
                    try:
                        connection.execute("ROLLBACK")
                    except Exception as rollback_error:
                        self._fault = "schema transaction rollback outcome unknown"
                        raise StoreOutcomeUnknown(self._fault) from rollback_error
                    raise
            else:
                names = {str(row[0]) for row in existing}
                required = {"organize_meta", "organize_skill_state", "organize_directories",
                            "organize_grants", "organize_plans", "organize_plan_items", "organize_audit"}
                if not required.issubset(names):
                    raise FileOrganizationStoreError("partial or unknown sidecar schema; fail-closed")
                meta = {str(row[0]): str(row[1]) for row in connection.execute(
                    "SELECT key,value FROM organize_meta").fetchall()}
                if meta.get("profile_id") != self.profile_id or set(meta) != {"schema_version", "profile_id"}:
                    raise FileOrganizationStoreError("sidecar identity mismatch")
                if meta.get("schema_version") == "1":
                    self._upgrade_v1(connection)
                    meta["schema_version"] = "2"
                if meta.get("schema_version") != str(self.SCHEMA_VERSION):
                    raise FileOrganizationStoreError("unsupported sidecar schema version")
                if meta.get("profile_id") != self.profile_id:
                    raise FileOrganizationStoreError("sidecar profile identity mismatch")
                if set(meta) != {"schema_version", "profile_id"}:
                    raise FileOrganizationStoreError("sidecar metadata is outside the approved schema contract")
            self._validate_schema(connection)

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        with self._connection() as connection:
            try:
                connection.execute("BEGIN IMMEDIATE")
            except Exception as exc:
                raise FileOrganizationStoreError("could not begin sidecar transaction") from exc
            try:
                yield connection
            except Exception:
                try:
                    connection.execute("ROLLBACK")
                except Exception as rollback_error:
                    self._fault = "transaction rollback outcome unknown"
                    raise StoreOutcomeUnknown(self._fault) from rollback_error
                raise
            try:
                connection.execute("COMMIT")
            except Exception as commit_error:
                # A failed COMMIT may have reached durable storage. Do not
                # retry, roll back, or report a known failure.
                self._fault = "transaction commit outcome unknown"
                raise StoreOutcomeUnknown(self._fault) from commit_error

    def query(self, sql: str, parameters: tuple[object, ...] = ()) -> list[sqlite3.Row]:
        with self._connection() as connection:
            return list(connection.execute(sql, parameters).fetchall())

    def checkpoint_and_close(self) -> None:
        with self._lock:
            if self._closed:
                return
            if self._fault:
                raise StoreOutcomeUnknown(self._fault)
            if self._active_connections:
                raise FileOrganizationStoreError("sidecar has active readers or writers")
            self._checkpointing = True
        connection: sqlite3.Connection | None = None
        try:
            connection = self._connect_raw()
            row = connection.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
            if row is None or len(row) < 3:
                raise StoreOutcomeUnknown("WAL checkpoint returned no verifiable status")
            busy, log_frames, checkpointed_frames = map(int, row[:3])
            if (busy != 0 or log_frames < 0 or checkpointed_frames < 0
                    or checkpointed_frames < log_frames):
                raise StoreOutcomeUnknown("WAL checkpoint was busy or incomplete")
            integrity_rows = connection.execute("PRAGMA integrity_check").fetchall()
            if len(integrity_rows) != 1 or str(integrity_rows[0][0]).casefold() != "ok":
                raise StoreOutcomeUnknown("sidecar integrity check failed")
        except Exception as exc:
            with self._lock:
                self._fault = f"checkpoint/close outcome unknown: {type(exc).__name__}"
            raise StoreOutcomeUnknown(self._fault) from exc
        finally:
            if connection is not None:
                try:
                    connection.close()
                except Exception as exc:
                    with self._lock:
                        self._fault = f"connection close outcome unknown: {type(exc).__name__}"
                    raise StoreOutcomeUnknown(self._fault) from exc
            with self._lock:
                self._checkpointing = False
        with self._lock:
            self._closed = True

    @property
    def faulted(self) -> bool:
        with self._lock:
            return self._fault is not None
