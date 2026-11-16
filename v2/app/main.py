"""Start the SHELL01 Qt Quick application in a visible desktop session."""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuickControls2 import QQuickStyle
from PySide6.QtQml import QQmlApplicationEngine

from shell_bridge import ShellBridge


def main() -> int:
    QQuickStyle.setStyle("Basic")
    app = QGuiApplication(sys.argv)
    engine = QQmlApplicationEngine()
    bridge = ShellBridge()
    engine.rootContext().setContextProperty("shell", bridge)
    qml_path = Path(__file__).resolve().parent / "qml" / "App.qml"
    engine.load(QUrl.fromLocalFile(str(qml_path)))
    if not engine.rootObjects():
        print(f"QML load failed: {qml_path}", file=sys.stderr)
        return 2
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
