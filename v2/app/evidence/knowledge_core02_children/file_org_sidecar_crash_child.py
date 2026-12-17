"""SHA-pinned child that exits inside the real executor._claim transaction."""
from __future__ import annotations

import argparse
import ntpath
import os
from pathlib import Path
import re
import sqlite3
import sys

EXIT_AT_CLAIM_UPDATE = 79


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
    parser.add_argument("--plan-id", required=True)
    parser.add_argument("--scenario", choices=("claim_precommit", "preserve_unknown"), required=True)
    parser.add_argument("--ticket-hash")
    args = parser.parse_args()
    root = owned_root(args.root, args.marker)
    if not re.fullmatch(r"tg01-[0-9a-f]{32}", args.profile_id):
        return 64
    if args.plan_id.startswith("tg01-"):
        suffix = args.plan_id[5:]
        if len(suffix) != 32 or any(ch not in "0123456789abcdef" for ch in suffix):
            return 64
    else:
        try:
            if str(__import__("uuid").UUID(args.plan_id)) != args.plan_id:
                return 64
        except ValueError:
            return 64
    if args.scenario == "claim_precommit" and (
            not args.ticket_hash or len(args.ticket_hash) != 64
            or any(ch not in "0123456789abcdef" for ch in args.ticket_hash)):
        return 64
    if args.scenario == "preserve_unknown" and args.ticket_hash is not None:
        return 64
    case_dir = root / (
        "profile-fr01-claim" if args.scenario == "claim_precommit"
        else "profile-fr08-unknown"
    )
    sidecar = case_dir / args.profile_id / "file_organize_v1.sqlite3"
    if not case_dir.is_dir() or not sidecar.is_file() or sidecar.is_symlink():
        return 65
    app_root = Path(os.environ.get("ZD_PRODUCT_REPO", "")) / "v2" / "app"
    if not app_root.is_dir():
        return 65
    sys.path.insert(0, str(app_root))

    from domain.file_organization_executor import FileOrganizationExecutor
    from domain.file_organization_permissions import FileOrganizationPermissions
    from domain.file_organization_plan import FileOrganizationPlanner
    from domain.file_organization_store import FileOrganizationStore
    from domain.file_organization_windows import (
        FileIdentity, VerifiedDirectory, WindowsFileSystem, _VERIFIED_DIRECTORY_TOKEN,
    )

    class NoNativeFilesystem:
        @staticmethod
        def _check_component(value):
            return WindowsFileSystem._check_component(value)

        def __getattr__(self, name):
            raise AssertionError(f"unexpected native method in SQLite crash child: {name}")

    store = FileOrganizationStore(sidecar, args.profile_id)
    permissions = FileOrganizationPermissions(store)
    plan = store.query(
        "SELECT source_directory_id,destination_directory_id FROM organize_plans "
        "WHERE plan_id=? AND profile_id=?", (args.plan_id, args.profile_id),
    )
    if len(plan) != 1:
        return 70
    verified_roots = {}
    for directory_id in (plan[0]["source_directory_id"], plan[0]["destination_directory_id"]):
        rows = store.query(
            "SELECT canonical_path,volume_serial_hex,file_id_hex FROM organize_directories "
            "WHERE directory_id=? AND profile_id=?", (directory_id, args.profile_id),
        )
        if len(rows) != 1:
            return 70
        row = rows[0]
        path = str(row["canonical_path"])
        verified_roots[ntpath.normcase(ntpath.normpath(path))] = (
            path, FileIdentity(str(row["volume_serial_hex"]), str(row["file_id_hex"])),
        )

    class SyntheticValidationFilesystem(NoNativeFilesystem):
        """Only attests the two synthetic directory snapshots; performs no I/O."""

        def verify_directory(self, path, expected=None):
            key = ntpath.normcase(ntpath.normpath(str(path)))
            matched = verified_roots.get(key)
            if matched is None:
                raise AssertionError("unexpected root outside synthetic claim fixture")
            canonical, identity = matched
            if expected is not None and expected != identity:
                raise AssertionError("synthetic directory identity mismatch")
            return VerifiedDirectory(canonical, identity, "synthetic-claim-only",
                                     _VERIFIED_DIRECTORY_TOKEN)

    synthetic_fs = SyntheticValidationFilesystem()
    planner = FileOrganizationPlanner(store, permissions, synthetic_fs)
    # FR-01 observes only the real _claim transaction boundary. Controlled
    # validation is enabled for this isolated synthetic profile with exactly
    # the two persisted grant roots above; the filesystem adapter rejects all
    # native operations.
    if args.scenario == "claim_precommit":
        executor = FileOrganizationExecutor(
            planner, synthetic_fs, store, execution_enabled=True,
            controlled_validation=True, isolated_profile_id=args.profile_id,
            allowed_roots=[row[0] for row in verified_roots.values()],
        )
    else:
        executor = FileOrganizationExecutor(planner, synthetic_fs, store)
    boundary_marker = root / ".tg01-fr01-claim-boundary-hit"

    if args.scenario == "preserve_unknown":
        connection = store._connect_raw()
        try:
            row = connection.execute(
                "SELECT state FROM organize_plans WHERE plan_id=? AND profile_id=?",
                (args.plan_id, args.profile_id),
            ).fetchone()
            if row is None or str(row["state"]) != "unknown":
                return 70
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                "UPDATE organize_plans SET state='succeeded' WHERE plan_id=? AND profile_id=?",
                (args.plan_id, args.profile_id),
            )
            marker = root / ".tg01-fr08-unknown-boundary-hit"
            with marker.open("x", encoding="ascii", newline="") as stream:
                stream.write("synthetic SQL update made before os._exit; not a product recovery action")
                stream.flush()
                os.fsync(stream.fileno())
            os._exit(EXIT_AT_CLAIM_UPDATE)
        finally:
            connection.close()

    class SyntheticClaimSearchGuard:
        """Test-only process-local guard; FR-01 isolates the SQLite claim boundary."""
        @staticmethod
        def check():
            return None

    # A crash child is a new process, so the parent's in-memory search guard is
    # intentionally unavailable. Seed only a bounded synthetic guard for this
    # exact transaction-boundary scenario; permission and plan checks stay real.
    planner._session_sources[args.plan_id] = (SyntheticClaimSearchGuard(), 1)

    def authorizer(action, arg1, arg2, _database, _source):
        if (action == sqlite3.SQLITE_UPDATE and arg1 == "organize_plans"
                and arg2 == "state"):
            with boundary_marker.open("x", encoding="ascii", newline="") as stream:
                stream.write("executor._claim UPDATE reached before transaction commit")
                stream.flush()
                os.fsync(stream.fileno())
            os._exit(EXIT_AT_CLAIM_UPDATE)
        return sqlite3.SQLITE_OK

    original_connect = store._connect_raw

    def connect_with_boundary_hook():
        connection = original_connect()
        connection.set_authorizer(authorizer)
        return connection

    store._connect_raw = connect_with_boundary_hook
    executor._claim(args.plan_id, args.ticket_hash)
    return 69


if __name__ == "__main__":
    raise SystemExit(main())
