"""Exact FUNCTION-CLOSURE02 tests: isolated, disabled V1 workflow definitions only."""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys

import pytest
from PySide6.QtCore import QObject, QCoreApplication, QEvent, QUrl, Qt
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
def workflow_lab():
    from workspace_core_bridge import create_isolated_bridge
    from domain.workflow_center_lab import WorkflowCenterLabAdapter
    from workflow_center_bridge import WorkflowCenterBridge

    core = create_isolated_bridge(REPOSITORY_ROOT)
    adapter = WorkflowCenterLabAdapter.create_isolated(core)
    core.register_resource_closer(adapter.close)
    bridge = WorkflowCenterBridge(adapter)
    try:
        yield core, adapter, bridge
    finally:
        if adapter.unresolved:
            assert adapter.review_unresolved()
        if adapter.has_pending:
            assert adapter.cancel_intent(adapter._pending["token"])
        if adapter.dirty:
            assert adapter.cancel_draft()
        assert adapter.prepare_close() is True
        assert adapter.close() is True
        core.close()


def _counts(store):
    return {
        table: int(store.connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
        for table in ("workflows", "workflow_versions", "workflow_config_events",
                      "workflow_runs", "workspace_runs")
    }


def _begin(adapter, name="隔离只读工作流"):
    assert adapter.begin_new()
    adapter.set_draft_name(name)
    adapter.set_draft_description("仅保存受限只读步骤，不会运行。")


def _confirm(adapter, name="隔离只读工作流"):
    if not adapter.dirty:
        _begin(adapter, name)
    token = adapter.prepare_save()
    assert token
    assert adapter.confirm_intent(token)
    return adapter.selected_workflow_id


def _app_window(qapp, core, workflow_bridge, shell=None, command_nav=None):
    from command_nav_bridge import CommandNavigationBridge
    from plan_preview_bridge import PlanPreviewBridge
    from shell_bridge import ShellBridge
    from workspace_history_bridge import WorkspaceHistoryBridge

    shell = shell or ShellBridge(session_mode="isolated_workflowlab")
    if command_nav is None:
        command_nav = CommandNavigationBridge(workspace_core=core, shell=shell)
    engine = QQmlApplicationEngine()
    context = engine.rootContext()
    context.setContextProperty("shell", shell)
    context.setContextProperty("workspaceCore", core)
    context.setContextProperty("commandNav", command_nav)
    context.setContextProperty("planPreview", PlanPreviewBridge())
    context.setContextProperty("workspaceHistory", WorkspaceHistoryBridge())
    context.setContextProperty("workflowCenter", workflow_bridge)
    engine.addImportPath(str(APP_ROOT / "qml"))
    engine.load(QUrl.fromLocalFile(str(APP_ROOT / "qml" / "App.qml")))
    assert engine.rootObjects(), "App.qml did not create the application window"
    window = engine.rootObjects()[0]
    window.show()
    QCoreApplication.processEvents()
    return engine, window, shell, command_nav


def _qml_item(root, name):
    item = root.findChild(QObject, name)
    if item is not None:
        return item
    stack = [root.contentItem()]
    while stack:
        current = stack.pop()
        if current.objectName() == name:
            return current
        stack.extend(current.childItems())
    raise AssertionError(f"QML item not found: {name}")


def _destroy_app(engine, window):
    if window.isVisible():
        window.close()
    QCoreApplication.processEvents()
    engine.clearComponentCache()
    engine.deleteLater()
    QCoreApplication.processEvents()


def _command_nav_for_core(core, shell):
    from super_brain.automation import WorkspaceService
    from super_brain.quick_commands import QuickCommandService
    from command_nav_bridge import CommandNavigationBridge
    from domain.command_navigation import CommandNavigation
    from domain.workspace_core import WorkspaceEditor, WorkspaceRepository

    service = WorkspaceService(core.tasks)
    first = service.create_workspace("合成导航目标", "固定合成说明", [])
    repository = WorkspaceRepository(core.tasks.store, service)
    editor = WorkspaceEditor(repository)
    assert editor.select_workspace(first)
    navigator = CommandNavigation(QuickCommandService(core.tasks), repository, editor)
    return CommandNavigationBridge(navigator, core, shell)


def _install_workflow_guard(shell, bridge):
    import main

    install = getattr(main, "install_workflow_navigation_guard", None)
    if callable(install):
        install(shell, bridge)
    else:
        # Baseline contract: only UNKNOWN is guarded, exposing draft/pending bypasses.
        shell.add_navigation_guard(
            lambda: not (shell.currentPage == "workflow-center" and bridge.unresolved)
        )


def test_close_preflight_blocks_unknown_pending_and_dirty_until_explicit_resolution(workflow_lab):
    core, adapter, _bridge = workflow_lab
    assert adapter.prepare_close() is True
    _begin(adapter)
    assert adapter.dirty
    assert adapter.prepare_close() is False
    assert adapter.close() is False
    assert adapter.enabled
    assert adapter.cancel_draft()

    _begin(adapter)
    token = adapter.prepare_save()
    assert token
    assert adapter.has_pending
    assert adapter.prepare_close() is False
    assert adapter.close() is False
    assert adapter._pending is not None and adapter._pending["token"] == token
    assert Path(core.isolated_database_path).is_file()
    assert adapter.cancel_intent(token)
    assert adapter.cancel_draft()
    assert adapter.prepare_close() is True
    assert adapter.close() is True


def test_qml_close_unknown_stays_open_until_readonly_review_then_closes(qapp, workflow_lab, monkeypatch):
    core, adapter, bridge = workflow_lab
    from shell_bridge import ShellBridge

    shell = ShellBridge(session_mode="isolated_workflowlab")
    _install_workflow_guard(shell, bridge)
    assert shell.navigate("workflow-center")
    _begin(adapter)
    token = adapter.prepare_save()
    original = adapter._service.create_workflow

    def commit_then_raise(*args, **kwargs):
        original(*args, **kwargs)
        raise RuntimeError("injected post-write response loss")

    monkeypatch.setattr(adapter._service, "create_workflow", commit_then_raise)
    assert not adapter.confirm_intent(token)
    assert adapter.unresolved
    engine, window, _shell, _command_nav = _app_window(qapp, core, bridge, shell=shell)
    try:
        window.close()
        QCoreApplication.processEvents()
        dialog = _qml_item(window, "unresolvedLabCloseDialog")
        assert window.isVisible()
        assert bool(dialog.property("visible"))
        assert Path(core.isolated_database_path).is_file()
        assert adapter.unresolved

        _qml_item(window, "retryLabCloseVerification").click()
        QCoreApplication.processEvents()
        QTest.qWait(20)
        assert not adapter.unresolved
        assert not window.isVisible()
        assert _counts(adapter.store)["workflows"] == 1
        assert _counts(adapter.store)["workflow_runs"] == 0
    finally:
        if adapter.unresolved:
            assert adapter.review_unresolved()
        _destroy_app(engine, window)


def test_qml_dirty_draft_close_requires_continue_or_explicit_discard(qapp, workflow_lab):
    core, adapter, bridge = workflow_lab
    from shell_bridge import ShellBridge

    shell = ShellBridge(session_mode="isolated_workflowlab")
    _install_workflow_guard(shell, bridge)
    assert shell.navigate("workflow-center")
    _begin(adapter)
    engine, window, _shell, _command_nav = _app_window(qapp, core, bridge, shell=shell)
    try:
        before = _counts(adapter.store)
        window.close()
        QCoreApplication.processEvents()
        dialog = _qml_item(window, "workflowDraftCloseDialog")
        assert window.isVisible() and bool(dialog.property("visible"))
        assert adapter.dirty and _counts(adapter.store) == before

        _qml_item(window, "continueWorkflowClose").click()
        QCoreApplication.processEvents()
        assert window.isVisible() and adapter.dirty

        window.close()
        QCoreApplication.processEvents()
        _qml_item(window, "discardWorkflowDraftAndClose").click()
        QCoreApplication.processEvents()
        QTest.qWait(20)
        assert not adapter.dirty
        assert _counts(adapter.store) == before
        assert not window.isVisible()
    finally:
        if adapter.dirty and not adapter.unresolved:
            assert adapter.cancel_draft()
        _destroy_app(engine, window)


def test_qml_pending_preview_close_requires_explicit_cancel_before_draft_choice(qapp, workflow_lab):
    core, adapter, bridge = workflow_lab
    from shell_bridge import ShellBridge

    shell = ShellBridge(session_mode="isolated_workflowlab")
    _install_workflow_guard(shell, bridge)
    assert shell.navigate("workflow-center")
    engine, window, _shell, _command_nav = _app_window(qapp, core, bridge, shell=shell)
    try:
        _begin(adapter)
        page = _qml_item(window, "workflowCenterPage")
        assert page.prepareSavePreview()
        token = adapter._pending["token"]
        before = _counts(adapter.store)
        window.close()
        QCoreApplication.processEvents()
        dialog = _qml_item(window, "workflowPendingCloseDialog")
        assert window.isVisible() and bool(dialog.property("visible"))
        assert adapter._pending is not None and adapter._pending["token"] == token
        assert _counts(adapter.store) == before

        _qml_item(window, "cancelWorkflowPreviewAndClose").click()
        QCoreApplication.processEvents()
        draft_dialog = _qml_item(window, "workflowDraftCloseDialog")
        assert not adapter.has_pending and adapter.dirty
        assert window.isVisible() and bool(draft_dialog.property("visible"))
        assert _counts(adapter.store) == before

        _qml_item(window, "discardWorkflowDraftAndClose").click()
        QCoreApplication.processEvents()
        QTest.qWait(20)
        assert not adapter.dirty and not window.isVisible()
        assert _counts(adapter.store) == before
    finally:
        if adapter.has_pending:
            assert adapter.cancel_intent(adapter._pending["token"])
        if adapter.dirty and not adapter.unresolved:
            assert adapter.cancel_draft()
        _destroy_app(engine, window)


def test_shell_ctrl_k_and_source_return_cannot_bypass_workflow_leave_guard(qapp, workflow_lab):
    core, adapter, bridge = workflow_lab
    from shell_bridge import ShellBridge

    shell = ShellBridge(session_mode="isolated_workflowlab")
    command_nav = _command_nav_for_core(core, shell)
    _install_workflow_guard(shell, bridge)
    engine, window, _shell, command_nav = _app_window(
        qapp, core, bridge, shell=shell, command_nav=command_nav,
    )
    try:
        assert shell.navigate("workflow-center")
        _begin(adapter)
        before = _counts(adapter.store)

        assert not shell.navigate("settings")
        QCoreApplication.processEvents()
        ordinary = _qml_item(window, "workflowDraftNavigationDialog")
        assert bool(ordinary.property("visible"))
        assert shell.currentPage == "workflow-center" and adapter.dirty
        _qml_item(window, "continueWorkflowNavigation").click()
        QCoreApplication.processEvents()
        assert shell.currentPage == "workflow-center" and adapter.dirty
        assert _counts(adapter.store) == before

        assert shell.navigate("settings") is False
        QCoreApplication.processEvents()
        assert bool(_qml_item(window, "workflowDraftNavigationDialog").property("visible"))
        _qml_item(window, "discardWorkflowDraftAndNavigate").click()
        QCoreApplication.processEvents()
        QTest.qWait(20)
        assert not adapter.dirty and shell.currentPage == "settings"
        assert _counts(adapter.store) == before

        assert shell.navigate("home")
        QTest.keyClick(window, Qt.Key_K, Qt.ControlModifier)
        QCoreApplication.processEvents()
        assert command_nav.paletteOpen
        command_nav.updateQuery("合成导航目标")
        assert command_nav.resultCount == 1
        command_nav.selectResult(0)
        command_nav.confirmSelection()
        QCoreApplication.processEvents()
        assert shell.currentPage == "workspace" and command_nav.returnAvailable

        assert shell.navigate("workflow-center")
        _begin(adapter, "来源返回隔离草稿")
        command_nav.returnToSearch()
        QCoreApplication.processEvents()
        assert shell.currentPage == "workflow-center" and adapter.dirty
        assert bool(_qml_item(window, "workflowDraftNavigationDialog").property("visible"))
        _qml_item(window, "discardWorkflowDraftAndNavigate").click()
        QCoreApplication.processEvents()
        QTest.qWait(20)
        assert shell.currentPage == "home" and command_nav.paletteOpen
        assert not adapter.dirty
        assert _counts(adapter.store) == before

        command_nav.closePalette()
        assert shell.navigate("workflow-center")
        _begin(adapter, "CtrlK 隔离草稿")
        QTest.keyClick(window, Qt.Key_K, Qt.ControlModifier)
        QCoreApplication.processEvents()
        assert command_nav.paletteOpen
        command_nav.updateQuery("合成导航目标")
        assert command_nav.resultCount == 1
        command_nav.selectResult(0)
        command_nav.confirmSelection()
        QCoreApplication.processEvents()
        assert shell.currentPage == "workflow-center" and adapter.dirty
        assert bool(_qml_item(window, "workflowDraftNavigationDialog").property("visible"))
        _qml_item(window, "discardWorkflowDraftAndNavigate").click()
        QCoreApplication.processEvents()
        QTest.qWait(20)
        assert shell.currentPage == "workspace"
        assert command_nav.selectedWorkspaceId
        assert not adapter.dirty
        assert _counts(adapter.store) == before
    finally:
        if adapter.has_pending:
            assert adapter.cancel_intent(adapter._pending["token"])
        if adapter.dirty and not adapter.unresolved:
            assert adapter.cancel_draft()
        _destroy_app(engine, window)


def test_workflow_lab_requires_isolation_and_excludes_every_other_lab():
    from main import resolve_session_mode

    with pytest.raises(ValueError, match="isolated"):
        resolve_session_mode(isolated_db=False, plan_lab=False, workflow_lab=True)
    assert resolve_session_mode(isolated_db=True, plan_lab=False, workflow_lab=True) == "isolated_workflowlab"
    for other in ("plan_lab", "file_lab", "device_lab", "app_lab", "window_lab",
                  "knowledge_lab", "skill_lab", "automation_lab"):
        kwargs = {"isolated_db": True, "plan_lab": False, "workflow_lab": True, other: True}
        with pytest.raises(ValueError, match="mutually exclusive"):
            resolve_session_mode(**kwargs)
    assert resolve_session_mode(isolated_db=False, plan_lab=False) == "demo"


def test_adapter_uses_real_v1_service_and_only_isolated_workflow_registration(workflow_lab):
    core, adapter, _bridge = workflow_lab
    assert adapter._service.__class__.__module__ == "super_brain.workflow"
    skill = core.tasks.store.get_skill("workflow.engine")
    assert skill is not None and bool(skill["enabled"])
    assert adapter.database_path.is_relative_to(Path(core.isolated_root).resolve())
    assert adapter.list_items() == []
    assert adapter.refresh() is True


def test_preview_cancel_and_replay_have_zero_configuration_or_run_writes(workflow_lab):
    _core, adapter, _bridge = workflow_lab
    _begin(adapter)
    before = _counts(adapter.store)
    token = adapter.prepare_save()
    assert token
    assert _counts(adapter.store) == before
    assert adapter.cancel_intent(token)
    assert _counts(adapter.store) == before
    assert not adapter.confirm_intent(token)
    assert _counts(adapter.store) == before


def test_create_persists_disabled_definition_versions_events_and_independent_readback(workflow_lab):
    core, adapter, _bridge = workflow_lab
    before = _counts(adapter.store)
    workflow_id = _confirm(adapter)
    from super_brain.storage import LocalStore
    from super_brain.workflow import WorkflowService

    second_store = LocalStore(core.isolated_database_path)
    try:
        second = WorkflowService(second_store)
        row = second.get_workflow(workflow_id)
        assert row is not None
        assert row["name"] == "隔离只读工作流" and row["version"] == 1
        assert row["enabled"] == 0 and row["authorized_version"] is None
        assert row["definition"] == {
            "on_failure": "stop",
            "steps": [
                {"id": "step_01", "type": "device_status"},
                {"id": "step_02", "type": "diagnostic_summary"},
            ],
        }
        assert [entry["version"] for entry in second.definition_versions(workflow_id)] == [1]
        event = second_store.connection.execute(
            "SELECT workflow_version,event_name FROM workflow_config_events WHERE workflow_id=?",
            (workflow_id,),
        ).fetchone()
        assert tuple(event) == (1, "created")
        after = _counts(second_store)
        assert after == {
            "workflows": before["workflows"] + 1,
            "workflow_versions": before["workflow_versions"] + 1,
            "workflow_config_events": before["workflow_config_events"] + 1,
            "workflow_runs": before["workflow_runs"],
            "workspace_runs": before["workspace_runs"],
        }
    finally:
        second_store.close()


def test_edit_increments_version_and_stale_preview_cannot_overwrite_newer_version(workflow_lab, monkeypatch):
    core, adapter, _bridge = workflow_lab
    workflow_id = _confirm(adapter)
    unrelated_id = _confirm(adapter, "无关事件水位工作流")
    assert adapter.select_workflow(workflow_id)
    from super_brain.workflow import WorkflowService
    external = WorkflowService(core.tasks.store, core.tasks)
    # A lifecycle event for another workflow must not invalidate this editor.
    external.set_workflow_enabled(unrelated_id, True, 1, user_confirmed=True)
    external.set_workflow_enabled(unrelated_id, False, 1, user_confirmed=True)
    assert adapter.select_workflow(workflow_id)
    adapter.set_draft_name("V2正式版本")
    version_two = adapter.prepare_save()
    assert version_two
    before_active_transaction = _counts(core.tasks.store)
    core.tasks.store.connection.execute("BEGIN IMMEDIATE")
    assert not adapter.confirm_intent(version_two)
    assert core.tasks.store.connection.in_transaction
    core.tasks.store.connection.rollback()
    assert not adapter.unresolved and adapter._retained_configuration_store is None
    assert _counts(core.tasks.store) == before_active_transaction
    assert adapter.dirty and adapter.draft_name == "V2正式版本"
    version_two = adapter.prepare_save()
    assert version_two
    callback_changes = []

    def synchronous_v1_observer():
        if callback_changes:
            return
        callback_changes.append("ran")
        external.set_workflow_enabled(unrelated_id, True, 1, user_confirmed=True)
        external.set_workflow_enabled(unrelated_id, False, 1, user_confirmed=True)

    unsubscribe = core.tasks.store.subscribe_scenario_target_changes(synchronous_v1_observer)
    try:
        assert adapter.confirm_intent(version_two)
    finally:
        unsubscribe()
    assert callback_changes == ["ran"]
    assert adapter.selected_version == 2
    adapter.set_draft_name("本地旧草稿")
    token = adapter.prepare_save()
    assert token
    assert external.update_workflow(
        workflow_id, 2, "外部版本", "并发变更", adapter._selected["definition"]
    ) == 3
    assert not adapter.confirm_intent(token)
    row = external.get_workflow(workflow_id)
    assert row["version"] == 3 and row["name"] == "外部版本"
    assert row["enabled"] == 0 and row["authorized_version"] is None
    assert adapter.status.startswith("确认预览已过期")
    assert adapter.dirty and adapter.draft_name == "本地旧草稿"
    assert adapter.selected_workflow_id == workflow_id
    assert adapter.selected_detail["version"] == 3
    assert adapter.can_edit_selected is False
    assert _counts(core.tasks.store)["workflow_runs"] == 0

    # Explicitly discard the stale draft and reload the latest disabled state.
    assert adapter.cancel_draft()
    assert adapter.selected_workflow_id == workflow_id
    assert adapter.draft_name == "外部版本"

    # An enable-then-disable ABA keeps the row/version fields unchanged, but
    # V1's per-workflow lifecycle events must invalidate the old edit session.
    adapter.set_draft_name("ABA 旧草稿")
    before_aba = _counts(core.tasks.store)
    external.set_workflow_enabled(workflow_id, True, 3, user_confirmed=True)
    external.set_workflow_enabled(workflow_id, False, 3, user_confirmed=True)
    assert adapter.prepare_save() == ""
    assert adapter.dirty and adapter.draft_name == "ABA 旧草稿"
    assert adapter.selected_workflow_id == workflow_id
    assert adapter.has_edit_conflict
    after_aba = _counts(core.tasks.store)
    assert after_aba["workflow_versions"] == before_aba["workflow_versions"]
    assert after_aba["workflow_config_events"] == before_aba["workflow_config_events"] + 2
    row = external.get_workflow(workflow_id)
    assert row["version"] == 3 and row["enabled"] == 0 and row["authorized_version"] is None
    assert adapter.cancel_draft()
    assert adapter.selected_workflow_id == workflow_id
    assert adapter.draft_name == "外部版本"

    # Reproduce the narrower race after V2's final read but before V1 starts
    # its BEGIN IMMEDIATE. The writer-connection SQL guard must see the two
    # lifecycle events and reject the old draft without a V2 write.
    adapter.set_draft_name("事务竞态旧草稿")
    token = adapter.prepare_save()
    assert token
    before_race = _counts(core.tasks.store)
    original_update = WorkflowService.update_workflow

    def lifecycle_aba_then_v1_update(service, target_id, expected_version, name, description, definition):
        external.set_workflow_enabled(target_id, True, expected_version, user_confirmed=True)
        external.set_workflow_enabled(target_id, False, expected_version, user_confirmed=True)
        return original_update(service, target_id, expected_version, name, description, definition)

    monkeypatch.setattr(WorkflowService, "update_workflow", lifecycle_aba_then_v1_update)
    try:
        assert not adapter.confirm_intent(token)
    finally:
        monkeypatch.setattr(WorkflowService, "update_workflow", original_update)
    after_race = _counts(core.tasks.store)
    row = external.get_workflow(workflow_id)
    assert row["version"] == 3 and row["name"] == "外部版本"
    assert row["enabled"] == 0 and row["authorized_version"] is None
    assert after_race["workflow_versions"] == before_race["workflow_versions"]
    assert after_race["workflow_config_events"] == before_race["workflow_config_events"] + 2
    assert after_race["workflow_runs"] == before_race["workflow_runs"]
    assert adapter.dirty and adapter.draft_name == "事务竞态旧草稿"
    assert adapter.selected_workflow_id == workflow_id and adapter.has_edit_conflict
    assert not adapter.unresolved
    assert adapter._retained_configuration_store is None

    # Setup failure must be distinguished from a V1 write result: the V1
    # service is not called, no facts change, and no writer remains retained.
    assert adapter.cancel_draft()
    adapter.set_draft_name("护栏安装失败反例")
    setup_token = adapter.prepare_save()
    assert setup_token
    before_setup = _counts(core.tasks.store)
    original_guard = adapter._install_configuration_write_guard

    def fail_guard_install(_store, _pending):
        raise OSError("injected TEMP guard installation failure")

    monkeypatch.setattr(adapter, "_install_configuration_write_guard", fail_guard_install)
    assert not adapter.confirm_intent(setup_token)
    monkeypatch.setattr(adapter, "_install_configuration_write_guard", original_guard)
    assert not adapter.unresolved and adapter._retained_configuration_store is None
    assert _counts(core.tasks.store) == before_setup
    assert adapter.dirty and adapter.draft_name == "护栏安装失败反例"
    assert adapter.cancel_draft()

    # Fail after V1 has updated the row and inserted the version, but before
    # its config event. V1's transaction must roll all facts back, including
    # the TEMP write markers; the subsequent operation must remain usable.
    adapter.set_draft_name("事务回滚反例")
    rollback_token = adapter.prepare_save()
    assert rollback_token
    before_rollback = _counts(core.tasks.store)
    original_config_event = WorkflowService._config_event_tx
    rollback_writer_connections = []

    def fail_config_event(service, target_id, version, event_name, details):
        rollback_writer_connections.append(service.store.connection)
        if target_id == workflow_id and event_name == "definition_updated_approval_invalidated":
            raise RuntimeError("injected failure after workflow/version writes")
        return original_config_event(service, target_id, version, event_name, details)

    monkeypatch.setattr(WorkflowService, "_config_event_tx", fail_config_event)
    assert not adapter.confirm_intent(rollback_token)
    monkeypatch.setattr(WorkflowService, "_config_event_tx", original_config_event)
    assert rollback_writer_connections
    assert rollback_writer_connections[0] is not core.tasks.store.connection
    assert _counts(core.tasks.store) == before_rollback
    assert not adapter.unresolved and adapter._retained_configuration_store is None
    assert adapter.dirty and adapter.draft_name == "事务回滚反例"
    assert adapter.cancel_draft()

    # SQLITE_BUSY at V1's BEGIN IMMEDIATE is not retried. The injected blocker
    # owns a separate connection only for this deterministic call boundary.
    import sqlite3
    adapter.set_draft_name("SQLITE_BUSY 反例")
    busy_token = adapter.prepare_save()
    assert busy_token
    before_busy = _counts(core.tasks.store)
    busy_calls = []
    original_update = WorkflowService.update_workflow

    def hold_sqlite_write_lock(service, target_id, expected_version, name, description, definition):
        busy_calls.append(service.store.connection)
        assert service.store.connection is not core.tasks.store.connection
        blocker = sqlite3.connect(str(core.isolated_database_path), timeout=0)
        try:
            blocker.execute("BEGIN IMMEDIATE")
            return original_update(service, target_id, expected_version, name, description, definition)
        finally:
            if blocker.in_transaction:
                blocker.rollback()
            blocker.close()

    monkeypatch.setattr(WorkflowService, "update_workflow", hold_sqlite_write_lock)
    assert not adapter.confirm_intent(busy_token)
    monkeypatch.setattr(WorkflowService, "update_workflow", original_update)
    assert len(busy_calls) == 1
    assert _counts(core.tasks.store) == before_busy
    assert not adapter.unresolved and adapter._retained_configuration_store is None
    assert adapter.dirty and adapter.draft_name == "SQLITE_BUSY 反例"
    assert adapter.cancel_draft()

    # No TEMP protection leaked onto the shared V1 connection: its legitimate
    # enabled-workflow update and soft-delete contracts remain usable after
    # the dedicated writer closes.
    assert adapter.cancel_draft()
    external.set_workflow_enabled(workflow_id, True, 3, user_confirmed=True)
    assert external.update_workflow(
        workflow_id, 3, "V1 授权态合法更新", "保持 V1 原合同", row["definition"],
    ) == 4
    updated = external.get_workflow(workflow_id)
    assert updated["version"] == 4 and not updated["enabled"]
    assert updated["authorized_version"] is None
    external.delete_workflow(workflow_id, 4, user_confirmed=True)
    deleted = next(item for item in external.list_workflows(include_deleted=True)
                   if item["workflow_id"] == workflow_id)
    assert deleted["deleted_at_utc"] is not None and not deleted["enabled"]
    assert not deleted["authorized_version"]
    last_event = core.tasks.store.connection.execute(
        "SELECT event_name FROM workflow_config_events WHERE workflow_id=? ORDER BY event_id DESC LIMIT 1",
        (workflow_id,),
    ).fetchone()
    assert last_event[0] == "deleted_soft"

    # A delete preview has the same transaction-time ABA protection. A V1
    # enable/disable lifecycle on the shared connection after the preview must
    # not be hidden by identical final row fields or overwritten by V2.
    deleted_id = unrelated_id
    assert adapter.cancel_draft()
    assert adapter.select_workflow(deleted_id)
    delete_token = adapter.prepare_delete()
    assert delete_token
    before_delete_race = _counts(core.tasks.store)
    original_delete = WorkflowService.delete_workflow

    def lifecycle_aba_then_v1_delete(service, target_id, expected_version, *, user_confirmed):
        assert service.store.connection is not core.tasks.store.connection
        external.set_workflow_enabled(target_id, True, expected_version, user_confirmed=True)
        external.set_workflow_enabled(target_id, False, expected_version, user_confirmed=True)
        return original_delete(service, target_id, expected_version, user_confirmed=user_confirmed)

    monkeypatch.setattr(WorkflowService, "delete_workflow", lifecycle_aba_then_v1_delete)
    assert not adapter.confirm_intent(delete_token)
    monkeypatch.setattr(WorkflowService, "delete_workflow", original_delete)
    after_delete_race = _counts(core.tasks.store)
    still_live = next(item for item in external.list_workflows(include_deleted=True)
                      if item["workflow_id"] == deleted_id)
    assert still_live["deleted_at_utc"] is None
    assert still_live["version"] == 1 and still_live["enabled"] == 0
    assert still_live["authorized_version"] is None
    assert after_delete_race["workflows"] == before_delete_race["workflows"]
    assert after_delete_race["workflow_versions"] == before_delete_race["workflow_versions"]
    assert after_delete_race["workflow_runs"] == before_delete_race["workflow_runs"]
    assert after_delete_race["workflow_config_events"] == before_delete_race["workflow_config_events"] + 2
    assert adapter.selected_workflow_id == deleted_id and adapter.has_edit_conflict
    assert not adapter.unresolved and adapter._retained_configuration_store is None

    # The failed B2 delete left no temporary trigger on the shared V1
    # connection, so the legitimate V1 soft-delete operation still succeeds.
    external.delete_workflow(deleted_id, 1, user_confirmed=True)
    final_deleted = next(item for item in external.list_workflows(include_deleted=True)
                         if item["workflow_id"] == deleted_id)
    assert final_deleted["deleted_at_utc"] is not None
    assert not final_deleted["enabled"] and final_deleted["authorized_version"] is None
    assert adapter.cancel_draft()
    assert adapter.selected_workflow_id == ""


def test_expired_confirmation_has_no_write_and_does_not_poison_the_next_preview(workflow_lab):
    _core, adapter, _bridge = workflow_lab
    _begin(adapter)
    now = [100.0]
    adapter._clock = lambda: now[0]
    expired = adapter.prepare_save()
    assert expired
    before = _counts(adapter.store)
    now[0] += adapter.INTENT_TTL_SECONDS + 1
    assert not adapter.confirm_intent(expired)
    assert "已过期" in adapter.status
    assert _counts(adapter.store) == before
    fresh = adapter.prepare_save()
    assert fresh and fresh != expired
    assert adapter.cancel_intent(fresh)


def test_unchanged_content_does_not_create_another_version(workflow_lab):
    _core, adapter, _bridge = workflow_lab
    workflow_id = _confirm(adapter)
    assert adapter.select_workflow(workflow_id)
    before = _counts(adapter.store)
    assert adapter.prepare_save() == ""
    assert "没有变化" in adapter.status
    assert _counts(adapter.store) == before


def test_soft_delete_keeps_history_and_never_creates_runs(workflow_lab):
    _core, adapter, _bridge = workflow_lab
    workflow_id = _confirm(adapter)
    assert adapter.select_workflow(workflow_id)
    before = _counts(adapter.store)
    token = adapter.prepare_delete()
    assert token
    assert _counts(adapter.store) == before
    assert adapter.confirm_intent(token)
    assert adapter._service.get_workflow(workflow_id) is None
    historical = adapter._service.list_workflows(include_deleted=True)
    deleted = next(row for row in historical if row["workflow_id"] == workflow_id)
    assert deleted["deleted_at_utc"] is not None and deleted["enabled"] == 0
    assert deleted["authorized_version"] is None
    event = adapter.store.connection.execute(
        "SELECT event_name FROM workflow_config_events WHERE workflow_id=? ORDER BY event_id DESC LIMIT 1",
        (workflow_id,),
    ).fetchone()
    assert event[0] == "deleted_soft"
    counts = _counts(adapter.store)
    assert counts["workflow_versions"] == before["workflow_versions"]
    assert counts["workflow_runs"] == before["workflow_runs"]
    assert counts["workspace_runs"] == before["workspace_runs"]


def test_v1_definition_validation_rejects_unapproved_steps_fields_and_bad_order(workflow_lab):
    _core, adapter, _bridge = workflow_lab
    _begin(adapter)
    valid = adapter.draft_steps
    assert adapter.validate_draft()
    unsupported = [dict(valid[0]), {"id": "step_02", "type": "workspace_launch", "workspace_id": "missing"}]
    assert adapter.set_draft_steps(unsupported)
    assert adapter.prepare_save() == ""
    assert "仅允许" in adapter.status
    extra_field = [dict(valid[0], code="print(1)"), dict(valid[1])]
    assert adapter.set_draft_steps(extra_field)
    assert adapter.prepare_save() == ""
    assert not adapter.set_draft_steps([dict(valid[0]) for _ in range(9)])
    duplicate_id = [dict(valid[0]), dict(valid[1], id=valid[0]["id"])]
    assert adapter.set_draft_steps(duplicate_id)
    assert adapter.prepare_save() == ""
    assert _counts(adapter.store)["workflows"] == 0


def test_post_write_unknown_recovers_by_independent_readback_without_replaying(workflow_lab, monkeypatch):
    core, adapter, _bridge = workflow_lab
    _begin(adapter)
    token = adapter.prepare_save()
    assert token
    original = adapter._service.create_workflow
    calls = []

    def commit_then_raise(*args, **kwargs):
        calls.append(1)
        original(*args, **kwargs)
        raise RuntimeError("injected post-commit response loss")

    monkeypatch.setattr(adapter._service, "create_workflow", commit_then_raise)
    assert not adapter.confirm_intent(token)
    assert adapter.unresolved
    assert not adapter.begin_new()
    assert adapter.close() is False
    with pytest.raises(RuntimeError, match="resource owner refused to close"):
        core.close()
    assert not core._isolated_resource.closed
    assert Path(core.isolated_database_path).is_file()
    assert _counts(adapter.store)["workflows"] == 1
    assert adapter.review_unresolved()
    assert not adapter.unresolved and adapter.selected_version == 1
    assert _counts(adapter.store)["workflows"] == 1
    assert len(calls) == 1
    assert not adapter.confirm_intent(token)

    # Update uses the B2 dedicated LocalStore but still dispatches through the
    # real V1 WorkflowService. Lose the response only after V1 committed; the
    # transaction marker and independent SQLite facts must identify that one
    # update without replaying it.
    from super_brain.workflow import WorkflowService

    workflow_id = adapter.selected_workflow_id
    adapter.set_draft_name("B2提交后响应丢失")
    update_token = adapter.prepare_save()
    assert update_token
    before_update = _counts(adapter.store)
    update_calls = []
    original_update = WorkflowService.update_workflow

    def commit_update_then_raise(service, target_id, expected_version, name, description, definition):
        update_calls.append(service.store.connection)
        assert service.store.connection is not core.tasks.store.connection
        original_update(service, target_id, expected_version, name, description, definition)
        raise RuntimeError("injected committed B2 update response loss")

    monkeypatch.setattr(WorkflowService, "update_workflow", commit_update_then_raise)
    assert adapter.confirm_intent(update_token)
    monkeypatch.setattr(WorkflowService, "update_workflow", original_update)
    assert len(update_calls) == 1
    after_update = _counts(adapter.store)
    assert after_update["workflow_versions"] == before_update["workflow_versions"] + 1
    assert after_update["workflow_config_events"] == before_update["workflow_config_events"] + 1
    assert after_update["workflow_runs"] == before_update["workflow_runs"]
    saved = adapter._service.get_workflow(workflow_id)
    assert saved["version"] == 2 and saved["name"] == "B2提交后响应丢失"
    assert saved["enabled"] == 0 and saved["authorized_version"] is None
    assert not adapter.unresolved and adapter._retained_configuration_store is None
    assert not adapter.dirty and adapter.selected_workflow_id == workflow_id

    # A close exception is independent of the V1 commit result. Keep the
    # adapter unresolved and block session closure until a later release retry
    # succeeds and an independent SQLite read proves the committed facts.
    from super_brain.storage import LocalStore

    adapter.set_draft_name("关闭报错后只读恢复")
    close_token = adapter.prepare_save()
    assert close_token
    before_close = _counts(adapter.store)
    writer_instances = []
    original_close = LocalStore.close
    close_failures = []
    close_update_calls = []
    original_update = WorkflowService.update_workflow

    def close_once_then_raise(store):
        if (store is adapter._retained_configuration_store
                and not close_failures):
            writer_instances.append(store)
            close_failures.append("after-close")
            original_close(store)
            raise OSError("injected writer close response loss")
        return original_close(store)

    def count_close_case_update(service, target_id, expected_version, name, description, definition):
        close_update_calls.append(service.store.connection)
        return original_update(service, target_id, expected_version, name, description, definition)

    monkeypatch.setattr(LocalStore, "close", close_once_then_raise)
    monkeypatch.setattr(WorkflowService, "update_workflow", count_close_case_update)
    assert not adapter.confirm_intent(close_token)
    assert adapter.unresolved and adapter._unresolved["phase"] == "writer_close"
    assert len(close_update_calls) == 1
    assert close_update_calls[0] is not core.tasks.store.connection
    assert adapter._retained_configuration_store is writer_instances[0]
    assert adapter.close() is False
    with pytest.raises(RuntimeError, match="resource owner refused to close"):
        core.close()
    assert not core._isolated_resource.closed
    assert _counts(adapter.store) == {
        **before_close,
        "workflow_versions": before_close["workflow_versions"] + 1,
        "workflow_config_events": before_close["workflow_config_events"] + 1,
    }
    assert adapter.review_unresolved()
    monkeypatch.setattr(LocalStore, "close", original_close)
    monkeypatch.setattr(WorkflowService, "update_workflow", original_update)
    assert len(close_update_calls) == 1
    assert not adapter.unresolved and adapter._retained_configuration_store is None
    assert adapter.selected_version == 3
    assert not adapter.dirty
    recovered = adapter._service.get_workflow(workflow_id)
    assert recovered["version"] == 3 and recovered["name"] == "关闭报错后只读恢复"
    assert recovered["enabled"] == 0 and recovered["authorized_version"] is None
    assert adapter.close() is True


def test_prewrite_read_failure_is_unknown_then_read_only_proves_no_write_and_allows_close(workflow_lab, monkeypatch):
    _core, adapter, _bridge = workflow_lab
    _begin(adapter)
    token = adapter.prepare_save()
    assert token
    original = adapter._creation_snapshot

    def read_failure():
        raise OSError("injected pre-write read failure")

    monkeypatch.setattr(adapter, "_creation_snapshot", read_failure)
    assert not adapter.confirm_intent(token)
    assert not adapter.unresolved and adapter.status.startswith("确认前")
    assert _counts(adapter.store)["workflows"] == 0
    monkeypatch.setattr(adapter, "_creation_snapshot", original)
    assert _counts(adapter.store)["workflows"] == 0
    fresh = adapter.prepare_save()
    assert fresh and fresh != token
    assert adapter.cancel_intent(fresh)


def test_qml_save_preview_cancel_and_confirm_use_bridge_without_execution(qapp, workflow_lab):
    core, adapter, bridge = workflow_lab
    from PySide6.QtCore import QUrl
    from PySide6.QtQuickControls2 import QQuickStyle

    QQuickStyle.setStyle("Basic")
    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty("workflowCenter", bridge)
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
    QCoreApplication.processEvents()
    try:
        page = next(item for item in window.findChildren(QObject) if item.objectName() == "workflowCenterPage")
        assert page.selectSection("editor")
        assert bridge.beginNew()
        bridge.setDraftName("界面确认工作流")
        bridge.setDraftDescription("QML 程序交互测试。")
        QCoreApplication.processEvents()
        before = _counts(core.tasks.store)
        button = next(item for item in window.findChildren(QObject) if item.objectName() == "openWorkflowDraftPreview")
        button.click()
        QCoreApplication.processEvents()
        dialog = next(item for item in window.findChildren(QObject) if item.objectName() == "workflowDraftPreviewDialog")
        assert bool(dialog.property("visible"))
        assert _counts(core.tasks.store) == before
        cancel = next(item for item in window.findChildren(QObject) if item.objectName() == "cancelWorkflowPreview")
        cancel.click()
        QCoreApplication.processEvents()
        assert not bool(dialog.property("visible"))
        assert _counts(core.tasks.store) == before
        button.click()
        QCoreApplication.processEvents()
        confirm = next(item for item in window.findChildren(QObject) if item.objectName() == "confirmWorkflowSave")
        confirmed_token = adapter._pending["token"]
        confirm.click()
        QCoreApplication.processEvents()
        counts_after_confirm = _counts(core.tasks.store)
        assert not bridge.confirmIntent(confirmed_token)
        assert len(adapter.list_items()) == 1
        assert adapter.list_items()[0]["enabled"] is False
        assert adapter.store.connection.execute("SELECT COUNT(*) FROM workflow_runs").fetchone()[0] == 0
        assert _counts(core.tasks.store) == counts_after_confirm
    finally:
        window.close()
        QCoreApplication.processEvents()
        engine.deleteLater()
        QCoreApplication.processEvents()
