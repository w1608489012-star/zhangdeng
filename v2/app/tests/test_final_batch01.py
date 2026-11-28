"""FINAL-BATCH01 synthetic contracts: product composition, migration and shutdown."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import sys
import subprocess
import secrets
from types import SimpleNamespace

import pytest

APP_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = APP_ROOT.parents[1]
for candidate in (APP_ROOT, REPOSITORY_ROOT / "src"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from clipboard_read_bridge import ClipboardReadBridge
from domain.data_migration import MigrationError, ProfileMigrationService
from domain.favorites import FavoritesStore
from domain.persistent_app_workspace import PRODUCT_PROFILE_LAYOUT, resolve_persistent_data_root
from domain.settings_preferences import PreferenceStore, ShortcutPreferenceStore
from main import (
    _DEVELOPMENT_MODE_FIELDS, apply_startup_profile,
    install_scenario_navigation_guard, resolve_session_mode,
)
from session_lifecycle import SessionLifecycleCoordinator
from shell_bridge import ShellBridge
from super_brain.automation import WorkspaceService
from super_brain.clipboard import ClipboardOperationError, make_snapshot
from super_brain.personal_knowledge import PersonalKnowledgeService
from super_brain.storage import LocalStore
from super_brain.tasking import TaskService


def _make_v1_source(root: Path, *, with_private: bool = False) -> tuple[Path, str]:
    root.mkdir(parents=True)
    # V1's real default_data_dir stores the primary database at this filename.
    database = root / "super-brain.sqlite3"
    store = LocalStore(database)
    try:
        tasks = TaskService(store, 10)
        workspace_id = WorkspaceService(tasks).create_workspace(
            "Synthetic workspace", "synthetic only", [],
        )
    finally:
        store.close()
    if with_private:
        service = PersonalKnowledgeService(database, root)
        service.save_note("Synthetic note", "synthetic body", ("sample",), "test fixture")
    from super_brain.config import write_default_config
    write_default_config(root / "config.ini")
    from super_brain.ui_preferences import DEFAULT_PREFERENCES, save_preferences
    from dataclasses import replace
    save_preferences(root / "ui-preferences.json", replace(
        DEFAULT_PREFERENCES, theme="dark", density="compact",
    ))
    (root / "personal-skill-templates.json").write_text(
        '{"schema_version":1,"cards":[]}\n', encoding="utf-8",
    )
    return root, workspace_id


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _short_test_root(tmp_path: Path, name: str) -> Path:
    """Keep Windows paths short while remaining under EE01's private temp root."""
    root = tmp_path.parents[2] / ("b01-" + name)
    root.mkdir()
    return root


def test_normal_launch_selects_persistent_product_profile_without_enabling_unsafe_background_actions():
    options = SimpleNamespace(demo_shell=False, dev_window_size=None, **{
        field: False for field in _DEVELOPMENT_MODE_FIELDS
    })
    assert apply_startup_profile(options) is True
    assert options.product_mode is True
    assert options.dev_isolated_db is True
    assert options.dev_app_workspace_persistent is True
    assert options.dev_personal_skill_lab is True
    assert options.dev_knowledge_lab is True
    assert options.dev_device_lab is True
    assert options.dev_automation_schedule is True
    assert options.dev_automation_workflow_link is True
    assert options.dev_file_lab is False
    assert resolve_session_mode(
        isolated_db=True, plan_lab=False, workspace_user_app_lab=True,
        persistent_app_workspace_lab=True, personal_skill_lab=True,
        window_management_lab=True, device_lab=True, knowledge_lab=True,
        automation_lab=True, automation_manual_run_lab=True,
        automation_schedule_lab=True, automation_workflow_link_lab=True,
        workflow_lab=True, workflow_manual_run_lab=True, product_mode=True,
    ) == "product"
    assert PRODUCT_PROFILE_LAYOUT["product"][0] != PRODUCT_PROFILE_LAYOUT["lab"][0]
    environment = dict(os.environ)
    environment.pop("PYTHONPATH", None)
    probe = subprocess.run(
        [sys.executable, "-B", str(REPOSITORY_ROOT / "v2" / "app" / "main.py"),
         "--batch01-import-probe"],
        cwd=str(REPOSITORY_ROOT), env=environment, shell=False,
        capture_output=True, text=True, encoding="utf-8", timeout=15,
    )
    assert probe.returncode == 0
    assert "V2 bootstrap imports available" in probe.stdout
    assert "No module named" not in probe.stderr
    assert "No module named 'super_brain'" not in probe.stderr


def test_explicit_demo_remains_nonpersistent_and_conflicting_dev_flags_are_rejected():
    options = SimpleNamespace(demo_shell=True, dev_window_size=None, **{
        field: False for field in _DEVELOPMENT_MODE_FIELDS
    })
    assert apply_startup_profile(options) is False
    assert options.product_mode is False
    options.dev_skill_lab = True
    with pytest.raises(ValueError, match="cannot be combined"):
        apply_startup_profile(options)


def test_session_lifecycle_gates_cleanup_and_resumes_only_unfinished_closers():
    calls: list[str] = []
    state = {"unknown": True, "fail_once": True}
    lifecycle = SessionLifecycleCoordinator()
    lifecycle.add_check("unknown-operation", lambda: not state["unknown"])
    lifecycle.add_closer("first", lambda: calls.append("first") or True)

    def second():
        calls.append("second")
        if state["fail_once"]:
            state["fail_once"] = False
            return False
        return True

    lifecycle.add_closer("second", second)
    assert lifecycle.close().component == "unknown-operation"
    assert calls == []
    # A read-only result review resolves the gate; no operation is replayed.
    state["unknown"] = False
    assert lifecycle.close().component == "second"
    assert calls == ["first", "second"]
    assert lifecycle.close().success
    assert calls == ["first", "second", "second"]
    main_source = (APP_ROOT / "main.py").read_text(encoding="utf-8")
    assert '("skill-catalog", skill_catalog.prepareClose)' in main_source
    app_qml = (APP_ROOT / "qml" / "App.qml").read_text(encoding="utf-8")
    assert 'typeof clipboardReader !== "undefined"' in app_qml
    assert 'typeof skillCatalog !== "undefined"' in app_qml
    assert lifecycle.close().success
    assert calls == ["first", "second", "second"]


def test_navigation_guard_is_composed_deduplicated_removable_and_prepared_once():
    shell = ShellBridge(session_mode="product")
    calls: list[str] = []

    def guard():
        calls.append("guard")
        return True

    remove = shell.add_navigation_guard(guard)
    shell.add_navigation_guard(guard)
    assert shell.navigate("files")
    assert calls == ["guard"]
    assert shell.prepare_navigation("settings")
    assert shell.navigate_prepared("settings")
    assert calls == ["guard", "guard"]
    assert shell.prepare_navigation("workspace")
    shell.add_navigation_guard(lambda: True)
    assert not shell.navigate_prepared("workspace")
    remove()
    remove()
    assert shell.navigate("home")
    assert shell.currentPage == "home"

    from scenario_insight_bridge import ScenarioInsightBridge
    scenario = ScenarioInsightBridge(None)
    remove_scenario_guard = install_scenario_navigation_guard(shell, scenario)
    blocked = []
    shell.navigationBlocked.connect(lambda current, target: blocked.append((current, target)))
    assert shell.navigate("coordination")
    scenario.setDraftDirty(True)
    assert not shell.navigate("files")
    assert shell.currentPage == "coordination"
    assert blocked == [("coordination", "files")]
    # The QML save path clears dirty only after the service reports success.
    scenario.setDraftDirty(False)
    assert shell.navigate("files")
    assert shell.navigate("coordination")
    scenario.setDraftDirty(True)
    close_gate = SessionLifecycleCoordinator()
    close_gate.add_check("scenario-draft", lambda: not scenario.dirty)
    assert close_gate.close().component == "scenario-draft"
    assert close_gate.state == "blocked"
    # This is the same explicit discard state transition used by the close dialog.
    scenario.setDraftDirty(False)
    assert close_gate.close().success
    remove_scenario_guard()

    from command_nav_bridge import CommandNavigationBridge
    quick_calls: list[str] = []
    remove_quick_guard = shell.add_navigation_guard(
        lambda: quick_calls.append("guard") or True,
    )
    quick_navigator = SimpleNamespace(
        selected_result=SimpleNamespace(is_workspace=True),
        source_route="home",
        confirm_selection=lambda: SimpleNamespace(navigated=True, message="read-only route"),
        open_palette=lambda route: setattr(quick_navigator, "source_route", route),
    )
    quick_commands = CommandNavigationBridge(navigator=quick_navigator, shell=shell)
    quick_commands.confirmSelection()
    assert shell.currentPage == "workspace"
    assert quick_calls == ["guard"]
    quick_commands.returnToSearch()
    assert shell.currentPage == "home"
    assert quick_calls == ["guard", "guard"]
    remove_quick_guard()

    app_qml = Path(__file__).resolve().parents[1] / "qml" / "App.qml"
    coordination_qml = Path(__file__).resolve().parents[1] / "qml" / "pages" / "CoordinationPage.qml"
    app_source = app_qml.read_text(encoding="utf-8")
    coordination_source = coordination_qml.read_text(encoding="utf-8")
    assert 'scenarioInsight && scenarioInsight.dirty' in app_source
    assert 'window.discardCoordinationDraft()' in app_source
    assert 'scenarioInsight.setDraftDirty(false)' in app_source
    assert 'if (result.ok)' in coordination_source
    assert 'markDraftDirty(false)' in coordination_source


def test_product_and_lab_roots_use_distinct_guarded_storage_leases(tmp_path):
    local_app_data = _short_test_root(tmp_path, "roots") / "local-app-data"
    local_app_data.mkdir()
    product = resolve_persistent_data_root(local_app_data, profile="product")
    lab = resolve_persistent_data_root(local_app_data, profile="lab")
    assert product != lab
    assert product.is_relative_to(local_app_data)
    assert lab.is_relative_to(local_app_data)
    assert product.name == "profile"
    assert lab.name == "product-realuse04"


def test_product_profile_composes_file_search_and_private_knowledge_with_separate_storage(tmp_path):
    from domain.file_search import FileSearchAdapter
    from domain.personal_knowledge_lab import create_persistent_knowledge_adapter
    from domain.persistent_app_workspace import PersistentWorkspaceError
    from domain.persistent_file_directories import PersistentFileDirectoryRegistry
    from workspace_core_bridge import create_persistent_app_workspace_bridge

    root = _short_test_root(tmp_path, "compose")
    local_app_data = root / "local-app-data"
    local_app_data.mkdir()
    core = create_persistent_app_workspace_bridge(
        REPOSITORY_ROOT, local_app_data_root=local_app_data, profile="product",
    )
    workspace_id = core.editor.selected_workspace_id
    pending_task_id = "batch01-pending-task-reopen"
    unknown_task_id = "batch01-unknown-task-reopen"
    try:
        core.tasks.store.create_task(pending_task_id, "file.search", origin="user")
        # Persist a synthetic unresolved launch outcome using the real V1 task
        # service contract; no launcher or target process is invoked.
        core.tasks.store.create_task(unknown_task_id, "app.launch", origin="user")
        core.tasks.store.transition_task(
            unknown_task_id, "running", event_name="synthetic_launch_started",
        )
        core.tasks.mark_launch_unknown(unknown_task_id)
        before_unknown = core.tasks.store.get_task(unknown_task_id)
        assert before_unknown["status"] == "failed"
        assert json.loads(str(before_unknown["result_json"]))["outcome"] == "unknown_needs_review"
        registry = PersistentFileDirectoryRegistry(
            core.tasks, core.tasks.store, isolated_root=core.isolated_root,
            database_path=core.isolated_database_path,
        )
        core.register_resource_closer(registry.close)
        file_search = FileSearchAdapter(
            core.tasks, core.tasks.store, isolated_root=core.isolated_root,
            database_path=core.isolated_database_path, directory_registry=registry,
        )
        core.register_resource_closer(file_search.close)
        knowledge = create_persistent_knowledge_adapter(core, registry)
        assert file_search.persistent_mode
        assert file_search.directory_registry is registry
        assert registry.tasks is core.tasks and registry.store is core.tasks.store
        assert knowledge._directory_registry is registry
        assert knowledge._database_path != core.isolated_database_path
        assert knowledge._database_path.is_relative_to(core.isolated_root)
        assert not knowledge._database_path.exists()
        with pytest.raises(PersistentWorkspaceError):
            create_persistent_app_workspace_bridge(
                REPOSITORY_ROOT, local_app_data_root=local_app_data, profile="product",
            )
        assert core.tasks.store.get_task(pending_task_id)["status"] == "pending"
    finally:
        core.close()
    reopened = create_persistent_app_workspace_bridge(
        REPOSITORY_ROOT, local_app_data_root=local_app_data, profile="product",
    )
    try:
        assert reopened.editor.selected_workspace_id == workspace_id
        assert len(reopened.editor.workspaces) == 1
        assert reopened.tasks.store.get_task(pending_task_id)["status"] == "pending"
        after_unknown = reopened.tasks.store.get_task(unknown_task_id)
        assert after_unknown["status"] == "failed"
        assert json.loads(str(after_unknown["result_json"]))["outcome"] == "unknown_needs_review"
        assert reopened.tasks.store.task_events(unknown_task_id)[-1]["event_name"] == "launch_outcome_unknown"
        assert reopened.tasks.store.connection.execute("SELECT COUNT(*) FROM workflow_runs").fetchone()[0] == 0
        assert reopened.tasks.store.connection.execute("SELECT COUNT(*) FROM workspace_runs").fetchone()[0] == 0
    finally:
        reopened.close()


def test_builtin_skill_registry_state_change_requires_one_use_confirmation(tmp_path):
    from skill_catalog_bridge import SkillCatalogBridge
    from super_brain.file_operations import FileSearchOptions
    from super_brain.permissions import PermissionDenied

    store = LocalStore(tmp_path / "workspace.sqlite3")
    tasks = TaskService(store, 10)
    shell = ShellBridge(session_mode="product")
    bridge = SkillCatalogBridge(tasks.router.registry, tasks=tasks, shell=shell)
    try:
        assert len(bridge.items) == 9
        assert bridge.connected
        assert {item["skill_id"] for item in bridge.items} == {
            "app.launch", "file.search", "file.rename", "workspace.launch",
            "filesystem.open_directory", "clipboard.transform_text", "automation.rules",
            "workflow.engine", "desktop.window.switch",
        }
        assert all(item["route"] for item in bridge.items)
        row = next(item for item in bridge.items if item["skill_id"] == "file.search")
        assert row["route"] == "files"
        store.set_skill_enabled("file.search", False)
        denied = bridge.invokeSkill("file.search")
        assert denied["state"] == "denied"
        assert shell.currentPage == "home"
        prepared = bridge.prepareStateChange("file.search", True)
        assert prepared["success"] and prepared["token"]
        assert bridge.confirmStateChange(prepared["token"])
        assert bool(store.get_skill("file.search")["enabled"])
        assert not bridge.confirmStateChange(prepared["token"])
        routed = bridge.invokeSkill("file.search")
        assert routed["ok"] and routed["state"] == "awaiting_target_and_permission_check"
        assert shell.currentPage == "files"
        assert store.list_tasks() == []
        assert bridge.invokeSkill("file.rename")["state"] == "locked"

        # A route is only a handoff. The existing V1 operation service still
        # refuses a target whose exact directory grant is absent.
        unauthorized = tmp_path / "unauthorized-search"
        unauthorized.mkdir()
        directory_id = tasks.register_file_directory(
            str(unauthorized), allow_search=False, allow_rename=False,
            allow_open_directory=True,
        )
        with pytest.raises(PermissionDenied):
            tasks.prepare_file_search(directory_id, FileSearchOptions(
                keyword="needle", extensions=(".txt",), sort_by="name", page=1, page_size=20,
            ))
        assert store.list_tasks() == []

        source = tmp_path / "authorized-search"
        source.mkdir()
        (source / "needle.txt").write_text("synthetic content", encoding="utf-8")
        directory_id = tasks.register_file_directory(
            str(source), allow_search=True, allow_rename=False,
        )
        request = tasks.prepare_file_search(directory_id, FileSearchOptions(
            keyword="needle", extensions=(".txt",), sort_by="name", page=1, page_size=20,
        ))
        report = tasks.execute_file_search_request(request)
        task_id = request.authorization.task_id
        tasks.finish_file_search(task_id, report)
        history = bridge.taskHistory("file.search")
        assert len(history) == 1
        assert history[0]["task_id"] == task_id
        assert history[0]["status"] == "completed"
        assert {event["name"] for event in history[0]["events"]} >= {
            "task_created", "file_search_requested", "file_search_queued", "file_search_completed",
        }
        assert history[0]["permission_audit"]
        assert "target_path" not in history[0] and "result_json" not in history[0]
        assert str(source) not in repr(history)
        assert "synthetic content" not in repr(history)
        skill_catalog_qml = Path(__file__).resolve().parents[1] / "qml" / "pages" / "SkillsCatalogPage.qml"
        skill_catalog_source = skill_catalog_qml.read_text(encoding="utf-8")
        assert "root.invokeSkill(modelData.skill_id)" in skill_catalog_source
        assert "skillCatalog.invokeSkill" in skill_catalog_source
        store.set_skill_enabled("file.search", False)
        assert bridge.invokeSkill("file.search")["state"] == "denied"
        assert bridge.taskHistory("file.search")[0]["task_id"] == task_id
        bridge.prepareStateChange("file.search", False)
        assert bridge.prepareClose()
    finally:
        store.close()


def test_clipboard_conversion_is_explicit_audited_and_never_logs_text(qapp, tmp_path):
    class SyntheticClipboard:
        def __init__(self):
            self.text = "synthetic secret"
            self.reads = 0

        def read_snapshot(self):
            self.reads += 1
            return make_snapshot(self.text)

        def write_if_unchanged(self, expected_digest, replacement):
            if make_snapshot(self.text).digest != expected_digest:
                raise ClipboardOperationError("changed", "changed")
            self.text = replacement

    store = LocalStore(tmp_path / "workspace.sqlite3")
    tasks = TaskService(store, 10)
    backend = SyntheticClipboard()
    bridge = ClipboardReadBridge(lambda: backend, tasks=tasks)
    try:
        assert backend.reads == 0
        result = bridge.readText()
        assert result["success"] and backend.reads == 1
        preview = bridge.previewTransform(result["snapshot_token"], ["uppercase"])
        assert preview["success"] and preview["text"] == "SYNTHETIC SECRET"
        task_id = str(preview["task_id"])
        assert bridge.confirmTransformPreview(preview["preview_token"])
        assert bridge._thread_pool.waitForDone(5_000)
        qapp.processEvents()
        assert backend.text == "SYNTHETIC SECRET"
        assert store.get_task(task_id)["status"] == "completed"
        recorded = repr([tuple(row) for row in store.task_events(task_id)]) + repr(
            [tuple(row) for row in store.permission_audit(50)]
        )
        assert "synthetic secret" not in recorded
        assert len(bridge.operationOptions) == 11
        clipboard_before_denied_writes = backend.text
        store.set_skill_enabled("clipboard.transform_text", False)
        reads_before = backend.reads
        denied_disabled = bridge.readText()
        assert denied_disabled["success"] is False
        assert denied_disabled["code"] == "authorization_denied"
        assert backend.reads == reads_before
        denied_task = store.get_task(bridge.lastTaskId)
        assert denied_task["status"] == "failed"
        denied_audit = [row for row in store.permission_audit(100)
                        if row["task_id"] == bridge.lastTaskId]
        assert denied_audit and any(row["decision"] == "denied" for row in denied_audit)
        store.set_skill_enabled("clipboard.transform_text", True)
        disabled_copy_snapshot = bridge.readText()
        assert disabled_copy_snapshot["success"]
        store.set_skill_enabled("clipboard.transform_text", False)
        denied_copy = bridge.copyPreview(disabled_copy_snapshot["snapshot_token"])
        assert denied_copy["success"] is False and denied_copy["code"] == "authorization_denied"
        denied_copy_task_id = bridge.lastTaskId
        store.set_skill_enabled("clipboard.transform_text", True)
        disabled_clear_snapshot = bridge.readText()
        disabled_clear_intent = bridge.prepareClearClipboard(
            disabled_clear_snapshot["snapshot_token"],
        )
        assert disabled_clear_snapshot["success"] and disabled_clear_intent["success"]
        store.set_skill_enabled("clipboard.transform_text", False)
        denied_clear = bridge.clearClipboard(
            disabled_clear_snapshot["snapshot_token"],
            disabled_clear_intent["confirmation_token"],
        )
        assert denied_clear["success"] is False and denied_clear["code"] == "authorization_denied"
        denied_clear_task_id = bridge.lastTaskId
        assert backend.text == clipboard_before_denied_writes
        for task_id in (denied_copy_task_id, denied_clear_task_id):
            assert store.get_task(task_id)["status"] == "failed"
            assert any(row["decision"] == "denied" for row in store.permission_audit(100)
                       if row["task_id"] == task_id)

        store.set_skill_enabled("clipboard.transform_text", True)
        stored_permissions = store.connection.execute(
            "SELECT permissions_json FROM skills WHERE skill_id = ?",
            ("clipboard.transform_text",),
        ).fetchone()[0]
        missing_copy_snapshot = bridge.readText()
        assert missing_copy_snapshot["success"]
        store.connection.execute(
            "UPDATE skills SET permissions_json = '[]' WHERE skill_id = ?",
            ("clipboard.transform_text",),
        )
        store.connection.commit()
        missing_permission_copy = bridge.copyPreview(
            missing_copy_snapshot["snapshot_token"],
        )
        assert missing_permission_copy["success"] is False
        assert missing_permission_copy["code"] == "authorization_denied"
        missing_copy_task_id = bridge.lastTaskId

        store.connection.execute(
            "UPDATE skills SET permissions_json = ? WHERE skill_id = ?",
            (stored_permissions, "clipboard.transform_text"),
        )
        store.connection.commit()
        missing_clear_snapshot = bridge.readText()
        missing_clear_intent = bridge.prepareClearClipboard(
            missing_clear_snapshot["snapshot_token"],
        )
        assert missing_clear_snapshot["success"] and missing_clear_intent["success"]
        store.connection.execute(
            "UPDATE skills SET permissions_json = '[]' WHERE skill_id = ?",
            ("clipboard.transform_text",),
        )
        store.connection.commit()
        missing_permission_clear = bridge.clearClipboard(
            missing_clear_snapshot["snapshot_token"],
            missing_clear_intent["confirmation_token"],
        )
        assert missing_permission_clear["success"] is False
        assert missing_permission_clear["code"] == "authorization_denied"
        missing_clear_task_id = bridge.lastTaskId
        reads_before = backend.reads
        denied_missing_permission = bridge.readText()
        assert denied_missing_permission["success"] is False
        assert denied_missing_permission["code"] == "authorization_denied"
        assert backend.reads == reads_before
        missing_permission_task = store.get_task(bridge.lastTaskId)
        assert missing_permission_task["status"] == "failed"
        missing_permission_audit = [
            row for row in store.permission_audit(100)
            if row["task_id"] == bridge.lastTaskId
        ]
        assert missing_permission_audit and any(
            row["action"] == "execution_gate" and row["decision"] == "denied"
            for row in missing_permission_audit
        )
        assert backend.text == clipboard_before_denied_writes
        for task_id in (missing_copy_task_id, missing_clear_task_id):
            assert store.get_task(task_id)["status"] == "failed"
            assert any(row["decision"] == "denied" for row in store.permission_audit(100)
                       if row["task_id"] == task_id)
        assert "synthetic secret" not in repr(store.task_events(100))
        store.connection.execute(
            "UPDATE skills SET permissions_json = ? WHERE skill_id = ?",
            (stored_permissions, "clipboard.transform_text"),
        )
        store.connection.commit()
        assert bridge.prepareClose()
    finally:
        bridge.close()
        store.close()


def test_migration_preview_cancel_and_source_change_are_zero_overwrite(tmp_path):
    root = _short_test_root(tmp_path, "cancel")
    source, _workspace_id = _make_v1_source(root / "selected-v1")
    database = source / "super-brain.sqlite3"
    before = _sha(database)
    local_app_data = root / "local-app-data"
    local_app_data.mkdir()
    service = ProfileMigrationService(local_app_data, REPOSITORY_ROOT)
    preview = service.preview(source)
    assert "super-brain.sqlite3" in preview.artifact_names
    assert service.cancel(preview.token)
    assert _sha(database) == before
    assert not (local_app_data / "ZhangdengV2" / "profile").exists()

    stale = service.preview(source)
    (source / "favorites.json").write_text("{}", encoding="utf-8")
    result = service.confirm(stale.token, user_confirmed=True)
    assert result["success"] is False
    assert result["state"] == "failed"
    assert _sha(database) == before
    assert not (local_app_data / "ZhangdengV2" / "profile").exists()


def test_migration_copies_verified_main_private_and_configuration_assets_then_reopens(tmp_path):
    root = _short_test_root(tmp_path, "copy")
    source, workspace_id = _make_v1_source(root / "selected-v1", with_private=True)
    main_before = _sha(source / "super-brain.sqlite3")
    private_path = source / "personal-knowledge.sqlite3"
    private_before = _sha(private_path)
    assert ShortcutPreferenceStore(source).save("Alt+J", "Escape")[0]
    assert FavoritesStore(source).save([{"kind": "route", "target_id": "files", "label": "文件"}]).success
    config_before = {name: _sha(source / name) for name in (
        "ui-preferences.json", "config.ini", "personal-skill-templates.json",
        "shortcuts.json", "favorites.json",
    )}
    local_app_data = root / "local-app-data"
    local_app_data.mkdir()
    marker = secrets.token_hex(24)
    marker_path = root / ".final-batch01-cli-source-marker"
    marker_path.write_text(marker, encoding="ascii")
    helper = APP_ROOT / "evidence" / "knowledge_core02_children" / "final_batch01_migration_conpty.py"
    child = subprocess.run(
        [sys.executable, str(helper), str(source), str(local_app_data), marker],
        cwd=str(REPOSITORY_ROOT), shell=False,
        capture_output=True, text=True, encoding="utf-8", timeout=50,
    )
    assert child.returncode == 0, child.stderr or child.stdout
    migration = json.loads(child.stdout)
    assert migration["exit_code"] == 0
    assert migration["confirmed"] is True
    assert "状态：migrated" in migration["transcript"]
    target = local_app_data / "ZhangdengV2" / "profile"
    assert (target / "migration-backups" / "source-workspace.sqlite3").is_file()
    assert (target / "migration-backups" / "source-personal-knowledge.sqlite3").is_file()
    assert (target / "migration-backups" / "source-assets" / "ui-preferences.json").is_file()
    assert (target / "migration-backups" / "source-assets" / "config.ini").is_file()
    assert _sha(source / "super-brain.sqlite3") == main_before
    assert _sha(private_path) == private_before
    assert {name: _sha(source / name) for name in config_before} == config_before

    from workspace_core_bridge import create_persistent_app_workspace_bridge
    core = create_persistent_app_workspace_bridge(REPOSITORY_ROOT, local_app_data_root=local_app_data,
                                                  profile="product")
    try:
        assert core.editor.selected_workspace_id == workspace_id
        assert (target / "workspace.sqlite3").is_file()
        ledger = core.tasks.store.connection.execute(
            "SELECT COUNT(*) FROM v2_migration_ledger"
        ).fetchone()[0]
        assert ledger == 1
        assert PreferenceStore(target).load().theme == "dark"
        assert ShortcutPreferenceStore(target).load()[:2] == ("Alt+J", "Escape")
        assert FavoritesStore(target).load().entries[0]["target_id"] == "files"
    finally:
        core.close()
    migrated_private = PersonalKnowledgeService(
        target / "workspace.sqlite3", target / "app-data" / "knowledge",
    )
    assert len(migrated_private.list_notes()) == 1
    from domain.device_monitor_preferences import DeviceMonitorPreferenceStore
    assert DeviceMonitorPreferenceStore(target).load().interval_seconds == 10
    assert (target / "app-data" / "personal-skills" / "personal-skill-templates.json").is_file()


def test_migration_failure_rolls_back_owned_stage_and_never_overwrites_existing_profile(tmp_path, monkeypatch):
    root = _short_test_root(tmp_path, "rollback")
    source, _workspace_id = _make_v1_source(root / "selected-v1")
    local_app_data = root / "local-app-data"
    local_app_data.mkdir()
    service = ProfileMigrationService(local_app_data, REPOSITORY_ROOT)
    preview = service.preview(source)
    monkeypatch.setattr(service, "_migrate_and_verify_main", lambda *_args: (_ for _ in ()).throw(RuntimeError()))
    result = service.confirm(preview.token, user_confirmed=True)
    assert result["success"] is False
    assert result["state"] == "failed"
    parent = local_app_data / "ZhangdengV2"
    assert not (parent / ".profile-migration.lock").exists()
    assert not any(item.name.startswith(".p-") for item in parent.iterdir())
    assert not (parent / "profile").exists()

    target = parent / "profile"
    target.mkdir()
    sentinel = target / "owned-by-user.txt"
    sentinel.write_text("preserve", encoding="utf-8")
    with pytest.raises(MigrationError, match="already exists|已存在"):
        service.preview(source)
    assert sentinel.read_text(encoding="utf-8") == "preserve"


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtGui import QGuiApplication

    assert os.environ.get("QT_QPA_PLATFORM") == "offscreen"
    return QGuiApplication.instance() or QGuiApplication(["final-batch01-tests"])
