"""PRODUCT-REALUSE12 cross-module workflow integration tests.

All data is created beneath the reviewed child TEMP root. The only process
launch uses REALUSE04's fixed, SHA-pinned quick-exit test executable through
the existing V1 workspace execution service.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import time

import pytest

APP_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = APP_ROOT.parents[1]
for candidate in (APP_ROOT, REPOSITORY_ROOT / "src", APP_ROOT / "tests"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from test_product_realuse04 import (  # noqa: E402
    FIXTURE_EXE,
    FIXTURE_SHA256,
    PersistentSession,
    QUICK_EXIT_EXE,
    QUICK_EXIT_SHA256,
    ensure_app,
)


@pytest.fixture(scope="module", autouse=True)
def qapp():
    assert os.environ.get("QT_QPA_PLATFORM") == "offscreen"
    assert os.environ.get("QT_QUICK_BACKEND") == "software"
    from PySide6.QtQuickControls2 import QQuickStyle
    QQuickStyle.setStyle("Basic")
    return ensure_app()


@pytest.fixture
def linked_session(request):
    evidence_root = REPOSITORY_ROOT / "v2" / "tools" / "evidence"
    root = Path(tempfile.mkdtemp(prefix="p12-", dir=evidence_root))
    local_app_data = root / "local-app-data"
    local_app_data.mkdir()
    from super_brain.worker_lock import WorkerFileLock
    database = local_app_data / "ZhangdengV2-Lab" / "product-realuse04" / "workspace.sqlite3"
    assert len(str(WorkerFileLock(database).path)) < 260
    session = None
    workflow = None
    try:
        session = PersistentSession(local_app_data)
        session._p12_processes = []
        target_kind = getattr(request, "param", "quick_exit")
        if target_kind == "smoke":
            target_source, target_hash, target_name = FIXTURE_EXE, FIXTURE_SHA256, "HarmlessTimedSmoke.exe"
        else:
            target_source, target_hash, target_name = QUICK_EXIT_EXE, QUICK_EXIT_SHA256, "HarmlessQuickExit.exe"
        assert __import__("hashlib").sha256(target_source.read_bytes()).hexdigest() == target_hash
        target_path = root / "synthetic-apps" / target_name
        session.add_test_app(target_source, target_path)

        from domain.workflow_center_lab import WorkflowCenterLabAdapter

        workflow = WorkflowCenterLabAdapter(
            session.core, manual_run_enabled=True, cross_module_enabled=True,
        )
        workflow.bind_workspace_execution(session.execution)
        assert workflow.cross_module_enabled
        yield root, session, workflow
    finally:
        if workflow is not None:
            if workflow._execution_pending:
                workflow.cancel_execution_intent(workflow._execution_pending["token"])
            if workflow._pending:
                workflow.cancel_intent(workflow._pending["token"])
            if workflow._current_run_id:
                run = workflow._service.run(workflow._current_run_id)
                if run and run.get("state") in {"queued", "running", "awaiting_approval"}:
                    workflow._service.cancel(workflow._current_run_id)
            assert not workflow.unresolved, workflow.status
            assert workflow.close(), workflow.status
        if session is not None:
            for process_id in getattr(session, "_p12_processes", []):
                deadline = time.monotonic() + 15
                while time.monotonic() < deadline:
                    process_facts = session.execution._process_facts(process_id)
                    if process_facts is not None and process_facts.get("active") is False:
                        break
                    time.sleep(0.1)
                else:
                    raise AssertionError("fixed harmless target is still active; database and files retained")
            session.close()
        shutil.rmtree(root, ignore_errors=False)


def _create_workspace_flow(adapter, workspace_id: str, name="合成工作空间审批流") -> str:
    assert adapter.begin_new()
    adapter.set_draft_name(name)
    adapter.set_draft_description("只在隔离持久会话中检查并等待一次人工审批。")
    assert adapter.set_draft_steps([
        {"id": "device", "type": "device_status"},
        {"id": "summary", "type": "diagnostic_summary"},
    ])
    assert adapter.add_workspace_flow(workspace_id, "确认后启动此合成工作空间中的已授权应用")
    assert adapter.validate_draft(), adapter.status
    token = adapter.prepare_save()
    assert token, adapter.status
    assert adapter.confirm_intent(token), adapter.status
    return adapter.selected_workflow_id


def _enable_and_start(adapter, workflow_id: str) -> str:
    token = adapter.prepare_enable(workflow_id, 1)
    assert token, adapter.status
    assert adapter.confirm_execution(token), adapter.status
    token = adapter.prepare_manual_run(workflow_id, 1)
    assert token, adapter.status
    assert adapter.confirm_execution(token), adapter.status
    return adapter.current_run_id


def _reach_approval(session, adapter, run_id: str):
    from domain.workflow_manual_run import ApprovedWorkflowRunner

    result = ApprovedWorkflowRunner(
        adapter.database_path,
        cross_module_enabled=True,
        launcher=session.execution.make_workflow_launcher(),
    ).run_to_checkpoint(run_id)
    assert result["state"] == "awaiting_approval", result
    assert adapter.record_runner_result(run_id, result), adapter.status
    assert adapter.refresh_pending_approval(), adapter.pending_approval_status
    assert adapter.pending_approval is not None
    pending_rows = adapter._service.pending_approvals()
    assert len(pending_rows) == 1
    return adapter.pending_approval, pending_rows[0]["target"]


def test_workflow_lab_composes_only_with_explicit_persistent_workspace_session():
    from main import resolve_session_mode

    args = dict(
        isolated_db=True,
        plan_lab=False,
        workflow_lab=True,
        workflow_manual_run_lab=True,
        workspace_user_app_lab=True,
        persistent_app_workspace_lab=True,
    )
    assert resolve_session_mode(**args) == "isolated_persistent_app_workspace"

    invalid = dict(args)
    invalid["isolated_db"] = False
    with pytest.raises(ValueError):
        resolve_session_mode(**invalid)
    invalid = dict(args)
    invalid["workflow_lab"] = False
    with pytest.raises(ValueError):
        resolve_session_mode(**invalid)

    # The earlier workflow-only experiment remains legal but is not a
    # persistent cross-module session and cannot receive the workspace runner.
    standalone = dict(args)
    standalone.update(workspace_user_app_lab=False, persistent_app_workspace_lab=False)
    assert resolve_session_mode(**standalone) == "isolated_workflow_manual_run_lab"


def test_cross_module_runner_requires_explicit_opt_in_and_launcher():
    import inspect
    from domain.workflow_manual_run import ApprovedWorkflowRunner

    parameters = inspect.signature(ApprovedWorkflowRunner).parameters
    assert "cross_module_enabled" in parameters
    assert "launcher" in parameters
    from domain.workflow_manual_run import _DenyAllLauncher
    assert isinstance(_DenyAllLauncher(), _DenyAllLauncher)


def test_workflow_adapter_exposes_bound_approval_resolution():
    from domain.workflow_center_lab import WorkflowCenterLabAdapter
    from workflow_center_bridge import WorkflowCenterBridge

    assert hasattr(WorkflowCenterLabAdapter, "pending_approval")
    assert hasattr(WorkflowCenterLabAdapter, "decide_approval")
    assert hasattr(WorkflowCenterLabAdapter, "add_workspace_flow")
    assert hasattr(WorkflowCenterBridge, "canResumeApprovedRun")


def test_v1_workflow_service_records_are_visible_in_the_shared_workflow_center(linked_session):
    _root, session, adapter = linked_session
    from super_brain.workflow import WorkflowService
    from super_brain.skills import WORKFLOW_ENGINE_SKILL

    workflow_id = WorkflowService(session.core.tasks.store, session.core.tasks).create_workflow(
        "来自同会话 V1 服务的合成工作流", "共享隔离 LocalStore", {
            "on_failure": "stop",
            "steps": [
                {"id": "device", "type": "device_status"},
                {"id": "diagnostic", "type": "diagnostic_summary"},
            ],
        },
    )
    assert adapter.refresh()
    row = next(item for item in adapter.list_items() if item["workflow_id"] == workflow_id)
    assert row["version"] == 1 and row["enabled"] is False
    assert row["authorized"] is False
    v1_row = adapter._service.get_workflow(workflow_id)
    assert v1_row["authorized_version"] is None
    assert adapter.select_workflow(workflow_id)

    # A legitimate first registration is enabled by LocalStore; an explicit
    # user disable must survive every later V2 adapter assembly.
    manifest = WORKFLOW_ENGINE_SKILL
    assert session.core.tasks.store.get_skill(manifest.skill_id)["enabled"]
    adapter._service.set_workflow_enabled(
        workflow_id, True, expected_version=1, user_confirmed=True,
    )
    session.core.tasks.store.set_skill_enabled(manifest.skill_id, False)
    from domain.workflow_center_lab import WorkflowCenterLabAdapter
    reloaded = WorkflowCenterLabAdapter(
        session.core, manual_run_enabled=True, cross_module_enabled=True,
    )
    try:
        assert not bool(session.core.tasks.store.get_skill(manifest.skill_id)["enabled"])
        before = session.core.tasks.store.connection.execute(
            "SELECT COUNT(*) FROM workflow_runs",
        ).fetchone()[0]
        from super_brain.workflow import WorkflowAuthorizationError
        with pytest.raises(WorkflowAuthorizationError, match="已停用"):
            reloaded._service.start_run(
                workflow_id, expected_version=1, user_confirmed=True,
            )
        assert session.core.tasks.store.connection.execute(
            "SELECT COUNT(*) FROM workflow_runs",
        ).fetchone()[0] == before
    finally:
        assert reloaded.close()


def test_workspace_flow_waits_for_v1_approval_and_rejection_cancels_its_child_plan(linked_session):
    _root, session, adapter = linked_session
    workspace_id = str(session.fixture["workspace_id"])
    available = next(item for item in adapter.available_workspaces
                     if item["workspace_id"] == workspace_id)
    assert available["available"] is True
    assert available["targets"] == ["HarmlessQuickExit"]

    workflow_id = _create_workspace_flow(adapter, workspace_id)
    assert not bool(adapter._service.get_workflow(workflow_id)["enabled"])
    assert adapter._service.get_workflow(workflow_id)["authorized_version"] is None
    run_id = _enable_and_start(adapter, workflow_id)
    pending, target = _reach_approval(session, adapter, run_id)

    reader_type = type(session.core.tasks.store)
    reader = reader_type(session.core.isolated_database_path)
    try:
        run = reader.connection.execute(
            "SELECT state FROM workflow_runs WHERE run_id=?", (run_id,),
        ).fetchone()
        child = reader.workspace_run(str(target["preview_run_id"]))
        assert run["state"] == "awaiting_approval"
        assert child is not None and child["state"] == "awaiting_authorization"
        items = reader.workspace_run_items(str(target["preview_run_id"]))
        assert len(items) == 1 and items[0]["request_submitted"] is None
        assert items[0]["process_confirmed_running"] is None
    finally:
        reader.close()

    assert adapter.decide_approval(
        pending["approval_id"], run_id, pending["plan_version"], False,
    ), adapter.status
    assert adapter.execution_unresolved is False
    reader = reader_type(session.core.isolated_database_path)
    try:
        run = reader.connection.execute(
            "SELECT state FROM workflow_runs WHERE run_id=?", (run_id,),
        ).fetchone()
        child = reader.workspace_run(str(target["preview_run_id"]))
        task = reader.get_task(str(target["preview_task_id"]))
        assert run["state"] == "cancelled"
        assert child is not None and child["state"] == "cancelled"
        assert task is not None and task["status"] == "cancelled"
        assert all(item["request_submitted"] in (None, 0)
                   for item in reader.workspace_run_items(str(target["preview_run_id"])))
    finally:
        reader.close()


def test_approved_workspace_flow_uses_v1_launcher_and_independent_sqlite_facts(linked_session):
    _root, session, adapter = linked_session
    assert __import__("hashlib").sha256(QUICK_EXIT_EXE.read_bytes()).hexdigest() == QUICK_EXIT_SHA256
    workspace_id = str(session.fixture["workspace_id"])
    workflow_id = _create_workspace_flow(adapter, workspace_id, "真实 V1 审批与安全测试目标")
    from PySide6.QtCore import QCoreApplication, QObject, QUrl
    from PySide6.QtQml import QQmlApplicationEngine, QQmlComponent
    from PySide6.QtTest import QTest
    from workflow_center_bridge import WorkflowCenterBridge

    bridge = WorkflowCenterBridge(adapter)
    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty("workflowCenter", bridge)
    engine.addImportPath(str(APP_ROOT / "qml"))
    component = QQmlComponent(engine)
    source = b'''import QtQuick\nimport QtQuick.Window\nimport "pages"\nWindow { width: 900; height: 650; visible: true; WorkflowCenterPage { anchors.fill: parent } }'''
    component.setData(source, QUrl.fromLocalFile(str(APP_ROOT / "qml" / "product-realuse12-test.qml")))
    window = component.create()
    assert window is not None, " | ".join(error.toString() for error in component.errors())

    def find(name):
        item = window.findChild(QObject, name)
        if item is not None:
            return item
        pending = [window.contentItem()]
        while pending:
            current = pending.pop()
            if current.objectName() == name:
                return current
            pending.extend(current.childItems())
        raise AssertionError(f"missing workflow QML object: {name}")

    def wait_for_runner():
        from time import monotonic

        end = monotonic() + 45
        while bridge.runnerBusy and monotonic() < end:
            QCoreApplication.processEvents()
            QTest.qWait(20)
        QCoreApplication.processEvents()
        assert not bridge.runnerBusy

    window.show()
    bridge.refresh()
    assert bridge.selectWorkflow(workflow_id)
    QCoreApplication.processEvents()
    try:
        find("authorizeWorkflow").click()
        QCoreApplication.processEvents()
        assert find("workflowExecutionConfirmation").property("visible") is True
        find("confirmWorkflowExecution").click()
        QCoreApplication.processEvents()
        assert adapter._service.get_workflow(workflow_id)["authorized_version"] == 1

        find("prepareManualWorkflowRun").click()
        QCoreApplication.processEvents()
        assert find("workflowExecutionConfirmation").property("visible") is True
        find("confirmWorkflowExecution").click()
        wait_for_runner()
        run_id = adapter.current_run_id
        assert run_id and adapter.display_run_state(run_id) == "approval_blocked"
        assert find("workflowPendingApproval").property("visible") is True

        find("approveWorkflowWorkspaceStep").click()
        QCoreApplication.processEvents()
        assert find("workflowApprovalConfirmation").property("visible") is True
        find("confirmWorkflowApproval").click()
        wait_for_runner()
        assert adapter.display_run_state(run_id) == "failed"
        assert adapter.execution_unresolved is False
        assert find("workflowPendingApproval").property("visible") is False
        target = None
        # Keep a copy of the approved preview's child identity from V1 facts.
        approvals = adapter.store.connection.execute(
            "SELECT target_json FROM workflow_approvals WHERE run_id=? ORDER BY requested_at_utc",
            (run_id,),
        ).fetchall()
        assert len(approvals) == 1
        target = json.loads(str(approvals[0]["target_json"]))
    finally:
        window.close()
        QCoreApplication.processEvents()
        engine.clearComponentCache()
        engine.deleteLater()
        QCoreApplication.processEvents()

    reader_type = type(session.core.tasks.store)
    reader = reader_type(session.core.isolated_database_path)
    try:
        # Use a TaskService bound to the independent reader for service reads.
        from super_brain.tasking import TaskService
        from super_brain.workflow import WorkflowService
        service = WorkflowService(reader, TaskService(reader, sample_interval_seconds=10))
        run = service.run(run_id)
        assert run is not None and run["workflow_version"] == 1
        assert run["source_kind"] == "manual"
        # The bridge clears its in-memory worker result on thread completion;
        # the independent V1 SQLite row is the authoritative final state.
        assert run["state"] == "failed"
        assert [step["step"]["type"] for step in run["steps"]] == [
            "device_status", "diagnostic_summary", "workspace_check", "approval", "workspace_launch",
        ]
        assert run["steps"][3]["state"] == "completed"
        assert run["steps"][4]["state"] == "failed"

        rows = reader.connection.execute(
            "SELECT run_id,state FROM workspace_runs WHERE workspace_id=? ORDER BY created_at_utc,run_id",
            (workspace_id,),
        ).fetchall()
        assert any(str(row["run_id"]) == target["preview_run_id"] and row["state"] == "cancelled"
                   for row in rows)
        launched = []
        for row in rows:
            for item in reader.workspace_run_items(str(row["run_id"])):
                if item["child_task_id"]:
                    task = reader.connection.execute(
                        "SELECT status,result_json FROM tasks WHERE task_id=?", (item["child_task_id"],),
                    ).fetchone()
                    if task and task["result_json"]:
                        facts = json.loads(str(task["result_json"]))
                        if facts.get("process_id"):
                            launched.append((row, item, task, facts))
        assert len(launched) == 1
        workspace_run, item, task, facts = launched[0]
        assert int(facts["process_id"]) > 0
        assert facts["launch_request"] == "submitted"
        assert facts["process_confirmed_running"] is False
        assert facts["exit_code"] == 0
        assert task["status"] == "failed"
        assert workspace_run["state"] == "partial_failure"
        assert int(item["request_submitted"]) == 1
        assert int(item["process_confirmed_running"]) == 0
        events = service.events(run_id)
        assert any(event["event_name"] == "approval_approved" for event in events)
        assert any(event["event_name"] == "step_execution_started" for event in events)
        assert reader.connection.execute(
            "SELECT COUNT(*) FROM workflow_runs WHERE source_kind='automation'",
        ).fetchone()[0] == 0
    finally:
        reader.close()


def test_automation_v2_action_gate_does_not_dispatch_workflows(linked_session):
    _root, session, _workflow = linked_session
    from domain.automation_rule_lab import AutomationRuleLabAdapter

    adapter = AutomationRuleLabAdapter(
        session.core.tasks, session.core.tasks.store, manual_run_enabled=True,
    )
    try:
        assert not adapter.set_draft_action_type("start_workflow")
        assert "拒绝" in adapter.status
        assert session.core.tasks.store.connection.execute(
            "SELECT COUNT(*) FROM workflow_runs",
        ).fetchone()[0] == 0
    finally:
        assert adapter.close()


def test_workflow_center_search_category_and_copy_are_isolated_until_confirmation(linked_session):
    _root, session, adapter = linked_session
    assert adapter.begin_new()
    adapter.set_draft_name("本地诊断记录")
    adapter.set_draft_description("本地只读摘要")
    assert adapter.set_draft_steps([
        {"id": "device", "type": "device_status"},
        {"id": "diagnostic", "type": "diagnostic_summary"},
    ])
    assert adapter.validate_draft(), adapter.status
    intent = adapter.prepare_save()
    assert intent and adapter.confirm_intent(intent), adapter.status
    local_id = adapter.selected_workflow_id

    workspace_id = str(session.fixture["workspace_id"])
    workspace_id_workflow = _create_workspace_flow(adapter, workspace_id, "审批启动记录")
    assert adapter.refresh()

    assert callable(getattr(adapter, "set_search_query", None)), "工作流列表缺少本地搜索"
    assert callable(getattr(adapter, "set_category_filter", None)), "工作流列表缺少分类筛选"
    assert callable(getattr(adapter, "begin_copy_selected", None)), "工作流列表缺少安全复制入口"

    assert adapter.set_search_query("诊断记录")
    assert [row["workflow_id"] for row in adapter.list_items()] == [local_id]
    assert adapter.set_search_query("")
    assert adapter.set_category_filter("combined")
    assert [row["workflow_id"] for row in adapter.list_items()] == [workspace_id_workflow]
    assert adapter.set_category_filter("all")

    assert adapter.select_workflow(local_id)
    before = adapter.store.connection.execute(
        "SELECT COUNT(*) FROM workflows WHERE deleted_at_utc IS NULL"
    ).fetchone()[0]
    assert adapter.begin_copy_selected(), adapter.status
    assert adapter.selected_workflow_id == ""
    assert adapter.draft_name == "本地诊断记录（副本）"
    assert [step["type"] for step in adapter.draft_steps] == [
        "device_status", "diagnostic_summary",
    ]
    assert adapter.store.connection.execute(
        "SELECT COUNT(*) FROM workflows WHERE deleted_at_utc IS NULL"
    ).fetchone()[0] == before

    assert adapter.validate_draft(), adapter.status
    intent = adapter.prepare_save()
    assert intent and adapter.confirm_intent(intent), adapter.status
    copied_id = adapter.selected_workflow_id
    assert copied_id and copied_id != local_id
    copied = adapter._service.get_workflow(copied_id)
    assert copied is not None and copied["version"] == 1
    assert not bool(copied["enabled"]) and copied["authorized_version"] is None


def test_personal_skill_materialization_enters_manual_workflow_only_after_independent_authorization(linked_session):
    _root, session, adapter = linked_session
    from domain.personal_skill_lab import PersonalSkillLabAdapter
    from domain.workspace_coordination import WorkspaceCoordinator

    coordinator = WorkspaceCoordinator(
        session.core.editor, session.plan_adapter, session.history,
    )
    skills = PersonalSkillLabAdapter.create_persistent(
        session.core, session.execution, coordinator,
    )
    assert skills.create_workflow_card(
        "device_info", "隔离设备信息模板", "生成固定只读工作流定义。",
    ), skills.status
    skill = next(row for row in skills.cards if row["name"] == "隔离设备信息模板")
    assert skills.set_enabled(skill["token"], True), skills.status
    skill = next(row for row in skills.cards if row["name"] == "隔离设备信息模板")
    skills.set_page_active(True)
    assert adapter.refresh(), adapter.status
    before_workflow_ids = {row["workflow_id"] for row in adapter.list_items()}
    before = int(session.core.tasks.store.connection.execute(
        "SELECT COUNT(*) FROM workflow_runs",
    ).fetchone()[0])
    preview = skills.prepare_invocation(skill["token"], "技能生成的隔离工作流")
    assert preview and preview["kind"] == "workflow", skills.status
    assert skills.confirm_invocation(str(preview["token"])), skills.status

    assert adapter.refresh(), adapter.status
    generated_rows = [row for row in adapter.list_items()
                      if row["workflow_id"] not in before_workflow_ids
                      and row["name"] == "技能生成的隔离工作流"]
    assert len(generated_rows) == 1
    generated = generated_rows[0]
    generated_id = str(generated["workflow_id"])
    assert generated["version"] == 1 and generated["enabled"] is False
    assert generated["authorized"] is False
    assert int(session.core.tasks.store.connection.execute(
        "SELECT COUNT(*) FROM workflow_runs",
    ).fetchone()[0]) == before
    assert int(session.core.tasks.store.connection.execute(
        "SELECT COUNT(*) FROM workspace_runs",
    ).fetchone()[0]) == 0

    # Template generation is not execution permission. The workflow center
    # grants a separate version-bound authorization and manual run confirmation.
    assert adapter.select_workflow(generated_id)
    run_id = _enable_and_start(adapter, generated_id)
    from domain.workflow_manual_run import ApprovedWorkflowRunner

    result = ApprovedWorkflowRunner(
        adapter.database_path, cross_module_enabled=True,
        launcher=session.execution.make_workflow_launcher(),
    ).run_to_checkpoint(run_id)
    assert result["state"] == "completed", result
    assert adapter.record_runner_result(run_id, result), adapter.status
    from super_brain.workflow import WorkflowService

    reader = type(session.core.tasks.store)(session.core.isolated_database_path)
    try:
        from super_brain.tasking import TaskService

        independent = WorkflowService(reader, TaskService(reader, sample_interval_seconds=10))
        run = independent.run(run_id)
        assert run is not None and run["source_kind"] == "manual"
        assert run["workflow_version"] == 1 and run["state"] == "completed"
        assert all(step["state"] == "completed" for step in run["steps"])
        definition_row = reader.connection.execute(
            "SELECT definition_json FROM workflow_versions WHERE workflow_id=? AND version=1",
            (generated_id,),
        ).fetchone()
        assert definition_row is not None
        definition = json.loads(str(definition_row["definition_json"]))
        assert [step["type"] for step in definition["steps"]] == [
            "device_status", "diagnostic_summary",
        ]
    finally:
        reader.close()


def test_workflow_center_qml_exposes_search_category_and_copies_only_to_draft(linked_session):
    _root, session, adapter = linked_session
    from PySide6.QtCore import QCoreApplication, QObject, QUrl
    from PySide6.QtQml import QQmlApplicationEngine, QQmlComponent
    from PySide6.QtQuickControls2 import QQuickStyle
    from workflow_center_bridge import WorkflowCenterBridge

    assert adapter.begin_new()
    adapter.set_draft_name("界面复制来源")
    adapter.set_draft_description("仅用于验证工作流中心的 QML 搜索与复制入口。")
    assert adapter.set_draft_steps([
        {"id": "device", "type": "device_status"},
        {"id": "diagnostic", "type": "diagnostic_summary"},
    ])
    assert adapter.validate_draft(), adapter.status
    intent = adapter.prepare_save()
    assert intent and adapter.confirm_intent(intent), adapter.status
    workflow_id = adapter.selected_workflow_id
    assert adapter.select_workflow(workflow_id)

    QQuickStyle.setStyle("Basic")
    bridge = WorkflowCenterBridge(adapter)
    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty("workflowCenter", bridge)
    engine.addImportPath(str(APP_ROOT / "qml"))
    component = QQmlComponent(engine)
    source = '''
import QtQuick
import QtQuick.Window
import "pages"
Window { width: 900; height: 650; visible: true; WorkflowCenterPage { anchors.fill: parent } }
'''
    component.setData(
        source.encode("utf-8"),
        QUrl.fromLocalFile(str(APP_ROOT / "qml" / "workflow-center-p12-test.qml")),
    )
    window = component.create()
    assert window is not None, " | ".join(error.toString() for error in component.errors())
    QCoreApplication.processEvents()
    try:
        controls = {item.objectName(): item for item in window.findChildren(QObject)
                    if item.objectName() in {
                        "workflowSearch", "workflowCategory", "copySelectedWorkflow",
                        "loadDeviceHealthWorkflowExample",
                        "loadLocalHealthFollowupWorkflowExample",
                    }}
        assert set(controls) == {
            "workflowSearch", "workflowCategory", "copySelectedWorkflow",
            "loadDeviceHealthWorkflowExample", "loadLocalHealthFollowupWorkflowExample",
        }
        assert bool(controls["copySelectedWorkflow"].property("visible"))
        before = int(session.core.tasks.store.connection.execute(
            "SELECT COUNT(*) FROM workflows WHERE deleted_at_utc IS NULL",
        ).fetchone()[0])
        controls["copySelectedWorkflow"].click()
        QCoreApplication.processEvents()
        assert adapter.dirty
        assert adapter.draft_name == "界面复制来源（副本）"
        assert int(session.core.tasks.store.connection.execute(
            "SELECT COUNT(*) FROM workflows WHERE deleted_at_utc IS NULL",
        ).fetchone()[0]) == before
        assert bridge.cancelDraft()

        assert bridge.beginNew()
        QCoreApplication.processEvents()
        assert adapter.can_load_offline_example
        assert bridge.canLoadOfflineExample
        assert bool(controls["loadDeviceHealthWorkflowExample"].property("visible"))
        controls["loadDeviceHealthWorkflowExample"].click()
        QCoreApplication.processEvents()
        assert adapter.draft_name == "设备健康巡查"
        assert [step["type"] for step in adapter.draft_steps] == [
            "device_status", "diagnostic_summary", "execution_summary",
        ]
        assert adapter.validate_draft(), adapter.status
        assert int(session.core.tasks.store.connection.execute(
            "SELECT COUNT(*) FROM workflows WHERE deleted_at_utc IS NULL",
        ).fetchone()[0]) == before
        assert bridge.cancelDraft()

        assert bridge.beginNew()
        QCoreApplication.processEvents()
        assert adapter.can_load_offline_example
        assert bridge.canLoadOfflineExample
        controls["loadLocalHealthFollowupWorkflowExample"].click()
        QCoreApplication.processEvents()
        assert adapter.draft_name == "健康巡查并记录本地跟进"
        assert [step["type"] for step in adapter.draft_steps] == [
            "device_status", "diagnostic_summary", "record_event", "execution_summary",
        ]
        assert adapter.validate_draft(), adapter.status
        save_token = adapter.prepare_save()
        assert save_token and adapter.confirm_intent(save_token), adapter.status
        workflow_id = adapter.selected_workflow_id
        saved = adapter._service.get_workflow(workflow_id)
        assert saved is not None and not bool(saved["enabled"])
        assert saved["authorized_version"] is None
        run_id = _enable_and_start(adapter, workflow_id)

        from domain.workflow_manual_run import ApprovedWorkflowRunner
        from super_brain.tasking import TaskService
        from super_brain.workflow import WorkflowService

        runner_result = ApprovedWorkflowRunner(adapter.database_path).run_to_checkpoint(run_id)
        assert runner_result["state"] == "completed", runner_result
        assert adapter.record_runner_result(run_id, runner_result), adapter.status

        reader = type(session.core.tasks.store)(session.core.isolated_database_path)
        try:
            read_tasks = TaskService(reader, sample_interval_seconds=10)
            read_service = WorkflowService(reader, read_tasks)
            run = read_service.run(run_id)
            assert run is not None and run["state"] == "completed"
            assert [step["step_type"] for step in run["steps"]] == [
                "device_status", "diagnostic_summary", "record_event", "execution_summary",
            ]
            activity = reader.connection.execute(
                "SELECT activity_type, title, content FROM workflow_activities "
                "WHERE run_id=? AND step_id='followup'", (run_id,),
            ).fetchone()
            assert activity is not None
            assert activity["activity_type"] == "record_event"
            assert activity["title"] == "健康巡查已执行"
            assert activity["content"].startswith("本地规则巡查完成")
            assert int(reader.connection.execute(
                "SELECT COUNT(*) FROM workflow_runs WHERE run_id=?", (run_id,),
            ).fetchone()[0]) == 1
        finally:
            reader.close()
        assert int(session.core.tasks.store.connection.execute(
            "SELECT COUNT(*) FROM workflows WHERE deleted_at_utc IS NULL",
        ).fetchone()[0]) == before + 1
    finally:
        window.close()
        QCoreApplication.processEvents()
        engine.deleteLater()
        QCoreApplication.processEvents()
        if adapter.dirty and not adapter.unresolved:
            assert adapter.cancel_draft(), adapter.status


@pytest.mark.parametrize("linked_session", ["smoke"], indirect=True)
def test_approved_workspace_workflow_completes_through_v1_and_reads_process_facts(linked_session):
    _root, session, adapter = linked_session
    workspace_id = str(session.fixture["workspace_id"])
    workflow_id = _create_workspace_flow(adapter, workspace_id, "完整工作空间审批闭环")
    run_id = _enable_and_start(adapter, workflow_id)
    pending, _target = _reach_approval(session, adapter, run_id)

    assert adapter.decide_approval(
        str(pending["approval_id"]), run_id, str(pending["plan_version"]), True,
    ), adapter.pending_approval_status
    assert adapter.execution_unresolved is False
    assert adapter.can_resume_approved_run

    from domain.workflow_manual_run import ApprovedWorkflowRunner

    result = ApprovedWorkflowRunner(
        adapter.database_path, cross_module_enabled=True,
        launcher=session.execution.make_workflow_launcher(),
    ).run_to_checkpoint(run_id)
    assert result["state"] == "completed", result
    assert adapter.record_runner_result(run_id, result), adapter.status

    reader_type = type(session.core.tasks.store)
    reader = reader_type(session.core.isolated_database_path)
    process_id = 0
    try:
        from super_brain.tasking import TaskService
        from super_brain.workflow import WorkflowService

        service = WorkflowService(reader, TaskService(reader, sample_interval_seconds=10))
        run = service.run(run_id)
        assert run is not None and run["state"] == "completed"
        assert run["source_kind"] == "manual" and run["workflow_version"] == 1
        assert all(step["state"] == "completed" for step in run["steps"])
        events = service.events(run_id)
        assert any(event["event_name"] == "approval_approved" for event in events)

        launched = []
        for row in reader.workspace_runs(limit=20):
            if row["workspace_id"] != workspace_id or row["state"] != "completed":
                continue
            for item in reader.workspace_run_items(row["run_id"]):
                if not item["child_task_id"]:
                    continue
                task = reader.connection.execute(
                    "SELECT status,result_json FROM tasks WHERE task_id=?", (item["child_task_id"],),
                ).fetchone()
                if task and task["result_json"]:
                    facts = json.loads(str(task["result_json"]))
                    if facts.get("process_id"):
                        launched.append((row, item, task, facts))
        assert len(launched) == 1
        workspace_run, item, task, facts = launched[0]
        process_id = int(facts["process_id"])
        assert process_id > 0
        session._p12_processes.append(process_id)
        assert facts.get("process_confirmed_running") is True, facts
        assert facts["launch_request"] == "submitted"
        assert task["status"] == "completed" and workspace_run["state"] == "completed"
        assert int(item["request_submitted"]) == 1
        assert int(item["process_confirmed_running"]) == 1
        assert reader.connection.execute(
            "SELECT COUNT(*) FROM workflow_runs WHERE source_kind='automation'",
        ).fetchone()[0] == 0
        assert reader.connection.execute("SELECT COUNT(*) FROM workflow_runs").fetchone()[0] == 1
        process_facts = session.execution._process_facts(process_id)
        target_id = int(item["target_id"])
        record = session.registration._record(target_id)
        assert process_facts is not None and process_facts.get("active") is True
        assert os.path.normcase(os.path.normpath(str(process_facts.get("image_path")))) == os.path.normcase(
            os.path.normpath(str(record["path"]))
        )
    finally:
        reader.close()

    # The fixed test process exits naturally. Never terminate it to clean the fixture.
    from PySide6.QtTest import QTest

    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        facts = session.execution._process_facts(process_id)
        if facts is not None and facts.get("active") is False:
            break
        QTest.qWait(100)
    else:
        raise AssertionError("fixed harmless test target did not exit naturally; isolated resources retained")
