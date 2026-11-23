"""FUNCTION-CLOSURE01 exact tests; isolated V1 rule configuration only."""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys

import pytest

APP_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = APP_ROOT.parents[1]
for candidate in (APP_ROOT, REPOSITORY_ROOT / "src"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))


@pytest.fixture
def isolated_rule_lab(tmp_path):
    from workspace_core_bridge import create_isolated_bridge
    from domain.automation_rule_lab import AutomationRuleLabAdapter

    workspace = create_isolated_bridge(REPOSITORY_ROOT)
    adapter = AutomationRuleLabAdapter(workspace.tasks, workspace.tasks.store)
    try:
        yield workspace, adapter
    finally:
        # Invalid or rejected writes may leave an in-memory draft. Exercise the
        # same explicit discard path offered to the user before closing; close()
        # must continue to reject an implicit draft drop.
        if adapter.dirty and not adapter.unresolved:
            assert adapter.cancel_draft() is True
        assert adapter.close() is True
        workspace.close()


def _counts(store):
    return {
        table: int(store.connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
        for table in (
            "automation_runs", "automation_activities", "automation_run_events",
            "workspace_runs", "workflow_runs",
        )
    }


def _confirmed_create(adapter, name="本地提醒规则"):
    assert adapter.begin_new()
    adapter.set_draft_name(name)
    adapter.set_draft_description("仅用于隔离配置保存验证。")
    token = adapter.prepare_save()
    assert token
    assert adapter.confirm_intent(token) is True
    return adapter.selected_rule_id


def test_automation_lab_requires_isolated_mode_and_is_mutually_exclusive():
    from main import resolve_session_mode

    with pytest.raises(ValueError, match="isolated"):
        resolve_session_mode(isolated_db=False, plan_lab=False, automation_lab=True)
    with pytest.raises(ValueError, match="mutually exclusive"):
        resolve_session_mode(isolated_db=True, plan_lab=True, automation_lab=True)
    assert resolve_session_mode(isolated_db=True, plan_lab=False, automation_lab=True) == "isolated_automationlab"
    assert resolve_session_mode(isolated_db=False, plan_lab=False) == "demo"
    assert resolve_session_mode(isolated_db=True, plan_lab=False) == "isolated_workspace"
    for other_lab in (
        "plan_lab", "file_lab", "device_lab", "app_lab", "window_lab",
        "knowledge_lab", "skill_lab",
    ):
        options = {"isolated_db": True, "plan_lab": False, "automation_lab": True}
        options[other_lab] = True
        with pytest.raises(ValueError, match="mutually exclusive"):
            resolve_session_mode(**options)


def test_isolated_lab_uses_real_v1_service_disables_global_gate_and_never_runs(isolated_rule_lab):
    workspace, adapter = isolated_rule_lab
    store = workspace.tasks.store
    assert adapter.service.__class__.__module__ == "super_brain.automation_rules"
    assert adapter.global_enabled is False
    assert store.connection.execute(
        "SELECT enabled FROM automation_settings WHERE singleton_id=1"
    ).fetchone()[0] == 0
    before = _counts(store)
    rule_id = _confirmed_create(adapter)
    row = adapter.service.get_rule(rule_id)
    assert row["version"] == 1
    assert not bool(row["enabled"]) and row["authorized_version"] is None
    assert json.loads(row["definition_json"]) == adapter.fixed_definition
    assert adapter.service.global_enabled() is False
    assert _counts(store) == before
    audit = store.connection.execute(
        "SELECT event_name FROM automation_rule_audit WHERE rule_id=? ORDER BY audit_id", (rule_id,),
    ).fetchall()
    assert [record["event_name"] for record in audit] == ["rule_created"]


def test_create_list_detail_and_second_service_instance_readback(isolated_rule_lab):
    workspace, adapter = isolated_rule_lab
    rule_id = _confirmed_create(adapter, "回读规则")
    listed = adapter.service.list_rules()
    assert [row["rule_id"] for row in listed] == [rule_id]
    assert adapter.service.get_rule(rule_id)["name"] == "回读规则"

    from super_brain.automation_rules import AutomationRuleService
    from super_brain.storage import LocalStore

    second_store = LocalStore(workspace.isolated_database_path)
    try:
        second = AutomationRuleService(second_store, workspace.tasks.__class__(second_store, 10))
        row = second.get_rule(rule_id)
        assert row["name"] == "回读规则"
        assert row["version"] == 1 and not bool(row["enabled"])
        assert row["authorized_version"] is None
        assert second.global_enabled() is False
        second.release_worker_after_shutdown()
    finally:
        second_store.close()


def test_edit_changes_version_and_stale_version_is_rejected_without_write(isolated_rule_lab):
    workspace, adapter = isolated_rule_lab
    rule_id = _confirmed_create(adapter, "版本规则")
    assert adapter.select_rule(rule_id)
    audit_before_noop = int(workspace.tasks.store.connection.execute(
        "SELECT COUNT(*) FROM automation_rule_audit WHERE rule_id=?", (rule_id,),
    ).fetchone()[0])
    assert adapter.prepare_save() == ""
    assert adapter.service.get_rule(rule_id)["version"] == 1
    assert int(workspace.tasks.store.connection.execute(
        "SELECT COUNT(*) FROM automation_rule_audit WHERE rule_id=?", (rule_id,),
    ).fetchone()[0]) == audit_before_noop
    adapter.set_draft_name("版本规则二版")
    adapter.set_draft_description("更新后的说明。")
    token = adapter.prepare_save()
    assert token and adapter.confirm_intent(token)
    assert adapter.service.get_rule(rule_id)["version"] == 2
    assert not bool(adapter.service.get_rule(rule_id)["enabled"])

    from super_brain.automation_rules import RuleAuthorizationError
    with pytest.raises(RuleAuthorizationError):
        adapter.service.update_rule(rule_id, 1, "旧版本覆盖", "不允许", adapter.fixed_definition)
    current = adapter.service.get_rule(rule_id)
    assert current["name"] == "版本规则二版" and current["version"] == 2
    assert _counts(workspace.tasks.store) == {k: 0 for k in _counts(workspace.tasks.store)}


def test_delete_is_soft_and_history_remains_readable(isolated_rule_lab):
    workspace, adapter = isolated_rule_lab
    rule_id = _confirmed_create(adapter, "待删除规则")
    assert adapter.select_rule(rule_id)
    token = adapter.prepare_delete()
    assert token and adapter.confirm_intent(token)
    assert "软删除" in adapter.status
    assert adapter.service.get_rule(rule_id) is None
    deleted = next(row for row in adapter.service.list_rules(include_deleted=True) if row["rule_id"] == rule_id)
    assert deleted["deleted_at_utc"]
    assert not bool(deleted["enabled"]) and deleted["authorized_version"] is None
    assert deleted["version"] == 2

    recovered_id = _confirmed_create(adapter, "复核后删除")
    assert adapter.select_rule(recovered_id)
    original_verify = adapter._verify_operation
    adapter._verify_operation = lambda *_args, **_kwargs: (_ for _ in ()).throw(
        OSError("synthetic delete readback interruption")
    )
    recovery_token = adapter.prepare_delete()
    assert recovery_token and adapter.confirm_intent(recovery_token) is False
    assert adapter.unresolved is True
    assert adapter.service.get_rule(recovered_id) is None
    adapter._verify_operation = original_verify
    assert adapter.review_unresolved() is True
    assert adapter.unresolved is False
    assert adapter.selected_rule_id == ""
    recovered_history = next(
        row for row in adapter.service.list_rules(include_deleted=True)
        if row["rule_id"] == recovered_id
    )
    assert recovered_history["deleted_at_utc"] and recovered_history["version"] == 2
    assert _counts(workspace.tasks.store) == {k: 0 for k in _counts(workspace.tasks.store)}


def test_cancel_and_replaced_confirmation_tokens_have_zero_write_effects(isolated_rule_lab):
    workspace, adapter = isolated_rule_lab
    store = workspace.tasks.store
    before_rows = int(store.connection.execute("SELECT COUNT(*) FROM automation_rules").fetchone()[0])
    before_audit = int(store.connection.execute("SELECT COUNT(*) FROM automation_rule_audit").fetchone()[0])
    before_side = _counts(store)

    assert adapter.begin_new()
    adapter.set_draft_name("取消规则")
    adapter.set_draft_description("不应保存。")
    cancelled = adapter.prepare_save()
    assert cancelled and adapter.cancel_intent(cancelled)
    assert adapter.confirm_intent(cancelled) is False
    assert int(store.connection.execute("SELECT COUNT(*) FROM automation_rules").fetchone()[0]) == before_rows
    assert int(store.connection.execute("SELECT COUNT(*) FROM automation_rule_audit").fetchone()[0]) == before_audit

    adapter.set_draft_name("旧确认")
    adapter.set_draft_description("已被替换。")
    old_token = adapter.prepare_save()
    adapter.set_draft_name("新确认")
    adapter.set_draft_description("仍然有效。")
    new_token = adapter.prepare_save()
    assert old_token and new_token and old_token != new_token
    assert adapter.confirm_intent(old_token) is False
    assert adapter.pending_token == new_token
    assert adapter.confirm_intent(new_token) is True
    assert adapter.confirm_intent(new_token) is False
    assert _counts(store) == before_side
    assert len(adapter.service.list_rules()) == 1


def test_invalid_fields_are_rejected_before_rule_or_audit_write(isolated_rule_lab):
    workspace, adapter = isolated_rule_lab
    store = workspace.tasks.store
    before = (store.connection.total_changes,
              int(store.connection.execute("SELECT COUNT(*) FROM automation_rules").fetchone()[0]),
              int(store.connection.execute("SELECT COUNT(*) FROM automation_rule_audit").fetchone()[0]))
    adapter.begin_new()
    adapter.set_draft_name("\u0000非法名称")
    adapter.set_draft_description("说明")
    token = adapter.prepare_save()
    assert token == ""
    after = (store.connection.total_changes,
             int(store.connection.execute("SELECT COUNT(*) FROM automation_rules").fetchone()[0]),
             int(store.connection.execute("SELECT COUNT(*) FROM automation_rule_audit").fetchone()[0]))
    assert after == before
    assert "名称" in adapter.status or "规则" in adapter.status
    assert not hasattr(adapter, "set_rule_enabled")
    assert not hasattr(adapter, "set_global_enabled")


def test_v1_transaction_failure_is_reported_and_verified_as_not_committed(isolated_rule_lab):
    workspace, adapter = isolated_rule_lab
    connection = workspace.tasks.store.connection
    connection.execute("""
        CREATE TEMP TRIGGER reject_rule_audit BEFORE INSERT ON automation_rule_audit
        WHEN NEW.event_name = 'rule_created'
        BEGIN SELECT RAISE(ABORT, 'synthetic write rejection'); END
    """)
    before_rows = int(connection.execute("SELECT COUNT(*) FROM automation_rules").fetchone()[0])
    before_runs = _counts(workspace.tasks.store)
    adapter.begin_new()
    adapter.set_draft_name("写入失败规则")
    adapter.set_draft_description("数据库触发器将拒绝审计写入。")
    token = adapter.prepare_save()
    assert token
    assert adapter.confirm_intent(token) is False
    assert adapter.unresolved is False
    assert int(connection.execute("SELECT COUNT(*) FROM automation_rules").fetchone()[0]) == before_rows
    assert _counts(workspace.tasks.store) == before_runs
    assert "未保存" in adapter.status or "失败" in adapter.status


def test_postwrite_readback_failure_blocks_all_writes_until_readonly_review(isolated_rule_lab):
    workspace, adapter = isolated_rule_lab
    original = adapter._verify_operation

    def fail_once(*_args, **_kwargs):
        raise OSError("synthetic readback interruption")

    adapter._verify_operation = fail_once
    adapter.begin_new()
    adapter.set_draft_name("未决规则")
    adapter.set_draft_description("结果必须人工只读复核。")
    token = adapter.prepare_save()
    assert token and adapter.confirm_intent(token) is False
    assert adapter.unresolved is True
    assert adapter._unresolved["phase"] == "post_write_unknown"
    rows_before = int(workspace.tasks.store.connection.execute(
        "SELECT COUNT(*) FROM automation_rules WHERE deleted_at_utc IS NULL"
    ).fetchone()[0])
    assert adapter.prepare_save() == ""
    assert adapter.select_rule("anything") is False
    assert int(workspace.tasks.store.connection.execute(
        "SELECT COUNT(*) FROM automation_rules WHERE deleted_at_utc IS NULL"
    ).fetchone()[0]) == rows_before == 1

    adapter._verify_operation = original
    assert adapter.review_unresolved() is True
    assert adapter.unresolved is False
    assert len(adapter.service.list_rules()) == 1
    assert _counts(workspace.tasks.store) == {k: 0 for k in _counts(workspace.tasks.store)}


def test_prewrite_confirmation_read_failure_recovers_readonly_for_create_update_delete(isolated_rule_lab):
    import sqlite3

    workspace, adapter = isolated_rule_lab
    store = workspace.tasks.store

    def fail_confirm_read(token):
        original_capture = adapter._capture_facts
        changes_before = store.connection.total_changes

        def unavailable():
            raise sqlite3.OperationalError("synthetic pre-write read outage")

        adapter._capture_facts = unavailable
        try:
            assert adapter.confirm_intent(token) is False
            assert adapter.unresolved is True
            assert adapter._unresolved["phase"] == "pre_write_read"
            assert adapter.review_unresolved() is False
            assert adapter.close() is False
        finally:
            adapter._capture_facts = original_capture

        assert adapter.review_unresolved() is True
        assert adapter.unresolved is False
        assert "写入前" in adapter.status
        assert store.connection.total_changes == changes_before

    # Create: the failure occurs after the user saw the confirmation but
    # before V1 create_rule is called.
    audit_rows_before = int(store.connection.execute(
        "SELECT COUNT(*) FROM automation_rule_audit"
    ).fetchone()[0])
    assert adapter.begin_new()
    adapter.set_draft_name("确认前读取失败的新规则")
    adapter.set_draft_description("只读恢复应确认没有创建记录。")
    create_token = adapter.prepare_save()
    assert create_token
    fail_confirm_read(create_token)
    assert adapter.dirty is True
    assert adapter.draft_name == "确认前读取失败的新规则"
    assert adapter.service.list_rules() == []
    assert int(store.connection.execute(
        "SELECT COUNT(*) FROM automation_rule_audit"
    ).fetchone()[0]) == audit_rows_before

    adapter.cancel_draft()
    rule_id = _confirmed_create(adapter, "确认前读取失败的编辑规则")
    assert adapter.select_rule(rule_id)
    adapter.set_draft_name("不得被旧确认覆盖")
    update_token = adapter.prepare_save()
    assert update_token
    fail_confirm_read(update_token)
    assert adapter.dirty is True
    assert adapter.draft_name == "不得被旧确认覆盖"
    current = adapter.service.get_rule(rule_id)
    assert current["name"] == "确认前读取失败的编辑规则"
    assert current["version"] == 1
    adapter.cancel_draft()

    assert adapter.select_rule(rule_id)
    delete_token = adapter.prepare_delete()
    assert delete_token
    fail_confirm_read(delete_token)
    current = adapter.service.get_rule(rule_id)
    assert current is not None and current["version"] == 1
    assert current["deleted_at_utc"] is None
    assert adapter.close() is True


def test_default_session_does_not_construct_automation_service():
    import ast

    source = (APP_ROOT / "main.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    imports = [
        node for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module == "domain.automation_rule_lab"
    ]
    assert len(imports) == 1
    assert any(
        isinstance(parent, ast.If)
        and isinstance(parent.test, ast.Attribute)
        and parent.test.attr == "dev_automation_lab"
        and imports[0] in list(ast.walk(parent.body[0]))
        for parent in ast.walk(tree)
    )
    assert "automation_rules = AutomationRuleBridge(automation_adapter)" in source


def test_qml_lab_can_create_rule_only_after_explicit_confirmation(qapp, isolated_rule_lab):
    from PySide6.QtCore import QCoreApplication, QPoint, QPointF, QUrl, Qt, QObject
    from PySide6.QtQuickControls2 import QQuickStyle
    from PySide6.QtQml import QQmlApplicationEngine, QQmlComponent
    from PySide6.QtTest import QTest
    from automation_rule_bridge import AutomationRuleBridge

    workspace, adapter = isolated_rule_lab
    QQuickStyle.setStyle("Basic")
    bridge = AutomationRuleBridge(adapter)
    engine = QQmlApplicationEngine()
    context = engine.rootContext()
    context.setContextProperty("automationRules", bridge)
    engine.addImportPath(str(APP_ROOT / "qml"))
    source = b'''import QtQuick\nimport QtQuick.Window\nimport "pages"\nWindow { width: 900; height: 650; visible: true; AutomationPage { anchors.fill: parent } }'''
    component = QQmlComponent(engine)
    component.setData(source, QUrl.fromLocalFile(str(APP_ROOT / "qml" / "function-closure01-test.qml")))
    window = component.create()
    assert window is not None, " | ".join(error.toString() for error in component.errors())
    try:
        QCoreApplication.processEvents()
        def find(name):
            found = window.findChild(QObject, name)
            if found is not None:
                return found
            stack = [window.contentItem()]
            while stack:
                item = stack.pop()
                if item.objectName() == name:
                    return item
                stack.extend(item.childItems())
            raise AssertionError(f"missing QML object: {name}")

        def click(item):
            point = item.mapToScene(QPointF(item.width() / 2, item.height() / 2))
            QTest.mouseClick(window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                             QPoint(round(point.x()), round(point.y())))
            QCoreApplication.processEvents()

        click(find("automationStartNewRule"))
        field = find("automationLabRuleName")
        field.forceActiveFocus()
        QTest.keyClick(window, Qt.Key.Key_R)
        description = find("automationLabRuleDescription")
        description.forceActiveFocus()
        QTest.keyClick(window, Qt.Key.Key_D)
        click(find("automationSaveRuleDisabled"))
        QCoreApplication.processEvents()
        assert find("automationRuleConfirmDialog").property("visible") is True
        preview = find("automationRulePreviewSummary").property("text")
        assert "规则名称：“r”" in preview
        assert "说明：d" in preview
        assert "手动触发 → 本地记录（固定）" in preview
        assert "新建 v1" in preview
        assert adapter.service.list_rules() == []
        click(find("automationRuleConfirm"))
        QCoreApplication.processEvents()
        rules = adapter.service.list_rules()
        assert len(rules) == 1 and rules[0]["name"] == "r"
        assert rules[0]["description"] == "d"
        assert rules[0]["version"] == 1 and not bool(rules[0]["enabled"])
        assert adapter.service.global_enabled() is False
        assert _counts(workspace.tasks.store) == {k: 0 for k in _counts(workspace.tasks.store)}
    finally:
        window.close()
        QCoreApplication.processEvents()
        engine.deleteLater()
        QCoreApplication.processEvents()


@pytest.fixture(scope="module")
def qapp():
    assert os.environ.get("QT_QPA_PLATFORM") == "offscreen"
    assert os.environ.get("QT_QUICK_BACKEND") == "software"
    from PySide6.QtQuickControls2 import QQuickStyle
    from PySide6.QtGui import QGuiApplication
    QQuickStyle.setStyle("Basic")
    return QGuiApplication.instance() or QGuiApplication([])
