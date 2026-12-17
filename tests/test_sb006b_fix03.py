from __future__ import annotations

import threading
from datetime import datetime, timezone
from pathlib import Path

import pytest

from super_brain.app import SuperBrainApp
from super_brain.automation import WorkspaceService
from super_brain.config import write_default_config
from super_brain.models import Sample
from super_brain.scenario_advice import ScenarioAdviceService
from super_brain.scenarios import ScenarioService
from super_brain.storage import LocalStore
from super_brain.tasking import TaskService
from super_brain.workflow import WorkflowService
from super_brain.workflow_examples import device_health_example


class _Var:
    def __init__(self, value: str = "") -> None:
        self.value = value

    def set(self, value: str) -> None:
        self.value = value


class _Root:
    def __init__(self) -> None:
        self.callbacks = []
        self.cancelled = []

    def after(self, _delay: int, callback):
        self.callbacks.append(callback)
        return f"after-{len(self.callbacks)}"

    def after_cancel(self, callback_id):
        self.cancelled.append(callback_id)


def _ui() -> SuperBrainApp:
    ui = object.__new__(SuperBrainApp)
    ui.root = _Root()
    ui._closing = False
    ui._scenario_advice_ui_generation = 0
    ui._scenario_advice_pending_trigger = None
    ui._scenario_advice_validation_pending = None
    ui._scenario_advice_event = None
    ui._scenario_advice_future = None
    ui._scenario_advice_validation_future = None
    ui._scenario_advice_debounce_id = None
    ui.scenario_advice_var = _Var()
    return ui


def _environment(root: Path):
    now = datetime.now(timezone.utc)
    store = LocalStore(root / "scenario-advice-fix03.sqlite3")
    tasks = TaskService(store, 10)
    write_default_config(root / "config.ini")
    scenarios = ScenarioService(store, root, now=lambda: now)
    advice = ScenarioAdviceService(scenarios)
    store.record_sample(Sample(
        collected_at=now, monotonic_seconds=1.0, cpu_name="Fixture CPU",
        cpu_percent=12.0, cpu_frequency_ghz=2.7,
        memory_total_bytes=16 * 1024**3, memory_percent=40.0,
        power_state="plugged_in",
    ))
    return store, tasks, scenarios, advice


def _application_workspace(root: Path):
    store, tasks, scenarios, advice = _environment(root)
    executable = root / "fixture.exe"
    executable.write_bytes(b"isolated test fixture")
    app_id = tasks.register_application(str(executable))
    workspace_id = WorkspaceService(tasks).create_workspace(
        "Race workspace", "", [("application", app_id)],
    )
    card_id = scenarios.create_card("Race card", "", [("workspace", workspace_id)], {})
    advice.set_card_enabled(card_id, True)
    pending = advice.evaluate("app_open")
    assert pending.newly_presented_ids == (card_id,)
    checked = advice.revalidate_presentation(pending)
    assert checked.newly_presented_ids == (card_id,)
    return store, tasks, scenarios, advice, app_id, workspace_id, card_id, pending, checked


def _workflow_workspace(root: Path):
    store, tasks, scenarios, advice = _environment(root)
    workflow_service = WorkflowService(store, tasks)
    name, description, definition = device_health_example()
    workflow_id = workflow_service.create_workflow(name, description, definition)
    workflow = workflow_service.get_workflow(workflow_id)
    workflow_service.set_workflow_enabled(
        workflow_id, True, int(workflow["version"]), user_confirmed=True,
    )
    card_id = scenarios.create_card("Workflow race", "", [("workflow", workflow_id)], {})
    advice.set_card_enabled(card_id, True)
    pending = advice.evaluate("app_open")
    assert pending.newly_presented_ids == (card_id,)
    checked = advice.revalidate_presentation(pending)
    assert checked.newly_presented_ids == (card_id,)
    return store, tasks, workflow_service, scenarios, advice, workflow_id, card_id, pending, checked


def test_application_revocation_after_worker_validation_is_rejected_at_render(tmp_path: Path):
    store, tasks, _scenarios, _advice, app_id, _workspace, _card, _pending, checked = _application_workspace(tmp_path)
    try:
        ui = _ui()
        assert checked.controls_are_current()
        tasks.set_application_enabled(app_id, False)
        assert not checked.controls_are_current()
        SuperBrainApp._render_scenario_advice_evaluation(ui, checked)
        assert "有 1 条新情境建议" not in ui.scenario_advice_var.value
        assert "旧提示未显示" in ui.scenario_advice_var.value
    finally:
        store.close()


def test_workflow_version_change_after_worker_validation_is_rejected_at_render(tmp_path: Path):
    (store, _tasks, workflows, _scenarios, _advice, workflow_id,
     _card, _pending, checked) = _workflow_workspace(tmp_path)
    try:
        ui = _ui()
        current = workflows.get_workflow(workflow_id)
        workflows.update_workflow(
            workflow_id, int(current["version"]), str(current["name"]),
            str(current["description"]), current["definition"],
        )
        assert not checked.controls_are_current()
        SuperBrainApp._render_scenario_advice_evaluation(ui, checked)
        assert "有 1 条新情境建议" not in ui.scenario_advice_var.value
    finally:
        store.close()


def test_visible_marker_is_cleared_when_application_authorization_is_revoked(tmp_path: Path):
    store, tasks, _scenarios, _advice, app_id, _workspace, _card, _pending, checked = _application_workspace(tmp_path)
    ui = _ui()
    unsubscribe = store.subscribe_scenario_target_changes(ui._on_scenario_target_state_changed)
    try:
        SuperBrainApp._render_scenario_advice_evaluation(ui, checked)
        assert ui.scenario_advice_var.value == "有 1 条新情境建议（只读）"
        generation = ui._scenario_advice_ui_generation
        tasks.set_application_enabled(app_id, False)
        assert ui._scenario_advice_ui_generation == generation + 1
        assert "旧情境提示已撤下" in ui.scenario_advice_var.value
        assert "有 1 条新情境建议" not in ui.scenario_advice_var.value
    finally:
        unsubscribe()
        store.close()


def test_target_change_from_second_store_instance_invalidates_main_ui(tmp_path: Path):
    store, _tasks, _scenarios, _advice, app_id, _workspace, _card, _pending, checked = _application_workspace(tmp_path)
    second_store = LocalStore(store.database_path)
    second_tasks = TaskService(second_store, 10)
    ui = _ui()
    unsubscribe = store.subscribe_scenario_target_changes(ui._on_scenario_target_state_changed)
    try:
        SuperBrainApp._render_scenario_advice_evaluation(ui, checked)
        assert ui.scenario_advice_var.value == "有 1 条新情境建议（只读）"
        second_tasks.set_application_enabled(app_id, False)
        assert not checked.controls_are_current()
        assert "旧情境提示已撤下" in ui.scenario_advice_var.value
        assert "有 1 条新情境建议" not in ui.scenario_advice_var.value
    finally:
        unsubscribe()
        second_store.close()
        store.close()


@pytest.mark.parametrize("mutation", [
    "app_disable", "directory_revoke", "workspace_disable", "workspace_delete",
    "workflow_edit", "workflow_disable", "workflow_delete",
])
def test_in_app_target_mutations_invalidate_advice_generation(tmp_path: Path, mutation: str):
    if mutation.startswith("workflow_"):
        store, _tasks, workflows, _scenarios, _advice, workflow_id, _card, pending, _checked = _workflow_workspace(tmp_path)
        try:
            row = workflows.get_workflow(workflow_id)
            if mutation == "workflow_edit":
                workflows.update_workflow(
                    workflow_id, int(row["version"]), str(row["name"]),
                    str(row["description"]), row["definition"],
                )
            elif mutation == "workflow_disable":
                workflows.set_workflow_enabled(
                    workflow_id, False, int(row["version"]), user_confirmed=True,
                )
            else:
                workflows.delete_workflow(
                    workflow_id, int(row["version"]), user_confirmed=True,
                )
            assert not pending.controls_are_current()
        finally:
            store.close()
        return

    store, tasks, scenarios, advice = _environment(tmp_path)
    try:
        if mutation == "directory_revoke":
            directory = tmp_path / "target-dir"
            directory.mkdir()
            target_id = tasks.register_file_directory(
                str(directory), allow_search=False, allow_rename=False,
                allow_open_directory=True,
            )
            target_kind = "directory"
        else:
            executable = tmp_path / "target.exe"
            executable.write_bytes(b"fixture")
            target_id = tasks.register_application(str(executable))
            target_kind = "application"
        workspaces = WorkspaceService(tasks)
        workspace_id = workspaces.create_workspace(
            "Target workspace", "", [(target_kind, target_id)],
        )
        card_id = scenarios.create_card("Target state", "", [("workspace", workspace_id)], {})
        advice.set_card_enabled(card_id, True)
        pending = advice.evaluate("app_open")
        assert pending.newly_presented_ids == (card_id,)
        if mutation == "app_disable":
            tasks.set_application_enabled(target_id, False)
        elif mutation == "directory_revoke":
            tasks.set_file_directory_grant(
                target_id, "filesystem.open_directory", "filesystem.open_directory", False,
            )
        elif mutation == "workspace_disable":
            workspaces.set_workspace_enabled(workspace_id, False)
        else:
            workspaces.delete_workspace(workspace_id)
        assert not pending.controls_are_current()
    finally:
        store.close()


def test_reauthorization_does_not_replay_old_presented_event(tmp_path: Path):
    store, tasks, _scenarios, advice, app_id, _workspace, card_id, pending, _checked = _application_workspace(tmp_path)
    try:
        tasks.set_application_enabled(app_id, False)
        assert not pending.controls_are_current()
        tasks.set_application_enabled(app_id, True)
        after_reauthorization = advice.evaluate("app_return")
        assert card_id not in after_reauthorization.newly_presented_ids
    finally:
        store.close()


def test_worker_target_notification_is_dispatched_on_ui_thread_and_unsubscribe_is_safe(tmp_path: Path):
    store, _tasks, _scenarios, _advice = _environment(tmp_path)
    try:
        ui = _ui()
        unsubscribe = store.subscribe_scenario_target_changes(ui._on_scenario_target_state_changed)
        notification_thread = threading.Thread(target=store.notify_scenario_target_state_changed)
        notification_thread.start()
        notification_thread.join(timeout=2)
        assert not notification_thread.is_alive()
        assert ui.scenario_advice_var.value == ""
        assert len(ui.root.callbacks) == 1
        ui.root.callbacks.pop()()
        assert "旧情境提示已撤下" in ui.scenario_advice_var.value
        unsubscribe()
        revision = store.scenario_target_revision
        store.notify_scenario_target_state_changed()
        assert store.scenario_target_revision == revision + 1
        assert ui.root.callbacks == []
        unsubscribe()
    finally:
        store.close()


def test_failed_target_mutation_does_not_advance_advice_generation(tmp_path: Path):
    store, tasks, _scenarios, advice = _environment(tmp_path)
    try:
        revision = advice.scenarios.advice_state_revision
        with pytest.raises(ValueError):
            tasks.set_application_enabled(999999, False)
        assert advice.scenarios.advice_state_revision == revision
    finally:
        store.close()
