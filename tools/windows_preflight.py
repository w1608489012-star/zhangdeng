"""Read-only preflight for the SB-008B-G6A Windows preparation package.

The report deliberately omits absolute paths, filenames under user data,
database contents, credentials, and application logs. No directory or file is
created, opened for writing, or enumerated under the user's app-data folder.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any

MINIMUM_PYTHON = (3, 10)
REQUIRED_PROJECT_FILES = (
    "run_super_brain.py",
    "build_windows.ps1",
    "requirements-build.txt",
    "pyproject.toml",
    "src/super_brain/__main__.py",
    "src/super_brain/app.py",
)


def python_version_supported(version: tuple[int, ...]) -> bool:
    return tuple(version[:2]) >= MINIMUM_PYTHON


def directory_access_hint(path: Path) -> dict[str, Any]:
    """Return existence and an advisory write bit without probing by writing."""
    path = Path(path)
    try:
        exists = path.exists()
        is_directory = path.is_dir() if exists else None
        candidate = path if exists else path.parent
        parent_exists = candidate.exists()
        writable_hint = os.access(candidate, os.W_OK) if parent_exists else None
    except OSError:
        return {
            "state": "unknown",
            "write_access_hint": "unknown",
        }
    if exists and not is_directory:
        state = "not_a_directory"
    elif exists:
        state = "existing_directory"
    elif parent_exists:
        state = "not_created"
    else:
        state = "parent_missing"
    return {
        "state": state,
        "write_access_hint": (
            "os_access_writable_hint" if writable_hint is True else
            "os_access_not_writable_hint" if writable_hint is False else "unknown"
        ),
    }


def _admin_state() -> bool | None:
    if sys.platform != "win32":
        return None
    try:
        import ctypes
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except (AttributeError, OSError):
        return None


def _probe_tk() -> tuple[bool, str]:
    if sys.platform != "win32":
        return False, "not_windows"
    root = None
    try:
        import tkinter
        root = tkinter.Tk()
        root.withdraw()
        root.update_idletasks()
        return True, f"Tk {tkinter.TkVersion} window created and closed"
    except Exception as exc:
        return False, type(exc).__name__
    finally:
        if root is not None:
            try:
                root.destroy()
            except Exception:
                pass


def build_report(
    project_root: Path,
    *,
    system: str | None = None,
    windows_version: str | None = None,
    machine: str | None = None,
    python_version: tuple[int, ...] | None = None,
    is_admin: bool | None = None,
    tk_probe: tuple[bool, str] | None = None,
    python_launcher_available: bool | None = None,
    data_dir: Path | None = None,
) -> dict[str, Any]:
    """Collect redacted, read-only checks; injectable values support tests."""
    root = Path(project_root)
    current_system = system or platform.system()
    current_python = python_version or sys.version_info[:3]
    current_machine = machine or platform.machine()
    current_admin = _admin_state() if is_admin is None else is_admin
    current_tk = _probe_tk() if tk_probe is None else tk_probe
    launcher_available = (
        shutil.which("py") is not None if python_launcher_available is None
        and current_system == "Windows" else python_launcher_available
    )

    if data_dir is None:
        sys.path.insert(0, str(root / "src"))
        previous_bytecode = sys.dont_write_bytecode
        sys.dont_write_bytecode = True
        try:
            from super_brain.config import default_data_dir
            current_data_dir = default_data_dir()
        finally:
            sys.dont_write_bytecode = previous_bytecode
    else:
        current_data_dir = Path(data_dir)

    files = {
        relative: (root / relative).is_file()
        for relative in REQUIRED_PROJECT_FILES
    }
    source_complete = all(files.values())
    python_ok = python_version_supported(tuple(current_python))
    if current_system != "Windows":
        result = "BLOCKED_PLATFORM"
    elif current_admin is True:
        result = "BLOCKED_ELEVATED_SESSION"
    elif current_admin is None:
        result = "UNKNOWN_PRIVILEGE"
    elif launcher_available is False:
        result = "BLOCKED_PYTHON_LAUNCHER"
    elif not python_ok:
        result = "BLOCKED_PYTHON_VERSION"
    elif not current_tk[0]:
        result = "BLOCKED_TK"
    elif not source_complete:
        result = "BLOCKED_SOURCE_FILES"
    else:
        result = "READY_FOR_MANUAL_CHECKS"

    if current_system == "Windows" and windows_version is None:
        win_release = platform.win32_ver()[0]
    else:
        win_release = windows_version
    return {
        "tool": "SB-008B-G6A Windows preflight",
        "result": result,
        "checks": {
            "platform": {
                "system": current_system,
                "windows_release": win_release or "not_available",
                "windows_build": platform.version() if current_system == "Windows" else "not_available",
                "machine": current_machine or "unknown",
                "python_process_bits": 64 if sys.maxsize > 2**32 else 32,
            },
            "python": {
                "version": ".".join(str(part) for part in current_python[:3]),
                "minimum_version": "3.10",
                "supported": python_ok,
                "launcher_py_found": launcher_available,
            },
            "standard_user": {
                "admin_token_enabled": current_admin,
                "status": "elevated" if current_admin is True else (
                    "not_elevated_token; verify_account_type_manually" if current_admin is False else "unknown"
                ),
                "account_membership_verified": False,
            },
            "tk": {
                "available": bool(current_tk[0]),
                "detail_category": current_tk[1],
            },
            "source_entry_files": files,
            "app_data": {
                "directory_state": directory_access_hint(current_data_dir),
                "absolute_path_emitted": False,
                "database_opened": False,
                "directory_contents_enumerated": False,
                "write_probe_performed": False,
            },
            "artifact_review": {
                "source_signature": "not_applicable_to_python_source",
                "windows_executable_built": False,
                "antivirus_status": "not_queried",
            },
        },
        "next_step": (
            "确认 Windows 账户类型为标准用户后再人工核对；此结果不是 Windows 或目标电脑验收。"
            if result == "READY_FOR_MANUAL_CHECKS" else
            "处理阻断项或换到 Windows 标准用户会话后再核对。"
        ),
    }


def self_test() -> None:
    root = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(prefix="sb-g6a-preflight-") as scratch:
        private_path = Path(scratch) / "PRIVATE_USER_PATH" / "SuperBrain"
        report = build_report(
            root,
            system="Linux",
            windows_version=None,
            machine="x86_64",
            python_version=(3, 12, 0),
            is_admin=False,
            tk_probe=(False, "test_substitute"),
            data_dir=private_path,
        )
        rendered = json.dumps(report, ensure_ascii=False)
        assert report["result"] == "BLOCKED_PLATFORM"
        assert report["checks"]["source_entry_files"].values()
        assert all(report["checks"]["source_entry_files"].values())
        assert report["checks"]["app_data"]["database_opened"] is False
        assert report["checks"]["app_data"]["write_probe_performed"] is False
        assert str(private_path) not in rendered
        assert "PRIVATE_USER_PATH" not in rendered
        assert not private_path.exists()
        assert python_version_supported((3, 10, 0))
        assert not python_version_supported((3, 9, 9))


def main() -> int:
    parser = argparse.ArgumentParser(description="只读检查 Windows 上机前置条件；不会创建或读取用户数据文件。")
    parser.add_argument("--self-test", action="store_true", help="运行不接触正式数据的本地自检。")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        print("G6A preflight self-test: PASS; no user data, database, or network touched.")
        return 0
    previous_bytecode = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        root = Path(__file__).resolve().parents[1]
        report = build_report(root)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        if report["result"].startswith("BLOCKED"):
            return 2
        if report["result"].startswith("UNKNOWN"):
            return 3
        return 0
    finally:
        sys.dont_write_bytecode = previous_bytecode


if __name__ == "__main__":
    raise SystemExit(main())
