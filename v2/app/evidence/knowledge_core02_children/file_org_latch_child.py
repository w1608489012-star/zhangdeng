"""SHA-pinned synthetic child for process-latch reconstruction testing."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import re
import sys


def owned_root(path_text: str, marker_text: str) -> Path:
    root = Path(path_text).absolute()
    test_root = Path(os.environ.get("ZD_FO_TEST_ROOT", "")).absolute()
    evidence_parent = Path(os.environ.get("ZD_FO_EVIDENCE_ROOT", "")).absolute()
    try:
        root.relative_to(test_root)
    except ValueError:
        raise SystemExit(64)
    if (not marker_text or test_root.parent != evidence_parent or not root.is_dir()):
        raise SystemExit(64)
    marker = test_root / ".zd-tg01-owned"
    if (not marker.is_file() or marker.is_symlink()
            or marker.read_text(encoding="ascii") != marker_text
            or marker.read_text(encoding="ascii") != os.environ.get("ZD_FO_TEST_MARKER")):
        raise SystemExit(64)
    current = root
    while True:
        info = current.lstat()
        if current.is_symlink() or getattr(info, "st_file_attributes", 0) & 0x400:
            raise SystemExit(64)
        if current == evidence_parent:
            break
        current = current.parent
    return root


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", required=True)
    parser.add_argument("--marker", required=True)
    parser.add_argument("--profile-id", required=True)
    args = parser.parse_args()
    if not re.fullmatch(r"tg01-[0-9a-f]{32}", args.profile_id):
        return 64
    owned_root(args.root, args.marker)
    app_root = Path(os.environ.get("ZD_PRODUCT_REPO", "")) / "v2" / "app"
    if not app_root.is_dir():
        return 65
    sys.path.insert(0, str(app_root))

    from domain.file_organization_executor import (
        FileOrganizationExecutionError, FileOrganizationExecutor,
    )
    from domain.file_organization_windows import PROCESS_SAFETY_LATCH

    class Permissions:
        def add_change_listener(self, _callback):
            return None

    class Planner:
        permissions = Permissions()

    class Store:
        profile_id = args.profile_id

    PROCESS_SAFETY_LATCH.trip("candidate process latch")
    first = FileOrganizationExecutor(Planner(), object(), Store())
    second = FileOrganizationExecutor(Planner(), object(), Store())
    if not (first.latched and second.latched and not first.enabled and not second.enabled):
        return 66
    try:
        first.execute("tg01-plan", "0" * 64, user_confirmed=True)
    except FileOrganizationExecutionError as exc:
        if "锁定" not in str(exc):
            return 67
    else:
        return 68
    print("isolated-child-latch=locked")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
