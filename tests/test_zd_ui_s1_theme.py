from dataclasses import fields
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

import super_brain.settings_gui as settings_gui_module
from super_brain.settings_gui import SettingsCenterWindow
from super_brain.ui_preferences import (
    SHORTCUT_IDS,
    UIPreferences,
    apply_preferences,
    configure_ui_styles,
    decode_preferences,
    ui_palette,
)
from super_brain.window_gui import WindowCenterWindow
from super_brain.s1_ui_theme import (
    FONT_BODY_PT,
    FONT_DETAIL_PT,
    FONT_SECTION_PT,
    FONT_TITLE_PT,
    apply_s1_styles,
    choose_font_family,
    contrast_audit,
    contrast_ratio,
    infer_manual_theme,
    tokens_for_theme,
)


class _Style:
    def __init__(self, background="#F4F7FB"):
        self.configured = {}
        self.mapped = {}
        self.background = background

    def configure(self, name, **options):
        self.configured[name] = options

    def map(self, name, **options):
        self.mapped[name] = options

    def lookup(self, _name, option):
        return self.background if option == "background" else ""


class _Window:
    def __init__(self):
        self.options = {}

    def configure(self, **options):
        self.options.update(options)

    def cget(self, option):
        return self.options.get(option, "")


class _Canvas:
    def __init__(self):
        self.options = {}

    def configure(self, **options):
        self.options.update(options)


class _Value:
    def __init__(self, value):
        self.value = value

    def get(self):
        return self.value

    def set(self, value):
        self.value = value


class _TreeState:
    def __init__(self, selected, focused):
        self._selected = selected
        self._focused = focused

    def selection(self):
        return (self._selected,)

    def focus(self):
        return self._focused


class _DescendantWidget:
    def __init__(self, top_level):
        self._top_level = top_level

    def winfo_toplevel(self):
        return self._top_level


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_s1_palette_has_complete_hex_tokens_and_required_contrast(theme):
    tokens = tokens_for_theme(theme)
    expected = {item.name for item in fields(tokens)}
    assert expected == {
        "window_bg", "surface", "field", "text", "muted", "selection_bg",
        "selection_fg", "border", "focus", "success", "warning", "error",
    }
    assert all(
        isinstance(getattr(tokens, name), str)
        and len(getattr(tokens, name)) == 7
        and getattr(tokens, name).startswith("#")
        and int(getattr(tokens, name)[1:], 16) >= 0
        for name in expected
    )
    checks = contrast_audit(theme)
    assert checks
    assert all(item.passed for item in checks), [
        (item.label, item.ratio, item.minimum) for item in checks if not item.passed
    ]


def test_light_theme_uses_approved_cloud_blue_direction_with_contrast_safe_interaction():
    tokens = tokens_for_theme("light")
    assert tokens.window_bg == "#F6F8FB"
    assert tokens.surface == "#FFFFFF"
    assert tokens.text == "#253247"
    assert tokens.selection_bg == "#4D68C8"
    assert tokens.border == "#8191A8"
    palette = ui_palette(UIPreferences(theme="light"))
    assert contrast_ratio(tokens.selection_fg, palette["primary_hover"]) >= 4.5

    checks = contrast_audit("light")
    assert all(item.passed for item in checks), [
        (item.label, item.ratio, item.minimum) for item in checks if not item.passed
    ]


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_shared_ui_palette_matches_s1_semantic_tokens(theme):
    palette = ui_palette(UIPreferences(theme=theme))
    tokens = tokens_for_theme(theme)
    assert palette["bg"] == tokens.window_bg
    assert palette["surface"] == tokens.surface
    assert palette["field"] == tokens.field
    assert palette["fg"] == tokens.text
    assert palette["muted"] == tokens.muted
    assert palette["accent"] == tokens.selection_bg
    assert palette["accent_fg"] == tokens.selection_fg
    assert palette["border"] == tokens.border
    assert palette["focus"] == tokens.focus
    assert palette["success"] == tokens.success
    assert palette["warning"] == tokens.warning
    assert palette["error"] == tokens.error


@pytest.mark.parametrize(
    ("density", "rowheight"), [("compact", 27), ("standard", 33)]
)
def test_shared_styles_apply_typography_density_and_focus_without_touching_s1(density, rowheight):
    style = _Style()
    s1_before = {"background": "#123456"}
    style.configure("S1.TFrame", **s1_before)
    prefs = UIPreferences(density=density)

    configure_ui_styles(style, prefs, "Microsoft YaHei UI")

    palette = ui_palette(prefs)
    assert style.configured["TButton"]["focuscolor"] == palette["focus"]
    assert style.configured["TButton"]["relief"] == "flat"
    assert style.configured["TLabelframe"]["borderwidth"] == 0
    assert style.configured["SB.Card.TLabelframe"]["borderwidth"] == 0
    assert style.configured["SB.Card.TLabelframe"]["relief"] == "flat"
    assert style.configured["SB.Primary.TButton"]["background"] == palette["accent"]
    assert style.configured["SB.Primary.TButton"]["foreground"] == palette["accent_fg"]
    assert style.configured["SB.Primary.TButton"]["focuscolor"] == palette["focus"]
    assert style.mapped["SB.Primary.TButton"]["background"] == [
        ("disabled", palette["surface"]),
        ("pressed", palette["primary_hover"]),
        ("active", palette["accent"]),
    ]
    assert style.mapped["SB.Primary.TButton"]["foreground"][-1] == (
        "active", palette["accent_fg"]
    )
    assert style.configured["TEntry"]["font"] == ("Microsoft YaHei UI", FONT_BODY_PT)
    assert style.configured["Treeview"]["rowheight"] == rowheight
    assert style.configured["SB.Muted.TLabel"]["font"] == ("Microsoft YaHei UI", FONT_DETAIL_PT)
    assert style.configured["S1.TFrame"] == s1_before
    assert style.configured["."]["font"] == ("Microsoft YaHei UI", FONT_BODY_PT)


def test_shared_style_refresh_does_not_reenter_ttk_theme_after_s1_pages_exist():
    class _ThemedStyle(_Style):
        def __init__(self):
            super().__init__()
            self.current = "clam"
            self.theme_changes = []

        def theme_names(self):
            return ("clam", "vista")

        def theme_use(self, value=None):
            if value is None:
                return self.current
            self.theme_changes.append(value)
            self.current = value

    style = _ThemedStyle()
    style.configure("S1.TFrame", background="#F6F2EA")

    configure_ui_styles(style, UIPreferences(theme="dark"), "Microsoft YaHei UI")

    assert style.theme_changes == []
    assert style.configured["S1.TFrame"]["background"] == "#F6F2EA"


def test_apply_preferences_updates_root_palette_and_focus_options_in_place():
    class _Root:
        def __init__(self):
            self.options = {}
            self.configured = {}

        def configure(self, **options):
            self.configured.update(options)

        def option_add(self, pattern, value, _priority):
            self.options[pattern] = value

        def winfo_children(self):
            return ()

    root = _Root()
    style = _Style()
    prefs = UIPreferences(theme="dark", density="compact")
    palette = ui_palette(prefs)

    apply_preferences(style, root, prefs)

    assert root.configured["background"] == palette["bg"]
    assert root.options["*selectBackground"] == palette["accent"]
    assert root.options["*selectForeground"] == palette["accent_fg"]
    assert root.options["*highlightColor"] == palette["focus"]
    assert root.options["*Font"][1] == FONT_BODY_PT
    assert root.options["*Text.relief"] == "flat"
    assert root.options["*Listbox.relief"] == "flat"
    assert root.options["*Text.highlightThickness"] == 1
    assert style.configured["Treeview"]["rowheight"] == 27
    assert style.configured["Treeview"]["relief"] == "flat"
    assert style.configured["Treeview.Heading"]["relief"] == "flat"
    assert style.configured["TNotebook.Tab"]["focuscolor"] == palette["focus"]



def test_real_ttk_styles_use_the_shared_s1_typography_tokens():
    import tkinter as tk
    import tkinter.font as tkfont
    from tkinter import ttk

    try:
        root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"真实 Tk 窗口不可用：{exc}")
    try:
        root.withdraw()
        style = ttk.Style(root)
        configure_ui_styles(style, UIPreferences(), "TkDefaultFont")
        expected = {
            "TEntry": FONT_BODY_PT,
            "TButton": FONT_BODY_PT,
            "SB.Title.TLabel": FONT_TITLE_PT,
            "SB.PageTitle.TLabel": FONT_TITLE_PT,
            "SB.Section.TLabel": FONT_SECTION_PT,
            "SB.Primary.TButton": FONT_BODY_PT,
            "SB.Muted.TLabel": FONT_DETAIL_PT,
        }
        for style_name, point_size in expected.items():
            resolved = style.lookup(style_name, "font")
            assert tkfont.Font(root=root, font=resolved).actual("size") == point_size
        tokens = tokens_for_theme("light")
        assert style.lookup("TFrame", "background") == tokens.window_bg
        assert style.lookup("SB.Primary.TButton", "background") == tokens.selection_bg
        assert style.lookup("SB.Primary.TButton", "foreground") == tokens.selection_fg
        assert style.lookup("Treeview", "relief") == "flat"
        assert int(style.lookup("Treeview", "borderwidth")) == 0
        assert style.lookup("Treeview.Heading", "relief") == "flat"
        assert style.lookup("TNotebook.Tab", "focuscolor") == tokens.focus

        existing_text = tk.Text(root)
        existing_list = tk.Listbox(root)
        apply_preferences(style, root, UIPreferences())
        assert existing_text.cget("relief") == "flat"
        assert int(existing_text.cget("borderwidth")) == 0
        assert int(existing_text.cget("highlightthickness")) == 1
        assert existing_list.cget("relief") == "flat"
        assert int(existing_list.cget("borderwidth")) == 0
        assert int(existing_list.cget("highlightthickness")) == 1

        later_text = tk.Text(root)
        later_list = tk.Listbox(root)
        assert later_text.cget("relief") == "flat"
        assert later_list.cget("relief") == "flat"
        dark_palette = ui_palette(UIPreferences(theme="dark"))
        configure_ui_styles(style, UIPreferences(theme="dark"), "TkDefaultFont")
        dark_tokens = tokens_for_theme("dark")
        assert style.lookup("TFrame", "background") == dark_tokens.window_bg
        assert style.lookup("SB.Primary.TButton", "background") == dark_tokens.selection_bg
        assert contrast_ratio(dark_tokens.selection_fg, dark_palette["primary_hover"]) >= 4.5
        assert style.lookup("SB.Card.TLabelframe", "relief") == "flat"
        assert int(style.lookup("SB.Card.TLabelframe", "borderwidth")) == 0
    finally:
        root.destroy()


def test_s1_styles_expose_selected_and_keyboard_focus_states_for_controls():
    style = _Style()
    tokens = apply_s1_styles(style, "dark", "Microsoft YaHei UI")
    assert style.configured["S1.TButton"]["focuscolor"] == tokens.focus
    assert style.configured["S1.TEntry"]["focusthickness"] >= 2
    assert style.mapped["S1.Nav.TButton"]["background"][1] == ("pressed", tokens.selection_bg)
    assert style.mapped["S1.Treeview"]["background"] == [("selected", tokens.selection_bg)]
    assert style.mapped["S1.Treeview"]["foreground"] == [("selected", tokens.selection_fg)]
    assert style.mapped["S1.TNotebook.Tab"]["background"][0] == ("selected", tokens.selection_bg)
    assert "padding" not in style.configured["S1.TButton"]
    assert "padding" not in style.configured["S1.TEntry"]
    assert "padding" not in style.configured["S1.TCheckbutton"]
    font_specs = [options["font"] for options in style.configured.values() if "font" in options]
    assert font_specs
    assert all(isinstance(spec, tuple) and spec[1] >= 10 for spec in font_specs)


@pytest.mark.parametrize(
    ("families", "expected"),
    [
        (["Arial", "Microsoft YaHei UI"], "Microsoft YaHei UI"),
        (["Segoe UI"], "Segoe UI"),
        ([], "TkDefaultFont"),
    ],
)
def test_font_selection_prefers_chinese_ui_font_then_falls_back(families, expected):
    assert choose_font_family(families) == expected


def test_current_manual_theme_is_inferred_from_existing_ttk_palette_only():
    assert infer_manual_theme(_Style("#18212f")) == "dark"
    assert infer_manual_theme(_Style("#f4f7fb")) == "light"
    assert infer_manual_theme(_Style("")) == "light"


def test_existing_five_field_v1_preferences_remain_compatible():
    old_payload = {
        "version": 1,
        "theme": "dark",
        "density": "compact",
        "shortcut_order": list(SHORTCUT_IDS),
        "hidden_shortcuts": ["apps"],
    }
    loaded = decode_preferences(json.dumps(old_payload).encode("utf-8"))
    assert loaded == UIPreferences("dark", "compact", SHORTCUT_IDS, ("apps",))
    assert set(old_payload) == {
        "version", "theme", "density", "shortcut_order", "hidden_shortcuts",
    }
    assert [item.name for item in fields(UIPreferences)] == [
        "theme", "density", "shortcut_order", "hidden_shortcuts",
    ]


def test_theme_update_restyles_settings_in_place_without_losing_query_or_rows(monkeypatch):
    page = SettingsCenterWindow.__new__(SettingsCenterWindow)
    page._s1_style = _Style()
    page._font_family = "Microsoft YaHei UI"
    page.window = _Window()
    page.results_canvas = _Canvas()
    page.query_var = _Value("电源")
    page.status_var = _Value("")
    page._row_frame = SimpleNamespace(children=[object(), object()])
    page._shortcut_editor = None
    page._closed = False
    page._statuses = {}
    page._control_values = {}
    page._preferences = UIPreferences()
    page._preferences_notice = None
    page._applied_theme = "light"
    page._logo = None
    page.status_provider = lambda: {}
    page.controls_provider = lambda: {}
    page.preferences_provider = lambda: (UIPreferences(theme="dark"), None)
    monkeypatch.setattr(settings_gui_module, "apply_brand", lambda *_args, **_kwargs: object())
    rows_before = page._row_frame.children[:]

    page.refresh_state(redraw=False)

    assert page.query_var.get() == "电源"
    assert page._row_frame.children == rows_before
    assert page._applied_theme == "dark"
    assert page.window.options["background"] == tokens_for_theme("dark").window_bg
    assert page.results_canvas.options["background"] == tokens_for_theme("dark").window_bg


def test_theme_style_update_preserves_window_filter_and_selected_rows():
    page = WindowCenterWindow.__new__(WindowCenterWindow)
    page._s1_style = _Style()
    page._font_family = "Microsoft YaHei UI"
    page.window = _Window()
    page.filter_var = _Value("浏览器")
    page.window_tree = SimpleNamespace(selection=lambda: ("window-2",))
    page.workspace_tree = SimpleNamespace(selection=lambda: ("workspace-1",))

    page._apply_s1_theme("dark")

    assert page.filter_var.get() == "浏览器"
    assert page.window_tree.selection() == ("window-2",)
    assert page.workspace_tree.selection() == ("workspace-1",)
    assert page.window.options["background"] == tokens_for_theme("dark").window_bg


def test_open_settings_theme_change_syncs_open_window_center_on_focus(monkeypatch):
    shared_style = _Style("#f4f7fb")
    settings = SettingsCenterWindow.__new__(SettingsCenterWindow)
    settings._s1_style = shared_style
    settings._font_family = "Microsoft YaHei UI"
    settings.window = _Window()
    settings.results_canvas = _Canvas()
    settings.query_var = _Value("浏览器")
    settings.status_var = _Value("")
    settings._row_frame = SimpleNamespace(children=[object(), object()])
    settings._shortcut_editor = None
    settings._closed = False
    settings._statuses = {}
    settings._control_values = {}
    settings._preferences = UIPreferences()
    settings._preferences_notice = None
    settings._applied_theme = "light"
    settings._logo = None
    settings.status_provider = lambda: {}
    settings.controls_provider = lambda: {}
    settings.preferences_provider = lambda: (UIPreferences(theme="dark"), None)

    window_page = WindowCenterWindow.__new__(WindowCenterWindow)
    window_page._s1_style = shared_style
    window_page._font_family = "Microsoft YaHei UI"
    window_page.window = _Window()
    window_page._closed = False
    window_page._applied_theme = "light"
    window_page.filter_var = _Value("终端")
    window_page.window_tree = _TreeState("window-2", "window-2")
    window_page.workspace_tree = _TreeState("workspace-1", "workspace-1")
    window_page._apply_s1_theme("light")

    # The existing preference application updates the shared ttk "." palette
    # before SettingsCenterWindow refreshes its own page.
    shared_style.background = "#18212f"
    monkeypatch.setattr(settings_gui_module, "apply_brand", lambda *_args, **_kwargs: object())
    settings.refresh_state(redraw=False)
    assert settings._applied_theme == "dark"
    assert window_page.window.options["background"] == tokens_for_theme("light").window_bg

    rendered = []
    window_page._render_windows = lambda: rendered.append(True)
    window_page._on_focus(SimpleNamespace(widget=_DescendantWidget(window_page.window)))

    assert window_page._applied_theme == "dark"
    assert window_page.window.options["background"] == tokens_for_theme("dark").window_bg
    assert rendered == []
    assert window_page.filter_var.get() == "终端"
    assert window_page.window_tree.selection() == ("window-2",)
    assert window_page.window_tree.focus() == "window-2"
    assert window_page.workspace_tree.selection() == ("workspace-1",)
    assert window_page.workspace_tree.focus() == "workspace-1"


def test_open_settings_and_window_pages_restore_background_after_same_theme_density_save(monkeypatch):
    shared_style = _Style("#18212f")
    preferences = [UIPreferences(theme="dark", density="standard")]
    settings = SettingsCenterWindow.__new__(SettingsCenterWindow)
    settings._s1_style = shared_style
    settings._font_family = "Microsoft YaHei UI"
    settings.window = _Window()
    settings.results_canvas = _Canvas()
    settings.query_var = _Value("电源")
    settings.status_var = _Value("")
    settings._row_frame = SimpleNamespace(children=[object(), object()])
    settings._shortcut_editor = None
    settings._closed = False
    settings._statuses = {}
    settings._control_values = {}
    settings._preferences = preferences[0]
    settings._preferences_notice = None
    settings._applied_theme = "dark"
    settings._logo = None
    settings.status_provider = lambda: {}
    settings.controls_provider = lambda: {}
    settings.preferences_provider = lambda: (preferences[0], None)

    window_page = WindowCenterWindow.__new__(WindowCenterWindow)
    window_page._s1_style = shared_style
    window_page._font_family = "Microsoft YaHei UI"
    window_page.window = _Window()
    window_page._closed = False
    window_page._applied_theme = "dark"
    window_page.filter_var = _Value("终端")
    window_page.window_tree = _TreeState("window-2", "window-2")
    window_page.workspace_tree = _TreeState("workspace-1", "workspace-1")
    settings._apply_s1_theme("dark")
    window_page._apply_s1_theme("dark")
    rows_before = settings._row_frame.children[:]
    settings_apply_calls = []
    original_settings_apply = settings._apply_s1_theme
    settings._apply_s1_theme = lambda theme: (
        settings_apply_calls.append(theme), original_settings_apply(theme),
    )[1]
    window_apply_calls = []
    original_window_apply = window_page._apply_s1_theme
    window_page._apply_s1_theme = lambda theme: (
        window_apply_calls.append(theme), original_window_apply(theme),
    )[1]
    renders = []
    window_page._render_windows = lambda: renders.append(True)
    focus_event = SimpleNamespace(widget=_DescendantWidget(window_page.window))
    settings.refresh_state(redraw=False)
    window_page._on_focus(focus_event)
    assert settings_apply_calls == []
    assert window_apply_calls == []

    def save_preferences(updated):
        assert updated.theme == "dark"
        preferences[0] = updated
        # Match apply_preferences: the same-theme save resets top-level
        # backgrounds and replaces the active ttk theme's local style table.
        shared_style.background = "#18212f"
        shared_style.configured.clear()
        shared_style.mapped.clear()
        settings.window.configure(background="#18212f")
        window_page.window.configure(background="#18212f")
        return True

    settings.on_preferences_change = save_preferences
    settings._change_preference("density", _Value("紧凑"))

    dark_tokens = tokens_for_theme("dark")
    assert preferences[0].density == "compact"
    assert settings._applied_theme == "dark"
    assert settings.window.options["background"] == dark_tokens.window_bg
    assert settings.results_canvas.options["background"] == dark_tokens.window_bg
    assert shared_style.configured["S1.TFrame"]["background"] == dark_tokens.window_bg
    assert window_page.window.options["background"] == "#18212f"

    window_page._on_focus(focus_event)

    assert window_page._applied_theme == "dark"
    assert window_page.window.options["background"] == dark_tokens.window_bg
    assert shared_style.configured["S1.TFrame"]["background"] == dark_tokens.window_bg
    assert window_apply_calls == ["dark"]
    assert settings._row_frame.children == rows_before
    assert settings.query_var.get() == "电源"
    assert window_page.filter_var.get() == "终端"
    assert window_page.window_tree.selection() == ("window-2",)
    assert window_page.window_tree.focus() == "window-2"
    assert window_page.workspace_tree.selection() == ("workspace-1",)
    assert window_page.workspace_tree.focus() == "workspace-1"
    assert renders == []

    # A same-theme save from another preference surface follows the same
    # existing refresh/focus path and must not leave either page on global colors.
    save_preferences(UIPreferences(
        theme="dark", density="compact",
        shortcut_order=tuple(reversed(preferences[0].shortcut_order)),
        hidden_shortcuts=preferences[0].hidden_shortcuts,
    ))
    settings.refresh_state(redraw=False)
    window_page._on_focus(focus_event)

    assert settings.window.options["background"] == dark_tokens.window_bg
    assert window_page.window.options["background"] == dark_tokens.window_bg
    assert settings._row_frame.children == rows_before
    assert window_page.filter_var.get() == "终端"
    assert window_page.window_tree.selection() == ("window-2",)
    assert window_page.window_tree.focus() == "window-2"
    assert window_page.workspace_tree.selection() == ("workspace-1",)
    assert window_page.workspace_tree.focus() == "workspace-1"
    assert renders == []


def test_target_pages_no_longer_use_low_contrast_legacy_gray_literals():
    root = Path(__file__).resolve().parents[1] / "src" / "super_brain"
    for filename in ("settings_gui.py", "window_gui.py"):
        source = (root / filename).read_text(encoding="utf-8")
        for color in ("#64748b", "#475569", "#374151", "#6b7280"):
            assert color not in source.casefold(), (filename, color)


def test_s1_typography_styles_keep_functional_copy_at_least_ten_points():
    assert FONT_BODY_PT >= 10
    assert FONT_DETAIL_PT >= 10
    assert FONT_SECTION_PT >= 10
    assert FONT_TITLE_PT >= 10

def test_device_trends_page_uses_shared_title_and_wraps_report_text():
    import tkinter as tk
    from tkinter import ttk
    from types import SimpleNamespace
    from super_brain.app import SuperBrainApp

    try:
        root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"真实 Tk 窗口不可用：{exc}")
    try:
        root.withdraw()
        configure_ui_styles(ttk.Style(root), UIPreferences(), "Microsoft YaHei UI")
        app = object.__new__(SuperBrainApp)
        app.root = root
        app._simple_windows = {}
        app.trends = SimpleNamespace(
            summarize=lambda: {"sample_count": 2},
            format_text=lambda _summary: "实际历史记录文本",
        )
        app.open_trends()
        root.update_idletasks()

        window = app._simple_windows["device_trends"]
        descendants = []
        pending = list(window.winfo_children())
        while pending:
            widget = pending.pop()
            descendants.append(widget)
            pending.extend(widget.winfo_children())

        assert any(
            isinstance(widget, ttk.Label)
            and widget.cget("text") == "历史趋势分析"
            and widget.cget("style") == "SB.PageTitle.TLabel"
            for widget in descendants
        )
        report = next(widget for widget in descendants if isinstance(widget, tk.Text))
        assert report.cget("wrap") == "word"
        assert "已读取 2 条本机采样" in next(
            widget for widget in descendants if isinstance(widget, ttk.LabelFrame)
            and widget.cget("text") == "数据状态"
        ).winfo_children()[0].cget("text")
        assert report.get("1.0", tk.END).strip() == "实际历史记录文本"
        assert not any(
            isinstance(widget, ttk.Scrollbar) and widget.cget("orient") == "horizontal"
            for widget in descendants
        )
    finally:
        root.destroy()


def test_device_trends_empty_state_does_not_render_zero_metrics():
    import tkinter as tk
    from tkinter import ttk
    from types import SimpleNamespace
    from super_brain.app import SuperBrainApp

    try:
        root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"真实 Tk 窗口不可用：{exc}")
    try:
        root.withdraw()
        configure_ui_styles(ttk.Style(root), UIPreferences(), "Microsoft YaHei UI")
        app = object.__new__(SuperBrainApp)
        app.root = root
        app._simple_windows = {}
        app.trends = SimpleNamespace(summarize=lambda: {
            "sample_count": 0, "event_count": 2, "unresolved_cases": [{}, {}],
        })
        app.open_trends()
        root.update_idletasks()
        window = app._simple_windows["device_trends"]
        descendants = []
        pending = list(window.winfo_children())
        while pending:
            widget = pending.pop()
            descendants.append(widget)
            pending.extend(widget.winfo_children())
        status = next(
            widget for widget in descendants if isinstance(widget, ttk.LabelFrame)
            and widget.cget("text") == "数据状态"
        ).winfo_children()[0].cget("text")
        report = next(widget for widget in descendants if isinstance(widget, tk.Text))
        content = report.get("1.0", tk.END)
        assert status == "暂无有效采样；CPU、频率、内存和供电趋势暂不可计算。"
        assert "暂无设备采样记录" in content
        assert "不会用 0 代替缺失数据" in content
        assert "已保存的本地候选异常事件：2 条" in content
        assert "尚有待处理或观察的健康记录：2 条" in content
        assert "CPU 使用率：" not in content
        assert "0.0%" not in content
    finally:
        root.destroy()



