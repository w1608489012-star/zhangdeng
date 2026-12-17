from __future__ import annotations

import json
import shutil
import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from super_brain.config import write_default_config
from super_brain.automation import WorkspaceService
from super_brain.models import Sample
from super_brain.scenario_advice import ScenarioAdviceService
from super_brain.scenarios import ScenarioService
from super_brain.storage import LocalStore
from super_brain.tasking import TaskService

ROOT = Path(__file__).resolve().parents[1]
V11_FIXTURE = ROOT / "tests" / "fixtures" / "sb006a-schema-v11.sqlite3"


def _env(tmp_path: Path, *, now: datetime | None = None):
    timestamp = now or datetime.now(timezone.utc)
    store = LocalStore(tmp_path / "super-brain.sqlite3")
    TaskService(store, 10)
    write_default_config(tmp_path / "config.ini")
    scenarios = ScenarioService(store, tmp_path, now=lambda: timestamp)
    advice = ScenarioAdviceService(scenarios)
    return store, scenarios, advice, timestamp


def _sample(store: LocalStore, at: datetime, *, power: str = "plugged_in") -> None:
    store.record_sample(Sample(
        collected_at=at, monotonic_seconds=1.0, cpu_name="Fixture CPU",
        cpu_percent=14.0, cpu_frequency_ghz=2.6, memory_total_bytes=16 * 1024**3,
        memory_percent=40.0, power_state=power,
    ))


def _card(scenarios: ScenarioService, advice: ScenarioAdviceService, *, conditions=None,
          name="Test scene") -> str:
    scenario_id = scenarios.create_card(
        name, "private description marker", [("feature", "coordination.center")], conditions,
    )
    assert advice.store.scenario_card(scenario_id)["proactive_enabled"] == 0
    advice.set_card_enabled(scenario_id, True)
    return scenario_id


def _evaluate(advice: ScenarioAdviceService, trigger: str = "manual_refresh"):
    return advice.evaluate(trigger, manual_view=True)


def test_v11_real_database_migrates_to_v12_and_old_cards_stay_off(tmp_path: Path):
    database = tmp_path / "copied-v11.sqlite3"
    shutil.copy2(V11_FIXTURE, database)
    connection = sqlite3.connect(database)
    timestamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    scenario_id = "e" * 32
    try:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 11
        before_samples = connection.execute("SELECT COUNT(*) FROM samples").fetchone()[0]
        before_cases = connection.execute("SELECT COUNT(*) FROM health_cases").fetchone()[0]
        connection.execute(
            """INSERT INTO scenario_cards
               (scenario_id,name,description,conditions_json,enabled,version,sort_order,created_at_utc,updated_at_utc)
               VALUES (?, 'legacy card', '', '{}', 1, 1, 0, ?, ?)""",
            (scenario_id, timestamp, timestamp),
        )
        connection.execute(
            "INSERT INTO scenario_card_items VALUES (?, 0, 'feature', 'coordination.center')",
            (scenario_id,),
        )
        connection.execute(
            """INSERT INTO scenario_card_audit
               (scenario_id,action,version,occurred_at_utc,details_json)
               VALUES (?, 'created', 1, ?, '{}')""",
            (scenario_id, timestamp),
        )
        connection.commit()
    finally:
        connection.close()

    store = LocalStore(database)
    try:
        assert store.schema_version == 12
        assert store.scenario_card(scenario_id)["proactive_enabled"] == 0
        assert store.scenario_advice_settings() == {"paused": False, "do_not_disturb": False}
        assert store.connection.execute("SELECT COUNT(*) FROM samples").fetchone()[0] == before_samples
        assert store.connection.execute("SELECT COUNT(*) FROM health_cases").fetchone()[0] == before_cases
        assert store.connection.execute(
            "SELECT action FROM scenario_card_audit WHERE scenario_id = ?", (scenario_id,),
        ).fetchone()[0] == "created"
        assert store.connection.execute("PRAGMA foreign_key_check").fetchall() == []
    finally:
        store.close()


def test_v11_to_v12_failure_rolls_back_column_tables_and_history(tmp_path: Path):
    database = tmp_path / "failed-v12.sqlite3"
    shutil.copy2(V11_FIXTURE, database)

    class FailingStore(LocalStore):
        def _create_v12_schema(self) -> None:
            super()._create_v12_schema()
            raise RuntimeError("injected advice migration failure")

    with pytest.raises(RuntimeError, match="injected advice migration failure"):
        FailingStore(database)
    connection = sqlite3.connect(database)
    try:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 11
        assert "proactive_enabled" not in {row[1] for row in connection.execute("PRAGMA table_info(scenario_cards)")}
        objects = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert not {"scenario_advice_settings", "scenario_advice_state"} & objects
        assert connection.execute("SELECT COUNT(*) FROM samples").fetchone()[0] == 1
        assert connection.execute("SELECT COUNT(*) FROM health_cases").fetchone()[0] == 1
    finally:
        connection.close()


@pytest.mark.parametrize("defect", ["trigger", "partial_advice_table"])
def test_malicious_or_partial_v11_schema_is_rejected_without_mutation(tmp_path: Path, defect: str):
    database = tmp_path / f"bad-v11-{defect}.sqlite3"
    shutil.copy2(V11_FIXTURE, database)
    connection = sqlite3.connect(database)
    try:
        if defect == "trigger":
            connection.execute(
                "CREATE TRIGGER unexpected_scenario_trigger AFTER INSERT ON scenario_cards "
                "BEGIN SELECT 1; END"
            )
        else:
            connection.execute("CREATE TABLE scenario_advice_state (unreviewed TEXT)")
        connection.commit()
    finally:
        connection.close()

    with pytest.raises(RuntimeError):
        LocalStore(database)
    connection = sqlite3.connect(database)
    try:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 11
        assert "proactive_enabled" not in {row[1] for row in connection.execute("PRAGMA table_info(scenario_cards)")}
        assert connection.execute("SELECT COUNT(*) FROM samples").fetchone()[0] == 1
    finally:
        connection.close()


def test_old_cards_default_off_and_enable_setting_persists_across_reopen(tmp_path: Path):
    store, scenarios, advice, _now = _env(tmp_path)
    scenario_id = scenarios.create_card("Old behavior", "", [("feature", "coordination.center")])
    try:
        assert advice.has_enabled_cards() is False
        assert advice.evaluate("app_open").recommendations == ()
        assert store.scenario_card(scenario_id)["proactive_enabled"] == 0
        advice.set_card_enabled(scenario_id, True)
        advice.set_global(paused=True, do_not_disturb=True)
        store.close()
        reopened = LocalStore(tmp_path / "super-brain.sqlite3")
        try:
            assert reopened.scenario_card(scenario_id)["proactive_enabled"] == 1
            assert reopened.scenario_advice_enabled_count() == 1
            assert reopened.scenario_advice_settings() == {"paused": True, "do_not_disturb": True}
            reopened.set_scenario_proactive_enabled(scenario_id, False)
            assert reopened.scenario_advice_enabled_count() == 0
        finally:
            reopened.close()
    finally:
        try:
            store.close()
        except sqlite3.Error:
            pass


def test_trigger_allowlist_and_default_off_avoid_diagnostics_work(tmp_path: Path, monkeypatch):
    _store, scenarios, advice, _now = _env(tmp_path)
    called = []
    monkeypatch.setattr(scenarios, "recommendations", lambda *_args, **_kwargs: called.append(True) or ())
    try:
        assert advice.evaluate("app_open").recommendations == ()
        assert called == []
        with pytest.raises(ValueError, match="白名单"):
            advice.evaluate("arbitrary_command")
    finally:
        scenarios.store.close()


def test_unknown_and_stale_evidence_never_create_candidate(tmp_path: Path):
    store, scenarios, advice, now = _env(tmp_path)
    scenario_id = _card(scenarios, advice, conditions={"power_state": "plugged_in"})
    try:
        no_sample = _evaluate(advice)
        assert no_sample.newly_presented_ids == ()
        assert no_sample.recommendations[0].state == "unknown"
        _sample(store, now - timedelta(seconds=90))
        stale = _evaluate(advice)
        assert stale.newly_presented_ids == ()
        assert stale.recommendations[0].evidence.power_state == "unknown"
        assert store.scenario_advice_state(scenario_id)["observed_state"] == "unknown"
    finally:
        store.close()


def test_matching_transition_surfaces_once_and_evidence_change_can_resurface(tmp_path: Path):
    store, scenarios, advice, now = _env(tmp_path)
    scenario_id = _card(scenarios, advice)
    try:
        _sample(store, now)
        first = _evaluate(advice)
        assert first.newly_presented_ids == (scenario_id,)
        repeated = _evaluate(advice, "app_return")
        assert repeated.newly_presented_ids == ()
        _sample(store, now, power="unplugged")
        changed = _evaluate(advice, "device_state_changed")
        assert changed.recommendations[0].state == "recommended"
        assert changed.newly_presented_ids == (scenario_id,)
    finally:
        store.close()


def test_not_matched_to_matched_transition_is_a_candidate(tmp_path: Path):
    store, scenarios, advice, now = _env(tmp_path)
    scenario_id = _card(scenarios, advice, conditions={"power_state": "plugged_in"})
    try:
        _sample(store, now, power="unplugged")
        assert _evaluate(advice).newly_presented_ids == ()
        _sample(store, now, power="plugged_in")
        result = _evaluate(advice)
        assert result.recommendations[0].state == "recommended"
        assert result.newly_presented_ids == (scenario_id,)
    finally:
        store.close()


def test_do_not_disturb_suppresses_marker_without_queuing_a_later_duplicate(tmp_path: Path):
    store, scenarios, advice, now = _env(tmp_path)
    scenario_id = _card(scenarios, advice)
    try:
        _sample(store, now)
        advice.set_global(do_not_disturb=True)
        assert _evaluate(advice).newly_presented_ids == ()
        advice.set_global(do_not_disturb=False)
        assert _evaluate(advice).newly_presented_ids == ()
        _sample(store, now, power="unplugged")
        assert _evaluate(advice).newly_presented_ids == (scenario_id,)
    finally:
        store.close()


def test_pause_suppresses_automatic_work_but_manual_panel_remains_read_only(tmp_path: Path):
    store, scenarios, advice, now = _env(tmp_path)
    scenario_id = _card(scenarios, advice)
    try:
        _sample(store, now)
        advice.set_global(paused=True)
        automatic = advice.evaluate("app_return")
        assert automatic.recommendations == ()
        manual = advice.evaluate("manual_refresh", manual_view=True)
        assert manual.recommendations[0].state == "recommended"
        assert manual.newly_presented_ids == ()
        assert store.scenario_advice_state(scenario_id) is None
        advice.set_global(paused=False)
        assert _evaluate(advice).newly_presented_ids == (scenario_id,)
        assert store.connection.execute("SELECT COUNT(*) FROM tasks").fetchone()[0] == 0
        assert store.connection.execute("SELECT COUNT(*) FROM workflow_runs").fetchone()[0] == 0
    finally:
        store.close()


def test_ignore_applies_to_current_signature_only(tmp_path: Path):
    store, scenarios, advice, now = _env(tmp_path)
    scenario_id = _card(scenarios, advice)
    try:
        _sample(store, now)
        result = _evaluate(advice)
        advice.ignore(result.recommendations[0])
        assert _evaluate(advice).newly_presented_ids == ()
        _sample(store, now, power="unplugged")
        assert _evaluate(advice).newly_presented_ids == (scenario_id,)
        state = store.scenario_advice_state(scenario_id)
        assert state["ignored_signature"] != state["evidence_signature"]
    finally:
        store.close()


def test_snooze_is_finite_and_rearms_on_the_next_event_after_expiry(tmp_path: Path):
    store, scenarios, advice, now = _env(tmp_path)
    scenario_id = _card(scenarios, advice, conditions={"power_state": "plugged_in"})
    try:
        _sample(store, now)
        result = _evaluate(advice)
        advice.snooze(result.recommendations[0], 15)
        with pytest.raises(ValueError, match="1 分钟至 7 天"):
            advice.snooze(result.recommendations[0], 10081)
        assert _evaluate(advice).newly_presented_ids == ()
        state = store.scenario_advice_state(scenario_id)
        assert state["snooze_until_utc"] is not None
        with store.connection:
            store.connection.execute(
                "UPDATE scenario_advice_state SET snooze_until_utc = ? WHERE scenario_id = ?",
                ((datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat(timespec="seconds"), scenario_id),
            )
        # Expiry does not schedule a timer or emit a marker by itself. The
        # following explicit evaluation is the next allowed event.
        assert store.scenario_advice_state(scenario_id)["presented_signature"] is None
        assert _evaluate(advice).newly_presented_ids == (scenario_id,)
        assert _evaluate(advice).newly_presented_ids == ()
        _sample(store, now, power="unplugged")
        assert _evaluate(advice).newly_presented_ids == ()
        _sample(store, now, power="plugged_in")
        assert _evaluate(advice).newly_presented_ids == (scenario_id,)
    finally:
        store.close()


def test_clear_state_does_not_delete_cards_or_card_audit(tmp_path: Path):
    store, scenarios, advice, now = _env(tmp_path)
    scenario_id = _card(scenarios, advice)
    try:
        _sample(store, now)
        _evaluate(advice)
        audit_before = store.scenario_card_audit(scenario_id)
        assert store.scenario_advice_state(scenario_id) is not None
        advice.clear_state()
        assert store.scenario_advice_state(scenario_id) is None
        assert store.scenario_card(scenario_id) is not None
        assert store.scenario_card_audit(scenario_id) == audit_before
    finally:
        store.close()


def test_card_edit_disable_delete_and_target_revocation_invalidate_old_suggestions(tmp_path: Path):
    store, scenarios, advice, now = _env(tmp_path)
    scenario_id = _card(scenarios, advice)
    try:
        _sample(store, now)
        old = _evaluate(advice).recommendations[0]
        new_version = scenarios.update_card(
            scenario_id, old.version, "Edited", "", [("feature", "coordination.center")], {},
        )
        assert new_version == old.version + 1
        assert store.scenario_advice_state(scenario_id) is None
        assert not scenarios.revalidate_route(old, 0).allowed
        current = _evaluate(advice).recommendations[0]
        scenarios.set_enabled(scenario_id, current.version, False)
        assert store.scenario_advice_state(scenario_id) is None
        assert not scenarios.revalidate_route(current, 0).allowed
    finally:
        store.close()


def test_revoked_workspace_permission_invalidates_old_candidate_without_resurfacing(tmp_path: Path):
    store, scenarios, advice, now = _env(tmp_path)
    try:
        executable = tmp_path / "Authorized app.exe"
        executable.write_bytes(b"isolated local fixture")
        tasks = TaskService(store, 10)
        application_id = tasks.register_application(str(executable))
        workspace_id = WorkspaceService(tasks).create_workspace(
            "Authorized workspace", "", [("application", application_id)],
        )
        scenario_id = scenarios.create_card(
            "Workspace status", "", [("workspace", workspace_id)], {},
        )
        advice.set_card_enabled(scenario_id, True)
        _sample(store, now)
        first = _evaluate(advice)
        old = first.recommendations[0]
        assert first.newly_presented_ids == (scenario_id,)
        assert old.items[0].state == "ready"
        tasks.set_application_enabled(application_id, False)
        changed = _evaluate(advice)
        assert changed.newly_presented_ids == ()
        assert changed.recommendations[0].state == "unavailable"
        assert not scenarios.revalidate_route(old, 0).allowed
        assert store.connection.execute("SELECT COUNT(*) FROM workspace_runs").fetchone()[0] == 0
    finally:
        store.close()


def test_workflow_version_change_and_card_delete_remove_stale_advice_state(tmp_path: Path):
    store, scenarios, advice, now = _env(tmp_path)
    timestamp = now.isoformat(timespec="seconds")
    with store.connection:
        store.connection.execute(
            """INSERT INTO workflows(workflow_id,name,description,version,enabled,authorized_version,
                   created_at_utc,updated_at_utc,deleted_at_utc)
               VALUES('wf-safe','Safe workflow','',1,1,1,?,?,NULL)""",
            (timestamp, timestamp),
        )
    scenario_id = scenarios.create_card("Workflow status", "", [("workflow", "wf-safe")], {})
    advice.set_card_enabled(scenario_id, True)
    try:
        _sample(store, now)
        first = _evaluate(advice)
        old = first.recommendations[0]
        assert first.newly_presented_ids == (scenario_id,)
        with store.connection:
            store.connection.execute("UPDATE workflows SET version = 2 WHERE workflow_id = 'wf-safe'")
        changed = _evaluate(advice)
        assert changed.newly_presented_ids == ()
        assert changed.recommendations[0].state == "unavailable"
        assert not scenarios.revalidate_route(old, 0).allowed
        current = store.scenario_card(scenario_id)
        scenarios.delete_card(scenario_id, current["version"], user_confirmed=True)
        assert store.scenario_advice_state(scenario_id) is None
        assert store.scenario_card(scenario_id) is None
        assert store.scenario_card_audit(scenario_id)[0]["action"] == "deleted"
    finally:
        store.close()


def test_no_sample_with_no_explicit_conditions_is_unknown_and_cannot_route(tmp_path: Path):
    store, scenarios, advice, _now = _env(tmp_path)
    scenario_id = _card(scenarios, advice)
    try:
        result = _evaluate(advice)
        recommendation = result.recommendations[0]
        assert recommendation.scenario_id == scenario_id
        assert recommendation.state == "unknown"
        assert result.newly_presented_ids == ()
        assert not scenarios.revalidate_route(recommendation, 0).allowed
    finally:
        store.close()


def test_cancel_unknown_or_corrupt_inputs_never_create_tasks_or_workflow_approvals(tmp_path: Path):
    store, scenarios, advice, now = _env(tmp_path)
    scenario_id = _card(scenarios, advice)
    cancel = threading.Event()
    cancel.set()
    try:
        with pytest.raises(Exception):
            advice.evaluate("manual_refresh", cancel, manual_view=True)
        _sample(store, now)
        with store.connection:
            store.connection.execute(
                "UPDATE scenario_cards SET conditions_json = 'not-json' WHERE scenario_id = ?",
                (scenario_id,),
            )
        result = _evaluate(advice)
        assert result.recommendations[0].state == "unknown"
        assert result.newly_presented_ids == ()
        assert store.connection.execute("SELECT COUNT(*) FROM tasks").fetchone()[0] == 0
        assert store.connection.execute("SELECT COUNT(*) FROM workflow_approvals").fetchone()[0] == 0
        assert store.connection.execute("SELECT COUNT(*) FROM workspace_runs").fetchone()[0] == 0
    finally:
        store.close()


def test_cross_store_concurrent_triggers_claim_a_transition_once(tmp_path: Path):
    store, scenarios, advice, now = _env(tmp_path)
    scenario_id = _card(scenarios, advice)
    second = LocalStore(tmp_path / "super-brain.sqlite3")
    try:
        _sample(store, now)
        recommendation = scenarios.recommendations()[0]
        entry = advice._entry(recommendation)
        timestamp = now.isoformat(timespec="seconds")
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [
                pool.submit(repository.record_scenario_advice_evaluation, [entry], evaluated_at_utc=timestamp)
                for repository in (store, second)
            ]
            results = [future.result(timeout=3) for future in futures]
        assert sum(result.count(scenario_id) for result in results) == 1
        assert sum(bool(result) for result in results) == 1
    finally:
        second.close()
        store.close()


def test_advice_state_persists_only_private_free_hashes_and_bounded_status(tmp_path: Path):
    store, scenarios, advice, now = _env(tmp_path)
    scenario_id = _card(scenarios, advice, name="private scene name marker")
    try:
        _sample(store, now)
        _evaluate(advice)
        state = store.scenario_advice_state(scenario_id)
        encoded = json.dumps(state, sort_keys=True)
        assert "private scene name marker" not in encoded
        assert "private description marker" not in encoded
        assert "Fixture CPU" not in encoded
        assert "coordination.center" not in encoded
        assert len(state["evidence_signature"]) == 64
        columns = {row["name"] for row in store.connection.execute("PRAGMA table_info(scenario_advice_state)")}
        assert columns <= {
            "scenario_id", "card_version", "observed_state", "evidence_signature",
            "presented_signature", "ignored_signature", "snoozed_signature",
            "snooze_until_utc", "updated_at_utc",
        }
    finally:
        store.close()


def test_two_instance_manual_refreshes_are_bounded_and_do_not_duplicate_side_effects(tmp_path: Path):
    store, scenarios, advice, now = _env(tmp_path)
    _card(scenarios, advice)
    try:
        _sample(store, now)
        before = {
            "tasks": store.connection.execute("SELECT COUNT(*) FROM tasks").fetchone()[0],
            "workflows": store.connection.execute("SELECT COUNT(*) FROM workflow_runs").fetchone()[0],
            "workspace_runs": store.connection.execute("SELECT COUNT(*) FROM workspace_runs").fetchone()[0],
        }
        a = _evaluate(advice)
        b = _evaluate(advice)
        assert len(a.recommendations) <= 12 and len(b.recommendations) <= 12
        assert len(a.newly_presented_ids) + len(b.newly_presented_ids) == 1
        after = {
            "tasks": store.connection.execute("SELECT COUNT(*) FROM tasks").fetchone()[0],
            "workflows": store.connection.execute("SELECT COUNT(*) FROM workflow_runs").fetchone()[0],
            "workspace_runs": store.connection.execute("SELECT COUNT(*) FROM workspace_runs").fetchone()[0],
        }
        assert after == before
    finally:
        store.close()


def test_gui_late_future_result_after_close_does_not_touch_ui():
    from super_brain.scenarios_gui import ScenarioCenterWindow

    view = object.__new__(ScenarioCenterWindow)
    view._closed = True
    view._poll_id = "late-result"
    view.on_evaluation = lambda _value: pytest.fail("late result touched the closed UI")
    view._refresh_future = None
    view._route_future = None
    view._poll()
    assert view._poll_id is None


def test_runtime_has_no_network_toast_global_listener_or_extra_worker_service():
    advice_source = (ROOT / "src" / "super_brain" / "scenario_advice.py").read_text(encoding="utf-8").casefold()
    app_source = (ROOT / "src" / "super_brain" / "app.py").read_text(encoding="utf-8").casefold()
    assert "urlopen" not in advice_source and "requests." not in advice_source
    assert "winrt" not in advice_source and "toast" not in advice_source
    assert "setwindowshook" not in app_source and "bind_all" not in app_source
    assert "threading.thread" not in advice_source
    assert "scenario_advice_state" in advice_source


def test_app_event_debounce_and_shutdown_prevent_late_ui_delivery():
    source = (ROOT / "src" / "super_brain" / "app.py").read_text(encoding="utf-8")
    assert 'self.root.bind("<FocusIn>"' in source
    assert 'self.root.bind("<FocusOut>"' in source
    assert "remaining = 5.0 -" in source
    poll = source.split("    def _poll_scenario_advice(self)", 1)[1].split("\n    def _render_scenario_advice_evaluation", 1)[0]
    assert "if self._closing" in poll
    close = source.split("    def close(self) -> None:", 1)[1].split("\n    @staticmethod", 1)[0]
    assert "self._scenario_advice_event.set()" in close
    assert "self._scenario_advice_future.cancel()" in close
    assert "self.root.after_cancel(timer_id)" in close
