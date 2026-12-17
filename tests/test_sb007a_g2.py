from __future__ import annotations

import json
import sqlite3
import threading
import time
from concurrent.futures import Future
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from super_brain.app import SuperBrainApp
from super_brain.config import MonitorConfig
from super_brain.insights import BriefItem, DailyBrief, LocalInsightService
from super_brain.insights_gui import LocalInsightWindow
from super_brain.models import Sample
from super_brain.rules import CpuThrottlingRule
from super_brain.storage import LocalStore, SCHEMA_VERSION
from super_brain.tasking import TaskService


def _at(base: datetime, seconds: int) -> datetime:
    return base + timedelta(seconds=seconds)


def _sample(
    at: datetime, *, monotonic: float, cpu: float | None = 25.0,
    frequency: float | None = 0.4, power: str = "plugged_in",
) -> Sample:
    reasons = {}
    if cpu is None:
        reasons["cpu_percent"] = "test_unavailable"
    if frequency is None:
        reasons["cpu_frequency_ghz"] = "test_unavailable"
    if power == "unknown":
        reasons["power_state"] = "test_unavailable"
    return Sample(
        at, monotonic, cpu_name="Fixture CPU", cpu_percent=cpu,
        cpu_frequency_ghz=frequency, memory_total_bytes=16 * 1024**3,
        memory_percent=40, power_state=power, unavailable_reasons=reasons,
    )


def _store(tmp_path: Path):
    store = LocalStore(tmp_path / "insights.sqlite3")
    TaskService(store, 10)
    assert store.schema_version == SCHEMA_VERSION == 12
    return store


def _service(store: LocalStore, now: datetime) -> LocalInsightService:
    return LocalInsightService(
        store.database_path, MonitorConfig(), now=lambda: now,
    )


def _active_event(store: LocalStore, base: datetime) -> int:
    rule = CpuThrottlingRule(MonitorConfig())
    event_id = None
    for index in range(7):
        sample = _sample(_at(base, index * 10), monotonic=index * 10)
        store.record_sample(sample)
        transition = rule.ingest(sample)
        if transition.started is not None:
            event_id = store.begin_event(transition.started)
    assert event_id is not None
    return event_id


def test_diagnosis_explains_real_rule_event_with_traceable_metrics_and_limits(tmp_path: Path):
    store = _store(tmp_path)
    base = datetime(2026, 10, 24, 8, 12, tzinfo=timezone.utc)
    try:
        event_id = _active_event(store, base)
        result = _service(store, _at(base, 60)).explain_device()
        assert result.state == "severe_candidate"
        assert result.event_id == event_id
        assert result.event_status == "active"
        assert result.current_sample_time_utc == _at(base, 60).isoformat(timespec="seconds")
        assert any("0.40 GHz" in line for line in result.evidence_lines)
        assert any(f"#{event_id}" in line for line in result.evidence_lines)
        assert "这不是硬件故障确认" in result.current_summary
        assert any("阈值尚未针对目标电脑校准" in line for line in result.limitations)
        assert not any("损坏" in line for line in result.next_steps)
    finally:
        store.close()


def test_diagnosis_distinguishes_ended_and_interrupted_event_states(tmp_path: Path):
    store = _store(tmp_path)
    base = datetime(2026, 10, 24, 9, 0, tzinfo=timezone.utc)
    try:
        event_id = _active_event(store, base)
        end_time = _at(base, 70)
        store.record_sample(_sample(end_time, monotonic=70, cpu=30, frequency=2.63))
        store.end_event(event_id, end_time, {"reason": "frequency_above_rule_limit"})
        ended = _service(store, end_time).explain_device()
        assert ended.event_status == "ended"
        assert ended.event_ended_at_utc == end_time.isoformat(timespec="seconds")
        assert "高于当时规则阈值" in ended.event_summary

        second_id = _active_event(store, _at(base, 100))
        store.connection.execute(
            "UPDATE anomaly_events SET status='interrupted', end_evidence_json=? WHERE id=?",
            (json.dumps({"reason": "previous_session_not_closed"}), second_id),
        )
        store.connection.commit()
        interrupted = _service(store, _at(base, 160)).explain_device()
        assert interrupted.event_status == "interrupted"
        assert interrupted.event_ended_at_utc is None
        assert "没有记录实际结束时间" in interrupted.event_summary
    finally:
        store.close()


def test_ended_event_without_actual_end_time_degrades_to_unknown(tmp_path: Path):
    store = _store(tmp_path)
    base = datetime(2026, 10, 24, 9, 30, tzinfo=timezone.utc)
    try:
        event_id = _active_event(store, base)
        ended = _at(base, 70)
        store.record_sample(_sample(ended, monotonic=70, cpu=35, frequency=2.63))
        store.end_event(event_id, ended, {"reason": "power_unplugged"})
        store.connection.execute(
            "UPDATE anomaly_events SET ended_at_utc=NULL WHERE id=?", (event_id,),
        )
        store.connection.commit()
        explanation = _service(store, ended).explain_device()
        assert explanation.event_status == "ended"
        assert explanation.state == "unknown_event_time"
        assert "实际结束时间缺失" in explanation.event_summary

        brief = _service(store, ended).today_brief()
        event_item = next(item for item in brief.items if item.category == "设备事件")
        assert event_item.title == "候选事件结束时间未知"
    finally:
        store.close()


@pytest.mark.parametrize(
    ("case", "expected_state", "expected_text"),
    [
        ("empty", "unknown_no_sample", "暂无本地采样"),
        ("power", "unknown_power", "供电状态不可用"),
        ("frequency", "unknown_frequency", "CPU 频率数据缺失"),
        ("load", "unknown_load", "CPU 使用率数据缺失"),
        ("idle", "insufficient_load", "低于当前规则的窗口平均负载门槛"),
    ],
)
def test_diagnosis_degrades_for_missing_and_idle_evidence(
    tmp_path: Path, case: str, expected_state: str, expected_text: str,
):
    store = _store(tmp_path)
    now = datetime(2026, 10, 24, 10, 0, tzinfo=timezone.utc)
    try:
        if case != "empty":
            sample = {
                "power": _sample(now, monotonic=100, power="unknown"),
                "frequency": _sample(now, monotonic=100, frequency=None),
                "load": _sample(now, monotonic=100, cpu=None),
                "idle": _sample(now, monotonic=100, cpu=2.0, frequency=0.4),
            }[case]
            store.record_sample(sample)
        result = _service(store, now).explain_device()
        assert result.state == expected_state
        assert expected_text in result.current_summary
        if case == "idle":
            assert "电脑完全正常" not in result.current_summary
    finally:
        store.close()


def test_stale_sample_is_unknown_and_age_is_not_presented_as_fresh(tmp_path: Path):
    store = _store(tmp_path)
    old = datetime(2026, 10, 24, 8, 0, tzinfo=timezone.utc)
    now = old + timedelta(minutes=2)
    try:
        store.record_sample(_sample(old, monotonic=10))
        result = _service(store, now).explain_device()
        assert result.state == "unknown_stale_sample"
        assert "已过期" in result.current_summary
        assert any("样本年龄：120 秒" in line for line in result.evidence_lines)
    finally:
        store.close()


def test_future_sample_timestamp_is_reported_as_clock_or_record_anomaly(tmp_path: Path):
    store = _store(tmp_path)
    future = datetime(2026, 10, 24, 16, 0, tzinfo=timezone.utc)
    now = future - timedelta(seconds=30)
    try:
        store.record_sample(_sample(future, monotonic=10))
        result = _service(store, now).explain_device()
        assert result.state == "unknown_stale_sample"
        assert any("位于当前时间之后" in line for line in result.evidence_lines)
        assert not any("样本年龄：0 秒" in line for line in result.evidence_lines)
    finally:
        store.close()


def test_malformed_event_evidence_returns_unknown_without_exposing_raw_text(tmp_path: Path):
    store = _store(tmp_path)
    base = datetime(2026, 10, 24, 11, 0, tzinfo=timezone.utc)
    secret = "PRIVATE_NOTE_PATH_DO_NOT_SHOW"
    try:
        event_id = _active_event(store, base)
        store.connection.execute(
            "UPDATE anomaly_events SET start_evidence_json=? WHERE id=?",
            (json.dumps({"rule": CpuThrottlingRule.rule_name, "untrusted": secret}), event_id),
        )
        store.connection.commit()
        result = _service(store, _at(base, 60)).explain_device()
        assert result.state == "unknown_event_evidence"
        assert "格式无效" in result.event_summary
        assert secret not in repr(result)
    finally:
        store.close()


def test_empty_history_is_not_called_healthy_and_brief_is_read_only(tmp_path: Path):
    store = _store(tmp_path)
    now = datetime(2026, 10, 24, 12, 0, tzinfo=timezone.utc)
    try:
        store.record_sample(_sample(now, monotonic=10, cpu=40, frequency=2.63))
        before = {
            table: store.connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            for table in ("samples", "anomaly_events", "health_cases", "tasks", "coordination_alerts")
        }
        brief = _service(store, now).today_brief()
        after = {
            table: store.connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            for table in before
        }
        assert brief.state == "available"
        assert brief.items == ()
        assert before == after
        assert any("不代表电脑完全正常" in notice for notice in brief.notices)
        assert store.schema_version == 12
    finally:
        store.close()


def test_brief_aggregates_pending_counts_without_reading_private_case_content(tmp_path: Path):
    store = _store(tmp_path)
    now = datetime(2026, 10, 24, 12, 30, tzinfo=timezone.utc)
    private = "PRIVATE_USER_NOTE_NEVER_IN_BRIEF"
    try:
        store.record_sample(_sample(now, monotonic=10, cpu=30, frequency=2.4))
        case_id = store.create_health_case(
            "Private title", "user_issue", evidence_source="manual", details=private,
        )
        store.add_health_note(case_id, "question", private)
        store.create_task("brief-pending-task", "workspace.launch", origin="user")
        brief = _service(store, now).today_brief()
        text = repr(brief)
        assert "有未解决或观察中的健康记录" in text
        assert "待处理任务 1" in text
        assert private not in text and "Private title" not in text
        pending_item = next(item for item in brief.items if item.item_id == "pending_work")
        assert pending_item.timestamp_utc is not None
        assert pending_item.source_id is not None and pending_item.source_id.startswith("tasks#")
        health_item = next(item for item in brief.items if item.item_id == "health_cases")
        assert health_item.timestamp_utc is not None
        assert health_item.source_id is not None and health_item.source_id.startswith("health_cases#")
        assert {item.entry_point for item in brief.items} <= {
            "device_trends", "health_records", "coordination", "workflows",
        }
    finally:
        store.close()


def test_brief_lists_existing_event_and_deduplicates_corresponding_alert(tmp_path: Path):
    store = _store(tmp_path)
    base = datetime(2026, 10, 24, 13, 0, tzinfo=timezone.utc)
    try:
        event_id = _active_event(store, base)
        store.connection.execute(
            """INSERT INTO coordination_alerts
               (dedupe_key, category, title, state, first_seen_at_utc, last_seen_at_utc,
                current_evidence_id, evidence_state, reason_code)
               VALUES ('device:suspected_cpu_throttling', 'device_health', 'private title',
                       'ongoing', ?, ?, ?, 'valid', 'test')""",
            (base.isoformat(), _at(base, 60).isoformat(), str(event_id)),
        )
        store.connection.commit()
        brief = _service(store, _at(base, 60)).today_brief()
        device_items = [item for item in brief.items if item.category == "设备事件"]
        assert len(device_items) == 1
        assert device_items[0].source_id == str(event_id)
        assert not any(item.category == "设备提醒" for item in brief.items)
        assert "private title" not in repr(brief)
    finally:
        store.close()


def test_brief_deduplicates_alert_against_active_event_when_samples_are_stale(tmp_path: Path):
    store = _store(tmp_path)
    base = datetime(2026, 10, 24, 13, 30, tzinfo=timezone.utc)
    try:
        event_id = _active_event(store, base)
        store.connection.execute(
            """INSERT INTO coordination_alerts
               (dedupe_key, category, title, state, first_seen_at_utc, last_seen_at_utc,
                current_evidence_id, evidence_state, reason_code)
               VALUES ('device:suspected_cpu_throttling', 'device_health', 'private title',
                       'ongoing', ?, ?, ?, 'valid', 'test')""",
            (base.isoformat(), _at(base, 60).isoformat(), str(event_id)),
        )
        store.connection.commit()
        brief = _service(store, _at(base, 180)).today_brief()
        matching = [item for item in brief.items if item.category in {"设备事件", "设备提醒"}]
        assert len(matching) == 1
        assert matching[0].category == "设备事件"
        assert matching[0].source_id == str(event_id)
        assert "暂不可判定" in matching[0].title or "未知" in matching[0].title
    finally:
        store.close()


def test_scenario_pause_and_do_not_disturb_are_reported_without_creating_cards(tmp_path: Path):
    store = _store(tmp_path)
    now = datetime(2026, 10, 24, 14, 0, tzinfo=timezone.utc)
    try:
        store.record_sample(_sample(now, monotonic=10, cpu=30, frequency=2.4))
        store.connection.execute(
            "UPDATE scenario_advice_settings SET paused=1, do_not_disturb=1 WHERE singleton_id=1"
        )
        store.connection.commit()
        before = store.connection.execute("SELECT COUNT(*) FROM scenario_advice_state").fetchone()[0]
        brief = _service(store, now).today_brief()
        after = store.connection.execute("SELECT COUNT(*) FROM scenario_advice_state").fetchone()[0]
        assert any("处于暂停状态" in notice for notice in brief.notices)
        assert before == after == 0
    finally:
        store.close()


def test_read_only_insight_returns_unknown_quickly_during_exclusive_lock(tmp_path: Path):
    store = _store(tmp_path)
    now = datetime(2026, 10, 24, 15, 0, tzinfo=timezone.utc)
    try:
        store.connection.execute("BEGIN EXCLUSIVE")
        started = time.monotonic()
        result = _service(store, now).today_brief()
        elapsed = time.monotonic() - started
        assert result.state == "unknown"
        assert "正忙" in result.unavailable_reason
        assert elapsed < 1.0
    finally:
        if store.connection.in_transaction:
            store.connection.rollback()
        store.close()


def test_missing_database_is_not_created_and_schema_mismatch_is_unknown(tmp_path: Path):
    missing = tmp_path / "missing.sqlite3"
    service = LocalInsightService(missing, MonitorConfig())
    assert service.today_brief().state == "unknown"
    assert not missing.exists()

    store = _store(tmp_path)
    path = store.database_path
    store.close()
    connection = sqlite3.connect(path)
    try:
        connection.execute("PRAGMA user_version=11")
        connection.commit()
    finally:
        connection.close()
    result = LocalInsightService(path, MonitorConfig()).explain_device()
    assert result.state == "unknown"
    assert "结构版本" in result.unavailable_reason


class _FakeStatus:
    def __init__(self):
        self.value = ""

    def set(self, value):
        self.value = value


class _FakeWindow:
    def __init__(self):
        self.after_cancel = Mock()
        self.destroy = Mock()


def test_brief_window_uses_worker_and_close_cancels_pending_read():
    future = Future()
    executor = SimpleNamespace(submit=Mock(return_value=future))
    view = object.__new__(LocalInsightWindow)
    view.closed = False
    view.future = None
    view.cancel_event = None
    view.poll_id = "poll-1"
    view.window = _FakeWindow()
    view.executor = executor
    view.status_var = _FakeStatus()
    view.service = SimpleNamespace(today_brief=Mock())
    on_close = Mock()
    view.on_close = on_close
    view.refresh_brief()
    executor.submit.assert_called_once()
    view.service.today_brief.assert_not_called()
    event = executor.submit.call_args.args[1]
    assert isinstance(event, threading.Event)
    view.close()
    assert event.is_set()
    assert future.cancelled()
    view.window.destroy.assert_called_once_with()
    on_close.assert_called_once_with()


def test_brief_rendering_adds_direct_navigation_without_auto_invoking_routes(monkeypatch):
    class FakeActionFrame:
        def __init__(self):
            self.children = []

        def winfo_children(self):
            return self.children

    class FakeButton:
        def __init__(self, parent, *, text, command):
            self.text = text
            self.command = command
            parent.children.append(self)

        def pack(self, **_kwargs):
            return None

        def destroy(self):
            return None

    import super_brain.insights_gui as gui_module
    monkeypatch.setattr(gui_module.ttk, "Button", FakeButton)
    view = object.__new__(LocalInsightWindow)
    view.status_var = _FakeStatus()
    view._set_text = Mock()
    view.entry_actions = FakeActionFrame()
    view.open_trends = Mock()
    view.open_health = Mock()
    view.open_coordination = Mock()
    view.open_workflows = Mock()
    brief = DailyBrief(
        "2026-10-24T12:00:00+00:00", "available",
        (BriefItem("health_cases", "健康记录", "有一条观察记录", "记录数量 1。", None, "1", "health_records"),),
        (),
    )
    view._render_brief(brief)
    rendered = view._set_text.call_args.args[0]
    assert "记录数量 1" in rendered
    assert "健康记录" in rendered
    assert [button.text for button in view.entry_actions.children] == ["打开健康记录"]
    for route in (view.open_trends, view.open_health, view.open_coordination, view.open_workflows):
        route.assert_not_called()
    view.entry_actions.children[0].command()
    view.open_health.assert_called_once_with()
    view.open_trends.assert_not_called()
    view.open_coordination.assert_not_called()
    view.open_workflows.assert_not_called()


def test_app_insight_window_reuses_open_panel_and_can_reopen_after_close(monkeypatch, tmp_path: Path):
    import super_brain.insights as insights_module
    import super_brain.insights_gui as gui_module

    created = []
    service = object()

    class FakePanel:
        def __init__(self, _root, _service, _executor, *_routes, on_close=None):
            self.window = SimpleNamespace(winfo_exists=Mock(return_value=True), lift=Mock())
            self.refresh_brief = Mock()
            self.on_close = on_close
            created.append(self)

    monkeypatch.setattr(
        insights_module, "LocalInsightService",
        lambda database_path, config: service,
    )
    monkeypatch.setattr(gui_module, "LocalInsightWindow", FakePanel)
    app = object.__new__(SuperBrainApp)
    app.root = object()
    app.store = SimpleNamespace(database_path=tmp_path / "unused.sqlite3")
    app.config = MonitorConfig()
    app._tracked_executor = object()
    app._insight_window = None
    app.open_trends = Mock()
    app.open_health_records = Mock()
    app.open_coordination_center = Mock()
    app.open_workflow_center = Mock()

    app.open_insight_center()
    assert len(created) == 1
    first = created[0]
    app.open_insight_center()
    first.window.lift.assert_called_once_with()
    first.refresh_brief.assert_called_once_with()
    assert len(created) == 1

    first.on_close()
    assert app._insight_window is None
    app.open_insight_center()
    assert len(created) == 2
    assert app._insight_window is created[1]

