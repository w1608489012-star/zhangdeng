"""Reviewed offscreen regressions for five SKILL-VISIBLE-UAT01 defects.

The fixture uses only temporary SQLite sessions and the fixed synthetic targets
created by the existing skill lab. No application, workflow, or file operation
is executed. Tests are authorized only through the EE01 named-scope runner.
"""
from __future__ import annotations

import os
import hashlib
from pathlib import Path
import sys

import pytest

from PySide6.QtCore import QCoreApplication, QObject, QPointF, Qt, QUrl
from PySide6.QtGui import QColor, QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine, QQmlComponent
from PySide6.QtQuickControls2 import QQuickStyle
from PySide6.QtTest import QTest

APP_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = APP_ROOT.parents[1]
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))
if str(REPOSITORY_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT / "src"))

from domain.personal_skill_lab import PersonalSkillLabAdapter
from personal_skill_bridge import PersonalSkillBridge
from workspace_core_bridge import create_isolated_bridge

QML_SOURCE_SHA256 = {
    # Updated after reviewing the persistent workspace binding/search/sort additions
    # introduced after the visible-UAT fix; the other four reviewed UI blobs match.
    "v2/app/qml/pages/PersonalSkillsPage.qml": "560de199de46e735acc1cbda2b39b01cbed7964f0ec9a8c7346ecbe621c23f84",
    "v2/app/qml/components/SectionCard.qml": "195210ce1d7f945f6460ab9fe24e19c813e816343bd3d9a52172a01023ab9bce",
    "v2/app/qml/components/StatusNotice.qml": "fffb7fd6df92b0b9cf58125aedffeaace7325feede78302da46b6fa59ad936e9",
    "v2/app/qml/theme/Palette.qml": "d6c2a44e362e6011517263ae5c61042a6138231d887694b5a3e13143ecf4c916",
    "v2/app/qml/theme/qmldir": "3a335594340ee0692947946d7c802146fef98807a328df70dba555a897ead807",
}


def _assert_qml_source_identity():
    for relative, expected in QML_SOURCE_SHA256.items():
        source = (REPOSITORY_ROOT / relative).read_text(encoding="utf-8")
        actual = hashlib.sha256(source.encode("utf-8")).hexdigest()
        assert actual == expected, f"reviewed QML source changed: {relative}"


@pytest.fixture(scope="module", autouse=True)
def qapp():
    assert os.environ.get("QT_QPA_PLATFORM") == "offscreen"
    assert os.environ.get("QT_QUICK_BACKEND") == "software"
    QQuickStyle.setStyle("Basic")
    return QGuiApplication.instance() or QGuiApplication([])


@pytest.fixture
def skill_session(qapp):
    core = create_isolated_bridge(REPOSITORY_ROOT)
    adapter = PersonalSkillLabAdapter.create_isolated(core)
    bridge = PersonalSkillBridge(adapter)
    try:
        yield core, adapter, bridge
    finally:
        core.close()


def _qml_window(adapter, bridge, width=1000, height=760):
    _assert_qml_source_identity()
    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty("personalSkills", bridge)
    engine.addImportPath(str(APP_ROOT / "qml"))
    source = f'''\
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Window
import "pages"
Window {{
    id: testWindow
    objectName: "skillVisibleFix01Window"
    width: {int(width)}
    height: {int(height)}
    visible: true
    property bool showSkills: true
    ColumnLayout {{
        anchors.fill: parent
        Button {{
            objectName: "leaveSkillPage"
            text: "离开技能页"
            visible: testWindow.showSkills
            onClicked: testWindow.showSkills = false
        }}
        Button {{
            objectName: "returnSkillPage"
            text: "返回技能页"
            visible: !testWindow.showSkills
            onClicked: testWindow.showSkills = true
        }}
        Loader {{
            objectName: "skillPageLoader"
            Layout.fillWidth: true
            Layout.fillHeight: true
            sourceComponent: testWindow.showSkills ? skillsPage : blankPage
        }}
    }}
    Component {{ id: skillsPage; PersonalSkillsPage {{ }} }}
    Component {{ id: blankPage; Item {{ objectName: "blankRoute" }} }}
}}
'''
    component = QQmlComponent(engine)
    component.setData(source.encode("utf-8"), QUrl.fromLocalFile(str(APP_ROOT / "qml" / "skill-visible-fix01-test.qml")))
    window = component.create()
    if window is None:
        errors = " | ".join(error.toString() for error in component.errors())
        engine.deleteLater()
        raise AssertionError("QML load failed: " + errors)
    QCoreApplication.processEvents()
    QTest.qWait(25)
    return engine, component, window


def _walk(root):
    stack = [root.contentItem() if callable(getattr(root, "contentItem", None)) else root]
    while stack:
        item = stack.pop()
        yield item
        children = getattr(item, "childItems", None)
        if callable(children):
            stack.extend(children())


def _find(root, name):
    matches = list(root.findChildren(QObject, name)) if callable(getattr(root, "findChildren", None)) else []
    matches.extend(item for item in _walk(root) if item.objectName() == name and item not in matches)
    assert matches, f"QML item not found: {name}"
    visible = [item for item in matches if bool(item.property("visible"))]
    return visible[0] if visible else matches[0]


def _find_within(root, name):
    stack = [root]
    while stack:
        item = stack.pop()
        if item.objectName() == name:
            return item
        children = getattr(item, "childItems", None)
        if callable(children):
            stack.extend(children())
    raise AssertionError(f"QML child not found: {name}")


def _select_card(window, card_name):
    card_list = _find(window, "personalSkillCardList")
    rows = list(card_list.property("model"))
    index = next(i for i, row in enumerate(rows) if row["name"] == card_name)
    card_list.setProperty("contentY", index * 78)
    QCoreApplication.processEvents()
    QTest.qWait(10)
    delegates = [item for item in _walk(window) if item.objectName() == "skillCardDelegate"]
    match = next(item for item in delegates if item.property("skillCardName") == card_name)
    match.click()
    QCoreApplication.processEvents()
    QTest.qWait(15)
    return match


def _workspace_skill(adapter, name="合成工作空间技能卡"):
    target = next(row for row in adapter.target_choices if row["available"])
    assert adapter.create_card(name, "仅供隔离 UI 回归", [str(target["token"])])
    token = adapter.selected_token
    assert adapter.set_enabled(token, True)
    return next(row for row in adapter.cards if row["token"] == adapter.selected_token)


def _device_skill(adapter, name="设备整理技能卡"):
    assert adapter.create_workflow_card("device_info", name, "固定模板，只供 UI 回归")
    token = adapter.selected_token
    assert adapter.set_enabled(token, True)
    return next(row for row in adapter.cards if row["token"] == adapter.selected_token)


def _approval_skill(adapter, name="工作空间审批技能卡", approval_prompt="请检查隔离配置。"):
    target = next(row for row in adapter.target_choices if row["available"])
    target_ref = adapter._target_token_to_ref[str(target["token"])]
    workspace_id = adapter._service.workspaces.create_workspace(
        name + "合成目标", "仅供隔离 UI 回归",
        [(target_ref.target_type, target_ref.target_id)],
    )
    assert adapter.refresh()
    workspace = next(
        row for row in adapter.workspace_choices
        if adapter._workspace_token_to_ref[str(row["token"])].workspace_id == workspace_id
    )
    assert adapter.create_workflow_card(
        "workspace_approval", name, "固定审批模板，只供 UI 回归",
        approval_prompt, [str(workspace["token"])],
    )
    token = adapter.selected_token
    assert adapter.set_enabled(token, True)
    row = next(row for row in adapter.cards if row["token"] == adapter.selected_token)
    return row, str(workspace["token"])


def _database_counts(core):
    connection = core.tasks.store.connection
    names = (
        "workspaces", "workspace_items", "workflows", "workflow_versions",
        "workflow_config_events", "tasks", "workspace_runs", "workflow_runs",
    )
    return tuple(int(connection.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]) for name in names)


def _contrast(foreground: QColor, background: QColor) -> float:
    def luminance(color):
        values = [color.redF(), color.greenF(), color.blueF()]
        linear = [value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4 for value in values]
        return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]

    first, second = sorted((luminance(foreground), luminance(background)), reverse=True)
    return (first + 0.05) / (second + 0.05)


def test_preview_button_return_enter_and_space_each_open_one_cancelable_preview(skill_session, monkeypatch):
    core, adapter, bridge = skill_session
    card = _workspace_skill(adapter, "键盘预览卡")
    bridge.changed.emit()
    engine, _component, window = _qml_window(adapter, bridge)
    try:
        _select_card(window, card["name"])
        _find(window, "skillOutputName").setProperty("text", "只预览不生成")
        QCoreApplication.processEvents()
        preview_button = _find(window, "previewPersonalSkill")
        assert bool(preview_button.property("enabled"))
        preview_button.forceActiveFocus()
        QCoreApplication.processEvents()
        assert bool(preview_button.property("activeFocus"))

        calls = []
        original = adapter.prepare_invocation

        def counted_prepare(*args, **kwargs):
            calls.append(args)
            return original(*args, **kwargs)

        monkeypatch.setattr(adapter, "prepare_invocation", counted_prepare)
        before = _database_counts(core)
        outcomes = {}
        for name, key in (("Return", Qt.Key_Return), ("Keypad Enter", Qt.Key_Enter), ("Space", Qt.Key_Space)):
            count_before = len(calls)
            preview_button.forceActiveFocus()
            QCoreApplication.processEvents()
            assert bool(preview_button.property("activeFocus")), f"{name}: preview button did not regain focus"
            QTest.keyClick(window, key)
            QCoreApplication.processEvents()
            QTest.qWait(15)
            dialog = _find(window, "skillInvocationConfirmation")
            outcomes[name] = {
                "opened": bool(dialog.property("visible")),
                "prepare_calls": len(calls) - count_before,
            }
            if bool(dialog.property("visible")):
                QTest.keyClick(window, Qt.Key_Escape)
                QCoreApplication.processEvents()
                QTest.qWait(15)
            outcomes[name]["closed_by_escape"] = not bool(dialog.property("visible"))
            outcomes[name]["no_pending_preview"] = not bool(adapter.preview)
        after = _database_counts(core)
        assert outcomes == {
            "Return": {"opened": True, "prepare_calls": 1, "closed_by_escape": True, "no_pending_preview": True},
            "Keypad Enter": {"opened": True, "prepare_calls": 1, "closed_by_escape": True, "no_pending_preview": True},
            "Space": {"opened": True, "prepare_calls": 1, "closed_by_escape": True, "no_pending_preview": True},
        }, f"observed key behavior: {outcomes}"
        assert after == before
    finally:
        window.close()
        engine.deleteLater()
        QCoreApplication.processEvents()


def test_action_controls_fit_narrow_and_wide_skill_details_without_horizontal_scroll(skill_session):
    _core, adapter, bridge = skill_session
    long_name = "较长技能卡名称用于窗口换行验收" * 2
    long_prompt = ("请核对隔离工作空间配置和审批说明，再决定是否继续。" * 20)[:300]
    card, workspace_token = _approval_skill(adapter, long_name, long_prompt)
    bridge.changed.emit()
    for width, height in ((900, 650), (1366, 768)):
        engine, _component, window = _qml_window(adapter, bridge, width, height)
        try:
            _select_card(window, card["name"])
            _find(window, "skillOutputName").setProperty("text", "布局预览配置")
            choices = list(adapter.workspace_choices)
            selected_index = next(i for i, row in enumerate(choices) if row["token"] == workspace_token)
            _find(window, "workflowWorkspaceChoice").setProperty("currentIndex", selected_index)
            QCoreApplication.processEvents()
            details = _find(window, "skillCardDetailsPanel")
            names = ("skillOutputName", "workflowWorkspaceChoice", "previewPersonalSkill", "deletePersonalSkill")
            geometry = {}
            for name in names:
                item = _find(window, name)
                if not bool(item.property("visible")):
                    continue
                origin = item.mapToItem(details, QPointF(0, 0))
                geometry[name] = (round(origin.x(), 1), round(item.width(), 1), round(details.width(), 1))
                assert origin.x() >= -1, f"{width}x{height}: {name} begins outside the details panel"
                assert origin.x() + item.width() <= details.width() + 1, (
                    f"{width}x{height}: {name} is horizontally clipped: {geometry[name]}"
                )
            assert set(geometry) == set(names), f"{width}x{height}: missing visible controls: {geometry}"
            _find(window, "editPersonalSkill").click()
            QCoreApplication.processEvents()
            prompt = _find(window, "skillApprovalPrompt")
            save = _find(window, "savePersonalSkill")
            assert bool(prompt.property("visible")) and len(str(prompt.property("text"))) == 300
            assert bool(save.property("visible")) and bool(save.property("enabled"))
            save_origin = save.mapToItem(window.contentItem(), QPointF(0, 0))
            assert save_origin.x() >= 0 and save_origin.y() >= 0
            assert save_origin.x() + save.width() <= window.contentItem().width() + 1
            assert save_origin.y() + save.height() <= window.contentItem().height() + 1, (
                f"{width}x{height}: save operation left the reachable window area"
            )
            QTest.keyClick(window, Qt.Key_Escape)
            QCoreApplication.processEvents()
            assert not bool(_find(window, "personalSkillEditorDialog").property("visible"))
        finally:
            window.close()
            engine.deleteLater()
            QCoreApplication.processEvents()


def test_selection_survives_page_recreation_and_ordinary_refresh(skill_session):
    _core, adapter, bridge = skill_session
    card = _device_skill(adapter, "保留选择的设备卡")
    bridge.changed.emit()
    engine, _component, window = _qml_window(adapter, bridge)
    try:
        _select_card(window, card["name"])
        selected = str(adapter.selected_token)
        assert selected == card["token"]
        _find(window, "leaveSkillPage").click()
        QCoreApplication.processEvents()
        _find(window, "returnSkillPage").click()
        QCoreApplication.processEvents()
        QTest.qWait(20)
        assert _find(window, "skillSelectedName").property("text") == card["name"]
        assert adapter.selected_token == selected
        assert bridge.refresh("")
        QCoreApplication.processEvents()
        assert adapter.selected_token == selected, "ordinary refresh reset a still-valid selected card"
        assert _find(window, "skillSelectedName").property("text") == card["name"]
    finally:
        window.close()
        engine.deleteLater()
        QCoreApplication.processEvents()


def test_selection_falls_back_when_selected_version_or_permission_changes(skill_session):
    core, adapter, _bridge = skill_session
    card = _workspace_skill(adapter, "选择变化核验卡")
    token = str(card["token"])
    card_id, version = adapter._card_token_to_ref[token]
    current = adapter._service.get_card(card_id)
    assert adapter._service.update_card(
        card_id, version, "外部更新后的技能卡", "版本变化", current["template"], [],
    )
    assert adapter.refresh()
    assert adapter.selected_token != token
    assert adapter.selected_token in {str(row["token"]) for row in adapter.cards}
    assert token not in adapter._card_token_to_ref

    directory = next(
        row for row in adapter.target_choices
        if row["available"] and row["kind"] == "授权目录"
    )
    assert adapter.create_card("权限变化技能卡", "隔离授权目录", [str(directory["token"])])
    permission_token = adapter.selected_token
    permission_card_id, _permission_version = adapter._card_token_to_ref[permission_token]
    permission_card = adapter._service.get_card(permission_card_id)
    directory_id = int(permission_card["template"]["items"][0]["target_id"])
    core.tasks.set_file_directory_grant(
        directory_id, "filesystem.open_directory", "filesystem.open_directory", False,
    )
    assert adapter.refresh()
    assert adapter.selected_token != permission_token
    assert adapter.selected_token in {str(row["token"]) for row in adapter.cards}
    changed_card = next(row for row in adapter.cards if row["name"] == "权限变化技能卡")
    assert not changed_card["available"]


def test_switching_card_type_clears_call_inputs_but_same_card_refresh_keeps_them(skill_session):
    _core, adapter, bridge = skill_session
    device = _device_skill(adapter, "输入隔离设备卡")
    approval, workspace_token = _approval_skill(adapter, "输入隔离审批卡")
    workspace = _workspace_skill(adapter, "输入隔离工作空间卡")
    bridge.changed.emit()
    engine, _component, window = _qml_window(adapter, bridge)
    try:
        _select_card(window, device["name"])
        output = _find(window, "skillOutputName")
        output.setProperty("text", "设备配置名")
        choice = _find(window, "workflowWorkspaceChoice")
        choice.setProperty("currentIndex", 0)
        QCoreApplication.processEvents()

        _select_card(window, approval["name"])
        assert output.property("text") == "", "device template output name leaked into approval preview"
        assert choice.property("currentIndex") == -1, "previous workspace choice leaked into approval card"
        output.setProperty("text", "审批配置名")
        choices = list(adapter.workspace_choices)
        choice.setProperty("currentIndex", next(i for i, row in enumerate(choices) if row["token"] == workspace_token))
        QCoreApplication.processEvents()

        _select_card(window, workspace["name"])
        assert output.property("text") == "", "workflow output name leaked into workspace preview"
        assert choice.property("currentIndex") == -1
        output.setProperty("text", "当前工作空间名称")
        assert bridge.refresh(str(workspace["token"]))
        QCoreApplication.processEvents()
        assert output.property("text") == "当前工作空间名称", "same-card refresh discarded the active input"
    finally:
        window.close()
        engine.deleteLater()
        QCoreApplication.processEvents()


def test_actual_selected_card_colors_meet_contrast_and_keep_focus_and_disabled_states_distinct(skill_session):
    _core, adapter, bridge = skill_session
    card = _workspace_skill(adapter, "对比度验证技能卡")
    assert adapter.set_enabled(str(card["token"]), False)
    disabled = next(row for row in adapter.cards if row["token"] == adapter.selected_token)
    bridge.changed.emit()
    engine, _component, window = _qml_window(adapter, bridge)
    try:
        _select_card(window, disabled["name"])
        button = next(item for item in _walk(window) if item.objectName() == "skillCardDelegate"
                      and item.property("skillCardName") == disabled["name"])
        button.forceActiveFocus()
        QCoreApplication.processEvents()
        background = _find_within(button, "skillCardBackground")
        label = _find_within(button, "skillCardLabel")
        foreground = label.property("color")
        fill = background.property("color")
        assert isinstance(foreground, QColor) and isinstance(fill, QColor)
        ratio = _contrast(foreground, fill)
        assert ratio >= 4.5, f"rendered selected label contrast was {ratio:.2f}:1 ({foreground.name()} / {fill.name()})"
        assert bool(button.property("highlighted"))
        assert bool(button.property("activeFocus"))
        assert float(background.property("visibleBorderWidth")) >= 2
        focus_color = background.property("visibleBorderColor")
        assert isinstance(focus_color, QColor) and focus_color.name() != fill.name()
        assert bool(label.property("disabledCardText")), "disabled card text is not visually distinguished"
    finally:
        window.close()
        engine.deleteLater()
        QCoreApplication.processEvents()
