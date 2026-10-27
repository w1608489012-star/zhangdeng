from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import tkinter as tk

from super_brain.automation import WorkspaceService
from super_brain.automation_gui import AutomationCenterWindow
from super_brain.file_gui import FileWorkspaceWindow, _DirectoryPermissionDialog
from super_brain.settings_gui import SettingsCenterWindow
from super_brain.storage import LocalStore
from super_brain.tasking import TaskService


class FakeVar:
    def __init__(self, value=""):
        self.value = value

    def set(self, value):
        self.value = value

    def get(self):
        return self.value


class FakeListbox:
    def __init__(self, rows=()):
        self.rows = list(rows)
        self.selection = ()

    def delete(self, first, last=None):
        if first == 0 and (last == tk.END or last is None):
            self.rows.clear()
            self.selection = ()
        else:
            del self.rows[int(first)]

    def insert(self, _index, value):
        self.rows.append(value)

    def selection_clear(self, _first, _last=None):
        self.selection = ()

    def curselection(self):
        return self.selection

    def selection_set(self, index):
        self.selection = (int(index),)

    def activate(self, _index):
        pass


class FakeTree:
    def __init__(self, rows=()):
        self.rows = list(rows)

    def get_children(self):
        return tuple(self.rows)

    def delete(self, row_id):
        self.rows.remove(row_id)


class FakeText:
    def __init__(self, content):
        self.content = content
        self.state = "disabled"

    def configure(self, **kwargs):
        self.state = kwargs.get("state", self.state)

    def delete(self, _start, _end):
        self.content = ""


class FakeWidget:
    def __init__(self):
        self.state = None
        self.focused = False

    def configure(self, **kwargs):
        self.state = kwargs.get("state", self.state)

    def focus_set(self):
        self.focused = True

    def pack(self, *_args, **_kwargs):
        pass


class FakeTopLevel:
    def winfo_toplevel(self):
        return self


class FakeChild:
    def __init__(self, top):
        self.top = top

    def winfo_toplevel(self):
        return self.top


class SettingsFocusRegressionTests(unittest.TestCase):
    def test_focus_refresh_does_not_recreate_child_controls(self):
        window = object.__new__(SettingsCenterWindow)
        window._closed = False
        window.window = FakeTopLevel()
        calls = []
        window.refresh_state = lambda **kwargs: calls.append(kwargs)

        window._on_focus(SimpleNamespace(widget=FakeChild(window.window)))

        self.assertEqual(calls, [{"redraw": False}])


class WorkspacePresentationRegressionTests(unittest.TestCase):
    def test_new_workspace_has_visible_non_destructive_state(self):
        window = object.__new__(AutomationCenterWindow)
        window.workspace_list = FakeListbox(["启用｜现有｜1 项"])
        window.workspace_name = FakeVar("旧名称")
        window.workspace_description = FakeVar("旧说明")
        window.workspace_name_entry = FakeWidget()
        window.status_var = FakeVar()
        window._workspace_items = [("application", 1)]
        window._render_workspace_items = lambda: None

        window.new_workspace()

        self.assertEqual(window.workspace_list.curselection(), ())
        self.assertEqual(window.workspace_name.get(), "")
        self.assertEqual(window.workspace_description.get(), "")
        self.assertEqual(window._workspace_items, [])
        self.assertTrue(window.workspace_name_entry.focused)
        self.assertIn("新建", window.status_var.get())
        self.assertIn("被覆盖", window.status_var.get())

    def test_persisted_workspace_item_count_survives_store_reopen(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            database = root / "isolated.sqlite3"
            executable = root / "fixture-notepad.exe"
            executable.write_bytes(b"test fixture; never launched")
            store = LocalStore(database)
            tasks = TaskService(store, 10)
            target_id = tasks.register_application(str(executable))
            service = WorkspaceService(tasks)
            workspace_id = service.create_workspace(
                "验收工作001", "isolated regression", [("application", target_id)],
            )
            service.update_workspace(
                workspace_id, "验收工作001", "saved once",
                [("application", target_id)],
            )
            self.assertEqual(len(service.list_workspaces()[0]["items"]), 1)
            store.close()

            reopened_store = LocalStore(database)
            try:
                reopened_service = WorkspaceService(TaskService(reopened_store, 10))
                window = object.__new__(AutomationCenterWindow)
                window.workspaces = reopened_service
                window._workspace_ids = []
                window.workspace_list = FakeListbox()

                window.refresh_workspaces()

                self.assertEqual(len(reopened_service.list_workspaces()[0]["items"]), 1)
                self.assertIn("1 项", window.workspace_list.rows[0])
            finally:
                reopened_store.close()


class DirectoryPermissionUXRegressionTests(unittest.TestCase):
    def test_register_directory_uses_one_independent_permission_form(self):
        path = r"C:\fixtures\approved-root"
        window = object.__new__(FileWorkspaceWindow)
        dialog_calls = []
        registrations = []
        window.window = object()
        window._request_directory_permissions = lambda selected_path: (
            dialog_calls.append(selected_path)
            or {
                "allow_search": True,
                "allow_rename": False,
                "allow_open_directory": False,
            }
        )
        window.service = SimpleNamespace(
            register_file_directory=lambda selected_path, **grants:
                registrations.append((selected_path, grants))
        )
        window.refresh_directories = lambda: None

        with (
            patch("super_brain.file_gui.filedialog.askdirectory", return_value=path),
            patch("super_brain.file_gui.messagebox.askyesno", return_value=True) as prompts,
        ):
            window.register_directory()

        self.assertEqual(dialog_calls, [path])
        prompts.assert_not_called()
        self.assertEqual(registrations, [(path, {
            "allow_search": True,
            "allow_rename": False,
            "allow_open_directory": False,
        })])

    def test_disabling_directory_clears_only_its_historical_search_results(self):
        item = {"id": 7, "enabled": True, "grants": []}
        window = object.__new__(FileWorkspaceWindow)
        window.window = object()
        window._selected_directory = lambda: item
        window.service = SimpleNamespace(set_file_directory_enabled=lambda *_args: None)
        window.refresh_directories = lambda: None
        window.results = FakeTree(["row-1"])
        window._hits = {"row-1": r"C:\fixtures\approved-root\note.txt"}
        window._search_result_directory_id = 7
        window._active_search_directory_id = None
        window._active_kind = None
        window._active_task_id = None
        window._active_cancel = None
        window._invalidated_search_task_ids = set()
        window.result_status = FakeVar()

        with patch("super_brain.file_gui.messagebox.askyesno", return_value=True):
            window.toggle_directory()

        self.assertEqual(window.results.get_children(), ())
        self.assertEqual(window._hits, {})
        self.assertIsNone(window._search_result_directory_id)
        self.assertIn("历史搜索结果", window.result_status.get())
        self.assertIn("审计记录", window.result_status.get())

    def test_revoking_search_grant_clears_visible_results_without_touching_audit(self):
        item = {
            "id": 8, "enabled": True,
            "grants": [{
                "skill_id": "file.search", "permission": "filesystem.search", "enabled": True,
            }],
        }
        grant_updates = []
        window = object.__new__(FileWorkspaceWindow)
        window.window = object()
        window._selected_directory = lambda: item
        window.service = SimpleNamespace(
            set_file_directory_grant=lambda *args: grant_updates.append(args)
        )
        window.refresh_directories = lambda: None
        window.results = FakeTree(["row-1"])
        window._hits = {"row-1": r"C:\fixtures\approved-root\note.txt"}
        window._search_result_directory_id = 8
        window._active_search_directory_id = None
        window._active_kind = None
        window._active_task_id = None
        window._active_cancel = None
        window._invalidated_search_task_ids = set()
        window.result_status = FakeVar()

        with patch("super_brain.file_gui.messagebox.askyesno", return_value=True):
            window.toggle_grant("file.search", "filesystem.search")

        self.assertEqual(grant_updates, [(8, "file.search", "filesystem.search", False)])
        self.assertEqual(window.results.get_children(), ())
        self.assertEqual(window._hits, {})
        self.assertIn("历史搜索结果", window.result_status.get())


    def test_invalidated_active_search_result_is_discarded(self):
        class DoneFuture:
            def done(self):
                return True

            def result(self):
                return SimpleNamespace(
                    hits=(), total_matches=0, scanned_entries=0, skipped_links=0,
                    errors=(), truncated=False, cancelled=False,
                )

        window = object.__new__(FileWorkspaceWindow)
        window._poll_id = "timer"
        window._active_future = DoneFuture()
        window._active_kind = "search"
        window._active_task_id = "task-1"
        window._active_request = object()
        window._active_cancel = None
        window._active_search_directory_id = 7
        window._invalidated_search_task_ids = {"task-1"}
        window._search_result_directory_id = 7
        window._hits = {"row-1": r"C:\\fixtures\\approved-root\\note.txt"}
        window.results = FakeTree(["row-1"])
        window.result_status = FakeVar()
        window.cancel_button = FakeWidget()
        window.retry_button = FakeWidget()
        window._closing_after_task = False
        window.refresh_plans = lambda: None

        window._poll()

        self.assertEqual(window.results.get_children(), ())
        self.assertEqual(window._hits, {})
        self.assertIsNone(window._search_result_directory_id)
        self.assertIn("已清除", window.result_status.get())
        self.assertIn("审计记录仍保留", window.result_status.get())


class DirectoryPermissionDialogTests(unittest.TestCase):
    def test_form_defaults_all_permissions_off_and_selection_is_independent(self):
        class FakeTop:
            def title(self, *_args):
                pass

            def geometry(self, *_args):
                pass

            def minsize(self, *_args):
                pass

            def transient(self, *_args):
                pass

            def protocol(self, *_args):
                pass

            def grab_set(self):
                pass

            def wait_window(self):
                pass

            def destroy(self):
                pass

        class FakeParent:
            def winfo_toplevel(self):
                return self

        class FakeContainer(FakeWidget):
            pass

        top = FakeTop()
        parent = FakeParent()
        with (
            patch("super_brain.file_gui.tk.Toplevel", return_value=top),
            patch("super_brain.file_gui.tk.BooleanVar",
                  side_effect=lambda **kwargs: FakeVar(kwargs.get("value", False))),
            patch("super_brain.file_gui.ttk.Frame", side_effect=lambda *_a, **_k: FakeContainer()),
            patch("super_brain.file_gui.ttk.Label", side_effect=lambda *_a, **_k: FakeContainer()),
            patch("super_brain.file_gui.ttk.Checkbutton", side_effect=lambda *_a, **_k: FakeContainer()),
            patch("super_brain.file_gui.ttk.Button", side_effect=lambda *_a, **_k: FakeContainer()),
        ):
            dialog = _DirectoryPermissionDialog(parent, r"C:\\fixtures\\approved-root")

        self.assertFalse(dialog.allow_search.get())
        self.assertFalse(dialog.allow_rename.get())
        self.assertFalse(dialog.allow_open_directory.get())
        dialog.allow_search.set(True)
        dialog._accept()
        self.assertEqual(dialog.result, {
            "allow_search": True,
            "allow_rename": False,
            "allow_open_directory": False,
        })


class ClipboardFeedbackRegressionTests(unittest.TestCase):
    def make_window(self):
        window = object.__new__(AutomationCenterWindow)
        window._clipboard_preview = None
        window._clipboard_generation = 0
        window._clipboard_render_after = None
        window._active_kind = None
        window._active_future = None
        window._active_meta = {}
        window.window = SimpleNamespace(after_cancel=lambda _token: None)
        window.clipboard_text = FakeText("SENSITIVE PREVIEW; never persisted")
        window.write_clipboard_button = FakeWidget()
        window.clipboard_info = FakeVar()
        return window

    def test_success_feedback_survives_preview_clear(self):
        window = self.make_window()
        window._finish_successful_future(
            "clipboard_write", {},
            SimpleNamespace(succeeded=True, category="written"),
        )

        self.assertEqual(window.clipboard_text.content, "")
        self.assertIn("成功", window.clipboard_info.get())
        self.assertNotIn("SENSITIVE PREVIEW", window.clipboard_info.get())

    def test_failure_feedback_survives_preview_clear(self):
        window = self.make_window()
        window.store = SimpleNamespace(
            get_task=lambda _task_id: {"result_json": '{"category":"write_failed"}'},
        )

        window._finish_failed_future(
            "clipboard_write", {"task_id": "isolated-task"}, RuntimeError("write failed"),
        )

        self.assertEqual(window.clipboard_text.content, "")
        self.assertIn("写回未完成", window.clipboard_info.get())
        self.assertNotIn("SENSITIVE PREVIEW", window.clipboard_info.get())


class ThemePreferenceRegressionTests(unittest.TestCase):
    def test_theme_can_be_persisted_dark_and_restored_light(self):
        from super_brain.ui_preferences import (
            DEFAULT_PREFERENCES, load_preferences, preferences_path, save_preferences,
        )

        with tempfile.TemporaryDirectory() as temp_dir:
            preference_file = preferences_path(Path(temp_dir))
            window = object.__new__(SettingsCenterWindow)
            window._preferences = DEFAULT_PREFERENCES

            def persist(preferences):
                save_preferences(preference_file, preferences)
                return True

            window.on_preferences_change = persist
            window.refresh_state = lambda: None
            window._change_preference("theme", FakeVar("深色"))
            dark, notice = load_preferences(preference_file)
            self.assertIsNone(notice)
            self.assertEqual(dark.theme, "dark")

            window._preferences = dark
            window._change_preference("theme", FakeVar("浅色"))
            light, notice = load_preferences(preference_file)
            self.assertIsNone(notice)
            self.assertEqual(light.theme, "light")


if __name__ == "__main__":
    unittest.main()
