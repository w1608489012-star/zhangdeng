from dataclasses import fields
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

import super_brain.settings_gui as settings_gui_module
from super_brain.settings_gui import SettingsCenterWindow
from super_brain.ui_preferences import SHORTCUT_IDS, UIPreferences, decode_preferences
from super_brain.window_gui import WindowCenterWindow
from super_brain.s1_ui_theme import (
    FONT_BODY_PT,
    FONT_DETAIL_PT,
    FONT_SECTION_PT,
    FONT_TITLE_PT,
    apply_s1_styles,
    choose_font_family,
    contrast_audit,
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
