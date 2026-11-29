"""PRODUCT-REALUSE13 automation-to-workflow authorization and execution tests.

All business facts are written only to a fresh LocalStore below the EE01 child
TEMP root.  The optional workspace launch test uses the existing SHA-pinned
harmless REALUSE04 test target and the V1 workspace execution service.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import time
import uuid

import pytest

APP_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = APP_ROOT.parents[1]
for candidate in (APP_ROOT, APP_ROOT / "tests", REPOSITORY_ROOT / "src"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from test_product_realuse04 import (  # noqa: E402
    FIXTURE_EXE, FIXTURE_SHA256, PersistentSession, ensure_app,
)


@pytest.fixture(scope="module", autouse=True)
def qapp():
    assert os.environ.get("QT_QPA_PLATFORM") == "offscreen"
    assert os.environ.get("QT_QUICK_BACKEND") == "software"
    from PySide6.QtQuickControls2 import QQuickStyle
    QQuickStyle.setStyle("Basic")
    return ensure_app()


@pytest.fixture
def link_lab():
    from super_brain.storage import LocalStore
    from super_brain.tasking import TaskService
    from super_brain.worker_lock import WorkerFileLock
    from super_brain.skills import WORKFLOW_ENGINE_SKILL
    from super_brain.workflow import WorkflowService
    from domain.automation_persistent_lab import PersistentAutomationRuleLabAdapter

    root = REPOSITORY_ROOT / "v2" / "tools" / "evidence"
    root.mkdir(parents=True, exist_ok=True)
    database = root / f"realuse13-{uuid.uuid4().hex}.sqlite"
    assert len(str(WorkerFileLock(database).path)) < 240
    store = LocalStore(database)
    tasks = TaskService(store, sample_interval_seconds=10)
    manifest = WORKFLOW_ENGINE_SKILL
    store.upsert_builtin_skill(
        skill_id=manifest.skill_id, name=manifest.name, version=manifest.version,
        purpose=manifest.purpose, permissions=list(manifest.permissions),
        requires_network=manifest.requires_network, essential=manifest.essential,
        high_resource=manifest.high_resource,
    )
    if not store.get_skill(manifest.skill_id)["enabled"]:
        store.set_skill_enabled(manifest.skill_id, True)
    workflows = WorkflowService(store, tasks)
    automation = PersistentAutomationRuleLabAdapter(
        tasks, store, database_path=database, manual_run_enabled=True,
        schedule_execution_enabled=True, workflow_link_enabled=True,
        device_event_enabled=True,
    )
    assert automation.bind_workflow_center_service(workflows)
    try:
        yield database, store, tasks, workflows, automation
    finally:
        if automation.pending_token:
            automation.cancel_intent(automation.pending_token)
        if automation.manual_pending_token:
            automation.cancel_manual_run(automation.manual_pending_token)
        if automation.dirty:
            automation.cancel_draft()
        if automation.unresolved:
            assert automation.review_unresolved() or automation.review_schedule_unknown_readonly()
        assert automation.close(), automation.status
        workflows.recover_abandoned()
        store.close()


def _create_enabled_workflow(service, *, name="合成跨模块工作流", definition=None):
    definition = definition or {
        "on_failure": "stop",
        "steps": [
            {"id": "device", "type": "device_status"},
            {"id": "summary", "type": "execution_summary"},
        ],
    }
    workflow_id = service.create_workflow(name, "REALUSE13 隔离测试定义", definition)
    service.set_workflow_enabled(workflow_id, True, 1, user_confirmed=True)
    return workflow_id


def _create_link_rule(adapter, workflow_id, version=1, *, trigger="manual", scheduled_at=None,
                      schedule_kind="once", schedule_local_time="09:00", schedule_weekdays="0"):
    assert adapter.begin_new()
    adapter.set_draft_name("自动触发隔离工作流")
    adapter.set_draft_description("只创建一个具有明确来源的 V1 工作流运行。")
    assert adapter.set_draft_trigger_type(trigger)
    if trigger == "schedule":
        assert adapter.set_draft_schedule_kind(schedule_kind)
        if schedule_kind == "once":
            adapter.set_draft_schedule_local_datetime(
                scheduled_at or (datetime.now() - timedelta(minutes=1)).strftime("%Y-%m-%dT%H:%M")
            )
        else:
            adapter.set_draft_schedule_local_time(schedule_local_time)
            if schedule_kind == "weekly":
                assert adapter.set_draft_schedule_weekdays(schedule_weekdays)
    assert adapter.set_draft_action_type("start_workflow")
    assert adapter.set_draft_workflow_target(workflow_id, version)
    token = adapter.prepare_save()
    assert token, adapter.status
    assert adapter.confirm_intent(token), adapter.status
    return adapter.selected_rule_id


def _authorize_rule(adapter, rule_id):
    if not adapter.service.global_enabled():
        token = adapter.prepare_global_toggle(True)
        assert token and adapter.confirm_intent(token), adapter.manual_status
    assert adapter.select_rule(rule_id), adapter.status
    token = adapter.prepare_rule_toggle(rule_id, True)
    assert token and adapter.confirm_intent(token), adapter.manual_status


def _create_device_event_rule(adapter, action_type, *, workspace_id="", event_type="power_changed"):
    assert adapter.begin_new()
    adapter.set_draft_name(f"设备事件 {action_type}")
    adapter.set_draft_description("由隔离 V1 设备事件触发的合成规则。")
    assert adapter.set_draft_trigger_type("device_event")
    assert adapter.set_draft_device_event(event_type)
    assert adapter.set_draft_action_type(action_type)
    if action_type == "notification":
        adapter.set_draft_action_title("合成设备提醒")
        adapter.set_draft_action_content("仅在隔离数据库记录。")
    elif action_type == "workspace_confirmation":
        assert adapter.set_draft_workspace_target(workspace_id)
    token = adapter.prepare_save()
    assert token and adapter.confirm_intent(token), adapter.status
    rule_id = adapter.selected_rule_id
    _authorize_rule(adapter, rule_id)
    return rule_id


def _submit_device_observation(adapter, previous, sample, transition):
    assert adapter.submit_device_observation(previous, sample, transition)
    deadline = time.monotonic() + 10
    while adapter.schedule_worker_active and time.monotonic() < deadline:
        time.sleep(0.01)
    assert not adapter.schedule_worker_active, "设备事件 worker 未在定向测试时限内结束"
    result = adapter.take_schedule_worker_result()
    assert result is not None
    return result


def _linked_run(store, automation_run_id):
    rows = store.connection.execute(
        "SELECT run_id, workflow_id, workflow_version, state FROM workflow_runs "
        "WHERE source_kind='automation' AND source_id=? ORDER BY run_id", (automation_run_id,),
    ).fetchall()
    return [dict(row) for row in rows]


def _bind_workflow_consumer(database, tasks, automation, *, cross_module=False,
                            workspace_execution=None):
    from types import SimpleNamespace
    from domain.workflow_center_lab import WorkflowCenterLabAdapter
    from workflow_center_bridge import WorkflowCenterBridge
    from automation_rule_bridge import AutomationRuleBridge

    core = SimpleNamespace(
        tasks=tasks,
        isolated_database_path=Path(database),
        isolated_root=Path(database).resolve().parent,
    )
    adapter = WorkflowCenterLabAdapter(
        core, manual_run_enabled=True, cross_module_enabled=cross_module,
        automation_source_enabled=True,
    )
    if workspace_execution is not None:
        adapter.bind_workspace_execution(workspace_execution)
    assert automation.bind_workflow_center_service(adapter._service)
    workflow_bridge = WorkflowCenterBridge(adapter)
    automation_bridge = AutomationRuleBridge(automation)
    assert automation_bridge.bind_workflow_center(workflow_bridge)
    return adapter, workflow_bridge, automation_bridge


@contextmanager
def _automation_approval_lab(label):
    """Build an automation-sourced approval over one harmless isolated target."""
    from domain.workflow_center_lab import WorkflowCenterLabAdapter
    from domain.automation_persistent_lab import PersistentAutomationRuleLabAdapter
    from workflow_center_bridge import WorkflowCenterBridge
    from automation_rule_bridge import AutomationRuleBridge

    temp_root = Path(tempfile.mkdtemp(
        prefix=f"p13-{label}-", dir=Path(os.environ.get("TEMP", tempfile.gettempdir())),
    ))
    local = temp_root / "local-app-data"
    local.mkdir(parents=True)
    session = None
    workflow_adapter = None
    automation = None
    bridge = None
    automation_bridge = None
    run_id = ""
    try:
        session = PersistentSession(local)
        session._p13_processes = []
        session.add_test_app(FIXTURE_EXE, temp_root / "synthetic-apps" / "ApprovalTarget.exe")
        workflow_adapter = WorkflowCenterLabAdapter(
            session.core, manual_run_enabled=True, cross_module_enabled=True,
            automation_source_enabled=True,
        )
        workflow_adapter.bind_workspace_execution(session.execution)
        workspace_id = str(session.fixture["workspace_id"])
        assert workflow_adapter.begin_new()
        workflow_adapter.set_draft_name(f"{label}审批工作流")
        workflow_adapter.set_draft_description("仅用于验证跨来源审批门，不会启动合成应用。")
        assert workflow_adapter.set_draft_steps([{"id": "check", "type": "device_status"}])
        assert workflow_adapter.add_workspace_flow(workspace_id, f"确认 {label} 计划")
        save = workflow_adapter.prepare_save()
        assert save and workflow_adapter.confirm_intent(save), workflow_adapter.status
        workflow_id = str(workflow_adapter.selected_workflow_id)
        enable = workflow_adapter.prepare_enable(workflow_id, 1)
        assert enable and workflow_adapter.confirm_execution(enable), workflow_adapter.status

        automation = PersistentAutomationRuleLabAdapter(
            session.core.tasks, session.core.tasks.store,
            database_path=session.core.isolated_database_path,
            manual_run_enabled=True, schedule_execution_enabled=True,
            workflow_link_enabled=True,
        )
        assert automation.bind_workflow_center_service(workflow_adapter._service)
        bridge = WorkflowCenterBridge(workflow_adapter)
        automation_bridge = AutomationRuleBridge(automation)
        assert automation_bridge.bind_workflow_center(bridge)
        rule_id = _create_link_rule(automation, workflow_id)
        _authorize_rule(automation, rule_id)
        token = automation.prepare_manual_run()
        assert token
        accepted = automation_bridge.confirmManualRun(token)
        if not accepted and automation._manual_unresolved:
            unresolved = automation._manual_unresolved
            pending_intent = unresolved["intent"]
            failed_run_id = unresolved.get("run_id", "")
            _candidates, row, events, activity = automation._read_manual_run_snapshot(
                pending_intent,
            )
            if row is not None and row.get("state") not in {"completed", "failed", "skipped", "cancelled", "missed"}:
                raise AssertionError(
                    "workflow-linked automation did not reach a verified terminal handoff: "
                    f"phase={unresolved.get('phase')} "
                    f"step={unresolved.get('failure_step')} "
                    f"category={unresolved.get('failure_category')} "
                    f"site={unresolved.get('failure_site')} state={row.get('state')}"
                )
            automation._verify_terminal_manual_run(
                pending_intent, failed_run_id, row, events, activity,
            )
        assert accepted, automation.manual_status
        linked = _linked_run(session.core.tasks.store, automation.current_run_id)
        assert len(linked) == 1
        run_id = str(linked[0]["run_id"])
        _wait_for_workflow_bridge(bridge, run_id, expected_state="awaiting_approval")
        assert workflow_adapter.refresh_pending_approval()
        pending = workflow_adapter.pending_approval
        assert pending and pending["run_id"] == run_id
        yield {
            "temp_root": temp_root, "session": session,
            "workflow_adapter": workflow_adapter, "bridge": bridge,
            "automation": automation, "automation_bridge": automation_bridge,
            "workflow_id": workflow_id, "rule_id": rule_id,
            "run_id": run_id, "pending": pending,
        }
    finally:
        if session is not None and workflow_adapter is not None:
            store = session.core.tasks.store
            if run_id:
                try:
                    approval = store.connection.execute(
                        "SELECT target_json FROM workflow_approvals WHERE run_id=? "
                        "ORDER BY requested_at_utc DESC LIMIT 1", (run_id,),
                    ).fetchone()
                    run = workflow_adapter._service.run(run_id)
                    if run and run["state"] in {"queued", "running", "awaiting_approval"}:
                        workflow_adapter._service.cancel(run_id)
                    if approval:
                        target = json.loads(str(approval["target_json"]))
                        child_id = str(target.get("preview_run_id", ""))
                        child = store.workspace_run(child_id) if child_id else None
                        if child and child["state"] in {"awaiting_authorization", "pending"}:
                            from super_brain.automation import WorkspaceService
                            WorkspaceService(session.core.tasks).cancel(child_id)
                except Exception as exc:
                    raise AssertionError(
                        f"isolated approval teardown could not verify safe cancellation: {type(exc).__name__}"
                    ) from exc
        if automation is not None:
            if automation.unresolved:
                assert automation.review_unresolved() or automation.review_schedule_unknown_readonly()
            assert automation.close(), automation.status
        if workflow_adapter is not None:
            if workflow_adapter.unresolved:
                assert workflow_adapter.review_unresolved(), workflow_adapter.status
            assert not workflow_adapter.unresolved
            assert workflow_adapter.close(), workflow_adapter.status
        if session is not None:
            assert session._p13_processes == []
            session.close()
        shutil.rmtree(temp_root, ignore_errors=False)


def _wait_for_workflow_bridge(bridge, run_id, expected_state="completed", timeout=15):
    from PySide6.QtCore import QCoreApplication
    app = QCoreApplication.instance()
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        app.processEvents()
        row = bridge._adapter.store.connection.execute(
            "SELECT state FROM workflow_runs WHERE run_id=?", (str(run_id),),
        ).fetchone()
        if row is not None and str(row["state"]) == expected_state and bridge._worker is None:
            app.processEvents()
            return dict(row)
        if (row is not None and str(row["state"]) in {
                "completed", "failed", "cancelled", "skipped", "needs_review", "unknown",
        } and bridge._worker is None):
            break
        time.sleep(0.01)
    app.processEvents()
    row = bridge._adapter.store.connection.execute(
        "SELECT state FROM workflow_runs WHERE run_id=?", (str(run_id),),
    ).fetchone()
    events = [dict(item) for item in bridge._adapter.store.connection.execute(
        "SELECT state,event_name,details_json FROM workflow_events WHERE run_id=? ORDER BY event_id",
        (str(run_id),),
    ).fetchall()]
    coordination = [dict(item) for item in bridge._adapter.store.connection.execute(
        "SELECT source_kind,source_id,state,priority,queue_order,latest_decision,wait_reason "
        "FROM coordination_jobs ORDER BY queue_order"
    ).fetchall()]
    linked = bridge._automation_adapter.workflow_run_for_automation(
        str(bridge._adapter.store.connection.execute(
            "SELECT source_id FROM workflow_runs WHERE run_id=?", (str(run_id),),
        ).fetchone()[0]),
    ) if bridge._automation_adapter else ""
    raise AssertionError(
        f"workflow bridge did not reach {expected_state}; actual={row['state'] if row else 'missing'}; "
        f"worker={bridge._worker is not None}; queued={bridge._automation_queue}; "
        f"active_run={bridge._active_automation_run_id}; linked_readback={linked}; "
        f"events={events}; coordination={coordination}"
    )


def _remove_owned_target_root_after_exit(root, session, timeout=30):
    """Remove only this test's tree, and only while every launched test PID is gone."""
    deadline = time.monotonic() + timeout
    while True:
        for process_id in getattr(session, "_p13_processes", []):
            facts = session.execution._process_facts(process_id)
            if facts is None or facts.get("active") is not False:
                raise AssertionError("fixed test target is not proven exited; synthetic resources retained")
        try:
            shutil.rmtree(root, ignore_errors=False)
            return
        except PermissionError:
            if time.monotonic() >= deadline:
                raise
            # Windows may briefly retain an image handle after the process exits.
            # Retry only after proving again that no test process is active.
            time.sleep(0.25)


def test_automation_workflow_link_flag_requires_complete_isolated_modes(tmp_path):
    from main import resolve_session_mode
    import inspect

    assert "automation_workflow_link_lab" in inspect.signature(resolve_session_mode).parameters
    required = dict(
        isolated_db=True, plan_lab=False, automation_lab=True, automation_manual_run_lab=True,
        automation_schedule_lab=True, workflow_lab=True, workflow_manual_run_lab=True,
        workspace_user_app_lab=True, persistent_app_workspace_lab=True,
        automation_workflow_link_lab=True,
    )
    assert resolve_session_mode(**required) == "isolated_persistent_app_workspace"
    for key in ("isolated_db", "automation_lab", "automation_manual_run_lab",
                "automation_schedule_lab", "workflow_lab", "workflow_manual_run_lab",
                "workspace_user_app_lab", "persistent_app_workspace_lab"):
        invalid = dict(required)
        invalid[key] = False
        with pytest.raises(ValueError):
            resolve_session_mode(**invalid)

    # The narrow V2 dispatcher must mirror the mode-level permit: a normal
    # manual runner stays local-action-only, while an explicitly licensed
    # runner can carry a workflow action to V1's start_from_automation gate.
    from domain.automation_manual_execution import ManualAutomationRuleService
    from super_brain.storage import LocalStore
    from super_brain.tasking import TaskService

    store = LocalStore(tmp_path / "manual-workflow-gate.sqlite")
    tasks = TaskService(store, sample_interval_seconds=10)
    services = []
    try:
        local_only = ManualAutomationRuleService(store, tasks)
        services.append(local_only)
        assert not local_only.workflow_link_enabled
        assert "start_workflow" not in local_only.dispatchable_actions

        workflow_linked = ManualAutomationRuleService(
            store, tasks, workflow_link_enabled=True,
        )
        services.append(workflow_linked)
        assert workflow_linked.workflow_link_enabled
        assert "start_workflow" in workflow_linked.dispatchable_actions
    finally:
        for service in services:
            service.release_worker_after_shutdown()
        store.close()


def test_manual_automation_creates_one_v1_workflow_and_runs_steps_with_independent_facts(link_lab):
    database, store, tasks, workflows, automation = link_lab
    workflow_id = _create_enabled_workflow(workflows)
    rule_id = _create_link_rule(automation, workflow_id)
    assert not automation.service.get_rule(rule_id)["enabled"]
    assert automation.service.get_rule(rule_id)["authorized_version"] is None
    _authorize_rule(automation, rule_id)
    workflow_adapter, workflow_bridge, automation_bridge = _bind_workflow_consumer(
        database, tasks, automation,
    )
    try:
        token = automation.prepare_manual_run()
        assert token, automation.manual_status
        assert automation.manual_preview["workflow"]["workflowId"] == workflow_id
        accepted = automation_bridge.confirmManualRun(token)
        if not accepted and automation._manual_unresolved:
            pending = automation._manual_unresolved["intent"]
            run_id = automation._manual_unresolved.get("run_id", "")
            candidates, row, events, activity = automation._read_manual_run_snapshot(pending)
            automation._verify_terminal_manual_run(pending, run_id, row, events, activity)
        assert accepted, automation.manual_status

        automation_run_id = automation.current_run_id
        linked = _linked_run(store, automation_run_id)
        assert len(linked) == 1
        run_id = linked[0]["run_id"]
        assert workflow_bridge._automation_run_is_current(run_id)
        _wait_for_workflow_bridge(workflow_bridge, run_id)
        assert len(_linked_run(store, automation_run_id)) == 1

        import sqlite3
        reader = sqlite3.connect(Path(database).resolve().as_uri() + "?mode=ro", uri=True)
        reader.row_factory = sqlite3.Row
        try:
            run = reader.execute("SELECT * FROM workflow_runs WHERE run_id=?", (run_id,)).fetchone()
            steps = reader.execute(
                "SELECT step_id,step_type,state,workflow_version FROM workflow_run_steps "
                "WHERE run_id=? ORDER BY step_order", (run_id,),
            ).fetchall()
            events = reader.execute(
                "SELECT event_name,state FROM workflow_events WHERE run_id=? ORDER BY rowid", (run_id,),
            ).fetchall()
            activity = reader.execute(
                "SELECT COUNT(*) FROM workflow_activities WHERE run_id=?", (run_id,),
            ).fetchone()[0]
            assert run["source_kind"] == "automation"
            assert run["source_id"] == automation_run_id
            assert run["source_rule_id"] == rule_id
            assert run["workflow_version"] == 1 and run["state"] == "completed"
            assert [(row["step_id"], row["step_type"], row["state"], row["workflow_version"])
                    for row in steps] == [
                        ("device", "device_status", "completed", 1),
                        ("summary", "execution_summary", "completed", 1),
                    ]
            assert events and events[0]["event_name"] == "run_created"
            assert activity == 1
            assert reader.execute("SELECT COUNT(*) FROM workspace_runs").fetchone()[0] == 0
        finally:
            reader.close()
    finally:
        if workflow_bridge.runnerBusy:
            _wait_for_workflow_bridge(workflow_bridge, workflow_bridge.currentRunId)
        assert workflow_adapter.close()


def test_automation_source_runner_requires_opt_in_and_rechecks_revocation(link_lab):
    database, store, _tasks, workflows, automation = link_lab
    workflow_id = _create_enabled_workflow(workflows)
    rule_id = _create_link_rule(automation, workflow_id)
    _authorize_rule(automation, rule_id)
    automation._capture_manual_facts(rule_id)
    token = automation.prepare_manual_run()
    assert token, automation.manual_status
    accepted = automation.confirm_manual_run(token)
    if not accepted and automation._manual_unresolved:
        pending = automation._manual_unresolved["intent"]
        run_id = automation._manual_unresolved.get("run_id", "")
        _candidates, row, events, activity = automation._read_manual_run_snapshot(pending)
        automation._verify_terminal_manual_run(pending, run_id, row, events, activity)
    assert accepted, automation.manual_status
    automation_run_id = automation.current_run_id
    run_id = _linked_run(store, automation_run_id)[0]["run_id"]

    from domain.workflow_manual_run import ApprovedWorkflowRunner
    denied = ApprovedWorkflowRunner(database).run_to_checkpoint(run_id)
    assert denied["state"] != "completed"
    rows = store.connection.execute(
        "SELECT state FROM workflow_run_steps WHERE run_id=? ORDER BY step_order", (run_id,),
    ).fetchall()
    assert all(row["state"] != "completed" for row in rows)


def test_disabled_workflow_skill_survives_reassembly_and_blocks_automation_dispatch(link_lab):
    database, store, _tasks, workflows, automation = link_lab
    workflow_id = _create_enabled_workflow(workflows)
    rule_id = _create_link_rule(automation, workflow_id)
    _authorize_rule(automation, rule_id)
    token = automation.prepare_manual_run()
    assert token, automation.manual_status
    from super_brain.skills import WORKFLOW_ENGINE_SKILL
    from domain.workflow_center_lab import WorkflowCenterLabAdapter
    from types import SimpleNamespace

    core = SimpleNamespace(
        tasks=automation.tasks,
        isolated_database_path=Path(database),
        isolated_root=Path(database).resolve().parent,
    )
    reassembled = []
    original_claim_next = automation.service.claim_next

    def claim_then_disable(*, now_epoch=None):
        claimed = original_claim_next(now_epoch=now_epoch)
        if claimed:
            store.set_skill_enabled(WORKFLOW_ENGINE_SKILL.skill_id, False)
            reassembled.append(WorkflowCenterLabAdapter(
                core, manual_run_enabled=True, automation_source_enabled=True,
            ))
        return claimed

    automation.service.claim_next = claim_then_disable
    try:
        # The source run is durably skipped by V1 after the skill is disabled
        # between preview and dispatch. It must be reported as a verified
        # rejection, not as success and not left in UNKNOWN.
        assert not automation.confirm_manual_run(token), automation.manual_status
        if automation.unresolved:
            pending = automation._manual_unresolved["intent"]
            run_id = automation._manual_unresolved["run_id"]
            candidates, row, events, activity = automation._read_manual_run_snapshot(pending)
            assert candidates == [run_id]
            automation._verify_terminal_manual_run(pending, run_id, row, events, activity)
        assert not automation.unresolved
        assert automation.status_code == "skipped"
        source_run_id = automation.current_run_id
        assert source_run_id
        assert reassembled
        assert not bool(store.get_skill(WORKFLOW_ENGINE_SKILL.skill_id)["enabled"])
        before_workflow_runs = store.connection.execute(
            "SELECT COUNT(*) FROM workflow_runs",
        ).fetchone()[0]
        from super_brain.workflow import WorkflowAuthorizationError
        with pytest.raises(WorkflowAuthorizationError, match="已停用"):
            reassembled[0]._service.start_run(
                workflow_id, expected_version=1, user_confirmed=True,
            )
        assert store.connection.execute(
            "SELECT COUNT(*) FROM workflow_runs",
        ).fetchone()[0] == before_workflow_runs
        row = automation.service.run(source_run_id)
        assert row is not None and row["state"] == "skipped"
        events = automation.service.run_events(source_run_id)
        assert any(event["event_name"] == "workflow_target_unavailable" for event in events)
        assert store.connection.execute("SELECT COUNT(*) FROM workflow_runs").fetchone()[0] == 0
        assert store.connection.execute(
            "SELECT COUNT(*) FROM automation_activities WHERE run_id=?", (source_run_id,),
        ).fetchone()[0] == 0
        # Re-read the decisive safety facts from an independently opened SQLite
        # connection, rather than relying only on the active services' objects.
        from super_brain.storage import LocalStore
        reader = LocalStore(database)
        try:
            reader.connection.execute("PRAGMA query_only=ON")
            reader.connection.execute("BEGIN")
            skill = reader.connection.execute(
                "SELECT enabled FROM skills WHERE skill_id=?", (WORKFLOW_ENGINE_SKILL.skill_id,),
            ).fetchone()
            run = reader.connection.execute(
                "SELECT state,failure_reason,action_type_v8 FROM automation_runs WHERE run_id=?",
                (source_run_id,),
            ).fetchone()
            event = reader.connection.execute(
                "SELECT previous_state,state,event_name,details_json FROM automation_run_events "
                "WHERE run_id=? ORDER BY event_id DESC LIMIT 1", (source_run_id,),
            ).fetchone()
            assert skill is not None and bool(skill["enabled"]) is False
            assert run is not None and tuple(run) == ("skipped", "workflow_target_unavailable", "start_workflow")
            assert event is not None
            assert (event["previous_state"], event["state"], event["event_name"]) == (
                "claimed", "skipped", "workflow_target_unavailable",
            )
            assert json.loads(event["details_json"]) == {"reason": "workflow_or_skill_not_authorized"}
            assert reader.connection.execute("SELECT COUNT(*) FROM workflow_runs").fetchone()[0] == 0
            assert reader.connection.execute(
                "SELECT COUNT(*) FROM automation_activities WHERE run_id=?", (source_run_id,),
            ).fetchone()[0] == 0
            reader.connection.rollback()
        finally:
            reader.close()
    finally:
        automation.service.claim_next = original_claim_next
        for adapter in reassembled:
            assert adapter.close()


def test_workflow_version_change_invalidates_automation_rule_binding(link_lab):
    _database, store, _tasks, workflows, automation = link_lab
    workflow_id = _create_enabled_workflow(workflows)
    rule_id = _create_link_rule(automation, workflow_id)
    _authorize_rule(automation, rule_id)
    workflows.set_workflow_enabled(workflow_id, False, 1, user_confirmed=True)
    token = automation.prepare_manual_run()
    assert token == ""
    assert store.connection.execute("SELECT COUNT(*) FROM automation_runs").fetchone()[0] == 0


def test_once_schedule_creates_one_workflow_source_and_is_idempotent(link_lab, monkeypatch):
    database, store, tasks, workflows, automation = link_lab
    workflow_id = _create_enabled_workflow(workflows)
    scheduled_at = (datetime.now() + timedelta(minutes=2)).replace(second=0, microsecond=0)
    rule_id = _create_link_rule(
        automation, workflow_id, trigger="schedule",
        scheduled_at=scheduled_at.strftime("%Y-%m-%dT%H:%M"),
    )
    _authorize_rule(automation, rule_id)
    row = automation.service.get_rule(rule_id)
    from super_brain.automation_rules import _local_epoch
    parsed = datetime.strptime(row["definition"]["trigger"]["local_datetime"], "%Y-%m-%dT%H:%M")
    due_epoch = _local_epoch(parsed)
    assert due_epoch is not None
    # Control V1's event timestamp together with the already controlled
    # scheduler clock; otherwise the test would enqueue a future occurrence
    # while stamping it with an earlier real wall-clock timestamp.
    from datetime import timezone
    import super_brain.automation_rules as automation_rules
    monkeypatch.setattr(
        automation_rules, "_utc_iso",
        lambda epoch=None: datetime.fromtimestamp(
            float(due_epoch + 1 if epoch is None else epoch), timezone.utc,
        ).isoformat(timespec="seconds"),
    )
    result = automation.process_due_for_test(now_epoch=due_epoch + 1,
                                               activation_epoch=due_epoch - 30)
    assert result["status"] in {"workflow_requested", "completed"}, {
        "status": result.get("status"),
        "phase": (automation._schedule_unresolved or {}).get("result", {}).get("phase"),
        "diagnostic": (automation._schedule_unresolved or {}).get("result", {}).get("diagnostic"),
    }
    automation_run_id = result["runId"]
    assert automation_run_id
    linked = _linked_run(store, automation_run_id)
    assert len(linked) == 1 and linked[0]["workflow_id"] == workflow_id
    replay = automation.process_due_for_test(now_epoch=due_epoch + 2,
                                               activation_epoch=due_epoch - 30)
    assert len(_linked_run(store, automation_run_id)) == 1
    assert store.connection.execute(
        "SELECT COUNT(*) FROM automation_runs WHERE rule_id=?", (rule_id,),
    ).fetchone()[0] == 1
    assert replay["status"] != "unknown"
    workflow_adapter, workflow_bridge, _automation_bridge = _bind_workflow_consumer(
        database, tasks, automation,
    )
    try:
        workflow_run_id = automation.workflow_run_for_automation(automation_run_id)
        assert workflow_run_id
        assert workflow_bridge.startAutomationRun(workflow_run_id, live_dispatch=True)
        _wait_for_workflow_bridge(workflow_bridge, workflow_run_id)
        assert store.connection.execute(
            "SELECT state FROM workflow_runs WHERE run_id=?", (workflow_run_id,),
        ).fetchone()["state"] == "completed"
        assert len(_linked_run(store, automation_run_id)) == 1
    finally:
        assert workflow_adapter.close()


@pytest.mark.parametrize("schedule_kind", ["daily", "weekly"])
def test_recurring_schedule_creates_one_bound_workflow_occurrence_and_is_idempotent(
        link_lab, monkeypatch, schedule_kind):
    database, store, tasks, workflows, automation = link_lab
    workflow_id = _create_enabled_workflow(workflows, name=f"{schedule_kind} 隔离工作流")
    due_local = (datetime.now() + timedelta(minutes=2)).replace(second=0, microsecond=0)
    rule_id = _create_link_rule(
        automation, workflow_id, trigger="schedule", schedule_kind=schedule_kind,
        schedule_local_time=due_local.strftime("%H:%M"),
        schedule_weekdays=str(due_local.weekday()),
    )
    _authorize_rule(automation, rule_id)
    row = automation.service.get_rule(rule_id)
    trigger = row["definition"]["trigger"]
    assert trigger["schedule_kind"] == schedule_kind and trigger["timezone"] == "local"
    if schedule_kind == "weekly":
        assert trigger["weekdays"] == [due_local.weekday()]
    from super_brain.automation_rules import _local_epoch
    due_epoch = _local_epoch(due_local)
    assert due_epoch is not None
    from datetime import timezone
    import super_brain.automation_rules as automation_rules
    monkeypatch.setattr(
        automation_rules, "_utc_iso",
        lambda epoch=None: datetime.fromtimestamp(
            float(due_epoch + 1 if epoch is None else epoch), timezone.utc,
        ).isoformat(timespec="seconds"),
    )

    result = automation.process_due_for_test(
        now_epoch=due_epoch + 1, activation_epoch=due_epoch - 30,
    )
    assert result["status"] in {"workflow_requested", "completed"}, result
    automation_run_id = str(result["runId"])
    linked = _linked_run(store, automation_run_id)
    assert len(linked) == 1
    workflow_run_id = str(linked[0]["run_id"])
    assert linked[0]["workflow_id"] == workflow_id
    assert int(linked[0]["workflow_version"]) == 1
    assert linked[0]["state"] == "queued"
    replay = automation.process_due_for_test(
        now_epoch=due_epoch + 2, activation_epoch=due_epoch - 30,
    )
    assert replay["status"] != "unknown"
    assert store.connection.execute(
        "SELECT COUNT(*) FROM automation_runs WHERE rule_id=?", (rule_id,),
    ).fetchone()[0] == 1
    assert store.connection.execute(
        "SELECT COUNT(*) FROM workflow_runs WHERE source_kind='automation' AND source_id=?",
        (automation_run_id,),
    ).fetchone()[0] == 1
    workflow_adapter, workflow_bridge, _automation_bridge = _bind_workflow_consumer(
        database, tasks, automation,
    )
    try:
        assert workflow_bridge.startAutomationRun(workflow_run_id, live_dispatch=True)
        _wait_for_workflow_bridge(workflow_bridge, workflow_run_id)
        readback = workflows.run(workflow_run_id)
        assert readback and readback["state"] == "completed"
        assert len(_linked_run(store, automation_run_id)) == 1
    finally:
        assert workflow_adapter.close()

def test_schedule_workflow_commit_response_loss_stays_unknown_until_readonly_cancel_review(link_lab, monkeypatch):
    database, store, tasks, workflows, automation = link_lab
    workflow_id = _create_enabled_workflow(workflows)
    scheduled_at = (datetime.now() + timedelta(minutes=2)).replace(second=0, microsecond=0)
    rule_id = _create_link_rule(
        automation, workflow_id, trigger="schedule",
        scheduled_at=scheduled_at.strftime("%Y-%m-%dT%H:%M"),
    )
    _authorize_rule(automation, rule_id)
    row = automation.service.get_rule(rule_id)
    from super_brain.automation_rules import _local_epoch
    parsed = datetime.strptime(row["definition"]["trigger"]["local_datetime"], "%Y-%m-%dT%H:%M")
    due_epoch = _local_epoch(parsed)
    assert due_epoch is not None
    from datetime import timezone
    import super_brain.automation_rules as automation_rules
    monkeypatch.setattr(
        automation_rules, "_utc_iso",
        lambda epoch=None: datetime.fromtimestamp(
            float(due_epoch + 1 if epoch is None else epoch), timezone.utc,
        ).isoformat(timespec="seconds"),
    )

    from super_brain.workflow import WorkflowService
    original = WorkflowService.start_from_automation

    def commit_then_lose_response(service, *, rule_run_id):
        original(service, rule_run_id=rule_run_id)
        raise RuntimeError("injected committed workflow response loss")

    monkeypatch.setattr(WorkflowService, "start_from_automation", commit_then_lose_response)
    result = automation.process_due_for_test(
        now_epoch=due_epoch + 1, activation_epoch=due_epoch - 30,
    )
    assert result["status"] == "unknown", result
    automation_run_id = result["runId"]
    assert automation_run_id and automation.unresolved
    linked = _linked_run(store, automation_run_id)
    assert len(linked) == 1 and linked[0]["state"] == "queued"
    workflow_run_id = linked[0]["run_id"]
    assert store.connection.execute(
        "SELECT COUNT(*) FROM workflow_activities WHERE run_id=?", (workflow_run_id,),
    ).fetchone()[0] == 0
    assert store.connection.execute(
        "SELECT COUNT(*) FROM workflow_run_steps WHERE run_id=? AND state!='pending'", (workflow_run_id,),
    ).fetchone()[0] == 0
    assert store.connection.execute(
        "SELECT COUNT(*) FROM automation_runs WHERE rule_id=?", (rule_id,),
    ).fetchone()[0] == 1
    assert not automation.review_schedule_unknown_readonly()
    assert automation.unresolved

    monkeypatch.setattr(WorkflowService, "start_from_automation", original)
    assert WorkflowService(store, tasks).cancel(workflow_run_id) == "cancelled"
    assert automation.review_schedule_unknown_readonly()
    assert not automation.unresolved
    assert store.connection.execute(
        "SELECT state FROM workflow_runs WHERE run_id=?", (workflow_run_id,),
    ).fetchone()["state"] == "cancelled"
    assert store.connection.execute(
        "SELECT COUNT(*) FROM workflow_activities WHERE run_id=?", (workflow_run_id,),
    ).fetchone()[0] == 0
    assert len(_linked_run(store, automation_run_id)) == 1
    assert store.connection.execute(
        "SELECT COUNT(*) FROM automation_runs WHERE rule_id=?", (rule_id,),
    ).fetchone()[0] == 1


def test_automation_triggered_workspace_workflow_waits_for_approval_before_launch():
    from domain.workflow_center_lab import WorkflowCenterLabAdapter
    from domain.automation_persistent_lab import PersistentAutomationRuleLabAdapter
    from domain.workflow_manual_run import ApprovedWorkflowRunner
    from super_brain.workflow import WorkflowService
    from super_brain.models import Sample
    from super_brain.worker_lock import WorkerFileLock

    root = REPOSITORY_ROOT / "v2" / "tools" / "evidence"
    root.mkdir(parents=True, exist_ok=True)
    temporary = Path(tempfile.mkdtemp(prefix="p13-", dir=root))
    local = temporary / "local-app-data"
    local.mkdir(parents=True)
    database = local / "ZhangdengV2-Lab" / "product-realuse04" / "workspace.sqlite3"
    assert len(str(WorkerFileLock(database).path)) < 260
    session = None
    workflows_adapter = None
    automation = None
    try:
        session = PersistentSession(local)
        session._p13_processes = []
        # Resource admission is exercised through V1 CoordinationService. Give
        # this isolated test database two fresh, explicitly synthetic normal
        # samples so the real admission contract can be tested deterministically.
        sample_now = datetime.now(timezone.utc).replace(microsecond=0)
        for seconds_ago in (2, 1):
            collected = sample_now - timedelta(seconds=seconds_ago)
            session.core.tasks.store.record_sample(Sample(
                collected_at=collected, monotonic_seconds=time.monotonic() - seconds_ago,
                cpu_name="synthetic-test-resource", cpu_percent=1.0,
                cpu_frequency_ghz=2.5, memory_total_bytes=1024,
                memory_percent=1.0, power_state="plugged_in",
            ))
        assert hashlib.sha256(FIXTURE_EXE.read_bytes()).hexdigest() == FIXTURE_SHA256
        session.add_test_app(
            FIXTURE_EXE, temporary / "synthetic-apps" / "HarmlessWorkflowTarget.exe",
        )
        workflows_adapter = WorkflowCenterLabAdapter(
            session.core, manual_run_enabled=True, cross_module_enabled=True,
            automation_source_enabled=True,
        )
        workflows_adapter.bind_workspace_execution(session.execution)
        workspace_id = str(session.fixture["workspace_id"])
        assert workflows_adapter.begin_new()
        workflows_adapter.set_draft_name("自动化人工审批工作流")
        workflows_adapter.set_draft_description("规则触发后仅等待人工审批，再走既有工作空间执行门。")
        assert workflows_adapter.set_draft_steps([
            {"id": "check", "type": "device_status"},
        ])
        assert workflows_adapter.add_workspace_flow(workspace_id, "确认后启动已登记的合成目标")
        save = workflows_adapter.prepare_save()
        assert save and workflows_adapter.confirm_intent(save), workflows_adapter.status
        workflow_id = workflows_adapter.selected_workflow_id
        enable = workflows_adapter.prepare_enable(workflow_id, 1)
        assert enable and workflows_adapter.confirm_execution(enable)

        automation = PersistentAutomationRuleLabAdapter(
            session.core.tasks, session.core.tasks.store,
            database_path=session.core.isolated_database_path,
            manual_run_enabled=True, schedule_execution_enabled=True,
            workflow_link_enabled=True,
        )
        assert automation.bind_workflow_center_service(workflows_adapter._service)
        from workflow_center_bridge import WorkflowCenterBridge
        from automation_rule_bridge import AutomationRuleBridge
        workflow_bridge = WorkflowCenterBridge(workflows_adapter)
        automation_bridge = AutomationRuleBridge(automation)
        assert automation_bridge.bind_workflow_center(workflow_bridge)
        rule_id = _create_link_rule(automation, workflow_id)
        _authorize_rule(automation, rule_id)
        preview = automation.prepare_manual_run()
        assert preview, automation.manual_status
        accepted = automation_bridge.confirmManualRun(preview)
        if not accepted and automation._manual_unresolved:
            pending_record = automation._manual_unresolved
            pending = pending_record["intent"]
            run_id = pending_record.get("run_id", "")
            _candidates, row, events, activity = automation._read_manual_run_snapshot(pending)
            try:
                automation._verify_terminal_manual_run(pending, run_id, row, events, activity)
            except Exception as exc:
                queue = row.get("coordination_job") if row else None
                pytest.fail(
                    "manual workflow request did not reach a verified terminal state: "
                    f"phase={pending_record.get('phase')!r}; "
                    f"failure_category={pending_record.get('failure_category')!r}; "
                    f"failure_step={pending_record.get('failure_step')!r}; "
                    f"failure_site={pending_record.get('failure_site')!r}; "
                    f"exception={type(exc).__name__}; "
                    f"run_state={row.get('state') if row else None!r}; "
                    f"queue_state={queue.get('state') if queue else None!r}; "
                    f"wait_reason={queue.get('wait_reason') if queue else None!r}; "
                    f"latest_decision={queue.get('latest_decision') if queue else None!r}; "
                    f"manual_status={automation.manual_status!r}"
                )
        assert accepted, automation.manual_status
        automation_run_id = automation.current_run_id
        linked = _linked_run(session.core.tasks.store, automation_run_id)
        assert len(linked) == 1
        run_id = linked[0]["run_id"]
        assert workflow_bridge._automation_run_is_current(run_id)
        _wait_for_workflow_bridge(workflow_bridge, run_id, expected_state="awaiting_approval")
        rows = session.core.tasks.store.workspace_runs(workspace_id, limit=10)
        # V1's approval checkpoint persists a real preview record and a
        # workspace.launch task in awaiting_authorization state. It must not
        # submit a launch request or create a child execution task.
        assert len(rows) == 1
        approval_preview = dict(rows[0])
        assert approval_preview["state"] == "awaiting_authorization"
        preview_items = session.core.tasks.store.workspace_run_items(approval_preview["run_id"])
        assert len(preview_items) == 1
        assert preview_items[0]["state"] == "ready"
        assert preview_items[0]["request_submitted"] is None
        assert preview_items[0]["process_confirmed_running"] is None
        preview_task = session.core.tasks.store.get_task(approval_preview["task_id"])
        assert preview_task and preview_task["status"] == "awaiting_authorization"
        assert session._p13_processes == []
        assert workflows_adapter.refresh_pending_approval()
        pending = workflows_adapter.pending_approval
        assert pending and pending["run_id"] == run_id
        assert workflow_bridge.decideApproval(
            pending["approval_id"], run_id, pending["plan_version"], True,
        ), workflows_adapter.pending_approval_status
        _wait_for_workflow_bridge(workflow_bridge, run_id)
        launch_records = [dict(row) for row in
                          session.core.tasks.store.workspace_runs(workspace_id, limit=10)]
        assert len(launch_records) == 2
        assert sorted(row["state"] for row in launch_records) == ["cancelled", "completed"]
        assert len(_linked_run(session.core.tasks.store, automation_run_id)) == 1
        launch_row = next(row for row in launch_records if row["state"] == "completed")
        launched_processes = []
        for item in session.core.tasks.store.workspace_run_items(str(launch_row["run_id"])):
            task = session.core.tasks.store.get_task(str(item["child_task_id"]))
            result = json.loads(str(task["result_json"])) if task and task["result_json"] else {}
            if result.get("process_id"):
                process_id = int(result["process_id"])
                session._p13_processes.append(process_id)
                launched_processes.append(process_id)
                assert result.get("launch_request") == "submitted"
                assert result.get("process_confirmed_running") is True
                process_facts = session.execution._process_facts(process_id)
                assert process_facts and process_facts.get("active") is True
                expected_image = os.path.normcase(os.path.normpath(str(task["target_path"])))
                actual_image = os.path.normcase(os.path.normpath(str(process_facts.get("image_path") or "")))
                assert actual_image == expected_image
        assert len(launched_processes) == 1
    finally:
        if automation is not None:
            if automation.pending_token:
                automation.cancel_intent(automation.pending_token)
            if automation.manual_pending_token:
                automation.cancel_manual_run(automation.manual_pending_token)
            if automation.dirty:
                automation.cancel_draft()
            if automation.unresolved:
                assert automation.review_unresolved() or automation.review_schedule_unknown_readonly()
            active = automation._manual_active_rows()
            if active:
                assert all(row["state"] == "queued" for row in active), active
                assert len(active) == 1, active
                queued_rule_id = str(active[0]["rule_id"])
                assert automation.select_rule(queued_rule_id)
                revoke = automation.prepare_rule_toggle(queued_rule_id, False)
                assert revoke and automation.confirm_intent(revoke), automation.manual_status
                assert automation._manual_active_rows() == []
            assert automation.close(), (
                f"close rejected: status={automation.status!r}; "
                f"manual_status={automation.manual_status!r}; "
                f"schedule_status={automation.schedule_status!r}; "
                f"current_run_id={automation.current_run_id!r}; "
                f"active_runs={automation._manual_active_rows()!r}"
            )
        if workflows_adapter is not None:
            if workflows_adapter._pending:
                workflows_adapter.cancel_intent(workflows_adapter._pending["token"])
            if workflows_adapter._execution_pending:
                workflows_adapter.cancel_execution_intent(workflows_adapter._execution_pending["token"])
            assert not workflows_adapter.unresolved
            assert workflows_adapter.close()
        if session is not None:
            # Harvest any V1-created process identity even if an assertion
            # above failed after the launch committed but before history parsing.
            try:
                workspace_id = str(session.fixture["workspace_id"])
                for record in session.core.tasks.store.workspace_runs(limit=20):
                    if str(record["workspace_id"]) != workspace_id:
                        continue
                    for item in session.core.tasks.store.workspace_run_items(str(record["run_id"])):
                        child_task_id = item["child_task_id"]
                        task = session.core.tasks.store.get_task(str(child_task_id)) if child_task_id else None
                        result = json.loads(str(task["result_json"])) if task and task["result_json"] else {}
                        if result.get("process_id"):
                            process_id = int(result["process_id"])
                            if process_id not in session._p13_processes:
                                session._p13_processes.append(process_id)
            except Exception as exc:
                # If a process identity cannot be read, retain the isolated
                # tree instead of risking deletion while a target is active.
                raise AssertionError(
                    f"unable to read back test process identities ({type(exc).__name__}: {exc}); "
                    "synthetic resources retained"
                ) from exc
            for process_id in getattr(session, "_p13_processes", []):
                deadline = time.monotonic() + 15
                while time.monotonic() < deadline:
                    facts = session.execution._process_facts(process_id)
                    if facts is not None and facts.get("active") is False:
                        break
                    time.sleep(0.1)
                else:
                    raise AssertionError("fixed harmless workflow target is still active; isolated resources retained")
            session.close()
        _remove_owned_target_root_after_exit(temporary, session)


def test_automation_qml_exposes_only_bound_authorized_workflow_choices(link_lab):
    from automation_rule_bridge import AutomationRuleBridge
    from PySide6.QtCore import QCoreApplication, QObject, QUrl
    from PySide6.QtQml import QQmlComponent, QQmlEngine
    from PySide6.QtQuick import QQuickWindow
    from PySide6.QtGui import QGuiApplication

    _database, _store, _tasks, workflows, adapter = link_lab
    workflow_id = _create_enabled_workflow(workflows)
    assert adapter.bind_workflow_center_service(workflows)
    bridge = AutomationRuleBridge(adapter)
    bridge.refreshRules()
    app = QGuiApplication.instance()
    engine = QQmlEngine()
    engine.rootContext().setContextProperty("automationRules", bridge)
    engine.addImportPath(str(APP_ROOT / "qml"))
    component = QQmlComponent(engine)
    component.loadUrl(QUrl.fromLocalFile(str(APP_ROOT / "qml" / "pages" / "AutomationPage.qml")))
    root = component.create()
    assert root is not None, "AutomationPage did not load: " + " | ".join(
        error.toString() for error in component.errors()
    )
    root.setWidth(900)
    root.setHeight(650)
    window = QQuickWindow()
    window.resize(900, 650)
    root.setParentItem(window.contentItem())
    window.show()
    QCoreApplication.processEvents()
    try:
        root.selectSection("editor")
        QCoreApplication.processEvents()
        names = {item.objectName() for item in root.findChildren(QObject)}
        assert "automationWorkflowBinding" in names
        assert bridge.workflowOptions and bridge.workflowOptions[0]["workflowId"] == workflow_id
    finally:
        window.close()
        engine.deleteLater()
        QCoreApplication.processEvents()


def test_restart_requires_durable_readonly_verification_before_automation_workflow_resume(link_lab):
    database, store, tasks, workflows, automation = link_lab
    workflow_id = _create_enabled_workflow(workflows, name="重启恢复的隔离工作流")
    rule_id = _create_link_rule(automation, workflow_id)
    _authorize_rule(automation, rule_id)
    automation._capture_manual_facts(rule_id)
    token = automation.prepare_manual_run()
    assert token and automation.confirm_manual_run(token), automation.manual_status
    automation_run_id = automation.current_run_id
    linked = _linked_run(store, automation_run_id)
    assert len(linked) == 1 and linked[0]["state"] == "queued"
    workflow_run_id = str(linked[0]["run_id"])

    # Reconstruct the V2 adapter and bridge over the same isolated database.
    # Recovery must be discoverable from V1 facts but must not start by itself.
    workflow_adapter, workflow_bridge, _automation_bridge = _bind_workflow_consumer(
        database, tasks, automation,
    )
    try:
        candidates = workflow_bridge.automationRecoveryCandidates
        assert len(candidates) == 1
        assert candidates[0]["run_id"] == workflow_run_id
        assert candidates[0]["recovery_kind"] == "queued_request"
        assert workflow_bridge._worker is None
        assert store.connection.execute(
            "SELECT state FROM workflow_runs WHERE run_id=?", (workflow_run_id,),
        ).fetchone()["state"] == "queued"

        # An old queued link cannot be dispatched again by a replayed bridge
        # callback; only the explicit read-only recovery action may resume it.
        assert not workflow_bridge.startAutomationRun(workflow_run_id)
        assert workflow_bridge._worker is None

        assert workflow_bridge.recoverAutomationRun(workflow_run_id)
        _wait_for_workflow_bridge(workflow_bridge, workflow_run_id, expected_state="completed")
        assert store.connection.execute(
            "SELECT COUNT(*) FROM workflow_runs WHERE source_kind='automation' AND source_id=?",
            (automation_run_id,),
        ).fetchone()[0] == 1
        assert store.connection.execute(
            "SELECT COUNT(*) FROM workflow_activities WHERE run_id=?", (workflow_run_id,),
        ).fetchone()[0] == 1
        assert workflow_bridge.automationRecoveryCandidates == []
    finally:
        assert workflow_adapter.close()


def test_automation_workflow_notification_and_record_event_are_real_local_activities(link_lab):
    database, store, tasks, workflows, automation = link_lab
    definition = {
        "on_failure": "stop",
        "steps": [
            {"id": "device", "type": "device_status"},
            {"id": "notify", "type": "notification", "title": "合成提醒", "message": "本地提醒内容"},
            {"id": "event", "type": "record_event", "title": "合成事件", "note": "本地事件内容"},
            {"id": "summary", "type": "execution_summary"},
        ],
    }
    workflow_id = _create_enabled_workflow(workflows, name="本地活动步骤工作流", definition=definition)
    rule_id = _create_link_rule(automation, workflow_id)
    _authorize_rule(automation, rule_id)
    workflow_adapter, workflow_bridge, automation_bridge = _bind_workflow_consumer(
        database, tasks, automation,
    )
    try:
        token = automation.prepare_manual_run()
        assert token and automation.manual_preview["workflow"]["workflowId"] == workflow_id
        accepted = automation_bridge.confirmManualRun(token)
        if not accepted and automation._manual_unresolved:
            pending = automation._manual_unresolved["intent"]
            run_id = automation._manual_unresolved.get("run_id", "")
            _candidates, row, events, activity = automation._read_manual_run_snapshot(pending)
            automation._verify_terminal_manual_run(pending, run_id, row, events, activity)
        assert accepted, automation.manual_status
        automation_run_id = automation.current_run_id
        linked = _linked_run(store, automation_run_id)
        assert len(linked) == 1
        run_id = str(linked[0]["run_id"])
        _wait_for_workflow_bridge(workflow_bridge, run_id)

        import sqlite3
        reader = sqlite3.connect(Path(database).resolve().as_uri() + "?mode=ro", uri=True)
        reader.row_factory = sqlite3.Row
        try:
            run = reader.execute(
                "SELECT state,source_kind,source_id FROM workflow_runs WHERE run_id=?", (run_id,),
            ).fetchone()
            assert dict(run) == {"state": "completed", "source_kind": "automation", "source_id": automation_run_id}
            steps = reader.execute(
                "SELECT step_id,step_type,state,workflow_version FROM workflow_run_steps "
                "WHERE run_id=? ORDER BY step_order", (run_id,),
            ).fetchall()
            assert [(row["step_id"], row["step_type"], row["state"], row["workflow_version"])
                    for row in steps] == [
                ("device", "device_status", "completed", 1),
                ("notify", "notification", "completed", 1),
                ("event", "record_event", "completed", 1),
                ("summary", "execution_summary", "completed", 1),
            ]
            activities = reader.execute(
                "SELECT step_id,activity_type,title,content FROM workflow_activities "
                "WHERE run_id=? ORDER BY activity_id", (run_id,),
            ).fetchall()
            assert [tuple(row) for row in activities] == [
                ("notify", "notification", "合成提醒", "本地提醒内容"),
                ("event", "record_event", "合成事件", "本地事件内容"),
                ("summary", "summary", "工作流执行摘要", "已完成 3 步；失败 0 步；共 4 步。"),
            ]
            assert reader.execute("SELECT COUNT(*) FROM workspace_runs").fetchone()[0] == 0
        finally:
            reader.close()
    finally:
        assert workflow_adapter.close()


def test_restart_rehydrates_pending_automation_approval_and_revocation_blocks_decision():
    from domain.workflow_center_lab import WorkflowCenterLabAdapter
    from domain.automation_persistent_lab import PersistentAutomationRuleLabAdapter
    from super_brain.workflow import WorkflowService
    from super_brain.models import Sample
    from super_brain.worker_lock import WorkerFileLock

    root = REPOSITORY_ROOT / "v2" / "tools" / "evidence"
    root.mkdir(parents=True, exist_ok=True)
    temporary = Path(tempfile.mkdtemp(prefix="p13-approval-restart-", dir=root))
    local = temporary / "local-app-data"
    local.mkdir(parents=True)
    database = local / "ZhangdengV2-Lab" / "product-realuse04" / "workspace.sqlite3"
    assert len(str(WorkerFileLock(database).path)) < 260
    session = None
    workflows_adapter = None
    restarted_adapter = None
    automation = None
    workflow_bridges = []
    try:
        session = PersistentSession(local)
        session._p13_processes = []
        sample_now = datetime.now(timezone.utc).replace(microsecond=0)
        for seconds_ago in (2, 1):
            collected = sample_now - timedelta(seconds=seconds_ago)
            session.core.tasks.store.record_sample(Sample(
                collected_at=collected, monotonic_seconds=time.monotonic() - seconds_ago,
                cpu_name="synthetic-approval-restart", cpu_percent=1.0,
                cpu_frequency_ghz=2.5, memory_total_bytes=1024,
                memory_percent=1.0, power_state="plugged_in",
            ))
        session.add_test_app(FIXTURE_EXE, temporary / "synthetic-apps" / "ApprovalTarget.exe")
        workflows_adapter = WorkflowCenterLabAdapter(
            session.core, manual_run_enabled=True, cross_module_enabled=True,
            automation_source_enabled=True,
        )
        workflows_adapter.bind_workspace_execution(session.execution)
        workspace_id = str(session.fixture["workspace_id"])
        assert workflows_adapter.begin_new()
        workflows_adapter.set_draft_name("重启后待审批工作流")
        workflows_adapter.set_draft_description("合成目标只进入待审批状态。")
        assert workflows_adapter.set_draft_steps([{"id": "check", "type": "device_status"}])
        assert workflows_adapter.add_workspace_flow(workspace_id, "重启恢复审批身份")
        save = workflows_adapter.prepare_save()
        assert save and workflows_adapter.confirm_intent(save), workflows_adapter.status
        workflow_id = workflows_adapter.selected_workflow_id
        enable = workflows_adapter.prepare_enable(workflow_id, 1)
        assert enable and workflows_adapter.confirm_execution(enable)

        automation = PersistentAutomationRuleLabAdapter(
            session.core.tasks, session.core.tasks.store,
            database_path=session.core.isolated_database_path,
            manual_run_enabled=True, schedule_execution_enabled=True,
            workflow_link_enabled=True,
        )
        assert automation.bind_workflow_center_service(workflows_adapter._service)
        from workflow_center_bridge import WorkflowCenterBridge
        from automation_rule_bridge import AutomationRuleBridge
        first_bridge = WorkflowCenterBridge(workflows_adapter)
        workflow_bridges.append(first_bridge)
        automation_bridge = AutomationRuleBridge(automation)
        assert automation_bridge.bind_workflow_center(first_bridge)
        rule_id = _create_link_rule(automation, workflow_id)
        _authorize_rule(automation, rule_id)
        token = automation.prepare_manual_run()
        assert token
        accepted = automation_bridge.confirmManualRun(token)
        if not accepted and automation._manual_unresolved:
            pending_intent = automation._manual_unresolved["intent"]
            failed_run_id = automation._manual_unresolved.get("run_id", "")
            _candidates, row, events, activity = automation._read_manual_run_snapshot(pending_intent)
            automation._verify_terminal_manual_run(pending_intent, failed_run_id, row, events, activity)
        assert accepted, automation.manual_status
        automation_run_id = automation.current_run_id
        linked = _linked_run(session.core.tasks.store, automation_run_id)
        assert len(linked) == 1
        run_id = str(linked[0]["run_id"])
        _wait_for_workflow_bridge(first_bridge, run_id, expected_state="awaiting_approval")
        assert session.core.tasks.store.connection.execute(
            "SELECT COUNT(*) FROM workspace_runs",
        ).fetchone()[0] == 1

        # Rebuild the V2 adapter and bridge over the same persisted SQLite facts.
        restarted_adapter = WorkflowCenterLabAdapter(
            session.core, manual_run_enabled=True, cross_module_enabled=True,
            automation_source_enabled=True,
        )
        restarted_adapter.bind_workspace_execution(session.execution)
        assert automation.bind_workflow_center_service(restarted_adapter._service)
        restarted_bridge = WorkflowCenterBridge(restarted_adapter)
        workflow_bridges.append(restarted_bridge)
        restarted_automation_bridge = AutomationRuleBridge(automation)
        assert restarted_automation_bridge.bind_workflow_center(restarted_bridge)
        pending = restarted_bridge.pendingApproval
        assert pending and pending["run_id"] == run_id
        assert pending["approval_id"]
        assert session.core.tasks.store.connection.execute(
            "SELECT status FROM workflow_approvals WHERE approval_id=?", (pending["approval_id"],),
        ).fetchone()["status"] == "pending"

        assert automation.select_rule(rule_id)
        revoke = automation.prepare_rule_toggle(rule_id, False)
        assert revoke and automation.confirm_intent(revoke), automation.manual_status
        assert not restarted_bridge.refreshApprovals()
        assert restarted_bridge.pendingApproval is None
        assert not restarted_bridge.decideApproval(
            pending["approval_id"], run_id, pending["plan_version"], True,
        )
        assert session._p13_processes == []

        # Clean the persisted approval and its exact unstarted workspace preview through V1.
        approval_row = session.core.tasks.store.connection.execute(
            "SELECT target_json FROM workflow_approvals WHERE approval_id=?", (pending["approval_id"],),
        ).fetchone()
        approval_target = json.loads(str(approval_row["target_json"]))
        assert restarted_adapter._service.cancel(run_id) == "cancelled"
        from super_brain.automation import WorkspaceService
        WorkspaceService(session.core.tasks).cancel(str(approval_target["preview_run_id"]))
        assert session.core.tasks.store.workspace_run(
            str(approval_target["preview_run_id"]),
        )["state"] == "cancelled"
        assert session.core.tasks.store.connection.execute(
            "SELECT status FROM workflow_approvals WHERE approval_id=?", (pending["approval_id"],),
        ).fetchone()["status"] == "cancelled"
    finally:
        if automation is not None:
            if automation.unresolved:
                assert automation.review_unresolved() or automation.review_schedule_unknown_readonly()
            assert automation.close(), automation.status
        for adapter in (restarted_adapter, workflows_adapter):
            if adapter is not None:
                assert not adapter.unresolved
                assert adapter.close()
        if session is not None:
            assert session._p13_processes == []
            session.close()
        shutil.rmtree(temporary, ignore_errors=False)


def test_device_event_mixed_local_activity_and_workspace_request_are_reported_per_run(link_lab):
    _database, store, tasks, _workflows, automation = link_lab
    from super_brain.automation import WorkspaceService
    from super_brain.models import Sample
    from super_brain.rules import RuleTransition

    workspace_id = WorkspaceService(tasks).create_workspace("事件待确认目标", "空的合成工作空间", [])
    notification_rule = _create_device_event_rule(automation, "notification")
    workspace_rule = _create_device_event_rule(
        automation, "workspace_confirmation", workspace_id=workspace_id,
    )
    now = datetime.now(timezone.utc).replace(microsecond=0)
    previous = Sample(
        collected_at=now - timedelta(seconds=1), monotonic_seconds=1.0,
        cpu_name="synthetic-device-event", power_state="plugged_in",
    )
    sample = Sample(
        collected_at=now, monotonic_seconds=2.0,
        cpu_name="synthetic-device-event", power_state="unplugged",
    )

    result = _submit_device_observation(automation, previous, sample, RuleTransition())
    assert result["status"] == "partial", result
    runs = store.connection.execute(
        "SELECT run_id,rule_id,rule_version,trigger_kind,state FROM automation_runs "
        "WHERE rule_id IN (?,?) ORDER BY rowid", (notification_rule, workspace_rule),
    ).fetchall()
    assert len(runs) == 2
    assert {(row["rule_id"], row["state"]) for row in runs} == {
        (notification_rule, "completed"), (workspace_rule, "awaiting_confirmation"),
    }
    assert all(int(row["rule_version"]) == 1 and row["trigger_kind"] == "device_event" for row in runs)
    run_ids = [str(row["run_id"]) for row in runs]
    activities = {
        row["run_id"]: dict(row) for row in store.connection.execute(
            "SELECT run_id,activity_type,title,payload_json FROM automation_activities "
            "WHERE run_id IN (?,?)", tuple(run_ids),
        ).fetchall()
    }
    assert len(activities) == 2
    # V1 intentionally groups device-event notifications into one local
    # record activity. The original rule identity remains in the run row;
    # grouped content is not emitted as a desktop/system notification.
    grouped = next(item for item in activities.values() if item["title"] == "设备提醒已归并")
    assert grouped["activity_type"] == "record_event"
    assert json.loads(grouped["payload_json"]) == {
        "alert_grouped": True, "event_type": "power_changed",
    }
    assert sum(item["activity_type"] == "workspace_confirmation" for item in activities.values()) == 1
    assert store.connection.execute("SELECT COUNT(*) FROM workspace_runs").fetchone()[0] == 0

    before = (
        store.connection.execute("SELECT COUNT(*) FROM automation_runs").fetchone()[0],
        store.connection.execute("SELECT COUNT(*) FROM automation_activities").fetchone()[0],
    )
    repeated = _submit_device_observation(automation, previous, sample, RuleTransition())
    assert repeated["status"] == "waiting_resource"
    assert (
        store.connection.execute("SELECT COUNT(*) FROM automation_runs").fetchone()[0],
        store.connection.execute("SELECT COUNT(*) FROM automation_activities").fetchone()[0],
    ) == before

    request = next(row for row in runs if row["state"] == "awaiting_confirmation")
    assert automation.decline_workspace_confirmation(str(request["run_id"]))
    assert automation.service.run(str(request["run_id"]))["state"] == "cancelled"
    assert store.connection.execute("SELECT COUNT(*) FROM workspace_runs").fetchone()[0] == 0


def test_device_event_revocation_at_dispatch_is_durably_skipped_without_unknown(link_lab, monkeypatch):
    _database, store, tasks, _workflows, automation = link_lab
    from super_brain.automation_rules import AutomationRuleService
    from super_brain.models import Sample
    from super_brain.rules import RuleTransition

    rule_id = _create_device_event_rule(automation, "record_event")
    original = AutomationRuleService.begin_action
    mutations = []

    def revoke_after_v1_claim(service, run_id, *args, **kwargs):
        claimed = original(service, run_id, *args, **kwargs)
        if claimed and claimed.get("trigger_kind") == "device_event":
            service.store.connection.execute(
                "UPDATE automation_rules SET enabled=0,authorized_version=NULL WHERE rule_id=?",
                (rule_id,),
            )
            service.store.connection.commit()
            mutations.append(str(run_id))
        return claimed

    monkeypatch.setattr(AutomationRuleService, "begin_action", revoke_after_v1_claim)
    now = datetime.now(timezone.utc).replace(microsecond=0)
    previous = Sample(collected_at=now - timedelta(seconds=1), monotonic_seconds=1.0,
                      cpu_name="synthetic-device-event", power_state="plugged_in")
    sample = Sample(collected_at=now, monotonic_seconds=2.0,
                    cpu_name="synthetic-device-event", power_state="unplugged")
    result = _submit_device_observation(automation, previous, sample, RuleTransition())

    assert len(mutations) == 1
    run_id = mutations[0]
    assert result["status"] == "skipped", result
    run = automation.service.run(run_id)
    assert run is not None and run["state"] == "skipped"
    assert run.get("activity") is None
    assert not automation.unresolved
    assert automation.prepare_close()


@pytest.mark.parametrize("event_type", ["severe_anomaly_started", "severe_anomaly_ended"])
def test_device_event_routes_verified_v1_anomaly_start_and_end(link_lab, event_type):
    _database, store, _tasks, _workflows, automation = link_lab
    from datetime import timedelta
    from super_brain.config import MonitorConfig
    from super_brain.models import Sample
    from super_brain.rules import CpuThrottlingRule, RuleTransition

    rule_id = _create_device_event_rule(
        automation, "record_event", event_type=event_type,
    )
    # Match the actual persisted V1 AutomationRuleService defaults exactly:
    # 10-second samples across its full 60-second observation window.
    monitor_rule = CpuThrottlingRule(MonitorConfig(
        sample_interval_seconds=10, observation_window_seconds=60,
        max_frequency_ghz=0.60, min_average_cpu_percent=10.0,
    ))
    event_offset = 60 if event_type == "severe_anomaly_started" else 70
    started_at = (
        datetime.now(timezone.utc).replace(microsecond=0)
        - timedelta(seconds=event_offset)
    )
    samples = [
        Sample(
            collected_at=started_at + timedelta(seconds=offset),
            monotonic_seconds=100.0 + offset, cpu_name="synthetic-cpu",
            cpu_percent=10.0,
            cpu_frequency_ghz=0.5,
            power_state="plugged_in",
        )
        for offset in range(0, 61, 10)
    ]
    first = monitor_rule.ingest(samples[0])
    assert first.started is None and first.ended_at is None
    start_transition = RuleTransition()
    for sample in samples[1:7]:
        start_transition = monitor_rule.ingest(sample)
    assert start_transition.started is not None
    if event_type == "severe_anomaly_ended":
        end_transition = monitor_rule.ingest(Sample(
            collected_at=samples[-1].collected_at + timedelta(seconds=10),
            monotonic_seconds=samples[-1].monotonic_seconds + 10,
            cpu_name="synthetic-cpu", cpu_percent=0.0, cpu_frequency_ghz=0.5,
            power_state="unplugged",
        ))
        assert end_transition.ended_at is not None
        assert end_transition.end_reason == "power_unplugged"
    if event_type == "severe_anomaly_started":
        previous, sample, transition = samples[5], samples[6], start_transition
    else:
        previous = samples[6]
        sample = Sample(
            collected_at=samples[-1].collected_at + timedelta(seconds=10),
            monotonic_seconds=samples[-1].monotonic_seconds + 10,
            cpu_name="synthetic-cpu", cpu_percent=0.0, cpu_frequency_ghz=0.5,
            power_state="unplugged",
        )
        transition = end_transition
    result = _submit_device_observation(automation, previous, sample, transition)
    assert result["status"] == "completed", result
    rows = store.connection.execute(
        "SELECT run_id,trigger_kind,state,trigger_evidence_json FROM automation_runs WHERE rule_id=?",
        (rule_id,),
    ).fetchall()
    assert len(rows) == 1
    assert rows[0]["trigger_kind"] == "device_event" and rows[0]["state"] == "completed"
    assert json.loads(str(rows[0]["trigger_evidence_json"]))["event"] == event_type
    activities = store.connection.execute(
        "SELECT activity_type,payload_json FROM automation_activities WHERE run_id=?",
        (str(rows[0]["run_id"]),),
    ).fetchall()
    assert len(activities) == 1 and activities[0]["activity_type"] == "record_event"
    assert json.loads(str(activities[0]["payload_json"]))["recorded_locally"] is True


def test_automation_workflow_worker_lock_contention_stays_queued_until_explicit_recovery(link_lab, monkeypatch):
    database, store, _tasks, workflows, automation = link_lab
    workflow_id = _create_enabled_workflow(workflows, name="锁冲突隔离工作流")
    rule_id = _create_link_rule(automation, workflow_id)
    _authorize_rule(automation, rule_id)
    token = automation.prepare_manual_run()
    assert token and automation.confirm_manual_run(token), automation.manual_status
    automation_run_id = automation.current_run_id
    linked = _linked_run(store, automation_run_id)
    assert len(linked) == 1 and linked[0]["state"] == "queued"
    workflow_run_id = str(linked[0]["run_id"])

    from domain.workflow_manual_run import ApprovedWorkflowRunner
    from super_brain.worker_lock import WorkerFileLock
    import super_brain.worker_lock as worker_lock_module
    from types import SimpleNamespace

    blocker = WorkerFileLock(Path(database))
    assert blocker.acquire()
    try:
        # The real lock and file handle remain in use; only the generated ID
        # is fixed so the runner attempts the exact identity held by blocker.
        with monkeypatch.context() as scoped:
            scoped.setattr(
                worker_lock_module.uuid, "uuid4",
                lambda: SimpleNamespace(hex=blocker.worker_id),
            )
            blocked = ApprovedWorkflowRunner(
                database, automation_source_enabled=True,
            ).run_to_checkpoint(workflow_run_id)
        assert blocked["state"] == "owned_elsewhere"
        run = workflows.run(workflow_run_id)
        assert run and run["state"] == "queued"
        assert [step["state"] for step in run["steps"]] == ["pending", "pending"]
        assert [event["event_name"] for event in workflows.events(workflow_run_id)] == ["run_created"]
        assert store.connection.execute(
            "SELECT COUNT(*) FROM workflow_activities WHERE run_id=?", (workflow_run_id,),
        ).fetchone()[0] == 0
    finally:
        blocker.release()

    # Lock release does not silently dispatch a retry. An explicit V1 runner
    # call can subsequently claim the same still-queued source-linked run.
    assert workflows.run(workflow_run_id)["state"] == "queued"
    recovered = ApprovedWorkflowRunner(
        database, automation_source_enabled=True,
    ).run_to_checkpoint(workflow_run_id)
    assert recovered["state"] == "completed"
    assert len(_linked_run(store, automation_run_id)) == 1
    assert store.connection.execute(
        "SELECT COUNT(*) FROM workflow_activities WHERE run_id=?", (workflow_run_id,),
    ).fetchone()[0] == 1


def test_automation_workflow_coordination_refusal_is_durable_and_not_success(link_lab):
    database, store, _tasks, workflows, automation = link_lab
    workflow_id = _create_enabled_workflow(workflows, name="协调拒绝隔离工作流")
    rule_id = _create_link_rule(automation, workflow_id)
    _authorize_rule(automation, rule_id)
    from super_brain.coordination import CoordinationService
    from domain.workflow_manual_run import ApprovedWorkflowRunner

    coordinator = CoordinationService(store)
    blocker_id = ""
    workflow_run_id = ""
    try:
        token = automation.prepare_manual_run()
        assert token and automation.confirm_manual_run(token), automation.manual_status
        automation_run_id = automation.current_run_id
        linked = _linked_run(store, automation_run_id)
        assert len(linked) == 1 and linked[0]["state"] == "queued"
        workflow_run_id = str(linked[0]["run_id"])
        blocker_id = coordinator.create_diagnostic_summary_job()
        result = ApprovedWorkflowRunner(
            database, automation_source_enabled=True,
        ).run_to_checkpoint(workflow_run_id)
        assert result["state"] == "queued"
        run = workflows.run(workflow_run_id)
        assert run and run["state"] == "queued"
        assert [step["state"] for step in run["steps"]] == ["pending", "pending"]
        decisions = store.connection.execute(
            """SELECT d.reason_code FROM coordination_decisions d
                 JOIN coordination_jobs j USING(queue_id)
                WHERE j.source_kind='workflow' AND j.source_id=?
                ORDER BY d.decision_id""", (workflow_run_id,),
        ).fetchall()
        assert decisions and decisions[-1]["reason_code"] == "higher_priority_waiting"
        assert [event["event_name"] for event in workflows.events(workflow_run_id)] == ["run_created"]
        assert store.connection.execute(
            "SELECT COUNT(*) FROM workflow_activities WHERE run_id=?", (workflow_run_id,),
        ).fetchone()[0] == 0
    finally:
        if blocker_id:
            assert coordinator.cancel_job(blocker_id)
    completed = ApprovedWorkflowRunner(
        database, automation_source_enabled=True,
    ).run_to_checkpoint(workflow_run_id)
    assert completed["state"] == "completed"
    assert store.connection.execute(
        "SELECT COUNT(*) FROM workflow_activities WHERE run_id=?", (workflow_run_id,),
    ).fetchone()[0] == 1


def test_automation_workspace_approval_rejection_cancels_only_its_preview():
    with _automation_approval_lab("reject") as lab:
        session = lab["session"]
        adapter = lab["workflow_adapter"]
        bridge = lab["bridge"]
        pending = lab["pending"]
        run_id = lab["run_id"]
        assert bridge.decideApproval(
            pending["approval_id"], run_id, pending["plan_version"], False,
        ), adapter.status
        approval = session.core.tasks.store.connection.execute(
            "SELECT status,decision_reason,target_json FROM workflow_approvals WHERE approval_id=?",
            (pending["approval_id"],),
        ).fetchone()
        target = json.loads(str(approval["target_json"]))
        run = adapter._service.run(run_id)
        child = session.core.tasks.store.workspace_run(target["preview_run_id"])
        task = session.core.tasks.store.get_task(target["preview_task_id"])
        assert tuple(approval[:2]) == ("rejected", "user_rejected")
        assert run and run["state"] == "cancelled"
        assert child and child["state"] == "cancelled"
        assert task and task["status"] == "cancelled"
        assert session._p13_processes == []


def test_automation_workspace_approval_expiry_cancels_unstarted_child_plan():
    with _automation_approval_lab("expiry") as lab:
        session = lab["session"]
        adapter = lab["workflow_adapter"]
        bridge = lab["bridge"]
        pending = lab["pending"]
        run_id = lab["run_id"]
        approval_id = pending["approval_id"]
        expiry_epoch = datetime.fromisoformat(pending["expires_at_utc"]).timestamp() + 1

        # V1 performs the real expiry transition under a deterministic clock;
        # V2 must reconcile only this approval's immutable child-plan identity.
        assert adapter._service.pending_approvals(now_epoch=expiry_epoch) == []
        assert bridge.refreshApprovals(), f"{adapter.status}; {adapter.pending_approval_status}"
        assert bridge.pendingApproval is None
        approval = session.core.tasks.store.connection.execute(
            "SELECT status,decision_reason,target_json FROM workflow_approvals WHERE approval_id=?",
            (approval_id,),
        ).fetchone()
        target = json.loads(str(approval["target_json"]))
        run = adapter._service.run(run_id)
        child = session.core.tasks.store.workspace_run(target["preview_run_id"])
        task = session.core.tasks.store.get_task(target["preview_task_id"])
        events = adapter._service.events(run_id)
        assert tuple(approval[:2]) == ("expired", "approval_expired")
        assert run and run["state"] == "needs_review" and run["failure_reason"] == "approval_expired"
        assert child and child["state"] == "cancelled"
        assert task and task["status"] == "cancelled"
        assert [event["event_name"] for event in events].count("approval_expired") == 1
        assert adapter.prepare_close(), adapter.status
        assert session._p13_processes == []


def test_automation_workspace_approval_workflow_version_change_invalidates_old_decision():
    with _automation_approval_lab("version") as lab:
        session = lab["session"]
        adapter = lab["workflow_adapter"]
        bridge = lab["bridge"]
        pending = lab["pending"]
        run_id = lab["run_id"]
        workflow = adapter._service.get_workflow(lab["workflow_id"])
        assert workflow and int(workflow["version"]) == 1
        version = adapter._service.update_workflow(
            lab["workflow_id"], 1, workflow["name"], workflow["description"],
            workflow["definition"],
        )
        assert version == 2
        assert bridge.refreshApprovals()
        assert bridge.pendingApproval is None
        assert not bridge.decideApproval(
            pending["approval_id"], run_id, pending["plan_version"], True,
        )
        approval = session.core.tasks.store.connection.execute(
            "SELECT status,decision_reason FROM workflow_approvals WHERE approval_id=?",
            (pending["approval_id"],),
        ).fetchone()
        run = adapter._service.run(run_id)
        assert tuple(approval) == ("superseded", "workflow_version_changed")
        assert run and run["state"] == "skipped" and run["failure_reason"] == "workflow_version_changed"
        assert session._p13_processes == []
