from __future__ import annotations

import tkinter as tk
from concurrent.futures import Future

import pytest
from tkinter import ttk

from super_brain.navigation_gui import FeatureNavigationCenter
from super_brain.quick_commands import QuickCommand
from super_brain.quick_commands_gui import QuickCommandCenter
from super_brain.ui_preferences import UIPreferences, apply_preferences


class _HoldExecutor:
    def submit(self, *_args, **_kwargs):
        return Future()


class _NeverDiagnostics:
    def run(self, *_args, **_kwargs):
        raise AssertionError("visual regression must not run a diagnostic")


class _SyntheticCommands:
    catalog_notice = ""
    last_search_intent = ""

    def __init__(self):
        self.rows = tuple(
            QuickCommand(
                command_id=f"synthetic.{index}",
                name=f"合成入口 {index:02d}",
                purpose="合成示例：仅验证快速命令列表布局；不会启动程序或执行功能。",
                module="本地功能",
                aliases=(),
                action="view",
            )
            for index in range(24)
        )

    def search(self, _query):
        return self.rows

    def clear(self):
        return None


def _make_root():
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"Tk display is unavailable: {exc}")
    root.title("合成测试宿主")
    root.geometry("260x120+10+10")
    apply_preferences(ttk.Style(root), root, UIPreferences(theme="light"))
    return root


@pytest.fixture(scope="module")
def tk_root():
    root = _make_root()
    yield root
    root.destroy()


@pytest.mark.parametrize(("geometry", "min_rows"), [("820x590", 7), ("680x460", 3)])
def test_quick_command_details_and_actions_remain_visible_at_compact_sizes(tk_root, geometry, min_rows):
    root = tk_root
    view = None
    try:
        view = QuickCommandCenter(
            root, _SyntheticCommands(),
            on_activate=lambda _command_id: (_ for _ in ()).throw(
                AssertionError("visual regression must not activate a command")
            ),
        )
        view.window.geometry(geometry)
        root.update_idletasks()
        root.update()

        assert view.tree.winfo_height() > 0
        assert view.tree_scrollbar.winfo_ismapped()
        assert view.tree.winfo_height() >= min_rows * 18
        assert view.detail_label.winfo_ismapped()
        assert view.activate_button.winfo_ismapped()
        assert view.close_button.winfo_ismapped()
        window_bottom = view.window.winfo_rooty() + view.window.winfo_height()
        for widget in (view.detail_label, view.activate_button, view.close_button):
            assert widget.winfo_rooty() + widget.winfo_height() <= window_bottom

        view.query.set("合成")
        view.render_results()
        selected = view.tree.selection()
        assert selected
        view.window.geometry("680x460")
        root.update_idletasks()
        root.update()
        assert view.query.get() == "合成"
        assert view.tree.selection() == selected
        assert view.activate_button.winfo_rooty() + view.activate_button.winfo_height() <= (
            view.window.winfo_rooty() + view.window.winfo_height()
        )
    finally:
        if view is not None:
            view.close()


@pytest.mark.parametrize(("geometry", "min_columns"), [("900x620", 280), ("760x500", 260)])
def test_feature_navigation_status_column_is_visible_without_losing_selection(tk_root, geometry, min_columns):
    root = tk_root
    view = None
    try:
        view = FeatureNavigationCenter(
            root, _NeverDiagnostics(), _HoldExecutor(),
            on_open=lambda _feature_id: (_ for _ in ()).throw(
                AssertionError("visual regression must not open a business feature")
            ),
        )
        view.window.geometry(geometry)
        root.update_idletasks()
        root.update()
        selection = view.tree.selection()
        assert selection
        displayed_columns = int(view.tree.column("#0", "width")) + int(
            view.tree.column("state", "width")
        )
        assert displayed_columns <= view.tree.winfo_width()
        assert displayed_columns >= min_columns - 5
        assert view.tree.heading("state", "text") == "当前状态"

        view.window.geometry("760x500")
        root.update_idletasks()
        root.update()
        assert view.tree.selection() == selection
        displayed_columns = int(view.tree.column("#0", "width")) + int(
            view.tree.column("state", "width")
        )
        assert displayed_columns <= view.tree.winfo_width()
    finally:
        if view is not None:
            view.close()
