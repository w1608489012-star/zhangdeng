from __future__ import annotations

import threading
from concurrent.futures import Future
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

from super_brain.app import SuperBrainApp
from super_brain.automation import WorkspaceService
from super_brain.quick_commands import MAX_COMMANDS, MAX_RESULTS, QuickCommandService
from super_brain.quick_commands_gui import QuickCommandCenter
from super_brain.scenario_advice import ScenarioAdviceService
from super_brain.scenarios import ScenarioRouteCheck, ScenarioService
from super_brain.scenarios_gui import ScenarioCenterWindow
from super_brain.storage import LocalStore, SCHEMA_VERSION
from super_brain.tasking import TaskService
from super_brain.workflow import WorkflowService
from super_brain.workflow_examples import device_health_example
from super_brain.workflow_gui import WorkflowCenterWindow


def _services(root: Path):
    store = LocalStore(root / "g1.sqlite3")
    tasks = TaskService(store, 10)
    return store, tasks, QuickCommandService(tasks)


def _workspace(root: Path, tasks: TaskService, name: str = "办公") -> str:
    executable = root / f"{name}-fixture.exe"
    executable.write_bytes(b"temporary isolated executable fixture")
    app_id = tasks.register_application(str(executable))
    return WorkspaceService(tasks).create_workspace(name, "G1 测试工作空间", [("application", app_id)])


def _workflow(store: LocalStore, tasks: TaskService, name: str = "设备健康巡查"):
    service = WorkflowService(store, tasks)
    _name, description, definition = device_health_example()
    workflow_id = service.create_workflow(name, description, definition)
    row = service.get_workflow(workflow_id)
    service.set_workflow_enabled(
        workflow_id, True, int(row["version"]), user_confirmed=True,
    )
    return service, workflow_id


class _FakeTopLevel:
    def winfo_exists(self) -> bool:
        return True

    def lift(self) -> None:
        pass


def test_prepare_workspace_phrase_routes_to_existing_full_preview(tmp_path: Path):
    store, tasks, service = _services(tmp_path)
    try:
        workspace_id = _workspace(tmp_path, tasks)
        service.refresh()
        matches = service.search("准备　办公")  # NFKC-normalized full-width space.
        assert len(matches) == 1
        assert matches[0].target_id == workspace_id
        assert matches[0].route_intent == "prepare_workspace"

        preview_calls = []
        fake_center = SimpleNamespace(
            window=_FakeTopLevel(),
            preview_workspace_id=lambda value, **kwargs: preview_calls.append((value, kwargs)),
        )
        app = object.__new__(SuperBrainApp)
        app._quick_command_service = service
        app.task_service = tasks
        app.store = store
        app.root = None
        app._automation_window = fake_center
        app.open_automation_center = lambda **kwargs: SuperBrainApp.open_automation_center(app, **kwargs)

        assert app.activate_quick_command(matches[0].command_id) is True
        assert preview_calls == [(workspace_id, {"expected_version": 1})]
        assert store.list_tasks(20) == []  # Routing to preview alone starts nothing.
    finally:
        store.close()


def test_workspace_preview_cancel_uses_existing_service_without_launch(tmp_path: Path):
    store, tasks, _service = _services(tmp_path)
    try:
        workspace_id = _workspace(tmp_path, tasks)
        workspaces = WorkspaceService(tasks)
        preview = workspaces.prepare_launch(workspace_id)
        assert store.get_task(preview.task_id)["status"] == "awaiting_authorization"
        assert workspaces.approve_launch(preview, user_confirmed=False) is None
        assert store.get_task(preview.task_id)["status"] == "cancelled"
        assert store.workspace_run(preview.run_id)["state"] == "cancelled"
    finally:
        store.close()


def test_missing_workspace_phrase_is_explicit_and_creates_nothing(tmp_path: Path):
    store, tasks, service = _services(tmp_path)
    try:
        assert service.search("准备办公") == ()
        assert service.last_search_intent == "prepare_workspace"
        assert store.workspaces() == []
        assert store.list_tasks(20) == []
    finally:
        store.close()


class _Var:
    def __init__(self, value="") -> None:
        self.value = value

    def get(self):
        return self.value

    def set(self, value):
        self.value = value


class _Tree:
    def __init__(self):
        self.rows = []
        self._selection = ()
        self.focused = None

    def get_children(self):
        return tuple(iid for iid, _values in self.rows)

    def delete(self, *iids):
        if not iids:
            self.rows.clear()
            self._selection = ()
            return
        self.rows = [(iid, values) for iid, values in self.rows if iid not in iids]

    def insert(self, _parent, _index, *, iid, values):
        self.rows.append((iid, values))

    def selection(self):
        return self._selection

    def selection_set(self, iid):
        self._selection = (iid,)

    def selection_remove(self, *iids):
        if not iids or any(iid in self._selection for iid in iids):
            self._selection = ()

    def focus(self, iid):
        self.focused = iid


def test_duplicate_workspace_name_requires_explicit_candidate_selection(tmp_path: Path):
    store, tasks, service = _services(tmp_path)
    try:
        first = _workspace(tmp_path, tasks, "办公")
        second = WorkspaceService(tasks).copy_workspace(first, "办公")
        service.refresh()
        matches = service.search("准备办公")
        assert {item.target_id for item in matches} == {first, second}

        view = object.__new__(QuickCommandCenter)
        view._closed = False
        view.query = _Var("准备办公")
        view.service = service
        view.catalog_notice_var = _Var()
        view.catalog_notice_label = Mock()
        view.tree = _Tree()
        view.detail_var = _Var()
        view.count_var = _Var()
        view.render_results()
        assert view.tree.selection() == ()
        assert "请选择目标" in view.count_var.value
        assert view.selected() is None
    finally:
        store.close()


def test_intent_search_explains_unavailable_target_and_rechecks_stale_workspace(tmp_path: Path):
    store, tasks, service = _services(tmp_path)
    try:
        workspace_id = _workspace(tmp_path, tasks)
        service.refresh()
        candidate = service.search("准备办公")[0]
        WorkspaceService(tasks).set_workspace_enabled(workspace_id, False)
        assert service.get(candidate.command_id, refresh=True) is None
        current = service.search("准备办公")[0]
        assert not current.enabled
        assert "停用" in current.unavailable_reason
    finally:
        store.close()


def test_workflow_view_and_start_phrases_route_to_existing_center(tmp_path: Path):
    store, tasks, service = _services(tmp_path)
    try:
        workflows, workflow_id = _workflow(store, tasks)
        service.refresh()
        view_match = service.search("查看设备健康巡查")[0]
        start_match = service.search("启动设备健康巡查")[0]
        assert view_match.target_id == workflow_id and view_match.route_intent == "view_workflow"
        assert start_match.target_id == workflow_id and start_match.route_intent == "start_workflow"

        app = object.__new__(SuperBrainApp)
        app._quick_command_service = service
        app.task_service = tasks
        app.root = None
        app.open_workflow_center = Mock()
        assert app.activate_quick_command(view_match.command_id) is True
        app.open_workflow_center.assert_called_once_with(select_workflow_id=workflow_id)
        app.open_workflow_center.reset_mock()
        assert app.activate_quick_command(start_match.command_id) is True
        app.open_workflow_center.assert_called_once_with(
            select_workflow_id=workflow_id, start_selected_workflow=True,
            expected_workflow_version=1,
        )
        assert workflows.list_runs() == []
    finally:
        store.close()


def test_workflow_version_change_invalidates_previously_selected_phrase(tmp_path: Path):
    store, tasks, service = _services(tmp_path)
    try:
        workflows, workflow_id = _workflow(store, tasks)
        service.refresh()
        candidate = service.search("启动设备健康巡查")[0]
        row = workflows.get_workflow(workflow_id)
        workflows.update_workflow(
            workflow_id, int(row["version"]), str(row["name"]),
            str(row["description"]), row["definition"],
        )
        assert service.get(candidate.command_id, refresh=True) is None
        assert workflows.list_runs() == []
    finally:
        store.close()


def test_disabled_workflow_remains_visible_but_cannot_be_started(tmp_path: Path):
    store, tasks, service = _services(tmp_path)
    try:
        workflows, workflow_id = _workflow(store, tasks)
        row = workflows.get_workflow(workflow_id)
        workflows.set_workflow_enabled(
            workflow_id, False, int(row["version"]), user_confirmed=True,
        )
        service.refresh()
        view_match = service.search("查看设备健康巡查")[0]
        start_match = service.search("启动设备健康巡查")[0]
        assert not view_match.enabled
        assert "停用" in view_match.unavailable_reason
        assert not start_match.enabled

        app = object.__new__(SuperBrainApp)
        app._quick_command_service = service
        app.task_service = tasks
        app.root = None
        app.open_workflow_center = Mock()
        assert app.activate_quick_command(view_match.command_id) is True
        app.open_workflow_center.assert_called_once_with(select_workflow_id=workflow_id)
        app.open_workflow_center.reset_mock()
        with patch("super_brain.app.messagebox.showwarning"):
            assert app.activate_quick_command(start_match.command_id) is False
        app.open_workflow_center.assert_not_called()
        assert workflows.list_runs() == []
    finally:
        store.close()


def test_general_view_search_and_static_catalog_remain_available(tmp_path: Path):
    store, _tasks, service = _services(tmp_path)
    try:
        ids = {item.command_id for item in service.commands()}
        expected_static = {
            "skill.app.launch", "skill.directory.open", "skill.workspace.launch",
            "skill.desktop.window.switch", "skill.file.search", "skill.file.rename",
            "skill.automation.rules", "skill.workflow.engine", "skill.clipboard.transform_text",
            "quick.device.profile", "quick.device.trends", "quick.device.records",
            "quick.coordination", "quick.task.logs", "quick.skills", "quick.scenarios",
        }
        assert expected_static <= ids
        assert "quick.device.trends" in {item.command_id for item in service.search("查看 CPU 趋势")}
        assert len(service.search("查看")) <= MAX_RESULTS
        assert len(service.commands()) <= MAX_COMMANDS
        assert {item.command_id for item in service.search("打开 设备档案")} == {"quick.device.profile"}
        assert {item.command_id for item in service.search("打开设备档案")} == {"quick.device.profile"}
    finally:
        store.close()


def test_workflow_search_snapshot_does_not_authorize_a_new_version(tmp_path: Path):
    store, tasks, service = _services(tmp_path)
    try:
        workflows, workflow_id = _workflow(store, tasks)
        service.refresh()
        candidate = service.search("启动设备健康巡查")[0]
        command = service.get(candidate.command_id)
        assert command is not None and command.target_version == 1
        assert SCHEMA_VERSION == store.schema_version == 12
        assert workflows.get_workflow(workflow_id)["version"] == command.target_version
    finally:
        store.close()


class _ImmediateExecutor:
    def submit(self, function, *args):
        future = Future()
        try:
            future.set_result(function(*args))
        except Exception as exc:
            future.set_exception(exc)
        return future


class _FakePollWindow:
    def after(self, _delay, _callback):
        return "after-poll"


class _FakeItems:
    def selection(self):
        return ("card:0",)


def _scenario_route_view(check: ScenarioRouteCheck):
    item = SimpleNamespace(item_order=0, target_type="workspace", state="ready")
    captured = datetime.now(timezone.utc).isoformat(timespec="seconds")
    evidence = SimpleNamespace(
        captured_at_utc=captured, sample_time_utc=captured, sample_age_seconds=0.0,
    )
    recommendation = SimpleNamespace(
        enabled=True, state="recommended", items=(item,), scenario_id="card", evidence=evidence,
    )
    view = object.__new__(ScenarioCenterWindow)
    view._closed = False
    view._routing = False
    view._route_future = None
    view._route_action = "open"
    view._route_event = threading.Event()
    view._poll_id = None
    view._refresh_future = None
    view.items = _FakeItems()
    view._item_by_iid = {"card:0": (recommendation, 0)}
    view.selected_recommendation = lambda: recommendation
    view.service = SimpleNamespace(
        revalidate_route=Mock(return_value=check), max_sample_age_seconds=30,
    )
    view.executor = _ImmediateExecutor()
    view.open_button = SimpleNamespace(configure=Mock())
    view.prepare_button = SimpleNamespace(configure=Mock())
    view.status_var = _Var()
    view.window = _FakePollWindow()
    view.on_prepare_target = Mock()
    view.on_open = Mock()
    view.close = Mock()
    view.refresh = Mock()
    return view


def test_scenario_prepare_requires_explicit_click_and_revalidates_before_route():
    check = ScenarioRouteCheck(True, "verified", "workspace", "workspace-id")
    view = _scenario_route_view(check)
    view.prepare_selected()
    assert view.service.revalidate_route.call_count == 1
    view._poll()
    view.on_prepare_target.assert_called_once_with("workspace", "workspace-id")
    view.on_open.assert_not_called()
    view.close.assert_called_once_with()


def test_scenario_prepare_refusal_never_routes_to_preview():
    view = _scenario_route_view(ScenarioRouteCheck(False, "目标或证据未知"))
    view.prepare_selected()
    view._poll()
    view.on_prepare_target.assert_not_called()
    view.on_open.assert_not_called()
    view.refresh.assert_called_once_with()


def test_workflow_start_confirmation_cancel_does_not_create_run(tmp_path: Path):
    store, tasks, _service = _services(tmp_path)
    try:
        workflows, workflow_id = _workflow(store, tasks)
        row = workflows.get_workflow(workflow_id)
        view = object.__new__(WorkflowCenterWindow)
        view._selected_workflow_id = lambda: workflow_id
        view.service = workflows
        view.submit_run = Mock()
        view.window = None
        with patch("super_brain.workflow_gui.messagebox.askyesno", return_value=False):
            view.start()
        assert workflows.list_runs() == []
        view.submit_run.assert_not_called()
    finally:
        store.close()


def test_open_workflow_center_selects_target_before_existing_start_confirmation():
    events = []
    window = SimpleNamespace(
        window=_FakeTopLevel(),
        select_workflow_id=lambda value: events.append(("select", value)) or True,
        start=lambda: events.append(("start",)),
    )
    app = object.__new__(SuperBrainApp)
    app._workflow_window = window
    app.root = None
    SuperBrainApp.open_workflow_center(
        app, select_workflow_id="workflow-id", start_selected_workflow=True,
    )
    assert events == [("select", "workflow-id"), ("start",)]


def test_workspace_version_change_between_command_lookup_and_preview_is_rejected(tmp_path: Path):
    store, tasks, _service = _services(tmp_path)
    try:
        workspace_id = _workspace(tmp_path, tasks)
        expected_version = int(store.workspace(workspace_id)["version"])
        WorkspaceService(tasks).update_workspace(
            workspace_id, "办公已编辑", "更新后的配置", [("application", store.workspace_items(workspace_id)[0]["target_id"])],
        )
        with pytest.raises(ValueError, match="检索后发生变化"):
            WorkspaceService(tasks).prepare_launch(
                workspace_id, expected_version=expected_version,
            )
        assert store.workspace_runs(workspace_id) == []
        assert store.list_tasks(20) == []
    finally:
        store.close()


def test_open_automation_center_rejects_stale_workspace_before_preview(tmp_path: Path):
    store, tasks, _service = _services(tmp_path)
    try:
        workspace_id = _workspace(tmp_path, tasks)
        expected_version = int(store.workspace(workspace_id)["version"])
        WorkspaceService(tasks).update_workspace(
            workspace_id, "办公已编辑", "更新后的配置", [("application", store.workspace_items(workspace_id)[0]["target_id"])],
        )
        preview = Mock()
        fake_center = SimpleNamespace(
            window=_FakeTopLevel(), lift=Mock(), select_tab=Mock(),
            refresh_workspaces=Mock(), preview_workspace_id=preview,
        )
        app = object.__new__(SuperBrainApp)
        app.root = None
        app.store = store
        app.task_service = tasks
        app.launcher = None
        app._tracked_executor = None
        app._automation_window = fake_center
        with patch("super_brain.app.messagebox.showwarning"):
            SuperBrainApp.open_automation_center(
                app, workspace_id=workspace_id,
                expected_workspace_version=expected_version,
            )
        preview.assert_not_called()
        fake_center.refresh_workspaces.assert_called_once_with(select_id=workspace_id)
        assert store.workspace_runs(workspace_id) == []
    finally:
        store.close()


def test_workflow_version_change_after_route_check_never_shows_or_starts_old_plan(tmp_path: Path):
    store, tasks, _commands = _services(tmp_path)
    try:
        workflows, workflow_id = _workflow(store, tasks)
        row = workflows.get_workflow(workflow_id)
        workflows.update_workflow(
            workflow_id, int(row["version"]), str(row["name"]),
            str(row["description"]), row["definition"],
        )
        view = object.__new__(WorkflowCenterWindow)
        view._selected_workflow_id = lambda: workflow_id
        view.service = workflows
        view.window = None
        view.refresh = Mock()
        view.submit_run = Mock()
        with patch("super_brain.workflow_gui.messagebox.showwarning") as warning, \
                patch("super_brain.workflow_gui.messagebox.askyesno") as confirm:
            view.start(expected_version=1)
        warning.assert_called_once()
        confirm.assert_not_called()
        view.submit_run.assert_not_called()
        view.refresh.assert_called_once_with()
        assert workflows.list_runs() == []
    finally:
        store.close()


def test_open_workflow_center_rejects_snapshot_version_changed_before_gui_start(tmp_path: Path):
    store, tasks, _commands = _services(tmp_path)
    try:
        workflows, workflow_id = _workflow(store, tasks)
        row = workflows.get_workflow(workflow_id)
        workflows.update_workflow(
            workflow_id, int(row["version"]), str(row["name"]),
            str(row["description"]), row["definition"],
        )
        fake_window = SimpleNamespace(
            window=_FakeTopLevel(), select_workflow_id=Mock(return_value=True), start=Mock(),
        )
        app = object.__new__(SuperBrainApp)
        app.root = None
        app.workflow_service = workflows
        app._workflow_window = fake_window
        with patch("super_brain.app.messagebox.showwarning") as warning:
            SuperBrainApp.open_workflow_center(
                app, select_workflow_id=workflow_id, start_selected_workflow=True,
                expected_workflow_version=1,
            )
        warning.assert_called_once()
        fake_window.start.assert_not_called()
        assert workflows.list_runs() == []
    finally:
        store.close()


def test_explicit_route_ids_cannot_be_repurposed_for_other_target_types(tmp_path: Path):
    store, tasks, service = _services(tmp_path)
    try:
        workspace_id = _workspace(tmp_path, tasks)
        assert service.get(f"intent:start_workflow|workspace:{workspace_id}", refresh=True) is None
    finally:
        store.close()

