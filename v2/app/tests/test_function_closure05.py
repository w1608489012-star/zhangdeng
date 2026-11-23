"""Exact FC05 tests: one-shot scheduling remains inside the explicit lab scope."""
from __future__ import annotations

from datetime import datetime, timedelta
import json
import os
from pathlib import Path
import sys
import tempfile
import time

import pytest

APP_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = APP_ROOT.parents[1]
for candidate in (APP_ROOT, REPOSITORY_ROOT / "src"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))


@pytest.fixture(scope="module", autouse=True)
def qapp():
    assert os.environ.get("QT_QPA_PLATFORM") == "offscreen"
    assert os.environ.get("QT_QUICK_BACKEND") == "software"
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQuickControls2 import QQuickStyle
    QQuickStyle.setStyle("Basic")
    return QGuiApplication.instance() or QGuiApplication([])


def _future_local_datetime(minutes: int = 3) -> str:
    return (datetime.now() + timedelta(minutes=minutes)).replace(second=0, microsecond=0).strftime("%Y-%m-%dT%H:%M")


@pytest.fixture
def once_lab():
    from workspace_core_bridge import create_isolated_bridge
    from domain.automation_once_schedule_lab import AutomationOnceScheduleLabAdapter

    core = create_isolated_bridge(REPOSITORY_ROOT)
    adapter = AutomationOnceScheduleLabAdapter(
        core.tasks, core.tasks.store, database_path=core.isolated_database_path,
        autostart=False,
    )
    try:
        core.register_resource_closer(adapter.close)
        yield core, adapter
    finally:
        if adapter.pending_token:
            adapter.cancel_intent(adapter.pending_token)
        if adapter.dirty:
            adapter.cancel_draft()
        assert adapter.close()
        core.close()


def _create_once(adapter, *, name="隔离一次性规则", action_type="record_event", local_datetime=None):
    assert adapter.begin_new()
    adapter.set_draft_name(name)
    adapter.set_draft_description("仅本次隔离会话中的一次性日程。")
    adapter.set_draft_schedule_local_datetime(local_datetime or _future_local_datetime())
    assert adapter.set_draft_action_type(action_type)
    if action_type == "record_event":
        adapter.set_draft_action_title("合成到期记录")
        adapter.set_draft_action_content("仅写入隔离 SQLite 活动。")
    token = adapter.prepare_save()
    assert token
    assert adapter.confirm_intent(token), adapter.status
    return adapter.selected_rule_id


def _authorize(adapter, rule_id):
    token = adapter.prepare_global_toggle(True)
    assert token and adapter.confirm_intent(token), (
        f"global authorization failed: status={adapter.status!r}; "
        f"manual_status={adapter.manual_status!r}; unresolved={adapter._unresolved!r}; "
        f"schedule_unresolved={adapter._schedule_unresolved!r}"
    )
    token = adapter.prepare_rule_toggle(rule_id, True)
    assert token and adapter.confirm_intent(token), (
        f"rule authorization failed: status={adapter.status!r}; "
        f"manual_status={adapter.manual_status!r}; unresolved={adapter._unresolved!r}; "
        f"schedule_unresolved={adapter._schedule_unresolved!r}"
    )


def _counts(store):
    tables = (
        "automation_rules", "automation_schedule_state", "automation_runs",
        "automation_run_events", "automation_activities", "coordination_jobs",
        "tasks", "task_events", "workspace_runs", "workflow_runs", "permission_audit",
    )
    return {name: int(store.connection.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0])
            for name in tables}


def test_once_schedule_mode_requires_all_four_flags_and_excludes_other_labs():
    from main import resolve_session_mode

    assert resolve_session_mode(
        isolated_db=True, plan_lab=False, automation_lab=True,
        automation_manual_run_lab=True, automation_once_schedule_lab=True,
    ) == "isolated_automation_once_schedule_lab"
    with pytest.raises(ValueError, match="requires"):
        resolve_session_mode(isolated_db=True, plan_lab=False, automation_lab=True,
                             automation_once_schedule_lab=True)
    with pytest.raises(ValueError, match="requires"):
        resolve_session_mode(isolated_db=True, plan_lab=False, automation_once_schedule_lab=True)
    with pytest.raises(ValueError, match="mutually exclusive"):
        resolve_session_mode(isolated_db=True, plan_lab=True, automation_lab=True,
                             automation_manual_run_lab=True, automation_once_schedule_lab=True)


def test_once_schedule_adapter_saves_disabled_v1_rule_and_requires_two_level_consent(once_lab):
    _core, adapter = once_lab
    from super_brain.automation_rules import AutomationRuleService

    assert isinstance(adapter.service, AutomationRuleService)
    rule_id = _create_once(adapter)
    row = adapter.service.get_rule(rule_id)
    assert row["definition"]["trigger"]["schedule_kind"] == "once"
    assert not bool(row["enabled"]) and row["authorized_version"] is None
    assert adapter.service.global_enabled() is False
    assert adapter.prepare_manual_run() == ""
    assert adapter.schedule_listener_active is False
    assert adapter.schedule_status_code == "waiting_authorization"


def test_authorized_once_schedule_runs_real_v1_occurrence_once_and_reads_back_sqlite(once_lab, qapp, monkeypatch):
    core, adapter = once_lab
    rule_id = _create_once(adapter)
    before = _counts(adapter.store)
    _authorize(adapter, rule_id)
    assert adapter.service.global_enabled() is True
    assert adapter.service.get_rule(rule_id)["authorized_version"] == 1
    due = adapter.service.next_local_occurrence(rule_id)
    assert due is not None
    adapter._clock = lambda: due
    from automation_rule_bridge import AutomationRuleBridge
    from domain.automation_once_schedule import OnceScheduleAutomationService
    worker_threads = []
    original = OnceScheduleAutomationService.process_once

    def record_thread(self, **kwargs):
        worker_threads.append(__import__("threading").get_ident())
        return original(self, **kwargs)

    monkeypatch.setattr(OnceScheduleAutomationService, "process_once", record_thread)
    bridge = AutomationRuleBridge(adapter)
    main_thread = __import__("threading").get_ident()
    bridge.changed.emit()
    assert bridge._schedule_timer.isActive()
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline and adapter.schedule_status_code != "completed":
        qapp.processEvents()
        time.sleep(0.005)
    qapp.processEvents()
    assert adapter.schedule_status_code == "completed", (
        adapter.schedule_status + " " + repr(adapter._schedule_unresolved)
    )
    assert worker_threads and all(thread_id != main_thread for thread_id in worker_threads)
    assert not adapter.schedule_worker_active
    assert not bridge._schedule_timer.isActive()
    facts = adapter.read_current_schedule_facts()
    assert facts["run"]["state"] == "completed"
    assert facts["run"]["trigger_kind"] == "schedule"
    assert facts["activity"]["activity_type"] == "record_event"
    assert [event["event_name"] for event in facts["events"]].count("scheduled_run_queued") == 1
    after = _counts(adapter.store)
    assert after["automation_runs"] == before["automation_runs"] + 1
    assert after["automation_activities"] == before["automation_activities"] + 1
    assert after["workflow_runs"] == before["workflow_runs"]
    assert after["workspace_runs"] == before["workspace_runs"]
    assert adapter.close()
    core.close()


def test_authorized_once_schedule_runs_v1_diagnostic_summary_from_isolated_history(once_lab):
    core, adapter = once_lab
    rule_id = _create_once(adapter, action_type="diagnostic_summary")
    _authorize(adapter, rule_id)
    due = adapter.service.next_local_occurrence(rule_id)
    assert due is not None
    before = _counts(adapter.store)

    result = adapter.process_due_once_for_test(now_epoch=due, activation_epoch=due - 60)

    assert result["status"] == "completed"
    facts = adapter.read_current_schedule_facts()
    assert facts["run"]["state"] == "completed"
    assert facts["activity"]["activity_type"] == "diagnostic_summary"
    assert facts["activity"]["title"] == "自动化只读设备诊断摘要"
    payload = json.loads(facts["activity"]["payload_json"])
    assert payload["source"] == "local_health_history"
    assert json.loads(facts["run"]["result_json"])["action_type"] == "diagnostic_summary"
    after = _counts(adapter.store)
    assert after["automation_runs"] == before["automation_runs"] + 1
    assert after["automation_activities"] == before["automation_activities"] + 1
    assert after["workflow_runs"] == before["workflow_runs"]
    assert after["workspace_runs"] == before["workspace_runs"]
    assert adapter.close()
    core.close()


def test_once_schedule_uses_v1_resource_admission_and_late_wakeup_is_missed(once_lab):
    core, adapter = once_lab
    rule_id = _create_once(adapter)
    _authorize(adapter, rule_id)
    due = adapter.service.next_local_occurrence(rule_id)
    assert due is not None

    from super_brain.coordination import CoordinationService

    coordinator = CoordinationService(adapter.store)
    blocker_id = coordinator.create_diagnostic_summary_job()
    waiting = adapter.process_due_once_for_test(
        now_epoch=due + 1, activation_epoch=due - 60,
    )
    assert waiting["status"] == "waiting_resource"
    assert adapter.service.list_runs(rule_id) == []

    assert coordinator.cancel_job(blocker_id) is True
    missed = adapter.process_due_once_for_test(
        now_epoch=due + 21, activation_epoch=due - 60,
    )
    assert missed["status"] == "missed"
    facts = adapter.read_current_schedule_facts()
    assert facts["run"]["state"] == "missed"
    assert facts["activity"] is None
    counts = _counts(adapter.store)
    replay = adapter.process_due_once_for_test(
        now_epoch=due - 5, activation_epoch=due - 60,
    )
    assert replay["status"] == "missed"
    assert _counts(adapter.store) == counts
    assert adapter.close()
    core.close()


def test_disabling_authorized_rule_skips_queued_occurrence_without_dispatch(once_lab):
    _core, adapter = once_lab
    rule_id = _create_once(adapter)
    _authorize(adapter, rule_id)
    due = adapter.service.next_local_occurrence(rule_id)
    assert due is not None
    before = _counts(adapter.store)

    created = adapter.service.process_due_schedules(due, due - 60)
    rows = adapter.service.list_runs(rule_id)
    assert created == 1
    assert len(rows) == 1 and rows[0]["state"] == "queued"
    run_id = rows[0]["run_id"]

    token = adapter.prepare_rule_toggle(rule_id, False)
    assert token and adapter.confirm_intent(token), adapter.manual_status
    expected = {"rule_id": rule_id, "version": 1,
                "definition": adapter._schedule_service.get_rule(rule_id)["definition"]}
    facts = adapter._schedule_service.read_run_facts(run_id, expected=expected)
    assert facts["run"]["state"] == "skipped"
    assert facts["activity"] is None
    assert "action_started" not in [event["event_name"] for event in facts["events"]]
    after_disable = _counts(adapter.store)
    assert after_disable["automation_runs"] == before["automation_runs"] + 1
    assert after_disable["automation_activities"] == before["automation_activities"]

    replay = adapter.process_due_once_for_test(now_epoch=due + 1, activation_epoch=due - 60)
    assert replay["status"] == "waiting_authorization"
    assert _counts(adapter.store) == after_disable
    assert adapter.close()


def test_reopened_authorized_schedule_requires_new_timezone_consent_and_never_replays(once_lab):
    core, adapter = once_lab
    rule_id = _create_once(adapter)
    _authorize(adapter, rule_id)
    due = adapter.service.next_local_occurrence(rule_id)
    assert due is not None

    from domain.automation_once_schedule_lab import AutomationOnceScheduleLabAdapter

    reopened = AutomationOnceScheduleLabAdapter(
        core.tasks, core.tasks.store, database_path=core.isolated_database_path,
        autostart=False,
    )
    try:
        assert reopened.schedule_listener_active is False
        assert reopened._timezone_reauthorization_required is True
        before = _counts(adapter.store)
        result = reopened.process_due_once_for_test(
            now_epoch=due + 30, activation_epoch=due + 30,
        )
        assert result["status"] == "waiting_authorization"
        assert _counts(adapter.store) == before
        assert reopened.service.list_runs(rule_id) == []
    finally:
        assert reopened.close()


def test_repeated_wakeup_and_clock_reversal_do_not_repeat_or_fire_early(once_lab):
    _core, adapter = once_lab
    rule_id = _create_once(adapter)
    _authorize(adapter, rule_id)
    rule = adapter.service.get_rule(rule_id)
    due = adapter.service.next_local_occurrence(rule_id)
    assert due is not None
    before_due = adapter.process_due_once_for_test(now_epoch=due - 30, activation_epoch=due - 60)
    assert before_due["status"] == "waiting_time"
    result = adapter.process_due_once_for_test(now_epoch=due, activation_epoch=due - 60)
    assert result["status"] == "completed"
    before_repeat = _counts(adapter.store)
    repeat = adapter.process_due_once_for_test(now_epoch=due + 1, activation_epoch=due - 60)
    assert repeat["status"] == "completed"
    assert _counts(adapter.store) == before_repeat
    assert rule["definition"]["trigger"]["schedule_kind"] == "once"


def test_v1_global_schedule_scan_and_fifo_contract_are_recorded_for_scope_gate(tmp_path):
    from workspace_core_bridge import create_isolated_bridge
    from super_brain.automation_rules import AutomationRuleService

    core = create_isolated_bridge(REPOSITORY_ROOT)
    service = AutomationRuleService(core.tasks.store, core.tasks)
    service.set_global_enabled(True, user_confirmed=True)
    due_local = (datetime.now() + timedelta(minutes=1)).replace(second=0, microsecond=0)
    definition = {
        "trigger": {"type": "schedule", "schedule_kind": "once",
                    "local_datetime": due_local.strftime("%Y-%m-%dT%H:%M"), "timezone": "local"},
        "action": {"type": "record_event", "title": "隔离记录", "note": "合成内容"},
        "concurrency": {"policy": "skip", "cooldown_seconds": 0},
    }
    try:
        first = service.create_rule("允许规则", "测试", definition)
        second = service.create_rule("非许可规则", "测试", definition)
        service.set_rule_enabled(first, True, 1, user_confirmed=True)
        service.set_rule_enabled(second, True, 1, user_confirmed=True)
        due = service.next_local_occurrence(first)
        assert due is not None
        created = service.process_due_schedules(due, due - 1)
        queued = core.tasks.store.connection.execute(
            "SELECT rule_id FROM automation_runs WHERE state='queued' ORDER BY rowid"
        ).fetchall()
        # This diagnostic documents V1's global contract: without a V2 boundary,
        # the scanner queues both enabled schedules in one call.
        assert created == 2
        assert {str(row["rule_id"]) for row in queued} == {first, second}
        assert len(queued) == 2
    finally:
        core.close()


def test_schedule_database_guard_rejects_second_schedule_and_manual_queue_injection(once_lab):
    _core, adapter = once_lab
    _create_once(adapter)
    connection = adapter.store.connection
    before = _counts(adapter.store)
    with pytest.raises(Exception):
        connection.execute(
            "INSERT INTO automation_rules(rule_id,name,description,definition_json,trigger_type,action_type,"
            "concurrency_policy,cooldown_seconds,version,enabled,created_at_utc,updated_at_utc,action_type_v8) "
            "VALUES('unapproved','x','',?, 'schedule','record_event','skip',0,1,0,'t','t','record_event')",
            ('{"trigger":{"type":"schedule","schedule_kind":"once","local_datetime":"2099-01-01T00:00","timezone":"local"},'
             '"action":{"type":"record_event","title":"x","note":"x"},'
             '"concurrency":{"policy":"skip","cooldown_seconds":0}}',),
        )
    with pytest.raises(Exception):
        connection.execute(
            "INSERT INTO automation_runs(run_id,rule_id,rule_name,rule_version,trigger_kind,dedupe_key,"
            "triggered_at_utc,action_type,state) VALUES('manual-run','unapproved','x',1,'manual','manual:x','t','record_event','queued')"
        )
    assert _counts(adapter.store) == before


def test_schedule_unknown_never_retries_and_close_waits_for_readonly_review(once_lab, monkeypatch):
    _core, adapter = once_lab
    rule_id = _create_once(adapter)
    _authorize(adapter, rule_id)
    due = adapter.service.next_local_occurrence(rule_id)
    assert due is not None
    original = adapter._schedule_service.process_due_schedules

    def commit_then_lose(*args, **kwargs):
        original(*args, **kwargs)
        raise RuntimeError("injected schedule response loss")

    monkeypatch.setattr(adapter._schedule_service, "process_due_schedules", commit_then_lose)
    result = adapter.process_due_once_for_test(now_epoch=due, activation_epoch=due - 60)
    assert result["status"] == "unknown"
    count = _counts(adapter.store)["automation_runs"]
    assert adapter.close() is False
    assert adapter.process_due_once_for_test(now_epoch=due + 1, activation_epoch=due - 60)["status"] == "unknown"
    assert _counts(adapter.store)["automation_runs"] == count
    assert adapter.review_schedule_unknown_readonly() is True
    assert adapter.schedule_status_code == "waiting_resource"
    assert _counts(adapter.store)["automation_runs"] == count
    token = adapter.prepare_global_toggle(False)
    assert token and adapter.confirm_intent(token), adapter.status
    assert adapter.read_current_schedule_facts()["run"]["state"] == "skipped"
    assert adapter.close() is True


def test_v1_nonexistent_local_time_is_saved_with_warning_then_missed_without_shift(once_lab, monkeypatch):
    _core, adapter = once_lab
    local_datetime = _future_local_datetime(minutes=4)
    monkeypatch.setattr(
        adapter.service, "_once_occurrence",
        lambda trigger: ("once:" + trigger["local_datetime"], None),
    )
    rule_id = _create_once(adapter, local_datetime=local_datetime)
    assert adapter.schedule_occurrence_warning
    _authorize(adapter, rule_id)
    due_local = datetime.strptime(local_datetime, "%Y-%m-%dT%H:%M")
    due_epoch = time.mktime(due_local.timetuple())
    result = adapter.process_due_once_for_test(
        now_epoch=due_epoch + 60, activation_epoch=due_epoch - 60,
    )
    assert result["status"] == "missed"
    facts = adapter.read_current_schedule_facts()
    assert facts["run"]["state"] == "missed"
    assert facts["run"]["scheduled_for_utc"] is None
    assert facts["activity"] is None
    assert adapter.close()


def test_schedule_qtimer_close_waits_for_worker_result_and_releases_resources(once_lab, qapp, monkeypatch):
    from threading import Event, get_ident

    core, adapter = once_lab
    rule_id = _create_once(adapter)
    _authorize(adapter, rule_id)
    due = adapter.service.next_local_occurrence(rule_id)
    assert due is not None
    adapter._clock = lambda: due

    from automation_rule_bridge import AutomationRuleBridge
    from domain.automation_once_schedule import OnceScheduleAutomationService

    entered = Event()
    release = Event()
    original = OnceScheduleAutomationService.process_once
    worker_ids = []

    def hold_worker(self, **kwargs):
        worker_ids.append(get_ident())
        entered.set()
        if not release.wait(5):
            raise RuntimeError("test worker release timeout")
        return original(self, **kwargs)

    monkeypatch.setattr(OnceScheduleAutomationService, "process_once", hold_worker)
    bridge = AutomationRuleBridge(adapter)
    bridge.changed.emit()
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline and not entered.is_set():
        qapp.processEvents()
        time.sleep(0.005)
    assert entered.is_set(), (
        f"listener={adapter.schedule_listener_active}; status={adapter.schedule_status_code}; "
        f"timer_active={bridge._schedule_timer.isActive()}; "
        f"interval={bridge._schedule_timer.interval()}"
    )
    assert adapter.prepare_close() is False
    assert core.tasks.store.connection.execute("SELECT 1").fetchone()[0] == 1
    release.set()

    deadline = time.monotonic() + 8
    while time.monotonic() < deadline and adapter.schedule_status_code != "completed":
        qapp.processEvents()
        time.sleep(0.005)
    qapp.processEvents()
    assert adapter.schedule_status_code == "completed", adapter.schedule_status
    assert worker_ids and all(worker_id != get_ident() for worker_id in worker_ids)
    assert not adapter.schedule_worker_active
    assert adapter.close()
    assert not bridge._schedule_timer.isActive()
    core.close()


def test_once_schedule_qml_exposes_local_time_authorization_and_runtime_state(once_lab, qapp):
    from PySide6.QtCore import QCoreApplication, QObject, QUrl
    from PySide6.QtQml import QQmlApplicationEngine, QQmlComponent
    from automation_rule_bridge import AutomationRuleBridge

    _core, adapter = once_lab
    bridge = AutomationRuleBridge(adapter)
    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty("automationRules", bridge)
    engine.addImportPath(str(APP_ROOT / "qml"))
    source = b'''import QtQuick\nimport "pages"\nItem { width: 900; height: 650; AutomationPage { anchors.fill: parent } }'''
    component = QQmlComponent(engine)
    component.setData(source, QUrl.fromLocalFile(str(APP_ROOT / "qml" / "function-closure05-test.qml")))
    page = component.create()
    assert page is not None, " | ".join(error.toString() for error in component.errors())
    try:
        def find(name):
            found = page.findChild(QObject, name)
            if found is not None:
                return found
            stack = [page]
            while stack:
                item = stack.pop()
                if getattr(item, "objectName", lambda: "")() == name:
                    return item
                stack.extend(getattr(item, "childItems", lambda: [])())
            raise AssertionError(f"missing QML object: {name}")

        editor_page = find("automationCenterPage")
        assert editor_page.setProperty("selectedSection", "editor")
        QCoreApplication.processEvents()
        field = find("automationOnceScheduleDateTime")
        notice = find("automationLabNotice")
        assert field is not None and field.isVisible()
        assert "到点将自动执行" in (notice.property("text") or "")
        assert editor_page.setProperty("selectedSection", "rules")
        QCoreApplication.processEvents()
        status = find("automationOnceScheduleStatus")
        assert status is not None and status.isVisible()
        assert adapter.service.list_runs() == []
    finally:
        page.deleteLater()
        QCoreApplication.processEvents()
        engine.deleteLater()
        QCoreApplication.processEvents()


def test_schedule_timezone_change_invalidates_old_consent_and_qml_explains_auto_execution(once_lab):
    _core, adapter = once_lab
    rule_id = _create_once(adapter)
    _authorize(adapter, rule_id)
    due = adapter.service.next_local_occurrence(rule_id)
    assert due is not None
    result = adapter.process_due_once_for_test(
        now_epoch=due, activation_epoch=due - 60,
        current_timezone_signature=("changed",),
    )
    assert result["status"] == "timezone_changed"
    qml = (REPOSITORY_ROOT / "v2" / "app" / "qml" / "pages" / "AutomationPage.qml").read_text(encoding="utf-8")
    assert "授权后，到点将自动执行" in qml
    assert "automationOnceScheduleDateTime" in qml

