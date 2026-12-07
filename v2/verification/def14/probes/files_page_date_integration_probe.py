from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QObject, QPoint, QUrl, Qt
from PySide6.QtGui import QFont, QFontDatabase, QGuiApplication
from PySide6.QtQml import QQmlComponent
from PySide6.QtQuick import QQuickView
from PySide6.QtTest import QTest


ROOT = Path(__file__).resolve().parents[4]
QML_ROOT = ROOT / "v2" / "app" / "qml"
FILES_PAGE = QML_ROOT / "pages" / "FilesPage.qml"

FAKE_BRIDGES = r'''import QtQml
QtObject {
    property bool enabled: true
    property bool persistentMode: true
    property bool busy: false
    property bool canSearch: true
    property bool canCancel: false
    property bool canManageSelectedDirectory: false
    property bool canNextPage: false
    property bool canPreviousPage: false
    property bool hasUnresolvedDirectoryOperation: false
    property bool renameCapabilityEnabled: false
    property bool selectedActive: false
    property bool selectedLocationEnabled: false
    property bool selectedOpenDirectoryAuthorized: false
    property bool selectedRegistered: false
    property bool selectedRenameEnabled: false
    property bool selectedSearchAuthorized: true
    property int selectedDirectoryIndex: 0
    property int errorCount: 0
    property int page: 1
    property int pageSize: 50
    property int scannedEntries: 0
    property int skippedLinks: 0
    property int totalMatches: 0
    property bool truncated: false
    property string extensionFilter: ""
    property string keyword: ""
    property string lifecycle: "idle"
    property string maximumSizeFilter: ""
    property string minimumSizeFilter: ""
    property string modifiedAfterFilter: ""
    property string modifiedBeforeFilter: ""
    property string selectedAuthorizationStatus: "搜索已授权"
    property string selectedScope: "合成授权目录"
    property string status: "合成探针；不连接真实文件服务。"
    property var directories: []
    property var results: []
    property var pendingAuthorization: ({ token: "" })
    property int searchCalls: 0
    property var lastMetadataFilters: null
    property bool canRefresh: false
    property var entries: []
    property bool hasMore: false
    property var selectedDetail: ({})
    property bool cancellationVerified: false
    property bool canGenerate: false
    property int conflictCount: 0
    property bool conflictCountKnown: false
    property int historicalConflictCount: 0
    property bool historicalConflictCountKnown: false
    property int historicalOmittedCount: 0
    property int historicalPlanVersion: 0
    property bool hasCurrentPlan: false
    property bool hasUnresolvedPlan: false
    property int omittedCount: 0
    property int planVersion: 0
    property bool readOnlyMode: true
    property string replacementValue: ""
    property string ruleMode: "append_suffix"
    property string ruleValue: ""
    property int selectedCount: 0
    function search() { searchCalls += 1; return true }
    function updateMetadataFilters(minimum, maximum, after, before) {
        lastMetadataFilters = [String(minimum), String(maximum), String(after), String(before)]
        minimumSizeFilter = String(minimum)
        maximumSizeFilter = String(maximum)
        modifiedAfterFilter = String(after)
        modifiedBeforeFilter = String(before)
        return true
    }
    function updateKeyword(value) { keyword = String(value); return true }
    function updateExtensionFilter(value) { extensionFilter = String(value); return true }
    function acceptOrganizationSuggestion() { return false }
    function cancel() { return false }
    function cancelPermissionConfirmation() { return false }
    function confirmPermission() { return false }
    function nextPage() { return false }
    function openResultLocation() { return false }
    function previousPage() { return false }
    function refreshDirectories() { return false }
    function registerDirectory() { return false }
    function requestPermissionConfirmation() { return false }
    function revokePermission() { return false }
    function selectDirectory() { return false }
    function setDirectoryActive() { return false }
    function verifyDirectoryOperation() { return false }
    function clearSelection() { return false }
    function refresh() { return false }
    function selectEntry() { return false }
    function cancelPreview() { return false }
    function generatePreview() { return false }
    function setRule() { return false }
    function toggleResultSelection() { return false }
}
'''


def visual_find(root, object_name: str):
    queue = [root] if root is not None else []
    while queue:
        item = queue.pop()
        if item.objectName() == object_name:
            return item
        if hasattr(item, "childItems"):
            queue.extend(item.childItems())
    return None


def click_item(view: QQuickView, item) -> None:
    point = item.mapToScene(item.boundingRect().center()).toPoint()
    QTest.mouseClick(view, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, point)
    QTest.qWait(40)


def main() -> int:
    app = QGuiApplication.instance() or QGuiApplication(["def14-files-page-date-probe"])
    font_path = Path(r"C:\Windows\Fonts\msyh.ttc")
    font_id = QFontDatabase.addApplicationFont(str(font_path)) if font_path.is_file() else -1
    font_families = QFontDatabase.applicationFontFamilies(font_id) if font_id >= 0 else []
    selected_font = next((family for family in font_families if "YaHei" in family or "雅黑" in family),
                         font_families[0] if font_families else "")
    if selected_font:
        app.setFont(QFont(selected_font, 10))
    app.addLibraryPath(str(QML_ROOT))

    view = QQuickView()
    view.setResizeMode(QQuickView.ResizeMode.SizeRootObjectToView)
    bridge_component = QQmlComponent(view.engine())
    bridge_component.setData(FAKE_BRIDGES.encode("utf-8"), QUrl("file:///DEF14FakeFileBridges.qml"))
    fake_file_search = bridge_component.create()
    if not fake_file_search:
        raise RuntimeError("synthetic file bridge failed to instantiate: " + str(bridge_component.errors()))
    context = view.engine().rootContext()
    context.setContextProperty("fileSearch", fake_file_search)
    context.setContextProperty("fileTaskHistory", fake_file_search)
    context.setContextProperty("fileRenamePreview", fake_file_search)
    view.setSource(QUrl.fromLocalFile(str(FILES_PAGE)))
    if view.status() != QQuickView.Status.Ready:
        raise RuntimeError("formal FilesPage QML failed to load: " + str(view.errors()))

    observations = []
    date_value_verified = False
    for width, height in ((900, 650), (1366, 768)):
        view.resize(width, height)
        view.show()
        view.requestActivate()
        QTest.qWait(120)
        page = view.rootObject()
        after_control = visual_find(page, "fileSearchModifiedAfterControl")
        before_control = visual_find(page, "fileSearchModifiedBeforeControl")
        after_input = visual_find(page, "fileSearchModifiedAfterInput")
        before_input = visual_find(page, "fileSearchModifiedBeforeInput")
        button = visual_find(page, "fileSearchButton")
        scroll = visual_find(page, "fileSearchScrollView")
        flickable = scroll.property("contentItem") if scroll is not None else None
        if not all((after_control, before_control, after_input, before_input, button, flickable)):
            raise RuntimeError("date controls or page action button missing from the actual FilesPage")

        filter_geometry = {}
        for name, item in (("after", after_control), ("before", before_control)):
            rect = item.mapRectToItem(page, item.boundingRect())
            filter_geometry[name] = {"x": float(rect.x()), "y": float(rect.y()),
                                     "width": float(rect.width()), "height": float(rect.height()),
                                     "visible": bool(item.isVisible()), "within_page":
                                     rect.x() >= 0 and rect.right() <= width + 1}
            if not filter_geometry[name]["within_page"]:
                raise AssertionError({"width": width, "filter": filter_geometry[name]})

        if width == 900:
            content_y = float(after_control.mapToItem(flickable, 0, 0).y())
            maximum = float(flickable.property("contentHeight")) - float(scroll.height())
            target_y = min(max(0.0, maximum), max(0.0, content_y - height * 0.35))
            flickable.setProperty("contentY", target_y)
            QTest.qWait(50)
            if not after_control.isVisible() or not after_input.isVisible():
                raise AssertionError({"control_not_visible_after_scroll": filter_geometry})

            date_button = visual_find(after_control, "fileSearchModifiedAfterInputCalendarButton")
            click_item(view, date_button)
            popup = view.rootObject().findChild(QObject, "fileSearchModifiedAfterInputCalendarPopup")
            if popup is None or not bool(popup.property("visible")):
                raise AssertionError("actual FilesPage date popup did not open by Qt mouse event")
            date_key = datetime.now().astimezone().strftime("%Y-%m-%d")
            date_item = visual_find(popup.property("contentItem"), "fileSearchModifiedAfterInputDay" + date_key)
            if date_item is None:
                raise AssertionError("local current-date cell is missing in the actual FilesPage popup")
            click_item(view, date_item)
            time_input = after_input
            time_input.forceActiveFocus()
            QTest.keyClick(view, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
            for key, modifiers in ((Qt.Key.Key_0, Qt.KeyboardModifier.NoModifier),
                                   (Qt.Key.Key_9, Qt.KeyboardModifier.NoModifier),
                                   (Qt.Key.Key_Colon, Qt.KeyboardModifier.ShiftModifier),
                                   (Qt.Key.Key_3, Qt.KeyboardModifier.NoModifier),
                                   (Qt.Key.Key_0, Qt.KeyboardModifier.NoModifier)):
                QTest.keyClick(view, key, modifiers)
            QTest.keyClick(view, Qt.Key.Key_Return)
            QTest.qWait(50)
            accepted_after = str(fake_file_search.property("modifiedAfterFilter"))
            expected = str(after_control.property("value"))
            if not accepted_after or accepted_after != expected:
                raise AssertionError({"accepted_after": accepted_after, "component_value": expected})
            date_value_verified = True

            fake_file_search.setProperty("searchCalls", 0)
            click_item(view, button)
            valid_search_call_count = int(fake_file_search.property("searchCalls"))
            invalid_input = time_input
            invalid_input.forceActiveFocus()
            QTest.keyClick(view, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
            for key, modifiers in ((Qt.Key.Key_9, Qt.KeyboardModifier.NoModifier),
                                   (Qt.Key.Key_9, Qt.KeyboardModifier.NoModifier),
                                   (Qt.Key.Key_Colon, Qt.KeyboardModifier.ShiftModifier),
                                   (Qt.Key.Key_9, Qt.KeyboardModifier.NoModifier),
                                   (Qt.Key.Key_9, Qt.KeyboardModifier.NoModifier)):
                QTest.keyClick(view, key, modifiers)
            QTest.keyClick(view, Qt.Key.Key_Return)
            QTest.qWait(30)
            invalid_disabled = not bool(button.isEnabled())
            if not (valid_search_call_count == 1 and invalid_disabled
                    and int(fake_file_search.property("searchCalls")) == 1):
                raise AssertionError({"valid_search_call_count": valid_search_call_count,
                                      "invalid_date_filter_disabled_search": invalid_disabled})
            invalid_search_call_count = int(fake_file_search.property("searchCalls"))

            time_input.forceActiveFocus()
            QTest.keyClick(view, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
            for key, modifiers in ((Qt.Key.Key_0, Qt.KeyboardModifier.NoModifier),
                                   (Qt.Key.Key_9, Qt.KeyboardModifier.NoModifier),
                                   (Qt.Key.Key_Colon, Qt.KeyboardModifier.ShiftModifier),
                                   (Qt.Key.Key_3, Qt.KeyboardModifier.NoModifier),
                                   (Qt.Key.Key_0, Qt.KeyboardModifier.NoModifier)):
                QTest.keyClick(view, key, modifiers)
            QTest.keyClick(view, Qt.Key.Key_Return)
            QTest.qWait(35)
            if not bool(button.isEnabled()):
                raise AssertionError("valid local time did not restore the actual search action")
            view.grabWindow().save(str(ROOT / "v2" / "verification" / "def14" / "files-page-date-900.png"))
        else:
            # At the wide viewport, verify the actual page action as well as
            # the responsive geometry; this remains a synthetic bridge probe.
            fake_file_search.setProperty("searchCalls", 0)
            click_item(view, button)
            valid_search_call_count = int(fake_file_search.property("searchCalls"))
            invalid_input = after_input
            invalid_input.forceActiveFocus()
            QTest.keyClick(view, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
            for key, modifiers in ((Qt.Key.Key_9, Qt.KeyboardModifier.NoModifier),
                                   (Qt.Key.Key_9, Qt.KeyboardModifier.NoModifier),
                                   (Qt.Key.Key_Colon, Qt.KeyboardModifier.ShiftModifier),
                                   (Qt.Key.Key_9, Qt.KeyboardModifier.NoModifier),
                                   (Qt.Key.Key_9, Qt.KeyboardModifier.NoModifier)):
                QTest.keyClick(view, key, modifiers)
            QTest.keyClick(view, Qt.Key.Key_Return)
            QTest.qWait(30)
            invalid_disabled = not bool(button.isEnabled())
            invalid_search_call_count = int(fake_file_search.property("searchCalls"))
            if not (valid_search_call_count == 1 and invalid_disabled
                    and invalid_search_call_count == 1):
                raise AssertionError({"width": width,
                                      "valid_search_call_count": valid_search_call_count,
                                      "invalid_search_call_count": invalid_search_call_count,
                                      "invalid_date_filter_disabled_search": invalid_disabled})
            invalid_input.forceActiveFocus()
            QTest.keyClick(view, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
            for key, modifiers in ((Qt.Key.Key_0, Qt.KeyboardModifier.NoModifier),
                                   (Qt.Key.Key_9, Qt.KeyboardModifier.NoModifier),
                                   (Qt.Key.Key_Colon, Qt.KeyboardModifier.ShiftModifier),
                                   (Qt.Key.Key_3, Qt.KeyboardModifier.NoModifier),
                                   (Qt.Key.Key_0, Qt.KeyboardModifier.NoModifier)):
                QTest.keyClick(view, key, modifiers)
            QTest.keyClick(view, Qt.Key.Key_Return)
            QTest.qWait(35)
            if not bool(button.isEnabled()):
                raise AssertionError("valid local time did not restore the actual wide search action")

        observations.append({"logical_viewport": [width, height], "date_geometry": filter_geometry,
                             "valid_filter_enables_search": bool(button.isEnabled()),
                             "valid_search_call_count": valid_search_call_count,
                             "invalid_search_call_count": invalid_search_call_count})
        if width == 1366:
            view.grabWindow().save(str(ROOT / "v2" / "verification" / "def14" / "files-page-date-1366.png"))

    report = {
        "kind": "actual FilesPage QML with synthetic bridges and Qt mouse/key events; no file service or database",
        "qt": __import__("PySide6").QtCore.qVersion(),
        "pyside": __import__("PySide6").__version__,
        "platform": os.environ.get("QT_QPA_PLATFORM"),
        "font_file": str(font_path) if font_id >= 0 else None,
        "font_families": font_families,
        "selected_font": selected_font,
        "page_loaded": True,
        "all_date_filters_inside_responsive_page": all(
            item["within_page"] for row in observations for item in row["date_geometry"].values()
        ),
        "mouse_date_selection_updates_real_page_bridge": date_value_verified,
        "valid_date_reaches_search_action_once": observations[0]["valid_search_call_count"] == 1,
        "invalid_time_disables_search_without_search_call": (
            observations[0]["invalid_search_call_count"] == observations[0]["valid_search_call_count"] == 1
        ),
        "restored_valid_time_allows_search": observations[1]["valid_filter_enables_search"],
        "views": observations,
        "safety": {"synthetic_bridge_only": True, "filesystem_access": False,
                   "database_writes": False, "formal_tests_run": False},
    }
    (ROOT / "v2" / "verification" / "def14" / "files-page-date-integration-probe.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8",
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    view.close()
    app.processEvents()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
