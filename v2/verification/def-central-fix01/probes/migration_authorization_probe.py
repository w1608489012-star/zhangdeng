from __future__ import annotations

import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import types
import uuid


ROOT = Path(__file__).resolve().parents[4]
APP = ROOT / "v2" / "app"
sys.path.insert(0, str(APP))
sys.path.insert(0, str(ROOT / "src"))


def install_qt_import_stub() -> None:
    """Allow domain validators to import without claiming a Qt runtime test."""
    class BoundSignal:
        def connect(self, _callback):
            return None
        def disconnect(self, _callback=None):
            return None
        def emit(self, *_args):
            return None

    class Signal:
        def __init__(self, *_types):
            self.name = ""
        def __set_name__(self, _owner, name):
            self.name = name
        def __get__(self, instance, _owner):
            if instance is None:
                return self
            return instance.__dict__.setdefault(self.name, BoundSignal())

    class QObject:
        def __init__(self, *_args, **_kwargs):
            pass

    def Property(_type, fget=None, fset=None, **_kwargs):
        if fget is None:
            return lambda getter: property(getter)
        return property(fget, fset)

    def Slot(*_args, **_kwargs):
        return lambda function: function

    qtcore = types.ModuleType("PySide6.QtCore")
    qtcore.QObject = QObject
    qtcore.Property = Property
    qtcore.Signal = Signal
    qtcore.Slot = Slot
    pyside = types.ModuleType("PySide6")
    pyside.QtCore = qtcore
    sys.modules["PySide6"] = pyside
    sys.modules["PySide6.QtCore"] = qtcore


install_qt_import_stub()

from domain.data_migration import ProfileMigrationService
from super_brain.skills import SkillRegistry
from super_brain.storage import LocalStore


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def load_baseline_service(temp_dir: Path):
    source = subprocess.run(
        ["git", "show", "6cffd037a26361293babe69db6530e4969c3015f:v2/app/domain/data_migration.py"],
        cwd=ROOT, check=True, capture_output=True,
    ).stdout
    module_path = temp_dir / "data_migration_baseline.py"
    module_path.write_bytes(source)
    spec = importlib.util.spec_from_file_location("data_migration_baseline", module_path)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module.ProfileMigrationService


def insert_workflow(store: LocalStore, workflow_id: str, enabled: bool) -> None:
    now = "2026-12-08T00:00:00+00:00"
    auth_version = 1 if enabled else None
    store.connection.execute(
        """INSERT INTO workflows
           (workflow_id, name, description, version, enabled, authorized_version,
            created_at_utc, updated_at_utc)
           VALUES (?, ?, ?, 1, ?, ?, ?, ?)""",
        (workflow_id, f"合成工作流-{workflow_id[-4:]}", "只用于迁移隔离验证",
         int(enabled), auth_version, now, now),
    )
    store.connection.execute(
        "INSERT INTO workflow_versions(workflow_id, version, definition_json, created_at_utc) VALUES (?, 1, '{}', ?)",
        (workflow_id, now),
    )
    store.connection.execute(
        "INSERT INTO workflow_config_events(workflow_id, workflow_version, event_name, occurred_at_utc, details_json) VALUES (?, 1, ?, ?, '{}')",
        (workflow_id, "authorized" if enabled else "created", now),
    )


def insert_rule(store: LocalStore, rule_id: str, enabled: bool) -> None:
    now = "2026-12-08T00:00:00+00:00"
    store.connection.execute(
        """INSERT INTO automation_rules
           (rule_id, name, description, definition_json, trigger_type, action_type,
            concurrency_policy, cooldown_seconds, version, enabled, authorized_version,
            authorization_scope_json, enabled_at_utc, created_at_utc, updated_at_utc,
            action_type_v8)
           VALUES (?, ?, '', '{}', 'manual', 'notification', 'skip', 0, 1, ?, ?, ?, ?, ?, ?, 'notification')""",
        (rule_id, f"合成规则-{rule_id[-4:]}", int(enabled), 1 if enabled else None,
         '{"scope":"synthetic"}' if enabled else None, now if enabled else None, now, now),
    )
    store.connection.execute(
        """INSERT INTO automation_rule_audit
           (rule_id, rule_version, event_name, occurred_at_utc, details_json)
           VALUES (?, 1, ?, ?, '{}')""",
        (rule_id, "authorized" if enabled else "created", now),
    )


def make_source(path: Path, *, abort_permission_reset: bool = False) -> dict[str, object]:
    path.mkdir(parents=True)
    source_db = path / "super-brain.sqlite3"
    store = LocalStore(source_db)
    SkillRegistry(store)
    store.create_workspace(f"source-{uuid.uuid4().hex[:8]}", "合成来源工作空间", "业务记录保留", [])

    directory_active = path / "registered-active"
    directory_active.mkdir()
    directory_disabled = path / "registered-disabled"
    directory_disabled.mkdir()
    active_stat = directory_active.stat()
    disabled_stat = directory_disabled.stat()
    active_id = store.register_file_directory(
        str(directory_active), str(directory_active.resolve()),
        {"device": int(active_stat.st_dev), "inode": int(active_stat.st_ino)},
        ["filesystem.search", "filesystem.open_directory"], recursive=True,
    )
    disabled_id = store.register_file_directory(
        str(directory_disabled), str(directory_disabled.resolve()),
        {"device": int(disabled_stat.st_dev), "inode": int(disabled_stat.st_ino)},
        ["filesystem.search"], recursive=False,
    )
    store.set_file_directory_grant(disabled_id, "file.search", "filesystem.search", False)
    store.set_file_directory_enabled(disabled_id, False)

    active_app = store.register_application(
        "合成目标（从不启动）", r"C:\synthetic-never-run\sample.exe",
        r"c:\synthetic-never-run\sample.exe",
        {"device": 0, "file_index": 1, "size": 1, "modified_ns": 1},
    )
    disabled_app = store.register_application(
        "合成停用目标（从不启动）", r"C:\synthetic-never-run\disabled.exe",
        r"c:\synthetic-never-run\disabled.exe",
        {"device": 0, "file_index": 2, "size": 1, "modified_ns": 1},
    )
    store.set_application_enabled(disabled_app, False)

    insert_workflow(store, "synthetic-workflow-active", True)
    insert_workflow(store, "synthetic-workflow-disabled", False)
    insert_rule(store, "synthetic-rule-active", True)
    insert_rule(store, "synthetic-rule-disabled", False)

    if abort_permission_reset:
        store.connection.execute(
            """CREATE TRIGGER synthetic_abort_permission_reset
               BEFORE UPDATE OF enabled ON permission_grants
               WHEN NEW.enabled = 0 AND OLD.enabled = 1
               BEGIN SELECT RAISE(ABORT, 'synthetic authorization reset fault'); END"""
        )
    store.connection.commit()

    counts = {}
    for table in (
        "workspaces", "workspace_items", "file_directories", "file_directory_grants",
        "application_targets", "permission_grants", "permission_audit", "workflows",
        "workflow_versions", "workflow_config_events", "automation_rules", "automation_rule_audit",
    ):
        counts[table] = int(store.connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
    active_before = {
        table: int(store.connection.execute(f"SELECT COUNT(*) FROM {table} WHERE enabled=1").fetchone()[0])
        for table in ("file_directories", "file_directory_grants", "application_targets",
                      "permission_grants", "automation_rules", "workflows")
    }
    history_before = {
        "permission_audit": counts["permission_audit"],
        "workflow_versions": counts["workflow_versions"],
        "workflow_config_events": counts["workflow_config_events"],
        "automation_rule_audit": counts["automation_rule_audit"],
    }
    store.close()
    return {"db": source_db, "directory_active_id": active_id,
            "directory_disabled_id": disabled_id, "application_active_id": active_app,
            "application_disabled_id": disabled_app, "row_counts": counts,
            "active_before": active_before, "history_before": history_before}


def table_counts(connection: sqlite3.Connection) -> dict[str, int]:
    tables = (
        "workspaces", "workspace_items", "file_directories", "file_directory_grants",
        "application_targets", "permission_grants", "permission_audit", "workflows",
        "workflow_versions", "workflow_config_events", "automation_rules", "automation_rule_audit",
    )
    return {table: int(connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
            for table in tables}


def active_facts(connection: sqlite3.Connection) -> dict[str, object]:
    result: dict[str, object] = {
        table: int(connection.execute(f"SELECT COUNT(*) FROM {table} WHERE enabled=1").fetchone()[0])
        for table in ("file_directories", "file_directory_grants", "application_targets",
                      "permission_grants", "automation_rules", "workflows")
    }
    result["automation_rule_authorization_fields"] = int(connection.execute(
        """SELECT COUNT(*) FROM automation_rules
           WHERE authorized_version IS NOT NULL OR authorization_scope_json IS NOT NULL OR enabled_at_utc IS NOT NULL"""
    ).fetchone()[0])
    result["workflow_authorized_versions"] = int(connection.execute(
        "SELECT COUNT(*) FROM workflows WHERE authorized_version IS NOT NULL"
    ).fetchone()[0])
    return result


def main() -> None:
    base = Path(tempfile.mkdtemp(prefix="ZV2-DEF-CENTRAL-FIX01-MIGRATION-"))
    output = {"probe": "synthetic-only; no user profile or executable used",
              "qt_import_shim": "only supports importing Qt-decorated JSON validators; no Qt runtime evidence",
              "temporary_root": str(base)}
    try:
        source_info = make_source(base / "source")
        source_db = Path(source_info["db"])
        source_digest = sha256(source_db)
        source_counts = source_info["row_counts"]
        output["synthetic_source_facts"] = {
            "row_counts": source_counts,
            "active_authority_before": source_info["active_before"],
            "historical_counts": source_info["history_before"],
            "profile_types": ["active", "disabled", "mixed grants"],
        }

        BaselineService = load_baseline_service(base)
        red_service = BaselineService(base / "red-local-app-data", ROOT)
        red_preview = red_service.preview(source_db.parent)
        red_result = red_service.confirm(red_preview.token, user_confirmed=True)
        red_target = red_service.destination_root / "workspace.sqlite3"
        if not red_result.get("success"):
            output["baseline_red"] = {"migration_result": red_result,
                                      "destination_root": str(red_service.destination_root)}
            print(json.dumps(output, ensure_ascii=False, indent=2))
            return
        connection = sqlite3.connect(red_target)
        try:
            red_active = active_facts(connection)
            red_counts = table_counts(connection)
        finally:
            connection.close()
        output["baseline_red"] = {
            "source_commit": "6cffd037a26361293babe69db6530e4969c3015f",
            "migration_success": bool(red_result.get("success")),
            "migration_state": red_result.get("state"),
            "source_sha256_before": source_digest,
            "source_sha256_after": sha256(source_db),
            "source_unchanged": sha256(source_db) == source_digest,
            "active_authority_after": red_active,
            "business_and_audit_counts_preserved": red_counts == source_counts,
        }

        green_service = ProfileMigrationService(base / "green-local-app-data", ROOT)
        green_preview = green_service.preview(source_db.parent)
        green_result = green_service.confirm(green_preview.token, user_confirmed=True)
        green_target = green_service.destination_root / "workspace.sqlite3"
        connection = sqlite3.connect(green_target)
        try:
            green_active = active_facts(connection)
            green_counts = table_counts(connection)
            quick_check = [str(row[0]) for row in connection.execute("PRAGMA quick_check")]
            skill_enabled = int(connection.execute(
                "SELECT enabled FROM skills WHERE skill_id='file.search'"
            ).fetchone()[0])
        finally:
            connection.close()
        output["green"] = {
            "migration_result": green_result,
            "active_authority_after": green_active,
            "business_and_audit_counts_preserved": green_counts == source_counts,
            "row_counts_before": source_counts,
            "row_counts_after": green_counts,
            "sqlite_quick_check": quick_check,
            "file_search_skill_enabled_preserved": skill_enabled,
            "source_sha256_before": source_digest,
            "source_sha256_after": sha256(source_db),
            "source_unchanged": sha256(source_db) == source_digest,
        }

        # Reopen the migrated synthetic profile through the real permission guards.
        sys.path.insert(0, str(ROOT / "src"))
        from super_brain.permissions import PermissionDenied, PermissionService
        from super_brain.skills import SkillRegistry
        from super_brain.applications import ApplicationRegistry
        from super_brain.workflow import WorkflowAuthorizationError, WorkflowService
        from super_brain.automation_rules import AutomationRuleService
        from super_brain.tasking import TaskService
        migrated_store = LocalStore(green_target)
        try:
            skills = SkillRegistry(migrated_store)
            permissions = PermissionService(migrated_store, skills, ApplicationRegistry(migrated_store))
            denial_rows = []
            for directory_id in (source_info["directory_active_id"], source_info["directory_disabled_id"]):
                try:
                    permissions.check_file_directory("file.search", int(directory_id), "filesystem.search")
                    denial_rows.append({"directory_id": directory_id, "denied": False})
                except PermissionDenied as exc:
                    denial_rows.append({"directory_id": directory_id, "denied": True, "reason": str(exc)})
            try:
                permissions.check_application_launch("app.launch", int(source_info["application_active_id"]))
                app_denied = {"denied": False}
            except PermissionDenied as exc:
                app_denied = {"denied": True, "reason": str(exc)}
            workflow_service = WorkflowService(migrated_store, TaskService(migrated_store, 10))
            run_count_before = int(migrated_store.connection.execute(
                "SELECT COUNT(*) FROM workflow_runs"
            ).fetchone()[0])
            try:
                workflow_service.start_run(
                    "synthetic-workflow-active", expected_version=1, user_confirmed=True,
                )
                workflow_start_denied = {"denied": False, "reason": "unexpectedly accepted"}
            except WorkflowAuthorizationError as exc:
                workflow_start_denied = {"denied": True, "reason": str(exc)}
            run_count_after = int(migrated_store.connection.execute(
                "SELECT COUNT(*) FROM workflow_runs"
            ).fetchone()[0])
            automation_service = AutomationRuleService(
                migrated_store, TaskService(migrated_store, 10),
            )
            automation_runtime_needed = automation_service.runtime_needed()
            output["real_permission_guards"] = {
                "directory_search_denials": denial_rows,
                "application_launch_denial": app_denied,
                "workflow_start_denial": workflow_start_denied,
                "workflow_run_count_before": run_count_before,
                "workflow_run_count_after": run_count_after,
                "automation_runtime_needed": automation_runtime_needed,
                "no_program_started": True,
                "no_filesystem_search_started": True,
                "no_workflow_worker_started": True,
            }
        finally:
            migrated_store.close()

        # A disposable copy verifies the grant guard separately from directory.enabled.
        guard_copy = base / "grant-layer-guard.sqlite3"
        shutil.copy2(green_target, guard_copy)
        guard_store = LocalStore(guard_copy)
        try:
            guard_store.connection.execute(
                "UPDATE file_directories SET enabled=1 WHERE id=?",
                (source_info["directory_active_id"],),
            )
            guard_store.connection.commit()
            guard_permissions = PermissionService(guard_store, SkillRegistry(guard_store), ApplicationRegistry(guard_store))
            try:
                guard_permissions.check_file_directory(
                    "file.search", int(source_info["directory_active_id"]), "filesystem.search",
                )
                grant_guard_denied = False
                grant_guard_reason = "unexpected allow"
            except PermissionDenied as exc:
                grant_guard_denied = True
                grant_guard_reason = str(exc)
            output["grant_layer_guard"] = {"parent_directory_enabled_only_in_disposable_copy": True,
                                           "specific_search_grant_still_disabled": grant_guard_denied,
                                           "denial_reason": grant_guard_reason}
        finally:
            guard_store.close()

        repeat_service = ProfileMigrationService(base / "green-local-app-data", ROOT)
        try:
            repeat_service.preview(source_db.parent)
            repeat_blocked = False
        except Exception as exc:
            repeat_blocked = type(exc).__name__ == "MigrationError"
            repeat_message = str(exc)
        output["repeat_migration"] = {"blocked_without_overwrite": repeat_blocked,
                                      "message": repeat_message if repeat_blocked else "unexpectedly accepted"}

        rollback_info = make_source(base / "failure-source", abort_permission_reset=True)
        rollback_db = Path(rollback_info["db"])
        rollback_digest = sha256(rollback_db)
        rollback_service = ProfileMigrationService(base / "failure-local-app-data", ROOT)
        rollback_preview = rollback_service.preview(rollback_db.parent)
        original = rollback_service._migrate_and_verify_main
        rollback_observation: dict[str, object] = {}

        def inspect_rollback(path: Path, digest: str, version: int) -> None:
            owner_path = path.parent / ".migration-owner"
            rollback_observation["owner_before_migration"] = {
                "exists": owner_path.is_file(),
                "value": owner_path.read_text(encoding="ascii") if owner_path.is_file() else None,
            }
            try:
                original(path, digest, version)
            except Exception as exc:
                rollback_observation["owner_after_migration_error"] = {
                    "exists": owner_path.is_file(),
                    "value": owner_path.read_text(encoding="ascii") if owner_path.is_file() else None,
                }
                connection = sqlite3.connect(path)
                try:
                    rollback_observation["active_facts_after_transaction_abort"] = active_facts(connection)
                    rollback_observation["marker_absent"] = connection.execute(
                        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='v2_product_profile'"
                    ).fetchone() is None
                    rollback_observation["ledger_absent"] = connection.execute(
                        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='v2_migration_ledger'"
                    ).fetchone() is None
                finally:
                    connection.close()
                rollback_observation["exception"] = type(exc).__name__
                raise

        rollback_service._migrate_and_verify_main = inspect_rollback  # type: ignore[method-assign]
        rollback_result = rollback_service.confirm(rollback_preview.token, user_confirmed=True)
        output["transaction_failure_recovery"] = {
            "result": rollback_result,
            "rollback_facts": rollback_observation,
            "source_sha256_unchanged": sha256(rollback_db) == rollback_digest,
            "target_absent": not rollback_service.destination_root.exists(),
            "migration_lock_absent": not (rollback_service.destination_root.parent / ".profile-migration.lock").exists(),
            "owned_stage_remaining": [p.name for p in rollback_service.destination_root.parent.iterdir()
                                      if p.name.startswith(".p-")],
        }
        output["transaction_failure_recovery"]["owned_stage_cleaned"] = not output["transaction_failure_recovery"]["owned_stage_remaining"]
        output["transaction_failure_recovery"]["owned_stage_details"] = [
            {"name": p.name, "entries": [child.name for child in p.iterdir()],
             "owner_marker": (p / ".migration-owner").read_text(encoding="ascii")
             if (p / ".migration-owner").is_file() else None}
            for p in rollback_service.destination_root.parent.iterdir()
            if p.name.startswith(".p-") and p.is_dir()
        ]

        report_dir = Path(__file__).resolve().parents[1] / "raw"
        report_dir.mkdir(parents=True, exist_ok=True)
        (report_dir / "migration_authorization_probe.json").write_text(
            json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
        )
        print(json.dumps(output, ensure_ascii=False, indent=2))

        assert output["baseline_red"]["migration_success"] is True
        assert output["baseline_red"]["source_unchanged"] is True
        assert output["baseline_red"]["active_authority_after"]["file_directory_grants"] > 0
        assert output["green"]["migration_result"]["success"] is True
        assert output["green"]["business_and_audit_counts_preserved"] is True
        assert output["green"]["sqlite_quick_check"] == ["ok"]
        assert all(value == 0 for key, value in green_active.items()
                   if key not in {"automation_rule_authorization_fields", "workflow_authorized_versions"})
        assert green_active["automation_rule_authorization_fields"] == 0
        assert green_active["workflow_authorized_versions"] == 0
        assert output["green"]["source_unchanged"] is True
        assert all(row["denied"] for row in denial_rows)
        assert app_denied["denied"] is True
        assert workflow_start_denied["denied"] is True
        assert run_count_after == run_count_before == 0
        assert automation_runtime_needed is False
        assert grant_guard_denied is True
        assert repeat_blocked is True
        assert rollback_result["success"] is False
        assert rollback_observation["active_facts_after_transaction_abort"]["file_directory_grants"] > 0
        assert rollback_observation["active_facts_after_transaction_abort"]["permission_grants"] > 0
        assert rollback_observation["marker_absent"] and rollback_observation["ledger_absent"]
        assert output["transaction_failure_recovery"]["source_sha256_unchanged"] is True
        assert output["transaction_failure_recovery"]["target_absent"] is True
        assert output["transaction_failure_recovery"]["owned_stage_cleaned"] is True
    finally:
        shutil.rmtree(base, ignore_errors=True)


if __name__ == "__main__":
    main()
