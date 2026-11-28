"""Exact safety tests for user-selected single-app workspace execution."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
APP_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = APP_ROOT.parents[1]
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))
if str(REPOSITORY_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT / "src"))

from PySide6.QtCore import QCoreApplication
from PySide6.QtGui import QGuiApplication
from PySide6.QtTest import QTest
from main import resolve_session_mode
from workspace_core_bridge import create_isolated_bridge
from domain.plan_preview import PlanPreviewAdapter
from domain.workspace_history import WorkspaceHistoryAdapter
from domain.workspace_coordination import WorkspaceCoordinator
from plan_preview_bridge import PlanPreviewBridge
from workspace_history_bridge import WorkspaceHistoryBridge
from workspace_execution_bridge import WorkspaceExecutionBridge
from domain.workspace_execution_lab import WorkspaceExecutionLabAdapter

APP = None
FIXED_TARGET = APP_ROOT / "evidence" / "test_targets" / "workspace_launch_smoke.exe"
FIXED_SHA256 = "db374c2e6db8c372bd6393be5fad02c7dede91be960f17f4c61d1b5488540907"


def ensure_app():
    global APP
    APP = QGuiApplication.instance() or QGuiApplication(["product-realuse02-tests"])
    return APP


class Harness:
    def __init__(self, tmp_path):
        ensure_app()
        self.core = create_isolated_bridge(
            REPOSITORY_ROOT, include_user_application_fixture=True,
        )
        self.fixture = self.core._user_application_fixture
        self.plan_adapter = PlanPreviewAdapter(
            self.core.editor.repository.workspace_service,
            self.core.editor.repository,
            self.core.editor,
        )
        self.history_adapter = WorkspaceHistoryAdapter(self.core.tasks.store)
        self.history = WorkspaceHistoryBridge(self.history_adapter)
        self.plan = PlanPreviewBridge(self.plan_adapter)
        self.coordinator = WorkspaceCoordinator(
            self.core.editor, self.plan_adapter, self.history,
            plan_view_changed=self.plan.notify_changed,
            workspace_status_changed=self.core.changed.emit,
        )
        self.core.set_coordinator(self.coordinator)
        self.plan.set_coordinator(self.coordinator)
        from domain.user_application_workspace_lab import UserSelectedApplicationAdapter
        self.registration = UserSelectedApplicationAdapter(
            self.core.tasks, self.core.editor, self.fixture,
            isolated_root=self.core.isolated_root,
            database_path=self.core.isolated_database_path,
            plan_adapter=self.plan_adapter,
        )
        self.core._user_application_adapter = self.registration
        self.execution = WorkspaceExecutionLabAdapter(
            self.core, self.plan_adapter, self.history,
            fixture_override=self.fixture,
        )
        self.execution_bridge = WorkspaceExecutionBridge(self.execution, self.plan)
        self._closed = False
        selected_dir = self.core.isolated_root / "selected-test-target"
        selected_dir.mkdir()
        self.selected_path = selected_dir / "selected-safe-test.exe"
        payload = FIXED_TARGET.read_bytes()
        assert hashlib.sha256(payload).hexdigest() == FIXED_SHA256
        self.selected_path.write_bytes(payload)

    def register_and_add(self):
        assert self.registration.select_executable(str(self.selected_path))
        assert self.registration.register_selected()
        assert self.registration.add_selected_target_to_workspace()
        assert self.core.editor.save(), self.core.editor.status
        return self.registration.target_id

    def authorize_and_preview(self):
        assert self.registration.authorize_selected_target()
        assert self.execution.can_prepare
        assert self.execution.prepare_preview(), self.execution.status
        token = self.execution.issue_confirmation()
        assert token
        return token

    def close(self):
        if self._closed:
            return
        self.execution_bridge._timer.stop()
        worker = self.execution._worker
        if worker is not None and worker.is_alive():
            worker.join(timeout=15)
            if worker.is_alive():
                raise AssertionError("launch worker did not finish; isolated resources retained")
            self.execution.poll()
        if self.execution.state == "unknown":
            self.execution.recheck()
        if self.plan_adapter.can_cancel:
            self.plan_adapter.cancel()
        if self.execution._token:
            self.execution.cancel_confirmation(self.execution._token)
        if self.execution._result.get("process_id"):
            deadline = time.monotonic() + 12
            while self.execution.process_active and time.monotonic() < deadline:
                QTest.qWait(100)
        assert self.execution.prepare_close(), self.execution.status
        self.registration.close()
        self.core.close()
        self._closed = True


def test_user_application_mode_requires_isolation_and_excludes_other_labs():
    assert resolve_session_mode(
        isolated_db=True, plan_lab=False, workspace_user_app_lab=True,
    ) == "isolated_workspace_user_app_lab"
    try:
        resolve_session_mode(isolated_db=False, plan_lab=False, workspace_user_app_lab=True)
    except ValueError:
        pass
    else:
        raise AssertionError("user app mode must require isolated database")
    try:
        resolve_session_mode(
            isolated_db=True, plan_lab=True, workspace_user_app_lab=True,
        )
    except ValueError:
        pass
    else:
        raise AssertionError("user app mode must be exclusive")


def test_selected_executable_registration_is_separate_from_permission_and_launch(tmp_path):
    h = Harness(tmp_path)
    direct_launch = None
    try:
        assert h.registration.select_executable(str(h.selected_path))
        assert h.registration.register_selected()
        target_id = h.registration.target_id
        target = h.core.tasks.store.get_application_target(target_id)
        assert target is not None
        assert not bool(target["enabled"])
        assert not h.core.tasks.store.has_permission_grant(
            "app.launch", "application.launch", target_id,
        )
        assert h.core.tasks.store.list_tasks(limit=20) == []
        assert h.core.tasks.store.workspace_runs(limit=20) == []
        assert h.registration.content_sha256 == FIXED_SHA256
        try:
            h.registration._assert_registered_target(target_id=target_id, require_authorized=False)
            registered_target_error = None
        except Exception as exc:
            registered_target_error = str(exc)
        standalone_facts = h.registration._read_target_facts(target_id)
        assert h.registration.can_authorize_standalone, {
            "registered": h.registration.registered,
            "unresolved": h.registration.unresolved,
            "fingerprint_valid": h.registration.validate_file_fingerprint(target_id),
            "registered_target_error": registered_target_error,
            "facts": standalone_facts,
        }
        assert h.registration.authorize_selected_target_standalone()
        direct_launch_module = __import__("domain.application_direct_launch", fromlist=["ApplicationDirectLaunchAdapter"])
        direct_launch = direct_launch_module.ApplicationDirectLaunchAdapter(
            h.core.tasks, h.registration,
        )
        assert direct_launch.can_prepare
        assert direct_launch.prepare_preview(target_id)
        preview = direct_launch.preview
        assert preview["target_id"] == target_id
        assert preview["name"] == h.registration.selected_name
        before_task_ids = {str(row["task_id"]) for row in h.core.tasks.store.list_tasks(limit=100)}
        assert direct_launch._task_id in before_task_ids
        token = str(preview["token"])
        # The test is the explicit user confirmation, including the separate
        # acknowledgement if the V1 resource policy requires it.
        assert direct_launch.confirm(token, acknowledge_warning=bool(preview["warning_required"]))
        assert not direct_launch.confirm(token)
        deadline = time.monotonic() + 45
        while direct_launch.busy and time.monotonic() < deadline:
            direct_launch.poll()
            QTest.qWait(50)
        if direct_launch.busy:
            direct_launch.poll()
        assert direct_launch.state in {"completed", "failed"}, direct_launch.status
        assert direct_launch.process_created is True
        assert isinstance(direct_launch.process_id, int) and direct_launch.process_id > 0
        after_task_ids = {str(row["task_id"]) for row in h.core.tasks.store.list_tasks(limit=100)}
        assert after_task_ids == before_task_ids
        assert direct_launch._task_id in after_task_ids
        assert h.core.tasks.store.workspace_runs(limit=20) == []
        from domain.application_task_facts import verify_real_application_launch_task
        independent = __import__("super_brain.storage", fromlist=["LocalStore"]).LocalStore(
            h.core.isolated_database_path,
        )
        try:
            facts = verify_real_application_launch_task(
                independent, direct_launch._task_id, target_id,
                h.registration._record(target_id)["canonical"],
                str(h.selected_path),
            )
            assert facts["verified"] is True, facts
            assert facts["process_created"] is True and facts["process_id"] == direct_launch.process_id
            decisions = independent.permission_audit(limit=100)
            for required in {"preflight", "user_confirmation", "execution_gate"}:
                assert any(row["task_id"] == direct_launch._task_id and row["action"] == required
                           and row["decision"] in {"awaiting_user_confirmation", "approved"}
                           for row in decisions)
        finally:
            independent.close()
        while time.monotonic() < deadline + 20:
            process_active = direct_launch._observe_process(
                direct_launch.process_id, direct_launch.process_created,
            )
            if process_active is not True:
                break
            QTest.qWait(100)
        assert direct_launch._observe_process(direct_launch.process_id, True) is not True
        assert direct_launch.close()
        direct_launch = None
    finally:
        if direct_launch is not None:
            if direct_launch._worker is not None and direct_launch._worker.is_alive():
                direct_launch._worker.join(timeout=45)
            if direct_launch._worker is not None and not direct_launch._worker.is_alive():
                direct_launch.poll()
            # The pinned fixture may only be removed after its process exits.
            deadline = time.monotonic() + 20
            while (direct_launch.process_id and time.monotonic() < deadline
                   and direct_launch._observe_process(direct_launch.process_id, True) is True):
                QTest.qWait(100)
            if direct_launch.can_close:
                direct_launch.close()
        h.close()


def test_registered_target_is_added_and_saved_through_workspace_editor(tmp_path):
    h = Harness(tmp_path)
    try:
        target_id = h.register_and_add()
        saved = h.core.editor.saved
        assert saved is not None and saved.version == 2 and not h.core.editor.dirty
        assert len(saved.items) == 1
        assert saved.items[0].target_type == "application"
        assert saved.items[0].target_id == target_id
        target = h.core.tasks.store.get_application_target(target_id)
        assert target["enabled"] == 0
    finally:
        h.close()


def test_only_selected_existing_local_exe_is_accepted(tmp_path):
    h = Harness(tmp_path)
    try:
        assert not h.registration.select_executable(str(h.selected_path.with_suffix(".cmd")))
        assert not h.registration.select_executable("\\\\server\\share\\not-local.exe")
        assert not h.registration.select_executable("https://example.test/app.exe")
        assert h.registration.select_executable(str(h.selected_path))
        assert h.registration.selected_name == "selected-safe-test"
    finally:
        h.close()


def test_v1_workspace_launch_runs_single_selected_test_target_and_reads_history(tmp_path):
    h = Harness(tmp_path)
    try:
        target_id = h.register_and_add()
        token = h.authorize_and_preview()
        before_runs = h.core.tasks.store.workspace_runs(limit=20)
        assert len(before_runs) == 1 and before_runs[0]["state"] in {"planned", "awaiting_authorization"}
        assert h.execution.confirm_and_start(token)
        assert not h.execution.confirm_and_start(token)
        assert len(h.core.tasks.store.workspace_runs(limit=20)) == 1
        deadline = time.monotonic() + 60
        while h.execution.state in {"starting", "running"} and time.monotonic() < deadline:
            h.execution.poll()
            QTest.qWait(50)
        if h.execution.state in {"starting", "running"}:
            h.execution.poll()
        assert h.execution.state == "completed", h.execution.status
        facts = h.execution.result
        assert facts["process_image_verified"] is True
        assert facts["target_count"] == 1
        assert facts["process_id"] > 0
        reread = type(h.core.tasks.store)(h.core.isolated_database_path)
        try:
            run = reread.workspace_run(before_runs[0]["run_id"])
            assert run is not None and run["state"] == "completed"
            assert len(reread.workspace_run_items(before_runs[0]["run_id"])) == 1
            assert reread.get_application_target(target_id)["enabled"] == 1
            assert len(reread.permission_audit(limit=100)) >= 4
        finally:
            reread.close()
        assert h.history.runs and h.history.workspaceId == h.fixture["workspace_id"]
    finally:
        h.close()


def test_content_change_after_preview_invalidates_confirmation_without_launch(tmp_path):
    h = Harness(tmp_path)
    try:
        h.register_and_add()
        assert h.registration.authorize_selected_target()
        assert h.execution.prepare_preview()
        token = h.execution.issue_confirmation()
        h.selected_path.write_bytes(h.selected_path.read_bytes() + b"changed")
        assert not h.execution.confirm_and_start(token)
        assert h.execution.state in {"stale", "failed"}
        assert h.execution._worker is None
    finally:
        h.close()


def test_v1_revocation_before_confirmation_blocks_old_plan(tmp_path):
    h = Harness(tmp_path)
    try:
        target_id = h.register_and_add()
        assert h.registration.authorize_selected_target()
        assert h.execution.prepare_preview()
        token = h.execution.issue_confirmation()
        h.core.tasks.set_application_enabled(target_id, False)
        # Re-granting must not revive a token issued under the prior grant epoch.
        h.core.tasks.set_application_enabled(target_id, True)
        assert not h.execution.confirm_and_start(token)
        assert h.execution._worker is None
        assert h.execution.state in {"stale", "failed", "unknown"}
    finally:
        h.close()


def test_workspace_user_application_bridge_and_picker_are_wired_to_qml(tmp_path):
    h = Harness(tmp_path)
    try:
        from user_application_workspace_bridge import UserApplicationWorkspaceBridge
        bridge = UserApplicationWorkspaceBridge(h.registration)
        assert bridge.enabled
        qml = (APP_ROOT / "qml" / "pages" / "WorkspaceCorePage.qml").read_text(encoding="utf-8")
        assert "workspaceUserApplication" in qml
        assert "userApplicationFileDialog" in qml
        assert "registerSelected" in qml
        assert "authorizeSelectedTarget" in qml
        assert "addSelectedTargetToWorkspace" in qml
        assert "workspaceCore.userApplicationLabEnabled" in qml
        assert "你明确选择的单个本机 .exe" in qml
        assert "已登记并单独授权的所选应用加入草稿" in qml
        assert "V1 正在处理已确认的所选应用" in qml
        assert "所选应用正在由工作线程启动" in (APP_ROOT / "domain" / "workspace_execution_lab.py").read_text(encoding="utf-8")
    finally:
        h.close()
