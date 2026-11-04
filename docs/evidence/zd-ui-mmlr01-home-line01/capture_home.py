"""Capture isolated real Tk home windows for HOME-LINE01 review.

This harness builds SuperBrainApp's production Tk widget tree only. It does not
construct services, open a database, sample hardware, or execute button callbacks.
Pillow is capture-time tooling only and is not a product dependency.
"""
from __future__ import annotations

import argparse
import ctypes
from ctypes import wintypes
import hashlib
import json
import platform
from pathlib import Path
import re
import subprocess
import sys
import tkinter as tk
from tkinter import ttk

from PIL import Image

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "src"))

from super_brain import app as app_module  # noqa: E402
from super_brain.brand_assets import apply_brand  # noqa: E402
from super_brain.ui_preferences import UIPreferences, apply_preferences  # noqa: E402


CALLBACK_NAMES = (
    "_show_monitor_home", "open_trends", "open_automation_center",
    "open_skills_center", "open_settings_center", "open_quick_command_center",
    "open_quick_control_panel", "open_feature_navigation", "open_scenario_center",
    "open_file_workspace", "open_window_center", "open_proactive_coordination",
    "open_device_profile", "open_health_records", "toggle_monitoring", "close",
)


class _BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = (
        ("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG),
        ("biHeight", wintypes.LONG), ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG),
        ("biYPelsPerMeter", wintypes.LONG), ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    )


class _RGBQUAD(ctypes.Structure):
    _fields_ = (
        ("rgbBlue", ctypes.c_ubyte), ("rgbGreen", ctypes.c_ubyte),
        ("rgbRed", ctypes.c_ubyte), ("rgbReserved", ctypes.c_ubyte),
    )


class _BITMAPINFO(ctypes.Structure):
    _fields_ = (("bmiHeader", _BITMAPINFOHEADER), ("bmiColors", _RGBQUAD * 1))


def _git_blob_sha(path: Path) -> str:
    result = subprocess.run(
        ["git", "hash-object", "--no-filters", str(path)],
        cwd=REPO_ROOT, check=True, capture_output=True, text=True,
    )
    return result.stdout.strip()


def _capture_tk_client(hwnd: int) -> Image.Image:
    """Capture only the Tk HWND client DC; never read the desktop or other windows."""
    user32 = ctypes.windll.user32
    gdi32 = ctypes.windll.gdi32
    rect = wintypes.RECT()
    user32.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user32.GetClientRect.restype = wintypes.BOOL
    if not user32.GetClientRect(hwnd, ctypes.byref(rect)):
        raise OSError("GetClientRect failed for the Tk root window")
    width, height = int(rect.right - rect.left), int(rect.bottom - rect.top)
    if width <= 0 or height <= 0:
        raise RuntimeError("Tk client area is empty; capture was stopped")

    source_dc = user32.GetDC(hwnd)
    if not source_dc:
        raise OSError("GetDC failed for the Tk root window")
    memory_dc = None
    bitmap = None
    previous = None
    try:
        memory_dc = gdi32.CreateCompatibleDC(source_dc)
        bitmap = gdi32.CreateCompatibleBitmap(source_dc, width, height)
        if not memory_dc or not bitmap:
            raise OSError("Could not create an isolated capture bitmap")
        previous = gdi32.SelectObject(memory_dc, bitmap)
        if not previous:
            raise OSError("SelectObject failed for the isolated capture bitmap")
        if not gdi32.BitBlt(
            memory_dc, 0, 0, width, height, source_dc, 0, 0, 0x00CC0020,
        ):
            raise OSError("BitBlt failed for the Tk client device context")
        gdi32.SelectObject(memory_dc, previous)
        previous = None

        info = _BITMAPINFO()
        info.bmiHeader = _BITMAPINFOHEADER(
            ctypes.sizeof(_BITMAPINFOHEADER), width, -height,
            1, 32, 0, width * height * 4, 0, 0, 0, 0,
        )
        pixels = (ctypes.c_ubyte * (width * height * 4))()
        rows = gdi32.GetDIBits(
            memory_dc, bitmap, 0, height, ctypes.byref(pixels),
            ctypes.byref(info), 0,
        )
        if rows != height:
            raise OSError(f"GetDIBits returned {rows} rows; expected {height}")
        return Image.frombytes("RGB", (width, height), bytes(pixels), "raw", "BGRX")
    finally:
        if previous:
            gdi32.SelectObject(memory_dc, previous)
        if bitmap:
            gdi32.DeleteObject(bitmap)
        if memory_dc:
            gdi32.DeleteDC(memory_dc)
        user32.ReleaseDC(hwnd, source_dc)


def _dpi_for_window(hwnd: int) -> int | None:
    try:
        getter = ctypes.windll.user32.GetDpiForWindow
        getter.argtypes = [wintypes.HWND]
        getter.restype = wintypes.UINT
        return int(getter(hwnd))
    except (AttributeError, OSError):
        return None


def _capture_one(*, output_dir: Path, name: str, width: int, height: int,
                 theme: str, product_sha: str, app_blob_sha: str) -> dict:
    root = tk.Tk()
    try:
        app = app_module.SuperBrainApp.__new__(app_module.SuperBrainApp)
        app.root = root
        app.ui_preferences = UIPreferences(theme=theme, density="standard")
        app._ui_preferences_notice = None
        app._quick_control_panel = None

        def inert(*_args, **_kwargs):
            return None

        for callback_name in CALLBACK_NAMES:
            setattr(app, callback_name, inert)

        app._build_widgets(Path("synthetic-home-line01"))
        apply_preferences(ttk.Style(root), root, app.ui_preferences)
        app._configure_dashboard_styles(ttk.Style(root))
        apply_brand(root, theme=theme)
        root.protocol("WM_DELETE_WINDOW", root.destroy)

        screen_width = root.winfo_screenwidth()
        screen_height = root.winfo_screenheight()
        if width > screen_width - 16 or height > screen_height - 16:
            raise RuntimeError(
                f"Requested client size {width}x{height} exceeds available screen "
                f"{screen_width}x{screen_height}; capture was not taken."
            )
        x = max(0, (screen_width - width) // 2)
        y = max(0, (screen_height - height) // 2)
        root.geometry(f"{width}x{height}+{x}+{y}")
        root.deiconify()
        root.update_idletasks()
        root.update()
        root.lift()
        root.attributes("-topmost", True)
        root.update()

        hwnd = int(root.winfo_id())
        image = _capture_tk_client(hwnd)
        try:
            output_path = output_dir / f"{name}.png"
            image.save(output_path, format="PNG", optimize=True)
            client_pixels = list(image.size)
        finally:
            image.close()

        metadata = {
            "capture": output_path.name,
            "capture_sha256": hashlib.sha256(output_path.read_bytes()).hexdigest(),
            "product_commit_sha": product_sha,
            "product_app_py_blob_sha": app_blob_sha,
            "runtime_source": "SuperBrainApp._build_widgets actual Tk/ttk widget tree",
            "capture_source": "Win32 BitBlt from this Tk HWND client DC only",
            "title_bar": "Native Windows title bar excluded; capture is exact Tk client area",
            "synthetic_data": True,
            "business_callbacks": "Inert; no route, monitor, file, app, database, or system action executed",
            "data_state": {
                "cpu": app.cpu_var.get(),
                "memory": app.memory_var.get(),
                "frequency": app.freq_var.get(),
                "power": app.power_var.get(),
                "monitor": app.status_var.get(),
                "history": app.history_empty_label.cget("text"),
            },
            "environment": {
                "os": platform.platform(),
                "windows_build": platform.version(),
                "python": sys.version.split()[0],
                "python_architecture": platform.architecture()[0],
                "tk": root.tk.call("info", "patchlevel"),
                "screen_tk_pixels": [screen_width, screen_height],
                "window_client_tk_pixels": [root.winfo_width(), root.winfo_height()],
                "capture_client_pixels": client_pixels,
                "window_dpi": _dpi_for_window(hwnd),
                "tk_scaling": float(root.tk.call("tk", "scaling")),
                "theme": theme,
                "density": "standard",
            },
        }
        (output_dir / f"{name}.json").write_text(
            json.dumps(metadata, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        return metadata
    finally:
        root.destroy()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--product-sha", required=True)
    parser.add_argument("--app-blob-sha", required=True)
    args = parser.parse_args()
    if not re.fullmatch(r"[0-9a-f]{40}", args.product_sha):
        raise SystemExit("--product-sha must be a full 40-character SHA")
    if not re.fullmatch(r"[0-9a-f]{40}", args.app_blob_sha):
        raise SystemExit("--app-blob-sha must be a full Git blob SHA")
    actual_blob = _git_blob_sha(REPO_ROOT / "src/super_brain/app.py")
    if actual_blob != args.app_blob_sha:
        raise SystemExit(
            f"app.py identity mismatch: expected {args.app_blob_sha}, got {actual_blob}"
        )
    output_dir = Path(__file__).resolve().parent / "screenshots"
    output_dir.mkdir(parents=True, exist_ok=True)
    captures = (
        ("home-light-1366x768", 1366, 768, "light"),
        ("home-dark-1366x768", 1366, 768, "dark"),
        ("home-compact-900x650", 900, 650, "light"),
        ("home-wide-1450x800", 1450, 800, "light"),
    )
    results = [
        _capture_one(
            output_dir=output_dir, name=name, width=width, height=height,
            theme=theme, product_sha=args.product_sha, app_blob_sha=args.app_blob_sha,
        )
        for name, width, height, theme in captures
    ]
    (Path(__file__).resolve().parent / "capture-manifest.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
    )
    for item in results:
        print(
            f"PASS {item['capture']} {item['environment']['window_client_tk_pixels']} "
            f"client={item['environment']['capture_client_pixels']} "
            f"sha256={item['capture_sha256']}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

