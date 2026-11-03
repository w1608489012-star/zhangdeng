from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
import tkinter as tk
from tkinter import ttk

import pytest

from super_brain import app as app_module
from super_brain.automation_gui import AutomationCenterWindow
from super_brain.settings_gui import SettingsCenterWindow
from super_brain.s1_ui_theme import tokens_for_theme
from super_brain.ui_preferences import UIPreferences, apply_preferences


def _new_root():
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"Tk display initialization is unavailable: {exc}")
    root.geometry("1366x768+0+0")
    root.withdraw()
    return root


def _buttons_below(widget):
    result = []
    for child in widget.winfo_children():
        if isinstance(child, ttk.Button):
            result.append(child)
        result.extend(_buttons_below(child))
    return result


def test_dmax_home_workspace_and_settings_hierarchy_with_real_tk():
    root = _new_root()
    settings = None
    try:
        app = app_module.SuperBrainApp.__new__(app_module.SuperBrainApp)
        app.root = root
        app.ui_preferences = UIPreferences(theme="light", density="standard")
        app._ui_preferences_notice = None
        app._quick_control_panel = None
        app._build_widgets(Path.cwd())
        apply_preferences(ttk.Style(root), root, app.ui_preferences)
        root.update_idletasks()

        assert [button.cget("style") for button in app.dashboard_action_buttons] == [
            "SB.Primary.TButton", "SB.TButton", "SB.TButton", "SB.TButton",
        ]
        assert len({app.cpu_var.get(), app.freq_var.get(), app.memory_var.get(), app.power_var.get()}) == 4
        assert "尚无有效采样" in app.computer_var.get()
        assert "尚未采样" not in app.freshness_var.get()

        center = AutomationCenterWindow.__new__(AutomationCenterWindow)
        center.workspace_tab = ttk.Frame(root)
        center.workspaces = SimpleNamespace(list_workspaces=lambda: [])
        center.store = SimpleNamespace(
            workspace_runs=lambda *args, **kwargs: [],
            workspace_run=lambda _run_id: None,
        )
        center._workspace_ids = []
        center._current_workspace_run_id = None
        center.status_var = tk.StringVar(master=root, value="")
        center.new_workspace = Mock()
        center.copy_workspace = Mock()
        center.toggle_workspace = Mock()
        center.delete_workspace = Mock()
        center.preview_workspace = Mock()
        center.favorite_selected_workspace = Mock()
        center.add_workspace_item = Mock()
        center.remove_workspace_item = Mock()
        center.move_workspace_item = Mock()
        center.save_workspace = Mock()
        center.cancel_workspace_run = Mock()
        center.refresh_recent_run = AutomationCenterWindow.refresh_recent_run.__get__(
            center, AutomationCenterWindow,
        )
        center._build_workspace_tab()
        center.refresh_workspaces()
        center.refresh_recent_run()
        root.update_idletasks()

        assert not center.workspace_list.winfo_manager()
        assert center.workspace_empty_label.winfo_manager()
        assert "还没有工作空间" in center.workspace_empty_label.cget("text")
        assert not center.run_tree.winfo_manager()
        assert center.run_empty_label.winfo_manager()
        assert not center.workspace_item_list.winfo_manager()
        assert center.workspace_items_empty_label.winfo_manager()
        action_labels = {
            button.cget("text") for button in _buttons_below(center.workspace_actions)
        }
        assert action_labels == {"新建", "复制", "启用 / 停用", "删除配置"}
        assert center.workspace_preview_button.cget("style") == "SB.Primary.TButton"
        assert center.workspace_items_empty_label.winfo_manager()

        center.workspaces.list_workspaces = lambda: [{
            "workspace_id": "synthetic-workspace",
            "name": "合成示例：工作空间",
            "description": "仅用于界面结构核验。",
            "enabled": True,
            "items": [],
        }]
        center.store.workspace = lambda _workspace_id: {
            "workspace_id": "synthetic-workspace",
            "name": "合成示例：工作空间",
            "description": "仅用于界面结构核验。",
        }
        center.store.workspace_items = lambda _workspace_id: []
        center.refresh_workspaces(select_id="synthetic-workspace")
        root.update_idletasks()
        assert center.workspace_list.winfo_manager()
        assert center.workspace_list.cget("height") == 1
        assert center.workspace_name.get() == "合成示例：工作空间"
        assert center.workspace_items_empty_label.winfo_manager()
        assert "没有执行记录" in center.run_empty_label.cget("text")

        settings_values = [UIPreferences(theme="light", density="standard")]
        settings = SettingsCenterWindow(
            root,
            on_navigate=lambda _route: None,
            status_provider=lambda: {},
            preferences_provider=lambda: (settings_values[0], None),
        )
        root.update_idletasks()
        assert settings.search_entry.winfo_exists()
        assert settings.search_entry.winfo_width() > 0
        rows = settings._row_frame.winfo_children()
        assert rows
        assert all(not isinstance(row, ttk.Separator) for row in rows)
        assert settings.window.cget("background") == tokens_for_theme("light").window_bg

        settings_values[0] = UIPreferences(theme="dark", density="standard")
        settings.refresh_state(redraw=False)
        root.update_idletasks()
        assert settings.window.cget("background") == tokens_for_theme("dark").window_bg
        assert settings.search_entry.winfo_exists()
    finally:
        if settings is not None:
            settings.close()
        root.destroy()



def test_tk_scaling_simulation_keeps_primary_home_controls_reachable():
    root = _new_root()
    try:
        app = app_module.SuperBrainApp.__new__(app_module.SuperBrainApp)
        app.root = root
        app.ui_preferences = UIPreferences(theme="light", density="standard")
        app._ui_preferences_notice = None
        app._quick_control_panel = None
        app._build_widgets(Path.cwd())
        apply_preferences(ttk.Style(root), root, app.ui_preferences)
        root.deiconify()

        for scale in (1.0, 1.25, 1.5):
            root.tk.call("tk", "scaling", scale)
            root.geometry("863x620+0+0")
            root.update_idletasks()
            root.update()
            frame_width = app.dashboard_header_actions_frame.winfo_width()
            assert frame_width > 0
            for button in app.dashboard_header_buttons:
                assert button.winfo_ismapped()
                assert button.winfo_width() > 0
                assert 0 <= button.winfo_x()
                assert button.winfo_x() + button.winfo_width() <= frame_width
            assert app.toggle_button.winfo_ismapped()
            assert app.toggle_button.winfo_width() > 0
    finally:
        root.destroy()

