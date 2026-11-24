"""Reviewed child: independently reopen and read the REALUSE04 test store.

This process never starts an application. It accepts only a test-owned
LocalAppData root supplied by the exact parent test and emits synthetic facts.
"""
from __future__ import annotations

import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve()
APP_ROOT = HERE.parents[2]
REPOSITORY_ROOT = HERE.parents[4]
sys.path[:0] = [str(APP_ROOT), str(REPOSITORY_ROOT / "src")]

if len(sys.argv) != 2:
    raise SystemExit(2)

from domain.plan_preview import PlanPreviewAdapter  # noqa: E402
from domain.workspace_execution_lab import WorkspaceExecutionLabAdapter  # noqa: E402
from domain.workspace_history import WorkspaceHistoryAdapter  # noqa: E402
from domain.user_application_workspace_lab import UserSelectedApplicationAdapter  # noqa: E402
from workspace_core_bridge import create_persistent_app_workspace_bridge  # noqa: E402


core = create_persistent_app_workspace_bridge(
    REPOSITORY_ROOT, local_app_data_root=Path(sys.argv[1]),
)
registration = None
try:
    fixture = core._user_application_fixture
    plan = PlanPreviewAdapter(
        core.editor.repository.workspace_service,
        core.editor.repository,
        core.editor,
    )
    history = WorkspaceHistoryAdapter(core.tasks.store)
    registration = UserSelectedApplicationAdapter(
        core.tasks, core.editor, fixture,
        isolated_root=core.isolated_root,
        database_path=core.isolated_database_path,
        plan_adapter=plan,
    )
    registration.restore_registered_targets()
    core._user_application_adapter = registration
    core.register_resource_closer(registration.close)
    execution = WorkspaceExecutionLabAdapter(
        core, plan, history, fixture_override=fixture,
        persistent_restore=True,
    )
    workspace_id = str(core.editor.selected_workspace_id)
    saved = core.editor.saved
    targets = [int(item.target_id) for item in saved.items]
    rows = {int(item["target_id"]): item for item in registration.registered_targets}
    facts = {
        "workspace_id": workspace_id,
        "version": int(saved.version),
        "target_ids": targets,
        "target_count": len(targets),
        "registered_count": len(rows),
        "authorized_count": sum(bool(rows.get(target_id, {}).get("authorized")) for target_id in targets),
        "available_count": sum(bool(rows.get(target_id, {}).get("available")) for target_id in targets),
        "run_count": len(core.tasks.store.workspace_runs(workspace_id, limit=1001)),
        "execution_state": execution.state,
    }
    print(json.dumps(facts, ensure_ascii=False, sort_keys=True))
finally:
    core.close()
