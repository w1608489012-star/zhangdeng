"""Fail-fast safety guard for the reviewed KNOWLEDGE-CORE02 test whitelist."""
from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys

import pytest


def _blocked(action: str):
    def fail(*_args, **_kwargs):
        raise RuntimeError(f"KNOWLEDGE-CORE02 test safety guard blocked {action}")
    return fail


def _safe_child(command, kwargs) -> bool:
    if kwargs.get("shell", False):
        return False
    env = kwargs.get("env") or os.environ
    if str(env.get("QT_QPA_PLATFORM", "")).casefold() != "offscreen":
        return False
    if not isinstance(command, (list, tuple)) or not command:
        return False
    exe = os.path.normcase(os.path.abspath(str(command[0])))
    if exe != os.path.normcase(os.path.abspath(sys.executable)):
        return False
    if len(command) >= 3 and command[1] == "-c":
        code = command[2]
        return isinstance(code, str) and len(code) <= 12000
    # V09 has one statically reviewed, pathless probe. It writes only a fresh
    # random TemporaryDirectory and is NOT_RUN on platforms without Windows.
    if len(command) == 2 and str(command[1]).replace("\\", "/").endswith(
        "/tools/windows_ntfs_probe_v05.py"
    ):
        return True
    return False


def pytest_configure(config):
    if str(os.environ.get("QT_QPA_PLATFORM", "")).casefold() != "offscreen":
        raise pytest.UsageError(
            "Set QT_QPA_PLATFORM=offscreen before collecting this reviewed test whitelist."
        )
    # Importing tkinter is safe; creating a native Tk/Toplevel window is not.
    try:
        import tkinter
        original_tk = tkinter.Tk
        original_toplevel = tkinter.Toplevel

        class BlockedTk(original_tk):
            def __init__(self, *_args, **_kwargs):
                raise RuntimeError("KNOWLEDGE-CORE02 test safety guard blocked tkinter.Tk visible window")

        class BlockedToplevel(original_toplevel):
            def __init__(self, *_args, **_kwargs):
                raise RuntimeError("KNOWLEDGE-CORE02 test safety guard blocked tkinter.Toplevel visible window")

        tkinter.Tk = BlockedTk
        tkinter.Toplevel = BlockedToplevel
        try:
            import _tkinter
            _tkinter.create = _blocked("_tkinter native window")
        except ImportError:
            pass
    except ImportError:
        pass

    # platform.win32_ver() shells out to `ver` on this Python build. Resolve
    # the actual Windows version from Python's native version tuple instead,
    # keeping every reviewed diagnostic test off the system shell.
    if os.name == "nt" and hasattr(sys, "getwindowsversion"):
        import platform
        windows_version = sys.getwindowsversion()

        def native_windows_version():
            release = f"{windows_version.major}.{windows_version.minor}"
            version = f"{windows_version.major}.{windows_version.minor}.{windows_version.build}"
            return release, version, "", ""

        platform.win32_ver = native_windows_version

    import webbrowser
    webbrowser.open = _blocked("web browser launch")
    os.system = _blocked("operating-system shell")
    os.popen = _blocked("operating-system shell pipe")
    if hasattr(os, "startfile"):
        os.startfile = _blocked("file association / program launch")

    # No network access in this test suite.
    import socket
    socket.create_connection = _blocked("network connection")
    original_socket = socket.socket

    class GuardedSocket(original_socket):
        def connect(self, *_args, **_kwargs):
            raise RuntimeError("KNOWLEDGE-CORE02 test safety guard blocked network socket connect")

        def connect_ex(self, *_args, **_kwargs):
            raise RuntimeError("KNOWLEDGE-CORE02 test safety guard blocked network socket connect")

    socket.socket = GuardedSocket

    original_popen = subprocess.Popen

    class GuardedPopen(original_popen):
        def __init__(self, args, *positional, **kwargs):
            if not _safe_child(args, kwargs):
                raise RuntimeError(
                    "KNOWLEDGE-CORE02 test safety guard blocked an unreviewed child process"
                )
            child_kwargs = dict(kwargs)
            child_env = dict(child_kwargs.get("env") or os.environ)
            if isinstance(args, (list, tuple)) and len(args) >= 3 and args[1] == "-c":
                pyside_paths = [
                    item for item in sys.path
                    if (Path(item) / "PySide6").is_dir()
                ]
                if pyside_paths:
                    inherited = str(child_env.get("PYTHONPATH", ""))
                    child_env["PYTHONPATH"] = os.pathsep.join(
                        ([inherited] if inherited else []) + pyside_paths
                    )
            child_kwargs["env"] = child_env
            super().__init__(args, *positional, **child_kwargs)

    subprocess.Popen = GuardedPopen

