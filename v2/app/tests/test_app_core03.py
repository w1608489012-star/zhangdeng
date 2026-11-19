"""APP-CORE03 RED regressions for inherited application execution safety gates."""
from __future__ import annotations

import json
import os
from pathlib import Path
import sqlite3
import sys

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
APP_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = APP_ROOT.parents[1]
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))
if str(REPOSITORY_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT / "src"))

from domain.application_catalog import ApplicationCatalogAdapter
from domain.application_launch_preview import ApplicationLaunchPreviewAdapter
from workspace_core_bridge import create_isolated_bridge


def _lab():
    core = create_isolated_bridge(REPOSITORY_ROOT)
    try:
        catalog = ApplicationCatalogAdapter(core.tasks, isolated_root=core.isolated_root)
    except Exception:
        core.close()
        raise
    catalog.set_page_active(True)
    return core, catalog


def _row(catalog, location="合成目录 A"):
    return next(row for row in catalog.candidates if row["location_label"] == location)


def _register(catalog, location="合成目录 A"):
    row = _row(catalog, location)
    assert catalog.prepare_action(row["token"], "register")
    assert catalog.confirm_action(catalog.preview["token"])


def _preview_adapter(core, catalog):
    adapter = ApplicationLaunchPreviewAdapter(core.tasks, catalog, execution_consumers=())
    adapter.set_page_active(True)
    return adapter


def test_red_ap02_01_extra_execution_event_cannot_verify_waiting_task():
    core, catalog = _lab()
    adapter = None
    try:
        _register(catalog)
        adapter = _preview_adapter(core, catalog)
        row = _row(catalog)
        assert adapter.prepare_preview(row["token"])
        task_id = str(adapter._preview["task_id"])
        target_id = int(adapter._preview["target_id"])
        with core.tasks.store.connection:
            core.tasks.store.connection.execute(
                """INSERT INTO task_events
                   (task_id, previous_status, status, event_name, occurred_at_utc, details_json)
                   VALUES (?, 'awaiting_authorization', 'running', 'execution_attempt_claimed',
                           '2099-01-01T00:00:00+00:00', '{}')""",
                (task_id,),
            )
        facts = adapter._facts_for_task(
            task_id, target_id, str(adapter._preview["canonical_path"]),
            str(adapter._preview["executable_path"]),
        )
        assert facts["verified"] is False
        assert facts["label"].startswith("未知")
    finally:
        if adapter is not None:
            adapter.close()
        catalog.close()
        core.close()


def test_red_ap02_01_wrong_previous_status_cannot_verify_waiting_task():
    core, catalog = _lab()
    adapter = None
    try:
        _register(catalog)
        adapter = _preview_adapter(core, catalog)
        row = _row(catalog)
        assert adapter.prepare_preview(row["token"])
        task_id = str(adapter._preview["task_id"])
        target_id = int(adapter._preview["target_id"])
        with core.tasks.store.connection:
            core.tasks.store.connection.execute(
                "UPDATE task_events SET previous_status='completed' WHERE task_id=? AND event_name='preview_created'",
                (task_id,),
            )
        facts = adapter._facts_for_task(
            task_id, target_id, str(adapter._preview["canonical_path"]),
            str(adapter._preview["executable_path"]),
        )
        assert facts["verified"] is False
    finally:
        if adapter is not None:
            adapter.close()
        catalog.close()
        core.close()


def test_red_ap02_02_close_rechecks_and_safely_ends_unattempted_unresolved_task(monkeypatch):
    core, catalog = _lab()
    adapter = None
    try:
        _register(catalog)
        adapter = _preview_adapter(core, catalog)
        assert adapter.prepare_preview(_row(catalog)["token"])
        record = dict(adapter._preview)
        adapter._unresolved = record
        adapter._preview = None
        checked = []
        original = adapter._facts_for_task

        def track(*args, **kwargs):
            checked.append(args[0])
            return original(*args, **kwargs)

        monkeypatch.setattr(adapter, "_facts_for_task", track)
        assert adapter.prepare_close() is True
        task = core.tasks.store.get_task(str(record["task_id"]))
        assert task["status"] == "cancelled"
        assert task["execution_attempted_at_utc"] is None
        assert checked
    finally:
        if adapter is not None:
            adapter.close()
        catalog.close()
        core.close()


def test_red_ap02_02_running_unknown_task_blocks_close_without_cancel():
    core, catalog = _lab()
    adapter = None
    try:
        _register(catalog)
        adapter = _preview_adapter(core, catalog)
        assert adapter.prepare_preview(_row(catalog)["token"])
        record = dict(adapter._preview)
        task_id = str(record["task_id"])
        with core.tasks.store.connection:
            core.tasks.store.connection.execute(
                "UPDATE tasks SET status='running', authorization_decision='approved', "
                "execution_attempted_at_utc='2026-11-19T00:00:00+00:00' WHERE task_id=?",
                (task_id,),
            )
        adapter._preview = None
        adapter._unresolved = record
        calls = []
        adapter._tasks.cancel_task = lambda _task: calls.append(_task)
        assert adapter.prepare_close() is False
        assert calls == []
        assert adapter.recovery_available
        assert adapter.close_decision_required
    finally:
        if adapter is not None:
            adapter.close()
        catalog.close()
        core.close()


def test_red_ap02_03_second_connection_path_swap_is_blocked_before_v1_read(monkeypatch, tmp_path):
    import super_brain.applications as applications

    core, catalog = _lab()
    try:
        _register(catalog)
        catalog.enable_execution_safety_guard()
        row = _row(catalog)
        target = core.tasks.store.connection.execute(
            "SELECT id FROM application_targets WHERE canonical_path=?",
            (catalog._candidates["same_a"].canonical,),
        ).fetchone()
        target_id = int(target["id"])
        sentinel = tmp_path / "synthetic-outside-sentinel.exe"
        sentinel.write_bytes(b"not a runnable executable; sentinel only")
        visited = []
        original_inspect = applications.inspect_executable
        original_check = core.tasks.permissions.check_application_launch
        mutation_rejected = []

        def tracking_inspect(value):
            visited.append(os.path.normcase(os.path.abspath(str(value))))
            return original_inspect(value)

        def race_check(skill_id, checked_id):
            connection = sqlite3.connect(str(core.isolated_database_path), timeout=1)
            try:
                try:
                    connection.execute(
                        "UPDATE application_targets SET executable_path=?, canonical_path=? WHERE id=?",
                        (str(sentinel), os.path.normcase(str(sentinel.resolve())), target_id),
                    )
                    connection.commit()
                except sqlite3.Error:
                    connection.rollback()
                    mutation_rejected.append(True)
            finally:
                connection.close()
            return original_check(skill_id, checked_id)

        monkeypatch.setattr(applications, "inspect_executable", tracking_inspect)
        monkeypatch.setattr(core.tasks.permissions, "check_application_launch", race_check)
        try:
            with catalog.guarded_launch_target(row["token"]):
                pass
        except Exception:
            pass
        assert mutation_rejected
        assert os.path.normcase(os.path.abspath(str(sentinel))) not in visited
    finally:
        catalog.close()
        core.close()


def test_red_ap02_03_registration_wrong_return_id_is_not_guessed_from_latest_row(monkeypatch):
    core, catalog = _lab()
    try:
        row = _row(catalog)
        assert catalog.prepare_action(row["token"], "register")
        original = core.tasks.register_application

        def register_but_misreport(path):
            actual = original(path)
            return actual + 10000

        monkeypatch.setattr(core.tasks, "register_application", register_but_misreport)
        assert catalog.confirm_action(catalog.preview["token"]) is False
        assert "不确定" in catalog.status or "无法核实" in catalog.status
    finally:
        catalog.close()
        core.close()


def test_red_ap02_03_enable_write_checks_unchanged_identity_fields(monkeypatch):
    core, catalog = _lab()
    try:
        _register(catalog)
        row = _row(catalog)
        assert catalog.prepare_action(row["token"], "disable")
        assert catalog.confirm_action(catalog.preview["token"])
        catalog.refresh()
        row = _row(catalog)
        assert catalog.prepare_action(row["token"], "enable")
        original = core.tasks.set_application_enabled

        def concurrent_mutation(target_id, enabled):
            result = original(target_id, enabled)
            connection = sqlite3.connect(str(core.isolated_database_path), timeout=1)
            try:
                connection.execute(
                    "UPDATE application_targets SET display_name='并发变更样例' WHERE id=?",
                    (target_id,),
                )
                connection.commit()
            finally:
                connection.close()
            return result

        monkeypatch.setattr(core.tasks, "set_application_enabled", concurrent_mutation)
        assert catalog.confirm_action(catalog.preview["token"]) is False
        assert "不确定" in catalog.status or "未完成" in catalog.status
    finally:
        catalog.close()
        core.close()


def _execution_lab():
    from domain.application_execution_lab import ApplicationExecutionLabAdapter

    core, catalog = _lab()
    _register(catalog)
    adapter = ApplicationExecutionLabAdapter(
        core.tasks, catalog, enabled=True, execution_consumers=(),
    )
    adapter.set_page_active(True)
    return core, catalog, adapter


@pytest.mark.parametrize(
    ("scenario", "category"),
    [
        ("success", "simulated_success"),
        ("failure", "simulated_failure"),
        ("not_submitted", "simulated_not_submitted"),
        ("unconfirmed", "simulated_unconfirmed"),
        ("unknown", "unknown"),
    ],
)
def test_fixed_substitute_consumes_one_time_authorization_and_records_exact_result(
    scenario, category, monkeypatch,
):
    import subprocess
    from super_brain.launcher import WindowsApplicationLauncher
    from domain.application_task_facts import verify_application_task

    core, catalog, adapter = _execution_lab()
    try:
        monkeypatch.setattr(
            WindowsApplicationLauncher, "launch",
            lambda *a, **k: pytest.fail("real Windows launcher must never be called"),
        )
        monkeypatch.setattr(
            subprocess, "Popen",
            lambda *a, **k: pytest.fail("external process creation must never be called"),
        )
        if hasattr(os, "startfile"):
            monkeypatch.setattr(
                os, "startfile",
                lambda *a, **k: pytest.fail("ShellExecute must never be called"),
            )

        row = _row(catalog)
        assert adapter.available
        assert adapter.prepare_simulation(row["token"], scenario)
        public = adapter.preview
        task_id = str(adapter._preview["task_id"])
        token = str(public["token"])
        assert not ({"task_id", "target_id", "canonical_path", "executable_path"} & set(public))
        assert core.tasks.store.get_task(task_id)["authorization_decision"] == "pending"
        assert not core.tasks.store.connection.execute(
            "SELECT 1 FROM permission_audit WHERE task_id=? AND action='execution_gate'", (task_id,)
        ).fetchone()

        assert adapter.confirm_simulation(token, True)
        task = core.tasks.store.get_task(task_id)
        assert task["authorization_decision"] == "approved"
        assert task["execution_attempted_at_utc"] is not None
        assert adapter._last_substitute_calls == 1
        gate_rows = core.tasks.store.connection.execute(
            "SELECT action, decision FROM permission_audit WHERE task_id=? AND action='execution_gate'",
            (task_id,),
        ).fetchall()
        assert [(row["action"], row["decision"]) for row in gate_rows] == [
            ("execution_gate", "approved"),
        ]
        result_audit = core.tasks.store.connection.execute(
            "SELECT decision, details_json FROM permission_audit "
            "WHERE task_id=? AND action='simulation_result'",
            (task_id,),
        ).fetchone()
        assert result_audit is not None and result_audit["decision"] == category
        assert "fixed_test_substitute" in result_audit["details_json"]
        assert "没有真实程序运行" in adapter.status or "需要人工核查" in adapter.status

        record = dict(adapter._preview or adapter._unresolved or {})
        if not record:
            # Completed simulations intentionally clear the live preview; use the retained task binding.
            candidate = catalog._candidates["same_a"]
            target = core.tasks.store.connection.execute(
                "SELECT id FROM application_targets WHERE canonical_path=?",
                (candidate.canonical,),
            ).fetchone()
            record = {
                "task_id": task_id, "target_id": int(target["id"]),
                "canonical_path": candidate.canonical, "executable_path": str(candidate.path),
            }
        facts = verify_application_task(
            core.tasks.store, task_id, int(record["target_id"]),
            str(record["canonical_path"]), str(record["executable_path"]),
            allow_simulation=True,
        )
        assert facts["verified"] is True
        assert facts["result_category"] == category
        before_audits = core.tasks.store.connection.execute(
            "SELECT COUNT(*) FROM permission_audit WHERE task_id=?", (task_id,)
        ).fetchone()[0]
        assert not adapter.confirm_simulation(token, True)
        assert core.tasks.store.connection.execute(
            "SELECT COUNT(*) FROM permission_audit WHERE task_id=?", (task_id,)
        ).fetchone()[0] == before_audits

        if scenario == "unknown":
            assert adapter.recovery_available
            assert adapter.recover_read_only()
            assert adapter.recovery_available
            assert not adapter.prepare_simulation(row["token"], "success")
            assert not adapter.prepare_close()
            assert adapter.confirm_abandon_temporary_record()
            assert adapter.prepare_close()
        else:
            assert not adapter.recovery_available
    finally:
        adapter.close()
        catalog.close()
        core.close()


def test_execution_lab_requires_explicit_mode_and_cancel_never_consumes_authorization():
    from domain.application_execution_lab import ApplicationExecutionLabAdapter
    from main import resolve_session_mode

    core, catalog = _lab()
    disabled = ApplicationExecutionLabAdapter(core.tasks, catalog, enabled=False)
    try:
        assert not disabled.enabled and not disabled.available
        assert resolve_session_mode(
            isolated_db=True, plan_lab=False, app_lab=True, app_execution_lab=False,
        ) == "isolated_applab"
        assert resolve_session_mode(
            isolated_db=True, plan_lab=False, app_lab=True, app_execution_lab=True,
        ) == "isolated_app_execution_lab"
        with pytest.raises(ValueError):
            resolve_session_mode(
                isolated_db=True, plan_lab=False, app_lab=False, app_execution_lab=True,
            )
    finally:
        disabled.close()
        catalog.close()
        core.close()

    core, catalog, adapter = _execution_lab()
    try:
        row = _row(catalog)
        before_tasks = core.tasks.store.connection.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]
        assert adapter.prepare_simulation(row["token"], "success")
        task_id = str(adapter._preview["task_id"])
        token = str(adapter.preview["token"])
        assert adapter.cancel_preview(token)
        task = core.tasks.store.get_task(task_id)
        assert task["status"] == "cancelled" and task["execution_attempted_at_utc"] is None
        assert core.tasks.store.connection.execute(
            "SELECT 1 FROM permission_audit WHERE task_id=? AND action='execution_gate'",
            (task_id,),
        ).fetchone() is None
        assert adapter._last_substitute_calls == 0
        assert core.tasks.store.connection.execute("SELECT COUNT(*) FROM tasks").fetchone()[0] == before_tasks + 1
    finally:
        adapter.close()
        catalog.close()
        core.close()


def test_expired_simulation_token_and_permission_drift_do_not_consume_execution_gate():
    core, catalog, adapter = _execution_lab()
    try:
        row = _row(catalog)
        assert adapter.prepare_simulation(row["token"], "success")
        task_id = str(adapter._preview["task_id"])
        token = str(adapter.preview["token"])
        adapter._preview["expires_at"] = 0
        assert not adapter.confirm_simulation(token, True)
        assert core.tasks.store.get_task(task_id)["execution_attempted_at_utc"] is None
        assert core.tasks.store.connection.execute(
            "SELECT 1 FROM permission_audit WHERE task_id=? AND action='execution_gate'",
            (task_id,),
        ).fetchone() is None
        assert adapter.cancel_preview(token)
        assert core.tasks.store.get_task(task_id)["status"] == "cancelled"

        catalog.refresh()
        row = _row(catalog)
        assert adapter.prepare_simulation(row["token"], "success")
        task_id = str(adapter._preview["task_id"])
        target_id = int(adapter._preview["target_id"])
        with core.tasks.store.connection:
            core.tasks.store.connection.execute(
                "UPDATE permission_grants SET enabled=0 WHERE target_id=? AND permission='application.launch'",
                (target_id,),
            )
        assert not adapter.confirm_simulation(str(adapter.preview["token"]), True)
        task = core.tasks.store.get_task(task_id)
        assert task["execution_attempted_at_utc"] is None
        assert task["status"] == "cancelled"
        assert adapter._last_substitute_calls == 0
        assert core.tasks.store.connection.execute(
            "SELECT 1 FROM permission_audit WHERE task_id=? AND action='execution_gate'",
            (task_id,),
        ).fetchone() is None
    finally:
        adapter.close()
        catalog.close()
        core.close()


def test_admission_wait_is_not_retried_and_can_only_be_explicitly_cancelled(monkeypatch):
    from super_brain.coordination import SchedulingWait

    core, catalog, adapter = _execution_lab()
    try:
        row = _row(catalog)
        assert adapter.prepare_simulation(row["token"], "success")
        task_id = str(adapter._preview["task_id"])

        def wait_without_consuming(_request, _substitute):
            raise SchedulingWait("synthetic admission wait")

        monkeypatch.setattr(core.tasks, "execute_launch_request", wait_without_consuming)
        assert not adapter.confirm_simulation(str(adapter.preview["token"]), True)
        task = core.tasks.store.get_task(task_id)
        assert task["status"] == "pending"
        assert task["authorization_decision"] == "approved"
        assert task["execution_attempted_at_utc"] is None
        assert adapter.recovery_available
        assert "准入等待" in adapter.status
        assert adapter._last_substitute_calls == 0
        before_events = core.tasks.store.connection.execute(
            "SELECT COUNT(*) FROM task_events WHERE task_id=?", (task_id,)
        ).fetchone()[0]
        assert adapter.cancel_unattempted()
        assert core.tasks.store.get_task(task_id)["status"] == "cancelled"
        assert adapter._last_substitute_calls == 0
        assert core.tasks.store.connection.execute(
            "SELECT COUNT(*) FROM task_events WHERE task_id=?", (task_id,)
        ).fetchone()[0] == before_events + 1
    finally:
        adapter.close()
        catalog.close()
        core.close()


def test_unverified_result_audit_keeps_execution_record_locked_until_explicit_abandon(monkeypatch):
    core, catalog, adapter = _execution_lab()
    try:
        row = _row(catalog)
        assert adapter.prepare_simulation(row["token"], "success")
        task_id = str(adapter._preview["task_id"])
        monkeypatch.setattr(adapter, "_write_result_audit_once", lambda *a, **k: False)
        assert not adapter.confirm_simulation(str(adapter.preview["token"]), True)
        task = core.tasks.store.get_task(task_id)
        assert task["status"] == "completed" and task["execution_attempted_at_utc"] is not None
        assert adapter.recovery_available
        assert not adapter.recover_read_only()
        assert not adapter.prepare_simulation(row["token"], "success")
        assert not adapter.prepare_close()
        assert adapter.confirm_abandon_temporary_record()
        assert adapter.prepare_close()
    finally:
        adapter.close()
        catalog.close()
        core.close()


def test_execution_lab_qml_routes_show_token_bound_simulation_without_exposing_identity():
    from PySide6.QtCore import QCoreApplication, QEvent, QObject
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlApplicationEngine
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
    from workspace_history_bridge import WorkspaceHistoryBridge

    QQuickStyle.setStyle("Basic")
    QGuiApplication.instance() or QGuiApplication([])
    core, catalog, adapter = _execution_lab()
    shell = __import__("shell_bridge").ShellBridge(session_mode="isolated_app_execution_lab")
    app_catalog = ApplicationCatalogBridge(catalog)
    app_execution = ApplicationExecutionLabBridge(adapter)
    file_search = FileSearchBridge(None, shell)
    engine = QQmlApplicationEngine()
    try:
        context = engine.rootContext()
        context.setContextProperty("shell", shell)
        context.setContextProperty("workspaceCore", core)
        context.setContextProperty("commandNav", CommandNavigationBridge(None, core, shell))
        context.setContextProperty("planPreview", PlanPreviewBridge(None))
        context.setContextProperty("workspaceHistory", WorkspaceHistoryBridge(None))
        context.setContextProperty("fileSearch", file_search)
        context.setContextProperty("fileRenamePreview", FileRenamePreviewBridge(None, file_search, shell))
        context.setContextProperty("fileTaskHistory", FileTaskHistoryBridge(None, file_search))
        context.setContextProperty("deviceCore04", DeviceCore04Bridge(None))
        context.setContextProperty("appCatalog", app_catalog)
        context.setContextProperty("appLaunchPreview", ApplicationLaunchPreviewBridge(None))
        context.setContextProperty("appExecution", app_execution)

        engine.load((APP_ROOT / "qml" / "App.qml").as_uri())
        assert engine.rootObjects(), "APP-CORE03 QML shell should load in the isolated test."
        window = engine.rootObjects()[0]
        assert shell.navigate("apps")
        QCoreApplication.processEvents()
        page = window.findChild(QObject, "appsPage")
        assert page is not None
        simulation = page.findChild(QObject, "appExecutionLabCard")
        old_drill = page.findChild(QObject, "appLaunchPreviewCard")
        prepare = page.findChild(QObject, "appExecutionPrepareButton")
        assert simulation is not None and simulation.property("visible")
        assert old_drill is not None and not old_drill.property("visible")
        assert prepare is not None and prepare.property("enabled")

        row = _row(catalog)
        app_execution.prepareSimulation(row["token"], "success")
        QCoreApplication.processEvents()
        task_id = str(adapter._preview["task_id"])
        token = str(adapter.preview["token"])
        dialog = page.findChild(QObject, "appExecutionConfirmationDialog")
        assert dialog is not None and dialog.property("visible")
        assert str(dialog.property("openedToken")) == token
        for name in ("appExecutionTargetLabel", "appExecutionConfirmationSummary"):
            item = page.findChild(QObject, name)
            assert item is not None
            text = str(item.property("text"))
            assert task_id not in text
            assert catalog._candidates["same_a"].canonical not in text
        before = core.tasks.store.connection.execute(
            "SELECT COUNT(*) FROM task_events WHERE task_id=?", (task_id,)
        ).fetchone()[0]
        app_execution.confirmSimulation("stale-token", True)
        QCoreApplication.processEvents()
        assert adapter.preview_open and str(dialog.property("openedToken")) == token
        assert core.tasks.store.connection.execute(
            "SELECT COUNT(*) FROM task_events WHERE task_id=?", (task_id,)
        ).fetchone()[0] == before

        app_execution.cancelPreview(token)
        QCoreApplication.processEvents()
        assert core.tasks.store.get_task(task_id)["status"] == "cancelled"
        assert not dialog.property("visible")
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
