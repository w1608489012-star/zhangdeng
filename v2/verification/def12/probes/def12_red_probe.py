"""Replay DEF-12 RED observations from the approved pre-fix product commit."""

from __future__ import annotations

import json
import sqlite3
import subprocess
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace

from PySide6.QtCore import QCoreApplication


ROOT = Path(__file__).resolve().parents[4]
BASELINE = "ff1a08c13ad13d33563a3ec2c11375074c077a72"
sys.path[:0] = [str(ROOT / "v2" / "app"), str(ROOT / "src")]

from session_lifecycle import SessionLifecycleCoordinator


def _source_at_baseline(relative_path: str) -> str:
    return subprocess.check_output(
        ["git", "show", f"{BASELINE}:{relative_path}"],
        cwd=ROOT,
        text=True,
        encoding="utf-8",
    )


def _module_at_baseline(name: str, relative_path: str) -> ModuleType:
    source = _source_at_baseline(relative_path)
    module = ModuleType(name)
    module.__file__ = str(ROOT / relative_path)
    exec(compile(source, module.__file__, "exec"), module.__dict__)
    return module


def main() -> None:
    app = QCoreApplication.instance() or QCoreApplication([])
    del app

    workflow_module = _module_at_baseline(
        "def12_baseline_workflow_center_lab", "v2/app/domain/workflow_center_lab.py",
    )
    workflow = object.__new__(workflow_module.WorkflowCenterLabAdapter)
    workflow._definition_is_supported = lambda definition: True
    row = {
        "workflow_id": "synthetic-workflow", "name": "合成跨模块工作流",
        "description": "", "version": 1, "enabled": False,
        "authorized_version": None, "deleted_at_utc": None,
        "definition": {"steps": [
            {"type": "workspace_check"}, {"type": "approval"},
            {"type": "device_status"},
        ]},
    }
    item = workflow._public_item(row)
    print("baseline_workflow_supported=", item["supported"])
    print("baseline_workflow_step_summary=", item["step_summary"])

    association_module = _module_at_baseline(
        "def12_baseline_workspace_associations", "v2/app/domain/workspace_associations.py",
    )

    class FavoriteStore:
        def load(self):
            return SimpleNamespace(entries=(
                {"kind": "route", "target_id": "settings", "label": "设置"},
                {"kind": "workspace", "target_id": "workspace-target", "label": "合成工作空间"},
            ))

    class Favorites:
        store = FavoriteStore()

        @staticmethod
        def _resolve(_item):
            return True, "synthetic", "合成对象可用"

    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    local_store = SimpleNamespace(connection=connection)
    editor = SimpleNamespace(
        repository=SimpleNamespace(
            get_workspace=lambda workspace_id: {"workspace_id": workspace_id},
        ),
        selected_workspace_id="workspace-source",
    )
    core = SimpleNamespace(
        tasks=SimpleNamespace(store=local_store), editor=editor,
        selectedId="workspace-source",
    )
    associations = association_module.WorkspaceAssociationBridge(core, Favorites(), None, None)
    print("baseline_favorite_option_kinds=", [row["kind"] for row in associations.favoriteOptions])
    print("baseline_route_association_result=", associations.associateFavorite("route", "settings"))
    print("baseline_association_row_count=", connection.execute(
        "SELECT COUNT(*) FROM v2_workspace_associations",
    ).fetchone()[0])

    bridge_module = _module_at_baseline(
        "def12_baseline_scenario_insight_bridge", "v2/app/scenario_insight_bridge.py",
    )
    bridge = bridge_module.ScenarioInsightBridge(None)
    bridge.setDraftDirty(True)
    lifecycle = SessionLifecycleCoordinator()
    closed = []
    lifecycle.add_closer("scenario-insight", lambda: (bridge.shutdown(), closed.append(True))[0])
    result = lifecycle.close()
    print("baseline_scenario_prepareClose_present=", callable(getattr(bridge, "prepareClose", None)))
    main_source = _source_at_baseline("v2/app/main.py")
    print("baseline_main_scenario_lifecycle_check_present=",
          '"scenario-insight", scenario_insight.prepareClose' in main_source)
    print("baseline_lifecycle_close_success=", result.success)
    print("baseline_bridge_closed_with_dirty_draft=", bridge._closed and bridge.dirty)

    qml = _source_at_baseline("v2/app/qml/pages/CoordinationPage.qml")
    conditions = {"power_state": "plugged_in", "targets_configured": True}
    print("baseline_raw_json_binding_present=",
          "JSON.stringify(modelData.conditions || {})" in qml)
    print("baseline_condition_display=", "条件：" + json.dumps(
        conditions, ensure_ascii=False, separators=(",", ":"),
    ))
    connection.close()


if __name__ == "__main__":
    main()
