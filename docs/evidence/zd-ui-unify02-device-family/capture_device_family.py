from __future__ import annotations

import argparse
import ctypes
import ctypes.wintypes
import hashlib
import json
import platform
import sys
import time
from pathlib import Path
from types import SimpleNamespace
import tkinter as tk
from tkinter import ttk

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from super_brain import app as app_module
from super_brain.ui_preferences import UIPreferences, apply_preferences

BASELINE_SHA = "880ce3c500bdf11b1c55002da44e2430c2eec457"


def synthetic_store(dense: bool):
    if not dense:
        facts, history, diagnostics, cases = [], [], [], []
    else:
        facts = [
            {"fact_key": "cpu_name", "fact_value": "合成设备示例 · AMD Ryzen(TM) 9 9999HX Engineering Sample", "provenance": "automatic", "evidence_source": "合成来源：Windows 本机只读采样示例 / CPU descriptor", "recorded_at_utc": "2026-11-04T02:11:00", "notes": "仅用于界面排版，非真实设备数据。"},
            {"fact_key": "physical_memory_bytes", "fact_value": str(32 * 1024**3), "provenance": "automatic", "evidence_source": "合成来源：MemoryStatus test fixture · device-profile synthetic", "recorded_at_utc": "2026-11-04T02:11:02", "notes": "密集文字示例，用于检查中文换行与来源可读性。"},
            {"fact_key": "system_model", "fact_value": "测试显示适配器 · Example Graphics 7000 Ti / 16 GB", "provenance": "manual", "evidence_source": "合成人工记录：仅用于视觉测试", "recorded_at_utc": "2026-11-04T02:12:00", "notes": "长名称与来源字段。"},
        ]
        history = [dict(item) for item in facts[:2]] + [
            {"fact_key": "cpu_name", "fact_value": "合成设备示例 · AMD Ryzen(TM) 9 9999HX Engineering Sample rev. B", "provenance": "automatic", "recorded_at_utc": f"2026-11-0{day}T02:11:00"}
            for day in range(1, 5)
        ]
        diagnostics = [{"occurred_at_utc": "2026-11-04T02:43:00", "provider": "合成诊断工具 Example-Diagnostic-01", "result": "合成记录：这段长中文用于检查来源与说明是否清晰。", "evidence_source": "synthetic-only://diagnostic/evidence", "confidence": 0.82, "health_case_id": 701}]
        cases = [{"id": 701, "title": "合成候选记录：显卡驱动 / 超长中文说明与状态标签可读性验证（非真实故障）", "status": "monitoring", "category": "display_adapter", "occurrence_count": 4, "provenance": "automatic", "evidence_source": "合成事件来源：local-fixture://display-adapter/synthetic-only", "confidence": 0.71, "created_at_utc": "2026-11-04T01:20:00", "updated_at_utc": "2026-11-04T02:40:00", "details": "合成说明：此记录只用于验证长中文、英文硬件标识、来源路径、时间与说明文字在详情区中的换行及垂直滚动。不会触发任何设备操作。"}]
    def forbidden(*_args, **_kwargs):
        raise AssertionError("business write/refresh callback must not run during capture")
    return SimpleNamespace(
        latest_device_facts=lambda: facts,
        device_fact_history=lambda: history,
        diagnostic_records=lambda *_args, **_kwargs: diagnostics,
        health_cases=lambda: cases,
        case_occurrences=lambda case_id: ([{"occurred_at_utc": "2026-11-04T02:41:00", "evidence_source": "合成采样窗口：2026-11-04T02:35Z"}] if dense and case_id == 701 else []),
        health_notes=lambda case_id: ([{"id": 8801, "note_kind": "question", "resolved_at_utc": None, "created_at_utc": "2026-11-04T02:42:00", "content": "合成待确认问题：请核对 Example Graphics 7000 Ti 的版本说明与驱动来源（不执行确认）。"}] if dense and case_id == 701 else []),
        create_health_case=forbidden, add_health_note=forbidden,
        resolve_health_case=forbidden, resolve_health_note=forbidden,
        add_diagnostic_record=forbidden,
    )


def win32_setup():
    user32, gdi32 = ctypes.windll.user32, ctypes.windll.gdi32
    user32.GetWindowDC.argtypes = [ctypes.wintypes.HWND]
    user32.GetWindowDC.restype = ctypes.wintypes.HDC
    user32.ReleaseDC.argtypes = [ctypes.wintypes.HWND, ctypes.wintypes.HDC]
    user32.GetWindowRect.argtypes = [ctypes.wintypes.HWND, ctypes.POINTER(ctypes.wintypes.RECT)]
    user32.GetClientRect.argtypes = [ctypes.wintypes.HWND, ctypes.POINTER(ctypes.wintypes.RECT)]
    user32.GetDpiForWindow.argtypes = [ctypes.wintypes.HWND]
    user32.GetDpiForWindow.restype = ctypes.wintypes.UINT
    gdi32.CreateCompatibleDC.argtypes = [ctypes.wintypes.HDC]
    gdi32.CreateCompatibleDC.restype = ctypes.wintypes.HDC
    gdi32.CreateCompatibleBitmap.argtypes = [ctypes.wintypes.HDC, ctypes.c_int, ctypes.c_int]
    gdi32.CreateCompatibleBitmap.restype = ctypes.wintypes.HBITMAP
    gdi32.SelectObject.argtypes = [ctypes.wintypes.HDC, ctypes.wintypes.HGDIOBJ]
    gdi32.SelectObject.restype = ctypes.wintypes.HGDIOBJ
    gdi32.BitBlt.argtypes = [ctypes.wintypes.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.wintypes.HDC, ctypes.c_int, ctypes.c_int, ctypes.wintypes.DWORD]
    gdi32.BitBlt.restype = ctypes.wintypes.BOOL
    gdi32.GetDIBits.argtypes = [ctypes.wintypes.HDC, ctypes.wintypes.HBITMAP, ctypes.wintypes.UINT, ctypes.wintypes.UINT, ctypes.c_void_p, ctypes.c_void_p, ctypes.wintypes.UINT]
    gdi32.GetDIBits.restype = ctypes.c_int
    gdi32.DeleteObject.argtypes = [ctypes.wintypes.HGDIOBJ]
    gdi32.DeleteDC.argtypes = [ctypes.wintypes.HDC]
    return user32, gdi32


def capture_window(hwnd: int, destination: Path) -> dict:
    from PIL import Image
    user32, gdi32 = win32_setup()
    rect, client = ctypes.wintypes.RECT(), ctypes.wintypes.RECT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(rect)) or not user32.GetClientRect(hwnd, ctypes.byref(client)):
        raise ctypes.WinError()
    width, height = rect.right - rect.left, rect.bottom - rect.top
    window_dc = user32.GetWindowDC(hwnd)
    if not window_dc:
        raise ctypes.WinError()
    memory_dc = gdi32.CreateCompatibleDC(window_dc)
    bitmap = gdi32.CreateCompatibleBitmap(window_dc, width, height)
    old_bitmap = gdi32.SelectObject(memory_dc, bitmap)
    try:
        if not gdi32.BitBlt(memory_dc, 0, 0, width, height, window_dc, 0, 0, 0x00CC0020):
            raise ctypes.WinError()
        class BITMAPINFOHEADER(ctypes.Structure):
            _fields_ = [("biSize", ctypes.wintypes.DWORD), ("biWidth", ctypes.wintypes.LONG), ("biHeight", ctypes.wintypes.LONG), ("biPlanes", ctypes.wintypes.WORD), ("biBitCount", ctypes.wintypes.WORD), ("biCompression", ctypes.wintypes.DWORD), ("biSizeImage", ctypes.wintypes.DWORD), ("biXPelsPerMeter", ctypes.wintypes.LONG), ("biYPelsPerMeter", ctypes.wintypes.LONG), ("biClrUsed", ctypes.wintypes.DWORD), ("biClrImportant", ctypes.wintypes.DWORD)]
        class BITMAPINFO(ctypes.Structure):
            _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", ctypes.c_uint32 * 3)]
        info = BITMAPINFO()
        info.bmiHeader.biSize, info.bmiHeader.biWidth, info.bmiHeader.biHeight = ctypes.sizeof(BITMAPINFOHEADER), width, -height
        info.bmiHeader.biPlanes, info.bmiHeader.biBitCount, info.bmiHeader.biCompression = 1, 32, 0
        buffer = (ctypes.c_ubyte * (width * height * 4))()
        gdi32.SelectObject(memory_dc, old_bitmap)
        rows = gdi32.GetDIBits(memory_dc, bitmap, 0, height, ctypes.byref(buffer), ctypes.byref(info), 0)
        if rows != height:
            raise ctypes.WinError()
        image = Image.frombuffer("RGB", (width, height), bytes(buffer), "raw", "BGRX", 0, 1).copy()
        destination.parent.mkdir(parents=True, exist_ok=True)
        image.save(destination, format="PNG", optimize=False)
        return {"window_width": width, "window_height": height, "client_width": client.right, "client_height": client.bottom, "window_dpi": int(user32.GetDpiForWindow(hwnd))}
    finally:
        gdi32.SelectObject(memory_dc, old_bitmap)
        gdi32.DeleteObject(bitmap)
        gdi32.DeleteDC(memory_dc)
        user32.ReleaseDC(hwnd, window_dc)


def make_app(theme: str, dense: bool):
    root = tk.Tk()
    root.title("合成测试父窗口 · 不含业务数据")
    root.geometry("240x110+20+20")
    preferences = UIPreferences(theme=theme)
    apply_preferences(ttk.Style(root), root, preferences)
    app = app_module.SuperBrainApp.__new__(app_module.SuperBrainApp)
    app.root = root
    app.ui_preferences = preferences
    app._simple_windows = {}
    app.store = synthetic_store(dense)
    app.profile = SimpleNamespace(refresh_automatic_facts=lambda: None, add_manual_fact=lambda *_a, **_k: None)
    summary = {"sample_count": 48, "event_count": 4, "unresolved_cases": [1]} if dense else {"sample_count": 0, "event_count": 0, "unresolved_cases": []}
    summary_text = ("合成趋势示例（非实际设备数据）\n\n样本数：48\n\nCPU 利用率仅为合成文本，用于验证长中文说明与英文型号 Example-CPU-9999H 的换行和阅读。\n\n采样空档：合成说明，不代表真实记录。\n" * 4) if dense else ""
    app.trends = SimpleNamespace(summarize=lambda: summary, format_text=lambda _summary: summary_text)
    return root, app


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage", choices=("before", "after"), required=True)
    parser.add_argument("--sha", default=BASELINE_SHA)
    parser.add_argument("--output", type=Path, default=ROOT / "docs/evidence/zd-ui-unify02-device-family")
    args = parser.parse_args()
    stage_dir = args.output / "screenshots" / args.stage
    records, methods = [], {"profile": "open_device_profile", "trends": "open_trends", "health": "open_health_records"}
    window_keys = {"profile": "device_profile", "trends": "device_trends", "health": "health_records"}
    for theme in ("light", "dark"):
        for data_state in ("empty", "dense"):
            root, app = make_app(theme, data_state == "dense")
            try:
                for page, method in methods.items():
                    getattr(app, method)()
                    window = app._simple_windows[window_keys[page]]
                    compact = args.stage == "after" and page == "health" and theme == "dark" and data_state == "dense"
                    if compact:
                        window.geometry("820x590+60+60")
                    root.update_idletasks()
                    root.update()
                    time.sleep(0.12)
                    hwnd = int(window.winfo_id())
                    suffix = "-compact" if compact else ""
                    filename = f"{page}-{theme}-{data_state}{suffix}.png"
                    target = stage_dir / filename
                    metrics = capture_window(hwnd, target)
                    metrics.update({
                        "page": page, "theme": theme, "data_state": data_state,
                        "product_sha": args.sha, "python": platform.python_version(),
                        "windows": platform.platform(), "tk": str(tk.TclVersion),
                        "tk_scaling": float(root.tk.call("tk", "scaling")),
                        "font_family": app_module.font_family_for(root),
                        "display_size": [root.winfo_screenwidth(), root.winfo_screenheight()],
                        "physical_display_scaling": "UNKNOWN; Tk scaling is not a physical DPI measurement",
                        "data_source": "synthetic in-memory stores and trend summaries only; no user database, sampler or live service; write callbacks were forbidden or no-ops",
                        "capture_source": "actual Tk Toplevel HWND via GetWindowDC/BitBlt/GetDIBits; no desktop capture",
                        "png_sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
                    })
                    records.append({"file": f"screenshots/{args.stage}/{filename}", **metrics})
                    app._close_simple_window(window_keys[page], window)
                    root.update()
            finally:
                root.destroy()
    manifest = {"stage": args.stage, "product_sha": args.sha, "screenshots": records}
    args.output.mkdir(parents=True, exist_ok=True)
    manifest_path = args.output / f"screenshot-manifest-{args.stage}.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
