"""Create a fully contract-valid plan using synthetic metadata only."""
from __future__ import annotations

from types import SimpleNamespace
import threading
import time
import uuid

from domain.file_organization_permissions import FileOrganizationPermissions
from domain.file_organization_plan import FileOrganizationPlanner
from domain.file_organization_windows import FileIdentity, WindowsFileSystem


def _stat_identity(identity: FileIdentity):
    return SimpleNamespace(
        device=int(identity.volume_serial_hex, 16),
        inode=int.from_bytes(bytes.fromhex(identity.file_id_hex), "little"),
    )


class _PlanDirectory:
    def __init__(self, identity: FileIdentity):
        self.verified = SimpleNamespace(identity=identity)
        self.handle = SimpleNamespace(value=id(self))

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return None


class _PlanFile:
    def __init__(self, identity: FileIdentity, size: int, modified_ns: int):
        self.identity = identity
        self.size = size
        self.modified_ns = modified_ns

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return None


class _PlanFilesystem:
    """Supplies identities and file metadata; never calls native file APIs."""

    def __init__(self, source: FileIdentity, destination: FileIdentity):
        self.source = source
        self.destination = destination

    @staticmethod
    def _check_component(value):
        return WindowsFileSystem._check_component(value)

    def open_directory(self, _path, expected, **_kwargs):
        identity = FileIdentity(expected.volume_serial_hex, expected.file_id_hex)
        return _PlanDirectory(identity)

    @staticmethod
    def enumerate_directory(_directory):
        return ()

    @staticmethod
    def directory_case_sensitive(_handle):
        return False

    @staticmethod
    def open_file(_parent, _name, expected, _access):
        return _PlanFile(FileIdentity(expected.volume_serial_hex, expected.file_id_hex),
                         37, 123456789)

    @staticmethod
    def file_facts(handle):
        return {"size": handle.size, "modified_ns": handle.modified_ns}

    @staticmethod
    def volume_free_bytes(_directory):
        return 1 << 40


class _SearchSnapshot:
    def __init__(self, root: str, root_identity: FileIdentity):
        self._generation = 1
        self.organization_plan_state = "ready"
        self.organization_plan = ({"item_id": "tg01-search-item", "included": True,
                                   "state": "ready"},)
        self._organization_plan_expires_at = time.monotonic() + 300
        self._organization_plan_future = None
        parent = _stat_identity(root_identity)
        file_identity = FileIdentity(root_identity.volume_serial_hex, uuid.uuid4().hex)
        file_stat = _stat_identity(file_identity)
        file_stat.size = 37
        file_stat.modified_ns = 123456789
        self._organization_plan_context = {
            "root": root,
            "root_identity": parent,
            "generation": self._generation,
            "items": ({"item_id": "tg01-search-item", "source_parts": ("source.txt",),
                       "expected_file": file_stat, "expected_parent": parent},),
        }

    @staticmethod
    def _organization_plan_authorization_is_current(_context):
        return True

    def organization_execution_guard(self, context):
        """Thread-safe synthetic guard for executor concurrency boundary tests."""
        return _SyntheticThreadSafeSearchGuard(self, context)


class _SyntheticThreadSafeSearchGuard:
    def __init__(self, adapter, context):
        self.adapter = adapter
        self.context = context
        self._operation_lock = threading.RLock()

    def operation_lock(self):
        return self._operation_lock

    def check(self):
        if not self.adapter._organization_plan_authorization_is_current(self.context):
            from domain.organization_search_guard import SearchSessionChanged
            raise SearchSessionChanged("合成搜索授权已变化；请重新规划。")


def prepare_ready_plan(store, permissions: FileOrganizationPermissions,
                       source, destination) -> tuple[str, str, FileOrganizationPlanner]:
    """Use only actual planner/review/ticket methods over synthetic metadata."""
    source_path = store.query(
        "SELECT canonical_path FROM organize_directories WHERE directory_id=?",
        (source.directory_id,),
    )[0][0]
    fs = _PlanFilesystem(
        FileIdentity(source.volume_serial_hex, source.file_id_hex),
        FileIdentity(destination.volume_serial_hex, destination.file_id_hex),
    )
    planner = FileOrganizationPlanner(store, permissions, fs)
    search = _SearchSnapshot(source_path,
                             FileIdentity(source.volume_serial_hex, source.file_id_hex))
    prepared = planner.prepare_from_search(search, source.grant_id, destination.grant_id)
    planner.review_plan(prepared.plan_id, user_confirmed=True)
    ticket = planner.prepare_final_ticket(prepared.plan_id, user_confirmed=True)
    import hashlib
    token_hash = hashlib.sha256(bytes.fromhex(ticket)).hexdigest()
    return prepared.plan_id, token_hash, planner
