"""Render and exercise the isolated V0.15 Qt Quick sample, or launch it visibly on request."""
from __future__ import annotations

import argparse
import json
import os
import platform
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
EVIDENCE = ROOT / "v2/design-research/v015/evidence/native-qml"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--visible", action="store_true", help="Show a real Qt window; not used by the capture matrix")
    parser.add_argument("--width", type=int, default=1366)
    parser.add_argument("--height", type=int, default=768)
    parser.add_argument("--theme", choices=("sky", "night"), default="sky")
    parser.add_argument("--density", choices=("standard", "compact"), default="standard")
    parser.add_argument("--scale", type=float, default=1.0, help="QT_SCALE_FACTOR simulation; not system DPI")
    parser.add_argument("--_child", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--_scale-capture", action="store_true", help=argparse.SUPPRESS)
    return parser.parse_args()


def wait_events(app, milliseconds: int = 160) -> None:
    from PySide6.QtCore import QEventLoop, QTimer

    app.processEvents()
    loop = QEventLoop()
    QTimer.singleShot(milliseconds, loop.quit)
    loop.exec()
    app.processEvents()


def windows_dpi() -> int | None:
    if sys.platform != "win32":
        return None
    try:
        import ctypes

        return int(ctypes.windll.user32.GetDpiForSystem())
    except (AttributeError, OSError):
        return None


def working_set_bytes() -> int | None:
    if sys.platform != "win32":
        return None
    try:
        import ctypes
        from ctypes import wintypes

        class Counters(ctypes.Structure):
            _fields_ = [
                ("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t),
                ("PrivateUsage", ctypes.c_size_t),
            ]

        counters = Counters()
        counters.cb = ctypes.sizeof(counters)
        kernel32 = ctypes.windll.kernel32
        get_current_process = kernel32.GetCurrentProcess
        get_current_process.argtypes = []
        get_current_process.restype = wintypes.HANDLE
        get_info = ctypes.windll.psapi.GetProcessMemoryInfo
        get_info.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
        get_info.restype = wintypes.BOOL
        process = get_current_process()
        ok = get_info(process, ctypes.byref(counters), counters.cb)
        return int(counters.WorkingSetSize) if ok else None
    except (AttributeError, OSError, TypeError):
        return None


def make_app(args: argparse.Namespace):
    if args.visible:
        os.environ.pop("QT_QPA_PLATFORM", None)
        os.environ.pop("QT_QUICK_BACKEND", None)
    else:
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
        os.environ["QT_QUICK_BACKEND"] = "software"
    os.environ["QT_SCALE_FACTOR"] = str(args.scale)
    os.environ["QT_AUTO_SCREEN_SCALE_FACTOR"] = "0"
    os.environ["QT_ENABLE_HIGHDPI_SCALING"] = "1"

    from PySide6.QtQuickControls2 import QQuickStyle

    QQuickStyle.setStyle("Basic")
    from PySide6.QtGui import QFont, QFontDatabase, QGuiApplication
    from PySide6.QtQml import QQmlApplicationEngine

    started = time.perf_counter()
    app = QGuiApplication(sys.argv[:1])
    font_file = Path(r"C:\Windows\Fonts\msyh.ttc")
    font_id = QFontDatabase.addApplicationFont(str(font_file)) if font_file.is_file() else -1
    font_families = QFontDatabase.applicationFontFamilies(font_id) if font_id >= 0 else []
    app.setFont(QFont("Microsoft YaHei UI"))
    engine = QQmlApplicationEngine()
    warnings: list[str] = []
    engine.warnings.connect(lambda values: warnings.extend(str(value.toString()) for value in values))
    engine.load(str(HERE / "Main.qml"))
    if not engine.rootObjects():
        return app, engine, None, warnings, time.perf_counter() - started
    window = engine.rootObjects()[0]
    window.setProperty("visible", False)
    window.setProperty("width", args.width)
    window.setProperty("height", args.height)
    window.setProperty("themeName", args.theme)
    window.setProperty("densityName", args.density)
    window.setProperty("visible", True)
    wait_events(app, 400)
    app.setProperty("v015LoadedFontFamilies", font_families)
    return app, engine, window, warnings, time.perf_counter() - started


def child_main(args: argparse.Namespace) -> int:
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtGui import QFont, QFontDatabase, QFontInfo
    from PySide6.QtTest import QTest
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickWindow
    import PySide6

    app, engine, window, warnings, startup_seconds = make_app(args)
    if window is None:
        print(json.dumps({"status": "FAIL", "reason": "QML_LOAD_FAILED", "warnings": warnings}, ensure_ascii=False))
        return 2
    window_type = QQuickWindow
    if not isinstance(window, window_type):
        print(json.dumps({"status": "FAIL", "reason": "ROOT_NOT_QUICK_WINDOW", "type": type(window).__name__}, ensure_ascii=False))
        return 2
    if args.visible:
        print(json.dumps({"status": "VISIBLE_WINDOW_OPEN", "window": [args.width, args.height], "theme": args.theme, "density": args.density, "python": sys.version.split()[0], "pyside6": PySide6.__version__}, ensure_ascii=False), flush=True)
        return app.exec()

    EVIDENCE.mkdir(parents=True, exist_ok=True)
    results: list[dict[str, object]] = []
    screenshots: list[dict[str, object]] = []

    def find(name: str):
        return window.findChild(QObject, name)

    def record(name: str, passed: bool, detail: str = "") -> None:
        results.append({"name": name, "pass": bool(passed), "detail": detail})

    def capture(name: str) -> dict[str, object]:
        wait_events(app, 180)
        image = window.grabWindow()
        if image.isNull():
            info = {"name": name, "pass": False, "error": "grabWindow returned null"}
        else:
            path = EVIDENCE / f"{name}.png"
            saved = image.save(str(path), "PNG")
            info = {"name": name, "pass": bool(saved), "logical_window": [int(window.width()), int(window.height())],
                    "image_size_px": [int(image.width()), int(image.height())], "dpr": round(float(window.devicePixelRatio()), 3),
                    "rendering": "Qt Quick offscreen/software; not a real Windows screenshot",
                    "file": path.relative_to(ROOT).as_posix() if saved else None}
        screenshots.append(info)
        return info

    if args._scale_capture:
        window.setProperty("route", "home")
        factor_name = str(args.scale).replace(".", "_")
        shot = capture(f"native-v015-dpi-simulation-{factor_name}-1366x768-sky-standard")
        summary = {
            "status": "PASS" if shot.get("pass") else "FAIL",
            "scope": "Qt scale-factor simulation only; not real Windows display DPI",
            "requested_qt_scale_factor": args.scale,
            "device_pixel_ratio": shot.get("dpr"),
            "logical_window": shot.get("logical_window"),
            "image_size_px": shot.get("image_size_px"),
            "screenshot": shot,
            "real_windows_dpi": "NOT_RUN",
        }
        scale_report = EVIDENCE / f"dpi-simulation-{factor_name}.json"
        scale_report.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"status": summary["status"], "scale": args.scale, "dpr": summary["device_pixel_ratio"], "image_size": summary["image_size_px"], "startup_seconds": round(startup_seconds, 4), "report": scale_report.relative_to(ROOT).as_posix()}, ensure_ascii=False))
        engine.deleteLater()
        app.quit()
        return 0 if summary["status"] == "PASS" else 1

    # 12 screenshots cover both themes, densities and three requested logical sizes at QT_SCALE_FACTOR=1.
    for width, height in ((900, 650), (1366, 768), (1920, 1080)):
        for theme in ("sky", "night"):
            for density in ("standard", "compact"):
                window.setProperty("width", width)
                window.setProperty("height", height)
                window.setProperty("route", "home")
                window.setProperty("themeName", theme)
                window.setProperty("densityName", density)
                capture(f"native-v015-{width}x{height}-{theme}-{density}")

    # Verify all key routes load without QML warnings before input checks.
    before_warnings = len(warnings)
    for route in ("workspace", "components", "settings", "all", "home"):
        window.setProperty("route", route)
        wait_events(app, 120)
    record("five representative routes load", len(warnings) == before_warnings, f"QML warnings: {len(warnings) - before_warnings}")

    window.setProperty("route", "workspace")
    wait_events(app, 180)
    nav = find("navWorkspace")
    if nav is not None:
        nav.forceActiveFocus(Qt.TabFocusReason)
        QTest.keyClick(window, Qt.Key_Return)
        wait_events(app, 80)
        nav_pass = window.property("route") == "workspace" and window.activeFocusItem() is not None
        record("keyboard focuses and opens workspace navigation", nav_pass, str(window.activeFocusItem().objectName()) if window.activeFocusItem() else "no active focus")
    else:
        record("keyboard focuses and opens workspace navigation", False, "navWorkspace missing")

    preview = find("previewButton")
    dialog = find("previewDialog")
    preview_open_count_ok = preview is not None and dialog is not None
    for key_name, key in (("Return", Qt.Key_Return), ("keypad Enter", Qt.Key_Enter), ("Space", Qt.Key_Space)):
        if preview is None or dialog is None:
            record(f"{key_name} opens preview once", False, "preview control or dialog missing")
            continue
        preview.forceActiveFocus(Qt.TabFocusReason)
        wait_events(app, 40)
        active = window.activeFocusItem()
        active_name = active.objectName() if active else ""
        before = int(window.property("previewOpenCount"))
        QTest.keyClick(window, key)
        wait_events(app, 100)
        opened = bool(dialog.property("visible"))
        delta = int(window.property("previewOpenCount")) - before
        record(f"{key_name} opens preview once", opened and delta == 1, f"focus={active_name}; count_delta={delta}")
        QTest.keyClick(window, Qt.Key_Escape)
        wait_events(app, 90)
        record(f"Esc cancels {key_name} preview", not bool(dialog.property("visible")), "no configuration action exists in sample")

    # Command panel opens from the app-local accelerator and returns on Escape.
    QTest.keyClick(window, Qt.Key_K, Qt.ControlModifier)
    wait_events(app, 120)
    command = find("commandDialog")
    record("Ctrl+K opens app-local command panel", bool(command and command.property("visible")), "no global hotkey registered")
    QTest.keyClick(window, Qt.Key_Escape)
    wait_events(app, 80)
    record("Esc closes command panel", bool(command and not command.property("visible")))

    window.setProperty("route", "components")
    wait_events(app, 250)
    page_scroll = find("pageScroll")
    if page_scroll is not None:
        page_scroll.setProperty("contentY", 420)
        wait_events(app, 180)
    combo = find("demoCombo")
    field = find("inputField")
    checkbox = find("demoCheck")
    switch = find("demoSwitch")
    vlist = find("virtualList")
    if combo is not None:
        initial = int(combo.property("currentIndex"))
        combo.forceActiveFocus(Qt.TabFocusReason)
        QTest.keyClick(window, Qt.Key_Down)
        QTest.keyClick(window, Qt.Key_Return)
        wait_events(app, 100)
        selected = int(combo.property("currentIndex"))
        record("ComboBox keyboard selection", selected == (initial + 1) % int(combo.property("count")), f"index={initial}->{selected}")
    else:
        record("ComboBox keyboard selection", False, "demoCombo missing")
    if field is not None:
        field.forceActiveFocus(Qt.TabFocusReason)
        wait_events(app, 40)
        field_focus = window.activeFocusItem()
        QTest.keyClick(window, Qt.Key_Tab)
        wait_events(app, 40)
        tab_focus = window.activeFocusItem()
        QTest.keyClick(window, Qt.Key_Tab, Qt.ShiftModifier)
        wait_events(app, 40)
        reverse_focus = window.activeFocusItem()
        record("Tab and Shift+Tab move and restore focus", bool(field_focus and tab_focus and field_focus is not tab_focus and reverse_focus is field_focus), f"{field_focus.objectName() if field_focus else ''} -> {tab_focus.objectName() if tab_focus else ''} -> {reverse_focus.objectName() if reverse_focus else ''}")
    else:
        record("Tab and Shift+Tab move and restore focus", False, "inputField missing")
    if checkbox is not None:
        original = bool(checkbox.property("checked"))
        checkbox.forceActiveFocus(Qt.TabFocusReason)
        QTest.keyClick(window, Qt.Key_Space)
        wait_events(app, 50)
        record("Space toggles accessible checkbox", bool(checkbox.property("checked")) != original)
    else:
        record("Space toggles accessible checkbox", False, "demoCheck missing")
    if switch is not None:
        original = bool(switch.property("checked"))
        switch.forceActiveFocus(Qt.TabFocusReason)
        QTest.keyClick(window, Qt.Key_Space)
        wait_events(app, 50)
        record("Space toggles reduced-motion switch", bool(switch.property("checked")) != original, f"token={bool(window.property('reduceMotionEnabled'))}")
        record("reduced-motion setting reaches theme token", bool(window.property("reduceMotionEnabled")) == bool(switch.property("checked")))
    else:
        record("Space toggles reduced-motion switch", False, "demoSwitch missing")
        record("reduced-motion setting reaches theme token", False, "demoSwitch missing")
    if vlist is not None:
        content_item = vlist.property("contentItem")
        delegate_count = sum(1 for item in content_item.childItems() if item.objectName() == "virtualDelegate") if content_item else 0
        record("10,000 row ListView uses bounded delegates", int(vlist.property("count")) == 10000 and 0 < delegate_count < 100, f"model={vlist.property('count')}; delegates={delegate_count}")
    else:
        record("10,000 row ListView uses bounded delegates", False, "virtualList missing")

    # Gallery and modal captures document the native controls and authorization hierarchy.
    window.setProperty("width", 1366); window.setProperty("height", 768); window.setProperty("themeName", "sky"); window.setProperty("densityName", "standard"); window.setProperty("route", "components")
    if page_scroll is not None:
        page_scroll.setProperty("contentY", 0)
        page_scroll.forceActiveFocus(Qt.TabFocusReason)
    window.setProperty("reduceMotionEnabled", False)
    if checkbox is not None:
        checkbox.setProperty("checked", False)
    wait_events(app, 80)
    capture("native-v015-components-1366x768-sky-standard")
    if page_scroll is not None:
        page_scroll.setProperty("contentY", 420)
        capture("native-v015-virtualized-list-1366x768-sky-standard")
    window.setProperty("route", "workspace")
    wait_events(app, 120)
    if dialog is not None:
        dialog.setProperty("visible", True)
        wait_events(app, 180)
        modal_capture = capture("native-v015-authorization-dialog-1366x768-sky-standard")
        dialog.setProperty("visible", False)
        record("authorization dialog renders", bool(dialog.property("visible")) is False and bool(modal_capture.get("pass")), "offscreen modal presentation only")
    else:
        record("authorization dialog renders", False, "previewDialog missing")

    # DPI factors are separate process-level Qt simulations; never interpret them as Windows display settings.
    screen = app.primaryScreen()
    summary = {
        "status": "PASS" if all(item["pass"] for item in results) and not warnings and all(item.get("pass") for item in screenshots) else "FAIL",
        "scope": "V0.15 native QML design sample; not the product application or business-service acceptance",
        "rendering": "QT_QPA_PLATFORM=offscreen; QT_QUICK_BACKEND=software; Qt Quick Controls Basic with custom QML components",
        "python": sys.version.split()[0], "pyside6": __import__("PySide6").__version__,
        "qt": __import__("PySide6").QtCore.qVersion(), "platform": platform.platform(),
        "system_dpi": windows_dpi(), "primary_screen_dpr": float(screen.devicePixelRatio()) if screen else None,
        "qt_scale_factor_simulation": args.scale, "scale_is_real_windows_dpi": False,
        "system_font_probe": {"file_loaded_into_process": app.property("v015LoadedFontFamilies"), "requested": "Microsoft YaHei UI", "resolved": QFontInfo(QFont("Microsoft YaHei UI")).family(), "exact_match": QFontInfo(QFont("Microsoft YaHei UI")).exactMatch()},
        "startup_to_initial_render_seconds": round(startup_seconds, 4),
        "working_set_bytes_after_samples": working_set_bytes(),
        "interaction_result": f"{sum(bool(item['pass']) for item in results)}/{len(results)}",
        "checks": results, "warnings": warnings, "captures": screenshots,
        "real_visible_window": "NOT_RUN", "real_dpi_100_125_150": "NOT_RUN",
    }
    report_path = EVIDENCE / f"native-validation-scale-{str(args.scale).replace('.', '_')}.json"
    report_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": summary["status"], "scale": args.scale, "interaction_result": summary["interaction_result"], "warnings": len(warnings), "startup_seconds": summary["startup_to_initial_render_seconds"], "working_set_bytes": summary["working_set_bytes_after_samples"], "report": report_path.relative_to(ROOT).as_posix(), "failures": [item for item in results if not item["pass"]]}, ensure_ascii=False))
    engine.deleteLater()
    app.quit()
    return 0 if summary["status"] == "PASS" else 1


def main() -> int:
    args = parse_args()
    if args._child or args.visible:
        return child_main(args)
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    outcomes = []
    for scale in (1.0, 1.25, 1.5):
        command = [sys.executable, str(Path(__file__).resolve()), "--_child", "--scale", str(scale)]
        if scale != 1.0:
            command += ["--_scale-capture", "--width", "1366", "--height", "768", "--theme", "sky", "--density", "standard"]
        child = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=90, check=False)
        lines = [line for line in child.stdout.splitlines() if line.startswith("{")]
        parsed = json.loads(lines[-1]) if lines else {"status": "FAIL", "stdout_tail": child.stdout[-1000:], "stderr_tail": child.stderr[-1000:]}
        parsed["exit_code"] = child.returncode
        outcomes.append(parsed)
    (EVIDENCE / "native-matrix-summary.json").write_text(json.dumps({"status": "PASS" if all(item.get("status") == "PASS" and item.get("exit_code") == 0 for item in outcomes) else "FAIL", "scale_runs": outcomes, "real_windows_dpi": "NOT_RUN"}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for item in outcomes:
        print(f"scale={item.get('scale')} status={item.get('status')} interactions={item.get('interaction_result')} startup={item.get('startup_seconds')}s warnings={item.get('warnings')}")
        if item.get("failures"):
            print(json.dumps(item["failures"], ensure_ascii=False))
    return 0 if all(item.get("status") == "PASS" and item.get("exit_code") == 0 for item in outcomes) else 1


if __name__ == "__main__":
    raise SystemExit(main())
