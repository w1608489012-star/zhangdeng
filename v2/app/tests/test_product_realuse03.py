"""Exact tests for multi-application workspaces using V1 services in isolated SQLite."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import sys
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
APP_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = APP_ROOT.parents[1]
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))
if str(REPOSITORY_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT / "src"))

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
QUICK_EXIT_TARGET = APP_ROOT / "evidence" / "test_targets" / "workspace_launch_quick_exit.exe"
QUICK_EXIT_SHA256 = "75bec3e7f3d9c557554731d9b189979fbee1083b8511330089b69243bf42128a"


def ensure_app():
    global APP
    APP = QGuiApplication.instance() or QGuiApplication(["product-realuse03-tests"])
    return APP


class Harness:
    def __init__(self, tmp_path):
        ensure_app()
        self.core = create_isolated_bridge(REPOSITORY_ROOT, include_user_application_fixture=True)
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
            self.core, self.plan_adapter, self.history, fixture_override=self.fixture,
        )
        self.execution_bridge = WorkspaceExecutionBridge(self.execution, self.plan)
        self._closed = False
        target_dir = self.core.isolated_root / "selected-test-targets"
        target_dir.mkdir()
        sources = (FIXED_TARGET, QUICK_EXIT_TARGET, FIXED_TARGET)
        payloads = [source.read_bytes() for source in sources]
        assert [hashlib.sha256(payload).hexdigest() for payload in payloads] == [
            FIXED_SHA256, QUICK_EXIT_SHA256, FIXED_SHA256,
        ]
        self.paths = []
        for index, payload in enumerate(payloads):
            path = target_dir / f"isolated-target-{index + 1}.exe"
            path.write_bytes(payload)
            self.paths.append(path)

    def register_add(self, path):
        assert self.registration.select_executable(str(path)), self.registration.status
        assert self.registration.register_selected(), self.registration.status
        target_id = self.registration.target_id
        assert self.registration._assert_registered_target(
            target_id=int(target_id), require_authorized=False,
        )
        assert self.registration.add_selected_target_to_workspace(), self.registration.status
        return int(target_id)

    def authorize(self, path):
        assert self.registration.select_executable(str(path)), self.registration.status
        assert self.registration.authorize_selected_target(), self.registration.status

    def save(self):
        assert self.core.editor.save(), self.core.editor.status

    def wait_run(self):
        deadline = time.monotonic() + 70
        while self.execution.state in {"starting", "running"} and time.monotonic() < deadline:
            self.execution.poll()
            QTest.qWait(50)
        if self.execution.state in {"starting", "running"}:
            self.execution.poll()

    def close(self):
        if self._closed:
            return
        self.execution_bridge._timer.stop()
        worker = self.execution._worker
        if worker is not None and worker.is_alive():
            worker.join(timeout=40)
            if worker.is_alive():
                raise AssertionError("launch worker did not finish; isolated resources retained")
            self.execution.poll()
        if self.execution.state == "unknown":
            self.execution.recheck()
        if self.plan_adapter.can_cancel:
            self.plan_adapter.cancel()
        if self.execution._token:
            self.execution.cancel_confirmation(self.execution._token)
        if self.execution.result.get("item_results"):
            deadline = time.monotonic() + 20
            while self.execution.process_active and time.monotonic() < deadline:
                QTest.qWait(100)
        assert self.execution.prepare_close(), self.execution.status
        self.registration.close()
        self.core.close()
        self._closed = True


def test_three_targets_can_be_registered_added_reordered_removed_and_read_back(tmp_path):
    h = Harness(tmp_path)
    try:
        ids = [h.register_add(path) for path in h.paths]
        assert len(set(ids)) == 3
        assert [item.target_id for item in h.core.editor.selected_draft_items] == ids
        bridge = h.core
        assert hasattr(bridge, "moveDraftTarget") and hasattr(bridge, "removeDraftTarget")
        assert bridge.moveDraftTarget(ids[2], -1)
        assert bridge.moveDraftTarget(ids[2], -1)
        assert bridge.removeDraftTarget(ids[1])
        assert [item.target_id for item in h.core.editor.selected_draft_items] == [ids[2], ids[0]]
        h.save()
        reader = type(h.core.tasks.store)(h.core.isolated_database_path)
        try:
            saved_row = reader.workspace(h.fixture["workspace_id"])
            saved_items = reader.workspace_items(h.fixture["workspace_id"])
            assert saved_row is not None and int(saved_row["version"]) == 2
            assert [(str(item["target_type"]), int(item["target_id"])) for item in saved_items] == [
                ("application", ids[2]), ("application", ids[0]),
            ]
            assert len(reader.workspace_runs(limit=20)) == 0
            assert len(reader.list_tasks(limit=20)) == 0
        finally:
            reader.close()
        assert h.registration.select_registered_target(ids[0])
        assert not h.registration.can_add_to_workspace
        assert not h.registration.add_selected_target_to_workspace()
    finally:
        h.close()


def test_each_application_requires_independent_v1_grant_before_whole_preview(tmp_path):
    h = Harness(tmp_path)
    try:
        ids = [h.register_add(path) for path in h.paths[:2]]
        h.save()
        h.authorize(h.paths[0])
        assert not h.execution.prepare_preview()
        assert h.execution.state != "awaiting_authorization"
        h.authorize(h.paths[1])
        h.save() if h.core.editor.dirty else None
        assert h.execution.prepare_preview(), h.execution.status
        preview = h.plan_adapter._preview
        assert preview is not None
        assert [int(item.target_id) for item in preview.items] == ids
        assert all(item.state == "ready" for item in preview.items)
        h.plan_adapter.cancel()
    finally:
        h.close()


def test_v1_workspace_service_launches_two_targets_sequentially_and_reads_each_item(tmp_path):
    h = Harness(tmp_path)
    try:
        ids = [h.register_add(path) for path in h.paths[:2]]
        h.save()
        for path in h.paths[:2]:
            h.authorize(path)
        assert h.execution.prepare_preview(), h.execution.status
        token = h.execution.issue_confirmation()
        assert token
        before_runs = h.core.tasks.store.workspace_runs(limit=20)
        assert len(before_runs) == 1
        assert h.execution.confirm_and_start(token)
        assert not h.execution.confirm_and_start(token)
        h.wait_run()
        assert h.execution.state == "partial_success", h.execution.status
        result = h.execution.result
        assert result["target_count"] == 2
        assert [item["target_id"] for item in result["item_results"]] == ids
        assert result["item_results"][0]["state"] == "completed"
        assert result["item_results"][0]["process_created"] is True
        assert result["item_results"][1]["state"] == "failed"
        assert result["item_results"][1]["process_created"] is True
        assert result["item_results"][1]["process_active"] is False
        reader = type(h.core.tasks.store)(h.core.isolated_database_path)
        try:
            run = reader.workspace_run(before_runs[0]["run_id"])
            items = reader.workspace_run_items(before_runs[0]["run_id"])
            assert run["state"] == "partial_failure"
            assert [int(item["target_id"]) for item in items] == ids
            assert [int(item["item_index"]) for item in items] == [0, 1]
            assert items[0]["state"] == "completed" and items[0]["process_confirmed_running"] == 1
            assert items[1]["state"] == "failed" and items[1]["request_submitted"] == 1
            assert items[1]["process_confirmed_running"] == 0
            assert all(reader.get_application_target(target_id)["enabled"] == 1 for target_id in ids)
            assert len(reader.workspace_runs(limit=20)) == 1
        finally:
            reader.close()
    finally:
        h.close()


def test_v1_multi_target_response_loss_stays_unknown_until_readonly_recovery(tmp_path):
    h = Harness(tmp_path)
    original_execute = h.execution.plan.workspace_service.execute_launch_request
    calls = {"count": 0}
    try:
        ids = [h.register_add(path) for path in h.paths[:2]]
        h.save()
        for path in h.paths[:2]:
            h.authorize(path)
        assert h.execution.prepare_preview(), h.execution.status
        token = h.execution.issue_confirmation()
        assert token
        before_runs = h.core.tasks.store.workspace_runs(limit=20)
        assert len(before_runs) == 1

        def commit_then_lose_response(request, launcher):
            calls["count"] += 1
            result = original_execute(request, launcher)
            assert str(result["run_id"]) == str(before_runs[0]["run_id"])
            raise RuntimeError("injected committed multi-target response loss")

        h.execution.plan.workspace_service.execute_launch_request = commit_then_lose_response
        assert h.execution.confirm_and_start(token)
        assert not h.execution.confirm_and_start(token)
        h.wait_run()
        assert h.execution.state == "unknown", h.execution.status
        assert h.execution._worker_result is None and h.execution._worker_error
        assert not h.execution.confirm_and_start(token)

        reader = type(h.core.tasks.store)(h.core.isolated_database_path)
        try:
            runs = reader.workspace_runs(h.fixture["workspace_id"], 20)
            assert len(runs) == 1
            persisted = reader.workspace_run_items(str(runs[0]["run_id"]))
            assert [int(item["target_id"]) for item in persisted] == ids
            assert [int(item["item_index"]) for item in persisted] == [0, 1]
            assert [str(item["state"]) for item in persisted] == ["completed", "failed"]
            task = reader.get_task(str(runs[0]["task_id"]))
            assert json.loads(str(task["result_json"]))["workspace_run"] == "partial_failure"
        finally:
            reader.close()

        h.execution.plan.workspace_service.execute_launch_request = original_execute
        assert h.execution.recheck(), h.execution.status
        assert h.execution.state == "partial_success"
        results = h.execution.result["item_results"]
        assert [int(item["target_id"]) for item in results] == ids
        assert [str(item["state"]) for item in results] == ["completed", "failed"]
        assert calls["count"] == 1
        assert len(h.core.tasks.store.workspace_runs(limit=20)) == 1
    finally:
        h.execution.plan.workspace_service.execute_launch_request = original_execute
        h.close()


def test_v1_partial_failure_keeps_per_target_outcomes_independent(tmp_path):
    h = Harness(tmp_path)
    try:
        ids = [h.register_add(path) for path in h.paths[:2]]
        h.save()
        for path in h.paths[:2]:
            h.authorize(path)

        from super_brain.launcher import WindowsApplicationLauncher
        class OneTargetFails(WindowsApplicationLauncher):
            def launch(self, authorization):
                if int(authorization.application.target_id) == ids[1]:
                    from super_brain.launcher import LaunchOutcome
                    return LaunchOutcome(False, False, None, "injected pre-creation rejection")
                return super().launch(authorization)
        h.execution._launcher_factory = OneTargetFails
        assert h.execution.prepare_preview(), h.execution.status
        token = h.execution.issue_confirmation()
        assert h.execution.confirm_and_start(token)
        h.wait_run()
        assert h.execution.state == "partial_success", h.execution.status
        results = h.execution.result["item_results"]
        assert [(item["target_id"], item["state"]) for item in results] == [
            (ids[0], "completed"), (ids[1], "failed"),
        ]
        assert results[0]["process_created"] is True
        assert results[1]["process_created"] is False
        assert results[1]["process_id"] is None
        reader = type(h.core.tasks.store)(h.core.isolated_database_path)
        try:
            run = reader.workspace_runs(h.fixture["workspace_id"], 10)[0]
            items = reader.workspace_run_items(run["run_id"])
            assert run["state"] == "partial_failure"
            assert [str(item["state"]) for item in items] == ["completed", "failed"]
            child = reader.get_task(str(items[1]["child_task_id"]))
            assert child is not None and child["status"] == "failed"
            assert json.loads(str(child["result_json"]))["launch_request"] == "not_submitted"
        finally:
            reader.close()
    finally:
        h.close()


def test_multi_target_content_change_revocation_and_duplicate_confirmation_are_blocked(tmp_path):
    h = Harness(tmp_path)
    try:
        ids = [h.register_add(path) for path in h.paths[:2]]
        h.save()
        for path in h.paths[:2]:
            h.authorize(path)
        assert h.execution.prepare_preview(), h.execution.status
        token = h.execution.issue_confirmation()
        h.paths[1].write_bytes(h.paths[1].read_bytes() + b"modified")
        assert not h.execution.confirm_and_start(token)
        assert h.execution._worker is None
        assert not h.execution.confirm_and_start(token)
        assert len(h.core.tasks.store.workspace_runs(limit=20)) == 1
        assert h.execution.state in {"stale", "failed", "unknown"}
    finally:
        h.close()


def test_revoking_one_application_invalidates_the_whole_workspace_confirmation(tmp_path):
    h = Harness(tmp_path)
    try:
        ids = [h.register_add(path) for path in h.paths[:2]]
        h.save()
        for path in h.paths[:2]:
            h.authorize(path)
        assert h.execution.prepare_preview(), h.execution.status
        token = h.execution.issue_confirmation()
        assert token
        h.core.tasks.set_application_enabled(ids[1], False)
        assert not h.execution.confirm_and_start(token)
        assert not h.execution.confirm_and_start(token)
        assert h.execution._worker is None
        assert h.execution.state == "stale"
        assert len(h.core.tasks.store.workspace_runs(limit=20)) == 1
    finally:
        h.close()


def test_saved_workspace_version_change_invalidates_old_multi_target_token(tmp_path):
    h = Harness(tmp_path)
    try:
        ids = [h.register_add(path) for path in h.paths[:2]]
        h.save()
        for path in h.paths[:2]:
            h.authorize(path)
        assert h.execution.prepare_preview(), h.execution.status
        token = h.execution.issue_confirmation()
        assert token
        from super_brain.automation import WorkspaceService
        from super_brain.storage import LocalStore
        from super_brain.tasking import TaskService
        writer = LocalStore(h.core.isolated_database_path)
        try:
            service = WorkspaceService(TaskService(writer, sample_interval_seconds=10))
            service.update_workspace(
                h.fixture["workspace_id"], "本机应用隔离启动工作空间", "外部版本变化。",
                [("application", target_id) for target_id in ids],
            )
        finally:
            writer.close()
        assert not h.execution.confirm_and_start(token)
        assert h.execution._worker is None
        assert h.execution.state == "stale"
        assert len(h.core.tasks.store.workspace_runs(limit=20)) == 1
    finally:
        h.close()


def test_multiple_target_controls_and_per_item_result_are_wired_without_paths_in_qml():
    qml = (APP_ROOT / "qml" / "pages" / "WorkspaceCorePage.qml").read_text(encoding="utf-8")
    assert "moveDraftTarget" in qml and "removeDraftTarget" in qml
    assert "executionLab.itemResults" in qml
    assert "modelData.target_path" not in qml
    bridge = (APP_ROOT / "workspace_execution_bridge.py").read_text(encoding="utf-8")
    assert "itemResults" in bridge
