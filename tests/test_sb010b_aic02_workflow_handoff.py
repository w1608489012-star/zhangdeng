from __future__ import annotations

import json
import threading
from pathlib import Path

import pytest

from super_brain.ai_core import (
    AICoreError,
    AICoreService,
    PLAN_PROTOCOL_V2,
    TOOL_DEVICE_HEALTH,
    TOOL_SELECTED_WORKFLOW_HANDOFF,
    WorkflowSelection,
    PlanValidationError,
    parse_plan_v2,
    workflow_authorization_fingerprint,
    workflow_target_authorization_fingerprint,
)
from super_brain.automation import WorkspaceService
from super_brain.local_ai import LocalAIService, LocalAITransport
from super_brain.storage import LocalStore
from super_brain.tasking import TaskService
from super_brain.workflow import WorkflowRunner, WorkflowService
from super_brain.workflow_examples import workspace_review_example


def _answer(steps, *, version=PLAN_PROTOCOL_V2):
    return json.dumps({
        "version": version,
        "goal_summary": "检查状态并交给当前已选工作流",
        "steps": steps,
        "limitations": "仅按固定本地能力执行；工作流仍需单独确认",
    }, ensure_ascii=False, separators=(",", ":"))


def _step(step_id, tool=TOOL_DEVICE_HEALTH, reason="读取已有本地状态"):
    return {"id": step_id, "tool": tool, "reason": reason}


@pytest.fixture
def authorized_workflow(tmp_path: Path):
    store = LocalStore(tmp_path / "aic02.sqlite3")
    tasks = TaskService(store, 10)
    exe = tmp_path / "review-target.exe"
    exe.write_bytes(b"local test executable placeholder")
    app_id = tasks.register_application(str(exe))
    workspace_id = WorkspaceService(tasks).create_workspace(
        "本机审批演示", "仅用于隔离自动化测试", [("application", app_id)],
    )
    workflows = WorkflowService(store, tasks)
    name, description, definition = workspace_review_example(workspace_id)
    workflow_id = workflows.create_workflow(name, description, definition)
    workflows.set_workflow_enabled(workflow_id, True, 1, user_confirmed=True)
    try:
        yield store, tasks, workflows, workflow_id, workspace_id
    finally:
        store.close()


def _selection(store: LocalStore, workflow_id: str) -> WorkflowSelection:
    row = WorkflowService(store).get_workflow(workflow_id)
    assert row is not None
    skill = store.get_skill("workflow.engine")
    event_id = int(store.connection.execute(
        "SELECT COALESCE(MAX(event_id), 0) FROM workflow_config_events WHERE workflow_id = ?",
        (workflow_id,),
    ).fetchone()[0])
    target_fingerprint = workflow_target_authorization_fingerprint(
        store.connection, str(row["definition_json"]),
    )
    fingerprint = workflow_authorization_fingerprint(
        workflow_id=workflow_id, name=str(row["name"]), version=int(row["version"]),
        authorized_version=int(row["authorized_version"]), enabled=bool(row["enabled"]),
        deleted_at_utc=None, definition_json=str(row["definition_json"]),
        workflow_skill_enabled=bool(skill["enabled"]),
        workflow_skill_updated_at=str(skill["updated_at_utc"]),
        latest_config_event_id=event_id,
        target_authorization_fingerprint=target_fingerprint,
    )
    return WorkflowSelection(
        workflow_id, str(row["name"]), int(row["version"]), fingerprint, target_fingerprint,
        True, "", tuple(f"{step['id']}：{step['type']}" for step in row["definition"]["steps"]),
        any(step["type"] == "workspace_launch" for step in row["definition"]["steps"]),
    )


def test_v2_accepts_bounded_fixed_tool_plan_and_binds_workflow_outside_model_data(authorized_workflow):
    store, _tasks, _workflows, workflow_id, _workspace_id = authorized_workflow
    selection = _selection(store, workflow_id)
    answer = _answer([
        _step("read", TOOL_DEVICE_HEALTH),
        _step("handoff", TOOL_SELECTED_WORKFLOW_HANDOFF, "请求用户复核既有工作流"),
    ])
    plan = parse_plan_v2(
        answer, request_id="req", core_revision=3, local_ai_revision=4,
        workflow_selection=selection,
    )
    assert plan.version == "ac_plan.v2"
    assert tuple(step.tool_id for step in plan.steps) == (
        TOOL_DEVICE_HEALTH, TOOL_SELECTED_WORKFLOW_HANDOFF,
    )
    assert plan.workflow_selection == selection
    assert workflow_id not in answer
    assert "review-target.exe" not in repr(plan)
    assert selection.name not in repr(plan)


@pytest.mark.parametrize("steps,selection,category", [
    ([_step("h", TOOL_SELECTED_WORKFLOW_HANDOFF)], None, "workflow_handoff_unavailable"),
    ([{**_step("h", TOOL_SELECTED_WORKFLOW_HANDOFF), "workflow_id": "untrusted"}], None,
     "step_fields_invalid"),
    ([_step("h", TOOL_SELECTED_WORKFLOW_HANDOFF), _step("r")], None,
     "workflow_handoff_order_invalid"),
    ([_step("h1", TOOL_SELECTED_WORKFLOW_HANDOFF), _step("h2", TOOL_SELECTED_WORKFLOW_HANDOFF)],
     None, "workflow_handoff_order_invalid"),
    ([_step("h", "shell.exec")], None, "tool_not_allowed"),
    ([_step("h", TOOL_SELECTED_WORKFLOW_HANDOFF, "访问 https://example.test")], None,
     "step_reason_invalid"),
    ([_step("h", TOOL_SELECTED_WORKFLOW_HANDOFF, "启动 C:\\Users\\me\\bad.exe")], None,
     "step_reason_invalid"),
])
def test_v2_rejects_injected_targets_commands_or_invalid_handoff(authorized_workflow, steps, selection, category):
    store, _tasks, _workflows, workflow_id, _workspace_id = authorized_workflow
    actual_selection = _selection(store, workflow_id) if selection is not None else None
    with pytest.raises(PlanValidationError) as captured:
        parse_plan_v2(
            _answer(steps), request_id="req", core_revision=1, local_ai_revision=1,
            workflow_selection=actual_selection,
        )
    assert captured.value.category == category


def test_v2_rejects_duplicate_keys_unknown_fields_and_more_than_five_steps(authorized_workflow):
    store, _tasks, _workflows, workflow_id, _workspace_id = authorized_workflow
    selection = _selection(store, workflow_id)
    for answer, expected in (
        ('{"version":"ac_plan.v2","version":"ac_plan.v2"}', "duplicate_key"),
        (_answer([_step(f"s{i}") for i in range(6)]), "step_count_v2_invalid"),
        (_answer([_step("s")], version="ac_plan.v1"), "protocol_unsupported"),
    ):
        with pytest.raises(PlanValidationError) as captured:
            parse_plan_v2(
                answer, request_id="req", core_revision=1, local_ai_revision=1,
                workflow_selection=selection,
            )
        assert captured.value.category == expected


def test_v2_prompt_never_contains_selected_workflow_name_id_or_paths(authorized_workflow):
    from super_brain.ai_core import build_model_prompt_v2

    store, _tasks, _workflows, workflow_id, _workspace_id = authorized_workflow
    selection = _selection(store, workflow_id)
    prompt = build_model_prompt_v2("检查后运行当前工作流", workflow_available=True)
    assert "workflow.selected.handoff" in prompt
    assert selection.name not in prompt
    assert workflow_id not in prompt
    assert "review-target.exe" not in prompt
    assert "application_id" not in prompt and "workflow_id" not in prompt


def test_skill_registry_capability_directory_is_bounded_and_omits_permission_details(authorized_workflow, tmp_path):
    store, tasks, _workflows, _workflow_id, _workspace_id = authorized_workflow
    local_ai = LocalAIService(
        store.database_path, 10,
        transport=LocalAITransport(connect_timeout_seconds=0.1, request_timeout_seconds=0.2),
    )
    core = AICoreService(local_ai, store.database_path, tmp_path, 10, skill_registry=tasks.skills)
    entries = core.capability_directory()
    workflow = next(item for item in entries if item["skill_id"] == "workflow.engine")
    assert workflow["enabled"] is True
    assert "审批检查点" in workflow["purpose"] or "审批" in workflow["purpose"]
    assert len(entries) <= 64
    assert all("permission" not in item and "permissions" not in item for item in entries)
    core.close_session()


def test_ai_plan_handoff_is_pending_only_and_original_workflow_runner_reaches_approval(authorized_workflow):
    store, tasks, workflows, workflow_id, _workspace_id = authorized_workflow
    local_ai = LocalAIService(
        store.database_path, 10,
        transport=LocalAITransport(connect_timeout_seconds=0.1, request_timeout_seconds=0.2),
    )
    core = AICoreService(local_ai, store.database_path, store.database_path.parent, 10,
                         skill_registry=tasks.skills)
    core.enable_session()
    selection = _selection(store, workflow_id)
    plan = parse_plan_v2(
        _answer([_step("handoff", TOOL_SELECTED_WORKFLOW_HANDOFF)]),
        request_id="req-one-shot", core_revision=core.revision,
        local_ai_revision=local_ai.session_revision, workflow_selection=selection,
    )
    core._candidate = plan
    approval = core.approve_plan(plan)
    report = core.execute_approved_plan(plan, approval, threading.Event())
    assert report.final_status == "awaiting_handoff"
    assert report.steps[0].status == "awaiting_handoff"
    assert store.connection.execute("SELECT COUNT(*) FROM workflow_runs").fetchone()[0] == 0
    with pytest.raises(AICoreError):
        core.execute_approved_plan(plan, approval, threading.Event())

    # This is the separate confirmation boundary that the UI delegates to the
    # existing WorkflowService, followed by the real existing Runner checkpoint.
    run_id = workflows.start_run(workflow_id, expected_version=selection.version, user_confirmed=True)
    result = WorkflowRunner(store.database_path).run_to_checkpoint(run_id)
    assert result["state"] == "awaiting_approval"
    run = workflows.run(run_id)
    assert run is not None and run["state"] == "awaiting_approval"
    assert any(step["state"] == "awaiting_approval" for step in run["steps"])
    core.close_session()


def test_workflow_disable_reenable_and_definition_change_invalidate_old_ai_binding(authorized_workflow):
    store, tasks, workflows, workflow_id, _workspace_id = authorized_workflow
    local_ai = LocalAIService(store.database_path, 10)
    core = AICoreService(local_ai, store.database_path, store.database_path.parent, 10,
                         skill_registry=tasks.skills)
    core.enable_session()
    old_selection = _selection(store, workflow_id)
    old_plan = parse_plan_v2(
        _answer([_step("handoff", TOOL_SELECTED_WORKFLOW_HANDOFF)]), request_id="old",
        core_revision=core.revision, local_ai_revision=local_ai.session_revision,
        workflow_selection=old_selection,
    )
    core._candidate = old_plan
    old_approval = core.approve_plan(old_plan)
    workflows.set_workflow_enabled(workflow_id, False, old_selection.version, user_confirmed=True)
    workflows.set_workflow_enabled(workflow_id, True, old_selection.version, user_confirmed=True)
    assert not core._workflow_selection_is_current(old_selection)
    with pytest.raises(AICoreError, match="workflow_selection_stale"):
        core.execute_approved_plan(old_plan, old_approval, threading.Event())

    current = _selection(store, workflow_id)
    version = workflows.update_workflow(
        workflow_id, current.version, "版本变化", "重新确认", workflows.get_workflow(workflow_id)["definition"],
    )
    assert version == current.version + 1
    assert not core._workflow_selection_is_current(current)
    assert store.connection.execute("SELECT COUNT(*) FROM workflow_runs").fetchone()[0] == 0
    core.close_session()


def test_target_permission_revoke_and_regrant_invalidates_ai_selection(authorized_workflow):
    store, tasks, _workflows, workflow_id, _workspace_id = authorized_workflow
    local_ai = LocalAIService(store.database_path, 10)
    core = AICoreService(local_ai, store.database_path, store.database_path.parent, 10,
                         skill_registry=tasks.skills)
    selection = _selection(store, workflow_id)
    assert core._workflow_selection_is_current(selection)
    application_id = int(store.application_targets()[0]["id"])
    tasks.set_application_enabled(application_id, False)
    tasks.set_application_enabled(application_id, True)
    assert not core._workflow_selection_is_current(selection)
    workflow_selection = _selection(store, workflow_id)
    tasks.set_skill_enabled("workflow.engine", False)
    tasks.set_skill_enabled("workflow.engine", True)
    assert not core._workflow_selection_is_current(workflow_selection)
    core.close_session()


def test_app_handoff_preflight_rejects_disabled_skill_or_revoked_target(authorized_workflow, monkeypatch):
    from super_brain import app as app_module

    store, tasks, workflows, workflow_id, _workspace_id = authorized_workflow
    app = object.__new__(app_module.SuperBrainApp)
    app.store = store
    app.task_service = tasks
    app.workflow_service = workflows
    monkeypatch.setattr(app_module.sys, "platform", "win32")
    choices = app._ai_core_workflow_options()
    assert len(choices) == 1 and choices[0].available
    forwarded = []
    app.open_workflow_center = lambda **kwargs: forwarded.append(kwargs) or "run-id"
    assert app._start_ai_core_selected_workflow(choices[0]) == "run-id"
    assert forwarded == [{
        "select_workflow_id": choices[0].workflow_id,
        "start_selected_workflow": True,
        "expected_workflow_version": choices[0].version,
    }]
    assert store.connection.execute("SELECT COUNT(*) FROM workflow_runs").fetchone()[0] == 0

    application = store.application_targets()[0]
    tasks.set_application_enabled(int(application["id"]), False)
    choices = app._ai_core_workflow_options()
    assert not choices[0].available
    assert choices[0].unavailable_reason == "工作空间目标授权或状态无法验证"

    tasks.set_application_enabled(int(application["id"]), True)
    tasks.set_skill_enabled("workflow.engine", False)
    choices = app._ai_core_workflow_options()
    assert not choices[0].available
    assert choices[0].unavailable_reason == "本地工作流技能已停用"


def test_app_handoff_preflight_reports_platform_unsupported_without_creating_run(authorized_workflow, monkeypatch):
    from super_brain import app as app_module

    store, tasks, workflows, _workflow_id, _workspace_id = authorized_workflow
    app = object.__new__(app_module.SuperBrainApp)
    app.store = store
    app.task_service = tasks
    app.workflow_service = workflows
    monkeypatch.setattr(app_module.sys, "platform", "linux")
    choices = app._ai_core_workflow_options()
    assert len(choices) == 1 and not choices[0].available
    assert choices[0].unavailable_reason == "当前平台不支持工作空间启动交接"
    assert store.connection.execute("SELECT COUNT(*) FROM workflow_runs").fetchone()[0] == 0

