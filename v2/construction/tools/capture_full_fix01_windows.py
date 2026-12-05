"""Capture visible Windows-QPA evidence for FINAL-BATCH05 FULL-FIX01.

This is an isolated visual/geometry probe, not an EE01 test. It opens only the
V2 application with an isolated database, navigates pages, optionally scrolls
their viewport, and captures QQuickWindow pixels. It never confirms a dialog,
starts a target, changes a real file, reads the system clipboard, or writes to
the user's normal data directory.
"""
from __future__ import annotations

import argparse
import ctypes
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


def _object(root, name):
    from PySide6.QtCore import QObject
    if not name:
        return None
    pending = [root.contentItem()] if hasattr(root, "contentItem") else []
    hidden_matches = []
    while pending:
        item = pending.pop()
        if str(item.property("objectName") or "") == str(name):
            if item.isVisible():
                return item
            hidden_matches.append(item)
        if hasattr(item, "childItems"):
            pending.extend(item.childItems())
    if hidden_matches:
        return hidden_matches[0]
    return root.findChild(QObject, str(name))


def _visual_items(root):
    pending = [root.contentItem()] if hasattr(root, "contentItem") else []
    while pending:
        item = pending.pop()
        yield item
        if hasattr(item, "childItems"):
            pending.extend(item.childItems())


def _read(item, name):
    try:
        value = item.property(name)
        if value is None:
            return None
        if isinstance(value, (str, int, float, bool)):
            return value
        return str(value)
    except Exception:
        return None


def _rect(item, root):
    from PySide6.QtQuick import QQuickItem
    if not isinstance(item, QQuickItem):
        return {"quick_item": False}
    point = item.mapToItem(root.contentItem(), 0, 0)
    x, y, width, height = float(point.x()), float(point.y()), float(item.width()), float(item.height())
    flickable = item.property("contentItem")
    content_y = item.property("contentY")
    content_height = item.property("contentHeight")
    available_height = item.property("availableHeight")
    if flickable is not None and hasattr(flickable, "property"):
        if content_y is None:
            content_y = flickable.property("contentY")
        if content_height is None:
            content_height = flickable.property("contentHeight")
    return {
        "quick_item": True,
        "visible": bool(item.isVisible()),
        "enabled": bool(item.isEnabled()),
        "active_focus": bool(item.hasActiveFocus()),
        "x": round(x, 2), "y": round(y, 2),
        "width": round(width, 2), "height": round(height, 2),
        "right": round(x + width, 2), "bottom": round(y + height, 2),
        "implicit_width": round(float(item.implicitWidth()), 2),
        "implicit_height": round(float(item.implicitHeight()), 2),
        "text": _read(item, "text"),
        "content_y": content_y,
        "content_height": content_height,
        "available_height": available_height,
        "columns": _read(item, "columns"),
        "side_by_side": _read(item, "sideBySide"),
    }


def _dpi_for_window(root) -> int | None:
    try:
        hwnd = int(root.winId())
        return int(ctypes.windll.user32.GetDpiForWindow(hwnd))
    except Exception:
        return None


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--lab", choices=("none", "knowledge", "skills", "apps", "device"), default="none")
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    plan = json.loads(args.manifest.read_text(encoding="utf-8"))
    if not isinstance(plan, list) or not plan:
        raise SystemExit("manifest_must_be_nonempty_array")

    # Keep the Windows platform plugin and native font discovery enabled.
    os.environ["QT_QPA_PLATFORM"] = "windows"
    os.environ["QT_QUICK_BACKEND"] = "software"
    os.environ.pop("QT_ENABLE_HIGHDPI_SCALING", None)
    from PySide6.QtCore import QCoreApplication, QEvent, QObject, QPoint, Qt, QTimer
    from PySide6.QtGui import QFontDatabase, QGuiApplication, QKeyEvent
    from PySide6.QtQml import QQmlApplicationEngine
    from PySide6.QtTest import QTest
    from PySide6.QtCore import QLibraryInfo

    args.output.mkdir(parents=True, exist_ok=True)
    records: list[dict[str, object]] = []
    warnings: list[str] = []
    errors: list[str] = []

    # All LocalAppData, TEMP and LocalStore paths are scoped to this invocation.
    with tempfile.TemporaryDirectory(prefix="zdff01-", dir=str(ROOT.parent)) as isolated:
        isolated_root = Path(isolated)
        local_app_data = isolated_root / "localappdata"
        preference_dir = local_app_data / "ZhangdengV2-Lab"
        temp_root = isolated_root / "temp"
        preference_dir.mkdir(parents=True)
        temp_root.mkdir()
        first = plan[0]
        (preference_dir / "preferences.json").write_text(
            json.dumps({
                "schema_version": 1,
                "theme": first.get("theme", "light"),
                "density": first.get("density", "standard"),
            }) + "\n", encoding="utf-8",
        )
        os.environ["LOCALAPPDATA"] = str(local_app_data)
        os.environ["TEMP"] = str(temp_root)
        os.environ["TMP"] = str(temp_root)
        tempfile.tempdir = None

        sys.path.insert(0, str(APP_DIR))
        sys.argv = [str(APP_DIR / "main.py"), "--dev-isolated-db", "--dev-window-size", "1366x768"]
        lab_flags = {
            "knowledge": "--dev-knowledge-lab",
            "skills": "--dev-skill-lab",
            "apps": "--dev-app-lab",
            "device": "--dev-device-lab",
        }
        if args.lab != "none":
            sys.argv.append(lab_flags[args.lab])
        import main as product_main

        original_load = QQmlApplicationEngine.load

        def load_and_capture(engine, *load_args):
            engine.warnings.connect(
                lambda batch: warnings.extend(w.toString() for w in batch)
            )
            loaded = original_load(engine, *load_args)
            caller = sys._getframe(1).f_locals
            app = caller.get("app")
            bridge = caller.get("bridge")
            preferences = caller.get("preferences")
            workspace_core = caller.get("workspace_core")
            if app is None or bridge is None or preferences is None:
                errors.append("startup_capture_context_unavailable")
                return loaded

            def capture_all():
                try:
                    root = next((obj for obj in engine.rootObjects() if hasattr(obj, "grabWindow")), None)
                    if root is None:
                        raise RuntimeError("visible_QQuickWindow_missing")
                    root.show()
                    root.requestActivate()
                    QTest.qWait(350)
                    screen = root.screen()
                    if screen is None:
                        raise RuntimeError("QQuickWindow_has_no_screen")
                    environment = {
                        "python": sys.version.split()[0],
                        "pyside": __import__("PySide6").__version__,
                        "qt": QLibraryInfo.version().toString(),
                        "qpa": QGuiApplication.platformName(),
                        "quick_backend": os.environ.get("QT_QUICK_BACKEND"),
                        "font_family_count": len(QFontDatabase.families()),
                        "chinese_fonts_available": {
                            name: (name in QFontDatabase.families())
                            for name in ("Microsoft YaHei UI", "Microsoft YaHei", "SimSun")
                        },
                        "screen_geometry_px": [screen.geometry().width(), screen.geometry().height()],
                        "screen_device_pixel_ratio": float(screen.devicePixelRatio()),
                        "native_window_dpi": _dpi_for_window(root),
                        "windows": platform.platform(),
                        "isolated_root": str(isolated_root),
                    }
                    if args.lab == "device":
                        if workspace_core is None:
                            raise RuntimeError("isolated_workspace_store_unavailable")
                        device_monitor = caller.get("device_monitor")
                        if device_monitor is None or bool(_read(device_monitor, "monitoring")):
                            raise RuntimeError("device_monitor_not_idle; synthetic visual probe requires sampling stopped")
                        # Add one explicitly synthetic row to the disposable SQLite only.
                        # This allows the page to render and navigate between list/detail
                        # without starting the device sampler or querying machine telemetry.
                        case_id = workspace_core.tasks.store.create_health_case(
                            "合成布局样例：设备记录（非诊断）", "visual_fixture",
                            status="monitoring", provenance="manual",
                            evidence_source="FULL-FIX01 隔离合成视觉夹具",
                            details="仅用于列表与详情布局验证；不代表真实设备异常或诊断。",
                        )
                        rows = workspace_core.tasks.store.connection.execute(
                            "SELECT id, title, provenance, evidence_source FROM health_cases WHERE id = ?",
                            (case_id,),
                        ).fetchall()
                        if len(rows) != 1 or str(rows[0]["evidence_source"]) != "FULL-FIX01 隔离合成视觉夹具":
                            raise RuntimeError("synthetic_health_fixture_independent_readback_failed")
                        environment["synthetic_device_case"] = {
                            "id": int(rows[0]["id"]), "title": str(rows[0]["title"]),
                            "provenance": str(rows[0]["provenance"]),
                            "evidence_source": str(rows[0]["evidence_source"]),
                            "sampler_started": bool(_read(device_monitor, "monitoring")),
                            "scope": "disposable isolated SQLite only; no device samples requested",
                        }
                    for entry in plan:
                        print(f"probe_entry_start={entry.get('id')}", flush=True)
                        theme = str(entry.get("theme", "light"))
                        density = str(entry.get("density", "standard"))
                        if not preferences.setTheme(theme) or not preferences.setDensity(density):
                            raise RuntimeError(f"isolated_preferences_rejected:{theme}/{density}")
                        QCoreApplication.processEvents()
                        width, height = map(int, entry.get("size", [1366, 768]))
                        root.resize(width, height)
                        QTest.qWait(120)
                        route = str(entry["route"])
                        nav_before = str(bridge.property("currentPage"))
                        if nav_before != route and not bridge.navigate(route):
                            raise RuntimeError(f"route_rejected:{route}")
                        QTest.qWait(240)
                        for action in entry.get("set", []):
                            target = _object(root, action["object"])
                            if target is None:
                                raise RuntimeError(f"set_target_missing:{action['object']}")
                            if not target.setProperty(action["property"], action["value"]):
                                raise RuntimeError(f"property_rejected:{action['object']}.{action['property']}")
                        action_observations = []
                        def scroll_to_bottom(scroll_name: str) -> dict[str, object]:
                            scroll = _object(root, scroll_name)
                            if scroll is None:
                                raise RuntimeError(f"scroll_target_missing:{scroll_name}")
                            content = scroll.property("contentItem")
                            if content is None or not hasattr(content, "setProperty"):
                                raise RuntimeError(f"scroll_content_item_missing:{scroll_name}")
                            samples = []
                            for attempt in range(5):
                                QCoreApplication.processEvents()
                                QTest.qWait(80)
                                content_height = float(scroll.property("contentHeight") or 0)
                                available_height = float(scroll.property("availableHeight") or scroll.property("height") or 0)
                                target_y = max(0.0, content_height - available_height)
                                before_y = float(content.property("contentY") or 0)
                                if not content.setProperty("contentY", target_y):
                                    raise RuntimeError(f"scroll_content_y_rejected:{scroll_name}")
                                QCoreApplication.processEvents()
                                QTest.qWait(140)
                                after_y = float(content.property("contentY") or 0)
                                samples.append({
                                    "attempt": attempt + 1,
                                    "content_height": content_height,
                                    "viewport_height": available_height,
                                    "target_y": target_y,
                                    "before_y": before_y,
                                    "after_y": after_y,
                                })
                                if abs(after_y - target_y) <= 1.0:
                                    break
                            return {
                                "object": scroll_name,
                                "content_object_class": content.metaObject().className(),
                                "content_height": float(scroll.property("contentHeight") or 0),
                                "viewport_height": float(scroll.property("availableHeight") or scroll.property("height") or 0),
                                "content_y_after": float(content.property("contentY") or 0),
                                "attempts": samples,
                                "reached_bottom": bool(samples and abs(samples[-1]["after_y"] - samples[-1]["target_y"]) <= 1.0),
                            }
                        for action in entry.get("actions", []):
                            print(f"probe_action_start={entry.get('id')}:{action}", flush=True)
                            if "type" in action or "replace" in action:
                                action_kind = "type" if "type" in action else "replace"
                                target_name = action[action_kind]
                                target = _object(root, target_name)
                                if target is None or not hasattr(target, "forceActiveFocus"):
                                    raise RuntimeError(f"{action_kind}_target_missing:{target_name}")
                                target.forceActiveFocus()
                                QCoreApplication.processEvents()
                                input_window = target.window()
                                key_events = []
                                def send_qquick_key(key, text="", modifiers=Qt.NoModifier):
                                    press = QKeyEvent(QEvent.Type.KeyPress, key, modifiers, text)
                                    press_sent = bool(QGuiApplication.sendEvent(input_window, press))
                                    release = QKeyEvent(QEvent.Type.KeyRelease, key, modifiers, text)
                                    release_sent = bool(QGuiApplication.sendEvent(input_window, release))
                                    key_events.append({"key": int(key), "text": text,
                                                       "press_sent": press_sent,
                                                       "press_accepted": bool(press.isAccepted()),
                                                       "release_sent": release_sent})
                                if action_kind == "replace":
                                    send_qquick_key(Qt.Key_A, "a", Qt.ControlModifier)
                                    send_qquick_key(Qt.Key_Backspace)
                                for character in str(action["text"]):
                                    if character == " ":
                                        key = Qt.Key_Space
                                    elif character.isascii() and character.isalpha():
                                        key = Qt.Key(ord(character.upper()))
                                    elif character.isascii() and character.isdigit():
                                        key = Qt.Key(ord(character))
                                    else:
                                        key = Qt.Key_unknown
                                    send_qquick_key(key, character)
                                QCoreApplication.processEvents()
                                QTest.qWait(80)
                                action_observations.append({
                                    "action": action_kind,
                                    "object": target_name,
                                    "requested_text": str(action["text"]),
                                    "observed_text": _read(target, "text"),
                                    "active_focus_after": bool(target.hasActiveFocus()),
                                    "qt_key_event_count": len(key_events),
                                    "accepted_key_press_count": sum(1 for event in key_events if event["press_accepted"]),
                                })
                            elif "click" in action:
                                target = _object(root, action["click"])
                                if target is None or not hasattr(target, "mapToItem"):
                                    raise RuntimeError(f"click_target_missing:{action['click']}")
                                input_window = target.window()
                                if input_window is None:
                                    raise RuntimeError(f"click_target_has_no_window:{action['click']}")
                                point = target.mapToItem(
                                    input_window.contentItem(), target.width() / 2, target.height() / 2,
                                )
                                QTest.mouseClick(
                                    input_window, Qt.LeftButton,
                                    pos=QPoint(round(point.x()), round(point.y())),
                                )
                                QCoreApplication.processEvents()
                                QTest.qWait(120)
                                target_after = _object(root, str(action["click"]))
                                action_observations.append({
                                    "action": "mouse_click",
                                    "object": action["click"],
                                    "visible_after": bool(target_after.isVisible()) if target_after is not None else None,
                                    "enabled_after": bool(target_after.isEnabled()) if target_after is not None else None,
                                })
                            elif action.get("selectFirstDeviceCase"):
                                if args.lab != "device":
                                    raise RuntimeError("select_first_device_case_requires_device_lab")
                                deadline = time.monotonic() + 8
                                while bool(_read(bridge, "deviceHistoryLoading")) and time.monotonic() < deadline:
                                    QTest.qWait(10)
                                    QCoreApplication.processEvents()
                                rows = bridge.property("deviceHealthCases") or []
                                if not rows:
                                    bridge.refreshDeviceHistory()
                                    deadline = time.monotonic() + 8
                                    while bool(_read(bridge, "deviceHistoryLoading")) and time.monotonic() < deadline:
                                        QTest.qWait(10)
                                        QCoreApplication.processEvents()
                                    rows = bridge.property("deviceHealthCases") or []
                                if not rows:
                                    raise RuntimeError("synthetic_device_case_not_loaded")
                                token = str(rows[0].get("token") or "")
                                target_name = "deviceHealthCase_" + token
                                target = _object(root, target_name)
                                if not token or target is None:
                                    raise RuntimeError("synthetic_device_case_row_missing")
                                # Selection is a read-only view operation. Invoke the exact
                                # bridge endpoint wired by the rendered row; do not synthesize
                                # a screen click at a clipped row boundary.
                                visible_before = bool(target.isVisible())
                                enabled_before = bool(target.isEnabled())
                                row_geometry = _rect(target, root)
                                bridge.selectDeviceHealthCase(token)
                                QCoreApplication.processEvents()
                                deadline = time.monotonic() + 8
                                while bool(_read(bridge, "deviceHistoryLoading")) and time.monotonic() < deadline:
                                    QTest.qWait(10)
                                    QCoreApplication.processEvents()
                                action_observations.append({
                                    "action": "select_synthetic_device_case",
                                    "object": target_name,
                                    "interaction": "read-only selection bridge endpoint wired to this visible row; no external action",
                                    "row_visible_before": visible_before,
                                    "row_enabled_before": enabled_before,
                                    "row_geometry_before": row_geometry,
                                    "observed_selected_token": str(_read(bridge, "deviceHealthSelectedToken") or ""),
                                    "observed_selected_detail": bool(bridge.property("deviceHealthDetail")),
                                    "detail_panel_visible": bool(_read(_object(root, "deviceHealthDetailCard"), "visible")),
                                    "sampler_started": bool(_read(caller.get("device_monitor"), "monitoring")),
                                })
                            elif action.get("clearDeviceHealthDetail"):
                                bridge.clearDeviceHealthDetail()
                                QCoreApplication.processEvents()
                                QTest.qWait(80)
                                action_observations.append({
                                    "action": "clear_synthetic_device_detail",
                                    "interaction": "read-only bridge clear endpoint wired to the visible close-detail button",
                                    "observed_selected_token": str(_read(bridge, "deviceHealthSelectedToken") or ""),
                                    "detail_panel_visible": bool(_read(_object(root, "deviceHealthDetailCard"), "visible")),
                                    "sampler_started": bool(_read(caller.get("device_monitor"), "monitoring")),
                                })
                            elif action.get("scrollToBottom"):
                                target_name = str(action["scrollToBottom"])
                                action_observations.append({
                                    "action": "scroll_to_bottom",
                                    **scroll_to_bottom(target_name),
                                })
                            else:
                                raise RuntimeError(f"unknown_probe_action:{action}")
                        QCoreApplication.processEvents()
                        QTest.qWait(160)
                        if entry.get("focus"):
                            focus_target = _object(root, entry["focus"])
                            if focus_target is None:
                                raise RuntimeError(f"focus_target_missing:{entry['focus']}")
                            focus_target.forceActiveFocus()
                            QTest.qWait(60)
                            before_focus_object = app.focusObject()
                            focus_before = str(_read(before_focus_object, "objectName") or "") if before_focus_object else ""
                            QTest.keyClick(root, Qt.Key_Tab)
                            QCoreApplication.processEvents()
                            QTest.qWait(60)
                            focus_after = app.focusObject()
                            focus_record = {
                                "requested_focus_object": entry["focus"],
                                "focus_before_tab": focus_before,
                                "focus_after_tab_object_name": str(_read(focus_after, "objectName") or "") if focus_after else "",
                            }
                        else:
                            focus_record = None

                        def save_capture(capture_id: str, suffix: str = ""):
                            scroll_metrics = {}
                            scroll_target = entry.get("scrollToBottom")
                            if suffix == "bottom" and scroll_target:
                                scroll_metrics = scroll_to_bottom(str(scroll_target))
                            geometry = {}
                            for name in entry.get("inspect", []):
                                item = _object(root, name)
                                geometry[str(name)] = {"found": False} if item is None else _rect(item, root)
                            class_matches = {}
                            if entry.get("classes"):
                                all_objects = list(_visual_items(root))
                                for class_fragment in entry["classes"]:
                                    matches = []
                                    for candidate in all_objects:
                                        class_name = candidate.metaObject().className()
                                        if class_fragment in class_name:
                                            row = _rect(candidate, root)
                                            row["class"] = class_name
                                            row["object_name"] = str(_read(candidate, "objectName") or "")
                                            if _read(candidate, "columns") is not None:
                                                row["columns"] = _read(candidate, "columns")
                                            matches.append(row)
                                    class_matches[class_fragment] = matches
                            for name in entry.get("bottomInspect", []) if suffix == "bottom" else []:
                                item = _object(root, name)
                                geometry[str(name)] = {"found": False} if item is None else _rect(item, root)
                            for prefix in entry.get("objectNamePrefixes", []):
                                geometry[f"prefix:{prefix}"] = [
                                    str(_read(candidate, "objectName") or "")
                                    for candidate in _visual_items(root)
                                    if str(_read(candidate, "objectName") or "").startswith(prefix)
                                ]
                            if scroll_metrics:
                                geometry["scroll_to_bottom"] = scroll_metrics
                            image = root.grabWindow()
                            if image.isNull():
                                raise RuntimeError(f"null_window_capture:{capture_id}")
                            image_path = args.output / f"{capture_id}-{theme}-{density}-{width}x{height}.png"
                            if not image.save(str(image_path), "PNG"):
                                raise RuntimeError(f"png_save_failed:{capture_id}")
                            records.append({
                                "id": capture_id,
                                "route_requested": route,
                                "route_observed": str(bridge.property("currentPage")),
                                "size_requested_logical": [width, height],
                                "size_observed_logical": [int(root.width()), int(root.height())],
                                "image_pixels": [image.width(), image.height()],
                                "window_active": bool(root.isActive()),
                                "theme": theme, "density": density,
                                "lab_mode": args.lab,
                                "focus_tab_probe": focus_record,
                                "actions": action_observations,
                                "geometry": geometry,
                                "class_matches": class_matches,
                                "image_device_pixel_ratio": float(image.devicePixelRatio()),
                                "capture": "visible Windows QPA QQuickWindow.grabWindow; synthetic isolated session; not physical keyboard or DPI certification",
                                "file": image_path.name,
                            })

                        save_capture(str(entry["id"]))
                        print(f"probe_capture_saved={entry.get('id')}", flush=True)
                        if entry.get("scrollToBottom"):
                            save_capture(str(entry["id"]) + "-bottom", "bottom")
                            print(f"probe_capture_saved={entry.get('id')}-bottom", flush=True)
                    records.append({"environment": environment})
                except Exception as exc:
                    errors.append(f"{type(exc).__name__}:{exc}\n{traceback.format_exc()}")
                finally:
                    app.quit()

            QTimer.singleShot(650, capture_all)
            return loaded

        QQmlApplicationEngine.load = load_and_capture
        try:
            product_main.main()
        finally:
            QQmlApplicationEngine.load = original_load

    summary = {
        "lab_mode": args.lab,
        "rendering_mode": "visible Windows QPA; isolated synthetic LocalStore and temporary LocalAppData",
        "captures": records,
        "qml_warnings": warnings,
        "errors": errors,
    }
    (args.output / f"probe-{args.lab}.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
    )
    print(json.dumps({"lab": args.lab, "capture_count": len(records), "warnings": len(warnings), "errors": errors}, ensure_ascii=False))
    return 0 if records and not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
