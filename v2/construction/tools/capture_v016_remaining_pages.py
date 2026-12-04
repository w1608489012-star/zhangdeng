"""Capture selected formal V2 pages using an isolated offscreen Qt session.

This is a rendering aid, not a Windows visible-GUI or native-input acceptance test.
It navigates only the application shell and never activates an operation button.
"""
from __future__ import annotations

import argparse
import inspect
import json
import os
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
APP_DIR = ROOT / "v2/app"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--theme", choices=("light", "dark"), required=True)
    parser.add_argument("--density", choices=("standard", "compact"), required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--lab", choices=(
        "none", "file", "device", "apps", "knowledge", "skills", "automation", "workflow",
    ), default="none")
    args = parser.parse_args()

    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    os.environ["QT_QUICK_BACKEND"] = "software"
    os.environ["QT_ENABLE_HIGHDPI_SCALING"] = "0"

    from PySide6.QtCore import QCoreApplication, QObject, QTimer
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlApplicationEngine
    from PySide6.QtTest import QTest

    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    args.output.mkdir(parents=True, exist_ok=True)
    records: list[dict[str, object]] = []
    errors: list[str] = []

    with tempfile.TemporaryDirectory(prefix="zdv016-", dir=str(ROOT.parent)) as isolated:
        root_dir = Path(isolated)
        app_data = root_dir / "appdata"
        app_data.mkdir()
        (app_data / "ZhangdengV2-Lab").mkdir()
        (app_data / "ZhangdengV2-Lab" / "preferences.json").write_text(
            json.dumps({"schema_version": 1, "theme": args.theme, "density": args.density}) + "\n",
            encoding="utf-8",
        )
        temp_dir = root_dir / "temp"
        temp_dir.mkdir()
        os.environ["LOCALAPPDATA"] = str(app_data)
        os.environ["TEMP"] = str(temp_dir)
        os.environ["TMP"] = str(temp_dir)
        tempfile.tempdir = None

        sys.path.insert(0, str(APP_DIR))
        sys.argv = [str(APP_DIR / "main.py"), "--dev-isolated-db", "--dev-window-size", "1366x768"]
        lab_flags = {
            "file": "--dev-file-lab",
            "device": "--dev-device-lab",
            "apps": "--dev-app-lab",
        "knowledge": "--dev-knowledge-lab",
        "skills": "--dev-skill-lab",
            "automation": "--dev-automation-lab",
            "workflow": "--dev-workflow-lab",
        }
        if args.lab != "none":
            sys.argv.append(lab_flags[args.lab])

        import main as product_main

        original_load = QQmlApplicationEngine.load

        def capture_after_load(engine, *load_args):
            engine.warnings.connect(lambda warnings: [print(warning.toString(), file=sys.stderr) for warning in warnings])
            loaded = original_load(engine, *load_args)
            caller = inspect.currentframe().f_back
            caller_locals = dict(caller.f_locals)
            app = caller_locals.get("app")
            bridge = caller_locals.get("bridge")
            if app is None or bridge is None:
                errors.append("startup_capture_context_unavailable")
                return loaded

            def render_all() -> None:
                try:
                    root = next((obj for obj in engine.rootObjects() if hasattr(obj, "grabWindow")), None)
                    if root is None:
                        raise RuntimeError("root_QQuickWindow_not_found")
                    for entry in manifest:
                        route = str(entry["route"])
                        width, height = entry.get("size", [1366, 768])
                        root.resize(int(width), int(height))
                        QCoreApplication.processEvents()
                        if str(bridge.property("currentPage")) != route:
                            if not bridge.navigate(route):
                                raise RuntimeError(f"route_rejected:{route}")
                        QTest.qWait(180)
                        QCoreApplication.processEvents()
                        target_name = entry.get("targetObject")
                        target = root.findChild(QObject, str(target_name)) if target_name else None
                        if entry.get("targetProperty"):
                            if target is None:
                                raise RuntimeError(f"target_not_found:{target_name}")
                            if not target.setProperty(str(entry["targetProperty"]), entry["targetValue"]):
                                raise RuntimeError(f"target_property_rejected:{target_name}.{entry['targetProperty']}")
                        QTest.qWait(180)
                        QCoreApplication.processEvents()
                        geometry = {}
                        for object_name in entry.get("inspectObjects", []):
                            item = root.findChild(QObject, str(object_name))
                            if item is None:
                                geometry[str(object_name)] = {"found": False}
                                continue
                            row = {
                                "found": True,
                                "visible": bool(item.property("visible")),
                                "enabled": bool(item.property("enabled")),
                                "x": float(item.property("x") or 0),
                                "y": float(item.property("y") or 0),
                                "width": float(item.property("width") or 0),
                                "height": float(item.property("height") or 0),
                            }
                            if hasattr(item, "mapToItem"):
                                point = item.mapToItem(root.contentItem(), 0, 0)
                                row["window_x"] = float(point.x())
                                row["window_y"] = float(point.y())
                                row["window_right"] = row["window_x"] + row["width"]
                                row["window_bottom"] = row["window_y"] + row["height"]
                            geometry[str(object_name)] = row
                        image = root.grabWindow()
                        if image.isNull():
                            raise RuntimeError(f"null_render:{entry['id']}")
                        path = args.output / f"{entry['id']}-{args.theme}-{args.density}-{width}x{height}.png"
                        if not image.save(str(path), "PNG"):
                            raise RuntimeError(f"screenshot_save_failed:{entry['id']}")
                        records.append({
                            "id": entry["id"], "route": route,
                            "current_route_observed": str(bridge.property("currentPage")),
                            "target_object": target_name,
                            "target_found": target is not None if target_name else None,
                            "logical_window": [int(root.width()), int(root.height())],
                            "image_px": [image.width(), image.height()],
                            "theme": args.theme, "density": args.density,
                            "isolated_lab": args.lab,
                            "geometry": geometry,
                            "rendering": "Qt Quick offscreen/software; not a native Windows screenshot or input test",
                            "file": path.name,
                        })
                except Exception as exc:  # preserve one-page failures while still exiting cleanly
                    errors.append(f"{type(exc).__name__}:{exc}")
                finally:
                    app.quit()

            QTimer.singleShot(500, render_all)
            return loaded

        QQmlApplicationEngine.load = capture_after_load
        try:
            product_main.main()
        finally:
            QQmlApplicationEngine.load = original_load

    summary = {
        "theme": args.theme, "density": args.density,
        "isolated_lab": args.lab,
        "rendering": "Qt Quick offscreen/software; not a native Windows screenshot or input test",
        "captures": records, "errors": errors,
    }
    (args.output / f"capture-{args.theme}-{args.density}.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
    )
    print(json.dumps({"captures": len(records), "errors": errors}, ensure_ascii=False))
    return 0 if records and not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
