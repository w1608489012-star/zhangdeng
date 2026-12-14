"""Fail-closed guard and synthetic fixture helpers for TG01 candidates."""
from __future__ import annotations

import os
from pathlib import Path
import sys
import uuid

import pytest

PRODUCT_REPO = Path(os.environ.get("ZD_PRODUCT_REPO", "")).absolute()
EXPECTED_COMMIT = "bd95b204bd07f3ff225e1f6ab881805b7fc9f3f8"
EXPECTED_TREE = "25fa3bf5b5d0da25950f49086d28e1ea5d0e76ea"
EXPECTED_PARENT = "cc6a42ac2105b95cbec4724f590dc262d2968141"
EXPECTED_APP_TREE = "eb2eeafba489b27647fdec42fa2ce5938899efdd"
EXPECTED_PYTHON = Path(r"D:\codex\skill-core01-validation01-env01\venv\Scripts\python.exe")
APP_ROOT = PRODUCT_REPO / "v2" / "app"
TEST_ROOT = Path(__file__).resolve().parent
CANDIDATE_ROOT = TEST_ROOT.parent if (TEST_ROOT.parent / "support").is_dir() else TEST_ROOT
PACKAGE_ROOT = CANDIDATE_ROOT
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))
if str(CANDIDATE_ROOT) not in sys.path:
    sys.path.insert(0, str(CANDIDATE_ROOT))
if str(CANDIDATE_ROOT / "support") not in sys.path:
    sys.path.insert(0, str(CANDIDATE_ROOT / "support"))


def _inside(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def _assert_no_reparse_chain(path: Path) -> None:
    current = path.absolute()
    volume_root = Path(current.anchor)
    while True:
        info = current.lstat()
        if current.is_symlink() or getattr(info, "st_file_attributes", 0) & 0x400:
            raise RuntimeError(f"reparse path refused: {current}")
        if current == volume_root:
            return
        if current.parent == current:
            raise RuntimeError("temporary root is outside expected ancestry")
        current = current.parent


def validate_runtime_guard() -> Path:
    if sys.executable.casefold() != str(EXPECTED_PYTHON).casefold():
        raise RuntimeError("candidate requires the approved Python/PySide6 validation venv")
    if not PRODUCT_REPO.is_dir():
        raise RuntimeError("product repository path is missing")
    if not APP_ROOT.is_dir():
        raise RuntimeError("product application source path is missing")
    # Git identity is checked by the external runner before pytest starts.
    # Keeping repository inspection out of conftest makes this fixture safe
    # to relocate under v2/app/tests after a separately approved migration.
    if _inside(CANDIDATE_ROOT, PRODUCT_REPO):
        if not _inside(CANDIDATE_ROOT, APP_ROOT):
            raise RuntimeError("in-product candidate fixtures must stay under v2/app")
    elif _inside(PRODUCT_REPO, CANDIDATE_ROOT):
        raise RuntimeError("candidate root cannot contain the product repository")
    root_text = os.environ.get("ZD_FO_TEST_ROOT", "")
    marker_text = os.environ.get("ZD_FO_TEST_MARKER", "")
    evidence_text = os.environ.get("ZD_FO_EVIDENCE_ROOT", "")
    if not root_text or not marker_text or not evidence_text:
        raise RuntimeError("test-owned synthetic root marker is missing")
    root = Path(root_text).absolute()
    evidence_root = Path(evidence_text).absolute()
    helper_text = os.environ.get("ZD_TG01_HELPER_ROOT", "")
    helper_root = Path(helper_text).absolute()
    allowed_helper_roots = {
        os.path.normcase(os.path.abspath(str(CANDIDATE_ROOT / "helpers"))),
        os.path.normcase(os.path.abspath(str(APP_ROOT / "evidence" / "knowledge_core02_children"))),
    }
    if os.path.normcase(os.path.abspath(str(helper_root))) not in allowed_helper_roots:
        raise RuntimeError("test child helper root is not one of the fixed candidate or formal paths")
    if not helper_root.is_dir() or not (helper_root / "file_org_latch_child.py").is_file():
        raise RuntimeError("fixed child helper package is missing")
    if root.parent != evidence_root or not root.is_dir():
        raise RuntimeError("test root must be a unique child of the external candidate evidence run")
    user_root = Path.home().absolute()
    if _inside(evidence_root, PRODUCT_REPO) or _inside(evidence_root, user_root):
        raise RuntimeError("synthetic evidence root must remain outside the product repository and user profile")
    if _inside(root, PRODUCT_REPO) or _inside(root, user_root):
        raise RuntimeError("synthetic test data root intersects product or user data")
    _assert_no_reparse_chain(evidence_root)
    _assert_no_reparse_chain(root)
    marker = root / ".zd-tg01-owned"
    marker_info = marker.lstat() if marker.exists() else None
    if (marker_info is None or marker.is_symlink()
            or getattr(marker_info, "st_file_attributes", 0) & 0x400
            or not marker.is_file() or marker.read_text(encoding="ascii") != marker_text):
        raise RuntimeError("test root ownership marker mismatch")
    return root


def synthetic_case_dir(name: str) -> Path:
    root = validate_runtime_guard()
    path = root / f"{name}-{uuid.uuid4().hex}"
    path.mkdir()
    _assert_no_reparse_chain(path)
    return path


@pytest.fixture(autouse=True)
def _fail_closed_test_environment():
    validate_runtime_guard()


@pytest.fixture
def test_root():
    return synthetic_case_dir("case")


@pytest.fixture
def make_store():
    from domain.file_organization_store import FileOrganizationStore
    stores = []

    def create(case_dir: Path, profile_id: str = "synthetic-profile"):
        profile_dir = case_dir / ("profile-" + uuid.uuid4().hex)
        profile_dir.mkdir()
        store = FileOrganizationStore(profile_dir / FileOrganizationStore.DATABASE_NAME, profile_id)
        stores.append(store)
        return store

    yield create
    for store in stores:
        # Never erase a failed sidecar. Surface checkpoint/close problems as
        # teardown errors so the runner cannot report a clean candidate result.
        store.checkpoint_and_close()


@pytest.fixture
def grant_factory():
    from domain.file_organization_windows import FileIdentity, VerifiedDirectory, _VERIFIED_DIRECTORY_TOKEN

    def factory(label: str, *, volume: str = "0000000000000001", file_id: str | None = None):
        identity = FileIdentity(volume, file_id or uuid.uuid4().hex[:32])
        virtual_path = rf"C:\__ZD_TG01_FIXTURE_ONLY__\{label}-{uuid.uuid4().hex}"
        # Synthetic proof tests database authorization semantics only; never opened by WindowsFileSystem.
        return VerifiedDirectory(virtual_path, identity, "NTFS", _VERIFIED_DIRECTORY_TOKEN)

    return factory


@pytest.fixture
def services(test_root, make_store, grant_factory):
    from domain.file_organization_permissions import FileOrganizationPermissions
    store = make_store(test_root)
    permissions = FileOrganizationPermissions(store)
    permissions.set_skill_enabled(True, user_confirmed=True)
    source = permissions.grant_directory(grant_factory("source"), permissions.SOURCE,
                                          recursive_scope=True, user_confirmed=True)
    destination = permissions.grant_directory(
        grant_factory("destination", volume="0000000000000002"), permissions.DESTINATION,
        recursive_scope=False, user_confirmed=True
    )
    return store, permissions, source, destination


@pytest.fixture
def same_root_services(test_root, make_store, grant_factory):
    """Two independent role grants to one synthetic NTFS identity."""
    from domain.file_organization_permissions import FileOrganizationPermissions
    store = make_store(test_root)
    permissions = FileOrganizationPermissions(store)
    permissions.set_skill_enabled(True, user_confirmed=True)
    proof = grant_factory("same-root")
    source = permissions.grant_directory(
        proof, permissions.SOURCE, recursive_scope=True, user_confirmed=True
    )
    destination = permissions.grant_directory(
        proof, permissions.DESTINATION, recursive_scope=True, user_confirmed=True
    )
    return store, permissions, source, destination


@pytest.fixture
def recovery_services(test_root, make_store, grant_factory):
    """Two independent synthetic roots with recursive scopes for observer contracts."""
    from domain.file_organization_permissions import FileOrganizationPermissions
    store = make_store(test_root)
    permissions = FileOrganizationPermissions(store)
    permissions.set_skill_enabled(True, user_confirmed=True)
    source = permissions.grant_directory(
        grant_factory("recovery-source"), permissions.SOURCE,
        recursive_scope=True, user_confirmed=True,
    )
    destination = permissions.grant_directory(
        grant_factory("recovery-destination", volume="0000000000000002"),
        permissions.DESTINATION, recursive_scope=True, user_confirmed=True,
    )
    return store, permissions, source, destination


@pytest.fixture
def planner_factory():
    from domain.file_organization_plan import FileOrganizationPlanner

    def factory(store, permissions):
        # Constructor-only dependency. These tests never call a filesystem API.
        return FileOrganizationPlanner(store, permissions, object())

    return factory


def seed_plan(store, source, destination, state: str):
    """Insert one valid synthetic plan row; no filesystem object is opened."""
    from datetime import datetime, timedelta, timezone
    import hashlib
    states = {"planned", "reviewed", "ready", "running", "cancel_requested", "succeeded",
              "partial", "failed", "cancelled", "invalidated", "unknown", "needs_manual"}
    if state not in states:
        raise ValueError("test fixture state is not a legal V2.1 state")
    now = datetime.now(timezone.utc)
    stamp = now.isoformat(timespec="milliseconds").replace("+00:00", "Z")
    expires = (now + timedelta(seconds=300)).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    plan_id = "tg01-" + uuid.uuid4().hex
    digest = hashlib.sha256(plan_id.encode("ascii")).hexdigest()
    skill_revision = int(store.query(
        "SELECT revision FROM organize_skill_state WHERE skill_id='file.organize'")[0][0])
    with store.transaction() as connection:
        connection.execute(
            "INSERT INTO organize_plans(plan_id,profile_id,state,schema_version,plan_digest_sha256,"
            "source_directory_id,destination_directory_id,source_grant_id,destination_grant_id,"
            "source_grant_revision,destination_grant_revision,source_recursive_scope,"
            "destination_recursive_scope,skill_revision,rule_version,created_at_utc,expires_at_utc) "
            "VALUES(?,?,?,1,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (plan_id, store.profile_id, state, digest, source.directory_id, destination.directory_id,
             source.grant_id, destination.grant_id, source.revision, destination.revision,
             int(source.recursive_scope), int(destination.recursive_scope), skill_revision,
             "extension-folder-v1", stamp, expires),
        )
    return plan_id


@pytest.fixture
def seed_plan_factory():
    return seed_plan


@pytest.fixture
def seed_item_factory():
    def seed(store, plan_id: str, source, destination, *, state: str = "unknown"):
        from datetime import datetime, timezone
        import json
        item_id = "tg01-item-" + uuid.uuid4().hex
        stamp = datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
        source_file_id = uuid.uuid4().hex
        with store.transaction() as connection:
            connection.execute(
                "INSERT INTO organize_plan_items(item_id,plan_id,ordinal,operation_mode,state,phase,"
                "source_relative_parts_json,target_relative_parts_json,source_root_volume_hex,"
                "source_root_file_id_hex,source_parent_volume_hex,source_parent_file_id_hex,"
                "source_file_volume_hex,source_file_id_hex,source_size_bytes,source_modified_ns,"
                "destination_root_volume_hex,destination_root_file_id_hex,updated_at_utc) "
                "VALUES(?,?,0,'same_volume_move',?,'preflight',?,?,?,?,?,?,?,?,0,0,?,?,?)",
                (item_id, plan_id, state, json.dumps(["source.txt"]),
                 json.dumps(["Sorted", "source.txt"]), source.volume_serial_hex,
                 source.file_id_hex, source.volume_serial_hex, source.file_id_hex,
                 source.volume_serial_hex, source_file_id, destination.volume_serial_hex,
                 destination.file_id_hex, stamp),
            )
        return item_id
    return seed
