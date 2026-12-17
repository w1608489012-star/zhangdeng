from __future__ import annotations

import ast
import json
import shutil
import sqlite3
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

from super_brain.automation import WorkspaceService
from super_brain.permissions import PermissionDenied
from super_brain.storage import LocalStore, SCHEMA_VERSION
from super_brain.tasking import TaskService
from super_brain.window_service import WindowSwitchService
from super_brain.windowing import (
    WindowIdentity,
    WindowInfo,
    WindowListing,
    WindowSwitchResult,
    WindowsWindowBackend,
    filter_and_sort_windows,
    identity_token,
    match_workspace_windows,
    sanitize_window_title,
    same_window_identity,
)


ROOT = Path(__file__).resolve().parents[1]


def identity(
    hwnd: int = 100, process_id: int = 200, *,
    path: str = r"C:\Apps\Editor.exe", title_class: str = "EditorWindow",
    created: int = 9000,
) -> WindowIdentity:
    return WindowIdentity(hwnd, process_id, process_id + 1, created, path, title_class)


def info(
    hwnd: int = 100, process_id: int = 200, *,
    app: str = "Editor.exe", title: str = "Project", minimized: bool = False,
    operable: bool = True, path: str = r"C:\Apps\Editor.exe",
) -> WindowInfo:
    return WindowInfo(identity(hwnd, process_id, path=path), app, title, minimized, operable,
                      "可尝试切换" if operable else "窗口当前不可操作")


class FakeBackend:
    def __init__(self, windows=(), result=None) -> None:
        self.listing = WindowListing(tuple(windows))
        self.result = result or WindowSwitchResult(
            True, "foreground_confirmed", foreground_confirmed=True,
        )
        self.enumerations = 0
        self.activations: list[WindowIdentity] = []
        self.lock = threading.Lock()

    def enumerate_windows(self) -> WindowListing:
        with self.lock:
            self.enumerations += 1
        return self.listing

    def activate_window(self, target: WindowIdentity) -> WindowSwitchResult:
        with self.lock:
            self.activations.append(target)
            return self.result


class WindowingPureTests(unittest.TestCase):
    def test_enumeration_filter_sort_and_same_application_instances(self) -> None:
        first = info(101, 201, title="Editor - Notes")
        second = info(102, 202, title="Editor - Code")
        browser = info(103, 203, app="Browser.exe", title="Research tab")
        filtered = filter_and_sort_windows([browser, first, second], "editor")
        self.assertEqual([row.title for row in filtered], ["Editor - Code", "Editor - Notes"])
        self.assertEqual(len({row.identity.hwnd for row in filtered}), 2)
        self.assertEqual({row.identity.process_id for row in filtered}, {201, 202})

    def test_recycled_or_changed_window_identity_is_not_the_same_target(self) -> None:
        expected = identity()
        self.assertTrue(same_window_identity(expected, identity()))
        self.assertFalse(same_window_identity(expected, identity(process_id=999)))
        self.assertFalse(same_window_identity(expected, identity(created=9001)))
        self.assertFalse(same_window_identity(expected, identity(title_class="DifferentClass")))
        self.assertFalse(same_window_identity(expected, identity(path=r"C:\Other\Editor.exe")))

    def test_identity_token_binds_full_window_and_process_identity(self) -> None:
        token = identity_token(identity())
        self.assertEqual(len(token), 64)
        self.assertNotEqual(token, identity_token(identity(hwnd=101)))

    def test_live_title_is_bounded_and_safe_for_gui_rendering(self) -> None:
        self.assertEqual(sanitize_window_title("private\u0000title\ud800"), "private title\ufffd")
        self.assertEqual(len(sanitize_window_title("x" * 900)), 512)

    def test_workspace_matches_only_full_executable_path_and_degrades_to_unknown(self) -> None:
        workspace = {"workspace_id": "w1", "name": "Python", "items": [{
            "target_type": "application", "display_name": "Editor",
            "target_path": r"C:\Apps\Editor.exe",
        }]}
        exact = match_workspace_windows([workspace], WindowListing((info(),)))
        self.assertEqual(exact[0].status, "present")
        self.assertEqual(len(exact[0].windows), 1)
        mismatch = match_workspace_windows(
            [workspace], WindowListing((info(path=r"C:\Other\Editor.exe"),)),
        )
        self.assertEqual(mismatch[0].status, "not_found")
        incomplete = match_workspace_windows(
            [workspace], WindowListing((), enumeration_ok=False, skipped_unidentified=1),
        )
        self.assertEqual(incomplete[0].status, "unknown")
        malformed = match_workspace_windows([{
            "workspace_id": "broken", "name": "Broken", "items": "not-a-list",
        }], WindowListing(()))
        self.assertEqual(malformed[0].status, "unknown")

    def test_native_backend_explicitly_reports_windows_only_on_non_windows(self) -> None:
        import sys
        if sys.platform == "win32":
            self.skipTest("Windows API behavior is covered by the deferred Windows 11 SOP")
        listing = WindowsWindowBackend().enumerate_windows()
        self.assertFalse(listing.enumeration_ok)
        self.assertEqual(listing.windows, ())
        self.assertIn("Windows", listing.reason)


class WindowServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.database = Path(self.temporary.name) / "super-brain.sqlite3"
        self.store = LocalStore(self.database)
        self.tasks = TaskService(self.store, sample_interval_seconds=10)
        self.backend = FakeBackend()
        self.service = WindowSwitchService(self.tasks, self.backend)
        self.target = identity()

    def tearDown(self) -> None:
        self.store.close()
        self.temporary.cleanup()

    def test_switch_is_one_shot_audited_and_does_not_store_caption_or_path(self) -> None:
        private_title = "Private browser title - confidential page"
        target = identity(path=r"C:\Users\Owner\Browser.exe")
        self.backend.result = WindowSwitchResult(
            True, "foreground_confirmed", foreground_confirmed=True,
            detail=private_title,
        )
        request = self.service.prepare_switch(target, user_confirmed=True)
        result = self.service.execute_switch(request)
        self.assertTrue(result.foreground_confirmed)
        task = self.store.get_task(request.authorization.task_id)
        self.assertEqual(task["status"], "completed")
        serialized = json.dumps({
            "task": dict(task),
            "events": [dict(row) for row in self.store.task_events(task["task_id"])],
            "audit": [dict(row) for row in self.store.permission_audit(50)],
        }, ensure_ascii=False)
        self.assertNotIn(private_title, serialized)
        self.assertNotIn(target.executable_path, serialized)
        self.assertIn("window:", task["target_path"])
        self.assertEqual(len(self.backend.activations), 1)

    def test_same_request_replay_is_rejected_without_second_activation(self) -> None:
        request = self.service.prepare_switch(self.target, user_confirmed=True)
        self.service.execute_switch(request)
        with self.assertRaises(PermissionDenied):
            self.service.execute_switch(request)
        self.assertEqual(len(self.backend.activations), 1)
        self.assertEqual(self.store.get_task(request.authorization.task_id)["status"], "completed")

    def test_concurrent_replay_of_same_confirmation_calls_backend_once(self) -> None:
        request = self.service.prepare_switch(self.target, user_confirmed=True)

        class BlockingBackend(FakeBackend):
            def __init__(self) -> None:
                super().__init__()
                self.entered = threading.Event()
                self.release = threading.Event()

            def activate_window(self, target: WindowIdentity) -> WindowSwitchResult:
                with self.lock:
                    self.activations.append(target)
                self.entered.set()
                if not self.release.wait(3):
                    raise TimeoutError("test window action was not released")
                return self.result

        blocking = BlockingBackend()
        first_service = WindowSwitchService(self.tasks, blocking)
        with ThreadPoolExecutor(max_workers=2) as executor:
            first = executor.submit(first_service.execute_switch, request)
            self.assertTrue(blocking.entered.wait(3), "first native action did not start")
            try:
                with self.assertRaises(PermissionDenied):
                    self.service.execute_switch(request)
            finally:
                blocking.release.set()
            self.assertTrue(first.result(timeout=3).succeeded)
        self.assertEqual(len(blocking.activations), 1)

    def test_skill_disabled_after_confirmation_blocks_native_activation(self) -> None:
        request = self.service.prepare_switch(self.target, user_confirmed=True)
        self.tasks.set_skill_enabled("desktop.window.switch", False)
        with self.assertRaises(PermissionDenied):
            self.service.execute_switch(request)
        self.assertEqual(self.backend.activations, [])
        self.assertEqual(self.store.get_task(request.authorization.task_id)["status"], "failed")

    def test_windows_foreground_denial_is_recorded_without_bypass(self) -> None:
        self.backend.result = WindowSwitchResult(
            False, "foreground_activation_denied", detail="native denial",
        )
        request = self.service.prepare_switch(self.target, user_confirmed=True)
        result = self.service.execute_switch(request)
        task = self.store.get_task(request.authorization.task_id)
        self.assertEqual(result.category, "foreground_activation_denied")
        self.assertEqual(task["status"], "failed")
        self.assertEqual(json.loads(task["result_json"])["category"], "foreground_activation_denied")
        self.assertEqual(len(self.backend.activations), 1)

    def test_minimized_restore_and_stale_identity_results_are_distinct(self) -> None:
        self.backend.result = WindowSwitchResult(
            True, "foreground_confirmed", restored=True, foreground_confirmed=True,
        )
        request = self.service.prepare_switch(self.target, user_confirmed=True)
        result = self.service.execute_switch(request)
        self.assertTrue(result.restored)
        self.assertIn("已确认", _ui_result("foreground_confirmed", True, True))

        stale_backend = FakeBackend(result=WindowSwitchResult(False, "stale_window_identity"))
        local_service = WindowSwitchService(self.tasks, stale_backend)
        stale_request = local_service.prepare_switch(identity(hwnd=500), user_confirmed=True)
        stale_result = local_service.execute_switch(stale_request)
        self.assertEqual(stale_result.category, "stale_window_identity")
        self.assertEqual(self.store.get_task(stale_request.authorization.task_id)["status"], "failed")

    def test_cancel_before_claim_cancels_and_never_calls_backend(self) -> None:
        request = self.service.prepare_switch(self.target, user_confirmed=True)
        cancel = threading.Event()
        cancel.set()
        with self.assertRaisesRegex(PermissionDenied, "执行领取前已取消"):
            self.service.execute_switch(request, cancel)
        self.assertEqual(self.backend.activations, [])
        self.assertEqual(self.store.get_task(request.authorization.task_id)["status"], "cancelled")
        self.assertTrue(any(
            row["action"] == "window_switch_cancel" for row in self.store.permission_audit(20)
        ))

    def test_duplicate_same_window_is_rejected_across_service_instances(self) -> None:
        barrier = threading.Barrier(2)

        def submit() -> str:
            local = LocalStore(self.database)
            try:
                tasks = TaskService(local, sample_interval_seconds=10)
                service = WindowSwitchService(tasks, FakeBackend())
                barrier.wait(timeout=5)
                try:
                    request = service.prepare_switch(self.target, user_confirmed=True)
                    return request.authorization.task_id
                except ValueError as exc:
                    self.assertIn("已有待执行", str(exc))
                    return "duplicate-rejected"
            finally:
                local.close()

        with ThreadPoolExecutor(max_workers=2) as executor:
            outcomes = list(executor.map(lambda _n: submit(), range(2)))
        self.assertEqual(sum(item != "duplicate-rejected" for item in outcomes), 1)
        self.assertEqual(outcomes.count("duplicate-rejected"), 1)
        self.assertEqual(
            self.store.connection.execute(
                "SELECT COUNT(*) FROM tasks WHERE skill_id='desktop.window.switch'"
            ).fetchone()[0],
            1,
        )

    def test_workspace_service_links_real_registered_target_without_launching(self) -> None:
        executable = Path(self.temporary.name) / "Registered Editor.exe"
        executable.write_bytes(b"test fixture")
        target_id = self.tasks.applications.register(executable)
        workspace_service = WorkspaceService(self.tasks)
        workspace_service.create_workspace("Editor", "test", [("application", target_id)])
        exact = WindowInfo(
            WindowIdentity(300, 400, 401, 8000, str(executable), "EditorClass"),
            executable.name, "Open document title", False, True, "可尝试切换",
        )
        self.backend.listing = WindowListing((exact,))
        statuses = self.service.workspace_window_statuses(self.service.enumerate_windows())
        self.assertEqual(statuses[0].status, "present")
        self.assertEqual(statuses[0].windows[0].identity.hwnd, 300)
        self.assertEqual(self.backend.activations, [])

    def test_windows_only_service_never_fabricates_a_success(self) -> None:
        import sys
        if sys.platform == "win32":
            self.skipTest("Windows native API behavior is deferred to final real-device testing")
        service = WindowSwitchService(self.tasks, WindowsWindowBackend())
        listing = service.enumerate_windows()
        self.assertFalse(listing.enumeration_ok)
        self.assertEqual(listing.windows, ())


class WindowCompatibilityAndBoundaryTests(unittest.TestCase):
    def test_v8_database_migrates_to_v10_and_registers_new_skill(self) -> None:
        fixture = ROOT / "tests" / "fixtures" / "sb004b-schema-v8.sqlite3"
        with tempfile.TemporaryDirectory() as temporary:
            database = Path(temporary) / "copied-v8.sqlite3"
            shutil.copy2(fixture, database)
            with closing(sqlite3.connect(database)) as connection:
                before_samples = int(connection.execute("SELECT COUNT(*) FROM samples").fetchone()[0])
            store = LocalStore(database)
            try:
                self.assertEqual(store.schema_version, 12)
                self.assertEqual(SCHEMA_VERSION, 12)
                self.assertEqual(store.sample_count(), before_samples)
                tasks = TaskService(store, sample_interval_seconds=10)
                skill = tasks.skills.get("desktop.window.switch")
                self.assertTrue(skill.enabled)
                self.assertEqual(skill.manifest.permissions, ("desktop.window.activate",))
                self.assertEqual(store.schema_version, 12)
            finally:
                store.close()

    def test_runtime_and_gui_boundaries_have_no_network_or_process_control(self) -> None:
        source_files = (
            ROOT / "src" / "super_brain" / "windowing.py",
            ROOT / "src" / "super_brain" / "window_service.py",
            ROOT / "src" / "super_brain" / "window_gui.py",
        )
        source = "\n".join(path.read_text(encoding="utf-8") for path in source_files)
        tree = ast.parse(source)
        imports = {
            alias.name.split(".")[0]
            for node in ast.walk(tree)
            if isinstance(node, (ast.Import, ast.ImportFrom))
            for alias in node.names
        }
        self.assertNotIn("subprocess", imports)
        self.assertNotIn("socket", imports)
        self.assertNotIn("requests", imports)
        for forbidden in ("TerminateProcess", "PROCESS_TERMINATE", "shell=True", "urlopen("):
            self.assertNotIn(forbidden, source)
        self.assertIn("PROCESS_QUERY_LIMITED_INFORMATION", source)
        self.assertNotIn("PROCESS_TERMINATE", source)

    def test_gui_is_on_demand_nonblocking_and_closes_without_waiting(self) -> None:
        source = (ROOT / "src" / "super_brain" / "window_gui.py").read_text(encoding="utf-8")
        self.assertIn("self.executor.submit(self.service.enumerate_windows)", source)
        self.assertIn("if not self._enumeration_future.done()", source)
        self.assertIn("if not self._switch_future.done()", source)
        self.assertIn("self._cancel_if_waiting.set()", source)
        self.assertNotIn("join(", source)
        self.assertNotIn("sleep(", source)
        self.assertNotIn("after(15000", source)
        self.assertIn("def close_from_app", source)


def _ui_result(category: str, restored: bool, foreground_confirmed: bool) -> str:
    from super_brain.window_gui import _result_message
    return _result_message(category, restored, foreground_confirmed)


if __name__ == "__main__":
    unittest.main()
