from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
import traceback
import uuid

os.environ["QT_QPA_PLATFORM"] = "windows"
os.environ["QT_QUICK_BACKEND"] = "software"

from PySide6.QtCore import QObject, QPoint, QPointF, QTimer, Qt, qVersion
from PySide6.QtGui import QFontDatabase
from PySide6.QtTest import QTest
import PySide6


REPO = Path(__file__).resolve().parents[4]
APP_ROOT = REPO / "v2" / "app"
EVIDENCE_ROOT = Path(__file__).resolve().parent
RUN_ID = uuid.uuid4().hex
SCENES = [
    {"id": "home", "route": "home", "page": "homePage"},
    {"id": "workspace", "route": "workspace", "page": "workspaceCorePage"},
    {"id": "clipboard", "route": "clipboard", "page": "clipboardTextPage"},
    {"id": "files", "route": "files", "page": "filesPage"},
    {"id": "apps", "route": "apps", "page": "appsPage"},
    {"id": "personal-notes", "route": "personal-knowledge", "page": "personalKnowledgePage"},
    {"id": "local-index", "route": "personal-knowledge", "page": "personalKnowledgePage",
     "tab": "textIndexTab", "state": "local-index"},
    {"id": "personal-skills", "route": "personal-skills", "page": "personalSkillsPage"},
    {"id": "favorites", "route": "favorites", "page": "favoritesPage"},
    {"id": "all-features", "route": "all", "page": "allFeaturesPage"},
    {"id": "command-palette", "route": "home", "page": "commandPalette", "openCommand": True},
    {"id": "quick-control", "route": "quick-control", "page": "quickControlPage"},
    {"id": "running-windows", "route": "running-windows", "page": "runningWindowsPage"},
    {"id": "skills-catalog", "route": "skills-catalog", "page": "genericSkillsCatalogPage"},
    {"id": "automation", "route": "automation", "page": "automationCenterPage"},
    {"id": "workflow-list", "route": "workflow-center", "page": "workflowCenterPage"},
    {"id": "workflow-editor", "route": "workflow-center", "page": "workflowCenterPage",
     "tab": "workflowTab_editor", "state": "editor"},
    {"id": "coordination", "route": "coordination", "page": "coordinationInsightsPage"},
    {"id": "read-only-insights", "route": "coordination", "page": "coordinationInsightsPage",
     "tab": "coordinationTab_insights", "state": "insights"},
    {"id": "proactive-coordination", "route": "coordination", "page": "coordinationInsightsPage",
     "tab": "coordinationTab_proactive", "state": "proactive"},
    {"id": "scenario-rules", "route": "coordination", "page": "coordinationInsightsPage",
     "tab": "coordinationTab_scenarios", "state": "scenarios"},
    {"id": "device-profile", "route": "device", "page": "devicePage"},
    {"id": "device-trends", "route": "device", "page": "devicePage",
     "tab": "deviceTrendsTab", "state": "trends"},
    {"id": "device-health", "route": "device", "page": "devicePage",
     "tab": "deviceHealthTab", "state": "health"},
    {"id": "device-self-check", "route": "device", "page": "devicePage",
     "tab": "deviceSelfCheckTab", "state": "self-check"},
    {"id": "settings", "route": "settings", "page": "settingsPage"},
]


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main() -> int:
    if len(sys.argv) < 4 or sys.argv[1] not in ("before", "after", "focus"):
        raise SystemExit("usage: capture_template_matrix_qt6.py before|after|focus WIDTH HEIGHT")
    stage = sys.argv[1]
    width, height = int(sys.argv[2]), int(sys.argv[3])
    if stage == "focus":
        focus_scenes = {"files", "all-features", "settings", "device-trends"}
        SCENES[:] = [scene for scene in SCENES if scene["id"] in focus_scenes]
    run_root = Path(tempfile.mkdtemp(prefix=f"zd-v1-phase-d-{RUN_ID}-", dir="D:/codex"))
    for name in ("LOCALAPPDATA", "APPDATA", "USERPROFILE", "TEMP", "TMP"):
        path = run_root / name
        path.mkdir(parents=True, exist_ok=True)
        os.environ[name] = str(path)
    screenshot_root = EVIDENCE_ROOT / "screenshots" / stage / f"{width}x{height}" / RUN_ID
    screenshot_root.mkdir(parents=True, exist_ok=True)
    result_path = EVIDENCE_ROOT / f"qt6_matrix_{stage}_{width}x{height}_{RUN_ID}.json"
    sys.path.insert(0, str(APP_ROOT))
    sys.path.insert(0, str(REPO / "src"))

    from PySide6.QtQml import QQmlApplicationEngine
    import main as product_main

    sys.argv = [str(APP_ROOT / "main.py"), f"--dev-window-size={width}x{height}"]
    result: dict[str, object] = {
        "stage": stage,
        "runId": RUN_ID,
        "pythonExecutable": sys.executable,
        "pythonVersion": sys.version,
        "pyside6": PySide6.__version__,
        "qt": qVersion(),
        "platform": os.environ.get("QT_QPA_PLATFORM"),
        "quickBackend": os.environ.get("QT_QUICK_BACKEND"),
        "isolatedProfileRoot": str(run_root),
        "actualSessionMode": "",
        "logicalViewport": [width, height],
        "fontFamilies": 0,
        "chineseFontFamilies": [],
        "scenes": [],
        "settingsControlEvents": [],
        "warnings": [],
        "limitations": [
            "Real Qt 6 product composition in a freshly created isolated Windows profile.",
            "Theme and density are set only through visible SettingsPage controls and read back from Preferences.",
            "No save, authorization, task, workflow, file operation, clipboard read, or device sampling was initiated.",
            "QtTest generated UI mouse events for route tabs and controls; physical input, UIA, IME, and 100%/150% DPI remain outside this run.",
        ],
    }
    callback_errors: list[str] = []

    def find(root, name: str):
        pending = [root]
        content_item = getattr(root, "contentItem", None)
        if callable(content_item):
            pending.append(content_item())
        seen: set[int] = set()
        held: list[object] = []
        related: list[str] = []
        while pending:
            item = pending.pop()
            if item is None or id(item) in seen:
                continue
            seen.add(id(item))
            held.append(item)
            object_name = str(item.objectName())
            if object_name == name:
                return item
            if name.split("_")[0].casefold() in object_name.casefold():
                related.append(object_name)
            for getter in ("childItems", "children"):
                children = getattr(item, getter, None)
                if callable(children):
                    try:
                        pending.extend(list(children()))
                    except (RuntimeError, TypeError):
                        pass
        item = root.findChild(QObject, name)
        if item is not None:
            return item
        raise AssertionError({"missingProductControl": name, "relatedObjectNames": related[:80]})

    def visible(item) -> bool:
        value = item.property("visible")
        if value is not None:
            return bool(value)
        method = getattr(item, "isVisible", None)
        return bool(method()) if callable(method) else False

    def click(root, item, what: str) -> dict[str, object]:
        if not visible(item) or not item.isEnabled():
            raise AssertionError({"control": item.objectName(), "visible": visible(item),
                                  "enabled": item.isEnabled(), "purpose": what})
        center = item.mapToScene(QPointF(item.width() / 2.0, item.height() / 2.0))
        QTest.mouseClick(root, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         QPoint(round(center.x()), round(center.y())))
        QTest.qWait(120)
        return {"objectName": str(item.objectName()), "purpose": what,
                "visible": visible(item), "enabled": bool(item.isEnabled()),
                "size": [float(item.width()), float(item.height())],
                "sceneCenter": [float(center.x()), float(center.y())]}

    def capture(root, shell, preferences, scene, theme, density):
        if not shell.navigate(scene["route"]):
            raise AssertionError({"routeRefused": scene["route"], "scene": scene["id"]})
        QTest.qWait(180)
        interaction: dict[str, object] = {}
        if scene.get("tab"):
            tab = find(root, scene["tab"])
            interaction["tabClick"] = click(root, tab, "select visual section")
        if scene.get("openCommand"):
            QTest.keyClick(root, Qt.Key.Key_K, Qt.KeyboardModifier.ControlModifier)
            QTest.qWait(180)
            interaction["commandOpen"] = "QtTest Ctrl+K key event; navigation palette only"
        item = find(root, scene["page"])
        if not visible(item):
            raise AssertionError({"scene": scene["id"], "pageVisible": False,
                                  "pageObjectName": scene["page"]})
        focus_record: dict[str, object] | None = None
        if stage == "focus":
            events: list[dict[str, object]] = []
            for index in range(1, 9):
                QTest.keyClick(root, Qt.Key.Key_Tab)
                QTest.qWait(60)
                focused = getattr(root, "activeFocusItem", None)
                if callable(focused):
                    focused = focused()
                if focused is None:
                    events.append({"tabPress": index, "activeFocusItem": None})
                    continue
                focused_visible = visible(focused)
                focused_enabled = bool(focused.isEnabled())
                focused_active = bool(focused.property("activeFocus"))
                events.append({
                    "tabPress": index,
                    "objectName": str(focused.objectName()),
                    "visible": focused_visible,
                    "enabled": focused_enabled,
                    "activeFocus": focused_active,
                    "size": [float(focused.width()), float(focused.height())],
                })
                if focused_visible and focused_enabled and focused_active:
                    break
            focus_record = {
                "keyEvent": "QtTest Tab",
                "events": events,
                "status": ("visible-active-focus" if events and events[-1].get("activeFocus")
                           and events[-1].get("visible") and events[-1].get("enabled")
                           else "no-visible-active-focus"),
            }
        QTest.qWait(180)
        image = root.grabWindow()
        if image.isNull():
            raise AssertionError({"scene": scene["id"], "grabWindow": "null"})
        filename = f"{scene['id']}-{theme}-{density}-{width}x{height}.png"
        path = screenshot_root / filename
        if not image.save(str(path), "PNG"):
            raise AssertionError(f"Could not write product screenshot {path}")
        pixels = image.size()
        record = {
            "id": scene["id"], "route": scene["route"], "state": scene.get("state", "default"),
            "pageObjectName": str(item.objectName()), "pageVisible": visible(item),
            "theme": str(preferences.theme), "density": str(preferences.density),
            "logicalViewport": [int(root.width()), int(root.height())],
            "pixelSize": [pixels.width(), pixels.height()],
            "scale": [round(pixels.width() / root.width(), 4), round(pixels.height() / root.height(), 4)],
            "windowColor": root.color().name(), "screenshot": filename,
            "sha256": sha256(path), "sizeBytes": path.stat().st_size,
            "interaction": interaction,
        }
        if focus_record is not None:
            record["focusProbe"] = focus_record
        if scene.get("openCommand"):
            palette = find(root, "commandPalette")
            record["commandPaletteVisible"] = visible(palette)
            if not visible(palette):
                raise AssertionError("Command palette did not open through the visible top-bar control.")
            QTest.keyClick(root, Qt.Key.Key_Escape)
            QTest.qWait(80)
        result["scenes"].append(record)

    def run(engine):
        try:
            roots = engine.rootObjects()
            if not roots:
                raise AssertionError("The product QML produced no root window.")
            root = roots[0]
            context = engine.rootContext()
            shell = context.contextProperty("shell")
            preferences = context.contextProperty("preferences")
            if shell is None or preferences is None or str(shell.sessionMode) != "product":
                raise AssertionError("The application did not enter the real product session.")
            if [int(root.width()), int(root.height())] != [width, height]:
                raise AssertionError({"actualViewport": [int(root.width()), int(root.height())],
                                      "requested": [width, height]})
            fonts = sorted(QFontDatabase.families())
            result["fontFamilies"] = len(fonts)
            result["chineseFontFamilies"] = [name for name in fonts if any(
                token.casefold() in name.casefold() for token in
                ("Microsoft YaHei", "SimSun", "SimHei", "DengXian", "等线")
            )]
            if not result["chineseFontFamilies"]:
                raise AssertionError("No Chinese-capable font family was detected.")
            result["actualSessionMode"] = str(shell.sessionMode)
            for theme in ("light", "dark"):
                for density in ("standard", "compact"):
                    if not shell.navigate("settings"):
                        raise AssertionError("Could not navigate to SettingsPage for visual settings.")
                    QTest.qWait(160)
                    theme_name = "themeLightButton" if theme == "light" else "themeDarkButton"
                    density_name = "densityStandardButton" if density == "standard" else "densityCompactButton"
                    if str(preferences.theme) != theme:
                        result["settingsControlEvents"].append(click(root, find(root, theme_name), "set theme"))
                    if str(preferences.density) != density:
                        result["settingsControlEvents"].append(click(root, find(root, density_name), "set density"))
                    page = find(root, "settingsPage")
                    if (str(preferences.theme), str(preferences.density)) != (theme, density):
                        raise AssertionError({"requested": [theme, density],
                                              "readBack": [preferences.theme, preferences.density]})
                    if (str(page.property("currentTheme")), str(page.property("currentDensity"))) != (theme, density):
                        raise AssertionError({"settingsPageTokens": [page.property("currentTheme"),
                                                                     page.property("currentDensity")]})
                    result["activeSettingsTokens"] = result.get("activeSettingsTokens", [])
                    result["activeSettingsTokens"].append({
                        "theme": str(preferences.theme), "density": str(preferences.density),
                        "pageTheme": str(page.property("currentTheme")),
                        "pageDensity": str(page.property("currentDensity")),
                    })
                    for scene in SCENES:
                        capture(root, shell, preferences, scene, theme, density)
                    QTest.qWait(100)
            root.close()
            QTest.qWait(900)
            from PySide6.QtGui import QGuiApplication
            QGuiApplication.quit()
        except Exception:
            callback_errors.append(traceback.format_exc())
            from PySide6.QtGui import QGuiApplication
            QGuiApplication.quit()

    class CaptureEngine(QQmlApplicationEngine):
        def load(self, url):
            self.warnings.connect(lambda values: result["warnings"].extend(w.toString() for w in values))
            super().load(url)
            if self.rootObjects():
                QTimer.singleShot(1100, lambda: run(self))

    product_main.QQmlApplicationEngine = CaptureEngine
    exit_code = product_main.main()
    result["applicationExitCode"] = exit_code
    result["warnings"] = list(dict.fromkeys(result["warnings"]))
    if callback_errors:
        result["callbackErrors"] = callback_errors
        result["status"] = "FAILED"
        result_path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        raise AssertionError(callback_errors[0])
    if exit_code != 0:
        result["status"] = "FAILED"
        result["applicationExitCode"] = exit_code
        result_path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        raise AssertionError(f"Product main returned {exit_code}")
    expected_scenes = len(SCENES) * 4
    if len(result["scenes"]) != expected_scenes:
        raise AssertionError({"expectedScenes": expected_scenes, "actualScenes": len(result["scenes"])})
    result["sceneCount"] = len(result["scenes"])
    if stage == "focus":
        result["focusComplete"] = all(
            scene.get("focusProbe", {}).get("status") == "visible-active-focus"
            for scene in result["scenes"]
        )
        result["status"] = "PASS" if result["focusComplete"] else "INCOMPLETE_FOCUS"
    expected_parent = Path("D:/codex").resolve(strict=True)
    resolved_root = run_root.resolve(strict=True)
    if resolved_root.parent != expected_parent or not re.fullmatch(
        rf"zd-v1-phase-d-{RUN_ID}-[a-z0-9_]+", resolved_root.name
    ):
        raise AssertionError({"refusingProfileCleanup": str(resolved_root)})
    entries = list(resolved_root.rglob("*"))
    if any(entry.is_symlink() for entry in entries):
        result["isolatedProfileCleanup"] = "retained: unexpected link found"
    else:
        result["isolatedProfileFileCount"] = sum(entry.is_file() for entry in entries)
        shutil.rmtree(resolved_root)
        result["isolatedProfileCleanup"] = "removed after normal product shutdown"
    result_path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "stage": stage, "pythonExecutable": sys.executable, "pyside6": PySide6.__version__,
        "qt": qVersion(), "sessionMode": result["actualSessionMode"],
        "viewport": result["logicalViewport"], "fontFamilies": result["fontFamilies"],
        "chineseFontFamilies": result["chineseFontFamilies"],
        "scenes": result["sceneCount"], "warnings": result["warnings"],
        "focusComplete": result.get("focusComplete"),
        "profileCleanup": result["isolatedProfileCleanup"], "result": str(result_path),
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
