"""Real Tk/ttk structural and callback checks for the HOME-LOOP01 sample."""

from pathlib import Path
from unittest.mock import Mock, call
import tkinter as tk
from tkinter import ttk

import pytest

from super_brain import app as app_module
from super_brain.s1_ui_theme import contrast_ratio, tokens_for_theme
from super_brain.ui_preferences import UIPreferences, apply_preferences


def _build_isolated_home(theme="light"):
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"Tk display initialization is unavailable: {exc}")
    root.geometry("1366x768+0+0")
    try:
        root.attributes("-alpha", 0.0)
    except tk.TclError:
        pass

    app = app_module.SuperBrainApp.__new__(app_module.SuperBrainApp)
    app.root = root
    app.ui_preferences = UIPreferences(theme=theme, density="standard")
    app._ui_preferences_notice = None
    app._quick_control_panel = None
    callbacks = (
        "_show_monitor_home", "open_trends", "open_automation_center",
        "open_skills_center", "open_settings_center", "open_quick_command_center",
        "open_quick_control_panel", "open_feature_navigation", "open_scenario_center",
        "open_file_workspace", "open_window_center", "open_proactive_coordination",
        "open_device_profile", "open_health_records", "toggle_monitoring", "close",
    )
    for name in callbacks:
        setattr(app, name, Mock())
    # _build_widgets creates actual Tk widgets but performs no business action or data access.
    app._build_widgets(Path.cwd() / "synthetic-home-loop01")
    apply_preferences(ttk.Style(root), root, app.ui_preferences)
    app._configure_dashboard_styles(ttk.Style(root))
    root.deiconify()
    root.update_idletasks()
    root.update()
    return root, app


def test_home_loop01_restores_original_two_row_composition_at_target_sizes():
    root, app = _build_isolated_home()
    try:
        assert app.dashboard_sidebar.winfo_width() <= 260
        for geometry in ("1366x768+0+0", "1450x800+0+0"):
            root.geometry(geometry)
            root.update_idletasks()
            root.update()
            assert app._dashboard_columns == 2
            assert app.home_device_card.grid_info()["row"] == 1
            assert app.home_device_card.grid_info()["column"] == 0
            assert app.home_runtime_card.grid_info()["row"] == 1
            assert app.home_runtime_card.grid_info()["column"] == 1
            assert app.home_actions_card.grid_info()["row"] == 2
            assert app.home_actions_card.grid_info()["column"] == 0
            assert app.home_history_card.grid_info()["row"] == 2
            assert app.home_history_card.grid_info()["column"] == 1
            assert isinstance(app.home_device_divider, tk.Frame)
            assert app.home_device_divider.winfo_ismapped()
            assert str(app.home_device_divider.cget("takefocus")) == "0"
            assert isinstance(app.home_runtime_divider, tk.Frame)
            assert app.home_runtime_divider.winfo_ismapped()
            assert str(app.home_runtime_divider.cget("takefocus")) == "0"
            assert len(app.dashboard_action_buttons) == 4
            assert [tile.grid_info()["row"] for tile in app.dashboard_action_tiles] == [0, 0, 1, 1]
            assert [tile.grid_info()["column"] for tile in app.dashboard_action_tiles] == [0, 1, 0, 1]
            assert app._dashboard_action_columns == 2
            assert app.dashboard_metric_frame.master is app.home_runtime_card
            assert app._dashboard_metric_columns == 3
            assert app._dashboard_status_columns == 3
            assert [tile.grid_info()["row"] for tile in app.dashboard_metric_tiles] == [0, 0, 0]
            assert [tile.grid_info()["column"] for tile in app.dashboard_metric_tiles] == [0, 1, 2]
            assert all(tile.winfo_width() >= 100 for tile in app.dashboard_metric_tiles)
            assert all(button.winfo_ismapped() and button.winfo_width() > 0
                       for button in app.dashboard_header_buttons)
            assert app.dashboard_canvas.winfo_width() > 0

        root.geometry("900x650+0+0")
        root.update_idletasks()
        root.update()
        # The corrected pack constraint keeps the left navigation narrow enough
        # to preserve the approved two-column overview even at 900x650.
        assert app.dashboard_sidebar.winfo_width() <= 260
        assert app._dashboard_columns == 2
        assert app.home_power_row.winfo_width() >= 100
        assert app.home_sample_tile.winfo_width() >= 100
        assert [card.grid_info()["row"] for card in app._dashboard_cards] == [0, 1, 1, 2, 2]
        assert [card.grid_info()["column"] for card in app._dashboard_cards] == [0, 0, 1, 0, 1]
        assert all(tile.winfo_width() >= 72 for tile in app.dashboard_metric_tiles)
        canvas_width = app.dashboard_canvas.winfo_width()
        expected_action_columns = 2 if canvas_width >= 420 else 1
        expected_metric_columns = 3 if canvas_width >= 560 else 2 if canvas_width >= 420 else 1
        assert app._dashboard_action_columns == expected_action_columns
        assert app._dashboard_metric_columns == expected_metric_columns
        assert app._dashboard_status_columns == 3
        if expected_action_columns == 2:
            assert [tile.grid_info()["row"] for tile in app.dashboard_action_tiles] == [0, 0, 1, 1]
            assert [tile.grid_info()["column"] for tile in app.dashboard_action_tiles] == [0, 1, 0, 1]
        if expected_metric_columns == 3:
            assert [tile.grid_info()["row"] for tile in app.dashboard_metric_tiles] == [0, 0, 0]
            assert [tile.grid_info()["column"] for tile in app.dashboard_metric_tiles] == [0, 1, 2]
        elif expected_metric_columns == 2:
            assert [tile.grid_info()["row"] for tile in app.dashboard_metric_tiles] == [0, 0, 1]
            assert [tile.grid_info()["column"] for tile in app.dashboard_metric_tiles] == [0, 1, 0]
        else:
            assert [tile.grid_info()["row"] for tile in app.dashboard_metric_tiles] == [0, 1, 2]
            assert [tile.grid_info()["column"] for tile in app.dashboard_metric_tiles] == [0, 0, 0]
        assert [tile.grid_info()["row"] for tile in app.dashboard_runtime_status_tiles] == [0, 0, 0]
        assert [tile.grid_info()["column"] for tile in app.dashboard_runtime_status_tiles] == [0, 1, 2]
        canvas_bottom = app.dashboard_canvas.winfo_rooty() + app.dashboard_canvas.winfo_height()
        first_action_bottom = (
            app.dashboard_action_buttons[0].winfo_rooty()
            + app.dashboard_action_buttons[0].winfo_height()
        )
        assert first_action_bottom <= canvas_bottom + 1
        assert app.dashboard_action_descriptions[0].winfo_rooty() + app.dashboard_action_descriptions[0].winfo_height() <= canvas_bottom + 1
        assert app.home_device_summary_frame.winfo_height() >= 48
        assert app.home_device_card.winfo_height() <= 270
        device_summary_bottom = (
            app.home_device_summary_frame.winfo_rooty()
            + app.home_device_summary_frame.winfo_height()
        )
        device_divider_top = app.home_device_divider.winfo_rooty()
        device_divider_bottom = device_divider_top + app.home_device_divider.winfo_height()
        status_group_top = app.home_device_status_frame.winfo_rooty()
        assert device_summary_bottom <= device_divider_top
        assert device_divider_bottom <= status_group_top
        metric_group_bottom = (
            app.dashboard_metric_frame.winfo_rooty()
            + app.dashboard_metric_frame.winfo_height()
        )
        runtime_divider_top = app.home_runtime_divider.winfo_rooty()
        runtime_divider_bottom = runtime_divider_top + app.home_runtime_divider.winfo_height()
        status_group_top = app.dashboard_runtime_status_frame.winfo_rooty()
        assert metric_group_bottom <= runtime_divider_top
        assert runtime_divider_bottom <= status_group_top
        assert app.home_device_divider.winfo_height() == 1
        assert app.home_runtime_divider.winfo_height() == 1

        root.geometry("640x500+0+0")
        root.update_idletasks()
        root.update()
        assert app._dashboard_columns == 1
        assert app.toggle_button.winfo_ismapped()
        assert app.dashboard_canvas.cget("scrollregion")
    finally:
        root.destroy()


def test_home_loop01_routes_command_and_four_actions_to_existing_services():
    root, app = _build_isolated_home()
    try:
        app.command_search_button.invoke()
        assert app.open_quick_command_center.call_count == 1
        app.dashboard_header_buttons[1].invoke()
        app.open_quick_control_panel.assert_called_once_with()
        assert root.bind("<Control-k>")

        for button in app.dashboard_action_buttons:
            button.invoke()
        app.open_automation_center.assert_called_once_with(tab="workspace")
        app.open_skills_center.assert_called_once_with(tab="apps")
        app.open_trends.assert_called_once_with()
        app.open_settings_center.assert_called_once_with()

        app.toggle_button.invoke()
        controls = app.toggle_button.master
        exit_button = next(
            widget for widget in controls.winfo_children()
            if isinstance(widget, ttk.Button) and widget.cget("text") == "退出"
        )
        exit_button.invoke()
        app.toggle_monitoring.assert_called_once_with()
        app.close.assert_called_once_with()
    finally:
        root.destroy()


def test_home_loop01_unknown_values_and_theme_refresh_are_truthful_and_in_place():
    root, app = _build_isolated_home("light")
    try:
        assert app.cpu_var.get() == "等待采样"
        assert app.memory_var.get() == "等待采样"
        assert app.freq_var.get() == "等待采样"
        assert app.power_var.get() == "未知"
        assert app.sample_time_var.get() == ""
        assert app.freshness_var.get() == "等待首次采样"
        assert app.history_empty_label.cget("text") == "暂无已保存异常记录。"
        assert app.home_device_mark.find_all()
        assert app.home_device_mark.cget("background") == tokens_for_theme("light").surface
        style = ttk.Style(root)
        assert str(style.lookup("SB.Home.Inner.TFrame", "relief")) == "flat"
        assert style.lookup("SB.Home.Card.TFrame", "bordercolor") == "#E7ECF3"
        assert app.home_device_divider.cget("background") == "#E7ECF3"
        assert app.home_runtime_divider.cget("background") == "#E7ECF3"
        assert style.lookup("SB.Home.NavActive.TButton", "background") == "#EEF2FC"
        assert style.lookup("SB.Home.Primary.TButton", "background") == "#DDE6FC"
        assert app.toggle_button.cget("style") == "SB.Home.Monitor.TButton"
        assert contrast_ratio("#3657B7", "#EEF2FC") >= 4.5
        assert contrast_ratio("#253247", "#DDE6FC") >= 4.5
        assert not app.reason_label.winfo_manager()
        app.reason_var.set("合成检查：部分采样信息暂不可用。")
        root.update_idletasks()
        assert app.reason_label.winfo_manager() == "pack"
        button_ids = tuple(button.winfo_id() for button in app.dashboard_nav_buttons.values())
        action_ids = tuple(button.winfo_id() for button in app.dashboard_action_buttons)

        root.focus_force()
        app.command_search_button.focus_set()
        root.update()
        before_focus = root.focus_get()
        app.ui_preferences = UIPreferences(theme="dark", density="standard")
        app._apply_ui_preferences()
        root.update_idletasks()
        root.update()

        assert app.dashboard_canvas.cget("background") == tokens_for_theme("dark").window_bg
        assert ttk.Style(root).lookup("SB.Home.Card.TFrame", "background") == tokens_for_theme("dark").surface
        assert app.home_device_divider.cget("background") == "#354155"
        assert app.home_runtime_divider.cget("background") == "#354155"
        assert app.home_device_mark.cget("background") == tokens_for_theme("dark").surface
        assert app.home_device_mark.find_all()
        assert tuple(button.winfo_id() for button in app.dashboard_nav_buttons.values()) == button_ids
        assert tuple(button.winfo_id() for button in app.dashboard_action_buttons) == action_ids
        assert root.focus_get() == before_focus
        assert app.cpu_var.get() == app.memory_var.get() == app.freq_var.get() == "等待采样"
        assert app.power_var.get() == "未知"
        app.sample_time_var.set("最近样本：10:32")
        app.freshness_var.set("实时采样 · 10:32")
        assert app.home_sample_summary_var.get() == "实时 · 10:32"
    finally:
        root.destroy()


def test_home_line01_dividers_stay_one_pixel_in_tk_scaling_simulation():
    root, app = _build_isolated_home()
    try:
        for simulated_scaling in (1.333333, 1.666667, 2.0):
            root.tk.call("tk", "scaling", simulated_scaling)
            root.update_idletasks()
            root.update()
            assert app.home_device_divider.winfo_height() == 1
            assert app.home_runtime_divider.winfo_height() == 1
    finally:
        root.destroy()

