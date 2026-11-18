"""Temporary UAT03 launcher: adds a duplicate synthetic workspace via V1 service.
No product source is changed. All generated data is kept under this evidence folder
and removed by the application's normal shutdown path.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
EVIDENCE = ROOT / "v2" / "verification" / "workspace-mmlr-uat03-evidence"
LABEL = os.environ.get("UAT_LABEL", "run")
WINDOW_SIZE = os.environ.get("UAT_WINDOW_SIZE", "1366x768")
WINDOW_WIDTH, WINDOW_HEIGHT = (int(part) for part in WINDOW_SIZE.lower().split("x", 1))
TEMP_PARENT = EVIDENCE / f"isolated-temp-{LABEL}"
EVENTS = EVIDENCE / f"runtime-events-{LABEL}.jsonl"
TEMP_PARENT.mkdir(parents=True, exist_ok=True)
EVENTS.unlink(missing_ok=True)
tempfile.tempdir = str(TEMP_PARENT)
sys.path.insert(0, str(ROOT / "v2" / "app"))

def digest(value: object) -> str:
    return hashlib.sha256(str(value).encode("utf-8")).hexdigest()

def record(event: dict) -> None:
    with EVENTS.open("a", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(event, ensure_ascii=True, sort_keys=True) + "\n")

import main as app_main
from domain.workspace_core import WorkspaceEditor
from domain.workspace_history import WorkspaceHistoryAdapter
from workspace_core_bridge import WorkspaceCoreBridge

original_create = app_main.create_isolated_bridge
original_select = WorkspaceEditor.select_workspace
original_history_refresh = WorkspaceHistoryAdapter.refresh
original_history_select = WorkspaceHistoryAdapter.select_run
original_close = WorkspaceCoreBridge.close
target = {"id": None, "duplicate": None}

def instrumented_create(*args, **kwargs):
    bridge = original_create(*args, **kwargs)
    target_snapshot = bridge.editor.saved
    target_id = bridge.editor.selected_workspace_id
    if target_snapshot is None or target_id is None:
        raise RuntimeError("plan fixture was not selected")
    duplicate_id = bridge.editor.repository.workspace_service.create_workspace(
        target_snapshot.name,
        "同名合成对象，仅用于本次稳定身份选择验收；无启动目标。",
        [],
    )
    target["id"] = target_id
    target["duplicate"] = duplicate_id
    record({
        "event": "seed",
        "same_display_name": True,
        "target_id_sha256": digest(target_id),
        "duplicate_id_sha256": digest(duplicate_id),
        "target_items": len(target_snapshot.items),
        "duplicate_items": 0,
        "temp_root_relative": "v2/verification/workspace-mmlr-uat03-evidence/isolated-temp",
    })

    def observed_select(self, workspace_id):
        result = original_select(self, workspace_id)
        record({
            "event": "workspace_select",
            "selected_matches_plan_target": str(workspace_id) == target["id"],
            "selected_matches_duplicate": str(workspace_id) == target["duplicate"],
            "accepted": bool(result),
            "editor_id_matches_plan_target": self.selected_workspace_id == target["id"],
            "draft_dirty": bool(self.dirty),
        })
        return result

    WorkspaceEditor.select_workspace = observed_select
    return bridge

def observed_history_refresh(self, expected_workspace_id=None):
    before = int(self.store.connection.total_changes)
    result = original_history_refresh(self, expected_workspace_id)
    after = int(self.store.connection.total_changes)
    record({
        "event": "history_refresh",
        "workspace_matches_plan_target": self.workspace_id == target["id"],
        "read_only_total_changes_before": before,
        "read_only_total_changes_after": after,
        "read_only": before == after,
        "run_count": len(self.runs),
        "detail_present": self.detail is not None,
    })
    return result

def observed_history_select(self, index, expected_workspace_id=None):
    before = int(self.store.connection.total_changes)
    result = original_history_select(self, index, expected_workspace_id)
    after = int(self.store.connection.total_changes)
    record({
        "event": "history_detail",
        "workspace_matches_plan_target": self.workspace_id == target["id"],
        "accepted": bool(result),
        "read_only_total_changes_before": before,
        "read_only_total_changes_after": after,
        "read_only": before == after,
        "detail_consistency": getattr(self.detail, "consistency", None),
        "detail_present": self.detail is not None,
    })
    return result

def observed_close(self):
    resource = getattr(self, "_isolated_resource", None)
    root = resource.root if resource is not None else None
    database = resource.database_path if resource is not None else None
    store = getattr(getattr(self, "tasks", None), "store", None)
    connection = getattr(store, "connection", None)
    table_counts = {}
    if connection is not None:
        tables = {
            str(row[0])
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        for table in ("workspace_runs", "tasks", "task_events", "permission_audit", "workspace_plans"):
            if table in tables:
                table_counts[table] = int(
                    connection.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
                )
    original_close(self)
    record({
        "event": "cleanup",
        "table_counts_before_shutdown": table_counts,
        "temp_root_removed": bool(root is not None and not root.exists()),
        "database_removed": bool(database is not None and not database.exists()),
    })

original_engine = app_main.QQmlApplicationEngine
class UatSizedEngine(original_engine):
    def load(self, url):
        super().load(url)
        roots = self.rootObjects()
        if roots:
            roots[0].resize(WINDOW_WIDTH, WINDOW_HEIGHT)
            record({"event": "qt_window_size_requested", "requested": [WINDOW_WIDTH, WINDOW_HEIGHT], "qml_size": [int(roots[0].width()), int(roots[0].height())]})

app_main.QQmlApplicationEngine = UatSizedEngine
app_main.create_isolated_bridge = instrumented_create
WorkspaceHistoryAdapter.refresh = observed_history_refresh
WorkspaceHistoryAdapter.select_run = observed_history_select
WorkspaceCoreBridge.close = observed_close

sys.argv = [str(ROOT / "v2" / "app" / "main.py"), "--dev-isolated-db", "--dev-plan-lab"]
raise SystemExit(app_main.main())

