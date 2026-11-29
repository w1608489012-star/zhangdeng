"""Focused offscreen regression check for V0.15 Ctrl+K candidate clicks."""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parents[1]
ROOT = HERE.parents[3]
EVIDENCE = HERE.parent / "evidence" / "command-palette-click-fix01"
sys.path.insert(0, str(HERE))

import run_v015_native as sample


def main() -> int:
    from PySide6.QtCore import QObject, QPoint, QPointF, Qt
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    app, engine, window, warnings, startup_seconds = sample.make_app(
        SimpleNamespace(
            visible=False, width=1366, height=768, theme="sky",
            density="standard", scale=1.0,
        )
    )
    if window is None:
        print(json.dumps({"status": "FAIL", "reason": "QML_LOAD_FAILED", "warnings": warnings}, ensure_ascii=False))
        return 2

    def find(name: str):
        return window.findChild(QObject, name)

    def wait(milliseconds: int = 100) -> None:
        sample.wait_events(app, milliseconds)

    def visual_items(root):
        pending = list(root.childItems())
        while pending:
            item = pending.pop()
            yield item
            if isinstance(item, QQuickItem):
                pending.extend(item.childItems())

    checks: list[dict[str, object]] = []
    before_warnings = len(warnings)
    preview = find("previewDialog")
    preview_count = int(window.property("previewOpenCount"))
    expected = [
        ("工作空间", "workspace"),
        ("文件", "files"),
        ("个人技能", "knowledge"),
        ("自动化", "automation"),
    ]
    for label, expected_route in expected:
        window.setProperty("route", "home")
        dialog = find("commandDialog")
        if dialog is None:
            checks.append({"candidate": label, "pass": False, "reason": "COMMAND_DIALOG_MISSING"})
            continue
        dialog.close()
        wait(30)
        QTest.keyClick(window, Qt.Key_K, Qt.KeyboardModifier.ControlModifier)
        wait(80)
        candidates = [
            item for item in visual_items(window.contentItem())
            if item.property("glyph") == "search"
            and str(item.property("text") or "").startswith(label)
        ]
        if len(candidates) != 1:
            checks.append({
                "candidate": label, "pass": False,
                "reason": "CANDIDATE_COUNT", "count": len(candidates),
            })
            continue
        target = candidates[0]
        center = target.mapToItem(
            window.contentItem(),
            QPointF(float(target.width()) / 2.0, float(target.height()) / 2.0),
        )
        QTest.mouseClick(
            window,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            QPoint(round(center.x()), round(center.y())),
        )
        wait(100)
        checks.append({
            "candidate": label,
            "pass": (
                str(window.property("route")) == expected_route
                and not bool(dialog.property("visible"))
            ),
            "expected_route": expected_route,
            "actual_route": str(window.property("route")),
            "dialog_closed": not bool(dialog.property("visible")),
        })

    main_qml = HERE / "Main.qml"
    qml_uri = main_qml.resolve().as_uri()
    new_warnings = [
        warning.replace(qml_uri + ":", "Main.qml:")
        for warning in warnings[before_warnings:]
    ]
    preview_unchanged = (
        preview is not None
        and int(window.property("previewOpenCount")) == preview_count
        and not bool(preview.property("visible"))
    )
    passed = (
        len(checks) == len(expected)
        and all(bool(check["pass"]) for check in checks)
        and preview_unchanged
        and not new_warnings
    )
    report = {
        "status": "PASS" if passed else "FAIL",
        "scope": "V0.15 isolated QML sample; offscreen mouse event only; no business services or database",
        "phase": "post-fix",
        "python": sys.version.split()[0],
        "pyside6": __import__("PySide6").__version__,
        "qt": __import__("PySide6").QtCore.qVersion(),
        "window": [int(window.width()), int(window.height())],
        "theme": "sky",
        "density": "standard",
        "startup_seconds": round(startup_seconds, 4),
        "main_qml_sha256": hashlib.sha256(main_qml.read_bytes()).hexdigest(),
        "checks": checks,
        "preview_unchanged": preview_unchanged,
        "warnings": new_warnings,
        "business_side_effects": "none; navigation-only sample with no business services",
    }
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    evidence_path = EVIDENCE / "green.json"
    evidence_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    report["evidence_file"] = evidence_path.relative_to(ROOT).as_posix()
    print(json.dumps(report, ensure_ascii=False))
    engine.deleteLater()
    app.quit()
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
