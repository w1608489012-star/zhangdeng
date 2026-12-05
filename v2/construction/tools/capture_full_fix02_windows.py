"""Visible Windows Qt evidence for FINAL-BATCH05 FULL-FIX02.

All application state is isolated under a fresh temporary LocalAppData/TEMP
root. Theme and density are changed through SettingsPage controls using Qt
mouse events; direct preference setters and direct palette mutation are not
used. Synthetic knowledge/skill fixtures are written only to that disposable
test store. No real note, skill, file, target, clipboard, or user database is
read or changed. The probe never confirms a knowledge write/delete or invokes
a skill/workflow/task.
"""
from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import os
from pathlib import Path
import platform
import sys
import tempfile
import time
import traceback

ROOT = Path(__file__).resolve().parents[3]
APP_DIR = ROOT / "v2" / "app"
EXPECTED_COLORS = {"light": "#e9f4fb", "dark": "#101e30"}
SCENES = [("dark", "compact"), ("light", "standard"),
          ("dark", "standard"), ("light", "compact")]


def _items(root):
    pending = [root.contentItem()] if hasattr(root, "contentItem") else []
    seen = set()
    while pending:
        item = pending.pop()
        if item is None or item in seen:
            continue
        # Retain the actual wrapper objects in `seen`; wrapper ids can be
        # reused during iteration and silently skip sibling QML delegates.
        seen.add(item)
        yield item
        if hasattr(item, "childItems"):
            pending.extend(item.childItems())


def _object(root, name):
    from PySide6.QtCore import QObject
    hidden = None
    for item in _items(root):
        if str(item.property("objectName") or "") == name:
            if item.isVisible():
                return item
            hidden = item
    if hidden is not None:
        return hidden
    return root.findChild(QObject, name)


def _object_direct(root, name):
    from PySide6.QtCore import QObject
    return root.findChild(QObject, name)


def _text_item(root, text):
    from PySide6.QtCore import QObject
    for item in root.findChildren(QObject):
        if str(_read(item, "text") or "") == text:
            return item
    return None


def _find_property_item(root, class_fragment, property_name):
    for item in _items(root):
        try:
            meta = item.metaObject()
            has_property = meta.indexOfProperty(property_name) >= 0
            if has_property and (class_fragment in meta.className() or property_name == "sideBySide"):
                return item
        except Exception:
            pass
    return None


def _read(item, name):
    try:
        value = item.property(name)
        if value is None:
            return None
        if isinstance(value, (str, int, float, bool)):
            return value
        if hasattr(value, "name"):
            return value.name()
        if hasattr(value, "family"):
            return value.family()
        return str(value)
    except Exception:
        return None


def _color(value):
    from PySide6.QtGui import QColor
    if isinstance(value, QColor):
        return value
    try:
        return QColor(value)
    except Exception:
        return QColor()


def _rect(item, root):
    from PySide6.QtQuick import QQuickItem
    if not isinstance(item, QQuickItem):
        return {"quick_item": False, "visible": bool(item.isVisible()) if hasattr(item, "isVisible") else None}
    point = item.mapToItem(root.contentItem(), 0, 0)
    x, y, w, h = map(float, (point.x(), point.y(), item.width(), item.height()))
    return {
        "quick_item": True, "visible": bool(item.isVisible()), "enabled": bool(item.isEnabled()),
        "active_focus": bool(item.hasActiveFocus()), "x": round(x, 2), "y": round(y, 2),
        "active_focus_on_tab": _read(item, "activeFocusOnTab"),
        "focus_policy": _read(item, "focusPolicy"),
        "accessible_name": _read(item, "accessibleName"),
        "width": round(w, 2), "height": round(h, 2), "right": round(x + w, 2),
        "bottom": round(y + h, 2), "implicit_width": round(float(item.implicitWidth()), 2),
        "implicit_height": round(float(item.implicitHeight()), 2),
        "content_y": _read(item, "contentY"), "content_height": _read(item, "contentHeight"),
        "text": _read(item, "text"),
    }


def _rect_in_viewport(item, viewport, root):
    rect = _rect(item, root)
    view = _rect(viewport, root)
    rect["within_viewport"] = bool(
        rect.get("quick_item") and rect.get("visible") and view.get("quick_item")
        and rect["x"] >= view["x"] - 1 and rect["right"] <= view["right"] + 1
        and rect["y"] >= view["y"] - 1 and rect["bottom"] <= view["bottom"] + 1
    )
    return rect


def _ancestor_chain(item, root):
    """Record real QQuickItem ancestors and any nested scroll viewport."""
    chain = []
    current = item
    seen = set()
    while current is not None and current not in seen:
        seen.add(current)
        try:
            class_name = current.metaObject().className()
        except Exception:
            class_name = type(current).__name__
        row = {
            "class": str(class_name),
            "object_name": str(_read(current, "objectName") or ""),
            "rect": _rect(current, root),
            "content_y": _read(current, "contentY"),
            "content_height": _read(current, "contentHeight"),
        }
        try:
            viewport = current.property("contentItem")
        except Exception:
            viewport = None
        if viewport is not None and viewport is not current:
            row["content_item"] = {
                "class": str(viewport.metaObject().className()) if hasattr(viewport, "metaObject") else type(viewport).__name__,
                "rect": _rect(viewport, root),
                "content_y": _read(viewport, "contentY"),
                "content_height": _read(viewport, "contentHeight"),
            }
        chain.append(row)
        try:
            current = current.parentItem()
        except Exception:
            current = None
    return chain


def _scrollable_ancestor(item):
    current = item
    seen = set()
    while current is not None and current not in seen:
        seen.add(current)
        try:
            meta = current.metaObject()
            has_scroll_state = (meta.indexOfProperty("contentY") >= 0
                                and meta.indexOfProperty("contentHeight") >= 0)
            if has_scroll_state:
                content_height = float(current.property("contentHeight") or 0)
                if content_height > float(current.height()) + 1:
                    return current
            current = current.parentItem()
        except Exception:
            current = None
    return None


def _visible_scrollbars(root, viewport):
    viewport_rect = _rect(viewport, root)
    found = []
    for item in _items(root):
        try:
            class_name = str(item.metaObject().className())
            if "ScrollBar" not in class_name:
                continue
            rect = _rect(item, root)
            overlaps = (rect.get("quick_item") and rect.get("right", 0) >= viewport_rect["x"]
                        and rect.get("x", 0) <= viewport_rect["right"]
                        and rect.get("bottom", 0) >= viewport_rect["y"]
                        and rect.get("y", 0) <= viewport_rect["bottom"])
            if overlaps:
                found.append({
                    "class": class_name, "object_name": str(_read(item, "objectName") or ""),
                    "rect": rect, "orientation": _read(item, "orientation"),
                    "position": _read(item, "position"), "size": _read(item, "size"),
                    "interactive": _read(item, "interactive"), "active": _read(item, "active"),
                })
        except Exception:
            continue
    return found


def _drag_scrollbar_to_bottom(root, flickable, QTest, QPoint, Qt, QCoreApplication):
    viewport = _rect(flickable, root)
    target = None
    for item in _items(root):
        try:
            if "ScrollBar" not in str(item.metaObject().className()) or not item.isVisible():
                continue
            if float(item.height()) <= float(item.width()) * 2:
                continue
            if float(_read(item, "size") or 1) >= 0.99:
                continue
            rect = _rect(item, root)
            if (rect["x"] <= viewport["right"] + 2 and rect["right"] >= viewport["x"]
                    and rect["y"] <= viewport["bottom"] and rect["bottom"] >= viewport["y"]):
                target = item
                break
        except Exception:
            continue
    if target is None:
        return {"attempted": False, "reason": "visible_vertical_scrollbar_thumb_not_found"}
    before = float(flickable.property("contentY") or 0)
    bar_rect = _rect(target, root)
    bar_size = float(_read(target, "size") or 0)
    bar_position = float(_read(target, "position") or 0)
    thumb_height = bar_rect["height"] * bar_size
    start = QPoint(round(bar_rect["x"] + bar_rect["width"] / 2),
                   round(bar_rect["y"] + bar_position * bar_rect["height"] + thumb_height / 2))
    finish = QPoint(round(bar_rect["x"] + bar_rect["width"] / 2),
                    round(bar_rect["bottom"] - thumb_height / 2))
    QTest.mouseMove(root, start)
    QTest.qWait(80)
    QTest.mousePress(root, Qt.LeftButton, pos=start)
    QCoreApplication.processEvents()
    for step in range(1, 9):
        intermediate = QPoint(start.x(), round(start.y() + (finish.y() - start.y()) * step / 8))
        QTest.mouseMove(root, intermediate, 25)
        QCoreApplication.processEvents()
    QTest.mouseRelease(root, Qt.LeftButton, pos=finish)
    QCoreApplication.processEvents()
    QTest.qWait(100)
    after = float(flickable.property("contentY") or 0)
    return {
        "attempted": True,
        "input": "QtTest mouse press/move/release on the visible vertical scrollbar thumb",
        "bar_rect": bar_rect, "thumb_height": round(thumb_height, 2),
        "start": [start.x(), start.y()], "finish": [finish.x(), finish.y()],
        "content_y_before": round(before, 2), "content_y_after": round(after, 2),
        "max_scroll": round(max(0.0, float(flickable.property("contentHeight") or 0) - float(flickable.height())), 2),
        "reached_bottom": after >= float(flickable.property("contentHeight") or 0) - float(flickable.height()) - 2,
    }


def _wheel_scroll_to_bottom(root, flickable, QTest, QPoint, QPointF, QWheelEvent, Qt, QCoreApplication):
    if flickable is None:
        raise RuntimeError("long_preview_scrollable_flickable_missing")
    content_height = float(flickable.property("contentHeight") or 0)
    viewport_height = float(flickable.height())
    maximum = max(0.0, content_height - viewport_height)
    before = float(flickable.property("contentY") or 0)
    point = flickable.mapToItem(root.contentItem(), flickable.width() / 2, flickable.height() / 2)
    local_window = QPoint(round(point.x()), round(point.y()))
    local_target = QPointF(flickable.width() / 2, flickable.height() / 2)
    global_point = root.mapToGlobal(local_window)
    QTest.mouseMove(root, local_window)
    QCoreApplication.processEvents()
    observations = []
    sent = 0
    for delta_y in (-120, 120):
        for _ in range(10):
            event = QWheelEvent(
                local_target, QPointF(global_point), QPoint(0, 0), QPoint(0, delta_y),
                Qt.NoButton, Qt.NoModifier, Qt.ScrollPhase.NoScrollPhase, False,
            )
            QCoreApplication.sendEvent(flickable, event)
            sent += 1
            QCoreApplication.processEvents()
            QTest.qWait(40)
            current_y = float(flickable.property("contentY") or 0)
            observations.append(round(current_y, 2))
            if current_y >= maximum - 1:
                break
        if float(flickable.property("contentY") or 0) >= maximum - 1:
            break
    after = float(flickable.property("contentY") or 0)
    return {
        "input": "QWheelEvent delivered to visible dialog QQuickFlickable; no direct contentY mutation",
        "target_class": str(flickable.metaObject().className()),
        "target_object_name": str(_read(flickable, "objectName") or ""),
        "viewport_height": round(viewport_height, 2),
        "content_height": round(content_height, 2),
        "max_scroll": round(maximum, 2),
        "content_y_before": round(before, 2),
        "content_y_after": round(after, 2),
        "wheel_events_sent": sent,
        "content_y_after_each_event": observations,
        "reached_bottom_by_wheel": maximum > 0 and after >= maximum - 2,
    }


def _descendant_named(item, name):
    pending = list(item.childItems()) if hasattr(item, "childItems") else []
    while pending:
        child = pending.pop()
        if str(child.property("objectName") or "") == name:
            return child
        if hasattr(child, "childItems"):
            pending.extend(child.childItems())
    return None


def _click(root, item, QTest, Qt, QPoint, QCoreApplication):
    if item is None or not item.isVisible() or not item.isEnabled():
        raise RuntimeError("click_target_not_visible_enabled")
    point = item.mapToItem(root.contentItem(), item.width() / 2, item.height() / 2)
    QTest.mouseClick(root, Qt.LeftButton, pos=QPoint(round(point.x()), round(point.y())))
    QCoreApplication.processEvents()
    QTest.qWait(100)


def _set_settings(root, bridge, theme, density, QTest, Qt, QPoint, QCoreApplication):
    if str(bridge.property("currentPage")) != "settings":
        if not bridge.navigate("settings"):
            raise RuntimeError("settings_route_rejected")
    QTest.qWait(220)
    page = _object(root, "settingsPage")
    if page is None:
        raise RuntimeError("SettingsPage_not_instantiated")
    clicks = []

    def set_choice(prop, wanted, low_name, high_name):
        current = str(page.property(prop))
        desired_name = low_name if wanted == "light" or wanted == "standard" else high_name
        other_name = high_name if desired_name == low_name else low_name
        # Ensure every evidence state is reached via real settings controls,
        # including a full switch away and back when it matches current state.
        sequence = [desired_name] if current != wanted else [other_name, desired_name]
        for name in sequence:
            control = _object(root, name)
            before = str(page.property(prop))
            _click(root, control, QTest, Qt, QPoint, QCoreApplication)
            after = str(page.property(prop))
            clicks.append({"control": name, "property": prop, "before": before, "after": after,
                           "checked": _read(control, "checked"), "visible": bool(control.isVisible())})
            if after != ("dark" if name == high_name and prop == "currentTheme" else
                         "compact" if name == high_name and prop == "currentDensity" else
                         "light" if prop == "currentTheme" else "standard"):
                raise RuntimeError(f"settings_control_did_not_change_{prop}:{name}:{after}")

    set_choice("currentTheme", theme, "themeLightButton", "themeDarkButton")
    set_choice("currentDensity", density, "densityStandardButton", "densityCompactButton")
    QTest.qWait(160)
    actual_theme = str(page.property("currentTheme"))
    actual_density = str(page.property("currentDensity"))
    window_color = _color(root.property("color")).name().lower()
    density_button = _object(root, "densityCompactButton")
    light_button = _object(root, "themeLightButton")
    dark_button = _object(root, "themeDarkButton")
    expected_density_button_height = 28 if density == "compact" else 32
    density_height = float(density_button.height()) if density_button else -1
    expected_window_color = EXPECTED_COLORS[theme]
    if (actual_theme != theme or actual_density != density
            or window_color != expected_window_color
            or abs(density_height - expected_density_button_height) > 1):
        raise RuntimeError("settings_state_token_window_or_density_geometry_mismatch")
    return {
        "settings_page_current_theme": actual_theme,
        "settings_page_current_density": actual_density,
        "settings_toggle_clicks": clicks,
        "window_color_after_settings": window_color,
        "density_control_height": density_height,
        "density_control_height_expected": expected_density_button_height,
        "theme_controls_checked": {
            "light": bool(_read(light_button, "checked")),
            "dark": bool(_read(dark_button, "checked")),
        },
    }


def _luminance(c):
    channels = [c.redF(), c.greenF(), c.blueF()]
    lin = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in channels]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def _image_theme_metrics(image, expected_color):
    from PySide6.QtGui import QColor
    w, h = image.width(), image.height()
    if w <= 0 or h <= 0:
        return {"sampled_pixel_count": 0, "root_color_matches": 0, "mean_luminance": None}
    target = QColor(expected_color).name().lower()
    xs = sorted(set(round(i * (w - 1) / 59) for i in range(60)))
    ys = sorted(set(round(i * (h - 1) / 39) for i in range(40)))
    lum = 0.0
    matches = 0
    n = 0
    for y in ys:
        for x in xs:
            c = image.pixelColor(x, y)
            lum += _luminance(c)
            matches += int(c.name().lower() == target)
            n += 1
    return {"sampled_pixel_count": n, "root_color_matches": matches,
            "mean_luminance": round(lum / n, 5)}


def _capture(root, bridge, app, output, capture_id, route, theme, density,
             settings_evidence, fonts, QCoreApplication, QTest,
             pixel_reference_color=None):
    QCoreApplication.processEvents()
    QTest.qWait(140)
    image = root.grabWindow()
    if image.isNull():
        raise RuntimeError("QQuickWindow_grabWindow_returned_null")
    window_color = _color(root.property("color")).name().lower()
    pixel_reference = pixel_reference_color or EXPECTED_COLORS[theme]
    metrics = _image_theme_metrics(image, pixel_reference)
    font = root.property("font")
    actual_font = font.family() if font is not None and hasattr(font, "family") else ""
    logical = [int(root.width()), int(root.height())]
    valid_reasons = []
    if str(bridge.property("currentPage")) != route:
        valid_reasons.append("route_mismatch")
    if window_color != EXPECTED_COLORS[theme]:
        valid_reasons.append("window_color_mismatch")
    if metrics["root_color_matches"] < 1:
        valid_reasons.append("screenshot_pixels_do_not_contain_expected_visible_surface_reference")
    if metrics["mean_luminance"] is None or (theme == "light" and metrics["mean_luminance"] < 0.50):
        valid_reasons.append("light_pixel_luminance_out_of_range")
    if metrics["mean_luminance"] is None or (theme == "dark" and metrics["mean_luminance"] > 0.45):
        valid_reasons.append("dark_pixel_luminance_out_of_range")
    if "Microsoft YaHei UI" not in fonts:
        valid_reasons.append("required_chinese_font_unavailable")
    if not bool(root.isActive()):
        valid_reasons.append("window_not_active")
    if logical[0] < 900 or logical[1] < 650:
        valid_reasons.append("logical_viewport_below_requested_minimum")
    file_name = f"{capture_id}-{theme}-{density}-{logical[0]}x{logical[1]}.png"
    if valid_reasons:
        file_name = "INVALID-" + file_name
    path = output / file_name
    if not image.save(str(path), "PNG"):
        raise RuntimeError("PNG_save_failed")
    return {
        "capture_id": capture_id, "file": file_name,
        "validity": "VALID" if not valid_reasons else "INVALID",
        "invalid_reasons": valid_reasons,
        "route": str(bridge.property("currentPage")), "requested_theme": theme,
        "requested_density": density,
        "settings_evidence": settings_evidence,
        "window_color": window_color, "root_window_font_family": actual_font,
        "chinese_font_available": "Microsoft YaHei UI" in fonts,
        "font_family_count": len(fonts), "window_active": bool(root.isActive()),
        "size_logical": logical, "image_pixels": [image.width(), image.height()],
        "image_device_pixel_ratio": float(image.devicePixelRatio()),
        "screenshot_pixel_reference_color": pixel_reference,
        "pixel_theme_check": metrics,
        "capture_method": "visible Windows QPA QQuickWindow.grabWindow; isolated synthetic session; not physical DPI certification",
    }


def _read_split(root, route):
    names = ("knowledgeListPanel", "knowledgeEditorPanel") if route == "personal-knowledge" else (
        "skillCardListPanel", "skillCardDetailsPanel")
    panels = [_object(root, name) for name in names]
    if any(panel is None for panel in panels):
        return {"found": False, "route": route, "panel_names": list(names)}
    rects = [_rect(panel, root) for panel in panels]
    same_row = abs(float(rects[0]["y"]) - float(rects[1]["y"])) <= 3
    non_overlapping_x = rects[0]["right"] <= rects[1]["x"] + 2 or rects[1]["right"] <= rects[0]["x"] + 2
    return {"found": True, "route": route, "panel_names": list(names),
            "side_by_side": same_row and non_overlapping_x,
            "layout_inference": "measured panel x/y/width/height in root logical coordinates",
            "panels": rects}


def _scroll_bottom(root, name, QCoreApplication, QTest):
    scroll = _object(root, name)
    if scroll is None:
        raise RuntimeError(f"scroll_target_missing:{name}")
    flick = scroll.property("contentItem")
    if flick is None:
        raise RuntimeError(f"flickable_missing:{name}")
    content_height = float(scroll.property("contentHeight") or 0)
    viewport_height = float(scroll.property("availableHeight") or scroll.height())
    target = max(0.0, content_height - viewport_height)
    before = float(flick.property("contentY") or 0)
    flick.setProperty("contentY", target)
    QCoreApplication.processEvents()
    QTest.qWait(150)
    after = float(flick.property("contentY") or 0)
    return {"object": name, "content_height": content_height, "viewport_height": viewport_height,
            "content_y_before": before, "requested_bottom": target, "content_y_after": after,
            "reached_bottom": abs(after - target) <= 1.0}


def _wait_layout_stable(root, scroll, action, QCoreApplication, QTest, timeout_ms=4000):
    """Wait for real QML geometry to settle; no fixed blind sleep as proof."""
    started = time.monotonic()
    previous = None
    stable_samples = 0
    samples = 0
    last = None
    while (time.monotonic() - started) * 1000 < timeout_ms:
        QCoreApplication.processEvents()
        flick = scroll.property("contentItem")
        action_point = action.mapToItem(root.contentItem(), 0, 0)
        last = (
            round(float(scroll.property("contentHeight") or 0), 2),
            round(float(scroll.property("availableHeight") or scroll.height()), 2),
            round(float(scroll.height()), 2),
            round(float(action_point.y()), 2),
            round(float(action.height()), 2),
            round(float(_read(flick, "contentHeight") or 0), 2),
        )
        samples += 1
        if last == previous:
            stable_samples += 1
        else:
            stable_samples = 0
        if stable_samples >= 3:
            return {"stable": True, "sample_count": samples,
                    "elapsed_ms": round((time.monotonic() - started) * 1000, 1),
                    "signature": list(last)}
        previous = last
        QTest.qWait(50)
    return {"stable": False, "sample_count": samples,
            "elapsed_ms": round((time.monotonic() - started) * 1000, 1),
            "signature": list(last) if last is not None else None}


def _seed_knowledge(adapter):
    fixture_rows = []
    for index in range(3):
        if not adapter.new_note():
            raise RuntimeError("synthetic_knowledge_new_note_fixture_failed")
        title = f"合成闪记布局样例 {index + 1} · 只读视觉验收"
        body = "\n\n".join(
            f"第 {paragraph + 1} 段：这是隔离测试用的合成正文，用于验证本地闪记详情区域的滚动、文字换行和底部操作可达性。"
            for paragraph in range(22 if index == 2 else 5)
        )
        adapter.edit_draft(title=title, body=body, tags=("合成", "布局"),
                           source_note="FULL-FIX02 disposable visual fixture")
        preview = adapter.preview_save()
        token = str(preview.get("token") or "")
        if not token or not adapter.confirm_save(token):
            raise RuntimeError("synthetic_knowledge_fixture_commit_failed")
        fixture_rows.append({"title": title, "body_chars": len(body), "fixture_only": True})
    adapter.refresh()
    readback = list(adapter._service.list_notes())
    if len(readback) != 3:
        raise RuntimeError(f"synthetic_knowledge_readback_count:{len(readback)}")
    return {"count": len(readback), "records": fixture_rows,
            "database_scope": "fresh disposable isolated V2 knowledge store; removed with TemporaryDirectory"}


def _seed_skills(adapter, target_count):
    cards = list(adapter.cards)
    for row in cards:
        token = str(row.get("token") or "")
        if token and not adapter.delete_card(token, True):
            raise RuntimeError("synthetic_skill_fixture_reset_failed")
    if target_count:
        # Use the existing V1-approved offline device-information template.
        # It contains only read-only workflow steps, is saved disabled, has no
        # workspace/launch target, and is never previewed or run in this probe.
        name = "隔离合成技能卡 · 长标题用于检查窄屏换行、列表可读性、宽窄布局切换以及多个停用模板记录是否完整显示"
        description = "仅供布局探针使用的隔离合成说明，验证长描述换行、滚动与内容可达；不含真实用户信息，不会触发技能调用或任务执行。" * 4
        if not adapter.create_workflow_card("device_info", name, description, "", []):
            raise RuntimeError("synthetic_offline_skill_fixture_create_failed")
        adapter.refresh()
        base = next((row for row in adapter.cards if str(row.get("name") or "") == name), None)
        if base is None:
            raise RuntimeError("synthetic_offline_skill_fixture_readback_missing")
        while len(adapter.cards) < target_count:
            if not adapter.copy_card(str(base.get("token") or "")):
                raise RuntimeError(f"synthetic_skill_fixture_copy_failed:{len(adapter.cards) + 1}")
            adapter.refresh()
        if len(adapter.cards) > target_count:
            for row in list(adapter.cards)[target_count:]:
                if not adapter.delete_card(str(row.get("token") or ""), True):
                    raise RuntimeError("synthetic_skill_fixture_trim_failed")
    adapter.refresh()
    rows = list(adapter.cards)
    if len(rows) != target_count:
        raise RuntimeError(f"synthetic_skill_readback_count:{len(rows)} != {target_count}")
    if any(bool(row.get("enabled")) for row in rows):
        raise RuntimeError("synthetic_skill_fixture_unexpected_enabled_card")
    return {"count": len(rows), "all_disabled": all(not bool(row.get("enabled")) for row in rows),
            "all_workflow_configs_without_workspace_targets": all(
                row.get("typeKey") == "workflow" and not bool(row.get("requiresWorkspace")) for row in rows),
            "records": [{"name": str(row.get("name") or ""), "description_chars": len(str(row.get("description") or "")),
                         "enabled": bool(row.get("enabled")), "available": bool(row.get("available")),
                         "typeKey": row.get("typeKey"), "requiresWorkspace": row.get("requiresWorkspace"),
                         "version": row.get("version")}
                        for row in rows],
            "fixture_scope": "V1-approved offline device-information skill template copied through PersonalSkillLabAdapter into a disposable isolated skill store; default disabled; no authorization, target launch, invocation preview, or workflow run"}


def _tab_state(root, route, selected_name, expected_id, QTest, Qt, QPoint, QCoreApplication, app):
    page_name = "coordinationInsightsPage" if route == "coordination" else "automationCenterPage"
    page = _object(root, page_name)
    if page is None:
        raise RuntimeError("tab_probe_page_or_control_missing")
    before = str(_read(page, "selectedSection") or "")
    prefix = "coordinationTab_" if route == "coordination" else "automationTab_"
    tab_items = [item for item in _items(root)
                 if str(item.property("objectName") or "").startswith(prefix)
                 and not str(item.property("objectName") or "").endswith("overflow")]
    by_id = {str(item.property("objectName"))[len(prefix):]: item for item in tab_items}
    target_id = expected_id if expected_id != before and expected_id in by_id else next(
        (candidate for candidate in by_id if candidate != before), "")
    if not target_id:
        raise RuntimeError("no_noncurrent_visible_tab_target")
    selected_name = prefix + target_id
    expected_id = target_id
    tab = by_id[target_id]
    if not bool(tab.isVisible()) or not bool(tab.isEnabled()):
        raise RuntimeError("target_tab_not_visible_enabled")
    bg = tab.property("background")
    label = tab.property("contentItem")

    def pixel_near_right(item):
        image = root.grabWindow()
        point = item.mapToItem(root.contentItem(), item.width() - 9, item.height() / 2)
        scale_x = image.width() / max(1, float(root.width()))
        scale_y = image.height() / max(1, float(root.height()))
        px = max(0, min(image.width() - 1, round(point.x() * scale_x)))
        py = max(0, min(image.height() - 1, round(point.y() * scale_y)))
        return image.pixelColor(px, py).name().lower()

    checked_before = [str(item.property("objectName")) for item in tab_items
                      if bool(_read(item, "checked"))]
    initial = {"selected_section": before, "selected_target_is_noncurrent": target_id != before,
               "target_object_name": selected_name, "checked": _read(tab, "checked"),
               "highlighted": _read(tab, "highlighted"),
               "background_color": _read(bg, "color") if bg else None,
               "label_color": _read(label, "color") if label else None,
               "sampled_actual_pixel_near_right": pixel_near_right(tab),
               "checked_object_names": checked_before}
    tab.forceActiveFocus()
    QCoreApplication.processEvents()
    QTest.qWait(40)
    initial["active_focus"] = bool(tab.hasActiveFocus())
    initial["focus_border"] = _read(bg, "border.color") if bg else None
    point = tab.mapToItem(root.contentItem(), tab.width() / 2, tab.height() / 2)
    QTest.mouseMove(root, QPoint(round(point.x()), round(point.y())))
    QCoreApplication.processEvents()
    QTest.qWait(60)
    initial["hovered"] = _read(tab, "hovered")
    initial["hover_background"] = _read(bg, "color") if bg else None
    initial["hover_pixel_near_right"] = pixel_near_right(tab)
    click_events = []
    def on_clicked():
        click_events.append({"at": time.perf_counter()})
    tab.clicked.connect(on_clicked)
    current_before_disabled = str(_read(page, "selectedSection") or "")
    tab.setProperty("enabled", False)
    QCoreApplication.processEvents()
    disabled = {"enabled": bool(tab.isEnabled()), "opacity": _read(bg, "opacity") if bg else None,
                "background": _read(bg, "color") if bg else None}
    point = tab.mapToItem(root.contentItem(), tab.width() / 2, tab.height() / 2)
    QTest.mouseClick(root, Qt.LeftButton, pos=QPoint(round(point.x()), round(point.y())))
    QCoreApplication.processEvents()
    QTest.qWait(60)
    disabled["mouse_activation_blocked"] = (
        str(_read(page, "selectedSection") or "") == current_before_disabled and len(click_events) == 0
    )
    tab.setProperty("enabled", True)
    before_press = str(_read(page, "selectedSection") or "")
    point = tab.mapToItem(root.contentItem(), tab.width() / 2, tab.height() / 2)
    press_pos = QPoint(round(point.x()), round(point.y()))
    QTest.mousePress(root, Qt.LeftButton, pos=press_pos)
    QCoreApplication.processEvents()
    QTest.qWait(40)
    pressed = {"down": _read(tab, "down"), "checked": _read(tab, "checked"),
               "background": _read(bg, "color") if bg else None,
               "selected_section_while_pressed": str(_read(page, "selectedSection") or "")}
    QTest.mouseRelease(root, Qt.LeftButton, pos=press_pos)
    QCoreApplication.processEvents()
    QTest.qWait(100)
    after = str(_read(page, "selectedSection") or "")
    all_tabs = tab_items
    checked_ids = [str(item.property("objectName")) for item in all_tabs if bool(_read(item, "checked"))]
    highlighted_ids = [str(item.property("objectName")) for item in all_tabs if bool(_read(item, "highlighted"))]
    state = {"initial": initial, "disabled_render_only": disabled,
             "pressed_state": pressed,
             "after_mouse_selection": {"selected_section": after, "expected_section": expected_id,
                                       "checked": _read(tab, "checked"),
                                       "highlighted": _read(tab, "highlighted"),
                                       "background": _read(bg, "color") if bg else None,
                                       "label_color": _read(label, "color") if label else None,
                                       "sampled_actual_pixel_near_right": pixel_near_right(tab),
                                       "action_count_signal_count": len(click_events),
                                       "checked_object_names": checked_ids,
                                       "highlighted_object_names": highlighted_ids}}
    state["selection_contract_pass"] = (
        after == expected_id and bool(_read(tab, "checked")) and bool(_read(tab, "highlighted"))
        and target_id != before and disabled["mouse_activation_blocked"]
        and len(click_events) == 1 and len(checked_ids) == 1 and len(highlighted_ids) == 1
        and checked_ids[0] == selected_name and highlighted_ids[0] == selected_name
    )
    return state


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--lab", choices=("none", "knowledge", "skills"), required=True)
    parser.add_argument("--route", choices=("personal-knowledge", "personal-skills", "coordination", "automation"), required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--preview-dialog", action="store_true")
    parser.add_argument("--preview-theme", choices=("light", "dark"), default="dark")
    parser.add_argument("--preview-density", choices=("standard", "compact"), default="standard")
    args = parser.parse_args()
    if args.route == "personal-knowledge" and args.lab != "knowledge":
        raise SystemExit("personal-knowledge requires --lab knowledge")
    if args.route == "personal-skills" and args.lab != "skills":
        raise SystemExit("personal-skills requires --lab skills")
    if args.preview_dialog and args.route != "personal-knowledge":
        raise SystemExit("preview dialog is available only for personal knowledge")

    os.environ["QT_QPA_PLATFORM"] = "windows"
    os.environ["QT_QUICK_BACKEND"] = "software"
    os.environ.pop("QT_ENABLE_HIGHDPI_SCALING", None)
    from PySide6.QtCore import QCoreApplication, QEvent, QPoint, Qt, QTimer
    from PySide6.QtGui import QFontDatabase, QGuiApplication
    from PySide6.QtGui import QWheelEvent
    from PySide6.QtQml import QQmlApplicationEngine
    from PySide6.QtTest import QTest
    from PySide6.QtCore import QLibraryInfo, QPointF

    args.output.mkdir(parents=True, exist_ok=True)
    records: list[dict] = []
    errors: list[str] = []
    warnings: list[str] = []
    with tempfile.TemporaryDirectory(prefix="zdff02-", dir=str(ROOT.parent)) as isolated:
        isolated_root = Path(isolated)
        local_app_data = isolated_root / "localappdata"
        pref_dir = local_app_data / "ZhangdengV2-Lab"
        temp_root = isolated_root / "temp"
        pref_dir.mkdir(parents=True)
        temp_root.mkdir()
        (pref_dir / "preferences.json").write_text(
            json.dumps({"schema_version": 1, "theme": "light", "density": "standard"}) + "\n",
            encoding="utf-8",
        )
        os.environ["LOCALAPPDATA"] = str(local_app_data)
        os.environ["TEMP"] = str(temp_root)
        os.environ["TMP"] = str(temp_root)
        tempfile.tempdir = None
        sys.path.insert(0, str(APP_DIR))
        sys.argv = [str(APP_DIR / "main.py"), "--dev-isolated-db", "--dev-window-size", "1366x768"]
        if args.lab == "knowledge":
            sys.argv.append("--dev-knowledge-lab")
        elif args.lab == "skills":
            sys.argv.append("--dev-skill-lab")
        import main as product_main
        original_load = QQmlApplicationEngine.load

        def load_and_capture(engine, *load_args):
            engine.warnings.connect(lambda batch: warnings.extend(w.toString() for w in batch))
            loaded = original_load(engine, *load_args)
            caller = sys._getframe(1).f_locals
            app = caller.get("app")
            bridge = caller.get("bridge")
            if app is None or bridge is None:
                errors.append("startup_capture_context_unavailable")
                return loaded

            def run_probe():
                try:
                    root = next((obj for obj in engine.rootObjects() if hasattr(obj, "grabWindow")), None)
                    if root is None:
                        raise RuntimeError("visible_QQuickWindow_missing")
                    root.show()
                    root.requestActivate()
                    QTest.qWait(350)
                    fonts = list(QFontDatabase.families())
                    environment = {
                        "python": sys.version.split()[0], "pyside": __import__("PySide6").__version__,
                        "qt": QLibraryInfo.version().toString(), "qpa": QGuiApplication.platformName(),
                        "windows": platform.platform(), "font_family_count": len(fonts),
                        "chinese_font_available": {n: n in fonts for n in ("Microsoft YaHei UI", "Microsoft YaHei", "SimSun")},
                        "screen_logical_geometry": [root.screen().geometry().width(), root.screen().geometry().height()] if root.screen() else None,
                        "screen_dpr": float(root.screen().devicePixelRatio()) if root.screen() else None,
                        "local_window_size_before_probe": [int(root.width()), int(root.height())],
                        "temporary_root": str(isolated_root),
                        "window_dpi": None,
                    }
                    try:
                        environment["window_dpi"] = int(ctypes.windll.user32.GetDpiForWindow(int(root.winId())))
                    except Exception:
                        pass

                    knowledge_adapter = caller.get("knowledge_adapter")
                    skills_adapter = caller.get("skill_adapter")
                    personal_knowledge = caller.get("personal_knowledge")
                    personal_skills = caller.get("personal_skills")
                    if args.lab == "knowledge":
                        if knowledge_adapter is None:
                            raise RuntimeError("isolated_knowledge_adapter_missing")
                        environment["synthetic_knowledge_fixture"] = _seed_knowledge(knowledge_adapter)
                    elif args.lab == "skills":
                        if skills_adapter is None or personal_skills is None:
                            raise RuntimeError("isolated_skill_adapter_missing")

                    mode_records = []
                    mode_list = [(args.preview_theme, args.preview_density)] if args.preview_dialog else SCENES
                    for scene_index, (theme, density) in enumerate(mode_list):
                        settings_evidence = _set_settings(root, bridge, theme, density, QTest, Qt, QPoint, QCoreApplication)
                        if not bridge.navigate(args.route):
                            raise RuntimeError(f"target_route_rejected:{args.route}")
                        QTest.qWait(260)
                        if str(bridge.property("currentPage")) != args.route:
                            raise RuntimeError("target_route_did_not_settle")

                        scene_record = {"theme": theme, "density": density, "settings_evidence": settings_evidence}
                        note_scroll = _object(root, "knowledgeNotesScroll") if args.lab == "knowledge" else None
                        if args.lab == "knowledge":
                            personal_knowledge.refresh()
                            rows = list(personal_knowledge.property("rows") or [])
                            if rows:
                                token = str(rows[0].get("token") or "")
                                if not token or not personal_knowledge.selectNote(token, False):
                                    raise RuntimeError("synthetic_knowledge_selection_failed")
                            QCoreApplication.processEvents()
                        elif args.lab == "skills":
                            target_count = (0, 1, 3, 5)[scene_index]
                            fixture = _seed_skills(skills_adapter, target_count)
                            personal_skills.refresh()
                            QCoreApplication.processEvents()
                            scene_record["synthetic_skill_fixture"] = fixture
                            if target_count:
                                cards = list(personal_skills.property("cards") or [])
                                long_name = next((str(c.get("name")) for c in cards if "隔离合成技能卡" in str(c.get("name"))), "")
                                if long_name:
                                    target = next((i for i in _items(root) if str(_read(i, "skillCardName") or "") == long_name), None)
                                    if target is not None and target.isVisible():
                                        _click(root, target, QTest, Qt, QPoint, QCoreApplication)
                            selected_card = next((c for c in list(personal_skills.property("cards") or [])
                                                  if str(c.get("token") or "") == str(personal_skills.property("selectedToken") or "")), None)
                            scene_record["selected_card_before_resize"] = {
                                "token_present": bool(personal_skills.property("selectedToken")),
                                "name": str((selected_card or {}).get("name") or ""),
                                "enabled": bool((selected_card or {}).get("enabled")),
                                "available": bool((selected_card or {}).get("available")),
                                "page_editing_token": str(_read(_object(root, "personalSkillsPage"), "editingToken") or ""),
                            }
                        width, height = (900, 650)
                        root.resize(width, height)
                        QTest.qWait(200)
                        scene_record["split_900"] = _read_split(root, args.route)
                        scene_record["viewport_900"] = [int(root.width()), int(root.height())]
                        if args.lab == "knowledge":
                            scene_record["knowledge_top_900"] = _capture(root, bridge, app, args.output,
                                f"knowledge-{scene_index}-900-top", args.route, theme, density,
                                settings_evidence, fonts, QCoreApplication, QTest)
                            scene_record["knowledge_scroll_bottom_900"] = _scroll_bottom(root, "knowledgeNotesScroll", QCoreApplication, QTest)
                            for name in ("previewSaveKnowledge", "deleteKnowledgeNote", "verifyKnowledgeResult"):
                                item = _object(root, name)
                                scene_record.setdefault("action_buttons_900_bottom", {})[name] = None if item is None else _rect_in_viewport(item, note_scroll, root)
                            scene_record["knowledge_bottom_900"] = _capture(root, bridge, app, args.output,
                                f"knowledge-{scene_index}-900-bottom", args.route, theme, density,
                                settings_evidence, fonts, QCoreApplication, QTest)
                            before_y = float(_object(root, "knowledgeNotesScroll").property("contentItem").property("contentY") or 0)
                            root.resize(1366, 768)
                            QTest.qWait(220)
                            scene_record["dynamic_900_to_1366"] = {
                                "content_y_before_resize": before_y,
                                "content_y_after_resize": float(_object(root, "knowledgeNotesScroll").property("contentItem").property("contentY") or 0),
                                "split": _read_split(root, args.route),
                            }
                            scene_record["knowledge_top_1366"] = _capture(root, bridge, app, args.output,
                                f"knowledge-{scene_index}-1366-top", args.route, theme, density,
                                settings_evidence, fonts, QCoreApplication, QTest)
                            scene_record["knowledge_scroll_bottom_1366"] = _scroll_bottom(root, "knowledgeNotesScroll", QCoreApplication, QTest)
                            for name in ("previewSaveKnowledge", "deleteKnowledgeNote", "verifyKnowledgeResult"):
                                item = _object(root, name)
                                scene_record.setdefault("action_buttons_1366_bottom", {})[name] = None if item is None else _rect_in_viewport(item, note_scroll, root)
                            scene_record["knowledge_bottom_1366"] = _capture(root, bridge, app, args.output,
                                f"knowledge-{scene_index}-1366-bottom", args.route, theme, density,
                                settings_evidence, fonts, QCoreApplication, QTest)
                            before_y = float(_object(root, "knowledgeNotesScroll").property("contentItem").property("contentY") or 0)
                            root.resize(900, 650)
                            QTest.qWait(220)
                            scene_record["dynamic_1366_to_900"] = {
                                "content_y_before_resize": before_y,
                                "content_y_after_resize": float(_object(root, "knowledgeNotesScroll").property("contentItem").property("contentY") or 0),
                                "split": _read_split(root, args.route),
                            }
                        elif args.lab == "skills":
                            scene_record["skills_top_900"] = _capture(root, bridge, app, args.output,
                                f"skills-{scene_index}-{target_count}-900-top", args.route, theme, density,
                                settings_evidence, fonts, QCoreApplication, QTest)
                            list_view = _object(root, "personalSkillCardList")
                            scene_record["skill_list_geometry_900"] = None if list_view is None else _rect(list_view, root)
                            scene_record["skill_list_count"] = len(list(personal_skills.property("cards") or []))
                            if list_view is not None:
                                model = list_view.property("model")
                                count = int(list_view.property("count") or (len(model) if model is not None else 0))
                                content_height = float(list_view.property("contentHeight") or 0)
                                list_view.setProperty("contentY", max(0.0, content_height - float(list_view.height())))
                                QCoreApplication.processEvents()
                                QTest.qWait(100)
                                scene_record["skill_list_bottom"] = {"count": count, "content_height": content_height,
                                    "viewport_height": float(list_view.height()), "content_y": float(list_view.property("contentY") or 0)}
                            scene_record["skills_bottom_900"] = _scroll_bottom(root, "personalSkillsSplitScroll", QCoreApplication, QTest)
                            scene_record["skill_page_bottom_capture_900"] = _capture(root, bridge, app, args.output,
                                f"skills-{scene_index}-{target_count}-900-bottom", args.route, theme, density,
                                settings_evidence, fonts, QCoreApplication, QTest)
                            for name in ("editPersonalSkill", "copyPersonalSkill", "togglePersonalSkill", "previewPersonalSkill"):
                                item = _object(root, name)
                                outer_scroll = _object(root, "personalSkillsSplitScroll")
                                scene_record.setdefault("skill_action_buttons_900_bottom", {})[name] = None if item is None else _rect_in_viewport(item, outer_scroll, root)
                            selected_token_before_resize = str(personal_skills.property("selectedToken") or "")
                            before_skill_y = float(_object(root, "personalSkillsSplitScroll").property("contentItem").property("contentY") or 0)
                            root.resize(1366, 768)
                            QTest.qWait(220)
                            after_skill_y = float(_object(root, "personalSkillsSplitScroll").property("contentItem").property("contentY") or 0)
                            scene_record["split_1366"] = _read_split(root, args.route)
                            scene_record["dynamic_900_to_1366"] = {"content_y_before_resize": before_skill_y,
                                "content_y_after_resize": after_skill_y,
                                "split": scene_record["split_1366"],
                                "selected_token_preserved": str(personal_skills.property("selectedToken") or "")
                                    == selected_token_before_resize}
                            scene_record["skills_top_1366"] = _capture(root, bridge, app, args.output,
                                f"skills-{scene_index}-{target_count}-1366-top", args.route, theme, density,
                                settings_evidence, fonts, QCoreApplication, QTest)
                            scene_record["skills_bottom_1366"] = _scroll_bottom(root, "personalSkillsSplitScroll", QCoreApplication, QTest)
                            scene_record["skills_bottom_capture_1366"] = _capture(root, bridge, app, args.output,
                                f"skills-{scene_index}-{target_count}-1366-bottom", args.route, theme, density,
                                settings_evidence, fonts, QCoreApplication, QTest)
                            for name in ("editPersonalSkill", "copyPersonalSkill", "togglePersonalSkill", "previewPersonalSkill"):
                                item = _object(root, name)
                                outer_scroll = _object(root, "personalSkillsSplitScroll")
                                scene_record.setdefault("skill_action_buttons_1366_bottom", {})[name] = None if item is None else _rect_in_viewport(item, outer_scroll, root)
                            before_skill_y = float(_object(root, "personalSkillsSplitScroll").property("contentItem").property("contentY") or 0)
                            root.resize(900, 650)
                            QTest.qWait(220)
                            after_skill_y = float(_object(root, "personalSkillsSplitScroll").property("contentItem").property("contentY") or 0)
                            scene_record["dynamic_1366_to_900"] = {"content_y_before_resize": before_skill_y,
                                "content_y_after_resize": after_skill_y,
                                "split": _read_split(root, args.route),
                                "selected_token_preserved": str(personal_skills.property("selectedToken") or "")
                                    == selected_token_before_resize}
                        else:
                            root.resize(900, 650)
                            QTest.qWait(160)
                            selected_name = "coordinationTab_queue" if args.route == "coordination" else "automationTab_editor"
                            selected_id = "queue" if args.route == "coordination" else "editor"
                            scene_record["tab_probe"] = _tab_state(root, args.route, selected_name, selected_id,
                                QTest, Qt, QPoint, QCoreApplication, app)
                            scene_record["page_900"] = _capture(root, bridge, app, args.output,
                                f"{args.route}-{scene_index}-900", args.route, theme, density,
                                settings_evidence, fonts, QCoreApplication, QTest)
                            root.resize(1366, 768)
                            QTest.qWait(160)
                            scene_record["page_1366"] = _capture(root, bridge, app, args.output,
                                f"{args.route}-{scene_index}-1366", args.route, theme, density,
                                settings_evidence, fonts, QCoreApplication, QTest)

                        if args.preview_dialog:
                            if not personal_knowledge.newNote(False):
                                raise RuntimeError("synthetic_preview_draft_rejected")
                            personal_knowledge.editTitle("FULL-FIX02 合成确认预览")
                            body = "\n\n".join(
                                f"合成确认正文第 {i + 1} 段：仅用于验证星夜与蓝天主题下的只读预览文字对比度、字体、滚动和按钮可达性。"
                                for i in range(46)
                            )
                            personal_knowledge.editBody(body)
                            QCoreApplication.processEvents()
                            note_scroll = _object(root, "knowledgeNotesScroll")
                            top_action = _object(root, "newKnowledgeNote")
                            # The real save action is below the current viewport
                            # in this long-note layout; bring it into the clipped
                            # viewport before clicking it.
                            save_button = _object(root, "previewSaveKnowledge")
                            if note_scroll is None or save_button is None:
                                raise RuntimeError("preview_save_layout_targets_missing")
                            scene_record["preview_action_layout_stability"] = _wait_layout_stable(
                                root, note_scroll, save_button, QCoreApplication, QTest)
                            if not scene_record["preview_action_layout_stability"]["stable"]:
                                raise RuntimeError("preview_save_layout_did_not_stabilize")
                            scroll_record = _scroll_bottom(root, "knowledgeNotesScroll", QCoreApplication, QTest)
                            save_rect = _rect(save_button, root) if save_button is not None else None
                            scroll_rect = _rect(note_scroll, root) if note_scroll is not None else None
                            if (not scroll_record["reached_bottom"] or not save_rect or not scroll_rect
                                    or save_rect["y"] < scroll_rect["y"] - 1
                                    or save_rect["bottom"] > scroll_rect["bottom"] + 1):
                                raise RuntimeError(
                                    "preview_save_button_not_inside_visible_page_viewport:" + json.dumps(
                                        {"scroll": scroll_record, "button": save_rect, "viewport": scroll_rect},
                                        ensure_ascii=False, sort_keys=True))
                            _click(root, save_button, QTest, Qt, QPoint, QCoreApplication)
                            QTest.qWait(120)
                            body_item = _object(root, "knowledgeSavePreviewBody")
                            dialog = _object(root, "knowledgeConfirmationDialog")
                            dialog_visible = bool(_read(dialog, "visible")) if dialog is not None else False
                            if body_item is None or dialog is None or not dialog_visible:
                                confirmation = dict(personal_knowledge.property("confirmation") or {})
                                raise RuntimeError(
                                    "knowledge_preview_dialog_not_open; "
                                    f"dirty={bool(personal_knowledge.property('dirty'))}; "
                                    f"confirmation_token={bool(confirmation.get('token'))}; "
                                    f"status={personal_knowledge.property('status')}"
                                )
                            body_color = _color(body_item.property("color"))
                            body_background = body_item.property("background")
                            body_bg = _color(body_background.property("color")) if body_background is not None else _color("#000000")
                            # Calculate actual WCAG relative-luminance contrast from rendered QML color properties.
                            l1, l2 = sorted((_luminance(body_color), _luminance(body_bg)), reverse=True)
                            contrast = (l1 + 0.05) / (l2 + 0.05)
                            body_font = body_item.property("font")
                            kind_value = _read(dialog, "capturedKind")
                            body_text = str(_read(body_item, "text") or "")
                            body_rect = _rect(body_item, root)
                            cancel_item = _object_direct(root, "cancelKnowledgeConfirmation")
                            confirm_item = _object_direct(root, "confirmKnowledgeOperation")
                            cancel_rect = _rect(cancel_item, root) if cancel_item is not None else None
                            confirm_rect = _rect(confirm_item, root) if confirm_item is not None else None
                            dialog_record = {
                                "dialog_visible": dialog_visible, "kind": str(kind_value or ""),
                                "body_text_chars": len(body_text),
                                "body_read_only": bool(_read(body_item, "readOnly")),
                                "body_select_by_mouse": bool(_read(body_item, "selectByMouse")),
                                "body_font_family": body_font.family() if body_font is not None and hasattr(body_font, "family") else "",
                                "body_font_pixel_size": body_font.pixelSize() if body_font is not None and hasattr(body_font, "pixelSize") else None,
                                "body_text_color": body_color.name(),
                                "body_background_color": body_bg.name(), "wcag_contrast_ratio": round(contrast, 2),
                                "scroll_body_rect": body_rect,
                                "scroll_body_ancestor_chain": _ancestor_chain(body_item, root),
                                "cancel_button": cancel_rect,
                                "confirm_button": confirm_rect,
                                "business_confirm_clicked": False,
                            }
                            dialog_record["capture"] = _capture(root, bridge, app, args.output,
                                f"knowledge-preview-{theme}-{density}", args.route, theme, density,
                                settings_evidence, fonts, QCoreApplication, QTest,
                                pixel_reference_color=body_bg.name())
                            scroll_flickable = _scrollable_ancestor(body_item)
                            dialog_record["scrollbar_candidates"] = (
                                _visible_scrollbars(root, scroll_flickable)
                                if scroll_flickable is not None else [])
                            dialog_record["long_body_wheel_scroll"] = _wheel_scroll_to_bottom(
                                root, scroll_flickable, QTest, QPoint, QPointF, QWheelEvent, Qt,
                                QCoreApplication)
                            dialog_record["long_body_scrollbar_drag"] = _drag_scrollbar_to_bottom(
                                root, scroll_flickable, QTest, QPoint, Qt, QCoreApplication)
                            if (dialog_record["long_body_wheel_scroll"]["reached_bottom_by_wheel"]
                                    or dialog_record["long_body_scrollbar_drag"].get("reached_bottom")):
                                dialog_record["scroll_bottom_capture"] = _capture(root, bridge, app, args.output,
                                    f"knowledge-preview-scroll-bottom-{theme}-{density}", args.route, theme, density,
                                    settings_evidence, fonts, QCoreApplication, QTest,
                                    pixel_reference_color=body_bg.name())
                            else:
                                dialog_record["scroll_capture_status"] = (
                                    "NOT_VERIFIED: Qt wheel and scrollbar input did not reach bottom; no bottom screenshot mislabeled"
                                )
                            _click(root, _object(root, "cancelKnowledgeConfirmation"), QTest, Qt, QPoint, QCoreApplication)
                            dialog_record["dialog_closed_by_cancel"] = not bool(_read(dialog, "visible"))
                            # Close out only the disposable synthetic draft via
                            # the page's ordinary explicit discard confirmation,
                            # so session shutdown does not retain a dirty draft.
                            _object(root, "knowledgeNotesScroll").property("contentItem").setProperty("contentY", 0)
                            QCoreApplication.processEvents()
                            QTest.qWait(100)
                            _click(root, top_action, QTest, Qt, QPoint, QCoreApplication)
                            discard_dialog = _object_direct(root, "discardKnowledgeDraftDialog")
                            discard_button = _text_item(root, "放弃并继续")
                            if not bool(_read(discard_dialog, "visible")) or discard_button is None:
                                raise RuntimeError("synthetic_draft_discard_confirmation_not_open")
                            _click(root, discard_button, QTest, Qt, QPoint, QCoreApplication)
                            dialog_record["synthetic_draft_discarded_via_ui"] = not bool(personal_knowledge.property("dirty"))
                            if not dialog_record["synthetic_draft_discarded_via_ui"]:
                                raise RuntimeError("synthetic_draft_not_discarded_after_ui_confirmation")
                            scene_record["knowledge_preview_dialog"] = dialog_record
                        mode_records.append(scene_record)
                        if args.preview_dialog:
                            break
                    records.append({"environment": environment, "mode_scenes": mode_records})
                except Exception as exc:
                    errors.append(f"{type(exc).__name__}:{exc}\n{traceback.format_exc()}")
                finally:
                    # A failed probe can leave only its own disposable draft
                    # dirty. Clear that synthetic in-memory draft so normal
                    # process teardown cannot wait on the product close guard.
                    if personal_knowledge is not None and bool(personal_knowledge.property("dirty")):
                        personal_knowledge.discardDraft()
                        QCoreApplication.processEvents()
                        environment["synthetic_failure_cleanup"] = (
                            "test-harness-only direct discard of the in-memory synthetic draft after a probe error; "
                            "not counted as UI discard verification"
                        )
                    app.quit()

            QTimer.singleShot(700, run_probe)
            return loaded

        QQmlApplicationEngine.load = load_and_capture
        try:
            product_main.main()
        finally:
            QQmlApplicationEngine.load = original_load

    summary = {
        "scope": "FINAL-BATCH05-LAYOUT-REDESIGN-FULL-FIX02",
        "lab_mode": args.lab, "route": args.route,
        "capture_driver_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "product_source_sha256": {
            relative: hashlib.sha256((ROOT / relative).read_bytes()).hexdigest()
            for relative in (
                "v2/app/qml/pages/PersonalKnowledgePage.qml",
                "v2/app/qml/pages/PersonalSkillsPage.qml",
                "v2/app/qml/pages/CoordinationPage.qml",
                "v2/app/qml/pages/AutomationPage.qml",
            )
        },
        "rendering_mode": "visible Windows QPA; temporary isolated LocalStore and LocalAppData",
        "settings_path": "theme/density set by QTest mouse clicks on SettingsPage controls; no direct preference setters or palette mutation",
        "captures": records, "qml_warnings": warnings, "errors": errors,
    }
    path = args.output / f"probe-{args.lab}-{args.route}-{'preview' if args.preview_dialog else 'layout'}.json"
    path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"manifest": str(path), "capture_count": sum(
        1 for scene in (records[0].get("mode_scenes", []) if records else [])
        for value in scene.values() if isinstance(value, dict) and "file" in value),
        "warning_count": len(warnings), "errors": errors}, ensure_ascii=False))
    return 0 if records and not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
