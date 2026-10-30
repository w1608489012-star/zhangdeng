"""Fail-closed launcher guard for the Windows model-list candidate build.

This is the candidate-only PyInstaller entrypoint. It validates the launcher
contract before importing the production Tk application or opening any data.
"""
from __future__ import annotations

import os
import stat
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

LAUNCH_MODE_ENV = "ZHANGDENG_CANDIDATE_MODE"
PACKAGE_ROOT_ENV = "ZHANGDENG_CANDIDATE_PACKAGE_ROOT"
ORIGINAL_LOCALAPPDATA_ENV = "ZHANGDENG_CANDIDATE_ORIGINAL_LOCALAPPDATA"
LAUNCH_MODE_VALUE = "AI-REAL-LOOP01-WIN-CANDIDATE01"
EXIT_ISOLATION_REJECTED = 78


class CandidateIsolationError(ValueError):
    """The candidate was not started with its required isolated paths."""


@dataclass(frozen=True)
class CandidatePaths:
    package_root: Path
    candidate_data_root: Path
    local_app_data: Path
    roaming_app_data: Path
    temporary_directory: Path
    app_data_directory: Path


def _has_reparse_component(path: str | Path) -> bool:
    """Detect symlinks and Windows junctions without following them first."""
    cursor = Path(os.path.abspath(os.fspath(path)))
    reparse_flag = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
    while True:
        try:
            info = os.lstat(cursor)
        except FileNotFoundError:
            info = None
        if info is not None:
            if stat.S_ISLNK(info.st_mode):
                return True
            if getattr(info, "st_file_attributes", 0) & reparse_flag:
                return True
        if cursor.parent == cursor:
            break
        cursor = cursor.parent
    return False
def _resolved(path: str | Path, *, strict: bool) -> Path:
    try:
        return Path(path).resolve(strict=strict)
    except (OSError, RuntimeError, ValueError) as exc:
        raise CandidateIsolationError("candidate path cannot be resolved") from exc


def _same_path(left: Path, right: Path) -> bool:
    return os.path.normcase(str(left)) == os.path.normcase(str(right))


def _contains(parent: Path, child: Path) -> bool:
    try:
        common = Path(os.path.commonpath((str(parent), str(child))))
    except ValueError:
        return False
    return _same_path(common, parent)


def _overlaps(left: Path, right: Path) -> bool:
    return _contains(left, right) or _contains(right, left)


def validate_candidate_environment(
    executable: str | Path,
    environ: Mapping[str, str],
) -> CandidatePaths:
    """Validate the process-local bootstrap and all persistent app data paths."""
    # Reject a direct EXE launch before resolving or probing any user data path.
    if environ.get(LAUNCH_MODE_ENV) != LAUNCH_MODE_VALUE:
        raise CandidateIsolationError("candidate launcher environment is missing")
    declared_root = environ.get(PACKAGE_ROOT_ENV)
    original_local = environ.get(ORIGINAL_LOCALAPPDATA_ENV)
    if not declared_root or not original_local:
        raise CandidateIsolationError("candidate path declarations are missing")

    exe_path = Path(os.path.abspath(os.fspath(executable)))
    if exe_path.name.casefold() != "superbrain.exe":
        raise CandidateIsolationError("candidate executable identity is invalid")
    package_lexical = exe_path.parent.parent
    declared_root_lexical = Path(os.path.abspath(declared_root))
    if _has_reparse_component(package_lexical) or not package_lexical.is_dir():
        raise CandidateIsolationError("candidate package path is missing or redirected")
    if _has_reparse_component(declared_root_lexical):
        raise CandidateIsolationError("declared candidate package path is redirected")
    package_root = _resolved(package_lexical, strict=True)
    declared_package_root = _resolved(declared_root_lexical, strict=True)
    if not _same_path(package_root, declared_package_root):
        raise CandidateIsolationError("candidate package root does not match the executable")

    candidate_data_lexical = package_root / "candidate-data"
    local_lexical = candidate_data_lexical / "Local"
    roaming_lexical = candidate_data_lexical / "Roaming"
    temp_lexical = candidate_data_lexical / "Temp"
    for path in (candidate_data_lexical, local_lexical, roaming_lexical, temp_lexical):
        if _has_reparse_component(path) or not path.is_dir():
            raise CandidateIsolationError("candidate data path is missing or redirected")

    candidate_data_root = _resolved(candidate_data_lexical, strict=True)
    local_app_data = _resolved(local_lexical, strict=True)
    roaming_app_data = _resolved(roaming_lexical, strict=True)
    temporary_directory = _resolved(temp_lexical, strict=True)
    expected_environment = {
        "LOCALAPPDATA": local_app_data,
        "APPDATA": roaming_app_data,
        "TEMP": temporary_directory,
        "TMP": temporary_directory,
    }
    for name, expected in expected_environment.items():
        actual = environ.get(name)
        if not actual:
            raise CandidateIsolationError(f"candidate {name} is not package-local")
        actual_lexical = Path(os.path.abspath(actual))
        if _has_reparse_component(actual_lexical):
            raise CandidateIsolationError(f"candidate {name} path is redirected")
        if not _same_path(_resolved(actual_lexical, strict=True), expected):
            raise CandidateIsolationError(f"candidate {name} is not package-local")

    original_data = _resolved(Path(original_local) / "SuperBrain", strict=False)
    app_data_directory = _resolved(local_app_data / "SuperBrain", strict=False)
    if _overlaps(original_data, app_data_directory):
        raise CandidateIsolationError("candidate data overlaps the existing SuperBrain data directory")
    if not _contains(package_root, candidate_data_root):
        raise CandidateIsolationError("candidate data is outside the package directory")

    return CandidatePaths(
        package_root=package_root,
        candidate_data_root=candidate_data_root,
        local_app_data=local_app_data,
        roaming_app_data=roaming_app_data,
        temporary_directory=temporary_directory,
        app_data_directory=app_data_directory,
    )


def _reject_launch(message: str) -> None:
    output = getattr(sys, "stderr", None)
    if output is not None:
        try:
            output.write(message + "\n")
        except Exception:
            pass
    elif os.name == "nt" and os.environ.get("GITHUB_ACTIONS") != "true":
        # PyInstaller windowed builds have no console; explain a direct launch
        # refusal without opening the application or touching its data.
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(
                None, message, "掌灯候审版启动受阻", 0x10,
            )
        except Exception:
            pass
    raise SystemExit(EXIT_ISOLATION_REJECTED)


def main() -> None:
    if os.name != "nt" or not getattr(sys, "frozen", False):
        _reject_launch("候审程序只能由 Windows 候审启动器启动；应用和数据尚未加载。")
    try:
        validate_candidate_environment(Path(sys.executable), os.environ)
    except (CandidateIsolationError, OSError, ValueError, RuntimeError):
        _reject_launch("候审启动隔离检查失败；应用和数据尚未加载。请使用包内 Run-Candidate.ps1。")

    # This import can initialize configuration and SQLite, so it must stay below
    # the complete candidate isolation check.
    from super_brain.app import main as application_main

    application_main()


if __name__ == "__main__":
    main()
