"""Regression coverage for the task-first, scrollable main dashboard."""

from types import SimpleNamespace
from pathlib import Path
import tkinter as tk
from unittest.mock import Mock

import pytest

from super_brain import app as app_module
from super_brain.s1_ui_theme import tokens_for_theme
from super_brain.ui_preferences import UIPreferences


class FakeGridWidget:
    def __init__(self, *, width=900, height=900, root_y=0):
        self.width = width
        self.height = height
        self.root_y = root_y
        self.grid_options = {}
        self.columns = {}
        self.mapped = False
        self.configurations = []
        self.destroyed = False

    def grid_configure(self, **options):
        self.grid_options.update(options)

    def grid_columnconfigure(self, column, **options):
        self.columns[column] = options

    def grid(self, **_options):
        self.mapped = True

    def grid_remove(self):
        self.mapped = False

    def winfo_ismapped(self):
        return self.mapped

    def winfo_width(self):
        return self.width

    def winfo_height(self):
        return self.height

    def winfo_rooty(self):
        return self.root_y

    def update_idletasks(self):
        pass

    def configure(self, **options):
        self.configurations.append(options)


class FakeCanvas(FakeGridWidget):
    def __init__(self, *, width=900, height=400, root_y=100, content_height=900):
        super().__init__(width=width, height=height, root_y=root_y)
        self.content_height = content_height
        self.scroll_calls = []
        self.moveto_calls = []
        self.viewport_top = 0
        self.window_width = None

    def bbox(self, _tag):
        return (0, 0, self.width, self.content_height)

    def itemconfigure(self, _window, **options):
        self.window_width = options.get("width")

    def yview_scroll(self, amount, units):
        self.scroll_calls.append((amount, units))

    def yview_moveto(self, fraction):
        self.moveto_calls.append(fraction)

    def canvasy(self, y):
        return self.viewport_top + y


@pytest.mark.parametrize(
    ("method_name", "label"),
    (
        ("open_quick_command_center", "快捷命令 · Ctrl+K"),
        ("open_window_center", "运行窗口"),
        ("open_automation_center", "工作空间"),
        ("open_file_workspace", "文件工具"),
    ),
)
def test_home_task_actions_route_to_existing_product_windows(method_name, label):
    app = app_module.SuperBrainApp.__new__(app_module.SuperBrainApp)
    for name in (
        "open_quick_command_center", "open_window_center",
        "open_automation_center", "open_file_workspace",
    ):
        setattr(app, name, Mock())

    specs = app._dashboard_action_specs()
    callback = dict(specs)[label]
    callback()

    if method_name == "open_automation_center":
        app.open_automation_center.assert_called_once_with(tab="workspace")
    else:
        getattr(app, method_name).assert_called_once_with()


def test_application_permissions_and_settings_are_distinct_header_actions():
    app = app_module.SuperBrainApp.__new__(app_module.SuperBrainApp)
    app.open_quick_control_panel = Mock()
    app.open_skills_center = Mock()
    app.open_settings_center = Mock()

    actions = dict(app._dashboard_header_action_specs())
    assert set(actions) == {"快速控制", "应用与权限", "设置与状态"}
    actions["应用与权限"]()
    actions["设置与状态"]()

    app.open_skills_center.assert_called_once_with(tab="apps")
    app.open_settings_center.assert_called_once_with()


def test_home_layout_reflows_existing_widgets_for_narrow_view_without_recreation():
    app = app_module.SuperBrainApp.__new__(app_module.SuperBrainApp)
    app.dashboard_canvas = FakeCanvas()
    app._dashboard_canvas_window = 1
    app.dashboard_scrollbar = FakeGridWidget()
    app.dashboard_main = FakeGridWidget(width=900, height=900)
    app.dashboard_actions = FakeGridWidget()
    app.dashboard_action_buttons = [FakeGridWidget() for _ in range(4)]
    app._dashboard_cards = tuple(FakeGridWidget() for _ in range(5))
    app._dashboard_columns = None
    app._dashboard_action_columns = None
    app._dashboard_wrapped_labels = []

    app._layout_dashboard(SimpleNamespace(width=900))
    original_widgets = (*app._dashboard_cards, *app.dashboard_action_buttons)
    assert app._dashboard_columns == 2
    assert app._dashboard_action_columns == 4
    assert [card.grid_options["row"] for card in app._dashboard_cards] == [1, 1, 2, 2, 3]
    assert app.dashboard_scrollbar.mapped

    app._layout_dashboard(SimpleNamespace(width=500))
    assert app._dashboard_columns == 1
    assert app._dashboard_action_columns == 2
    assert [card.grid_options["row"] for card in app._dashboard_cards] == [1, 2, 3, 4, 5]
    assert all(not widget.destroyed for widget in original_widgets)
    app.dashboard_canvas.width = 500
    app._resize_dashboard_content(SimpleNamespace(width=500))
    assert app.dashboard_canvas.window_width == 500

    app._layout_dashboard(SimpleNamespace(width=380))
    assert app._dashboard_action_columns == 1
    assert [button.grid_options["column"] for button in app.dashboard_action_buttons] == [0, 0, 0, 0]


@pytest.mark.parametrize(
    ("event", "expected"),
    (
        (SimpleNamespace(delta=120, num=None), (-1, "units")),
        (SimpleNamespace(delta=-120, num=None), (1, "units")),
        (SimpleNamespace(delta=0, num=4), (-1, "units")),
        (SimpleNamespace(delta=0, num=5), (1, "units")),
    ),
)
def test_dashboard_mouse_wheel_scrolls_inside_the_dashboard(event, expected):
    app = app_module.SuperBrainApp.__new__(app_module.SuperBrainApp)
    app.dashboard_canvas = FakeCanvas()

    assert app._scroll_dashboard(event) == "break"
    assert app.dashboard_canvas.scroll_calls == [expected]


def test_keyboard_focus_in_short_dashboard_content_scrolls_control_into_view():
    app = app_module.SuperBrainApp.__new__(app_module.SuperBrainApp)
    app.dashboard_canvas = FakeCanvas(height=300)
    app.dashboard_canvas.viewport_top = 100
    app.dashboard_main = FakeGridWidget(height=1000)
    focused_button = FakeGridWidget(height=36, root_y=520)

    app._reveal_dashboard_focus(SimpleNamespace(widget=focused_button))

    assert len(app.dashboard_canvas.moveto_calls) == 1
    assert 0 < app.dashboard_canvas.moveto_calls[0] <= 1


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_theme_change_updates_dashboard_canvas_and_history_list_in_place(monkeypatch, theme):
    class FakeStyle:
        pass

    app = app_module.SuperBrainApp.__new__(app_module.SuperBrainApp)
    app.root = object()
    app.ui_preferences = UIPreferences(theme=theme)
    app._quick_control_panel = None
    app.header_logo_label = None
    app.preferences_note_var = SimpleNamespace(set=lambda _value: None)
    app.dashboard_canvas = FakeGridWidget()
    app.history_list = FakeGridWidget()

    monkeypatch.setattr(app_module.ttk, "Style", lambda _root: FakeStyle())
    monkeypatch.setattr(app_module, "apply_preferences", lambda *_args: None)
    monkeypatch.setattr(app, "_configure_dashboard_styles", lambda *_args: None)
    monkeypatch.setattr(app_module, "apply_brand", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(app_module, "load_brand_image", lambda *_args, **_kwargs: None)

    app._apply_ui_preferences()

    tokens = tokens_for_theme(theme)
    assert app.dashboard_canvas.configurations[-1]["background"] == tokens.window_bg
    assert app.history_list.configurations[-1] == {
        "background": tokens.surface,
        "foreground": tokens.text,
        "selectbackground": tokens.selection_bg,
        "selectforeground": tokens.selection_fg,
        "highlightbackground": tokens.border,
        "highlightcolor": tokens.focus,
    }


def test_real_tk_dashboard_builds_and_theme_refresh_keeps_controls():
    try:
        root = tk.Tk()
        root.withdraw()
    except tk.TclError as exc:
        pytest.skip(f"Tk display initialization is unavailable: {exc}")

    app = app_module.SuperBrainApp.__new__(app_module.SuperBrainApp)
    app.root = root
    app.ui_preferences = UIPreferences(theme="light")
    app._ui_preferences_notice = None
    app._quick_control_panel = None
    app._brand_logo = None
    try:
        app._build_widgets(Path.cwd())
        root.update_idletasks()
        buttons = tuple(app.dashboard_action_buttons)
        assert len(buttons) == 4

        app.ui_preferences = UIPreferences(theme="dark")
        app._apply_ui_preferences()
        root.update_idletasks()
        assert tuple(app.dashboard_action_buttons) == buttons
        assert app.dashboard_canvas.cget("background") == tokens_for_theme("dark").window_bg

        app._layout_dashboard(SimpleNamespace(width=420))
        assert app._dashboard_columns == 1
        assert app._dashboard_action_columns == 2
    finally:
        root.destroy()
