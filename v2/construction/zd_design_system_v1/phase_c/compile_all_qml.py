from __future__ import annotations

import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[4]
QML_ROOT = ROOT / "v2/app/qml"
OUTPUT = Path(__file__).resolve().parent / "qml_compile_all.json"


def main() -> int:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QUrl, qVersion
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlComponent, QQmlEngine
    import PySide6

    app = QGuiApplication([sys.argv[0]])
    engine = QQmlEngine()
    engine.addImportPath(str(QML_ROOT))
    results = []
    failures = []
    for path in sorted(QML_ROOT.rglob("*.qml")):
        component = QQmlComponent(engine, QUrl.fromLocalFile(str(path)))
        errors = [entry.toString() for entry in component.errors()]
        record = {"file": str(path.relative_to(QML_ROOT)).replace("\\", "/"),
                  "status": component.status().name, "errors": errors}
        results.append(record)
        if component.status() != QQmlComponent.Status.Ready:
            failures.append(record)
    summary = {
        "python": sys.executable, "pythonVersion": sys.version,
        "pyside6": PySide6.__version__, "qt": qVersion(),
        "platform": os.environ.get("QT_QPA_PLATFORM"),
        "qmlFileCount": len(results), "readyCount": len(results) - len(failures),
        "failureCount": len(failures), "failures": failures, "components": results,
    }
    OUTPUT.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: summary[key] for key in (
        "python", "pyside6", "qt", "qmlFileCount", "readyCount", "failureCount"
    )}, ensure_ascii=False))
    app.quit()
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
