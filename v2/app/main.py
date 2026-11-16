"""Start the SHELL01 Qt Quick application in a visible desktop session."""

from __future__ import annotations

import sys
from pathlib import Path
import argparse

from PySide6.QtCore import QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuickControls2 import QQuickStyle
from PySide6.QtQml import QQmlApplicationEngine

from shell_bridge import ShellBridge
from command_nav_bridge import CommandNavigationBridge
from workspace_core_bridge import WorkspaceCoreBridge, create_isolated_bridge


def main() -> int:
    parser = argparse.ArgumentParser(description="掌灯 V2 Qt Quick shell", add_help=False)
    parser.add_argument(
        "--dev-isolated-db",
        action="store_true",
        help="open the workspace page against a fresh temporary V1 LocalStore database",
    )
    options, qt_args = parser.parse_known_args(sys.argv[1:])
    QQuickStyle.setStyle("Basic")
    app = QGuiApplication([sys.argv[0], *qt_args])
    engine = QQmlApplicationEngine()
    bridge = ShellBridge()
    workspace_core = (
        create_isolated_bridge(Path(__file__).resolve().parents[2])
        if options.dev_isolated_db
        else WorkspaceCoreBridge()
    )
    navigator = None
    if options.dev_isolated_db:
        from super_brain.quick_commands import QuickCommandService
        from domain.command_navigation import CommandNavigation

        navigator = CommandNavigation(
            QuickCommandService(workspace_core.tasks),
            workspace_core.editor.repository,
            workspace_core.editor,
        )
    command_nav = CommandNavigationBridge(navigator, workspace_core, bridge)
    engine.rootContext().setContextProperty("shell", bridge)
    engine.rootContext().setContextProperty("workspaceCore", workspace_core)
    engine.rootContext().setContextProperty("commandNav", command_nav)
    qml_path = Path(__file__).resolve().parent / "qml" / "App.qml"
    try:
        engine.load(QUrl.fromLocalFile(str(qml_path)))
        if not engine.rootObjects():
            print(f"QML load failed: {qml_path}", file=sys.stderr)
            return 2
        return app.exec()
    finally:
        workspace_core.close()


if __name__ == "__main__":
    raise SystemExit(main())
