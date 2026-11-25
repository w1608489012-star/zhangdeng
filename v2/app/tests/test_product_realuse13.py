"""PRODUCT-REALUSE13 automation-to-workflow authorization and execution tests.

All business facts are written only to a fresh LocalStore below the EE01 child
TEMP root.  The optional workspace launch test uses the existing SHA-pinned
harmless REALUSE04 test target and the V1 workspace execution service.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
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


def _create_link_rule(adapter, workflow_id, version=1, *, trigger="manual", scheduled_at=None):
    assert adapter.begin_new()
    adapter.set_draft_name("自动触发隔离工作流")
    adapter.set_draft_description("只创建一个具有明确来源的 V1 工作流运行。")
    assert adapter.set_draft_trigger_type(trigger)
    if trigger == "schedule":
        assert adapter.set_draft_schedule_kind("once")
        adapter.set_draft_schedule_local_datetime(
            scheduled_at or (datetime.now() - timedelta(minutes=1)).strftime("%Y-%m-%dT%H:%M")
        )
    assert adapter.set_draft_action_type("start_workflow")
    assert adapter.set_draft_workflow_target(workflow_id, version)
    token = adapter.prepare_save()
    assert token, adapter.status
    assert adapter.confirm_intent(token), adapter.status
    return adapter.selected_rule_id


def _authorize_rule(adapter, rule_id):
    token = adapter.prepare_global_toggle(True)
    assert token and adapter.confirm_intent(token), adapter.manual_status
    assert adapter.select_rule(rule_id), adapter.status
    token = adapter.prepare_rule_toggle(rule_id, True)
    assert token and adapter.confirm_intent(token), adapter.manual_status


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
        f"started={sorted(bridge._automation_started)}; linked_readback={linked}; "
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
        assert workflow_bridge.startAutomationRun(workflow_run_id)
        _wait_for_workflow_bridge(workflow_bridge, workflow_run_id)
        assert store.connection.execute(
            "SELECT state FROM workflow_runs WHERE run_id=?", (workflow_run_id,),
        ).fetchone()["state"] == "completed"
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
