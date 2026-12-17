from __future__ import annotations

import ast
import ctypes
import json
import sqlite3
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from super_brain.automation import (
    ClipboardTaskService,
    WorkspaceService,
    execute_clipboard_request_and_audit,
)
from super_brain.automation_gui import AutomationCenterWindow
from super_brain.clipboard import (
    ClipboardOperationError,
    WindowsClipboard,
    make_snapshot,
    transform_text,
)
from super_brain.file_operations import FileSearchOptions, RenameRule, validate_authorized_directory
from super_brain.launcher import LaunchOutcome
from super_brain.models import Sample
from super_brain.permissions import PermissionDenied
from super_brain.storage import LocalStore
from super_brain.tasking import (
    TaskService,
    execute_application_launch_and_audit,
    execute_file_search_and_audit,
)


class V5FixtureStore(LocalStore):
    """Open an authentic pre-SB-003C schema-v5 layout for migration coverage."""

    def _migrate(self) -> None:
        version = self.schema_version
        self.connection.execute("BEGIN IMMEDIATE")
        try:
            if version == 0:
                self._create_v1_schema()
            if version < 2:
                self._create_v2_schema()
                self._backfill_v1_events()
            if version < 3:
                self._create_v3_schema()
            if version < 4:
                self._create_v4_schema()
            if version < 5:
                self._create_v5_schema()
            self.connection.execute("PRAGMA user_version = 5")
            self.connection.commit()
        except BaseException:
            self.connection.rollback()
            raise


class FailingV6Store(V5FixtureStore):
    def _migrate(self) -> None:
        version = self.schema_version
        self.connection.execute("BEGIN IMMEDIATE")
        try:
            if version == 0:
                self._create_v1_schema()
            if version < 2:
                self._create_v2_schema()
                self._backfill_v1_events()
            if version < 3:
                self._create_v3_schema()
            if version < 4:
                self._create_v4_schema()
            if version < 5:
                self._create_v5_schema()
            if version < 6:
                self._create_v6_schema()
                raise sqlite3.OperationalError("injected v6 migration failure")
            self.connection.execute("PRAGMA user_version = 5")
            self.connection.commit()
        except BaseException:
            self.connection.rollback()
            raise


class FakeLauncher:
    def __init__(self, outcomes=None, on_launch=None) -> None:
        self.outcomes = list(outcomes or [LaunchOutcome(True, True, 123, "simulated running")])
        self.on_launch = on_launch
        self.calls: list[str] = []
        self.lock = threading.Lock()

    def launch(self, authorization):
        with self.lock:
            index = len(self.calls)
            self.calls.append(authorization.application.executable_path)
        if self.on_launch is not None:
            self.on_launch(index)
        return self.outcomes[min(index, len(self.outcomes) - 1)]


class FakeClipboard:
    def __init__(self, text: str = "") -> None:
        self.text = text
        self.failure: ClipboardOperationError | None = None
        self.writes = 0

    def read_snapshot(self):
        if self.failure:
            raise self.failure
        return make_snapshot(self.text)

    def write_if_unchanged(self, expected_digest: str, replacement: str) -> None:
        if self.failure:
            raise self.failure
        current = make_snapshot(self.text)
        if current.digest != expected_digest:
            raise ClipboardOperationError("changed", "剪贴板内容已改变。")
        make_snapshot(replacement)
        self.text = replacement
        self.writes += 1


class BlockingFakeClipboard(FakeClipboard):
    def __init__(self, text: str) -> None:
        super().__init__(text)
        self.entered_write = threading.Event()
        self.release_write = threading.Event()

    def write_if_unchanged(self, expected_digest: str, replacement: str) -> None:
        self.entered_write.set()
        if not self.release_write.wait(timeout=5):
            raise ClipboardOperationError("busy", "simulated clipboard remained busy")
        super().write_if_unchanged(expected_digest, replacement)


class SimulatedKernel32:
    def __init__(self, clipboard_text: str) -> None:
        self.buffers: dict[int, ctypes.Array] = {}
        self.sizes: dict[int, int] = {}
        self.current_handle = self._allocate(clipboard_text)

    def _allocate(self, text: str, size: int | None = None) -> int:
        raw = (text + "\x00").encode("utf-16-le")
        buffer = ctypes.create_string_buffer(raw)
        handle = ctypes.addressof(buffer)
        self.buffers[handle] = buffer
        self.sizes[handle] = len(raw) if size is None else size
        return handle

    def GlobalSize(self, handle: int) -> int:
        return self.sizes.get(int(handle), 0)

    def GlobalLock(self, handle: int) -> int:
        return int(handle) if int(handle) in self.buffers else 0

    def GlobalUnlock(self, _handle: int) -> int:
        return 1

    def GlobalAlloc(self, _flags: int, size: int) -> int:
        buffer = ctypes.create_string_buffer(int(size))
        handle = ctypes.addressof(buffer)
        self.buffers[handle] = buffer
        self.sizes[handle] = int(size)
        return handle

    def GlobalFree(self, handle: int) -> int:
        self.buffers.pop(int(handle), None)
        self.sizes.pop(int(handle), None)
        return 0

    def text(self, handle: int | None = None) -> str | None:
        active = self.current_handle if handle is None else handle
        if active is None:
            return None
        raw = ctypes.string_at(active, self.sizes[int(active)])
        return raw.decode("utf-16-le").split("\x00", 1)[0]


class SimulatedUser32:
    def __init__(self, kernel32: SimulatedKernel32, is_window: bool = True,
                 is_window_answers: list[bool] | None = None,
                 set_clipboard_answers: list[bool] | None = None) -> None:
        self.kernel32 = kernel32
        self.is_window = is_window
        self.is_window_answers = list(is_window_answers or [])
        self.set_clipboard_answers = list(set_clipboard_answers or [True])
        self.is_window_calls: list[int] = []
        self.open_calls: list[int | None] = []
        self.empty_calls = 0
        self.set_calls = 0
        self.closed = 0

    def IsWindow(self, handle: int) -> bool:
        self.is_window_calls.append(int(handle))
        if self.is_window_answers:
            return self.is_window_answers.pop(0)
        return self.is_window

    def OpenClipboard(self, handle: int | None) -> bool:
        self.open_calls.append(handle)
        return True

    def CloseClipboard(self) -> bool:
        self.closed += 1
        return True

    def IsClipboardFormatAvailable(self, _format: int) -> bool:
        return self.kernel32.current_handle is not None

    def GetClipboardData(self, _format: int) -> int | None:
        return self.kernel32.current_handle

    def EmptyClipboard(self) -> bool:
        self.empty_calls += 1
        self.kernel32.current_handle = None
        return True

    def SetClipboardData(self, _format: int, handle: int) -> int | None:
        self.set_calls += 1
        succeeds = self.set_clipboard_answers.pop(0) if self.set_clipboard_answers else True
        if not succeeds:
            return None
        self.kernel32.current_handle = int(handle)
        return int(handle)


class SimulatedWindowsClipboard(WindowsClipboard):
    def __init__(self, owner_handle: int | None, user32: SimulatedUser32,
                 kernel32: SimulatedKernel32) -> None:
        super().__init__(owner_handle=owner_handle, attempts=1)
        self.user32 = user32
        self.kernel32 = kernel32

    def _apis(self):
        return self.user32, self.kernel32


class FakeWindow:
    def __init__(self) -> None:
        self.destroyed = False
        self.cancelled_after: list[str] = []

    def after_cancel(self, callback_id: str) -> None:
        self.cancelled_after.append(callback_id)

    def destroy(self) -> None:
        self.destroyed = True


class AcquiredGuard:
    acquired = True


class SB003CTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.database = self.root / "super-brain.sqlite3"
        self.store = LocalStore(self.database)
        self.tasks = TaskService(self.store, 10)
        self.workspaces = WorkspaceService(self.tasks)
        self.clipboard_tasks = ClipboardTaskService(self.tasks)

    def tearDown(self) -> None:
        self.store.close()
        self.temporary.cleanup()

    def _app(self, name: str = "Sample App") -> tuple[int, Path]:
        path = self.root / f"{name}.exe"
        path.write_bytes(b"local simulated executable")
        return self.tasks.register_application(str(path)), path

    def test_workspace_crud_copy_order_and_delete_keep_execution_history(self) -> None:
        first_id, _ = self._app("First")
        second_id, _ = self._app("Second")
        workspace_id = self.workspaces.create_workspace(
            "Study", "local profile", [("application", first_id), ("application", second_id)],
        )
        self.workspaces.update_workspace(
            workspace_id, "Python Study", "edited", [("application", second_id), ("application", first_id)],
        )
        ordered = self.store.workspace_items(workspace_id)
        self.assertEqual([int(row["target_id"]) for row in ordered], [second_id, first_id])
        copied = self.workspaces.copy_workspace(workspace_id, "Python Study Copy")
        self.assertNotEqual(copied, workspace_id)
        self.assertEqual(len(self.store.workspace_items(copied)), 2)
        self.workspaces.set_workspace_enabled(copied, False)
        self.assertFalse(bool(self.store.workspace(copied)["enabled"]))
        self.workspaces.set_workspace_enabled(copied, True)
        preview = self.workspaces.prepare_launch(workspace_id)
        self.workspaces.approve_launch(preview, user_confirmed=False)
        self.workspaces.delete_workspace(workspace_id)
        self.assertIsNone(self.store.workspace(workspace_id))
        self.assertIsNotNone(self.store.workspace_run(preview.run_id))
        self.assertEqual(self.store.workspace_run(preview.run_id)["state"], "cancelled")

    def test_application_worker_finishes_audit_before_future_completes(self) -> None:
        app_id, _ = self._app("Worker Audit")
        preview = self.tasks.prepare_launch("app.launch", app_id)
        approval = self.tasks.approve_launch(
            preview.task_id, user_confirmed=True,
            acknowledged_device_state=preview.device_status.state,
        )
        executor = ThreadPoolExecutor(max_workers=1)
        future = executor.submit(
            execute_application_launch_and_audit,
            self.database, 10, approval.request, FakeLauncher(),
        )
        outcome = future.result(timeout=5)
        executor.shutdown(wait=True)
        self.assertTrue(outcome.process_confirmed_running)
        self.assertEqual(self.store.get_task(preview.task_id)["status"], "completed")

    def test_application_worker_records_unknown_if_launcher_raises_after_claim(self) -> None:
        app_id, _ = self._app("Unknown Worker")
        preview = self.tasks.prepare_launch("app.launch", app_id)
        request = self.tasks.approve_launch(
            preview.task_id, user_confirmed=True,
            acknowledged_device_state=preview.device_status.state,
        ).request

        class RaisingLauncher:
            def launch(self, _authorization):
                raise OSError("simulated uncertain native outcome")

        with self.assertRaises(OSError):
            execute_application_launch_and_audit(self.database, 10, request, RaisingLauncher())
        task = self.store.get_task(preview.task_id)
        self.assertEqual(task["status"], "failed")
        self.assertEqual(json.loads(task["result_json"])["outcome"], "unknown_needs_review")
        self.assertIsNotNone(task["execution_attempted_at_utc"])

    def test_file_search_worker_finishes_audit_on_its_private_store(self) -> None:
        directory = self.root / "authorized-search"
        directory.mkdir()
        (directory / "target.txt").write_text("do not read body", encoding="utf-8")
        directory_id = self.tasks.register_file_directory(
            str(directory), allow_search=True, allow_rename=False,
        )
        request = self.tasks.prepare_file_search(
            directory_id, FileSearchOptions(keyword="target"),
        )
        task_id = request.authorization.task_id
        executor = ThreadPoolExecutor(max_workers=1)
        future = executor.submit(execute_file_search_and_audit, self.database, 10, request)
        result = future.result(timeout=5)
        executor.shutdown(wait=True)
        self.assertEqual(result.total_matches, 1)
        self.assertEqual(self.store.get_task(task_id)["status"], "completed")

    def test_workspace_executes_sequentially_and_separates_request_from_running_confirmation(self) -> None:
        first_id, first_path = self._app("First")
        second_id, second_path = self._app("Second")
        workspace_id = self.workspaces.create_workspace(
            "Apps", "", [("application", first_id), ("application", second_id)],
        )
        preview = self.workspaces.prepare_launch(workspace_id)
        self.assertEqual(len(preview.items), 2)
        for item, expected_path in zip(preview.items, (first_path, second_path)):
            self.assertTrue(Path(item.target_path).samefile(expected_path))
        request = self.workspaces.approve_launch(preview, user_confirmed=True)
        launcher = FakeLauncher([
            LaunchOutcome(True, False, 11, "request sent but no running process confirmation"),
            LaunchOutcome(True, True, 12, "running"),
        ])
        result = self.workspaces.execute_launch_request(
            request, launcher, self.workspaces.cancel_event(request.run_id),
        )
        self.assertEqual(len(launcher.calls), 2)
        for actual_path, expected_path in zip(launcher.calls, (first_path, second_path)):
            self.assertTrue(Path(actual_path).samefile(expected_path))
        self.assertEqual(result["state"], "partial_failure")
        items = self.store.workspace_run_items(request.run_id)
        self.assertEqual([row["state"] for row in items], ["failed", "completed"])
        self.assertEqual([bool(row["request_submitted"]) for row in items], [True, True])
        self.assertEqual([bool(row["process_confirmed_running"]) for row in items], [False, True])
        self.assertEqual(self.store.get_task(request.task_id)["status"], "failed")

    def test_workspace_cancel_stops_later_items_without_interrupting_current_item(self) -> None:
        first_id, _ = self._app("Cancel First")
        second_id, _ = self._app("Cancel Second")
        workspace_id = self.workspaces.create_workspace(
            "Cancel Test", "", [("application", first_id), ("application", second_id)],
        )
        preview = self.workspaces.prepare_launch(workspace_id)
        request = self.workspaces.approve_launch(preview, user_confirmed=True)
        cancel_event = self.workspaces.cancel_event(request.run_id)
        launcher = FakeLauncher(on_launch=lambda _index: cancel_event.set())
        result = self.workspaces.execute_launch_request(request, launcher, cancel_event)
        self.assertTrue(result["cancelled"])
        self.assertEqual(len(launcher.calls), 1)
        items = self.store.workspace_run_items(request.run_id)
        self.assertEqual([row["state"] for row in items], ["completed", "not_attempted"])
        self.assertEqual(self.store.get_task(request.task_id)["status"], "cancelled")

    def test_concurrent_replay_of_same_workspace_confirmation_starts_only_once(self) -> None:
        app_id, _ = self._app("Concurrent")
        workspace_id = self.workspaces.create_workspace("One", "", [("application", app_id)])
        preview = self.workspaces.prepare_launch(workspace_id)
        request = self.workspaces.approve_launch(preview, user_confirmed=True)
        launcher = FakeLauncher()
        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(
                self.workspaces.execute_launch_request, request, launcher, threading.Event(),
            ) for _ in range(2)]
            results = []
            for future in futures:
                try:
                    results.append(future.result())
                except PermissionDenied:
                    results.append("denied")
        self.assertEqual(len(launcher.calls), 1)
        self.assertEqual(sum(isinstance(item, dict) for item in results), 1)
        self.assertIn("denied", results)

    def test_revoked_target_or_disabled_workspace_stops_before_launch(self) -> None:
        app_id, _ = self._app("Revoked")
        workspace_id = self.workspaces.create_workspace("Revocation", "", [("application", app_id)])
        preview = self.workspaces.prepare_launch(workspace_id)
        request = self.workspaces.approve_launch(preview, user_confirmed=True)
        self.tasks.set_application_enabled(app_id, False)
        launcher = FakeLauncher()
        result = self.workspaces.execute_launch_request(
            request, launcher, self.workspaces.cancel_event(request.run_id),
        )
        self.assertEqual(launcher.calls, [])
        self.assertIn(result["state"], {"partial_failure", "failed"})
        self.assertEqual(self.store.workspace_run_items(request.run_id)[0]["state"], "failed")

        second_id, _ = self._app("Disabled Workspace")
        second_workspace = self.workspaces.create_workspace("Disable", "", [("application", second_id)])
        second_preview = self.workspaces.prepare_launch(second_workspace)
        second_request = self.workspaces.approve_launch(second_preview, user_confirmed=True)
        self.workspaces.set_workspace_enabled(second_workspace, False)
        with self.assertRaises(PermissionDenied):
            self.workspaces.execute_launch_request(second_request, launcher)
        self.assertNotIn(str(self.root / "Disabled Workspace.exe"), launcher.calls)

    def test_workspace_skill_revocation_is_rechecked_before_each_target(self) -> None:
        app_id, _ = self._app("Coordinator Revoked")
        workspace_id = self.workspaces.create_workspace("Coordinator", "", [("application", app_id)])
        preview = self.workspaces.prepare_launch(workspace_id)
        request = self.workspaces.approve_launch(preview, user_confirmed=True)
        self.tasks.set_skill_enabled("workspace.launch", False)
        launcher = FakeLauncher()
        with self.assertRaises(PermissionDenied):
            self.workspaces.execute_launch_request(request, launcher)
        self.assertEqual(launcher.calls, [])
        self.assertEqual(self.store.get_task(request.task_id)["status"], "failed")

    def test_favorites_filter_and_custom_order_are_persisted(self) -> None:
        first_id, _ = self._app("Alpha favorite")
        second_id, _ = self._app("Beta favorite")
        first = self.workspaces.add_favorite("application", first_id)
        second = self.workspaces.add_favorite("application", second_id)
        self.assertEqual(len(self.workspaces.list_favorites(query="beta")), 1)
        self.workspaces.reorder_favorites([second, first])
        self.assertEqual(
            [int(row["favorite_id"]) for row in self.workspaces.list_favorites()], [second, first],
        )

    def test_workspace_directory_uses_explicit_grant_and_records_shell_request_boundary(self) -> None:
        directory = self.root / "approved-folder"
        directory.mkdir()
        directory_id = self.tasks.register_file_directory(
            str(directory), allow_search=False, allow_rename=False, allow_open_directory=True,
        )
        workspace_id = self.workspaces.create_workspace(
            "Directory", "", [("directory", directory_id)],
        )
        preview = self.workspaces.prepare_launch(workspace_id)
        request = self.workspaces.approve_launch(preview, user_confirmed=True)
        with patch.object(WorkspaceService, "_request_directory_open", lambda _self, _path: None):
            result = self.workspaces.execute_launch_request(
                request, FakeLauncher(), self.workspaces.cancel_event(request.run_id),
            )
        self.assertEqual(result["state"], "completed")
        item = self.store.workspace_run_items(request.run_id)[0]
        self.assertTrue(bool(item["request_submitted"]))
        self.assertIsNone(item["process_confirmed_running"])
        self.assertEqual(item["result_category"], "shell_request_submitted")
        child = self.store.get_task(str(item["child_task_id"]))
        self.assertEqual(child["status"], "completed")

    def test_favorite_is_not_authorization_and_directory_requires_open_grant(self) -> None:
        app_id, _ = self._app("Favorite App")
        favorite_id = self.workspaces.add_favorite("application", app_id)
        self.tasks.set_application_enabled(app_id, False)
        favorite = next(row for row in self.workspaces.list_favorites() if row["favorite_id"] == favorite_id)
        self.assertFalse(favorite["currently_authorized"])
        with self.assertRaises(ValueError):
            self.tasks.prepare_launch("app.launch", app_id)
        directory = self.root / "not-openable"
        directory.mkdir()
        directory_id = self.tasks.register_file_directory(
            str(directory), allow_search=True, allow_rename=False,
        )
        with self.assertRaises(PermissionDenied):
            self.workspaces.add_favorite("directory", directory_id)
        self.workspaces.set_favorite_enabled(favorite_id, False)
        self.assertFalse(bool(self.store.favorites()[0]["enabled"]))
        self.workspaces.delete_favorite(favorite_id)
        self.assertEqual(self.store.favorites(), [])

    def test_directory_open_revocation_blocks_shell_call(self) -> None:
        directory = self.root / "open-revoked"
        directory.mkdir()
        directory_id = self.tasks.register_file_directory(
            str(directory), allow_search=False, allow_rename=False, allow_open_directory=True,
        )
        preview = self.workspaces.prepare_directory_open(directory_id)
        request = self.workspaces.approve_directory_open(preview, user_confirmed=True)
        self.tasks.set_file_directory_grant(
            directory_id, "filesystem.open_directory", "filesystem.open_directory", False,
        )
        with patch.object(WorkspaceService, "_request_directory_open") as opener:
            with self.assertRaises(PermissionDenied):
                self.workspaces.execute_directory_open_request(request)
        opener.assert_not_called()
        self.assertEqual(self.store.get_task(request.task_id)["status"], "failed")

    def test_abandoned_workspace_run_becomes_unknown_without_retry(self) -> None:
        app_id, _ = self._app("Interrupted")
        workspace_id = self.workspaces.create_workspace("Interrupt", "", [("application", app_id)])
        preview = self.workspaces.prepare_launch(workspace_id)
        request = self.workspaces.approve_launch(preview, user_confirmed=True)
        self.tasks.permissions.claim_local_operation(request.authorization)
        self.store.update_workspace_run_item(request.run_id, 0, "running")
        self.assertEqual(self.store.recover_abandoned_tasks(AcquiredGuard()), 1)
        self.assertEqual(self.store.workspace_run(request.run_id)["state"], "partial_failure")
        item = self.store.workspace_run_items(request.run_id)[0]
        self.assertEqual(item["state"], "unknown")
        self.assertEqual(item["result_category"], "interrupted_state_unknown")

    def test_clipboard_transform_is_deterministic_and_never_persisted(self) -> None:
        original = "  hello World\r\n你好 \t"
        clipboard = FakeClipboard(original)
        snapshot = clipboard.read_snapshot()
        preview = self.clipboard_tasks.prepare_preview(
            snapshot, ("trim", "normalize_newlines", "uppercase"),
        )
        self.assertEqual(preview.transformed_text, "HELLO WORLD\n你好")
        self.assertNotIn(original, repr(preview))
        request = self.clipboard_tasks.approve_preview(preview, user_confirmed=True)
        result = self.clipboard_tasks.execute_request(request, clipboard)
        self.clipboard_tasks.finish_request(request.task_id, result)
        self.assertTrue(result.succeeded)
        self.assertEqual(clipboard.text, "HELLO WORLD\n你好")
        self.assertEqual(clipboard.writes, 1)
        self.assertEqual(self.store.get_task(request.task_id)["status"], "completed")
        database_bytes = self.database.read_bytes()
        self.assertNotIn(original.encode(), database_bytes)
        self.assertNotIn(b"HELLO WORLD", database_bytes)
        self.assertEqual(transform_text("AbC", ("lowercase",)), "abc")

    def test_clipboard_changed_after_preview_is_not_overwritten(self) -> None:
        clipboard = FakeClipboard("secret-original-marker")
        preview = self.clipboard_tasks.prepare_preview(clipboard.read_snapshot(), ("uppercase",))
        request = self.clipboard_tasks.approve_preview(preview, user_confirmed=True)
        clipboard.text = "changed-by-another-app-marker"
        result = self.clipboard_tasks.execute_request(request, clipboard)
        self.assertFalse(result.succeeded)
        self.assertEqual(result.category, "changed")
        self.assertEqual(clipboard.text, "changed-by-another-app-marker")
        self.clipboard_tasks.finish_request(request.task_id, result)
        self.assertEqual(self.store.get_task(request.task_id)["status"], "failed")
        database_bytes = self.database.read_bytes()
        self.assertNotIn(b"secret-original-marker", database_bytes)
        self.assertNotIn(b"changed-by-another-app-marker", database_bytes)

    def test_clipboard_confirmation_is_single_use(self) -> None:
        clipboard = FakeClipboard("one shot")
        preview = self.clipboard_tasks.prepare_preview(clipboard.read_snapshot(), ("uppercase",))
        request = self.clipboard_tasks.approve_preview(preview, user_confirmed=True)
        first = self.clipboard_tasks.execute_request(request, clipboard)
        self.assertTrue(first.succeeded)
        with self.assertRaises(PermissionDenied):
            self.clipboard_tasks.execute_request(request, clipboard)
        self.assertEqual(clipboard.writes, 1)

    def test_unexpected_clipboard_error_is_recorded_as_unknown(self) -> None:
        preview = self.clipboard_tasks.prepare_preview(make_snapshot("private"), ("uppercase",))
        request = self.clipboard_tasks.approve_preview(preview, user_confirmed=True)

        class UncertainBackend:
            def write_if_unchanged(self, _digest, _replacement):
                raise RuntimeError("native failure after mutation boundary")

            def read_snapshot(self):
                raise AssertionError("write task must not reread outside its guarded method")

        result = self.clipboard_tasks.execute_request(request, UncertainBackend())
        self.clipboard_tasks.finish_request(request.task_id, result)
        self.assertFalse(result.succeeded)
        self.assertEqual(result.category, "write_state_uncertain")
        task = self.store.get_task(request.task_id)
        self.assertEqual(json.loads(task["result_json"])["category"], "write_state_uncertain")
        self.assertNotIn(b"private", self.database.read_bytes())

    def test_clipboard_limit_empty_unsupported_busy_and_skill_revocation(self) -> None:
        with self.assertRaises(ClipboardOperationError) as too_large:
            make_snapshot("x" * (1_000_001))
        self.assertEqual(too_large.exception.category, "too_large")
        with self.assertRaises(ClipboardOperationError) as empty:
            self.clipboard_tasks.prepare_preview(make_snapshot(""), ("trim",))
        self.assertEqual(empty.exception.category, "empty_input")
        for category in ("unsupported_format", "busy"):
            clipboard = FakeClipboard()
            clipboard.failure = ClipboardOperationError(category, "safe test error")
            with self.assertRaises(ClipboardOperationError):
                clipboard.read_snapshot()
            task_id = self.clipboard_tasks.record_read_failure(category)
            self.assertEqual(self.store.get_task(task_id)["status"], "failed")

        clipboard = FakeClipboard("sensitive marker")
        preview = self.clipboard_tasks.prepare_preview(clipboard.read_snapshot(), ("uppercase",))
        request = self.clipboard_tasks.approve_preview(preview, user_confirmed=True)
        self.tasks.set_skill_enabled("clipboard.transform_text", False)
        with self.assertRaises(PermissionDenied):
            self.clipboard_tasks.execute_request(request, clipboard)
        self.assertEqual(clipboard.writes, 0)
        self.assertEqual(self.store.get_task(request.task_id)["status"], "failed")

    def test_clipboard_cancelled_preview_has_no_text_in_task_or_audit(self) -> None:
        marker = "clipboard-private-marker"
        preview = self.clipboard_tasks.prepare_preview(make_snapshot(marker), ("uppercase",))
        self.assertIsNone(self.clipboard_tasks.approve_preview(preview, user_confirmed=False))
        task = self.store.get_task(preview.task_id)
        self.assertEqual(task["status"], "cancelled")
        self.assertNotIn(marker.encode(), self.database.read_bytes())
        self.assertNotIn(marker.upper().encode(), self.database.read_bytes())

    def test_windows_clipboard_missing_hwnd_is_rejected_before_open_or_empty(self) -> None:
        kernel = SimulatedKernel32("preserve me")
        user = SimulatedUser32(kernel)
        clipboard = SimulatedWindowsClipboard(None, user, kernel)
        with self.assertRaises(ClipboardOperationError) as raised:
            clipboard.write_if_unchanged(make_snapshot("preserve me").digest, "replace me")
        self.assertEqual(raised.exception.category, "invalid_owner")
        self.assertEqual(user.open_calls, [])
        self.assertEqual(user.empty_calls, 0)
        self.assertEqual(kernel.text(), "preserve me")

    def test_windows_clipboard_invalid_hwnd_is_rejected_before_empty(self) -> None:
        kernel = SimulatedKernel32("preserve me")
        user = SimulatedUser32(kernel, is_window=False)
        clipboard = SimulatedWindowsClipboard(0x777, user, kernel)
        with self.assertRaises(ClipboardOperationError) as raised:
            clipboard.write_if_unchanged(make_snapshot("preserve me").digest, "replace me")
        self.assertEqual(raised.exception.category, "invalid_owner")
        self.assertEqual(user.empty_calls, 0)
        self.assertEqual(user.open_calls, [])
        self.assertEqual(kernel.text(), "preserve me")

    def test_windows_clipboard_rechecks_hwnd_at_empty_boundary(self) -> None:
        kernel = SimulatedKernel32("preserve me")
        user = SimulatedUser32(kernel, is_window_answers=[True, False])
        clipboard = SimulatedWindowsClipboard(0x1234, user, kernel)
        with self.assertRaises(ClipboardOperationError) as raised:
            clipboard.write_if_unchanged(make_snapshot("preserve me").digest, "replace me")
        self.assertEqual(raised.exception.category, "invalid_owner")
        self.assertEqual(len(user.is_window_calls), 2)
        self.assertEqual(user.empty_calls, 0)
        self.assertEqual(kernel.text(), "preserve me")
        self.assertEqual(user.closed, 1)

    def test_windows_clipboard_valid_hwnd_writes_confirmed_text(self) -> None:
        kernel = SimulatedKernel32("before")
        user = SimulatedUser32(kernel, is_window=True)
        clipboard = SimulatedWindowsClipboard(0x1234, user, kernel)
        clipboard.write_if_unchanged(make_snapshot("before").digest, "after")
        self.assertEqual(kernel.text(), "after")
        self.assertEqual(user.open_calls, [0x1234])
        self.assertEqual(user.empty_calls, 1)
        self.assertEqual(user.set_calls, 1)

    def test_windows_clipboard_failed_write_restores_original_text(self) -> None:
        kernel = SimulatedKernel32("original body")
        user = SimulatedUser32(kernel, set_clipboard_answers=[False, True])
        clipboard = SimulatedWindowsClipboard(0x1234, user, kernel)
        with self.assertRaises(ClipboardOperationError) as raised:
            clipboard.write_if_unchanged(make_snapshot("original body").digest, "replacement")
        self.assertEqual(raised.exception.category, "write_failed")
        self.assertEqual(kernel.text(), "original body")
        self.assertEqual(user.empty_calls, 1)
        self.assertEqual(user.set_calls, 2)

    def test_windows_clipboard_failed_restore_reports_unknown_state(self) -> None:
        kernel = SimulatedKernel32("original body")
        user = SimulatedUser32(kernel, set_clipboard_answers=[False, False])
        clipboard = SimulatedWindowsClipboard(0x1234, user, kernel)
        with self.assertRaises(ClipboardOperationError) as raised:
            clipboard.write_if_unchanged(make_snapshot("original body").digest, "replacement")
        self.assertEqual(raised.exception.category, "write_state_uncertain")
        self.assertIsNone(kernel.text())
        self.assertEqual(user.set_calls, 2)

    def test_closing_window_does_not_wait_for_clipboard_write_and_worker_audits(self) -> None:
        private_text = "close-window-private-marker"
        preview = self.clipboard_tasks.prepare_preview(make_snapshot(private_text), ("uppercase",))
        request = self.clipboard_tasks.approve_preview(preview, user_confirmed=True)
        backend = BlockingFakeClipboard(private_text)
        executor = ThreadPoolExecutor(max_workers=1)
        future = executor.submit(
            execute_clipboard_request_and_audit,
            self.database, 10, request, backend,
        )
        self.assertTrue(backend.entered_write.wait(timeout=2))

        window = AutomationCenterWindow.__new__(AutomationCenterWindow)
        window._closed = False
        window._active_kind = "clipboard_write"
        window._active_future = future
        window._active_meta = {"task_id": request.task_id}
        window._clipboard_preview = None
        window._poll_id = None
        window.window = FakeWindow()
        started = time.monotonic()
        window.close()
        elapsed = time.monotonic() - started
        self.assertLess(elapsed, 0.5)
        self.assertFalse(future.done())
        self.assertIsNone(window._active_future)
        self.assertTrue(window.window.destroyed)

        # Close the GUI-owned connection while the authorized worker is still
        # active. Its private connection must finish the audit after the window
        # and main store have detached.
        self.store.close()
        backend.release_write.set()
        result = future.result(timeout=5)
        executor.shutdown(wait=True)
        self.assertTrue(result.succeeded)
        self.store = LocalStore(self.database)
        self.assertEqual(self.store.get_task(request.task_id)["status"], "completed")
        audit = self.store.permission_audit(100)
        matching = [row for row in audit if row["task_id"] == request.task_id]
        self.assertTrue(any(row["action"] == "clipboard_result" for row in matching))
        database_bytes = self.database.read_bytes()
        self.assertNotIn(private_text.encode(), database_bytes)
        self.assertNotIn(private_text.upper().encode(), database_bytes)

    def test_gui_dispatches_work_off_thread_and_clipboard_is_manual_only(self) -> None:
        gui_path = Path(__file__).resolve().parents[1] / "src" / "super_brain" / "automation_gui.py"
        source = gui_path.read_text(encoding="utf-8")
        self.assertIn("self.executor.submit(function, *args)", source)
        self.assertIn("self.window.after(80, self._poll)", source)
        self.assertIn('text="主动读取并生成预览", command=self.read_clipboard', source)
        self.assertIn('self.clipboard_text.configure(state="disabled")', source)
        self.assertIn('self._active_future.cancel()', source)
        self.assertNotIn("AddClipboardFormatListener", source)
        self.assertNotIn("WM_CLIPBOARDUPDATE", source)

    def test_window_close_handlers_do_not_wait_for_futures(self) -> None:
        project_root = Path(__file__).resolve().parents[1]
        checks = (
            (project_root / "src" / "super_brain" / "app.py", "SuperBrainApp", "close"),
            (project_root / "src" / "super_brain" / "automation_gui.py", "AutomationCenterWindow", "close"),
            (project_root / "src" / "super_brain" / "file_gui.py", "FileWorkspaceWindow", "close_from_app"),
        )
        for path, class_name, method_name in checks:
            tree = ast.parse(path.read_text(encoding="utf-8"))
            cls = next(item for item in tree.body if isinstance(item, ast.ClassDef) and item.name == class_name)
            method = next(item for item in cls.body if isinstance(item, ast.FunctionDef) and item.name == method_name)
            result_calls = [
                node for node in ast.walk(method)
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr == "result"
            ]
            self.assertEqual(result_calls, [], f"blocking Future.result in {path.name}.{method_name}")

    def test_runtime_package_adds_no_dependency(self) -> None:
        project_path = Path(__file__).resolve().parents[1] / "pyproject.toml"
        project = project_path.read_text(encoding="utf-8")
        self.assertIn("dependencies = []", project)

    def test_v5_migration_preserves_monitor_permission_and_file_plan_history(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            database = root / "v5.sqlite3"
            folder = root / "authorized"
            folder.mkdir()
            executable = root / "Legacy App.exe"
            executable.write_bytes(b"legacy fixture")
            source = folder / "notes.txt"
            source.write_text("not read by rename preview", encoding="utf-8")
            old = V5FixtureStore(database)
            try:
                old_tasks = TaskService(old, 10)
                old.record_sample(Sample(
                    collected_at=datetime.now(timezone.utc), monotonic_seconds=1,
                    cpu_name="legacy cpu", cpu_percent=9, cpu_frequency_ghz=2.4,
                    memory_total_bytes=16 * 1024**3, memory_percent=25, power_state="plugged_in",
                ))
                case_id = old.create_health_case("legacy case", "legacy", evidence_source="fixture")
                old.add_health_note(case_id, "question", "still preserved")
                app_id = old_tasks.register_application(str(executable))
                path, identity = validate_authorized_directory(str(folder), for_write=True)
                now = datetime.now(timezone.utc).isoformat(timespec="seconds")
                with old.connection:
                    directory_cursor = old.connection.execute(
                        """INSERT INTO file_directories
                           (display_path, canonical_path, directory_identity_json, enabled,
                            created_at_utc, updated_at_utc) VALUES (?, ?, ?, 1, ?, ?)""",
                        (str(path), str(path), json.dumps(identity.as_dict(), sort_keys=True), now, now),
                    )
                    directory_id = int(directory_cursor.lastrowid)
                    for skill_id, permission in (
                        ("file.search", "filesystem.search"),
                        ("file.rename", "filesystem.rename"),
                    ):
                        old.connection.execute(
                            """INSERT INTO file_directory_grants
                               (directory_id, skill_id, permission, recursive, enabled,
                                created_at_utc, updated_at_utc) VALUES (?, ?, ?, 1, 1, ?, ?)""",
                            (directory_id, skill_id, permission, now, now),
                        )
                app_preview = old_tasks.prepare_launch("app.launch", app_id)
                app_request = old_tasks.approve_launch(
                    app_preview.task_id, user_confirmed=True,
                    acknowledged_device_state=app_preview.device_status.state,
                ).request
                file_preview = old_tasks.prepare_file_rename(
                    directory_id, [str(source)], RenameRule("prefix", "legacy-"),
                )
                file_request = old_tasks.approve_file_rename(file_preview.task_id, user_confirmed=True)
                self.assertIsNotNone(app_request)
                self.assertIsNotNone(file_request)
            finally:
                old.close()

            migrated = LocalStore(database)
            try:
                self.assertEqual(migrated.schema_version, 12)
                self.assertEqual(migrated.sample_count(), 1)
                self.assertEqual(migrated.latest_sample()["cpu_name"], "legacy cpu")
                self.assertEqual(migrated.health_notes(case_id)[0]["content"], "still preserved")
                self.assertEqual(migrated.get_task(app_preview.task_id)["status"], "pending")
                self.assertEqual(migrated.file_operation_plan(file_preview.task_id)["state"], "pending")
                self.assertEqual(migrated.file_operation_items(file_preview.task_id)[0]["state"], "pending")
                grant = migrated.file_directory_grant(directory_id, "file.rename", "filesystem.rename")
                self.assertIsNotNone(grant)
                self.assertEqual(migrated.connection.execute("PRAGMA foreign_key_check").fetchall(), [])
                self.assertIsNotNone(migrated.workspace_runs())
            finally:
                migrated.close()

    def test_v5_to_v6_migration_failure_rolls_back_schema_and_history(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            database = Path(temporary) / "v5.sqlite3"
            fixture = V5FixtureStore(database)
            fixture.record_sample(Sample(
                collected_at=datetime.now(timezone.utc), monotonic_seconds=1,
                cpu_name="rollback cpu", cpu_percent=2, cpu_frequency_ghz=2,
                memory_total_bytes=1024, memory_percent=4, power_state="unknown",
            ))
            fixture.close()
            with self.assertRaisesRegex(sqlite3.OperationalError, "injected v6"):
                FailingV6Store(database)
            with closing(sqlite3.connect(database)) as raw:
                self.assertEqual(raw.execute("PRAGMA user_version").fetchone()[0], 5)
                self.assertEqual(raw.execute("SELECT cpu_name FROM samples").fetchone()[0], "rollback cpu")
                grant_sql = raw.execute(
                    "SELECT sql FROM sqlite_master WHERE type='table' AND name='file_directory_grants'"
                ).fetchone()[0]
                self.assertIn("filesystem.rename", grant_sql)
                self.assertNotIn("filesystem.open_directory", grant_sql)
                self.assertIsNone(raw.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='workspaces'"
                ).fetchone())


if __name__ == "__main__":
    unittest.main()
