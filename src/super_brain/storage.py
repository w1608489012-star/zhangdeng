"""Versioned local SQLite storage for samples, device memory, and health records."""

from __future__ import annotations

import json
import os
import sqlite3
import threading
import uuid
import weakref
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Iterator, Mapping, Protocol

from .authorization_lock import FileAuthorizationMutex
from .models import AnomalyEvent, Sample

SCHEMA_VERSION = 12
QUICK_COMMAND_TARGET_LIMIT = 512
P0_QUEUE_RESERVE = 4
MAX_SCENARIO_CARDS = 12
MAX_SCENARIO_ITEMS = 8
PROVENANCE = {"automatic", "manual", "inferred"}
CASE_STATUSES = {"open", "monitoring", "resolved"}
NOTE_KINDS = {"observation", "action", "result", "question"}


def _is_sqlite_busy(error: sqlite3.Error) -> bool:
    code = getattr(error, "sqlite_errorcode", None)
    if type(code) is int and (code & 0xFF) in {sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED}:
        return True
    message = str(error).casefold()
    return "locked" in message or "busy" in message


TASK_STATUSES = {
    "pending", "awaiting_authorization", "running", "completed", "failed", "cancelled", "deferred"
}
TASK_TRANSITIONS = {
    "pending": {"awaiting_authorization", "running", "failed", "cancelled", "deferred"},
    "awaiting_authorization": {"pending", "failed", "cancelled", "deferred"},
    "running": {"completed", "failed", "cancelled"},
    "deferred": {"pending", "failed", "cancelled"},
    "completed": set(),
    "failed": set(),
    "cancelled": set(),
}


def _sql_limit(limit: int | None) -> tuple[str, tuple[int, ...]]:
    if limit is None:
        return "", ()
    value = int(limit)
    if value < 0:
        raise ValueError("查询上限不能为负数")
    return " LIMIT ?", (value,)


def _quick_command_limit(limit: int) -> int:
    value = int(limit)
    if value < 0:
        raise ValueError("查询上限不能为负数")
    return min(value, QUICK_COMMAND_TARGET_LIMIT)


@contextmanager
def _immediate_transaction(connection: sqlite3.Connection) -> Iterator[None]:
    """Serialize bounded card mutations and their audit rows across services."""
    connection.execute("BEGIN IMMEDIATE")
    try:
        yield
    except BaseException:
        connection.rollback()
        raise
    else:
        connection.commit()


class InstanceLockState(Protocol):
    @property
    def acquired(self) -> bool: ...


class _ScenarioTargetChangeHub:
    """Process-local invalidation bus shared by stores for the same database."""

    def __init__(self) -> None:
        self.revision = 0
        self.lock = threading.Lock()
        self.listener_id = 0
        self.listeners: dict[int, Callable[[], None]] = {}

    def subscribe(self, callback: Callable[[], None]) -> Callable[[], None]:
        if not callable(callback):
            raise TypeError("目标状态变更观察者必须可调用")
        with self.lock:
            self.listener_id += 1
            listener_id = self.listener_id
            self.listeners[listener_id] = callback

        removed = False
        remove_lock = threading.Lock()

        def unsubscribe() -> None:
            nonlocal removed
            with remove_lock:
                if removed:
                    return
                removed = True
            with self.lock:
                self.listeners.pop(listener_id, None)

        return unsubscribe

    def notify(self) -> None:
        with self.lock:
            self.revision += 1
            listeners = tuple(self.listeners.values())
        for callback in listeners:
            try:
                callback()
            except Exception:
                # The database mutation is already committed. Observer failure
                # must not make the successful operation appear to have failed.
                continue


_SCENARIO_TARGET_HUBS_LOCK = threading.Lock()
_SCENARIO_TARGET_HUBS: weakref.WeakValueDictionary[str, _ScenarioTargetChangeHub] = (
    weakref.WeakValueDictionary()
)


def _scenario_target_hub(database_path: Path) -> _ScenarioTargetChangeHub:
    key = os.path.normcase(str(database_path.resolve()))
    with _SCENARIO_TARGET_HUBS_LOCK:
        hub = _SCENARIO_TARGET_HUBS.get(key)
        if hub is None:
            hub = _ScenarioTargetChangeHub()
            _SCENARIO_TARGET_HUBS[key] = hub
        return hub


class LocalStore:
    """SQLite repository. Migrations are transactional and never drop old data."""

    def __init__(self, database_path: Path) -> None:
        self.database_path = Path(database_path)
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self.file_authorization_lock = FileAuthorizationMutex(self.database_path)
        self.connection = sqlite3.connect(self.database_path)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA foreign_keys = ON")
        self.connection.execute("PRAGMA busy_timeout = 3000")
        self._scenario_target_changes = _scenario_target_hub(self.database_path)
        try:
            self._migrate()
        except BaseException:
            self.connection.close()
            raise

    @property
    def schema_version(self) -> int:
        return int(self.connection.execute("PRAGMA user_version").fetchone()[0])

    @property
    def scenario_target_revision(self) -> int:
        """Process-local generation for in-app target / authorization changes."""
        with self._scenario_target_changes.lock:
            return self._scenario_target_changes.revision

    def subscribe_scenario_target_changes(
        self, callback: Callable[[], None],
    ) -> Callable[[], None]:
        """Register a lightweight observer and return an idempotent remover."""
        return self._scenario_target_changes.subscribe(callback)

    def notify_scenario_target_state_changed(self) -> None:
        """Advance in-memory validity and notify observers after a committed write."""
        self._scenario_target_changes.notify()

    def _migrate(self) -> None:
        version = self.schema_version
        if version > SCHEMA_VERSION:
            raise RuntimeError(
                f"数据库 schema 版本 {version} 高于本程序支持的版本 {SCHEMA_VERSION}；未修改数据库"
            )
        self.connection.execute("BEGIN IMMEDIATE")
        try:
            if version == 0:
                self._create_v1_schema()
            if version < 2:
                self._create_v2_schema()
                self._backfill_v1_events()
            if version < 3:
                self._create_v3_schema()
            if version < 4:
                self._create_v4_schema()
            if version < 5:
                self._create_v5_schema()
            if version < 6:
                self._create_v6_schema()
            if version < 7:
                self._create_v7_schema()
            if version < 8:
                self._create_v8_schema()
            if version < 9:
                self._create_v9_schema()
            if version < 10:
                self._create_v10_schema()
            if version < 11:
                self._create_v11_schema()
            if version < 12:
                self._create_v12_schema()
            # Queue admission behavior is an invariant of schema v9. Reinstall
            # these small triggers on open so existing v9 databases receive
            # the bounded P0 reserve without a schema-version bump.
            self._ensure_v9_queue_capacity_triggers()
            self.connection.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
            self.connection.commit()
        except BaseException:
            self.connection.rollback()
            raise

    @contextmanager
    def _file_authorization_mutation(self) -> Iterator[None]:
        """Bound permission-change waits before they reach GUI callbacks.

        The process/file mutex wait is capped at 500 ms. SQLite's ordinary
        connection timeout is temporarily reduced to 250 ms while committing
        a permission mutation, then restored for other store operations.
        """
        with self.file_authorization_lock.acquire(timeout_seconds=0.5):
            previous_busy_timeout = int(
                self.connection.execute("PRAGMA busy_timeout").fetchone()[0]
            )
            self.connection.execute("PRAGMA busy_timeout = 250")
            try:
                try:
                    with self.connection:
                        yield
                except sqlite3.OperationalError as exc:
                    message = str(exc).casefold()
                    if "locked" in message or "busy" in message:
                        raise TimeoutError(
                            "本次授权变更未提交：本地数据库正忙，请稍后重试。"
                        ) from exc
                    raise
            finally:
                self.connection.execute(f"PRAGMA busy_timeout = {previous_busy_timeout}")

    @contextmanager
    def _scenario_advice_connection(self, *, read_only: bool = False) -> Iterator[sqlite3.Connection]:
        """Use a short-lived per-caller connection for event/GUI thread safety."""
        if read_only:
            uri = self.database_path.resolve().as_uri() + "?mode=ro"
            connection = sqlite3.connect(uri, uri=True, timeout=0.3)
            connection.execute("PRAGMA query_only = ON")
        else:
            connection = sqlite3.connect(self.database_path, timeout=0.5)
            connection.execute("PRAGMA foreign_keys = ON")
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout = 300")
        try:
            yield connection
        finally:
            connection.close()

    def _create_v1_schema(self) -> None:
        statements = (
            """CREATE TABLE IF NOT EXISTS samples (
                id INTEGER PRIMARY KEY,
                collected_at_utc TEXT NOT NULL,
                cpu_name TEXT,
                cpu_percent REAL,
                cpu_frequency_ghz REAL,
                memory_total_bytes INTEGER,
                memory_percent REAL,
                power_state TEXT NOT NULL CHECK (power_state IN ('plugged_in', 'unplugged', 'unknown')),
                unavailable_reasons_json TEXT NOT NULL
            )""",
            "CREATE INDEX IF NOT EXISTS idx_samples_time ON samples(collected_at_utc DESC)",
            """CREATE TABLE IF NOT EXISTS anomaly_events (
                id INTEGER PRIMARY KEY,
                rule_name TEXT NOT NULL,
                started_at_utc TEXT NOT NULL,
                detected_at_utc TEXT NOT NULL,
                ended_at_utc TEXT,
                status TEXT NOT NULL CHECK (status IN ('active', 'ended', 'interrupted')),
                start_evidence_json TEXT NOT NULL,
                end_evidence_json TEXT
            )""",
            "CREATE INDEX IF NOT EXISTS idx_anomaly_events_time ON anomaly_events(started_at_utc DESC)",
        )
        for statement in statements:
            self.connection.execute(statement)

    def _create_v2_schema(self) -> None:
        statements = (
            """CREATE TABLE IF NOT EXISTS device_facts (
                id INTEGER PRIMARY KEY,
                fact_key TEXT NOT NULL,
                fact_value TEXT NOT NULL,
                provenance TEXT NOT NULL CHECK (provenance IN ('automatic', 'manual', 'inferred')),
                recorded_at_utc TEXT NOT NULL,
                evidence_source TEXT NOT NULL,
                confidence REAL CHECK (confidence IS NULL OR (confidence >= 0 AND confidence <= 1)),
                notes TEXT NOT NULL DEFAULT ''
            )""",
            "CREATE INDEX IF NOT EXISTS idx_device_facts_key_time ON device_facts(fact_key, recorded_at_utc DESC)",
            """CREATE TABLE IF NOT EXISTS diagnostic_records (
                id INTEGER PRIMARY KEY,
                provider TEXT NOT NULL,
                result TEXT NOT NULL,
                occurred_at_utc TEXT NOT NULL,
                provenance TEXT NOT NULL CHECK (provenance IN ('automatic', 'manual', 'inferred')),
                evidence_source TEXT NOT NULL,
                confidence REAL CHECK (confidence IS NULL OR (confidence >= 0 AND confidence <= 1)),
                notes TEXT NOT NULL DEFAULT '',
                health_case_id INTEGER REFERENCES health_cases(id) ON DELETE RESTRICT
            )""",
            "CREATE INDEX IF NOT EXISTS idx_diagnostic_records_time ON diagnostic_records(occurred_at_utc DESC)",
            """CREATE TABLE IF NOT EXISTS health_cases (
                id INTEGER PRIMARY KEY,
                category TEXT NOT NULL,
                title TEXT NOT NULL,
                status TEXT NOT NULL CHECK (status IN ('open', 'monitoring', 'resolved')),
                provenance TEXT NOT NULL CHECK (provenance IN ('automatic', 'manual', 'inferred')),
                evidence_source TEXT NOT NULL,
                confidence REAL CHECK (confidence IS NULL OR (confidence >= 0 AND confidence <= 1)),
                details TEXT NOT NULL DEFAULT '',
                created_at_utc TEXT NOT NULL,
                updated_at_utc TEXT NOT NULL,
                resolved_at_utc TEXT
            )""",
            "CREATE INDEX IF NOT EXISTS idx_health_cases_category_status ON health_cases(category, status, updated_at_utc DESC)",
            """CREATE TABLE IF NOT EXISTS health_case_occurrences (
                id INTEGER PRIMARY KEY,
                health_case_id INTEGER NOT NULL REFERENCES health_cases(id) ON DELETE RESTRICT,
                anomaly_event_id INTEGER UNIQUE REFERENCES anomaly_events(id) ON DELETE RESTRICT,
                occurred_at_utc TEXT NOT NULL,
                provenance TEXT NOT NULL CHECK (provenance IN ('automatic', 'manual', 'inferred')),
                evidence_source TEXT NOT NULL,
                evidence_json TEXT NOT NULL DEFAULT '{}'
            )""",
            "CREATE INDEX IF NOT EXISTS idx_health_occurrences_case_time ON health_case_occurrences(health_case_id, occurred_at_utc DESC)",
            """CREATE TABLE IF NOT EXISTS health_notes (
                id INTEGER PRIMARY KEY,
                health_case_id INTEGER NOT NULL REFERENCES health_cases(id) ON DELETE RESTRICT,
                note_kind TEXT NOT NULL CHECK (note_kind IN ('observation', 'action', 'result', 'question')),
                content TEXT NOT NULL,
                provenance TEXT NOT NULL CHECK (provenance IN ('automatic', 'manual', 'inferred')),
                evidence_source TEXT NOT NULL,
                confidence REAL CHECK (confidence IS NULL OR (confidence >= 0 AND confidence <= 1)),
                created_at_utc TEXT NOT NULL,
                resolved_at_utc TEXT
            )""",
            "CREATE INDEX IF NOT EXISTS idx_health_notes_case_time ON health_notes(health_case_id, created_at_utc DESC)",
        )
        for statement in statements:
            self.connection.execute(statement)

    def _create_v3_schema(self) -> None:
        statements = (
            """CREATE TABLE IF NOT EXISTS skills (
                skill_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                version TEXT NOT NULL,
                purpose TEXT NOT NULL,
                permissions_json TEXT NOT NULL,
                requires_network INTEGER NOT NULL CHECK (requires_network IN (0, 1)),
                essential INTEGER NOT NULL CHECK (essential IN (0, 1)),
                high_resource INTEGER NOT NULL CHECK (high_resource IN (0, 1)),
                enabled INTEGER NOT NULL CHECK (enabled IN (0, 1)),
                created_at_utc TEXT NOT NULL,
                updated_at_utc TEXT NOT NULL
            )""",
            """CREATE TABLE IF NOT EXISTS application_targets (
                id INTEGER PRIMARY KEY,
                display_name TEXT NOT NULL,
                executable_path TEXT NOT NULL,
                canonical_path TEXT NOT NULL UNIQUE,
                file_identity_json TEXT NOT NULL,
                enabled INTEGER NOT NULL CHECK (enabled IN (0, 1)),
                created_at_utc TEXT NOT NULL,
                updated_at_utc TEXT NOT NULL
            )""",
            """CREATE TABLE IF NOT EXISTS permission_grants (
                id INTEGER PRIMARY KEY,
                skill_id TEXT NOT NULL REFERENCES skills(skill_id) ON DELETE RESTRICT,
                permission TEXT NOT NULL,
                target_id INTEGER NOT NULL REFERENCES application_targets(id) ON DELETE RESTRICT,
                enabled INTEGER NOT NULL CHECK (enabled IN (0, 1)),
                created_at_utc TEXT NOT NULL,
                updated_at_utc TEXT NOT NULL,
                UNIQUE(skill_id, permission, target_id)
            )""",
            "CREATE INDEX IF NOT EXISTS idx_permission_grants_target ON permission_grants(target_id, enabled)",
            """CREATE TABLE IF NOT EXISTS tasks (
                task_id TEXT PRIMARY KEY,
                skill_id TEXT NOT NULL REFERENCES skills(skill_id) ON DELETE RESTRICT,
                target_id INTEGER REFERENCES application_targets(id) ON DELETE RESTRICT,
                origin TEXT NOT NULL CHECK (origin IN ('user', 'assistant_background')),
                status TEXT NOT NULL CHECK (status IN (
                    'pending', 'awaiting_authorization', 'running', 'completed',
                    'failed', 'cancelled', 'deferred'
                )),
                authorization_decision TEXT NOT NULL,
                target_path TEXT,
                created_at_utc TEXT NOT NULL,
                started_at_utc TEXT,
                ended_at_utc TEXT,
                result_json TEXT,
                failure_reason TEXT
            )""",
            "CREATE INDEX IF NOT EXISTS idx_tasks_time ON tasks(created_at_utc DESC, task_id DESC)",
            "CREATE INDEX IF NOT EXISTS idx_tasks_active_target ON tasks(target_id, status)",
            """CREATE TABLE IF NOT EXISTS task_events (
                id INTEGER PRIMARY KEY,
                task_id TEXT NOT NULL REFERENCES tasks(task_id) ON DELETE RESTRICT,
                previous_status TEXT,
                status TEXT NOT NULL,
                event_name TEXT NOT NULL,
                occurred_at_utc TEXT NOT NULL,
                details_json TEXT NOT NULL DEFAULT '{}'
            )""",
            "CREATE INDEX IF NOT EXISTS idx_task_events_task_time ON task_events(task_id, occurred_at_utc, id)",
            """CREATE TABLE IF NOT EXISTS permission_audit (
                id INTEGER PRIMARY KEY,
                task_id TEXT REFERENCES tasks(task_id) ON DELETE RESTRICT,
                skill_id TEXT NOT NULL,
                permission TEXT NOT NULL,
                target_id INTEGER REFERENCES application_targets(id) ON DELETE RESTRICT,
                action TEXT NOT NULL,
                decision TEXT NOT NULL,
                reason TEXT NOT NULL,
                occurred_at_utc TEXT NOT NULL,
                details_json TEXT NOT NULL DEFAULT '{}'
            )""",
            "CREATE INDEX IF NOT EXISTS idx_permission_audit_time ON permission_audit(occurred_at_utc DESC, id DESC)",
        )
        for statement in statements:
            self.connection.execute(statement)

    def _create_v4_schema(self) -> None:
        """Add a durable one-shot claim for each approved task's launch attempt."""
        columns = {
            str(row["name"])
            for row in self.connection.execute("PRAGMA table_info(tasks)").fetchall()
        }
        if "execution_attempted_at_utc" not in columns:
            self.connection.execute(
                "ALTER TABLE tasks ADD COLUMN execution_attempted_at_utc TEXT"
            )

    def _create_v5_schema(self) -> None:
        """Add explicit directory grants and durable per-item file operation records."""
        statements = (
            """CREATE TABLE IF NOT EXISTS file_directories (
                id INTEGER PRIMARY KEY,
                display_path TEXT NOT NULL,
                canonical_path TEXT NOT NULL UNIQUE,
                directory_identity_json TEXT NOT NULL,
                enabled INTEGER NOT NULL CHECK (enabled IN (0, 1)),
                created_at_utc TEXT NOT NULL,
                updated_at_utc TEXT NOT NULL
            )""",
            """CREATE TABLE IF NOT EXISTS file_directory_grants (
                id INTEGER PRIMARY KEY,
                directory_id INTEGER NOT NULL REFERENCES file_directories(id) ON DELETE RESTRICT,
                skill_id TEXT NOT NULL REFERENCES skills(skill_id) ON DELETE RESTRICT,
                permission TEXT NOT NULL CHECK (permission IN ('filesystem.search', 'filesystem.rename')),
                recursive INTEGER NOT NULL CHECK (recursive IN (0, 1)),
                enabled INTEGER NOT NULL CHECK (enabled IN (0, 1)),
                created_at_utc TEXT NOT NULL,
                updated_at_utc TEXT NOT NULL,
                UNIQUE(directory_id, skill_id, permission)
            )""",
            "CREATE INDEX IF NOT EXISTS idx_file_grants_directory ON file_directory_grants(directory_id, enabled)",
            """CREATE TABLE IF NOT EXISTS file_operation_plans (
                plan_id TEXT PRIMARY KEY,
                task_id TEXT NOT NULL UNIQUE REFERENCES tasks(task_id) ON DELETE RESTRICT,
                directory_id INTEGER NOT NULL REFERENCES file_directories(id) ON DELETE RESTRICT,
                operation TEXT NOT NULL CHECK (operation IN ('rename', 'organize_preview')),
                plan_version INTEGER NOT NULL CHECK (plan_version >= 1),
                state TEXT NOT NULL CHECK (state IN (
                    'awaiting_authorization', 'pending', 'running', 'completed',
                    'partial_failure', 'failed', 'cancelled', 'needs_recovery_review',
                    'needs_manual_intervention'
                )),
                source_task_id TEXT REFERENCES tasks(task_id) ON DELETE RESTRICT,
                created_at_utc TEXT NOT NULL,
                confirmed_at_utc TEXT,
                started_at_utc TEXT,
                ended_at_utc TEXT,
                summary_json TEXT NOT NULL DEFAULT '{}'
            )""",
            "CREATE INDEX IF NOT EXISTS idx_file_plans_directory_time ON file_operation_plans(directory_id, created_at_utc DESC)",
            """CREATE TABLE IF NOT EXISTS file_operation_items (
                task_id TEXT NOT NULL REFERENCES file_operation_plans(task_id) ON DELETE RESTRICT,
                item_index INTEGER NOT NULL CHECK (item_index >= 0),
                source_path TEXT NOT NULL,
                destination_path TEXT NOT NULL,
                source_identity_json TEXT NOT NULL,
                parent_identity_json TEXT NOT NULL,
                preflight_state TEXT NOT NULL CHECK (preflight_state IN ('ready', 'conflict', 'invalid')),
                preflight_details_json TEXT NOT NULL DEFAULT '{}',
                state TEXT NOT NULL CHECK (state IN (
                    'pending', 'running', 'succeeded', 'failed', 'not_attempted',
                    'unknown', 'safe_to_retry', 'needs_manual'
                )),
                result_json TEXT NOT NULL DEFAULT '{}',
                PRIMARY KEY(task_id, item_index)
            )""",
            """CREATE TABLE IF NOT EXISTS file_recovery_records (
                id INTEGER PRIMARY KEY,
                task_id TEXT NOT NULL REFERENCES file_operation_plans(task_id) ON DELETE RESTRICT,
                item_index INTEGER NOT NULL,
                observed_at_utc TEXT NOT NULL,
                recovery_state TEXT NOT NULL CHECK (recovery_state IN ('completed', 'safe_to_retry', 'needs_manual')),
                details_json TEXT NOT NULL DEFAULT '{}',
                FOREIGN KEY(task_id, item_index)
                    REFERENCES file_operation_items(task_id, item_index) ON DELETE RESTRICT
            )""",
            "CREATE INDEX IF NOT EXISTS idx_file_recovery_task_time ON file_recovery_records(task_id, observed_at_utc, id)",
        )
        for statement in statements:
            self.connection.execute(statement)

    def _create_v6_schema(self) -> None:
        """Add workspaces/favorites and explicit directory-open authorization."""
        # v5 constrained permission names. Rebuild this small grant table inside
        # the enclosing migration transaction so all existing rows and IDs stay
        # intact if a later v6 statement fails.
        self.connection.execute("DROP INDEX IF EXISTS idx_file_grants_directory")
        self.connection.execute(
            "ALTER TABLE file_directory_grants RENAME TO file_directory_grants_v5"
        )
        self.connection.execute(
            """CREATE TABLE file_directory_grants (
                id INTEGER PRIMARY KEY,
                directory_id INTEGER NOT NULL REFERENCES file_directories(id) ON DELETE RESTRICT,
                skill_id TEXT NOT NULL REFERENCES skills(skill_id) ON DELETE RESTRICT,
                permission TEXT NOT NULL CHECK (permission IN (
                    'filesystem.search', 'filesystem.rename', 'filesystem.open_directory'
                )),
                recursive INTEGER NOT NULL CHECK (recursive IN (0, 1)),
                enabled INTEGER NOT NULL CHECK (enabled IN (0, 1)),
                created_at_utc TEXT NOT NULL,
                updated_at_utc TEXT NOT NULL,
                UNIQUE(directory_id, skill_id, permission)
            )"""
        )
        self.connection.execute(
            """INSERT INTO file_directory_grants
                   (id, directory_id, skill_id, permission, recursive, enabled,
                    created_at_utc, updated_at_utc)
               SELECT id, directory_id, skill_id, permission, recursive, enabled,
                      created_at_utc, updated_at_utc
                 FROM file_directory_grants_v5"""
        )
        self.connection.execute("DROP TABLE file_directory_grants_v5")
        self.connection.execute(
            "CREATE INDEX idx_file_grants_directory ON file_directory_grants(directory_id, enabled)"
        )
        statements = (
            """CREATE TABLE workspaces (
                workspace_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                enabled INTEGER NOT NULL CHECK (enabled IN (0, 1)),
                version INTEGER NOT NULL CHECK (version >= 1),
                created_at_utc TEXT NOT NULL,
                updated_at_utc TEXT NOT NULL
            )""",
            "CREATE INDEX idx_workspaces_enabled_name ON workspaces(enabled, name COLLATE NOCASE)",
            """CREATE TABLE workspace_items (
                workspace_id TEXT NOT NULL REFERENCES workspaces(workspace_id) ON DELETE CASCADE,
                item_index INTEGER NOT NULL CHECK (item_index >= 0),
                target_type TEXT NOT NULL CHECK (target_type IN ('application', 'directory')),
                target_id INTEGER NOT NULL CHECK (target_id > 0),
                PRIMARY KEY(workspace_id, item_index)
            )""",
            "CREATE INDEX idx_workspace_items_target ON workspace_items(target_type, target_id)",
            """CREATE TABLE favorites (
                favorite_id INTEGER PRIMARY KEY,
                target_type TEXT NOT NULL CHECK (target_type IN ('application', 'directory', 'workspace')),
                target_id TEXT NOT NULL,
                label TEXT NOT NULL,
                enabled INTEGER NOT NULL CHECK (enabled IN (0, 1)),
                sort_order INTEGER NOT NULL DEFAULT 0,
                created_at_utc TEXT NOT NULL,
                updated_at_utc TEXT NOT NULL,
                UNIQUE(target_type, target_id)
            )""",
            "CREATE INDEX idx_favorites_order ON favorites(enabled, sort_order, favorite_id)",
            """CREATE TABLE workspace_runs (
                run_id TEXT PRIMARY KEY,
                task_id TEXT NOT NULL UNIQUE REFERENCES tasks(task_id) ON DELETE RESTRICT,
                workspace_id TEXT NOT NULL,
                workspace_name TEXT NOT NULL,
                workspace_version INTEGER NOT NULL,
                state TEXT NOT NULL CHECK (state IN (
                    'awaiting_authorization', 'pending', 'running', 'completed',
                    'partial_failure', 'failed', 'cancelled'
                )),
                cancellation_requested INTEGER NOT NULL DEFAULT 0 CHECK (cancellation_requested IN (0, 1)),
                created_at_utc TEXT NOT NULL,
                confirmed_at_utc TEXT,
                started_at_utc TEXT,
                ended_at_utc TEXT,
                summary_json TEXT NOT NULL DEFAULT '{}'
            )""",
            "CREATE INDEX idx_workspace_runs_history ON workspace_runs(workspace_id, created_at_utc DESC)",
            """CREATE TABLE workspace_run_items (
                run_id TEXT NOT NULL REFERENCES workspace_runs(run_id) ON DELETE RESTRICT,
                item_index INTEGER NOT NULL CHECK (item_index >= 0),
                target_type TEXT NOT NULL CHECK (target_type IN ('application', 'directory')),
                target_id INTEGER NOT NULL,
                display_name TEXT NOT NULL,
                target_path TEXT NOT NULL,
                state TEXT NOT NULL CHECK (state IN (
                    'ready', 'blocked', 'running', 'completed', 'failed', 'not_attempted',
                    'cancelled', 'unknown'
                )),
                child_task_id TEXT REFERENCES tasks(task_id) ON DELETE RESTRICT,
                request_submitted INTEGER,
                process_confirmed_running INTEGER,
                result_category TEXT,
                result_detail TEXT NOT NULL DEFAULT '',
                PRIMARY KEY(run_id, item_index)
            )""",
            "CREATE INDEX idx_workspace_run_items_task ON workspace_run_items(child_task_id)",
            """CREATE TRIGGER delete_workspace_favorite AFTER DELETE ON workspaces
               BEGIN DELETE FROM favorites WHERE target_type = 'workspace' AND target_id = OLD.workspace_id; END""",
        )
        for statement in statements:
            self.connection.execute(statement)

    def _create_v7_schema(self) -> None:
        """Add durable, versioned local automation rules and run history."""
        statements = (
            """CREATE TABLE automation_settings (
                singleton_id INTEGER PRIMARY KEY CHECK (singleton_id = 1),
                enabled INTEGER NOT NULL CHECK (enabled IN (0, 1)),
                updated_at_utc TEXT NOT NULL
            )""",
            "INSERT INTO automation_settings(singleton_id, enabled, updated_at_utc) "
            "VALUES (1, 1, '1970-01-01T00:00:00+00:00')",
            """CREATE TABLE automation_rules (
                rule_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                definition_json TEXT NOT NULL,
                trigger_type TEXT NOT NULL CHECK (trigger_type IN ('manual', 'schedule', 'device_event')),
                action_type TEXT NOT NULL CHECK (action_type IN (
                    'notification', 'record_event', 'diagnostic_summary', 'workspace_confirmation'
                )),
                concurrency_policy TEXT NOT NULL CHECK (concurrency_policy IN ('skip', 'queue_one')),
                cooldown_seconds INTEGER NOT NULL CHECK (cooldown_seconds BETWEEN 0 AND 86400),
                version INTEGER NOT NULL CHECK (version >= 1),
                enabled INTEGER NOT NULL CHECK (enabled IN (0, 1)),
                authorized_version INTEGER,
                authorization_scope_json TEXT,
                enabled_at_utc TEXT,
                created_at_utc TEXT NOT NULL,
                updated_at_utc TEXT NOT NULL,
                deleted_at_utc TEXT
            )""",
            "CREATE INDEX idx_automation_rules_enabled ON automation_rules(enabled, deleted_at_utc, trigger_type)",
            """CREATE TABLE automation_rule_audit (
                audit_id INTEGER PRIMARY KEY,
                rule_id TEXT NOT NULL,
                rule_version INTEGER NOT NULL,
                event_name TEXT NOT NULL,
                action_type TEXT,
                authorization_scope_json TEXT,
                occurred_at_utc TEXT NOT NULL,
                details_json TEXT NOT NULL DEFAULT '{}'
            )""",
            "CREATE INDEX idx_automation_rule_audit_rule_time "
            "ON automation_rule_audit(rule_id, occurred_at_utc DESC, audit_id DESC)",
            """CREATE TABLE automation_schedule_state (
                rule_id TEXT PRIMARY KEY REFERENCES automation_rules(rule_id) ON DELETE RESTRICT,
                last_occurrence_key TEXT,
                last_due_at_utc TEXT,
                updated_at_utc TEXT NOT NULL
            )""",
            """CREATE TABLE automation_runs (
                run_id TEXT PRIMARY KEY,
                rule_id TEXT NOT NULL,
                rule_name TEXT NOT NULL,
                rule_version INTEGER NOT NULL CHECK (rule_version >= 1),
                trigger_kind TEXT NOT NULL CHECK (trigger_kind IN ('manual', 'schedule', 'device_event')),
                dedupe_key TEXT NOT NULL,
                scheduled_for_utc TEXT,
                triggered_at_utc TEXT NOT NULL,
                action_type TEXT NOT NULL CHECK (action_type IN (
                    'notification', 'record_event', 'diagnostic_summary', 'workspace_confirmation'
                )),
                state TEXT NOT NULL CHECK (state IN (
                    'queued', 'claimed', 'running', 'awaiting_confirmation', 'completed',
                    'failed', 'cancelled', 'skipped', 'missed', 'unknown'
                )),
                trigger_evidence_json TEXT NOT NULL DEFAULT '{}',
                claimed_at_utc TEXT,
                action_started_at_utc TEXT,
                ended_at_utc TEXT,
                result_json TEXT,
                failure_reason TEXT,
                UNIQUE(rule_id, dedupe_key)
            )""",
            "CREATE INDEX idx_automation_runs_rule_time "
            "ON automation_runs(rule_id, triggered_at_utc DESC, run_id DESC)",
            "CREATE INDEX idx_automation_runs_queue "
            "ON automation_runs(state, triggered_at_utc, run_id)",
            """CREATE TABLE automation_run_events (
                event_id INTEGER PRIMARY KEY,
                run_id TEXT NOT NULL REFERENCES automation_runs(run_id) ON DELETE RESTRICT,
                previous_state TEXT,
                state TEXT NOT NULL,
                event_name TEXT NOT NULL,
                occurred_at_utc TEXT NOT NULL,
                details_json TEXT NOT NULL DEFAULT '{}'
            )""",
            "CREATE INDEX idx_automation_run_events_time "
            "ON automation_run_events(run_id, occurred_at_utc, event_id)",
            """CREATE TABLE automation_activities (
                activity_id INTEGER PRIMARY KEY,
                run_id TEXT NOT NULL UNIQUE REFERENCES automation_runs(run_id) ON DELETE RESTRICT,
                activity_type TEXT NOT NULL CHECK (activity_type IN (
                    'notification', 'record_event', 'diagnostic_summary', 'workspace_confirmation'
                )),
                title TEXT NOT NULL,
                content TEXT NOT NULL DEFAULT '',
                payload_json TEXT NOT NULL DEFAULT '{}',
                created_at_utc TEXT NOT NULL,
                acknowledged_at_utc TEXT
            )""",
            "CREATE INDEX idx_automation_activities_time "
            "ON automation_activities(acknowledged_at_utc, created_at_utc DESC, activity_id DESC)",
        )
        for statement in statements:
            self.connection.execute(statement)

    def _create_v8_schema(self) -> None:
        """Add immutable workflow snapshots, checkpoints, and step-level history.

        Existing automation action columns have closed v7 CHECK constraints.
        The additive ``action_type_v8`` columns preserve the old rows and keep
        the original constrained columns intact for old history while allowing
        the new, validated ``start_workflow`` action to be stored explicitly.
        """
        self.connection.execute("ALTER TABLE automation_rules ADD COLUMN action_type_v8 TEXT")
        self.connection.execute(
            "UPDATE automation_rules SET action_type_v8 = action_type WHERE action_type_v8 IS NULL"
        )
        self.connection.execute("ALTER TABLE automation_runs ADD COLUMN action_type_v8 TEXT")
        self.connection.execute(
            "UPDATE automation_runs SET action_type_v8 = action_type WHERE action_type_v8 IS NULL"
        )
        statements = (
            """CREATE TABLE workflows (
                workflow_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                version INTEGER NOT NULL CHECK (version >= 1),
                enabled INTEGER NOT NULL CHECK (enabled IN (0, 1)),
                authorized_version INTEGER,
                created_at_utc TEXT NOT NULL,
                updated_at_utc TEXT NOT NULL,
                deleted_at_utc TEXT
            )""",
            "CREATE INDEX idx_workflows_enabled ON workflows(enabled, deleted_at_utc, name)",
            """CREATE TABLE workflow_config_events (
                event_id INTEGER PRIMARY KEY,
                workflow_id TEXT NOT NULL REFERENCES workflows(workflow_id) ON DELETE RESTRICT,
                workflow_version INTEGER NOT NULL,
                event_name TEXT NOT NULL,
                occurred_at_utc TEXT NOT NULL,
                details_json TEXT NOT NULL DEFAULT '{}'
            )""",
            "CREATE INDEX idx_workflow_config_events_time ON workflow_config_events(workflow_id, occurred_at_utc DESC, event_id DESC)",
            """CREATE TABLE workflow_versions (
                workflow_id TEXT NOT NULL REFERENCES workflows(workflow_id) ON DELETE RESTRICT,
                version INTEGER NOT NULL CHECK (version >= 1),
                definition_json TEXT NOT NULL,
                created_at_utc TEXT NOT NULL,
                PRIMARY KEY(workflow_id, version)
            )""",
            """CREATE TABLE workflow_runs (
                run_id TEXT PRIMARY KEY,
                workflow_id TEXT NOT NULL REFERENCES workflows(workflow_id) ON DELETE RESTRICT,
                workflow_name TEXT NOT NULL,
                workflow_version INTEGER NOT NULL CHECK (workflow_version >= 1),
                definition_json TEXT NOT NULL,
                source_kind TEXT NOT NULL CHECK (source_kind IN ('manual', 'automation')),
                source_id TEXT NOT NULL,
                source_rule_id TEXT,
                source_rule_version INTEGER,
                source_rule_run_id TEXT,
                state TEXT NOT NULL CHECK (state IN (
                    'queued', 'running', 'awaiting_approval', 'completed', 'failed',
                    'cancelled', 'skipped', 'unknown', 'needs_review'
                )),
                owner_worker_id TEXT,
                ownership_generation INTEGER NOT NULL DEFAULT 0 CHECK (ownership_generation >= 0),
                cancel_requested INTEGER NOT NULL DEFAULT 0 CHECK (cancel_requested IN (0, 1)),
                created_at_utc TEXT NOT NULL,
                started_at_utc TEXT,
                ended_at_utc TEXT,
                result_json TEXT,
                failure_reason TEXT,
                UNIQUE(source_kind, source_id)
            )""",
            "CREATE INDEX idx_workflow_runs_queue ON workflow_runs(state, created_at_utc, run_id)",
            "CREATE INDEX idx_workflow_runs_workflow ON workflow_runs(workflow_id, created_at_utc DESC)",
            """CREATE TABLE workflow_run_steps (
                run_id TEXT NOT NULL REFERENCES workflow_runs(run_id) ON DELETE RESTRICT,
                step_id TEXT NOT NULL,
                step_order INTEGER NOT NULL CHECK (step_order BETWEEN 0 AND 7),
                workflow_version INTEGER NOT NULL DEFAULT 1 CHECK (workflow_version >= 1),
                step_type TEXT NOT NULL,
                step_json TEXT NOT NULL,
                state TEXT NOT NULL CHECK (state IN (
                    'pending', 'claimed', 'running', 'awaiting_approval', 'completed',
                    'failed', 'cancelled', 'skipped', 'unknown', 'needs_review'
                )),
                attempt_count INTEGER NOT NULL DEFAULT 0 CHECK (attempt_count >= 0),
                executor_identity TEXT,
                ownership_generation INTEGER NOT NULL DEFAULT 0 CHECK (ownership_generation >= 0),
                started_at_utc TEXT,
                ended_at_utc TEXT,
                result_json TEXT,
                failure_reason TEXT,
                verification_status TEXT NOT NULL DEFAULT 'not_required' CHECK (
                    verification_status IN ('not_required', 'confirmed', 'unknown', 'required')
                ),
                PRIMARY KEY(run_id, step_id),
                UNIQUE(run_id, step_order)
            )""",
            "CREATE INDEX idx_workflow_steps_state ON workflow_run_steps(run_id, state, step_order)",
            """CREATE TABLE workflow_approvals (
                approval_id TEXT PRIMARY KEY,
                run_id TEXT NOT NULL REFERENCES workflow_runs(run_id) ON DELETE RESTRICT,
                step_id TEXT NOT NULL,
                workflow_version INTEGER NOT NULL CHECK (workflow_version >= 1),
                plan_version TEXT NOT NULL,
                target_json TEXT NOT NULL,
                required_permissions_json TEXT NOT NULL,
                status TEXT NOT NULL CHECK (status IN (
                    'pending', 'approved', 'rejected', 'cancelled', 'expired', 'superseded'
                )),
                requested_at_utc TEXT NOT NULL,
                expires_at_utc TEXT NOT NULL,
                decided_at_utc TEXT,
                decided_by TEXT,
                consumed_at_utc TEXT,
                decision_reason TEXT,
                FOREIGN KEY(run_id, step_id) REFERENCES workflow_run_steps(run_id, step_id)
                    ON DELETE RESTRICT
            )""",
            "CREATE INDEX idx_workflow_approvals_pending ON workflow_approvals(status, expires_at_utc)",
            "CREATE INDEX idx_workflow_approvals_run ON workflow_approvals(run_id, step_id, requested_at_utc)",
            """CREATE TABLE workflow_events (
                event_id INTEGER PRIMARY KEY,
                run_id TEXT NOT NULL REFERENCES workflow_runs(run_id) ON DELETE RESTRICT,
                step_id TEXT,
                previous_state TEXT,
                state TEXT NOT NULL,
                event_name TEXT NOT NULL,
                executor_identity TEXT,
                occurred_at_utc TEXT NOT NULL,
                details_json TEXT NOT NULL DEFAULT '{}'
            )""",
            "CREATE INDEX idx_workflow_events_run ON workflow_events(run_id, occurred_at_utc, event_id)",
            """CREATE TABLE workflow_activities (
                activity_id INTEGER PRIMARY KEY,
                run_id TEXT NOT NULL REFERENCES workflow_runs(run_id) ON DELETE RESTRICT,
                step_id TEXT NOT NULL,
                activity_type TEXT NOT NULL CHECK (activity_type IN ('notification', 'record_event', 'summary')),
                title TEXT NOT NULL,
                content TEXT NOT NULL DEFAULT '',
                created_at_utc TEXT NOT NULL,
                acknowledged_at_utc TEXT,
                UNIQUE(run_id, step_id),
                FOREIGN KEY(run_id, step_id) REFERENCES workflow_run_steps(run_id, step_id)
                    ON DELETE RESTRICT
            )""",
            "CREATE INDEX idx_workflow_activities_time ON workflow_activities(acknowledged_at_utc, created_at_utc DESC)",
        )
        for statement in statements:
            self.connection.execute(statement)

    def _create_v9_schema(self) -> None:
        """Add a shared durable queue, scheduling decisions, and alert state."""
        present = {str(row["name"]) for row in self.connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'"
        ).fetchall()}
        coordination_tables = {
            "coordination_settings", "coordination_jobs", "coordination_decisions",
            "coordination_alerts", "coordination_alert_events",
        }
        if coordination_tables & present:
            if not coordination_tables.issubset(present):
                raise RuntimeError("检测到不完整的协调器 schema；为保护历史数据，迁移已停止")
            return
        statements = (
            """CREATE TABLE coordination_settings (
                singleton_id INTEGER PRIMARY KEY CHECK (singleton_id = 1),
                enabled INTEGER NOT NULL CHECK (enabled IN (0, 1)),
                max_active INTEGER NOT NULL CHECK (max_active BETWEEN 1 AND 8),
                max_background INTEGER NOT NULL CHECK (max_background BETWEEN 1 AND 4),
                queue_capacity INTEGER NOT NULL CHECK (queue_capacity BETWEEN 16 AND 4096),
                updated_at_utc TEXT NOT NULL
            )""",
            "INSERT INTO coordination_settings VALUES (1, 1, 4, 1, 512, '1970-01-01T00:00:00+00:00')",
            """CREATE TABLE coordination_jobs (
                queue_id INTEGER PRIMARY KEY,
                queue_order INTEGER NOT NULL UNIQUE,
                source_kind TEXT NOT NULL CHECK (source_kind IN ('task', 'automation', 'workflow', 'maintenance')),
                source_id TEXT NOT NULL,
                job_type TEXT NOT NULL,
                origin TEXT NOT NULL CHECK (origin IN ('user', 'assistant_automation', 'assistant_background')),
                priority INTEGER NOT NULL CHECK (priority BETWEEN 0 AND 2),
                essential INTEGER NOT NULL CHECK (essential IN (0, 1)),
                cpu_load TEXT NOT NULL CHECK (cpu_load IN ('low', 'medium', 'high')),
                memory_load TEXT NOT NULL CHECK (memory_load IN ('low', 'medium', 'high')),
                disk_io_load TEXT NOT NULL CHECK (disk_io_load IN ('low', 'medium', 'high')),
                may_defer INTEGER NOT NULL CHECK (may_defer IN (0, 1)),
                safe_cancel INTEGER NOT NULL CHECK (safe_cancel IN (0, 1)),
                expiry_condition TEXT NOT NULL,
                expires_at_utc TEXT,
                state TEXT NOT NULL CHECK (state IN (
                    'queued', 'claimed', 'running', 'waiting_authorization', 'waiting_approval',
                    'deferred', 'completed', 'failed', 'cancelled', 'skipped', 'missed',
                    'unknown', 'needs_review', 'expired'
                )),
                wait_reason TEXT,
                latest_decision TEXT NOT NULL DEFAULT 'queued',
                owner_id TEXT,
                ownership_generation INTEGER NOT NULL DEFAULT 0 CHECK (ownership_generation >= 0),
                attempt_count INTEGER NOT NULL DEFAULT 0 CHECK (attempt_count >= 0),
                result_json TEXT,
                created_at_utc TEXT NOT NULL,
                enqueued_at_utc TEXT NOT NULL,
                started_at_utc TEXT,
                ended_at_utc TEXT,
                updated_at_utc TEXT NOT NULL,
                UNIQUE(source_kind, source_id)
            )""",
            "CREATE INDEX idx_coordination_jobs_queue ON coordination_jobs(state, priority, queue_order)",
            "CREATE INDEX idx_coordination_jobs_origin_state ON coordination_jobs(origin, state, priority)",
            """CREATE TABLE coordination_decisions (
                decision_id INTEGER PRIMARY KEY,
                queue_id INTEGER NOT NULL REFERENCES coordination_jobs(queue_id) ON DELETE RESTRICT,
                decision TEXT NOT NULL,
                reason_code TEXT NOT NULL,
                occurred_at_utc TEXT NOT NULL,
                details_json TEXT NOT NULL DEFAULT '{}'
            )""",
            "CREATE INDEX idx_coordination_decisions_job ON coordination_decisions(queue_id, decision_id)",
            """CREATE TABLE coordination_alerts (
                alert_id INTEGER PRIMARY KEY,
                dedupe_key TEXT NOT NULL UNIQUE,
                category TEXT NOT NULL,
                title TEXT NOT NULL,
                state TEXT NOT NULL CHECK (state IN ('new', 'ongoing', 'acknowledged', 'silenced', 'resolved', 'unknown')),
                occurrence_count INTEGER NOT NULL DEFAULT 1 CHECK (occurrence_count >= 1),
                first_seen_at_utc TEXT NOT NULL,
                last_seen_at_utc TEXT NOT NULL,
                last_notified_at_utc TEXT,
                acknowledged_at_utc TEXT,
                silence_until_utc TEXT,
                resolved_at_utc TEXT,
                current_evidence_id TEXT,
                evidence_state TEXT NOT NULL CHECK (evidence_state IN ('valid', 'unknown')),
                reason_code TEXT NOT NULL
            )""",
            "CREATE INDEX idx_coordination_alerts_state_time ON coordination_alerts(state, last_seen_at_utc DESC)",
            """CREATE TABLE coordination_alert_events (
                event_id INTEGER PRIMARY KEY,
                alert_id INTEGER NOT NULL REFERENCES coordination_alerts(alert_id) ON DELETE RESTRICT,
                event_type TEXT NOT NULL CHECK (event_type IN (
                    'created', 'deduplicated', 'acknowledged', 'silenced', 'unsilenced', 'resolved', 'unknown'
                )),
                occurred_at_utc TEXT NOT NULL,
                reason_code TEXT NOT NULL,
                source_kind TEXT NOT NULL,
                source_id TEXT NOT NULL
            )""",
            "CREATE INDEX idx_coordination_alert_events_time ON coordination_alert_events(alert_id, occurred_at_utc, event_id)",
        )
        for statement in statements:
            self.connection.execute(statement)

        # Backfill in chronological order; old records receive conservative
        # metadata and their existing lifecycle state is preserved.
        legacy: list[tuple[str, str, str, str, str, str | None, int, int]] = []
        for row in self.connection.execute(
            "SELECT t.task_id, t.skill_id, t.origin, t.status, t.created_at_utc, "
            "t.authorization_decision, CASE WHEN t.origin = 'user' THEN 0 ELSE 2 END AS priority, "
            "COALESCE(s.essential, 1) AS essential FROM tasks t LEFT JOIN skills s ON s.skill_id=t.skill_id"
        ).fetchall():
            task_state = str(row["status"])
            if task_state == "pending" and row["origin"] == "user" and row["authorization_decision"] != "approved":
                task_state = "awaiting_authorization"
            legacy.append(("task", str(row["task_id"]), str(row["skill_id"]), str(row["origin"]),
                           task_state, str(row["created_at_utc"]), int(row["priority"]), int(row["essential"])))
        for row in self.connection.execute(
            "SELECT run_id, action_type_v8 AS job_type, state, triggered_at_utc AS created_at_utc FROM automation_runs"
        ).fetchall():
            legacy.append(("automation", str(row["run_id"]), str(row["job_type"] or "automation"),
                           "assistant_automation", str(row["state"]), str(row["created_at_utc"]), 1, 1))
        for row in self.connection.execute(
            "SELECT run_id, source_kind, state, created_at_utc FROM workflow_runs"
        ).fetchall():
            source = str(row["source_kind"])
            legacy.append(("workflow", str(row["run_id"]), "workflow.run",
                           "user" if source == "manual" else "assistant_automation",
                           str(row["state"]), str(row["created_at_utc"]), 0 if source == "manual" else 1, 1))
        legacy.sort(key=lambda item: (item[5] or "", item[0], item[1]))
        for order, (source_kind, source_id, job_type, origin, domain_state, created, priority, necessary) in enumerate(legacy, 1):
            state = _coordination_legacy_state(domain_state, origin, source_kind)
            cpu, memory, io, may_defer, safe_cancel = _coordination_legacy_profile(job_type, origin)
            if necessary or origin != "assistant_background":
                may_defer = 0
            self.connection.execute(
                """INSERT INTO coordination_jobs (
                       queue_order, source_kind, source_id, job_type, origin, priority,
                       essential, cpu_load, memory_load, disk_io_load, may_defer, safe_cancel,
                       expiry_condition, state, wait_reason, latest_decision,
                       created_at_utc, enqueued_at_utc, updated_at_utc
                   ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'source_lifecycle', ?, ?, ?, ?, ?, ?)""",
                (order, source_kind, source_id, job_type, origin, priority, necessary,
                 cpu, memory, io, may_defer, safe_cancel, state,
                 "授权或来源状态待复核" if state == "waiting_authorization" else None,
                 "migrated_conservatively", created, created, created),
            )

        # Triggers keep queue state in the same SQLite transaction as each
        # existing service's lifecycle change. They do not grant permissions.
        for statement in _coordination_sync_triggers():
            self.connection.execute(statement)

    def _create_v10_schema(self) -> None:
        """Extend the existing ordered favorites table to reviewed quick entries."""
        self.connection.execute("DROP TRIGGER IF EXISTS delete_workspace_favorite")
        self.connection.execute("ALTER TABLE favorites RENAME TO favorites_before_v10")
        self.connection.execute(
            """CREATE TABLE favorites (
                favorite_id INTEGER PRIMARY KEY,
                target_type TEXT NOT NULL CHECK (
                    target_type IN ('application', 'directory', 'workspace', 'skill', 'command')
                ),
                target_id TEXT NOT NULL,
                label TEXT NOT NULL,
                enabled INTEGER NOT NULL CHECK (enabled IN (0, 1)),
                sort_order INTEGER NOT NULL DEFAULT 0,
                created_at_utc TEXT NOT NULL,
                updated_at_utc TEXT NOT NULL,
                UNIQUE(target_type, target_id)
            )"""
        )
        self.connection.execute(
            """INSERT INTO favorites
               (favorite_id, target_type, target_id, label, enabled, sort_order,
                created_at_utc, updated_at_utc)
               SELECT favorite_id, target_type, target_id, label, enabled, sort_order,
                      created_at_utc, updated_at_utc
                 FROM favorites_before_v10"""
        )
        self.connection.execute("DROP TABLE favorites_before_v10")
        self.connection.execute(
            "CREATE INDEX idx_favorites_order ON favorites(enabled, sort_order, favorite_id)"
        )
        self.connection.execute(
            """CREATE TRIGGER delete_workspace_favorite AFTER DELETE ON workspaces
               BEGIN DELETE FROM favorites WHERE target_type = 'workspace' AND target_id = OLD.workspace_id; END"""
        )

    def _create_v11_schema(self) -> None:
        """Add bounded local scenario cards without changing existing records."""
        expected_tables = {"scenario_cards", "scenario_card_items", "scenario_card_audit"}
        objects = {
            str(row["name"]): str(row["type"])
            for row in self.connection.execute(
                "SELECT name, type FROM sqlite_master WHERE name IN (?, ?, ?)",
                tuple(sorted(expected_tables)),
            ).fetchall()
        }
        wrong_objects = {name for name, kind in objects.items() if kind != "table"}
        if wrong_objects:
            raise RuntimeError("场景卡 schema 名称已被非数据表对象占用；迁移已停止")
        present_tables = set(objects)
        present_scenario_tables = expected_tables & present_tables
        if present_scenario_tables and present_scenario_tables != expected_tables:
            raise RuntimeError("检测到不完整的场景卡 schema；为保护历史数据，迁移已停止")
        if present_scenario_tables:
            self._validate_existing_v11_schema()
        statements = (
            f"""CREATE TABLE IF NOT EXISTS scenario_cards (
                scenario_id TEXT PRIMARY KEY CHECK (length(scenario_id) = 32),
                name TEXT NOT NULL CHECK (length(name) BETWEEN 1 AND 48),
                description TEXT NOT NULL DEFAULT '' CHECK (length(description) <= 240),
                conditions_json TEXT NOT NULL DEFAULT '{{}}' CHECK (length(conditions_json) <= 512),
                enabled INTEGER NOT NULL DEFAULT 1 CHECK (enabled IN (0, 1)),
                version INTEGER NOT NULL DEFAULT 1 CHECK (version >= 1),
                sort_order INTEGER NOT NULL DEFAULT 0,
                created_at_utc TEXT NOT NULL,
                updated_at_utc TEXT NOT NULL
            )""",
            "CREATE INDEX IF NOT EXISTS idx_scenario_cards_enabled_order ON scenario_cards(enabled, sort_order, scenario_id)",
            f"""CREATE TABLE IF NOT EXISTS scenario_card_items (
                scenario_id TEXT NOT NULL REFERENCES scenario_cards(scenario_id) ON DELETE CASCADE,
                item_order INTEGER NOT NULL CHECK (item_order BETWEEN 0 AND {MAX_SCENARIO_ITEMS - 1}),
                target_type TEXT NOT NULL CHECK (target_type IN ('workspace', 'feature', 'workflow')),
                target_id TEXT NOT NULL CHECK (length(target_id) BETWEEN 1 AND 64),
                PRIMARY KEY(scenario_id, item_order),
                UNIQUE(scenario_id, target_type, target_id)
            )""",
            "CREATE INDEX IF NOT EXISTS idx_scenario_items_target ON scenario_card_items(target_type, target_id)",
            """CREATE TABLE IF NOT EXISTS scenario_card_audit (
                event_id INTEGER PRIMARY KEY,
                scenario_id TEXT NOT NULL,
                action TEXT NOT NULL CHECK (action IN ('created', 'updated', 'enabled', 'disabled', 'deleted')),
                version INTEGER NOT NULL CHECK (version >= 1),
                occurred_at_utc TEXT NOT NULL,
                details_json TEXT NOT NULL DEFAULT '{}'
            )""",
            "CREATE INDEX IF NOT EXISTS idx_scenario_audit_time ON scenario_card_audit(scenario_id, occurred_at_utc DESC, event_id DESC)",
        )
        for statement in statements:
            self.connection.execute(statement)

    def _create_v12_schema(self) -> None:
        """Persist opt-in scenario advice controls and bounded dedup state."""
        # A v11 marker is not sufficient evidence that the user-created tables
        # follow our contract. Revalidate them before ALTERing any historical
        # table so malformed or injected scenario schemas remain untouched.
        self._validate_existing_v11_schema()
        objects = {
            str(row["name"]): str(row["type"])
            for row in self.connection.execute(
                "SELECT name, type FROM sqlite_master WHERE name IN "
                "('scenario_advice_settings','scenario_advice_state')"
            )
        }
        if objects:
            raise RuntimeError("情境建议状态表名称已被占用；迁移已停止")
        card_columns = {
            str(row["name"]) for row in self.connection.execute("PRAGMA table_info(scenario_cards)")
        }
        if "proactive_enabled" in card_columns:
            raise RuntimeError("v11 场景卡已含未登记的主动建议字段；迁移已停止")
        self.connection.execute(
            "ALTER TABLE scenario_cards ADD COLUMN proactive_enabled INTEGER NOT NULL "
            "DEFAULT 0 CHECK (proactive_enabled IN (0, 1))"
        )
        self.connection.execute(
            """CREATE TABLE scenario_advice_settings (
                singleton_id INTEGER PRIMARY KEY CHECK (singleton_id = 1),
                paused INTEGER NOT NULL DEFAULT 0 CHECK (paused IN (0, 1)),
                do_not_disturb INTEGER NOT NULL DEFAULT 0 CHECK (do_not_disturb IN (0, 1)),
                updated_at_utc TEXT NOT NULL
            )"""
        )
        self.connection.execute(
            """INSERT INTO scenario_advice_settings(singleton_id, paused, do_not_disturb, updated_at_utc)
               VALUES (1, 0, 0, ?)""",
            (_iso(datetime.now(timezone.utc)),),
        )
        self.connection.execute(
            """CREATE TABLE scenario_advice_state (
                scenario_id TEXT PRIMARY KEY REFERENCES scenario_cards(scenario_id) ON DELETE CASCADE,
                card_version INTEGER NOT NULL CHECK (card_version >= 1),
                observed_state TEXT NOT NULL CHECK
                    (observed_state IN ('recommended','not_matched','unknown','unavailable','attention','caution','disabled')),
                evidence_signature TEXT CHECK
                    (evidence_signature IS NULL OR (length(evidence_signature) = 64 AND evidence_signature NOT GLOB '*[^0-9a-f]*')),
                presented_signature TEXT CHECK
                    (presented_signature IS NULL OR (length(presented_signature) = 64 AND presented_signature NOT GLOB '*[^0-9a-f]*')),
                ignored_signature TEXT CHECK
                    (ignored_signature IS NULL OR (length(ignored_signature) = 64 AND ignored_signature NOT GLOB '*[^0-9a-f]*')),
                snoozed_signature TEXT CHECK
                    (snoozed_signature IS NULL OR (length(snoozed_signature) = 64 AND snoozed_signature NOT GLOB '*[^0-9a-f]*')),
                snooze_until_utc TEXT,
                updated_at_utc TEXT NOT NULL,
                CHECK ((snoozed_signature IS NULL) = (snooze_until_utc IS NULL))
            )"""
        )
        self.connection.execute(
            "CREATE INDEX idx_scenario_advice_state_updated "
            "ON scenario_advice_state(updated_at_utc, scenario_id)"
        )

    def _validate_existing_v11_schema(self) -> None:
        """Adopt pre-existing v11 tables only after checking their contract.

        PRAGMA table_info exposes primary and not-null metadata but SQLite does
        not expose CHECK expressions.  The bounded savepoint probes below test
        the constraints actually used by the application and roll back every
        inserted row before migration continues.
        """
        expected_columns: dict[str, dict[str, tuple[str, int, int, str | None]]] = {
            "scenario_cards": {
                "scenario_id": ("TEXT", 0, 1, None),
                "name": ("TEXT", 1, 0, None),
                "description": ("TEXT", 1, 0, "''"),
                "conditions_json": ("TEXT", 1, 0, "'{}'"),
                "enabled": ("INTEGER", 1, 0, "1"),
                "version": ("INTEGER", 1, 0, "1"),
                "sort_order": ("INTEGER", 1, 0, "0"),
                "created_at_utc": ("TEXT", 1, 0, None),
                "updated_at_utc": ("TEXT", 1, 0, None),
            },
            "scenario_card_items": {
                "scenario_id": ("TEXT", 1, 1, None),
                "item_order": ("INTEGER", 1, 2, None),
                "target_type": ("TEXT", 1, 0, None),
                "target_id": ("TEXT", 1, 0, None),
            },
            "scenario_card_audit": {
                "event_id": ("INTEGER", 0, 1, None),
                "scenario_id": ("TEXT", 1, 0, None),
                "action": ("TEXT", 1, 0, None),
                "version": ("INTEGER", 1, 0, None),
                "occurred_at_utc": ("TEXT", 1, 0, None),
                "details_json": ("TEXT", 1, 0, "'{}'"),
            },
        }
        primary_keys = {
            "scenario_cards": ("scenario_id",),
            "scenario_card_items": ("scenario_id", "item_order"),
            "scenario_card_audit": ("event_id",),
        }
        required_unique = {
            "scenario_cards": {("scenario_id",)},
            "scenario_card_items": {
                ("scenario_id", "item_order"),
                ("scenario_id", "target_type", "target_id"),
            },
            # INTEGER PRIMARY KEY is the rowid itself and does not appear in
            # PRAGMA index_list, so its uniqueness is verified through pk info.
            "scenario_card_audit": set(),
        }
        for table, expected in expected_columns.items():
            rows = self.connection.execute(f"PRAGMA table_info({table})").fetchall()
            actual = {
                str(row["name"]): (
                    str(row["type"]).upper(), int(row["notnull"]),
                    int(row["pk"]), row["dflt_value"],
                )
                for row in rows
            }
            if actual != expected:
                raise RuntimeError(f"场景卡表 {table} 的列、主键或空值约束不兼容；迁移已停止")

            pk = tuple(
                str(row["name"])
                for row in sorted(rows, key=lambda row: int(row["pk"]))
                if int(row["pk"]) > 0
            )
            if pk != primary_keys[table]:
                raise RuntimeError(f"场景卡表 {table} 的主键不完整；迁移已停止")

            unique_sets: set[tuple[str, ...]] = set()
            for index in self.connection.execute(f"PRAGMA index_list({table})").fetchall():
                if not bool(index["unique"]) or bool(index["partial"]):
                    continue
                columns = tuple(
                    str(column["name"])
                    for column in self.connection.execute(
                        f"PRAGMA index_info({index['name']})"
                    ).fetchall()
                )
                unique_sets.add(columns)
            if unique_sets != required_unique[table]:
                raise RuntimeError(f"场景卡表 {table} 的唯一性约束不完整；迁移已停止")

        expected_indexes = {
            "idx_scenario_cards_enabled_order": ("scenario_cards", ("enabled", "sort_order", "scenario_id")),
            "idx_scenario_items_target": ("scenario_card_items", ("target_type", "target_id")),
            "idx_scenario_audit_time": ("scenario_card_audit", ("scenario_id", "occurred_at_utc", "event_id")),
        }
        for index_name, (table, expected) in expected_indexes.items():
            row = self.connection.execute(
                "SELECT tbl_name FROM sqlite_master WHERE type='index' AND name = ?",
                (index_name,),
            ).fetchone()
            if row is not None:
                escaped_name = index_name.replace('"', '""')
                columns = tuple(
                    str(column["name"])
                    for column in self.connection.execute(
                        f'PRAGMA index_info("{escaped_name}")'
                    ).fetchall()
                )
                if str(row["tbl_name"]) != table or columns != expected:
                    raise RuntimeError(f"场景卡索引 {index_name} 与 v11 结构不兼容；迁移已停止")

        triggers = self.connection.execute(
            "SELECT name FROM sqlite_master WHERE type='trigger' "
            "AND tbl_name IN ('scenario_cards','scenario_card_items','scenario_card_audit')"
        ).fetchall()
        if triggers:
            raise RuntimeError("场景卡表存在未审核触发器；迁移已停止")

        foreign_keys = self.connection.execute(
            "PRAGMA foreign_key_list(scenario_card_items)"
        ).fetchall()
        if len(foreign_keys) != 1 or not any(
            row["table"] == "scenario_cards" and row["from"] == "scenario_id"
            and row["to"] == "scenario_id" and str(row["on_delete"]).upper() == "CASCADE"
            for row in foreign_keys
        ):
            raise RuntimeError("场景入口表外键结构不完整；迁移已停止")
        if self.connection.execute("PRAGMA foreign_key_check(scenario_card_items)").fetchone():
            raise RuntimeError("场景入口表存在无效历史外键；迁移已停止")

        # Existing rows must satisfy the values the v11 tables promise to hold.
        invalid_rows = (
            ("scenario_cards", """SELECT 1 FROM scenario_cards WHERE
                scenario_id IS NULL OR typeof(scenario_id) != 'text' OR length(scenario_id) != 32 OR
                typeof(name) != 'text' OR length(name) NOT BETWEEN 1 AND 48 OR
                typeof(description) != 'text' OR length(description) > 240 OR
                typeof(conditions_json) != 'text' OR length(conditions_json) > 512 OR
                typeof(enabled) != 'integer' OR enabled NOT IN (0,1) OR
                typeof(version) != 'integer' OR version < 1 OR
                typeof(sort_order) != 'integer' LIMIT 1"""),
            ("scenario_card_items", f"""SELECT 1 FROM scenario_card_items WHERE
                typeof(scenario_id) != 'text' OR typeof(item_order) != 'integer' OR
                item_order NOT BETWEEN 0 AND {MAX_SCENARIO_ITEMS - 1} OR
                typeof(target_type) != 'text' OR
                target_type NOT IN ('workspace','feature','workflow') OR
                typeof(target_id) != 'text' OR length(target_id) NOT BETWEEN 1 AND 64 LIMIT 1"""),
            ("scenario_card_audit", """SELECT 1 FROM scenario_card_audit WHERE
                typeof(action) != 'text' OR
                action NOT IN ('created','updated','enabled','disabled','deleted') OR
                typeof(version) != 'integer' OR version < 1 LIMIT 1"""),
        )
        for table, query in invalid_rows:
            if self.connection.execute(query).fetchone():
                raise RuntimeError(f"场景卡表 {table} 含有违反 v11 数据约束的记录；迁移已停止")
        count = int(self.connection.execute("SELECT COUNT(*) FROM scenario_cards").fetchone()[0])
        if count > MAX_SCENARIO_CARDS:
            raise RuntimeError("场景卡记录超过 v11 容量上限；迁移已停止")
        if self.connection.execute(
            "SELECT 1 FROM scenario_card_items GROUP BY scenario_id HAVING COUNT(*) > ? LIMIT 1",
            (MAX_SCENARIO_ITEMS,),
        ).fetchone():
            raise RuntimeError("单张场景卡的入口记录超过 v11 容量上限；迁移已停止")

        self._probe_v11_constraints()

    def _probe_v11_constraints(self) -> None:
        """Exercise v11 CHECK, PK and UNIQUE constraints without lasting writes."""
        connection = self.connection
        savepoint = "scenario_v11_validation"
        connection.execute(f"SAVEPOINT {savepoint}")
        try:
            now = datetime.now(timezone.utc).isoformat(timespec="seconds")
            base_id = uuid.uuid4().hex

            def card_values(**overrides: object) -> dict[str, object]:
                values: dict[str, object] = {
                    "scenario_id": uuid.uuid4().hex,
                    "name": "probe",
                    "description": "",
                    "conditions_json": "{}",
                    "enabled": 1,
                    "version": 1,
                    "sort_order": 0,
                    "created_at_utc": now,
                    "updated_at_utc": now,
                }
                values.update(overrides)
                return values

            def insert_card(values: dict[str, object]) -> None:
                columns = ", ".join(values)
                placeholders = ", ".join("?" for _ in values)
                connection.execute(
                    f"INSERT INTO scenario_cards ({columns}) VALUES ({placeholders})",
                    tuple(values.values()),
                )

            insert_card(card_values(scenario_id=base_id))

            def must_reject(label: str, operation: Any) -> None:
                try:
                    operation()
                except sqlite3.IntegrityError:
                    return
                except sqlite3.Error as exc:
                    raise RuntimeError(f"场景卡 v11 {label} 约束无法验证；迁移已停止") from exc
                raise RuntimeError(f"场景卡 v11 缺少 {label} 约束；迁移已停止")

            for label, overrides in (
                ("scenario_id CHECK", {"scenario_id": "short"}),
                ("name CHECK", {"name": ""}),
                ("name length CHECK", {"name": "n" * 49}),
                ("description CHECK", {"description": "d" * 241}),
                ("conditions_json CHECK", {"conditions_json": "{}" + " " * 511}),
                ("enabled CHECK", {"enabled": 2}),
                ("version CHECK", {"version": 0}),
            ):
                must_reject(label, lambda o=overrides: insert_card(card_values(**o)))
            must_reject(
                "scenario_cards primary key",
                lambda: insert_card(card_values(scenario_id=base_id, name="duplicate")),
            )

            connection.execute(
                "INSERT INTO scenario_card_items VALUES (?, 0, 'feature', 'probe.feature')",
                (base_id,),
            )

            def insert_item(order: int, kind: str, target: str, scenario: str = base_id) -> None:
                connection.execute(
                    "INSERT INTO scenario_card_items VALUES (?, ?, ?, ?)",
                    (scenario, order, kind, target),
                )

            for label, order, kind, target in (
                ("item_order lower CHECK", -1, "feature", "lower"),
                ("item_order upper CHECK", MAX_SCENARIO_ITEMS, "feature", "upper"),
                ("target_type CHECK", 1, "invalid", "kind"),
                ("target_id lower CHECK", 1, "feature", ""),
                ("target_id upper CHECK", 1, "feature", "t" * 65),
            ):
                must_reject(label, lambda o=order, k=kind, t=target: insert_item(o, k, t))
            must_reject(
                "scenario_card_items primary key",
                lambda: insert_item(0, "workflow", "different.target"),
            )
            insert_item(1, "feature", "unique.target")
            must_reject(
                "scenario_card_items unique key",
                lambda: insert_item(2, "feature", "unique.target"),
            )

            for label, action, version in (
                ("audit action CHECK", "invalid", 1),
                ("audit version CHECK", "created", 0),
            ):
                must_reject(
                    label,
                    lambda a=action, v=version: connection.execute(
                        "INSERT INTO scenario_card_audit "
                        "(scenario_id, action, version, occurred_at_utc, details_json) "
                        "VALUES (?, ?, ?, ?, '{}')",
                        (base_id, a, v, now),
                    ),
                )
        finally:
            connection.execute(f"ROLLBACK TO {savepoint}")
            connection.execute(f"RELEASE {savepoint}")

    def _ensure_v9_queue_capacity_triggers(self) -> None:
        """Install bounded P0 queue headroom on both new and existing v9 DBs."""
        tables = {str(row["name"]) for row in self.connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()}
        if "coordination_jobs" not in tables or "coordination_settings" not in tables:
            return
        self.connection.execute("DROP TRIGGER IF EXISTS coordination_queue_capacity_insert")
        self.connection.execute("DROP TRIGGER IF EXISTS coordination_queue_capacity_update")
        for statement in _coordination_queue_capacity_triggers():
            self.connection.execute(statement)

    def _backfill_v1_events(self) -> None:
        """Group existing V0.1 events into cases and link each occurrence."""
        rows = self.connection.execute(
            """SELECT rule_name, MIN(started_at_utc) AS first_seen,
                      MAX(started_at_utc) AS last_seen
                 FROM anomaly_events GROUP BY rule_name ORDER BY first_seen"""
        ).fetchall()
        for row in rows:
            rule_name = str(row["rule_name"])
            title = "疑似 CPU 异常降频" if rule_name == "suspected_cpu_throttling" else rule_name
            first_seen = str(row["first_seen"])
            last_seen = str(row["last_seen"])
            cursor = self.connection.execute(
                """INSERT INTO health_cases (
                       category, title, status, provenance, evidence_source,
                       confidence, details, created_at_utc, updated_at_utc
                   ) VALUES (?, ?, 'monitoring', 'inferred', ?, NULL, ?, ?, ?)""",
                (
                    rule_name,
                    title,
                    "V0.1 本地候选规则；未实机校准，不是机器学习或故障结论",
                    "由 V0.1 anomaly_events 历史记录迁移",
                    first_seen,
                    last_seen,
                ),
            )
            case_id = int(cursor.lastrowid)
            events = self.connection.execute(
                "SELECT * FROM anomaly_events WHERE rule_name = ? ORDER BY started_at_utc, id",
                (rule_name,),
            ).fetchall()
            for event in events:
                evidence = {
                    "start": json.loads(event["start_evidence_json"] or "{}"),
                    "end": json.loads(event["end_evidence_json"] or "{}")
                    if event["end_evidence_json"]
                    else None,
                    "event_status_at_migration": event["status"],
                }
                self.connection.execute(
                    """INSERT INTO health_case_occurrences (
                           health_case_id, anomaly_event_id, occurred_at_utc,
                           provenance, evidence_source, evidence_json
                       ) VALUES (?, ?, ?, 'inferred', ?, ?)""",
                    (
                        case_id,
                        event["id"],
                        event["started_at_utc"],
                        "V0.1 anomaly_events 本地记录",
                        json.dumps(evidence, ensure_ascii=False, sort_keys=True),
                    ),
                )

    def record_sample(self, sample: Sample) -> None:
        with self.connection:
            self.connection.execute(
                """INSERT INTO samples (
                    collected_at_utc, cpu_name, cpu_percent, cpu_frequency_ghz,
                    memory_total_bytes, memory_percent, power_state, unavailable_reasons_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    sample.timestamp_utc, sample.cpu_name, sample.cpu_percent,
                    sample.cpu_frequency_ghz, sample.memory_total_bytes,
                    sample.memory_percent, sample.power_state,
                    json.dumps(dict(sample.unavailable_reasons), ensure_ascii=False, sort_keys=True),
                ),
            )

    def begin_event(self, event: AnomalyEvent) -> int:
        evidence_json = json.dumps(dict(event.evidence), ensure_ascii=False, sort_keys=True)
        with self.connection:
            cursor = self.connection.execute(
                """INSERT INTO anomaly_events (
                    rule_name, started_at_utc, detected_at_utc, status, start_evidence_json
                ) VALUES (?, ?, ?, 'active', ?)""",
                (
                    "suspected_cpu_throttling", _iso(event.started_at), _iso(event.detected_at),
                    evidence_json,
                ),
            )
            event_id = int(cursor.lastrowid)
            self._associate_anomaly_event(event_id, evidence_json, _iso(event.started_at))
        return event_id

    def _associate_anomaly_event(self, event_id: int, evidence_json: str, occurred_at: str) -> None:
        category = "suspected_cpu_throttling"
        case = self.connection.execute(
            """SELECT id FROM health_cases
                WHERE category = ? AND provenance = 'inferred'
                  AND status IN ('open', 'monitoring')
                ORDER BY updated_at_utc DESC, id DESC LIMIT 1""",
            (category,),
        ).fetchone()
        if case is None:
            cursor = self.connection.execute(
                """INSERT INTO health_cases (
                       category, title, status, provenance, evidence_source,
                       confidence, details, created_at_utc, updated_at_utc
                   ) VALUES (?, ?, 'open', 'inferred', ?, NULL, ?, ?, ?)""",
                (
                    category,
                    "疑似 CPU 异常降频",
                    "V0.1/V0.2 本地候选规则（阈值未针对本机校准）",
                    "规则提示；未校准的可信程度不作数值推断",
                    occurred_at,
                    occurred_at,
                ),
            )
            case_id = int(cursor.lastrowid)
        else:
            case_id = int(case["id"])
            self.connection.execute(
                "UPDATE health_cases SET updated_at_utc = ? WHERE id = ?",
                (occurred_at, case_id),
            )
        self.connection.execute(
            """INSERT INTO health_case_occurrences (
                   health_case_id, anomaly_event_id, occurred_at_utc,
                   provenance, evidence_source, evidence_json
               ) VALUES (?, ?, ?, 'inferred', ?, ?)""",
            (
                case_id,
                event_id,
                occurred_at,
                "anomaly_events 的本地规则判定证据",
                evidence_json,
            ),
        )

    def end_event(self, event_id: int, ended_at: datetime, evidence: dict[str, Any]) -> None:
        with self.connection:
            self.connection.execute(
                """UPDATE anomaly_events SET ended_at_utc = ?, status = 'ended', end_evidence_json = ?
                   WHERE id = ? AND status = 'active'""",
                (_iso(ended_at), json.dumps(evidence, ensure_ascii=False, sort_keys=True), event_id),
            )

    def mark_interrupted_events(self, instance_guard: InstanceLockState | None = None) -> int:
        """Mark events left active by an unclean process exit without inventing an end time."""
        if instance_guard is None or not instance_guard.acquired:
            raise RuntimeError("必须持有单实例运行锁，才能恢复中断事件")
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        evidence = json.dumps(
            {"reason": "previous_session_not_closed", "recovered_at_utc": now},
            ensure_ascii=False,
            sort_keys=True,
        )
        with self.connection:
            cursor = self.connection.execute(
                """UPDATE anomaly_events SET status = 'interrupted', end_evidence_json = ?
                   WHERE status = 'active'""",
                (evidence,),
            )
        return cursor.rowcount

    def recover_abandoned_tasks(self, instance_guard: InstanceLockState | None = None) -> int:
        """Close session-bound tasks after restart without guessing launch outcome."""
        if instance_guard is None or not instance_guard.acquired:
            raise RuntimeError("必须持有单实例运行锁，才能恢复中断任务")
        now = _iso(datetime.now(timezone.utc))
        recovered = 0
        with self.connection:
            rows = self.connection.execute(
                """SELECT task_id, skill_id, status, origin, authorization_decision
                     FROM tasks
                    WHERE status IN ('awaiting_authorization', 'running')
                       OR (status = 'pending' AND origin = 'user'
                           AND authorization_decision = 'approved')
                   ORDER BY created_at_utc, task_id"""
            ).fetchall()
            for row in rows:
                task_id = str(row["task_id"])
                previous = str(row["status"])
                skill_id = str(row["skill_id"])
                if previous == "awaiting_authorization":
                    new_status = "cancelled"
                    decision = "not_granted"
                    reason = "程序在本次用户确认完成前退出；没有发起应用启动请求。"
                    result = {"launch_request": "not_submitted", "detail": reason}
                    event_name = "authorization_interrupted"
                    if skill_id in {"workspace.launch", "filesystem.open_directory",
                                    "clipboard.transform_text", "desktop.window.switch"}:
                        reason = "程序在本地操作确认前退出；没有执行该操作。"
                        result = {"operation": skill_id, "operation_state": "not_started"}
                        event_name = "local_operation_interrupted_before_confirmation"
                    if skill_id == "file.rename":
                        self.connection.execute(
                            """UPDATE file_operation_plans SET state = 'cancelled', ended_at_utc = ?
                               WHERE task_id = ? AND state = 'awaiting_authorization'""",
                            (now, task_id),
                        )
                        self.connection.execute(
                            """UPDATE file_operation_items SET state = 'not_attempted',
                                   result_json = ? WHERE task_id = ? AND state = 'pending'""",
                            (json.dumps({"reason": reason}, ensure_ascii=False), task_id),
                        )
                    elif skill_id == "workspace.launch":
                        self.connection.execute(
                            """UPDATE workspace_runs SET state = 'cancelled', ended_at_utc = ?,
                                   summary_json = ? WHERE task_id = ?""",
                            (now, json.dumps({"interrupted_before_confirmation": True}), task_id),
                        )
                        self.connection.execute(
                            """UPDATE workspace_run_items SET state = 'not_attempted',
                                   result_category = 'interrupted_before_confirmation',
                                   result_detail = ? WHERE run_id = (SELECT run_id FROM workspace_runs WHERE task_id = ?)
                                   AND state = 'ready'""",
                            (reason, task_id),
                        )
                elif previous == "pending":
                    new_status = "cancelled"
                    decision = "approved"
                    reason = "程序在启动尝试被工作线程领取前退出；没有发起应用启动请求。"
                    result = {"launch_request": "not_submitted", "detail": reason}
                    event_name = "approved_task_interrupted_before_claim"
                    if skill_id in {"workspace.launch", "filesystem.open_directory",
                                    "clipboard.transform_text", "desktop.window.switch"}:
                        reason = "程序在本地操作被工作线程领取前退出；没有执行该操作。"
                        result = {"operation": skill_id, "operation_state": "not_started"}
                        event_name = "local_operation_interrupted_before_claim"
                    if skill_id == "file.rename":
                        self.connection.execute(
                            """UPDATE file_operation_plans SET state = 'cancelled', ended_at_utc = ?
                               WHERE task_id = ? AND state = 'pending'""",
                            (now, task_id),
                        )
                        self.connection.execute(
                            """UPDATE file_operation_items SET state = 'not_attempted',
                                   result_json = ? WHERE task_id = ? AND state = 'pending'""",
                            (json.dumps({"reason": reason}, ensure_ascii=False), task_id),
                        )
                    elif skill_id == "workspace.launch":
                        self.connection.execute(
                            """UPDATE workspace_runs SET state = 'cancelled', ended_at_utc = ?,
                                   summary_json = ? WHERE task_id = ?""",
                            (now, json.dumps({"interrupted_before_execution": True}), task_id),
                        )
                        self.connection.execute(
                            """UPDATE workspace_run_items SET state = 'not_attempted',
                                   result_category = 'interrupted_before_execution',
                                   result_detail = ? WHERE run_id = (SELECT run_id FROM workspace_runs WHERE task_id = ?)
                                   AND state = 'ready'""",
                            (reason, task_id),
                        )
                else:
                    new_status = "failed"
                    decision = None
                    if skill_id == "file.rename":
                        reason = "程序在批量重命名期间退出；未完成项的文件系统状态需要逐项复核，不会自动重试。"
                        result = {"file_operation": "needs_recovery_review", "detail": reason}
                        event_name = "file_operation_interrupted"
                        self.connection.execute(
                            """UPDATE file_operation_plans SET state = 'needs_recovery_review',
                                   ended_at_utc = ?, summary_json = ?
                               WHERE task_id = ? AND state = 'running'""",
                            (now, json.dumps(result, ensure_ascii=False, sort_keys=True), task_id),
                        )
                        self.connection.execute(
                            """UPDATE file_operation_items SET state = 'unknown', result_json = ?
                               WHERE task_id = ? AND state = 'running'""",
                            (json.dumps({"reason": reason}, ensure_ascii=False), task_id),
                        )
                    elif skill_id == "workspace.launch":
                        reason = "程序在工作空间逐项执行期间退出；已发起项目结果需要人工核对，不会自动重试。"
                        result = {"workspace_run": "partial_failure", "detail": reason}
                        event_name = "workspace_run_interrupted"
                        self.connection.execute(
                            """UPDATE workspace_runs SET state = 'partial_failure', ended_at_utc = ?,
                                   summary_json = ? WHERE task_id = ? AND state = 'running'""",
                            (now, json.dumps(result, ensure_ascii=False, sort_keys=True), task_id),
                        )
                        self.connection.execute(
                            """UPDATE workspace_run_items SET state = 'unknown',
                                   result_category = 'interrupted_state_unknown', result_detail = ?
                               WHERE run_id = (SELECT run_id FROM workspace_runs WHERE task_id = ?)
                                 AND state = 'running'""",
                            (reason, task_id),
                        )
                        self.connection.execute(
                            """UPDATE workspace_run_items SET state = 'not_attempted',
                                   result_category = 'interrupted_before_item', result_detail = ?
                               WHERE run_id = (SELECT run_id FROM workspace_runs WHERE task_id = ?)
                                 AND state = 'ready'""",
                            (reason, task_id),
                        )
                        self.connection.execute(
                            """UPDATE workspace_run_items SET state = 'unknown',
                                   result_category = 'interrupted_state_unknown', result_detail = ?
                               WHERE child_task_id IN (
                                   SELECT task_id FROM tasks WHERE skill_id IN
                                     ('app.launch', 'filesystem.open_directory') AND status = 'running'
                               ) AND run_id = (SELECT run_id FROM workspace_runs WHERE task_id = ?)
                                 AND state = 'running'""",
                            (reason, task_id),
                        )
                    elif skill_id == "clipboard.transform_text":
                        reason = "程序在剪贴板文本操作期间退出；剪贴板最终内容无法确认，请人工检查。"
                        result = {"operation": skill_id, "operation_state": "unknown"}
                        event_name = "clipboard_operation_interrupted"
                    elif skill_id == "filesystem.open_directory":
                        reason = "程序在打开目录请求期间退出；是否已打开无法确认。"
                        result = {"operation": skill_id, "operation_state": "unknown"}
                        event_name = "directory_open_interrupted"
                    elif skill_id == "desktop.window.switch":
                        reason = "窗口切换请求进入执行区间后程序退出；前台状态无法确认，请人工检查。"
                        result = {"operation": skill_id, "operation_state": "unknown_needs_review"}
                        event_name = "window_switch_interrupted_unknown"
                    else:
                        reason = "程序在任务运行期间退出；最终状态未知，请检查任务结果后重新发起。"
                        result = {"launch_request": "unknown", "process_confirmed_running": False, "detail": reason}
                        event_name = "task_interrupted"
                self.connection.execute(
                    """UPDATE tasks SET status = ?, authorization_decision = ?,
                           ended_at_utc = ?, result_json = ?, failure_reason = ?
                       WHERE task_id = ?""",
                    (
                        new_status, decision or str(row["authorization_decision"]),
                        now, json.dumps(result, ensure_ascii=False, sort_keys=True),
                        reason if new_status == "failed" else None, task_id,
                    ),
                )
                self._insert_task_event(
                    task_id, previous, new_status, event_name, now,
                    {
                        "reason": reason,
                        "launch_request": result.get("launch_request"),
                        "file_operation": result.get("file_operation"),
                    },
                )
                recovered += 1
        return recovered

    def record_automatic_device_facts(
        self,
        facts: Mapping[str, tuple[object, str]],
        recorded_at: datetime | None = None,
    ) -> list[int]:
        """Append only changed automatic facts; values must be supplied by local APIs."""
        timestamp = _iso(recorded_at or datetime.now(timezone.utc))
        inserted: list[int] = []
        with self.connection:
            for key, (value, source) in facts.items():
                if value is None or not str(value).strip():
                    continue
                fact_key, fact_value = _required_text(key, "fact_key"), str(value).strip()
                evidence_source = _required_text(source, "evidence_source")
                latest = self.connection.execute(
                    """SELECT fact_value FROM device_facts
                       WHERE fact_key = ? AND provenance = 'automatic'
                       ORDER BY recorded_at_utc DESC, id DESC LIMIT 1""",
                    (fact_key,),
                ).fetchone()
                if latest is not None and latest["fact_value"] == fact_value:
                    continue
                cursor = self.connection.execute(
                    """INSERT INTO device_facts (
                           fact_key, fact_value, provenance, recorded_at_utc,
                           evidence_source, confidence, notes
                       ) VALUES (?, ?, 'automatic', ?, ?, NULL, '')""",
                    (fact_key, fact_value, timestamp, evidence_source),
                )
                inserted.append(int(cursor.lastrowid))
        return inserted

    def record_device_fact(
        self,
        fact_key: str,
        fact_value: object,
        *,
        provenance: str,
        evidence_source: str,
        recorded_at: datetime | None = None,
        confidence: float | None = None,
        notes: str = "",
    ) -> int:
        _validate_provenance(provenance)
        if fact_value is None or not str(fact_value).strip():
            raise ValueError("设备档案值不能为空")
        _validate_confidence(confidence)
        with self.connection:
            cursor = self.connection.execute(
                """INSERT INTO device_facts (
                       fact_key, fact_value, provenance, recorded_at_utc,
                       evidence_source, confidence, notes
                   ) VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (
                    _required_text(fact_key, "fact_key"), str(fact_value).strip(), provenance,
                    _iso(recorded_at or datetime.now(timezone.utc)),
                    _required_text(evidence_source, "evidence_source"), confidence, notes.strip(),
                ),
            )
            return int(cursor.lastrowid)

    def has_device_fact(self, fact_key: str) -> bool:
        return self.connection.execute(
            "SELECT 1 FROM device_facts WHERE fact_key = ? LIMIT 1", (fact_key,)
        ).fetchone() is not None

    def latest_device_facts(self) -> list[sqlite3.Row]:
        return list(self.connection.execute(
            """SELECT f.* FROM device_facts AS f
               WHERE NOT EXISTS (
                   SELECT 1 FROM device_facts AS newer
                   WHERE newer.fact_key = f.fact_key
                     AND (
                         newer.recorded_at_utc > f.recorded_at_utc
                         OR (newer.recorded_at_utc = f.recorded_at_utc AND newer.id > f.id)
                     )
               )
               ORDER BY f.fact_key"""
        ))

    def device_fact_history(
        self, fact_key: str | None = None, limit: int | None = None
    ) -> list[sqlite3.Row]:
        if fact_key:
            query = "SELECT * FROM device_facts WHERE fact_key = ? ORDER BY recorded_at_utc, id"
            values: tuple[object, ...] = (fact_key,)
        else:
            query = "SELECT * FROM device_facts ORDER BY recorded_at_utc, id"
            values = ()
        if limit is not None:
            query = f"SELECT * FROM ({query}) LIMIT ?"
            values += (limit,)
        return list(self.connection.execute(query, values))

    def add_diagnostic_record(
        self,
        provider: str,
        result: str,
        *,
        evidence_source: str,
        confidence: float | None = None,
        occurred_at: datetime | None = None,
        notes: str = "",
        health_case_id: int | None = None,
    ) -> int:
        _validate_confidence(confidence)
        with self.connection:
            cursor = self.connection.execute(
                """INSERT INTO diagnostic_records (
                       provider, result, occurred_at_utc, provenance, evidence_source,
                       confidence, notes, health_case_id
                   ) VALUES (?, ?, ?, 'manual', ?, ?, ?, ?)""",
                (
                    _required_text(provider, "provider"), _required_text(result, "result"),
                    _iso(occurred_at or datetime.now(timezone.utc)),
                    _required_text(evidence_source, "evidence_source"), confidence, notes.strip(),
                    health_case_id,
                ),
            )
            return int(cursor.lastrowid)

    def diagnostic_records(self, limit: int | None = None) -> list[sqlite3.Row]:
        query = "SELECT * FROM diagnostic_records ORDER BY occurred_at_utc DESC, id DESC"
        if limit is None:
            return list(self.connection.execute(query))
        return list(self.connection.execute(query + " LIMIT ?", (limit,)))

    def create_health_case(
        self,
        title: str,
        category: str,
        *,
        status: str = "open",
        provenance: str = "manual",
        evidence_source: str,
        confidence: float | None = None,
        details: str = "",
        created_at: datetime | None = None,
    ) -> int:
        if status not in CASE_STATUSES:
            raise ValueError(f"unsupported case status: {status}")
        _validate_provenance(provenance)
        _validate_confidence(confidence)
        timestamp = _iso(created_at or datetime.now(timezone.utc))
        with self.connection:
            cursor = self.connection.execute(
                """INSERT INTO health_cases (
                       category, title, status, provenance, evidence_source, confidence,
                       details, created_at_utc, updated_at_utc
                   ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    _required_text(category, "category"), _required_text(title, "title"),
                    status, provenance, _required_text(evidence_source, "evidence_source"),
                    confidence, details.strip(), timestamp, timestamp,
                ),
            )
            return int(cursor.lastrowid)

    def add_health_note(
        self,
        health_case_id: int,
        note_kind: str,
        content: str,
        *,
        provenance: str = "manual",
        evidence_source: str = "用户人工记录",
        confidence: float | None = None,
        created_at: datetime | None = None,
    ) -> int:
        if note_kind not in NOTE_KINDS:
            raise ValueError(f"unsupported note kind: {note_kind}")
        _validate_provenance(provenance)
        _validate_confidence(confidence)
        timestamp = _iso(created_at or datetime.now(timezone.utc))
        with self.connection:
            cursor = self.connection.execute(
                """INSERT INTO health_notes (
                       health_case_id, note_kind, content, provenance, evidence_source,
                       confidence, created_at_utc
                   ) VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (
                    health_case_id, note_kind, _required_text(content, "content"), provenance,
                    _required_text(evidence_source, "evidence_source"), confidence, timestamp,
                ),
            )
            self.connection.execute(
                "UPDATE health_cases SET updated_at_utc = ? WHERE id = ?",
                (timestamp, health_case_id),
            )
            return int(cursor.lastrowid)

    def resolve_health_case(self, health_case_id: int, resolved_at: datetime | None = None) -> None:
        timestamp = _iso(resolved_at or datetime.now(timezone.utc))
        with self.connection:
            cursor = self.connection.execute(
                """UPDATE health_cases SET status = 'resolved', updated_at_utc = ?, resolved_at_utc = ?
                   WHERE id = ?""",
                (timestamp, timestamp, health_case_id),
            )
            if cursor.rowcount != 1:
                raise ValueError(f"未找到健康记录 id={health_case_id}")

    def resolve_health_note(self, note_id: int, resolved_at: datetime | None = None) -> None:
        """Mark one question as confirmed, without changing its parent case status."""
        timestamp = _iso(resolved_at or datetime.now(timezone.utc))
        with self.connection:
            note = self.connection.execute(
                "SELECT health_case_id, note_kind, resolved_at_utc FROM health_notes WHERE id = ?",
                (note_id,),
            ).fetchone()
            if note is None:
                raise ValueError(f"未找到健康记录问题 id={note_id}")
            if note["note_kind"] != "question":
                raise ValueError(f"健康记录 id={note_id} 不是待确认问题")
            if note["resolved_at_utc"] is not None:
                return
            self.connection.execute(
                "UPDATE health_notes SET resolved_at_utc = ? WHERE id = ? AND resolved_at_utc IS NULL",
                (timestamp, note_id),
            )
            self.connection.execute(
                "UPDATE health_cases SET updated_at_utc = ? WHERE id = ?",
                (timestamp, note["health_case_id"]),
            )

    def health_cases(self, unresolved_only: bool = False) -> list[sqlite3.Row]:
        where = "WHERE c.status != 'resolved'" if unresolved_only else ""
        return list(self.connection.execute(
            f"""SELECT c.*,
                      (SELECT COUNT(*) FROM health_case_occurrences o WHERE o.health_case_id = c.id)
                        AS occurrence_count
                 FROM health_cases c {where}
                 ORDER BY c.updated_at_utc DESC, c.id DESC"""
        ))

    def health_notes(
        self, health_case_id: int | None = None, limit: int | None = None
    ) -> list[sqlite3.Row]:
        if health_case_id is None:
            query = "SELECT * FROM health_notes ORDER BY created_at_utc DESC, id DESC"
            values: tuple[object, ...] = ()
        else:
            query = "SELECT * FROM health_notes WHERE health_case_id = ? ORDER BY created_at_utc, id"
            values = (health_case_id,)
        if limit is not None:
            query += " LIMIT ?"
            values += (limit,)
        return list(self.connection.execute(query, values))

    def case_occurrences(self, health_case_id: int | None = None) -> list[sqlite3.Row]:
        if health_case_id is None:
            return list(self.connection.execute(
                "SELECT * FROM health_case_occurrences ORDER BY occurred_at_utc DESC, id DESC"
            ))
        return list(self.connection.execute(
            """SELECT * FROM health_case_occurrences WHERE health_case_id = ?
               ORDER BY occurred_at_utc, id""",
            (health_case_id,),
        ))

    def recent_events(self, limit: int = 5) -> list[sqlite3.Row]:
        return list(self.connection.execute(
            "SELECT * FROM anomaly_events ORDER BY started_at_utc DESC, id DESC LIMIT ?", (limit,)
        ))

    def list_events(self) -> list[sqlite3.Row]:
        return list(self.connection.execute(
            "SELECT * FROM anomaly_events ORDER BY started_at_utc, id"
        ))

    def latest_sample(self) -> sqlite3.Row | None:
        return self.connection.execute(
            "SELECT * FROM samples ORDER BY collected_at_utc DESC, id DESC LIMIT 1"
        ).fetchone()

    def samples(self) -> list[sqlite3.Row]:
        """Return chronological samples for user-requested summaries and reports."""
        return list(self.connection.execute(
            "SELECT * FROM samples ORDER BY collected_at_utc, id"
        ))

    def iter_samples(self):
        """Stream samples in chronological order without materializing the full history."""
        return self.connection.execute(
            "SELECT * FROM samples ORDER BY collected_at_utc, id"
        )

    def sample_aggregates(self) -> sqlite3.Row:
        return self.connection.execute(
            """SELECT COUNT(*) AS total,
                      COUNT(CASE WHEN cpu_percent BETWEEN 0 AND 100 THEN 1 END) AS cpu_count,
                      AVG(CASE WHEN cpu_percent BETWEEN 0 AND 100 THEN cpu_percent END) AS cpu_average,
                      MIN(CASE WHEN cpu_percent BETWEEN 0 AND 100 THEN cpu_percent END) AS cpu_minimum,
                      MAX(CASE WHEN cpu_percent BETWEEN 0 AND 100 THEN cpu_percent END) AS cpu_maximum,
                      COUNT(CASE WHEN cpu_frequency_ghz BETWEEN 0.1 AND 10 THEN 1 END) AS frequency_count,
                      AVG(CASE WHEN cpu_frequency_ghz BETWEEN 0.1 AND 10 THEN cpu_frequency_ghz END) AS frequency_average,
                      MIN(CASE WHEN cpu_frequency_ghz BETWEEN 0.1 AND 10 THEN cpu_frequency_ghz END) AS frequency_minimum,
                      MAX(CASE WHEN cpu_frequency_ghz BETWEEN 0.1 AND 10 THEN cpu_frequency_ghz END) AS frequency_maximum,
                      COUNT(CASE WHEN memory_percent BETWEEN 0 AND 100 THEN 1 END) AS memory_count,
                      AVG(CASE WHEN memory_percent BETWEEN 0 AND 100 THEN memory_percent END) AS memory_average,
                      MIN(CASE WHEN memory_percent BETWEEN 0 AND 100 THEN memory_percent END) AS memory_minimum,
                      MAX(CASE WHEN memory_percent BETWEEN 0 AND 100 THEN memory_percent END) AS memory_maximum,
                      SUM(CASE WHEN cpu_percent IS NULL THEN 1 ELSE 0 END) AS cpu_missing,
                      SUM(CASE WHEN cpu_frequency_ghz IS NULL THEN 1 ELSE 0 END) AS frequency_missing,
                      SUM(CASE WHEN memory_total_bytes IS NULL THEN 1 ELSE 0 END) AS memory_total_missing,
                      SUM(CASE WHEN memory_percent IS NULL THEN 1 ELSE 0 END) AS memory_missing,
                      SUM(CASE WHEN cpu_percent IS NOT NULL AND cpu_percent NOT BETWEEN 0 AND 100 THEN 1 ELSE 0 END) AS cpu_invalid,
                      SUM(CASE WHEN cpu_frequency_ghz IS NOT NULL AND cpu_frequency_ghz NOT BETWEEN 0.1 AND 10 THEN 1 ELSE 0 END) AS frequency_invalid,
                      SUM(CASE WHEN memory_percent IS NOT NULL AND memory_percent NOT BETWEEN 0 AND 100 THEN 1 ELSE 0 END) AS memory_invalid,
                      SUM(CASE WHEN memory_total_bytes IS NOT NULL AND memory_total_bytes <= 0 THEN 1 ELSE 0 END) AS memory_total_invalid,
                      SUM(CASE WHEN power_state = 'unknown' THEN 1 ELSE 0 END) AS power_unknown,
                      SUM(CASE WHEN power_state NOT IN ('plugged_in', 'unplugged', 'unknown') THEN 1 ELSE 0 END) AS power_invalid,
                      MIN(collected_at_utc) AS first_sample,
                      MAX(collected_at_utc) AS last_sample
                 FROM samples"""
        ).fetchone()

    def event_statistics(self) -> tuple[int, dict[str, int]]:
        count = int(self.connection.execute("SELECT COUNT(*) FROM anomaly_events").fetchone()[0])
        by_day = {
            str(row["day"]): int(row["count"])
            for row in self.connection.execute(
                """SELECT substr(started_at_utc, 1, 10) AS day, COUNT(*) AS count
                   FROM anomaly_events GROUP BY day ORDER BY day"""
            )
        }
        return count, by_day

    def report_events(self, limit: int = 500) -> list[sqlite3.Row]:
        return list(self.connection.execute(
            "SELECT * FROM anomaly_events ORDER BY started_at_utc DESC, id DESC LIMIT ?",
            (limit,),
        ))

    def upsert_builtin_skill(
        self,
        *,
        skill_id: str,
        name: str,
        version: str,
        purpose: str,
        permissions: list[str],
        requires_network: bool,
        essential: bool,
        high_resource: bool,
    ) -> None:
        """Persist reviewed built-in metadata without resetting the user's enabled state."""
        if requires_network or any(
            permission == "network" or permission.startswith("network.")
            for permission in permissions
        ):
            raise ValueError("当前版本拒绝注册声明联网的技能")
        timestamp = _iso(datetime.now(timezone.utc))
        manifest = json.dumps(permissions, ensure_ascii=False, sort_keys=True)
        with self._file_authorization_mutation():
            current = self.connection.execute(
                "SELECT skill_id FROM skills WHERE skill_id = ?", (skill_id,)
            ).fetchone()
            if current is None:
                self.connection.execute(
                    """INSERT INTO skills (
                           skill_id, name, version, purpose, permissions_json,
                           requires_network, essential, high_resource, enabled,
                           created_at_utc, updated_at_utc
                       ) VALUES (?, ?, ?, ?, ?, 0, ?, ?, 1, ?, ?)""",
                    (
                        _required_text(skill_id, "skill_id"), _required_text(name, "name"),
                        _required_text(version, "version"), _required_text(purpose, "purpose"),
                        manifest, int(essential), int(high_resource), timestamp, timestamp,
                    ),
                )
            else:
                self.connection.execute(
                    """UPDATE skills SET name = ?, version = ?, purpose = ?,
                           permissions_json = ?, requires_network = 0, essential = ?,
                           high_resource = ?, updated_at_utc = ? WHERE skill_id = ?""",
                    (
                        _required_text(name, "name"), _required_text(version, "version"),
                        _required_text(purpose, "purpose"), manifest, int(essential),
                        int(high_resource), timestamp, skill_id,
                    ),
                )

    def list_skills(self) -> list[sqlite3.Row]:
        return list(self.connection.execute("SELECT * FROM skills ORDER BY skill_id"))

    def get_skill(self, skill_id: str) -> sqlite3.Row | None:
        return self.connection.execute(
            "SELECT * FROM skills WHERE skill_id = ?", (skill_id,)
        ).fetchone()

    def set_skill_enabled(self, skill_id: str, enabled: bool) -> None:
        timestamp = _iso(datetime.now(timezone.utc))
        with self._file_authorization_mutation():
            current = self.connection.execute(
                "SELECT enabled FROM skills WHERE skill_id = ?", (skill_id,)
            ).fetchone()
            if current is None:
                raise ValueError(f"未注册内置技能：{skill_id}")
            self.connection.execute(
                "UPDATE skills SET enabled = ?, updated_at_utc = ? WHERE skill_id = ?",
                (int(enabled), timestamp, skill_id),
            )
            self._insert_permission_audit(
                task_id=None, skill_id=skill_id, permission="skill.enable",
                target_id=None, action="skill_state_changed",
                decision="enabled" if enabled else "disabled",
                reason="用户在技能中心更改技能状态",
                occurred_at_utc=timestamp,
                details={"previous_enabled": bool(current["enabled"]), "enabled": enabled},
            )

    def register_application(
        self,
        display_name: str,
        executable_path: str,
        canonical_path: str,
        file_identity: Mapping[str, int],
    ) -> int:
        timestamp = _iso(datetime.now(timezone.utc))
        display_name = _required_text(display_name, "display_name")
        executable_path = _required_text(executable_path, "executable_path")
        canonical_path = _required_text(canonical_path, "canonical_path")
        identity_json = json.dumps(dict(file_identity), sort_keys=True)
        with self.connection:
            current = self.connection.execute(
                "SELECT id FROM application_targets WHERE canonical_path = ?",
                (canonical_path,),
            ).fetchone()
            if current is None:
                cursor = self.connection.execute(
                    """INSERT INTO application_targets (
                           display_name, executable_path, canonical_path,
                           file_identity_json, enabled, created_at_utc, updated_at_utc
                       ) VALUES (?, ?, ?, ?, 1, ?, ?)""",
                    (display_name, executable_path, canonical_path, identity_json, timestamp, timestamp),
                )
                target_id = int(cursor.lastrowid)
                action = "application_registered"
            else:
                target_id = int(current["id"])
                self.connection.execute(
                    """UPDATE application_targets SET display_name = ?, executable_path = ?,
                           file_identity_json = ?, enabled = 1, updated_at_utc = ? WHERE id = ?""",
                    (display_name, executable_path, identity_json, timestamp, target_id),
                )
                action = "application_reauthorized"

            grant = self.connection.execute(
                """SELECT id FROM permission_grants
                   WHERE skill_id = 'app.launch' AND permission = 'application.launch' AND target_id = ?""",
                (target_id,),
            ).fetchone()
            if grant is None:
                self.connection.execute(
                    """INSERT INTO permission_grants (
                           skill_id, permission, target_id, enabled, created_at_utc, updated_at_utc
                       ) VALUES ('app.launch', 'application.launch', ?, 1, ?, ?)""",
                    (target_id, timestamp, timestamp),
                )
            else:
                self.connection.execute(
                    "UPDATE permission_grants SET enabled = 1, updated_at_utc = ? WHERE id = ?",
                    (timestamp, grant["id"]),
                )
            self._insert_permission_audit(
                task_id=None, skill_id="app.launch", permission="application.launch",
                target_id=target_id, action=action, decision="granted",
                reason="用户在技能中心登记了明确的可执行文件路径",
                occurred_at_utc=timestamp,
                details={"display_name": display_name, "executable_path": executable_path},
            )
            return target_id

    def application_targets(
        self, enabled_only: bool = False, *, limit: int | None = None,
    ) -> list[sqlite3.Row]:
        where = "WHERE enabled = 1" if enabled_only else ""
        limit_sql, params = _sql_limit(limit)
        return list(self.connection.execute(
            f"SELECT * FROM application_targets {where} ORDER BY display_name, id{limit_sql}",
            params,
        ))

    def get_application_target(self, target_id: int) -> sqlite3.Row | None:
        return self.connection.execute(
            "SELECT * FROM application_targets WHERE id = ?", (target_id,)
        ).fetchone()

    def set_application_enabled(self, target_id: int, enabled: bool) -> None:
        timestamp = _iso(datetime.now(timezone.utc))
        with self.connection:
            current = self.connection.execute(
                "SELECT enabled, display_name FROM application_targets WHERE id = ?", (target_id,)
            ).fetchone()
            if current is None:
                raise ValueError(f"未找到授权应用 id={target_id}")
            self.connection.execute(
                "UPDATE application_targets SET enabled = ?, updated_at_utc = ? WHERE id = ?",
                (int(enabled), timestamp, target_id),
            )
            self.connection.execute(
                """UPDATE permission_grants SET enabled = ?, updated_at_utc = ?
                   WHERE target_id = ? AND skill_id = 'app.launch' AND permission = 'application.launch'""",
                (int(enabled), timestamp, target_id),
            )
            self._insert_permission_audit(
                task_id=None, skill_id="app.launch", permission="application.launch",
                target_id=target_id, action="application_grant_changed",
                decision="granted" if enabled else "revoked",
                reason="用户更改了应用启动授权",
                occurred_at_utc=timestamp,
                details={
                    "display_name": current["display_name"],
                    "previous_enabled": bool(current["enabled"]), "enabled": enabled,
                },
            )

    def has_permission_grant(self, skill_id: str, permission: str, target_id: int) -> bool:
        return self.connection.execute(
            """SELECT 1 FROM permission_grants
               WHERE skill_id = ? AND permission = ? AND target_id = ? AND enabled = 1""",
            (skill_id, permission, target_id),
        ).fetchone() is not None

    def register_file_directory(
        self,
        display_path: str,
        canonical_path: str,
        directory_identity: Mapping[str, int],
        permissions: list[str],
        *,
        recursive: bool = True,
    ) -> int:
        allowed = {"filesystem.search", "filesystem.rename", "filesystem.open_directory"}
        if not permissions or any(permission not in allowed for permission in permissions):
            raise ValueError("文件夹授权必须明确选择支持的目录权限")
        timestamp = _iso(datetime.now(timezone.utc))
        identity_json = json.dumps(dict(directory_identity), sort_keys=True)
        with self._file_authorization_mutation():
            row = self.connection.execute(
                "SELECT id FROM file_directories WHERE canonical_path = ?", (canonical_path,),
            ).fetchone()
            if row is None:
                cursor = self.connection.execute(
                    """INSERT INTO file_directories (
                           display_path, canonical_path, directory_identity_json, enabled,
                           created_at_utc, updated_at_utc
                       ) VALUES (?, ?, ?, 1, ?, ?)""",
                    (display_path, canonical_path, identity_json, timestamp, timestamp),
                )
                directory_id = int(cursor.lastrowid)
            else:
                directory_id = int(row["id"])
                self.connection.execute(
                    """UPDATE file_directories SET display_path = ?, directory_identity_json = ?,
                           enabled = 1, updated_at_utc = ? WHERE id = ?""",
                    (display_path, identity_json, timestamp, directory_id),
                )
            for skill_id, permission in (
                ("file.search", "filesystem.search"),
                ("file.rename", "filesystem.rename"),
                ("filesystem.open_directory", "filesystem.open_directory"),
            ):
                enabled = int(permission in permissions)
                current = self.connection.execute(
                    """SELECT id, enabled, recursive FROM file_directory_grants
                       WHERE directory_id = ? AND skill_id = ? AND permission = ?""",
                    (directory_id, skill_id, permission),
                ).fetchone()
                if current is None:
                    self.connection.execute(
                        """INSERT INTO file_directory_grants (
                               directory_id, skill_id, permission, recursive, enabled,
                               created_at_utc, updated_at_utc
                           ) VALUES (?, ?, ?, ?, ?, ?, ?)""",
                        (directory_id, skill_id, permission, int(recursive), enabled, timestamp, timestamp),
                    )
                else:
                    self.connection.execute(
                        """UPDATE file_directory_grants SET recursive = ?, enabled = ?, updated_at_utc = ?
                           WHERE id = ?""",
                        (int(recursive), enabled, timestamp, current["id"]),
                    )
                self._insert_permission_audit(
                    task_id=None, skill_id=skill_id, permission=permission,
                    target_id=None, action="file_directory_authorization",
                    decision="granted" if enabled else "not_granted",
                    reason="用户明确登记本地目录并选择目录操作权限",
                    occurred_at_utc=timestamp,
                    details={
                        "directory_id": directory_id,
                        "canonical_path": canonical_path,
                        "recursive": recursive,
                    },
                )
            return directory_id

    def list_file_directories(self, *, limit: int | None = None) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = []
        limit_sql, params = _sql_limit(limit)
        for row in self.connection.execute(
            "SELECT * FROM file_directories ORDER BY canonical_path COLLATE NOCASE, id" + limit_sql,
            params,
        ):
            grants = self.connection.execute(
                """SELECT skill_id, permission, recursive, enabled
                     FROM file_directory_grants WHERE directory_id = ? ORDER BY permission""",
                (row["id"],),
            ).fetchall()
            result.append({**dict(row), "grants": [dict(item) for item in grants]})
        return result

    def get_file_directory(self, directory_id: int) -> sqlite3.Row | None:
        return self.connection.execute(
            "SELECT * FROM file_directories WHERE id = ?", (directory_id,),
        ).fetchone()

    def file_directory_grant(
        self, directory_id: int, skill_id: str, permission: str,
    ) -> sqlite3.Row | None:
        return self.connection.execute(
            """SELECT * FROM file_directory_grants
               WHERE directory_id = ? AND skill_id = ? AND permission = ?""",
            (directory_id, skill_id, permission),
        ).fetchone()

    def set_file_directory_enabled(self, directory_id: int, enabled: bool) -> None:
        timestamp = _iso(datetime.now(timezone.utc))
        with self._file_authorization_mutation():
            row = self.connection.execute(
                "SELECT canonical_path, enabled FROM file_directories WHERE id = ?", (directory_id,),
            ).fetchone()
            if row is None:
                raise ValueError("授权目录不存在")
            self.connection.execute(
                "UPDATE file_directories SET enabled = ?, updated_at_utc = ? WHERE id = ?",
                (int(enabled), timestamp, directory_id),
            )
            self._insert_permission_audit(
                task_id=None, skill_id="file.rename", permission="filesystem.directory",
                target_id=None, action="file_directory_state_changed",
                decision="enabled" if enabled else "revoked",
                reason="用户更改了本地目录授权状态", occurred_at_utc=timestamp,
                details={"directory_id": directory_id, "path": row["canonical_path"]},
            )

    def set_file_directory_grant(
        self, directory_id: int, skill_id: str, permission: str, enabled: bool,
    ) -> None:
        if (skill_id, permission) not in {
            ("file.search", "filesystem.search"),
            ("file.rename", "filesystem.rename"),
            ("filesystem.open_directory", "filesystem.open_directory"),
        }:
            raise ValueError("不支持的目录权限组合")
        timestamp = _iso(datetime.now(timezone.utc))
        with self._file_authorization_mutation():
            row = self.connection.execute(
                """SELECT id, enabled FROM file_directory_grants
                   WHERE directory_id = ? AND skill_id = ? AND permission = ?""",
                (directory_id, skill_id, permission),
            ).fetchone()
            if row is None:
                raise ValueError("该目录未登记此项权限；请重新登记并明确选择权限")
            self.connection.execute(
                "UPDATE file_directory_grants SET enabled = ?, updated_at_utc = ? WHERE id = ?",
                (int(enabled), timestamp, row["id"]),
            )
            self._insert_permission_audit(
                task_id=None, skill_id=skill_id, permission=permission,
                target_id=None, action="file_directory_grant_changed",
                decision="granted" if enabled else "revoked",
                reason="用户更改了文件技能的目录权限", occurred_at_utc=timestamp,
                details={"directory_id": directory_id, "previous_enabled": bool(row["enabled"]),
                         "enabled": enabled},
            )

    def create_workspace(
        self, workspace_id: str, name: str, description: str,
        items: list[tuple[str, int]],
    ) -> None:
        timestamp = _iso(datetime.now(timezone.utc))
        with self._file_authorization_mutation():
            self.connection.execute(
                """INSERT INTO workspaces
                   (workspace_id, name, description, enabled, version, created_at_utc, updated_at_utc)
                   VALUES (?, ?, ?, 1, 1, ?, ?)""",
                (workspace_id, name, description, timestamp, timestamp),
            )
            self._replace_workspace_items(workspace_id, items)
            self._insert_permission_audit(
                task_id=None, skill_id="workspace.launch", permission="workspace.configuration",
                target_id=None, action="workspace_created", decision="completed",
                reason="用户创建本地工作空间配置；没有授予应用或目录权限",
                occurred_at_utc=timestamp,
                details={"workspace_id": workspace_id, "item_count": len(items)},
            )

    def update_workspace(
        self, workspace_id: str, name: str, description: str,
        items: list[tuple[str, int]],
    ) -> int:
        timestamp = _iso(datetime.now(timezone.utc))
        with self._file_authorization_mutation():
            previous = self.workspace(workspace_id)
            cursor = self.connection.execute(
                """UPDATE workspaces SET name = ?, description = ?, version = version + 1,
                       updated_at_utc = ? WHERE workspace_id = ?""",
                (name, description, timestamp, workspace_id),
            )
            if cursor.rowcount != 1:
                raise ValueError("工作空间不存在")
            self._replace_workspace_items(workspace_id, items)
            version = int(self.workspace(workspace_id)["version"])
            self._insert_permission_audit(
                task_id=None, skill_id="workspace.launch", permission="workspace.configuration",
                target_id=None, action="workspace_updated", decision="completed",
                reason="用户更新工作空间顺序或说明；所有目标权限仍由其技能单独控制",
                occurred_at_utc=timestamp,
                details={"workspace_id": workspace_id, "previous_version": int(previous["version"]),
                         "version": version, "item_count": len(items)},
            )
            return version

    def _replace_workspace_items(self, workspace_id: str, items: list[tuple[str, int]]) -> None:
        self.connection.execute("DELETE FROM workspace_items WHERE workspace_id = ?", (workspace_id,))
        for index, (target_type, target_id) in enumerate(items):
            self.connection.execute(
                """INSERT INTO workspace_items
                   (workspace_id, item_index, target_type, target_id) VALUES (?, ?, ?, ?)""",
                (workspace_id, index, target_type, target_id),
            )

    def set_workspace_enabled(self, workspace_id: str, enabled: bool) -> None:
        timestamp = _iso(datetime.now(timezone.utc))
        with self._file_authorization_mutation():
            previous = self.workspace(workspace_id)
            cursor = self.connection.execute(
                """UPDATE workspaces SET enabled = ?, version = version + 1, updated_at_utc = ?
                   WHERE workspace_id = ?""",
                (int(enabled), timestamp, workspace_id),
            )
            if cursor.rowcount != 1:
                raise ValueError("工作空间不存在")
            self._insert_permission_audit(
                task_id=None, skill_id="workspace.launch", permission="workspace.configuration",
                target_id=None, action="workspace_enabled" if enabled else "workspace_disabled",
                decision="enabled" if enabled else "revoked",
                reason="用户更改工作空间可用状态；该状态不替代逐项权限",
                occurred_at_utc=timestamp,
                details={"workspace_id": workspace_id,
                         "previous_enabled": bool(previous["enabled"]), "enabled": enabled,
                         "version": int(self.workspace(workspace_id)["version"])},
            )

    def delete_workspace(self, workspace_id: str) -> None:
        with self._file_authorization_mutation():
            previous = self.workspace(workspace_id)
            cursor = self.connection.execute(
                "DELETE FROM workspaces WHERE workspace_id = ?", (workspace_id,),
            )
            if cursor.rowcount != 1:
                raise ValueError("工作空间不存在")
            self._insert_permission_audit(
                task_id=None, skill_id="workspace.launch", permission="workspace.configuration",
                target_id=None, action="workspace_deleted", decision="deleted",
                reason="用户删除工作空间配置；既有运行记录保留",
                occurred_at_utc=_iso(datetime.now(timezone.utc)),
                details={"workspace_id": workspace_id, "version": int(previous["version"])},
            )

    def workspace(self, workspace_id: str) -> sqlite3.Row | None:
        return self.connection.execute(
            "SELECT * FROM workspaces WHERE workspace_id = ?", (workspace_id,),
        ).fetchone()

    def workspaces(self, *, limit: int | None = None) -> list[sqlite3.Row]:
        limit_sql, params = _sql_limit(limit)
        return list(self.connection.execute(
            "SELECT * FROM workspaces ORDER BY name COLLATE NOCASE, workspace_id" + limit_sql,
            params,
        ))

    def workspace_items(self, workspace_id: str) -> list[sqlite3.Row]:
        return list(self.connection.execute(
            "SELECT * FROM workspace_items WHERE workspace_id = ? ORDER BY item_index",
            (workspace_id,),
        ))

    def scenario_cards(self, *, enabled_only: bool = False) -> list[dict[str, Any]]:
        where = "WHERE enabled = 1" if enabled_only else ""
        rows = self.connection.execute(
            "SELECT * FROM scenario_cards " + where +
            " ORDER BY sort_order, name COLLATE NOCASE, scenario_id LIMIT ?",
            (MAX_SCENARIO_CARDS,),
        ).fetchall()
        result: list[dict[str, Any]] = []
        for row in rows:
            items = self.connection.execute(
                "SELECT item_order, target_type, target_id FROM scenario_card_items "
                "WHERE scenario_id = ? ORDER BY item_order",
                (row["scenario_id"],),
            ).fetchall()
            result.append({**dict(row), "items": [dict(item) for item in items]})
        return result

    def scenario_card(self, scenario_id: str) -> dict[str, Any] | None:
        row = self.connection.execute(
            "SELECT * FROM scenario_cards WHERE scenario_id = ?", (scenario_id,),
        ).fetchone()
        if row is None:
            return None
        items = self.connection.execute(
            "SELECT item_order, target_type, target_id FROM scenario_card_items "
            "WHERE scenario_id = ? ORDER BY item_order",
            (scenario_id,),
        ).fetchall()
        return {**dict(row), "items": [dict(item) for item in items]}

    def create_scenario_card(
        self, scenario_id: str, name: str, description: str, conditions_json: str,
        items: list[tuple[str, str]],
    ) -> None:
        _validate_scenario_card_fields(scenario_id, name, description, conditions_json, items)
        now = _iso(datetime.now(timezone.utc))
        with _immediate_transaction(self.connection):
            count = int(self.connection.execute(
                "SELECT COUNT(*) FROM scenario_cards",
            ).fetchone()[0])
            if count >= MAX_SCENARIO_CARDS:
                raise ValueError(f"场景卡数量已达上限（{MAX_SCENARIO_CARDS}）")
            self.connection.execute(
                """INSERT INTO scenario_cards
                   (scenario_id, name, description, conditions_json, enabled, version,
                    sort_order, created_at_utc, updated_at_utc)
                   VALUES (?, ?, ?, ?, 1, 1, ?, ?, ?)""",
                (scenario_id, name.strip(), description.strip(), conditions_json, count, now, now),
            )
            self._replace_scenario_items_tx(scenario_id, items)
            self._insert_scenario_audit_tx(scenario_id, "created", 1, now, len(items), conditions_json)

    def update_scenario_card(
        self, scenario_id: str, expected_version: int, name: str, description: str,
        conditions_json: str, items: list[tuple[str, str]],
    ) -> int:
        _validate_scenario_card_fields(scenario_id, name, description, conditions_json, items)
        now = _iso(datetime.now(timezone.utc))
        with _immediate_transaction(self.connection):
            row = self.connection.execute(
                "SELECT version FROM scenario_cards WHERE scenario_id = ?", (scenario_id,),
            ).fetchone()
            if row is None or int(row["version"]) != expected_version:
                raise ValueError("场景卡已删除或版本已变化；请重新载入后编辑")
            version = expected_version + 1
            self.connection.execute(
                """UPDATE scenario_cards SET name = ?, description = ?, conditions_json = ?,
                       version = ?, updated_at_utc = ? WHERE scenario_id = ? AND version = ?""",
                (name.strip(), description.strip(), conditions_json, version, now,
                 scenario_id, expected_version),
            )
            self.connection.execute(
                "DELETE FROM scenario_card_items WHERE scenario_id = ?", (scenario_id,),
            )
            self.connection.execute(
                "DELETE FROM scenario_advice_state WHERE scenario_id = ?", (scenario_id,),
            )
            self._replace_scenario_items_tx(scenario_id, items)
            self._insert_scenario_audit_tx(scenario_id, "updated", version, now, len(items), conditions_json)
            return version

    def set_scenario_card_enabled(
        self, scenario_id: str, expected_version: int, enabled: bool,
    ) -> int:
        if type(enabled) is not bool:
            raise ValueError("场景卡启用状态必须为布尔值")
        now = _iso(datetime.now(timezone.utc))
        with _immediate_transaction(self.connection):
            row = self.connection.execute(
                "SELECT version, enabled FROM scenario_cards WHERE scenario_id = ?", (scenario_id,),
            ).fetchone()
            if row is None or int(row["version"]) != expected_version:
                raise ValueError("场景卡已删除或版本已变化；请刷新后重试")
            if bool(row["enabled"]) == enabled:
                return expected_version
            version = expected_version + 1
            self.connection.execute(
                "UPDATE scenario_cards SET enabled = ?, version = ?, updated_at_utc = ? "
                "WHERE scenario_id = ? AND version = ?",
                (int(enabled), version, now, scenario_id, expected_version),
            )
            self.connection.execute(
                "DELETE FROM scenario_advice_state WHERE scenario_id = ?", (scenario_id,),
            )
            self._insert_scenario_audit_tx(
                scenario_id, "enabled" if enabled else "disabled", version, now, None, None,
            )
            return version

    def delete_scenario_card(
        self, scenario_id: str, expected_version: int, *, user_confirmed: bool,
    ) -> None:
        if type(user_confirmed) is not bool or not user_confirmed:
            raise ValueError("删除场景卡需要用户明确确认")
        now = _iso(datetime.now(timezone.utc))
        with _immediate_transaction(self.connection):
            row = self.connection.execute(
                "SELECT version FROM scenario_cards WHERE scenario_id = ?", (scenario_id,),
            ).fetchone()
            if row is None or int(row["version"]) != expected_version:
                raise ValueError("场景卡已删除或版本已变化；未执行删除")
            self._insert_scenario_audit_tx(
                scenario_id, "deleted", expected_version + 1, now, None, None,
            )
            self.connection.execute("DELETE FROM scenario_cards WHERE scenario_id = ?", (scenario_id,))

    def scenario_card_audit(self, scenario_id: str, limit: int = 100) -> list[dict[str, Any]]:
        amount = max(1, min(int(limit), 200))
        return [dict(row) for row in self.connection.execute(
            "SELECT * FROM scenario_card_audit WHERE scenario_id = ? "
            "ORDER BY occurred_at_utc DESC, event_id DESC LIMIT ?",
            (scenario_id, amount),
        )]

    def scenario_advice_settings(self) -> dict[str, bool]:
        with self._scenario_advice_connection(read_only=True) as connection:
            return self._scenario_advice_settings_from(connection)

    def read_only_ui_status(self) -> dict[str, Any]:
        """Return a bounded, field-level snapshot for the desktop status cards.

        Uses one short-lived query-only connection so a busy database degrades
        to unknown after the existing 300 ms read timeout instead of holding Tk.
        No paths, task bodies, or user content are selected.
        """
        result: dict[str, Any] = {
            "schema_version": None,
            "advice_settings": None,
            "active_advice_cards": None,
            "total_advice_cards": None,
            "pending_confirmations": None,
            "skills": None,
        }
        with self._scenario_advice_connection(read_only=True) as connection:
            try:
                result["schema_version"] = int(connection.execute("PRAGMA user_version").fetchone()[0])
            except (sqlite3.Error, TypeError, ValueError):
                pass
            try:
                row = connection.execute(
                    "SELECT paused, do_not_disturb FROM scenario_advice_settings WHERE singleton_id = 1"
                ).fetchone()
                if (row is not None
                        and all(type(row[key]) is int and row[key] in (0, 1)
                                for key in ("paused", "do_not_disturb"))):
                    result["advice_settings"] = {
                        "paused": bool(row["paused"]),
                        "do_not_disturb": bool(row["do_not_disturb"]),
                    }
            except sqlite3.Error as exc:
                if _is_sqlite_busy(exc):
                    return result
            try:
                row = connection.execute(
                    """SELECT COUNT(*),
                              COALESCE(SUM(CASE WHEN enabled = 1 AND proactive_enabled = 1
                                                THEN 1 ELSE 0 END), 0)
                       FROM scenario_cards"""
                ).fetchone()
                if (row is not None and type(row[0]) is int and row[0] >= 0
                        and type(row[1]) is int and row[1] >= 0 and row[1] <= row[0]):
                    result["total_advice_cards"] = row[0]
                    result["active_advice_cards"] = row[1]
            except sqlite3.Error as exc:
                if _is_sqlite_busy(exc):
                    return result
            try:
                row = connection.execute(
                    "SELECT COUNT(*) FROM coordination_jobs WHERE state IN ('waiting_authorization','waiting_approval')"
                ).fetchone()
                if row is not None and type(row[0]) is int and row[0] >= 0:
                    result["pending_confirmations"] = row[0]
            except sqlite3.Error as exc:
                if _is_sqlite_busy(exc):
                    return result
            try:
                values: dict[str, bool | None] = {}
                for row in connection.execute("SELECT skill_id, enabled FROM skills"):
                    state = row["enabled"]
                    values[str(row["skill_id"])] = bool(state) if type(state) is int and state in (0, 1) else None
                result["skills"] = values
            except sqlite3.Error as exc:
                if _is_sqlite_busy(exc):
                    return result
        return result

    @staticmethod
    def _scenario_advice_settings_from(connection: sqlite3.Connection) -> dict[str, bool]:
        row = connection.execute(
            "SELECT paused, do_not_disturb FROM scenario_advice_settings WHERE singleton_id = 1"
        ).fetchone()
        if row is None:
            return {"paused": True, "do_not_disturb": True}
        if any(type(row[key]) is not int or row[key] not in (0, 1)
               for key in ("paused", "do_not_disturb")):
            return {"paused": True, "do_not_disturb": True}
        return {"paused": bool(row["paused"]), "do_not_disturb": bool(row["do_not_disturb"])}

    def scenario_advice_enabled_count(self) -> int:
        with self._scenario_advice_connection(read_only=True) as connection:
            return int(connection.execute(
                "SELECT COUNT(*) FROM scenario_cards WHERE enabled = 1 AND proactive_enabled = 1"
            ).fetchone()[0])

    def set_scenario_proactive_enabled(self, scenario_id: str, enabled: bool) -> None:
        if type(enabled) is not bool:
            raise ValueError("主动建议开关必须为布尔值")
        now = _iso(datetime.now(timezone.utc))
        with self._scenario_advice_connection() as connection, _immediate_transaction(connection):
            row = connection.execute(
                "SELECT scenario_id FROM scenario_cards WHERE scenario_id = ?", (scenario_id,),
            ).fetchone()
            if row is None:
                raise ValueError("场景卡已删除；未修改主动建议设置")
            connection.execute(
                "UPDATE scenario_cards SET proactive_enabled = ? WHERE scenario_id = ?",
                (int(enabled), scenario_id),
            )
            if enabled:
                # Explicit opt-in starts a fresh observation window. Old
                # displayed/ignored state must not silently carry forward.
                connection.execute(
                    "DELETE FROM scenario_advice_state WHERE scenario_id = ?", (scenario_id,),
                )
            else:
                connection.execute(
                    "DELETE FROM scenario_advice_state WHERE scenario_id = ?", (scenario_id,),
                )
            connection.execute(
                "UPDATE scenario_advice_settings SET updated_at_utc = ? WHERE singleton_id = 1",
                (now,),
            )

    def set_scenario_advice_settings(
        self, *, paused: bool | None = None, do_not_disturb: bool | None = None,
    ) -> dict[str, bool]:
        if paused is not None and type(paused) is not bool:
            raise ValueError("全局暂停状态必须为布尔值")
        if do_not_disturb is not None and type(do_not_disturb) is not bool:
            raise ValueError("勿扰状态必须为布尔值")
        now = _iso(datetime.now(timezone.utc))
        with self._scenario_advice_connection() as connection, _immediate_transaction(connection):
            current = self._scenario_advice_settings_from(connection)
            if current["paused"] and current["do_not_disturb"]:
                row = connection.execute(
                    "SELECT paused, do_not_disturb FROM scenario_advice_settings WHERE singleton_id = 1"
                ).fetchone()
                if row is None or type(row["paused"]) is not int or type(row["do_not_disturb"]) is not int:
                    raise RuntimeError("情境建议设置记录缺失或损坏；保持暂停 / 勿扰默认状态")
            new_paused = current["paused"] if paused is None else paused
            new_dnd = current["do_not_disturb"] if do_not_disturb is None else do_not_disturb
            connection.execute(
                "UPDATE scenario_advice_settings SET paused = ?, do_not_disturb = ?, updated_at_utc = ? "
                "WHERE singleton_id = 1",
                (int(new_paused), int(new_dnd), now),
            )
            if new_dnd or new_paused:
                # A previously queued marker is not surfaced after the user
                # explicitly pauses or silences advice.
                connection.execute(
                    "UPDATE scenario_advice_state SET presented_signature = NULL, updated_at_utc = ?",
                    (now,),
                )
        return {"paused": new_paused, "do_not_disturb": new_dnd}

    def clear_scenario_advice_state(self) -> None:
        """Clear only transient advice dedup/snooze state, never cards or audit."""
        with self._scenario_advice_connection() as connection, _immediate_transaction(connection):
            connection.execute("DELETE FROM scenario_advice_state")

    def suppress_scenario_advice(
        self, scenario_id: str, expected_version: int, signature: str, *,
        mode: str, snooze_until_utc: str | None = None,
    ) -> None:
        if not _is_status_signature(signature):
            raise ValueError("情境状态签名无效")
        if mode not in {"ignore", "snooze"}:
            raise ValueError("不支持的情境提示操作")
        if mode == "snooze":
            try:
                until = datetime.fromisoformat(str(snooze_until_utc))
                now = datetime.now(timezone.utc)
                if until.tzinfo is None or not now < until <= now + timedelta(days=7):
                    raise ValueError
            except (TypeError, ValueError, OverflowError) as exc:
                raise ValueError("稍后提醒时间必须是未来 7 天内的带时区时间") from exc
            until_value: str | None = _iso(until.astimezone(timezone.utc))
        else:
            if snooze_until_utc is not None:
                raise ValueError("忽略操作不能包含到期时间")
            until_value = None
        now_value = _iso(datetime.now(timezone.utc))
        with self._scenario_advice_connection() as connection, _immediate_transaction(connection):
            card = connection.execute(
                "SELECT version, enabled, proactive_enabled FROM scenario_cards WHERE scenario_id = ?",
                (scenario_id,),
            ).fetchone()
            if (card is None or int(card["version"]) != expected_version
                    or not bool(card["enabled"]) or not bool(card["proactive_enabled"])):
                raise ValueError("场景卡版本或主动建议状态已变化；请刷新后重试")
            state = connection.execute(
                "SELECT card_version, observed_state, evidence_signature, ignored_signature, "
                "snoozed_signature, snooze_until_utc FROM scenario_advice_state WHERE scenario_id = ?",
                (scenario_id,),
            ).fetchone()
            if (state is None or int(state["card_version"]) != expected_version
                    or state["observed_state"] != "recommended"
                    or state["evidence_signature"] != signature):
                raise ValueError("当前建议已失效；请重新评估后再操作")
            ignored = signature if mode == "ignore" else state["ignored_signature"]
            snoozed = signature if mode == "snooze" else state["snoozed_signature"]
            snooze_until = until_value if mode == "snooze" else state["snooze_until_utc"]
            connection.execute(
                "UPDATE scenario_advice_state SET ignored_signature = ?, snoozed_signature = ?, "
                "snooze_until_utc = ?, presented_signature = NULL, updated_at_utc = ? WHERE scenario_id = ?",
                (ignored, snoozed, snooze_until, now_value, scenario_id),
            )

    def scenario_advice_suppression_state(
        self, scenario_id: str, expected_version: int, signature: str, *,
        connection: sqlite3.Connection | None = None,
        now: datetime | None = None,
    ) -> dict[str, str | None]:
        """Return only the current suppression enum for one advice signature."""
        if (not isinstance(scenario_id, str) or len(scenario_id) != 32
                or type(expected_version) is not int or expected_version < 1
                or not _is_status_signature(signature)):
            return {"state": "unknown", "snooze_until_utc": None}
        if connection is None:
            with self._scenario_advice_connection(read_only=True) as owned:
                return self.scenario_advice_suppression_state(
                    scenario_id, expected_version, signature, connection=owned, now=now,
                )
        row = connection.execute(
            """SELECT c.version, c.enabled, c.proactive_enabled, s.card_version,
                      s.observed_state, s.evidence_signature, s.ignored_signature,
                      s.snoozed_signature, s.snooze_until_utc
                 FROM scenario_cards AS c LEFT JOIN scenario_advice_state AS s
                   ON s.scenario_id = c.scenario_id WHERE c.scenario_id = ?""",
            (scenario_id,),
        ).fetchone()
        if (row is None or int(row["version"]) != expected_version
                or not bool(row["enabled"]) or not bool(row["proactive_enabled"])
                or row["card_version"] != expected_version
                or row["observed_state"] != "recommended"
                or row["evidence_signature"] != signature):
            return {"state": "stale", "snooze_until_utc": None}
        if row["ignored_signature"] == signature:
            return {"state": "ignored", "snooze_until_utc": None}
        if row["snoozed_signature"] == signature:
            raw_until = row["snooze_until_utc"]
            try:
                until = datetime.fromisoformat(str(raw_until))
                current = now or datetime.now(timezone.utc)
                if until.tzinfo is None or current.tzinfo is None:
                    raise ValueError
                until = until.astimezone(timezone.utc)
                current = current.astimezone(timezone.utc)
            except (TypeError, ValueError, OverflowError):
                return {"state": "unknown", "snooze_until_utc": None}
            if until > current:
                return {"state": "snoozed", "snooze_until_utc": _iso(until)}
        return {"state": "active", "snooze_until_utc": None}

    def restore_scenario_advice_suppression(
        self, scenario_id: str, expected_version: int, signature: str,
    ) -> None:
        """Restore one ignored/snoozed card only while its version/evidence still match."""
        if not _is_status_signature(signature):
            raise ValueError("情境状态签名无效")
        now_value = _iso(datetime.now(timezone.utc))
        with self._scenario_advice_connection() as connection, _immediate_transaction(connection):
            card = connection.execute(
                "SELECT version, enabled, proactive_enabled FROM scenario_cards WHERE scenario_id = ?",
                (scenario_id,),
            ).fetchone()
            state = connection.execute(
                "SELECT card_version, observed_state, evidence_signature FROM scenario_advice_state "
                "WHERE scenario_id = ?", (scenario_id,),
            ).fetchone()
            if (card is None or state is None or int(card["version"]) != expected_version
                    or not bool(card["enabled"]) or not bool(card["proactive_enabled"])
                    or int(state["card_version"]) != expected_version
                    or state["observed_state"] != "recommended"
                    or state["evidence_signature"] != signature):
                raise ValueError("情境卡版本或证据已变化；没有撤销旧状态，请重新评估")
            connection.execute(
                "UPDATE scenario_advice_state SET ignored_signature = NULL, snoozed_signature = NULL, "
                "snooze_until_utc = NULL, presented_signature = NULL, updated_at_utc = ? "
                "WHERE scenario_id = ?",
                (now_value, scenario_id),
            )

    def record_scenario_advice_evaluation(
        self, entries: list[dict[str, Any]], *, evaluated_at_utc: str,
    ) -> tuple[str, ...]:
        """Atomically deduplicate status transitions across LocalStore instances.

        Only bounded IDs, enum states, a one-way private-free SHA-256 digest,
        and UTC timestamps are persisted. A returned ID is a one-time display
        claim; the caller must render a generic in-app marker immediately.
        """
        try:
            evaluated_value = datetime.fromisoformat(evaluated_at_utc)
        except (TypeError, ValueError) as exc:
            raise ValueError("情境评估时间无效") from exc
        if evaluated_value.tzinfo is None:
            raise ValueError("情境评估时间必须包含时区")
        now = _iso(evaluated_value.astimezone(timezone.utc))
        if len(entries) > MAX_SCENARIO_CARDS:
            raise ValueError("情境建议评估数量超过上限")
        normalized: dict[str, dict[str, Any]] = {}
        allowed_states = {"recommended", "not_matched", "unknown", "unavailable", "attention", "caution", "disabled"}
        for entry in entries:
            scenario_id = entry.get("scenario_id")
            state = entry.get("state")
            signature = entry.get("signature")
            version = entry.get("version")
            if (not isinstance(scenario_id, str) or len(scenario_id) != 32
                    or type(version) is not int or version < 1
                    or state not in allowed_states or not _is_status_signature(signature)):
                raise ValueError("情境建议状态条目无效")
            normalized[scenario_id] = {
                "version": version, "state": state, "signature": signature,
                "eligible": entry.get("eligible") is True,
            }
        surfaced: list[str] = []
        with self._scenario_advice_connection() as connection, _immediate_transaction(connection):
            settings = self._scenario_advice_settings_from(connection)
            if settings["paused"]:
                return ()
            for scenario_id, entry in normalized.items():
                card = connection.execute(
                    "SELECT version, enabled, proactive_enabled FROM scenario_cards WHERE scenario_id = ?",
                    (scenario_id,),
                ).fetchone()
                if (card is None or int(card["version"]) != entry["version"]
                        or not bool(card["enabled"]) or not bool(card["proactive_enabled"])):
                    connection.execute(
                        "DELETE FROM scenario_advice_state WHERE scenario_id = ?", (scenario_id,),
                    )
                    continue
                state = str(entry["state"])
                if state == "recommended" and not entry["eligible"]:
                    state = "unknown"
                signature = str(entry["signature"])
                old = connection.execute(
                    "SELECT * FROM scenario_advice_state WHERE scenario_id = ?", (scenario_id,),
                ).fetchone()
                if old is not None and int(old["card_version"]) != entry["version"]:
                    old = None
                previous_state = str(old["observed_state"]) if old is not None else None
                previous_signature = str(old["evidence_signature"]) if old is not None and old["evidence_signature"] else None
                ignored_signature = old["ignored_signature"] if old is not None else None
                snoozed_signature = old["snoozed_signature"] if old is not None else None
                snooze_until = old["snooze_until_utc"] if old is not None else None
                presented_signature = old["presented_signature"] if old is not None else None
                transitioned = previous_state != "recommended" and state == "recommended"
                signature_changed = previous_signature is not None and previous_signature != signature
                snooze_expired = bool(
                    old is not None
                    and previous_state == "recommended"
                    and previous_signature == signature
                    and snoozed_signature == signature
                    and snooze_until is not None
                    and str(snooze_until) <= now
                )
                should_surface = (
                    state == "recommended" and entry["eligible"]
                    and (old is None or transitioned or signature_changed or snooze_expired)
                )
                if state != "recommended":
                    presented_signature = None
                is_snoozed = bool(
                    snoozed_signature == signature and snooze_until
                    and str(snooze_until) > now
                )
                if settings["do_not_disturb"] or ignored_signature == signature or is_snoozed:
                    should_surface = False
                if presented_signature == signature:
                    should_surface = False
                if should_surface:
                    # Claim in the same write transaction: a second process
                    # observing this same edge cannot display it again.
                    presented_signature = signature
                    surfaced.append(scenario_id)
                elif settings["do_not_disturb"]:
                    presented_signature = None
                connection.execute(
                    """INSERT INTO scenario_advice_state
                       (scenario_id, card_version, observed_state, evidence_signature,
                        presented_signature, ignored_signature,
                        snoozed_signature, snooze_until_utc, updated_at_utc)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                       ON CONFLICT(scenario_id) DO UPDATE SET
                         card_version=excluded.card_version,
                         observed_state=excluded.observed_state,
                         evidence_signature=excluded.evidence_signature,
                         presented_signature=excluded.presented_signature,
                         ignored_signature=excluded.ignored_signature,
                         snoozed_signature=excluded.snoozed_signature,
                         snooze_until_utc=excluded.snooze_until_utc,
                         updated_at_utc=excluded.updated_at_utc""",
                    (scenario_id, entry["version"], state, signature, presented_signature,
                     ignored_signature, snoozed_signature, snooze_until, now),
                )
        return tuple(surfaced)

    def scenario_advice_state(self, scenario_id: str) -> dict[str, Any] | None:
        with self._scenario_advice_connection(read_only=True) as connection:
            row = connection.execute(
                "SELECT scenario_id, card_version, observed_state, evidence_signature, "
                "presented_signature, ignored_signature, snoozed_signature, snooze_until_utc, updated_at_utc "
                "FROM scenario_advice_state WHERE scenario_id = ?", (scenario_id,),
            ).fetchone()
            return dict(row) if row is not None else None

    def revalidate_scenario_advice_presentations(
        self, entries: list[dict[str, object]],
    ) -> tuple[dict[str, bool], tuple[str, ...], int]:
        """Read current reminder controls and validate claimed cards, bounded to 12."""
        if len(entries) > MAX_SCENARIO_CARDS:
            raise ValueError("情境提示复核数量超过上限")
        normalized: dict[str, tuple[int, str]] = {}
        for entry in entries:
            scenario_id = entry.get("scenario_id")
            version = entry.get("version")
            signature = entry.get("signature")
            if (not isinstance(scenario_id, str) or len(scenario_id) != 32
                    or type(version) is not int or version < 1
                    or not _is_status_signature(signature)):
                raise ValueError("情境提示复核条目无效")
            normalized[scenario_id] = (version, str(signature))

        with self._scenario_advice_connection(read_only=True) as connection:
            connection.execute("BEGIN")
            settings = self._scenario_advice_settings_from(connection)
            active_count = int(connection.execute(
                "SELECT COUNT(*) FROM (SELECT 1 FROM scenario_cards "
                "WHERE enabled = 1 AND proactive_enabled = 1 LIMIT ?) ",
                (MAX_SCENARIO_CARDS,),
            ).fetchone()[0])
            if settings["paused"] or settings["do_not_disturb"]:
                return settings, (), active_count
            current: list[str] = []
            for scenario_id, (version, signature) in normalized.items():
                row = connection.execute(
                    """SELECT c.version, c.enabled, c.proactive_enabled,
                              s.card_version, s.observed_state, s.evidence_signature,
                              s.presented_signature
                         FROM scenario_cards AS c
                         JOIN scenario_advice_state AS s ON s.scenario_id = c.scenario_id
                        WHERE c.scenario_id = ?""",
                    (scenario_id,),
                ).fetchone()
                if row is None:
                    continue
                if (type(row["version"]) is not int or row["version"] != version
                        or row["card_version"] != version
                        or row["enabled"] != 1 or row["proactive_enabled"] != 1
                        or row["observed_state"] != "recommended"
                        or row["evidence_signature"] != signature
                        or row["presented_signature"] != signature):
                    continue
                current.append(scenario_id)
            return settings, tuple(current), active_count

    def _replace_scenario_items_tx(
        self, scenario_id: str, items: list[tuple[str, str]],
    ) -> None:
        for order, (target_type, target_id) in enumerate(items):
            self.connection.execute(
                """INSERT INTO scenario_card_items
                   (scenario_id, item_order, target_type, target_id) VALUES (?, ?, ?, ?)""",
                (scenario_id, order, target_type, target_id),
            )

    def _insert_scenario_audit_tx(
        self, scenario_id: str, action: str, version: int, occurred_at: str,
        item_count: int | None, conditions_json: str | None,
    ) -> None:
        # Audit fields deliberately exclude the user-entered name, description,
        # target display strings, paths, and condition values.
        details = {
            "item_count": item_count,
            "condition_count": _scenario_condition_count(conditions_json),
        }
        self.connection.execute(
            """INSERT INTO scenario_card_audit
               (scenario_id, action, version, occurred_at_utc, details_json)
               VALUES (?, ?, ?, ?, ?)""",
            (scenario_id, action, version, occurred_at,
             json.dumps(details, ensure_ascii=False, sort_keys=True)),
        )

    def create_workspace_run(
        self, *, run_id: str, task_id: str, workspace_id: str,
        expected_version: int, workspace_name: str,
        items: list[dict[str, Any]],
    ) -> None:
        timestamp = _iso(datetime.now(timezone.utc))
        with self._file_authorization_mutation():
            workspace = self.workspace(workspace_id)
            if (workspace is None or not bool(workspace["enabled"])
                    or int(workspace["version"]) != expected_version):
                raise ValueError("工作空间已停用或在生成预览时发生变化；请重新预览")
            self.connection.execute(
                """INSERT INTO workspace_runs
                   (run_id, task_id, workspace_id, workspace_name, workspace_version,
                    state, created_at_utc, summary_json)
                   VALUES (?, ?, ?, ?, ?, 'awaiting_authorization', ?, '{}')""",
                (run_id, task_id, workspace_id, workspace_name, expected_version, timestamp),
            )
            for index, item in enumerate(items):
                self.connection.execute(
                    """INSERT INTO workspace_run_items
                       (run_id, item_index, target_type, target_id, display_name,
                        target_path, state, result_category, result_detail)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (run_id, index, item["target_type"], item["target_id"],
                     item["display_name"], item["target_path"], item["state"],
                     item.get("result_category"), item.get("result_detail", "")),
                )

    def workspace_run(self, run_id: str) -> sqlite3.Row | None:
        return self.connection.execute(
            "SELECT * FROM workspace_runs WHERE run_id = ?", (run_id,),
        ).fetchone()

    def workspace_runs(
        self, workspace_id: str | None = None, limit: int = 50,
    ) -> list[sqlite3.Row]:
        if workspace_id is None:
            return list(self.connection.execute(
                "SELECT * FROM workspace_runs ORDER BY created_at_utc DESC, run_id DESC LIMIT ?",
                (limit,),
            ))
        return list(self.connection.execute(
            """SELECT * FROM workspace_runs WHERE workspace_id = ?
               ORDER BY created_at_utc DESC, run_id DESC LIMIT ?""",
            (workspace_id, limit),
        ))

    def workspace_run_by_task(self, task_id: str) -> sqlite3.Row | None:
        return self.connection.execute(
            "SELECT * FROM workspace_runs WHERE task_id = ?", (task_id,),
        ).fetchone()

    def workspace_run_items(self, run_id: str) -> list[sqlite3.Row]:
        return list(self.connection.execute(
            "SELECT * FROM workspace_run_items WHERE run_id = ? ORDER BY item_index", (run_id,),
        ))

    def update_workspace_run(
        self, run_id: str, state: str, *, started: bool = False, ended: bool = False,
        confirmed: bool = False, cancellation_requested: bool | None = None,
        summary: Mapping[str, Any] | None = None,
    ) -> None:
        timestamp = _iso(datetime.now(timezone.utc))
        fields = ["state = ?"]
        values: list[Any] = [state]
        if confirmed:
            fields.append("confirmed_at_utc = ?")
            values.append(timestamp)
        if started:
            fields.append("started_at_utc = ?")
            values.append(timestamp)
        if ended:
            fields.append("ended_at_utc = ?")
            values.append(timestamp)
        if cancellation_requested is not None:
            fields.append("cancellation_requested = ?")
            values.append(int(cancellation_requested))
        if summary is not None:
            fields.append("summary_json = ?")
            values.append(json.dumps(dict(summary), ensure_ascii=False, sort_keys=True))
        values.append(run_id)
        with self.connection:
            cursor = self.connection.execute(
                f"UPDATE workspace_runs SET {', '.join(fields)} WHERE run_id = ?", values,
            )
            if cursor.rowcount != 1:
                raise ValueError("工作空间运行记录不存在")

    def update_workspace_run_item(
        self, run_id: str, item_index: int, state: str, *,
        child_task_id: str | None = None,
        request_submitted: bool | None = None,
        process_confirmed_running: bool | None = None,
        result_category: str | None = None, result_detail: str = "",
    ) -> None:
        with self.connection:
            cursor = self.connection.execute(
                """UPDATE workspace_run_items SET state = ?, child_task_id = COALESCE(?, child_task_id),
                       request_submitted = ?, process_confirmed_running = ?,
                       result_category = ?, result_detail = ?
                   WHERE run_id = ? AND item_index = ?""",
                (state, child_task_id, None if request_submitted is None else int(request_submitted),
                 None if process_confirmed_running is None else int(process_confirmed_running),
                 result_category, result_detail[:1000], run_id, item_index),
            )
            if cursor.rowcount != 1:
                raise ValueError("工作空间运行项目不存在")

    def add_favorite(self, target_type: str, target_id: str, label: str) -> int:
        timestamp = _iso(datetime.now(timezone.utc))
        with self.connection:
            cursor = self.connection.execute(
                """INSERT INTO favorites
                   (target_type, target_id, label, enabled, sort_order, created_at_utc, updated_at_utc)
                   VALUES (?, ?, ?, 1,
                       COALESCE((SELECT MAX(sort_order) + 1 FROM favorites), 0), ?, ?)""",
                (target_type, target_id, label, timestamp, timestamp),
            )
            self._insert_permission_audit(
                task_id=None, skill_id="workspace.launch", permission="favorite.configuration",
                target_id=None, action="favorite_added", decision="completed",
                reason="用户添加快捷入口；收藏本身不授予执行权限",
                occurred_at_utc=timestamp,
                details={"favorite_id": int(cursor.lastrowid), "target_type": target_type},
            )
            return int(cursor.lastrowid)

    def favorites(self, *, limit: int | None = None) -> list[sqlite3.Row]:
        limit_sql, params = _sql_limit(limit)
        return list(self.connection.execute(
            "SELECT * FROM favorites ORDER BY sort_order, favorite_id" + limit_sql,
            params,
        ))

    def favorite_for_target(self, target_type: str, target_id: str) -> sqlite3.Row | None:
        """Read one known built-in favorite without depending on a capped list."""
        return self.connection.execute(
            """SELECT * FROM favorites WHERE target_type = ? AND target_id = ?""",
            (target_type, str(target_id)),
        ).fetchone()

    def favorite_count(self) -> int:
        """Return a bounded aggregate used to explain catalog truncation."""
        return int(self.connection.execute(
            "SELECT COUNT(*) FROM favorites",
        ).fetchone()[0])

    def quick_command_application_targets(
        self, *, pinned_target_ids: list[str], limit: int,
    ) -> list[sqlite3.Row]:
        """Load favorite IDs first, then fill only the remaining bounded page."""
        limit = _quick_command_limit(limit)
        pinned_target_ids = pinned_target_ids[:limit]
        pinned_rows: list[sqlite3.Row] = []
        if pinned_target_ids:
            placeholders = ",".join("?" for _ in pinned_target_ids)
            pinned_rows = list(self.connection.execute(
                f"""SELECT target.*, favorite.favorite_id AS quick_favorite_id,
                           favorite.enabled AS quick_favorite_enabled,
                           favorite.sort_order AS quick_favorite_order
                      FROM favorites AS favorite
                      JOIN application_targets AS target
                        ON favorite.target_type = 'application'
                       AND favorite.target_id = CAST(target.id AS TEXT)
                     WHERE favorite.target_id IN ({placeholders})
                     ORDER BY favorite.sort_order, favorite.favorite_id LIMIT ?""",
                (*pinned_target_ids, limit),
            ))
        remaining = max(0, limit - len(pinned_rows))
        if not remaining:
            return pinned_rows
        normal_rows = self.connection.execute(
            """SELECT target.*, NULL AS quick_favorite_id,
                      NULL AS quick_favorite_enabled, NULL AS quick_favorite_order
                 FROM application_targets AS target
                WHERE NOT EXISTS (
                    SELECT 1 FROM favorites AS favorite
                     WHERE favorite.target_type = 'application'
                       AND favorite.target_id = CAST(target.id AS TEXT)
                )
                ORDER BY target.display_name COLLATE NOCASE, target.id LIMIT ?""",
            (remaining,),
        )
        return [*pinned_rows, *normal_rows]

    def quick_command_file_directories(
        self, *, pinned_target_ids: list[str], limit: int,
    ) -> list[dict[str, Any]]:
        """Load favorite IDs first, then fill only the remaining bounded page."""
        limit = _quick_command_limit(limit)
        pinned_target_ids = pinned_target_ids[:limit]
        pinned_rows: list[sqlite3.Row] = []
        if pinned_target_ids:
            placeholders = ",".join("?" for _ in pinned_target_ids)
            pinned_rows = list(self.connection.execute(
                f"""SELECT target.*, favorite.favorite_id AS quick_favorite_id,
                           favorite.enabled AS quick_favorite_enabled,
                           favorite.sort_order AS quick_favorite_order
                      FROM favorites AS favorite
                      JOIN file_directories AS target
                        ON favorite.target_type = 'directory'
                       AND favorite.target_id = CAST(target.id AS TEXT)
                     WHERE favorite.target_id IN ({placeholders})
                     ORDER BY favorite.sort_order, favorite.favorite_id LIMIT ?""",
                (*pinned_target_ids, limit),
            ))
        remaining = max(0, limit - len(pinned_rows))
        normal_rows = []
        if remaining:
            normal_rows = list(self.connection.execute(
                """SELECT target.*, NULL AS quick_favorite_id,
                          NULL AS quick_favorite_enabled, NULL AS quick_favorite_order
                     FROM file_directories AS target
                    WHERE NOT EXISTS (
                        SELECT 1 FROM favorites AS favorite
                         WHERE favorite.target_type = 'directory'
                           AND favorite.target_id = CAST(target.id AS TEXT)
                    )
                    ORDER BY target.canonical_path COLLATE NOCASE, target.id LIMIT ?""",
                (remaining,),
            ))
        result: list[dict[str, Any]] = []
        for row in (*pinned_rows, *normal_rows):
            grants = self.connection.execute(
                """SELECT skill_id, permission, recursive, enabled
                     FROM file_directory_grants WHERE directory_id = ? ORDER BY permission""",
                (row["id"],),
            ).fetchall()
            result.append({**dict(row), "grants": [dict(item) for item in grants]})
        return result

    def quick_command_workspaces(
        self, *, pinned_target_ids: list[str], limit: int,
    ) -> list[sqlite3.Row]:
        """Load favorite IDs first, then fill only the remaining bounded page."""
        limit = _quick_command_limit(limit)
        pinned_target_ids = pinned_target_ids[:limit]
        pinned_rows: list[sqlite3.Row] = []
        if pinned_target_ids:
            placeholders = ",".join("?" for _ in pinned_target_ids)
            pinned_rows = list(self.connection.execute(
                f"""SELECT target.*, favorite.favorite_id AS quick_favorite_id,
                           favorite.enabled AS quick_favorite_enabled,
                           favorite.sort_order AS quick_favorite_order
                      FROM favorites AS favorite
                      JOIN workspaces AS target
                        ON favorite.target_type = 'workspace'
                       AND favorite.target_id = target.workspace_id
                     WHERE favorite.target_id IN ({placeholders})
                     ORDER BY favorite.sort_order, favorite.favorite_id LIMIT ?""",
                (*pinned_target_ids, limit),
            ))
        remaining = max(0, limit - len(pinned_rows))
        if not remaining:
            return pinned_rows
        normal_rows = self.connection.execute(
            """SELECT target.*, NULL AS quick_favorite_id,
                      NULL AS quick_favorite_enabled, NULL AS quick_favorite_order
                 FROM workspaces AS target
                WHERE NOT EXISTS (
                    SELECT 1 FROM favorites AS favorite
                     WHERE favorite.target_type = 'workspace'
                       AND favorite.target_id = target.workspace_id
                )
                ORDER BY target.name COLLATE NOCASE, target.workspace_id LIMIT ?""",
            (remaining,),
        )
        return [*pinned_rows, *normal_rows]

    def quick_command_workflows(self, *, limit: int) -> list[sqlite3.Row]:
        """Load a bounded workflow target page for the command-center snapshot."""
        value = max(0, min(int(limit), QUICK_COMMAND_TARGET_LIMIT + 1))
        return list(self.connection.execute(
            """SELECT workflow_id, name, version, enabled, authorized_version
                 FROM workflows
                WHERE deleted_at_utc IS NULL
                ORDER BY name COLLATE NOCASE, workflow_id LIMIT ?""",
            (value,),
        ))

    def set_favorite_enabled(self, favorite_id: int, enabled: bool) -> None:
        timestamp = _iso(datetime.now(timezone.utc))
        with self.connection:
            previous = self.connection.execute(
                "SELECT target_type FROM favorites WHERE favorite_id = ?", (favorite_id,),
            ).fetchone()
            cursor = self.connection.execute(
                "UPDATE favorites SET enabled = ?, updated_at_utc = ? WHERE favorite_id = ?",
                (int(enabled), timestamp, favorite_id),
            )
            if cursor.rowcount != 1:
                raise ValueError("收藏入口不存在")
            self._insert_permission_audit(
                task_id=None, skill_id="workspace.launch", permission="favorite.configuration",
                target_id=None, action="favorite_enabled" if enabled else "favorite_disabled",
                decision="enabled" if enabled else "disabled",
                reason="用户更改快捷入口状态；实际执行仍由底层权限控制",
                occurred_at_utc=timestamp,
                details={"favorite_id": favorite_id, "target_type": previous["target_type"]},
            )

    def reorder_favorites(self, favorite_ids: list[int]) -> None:
        if len(favorite_ids) != len(set(favorite_ids)):
            raise ValueError("收藏排序包含重复项目")
        with self.connection:
            present = {int(row[0]) for row in self.connection.execute(
                "SELECT favorite_id FROM favorites"
            )}
            if set(favorite_ids) != present:
                raise ValueError("收藏列表已发生变化；请刷新后重试排序")
            timestamp = _iso(datetime.now(timezone.utc))
            self.connection.executemany(
                "UPDATE favorites SET sort_order = ?, updated_at_utc = ? WHERE favorite_id = ?",
                [(index, timestamp, favorite_id) for index, favorite_id in enumerate(favorite_ids)],
            )

    def delete_favorite(self, favorite_id: int) -> None:
        with self.connection:
            previous = self.connection.execute(
                "SELECT target_type FROM favorites WHERE favorite_id = ?", (favorite_id,),
            ).fetchone()
            cursor = self.connection.execute(
                "DELETE FROM favorites WHERE favorite_id = ?", (favorite_id,),
            )
            if cursor.rowcount != 1:
                raise ValueError("收藏入口不存在")
            self._insert_permission_audit(
                task_id=None, skill_id="workspace.launch", permission="favorite.configuration",
                target_id=None, action="favorite_deleted", decision="deleted",
                reason="用户删除快捷入口；未影响目标权限或运行记录",
                occurred_at_utc=_iso(datetime.now(timezone.utc)),
                details={"favorite_id": favorite_id, "target_type": previous["target_type"]},
            )

    def create_file_operation_plan(
        self,
        plan_id: str,
        task_id: str,
        directory_id: int,
        items: list[Mapping[str, Any]],
        *,
        operation: str = "rename",
        plan_version: int = 1,
        state: str = "awaiting_authorization",
        source_task_id: str | None = None,
        created_at: datetime | None = None,
    ) -> None:
        if operation not in {"rename", "organize_preview"}:
            raise ValueError("unsupported file operation plan")
        timestamp = _iso(created_at or datetime.now(timezone.utc))
        with self.connection:
            self.connection.execute(
                """INSERT INTO file_operation_plans (
                       plan_id, task_id, directory_id, operation, plan_version, state,
                       source_task_id, created_at_utc
                   ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (plan_id, task_id, directory_id, operation, plan_version, state,
                 source_task_id, timestamp),
            )
            for item in items:
                self.connection.execute(
                    """INSERT INTO file_operation_items (
                           task_id, item_index, source_path, destination_path,
                           source_identity_json, parent_identity_json, preflight_state,
                           preflight_details_json, state, result_json
                       ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        task_id, int(item["item_index"]), str(item["source_path"]),
                        str(item["destination_path"]),
                        json.dumps(dict(item["source_identity"]), sort_keys=True),
                        json.dumps(dict(item["parent_identity"]), sort_keys=True),
                        str(item["preflight_state"]),
                        json.dumps(dict(item.get("preflight_details", {})), ensure_ascii=False, sort_keys=True),
                        str(item.get("state", "pending")),
                        json.dumps(dict(item.get("result", {})), ensure_ascii=False, sort_keys=True),
                    ),
                )

    def file_operation_plan(self, task_id: str) -> sqlite3.Row | None:
        return self.connection.execute(
            "SELECT * FROM file_operation_plans WHERE task_id = ?", (task_id,),
        ).fetchone()

    def file_operation_plan_by_id(self, plan_id: str) -> sqlite3.Row | None:
        return self.connection.execute(
            "SELECT * FROM file_operation_plans WHERE plan_id = ?", (plan_id,),
        ).fetchone()

    def list_file_operation_plans(self, limit: int = 100) -> list[sqlite3.Row]:
        return list(self.connection.execute(
            """SELECT * FROM file_operation_plans ORDER BY created_at_utc DESC, plan_id DESC LIMIT ?""",
            (limit,),
        ))

    def file_operation_items(self, task_id: str) -> list[sqlite3.Row]:
        return list(self.connection.execute(
            "SELECT * FROM file_operation_items WHERE task_id = ? ORDER BY item_index", (task_id,),
        ))

    def update_file_plan(
        self,
        task_id: str,
        state: str,
        *,
        summary: Mapping[str, Any] | None = None,
        confirmed: bool = False,
        started: bool = False,
        ended: bool = False,
    ) -> None:
        timestamp = _iso(datetime.now(timezone.utc))
        fields = ["state = ?"]
        values: list[object] = [state]
        if summary is not None:
            fields.append("summary_json = ?")
            values.append(json.dumps(dict(summary), ensure_ascii=False, sort_keys=True))
        if confirmed:
            fields.append("confirmed_at_utc = ?")
            values.append(timestamp)
        if started:
            fields.append("started_at_utc = ?")
            values.append(timestamp)
        if ended:
            fields.append("ended_at_utc = ?")
            values.append(timestamp)
        values.append(task_id)
        with self.connection:
            cursor = self.connection.execute(
                f"UPDATE file_operation_plans SET {', '.join(fields)} WHERE task_id = ?",
                values,
            )
            if cursor.rowcount != 1:
                raise ValueError("文件操作计划不存在")

    def record_file_item_result(
        self,
        task_id: str,
        item_index: int,
        state: str,
        result: Mapping[str, Any],
        *,
        event_name: str,
    ) -> None:
        allowed = {"succeeded", "failed", "not_attempted", "unknown", "safe_to_retry", "needs_manual"}
        if state not in allowed:
            raise ValueError("unsupported file item result state")
        timestamp = _iso(datetime.now(timezone.utc))
        encoded = json.dumps(dict(result), ensure_ascii=False, sort_keys=True)
        with self.connection:
            task = self.connection.execute(
                "SELECT status FROM tasks WHERE task_id = ?", (task_id,),
            ).fetchone()
            row = self.connection.execute(
                "SELECT state FROM file_operation_items WHERE task_id = ? AND item_index = ?",
                (task_id, item_index),
            ).fetchone()
            if row is None:
                raise ValueError("文件操作计划项不存在")
            previous = str(row["state"])
            self.connection.execute(
                """UPDATE file_operation_items SET state = ?, result_json = ?
                   WHERE task_id = ? AND item_index = ?""",
                (state, encoded, task_id, item_index),
            )
            self._insert_task_event(
                task_id, str(task["status"]) if task is not None else None,
                str(task["status"]) if task is not None else "unknown", event_name, timestamp,
                {"item_index": item_index, "previous_item_state": previous,
                 "item_state": state, "result": dict(result)},
            )

    def record_file_recovery(
        self,
        task_id: str,
        item_index: int,
        state: str,
        details: Mapping[str, Any],
    ) -> None:
        if state not in {"completed", "safe_to_retry", "needs_manual"}:
            raise ValueError("unsupported file recovery state")
        timestamp = _iso(datetime.now(timezone.utc))
        item_state = "succeeded" if state == "completed" else state
        with self.connection:
            self.connection.execute(
                "UPDATE file_operation_items SET state = ?, result_json = ? WHERE task_id = ? AND item_index = ?",
                (item_state, json.dumps(dict(details), ensure_ascii=False, sort_keys=True), task_id, item_index),
            )
            self.connection.execute(
                """INSERT INTO file_recovery_records (
                       task_id, item_index, observed_at_utc, recovery_state, details_json
                   ) VALUES (?, ?, ?, ?, ?)""",
                (task_id, item_index, timestamp, state,
                 json.dumps(dict(details), ensure_ascii=False, sort_keys=True)),
            )
            self._insert_task_event(
                task_id, "failed", "failed", "file_recovery_inspected", timestamp,
                {"item_index": item_index, "recovery_state": state, **dict(details)},
            )

    def create_task(
        self,
        task_id: str,
        skill_id: str,
        *,
        origin: str,
        target_id: int | None = None,
        target_path: str | None = None,
        created_at: datetime | None = None,
    ) -> None:
        if origin not in {"user", "assistant_background"}:
            raise ValueError(f"unsupported task origin: {origin}")
        timestamp = _iso(created_at or datetime.now(timezone.utc))
        try:
            with self.connection:
                if target_id is not None:
                    active = self.connection.execute(
                        """SELECT task_id FROM tasks WHERE target_id = ?
                           AND status IN ('pending', 'awaiting_authorization', 'running') LIMIT 1""",
                        (target_id,),
                    ).fetchone()
                    if active is not None:
                        raise ValueError("该应用已有待执行或运行中的启动任务")
                self.connection.execute(
                    """INSERT INTO tasks (
                           task_id, skill_id, target_id, origin, status,
                           authorization_decision, target_path, created_at_utc
                       ) VALUES (?, ?, ?, ?, 'pending', 'pending', ?, ?)""",
                    (task_id, skill_id, target_id, origin, target_path, timestamp),
                )
                self._insert_task_event(
                    task_id, None, "pending", "task_created", timestamp,
                    {"skill_id": skill_id, "origin": origin, "target_id": target_id},
                )
        except sqlite3.IntegrityError as exc:
            if "coordination_queue_full" in str(exc):
                raise ValueError(
                    "本地任务队列已满（含用户任务保护名额）；任务未创建，也未执行，请先处理现有队列。"
                ) from exc
            raise

    def create_window_switch_task(
        self, task_id: str, identity_digest: str,
        created_at: datetime | None = None,
    ) -> None:
        """Create one active request per ephemeral target identity atomically.

        Only a digest is placed in the existing target_path column; window titles,
        HWNDs, PIDs, and executable paths are never persisted. BEGIN IMMEDIATE
        serializes this duplicate check across independent processes.
        """
        if (len(identity_digest) != 64
                or any(character not in "0123456789abcdef" for character in identity_digest)):
            raise ValueError("窗口身份摘要无效")
        target_marker = f"window:{identity_digest}"
        timestamp = _iso(created_at or datetime.now(timezone.utc))
        connection = self.connection
        connection.execute("BEGIN IMMEDIATE")
        try:
            active = connection.execute(
                """SELECT task_id FROM tasks
                   WHERE skill_id = 'desktop.window.switch' AND target_path = ?
                     AND status IN ('pending', 'awaiting_authorization', 'running')
                   LIMIT 1""",
                (target_marker,),
            ).fetchone()
            if active is not None:
                raise ValueError("该窗口已有待执行或运行中的切换请求")
            connection.execute(
                """INSERT INTO tasks (
                       task_id, skill_id, target_id, origin, status,
                       authorization_decision, target_path, created_at_utc
                   ) VALUES (?, 'desktop.window.switch', NULL, 'user', 'awaiting_authorization',
                             'pending', ?, ?)""",
                (task_id, target_marker, timestamp),
            )
            self._insert_task_event(
                task_id, None, "awaiting_authorization", "window_switch_confirmation_requested", timestamp,
                {"skill_id": "desktop.window.switch", "origin": "user",
                 "operation": "activate_selected_window"},
            )
            connection.commit()
        except BaseException:
            connection.rollback()
            raise

    def transition_task(
        self,
        task_id: str,
        new_status: str,
        *,
        event_name: str,
        details: Mapping[str, Any] | None = None,
        authorization_decision: str | None = None,
        result: Mapping[str, Any] | None = None,
        failure_reason: str | None = None,
        occurred_at: datetime | None = None,
    ) -> None:
        if new_status not in TASK_STATUSES:
            raise ValueError(f"unsupported task status: {new_status}")
        timestamp = _iso(occurred_at or datetime.now(timezone.utc))
        with self.connection:
            current = self.connection.execute(
                "SELECT status FROM tasks WHERE task_id = ?", (task_id,)
            ).fetchone()
            if current is None:
                raise ValueError(f"未找到任务 id={task_id}")
            previous = str(current["status"])
            if new_status not in TASK_TRANSITIONS[previous]:
                raise ValueError(f"不允许任务状态从 {previous} 转为 {new_status}")

            fields = ["status = ?"]
            values: list[object] = [new_status]
            if authorization_decision is not None:
                fields.append("authorization_decision = ?")
                values.append(authorization_decision)
            if new_status == "running":
                fields.append("started_at_utc = ?")
                values.append(timestamp)
            if new_status in {"completed", "failed", "cancelled"}:
                fields.append("ended_at_utc = ?")
                values.append(timestamp)
            if result is not None:
                fields.append("result_json = ?")
                values.append(json.dumps(dict(result), ensure_ascii=False, sort_keys=True))
            if failure_reason is not None:
                fields.append("failure_reason = ?")
                values.append(failure_reason[:2000])
            values.append(task_id)
            self.connection.execute(
                f"UPDATE tasks SET {', '.join(fields)} WHERE task_id = ?", values
            )
            self._insert_task_event(
                task_id, previous, new_status, event_name, timestamp, details or {},
            )

    def get_task(self, task_id: str) -> sqlite3.Row | None:
        return self.connection.execute("SELECT * FROM tasks WHERE task_id = ?", (task_id,)).fetchone()

    def list_tasks(self, limit: int = 50) -> list[sqlite3.Row]:
        return list(self.connection.execute(
            "SELECT * FROM tasks ORDER BY created_at_utc DESC, task_id DESC LIMIT ?", (limit,)
        ))

    def task_events(self, task_id: str) -> list[sqlite3.Row]:
        return list(self.connection.execute(
            "SELECT * FROM task_events WHERE task_id = ? ORDER BY occurred_at_utc, id",
            (task_id,),
        ))

    def permission_audit(self, limit: int = 100) -> list[sqlite3.Row]:
        return list(self.connection.execute(
            "SELECT * FROM permission_audit ORDER BY occurred_at_utc DESC, id DESC LIMIT ?",
            (limit,),
        ))

    def record_permission_decision(
        self,
        *,
        task_id: str | None,
        skill_id: str,
        permission: str,
        target_id: int | None,
        action: str,
        decision: str,
        reason: str,
        details: Mapping[str, Any] | None = None,
        occurred_at: datetime | None = None,
    ) -> None:
        timestamp = _iso(occurred_at or datetime.now(timezone.utc))
        with self.connection:
            self._insert_permission_audit(
                task_id=task_id, skill_id=skill_id, permission=permission,
                target_id=target_id, action=action, decision=decision, reason=reason,
                occurred_at_utc=timestamp, details=details or {},
            )

    def _insert_permission_audit(
        self,
        *,
        task_id: str | None,
        skill_id: str,
        permission: str,
        target_id: int | None,
        action: str,
        decision: str,
        reason: str,
        occurred_at_utc: str,
        details: Mapping[str, Any],
    ) -> None:
        self.connection.execute(
            """INSERT INTO permission_audit (
                   task_id, skill_id, permission, target_id, action,
                   decision, reason, occurred_at_utc, details_json
               ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                task_id, skill_id, permission, target_id, action, decision,
                reason[:1000], occurred_at_utc,
                json.dumps(dict(details), ensure_ascii=False, sort_keys=True),
            ),
        )

    def _insert_task_event(
        self,
        task_id: str,
        previous_status: str | None,
        status: str,
        event_name: str,
        occurred_at_utc: str,
        details: Mapping[str, Any],
    ) -> None:
        self.connection.execute(
            """INSERT INTO task_events (
                   task_id, previous_status, status, event_name, occurred_at_utc, details_json
               ) VALUES (?, ?, ?, ?, ?, ?)""",
            (
                task_id, previous_status, status, event_name, occurred_at_utc,
                json.dumps(dict(details), ensure_ascii=False, sort_keys=True),
            ),
        )

    def sample_count(self) -> int:
        return int(self.connection.execute("SELECT COUNT(*) FROM samples").fetchone()[0])

    def close(self) -> None:
        self.connection.close()

    def __enter__(self) -> "LocalStore":
        return self

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        self.close()


def _required_text(value: object, name: str) -> str:
    result = str(value).strip()
    if not result:
        raise ValueError(f"{name} 不能为空")
    return result


def _validate_provenance(value: str) -> None:
    if value not in PROVENANCE:
        raise ValueError(f"unsupported provenance: {value}")


def _validate_confidence(value: float | None) -> None:
    if value is not None and not 0.0 <= float(value) <= 1.0:
        raise ValueError("可信程度数值必须在 0 到 1 之间，或留空表示未量化")


def _validate_scenario_card_fields(
    scenario_id: str, name: str, description: str, conditions_json: str,
    items: list[tuple[str, str]],
) -> None:
    if (not isinstance(scenario_id, str) or len(scenario_id) != 32
            or any(char not in "0123456789abcdef" for char in scenario_id)):
        raise ValueError("场景卡 ID 格式无效")
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 48:
        raise ValueError("场景卡名称不能为空且最多 48 个字符")
    if not isinstance(description, str) or len(description.strip()) > 240:
        raise ValueError("场景卡说明最多 240 个字符")
    if any(ord(char) < 32 and char not in "\t\n\r" for char in name + description):
        raise ValueError("场景卡文本包含不支持的控制字符")
    if not isinstance(conditions_json, str) or len(conditions_json.encode("utf-8")) > 512:
        raise ValueError("场景条件数据超过容量限制")
    try:
        conditions = json.loads(conditions_json)
    except (TypeError, ValueError, json.JSONDecodeError) as exc:
        raise ValueError("场景条件必须是合法 JSON 对象") from exc
    if not isinstance(conditions, dict) or len(conditions) > 4:
        raise ValueError("场景条件结构无效")
    if not isinstance(items, list) or not 1 <= len(items) <= MAX_SCENARIO_ITEMS:
        raise ValueError(f"每张场景卡必须有 1 至 {MAX_SCENARIO_ITEMS} 个入口")
    allowed_types = {"workspace", "feature", "workflow"}
    seen: set[tuple[str, str]] = set()
    for item in items:
        if (not isinstance(item, tuple) or len(item) != 2
                or not isinstance(item[0], str) or item[0] not in allowed_types
                or not isinstance(item[1], str)
                or not 1 <= len(item[1]) <= 64 or "\x00" in item[1]):
            raise ValueError("场景入口类型或 ID 无效")
        key = (item[0], item[1])
        if key in seen:
            raise ValueError("场景卡不能重复引用同一入口")
        seen.add(key)


def _scenario_condition_count(conditions_json: str | None) -> int | None:
    if conditions_json is None:
        return None
    try:
        value = json.loads(conditions_json)
    except (TypeError, ValueError, json.JSONDecodeError):
        return None
    return len(value) if isinstance(value, dict) else None


def _is_status_signature(value: object) -> bool:
    return (
        isinstance(value, str) and len(value) == 64
        and all(char in "0123456789abcdef" for char in value)
    )


def _iso(value: datetime) -> str:
    if value.tzinfo is None:
        raise ValueError("timestamps must include a timezone")
    return value.astimezone(timezone.utc).isoformat(timespec="seconds")


def _coordination_legacy_state(state: str, origin: str, source_kind: str) -> str:
    if source_kind == "task" and state == "pending" and origin == "user":
        return "queued"
    mapping = {
        "pending": "queued", "queued": "queued", "claimed": "claimed", "running": "running",
        "awaiting_authorization": "waiting_authorization", "awaiting_confirmation": "waiting_approval",
        "awaiting_approval": "waiting_approval", "deferred": "deferred", "completed": "completed",
        "failed": "failed", "cancelled": "cancelled", "skipped": "skipped", "missed": "missed",
        "unknown": "unknown", "needs_review": "needs_review", "partial_failure": "failed",
    }
    return mapping.get(state, "unknown")


def _coordination_legacy_profile(
    job_type: str, origin: str,
) -> tuple[str, str, str, int, int]:
    """Safe v8 migration defaults: unknown work is never granted high load."""
    profiles = {
        "file.search": ("medium", "low", "low", 0, 1),
        "file.rename": ("medium", "low", "medium", 0, 0),
        "workspace.launch": ("medium", "low", "low", 0, 0),
        "app.launch": ("low", "low", "low", 0, 0),
        "clipboard.transform_text": ("low", "low", "low", 0, 1),
        "diagnostic_summary": ("medium", "low", "low", 0, 1),
        "workflow.run": ("medium", "low", "low", 0, 1),
        "start_workflow": ("medium", "low", "low", 0, 0),
    }
    profile = profiles.get(job_type, ("low", "low", "low", 0, 0))
    if origin != "assistant_background":
        return profile[0], profile[1], profile[2], 0, profile[4]
    return profile[0], profile[1], profile[2], 1, profile[4]


def _coordination_queue_capacity_triggers() -> tuple[str, ...]:
    pending_states = "'queued','deferred','waiting_authorization','waiting_approval'"
    count_pending = (
        f"(SELECT COUNT(*) FROM coordination_jobs WHERE state IN ({pending_states}))"
    )
    limit_for_new_job = (
        "COALESCE((SELECT queue_capacity FROM coordination_settings WHERE singleton_id=1), 0) "
        f"+ CASE WHEN NEW.priority=0 THEN {P0_QUEUE_RESERVE} ELSE 0 END"
    )
    return (
        f"""CREATE TRIGGER coordination_queue_capacity_insert BEFORE INSERT ON coordination_jobs
            WHEN NEW.state IN ({pending_states}) AND {count_pending} >= ({limit_for_new_job})
            BEGIN SELECT RAISE(ABORT, 'coordination_queue_full'); END""",
        f"""CREATE TRIGGER coordination_queue_capacity_update BEFORE UPDATE OF state ON coordination_jobs
            WHEN NEW.state IN ({pending_states})
              AND OLD.state NOT IN ({pending_states})
              AND {count_pending} >= ({limit_for_new_job})
            BEGIN SELECT RAISE(ABORT, 'coordination_queue_full'); END""",
    )


def _coordination_sync_triggers() -> tuple[str, ...]:
    queue_order = "(SELECT COALESCE(MAX(queue_order), 0) + 1 FROM coordination_jobs)"
    task_state = """CASE
        WHEN NEW.status = 'pending' AND (NEW.authorization_decision = 'approved' OR NEW.origin = 'assistant_background') THEN 'queued'
        WHEN NEW.status = 'pending' THEN 'waiting_authorization'
        WHEN NEW.status = 'awaiting_authorization' THEN 'waiting_authorization'
        WHEN NEW.status = 'running' THEN 'running'
        WHEN NEW.status = 'deferred' THEN 'deferred'
        WHEN NEW.status IN ('completed','failed','cancelled') THEN NEW.status
        ELSE 'unknown' END"""
    common_task_insert = f"""INSERT OR IGNORE INTO coordination_jobs (
            queue_order, source_kind, source_id, job_type, origin, priority, essential,
            cpu_load, memory_load, disk_io_load, may_defer, safe_cancel,
            expiry_condition, expires_at_utc, state, wait_reason, latest_decision,
            created_at_utc, enqueued_at_utc, updated_at_utc
        ) SELECT {queue_order}, 'task', NEW.task_id, s.skill_id,
            CASE WHEN NEW.origin = 'user' THEN 'user' ELSE 'assistant_background' END,
            CASE WHEN NEW.origin = 'user' THEN 0 ELSE 2 END,
            COALESCE(s.essential, 1),
            CASE WHEN s.high_resource = 1 THEN 'high'
                 WHEN s.skill_id IN ('file.search','file.rename','workspace.launch') THEN 'medium' ELSE 'low' END,
            CASE WHEN s.high_resource = 1 THEN 'high' ELSE 'low' END,
            CASE WHEN s.skill_id = 'file.rename' THEN 'medium' ELSE 'low' END,
            CASE WHEN NEW.origin = 'assistant_background' AND COALESCE(s.essential, 1) = 0 THEN 1 ELSE 0 END,
            CASE WHEN s.skill_id IN ('file.search','clipboard.transform_text') THEN 1 ELSE 0 END,
            'task_inactive_or_expired', strftime('%Y-%m-%dT%H:%M:%S+00:00', NEW.created_at_utc, '+1 day'), {task_state},
            CASE WHEN NEW.status = 'pending' AND NEW.authorization_decision <> 'approved'
                      AND NEW.origin <> 'assistant_background' THEN '等待任务授权' ELSE NULL END,
            'lifecycle_sync', NEW.created_at_utc, NEW.created_at_utc, NEW.created_at_utc
          FROM skills s WHERE s.skill_id = NEW.skill_id"""
    task_update = f"""CREATE TRIGGER coordination_task_update AFTER UPDATE OF status, authorization_decision ON tasks
        BEGIN
          {common_task_insert};
          UPDATE coordination_jobs SET
            state = {task_state},
            wait_reason = CASE WHEN {task_state} = 'waiting_authorization' THEN '等待任务授权' ELSE NULL END,
            latest_decision = CASE WHEN {task_state} = 'queued' AND state <> 'queued' THEN 'requeued_after_lifecycle_change' ELSE 'lifecycle_sync' END,
            queue_order = CASE WHEN {task_state} = 'queued' AND state <> 'queued' THEN {queue_order} ELSE queue_order END,
            enqueued_at_utc = CASE WHEN {task_state} = 'queued' AND state <> 'queued' THEN strftime('%Y-%m-%dT%H:%M:%f+00:00','now') ELSE enqueued_at_utc END,
            started_at_utc = CASE WHEN {task_state} = 'running' THEN COALESCE(started_at_utc, strftime('%Y-%m-%dT%H:%M:%f+00:00','now')) ELSE started_at_utc END,
            ended_at_utc = CASE WHEN {task_state} IN ('completed','failed','cancelled') THEN strftime('%Y-%m-%dT%H:%M:%f+00:00','now') ELSE NULL END,
            owner_id = CASE WHEN {task_state} IN ('completed','failed','cancelled') THEN NULL ELSE owner_id END,
            updated_at_utc = strftime('%Y-%m-%dT%H:%M:%f+00:00','now')
          WHERE source_kind = 'task' AND source_id = NEW.task_id;
        END"""
    automation_state = """CASE
        WHEN NEW.state IN ('queued','claimed','running','completed','failed','cancelled','skipped','missed','unknown') THEN NEW.state
        WHEN NEW.state = 'awaiting_confirmation' THEN 'waiting_approval'
        ELSE 'unknown' END"""
    automation_insert = f"""CREATE TRIGGER coordination_automation_insert AFTER INSERT ON automation_runs
        BEGIN
          INSERT OR IGNORE INTO coordination_jobs (
            queue_order, source_kind, source_id, job_type, origin, priority, essential,
            cpu_load, memory_load, disk_io_load, may_defer, safe_cancel,
            expiry_condition, state, latest_decision, created_at_utc, enqueued_at_utc, updated_at_utc
          ) VALUES ({queue_order}, 'automation', NEW.run_id, COALESCE(NEW.action_type_v8, NEW.action_type),
            'assistant_automation', 1, 1,
            CASE WHEN COALESCE(NEW.action_type_v8, NEW.action_type) IN ('diagnostic_summary','start_workflow') THEN 'medium' ELSE 'low' END,
            'low', 'low', 0, 0, 'rule_or_run_invalid', {automation_state}, 'lifecycle_sync',
            NEW.triggered_at_utc, NEW.triggered_at_utc, NEW.triggered_at_utc);
        END"""
    automation_update = f"""CREATE TRIGGER coordination_automation_update AFTER UPDATE OF state ON automation_runs
        BEGIN
          UPDATE coordination_jobs SET state = {automation_state},
            wait_reason = NULL,
            latest_decision = 'lifecycle_sync',
            queue_order = CASE WHEN {automation_state} = 'queued' AND state <> 'queued' THEN {queue_order} ELSE queue_order END,
            enqueued_at_utc = CASE WHEN {automation_state} = 'queued' AND state <> 'queued' THEN strftime('%Y-%m-%dT%H:%M:%f+00:00','now') ELSE enqueued_at_utc END,
            started_at_utc = CASE WHEN NEW.state IN ('claimed','running') THEN COALESCE(started_at_utc, strftime('%Y-%m-%dT%H:%M:%f+00:00','now')) ELSE started_at_utc END,
            ended_at_utc = CASE WHEN {automation_state} IN ('completed','failed','cancelled','skipped','missed','unknown') THEN COALESCE(NEW.ended_at_utc, strftime('%Y-%m-%dT%H:%M:%f+00:00','now')) ELSE NULL END,
            owner_id = CASE WHEN {automation_state} IN ('completed','failed','cancelled','skipped','missed','unknown') THEN NULL ELSE owner_id END,
            updated_at_utc = strftime('%Y-%m-%dT%H:%M:%f+00:00','now')
          WHERE source_kind = 'automation' AND source_id = NEW.run_id;
        END"""
    workflow_state = """CASE
        WHEN NEW.state IN ('queued','running','completed','failed','cancelled','skipped','unknown','needs_review') THEN NEW.state
        WHEN NEW.state = 'awaiting_approval' THEN 'waiting_approval'
        ELSE 'unknown' END"""
    workflow_insert = f"""CREATE TRIGGER coordination_workflow_insert AFTER INSERT ON workflow_runs
        BEGIN
          INSERT OR IGNORE INTO coordination_jobs (
            queue_order, source_kind, source_id, job_type, origin, priority, essential,
            cpu_load, memory_load, disk_io_load, may_defer, safe_cancel,
            expiry_condition, state, latest_decision, created_at_utc, enqueued_at_utc, updated_at_utc
          ) VALUES ({queue_order}, 'workflow', NEW.run_id, 'workflow.run',
            CASE WHEN NEW.source_kind = 'manual' THEN 'user' ELSE 'assistant_automation' END,
            CASE WHEN NEW.source_kind = 'manual' THEN 0 ELSE 1 END, 1,
            'medium', 'low', 'low', 0, 1, 'workflow_authorization_invalid', {workflow_state},
            'lifecycle_sync', NEW.created_at_utc, NEW.created_at_utc, NEW.created_at_utc);
        END"""
    workflow_update = f"""CREATE TRIGGER coordination_workflow_update AFTER UPDATE OF state ON workflow_runs
        BEGIN
          UPDATE coordination_jobs SET state = {workflow_state}, wait_reason = NULL,
            latest_decision = 'lifecycle_sync',
            queue_order = CASE WHEN {workflow_state} = 'queued' AND state <> 'queued' THEN {queue_order} ELSE queue_order END,
            enqueued_at_utc = CASE WHEN {workflow_state} = 'queued' AND state <> 'queued' THEN strftime('%Y-%m-%dT%H:%M:%f+00:00','now') ELSE enqueued_at_utc END,
            started_at_utc = CASE WHEN NEW.state = 'running' THEN COALESCE(started_at_utc, strftime('%Y-%m-%dT%H:%M:%f+00:00','now')) ELSE started_at_utc END,
            ended_at_utc = CASE WHEN {workflow_state} IN ('completed','failed','cancelled','skipped','unknown','needs_review') THEN COALESCE(NEW.ended_at_utc, strftime('%Y-%m-%dT%H:%M:%f+00:00','now')) ELSE NULL END,
            owner_id = CASE WHEN {workflow_state} IN ('completed','failed','cancelled','skipped','unknown','needs_review') THEN NULL ELSE owner_id END,
            updated_at_utc = strftime('%Y-%m-%dT%H:%M:%f+00:00','now')
          WHERE source_kind = 'workflow' AND source_id = NEW.run_id;
        END"""
    return (
        *_coordination_queue_capacity_triggers(),
        f"""CREATE TRIGGER coordination_task_insert AFTER INSERT ON tasks
            BEGIN {common_task_insert}; END""",
        task_update,
        automation_insert,
        automation_update,
        workflow_insert,
        workflow_update,
    )
