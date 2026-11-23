"""FUNCTION-CLOSURE04 exact tests for manually confirmed V1 automation runs."""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys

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


@pytest.fixture
def manual_lab():
    from workspace_core_bridge import create_isolated_bridge
    from domain.automation_rule_lab import AutomationRuleLabAdapter

    core = create_isolated_bridge(REPOSITORY_ROOT)
    adapter = None
    try:
        adapter = AutomationRuleLabAdapter(
            core.tasks, core.tasks.store, manual_run_enabled=True,
        )
        core.register_resource_closer(adapter.close)
        yield core, adapter
    finally:
        if adapter is not None:
            if adapter.run_unresolved:
                adapter.review_manual_run_unresolved()
            if adapter.unresolved:
                adapter.review_unresolved()
            if adapter.pending_token:
                adapter.cancel_intent(adapter.pending_token)
            if adapter.manual_pending_token:
                adapter.cancel_manual_run(adapter.manual_pending_token)
            if adapter.dirty:
                adapter.cancel_draft()
            if adapter.has_active_run:
                assert adapter.continue_queued_run()
            assert adapter.close()
        core.close()


def _counts(store):
    names = (
        "automation_runs", "automation_run_events", "automation_activities",
        "automation_rule_audit", "coordination_jobs", "tasks", "task_events",
        "workspace_runs", "workflow_runs", "permission_audit",
    )
    return {name: int(store.connection.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0])
            for name in names}


def _create(adapter, name="隔离手动规则", action_type="record_event"):
    assert adapter.begin_new()
    adapter.set_draft_name(name)
    adapter.set_draft_description("仅通过显式人工触发写入本地隔离记录。")
    assert adapter.set_draft_action_type(action_type)
    if action_type == "record_event":
        adapter.set_draft_action_title("人工规则记录")
        adapter.set_draft_action_content("合成内容，不写入外部系统。")
    token = adapter.prepare_save()
    assert token
    assert adapter.confirm_intent(token), adapter.status
    return adapter.selected_rule_id


def _enable(adapter, rule_id):
    token = adapter.prepare_global_toggle(True)
    assert token and adapter.confirm_intent(token)
    token = adapter.prepare_rule_toggle(rule_id, True)
    assert token and adapter.confirm_intent(token)


def _run(adapter):
    token = adapter.prepare_manual_run()
    assert token
    assert adapter.confirm_manual_run(token)
    return adapter.current_run_id


def test_manual_run_mode_requires_all_three_flags_and_excludes_other_labs():
    from main import resolve_session_mode

    assert resolve_session_mode(
        isolated_db=True, plan_lab=False, automation_lab=True,
        automation_manual_run_lab=True,
    ) == "isolated_automation_manual_run_lab"
    with pytest.raises(ValueError, match="isolated"):
        resolve_session_mode(
            isolated_db=False, plan_lab=False, automation_lab=True,
            automation_manual_run_lab=True,
        )
    with pytest.raises(ValueError, match="requires"):
        resolve_session_mode(isolated_db=True, plan_lab=False, automation_manual_run_lab=True)
    with pytest.raises(ValueError, match="mutually exclusive"):
        resolve_session_mode(
            isolated_db=True, plan_lab=True, automation_lab=True,
            automation_manual_run_lab=True,
        )


def test_configuration_mode_stays_disabled_and_manual_controls_are_unavailable(tmp_path):
    from workspace_core_bridge import create_isolated_bridge
    from domain.automation_rule_lab import AutomationRuleLabAdapter

    core = create_isolated_bridge(REPOSITORY_ROOT)
    adapter = AutomationRuleLabAdapter(core.tasks, core.tasks.store)
    try:
        assert adapter.manual_run_enabled is False
        before = _counts(adapter.store)
        assert adapter.prepare_global_toggle(True) == ""
        assert adapter.prepare_manual_run() == ""
        assert _counts(adapter.store) == before
        assert adapter.close()
    finally:
        core.close()


def test_manual_rule_supports_only_v1_validated_local_actions_and_remains_dormant(manual_lab):
    _core, adapter = manual_lab
    from super_brain.automation_rules import AutomationRuleService

    assert isinstance(adapter.service, AutomationRuleService)
    assert adapter.manual_run_enabled is True
    assert adapter.runtime_started is False
    rule_id = _create(adapter)
    row = adapter.service.get_rule(rule_id)
    assert row["definition"] == {
        "trigger": {"type": "manual"},
        "action": {"type": "record_event", "title": "人工规则记录", "note": "合成内容，不写入外部系统。"},
        "concurrency": {"policy": "skip", "cooldown_seconds": 0},
    }
    assert not row["enabled"] and row["authorized_version"] is None
    assert adapter.set_draft_action_type("notification") is False


def test_explicit_two_level_authorization_is_separate_and_version_bound(manual_lab):
    _core, adapter = manual_lab
    rule_id = _create(adapter)
    row = adapter.service.get_rule(rule_id)
    assert not row["enabled"] and row["authorized_version"] is None
    token = adapter.prepare_rule_toggle(rule_id, True)
    assert token == ""  # Rule enable cannot bypass the global gate.
    global_token = adapter.prepare_global_toggle(True)
    assert global_token and adapter.confirm_intent(global_token)
    assert adapter.service.global_enabled() is True
    assert not adapter.service.get_rule(rule_id)["enabled"]
    rule_token = adapter.prepare_rule_toggle(rule_id, True)
    assert rule_token and adapter.confirm_intent(rule_token)
    row = adapter.service.get_rule(rule_id)
    assert row["enabled"] and row["authorized_version"] == row["version"] == 1
    assert adapter.confirm_intent(rule_token) is False


def test_manual_preview_cancel_replay_and_expiry_have_zero_run_side_effects(manual_lab):
    _core, adapter = manual_lab
    rule_id = _create(adapter)
    _enable(adapter, rule_id)
    before = _counts(adapter.store)
    token = adapter.prepare_manual_run()
    assert token and adapter.manual_preview["trigger"] == "manual"
    assert adapter.manual_preview["action"]["type"] == "record_event"
    assert _counts(adapter.store) == before
    assert adapter.cancel_manual_run(token)
    assert adapter.confirm_manual_run(token) is False
    assert adapter.prepare_manual_run()
    assert _counts(adapter.store) == before


def test_v1_manual_claim_executes_record_event_and_independent_sqlite_history_readback(manual_lab):
    core, adapter = manual_lab
    rule_id = _create(adapter)
    _enable(adapter, rule_id)
    before = _counts(adapter.store)
    run_id = _run(adapter)
    assert run_id
    assert adapter.current_run["state"] == "completed"
    assert adapter.current_run["trigger_kind"] == "manual"
    assert adapter.current_run["rule_version"] == 1
    assert adapter.current_run["activity"]["activity_type"] == "record_event"
    assert _counts(adapter.store)["automation_runs"] == before["automation_runs"] + 1
    assert _counts(adapter.store)["automation_activities"] == before["automation_activities"] + 1
    assert _counts(adapter.store)["workspace_runs"] == before["workspace_runs"]
    assert _counts(adapter.store)["workflow_runs"] == before["workflow_runs"]

    from super_brain.storage import LocalStore
    from super_brain.tasking import TaskService
    from super_brain.automation_rules import AutomationRuleService

    independent = LocalStore(core.isolated_database_path)
    try:
        reader = AutomationRuleService(independent, TaskService(independent, 10))
        run = reader.run(run_id)
        assert run["rule_id"] == rule_id and run["state"] == "completed"
        events = reader.run_events(run_id)
        assert [event["event_name"] for event in events] == [
            "manual_run_requested", "run_claimed", "action_started", "action_completed",
        ]
        activities = reader.activities(limit=20)
        activity = next(row for row in activities if row["run_id"] == run_id)
        assert activity["activity_type"] == "record_event"
        assert activity["title"] == "人工规则记录"
        assert activity["content"] == "合成内容，不写入外部系统。"
        reader.release_worker_after_shutdown()
    finally:
        independent.close()


def test_diagnostic_summary_uses_v1_local_history_and_does_not_claim_real_device_diagnosis(manual_lab):
    _core, adapter = manual_lab
    rule_id = _create(adapter, "隔离诊断摘要", "diagnostic_summary")
    _enable(adapter, rule_id)
    run_id = _run(adapter)
    assert run_id
    run = adapter.current_run
    assert run["state"] == "completed"
    assert run["activity"]["activity_type"] == "diagnostic_summary"
    assert json.loads(run["activity"]["payload_json"])["source"] == "local_health_history"
    assert "不构成预测或硬件故障诊断" in run["activity"]["content"]
    assert not run["result"].get("workspace_run_id")


def test_disable_or_version_change_invalidates_confirmation_before_manual_request(manual_lab):
    _core, adapter = manual_lab
    rule_id = _create(adapter)
    _enable(adapter, rule_id)
    before = _counts(adapter.store)
    token = adapter.prepare_manual_run()
    assert token
    adapter.service.set_rule_enabled(rule_id, False, 1, user_confirmed=True)
    assert adapter.confirm_manual_run(token) is False
    assert _counts(adapter.store)["automation_runs"] == before["automation_runs"]
    assert adapter.service.global_enabled()


def test_unapproved_action_mutated_after_request_is_stopped_at_dispatch_boundary(manual_lab, monkeypatch):
    _core, adapter = manual_lab
    rule_id = _create(adapter)
    _enable(adapter, rule_id)
    from super_brain.automation_rules import AutomationRuleService, _authorization_scope
    original_begin = AutomationRuleService.begin_action

    def v1_snapshot_then_mutate(service, run_id, *args, **kwargs):
        claimed = original_begin(service, run_id, *args, **kwargs)
        if claimed is not None:
            changed = {
                "trigger": {"type": "manual"},
                "action": {"type": "notification", "title": "禁止", "message": "不可执行"},
                "concurrency": {"policy": "skip", "cooldown_seconds": 0},
            }
            service.store.connection.execute(
                "UPDATE automation_rules SET definition_json=?, action_type_v8='notification', "
                "authorization_scope_json=? WHERE rule_id=?",
                (json.dumps(changed, ensure_ascii=False),
                 json.dumps(_authorization_scope(changed["action"])), rule_id),
            )
            service.store.connection.commit()
        return claimed

    monkeypatch.setattr(AutomationRuleService, "begin_action", v1_snapshot_then_mutate)
    token = adapter.prepare_manual_run()
    assert token and adapter.confirm_manual_run(token) is False
    run_id = adapter.current_run_id
    latest = adapter.service.run(run_id)
    assert latest["state"] == "skipped", adapter.manual_status
    assert not any(item.get("run_id") == run_id for item in adapter.service.activities(limit=500))
    assert adapter.status_code == "dispatch_rejected"


def test_worker_lock_wait_is_not_reported_as_success_and_can_resume_explicitly(manual_lab):
    _core, adapter = manual_lab
    rule_id = _create(adapter)
    _enable(adapter, rule_id)
    from super_brain.worker_lock import WorkerFileLock

    blocker = WorkerFileLock(adapter.store.database_path)
    blocker.worker_id = adapter.service._worker_lock.worker_id
    blocker.path = adapter.service._worker_lock.path
    assert blocker.acquire()
    token = adapter.prepare_manual_run()
    assert token and adapter.confirm_manual_run(token)
    assert adapter.current_run["state"] == "queued"
    assert adapter.status_code == "waiting_admission"
    assert adapter.status_code != "completed"
    blocker.release()
    assert adapter.continue_queued_run()
    assert adapter.current_run["state"] == "completed"


def test_v1_coordinator_priority_refusal_is_not_reported_as_success(manual_lab):
    _core, adapter = manual_lab
    rule_id = _create(adapter)
    _enable(adapter, rule_id)
    from super_brain.coordination import CoordinationService

    coordinator = CoordinationService(adapter.store)
    higher_priority_job = coordinator.create_diagnostic_summary_job()
    run_id = ""
    try:
        token = adapter.prepare_manual_run()
        assert token and adapter.confirm_manual_run(token)
        run_id = adapter.current_run_id
        run = adapter.service.run(run_id)
        assert run["state"] == "queued"
        assert adapter.status_code == "waiting_admission"
        assert run.get("activity") is None
        decision = adapter.store.connection.execute(
            "SELECT d.reason_code FROM coordination_decisions d "
            "JOIN coordination_jobs j ON j.queue_id=d.queue_id "
            "WHERE j.source_kind='automation' AND j.source_id=? "
            "ORDER BY d.decision_id DESC LIMIT 1", (run_id,),
        ).fetchone()
        assert decision is not None and decision["reason_code"] == "higher_priority_waiting"
        assert adapter.store.connection.execute(
            "SELECT 1 FROM automation_activities WHERE run_id=?", (run_id,),
        ).fetchone() is None
    finally:
        if run_id:
            row = adapter.service.run(run_id)
            if row is not None and row["state"] == "queued" and not adapter.unresolved:
                disable = adapter.prepare_rule_toggle(rule_id, False)
                if disable:
                    adapter.confirm_intent(disable)
        coordinator.cancel_job(higher_priority_job)
    assert adapter.service.run(run_id)["state"] == "skipped"
    assert adapter.service.run(run_id).get("activity") is None


def test_committed_activity_response_loss_recovers_without_replaying_action(manual_lab, monkeypatch):
    _core, adapter = manual_lab
    rule_id = _create(adapter)
    _enable(adapter, rule_id)
    before = _counts(adapter.store)
    original = adapter.service.execute_action
    calls = []

    def commit_activity_then_lose_response(run_id):
        calls.append(run_id)
        original(run_id)
        raise RuntimeError("injected response loss after committed activity")

    monkeypatch.setattr(adapter.service, "execute_action", commit_activity_then_lose_response)
    token = adapter.prepare_manual_run()
    assert token and adapter.confirm_manual_run(token) is False
    run_id = adapter.current_run_id
    assert adapter.run_unresolved and run_id
    assert adapter.service.run(run_id)["state"] == "completed"
    assert _counts(adapter.store)["automation_runs"] == before["automation_runs"] + 1
    assert _counts(adapter.store)["automation_activities"] == before["automation_activities"] + 1
    assert adapter.prepare_manual_run() == ""
    assert adapter.close() is False

    monkeypatch.setattr(adapter.service, "execute_action", original)
    assert adapter.review_manual_run_unresolved()
    assert adapter.current_run["activity"]["activity_type"] == "record_event"
    assert _counts(adapter.store)["automation_runs"] == before["automation_runs"] + 1
    assert _counts(adapter.store)["automation_activities"] == before["automation_activities"] + 1
    assert calls == [run_id]


def test_explicit_disable_uses_v1_to_skip_queued_runs_and_unlock_close(manual_lab):
    _core, adapter = manual_lab
    rule_id = _create(adapter)
    _enable(adapter, rule_id)
    from super_brain.worker_lock import WorkerFileLock

    blocker = WorkerFileLock(adapter.store.database_path)
    blocker.worker_id = adapter.service._worker_lock.worker_id
    blocker.path = adapter.service._worker_lock.path
    assert blocker.acquire()
    try:
        first_preview = adapter.prepare_manual_run()
        assert first_preview and adapter.confirm_manual_run(first_preview)
        first_run_id = adapter.current_run_id
        assert adapter.current_run_state == "queued"
        assert adapter.close() is False

        gate_token = adapter.prepare_global_toggle(False)
        assert gate_token and adapter.confirm_intent(gate_token)
        assert adapter.current_run["state"] == "skipped"
        assert adapter.current_run["events"][-1]["event_name"] == "automation_globally_disabled"
        assert adapter.current_run["activity"] is None
        assert adapter.service.run(first_run_id)["state"] == "skipped"

        gate_token = adapter.prepare_global_toggle(True)
        assert gate_token and adapter.confirm_intent(gate_token)
        second_preview = adapter.prepare_manual_run()
        assert second_preview and adapter.confirm_manual_run(second_preview)
        second_run_id = adapter.current_run_id
        assert second_run_id != first_run_id and adapter.current_run_state == "queued"

        rule_token = adapter.prepare_rule_toggle(rule_id, False)
        assert rule_token and adapter.confirm_intent(rule_token), adapter.status
        assert adapter.current_run["state"] == "skipped"
        assert adapter.current_run["events"][-1]["event_name"] == "unstarted_run_invalidated"
        assert adapter.current_run["activity"] is None
        assert adapter.service.run(second_run_id)["state"] == "skipped"
    finally:
        blocker.release()
    assert adapter.prepare_close()


def test_committed_manual_request_response_loss_recovers_readonly_without_retry(manual_lab, monkeypatch):
    _core, adapter = manual_lab
    rule_id = _create(adapter)
    _enable(adapter, rule_id)
    original = adapter.service.request_manual_run
    before = _counts(adapter.store)
    calls = []

    def commit_then_lose(*args, **kwargs):
        calls.append((args, kwargs))
        original(*args, **kwargs)
        raise RuntimeError("injected committed manual run response loss")

    monkeypatch.setattr(adapter.service, "request_manual_run", commit_then_lose)
    token = adapter.prepare_manual_run()
    assert token and adapter.confirm_manual_run(token) is False
    assert adapter.run_unresolved and adapter.current_run_id == ""
    rows = adapter.store.connection.execute(
        "SELECT run_id, rule_id, rule_version, trigger_kind, state FROM automation_runs"
    ).fetchall()
    assert len(rows) == 1 and rows[0]["trigger_kind"] == "manual"
    assert _counts(adapter.store)["automation_runs"] == before["automation_runs"] + 1
    assert adapter.prepare_manual_run() == ""
    assert adapter.close() is False
    monkeypatch.setattr(adapter.service, "request_manual_run", original)
    assert adapter.review_manual_run_unresolved()
    recovered_id = adapter.current_run_id
    assert recovered_id == rows[0]["run_id"]
    assert _counts(adapter.store)["automation_runs"] == before["automation_runs"] + 1
    assert adapter.continue_queued_run()
    assert adapter.current_run["state"] == "completed"
    assert len(calls) == 1


def test_ambiguous_manual_run_recovery_remains_unknown_without_clearing_lock(manual_lab, monkeypatch):
    _core, adapter = manual_lab
    rule_id = _create(adapter)
    _enable(adapter, rule_id)
    original = adapter.service.request_manual_run

    def commit_then_lose(*args, **kwargs):
        original(*args, **kwargs)
        raise RuntimeError("injected response loss")

    monkeypatch.setattr(adapter.service, "request_manual_run", commit_then_lose)
    token = adapter.prepare_manual_run()
    assert token and not adapter.confirm_manual_run(token)
    actual_snapshot = adapter._read_manual_run_snapshot
    monkeypatch.setattr(adapter, "_read_manual_run_snapshot", lambda pending: ([], [], {}, {}))
    assert adapter.review_manual_run_unresolved() is False
    assert adapter.run_unresolved and adapter.close() is False
    monkeypatch.setattr(adapter, "_read_manual_run_snapshot", actual_snapshot)
    monkeypatch.setattr(adapter.service, "request_manual_run", original)
    assert adapter.review_manual_run_unresolved()
    assert adapter.continue_queued_run()


def test_history_browsing_is_read_only_and_returns_events_for_selected_run(manual_lab):
    _core, adapter = manual_lab
    rule_id = _create(adapter)
    _enable(adapter, rule_id)
    run_id = _run(adapter)
    before = _counts(adapter.store)
    history = adapter.refresh_history()
    assert any(row["runId"] == run_id and row["ruleId"] == rule_id for row in history)
    details = adapter.select_run(run_id)
    assert details["runId"] == run_id
    assert details["events"][-1]["event_name"] == "action_completed"
    assert details["activity"]["activity_type"] == "record_event"
    assert adapter.refresh_history()
    assert _counts(adapter.store) == before


def test_manual_automation_qml_requires_second_confirmation_and_exposes_local_history(manual_lab, qapp):
    from PySide6.QtCore import QCoreApplication, QObject, QUrl
    from PySide6.QtQml import QQmlApplicationEngine, QQmlComponent
    from automation_rule_bridge import AutomationRuleBridge

    _core, adapter = manual_lab
    bridge = AutomationRuleBridge(adapter)
    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty("automationRules", bridge)
    engine.addImportPath(str(APP_ROOT / "qml"))
    source = b'''import QtQuick\nimport QtQuick.Window\nimport "pages"\nWindow { width: 900; height: 650; visible: true; AutomationPage { anchors.fill: parent } }'''
    component = QQmlComponent(engine)
    component.setData(source, QUrl.fromLocalFile(str(APP_ROOT / "qml" / "function-closure04-test.qml")))
    window = component.create()
    assert window is not None, " | ".join(error.toString() for error in component.errors())
    try:
        QCoreApplication.processEvents()
        def find(name):
            item = window.findChild(QObject, name)
            if item is not None:
                return item
            stack = [window.contentItem()]
            while stack:
                item = stack.pop()
                if item.objectName() == name:
                    return item
                stack.extend(item.childItems())
            raise AssertionError(f"missing QML object: {name}")

        assert find("automationManualTrigger") is not None
        assert find("automationLocalRunHistory") is not None
        assert find("automationConfirmManualRun").property("enabled") is False
        assert adapter.service.list_runs() == []
    finally:
        window.close()
        QCoreApplication.processEvents()
        engine.deleteLater()
        QCoreApplication.processEvents()


def test_application_close_and_navigation_contract_include_automation_protection():
    app_qml = (APP_ROOT / "qml" / "App.qml").read_text(encoding="utf-8")
    source = (APP_ROOT / "main.py").read_text(encoding="utf-8")
    assert "automationBridge.prepareClose()" in app_qml
    assert "automation_rules.protected" in source
