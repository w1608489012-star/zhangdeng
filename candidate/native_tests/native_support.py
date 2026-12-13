"""Strict helpers for the unapproved, run-owned NTFS candidate suite."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
import os
import time
import uuid

from domain.file_organization_executor import FileOrganizationExecutor
from domain.file_organization_permissions import FileOrganizationPermissions
from domain.file_organization_plan import FileOrganizationPlanner
from domain.file_organization_store import FileOrganizationStore
from domain.file_organization_windows import WindowsFileSystem


def native_identity_stat(identity, *, size: int = 0, modified_ns: int = 0):
    """Losslessly adapt an observed V2 FileIdentity to the V1 search-fact shape."""
    return SimpleNamespace(
        device=int(identity.volume_serial_hex, 16),
        inode=int.from_bytes(bytes.fromhex(identity.file_id_hex), "little", signed=False),
        size=size,
        modified_ns=modified_ns,
    )


class AcceptedSyntheticSearch:
    """Fixture-only accepted search snapshot; facts come from real native handles."""
    def __init__(self, root: str, root_identity, entries: list[dict[str, object]]):
        self._generation = 1
        self.organization_plan_state = "ready"
        self.organization_plan = tuple(
            {"item_id": row["item_id"], "included": True, "state": "ready"}
            for row in entries
        )
        self._organization_plan_expires_at = time.monotonic() + 240
        self._organization_plan_future = None
        self._organization_plan_context = {
            "root": root,
            "root_identity": native_identity_stat(root_identity),
            "generation": self._generation,
            "items": tuple(entries),
        }

    @staticmethod
    def _organization_plan_authorization_is_current(_context):
        return True


@dataclass
class NativePlan:
    fs: WindowsFileSystem
    store: FileOrganizationStore
    permissions: FileOrganizationPermissions
    planner: FileOrganizationPlanner
    executor: FileOrganizationExecutor
    plan_id: str
    ticket: str
    source_directory: Path
    destination_directory: Path
    source_grant_id: str
    destination_grant_id: str

    def close(self) -> None:
        self.store.checkpoint_and_close()


def build_native_plan(case_dir: Path, source_directory: Path, destination_directory: Path,
                      *, profile_id: str | None = None) -> NativePlan:
    """Build a real product plan from real NTFS metadata inside caller-owned roots."""
    case_dir = case_dir.absolute()
    source_directory = source_directory.absolute()
    destination_directory = destination_directory.absolute()
    for candidate in (case_dir, source_directory, destination_directory):
        if not candidate.is_dir() or candidate.is_symlink():
            raise AssertionError(f"native plan directory is not a regular owned directory: {candidate}")
    profile_id = profile_id or "tg01-" + uuid.uuid4().hex
    if not profile_id.startswith("tg01-") or any(ch not in "0123456789abcdef-" for ch in profile_id[5:]):
        raise AssertionError("profile ID is not a fixed synthetic TG01 identifier")
    profile_directory = case_dir / ("profile-" + uuid.uuid4().hex)
    profile_directory.mkdir()
    store = FileOrganizationStore(profile_directory / FileOrganizationStore.DATABASE_NAME, profile_id)
    try:
        fs = WindowsFileSystem()
        permissions = FileOrganizationPermissions(store)
        permissions.set_skill_enabled(True, user_confirmed=True)
        source_verified = fs.verify_directory(str(source_directory))
        destination_verified = fs.verify_directory(str(destination_directory))
        source_grant = permissions.grant_directory(
            source_verified, permissions.SOURCE, recursive_scope=True, user_confirmed=True
        )
        destination_grant = permissions.grant_directory(
            destination_verified, permissions.DESTINATION,
            recursive_scope=True, user_confirmed=True,
        )

        entries: list[dict[str, object]] = []
        with fs.open_directory(str(source_directory), source_verified.identity) as source_root:
            for ordinal, entry in enumerate(fs.enumerate_directory(source_root)):
                if entry.is_directory or entry.attributes & 0x400:
                    continue
                with fs.open_file(source_root, entry.name, entry.identity, 0x80) as source_file:
                    facts = fs.file_facts(source_file)
                entries.append({
                    "item_id": f"tg01-native-{ordinal}-{uuid.uuid4().hex}",
                    "source_parts": (entry.name,),
                    "expected_file": native_identity_stat(
                        entry.identity, size=facts["size"], modified_ns=facts["modified_ns"]
                    ),
                    "expected_parent": native_identity_stat(source_root.verified.identity),
                })
        if not entries:
            raise AssertionError("native synthetic source has no ordinary file entries")

        search = AcceptedSyntheticSearch(
            source_verified.canonical_path, source_verified.identity, entries
        )
        planner = FileOrganizationPlanner(store, permissions, fs)
        prepared = planner.prepare_from_search(search, source_grant.grant_id, destination_grant.grant_id)
        planner.review_plan(prepared.plan_id, user_confirmed=True)
        ticket = planner.prepare_final_ticket(prepared.plan_id, user_confirmed=True)
        executor = FileOrganizationExecutor(
            planner, fs, store, execution_enabled=True, controlled_validation=True,
            isolated_profile_id=profile_id,
            allowed_roots=[source_verified.canonical_path, destination_verified.canonical_path],
        )
        return NativePlan(
            fs, store, permissions, planner, executor, prepared.plan_id, ticket,
            source_directory, destination_directory, source_grant.grant_id,
            destination_grant.grant_id,
        )
    except BaseException:
        # The profile belongs exclusively to this fresh native test case. Preserve
        # it even on setup failure; only release a store whose ownership is known.
        try:
            store.checkpoint_and_close()
        except BaseException:
            pass
        raise


def read_plan_and_items(native: NativePlan):
    plan, items = native.planner._load_plan(native.plan_id)
    return dict(plan), tuple(dict(item) for item in items)


def target_path(native: NativePlan, item: dict[str, object]) -> Path:
    import json
    parts = json.loads(str(item["target_relative_parts_json"]))
    if not isinstance(parts, list) or len(parts) != 2 or any(type(part) is not str for part in parts):
        raise AssertionError("product plan target is not two validated relative components")
    return native.destination_directory.joinpath(*parts)
