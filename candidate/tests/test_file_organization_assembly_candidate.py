"""Unapproved, synthetic-only tests for the V2 file-organization assembly boundary."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
import json
import os
import subprocess
import sys
import uuid

import pytest
from PySide6.QtCore import QObject, Signal, QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine, QQmlExpression
from PySide6.QtTest import QSignalSpy

from domain.file_organization_executor import FileOrganizationExecutor
from domain.file_organization_permissions import FileOrganizationPermissions
from domain.file_organization_plan import FileOrganizationPlanner
from domain.file_organization_store import FileOrganizationStore
from domain.file_organization_windows import (
    DirectoryEntry, FileIdentity, VerifiedDirectory, _VERIFIED_DIRECTORY_TOKEN,
)
from file_organization_product_bridge import (
    FileOrganizationProductBridge, create_file_organization_service,
)
from file_search_bridge import FileSearchBridge
from file_rename_preview_bridge import FileRenamePreviewBridge
from file_task_history_bridge import FileTaskHistoryBridge


APP_ROOT = Path(os.environ["ZD_PRODUCT_REPO"]) / "v2" / "app"
FILES_PAGE = APP_ROOT / "qml" / "pages" / "FilesPage.qml"
_QT_APP = None


def _ensure_qt_app():
    global _QT_APP
    _QT_APP = QGuiApplication.instance() or QGuiApplication([])
    return _QT_APP


class _SearchAdapter:
    selected_directory_registry_key = "synthetic-selected"


class _SearchNotifier(QObject):
    changed = Signal()

    def __init__(self, adapter):
        super().__init__()
        self.adapter = adapter


class _PersistentSearchViewAdapter:
    """Synthetic view state to expose the real persistent-profile QML card."""
    persistent_mode = True
    rename_capability_enabled = False
    pending_authorization = {}
    has_unresolved_directory_operation = False
    selected_directory_index = 0
    directories = ()
    selected_count = 0
    keyword = ""
    extension_filter = ""
    minimum_size_filter = ""
    maximum_size_filter = ""
    modified_after_filter = ""
    modified_before_filter = ""
    results = ()
    lifecycle = "idle"
    status = "隔离显示探针；未执行搜索。"
    can_search = False
    can_cancel = False
    busy = False
    can_next_page = False
    can_previous_page = False
    page = 1
    page_size = 0
    total_matches = 0
    scanned_entries = 0
    skipped_links = 0
    error_count = 0
    truncated = False
    organization_plan = ()
    organization_plan_state = "idle"
    organization_plan_status = "隔离显示探针；未生成规划。"
    has_organization_plan = False
    can_prepare_organization_plan = False
    can_cancel_organization_plan = False

    def refresh_directories(self):
        return None


class _SyntheticRegistry:
    def __init__(self, path: str, *, search: bool, open_directory: bool):
        self.key = _SearchAdapter.selected_directory_registry_key
        self.record = {
            "key": self.key, "active": True, "requires_reauthorization": False,
            "recursive": False, "display_name": "合成授权目录",
        }
        self.path = path
        self.identity = SimpleNamespace(device=1, inode=1)
        self.states = (search, open_directory, True)

    def get(self, key):
        return self.record if key == self.key else None

    def validate_record(self, _record):
        return self.path, self.identity

    def permission_states(self, _record):
        return self.states


class _SyntheticFilesystem:
    def __init__(self, proof: VerifiedDirectory | None = None):
        self.proof = proof
        self.verify_calls = 0

    def verify_directory(self, path):
        self.verify_calls += 1
        if self.proof is None:
            raise PermissionError("synthetic identity cannot be verified")
        return self.proof


class _Chain:
    def __init__(self, identity: FileIdentity, kind: str, parts=()):
        self.verified = SimpleNamespace(identity=identity)
        self.handle = object()
        self.handles = (self.handle,)
        self.kind = kind
        self.parts = tuple(parts)

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        self.close()

    def close(self):
        return None


class _NoEffectRecoveryFilesystem:
    """Returns only deterministic synthetic metadata for an unchanged source."""
    def __init__(self, source_identity: FileIdentity, destination_identity: FileIdentity,
                 source_file_identity: FileIdentity):
        self.source_identity = source_identity
        self.destination_identity = destination_identity
        self.source_file_identity = source_file_identity
        self.source_entry = DirectoryEntry("source.txt", source_file_identity, 0, 0, False, 0, 0)

    def open_directory(self, _path, expected, **_kwargs):
        if expected == self.source_identity:
            return _Chain(expected, "source")
        if expected == self.destination_identity:
            return _Chain(expected, "destination")
        raise OSError("synthetic root identity mismatch")

    def open_directory_relative(self, root, parts, expected, **_kwargs):
        raise OSError("no relative open is expected in the no-effect case")

    def enumerate_directory(self, directory):
        if directory.kind == "source":
            return (self.source_entry,)
        return ()

    @staticmethod
    def directory_case_sensitive(_handle):
        return False


def _new_store(root: Path, profile_id="synthetic-profile"):
    profile = root / ("profile-" + uuid.uuid4().hex)
    profile.mkdir()
    return FileOrganizationStore(profile / FileOrganizationStore.DATABASE_NAME, profile_id)


def _new_recovery_bridge(store, permissions, source, destination,
                         seed_plan_factory, seed_item_factory, *, count=1):
    plans = []
    identities = []
    for _ in range(count):
        plan_id = seed_plan_factory(store, source, destination, "unknown")
        item_id = seed_item_factory(store, plan_id, source, destination, state="unknown")
        row = store.query("SELECT * FROM organize_plan_items WHERE item_id=?", (item_id,))[0]
        with store.transaction() as connection:
            connection.execute(
                "UPDATE organize_plan_items SET operation_started_at_utc=? WHERE item_id=?",
                (datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"), item_id),
            )
        plans.append((plan_id, item_id))
        identities.append((
            FileIdentity(str(row["source_root_volume_hex"]), str(row["source_root_file_id_hex"])),
            FileIdentity(str(row["destination_root_volume_hex"]), str(row["destination_root_file_id_hex"])),
            FileIdentity(str(row["source_file_volume_hex"]), str(row["source_file_id_hex"])),
        ))
    filesystem = _NoEffectRecoveryFilesystem(
        identities[0][0], identities[0][1], identities[0][2]
    )
    planner = FileOrganizationPlanner(store, permissions, filesystem)
    executor = FileOrganizationExecutor(planner, filesystem, store, execution_enabled=False)
    bridge = FileOrganizationProductBridge(
        planner, executor, None, store=store, permissions=permissions,
        filesystem=filesystem,
    )
    return bridge, plans, filesystem


def test_factory_accepts_only_product_and_approved_lab_profiles(test_root):
    for profile_id in ("product", "lab"):
        profile_root = test_root / ("factory-" + profile_id)
        profile_root.mkdir()
        bridge, store = create_file_organization_service(
            profile_root=profile_root, profile_id=profile_id,
            search_adapter=None, directory_registry=None,
        )
        assert bridge.serviceAvailable is True
        assert bridge.executionEnabled is False
        assert store is not None
        assert bridge.closeSidecar() is True


def test_factory_rejects_unapproved_profile_before_sidecar_creation(test_root):
    profile_root = test_root / "factory-rejected"
    profile_root.mkdir()
    with pytest.raises(ValueError):
        create_file_organization_service(
            profile_root=profile_root, profile_id="unapproved",
            search_adapter=None, directory_registry=None,
        )
    assert not (profile_root / FileOrganizationStore.DATABASE_NAME).exists()


def test_disconnected_bridge_cannot_create_or_execute_a_plan():
    bridge = FileOrganizationProductBridge()
    assert bridge.serviceAvailable is False
    assert bridge.executionEnabled is False
    result = bridge.executePlan("synthetic-plan", True)
    assert result["ok"] is False
    assert result["state"] == "execution_disabled"
    assert bridge._tickets == {}


def test_planning_authorization_requires_explicit_confirmation(test_root, make_store):
    store = make_store(test_root)
    permissions = FileOrganizationPermissions(store)
    planner = FileOrganizationPlanner(store, permissions, object())
    executor = FileOrganizationExecutor(planner, object(), store, execution_enabled=False)
    bridge = FileOrganizationProductBridge(planner, executor, None, store=store, permissions=permissions)

    rejected = bridge.setPlanningAuthorization(True, False)
    assert rejected["ok"] is False
    assert bridge.planningAuthorizationEnabled is False
    accepted = bridge.setPlanningAuthorization(True, True)
    assert accepted["ok"] is True
    assert bridge.planningAuthorizationEnabled is True
    assert bridge.executionEnabled is False


def test_source_grant_requires_search_permission_even_if_directory_open_is_allowed(
    test_root, make_store,
):
    store = make_store(test_root)
    permissions = FileOrganizationPermissions(store)
    identity = FileIdentity("0000000000000001", "01000000000000000000000000000000")
    proof = VerifiedDirectory(r"C:\__TG01_SYNTHETIC__\source", identity, "NTFS", _VERIFIED_DIRECTORY_TOKEN)
    registry = _SyntheticRegistry(proof.canonical_path, search=False, open_directory=True)
    filesystem = _SyntheticFilesystem(proof)
    adapter = _SearchAdapter()
    planner = FileOrganizationPlanner(store, permissions, filesystem)
    executor = FileOrganizationExecutor(planner, filesystem, store, execution_enabled=False)
    bridge = FileOrganizationProductBridge(
        planner, executor, adapter, store=store, permissions=permissions,
        filesystem=filesystem, directory_registry=registry,
    )

    result = bridge.requestDirectoryGrantConfirmation(FileOrganizationPermissions.SOURCE, False)
    assert result["ok"] is False
    assert result["status"] == "整理来源必须具有独立有效的文件搜索授权"
    assert bridge._pending_grant is None
    assert store.query("SELECT grant_id FROM organize_grants") == []


def test_safe_error_allows_only_exact_reviewed_business_messages():
    safe = "确认期间目录或身份已变化；没有授予权限"
    assert FileOrganizationProductBridge._safe_error(ValueError(safe)) == safe
    secret = r"native failure at C:\Users\private\profile\data.db"
    message = FileOrganizationProductBridge._safe_error(RuntimeError(secret))
    assert secret not in message
    assert message == "操作未能安全完成；文件状态请按规划记录复核。"


def test_direct_execution_remains_disabled_even_with_a_real_sidecar(test_root, make_store):
    store = make_store(test_root)
    permissions = FileOrganizationPermissions(store)
    filesystem = _SyntheticFilesystem()
    planner = FileOrganizationPlanner(store, permissions, filesystem)
    executor = FileOrganizationExecutor(planner, filesystem, store, execution_enabled=False)
    bridge = FileOrganizationProductBridge(planner, executor, None, store=store, permissions=permissions)

    result = bridge.executePlan("synthetic-plan", True)
    assert result["ok"] is False
    assert result["state"] == "execution_disabled"
    assert bridge._tickets == {}
    assert store.query("SELECT plan_id FROM organize_plans") == []


def test_recovery_confirmation_records_real_maintain_block_decision(
    recovery_services, seed_plan_factory, seed_item_factory,
):
    store, permissions, source, destination = recovery_services
    bridge, plans, _filesystem = _new_recovery_bridge(
        store, permissions, source, destination, seed_plan_factory, seed_item_factory,
    )
    plan_id, item_id = plans[0]
    observations = bridge.refreshRecovery()
    assert observations[0]["outcome"] == "observed_no_effect"
    result = bridge.recordRecoveryReview(plan_id, "maintain_block", True)
    assert result["ok"] is True
    assert result["audit_recorded"] is True
    assert result["profile_blocked"] is True
    assert result["filesystem_changed"] is False
    plan = store.query("SELECT state FROM organize_plans WHERE plan_id=?", (plan_id,))[0]
    item = store.query("SELECT state FROM organize_plan_items WHERE item_id=?", (item_id,))[0]
    audit = store.query(
        "SELECT actor_kind,action,decision,details_json FROM organize_audit WHERE plan_id=?",
        (plan_id,),
    )
    assert plan["state"] == "unknown"
    assert item["state"] == "unknown"
    assert len(audit) == 1
    assert (audit[0]["actor_kind"], audit[0]["action"], audit[0]["decision"]) == (
        "recovery_reviewer", "recovery_review_confirmed", "maintain_block",
    )
    details = json.loads(audit[0]["details_json"])
    assert details["automatic_retry"] is False
    assert details["compensation_attempted"] is False


def test_recovery_confirmation_accepts_only_observed_no_effect_facts(
    recovery_services, seed_plan_factory, seed_item_factory,
):
    store, permissions, source, destination = recovery_services
    bridge, plans, _filesystem = _new_recovery_bridge(
        store, permissions, source, destination, seed_plan_factory, seed_item_factory,
    )
    plan_id, item_id = plans[0]
    assert bridge.refreshRecovery()[0]["outcome"] == "observed_no_effect"
    result = bridge.recordRecoveryReview(plan_id, "accept_observed_facts", True)
    assert result["ok"] is True
    assert result["profile_blocked"] is False
    plan = store.query("SELECT state FROM organize_plans WHERE plan_id=?", (plan_id,))[0]
    item = store.query("SELECT state FROM organize_plan_items WHERE item_id=?", (item_id,))[0]
    audit = store.query(
        "SELECT actor_kind,decision,details_json FROM organize_audit WHERE plan_id=?",
        (plan_id,),
    )
    assert plan["state"] == "failed"
    assert item["state"] == "failed_no_effect"
    assert len(audit) == 1 and audit[0]["actor_kind"] == "recovery_reviewer"
    details = json.loads(audit[0]["details_json"])
    assert details["files_changed"] is False
    assert details["execution_resumed"] is False
    assert details["automatic_retry"] is False
    assert details["compensation_attempted"] is False


def test_recovery_refuses_user_decline_and_stale_observation(
    recovery_services, seed_plan_factory, seed_item_factory,
):
    store, permissions, source, destination = recovery_services
    bridge, plans, _filesystem = _new_recovery_bridge(
        store, permissions, source, destination, seed_plan_factory, seed_item_factory,
    )
    plan_id, item_id = plans[0]
    bridge.refreshRecovery()
    declined = bridge.recordRecoveryReview(plan_id, "maintain_block", False)
    assert declined["ok"] is False
    assert store.query("SELECT audit_id FROM organize_audit WHERE plan_id=?", (plan_id,)) == []

    bridge.refreshRecovery()
    with store.transaction() as connection:
        connection.execute(
            "UPDATE organize_plan_items SET side_effect_code='intent_recorded' WHERE item_id=?",
            (item_id,),
        )
    stale = bridge.recordRecoveryReview(plan_id, "maintain_block", True)
    assert stale["ok"] is False
    assert store.query("SELECT audit_id FROM organize_audit WHERE plan_id=?", (plan_id,)) == []
    state = store.query("SELECT state FROM organize_plans WHERE plan_id=?", (plan_id,))[0][0]
    assert state == "unknown"


def test_resolved_observation_does_not_unblock_another_unresolved_plan(
    recovery_services, seed_plan_factory, seed_item_factory,
):
    store, permissions, source, destination = recovery_services
    bridge, plans, _filesystem = _new_recovery_bridge(
        store, permissions, source, destination, seed_plan_factory, seed_item_factory, count=2,
    )
    observations = bridge.refreshRecovery()
    assert len(observations) == 2
    result = bridge.recordRecoveryReview(plans[0][0], "accept_observed_facts", True)
    assert result["ok"] is True
    assert result["profile_blocked"] is True
    remaining = store.query(
        "SELECT plan_id FROM organize_plans WHERE profile_id=? AND state IN ('running','cancel_requested','unknown','needs_manual')",
        (store.profile_id,),
    )
    assert [row["plan_id"] for row in remaining] == [plans[1][0]]
    assert store.query("SELECT state FROM organize_plans WHERE plan_id=?", (plans[0][0],))[0][0] == "failed"


def test_recovery_labels_are_safe_and_files_page_renders_them_in_qt(
    recovery_services, seed_plan_factory, seed_item_factory,
):
    store, permissions, source, destination = recovery_services
    bridge, plans, _filesystem = _new_recovery_bridge(
        store, permissions, source, destination, seed_plan_factory, seed_item_factory,
    )
    raw = bridge.refreshRecovery()[0]
    assert raw["planState"] == "unknown"
    assert raw["outcome"] == "observed_no_effect"
    assert raw["planStateLabel"] == "结果尚未确认"
    assert raw["outcomeLabel"] == "只读核验未发现已记录的文件变化"
    assert "unknown" not in raw["planStateLabel"]
    assert "observed_no_effect" not in raw["outcomeLabel"]

    app = _ensure_qt_app()
    search = FileSearchBridge(_PersistentSearchViewAdapter(), None)
    rename_preview = FileRenamePreviewBridge(None, search, None)
    task_history = FileTaskHistoryBridge(None, search)
    engine = QQmlApplicationEngine()
    context = engine.rootContext()
    context.setContextProperty("fileOrganization", bridge)
    context.setContextProperty("fileSearch", search)
    context.setContextProperty("fileRenamePreview", rename_preview)
    context.setContextProperty("fileTaskHistory", task_history)
    engine.load(QUrl.fromLocalFile(str(FILES_PAGE)))
    roots = engine.rootObjects()
    assert roots, "FilesPage.qml did not load in the approved Qt6 environment"
    root = roots[0]
    root.setProperty("width", 900)
    root.setProperty("height", 650)
    app.processEvents()
    bridge.refreshRecovery()
    app.processEvents()
    app.processEvents()
    label_expression = QQmlExpression(
        engine.rootContext(), root,
        '"待人工核验 · " + fileOrganization.recoveryObservations[0].planStateLabel '
        '+ " · " + fileOrganization.recoveryObservations[0].outcomeLabel',
    )
    rendered_label, evaluation_error = label_expression.evaluate()
    assert not label_expression.hasError(), label_expression.error().toString()
    assert evaluation_error is False
    assert rendered_label == "待人工核验 · 结果尚未确认 · 只读核验未发现已记录的文件变化"
    repeater_models = [child.property("model") for child in root.findChildren(QObject)
                       if "Repeater" in child.metaObject().className()]
    assert any(model == bridge.recoveryObservations for model in repeater_models)
    qml_source = FILES_PAGE.read_text(encoding="utf-8")
    assert "modelData.planStateLabel" in qml_source
    assert "modelData.outcomeLabel" in qml_source
    assert "modelData.planState +" not in qml_source
    assert "modelData.outcome +" not in qml_source
    assert "observed_no_effect" not in qml_source
    assert bridge.executionEnabled is False
    engine.clearComponentCache()


def test_search_bridge_change_refreshes_gate_without_getter_handle_reopens(
    test_root, make_store,
):
    _ensure_qt_app()
    store = make_store(test_root)
    permissions = FileOrganizationPermissions(store)
    identity = FileIdentity("0000000000000001", "01000000000000000000000000000000")
    proof = VerifiedDirectory(r"C:\__TG01_SYNTHETIC__\destination", identity,
                              "NTFS", _VERIFIED_DIRECTORY_TOKEN)
    adapter = _SearchAdapter()
    registry = _SyntheticRegistry(proof.canonical_path, search=True, open_directory=False)
    filesystem = _SyntheticFilesystem(proof)
    planner = FileOrganizationPlanner(store, permissions, filesystem)
    executor = FileOrganizationExecutor(planner, filesystem, store, execution_enabled=False)
    bridge = FileOrganizationProductBridge(
        planner, executor, adapter, store=store, permissions=permissions,
        filesystem=filesystem, directory_registry=registry,
    )
    search = FileSearchBridge(adapter, None)
    bridge.bindSearchBridge(search)
    assert filesystem.verify_calls == 1
    assert bridge.canRequestDirectoryGrant is True
    for _ in range(100):
        assert bridge.canRequestDirectoryGrant is True
    assert filesystem.verify_calls == 1

    spy = QSignalSpy(bridge.changed)
    search.changed.emit()
    assert spy.count() == 1
    assert filesystem.verify_calls == 2


def test_search_bridge_rebind_disconnects_old_signal_and_close_is_idempotent(test_root, make_store):
    _ensure_qt_app()
    store = make_store(test_root)
    permissions = FileOrganizationPermissions(store)
    adapter = _SearchAdapter()
    filesystem = _SyntheticFilesystem()
    planner = FileOrganizationPlanner(store, permissions, filesystem)
    executor = FileOrganizationExecutor(planner, filesystem, store, execution_enabled=False)
    bridge = FileOrganizationProductBridge(
        planner, executor, adapter, store=store, permissions=permissions,
        filesystem=filesystem,
    )
    first = FileSearchBridge(adapter, None)
    second = FileSearchBridge(adapter, None)
    bridge.bindSearchBridge(first)
    bridge.bindSearchBridge(second)
    spy = QSignalSpy(bridge.changed)
    first.changed.emit()
    assert spy.count() == 0
    second.changed.emit()
    assert spy.count() == 1
    bridge.bindSearchBridge(second)
    spy = QSignalSpy(bridge.changed)
    second.changed.emit()
    assert spy.count() == 1
    assert bridge.closeSidecar() is True
    assert bridge.closeSidecar() is True
    spy = QSignalSpy(bridge.changed)
    second.changed.emit()
    assert spy.count() == 0
    assert bridge.canRequestDirectoryGrant is False


_STARTUP_PROBE = r"""
from pathlib import Path
import json
import os
import runpy
import sqlite3
import sys

main_path = Path(sys.argv[1]).resolve(strict=True)
main_args = sys.argv[2:]
app_root = main_path.parent
repo_root = main_path.parents[2]
sys.path.insert(0, str(repo_root / "src"))
sys.path.insert(0, str(app_root))

from PySide6.QtCore import QTimer
from PySide6.QtGui import QGuiApplication
original_exec = QGuiApplication.exec
def bounded_exec(self):
    QTimer.singleShot(180, self.quit)
    return original_exec()
QGuiApplication.exec = bounded_exec

import workspace_core_bridge
import file_organization_product_bridge
state = {"bind_calls": 0, "instances": [], "workspace_close_calls": 0,
         "resource_checks": [], "error_type": None, "error": None, "exit_code": None}

original_init = file_organization_product_bridge.FileOrganizationProductBridge.__init__
def observed_init(self, *args, **kwargs):
    original_init(self, *args, **kwargs)
    state["instances"].append({"service_available": bool(self.serviceAvailable),
                               "execution_enabled": bool(self.executionEnabled)})
file_organization_product_bridge.FileOrganizationProductBridge.__init__ = observed_init

original_bind = file_organization_product_bridge.FileOrganizationProductBridge.bindSearchBridge
def observed_bind(self, search_bridge):
    state["bind_calls"] += 1
    state["bound_service_available"] = bool(self.serviceAvailable)
    state["bound_execution_enabled"] = bool(self.executionEnabled)
    state["search_adapter_matches"] = getattr(search_bridge, "adapter", None) is self._search_adapter
    if os.environ.get("TG01_INJECT_BIND_FAILURE") == "1":
        raise RuntimeError("TG01 synthetic bind failure")
    return original_bind(self, search_bridge)
file_organization_product_bridge.FileOrganizationProductBridge.bindSearchBridge = observed_bind

original_close = workspace_core_bridge.WorkspaceCoreBridge.close
def close_twice(self):
    first = original_close(self)
    state["workspace_close_calls"] += 1
    second = original_close(self)
    state["workspace_close_calls"] += 1
    return first if first is False else second
workspace_core_bridge.WorkspaceCoreBridge.close = close_twice

sys.argv = [str(main_path), *main_args]
try:
    runpy.run_path(str(main_path), run_name="__main__")
    state["exit_code"] = 0
except SystemExit as exc:
    state["exit_code"] = int(exc.code or 0)
except BaseException as exc:
    state["exit_code"] = 1
    state["error_type"] = type(exc).__name__
    state["error"] = str(exc)

profile_root = Path(os.environ["LOCALAPPDATA"])
state["file_organization_sidecars"] = []
for sidecar in sorted(profile_root.rglob("file_organize_v1.sqlite3")):
    record = {"path": str(sidecar), "readable_after_shutdown": False, "rename_after_shutdown": False}
    try:
        connection = sqlite3.connect(sidecar.resolve().as_uri() + "?mode=ro", uri=True)
        connection.execute("PRAGMA schema_version").fetchone()
        connection.close()
        record["readable_after_shutdown"] = True
        moved = sidecar.with_name(sidecar.name + ".tg01-probe-move")
        os.replace(sidecar, moved)
        os.replace(moved, sidecar)
        record["rename_after_shutdown"] = True
    except BaseException as exc:
        record["error"] = type(exc).__name__ + ": " + str(exc)
    state["file_organization_sidecars"].append(record)

print("TG01_STARTUP_PROBE=" + json.dumps(state, ensure_ascii=False, sort_keys=True))
"""


def _run_product_startup_probe(test_root: Path, args: tuple[str, ...], *, fail_bind: bool = False):
    run_root = test_root / ("startup-" + uuid.uuid4().hex)
    run_root.mkdir()
    secure_temp_root = Path(os.environ.get("TEMP") or os.environ["LOCALAPPDATA"]).resolve(strict=True)
    app_runtime_root = secure_temp_root / ("tg" + uuid.uuid4().hex[:16])
    app_runtime_root.mkdir()
    profile = app_runtime_root / "p"
    roaming = profile / "AppData" / "Roaming"
    local = profile / "AppData" / "Local"
    temporary = app_runtime_root / "t"
    for directory in (profile, roaming, local, temporary):
        directory.mkdir(parents=True, exist_ok=True)
    environment = os.environ.copy()
    for name in tuple(environment):
        if name.startswith("ZD_FO_") or name.startswith("ZD_TG01_") or name == "ZD_PRODUCT_REPO":
            environment.pop(name, None)
    environment.update({
        "USERPROFILE": str(profile), "HOME": str(profile),
        "APPDATA": str(roaming), "LOCALAPPDATA": str(local),
        "TEMP": str(temporary), "TMP": str(temporary),
        "QT_QPA_PLATFORM": "offscreen", "QT_QUICK_BACKEND": "software",
        "QML_DISABLE_DISK_CACHE": "1",
    })
    if fail_bind:
        environment["TG01_INJECT_BIND_FAILURE"] = "1"
    else:
        environment.pop("TG01_INJECT_BIND_FAILURE", None)
    completed = subprocess.run(
        [sys.executable, "-c", _STARTUP_PROBE, str(APP_ROOT / "main.py"), *args],
        cwd=str(APP_ROOT), env=environment, capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=45, shell=False,
    )
    marker = "TG01_STARTUP_PROBE="
    rows = [line[len(marker):] for line in completed.stdout.splitlines() if line.startswith(marker)]
    assert len(rows) == 1, (
        f"product startup probe did not emit exactly one result; rc={completed.returncode}; "
        f"stdout={completed.stdout[-2000:]}; stderr={completed.stderr[-3000:]}"
    )
    result = json.loads(rows[0])
    result["process_returncode"] = completed.returncode
    result["stdout"] = completed.stdout
    result["stderr"] = completed.stderr
    result["profile_root"] = str(profile)
    result["isolated_temp_root"] = str(temporary)
    result["isolated_runtime_root"] = str(app_runtime_root)
    result["arguments"] = list(args)
    result["injected_bind_failure"] = fail_bind
    result_path = run_root / "startup_probe_result.json"
    result["evidence_path"] = str(result_path)
    result_path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return result


@pytest.mark.parametrize(("args", "expected_bind_calls", "expected_sidecars"), [
    ((), 1, 1),
    (("--demo-shell",), 0, 0),
    (("--dev-isolated-db", "--dev-file-lab"), 0, 0),
])
def test_main_startup_binds_only_a_live_organization_service_and_keeps_execution_closed(
        test_root, args, expected_bind_calls, expected_sidecars):
    result = _run_product_startup_probe(test_root, args)
    assert result["process_returncode"] == 0
    assert result["exit_code"] == 0, result
    assert result["error"] is None
    assert result["bind_calls"] == expected_bind_calls
    assert all(not item["execution_enabled"] for item in result["instances"])
    assert len(result["file_organization_sidecars"]) == expected_sidecars
    assert all(item["readable_after_shutdown"] and item["rename_after_shutdown"]
               for item in result["file_organization_sidecars"])
    assert result["workspace_close_calls"] >= 2
    if expected_bind_calls:
        assert result["bound_service_available"] is True
        assert result["bound_execution_enabled"] is False
        assert result["search_adapter_matches"] is True


def test_main_binding_failure_preserves_error_and_releases_sidecar_and_workspace_handles(test_root):
    result = _run_product_startup_probe(test_root, (), fail_bind=True)
    assert result["process_returncode"] == 0
    assert result["exit_code"] == 1, result
    assert result["error_type"] == "RuntimeError", result
    assert result["error"] == "TG01 synthetic bind failure", result
    assert result["bind_calls"] == 1
    assert result["bound_service_available"] is True
    assert result["bound_execution_enabled"] is False
    assert result["workspace_close_calls"] == 2
    assert len(result["file_organization_sidecars"]) == 1
    assert result["file_organization_sidecars"][0]["readable_after_shutdown"] is True
    assert result["file_organization_sidecars"][0]["rename_after_shutdown"] is True
