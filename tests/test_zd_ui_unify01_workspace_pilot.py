from __future__ import annotations

from types import SimpleNamespace

import tkinter as tk
from tkinter import ttk

import pytest

from super_brain import app as app_module
from super_brain import automation_gui
from super_brain.automation_gui import AutomationCenterWindow
from super_brain.ui_preferences import UIPreferences, apply_preferences


def _new_root():
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"Tk display initialization is unavailable: {exc}")
    root.geometry("820x620+0+0")
    return root


def test_workspace_form_uses_full_width_rows_and_long_text_scrollbars():
    root = _new_root()
    try:
        apply_preferences(ttk.Style(root), root, UIPreferences(theme="light"))
        window = tk.Toplevel(root)
        window.geometry("820x620+0+0")
        center = AutomationCenterWindow.__new__(AutomationCenterWindow)
        center.parent = root
        center.window = window
        center.workspace_tab = ttk.Frame(window, padding=8)
        center.workspace_tab.pack(fill="both", expand=True)
        center._workspace_ids = []
        center._workspace_items = []
        center._current_workspace_run_id = None
        center.status_var = tk.StringVar(master=root, value="就绪")
        center.workspaces = SimpleNamespace(list_workspaces=lambda: [])
        center.store = SimpleNamespace(
            workspace_run=lambda _run_id: None,
            workspace_runs=lambda *_args, **_kwargs: [],
        )
        center._build_workspace_tab()
        center.refresh_workspaces()
        center.refresh_recent_run()
        root.update_idletasks()
        root.update()

        assert center.workspace_name_entry.winfo_width() > 300
        assert center.workspace_description_entry.winfo_width() > 300
        assert center.workspace_name_entry.winfo_rooty() != center.workspace_description_entry.winfo_rooty()
        assert center.workspace_list.cget("xscrollcommand")
        assert center.workspace_item_list.cget("xscrollcommand")
        assert center.workspace_empty_label.winfo_ismapped()
        assert center.workspace_items_empty_label.winfo_ismapped()
        assert center.run_empty_label.winfo_ismapped()
        tab_bottom = center.workspace_tab.winfo_rooty() + center.workspace_tab.winfo_height()
        label_bottom = center.run_empty_label.winfo_rooty() + center.run_empty_label.winfo_height()
        assert label_bottom <= tab_bottom
    finally:
        root.destroy()


def test_switching_workspace_keeps_draft_when_discard_is_declined(monkeypatch):
    root = _new_root()
    try:
        window = AutomationCenterWindow.__new__(AutomationCenterWindow)
        window.window = root
        window._workspace_ids = ["saved-current", "saved-next"]
        window.workspace_list = tk.Listbox(root)
        window.workspace_list.pack()
        window.workspace_list.insert(tk.END, "已保存工作空间")
        window.workspace_list.insert(tk.END, "另一个工作空间")
        window.workspace_list.selection_set(1)
        window.workspace_name = tk.StringVar(master=root, value="尚未保存的名称")
        window.workspace_description = tk.StringVar(master=root, value="编辑中的说明")
        window._workspace_items = [("application", 7)]
        window._loaded_workspace_id = "saved-current"
        window._workspace_saved_snapshot = ("原名称", "原说明", ())
        window._update_workspace_action_states = lambda: None
        monkeypatch.setattr(automation_gui.messagebox, "askyesno", lambda *a, **k: False)

        loaded = window.load_selected_workspace()

        assert loaded is False
        assert window.selected_workspace_id() == "saved-current"
        assert window.workspace_name.get() == "尚未保存的名称"
        assert window.workspace_description.get() == "编辑中的说明"
        assert window._workspace_items == [("application", 7)]
    finally:
        root.destroy()


def test_confirmed_workspace_switch_loads_the_selected_saved_values(monkeypatch):
    root = _new_root()
    try:
        window = AutomationCenterWindow.__new__(AutomationCenterWindow)
        window.window = root
        window._workspace_ids = ["saved-current", "saved-next"]
        window.workspace_list = tk.Listbox(root)
        window.workspace_list.insert(tk.END, "已保存工作空间")
        window.workspace_list.insert(tk.END, "下一个工作空间")
        window.workspace_list.selection_set(1)
        window.workspace_name = tk.StringVar(master=root, value="未保存草稿")
        window.workspace_description = tk.StringVar(master=root, value="草稿说明")
        window._workspace_items = []
        window._loaded_workspace_id = "saved-current"
        window._workspace_saved_snapshot = ("已保存名称", "已保存说明", ())
        window._update_workspace_action_states = lambda: None
        window._render_workspace_items = lambda: None
        window.refresh_recent_run = lambda: None
        window.store = SimpleNamespace(
            workspace=lambda _workspace_id: {
                "name": "下一个已保存工作空间", "description": "来自合成服务的说明",
            },
            workspace_items=lambda _workspace_id: (),
        )
        monkeypatch.setattr(automation_gui.messagebox, "askyesno", lambda *a, **k: True)

        loaded = window.load_selected_workspace()

        assert loaded is True
        assert window._loaded_workspace_id == "saved-next"
        assert window.workspace_name.get() == "下一个已保存工作空间"
        assert window.workspace_description.get() == "来自合成服务的说明"
        assert not window._workspace_draft_is_dirty()
    finally:
        root.destroy()


class _FakeWindow:
    def __init__(self):
        self.destroyed = False

    def destroy(self):
        self.destroyed = True


class _FocusTarget:
    def __init__(self):
        self.focused = False

    def winfo_exists(self):
        return True

    def focus_set(self):
        self.focused = True


class _FakeParent(_FocusTarget):
    def after_idle(self, callback):
        self.callback = callback


def _close_stub():
    window = AutomationCenterWindow.__new__(AutomationCenterWindow)
    window._closed = False
    window.window = _FakeWindow()
    window.parent = _FakeParent()
    window._return_focus_widget = _FocusTarget()
    window._workspace_items = []
    window.workspace_name = SimpleNamespace(get=lambda: "")
    window.workspace_description = SimpleNamespace(get=lambda: "")
    window._workspace_saved_snapshot = ("", "", ())
    window._workspace_preview_dialog = None
    window._workspace_preview = None
    window._active_kind = None
    window._clipboard_preview = None
    window._clipboard_render_after = None
    window._active_future = None
    window._poll_id = None
    return window


def test_closing_workspace_restores_the_original_focus_target():
    window = _close_stub()

    window.close()

    assert window._closed
    assert window.window.destroyed
    window.parent.callback()
    assert window._return_focus_widget.focused


def test_real_tk_workspace_focus_returns_to_originating_entry():
    root = _new_root()
    try:
        origin = ttk.Entry(root)
        origin.pack(padx=12, pady=12)
        root.update()
        origin.focus_force()
        root.update()
        assert root.focus_get() is origin

        workspace = tk.Toplevel(root)
        workspace.transient(root)
        workspace.geometry("360x180+20+20")
        workspace.update()
        workspace.focus_force()
        root.update()
        assert workspace.focus_get() is not origin

        center = AutomationCenterWindow.__new__(AutomationCenterWindow)
        center.parent = root
        center._return_focus_widget = origin
        center._restore_parent_focus()
        root.update()

        assert root.focus_get() is origin
    finally:
        root.destroy()


def test_cancelled_close_keeps_unsaved_workspace_draft_and_window(monkeypatch):
    window = _close_stub()
    window.workspace_name = SimpleNamespace(get=lambda: "未保存编辑")
    window._workspace_saved_snapshot = ("已保存值", "", ())
    monkeypatch.setattr(automation_gui.messagebox, "askyesno", lambda *a, **k: False)

    window.close()

    assert not window._closed
    assert not window.window.destroyed


def test_application_exit_stops_before_shutdown_when_workspace_close_is_cancelled():
    app = app_module.SuperBrainApp.__new__(app_module.SuperBrainApp)
    app._closing = False
    app._automation_window = SimpleNamespace(confirm_close_for_app=lambda: False)

    app.close()

    assert app._closing is False
