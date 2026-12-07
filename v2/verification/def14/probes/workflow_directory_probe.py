from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[4]
APP_ROOT = ROOT / "v2" / "app"
SRC_ROOT = ROOT / "src"
for value in (APP_ROOT, SRC_ROOT, APP_ROOT / "tests"):
    if str(value) not in sys.path:
        sys.path.insert(0, str(value))

from test_product_realuse04 import PersistentSession  # noqa: E402
from domain.file_search import FileSearchAdapter  # noqa: E402
from domain.persistent_file_directories import PersistentFileDirectoryRegistry  # noqa: E402
from domain.workflow_center_lab import WorkflowCenterLabAdapter  # noqa: E402
from super_brain.automation import WorkspaceService  # noqa: E402


def scalar(store, query: str) -> int:
    return int(store.connection.execute(query).fetchone()[0])


def main() -> int:
    evidence_dir = ROOT / "v2" / "verification" / "def14"
    with tempfile.TemporaryDirectory(prefix="def14-directory-workflow-") as temporary:
        temp_root = Path(temporary)
        local_app_data = temp_root / "local-app-data"
        session = PersistentSession(local_app_data)
        registry = None
        search_adapter = None
        try:
            core = session.core
            store = core.tasks.store
            directory = temp_root / "synthetic-authorized-directory"
            directory.mkdir()
            (directory / "synthetic-file.txt").write_text("synthetic metadata only", encoding="utf-8")
            registry = PersistentFileDirectoryRegistry(
                core.tasks, store, isolated_root=core.isolated_root,
                database_path=core.isolated_database_path,
            )
            key = registry.register(str(directory), recursive=False)
            directory_id = registry.grant(key, "filesystem.search")
            registry.grant(key, "filesystem.open_directory")
            search_adapter = FileSearchAdapter(
                core.tasks, store, isolated_root=core.isolated_root,
                database_path=core.isolated_database_path, directory_registry=registry,
            )
            core.register_resource_closer(registry.close)
            core.register_resource_closer(search_adapter.close)
            core.set_file_search_adapter(search_adapter)

            workspace_id = WorkspaceService(core.tasks).create_workspace(
                "DEF14 合成目录空间", "只验证授权目录身份映射，不打开目录。",
                [("directory", directory_id)],
            )
            adapter = WorkflowCenterLabAdapter(
                core, manual_run_enabled=True, cross_module_enabled=True,
                automation_source_enabled=False,
            )
            adapter.bind_workspace_execution(session.execution)
            task_count_before_reads = scalar(store, "SELECT COUNT(*) FROM tasks")
            changes_before_granted_reads = store.connection.total_changes
            granted_snapshot, granted_reason = adapter._workspace_target_records(workspace_id)
            listed = adapter.available_workspaces
            changes_after_granted_reads = store.connection.total_changes
            if granted_snapshot is None:
                raise AssertionError({"granted_snapshot": granted_snapshot, "reason": granted_reason})
            directory_fact = granted_snapshot["targets"][0]
            if directory_fact["target_type"] != "directory" or not directory_fact.get("identity"):
                raise AssertionError(directory_fact)
            listed_workspace = next((row for row in listed
                                     if row["workspace_id"] == workspace_id), None)
            if listed_workspace is None or not listed_workspace["available"]:
                raise AssertionError(listed)

            revoked = registry.revoke(key, "filesystem.open_directory")
            changes_before_revoked_reads = store.connection.total_changes
            denied_snapshot, denied_reason = adapter._workspace_target_records(workspace_id)
            denied_listing = adapter.available_workspaces
            changes_after_revoked_reads = store.connection.total_changes
            if not revoked or denied_snapshot is not None or not denied_reason:
                raise AssertionError({"revoked": revoked, "reason": denied_reason})
            denied_workspace = next((row for row in denied_listing
                                     if row["workspace_id"] == workspace_id), None)
            if denied_workspace is None or denied_workspace["available"]:
                raise AssertionError(denied_listing)

            registry.grant(key, "filesystem.open_directory")
            changes_before_restored_read = store.connection.total_changes
            restored_snapshot, restored_reason = adapter._workspace_target_records(workspace_id)
            changes_after_restored_read = store.connection.total_changes
            if restored_snapshot is None:
                raise AssertionError({"restored_snapshot": restored_snapshot,
                                      "reason": restored_reason})

            task_count_after_reads = scalar(store, "SELECT COUNT(*) FROM tasks")
            if task_count_before_reads != task_count_after_reads:
                raise AssertionError({"tasks_before": task_count_before_reads,
                                      "tasks_after": task_count_after_reads})
            if adapter._execution_pending is not None or adapter._current_run_id:
                raise AssertionError("workflow status query created a run or pending execution intent")

            report = {
                "kind": "isolated synthetic service probe; no formal tests executed",
                "workspace_id": workspace_id,
                "directory_id": directory_id,
                "synthetic_root_only": True,
                "granted": {
                    "snapshot_available": True,
                    "target_type": directory_fact["target_type"],
                    "identity_fields": sorted(directory_fact["identity"].keys()),
                    "available_listing": listed_workspace["available"],
                },
                "revoked": {
                    "registry_revoke_returned": revoked,
                    "snapshot_blocked": denied_snapshot is None,
                    "status_reason": denied_reason,
                    "available_listing": denied_workspace["available"],
                },
                "regranted": {"snapshot_available": restored_snapshot is not None,
                               "status_reason": restored_reason},
                "no_task_or_run_created_by_read_paths": task_count_before_reads == task_count_after_reads,
                "no_database_writes_in_each_read_path": (
                    changes_before_granted_reads == changes_after_granted_reads
                    and changes_before_revoked_reads == changes_after_revoked_reads
                    and changes_before_restored_read == changes_after_restored_read
                ),
                "no_execution_pending": adapter._execution_pending is None,
                "no_current_run": not bool(adapter._current_run_id),
                "message": "The probe validates workspace listing/identity only; no task was prepared, approved, or executed.",
            }
            output = evidence_dir / "workflow-directory-probe.json"
            output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
            print(json.dumps(report, ensure_ascii=False, indent=2))
        finally:
            session.close()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
