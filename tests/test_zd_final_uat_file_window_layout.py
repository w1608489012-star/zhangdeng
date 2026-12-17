from __future__ import annotations

import inspect
import tkinter as tk

import pytest

from super_brain.app import SuperBrainApp
from super_brain.file_gui import FileWorkspaceWindow


class _EmptyStore:
    def list_file_directories(self):
        return []

    def list_file_operation_plans(self, _limit):
        return []


def _new_file_window():
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"Tk display initialization is unavailable: {exc}")
    root.geometry("900x650+0+0")
    root.update()
    window = FileWorkspaceWindow(root, object(), _EmptyStore(), None)
    window.window.geometry("900x650+0+0")
    root.update()
    return root, window


def test_file_window_filters_fit_minimum_width_and_lower_controls_are_scrollable():
    root, window = _new_file_window()
    try:
        assert window.window.winfo_width() == 900
        for row in window.search_filter_rows + window.rename_input_rows:
            row_width = row.winfo_width()
            assert row_width > 0
            for child in row.winfo_children():
                assert child.winfo_ismapped()
                assert child.winfo_x() + child.winfo_width() <= row_width
        assert sum(
            int(window.results.column(name, "width"))
            for name in ("name", "extension", "size", "modified", "path")
        ) <= window.results.winfo_width() + 2

        root.update_idletasks()
        assert window.page_canvas.yview()[1] < 1.0
        window.page_canvas.yview_moveto(0.0)
        before = window.page_canvas.yview()
        window.search_button.event_generate("<MouseWheel>", delta=-120)
        root.update()
        assert window.page_canvas.yview()[0] > before[0]

        window.page_canvas.yview_moveto(0.0)
        focus_events = []
        window.rename_preview_button.bind(
            "<FocusIn>", lambda event: focus_events.append(event.widget), add="+"
        )
        window.rename_preview_button.focus_set()
        root.update()
        focus_set_changed_widget = root.focus_get() is window.rename_preview_button
        if not focus_events:
            # Tk focus_set() defers FocusIn until the top-level is active. Hosted
            # Windows runners may not activate a Tk window, so deterministically
            # deliver the event to exercise the real bound page-reveal handler.
            window.rename_preview_button.event_generate("<FocusIn>", when="now")
            root.update()
        assert focus_events == [window.rename_preview_button]
        canvas_top = window.page_canvas.canvasy(0)
        control_top = window.page_canvas.canvasy(
            window.rename_preview_button.winfo_rooty() - window.page_canvas.winfo_rooty(),
        )
        assert control_top >= canvas_top - 1
        assert control_top + window.rename_preview_button.winfo_height() <= (
            canvas_top + window.page_canvas.winfo_height() + 1
        ), (
            f"focus_set_changed_widget={focus_set_changed_widget}; "
            f"yview={window.page_canvas.yview()}; "
            f"scrollregion={window.page_canvas.cget('scrollregion')}"
        )
    finally:
        window._destroy()
        root.destroy()


def test_file_window_keeps_treeview_wheel_and_refreshes_canvas_theme():
    root, window = _new_file_window()
    try:
        for index in range(30):
            window.results.insert("", "end", values=(f"合成文件 {index}", ".txt", 1, "", ""))
        root.update()
        page_before = window.page_canvas.yview()
        tree_before = window.results.yview()
        window.results.event_generate("<MouseWheel>", delta=-120)
        root.update()
        assert window.results.yview()[0] > tree_before[0]
        assert window.page_canvas.yview() == pytest.approx(page_before)

        window.apply_theme_background("#123456")
        assert window.page_canvas.cget("background") == "#123456"
        app_sync = inspect.getsource(SuperBrainApp._apply_ui_preferences)
        assert "refresh_file_theme(palette[\"bg\"])" in app_sync
    finally:
        window._destroy()
        root.destroy()


def test_file_window_advanced_filters_are_reachable_and_retain_values():
    root, window = _new_file_window()
    try:
        root.update_idletasks()
        assert not window.advanced_filters_frame.winfo_ismapped()
        window.minimum_size_var.set("128")
        window.after_var.set("2026-01-01T00:00:00+00:00")
        window.advanced_filters_var.set(True)
        window._toggle_advanced_filters()
        root.update_idletasks()
        assert window.advanced_filters_frame.winfo_ismapped()
        assert all(row.winfo_ismapped() for row in (window.advanced_filters_frame.winfo_children()))
        assert window.minimum_size_var.get() == "128"
        assert window.after_var.get() == "2026-01-01T00:00:00+00:00"
        assert window.search_button.cget("style") == "SB.Primary.TButton"
        window.advanced_filters_var.set(False)
        window._toggle_advanced_filters()
        root.update_idletasks()
        assert not window.advanced_filters_frame.winfo_ismapped()
        assert window.minimum_size_var.get() == "128"
    finally:
        window._destroy()
        root.destroy()

