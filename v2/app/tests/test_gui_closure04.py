"""GUI-04 programmatic QML contracts; strictly offscreen and synthetic."""
from __future__ import annotations

import os
from pathlib import Path
import re
import sys

import pytest
from PySide6.QtCore import QObject, QCoreApplication, QEvent, QPoint, QPointF, QUrl, Property, Slot, Qt
from PySide6.QtGui import QColor, QGuiApplication, QKeyEvent
from PySide6.QtQml import QQmlApplicationEngine, QQmlComponent
from PySide6.QtQuickControls2 import QQuickStyle
from PySide6.QtTest import QTest

APP_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = APP_ROOT.parents[1]
for candidate in (APP_ROOT, REPOSITORY_ROOT / "src"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from workflow_center_bridge import WorkflowCenterBridge
from workspace_core_bridge import _IsolatedResource


class _ClipboardProbe(QObject):
    def __init__(self):
        super().__init__()
        self.read_count = 0

    @Slot(result="QVariant")
    def readText(self):
        self.read_count += 1
        return {"success": True, "text": "synthetic clipboard text", "byte_count": 23}


class _WorkflowCloseBlocker(QObject):
    def __init__(self):
        super().__init__()
        self.blocked = True

    @Property(bool)
    def enabled(self):
        return True

    @Property(bool)
    def unresolved(self):
        return self.blocked

    @Slot(result=bool)
    def prepareClose(self):
        return not self.blocked


class _FileSearchBusyProbe(QObject):
    def __init__(self, busy=True):
        super().__init__()
        self._busy = bool(busy)

    @Property(bool)
    def busy(self):
        return self._busy

    @Property(bool)
    def hasUnresolvedDirectoryOperation(self):
        return False

    @Slot(result=bool)
    def prepareClose(self):
        return not self._busy


class _DeviceMonitorCloseProbe(QObject):
    def __init__(self, blocked=True):
        super().__init__()
        self.blocked = bool(blocked)
        self.calls = 0

    @Property(bool)
    def enabled(self):
        return True

    @Slot(result=bool)
    def prepareClose(self):
        self.calls += 1
        return not self.blocked


class _FavoriteNavigationProbe(QObject):
    def __init__(self):
        super().__init__()
        self.selected_token = ""

    @Property("QVariantList")
    def entries(self):
        return []

    @Property("QVariantList")
    def candidates(self):
        return []

    @Property(str)
    def diskStatus(self):
        return "隔离测试收藏；不改变权限。"

    @Slot(str, result="QVariantMap")
    def resolveToken(self, token):
        return {"available": token == "favorite-files", "route": "files", "kind": "route"}

    @Slot(str, result=bool)
    def selectTarget(self, token):
        self.selected_token = str(token)
        return token == "favorite-files"

    @Slot()
    def refreshTargets(self):
        return None


@pytest.fixture(scope="module")
def qapp():
    assert os.environ.get("QT_QPA_PLATFORM") == "offscreen"
    assert os.environ.get("QT_QUICK_BACKEND") == "software"
    QQuickStyle.setStyle("Basic")
    return QGuiApplication.instance() or QGuiApplication([])


def _window(qapp, component_name: str, width: int = 700, height: int = 500,
            *, skill_catalog=None, clipboard=None, workflow_center=None,
            scenario_insight=None, automation_rules=None, qml_warnings=None):
    engine = QQmlApplicationEngine()
    if qml_warnings is not None:
        engine.warnings.connect(lambda errors: qml_warnings.extend(
            error.toString() for error in errors
        ))
    context = engine.rootContext()
    if workflow_center is None:
        workflow_center = WorkflowCenterBridge(None, parent=engine)
    if scenario_insight is None:
        from scenario_insight_bridge import ScenarioInsightBridge
        scenario_insight = ScenarioInsightBridge(None, parent=engine)
    # Keep Python wrappers alive for the engine lifetime. setContextProperty
    # does not retain them; dropping the last Python reference makes QML see
    # null and abort beginNewScenario before the local draft status is set.
    # Product main() avoids this by holding the bridge in its own frame.
    engine._retained_context_objects = (
        skill_catalog, clipboard, workflow_center, scenario_insight, automation_rules,
    )
    context.setContextProperty("skillCatalog", skill_catalog)
    context.setContextProperty("clipboardReader", clipboard)
    context.setContextProperty("workflowCenter", workflow_center)
    context.setContextProperty("scenarioInsight", scenario_insight)
    if automation_rules is not None:
        context.setContextProperty("automationRules", automation_rules)
    engine.addImportPath(str(APP_ROOT / "qml"))
    source = f'''\
import QtQuick
import QtQuick.Window
import "pages"
Window {{ width: {int(width)}; height: {int(height)}; visible: true
    {component_name} {{ anchors.fill: parent }}
}}
'''
    component = QQmlComponent(engine)
    component.setData(source.encode("utf-8"), QUrl.fromLocalFile(str(APP_ROOT / "qml" / "gui-closure04-test.qml")))
    window = component.create()
    if window is None:
        errors = " | ".join(error.toString() for error in component.errors())
        engine.deleteLater()
        raise AssertionError("QML load failed: " + errors)
    QCoreApplication.processEvents()
    return engine, component, window




def _qml_list(value):
    if hasattr(value, "toVariant"):
        value = value.toVariant()
    if value is None:
        return []
    return list(value)


def _simulate_quick_text_edit(item, value: str) -> None:
    """Edit a Qt Quick text control.

    PySide6 6.8 QTest.keyClicks only accepts QWidget, not QQuickItem, so the
    test drives the same onTextEdited/onTextChanged path used by the page.
    """
    item.forceActiveFocus()
    QCoreApplication.processEvents()
    item.setProperty("text", value)
    text_edited = getattr(item, "textEdited", None)
    if text_edited is not None:
        try:
            text_edited.emit(value)
        except TypeError:
            text_edited.emit()
    QCoreApplication.processEvents()


def _type_ascii_qquick(window, item, value: str) -> None:
    """Send actual Qt key events to a focused Qt Quick text control."""
    if not value.isascii():
        raise ValueError("the deterministic key-event helper accepts ASCII only")
    # Acquire focus through the visible control first. This is important for
    # modal Popup content, whose focus scope may not be active immediately
    # after the shortcut that opened it.
    _mouse_click_item(window, item)
    item.forceActiveFocus(Qt.OtherFocusReason)
    QCoreApplication.processEvents()
    if not bool(item.property("activeFocus")):
        focus_item = window.activeFocusItem()
        raise AssertionError(
            "Qt Quick text control did not acquire keyboard focus: "
            f"name={item.objectName()!r}, visible={item.property('visible')!r}, "
            f"enabled={item.property('enabled')!r}, focus={item.property('focus')!r}, "
            f"activeFocusItem={focus_item.objectName() if focus_item else None!r}"
        )
    QTest.keyClick(window, Qt.Key_A, Qt.ControlModifier)
    for character in value:
        if "a" <= character.lower() <= "z":
            key = Qt.Key_A + ord(character.lower()) - ord("a")
            modifiers = Qt.ShiftModifier if character.isupper() else Qt.NoModifier
        elif "0" <= character <= "9":
            key = Qt.Key_0 + ord(character) - ord("0")
            modifiers = Qt.NoModifier
        elif character == "-":
            key, modifiers = Qt.Key_Minus, Qt.NoModifier
        elif character == "_":
            key, modifiers = Qt.Key_Minus, Qt.ShiftModifier
        else:
            raise ValueError(f"unsupported deterministic key character: {character!r}")
        # QTest.keyClick maps letter key codes to uppercase text on this
        # offscreen QWindow backend. Supply the intended key text in a native
        # Qt key event so lowercase/uppercase input follows the same active
        # focus delivery path without assigning the TextField property.
        QCoreApplication.sendEvent(
            window, QKeyEvent(QEvent.KeyPress, int(key), modifiers, character)
        )
        QCoreApplication.sendEvent(
            window, QKeyEvent(QEvent.KeyRelease, int(key), modifiers, character)
        )
    QCoreApplication.processEvents()
    assert str(item.property("text")) == value, "Qt 键盘事件未写入目标输入框"


def _move_palette_selection_with_keys(window, command_nav, index: int) -> None:
    """Move the visible command selection through actual Qt Up/Down events."""
    selected = int(command_nav.selectedIndex)
    if selected < 0:
        QTest.keyClick(window, Qt.Key_Down)
        QCoreApplication.processEvents()
        selected = int(command_nav.selectedIndex)
        if selected < 0:
            raise AssertionError("命令面板没有键盘可选项")
    while selected < index:
        QTest.keyClick(window, Qt.Key_Down)
        QCoreApplication.processEvents()
        selected += 1
    while selected > index:
        QTest.keyClick(window, Qt.Key_Up)
        QCoreApplication.processEvents()
        selected -= 1
    assert int(command_nav.selectedIndex) == index


def _find(root, name: str):
    matches = root.findChildren(QObject, name)
    stack = [root.contentItem() if callable(getattr(root, "contentItem", None)) else root]
    while stack:
        item = stack.pop()
        if item.objectName() == name and item not in matches:
            matches.append(item)
        children = getattr(item, "childItems", None)
        if callable(children):
            stack.extend(children())
    assert matches, f"QML item not found: {name}"
    visible = [item for item in matches if bool(item.property("visible"))]
    return visible[0] if visible else matches[0]


def _close(engine, window):
    window.close()
    QCoreApplication.processEvents()
    engine.deleteLater()
    QCoreApplication.processEvents()


def test_feature_catalog_routes_all_18_responsibilities_and_has_current_settings_claims():
    source = (APP_ROOT / "qml/pages/FeatureCatalog.js").read_text(encoding="utf-8")
    expected = {
        "automation-rule-editor", "automation-rules", "automation-rules-activity",
        "automation-rules-runs", "automation-workspace-plan", "workflow",
        "workflow-approval-preview", "workflow-editor", "coordination", "insights",
        "proactive-coordination", "scenario-editor", "scenarios", "quick-control",
        "skills-apps-tasks-skills", "workspace-clipboard-text", "workspace-favorite-add",
        "workspace-favorites",
    }
    assert all(f'id: "{item}"' in source for item in expected)
    assert 'id: "skills-apps-tasks-skills", label: "通用技能目录", kind: "标签", route: "skills-catalog"' in source
    assert 'id: "settings-shortcut-editor", label: "快捷键编辑", kind: "分类", route: "settings", settingsCategory: "shortcuts"' in source
    assert "主题、密度及应用内快捷键保存在界面偏好设置中" in source
    assert "不修改系统热键或其他应用设置" in source
    assert 'capability: "file-search"' in source
    assert 'capability: "file-rename-preview"' in source
    assert 'capability: "file-history"' in source
    assert "只读文件名与元数据搜索" in source
    assert "实际修改文件暂未开放" in source
    assert "不会读取正文或执行重命名" in source
    assert "活动记录来自本地服务事实" in source
    assert "总开关和规则授权分开核验" in source
    assert "设置偏好与持久化不属于本分支基线" not in source
    ids = re.findall(r'\bid:\s*"([^"]+)"', source)
    assert len(ids) == 43 and len(set(ids)) == 43


def test_settings_shortcut_directory_entry_requests_one_category_navigation(qapp, tmp_path):
    engine, _component, window = _window(qapp, "AllFeaturesPage")
    try:
        page = _find(window, "allFeaturesPage")
        categories = []
        page.openSettingsCategory.connect(categories.append)
        _find(window, "featureAction_settings-shortcut-editor").click()
        QCoreApplication.processEvents()
        assert categories == ["shortcuts"]
        app_qml = (APP_ROOT / "qml/App.qml").read_text(encoding="utf-8")
        settings_qml = (APP_ROOT / "qml/pages/SettingsPage.qml").read_text(encoding="utf-8")
        assert "onOpenSettingsCategory: function(category) { window.requestSettingsCategory(category) }" in app_qml
        assert "function requestSettingsCategory(category)" in app_qml
        assert "function selectCategory(categoryId)" in settings_qml
        assert "selectedCategory = categoryId" in settings_qml
    finally:
        _close(engine, window)

    state = _formal_app(qapp, tmp_path / "settings-section-guard", "section-initial", "section-target")
    try:
        window, shell, core = state["window"], state["shell"], state["workspace_core"]
        assert shell.navigate("workspace")
        _type_ascii_qquick(window, _find(window, "coreWorkspaceDescriptionInput"), "section-draft")
        assert core.dirty
        QTest.keyClick(window, Qt.Key_K, Qt.ControlModifier)
        QCoreApplication.processEvents()
        command_input = _find(window, "commandSearchInput")
        _type_ascii_qquick(window, command_input, "settings-shortcut-editor")
        assert state["command_nav"].query == "settings-shortcut-editor"
        rows = state["command_nav"].results
        feature_index = next((i for i, row in enumerate(rows)
                              if row["command_id"] == "ui.feature.settings-shortcut-editor"), None)
        assert feature_index is not None, [row["command_id"] for row in rows]
        _move_palette_selection_with_keys(window, state["command_nav"], feature_index)
        QTest.keyClick(window, Qt.Key_Return)
        QCoreApplication.processEvents()
        assert shell.currentPage == "workspace"
        assert bool(_find(window, "workspaceDraftNavigationDialog").property("visible"))
        assert window.property("pendingWorkspaceRoute") == "settings"
        assert window.property("pendingPageSectionRoute") == "settings"
        assert window.property("pendingPageSection") == "shortcuts"
        _mouse_click_item(window, _find(window, "discardWorkspaceDraftAndContinue"))
        QCoreApplication.processEvents()
        assert shell.currentPage == "settings"
        assert _find(window, "settingsPage").property("selectedCategory") == "shortcuts"
    finally:
        _close(state["engine"], state["window"])
        state["workspace_core"].close()
        state["store"].close()


@pytest.mark.parametrize("screen_width,screen_height,content_width,content_height", [
    (900, 650, 710, 520), (1366, 768, 1142, 630),
], ids=["900x650", "1366x768"])
def test_all_new_module_pages_load_and_keep_vertical_scrolling_at_both_sizes(
        qapp, tmp_path, screen_width, screen_height, content_width, content_height):
    from skill_catalog_bridge import SkillCatalogBridge

    cases = (
        ("AutomationPage", "automationPageScroll"),
        ("WorkflowCenterPage", "workflowCenterScroll"),
        ("CoordinationPage", "coordinationPageScroll"),
        ("QuickControlPage", "quickControlScroll"),
        ("SkillsCatalogPage", "skillsCatalogScroll"),
        ("ClipboardPage", "clipboardPageScroll"),
        ("FavoritesPage", "favoritesPageScroll"),
    )
    for page_type, scroll_name in cases:
        warnings = []
        engine, _component, window = _window(
            qapp, page_type, content_width, content_height,
            skill_catalog=SkillCatalogBridge(), clipboard=_ClipboardProbe(),
            qml_warnings=warnings)
        try:
            assert window.width() == content_width
            assert window.height() == content_height
            assert _find(window, scroll_name)
            assert screen_width >= 900 and screen_height >= 650
            assert not any(any(marker in warning for marker in (
                "TypeError", "ReferenceError", "Unable to assign undefined",
            )) for warning in warnings), f"{page_type}: {warnings}"
        finally:
            _close(engine, window)

    # The formal workspace page can also be loaded with its optional app
    # registration service absent. That is an unavailable capability, not an
    # empty or fabricated registered-app state.
    workspace_state = _formal_app(
        qapp, tmp_path / "workspace-fallback-probe",
        "fallback-initial", "fallback-target",
    )
    try:
        workspace_state["shell"].navigate("workspace")
        QCoreApplication.processEvents()
        assert not bool(_find(workspace_state["window"], "userSelectedApplicationCard").property("visible"))
        assert not bool(_find(workspace_state["window"], "registerUserApplication").property("enabled"))
        assert "未连接" in str(_find(workspace_state["window"], "userSelectedApplicationStatus").property("text"))
        assert not any(any(marker in warning for marker in (
            "TypeError", "ReferenceError", "Unable to assign undefined",
        )) for warning in workspace_state["warnings"]), workspace_state["warnings"]
    finally:
        _close(workspace_state["engine"], workspace_state["window"])
        workspace_state["workspace_core"].close()
        workspace_state["store"].close()


def test_automation_rule_draft_validation_and_cancel_never_claim_persistence(qapp):
    engine, _component, window = _window(qapp, "AutomationPage")
    try:
        automation_qml = (APP_ROOT / "qml/pages/AutomationPage.qml").read_text(encoding="utf-8")
        assert "自动化规则列表尚未连接" not in automation_qml
        assert bool(_find(window, "automationRulesUnavailable").property("visible"))
        page = _find(window, "automationCenterPage")
        assert page.selectSection("editor")
        page.setProperty("ruleName", "合成规则")
        page.setProperty("ruleCondition", "仅本地草稿")
        QCoreApplication.processEvents()
        assert str(_find(window, "automationRuleName").property("text")) == "合成规则"
        _find(window, "validateAutomationRuleDraft").click()
        QCoreApplication.processEvents()
        assert "未接入" in str(_find(window, "automationRuleDraftStatus").property("text"))
        assert not bool(_find(window, "saveAutomationRuleDisabled").property("enabled"))
        assert not bool(_find(window, "toggleAutomationRuleDisabled").property("enabled"))
        _find(window, "cancelAutomationRuleDraft").click()
        assert str(_find(window, "automationRuleName").property("text")) == ""
    finally:
        _close(engine, window)


def test_automation_activity_runs_and_triggered_plan_are_unknown_not_mocked(qapp):
    warnings = []
    engine, _component, window = _window(qapp, "AutomationPage", qml_warnings=warnings)
    try:
        page = _find(window, "automationCenterPage")
        for section, marker in (("activity", "automationActivityUnavailable"),
                                ("runs", "automationRunsUnavailable"),
                                ("plan", "automationPlanUnavailable")):
            assert page.selectSection(section)
            QCoreApplication.processEvents()
            assert _find(window, marker)
        assert not bool(_find(window, "automationPlanDisabled").property("enabled"))
        assert not any(any(marker in warning for marker in (
            "TypeError", "ReferenceError", "Unable to assign undefined",
        )) for warning in warnings), warnings
    finally:
        _close(engine, window)

    # A connected V1-backed configuration service still has no selected run.
    # Its QVariant None crosses the Qt/QML boundary as an invalid variant, so
    # visible bindings must remain bool-valued without manufacturing a detail.
    from automation_rule_bridge import AutomationRuleBridge
    from domain.automation_rule_lab import AutomationRuleLabAdapter
    from workspace_core_bridge import create_isolated_bridge

    core = create_isolated_bridge(REPOSITORY_ROOT)
    adapter = AutomationRuleLabAdapter(core.tasks, core.tasks.store)
    core.register_resource_closer(adapter.close)
    bridge = AutomationRuleBridge(adapter)
    connected_warnings = []
    engine, _component, window = _window(
        qapp, "AutomationPage", automation_rules=bridge,
        qml_warnings=connected_warnings,
    )
    try:
        page = _find(window, "automationCenterPage")
        assert bridge.runDetails is None
        assert page.selectSection("runs")
        QCoreApplication.processEvents()
        automation_qml = (APP_ROOT / "qml/pages/AutomationPage.qml").read_text(encoding="utf-8")
        assert 'visible: Boolean(root.automationBridge.runDetails' in automation_qml
        assert 'objectName: "automationRunActivityDetails"' in automation_qml
        assert not any(any(marker in warning for marker in (
            "TypeError", "ReferenceError", "Unable to assign undefined",
        )) for warning in connected_warnings), connected_warnings
        assert not bool(_find(window, "automationDeclineWorkspaceConfirmation").property("visible"))
        assert not bool(_find(window, "automationRunActivityDetails").property("visible"))
    finally:
        _close(engine, window)
        core.close()

def test_workflow_draft_order_preview_and_cancel_are_local_only(qapp, tmp_path):
    warnings = []
    workflow_center = WorkflowCenterBridge(None)
    engine, _component, window = _window(
        qapp, "WorkflowCenterPage", workflow_center=workflow_center, qml_warnings=warnings,
    )
    try:
        assert not workflow_center.enabled
        assert "不会读取正式工作流数据" in str(_find(window, "workflowServiceNotice").property("text"))
        assert bool(_find(window, "workflowServiceNotice").property("visible"))
        assert not bool(_find(window, "workflowCenterStatus").property("visible"))
        assert not bool(_find(window, "newWorkflow").property("enabled"))
        assert not bool(_find(window, "openWorkflowDraftPreview").property("enabled"))
        assert "未接入隔离工作流配置" in str(_find(window, "workflowCenterStatus").property("text"))
        assert not any(any(marker in warning for marker in (
            "TypeError", "ReferenceError", "Unable to assign undefined",
        )) for warning in warnings), warnings
    finally:
        _close(engine, window)

    from domain.workflow_center_lab import WorkflowCenterLabAdapter
    from workspace_core_bridge import create_isolated_bridge

    core = create_isolated_bridge(REPOSITORY_ROOT)
    adapter = WorkflowCenterLabAdapter.create_isolated(
        core, manual_run_enabled=True, cross_module_enabled=True,
    )
    core.register_resource_closer(adapter.close)
    workflow_center = WorkflowCenterBridge(adapter)
    connected_warnings = []
    engine, _component, window = _window(
        qapp, "WorkflowCenterPage", 900, 650,
        workflow_center=workflow_center, qml_warnings=connected_warnings,
    )
    try:
        assert workflow_center.preview is None
        assert bool(_find(window, "workflowCenterStatus").property("visible"))
        if not workflow_center.items:
            list_status = _find(window, "workflowListUnavailable")
            assert not bool(list_status.property("visible"))
            assert str(list_status.property("text")) == str(
                _find(window, "workflowCenterStatus").property("text")
            )
        page = _find(window, "workflowCenterPage")
        assert page.selectSection("editor")
        QCoreApplication.processEvents()
        workflow_qml = (APP_ROOT / "qml/pages/WorkflowCenterPage.qml").read_text(encoding="utf-8")
        flow_layout_start = workflow_qml.rfind("ColumnLayout {", 0, workflow_qml.index(
            'objectName: "workflowWorkspaceFlowLayout"',
        ))
        flow_layout_end = workflow_qml.index("ZDComboBox {", flow_layout_start)
        flow_layout_source = workflow_qml[flow_layout_start:flow_layout_end]
        assert "visible: Boolean(root.workflowBridge.preview" in workflow_qml
        assert 'objectName: "workflowWorkspaceFlowLayout"' in flow_layout_source
        assert "Layout.fillWidth: true" in flow_layout_source
        assert "anchors.left: parent.left" not in flow_layout_source
        assert "anchors.right: parent.right" not in flow_layout_source
        assert not any(any(marker in warning for marker in (
            "TypeError", "ReferenceError", "Unable to assign undefined",
            "Cannot use anchors on an item that is managed by a layout",
        )) for warning in connected_warnings), connected_warnings
        layout = _find(window, "workflowWorkspaceFlowLayout")
        choice = _find(window, "workflowWorkspaceChoice")
        assert bool(_find(window, "workflowWorkspaceFlowEditor").property("visible"))
        assert layout.width() > 0 and choice.width() > 0
        assert choice.x() >= 0 and choice.x() + choice.width() <= layout.width() + 1
    finally:
        _close(engine, window)
        core.close()


    # Persistent workflow configuration may edit a disabled workspace-step
    # draft without the separate manual-run capability. No execution adapter
    # is bound in this session, and every execution entry remains denied.
    import uuid
    from workspace_core_bridge import create_persistent_app_workspace_bridge

    local_data = tmp_path.parents[2] / ("g4c-" + uuid.uuid4().hex[:8])
    local_data.mkdir()
    core = create_persistent_app_workspace_bridge(
        REPOSITORY_ROOT, local_app_data_root=local_data,
    )
    try:
        adapter = WorkflowCenterLabAdapter.create_isolated(
            core, manual_run_enabled=False, cross_module_enabled=False,
            persistent_configuration_enabled=True,
        )
        core.register_resource_closer(adapter.close)
        workflow_center = WorkflowCenterBridge(adapter)
        config_warnings = []
        engine, _component, window = _window(
            qapp, "WorkflowCenterPage", 900, 650,
            workflow_center=workflow_center, qml_warnings=config_warnings,
        )
        try:
            page = _find(window, "workflowCenterPage")
            assert page.selectSection("editor")
            QCoreApplication.processEvents()
            assert workflow_center.persistentConfigurationEnabled
            assert not workflow_center.crossModuleEnabled
            assert not workflow_center.manualRunEnabled
            assert bool(_find(window, "workflowWorkspaceFlowEditor").property("visible"))
            assert bool(_find(window, "workflowWorkspaceChoice").property("enabled"))
            assert bool(_find(window, "addWorkspaceApprovalLaunchSteps").property("enabled"))
            assert not bool(_find(window, "authorizeWorkflow").property("visible"))
            assert not bool(_find(window, "prepareManualWorkflowRun").property("visible"))

            workspace_id = str(adapter.store.workspaces(limit=1)[0]["workspace_id"])
            before = _sqlite_table_counts(core.tasks.store)
            assert workflow_center.beginNew()
            workflow_center.setDraftName("仅配置权限工作流")
            assert workflow_center.addWorkspaceFlow(workspace_id, "仅保存待审批步骤草稿")
            assert workflow_center.validateDraft()
            token = workflow_center.prepareSave()
            assert token
            assert workflow_center.confirmIntent(token)

            created = next(item for item in workflow_center.items
                           if item["name"] == "仅配置权限工作流")
            workflow_id = str(created["workflow_id"])
            assert not bool(created["enabled"])
            row = adapter._service.get_workflow(workflow_id)
            assert row is not None and not bool(row["enabled"])
            assert row["authorized_version"] is None
            assert [step["type"] for step in row["definition"]["steps"]] == [
                "device_status", "diagnostic_summary", "workspace_check", "approval",
                "workspace_launch",
            ]
            assert workflow_center.prepareEnable(workflow_id, 1) == ""
            assert workflow_center.prepareManualRun(workflow_id, 1) == ""
            assert not workflow_center.confirmExecution("unissued-config-only-token")
            approval_mutations = []
            from unittest.mock import patch
            with (
                patch.object(adapter, "refresh_pending_approval", return_value=True),
                patch.object(workflow_center, "_verify_pending_approval_source", return_value=True),
                patch.object(adapter, "decide_approval",
                             side_effect=lambda *args: approval_mutations.append(args) or True),
            ):
                assert not workflow_center.decideApproval("approval", "run", "plan", True)
            assert approval_mutations == [], "配置许可不得批准具体运行步骤"
            after_config_save = _sqlite_table_counts(core.tasks.store)
            assert not workflow_center._start_runner("missing-run")
            assert not workflow_center.startAutomationRun("missing-run", live_dispatch=True)
            assert not workflow_center.recoverAutomationRun("missing-run")
            assert not workflow_center.resumeApprovedRun()
            after = _sqlite_table_counts(core.tasks.store)
            assert after == after_config_save, "直接执行入口不得产生授权、运行或任务写入"
            for table in ("workflow_runs", "workflow_run_steps", "workspace_runs", "tasks"):
                if table in before:
                    assert after[table] == before[table], table
            assert after["workflows"] == before["workflows"] + 1
            assert after["workflow_versions"] == before["workflow_versions"] + 1
            assert after["workflow_config_events"] == before["workflow_config_events"] + 1

            assert workflow_center.selectWorkflow(workflow_id)
            assert page.selectSection("editor")
            assert bool(_find(window, "workflowWorkspaceFlowEditor").property("visible"))
            workflow_center.setDraftDescription("已重新打开并编辑，依然没有运行许可")
            assert workflow_center.validateDraft()
            update_token = workflow_center.prepareSave()
            assert update_token and workflow_center.confirmIntent(update_token)
            updated = adapter._service.get_workflow(workflow_id)
            assert updated["version"] == 2
            assert not bool(updated["enabled"]) and updated["authorized_version"] is None
            assert not workflow_center.manualRunEnabled and not workflow_center.crossModuleEnabled
            assert not bool(_find(window, "authorizeWorkflow").property("visible"))
            assert not bool(_find(window, "prepareManualWorkflowRun").property("visible"))
            assert not any(any(marker in warning for marker in (
                "TypeError", "ReferenceError", "Unable to assign undefined",
            )) for warning in config_warnings), config_warnings
        finally:
            _close(engine, window)
    finally:
        core.close()

    reopened_core = create_persistent_app_workspace_bridge(
        REPOSITORY_ROOT, local_app_data_root=local_data,
    )
    reopened_adapter = WorkflowCenterLabAdapter.create_isolated(
        reopened_core, manual_run_enabled=False, cross_module_enabled=False,
        persistent_configuration_enabled=True,
    )
    reopened_core.register_resource_closer(reopened_adapter.close)
    reopened_bridge = WorkflowCenterBridge(reopened_adapter)
    reopened_warnings = []
    reopened_engine, _component, reopened_window = _window(
        qapp, "WorkflowCenterPage", 900, 650,
        workflow_center=reopened_bridge, qml_warnings=reopened_warnings,
    )
    try:
        reopened_page = _find(reopened_window, "workflowCenterPage")
        assert reopened_page.selectSection("editor")
        assert reopened_bridge.persistentConfigurationEnabled
        assert not reopened_bridge.manualRunEnabled and not reopened_bridge.crossModuleEnabled
        assert bool(_find(reopened_window, "workflowWorkspaceFlowEditor").property("visible"))
        reopened_workflow = next(item for item in reopened_bridge.items
                                 if item["name"] == "仅配置权限工作流")
        assert int(reopened_workflow["version"]) == 2
        reopened_row = reopened_adapter._service.get_workflow(str(reopened_workflow["workflow_id"]))
        assert not bool(reopened_row["enabled"])
        assert reopened_row["authorized_version"] is None
        assert not bool(_find(reopened_window, "authorizeWorkflow").property("visible"))
        assert not bool(_find(reopened_window, "prepareManualWorkflowRun").property("visible"))
        assert not any("TypeError" in warning for warning in reopened_warnings), reopened_warnings

        workflow_id = str(reopened_workflow["workflow_id"])
        from super_brain.workflow import WorkflowService

        assert reopened_bridge.selectWorkflow(workflow_id)
        reopened_bridge.setDraftDescription("状态变化前的未保存说明")
        row_before = reopened_adapter._service.get_workflow(workflow_id)
        reopened_adapter._service.set_workflow_enabled(
            workflow_id, True, row_before["version"], user_confirmed=True,
        )
        assert reopened_bridge.refresh()
        assert reopened_bridge.selectedWorkflowId == workflow_id
        assert reopened_bridge.dirty
        assert reopened_bridge.draftDescription == "状态变化前的未保存说明"
        assert reopened_bridge.prepareSave() == ""
        row_after_refresh = reopened_adapter._service.get_workflow(workflow_id)
        assert row_after_refresh["version"] == row_before["version"]
        assert row_after_refresh["enabled"] and row_after_refresh["authorized_version"] == row_before["version"]
        assert reopened_bridge.cancelDraft()
        assert reopened_bridge.selectedWorkflowId == workflow_id
        assert not reopened_bridge.dirty
        assert reopened_adapter._service.get_workflow(workflow_id)["authorized_version"] == row_before["version"]

        reopened_adapter._service.set_workflow_enabled(
            workflow_id, False, row_before["version"], user_confirmed=True,
        )
        assert reopened_bridge.refresh()
        assert reopened_bridge.selectedWorkflowId == workflow_id
        assert reopened_bridge.cancelDraft()
        assert reopened_bridge.selectWorkflow(workflow_id)
        reopened_bridge.setDraftDescription("确认前授权状态变化")
        token = reopened_bridge.prepareSave()
        assert token
        counts_before = _sqlite_table_counts(reopened_core.tasks.store)
        reopened_adapter._service.set_workflow_enabled(
            workflow_id, True, row_before["version"], user_confirmed=True,
        )
        assert not reopened_bridge.confirmIntent(token)
        row_after_confirm = reopened_adapter._service.get_workflow(workflow_id)
        counts_after = _sqlite_table_counts(reopened_core.tasks.store)
        assert row_after_confirm["version"] == row_before["version"]
        assert row_after_confirm["enabled"] and row_after_confirm["authorized_version"] == row_before["version"]
        assert counts_after["workflow_versions"] == counts_before["workflow_versions"]
        assert counts_after["workflow_config_events"] == counts_before["workflow_config_events"] + 1
        assert reopened_bridge.dirty and reopened_bridge.draftDescription == "确认前授权状态变化"
        assert reopened_bridge.selectedWorkflowId == workflow_id
        assert reopened_bridge.cancelDraft()

        # Interleave a state-only authorization change after the final read
        # and prove the injected transition happens before V1 writes through
        # the adapter's dedicated B2 connection. Its SQL guard must reject the
        # actual shared-database transaction based on the event watermark.
        reopened_adapter._service.set_workflow_enabled(
            workflow_id, False, row_before["version"], user_confirmed=True,
        )
        assert reopened_bridge.refresh()
        assert reopened_bridge.selectedWorkflowId == workflow_id
        assert reopened_bridge.cancelDraft()
        assert reopened_bridge.selectWorkflow(workflow_id)
        reopened_bridge.setDraftDescription("写入竞态保护反例")
        token = reopened_bridge.prepareSave()
        assert token
        counts_before_race = _sqlite_table_counts(reopened_core.tasks.store)
        original_update = WorkflowService.update_workflow

        def lifecycle_aba_then_update(service, target_id, expected_version, name, description, definition):
            assert service.store.connection is not reopened_core.tasks.store.connection
            external = WorkflowService(reopened_core.tasks.store, reopened_core.tasks)
            external.set_workflow_enabled(
                target_id, True, expected_version, user_confirmed=True,
            )
            external.set_workflow_enabled(
                target_id, False, expected_version, user_confirmed=True,
            )
            return original_update(service, target_id, expected_version, name, description, definition)

        from unittest.mock import patch
        with patch.object(WorkflowService, "update_workflow", lifecycle_aba_then_update):
            assert not reopened_bridge.confirmIntent(token)
        row_after_race = reopened_adapter._service.get_workflow(workflow_id)
        counts_after_race = _sqlite_table_counts(reopened_core.tasks.store)
        assert row_after_race["version"] == row_before["version"]
        assert not row_after_race["enabled"] and row_after_race["authorized_version"] is None
        assert counts_after_race["workflow_versions"] == counts_before_race["workflow_versions"]
        assert counts_after_race["workflow_config_events"] == counts_before_race["workflow_config_events"] + 2
        assert reopened_bridge.dirty and reopened_bridge.draftDescription == "写入竞态保护反例"
        assert not reopened_bridge.unresolved
        assert reopened_bridge.selectedWorkflowId == workflow_id
        assert reopened_adapter._retained_configuration_store is None
        assert reopened_bridge.cancelDraft()
    finally:
        _close(reopened_engine, reopened_window)
        reopened_core.close()
        import shutil
        shutil.rmtree(local_data)

    # A later isolated-resource closer may refuse after an earlier closer has
    # already completed. Retrying shutdown must resume at the refusing owner,
    # not invoke the completed owner a second time.
    class _CloseProbeStore:
        def __init__(self):
            self.close_calls = 0

        def close(self):
            self.close_calls += 1

    class _CloseProbeDirectory:
        name = str(tmp_path / "resource-close-retry")

        def __init__(self):
            self.cleanup_calls = 0

        def cleanup(self):
            self.cleanup_calls += 1

    close_probe_store = _CloseProbeStore()
    close_probe_directory = _CloseProbeDirectory()
    close_probe_calls = []
    refusal_count = {"remaining": 1}

    def close_probe_completed():
        close_probe_calls.append("completed")
        return True

    def close_probe_refuses_once():
        close_probe_calls.append("refusing")
        if refusal_count["remaining"]:
            refusal_count["remaining"] -= 1
            return False
        return True

    close_probe = _IsolatedResource(
        close_probe_store, None, close_probe_directory,
        tmp_path / "resource-close-retry.sqlite3",
    )
    close_probe.register_closer(close_probe_refuses_once)
    close_probe.register_closer(close_probe_completed)
    with pytest.raises(RuntimeError, match="resource owner refused"):
        close_probe.close()
    assert close_probe_calls == ["completed", "refusing"]
    assert close_probe_store.close_calls == 0 and close_probe_directory.cleanup_calls == 0
    close_probe.close()
    assert close_probe_calls == ["completed", "refusing", "refusing"]
    assert close_probe.closed
    assert close_probe_store.close_calls == 1 and close_probe_directory.cleanup_calls == 1


def test_coordination_separates_unavailable_evidence_from_scenario_draft(qapp, tmp_path):
    from scenario_insight_bridge import ScenarioInsightBridge

    warnings = []
    disconnected = ScenarioInsightBridge(None)
    assert not disconnected.enabled
    engine, _component, window = _window(
        qapp, "CoordinationPage", scenario_insight=disconnected, qml_warnings=warnings,
    )
    try:
        page = _find(window, "coordinationInsightsPage")
        for section in ("tasks", "insights", "proactive", "scenarios"):
            assert page.selectSection(section)
            QCoreApplication.processEvents()
            evidence_status = _find(window, "coordinationEvidenceStatus")
            assert "本地证据不可用或尚未读取" in str(evidence_status.property("text"))
        assert page.selectSection("scenario-editor")
        page.beginNewScenario()
        page.setProperty("scenarioName", "合成情境")
        page.setProperty("scenarioDescription", "状态条件与建议均为草稿")
        QCoreApplication.processEvents()
        assert str(_find(window, "scenarioDraftName").property("text")) == "合成情境"
        draft_status = str(_find(window, "scenarioDraftStatus").property("text"))
        assert "尚未保存" in draft_status
        assert "未接入" in draft_status
        assert "不会保存" in draft_status
        assert not bool(_find(window, "saveScenarioCard").property("enabled"))
        assert not any("TypeError" in warning for warning in warnings), warnings
        page.saveScenario()
        QCoreApplication.processEvents()
        refused = str(_find(window, "scenarioDraftStatus").property("text"))
        assert "未接入" in refused
        assert "不会保存" in refused or "不允许未经授权的保存" in refused
        assert str(_find(window, "scenarioDraftName").property("text")) == "合成情境"
        assert not any("TypeError" in warning for warning in warnings), warnings
        _find(window, "cancelScenarioDraft").click()
        assert str(_find(window, "scenarioDraftName").property("text")) == ""
    finally:
        _close(engine, window)

    import tempfile
    from workspace_core_bridge import create_persistent_app_workspace_bridge
    from domain.scenario_insight_lab import ScenarioInsightLabAdapter

    with tempfile.TemporaryDirectory(prefix="gui-closure04-isolated-") as local_data:
        core = create_persistent_app_workspace_bridge(
            REPOSITORY_ROOT, local_app_data_root=Path(local_data),
        )
        adapter = ScenarioInsightLabAdapter(
            core, data_dir=core.isolated_root / "scenario-insight",
            persistent_session=True,
        )
        core.register_resource_closer(adapter.close)
        assert adapter.enabled
        assert adapter.database_path.is_relative_to(core.isolated_root)
        targets = adapter.targets()
        assert len(targets) >= 2, "实际隔离情境服务应提供两个合成入口"
        adapter.save_card = lambda *args, **kwargs: (_ for _ in ()).throw(
            OSError("synthetic save failure")
        )
        bridge = ScenarioInsightBridge(adapter)
        warnings = []
        engine, _component, window = _window(
            qapp, "CoordinationPage", scenario_insight=bridge, qml_warnings=warnings,
        )
        try:
            page = _find(window, "coordinationInsightsPage")
            page.beginNewScenario()
            assert not bridge.dirty

            name = _find(window, "scenarioDraftName")
            _simulate_quick_text_edit(name, "测试情境")
            assert bridge.dirty
            page.cancelScenario()
            assert not bridge.dirty

            page.beginNewScenario()
            description = _find(window, "scenarioDraftDescription")
            _simulate_quick_text_edit(description, "仅限合成说明")
            assert bridge.dirty
            page.cancelScenario()

            page.beginNewScenario()
            _find(window, "scenarioConditionType").setProperty("currentIndex", 1)
            QCoreApplication.processEvents()
            assert bridge.dirty
            _find(window, "scenarioConditionValue").setProperty("currentIndex", 1)
            QCoreApplication.processEvents()
            assert bridge.dirty
            page.cancelScenario()

            page.beginNewScenario()
            selector = _find(window, "scenarioTargetSelector")
            if int(selector.property("currentIndex") or -1) < 0:
                selector.setProperty("currentIndex", 0)
                QCoreApplication.processEvents()
            _find(window, "addScenarioTarget").click()
            QCoreApplication.processEvents()
            items = _qml_list(page.property("draftItems"))
            assert bridge.dirty and len(items) == 1
            first_target, second_target = bridge.targets[:2]
            page.setProperty("draftItems", [
                {"target_type": first_target["targetType"], "target_id": first_target["targetId"]},
                {"target_type": second_target["targetType"], "target_id": second_target["targetId"]},
            ])
            QCoreApplication.processEvents()
            page.syncDraftDirty()
            assert bridge.dirty
            _find(window, "scenarioTargetMoveUp_1").click()
            QCoreApplication.processEvents()
            items = _qml_list(page.property("draftItems"))
            assert items[0]["target_id"] == second_target["targetId"]
            assert bridge.dirty
            page.removeTarget(0)
            items = _qml_list(page.property("draftItems"))
            assert len(items) == 1 and bridge.dirty

            page.setProperty("scenarioName", "保存失败时保留")
            page.syncDraftDirty()
            assert bridge.dirty
            page.saveScenario()
            assert bridge.dirty
            assert "synthetic save failure" in str(_find(window, "scenarioDraftStatus").property("text"))
            assert not any("TypeError" in warning for warning in warnings), warnings

            app_source = (APP_ROOT / "qml/App.qml").read_text(encoding="utf-8")
            assert "scenarioInsight && scenarioInsight.dirty" in app_source
            assert 'objectName: "coordinationDraftNavigationDialog"' in app_source
            assert 'objectName: "continueScenarioEditing"' in app_source
            assert 'objectName: "discardScenarioDraftAndContinue"' in app_source
        finally:
            _close(engine, window)
            core.close()

    from device_core04_bridge import DeviceCore04Bridge
    from device_history_bridge import DeviceHistoryBridge
    from device_monitor_bridge import DeviceMonitorBridge

    monitor = DeviceMonitorBridge(enabled=True, database_path=tmp_path / "closed-device.sqlite3")
    history = DeviceHistoryBridge(enabled=True, database_path=tmp_path / "closed-history.sqlite3")

    class _DiagnosticAdapter:
        def __init__(self):
            self.preview_calls = 0

        def diagnostic_package_preview(self):
            self.preview_calls += 1
            return {"preview": True}

    diagnostic_adapter = _DiagnosticAdapter()
    diagnostics = DeviceCore04Bridge(diagnostic_adapter)

    class _InsightAdapter:
        enabled = True
        status = "已连接合成情境服务。"
        home_summary = "合成状态"

        def __init__(self):
            self.refresh_calls = 0

        def refresh(self):
            self.refresh_calls += 1
            return {"readable": True}

    insight_adapter = _InsightAdapter()
    insight = ScenarioInsightBridge(insight_adapter)
    insight_changes = []
    insight.changed.connect(lambda: insight_changes.append(True))
    assert monitor.enabled and history.enabled and diagnostics.enabled and insight.enabled
    monitor.shutdown()
    assert history.shutdown()
    assert diagnostics.shutdown()
    insight.shutdown()
    QCoreApplication.processEvents()
    assert not monitor.enabled and not history.enabled and not diagnostics.enabled and not insight.enabled
    assert not monitor._timer.isActive() and not history.loading and not diagnostics.busy
    assert "已关闭" in monitor.statusSummary
    assert "已退出" in history.status
    assert "已退出" in diagnostics.status
    assert "已关闭" in insight.status
    assert insight_changes, "情境洞察关闭必须通知 QML 刷新能力状态"
    monitor.startMonitoring()
    history.refresh()
    assert not diagnostics.startDiagnostics()
    assert diagnostics.diagnosticPackagePreview == {}
    assert not insight.refresh()
    assert diagnostic_adapter.preview_calls == 0
    assert insight_adapter.refresh_calls == 0
    assert not (tmp_path / "closed-device.sqlite3").exists()
    assert not (tmp_path / "closed-history.sqlite3").exists()


def test_quick_control_reuses_existing_routes_and_command_palette_signal_once(qapp):
    engine, _component, window = _window(qapp, "QuickControlPage")
    try:
        page = _find(window, "quickControlPage")
        routes, commands = [], []
        page.navigate.connect(routes.append)
        page.openCommands.connect(lambda: commands.append("open"))
        _find(window, "quickControlRoute_workspace").click()
        _find(window, "quickControlOpenCommandPalette").click()
        QCoreApplication.processEvents()
        assert routes == ["workspace"]
        assert commands == ["open"]
    finally:
        _close(engine, window)


def test_generic_skill_catalog_uses_v1_declarations_and_never_offers_execution(qapp):
    from skill_catalog_bridge import SkillCatalogBridge

    bridge = SkillCatalogBridge()
    items = bridge.items
    assert len(items) == 9
    assert any(item["skill_id"] == "workflow.engine" for item in items)
    assert all(item["source"] and item["permissions"] for item in items)
    assert all("待核对" in item["enabled_status"] and "不可" in item["execution_eligibility"] for item in items)
    engine, _component, window = _window(qapp, "SkillsCatalogPage", skill_catalog=bridge)
    try:
        assert _find(window, "genericSkill_workflow.engine")
        assert "不能启动任意技能" in str(_find(window, "skillsCatalogNotice").property("text"))
    finally:
        _close(engine, window)


def test_clipboard_is_not_read_on_page_load_and_only_explicit_click_reads_once(qapp):
    probe = _ClipboardProbe()
    engine, _component, window = _window(qapp, "ClipboardPage", clipboard=probe)
    try:
        assert probe.read_count == 0
        assert str(_find(window, "clipboardTextContent").property("text")) == ""
        _find(window, "readClipboardOnce").click()
        QCoreApplication.processEvents()
        assert probe.read_count == 1
        assert str(_find(window, "clipboardTextContent").property("text")) == "synthetic clipboard text"
        _find(window, "clearClipboardDisplay").click()
        assert probe.read_count == 1
        assert str(_find(window, "clipboardTextContent").property("text")) == ""
    finally:
        _close(engine, window)


def test_favorites_add_reorder_remove_and_route_are_session_only(qapp, tmp_path):
    engine, _component, window = _window(qapp, "FavoritesPage")
    try:
        page = _find(window, "favoritesPage")
        assert list(page.property("favoriteEntries").toVariant()) == []
        _find(window, "openAddFavoriteDialog").click()
        _find(window, "favoriteRouteChoice").setProperty("currentIndex", 1)
        page.setProperty("selectedRoute", "workspace")
        QCoreApplication.processEvents()
        _find(window, "confirmAddFavorite").click()
        QCoreApplication.processEvents()
        assert len(list(page.property("favoriteEntries").toVariant())) == 1
        _find(window, "openAddFavoriteDialog").click()
        _find(window, "favoriteRouteChoice").setProperty("currentIndex", 2)
        page.setProperty("selectedRoute", "files")
        QCoreApplication.processEvents()
        _find(window, "confirmAddFavorite").click()
        QCoreApplication.processEvents()
        assert len(list(page.property("favoriteEntries").toVariant())) == 2
        page.moveFavorite(1, -1)
        entries = list(page.property("favoriteEntries").toVariant())
        assert entries[0]["route"] == "files"
        routes = []
        page.navigate.connect(routes.append)
        _find(window, "openFavorite_0").click()
        assert routes == ["files"]
        page.removeFavorite(0)
        assert len(list(page.property("favoriteEntries").toVariant())) == 1
        assert "页面会话" in str(_find(window, "favoritesSessionNotice").property("text"))
    finally:
        _close(engine, window)

    favorites = _FavoriteNavigationProbe()
    state = _formal_app(
        qapp, tmp_path / "favorite-route-guard", "favorite-initial", "favorite-target",
        favorite_store=favorites,
    )
    try:
        window, shell, core = state["window"], state["shell"], state["workspace_core"]
        assert shell.navigate("workspace")
        _type_ascii_qquick(window, _find(window, "coreWorkspaceDescriptionInput"), "favorite-draft")
        assert core.dirty
        assert not window.openFavoriteTarget("files", "route", "favorite-files")
        assert bool(_find(window, "workspaceDraftNavigationDialog").property("visible"))
        assert window.property("pendingWorkspaceRoute") == "files"
        assert window.property("pendingFavoriteRoute") == "files"
        assert window.property("pendingFavoriteToken") == "favorite-files"
        _mouse_click_item(window, _find(window, "discardWorkspaceDraftAndContinue"))
        QCoreApplication.processEvents()
        assert shell.currentPage == "files"
        assert window.property("pendingFavoriteToken") == ""
        assert favorites.selected_token == "", "路由收藏不得伪造对象选择"
        assert not core.dirty
    finally:
        _close(state["engine"], state["window"])
        state["workspace_core"].close()
        state["store"].close()


def test_new_routes_are_registered_and_existing_navigation_guards_remain(qapp, tmp_path):
    from shell_bridge import ShellBridge

    shell = ShellBridge()
    expected = ("automation", "workflow-center", "coordination", "quick-control",
                "skills-catalog", "clipboard", "favorites")
    assert all(shell.navigate(route) for route in expected)
    shell.navigate("personal-skills")
    shell.set_navigation_guard(lambda: False)
    assert not shell.navigate("automation")
    assert shell.currentPage == "personal-skills"
    qml = (APP_ROOT / "qml/App.qml").read_text(encoding="utf-8")
    assert "function requestPageSection(route, section)" in qml
    assert "function requestSettingsCategory(category)" in qml
    assert "pendingPageSectionRoute" in qml
    assert "function hasDeferredNavigation(route)" in qml
    assert "if (!hasDeferredNavigation(route))" in qml
    assert qml.count("return shell.navigate(route)") == 1
    assert "return shell.navigate(route)" in qml
    main_source = (APP_ROOT / "main.py").read_text(encoding="utf-8")
    assert "workspace_core.install_navigation_guard(bridge)" in main_source
    assert '("workspace-core", workspace_core.prepareClose)' in main_source
    assert '("file-search", file_search.prepareClose)' in main_source

    state = _formal_app(qapp, tmp_path / "navigation", "草稿起始空间", "草稿目标空间")
    close_state = None
    try:
        window = state["window"]
        shell = state["shell"]
        workspace_core = state["workspace_core"]
        assert shell.navigate("workspace")
        description = _find(window, "coreWorkspaceDescriptionInput")
        _type_ascii_qquick(window, description, "draftonly")
        assert workspace_core.dirty
        assert workspace_core.draftDescription == "draftonly"
        original_description = workspace_core.savedDescription
        before_counts = _sqlite_table_counts(state["store"])
        assert state["store"].connection.execute(
            "SELECT description FROM workspaces WHERE workspace_id = ?", (state["initial_id"],)
        ).fetchone()[0] == original_description

        # Real sidebar activation must be intercepted before the draft-owning
        # workspace editor is left; no database write is part of typing.
        _mouse_click_item(window, _find(window, "nav_files"))
        assert shell.currentPage == "workspace", "工作空间脏草稿未经确认即可离开编辑面"
        assert bool(_find(window, "workspaceDraftNavigationDialog").property("visible"))
        assert workspace_core.dirty and workspace_core.draftDescription == "draftonly"
        assert _sqlite_table_counts(state["store"]) == before_counts

        _mouse_click_item(window, _find(window, "continueWorkspaceDraftEditing"))
        assert not bool(_find(window, "workspaceDraftNavigationDialog").property("visible"))
        assert shell.currentPage == "workspace"
        assert workspace_core.dirty and workspace_core.draftDescription == "draftonly"
        assert _sqlite_table_counts(state["store"]) == before_counts

        # Ctrl+K must enter the same route guard as the sidebar. Search and
        # select the real files feature entry through the existing command UI.
        window.requestActivate()
        QCoreApplication.processEvents()
        QTest.keyClick(window, Qt.Key_K, Qt.ControlModifier)
        QCoreApplication.processEvents()
        assert state["command_nav"].paletteOpen
        command_input = _find(window, "commandSearchInput")
        _simulate_quick_text_edit(command_input, "文件")
        QCoreApplication.processEvents()
        file_candidate = next(
            index for index, row in enumerate(state["command_nav"].results)
            if row["command_id"] == "skill.file.search"
        )
        _move_palette_selection_with_keys(window, state["command_nav"], file_candidate)
        QTest.keyClick(window, Qt.Key_Return)
        QCoreApplication.processEvents()
        assert shell.currentPage == "workspace"
        assert bool(_find(window, "workspaceDraftNavigationDialog").property("visible"))
        assert workspace_core.dirty and workspace_core.draftDescription == "draftonly"
        assert _sqlite_table_counts(state["store"]) == before_counts
        _mouse_click_item(window, _find(window, "continueWorkspaceDraftEditing"))
        assert state["command_nav"].paletteOpen
        assert shell.currentPage == "workspace" and workspace_core.dirty

        # A later Shell guard may still refuse the destination. The one-shot
        # workspace waiver only preflights it; it must not discard on refusal.
        remove_late_guard = shell.add_navigation_guard(lambda: False)
        _move_palette_selection_with_keys(window, state["command_nav"], file_candidate)
        QTest.keyClick(window, Qt.Key_Return)
        QCoreApplication.processEvents()
        assert shell.currentPage == "workspace" and workspace_core.dirty
        assert bool(_find(window, "workspaceDraftNavigationDialog").property("visible"))
        assert _sqlite_table_counts(state["store"]) == before_counts
        _mouse_click_item(window, _find(window, "discardWorkspaceDraftAndContinue"))
        assert shell.currentPage == "workspace" and workspace_core.dirty
        assert bool(_find(window, "workspaceDraftNavigationDialog").property("visible"))
        assert not workspace_core._navigation_discard_authorized
        assert _find(window, "workspaceDraftDecisionStatus").property("text") == (
            "其他离页安全检查尚未通过；草稿仍保留。"
        )
        assert _sqlite_table_counts(state["store"]) == before_counts
        remove_late_guard()
        _mouse_click_item(window, _find(window, "continueWorkspaceDraftEditing"))
        assert state["command_nav"].paletteOpen
        QCoreApplication.processEvents()
        assert shell.currentPage == "workspace" and workspace_core.dirty
        assert workspace_core.enabled and workspace_core._navigation_guard_shell is shell
        assert not workspace_core._navigation_discard_authorized
        assert shell._allow_navigation("files") is False

        # Invalidate the prepared navigation synchronously during discard.
        # The route commit must fail closed and restore the original draft.
        guard_to_remove = []
        def invalidate_prepared_navigation():
            guard_to_remove.append(shell.add_navigation_guard(lambda: True))
            workspace_core.changed.disconnect(invalidate_prepared_navigation)
        workspace_core.changed.connect(invalidate_prepared_navigation)
        _move_palette_selection_with_keys(window, state["command_nav"], file_candidate)
        QTest.keyClick(window, Qt.Key_Return)
        QCoreApplication.processEvents()
        assert shell.currentPage == "workspace" and workspace_core.dirty
        assert bool(_find(window, "workspaceDraftNavigationDialog").property("visible"))
        _mouse_click_item(window, _find(window, "discardWorkspaceDraftAndContinue"))
        QCoreApplication.processEvents()
        assert shell.currentPage == "workspace" and workspace_core.dirty
        assert workspace_core.draftDescription == "draftonly"
        assert window.property("pendingWorkspaceRoute") == "files"
        assert bool(_find(window, "workspaceDraftNavigationDialog").property("visible"))
        assert _sqlite_table_counts(state["store"]) == before_counts
        for unregister in guard_to_remove:
            unregister()
        _mouse_click_item(window, _find(window, "continueWorkspaceDraftEditing"))
        assert state["command_nav"].paletteOpen
        QCoreApplication.processEvents()
        _move_palette_selection_with_keys(window, state["command_nav"], file_candidate)
        QTest.keyClick(window, Qt.Key_Return)
        QCoreApplication.processEvents()
        _mouse_click_item(window, _find(window, "discardWorkspaceDraftAndContinue"))
        QCoreApplication.processEvents()
        assert shell.currentPage == "files"
        assert not state["command_nav"].paletteOpen
        assert not workspace_core.dirty
        assert workspace_core.draftDescription == original_description
        assert _sqlite_table_counts(state["store"]) == before_counts

        # A clean workspace closes without prompting.
        window.close()
        QCoreApplication.processEvents()
        assert not window.isVisible()
    finally:
        _close(state["engine"], state["window"])
        state["workspace_core"].close()
        state["store"].close()

    close_state = _formal_app(qapp, tmp_path / "close", "关闭草稿空间", "关闭目标空间")
    try:
        window = close_state["window"]
        workspace_core = close_state["workspace_core"]
        shell = close_state["shell"]
        assert shell.navigate("workspace")
        description = _find(window, "coreWorkspaceDescriptionInput")
        _simulate_quick_text_edit(description, "closeonly")
        assert workspace_core.dirty
        before_counts = _sqlite_table_counts(close_state["store"])
        original_description = workspace_core.savedDescription

        window.close()
        QCoreApplication.processEvents()
        assert window.isVisible()
        assert bool(_find(window, "workspaceDraftNavigationDialog").property("visible"))
        _mouse_click_item(window, _find(window, "continueWorkspaceDraftEditing"))
        assert window.isVisible() and workspace_core.dirty

        # Make a different existing close guard refuse after explicit draft
        # discard was selected. No draft is destroyed until all guards pass.
        window.close()
        QCoreApplication.processEvents()
        assert bool(_find(window, "workspaceDraftNavigationDialog").property("visible"))
        blocker = _WorkflowCloseBlocker()
        old_workflow_bridge = window.property("workflowBridge")
        assert window.setProperty("workflowBridge", blocker)
        assert window.property("workflowBridge") is blocker
        _mouse_click_item(window, _find(window, "discardWorkspaceDraftAndContinue"))
        assert window.isVisible() and workspace_core.dirty
        assert workspace_core.draftDescription == "closeonly"
        assert bool(_find(window, "unresolvedLabCloseDialog").property("visible"))
        assert _sqlite_table_counts(close_state["store"]) == before_counts

        blocker.blocked = False
        window.setProperty("workflowBridge", old_workflow_bridge)
        _find(window, "unresolvedLabCloseDialog").close()
        QCoreApplication.processEvents()
        window.close()
        QCoreApplication.processEvents()
        assert bool(_find(window, "workspaceDraftNavigationDialog").property("visible"))
        _mouse_click_item(window, _find(window, "discardWorkspaceDraftAndContinue"))
        QCoreApplication.processEvents()
        assert not window.isVisible()
        # Explicit close authorization is held for the final lifecycle gate;
        # the QML close handler itself does not pre-discard the draft.
        assert workspace_core.dirty
        assert workspace_core.draftDescription == "closeonly"
        assert workspace_core.prepareClose()
        assert _sqlite_table_counts(close_state["store"]) == before_counts

        window.restoreAfterShutdownFailure("注入的最终资源关闭失败；资源保留。")
        QCoreApplication.processEvents()
        assert window.isVisible()
        assert workspace_core.dirty and workspace_core.draftDescription == "closeonly"
        assert not workspace_core.prepareClose(), "关闭失败后旧授权不得复用"
        assert bool(_find(window, "workspaceDraftNavigationDialog").property("visible"))
        assert _sqlite_table_counts(close_state["store"]) == before_counts
        _mouse_click_item(window, _find(window, "discardWorkspaceDraftAndContinue"))
        QCoreApplication.processEvents()
        assert not window.isVisible()
        assert workspace_core.dirty and workspace_core.draftDescription == "closeonly"
        assert _sqlite_table_counts(close_state["store"]) == before_counts
    finally:
        close_state["window"].hide()
        QCoreApplication.processEvents()
        close_state["engine"].deleteLater()
        QCoreApplication.processEvents()
        close_state["workspace_core"].close()
        close_state["store"].close()

    palette_state = _formal_app(
        qapp, tmp_path / "palette-resume", "initial-space", "target-space",
    )
    try:
        window, shell, core = palette_state["window"], palette_state["shell"], palette_state["workspace_core"]
        assert shell.navigate("workspace")
        window.requestActivate()
        QCoreApplication.processEvents()
        _type_ascii_qquick(window, _find(window, "coreWorkspaceDescriptionInput"), "palette-draft")
        assert core.dirty
        _mouse_click_item(window, _find(window, "topSearchButton"))
        QCoreApplication.processEvents()
        assert palette_state["command_nav"].paletteOpen
        command_input = _find(window, "commandSearchInput")
        _type_ascii_qquick(window, command_input, "target-space")
        workspace_index = next(i for i, row in enumerate(palette_state["command_nav"].results)
                               if row["is_workspace"] and row["name"] == "target-space")
        _move_palette_selection_with_keys(window, palette_state["command_nav"], workspace_index)
        QTest.keyClick(window, Qt.Key_Return)
        QCoreApplication.processEvents()
        assert palette_state["command_nav"].blockedNavigationAction == "select"
        assert palette_state["command_nav"].paletteOpen
        assert bool(_find(window, "workspaceDraftNavigationDialog").property("visible"))
        _mouse_click_item(window, _find(window, "discardWorkspaceDraftAndContinue"))
        QCoreApplication.processEvents()
        assert core.selectedId == palette_state["target_id"]
        assert not palette_state["command_nav"].paletteOpen
        assert not core.dirty
    finally:
        _close(palette_state["engine"], palette_state["window"])
        palette_state["workspace_core"].close()
        palette_state["store"].close()

    # Device-monitor close checks must block the QML close before the app's
    # deferred shutdown can stop any service.
    device_probe = _DeviceMonitorCloseProbe(blocked=True)
    device_state = _formal_app(
        qapp, tmp_path / "device-close-preflight", "preflight-initial", "preflight-target",
        device_monitor=device_probe,
    )
    try:
        device_state["window"].close()
        QCoreApplication.processEvents()
        assert device_state["window"].isVisible()
        assert device_probe.calls == 1
        device_probe.blocked = False
        device_state["window"].close()
        QCoreApplication.processEvents()
        assert not device_state["window"].isVisible()
        assert device_probe.calls == 2
    finally:
        device_state["window"].hide()
        QCoreApplication.processEvents()
        device_state["engine"].deleteLater()
        QCoreApplication.processEvents()
        device_state["workspace_core"].close()
        device_state["store"].close()

    from deferred_device_shutdown import DeferredDeviceShutdown
    from session_lifecycle import SessionLifecycleCoordinator

    events = []

    class _AppProbe:
        def quit(self):
            events.append("quit")

    class _ShutdownBridgeProbe:
        def __init__(self, name):
            self.name = name
            self.closed = False

        @property
        def shutdownComplete(self):
            return self.closed

        def shutdown(self):
            events.append(self.name + ".shutdown")
            self.closed = True

        def waitForShutdown(self, _timeout):
            self.shutdown()
            return True

    lifecycle = SessionLifecycleCoordinator()
    lifecycle.add_check("all-readiness", lambda: events.append("check") or True)
    lifecycle.add_closer("resource-owner", lambda: events.append("close-resource") or True)
    history_probe = _ShutdownBridgeProbe("history")
    core04_probe = _ShutdownBridgeProbe("core04")
    shutdown = DeferredDeviceShutdown(
        _AppProbe(), history_bridge=history_probe, device_core04_bridge=core04_probe,
        preflight=lambda: lifecycle.prepare_close().success,
        pause_sampling=lambda: events.append("pause"),
        begin_resource_shutdown=lambda: events.append("begin-resource-shutdown"),
        resources_ready=lambda: True,
        close_resources=lambda: lifecycle.close().success,
    )
    assert shutdown.request_shutdown()
    shutdown._poll()
    QCoreApplication.processEvents()
    assert events[:6] == [
        "check", "pause", "history.shutdown", "core04.shutdown",
        "begin-resource-shutdown", "close-resource",
    ]
    assert events[-1] == "quit"

    blocked_events = []
    blocked_lifecycle = SessionLifecycleCoordinator()
    blocked_lifecycle.add_check("refuse", lambda: blocked_events.append("check") or False)
    blocked_history = _ShutdownBridgeProbe("blocked-history")
    blocked_core04 = _ShutdownBridgeProbe("blocked-core04")
    blocked_shutdown = DeferredDeviceShutdown(
        _AppProbe(), history_bridge=blocked_history, device_core04_bridge=blocked_core04,
        preflight=lambda: blocked_lifecycle.prepare_close().success,
        pause_sampling=lambda: blocked_events.append("pause"),
        begin_resource_shutdown=lambda: blocked_events.append("begin-resource-shutdown"),
        resources_ready=lambda: True,
        close_resources=lambda: blocked_lifecycle.close().success,
    )
    assert not blocked_shutdown.request_shutdown()
    assert blocked_events == ["check"]
    assert not blocked_history.closed and not blocked_core04.closed

    # A later resource refusal must not replay already completed shutdown
    # actions; after the blocker is resolved, retry resumes at that closer.
    retry_events = []
    retry_lifecycle = SessionLifecycleCoordinator()
    retry_lifecycle.add_check("preflight", lambda: retry_events.append("check") or True)
    close_calls = {"resources": 0}

    def close_resource_once_ready():
        close_calls["resources"] += 1
        retry_events.append("close-resource")
        return close_calls["resources"] > 1

    retry_lifecycle.add_closer("resource-owner", close_resource_once_ready)

    class _RetryShutdownBridgeProbe(_ShutdownBridgeProbe):
        def shutdown(self):
            retry_events.append(self.name + ".shutdown")
            self.closed = True

        def waitForShutdown(self, _timeout):
            self.shutdown()
            return True

    retry_history = _RetryShutdownBridgeProbe("retry-history")
    retry_core04 = _RetryShutdownBridgeProbe("retry-core04")
    pause_calls = []
    begin_calls = []
    retry_shutdown = DeferredDeviceShutdown(
        _AppProbe(), history_bridge=retry_history, device_core04_bridge=retry_core04,
        preflight=lambda: retry_lifecycle.prepare_close().success,
        pause_sampling=lambda: pause_calls.append("pause"),
        begin_resource_shutdown=lambda: begin_calls.append("begin"),
        resources_ready=lambda: True,
        close_resources=lambda: retry_lifecycle.close().success,
    )
    assert retry_shutdown.request_shutdown()
    retry_shutdown._poll()
    assert retry_shutdown.state == "cleanup_failed"
    assert pause_calls == ["pause"] and begin_calls == ["begin"]
    assert retry_history.closed and retry_core04.closed
    assert retry_shutdown.request_shutdown()
    retry_shutdown._poll()
    assert retry_shutdown.complete
    assert pause_calls == ["pause"] and begin_calls == ["begin"]
    assert retry_events.count("retry-history.shutdown") == 1
    assert retry_events.count("retry-core04.shutdown") == 1
    assert retry_events.count("close-resource") == 2


def test_workspace_target_rows_use_aligned_order_identity_and_state_columns():
    source = (APP_ROOT / "qml/pages/WorkspaceCorePage.qml").read_text(encoding="utf-8")
    for object_name in (
        "coreTargetOrder_", "coreTargetName_", "coreTargetIdentity_", "coreTargetState_",
        "moveWorkspaceTargetUp_", "moveWorkspaceTargetDown_", "removeWorkspaceTarget_",
    ):
        assert f'objectName: "{object_name}"' in source
    assert "Layout.preferredWidth: 26" in source
    assert "Layout.preferredWidth: 64" in source
    assert 'text: modelData.target_type + " · 编号 " + modelData.target_id' in source
    assert 'modelData.state === "available" ? "可用"' in source
    assert "登记目标缺失" not in source
    assert 'text: (workspaceCore.userApplicationLabEnabled ? (index + 1) + ". " : "")' not in source


def _formal_app(qapp, directory: Path, initial_name: str, target_name: str,
                width: int = 900, height: int = 650, *, favorite_store=None,
                file_search=None, device_monitor=None, theme="light", density="standard"):
    from super_brain.automation import WorkspaceService
    from super_brain.quick_commands import BuiltinCommandProvider, QuickCommandService
    from super_brain.storage import LocalStore
    from super_brain.tasking import TaskService
    from command_nav_bridge import CommandNavigationBridge
    from domain.command_navigation import CommandNavigation
    from domain.ui_feature_commands import StableUiFeatureCommandProvider
    from domain.workspace_core import WorkspaceEditor, WorkspaceRepository
    from plan_preview_bridge import PlanPreviewBridge
    from shell_bridge import ShellBridge
    from workspace_core_bridge import WorkspaceCoreBridge
    from workspace_history_bridge import WorkspaceHistoryBridge

    store = LocalStore(directory / "formal-app.sqlite3")
    tasks = TaskService(store, sample_interval_seconds=10)
    workspace_service = WorkspaceService(tasks)
    initial_id = workspace_service.create_workspace(initial_name, "合成导航用；不执行目标", [])
    target_id = workspace_service.create_workspace(target_name, "合成导航用；不执行目标", [])
    repository = WorkspaceRepository(store, workspace_service)
    editor = WorkspaceEditor(repository)
    assert editor.select_workspace(initial_id)
    workspace_core = WorkspaceCoreBridge(editor, tasks=tasks)
    shell = ShellBridge("isolated_workspace")
    workspace_core.install_navigation_guard(shell)
    navigator = CommandNavigation(
        QuickCommandService(tasks, providers=(
            BuiltinCommandProvider(tasks), StableUiFeatureCommandProvider(),
        )), repository, editor,
    )
    command_nav = CommandNavigationBridge(navigator, workspace_core, shell)
    workspace_history = WorkspaceHistoryBridge()
    plan_preview = PlanPreviewBridge()

    engine = QQmlApplicationEngine()
    warnings = []
    engine.warnings.connect(lambda errors: warnings.extend(error.toString() for error in errors))
    context = engine.rootContext()
    preferences = {
        "theme": str(theme), "density": str(density),
        "openPaletteShortcutSequences": ["Ctrl+K"], "closePaletteShortcut": "Escape",
    }
    engine._retained_context_objects = (
        store, tasks, workspace_service, repository, editor, workspace_core,
        shell, navigator, command_nav, workspace_history, plan_preview,
        favorite_store, file_search, device_monitor, preferences,
    )
    for key, value in (
        ("shell", shell), ("workspaceCore", workspace_core),
        ("workspaceHistory", workspace_history), ("planPreview", plan_preview),
        ("commandNav", command_nav), ("preferences", preferences),
    ):
        context.setContextProperty(key, value)
    if favorite_store is not None:
        context.setContextProperty("favoritesStore", favorite_store)
    if file_search is not None:
        context.setContextProperty("fileSearch", file_search)
    if device_monitor is not None:
        context.setContextProperty("deviceMonitor", device_monitor)
    engine.addImportPath(str(APP_ROOT / "qml"))
    engine.load((APP_ROOT / "qml" / "App.qml").as_uri())
    assert engine.rootObjects(), "正式 App.qml 未能创建窗口: " + " | ".join(warnings)
    window = engine.rootObjects()[0]
    window.setWidth(width)
    window.setHeight(height)
    window.show()
    QCoreApplication.processEvents()
    return {
        "engine": engine, "window": window, "warnings": warnings,
        "store": store, "workspace_core": workspace_core,
        "shell": shell, "command_nav": command_nav,
        "initial_id": initial_id, "target_id": target_id,
    }


def _sqlite_table_counts(store):
    names = [row[0] for row in store.connection.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
    )]
    return {name: int(store.connection.execute(
        f'SELECT COUNT(*) FROM "{name}"'
    ).fetchone()[0]) for name in names}


def _mouse_click_item(window, item):
    point = item.mapToScene(QPointF(item.width() / 2, item.height() / 2))
    QTest.mouseClick(window, Qt.LeftButton, Qt.NoModifier,
                     QPoint(round(point.x()), round(point.y())))
    QCoreApplication.processEvents()


@pytest.mark.parametrize("window_size", (900, 1366))
def test_formal_home_pocket_is_symmetric_and_routes_once_without_writes(qapp, tmp_path, window_size):
    initial_height = 768 if window_size == 1366 else 650
    state = _formal_app(
        qapp, tmp_path, "口袋起始空间", "口袋目标空间",
        width=window_size, height=initial_height,
    )
    try:
        window = state["window"]
        assert int(window.width()) == window_size
        assert int(window.height()) == initial_height
        home_qml = (APP_ROOT / "qml/pages/HomePage.qml").read_text(encoding="utf-8")
        assert 'Accessible.name: "本机工作台"' in home_qml
        assert 'text: "本机工作台"' not in home_qml
        pocket_routes = (
            ("homePocketWork", "workspace", "homePocketKnowledge"),
            ("homePocketKnowledge", "personal-knowledge", "homePocketAutomation"),
            ("homePocketAutomation", "automation", "homePocketTools"),
            ("homePocketTools", "device", None),
        )
        for button_name, route, next_button_name in pocket_routes:
            start = home_qml.index(f'objectName: "{button_name}"')
            end = home_qml.index(f'objectName: "{next_button_name}"', start) if next_button_name else len(home_qml)
            assert f'onClicked: root.navigate("{route}")' in home_qml[start:end], (
                f"{button_name} 路由合同发生变化"
            )

        for viewport_width, viewport_height in ((900, 650), (1366, 768), (1920, 1080)):
            window.setWidth(viewport_width)
            window.setHeight(viewport_height)
            QCoreApplication.processEvents()
            buttons = [_find(window, name) for name in (
                "homePocketWork", "homePocketKnowledge", "homePocketAutomation", "homePocketTools",
            )]
            sizes = {(round(button.width()), round(button.height())) for button in buttons}
            assert len(sizes) == 1, f"{viewport_width} 四向入口尺寸不一致: {sizes}"
            work, knowledge, automation, tools = buttons
            assert round(work.x()) == round(tools.x()), f"{viewport_width} 上下入口未对齐同一垂直轴"
            assert round(knowledge.y()) == round(automation.y()), f"{viewport_width} 左右入口未对齐同一水平轴"

            grid = _find(window, "homePocketGrid")
            card = _find(window, "homeFourDimensionalPocket")
            center = _find(window, "homePocketCenter")
            illustration = _find(window, "homePocketIllustration")
            assert grid.width() <= card.width(), f"{viewport_width} 布局超出卡片内容宽度"
            grid_center_x = grid.mapToItem(card, QPointF(grid.width() / 2, 0)).x()
            assert abs(grid_center_x - card.width() / 2) <= 1, (
                f"{viewport_width} 四次元口袋未在卡片内居中"
            )
            assert round(center.width()) == 96 and round(center.height()) == 96, (
                f"{viewport_width} 中心口袋图形未按96逻辑像素布局"
            )
            assert round(illustration.width()) == 96 and round(illustration.height()) == 96
            assert not bool(center.property("clip")), "中心插画容器不得裁切图形"

            center_origin = center.mapToItem(grid, QPointF(0, 0))
            center_bounds = (
                center_origin.x(), center_origin.y(),
                center_origin.x() + center.width(), center_origin.y() + center.height(),
            )
            for button in buttons:
                button_origin = button.mapToItem(grid, QPointF(0, 0))
                button_bounds = (
                    button_origin.x(), button_origin.y(),
                    button_origin.x() + button.width(), button_origin.y() + button.height(),
                )
                overlaps = (
                    max(center_bounds[0], button_bounds[0]) < min(center_bounds[2], button_bounds[2]) - 0.5
                    and max(center_bounds[1], button_bounds[1]) < min(center_bounds[3], button_bounds[3]) - 0.5
                )
                assert not overlaps, f"{viewport_width} 中心图形覆盖了四向入口"

        window.setWidth(window_size)
        window.setHeight(initial_height)
        QCoreApplication.processEvents()
        summary = _find(window, "homeWorkspaceSummary")
        continue_button = _find(window, "homeContinueWorkspace")
        summary_origin = summary.mapToItem(window.contentItem(), QPointF(0, 0))
        button_origin = continue_button.mapToItem(window.contentItem(), QPointF(0, 0))
        assert summary_origin.x() + summary.width() <= button_origin.x() + 1, (
            "工作空间状态与继续入口在同一行时不得重叠"
        )

        routes = []
        state["shell"].currentPageChanged.connect(
            lambda: routes.append(state["shell"].currentPage)
        )
        before = _sqlite_table_counts(state["store"])
        _mouse_click_item(window, _find(window, "homePocketIllustration"))
        assert state["shell"].currentPage == "home", "中心口袋图形不应新增点击导航"
        assert routes == [], f"中心图形触发了导航: {routes}"
        assert _sqlite_table_counts(state["store"]) == before, "中心图形点击产生了业务数据写入"
        for button_name, expected_page in (
            ("homePocketKnowledge", "personal-knowledge"),
            ("homePocketAutomation", "automation"),
            ("homePocketTools", "device"),
        ):
            assert state["shell"].navigate("home")
            QCoreApplication.processEvents()
            routes.clear()
            _mouse_click_item(window, _find(window, button_name))
            assert state["shell"].currentPage == expected_page, (
                f"{button_name} 应导航至 {expected_page}，实际为 {state['shell'].currentPage}"
            )
            assert routes == [expected_page], f"{button_name} 触发了重复或错误导航: {routes}"
            assert _sqlite_table_counts(state["store"]) == before, (
                f"{button_name} 单纯导航产生了业务数据写入"
            )
        assert not any("TypeError" in warning for warning in state["warnings"]), state["warnings"]

        assert state["shell"].navigate("home")
        QCoreApplication.processEvents()
        context = state["engine"].rootContext()
        for name in ("workspaceHistory", "scenarioInsight", "commandNav"):
            context.setContextProperty(name, None)
        QCoreApplication.processEvents()
        assert not any("TypeError" in warning or "Cannot read property" in warning
                       for warning in state["warnings"]), state["warnings"]
        loader = _find(state["window"], "pageLoader")
        context.setContextProperty("shell", None)
        QCoreApplication.processEvents()
        assert not any("TypeError" in warning or "Cannot read property" in warning
                       for warning in state["warnings"]), state["warnings"]
        assert not state["window"].close(), "外壳状态未知时必须暂缓关闭"
        QCoreApplication.processEvents()
        assert state["window"].isVisible()
        assert "暂缓" in str(state["window"].property("shutdownStatus"))
        context.setContextProperty("shell", state["shell"])
        QCoreApplication.processEvents()
        assert state["window"].close()
        QCoreApplication.processEvents()
        assert not bool(loader.property("active")), "关闭获准后业务页面仍保持加载"
        assert not any("TypeError" in warning or "Cannot read property" in warning
                       for warning in state["warnings"]), state["warnings"]
    finally:
        _close(state["engine"], state["window"])
        state["workspace_core"].close()
        state["store"].close()


def test_formal_ctrl_k_mouse_candidate_navigates_once_without_execution_writes(qapp, tmp_path):
    state = _formal_app(qapp, tmp_path, "命令起始空间", "命令面板精确目标")
    try:
        command_nav = state["command_nav"]
        shell = state["shell"]
        command_nav.openPalette("home")
        command_nav.updateQuery("命令面板精确目标")
        QCoreApplication.processEvents()
        assert command_nav.resultCount == 1
        target = command_nav.navigator.results[0]
        assert target.workspace_id == state["target_id"]
        candidate = _find(state["window"], "commandResult_0")
        before = _sqlite_table_counts(state["store"])
        navigations = []
        shell.currentPageChanged.connect(lambda: navigations.append(shell.currentPage))
        _mouse_click_item(state["window"], candidate)
        assert command_nav.selectedIndex == 0, "鼠标点击应仅明确选择结果"
        assert shell.currentPage == "home", "选择结果本身不得导航或执行"
        _find(state["window"], "commandSearchInput").forceActiveFocus(Qt.OtherFocusReason)
        QCoreApplication.processEvents()
        QTest.keyClick(state["window"], Qt.Key_Return)
        QCoreApplication.processEvents()
        assert shell.currentPage == "workspace"
        assert navigations == ["workspace"], f"候选点击重复导航: {navigations}"
        assert state["workspace_core"].selectedId == state["target_id"]
        assert not command_nav.paletteOpen
        assert _sqlite_table_counts(state["store"]) == before, "候选点击产生了任务或审计写入"
        assert not any("TypeError" in warning for warning in state["warnings"]), state["warnings"]
    finally:
        _close(state["engine"], state["window"])
        state["workspace_core"].close()
        state["store"].close()


@pytest.mark.parametrize("theme,density", (
    ("light", "standard"), ("light", "compact"),
    ("dark", "standard"), ("dark", "compact"),
), ids=("sky-standard", "sky-compact", "night-standard", "night-compact"))
def test_formal_button_states_use_readable_rendered_tokens(qapp, tmp_path, theme, density):
    engine = QQmlApplicationEngine()
    context = engine.rootContext()
    context.setContextProperty("requestedThemeMode", theme)
    context.setContextProperty("requestedDensityMode", density)
    engine.addImportPath(str(APP_ROOT / "qml"))
    source = '''\
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"
import "theme" as Theme
Window {
    id: root
    width: 520; height: 270; visible: true
    property int activationCount: 0
    color: Theme.Palette.canvas
    property color expectedDisabledText: Theme.Palette.textSubtle
    property color expectedPrimaryFill: Theme.Palette.primary
    property color expectedPrimaryText: Theme.Palette.primaryText
    function applyAppearance() {
        Theme.Palette.themeMode = requestedThemeMode
        Theme.Palette.densityMode = requestedDensityMode
    }
    Component.onCompleted: applyAppearance()
    ColumnLayout {
        anchors.centerIn: parent
        spacing: 12
        RowLayout {
            Layout.alignment: Qt.AlignHCenter
            spacing: 16
            ZDButton { objectName: "renderedPrimary"; text: "主要操作"; highlighted: true; Layout.preferredWidth: 190; onClicked: root.activationCount += 1 }
            ZDButton { objectName: "renderedDanger"; text: "删除"; tone: "danger"; highlighted: true; Layout.preferredWidth: 130; onClicked: root.activationCount += 1 }
        }
        RowLayout {
            Layout.alignment: Qt.AlignHCenter
            spacing: 12
            ZDTextField { objectName: "renderedTextField"; placeholderText: "输入名称"; Layout.preferredWidth: 190 }
            ZDComboBox { objectName: "renderedComboBox"; model: ["设备", "工作流"]; Layout.preferredWidth: 190 }
        }
        ZDButton { objectName: "renderedExplicitSecondary"; visible: false; text: "次级"; tone: "secondary"; highlighted: true }
    }
}
'''
    component = QQmlComponent(engine)
    component.setData(source.encode("utf-8"), QUrl.fromLocalFile(str(APP_ROOT / "qml" / "formal-theme-state-test.qml")))
    window = component.create()
    assert window is not None, "正式主题按钮状态样板加载失败: " + " | ".join(
        error.toString() for error in component.errors()
    )
    engine._retained_test_window = window
    window.show()
    QCoreApplication.processEvents()

    def luminance(color):
        channels = [color.redF(), color.greenF(), color.blueF()]
        linear = [value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4
                  for value in channels]
        return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]

    def ratio(foreground, background):
        first, second = luminance(foreground), luminance(background)
        return (max(first, second) + 0.05) / (min(first, second) + 0.05)

    def rendered_colors(button):
        label = _find(button, "zdButtonLabel")
        background = _find(button, "zdButtonBackground")
        return QColor(label.property("color")), QColor(background.property("color")), background

    try:
        primary = _find(window, "renderedPrimary")
        danger = _find(window, "renderedDanger")
        expected_height = 32 if density == "compact" else 36
        controls = [
            primary, danger,
            _find(window, "renderedTextField"),
            _find(window, "renderedComboBox"),
        ]
        text_field, combo_box = controls[2], controls[3]
        expected_primary_fill = QColor(window.property("expectedPrimaryFill"))
        expected_primary_text = QColor(window.property("expectedPrimaryText"))
        primary_foreground, primary_background, _shape = rendered_colors(primary)
        assert bool(primary.property("highlighted"))
        assert primary_background == expected_primary_fill
        assert primary_foreground == expected_primary_text
        danger_foreground, danger_background, _shape = rendered_colors(danger)
        assert danger_background != expected_primary_fill, "explicit danger tone was overridden by highlighted"
        secondary = _find(window, "renderedExplicitSecondary")
        _secondary_foreground, secondary_background, _secondary_shape = rendered_colors(secondary)
        assert secondary_background != expected_primary_fill, "explicit secondary tone was overridden by highlighted"
        for control in controls:
            assert round(control.property("implicitHeight")) == expected_height
            assert round(control.property("height")) == expected_height
        for button in (primary, danger):
            foreground, background, _shape = rendered_colors(button)
            assert ratio(foreground, background) >= 4.5, (
                f"{theme}/{density} normal label contrast below 4.5:1"
            )

        normal_foreground, normal_background, _shape = rendered_colors(primary)
        # Offscreen Qt does not consistently deliver pointer-hover events. The
        # component exposes a render-only preview hook that exercises the same
        # production color binding without pretending this is visible GUI input.
        primary.setProperty("visualHoverPreview", True)
        QCoreApplication.processEvents()
        assert bool(primary.property("visualHoverPreview"))
        hover_foreground, hover_background, _shape = rendered_colors(primary)
        assert ratio(hover_foreground, hover_background) >= 4.5
        assert hover_background != normal_background, "悬停未产生实际渲染变化"
        primary.setProperty("visualHoverPreview", False)
        QCoreApplication.processEvents()

        primary_point = primary.mapToScene(QPointF(primary.width() / 2, primary.height() / 2))

        QTest.mousePress(window, Qt.LeftButton, Qt.NoModifier,
                         QPoint(round(primary_point.x()), round(primary_point.y())))
        QCoreApplication.processEvents()
        assert bool(primary.property("down")), "Qt 原生按下状态未触发"
        pressed_foreground, pressed_background, _shape = rendered_colors(primary)
        assert ratio(pressed_foreground, pressed_background) >= 4.5
        assert pressed_background != hover_background, "按下未产生实际渲染变化"
        QTest.mouseRelease(window, Qt.LeftButton, Qt.NoModifier,
                           QPoint(round(primary_point.x()), round(primary_point.y())))
        assert int(window.property("activationCount")) == 1, "鼠标按下/抬起应只激活一次"
        for key in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            primary.forceActiveFocus(Qt.OtherFocusReason)
            QCoreApplication.processEvents()
            before = int(window.property("activationCount"))
            QTest.keyClick(window, key)
            QCoreApplication.processEvents()
            assert int(window.property("activationCount")) == before + 1, (
                f"键码 {int(key)} 必须恰好激活一次"
            )

        danger.forceActiveFocus(Qt.OtherFocusReason)
        QTest.keyClick(window, Qt.Key_Tab)
        QCoreApplication.processEvents()
        assert bool(text_field.property("activeFocus")), "Tab 应从危险按钮到达输入框"
        QTest.keyClick(window, Qt.Key_Tab)
        QCoreApplication.processEvents()
        assert bool(combo_box.property("activeFocus")), "Tab 应从输入框到达下拉框"
        QTest.keyClick(window, Qt.Key_Tab)
        QCoreApplication.processEvents()
        assert bool(primary.property("activeFocus")), "键盘焦点未到达按钮"
        assert bool(primary.property("visualFocus")), "键盘焦点环状态未触发"
        assert 'Accessible.name: accessibleLabel.length ? accessibleLabel : text' in (APP_ROOT / "qml/components/ZDButton.qml").read_text(encoding="utf-8")
        _focus_foreground, focus_background, focus_shape = rendered_colors(primary)
        focus_border = QColor(focus_shape.property("border.color"))
        assert ratio(focus_border, focus_background) >= 3.0, "焦点边界对比度低于3:1"

        primary.setProperty("enabled", False)
        QCoreApplication.processEvents()
        disabled_foreground, disabled_fill, disabled_shape = rendered_colors(primary)
        assert disabled_foreground == QColor(window.property("expectedDisabledText"))
        alpha = float(disabled_shape.property("opacity"))
        canvas = QColor(window.property("color"))
        composite = QColor(
            round(disabled_fill.red() * alpha + canvas.red() * (1 - alpha)),
            round(disabled_fill.green() * alpha + canvas.green() * (1 - alpha)),
            round(disabled_fill.blue() * alpha + canvas.blue() * (1 - alpha)),
        )
        assert ratio(disabled_foreground, composite) >= 4.5, "禁用文字对比度低于4.5:1"
    finally:
        window.close()
        engine.deleteLater()
        QCoreApplication.processEvents()

    # Also inspect the actual formal page's highlighted save button, rather
    # than relying only on a component constructed with an explicit tone.
    formal = _formal_app(
        qapp, tmp_path / f"formal-button-{theme}-{density}",
        "button-initial", "button-target", theme=theme, density=density,
    )
    try:
        formal["shell"].navigate("workspace")
        QCoreApplication.processEvents()
        _type_ascii_qquick(
            formal["window"], _find(formal["window"], "coreWorkspaceDescriptionInput"),
            "button-style-draft",
        )
        QCoreApplication.processEvents()
        save_button = _find(formal["window"], "saveCoreWorkspace")
        assert bool(save_button.property("highlighted"))
        assert bool(save_button.property("enabled")), "有效脏草稿的保存按钮应处于启用状态"
        foreground, background, _shape = rendered_colors(save_button)
        assert background == expected_primary_fill
        assert foreground == expected_primary_text
    finally:
        _close(formal["engine"], formal["window"])
        formal["workspace_core"].close()
        formal["store"].close()
