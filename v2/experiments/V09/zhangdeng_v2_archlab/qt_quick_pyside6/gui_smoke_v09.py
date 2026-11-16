"""V09: actually instantiate the Qt Quick UI, exercise bindings, and exit.

Run on Windows hosted runner with Qt's offscreen platform. No user's files,
no network calls, and no simulated claim of interactive Windows 11 UAT.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

# The smoke test intentionally avoids a display/interactive login requirement.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_BACKEND", "software")

from PySide6.QtCore import QObject, QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QQuickWindow
from main import Bridge

PAGES = {
    "首页": "v09_page_home",
    "工作空间": "v09_page_workspace",
    "文件工具": "v09_page_files",
    "设置中心": "v09_page_settings",
}


def require(condition: bool, description: str) -> None:
    if not condition:
        raise AssertionError(description)


def main() -> int:
    app = QGuiApplication.instance() or QGuiApplication(sys.argv)
    engine = QQmlApplicationEngine()
    warnings: list[str] = []
    engine.warnings.connect(lambda items: warnings.extend(map(str, items)))
    bridge = Bridge()
    engine.rootContext().setContextProperty("demoBridge", bridge)
    qml_path = Path(__file__).with_name("Main.qml")
    engine.load(QUrl.fromLocalFile(str(qml_path)))
    app.processEvents()
    roots = engine.rootObjects()
    require(len(roots) == 1, f"Expected one QML root; got {len(roots)}. Warnings: {warnings}")
    window = roots[0]
    require(isinstance(window, QQuickWindow), "Root is not a real Qt Quick window")
    require(window.objectName() == "v09_window", "Wrong QML root")
    require(window.property("width") >= 900, "Insufficient initial window width")
    require(window.property("height") >= 650, "Insufficient initial window height")
    require("掌灯" in window.title(), "Window title is not the 掌灯 prototype")

    page_objs = {page: window.findChild(QObject, object_name) for page, object_name in PAGES.items()}
    require(all(page_objs.values()), "One or more page components were not instantiated")
    ui_dirty = window.findChild(QObject, "v09_dirty")
    ui_status = window.findChild(QObject, "v09_status")
    ui_result = window.findChild(QObject, "v09_result")
    require(ui_status is not None and ui_result is not None and ui_dirty is not None, "Status binding controls missing")

    checks: list[str] = ["qml_engine_loaded", "native_qquick_window_instantiated", "four_pages_instantiated"]
    for page in PAGES:
        bridge.navigate(page)
        app.processEvents()
        for other, obj in page_objs.items():
            require(bool(obj.property("visible")) == (other == page),
                    f"Wrong page visible for {page}: {other}")
        checks.append("navigate_" + PAGES[page])

    bridge.navigate("工作空间")
    bridge.edit("V09 Qt Quick 烟测草稿")
    app.processEvents()
    require(bridge.model.dirty, "Edited workspace should be marked dirty")
    require("未保存草稿" in str(ui_dirty.property("text")), "Dirty-state feedback absent")
    bridge.save()
    app.processEvents()
    require(not bridge.model.dirty, "Saved workspace still marked dirty")
    require("已保存版一致" in str(ui_dirty.property("text")), "Saved-state UI binding absent")
    require(bridge.model.saved_name == "V09 Qt Quick 烟测草稿", "Workspace save did not update model")
    bridge.previewWorkspace()
    app.processEvents()
    require(str(ui_status.property("text")) == bridge.model.status,
            "QML status label did not reflect workspace preview")
    checks.append("workspace_edit_save_preview_bindings")

    bridge.navigate("文件工具")
    bridge.searchFiles("报告")
    app.processEvents()
    require(len(bridge.model.results) > 0, "Fixture search produced no results")
    bridge.previewRename()
    app.processEvents()
    require(len(bridge.model.plan) > 0, "Synthetic rename preview not generated")
    require(str(ui_result.property("text")) == bridge.model.result,
            "QML result label did not reflect rename preview")
    bridge.confirmRename()
    app.processEvents()
    require(bridge.model.confirmed, "Synthetic confirmation failed")
    checks.append("search_preview_confirm_bindings")

    bridge.navigate("设置中心")
    bridge.setTheme("dark")
    bridge.setDensity("compact")
    app.processEvents()
    require(bridge.model.theme == "dark" and bridge.model.density == "compact",
            "Settings state was not updated")
    require(window.property("inset") == 12, "Density binding not propagated to QML")
    bridge.resetSettings()
    app.processEvents()
    require(bridge.model.theme == "light" and bridge.model.density == "standard",
            "Settings were not reset")
    checks.append("theme_density_reset_bindings")

    bridge.cancelDemo()
    app.processEvents()
    require(str(ui_status.property("text")) == bridge.model.status,
            "Task cancellation feedback did not reach QML")
    checks.append("cancel_status_binding")

    # Fail on component creation/import/binding warnings, not OS-level font noise.
    require(not warnings, f"QML engine warnings: {warnings}")
    checks.append("no_qml_engine_warnings")

    result = {
        "schema": "zhangdeng_v2_v09_qt_smoke_1",
        "platform": sys.platform,
        "qt_platform": os.environ.get("QT_QPA_PLATFORM"),
        "qt_backend": os.environ.get("QT_QUICK_BACKEND"),
        "window": "QQuickWindow",
        "checks": checks,
        "passed": len(checks),
        "failed": 0,
        "real_file_operations": False,
        "interactive_windows11_uat": "NOT_RUN",
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    window.close()
    app.processEvents()
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(json.dumps({"schema": "zhangdeng_v2_v09_qt_smoke_1", "error": str(exc), "failed": 1}, ensure_ascii=False), file=sys.stderr)
        raise SystemExit(1)
