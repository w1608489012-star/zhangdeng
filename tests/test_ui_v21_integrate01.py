"""Regression coverage for the task-first, scrollable main dashboard."""

from types import SimpleNamespace
from pathlib import Path
import tkinter as tk
from tkinter import ttk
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
        ("open_automation_center", "启动工作空间"),
        ("open_skills_center", "管理应用权限"),
        ("open_trends", "查看设备监测"),
        ("open_settings_center", "打开设置"),
    ),
)
def test_home_task_actions_route_to_existing_product_windows(method_name, label):
    app = app_module.SuperBrainApp.__new__(app_module.SuperBrainApp)
    for name in (
        "open_automation_center", "open_skills_center",
        "open_trends", "open_settings_center",
    ):
        setattr(app, name, Mock())

    specs = app._dashboard_action_specs()
    callback = dict(specs)[label]
    callback()

    if method_name == "open_automation_center":
        app.open_automation_center.assert_called_once_with(tab="workspace")
    elif method_name == "open_skills_center":
        app.open_skills_center.assert_called_once_with(tab="apps")
    else:
        getattr(app, method_name).assert_called_once_with()


def test_home_header_and_sidebar_keep_existing_routes_distinct():
    app = app_module.SuperBrainApp.__new__(app_module.SuperBrainApp)
    app.open_quick_command_center = Mock()
    app.open_quick_control_panel = Mock()
    app.open_skills_center = Mock()
    app.open_settings_center = Mock()
    app.open_trends = Mock()
    app.open_automation_center = Mock()
    app._show_monitor_home = Mock()

    header = dict(app._dashboard_header_action_specs())
    search_label = "⌕  搜索功能、文件、设备…    Ctrl+K"
    assert set(header) == {search_label, "快速控制"}
    header[search_label]()
    header["快速控制"]()
    routes = {
        "home": app._show_monitor_home,
        "device": app.open_trends,
        "workspace": lambda: app.open_automation_center(tab="workspace"),
        "apps": lambda: app.open_skills_center(tab="apps"),
        "settings": app.open_settings_center,
    }
    routes["home"]()
    routes["device"]()
    routes["workspace"]()
    routes["apps"]()
    routes["settings"]()

    app.open_quick_command_center.assert_called_once_with()
    app.open_quick_control_panel.assert_called_once_with()
    app.open_trends.assert_called_once_with()
    app.open_automation_center.assert_called_once_with(tab="workspace")
    app.open_skills_center.assert_called_once_with(tab="apps")
    app.open_settings_center.assert_called_once_with()
    app._show_monitor_home.assert_called_once_with()


def test_home_layout_reflows_existing_widgets_for_narrow_view_without_recreation():
    app = app_module.SuperBrainApp.__new__(app_module.SuperBrainApp)
    app.dashboard_canvas = FakeCanvas()
    app._dashboard_canvas_window = 1
    app.dashboard_scrollbar = FakeGridWidget()
    app.dashboard_main = FakeGridWidget(width=900, height=900)
    app.dashboard_actions = FakeGridWidget()
    app.dashboard_action_tiles = [FakeGridWidget() for _ in range(4)]
    app.dashboard_metric_frame = FakeGridWidget()
    app.dashboard_metric_tiles = [FakeGridWidget() for _ in range(4)]
    app.dashboard_runtime_status_frame = FakeGridWidget()
    app.dashboard_runtime_status_tiles = [FakeGridWidget() for _ in range(3)]
    app.dashboard_approval_tile = app.dashboard_runtime_status_tiles[0]
    app._dashboard_show_approvals = True
    app._dashboard_status_signature = None
    app._dashboard_cards = tuple(FakeGridWidget() for _ in range(5))
    app._dashboard_columns = None
    app._dashboard_action_columns = None
    app._dashboard_metric_columns = None
    app._dashboard_status_columns = None
    app._home_spacing = 12
    app._dashboard_wrapped_labels = []

    app._layout_dashboard(SimpleNamespace(width=900))
    original_widgets = (*app._dashboard_cards, *app.dashboard_action_tiles, *app.dashboard_metric_tiles)
    assert app._dashboard_columns == 2
    assert app._dashboard_action_columns == 2
    assert app._dashboard_metric_columns == 3
    assert [tile.grid_options["row"] for tile in app.dashboard_metric_tiles] == [0, 0, 0, 1]
    assert [tile.grid_options["column"] for tile in app.dashboard_metric_tiles] == [0, 1, 2, 0]
    assert [card.grid_options["row"] for card in app._dashboard_cards] == [0, 1, 1, 2, 2]
    assert app.dashboard_scrollbar.mapped

    app._layout_dashboard(SimpleNamespace(width=500))
    assert app._dashboard_columns == 1
    assert app._dashboard_action_columns == 2
    assert app._dashboard_metric_columns == 2
    assert [tile.grid_options["row"] for tile in app.dashboard_metric_tiles] == [0, 0, 1, 1]
    assert [tile.grid_options["column"] for tile in app.dashboard_metric_tiles] == [0, 1, 0, 1]
    assert [card.grid_options["row"] for card in app._dashboard_cards] == [0, 1, 2, 3, 4]
    assert all(not widget.destroyed for widget in original_widgets)
    app.dashboard_canvas.width = 500
    app._resize_dashboard_content(SimpleNamespace(width=500))
    assert app.dashboard_canvas.window_width == 500

    app._layout_dashboard(SimpleNamespace(width=380))
    assert app._dashboard_action_columns == 1
    assert app._dashboard_metric_columns == 1
    assert [tile.grid_options["column"] for tile in app.dashboard_metric_tiles] == [0, 0, 0, 0]
    assert [tile.grid_options["column"] for tile in app.dashboard_action_tiles] == [0, 0, 0, 0]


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
    monkeypatch.setattr(app_module, "apply_s1_styles", lambda *_args: None)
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


@pytest.mark.parametrize("initial_theme", ["light", "dark"])
def test_real_tk_dashboard_scroll_theme_startup_and_header_layout(initial_theme):
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"Tk display initialization is unavailable: {exc}")

    try:
        root.geometry("640x500+0+0")
        try:
            root.attributes("-alpha", 0.0)
        except tk.TclError:
            pass
        app = app_module.SuperBrainApp.__new__(app_module.SuperBrainApp)
        app.root = root
        app.ui_preferences = UIPreferences(theme=initial_theme)
        app._ui_preferences_notice = None
        app._quick_control_panel = None
        app._brand_logo = None
        app._build_widgets(Path.cwd())
        app_module.apply_preferences(ttk.Style(root), root, app.ui_preferences)
        root.deiconify()
        root.update()

        tokens = tokens_for_theme(initial_theme)
        assert app.history_list.cget("background") == tokens.surface
        assert app.history_list.cget("foreground") == tokens.text
        assert app.history_list.cget("selectbackground") == tokens.selection_bg
        action_buttons = tuple(app.dashboard_header_buttons)
        assert len(action_buttons) == 2

        for width in (640, 863):
            root.geometry(f"{width}x500+0+0")
            root.update()
            assert root.winfo_width() == width
            assert app.dashboard_header_actions_frame.winfo_ismapped()
            assert app.header_version_label.winfo_ismapped()
            for button in action_buttons:
                assert button.winfo_ismapped()
                assert button.winfo_width() > 0
                assert button.instate(["!disabled"])
                assert 0 <= button.winfo_x()
                assert button.winfo_x() + button.winfo_width() <= app.dashboard_header_actions_frame.winfo_width()

        app.history_empty_label.pack_forget()
        app.history_list.pack(fill="both", expand=True)
        app.history_list.delete(0, tk.END)
        # Fill beyond the Listbox viewport so its own wheel routing is tested
        # regardless of the wider content area in the restored sidebar layout.
        for index in range(20):
            app.history_list.insert(tk.END, f"合成异常记录 {index + 1}")
        root.update()
        list_before = app.history_list.yview()
        canvas_before = app.dashboard_canvas.yview()
        assert list_before[1] < 1.0
        app.history_list.event_generate("<MouseWheel>", delta=-120)
        root.update()
        list_after = app.history_list.yview()
        canvas_after_list_wheel = app.dashboard_canvas.yview()
        assert list_after[0] > list_before[0]
        assert canvas_after_list_wheel == pytest.approx(canvas_before)

        app.dashboard_canvas.yview_moveto(0.0)
        root.update()
        canvas_before = app.dashboard_canvas.yview()
        assert canvas_before[1] < 1.0
        app.dashboard_canvas.event_generate("<MouseWheel>", delta=-120)
        root.update()
        assert app.dashboard_canvas.yview()[0] > canvas_before[0]

        list_widget = app.history_list
        changed_theme = "dark" if initial_theme == "light" else "light"
        app.ui_preferences = UIPreferences(theme=changed_theme)
        app._apply_ui_preferences()
        root.update()
        changed_tokens = tokens_for_theme(changed_theme)
        assert app.history_list is list_widget
        assert app.history_list.cget("background") == changed_tokens.surface
        assert app.dashboard_canvas.cget("background") == changed_tokens.window_bg
    finally:
        root.destroy()
