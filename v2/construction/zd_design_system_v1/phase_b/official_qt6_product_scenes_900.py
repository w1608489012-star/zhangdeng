from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import sys
import traceback
import uuid

from PySide6.QtCore import QObject, QPoint, QPointF, QTimer, qVersion
from PySide6.QtGui import QFontDatabase
from PySide6.QtQuick import QQuickWindow
from PySide6.QtTest import QTest
from PySide6.QtCore import Qt
import PySide6


REPO = Path(__file__).resolve().parents[4]
APP_ROOT = REPO / "v2" / "app"
EVIDENCE_ROOT = Path(__file__).resolve().parents[1] / "evidence"
RUN_ID = uuid.uuid4().hex
PROFILE_ROOT = Path(os.environ["LOCALAPPDATA"]) / "Temp" / f"zd-product-language-fix02-{RUN_ID}"
SCREENSHOT_ROOT = EVIDENCE_ROOT / "official-qt6-scenes"
RESULT_PATH = EVIDENCE_ROOT / "official_qt6_product_scenes.json"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main() -> int:
    os.environ["QT_QPA_PLATFORM"] = "windows"
    os.environ["QT_QUICK_BACKEND"] = "software"
    local_data = PROFILE_ROOT / "LOCALAPPDATA"
    app_data = PROFILE_ROOT / "APPDATA"
    PROFILE_ROOT.mkdir(parents=True, exist_ok=False)
    local_data.mkdir(parents=True, exist_ok=True)
    app_data.mkdir(parents=True, exist_ok=True)
    SCREENSHOT_ROOT.mkdir(parents=True, exist_ok=True)
    os.environ["LOCALAPPDATA"] = str(local_data)
    os.environ["APPDATA"] = str(app_data)
    sys.path.insert(0, str(APP_ROOT))
    sys.path.insert(0, str(REPO / "src"))

    from PySide6.QtQml import QQmlApplicationEngine
    import main as product_main

    sys.argv = [str(APP_ROOT / "main.py"), "--dev-window-size=900x650"]
    result: dict[str, object] = {
        "pythonExecutable": sys.executable,
        "pythonVersion": sys.version,
        "qt": qVersion(),
        "pyside6": PySide6.__version__,
        "platform": os.environ["QT_QPA_PLATFORM"],
        "profileRoot": str(PROFILE_ROOT),
        "runId": RUN_ID,
        "sessionModeExpected": "product",
        "logicalViewportExpected": [900, 650],
        "fontFamilies": [],
        "screenshots": [],
        "settingsClicks": [],
        "limitations": [
            "Isolated temporary product profile only; no existing user profile was accessed.",
            "Qt 6.8.3 used the native Windows platform plugin. QtTest drove the real SettingsPage controls programmatically; independent human input and DPI acceptance remain for Grok Bot.",
            "No operation button, task, workflow, file action, clipboard read, or device check was activated.",
        ],
    }
    callback_errors: list[str] = []

    def save_scene(root, route: str, theme: str, density: str, suffix: str = ""):
        QTest.qWait(220)
        if not root.isVisible():
            raise AssertionError("Application window is not visible in the Qt 6 product composition.")
        image = root.grabWindow()
        if image.isNull():
            raise AssertionError(f"Qt 6 did not render a frame for route={route}, theme={theme}, density={density}.")
        pixels = image.size()
        logical_width, logical_height = int(root.width()), int(root.height())
        scale_x = pixels.width() / logical_width
        scale_y = pixels.height() / logical_height
        if abs(scale_x - scale_y) > 0.01 or not 1.0 <= scale_x <= 3.0:
            raise AssertionError(
                f"Unexpected physical/logical viewport ratio: logical={logical_width}x{logical_height}, "
                f"pixels={pixels.width()}x{pixels.height()}"
            )
        filename = f"{route}-{theme}-{density}{suffix}-900x650.png"
        path = SCREENSHOT_ROOT / filename
        if not image.save(str(path), "PNG"):
            raise AssertionError(f"Could not save scene {path}")
        color = root.color()
        record = {
            "file": filename,
            "route": route,
            "theme": theme,
            "density": density,
            "logicalViewport": [logical_width, logical_height],
            "renderedPixelSize": [pixels.width(), pixels.height()],
            "pixelScale": round(scale_x, 4),
            "windowColor": color.name(),
            "imageSha256": sha256(path),
            "sizeBytes": path.stat().st_size,
        }
        result["screenshots"].append(record)
        return record

    def route(shell, value: str):
        if not shell.navigate(value):
            raise AssertionError(f"Product ShellBridge refused clean navigation to {value!r}.")
        QTest.qWait(180)

    def click_named(root, name: str, expected_property: tuple[str, object] | None = None):
        item = root.findChild(QObject, name)
        if item is None:
            raise AssertionError(f"Could not locate visible SettingsPage control {name!r}.")
        if not item.isVisible() or not item.isEnabled():
            raise AssertionError(f"SettingsPage control is not visible/enabled: {name!r}")
        center = item.mapToScene(QPointF(item.width() / 2.0, item.height() / 2.0))
        QTest.mouseClick(root, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         QPoint(round(center.x()), round(center.y())))
        QTest.qWait(180)
        record = {"objectName": name, "visible": item.isVisible(), "enabled": item.isEnabled(),
                  "checked": item.property("checked"), "width": item.width(), "height": item.height(),
                  "scenePosition": [center.x(), center.y()]}
        if expected_property:
            key, expected = expected_property
            record["serviceValue"] = key
            record["expectedServiceValue"] = expected
        result["settingsClicks"].append(record)

    def capture_device_subpage(root, shell, target: str, theme: str, density: str):
        route(shell, "device")
        tab_name = {"device-trends": "deviceTrendsTab", "device-self-check": "deviceSelfCheckTab"}[target]
        click_named(root, tab_name)
        page_name = {"device-trends": "deviceTrendsPanel", "device-self-check": "deviceSelfCheckPanel"}[target]
        if root.findChild(QObject, page_name) is None:
            raise AssertionError(f"Device subpage did not load: {page_name}")
        if target == "device-trends":
            source = str(shell.deviceHistoryStatus)
            status_item = root.findChild(QObject, "deviceHistoryStatusNotice")
        else:
            bridge = root.findChild(QObject, "deviceSelfCheckPanel").property("deviceCore04Bridge")
            source = str(bridge.property("status")) if bridge else ""
            status_item = root.findChild(QObject, "localDeviceDiagnosticsStatus")
        rendered = str(status_item.property("text")) if status_item else ""
        if shell.sessionMode == "product" and any(
                token in rendered for token in ("隔离", "实验", "SQLite", "V1", "V2")):
            raise AssertionError(f"Engineering/lab language remained in {target}: {rendered}")
        result.setdefault("deviceStatusObservations", []).append({
            "route": target, "sourceStatus": source, "renderedStatus": rendered,
            "sessionMode": str(shell.sessionMode),
        })
        save_scene(root, target, theme, density)

    def run_scenes(engine: QQmlApplicationEngine):
        try:
            roots = engine.rootObjects()
            if not roots:
                raise AssertionError("Product QML produced no root window.")
            root = roots[0]
            context = engine.rootContext()
            shell = context.contextProperty("shell")
            preferences = context.contextProperty("preferences")
            window_service = context.contextProperty("windowSwitchLab")
            if not shell or not preferences or shell.sessionMode != "product":
                raise AssertionError("The actual product-mode service composition did not start.")
            if not result.get("chineseFontAvailable"):
                raise AssertionError("No recognized Chinese-capable system font is installed in the Qt 6 runtime.")
            if int(root.width()) != 900 or int(root.height()) != 650:
                raise AssertionError(f"Unexpected product logical viewport {root.width()}x{root.height()}")
            result["actualSessionMode"] = shell.sessionMode
            result["actualLogicalViewport"] = [int(root.width()), int(root.height())]
            sidebar = root.findChild(QObject, "appSidebar")
            if sidebar is None or int(sidebar.width()) != 64:
                raise AssertionError({"sidebarFound": sidebar is not None,
                                      "sidebarWidth": int(sidebar.width()) if sidebar else None})
            visual_items = []
            pending_items = list(sidebar.childItems())
            while pending_items:
                item = pending_items.pop(0)
                visual_items.append(item)
                pending_items.extend(item.childItems())
            nav_observations = []
            for nav_name, expected_label in (
                    ("nav_home", "工作台"), ("nav_workspace", "工作空间"),
                    ("nav_files", "文件"), ("nav_automation", "自动化"),
                    ("nav_personal-skills", "资料与技能"), ("nav_all", "全部工具"),
                    ("nav_settings", "设置与状态")):
                item = next((candidate for candidate in visual_items
                             if str(candidate.property("accessibleLabel") or "") == expected_label), None)
                if item is None or not item.isVisible() or not item.isEnabled():
                    raise AssertionError({"navigationControl": nav_name,
                                          "found": item is not None,
                                          "visible": bool(item.isVisible()) if item else None,
                                          "enabled": bool(item.isEnabled()) if item else None})
                actual_label = str(item.property("accessibleLabel") or "")
                nav_observations.append({"objectName": nav_name, "accessibleLabel": actual_label,
                                         "expectedAccessibleLabel": expected_label,
                                         "labelMatches": actual_label == expected_label,
                                         "visible": bool(item.isVisible()),
                                         "enabled": bool(item.isEnabled()),
                                         "width": int(item.width()), "height": int(item.height())})
            home_nav_item = next(item for item in visual_items if str(item.objectName()) == "nav_home")
            workspace_nav_item = next(item for item in visual_items
                                      if str(item.objectName()) == "nav_workspace")
            before_focus_page = str(shell.currentPage)
            home_nav_item.forceActiveFocus()
            QTest.qWait(80)
            QTest.keyClick(root, Qt.Key_Tab)
            QTest.qWait(80)
            focus_result = {
                "keyEvent": "Tab",
                "focusStartObjectName": str(home_nav_item.objectName()),
                "focusedObjectName": str(root.activeFocusItem().objectName())
                    if root.activeFocusItem() else "",
                "workspaceActiveFocus": bool(workspace_nav_item.property("activeFocus")),
                "workspaceVisualFocus": bool(workspace_nav_item.property("visualFocus")),
                "pageBefore": before_focus_page,
                "pageAfter": str(shell.currentPage),
                "routeUnchanged": str(shell.currentPage) == before_focus_page,
            }
            if not focus_result["workspaceActiveFocus"] or not focus_result["workspaceVisualFocus"]:
                raise AssertionError({"compactKeyboardFocus": focus_result})
            focus_image = root.grabWindow()
            focus_path = SCREENSHOT_ROOT / "sidebar-keyboard-focus-workspace-900x650.png"
            if focus_image.isNull() or not focus_image.save(str(focus_path), "PNG"):
                raise AssertionError("Could not capture the collapsed-sidebar keyboard focus frame.")
            focus_result["screenshot"] = str(focus_path)
            focus_result["screenshotSize"] = [
                focus_image.width(), focus_image.height()
            ]
            result["compactNavigation"] = {
                "sidebarWidth": int(sidebar.width()),
                "navigationControls": nav_observations,
                "sidebarObjectNames": [str(item.objectName()) for item in visual_items
                                       if item.objectName()],
                "sidebarChildSummary": [
                    {"type": item.metaObject().className(),
                     "objectName": str(item.objectName()),
                     "accessibleLabel": str(item.property("accessibleLabel") or ""),
                     "text": str(item.property("text") or ""),
                     "visible": bool(item.isVisible()),
                     "width": int(item.width()), "height": int(item.height())}
                    for item in visual_items if hasattr(item, "isVisible")
                ],
                "groupHeadingsVisible": {
                    "常用工作": bool(root.findChild(QObject, "sidebarPrimaryHeading").isVisible()),
                    "效率与工具": bool(root.findChild(QObject, "sidebarToolsHeading").isVisible()),
                },
                "keyboardFocusObservation": focus_result,
            }
            compact_file_item = next(item for item in visual_items
                                     if str(item.property("accessibleLabel") or "") == "文件")
            before_hover_page = str(shell.currentPage)
            hover_point = compact_file_item.mapToScene(QPointF(compact_file_item.width() / 2.0,
                                                               compact_file_item.height() / 2.0))
            QTest.mouseMove(root, QPoint(round(hover_point.x()), round(hover_point.y())))
            QTest.qWait(500)
            result["compactNavigation"]["hoverTooltipObservation"] = {
                "targetObjectName": str(compact_file_item.objectName()),
                "targetLabel": str(compact_file_item.property("accessibleLabel")),
                "hoveredAfterQtMouseMove": bool(compact_file_item.property("hovered")),
                "pageBefore": before_hover_page,
                "pageAfter": str(shell.currentPage),
                "routeUnchanged": str(shell.currentPage) == before_hover_page,
            }
            if not result["compactNavigation"]["hoverTooltipObservation"]["hoveredAfterQtMouseMove"]:
                raise AssertionError("The collapsed navigation button did not receive the real Qt mouse move.")
            tooltip_image = root.grabWindow()
            tooltip_path = SCREENSHOT_ROOT / "sidebar-hover-files-light-standard-900x650.png"
            tooltip_path.parent.mkdir(parents=True, exist_ok=True)
            if tooltip_image.isNull() or not tooltip_image.save(str(tooltip_path), "PNG"):
                raise AssertionError("Could not capture the collapsed-sidebar hover tooltip frame.")
            result["compactNavigation"]["hoverTooltipObservation"]["screenshot"] = str(tooltip_path)
            result["compactNavigation"]["hoverTooltipObservation"]["screenshotSize"] = [
                tooltip_image.width(), tooltip_image.height()
            ]
            QTest.mouseMove(root, QPoint(max(2, int(root.width()) - 20),
                                         max(2, int(root.height()) - 20)))
            QTest.qWait(400)
            result["temporaryProfileFilesBefore"] = sorted(
                str(path.relative_to(PROFILE_ROOT)) for path in PROFILE_ROOT.rglob("*") if path.is_file()
            )

            for theme in ("light", "dark"):
                for density in ("standard", "compact"):
                    route(shell, "settings")
                    theme_control = "themeLightButton" if theme == "light" else "themeDarkButton"
                    density_control = "densityStandardButton" if density == "standard" else "densityCompactButton"
                    current_theme = str(preferences.theme)
                    current_density = str(preferences.density)
                    if current_theme != theme:
                        click_named(root, theme_control, ("theme", theme))
                    if current_density != density:
                        click_named(root, density_control, ("density", density))
                    if str(preferences.theme) != theme or str(preferences.density) != density:
                        raise AssertionError({"requested": [theme, density], "actual": [preferences.theme, preferences.density]})
                    result["activeSettingsTokens"] = result.get("activeSettingsTokens", [])
                    result["activeSettingsTokens"].append({
                        "theme": str(preferences.theme), "density": str(preferences.density),
                        "settingsPageTheme": root.findChild(QObject, "settingsPage").property("currentTheme")
                            if root.findChild(QObject, "settingsPage") else None,
                        "settingsPageDensity": root.findChild(QObject, "settingsPage").property("currentDensity")
                            if root.findChild(QObject, "settingsPage") else None,
                    })
                    session_label = root.findChild(QObject, "sessionStatusLabel")
                    if session_label is None or session_label.property("truncated"):
                        raise AssertionError({"sessionLabelFound": session_label is not None,
                                              "truncated": bool(session_label.property("truncated"))
                                              if session_label else None})
                    result.setdefault("topBarGeometryObservations", []).append({
                        "theme": theme,
                        "density": density,
                        "sessionLabel": str(session_label.property("text")),
                        "truncated": bool(session_label.property("truncated")),
                        "width": int(session_label.width()),
                        "implicitWidth": float(session_label.property("implicitWidth")),
                        "sidebarWidth": int(sidebar.width()),
                    })
                    for route_name in ("files", "workflow-center", "automation", "running-windows", "workspace"):
                        route(shell, route_name)
                        if route_name == "automation":
                            global_gate = root.findChild(QObject, "automationGlobalGateStatus")
                            rule_status = root.findChild(QObject, "automationRuleLabStatus")
                            manual_status = root.findChild(QObject, "automationManualStatus")
                            if global_gate is None or rule_status is None or manual_status is None:
                                raise AssertionError("Automation status controls are missing from the product page.")
                            global_text = str(global_gate.property("text") or "")
                            rule_text = str(rule_status.property("text") or "")
                            manual_text = str(manual_status.property("text") or "")
                            engineering_tokens = ("隔离", "实验", "SQLite", "本批", "临时测试", "V1", "V2")
                            visible_texts = [global_text, rule_text]
                            if manual_status.isVisible():
                                visible_texts.append(manual_text)
                                if not manual_text.strip():
                                    raise AssertionError("An empty automation manual-status warning is visible.")
                            leaked = [token for token in engineering_tokens
                                      if any(token in value for value in visible_texts)]
                            if leaked:
                                raise AssertionError({"route": route_name, "tokens": leaked,
                                                      "texts": visible_texts})
                            result.setdefault("automationStatusObservations", []).append({
                                "globalGate": global_text,
                                "ruleStatus": rule_text,
                                "manualStatusVisible": bool(manual_status.isVisible()),
                                "manualStatusText": manual_text,
                            })
                        elif route_name == "running-windows":
                            notice = root.findChild(QObject, "windowLabSafetyNotice")
                            if notice is None or not notice.isVisible():
                                raise AssertionError("The product window-service notice is not visible.")
                            notice_text = str(notice.property("text") or "")
                            engineering_tokens = ("HWND", "PID", "V1", "V2", "实验", "隔离", "进程创建时间")
                            leaked = [token for token in engineering_tokens if token in notice_text]
                            service_enabled = bool(window_service.property("enabled")) if window_service else False
                            live_mode = bool(window_service.property("liveMode")) if window_service else False
                            expected_copy = ("仅在你点击刷新后核验已登记应用的窗口"
                                             if service_enabled and live_mode
                                             else "运行窗口切换当前未连接本机服务")
                            if leaked or expected_copy not in notice_text:
                                raise AssertionError({"route": route_name, "tokens": leaked,
                                                      "notice": notice_text,
                                                      "serviceEnabled": service_enabled,
                                                      "liveMode": live_mode,
                                                      "expectedCopy": expected_copy})
                            result.setdefault("windowStatusObservations", []).append({
                                "notice": notice_text,
                                "serviceEnabled": service_enabled,
                                "liveMode": live_mode,
                                "noticeVisible": bool(notice.isVisible()),
                            })
                        save_scene(root, route_name, theme, density)
                    capture_device_subpage(root, shell, "device-trends", theme, density)
                    capture_device_subpage(root, shell, "device-self-check", theme, density)
                    route(shell, "coordination")
                    coordination = root.findChild(QObject, "coordinationInsightsPage")
                    if coordination is None or not coordination.isVisible():
                        raise AssertionError("Coordination page did not load in the product composition.")
                    # Synthetic display-only state: exercise the saved-card label without
                    # writing a scenario or invoking a service operation.
                    coordination.setProperty("selectedSection", "scenario-editor")
                    coordination.setProperty("scenarioId", "synthetic-saved-card")
                    coordination.setProperty("scenarioVersion", 3)
                    QTest.qWait(160)
                    labels = [str(item.property("text")) for item in coordination.findChildren(QObject)
                              if item.property("text") is not None]
                    expected_label = "编辑已保存情境卡 · 第 3 版"
                    if expected_label not in labels:
                        raise AssertionError({"expected": expected_label, "observed": labels})
                    save_scene(root, "coordination-scenario-editor", theme, density)
                    result.setdefault("coordinationSyntheticLabelChecks", []).append({
                        "theme": theme,
                        "density": density,
                        "selectedSection": str(coordination.property("selectedSection")),
                        "syntheticScenarioId": str(coordination.property("scenarioId")),
                        "syntheticScenarioVersion": int(coordination.property("scenarioVersion")),
                        "observedLabel": expected_label,
                        "serviceWriteInvoked": False,
                    })

            result["temporaryProfileFilesAfter"] = sorted(
                str(path.relative_to(PROFILE_ROOT)) for path in PROFILE_ROOT.rglob("*") if path.is_file()
            )
            result["rootCloseRequested"] = True
            root.close()
            QTest.qWait(1200)
            result["closeState"] = "requested through normal window-close path"
            result["windowVisibleAfterCloseWait"] = bool(root.isVisible())
            from PySide6.QtGui import QGuiApplication
            QGuiApplication.quit()
        except Exception:
            callback_errors.append(traceback.format_exc())
            from PySide6.QtGui import QGuiApplication
            QGuiApplication.quit()

    class SceneCaptureEngine(QQmlApplicationEngine):
        def load(self, url):
            super().load(url)
            if self.rootObjects():
                result["fontFamilies"] = sorted(QFontDatabase.families())
                result["chineseFontAvailable"] = any(
                    token.casefold() in family.casefold()
                    for family in result["fontFamilies"]
                    for token in ("Microsoft YaHei", "SimSun", "SimHei", "Noto Sans CJK", "等线")
                )
                QTimer.singleShot(1200, lambda: run_scenes(self))

    product_main.QQmlApplicationEngine = SceneCaptureEngine
    print("Starting the real product-mode Qt 6 composition.", file=sys.stderr, flush=True)
    exit_code = product_main.main()
    result["applicationExitCode"] = exit_code
    if callback_errors:
        result["callbackErrors"] = callback_errors
        raise AssertionError("Qt 6 product scene run failed: " + callback_errors[0])
    if exit_code != 0:
        raise AssertionError(f"Product main returned {exit_code}")
    if len(result["screenshots"]) != 32:
        raise AssertionError(f"Expected 32 page/theme/density scenes, got {len(result['screenshots'])}")
    RESULT_PATH.parent.mkdir(parents=True, exist_ok=True)
    RESULT_PATH.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
