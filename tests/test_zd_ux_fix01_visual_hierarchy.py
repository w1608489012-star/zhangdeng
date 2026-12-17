from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, call
import tkinter as tk
from tkinter import ttk

import pytest

from super_brain import app as app_module
from super_brain.automation_gui import AutomationCenterWindow
from super_brain.settings_gui import SettingsCenterWindow
from super_brain.s1_ui_theme import tokens_for_theme
from super_brain.ui_preferences import UIPreferences, apply_preferences
from super_brain.workflow_gui import WorkflowCenterWindow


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


def _walk_widgets(widget):
    yield widget
    for child in widget.winfo_children():
        yield from _walk_widgets(child)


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
            "SB.Home.Primary.TButton", "SB.Home.Action.TButton",
            "SB.Home.Action.TButton", "SB.Home.Action.TButton",
        ]
        assert {app.cpu_var.get(), app.freq_var.get(), app.memory_var.get()} == {"等待采样"}
        assert app.power_var.get() == "未知"
        assert "有效采样后显示" in app.computer_var.get()
        assert "尚未采样" not in app.freshness_var.get()
        assert set(app.dashboard_nav_buttons) == {"home", "device", "workspace", "apps", "settings"}
        assert app.dashboard_nav_buttons["home"].cget("style") == "SB.Home.NavActive.TButton"
        assert app.history_empty_label.winfo_manager() == "pack"
        assert not app.history_list.winfo_manager()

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
        assert "还没有已保存的工作空间" in center.workspace_empty_label.cget("text")
        assert not center.run_tree.winfo_manager()
        assert center.run_empty_label.winfo_manager()
        assert not center.workspace_item_list.winfo_manager()
        assert center.workspace_items_empty_label.winfo_manager()
        action_labels = {
            button.cget("text") for button in _buttons_below(center.workspace_actions)
        }
        assert action_labels == {"新建", "复制", "启用 / 停用", "删除配置"}
        assert center.workspace_preview_button.cget("style") == "SB.Primary.TButton"
        assert center.workspace_manage_buttons["复制"].instate(["disabled"])
        assert center.workspace_preview_button.instate(["disabled"])
        assert center.workspace_favorite_button.instate(["disabled"])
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
        assert not center.workspace_manage_buttons["复制"].instate(["disabled"])
        assert not center.workspace_preview_button.instate(["disabled"])
        assert not center.workspace_favorite_button.instate(["disabled"])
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


def test_home_routes_unknown_states_and_theme_refresh_with_real_tk():
    root = _new_root()
    try:
        app = app_module.SuperBrainApp.__new__(app_module.SuperBrainApp)
        app.root = root
        app.ui_preferences = UIPreferences(theme="light", density="standard")
        app._ui_preferences_notice = None
        app._quick_control_panel = None
        callbacks = (
            "_show_monitor_home", "open_trends", "open_automation_center",
            "open_skills_center", "open_settings_center", "open_quick_command_center",
            "open_quick_control_panel", "open_feature_navigation", "open_scenario_center",
            "open_file_workspace", "open_window_center", "open_proactive_coordination",
            "toggle_monitoring", "close",
        )
        for name in callbacks:
            setattr(app, name, Mock())
        app._build_widgets(Path.cwd())
        apply_preferences(ttk.Style(root), root, app.ui_preferences)
        root.geometry("1366x768+0+0")
        root.deiconify()
        root.update_idletasks()
        root.update()

        assert tuple(button.cget("text") for button in app.dashboard_nav_buttons.values()) == (
            "⌂   工作台", "▣   设备监测", "▤   工作空间",
            "▦   应用与权限", "⚙   设置与状态",
        )
        assert all(button.winfo_ismapped() and button.winfo_width() > 0
                   for button in app.dashboard_nav_buttons.values())
        assert app.dashboard_nav_buttons["home"].cget("style") == "SB.Home.NavActive.TButton"
        assert app.cpu_var.get() == app.freq_var.get() == app.memory_var.get() == "等待采样"
        assert app.power_var.get() == "未知"
        assert app.status_var.get() == "监测已暂停"
        assert app.history_empty_label.winfo_ismapped()
        assert not app.history_list.winfo_ismapped()
        assert root.bind("<Control-k>")

        app.dashboard_nav_buttons["home"].invoke()
        app.dashboard_nav_buttons["device"].invoke()
        app.dashboard_nav_buttons["workspace"].invoke()
        app.dashboard_nav_buttons["apps"].invoke()
        app.dashboard_nav_buttons["settings"].invoke()
        app.dashboard_header_buttons[0].invoke()
        app.dashboard_header_buttons[1].invoke()
        app.dashboard_all_features_button.invoke()
        app.dashboard_scenario_button.invoke()
        app.dashboard_action_buttons[0].invoke()
        app.dashboard_action_buttons[1].invoke()
        app.dashboard_action_buttons[2].invoke()
        app.dashboard_action_buttons[3].invoke()
        app.toggle_button.invoke()

        assert app.open_trends.call_count == 2
        assert app.open_automation_center.call_count == 2
        assert app.open_automation_center.call_args_list == [
            call(tab="workspace"), call(tab="workspace"),
        ]
        assert app.open_skills_center.call_count == 2
        assert app.open_skills_center.call_args_list == [call(tab="apps"), call(tab="apps")]
        assert app.open_settings_center.call_count == 2
        app.open_quick_command_center.assert_called_once_with()
        app.open_quick_control_panel.assert_called_once_with()
        app.open_feature_navigation.assert_called_once_with()
        app.open_scenario_center.assert_called_once_with()
        app.open_file_workspace.assert_not_called()
        app.open_window_center.assert_not_called()
        app.toggle_monitoring.assert_called_once_with()
        app.open_quick_command_center.reset_mock()
        root.focus_force()
        root.update()
        root.event_generate("<Control-k>")
        root.update()
        app.open_quick_command_center.assert_called_once_with()

        for theme in ("light", "dark"):
            app.ui_preferences = UIPreferences(theme=theme, density="standard")
            apply_preferences(ttk.Style(root), root, app.ui_preferences)
            app._configure_dashboard_styles(ttk.Style(root))
            palette = app_module.ui_palette(app.ui_preferences)
            app.dashboard_canvas.configure(background=palette["bg"])
            app.history_list.configure(**app._history_list_theme_options())
            root.update_idletasks()
            assert app.dashboard_canvas.cget("background") == palette["bg"]
            assert ttk.Style(root).lookup("SB.Home.PageTitle.TLabel", "foreground") == palette["fg"]
            assert ttk.Style(root).lookup("SB.Home.Card.TFrame", "background") == palette["surface"]
            metric_surface = ttk.Style(root).lookup("SB.Home.Metric.TFrame", "background")
            assert metric_surface
            assert ttk.Style(root).lookup("SB.Home.MetricLabel.TLabel", "background") == metric_surface
            assert ttk.Style(root).lookup("SB.Home.MetricValue.TLabel", "background") == metric_surface

        for geometry in ("900x650+0+0", "863x620+0+0"):
            root.geometry(geometry)
            root.update_idletasks()
            root.update()
            assert all(button.winfo_ismapped() for button in app.dashboard_nav_buttons.values())
            assert all(button.winfo_ismapped() for button in app.dashboard_header_buttons)
            assert app.toggle_button.winfo_ismapped()
            assert app.dashboard_canvas.winfo_width() > 0
            assert app.dashboard_canvas.cget("scrollregion")
    finally:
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


def test_inline_pages_use_shared_titles_and_permissions_tabs_show_empty_states():
    root = _new_root()
    app = app_module.SuperBrainApp.__new__(app_module.SuperBrainApp)
    app.root = root
    app.ui_preferences = UIPreferences()
    app._simple_windows = {}
    app._skills_window = None
    app._skills_refresh_callback = None
    app._skills_navigation_callback = None
    app.task_service = SimpleNamespace(
        skills=SimpleNamespace(list=lambda: []),
        set_skill_enabled=Mock(),
    )
    app.store = SimpleNamespace(
        latest_device_facts=lambda: [],
        device_fact_history=lambda: [],
        diagnostic_records=lambda *_args: [],
        health_cases=lambda: [],
        health_notes=lambda *_args: [],
        case_occurrences=lambda *_args: [],
        application_targets=lambda: [],
        list_tasks=lambda *_args: [],
        permission_audit=lambda *_args: [],
    )
    apply_preferences(ttk.Style(root), root, UIPreferences())
    try:
        app.open_device_profile()
        app.open_health_records()
        app.open_skills_center(tab="apps")
        root.update_idletasks()

        health_window = app._simple_windows["health_records"]
        health_frame = next(
            widget for widget in health_window.winfo_children()
            if isinstance(widget, ttk.Frame)
        )
        health_toolbar = health_frame.winfo_children()[-1]
        action_rows = health_toolbar.winfo_children()
        expected_action_rows = (
            ["新建人工记录", "添加处理动作", "添加观察记录", "添加处理结果"],
            ["添加待确认问题", "确认单个问题", "标记为已解决", "刷新"],
        )
        assert len(action_rows) == len(expected_action_rows)
        for row, expected_labels in zip(action_rows, expected_action_rows):
            buttons = [widget for widget in row.winfo_children() if isinstance(widget, ttk.Button)]
            assert [button.cget("text") for button in buttons] == expected_labels

        for window, title in (
            (app._simple_windows["device_profile"], "设备档案中心"),
            (app._simple_windows["health_records"], "故障与健康记录"),
        ):
            matches = [
                widget for widget in _walk_widgets(window)
                if isinstance(widget, ttk.Label) and widget.cget("text") == title
            ]
            assert len(matches) == 1
            assert matches[0].cget("style") == "SB.PageTitle.TLabel"

        skills_window = app._skills_window
        assert skills_window is not None
        empty_states = {
            widget.cget("text"): widget
            for widget in _walk_widgets(skills_window)
            if isinstance(widget, ttk.Label)
            and widget.cget("text") in {
                "暂无可用技能记录。",
                "还没有登记应用。选择“登记应用路径”后，授权状态会显示在这里。",
                "暂无任务执行记录。",
            }
        }
        assert set(empty_states) == {
            "暂无可用技能记录。",
            "还没有登记应用。选择“登记应用路径”后，授权状态会显示在这里。",
            "暂无任务执行记录。",
        }
        assert all(widget.winfo_manager() == "pack" for widget in empty_states.values())
        for empty_label in empty_states.values():
            list_siblings = [
                sibling for sibling in empty_label.master.winfo_children()
                if isinstance(sibling, tk.Listbox)
            ]
            assert len(list_siblings) == 1
            assert list_siblings[0].winfo_manager() == ""
    finally:
        root.destroy()


def test_health_record_action_buttons_fit_visible_900px_window():
    root = _new_root()
    app = app_module.SuperBrainApp.__new__(app_module.SuperBrainApp)
    app.root = root
    app._simple_windows = {}
    app.store = SimpleNamespace(
        health_cases=lambda: [],
        health_notes=lambda *_args: [],
        case_occurrences=lambda *_args: [],
        diagnostic_records=lambda *_args: [],
    )
    apply_preferences(ttk.Style(root), root, UIPreferences())
    try:
        root.deiconify()
        app.open_health_records()
        window = app._simple_windows["health_records"]
        window.geometry("900x650+20+20")
        window.lift()
        window.wait_visibility()
        root.update()
        root.update_idletasks()

        assert window.winfo_ismapped()
        frame = next(widget for widget in window.winfo_children() if isinstance(widget, ttk.Frame))
        toolbar = frame.winfo_children()[-1]
        rows = toolbar.winfo_children()
        expected_action_rows = (
            ["新建人工记录", "添加处理动作", "添加观察记录", "添加处理结果"],
            ["添加待确认问题", "确认单个问题", "标记为已解决", "刷新"],
        )
        assert len(rows) == len(expected_action_rows)
        for row, expected_labels in zip(rows, expected_action_rows):
            buttons = [widget for widget in row.winfo_children() if isinstance(widget, ttk.Button)]
            assert [button.cget("text") for button in buttons] == expected_labels
            assert row.winfo_ismapped(), [
                (type(widget).__name__, widget.winfo_manager(), widget.winfo_ismapped(),
                 widget.winfo_width(), widget.winfo_height(),
                 widget.winfo_reqwidth(), widget.winfo_reqheight())
                for widget in (window, frame, toolbar, row)
            ]
            assert row.winfo_width() > 0
            assert all(button.winfo_ismapped() for button in buttons)
            assert all(button.winfo_x() + button.winfo_width() <= row.winfo_width() for button in buttons)
    finally:
        root.destroy()


def test_workflow_center_shows_explanatory_empty_states_with_real_tk():
    root = _new_root()

    class EmptyWorkflowService:
        def __init__(self):
            self.workflows = []

        def list_workflows(self):
            return self.workflows

        @staticmethod
        def list_runs(*, limit):
            return []

        @staticmethod
        def pending_approvals():
            return []

        def get_workflow(self, workflow_id):
            return next(
                (row for row in self.workflows if row["workflow_id"] == workflow_id),
                None,
            )

    service = EmptyWorkflowService()
    window = None
    apply_preferences(ttk.Style(root), root, UIPreferences())
    try:
        root.deiconify()
        window = WorkflowCenterWindow(root, service, Mock())
        window.window.geometry("1080x760+20+20")
        window.window.wait_visibility()
        root.update()
        root.update_idletasks()

        assert window.workflow_list.size() == 0
        assert not window.run_list.get_children()
        assert window.approval_list.size() == 0
        panes = next(
            widget for widget in window.window.winfo_children()[0].winfo_children()
            if isinstance(widget, ttk.Panedwindow)
        )
        left_buttons = {
            button.cget("text"): button
            for button in _buttons_below(panes.winfo_children()[0])
        }
        expected_workflow_buttons = {
            "新建", "编辑", "复制", "启用 / 停用",
            "预览并运行", "创建两个内置示例", "删除配置",
        }
        assert expected_workflow_buttons.issubset(left_buttons)
        for label in expected_workflow_buttons:
            button = left_buttons[label]
            assert button.winfo_ismapped()
            parent_width = button.master.winfo_width()
            assert button.winfo_x() + button.winfo_width() <= parent_width
        advanced_check = window._advanced_details_check
        assert advanced_check.winfo_ismapped()
        assert advanced_check.winfo_width() >= advanced_check.winfo_reqwidth()
        assert advanced_check.winfo_x() + advanced_check.winfo_width() <= advanced_check.master.winfo_width()
        for label, expected in (
            (window.workflow_empty_label, "暂无工作流。"),
            (window.run_empty_label, "暂无运行记录。"),
            (window.approval_empty_label, "暂无待审批操作计划。"),
        ):
            assert expected in label.cget("text")
            assert label.winfo_manager() == "place"
            assert label.winfo_ismapped()
        assert "选择工作流后" in window.workflow_detail.get("1.0", tk.END)
        assert "选择运行记录后" in window.run_detail.get("1.0", tk.END)
        right_children = window.approval_section.master.winfo_children()
        assert right_children.index(window.approval_section) < right_children.index(window.run_section)
        assert window.approval_section.cget("text").startswith("2 ·")
        assert window.run_section.cget("text").startswith("3 ·")

        service.workflows.append({
            "workflow_id": "synthetic-workflow",
            "name": "合成工作流",
            "description": "仅用于空态切换测试。",
            "version": 1,
            "enabled": False,
            "authorized_version": None,
            "definition": {"steps": []},
        })
        window.refresh()
        root.update_idletasks()
        assert window.workflow_empty_label.winfo_manager() == ""
        assert window.workflow_list.size() == 1
    finally:
        if window is not None:
            window.close()
        root.destroy()


