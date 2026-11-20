"""APP-CORE02 regression tests for the application launch preview safety gates."""
from __future__ import annotations

import os
from pathlib import Path
import sqlite3
import sys

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

APP_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = APP_ROOT.parents[1]
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))
if str(REPOSITORY_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT / "src"))

from domain.application_catalog import ApplicationCatalogAdapter
from domain.application_launch_preview import ApplicationLaunchPreviewAdapter
from application_catalog_bridge import ApplicationCatalogBridge
from application_launch_preview_bridge import ApplicationLaunchPreviewBridge
from shell_bridge import ShellBridge
from workspace_core_bridge import create_isolated_bridge


def _lab():
    core = create_isolated_bridge(REPOSITORY_ROOT)
    try:
        adapter = ApplicationCatalogAdapter(core.tasks, isolated_root=core.isolated_root)
    except Exception:
        core.close()
        raise
    adapter.set_page_active(True)
    return core, adapter


def _row(adapter, label: str):
    return next(item for item in adapter.candidates if item["location_label"] == label)


def _register(adapter, label: str) -> None:
    row = _row(adapter, label)
    assert adapter.prepare_action(row["token"], "register")
    assert adapter.confirm_action(adapter.preview["token"])


def _app_lab(*, execution_consumers=()):
    core, catalog = _lab()
    adapter = ApplicationLaunchPreviewAdapter(
        core.tasks, catalog, execution_consumers=tuple(execution_consumers),
    )
    bridge = ApplicationLaunchPreviewBridge(adapter)
    bridge.setPageActive(True)
    return core, catalog, adapter, bridge


def _task_counts(store):
    return {
        table: int(store.connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
        for table in ("tasks", "task_events", "permission_audit")
    }


def _independent_task_counts(core):
    connection = sqlite3.connect(str(core.isolated_database_path))
    try:
        connection.execute("PRAGMA query_only = ON")
        return {
            table: int(connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
            for table in ("tasks", "task_events", "permission_audit")
        }
    finally:
        connection.close()


def _task_for(store, target_id: int):
    return store.connection.execute(
        "SELECT * FROM tasks WHERE target_id = ? ORDER BY created_at_utc DESC, task_id DESC LIMIT 1",
        (target_id,),
    ).fetchone()


def test_red_database_path_drift_never_reaches_v1_identity_inspection(tmp_path, monkeypatch):
    """A cross-connection forged DB path is rejected before any V1 inspection."""
    import super_brain.applications as applications

    core, adapter = _lab()
    try:
        _register(adapter, "合成目录 A")
        row = _row(adapter, "合成目录 A")
        target = core.tasks.store.connection.execute(
            "SELECT id FROM application_targets WHERE canonical_path = ?",
            (adapter._candidates["same_a"].canonical,),
        ).fetchone()
        sentinel = tmp_path / "outside-synthetic-sentinel.exe"
        sentinel.write_bytes(b"test-only sentinel; never a runnable executable\n")
        external = sqlite3.connect(core.tasks.store.database_path)
        try:
            with pytest.raises(sqlite3.IntegrityError, match="identity is immutable"):
                external.execute(
                    "UPDATE application_targets SET executable_path = ? WHERE id = ?",
                    (str(sentinel), int(target["id"])),
                )
                external.commit()
        finally:
            external.close()

        visited: list[str] = []
        original = applications.inspect_executable

        def tracking_inspect(value):
            visited.append(os.path.normcase(os.path.abspath(str(value))))
            if Path(value) == sentinel:
                raise AssertionError("V1 must not inspect the out-of-fixture sentinel")
            return original(value)

        monkeypatch.setattr(applications, "inspect_executable", tracking_inspect)
        adapter.refresh()
        # A correct implementation reports path/identity conflict and blocks preview.
        assert os.path.normcase(os.path.abspath(str(sentinel))) not in visited
        current = _row(adapter, "合成目录 A")
        assert current.get("registered") is True
        assert current.get("can_launch_preview") is True
    finally:
        adapter.close()
        core.close()


def test_red_app_confirmation_requires_opaque_preview_token():
    core, adapter = _lab()
    try:
        row = _row(adapter, "合成目录 A")
        assert adapter.prepare_action(row["token"], "register")
        token = adapter.preview.get("token", "")
        assert isinstance(token, str) and len(token) >= 24
        assert adapter.confirm_action("wrong-preview-token") is False
        assert adapter.preview_open
        assert adapter.cancel_preview("wrong-preview-token") is False
        assert adapter.preview_open
        assert adapter.cancel_preview(token) is True
    finally:
        adapter.close()
        core.close()


def test_red_unregistered_target_snapshot_keeps_real_global_audit_watermark():
    core, adapter = _lab()
    try:
        global_max = int(core.tasks.store.connection.execute(
            "SELECT COALESCE(MAX(id), 0) FROM permission_audit"
        ).fetchone()[0])
        assert global_max > 0  # The synthetic disabled fixture has real V1 audit facts.
        facts = adapter._facts("same_a")
        assert not facts["target_rows"]
        assert facts["audit_max"] == global_max
    finally:
        adapter.close()
        core.close()


@pytest.mark.parametrize("drift", ["executable", "canonical", "alias", "identity"])
def test_registered_target_drift_is_blocked_by_database_guard_before_v1(drift, monkeypatch):
    core, adapter = _lab()
    try:
        _register(adapter, "合成目录 A")
        candidate = adapter._candidates["same_a"]
        target = core.tasks.store.connection.execute(
            "SELECT id, executable_path, canonical_path, file_identity_json FROM application_targets WHERE canonical_path = ?",
            (candidate.canonical,),
        ).fetchone()
        target_id = int(target["id"])
        if drift == "executable":
            other = adapter._candidates["same_b"]
            sql, value = "UPDATE application_targets SET executable_path = ? WHERE id = ?", str(other.path)
        elif drift == "canonical":
            sql, value = "UPDATE application_targets SET canonical_path = ? WHERE id = ?", str(adapter._fixture_root / "changed-canonical.exe")
        elif drift == "alias":
            sql, value = "UPDATE application_targets SET canonical_path = ? WHERE id = ?", candidate.canonical.replace("\\", "\\\\")
        else:
            identity = adapter._decode_identity(target["file_identity_json"])
            assert identity
            first_key = next(iter(identity))
            identity[first_key] = int(identity[first_key]) + 1
            sql, value = "UPDATE application_targets SET file_identity_json = ? WHERE id = ?", __import__("json").dumps(identity, sort_keys=True)
        external = sqlite3.connect(core.tasks.store.database_path)
        try:
            with pytest.raises(sqlite3.IntegrityError, match="identity is immutable"):
                external.execute(sql, (value, target_id))
                external.commit()
        finally:
            external.close()

        original_check = core.tasks.permissions.check_application_launch
        inspected_ids = []

        def track_check(skill, checked_target_id):
            inspected_ids.append(int(checked_target_id))
            assert int(checked_target_id) == target_id, "only the unchanged allowlisted target may reach V1"
            return original_check(skill, checked_target_id)

        monkeypatch.setattr(core.tasks.permissions, "check_application_launch", track_check)
        adapter.refresh()
        row = _row(adapter, "合成目录 A")
        assert row["registered"] is True
        assert row["can_launch_preview"] is True
        assert inspected_ids and set(inspected_ids) == {target_id}
    finally:
        adapter.close()
        core.close()


def test_registration_requires_the_returned_target_id_and_matching_new_audit(monkeypatch):
    core, adapter = _lab()
    try:
        candidate = _row(adapter, "合成目录 A")
        assert adapter.prepare_action(candidate["token"], "register")
        token = str(adapter.preview["token"])
        original_register = core.tasks.register_application

        def wrong_target_audit(path):
            target_id = int(original_register(path))
            other = core.tasks.store.connection.execute(
                "SELECT id FROM application_targets WHERE id <> ? ORDER BY id LIMIT 1",
                (target_id,),
            ).fetchone()
            assert other is not None
            with core.tasks.store.connection:
                core.tasks.store.connection.execute(
                    "UPDATE permission_audit SET target_id = ? WHERE target_id = ? AND action = 'application_registered'",
                    (int(other["id"]), target_id),
                )
            return target_id

        monkeypatch.setattr(core.tasks, "register_application", wrong_target_audit)
        assert not adapter.confirm_action(token)
        assert "结果不确定" in adapter.status
        assert core.tasks.store.connection.execute(
            "SELECT 1 FROM application_targets WHERE canonical_path = ?",
            (adapter._candidates["same_a"].canonical,),
        ).fetchone() is not None
    finally:
        adapter.close()
        core.close()


def test_v1_preview_creates_exact_isolated_task_and_cancel_is_readable_without_history_writes(monkeypatch):
    core, catalog, preview, bridge = _app_lab()
    try:
        _register(catalog, "合成目录 A")
        candidate = _row(catalog, "合成目录 A")
        target = core.tasks.store.connection.execute(
            "SELECT id FROM application_targets WHERE canonical_path = ?",
            (catalog._candidates["same_a"].canonical,),
        ).fetchone()
        target_id = int(target["id"])
        monkeypatch.setattr(core.tasks, "execute_launch_request", lambda *a, **k: pytest.fail("execution request must not be consumed"))
        monkeypatch.setattr(core.tasks.permissions, "claim_application_launch", lambda *a, **k: pytest.fail("authorization must not be claimed"))

        before = _task_counts(core.tasks.store)
        assert preview.prepare_preview(candidate["token"])
        task_id = str(preview._preview["task_id"])
        task = core.tasks.store.get_task(task_id)
        assert task is not None
        assert task["skill_id"] == "app.launch" and int(task["target_id"]) == target_id
        assert task["origin"] == "user" and task["status"] == "awaiting_authorization"
        assert task["authorization_decision"] == "pending"
        assert task["execution_attempted_at_utc"] is None
        assert _task_counts(core.tasks.store)["tasks"] == before["tasks"] + 1
        assert preview.preview["target_name"] == "同名样例.exe"
        assert preview.preview["target_location"] == "合成目录 A"
        exposed = repr(preview.preview) + repr(preview.history)
        for forbidden in (str(core.isolated_root), task_id, str(task["target_path"]), "details_json"):
            assert forbidden not in exposed

        before_history = _task_counts(core.tasks.store)
        independent_before_history = _independent_task_counts(core)
        changes_before_history = core.tasks.store.connection.total_changes
        bridge.refreshHistory()
        assert _task_counts(core.tasks.store) == before_history
        assert _independent_task_counts(core) == independent_before_history
        assert core.tasks.store.connection.total_changes == changes_before_history
        assert preview.history and preview.history[0]["status_text"] == "等待授权；尚未确认"

        token = str(preview.preview["token"])
        assert preview.cancel_preview(token)
        final = core.tasks.store.get_task(task_id)
        assert final["status"] == "cancelled" and final["authorization_decision"] == "denied"
        assert final["execution_attempted_at_utc"] is None
        audit = core.tasks.store.connection.execute(
            "SELECT action, decision, target_id, skill_id, permission FROM permission_audit WHERE task_id = ? ORDER BY id",
            (task_id,),
        ).fetchall()
        assert [(r["action"], r["decision"]) for r in audit] == [
            ("preflight", "awaiting_user_confirmation"), ("user_cancel", "denied"),
        ]
        assert all(int(r["target_id"]) == target_id for r in audit)
        assert all(r["skill_id"] == "app.launch" and r["permission"] == "application.launch" for r in audit)
        assert preview.history[0]["status_text"] == "已取消；未授权且未尝试执行"
    finally:
        preview.close()
        catalog.close()
        core.close()


def test_v1_prepare_exception_after_commit_cancels_only_preallocated_task(monkeypatch):
    core, catalog, preview, _bridge = _app_lab()
    try:
        _register(catalog, "合成目录 A")
        candidate = _row(catalog, "合成目录 A")
        original_prepare = core.tasks.prepare_launch
        seen_task_ids = []

        def commit_then_raise(command, target_id, *, task_id):
            seen_task_ids.append(str(task_id))
            original_prepare(command, target_id, task_id=task_id)
            raise RuntimeError("synthetic post-commit notification failure")

        monkeypatch.setattr(core.tasks, "prepare_launch", commit_then_raise)
        before = _task_counts(core.tasks.store)
        assert not preview.prepare_preview(candidate["token"])
        assert len(seen_task_ids) == 1
        task_id = seen_task_ids[0]
        row = core.tasks.store.get_task(task_id)
        assert row is not None and row["status"] == "cancelled"
        assert row["execution_attempted_at_utc"] is None
        assert core.tasks.store.connection.execute(
            "SELECT COUNT(*) FROM tasks WHERE task_id = ?", (task_id,),
        ).fetchone()[0] == 1
        assert _task_counts(core.tasks.store)["tasks"] == before["tasks"] + 1
        assert not preview.recovery_available
        assert not preview.preview_open
    finally:
        preview.close()
        catalog.close()
        core.close()


def test_affirmative_isolated_drill_uses_v1_approval_then_cancels_without_execution(monkeypatch):
    import super_brain.tasking as v1_tasking
    from super_brain.launcher import WindowsApplicationLauncher

    core, catalog, preview, _bridge = _app_lab()
    try:
        _register(catalog, "合成目录 A")
        candidate = _row(catalog, "合成目录 A")
        task_id = None
        monkeypatch.setattr(core.tasks, "execute_launch_request", lambda *a, **k: pytest.fail("execution request must not be consumed"))
        monkeypatch.setattr(core.tasks.permissions, "claim_application_launch", lambda *a, **k: pytest.fail("authorization must not be claimed"))
        monkeypatch.setattr(v1_tasking, "execute_application_launch_and_audit", lambda *a, **k: pytest.fail("launch helper must not run"))
        monkeypatch.setattr(WindowsApplicationLauncher, "launch", lambda *a, **k: pytest.fail("launcher must not run"))
        assert preview.drill_available
        assert preview.prepare_preview(candidate["token"])
        task_id = str(preview._preview["task_id"])
        old_token = str(preview.preview["token"])
        assert preview.preview["warning_required"] is True  # No synthetic device sample is fabricated.
        assert not preview.confirm_authorization_drill(old_token, False)
        assert core.tasks.store.get_task(task_id)["authorization_decision"] == "pending"
        assert not core.tasks.store.connection.execute(
            "SELECT 1 FROM permission_audit WHERE task_id = ? AND action = 'user_confirmation'",
            (task_id,),
        ).fetchone()

        assert preview.confirm_authorization_drill(old_token, True)
        task = core.tasks.store.get_task(task_id)
        assert task["status"] == "cancelled"
        assert task["authorization_decision"] == "denied"
        assert task["execution_attempted_at_utc"] is None
        facts = core.tasks.store.connection.execute(
            "SELECT action, decision FROM permission_audit WHERE task_id = ? ORDER BY id",
            (task_id,),
        ).fetchall()
        assert [(r["action"], r["decision"]) for r in facts] == [
            ("preflight", "awaiting_user_confirmation"),
            ("user_confirmation", "approved"),
            ("user_cancel", "denied"),
        ]
        assert preview.history[0]["status_text"] == "授权演练已记录；未尝试执行，任务已取消"
    finally:
        preview.close()
        catalog.close()
        core.close()


def test_expired_launch_confirmation_cancels_without_approval_or_retry():
    core, catalog, preview, _bridge = _app_lab()
    try:
        _register(catalog, "合成目录 A")
        candidate = _row(catalog, "合成目录 A")
        assert preview.prepare_preview(candidate["token"])
        task_id, token = str(preview._preview["task_id"]), str(preview.preview["token"])
        preview._preview["expires_at"] = 0
        assert not preview.confirm_authorization_drill(token, True)
        row = core.tasks.store.get_task(task_id)
        assert row["status"] == "cancelled" and row["execution_attempted_at_utc"] is None
        assert not core.tasks.store.connection.execute(
            "SELECT 1 FROM permission_audit WHERE task_id = ? AND action = 'user_confirmation'",
            (task_id,),
        ).fetchone()
        assert not preview.preview_open and not preview.recovery_available
    finally:
        preview.close()
        catalog.close()
        core.close()


def test_approval_postcommit_exception_requires_exact_recovery_and_never_executes(monkeypatch):
    core, catalog, preview, _bridge = _app_lab()
    try:
        _register(catalog, "合成目录 A")
        candidate = _row(catalog, "合成目录 A")
        assert preview.prepare_preview(candidate["token"])
        task_id, token = str(preview._preview["task_id"]), str(preview.preview["token"])
        original_approve = core.tasks.approve_launch

        def approve_then_raise(*args, **kwargs):
            original_approve(*args, **kwargs)
            raise RuntimeError("synthetic approval notification failure")

        monkeypatch.setattr(core.tasks, "approve_launch", approve_then_raise)
        assert not preview.confirm_authorization_drill(token, True)
        row = core.tasks.store.get_task(task_id)
        assert row["status"] == "pending"
        assert row["execution_attempted_at_utc"] is None
        assert preview.recovery_available and not preview.preview_open
        assert core.tasks.store.connection.execute(
            "SELECT decision FROM permission_audit WHERE task_id = ? AND action = 'user_confirmation'",
            (task_id,),
        ).fetchone()[0] == "approved"

        monkeypatch.setattr(core.tasks, "approve_launch", original_approve)
        assert preview.recover_cancellation()
        final = core.tasks.store.get_task(task_id)
        assert final["status"] == "cancelled" and final["execution_attempted_at_utc"] is None
        assert not preview.recovery_available
        facts = core.tasks.store.connection.execute(
            "SELECT action, decision FROM permission_audit WHERE task_id = ? ORDER BY id",
            (task_id,),
        ).fetchall()
        assert [(row["action"], row["decision"]) for row in facts] == [
            ("preflight", "awaiting_user_confirmation"),
            ("user_confirmation", "approved"),
            ("user_cancel", "denied"),
        ]
    finally:
        preview.close()
        catalog.close()
        core.close()


def test_target_file_identity_change_invalidates_confirmation_and_cancels_without_approval():
    core, catalog, preview, _bridge = _app_lab()
    try:
        _register(catalog, "合成目录 A")
        candidate = _row(catalog, "合成目录 A")
        assert preview.prepare_preview(candidate["token"])
        task_id, token = str(preview._preview["task_id"]), str(preview.preview["token"])
        path = catalog._candidates["same_a"].path
        path.write_bytes(b"synthetic identity replacement; still not a runnable executable\n")
        assert not preview.confirm_authorization_drill(token, True)
        task = core.tasks.store.get_task(task_id)
        assert task["status"] == "cancelled" and task["execution_attempted_at_utc"] is None
        assert not core.tasks.store.connection.execute(
            "SELECT 1 FROM permission_audit WHERE task_id = ? AND action = 'user_confirmation'",
            (task_id,),
        ).fetchone()
        assert not preview.preview_open
    finally:
        preview.close()
        catalog.close()
        core.close()


def test_authorization_drift_before_confirmation_terminates_exact_unattempted_task():
    core, catalog, preview, _bridge = _app_lab()
    try:
        _register(catalog, "合成目录 A")
        candidate = _row(catalog, "合成目录 A")
        assert preview.prepare_preview(candidate["token"])
        task_id, token = str(preview._preview["task_id"]), str(preview.preview["token"])
        target_id = int(preview._preview["target_id"])
        before = _task_counts(core.tasks.store)
        with core.tasks.store.connection:
            core.tasks.store.connection.execute(
                "UPDATE permission_grants SET enabled = 0 WHERE target_id = ? AND skill_id = 'app.launch'",
                (target_id,),
            )
        assert not preview.confirm_authorization_drill(token, True)
        row = core.tasks.store.get_task(task_id)
        assert row["status"] == "cancelled" and row["execution_attempted_at_utc"] is None
        assert not core.tasks.store.connection.execute(
            "SELECT 1 FROM permission_audit WHERE task_id = ? AND action = 'user_confirmation'",
            (task_id,),
        ).fetchone()
        assert _task_counts(core.tasks.store)["tasks"] == before["tasks"]
        assert not preview.preview_open
    finally:
        preview.close()
        catalog.close()
        core.close()


def test_resource_state_change_rotates_confirmation_without_silent_approval(monkeypatch):
    from super_brain.resource_policy import DeviceHealthSnapshot

    core, catalog, preview, _bridge = _app_lab()
    try:
        _register(catalog, "合成目录 A")
        candidate = _row(catalog, "合成目录 A")
        assert preview.prepare_preview(candidate["token"])
        task_id = str(preview._preview["task_id"])
        old_token = str(preview.preview["token"])
        monkeypatch.setattr(
            core.tasks.device_status, "current",
            lambda: DeviceHealthSnapshot("severe", None, None, "synthetic resource-state change"),
        )
        assert not preview.confirm_authorization_drill(old_token, True)
        assert preview.preview_open and not preview.confirmation_open
        assert str(preview.preview["token"]) != old_token
        assert preview.preview["reconfirm_required"] is True
        assert core.tasks.store.get_task(task_id)["authorization_decision"] == "pending"
        assert not core.tasks.store.connection.execute(
            "SELECT 1 FROM permission_audit WHERE task_id = ? AND action = 'user_confirmation'",
            (task_id,),
        ).fetchone()
        assert preview.confirm_authorization_drill(str(preview.preview["token"]), True)
    finally:
        preview.close()
        catalog.close()
        core.close()


def test_old_launch_preview_token_cannot_confirm_or_cancel_a_new_target_task():
    core, catalog, preview, _bridge = _app_lab()
    try:
        _register(catalog, "合成目录 A")
        _register(catalog, "合成目录 B")
        candidate_a = _row(catalog, "合成目录 A")
        assert preview.prepare_preview(candidate_a["token"])
        task_a, token_a = str(preview._preview["task_id"]), str(preview.preview["token"])
        assert preview.cancel_preview(token_a)

        candidate_b = _row(catalog, "合成目录 B")
        assert preview.prepare_preview(candidate_b["token"])
        task_b, token_b = str(preview._preview["task_id"]), str(preview.preview["token"])
        assert token_a != token_b and task_a != task_b
        assert not preview.confirm_authorization_drill(token_a, True)
        assert not preview.cancel_preview(token_a)
        assert preview.preview_open and preview.preview["token"] == token_b
        row_b = core.tasks.store.get_task(task_b)
        assert row_b["status"] == "awaiting_authorization"
        assert row_b["authorization_decision"] == "pending"
        assert not core.tasks.store.connection.execute(
            "SELECT 1 FROM permission_audit WHERE task_id = ? AND action IN ('user_confirmation','user_cancel')",
            (task_b,),
        ).fetchone()
        assert preview.cancel_preview(token_b)
    finally:
        preview.close()
        catalog.close()
        core.close()


@pytest.mark.parametrize("stale_action", ["dismiss", "cancel", "confirm"])
def test_stale_launch_dialog_event_cannot_change_replacement_confirmation(stale_action):
    core, catalog, preview, bridge = _app_lab()
    try:
        _register(catalog, "合成目录 A")
        _register(catalog, "合成目录 B")
        candidate_a = _row(catalog, "合成目录 A")
        candidate_b = _row(catalog, "合成目录 B")
        assert preview.prepare_preview(candidate_a["token"])
        token_a = str(preview.preview["token"])
        assert preview.cancel_preview(token_a)
        assert catalog.select_candidate(candidate_b["token"])
        candidate_b = _row(catalog, "合成目录 B")
        assert preview.prepare_preview(candidate_b["token"])
        token_b = str(preview.preview["token"])
        task_b = str(preview._preview["task_id"])
        before = _task_counts(core.tasks.store)

        if stale_action == "dismiss":
            bridge.dismissConfirmation(token_a)
        elif stale_action == "cancel":
            bridge.cancelPreview(token_a)
        else:
            bridge.confirmAuthorizationDrill(token_a, True)

        assert preview.preview_open and preview.preview["token"] == token_b
        assert bridge.confirmationVisible
        assert core.tasks.store.get_task(task_b)["status"] == "awaiting_authorization"
        assert _task_counts(core.tasks.store) == before
    finally:
        preview.close()
        catalog.close()
        core.close()


@pytest.mark.parametrize("stale_action", ["dismiss", "cancel", "confirm"])
def test_stale_catalog_dialog_event_cannot_change_replacement_confirmation(stale_action):
    core, catalog = _lab()
    bridge = ApplicationCatalogBridge(catalog)
    bridge.setPageActive(True)
    try:
        _register(catalog, "合成目录 A")
        _register(catalog, "合成目录 B")
        candidate_a = _row(catalog, "合成目录 A")
        candidate_b = _row(catalog, "合成目录 B")
        bridge.prepareAction(candidate_a["token"], "disable")
        token_a = str(bridge.preview["token"])
        bridge.cancelPreview(token_a)
        candidate_b = _row(catalog, "合成目录 B")
        bridge.prepareAction(candidate_b["token"], "disable")
        token_b = str(bridge.preview["token"])
        before = _task_counts(core.tasks.store)

        if stale_action == "dismiss":
            bridge.dismissConfirmation(token_a)
        elif stale_action == "cancel":
            bridge.cancelPreview(token_a)
        else:
            bridge.confirmAction(token_a)

        assert bridge.previewOpen and bridge.preview["token"] == token_b
        assert bridge.confirmationVisible
        assert _task_counts(core.tasks.store) == before
    finally:
        catalog.close()
        core.close()


def test_history_marks_wrong_target_audit_unknown_and_does_not_write():
    core, catalog, preview, bridge = _app_lab()
    try:
        _register(catalog, "合成目录 A")
        _register(catalog, "合成目录 B")
        candidate_a = _row(catalog, "合成目录 A")
        target_a = core.tasks.store.connection.execute(
            "SELECT id FROM application_targets WHERE canonical_path = ?",
            (catalog._candidates["same_a"].canonical,),
        ).fetchone()
        target_b = core.tasks.store.connection.execute(
            "SELECT id FROM application_targets WHERE canonical_path = ?",
            (catalog._candidates["same_b"].canonical,),
        ).fetchone()
        assert preview.prepare_preview(candidate_a["token"])
        task_id = str(preview._preview["task_id"])
        assert preview.cancel_preview(str(preview.preview["token"]))
        with core.tasks.store.connection:
            core.tasks.store.connection.execute(
                "UPDATE permission_audit SET target_id = ? WHERE task_id = ?",
                (int(target_b["id"]), task_id),
            )
        before = _task_counts(core.tasks.store)
        independent_before = _independent_task_counts(core)
        changes = core.tasks.store.connection.total_changes
        assert catalog.select_candidate(candidate_a["token"])
        bridge.refreshHistory()
        assert _task_counts(core.tasks.store) == before
        assert _independent_task_counts(core) == independent_before
        assert core.tasks.store.connection.total_changes == changes
        assert preview.history[0]["status_text"].startswith("未知")
        assert int(target_a["id"]) != int(target_b["id"])
    finally:
        preview.close()
        catalog.close()
        core.close()


def test_real_app_route_binds_preview_dialog_to_its_captured_target_token(monkeypatch):
    from PySide6.QtCore import QCoreApplication, QEvent, QObject
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlApplicationEngine
    from PySide6.QtQuickControls2 import QQuickStyle

    from command_nav_bridge import CommandNavigationBridge
    from device_core04_bridge import DeviceCore04Bridge
    from file_rename_preview_bridge import FileRenamePreviewBridge
    from file_search_bridge import FileSearchBridge
    from file_task_history_bridge import FileTaskHistoryBridge
    from plan_preview_bridge import PlanPreviewBridge
    from workspace_history_bridge import WorkspaceHistoryBridge

    QQuickStyle.setStyle("Basic")
    app = QGuiApplication.instance() or QGuiApplication([])
    core, catalog, preview, launch_bridge = _app_lab()
    catalog_bridge = ApplicationCatalogBridge(catalog)
    shell = ShellBridge(session_mode="isolated_applab")
    file_search = FileSearchBridge(None, shell)
    engine = QQmlApplicationEngine()
    try:
        context = engine.rootContext()
        for name, value in (
            ("shell", shell), ("workspaceCore", core),
            ("commandNav", CommandNavigationBridge(None, core, shell)),
            ("planPreview", PlanPreviewBridge(None)),
            ("workspaceHistory", WorkspaceHistoryBridge(None)),
            ("fileSearch", file_search),
            ("fileRenamePreview", FileRenamePreviewBridge(None, file_search, shell)),
            ("fileTaskHistory", FileTaskHistoryBridge(None, file_search)),
            ("deviceCore04", DeviceCore04Bridge(None)),
            ("appCatalog", catalog_bridge), ("appLaunchPreview", launch_bridge),
        ):
            context.setContextProperty(name, value)
        engine.load((APP_ROOT / "qml" / "App.qml").as_uri())
        assert engine.rootObjects(), "App.qml must load the actual application route."
        window = engine.rootObjects()[0]
        assert shell.navigate("apps")
        QCoreApplication.processEvents()
        page = window.findChild(QObject, "appsPage")
        assert page is not None
        assert page.findChild(QObject, "appLaunchPrepareButton") is not None
        assert page.findChild(QObject, "appLaunchHistoryCard") is not None

        candidate_a = _row(catalog, "合成目录 A")
        catalog_bridge.prepareAction(candidate_a["token"], "register")
        assert catalog_bridge.previewOpen
        catalog_bridge.confirmAction(catalog_bridge.preview["token"])
        QCoreApplication.processEvents()
        candidate_b = _row(catalog, "合成目录 B")
        catalog_bridge.prepareAction(candidate_b["token"], "register")
        assert catalog_bridge.previewOpen
        catalog_bridge.confirmAction(catalog_bridge.preview["token"])
        QCoreApplication.processEvents()
        candidate_a = _row(catalog, "合成目录 A")
        assert candidate_a["can_launch_preview"]
        import hashlib

        file_facts_before = {
            key: (candidate.path.name, candidate.path.stat().st_size,
                  candidate.path.stat().st_mtime_ns, hashlib.sha256(candidate.path.read_bytes()).hexdigest())
            for key, candidate in catalog._candidates.items()
        }
        path_a = catalog._candidates["same_a"].path

        launch_bridge.preparePreview(candidate_a["token"])
        assert preview.preview_open
        token_a = str(preview.preview["token"])
        QCoreApplication.processEvents()
        dialog = window.findChild(QObject, "appLaunchConfirmationDialog")
        assert dialog is not None
        assert str(dialog.property("openedToken")) == token_a
        public_preview = dict(dialog.property("openedPreview").toVariant())
        assert public_preview["target_name"] == "同名样例.exe"
        assert str(path_a) not in str(public_preview)
        task_a = str(preview._preview["task_id"])
        launch_bridge.cancelPreview(token_a)
        QCoreApplication.processEvents()
        assert core.tasks.store.get_task(task_a)["status"] == "cancelled"

        candidate_b = _row(catalog, "合成目录 B")
        assert preview.history and preview.history[0]["status_text"].startswith("已取消")
        before_selection_db = _independent_task_counts(core)
        catalog_bridge.selectCandidate(candidate_b["token"])
        QCoreApplication.processEvents()
        assert preview.history == []
        assert _independent_task_counts(core) == before_selection_db
        candidate_b = _row(catalog, "合成目录 B")
        launch_bridge.preparePreview(candidate_b["token"])
        assert preview.preview_open
        token_b = str(preview.preview["token"])
        task_b = str(preview._preview["task_id"])
        QCoreApplication.processEvents()
        assert token_b != token_a and task_b != task_a
        assert str(dialog.property("openedToken")) == token_b

        before_db = _task_counts(core.tasks.store)
        independent_before_db = _independent_task_counts(core)
        launch_bridge.cancelPreview(token_a)
        launch_bridge.confirmAuthorizationDrill(token_a, True)
        launch_bridge.dismissConfirmation(token_a)
        QCoreApplication.processEvents()
        assert preview.preview_open and preview.preview["token"] == token_b
        assert launch_bridge.confirmationVisible
        assert str(dialog.property("openedToken")) == token_b
        assert core.tasks.store.get_task(task_b)["status"] == "awaiting_authorization"
        assert _task_counts(core.tasks.store) == before_db
        assert _independent_task_counts(core) == independent_before_db

        launch_bridge.cancelPreview(token_b)
        QCoreApplication.processEvents()
        row = core.tasks.store.get_task(task_b)
        assert row["status"] == "cancelled" and row["execution_attempted_at_utc"] is None
        file_facts_after = {
            key: (candidate.path.name, candidate.path.stat().st_size,
                  candidate.path.stat().st_mtime_ns, hashlib.sha256(candidate.path.read_bytes()).hexdigest())
            for key, candidate in catalog._candidates.items()
        }
        assert file_facts_after == file_facts_before
        assert shell.navigate("home")
        QCoreApplication.processEvents()
        window.close()
        engine.clearComponentCache()
    finally:
        preview.close()
        catalog.close()
        core.close()
        engine.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        QCoreApplication.processEvents()
