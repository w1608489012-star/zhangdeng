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
        window.rename_preview_button.focus_set()
        root.update()
        canvas_top = window.page_canvas.canvasy(0)
        control_top = window.page_canvas.canvasy(
            window.rename_preview_button.winfo_rooty() - window.page_canvas.winfo_rooty(),
        )
        assert control_top >= canvas_top - 1
        assert control_top + window.rename_preview_button.winfo_height() <= (
            canvas_top + window.page_canvas.winfo_height() + 1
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
