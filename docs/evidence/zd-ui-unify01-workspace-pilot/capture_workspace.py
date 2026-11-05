"""Capture isolated real Tk workspace windows with synthetic services only."""
from __future__ import annotations

import ctypes
from ctypes import wintypes
import hashlib
import json
import platform
from pathlib import Path
import sys
import tkinter as tk
from tkinter import ttk
from types import SimpleNamespace

from PIL import Image

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "src"))

from super_brain.automation import WorkspaceLaunchPreview, WorkspacePlanItem  # noqa: E402
from super_brain.automation_gui import AutomationCenterWindow  # noqa: E402
from super_brain.s1_ui_theme import font_family_for  # noqa: E402
from super_brain.ui_preferences import UIPreferences, apply_preferences  # noqa: E402
from super_brain import automation_gui  # noqa: E402


PRODUCT_SHA = "31fd1909481f766ed0714fbc1ba520a079927e45"
GUI_BLOB_SHA = "0c370c8b86ec3e172c2c1d386db527e74828c1e0"
LONG_NAME = "研发协作与多显示器验证工作空间——长中文名称示例甲乙丙丁戊己庚辛壬癸"
LONG_DESCRIPTION = "用于合成界面检查的长中文说明；只展示布局，不会启动应用或访问任何目录。"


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
    _fields_ = (("rgbBlue", ctypes.c_ubyte), ("rgbGreen", ctypes.c_ubyte),
                ("rgbRed", ctypes.c_ubyte), ("rgbReserved", ctypes.c_ubyte))


class _BITMAPINFO(ctypes.Structure):
    _fields_ = (("bmiHeader", _BITMAPINFOHEADER), ("bmiColors", _RGBQUAD * 1))


def _capture_hwnd_client(hwnd: int) -> Image.Image:
    """Capture only the requested Tk window client DC; never capture the desktop."""
    user32, gdi32 = ctypes.windll.user32, ctypes.windll.gdi32
    rect = wintypes.RECT()
    user32.GetClientRect.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.RECT))
    user32.GetClientRect.restype = wintypes.BOOL
    if not user32.GetClientRect(hwnd, ctypes.byref(rect)):
        raise OSError("GetClientRect failed")
    width, height = int(rect.right - rect.left), int(rect.bottom - rect.top)
    source_dc = user32.GetDC(hwnd)
    if not source_dc or width <= 0 or height <= 0:
        raise OSError("Tk client area is unavailable")
    memory_dc = bitmap = previous = None
    try:
        memory_dc = gdi32.CreateCompatibleDC(source_dc)
        bitmap = gdi32.CreateCompatibleBitmap(source_dc, width, height)
        if not memory_dc or not bitmap:
            raise OSError("Could not create an isolated capture bitmap")
        previous = gdi32.SelectObject(memory_dc, bitmap)
        if not previous or not gdi32.BitBlt(memory_dc, 0, 0, width, height,
                                             source_dc, 0, 0, 0x00CC0020):
            raise OSError("Tk client capture failed")
        gdi32.SelectObject(memory_dc, previous)
        previous = None
        info = _BITMAPINFO()
        info.bmiHeader = _BITMAPINFOHEADER(ctypes.sizeof(_BITMAPINFOHEADER),
                                          width, -height, 1, 32, 0,
                                          width * height * 4, 0, 0, 0, 0)
        pixels = (ctypes.c_ubyte * (width * height * 4))()
        rows = gdi32.GetDIBits(memory_dc, bitmap, 0, height, ctypes.byref(pixels),
                               ctypes.byref(info), 0)
        if rows != height:
            raise OSError("Could not read all Tk client pixels")
        return Image.frombytes("RGB", (width, height), bytes(pixels), "raw", "BGRX")
    finally:
        if previous:
            gdi32.SelectObject(memory_dc, previous)
        if bitmap:
            gdi32.DeleteObject(bitmap)
        if memory_dc:
            gdi32.DeleteDC(memory_dc)
        user32.ReleaseDC(hwnd, source_dc)


def _window_dpi(hwnd: int) -> int | None:
    try:
        getter = ctypes.windll.user32.GetDpiForWindow
        getter.argtypes = (wintypes.HWND,)
        getter.restype = wintypes.UINT
        return int(getter(hwnd))
    except (AttributeError, OSError):
        return None


class _SyntheticStore:
    def __init__(self):
        self.targets = [
            {"id": 1, "display_name": "合成文本编辑器"},
            {"id": 2, "display_name": "合成参考资料目录"},
        ]

    def application_targets(self):
        return self.targets

    def list_file_directories(self):
        return []

    def file_directory_grant(self, *_args):
        return None

    def workspace(self, workspace_id):
        if workspace_id != "synthetic-workspace-01":
            return None
        return {"workspace_id": workspace_id, "name": LONG_NAME,
                "description": LONG_DESCRIPTION, "enabled": True, "version": 1}

    def workspace_items(self, _workspace_id):
        return ({"target_type": "application", "target_id": 1},
                {"target_type": "directory", "target_id": 2})

    def workspace_run(self, _run_id):
        return None

    def workspace_runs(self, *_args, **_kwargs):
        return []

    def workspace_run_items(self, _run_id):
        return []


class _SyntheticWorkspaceService:
    def __init__(self, tasks):
        self.store = tasks.store

    def list_workspaces(self):
        if getattr(self.store, "empty", False):
            return []
        return [{"workspace_id": "synthetic-workspace-01", "name": LONG_NAME,
                 "description": LONG_DESCRIPTION, "enabled": True,
                 "items": [{"target_id": 1}, {"target_id": 2}]}]

    def list_favorites(self, **_kwargs):
        return []

    def _describe_target(self, kind, target_id):
        return {
            "display_name": "合成文本编辑器" if kind == "application" else "合成参考资料目录",
            "target_path": "合成目标路径（未访问）" if kind == "application"
            else "合成目录路径（未打开）",
        }


class _SyntheticClipboardService:
    def __init__(self, _tasks):
        pass


class _InertClipboard:
    def __init__(self, **_kwargs):
        pass


def _build_window(theme: str, *, empty: bool):
    root = tk.Tk()
    root.withdraw()
    root.geometry("500x300+0+0")
    prefs = UIPreferences(theme=theme, density="standard")
    apply_preferences(ttk.Style(root), root, prefs)
    store = _SyntheticStore()
    store.empty = empty
    tasks = SimpleNamespace(store=store)
    with (
        __import__("unittest.mock", fromlist=["patch"]).patch.object(
            automation_gui, "WorkspaceService", _SyntheticWorkspaceService),
        __import__("unittest.mock", fromlist=["patch"]).patch.object(
            automation_gui, "ClipboardTaskService", _SyntheticClipboardService),
        __import__("unittest.mock", fromlist=["patch"]).patch.object(
            automation_gui, "WindowsClipboard", _InertClipboard),
    ):
        center = AutomationCenterWindow(root, tasks, launcher=None, executor=None)
    if not empty:
        center.refresh_workspaces(select_id="synthetic-workspace-01")
    return root, center, prefs


def _capture(name: str, theme: str, width: int, height: int,
             *, empty: bool = False, preview: bool = False) -> dict:
    root, center, prefs = _build_window(theme, empty=empty)
    output = Path(__file__).resolve().parent / "screenshots"
    output.mkdir(parents=True, exist_ok=True)
    try:
        screen_w, screen_h = root.winfo_screenwidth(), root.winfo_screenheight()
        if width > screen_w - 16 or height > screen_h - 80:
            raise RuntimeError("requested window does not fit the current screen")
        x, y = max(0, (screen_w - width) // 2), max(0, (screen_h - height) // 2)
        center.window.geometry(f"{width}x{height}+{x}+{y}")
        center.window.deiconify()
        center.window.update_idletasks()
        center.window.update()
        center.window.lift()
        center.window.attributes("-topmost", True)
        center.window.update()
        hwnd = int(center.window.winfo_id())
        image = _capture_hwnd_client(hwnd)
        try:
            path = output / f"{name}.png"
            image.save(path, format="PNG", optimize=True)
            client = list(image.size)
        finally:
            image.close()
        metadata = {
            "capture": path.name,
            "capture_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "product_commit_sha": PRODUCT_SHA,
            "product_automation_gui_blob_sha": GUI_BLOB_SHA,
            "runtime_source": "AutomationCenterWindow production Tk/ttk widget tree",
            "capture_source": "Win32 BitBlt from this workspace Toplevel HWND client DC only",
            "synthetic_data": True,
            "service_mode": "synthetic fake store/workspace service; no SQLite or application services",
            "callbacks": "No command, save, delete, preview-confirm, clipboard, launch, or file action invoked",
            "empty_state": empty,
            "preview_dialog": False,
            "environment": {
                "os": platform.platform(), "windows_build": platform.version(),
                "python": sys.version.split()[0], "python_architecture": platform.architecture()[0],
                "tk": root.tk.call("info", "patchlevel"),
                "screen_tk_pixels": [screen_w, screen_h],
                "window_client_tk_pixels": [center.window.winfo_width(), center.window.winfo_height()],
                "capture_client_pixels": client,
                "window_dpi": _window_dpi(hwnd),
                "tk_scaling": float(root.tk.call("tk", "scaling")),
                "theme": theme, "density": prefs.density,
                "font_family": font_family_for(root),
            },
        }
        if preview:
            # Show the real confirmation dialog with a synthetic plan. No confirm callback is invoked.
            item = WorkspacePlanItem(
                item_index=0, target_type="application", target_id=1,
                display_name="合成文本编辑器", target_path="合成路径（未访问）", state="ready",
            )
            synthetic = WorkspaceLaunchPreview(
                run_id="synthetic-run-01", task_id="synthetic-task-01",
                workspace_id="synthetic-workspace-01", workspace_name=LONG_NAME,
                workspace_version=1, device_state="unknown", device_warning="", items=(item,),
            )
            center._show_workspace_preview(synthetic)
            dialog = center._workspace_preview_dialog
            dialog.geometry(f"820x580+{x}+{y}")
            dialog.update_idletasks()
            dialog.update()
            dialog.lift()
            dialog.attributes("-topmost", True)
            dialog.update()
            dialog_hwnd = int(dialog.winfo_id())
            dialog_image = _capture_hwnd_client(dialog_hwnd)
            try:
                dialog_path = output / f"{name}-preview.png"
                dialog_image.save(dialog_path, format="PNG", optimize=True)
                dialog_client = list(dialog_image.size)
            finally:
                dialog_image.close()
            metadata["preview_dialog"] = True
            metadata["preview_capture"] = dialog_path.name
            metadata["preview_capture_sha256"] = hashlib.sha256(dialog_path.read_bytes()).hexdigest()
            metadata["preview_client_tk_pixels"] = dialog_client
            metadata["preview_source"] = "Synthetic WorkspaceLaunchPreview; confirm action not invoked"
        (output / f"{name}.json").write_text(
            json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
        )
        return metadata
    finally:
        root.destroy()


def main():
    captures = [
        _capture("workspace-after-light-1040x760-empty", "light", 1040, 760, empty=True),
        _capture("workspace-after-dark-1040x760-long", "dark", 1040, 760),
        _capture("workspace-after-light-1040x760-long", "light", 1040, 760),
        _capture("workspace-after-compact-820x620-long", "light", 820, 620),
        _capture("workspace-after-preview-820x580", "light", 820, 580, preview=True),
        _capture("workspace-after-dark-preview-820x580", "dark", 820, 580, preview=True),
    ]
    (Path(__file__).resolve().parent / "capture-manifest-after.json").write_text(
        json.dumps(captures, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
    )
    for item in captures:
        print(f"PASS {item['capture']} client={item['environment']['capture_client_pixels']} sha256={item['capture_sha256']}")


if __name__ == "__main__":
    main()
