"""FILE-CORE01 adapter tests over temporary SQLite and synthetic directories only."""

from dataclasses import replace
import os
from pathlib import Path
import sqlite3
import shutil
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

APP_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = APP_ROOT.parents[1]
V1_SOURCE = REPOSITORY_ROOT / "src"
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))
if str(V1_SOURCE) not in sys.path:
    sys.path.insert(0, str(V1_SOURCE))

from super_brain.coordination import SchedulingWait  # noqa: E402
from super_brain.file_operations import FileSearchOptions, search_directory  # noqa: E402
from super_brain.tasking import execute_file_search_and_audit  # noqa: E402
from domain.file_search import FileSearchAdapter  # noqa: E402
from workspace_core_bridge import create_isolated_bridge  # noqa: E402


class FileSearchAdapterTests(unittest.TestCase):
    def setUp(self):
        self.core = create_isolated_bridge(REPOSITORY_ROOT, include_file_fixture=True)
        self.adapter = FileSearchAdapter(
            self.core.tasks,
            self.core.tasks.store,
            isolated_root=self.core.isolated_root,
            database_path=self.core.isolated_database_path,
        )
        self.adapter.select_directory(self._record_for("recursive-search").selection_index)

    def tearDown(self):
        self.adapter.close()
        self.core.close()

    @property
    def store(self):
        return self.core.tasks.store

    def _records(self):
        return self.adapter._directories

    def _record_for(self, dirname):
        return next(item for item in self._records() if Path(item.canonical_path).name == dirname)

    def _task_count(self):
        return int(self.store.connection.execute("SELECT count(*) FROM tasks").fetchone()[0])

    def _audit_rows(self, task_id):
        return self.store.connection.execute(
            "SELECT skill_id, permission, action, decision FROM permission_audit WHERE task_id = ?",
            (task_id,),
        ).fetchall()

    def _wait(self, timeout=5.0):
        deadline = time.monotonic() + timeout
        while self.adapter.busy and time.monotonic() < deadline:
            self.adapter.poll()
            time.sleep(0.005)
        self.adapter.poll()
        self.assertFalse(self.adapter.busy, "worker did not return within the bounded test interval")

    def _search(self, keyword="", extensions=""):
        self.adapter.update_keyword(keyword)
        self.adapter.update_extension_filter(extensions)
        self.assertTrue(self.adapter.start_search())
        task_id = self.adapter._context["task_id"]
        self._wait()
        return task_id

    def test_directory_refresh_and_editing_search_conditions_do_not_create_tasks(self):
        initial_tasks = self._task_count()
        initial_changes = self.store.connection.total_changes
        self.assertEqual(len(self.adapter.directories), 5)
        self.assertTrue(self.adapter.refresh_directories())
        self.adapter.update_keyword("报告")
        self.adapter.update_extension_filter(".txt,.md")
        self.assertEqual(self._task_count(), initial_tasks)
        self.assertEqual(self.store.connection.total_changes, initial_changes)
        for record in self.adapter.directories:
            self.assertEqual(
                set(record),
                {"selection_index", "label", "authorization_status", "search_enabled", "recursive",
                 "scope_label", "rename_preview_enabled"},
            )
            self.assertNotIn("path", record)
            self.assertNotIn("directory_id", record)
        recursive = self._record_for("recursive-search")
        rename_grant = self.store.file_directory_grant(
            recursive.directory_id, "file.rename", "filesystem.rename",
        )
        self.assertFalse(bool(rename_grant["enabled"]))

    def test_real_v1_prepare_claim_finish_search_filters_and_keeps_fixture_metadata_unchanged(self):
        root = Path(self._record_for("recursive-search").canonical_path)
        files = [path for path in root.rglob("*") if path.is_file()]
        before = {path.relative_to(root).as_posix(): (path.stat().st_size, path.stat().st_mtime_ns) for path in files}

        task_id = self._search("报告", ".txt")

        self.assertEqual(self.adapter.lifecycle, "completed")
        self.assertEqual([item["name"] for item in self.adapter.results], ["合成报告-00.txt", "深层报告-02.txt"])
        self.assertEqual(self.adapter.total_matches, 2)
        self.assertTrue(all(not Path(item["relative_path"]).is_absolute() for item in self.adapter.results))
        self.assertTrue(all(str(self.core.isolated_root) not in repr(item) for item in self.adapter.results))
        self.assertTrue(all(task_id not in repr(item) for item in self.adapter.results))
        audits = [tuple(row) for row in self._audit_rows(task_id)]
        self.assertIn(("file.search", "filesystem.search", "user_search_request", "approved"), audits)
        self.assertIn(("file.search", "filesystem.search", "execution_gate", "approved"), audits)
        task = self.store.get_task(task_id)
        self.assertEqual(task["status"], "completed")
        after = {path.relative_to(root).as_posix(): (path.stat().st_size, path.stat().st_mtime_ns) for path in files}
        self.assertEqual(after, before, "search must not modify any synthetic target file")

    def test_nonrecursive_grant_does_not_return_child_items(self):
        record = self._record_for("flat-search")
        self.adapter.select_directory(record.selection_index)
        self._search("", ".txt")
        names = [item["name"] for item in self.adapter.results]
        self.assertEqual(names, ["当前层报告.txt"])
        self.assertEqual(self.adapter.total_matches, 1)
        self.assertEqual(record.to_dict()["scope_label"], "仅当前目录")

    def test_empty_results_are_not_reported_as_global_absence(self):
        self._search("肯定不存在的合成关键字", "")
        self.assertEqual(self.adapter.lifecycle, "completed")
        self.assertEqual(self.adapter.results, ())
        self.assertEqual(self.adapter.total_matches, 0)
        self.assertIn("此授权目录范围内没有匹配项", self.adapter.status)
        self.assertNotIn("全盘", self.adapter.status)

    def test_paging_researches_and_creates_a_new_v1_task(self):
        first_task = self._search("", ".txt")
        self.assertEqual(self.adapter.total_matches, 27)
        self.assertEqual(len(self.adapter.results), 20)
        self.assertTrue(self.adapter.can_next_page)
        tasks_before = self._task_count()
        self.assertTrue(self.adapter.next_page())
        second_task = self.adapter._context["task_id"]
        self._wait()
        self.assertEqual(self.adapter.page, 2)
        self.assertEqual(len(self.adapter.results), 7)
        self.assertNotEqual(first_task, second_task)
        self.assertEqual(self._task_count(), tasks_before + 1)

    def test_disabled_and_revoked_directories_are_rejected_without_search_task(self):
        initial_tasks = self._task_count()
        for dirname in ("disabled-search", "revoked-search"):
            with self.subTest(dirname=dirname):
                record = self._record_for(dirname)
                self.assertTrue(self.adapter.select_directory(record.selection_index))
                self.assertFalse(record.to_dict()["search_enabled"])
                self.assertFalse(self.adapter.start_search())
                self.assertEqual(self._task_count(), initial_tasks)

    def test_directory_replacement_is_detected_before_request_preparation(self):
        record = self._record_for("flat-search")
        original = Path(record.canonical_path)
        retired = original.with_name("flat-search-retired")
        original.rename(retired)
        original.mkdir()
        try:
            self.adapter.refresh_directories()
            refreshed = self._record_for("flat-search")
            self.assertFalse(refreshed.to_dict()["search_enabled"])
            before = self._task_count()
            self.adapter.select_directory(refreshed.selection_index)
            self.assertFalse(self.adapter.start_search())
            self.assertEqual(self._task_count(), before)
        finally:
            shutil.rmtree(original, ignore_errors=True)
            retired.rename(original)

    def test_revoke_between_prepare_and_v1_claim_fails_without_results(self):
        started = threading.Event()
        release = threading.Event()

        def gated_worker(database_path, interval, request, cancel_event):
            started.set()
            if not release.wait(5):
                raise TimeoutError("synthetic revoke gate timed out")
            return execute_file_search_and_audit(database_path, interval, request, cancel_event)

        self.adapter.close()
        self.adapter = FileSearchAdapter(
            self.core.tasks, self.store, isolated_root=self.core.isolated_root,
            database_path=self.core.isolated_database_path, worker_fn=gated_worker,
        )
        record = self._record_for("recursive-search")
        self.adapter.select_directory(record.selection_index)
        self.assertTrue(self.adapter.start_search())
        task_id = self.adapter._context["task_id"]
        self.assertTrue(started.wait(2))
        self.core.tasks.set_file_directory_grant(
            record.directory_id, "file.search", "filesystem.search", False,
        )
        release.set()
        self._wait()
        self.assertEqual(self.store.get_task(task_id)["status"], "failed")
        self.assertIn("file_execution_gate_rejected", [str(row["event_name"]) for row in self.store.task_events(task_id)])
        audits = [tuple(row) for row in self._audit_rows(task_id)]
        self.assertIn(("file.search", "filesystem.search", "execution_gate", "denied"), audits)
        self.assertEqual(self.adapter.results, ())
        self.assertEqual(self.adapter.lifecycle, "failed")
        self.assertIn("二次授权", self.adapter.status)

    def test_duplicate_start_cannot_replace_an_uncollected_worker(self):
        initial_tasks = self._task_count()
        self.assertTrue(self.adapter.start_search())
        self.assertFalse(self.adapter.start_search())
        self.assertEqual(self._task_count(), initial_tasks + 1)
        self._wait()

    def test_leaving_page_invalidates_and_drops_the_previous_generation(self):
        started = threading.Event()
        release = threading.Event()

        def gated_worker(database_path, interval, request, cancel_event):
            started.set()
            if not release.wait(5):
                raise TimeoutError("synthetic leave-page gate timed out")
            return execute_file_search_and_audit(database_path, interval, request, cancel_event)

        self.adapter.close()
        self.adapter = FileSearchAdapter(
            self.core.tasks, self.store, isolated_root=self.core.isolated_root,
            database_path=self.core.isolated_database_path, worker_fn=gated_worker,
        )
        self.adapter.select_directory(self._record_for("recursive-search").selection_index)
        self.assertTrue(self.adapter.start_search())
        self.assertTrue(started.wait(2))
        self.adapter.leave_page()
        self.assertEqual(self.adapter.lifecycle, "cancelling")
        release.set()
        self._wait()
        self.assertEqual(self.adapter.results, ())
        self.assertIn("上一代结果已丢弃", self.adapter.status)

    def test_scheduling_wait_stays_pending_and_does_not_auto_retry(self):
        self.adapter.close()
        self.adapter = FileSearchAdapter(
            self.core.tasks, self.store, isolated_root=self.core.isolated_root,
            database_path=self.core.isolated_database_path,
            worker_fn=lambda *_args: (_ for _ in ()).throw(SchedulingWait("synthetic wait detail")),
        )
        initial_tasks = self._task_count()
        self.assertTrue(self.adapter.start_search())
        task_id = self.adapter._context["task_id"]
        self._wait()
        self.assertEqual(self.store.get_task(task_id)["status"], "pending")
        self.assertEqual(self.adapter.lifecycle, "pending")
        self.assertFalse(self.adapter.can_search)
        self.assertFalse(self.adapter.start_search())
        self.assertEqual(self._task_count(), initial_tasks + 1)
        self.assertNotIn("synthetic wait detail", self.adapter.status)
        self.assertNotIn(task_id, self.adapter.status)

    def test_cancel_waits_for_v1_cancelled_terminal_state(self):
        started = threading.Event()
        release = threading.Event()

        def gated_worker(database_path, interval, request, cancel_event):
            started.set()
            if not release.wait(5):
                raise TimeoutError("synthetic cancel gate timed out")
            return execute_file_search_and_audit(database_path, interval, request, cancel_event)

        self.adapter.close()
        self.adapter = FileSearchAdapter(
            self.core.tasks, self.store, isolated_root=self.core.isolated_root,
            database_path=self.core.isolated_database_path, worker_fn=gated_worker,
        )
        self.assertTrue(self.adapter.start_search())
        task_id = self.adapter._context["task_id"]
        self.assertTrue(started.wait(2))
        self.assertTrue(self.adapter.cancel())
        self.assertEqual(self.adapter.lifecycle, "cancelling")
        self.assertNotIn("已取消并由 V1", self.adapter.status)
        release.set()
        self._wait()
        self.assertEqual(self.store.get_task(task_id)["status"], "cancelled")
        self.assertIn("file_search_cancelled", [str(row["event_name"]) for row in self.store.task_events(task_id)])
        self.assertEqual(self.adapter.lifecycle, "cancelled")
        self.assertIn("已取消并由 V1", self.adapter.status)

    def test_v1_worker_failure_is_not_reported_as_empty_success_or_raw_error(self):
        def broken_search(*_args, **_kwargs):
            raise RuntimeError("synthetic failure with private path C:/never/expose/this")

        with patch("super_brain.tasking.search_directory", broken_search):
            self.assertTrue(self.adapter.start_search())
            task_id = self.adapter._context["task_id"]
            self._wait()
        self.assertEqual(self.store.get_task(task_id)["status"], "failed")
        self.assertIn("file_search_failed", [str(row["event_name"]) for row in self.store.task_events(task_id)])
        self.assertEqual(self.adapter.results, ())
        self.assertNotEqual(self.adapter.lifecycle, "completed")
        self.assertIn("搜索未完成", self.adapter.status)
        self.assertNotIn("never/expose/this", self.adapter.status)

    def test_execution_audit_mismatch_prevents_success_results(self):
        def mismatched_worker(database_path, interval, request, cancel_event):
            report = execute_file_search_and_audit(database_path, interval, request, cancel_event)
            connection = sqlite3.connect(database_path)
            try:
                connection.execute(
                    "UPDATE permission_audit SET permission = ? WHERE task_id = ? AND action = ?",
                    ("filesystem.open_directory", request.authorization.task_id, "execution_gate"),
                )
                connection.commit()
            finally:
                connection.close()
            return report

        self.adapter.close()
        self.adapter = FileSearchAdapter(
            self.core.tasks, self.store, isolated_root=self.core.isolated_root,
            database_path=self.core.isolated_database_path, worker_fn=mismatched_worker,
        )
        self.adapter.select_directory(self._record_for("recursive-search").selection_index)
        self.assertTrue(self.adapter.start_search())
        task_id = self.adapter._context["task_id"]
        self._wait()
        self.assertEqual(self.store.get_task(task_id)["status"], "completed")
        self.assertEqual(self.adapter.lifecycle, "unknown")
        self.assertEqual(self.adapter.results, ())
        self.assertIn("审计", self.adapter.status)

    def test_symlink_entry_is_never_returned(self):
        record = self._record_for("recursive-search")
        root = Path(record.canonical_path)
        target = root / "合成报告-00.txt"
        link = root / "synthetic-link.txt"
        try:
            link.symlink_to(target)
        except (OSError, NotImplementedError) as exc:
            self.skipTest("Windows policy does not allow creating a synthetic symlink here: " + type(exc).__name__)
        try:
            self._search("synthetic-link", ".txt")
            self.assertEqual(self.adapter.results, ())
            self.assertGreaterEqual(self.adapter.skipped_links, 1)
        finally:
            link.unlink(missing_ok=True)

    def test_truncated_scan_and_partial_errors_are_reported_as_counts(self):
        original = search_directory

        def limited(*args, **kwargs):
            kwargs["max_results"] = 2
            return original(*args, **kwargs)

        with patch("super_brain.tasking.search_directory", limited):
            self._search("", ".txt")
        self.assertTrue(self.adapter.truncated)
        self.assertEqual(len(self.adapter.results), 2)
        self.assertIn("资源上限", self.adapter.status)

        def partial(*args, **kwargs):
            return replace(
                original(*args, **kwargs), hits=(), total_matches=0,
                errors=("SYNTHETIC ABSOLUTE PATH MUST NOT ESCAPE",),
            )

        with patch("super_brain.tasking.search_directory", partial):
            self._search("报告", ".txt")
        self.assertEqual(self.adapter.error_count, 1)
        self.assertIn("1 项读取受限", self.adapter.status)
        self.assertIn("扫描受限", self.adapter.status)
        self.assertNotIn("没有匹配项", self.adapter.status)
        self.assertNotIn("SYNTHETIC ABSOLUTE PATH MUST NOT ESCAPE", self.adapter.status)

    def test_close_joins_worker_before_temporary_resources_are_removed(self):
        started = threading.Event()
        release = threading.Event()
        root = Path(self.core.isolated_root)

        def gated_worker(database_path, interval, request, cancel_event):
            started.set()
            if not release.wait(5):
                raise TimeoutError("synthetic close gate timed out")
            return execute_file_search_and_audit(database_path, interval, request, cancel_event)

        self.adapter.close()
        self.adapter = FileSearchAdapter(
            self.core.tasks, self.store, isolated_root=root,
            database_path=self.core.isolated_database_path, worker_fn=gated_worker,
        )
        self.core.register_resource_closer(self.adapter.close)
        self.assertTrue(self.adapter.start_search())
        self.assertTrue(started.wait(2))
        before_release = []

        def release_after_close_has_waited():
            time.sleep(0.05)
            before_release.append(root.exists() and Path(self.core.isolated_database_path).exists())
            release.set()

        releaser = threading.Thread(target=release_after_close_has_waited, daemon=True)
        releaser.start()
        self.core.close()
        releaser.join(2)
        self.assertEqual(before_release, [True], "resources must remain until the worker is released")
        self.assertFalse(root.exists(), "temporary root may only be removed after worker join")
        self.assertTrue(self.adapter._closed)


if __name__ == "__main__":
    unittest.main()
