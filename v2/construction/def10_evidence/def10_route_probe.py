from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
REPO = Path(__file__).resolve().parents[3]
APP = REPO / "v2" / "app"
sys.path.insert(0, str(APP))
sys.path.insert(0, str(REPO / "src"))

from PySide6 import __version__ as pyside_version
from PySide6.QtCore import QObject, QUrl, qVersion
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine
from domain.ui_feature_commands import (
    EXPECTED_UI_IDS,
    StableUiFeatureCommandProvider,
    _parse_feature_catalog,
)

BASELINE = "0ab61576abcff6be464f42321e61ec3a573eeb2f"


def git_show(revision: str, path: str) -> str:
    return subprocess.run(
        ["git", "show", f"{revision}:{path}"], cwd=REPO,
        check=True, capture_output=True, text=True, encoding="utf-8",
    ).stdout


def open_qml(path: Path):
    engine = QQmlApplicationEngine()
    engine.load(QUrl.fromLocalFile(str(path)))
    roots = engine.rootObjects()
    if not roots:
        raise RuntimeError(f"QML load failed: {path}")
    return engine, roots[0]


def main() -> None:
    app = QGuiApplication.instance() or QGuiApplication([])
    rows = _parse_feature_catalog()
    commands = list(StableUiFeatureCommandProvider().commands())
    assert len(rows) == 43 and {row["id"] for row in rows} == set(EXPECTED_UI_IDS)
    assert len(commands) == 43 and len({c.command_id for c in commands}) == 43
    command_by_id = {c.target_id: c for c in commands}
    target_ids = {
        "automation-workspace-plan": ("automation", "runs", "conditional"),
        "workflow-approval-preview": ("workflow-center", "workflows", "conditional"),
    }
    for identifier, expected in target_ids.items():
        row = next(r for r in rows if r["id"] == identifier)
        assert (row["route"], row.get("section", ""), row["availability"]) == expected
        cmd = command_by_id[identifier]
        assert cmd.command_id == f"ui.feature.{identifier}"
        assert cmd.action == "ui_feature" and cmd.target_type == "ui_feature"
        assert cmd.target_id == identifier

    old_catalog = git_show(BASELINE, "v2/app/qml/pages/FeatureCatalog.js")
    old_automation = git_show(BASELINE, "v2/app/qml/pages/AutomationPage.qml")
    assert 'id: "automation-workspace-plan", label: "规则触发的工作空间计划", kind: "对话框 / 预览", route: "automation", section: "plan", capability: "automation", availability: "not_wired"' in old_catalog
    assert 'id: "workflow-approval-preview", label: "工作流审批预览", kind: "对话框 / 预览", route: "workflow-center", section: "preview", capability: "workflow", availability: "not_wired"' in old_catalog
    old_select = old_automation.split("function selectSection(value)", 1)[1].split("function scheduleDraftSummary", 1)[0]
    assert 'selectedSection = value' in old_select and 'value = "runs"' not in old_select
    print("RED baseline: #33 was not_wired at automation/plan; #35 was not_wired at workflow-center/preview; legacy plan selection remained on the placeholder.")

    automation_engine, automation = open_qml(APP / "qml" / "pages" / "AutomationPage.qml")
    assert automation.property("automationLabEnabled") is False
    assert automation.selectSection("plan") is True
    assert automation.property("selectedSection") == "runs"
    assert automation.selectSection("runs") is True
    assert automation.selectSection("unknown") is False
    assert automation.property("selectedSection") == "runs"
    runs_unavailable = automation.findChild(QObject, "automationRunsUnavailable")
    assert runs_unavailable is not None and runs_unavailable.property("visible") is True
    print("GREEN automation QML: legacy plan selection lands on existing runs view; disconnected mode visibly stays unavailable; no plan generation, authorization, approval, or execution method is invoked.")

    workflow_engine, workflow = open_qml(APP / "qml" / "pages" / "WorkflowCenterPage.qml")
    assert workflow.selectSection("workflows") is True
    assert workflow.property("selectedSection") == "workflows"
    fallback = workflow.property("workflowBridge")
    assert fallback.property("pendingApproval").isNull()
    assert fallback.property("crossModuleEnabled").toBool() is False
    print("GREEN workflow QML: route lands on workflows view; disconnected fallback has no pending approval and no cross-module approval capability.")

    all_engine, all_page = open_qml(APP / "qml" / "pages" / "AllFeaturesPage.qml")
    for capability in ("automation", "workflow"):
        route = "automation" if capability == "automation" else "workflow-center"
        state = str(all_page.featureState({"route": route, "capability": capability,
                                           "availability": "conditional"}))
        assert state == "disconnected", (capability, state)
    print("GREEN status fallback: with services not assembled, #33/#35 resolve to disconnected rather than not_wired or success.")

    workflow_source = (APP / "qml" / "pages" / "WorkflowCenterPage.qml").read_text(encoding="utf-8")
    guards = (
        'visible: root.workflowBridge.crossModuleEnabled && Boolean(root.workflowBridge.pendingApproval)',
        'enabled: root.workflowBridge.crossModuleEnabled && root.workflowBridge.pendingApproval',
        '&& !root.workflowBridge.unresolved && !root.workflowBridge.runnerBusy',
    )
    assert all(token in workflow_source for token in guards)
    automation_source = (APP / "qml" / "pages" / "AutomationPage.qml").read_text(encoding="utf-8")
    assert 'root.automationBridge.runHistory' in automation_source
    assert 'root.automationBridge.runDetails.state === "awaiting_confirmation"' in automation_source
    assert 'enabled: !root.automationBridge.unresolved' in automation_source
    print("GREEN guard audit: automation view uses actual runHistory; decline requires an awaiting-confirmation item and unresolved=false. Workflow approval remains gated by crossModuleEnabled, pendingApproval, unresolved=false, and runnerBusy=false.")
    print(f"ENV: PySide6 {pyside_version}; Qt {qVersion()}; QT_QPA_PLATFORM={os.environ['QT_QPA_PLATFORM']}; no main.py/database/user-profile service assembly.")
    print("LIMIT: isolated offscreen QML route/status fallback probe only; no live service data, native Windows interaction, formal pytest, or EE01.")
    del automation_engine, workflow_engine, all_engine
    app.processEvents()


if __name__ == "__main__":
    main()
