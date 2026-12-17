from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
import tkinter as tk
from tkinter import ttk

import pytest

from super_brain import app as app_module
from super_brain.ui_preferences import UIPreferences, apply_preferences


def _build_home(root: tk.Tk, theme: str):
    app = app_module.SuperBrainApp.__new__(app_module.SuperBrainApp)
    app.root = root
    app.ui_preferences = UIPreferences(theme=theme, density="standard")
    app._ui_preferences_notice = None
    app._quick_control_panel = None
    style = ttk.Style(root)

    # _build_widgets applies dashboard styles before creating the home controls.
    app._build_widgets(Path.cwd())
    return app, style


def _runtime_snapshot(pending: int | None, *, dnd: bool = False) -> dict:
    return {
        "advice_settings": {"paused": False, "do_not_disturb": dnd},
        "active_advice_cards": 0,
        "total_advice_cards": 0,
        "pending_confirmations": pending,
    }


class _SnapshotStore:
    def __init__(self, snapshot: dict):
        self.snapshot = deepcopy(snapshot)
        self.fail = False

    def read_only_ui_status(self):
        if self.fail:
            raise OSError("synthetic status read failure")
        return deepcopy(self.snapshot)


@pytest.mark.parametrize("initial_theme", ("light", "dark"))
def test_home_dnd_style_is_ready_before_settings_and_tracks_both_themes(initial_theme):
    root = tk.Tk()
    app = None
    try:
        root.geometry("1366x768+0+0")
        app, style = _build_home(root, initial_theme)
        control = app.home_dnd_toggle_button
        style_name = "SB.Home.Dnd.TCheckbutton"

        assert control is not None
        assert control.cget("style") == style_name
        assert getattr(app, "_settings_window", None) is None
        assert style.lookup(style_name, "background") == style.lookup(
            "SB.Home.StatusTile.TFrame", "background",
        )

        # Match normal startup ordering after widgets have been constructed.
        apply_preferences(style, root, app.ui_preferences)
        app._configure_dashboard_styles(style)
        root.update_idletasks()

        for theme_name in (initial_theme, "dark" if initial_theme == "light" else "light"):
            app.ui_preferences = UIPreferences(theme=theme_name, density="standard")
            apply_preferences(style, root, app.ui_preferences)
            app._configure_dashboard_styles(style)
            root.update_idletasks()

            palette = app_module.ui_palette(app.ui_preferences)
            tile_bg = style.lookup("SB.Home.StatusTile.TFrame", "background")
            assert control.cget("style") == style_name
            assert style.lookup(style_name, "background") == tile_bg
            expected_tile_bg = "#1F2A3A" if theme_name == "dark" else "#F6F8FB"
            assert tile_bg == expected_tile_bg
            assert style.lookup(style_name, "foreground") == palette["fg"]
            assert style.lookup(style_name, "background", ("active",)) == tile_bg
            assert style.lookup(style_name, "background", ("disabled",)) == tile_bg
            assert style.lookup(style_name, "font")
    finally:
        root.destroy()


def test_home_pending_tile_hides_zero_preserves_unknown_and_reflows_on_changes():
    root = tk.Tk()
    app = None
    try:
        root.geometry("1366x768+0+0")
        app, style = _build_home(root, "light")
        apply_preferences(style, root, app.ui_preferences)
        app._configure_dashboard_styles(style)
        root.deiconify()
        root.update()

        store = _SnapshotStore(_runtime_snapshot(0))
        app.store = store
        app.controller = SimpleNamespace(running=False)
        app.config = SimpleNamespace(sample_interval_seconds=5)
        app._refresh_control_status()
        root.update_idletasks()
        root.update()

        approval_tile = app.dashboard_approval_tile
        assert approval_tile is not None
        assert app.approvals_status_var.get() == "无待确认操作"
        assert not approval_tile.winfo_ismapped()
        visible = [
            tile for tile in app.dashboard_runtime_status_tiles if tile.winfo_ismapped()
        ]
        assert len(visible) == 2
        positions = [tile.grid_info() for tile in visible]
        assert [int(info["row"]) for info in positions] == [0, 0]
        assert [int(info["column"]) for info in positions] == [0, 1]

        store.snapshot = _runtime_snapshot(2)
        app._refresh_control_status()
        root.update_idletasks()
        root.update()
        assert approval_tile.winfo_ismapped()
        assert app.approvals_status_var.get() == "2 项待确认"

        store.snapshot = _runtime_snapshot(None)
        app._refresh_control_status()
        root.update_idletasks()
        root.update()
        assert approval_tile.winfo_ismapped()
        assert app.approvals_status_var.get() == "待确认数量未知"

        store.fail = True
        app._refresh_control_status()
        root.update_idletasks()
        root.update()
        assert approval_tile.winfo_ismapped()
        assert app.approvals_status_var.get() == "待确认数量未知"

        store.fail = False
        store.snapshot = _runtime_snapshot(0, dnd=False)
        app._refresh_control_status()
        root.update_idletasks()
        root.update()
        assert not approval_tile.winfo_ismapped()
        assert app.home_dnd_label_var.get() == "勿扰模式：已关闭"
        assert not app.home_dnd_toggle_button.instate(["disabled"])

        def save_dnd(control_id: str, value: bool) -> bool:
            assert control_id == "dnd"
            store.snapshot["advice_settings"]["do_not_disturb"] = value
            return True

        app._save_scenario_control = save_dnd
        app.home_dnd_toggle_button.invoke()
        root.update_idletasks()
        assert app.home_dnd_var.get() is True
        assert app.home_dnd_label_var.get() == "勿扰模式：已开启"

        app.home_dnd_toggle_button.invoke()
        root.update_idletasks()
        assert app.home_dnd_var.get() is False
        assert app.home_dnd_label_var.get() == "勿扰模式：已关闭"
    finally:
        root.destroy()
