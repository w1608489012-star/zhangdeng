"""APP-CORE-CLOSURE01 regression tests. All records and files are isolated fixtures."""
from __future__ import annotations

import os
import sqlite3
import sys
from pathlib import Path

import pytest

APP_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = APP_ROOT.parents[1]
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))
if str(REPOSITORY_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT / "src"))

from domain.application_catalog import ApplicationCatalogAdapter
from domain.application_execution_lab import ApplicationExecutionLabAdapter, _FixedTestSubstitute
from domain.window_switch_lab import WindowSwitchLabAdapter
from workspace_core_bridge import create_isolated_bridge


def _window_lab():
    core = create_isolated_bridge(REPOSITORY_ROOT, include_window_fixture=True)
    adapter = WindowSwitchLabAdapter(
        core.tasks, isolated_root=core.isolated_root, fixture=core._window_fixture,
    )
    adapter.set_page_active(True)
    return core, adapter


def _switch(adapter, row_index=0):
    assert adapter.refresh()
    rows = [row for row in adapter.window_rows if row["operable"]]
    row = rows[row_index]
    assert adapter.select_window(row["token"])
    assert adapter.prepare_preview(row["token"])
    token = str(adapter.preview["token"])
    return adapter.confirm_switch(token)


def _execution_lab():
    core = create_isolated_bridge(REPOSITORY_ROOT)
    catalog = ApplicationCatalogAdapter(core.tasks, isolated_root=core.isolated_root)
    catalog.set_page_active(True)
    candidate = next(row for row in catalog.candidates if row["location_label"] == "合成目录 A")
    assert catalog.prepare_action(candidate["token"], "register")
    assert catalog.confirm_action(catalog.preview["token"])
    catalog.set_page_active(True)
    adapter = ApplicationExecutionLabAdapter(
        core.tasks, catalog, enabled=True, execution_consumers=(),
    )
    adapter.set_page_active(True)
    return core, catalog, adapter


def _row(catalog):
    return next(row for row in catalog.candidates if row["location_label"] == "合成目录 A")


def test_red_window_switches_support_success_denial_success_in_one_session():
    core, adapter = _window_lab()
    try:
        assert _switch(adapter, 0)
        assert adapter.last_result["state"] == "verified_simulated_result"

        original_execute = adapter._service.execute_switch

        def deny_at_v1_claim(request):
            with core.tasks.store.connection:
                core.tasks.store.connection.execute(
                    "UPDATE skills SET enabled=0 WHERE skill_id='desktop.window.switch'"
                )
            return original_execute(request)

        adapter._service.execute_switch = deny_at_v1_claim
        assert not _switch(adapter, 1)
        task_ids = [row["task_id"] for row in core.tasks.store.connection.execute(
            "SELECT task_id FROM tasks WHERE skill_id='desktop.window.switch' ORDER BY rowid"
        ).fetchall()]
        states = [adapter._verify_task(task_id)["state"] for task_id in task_ids]
        assert states == [
            "verified_simulated_result", "verified_execution_gate_denied",
        ]
        assert not adapter.unresolved
        assert adapter.backend_activation_count == 1

        with core.tasks.store.connection:
            core.tasks.store.connection.execute(
                "UPDATE skills SET enabled=1 WHERE skill_id='desktop.window.switch'"
            )
        adapter._service.execute_switch = original_execute
        assert _switch(adapter, 2)
        assert adapter.last_result["state"] == "verified_simulated_result"
        assert adapter.backend_activation_count == 2
        assert not adapter.unresolved
        rows = core.tasks.store.connection.execute(
            "SELECT status, authorization_decision, execution_attempted_at_utc "
            "FROM tasks WHERE skill_id='desktop.window.switch' ORDER BY rowid"
        ).fetchall()
        assert [row["status"] for row in rows] == ["completed", "failed", "completed"]
        assert [row["authorization_decision"] for row in rows] == ["approved", "denied", "approved"]
        assert all(row["execution_attempted_at_utc"] for row in rows)
    finally:
        adapter.close()
        core.close()


def test_red_three_independent_successful_switches_use_per_operation_counts():
    core, adapter = _window_lab()
    try:
        tokens = []
        task_ids = []
        deltas = []
        start_activation = adapter.backend_activation_count
        activation_before = start_activation

        def run(index):
            nonlocal activation_before
            assert adapter.refresh()
            rows = [row for row in adapter.window_rows if row["operable"]]
            row = rows[index]
            assert adapter.select_window(row["token"])
            assert adapter.prepare_preview(row["token"])
            token = str(adapter.preview["token"])
            result = adapter.confirm_switch(token)
            assert result
            assert adapter.last_result["state"] == "verified_simulated_result"
            task = core.tasks.store.connection.execute(
                "SELECT task_id FROM tasks WHERE skill_id='desktop.window.switch' ORDER BY rowid DESC LIMIT 1"
            ).fetchone()
            assert task is not None
            task_id = str(task["task_id"])
            assert not adapter.unresolved
            tokens.append(token)
            task_ids.append(task_id)
            delta = adapter.backend_activation_count - activation_before
            deltas.append(delta)
            activation_before = adapter.backend_activation_count
            assert delta == 1

        run(0)
        run(0)
        run(1)

        assert len(set(task_ids)) == 3
        assert len(set(tokens)) == 3
        assert deltas == [1, 1, 1]
        rows = core.tasks.store.connection.execute(
            "SELECT task_id, status, authorization_decision, execution_attempted_at_utc "
            "FROM tasks WHERE skill_id='desktop.window.switch' ORDER BY rowid"
        ).fetchall()
        assert [str(row["task_id"]) for row in rows] == task_ids
        assert [row["status"] for row in rows] == ["completed"] * 3
        assert [row["authorization_decision"] for row in rows] == ["approved"] * 3
        assert all(row["execution_attempted_at_utc"] for row in rows)
        assert adapter.backend_activation_count == start_activation + 3
    finally:
        adapter.close()
        core.close()


def test_red_first_v1_gate_denial_is_terminal_then_new_switch_can_succeed():
    core, adapter = _window_lab()
    try:
        original_execute = adapter._service.execute_switch

        def reject_at_v1_claim(request):
            with core.tasks.store.connection:
                core.tasks.store.connection.execute(
                    "UPDATE skills SET enabled=0 WHERE skill_id='desktop.window.switch'"
                )
            return original_execute(request)

        adapter._service.execute_switch = reject_at_v1_claim
        assert not _switch(adapter, 0)
        first = core.tasks.store.connection.execute(
            "SELECT task_id, status, authorization_decision, execution_attempted_at_utc "
            "FROM tasks WHERE skill_id='desktop.window.switch' ORDER BY rowid"
        ).fetchall()
        assert len(first) == 1
        assert (first[0]["status"], first[0]["authorization_decision"]) == ("failed", "denied")
        assert first[0]["execution_attempted_at_utc"]
        assert adapter._verify_task(str(first[0]["task_id"]))["state"] == "verified_execution_gate_denied"
        assert adapter.backend_activation_count == 0
        assert not adapter.unresolved

        with core.tasks.store.connection:
            core.tasks.store.connection.execute(
                "UPDATE skills SET enabled=1 WHERE skill_id='desktop.window.switch'"
            )
        adapter._service.execute_switch = original_execute
        assert _switch(adapter, 1)
        assert adapter.last_result["state"] == "verified_simulated_result"
        assert adapter.backend_activation_count == 1
        assert not adapter.unresolved
    finally:
        adapter.close()
        core.close()


def test_red_window_verification_is_bound_to_current_full_identity_and_request():
    core, adapter = _window_lab()
    try:
        assert _switch(adapter, 0)
        task_id = str(core.tasks.store.connection.execute(
            "SELECT task_id FROM tasks WHERE skill_id='desktop.window.switch' ORDER BY rowid DESC LIMIT 1"
        ).fetchone()["task_id"])
        # Reject a different complete identity even though both values have valid digest shape.
        facts = adapter._verify_task(task_id, expected_identity_token="0" * 64)
        assert facts["state"] == "unknown"
    finally:
        adapter.close()
        core.close()


def test_window_confirmation_token_replay_does_not_create_or_consume_another_task():
    core, adapter = _window_lab()
    try:
        assert adapter.refresh()
        row = next(row for row in adapter.window_rows if row["operable"])
        assert adapter.select_window(row["token"])
        assert adapter.prepare_preview(row["token"])
        token = str(adapter.preview["token"])
        assert adapter.confirm_switch(token)
        after_first = core.tasks.store.connection.execute(
            "SELECT count(*) FROM tasks WHERE skill_id='desktop.window.switch'"
        ).fetchone()[0]
        activations = adapter.backend_activation_count
        assert not adapter.confirm_switch(token)
        after_replay = core.tasks.store.connection.execute(
            "SELECT count(*) FROM tasks WHERE skill_id='desktop.window.switch'"
        ).fetchone()[0]
        assert after_replay == after_first
        assert adapter.backend_activation_count == activations
        assert not adapter.unresolved
    finally:
        adapter.close()
        core.close()


def test_red_app_execution_gate_denial_is_verified_without_locking_or_substitute_call(monkeypatch):
    from super_brain.permissions import PermissionService

    core, catalog, adapter = _execution_lab()
    try:
        row = _row(catalog)
        with monkeypatch.context() as patcher:
            patcher.setattr(
                PermissionService, "_execution_denial_reason",
                staticmethod(lambda *_args, **_kwargs: "synthetic explicit gate refusal"),
            )
            assert adapter.prepare_simulation(row["token"], "success")
            record = dict(adapter._preview)
            assert adapter.confirm_simulation(str(adapter.preview["token"]), True)
        task = core.tasks.store.get_task(str(record["task_id"]))
        facts = adapter._facts(record)
        assert task["status"] == "failed"
        assert task["authorization_decision"] == "denied"
        assert task["execution_attempted_at_utc"]
        assert facts["verified"] and facts["result_category"] == "gate_denied"
        assert adapter._last_substitute_calls == 0
        assert not adapter.recovery_available
        assert "消费后门槛拒绝" in adapter.status
        assert adapter.prepare_simulation(row["token"], "success")
        assert adapter.cancel_preview(str(adapter.preview["token"]))
    finally:
        adapter.close()
        catalog.close()
        core.close()


def test_red_finish_exception_while_task_running_keeps_exact_recovery_lock(monkeypatch):
    core, catalog, adapter = _execution_lab()
    try:
        row = _row(catalog)
        assert adapter.prepare_simulation(row["token"], "success")
        record = dict(adapter._preview)

        def fail_before_commit(*_args, **_kwargs):
            raise RuntimeError("synthetic precommit finish failure")

        monkeypatch.setattr(adapter._tasks, "finish_local_operation", fail_before_commit)
        assert not adapter.confirm_simulation(str(adapter.preview["token"]), True)
        task = core.tasks.store.get_task(str(record["task_id"]))
        facts = adapter._facts(record)
        assert task["status"] == "running"
        assert facts["verified"] and facts["status"] == "running"
        assert adapter.recovery_available
        assert adapter._unresolved["task_id"] == record["task_id"]
        assert adapter._last_substitute_calls == 1
    finally:
        adapter.close()
        catalog.close()
        core.close()


def test_red_finish_notification_exception_after_commit_requires_readonly_recovery(monkeypatch):
    core, catalog, adapter = _execution_lab()
    try:
        row = _row(catalog)
        assert adapter.prepare_simulation(row["token"], "success")
        record = dict(adapter._preview)
        original_finish = core.tasks.finish_local_operation

        def commit_then_raise(*args, **kwargs):
            original_finish(*args, **kwargs)
            raise RuntimeError("synthetic postcommit finish notification failure")

        monkeypatch.setattr(core.tasks, "finish_local_operation", commit_then_raise)
        assert not adapter.confirm_simulation(str(adapter.preview["token"]), True)
        task = core.tasks.store.get_task(str(record["task_id"]))
        facts = adapter._facts(record)
        assert task["status"] == "completed"
        assert not facts["verified"]
        audit_count = core.tasks.store.connection.execute(
            "SELECT count(*) FROM permission_audit WHERE task_id=? AND action='simulation_result'",
            (record["task_id"],),
        ).fetchone()[0]
        assert audit_count == 0
        assert adapter.recovery_available
        assert not adapter.recover_read_only()
        assert adapter.recovery_available
        assert not adapter.prepare_simulation(row["token"], "success")
        assert adapter._last_substitute_calls == 1
    finally:
        adapter.close()
        catalog.close()
        core.close()


def test_red_prepare_exception_with_unverified_cancel_keeps_task_anchor(monkeypatch):
    core, catalog, adapter = _execution_lab()
    try:
        row = _row(catalog)
        original_prepare = core.tasks.prepare_launch

        def commit_then_raise(*args, **kwargs):
            original_prepare(*args, **kwargs)
            raise RuntimeError("synthetic postcommit prepare failure")

        monkeypatch.setattr(core.tasks, "prepare_launch", commit_then_raise)
        monkeypatch.setattr(core.tasks, "cancel_task", lambda _task_id: None)
        assert not adapter.prepare_simulation(row["token"], "success")
        record = adapter._unresolved
        assert record and record["task_id"]
        task = core.tasks.store.get_task(str(record["task_id"]))
        assert task["status"] == "awaiting_authorization"
        assert adapter.recovery_available
        assert not adapter.prepare_close()
    finally:
        adapter.close()
        catalog.close()
        core.close()


def test_red_prepare_exception_with_task_read_failure_keeps_preallocated_task_id(monkeypatch):
    core, catalog, adapter = _execution_lab()
    original_get_task = adapter._store.get_task
    try:
        row = _row(catalog)
        candidate_token = row["token"]
        original_prepare = core.tasks.prepare_launch

        def commit_then_raise(*args, **kwargs):
            original_prepare(*args, **kwargs)
            raise RuntimeError("synthetic postcommit prepare failure")

        read_calls = 0
        def fail_postwrite_read(task_id):
            nonlocal read_calls
            read_calls += 1
            if read_calls == 1:
                return original_get_task(task_id)
            raise RuntimeError("synthetic exact task read failure")

        monkeypatch.setattr(core.tasks, "prepare_launch", commit_then_raise)
        monkeypatch.setattr(adapter._store, "get_task", fail_postwrite_read)
        assert not adapter.prepare_simulation(candidate_token, "success")
        record = adapter._unresolved
        assert record and record["task_id"]
        task_row = core.tasks.store.connection.execute(
            "SELECT status, authorization_decision FROM tasks WHERE task_id=?",
            (record["task_id"],),
        ).fetchone()
        assert tuple(task_row) == ("awaiting_authorization", "pending")
        assert adapter.recovery_available
        assert not adapter.prepare_simulation(candidate_token, "success")
    finally:
        monkeypatch.setattr(adapter._store, "get_task", original_get_task)
        adapter.close()
        catalog.close()
        core.close()


def test_red_prepare_exception_with_cancel_exception_keeps_task_anchor(monkeypatch):
    core, catalog, adapter = _execution_lab()
    try:
        row = _row(catalog)
        original_prepare = core.tasks.prepare_launch

        def commit_then_raise(*args, **kwargs):
            original_prepare(*args, **kwargs)
            raise RuntimeError("synthetic postcommit prepare failure")

        def cancel_raises(_task_id):
            raise RuntimeError("synthetic cancel failure")

        monkeypatch.setattr(core.tasks, "prepare_launch", commit_then_raise)
        monkeypatch.setattr(core.tasks, "cancel_task", cancel_raises)
        assert not adapter.prepare_simulation(row["token"], "success")
        record = adapter._unresolved
        assert record and record["task_id"]
        assert core.tasks.store.get_task(str(record["task_id"]))["status"] == "awaiting_authorization"
        assert adapter.recovery_available
    finally:
        adapter.close()
        catalog.close()
        core.close()


def test_red_unknown_result_keeps_the_valid_original_simulation_scenario(monkeypatch):
    core, catalog, adapter = _execution_lab()
    try:
        row = _row(catalog)
        original = _FixedTestSubstitute.launch

        def unknown_after_claim(self, authorization):
            self.calls += 1
            raise RuntimeError("synthetic uncertain substitute result")

        monkeypatch.setattr(_FixedTestSubstitute, "launch", unknown_after_claim)
        assert adapter.prepare_simulation(row["token"], "success")
        record = dict(adapter._preview)
        adapter.confirm_simulation(str(adapter.preview["token"]), True)
        facts = adapter._facts(record)
        assert facts["verified"] and facts["result_category"] == "unknown"
        assert facts["scenario"] == "success"
        assert adapter.recovery_available
        monkeypatch.setattr(_FixedTestSubstitute, "launch", original)
    finally:
        adapter.close()
        catalog.close()
        core.close()


def test_red_app_lab_second_connection_path_swap_is_blocked_before_v1_inspection(monkeypatch, tmp_path):
    import super_brain.applications as applications

    core = create_isolated_bridge(REPOSITORY_ROOT)
    catalog = ApplicationCatalogAdapter(core.tasks, isolated_root=core.isolated_root)
    try:
        catalog.set_page_active(True)
        candidate = _row(catalog)
        assert catalog.prepare_action(candidate["token"], "register")
        assert catalog.confirm_action(catalog.preview["token"])
        catalog.refresh()
        candidate = _row(catalog)

        sentinel = tmp_path / "synthetic-out-of-scope-target.exe"
        sentinel.write_bytes(b"synthetic sentinel; not an executable")
        target_id = catalog._expected_target_ids["same_a"]
        original_bound = catalog._target_path_bound
        mutation_blocked = []
        inspected = []
        original_inspect = applications.inspect_executable

        def race_after_snapshot(key, target, identity):
            external = sqlite3.connect(core.tasks.store.database_path)
            try:
                external.execute(
                    "UPDATE application_targets SET executable_path=?, canonical_path=? WHERE id=?",
                    (str(sentinel), os.path.normcase(str(sentinel)), target_id),
                )
                external.commit()
            except sqlite3.Error as exc:
                mutation_blocked.append((type(exc).__name__, str(exc)))
            finally:
                external.close()
            return original_bound(key, target, identity)

        def observe_inspect(path):
            inspected.append(str(path))
            return original_inspect(path)

        monkeypatch.setattr(catalog, "_target_path_bound", race_after_snapshot)
        monkeypatch.setattr(applications, "inspect_executable", observe_inspect)
        try:
            with catalog.guarded_launch_target(candidate["token"]):
                pass
        except Exception:
            # On a protected build, the mutation is rejected before the V1 path check.
            pass
        assert mutation_blocked and mutation_blocked[0][0] == "IntegrityError", mutation_blocked
        assert str(sentinel) not in inspected
        row = core.tasks.store.connection.execute(
            "SELECT executable_path FROM application_targets WHERE id=?", (target_id,)
        ).fetchone()
        assert row["executable_path"] != str(sentinel)
        assert sentinel.read_bytes().startswith(b"synthetic sentinel")
    finally:
        catalog.close()
        core.close()


def test_red_execution_lab_second_connection_path_swap_is_blocked_before_v1_inspection(monkeypatch, tmp_path):
    import super_brain.applications as applications

    core, catalog, adapter = _execution_lab()
    try:
        candidate = _row(catalog)
        sentinel = tmp_path / "synthetic-execution-out-of-scope.exe"
        sentinel.write_bytes(b"synthetic execution sentinel; not an executable")
        target_id = catalog._expected_target_ids["same_a"]
        original_bound = catalog._target_path_bound
        mutation_blocked = []
        inspected = []
        original_inspect = applications.inspect_executable

        def race_after_snapshot(key, target, identity):
            external = sqlite3.connect(core.tasks.store.database_path)
            try:
                external.execute(
                    "UPDATE application_targets SET executable_path=?, canonical_path=? WHERE id=?",
                    (str(sentinel), os.path.normcase(str(sentinel)), target_id),
                )
                external.commit()
            except sqlite3.Error as exc:
                mutation_blocked.append((type(exc).__name__, str(exc)))
            finally:
                external.close()
            return original_bound(key, target, identity)

        def observe_inspect(path):
            inspected.append(str(path))
            return original_inspect(path)

        monkeypatch.setattr(catalog, "_target_path_bound", race_after_snapshot)
        monkeypatch.setattr(applications, "inspect_executable", observe_inspect)
        assert adapter.prepare_simulation(candidate["token"], "success")
        assert mutation_blocked and mutation_blocked[0][0] == "IntegrityError", mutation_blocked
        assert str(sentinel) not in inspected
        row = core.tasks.store.connection.execute(
            "SELECT executable_path FROM application_targets WHERE id=?", (target_id,)
        ).fetchone()
        assert row["executable_path"] != str(sentinel)
        assert sentinel.read_bytes().startswith(b"synthetic execution sentinel")
        assert adapter.cancel_preview(str(adapter.preview["token"]))
    finally:
        adapter.close()
        catalog.close()
        core.close()


def test_red_app_target_guards_are_installed_before_first_v1_registration(monkeypatch):
    core = create_isolated_bridge(REPOSITORY_ROOT)
    original_register = core.tasks.register_application
    required = {
        "app_core03_target_insert_guard",
        "app_core03_target_identity_guard",
        "app_core03_target_delete_guard",
    }
    observed = []

    def inspect_guard_then_register(path):
        rows = core.tasks.store.connection.execute(
            "SELECT name FROM sqlite_master WHERE type='trigger'"
        ).fetchall()
        installed = {str(row["name"]) for row in rows}
        observed.append(installed)
        assert required <= installed
        return original_register(path)

    monkeypatch.setattr(core.tasks, "register_application", inspect_guard_then_register)
    catalog = None
    try:
        catalog = ApplicationCatalogAdapter(core.tasks, isolated_root=core.isolated_root)
        assert observed and required <= observed[0]
    finally:
        if catalog is not None:
            catalog.close()
        core.close()


def test_red_app_target_guard_rejects_wrong_existing_trigger_definition():
    from domain.application_catalog import ApplicationCatalogError

    core = create_isolated_bridge(REPOSITORY_ROOT)
    try:
        core.tasks.store.connection.execute(
            "CREATE TRIGGER app_core03_target_insert_guard BEFORE INSERT ON application_targets "
            "BEGIN SELECT RAISE(IGNORE); END"
        )
        core.tasks.store.connection.commit()
        with pytest.raises(ApplicationCatalogError, match="保护定义与预期不一致"):
            ApplicationCatalogAdapter(core.tasks, isolated_root=core.isolated_root)
    finally:
        core.close()


def test_red_app_target_guard_blocks_primary_key_changes_from_second_connection():
    core, catalog, adapter = _execution_lab()
    external = sqlite3.connect(core.tasks.store.database_path)
    try:
        candidate = _row(catalog)
        target_id = catalog._expected_target_ids["same_a"]
        before = tuple(core.tasks.store.connection.execute(
            "SELECT id, executable_path, canonical_path, file_identity_json "
            "FROM application_targets WHERE id=?", (target_id,),
        ).fetchone())
        with pytest.raises(sqlite3.IntegrityError, match="identity is immutable"):
            external.execute("UPDATE application_targets SET id=? WHERE id=?", (target_id + 1000, target_id))
            external.commit()
        after = tuple(core.tasks.store.connection.execute(
            "SELECT id, executable_path, canonical_path, file_identity_json "
            "FROM application_targets WHERE id=?", (target_id,),
        ).fetchone())
        assert after == before
        catalog.refresh()
        assert _row(catalog)["registered"]
        assert adapter.available
    finally:
        external.close()
        adapter.close()
        catalog.close()
        core.close()


def test_same_identity_reregistration_remains_available_with_database_guard():
    core, catalog, adapter = _execution_lab()
    try:
        candidate = _row(catalog)
        target_id = catalog._expected_target_ids["same_a"]
        before = core.tasks.store.connection.execute(
            "SELECT count(*) FROM permission_audit WHERE target_id=? AND action='application_reauthorized'",
            (target_id,),
        ).fetchone()[0]
        assert catalog.prepare_action(candidate["token"], "register")
        assert catalog.confirm_action(str(catalog.preview["token"]))
        after = core.tasks.store.connection.execute(
            "SELECT count(*) FROM permission_audit WHERE target_id=? AND action='application_reauthorized'",
            (target_id,),
        ).fetchone()[0]
        assert after == before + 1
        assert catalog._expected_target_ids["same_a"] == target_id
        refreshed = _row(catalog)
        assert refreshed["registered"] and refreshed["target_enabled"]
        assert adapter.available
        assert core.tasks.store.connection.execute(
            "SELECT count(*) FROM tasks"
        ).fetchone()[0] == 0
    finally:
        adapter.close()
        catalog.close()
        core.close()


def test_red_page_leave_requires_verified_cancel_result_not_status_only(monkeypatch):
    core, catalog, adapter = _execution_lab()
    try:
        row = _row(catalog)
        assert adapter.prepare_simulation(row["token"], "success")
        record = dict(adapter._preview)
        monkeypatch.setattr(adapter, "_cancel_exact", lambda _record: {
            "verified": False, "status": "cancelled", "execution_attempted": True,
            "label": "synthetic contradictory cancel facts",
        })
        adapter.set_page_active(False)
        assert adapter.recovery_available
        assert adapter._unresolved["task_id"] == record["task_id"]
    finally:
        adapter.close()
        catalog.close()
        core.close()


def test_app_execution_route_and_rotated_confirmation_reopen_with_current_token():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from types import SimpleNamespace

    from PySide6.QtCore import QCoreApplication, QEvent, QObject
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlApplicationEngine, QQmlEngine
    from PySide6.QtQuickControls2 import QQuickStyle

    from application_catalog_bridge import ApplicationCatalogBridge
    from application_execution_lab_bridge import ApplicationExecutionLabBridge
    from application_launch_preview_bridge import ApplicationLaunchPreviewBridge
    from command_nav_bridge import CommandNavigationBridge
    from device_core04_bridge import DeviceCore04Bridge
    from file_rename_preview_bridge import FileRenamePreviewBridge
    from file_search_bridge import FileSearchBridge
    from file_task_history_bridge import FileTaskHistoryBridge
    from plan_preview_bridge import PlanPreviewBridge
    from shell_bridge import ShellBridge
    from window_switch_bridge import WindowSwitchLabBridge
    from workspace_history_bridge import WorkspaceHistoryBridge

    QQuickStyle.setStyle("Basic")
    QGuiApplication.instance() or QGuiApplication([])
    core, catalog, adapter = _execution_lab()
    page_active_calls = []
    original_set_page_active = adapter.set_page_active
    def observe_page_active(active):
        page_active_calls.append(bool(active))
        return original_set_page_active(active)
    adapter.set_page_active = observe_page_active
    original_set_page_active(False)
    page_active_calls.clear()
    shell = ShellBridge(session_mode="isolated_app_execution_lab")
    app_catalog = ApplicationCatalogBridge(catalog)
    execution_bridge = ApplicationExecutionLabBridge(adapter)
    file_search = FileSearchBridge(None, shell)
    engine = QQmlApplicationEngine()
    qml_warnings = []
    engine.warnings.connect(lambda warnings: qml_warnings.extend(w.toString() for w in warnings))
    try:
        context = engine.rootContext()
        context_objects = (
            ("shell", shell),
            ("workspaceCore", core),
            ("commandNav", CommandNavigationBridge(None, core, shell)),
            ("planPreview", PlanPreviewBridge(None)),
            ("workspaceHistory", WorkspaceHistoryBridge(None)),
            ("fileSearch", file_search),
            ("fileRenamePreview", FileRenamePreviewBridge(None, file_search, shell)),
            ("fileTaskHistory", FileTaskHistoryBridge(None, file_search)),
            ("deviceCore04", DeviceCore04Bridge(None)),
            ("appCatalog", app_catalog),
            ("appLaunchPreview", ApplicationLaunchPreviewBridge(None)),
            ("appExecution", execution_bridge),
            ("windowSwitchLab", WindowSwitchLabBridge(None, shell)),
        )
        for name, value in context_objects:
            QQmlEngine.setObjectOwnership(value, QQmlEngine.CppOwnership)
            context.setContextProperty(name, value)

        engine.load((APP_ROOT / "qml" / "App.qml").as_uri())
        assert engine.rootObjects()
        assert context.contextProperty("appExecution") is execution_bridge
        window = engine.rootObjects()[0]
        assert shell.navigate("apps")
        QCoreApplication.processEvents()
        page = window.findChild(QObject, "appsPage")
        assert page is not None
        assert page_active_calls and page_active_calls[-1] is True, page_active_calls
        assert adapter.available, "the app route must activate its isolated execution owner"

        row = _row(catalog)
        execution_bridge.prepareSimulation(row["token"], "success")
        QCoreApplication.processEvents()
        dialog = page.findChild(QObject, "appExecutionConfirmationDialog")
        assert dialog is not None and dialog.property("visible")
        QCoreApplication.processEvents()
        summary = page.findChild(QObject, "appExecutionConfirmationSummary")
        assert summary is not None and "模拟成功观察" in str(summary.property("text")), (
            f"summary={summary.property('text') if summary else None!r}; "
            f"preview={dialog.property('openedPreview')!r}; warnings={qml_warnings}"
        )
        old_token = str(dialog.property("openedToken"))
        record = dict(adapter._preview)
        assert old_token == str(record["token"])

        # Exercise the real QML close/reopen lifecycle after the adapter rotates its token.
        adapter._rotate_confirmation(
            dict(record),
            SimpleNamespace(state="rotated_fixture_state"),
            SimpleNamespace(warn_user=True),
        )
        execution_bridge.changed.emit()
        QCoreApplication.processEvents()
        assert not dialog.property("visible")
        new_token = str(adapter.preview["token"])
        assert new_token and new_token != old_token

        execution_bridge.openConfirmation()
        QCoreApplication.processEvents()
        assert dialog.property("visible")
        assert str(dialog.property("openedToken")) == new_token
        opened_preview = dict(dialog.property("openedPreview").toVariant())
        assert opened_preview["warning_required"] is True
        confirm_button = page.findChild(QObject, "appExecutionConfirmButton")
        assert confirm_button is not None and not confirm_button.property("enabled")

        execution_bridge.confirmSimulation(old_token, True)
        QCoreApplication.processEvents()
        assert adapter.preview_open and str(adapter.preview["token"]) == new_token
        assert str(dialog.property("openedToken")) == new_token
        task_id = str(record["task_id"])
        assert core.tasks.store.get_task(task_id)["status"] == "awaiting_authorization"

        execution_bridge.cancelPreview(new_token)
        QCoreApplication.processEvents()
        assert core.tasks.store.get_task(task_id)["status"] == "cancelled"
        assert not dialog.property("visible")
        assert shell.navigate("home")
        QCoreApplication.processEvents()
        assert not adapter._active, f"route={shell.currentPage}, active={adapter._active}, calls={page_active_calls}"
        assert page_active_calls[-1] is False
        assert not any("ReferenceError: openedPreview" in warning for warning in qml_warnings), qml_warnings

        window.close()
        QCoreApplication.processEvents()
        engine.clearComponentCache()
    finally:
        adapter.close()
        catalog.close()
        core.close()
        engine.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        QCoreApplication.processEvents()


def test_window_prepare_close_emits_updated_bridge_state():
    from window_switch_bridge import WindowSwitchLabBridge

    core, adapter = _window_lab()
    bridge = WindowSwitchLabBridge(adapter)
    emitted = []
    bridge.changed.connect(lambda: emitted.append(True))
    try:
        assert bridge.prepareClose()
        assert emitted == [True]
    finally:
        adapter.close()
        core.close()

