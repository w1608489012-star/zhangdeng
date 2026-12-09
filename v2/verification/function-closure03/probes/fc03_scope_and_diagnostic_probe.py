from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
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

import domain.file_search as file_search_module
from domain.file_search import FileSearchAdapter
from domain.persistent_file_directories import PersistentFileDirectoryRegistry
from domain.user_application_workspace_lab import UserApplicationLabError, UserSelectedApplicationAdapter
from super_brain.file_operations import FileSafetyError, _WindowsSafeDirectoryRoot
from workspace_core_bridge import create_persistent_app_workspace_bridge


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def fixture_snapshot(root: Path) -> dict[str, tuple[int, int, str]]:
    rows = {}
    for path in sorted(root.rglob("*")):
        if path.is_file() and not path.is_symlink():
            stat = path.stat()
            rows[path.relative_to(root).as_posix()] = (stat.st_size, stat.st_mtime_ns, sha256(path))
    return rows


def count(connection, table: str) -> int:
    return int(connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])


def git_value(*arguments: str) -> str:
    return subprocess.check_output(
        ["git", "-C", str(REPO_ROOT), *arguments], text=True, encoding="utf-8",
    ).strip()


def wait_search(adapter: FileSearchAdapter, timeout: float = 20.0) -> None:
    deadline = time.monotonic() + timeout
    while adapter.busy and time.monotonic() < deadline:
        adapter.poll()
        time.sleep(0.01)
    adapter.poll()
    if adapter.busy:
        raise TimeoutError("bounded synthetic search did not finish")


def wait_plan(adapter: FileSearchAdapter, timeout: float = 20.0) -> None:
    deadline = time.monotonic() + timeout
    while adapter._organization_plan_future is not None and time.monotonic() < deadline:
        adapter.poll()
        time.sleep(0.01)
    adapter.poll()
    if adapter._organization_plan_future is not None:
        raise TimeoutError("bounded synthetic read-only plan did not finish")


def setup_search(core, registry, root: Path, recursive: bool, extension: str):
    key = registry.register(str(root), recursive=recursive)
    directory_id = registry.grant(key, "filesystem.search")
    adapter = FileSearchAdapter(
        core.tasks, core.tasks.store,
        isolated_root=core.isolated_root,
        database_path=core.isolated_database_path,
        directory_registry=registry,
        read_only_rename_preview=True,
    )
    selected = next(row for row in adapter._directories if row.directory_id == directory_id)
    if not adapter.select_directory(selected.selection_index):
        raise AssertionError("synthetic authorized directory was not selectable")
    adapter.update_extension_filter(extension)
    if not adapter.start_search():
        raise AssertionError(f"synthetic search did not start: {adapter.status}")
    wait_search(adapter)
    if adapter.lifecycle != "completed":
        raise AssertionError(f"synthetic search was not complete: {adapter.lifecycle}: {adapter.status}")
    return key, adapter


def accept_relative(adapter: FileSearchAdapter, relative: str) -> str:
    row = next(row for row in adapter.results if row.get("relative_path") == relative)
    key = str(row["organization_key"])
    if not adapter.accept_organization_suggestion(key, True):
        raise AssertionError(f"could not accept current synthetic suggestion {relative}")
    return key


def plan_once(adapter: FileSearchAdapter, phase: dict[str, str], calls: list[dict[str, object]],
              child_opens: list[dict[str, object]]) -> tuple[dict[str, object], dict[str, int]]:
    connection = adapter.store.connection
    before = {
        "total_changes": int(connection.total_changes),
        "tasks": count(connection, "tasks"),
        "permission_audit": count(connection, "permission_audit"),
        "file_operation_plans": count(connection, "file_operation_plans"),
        "file_operation_items": count(connection, "file_operation_items"),
    }
    phase["value"] = "plan"
    if not adapter.prepare_organization_plan():
        phase["value"] = "idle"
        raise AssertionError(f"synthetic planner did not start: {adapter.organization_plan_status}")
    wait_plan(adapter)
    phase["value"] = "idle"
    after = {
        "total_changes": int(connection.total_changes),
        "tasks": count(connection, "tasks"),
        "permission_audit": count(connection, "permission_audit"),
        "file_operation_plans": count(connection, "file_operation_plans"),
        "file_operation_items": count(connection, "file_operation_items"),
    }
    delta = {key: after[key] - before[key] for key in before}
    record = calls[-1] if calls else {}
    rows = [dict(row) for row in adapter.organization_plan]
    return {
        "state": adapter.organization_plan_state,
        "status": adapter.organization_plan_status,
        "items": rows,
        "snapshot_call": dict(record),
        "child_directory_opens": list(child_opens),
        "database_delta": delta,
    }, delta


def main() -> dict[str, object]:
    app = QCoreApplication.instance() or QCoreApplication(["fc03-scope-and-diagnostic-probe"])
    phase = {"value": "idle"}
    snapshot_calls: list[dict[str, object]] = []
    child_opens: list[dict[str, object]] = []
    original_snapshot = file_search_module.secure_directory_snapshot
    original_child_open = _WindowsSafeDirectoryRoot.open_child_directory

    def observed_snapshot(root_path, expected_identity, **kwargs):
        record: dict[str, object] = {
            "root": str(root_path),
            "expected_root_identity": expected_identity.as_dict(),
            "max_depth": int(kwargs.get("max_depth", 0)),
            "phase": phase["value"],
        }
        snapshot_calls.append(record)
        result = original_snapshot(root_path, expected_identity, **kwargs)
        record["entry_relative_parts"] = [list(entry.relative_parts) for entry in result.entries]
        record["errors"] = list(result.errors)
        record["truncated"] = bool(result.truncated)
        return result

    def observed_child_open(self, parent, name, expected):
        if phase["value"] == "plan":
            child_opens.append({"name": str(name), "expected_identity": expected.as_dict()})
        return original_child_open(self, parent, name, expected)

    results: dict[str, object] = {
        "probe": "FUNCTION-CLOSURE03 synthetic scope and application-path diagnostics",
        "python": sys.version.split()[0],
        "pyside6": PySide6.__version__,
        "qt": qVersion(),
        "os": os.name,
        "official_qt_environment": True,
        "synthetic_profile_only": True,
        "formal_pytest_executed": False,
        "ee01_executed": False,
        "static_only_executed": False,
        "real_user_files_accessed": False,
        "real_user_database_accessed": False,
        "real_application_started": False,
        "real_file_mutations_or_organize_actions_executed": False,
        "source_identity_at_probe_start": {
            "branch": git_value("branch", "--show-current"),
            "baseline_head": git_value("rev-parse", "HEAD"),
            "file_search_sha256": sha256(REPO_ROOT / "v2/app/domain/file_search.py"),
            "user_application_workspace_lab_sha256": sha256(
                REPO_ROOT / "v2/app/domain/user_application_workspace_lab.py"
            ),
            "product_diff_sha256": hashlib.sha256(git_value("diff", "--binary", "--",
                "v2/app/domain/file_search.py", "v2/app/domain/user_application_workspace_lab.py").encode("utf-8")).hexdigest(),
        },
    }
    with tempfile.TemporaryDirectory(prefix="zd-fc03-") as temporary:
        temp_root = Path(temporary)
        profile = temp_root / "isolated-profile"
        profile.mkdir()
        core = create_persistent_app_workspace_bridge(
            REPO_ROOT, local_app_data_root=profile, profile="lab",
        )
        registry = PersistentFileDirectoryRegistry(
            core.tasks, core.tasks.store,
            isolated_root=core.isolated_root,
            database_path=core.isolated_database_path,
        )
        adapters: list[FileSearchAdapter] = []
        application_adapter = None
        try:
            with patch.object(file_search_module, "secure_directory_snapshot", observed_snapshot), \
                    patch.object(_WindowsSafeDirectoryRoot, "open_child_directory", observed_child_open):
                # Nonrecursive grant: hidden nested target content must not affect the plan.
                nonrecursive = temp_root / "nonrecursive-source"
                (nonrecursive / "pdf").mkdir(parents=True)
                (nonrecursive / "report.pdf").write_bytes(b"synthetic source bytes")
                hidden_target = nonrecursive / "pdf" / "report.pdf"
                hidden_target.write_bytes(b"synthetic nested target bytes")
                before_existing = fixture_snapshot(nonrecursive)
                nonrec_key, nonrec_adapter = setup_search(core, registry, nonrecursive, False, ".pdf")
                adapters.append(nonrec_adapter)
                accept_relative(nonrec_adapter, "report.pdf")
                first, first_delta = plan_once(nonrec_adapter, phase, snapshot_calls, child_opens)
                first_item = first["items"][0]
                first_plan_opens = list(child_opens)
                first_snapshot = dict(first["snapshot_call"])
                unchanged_existing = fixture_snapshot(nonrecursive) == before_existing
                if not nonrec_adapter.cancel_organization_plan():
                    raise AssertionError("first nonrecursive plan could not be cancelled")
                hidden_target.unlink()
                before_absent = fixture_snapshot(nonrecursive)
                second, second_delta = plan_once(nonrec_adapter, phase, snapshot_calls, child_opens)
                second_item = second["items"][0]
                second_plan_opens = child_opens[len(first_plan_opens):]
                second_snapshot = dict(second["snapshot_call"])
                unchanged_absent = fixture_snapshot(nonrecursive) == before_absent
                hidden_content_indistinguishable = (
                    first_item["state"] == second_item["state"] == "unknown"
                    and first_item["message"] == second_item["message"]
                    and first_item["target"] == second_item["target"]
                    and first_snapshot.get("max_depth") == second_snapshot.get("max_depth") == 0
                    and not first_plan_opens and not second_plan_opens
                    and all(len(parts) == 1 for parts in first_snapshot.get("entry_relative_parts", []))
                    and all(len(parts) == 1 for parts in second_snapshot.get("entry_relative_parts", []))
                )
                results["nonrecursive_target_existence_noninterference"] = {
                    "target_present_state": first_item["state"],
                    "target_absent_state": second_item["state"],
                    "target_present_message": first_item["message"],
                    "target_absent_message": second_item["message"],
                    "snapshot_max_depths": [first_snapshot.get("max_depth"), second_snapshot.get("max_depth")],
                    "actual_snapshot_entry_paths": [
                        first_snapshot.get("entry_relative_parts"), second_snapshot.get("entry_relative_parts"),
                    ],
                    "actual_child_directory_opens": [first_plan_opens, second_plan_opens],
                    "filesystem_unchanged_during_each_plan": [unchanged_existing, unchanged_absent],
                    "database_delta_each_plan": [first_delta, second_delta],
                    "planning_basis_is_specific": (
                        "扩展名 .pdf" in str(first_item["basis"])
                        and "pdf/" in str(first_item["basis"])
                    ),
                    "output_independent_of_nested_target_file": hidden_content_indistinguishable,
                }
                if (not hidden_content_indistinguishable or not unchanged_existing or not unchanged_absent
                        or not results["nonrecursive_target_existence_noninterference"]["planning_basis_is_specific"]):
                    raise AssertionError("nonrecursive planner inspected or disclosed nested target content")

                # Scope narrowing invalidates a visible recursive plan and rejects cached results.
                recursive_cache_root = temp_root / "recursive-cache-source"
                (recursive_cache_root / "nested").mkdir(parents=True)
                nested_source = recursive_cache_root / "nested" / "cached.pdf"
                nested_source.write_bytes(b"synthetic nested source")
                narrow_key, narrow_adapter = setup_search(core, registry, recursive_cache_root, True, ".pdf")
                adapters.append(narrow_adapter)
                accept_relative(narrow_adapter, "nested/cached.pdf")
                cached_plan, _ = plan_once(narrow_adapter, phase, snapshot_calls, child_opens)
                if cached_plan["state"] != "ready":
                    raise AssertionError(f"recursive plan did not become ready: {cached_plan['state']}")
                narrow_context = narrow_adapter._organization_plan_context
                registry.register(str(recursive_cache_root), recursive=False)
                registry_vs_v1_scope_mismatch_rejected = bool(
                    narrow_context
                    and not narrow_adapter._organization_plan_authorization_is_current(narrow_context)
                )
                registry.grant(narrow_key, "filesystem.search")
                with patch(
                    "domain.file_search.time.monotonic",
                    return_value=narrow_adapter._organization_plan_last_auth_check + 2.0,
                ):
                    narrow_adapter.poll_organization_plan_authorization()
                visible_plan_cleared = (
                    narrow_adapter.organization_plan_state == "stale"
                    and not narrow_adapter.organization_plan
                )
                previous_snapshot_count = len(snapshot_calls)
                cached_replan_started = narrow_adapter.prepare_organization_plan()
                cached_scope_rejected_without_enumeration = (
                    not cached_replan_started
                    and narrow_adapter.organization_plan_state == "permission_denied"
                    and not narrow_adapter.organization_plan
                    and len(snapshot_calls) == previous_snapshot_count
                )
                results["scope_narrowing_and_cached_result"] = {
                    "initial_recursive_plan_state": cached_plan["state"],
                    "registry_v1_recursive_mismatch_rejected": registry_vs_v1_scope_mismatch_rejected,
                    "visible_plan_invalidated_after_narrowing": visible_plan_cleared,
                    "old_recursive_search_result_replan_started": cached_replan_started,
                    "cached_scope_rejected_before_snapshot": cached_scope_rejected_without_enumeration,
                    "state_after_old_scope_rejected": narrow_adapter.organization_plan_state,
                    "item_count_after_rejection": len(narrow_adapter.organization_plan),
                }
                if (not registry_vs_v1_scope_mismatch_rejected or not visible_plan_cleared
                        or not cached_scope_rejected_without_enumeration):
                    raise AssertionError("scope narrowing left a usable plan or allowed stale-scope planning")

                # The authorized recursive mode still sees a nested collision and can plan when clear.
                recursive_root = temp_root / "recursive-source"
                (recursive_root / "nested").mkdir(parents=True)
                (recursive_root / "pdf").mkdir()
                source = recursive_root / "nested" / "report.pdf"
                target = recursive_root / "pdf" / "report.pdf"
                source.write_bytes(b"synthetic source")
                target.write_bytes(b"synthetic target collision")
                recursive_key, recursive_adapter = setup_search(core, registry, recursive_root, True, ".pdf")
                adapters.append(recursive_adapter)
                accept_relative(recursive_adapter, "nested/report.pdf")
                conflict, conflict_delta = plan_once(recursive_adapter, phase, snapshot_calls, child_opens)
                conflict_item = conflict["items"][0]
                conflict_opens = list(child_opens)
                recursive_conflict_detected = (
                    conflict["snapshot_call"].get("max_depth") == 32
                    and conflict_item["state"] == "conflict"
                    and any(opened.get("name") == "pdf" for opened in conflict_opens)
                )
                if not recursive_adapter.cancel_organization_plan():
                    raise AssertionError("recursive plan could not be cancelled")
                target.unlink()
                clean_plan, clean_delta = plan_once(recursive_adapter, phase, snapshot_calls, child_opens)
                recursive_ready_when_clear = (
                    clean_plan["snapshot_call"].get("max_depth") == 32
                    and clean_plan["items"][0]["state"] == "ready"
                    and any(opened.get("name") == "pdf" for opened in child_opens[len(conflict_opens):])
                )
                results["recursive_grant_preserved"] = {
                    "existing_nested_target_state": conflict_item["state"],
                    "existing_nested_target_message": conflict_item["message"],
                    "nested_directory_open_observed": recursive_conflict_detected,
                    "absent_nested_target_state": clean_plan["items"][0]["state"],
                    "recursive_scan_depths": [
                        conflict["snapshot_call"].get("max_depth"),
                        clean_plan["snapshot_call"].get("max_depth"),
                    ],
                    "database_delta_each_plan": [conflict_delta, clean_delta],
                    "recursive_capability_preserved": recursive_conflict_detected and recursive_ready_when_clear,
                }
                if not recursive_conflict_detected or not recursive_ready_when_clear:
                    raise AssertionError("authorized recursive planning was degraded")

                # A revoked directory cannot retain or regenerate a plan.
                registry.revoke(recursive_key, "filesystem.search")
                with patch(
                    "domain.file_search.time.monotonic",
                    return_value=recursive_adapter._organization_plan_last_auth_check + 2.0,
                ):
                    recursive_adapter.poll_organization_plan_authorization()
                revoke_invalidated = (
                    recursive_adapter.organization_plan_state == "stale"
                    and not recursive_adapter.organization_plan
                )
                replan_after_revoke = recursive_adapter.prepare_organization_plan()
                results["revocation"] = {
                    "visible_plan_cleared": revoke_invalidated,
                    "new_plan_after_revoke_rejected": not replan_after_revoke,
                    "rejection_state": recursive_adapter.organization_plan_state,
                }
                if not revoke_invalidated or replan_after_revoke:
                    raise AssertionError("revoked search grant left a usable plan")

                # Missing .exe is not a reparse point; other failure classes remain distinct.
                apps = temp_root / "synthetic-apps"
                apps.mkdir()
                valid_exe = apps / "harmless-synthetic.exe"
                valid_exe.write_bytes(b"MZ" + bytes(2046))
                missing_exe = apps / "missing.exe"
                application_adapter = UserSelectedApplicationAdapter(
                    core.tasks, core.editor, None,
                    isolated_root=core.isolated_root,
                    database_path=core.isolated_database_path,
                )
                application_adapter.restore_registered_targets()
                targets_before = count(core.tasks.store.connection, "application_targets")
                missing_accepted = application_adapter.select_executable(str(missing_exe))
                missing_status = application_adapter.status

                def synthetic_reparse(_path):
                    raise FileSafetyError("不支持符号链接或重解析路径：synthetic")

                with patch("super_brain.file_operations._assert_no_reparse_components", synthetic_reparse):
                    reparse_accepted = application_adapter.select_executable(str(valid_exe))
                    reparse_status = application_adapter.status

                def synthetic_access_denied(path):
                    try:
                        raise PermissionError(5, "synthetic access denied", str(path))
                    except PermissionError as cause:
                        raise FileSafetyError(f"无法检查路径组件 {path}") from cause

                with patch("super_brain.file_operations._assert_no_reparse_components", synthetic_access_denied):
                    denied_accepted = application_adapter.select_executable(str(valid_exe))
                    denied_status = application_adapter.status

                with patch("super_brain.applications.inspect_executable",
                           side_effect=FileSafetyError("synthetic identity uncertainty")):
                    identity_accepted = application_adapter.select_executable(str(valid_exe))
                    identity_status = application_adapter.status

                with patch("super_brain.applications.inspect_executable",
                           side_effect=OSError("synthetic storage read failure")):
                    io_accepted = application_adapter.select_executable(str(valid_exe))
                    io_status = application_adapter.status

                valid_accepted = application_adapter.select_executable(str(valid_exe))
                valid_status = application_adapter.status
                targets_after = count(core.tasks.store.connection, "application_targets")
                results["application_path_diagnostics"] = {
                    "missing_exe_accepted": missing_accepted,
                    "missing_exe_status": missing_status,
                    "reparse_path_accepted": reparse_accepted,
                    "reparse_path_status": reparse_status,
                    "access_denied_path_accepted": denied_accepted,
                    "access_denied_path_status": denied_status,
                    "identity_uncertain_path_accepted": identity_accepted,
                    "identity_uncertain_path_status": identity_status,
                    "system_read_failure_path_accepted": io_accepted,
                    "system_read_failure_path_status": io_status,
                    "valid_synthetic_exe_accepted_for_review": valid_accepted,
                    "valid_synthetic_exe_status": valid_status,
                    "application_targets_before_after": [targets_before, targets_after],
                    "no_registration_or_launch_grant_created": targets_before == targets_after,
                    "actual_executable_started": False,
                }
                if (missing_accepted or "不存在" not in missing_status or "重解析" in missing_status
                        or reparse_accepted or "重解析点" not in reparse_status
                        or denied_accepted or "权限" not in denied_status
                        or identity_accepted or "身份或路径属性" not in identity_status
                        or io_accepted or "读取所选应用信息失败" not in io_status
                        or not valid_accepted or targets_before != targets_after):
                    raise AssertionError("application path diagnostic categories were conflated")
        finally:
            phase["value"] = "idle"
            if application_adapter is not None:
                application_adapter.close()
            for adapter in adapters:
                adapter.close()
            registry.close()
            core.close()
        app.processEvents()
        results["synthetic_file_snapshot_after_fixture_setup"] = "fixtures were deliberately changed only between plan comparisons"
        results["actual_recursive_snapshot_calls"] = snapshot_calls
        results["actual_child_directory_open_events_during_planning"] = child_opens

    results["result"] = "PASS"
    return results


if __name__ == "__main__":
    output = main()
    destination = Path(__file__).resolve().parents[1] / "fc03_scope_and_diagnostic_probe.json"
    destination.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(output, ensure_ascii=False, indent=2))
