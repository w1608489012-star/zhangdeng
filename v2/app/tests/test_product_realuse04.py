"""Persistent application/workspace recovery in isolated data roots only."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import time

import pytest
from PySide6.QtGui import QGuiApplication
from PySide6.QtTest import QTest

APP_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = APP_ROOT.parents[1]
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))
if str(REPOSITORY_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT / "src"))

import workspace_core_bridge as core_module
from main import resolve_session_mode
from domain.plan_preview import PlanPreviewAdapter
from domain.workspace_history import WorkspaceHistoryAdapter
from domain.workspace_execution_lab import WorkspaceExecutionLabAdapter
from domain.user_application_workspace_lab import UserSelectedApplicationAdapter
from workspace_history_bridge import WorkspaceHistoryBridge

FIXTURE_EXE = APP_ROOT / "evidence" / "test_targets" / "workspace_launch_smoke.exe"
FIXTURE_SHA256 = "db374c2e6db8c372bd6393be5fad02c7dede91be960f17f4c61d1b5488540907"
QUICK_EXIT_EXE = APP_ROOT / "evidence" / "test_targets" / "workspace_launch_quick_exit.exe"
QUICK_EXIT_SHA256 = "75bec3e7f3d9c557554731d9b189979fbee1083b8511330089b69243bf42128a"

_APP = None


def ensure_app():
    global _APP
    _APP = QGuiApplication.instance() or QGuiApplication(["product-realuse04-tests"])
    return _APP


@pytest.fixture
def test_root():
    evidence_root = REPOSITORY_ROOT / "v2" / "tools" / "evidence"
    with tempfile.TemporaryDirectory(prefix="product-realuse04-", dir=evidence_root) as value:
        yield Path(value)


def persistent_factory(local_app_data: Path):
    factory = getattr(core_module, "create_persistent_app_workspace_bridge", None)
    assert callable(factory), "persistent app/workspace mode is not implemented"
    local_app_data.mkdir(parents=True, exist_ok=True)
    return factory(REPOSITORY_ROOT, local_app_data_root=local_app_data)


class PersistentSession:
    def __init__(self, local_app_data: Path):
        self.core = persistent_factory(local_app_data)
        self.fixture = self.core._user_application_fixture
        self.plan_adapter = PlanPreviewAdapter(
            self.core.editor.repository.workspace_service,
            self.core.editor.repository,
            self.core.editor,
        )
        self.history_adapter = WorkspaceHistoryAdapter(self.core.tasks.store)
        self.history = WorkspaceHistoryBridge(self.history_adapter)
        self.registration = UserSelectedApplicationAdapter(
            self.core.tasks, self.core.editor, self.fixture,
            isolated_root=self.core.isolated_root,
            database_path=self.core.isolated_database_path,
            plan_adapter=self.plan_adapter,
        )
        self.core._user_application_adapter = self.registration
        restore = getattr(self.registration, "restore_registered_targets", None)
        if callable(restore):
            restore()
        self.execution = WorkspaceExecutionLabAdapter(
            self.core, self.plan_adapter, self.history,
            fixture_override=self.fixture,
            persistent_restore=bool(getattr(self.core, "persistent_workspace_mode", False)),
        )

    def close(self):
        worker = self.execution._worker
        if worker is not None and worker.is_alive():
            worker.join(timeout=90)
            if worker.is_alive():
                raise AssertionError("launch worker did not finish; persistent resources retained")
            self.execution.poll()
        if self.execution._token:
            self.execution.cancel_confirmation(self.execution._token)
        if self.plan_adapter.can_cancel:
            self.plan_adapter.cancel()
        if self.execution.state == "unknown" and not self.execution.recheck():
            raise AssertionError("UNKNOWN could not be read-only verified; persistent resources retained")
        deadline = time.monotonic() + 30
        while not self.execution.can_close and time.monotonic() < deadline:
            QTest.qWait(100)
        assert self.execution.prepare_close(), self.execution.status
        assert self.registration.close()
        self.core.close()

    def add_test_app(self, source: Path, destination: Path) -> int:
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(source.read_bytes())
        assert self.registration.select_executable(str(destination)), self.registration.status
        assert self.registration.register_selected(), self.registration.status
        target_id = int(self.registration.target_id)
        assert self.registration.add_selected_target_to_workspace(), self.registration.status
        assert self.core.editor.save(), self.core.editor.status
        assert self.registration.authorize_selected_target(), self.registration.status
        return target_id


def test_persistent_mode_requires_isolated_user_app_mode_and_is_exclusive():
    assert "persistent_app_workspace_lab" in resolve_session_mode.__annotations__ or (
        "persistent_app_workspace_lab" in __import__("inspect").signature(resolve_session_mode).parameters
    ), "entry point has no explicit persistent-mode gate"
    with pytest.raises(ValueError):
        resolve_session_mode(isolated_db=False, plan_lab=False, workspace_user_app_lab=True,
                             persistent_app_workspace_lab=True)
    assert resolve_session_mode(isolated_db=True, plan_lab=False, workspace_user_app_lab=True,
                                persistent_app_workspace_lab=True) == "isolated_persistent_app_workspace"
    with pytest.raises(ValueError):
        resolve_session_mode(isolated_db=True, plan_lab=True, workspace_user_app_lab=True,
                             persistent_app_workspace_lab=True)


def test_persistent_workspace_survives_close_and_reopen_without_seeding_duplicates(test_root):
    local_app_data = test_root / "local-app-data"
    first = persistent_factory(local_app_data)
    try:
        workspace_id = first.editor.selected_workspace_id
        saved = first.editor.saved
        assert workspace_id and saved is not None and saved.version == 1
        database = first.isolated_database_path
        assert database and database.is_file()

        # The normal V2 workspace page exposes CRUD over V1 WorkspaceService;
        # each result is re-read before the bridge reports success.
        assert first.canManageWorkspaces
        assert first.createWorkspace("隔离新建工作空间", "由用户操作建立的空白配置。")
        created = first.editor.saved
        assert created is not None and created.workspace_id != workspace_id
        assert created.name == "隔离新建工作空间" and created.version == 1
        assert created.enabled is True and created.items == ()

        assert first.copySelectedWorkspace("隔离工作空间副本")
        copied = first.editor.saved
        assert copied is not None and copied.workspace_id not in {workspace_id, created.workspace_id}
        assert copied.name == "隔离工作空间副本" and copied.version == 1
        assert copied.items == created.items and copied.enabled is True

        assert first.setSelectedWorkspaceEnabled(False)
        disabled = first.editor.saved
        assert disabled is not None and disabled.version == 2 and disabled.enabled is False
        assert first.setSelectedWorkspaceEnabled(True)
        enabled = first.editor.saved
        assert enabled is not None and enabled.version == 3 and enabled.enabled is True

        assert first.deleteSelectedWorkspace()
        assert all(row.workspace_id != copied.workspace_id for row in first.editor.workspaces)
        assert first.tasks.store.workspace(copied.workspace_id) is None
        assert first.tasks.store.workspace(workspace_id) is not None
        assert first.tasks.store.workspace(created.workspace_id) is not None

        # An unsaved draft blocks structural operations instead of silently
        # changing selection or discarding the user's edits.
        assert first.editor.select_workspace(created.workspace_id)
        first.editor.edit_name("未保存的空白空间草稿")
        assert first.editor.dirty and not first.canManageWorkspaces
        assert not first.createWorkspace("不应创建", "草稿期间不得写入。")
        assert first.editor.dirty
        assert first.editor.reload_selected(discard_draft=True)
        assert first.editor.saved.name == "隔离新建工作空间"
        assert first.deleteSelectedWorkspace()
        assert first.tasks.store.workspace(created.workspace_id) is None

        independent = sqlite3.connect(database)
        try:
            rows = independent.execute(
                "SELECT workspace_id, name, version, enabled FROM workspaces ORDER BY workspace_id"
            ).fetchall()
            assert rows == [(workspace_id, saved.name, saved.version, 1)]
            actions = [row[0] for row in independent.execute(
                "SELECT action FROM permission_audit WHERE skill_id='workspace.launch' "
                "AND permission='workspace.configuration' ORDER BY id"
            ).fetchall()]
            assert "workspace_created" in actions
            assert "workspace_enabled" in actions and "workspace_disabled" in actions
            assert "workspace_deleted" in actions
        finally:
            independent.close()

        qml = (APP_ROOT / "qml" / "pages" / "WorkspaceCorePage.qml").read_text(encoding="utf-8")
        for object_name in (
            'objectName: "createWorkspace"', 'objectName: "copyWorkspace"',
            'objectName: "toggleWorkspaceEnabled"', 'objectName: "deleteWorkspace"',
            'objectName: "workspaceManagementDialog"', 'objectName: "workspaceEnabledDialog"',
            'objectName: "deleteWorkspaceDialog"', 'objectName: "recheckWorkspaceManagement"',
        ):
            assert object_name in qml
    finally:
        first.close()
    assert database.is_file(), "persistent close removed the database"

    second = persistent_factory(local_app_data)
    try:
        assert second.editor.selected_workspace_id == workspace_id
        assert second.editor.saved == saved
        assert len(second.editor.workspaces) == 1
        assert second.tasks.store.workspace_runs(workspace_id, limit=20) == []
    finally:
        second.close()


def test_two_registered_apps_and_permissions_are_rehydrated_and_identity_is_rechecked(test_root):
    local_app_data = test_root / "local-app-data"
    target_root = test_root / "synthetic-apps"
    first = PersistentSession(local_app_data)
    try:
        assert hashlib.sha256(QUICK_EXIT_EXE.read_bytes()).hexdigest() == QUICK_EXIT_SHA256
        fixture_workspace_id = first.fixture["workspace_id"]
        assert first.core.createWorkspace("第二个持久空间", "用于验证应用可绑定到非默认空间。")
        workspace_id = first.core.editor.selected_workspace_id
        assert workspace_id and workspace_id != fixture_workspace_id
        first_ids = [
            first.add_test_app(QUICK_EXIT_EXE, target_root / "one" / "SafeTestOne.exe"),
            first.add_test_app(QUICK_EXIT_EXE, target_root / "two" / "SafeTestTwo.exe"),
        ]
        assert first.core.editor.version == 3
        assert [item.target_id for item in first.core.editor.saved.items] == first_ids
        from domain.file_search import FileSearchAdapter
        from domain.persistent_file_directories import PersistentFileDirectoryRegistry

        synthetic_directory = test_root / "synthetic-authorized-directory"
        synthetic_directory.mkdir()
        registry = PersistentFileDirectoryRegistry(
            first.core.tasks, first.core.tasks.store,
            isolated_root=first.core.isolated_root,
            database_path=first.core.isolated_database_path,
        )
        key = registry.register(str(synthetic_directory), recursive=False)
        directory_id = registry.grant(key, "filesystem.search")
        registry.grant(key, "filesystem.open_directory")
        file_adapter = FileSearchAdapter(
            first.core.tasks, first.core.tasks.store,
            isolated_root=first.core.isolated_root,
            database_path=first.core.isolated_database_path,
            directory_registry=registry,
        )
        first.core.register_resource_closer(registry.close)
        first.core.register_resource_closer(file_adapter.close)
        first.core.set_file_search_adapter(file_adapter)
        assert any(int(row["directory_id"]) == directory_id
                   for row in first.core.workspaceDirectoryTargets)
        assert first.core.addRegisteredDirectoryTarget(directory_id)
        assert first.core.editor.dirty
        assert first.core.moveDraftTargetByType("directory", directory_id, -1)
        assert first.core.editor.save()
        expected_items = first.core.editor.saved.items
        assert [(item.target_type, item.target_id) for item in expected_items] == [
            ("application", first_ids[0]), ("directory", directory_id),
            ("application", first_ids[1]),
        ]
        assert first.core.editor.version == 4
        assert registry.revoke(key, "filesystem.open_directory")
        assert not any(int(row["directory_id"]) == directory_id
                       for row in first.core.workspaceDirectoryTargets)
        assert not first.core.addRegisteredDirectoryTarget(directory_id)
        assert not first.core.editor.dirty
        assert registry.grant(key, "filesystem.open_directory") == directory_id
        assert any(int(row["directory_id"]) == directory_id
                   for row in first.core.workspaceDirectoryTargets)
        database = first.core.isolated_database_path
    finally:
        first.close()

    second = PersistentSession(local_app_data)
    try:
        from domain.file_search import FileSearchAdapter
        from domain.persistent_file_directories import PersistentFileDirectoryRegistry
        registry = PersistentFileDirectoryRegistry(
            second.core.tasks, second.core.tasks.store,
            isolated_root=second.core.isolated_root,
            database_path=second.core.isolated_database_path,
        )
        file_adapter = FileSearchAdapter(
            second.core.tasks, second.core.tasks.store,
            isolated_root=second.core.isolated_root,
            database_path=second.core.isolated_database_path,
            directory_registry=registry,
        )
        second.core.register_resource_closer(registry.close)
        second.core.register_resource_closer(file_adapter.close)
        second.core.set_file_search_adapter(file_adapter)
        assert second.core.editor.selected_workspace_id == fixture_workspace_id
        assert second.core.editor.select_workspace(workspace_id)
        assert [(item.target_type, item.target_id) for item in second.core.editor.saved.items] == [
            ("application", first_ids[0]), ("directory", directory_id),
            ("application", first_ids[1]),
        ]
        restored = {item["target_id"]: item for item in second.registration.registered_targets}
        assert set(restored) == set(first_ids)
        assert all(restored[target_id]["authorized"] for target_id in first_ids)
        assert all(restored[target_id]["available"] for target_id in first_ids)

        # Exercise the real V1 ordered mixed-target worker with only fixed,
        # harmless quick-exit test applications. Replace only the final OS
        # Shell handoff so the test verifies authorization, ordering and facts
        # without opening a visible Explorer window.
        assert hashlib.sha256(QUICK_EXIT_EXE.read_bytes()).hexdigest() == QUICK_EXIT_SHA256
        from super_brain.launcher import WindowsApplicationLauncher
        execution_order = []

        class RecordingLauncher:
            def __init__(self):
                self.delegate = WindowsApplicationLauncher(observation_milliseconds=250)

            def launch(self, authorization):
                target_id = int(authorization.application.target_id)
                execution_order.append(("application", target_id))
                return self.delegate.launch(authorization)

        second.execution._launcher_factory = RecordingLauncher
        service = second.plan_adapter.workspace_service
        original_directory_open = service._request_directory_open
        service._request_directory_open = lambda path: execution_order.append(("directory", str(path)))
        try:
            assert second.core.tasks.store.workspace_runs(workspace_id, limit=20) == []
            assert second.execution.prepare_preview(), second.execution.status
            token = second.execution.issue_confirmation()
            assert token and second.execution.confirm_and_start(token), second.execution.status
            assert not second.execution.confirm_and_start(token)
            deadline = time.monotonic() + 70
            while second.execution._worker is not None and second.execution._worker.is_alive() \
                    and time.monotonic() < deadline:
                QTest.qWait(50)
            assert second.execution.poll(), second.execution.status
            assert second.execution.state == "partial_success", second.execution.status
            assert execution_order == [
                ("application", first_ids[0]),
                ("directory", str(synthetic_directory.resolve())),
                ("application", first_ids[1]),
            ]
            results = second.execution.result["item_results"]
            assert [(item["target_type"], int(item["target_id"])) for item in results] == [
                ("application", first_ids[0]), ("directory", directory_id),
                ("application", first_ids[1]),
            ]
            assert [item["state"] for item in results] == ["failed", "completed", "failed"]
            assert all(item["process_created"] is True and item["exit_code"] == 0
                       and item["process_active"] is False for item in (results[0], results[2]))
            assert results[1]["shell_request_submitted"] is True
            assert second.execution.result["state"] == "partial_success"
            reader = type(second.core.tasks.store)(second.core.isolated_database_path)
            try:
                runs = reader.workspace_runs(workspace_id, limit=20)
                assert len(runs) == 1 and runs[0]["state"] == "partial_failure"
                persisted_items = reader.workspace_run_items(str(runs[0]["run_id"]))
                assert [(row["target_type"], int(row["target_id"])) for row in persisted_items] == [
                    ("application", first_ids[0]), ("directory", directory_id),
                    ("application", first_ids[1]),
                ]
                assert int(persisted_items[1]["request_submitted"]) == 1
                assert persisted_items[1]["process_confirmed_running"] is None
                directory_child = reader.get_task(str(persisted_items[1]["child_task_id"]))
                assert directory_child["skill_id"] == "filesystem.open_directory"
                assert json.loads(str(directory_child["result_json"]))["category"] == "shell_request_submitted"
            finally:
                reader.close()
        finally:
            service._request_directory_open = original_directory_open

        assert second.registration.select_registered_target(first_ids[0])
        assert second.registration.revoke_selected_target(), second.registration.status
        (target_root / "two" / "SafeTestTwo.exe").write_bytes(b"replacement synthetic executable")
        assert not second.registration.select_registered_target(first_ids[1])
        changed = {item["target_id"]: item for item in second.registration.registered_targets}
        assert changed[first_ids[1]]["available"] is False
        assert changed[first_ids[1]]["authorized"] is False
        assert changed[first_ids[0]]["available"] is True
        assert changed[first_ids[0]]["authorized"] is False
        # Identity and permission changes after a completed mixed run do not
        # erase or duplicate the persisted run.
        assert len(second.core.tasks.store.workspace_runs(workspace_id, limit=20)) == 1
    finally:
        second.close()

    third = PersistentSession(local_app_data)
    try:
        assert third.core.editor.select_workspace(workspace_id)
        restored = {item["target_id"]: item for item in third.registration.registered_targets}
        assert restored[first_ids[0]]["available"] is True
        assert restored[first_ids[0]]["authorized"] is False
        assert restored[first_ids[1]]["available"] is False
        assert restored[first_ids[1]]["authorized"] is False
        assert third.execution.prepare_preview() is False
        assert third.history_adapter.refresh(workspace_id)
        assert len(third.history_adapter.runs) == 1
        assert third.history_adapter.select_run(0, expected_workspace_id=workspace_id)
        assert third.history_adapter.detail.consistency == "consistent_recorded_state"
        assert third.history_adapter.detail.run_state == "partial_failure"
        assert [item.state for item in third.history_adapter.detail.items] == [
            "failed", "completed", "failed",
        ]
        assert len(third.core.tasks.store.workspace_runs(workspace_id, limit=20)) == 1
    finally:
        third.close()
    assert database.is_file()


def test_independent_process_reopens_two_app_workspace_without_starting_targets(test_root):
    local_app_data = test_root / "product-realuse04-localappdata"
    target_root = test_root / "synthetic-apps"
    first = PersistentSession(local_app_data)
    try:
        ids = [
            first.add_test_app(FIXTURE_EXE, target_root / "one" / "SafeTestOne.exe"),
            first.add_test_app(FIXTURE_EXE, target_root / "two" / "SafeTestTwo.exe"),
        ]
        workspace_id = first.fixture["workspace_id"]
        db = first.core.isolated_database_path
        before_runs = len(first.core.tasks.store.workspace_runs(workspace_id, limit=50))
        assert before_runs == 0
    finally:
        first.close()

    helper = APP_ROOT / "evidence" / "knowledge_core02_children" / "product_realuse04_reopen.py"
    assert helper.is_file(), "reviewed fresh-process reader is missing"
    result = subprocess.run(
        [sys.executable, str(helper), str(local_app_data)],
        cwd=str(REPOSITORY_ROOT), env={
            **os.environ, "QT_QPA_PLATFORM": "offscreen", "QT_QUICK_BACKEND": "software",
            "PYTHONUTF8": "0", "PYTHONIOENCODING": "utf-8",
        }, capture_output=True, text=True,
        encoding="utf-8", timeout=30, shell=False,
    )
    assert result.returncode == 0, result.stderr
    facts = json.loads(result.stdout)
    assert facts["workspace_id"] == workspace_id
    assert facts["version"] == 3
    assert facts["target_ids"] == ids
    assert facts["target_count"] == 2
    assert facts["registered_count"] == 2
    assert facts["authorized_count"] == 2
    assert facts["available_count"] == 2
    assert facts["run_count"] == before_runs
    assert facts["execution_state"] == "idle"
    assert Path(db).is_file()


def test_reopened_workspace_requires_fresh_v1_preview_and_authorization_to_launch_fixed_test_apps(test_root):
    ensure_app()
    local_app_data = test_root / "local-app-data"
    root = local_app_data / "ZhangdengV2-Lab" / "product-realuse04"
    first = PersistentSession(local_app_data)
    try:
        assert hashlib.sha256(FIXTURE_EXE.read_bytes()).hexdigest() == FIXTURE_SHA256
        assert hashlib.sha256(QUICK_EXIT_EXE.read_bytes()).hexdigest() == QUICK_EXIT_SHA256
        paths = (root / "synthetic-apps" / "SafeTestOne.exe",
                 root / "synthetic-apps" / "SafeTestTwo.exe")
        # This restart test verifies fresh authorized process creation for two
        # persisted targets. Use the repository's fixed quick-exit fixture for
        # both so cleanup does not depend on an app staying open indefinitely.
        ids = [first.add_test_app(QUICK_EXIT_EXE, target) for target in paths]
        workspace_id = first.fixture["workspace_id"]
        database = first.core.isolated_database_path
        assert len(first.core.tasks.store.workspace_runs(workspace_id, limit=20)) == 0
    finally:
        first.close()

    second = PersistentSession(local_app_data)
    try:
        assert second.core.editor.selected_workspace_id == workspace_id
        assert [int(item.target_id) for item in second.core.editor.saved.items] == ids
        restored = {int(item["target_id"]): item for item in second.registration.registered_targets}
        assert all(restored[target_id]["available"] and restored[target_id]["authorized"] for target_id in ids)
        assert second.execution.state == "idle"
        assert second.execution.prepare_preview(), second.execution.status
        token = second.execution.issue_confirmation()
        assert token
        before = second.core.tasks.store.workspace_runs(workspace_id, limit=20)
        assert len(before) == 1 and str(before[0]["state"]) == "awaiting_authorization"
        assert second.execution.confirm_and_start(token), second.execution.status
        assert not second.execution.confirm_and_start(token)
        deadline = time.monotonic() + 70
        while second.execution.state in {"starting", "running"} and time.monotonic() < deadline:
            second.execution.poll()
            QTest.qWait(50)
        if second.execution.state in {"starting", "running"}:
            second.execution.poll()
        assert second.execution.state == "failed", second.execution.status
        outcomes = second.execution.result["item_results"]
        assert [int(item["target_id"]) for item in outcomes] == ids
        assert all(item["process_created"] is True for item in outcomes)
        assert all(item["process_active"] is False and item["exit_code"] == 0 for item in outcomes)
        assert len(second.core.tasks.store.workspace_runs(workspace_id, limit=20)) == 1
        reader_type = type(second.core.tasks.store)
        reader = reader_type(database)
        try:
            runs = reader.workspace_runs(workspace_id, limit=20)
            assert len(runs) == 1
            run_id = str(runs[0]["run_id"])
            assert str(runs[0]["state"]) == "partial_failure"
            items = reader.workspace_run_items(run_id)
            assert [int(item["target_id"]) for item in items] == ids
            assert [int(item["item_index"]) for item in items] == [0, 1]
            assert all(str(item["state"]) == "failed" for item in items)
            assert all(int(item["request_submitted"]) == 1 for item in items)
            assert all(int(item["process_confirmed_running"]) == 0 for item in items)
        finally:
            reader.close()
        close_deadline = time.monotonic() + 45
        while not second.execution.can_close and time.monotonic() < close_deadline:
            QTest.qWait(100)
        assert second.execution.prepare_close(), second.execution.status
    finally:
        second.close()


def test_corrupt_or_unsupported_database_is_preserved_and_refused_before_open(test_root):
    local_app_data = test_root / "local-app-data"
    database_dir = local_app_data / "ZhangdengV2-Lab" / "product-realuse04"
    database_dir.mkdir(parents=True)
    database = database_dir / "workspace.sqlite3"
    payload = b"synthetic corrupt database marker\x00"
    database.write_bytes(payload)
    factory = getattr(core_module, "create_persistent_app_workspace_bridge", None)
    assert callable(factory), "persistent database preflight is not implemented"
    with pytest.raises(Exception):
        factory(REPOSITORY_ROOT, local_app_data_root=local_app_data)
    assert database.read_bytes() == payload

    unsupported_local_app_data = test_root / "unsupported-local-app-data"
    initialized = persistent_factory(unsupported_local_app_data)
    unsupported_database = initialized.isolated_database_path
    initialized.close()
    connection = sqlite3.connect(unsupported_database)
    try:
        connection.execute("PRAGMA user_version = 999999")
        connection.commit()
    finally:
        connection.close()
    unsupported_bytes = unsupported_database.read_bytes()
    with pytest.raises(Exception):
        factory(REPOSITORY_ROOT, local_app_data_root=unsupported_local_app_data)
    assert unsupported_database.read_bytes() == unsupported_bytes


def test_persistent_root_rejects_traversal_and_reparse_components(test_root, monkeypatch):
    module = __import__("domain.persistent_app_workspace", fromlist=["*"], level=0)
    validate = getattr(module, "resolve_persistent_data_root", None)
    assert callable(validate), "persistent path boundary validation is missing"
    with pytest.raises(Exception):
        validate(test_root / ".." / "outside")
    local_app_data = test_root / "local-app-data"
    local_app_data.mkdir()
    (local_app_data / "ZhangdengV2-Lab").mkdir()
    original = getattr(module, "_has_reparse_point", None)
    assert callable(original)
    monkeypatch.setattr(module, "_has_reparse_point", lambda path: Path(path).name == "ZhangdengV2-Lab")
    with pytest.raises(Exception):
        validate(local_app_data)


def test_persisted_unresolved_workspace_run_blocks_new_preview_without_replay(test_root):
    local_app_data = test_root / "local-app-data"
    target_root = test_root / "synthetic-apps"
    first = PersistentSession(local_app_data)
    try:
        target_id = first.add_test_app(FIXTURE_EXE, target_root / "one" / "SafeTestOne.exe")
        workspace_id = first.fixture["workspace_id"]
        plan = first.core.editor.repository.workspace_service.prepare_launch(workspace_id)
        assert plan is not None
        run_rows = first.core.tasks.store.workspace_runs(workspace_id, limit=20)
        assert len(run_rows) == 1
        assert str(run_rows[0]["state"]) == "awaiting_authorization"
        first.core.tasks.store.get_application_target(target_id)
    finally:
        # Simulate process loss after V1 committed a plan; never delete persistent data.
        first.core.close()

    second = PersistentSession(local_app_data)
    try:
        after = second.core.tasks.store.workspace_runs(second.fixture["workspace_id"], limit=20)
        assert len(after) == 1
        assert second.execution.state == "unknown"
        assert not second.execution.can_prepare
        assert not second.execution.prepare_preview()
        assert len(second.core.tasks.store.workspace_runs(second.fixture["workspace_id"], limit=20)) == 1
    finally:
        second.core.close()


def test_existing_temporary_user_app_lab_still_removes_its_root_on_close(test_root):
    core = core_module.create_isolated_bridge(REPOSITORY_ROOT, include_user_application_fixture=True)
    root = core.isolated_root
    assert root and root.exists()
    core.close()
    assert not root.exists()
