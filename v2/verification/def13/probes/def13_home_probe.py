from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
APP_ROOT = Path(__file__).resolve().parents[3] / "app"
sys.path.insert(0, str(APP_ROOT))

from PySide6.QtCore import QObject, Slot, QCoreApplication, QEvent, QPoint, QUrl, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine, QQmlComponent
from PySide6.QtQuick import QQuickWindow
from PySide6.QtQuickControls2 import QQuickStyle
from PySide6.QtTest import QTest
sys.path.insert(0, str(APP_ROOT / "tests"))
from test_gui_closure01 import _Context

TRACE = Path(__file__).resolve().parents[1] / "evidence" / "DEF13_HOME_PROBE_TRACE.txt"


def trace(value: str):
    with TRACE.open("a", encoding="utf-8") as stream:
        stream.write(value + "\n")
        stream.flush()


class History(_Context):
    def __init__(self, enabled: bool):
        super().__init__(enabled)
        self.refresh_calls: list[str] = []
        self.refresh_snapshots: list[dict[str, object]] = []

    @Slot(str)
    def refreshForWorkspace(self, workspace_id: str):
        workspace_id = str(workspace_id)
        self.refresh_calls.append(workspace_id)
        before = {"workspace_id": self.workspaceId, "run_count": len(self.runs)}
        if workspace_id == "WS-SYNTH-01":
            self.set_values(
                workspaceId=workspace_id,
                status="已读取合成记录",
                runs=[{"consistency": "verified", "run_state": "succeeded",
                       "task_state": "succeeded", "status_text": "合成操作已完成"}],
            )
        self.refresh_snapshots.append({
            "requested_workspace_id": workspace_id,
            "before": before,
            "after": {"workspace_id": self.workspaceId, "run_count": len(self.runs)},
        })


def run_case(mode: str, *, baseline: bool = False) -> dict[str, object]:
    trace(f"case-start {mode}")
    QQuickStyle.setStyle("Basic")
    engine = QQmlApplicationEngine()
    warnings: list[str] = []
    engine.warnings.connect(lambda rows: warnings.extend(item.toString() for item in rows))
    shell = _Context(False, mode)
    shell.set_values(savedName="合成空间", homeRecentStatus="有一条近期记录",
                     homeDeviceStatus="未采样", homeRunStatus="有一条运行记录",
                     deviceStatusSummary="当前没有设备采样。", deviceSampleCount=0,
                     deviceCpuText="", deviceMemoryText="", deviceState="idle",
                     modeNotice="仅合成数据；不连接真实业务库。")
    workspace = _Context(True)
    workspace.set_values(selectedId="WS-SYNTH-01", savedName="合成空间",
                         workspaces=[{"workspace_id": "WS-SYNTH-01"}], stale=False,
                         dirty=False, status="已读取", version=1, selectedEnabled=True)
    history = History(True)
    history.set_values(workspaceId="", status="尚未读取", runs=[],
                       hasSelection=False, detailIsLatestForCurrentWorkspace=False,
                       detailConsistency="none")
    plan = _Context(False)
    plan.set_values(belongsToSelectedWorkspace=False, lifecycle="none")
    context = engine.rootContext()
    for name, value in (
        ("shell", shell), ("workspaceCore", workspace),
        ("workspaceHistory", history), ("planPreview", plan),
        ("fileSearch", _Context(False)),
        ("fileRenamePreview", _Context(False)), ("fileTaskHistory", _Context(False)),
    ):
        context.setContextProperty(name, value)
    trace(f"context-set {mode}")
    page_path = APP_ROOT / "qml" / "pages" / "HomePage.qml"
    trace(f"before-source {mode} {page_path}")
    engine.addImportPath(str(APP_ROOT / "qml"))
    if baseline:
        qml_source = subprocess.run(
            ["git", "show", "3513ca33d6d90553ab151317a101dbf4a56f1697:v2/app/qml/pages/HomePage.qml"],
            cwd=Path(__file__).resolve().parents[4], check=True, capture_output=True,
        ).stdout
    else:
        qml_source = page_path.read_bytes()
    component = QQmlComponent(engine)
    component.setData(qml_source, QUrl.fromLocalFile(str(page_path)))
    root = component.create(context)
    load_errors = [item.toString() for item in component.errors()] + list(warnings)
    trace(f"source-loaded {mode} root={root is not None} errors={len(load_errors)}")
    if root is None:
        engine.clearComponentCache()
        engine.deleteLater()
        return {"mode": mode, "load_errors": load_errors, "loaded": False}
    window = QQuickWindow()
    window.setGeometry(0, 0, 1366, 900)
    root.setParentItem(window.contentItem())
    root.setWidth(1366)
    root.setHeight(900)
    window.show()
    QCoreApplication.processEvents()
    trace(f"shown {mode}")
    QTest.qWait(30)
    QCoreApplication.processEvents()
    run_summary = root.findChild(QObject, "homeRunSummary")
    task_summary = root.findChild(QObject, "homeTaskSummary")
    pocket = root.findChild(QObject, "homePocketTools")
    recent_card = root.findChild(QObject, "homeRecentTasksCard")
    routes: list[str] = []
    root.navigate.connect(routes.append)
    click_ok = False
    if pocket is not None and pocket.isVisible() and pocket.isEnabled():
        point = pocket.mapToScene(pocket.boundingRect().center())
        trace(f"before-click {mode} point={point.x()},{point.y()}")
        click_ok = QTest.mouseClick(
            window, Qt.MouseButton.LeftButton,
            pos=QPoint(round(point.x()), round(point.y())),
        ) is None
        QCoreApplication.processEvents()
        trace(f"after-click {mode} routes={routes}")
    payload = {
        "source": "baseline 3513ca33" if baseline else "working candidate",
        "mode": mode,
        "loaded": True,
        "load_errors": load_errors,
        "history_refresh_calls": list(history.refresh_calls),
        "history_refresh_snapshots": list(history.refresh_snapshots),
        "run_summary_text": run_summary.property("text") if run_summary else None,
        "task_summary_text": task_summary.property("text") if task_summary else None,
        "summary_texts_equal": bool(run_summary and task_summary
                                     and run_summary.property("text") == task_summary.property("text")),
        "same_card": bool(run_summary and task_summary and recent_card
                           and run_summary.parent() == task_summary.parent()),
        "run_summary_count": len(root.findChildren(QObject, "homeRunSummary")),
        "pocket_visible": bool(pocket and pocket.isVisible()),
        "pocket_click_attempted": bool(pocket and pocket.isVisible() and pocket.isEnabled()),
        "routes_after_pocket_click": routes,
        "click_result": click_ok,
    }
    window.close()
    engine.clearComponentCache()
    engine.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    QCoreApplication.processEvents()
    return payload


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path)
    parser.add_argument("--baseline", action="store_true")
    args = parser.parse_args()
    global TRACE
    TRACE = Path(__file__).resolve().parents[1] / "evidence" / (
        "DEF13_HOME_RED_PROBE_TRACE.txt" if args.baseline else "DEF13_HOME_GREEN_PROBE_TRACE.txt")
    TRACE.write_text("home probe started\n", encoding="utf-8")
    app = QGuiApplication.instance() or QGuiApplication([])
    rows = [run_case("product", baseline=args.baseline),
            run_case("demo", baseline=args.baseline)]
    payload = {
        "probe": "DEF13 HomePage isolated synthetic QML runtime and mouse route probe",
        "phase": "RED baseline reproduction" if args.baseline else "GREEN candidate verification",
        "cases": rows,
        "environment": {"PySide6": __import__("PySide6").__version__,
                        "QT_QPA_PLATFORM": os.environ["QT_QPA_PLATFORM"],
                        "viewport": "1366x900 logical pixels", "database": None},
        "scope": "synthetic bridges and read-only Qt UI; no formal tests or real business services",
    }
    rendered = json.dumps(payload, ensure_ascii=False, indent=2)
    print(rendered)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")
    errors = [case for case in rows if not case.get("loaded") or case.get("load_errors")]
    product = rows[0]
    if args.baseline:
        if (product.get("history_refresh_calls")
                or product.get("run_summary_text") != product.get("task_summary_text")
                or product.get("same_card")
                or product.get("routes_after_pocket_click") != ["all"]):
            errors.append({"assertion_failure": "baseline did not reproduce all expected red conditions"})
    elif (product.get("history_refresh_calls") != ["WS-SYNTH-01"]
            or product.get("run_summary_text") != "当前工作空间已读取 1 条运行记录。"
            or product.get("task_summary_text") != "最近一条记录：合成操作已完成"
            or not product.get("same_card")
            or product.get("routes_after_pocket_click") != ["device"]):
        errors.append({"assertion_failure": "product case did not satisfy DEF13 expectations"})
    demo = rows[1]
    if demo.get("history_refresh_calls") or not str(demo.get("run_summary_text", "")).startswith("演示示例："):
        errors.append({"assertion_failure": "demo case refreshed history or lost demo label"})
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
