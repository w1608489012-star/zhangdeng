from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QObject, Property, Signal, QCoreApplication, QEvent, QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickView
from PySide6.QtQuickControls2 import QQuickStyle


class DynamicBridge(QObject):
    changed = Signal()

    def __init__(self, **values):
        super().__init__()
        self.values = values

    @Property(bool, notify=changed)
    def enabled(self):
        return bool(self.values.get("enabled", False))

    @Property(str, notify=changed)
    def state(self):
        return str(self.values.get("state", "unknown"))

    @Property(str, notify=changed)
    def diskStatus(self):
        return str(self.values.get("diskStatus", ""))

    @Property(str, notify=changed)
    def statusCode(self):
        return str(self.values.get("statusCode", "unknown"))

    @Property(str, notify=changed)
    def sessionMode(self):
        return str(self.values.get("sessionMode", "unknown"))


def one_case(*, fav_code: str, fav_text: str, workspace_history: bool,
             file_history: bool, diagnostics_enabled: bool, diagnostics_state: str):
    view = QQuickView()
    view.resize(900, 650)
    ctx = view.rootContext()
    shell = DynamicBridge(sessionMode="product", modeLabel="正式模式",
                          modeNotice="本地会话", currentPage="settings")
    favorites = DynamicBridge(statusCode=fav_code, diskStatus=fav_text)
    workspace = DynamicBridge(enabled=workspace_history)
    file_task_history = DynamicBridge(enabled=file_history)
    diagnostics = DynamicBridge(enabled=diagnostics_enabled, state=diagnostics_state)
    for name, obj in (("shell", shell), ("favoritesStore", favorites),
                      ("workspaceHistory", workspace), ("fileTaskHistory", file_task_history),
                      ("deviceCore04", diagnostics)):
        ctx.setContextProperty(name, obj)
    qml = Path(__file__).with_name("def13_settings_probe.qml")
    view.setSource(QUrl.fromLocalFile(str(qml)))
    errors = [item.toString() for item in view.errors()]
    root = view.rootObject()
    if root is None:
        view.close()
        return {"loaded": False, "load_errors": errors}
    view.show()
    QCoreApplication.processEvents()
    result = {
        "loaded": True,
        "load_errors": errors,
        "favorite_status": root.property("def13FavoriteStatus"),
        "favorite_status_color": root.property("def13FavoriteColor"),
        "history_status": root.property("def13HistoryStatus"),
        "diagnostics_status": root.property("def13DiagnosticsStatus"),
        "diagnostics_status_color": root.property("def13DiagnosticsColor"),
        "input_facts": {"favorite_status_code": fav_code,
                         "workspace_history_enabled": workspace_history,
                         "file_history_enabled": file_history,
                         "diagnostics_enabled": diagnostics_enabled,
                         "diagnostics_state": diagnostics_state},
    }
    view.close()
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    QCoreApplication.processEvents()
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    QQuickStyle.setStyle("Basic")
    app = QGuiApplication.instance() or QGuiApplication([])
    cases = [
        one_case(fav_code="loaded", fav_text="常用入口已从 V2 收藏文件读取。",
                 workspace_history=True, file_history=False,
                 diagnostics_enabled=False, diagnostics_state="idle"),
        one_case(fav_code="missing", fav_text="本机 V2 收藏文件尚不存在；添加后会保存。",
                 workspace_history=False, file_history=True,
                 diagnostics_enabled=True, diagnostics_state="idle"),
        one_case(fav_code="corrupt", fav_text="收藏文件损坏；已保留原文件并阻止覆盖。",
                 workspace_history=False, file_history=False,
                 diagnostics_enabled=True, diagnostics_state="failed"),
    ]
    payload = {
        "probe": "DEF13 SettingsPage bridge-derived service status synthetic QML probe",
        "cases": cases,
        "environment": {"PySide6": __import__("PySide6").__version__,
                        "QT_QPA_PLATFORM": os.environ["QT_QPA_PLATFORM"],
                        "viewport": "900x650 logical pixels", "database": None},
        "scope": "synthetic bridge properties only; no persistence writes or real diagnostics",
    }
    rendered = json.dumps(payload, ensure_ascii=False, indent=2)
    print(rendered)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")
    checks = [
        cases[0]["favorite_status"] == "常用入口已从 V2 收藏文件读取。",
        cases[0]["history_status"] == "工作空间任务历史已接入当前会话 · 只读",
        "当前未接入本会话" in cases[0]["diagnostics_status"],
        cases[1]["history_status"] == "文件任务历史已接入当前会话 · 只读",
        "服务已接入" in cases[1]["diagnostics_status"],
        cases[2]["favorite_status"].startswith("收藏文件损坏"),
        "失败" in cases[2]["diagnostics_status"],
        all(case["loaded"] and not case["load_errors"] for case in cases),
    ]
    return 0 if all(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
