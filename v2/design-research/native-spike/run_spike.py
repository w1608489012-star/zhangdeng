"""Run isolated Qt Quick Basic samples offscreen and record repeatable evidence."""
from __future__ import annotations

import argparse
from importlib.metadata import version as package_version
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[3]
SPIKE = Path(__file__).resolve().parent
EVIDENCE = ROOT / "v2/design-research/evidence/native-spike"
PYTHON = Path(sys.executable)


def child(args: argparse.Namespace) -> int:
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    os.environ["QT_QUICK_BACKEND"] = "software"
    os.environ["QT_SCALE_FACTOR"] = str(args.scale)
    os.environ["QT_AUTO_SCREEN_SCALE_FACTOR"] = "0"
    os.environ["QT_ENABLE_HIGHDPI_SCALING"] = "1"

    from PySide6.QtCore import QCoreApplication, QEvent, QEventLoop, QTimer, Qt
    from PySide6.QtGui import QFontDatabase, QFontInfo, QKeyEvent
    from PySide6.QtQuick import QQuickWindow
    from PySide6.QtQuickControls2 import QQuickStyle
    from PySide6.QtTest import QTest
    from PySide6.QtQml import QQmlApplicationEngine
    from PySide6.QtGui import QGuiApplication
    import ctypes
    from ctypes import wintypes

    QQuickStyle.setStyle("Basic")
    started = time.perf_counter()
    app = QGuiApplication(sys.argv[:1])
    font_file = Path(r"C:\Windows\Fonts\msyh.ttc")
    font_id = QFontDatabase.addApplicationFont(str(font_file)) if font_file.is_file() else -1
    loaded_font_families = QFontDatabase.applicationFontFamilies(font_id) if font_id >= 0 else []
    engine = QQmlApplicationEngine()
    warnings: list[str] = []
    engine.warnings.connect(lambda values: warnings.extend(str(v.toString()) for v in values))
    engine.load(str(SPIKE / "Main.qml"))
    if not engine.rootObjects():
        print(json.dumps({"ok": False, "reason": "QML_LOAD_FAILED", "warnings": warnings}))
        return 2
    window = engine.rootObjects()[0]
    window.setProperty("visible", False)
    window.setProperty("width", args.width)
    window.setProperty("height", args.height)
    window.setProperty("themeName", args.theme)
    window.setProperty("densityName", args.density)
    window.setProperty("visible", True)
    app.processEvents()
    loop = QEventLoop()
    QTimer.singleShot(1200, loop.quit)
    loop.exec()
    app.processEvents()
    first_frame_seconds = time.perf_counter() - started

    from PySide6.QtCore import QObject
    find = lambda name: window.findChild(QObject, name)
    preview = find("previewButton")
    dialog = find("previewDialog")
    field = find("inputField")
    list_view = find("virtualList")
    scroll_bar = find("virtualScrollBar")
    theme_picker = find("themePicker")
    density_picker = find("densityPicker")
    if any(value is None for value in (preview, dialog, field, list_view, scroll_bar, theme_picker, density_picker)):
        print(json.dumps({"ok": False, "reason": "QML_OBJECT_MISSING", "warnings": warnings}))
        return 3

    interactions: list[dict[str, object]] = []
    preview.forceActiveFocus(Qt.TabFocusReason)
    app.processEvents()
    focus_name = ""
    active = window.activeFocusItem()
    if active is not None:
        focus_name = active.objectName()
    before = int(window.property("previewOpenCount"))
    QTest.keyClick(window, Qt.Key_Return)
    app.processEvents()
    return_ok = bool(dialog.property("visible")) and int(window.property("previewOpenCount")) == before + 1
    interactions.append({"action": "Return", "pass": return_ok})
    QTest.keyClick(window, Qt.Key_Escape)
    app.processEvents()
    interactions.append({"action": "Escape cancels dialog", "pass": not bool(dialog.property("visible"))})

    preview.forceActiveFocus(Qt.TabFocusReason)
    app.processEvents()
    before = int(window.property("previewOpenCount"))
    QTest.keyClick(window, Qt.Key_Enter)
    app.processEvents()
    enter_ok = bool(dialog.property("visible")) and int(window.property("previewOpenCount")) == before + 1
    interactions.append({"action": "Keypad Enter", "pass": enter_ok})
    QTest.keyClick(window, Qt.Key_Escape)
    app.processEvents()

    preview.forceActiveFocus(Qt.TabFocusReason)
    app.processEvents()
    before = int(window.property("previewOpenCount"))
    QTest.keyClick(window, Qt.Key_Space)
    app.processEvents()
    space_ok = bool(dialog.property("visible")) and int(window.property("previewOpenCount")) == before + 1
    interactions.append({"action": "Space", "pass": space_ok})
    QTest.keyClick(window, Qt.Key_Escape)
    app.processEvents()

    field.forceActiveFocus(Qt.TabFocusReason)
    field.setProperty("text", "")
    for character in "probe42":
        key = Qt.Key(ord(character.upper())) if character.isalpha() else Qt.Key(ord(character))
        QCoreApplication.sendEvent(window, QKeyEvent(QEvent.KeyPress, key, Qt.NoModifier, character))
        QCoreApplication.sendEvent(window, QKeyEvent(QEvent.KeyRelease, key, Qt.NoModifier, character))
    app.processEvents()
    input_ok = field.property("text") == "probe42"
    interactions.append({"action": "TextField keyboard input", "pass": input_ok})

    original_theme = str(window.property("themeName"))
    theme_picker.forceActiveFocus(Qt.TabFocusReason)
    app.processEvents()
    QTest.keyClick(window, Qt.Key_Space)
    QTest.keyClick(window, Qt.Key_Up if theme_picker.property("currentIndex") == 1 else Qt.Key_Down)
    QTest.keyClick(window, Qt.Key_Return)
    QTest.qWait(120)
    theme_changed = str(window.property("themeName")) != original_theme
    interactions.append({"action": "Theme ComboBox keyboard change", "pass": theme_changed})
    switched_window_color = window.property("effectiveWindowColor").name()
    switched_expected_color = "#0a1a32" if window.property("themeName") == "night" else "#d8effd"
    interactions.append({"action": "Theme switch updates live palette", "pass": switched_window_color == switched_expected_color and theme_changed})
    original_density = str(window.property("densityName"))
    original_list_content_height = float(list_view.property("contentHeight"))
    density_picker.forceActiveFocus(Qt.TabFocusReason)
    app.processEvents()
    QTest.keyClick(window, Qt.Key_Space)
    QTest.qWait(120)
    QTest.keyClick(window, Qt.Key_Up if density_picker.property("currentIndex") == 1 else Qt.Key_Down)
    QTest.keyClick(window, Qt.Key_Return)
    QTest.qWait(120)
    density_changed = str(window.property("densityName")) != original_density
    density_layout_changed = float(list_view.property("contentHeight")) != original_list_content_height
    interactions.append({"action": "Density ComboBox keyboard change", "pass": density_changed and density_layout_changed, "density_changed": density_changed, "layout_changed": density_layout_changed})
    window.setProperty("themeName", args.theme)
    window.setProperty("densityName", args.density)
    theme_picker.setProperty("currentIndex", 1 if args.theme == "night" else 0)
    density_picker.setProperty("currentIndex", 1 if args.density == "compact" else 0)
    app.processEvents()

    content_height = float(list_view.property("contentHeight"))
    list_height = float(list_view.property("height"))
    delegate_count = int(window.property("liveDelegates"))
    virtualized = content_height > list_height and 0 < delegate_count < 1000
    interactions.append({"action": "10k row virtualized scrolling", "pass": virtualized})

    palette_window = window.property("effectiveWindowColor").name()
    palette_text = window.property("effectiveTextColor").name()
    expected_window = "#0a1a32" if args.theme == "night" else "#d8effd"
    palette_ok = palette_window.lower() == expected_window
    interactions.append({"action": "Dynamic Qt palette", "pass": palette_ok})
    effective_font = str(window.property("effectiveFontFamily"))
    font_names = QFontDatabase.families()
    font_available = effective_font in font_names or any("YaHei" in name for name in loaded_font_families)
    input_font = QFontInfo(field.property("font")).family()

    image = window.grabWindow()
    image_path = EVIDENCE / f"qml-{args.width}x{args.height}-{args.theme}-{args.density}-scale{args.scale}.png"
    image_path.parent.mkdir(parents=True, exist_ok=True)
    screenshot_ok = not image.isNull() and image.save(str(image_path))
    interactions.append({"action": "Offscreen QML screenshot", "pass": bool(screenshot_ok)})

    class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
        _fields_ = [("cb", ctypes.c_ulong), ("PageFaultCount", ctypes.c_ulong), ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t), ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t), ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t), ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]

    memory = PROCESS_MEMORY_COUNTERS()
    memory.cb = ctypes.sizeof(memory)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    psapi = ctypes.WinDLL("psapi", use_last_error=True)
    psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESS_MEMORY_COUNTERS), wintypes.DWORD]
    psapi.GetProcessMemoryInfo.restype = wintypes.BOOL
    current_process = kernel32.GetCurrentProcess()
    memory_ok = psapi.GetProcessMemoryInfo(current_process, ctypes.byref(memory), memory.cb)
    result = {
        "ok": all(bool(item["pass"]) for item in interactions),
        "window_logical": [args.width, args.height],
        "theme": args.theme,
        "density": args.density,
        "qt_scale_factor_simulation": args.scale,
        "qt_quick_style": QQuickStyle.name(),
        "window_palette": palette_window,
        "text_palette": palette_text,
        "expected_window_palette": expected_window,
        "chinese_font_installed": bool(font_available),
        "effective_font_family": effective_font,
        "input_resolved_font_family": input_font,
        "loaded_font_families": loaded_font_families,
        "available_cjk_families": [name for name in font_names if any(token in name.lower() for token in ("yahei", "noto sans sc", "simsun", "simhei", "dengxian"))],
        "active_focus_object": focus_name,
        "preview_open_count": int(window.property("previewOpenCount")),
        "list_model_rows": int(list_view.property("count")),
        "list_content_height": content_height,
        "list_view_height": list_height,
        "live_delegates": delegate_count,
        "peak_delegates": int(window.property("peakDelegates")),
        "startup_to_first_frame_seconds": round(first_frame_seconds, 3),
        "peak_working_set_mib": round(memory.PeakWorkingSetSize / 1048576, 1) if memory_ok else None,
        "screenshot": image_path.relative_to(ROOT).as_posix() if screenshot_ok else None,
        "interactions": interactions,
        "qml_warnings": warnings,
    }
    print(json.dumps(result, ensure_ascii=False))
    window.close()
    app.processEvents()
    return 0 if result["ok"] else 4


def parent() -> int:
    environment = {
        "python": platform.python_version(),
        "pytest": package_version("pytest"),
        "PySide6": package_version("PySide6"),
        "shiboken6": package_version("shiboken6"),
        "qt_style": "Basic",
        "platform": "Windows offscreen software rendering",
    }
    expected = {"python": "3.12.4", "pytest": "7.4.4", "PySide6": "6.8.3"}
    mismatches = [f"{key}={environment[key]} (expected {value})" for key, value in expected.items() if environment[key] != value]
    if mismatches:
        raise SystemExit("Untrusted Spike environment: " + ", ".join(mismatches))
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    cases = [
        (width, height, theme, density, 1.0)
        for width, height in ((900, 650), (1366, 768))
        for theme in ("sky", "night")
        for density in ("standard", "compact")
    ]
    dpi_cases = [(1366, 768, "sky", "standard", scale) for scale in (1.0, 1.25, 1.5)]
    results: list[dict[str, object]] = []
    for width, height, theme, density, scale in cases + dpi_cases:
        command = [str(PYTHON), str(Path(__file__).resolve()), "--child", "--width", str(width), "--height", str(height), "--theme", theme, "--density", density, "--scale", str(scale)]
        env = os.environ.copy()
        env.update({"QT_QPA_PLATFORM": "offscreen", "QT_QUICK_BACKEND": "software", "QT_SCALE_FACTOR": str(scale), "QT_AUTO_SCREEN_SCALE_FACTOR": "0", "QT_ENABLE_HIGHDPI_SCALING": "1"})
        completed = subprocess.run(command, cwd=ROOT, env=env, capture_output=True, timeout=45)
        decoded = completed.stdout.decode("utf-8", errors="replace").strip().splitlines()
        parsed: dict[str, object] = {"ok": False, "returncode": completed.returncode, "stdout_tail": decoded[-1][-4000:] if decoded else ""}
        if decoded:
            try:
                parsed = json.loads(decoded[-1])
                parsed["returncode"] = completed.returncode
            except json.JSONDecodeError:
                pass
        if completed.stderr:
            parsed["stderr_tail"] = completed.stderr.decode("utf-8", errors="replace")[-2000:]
        results.append(parsed)
        print(f"{width}x{height} {theme}/{density} scale={scale}: {'PASS' if parsed.get('ok') and completed.returncode == 0 else 'FAIL'}")
    summary = {
        "environment": environment,
        "real_visible_windows_gui": "NOT_RUN",
        "real_monitor_dpi": "NOT_RUN; Qt scale-factor simulations only",
        "case_count": len(results),
        "pass_count": sum(bool(item.get("ok")) and item.get("returncode") == 0 for item in results),
        "results": results,
    }
    (EVIDENCE / "qml-spike-summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0 if summary["pass_count"] == len(results) else 1


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--child", action="store_true")
    parser.add_argument("--width", type=int, default=1100)
    parser.add_argument("--height", type=int, default=720)
    parser.add_argument("--theme", choices=("sky", "night"), default="sky")
    parser.add_argument("--density", choices=("standard", "compact"), default="standard")
    parser.add_argument("--scale", type=float, default=1.0)
    args = parser.parse_args()
    return child(args) if args.child else parent()


if __name__ == "__main__":
    raise SystemExit(main())
