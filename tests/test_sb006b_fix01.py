from __future__ import annotations

import sqlite3
import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from super_brain.app import SuperBrainApp
from super_brain.config import write_default_config
from super_brain.models import Sample
from super_brain.scenario_advice import ScenarioAdviceService
from super_brain.scenarios import ScenarioService
from super_brain.storage import LocalStore
from super_brain.tasking import TaskService


class _Var:
    def __init__(self) -> None:
        self.value = ""

    def set(self, value: str) -> None:
        self.value = value


def _environment(tmp_path: Path):
    now = datetime.now(timezone.utc)
    store = LocalStore(tmp_path / "super-brain.sqlite3")
    TaskService(store, 10)
    write_default_config(tmp_path / "config.ini")
    scenarios = ScenarioService(store, tmp_path, now=lambda: now)
    advice = ScenarioAdviceService(scenarios)
    card_id = scenarios.create_card(
        "Test scene", "", [("feature", "coordination.center")],
    )
    advice.set_card_enabled(card_id, True)
    store.record_sample(Sample(
        collected_at=now, monotonic_seconds=1.0, cpu_name="Fixture CPU",
        cpu_percent=12.0, cpu_frequency_ghz=2.6, memory_total_bytes=16 * 1024**3,
        memory_percent=40.0, power_state="plugged_in",
    ))
    return store, scenarios, advice, card_id


@pytest.mark.parametrize("control", ["dnd", "pause", "card_disabled"])
def test_independent_late_render_reproduction_is_rejected(tmp_path: Path, control: str):
    store, _scenarios, advice, card_id = _environment(tmp_path)
    try:
        old = advice.evaluate("app_open")
        assert old.newly_presented_ids == (card_id,)
        if control == "dnd":
            advice.set_global(do_not_disturb=True)
        elif control == "pause":
            advice.set_global(paused=True)
        else:
            advice.set_card_enabled(card_id, False)

        ui = object.__new__(SuperBrainApp)
        ui._closing = False
        ui.scenario_advice_var = _Var()
        SuperBrainApp._render_scenario_advice_evaluation(ui, old)
        assert not ui.scenario_advice_var.value.startswith("有 ")
    finally:
        store.close()


@pytest.mark.parametrize("control", ["dnd", "pause", "card_disabled", "deleted"])
def test_worker_revalidation_reads_current_database_control_state(
    tmp_path: Path, control: str,
):
    store, scenarios, advice, card_id = _environment(tmp_path)
    try:
        old = advice.evaluate("app_open")
        assert old.newly_presented_ids == (card_id,)
        # Write through LocalStore directly to model another service instance;
        # the per-instance revision token alone cannot detect this update.
        if control == "dnd":
            store.set_scenario_advice_settings(do_not_disturb=True)
        elif control == "pause":
            store.set_scenario_advice_settings(paused=True)
        elif control == "card_disabled":
            store.set_scenario_proactive_enabled(card_id, False)
        else:
            row = store.scenario_card(card_id)
            store.delete_scenario_card(card_id, row["version"], user_confirmed=True)

        checked = advice.revalidate_presentation(old)
        assert checked.newly_presented_ids == ()
        assert checked.active_card_count == (0 if control in {"card_disabled", "deleted"} else 1)
        if control == "dnd":
            assert checked.do_not_disturb is True
        if control == "pause":
            assert checked.paused is True
    finally:
        store.close()


def test_card_edit_invalidates_old_version_before_presentation(tmp_path: Path):
    store, scenarios, advice, card_id = _environment(tmp_path)
    try:
        old = advice.evaluate("app_open")
        assert old.newly_presented_ids == (card_id,)
        card = store.scenario_card(card_id)
        scenarios.update_card(
            card_id, card["version"], "Renamed", "", [("feature", "coordination.center")], {},
        )
        checked = advice.revalidate_presentation(old)
        assert checked.newly_presented_ids == ()
        assert not checked.controls_are_current()
    finally:
        store.close()


def test_control_change_during_background_evaluation_invalidates_its_result(
    tmp_path: Path, monkeypatch,
):
    store, scenarios, advice, _card_id = _environment(tmp_path)
    entered = threading.Event()
    release = threading.Event()
    original = scenarios.recommendations

    def delayed_recommendations(cancel_event=None):
        entered.set()
        assert release.wait(3)
        return original(cancel_event)

    monkeypatch.setattr(scenarios, "recommendations", delayed_recommendations)
    try:
        with ThreadPoolExecutor(max_workers=1) as executor:
            future = executor.submit(advice.evaluate, "app_open")
            assert entered.wait(3)
            advice.set_global(do_not_disturb=True)
            release.set()
            old = future.result(timeout=5)
        assert not old.controls_are_current()
        checked = advice.revalidate_presentation(old)
        assert checked.do_not_disturb is True
        assert checked.newly_presented_ids == ()
    finally:
        release.set()
        store.close()


def test_candidate_is_not_presented_after_sample_becomes_stale(tmp_path: Path):
    store, scenarios, advice, card_id = _environment(tmp_path)
    now = [scenarios.now()]
    scenarios.now = lambda: now[0]
    try:
        old = advice.evaluate("app_open")
        assert old.newly_presented_ids == (card_id,)
        now[0] += timedelta(seconds=scenarios.max_sample_age_seconds + 1)
        checked = advice.revalidate_presentation(old)
        assert checked.newly_presented_ids == ()
        assert checked.evidence_expired is True
    finally:
        store.close()


def test_current_candidate_is_shown_after_worker_revalidation(tmp_path: Path):
    store, _scenarios, advice, card_id = _environment(tmp_path)
    try:
        candidate = advice.evaluate("app_open")
        checked = advice.revalidate_presentation(candidate)
        assert checked.newly_presented_ids == (card_id,)
        ui = object.__new__(SuperBrainApp)
        ui._closing = False
        ui.scenario_advice_var = _Var()
        SuperBrainApp._render_scenario_advice_evaluation(ui, checked)
        assert ui.scenario_advice_var.value == "有 1 条新情境建议（只读）"
    finally:
        store.close()


def test_clear_and_reenable_allow_only_a_fresh_current_candidate(tmp_path: Path):
    store, _scenarios, advice, card_id = _environment(tmp_path)
    try:
        old = advice.evaluate("app_open")
        assert old.newly_presented_ids == (card_id,)
        advice.clear_state()
        assert advice.revalidate_presentation(old).newly_presented_ids == ()
        advice.set_card_enabled(card_id, False)
        advice.set_card_enabled(card_id, True)
        fresh = advice.evaluate("manual_refresh", manual_view=True)
        assert fresh.newly_presented_ids == (card_id,)
        checked = advice.revalidate_presentation(fresh)
        assert checked.newly_presented_ids == (card_id,)
    finally:
        store.close()


def test_dnd_release_does_not_replay_unchanged_candidate(tmp_path: Path):
    store, _scenarios, advice, card_id = _environment(tmp_path)
    try:
        first = advice.evaluate("app_open")
        assert first.newly_presented_ids == (card_id,)
        advice.set_global(do_not_disturb=True)
        assert advice.revalidate_presentation(first).newly_presented_ids == ()
        advice.set_global(do_not_disturb=False)
        unchanged = advice.evaluate("app_return")
        assert unchanged.newly_presented_ids == ()
        assert advice.revalidate_presentation(unchanged).newly_presented_ids == ()
    finally:
        store.close()


def test_render_uses_worker_snapshot_without_database_query_on_tk_thread(tmp_path: Path):
    store, _scenarios, advice, _card_id = _environment(tmp_path)
    try:
        advice.evaluate("app_open")
        evaluation = advice.evaluate("manual_refresh", manual_view=True)
        checked = advice.revalidate_presentation(evaluation)
        ui = object.__new__(SuperBrainApp)
        ui._closing = False
        ui.scenario_advice_var = _Var()
        # The fake app has no store/service access, so rendering can only use
        # the already validated value carried by the worker result.
        SuperBrainApp._render_scenario_advice_evaluation(ui, checked)
        assert ui.scenario_advice_var.value == "主动建议已开启；当前无新的状态变化"
    finally:
        store.close()


def test_database_revalidation_failure_degrades_to_unknown_without_marker():
    ui = object.__new__(SuperBrainApp)
    ui._closing = False
    ui._scenario_advice_poll_id = None
    ui._scenario_advice_future = None
    ui._scenario_advice_validation_future = Future()
    ui._scenario_advice_validation_future.set_exception(sqlite3.OperationalError("database is locked"))
    ui._scenario_advice_validation_ui_generation = 0
    ui._scenario_advice_ui_generation = 0
    ui._scenario_advice_validation_pending = None
    ui._scenario_advice_pending_trigger = None
    ui.scenario_advice_var = _Var()
    SuperBrainApp._poll_scenario_advice(ui)
    assert "未知" in ui.scenario_advice_var.value
    assert "旧提示未显示" in ui.scenario_advice_var.value


def test_control_change_callback_clears_main_status_without_database_access():
    class FakeRoot:
        def __init__(self):
            self.cancelled = []

        def after_cancel(self, timer_id):
            self.cancelled.append(timer_id)

    ui = object.__new__(SuperBrainApp)
    ui._closing = False
    ui._scenario_advice_ui_generation = 0
    ui._scenario_advice_pending_trigger = "device_state_changed"
    ui._scenario_advice_validation_pending = object()
    ui._scenario_advice_event = threading.Event()
    ui._scenario_advice_future = Future()
    ui._scenario_advice_validation_future = Future()
    ui._scenario_advice_debounce_id = "debounce"
    ui.root = FakeRoot()
    ui.scenario_advice_var = _Var()
    SuperBrainApp._on_scenario_advice_controls_changed(ui, "勿扰已开启；旧提示已清除。")
    assert ui._scenario_advice_ui_generation == 1
    assert ui._scenario_advice_pending_trigger is None
    assert ui._scenario_advice_validation_pending is None
    assert ui._scenario_advice_event.is_set()
    assert ui._scenario_advice_future.cancelled()
    assert ui._scenario_advice_validation_future.cancelled()
    assert ui.root.cancelled == ["debounce"]
    assert ui.scenario_advice_var.value == "勿扰已开启；旧提示已清除。"


def test_validation_queue_is_bounded_to_one_pending_snapshot(tmp_path: Path):
    class CapturingExecutor:
        def __init__(self):
            self.calls = []

        def submit(self, function, *args):
            future = Future()
            self.calls.append((function, args, future))
            return future

    class FakeRoot:
        def after(self, *_args):
            return "poll"

    store, _scenarios, advice, _card_id = _environment(tmp_path)
    try:
        first = advice.evaluate("app_open")
        second = advice.evaluate("manual_refresh", manual_view=True)
        executor = CapturingExecutor()
        ui = object.__new__(SuperBrainApp)
        ui._closing = False
        ui._scenario_advice_validation_future = None
        ui._scenario_advice_validation_pending = None
        ui._scenario_advice_ui_generation = 0
        ui._scenario_advice_poll_id = None
        ui._tracked_executor = executor
        ui.root = FakeRoot()
        SuperBrainApp._queue_scenario_advice_presentation(ui, first)
        SuperBrainApp._queue_scenario_advice_presentation(ui, second)
        assert len(executor.calls) == 1
        assert ui._scenario_advice_validation_pending == (second, 0)
    finally:
        store.close()


def test_sqlite_lock_is_checked_on_worker_and_does_not_block_gui_callback(tmp_path: Path):
    class FakeRoot:
        def after(self, *_args):
            return "poll"

    store, _scenarios, advice, _card_id = _environment(tmp_path)
    candidate = advice.evaluate("app_open")
    lock_holder = sqlite3.connect(store.database_path, timeout=0.01)
    lock_holder.execute("BEGIN EXCLUSIVE")
    executor = ThreadPoolExecutor(max_workers=1)
    try:
        ui = object.__new__(SuperBrainApp)
        ui._closing = False
        ui._scenario_advice_validation_future = None
        ui._scenario_advice_validation_pending = None
        ui._scenario_advice_ui_generation = 0
        ui._scenario_advice_poll_id = None
        ui._tracked_executor = executor
        ui.root = FakeRoot()
        started = time.monotonic()
        SuperBrainApp._queue_scenario_advice_presentation(ui, candidate)
        assert time.monotonic() - started < 0.1
        future = ui._scenario_advice_validation_future
        assert future is not None
        assert not future.done()
        lock_holder.rollback()
        checked = future.result(timeout=2)
        assert checked.newly_presented_ids == candidate.newly_presented_ids
    finally:
        lock_holder.close()
        executor.shutdown(wait=True)
        store.close()
