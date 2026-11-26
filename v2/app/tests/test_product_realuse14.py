from __future__ import annotations

import json
from datetime import datetime, timezone
import os
from pathlib import Path
import sys
from types import SimpleNamespace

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
    assert "V1 本地设备说明与今日摘要" in catalog and "主动协调服务尚未接入" not in catalog
    assert "情境建议目录" in catalog and "目录数据未接入" not in catalog

    assert os.environ.get("QT_QPA_PLATFORM") == "offscreen"
    assert os.environ.get("QT_QUICK_BACKEND") == "software"
    from PySide6.QtCore import QMetaObject, QObject, QPointF, QUrl
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlApplicationEngine, QQmlComponent
    from PySide6.QtQuick import QQuickWindow
    from PySide6.QtQuickControls2 import QQuickStyle
    from PySide6.QtTest import QTest
    from scenario_insight_bridge import ScenarioInsightBridge
    from domain.scenario_insight_lab import ScenarioInsightLabAdapter
    from file_rename_preview_bridge import FileRenamePreviewBridge
    from shell_bridge import ShellBridge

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
    engine.rootContext().setContextProperty("scenarioInsight", bridge)
    engine.addImportPath(str(root / "qml"))
    page_path = root / "qml" / "pages" / "CoordinationPage.qml"
    component = QQmlComponent(engine)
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
        assert QMetaObject.invokeMethod(popup, "open")
        app.processEvents()
        app.processEvents()
        QTest.qWait(40)
        popup_parent = popup.property("parent")
        assert popup_parent is not None
        target_top = selector.mapToItem(popup_parent, QPointF(0, 0)).y()
        target_bottom = selector.mapToItem(
            popup_parent, QPointF(0, selector.height())
        ).y()
        popup_top = float(popup.property("y"))
        popup_bottom = popup_top + float(popup.property("height"))
        assert popup_top >= 0 and popup_bottom <= float(popup_parent.property("height")), (
            f"popup must stay within its host: y={popup_top}, height={popup.property('height')}, "
            f"hostHeight={popup_parent.property('height')}"
        )
        assert min(abs(popup_top - target_bottom), abs(popup_bottom - target_top)) <= 3, (
            f"scenario target popup is detached from its selector: "
            f"popup=({popup_top},{popup_bottom}), selector=({target_top},{target_bottom})"
        )

        shell = ShellBridge("demo")
        shell.set_navigation_guard(lambda: False)
        blocked = []
        shell.navigationBlocked.connect(lambda source, target: blocked.append((source, target)))
        FileRenamePreviewBridge(None, None, shell)
        assert shell.navigate("coordination") is False
        assert shell.currentPage == "home"
        assert blocked == [("home", "coordination")]
    finally:
        if popup is not None and bool(popup.property("visible")):
            popup.close()
        if window is not None:
            window.close()
        engine.deleteLater()
        adapter.close()
        automation.release_worker_after_shutdown()
        store.close()
        app.processEvents()
