"""Capture and inspect the V0.15 candidate's actual Qt Quick offscreen pixels."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
BASE = ROOT / "v2/design-research/v015"
HERE = BASE / "native-qml"
EVIDENCE = BASE / "evidence/native-qml-visual-fix01"


def rgb(color) -> tuple[int, int, int]:
    return int(color.red()), int(color.green()), int(color.blue())


def hex_color(value) -> str:
    return value.name(QColor.NameFormat.HexRgb).upper()


def luminance(color: tuple[int, int, int]) -> float:
    values = [channel / 255 for channel in color]
    linear = [value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4 for value in values]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast(foreground: tuple[int, int, int], background: tuple[int, int, int]) -> float:
    high, low = sorted((luminance(foreground), luminance(background)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def rect(item):
    from PySide6.QtCore import QPointF

    origin = item.mapToScene(QPointF(0, 0))
    return (float(origin.x()), float(origin.y()), float(item.width()), float(item.height()))


def intersects(first, second) -> bool:
    return first[0] < second[0] + second[2] and second[0] < first[0] + first[2] and first[1] < second[1] + second[3] and second[1] < first[1] + first[3]


def inside(inner, outer, tolerance: float = 1.5) -> bool:
    return inner[0] >= outer[0] - tolerance and inner[1] >= outer[1] - tolerance and inner[0] + inner[2] <= outer[0] + outer[2] + tolerance and inner[1] + inner[3] <= outer[1] + outer[3] + tolerance


def qml_color(item, property_name: str):
    value = item.property(property_name)
    if not isinstance(value, QColor) or not value.isValid():
        raise AssertionError(f"{item.objectName() or type(item).__name__}.{property_name} is not a valid QColor: {value!r}")
    return value


def find(root, name: str):
    item = root.findChild(QObject, name)
    if item is None:
        from PySide6.QtQuick import QQuickItem, QQuickWindow

        start = root.contentItem() if isinstance(root, QQuickWindow) else root
        pending = [start] if isinstance(start, QQuickItem) else []
        while pending:
            candidate = pending.pop()
            if candidate.objectName() == name:
                return candidate
            pending.extend(candidate.childItems())
        raise AssertionError(f"QML object not found: {name}")
    return item


def visual_items(root):
    from PySide6.QtQuick import QQuickItem, QQuickWindow

    start = root.contentItem() if isinstance(root, QQuickWindow) else root
    pending = [start] if isinstance(start, QQuickItem) else []
    while pending:
        item = pending.pop()
        yield item
        pending.extend(item.childItems())


def close_rgb(first: tuple[int, int, int], second: tuple[int, int, int], tolerance: int = 3) -> bool:
    return max(abs(a - b) for a, b in zip(first, second)) <= tolerance


def capture(window, name: str) -> tuple[object, str]:
    app.processEvents()
    QTest.qWait(100)
    app.processEvents()
    image = window.grabWindow()
    if image.isNull():
        raise AssertionError(f"Qt offscreen capture returned a null image: {name}")
    path = EVIDENCE / f"{name}.png"
    if not image.save(str(path), "PNG"):
        raise AssertionError(f"Could not save Qt offscreen image: {path}")
    return image, path.relative_to(ROOT).as_posix()


def text_pixel_evidence(window, image, label, background_item, context: str) -> dict[str, object]:
    from PySide6.QtCore import QPointF

    foreground = qml_color(label, "color")
    expected = rgb(foreground)
    item_origin = label.mapToScene(QPointF(0, 0))
    dpr = float(image.width()) / float(window.width())
    left = max(0, int(item_origin.x() * dpr) - 1)
    top = max(0, int(item_origin.y() * dpr) - 1)
    right = min(image.width(), int((item_origin.x() + label.width()) * dpr) + 2)
    bottom = min(image.height(), int((item_origin.y() + label.height()) * dpr) + 2)
    exact_count = 0
    near_count = 0
    nearest = 255
    for y in range(top, bottom):
        for x in range(left, right):
            pixel = image.pixelColor(x, y)
            actual = rgb(pixel)
            delta = max(abs(a - b) for a, b in zip(actual, expected))
            nearest = min(nearest, delta)
            exact_count += int(actual == expected)
            near_count += int(delta <= 8)

    background_rect = rect(background_item)
    sample_x = max(1.0, background_rect[2] - 10.0)
    sample_y = background_rect[3] / 2.0
    sample_point = background_item.mapToScene(QPointF(sample_x, sample_y))
    bg_x = min(image.width() - 1, max(0, round(sample_point.x() * dpr)))
    bg_y = min(image.height() - 1, max(0, round(sample_point.y() * dpr)))
    actual_background = rgb(image.pixelColor(bg_x, bg_y))
    configured_background = rgb(qml_color(background_item, "color"))
    ratio = contrast(expected, actual_background)
    record = {
        "context": context,
        "text": str(label.property("text")),
        "foreground_token": hex_color(foreground),
        "rendered_foreground_pixel_count_exact": exact_count,
        "rendered_foreground_pixel_count_within_8rgb": near_count,
        "closest_glyph_pixel_channel_delta": nearest,
        "actual_background_pixel": "#%02X%02X%02X" % actual_background,
        "qml_background_color": "#%02X%02X%02X" % configured_background,
        "background_pixel_matches_qml_color": close_rgb(actual_background, configured_background),
        "rendered_text_to_background_contrast": round(ratio, 3),
        "minimum_target": 4.5,
        "pass": near_count >= 4 and close_rgb(actual_background, configured_background) and ratio >= 4.5,
    }
    if not record["pass"]:
        raise AssertionError(f"Rendered text pixel/contrast check failed: {record}")
    return record


def run_theme(theme: str) -> dict[str, object]:
    global app, QTest, QObject, QColor
    from PySide6.QtCore import QPoint, Qt, qVersion
    from PySide6.QtGui import QColor
    from PySide6.QtQuick import QQuickItem, QQuickWindow
    from PySide6.QtTest import QTest
    from PySide6.QtCore import QObject
    import PySide6

    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    os.environ["QT_QUICK_BACKEND"] = "software"
    os.environ["QT_AUTO_SCREEN_SCALE_FACTOR"] = "0"
    os.environ["QT_ENABLE_HIGHDPI_SCALING"] = "1"
    from PySide6.QtQuickControls2 import QQuickStyle
    QQuickStyle.setStyle("Basic")
    from PySide6.QtGui import QFont, QFontDatabase, QGuiApplication
    from PySide6.QtQml import QQmlApplicationEngine

    app = QGuiApplication(["v015-visual-fix01", "--theme", theme])
    font_file = Path(r"C:\Windows\Fonts\msyh.ttc")
    font_id = QFontDatabase.addApplicationFont(str(font_file)) if font_file.is_file() else -1
    app.setFont(QFont("Microsoft YaHei UI"))
    engine = QQmlApplicationEngine()
    warnings: list[str] = []
    engine.warnings.connect(lambda values: warnings.extend(str(value.toString()) for value in values))
    engine.load(str(HERE / "Main.qml"))
    if not engine.rootObjects():
        raise AssertionError(f"Could not load Main.qml; warnings={warnings}")
    window = engine.rootObjects()[0]
    if not isinstance(window, QQuickWindow):
        raise AssertionError(f"Expected QQuickWindow, got {type(window).__name__}")

    results: dict[str, object] = {"theme": theme, "python": sys.version.split()[0], "pyside6": PySide6.__version__, "qt": qVersion(), "rendering": "Qt Quick offscreen/software; not a real Windows visible screenshot", "screenshots": [], "checks": []}

    def size(width: int, height: int) -> None:
        window.setProperty("visible", False)
        window.setProperty("width", width)
        window.setProperty("height", height)
        window.setProperty("themeName", theme)
        window.setProperty("densityName", "standard")
        window.setProperty("route", "home")
        window.setProperty("visible", True)
        app.processEvents()
        QTest.qWait(160)

    def save(name: str) -> object:
        image, file = capture(window, name)
        results["screenshots"].append({"name": name, "logical_window": [int(window.width()), int(window.height())], "image_size_px": [image.width(), image.height()], "device_pixel_ratio": round(float(window.devicePixelRatio()), 3), "file": file})
        return image

    for width, height in ((1366, 768), (900, 650), (1920, 1080)):
        size(width, height)
        save(f"v015-{theme}-home-{width}x{height}-standard")
        if width == 900:
            center = find(window, "pocketCenter")
            center_rect = rect(center)
            pocket_buttons = [find(window, name) for name in ("pocketWorkButton", "pocketKnowledgeButton", "pocketAutomationButton", "pocketDevicesButton")]
            overlaps = [button.objectName() for button in pocket_buttons if intersects(center_rect, rect(button))]
            results["checks"].append({"name": "900-pocket-center-clearance", "center_rect": [round(value, 2) for value in center_rect], "overlapping_buttons": overlaps, "pass": not overlaps})
            if overlaps:
                raise AssertionError(f"Pocket center overlaps shortcut buttons: {overlaps}")

    for width, height in ((1366, 768), (900, 650)):
        size(width, height)
        window.setProperty("route", "workspace")
        app.processEvents()
        QTest.qWait(180)
        detail_card = find(window, "workspaceDetailCard")
        overall = find(window, "workspaceStatusOverall")
        status_items = [overall, find(window, "workspaceTargetStatus0"), find(window, "workspaceTargetStatus1")]
        detail_rect = rect(detail_card)
        status_rects = [rect(item) for item in status_items]
        labels_inside = all(inside(item_rect, detail_rect) for item_rect in status_rects)
        results["checks"].append({"name": f"{width}x{height}-workspace-status-bounds", "detail_rect": [round(value, 2) for value in detail_rect], "status_rects": [[round(value, 2) for value in item] for item in status_rects], "pass": labels_inside})
        if not labels_inside:
            raise AssertionError(f"Workspace status chip escaped detail panel at {width}x{height}: detail={detail_rect}, status={status_rects}")
        save(f"v015-{theme}-workspace-{width}x{height}-top")
        if width == 900:
            scroll = find(window, "pageScroll")
            scroll.setProperty("contentY", 260)
            app.processEvents()
            QTest.qWait(140)
            scroll_y = float(scroll.property("contentY"))
            results["checks"].append({"name": "900-workspace-detail-scroll-reachable", "content_y": round(scroll_y, 2), "content_height": round(float(scroll.property("contentHeight")), 2), "viewport_height": round(float(scroll.height()), 2), "pass": scroll_y > 0})
            if scroll_y <= 0:
                raise AssertionError("900x650 workspace detail could not scroll")
            save("v015-%s-workspace-900x650-detail-scroll" % theme)
        list_footer = find(window, "workspaceListFooter")
        footer_height = float(list_footer.height())
        results["checks"].append({"name": f"{width}x{height}-workspace-list-bottom-spacing", "footer_height": footer_height, "pass": footer_height >= 8})
        if footer_height < 8:
            raise AssertionError("Workspace list footer spacing was not present")

    for width, height in ((1366, 768), (900, 650)):
        size(width, height)
        dialog = find(window, "previewDialog")
        dialog.open()
        app.processEvents()
        QTest.qWait(180)
        background = find(window, "previewDialogBackground")
        confirm = find(window, "previewDialogFooter")
        # Resolve the visible confirmation button by its text to avoid relying on generated object names.
        confirm_actions = [obj for obj in visual_items(window) if str(obj.property("text") or "") == "确认预览内容"]
        if not confirm_actions:
            raise AssertionError("Preview dialog confirmation button not found")
        confirm_button = confirm_actions[0]
        dialog_rect = rect(background)
        button_rect = rect(confirm_button)
        bottom_gap = dialog_rect[1] + dialog_rect[3] - (button_rect[1] + button_rect[3])
        results["checks"].append({"name": f"{width}x{height}-authorization-footer-padding", "dialog_bottom": round(dialog_rect[1] + dialog_rect[3], 2), "button_bottom": round(button_rect[1] + button_rect[3], 2), "bottom_gap": round(bottom_gap, 2), "footer_height": round(float(confirm.height()), 2), "pass": bottom_gap >= 12})
        if bottom_gap < 12:
            raise AssertionError(f"Authorization dialog footer has insufficient bottom padding: {bottom_gap}")
        save(f"v015-{theme}-authorization-{width}x{height}")
        dialog.close()
        app.processEvents()

    size(1366, 768)
    window.setProperty("route", "components")
    app.processEvents()
    QTest.qWait(180)
    state_records: list[dict[str, object]] = []
    for name, tone in (("primaryDemoButton", "primary"), ("dangerDemoButton", "danger")):
        button = find(window, name)
        label = find(button, "zdButtonLabel")
        background = find(button, "zdButtonBackground")
        if label is None or background is None:
            raise AssertionError(f"Button colour probe nodes missing for {name}")
        for state in ("normal", "hover", "pressed"):
            point_rect = rect(button)
            x, y = round(point_rect[0] + point_rect[2] / 2), round(point_rect[1] + point_rect[3] / 2)
            if state == "normal":
                button.setProperty("visualHoverPreview", False)
                button.setProperty("visualPressedPreview", False)
                QTest.mouseMove(window, QPoint(2, int(window.height()) - 2), 10)
                QTest.qWait(70)
                if bool(button.property("hovered")):
                    raise AssertionError(f"{name} stayed hovered before normal-state capture")
                state_source = "native default state"
            elif state == "hover":
                button.setProperty("visualHoverPreview", True)
                app.processEvents()
                QTest.qWait(70)
                state_source = "QML design-state preview override; native pointer hover is not available on Qt offscreen"
            else:
                button.setProperty("visualHoverPreview", False)
                QTest.mousePress(window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(x, y))
                QTest.qWait(80)
                if not bool(button.property("down")):
                    button.setProperty("visualPressedPreview", True)
                    app.processEvents()
                    state_source = "QML design-state preview override; offscreen pointer press did not reach control"
                else:
                    state_source = "QtTest pointer press"
                if not bool(button.property("down")) and not bool(button.property("visualPressedPreview")):
                    raise AssertionError(f"{name} did not enter rendered pressed state")
            point = QPoint(x, y)
            image = save(f"v015-{theme}-button-{tone}-{state}")
            pixel_record = text_pixel_evidence(window, image, label, background, f"{theme}/{tone}/{state}")
            pixel_record["button_state"] = state
            pixel_record["state_source"] = state_source
            pixel_record["background_token"] = hex_color(qml_color(background, "color"))
            state_records.append(pixel_record)
            if state == "pressed":
                QTest.mouseRelease(window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, point)
                button.setProperty("visualPressedPreview", False)
                button.setProperty("visualHoverPreview", False)
                QTest.qWait(60)
    results["checks"].append({"name": "button-rendered-text-colors", "state_count": len(state_records), "states": state_records, "pass": len(state_records) == 6 and all(record["pass"] for record in state_records)})
    if len(state_records) != 6:
        raise AssertionError("Missing normal/hover/pressed button state evidence")

    window.setProperty("route", "workspace")
    app.processEvents()
    QTest.qWait(130)
    nav = find(window, "navWorkspace")
    nav_label = find(nav, "zdNavLabel")
    nav_background = find(nav, "zdNavBackground")
    if not bool(nav.property("selected")):
        raise AssertionError("Workspace navigation did not enter selected state")
    nav_image = save(f"v015-{theme}-navigation-selected-and-hover")
    selected_record = text_pixel_evidence(window, nav_image, nav_label, nav_background, f"{theme}/navigation/selected")
    nav_files = find(window, "navFiles")
    nav_files.setProperty("visualHoverPreview", True)
    app.processEvents()
    QTest.qWait(100)
    hover_image = save(f"v015-{theme}-navigation-hover")
    files_label = find(nav_files, "zdNavLabel")
    files_background = find(nav_files, "zdNavBackground")
    hover_record = text_pixel_evidence(window, hover_image, files_label, files_background, f"{theme}/navigation/hover")
    hover_record["state_source"] = "QML design-state preview override; native pointer hover is not available on Qt offscreen"
    results["checks"].append({"name": "navigation-selected-and-hover-pixels", "selected": selected_record, "hover": hover_record, "pass": selected_record["pass"] and hover_record["pass"]})
    results["qml_warnings"] = warnings
    if warnings:
        raise AssertionError(f"QML warnings detected: {warnings}")
    return results


def main() -> int:
    global QObject, QColor, QTest, app
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--theme", choices=("sky", "night"), required=True)
    args = parser.parse_args()
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    result = run_theme(args.theme)
    result["status"] = "PASS" if all(check.get("pass", False) for check in result["checks"]) else "FAIL"
    output = EVIDENCE / f"visual-render-checks-{args.theme}.json"
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"theme": args.theme, "status": result["status"], "check_count": len(result["checks"]), "screenshot_count": len(result["screenshots"]), "output": output.relative_to(ROOT).as_posix()}, ensure_ascii=False))
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    from PySide6.QtGui import QColor
    from PySide6.QtTest import QTest
    from PySide6.QtCore import QObject

    raise SystemExit(main())
