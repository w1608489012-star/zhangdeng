from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import tempfile
from datetime import datetime

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QObject, QPoint, QUrl, Qt, qVersion
from PySide6.QtQml import QQmlComponent
from PySide6.QtGui import QFont, QFontDatabase, QGuiApplication
from PySide6.QtQuick import QQuickView
from PySide6.QtTest import QTest


ROOT = Path(__file__).resolve().parents[4]
QML_ROOT = ROOT / "v2" / "app" / "qml"
COMPONENT = QML_ROOT / "components" / "ZDDateTimeFilterField.qml"
AUTOMATION_PAGE = QML_ROOT / "pages" / "AutomationPage.qml"


def click_item(view: QQuickView, item) -> None:
    point = item.mapToScene(item.boundingRect().center()).toPoint()
    QTest.mouseClick(view, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, point)
    QTest.qWait(20)


def visual_find(root, object_name: str):
    queue = [root] if root is not None else []
    while queue:
        item = queue.pop()
        if item.objectName() == object_name:
            return item
        if hasattr(item, "childItems"):
            queue.extend(item.childItems())
    return None


def main() -> int:
    app = QGuiApplication.instance() or QGuiApplication(["def14-qml-probe"])
    font_path = Path(r"C:\Windows\Fonts\msyh.ttc")
    font_id = QFontDatabase.addApplicationFont(str(font_path)) if font_path.is_file() else -1
    font_families = QFontDatabase.applicationFontFamilies(font_id) if font_id >= 0 else []
    selected_font = next((family for family in font_families if "YaHei" in family or "雅黑" in family),
                         font_families[0] if font_families else "")
    if selected_font:
        app.setFont(QFont(selected_font, 10))
    app.addLibraryPath(str(QML_ROOT))

    date_view = QQuickView()
    date_view.setResizeMode(QQuickView.ResizeMode.SizeRootObjectToView)
    date_view.setSource(QUrl.fromLocalFile(str(COMPONENT)))
    if date_view.status() != QQuickView.Status.Ready:
        raise RuntimeError("date component QML load failed: " + str(date_view.errors()))
    date_view.resize(470, 74)
    date_view.show()
    date_view.requestActivate()
    QTest.qWait(100)
    date_root = date_view.rootObject()
    date_root.setProperty("inputObjectName", "fileSearchModifiedAfterInput")
    accepted: list[str] = []
    date_root.valueAccepted.connect(accepted.append)
    calendar = visual_find(date_root, "fileSearchModifiedAfterInputCalendarButton")
    if calendar is None:
        raise RuntimeError("calendar button stable child identity not found")
    click_item(date_view, calendar)
    popup = date_root.findChild(QObject, "fileSearchModifiedAfterInputCalendarPopup")
    popup_opened = bool(popup and popup.property("visible"))
    today_key = datetime.now().astimezone().strftime("%Y-%m-%d")
    chosen = visual_find(popup.property("contentItem"), "fileSearchModifiedAfterInputDay" + today_key)
    if chosen is None:
        content = popup.property("contentItem")
        visual_names = []
        queue = [content] if content is not None else []
        while queue:
            item = queue.pop()
            name = item.objectName()
            if name:
                visual_names.append(name)
            queue.extend(item.childItems())
        child_names = [child.objectName() for child in popup.findChildren(QObject)
                       if child.objectName()] + visual_names
        raise RuntimeError(json.dumps({"today_key": today_key, "popup_opened": popup_opened,
                                       "calendar_visible": bool(calendar.isVisible()),
                                       "day_names": [name for name in child_names if "Day" in name][:50]},
                                      ensure_ascii=False))
    click_item(date_view, chosen)
    date_event_count = len(accepted)
    date_value = accepted[-1] if accepted else ""

    time_input = visual_find(date_root, "fileSearchModifiedAfterInput")
    if time_input is None:
        raise RuntimeError("time editor stable objectName not found")
    accepted.clear()
    time_input.forceActiveFocus()
    QTest.qWait(30)
    time_focus_before_keys = bool(time_input.property("activeFocus"))
    QTest.keyClick(date_view, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
    for key, modifiers in (
        (Qt.Key.Key_1, Qt.KeyboardModifier.NoModifier),
        (Qt.Key.Key_3, Qt.KeyboardModifier.NoModifier),
        (Qt.Key.Key_Colon, Qt.KeyboardModifier.ShiftModifier),
        (Qt.Key.Key_4, Qt.KeyboardModifier.NoModifier),
        (Qt.Key.Key_5, Qt.KeyboardModifier.NoModifier),
        (Qt.Key.Key_Colon, Qt.KeyboardModifier.ShiftModifier),
        (Qt.Key.Key_0, Qt.KeyboardModifier.NoModifier),
        (Qt.Key.Key_0, Qt.KeyboardModifier.NoModifier),
    ):
        QTest.keyClick(date_view, key, modifiers)
    QTest.keyClick(date_view, Qt.Key.Key_Return)
    QTest.qWait(50)
    time_event_count = len(accepted)
    time_value = accepted[-1] if accepted else ""
    if not time_focus_before_keys or time_event_count != 1:
        raise AssertionError({"focus_before_keys": time_focus_before_keys,
                              "time_event_count": time_event_count,
                              "text": str(time_input.property("text"))})
    date_view.grabWindow().save(
        str(ROOT / "v2" / "verification" / "def14" / "date-filter-component.png")
    )
    accepted.clear()
    QTest.keyClick(date_view, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
    for key, modifiers in (
        (Qt.Key.Key_9, Qt.KeyboardModifier.NoModifier),
        (Qt.Key.Key_9, Qt.KeyboardModifier.NoModifier),
        (Qt.Key.Key_Colon, Qt.KeyboardModifier.ShiftModifier),
        (Qt.Key.Key_9, Qt.KeyboardModifier.NoModifier),
        (Qt.Key.Key_9, Qt.KeyboardModifier.NoModifier),
    ):
        QTest.keyClick(date_view, key, modifiers)
    QTest.keyClick(date_view, Qt.Key.Key_Return)
    QTest.qWait(30)
    invalid_time_rejected = len(accepted) == 0 and not bool(date_root.property("inputValid"))
    clear = visual_find(date_root, "fileSearchModifiedAfterInputClearButton")
    if clear is None:
        raise RuntimeError("clear button stable probe target missing")
    accepted.clear()
    click_item(date_view, clear)
    clear_emitted = accepted == [""] and not bool(date_root.property("dateSelected"))
    if not invalid_time_rejected or not clear_emitted:
        raise AssertionError({"invalid_time_rejected": invalid_time_rejected,
                              "clear_emitted": accepted,
                              "date_selected": bool(date_root.property("dateSelected"))})
    input_type = type(time_input).__name__
    input_geometry = {
        "x": float(time_input.x()), "y": float(time_input.y()),
        "width": float(time_input.width()), "height": float(time_input.height()),
        "visible": bool(time_input.isVisible()), "enabled": bool(time_input.isEnabled()),
    }
    widths = []
    for width in (390, 420, 470, 900):
        date_view.resize(width, 74)
        QTest.qWait(25)
        row = visual_find(date_root, "zdDateTimeFilterField")
        children = [visual_find(date_root, name) for name in (
            "fileSearchModifiedAfterInputCalendarButton",
            "fileSearchModifiedAfterInput", "fileSearchModifiedAfterInputClearButton",
        )]
        widths.append({
            "window_width": width,
            "root_width": float(row.width()),
            "controls": [
                {"name": item.objectName(), "x": float(item.x()), "width": float(item.width()),
                 "right": float(item.x() + item.width())} for item in children if item is not None
            ],
            "within_width": all(item is not None and item.x() >= -0.5
                                 and item.x() + item.width() <= width + 0.5 for item in children),
        })
        if not widths[-1]["within_width"]:
            raise AssertionError(widths[-1])
    date_view.resize(470, 74)
    QTest.qWait(25)

    weekday_view = QQuickView()
    fake_qml = '''import QtQml
QtObject {
    signal changed()
    property bool enabled: true
    property string status: "synthetic probe"
    property string statusCode: "ready"
    property string manualStatus: ""
    property var items: []
    property var activityHistory: []
    property var runHistory: []
    property string selectedRuleId: ""
    property int selectedVersion: 0
    property var selectedDetail: null
    property var runDetails: null
    property var manualPreview: null
    property bool globalEnabled: false
    property bool manualRunEnabled: true
    property bool scheduleMode: true
    property bool scheduleListenerActive: false
    property bool deviceEventEnabled: false
    property bool workflowLinkEnabled: false
    property bool unresolved: false
    property bool dirty: false
    property bool hasActiveRun: false
    property string currentRunState: "idle"
    property string draftName: "合成每周规则"
    property string draftDescription: "仅用于星期选择界面探针"
    property string draftTriggerType: "schedule"
    property string draftScheduleKind: "weekly"
    property string draftScheduleLocalDateTime: ""
    property string draftScheduleLocalTime: "08:15"
    property string draftScheduleWeekdays: "0,2,4"
    property string scheduleLocalDateTime: ""
    property string scheduleNextLocalTime: ""
    property string scheduleOccurrenceWarning: ""
    property string scheduleStatus: "未运行合成规则"
    property string scheduleStatusCode: "idle"
    property string scheduleStatusLabel: "未运行"
    property string scheduleTimezone: "local"
    property string draftActionType: "record_event"
    property string draftActionTitle: ""
    property string draftActionContent: ""
    property string draftDeviceEvent: ""
    property string draftWorkspaceId: ""
    property string draftWorkflowId: ""
    property var workspaceOptions: []
    property var workflowOptions: []
    function beginNewRule() { return true }
    function cancelDraft() { return true }
    function cancelIntent() { return true }
    function cancelManualRun() { return true }
    function confirmIntent() { return false }
    function confirmManualRun() { return false }
    function continueQueuedRun() { return false }
    function declineWorkspaceConfirmation() { return false }
    function prepareGlobalToggle() { return "" }
    function prepareRuleToggle() { return "" }
    function prepareDelete() { return "" }
    function prepareManualRun() { return "" }
    function refreshHistory() { return true }
    function refreshRules() { return true }
    function resumeScheduleListener() { return false }
    function reviewUnresolved() { return false }
    function searchRules() { return [] }
    function selectRule() { return false }
    function selectRun() { return false }
    function copyRule() { return false }
    function prepareSave() { return "" }
    function setDraftActionContent() { return true }
    function setDraftActionTitle() { return true }
    function setDraftActionType() { return true }
    function setDraftDescription() { return true }
    function setDraftDeviceEvent() { return true }
    function setDraftName() { return true }
    function setDraftScheduleKind() { return true }
    function setDraftScheduleLocalDateTime() { return true }
    function setDraftScheduleLocalTime() { return true }
    function setDraftScheduleWeekdays(value) { draftScheduleWeekdays = value; changed(); return true }
    function setDraftTriggerType() { return true }
    function setDraftWorkflowTarget() { return true }
    function setDraftWorkspaceTarget() { return true }
}
'''
    fake_component = QQmlComponent(weekday_view.engine())
    fake_component.setData(fake_qml.encode("utf-8"), QUrl.fromLocalFile(str(ROOT / "v2" / "verification" / "def14" / "FakeAutomationBridge.qml")))
    fake_bridge = fake_component.create()
    if fake_bridge is None:
        raise RuntimeError("synthetic automation bridge failed to load: " + str(fake_component.errors()))
    weekday_view.engine().rootContext().setContextProperty("automationRules", fake_bridge)
    weekday_view.setResizeMode(QQuickView.ResizeMode.SizeRootObjectToView)
    weekday_view.setSource(QUrl.fromLocalFile(str(AUTOMATION_PAGE)))
    if weekday_view.status() != QQuickView.Status.Ready:
        raise RuntimeError("weekday page QML load failed: " + str(weekday_view.errors()))
    weekday_view.resize(900, 650)
    weekday_view.show()
    weekday_view.requestActivate()
    QTest.qWait(150)
    page = weekday_view.rootObject()
    page.setProperty("selectedSection", "editor")
    QTest.qWait(50)
    day_items = [visual_find(page, f"automationScheduleWeekday{day}") for day in range(7)]
    if not all(day_items):
        raise RuntimeError("one or more actual weekday controls were not instantiated")
    before_checked = [i for i, item in enumerate(day_items) if bool(item.property("checked"))]
    noncurrent = day_items[3]
    scroll = visual_find(page, "automationPageScroll")
    flickable = scroll.property("contentItem") if scroll is not None else None
    target_scene = noncurrent.mapToScene(noncurrent.boundingRect().center())
    initial_scroll_y = float(flickable.property("contentY")) if flickable is not None else None
    content_height = float(flickable.property("contentHeight")) if flickable is not None else None
    if flickable is not None and target_scene.y() > weekday_view.height() - 48:
        max_scroll = max(0.0, content_height - weekday_view.height())
        desired = min(max_scroll, max(0.0, target_scene.y() - weekday_view.height() + 96))
        flickable.setProperty("contentY", desired)
        QTest.qWait(50)
    target_scene = noncurrent.mapToScene(noncurrent.boundingRect().center())
    click_item(weekday_view, noncurrent)
    after_checked = [i for i, item in enumerate(day_items) if bool(item.property("checked"))]
    accepted = str(fake_bridge.property("draftScheduleWeekdays"))
    if before_checked != [0, 2, 4] or after_checked != [0, 2, 3, 4] or accepted != "0,2,3,4":
        raise AssertionError({
            "before": before_checked, "after": after_checked, "accepted": accepted,
            "target": {"x": float(noncurrent.x()), "y": float(noncurrent.y()),
                       "width": float(noncurrent.width()), "height": float(noncurrent.height()),
                       "visible": bool(noncurrent.isVisible()), "enabled": bool(noncurrent.isEnabled()),
                       "window_height": weekday_view.height(),
                       "scene_x": float(target_scene.x()), "scene_y": float(target_scene.y()),
                       "initial_scroll_y": initial_scroll_y,
                       "content_height": content_height,
                       "final_scroll_y": float(flickable.property("contentY"))
                           if flickable is not None else None},
        })
    fake_bridge.setProperty("draftScheduleWeekdays", "0")
    QTest.qWait(30)
    monday = day_items[0]
    last_day_enabled = bool(monday.isEnabled())
    click_item(weekday_view, monday)
    after_last_day_attempt = [i for i, item in enumerate(day_items) if bool(item.property("checked"))]
    if last_day_enabled or after_last_day_attempt != [0]:
        raise AssertionError({"last_day_enabled": last_day_enabled,
                              "after_attempt": after_last_day_attempt})
    weekday_view.grabWindow().save(str(ROOT / "v2" / "verification" / "def14" / "automation-weekday-controls.png"))

    report = {
        "environment": {
            "qt": qVersion(),
            "pyside": __import__("PySide6").__version__,
            "platform": os.environ.get("QT_QPA_PLATFORM"),
            "font_file": str(font_path) if font_id >= 0 else None,
            "registered_font_families": font_families,
            "selected_font": selected_font,
            "evidence_kind": "offscreen Qt runtime event probe; not Windows desktop UAT",
        },
        "date_filter": {
            "component_loaded": True,
            "legacy_input_object_name_preserved": time_input.objectName() == "fileSearchModifiedAfterInput",
            "calendar_popup_opened_by_qt_mouse_event": popup_opened,
            "selected_date_emitted": date_event_count == 1,
            "date_value": date_value,
            "time_value_event_count": time_event_count,
            "time_value": time_value,
            "invalid_time_rejected_without_signal": invalid_time_rejected,
            "clear_button_emitted_empty_filter": clear_emitted,
            "time_input_after_qt_key_events": str(time_input.property("text")),
            "time_input_focus_before_keys": time_focus_before_keys,
            "geometry": input_geometry,
            "responsive_widths": widths,
        },
        "weekly_picker": {
            "page_loaded": True,
            "initial_checked_days": before_checked,
            "checked_days_after_mouse_toggle": after_checked,
            "bridge_contract_value": accepted,
            "all_seven_controls_present": True,
            "single_selected_day_cannot_be_unchecked": not last_day_enabled
                and after_last_day_attempt == [0],
        },
    }
    output = ROOT / "v2" / "verification" / "def14" / "qml-input-probe.json"
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    date_view.close()
    weekday_view.close()
    app.processEvents()
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
