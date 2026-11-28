"""REALUSE08 persistent skill flows, using only isolated SQLite and harmless fixtures."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import time
from contextlib import contextmanager

import pytest
from PySide6.QtCore import QCoreApplication, QEvent, QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuickControls2 import QQuickStyle
from PySide6.QtTest import QTest

APP_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = APP_ROOT.parents[1]
TESTS_ROOT = APP_ROOT / "tests"
for _path in (APP_ROOT, REPOSITORY_ROOT / "src", TESTS_ROOT):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from domain.personal_skill_lab import PersonalSkillLabAdapter
from domain.workspace_coordination import WorkspaceCoordinator
from main import resolve_session_mode
from personal_skill_bridge import PersonalSkillBridge
from test_product_realuse04 import PersistentSession, QUICK_EXIT_EXE

SMOKE_EXE = APP_ROOT / "evidence" / "test_targets" / "workspace_launch_smoke.exe"
SMOKE_SHA256 = "db374c2e6db8c372bd6393be5fad02c7dede91be960f17f4c61d1b5488540907"
QUICK_EXIT_SHA256 = "75bec3e7f3d9c557554731d9b189979fbee1083b8511330089b69243bf42128a"
_APP = None


def ensure_app():
    global _APP
    if QQuickStyle.name() != "Basic":
        QQuickStyle.setStyle("Basic")
    os.environ["QT_QUICK_CONTROLS_STYLE"] = "Basic"
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    _APP = QGuiApplication.instance() or QGuiApplication(["product-realuse08-offscreen"])
    return _APP


class SkillSession:
    def __init__(self, local_app_data: Path):
        ensure_app()
        self.base = PersistentSession(local_app_data)
        self.core = self.base.core
        self.coordinator = WorkspaceCoordinator(
            self.core.editor, self.base.plan_adapter, self.base.history,
            workspace_status_changed=self.core.changed.emit,
        )
        self.core.set_coordinator(self.coordinator)
        self.skills = PersonalSkillLabAdapter.create_persistent(
            self.core, self.base.execution, self.coordinator,
        )
        self.bridge = PersonalSkillBridge(self.skills)
        self.closed = False

    def add_app(self, source: Path, destination: Path) -> int:
        expected = SMOKE_SHA256 if source == SMOKE_EXE else QUICK_EXIT_SHA256
        assert hashlib.sha256(source.read_bytes()).hexdigest() == expected
        target_id = self.base.add_test_app(source, destination)
        self.skills.refresh()
        return target_id

    def current_workspace_token(self) -> str:
        workspace_id = self.core.editor.selected_workspace_id
        row = next(item for item in self.skills.workspace_choices
                   if item["available"]
                   and self.skills._workspace_token_to_ref[item["token"]].workspace_id == workspace_id)
        return str(row["token"])

    def create_bound_card(self, name: str = "持久技能", description: str = "受控绑定") -> str:
        created = self.skills.create_card(name, description, [], self.current_workspace_token())
        if not created:
            cards = [(str(row.get("name", "")), int(row.get("version", 0)))
                     for row in self.skills._service.list_cards()]
            raise AssertionError(f"{self.skills.status}; V1 skill rows={cards}")
        return self.skills.selected_token

    def close(self):
        if self.closed:
            return
        pending = self.skills._pending_workspace_call
        if pending is not None:
            assert self.skills.cancel_preview(pending.token), self.skills.status
        if self.skills._pending is not None:
            assert self.skills.cancel_preview(self.skills._pending.token)
        self.base.close()
        self.closed = True


@pytest.fixture
def test_root():
    evidence_root = REPOSITORY_ROOT / "v2" / "tools" / "evidence"
    with tempfile.TemporaryDirectory(prefix="product-realuse08-", dir=evidence_root) as value:
        yield Path(value)


def _readonly_store(path: Path):
    uri = path.resolve().as_uri() + "?mode=ro"
    connection = sqlite3.connect(uri, uri=True)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA query_only=ON")
    return connection


@contextmanager
def _readonly_database(path: Path):
    connection = _readonly_store(path)
    try:
        yield connection
    finally:
        connection.close()


def _wait_execution(execution, timeout: float = 35.0):
    deadline = time.monotonic() + timeout
    while execution.state in {"starting", "running"} and time.monotonic() < deadline:
        execution.poll()
        QTest.qWait(40)
    execution.poll()
    assert execution.state not in {"starting", "running"}, execution.status


def _wait_natural_exit(execution, process_id: int, timeout: float = 15.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        facts = execution._process_facts(process_id)
        if facts is not None and not facts["active"]:
            return facts
        QTest.qWait(50)
    raise AssertionError("the harmless bounded smoke fixture did not exit naturally")


def _qml_find(root, name):
    stack = [root.contentItem()]
    while stack:
        item = stack.pop()
        if item.objectName() == name:
            return item
        stack.extend(item.childItems())
    raise AssertionError(f"missing offscreen QML object: {name}")


def _qml_skill_page(adapter):
    bridge = PersonalSkillBridge(adapter)
    engine = QQmlApplicationEngine()
    engine.addImportPath(str(APP_ROOT / "qml"))
    engine.rootContext().setContextProperty("personalSkills", bridge)
    source = b'''import QtQuick\nimport QtQuick.Controls\nimport QtQuick.Layouts\nimport "pages"\nWindow { width: 1100; height: 760; visible: true; PersonalSkillsPage { objectName: "personalSkillsPage"; anchors.fill: parent } }\n'''
    warnings = []
    engine.warnings.connect(lambda errors: warnings.extend(error.toString() for error in errors))
    engine.loadData(source, QUrl.fromLocalFile(str(APP_ROOT / "qml" / "realuse08-test.qml")))
    page = engine.rootObjects()[0] if engine.rootObjects() else None
    assert page is not None, "QML engine did not create a root window: " + " | ".join(warnings)
    QCoreApplication.processEvents()
    return engine, page, bridge


def test_personal_skill_mode_requires_same_persistent_user_app_session_and_remains_exclusive():
    with pytest.raises(ValueError):
        resolve_session_mode(isolated_db=True, plan_lab=False, personal_skill_lab=True)
    assert resolve_session_mode(
        isolated_db=True, plan_lab=False, workspace_user_app_lab=True,
        persistent_app_workspace_lab=True, personal_skill_lab=True,
    ) == "isolated_persistent_app_workspace"
    with pytest.raises(ValueError):
        resolve_session_mode(
            isolated_db=True, plan_lab=False, file_lab=True, workspace_user_app_lab=True,
            persistent_app_workspace_lab=True, personal_skill_lab=True,
        )


def test_workspace_skill_card_crud_binding_and_configuration_survive_reopened_session(test_root):
    local_app_data = test_root / "local-app-data"
    target_dir = test_root / "synthetic-apps"
    first = SkillSession(local_app_data)
    try:
        target_id = first.add_app(QUICK_EXIT_EXE, target_dir / "SafeTarget.exe")
        token = first.create_bound_card()
        card = next(row for row in first.skills.cards if row["token"] == token)
        assert card["available"] and not card["enabled"] and card["version"] == 1
        card_id, _version = first.skills._card_token_to_ref[token]
        binding = first.skills._workspace_bindings[card_id]
        assert binding["workspace_id"] == first.core.editor.selected_workspace_id
        assert binding["target_digest"]
        assert first.skills.set_enabled(token, True)
        enabled_token = first.skills.selected_token
        enabled_card = next(row for row in first.skills.cards if row["token"] == enabled_token)
        assert enabled_card["enabled"] and enabled_card["version"] == 2
        assert first.skills.copy_card(enabled_token)
        copied = next(row for row in first.skills.cards if row["name"] == "持久技能（副本）")
        assert copied["enabled"] is False and copied["binding"] == enabled_card["binding"]
        copied_token = str(copied["token"])
        assert first.skills.set_enabled(copied_token, True)
        copied_token = first.skills.selected_token
        assert first.skills.set_enabled(copied_token, False)
        copied_token = first.skills.selected_token
        assert first.skills.delete_card(copied_token, False) is False
        assert first.skills.delete_card(copied_token, True)
        assert not any(row["name"] == "持久技能（副本）" for row in first.skills.cards)
        database = Path(first.core.isolated_database_path)
        workspace_id = str(first.core.editor.selected_workspace_id)
        templates_path = first.skills._service.templates.path
        bindings_path = first.skills._binding_file()
        template_bytes = templates_path.read_bytes()
        binding_bytes = bindings_path.read_bytes()
        assert str(first.core.isolated_root).encode() not in template_bytes + binding_bytes
        assert first.core.tasks.store.workspace_items(workspace_id)[0]["target_id"] == target_id
    finally:
        first.close()

    second = SkillSession(local_app_data)
    try:
        assert second.core.editor.selected_workspace_id == workspace_id
        assert len(second.skills.cards) == 1
        restored = second.skills.cards[0]
        assert restored["name"] == "持久技能" and restored["enabled"] and restored["version"] == 2
        assert restored["available"] and restored["binding"]
        assert second.skills._service.templates.path.read_bytes() == template_bytes
        assert second.skills._binding_file().read_bytes() == binding_bytes
        assert second.core.tasks.store.workspace_runs(workspace_id, limit=20) == []
        assert database.is_file()
    finally:
        second.close()


def test_bound_skill_preview_cancel_is_read_back_and_never_starts_target(test_root):
    session = SkillSession(test_root / "local-app-data")
    try:
        target_path = test_root / "synthetic-apps" / "SafeTarget.exe"
        session.add_app(QUICK_EXIT_EXE, target_path)
        card_token = session.create_bound_card("取消预览卡")
        assert session.skills.set_enabled(card_token, True)
        card_token = session.skills.selected_token
        session.skills.set_page_active(True)
        workspace_id = session.core.editor.selected_workspace_id
        before_runs = len(session.core.tasks.store.workspace_runs(workspace_id, limit=50))
        preview = session.skills.prepare_invocation(card_token, "")
        assert preview["kind"] == "workspace_execution" and preview["workspaceVersion"] == session.core.editor.version
        assert len(session.core.tasks.store.workspace_runs(workspace_id, limit=50)) == before_runs + 1
        plan_token = str(preview["token"])
        assert session.skills.cancel_preview(plan_token)
        assert not session.skills.confirm_invocation(plan_token)
        assert session.base.execution.state == "cancelled"
        connection = _readonly_store(Path(session.core.isolated_database_path))
        try:
            rows = connection.execute(
                "SELECT state,workspace_id FROM workspace_runs WHERE workspace_id=? ORDER BY created_at_utc DESC",
                (workspace_id,),
            ).fetchall()
            assert len(rows) == before_runs + 1
            assert rows[0]["state"] in {"cancelled", "partial_cancelled"}
            assert rows[0]["workspace_id"] == workspace_id
            assert connection.execute("SELECT COUNT(*) FROM workflow_runs").fetchone()[0] == 0
        finally:
            connection.close()
        assert session.base.execution.result == {}
        connection = _readonly_store(Path(session.core.isolated_database_path))
        try:
            item_rows = connection.execute(
                "SELECT request_submitted,process_confirmed_running,state FROM workspace_run_items "
                "WHERE run_id=(SELECT run_id FROM workspace_runs WHERE workspace_id=? ORDER BY created_at_utc DESC LIMIT 1)",
                (workspace_id,),
            ).fetchall()
            assert len(item_rows) == 1
            assert item_rows[0]["request_submitted"] in (None, 0)
            assert item_rows[0]["process_confirmed_running"] in (None, 0)
            assert item_rows[0]["state"] in {"cancelled", "not_attempted"}
        finally:
            connection.close()
    finally:
        session.close()


def test_enabled_bound_skill_uses_v1_workspace_execution_and_one_shot_confirmation(test_root):
    local_app_data = test_root / "local-app-data"
    session = SkillSession(local_app_data)
    workspace_id = None
    target_id = None
    try:
        target_path = test_root / "synthetic-apps" / "SafeSmoke.exe"
        target_id = session.add_app(SMOKE_EXE, target_path)
        card_token = session.create_bound_card("真实 V1 调用卡")
        assert session.skills.set_enabled(card_token, True)
        workspace_id = str(session.core.editor.selected_workspace_id)
        database = Path(session.core.isolated_database_path)
    finally:
        session.close()

    # A fresh owner and V1 service instance must rehydrate the same skill,
    # application identity, permission and workspace before invocation.
    session = SkillSession(local_app_data)
    try:
        assert str(session.core.editor.selected_workspace_id) == workspace_id
        card = next(row for row in session.skills.cards if row["name"] == "真实 V1 调用卡")
        assert card["available"] and card["enabled"]
        card_token = str(card["token"])
        session.skills.set_page_active(True)
        preview = session.skills.prepare_invocation(card_token, "")
        assert preview["kind"] == "workspace_execution"
        assert len(preview["targets"]) == 1 and preview["workspaceVersion"] == session.core.editor.version
        call_token = str(preview["token"])
        assert session.skills.confirm_invocation(call_token)
        assert not session.skills.confirm_invocation(call_token)
        _wait_execution(session.base.execution)
        result = session.base.execution.result
        assert result["process_created"] is True
        assert result["process_active"] is True
        process_id = int(result["process_id"])
        connection = _readonly_store(database)
        try:
            runs = connection.execute(
                "SELECT run_id,state,workspace_id FROM workspace_runs WHERE workspace_id=?",
                (workspace_id,),
            ).fetchall()
            assert len(runs) == 1 and runs[0]["workspace_id"] == workspace_id
            assert runs[0]["state"] == "completed"
            items = connection.execute(
                "SELECT target_id,state,request_submitted,process_confirmed_running FROM workspace_run_items WHERE run_id=?",
                (runs[0]["run_id"],),
            ).fetchall()
            assert len(items) == 1
            assert int(items[0]["target_id"]) == int(target_id)
            assert items[0]["state"] == "completed"
            assert items[0]["request_submitted"] == 1
            assert items[0]["process_confirmed_running"] == 1
            assert connection.execute("SELECT COUNT(*) FROM workflow_runs").fetchone()[0] == 0
        finally:
            connection.close()
        exited = _wait_natural_exit(session.base.execution, process_id)
        assert exited["active"] is False
        session.base.execution.poll()
        # The selected bounded smoke app exits itself; neither the V2 adapter nor teardown terminates it.
    finally:
        session.close()


def test_workspace_change_or_permission_revocation_invalidates_bound_skill_call(test_root):
    session = SkillSession(test_root / "local-app-data")
    try:
        session.add_app(QUICK_EXIT_EXE, test_root / "synthetic-apps" / "SafeTarget.exe")
        token = session.create_bound_card("身份复核卡")
        assert session.skills.set_enabled(token, True)
        token = session.skills.selected_token
        session.skills.set_page_active(True)
        stale_workspace_version = session.core.editor.version
        session.core.editor.edit_description("外部版本变化")
        assert session.core.editor.save()
        assert session.core.editor.version == stale_workspace_version + 1
        assert not session.skills.prepare_invocation(token, "")
        assert session.skills.refresh(token)
        current_card = next(row for row in session.skills.cards if row["name"] == "身份复核卡")
        assert current_card["available"] is False
        assert "工作空间版本" in current_card["reason"]

        # Rebind to the current saved workspace, create a fresh plan, then revoke the
        # V1 grant. The pending skill confirmation must become unusable before dispatch.
        draft = session.skills.begin_edit(current_card["token"])
        assert session.skills.update_card(
            current_card["token"], "身份复核卡", "重新绑定", [], session.current_workspace_token(),
        )
        assert session.skills.set_enabled(session.skills.selected_token, True)
        token = session.skills.selected_token
        preview = session.skills.prepare_invocation(token, "")
        assert preview and preview["kind"] == "workspace_execution"
        preview_token = str(preview["token"])
        assert session.skills.cancel_preview(preview_token)
        target_id = int(session.base.registration.target_id)
        assert session.base.registration.select_registered_target(target_id)
        assert session.base.registration.revoke_selected_target()
        assert not session.skills.confirm_invocation(preview_token)
        assert session.base.execution.state != "starting"
        assert session.core.tasks.store.workspace_runs(
            session.core.editor.selected_workspace_id, limit=20,
        )[-1]["state"] in {"cancelled", "partial_cancelled", "unknown", "awaiting_authorization"}
        assert not session.base.execution.process_active
    finally:
        session.close()


def test_workflow_template_persists_and_only_generates_disabled_unauthorized_v1_config(test_root):
    local_app_data = test_root / "local-app-data"
    first = SkillSession(local_app_data)
    try:
        first.add_app(QUICK_EXIT_EXE, test_root / "synthetic-apps" / "SafeTarget.exe")
        assert first.skills.create_workflow_card(
            "device_info", "离线设备整理模板", "只保存固定步骤，不运行设备采集。",
        )
        card = next(row for row in first.skills.cards if row["name"] == "离线设备整理模板")
        assert card["enabled"] is False and card["steps"] == [
            "读取已有设备状态（本批不运行）", "生成只读诊断摘要（本批不运行）",
        ]
        assert first.skills.set_enabled(card["token"], True)
        card = next(row for row in first.skills.cards if row["name"] == "离线设备整理模板")
        first.skills.set_page_active(True)
        before = tuple(int(first.core.tasks.store.connection.execute(
            f"SELECT COUNT(*) FROM {table}").fetchone()[0]) for table in (
                "workflows", "workflow_versions", "workflow_config_events", "workflow_runs", "workspace_runs",
            ))
        preview = first.skills.prepare_invocation(card["token"], "REALUSE08 隔离工作流")
        assert preview["kind"] == "workflow"
        assert first.skills.confirm_invocation(str(preview["token"]))
        after = tuple(int(first.core.tasks.store.connection.execute(
            f"SELECT COUNT(*) FROM {table}").fetchone()[0]) for table in (
                "workflows", "workflow_versions", "workflow_config_events", "workflow_runs", "workspace_runs",
            ))
        assert after == (before[0] + 1, before[1] + 1, before[2] + 1, before[3], before[4])
        database = Path(first.core.isolated_database_path)
        with _readonly_database(database) as connection:
            workflow = connection.execute(
                "SELECT workflow_id,name,version,enabled,authorized_version FROM workflows WHERE name=?",
                ("REALUSE08 隔离工作流",),
            ).fetchone()
            assert workflow is not None and workflow["version"] == 1
            assert workflow["enabled"] == 0 and workflow["authorized_version"] is None
            definition = connection.execute(
                "SELECT definition_json FROM workflow_versions WHERE workflow_id=?",
                (workflow["workflow_id"],),
            ).fetchone()[0]
            assert [step["type"] for step in json.loads(definition)["steps"]] == [
                "device_status", "diagnostic_summary",
            ]
            assert connection.execute("SELECT COUNT(*) FROM workflow_runs").fetchone()[0] == 0
    finally:
        first.close()

    second = SkillSession(local_app_data)
    try:
        restored = next(row for row in second.skills.cards if row["name"] == "离线设备整理模板")
        assert restored["enabled"] and restored["version"] == 2
        with _readonly_database(Path(second.core.isolated_database_path)) as connection:
            row = connection.execute(
                "SELECT version,enabled,authorized_version FROM workflows WHERE name=?",
                ("REALUSE08 隔离工作流",),
            ).fetchone()
            assert row is not None and (row["version"], row["enabled"], row["authorized_version"]) == (1, 0, None)
    finally:
        second.close()


def test_skill_binding_sidecar_is_bounded_and_corruption_blocks_calls_without_paths(test_root):
    session = SkillSession(test_root / "local-app-data")
    try:
        session.add_app(QUICK_EXIT_EXE, test_root / "synthetic-apps" / "SafeTarget.exe")
        token = session.create_bound_card("边界验证卡")
        assert session.skills.set_enabled(token, True)
        sidecar = session.skills._binding_file()
        original = sidecar.read_bytes()
        assert len(original) < 256 * 1024
        assert str(session.core.isolated_root).encode() not in original
        # Malformed metadata must fail closed. Preserve the bytes and refuse preview.
        sidecar.write_bytes(b'{"schema_version":1,"bindings":[{"card_id":"duplicate"}]}')
        assert not session.skills.refresh()
        assert session.skills.state == "blocked" and not session.skills.writable
        assert str(session.core.isolated_root) not in session.skills.status
        assert sidecar.read_bytes() == b'{"schema_version":1,"bindings":[{"card_id":"duplicate"}]}'
        with pytest.raises(Exception):
            session.skills.prepare_invocation(token, "")
        sidecar.write_bytes(original)
        assert session.skills.refresh()
        assert session.skills.state == "ready" and session.skills.writable
    finally:
        session.close()


def test_v1_skill_change_is_reported_as_committed_when_binding_sidecar_write_fails(test_root, monkeypatch):
    session = SkillSession(test_root / "local-app-data")
    try:
        session.add_app(QUICK_EXIT_EXE, test_root / "synthetic-apps" / "SafeTarget.exe")
        token = session.create_bound_card("写入回执核对卡")

        def fail_sidecar_write(_rows):
            raise RuntimeError("injected sidecar write failure")

        monkeypatch.setattr(session.skills, "_write_workspace_bindings", fail_sidecar_write)
        assert not session.skills.set_enabled(token, True)
        committed_status = session.skills.status
        assert "已启用" in committed_status and "当前不可调用" in committed_status
        card = session.skills._service.list_cards()[0]
        assert card["enabled"] is True and card["version"] == 2
        assert session.skills.refresh()
        current = next(row for row in session.skills.cards if row["name"] == "写入回执核对卡")
        assert current["enabled"] is True and current["available"] is False
        assert current["reason"] and str(session.core.isolated_root) not in current["reason"]
    finally:
        session.close()


def test_personal_skill_qml_search_category_and_persistent_binding_controls_offscreen(test_root):
    session = SkillSession(test_root / "local-app-data")
    engine = None
    page = None
    try:
        session.add_app(QUICK_EXIT_EXE, test_root / "synthetic-apps" / "SafeTarget.exe")
        session.create_bound_card("可筛选工作空间卡", "搜索词-持久技能")
        assert session.skills.create_workflow_card(
            "device_info", "Skill A 模板", "固定只读步骤。",
        )
        # V1 timestamps have second precision; establish distinct source facts.
        time.sleep(1.05)
        assert session.skills.create_workflow_card(
            "device_info", "Skill Z 模板", "固定只读步骤。",
        )
        engine, page, bridge = _qml_skill_page(session.skills)
        assert bridge.persistentWorkspaceBinding
        search = _qml_find(page, "personalSkillSearch")
        search.setProperty("text", "搜索词")
        QCoreApplication.processEvents()
        card_list = _qml_find(page, "personalSkillCardList")
        visible = card_list.property("model")
        assert len(visible) == 1 and visible[0]["name"] == "可筛选工作空间卡"
        search.setProperty("text", "")
        category = _qml_find(page, "personalSkillCategory")
        category.setProperty("currentIndex", 2)
        QCoreApplication.processEvents()
        workflow_cards = card_list.property("model")
        assert [row["name"] for row in workflow_cards] == ["Skill A 模板", "Skill Z 模板"]
        sort = _qml_find(page, "personalSkillSort")
        sort.setProperty("currentIndex", 1)
        QCoreApplication.processEvents()
        assert [row["name"] for row in card_list.property("model")] == ["Skill Z 模板", "Skill A 模板"]
        _qml_find(page, "newPersonalSkill").click()
        QCoreApplication.processEvents()
        assert _qml_find(page, "skillWorkspaceBinding") is not None
        assert _qml_find(page, "personalSkillWorkspaceBindingChoice") is not None
        kind = _qml_find(page, "skillTemplateKind")
        kind.setProperty("currentIndex", 3)
        QCoreApplication.processEvents()
        assert _qml_find(page, "structuredWorkflowEditorNotice").property("visible") is True
        assert len(session.skills._service.list_cards()) == 3
        for _ in range(6):
            _qml_find(page, "addSkillWorkflowStep").click()
            QCoreApplication.processEvents()
        skill_page = _qml_find(page, "personalSkillsPage")
        assert len(skill_page.property("editWorkflowSteps").toVariant()) == 8
        add_step = _qml_find(page, "addSkillWorkflowStep")
        assert add_step.property("enabled") is False
    finally:
        if page is not None:
            page.close()
        if engine is not None:
            engine.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        QCoreApplication.processEvents()
        session.close()


def test_custom_skill_workflow_uses_v1_two_to_eight_step_contract_and_generates_disabled_config(test_root):
    local_app_data = test_root / "local-app-data"
    first = SkillSession(local_app_data)
    try:
        first.add_app(QUICK_EXIT_EXE, test_root / "synthetic-apps" / "SafeTarget.exe")
        before_cards = len(first.skills._service.list_cards())
        assert not first.skills.create_structured_workflow_card(
            "非法单步模板", "必须拒绝", [{"id": "only", "type": "device_status"}], [],
        )
        nine_steps = [{"id": f"step_{index}", "type": "device_status"} for index in range(9)]
        assert not first.skills.create_structured_workflow_card(
            "非法九步模板", "必须拒绝", nine_steps, [],
        )
        assert len(first.skills._service.list_cards()) == before_cards

        eight_steps = [
            {"id": "device_a", "type": "device_status"},
            {"id": "diagnostic_a", "type": "diagnostic_summary"},
            {"id": "execution_a", "type": "execution_summary"},
            {"id": "notice_a", "type": "notification", "title": "本地提醒", "message": "仅在隔离库保存"},
            {"id": "event_a", "type": "record_event", "title": "本地记录", "note": "仅在隔离库保存"},
            {"id": "device_b", "type": "device_status"},
            {"id": "diagnostic_b", "type": "diagnostic_summary"},
            {"id": "execution_b", "type": "execution_summary"},
        ]
        assert first.skills.create_structured_workflow_card(
            "结构化技能", "支持 V1 合法的二至八步模板", eight_steps, [],
        ), first.skills.status
        card = first.skills._service.list_cards()[0]
        assert card["kind"] == "workflow" and card["version"] == 1 and card["enabled"] is False
        assert card["template"]["definition"]["steps"] == eight_steps

        current = first.skills.selected_token
        workspace_token = first.current_workspace_token()
        workspace_id = first.skills._workspace_token_to_ref[workspace_token].workspace_id
        workspace_steps = [
            {"id": "workspace_check", "type": "workspace_check", "workspace_id": "$workspace_target"},
            {"id": "approval", "type": "approval", "workspace_id": "$workspace_target",
             "prompt": "检查并明确批准本次计划"},
            {"id": "workspace_launch", "type": "workspace_launch", "workspace_id": "$workspace_target"},
        ]
        assert first.skills.update_structured_workflow_card(
            current, "结构化技能", "绑定已保存工作空间", workspace_steps, [workspace_token],
        ), first.skills.status
        card = first.skills._service.list_cards()[0]
        assert card["version"] == 2 and card["enabled"] is False
        assert card["template"]["definition"]["steps"] == workspace_steps
        assert card["bindings"][0]["workspace_id"] == workspace_id

        selected_token = first.skills.selected_token
        assert first.skills.set_enabled(selected_token, True), first.skills.status
        selected_token = first.skills.selected_token
        first.skills.set_page_active(True)
        before = tuple(int(first.core.tasks.store.connection.execute(
            f"SELECT COUNT(*) FROM {table}").fetchone()[0]) for table in (
                "workflows", "workflow_versions", "workflow_config_events", "workflow_runs", "workspace_runs",
            ))
        assert not first.skills.prepare_invocation(selected_token, "自定义审批配置")
        assert "明确选择" in first.skills.status
        preview = first.skills.prepare_invocation(
            selected_token, "自定义审批配置", workspace_token,
        )
        assert preview and preview["kind"] == "workflow"
        assert any("人工审批" in step for step in preview["steps"])
        assert first.skills.confirm_invocation(str(preview["token"])), first.skills.status
        after = tuple(int(first.core.tasks.store.connection.execute(
            f"SELECT COUNT(*) FROM {table}").fetchone()[0]) for table in (
                "workflows", "workflow_versions", "workflow_config_events", "workflow_runs", "workspace_runs",
            ))
        assert after == (before[0] + 1, before[1] + 1, before[2] + 1, before[3], before[4])
        with _readonly_database(Path(first.core.isolated_database_path)) as connection:
            row = connection.execute(
                "SELECT workflow_id,version,enabled,authorized_version FROM workflows WHERE name=?",
                ("自定义审批配置",),
            ).fetchone()
            assert row is not None
            assert (row["version"], row["enabled"], row["authorized_version"]) == (1, 0, None)
            version = connection.execute(
                "SELECT definition_json FROM workflow_versions WHERE workflow_id=? AND version=1",
                (row["workflow_id"],),
            ).fetchone()
            definition = json.loads(version[0])
            assert [step["type"] for step in definition["steps"]] == [
                "workspace_check", "approval", "workspace_launch",
            ]
            assert all(step["workspace_id"] == workspace_id for step in definition["steps"])
            assert connection.execute("SELECT COUNT(*) FROM workflow_runs").fetchone()[0] == 0
            assert connection.execute("SELECT COUNT(*) FROM workspace_runs").fetchone()[0] == 0
    finally:
        first.close()

    second = SkillSession(local_app_data)
    try:
        restored = next(row for row in second.skills.cards if row["name"] == "结构化技能")
        assert restored["enabled"] and restored["version"] == 3
        assert restored["templateKey"] == "custom"
        assert restored["steps"] == ["检查工作空间", "等待人工审批",
                                     "保存工作空间启动步骤定义（不自动执行）"]
        record = next(card for card in second.skills._service.list_cards()
                      if card["name"] == "结构化技能")
        assert record["template"]["definition"]["steps"][1]["prompt"] == "检查并明确批准本次计划"
        with _readonly_database(Path(second.core.isolated_database_path)) as connection:
            workflow = connection.execute(
                "SELECT version,enabled,authorized_version FROM workflows WHERE name=?",
                ("自定义审批配置",),
            ).fetchone()
            assert workflow is not None and tuple(workflow) == (1, 0, None)
    finally:
        second.close()

