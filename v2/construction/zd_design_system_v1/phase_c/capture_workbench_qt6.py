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
SCREENSHOT_ROOT = EVIDENCE_ROOT / "screenshots"
RESULT_PATH = EVIDENCE_ROOT / f"qt6_workbench_{sys.argv[1] if len(sys.argv) > 1 else '1366'}.json"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main() -> int:
    width = int(sys.argv[1]) if len(sys.argv) > 1 else 1366
    height = int(sys.argv[2]) if len(sys.argv) > 2 else (768 if width >= 1200 else 650)
    run_root = Path(tempfile.mkdtemp(prefix=f"zd-v1-phase-c-{RUN_ID}-", dir="D:/codex"))
    for name in ("LOCALAPPDATA", "APPDATA", "USERPROFILE", "TEMP", "TMP"):
        path = run_root / name
        path.mkdir(parents=True, exist_ok=True)
        os.environ[name] = str(path)
    SCREENSHOT_ROOT.mkdir(parents=True, exist_ok=True)
    sys.path.insert(0, str(APP_ROOT))
    sys.path.insert(0, str(REPO / "src"))

    from PySide6.QtQml import QQmlApplicationEngine
    import main as product_main

    sys.argv = [str(APP_ROOT / "main.py"), f"--dev-window-size={width}x{height}"]
    result: dict[str, object] = {
        "runId": RUN_ID,
        "pythonExecutable": sys.executable,
        "pythonVersion": sys.version,
        "pyside6": PySide6.__version__,
        "qt": qVersion(),
        "platform": os.environ.get("QT_QPA_PLATFORM"),
        "quickBackend": os.environ.get("QT_QUICK_BACKEND"),
        "isolatedProfileRoot": str(run_root),
        "expectedSessionMode": "product",
        "requestedLogicalViewport": [width, height],
        "screenshots": [],
        "settingsControlEvents": [],
        "navigationMouseEvents": [],
        "warnings": [],
        "limitations": [
            "Real Qt 6 product composition in a newly created isolated Windows profile under D:\\codex.",
            "Theme and density are changed through visible SettingsPage controls and read back from Preferences.",
            "No files, tasks, workflows, device sampling, clipboard reads, or other business operations were invoked.",
            "Physical keyboard, manual mouse, DPI scaling, IME, and UI Automation remain outside this probe.",
        ],
    }
    callback_errors: list[str] = []

    def find(root, name: str):
        item = root.findChild(QObject, name)
        if item is None:
            raise AssertionError(f"Product item not found: {name}")
        return item

    def click(root, item, expected: tuple[str, object] | None = None):
        if not item.isVisible() or not item.isEnabled():
            raise AssertionError({"objectName": item.objectName(), "visible": item.isVisible(),
                                  "enabled": item.isEnabled()})
        observation = {"objectName": str(item.objectName()), "visible": bool(item.isVisible()),
                       "enabled": bool(item.isEnabled()), "size": [float(item.width()), float(item.height())]}
        center = item.mapToScene(QPointF(item.width() / 2.0, item.height() / 2.0))
        observation["sceneCenter"] = [float(center.x()), float(center.y())]
        QTest.mouseClick(root, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         QPoint(round(center.x()), round(center.y())))
        QTest.qWait(160)
        if expected:
            actual = expected[0]()
            observation["actualValue"] = str(actual)
            if actual != expected[1]:
                raise AssertionError({"objectName": item.objectName(), "expected": expected[1],
                                      "actual": actual})
        return observation

    def geometry(root, home, density: str):
        grid = find(root, "homePocketGrid")
        card = find(root, "homeFourDimensionalPocket")
        center = find(root, "homePocketCenter")
        illustration = find(root, "homePocketIllustration")
        names = ("homePocketWork", "homePocketKnowledge", "homePocketAutomation", "homePocketTools")
        buttons = [find(root, name) for name in names]
        mapped = {}
        for name, item in zip(names, buttons):
            origin = item.mapToItem(grid, QPointF(0, 0))
            mapped[name] = {"x": round(float(origin.x()), 2), "y": round(float(origin.y()), 2),
                            "width": round(float(item.width()), 2), "height": round(float(item.height()), 2),
                            "visible": bool(item.isVisible()), "enabled": bool(item.isEnabled()),
                            "accessibleName": str(item.property("accessibleName") or item.property("text") or "")}
        center_origin = center.mapToItem(grid, QPointF(0, 0))
        art_size = float(illustration.width()) * float(illustration.scale())
        art_origin = illustration.mapToItem(grid, QPointF(0, 0))
        art_center = (float(art_origin.x()) + art_size / 2.0,
                      float(art_origin.y()) + art_size / 2.0)
        art_bounds = (art_center[0] - art_size / 2.0, art_center[1] - art_size / 2.0,
                      art_center[0] + art_size / 2.0, art_center[1] + art_size / 2.0)
        overlaps = {}
        for name, item in zip(names, buttons):
            pos = item.mapToItem(grid, QPointF(0, 0))
            bounds = (float(pos.x()), float(pos.y()), float(pos.x()) + item.width(),
                      float(pos.y()) + item.height())
            overlaps[name] = max(art_bounds[0], bounds[0]) < min(art_bounds[2], bounds[2]) - 0.5 and \
                max(art_bounds[1], bounds[1]) < min(art_bounds[3], bounds[3]) - 0.5
        if any(overlaps.values()):
            raise AssertionError({"renderedArtworkBounds": art_bounds, "buttonOverlaps": overlaps})
        sizes = {(round(float(item.width()), 2), round(float(item.height()), 2)) for item in buttons}
        if len(sizes) != 1:
            raise AssertionError({"entrySizes": sorted(sizes)})
        if round(float(buttons[0].x())) != round(float(buttons[3].x())):
            raise AssertionError("Top and bottom entries are not aligned on one vertical axis.")
        if round(float(buttons[1].y())) != round(float(buttons[2].y())):
            raise AssertionError("Left and right entries are not aligned on one horizontal axis.")
        center_x_in_card = grid.mapToItem(card, QPointF(grid.width() / 2.0, 0)).x()
        if abs(float(center_x_in_card) - float(card.width()) / 2.0) > 1.0:
            raise AssertionError({"gridCenterInCard": float(center_x_in_card), "cardWidth": float(card.width())})
        if grid.width() > card.width() + 0.5:
            raise AssertionError({"gridWidth": float(grid.width()), "cardWidth": float(card.width())})
        expected_art_size = 142.0 if density == "compact" else 158.0
        if abs(art_size - expected_art_size) > 1.5:
            raise AssertionError({"renderedArtworkSize": art_size, "expected": expected_art_size})
        return {
            "pageVisible": bool(home.isVisible()),
            "pocketCard": {"x": float(card.x()), "y": float(card.y()), "width": float(card.width()),
                           "height": float(card.height()), "variant": str(card.property("variant"))},
            "grid": {"width": float(grid.width()), "height": float(grid.height()),
                     "centerXInCard": float(center_x_in_card)},
            "centerContainerSize": [float(center.width()), float(center.height())],
            "illustrationFrameSize": [float(illustration.width()), float(illustration.height())],
            "illustrationScale": float(illustration.scale()),
            "renderedArtworkSize": art_size,
            "renderedArtworkBoundsInGrid": [round(v, 2) for v in art_bounds],
            "entryButtons": mapped,
            "renderedArtworkOverlapsEntry": overlaps,
            "statusRail": {name: bool(find(root, name).isVisible()) for name in (
                "homeDeviceStatusPill", "homeCoordinationStatusPill", "homeRecentTasksStatusPill"
            )},
            "emptyWellVisible": bool(find(root, "homeFavoritesEmptyWell").isVisible()),
        }

    def save_scene(root, theme: str, density: str, home, prefs):
        QTest.qWait(260)
        if not root.isVisible():
            raise AssertionError("Product window is not visible.")
        image = root.grabWindow()
        if image.isNull():
            raise AssertionError("Qt could not capture the product frame.")
        pixels = image.size()
        actual_width, actual_height = int(root.width()), int(root.height())
        ratio_x, ratio_y = pixels.width() / actual_width, pixels.height() / actual_height
        if abs(ratio_x - ratio_y) > 0.01:
            raise AssertionError({"pixelRatioX": ratio_x, "pixelRatioY": ratio_y})
        filename = f"home-{actual_width}x{actual_height}-{theme}-{density}.png"
        path = SCREENSHOT_ROOT / filename
        if not image.save(str(path), "PNG"):
            raise AssertionError(f"Could not save {path}")
        observation = geometry(root, home, density)
        record = {
            "file": filename,
            "sha256": sha256(path),
            "logicalViewport": [actual_width, actual_height],
            "pixelSize": [pixels.width(), pixels.height()],
            "pixelScale": round(ratio_x, 4),
            "themeReadBack": str(prefs.theme),
            "densityReadBack": str(prefs.density),
            "windowColor": root.color().name(),
            "geometry": observation,
        }
        result["screenshots"].append(record)

    def run(engine):
        try:
            roots = engine.rootObjects()
            if not roots:
                raise AssertionError("No root window from product QML.")
            root = roots[0]
            context = engine.rootContext()
            shell = context.contextProperty("shell")
            prefs = context.contextProperty("preferences")
            if shell is None or prefs is None or str(shell.sessionMode) != "product":
                raise AssertionError("Product session did not start in product mode.")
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
            result["actualLogicalViewport"] = [int(root.width()), int(root.height())]
            nav = {"homePocketWork": "workspace", "homePocketKnowledge": "personal-knowledge",
                   "homePocketAutomation": "automation", "homePocketTools": "device"}
            for theme in ("light", "dark"):
                for density in ("standard", "compact"):
                    shell.navigate("settings")
                    QTest.qWait(200)
                    theme_control = find(root, "themeLightButton" if theme == "light" else "themeDarkButton")
                    density_control = find(root, "densityStandardButton" if density == "standard" else "densityCompactButton")
                    if str(prefs.theme) != theme:
                        result["settingsControlEvents"].append(click(root, theme_control, (lambda: prefs.theme, theme)))
                    if str(prefs.density) != density:
                        result["settingsControlEvents"].append(click(root, density_control, (lambda: prefs.density, density)))
                    if str(prefs.theme) != theme or str(prefs.density) != density:
                        raise AssertionError({"theme": prefs.theme, "density": prefs.density,
                                              "requested": [theme, density]})
                    settings = find(root, "settingsPage")
                    if str(settings.property("currentTheme")) != theme or str(settings.property("currentDensity")) != density:
                        raise AssertionError({"settingsTheme": settings.property("currentTheme"),
                                              "settingsDensity": settings.property("currentDensity")})
                    shell.navigate("home")
                    QTest.qWait(260)
                    home = find(root, "homePage")
                    if not home.isVisible():
                        raise AssertionError("Workbench route did not become visible.")
                    save_scene(root, theme, density, home, prefs)
                    if len(result["navigationMouseEvents"]) == 0:
                        for name, target in nav.items():
                            events = []
                            shell.currentPageChanged.connect(
                                lambda current_events=events: current_events.append(str(shell.currentPage))
                            )
                            item = find(root, name)
                            observation = click(root, item, (lambda: shell.currentPage, target))
                            observation["events"] = list(events)
                            if events != [target]:
                                raise AssertionError({"objectName": name, "navigationEvents": events})
                            result["navigationMouseEvents"].append(observation)
                            shell.navigate("home")
                            QTest.qWait(120)
            root.close()
            QTest.qWait(900)
            result["normalCloseRequested"] = True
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
        raise AssertionError("Product scene probe failed: " + callback_errors[0])
    if exit_code != 0:
        raise AssertionError(f"Product main returned {exit_code}")
    if len(result["screenshots"]) != 4:
        raise AssertionError(f"Expected four theme/density scenes at {width}x{height}")
    if len(result["navigationMouseEvents"]) != 4:
        raise AssertionError("Expected four real Qt mouse-navigation observations.")
    expected_parent = Path("D:/codex").resolve(strict=True)
    resolved_run_root = run_root.resolve(strict=True)
    if resolved_run_root.parent != expected_parent or not re.fullmatch(
        rf"zd-v1-phase-c-{RUN_ID}-[a-z0-9_]+", resolved_run_root.name
    ):
        raise AssertionError({"refusingProfileCleanup": str(resolved_run_root)})
    profile_files = []
    contains_link = False
    for item in resolved_run_root.rglob("*"):
        if item.is_symlink():
            contains_link = True
        elif item.is_file():
            profile_files.append({
                "path": str(item.relative_to(resolved_run_root)),
                "size": item.stat().st_size,
                "sha256": sha256(item),
            })
    result["isolatedProfileInventory"] = profile_files
    if contains_link:
        result["isolatedProfileCleanup"] = "retained: unexpected link found"
    else:
        shutil.rmtree(resolved_run_root)
        result["isolatedProfileCleanup"] = "removed after normal product shutdown"
    result["screenshotCount"] = len(result["screenshots"])
    RESULT_PATH.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: result[key] for key in (
        "pythonExecutable", "pyside6", "qt", "actualSessionMode", "actualLogicalViewport",
        "fontFamilies", "chineseFontFamilies", "screenshotCount", "warnings", "navigationMouseEvents"
    )}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
