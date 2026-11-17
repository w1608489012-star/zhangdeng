"""FILE-HISTORY01 adapter tests over synthetic files and isolated SQLite only."""

from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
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

from domain.file_search import FileSearchAdapter  # noqa: E402
from domain.file_rename_preview import FileRenamePreviewAdapter  # noqa: E402
from domain.file_task_history import FileTaskHistoryAdapter  # noqa: E402
from file_task_history_bridge import FileTaskHistoryBridge  # noqa: E402
from file_search_bridge import FileSearchBridge  # noqa: E402
from shell_bridge import ShellBridge  # noqa: E402
from workspace_core_bridge import create_isolated_bridge  # noqa: E402


class FileTaskHistoryAdapterTests(unittest.TestCase):
    def setUp(self):
        self.core = create_isolated_bridge(REPOSITORY_ROOT, include_file_fixture=True)
        self.store = self.core.tasks.store
        self.search = FileSearchAdapter(
            self.core.tasks, self.store,
            isolated_root=self.core.isolated_root,
            database_path=self.core.isolated_database_path,
        )
        record = next(row for row in self.search._directories
                      if Path(row.canonical_path).name == "rename-preview")
        self.rename_scope = record
        self.rename_root = Path(record.canonical_path)
        self.search.select_directory(record.selection_index)
        self.rename = FileRenamePreviewAdapter(
            self.core.tasks, self.store, self.search,
            isolated_root=self.core.isolated_root,
        )
        self.history = FileTaskHistoryAdapter(
            self.store, self.search, isolated_root=self.core.isolated_root,
        )

    def tearDown(self):
        self.history.close()
        self.rename.close()
        self.search.close()
        self.core.close()

    def _wait_search(self):
        deadline = time.monotonic() + 5
        while self.search.busy and time.monotonic() < deadline:
            self.search.poll()
            time.sleep(.005)
        self.search.poll()
        self.assertFalse(self.search.busy, "synthetic V1 search did not finish")
        self.assertEqual(self.search.lifecycle, "completed", self.search.status)

    def _run_search(self):
        self.assertTrue(self.search.start_search())
        task_id = str(self.search._context["task_id"])
        self._wait_search()
        return task_id

    def _run_cancelled_preview(self):
        search_task_id = self._run_search()
        rows = {row["name"]: row for row in self.search.results}
        self.assertIn("alpha.txt", rows)
        self.assertIn("beta.md", rows)
        self.assertTrue(self.search.toggle_result_selection(rows["alpha.txt"]["selection_key"], True))
        self.assertTrue(self.search.toggle_result_selection(rows["beta.md"]["selection_key"], True))
        self.assertTrue(self.rename.set_rule("prefix", "copy-", ""))
        self.assertTrue(self.rename.generate_preview(), self.rename.status)
        task_id = self.rename._active.task_id
        self.assertTrue(self.rename.cancel_preview(), self.rename.status)
        return search_task_id, task_id

    def _seed_completed_search(self, task_id, matches, *, created_at=None, target_path=None):
        directory_id = int(self.rename_scope.directory_id)
        target_path = str(target_path or self.rename_root)
        self.store.create_task(
            task_id, "file.search", origin="user", target_path=target_path,
            created_at=created_at,
        )
        self.store.transition_task(
            task_id, "awaiting_authorization", event_name="file_search_requested",
            details={"directory_id": directory_id, "recursive": False},
        )
        self.store.record_permission_decision(
            task_id=task_id, skill_id="file.search", permission="filesystem.search",
            target_id=None, action="user_search_request", decision="approved",
            reason="synthetic request", details={"directory_id": directory_id},
        )
        self.store.transition_task(
            task_id, "pending", event_name="file_search_queued",
            authorization_decision="approved", details={"directory_id": directory_id},
        )
        self.store.transition_task(
            task_id, "running", event_name="file_search_claimed",
            details={"directory_id": directory_id},
        )
        self.store.record_permission_decision(
            task_id=task_id, skill_id="file.search", permission="filesystem.search",
            target_id=None, action="execution_gate", decision="approved",
            reason="synthetic gate", details={"directory_id": directory_id},
        )
        result = {
            "directory_id": directory_id,
            "total_matches": matches,
            "scanned_entries": matches,
            "skipped_links": 0,
            "error_count": 0,
            "cancelled": False,
            "truncated": False,
            "page": 1,
            "page_size": 20,
        }
        self.store.transition_task(
            task_id, "completed", event_name="file_search_completed",
            result=result, details=result,
        )
        return result

    def _history_entry(self, skill):
        kind = "文件搜索" if skill == "file.search" else "重命名预览"
        return next(row for row in self.history.entries if row["kind"] == kind)

    @staticmethod
    def _file_facts(root):
        return {
            path.name: (
                path.read_bytes(), path.stat().st_size, path.stat().st_mtime_ns,
                hashlib.sha256(path.read_bytes()).hexdigest(),
            )
            for path in root.iterdir() if path.is_file()
        }

    def test_real_search_and_cancelled_preview_are_correlated_without_path_disclosure(self):
        before_files = self._file_facts(self.rename_root)
        search_id, rename_id = self._run_cancelled_preview()
        self.assertEqual(self.store.get_task(search_id)["status"], "completed")
        self.assertEqual(self.store.get_task(rename_id)["status"], "cancelled")
        changes_before_read = self.store.connection.total_changes
        task_count_before_read = self.store.connection.execute("SELECT count(*) FROM tasks").fetchone()[0]

        self.assertTrue(self.history.refresh())
        self.assertEqual(self.store.connection.total_changes, changes_before_read)
        self.assertEqual(len(self.history.entries), 2)
        search_entry = self._history_entry("file.search")
        rename_entry = self._history_entry("file.rename")
        self.assertEqual(search_entry["verification"], "verified")
        self.assertEqual(search_entry["task_status"], "已完成")
        self.assertEqual(rename_entry["verification"], "verified")
        self.assertEqual(rename_entry["task_status"], "已取消")
        self.assertIn("已取消并核验", rename_entry["summary"])
        self.assertNotIn(search_id, repr(self.history.entries))
        self.assertNotIn(rename_id, repr(self.history.entries))
        self.assertNotIn(str(self.core.isolated_root), repr(self.history.entries))
        for row in self.history.entries:
            self.assertNotIn("task_id", row)
            self.assertNotIn("plan_id", row)
            self.assertNotIn("path", row)
            self.assertNotIn("details_json", row)

        self.assertTrue(self.history.select_entry(search_entry["selection_key"]))
        search_detail = self.history.selected_detail
        self.assertEqual(search_detail["verification"], "verified")
        self.assertEqual(search_detail["item_count"], self.search.total_matches)
        self.assertEqual(search_detail["plan_status"], "不适用（搜索任务）")
        self.assertEqual(search_detail["audit_count"], 2)
        self.assertGreaterEqual(search_detail["event_count"], 4)
        self.assertTrue(self.history.select_entry(rename_entry["selection_key"]))
        rename_detail = self.history.selected_detail
        self.assertEqual(rename_detail["verification"], "verified")
        self.assertEqual(rename_detail["plan_status"], "已取消")
        self.assertEqual(rename_detail["item_count"], 2)
        self.assertEqual(rename_detail["audit_count"], 1)
        self.assertIn("不代表当前授权", rename_detail["history_notice"])
        self.assertNotIn(search_id, repr(search_detail) + repr(rename_detail))
        self.assertNotIn(rename_id, repr(search_detail) + repr(rename_detail))
        self.assertNotIn(str(self.core.isolated_root), repr(search_detail) + repr(rename_detail))
        self.assertEqual(self.store.connection.total_changes, changes_before_read)
        self.assertEqual(
            self.store.connection.execute("SELECT count(*) FROM tasks").fetchone()[0],
            task_count_before_read,
        )
        self.assertEqual(self._file_facts(self.rename_root), before_files)

    def test_pending_rename_preview_history_reports_plan_state_and_item_count(self):
        self._run_search()
        rows = {row["name"]: row for row in self.search.results}
        for name in ("alpha.txt", "beta.md"):
            self.assertTrue(self.search.toggle_result_selection(rows[name]["selection_key"], True))
        self.assertTrue(self.rename.set_rule("prefix", "copy-", ""))
        self.assertTrue(self.rename.generate_preview(), self.rename.status)
        changes_before_read = self.store.connection.total_changes
        self.assertTrue(self.history.refresh())
        preview_entry = self._history_entry("file.rename")
        self.assertTrue(self.history.select_entry(preview_entry["selection_key"]))
        detail = self.history.selected_detail
        self.assertEqual(detail["task_status"], "等待确认")
        self.assertEqual(detail["plan_status"], "等待确认")
        self.assertEqual(detail["verification"], "verified")
        self.assertEqual(detail["item_count"], 2)
        self.assertEqual(self.store.connection.total_changes, changes_before_read)
        self.assertTrue(self.rename.cancel_preview(), self.rename.status)

    def test_browsing_never_calls_prepare_cancel_or_execute_apis(self):
        self._run_cancelled_preview()
        changes_before = self.store.connection.total_changes
        forbidden = (
            "prepare_file_search", "prepare_file_rename", "cancel_file_plan",
            "approve_file_rename", "execute_file_rename_request",
        )
        with patch.multiple(self.core.tasks, **{name: unittest.mock.DEFAULT for name in forbidden}) as mocks:
            for name in forbidden:
                getattr(self.core.tasks, name).side_effect = AssertionError(f"unexpected {name}")
            self.assertTrue(self.history.refresh())
            key = self.history.entries[0]["selection_key"]
            self.assertTrue(self.history.select_entry(key))
            self.history.clear_selection()
            self.assertTrue(self.history.refresh())
            for name in forbidden:
                getattr(self.core.tasks, name).assert_not_called()
        self.assertEqual(self.store.connection.total_changes, changes_before)

    def test_complete_ids_with_the_same_first_eight_characters_do_not_cross_select(self):
        base = "a1b2c3d4"
        ids = (
            f"{base}-1111-4111-8111-111111111111",
            f"{base}-2222-4222-8222-222222222222",
        )
        for task_id, count in zip(ids, (11, 22)):
            self._seed_completed_search(task_id, count)
        self.assertTrue(self.history.refresh())
        entries = [row for row in self.history.entries if row["kind"] == "文件搜索"]
        self.assertEqual(len(entries), 2)
        self.assertEqual(len({row["selection_key"] for row in entries}), 2)
        self.assertTrue(all(row["verification"] == "verified" for row in entries))
        observed = {}
        for entry in entries:
            self.assertTrue(self.history.select_entry(entry["selection_key"]))
            observed[self.history.selected_detail["summary"]] = entry["selection_key"]
        self.assertTrue(any("匹配 11 项" in summary for summary in observed))
        self.assertTrue(any("匹配 22 项" in summary for summary in observed))
        for task_id in ids:
            self.assertNotIn(task_id, repr(self.history.entries) + repr(self.history.selected_detail))

    def test_only_file_skills_and_registered_synthetic_directories_are_shown_with_limit(self):
        now = datetime.now(timezone.utc)
        for index in range(23):
            self.store.create_task(
                f"file-history-limit-{index:02d}", "file.search", origin="user",
                target_path=str(self.rename_root), created_at=now + timedelta(seconds=index),
            )
        self.store.create_task(
            "workspace-history-excluded", "workspace.launch", origin="user",
            target_path=str(self.rename_root),
        )
        self.store.create_task(
            "outside-synthetic-root", "file.search", origin="user",
            target_path=str(self.core.isolated_root.parent / "synthetic-outside-only"),
        )
        self.assertTrue(self.history.refresh())
        self.assertEqual(len(self.history.entries), 20)
        self.assertTrue(self.history.has_more)
        self.assertTrue(all(row["kind"] == "文件搜索" for row in self.history.entries))
        self.assertNotIn("workspace-history-excluded", repr(self.history.entries))
        self.assertNotIn("outside-synthetic-root", repr(self.history.entries))

    def test_newer_unregistered_file_tasks_do_not_hide_older_scoped_history(self):
        now = datetime.now(timezone.utc)
        self._seed_completed_search("older-valid-file-search", 7, created_at=now)
        unregistered = self.core.isolated_root / "not-a-registered-synthetic-directory"
        for index in range(25):
            self._seed_completed_search(
                f"newer-unregistered-search-{index:02d}", 1,
                created_at=now + timedelta(seconds=index + 1),
                target_path=unregistered,
            )

        self.assertTrue(self.history.refresh())
        self.assertEqual(len(self.history.entries), 1)
        self.assertFalse(self.history.has_more)
        self.assertIn("匹配 7 项", self.history.entries[0]["summary"])

    def test_more_than_twenty_owned_records_sets_has_more_after_scope_filter(self):
        now = datetime.now(timezone.utc)
        for index in range(21):
            self._seed_completed_search(
                f"owned-search-over-limit-{index:02d}", index,
                created_at=now + timedelta(seconds=index),
            )

        self.assertTrue(self.history.refresh())
        self.assertEqual(len(self.history.entries), 20)
        self.assertTrue(self.history.has_more)

    def test_exactly_twenty_owned_records_do_not_set_has_more(self):
        now = datetime.now(timezone.utc)
        for index in range(20):
            self._seed_completed_search(
                f"owned-search-exact-limit-{index:02d}", index,
                created_at=now + timedelta(seconds=index),
            )

        self.assertTrue(self.history.refresh())
        self.assertEqual(len(self.history.entries), 20)
        self.assertFalse(self.history.has_more)

    def test_unregistered_file_tasks_are_not_counted_as_more_history(self):
        now = datetime.now(timezone.utc)
        unregistered = self.core.isolated_root / "another-unregistered-directory"
        for index in range(25):
            self._seed_completed_search(
                f"unregistered-only-search-{index:02d}", 1,
                created_at=now + timedelta(seconds=index),
                target_path=unregistered,
            )

        self.assertTrue(self.history.refresh())
        self.assertEqual(self.history.entries, ())
        self.assertFalse(self.history.has_more)

    def test_cancel_audit_mismatch_is_not_verified_and_json_fields_stay_private(self):
        self._run_cancelled_preview()
        rename_task = self.store.connection.execute(
            "SELECT task_id FROM tasks WHERE skill_id = 'file.rename'"
        ).fetchone()[0]
        self.store.connection.execute(
            "UPDATE permission_audit SET permission = 'filesystem.search' "
            "WHERE task_id = ? AND action = 'user_cancel'", (rename_task,),
        )
        self.assertTrue(self.history.refresh())
        rename_entry = self._history_entry("file.rename")
        self.assertTrue(self.history.select_entry(rename_entry["selection_key"]))
        self.assertEqual(
            self.history.selected_detail["verification"], "inconsistent",
            self.history.selected_detail,
        )
        self.assertNotEqual(self.history.selected_detail["verification"], "verified")

        result = self._seed_completed_search("safe-json-whitelist-task", 3)
        result.update({
            "absolute_path": "synthetic-private-path-value",
            "error": "synthetic-private-error-value",
            "audit": {"private": "synthetic-private-audit-value"},
        })
        self.store.connection.execute(
            "UPDATE tasks SET result_json = ? WHERE task_id = ?",
            (json.dumps(result), "safe-json-whitelist-task"),
        )
        self.assertTrue(self.history.refresh())
        search_entry = next(row for row in self.history.entries
                            if row["occurred_at"] and row["kind"] == "文件搜索"
                            and row["summary"].startswith("搜索完成 · 匹配 3 项"))
        self.assertTrue(self.history.select_entry(search_entry["selection_key"]))
        exposed = repr(self.history.entries) + repr(self.history.selected_detail)
        self.assertEqual(self.history.selected_detail["verification"], "verified")
        self.assertEqual(self.history.selected_detail["item_count"], 3)
        self.assertNotIn("synthetic-private-path-value", exposed)
        self.assertNotIn("synthetic-private-error-value", exposed)
        self.assertNotIn("synthetic-private-audit-value", exposed)

        self.store.connection.execute(
            "UPDATE tasks SET status = 'failed' WHERE task_id = ?", ("safe-json-whitelist-task",),
        )
        self.assertTrue(self.history.select_entry(search_entry["selection_key"]))
        self.assertEqual(self.history.selected_detail["task_status"], "未完成")
        self.assertEqual(self.history.selected_detail["verification"], "inconsistent")

    def test_rename_plan_from_another_synthetic_directory_is_inconsistent(self):
        self._run_cancelled_preview()
        task_id = str(self.store.connection.execute(
            "SELECT task_id FROM tasks WHERE skill_id = 'file.rename'"
        ).fetchone()[0])
        another = next(row for row in self.search._directories
                       if row.directory_id != self.rename_scope.directory_id)
        self.store.connection.execute(
            "UPDATE file_operation_plans SET directory_id = ? WHERE task_id = ?",
            (another.directory_id, task_id),
        )
        self.assertTrue(self.history.refresh())
        entry = self._history_entry("file.rename")
        self.assertTrue(self.history.select_entry(entry["selection_key"]))
        self.assertEqual(self.history.selected_detail["verification"], "inconsistent")
        self.assertNotIn("verified", self.history.selected_detail["verification"])

    def test_revoke_does_not_rewrite_verified_past_cancel_and_refresh_clears_selection(self):
        self._run_cancelled_preview()
        self.core.tasks.set_file_directory_grant(
            int(self.rename_scope.directory_id), "file.rename", "filesystem.rename", False,
        )
        self.assertTrue(self.history.refresh())
        entry = self._history_entry("file.rename")
        self.assertTrue(self.history.select_entry(entry["selection_key"]))
        self.assertEqual(self.history.selected_detail["verification"], "verified")
        self.assertIn("不代表当前授权", self.history.selected_detail["history_notice"])
        self.assertTrue(self.history.refresh())
        self.assertEqual(self.history.selected_detail, {})
        self.assertFalse(self.history.select_entry(entry["selection_key"]))
        self.assertEqual(self.history.selected_detail, {})

    def test_search_context_changes_clear_history_detail_without_touching_preview_or_store(self):
        self._run_cancelled_preview()
        self.assertTrue(self.history.refresh())
        entry = self._history_entry("file.rename")
        self.assertTrue(self.history.select_entry(entry["selection_key"]))
        shell = ShellBridge(session_mode="isolated_filelab")
        shell.navigate("files")
        search_bridge = FileSearchBridge(self.search, shell)
        history_bridge = FileTaskHistoryBridge(self.history, search_bridge)
        changes_before = self.store.connection.total_changes
        search_bridge.changed.emit()
        self.assertEqual(history_bridge.selectedDetail, {})
        self.assertEqual(self.rename.lifecycle, "cancelled")
        self.assertTrue(self.rename.cancellation_verified)
        self.assertEqual(self.store.connection.total_changes, changes_before)
        self.assertTrue(self.history.select_entry(entry["selection_key"]))
        history_bridge.selectEntry(entry["selection_key"])
        self.assertTrue(history_bridge.selectedDetail)
        self.assertTrue(shell.navigate("home"))
        self.assertEqual(history_bridge.selectedDetail, {})
        self.assertEqual(self.store.connection.total_changes, changes_before)
        history_bridge.shutdown()
        search_bridge.shutdown()

    def test_bridge_exposes_only_read_only_history_slots_and_disabled_modes_are_empty(self):
        bridge = FileTaskHistoryBridge(None)
        self.assertFalse(bridge.enabled)
        self.assertEqual(bridge.entries, [])
        self.assertEqual(bridge.selectedDetail, {})
        self.assertFalse(bridge.canRefresh)
        self.assertIn("没有读取文件任务记录", bridge.status)
        for name in ("approve", "execute", "cancel", "deleteHistory"):
            self.assertFalse(hasattr(bridge, name))
        bridge.refresh()
        bridge.selectEntry("opaque-key")
        bridge.clearSelection()
        bridge.shutdown()

    def test_non_file_modes_do_not_import_the_file_history_adapter(self):
        modes = (
            (),
            ("--dev-isolated-db",),
            ("--dev-isolated-db", "--dev-plan-lab"),
        )
        script = f'''\
import sys
sys.path[:0] = [{str(APP_ROOT)!r}, {str(V1_SOURCE)!r}]
from unittest.mock import patch
from PySide6.QtGui import QGuiApplication
import main
with patch.object(QGuiApplication, "exec", return_value=0):
    assert main.main() == 0
assert "domain.file_task_history" not in sys.modules
print("non_file_mode_history_adapter_import=ABSENT")
'''
        for flags in modes:
            with self.subTest(flags=flags):
                environment = os.environ.copy()
                environment.update({
                    "QT_QPA_PLATFORM": "offscreen",
                    "QT_QUICK_BACKEND": "software",
                    "PYTHONUTF8": "0",
                    "PYTHONIOENCODING": "utf-8",
                })
                result = subprocess.run(
                    [sys.executable, "-c", script, *flags],
                    cwd=REPOSITORY_ROOT, env=environment, capture_output=True,
                    text=True, encoding="utf-8", timeout=30,
                )
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn("non_file_mode_history_adapter_import=ABSENT", result.stdout)

    def test_explicit_file_lab_initializes_history_bridge_without_execution_slots(self):
        script = f'''\
import sys
sys.path[:0] = [{str(APP_ROOT)!r}, {str(V1_SOURCE)!r}]
from unittest.mock import patch
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine
import main
original_load = QQmlApplicationEngine.load
def inspect_context(engine, *args):
    result = original_load(engine, *args)
    history = engine.rootContext().contextProperty("fileTaskHistory")
    assert history.enabled
    assert history.entries == []
    assert not hasattr(history, "execute")
    assert not hasattr(history, "approve")
    assert "domain.file_task_history" in sys.modules
    return result
with (
    patch.object(sys, "argv", ["main.py", "--dev-isolated-db", "--dev-file-lab"]),
    patch.object(QGuiApplication, "exec", return_value=0),
    patch.object(QQmlApplicationEngine, "load", inspect_context),
):
    assert main.main() == 0
print("explicit_file_lab_history_bridge=PASS")
'''
        environment = os.environ.copy()
        environment.update({
            "QT_QPA_PLATFORM": "offscreen",
            "QT_QUICK_BACKEND": "software",
            "PYTHONUTF8": "0",
            "PYTHONIOENCODING": "utf-8",
        })
        result = subprocess.run(
            [sys.executable, "-c", script], cwd=REPOSITORY_ROOT,
            env=environment, capture_output=True, text=True, encoding="utf-8", timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("explicit_file_lab_history_bridge=PASS", result.stdout)


if __name__ == "__main__":
    unittest.main()
