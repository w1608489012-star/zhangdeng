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
        assert app_engine.rootObjects(), "App.qml must load for navigation guard dialog verification"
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
        private_body = "SYNTHETIC PRIVATE BODY MUST NOT APPEAR"
        private_path = r"C:\Users\16084\Documents\synthetic-secret.txt"
        store.create_task(task_id, "file.search", origin="user")
        store.transition_task(
            task_id, "failed", event_name="synthetic_task_failed",
            failure_reason=private_path,
            result={"private_body": private_body, "source_path": private_path},
            details={"private_body": private_body, "source_path": private_path},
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
    finally:
        if page is not None:
            page.deleteLater()
        engine.deleteLater()
        adapter.close()
        automation.release_worker_after_shutdown()
        store.close()
        app.processEvents()


def test_scenario_editor_saves_multiple_fixed_conditions_and_restores_them(tmp_path):
    from PySide6.QtCore import QObject, QCoreApplication, QUrl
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
    finally:
        window.close()
        QCoreApplication.processEvents()
        engine.deleteLater()
        adapter.close()
        automation.release_worker_after_shutdown()
        store.close()
