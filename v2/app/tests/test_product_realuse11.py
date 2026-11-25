"""PRODUCT-REALUSE11: persistent V1 automation rules in isolated SQLite."""
from __future__ import annotations

from datetime import datetime, timedelta
import json
import os
from pathlib import Path
import sys
import uuid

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
def persistent_lab():
    from super_brain.storage import LocalStore
    from super_brain.tasking import TaskService
    from super_brain.worker_lock import WorkerFileLock
    from domain.automation_persistent_lab import PersistentAutomationRuleLabAdapter

    # The EE01 child temp directory is already isolated and removed by the
    # runner. Put SQLite directly below it: pytest's nested tmp_path can make
    # V1's fixed-length WorkerFileLock path exceed the Windows path limit.
    isolated_root = Path(os.environ["TEMP"]).resolve(strict=True)
    database = isolated_root / f"realuse11-{uuid.uuid4().hex}.sqlite"
    lock = WorkerFileLock(database)
    assert lock.path.parent.parent == isolated_root
    assert len(str(lock.path)) < 240
    store = LocalStore(database)
    tasks = TaskService(store, sample_interval_seconds=10)
    adapter = PersistentAutomationRuleLabAdapter(
        tasks, store, database_path=database, manual_run_enabled=True,
        schedule_execution_enabled=True,
    )
    yield database, tasks, store, adapter
    if adapter.pending_token:
        adapter.cancel_intent(adapter.pending_token)
    if adapter.manual_pending_token:
        adapter.cancel_manual_run(adapter.manual_pending_token)
    if adapter.dirty:
        adapter.cancel_draft()
    if adapter.unresolved:
        assert adapter.review_unresolved()
    assert adapter.close()
    store.close()


def _counts(store):
    names = (
        "automation_rules", "automation_schedule_state", "automation_runs",
        "automation_run_events", "automation_activities", "automation_rule_audit",
        "coordination_jobs", "tasks", "task_events", "workspace_runs",
        "workflow_runs", "permission_audit",
    )
    return {name: int(store.connection.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0])
            for name in names}


def _create(adapter, *, name="合成自动化规则", kind="manual", schedule_kind="once",
            action="record_event", local_datetime=None, local_time=None, weekdays=None):
    assert adapter.begin_new()
    adapter.set_draft_name(name)
    adapter.set_draft_description("仅在隔离数据库中验证规则及本地活动。")
    assert adapter.set_draft_trigger_type(kind)
    if kind == "schedule":
        assert adapter.set_draft_schedule_kind(schedule_kind)
        if schedule_kind == "once":
            value = local_datetime or (datetime.now() + timedelta(minutes=4)).replace(
                second=0, microsecond=0
            ).strftime("%Y-%m-%dT%H:%M")
            adapter.set_draft_schedule_local_datetime(value)
        else:
            value = local_time or (datetime.now() + timedelta(minutes=4)).strftime("%H:%M")
            adapter.set_draft_schedule_local_time(value)
            if schedule_kind == "weekly":
                days = weekdays if weekdays is not None else [datetime.now().weekday()]
                assert adapter.set_draft_schedule_weekdays(",".join(map(str, days)))
    assert adapter.set_draft_action_type(action)
    if action == "record_event":
        adapter.set_draft_action_title("本地合成记录")
        adapter.set_draft_action_content("仅写入隔离 SQLite 活动。")
    token = adapter.prepare_save()
    assert token, adapter.status
    assert adapter.confirm_intent(token), adapter.status
    return adapter.selected_rule_id


def _authorize(adapter, rule_id):
    token = adapter.prepare_global_toggle(True)
    assert token and adapter.confirm_intent(token), adapter.manual_status
    assert adapter.select_rule(rule_id), adapter.status
    token = adapter.prepare_rule_toggle(rule_id, True)
    assert token and adapter.confirm_intent(token), adapter.manual_status


def _freeze_v1_schedule_time(monkeypatch, epoch):
    import super_brain.automation_rules as automation_rules
    from datetime import datetime, timezone

    def controlled_iso(value=None):
        stamp = float(epoch if value is None else value)
        return datetime.fromtimestamp(stamp, timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")

    monkeypatch.setattr(automation_rules, "_utc_iso", controlled_iso)


def test_persistent_mode_requires_persistent_session_and_all_execution_flags():
    from main import resolve_session_mode

    args = dict(
        isolated_db=True, plan_lab=False, automation_lab=True,
        automation_manual_run_lab=True, automation_schedule_lab=True,
        workspace_user_app_lab=True, persistent_app_workspace_lab=True,
    )
    assert resolve_session_mode(**args) == "isolated_persistent_app_workspace"
    for removed in ("automation_manual_run_lab", "workspace_user_app_lab",
                    "persistent_app_workspace_lab", "automation_lab"):
        invalid = dict(args)
        invalid[removed] = False
        with pytest.raises(ValueError):
            resolve_session_mode(**invalid)
    with pytest.raises(ValueError, match="mutually exclusive"):
        resolve_session_mode(**{**args, "automation_once_schedule_lab": True})


def test_multiple_manual_once_daily_weekly_rules_persist_and_remain_disabled(persistent_lab):
    database, _tasks, store, adapter = persistent_lab
    ids = [
        _create(adapter, name="手动规则", kind="manual"),
        _create(adapter, name="一次性规则", kind="schedule", schedule_kind="once"),
        _create(adapter, name="每日规则", kind="schedule", schedule_kind="daily"),
        _create(adapter, name="每周规则", kind="schedule", schedule_kind="weekly"),
    ]
    assert len(set(ids)) == 4
    rows = adapter.service.list_rules()
    assert len(rows) == 4
    assert all(not row["enabled"] and row["authorized_version"] is None for row in rows)
    triggers = {row["name"]: row["definition"]["trigger"] for row in rows}
    assert triggers["手动规则"] == {"type": "manual"}
    assert triggers["一次性规则"]["schedule_kind"] == "once"
    assert triggers["每日规则"]["schedule_kind"] == "daily"
    assert triggers["每周规则"]["schedule_kind"] == "weekly"
    assert Path(database).exists()
    before = _counts(store)
    reopened = type(adapter)(_tasks, store, database_path=database,
                             manual_run_enabled=True, schedule_execution_enabled=True)
    try:
        assert {row["name"] for row in reopened.service.list_rules()} == {
            "手动规则", "一次性规则", "每日规则", "每周规则",
        }
        assert all(not row["enabled"] and row["authorized_version"] is None
                   for row in reopened.service.list_rules())
        assert _counts(store)["automation_runs"] == before["automation_runs"]
    finally:
        assert reopened.close()


def test_search_categories_and_copy_create_only_a_disabled_draft(persistent_lab):
    _db, _tasks, _store, adapter = persistent_lab
    rule_id = _create(adapter, name="每周整理", kind="schedule", schedule_kind="weekly")
    assert [item["name"] for item in adapter.search_rules("整理", "weekly")] == ["每周整理"]
    assert adapter.search_rules("不存在", "all") == []
    before = _counts(adapter.store)
    assert adapter.copy_rule(rule_id)
    assert adapter.selected_rule_id == ""
    assert adapter.dirty
    assert adapter.draft_name == "每周整理 - 副本"
    assert adapter.prepare_save()
    assert _counts(adapter.store) == before
    assert adapter.cancel_intent(adapter.pending_token)
    assert adapter.cancel_draft()


def test_edit_uses_v1_version_conflict_and_invalidates_old_authorization(persistent_lab):
    _db, _tasks, _store, adapter = persistent_lab
    rule_id = _create(adapter, kind="schedule", schedule_kind="daily")
    _authorize(adapter, rule_id)
    assert adapter.schedule_listener_active
    assert adapter.select_rule(rule_id)
    adapter.set_draft_name("已修改规则")
    token = adapter.prepare_save()
    assert token and adapter.confirm_intent(token)
    row = adapter.service.get_rule(rule_id)
    assert row["version"] == 2 and not row["enabled"]
    assert row["authorized_version"] is None
    assert rule_id not in adapter._session_rule_authorizations
    assert adapter.schedule_listener_active is False
    with pytest.raises(Exception):
        adapter.service.update_rule(rule_id, 1, "过期写入", "", row["definition"])


def test_v1_manual_action_creates_real_activity_and_readonly_history(persistent_lab, monkeypatch):
    _db, _tasks, store, adapter = persistent_lab
    rule_id = _create(adapter)
    _authorize(adapter, rule_id)
    before = _counts(store)
    claim_errors = []
    original_claim = adapter.service.claim_next

    def observe_claim(*args, **kwargs):
        try:
            return original_claim(*args, **kwargs)
        except Exception as exc:
            import traceback
            claim_errors.append((type(exc).__name__, [
                (frame.name, frame.lineno) for frame in traceback.extract_tb(exc.__traceback__)
            ]))
            raise

    monkeypatch.setattr(adapter.service, "claim_next", observe_claim)
    token = adapter.prepare_manual_run()
    assert token and adapter.confirm_manual_run(token), (
        f"{adapter.manual_status}; claim_errors={claim_errors}; unresolved={adapter._manual_unresolved}"
    )
    assert adapter.current_run_state == "completed"
    facts = adapter.select_run(adapter.current_run_id)
    assert facts and facts["state"] == "completed"
    assert facts["activity"]["title"] == "本地合成记录"
    assert store.connection.execute("SELECT COUNT(*) FROM workflow_runs").fetchone()[0] == before["workflow_runs"]
    assert store.connection.execute("SELECT COUNT(*) FROM workspace_runs").fetchone()[0] == before["workspace_runs"]
    before_history = _counts(store)
    assert adapter.refresh_history()
    assert _counts(store) == before_history
    assert bool(adapter.service.get_rule(rule_id)["enabled"]) is True


@pytest.mark.parametrize("schedule_kind", ["once", "daily", "weekly"])
def test_v1_schedule_due_occurrence_runs_once_and_reads_real_facts(persistent_lab, schedule_kind, monkeypatch):
    _db, _tasks, store, adapter = persistent_lab
    rule_id = _create(adapter, name=f"{schedule_kind}触发", kind="schedule", schedule_kind=schedule_kind)
    _authorize(adapter, rule_id)
    due = adapter.service.next_local_occurrence(rule_id)
    assert due is not None
    _freeze_v1_schedule_time(monkeypatch, due)
    before = _counts(store)
    first = adapter.process_due_for_test(now_epoch=due, activation_epoch=due - 30)
    assert first["status"] == "completed", (
        f"{adapter.schedule_status}; worker_result={first}; unresolved={adapter._schedule_unresolved}"
    )
    facts = adapter.service.read_run_facts(
        adapter.current_run_id, expected=adapter._session_rule_authorizations[rule_id],
    )
    assert facts["run"]["state"] == "completed"
    assert facts["run"]["trigger_kind"] == "schedule"
    assert facts["activity"]["activity_type"] == "record_event"
    assert facts["events"][-1]["event_name"] == "action_completed"
    after = _counts(store)
    assert after["automation_runs"] == before["automation_runs"] + 1
    assert after["automation_activities"] == before["automation_activities"] + 1
    replay = adapter.process_due_for_test(now_epoch=due + 3, activation_epoch=due - 30)
    assert replay["status"] == "waiting_time"
    assert _counts(store) == after
    assert adapter.schedule_listener_active is False if schedule_kind == "once" else True


def test_two_schedules_coexist_without_v1_global_queue_crossing_unapproved_rules(persistent_lab):
    _db, _tasks, store, adapter = persistent_lab
    once = _create(adapter, name="隔离一次", kind="schedule", schedule_kind="once")
    daily = _create(adapter, name="隔离每日", kind="schedule", schedule_kind="daily")
    _authorize(adapter, once)
    # Rule authorization is independently bound to the selected full identity.
    assert adapter.select_rule(daily)
    token = adapter.prepare_rule_toggle(daily, True)
    assert token and adapter.confirm_intent(token)
    assert len(adapter._session_rule_authorizations) == 2
    assert adapter.schedule_listener_active
    assert _counts(store)["automation_runs"] == 0


def test_late_schedule_is_missed_by_v1_without_catchup_or_activity(persistent_lab, monkeypatch):
    _db, _tasks, store, adapter = persistent_lab
    rule_id = _create(adapter, kind="schedule", schedule_kind="once")
    _authorize(adapter, rule_id)
    due = adapter.service.next_local_occurrence(rule_id)
    assert due is not None
    _freeze_v1_schedule_time(monkeypatch, due + 21)
    result = adapter.process_due_for_test(now_epoch=due + 21, activation_epoch=due - 60)
    assert result["status"] == "missed"
    expected = adapter._session_rule_authorizations[rule_id]
    facts = adapter.service.read_run_facts(adapter.current_run_id, expected=expected)
    assert facts["run"]["state"] == "missed"
    assert facts["activity"] is None
    before = _counts(store)
    assert adapter.process_due_for_test(now_epoch=due, activation_epoch=due - 60)["status"] == "waiting_time"
    assert _counts(store) == before


def test_v1_committed_occurrence_with_lost_response_is_readonly_recoverable(persistent_lab, monkeypatch):
    _db, _tasks, store, adapter = persistent_lab
    rule_id = _create(adapter, kind="schedule", schedule_kind="once")
    _authorize(adapter, rule_id)
    due = adapter.service.next_local_occurrence(rule_id)
    assert due is not None
    _freeze_v1_schedule_time(monkeypatch, due)
    before = _counts(store)
    from domain.automation_persistent_schedule import PersistentScheduleAutomationService
    original = PersistentScheduleAutomationService.process_due_schedules

    def commit_then_lose(self, *args, **kwargs):
        result = original(self, *args, **kwargs)
        raise RuntimeError("synthetic response lost after V1 commit")

    monkeypatch.setattr(PersistentScheduleAutomationService, "process_due_schedules", commit_then_lose)
    result = adapter.process_due_for_test(now_epoch=due, activation_epoch=due - 30)
    assert result["status"] == "unknown"
    assert adapter.unresolved
    assert _counts(store)["automation_runs"] == before["automation_runs"] + 1
    assert adapter.current_run_id == ""
    assert adapter.prepare_manual_run() == ""
    assert adapter.prepare_close() is False
    after_commit = _counts(store)
    monkeypatch.setattr(PersistentScheduleAutomationService, "process_due_schedules", original)
    assert adapter.review_schedule_unknown_readonly()
    assert _counts(store) == after_commit
    assert adapter.current_run_id
    assert adapter.current_run_state == "queued"
    assert adapter.select_rule(rule_id)
    disable_token = adapter.prepare_rule_toggle(rule_id, False)
    assert disable_token and adapter.confirm_intent(disable_token)
    assert adapter.service.run(adapter.current_run_id)["state"] == "skipped"


def test_timezone_signature_change_revokes_current_session_schedule_snapshot(persistent_lab, monkeypatch):
    _db, _tasks, store, adapter = persistent_lab
    rule_id = _create(adapter, kind="schedule", schedule_kind="daily")
    _authorize(adapter, rule_id)
    before = _counts(store)
    import domain.automation_persistent_lab as persistent_module
    monkeypatch.setattr(persistent_module, "local_timezone_signature", lambda: ("different-zone",))
    assert adapter.schedule_listener_active is False
    assert adapter.process_due_for_test(now_epoch=adapter._clock() + 86400)["status"] == "waiting_authorization"
    assert _counts(store) == before


def test_soft_deleted_name_can_be_recreated_without_reactivating_old_identity(persistent_lab):
    _db, _tasks, store, adapter = persistent_lab
    first = _create(adapter, name="可重建规则")
    token = adapter.prepare_delete()
    assert token and adapter.confirm_intent(token)
    assert adapter.service.get_rule(first) is None
    second = _create(adapter, name="可重建规则")
    assert second != first
    rows = adapter.service.list_rules(include_deleted=True)
    assert len([row for row in rows if row["name"] == "可重建规则"]) == 2
    assert not adapter.service.get_rule(second)["enabled"]
    assert store.connection.execute("SELECT COUNT(*) FROM automation_runs").fetchone()[0] == 0


def test_database_guard_rejects_unauthorized_trigger_or_action_edit(persistent_lab):
    _db, _tasks, store, adapter = persistent_lab
    rule_id = _create(adapter, kind="schedule", schedule_kind="daily")
    with pytest.raises(Exception):
        store.connection.execute(
            "UPDATE automation_rules SET action_type_v8='start_workflow', "
            "definition_json=? WHERE rule_id=?",
            (json.dumps({"trigger": {"type": "schedule", "schedule_kind": "once",
                                      "local_datetime": "2099-01-01T00:00", "timezone": "local"},
                         "action": {"type": "start_workflow", "workflow_id": "unsafe"},
                         "concurrency": {"policy": "skip", "cooldown_seconds": 0}}), rule_id),
        )
    assert adapter.service.get_rule(rule_id)["definition"]["action"]["type"] == "record_event"


def test_reopened_persistent_session_revokes_prior_global_and_rule_authorization(persistent_lab):
    database, tasks, store, adapter = persistent_lab
    rule_id = _create(adapter, kind="schedule", schedule_kind="daily")
    _authorize(adapter, rule_id)
    assert adapter.schedule_listener_active
    assert adapter.close()
    reopened = type(adapter)(tasks, store, database_path=database,
                             manual_run_enabled=True, schedule_execution_enabled=True)
    try:
        row = reopened.service.get_rule(rule_id)
        assert row is not None and not row["enabled"] and row["authorized_version"] is None
        assert reopened.service.global_enabled() is False
        assert reopened.schedule_listener_active is False
        assert reopened._session_rule_authorizations == {}
    finally:
        assert reopened.close()


def test_qml_exposes_rule_search_copy_and_daily_weekly_schedule_controls(persistent_lab):
    from PySide6.QtCore import QObject, QCoreApplication, QUrl
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlComponent, QQmlEngine
    from PySide6.QtQuick import QQuickWindow
    from PySide6.QtQuickControls2 import QQuickStyle
    from automation_rule_bridge import AutomationRuleBridge

    _db, _tasks, _store, adapter = persistent_lab
    _create(adapter, name="QML 合成规则")
    bridge = AutomationRuleBridge(adapter)
    assert bridge.refreshRules()
    assert len(bridge.items) == 1
    assert len(bridge.searchRules("", "all")) == 1
    QQuickStyle.setStyle("Basic")
    app = QGuiApplication.instance() or QGuiApplication([])
    engine = QQmlEngine()
    engine.rootContext().setContextProperty("automationRules", bridge)
    engine.addImportPath(str(APP_ROOT / "qml"))
    component = QQmlComponent(engine)
    component.loadUrl(QUrl.fromLocalFile(str(APP_ROOT / "qml" / "pages" / "AutomationPage.qml")))
    root = component.create()
    if root is None:
        errors = " | ".join(error.toString() for error in component.errors())
        engine.deleteLater()
        pytest.fail("AutomationPage QML failed to load: " + errors)
    root.setWidth(900)
    root.setHeight(650)
    window = QQuickWindow()
    window.resize(900, 650)
    root.setParentItem(window.contentItem())
    window.show()
    QCoreApplication.processEvents()
    try:
        assert root.selectSection("rules")
        QCoreApplication.processEvents()
        repeater = root.findChild(QObject, "automationRulesRepeater")
        assert repeater is not None and repeater.property("count") == 1
        assert root.copyRule(bridge.items[0]["ruleId"]) is True
        assert root.property("selectedSection") == "editor"
        assert adapter.dirty and adapter.draft_name == "QML 合成规则 - 副本"
        assert root.selectSection("editor")
        QCoreApplication.processEvents()
        names = {item.objectName() for item in root.findChildren(QObject)}
        expected = {
            "automationRuleSearch", "automationRuleCategory",
            "automationTriggerType", "automationScheduleKind",
            "automationScheduleLocalTime", "automationScheduleWeekdays",
        }
        assert expected <= names, f"missing={sorted(expected - names)}"
        assert bridge.searchRules("", "all") is not None
        assert bridge.setDraftScheduleLocalTime("08:15") is True
        assert bridge.setDraftScheduleWeekdays("0,2,4") is True
    finally:
        root.deleteLater()
        window.close()
        window.deleteLater()
        QCoreApplication.processEvents()
        engine.deleteLater()
        QCoreApplication.processEvents()


def test_legacy_once_schedule_adapter_accepts_base_schedule_mode_initialization():
    """The inherited one-shot mode must survive the base compatibility assignment."""
    from workspace_core_bridge import create_isolated_bridge
    from domain.automation_once_schedule_lab import AutomationOnceScheduleLabAdapter

    core = create_isolated_bridge(REPOSITORY_ROOT)
    adapter = None
    try:
        adapter = AutomationOnceScheduleLabAdapter(
            core.tasks, core.tasks.store, database_path=core.isolated_database_path,
            autostart=False,
        )
        core.register_resource_closer(adapter.close)
        assert adapter.schedule_mode_enabled is True
        assert adapter._schedule_mode_enabled is True
        assert adapter.draft_trigger_type == "schedule"
        assert adapter.draft_schedule_kind == "once"
    finally:
        if adapter is not None:
            assert adapter.close()
        core.close()
