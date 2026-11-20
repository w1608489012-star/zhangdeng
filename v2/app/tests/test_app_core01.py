"""APP-CORE01 isolated application catalog tests."""
from __future__ import annotations

import io
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

APP_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = APP_ROOT.parents[1]
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))
if str(REPOSITORY_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT / "src"))

import main
from application_catalog_bridge import ApplicationCatalogBridge
from application_launch_preview_bridge import ApplicationLaunchPreviewBridge
from domain.application_catalog import ApplicationCatalogAdapter
from shell_bridge import ShellBridge
from workspace_core_bridge import create_isolated_bridge


def _lab():
    core = create_isolated_bridge(REPOSITORY_ROOT)
    try:
        adapter = ApplicationCatalogAdapter(core.tasks, isolated_root=core.isolated_root)
    except Exception:
        core.close()
        raise
    bridge = ApplicationCatalogBridge(adapter)
    bridge.setPageActive(True)
    return core, adapter, bridge


def _row(adapter, *, label=None, name=None):
    return next(
        item for item in adapter.candidates
        if (label is None or item["location_label"] == label)
        and (name is None or item["display_name"] == name)
    )


def _counts(store):
    return {
        table: int(store.connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
        for table in ("application_targets", "permission_grants", "permission_audit", "tasks")
    }


def test_app_lab_has_a_separate_explicit_isolated_session_mode():
    assert main.resolve_session_mode(
        isolated_db=True, plan_lab=False, file_lab=False, device_lab=False, app_lab=True,
    ) == "isolated_applab"
    with pytest.raises(ValueError):
        main.resolve_session_mode(
            isolated_db=False, plan_lab=False, file_lab=False, device_lab=False, app_lab=True,
        )
    with pytest.raises(ValueError):
        main.resolve_session_mode(
            isolated_db=True, plan_lab=False, file_lab=True, device_lab=False, app_lab=True,
        )


def test_app_lab_cli_requires_isolation_and_rejects_other_labs():
    with patch.object(sys, "argv", ["v2-app", "--dev-app-lab"]), patch("sys.stderr", io.StringIO()):
        with pytest.raises(SystemExit) as result:
            main.main()
    assert result.value.code == 2
    args = ["v2-app", "--dev-isolated-db", "--dev-app-lab", "--dev-device-lab"]
    with patch.object(sys, "argv", args), patch("sys.stderr", io.StringIO()):
        with pytest.raises(SystemExit) as result:
            main.main()
    assert result.value.code == 2


def test_disabled_bridge_never_reads_or_modifies_application_state():
    bridge = ApplicationCatalogBridge(None)
    assert bridge.enabled is False
    assert bridge.candidates == []
    assert bridge.history == []
    assert "没有扫描" in bridge.modeNotice
    bridge.refresh()
    bridge.confirmAction("")
    assert bridge.status.startswith("当前会话未连接")


def test_synthetic_catalog_distinguishes_duplicate_names_and_never_exposes_paths_or_ids():
    core, adapter, _bridge = _lab()
    try:
        same = [item for item in adapter.candidates if item["display_name"] == "同名样例.exe"]
        assert len(same) == 2
        assert {item["location_label"] for item in same} == {"合成目录 A", "合成目录 B"}
        assert len({item["token"] for item in same}) == 2
        text = repr(adapter.candidates) + repr(adapter.selected) + repr(adapter.history)
        assert str(core.isolated_root) not in text
        for forbidden in ("canonical_path", "file_identity", "target_id", "executable_path", "details_json"):
            assert forbidden not in text
        assert all(item["execution_text"] == "本批应用启动锁定" for item in adapter.candidates)
        assert all(item["fixture_label"] for item in adapter.candidates)
    finally:
        adapter.close()
        core.close()


def test_registration_preview_cancel_and_browsing_have_no_business_writes():
    core, adapter, _bridge = _lab()
    try:
        before = _counts(core.tasks.store)
        candidate = _row(adapter, label="合成目录 A")
        assert adapter.prepare_action(candidate["token"], "register")
        assert "application.launch" in adapter.preview["summary"]
        assert _counts(core.tasks.store) == before
        adapter.cancel_preview(adapter.preview["token"])
        assert not adapter.preview_open
        assert _counts(core.tasks.store) == before
        assert "未因取消而写入" in adapter.status

        stale_token = candidate["token"]
        assert not adapter.select_candidate(stale_token)
        assert _counts(core.tasks.store) == before

        adapter.refresh()
        fresh = _row(adapter, label="合成目录 A")
        adapter.select_candidate(fresh["token"])
        adapter.refresh()
        assert _counts(core.tasks.store) == before
        assert all("target_id" not in row and "details_json" not in row for row in adapter.history)
    finally:
        adapter.close()
        core.close()


def test_register_disable_and_enable_use_v1_services_and_exact_audit_without_tasks(monkeypatch):
    core, adapter, _bridge = _lab()
    tasks = core.tasks
    try:
        before = _counts(tasks.store)
        candidate = _row(adapter, label="合成目录 A")
        monkeypatch.setattr(tasks, "approve_launch", lambda *args, **kwargs: pytest.fail("launch approval must not run"))
        monkeypatch.setattr(tasks, "execute_launch_request", lambda *args, **kwargs: pytest.fail("launch execution must not run"))

        assert adapter.prepare_action(candidate["token"], "register")
        assert _counts(tasks.store) == before
        assert adapter.confirm_action(adapter.preview["token"])
        registered = _row(adapter, label="合成目录 A")
        assert registered["registered"] and registered["target_enabled"]
        assert registered["grant_enabled"] is True
        assert registered["permission_check_text"] == "V1 权限门只读检查通过"
        assert registered["execution_text"] == "本批应用启动锁定"
        assert _counts(tasks.store)["tasks"] == before["tasks"]
        assert _counts(tasks.store)["application_targets"] == before["application_targets"] + 1
        assert _counts(tasks.store)["permission_grants"] == before["permission_grants"] + 1
        assert _counts(tasks.store)["permission_audit"] == before["permission_audit"] + 1
        assert adapter.history and adapter.history[0]["action_text"] == "登记合成应用并写入授权"

        assert adapter.prepare_action(registered["token"], "disable")
        assert adapter.confirm_action(adapter.preview["token"])
        disabled = _row(adapter, label="合成目录 A")
        assert disabled["target_enabled"] is False and disabled["grant_enabled"] is False
        assert adapter.history[0]["decision_text"] == "已撤权"

        assert adapter.prepare_action(disabled["token"], "enable")
        assert adapter.confirm_action(adapter.preview["token"])
        enabled = _row(adapter, label="合成目录 A")
        assert enabled["target_enabled"] is True and enabled["grant_enabled"] is True
        assert _counts(tasks.store)["tasks"] == before["tasks"]
    finally:
        adapter.close()
        core.close()


def test_same_name_candidates_are_bound_to_distinct_targets():
    core, adapter, _bridge = _lab()
    try:
        a = _row(adapter, label="合成目录 A")
        assert adapter.prepare_action(a["token"], "register")
        assert adapter.confirm_action(adapter.preview["token"])
        b = _row(adapter, label="合成目录 B")
        assert not b["registered"]
        assert adapter.prepare_action(b["token"], "register")
        assert adapter.confirm_action(adapter.preview["token"])
        same = [item for item in adapter.candidates if item["display_name"] == "同名样例.exe"]
        assert len(same) == 2 and all(item["registered"] for item in same)
        assert same[0]["token"] != same[1]["token"]
        rows = core.tasks.store.connection.execute(
            "SELECT id, canonical_path FROM application_targets WHERE display_name = ? ORDER BY id",
            ("同名样例",),
        ).fetchall()
        assert len(rows) == 2 and rows[0]["canonical_path"] != rows[1]["canonical_path"]
        assert _counts(core.tasks.store)["tasks"] == 0
    finally:
        adapter.close()
        core.close()


def test_identity_replacement_fails_closed_until_a_fresh_synthetic_session():
    core, adapter, _bridge = _lab()
    try:
        candidate = _row(adapter, label="合成目录 A")
        before = _counts(core.tasks.store)
        assert adapter.prepare_action(candidate["token"], "register")
        path = adapter._candidates["same_a"].path
        replacement = path.with_name("replacement.tmp")
        replacement.write_bytes(b"replacement synthetic marker with changed identity\n")
        os.replace(replacement, path)
        assert not adapter.confirm_action(adapter.preview["token"])
        assert _counts(core.tasks.store) == before
        assert "旧确认失效" in adapter.status or "身份" in adapter.status

        current = _row(adapter, label="合成目录 A")
        assert current["file_safe"] and not current["registered"]
        assert adapter.prepare_action(current["token"], "register")
        assert not adapter.confirm_action(adapter.preview["token"])
        assert "范围" in adapter.status or "未完成" in adapter.status or "身份" in adapter.status
        assert _counts(core.tasks.store) == before
        # The per-session DB guard retains the identity allowlist captured at session start.
        # Rebuild a new experiment session rather than weakening that fixed identity boundary.
    finally:
        adapter.close()
        core.close()


def test_external_permission_or_skill_change_invalidates_old_confirmation():
    core, adapter, _bridge = _lab()
    try:
        candidate = _row(adapter, label="合成目录 A")
        assert adapter.prepare_action(candidate["token"], "register")
        assert adapter.confirm_action(adapter.preview["token"])
        current = _row(adapter, label="合成目录 A")
        assert adapter.prepare_action(current["token"], "disable")
        with core.tasks.store.connection:
            core.tasks.store.connection.execute(
                "UPDATE skills SET enabled = 0 WHERE skill_id = 'app.launch'"
            )
        before = _counts(core.tasks.store)
        assert not adapter.confirm_action(adapter.preview["token"])
        assert _counts(core.tasks.store) == before
        assert "旧确认失效" in adapter.status
        updated = _row(adapter, label="合成目录 A")
        assert updated["target_enabled"] and updated["grant_enabled"]
        assert updated["skill_text"] == "全局启动技能已停用"
    finally:
        adapter.close()
        core.close()


def test_expired_confirmation_is_consumed_without_writing():
    core, adapter, _bridge = _lab()
    try:
        candidate = _row(adapter, label="合成目录 A")
        assert adapter.prepare_action(candidate["token"], "register")
        before = _counts(core.tasks.store)
        adapter._preview["expires_at"] = 0.0
        assert not adapter.confirm_action(adapter.preview["token"])
        assert _counts(core.tasks.store) == before
        assert "过期" in adapter.status
        assert not adapter.confirm_action("")
        assert _counts(core.tasks.store) == before
    finally:
        adapter.close()
        core.close()


def test_inconsistent_target_and_grant_are_reported_and_not_silently_repaired():
    core, adapter, _bridge = _lab()
    try:
        candidate = _row(adapter, label="预置目录 D")
        target = core.tasks.store.connection.execute(
            "SELECT id FROM application_targets WHERE canonical_path = ?",
            (adapter._candidates["disabled"].canonical,),
        ).fetchone()
        assert target is not None
        with core.tasks.store.connection:
            core.tasks.store.connection.execute(
                "UPDATE permission_grants SET enabled = 1 WHERE target_id = ?",
                (int(target["id"]),),
            )
        adapter.refresh()
        row = _row(adapter, label="预置目录 D")
        assert row["has_conflict"]
        assert row["grant_text"] == "目标与授权记录矛盾"
        before = _counts(core.tasks.store)
        assert not adapter.prepare_action(row["token"], "enable")
        assert not adapter.prepare_action(_row(adapter, label="预置目录 D")["token"], "disable")
        assert not adapter.prepare_action(_row(adapter, label="预置目录 D")["token"], "register")
        assert _counts(core.tasks.store) == before
    finally:
        adapter.close()
        core.close()


def test_precommit_failure_is_reported_from_database_readback(monkeypatch):
    core, adapter, _bridge = _lab()
    try:
        candidate = _row(adapter, label="合成目录 C")
        before = _counts(core.tasks.store)
        assert adapter.prepare_action(candidate["token"], "register")

        def fail_before_commit(_path):
            raise RuntimeError("synthetic precommit failure")

        monkeypatch.setattr(core.tasks, "register_application", fail_before_commit)
        assert not adapter.confirm_action(adapter.preview["token"])
        assert _counts(core.tasks.store) == before
        assert "数据未变化" in adapter.status
    finally:
        adapter.close()
        core.close()


def test_postcommit_notification_failure_is_verified_without_retry(monkeypatch):
    core, adapter, _bridge = _lab()
    try:
        candidate = _row(adapter, label="合成目录 C")
        assert adapter.prepare_action(candidate["token"], "register")

        def fail_after_commit():
            raise RuntimeError("synthetic notification failure")

        monkeypatch.setattr(core.tasks.store, "notify_scenario_target_state_changed", fail_after_commit)
        assert adapter.confirm_action(adapter.preview["token"])
        assert "后续通知异常" in adapter.status
        assert _row(adapter, label="合成目录 C")["registered"]
        assert _counts(core.tasks.store)["application_targets"] == 2
    finally:
        adapter.close()
        core.close()


def test_hard_link_candidate_is_rejected_when_fixture_can_create_one():
    core, adapter, _bridge = _lab()
    try:
        candidate = _row(adapter, label="合成目录 A")
        path = adapter._candidates["same_a"].path
        link = adapter._fixture_root / "synthetic-hard-link.exe"
        try:
            os.link(path, link)
        except (OSError, PermissionError) as exc:
            pytest.skip(f"Windows policy rejected synthetic hard-link fixture: {type(exc).__name__}")
        before = _counts(core.tasks.store)
        assert not adapter.prepare_action(candidate["token"], "register")
        assert _counts(core.tasks.store) == before
    finally:
        adapter.close()
        core.close()


def test_app_route_invalidates_preview_on_leave_in_offscreen_qml():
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
    core, adapter, app_bridge = _lab()
    shell = ShellBridge(session_mode="isolated_applab")
    file_search = FileSearchBridge(None, shell)
    objects = [shell, core, app_bridge]
    engine = QQmlApplicationEngine()
    try:
        context = engine.rootContext()
        context.setContextProperty("shell", shell)
        context.setContextProperty("workspaceCore", core)
        context.setContextProperty("commandNav", CommandNavigationBridge(None, core, shell))
        context.setContextProperty("planPreview", PlanPreviewBridge(None))
        context.setContextProperty("workspaceHistory", WorkspaceHistoryBridge(None))
        context.setContextProperty("fileSearch", file_search)
        context.setContextProperty("fileRenamePreview", FileRenamePreviewBridge(None, file_search, shell))
        context.setContextProperty("fileTaskHistory", FileTaskHistoryBridge(None, file_search))
        context.setContextProperty("deviceCore04", DeviceCore04Bridge(None))
        context.setContextProperty("appCatalog", app_bridge)
        context.setContextProperty("appLaunchPreview", ApplicationLaunchPreviewBridge(None))
        engine.load((APP_ROOT / "qml" / "App.qml").as_uri())
        assert engine.rootObjects(), "App.qml must load the application route."
        window = engine.rootObjects()[0]
        assert shell.navigate("apps")
        QCoreApplication.processEvents()
        page = window.findChild(QObject, "appsPage")
        assert page is not None
        for width, height in ((900, 650), (1366, 768)):
            window.resize(width, height)
            QCoreApplication.processEvents()
            assert int(window.width()) == width and int(window.height()) == height
            assert float(page.property("width")) > 0
        assert page.findChild(QObject, "appRegisterPreviewButton") is not None
        assert app_bridge.enabled and len(app_bridge.candidates) == 4
        before = _counts(core.tasks.store)
        row = _row(adapter, label="合成目录 A")
        app_bridge.prepareAction(row["token"], "register")
        assert app_bridge.previewOpen
        assert _counts(core.tasks.store) == before
        assert shell.navigate("home")
        QCoreApplication.processEvents()
        assert not app_bridge.previewOpen
        app_bridge.confirmAction("")
        assert _counts(core.tasks.store) == before
        window.close()
        QCoreApplication.processEvents()
        engine.clearComponentCache()
    finally:
        adapter.close()
        core.close()
        engine.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        QCoreApplication.processEvents()


def test_repeated_enable_and_repeated_confirmation_do_not_write(monkeypatch):
    core, adapter, _bridge = _lab()
    try:
        candidate = _row(adapter, label="合成目录 B")
        assert adapter.prepare_action(candidate["token"], "register")
        assert adapter.confirm_action(adapter.preview["token"])
        enabled = _row(adapter, label="合成目录 B")
        before = _counts(core.tasks.store)
        assert not adapter.prepare_action(enabled["token"], "enable")
        assert _counts(core.tasks.store) == before
        assert not adapter.confirm_action("")
        assert _counts(core.tasks.store) == before
    finally:
        adapter.close()
        core.close()


def test_stale_file_identity_can_still_be_revoked_without_reauthorizing_it():
    core, adapter, _bridge = _lab()
    try:
        candidate = _row(adapter, label="合成目录 C")
        assert adapter.prepare_action(candidate["token"], "register")
        assert adapter.confirm_action(adapter.preview["token"])
        path = adapter._candidates["different"].path
        replacement = path.with_name("stale-replacement.tmp")
        replacement.write_bytes(b"changed synthetic identity\n")
        os.replace(replacement, path)
        adapter.refresh()
        stale = _row(adapter, label="合成目录 C")
        assert stale["identity_text"] == "身份已变化，需重新登记"
        assert stale["can_disable"]
        assert adapter.prepare_action(stale["token"], "disable")
        assert adapter.confirm_action(adapter.preview["token"])
        revoked = _row(adapter, label="合成目录 C")
        assert revoked["target_enabled"] is False and revoked["grant_enabled"] is False
        assert "application_grant_changed" not in repr(adapter.history)
        assert adapter.history[0]["decision_text"] == "已撤权"
    finally:
        adapter.close()
        core.close()


def test_symlink_candidate_is_rejected_when_windows_allows_fixture_creation():
    core, adapter, _bridge = _lab()
    try:
        candidate = _row(adapter, label="合成目录 A")
        path = adapter._candidates["same_a"].path
        backup = path.with_name("original-fixture.bak")
        os.replace(path, backup)
        try:
            os.symlink(backup, path)
        except (OSError, PermissionError) as exc:
            os.replace(backup, path)
            pytest.skip(f"Windows policy rejected synthetic symlink fixture: {type(exc).__name__}")
        try:
            before = _counts(core.tasks.store)
            refreshed = _row(adapter, label="合成目录 A")
            assert not refreshed["file_safe"]
            assert not adapter.prepare_action(refreshed["token"], "register")
            assert _counts(core.tasks.store) == before
        finally:
            if path.is_symlink():
                path.unlink()
            os.replace(backup, path)
    finally:
        adapter.close()
        core.close()


def test_actual_main_app_lab_wires_route_and_cleans_isolated_resources(monkeypatch):
    from PySide6.QtCore import QCoreApplication, QObject
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlApplicationEngine

    captured = {}
    application = QGuiApplication.instance()
    original_load = QQmlApplicationEngine.load

    def observe_load(engine, url):
        result = original_load(engine, url)
        roots = engine.rootObjects()
        assert roots
        root = roots[0]
        context = engine.rootContext()
        shell = context.contextProperty("shell")
        catalog = context.contextProperty("appCatalog")
        core = context.contextProperty("workspaceCore")
        captured["root_path"] = Path(core.isolated_root)
        assert catalog.enabled
        assert shell.sessionMode == "isolated_applab"
        assert shell.navigate("apps")
        QCoreApplication.processEvents()
        assert root.findChild(QObject, "appsPage") is not None
        assert len(catalog.candidates) == 4
        assert int(core.tasks.store.connection.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]) == 0
        root.close()
        QCoreApplication.processEvents()
        return result

    with (
        patch.object(main, "QGuiApplication", lambda _args: application),
        patch.object(sys, "argv", ["v2-app", "--dev-isolated-db", "--dev-app-lab"]),
        patch.object(QQmlApplicationEngine, "load", observe_load),
        patch.object(QGuiApplication, "exec", return_value=0),
    ):
        assert main.main() == 0
    assert captured["root_path"]
    assert not captured["root_path"].exists()
