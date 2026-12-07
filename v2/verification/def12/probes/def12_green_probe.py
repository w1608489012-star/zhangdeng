"""Focused DEF-12 synthetic probes; not a formal pytest or EE01 run."""

from __future__ import annotations

import json
import os
import sqlite3
import sys
from pathlib import Path
from types import SimpleNamespace

from PySide6.QtCore import QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickView


ROOT = Path(__file__).resolve().parents[4]
sys.path[:0] = [str(ROOT / "v2" / "app"), str(ROOT / "src")]

from domain.workflow_center_lab import WorkflowCenterLabAdapter
from domain.workspace_associations import WorkspaceAssociationBridge
from scenario_insight_bridge import ScenarioInsightBridge
from session_lifecycle import SessionLifecycleCoordinator


def _check(condition: bool, label: str) -> None:
    if not condition:
        raise AssertionError(label)


def _workflow_summary() -> dict[str, object]:
    adapter = object.__new__(WorkflowCenterLabAdapter)
    adapter._definition_is_supported = lambda definition: True
    row = {
        "workflow_id": "synthetic-workflow",
        "name": "合成跨模块工作流",
        "description": "",
        "version": 1,
        "enabled": False,
        "authorized_version": None,
        "deleted_at_utc": None,
        "definition": {"steps": [
            {"type": "workspace_check"},
            {"type": "approval"},
            {"type": "device_status"},
            {"type": "synthetic_unknown_step"},
        ]},
    }
    item = adapter._public_item(row)
    _check(item["supported"] is True, "synthetic supported definition changed")
    expected = "核对工作空间、等待人工审批、设备状态摘要、未知步骤类型"
    _check(item["step_summary"] == expected, "step summary lost an accurate step label")
    return {"supported": item["supported"], "step_summary": item["step_summary"]}


def _favorite_options_and_association() -> dict[str, object]:
    entries = (
        {"kind": "route", "target_id": "settings", "label": "设置"},
        {"kind": "workspace", "target_id": "workspace-target", "label": "合成工作空间"},
        {"kind": "skill", "target_id": "skill-target", "label": "合成技能"},
        {"kind": "application", "target_id": "app-target", "label": "合成应用"},
        {"kind": "directory", "target_id": "directory-target", "label": "合成目录"},
    )

    class FavoriteStore:
        def load(self):
            return SimpleNamespace(entries=entries)

    class Favorites:
        store = FavoriteStore()

        @staticmethod
        def _resolve(item):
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
        tasks=SimpleNamespace(store=local_store),
        editor=editor,
        selectedId="workspace-source",
    )
    bridge = WorkspaceAssociationBridge(core, Favorites(), None, None)
    options = bridge.favoriteOptions
    kinds = [item["kind"] for item in options]
    _check(kinds == ["workspace", "skill", "application", "directory"],
           "unsupported route favorite leaked or supported kinds disappeared")
    route_result = bridge.associateFavorite("route", "settings")
    _check(route_result is False, "route association must remain rejected")
    rows_after_route = connection.execute(
        "SELECT COUNT(*) FROM v2_workspace_associations",
    ).fetchone()[0]
    _check(rows_after_route == 0, "route rejection wrote association data")
    allowed_result = bridge.associateFavorite("workspace", "workspace-target")
    _check(allowed_result is True, "supported synthetic favorite association failed")
    data, status = bridge.store.load("workspace-source")
    _check(status == "loaded" and data["favorites"] == [{
        "kind": "workspace", "target_id": "workspace-target",
    }], "supported association did not persist to the isolated in-memory store")
    connection.close()
    return {"visible_kinds": kinds, "route_result": route_result,
            "association_store_after_route": rows_after_route,
            "supported_workspace_saved": allowed_result}


def _scenario_close_guard() -> dict[str, object]:
    bridge = ScenarioInsightBridge(None)
    bridge.setDraftDirty(True)
    _check(bridge.metaObject().indexOfSlot("prepareClose()") >= 0,
           "prepareClose is not exposed as a Qt slot")
    _check(bridge.prepareClose() is False, "dirty draft did not block close preflight")
    _check(bridge.dirty is True and bridge._closed is False,
           "failed preflight discarded draft or shut down the bridge")

    closers = []
    lifecycle = SessionLifecycleCoordinator()
    lifecycle.add_check("scenario-insight", bridge.prepareClose)
    lifecycle.add_closer("scenario-insight", lambda: (closers.append("closed"), bridge.shutdown())[1])
    blocked = lifecycle.prepare_close()
    _check(not blocked.success and blocked.component == "scenario-insight",
           "session lifecycle did not stop at the scenario close gate")
    _check(not closers and bridge.dirty and not bridge._closed,
           "a blocked lifecycle released scenario resources or draft")

    bridge.setDraftDirty(False)  # models the existing explicit discard/save path
    allowed = lifecycle.close()
    _check(allowed.success and bridge._closed and closers == ["closed"],
           "clean/explicitly resolved draft did not close normally")

    main_source = (ROOT / "v2" / "app" / "main.py").read_text(encoding="utf-8")
    checks = main_source.split("for name, check in (", 1)[1].split("    ):\n        lifecycle.add_check", 1)[0]
    scenario_pos = checks.find('(\"scenario-insight\", scenario_insight.prepareClose)')
    automation_pos = checks.find('(\"automation\", automation_rules.prepareClose)')
    _check(scenario_pos >= 0 and automation_pos > scenario_pos,
           "formal lifecycle registration/order missing")
    return {"dirty_prepare_close": False, "draft_retained": True,
            "closers_before_resolution": 0, "explicit_resolution_then_close": True,
            "main_check_precedes_automation_final_gate": True}


def _qml_condition_summaries(app: QGuiApplication) -> dict[str, str]:
    qml_file = ROOT / "v2" / "verification" / "def12" / "probes" / "condition_probe.qml"
    view = QQuickView()
    view.resize(900, 650)
    view.setSource(QUrl.fromLocalFile(str(qml_file)))
    errors = [error.toString() for error in view.errors()]
    _check(view.rootObject() is not None and not errors,
           "CoordinationPage probe failed to load: " + " | ".join(errors))
    view.show()
    app.processEvents()
    obj = view.rootObject()
    _check(obj is not None and obj.isVisible(), "offscreen QML page is not visible")
    runtime_errors = [error.toString() for error in view.errors()]
    _check(not runtime_errors, "CoordinationPage reported runtime QML errors: "
           + " | ".join(runtime_errors))

    cases = {
        "power_plugged": ({"power_state": "plugged_in"}, "供电状态：已接电"),
        "multiple_conditions": ({
            "power_state": "unplugged", "device_state": "severe",
            "queue_congested": True, "targets_configured": False,
        }, "设备状态：严重候选状态；供电状态：未接电；任务队列拥挤：是；已配置目标：否"),
        "empty": ({}, "未附加条件"),
        "unknown_key_hidden_from_raw_output": ({"secret_internal_key": "private-value"},
                                                "未识别条件 1 项，需核查"),
        "invalid_known_value": ({"power_state": "unexpected"}, "供电状态：未知，需核查"),
    }
    observed = {}
    for name, (conditions, expected) in cases.items():
        _check(obj.setProperty("conditions", conditions), "failed to set QML condition input")
        app.processEvents()
        actual = str(obj.property("summary"))
        _check(actual == expected, f"QML summary mismatch for {name}: {actual!r}")
        if name == "unknown_key_hidden_from_raw_output":
            _check("private-value" not in actual and "secret_internal_key" not in actual,
                   "unknown condition exposed raw internal values")
        observed[name] = actual
    array_summary = str(obj.property("arraySummary"))
    null_summary = str(obj.property("nullSummary"))
    _check(array_summary == "条件信息无法核实", "native QML array was not identified as malformed")
    _check(null_summary == "条件信息无法核实", "null conditions were not marked as unverified")
    observed["malformed_array"] = array_summary
    observed["missing_value"] = null_summary
    qml_source = (ROOT / "v2" / "app" / "qml" / "pages" / "CoordinationPage.qml").read_text(
        encoding="utf-8",
    )
    _check("JSON.stringify(modelData.conditions || {})" not in qml_source,
           "scenario card still binds raw JSON")
    observed["render_environment"] = (
        f"offscreen visible QQuickView; logical={view.width()}x{view.height()}; "
        f"PySide6={__import__('PySide6').__version__}; "
        f"QT_QPA_PLATFORM={os.environ.get('QT_QPA_PLATFORM', '')}"
    )
    observed["qml_runtime_errors"] = runtime_errors
    view.close()
    app.processEvents()
    return observed


def main() -> None:
    app = QGuiApplication.instance() or QGuiApplication([])
    results = {
        "workflow_summary": _workflow_summary(),
        "workspace_favorite_association": _favorite_options_and_association(),
        "scenario_close_guard": _scenario_close_guard(),
        "qml_condition_summary": _qml_condition_summaries(app),
        "scope": "synthetic memory-only data; isolated CoordinationPage QML; not product-service assembly",
    }
    print(json.dumps(results, ensure_ascii=False, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
