"""FINAL-BATCH05-FIX01: official direct-launch guard must not fail-close ordinary navigation."""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QGuiApplication  # noqa: E402

APP_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = APP_ROOT.parents[1]
for candidate in (APP_ROOT, REPOSITORY_ROOT / "src"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from application_direct_launch_bridge import ApplicationDirectLaunchBridge  # noqa: E402
from shell_bridge import ShellBridge  # noqa: E402


def _app():
    return QGuiApplication.instance() or QGuiApplication([])


def test_official_main_guard_uses_public_navigationBlocked_property():
    source = (APP_ROOT / "main.py").read_text(encoding="utf-8")
    assert "application_direct_launch.adapter" not in source
    assert "lambda: not application_direct_launch.navigationBlocked" in source


def test_buggy_adapter_attribute_guard_fail_closes_all_navigation():
    """Reproduce the official pre-fix lambda against the real bridge."""
    _app()
    shell = ShellBridge("isolated_workspace")
    direct = ApplicationDirectLaunchBridge(None)
    shell.add_navigation_guard(
        lambda: not (direct.adapter is not None and direct.adapter.navigation_blocked)
    )
    assert shell.currentPage == "home"
    assert shell.navigate("workspace") is False
    assert shell.currentPage == "home"


def test_fixed_guard_allows_navigation_when_direct_launch_is_idle():
    _app()
    shell = ShellBridge("isolated_workspace")
    direct = ApplicationDirectLaunchBridge(None)
    shell.add_navigation_guard(lambda: not direct.navigationBlocked)
    assert shell.navigate("workspace") is True
    assert shell.currentPage == "workspace"
    assert shell.navigate("files") is True
    assert shell.currentPage == "files"
    assert shell.navigate("settings") is True
    assert shell.currentPage == "settings"


class _LaunchAdapter:
    def __init__(self, blocked: bool):
        self.enabled = True
        self.navigation_blocked = blocked


def test_fixed_guard_still_blocks_when_direct_launch_is_unresolved():
    _app()
    shell = ShellBridge("isolated_workspace")
    direct = ApplicationDirectLaunchBridge(_LaunchAdapter(True))
    shell.add_navigation_guard(lambda: not direct.navigationBlocked)
    assert direct.navigationBlocked is True
    assert shell.navigate("workspace") is False
    assert shell.currentPage == "home"
    direct.adapter_for_test = None  # keep intent obvious; flip via adapter field
    direct._adapter.navigation_blocked = False
    assert direct.navigationBlocked is False
    assert shell.navigate("workspace") is True
    assert shell.currentPage == "workspace"
