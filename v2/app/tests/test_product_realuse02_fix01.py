"""Lifecycle regression tests for the isolated user-selected application launch."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import threading
import time

import pytest
from PySide6.QtTest import QTest

import test_product_realuse02 as realuse

APP_ROOT = realuse.APP_ROOT
QUICK_EXIT_TARGET = APP_ROOT / "evidence" / "test_targets" / "workspace_launch_quick_exit.exe"
QUICK_EXIT_SHA256 = "75bec3e7f3d9c557554731d9b189979fbee1083b8511330089b69243bf42128a"


class BlockingFailureLauncher:
    def __init__(self):
        self.entered = threading.Event()
        self.release = threading.Event()

    def launch(self, _authorization):
        self.entered.set()
        if not self.release.wait(15):
            raise TimeoutError("test launcher release was not signaled")
        from super_brain.launcher import LaunchOutcome
        return LaunchOutcome(
            False, False, None, "injected V1-contract rejection before process submission",
        )


class FailureLauncher:
    def launch(self, _authorization):
        from super_brain.launcher import LaunchOutcome
        return LaunchOutcome(
            False, False, None, "injected safe CreateProcess rejection before submission",
        )


def _select_test_target(h, tmp_path: Path, *, source: Path | None = None, inside_isolated_root=False):
    source = source or realuse.FIXED_TARGET
    payload = source.read_bytes()
    if source == realuse.FIXED_TARGET:
        assert hashlib.sha256(payload).hexdigest() == realuse.FIXED_SHA256
    else:
        assert hashlib.sha256(payload).hexdigest() == QUICK_EXIT_SHA256
    if inside_isolated_root:
        selected_dir = Path(h.core.isolated_root) / "selected-long-running-target"
        selected_dir.mkdir(parents=True, exist_ok=True)
        selected_path = selected_dir / "selected-lifecycle-test.exe"
        selected_path.write_bytes(payload)
    else:
        # Keep the harmless target outside V2-owned resources without placing
        # an executable in pytest's short-lived EE01 temp root.
        selected_path = source.resolve(strict=True)
    h.selected_path = selected_path
    return selected_path


def _start_and_wait(h, *, timeout=20):
    token = h.authorize_and_preview()
    before_runs = h.core.tasks.store.workspace_runs(limit=20)
    assert len(before_runs) == 1
    assert h.execution.confirm_and_start(token)
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        h.execution.poll()
        if h.execution._worker is not None and not h.execution._worker.is_alive():
            h.execution.poll()
            break
        QTest.qWait(25)
    assert h.execution._worker is not None and not h.execution._worker.is_alive(), h.execution.status
    return token, before_runs[0]["run_id"]


def _wait_process_exit(adapter, timeout=15):
    deadline = time.monotonic() + timeout
    while adapter.process_active and time.monotonic() < deadline:
        QTest.qWait(50)
    return not adapter.process_active


def test_verified_external_long_running_application_does_not_block_v2_close_or_get_killed(tmp_path):
    h = realuse.Harness(tmp_path)
    try:
        target = _select_test_target(h, tmp_path)
        h.register_and_add()
        _token, run_id = _start_and_wait(h)
        assert h.execution.state == "completed", h.execution.status
        facts = h.execution.result
        process_id = int(facts["process_id"])
        assert facts["process_created"] is True
        assert facts["process_active"] is True
        assert "已证明创建目标进程" in h.execution_bridge.resultSummary
        assert "当前仍在运行" in h.execution_bridge.resultSummary
        assert Path(target).is_file()
        assert h.core.isolated_root not in target.parents
        owned_root = Path(h.core.isolated_root)
        isolated_database = Path(h.core.isolated_database_path)
        assert h.execution.prepare_close() is True

        # This mirrors the main-window close sequence after its safety gate. The app
        # executable belongs to the separate test fixture, not the V2-owned temp root.
        h.execution_bridge._timer.stop()
        h.registration.close()
        h.core.close()
        h._closed = True

        assert not owned_root.exists()
        assert not isolated_database.exists()
        post_close = h.execution._process_facts(process_id)
        assert post_close is not None and post_close["active"] is True
        assert post_close["image_path"] is not None
        assert _wait_process_exit(h.execution), "test application did not exit naturally"
        assert h.execution._process_facts(process_id)["active"] is False
    finally:
        if not h._closed:
            h.close()


def test_running_target_inside_owned_temp_root_blocks_cleanup_until_process_exit(tmp_path):
    h = realuse.Harness(tmp_path)
    try:
        target = _select_test_target(h, tmp_path, inside_isolated_root=True)
        h.register_and_add()
        _start_and_wait(h)
        assert h.execution.state == "completed", h.execution.status
        assert h.execution.process_active is True
        root = Path(h.core.isolated_root)
        database = Path(h.core.isolated_database_path)
        assert target.is_relative_to(root)
        assert h.execution.prepare_close() is False
        assert root.exists() and database.is_file()
        assert "临时" in h.execution.status or "目录" in h.execution.status

        assert _wait_process_exit(h.execution), "test application did not exit naturally"
        assert h.execution.prepare_close() is True
        h.close()
    finally:
        if not h._closed:
            h.close()


def test_inflight_start_blocks_close_and_keeps_isolated_resources_open(tmp_path):
    h = realuse.Harness(tmp_path)
    launcher = BlockingFailureLauncher()
    try:
        _select_test_target(h, tmp_path)
        h.register_and_add()
        h.execution._launcher_factory = lambda: launcher
        token = h.authorize_and_preview()
        assert h.execution.confirm_and_start(token)
        assert launcher.entered.wait(15), "V1 worker did not reach the fixed failure launcher"
        root = Path(h.core.isolated_root)
        database = Path(h.core.isolated_database_path)
        assert h.execution.state in {"starting", "running"}
        assert h.execution.prepare_close() is False
        assert root.exists() and database.is_file()
        assert h.core.tasks.store.connection.execute("SELECT COUNT(*) FROM tasks").fetchone()[0] >= 2

        launcher.release.set()
        deadline = time.monotonic() + 15
        while h.execution._worker.is_alive() and time.monotonic() < deadline:
            QTest.qWait(25)
        assert not h.execution._worker.is_alive()
        h.execution.poll()
        assert h.execution.state == "failed", h.execution.status
        assert h.execution.result["process_created"] is False
        assert "明确回读启动请求未提交" in h.execution_bridge.resultSummary
        assert h.execution.prepare_close() is True
    finally:
        launcher.release.set()
        if not h._closed:
            h.close()


def test_committed_start_response_loss_is_unknown_until_readonly_recovery(tmp_path):
    h = realuse.Harness(tmp_path)
    try:
        _select_test_target(h, tmp_path)
        h.register_and_add()
        original = h.execution.plan.workspace_service.execute_launch_request

        def commit_then_lose_response(request, launcher):
            original(request, launcher)
            raise RuntimeError("injected committed start response loss")

        h.execution.plan.workspace_service.execute_launch_request = commit_then_lose_response
        token, run_id = _start_and_wait(h)
        assert h.execution.state == "unknown", h.execution.status
        assert h.execution.prepare_close() is False
        assert not h.execution.confirm_and_start(token)
        assert len(h.core.tasks.store.workspace_runs(limit=20)) == 1
        assert h.execution._worker_result is None
        assert h.execution._worker_error is True

        h.execution.plan.workspace_service.execute_launch_request = original
        assert h.execution.recheck() is True, h.execution.status
        assert h.execution.state == "completed"
        assert h.execution.result["process_created"] is True
        assert len(h.core.tasks.store.workspace_runs(limit=20)) == 1
        assert h.core.tasks.store.workspace_run(run_id)["state"] == "completed"
        assert h.execution_bridge.resultSummary
        assert h.execution.prepare_close() is True
    finally:
        if not h._closed:
            h.close()


def test_v1_start_failure_is_read_back_as_failure_not_success(tmp_path):
    h = realuse.Harness(tmp_path)
    try:
        _select_test_target(h, tmp_path)
        h.register_and_add()
        h.execution._launcher_factory = FailureLauncher
        _start_and_wait(h)
        assert h.execution.state == "failed", h.execution.status
        assert h.execution.result["process_created"] is False
        assert h.execution.result["process_active"] is False
        assert h.execution.result["process_id"] is None
        assert len(h.core.tasks.store.workspace_runs(limit=20)) == 1
        assert h.core.tasks.store.workspace_runs(limit=20)[0]["state"] == "partial_failure"
        assert "未创建目标进程" in h.execution_bridge.resultSummary
        assert h.execution.prepare_close() is True
    finally:
        if not h._closed:
            h.close()


def test_fast_exit_is_recorded_as_created_but_not_currently_running(tmp_path):
    h = realuse.Harness(tmp_path)
    try:
        payload = QUICK_EXIT_TARGET.read_bytes()
        assert hashlib.sha256(payload).hexdigest() == QUICK_EXIT_SHA256
        _select_test_target(h, tmp_path, source=QUICK_EXIT_TARGET)
        target_id = h.register_and_add()
        _start_and_wait(h)
        assert h.execution.state == "failed", h.execution.status
        result = h.execution.result
        assert result["process_created"] is True
        assert result["process_active"] is False
        assert result["process_id"] > 0
        assert result["exit_code"] == 0
        item = h.core.tasks.store.workspace_run_items(h.core.tasks.store.workspace_runs(limit=20)[0]["run_id"])[0]
        assert item["request_submitted"] == 1
        assert item["process_confirmed_running"] == 0
        assert h.core.tasks.store.get_application_target(target_id)["enabled"] == 1
        assert "当前已退出" in h.execution.status or "当前仍运行" in h.execution.status
        assert h.execution.prepare_close() is True
    finally:
        if not h._closed:
            h.close()
