from __future__ import annotations

import hashlib
import ast
from dataclasses import replace
import json
import sqlite3
import socket
import threading
import time
import zipfile
from concurrent.futures import Future
from datetime import datetime, timezone
from pathlib import Path

import pytest

from super_brain.config import write_default_config
from super_brain.diagnostics import (
    MAX_PACKAGE_BYTES,
    PACKAGE_FILES,
    Check,
    DiagnosticCancelled,
    ModuleStatus,
    DiagnosticsService,
    SkillStatus,
    export_diagnostic_package,
    write_diagnostic_package,
)
from super_brain.diagnostics_gui import DiagnosticCenterWindow
from super_brain.storage import LocalStore, SCHEMA_VERSION
from super_brain.tasking import TaskService


@pytest.fixture
def diagnostic_env(tmp_path: Path):
    database_dir = tmp_path / "private diagnostics [with spaces] % area"
    database_dir.mkdir()
    database = database_dir / "super brain.sqlite3"
    store = LocalStore(database)
    tasks = TaskService(store, 10)
    write_default_config(tmp_path / "config.ini")
    try:
        yield tmp_path, database, store, tasks, DiagnosticsService(database, tmp_path)
    finally:
        store.close()


def _hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_read_only_schema_and_module_compatibility(diagnostic_env):
    _root, database, _store, _tasks, service = diagnostic_env
    before = _hash(database)
    result = service.run()
    after = _hash(database)

    assert before == after
    assert result.database_state == "read_only_success"
    assert result.schema_version == SCHEMA_VERSION == 12
    assert result.table_count == result.table_total
    assert result.index_count == result.index_total
    assert result.missing_column_count == 0
    assert {module.module_id for module in result.modules} == {
        "device_monitoring", "file_tools", "workspaces", "automation", "workflows",
        "application_launch", "task_coordination", "window_center", "quick_commands", "clipboard_tools",
        "skills_tasks", "self_diagnostics", "scenarios",
    }
    window = next(item for item in result.modules if item.module_id == "window_center")
    assert window.present is True
    assert window.dependencies_available is True
    assert window.dependency_profile == "stdlib_win32_tk"
    assert window.permission_configured == "per_operation"
    if __import__("platform").system() != "Windows":
        assert window.platform_support == "unsupported"
        assert window.can_execute == "blocked"
    assert any(item.check_id == "schema" and item.severity == "normal" for item in result.checks)


def test_missing_module_invalid_configuration_and_schema_failure_are_classified(diagnostic_env):
    root, database, store, _tasks, _service = diagnostic_env
    marker = "SBSECRET_CONFIG_PRIVATE_VALUE"
    (root / "config.ini").write_text(marker, encoding="utf-8")
    service = DiagnosticsService(
        database, root,
        module_probe=lambda name: name != "workflow",
    )
    result = service.run()
    by_id = {item.check_id: item for item in result.checks}
    assert by_id["configuration"].severity == "error"
    assert by_id["module_dependencies"].severity == "error"
    assert any(item.module_id == "workflows" and item.present is False for item in result.modules)
    assert marker not in json.dumps(result.to_export_document(), ensure_ascii=False)

    import_failure = DiagnosticsService(
        database, root,
        module_probe=lambda name: (True, False) if name == "workflow" else (True, True),
    ).run()
    workflow_module = next(item for item in import_failure.modules if item.module_id == "workflows")
    assert workflow_module.present is True and workflow_module.dependencies_available is False
    assert next(item for item in import_failure.checks if item.check_id == "module_dependencies").code == "module_dependency_missing"

    with store.connection:
        store.connection.execute("DROP INDEX idx_samples_time")
    broken = service.run()
    assert broken.missing_index_count == 1
    assert next(item for item in broken.checks if item.check_id == "database_objects").severity == "error"


def test_empty_or_newer_database_does_not_claim_a_successful_check(tmp_path: Path):
    database = tmp_path / "future.sqlite3"
    connection = sqlite3.connect(database)
    connection.execute("PRAGMA user_version = 13")
    connection.commit()
    connection.close()
    write_default_config(tmp_path / "config.ini")
    result = DiagnosticsService(database, tmp_path, module_probe=lambda _name: True).run()
    assert result.schema_version == 13
    assert result.database_state == "read_only_success"
    assert next(item for item in result.checks if item.check_id == "schema").severity == "error"
    assert result.table_count == 0


def test_corrupt_database_falls_back_to_unknown_without_exposing_error(diagnostic_env):
    root, database, store, _tasks, _service = diagnostic_env
    store.close()
    database.write_bytes(b"not a sqlite database; SBSECRET_DB_CORRUPTION_PATH")
    result = DiagnosticsService(database, root).run()
    assert result.database_state == "unavailable"
    assert next(item for item in result.checks if item.check_id == "database").severity == "unknown"
    assert "SBSECRET_DB_CORRUPTION_PATH" not in json.dumps(result.to_export_document(), ensure_ascii=False)


def test_locked_database_returns_unknown_without_waiting_unboundedly(diagnostic_env):
    _root, database, _store, _tasks, service = diagnostic_env
    locker = sqlite3.connect(database, timeout=0)
    try:
        locker.execute("BEGIN EXCLUSIVE")
        started = time.monotonic()
        result = service.run()
        elapsed = time.monotonic() - started
        assert result.database_state == "busy"
        assert next(item for item in result.checks if item.check_id == "database").severity == "unknown"
        assert next(item for item in result.checks if item.check_id == "skills").severity == "unknown"
        assert all(item.registered is None for item in result.skills)
        assert elapsed < 1.5
    finally:
        locker.rollback()
        locker.close()


def test_skill_and_task_aggregates_and_manual_review(diagnostic_env):
    root, _database, store, tasks, service = diagnostic_env
    task_id = "diagnostic-test-pending"
    store.create_task(task_id, "app.launch", origin="user")
    tasks.set_skill_enabled("file.search", False)
    timestamp = datetime.now(timezone.utc).isoformat()
    with store.connection:
        cursor = store.connection.execute(
            """INSERT INTO file_directories
               (display_path, canonical_path, directory_identity_json, enabled, created_at_utc, updated_at_utc)
               VALUES ('diagnostic-only', 'diagnostic-only', '{}', 1, ?, ?)""",
            (timestamp, timestamp),
        )
        store.connection.execute(
            """INSERT INTO file_directory_grants
               (directory_id, skill_id, permission, recursive, enabled, created_at_utc, updated_at_utc)
               VALUES (?, 'file.rename', 'filesystem.rename', 1, 1, ?, ?)""",
            (int(cursor.lastrowid), timestamp, timestamp),
        )
        app_target = store.connection.execute(
            """INSERT INTO application_targets
               (display_name, executable_path, canonical_path, file_identity_json, enabled,
                created_at_utc, updated_at_utc)
               VALUES ('diagnostic-only-app', 'virtual-app.exe', 'virtual-app.exe', '{}', 1, ?, ?)""",
            (timestamp, timestamp),
        )
        store.connection.execute(
            """INSERT INTO permission_grants
               (skill_id, permission, target_id, enabled, created_at_utc, updated_at_utc)
               VALUES ('app.launch', 'application.launch', ?, 1, ?, ?)""",
            (int(app_target.lastrowid), timestamp, timestamp),
        )
    queue = store.connection.execute(
        "SELECT queue_id FROM coordination_jobs WHERE source_kind='task' AND source_id=?", (task_id,),
    ).fetchone()
    assert queue is not None
    with store.connection:
        store.connection.execute(
            "UPDATE coordination_jobs SET state='needs_review' WHERE queue_id=?", (queue["queue_id"],),
        )

    result = service.run()
    skill = next(item for item in result.skills if item.skill_id == "file.search")
    assert skill.registered is True and skill.enabled is False
    assert result.aggregates["tasks"]["pending"] == 1
    assert result.aggregates["manual_review"] == 1
    assert next(item for item in result.checks if item.check_id == "manual_review").severity == "attention"
    file_module = next(item for item in result.modules if item.module_id == "file_tools")
    assert file_module.permission_configured == "configured"
    assert file_module.can_execute == "target_recheck_required"  # The path is revalidated on use.
    app_module = next(item for item in result.modules if item.module_id == "application_launch")
    assert app_module.permission_configured == "configured"
    assert app_module.can_execute == "target_recheck_required"
    exported = result.to_export_document()
    assert len(exported["skills"]) == 9
    assert exported["aggregates"]["manual_review"] == 1


def test_unknown_application_task_is_counted_for_manual_review(diagnostic_env):
    _root, _database, store, _tasks, service = diagnostic_env
    task_id = "diagnostic-unknown-launch"
    store.create_task(task_id, "app.launch", origin="user")
    store.transition_task(
        task_id, "failed", event_name="launch_outcome_unknown",
        result={"outcome": "unknown_needs_review"},
        failure_reason="人工核对任务结果",
        details={"outcome": "unknown_needs_review"},
    )

    result = service.run()

    assert result.aggregates["manual_review"] == 1
    assert result.aggregates["unknown_outcomes"] == 1
    assert next(item for item in result.checks if item.check_id == "manual_review").severity == "attention"


def test_export_is_fixed_field_whitelist_and_excludes_private_paths_and_text(diagnostic_env, tmp_path: Path):
    root, database, store, _tasks, service = diagnostic_env
    markers = (
        "SBSECRET_PRIVATE_PATH_MARKER", "SBSECRET_WINDOW_TITLE_MARKER",
        "SBSECRET_CLIPBOARD_BODY_MARKER", "SBSECRET_NOTE_BODY_MARKER",
        "SBSECRET_FILENAME_MARKER",
    )
    private_path = str(root / markers[0] / "私人资料 [草稿];.exe")
    timestamp = datetime.now(timezone.utc).isoformat()
    with store.connection:
        app_cursor = store.connection.execute(
            """INSERT INTO application_targets
           (display_name, executable_path, canonical_path, file_identity_json, enabled,
            created_at_utc, updated_at_utc)
           VALUES (?, ?, ?, ?, 1, ?, ?)""",
            (markers[1], private_path, private_path.casefold(), json.dumps({"path": private_path}), timestamp, timestamp),
        )
        directory_cursor = store.connection.execute(
            """INSERT INTO file_directories
           (display_path, canonical_path, directory_identity_json, enabled, created_at_utc, updated_at_utc)
           VALUES (?, ?, ?, 1, ?, ?)""",
            (private_path, private_path.casefold(), json.dumps({"special": markers[4]}), timestamp, timestamp),
        )
    case_id = store.create_health_case(
        markers[4], "test_case", evidence_source="manual", details=markers[3],
    )
    store.add_health_note(case_id, "observation", markers[3], evidence_source="manual")
    store.create_task("SBSECRET_TASK_ID_MARKER", "app.launch", origin="user", target_path=private_path)
    file_task_id = "SBSECRET_FILE_TASK_MARKER"
    store.create_task(file_task_id, "file.rename", origin="user", target_path=private_path)
    with store.connection:
        store.connection.execute(
            """INSERT INTO file_operation_plans
               (plan_id, task_id, directory_id, operation, plan_version, state, created_at_utc)
               VALUES ('safe-plan-id', ?, ?, 'rename', 1, 'pending', ?)""",
            (file_task_id, int(directory_cursor.lastrowid), timestamp),
        )
        store.connection.execute(
            """INSERT INTO file_operation_items
               (task_id, item_index, source_path, destination_path, source_identity_json,
                parent_identity_json, preflight_state, state, result_json)
               VALUES (?, 0, ?, ?, '{}', '{}', 'ready', 'pending', '{}')""",
            (file_task_id, private_path + "/" + markers[4] + " [a].txt", private_path + "/target.txt"),
        )
        store.connection.execute(
            "UPDATE tasks SET failure_reason=?, result_json=? WHERE task_id=?",
            (markers[3], json.dumps({"private": markers[2]}), "SBSECRET_TASK_ID_MARKER"),
        )
    # Database/config paths are not export fields either.
    before = _hash(database)
    snapshot = service.run()
    package = tmp_path / "safe-diagnostic.zip"
    size = write_diagnostic_package(snapshot, package)
    assert size == package.stat().st_size <= MAX_PACKAGE_BYTES
    assert _hash(database) == before
    with zipfile.ZipFile(package) as archive:
        assert tuple(sorted(archive.namelist())) == tuple(sorted(PACKAGE_FILES))
        payload = b"".join(archive.read(name) for name in archive.namelist())
        document = json.loads(archive.read("diagnostic.json"))
        assert set(document) == {
            "diagnostic_format_version", "tool_version", "generated_at_utc", "application",
            "runtime", "database", "checks", "overall_severity", "skills", "modules", "aggregates", "device_state",
        }
    for marker in markers + (
        "SBSECRET_TASK_ID_MARKER", "SBSECRET_FILE_TASK_MARKER", str(root), str(database.parent),
    ):
        assert marker.encode("utf-8") not in payload


def test_export_builder_drops_unapproved_field_values(diagnostic_env):
    _root, _database, _store, _tasks, service = diagnostic_env
    snapshot = service.run()
    marker = "SBSECRET_unreviewed_C:/Users/private"
    polluted = replace(
        snapshot,
        checks=snapshot.checks + (Check("configuration", "error", marker), Check(marker, "error", marker)),
        skills=(SkillStatus(marker, True, True),),
        modules=(ModuleStatus(marker, True, True, marker, marker, marker, marker),),
        runtime={"os_family": marker, "python_version": marker, "architecture": marker},
        aggregates={"tasks": {marker: 999}, marker: marker},
        missing_tables=(marker,), missing_indexes=(marker,), missing_columns=(marker,),
    )
    document = polluted.to_export_document()
    encoded = json.dumps(document, ensure_ascii=False)
    assert marker not in encoded
    assert document["runtime"] == {
        "os_family": "unknown", "python_version": "unknown", "architecture": "unknown",
    }
    assert document["aggregates"]["tasks"] == {}
    assert document["database"]["missing_table_ids"] == []
    assert all(item["code"] != marker for item in document["checks"])


def test_export_cancel_does_not_create_file_and_existing_file_is_not_overwritten(diagnostic_env, tmp_path, monkeypatch):
    _root, _database, _store, _tasks, service = diagnostic_env
    snapshot = service.run()
    destination = tmp_path / "should-not-exist.zip"
    assert export_diagnostic_package(snapshot, confirmed=False, destination=destination) is None
    assert export_diagnostic_package(snapshot, confirmed=True, destination=None) is None
    assert not destination.exists()

    existing = tmp_path / "existing.zip"
    existing.write_bytes(b"keep")
    with pytest.raises(FileExistsError):
        write_diagnostic_package(snapshot, existing)
    assert existing.read_bytes() == b"keep"


def test_export_failure_removes_only_new_partial_file(diagnostic_env, tmp_path, monkeypatch):
    _root, _database, _store, _tasks, service = diagnostic_env
    snapshot = service.run()
    destination = tmp_path / "partial.zip"
    original = zipfile.ZipFile.writestr

    def fail_on_readme(self, zinfo_or_arcname, data, *args, **kwargs):
        if zinfo_or_arcname == "README.txt":
            raise OSError("SBSECRET_PRIVATE_PATH_MARKER")
        return original(self, zinfo_or_arcname, data, *args, **kwargs)

    monkeypatch.setattr(zipfile.ZipFile, "writestr", fail_on_readme)
    with pytest.raises(OSError):
        write_diagnostic_package(snapshot, destination)
    assert not destination.exists()


def test_row_and_archive_output_are_strictly_bounded(diagnostic_env, tmp_path: Path):
    _root, _database, store, _tasks, service = diagnostic_env
    for index in range(32):
        store.create_task(f"bounded-{index}", "app.launch", origin="user")
    result = service.run()
    document = result.to_export_document()
    assert len(document["skills"]) <= 9
    assert len(document["modules"]) <= 14
    assert len(document["checks"]) <= 64
    assert len(document["aggregates"]["tasks"]) <= 8
    package = tmp_path / "bounded.zip"
    assert write_diagnostic_package(result, package) <= MAX_PACKAGE_BYTES


def test_cancellation_interrupts_readonly_service(diagnostic_env):
    _root, _database, _store, _tasks, service = diagnostic_env
    event = threading.Event()
    event.set()
    with pytest.raises(DiagnosticCancelled):
        service.run(event)


def test_diagnostic_path_has_no_network_calls_or_external_command_execution(diagnostic_env, monkeypatch):
    _root, _database, _store, _tasks, service = diagnostic_env

    def deny_network(*_args, **_kwargs):
        raise AssertionError("diagnostics must not use network APIs")

    monkeypatch.setattr(socket, "create_connection", deny_network)
    monkeypatch.setattr(socket, "socket", deny_network)
    snapshot = service.run()
    assert snapshot.database_state == "read_only_success"

    source = Path(__import__("super_brain.diagnostics", fromlist=["__file__"]).__file__).read_text(encoding="utf-8")
    tree = ast.parse(source)
    imports = {
        alias.name.split(".", 1)[0]
        for node in ast.walk(tree)
        if isinstance(node, (ast.Import, ast.ImportFrom))
        for alias in (node.names if isinstance(node, ast.Import) else (ast.alias(node.module or "", ""),))
    }
    assert not imports.intersection({"requests", "urllib", "http", "socket", "subprocess"})
    forbidden_calls = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        if isinstance(node.func, ast.Name) and node.func.id in {"eval", "exec"}:
            forbidden_calls.append(node.func.id)
        if (isinstance(node.func, ast.Attribute) and node.func.attr in {"system", "popen"}
                and isinstance(node.func.value, ast.Name) and node.func.value.id == "os"):
            forbidden_calls.append(f"os.{node.func.attr}")
    assert forbidden_calls == []


def test_gui_check_is_submitted_without_waiting_and_close_requests_cancel():
    center = object.__new__(DiagnosticCenterWindow)
    pending = Future()

    class Button:
        def __init__(self):
            self.states = []

        def configure(self, **kwargs):
            self.states.append(kwargs)

    class Executor:
        def submit(self, function, *args, **kwargs):
            assert function.__self__ is service
            assert function.__name__ == "run"
            return pending

    class Window:
        def __init__(self):
            self.cancelled = []
            self.destroyed = False

        def after_cancel(self, identifier):
            self.cancelled.append(identifier)

        def destroy(self):
            self.destroyed = True

    class Service:
        def run(self, _cancel_event):
            raise AssertionError("worker body must not run on the GUI callback")

    service = Service()
    center.closed = False
    center.service = service
    center.future = None
    center.executor = Executor()
    center.cancel_event = threading.Event()
    center.run_button = Button()
    center.cancel_button = Button()
    center.export_button = Button()
    center._set_text = lambda _value: None
    center._schedule_poll = lambda: None
    started = time.monotonic()
    center.start_check()
    assert time.monotonic() - started < 0.1
    assert center.future is pending and not pending.done()
    assert center.cancel_event.is_set() is False

    center.window = Window()
    center._poll_id = "poll"
    center.close()
    assert center.cancel_event.is_set()
    assert center.window.cancelled == ["poll"]
    assert center.window.destroyed

def test_diagnostic_ui_renders_authoritative_schema_version_and_unknown(diagnostic_env):
    _root, _database, _store, _tasks, service = diagnostic_env
    snapshot = service.run()

    class TextSink:
        def __init__(self):
            self.value = ""

        def configure(self, **_kwargs):
            pass

        def delete(self, *_args):
            self.value = ""

        def insert(self, _index, value):
            self.value = value

    center = object.__new__(DiagnosticCenterWindow)
    center.output = TextSink()
    center._render_snapshot(snapshot)

    assert snapshot.schema_version == SCHEMA_VERSION == 12
    assert "• 本地数据格式：12 / 预期 12" in center.output.value

    center._render_snapshot(replace(snapshot, schema_version=None))
    assert "• 本地数据格式：无法读取 / 预期 12" in center.output.value
