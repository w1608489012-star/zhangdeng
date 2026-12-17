"""Explicitly gated NTFS candidate tests; never collected by the portable runner.

Every mutating operation is confined to a run-owned synthetic root. A failed
case is preserved for review; the suite has no cleanup/rollback fixture.
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import json
import sqlite3
import subprocess
import sys
import threading
import uuid

import pytest

from domain.file_organization_windows import (
    FileOrganizationWindowsError,
    WindowsFileSystem,
)
NATIVE_TEST_ROOT = Path(__file__).resolve().parent
if str(NATIVE_TEST_ROOT) not in sys.path:
    sys.path.insert(0, str(NATIVE_TEST_ROOT))
from native_support import (
    build_native_plan,
    read_plan_and_items,
    target_path,
)


def _assert_owned_root(raw: str, marker_text: str, *, evidence_root: Path | None = None) -> Path:
    if os.name != "nt" or os.environ.get("ZD_FO_NATIVE_ENABLE") != "1":
        pytest.skip("native gate was not explicitly enabled")
    root = Path(raw).absolute()
    marker = root / ".zd-tg01-native-owned"
    if not root.is_dir() or marker.is_symlink() or not marker.is_file():
        pytest.fail("native synthetic root or ownership marker is missing")
    if marker.read_text(encoding="ascii") != marker_text:
        pytest.fail("native synthetic root marker does not match this run")
    if evidence_root is not None and root.parent != evidence_root:
        pytest.fail("primary native root escaped its run-owned evidence directory")
    current = root
    while True:
        info = current.lstat()
        if current.is_symlink() or getattr(info, "st_file_attributes", 0) & 0x400:
            pytest.fail(f"native root ancestry contains a reparse point: {current}")
        if current.parent == current:
            break
        current = current.parent
    return root


def _digest(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def _case(root: Path, name: str) -> Path:
    path = root / f"{name}-{uuid.uuid4().hex}"
    path.mkdir()
    return path


def _entry(fs: WindowsFileSystem, parent, name: str):
    entries = [entry for entry in fs.enumerate_directory(parent) if entry.name == name]
    assert len(entries) == 1, f"expected exactly one synthetic entry named {name!r}"
    return entries[0]


def _assert_plain_directory(path: Path) -> None:
    if not path.is_dir() or path.is_symlink():
        pytest.fail(f"expected ordinary synthetic directory: {path}")
    attrs = getattr(path.lstat(), "st_file_attributes", 0)
    if attrs & 0x400:
        pytest.fail(f"synthetic test path is a reparse point: {path}")


def _create_fixed_junction(root: Path, case: Path, placement: str) -> Path:
    helper = Path(os.environ["ZD_TG01_HELPER_ROOT"]) / "file_org_junction_child.py"
    source_map = json.loads(os.environ.get("ZD_TG01_NATIVE_SOURCE_SHA256_JSON", "{}"))
    helper_rel = helper.relative_to(Path(os.environ["ZD_TG01_NATIVE_SOURCE_ROOT"]).absolute()).as_posix()
    expected_hash = source_map.get(helper_rel)
    assert isinstance(expected_hash, str) and len(expected_hash) == 64, (
        "fixed Junction helper is not present in the runner's source identity map"
    )
    assert _digest(helper) == expected_hash, "fixed Junction helper SHA-256 changed"
    marker = os.environ["ZD_FO_NATIVE_MARKER"]
    case_name = case.name
    command = [sys.executable, str(helper), "--root", str(root), "--marker", marker,
               "--case-name", case_name, "--placement", placement]
    result = subprocess.run(
        command, cwd=Path(os.environ["ZD_PRODUCT_REPO"]), shell=False,
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=15,
    )
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        pytest.fail(f"fixed Junction helper returned invalid JSON: {result.stdout!r}; {result.stderr!r}; {exc}")
    if result.returncode == 20 and payload.get("status") == "environment_unsupported":
        pytest.skip(f"Junction prerequisite unsupported: {payload.get('reason', 'no reason supplied')}")
    if result.returncode != 0 or payload.get("status") != "created":
        pytest.fail(
            "Junction helper failed; this is a test/helper failure, not an environment skip: "
            f"exit={result.returncode}; payload={payload}; stderr={result.stderr}"
        )
    target = case / "unapproved-target"
    expected_link = {
        "root": case / "link",
        "intermediate": case / "approved-root" / "intermediate-junction",
        "leaf-parent": case / "approved-root" / "ordinary-parent" / "leaf-parent-junction",
        "destination-category": case / "destination-root" / "category-junction",
    }[placement]
    assert Path(str(payload.get("link"))) == expected_link
    assert Path(str(payload.get("target"))) == target
    assert payload.get("placement") == placement
    assert payload.get("reparse_tag") == "0xa0000003"
    assert payload.get("link_file_id") and payload.get("target_file_id")
    info = expected_link.lstat()
    assert getattr(info, "st_file_attributes", 0) & 0x400, (
        "helper reported creation but the actual filesystem object lacks REPARSE_POINT"
    )
    return expected_link


def _create_child_case(root: Path, *, cross_root: Path | None = None,
                       payload_size: int = 4096) -> tuple[Path, Path, Path, Path]:
    case = _case(root, "crash")
    source = case / "source"
    source.mkdir()
    source_file = source / "source.txt"
    source_file.write_bytes(bytes((index * 17 + 3) % 251 for index in range(payload_size)))
    if cross_root is not None:
        destination = cross_root / (case.name + "-destination")
        destination.mkdir()
    else:
        destination = case / "destination"
        destination.mkdir()
    return case, source, destination, source_file


def _crash_boundary_child(case: Path, scenario: str, root: Path,
                          cross_root: Path | None = None) -> dict[str, object]:
    helper = Path(os.environ["ZD_TG01_HELPER_ROOT"]) / "file_org_native_crash_child.py"
    source_root = Path(os.environ["ZD_TG01_NATIVE_SOURCE_ROOT"]).absolute()
    source_map = json.loads(os.environ.get("ZD_TG01_NATIVE_SOURCE_SHA256_JSON", "{}"))
    helper_rel = helper.relative_to(source_root).as_posix()
    expected_hash = source_map.get(helper_rel)
    assert isinstance(expected_hash, str) and len(expected_hash) == 64
    assert _digest(helper) == expected_hash, "fixed crash helper SHA-256 changed"
    command = [sys.executable, str(helper), "--scenario", scenario,
               "--root", str(root), "--marker", os.environ["ZD_FO_NATIVE_MARKER"],
               "--case-name", case.name]
    if cross_root is not None:
        command += ["--cross-root", str(cross_root),
                    "--cross-marker", os.environ["ZD_FO_NATIVE_CROSS_MARKER"]]
    child = subprocess.run(command, cwd=Path(os.environ["ZD_PRODUCT_REPO"]), shell=False,
                           capture_output=True, text=True, encoding="utf-8", timeout=40)
    assert child.returncode == 79, (
        f"fixed crash child did not exit at the injected real operation boundary; "
        f"return={child.returncode}; stdout={child.stdout}; stderr={child.stderr}"
    )
    marker = case / ".tg01-native-crash-boundary.json"
    assert marker.is_file() and not marker.is_symlink(), "crash boundary proof is absent"
    facts = json.loads(marker.read_text(encoding="utf-8"))
    assert facts["scenario"] == scenario
    assert facts["hook"]
    assert Path(str(facts["sidecar"])).is_relative_to(case)
    assert Path(str(facts["source"])).is_relative_to(case)
    allowed_destinations = [root, cross_root] if cross_root else [root]
    assert any(Path(str(facts["destination"])).is_relative_to(value) for value in allowed_destinations)
    return facts


def _observe_without_resolution(facts: dict[str, object], source: Path,
                                target: Path) -> dict[str, object]:
    """Call the product read-only observer and prove it leaves logical facts intact."""
    from domain.file_organization_executor import FileOrganizationExecutor
    from domain.file_organization_permissions import FileOrganizationPermissions
    from domain.file_organization_plan import FileOrganizationPlanner
    from domain.file_organization_store import FileOrganizationStore

    sidecar = Path(str(facts["sidecar"]))
    profile_id = str(facts["profile_id"])
    assert sidecar.name == FileOrganizationStore.DATABASE_NAME
    store = FileOrganizationStore(sidecar, profile_id)
    try:
        permissions = FileOrganizationPermissions(store)
        planner = FileOrganizationPlanner(store, permissions, WindowsFileSystem())
        observer = FileOrganizationExecutor(planner, planner.fs, store)
        plan_id = str(facts["plan_id"])
        before_plan = tuple(tuple(row) for row in store.query(
            "SELECT state,claimed_at_utc,terminal_reason_code FROM organize_plans WHERE plan_id=?",
            (plan_id,),
        ))
        before_items = tuple(tuple(row) for row in store.query(
            "SELECT state,phase,side_effect_code,temp_leaf_name FROM organize_plan_items WHERE plan_id=?",
            (plan_id,),
        ))
        before_audit = int(store.query(
            "SELECT COUNT(*) FROM organize_audit WHERE plan_id=?", (plan_id,)
        )[0][0])
        before_fs = _paths_snapshot(source, target)
        rows = observer.inspect_incomplete_readonly(plan_id)
        after_fs = _paths_snapshot(source, target)
        after_plan = tuple(tuple(row) for row in store.query(
            "SELECT state,claimed_at_utc,terminal_reason_code FROM organize_plans WHERE plan_id=?",
            (plan_id,),
        ))
        after_items = tuple(tuple(row) for row in store.query(
            "SELECT state,phase,side_effect_code,temp_leaf_name FROM organize_plan_items WHERE plan_id=?",
            (plan_id,),
        ))
        after_audit = int(store.query(
            "SELECT COUNT(*) FROM organize_audit WHERE plan_id=?", (plan_id,)
        )[0][0])
        assert len(rows) == 1
        evidence = rows[0]
        assert evidence["automatic_resume"] is False
        assert evidence["filesystem_changed"] is False
        assert evidence["database_changed"] is False
        assert evidence["profile_blocked"] is True
        assert before_plan == after_plan and before_items == after_items and before_audit == after_audit
        assert before_fs == after_fs
        return dict(evidence)
    finally:
        store.checkpoint_and_close()


def _paths_snapshot(source: Path, target: Path) -> list[dict[str, object]]:
    roots = [source.parent]
    if target.parent != source.parent:
        roots.append(target.parent)
    rows: list[dict[str, object]] = []
    for base in roots:
        _assert_plain_directory(base)
        for path in sorted(base.iterdir(), key=lambda value: value.name.casefold()):
            info = path.lstat()
            attrs = getattr(info, "st_file_attributes", 0)
            if path.is_symlink() or attrs & 0x400:
                rows.append({"name": path.name, "kind": "reparse", "attributes": attrs})
            elif path.is_dir():
                rows.append({"name": str(path), "kind": "directory"})
            elif path.is_file():
                rows.append({"name": str(path), "kind": "file", "size": info.st_size,
                             "sha256": _digest(path)})
    return sorted(rows, key=lambda value: str(value["name"]).casefold())


@pytest.fixture
def native_root() -> Path:
    root = _assert_owned_root(
        os.environ.get("ZD_FO_NATIVE_ROOT", ""),
        os.environ.get("ZD_FO_NATIVE_MARKER", ""),
        evidence_root=Path(os.environ.get("ZD_FO_EVIDENCE_ROOT", "")).absolute(),
    )
    return root


def test_native_same_volume_move_identity_hash_and_no_overwrite(native_root: Path):
    fs = WindowsFileSystem()
    case = _case(native_root, "same-volume")
    source_dir = case / "source"
    target_dir = case / "target"
    source_dir.mkdir()
    target_dir.mkdir()
    source_bytes = (b"TG01 same-volume synthetic content\x00" * 8192) + b"end"
    source = source_dir / "source.bin"
    source.write_bytes(source_bytes)
    source_hash = hashlib.sha256(source_bytes).hexdigest()

    with fs.open_directory(str(source_dir)) as source_parent, \
            fs.open_directory(str(target_dir)) as target_parent:
        before = _entry(fs, source_parent, source.name)
        assert before.size == len(source_bytes)
        # A pre-existing target must be rejected and remain byte-for-byte intact.
        occupied = target_dir / "occupied.bin"
        occupied_bytes = b"pre-existing target; must never be overwritten"
        occupied.write_bytes(occupied_bytes)
        occupied_identity = _entry(fs, target_parent, occupied.name).identity
        with pytest.raises(FileOrganizationWindowsError):
            fs.move_same_volume(source_parent, source.name, before.identity,
                                target_parent, occupied.name, expected_size=len(source_bytes))
        assert source.exists() and _digest(source) == source_hash
        assert _digest(occupied) == hashlib.sha256(occupied_bytes).hexdigest()
        assert _entry(fs, target_parent, occupied.name).identity == occupied_identity

        moved_name = "moved.bin"
        fs.move_same_volume(source_parent, source.name, before.identity,
                            target_parent, moved_name, expected_size=len(source_bytes))
        moved = target_dir / moved_name
        after = _entry(fs, target_parent, moved_name)
        assert not source.exists()
        assert after.identity == before.identity
        assert _digest(moved) == source_hash
        assert after.size == len(source_bytes)


def test_native_same_parent_move_is_rejected_without_side_effect(native_root: Path):
    fs = WindowsFileSystem()
    case = _case(native_root, "same-parent-reject")
    payload = b"same-parent operation must remain unavailable"
    source = case / "source.txt"
    source.write_bytes(payload)
    with fs.open_directory(str(case)) as parent:
        before = _entry(fs, parent, source.name)
        before_hash = _digest(source)
        with pytest.raises(FileOrganizationWindowsError, match="same-parent"):
            fs.move_same_volume(parent, source.name, before.identity, parent,
                                "renamed.txt", expected_size=len(payload))
        after = _entry(fs, parent, source.name)
        assert after.identity == before.identity
        assert source.read_bytes() == payload and _digest(source) == before_hash
        assert not (case / "renamed.txt").exists()


def test_native_temp_cleanup_is_identity_bound_and_confirmed(native_root: Path):
    fs = WindowsFileSystem()
    target_dir = _case(native_root, "temp-cleanup")
    with fs.open_directory(str(target_dir)) as parent:
        name, handle, identity = fs.create_temp_file(parent)
        try:
            assert fs.identity(handle) == identity
            fs.cleanup_temp(parent, name, handle, identity)
            assert fs._confirm_absent(parent, name) is True
            assert all(entry.name != name for entry in fs.enumerate_directory(parent))
        except BaseException:
            if not handle._attempted:
                # This is a test-owned temp handle. Do not delete any path or
                # retry a close whose native outcome is uncertain.
                handle.close()
            raise


@pytest.mark.parametrize("placement", ["root", "intermediate", "leaf-parent", "destination-category"])
def test_native_junction_is_rejected_at_each_directory_boundary(native_root: Path, placement: str):
    fs = WindowsFileSystem()
    case = _case(native_root, "junction-" + placement)
    target = case / "unapproved-target"
    target.mkdir()
    if placement == "root":
        link = _create_fixed_junction(native_root, case, placement)
        with pytest.raises(FileOrganizationWindowsError):
            fs.open_directory(str(link))
        return

    if placement == "intermediate":
        root = case / "approved-root"
        root.mkdir()
        link = _create_fixed_junction(native_root, case, placement)
        with fs.open_directory(str(root)) as root_handle:
            with pytest.raises(FileOrganizationWindowsError):
                fs.open_directory_relative(root_handle, (link.name,))
        return

    if placement == "leaf-parent":
        root = case / "approved-root"
        root.mkdir()
        ordinary_parent = root / "ordinary-parent"
        ordinary_parent.mkdir()
        link = _create_fixed_junction(native_root, case, placement)
        with fs.open_directory(str(root)) as root_handle:
            with pytest.raises(FileOrganizationWindowsError):
                fs.open_directory_relative(root_handle, (ordinary_parent.name, link.name))
        return

    destination_root = case / "destination-root"
    destination_root.mkdir()
    link = _create_fixed_junction(native_root, case, placement)
    with fs.open_directory(str(destination_root)) as root_handle:
        with pytest.raises(FileOrganizationWindowsError):
            fs.open_directory_relative(root_handle, (link.name,))


def test_native_cross_volume_copy_2800000_bytes_retains_source():
    root = _assert_owned_root(
        os.environ.get("ZD_FO_NATIVE_ROOT", ""), os.environ.get("ZD_FO_NATIVE_MARKER", ""),
        evidence_root=Path(os.environ.get("ZD_FO_EVIDENCE_ROOT", "")).absolute(),
    )
    raw_dest = os.environ.get("ZD_FO_NATIVE_CROSS_ROOT", "")
    marker = os.environ.get("ZD_FO_NATIVE_CROSS_MARKER", "")
    if not raw_dest or not marker:
        pytest.skip("no separately provisioned owned NTFS volume root was supplied")
    dest_root = _assert_owned_root(raw_dest, marker)

    fs = WindowsFileSystem()
    case = _case(root, "cross-volume-source")
    dest_case = _case(dest_root, "cross-volume-destination")
    source_dir = case / "source"
    target_dir = dest_case / "target"
    source_dir.mkdir()
    target_dir.mkdir()
    source = source_dir / "source-2800000.bin"
    payload = bytes((index * 31 + 7) % 251 for index in range(2_800_000))
    source.write_bytes(payload)
    expected_hash = hashlib.sha256(payload).hexdigest()
    cancel = threading.Event()
    with fs.open_directory(str(source_dir)) as source_parent, \
            fs.open_directory(str(target_dir)) as target_parent:
        entry = _entry(fs, source_parent, source.name)
        if source_parent.verified.identity.volume_serial_hex == target_parent.verified.identity.volume_serial_hex:
            pytest.skip("provided roots are not on distinct volume identities")
        result = fs.copy_cross_volume(
            source_parent, source.name, entry.identity, target_parent,
            "copy-2800000.bin", cancel, expected_size=len(payload), chunk_size=1024 * 1024,
        )
        target = target_dir / "copy-2800000.bin"
        assert result["state"] == "succeeded_copy_source_retained"
        assert result["bytes_copied"] == 2_800_000
        assert result["sha256"] == expected_hash
        assert source.exists() and _digest(source) == expected_hash
        assert _digest(target) == expected_hash
        target_entry = _entry(fs, target_parent, target.name)
        assert target_entry.identity != entry.identity
        assert target_entry.size == 2_800_000


def test_native_cross_volume_cancel_after_first_chunk_cleans_only_owned_temp():
    root = _assert_owned_root(
        os.environ.get("ZD_FO_NATIVE_ROOT", ""), os.environ.get("ZD_FO_NATIVE_MARKER", ""),
        evidence_root=Path(os.environ.get("ZD_FO_EVIDENCE_ROOT", "")).absolute(),
    )
    raw_dest = os.environ.get("ZD_FO_NATIVE_CROSS_ROOT", "")
    marker = os.environ.get("ZD_FO_NATIVE_CROSS_MARKER", "")
    if not raw_dest or not marker:
        pytest.skip("no separately provisioned owned NTFS volume root was supplied")
    dest_root = _assert_owned_root(raw_dest, marker)
    fs = WindowsFileSystem()
    case = _case(root, "cancel-copy")
    source_dir, target_dir = case / "source", _case(dest_root, "cancel-copy-target")
    source_dir.mkdir()
    source = source_dir / "large.bin"
    payload = bytes((index * 29 + 5) % 251 for index in range(2_800_000))
    source.write_bytes(payload)
    source_hash = hashlib.sha256(payload).hexdigest()
    canceled = threading.Event()
    hit = threading.Event()
    callbacks: list[str] = []

    def progress(event_name, _facts, _connection=None):
        callbacks.append(event_name)
        if event_name == "temp_data_written" and not hit.is_set():
            hit.set()
            canceled.set()

    with fs.open_directory(str(source_dir)) as source_parent, \
            fs.open_directory(str(target_dir)) as target_parent:
        source_entry = _entry(fs, source_parent, source.name)
        assert source_parent.verified.identity.volume_serial_hex != target_parent.verified.identity.volume_serial_hex
        with pytest.raises(FileOrganizationWindowsError) as captured:
            fs.copy_cross_volume(
                source_parent, source.name, source_entry.identity, target_parent,
                "cancelled-copy.bin", canceled, progress_callback=progress,
                expected_size=len(payload), chunk_size=1024 * 1024,
            )
        operation = captured.value.operation_result
        assert hit.is_set() and "temp_data_written" in callbacks
        assert operation["bytes_copied"] >= 1_048_576
        assert operation["side_effect"] == "temp_cleanup_confirmed"
        assert source.exists() and _digest(source) == source_hash
        names = [entry.name for entry in fs.enumerate_directory(target_parent)]
        assert "cancelled-copy.bin" not in names
        assert not [name for name in names if name.startswith(".zd-org-tmp-")]


def test_native_injected_write_failure_cleans_only_unpublished_temp(monkeypatch, native_root: Path):
    raw_dest = os.environ.get("ZD_FO_NATIVE_CROSS_ROOT", "")
    marker = os.environ.get("ZD_FO_NATIVE_CROSS_MARKER", "")
    if not raw_dest or not marker:
        pytest.skip("no separately provisioned owned NTFS volume root was supplied")
    dest_root = _assert_owned_root(raw_dest, marker)
    fs = WindowsFileSystem()
    case = _case(native_root, "injected-write-failure")
    source_dir, target_dir = case / "source", _case(dest_root, "injected-write-target")
    source_dir.mkdir()
    source = source_dir / "source.bin"
    payload = b"synthetic injected disk-full boundary" * 8192
    source.write_bytes(payload)
    source_hash = _digest(source)
    injected = {"hit": False}

    def fail_write(_handle, _data):
        injected["hit"] = True
        raise FileOrganizationWindowsError(
            "synthetic disk-full write fault", winerror=112, outcome_unknown=False
        )

    monkeypatch.setattr(fs, "_write_all", fail_write)
    with fs.open_directory(str(source_dir)) as source_parent, \
            fs.open_directory(str(target_dir)) as target_parent:
        source_entry = _entry(fs, source_parent, source.name)
        assert source_parent.verified.identity.volume_serial_hex != target_parent.verified.identity.volume_serial_hex
        with pytest.raises(FileOrganizationWindowsError) as captured:
            fs.copy_cross_volume(source_parent, source.name, source_entry.identity,
                                 target_parent, "disk-full.bin", threading.Event(),
                                 expected_size=len(payload), chunk_size=1024 * 1024)
        assert injected["hit"] is True
        assert captured.value.operation_result["side_effect"] == "temp_cleanup_confirmed"
        assert source.exists() and _digest(source) == source_hash
        names = [entry.name for entry in fs.enumerate_directory(target_parent)]
        assert "disk-full.bin" not in names
        assert not [name for name in names if name.startswith(".zd-org-tmp-")]


@pytest.mark.parametrize("scenario", [
    "before_same_volume_move", "after_same_volume_move", "after_category_directory_create",
    "during_cross_volume_chunk", "after_temp_verify_before_publish", "after_cross_volume_publish",
])
def test_native_real_process_crash_boundary_is_observed_without_recovery(
    native_root: Path, scenario: str,
):
    cross_scenarios = {
        "during_cross_volume_chunk", "after_temp_verify_before_publish", "after_cross_volume_publish"
    }
    cross_root = None
    if scenario in cross_scenarios:
        raw = os.environ.get("ZD_FO_NATIVE_CROSS_ROOT", "")
        marker = os.environ.get("ZD_FO_NATIVE_CROSS_MARKER", "")
        if not raw or not marker:
            pytest.skip("scenario requires a separately provisioned owned second NTFS volume")
        cross_root = _assert_owned_root(raw, marker)
    payload_size = 2_800_000 if scenario in cross_scenarios else 2048
    case, source_dir, destination_dir, source_file = _create_child_case(
        native_root, cross_root=cross_root, payload_size=payload_size
    )
    # Capture content identity while the source still exists. The after-move
    # boundary intentionally removes that path before the parent can observe it.
    source_hash = _digest(source_file)
    facts = _crash_boundary_child(case, scenario, native_root, cross_root)
    source = Path(str(facts["source"]))
    target = Path(str(facts["destination"]))
    assert source == source_file
    sidecar = Path(str(facts["sidecar"]))
    assert sidecar.is_file() and not sidecar.is_symlink()

    with sqlite3.connect(f"file:{sidecar.as_posix()}?mode=ro", uri=True) as connection:
        item = connection.execute(
            "SELECT state,phase,side_effect_code,temp_leaf_name FROM organize_plan_items "
            "WHERE plan_id=(SELECT plan_id FROM organize_plans WHERE profile_id=?)",
            (facts["profile_id"],),
        ).fetchone()
    assert item is not None and item[0] == "running"
    assert source.exists() or scenario == "after_same_volume_move"
    expected_hook = {
        "before_same_volume_move": "before_same_volume_move",
        "after_same_volume_move": "after_same_volume_move",
        "after_category_directory_create": "after_category_directory_create",
        "during_cross_volume_chunk": "after_first_temp_chunk",
        "after_temp_verify_before_publish": "before_temp_publish",
        "after_cross_volume_publish": "after_temp_publish",
    }
    assert facts.get("hook") == expected_hook[scenario]
    if scenario == "before_same_volume_move":
        assert source.exists() and not target.exists()
    elif scenario == "after_same_volume_move":
        assert not source.exists() and target.exists()
        assert _digest(target) == source_hash
    elif scenario == "after_category_directory_create":
        assert source.exists() and not target.exists()
        assert target.parent.is_dir()
        assert item[3] is None
    elif scenario == "during_cross_volume_chunk":
        assert source.exists() and _digest(source) == source_hash and not target.exists()
        temp_name = item[3]
        assert isinstance(temp_name, str) and temp_name.startswith(".zd-org-tmp-")
        temp = target.parent / temp_name
        assert temp.is_file() and 0 < temp.stat().st_size < payload_size
    elif scenario == "after_temp_verify_before_publish":
        assert source.exists() and not target.exists()
        temp_name = item[3]
        assert isinstance(temp_name, str) and temp_name.startswith(".zd-org-tmp-")
        temp = target.parent / temp_name
        assert temp.is_file() and temp.stat().st_size == payload_size
    else:
        assert source.exists() and _digest(source) == source_hash and target.exists()
        assert _digest(target) == source_hash
        assert item[3] is not None and not (target.parent / str(item[3])).exists()

    observed = _observe_without_resolution(facts, source, target)
    expected_outcome = {
        "before_same_volume_move": "ambiguous",
        "after_same_volume_move": "observed_target_only",
        "after_category_directory_create": "ambiguous",
        "during_cross_volume_chunk": "observed_temp_only",
        "after_temp_verify_before_publish": "observed_temp_only",
        "after_cross_volume_publish": "observed_source_and_target",
    }
    assert observed["outcome"] == expected_outcome[scenario]
    assert observed["automatic_resume"] is False
    assert observed["filesystem_changed"] is False
    assert observed["database_changed"] is False
