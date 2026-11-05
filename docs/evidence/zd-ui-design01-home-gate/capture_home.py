"""Capture the real home Tk widget tree with synthetic empty state only.

This is an evidence helper, not a product entry point. It deliberately does not
construct SuperBrainApp.__init__, open a LocalStore, create a data directory,
start a sampler, or invoke any application action.
"""

from __future__ import annotations

import argparse
import ctypes
import json
import platform
import sys
import tkinter as tk
from pathlib import Path
from tkinter import ttk

ROOT = Path(__file__).resolve().parents[3]
EXPECTED_PRODUCT_SHA = "0c1e736f00fea7986722716cd1e67be18eee28f5"
sys.path.insert(0, str(ROOT / "src"))

from super_brain import VERSION_LABEL, WINDOW_TITLE  # noqa: E402
from super_brain.app import SuperBrainApp  # noqa: E402
from super_brain.ui_preferences import UIPreferences, apply_preferences  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--theme", choices=("light", "dark"), required=True)
    parser.add_argument("--width", type=int, required=True)
    parser.add_argument("--height", type=int, required=True)
    parser.add_argument("--product-sha", required=True)
    parser.add_argument("--metadata-output", type=Path)
    args = parser.parse_args()

    if args.product_sha.lower() != EXPECTED_PRODUCT_SHA:
        parser.error(f"this evidence helper is locked to product SHA {EXPECTED_PRODUCT_SHA}")
    allowed_metadata_names = {
        ("light", 1366, 768): "home-after-light-1366x768.json",
        ("dark", 1366, 768): "home-after-dark-1366x768.json",
        ("light", 1450, 800): "home-after-wide-1450x800.json",
        ("light", 900, 650): "home-after-compact-900x650.json",
    }
    capture_key = (args.theme, args.width, args.height)
    if capture_key not in allowed_metadata_names:
        parser.error("only the four documented evidence window sizes and themes are allowed")
    if args.metadata_output is not None:
        output_root = Path(__file__).resolve().parent / "screenshots"
        if (
            not output_root.is_dir()
            or output_root.is_symlink()
            or (hasattr(output_root, "is_junction") and output_root.is_junction())
        ):
            parser.error("the dedicated screenshots directory is missing or redirected")
        expected_output = output_root / allowed_metadata_names[capture_key]
        requested_output = args.metadata_output.resolve()
        if args.metadata_output.is_symlink() or requested_output != expected_output.resolve():
            parser.error("metadata output must be the matching file in the dedicated screenshots directory")

    root = tk.Tk()
    root.title(WINDOW_TITLE)
    root.geometry(f"{args.width}x{args.height}+0+0")
    root.state("normal")
    root.protocol("WM_DELETE_WINDOW", root.destroy)

    app = SuperBrainApp.__new__(SuperBrainApp)
    app.root = root
    app.ui_preferences = UIPreferences(theme=args.theme, density="standard")
    app._ui_preferences_notice = None
    app._quick_control_panel = None
    def inert_home_action(*_args, **_kwargs):
        return None

    # Keep every homepage action inert: the screenshot harness exercises only
    # widget rendering and must not call any real app, service, or data path.
    # Override the action-spec factories as well as their current targets, so
    # a later product route change cannot silently connect a screenshot button
    # to an operational callback.
    safe_action_specs = (
        ("工作空间", inert_home_action),
        ("文件工具", inert_home_action),
        ("运行窗口", inert_home_action),
    )
    safe_header_action_specs = (
        ("快捷命令  Ctrl+K", inert_home_action),
        ("快速控制", inert_home_action),
    )
    app._dashboard_action_specs = lambda: safe_action_specs
    app._dashboard_header_action_specs = lambda: safe_header_action_specs
    for callback_name in (
        "_show_monitor_home",
        "open_trends",
        "open_automation_center",
        "open_skills_center",
        "open_settings_center",
        "open_quick_command_center",
        "open_quick_control_panel",
        "open_feature_navigation",
        "open_scenario_center",
        "open_file_workspace",
        "open_window_center",
        "open_proactive_coordination",
        "toggle_monitoring",
        "close",
    ):
        setattr(app, callback_name, lambda *args, **kwargs: None)
    app._build_widgets(Path.cwd())
    apply_preferences(ttk.Style(root), root, app.ui_preferences)
    root.update_idletasks()
    root.deiconify()
    root.update()
    root.lift()
    # A newly launched capture-only Tk process may otherwise remain minimized
    # behind the desktop client. Keep only this synthetic window topmost until
    # its screenshot is captured; closing the helper restores normal stacking.
    root.attributes("-topmost", True)
    root.focus_force()
    root.update_idletasks()
    root.update()

    def restore_capture_window() -> None:
        try:
            root.deiconify()
            root.state("normal")
            root.lift()
            root.focus_force()
        except tk.TclError:
            pass

    root.after(250, restore_capture_window)

    try:
        window_dpi = int(ctypes.windll.user32.GetDpiForWindow(root.winfo_id()))
    except (AttributeError, OSError, TypeError, ValueError):
        window_dpi = None
    try:
        monitor = ctypes.windll.user32.MonitorFromWindow(root.winfo_id(), 2)
        monitor_scale = ctypes.c_int()
        result = ctypes.windll.shcore.GetScaleFactorForMonitor(
            monitor, ctypes.byref(monitor_scale),
        )
        monitor_scale = int(monitor_scale.value) if result == 0 else None
    except (AttributeError, OSError, TypeError, ValueError):
        monitor_scale = None
    metadata = {
        "title": WINDOW_TITLE,
        "version_label": VERSION_LABEL,
        "product_source_sha": args.product_sha,
        "theme": args.theme,
        "requested_client_geometry": [args.width, args.height],
        "actual_client_geometry": [root.winfo_width(), root.winfo_height()],
        "tk_screen_coordinates": [root.winfo_screenwidth(), root.winfo_screenheight()],
        "tk_scaling": float(root.tk.call("tk", "scaling")),
        "window_dpi": window_dpi,
        "monitor_scale_api_percent": monitor_scale,
        "os_version": platform.version(),
        "python": platform.python_version(),
        "tk": root.tk.call("info", "patchlevel"),
        "data_scope": "synthetic empty state; no DB, sampler, app services, or user data",
        "monitor_state": "监测已暂停（capture-only; no controller initialized）",
        "sample_state": "等待首次采样 / 未知（no sample object or values injected）",
        "capture_scope": "the Tk application window only; capture via the Computer Use window API",
    }
    if args.metadata_output is not None:
        args.metadata_output.write_text(
            json.dumps(metadata, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    if sys.stdout is not None and hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        print(json.dumps(metadata, ensure_ascii=False), flush=True)

    def record_post_layout() -> None:
        post_layout = {
                "state": root.state(),
                "client_geometry": [root.winfo_width(), root.winfo_height()],
                "window_geometry": root.winfo_geometry(),
        }
        metadata["post_mainloop_layout"] = post_layout
        if args.metadata_output is not None:
            args.metadata_output.write_text(
                json.dumps(metadata, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
        if sys.stdout is not None:
            print("POST_LAYOUT " + json.dumps(post_layout), flush=True)

    root.after(1000, record_post_layout)

    # The capture operator closes the window after the screenshot. This timeout
    # is only a safety net against leaving a test window running indefinitely.
    root.after(180_000, root.destroy)
    root.mainloop()


if __name__ == "__main__":
    main()
