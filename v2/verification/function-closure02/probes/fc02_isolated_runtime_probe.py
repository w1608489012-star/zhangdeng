from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parents[4]
APP_ROOT = REPO_ROOT / "v2" / "app"
for import_root in (str(REPO_ROOT / "src"), str(APP_ROOT)):
    if import_root not in sys.path:
        sys.path.insert(0, import_root)

from PySide6.QtCore import QCoreApplication, qVersion
import PySide6

from domain.file_search import FileSearchAdapter
from domain.persistent_file_directories import PersistentFileDirectoryRegistry
from domain.user_application_workspace_lab import UserSelectedApplicationAdapter
from workspace_core_bridge import create_persistent_app_workspace_bridge


def digest(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            value.update(chunk)
    return value.hexdigest()


def file_snapshot(root: Path) -> dict[str, tuple[int, int, str]]:
    return {
        path.relative_to(root).as_posix(): (path.stat().st_size, path.stat().st_mtime_ns, digest(path))
        for path in sorted(root.rglob("*"))
        if path.is_file() and not path.is_symlink()
    }


def wait_adapter(adapter: FileSearchAdapter, timeout: float = 20.0) -> None:
    deadline = time.monotonic() + timeout
    while adapter.busy and time.monotonic() < deadline:
        adapter.poll()
        time.sleep(0.01)
    adapter.poll()
    if adapter.busy:
        raise TimeoutError("bounded isolated adapter operation did not finish")


def count(connection, table: str) -> int:
    return int(connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])


def run() -> dict[str, object]:
    app = QCoreApplication.instance() or QCoreApplication(["fc02-isolated-runtime-probe"])
    results: dict[str, object] = {
        "probe": "FUNCTION-CLOSURE02 isolated runtime",
        "python": sys.version.split()[0],
        "pyside6": PySide6.__version__,
        "qt": qVersion(),
        "profile_is_temporary": True,
        "source_files_are_synthetic": True,
        "formal_pytest_executed": False,
        "ee01_executed": False,
        "static_only_executed": False,
        "real_user_data_accessed": False,
        "real_target_program_started": False,
    }
    with tempfile.TemporaryDirectory(prefix="zd-fc02-") as temporary:
        temp_root = Path(temporary)
        profile_root = temp_root / "profile"
        profile_root.mkdir()
        source_root = temp_root / "authorized-source"
        source_root.mkdir()
        (source_root / "draft.txt").write_text("synthetic text\n", encoding="utf-8")
        (source_root / "Report.pdf").write_bytes(b"synthetic pdf source")
        (source_root / "pdf").mkdir()
        (source_root / "pdf" / "Report.pdf").write_bytes(b"pre-existing target conflict")
        before_files = file_snapshot(source_root)
        core = None
        registry = None
        search = None
        app_adapter = None
        try:
            core = create_persistent_app_workspace_bridge(
                REPO_ROOT, local_app_data_root=profile_root, profile="lab",
            )
            registry = PersistentFileDirectoryRegistry(
                core.tasks, core.tasks.store,
                isolated_root=core.isolated_root,
                database_path=core.isolated_database_path,
            )
            directory_key = registry.register(str(source_root), recursive=True)
            directory_id = registry.grant(directory_key, "filesystem.search")
            search = FileSearchAdapter(
                core.tasks,
                core.tasks.store,
                isolated_root=core.isolated_root,
                database_path=core.isolated_database_path,
                directory_registry=registry,
                read_only_rename_preview=True,
            )
            selected = next(row for row in search._directories if row.directory_id == directory_id)
            if not search.select_directory(selected.selection_index):
                raise AssertionError("registered synthetic search directory did not select")
            search.update_extension_filter(".txt,.pdf")
            if not search.start_search():
                raise AssertionError(f"synthetic authorized search did not start: {search.status}")
            wait_adapter(search)
            if search.lifecycle != "completed" or len(search.results) != 3:
                raise AssertionError(f"unexpected synthetic search result: {search.lifecycle}, {len(search.results)}")
            accepted: dict[str, str] = {}
            for row in search.results:
                if row.get("relative_path") in {"draft.txt", "Report.pdf"}:
                    key = str(row["organization_key"])
                    if not search.accept_organization_suggestion(key, True):
                        raise AssertionError("accepting the current synthetic suggestion was rejected")
                    accepted[str(row["name"])] = key
            if set(accepted) != {"draft.txt", "Report.pdf"}:
                raise AssertionError("search results did not expose both synthetic suggestions")

            connection = core.tasks.store.connection
            tasks_before_plan = count(connection, "tasks")
            audits_before_plan = count(connection, "permission_audit")
            changes_before_plan = connection.total_changes
            if not search.prepare_organization_plan():
                raise AssertionError(f"read-only planner did not start: {search.organization_plan_status}")
            wait_adapter(search)
            plan = {str(row["source"]).split("/")[-1]: row for row in search.organization_plan}
            if plan.get("draft.txt", {}).get("state") != "ready":
                raise AssertionError(f"expected a ready item, got {plan.get('draft.txt')}")
            if plan.get("Report.pdf", {}).get("state") != "conflict":
                raise AssertionError(f"expected a target conflict, got {plan.get('Report.pdf')}")
            if not plan["draft.txt"].get("basis"):
                raise AssertionError("planning basis was not exposed")
            if not search.toggle_organization_plan_item(accepted["draft.txt"], False):
                raise AssertionError("editable session-only plan item could not be excluded")
            if connection.total_changes != changes_before_plan:
                raise AssertionError("planner changed the SQLite database")
            if (count(connection, "tasks") != tasks_before_plan
                    or count(connection, "permission_audit") != audits_before_plan):
                raise AssertionError("planner created a task or permission audit")
            if file_snapshot(source_root) != before_files:
                raise AssertionError("read-only planner changed a synthetic file")
            results["file_planner"] = {
                "authorized_search": "PASS",
                "search_result_count": len(search.results),
                "draft_txt_state": plan["draft.txt"]["state"],
                "draft_txt_target": plan["draft.txt"]["target"],
                "planning_basis": plan["draft.txt"]["basis"],
                "existing_report_pdf_conflict": plan["Report.pdf"]["state"],
                "exclude_item": "PASS",
                "new_tasks_during_plan": count(connection, "tasks") - tasks_before_plan,
                "new_audits_during_plan": count(connection, "permission_audit") - audits_before_plan,
                "sqlite_total_changes_during_plan": connection.total_changes - changes_before_plan,
                "five_minute_ttl_expiration": "pending",
                "explicit_cancel_and_replan": "PASS",
                "source_file_snapshot_unchanged": file_snapshot(source_root) == before_files,
            }
            if not search.cancel_organization_plan() or search.organization_plan:
                raise AssertionError("session-only plan cancellation did not clear the plan")
            if not search.prepare_organization_plan():
                raise AssertionError("planner did not restart after explicit cancellation")
            wait_adapter(search)
            if search.organization_plan_state != "ready":
                raise AssertionError("second planning pass did not complete")
            expiry_at = search._organization_plan_expires_at
            with patch("domain.file_search.time.monotonic", return_value=expiry_at + 0.001):
                ttl_expired = search.organization_plan_state == "expired" and not search.organization_plan
            if not ttl_expired:
                raise AssertionError("session plan did not expire at its five-minute boundary")
            results["file_planner"]["five_minute_ttl_expiration"] = "PASS"
            if not search.prepare_organization_plan():
                raise AssertionError("planner did not restart after TTL expiry")
            wait_adapter(search)
            if search.organization_plan_state != "ready":
                raise AssertionError("third planning pass did not complete after TTL expiry")
            registry.revoke(directory_key, "filesystem.search")
            time.sleep(1.05)  # wait for the documented one-second authorization refresh cadence
            search.poll_organization_plan_authorization()
            invalidated_after_revoke = (
                search.organization_plan_state == "stale" and not search.organization_plan
            )
            if not invalidated_after_revoke:
                raise AssertionError("revocation did not invalidate the visible plan")
            accepted_after_revoke = search.prepare_organization_plan()
            if accepted_after_revoke:
                raise AssertionError("planner accepted a revoked search grant")
            rejected_state = search.organization_plan_state
            results["search_revocation"] = {
                "current_plan_invalidated": invalidated_after_revoke,
                "new_plan_after_revocation_rejected": not accepted_after_revoke,
                "rejection_state": rejected_state,
                "source_files_unchanged": file_snapshot(source_root) == before_files,
            }

            app_dir = temp_root / "synthetic-apps"
            app_dir.mkdir()
            app_file = app_dir / "harmless-synthetic.exe"
            app_file.write_bytes(b"MZ" + bytes(2046))
            app_adapter = UserSelectedApplicationAdapter(
                core.tasks, core.editor, None,
                isolated_root=core.isolated_root,
                database_path=core.isolated_database_path,
            )
            app_adapter.restore_registered_targets()
            invalid_text = app_dir / "not-an-application.txt"
            invalid_text.write_text("synthetic only", encoding="utf-8")
            missing_executable = app_dir / "missing.exe"
            targets_before_invalid = count(core.tasks.store.connection, "application_targets")
            non_executable_rejected = not app_adapter.select_executable(str(invalid_text))
            missing_executable_rejected = not app_adapter.select_executable(str(missing_executable))
            invalid_paths_added_no_target = (
                count(core.tasks.store.connection, "application_targets") == targets_before_invalid
            )
            if not non_executable_rejected or not missing_executable_rejected or not invalid_paths_added_no_target:
                raise AssertionError("invalid or missing app path was accepted or persisted")
            if not app_adapter.select_executable(str(app_file)) or not app_adapter.can_register:
                raise AssertionError(f"synthetic application file was not eligible for registration: {app_adapter.status}")
            if not app_adapter.register_selected():
                raise AssertionError(f"synthetic app registration failed: {app_adapter.status}")
            target_id = app_adapter.target_id
            facts = app_adapter._read_target_facts(target_id)
            if (not facts or bool(facts["target"]["enabled"]) or facts["grant"] is not False):
                raise AssertionError("registration granted launch permission")
            if count(core.tasks.store.connection, "workspace_items") != 0:
                raise AssertionError("registration implicitly associated the app to a workspace")
            if app_adapter.register_selected():
                raise AssertionError("duplicate app registration unexpectedly succeeded")
            app_adapter.close()
            app_adapter = UserSelectedApplicationAdapter(
                core.tasks, core.editor, None,
                isolated_root=core.isolated_root,
                database_path=core.isolated_database_path,
            )
            restored = app_adapter.restore_registered_targets()
            if restored != 1 or app_adapter.authorized:
                raise AssertionError("formal registration restore failed or gained authorization")

            junction_result = "NOT_RUN"
            junction_detail = ""
            real_parent = temp_root / "junction-target"
            alias_parent = temp_root / "junction-alias"
            real_parent.mkdir()
            (real_parent / "junction-sample.exe").write_bytes(b"MZ" + bytes(1022))
            command = subprocess.run(
                ["cmd", "/c", "mklink", "/J", str(alias_parent), str(real_parent)],
                capture_output=True, text=True, timeout=10, check=False,
            )
            if command.returncode == 0 and alias_parent.exists():
                before_targets = count(core.tasks.store.connection, "application_targets")
                accepted_link_path = app_adapter.select_executable(str(alias_parent / "junction-sample.exe"))
                after_targets = count(core.tasks.store.connection, "application_targets")
                if accepted_link_path or after_targets != before_targets:
                    raise AssertionError("ancestor Junction path was accepted or persisted")
                junction_result = "PASS"
                junction_detail = "ancestor Junction refused before application registration"
            else:
                junction_result = "ENV_BLOCKED"
                junction_detail = " | ".join(part.strip() for part in (
                    str(command.returncode), command.stdout, command.stderr,
                ) if part and part.strip())[:500]
            results["application_registration"] = {
                "fixture_binding": "none",
                "synthetic_app_registered": True,
                "registered_target_id_present": target_id is not None,
                "launch_target_enabled": bool(facts["target"]["enabled"]),
                "launch_grant_enabled": facts["grant"],
                "workspace_items_after_registration": count(core.tasks.store.connection, "workspace_items"),
                "duplicate_registration_rejected": True,
                "persisted_record_restored_without_authorization": restored == 1 and not app_adapter.authorized,
                "invalid_non_exe_rejected": non_executable_rejected,
                "missing_exe_rejected": missing_executable_rejected,
                "invalid_path_added_no_target": invalid_paths_added_no_target,
                "ancestor_junction": junction_result,
                "ancestor_junction_detail": junction_detail,
                "target_program_started": False,
            }
        finally:
            if app_adapter is not None:
                try:
                    app_adapter.close()
                except Exception:
                    pass
            if search is not None:
                search.close()
            if registry is not None:
                registry.close()
            if core is not None:
                core.close()
        results["synthetic_files_unchanged_after_all_probes"] = file_snapshot(source_root) == before_files
    app.processEvents()
    junction = results.get("application_registration", {}).get("ancestor_junction")
    if not results.get("synthetic_files_unchanged_after_all_probes"):
        results["result"] = "FAIL"
    elif junction == "ENV_BLOCKED":
        results["result"] = "PARTIAL"
    else:
        results["result"] = "PASS"
    return results


if __name__ == "__main__":
    output = run()
    destination = Path(__file__).resolve().parent.parent / "fc02_isolated_runtime_probe.json"
    destination.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(output, ensure_ascii=False, indent=2))
    if output.get("result") == "FAIL":
        raise SystemExit(1)
