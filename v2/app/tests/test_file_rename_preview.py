"""FILE-CORE02 adapter tests; all source files and SQLite rows are synthetic."""

from pathlib import Path
import ast
import hashlib
import sys
import time
from types import SimpleNamespace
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
from file_rename_preview_bridge import FileRenamePreviewBridge  # noqa: E402
from file_search_bridge import FileSearchBridge  # noqa: E402
from command_nav_bridge import CommandNavigationBridge  # noqa: E402
from shell_bridge import ShellBridge  # noqa: E402
from workspace_core_bridge import create_isolated_bridge  # noqa: E402


class FileRenamePreviewAdapterTests(unittest.TestCase):
    def setUp(self):
        self.core = create_isolated_bridge(REPOSITORY_ROOT, include_file_fixture=True)
        self.search = FileSearchAdapter(
            self.core.tasks, self.core.tasks.store,
            isolated_root=self.core.isolated_root,
            database_path=self.core.isolated_database_path,
        )
        self.rename = FileRenamePreviewAdapter(
            self.core.tasks, self.core.tasks.store, self.search,
            isolated_root=self.core.isolated_root,
        )
        record = next(row for row in self.search._directories
                      if Path(row.canonical_path).name == "rename-preview")
        self.search.select_directory(record.selection_index)
        self.root = Path(record.canonical_path)

    def tearDown(self):
        self.rename.close()
        self.search.close()
        self.core.close()

    @property
    def store(self):
        return self.core.tasks.store

    def _search(self):
        self.assertTrue(self.search.start_search())
        deadline = time.monotonic() + 5
        while self.search.busy and time.monotonic() < deadline:
            self.search.poll()
            time.sleep(.005)
        self.search.poll()
        self.assertEqual(self.search.lifecycle, "completed", self.search.status)

    def _select(self, *names):
        self._search()
        rows = {row["name"]: row for row in self.search.results}
        for name in names:
            self.assertIn(name, rows)
            self.assertTrue(self.search.toggle_result_selection(rows[name]["selection_key"], True))

    def _tasks(self):
        return self.store.connection.execute(
            "SELECT task_id, skill_id, status FROM tasks ORDER BY created_at_utc, task_id"
        ).fetchall()

    def _rename_tasks(self):
        return self.store.connection.execute(
            "SELECT task_id, skill_id, status FROM tasks WHERE skill_id = 'file.rename' "
            "ORDER BY created_at_utc, task_id"
        ).fetchall()

    def test_v1_preview_is_persisted_verifies_cancel_and_never_changes_synthetic_files(self):
        self._select("alpha.txt", "beta.md")
        before = {
            path.name: (path.read_bytes(), path.stat().st_size, path.stat().st_mtime_ns,
                        hashlib.sha256(path.read_bytes()).hexdigest())
            for path in self.root.iterdir() if path.is_file()
        }
        self.assertTrue(self.rename.set_rule("prefix", "copy-", ""))
        self.assertTrue(self.rename.generate_preview(), self.rename.status)
        self.assertEqual(self.rename.lifecycle, "awaiting_authorization")
        self.assertEqual(self.rename.plan_version, 1)
        self.assertEqual(
            {(row["source_name"], row["destination_name"], row["precheck_status"])
             for row in self.rename.items},
            {("alpha.txt", "copy-alpha.txt", "预检通过"), ("beta.md", "copy-beta.md", "预检通过")},
        )
        tasks = self._rename_tasks()
        self.assertEqual(len(tasks), 1)
        task_id = str(tasks[0]["task_id"])
        self.assertEqual((tasks[0]["skill_id"], tasks[0]["status"]), ("file.rename", "awaiting_authorization"))
        plan = self.store.file_operation_plan(task_id)
        self.assertEqual(plan["operation"], "rename")
        self.assertEqual(plan["state"], "awaiting_authorization")
        self.assertEqual(len(self.store.file_operation_items(task_id)), 2)
        self.assertIn("file_rename_preview_created", {
            row["event_name"] for row in self.store.task_events(task_id)
        })
        self.assertNotIn("filesystem.rename", self.rename.status)
        self.assertNotIn(str(self.core.isolated_root), repr(self.rename.items))
        self.assertNotIn(task_id, repr(self.rename.items))
        self.assertTrue(self.rename.cancel_preview())
        self.assertEqual(self.rename.lifecycle, "cancelled")
        self.assertTrue(self.rename.cancellation_verified)
        self.assertEqual(self.rename.plan_version, 0)
        self.assertEqual(self.rename.historical_plan_version, 1)
        self.assertEqual(self.rename.items, ())
        self.assertEqual(self.rename.conflict_count, 0)
        self.assertEqual(self.rename.omitted_count, 0)
        self.assertFalse(self.rename.conflict_count_known)
        self.assertEqual(self.store.get_task(task_id)["status"], "cancelled")
        self.assertEqual(self.store.file_operation_plan(task_id)["state"], "cancelled")
        self.assertEqual(
            {row["state"] for row in self.store.file_operation_items(task_id)}, {"not_attempted"},
        )
        audit = self.store.connection.execute(
            "SELECT skill_id, permission, action, decision FROM permission_audit WHERE task_id = ?",
            (task_id,),
        ).fetchall()
        self.assertIn(("file.rename", "filesystem.rename", "user_cancel", "denied"),
                      {tuple(row) for row in audit})
        after = {
            path.name: (path.read_bytes(), path.stat().st_size, path.stat().st_mtime_ns,
                        hashlib.sha256(path.read_bytes()).hexdigest())
            for path in self.root.iterdir() if path.is_file()
        }
        self.assertEqual(after, before)
        self.assertTrue(all(Path(path).exists() for path in (
            self.store.connection.execute(
                "SELECT source_path FROM file_operation_items WHERE task_id = ?", (task_id,)
            ).fetchall()[i][0] for i in range(2)
        )))

    def test_partial_collision_preview_omits_conflict_without_disclosing_paths(self):
        (self.root / "prefix-alpha.txt").write_bytes(b"synthetic collision target\n")
        self._select("alpha.txt", "beta.md")
        self.assertTrue(self.rename.set_rule("prefix", "prefix-", ""))
        self.assertTrue(self.rename.generate_preview(), self.rename.status)
        self.assertEqual(self.rename.conflict_count, 1)
        self.assertEqual(self.rename.omitted_count, 1)
        self.assertEqual(len(self.rename.items), 1)
        self.assertEqual(self.rename.items[0]["source_name"], "beta.md")
        self.assertNotIn(str(self.core.isolated_root), self.rename.status + repr(self.rename.items))
        self.assertNotIn("alpha.txt:", self.rename.status)
        self.assertTrue(self.rename.cancel_preview())
        self.assertTrue(self.rename.cancellation_verified)

    def test_all_rejected_preview_creates_no_fabricated_task(self):
        self._select("alpha.txt")
        tasks_before = len(self._rename_tasks())
        self.assertTrue(self.rename.set_rule("prefix", "", ""))
        self.assertFalse(self.rename.generate_preview())
        self.assertEqual(self.rename.lifecycle, "conflict")
        self.assertFalse(self.rename.conflict_count_known)
        self.assertEqual(len(self._rename_tasks()), tasks_before)
        self.assertFalse(self.rename.has_unresolved_plan)

    def test_verified_cancel_clears_current_items_and_keeps_audited_history_summary(self):
        self._select("alpha.txt", "beta.md")
        self.assertTrue(self.rename.set_rule("prefix", "new-", ""))
        self.assertTrue(self.rename.generate_preview(), self.rename.status)
        self.assertEqual(self.rename.conflict_count, 1)
        self.assertEqual(self.rename.omitted_count, 1)
        task_id = str(self._rename_tasks()[0][0])

        self.assertTrue(self.rename.cancel_preview())
        self.assertEqual(self.rename.items, ())
        self.assertEqual(self.rename.plan_version, 0)
        self.assertEqual(self.rename.conflict_count, 0)
        self.assertEqual(self.rename.omitted_count, 0)
        self.assertFalse(self.rename.conflict_count_known)
        self.assertEqual(self.rename.historical_plan_version, 1)
        self.assertEqual(self.rename.historical_conflict_count, 1)
        self.assertEqual(self.rename.historical_omitted_count, 1)
        self.assertTrue(self.rename.historical_conflict_count_known)
        self.assertEqual(self.store.get_task(task_id)["status"], "cancelled")
        self.assertEqual(self.store.file_operation_plan(task_id)["state"], "cancelled")

    def test_reselecting_source_cancels_and_hides_current_plan_without_losing_history(self):
        self._select("alpha.txt", "beta.md")
        self.assertTrue(self.rename.generate_preview(), self.rename.status)
        alpha = next(row for row in self.search.results if row["name"] == "alpha.txt")

        self.assertTrue(self.search.toggle_result_selection(alpha["selection_key"], False))
        self.assertEqual(self.rename.lifecycle, "cancelled")
        self.assertEqual(self.rename.items, ())
        self.assertEqual(self.rename.plan_version, 0)
        self.assertEqual(self.rename.historical_plan_version, 1)
        self.assertTrue(self.rename.cancellation_verified)

    def test_failed_new_plan_does_not_reuse_cancelled_preview_or_conflict_counts(self):
        self._select("alpha.txt")
        self.assertTrue(self.rename.generate_preview(), self.rename.status)
        task_id = str(self._rename_tasks()[0][0])
        self.assertTrue(self.rename.cancel_preview())
        self.assertTrue(self.rename.set_rule("prefix", "new-", ""))

        self.assertFalse(self.rename.generate_preview())
        self.assertEqual(self.rename.lifecycle, "conflict")
        self.assertFalse(self.rename.has_current_plan)
        self.assertEqual(self.rename.items, ())
        self.assertFalse(self.rename.conflict_count_known)
        self.assertEqual(self.rename.historical_plan_version, 1)
        self.assertTrue(self.rename.historical_conflict_count_known)
        self.assertEqual(self.store.get_task(task_id)["status"], "cancelled")
        self.assertEqual(len(self._rename_tasks()), 1)

    def test_no_change_reserved_and_illegal_targets_are_rejected_without_plan(self):
        self._select("alpha.txt")
        tasks_before = len(self._rename_tasks())
        cases = (
            ("prefix", "", ""),
            ("replace", "alpha", "CON"),
            ("replace", "alpha", "bad/name"),
        )
        for mode, value, replacement in cases:
            with self.subTest(value=value, replacement=replacement):
                self.assertTrue(self.rename.set_rule(mode, value, replacement))
                self.assertFalse(self.rename.generate_preview())
                self.assertEqual(self.rename.lifecycle, "conflict")
                self.assertFalse(self.rename.has_unresolved_plan)
        self.assertEqual(len(self._rename_tasks()), tasks_before)

    def test_invalid_rule_cannot_fall_back_to_previous_rule_for_preview(self):
        self._select("alpha.txt")
        old_rule = self.rename.rule
        self.assertFalse(self.rename.set_rule("prefix", "x" * 81, ""))
        self.assertEqual(self.rename.rule, old_rule)
        self.assertFalse(self.rename.can_generate)
        self.assertFalse(self.rename.generate_preview())
        self.assertEqual(len(self._rename_tasks()), 0)
        self.assertTrue(self.rename.set_rule("prefix", "valid-", ""))
        self.assertTrue(self.rename.can_generate)

    def test_cancel_mismatch_keeps_plan_unknown_and_blocks_source_changes(self):
        self._select("alpha.txt")
        self.assertTrue(self.rename.generate_preview())
        old_rule = self.rename.rule
        with patch.object(self.core.tasks, "cancel_file_plan", return_value=None):
            self.assertFalse(self.rename.cancel_preview())
            self.assertEqual(self.rename.lifecycle, "unknown")
            self.assertFalse(self.rename.cancellation_verified)
            self.assertTrue(self.rename.items)
            self.assertTrue(self.rename.has_current_plan)
            self.assertFalse(self.rename.guard_before_source_change())
            old_keyword = self.search.keyword
            self.search.update_keyword("blocked-change")
            self.assertEqual(self.search.keyword, old_keyword)
            self.assertFalse(self.rename.set_rule("suffix", "-changed", ""))
        self.assertEqual(self.rename.rule, old_rule)
        self.assertTrue(self.rename.has_unresolved_plan)

    def test_revoked_rename_grant_is_rechecked_before_v1_preview(self):
        self._select("alpha.txt")
        directory = next(row for row in self.search._directories
                         if Path(row.canonical_path).name == "rename-preview")
        self.store.set_file_directory_grant(
            directory.directory_id, "file.rename", "filesystem.rename", False,
        )
        tasks_before = len(self._tasks())
        self.assertFalse(self.rename.generate_preview())
        self.assertEqual(self.rename.lifecycle, "permission_denied")
        self.assertEqual(len(self._tasks()), tasks_before)

    def test_prefix_suffix_and_replace_rules_use_v1_preview_and_are_cancellable(self):
        self._select("alpha.txt")
        cases = (
            ("prefix", "pre-", "", "pre-alpha.txt"),
            ("suffix", "-end", "", "alpha-end.txt"),
            ("replace", "alpha", "renamed", "renamed.txt"),
        )
        original_names = {path.name for path in self.root.iterdir()}
        for mode, value, replacement, target_name in cases:
            with self.subTest(mode=mode):
                self.assertTrue(self.rename.set_rule(mode, value, replacement))
                self.assertTrue(self.rename.generate_preview(), self.rename.status)
                self.assertEqual(self.rename.items[0]["destination_name"], target_name)
                self.assertTrue(self.rename.cancel_preview())
                self.assertTrue(self.rename.cancellation_verified)
        self.assertEqual({path.name for path in self.root.iterdir()}, original_names)
        self.assertEqual(len(self._rename_tasks()), 3)

    def test_search_generation_invalidates_old_selection_keys(self):
        self._search()
        row = next(row for row in self.search.results if row["name"] == "alpha.txt")
        token = row["selection_key"]
        self.assertTrue(self.search.toggle_result_selection(token, True))
        rename_tasks_before = len(self._rename_tasks())
        self.search.update_keyword("no-synthetic-match")
        self.assertFalse(self.search.toggle_result_selection(token, False))
        self.assertEqual(self.search.selected_count, 0)
        self.assertFalse(self.rename.can_generate)
        self.assertEqual(len(self._rename_tasks()), rename_tasks_before)

    def test_changed_file_identity_is_rejected_before_plan_creation(self):
        self._select("alpha.txt")
        source = self.root / "alpha.txt"
        source.write_bytes(b"synthetic file changed after selection\n")
        before = len(self._rename_tasks())
        self.assertFalse(self.rename.generate_preview())
        self.assertEqual(self.rename.lifecycle, "permission_denied")
        self.assertEqual(len(self._rename_tasks()), before)
        self.assertTrue(source.exists())

    def test_file_changed_during_v1_preview_is_cancelled_before_display(self):
        self._select("alpha.txt")
        source = self.root / "alpha.txt"
        original = self.core.tasks.prepare_file_rename

        def mutate_then_prepare(directory_id, source_paths, rule):
            source.write_bytes(b"synthetic change during preview\n")
            return original(directory_id, source_paths, rule)

        with patch.object(self.core.tasks, "prepare_file_rename", side_effect=mutate_then_prepare):
            self.assertFalse(self.rename.generate_preview())
        self.assertEqual(self.rename.lifecycle, "permission_denied")
        self.assertTrue(self.rename.cancellation_verified)
        self.assertFalse(self.rename.has_unresolved_plan)
        self.assertEqual(self.rename.items, ())
        self.assertTrue(source.exists())
        self.assertEqual(len(self._rename_tasks()), 1)
        task = self._rename_tasks()[0]
        self.assertEqual(task["status"], "cancelled")

    def test_search_condition_change_cancels_and_verifies_existing_preview(self):
        self._select("alpha.txt")
        self.assertTrue(self.rename.generate_preview())
        task_id = str(self.rename._active.task_id)
        self.search.update_keyword("new-condition")
        self.assertEqual(self.search.keyword, "new-condition")
        self.assertEqual(self.rename.lifecycle, "cancelled")
        self.assertTrue(self.rename.cancellation_verified)
        self.assertFalse(self.rename.has_unresolved_plan)
        self.assertEqual(self.store.get_task(task_id)["status"], "cancelled")
        self.assertEqual(self.search.results, ())

    def test_selection_change_cancels_and_verifies_existing_preview_first(self):
        self._select("alpha.txt")
        token = next(row["selection_key"] for row in self.search.results if row["name"] == "alpha.txt")
        self.assertTrue(self.rename.generate_preview())
        self.assertTrue(self.search.toggle_result_selection(token, False))
        self.assertEqual(self.rename.lifecycle, "cancelled")
        self.assertTrue(self.rename.cancellation_verified)
        self.assertEqual(self.search.selected_count, 0)
        self.assertFalse(self.rename.has_unresolved_plan)

    def test_shell_navigation_is_blocked_when_cancellation_cannot_be_verified(self):
        self._select("alpha.txt")
        shell = ShellBridge(session_mode="isolated_filelab")
        shell.navigate("files")
        search_bridge = FileSearchBridge(self.search, shell)
        rename_bridge = FileRenamePreviewBridge(self.rename, search_bridge, shell)
        try:
            self.assertTrue(self.rename.generate_preview())
            with patch.object(self.core.tasks, "cancel_file_plan", return_value=None):
                shell.navigate("home")
            self.assertEqual(shell.currentPage, "files")
            self.assertEqual(rename_bridge.lifecycle, "unknown")
            self.assertTrue(self.rename.has_unresolved_plan)
            self.assertTrue(shell.navigate("home"))
            self.assertEqual(shell.currentPage, "home")
            self.assertEqual(rename_bridge.lifecycle, "cancelled")
            self.assertTrue(rename_bridge.cancellationVerified)
        finally:
            rename_bridge.shutdown()
            search_bridge.shutdown()

    def test_command_palette_confirm_checks_file_plan_before_editor_navigation(self):
        self._select("alpha.txt")
        shell = ShellBridge(session_mode="isolated_filelab")
        shell.navigate("files")
        search_bridge = FileSearchBridge(self.search, shell)
        rename_bridge = FileRenamePreviewBridge(self.rename, search_bridge, shell)

        class Navigator:
            selected_result = SimpleNamespace(is_workspace=True)
            calls = 0

            def confirm_selection(self):
                self.calls += 1
                return SimpleNamespace(navigated=True, message="synthetic navigation")

        navigator = Navigator()
        command_bridge = CommandNavigationBridge(navigator, self.core, shell)
        try:
            self.assertTrue(self.rename.generate_preview())
            with patch.object(self.core.tasks, "cancel_file_plan", return_value=None):
                command_bridge.confirmSelection()
            self.assertEqual(shell.currentPage, "files")
            self.assertEqual(navigator.calls, 0)
            self.assertEqual(rename_bridge.lifecycle, "unknown")
        finally:
            rename_bridge.shutdown()
            search_bridge.shutdown()

    def test_qt_route_contains_no_execute_slot_or_absolute_path_fields(self):
        app_root = APP_ROOT
        production_files = (
            app_root / "domain" / "file_rename_preview.py",
            app_root / "file_rename_preview_bridge.py",
        )
        calls = set()
        for path in production_files:
            tree = ast.parse(path.read_text(encoding="utf-8"))
            calls.update(
                node.func.attr for node in ast.walk(tree)
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
            )
        self.assertIn("prepare_file_rename", calls)
        self.assertIn("cancel_file_plan", calls)
        forbidden = {
            "approve_file_rename", "execute_file_rename_request", "claim_file_rename",
            "execute_rename", "rename_without_replacement", "rename", "replace",
        }
        self.assertFalse(forbidden & calls)
        qml = (app_root / "qml" / "pages" / "FilesPage.qml").read_text(encoding="utf-8")
        for forbidden_field in ("canonical_path", "source_path", "destination_path", "task_id", "plan_id"):
            self.assertNotIn(forbidden_field, qml)

    def test_rename_grant_is_limited_to_the_synthetic_preview_directory(self):
        records = self.search._directories
        enabled = [row for row in records if row.to_dict()["rename_preview_enabled"]]
        self.assertEqual(len(enabled), 1)
        self.assertEqual(Path(enabled[0].canonical_path).name, "rename-preview")
        for record in records:
            grant = self.store.file_directory_grant(
                record.directory_id, "file.rename", "filesystem.rename",
            )
            enabled_grant = bool(grant and grant["enabled"])
            self.assertEqual(enabled_grant, record.directory_id == enabled[0].directory_id)

    def test_synthetic_rename_fixture_includes_existing_target_and_nonrecursive_child(self):
        self.assertTrue((self.root / "new-alpha.txt").is_file())
        self.assertTrue((self.root / "nested-not-searched" / "nested-fixture.txt").is_file())
        self.assertFalse(self.search._selected_directory().recursive)


if __name__ == "__main__":
    unittest.main()
