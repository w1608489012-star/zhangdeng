from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import pytest

from super_brain.automation import WorkspaceService
from super_brain.config import write_default_config
from super_brain.models import Sample
from super_brain.scenario_advice import ScenarioAdviceService
from super_brain.scenarios import ScenarioService
from super_brain.storage import LocalStore
from super_brain.tasking import TaskService


def _environment(root: Path):
    now = datetime.now(timezone.utc)
    store = LocalStore(root / "scenario-advice-fix02.sqlite3")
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


def _workspace_card(root: Path, *, target_type: str = "application"):
    store, tasks, scenarios, advice = _environment(root)
    if target_type == "application":
        executable = root / "fixture.exe"
        executable.write_bytes(b"isolated test fixture")
        target_id = tasks.register_application(str(executable))
    else:
        directory = root / "authorized-directory"
        directory.mkdir()
        target_id = tasks.register_file_directory(
            str(directory), allow_search=False, allow_rename=False,
            allow_open_directory=True,
        )
    workspace_id = WorkspaceService(tasks).create_workspace(
        "Review workspace", "", [(target_type, target_id)],
    )
    card_id = scenarios.create_card("Workspace review", "", [("workspace", workspace_id)], {})
    advice.set_card_enabled(card_id, True)
    pending = advice.evaluate("app_open")
    assert pending.newly_presented_ids == (card_id,)
    assert pending.recommendations[0].state == "recommended"
    return store, tasks, scenarios, advice, workspace_id, target_id, card_id, pending


def _workflow_card(root: Path):
    store, tasks, scenarios, advice = _environment(root)
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with store.connection:
        store.connection.execute(
            """INSERT INTO workflows
               (workflow_id,name,description,version,enabled,authorized_version,
                created_at_utc,updated_at_utc,deleted_at_utc)
               VALUES ('wf-fix02','Review workflow','',1,1,1,?,?,NULL)""",
            (now, now),
        )
    card_id = scenarios.create_card("Workflow review", "", [("workflow", "wf-fix02")], {})
    advice.set_card_enabled(card_id, True)
    pending = advice.evaluate("app_open")
    assert pending.newly_presented_ids == (card_id,)
    assert pending.recommendations[0].state == "recommended"
    return store, tasks, scenarios, advice, card_id, pending


def test_revoked_application_permission_invalidates_pending_advice(tmp_path: Path):
    store, tasks, _scenarios, advice, _workspace, app_id, card_id, pending = _workspace_card(tmp_path)
    try:
        tasks.set_application_enabled(app_id, False)
        checked = advice.revalidate_presentation(pending)
        assert checked.newly_presented_ids == ()
        assert checked.recommendations[0].scenario_id == card_id
        assert checked.recommendations[0].state == "unavailable"
        assert checked.recommendations[0].items[0].state == "unavailable"
    finally:
        store.close()


def test_revoked_directory_permission_invalidates_pending_advice(tmp_path: Path):
    store, tasks, _scenarios, advice, _workspace, directory_id, _card_id, pending = _workspace_card(
        tmp_path, target_type="directory",
    )
    try:
        tasks.set_file_directory_grant(
            directory_id, "filesystem.open_directory", "filesystem.open_directory", False,
        )
        checked = advice.revalidate_presentation(pending)
        assert checked.newly_presented_ids == ()
        assert checked.recommendations[0].state == "unavailable"
    finally:
        store.close()


@pytest.mark.parametrize("change", ["disabled", "deleted"])
def test_workspace_lifecycle_change_invalidates_pending_advice(tmp_path: Path, change: str):
    store, _tasks, _scenarios, advice, workspace_id, _target_id, _card_id, pending = _workspace_card(tmp_path)
    try:
        workspaces = WorkspaceService(_tasks)
        if change == "disabled":
            workspaces.set_workspace_enabled(workspace_id, False)
        else:
            workspaces.delete_workspace(workspace_id)
        checked = advice.revalidate_presentation(pending)
        assert checked.newly_presented_ids == ()
        assert checked.recommendations[0].state in {"unavailable", "unknown"}
    finally:
        store.close()


@pytest.mark.parametrize("change", ["version", "authorization", "disabled", "deleted"])
def test_workflow_lifecycle_and_authorization_change_invalidates_pending_advice(
    tmp_path: Path, change: str,
):
    store, _tasks, _scenarios, advice, _card_id, pending = _workflow_card(tmp_path)
    try:
        with store.connection:
            if change == "version":
                store.connection.execute(
                    "UPDATE workflows SET version=2 WHERE workflow_id='wf-fix02'",
                )
            elif change == "authorization":
                store.connection.execute(
                    "UPDATE workflows SET authorized_version=NULL WHERE workflow_id='wf-fix02'",
                )
            elif change == "disabled":
                store.connection.execute(
                    "UPDATE workflows SET enabled=0, authorized_version=NULL WHERE workflow_id='wf-fix02'",
                )
            else:
                store.connection.execute(
                    "UPDATE workflows SET enabled=0, authorized_version=NULL, deleted_at_utc=? "
                    "WHERE workflow_id='wf-fix02'",
                    (datetime.now(timezone.utc).isoformat(timespec="seconds"),),
                )
        checked = advice.revalidate_presentation(pending)
        assert checked.newly_presented_ids == ()
        assert checked.recommendations[0].state in {"unavailable", "unknown"}
    finally:
        store.close()


def test_unchanged_valid_target_keeps_pending_advice(tmp_path: Path):
    store, _tasks, _scenarios, advice, _workspace, _target_id, card_id, pending = _workspace_card(tmp_path)
    try:
        checked = advice.revalidate_presentation(pending)
        assert checked.presentation_revalidated is True
        assert checked.newly_presented_ids == (card_id,)
        assert checked.recommendations[0].state == "recommended"
    finally:
        store.close()


def test_target_revalidation_sqlite_failure_does_not_return_a_stale_candidate(tmp_path: Path, monkeypatch):
    store, _tasks, scenarios, advice, _workspace, _target_id, _card_id, pending = _workspace_card(tmp_path)
    try:
        def fail_read(*_args, **_kwargs):
            raise sqlite3.OperationalError("database is locked")

        monkeypatch.setattr(scenarios, "recommendations", fail_read)
        with pytest.raises(sqlite3.OperationalError):
            advice.revalidate_presentation(pending)
    finally:
        store.close()
