from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import pytest

from super_brain.automation import WorkspaceService
from super_brain.automation_rules import AutomationRuleService
from super_brain.models import Sample
from super_brain.proactive_coordination import (
    MAX_CANDIDATES,
    MAX_LEDGER_ENTRIES,
    MAX_PREFERENCES_BYTES,
    MAX_SOURCE_ROWS,
    AttentionCandidate,
    CoordinationConfigError,
    CoordinationPreferenceStore,
    ProactiveCoordinationService,
    _candidate,
    _sort_candidates,
)
from super_brain.storage import LocalStore
from super_brain.scenario_advice import ScenarioAdviceService
from super_brain.scenarios import ScenarioService
from super_brain.tasking import TaskService
from super_brain.workflow import WorkflowRunner, WorkflowService


NOW = datetime(2026, 10, 24, 12, 0, tzinfo=timezone.utc)


def _candidate_for(kind: str, number: int, *, priority="reference", freshness="fresh", state=None):
    state = state or {
        "scenario": "scenario.recommended",
        "workflow": "workflow.failed",
        "automation": "automation.failed",
    }[kind]
    return _candidate(
        kind, f"source-{number}", state, priority, freshness,
        NOW.isoformat(), f"evidence-{number}",
    )


def _make_attention_workflow(tmp_path: Path, store: LocalStore):
    tasks = TaskService(store, sample_interval_seconds=10)
    executable = tmp_path / "attention-private-target.exe"
    executable.write_bytes(b"placeholder; never started in this test")
    app_id = tasks.register_application(str(executable))
    workspace_id = WorkspaceService(tasks).create_workspace(
        "AIC03_PRIVATE_WORKSPACE", "test only", [("application", app_id)],
    )
    workflows = WorkflowService(store, tasks)
    workflow_id = workflows.create_workflow(
        "AIC03_PRIVATE_WORKFLOW", "test only", {
            "on_failure": "stop",
            "steps": [
                {"id": "check", "type": "workspace_check", "workspace_id": workspace_id},
                {"id": "approve", "type": "approval", "workspace_id": workspace_id,
                 "prompt": "test approval"},
                {"id": "launch", "type": "workspace_launch", "workspace_id": workspace_id},
                {"id": "summary", "type": "execution_summary"},
            ],
        },
    )
    workflows.set_workflow_enabled(workflow_id, True, 1, user_confirmed=True)
    run_id = workflows.start_run(workflow_id, expected_version=1, user_confirmed=True)
    assert WorkflowRunner(store.database_path).run_to_checkpoint(run_id)["state"] == "awaiting_approval"
    return tasks, workflows, workflow_id, run_id


def _time_after_latest_event(workflows: WorkflowService, run_id: str) -> datetime:
    stamp = workflows.latest_attention_event_time(run_id)
    assert stamp is not None
    return datetime.fromisoformat(stamp.replace("Z", "+00:00")) + timedelta(seconds=2)


@pytest.fixture
def local_state(tmp_path: Path):
    store = LocalStore(tmp_path / "super-brain.sqlite3")
    tasks = TaskService(store, sample_interval_seconds=10)
    workflows = WorkflowService(store, tasks)
    automation = AutomationRuleService(store, tasks)
    coordinator = ProactiveCoordinationService(store, workflows, automation, tmp_path / "data", 10)
    try:
        yield tmp_path, store, tasks, workflows, automation, coordinator
    finally:
        store.close()


def test_preferences_default_opt_ins_off_and_round_trip_contains_only_allowlisted_fields(tmp_path):
    preferences = CoordinationPreferenceStore(tmp_path)
    initial, error = preferences.load()
    assert error is None
    assert initial.workflow_attention is False
    assert initial.automation_attention is False

    updated = preferences.set_subscription(workflow_attention=True, automation_attention=True)
    assert updated.workflow_attention and updated.automation_attention
    payload = preferences.path.read_bytes()
    decoded = json.loads(payload)
    assert set(decoded) == {
        "schema_version", "workflow_attention", "automation_attention", "ledger",
        "truncated_count", "updated_at_utc",
    }
    loaded, error = preferences.load()
    assert error is None and loaded == updated
    assert b"workflow_id" not in payload and b"path" not in payload and b"content" not in payload


def test_corrupt_duplicate_key_and_oversized_config_fail_closed_without_overwrite(tmp_path):
    preferences = CoordinationPreferenceStore(tmp_path)
    preferences.data_dir.mkdir(exist_ok=True)
    preferences.path.write_bytes(b'{"schema_version":1,"schema_version":1}')
    before = preferences.path.read_bytes()
    loaded, error = preferences.load()
    assert error and loaded.workflow_attention is False
    with pytest.raises(CoordinationConfigError):
        preferences.set_subscription(workflow_attention=True)
    assert preferences.path.read_bytes() == before

    preferences.path.write_bytes(b" " * (MAX_PREFERENCES_BYTES + 1))
    before = preferences.path.read_bytes()
    assert preferences.load()[1]
    with pytest.raises(CoordinationConfigError):
        preferences.set_subscription(automation_attention=True)
    assert preferences.path.read_bytes() == before


def test_preferences_reject_symlink_without_following_or_replacing(tmp_path):
    preferences = CoordinationPreferenceStore(tmp_path / "prefs")
    preferences.data_dir.mkdir()
    external = tmp_path / "external.json"
    external.write_text("private", encoding="utf-8")
    try:
        preferences.path.symlink_to(external)
    except (OSError, NotImplementedError):
        pytest.skip("symbolic links unavailable in this test environment")
    before = external.read_bytes()
    assert preferences.load()[1]
    with pytest.raises(CoordinationConfigError):
        preferences.set_subscription(workflow_attention=True)
    assert external.read_bytes() == before


def test_preferences_reject_hardlinked_config_without_replacing_shared_content(tmp_path):
    preferences = CoordinationPreferenceStore(tmp_path / "prefs")
    preferences.data_dir.mkdir()
    source = tmp_path / "shared.json"
    source.write_text("private", encoding="utf-8")
    try:
        os.link(source, preferences.path)
    except (OSError, NotImplementedError):
        pytest.skip("hard links unavailable in this test environment")
    before = source.read_bytes()
    assert preferences.load()[1]
    with pytest.raises(CoordinationConfigError):
        preferences.set_subscription(workflow_attention=True)
    assert source.read_bytes() == before


@pytest.mark.parametrize("bad_field,bad_value", [
    ("source_kind", {"unhashable": []}),
    ("state_code", ["workflow.failed"]),
    ("priority", {"unhashable": []}),
    ("freshness", ["fresh"]),
    ("disposition", {"unhashable": []}),
])
def test_corrupt_json_enum_types_are_reported_as_unknown_not_uncaught_errors(
    tmp_path, bad_field, bad_value,
):
    preferences = CoordinationPreferenceStore(tmp_path)
    item = _candidate_for("workflow", 90, state="workflow.failed", priority="general")
    preferences.reconcile(
        [item], [(item.source_kind, item.source_key_hash, item.state_code)], now=NOW,
        paused=False, do_not_disturb=False, truncated_count=0,
    )
    raw = json.loads(preferences.path.read_text(encoding="utf-8"))
    raw["ledger"][0][bad_field] = bad_value
    preferences.path.write_text(json.dumps(raw), encoding="utf-8")
    loaded, error = preferences.load()
    assert error is not None
    assert loaded.ledger == () and not loaded.workflow_attention


def test_atomic_save_failure_preserves_previous_settings(tmp_path):
    preferences = CoordinationPreferenceStore(tmp_path)
    initial = preferences.set_subscription(workflow_attention=True)
    previous = preferences.path.read_bytes()
    with patch("super_brain.proactive_coordination.os.replace", side_effect=OSError("injected")):
        with pytest.raises(CoordinationConfigError):
            preferences.set_subscription(automation_attention=True)
    assert preferences.path.read_bytes() == previous
    assert preferences.load()[0] == initial
    assert not list(tmp_path.glob(".proactive-coordination-*.tmp"))


def test_reconcile_deduplicates_same_event_and_keeps_bounded_ledger(tmp_path):
    preferences = CoordinationPreferenceStore(tmp_path)
    candidates = [_candidate_for("workflow", n) for n in range(MAX_LEDGER_ENTRIES)]
    assert all(candidates)
    observations = [(item.source_kind, item.source_key_hash, item.state_code) for item in candidates]
    saved, new, error = preferences.reconcile(
        candidates, observations, now=NOW, paused=False, do_not_disturb=False, truncated_count=0,
    )
    assert error is None and len(saved.ledger) == MAX_LEDGER_ENTRIES
    assert len(new) == MAX_LEDGER_ENTRIES
    saved_again, new_again, error = preferences.reconcile(
        candidates, observations, now=NOW + timedelta(seconds=1), paused=False,
        do_not_disturb=False, truncated_count=0,
    )
    assert error is None and not new_again
    assert len(saved_again.ledger) == MAX_LEDGER_ENTRIES
    assert len({entry.signature for entry in saved_again.ledger}) == MAX_LEDGER_ENTRIES


def test_reconcile_caps_history_even_when_input_exceeds_the_persistence_bound(tmp_path):
    preferences = CoordinationPreferenceStore(tmp_path)
    candidates = [_candidate_for("workflow", n) for n in range(MAX_LEDGER_ENTRIES + 20)]
    observations = [(item.source_kind, item.source_key_hash, item.state_code) for item in candidates]
    saved, _new, error = preferences.reconcile(
        candidates, observations, now=NOW, paused=False, do_not_disturb=False, truncated_count=0,
    )
    assert error is None and len(saved.ledger) == MAX_LEDGER_ENTRIES


def test_reconcile_status_transition_closes_old_signature_and_creates_new_once(tmp_path):
    preferences = CoordinationPreferenceStore(tmp_path)
    old = _candidate_for("workflow", 1, state="workflow.failed", priority="general")
    saved, new, error = preferences.reconcile(
        [old], [(old.source_kind, old.source_key_hash, old.state_code)], now=NOW,
        paused=False, do_not_disturb=False, truncated_count=0,
    )
    assert error is None and old.signature in new
    changed = _candidate_for("workflow", 1, state="workflow.needs_review", priority="general")
    saved, new, error = preferences.reconcile(
        [changed], [(changed.source_kind, changed.source_key_hash, changed.state_code)],
        now=NOW + timedelta(seconds=3), paused=False, do_not_disturb=False, truncated_count=0,
    )
    assert error is None and changed.signature in new
    states = {entry.signature: entry.disposition for entry in saved.ledger}
    assert states[old.signature] == "resolved"
    assert states[changed.signature] == "active"


def test_concurrent_reconcile_of_the_same_event_records_one_new_signature(tmp_path):
    preferences = CoordinationPreferenceStore(tmp_path)
    item = _candidate_for("workflow", 41, state="workflow.failed", priority="general")
    observation = [(item.source_kind, item.source_key_hash, item.state_code)]

    def reconcile(index):
        return preferences.reconcile(
            [item], observation, now=NOW + timedelta(seconds=index), paused=False,
            do_not_disturb=False, truncated_count=0,
        )

    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=8) as executor:
        results = list(executor.map(reconcile, range(8)))
    assert sum(item.signature in new for _saved, new, _error in results) == 1
    assert all(error is None for _saved, _new, error in results)
    assert len(preferences.load()[0].ledger) == 1


def test_snooze_ignore_and_undo_are_bounded_and_persisted(tmp_path):
    preferences = CoordinationPreferenceStore(tmp_path)
    item = _candidate_for("workflow", 7, state="workflow.needs_review", priority="general")
    preferences.reconcile([item], [(item.source_kind, item.source_key_hash, item.state_code)],
                          now=NOW, paused=False, do_not_disturb=False, truncated_count=0)
    until = NOW + timedelta(hours=1)
    saved = preferences.set_disposition(item.signature, "snoozed", now=NOW, snooze_until=until)
    assert saved.ledger[0].disposition == "snoozed"
    assert saved.ledger[0].snooze_until_utc == until.isoformat(timespec="seconds").replace("+00:00", "Z")
    restored = preferences.set_disposition(item.signature, "active", now=NOW + timedelta(minutes=1))
    assert restored.ledger[0].disposition == "active"
    ignored = preferences.set_disposition(item.signature, "ignored", now=NOW + timedelta(minutes=2))
    assert ignored.ledger[0].disposition == "ignored"
    with pytest.raises(CoordinationConfigError):
        preferences.set_disposition(item.signature, "snoozed", now=NOW, snooze_until=NOW + timedelta(days=8))


def test_candidate_sorting_prioritizes_freshness_then_priority_and_is_stable():
    items = [
        _candidate_for("workflow", 1, priority="reference", freshness="fresh"),
        _candidate_for("workflow", 2, priority="important", freshness="unknown"),
        _candidate_for("workflow", 3, priority="important", freshness="fresh"),
        _candidate_for("workflow", 4, priority="important", freshness="expired"),
    ]
    ordered = _sort_candidates(items)
    assert [item.priority for item in ordered] == ["important", "important", "important", "reference"]
    assert [item.freshness for item in ordered[:3]] == ["fresh", "unknown", "expired"]
    assert _sort_candidates(items) == ordered


def test_workflow_attention_reads_real_db_and_persists_no_names_paths_or_private_text(local_state):
    tmp_path, store, _tasks, workflows, automation, coordinator = local_state
    _tasks, workflows, _workflow_id, run_id = _make_attention_workflow(tmp_path, store)
    coordinator.set_subscription("workflow", True)
    before_runs = store.connection.execute("SELECT COUNT(*) FROM workflow_runs").fetchone()[0]
    snapshot = coordinator.refresh(now=_time_after_latest_event(workflows, run_id))
    assert len(snapshot.candidates) == 1
    item = snapshot.candidates[0]
    assert item.source_kind == "workflow" and item.state_code == "workflow.awaiting_approval"
    assert run_id not in repr(item)
    assert "AIC03_PRIVATE_WORKFLOW" not in repr(item)
    assert "attention-private-target.exe" not in repr(item)
    preference_bytes = coordinator.preferences.path.read_bytes()
    assert b"AIC03_PRIVATE_WORKFLOW" not in preference_bytes
    assert b"AIC03_PRIVATE_WORKSPACE" not in preference_bytes
    assert b"attention-private-target.exe" not in preference_bytes
    resolution = coordinator.resolve_route(item.signature)
    assert resolution.allowed and resolution.route == "workflow_center" and resolution.target_id == run_id
    assert store.connection.execute("SELECT COUNT(*) FROM workflow_runs").fetchone()[0] == before_runs
    assert store.connection.execute("SELECT status FROM workflow_approvals").fetchone()[0] == "pending"


def test_route_revalidation_rejects_changed_workflow_state_without_running_it(local_state):
    tmp_path, store, _tasks, workflows, _automation, coordinator = local_state
    _tasks, workflows, _workflow_id, run_id = _make_attention_workflow(tmp_path, store)
    coordinator.set_subscription("workflow", True)
    snapshot = coordinator.refresh(now=_time_after_latest_event(workflows, run_id))
    signature = snapshot.candidates[0].signature
    approval = workflows.pending_approvals()[0]
    workflows.decide_approval(approval["approval_id"], approved=False)
    resolution = coordinator.resolve_route(signature)
    assert not resolution.allowed
    assert "状态已变化" in resolution.reason or "证据已过期" in resolution.reason
    assert store.connection.execute("SELECT state FROM workflow_runs WHERE run_id=?", (run_id,)).fetchone()[0] != "running"


def test_fresh_opted_in_scenario_routes_on_worker_and_revocation_invalidates_route(local_state):
    tmp_path, store, _tasks, workflows, automation, coordinator = local_state
    now = datetime.now(timezone.utc)
    sample_time = now - timedelta(seconds=2)
    store.record_sample(Sample(
        collected_at=sample_time, monotonic_seconds=1.0, cpu_name="synthetic only",
        cpu_percent=20.0, cpu_frequency_ghz=2.6, memory_total_bytes=8 * 1024**3,
        memory_percent=30.0, power_state="plugged_in",
    ))
    scenarios = ScenarioService(store, tmp_path, now=lambda: now)
    advice = ScenarioAdviceService(scenarios)
    scenario_id = scenarios.create_card(
        "AIC03_PRIVATE_SCENARIO", "private description", [("feature", "coordination.center")],
        {"power_state": "plugged_in", "device_state": "normal"},
    )
    advice.set_card_enabled(scenario_id, True)
    evaluation = advice.evaluate_and_revalidate("manual_refresh")
    assert evaluation.presentation_revalidated and evaluation.recommendations[0].state == "recommended"

    snapshot = coordinator.refresh(evaluation, now=now + timedelta(seconds=1))
    assert len(snapshot.candidates) == 1
    candidate = snapshot.candidates[0]
    assert candidate.source_kind == "scenario" and candidate.freshness == "fresh"
    assert "AIC03_PRIVATE_SCENARIO" not in repr(candidate)

    # This is the same thread pool boundary the app uses for route resolution.
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=1) as executor:
        resolution = executor.submit(coordinator.resolve_route, candidate.signature).result(timeout=3)
    assert resolution.allowed and resolution.route == "scenario_center"
    assert resolution.target_id == scenario_id
    assert store.connection.execute("SELECT COUNT(*) FROM workflow_runs").fetchone()[0] == 0

    advice.set_card_enabled(scenario_id, False)
    stale = coordinator.resolve_route(candidate.signature)
    assert not stale.allowed and "变化" in stale.reason


def test_global_pause_and_dnd_suppress_new_candidates_but_show_only_historical_readonly_status(local_state):
    tmp_path, store, _tasks, workflows, _automation, coordinator = local_state
    _tasks, _workflows, _workflow_id, _run_id = _make_attention_workflow(tmp_path, store)
    coordinator.set_subscription("workflow", True)
    run_id = str(store.connection.execute("SELECT run_id FROM workflow_runs").fetchone()[0])
    workflows = WorkflowService(store)
    initial = coordinator.refresh(now=_time_after_latest_event(workflows, run_id))
    assert initial.candidates

    store.set_scenario_advice_settings(paused=True)
    paused = coordinator.refresh(now=datetime.now(timezone.utc))
    assert paused.paused and not paused.candidates
    assert any(item.signature == initial.candidates[0].signature for item in paused.history)
    assert "暂停" in paused.status

    store.set_scenario_advice_settings(paused=False, do_not_disturb=True)
    dnd = coordinator.refresh(now=datetime.now(timezone.utc))
    assert dnd.do_not_disturb and not dnd.candidates
    assert any(item.signature == initial.candidates[0].signature for item in dnd.history)
    assert "勿扰" in dnd.status


def test_default_off_does_not_query_workflow_or_automation_rows(local_state):
    _tmp_path, _store, _tasks, workflows, automation, coordinator = local_state
    workflows.list_runs = lambda **_kwargs: pytest.fail("workflow source read while opt-in is off")
    automation.activities = lambda **_kwargs: pytest.fail("automation source read while opt-in is off")
    snapshot = coordinator.refresh(now=NOW)
    assert not snapshot.candidates
    assert snapshot.preferences.workflow_attention is False
    assert snapshot.preferences.automation_attention is False


def test_acknowledged_automation_activity_resolves_its_old_attention_entry(local_state):
    _tmp_path, _store, _tasks, _workflows, automation, coordinator = local_state
    now = datetime.now(timezone.utc)
    row = {
        "activity_id": 71, "run_id": "run-71", "activity_type": "notification",
        "created_at_utc": now.isoformat(timespec="seconds"), "acknowledged_at_utc": None,
        "run_state": "failed",
    }
    automation.activities = lambda **_kwargs: [dict(row)]
    coordinator.set_subscription("automation", True)
    first = coordinator.refresh(now=now)
    assert first.candidates and first.candidates[0].source_kind == "automation"
    old_signature = first.candidates[0].signature

    row["acknowledged_at_utc"] = (now + timedelta(seconds=1)).isoformat(timespec="seconds")
    second = coordinator.refresh(now=now + timedelta(seconds=2))
    assert not second.candidates
    assert any(item.signature == old_signature and item.disposition == "resolved" for item in second.history)


def test_sqlite_lock_or_read_failure_degrades_to_unknown_without_new_candidate(local_state, monkeypatch):
    _tmp_path, store, _tasks, workflows, _automation, coordinator = local_state
    coordinator.set_subscription("workflow", True)

    def fail_read(**_kwargs):
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(store, "_scenario_advice_connection", fail_read)
    snapshot = coordinator.refresh(now=NOW)
    assert not snapshot.candidates
    assert "未知" in snapshot.status


def test_unknown_or_expired_workflow_evidence_is_never_important(local_state):
    _tmp_path, _store, _tasks, _workflows, _automation, coordinator = local_state
    candidate, _observation, _route = coordinator._workflow_candidate(
        {"run_id": "bounded-id", "state": "awaiting_approval", "workflow_version": 1},
        "not-a-timestamp", NOW,
    )
    assert candidate is not None
    assert candidate.freshness == "unknown" and candidate.priority == "reference"
    expired, _observation, _route = coordinator._workflow_candidate(
        {"run_id": "bounded-id", "state": "awaiting_approval", "workflow_version": 1},
        (NOW - timedelta(days=10)).isoformat(), NOW,
    )
    assert expired is not None
    assert expired.freshness == "expired" and expired.priority == "reference"


def test_unknown_or_oversized_database_state_is_sanitized_and_not_persisted(local_state):
    _tmp_path, _store, _tasks, _workflows, _automation, coordinator = local_state
    private = "AIC03_PRIVATE_" + "X" * 2000
    candidate, observation, _route = coordinator._workflow_candidate(
        {"run_id": private, "state": private, "workflow_version": 1}, NOW.isoformat(), NOW,
    )
    assert candidate is None and observation is None
    bounded, _observation, _route = coordinator._workflow_candidate(
        {"run_id": "valid-id", "state": private, "workflow_version": 1}, NOW.isoformat(), NOW,
    )
    assert bounded is not None and bounded.state_code == "workflow.unknown"
    assert private not in repr(bounded)
    assert len(bounded.why) <= 240


def test_coordinator_respects_source_and_candidate_caps(local_state):
    _tmp_path, _store, _tasks, workflows, automation, coordinator = local_state
    coordinator.set_subscription("workflow", True)
    many = []
    for index in range(MAX_SOURCE_ROWS + 5):
        item = _candidate_for("workflow", index, state="workflow.failed", priority="general")
        many.append({
            "run_id": f"r{index}", "state": "failed", "workflow_version": 1,
            "created_at_utc": NOW.isoformat(),
        })
    workflows.list_runs = lambda **_kwargs: many
    workflows.latest_attention_event_time = lambda _run_id, **_kwargs: NOW.isoformat()
    snapshot = coordinator.refresh(now=NOW)
    assert len(snapshot.candidates) <= MAX_CANDIDATES
    assert snapshot.truncated_count > 0
    assert "查询上限" in snapshot.status or "候选超出" in snapshot.status


def test_route_for_unknown_signature_fails_without_calling_any_action_service(local_state):
    _tmp_path, _store, _tasks, workflows, automation, coordinator = local_state
    workflows.start_run = lambda *_args, **_kwargs: pytest.fail("route created a workflow run")
    automation.claim_next = lambda *_args, **_kwargs: pytest.fail("route claimed automation")
    result = coordinator.resolve_route(hashlib.sha256(b"not-present").hexdigest())
    assert not result.allowed and result.target_id is None


def test_json_ledger_contains_only_hashes_enums_timestamps_and_fixed_codes(tmp_path):
    preferences = CoordinationPreferenceStore(tmp_path)
    item = _candidate_for("workflow", 11, priority="important")
    saved, _new, error = preferences.reconcile(
        [item], [(item.source_kind, item.source_key_hash, item.state_code)], now=NOW,
        paused=False, do_not_disturb=False, truncated_count=0,
    )
    assert error is None
    payload = json.loads(preferences.path.read_text(encoding="utf-8"))
    encoded = json.dumps(payload)
    assert item.source_key_hash in encoded and item.signature in encoded
    for forbidden in ("run_id", "workflow_id", "private", "path", "title", "content", "payload"):
        assert forbidden not in encoded
    assert len(saved.ledger) == 1


def test_new_coordination_modules_have_no_network_or_external_command_capability():
    root = Path(__file__).parents[1] / "src" / "super_brain"
    core = (root / "proactive_coordination.py").read_text(encoding="utf-8")
    gui = (root / "proactive_coordination_gui.py").read_text(encoding="utf-8")
    combined = core + gui
    for forbidden in ("import requests", "urllib.request", "http.client", "import socket",
                      "subprocess.", "shell=True", "os.system(", "eval("):
        assert forbidden not in combined
    assert "Toplevel" in gui and "after(" not in gui
