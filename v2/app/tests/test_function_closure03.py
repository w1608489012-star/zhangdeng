"""FUNCTION-CLOSURE03 exact tests: V1-backed, manually confirmed isolated workflow runs."""
from __future__ import annotations

import inspect
import json
import os
from pathlib import Path
import sys

import pytest
from PySide6.QtCore import QObject, QCoreApplication, QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine, QQmlComponent
from PySide6.QtQuickControls2 import QQuickStyle
from PySide6.QtTest import QTest

APP_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = APP_ROOT.parents[1]
for candidate in (APP_ROOT, REPOSITORY_ROOT / "src"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))


@pytest.fixture(scope="module", autouse=True)
def qapp():
    assert os.environ.get("QT_QPA_PLATFORM") == "offscreen"
    assert os.environ.get("QT_QUICK_BACKEND") == "software"
    QQuickStyle.setStyle("Basic")
    return QGuiApplication.instance() or QGuiApplication([])


@pytest.fixture
def manual_lab():
    from workspace_core_bridge import create_isolated_bridge
    from domain.workflow_center_lab import WorkflowCenterLabAdapter
    from workflow_center_bridge import WorkflowCenterBridge

    core = create_isolated_bridge(REPOSITORY_ROOT)
    adapter = None
    try:
        factory = WorkflowCenterLabAdapter.create_isolated
        if "manual_run_enabled" in inspect.signature(factory).parameters:
            adapter = factory(core, manual_run_enabled=True)
        else:
            adapter = factory(core)
        core.register_resource_closer(adapter.close)
        bridge = WorkflowCenterBridge(adapter)
        yield core, adapter, bridge
    finally:
        if adapter is not None:
            if getattr(adapter, "execution_unresolved", False):
                adapter.review_execution_unresolved()
            if getattr(adapter, "has_execution_pending", False):
                adapter.cancel_execution_intent(adapter.execution_preview.get("token", ""))
            if adapter.unresolved:
                adapter.review_unresolved()
            if adapter.has_pending:
                adapter.cancel_intent(adapter._pending["token"])
            if adapter.dirty:
                adapter.cancel_draft()
            if getattr(adapter, "current_run_id", ""):
                run = adapter.current_run
                if run and run.get("state") in {"queued", "running", "awaiting_approval"}:
                    adapter.cancel_run(adapter.current_run_id)
            if not getattr(adapter, "runner_busy", False):
                assert adapter.prepare_close() is True
                assert adapter.close() is True
        core.close()


def _counts(store):
    tables = (
        "workflows", "workflow_versions", "workflow_config_events",
        "workflow_runs", "workflow_run_steps", "workflow_events",
        "workflow_activities", "workspace_runs", "tasks", "task_events",
    )
    return {
        table: int(store.connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
        for table in tables
    }


def _save(adapter, name="合成只读工作流", steps=None):
    assert adapter.begin_new()
    adapter.set_draft_name(name)
    adapter.set_draft_description("只在隔离数据库中手动检查已批准的本地摘要步骤。")
    if steps is not None:
        assert adapter.set_draft_steps(steps)
    token = adapter.prepare_save()
    assert token
    assert adapter.confirm_intent(token)
    return adapter.selected_workflow_id


def _enable(adapter, workflow_id):
    token = adapter.prepare_enable(workflow_id, 1)
    assert token
    assert adapter.confirm_execution(token)
    return token


def _new_run(adapter, workflow_id):
    token = adapter.prepare_manual_run(workflow_id, 1)
    assert token
    return token


def _qml_window(qapp, core, workflow_bridge, shell=None):
    from shell_bridge import ShellBridge

    shell = shell or ShellBridge(session_mode="isolated_workflow_manual_run_lab")
    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty("workflowCenter", workflow_bridge)
    engine.addImportPath(str(APP_ROOT / "qml"))
    source = '''
import QtQuick
import QtQuick.Window
import "pages"
Window { width: 900; height: 650; visible: true; WorkflowCenterPage { anchors.fill: parent } }
'''
    component = QQmlComponent(engine)
    component.setData(source.encode("utf-8"), QUrl.fromLocalFile(str(APP_ROOT / "qml" / "workflow-center-test.qml")))
    window = component.create()
    assert window is not None, " | ".join(error.toString() for error in component.errors())
    # Keep the component alive for the lifetime of its created QObject tree.
    engine._function_closure03_component = component
    window.show()
    workflow_bridge.refresh()
    QCoreApplication.processEvents()
    QTest.qWait(20)
    return engine, window, shell


def _find(root, name):
    item = root.findChild(QObject, name)
    if item is not None:
        return item
    pending = [root.contentItem()]
    while pending:
        current = pending.pop()
        if current.objectName() == name:
            return current
        pending.extend(current.childItems())
    raise AssertionError(f"missing QML object: {name}")


def _wait_for_run(qapp, bridge, timeout_ms=5000):
    elapsed = 0
    while bridge.runnerBusy and elapsed < timeout_ms:
        QCoreApplication.processEvents()
        QTest.qWait(10)
        elapsed += 10
    QCoreApplication.processEvents()
    assert not bridge.runnerBusy, "isolated V1 workflow runner did not finish within the test bound"


def test_manual_run_mode_requires_isolation_workflow_lab_and_excludes_other_labs():
    from main import resolve_session_mode

    assert resolve_session_mode(
        isolated_db=True, plan_lab=False, workflow_lab=True,
    ) == "isolated_workflowlab"
    assert resolve_session_mode(
        isolated_db=True, plan_lab=False, workflow_lab=True, workflow_manual_run_lab=True,
    ) == "isolated_workflow_manual_run_lab"
    with pytest.raises(ValueError):
        resolve_session_mode(isolated_db=False, plan_lab=False, workflow_lab=True, workflow_manual_run_lab=True)
    with pytest.raises(ValueError):
        resolve_session_mode(isolated_db=True, plan_lab=False, workflow_manual_run_lab=True)
    with pytest.raises(ValueError):
        resolve_session_mode(
            isolated_db=True, plan_lab=False, workflow_lab=True, workflow_manual_run_lab=True,
            file_lab=True,
        )


def test_configuration_only_mode_has_no_authorize_or_manual_run_path():
    from workspace_core_bridge import create_isolated_bridge
    from domain.workflow_center_lab import WorkflowCenterLabAdapter

    core = create_isolated_bridge(REPOSITORY_ROOT)
    adapter = WorkflowCenterLabAdapter.create_isolated(core, manual_run_enabled=False)
    try:
        workflow_id = _save(adapter)
        assert adapter.manual_run_enabled is False
        before = _counts(adapter.store)
        assert adapter.prepare_enable(workflow_id, 1) == ""
        assert adapter.prepare_manual_run(workflow_id, 1) == ""
        assert adapter.confirm_execution("forged-token") is False
        assert _counts(adapter.store) == before
        row = adapter._service.get_workflow(workflow_id)
        assert bool(row["enabled"]) is False
        assert row["authorized_version"] is None
    finally:
        assert adapter.prepare_close()
        assert adapter.close()
        core.close()


def test_authorization_is_explicit_version_bound_one_shot_and_disable_revokes_run_permission(manual_lab):
    _core, adapter, _bridge = manual_lab
    workflow_id = _save(adapter)
    enable = adapter.prepare_enable(workflow_id, 1)
    assert enable
    assert adapter.execution_preview["operation"] == "enable"
    assert adapter.confirm_execution("stale-" + enable) is False
    assert adapter.confirm_execution(enable) is True
    assert adapter.confirm_execution(enable) is False
    row = adapter._service.get_workflow(workflow_id)
    assert (row["version"], row["enabled"], row["authorized_version"]) == (1, True, 1)

    disable = adapter.prepare_disable(workflow_id, 1)
    assert disable
    assert adapter.confirm_execution(disable) is True
    row = adapter._service.get_workflow(workflow_id)
    assert (row["enabled"], row["authorized_version"]) == (False, None)
    assert adapter.prepare_manual_run(workflow_id, 1) == ""


def test_run_preview_cancel_and_replay_have_no_database_side_effects(manual_lab):
    _core, adapter, _bridge = manual_lab
    workflow_id = _save(adapter)
    _enable(adapter, workflow_id)
    before = _counts(adapter.store)
    token = _new_run(adapter, workflow_id)
    preview = adapter.execution_preview
    assert preview["workflow_id"] == workflow_id
    assert preview["version"] == 1
    assert [step["type"] for step in preview["steps"]] == ["device_status", "diagnostic_summary"]
    assert "workflow_runs" in preview["expected_local_records"]
    assert _counts(adapter.store) == before
    assert adapter.cancel_execution_intent(token)
    assert not adapter.cancel_execution_intent(token)
    assert not adapter.confirm_execution(token)
    assert _counts(adapter.store) == before


def test_real_v1_runner_completes_approved_steps_and_independent_sqlite_readback(manual_lab):
    from domain.workflow_manual_run import ApprovedWorkflowRunner
    from super_brain.storage import LocalStore
    from super_brain.workflow import WorkflowService

    core, adapter, _bridge = manual_lab
    steps = [
        {"id": "device", "type": "device_status"},
        {"id": "diagnostics", "type": "diagnostic_summary"},
        {"id": "summary", "type": "execution_summary"},
    ]
    workflow_id = _save(adapter, steps=steps)
    _enable(adapter, workflow_id)
    before = _counts(adapter.store)
    token = _new_run(adapter, workflow_id)
    assert _counts(adapter.store) == before
    assert adapter.confirm_execution(token)
    run_id = adapter.current_run_id
    assert run_id
    runner_type = ApprovedWorkflowRunner
    raw_run = adapter.store.connection.execute("SELECT * FROM workflow_runs WHERE run_id=?", (run_id,)).fetchone()
    current = adapter._service.get_workflow(workflow_id)
    snapshot = runner_type._decode(raw_run["definition_json"])
    canonical = runner_type._approved_definition(snapshot, adapter.store)
    rows = adapter.store.connection.execute(
        "SELECT step_id,workflow_version,step_type,step_json FROM workflow_run_steps WHERE run_id=? ORDER BY step_order",
        (run_id,),
    ).fetchall()
    actual_diagnostics = {
        "source_kind": raw_run["source_kind"],
        "workflow_version": raw_run["workflow_version"],
        "snapshot": snapshot,
        "canonical": canonical,
        "current_version": current["version"] if current else None,
        "current_enabled": current["enabled"] if current else None,
        "current_authorized_version": current["authorized_version"] if current else None,
        "current_definition": current["definition"] if current else None,
        "steps": [dict(row) for row in rows],
        "authorization_failure": adapter._service._run_authorization_failure_tx(raw_run),
    }
    assert (raw_run["source_kind"] == "manual" and canonical == current["definition"]
            and current["authorized_version"] == current["version"]
            and all(r["step_json"] == json.dumps(s, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
                    for r, s in zip(rows, canonical["steps"]))), actual_diagnostics
    result = ApprovedWorkflowRunner(adapter.database_path).run_to_checkpoint(run_id)
    queue = adapter.store.connection.execute(
        "SELECT state,latest_decision,wait_reason FROM coordination_jobs WHERE source_kind='workflow' AND source_id=?",
        (run_id,),
    ).fetchone()
    queued_rows = [dict(row) for row in adapter.store.connection.execute(
        "SELECT source_kind,job_type,priority,state,latest_decision,wait_reason "
        "FROM coordination_jobs WHERE state='queued' ORDER BY priority,queue_order"
    ).fetchall()]
    assert result["state"] == "completed", (
        f"runner={result}; queue={dict(queue) if queue else None}; "
        f"settings={dict(adapter.store.connection.execute('SELECT * FROM coordination_settings').fetchone())}; "
        f"queued={queued_rows}"
    )

    independent = LocalStore(adapter.database_path)
    try:
        service = WorkflowService(independent)
        run = service.run(run_id)
        assert run["workflow_id"] == workflow_id
        assert run["workflow_version"] == 1
        assert run["state"] == "completed"
        assert [step["step"]["type"] for step in run["steps"]] == [
            "device_status", "diagnostic_summary", "execution_summary",
        ]
        assert [step["state"] for step in run["steps"]] == ["completed"] * 3
        assert all(step["verification_status"] == "confirmed" for step in run["steps"])
        assert all(step["result"] is not None for step in run["steps"])
        names = [event["event_name"] for event in service.events(run_id)]
        assert "run_created" in names and "run_claimed" in names and "run_completed" in names
        assert names.count("step_completed") >= 2
        assert names.count("local_activity_saved") == 1
        assert len(service.activities_for_run(run_id)) == 1
        assert service.activities_for_run(run_id)[0]["activity_type"] == "summary"
        assert independent.connection.execute(
            "SELECT COUNT(*) FROM workspace_runs WHERE run_id=?", (run_id,),
        ).fetchone()[0] == 0
        assert independent.connection.execute(
            "SELECT COUNT(*) FROM tasks WHERE skill_id NOT LIKE 'workflow.%' AND skill_id != 'workflow.engine'",
        ).fetchone()[0] == before["tasks"]
    finally:
        independent.close()


def test_manual_confirmation_replay_creates_only_one_v1_run(manual_lab):
    _core, adapter, _bridge = manual_lab
    workflow_id = _save(adapter)
    _enable(adapter, workflow_id)
    token = _new_run(adapter, workflow_id)
    assert adapter.confirm_execution(token)
    run_id = adapter.current_run_id
    assert run_id
    assert not adapter.confirm_execution(token)
    assert adapter.store.connection.execute("SELECT COUNT(*) FROM workflow_runs").fetchone()[0] == 1
    adapter.cancel_run(run_id)
    row = adapter._service.run(run_id)
    assert row["state"] == "cancelled"


def test_run_preview_fails_closed_after_workflow_version_changes(manual_lab):
    from super_brain.workflow import WorkflowService

    _core, adapter, _bridge = manual_lab
    workflow_id = _save(adapter)
    _enable(adapter, workflow_id)
    token = _new_run(adapter, workflow_id)
    service = WorkflowService(adapter.store)
    service.update_workflow(workflow_id, 1, "已改版", "版本改变", {
        "on_failure": "stop",
        "steps": [
            {"id": "new_a", "type": "device_status"},
            {"id": "new_b", "type": "execution_summary"},
        ],
    })
    before = _counts(adapter.store)
    assert not adapter.confirm_execution(token)
    assert not adapter.current_run_id
    assert _counts(adapter.store) == before
    row = service.get_workflow(workflow_id)
    assert row["version"] == 2 and not row["enabled"] and row["authorized_version"] is None


def test_disabling_or_deleting_workflow_after_preview_blocks_manual_run(manual_lab):
    from super_brain.workflow import WorkflowService

    _core, adapter, _bridge = manual_lab
    workflow_id = _save(adapter)
    _enable(adapter, workflow_id)
    token = _new_run(adapter, workflow_id)
    service = WorkflowService(adapter.store)
    service.set_workflow_enabled(workflow_id, False, 1, user_confirmed=True)
    before = _counts(adapter.store)
    assert not adapter.confirm_execution(token)
    assert adapter.store.connection.execute("SELECT COUNT(*) FROM workflow_runs").fetchone()[0] == before["workflow_runs"]
    assert adapter.current_run_id == ""

    enable = adapter.prepare_enable(workflow_id, 1)
    assert enable and adapter.confirm_execution(enable)
    token = adapter.prepare_manual_run(workflow_id, 1)
    service.delete_workflow(workflow_id, 1, user_confirmed=True)
    before = _counts(adapter.store)
    assert not adapter.confirm_execution(token)
    assert adapter.store.connection.execute("SELECT COUNT(*) FROM workflow_runs").fetchone()[0] == before["workflow_runs"]


def test_unapproved_snapshot_step_is_cancelled_before_v1_dispatch(manual_lab):
    from domain.workflow_manual_run import ApprovedWorkflowRunner
    from super_brain.workflow import WorkflowService

    _core, adapter, _bridge = manual_lab
    workflow_id = _save(adapter)
    _enable(adapter, workflow_id)
    token = _new_run(adapter, workflow_id)
    assert adapter.confirm_execution(token)
    run_id = adapter.current_run_id
    adapter.store.connection.execute(
        "UPDATE workflow_runs SET definition_json=? WHERE run_id=?",
        (json.dumps({"on_failure": "stop", "steps": [
            {"id": "one", "type": "workspace_launch", "workspace_id": "synthetic-missing"},
            {"id": "two", "type": "execution_summary"},
        ]}), run_id),
    )
    adapter.store.connection.commit()
    result = ApprovedWorkflowRunner(adapter.database_path).run_to_checkpoint(run_id)
    assert result["state"] in {"cancelled", "failed"}
    service = WorkflowService(adapter.store)
    assert service.run(run_id)["state"] != "completed"
    assert all(step["state"] != "completed" for step in service.run_steps(run_id))
    assert adapter.store.connection.execute("SELECT COUNT(*) FROM workspace_runs").fetchone()[0] == 0
    assert any(event["event_name"] in {"run_cancelled_before_validation", "run_cancelled_before_next_step"}
               for event in service.events(run_id))


def test_runner_detects_unapproved_step_inserted_between_steps(manual_lab):
    from domain.workflow_manual_run import ApprovedWorkflowRunner
    from super_brain.storage import LocalStore
    from super_brain.workflow import WorkflowService

    _core, adapter, _bridge = manual_lab
    workflow_id = _save(adapter, steps=[
        {"id": "first", "type": "device_status"},
        {"id": "second", "type": "diagnostic_summary"},
    ])
    _enable(adapter, workflow_id)
    token = _new_run(adapter, workflow_id)
    assert adapter.confirm_execution(token)
    run_id = adapter.current_run_id

    class RacingRunner(ApprovedWorkflowRunner):
        changed = False

        def _execute_readonly(self, tasks, step):
            result = super()._execute_readonly(tasks, step)
            if step["id"] == "first" and not self.changed:
                self.changed = True
                second = LocalStore(self.database_path)
                try:
                    second.connection.execute(
                        "UPDATE workflow_run_steps SET step_type='workspace_launch', "
                        "step_json=? WHERE run_id=? AND step_id='second'",
                        (json.dumps({"id": "second", "type": "workspace_launch",
                                     "workspace_id": "synthetic-missing"}), run_id),
                    )
                    second.connection.commit()
                finally:
                    second.close()
            return result

    result = RacingRunner(adapter.database_path).run_to_checkpoint(run_id)
    assert result["state"] != "completed"
    service = WorkflowService(adapter.store)
    run = service.run(run_id)
    queue_state = dict(adapter.store.connection.execute(
        "SELECT state,latest_decision,wait_reason FROM coordination_jobs WHERE source_kind='workflow' AND source_id=?",
        (run_id,),
    ).fetchone())
    assert run["steps"][0]["state"] == "completed", (
        f"runner state={result.get('state')}; queue={queue_state}"
    )
    assert run["steps"][1]["state"] in {"cancelled", "failed"}
    assert adapter.store.connection.execute("SELECT COUNT(*) FROM workspace_runs").fetchone()[0] == 0


def test_live_worker_lock_identity_remains_active_and_is_never_reported_as_completed(manual_lab):
    from domain.workflow_manual_run import ApprovedWorkflowRunner
    from super_brain.worker_lock import WorkerFileLock
    from super_brain.workflow import WorkflowService

    _core, adapter, _bridge = manual_lab
    workflow_id = _save(adapter)
    _enable(adapter, workflow_id)
    token = _new_run(adapter, workflow_id)
    assert adapter.confirm_execution(token)
    run_id = adapter.current_run_id
    lock = WorkerFileLock(adapter.database_path)
    assert lock.acquire()
    try:
        now = "2026-11-23T00:00:00+00:00"
        adapter.store.connection.execute(
            "UPDATE workflow_runs SET state='running',owner_worker_id=?,ownership_generation=1,started_at_utc=? WHERE run_id=?",
            (lock.worker_id, now, run_id),
        )
        adapter.store.connection.execute(
            "UPDATE coordination_jobs SET state='running',owner_id=? WHERE source_kind='workflow' AND source_id=?",
            (lock.worker_id, run_id),
        )
        adapter.store.connection.commit()
        result = ApprovedWorkflowRunner(adapter.database_path).run_to_checkpoint(run_id)
        assert result["state"] == "running"
        assert WorkflowService(adapter.store).recover_abandoned() == []
    finally:
        lock.release()
    # Once the recorded owner lock is gone, V1 recovery queues the untouched run;
    # it remains explicitly uncompleted and can then be cancelled.
    recovered = WorkflowService(adapter.store).recover_abandoned()
    assert recovered == [run_id]
    run = WorkflowService(adapter.store).run(run_id)
    assert run["state"] == "queued"
    assert all(step["state"] == "pending" for step in run["steps"])
    assert adapter.display_run_state(run_id) == "waiting"
    assert adapter.cancel_run(run_id)
    assert WorkflowService(adapter.store).run(run_id)["state"] == "cancelled"


def test_coordination_admission_wait_is_visible_and_does_not_finish_the_run(manual_lab):
    from domain.workflow_manual_run import ApprovedWorkflowRunner
    from super_brain.workflow import WorkflowService

    _core, adapter, _bridge = manual_lab
    first_id = _save(adapter, name="先排队的合成工作流")
    second_id = _save(adapter, name="等待前项的合成工作流")
    _enable(adapter, first_id)
    assert adapter.select_workflow(second_id)
    _enable(adapter, second_id)
    # The isolated V1 API still requires explicit confirmation for each run.
    # Create both before dispatch so the second has a real earlier queue entry.
    first_run_id = adapter._service.start_run(
        first_id, expected_version=1, user_confirmed=True, trigger="manual",
    )
    run_id = adapter._service.start_run(
        second_id, expected_version=1, user_confirmed=True, trigger="manual",
    )
    adapter._current_run_id = run_id
    result = ApprovedWorkflowRunner(adapter.database_path).run_to_checkpoint(run_id)
    assert result["state"] == "queued"
    assert adapter.display_run_state(run_id) == "resource_blocked"
    run = WorkflowService(adapter.store).run(run_id)
    assert run["state"] == "queued"
    assert all(step["state"] == "pending" for step in run["steps"])
    decision = adapter.store.connection.execute(
        "SELECT latest_decision,wait_reason FROM coordination_jobs WHERE source_kind='workflow' AND source_id=?",
        (run_id,),
    ).fetchone()
    assert decision["latest_decision"] == "wait_priority"
    assert "优先级" in decision["wait_reason"] or "等待" in decision["wait_reason"]
    assert adapter.cancel_run(run_id)
    assert WorkflowService(adapter.store).run(run_id)["state"] == "cancelled"
    assert adapter.cancel_run(first_run_id)
    assert WorkflowService(adapter.store).run(first_run_id)["state"] == "cancelled"


def test_history_selection_is_read_only_and_returns_v1_step_event_facts(manual_lab):
    from domain.workflow_manual_run import ApprovedWorkflowRunner
    from super_brain.workflow import WorkflowService

    _core, adapter, _bridge = manual_lab
    workflow_id = _save(adapter, steps=[
        {"id": "device", "type": "device_status"},
        {"id": "summary", "type": "execution_summary"},
    ])
    _enable(adapter, workflow_id)
    token = _new_run(adapter, workflow_id)
    assert adapter.confirm_execution(token)
    run_id = adapter.current_run_id
    assert ApprovedWorkflowRunner(adapter.database_path).run_to_checkpoint(run_id)["state"] == "completed"
    before = _counts(adapter.store)
    assert adapter.select_run(run_id)
    assert _counts(adapter.store) == before
    detail = adapter.selected_run
    assert detail["run_id"] == run_id and detail["workflow_version"] == 1
    assert len(detail["steps"]) == 2
    assert adapter.selected_run_events
    assert _counts(adapter.store) == before


def test_post_start_readback_failure_is_unknown_until_manual_read_only_review(manual_lab, monkeypatch):
    _core, adapter, _bridge = manual_lab
    workflow_id = _save(adapter)
    _enable(adapter, workflow_id)
    token = _new_run(adapter, workflow_id)
    original = adapter._read_run_independent
    monkeypatch.setattr(adapter, "_read_run_independent",
                        lambda _run_id: (_ for _ in ()).throw(OSError("isolated readback fault")))
    assert not adapter.confirm_execution(token)
    assert adapter.execution_unresolved
    before = _counts(adapter.store)
    assert not adapter.confirm_execution(token)
    assert _counts(adapter.store) == before
    monkeypatch.setattr(adapter, "_read_run_independent", original)
    assert adapter.prepare_close() is False
    assert adapter.review_execution_unresolved()
    assert not adapter.execution_unresolved
    assert _counts(adapter.store)["workflow_runs"] == 1
    assert adapter.current_run and adapter.current_run["state"] == "queued"
    assert all(step["state"] == "pending" for step in adapter.current_run["steps"])


def test_close_refuses_active_run_then_allows_close_after_v1_cancel(manual_lab):
    _core, adapter, _bridge = manual_lab
    workflow_id = _save(adapter)
    _enable(adapter, workflow_id)
    token = _new_run(adapter, workflow_id)
    assert adapter.confirm_execution(token)
    run_id = adapter.current_run_id
    assert adapter.prepare_close() is False
    assert adapter.cancel_run(run_id)
    assert adapter.prepare_close() is True
    assert adapter.close() is True


def test_qml_exposes_separate_authorize_run_and_read_only_history_actions(qapp, manual_lab):
    core, adapter, bridge = manual_lab
    workflow_id = _save(adapter, steps=[
        {"id": "device", "type": "device_status"},
        {"id": "diagnostics", "type": "diagnostic_summary"},
        {"id": "summary", "type": "execution_summary"},
    ])
    engine, window, _shell = _qml_window(qapp, core, bridge)
    try:
        assert len(bridge.items) == 1
        assert _find(window, "authorizeWorkflow")
        assert _find(window, "prepareManualWorkflowRun")
        assert _find(window, "workflowRunHistory")
        assert bridge.selectWorkflow(workflow_id)
        QCoreApplication.processEvents()
        authorize = _find(window, "authorizeWorkflow")
        assert authorize.isEnabled()
        before = _counts(adapter.store)
        authorize.click()
        QCoreApplication.processEvents()
        assert _find(window, "workflowExecutionConfirmation").property("visible") is True
        assert _counts(adapter.store) == before
        _find(window, "confirmWorkflowExecution").click()
        QCoreApplication.processEvents()
        assert bool(adapter._service.get_workflow(workflow_id)["enabled"])

        before = _counts(adapter.store)
        _find(window, "prepareManualWorkflowRun").click()
        QCoreApplication.processEvents()
        assert _find(window, "workflowExecutionConfirmation").property("visible") is True
        assert _counts(adapter.store) == before
        _find(window, "cancelWorkflowExecution").click()
        QCoreApplication.processEvents()
        assert _counts(adapter.store) == before
        assert not adapter.current_run_id
    finally:
        window.close()
        QCoreApplication.processEvents()
        engine.clearComponentCache()
        engine.deleteLater()
        QCoreApplication.processEvents()


def test_qml_run_confirmation_uses_one_v1_run_and_history_detail(qapp, manual_lab):
    from super_brain.workflow import WorkflowService

    core, adapter, bridge = manual_lab
    workflow_id = _save(adapter, steps=[
        {"id": "device", "type": "device_status"},
        {"id": "diagnostics", "type": "diagnostic_summary"},
        {"id": "summary", "type": "execution_summary"},
    ])
    engine, window, _shell = _qml_window(qapp, core, bridge)
    try:
        assert len(bridge.items) == 1
        assert bridge.selectWorkflow(workflow_id)
        QCoreApplication.processEvents()
        QCoreApplication.processEvents()
        _find(window, "authorizeWorkflow").click()
        QCoreApplication.processEvents()
        _find(window, "confirmWorkflowExecution").click()
        QCoreApplication.processEvents()
        assert adapter._service.get_workflow(workflow_id)["authorized_version"] == 1
        assert bridge.selectWorkflow(workflow_id)
        QCoreApplication.processEvents()
        assert bridge.selectedWorkflowId == workflow_id
        assert bridge.selectedDetail["enabled"] is True
        assert not bool(_find(window, "editSelectedWorkflow").property("enabled"))
        assert bool(_find(window, "disableWorkflow").property("enabled"))
        assert bool(_find(window, "prepareManualWorkflowRun").property("enabled"))
        original_name = adapter.draft_name
        adapter.set_draft_name("未授权编辑尝试")
        assert adapter.draft_name == original_name and not adapter.dirty

        _find(window, "prepareManualWorkflowRun").click()
        QCoreApplication.processEvents()
        preview = _find(window, "workflowExecutionConfirmation")
        assert preview.property("visible") is True
        _find(window, "confirmWorkflowExecution").click()
        _wait_for_run(qapp, bridge)
        assert adapter.store.connection.execute("SELECT COUNT(*) FROM workflow_runs").fetchone()[0] == 1
        run = WorkflowService(adapter.store).run(adapter.current_run_id)
        assert run["state"] == "completed"
        assert all(row["state"] == "completed" for row in run["steps"])
        assert _find(window, "workflowRunHistory")
    finally:
        window.close()
        QCoreApplication.processEvents()
        engine.clearComponentCache()
        engine.deleteLater()
        QCoreApplication.processEvents()


def test_qml_cancel_button_is_available_while_v1_step_is_running(qapp, manual_lab, monkeypatch):
    from threading import Event
    from time import monotonic

    from domain.workflow_manual_run import ApprovedWorkflowRunner
    from super_brain.workflow import WorkflowService

    core, adapter, bridge = manual_lab
    workflow_id = _save(adapter, steps=[
        {"id": "device", "type": "device_status"},
        {"id": "diagnostics", "type": "diagnostic_summary"},
    ])
    entered = Event()
    release = Event()
    original_execute = ApprovedWorkflowRunner._execute_readonly

    def hold_running_step(self, tasks, step):
        if step.get("id") == "diagnostics":
            entered.set()
            if not release.wait(5):
                raise TimeoutError("test gate release timed out")
        return original_execute(self, tasks, step)

    monkeypatch.setattr(ApprovedWorkflowRunner, "_execute_readonly", hold_running_step)
    engine, window, _shell = _qml_window(qapp, core, bridge)
    try:
        assert bridge.selectWorkflow(workflow_id)
        QCoreApplication.processEvents()
        _find(window, "authorizeWorkflow").click()
        QCoreApplication.processEvents()
        _find(window, "confirmWorkflowExecution").click()
        QCoreApplication.processEvents()
        assert adapter._service.get_workflow(workflow_id)["authorized_version"] == 1

        _find(window, "prepareManualWorkflowRun").click()
        QCoreApplication.processEvents()
        _find(window, "confirmWorkflowExecution").click()
        deadline = monotonic() + 4
        while not entered.is_set() and monotonic() < deadline:
            QTest.qWait(10)
        assert entered.is_set(), "V1 runner did not reach the held, already-running step"
        run_id = adapter.current_run_id
        run = WorkflowService(adapter.store).run(run_id)
        assert run["state"] == "running"
        assert adapter.prepare_close() is False

        cancel = _find(window, "cancelCurrentWorkflowRun")
        assert cancel.isVisible() and cancel.isEnabled(), "running V1 workflow must expose its safe cancel-request action"
        cancel.click()
        QCoreApplication.processEvents()
        assert adapter.store.connection.execute(
            "SELECT cancel_requested FROM workflow_runs WHERE run_id=?", (run_id,),
        ).fetchone()[0] == 1
        release.set()
        _wait_for_run(qapp, bridge)
        assert WorkflowService(adapter.store).run(run_id)["state"] == "cancelled"
        assert adapter.prepare_close() is True
    finally:
        release.set()
        if bridge.runnerBusy:
            deadline = monotonic() + 4
            while bridge.runnerBusy and monotonic() < deadline:
                QTest.qWait(10)
        window.close()
        QCoreApplication.processEvents()
        engine.clearComponentCache()
        engine.deleteLater()
        QCoreApplication.processEvents()


def test_qml_configuration_only_mode_keeps_manual_run_controls_unavailable(qapp, manual_lab):
    from workflow_center_bridge import WorkflowCenterBridge
    from domain.workflow_center_lab import WorkflowCenterLabAdapter

    core, _adapter, _bridge = manual_lab
    ordinary = WorkflowCenterLabAdapter.create_isolated(core)
    bridge = WorkflowCenterBridge(ordinary)
    engine, window, _shell = _qml_window(qapp, core, bridge)
    try:
        assert not bridge.manualRunEnabled
        assert not _find(window, "authorizeWorkflow").isEnabled()
        assert not _find(window, "prepareManualWorkflowRun").isEnabled()
        assert not _find(window, "workflowRunHistory").isVisible()
    finally:
        window.close()
        QCoreApplication.processEvents()
        engine.clearComponentCache()
        engine.deleteLater()
        ordinary.close()
        QCoreApplication.processEvents()
        if ordinary.dirty:
            ordinary.cancel_draft()
        assert ordinary.close()


def test_committed_start_run_response_loss_is_recovered_readonly_without_retry(manual_lab, monkeypatch):
    """A committed V1 run can be recovered when start_run loses its return value."""
    from super_brain.workflow import WorkflowService

    _core, adapter, _bridge = manual_lab
    workflow_id = _save(adapter, steps=[
        {"id": "device", "type": "device_status"},
        {"id": "summary", "type": "execution_summary"},
    ])
    _enable(adapter, workflow_id)
    token = _new_run(adapter, workflow_id)
    original = adapter._service.start_run
    calls = []
    committed_run_id = ""
    before_counts = adapter._execution_counts(adapter.store)

    def commit_then_lose_response(*args, **kwargs):
        calls.append((args, kwargs))
        original(*args, **kwargs)
        raise RuntimeError("injected committed-run response loss")

    monkeypatch.setattr(adapter._service, "start_run", commit_then_lose_response)
    try:
        assert adapter.confirm_execution(token) is False
        assert adapter.execution_unresolved is True
        assert adapter.current_run_id == ""

        # The write really committed even though the caller never received its ID.
        rows = adapter.store.connection.execute(
            "SELECT run_id FROM workflow_runs WHERE workflow_id=? AND source_kind='manual'",
            (workflow_id,),
        ).fetchall()
        assert len(rows) == 1
        committed_run_id = str(rows[0]["run_id"])
        assert WorkflowService(adapter.store).run(committed_run_id)["state"] == "queued"
        committed_counts = adapter._execution_counts(adapter.store)
        expected_deltas = {"workflow_runs": 1, "workflow_run_steps": 2,
                           "workflow_events": 1, "workflow_config_events": 1}
        assert {key: committed_counts[key] - before_counts[key] for key in before_counts} == {
            key: expected_deltas.get(key, 0) for key in before_counts
        }

        assert adapter.confirm_execution(token) is False
        assert len(calls) == 1
        assert adapter.store.connection.execute(
            "SELECT COUNT(*) FROM workflow_runs WHERE workflow_id=?", (workflow_id,),
        ).fetchone()[0] == 1
        assert adapter.prepare_close() is False

        # Recovery is explicitly read-only. It must find the one committed run,
        # restore its exact identity and actual V1 state, and never invoke start_run again.
        read_snapshot = adapter._read_lost_run_snapshot
        snapshot = read_snapshot(adapter._execution_unresolved)
        monkeypatch.setattr(adapter, "_read_lost_run_snapshot",
                            lambda _pending: (snapshot[0], [committed_run_id, "ambiguous-candidate"],
                                              None, None, []))
        assert adapter.review_execution_unresolved() is False
        assert adapter.execution_unresolved is True
        assert adapter.current_run_id == ""
        assert adapter.prepare_close() is False
        monkeypatch.setattr(adapter, "_read_lost_run_snapshot",
                            lambda _pending: (_ for _ in ()).throw(OSError("read-only snapshot unavailable")))
        assert adapter.review_execution_unresolved() is False
        assert adapter.execution_unresolved is True
        assert adapter.current_run_id == ""
        assert adapter.prepare_close() is False
        monkeypatch.setattr(adapter, "_read_lost_run_snapshot", read_snapshot)
        assert adapter.review_execution_unresolved() is True
        assert adapter.execution_unresolved is False
        assert adapter.current_run_id == committed_run_id
        run = adapter.current_run
        assert run["state"] == "queued"
        assert run["workflow_id"] == workflow_id and run["workflow_version"] == 1
        assert [step["step"]["type"] for step in run["steps"]] == [
            "device_status", "execution_summary",
        ]
        assert [step["state"] for step in run["steps"]] == ["pending", "pending"]
        assert len(calls) == 1
        assert adapter._execution_counts(adapter.store) == committed_counts

        assert adapter.cancel_run(committed_run_id) is True
        assert WorkflowService(adapter.store).run(committed_run_id)["state"] == "cancelled"
        assert adapter.prepare_close() is True
    finally:
        # RED cleanup only: use the exact ID read from isolated SQLite, never retry
        # start_run, then let the real V1 read-only verifier and cancel path release it.
        if adapter.execution_unresolved and not adapter.current_run_id:
            found = adapter.store.connection.execute(
                "SELECT run_id FROM workflow_runs WHERE workflow_id=? AND source_kind='manual'",
                (workflow_id,),
            ).fetchall()
            if len(found) == 1:
                committed_run_id = str(found[0]["run_id"])
                adapter._current_run_id = committed_run_id
                adapter.review_execution_unresolved()
        if committed_run_id and adapter.current_run_id == committed_run_id:
            state = WorkflowService(adapter.store).run(committed_run_id)
            if state and state["state"] in {"queued", "running", "awaiting_approval"}:
                adapter.cancel_run(committed_run_id)
        if not adapter._closed and adapter.prepare_close():
            adapter.close()
