from __future__ import annotations

import json
from datetime import datetime, timezone
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import uuid

import pytest

APP_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = APP_ROOT.parents[1]
for candidate in (APP_ROOT, APP_ROOT / "tests", REPOSITORY_ROOT / "src"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from super_brain.automation import WorkspaceService
from super_brain.automation_rules import AutomationRuleService
from super_brain.config import MonitorConfig, write_default_config
from super_brain.models import Sample
from super_brain.scenarios import ScenarioService
from super_brain.scenario_advice import ScenarioAdviceService
from super_brain.proactive_coordination import ProactiveCoordinationService
from super_brain.insights import LocalInsightService
from super_brain.storage import LocalStore
from super_brain.tasking import TaskService
from super_brain.workflow import WorkflowService


NOW = datetime(2026, 11, 25, 9, 0, tzinfo=timezone.utc)


def _sample(store: LocalStore, at: datetime = NOW, *, power: str = "plugged_in") -> None:
    store.record_sample(Sample(
        collected_at=at, monotonic_seconds=10.0, cpu_name="Synthetic CPU",
        cpu_percent=18.0, cpu_frequency_ghz=2.4, memory_total_bytes=8 * 1024**3,
        memory_percent=38.0, power_state=power,
    ))


def _services(tmp_path: Path):
    db = tmp_path / "workspace.sqlite3"
    store = LocalStore(db)
    tasks = TaskService(store, 10)
    workspace = WorkspaceService(tasks)
    workflows = WorkflowService(store, tasks)
    automation = AutomationRuleService(store, tasks)
    data_dir = tmp_path / "scenario-insight"
    data_dir.mkdir()
    write_default_config(data_dir / "config.ini")
    core = SimpleNamespace(
        tasks=tasks, isolated_database_path=db, isolated_root=tmp_path,
    )
    return store, core, workflows, automation, data_dir


def test_scenario_insight_adapter_requires_explicit_persistent_session_and_matching_store(tmp_path):
    from domain.scenario_insight_lab import ScenarioInsightLabAdapter

    store, core, workflows, automation, data_dir = _services(tmp_path)
    try:
        with pytest.raises(ValueError, match="持久化会话"):
            ScenarioInsightLabAdapter(core, data_dir=data_dir, persistent_session=False)
        wrong = SimpleNamespace(
            tasks=TaskService(LocalStore(tmp_path / "other.sqlite3"), 10),
            isolated_database_path=tmp_path / "workspace.sqlite3", isolated_root=tmp_path,
        )
        with pytest.raises(ValueError, match="数据库身份"):
            ScenarioInsightLabAdapter(wrong, data_dir=data_dir, persistent_session=True)
        wrong.tasks.store.close()
    finally:
        automation.release_worker_after_shutdown()
        store.close()


def test_coordination_page_reads_v1_priority_queue_and_controls_device_alerts(tmp_path):
    from PySide6.QtCore import QObject, QUrl
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlComponent, QQmlEngine
    from domain.scenario_insight_lab import ScenarioInsightLabAdapter
    from scenario_insight_bridge import ScenarioInsightBridge
    from super_brain.coordination import CoordinationService
    from super_brain.models import AnomalyEvent, Sample

    store, core, workflows, automation, data_dir = _services(tmp_path)
    adapter = ScenarioInsightLabAdapter(
        core, data_dir=data_dir, persistent_session=True,
        workflow_service=workflows, automation_service=automation,
    )
    app = QGuiApplication.instance() or QGuiApplication(["coordination-queue-offscreen"])
    engine = QQmlEngine()
    page = None
    try:
        coordinator = CoordinationService(store, sample_interval_seconds=10)
        coordinator.create_diagnostic_summary_job()
        coordinator.create_background_diagnostic_summary_job()

        automation.set_global_enabled(True, user_confirmed=True)
        rule_id = automation.create_rule("队列测试", "本地测试规则", {
            "trigger": {"type": "manual"},
            "action": {"type": "record_event", "title": "合成活动", "note": "队列状态核验"},
            "concurrency": {"policy": "skip", "cooldown_seconds": 0},
        })
        automation.set_rule_enabled(rule_id, True, 1, user_confirmed=True)
        run_id = automation.request_manual_run(rule_id)
        assert run_id

        now = datetime.now(timezone.utc)
        store.record_sample(Sample(
            collected_at=now, monotonic_seconds=10.0, cpu_name="Synthetic CPU",
            cpu_percent=96.0, cpu_frequency_ghz=0.5, memory_total_bytes=8 * 1024**3,
            memory_percent=38.0, power_state="plugged_in",
        ))
        event_id = store.begin_event(AnomalyEvent(
            now, now, {
                "rule": "suspected_cpu_throttling", "average_cpu_percent": 96.0,
                "average_cpu_threshold_percent": 80.0, "minimum_frequency_ghz": 0.5,
                "frequency_threshold_ghz": 1.0,
            },
        ))
        created_alert = coordinator.refresh_device_alert()["alert"]
        assert created_alert and created_alert["state"] == "new"

        before_read = int(store.connection.total_changes)
        assert adapter.refresh_coordination()
        assert int(store.connection.total_changes) == before_read
        jobs = adapter.coordination_jobs
        assert {row["priority"] for row in jobs} >= {0, 1, 2}
        assert any(row["state"] == "queued" and row["priority"] == 1 for row in jobs)
        assert "P0" in adapter.coordination_status and "P1" in adapter.coordination_status
        assert all("selectionKey" in row and len(row["selectionKey"]) == 24 for row in jobs)
        assert run_id not in repr(jobs) and rule_id not in repr(jobs)
        assert all(set(row) == {
            "selectionKey", "priority", "priorityLabel", "sourceLabel", "jobLabel", "state",
            "stateLabel", "waitReason", "longWait",
        } for row in jobs)

        alerts = adapter.coordination_alerts
        assert len(alerts) == 1 and alerts[0]["state"] == "new"
        alert_key = alerts[0]["selectionKey"]
        assert adapter.acknowledge_coordination_alert(alert_key)
        row = store.connection.execute(
            "SELECT state, acknowledged_at_utc FROM coordination_alerts WHERE alert_id = ?",
            (created_alert["alert_id"],),
        ).fetchone()
        assert row["state"] == "acknowledged" and row["acknowledged_at_utc"]
        assert adapter.silence_coordination_alert(alert_key, 3600)
        row = store.connection.execute(
            "SELECT state, silence_until_utc FROM coordination_alerts WHERE alert_id = ?",
            (created_alert["alert_id"],),
        ).fetchone()
        assert row["state"] == "silenced" and row["silence_until_utc"]

        bridge = ScenarioInsightBridge(adapter)
        engine.rootContext().setContextProperty("scenarioInsight", bridge)
        component = QQmlComponent(engine, QUrl.fromLocalFile(str(APP_ROOT / "qml" / "pages" / "CoordinationPage.qml")))
        page = component.create(engine.rootContext())
        assert page is not None, "CoordinationPage failed to load: " + " | ".join(
            error.toString() for error in component.errors()
        )
        page.setProperty("selectedSection", "queue")
        app.processEvents()
        assert page.findChild(QObject, "coordinationQueueSection") is not None
        assert page.findChild(QObject, "coordinationRefreshQueue") is not None
        assert page.findChild(QObject, "coordinationQueueStatus") is not None

        # Check that the real coordinator defers nonessential P2 work on a
        # confirmed severe-device snapshot, and that the read-only UI exposes
        # the durable reason instead of collapsing it to a generic status.
        severe_root = tmp_path / "p2-severe"
        severe_root.mkdir()
        severe_store, severe_core, severe_workflows, severe_automation, severe_data = _services(severe_root)
        severe_adapter = ScenarioInsightLabAdapter(
            severe_core, data_dir=severe_data, persistent_session=True,
            workflow_service=severe_workflows, automation_service=severe_automation,
        )
        try:
            severe_coordinator = CoordinationService(severe_store, sample_interval_seconds=10)
            severe_now = datetime.now(timezone.utc).replace(microsecond=0)
            severe_store.record_sample(Sample(
                collected_at=severe_now, monotonic_seconds=11.0, cpu_name="Synthetic CPU",
                cpu_percent=96.0, cpu_frequency_ghz=0.5, memory_total_bytes=8 * 1024**3,
                memory_percent=38.0, power_state="plugged_in",
            ))
            severe_store.begin_event(AnomalyEvent(severe_now, severe_now, {
                "rule": "suspected_cpu_throttling", "average_cpu_percent": 96.0,
                "average_cpu_threshold_percent": 80.0, "minimum_frequency_ghz": 0.5,
                "frequency_threshold_ghz": 1.0,
            }))
            p2_job = severe_coordinator.create_background_diagnostic_summary_job()
            # A high-resource declaration is allowed by the V1 floor; it is
            # needed to exercise the documented P2 severe-state deferral rule.
            severe_store.connection.execute(
                "UPDATE coordination_jobs SET cpu_load='high' WHERE source_kind='maintenance' AND source_id=?",
                (p2_job,),
            )
            severe_store.connection.commit()
            deferred = severe_coordinator.claim_maintenance_job(p2_job, "synthetic-p2-owner")
            assert not deferred.admitted
            assert deferred.reason_code == "confirmed_severe_device_state"
            assert deferred.device_state == "severe"
            p2_row = severe_store.connection.execute(
                "SELECT state, latest_decision, wait_reason FROM coordination_jobs WHERE source_id=?",
                (p2_job,),
            ).fetchone()
            assert tuple(p2_row) == (
                "deferred", "deferred_resource", "有效设备证据确认严重异常；非必要高资源后台任务已暂缓。",
            )
            p2_decision = severe_store.connection.execute(
                "SELECT reason_code, details_json FROM coordination_decisions WHERE queue_id=("
                "SELECT queue_id FROM coordination_jobs WHERE source_id=?) ORDER BY decision_id DESC LIMIT 1",
                (p2_job,),
            ).fetchone()
            assert p2_decision["reason_code"] == "confirmed_severe_device_state"
            assert json.loads(p2_decision["details_json"])["device_state"] == "severe"
            assert severe_adapter.refresh_coordination()
            p2_ui = next(row for row in severe_adapter.coordination_jobs if row["state"] == "deferred")
            assert p2_ui["waitReason"] == "严重设备异常，任务已暂缓"
        finally:
            severe_adapter.close()
            severe_automation.release_worker_after_shutdown()
            severe_store.close()

        # Prove max_active is enforced by the V1 claim transaction and is
        # visible as a durable wait reason, without dispatching either job.
        limit_root = tmp_path / "active-limit"
        limit_root.mkdir()
        limit_store, limit_core, limit_workflows, limit_automation, limit_data = _services(limit_root)
        limit_adapter = ScenarioInsightLabAdapter(
            limit_core, data_dir=limit_data, persistent_session=True,
            workflow_service=limit_workflows, automation_service=limit_automation,
        )
        try:
            limit_coordinator = CoordinationService(limit_store, sample_interval_seconds=10)
            limit_store.connection.execute(
                "UPDATE coordination_settings SET max_active=1 WHERE singleton_id=1"
            )
            limit_store.connection.commit()
            first_job = limit_coordinator.create_diagnostic_summary_job()
            second_job = limit_coordinator.create_diagnostic_summary_job()
            first_admission = limit_coordinator.claim_maintenance_job(first_job, "synthetic-p0-owner")
            assert first_admission.admitted
            second_admission = limit_coordinator.claim_maintenance_job(second_job, "synthetic-p0-owner-2")
            assert not second_admission.admitted
            assert second_admission.reason_code == "active_limit_reached"
            limit_row = limit_store.connection.execute(
                "SELECT state, latest_decision, wait_reason FROM coordination_jobs WHERE source_id=?",
                (second_job,),
            ).fetchone()
            assert tuple(limit_row) == (
                "queued", "wait_capacity", "本地任务并发名额已满，等待现有任务结束。",
            )
            decision = limit_store.connection.execute(
                "SELECT reason_code FROM coordination_decisions WHERE queue_id=("
                "SELECT queue_id FROM coordination_jobs WHERE source_id=?) ORDER BY decision_id DESC LIMIT 1",
                (second_job,),
            ).fetchone()
            assert decision["reason_code"] == "active_limit_reached"
            assert limit_adapter.refresh_coordination()
            capacity_ui = next(
                row for row in limit_adapter.coordination_jobs
                if row["priority"] == 0 and row["state"] == "queued"
            )
            assert capacity_ui["waitReason"] == "达到并发上限"
            assert limit_store.connection.execute(
                "SELECT COUNT(*) FROM coordination_jobs WHERE state='running'"
            ).fetchone()[0] == 0
        finally:
            limit_adapter.close()
            limit_automation.release_worker_after_shutdown()
            limit_store.close()
    finally:
        if page is not None:
            page.deleteLater()
        engine.deleteLater()
        adapter.close()
        automation.release_worker_after_shutdown()
        store.close()
        app.processEvents()


def test_scenario_cards_crud_versions_and_reopen_through_v1_store(tmp_path):
    from domain.scenario_insight_lab import ScenarioInsightLabAdapter

    store, core, workflows, automation, data_dir = _services(tmp_path)
    adapter = ScenarioInsightLabAdapter(
        core, data_dir=data_dir, persistent_session=True,
        workflow_service=workflows, automation_service=automation,
    )
    try:
        created = adapter.save_card(
            "早间准备", "先检查状态再进入常用模块。",
            [{"target_type": "feature", "target_id": "device.home"}],
            {"power_state": "plugged_in"},
        )
        assert created["version"] == 1 and created["enabled"] is True
        edited = adapter.save_card(
            "早间准备", "查看设备与今日状态。",
            [{"target_type": "feature", "target_id": "coordination.center"}],
            {"power_state": "plugged_in"},
            scenario_id=created["scenarioId"], expected_version=1,
        )
        assert edited["version"] == 2
        with pytest.raises(ValueError, match="版本"):
            adapter.save_card(
                "过期修改", "", [{"target_type": "feature", "target_id": "device.home"}], {},
                scenario_id=created["scenarioId"], expected_version=1,
            )
        assert adapter.set_card_enabled(created["scenarioId"], 2, False) == 3
        assert adapter.set_card_enabled(created["scenarioId"], 3, True) == 4
        with pytest.raises(ValueError, match="明确确认"):
            adapter.delete_card(created["scenarioId"], 4, user_confirmed=False)
        adapter.close()
        reopened = LocalStore(store.database_path)
        try:
            row = reopened.scenario_card(created["scenarioId"])
            assert row is not None and row["version"] == 4 and row["enabled"] == 1
            assert json.loads(row["conditions_json"]) == {"power_state": "plugged_in"}
            assert row["items"][0]["target_id"] == "coordination.center"
            reopened.delete_scenario_card(created["scenarioId"], 4, user_confirmed=True)
            assert reopened.scenario_card(created["scenarioId"]) is None
        finally:
            reopened.close()
    finally:
        automation.release_worker_after_shutdown()
        store.close()


def test_evidence_missing_is_unknown_and_fresh_match_is_navigation_only(tmp_path):
    from domain.scenario_insight_lab import ScenarioInsightLabAdapter

    store, core, workflows, automation, data_dir = _services(tmp_path)
    adapter = ScenarioInsightLabAdapter(
        core, data_dir=data_dir, persistent_session=True,
        workflow_service=workflows, automation_service=automation,
        now=lambda: NOW,
    )
    try:
        card = adapter.save_card(
            "供电状态检查", "只读建议", [{"target_type": "feature", "target_id": "device.home"}],
            {"power_state": "plugged_in"},
        )
        missing = adapter.refresh()
        assert next(item for item in missing["recommendations"]
                    if item["scenarioId"] == card["scenarioId"])["state"] == "unknown"
        _sample(store)
        before = {
            "tasks": store.connection.execute("SELECT COUNT(*) FROM tasks").fetchone()[0],
            "workspace_runs": store.connection.execute("SELECT COUNT(*) FROM workspace_runs").fetchone()[0],
            "workflow_runs": store.connection.execute("SELECT COUNT(*) FROM workflow_runs").fetchone()[0],
        }
        fresh = adapter.refresh()
        recommendation = next(item for item in fresh["recommendations"]
                              if item["scenarioId"] == card["scenarioId"])
        assert recommendation["state"] == "recommended"
        route = adapter.resolve_scenario_route(card["scenarioId"], 0)
        assert route["allowed"] and route["route"] == "device"
        after = {
            "tasks": store.connection.execute("SELECT COUNT(*) FROM tasks").fetchone()[0],
            "workspace_runs": store.connection.execute("SELECT COUNT(*) FROM workspace_runs").fetchone()[0],
            "workflow_runs": store.connection.execute("SELECT COUNT(*) FROM workflow_runs").fetchone()[0],
        }
        assert after == before
    finally:
        adapter.close()
        automation.release_worker_after_shutdown()
        store.close()


def test_proactive_controls_and_dispositions_are_persisted_and_do_not_resolve_source(tmp_path):
    from domain.scenario_insight_lab import ScenarioInsightLabAdapter

    store, core, workflows, automation, data_dir = _services(tmp_path)
    adapter = ScenarioInsightLabAdapter(
        core, data_dir=data_dir, persistent_session=True,
        workflow_service=workflows, automation_service=automation,
        now=lambda: NOW,
    )
    try:
        card = adapter.save_card(
            "本地建议", "只进入功能页面", [{"target_type": "feature", "target_id": "device.home"}],
            {"power_state": "plugged_in"},
        )
        assert adapter.set_proactive_enabled(card["scenarioId"], True)
        adapter.set_global_controls(paused=False, do_not_disturb=False)
        _sample(store)
        snapshot = adapter.refresh()
        scenario_candidates = [item for item in snapshot["candidates"]
                               if item["sourceKind"] == "scenario"]
        assert scenario_candidates
        candidate = scenario_candidates[0]
        result = adapter.set_disposition(candidate["signature"], "ignored")
        assert result["status"] == "状态来自本地规则与现有服务；没有自动执行。"
        persisted = store.scenario_advice_state(card["scenarioId"])
        assert persisted["ignored_signature"] == persisted["evidence_signature"]
        assert not any(item["signature"] == candidate["signature"]
                       for item in adapter.snapshot()["candidates"])
        assert next(item for item in adapter.snapshot()["recommendations"]
                    if item["scenarioId"] == card["scenarioId"])["state"] == "recommended"
        assert store.scenario_card(card["scenarioId"])["enabled"] == 1
        assert store.connection.execute("SELECT COUNT(*) FROM tasks").fetchone()[0] == 0
        assert adapter.set_subscription("workflow", True)["workflow_attention"] is True
        assert adapter.set_subscription("automation", True)["automation_attention"] is True
        adapter.close()
        preferences, error = adapter.coordination.preferences.load()
        assert error is None and preferences.workflow_attention and preferences.automation_attention
    finally:
        automation.release_worker_after_shutdown()
        store.close()


def test_local_insight_matches_independent_sqlite_facts_and_is_bounded(tmp_path):
    from domain.scenario_insight_lab import ScenarioInsightLabAdapter

    store, core, workflows, automation, data_dir = _services(tmp_path)
    adapter = ScenarioInsightLabAdapter(
        core, data_dir=data_dir, persistent_session=True,
        workflow_service=workflows, automation_service=automation, now=lambda: NOW,
    )
    try:
        _sample(store)
        before = store.connection.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]
        payload = adapter.insights()
        assert payload["brief"]["state"] in {"available", "partial", "unknown", "empty"}
        assert isinstance(payload["brief"]["items"], list)
        assert len(payload["brief"]["items"]) <= 5
        independent = LocalInsightService(store.database_path, MonitorConfig(), now=lambda: NOW).today_brief()
        assert payload["brief"]["state"] == independent.state
        assert [item["itemId"] for item in payload["brief"]["items"]] == [
            item.item_id for item in independent.items
        ]
        explanation = adapter.explain_device()
        expected_explanation = LocalInsightService(store.database_path, MonitorConfig(), now=lambda: NOW).explain_device()
        assert explanation["state"] == expected_explanation.state == "no_current_candidate"
        assert "Synthetic CPU" not in json.dumps(payload, ensure_ascii=False)
        assert store.connection.execute("SELECT COUNT(*) FROM tasks").fetchone()[0] == before
    finally:
        adapter.close()
        automation.release_worker_after_shutdown()
        store.close()


def test_main_wires_services_only_for_persistent_session_and_page_has_live_controls(tmp_path):
    root = Path(__file__).resolve().parents[1]
    main = (root / "main.py").read_text(encoding="utf-8")
    page = (root / "qml" / "pages" / "CoordinationPage.qml").read_text(encoding="utf-8")
    catalog = (root / "qml" / "pages" / "FeatureCatalog.js").read_text(encoding="utf-8")
    assert "if options.dev_app_workspace_persistent:" in main
    assert "ScenarioInsightLabAdapter" in main and "scenarioInsight" in main
    assert "scenarioInsight.refresh()" in page
    assert "saveScenarioCard" in page and "resolveScenarioRoute" in page
    assert "scenarioAdvice" not in main
    assert "parent.modelData.enabled" not in page
    assert "parent.modelData.proactiveEnabled" not in page
    assert "parent.parent.modelData" not in page
    assert "scenarioCardDelegate.modelData.enabled" in page
    assert "scenarioCardDelegate.modelData.scenarioId" in page
    assert "任务事实服务未接入" not in catalog
    assert "摘要追溯至本地事实；来源缺失、过期或未知时明确标示。" in catalog
    assert "事件回调按订阅与节流合同处理" in catalog
    assert "主动协调服务尚未接入" not in catalog
    assert "情境建议目录" in catalog and "目录数据未接入" not in catalog

    assert os.environ.get("QT_QPA_PLATFORM") == "offscreen"
    assert os.environ.get("QT_QUICK_BACKEND") == "software"
    import time
    from unittest.mock import patch
    from PySide6.QtCore import QMetaObject, QObject, QPointF, QUrl
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlApplicationEngine, QQmlComponent
    from PySide6.QtQuickControls2 import QQuickStyle
    from PySide6.QtTest import QTest
    from command_nav_bridge import CommandNavigationBridge
    from domain.file_rename_preview import FileRenamePreviewAdapter
    from domain.file_search import FileSearchAdapter
    from domain.scenario_insight_lab import ScenarioInsightLabAdapter
    from file_rename_preview_bridge import FileRenamePreviewBridge
    from file_search_bridge import FileSearchBridge
    from file_task_history_bridge import FileTaskHistoryBridge
    from plan_preview_bridge import PlanPreviewBridge
    from scenario_insight_bridge import ScenarioInsightBridge
    from shell_bridge import ShellBridge
    from workspace_core_bridge import create_isolated_bridge
    from workspace_history_bridge import WorkspaceHistoryBridge

    QQuickStyle.setStyle("Basic")
    app = QGuiApplication.instance() or QGuiApplication([])
    store, core, workflows, automation, data_dir = _services(tmp_path)
    adapter = ScenarioInsightLabAdapter(
        core, data_dir=data_dir, persistent_session=True,
        workflow_service=workflows, automation_service=automation,
        now=lambda: NOW,
    )
    engine = QQmlApplicationEngine()
    bridge = ScenarioInsightBridge(adapter, parent=engine)
    window = None
    popup = None
    app_engine = None
    app_window = None
    file_core = None
    file_search = None
    rename_adapter = None
    search_bridge = None
    rename_bridge = None
    unrelated_rename_bridge = None
    engine.rootContext().setContextProperty("scenarioInsight", bridge)
    engine.addImportPath(str(root / "qml"))
    component = QQmlComponent(engine)
    source = '''
import QtQuick
import QtQuick.Controls
ApplicationWindow {
    visible: true
    width: 1366
    height: 768
    Loader {
        anchors.fill: parent
        source: "pages/CoordinationPage.qml"
    }
}
'''
    component.setData(
        source.encode("utf-8"),
        QUrl.fromLocalFile(str(root / "qml" / "TestHarness.qml")),
    )
    try:
        window = component.create()
        assert window is not None, (
            "真实候选 CoordinationPage.qml 必须可加载；"
            f"QML errors: {[error.toString() for error in component.errors()]}"
        )
        app.processEvents()
        page_object = window.findChild(QObject, "coordinationInsightsPage")
        assert page_object is not None
        assert page_object.findChild(QObject, "scenarioDraftName") is not None
        assert bridge.enabled is True
        assert page_object.selectSection("scenario-editor")
        page_object.beginNewScenario()
        app.processEvents()
        selector = page_object.findChild(QObject, "scenarioTargetSelector")
        assert selector is not None and bool(selector.property("enabled"))
        popup = window.findChild(QObject, "scenarioTargetPopup")
        assert popup is not None
        scroll = page_object.findChild(QObject, "coordinationPageScroll")
        flick = scroll.property("contentItem") if scroll is not None else None
        assert flick is not None

        def open_and_check_popup(width: int, height: int, *, scroll_y: float | None = None,
                                 require_attached: bool = True):
            if bool(popup.property("visible")):
                popup.close()
                app.processEvents()
            window.resize(width, height)
            app.processEvents()
            QTest.qWait(25)
            if scroll_y is not None:
                flick.setProperty("contentY", float(scroll_y))
                app.processEvents()
                QTest.qWait(20)
            assert QMetaObject.invokeMethod(popup, "open")
            app.processEvents()
            app.processEvents()
            QTest.qWait(40)
            assert bool(popup.property("visible")) is True
            popup_parent = popup.property("parent")
            assert popup_parent is not None
            host_w = float(popup_parent.property("width"))
            host_h = float(popup_parent.property("height"))
            px = float(popup.property("x"))
            py = float(popup.property("y"))
            pw = float(popup.property("width"))
            ph = float(popup.property("height"))
            assert px >= 8 - 0.5 and px + pw <= host_w - 8 + 0.5, (
                f"popup horizontal overflow at {width}x{height}: x={px}, width={pw}, hostWidth={host_w}"
            )
            assert py >= 8 - 0.5 and py + ph <= host_h - 8 + 0.5, (
                f"popup vertical overflow at {width}x{height}: y={py}, height={ph}, hostHeight={host_h}"
            )
            target_top = selector.mapToItem(popup_parent, QPointF(0, 0)).y()
            target_bottom = selector.mapToItem(popup_parent, QPointF(0, selector.height())).y()
            if require_attached:
                assert min(abs(py - target_bottom), abs((py + ph) - target_top)) <= 3, (
                    f"scenario target popup is detached at {width}x{height}: "
                    f"popup=({py},{py + ph}), selector=({target_top},{target_bottom})"
                )
            return px, py, pw, ph

        # 1366x768 & 900x650: content-driven height (>160, <=320) and bounds
        _px1, _py1, _pw1, ph_1366 = open_and_check_popup(1366, 768, scroll_y=0.0)
        assert 160 < ph_1366 <= 320, f"expected content-driven height in (160, 320], got {ph_1366}"
        _px2, _py2, _pw2, ph_900 = open_and_check_popup(900, 650, scroll_y=0.0)
        assert 160 < ph_900 <= 320, f"expected content-driven height in (160, 320], got {ph_900}"

        # Scroll while open dismisses stale popup; re-open at scrolled position stays attached & bounded
        flick.setProperty("contentY", 120.0)
        app.processEvents()
        QTest.qWait(25)
        assert bool(popup.property("visible")) is False, "scrolling must dismiss open overlay popup"
        open_and_check_popup(900, 650, scroll_y=120.0)

        # Window resize while open dismisses stale popup; re-open at new size stays attached & bounded
        window.resize(1366, 768)
        app.processEvents()
        QTest.qWait(25)
        assert bool(popup.property("visible")) is False, "resizing window must dismiss open overlay popup"
        open_and_check_popup(1366, 768, scroll_y=0.0)

        # Edge positions: compact height & selector scrolled past top edge remain clamped inside host
        open_and_check_popup(900, 520, scroll_y=0.0)
        open_and_check_popup(900, 520, scroll_y=600.0, require_attached=False)
        popup.close()
        app.processEvents()

        # Real composed navigation guards: real ScenarioInsightBridge + real isolated FileRenamePreviewAdapter + App.qml dialog
        file_core = create_isolated_bridge(REPOSITORY_ROOT, include_file_fixture=True)
        file_search = FileSearchAdapter(
            file_core.tasks, file_core.tasks.store,
            isolated_root=file_core.isolated_root,
            database_path=file_core.isolated_database_path,
        )
        rename_adapter = FileRenamePreviewAdapter(
            file_core.tasks, file_core.tasks.store, file_search,
            isolated_root=file_core.isolated_root,
        )
        shell = ShellBridge("isolated_persistent_app_workspace")
        shell.add_navigation_guard(
            lambda: not (shell.currentPage == "coordination" and bridge.dirty)
        )
        search_bridge = FileSearchBridge(file_search, shell)
        rename_bridge = FileRenamePreviewBridge(rename_adapter, search_bridge, shell)
        blocked = []
        shell.navigationBlocked.connect(lambda source, target: blocked.append((source, target)))

        app_engine = QQmlApplicationEngine()
        app_qml_errors = []
        app_engine.warnings.connect(
            lambda errors: app_qml_errors.extend(error.toString() for error in errors)
        )
        command_nav = CommandNavigationBridge(workspace_core=file_core, shell=shell)
        plan_preview = PlanPreviewBridge()
        workspace_history = WorkspaceHistoryBridge()
        file_history = FileTaskHistoryBridge(None)
        app_engine._retained_context_objects = (
            shell, file_core, command_nav, plan_preview, workspace_history,
            bridge, search_bridge, rename_bridge, file_history,
        )
        ctx = app_engine.rootContext()
        ctx.setContextProperty("shell", shell)
        ctx.setContextProperty("workspaceCore", file_core)
        ctx.setContextProperty("commandNav", command_nav)
        ctx.setContextProperty("planPreview", plan_preview)
        ctx.setContextProperty("workspaceHistory", workspace_history)
        ctx.setContextProperty("scenarioInsight", bridge)
        ctx.setContextProperty("fileSearch", search_bridge)
        ctx.setContextProperty("fileRenamePreview", rename_bridge)
        ctx.setContextProperty("fileTaskHistory", file_history)
        app_engine.addImportPath(str(root / "qml"))
        app_engine.load(QUrl.fromLocalFile(str(root / "qml" / "App.qml")))
        assert app_engine.rootObjects(), (
            "App.qml must load for navigation guard dialog verification: "
            + " | ".join(app_qml_errors)
        )
        app_window = app_engine.rootObjects()[0]
        app_window.show()
        app.processEvents()
        QTest.qWait(30)

        # 1) Scenario dirty blocks leaving coordination & opens real App.qml dialog
        assert shell.navigate("coordination") is True
        app.processEvents()
        bridge.setDraftDirty(True)
        assert shell.navigate("home") is False
        assert shell.currentPage == "coordination"
        assert blocked[-1] == ("coordination", "home")
        app.processEvents()
        QTest.qWait(25)
        dialog = app_window.findChild(QObject, "coordinationDraftNavigationDialog")
        assert dialog is not None and bool(dialog.property("visible")) is True
        continue_btn = app_window.findChild(QObject, "continueScenarioEditing")
        assert continue_btn is not None
        assert QMetaObject.invokeMethod(continue_btn, "click")
        app.processEvents()
        assert bool(dialog.property("visible")) is False
        assert shell.currentPage == "coordination" and bridge.dirty is True

        # Confirm discard in dialog completes legal navigation to home
        assert shell.navigate("home") is False
        app.processEvents()
        QTest.qWait(25)
        assert bool(dialog.property("visible")) is True
        discard_btn = app_window.findChild(QObject, "discardScenarioDraftAndContinue")
        assert discard_btn is not None
        assert QMetaObject.invokeMethod(discard_btn, "click")
        app.processEvents()
        QTest.qWait(35)
        assert bridge.dirty is False
        assert shell.currentPage == "home"

        # 2) File page blocking state blocks leaving files & keeps UNKNOWN/unresolved safety intact
        rename_dir = next(
            row for row in file_search._directories
            if Path(row.canonical_path).name == "rename-preview"
        )
        assert file_search.select_directory(rename_dir.selection_index)
        assert file_search.start_search()
        deadline = time.monotonic() + 10
        while file_search.busy and time.monotonic() < deadline:
            file_search.poll()
            time.sleep(0.005)
        file_search.poll()
        assert not file_search.busy
        alpha_key = next(
            row["selection_key"] for row in file_search.results if row["name"] == "alpha.txt"
        )
        assert file_search.toggle_result_selection(alpha_key, True)
        assert shell.navigate("files") is True
        assert rename_adapter.generate_preview() is True
        assert rename_bridge.hasCurrentPlan is True

        unrelated_shell = ShellBridge("isolated_persistent_app_workspace")
        unrelated_rename_bridge = FileRenamePreviewBridge(rename_adapter, search_bridge, unrelated_shell)
        with patch.object(file_core.tasks, "cancel_file_plan", return_value=None):
            # 3) Unrelated page (home -> settings) must NOT be blocked by file guard
            assert unrelated_shell.currentPage == "home"
            assert unrelated_shell.navigate("settings") is True
            assert unrelated_shell.currentPage == "settings"
            # 2b) Leaving files page MUST be blocked when cancellation cannot be verified
            assert shell.navigate("home") is False
            assert shell.currentPage == "files"
            assert blocked[-1] == ("files", "home")
            assert rename_bridge.lifecycle == "unknown"
            assert rename_adapter.has_unresolved_plan is True

        # 4) Legal navigation on files cancels preview cleanly and transitions to home
        assert shell.navigate("home") is True
        assert shell.currentPage == "home"
        assert rename_bridge.lifecycle == "cancelled"
        assert rename_bridge.cancellationVerified is True
    finally:
        if popup is not None and bool(popup.property("visible")):
            popup.close()
        if window is not None:
            window.close()
        if app_window is not None:
            app_window.close()
        if unrelated_rename_bridge is not None:
            unrelated_rename_bridge.shutdown()
        if rename_bridge is not None:
            rename_bridge.shutdown()
        if search_bridge is not None:
            search_bridge.shutdown()
        if rename_adapter is not None:
            rename_adapter.close()
        if file_search is not None:
            file_search.close()
        if file_core is not None:
            file_core.close()
        if app_engine is not None:
            app_engine.deleteLater()
        engine.deleteLater()
        adapter.close()
        automation.release_worker_after_shutdown()
        store.close()
        app.processEvents()


def test_unified_task_history_is_read_only_redacted_and_flags_inconsistent_rows(tmp_path):
    from PySide6.QtCore import QObject, QUrl
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlComponent, QQmlEngine
    from domain.scenario_insight_lab import ScenarioInsightLabAdapter
    from scenario_insight_bridge import ScenarioInsightBridge

    store, core, workflows, automation, data_dir = _services(tmp_path)
    adapter = ScenarioInsightLabAdapter(
        core, data_dir=data_dir, persistent_session=True,
        workflow_service=workflows, automation_service=automation, now=lambda: NOW,
    )
    app = QGuiApplication.instance() or QGuiApplication(["task-history-offscreen"])
    engine = QQmlEngine()
    page = None
    try:
        task_id = str(uuid.uuid4())
        workflow_task_id = str(uuid.uuid4())
        private_body = "SYNTHETIC PRIVATE BODY MUST NOT APPEAR"
        private_path = r"C:\Users\16084\Documents\synthetic-secret.txt"
        store.create_task(task_id, "file.search", origin="user")
        store.transition_task(
            task_id, "failed", event_name="synthetic_task_failed",
            failure_reason=private_path,
            result={"private_body": private_body, "source_path": private_path},
            details={"private_body": private_body, "source_path": private_path},
        )
        store.create_task(workflow_task_id, "workflow.engine", origin="user")

        # Seed the same V1 workflow/approval tables with a synthetic pending
        # checkpoint. The history reader must count it without consuming or
        # expiring the approval.
        workspace_service = WorkspaceService(core.tasks)
        workspace_id = workspace_service.create_workspace("合成审批目标", "只用于历史汇总", [])
        workspace_service.set_workspace_enabled(workspace_id, True)
        definition = {"on_failure": "stop", "steps": [
            {"id": "check", "type": "workspace_check", "workspace_id": workspace_id},
            {"id": "approve", "type": "approval", "workspace_id": workspace_id, "prompt": "合成审批"},
            {"id": "launch", "type": "workspace_launch", "workspace_id": workspace_id},
        ]}
        workflow_id = workflows.create_workflow("合成待审批工作流", "只用于只读历史汇总", definition)
        approval_run_id = str(uuid.uuid4())
        created = NOW.isoformat(timespec="microseconds")
        expires = (NOW.replace(minute=30)).isoformat(timespec="microseconds")
        store.connection.execute(
            """INSERT INTO workflow_runs
               (run_id, workflow_id, workflow_name, workflow_version, definition_json,
                source_kind, source_id, state, created_at_utc)
               VALUES (?, ?, ?, 1, ?, 'manual', ?, 'awaiting_approval', ?)""",
            (approval_run_id, workflow_id, "合成待审批工作流", json.dumps(definition), approval_run_id, created),
        )
        store.connection.execute(
            """INSERT INTO workflow_run_steps
               (run_id, step_id, step_order, workflow_version, step_type, step_json, state)
               VALUES (?, 'approve', 1, 1, 'approval', ?, 'awaiting_approval')""",
            (approval_run_id, json.dumps(definition["steps"][1])),
        )
        store.connection.execute(
            """INSERT INTO workflow_approvals
               (approval_id, run_id, step_id, workflow_version, plan_version, target_json,
                required_permissions_json, status, requested_at_utc, expires_at_utc)
               VALUES (?, ?, 'approve', 1, 'synthetic-plan-v1', '{}', '[]', 'pending', ?, ?)""",
            (str(uuid.uuid4()), approval_run_id, created, expires),
        )
        before_read = int(store.connection.total_changes)
        assert adapter.refresh_task_history()
        assert int(store.connection.total_changes) == before_read
        entry = next(row for row in adapter.task_history if row["skill"] == "文件搜索")
        assert entry["status"] == "失败记录"
        assert entry["verification"] == "verified"
        assert task_id not in repr(entry)
        assert private_body not in repr(entry)
        assert private_path not in repr(entry)
        assert adapter.task_history_approval_summary["pending"] == 1
        assert adapter.task_history_approval_summary["activePending"] == 1
        assert adapter.set_task_history_filters(skill="工作流", status="等待处理")
        assert len(adapter.task_history) == 1
        assert adapter.task_history[0]["selectionKey"] != entry["selectionKey"]
        assert not adapter.set_task_history_filters(skill="任意模块")
        assert adapter.task_history_filter_type == "工作流"
        assert adapter.set_task_history_filters(skill="全部类型", status="全部状态")
        assert adapter.select_task_history_item(entry["selectionKey"])
        detail = adapter.selected_task
        assert detail["events"][-1]["event"] == "synthetic_task_failed"
        assert task_id not in repr(detail)
        assert private_body not in repr(detail)
        assert private_path not in repr(detail)
        assert int(store.connection.total_changes) == before_read

        # Corrupt only the synthetic task row to prove status disagreement is surfaced.
        store.connection.execute("UPDATE tasks SET status = 'running' WHERE task_id = ?", (task_id,))
        assert adapter.refresh_task_history()
        inconsistent = next(row for row in adapter.task_history if row["selectionKey"] == entry["selectionKey"])
        assert inconsistent["status"] == "需核查"
        assert inconsistent["verification"] == "needs_review"

        root = APP_ROOT / "qml" / "pages" / "CoordinationPage.qml"
        bridge = ScenarioInsightBridge(adapter)
        engine.rootContext().setContextProperty("scenarioInsight", bridge)
        component = QQmlComponent(engine, QUrl.fromLocalFile(str(root)))
        page = component.create(engine.rootContext())
        assert page is not None, "CoordinationPage failed to load: " + " | ".join(
            error.toString() for error in component.errors()
        )
        page.setProperty("selectedSection", "task-history")
        app.processEvents()
        assert page.findChild(QObject, "coordinationTaskHistorySection") is not None
        assert page.findChild(QObject, "coordinationRefreshTaskHistory") is not None
        assert page.findChild(QObject, "coordinationTaskHistoryStatus") is not None
        assert page.findChild(QObject, "coordinationTaskHistoryTypeFilter") is not None
        assert page.findChild(QObject, "coordinationTaskHistoryStatusFilter") is not None
        assert page.findChild(QObject, "coordinationTaskApprovalSummary") is not None
    finally:
        if page is not None:
            page.deleteLater()
        engine.deleteLater()
        adapter.close()
        automation.release_worker_after_shutdown()
        store.close()
        app.processEvents()


def test_scenario_editor_saves_multiple_fixed_conditions_and_restores_them(tmp_path):
    from PySide6.QtCore import QObject, QCoreApplication, QUrl, Signal
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlComponent, QQmlEngine
    from PySide6.QtQuickControls2 import QQuickStyle
    from domain.scenario_insight_lab import ScenarioInsightLabAdapter
    from scenario_insight_bridge import ScenarioInsightBridge

    QQuickStyle.setStyle("Basic")
    app = QGuiApplication.instance() or QGuiApplication(["scenario-multiple-conditions-offscreen"])
    store, core, workflows, automation, data_dir = _services(tmp_path)
    adapter = ScenarioInsightLabAdapter(
        core, data_dir=data_dir, persistent_session=True,
        workflow_service=workflows, automation_service=automation, now=lambda: NOW,
    )
    bridge = ScenarioInsightBridge(adapter)
    class _EventSource(QObject):
        changed = Signal()

    event_sources = (_EventSource(), _EventSource(), _EventSource())
    bridge.bind_event_sources(*event_sources)
    assert len(bridge._event_sources) == 3
    main_source = (APP_ROOT / "main.py").read_text(encoding="utf-8")
    assert "scenario_insight.bind_event_sources(automation_rules, workflow_center, device_monitor)" in main_source
    for event_source in event_sources:
        event_source.changed.emit()
    assert bridge._event_refresh_timer.isSingleShot()
    assert bridge._event_refresh_timer.isActive()
    first_remaining = bridge._event_refresh_timer.remainingTime()
    assert first_remaining > 0
    for event_source in event_sources:
        event_source.changed.emit()
    assert bridge._event_refresh_timer.isActive()
    assert bridge._event_refresh_timer.remainingTime() <= first_remaining
    bridge._event_refresh_timer.stop()
    bridge._refresh_after_business_event()
    assert bridge.snapshot["readable"] is True
    assert bridge._last_event_refresh_at is not None
    for event_source in event_sources:
        event_source.changed.emit()
    assert bridge._event_refresh_timer.isActive()
    assert bridge._event_refresh_timer.remainingTime() >= 4500
    bridge.shutdown()
    assert not bridge._event_refresh_timer.isActive()
    for event_source in event_sources:
        event_source.changed.emit()
    assert not bridge._event_refresh_timer.isActive()

    # The shut-down bridge must remain a hard business-operation boundary.
    closed_bridge = bridge
    closed_adapter = adapter
    before_closed_write = store.connection.total_changes
    closed_result = closed_bridge.saveScenarioCard(
        "关闭 Bridge 不可写", "安全反例", [], {}, "", 0,
    )
    assert closed_result["ok"] is False
    assert store.connection.total_changes == before_closed_write

    # QML editing below uses a separate, active bridge over the same isolated
    # synthetic services; it no longer reuses the object whose lifecycle test
    # intentionally shut down its business surface.
    adapter = ScenarioInsightLabAdapter(
        core, data_dir=data_dir, persistent_session=True,
        workflow_service=workflows, automation_service=automation, now=lambda:NOW,
    )
    bridge = ScenarioInsightBridge(adapter)
    bridge.bind_event_sources(*event_sources)
    assert bridge.enabled
    engine = QQmlEngine()
    qml_warnings = []
    engine.warnings.connect(lambda errors: qml_warnings.extend(error.toString() for error in errors))
    engine.rootContext().setContextProperty("scenarioInsight", bridge)
    engine.addImportPath(str(APP_ROOT / "qml"))
    source = '''
import QtQuick
import QtQuick.Controls
import "pages"
Window {
    visible: true
    width: 900
    height: 650
    CoordinationPage { anchors.fill: parent }
}
'''
    component = QQmlComponent(engine)
    component.setData(source.encode("utf-8"), QUrl.fromLocalFile(str(APP_ROOT / "qml" / "ScenarioConditionsTest.qml")))
    window = component.create(engine.rootContext())
    assert window is not None, "CoordinationPage failed to load: " + " | ".join(
        error.toString() for error in component.errors()
    )
    try:
        def find_qml_item(object_name):
            matches = window.findChildren(QObject, object_name)
            stack = [window.contentItem()]
            while stack:
                item = stack.pop()
                if str(item.objectName()) == object_name and item not in matches:
                    matches.append(item)
                stack.extend(item.childItems())
            if not matches:
                return None
            visible = [item for item in matches if bool(item.property("visible"))]
            return visible[0] if visible else matches[0]

        page = window.findChild(QObject, "coordinationInsightsPage")
        assert page is not None
        window.show()
        QCoreApplication.processEvents()
        page.setProperty("selectedSection", "scenario-editor")
        page.beginNewScenario()
        QCoreApplication.processEvents()
        first_type = find_qml_item("scenarioConditionType")
        first_value = find_qml_item("scenarioConditionValue")
        add_condition = find_qml_item("addScenarioCondition")
        if first_type is None or first_value is None or add_condition is None:
            names = [str(item.objectName()) for item in window.findChildren(QObject)
                     if str(item.objectName()).startswith("scenarioCondition")
                     or str(item.objectName()) == "addScenarioCondition"]
            assert False, (
                f"condition editor controls missing after section open: "
                f"section={page.property('selectedSection')}, names={names}, warnings={qml_warnings}"
            )
        first_type.setProperty("currentIndex", 1)
        QCoreApplication.processEvents()
        first_value = find_qml_item("scenarioConditionValue")
        assert first_value is not None and bool(first_value.property("enabled"))
        first_value.setProperty("currentIndex", 1)
        QCoreApplication.processEvents()
        assert add_condition.property("enabled") is True
        add_condition.click()
        QCoreApplication.processEvents()
        second_type = find_qml_item("scenarioConditionType_1")
        assert second_type is not None
        second_type.setProperty("currentIndex", 0)
        QCoreApplication.processEvents()
        second_value = find_qml_item("scenarioConditionValue_1")
        assert second_value is not None and bool(second_value.property("enabled"))
        second_value.setProperty("currentIndex", 1)
        QCoreApplication.processEvents()
        expected = {"power_state": "unplugged", "device_state": "severe"}
        assert page.conditionsForSave().toVariant() == expected
        page.setProperty("scenarioName", "合成多条件场景")
        page.setProperty("draftItems", [{"target_type": "feature", "target_id": "device.profile"}])
        page.syncDraftDirty()
        assert bridge.dirty is True
        page.saveScenario()
        QCoreApplication.processEvents()
        cards = adapter.cards()
        assert len(cards) == 1
        assert cards[0]["name"] == "合成多条件场景"
        assert cards[0]["conditions"] == expected
        page.editScenario(cards[0])
        QCoreApplication.processEvents()
        QCoreApplication.processEvents()
        assert page.conditionsForSave().toVariant() == expected
        assert bridge.dirty is False
        assert json.loads(store.scenario_card(cards[0]["scenarioId"])["conditions_json"]) == expected
        assert bridge.refresh()
        recommendation = next(
            row for row in bridge.recommendations
            if row["scenarioId"] == cards[0]["scenarioId"]
        )
        assert set(recommendation["explanation"]) == {
            "conclusion", "basis", "timeliness", "limitations", "safeNextStep",
        }
        assert all(recommendation["explanation"].values())

        # A scenario target is prepared and previewed before any navigation,
        # then re-read by the bridge again when the user explicitly confirms.
        _sample(store)
        route_card = adapter.save_card(
            "合成入口预览", "只读导航建议",
            [{"target_type": "feature", "target_id": "device.home"}],
            {"power_state": "plugged_in"},
        )
        assert bridge.refresh()
        page.setProperty("selectedSection", "scenarios")
        QCoreApplication.processEvents()
        route_button = find_qml_item(
            f"scenarioTargetPreview_{route_card['scenarioId']}_0"
        )
        assert route_button is not None and bool(route_button.property("enabled"))
        explanation_item = find_qml_item(
            f"scenarioFivePartExplanation_{route_card['scenarioId']}"
        )
        assert explanation_item is not None and bool(explanation_item.property("visible"))
        explanation_text = str(explanation_item.property("text"))
        for heading in ("结论：", "依据：", "时效：", "限制：", "安全下一步："):
            assert heading in explanation_text
        navigation = []
        page.navigateTarget.connect(
            lambda route, target_id, target_type, run_id, section:
                navigation.append((route, target_id, target_type, run_id, section))
        )
        before_preview = store.connection.total_changes
        route_button.click()
        QCoreApplication.processEvents()
        dialog = find_qml_item("scenarioTargetPreview")
        cancel_preview = find_qml_item("scenarioTargetPreviewCancel")
        confirm_preview = find_qml_item("scenarioTargetPreviewConfirm")
        assert dialog is not None and bool(dialog.property("visible"))
        assert cancel_preview is not None and confirm_preview is not None
        assert store.connection.total_changes == before_preview
        cancel_preview.click()
        QCoreApplication.processEvents()
        assert not bool(dialog.property("visible"))
        assert navigation == []
        assert store.connection.total_changes == before_preview
        route_button.click()
        QCoreApplication.processEvents()
        assert bool(dialog.property("visible"))
        confirm_preview.click()
        QCoreApplication.processEvents()
        assert navigation == [("device", "device.home", "feature", "", "")]
        assert store.connection.total_changes == before_preview

        # Today's brief routes are resolved from a fresh V1 brief read and
        # navigate to a fixed read-only section without changing business data.
        store.create_health_case(
            "合成健康观察", "synthetic", evidence_source="fixture", created_at=NOW,
        )
        assert bridge.refresh()
        stale = adapter.resolve_brief_route("no-such-brief-item")
        assert stale["allowed"] is False
        page.setProperty("selectedSection", "insights")
        QCoreApplication.processEvents()
        brief_button = find_qml_item("todayBriefEntry_health_cases")
        assert brief_button is not None and bool(brief_button.property("enabled"))
        before_brief_navigation = store.connection.total_changes
        brief_button.click()
        QCoreApplication.processEvents()
        assert navigation[-1] == ("device", "", "brief", "", "health")
        assert store.connection.total_changes == before_brief_navigation
    finally:
        window.close()
        QCoreApplication.processEvents()
        engine.deleteLater()
        bridge.shutdown()
        adapter.close()
        closed_adapter.close()
        automation.release_worker_after_shutdown()
        store.close()
