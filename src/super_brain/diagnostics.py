"""Bounded, read-only application diagnostics and field-whitelisted export.

The diagnostic collector never serializes database rows or exception messages. It
queries fixed schema objects and emits a small set of fixed status/count fields.
"""

from __future__ import annotations

import configparser
import importlib
import importlib.util
import json
import os
import platform
import itertools
import re
import sqlite3
import sys
import threading
import time
import zipfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Mapping

from . import __version__
from .config import MonitorConfig, config_path
from .resource_policy import DeviceStatusProvider
from .skills import BUILTIN_SKILLS
from .storage import LocalStore, SCHEMA_VERSION

DIAGNOSTIC_TOOL_VERSION = "1"
MAX_DATABASE_SECONDS = 2.0
MAX_PACKAGE_BYTES = 256 * 1024
MAX_JSON_BYTES = 192 * 1024
SQLITE_BUSY_TIMEOUT_MS = 150

PACKAGE_FILES = ("diagnostic.json", "README.txt")
PACKAGE_FIELDS = (
    "application version; database schema version; operating system family; Python version; "
    "runtime architecture and existing device-state summary; "
    "checked item IDs, severity codes, safe result codes and missing fixed schema-object IDs; "
    "built-in skill IDs and enabled state; "
    "fixed-category aggregate counts; module presence/dependency/platform/permission/execution summaries; "
    "generation time and diagnostic tool version"
)
PACKAGE_EXCLUDES = (
    "file paths and names; application paths; window titles; clipboard contents; search results; "
    "notes or document text; raw database rows; raw logs; exception messages; credentials; "
    "host name, user name and network identifiers"
)

_TASK_STATES = (
    "pending", "awaiting_authorization", "running", "completed", "failed", "cancelled", "deferred",
)
_AUTOMATION_RUN_STATES = (
    "queued", "claimed", "running", "awaiting_confirmation", "completed", "failed",
    "cancelled", "skipped", "missed", "unknown",
)
_WORKFLOW_RUN_STATES = (
    "queued", "running", "awaiting_approval", "completed", "failed", "cancelled",
    "skipped", "unknown", "needs_review",
)
_QUEUE_STATES = (
    "queued", "claimed", "running", "waiting_authorization", "waiting_approval", "deferred",
    "completed", "failed", "cancelled", "skipped", "missed", "unknown", "needs_review", "expired",
)
REQUIRED_TABLES = (
    "samples", "anomaly_events", "device_facts", "diagnostic_records", "health_cases",
    "health_case_occurrences", "health_notes", "skills", "application_targets", "permission_grants",
    "tasks", "task_events", "permission_audit", "file_directories", "file_directory_grants",
    "file_operation_plans", "file_operation_items", "file_recovery_records", "workspaces",
    "workspace_items", "favorites", "workspace_runs", "workspace_run_items", "automation_settings",
    "automation_rules", "automation_rule_audit", "automation_schedule_state", "automation_runs",
    "automation_run_events", "automation_activities", "workflows", "workflow_config_events",
    "workflow_versions", "workflow_runs", "workflow_run_steps", "workflow_approvals", "workflow_events",
    "workflow_activities", "coordination_settings", "coordination_jobs", "coordination_decisions",
    "coordination_alerts", "coordination_alert_events",
    "scenario_cards", "scenario_card_items", "scenario_card_audit",
    "scenario_advice_settings", "scenario_advice_state",
)
REQUIRED_INDEXES = (
    "idx_anomaly_events_time", "idx_automation_activities_time", "idx_automation_rule_audit_rule_time",
    "idx_automation_rules_enabled", "idx_automation_run_events_time", "idx_automation_runs_queue",
    "idx_automation_runs_rule_time", "idx_coordination_alert_events_time",
    "idx_coordination_alerts_state_time", "idx_coordination_decisions_job", "idx_coordination_jobs_origin_state",
    "idx_coordination_jobs_queue", "idx_device_facts_key_time", "idx_diagnostic_records_time",
    "idx_favorites_order", "idx_file_grants_directory", "idx_file_plans_directory_time",
    "idx_file_recovery_task_time", "idx_health_cases_category_status", "idx_health_notes_case_time",
    "idx_health_occurrences_case_time", "idx_permission_audit_time", "idx_permission_grants_target",
    "idx_samples_time", "idx_task_events_task_time", "idx_tasks_active_target", "idx_tasks_time",
    "idx_workflow_activities_time", "idx_workflow_approvals_pending", "idx_workflow_approvals_run",
    "idx_workflow_config_events_time", "idx_workflow_events_run", "idx_workflow_runs_queue",
    "idx_workflow_runs_workflow", "idx_workflow_steps_state", "idx_workflows_enabled",
    "idx_workspace_items_target", "idx_workspace_run_items_task", "idx_workspace_runs_history",
    "idx_workspaces_enabled_name",
    "idx_scenario_cards_enabled_order", "idx_scenario_items_target", "idx_scenario_audit_time",
    "idx_scenario_advice_state_updated",
)
REQUIRED_COLUMNS: Mapping[str, tuple[str, ...]] = {
    "samples": ("id", "collected_at_utc", "cpu_percent", "cpu_frequency_ghz", "power_state"),
    "skills": ("skill_id", "enabled", "requires_network"),
    "tasks": ("task_id", "skill_id", "status", "created_at_utc"),
    "automation_rules": ("rule_id", "version", "enabled", "deleted_at_utc"),
    "workflow_runs": ("run_id", "workflow_version", "state"),
    "coordination_jobs": ("queue_id", "priority", "state", "origin"),
    "scenario_cards": ("scenario_id", "name", "conditions_json", "enabled", "version", "proactive_enabled"),
    "scenario_card_items": ("scenario_id", "item_order", "target_type", "target_id"),
    "scenario_card_audit": ("scenario_id", "action", "version", "occurred_at_utc"),
    "scenario_advice_settings": ("singleton_id", "paused", "do_not_disturb", "updated_at_utc"),
    "scenario_advice_state": ("scenario_id", "card_version", "observed_state", "evidence_signature", "updated_at_utc"),
}
_CHECK_CODES: Mapping[str, set[str]] = {
    "configuration": {"configuration_file_missing", "configuration_exceeds_size_limit", "configuration_invalid_or_unreadable", "configuration_valid"},
    "database": {"database_file_unavailable", "database_read_only_open", "database_busy_or_check_timed_out", "database_read_failed"},
    "schema": {"schema_unavailable", "schema_version_current", "schema_version_older", "schema_version_newer_than_supported"},
    "database_objects": {"database_objects_unavailable", "required_database_objects_missing", "required_database_objects_present"},
    "task_aggregates": {"some_task_tables_unavailable", "task_aggregates_available", "task_aggregates_unavailable"},
    "module_dependencies": {
        "module_code_missing", "module_dependency_missing", "module_dependency_check_unknown",
        "module_dependencies_available",
    },
    "module_platform": {"platform_limited"},
    "skills": {"builtin_skill_configuration_missing", "builtin_skill_state_unknown", "builtin_skill_registry_available"},
    "manual_review": {"records_need_manual_review", "review_count_unavailable", "no_manual_review_records"},
    "device_snapshot": {"existing_device_alert_active", "device_snapshot_unavailable", "device_snapshot_current"},
}


@dataclass(frozen=True)
class Check:
    check_id: str
    severity: str
    code: str


@dataclass(frozen=True)
class ModuleStatus:
    module_id: str
    present: bool | None
    dependencies_available: bool | None
    dependency_profile: str
    platform_support: str
    permission_configured: str
    can_execute: str


@dataclass(frozen=True)
class SkillStatus:
    skill_id: str
    registered: bool | None
    enabled: bool | None


@dataclass(frozen=True)
class DiagnosticSnapshot:
    generated_at_utc: str
    database_state: str
    schema_version: int | None
    table_count: int | None
    table_total: int
    index_count: int | None
    index_total: int
    missing_table_count: int | None
    missing_index_count: int | None
    missing_column_count: int | None
    missing_tables: tuple[str, ...] | None
    missing_indexes: tuple[str, ...] | None
    missing_columns: tuple[str, ...] | None
    checks: tuple[Check, ...]
    skills: tuple[SkillStatus, ...]
    modules: tuple[ModuleStatus, ...]
    aggregates: Mapping[str, Mapping[str, int] | int | None]
    runtime: Mapping[str, str]
    device_state: str

    @property
    def overall_severity(self) -> str:
        order = {"normal": 0, "attention": 1, "unknown": 2, "error": 3}
        recognized = [
            item for item in self.checks
            if item.check_id in _CHECK_CODES and item.code in _CHECK_CODES[item.check_id]
            and item.severity in order
        ]
        if not recognized:
            return "unknown"
        return max((item.severity for item in recognized), key=lambda item: order[item])

    def to_export_document(self) -> dict[str, object]:
        """Construct export data field-by-field; never serialize arbitrary source data."""
        safe_codes = {"normal", "attention", "unknown", "error"}
        safe_module_codes = {"supported", "unsupported", "unknown"}
        safe_permission_codes = {
            "configured", "not_configured", "per_operation", "not_applicable", "unknown",
        }
        safe_execution_codes = {
            "available", "blocked", "target_recheck_required", "runtime_check_required", "unknown",
        }
        safe_dependency_profiles = {
            "stdlib_windows_api", "stdlib_filesystem_tk", "stdlib_process_tk",
            "stdlib_local_services_tk", "stdlib_sqlite_tk", "stdlib_win32_tk",
            "stdlib_existing_services_tk", "stdlib_win32_clipboard_tk",
            "stdlib_loopback_http_tk",
        }
        checks = []
        for item in self.checks[:64]:
            if item.check_id not in _CHECK_CODES:
                continue
            checks.append({
                "id": item.check_id,
                "severity": item.severity if item.severity in safe_codes else "unknown",
                "code": item.code if item.code in _CHECK_CODES[item.check_id] else "unrecognized_check_result",
            })
        skills = []
        allowed_skill_ids = {manifest.skill_id for manifest in BUILTIN_SKILLS}
        for item in self.skills[:len(BUILTIN_SKILLS)]:
            if item.skill_id not in allowed_skill_ids:
                continue
            enabled = item.enabled if type(item.enabled) is bool else None
            registered = item.registered if type(item.registered) is bool else None
            skills.append({"id": item.skill_id, "registered": registered, "enabled": enabled})
        modules = []
        allowed_module_ids = {module.module_id for module in _MODULES}
        for item in self.modules[:len(_MODULES)]:
            if item.module_id not in allowed_module_ids:
                continue
            modules.append({
                "id": item.module_id,
                "present": item.present if type(item.present) is bool else None,
                "dependencies_available": item.dependencies_available if type(item.dependencies_available) is bool else None,
                "dependency_profile": item.dependency_profile if item.dependency_profile in safe_dependency_profiles else "unknown",
                "platform_support": item.platform_support if item.platform_support in safe_module_codes else "unknown",
                "permission_configured": item.permission_configured if item.permission_configured in safe_permission_codes else "unknown",
                "can_execute": item.can_execute if item.can_execute in safe_execution_codes else "unknown",
            })
        aggregate_names = (
            "tasks", "automation_rules", "automation_runs", "workflows", "workflow_runs",
            "queue", "manual_review", "unknown_outcomes", "workspace_config",
            "coordination_enabled", "permission_config",
        )
        aggregates: dict[str, object] = {}
        for name in aggregate_names:
            value = self.aggregates.get(name)
            if isinstance(value, Mapping):
                aggregates[name] = {
                    key: _safe_count(count)
                    for key, count in itertools.islice(value.items(), 24)
                    if _valid_aggregate_key(name, key)
                }
            else:
                aggregates[name] = _safe_count(value)
        return {
            "diagnostic_format_version": 1,
            "tool_version": DIAGNOSTIC_TOOL_VERSION,
            "generated_at_utc": _safe_timestamp(self.generated_at_utc),
            "application": {"version": __version__},
            "runtime": {
                "os_family": _safe_runtime(self.runtime.get("os_family", "unknown"), {"Windows", "Linux", "Darwin", "unknown"}),
                "python_version": _safe_python_version(self.runtime.get("python_version", "unknown")),
                "architecture": _safe_runtime(self.runtime.get("architecture", "unknown"), {"x86_64", "AMD64", "aarch64", "arm64", "x86", "unknown"}),
            },
            "database": {
                "state": self.database_state if self.database_state in {"read_only_success", "busy", "unavailable", "unknown"} else "unknown",
                "schema_version": _safe_count(self.schema_version),
                "expected_schema_version": SCHEMA_VERSION,
                "tables_present": _safe_count(self.table_count),
                "tables_expected": len(REQUIRED_TABLES),
                "missing_tables": _safe_count(self.missing_table_count),
                "missing_table_ids": _safe_schema_names(self.missing_tables, set(REQUIRED_TABLES)),
                "indexes_present": _safe_count(self.index_count),
                "indexes_expected": len(REQUIRED_INDEXES),
                "missing_indexes": _safe_count(self.missing_index_count),
                "missing_index_ids": _safe_schema_names(self.missing_indexes, set(REQUIRED_INDEXES)),
                "missing_required_columns": _safe_count(self.missing_column_count),
                "missing_column_ids": _safe_schema_names(self.missing_columns, {
                    f"{table}.{column}" for table, columns in REQUIRED_COLUMNS.items() for column in columns
                }),
            },
            "checks": checks,
            "overall_severity": self.overall_severity if self.overall_severity in safe_codes else "unknown",
            "skills": skills,
            "modules": modules,
            "aggregates": aggregates,
            "device_state": self.device_state if self.device_state in {"normal", "severe", "unknown"} else "unknown",
        }


@dataclass(frozen=True)
class _ModuleDefinition:
    module_id: str
    modules: tuple[str, ...]
    dependency_profile: str
    win32_only: bool = False
    skills: tuple[str, ...] = ()
    permission_mode: str = "not_applicable"


_MODULES = (
    _ModuleDefinition("device_monitoring", ("sampler", "monitor"), "stdlib_windows_api", win32_only=True,
                      permission_mode="not_applicable"),
    _ModuleDefinition("file_tools", ("file_operations", "file_gui"), "stdlib_filesystem_tk",
                      skills=("file.search", "file.rename"), permission_mode="target_grant"),
    _ModuleDefinition("application_launch", ("applications", "launcher"), "stdlib_process_tk",
                      skills=("app.launch",), permission_mode="target_grant"),
    _ModuleDefinition("workspaces", ("automation",), "stdlib_local_services_tk", skills=("workspace.launch",),
                      permission_mode="target_grant"),
    _ModuleDefinition("automation", ("automation_rules",), "stdlib_sqlite_tk", skills=("automation.rules",),
                      permission_mode="target_grant"),
    _ModuleDefinition("workflows", ("workflow",), "stdlib_sqlite_tk", skills=("workflow.engine",),
                      permission_mode="target_grant"),
    _ModuleDefinition("task_coordination", ("coordination", "coordination_gui"), "stdlib_sqlite_tk",
                      permission_mode="not_applicable"),
    _ModuleDefinition("window_center", ("windowing", "window_service", "window_gui"), "stdlib_win32_tk",
                      win32_only=True, skills=("desktop.window.switch",), permission_mode="per_operation"),
    _ModuleDefinition("quick_commands", ("quick_commands", "quick_commands_gui"), "stdlib_existing_services_tk",
                      permission_mode="per_operation"),
    _ModuleDefinition("clipboard_tools", ("clipboard",), "stdlib_win32_clipboard_tk", win32_only=True,
                      skills=("clipboard.transform_text",), permission_mode="per_operation"),
    _ModuleDefinition("skills_tasks", ("skills", "tasking"), "stdlib_sqlite_tk"),
    _ModuleDefinition("self_diagnostics", ("diagnostics", "diagnostics_gui"), "stdlib_sqlite_tk"),
    _ModuleDefinition("scenarios", ("scenarios", "scenarios_gui"), "stdlib_sqlite_tk"),
)


class DiagnosticCancelled(RuntimeError):
    """Raised when a user cancels an in-progress bounded inspection."""


class DiagnosticsService:
    def __init__(
        self,
        database_path: Path | LocalStore,
        data_dir: Path,
        *,
        module_probe: Callable[[str], bool | tuple[bool, bool]] | None = None,
        now: Callable[[], datetime] | None = None,
    ) -> None:
        # LocalStore is the authoritative database location. Diagnostics does not
        # use its caller-owned connection because it is thread-bound and its
        # constructor performs migrations; this worker opens a separate read-only
        # connection instead.
        self.database_path = Path(
            database_path.database_path if isinstance(database_path, LocalStore) else database_path
        )
        self.data_dir = Path(data_dir)
        self.module_probe = module_probe or self._probe_module
        self.now = now or (lambda: datetime.now(timezone.utc))

    def run(self, cancel_event: threading.Event | None = None) -> DiagnosticSnapshot:
        cancel_event = cancel_event or threading.Event()
        _raise_if_cancelled(cancel_event)
        checks: list[Check] = []
        runtime = _runtime_summary()
        config_state = self._check_config()
        checks.append(Check("configuration", config_state[0], config_state[1]))
        module_present: dict[str, bool | None] = {}
        module_dependencies: dict[str, bool | None] = {}
        for definition in _MODULES:
            _raise_if_cancelled(cancel_event)
            present_values: list[bool | None] = []
            dependency_values: list[bool | None] = []
            for module_name in definition.modules:
                try:
                    probe_result = self.module_probe(module_name)
                    if isinstance(probe_result, tuple) and len(probe_result) == 2:
                        present_values.append(probe_result[0] if type(probe_result[0]) is bool else None)
                        dependency_values.append(probe_result[1] if type(probe_result[1]) is bool else None)
                    elif type(probe_result) is bool:
                        # Boolean test probes describe both source presence and importability.
                        present_values.append(probe_result)
                        dependency_values.append(probe_result)
                    else:
                        present_values.append(None)
                        dependency_values.append(None)
                except Exception:
                    present_values.append(None)
                    dependency_values.append(None)
            module_present[definition.module_id] = _all_probe_results(present_values)
            module_dependencies[definition.module_id] = _all_probe_results(dependency_values)

        db = self._inspect_database(cancel_event)
        checks.extend(db["checks"])
        if any(value is False for value in module_present.values()):
            checks.append(Check("module_dependencies", "error", "module_code_missing"))
        elif any(value is False for value in module_dependencies.values()):
            checks.append(Check("module_dependencies", "error", "module_dependency_missing"))
        elif any(value is None for value in module_dependencies.values()):
            checks.append(Check("module_dependencies", "unknown", "module_dependency_check_unknown"))
        else:
            checks.append(Check("module_dependencies", "normal", "module_dependencies_available"))
        if any(item.platform_support == "unsupported" for item in self._module_statuses(
            module_present, module_dependencies, db["skills"], db["aggregates"]
        )):
            checks.append(Check("module_platform", "attention", "platform_limited"))
        skills = db["skills"]
        if any(item.registered is False for item in skills):
            checks.append(Check("skills", "error", "builtin_skill_configuration_missing"))
        elif any(item.registered is None or item.enabled is None for item in skills):
            checks.append(Check("skills", "unknown", "builtin_skill_state_unknown"))
        else:
            checks.append(Check("skills", "normal", "builtin_skill_registry_available"))
        review_count = db["aggregates"].get("manual_review")
        if isinstance(review_count, int) and review_count > 0:
            checks.append(Check("manual_review", "attention", "records_need_manual_review"))
        elif review_count is None:
            checks.append(Check("manual_review", "unknown", "review_count_unavailable"))
        else:
            checks.append(Check("manual_review", "normal", "no_manual_review_records"))
        if db["device_state"] == "severe":
            checks.append(Check("device_snapshot", "attention", "existing_device_alert_active"))
        elif db["device_state"] == "unknown":
            checks.append(Check("device_snapshot", "unknown", "device_snapshot_unavailable"))
        else:
            checks.append(Check("device_snapshot", "normal", "device_snapshot_current"))
        modules = self._module_statuses(module_present, module_dependencies, skills, db["aggregates"])
        _raise_if_cancelled(cancel_event)
        return DiagnosticSnapshot(
            generated_at_utc=self.now().astimezone(timezone.utc).isoformat(timespec="seconds"),
            database_state=db["database_state"],
            schema_version=db["schema_version"],
            table_count=db["table_count"], table_total=len(REQUIRED_TABLES),
            index_count=db["index_count"], index_total=len(REQUIRED_INDEXES),
            missing_table_count=db["missing_table_count"],
            missing_index_count=db["missing_index_count"],
            missing_column_count=db["missing_column_count"],
            missing_tables=db["missing_tables"], missing_indexes=db["missing_indexes"],
            missing_columns=db["missing_columns"],
            checks=tuple(checks), skills=tuple(skills), modules=tuple(modules),
            aggregates=db["aggregates"], runtime=runtime, device_state=db["device_state"],
        )

    @staticmethod
    def _probe_module(module_name: str) -> tuple[bool, bool]:
        qualified = f"super_brain.{module_name}"
        if importlib.util.find_spec(qualified) is None:
            return False, False
        try:
            importlib.import_module(qualified)
        except Exception:
            return True, False
        return True, True

    def _check_config(self) -> tuple[str, str]:
        path = config_path(self.data_dir)
        parser = configparser.ConfigParser()
        try:
            if not path.exists():
                return "attention", "configuration_file_missing"
            if path.stat().st_size > 64 * 1024:
                return "error", "configuration_exceeds_size_limit"
            with path.open("r", encoding="utf-8") as stream:
                parser.read_string(stream.read(64 * 1024 + 1))
            MonitorConfig(
                sample_interval_seconds=parser.getint("monitor", "sample_interval_seconds"),
                observation_window_seconds=parser.getint("diagnosis", "observation_window_seconds"),
                max_frequency_ghz=parser.getfloat("diagnosis", "max_frequency_ghz"),
                min_average_cpu_percent=parser.getfloat("diagnosis", "min_average_cpu_percent"),
            ).validate()
        except (OSError, UnicodeError, configparser.Error, ValueError, TypeError):
            return "error", "configuration_invalid_or_unreadable"
        return "normal", "configuration_valid"

    def _inspect_database(self, cancel_event: threading.Event) -> dict[str, object]:
        result: dict[str, object] = {
            "database_state": "unknown", "schema_version": None,
            "table_count": None, "index_count": None,
            "missing_table_count": None, "missing_index_count": None,
            "missing_column_count": None, "missing_tables": None, "missing_indexes": None,
            "missing_columns": None, "skills": tuple(
                SkillStatus(item.skill_id, None, None) for item in BUILTIN_SKILLS
            ),
            "aggregates": _empty_aggregates(), "device_state": "unknown",
            "checks": [],
        }
        connection: sqlite3.Connection | None = None
        started = time.monotonic()
        try:
            if not self.database_path.is_file():
                result["database_state"] = "unavailable"
                result["checks"] = [
                    Check("database", "unknown", "database_file_unavailable"),
                    Check("schema", "unknown", "schema_unavailable"),
                    Check("database_objects", "unknown", "database_objects_unavailable"),
                ]
                return result
            uri = self.database_path.resolve().as_uri() + "?mode=ro"
            connection = sqlite3.connect(uri, uri=True, timeout=SQLITE_BUSY_TIMEOUT_MS / 1000.0)
            connection.row_factory = sqlite3.Row
            connection.execute(f"PRAGMA busy_timeout = {SQLITE_BUSY_TIMEOUT_MS}")
            connection.execute("PRAGMA query_only = ON")

            def progress() -> int:
                return int(cancel_event.is_set() or time.monotonic() - started > MAX_DATABASE_SECONDS)

            connection.set_progress_handler(progress, 1000)
            _raise_if_cancelled(cancel_event)
            version = int(connection.execute("PRAGMA user_version").fetchone()[0])
            result["schema_version"] = version
            table_presence = {name: self._has_object(connection, "table", name) for name in REQUIRED_TABLES}
            index_presence = {name: self._has_object(connection, "index", name) for name in REQUIRED_INDEXES}
            missing_columns: list[str] = []
            for table, columns in REQUIRED_COLUMNS.items():
                _raise_if_cancelled(cancel_event)
                if not table_presence.get(table, False):
                    missing_columns.extend(f"{table}.{column}" for column in columns)
                    continue
                found = {str(row["name"]) for row in connection.execute(f'PRAGMA table_info("{table}")')}
                missing_columns.extend(f"{table}.{column}" for column in columns if column not in found)
            missing_tables = tuple(name for name, present in table_presence.items() if not present)
            missing_indexes = tuple(name for name, present in index_presence.items() if not present)
            result.update({
                "database_state": "read_only_success",
                "table_count": sum(table_presence.values()),
                "index_count": sum(index_presence.values()),
                "missing_table_count": sum(not value for value in table_presence.values()),
                "missing_index_count": sum(not value for value in index_presence.values()),
                "missing_column_count": len(missing_columns),
                "missing_tables": missing_tables,
                "missing_indexes": missing_indexes,
                "missing_columns": tuple(missing_columns),
            })
            checks: list[Check] = [Check("database", "normal", "database_read_only_open")]
            if version == SCHEMA_VERSION:
                checks.append(Check("schema", "normal", "schema_version_current"))
            elif version < SCHEMA_VERSION:
                checks.append(Check("schema", "attention", "schema_version_older"))
            else:
                checks.append(Check("schema", "error", "schema_version_newer_than_supported"))
            missing_table_count = int(result["missing_table_count"])
            missing_index_count = int(result["missing_index_count"])
            if missing_table_count or missing_index_count or missing_columns:
                checks.append(Check("database_objects", "error", "required_database_objects_missing"))
            else:
                checks.append(Check("database_objects", "normal", "required_database_objects_present"))

            skills = self._read_skills(connection, table_presence["skills"])
            result["skills"] = skills
            aggregates = _empty_aggregates()
            availability: list[bool] = []
            for key, table, column, states in (
                ("tasks", "tasks", "status", _TASK_STATES),
                ("automation_runs", "automation_runs", "state", _AUTOMATION_RUN_STATES),
                ("workflow_runs", "workflow_runs", "state", _WORKFLOW_RUN_STATES),
                ("queue", "coordination_jobs", "state", _QUEUE_STATES),
            ):
                _raise_if_cancelled(cancel_event)
                available = table_presence.get(table, False)
                availability.append(available)
                aggregates[key] = self._count_states(connection, table, column, states) if available else None
            aggregates["automation_rules"] = (
                self._count_enabled_deleted(connection, "automation_rules")
                if table_presence.get("automation_rules", False) else None
            )
            aggregates["workflows"] = (
                self._count_enabled_deleted(connection, "workflows")
                if table_presence.get("workflows", False) else None
            )
            review = self._count_review(connection, table_presence)
            aggregates["manual_review"] = review[0]
            aggregates["unknown_outcomes"] = review[1]
            aggregates["workspace_config"] = (
                {"active": self._count_where(connection, "workspaces", "enabled = 1"),
                 "inactive": self._count_where(connection, "workspaces", "enabled = 0")}
                if table_presence.get("workspaces", False) else None
            )
            aggregates["coordination_enabled"] = (
                self._setting_enabled(connection, "coordination_settings")
                if table_presence.get("coordination_settings", False) else None
            )
            aggregates["permission_config"] = self._permission_counts(connection, table_presence)
            device_snapshot = DeviceStatusProvider.current_from_connection(
                connection, max_age_seconds=30,
            ) if table_presence.get("samples", False) and table_presence.get("anomaly_events", False) else None
            result["device_state"] = device_snapshot.state if device_snapshot is not None else "unknown"
            result["aggregates"] = aggregates
            if any(not value for value in availability):
                checks.append(Check("task_aggregates", "unknown", "some_task_tables_unavailable"))
            else:
                checks.append(Check("task_aggregates", "normal", "task_aggregates_available"))
            result["checks"] = checks
        except DiagnosticCancelled:
            raise
        except sqlite3.Error as exc:
            if cancel_event.is_set():
                raise DiagnosticCancelled("diagnostic_cancelled") from None
            result["database_state"] = "busy" if _is_busy_error(exc) else "unavailable"
            reason = "database_busy_or_check_timed_out" if _is_busy_error(exc) else "database_read_failed"
            result["checks"] = [
                Check("database", "unknown", reason),
                Check("schema", "unknown", "schema_unavailable"),
                Check("database_objects", "unknown", "database_objects_unavailable"),
                Check("task_aggregates", "unknown", "task_aggregates_unavailable"),
            ]
        except Exception:
            result["database_state"] = "unavailable"
            result["checks"] = [
                Check("database", "unknown", "database_read_failed"),
                Check("schema", "unknown", "schema_unavailable"),
                Check("database_objects", "unknown", "database_objects_unavailable"),
                Check("task_aggregates", "unknown", "task_aggregates_unavailable"),
            ]
        finally:
            if connection is not None:
                connection.close()
        return result

    @staticmethod
    def _has_object(connection: sqlite3.Connection, object_type: str, name: str) -> bool:
        row = connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type = ? AND name = ? LIMIT 1",
            (object_type, name),
        ).fetchone()
        return row is not None

    @staticmethod
    def _read_skills(connection: sqlite3.Connection, table_present: bool) -> tuple[SkillStatus, ...]:
        result: list[SkillStatus] = []
        for manifest in BUILTIN_SKILLS:
            row = connection.execute(
                "SELECT enabled FROM skills WHERE skill_id = ? LIMIT 1", (manifest.skill_id,),
            ).fetchone() if table_present else None
            if row is None:
                result.append(SkillStatus(manifest.skill_id, False, None))
                continue
            value = row["enabled"]
            enabled = bool(value) if type(value) is int and value in (0, 1) else None
            result.append(SkillStatus(manifest.skill_id, True, enabled))
        return tuple(result)

    @staticmethod
    def _count_states(
        connection: sqlite3.Connection, table: str, column: str, states: tuple[str, ...],
    ) -> dict[str, int]:
        # Identifiers come only from the fixed call-site allowlist above.
        placeholders = ",".join("?" for _ in states)
        expression = f"CASE WHEN {column} IN ({placeholders}) THEN {column} ELSE 'other' END"
        query = f"SELECT {expression} AS state_key, COUNT(*) AS amount FROM {table} GROUP BY {expression}"
        parameters = tuple(states) + tuple(states)
        rows = connection.execute(query, parameters).fetchall()
        counts = {state: 0 for state in states}
        counts["other"] = 0
        for row in rows[:len(states) + 1]:
            key = str(row["state_key"])
            if key in counts:
                counts[key] = max(0, int(row["amount"]))
        return counts

    @staticmethod
    def _count_enabled_deleted(connection: sqlite3.Connection, table: str) -> dict[str, int]:
        row = connection.execute(
            f"""SELECT
                SUM(CASE WHEN deleted_at_utc IS NULL AND enabled = 1 THEN 1 ELSE 0 END) AS active,
                SUM(CASE WHEN deleted_at_utc IS NULL AND enabled = 0 THEN 1 ELSE 0 END) AS inactive,
                SUM(CASE WHEN deleted_at_utc IS NOT NULL THEN 1 ELSE 0 END) AS deleted
                FROM {table}"""
        ).fetchone()
        return {key: int(row[key] or 0) for key in ("active", "inactive", "deleted")}

    @staticmethod
    def _count_where(connection: sqlite3.Connection, table: str, where: str) -> int:
        row = connection.execute(f"SELECT COUNT(*) FROM {table} WHERE {where}").fetchone()
        return max(0, int(row[0]))

    @staticmethod
    def _setting_enabled(connection: sqlite3.Connection, table: str) -> int | None:
        row = connection.execute(f"SELECT enabled FROM {table} WHERE singleton_id = 1 LIMIT 1").fetchone()
        if row is None or type(row[0]) is not int or row[0] not in (0, 1):
            return None
        return row[0]

    @staticmethod
    def _permission_counts(
        connection: sqlite3.Connection, table_presence: Mapping[str, bool],
    ) -> dict[str, int | None]:
        result: dict[str, int | None] = {}
        if table_presence.get("file_directory_grants") and table_presence.get("file_directories"):
            for key, permission, skill in (
                ("file_search", "filesystem.search", "file.search"),
                ("file_rename", "filesystem.rename", "file.rename"),
            ):
                result[key] = int(connection.execute(
                    """SELECT COUNT(*) FROM file_directory_grants g
                       JOIN file_directories d ON d.id = g.directory_id
                       WHERE g.permission = ? AND g.skill_id = ? AND g.enabled = 1 AND d.enabled = 1""",
                    (permission, skill),
                ).fetchone()[0])
        else:
            result["file_search"] = None
            result["file_rename"] = None
        if table_presence.get("permission_grants") and table_presence.get("application_targets"):
            result["application_launch"] = int(connection.execute(
                """SELECT COUNT(*) FROM permission_grants g
                   JOIN application_targets a ON a.id = g.target_id
                   WHERE g.permission = 'application.launch' AND g.skill_id = 'app.launch'
                     AND g.enabled = 1 AND a.enabled = 1"""
            ).fetchone()[0])
        else:
            result["application_launch"] = None
        if table_presence.get("automation_rules"):
            result["authorized_automation_rules"] = int(connection.execute(
                "SELECT COUNT(*) FROM automation_rules WHERE enabled = 1 AND deleted_at_utc IS NULL AND authorized_version = version"
            ).fetchone()[0])
        else:
            result["authorized_automation_rules"] = None
        if table_presence.get("workflows"):
            result["authorized_workflows"] = int(connection.execute(
                "SELECT COUNT(*) FROM workflows WHERE enabled = 1 AND deleted_at_utc IS NULL AND authorized_version = version"
            ).fetchone()[0])
        else:
            result["authorized_workflows"] = None
        if (table_presence.get("workspace_items") and table_presence.get("workspaces")
                and table_presence.get("permission_grants") and table_presence.get("application_targets")
                and table_presence.get("file_directory_grants") and table_presence.get("file_directories")):
            result["workspace_targets"] = int(connection.execute(
                """SELECT COUNT(*) FROM workspace_items wi
                   JOIN workspaces w ON w.workspace_id = wi.workspace_id
                   WHERE w.enabled = 1 AND (
                     (wi.target_type = 'application' AND EXISTS (
                       SELECT 1 FROM permission_grants pg JOIN application_targets a ON a.id = pg.target_id
                       WHERE pg.target_id = wi.target_id AND pg.skill_id = 'app.launch'
                         AND pg.permission = 'application.launch' AND pg.enabled = 1 AND a.enabled = 1))
                     OR (wi.target_type = 'directory' AND EXISTS (
                       SELECT 1 FROM file_directories d JOIN file_directory_grants fg ON fg.directory_id = d.id
                       WHERE d.id = wi.target_id AND d.enabled = 1
                         AND fg.skill_id = 'filesystem.open_directory'
                         AND fg.permission = 'filesystem.open_directory' AND fg.enabled = 1))
                   )"""
            ).fetchone()[0])
        else:
            result["workspace_targets"] = None
        return result

    @staticmethod
    def _count_review(
        connection: sqlite3.Connection, table_presence: Mapping[str, bool],
    ) -> tuple[int | None, int | None]:
        manual = 0
        unknown = 0
        checked = False
        specifications = (
            ("coordination_jobs", "state", ("needs_review",), ("unknown",)),
            ("workflow_runs", "state", ("needs_review",), ("unknown",)),
            ("file_operation_plans", "state", ("needs_recovery_review", "needs_manual_intervention"), ()),
            ("file_operation_items", "state", ("needs_manual",), ("unknown",)),
            ("workspace_run_items", "state", (), ("unknown",)),
        )
        for table, column, review_states, unknown_states in specifications:
            if not table_presence.get(table, False):
                continue
            checked = True
            for state in review_states:
                manual += DiagnosticsService._count_where(connection, table, f"{column} = '{state}'")
            for state in unknown_states:
                unknown += DiagnosticsService._count_where(connection, table, f"{column} = '{state}'")
        if table_presence.get("task_events", False):
            # A launch request can be durably marked failed while its external
            # outcome remains unknown. The event name is a fixed internal code;
            # count task IDs only and never read details_json or task contents.
            task_unknown = int(connection.execute(
                "SELECT COUNT(DISTINCT task_id) FROM task_events WHERE event_name = ?",
                ("launch_outcome_unknown",),
            ).fetchone()[0])
            manual += task_unknown
            unknown += task_unknown
            checked = True
        return (manual if checked else None, unknown if checked else None)

    def _module_statuses(
        self,
        presence: Mapping[str, bool | None],
        dependencies: Mapping[str, bool | None],
        skills: tuple[SkillStatus, ...],
        aggregates: Mapping[str, object],
    ) -> tuple[ModuleStatus, ...]:
        skill_map = {item.skill_id: item for item in skills}
        os_name = platform.system()
        statuses: list[ModuleStatus] = []
        for definition in _MODULES:
            present = presence.get(definition.module_id)
            dependency_state = dependencies.get(definition.module_id)
            platform_support = (
                "unknown" if present is not True else
                "unsupported" if definition.win32_only and os_name != "Windows" else "supported"
            )
            if definition.permission_mode == "not_applicable":
                permission = "not_applicable"
            elif definition.permission_mode == "per_operation":
                permission = "per_operation"
            elif definition.module_id == "file_tools":
                counts = aggregates.get("permission_config")
                if not isinstance(counts, Mapping):
                    permission = "unknown"
                else:
                    values = [counts.get(key) for key in ("file_search", "file_rename")]
                    if any(type(value) is int and value > 0 for value in values):
                        permission = "configured"
                    elif any(type(value) is not int for value in values):
                        permission = "unknown"
                    else:
                        permission = "not_configured"
            elif definition.module_id == "application_launch":
                counts = aggregates.get("permission_config")
                amount = counts.get("application_launch") if isinstance(counts, Mapping) else None
                permission = "configured" if isinstance(amount, int) and amount > 0 else (
                    "not_configured" if amount == 0 else "unknown"
                )
            elif definition.module_id == "automation":
                counts = aggregates.get("permission_config")
                amount = counts.get("authorized_automation_rules") if isinstance(counts, Mapping) else None
                permission = "configured" if isinstance(amount, int) and amount > 0 else (
                    "not_configured" if amount == 0 else "unknown"
                )
            elif definition.module_id == "workflows":
                counts = aggregates.get("permission_config")
                amount = counts.get("authorized_workflows") if isinstance(counts, Mapping) else None
                permission = "configured" if isinstance(amount, int) and amount > 0 else (
                    "not_configured" if amount == 0 else "unknown"
                )
            elif definition.module_id == "workspaces":
                counts = aggregates.get("permission_config")
                amount = counts.get("workspace_targets") if isinstance(counts, Mapping) else None
                permission = "configured" if isinstance(amount, int) and amount > 0 else (
                    "not_configured" if amount == 0 else "unknown"
                )
            else:
                permission = "not_configured"
            associated_skills = [skill_map.get(skill_id) for skill_id in definition.skills]
            has_unregistered = any(item is None or item.registered is False for item in associated_skills)
            all_disabled = bool(associated_skills) and all(
                item is not None and item.enabled is False for item in associated_skills
            )
            has_unknown = any(item is None or item.registered is None or item.enabled is None
                              for item in associated_skills)
            if (present is False or dependency_state is False
                    or platform_support == "unsupported" or has_unregistered or all_disabled):
                can_execute = "blocked"
            elif (present is None or dependency_state is None or has_unknown):
                can_execute = "unknown"
            elif definition.module_id == "device_monitoring":
                can_execute = "runtime_check_required"
            elif definition.module_id == "task_coordination":
                enabled = aggregates.get("coordination_enabled")
                can_execute = "available" if enabled == 1 else "blocked" if enabled == 0 else "unknown"
            elif definition.module_id == "file_tools":
                counts = aggregates.get("permission_config")
                eligible = [
                    counts.get(key) if isinstance(counts, Mapping) else None
                    for skill_id, key in (("file.search", "file_search"), ("file.rename", "file_rename"))
                    if skill_map.get(skill_id) is not None and skill_map[skill_id].enabled is True
                ]
                if any(type(value) is int and value > 0 for value in eligible):
                    can_execute = "target_recheck_required"
                elif any(type(value) is not int for value in eligible):
                    can_execute = "unknown"
                else:
                    can_execute = "blocked"
            elif definition.module_id == "application_launch":
                counts = aggregates.get("permission_config")
                amount = counts.get("application_launch") if isinstance(counts, Mapping) else None
                can_execute = (
                    "target_recheck_required" if isinstance(amount, int) and amount > 0
                    else "blocked" if amount == 0 else "unknown"
                )
            elif definition.module_id == "automation":
                counts = aggregates.get("permission_config")
                amount = counts.get("authorized_automation_rules") if isinstance(counts, Mapping) else None
                can_execute = (
                    "target_recheck_required" if isinstance(amount, int) and amount > 0
                    else "blocked" if amount == 0 else "unknown"
                )
            elif definition.module_id == "workflows":
                counts = aggregates.get("permission_config")
                amount = counts.get("authorized_workflows") if isinstance(counts, Mapping) else None
                can_execute = (
                    "target_recheck_required" if isinstance(amount, int) and amount > 0
                    else "blocked" if amount == 0 else "unknown"
                )
            elif definition.module_id == "workspaces":
                counts = aggregates.get("permission_config")
                amount = counts.get("workspace_targets") if isinstance(counts, Mapping) else None
                can_execute = (
                    "target_recheck_required" if isinstance(amount, int) and amount > 0
                    else "blocked" if amount == 0 else "unknown"
                )
            else:
                can_execute = "available"
            statuses.append(ModuleStatus(
                definition.module_id, present, dependency_state, definition.dependency_profile,
                platform_support, permission, can_execute,
            ))
        return tuple(statuses)


def export_preview() -> dict[str, object]:
    """Static, user-visible contents/exclusions shown before destination selection."""
    return {
        "files": PACKAGE_FILES,
        "included_categories": PACKAGE_FIELDS,
        "excluded_categories": PACKAGE_EXCLUDES,
        "max_package_bytes": MAX_PACKAGE_BYTES,
    }


def write_diagnostic_package(snapshot: DiagnosticSnapshot, destination: Path) -> int:
    """Create a new package without replacing an existing destination file."""
    destination = Path(destination)
    document = snapshot.to_export_document()
    payload = json.dumps(document, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    if len(payload) > MAX_JSON_BYTES:
        raise ValueError("diagnostic_payload_too_large")
    readme = (
        "Super Brain 本地脱敏诊断包\n"
        f"诊断工具版本：{DIAGNOSTIC_TOOL_VERSION}\n"
        "此包仅含固定字段白名单构造的结构版本、检查状态、内置技能状态和聚合数量。\n"
        "不含文件路径、窗口标题、剪贴板正文、文档正文、原始数据库或原始日志。\n"
        "诊断包由用户主动创建；程序不会上传或发送此文件。\n"
    ).encode("utf-8")
    if not destination.parent.is_dir():
        raise FileNotFoundError("diagnostic_destination_directory_unavailable")
    flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY
    if hasattr(os, "O_BINARY"):
        flags |= os.O_BINARY
    descriptor = os.open(destination, flags, 0o600)
    try:
        with os.fdopen(descriptor, "w+b") as stream:
            with zipfile.ZipFile(stream, mode="w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
                archive.writestr(PACKAGE_FILES[0], payload)
                archive.writestr(PACKAGE_FILES[1], readme)
            stream.flush()
            os.fsync(stream.fileno())
        size = destination.stat().st_size
        if size > MAX_PACKAGE_BYTES:
            raise ValueError("diagnostic_package_too_large")
        return size
    except BaseException:
        try:
            destination.unlink()
        except OSError:
            pass
        raise


def export_diagnostic_package(
    snapshot: DiagnosticSnapshot,
    *,
    confirmed: bool,
    destination: Path | str | None,
    writer: "DiagnosticPackageWriter | None" = None,
) -> int | None:
    """Apply the UI confirmation/cancel gate before any package file is created."""
    if not confirmed or destination is None or str(destination) == "":
        return None
    return (writer or DiagnosticPackageWriter()).write(snapshot, Path(destination))


def _empty_aggregates() -> dict[str, Mapping[str, int] | int | None]:
    return {
        "tasks": None, "automation_rules": None, "automation_runs": None,
        "workflows": None, "workflow_runs": None, "queue": None,
        "manual_review": None, "unknown_outcomes": None, "workspace_config": None,
        "coordination_enabled": None, "permission_config": None,
    }


def _runtime_summary() -> dict[str, str]:
    os_family = platform.system()
    if os_family not in {"Windows", "Linux", "Darwin"}:
        os_family = "unknown"
    architecture = platform.machine()
    if architecture not in {"x86_64", "AMD64", "aarch64", "arm64", "x86"}:
        architecture = "unknown"
    return {
        "os_family": os_family,
        "python_version": ".".join(str(part) for part in sys.version_info[:3]),
        "architecture": architecture,
    }


def _raise_if_cancelled(cancel_event: threading.Event) -> None:
    if cancel_event.is_set():
        raise DiagnosticCancelled("diagnostic_cancelled")


def _all_probe_results(values: list[bool | None]) -> bool | None:
    if not values or any(value is False for value in values):
        return False
    if any(value is None for value in values):
        return None
    return True


def _is_busy_error(error: sqlite3.Error) -> bool:
    # The SQLite message is inspected only in memory for a safe category; never exported.
    message = str(error).casefold()
    return "locked" in message or "busy" in message or "interrupted" in message


def _safe_python_version(value: object) -> str:
    if isinstance(value, str) and re.fullmatch(r"\d{1,2}\.\d{1,2}\.\d{1,3}", value):
        return value
    return "unknown"


def _safe_timestamp(value: object) -> str:
    if not isinstance(value, str):
        return "unknown"
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return "unknown"
    if parsed.tzinfo is None:
        return "unknown"
    return parsed.astimezone(timezone.utc).isoformat(timespec="seconds")


def _safe_runtime(value: object, allowed: set[str]) -> str:
    return value if isinstance(value, str) and value in allowed else "unknown"


def _safe_count(value: object) -> int | None:
    if type(value) is not int or value < 0 or value > 2**63 - 1:
        return None
    return value


def _safe_schema_names(value: tuple[str, ...] | None, allowed: set[str]) -> list[str] | None:
    if value is None:
        return None
    return [name for name in value[:len(allowed)] if isinstance(name, str) and name in allowed]


def _valid_aggregate_key(group: str, key: object) -> bool:
    allowed: Mapping[str, set[str]] = {
        "tasks": set(_TASK_STATES) | {"other"},
        "automation_runs": set(_AUTOMATION_RUN_STATES) | {"other"},
        "workflow_runs": set(_WORKFLOW_RUN_STATES) | {"other"},
        "queue": set(_QUEUE_STATES) | {"other"},
        "automation_rules": {"active", "inactive", "deleted"},
        "workflows": {"active", "inactive", "deleted"},
        "workspace_config": {"active", "inactive"},
        "permission_config": {
            "file_search", "file_rename", "application_launch", "authorized_automation_rules",
            "authorized_workflows", "workspace_targets",
        },
        "coordination_enabled": set(),
    }
    return isinstance(key, str) and key in allowed.get(group, set())


class DiagnosticPackageWriter:
    """Thin injectable wrapper that makes destination failure cleanup testable."""

    def write(self, snapshot: DiagnosticSnapshot, destination: Path) -> int:
        return write_diagnostic_package(snapshot, destination)
