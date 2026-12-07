from __future__ import annotations

import json
import os
import argparse
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QObject, Property, Signal, QCoreApplication, QEvent
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickView
from PySide6.QtCore import QUrl
from PySide6.QtQuickControls2 import QQuickStyle


class DemoShell(QObject):
    changed = Signal()

    def __init__(self, mode: str):
        super().__init__()
        self._mode = mode

    @Property(str, notify=changed)
    def sessionMode(self):
        return self._mode


class SkillCatalog(QObject):
    changed = Signal()

    def __init__(self, connected: bool):
        super().__init__()
        self._connected = connected

    @Property(bool, notify=changed)
    def connected(self):
        return self._connected


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    QQuickStyle.setStyle("Basic")
    app = QGuiApplication.instance() or QGuiApplication([])
    probe = Path(__file__).with_name("def13_all_features_probe.qml")
    cases = (("demo", True), ("demo", False), ("product", True),
             ("product", False), ("unknown", True))
    results = []
    errors = []
    for mode, connected in cases:
        view = QQuickView()
        view.resize(900, 650)
        shell = DemoShell(mode)
        catalog = SkillCatalog(connected)
        view.rootContext().setContextProperty("shell", shell)
        view.rootContext().setContextProperty("skillCatalog", catalog)
        view.setSource(QUrl.fromLocalFile(str(probe)))
        messages = [item.toString() for item in view.errors()]
        view.show()
        QCoreApplication.processEvents()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        QCoreApplication.processEvents()
        if not view.rootObject():
            errors.append({"mode": mode, "connected": connected, "messages": messages})
            view.close()
            continue
        root = view.rootObject()
        results.append({
            "mode": mode,
            "skillCatalog_connected": connected,
            "feature_state": root.property("def13SkillState"),
            "status_text": root.property("def13SkillStatus"),
            "runtime_warnings": messages,
        })
        view.close()
        QCoreApplication.processEvents()
    payload = {
        "probe": "AllFeaturesPage skills-apps-tasks-skills / #22 synthetic QML status",
        "cases": results,
        "load_errors": errors,
        "environment": {"PySide6": __import__("PySide6").__version__, "QT_QPA_PLATFORM": os.environ["QT_QPA_PLATFORM"]},
        "scope": "isolated synthetic bridges only; not formal service assembly or Windows visible UAT",
    }
    rendered = json.dumps(payload, ensure_ascii=False, indent=2)
    print(rendered)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")
    observed = {(row["mode"], row["skillCatalog_connected"]): row["feature_state"]
                for row in results}
    expected = {
        ("demo", True): "demo",
        ("demo", False): "disconnected",
        ("product", True): "partial",
        ("product", False): "disconnected",
        ("unknown", True): "unknown",
    }
    mismatches = {str(key): {"expected": value, "observed": observed.get(key)}
                  for key, value in expected.items() if observed.get(key) != value}
    if mismatches:
        print(json.dumps({"expectation_mismatches": mismatches}, ensure_ascii=False))
    return 1 if errors or mismatches else 0


if __name__ == "__main__":
    raise SystemExit(main())
