"""Synthetic-only product assembly contract tests (14 approved nodes)."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
import json
import os
import uuid

import pytest
from PySide6.QtCore import QObject, Signal, QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine, QQmlExpression
from PySide6.QtTest import QSignalSpy

from domain.file_organization_executor import FileOrganizationExecutor
from domain.file_organization_permissions import FileOrganizationPermissions
from domain.file_organization_plan import FileOrganizationPlanner
from domain.file_organization_store import FileOrganizationStore, PROCESS_INSTANCE
from domain.file_organization_windows import (
    DirectoryEntry, FileIdentity, VerifiedDirectory, _VERIFIED_DIRECTORY_TOKEN,
)
from file_organization_product_bridge import (
    FileOrganizationProductBridge, create_file_organization_service,
)
from file_search_bridge import FileSearchBridge
from file_rename_preview_bridge import FileRenamePreviewBridge
from file_task_history_bridge import FileTaskHistoryBridge


APP_ROOT = Path(__file__).resolve().parents[2]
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
            # Synthetic owner identity mirrors the executor's persisted claim.
            connection.execute(
                "INSERT INTO organize_execution_owners VALUES (?,?,?)",
                (plan_id, PROCESS_INSTANCE, os.getpid()),
            )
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
    observation = bridge.inspectRecoveryWithConsent(plan_id, True)
    assert observation["ok"] is True
    assert observation["outcome"] == "observed_no_effect"
    result = bridge.confirmLimitedRecovery(
        plan_id, observation["review_token"], "maintain_block", True, False, ""
    )
    assert result["ok"] is True
    assert result["filesystem_changed"] is False
    plan = store.query("SELECT state FROM organize_plans WHERE plan_id=?", (plan_id,))[0]
    item = store.query("SELECT state FROM organize_plan_items WHERE item_id=?", (item_id,))[0]
    audit = store.query(
        "SELECT actor_kind,action,decision,details_json FROM organize_audit WHERE plan_id=?",
        (plan_id,),
    )
    assert plan["state"] == "unknown"
    assert item["state"] == "unknown"
    assert [(row["actor_kind"], row["action"], row["decision"]) for row in audit] == [
        ("recovery_reviewer", "recovery_inspect_granted", "granted"),
        ("recovery_reviewer", "recovery_review_confirmed", "maintain_block"),
    ]
    details = json.loads(audit[-1]["details_json"])
    assert details["automatic_retry"] is False
    assert details["files_changed"] is False


def test_recovery_confirmation_accepts_only_observed_no_effect_facts(
    recovery_services, seed_plan_factory, seed_item_factory,
):
    store, permissions, source, destination = recovery_services
    bridge, plans, _filesystem = _new_recovery_bridge(
        store, permissions, source, destination, seed_plan_factory, seed_item_factory,
    )
    plan_id, item_id = plans[0]
    observation = bridge.inspectRecoveryWithConsent(plan_id, True)
    assert observation["ok"] is True
    assert observation["outcome"] == "observed_no_effect"
    result = bridge.confirmLimitedRecovery(
        plan_id, observation["review_token"], "accept_observed_facts", True, False, ""
    )
    assert result["ok"] is True
    assert bridge.profileRecoveryBlocked is False
    plan = store.query("SELECT state FROM organize_plans WHERE plan_id=?", (plan_id,))[0]
    item = store.query("SELECT state FROM organize_plan_items WHERE item_id=?", (item_id,))[0]
    audit = store.query(
        "SELECT actor_kind,action,decision,details_json FROM organize_audit WHERE plan_id=?",
        (plan_id,),
    )
    assert plan["state"] == "failed"
    assert item["state"] == "failed_no_effect"
    confirmations = [row for row in audit if row["action"] == "recovery_review_confirmed"]
    assert len(confirmations) == 1 and confirmations[0]["actor_kind"] == "recovery_reviewer"
    details = json.loads(confirmations[0]["details_json"])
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
    observation = bridge.inspectRecoveryWithConsent(plan_id, True)
    assert observation["ok"] is True
    cancelled = bridge.cancelLimitedRecovery(
        observation["review_token"], observation["recovery_grant_id"]
    )
    assert cancelled is True
    assert store.query(
        "SELECT audit_id FROM organize_audit WHERE plan_id=? AND action='recovery_review_confirmed'",
        (plan_id,),
    ) == []
    declined = bridge.confirmLimitedRecovery(
        plan_id, observation["review_token"], "maintain_block", True, False, ""
    )
    assert declined["ok"] is False
    assert store.query("SELECT state FROM organize_plans WHERE plan_id=?", (plan_id,))[0][0] == "unknown"

    stale_observation = bridge.inspectRecoveryWithConsent(plan_id, True)
    assert stale_observation["ok"] is True
    with store.transaction() as connection:
        connection.execute(
            "UPDATE organize_plan_items SET side_effect_code='intent_recorded' WHERE item_id=?",
            (item_id,),
        )
    stale = bridge.confirmLimitedRecovery(
        plan_id, stale_observation["review_token"], "maintain_block", True, False, ""
    )
    assert stale["ok"] is False
    assert store.query(
        "SELECT audit_id FROM organize_audit WHERE plan_id=? AND action='recovery_review_confirmed'",
        (plan_id,),
    ) == []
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
    observation = bridge.inspectRecoveryWithConsent(plans[0][0], True)
    assert observation["ok"] is True
    result = bridge.confirmLimitedRecovery(
        plans[0][0], observation["review_token"], "accept_observed_facts", True, False, ""
    )
    assert result["ok"] is True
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
    assert raw["planStateLabel"] == "结果尚未确认"
    assert raw["reason"] == "请先授权一次只读核查；软件不会自动处理文件。"
    assert "outcome" not in raw
    assert "unknown" not in raw["planStateLabel"]

    observed = bridge.inspectRecoveryWithConsent(plans[0][0], True)
    assert observed["ok"] is True
    assert observed["outcome"] == "observed_no_effect"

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
    context.setContextProperty("pageUnderTest", root)
    root.setProperty("width", 900)
    root.setProperty("height", 650)
    app.processEvents()
    bridge.refreshRecovery()
    app.processEvents()
    app.processEvents()
    label_expression = QQmlExpression(
        engine.rootContext(), root,
        '"待人工核验 · " + fileOrganization.recoveryObservations[0].planStateLabel '
        '+ " · 观察结果无法识别，需人工核验 · " + fileOrganization.recoveryObservations[0].reason',
    )
    rendered_label, evaluation_error = label_expression.evaluate()
    assert not label_expression.hasError(), label_expression.error().toString()
    assert evaluation_error is False
    assert rendered_label == (
        "待人工核验 · 结果尚未确认 · 观察结果无法识别，需人工核验 · "
        "请先授权一次只读核查；软件不会自动处理文件。"
    )
    root.setProperty("limitedReview", observed)
    outcome_expression = QQmlExpression(
        engine.rootContext(), root,
        'pageUnderTest.recoveryOutcomeText(pageUnderTest.limitedReview.items[0])',
    )
    rendered_outcome, outcome_error = outcome_expression.evaluate()
    assert not outcome_expression.hasError(), outcome_expression.error().toString()
    assert outcome_error is False
    assert rendered_outcome == "来源仍在，未发现目标文件"
    repeater_models = [child.property("model") for child in root.findChildren(QObject)
                       if "Repeater" in child.metaObject().className()]
    assert any(model == bridge.recoveryObservations for model in repeater_models)
    qml_source = FILES_PAGE.read_text(encoding="utf-8")
    assert "modelData.planStateLabel" in qml_source
    assert "modelData.outcomeLabel || \"观察结果无法识别，需人工核验\"" in qml_source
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
