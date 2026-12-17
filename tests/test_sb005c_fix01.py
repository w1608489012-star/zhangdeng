from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest.mock import patch

from super_brain.automation_gui import AutomationCenterWindow
from super_brain.clipboard import ClipboardTransformResult, make_snapshot
from super_brain.automation import execute_clipboard_request_and_audit


class Variable:
    def __init__(self, value):
        self.value = value

    def get(self):
        return self.value

    def set(self, value):
        self.value = value


class Button:
    def __init__(self):
        self.state = "normal"

    def configure(self, **options):
        self.state = options.get("state", self.state)


class Text:
    def __init__(self):
        self.value = "old secret preview"

    def configure(self, **_options):
        pass

    def delete(self, *_args):
        self.value = ""


class Future:
    def __init__(self):
        self.cancelled = False

    def cancel(self):
        self.cancelled = True
        return True


class SB005CFix01Tests(unittest.TestCase):
    def make_gui(self, *, preview=True, active_kind=None):
        gui = object.__new__(AutomationCenterWindow)
        gui.newline_var = Variable(True)
        gui.trim_var = Variable(True)
        gui.trailing_var = Variable(False)
        gui.collapse_blank_var = Variable(False)
        gui.dedupe_var = Variable(False)
        gui.tabs_var = Variable(False)
        gui.tab_width_var = Variable("4")
        gui.format_json_var = Variable(False)
        gui.case_var = Variable("none")
        gui.clipboard_order_var = Variable("")
        gui._clipboard_preview = None
        if preview:
            operations = gui._clipboard_operations()
            gui._clipboard_preview = SimpleNamespace(
                task_id="pending-preview", operations=operations,
                transformed_text="old transformed data",
            )
        gui._clipboard_generation = 3
        gui._clipboard_render_after = None
        gui._active_kind = active_kind
        gui._active_future = Future() if active_kind else None
        gui._active_meta = {"generation": 3, "private": "in-memory only"} if active_kind else {}
        gui._closed = False
        gui.window = object()
        gui.status_var = Variable("ready")
        gui.clipboard_info = Variable("preview ready")
        gui.clipboard_text = Text()
        gui.write_clipboard_button = Button()
        gui.store = SimpleNamespace(database_path="unused.sqlite3")
        gui.tasks = SimpleNamespace(sample_interval_seconds=10)
        gui.clipboard = object()
        gui.approvals = []
        gui.clipboard_tasks = SimpleNamespace(
            approve_preview=lambda item, user_confirmed: (
                gui.approvals.append((item, user_confirmed))
                or (SimpleNamespace(task_id="pending-preview") if user_confirmed else None)
            ),
        )
        gui.scheduled = []
        gui._start_future = lambda kind, function, *args, meta=None: gui.scheduled.append(
            (kind, function, args, meta),
        )
        return gui

    def test_valid_option_change_clears_preview_text_and_approval(self):
        gui = self.make_gui()
        previous = gui._clipboard_preview
        gui.trim_var.set(False)
        gui._update_clipboard_order_text()
        self.assertIsNone(gui._clipboard_preview)
        self.assertEqual(gui.clipboard_text.value, "")
        self.assertEqual(gui.write_clipboard_button.state, "disabled")
        self.assertEqual(gui.approvals, [(previous, False)])
        self.assertEqual(gui._clipboard_generation, 4)

    def test_incompatible_selection_cannot_approve_or_schedule_old_preview(self):
        gui = self.make_gui()
        gui.trim_var.set(False)
        gui.format_json_var.set(True)
        with patch("super_brain.automation_gui.messagebox.askyesno", return_value=True), \
             patch("super_brain.automation_gui.messagebox.showwarning"), \
             patch("super_brain.automation_gui.messagebox.showerror"):
            gui.write_clipboard()
        self.assertFalse(any(approved for _, approved in gui.approvals))
        self.assertEqual(gui.scheduled, [])
        self.assertIsNone(gui._clipboard_preview)
        self.assertEqual(gui.write_clipboard_button.state, "disabled")

    def test_option_change_cancels_read_and_transform_and_discards_late_results(self):
        for active_kind in ("clipboard_read", "clipboard_transform"):
            with self.subTest(active_kind=active_kind):
                gui = self.make_gui(preview=False, active_kind=active_kind)
                future = gui._active_future
                old_meta = dict(gui._active_meta)
                gui.tabs_var.set(True)
                gui._update_clipboard_order_text()
                self.assertTrue(future.cancelled)
                self.assertIsNone(gui._active_future)
                self.assertIsNone(gui._active_kind)
                self.assertEqual(gui._clipboard_generation, 4)
                result = (
                    make_snapshot("late clipboard read") if active_kind == "clipboard_read"
                    else ClipboardTransformResult((), "digest", "late result")
                )
                with patch.object(gui, "_show_clipboard_preview") as show_preview, \
                     patch.object(gui, "_start_future") as start_future:
                    gui._finish_successful_future(
                        active_kind, old_meta, result,
                    )
                show_preview.assert_not_called()
                start_future.assert_not_called()

    def test_write_revalidates_plan_before_approval_even_without_callback(self):
        gui = self.make_gui()
        gui.trim_var.set(False)
        gui.format_json_var.set(True)
        with patch("super_brain.automation_gui.messagebox.askyesno", return_value=True), \
             patch("super_brain.automation_gui.messagebox.showwarning"):
            gui.write_clipboard()
        self.assertFalse(any(approved for _, approved in gui.approvals))
        self.assertEqual(gui.scheduled, [])

    def test_unchanged_preview_still_uses_existing_one_shot_write_flow(self):
        gui = self.make_gui()
        request = SimpleNamespace(task_id="pending-preview")
        gui.clipboard_tasks.approve_preview = lambda _preview, user_confirmed: (
            gui.approvals.append(user_confirmed) or request
        )
        with patch("super_brain.automation_gui.messagebox.askyesno", return_value=True):
            gui.write_clipboard()
        self.assertEqual(gui.approvals, [True])
        self.assertEqual(len(gui.scheduled), 1)
        kind, function, args, meta = gui.scheduled[0]
        self.assertEqual(kind, "clipboard_write")
        self.assertIs(function, execute_clipboard_request_and_audit)
        self.assertEqual(meta, {"task_id": "pending-preview"})
        self.assertIsNone(gui._clipboard_preview)
        self.assertEqual(gui.write_clipboard_button.state, "disabled")


if __name__ == "__main__":
    unittest.main()
