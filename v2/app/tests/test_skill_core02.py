"""Reviewed offscreen tests for fixed workflow-type personal skill cards.

All mutations target a temporary SQLite session and non-runnable synthetic
workspaces. No workflow steps, applications, files, or real user data are run.
"""
from __future__ import annotations

import json
import os
from contextlib import contextmanager
from pathlib import Path
import sys
import tempfile
import unittest

import pytest

os.environ["QT_QPA_PLATFORM"] = "offscreen"

APP_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = APP_ROOT.parents[1]
PERSONAL_SKILLS_QML_SHA256 = "aedf5f79e6281bfa554889f4e35f9a80e4bdfbce9f6b6643633d52120beadd1a"
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))
if str(REPOSITORY_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT / "src"))

from PySide6.QtCore import QCoreApplication, QObject, QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine, QQmlComponent
from PySide6.QtQuickControls2 import QQuickStyle
from PySide6.QtTest import QTest

from domain.personal_skill_lab import PersonalSkillLabAdapter, SkillLabError
from personal_skill_bridge import PersonalSkillBridge
from shell_bridge import ShellBridge
from workspace_core_bridge import create_isolated_bridge
from super_brain.personal_skill_templates import PersonalSkillTemplateError


@pytest.fixture
def lab():
    core = create_isolated_bridge(REPOSITORY_ROOT)
    adapter = PersonalSkillLabAdapter.create_isolated(core)
    try:
        yield core, adapter
    finally:
        core.close()


def _workflow_rows(adapter):
    return [row for row in adapter.cards if row.get("typeKey") == "workflow"]


def _workspace_choices(adapter):
    return [row for row in adapter.workspace_choices if row.get("available")]


def _create_device(adapter, name="设备整理卡"):
    assert adapter.create_workflow_card("device_info", name, "固定只读步骤示例")
    return next(row for row in _workflow_rows(adapter)
                if row["name"] == name and row["templateKey"] == "device_info")


def _create_approval(adapter, workspace_tokens=None, name="审批流程卡"):
    if workspace_tokens is None:
        workspace_id = _create_workspace_with_target(adapter)
        adapter.refresh()
        workspace_tokens = [row["token"] for row in _workspace_choices(adapter)
                            if _workspace_id(adapter, row) == workspace_id]
    workspace_tokens = list(workspace_tokens)
    assert adapter.create_workflow_card(
        "workspace_approval", name, "只保存配置，不运行步骤",
        "请先检查隔离工作空间计划。", workspace_tokens,
    )
    return next(row for row in _workflow_rows(adapter)
                if row["name"] == name and row["templateKey"] == "workspace_approval")


def _create_workspace_with_target(adapter, name="有目标的合成工作空间", target_type="application"):
    target = next(ref for ref in adapter._target_token_to_ref.values()
                  if ref.target_type == target_type and ref.available)
    return adapter._service.workspaces.create_workspace(
        name, "仅用于技能卡身份回归",
        [(target.target_type, target.target_id)],
    )


def _workspace_with_target(adapter, core, target_type="application"):
    workspace_id = _create_workspace_with_target(adapter, target_type=target_type)
    adapter.refresh()
    return next(row for row in _workspace_choices(adapter)
                if _workspace_id(adapter, row) == workspace_id)


def _workspace_id(adapter, choice):
    return adapter._workspace_token_to_ref[str(choice["token"])].workspace_id


@contextmanager
def _readonly(core):
    uri = Path(core.isolated_database_path).resolve().as_uri() + "?mode=ro"
    connection = __import__("sqlite3").connect(uri, uri=True)
    connection.row_factory = __import__("sqlite3").Row
    connection.execute("PRAGMA query_only=ON")
    try:
        yield connection
    finally:
        connection.close()


def _counts(connection):
    return tuple(int(connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]) for table in (
        "tasks", "workspace_runs", "workflow_runs", "workflows", "workflow_versions", "workflow_config_events",
    ))


def test_fixed_templates_are_v1_workflow_cards_and_workspace_cards_remain_visible(lab):
    _core, adapter = lab
    assert len(adapter.cards) == 1
    assert adapter.cards[0]["typeKey"] == "workspace"
    device = _create_device(adapter)
    approval = _create_approval(adapter)
    assert device["kind"] == "设备信息整理"
    assert device["steps"] == ["读取已有设备状态（本批不运行）", "生成只读诊断摘要（本批不运行）"]
    assert approval["kind"] == "工作空间审批"
    assert approval["steps"] == [
        "检查工作空间配置", "等待人工审批：请先检查隔离工作空间计划。",
        "保存工作空间启动步骤定义（不执行）",
    ]
    assert device["enabled"] is False and approval["enabled"] is False


def test_device_template_crud_edits_only_allowed_fields_and_preserves_fixed_steps(lab):
    _core, adapter = lab
    row = _create_device(adapter)
    token = row["token"]
    card_id, version = adapter._card_token_to_ref[token]
    card = adapter._service.get_card(card_id)
    assert card["template"]["definition"] == {
        "on_failure": "stop", "steps": [
            {"id": "device_status", "type": "device_status"},
            {"id": "diagnostic_summary", "type": "diagnostic_summary"},
        ],
    }
    draft = adapter.begin_edit(token)
    assert draft["templateKey"] == "device_info" and draft["workspaceTokens"] == []
    assert adapter.update_workflow_card(token, "device_info", "设备整理卡二版", "更新说明", "", [])
    updated = next(item for item in _workflow_rows(adapter) if item["name"] == "设备整理卡二版")
    assert updated["version"] == 2 and not updated["enabled"]
    updated_card = adapter._service.get_card(adapter._card_token_to_ref[updated["token"]][0])
    assert [step["type"] for step in updated_card["template"]["definition"]["steps"]] == [
        "device_status", "diagnostic_summary",
    ]
    assert not adapter.update_workflow_card(updated["token"], "device_info", "越界修改", "", "", [
        row["token"] for row in _workspace_choices(adapter)[:1]
    ])
    assert adapter._service.get_card(card_id)["version"] == 2


def test_approval_template_crud_keeps_v1_fixed_step_schema_and_prompt_limit(lab):
    core, adapter = lab
    choice = _workspace_with_target(adapter, core)
    row = _create_approval(adapter, [choice["token"]])
    token = row["token"]
    card_id = adapter._card_token_to_ref[token][0]
    card = adapter._service.get_card(card_id)
    steps = card["template"]["definition"]["steps"]
    assert [step["type"] for step in steps] == ["workspace_check", "approval", "workspace_launch"]
    assert steps[1]["prompt"] == "请先检查隔离工作空间计划。"
    draft = adapter.begin_edit(token)
    assert draft["templateKey"] == "workspace_approval"
    assert len(draft["workspaceTokens"]) == 1
    assert adapter.update_workflow_card(
        token, "workspace_approval", "审批流程卡二版", "更新说明",
        "请核对当前隔离配置后再决定。", draft["workspaceTokens"],
    )
    updated = next(item for item in _workflow_rows(adapter) if item["name"] == "审批流程卡二版")
    assert updated["version"] == 2
    updated_card = adapter._service.get_card(adapter._card_token_to_ref[updated["token"]][0])
    assert updated_card["template"]["definition"]["steps"][1]["prompt"] == "请核对当前隔离配置后再决定。"
    assert not adapter.update_workflow_card(
        updated["token"], "workspace_approval", "超长提示", "", "x" * 301,
        draft["workspaceTokens"],
    )


def test_workspace_binding_uses_opaque_tokens_and_requires_explicit_selection_even_one(lab):
    core, adapter = lab
    choice = _workspace_with_target(adapter, core)
    row = _create_approval(adapter, [choice["token"]])
    assert adapter.set_enabled(row["token"], True)
    row = next(item for item in _workflow_rows(adapter) if item["name"] == row["name"])
    adapter.set_page_active(True)
    assert adapter.prepare_invocation(row["token"], "需明确选择")=={}
    assert "明确选择" in adapter.status
    assert adapter.prepare_invocation(row["token"], "审批配置", choice["token"])["token"]
    assert choice["token"] not in json.dumps(adapter.preview, ensure_ascii=False)
    assert choice["workspaceName"] in json.dumps(adapter.preview, ensure_ascii=False)


def test_multiple_bound_workspaces_require_explicit_current_choice(lab):
    core, adapter = lab
    workspace_ids = [
        _create_workspace_with_target(adapter, f"多目标合成空间 {index}")
        for index in (1, 2)
    ]
    adapter.refresh()
    choices = [row for row in _workspace_choices(adapter)
               if _workspace_id(adapter, row) in workspace_ids]
    assert len(choices) >= 2
    row = _create_approval(adapter, [item["token"] for item in choices[:2]])
    assert adapter.set_enabled(row["token"], True)
    adapter.set_page_active(True)
    current = next(item for item in _workflow_rows(adapter) if item["name"] == row["name"])
    assert adapter.prepare_invocation(current["token"], "未选目标") == {}
    preview = adapter.prepare_invocation(current["token"], "明确第二个", choices[1]["token"])
    assert preview["token"] and choices[1]["workspaceName"] in json.dumps(preview, ensure_ascii=False)


def test_workspace_version_change_invalidates_old_workflow_preview(lab):
    core, adapter = lab
    choice = _workspace_with_target(adapter, core)
    row = _create_approval(adapter, [choice["token"]])
    assert adapter.set_enabled(row["token"], True)
    adapter.set_page_active(True)
    row = next(item for item in _workflow_rows(adapter) if item["name"] == row["name"])
    preview = adapter.prepare_invocation(row["token"], "过期计划", choice["token"])
    assert preview["token"]
    workspace_id = _workspace_id(adapter, choice)
    workspace = core.tasks.store.workspace(workspace_id)
    items = [(str(item["target_type"]), int(item["target_id"]))
             for item in core.tasks.store.workspace_items(workspace_id)]
    core.tasks.store.update_workspace(workspace_id, str(workspace["name"]),
                                      str(workspace["description"]), items)
    assert not adapter.confirm_invocation(preview["token"])
    assert not adapter.unresolved
    assert core.tasks.store.connection.execute("SELECT COUNT(*) FROM workflows").fetchone()[0] == 0
    assert "变化" in adapter.status or "失效" in adapter.status


def test_underlying_synthetic_application_identity_change_invalidates_preview(lab):
    core, adapter = lab
    application = next(ref for ref in adapter._target_token_to_ref.values()
                       if ref.target_type == "application" and ref.available)
    workspace_id = adapter._service.workspaces.create_workspace(
        "身份核验合成空间", "固定合成应用目标", [("application", application.target_id)],
    )
    adapter.refresh()
    choice = next(row for row in _workspace_choices(adapter)
                  if _workspace_id(adapter, row) == workspace_id)
    card = _create_approval(adapter, [choice["token"]], "身份变化卡")
    assert adapter.set_enabled(card["token"], True)
    adapter.set_page_active(True)
    card = next(row for row in _workflow_rows(adapter) if row["name"] == "身份变化卡")
    preview = adapter.prepare_invocation(card["token"], "身份替换不得生成", choice["token"])
    target = core.tasks.store.get_application_target(application.target_id)
    Path(str(target["canonical_path"])).write_bytes(b"Replacement synthetic fixture identity.\n")
    assert not adapter.confirm_invocation(preview["token"])
    assert not adapter.unresolved
    assert core.tasks.store.connection.execute("SELECT COUNT(*) FROM workflows").fetchone()[0] == 0


def test_workflow_cards_support_copy_enable_disable_and_confirmed_delete(lab):
    core, adapter = lab
    device = _create_device(adapter, "可管理设备卡")
    assert adapter.copy_card(device["token"])
    copied = next(row for row in _workflow_rows(adapter) if row["name"] == "可管理设备卡（副本）")
    assert not copied["enabled"] and copied["version"] == 1
    assert adapter.set_enabled(copied["token"], True)
    copied = next(row for row in _workflow_rows(adapter) if row["name"] == "可管理设备卡（副本）")
    assert copied["enabled"]
    assert adapter.set_enabled(copied["token"], False)
    copied = next(row for row in _workflow_rows(adapter) if row["name"] == "可管理设备卡（副本）")
    assert adapter.delete_card(copied["token"], False) is False
    assert any(row["name"] == copied["name"] for row in _workflow_rows(adapter))
    assert adapter.delete_card(copied["token"], True)
    assert not any(row["name"] == copied["name"] for row in _workflow_rows(adapter))
    assert core.tasks.store.connection.execute("SELECT COUNT(*) FROM workflows").fetchone()[0] == 0


def test_workspace_permission_revocation_invalidates_preview(lab):
    core, adapter = lab
    choice = _workspace_with_target(adapter, core)
    row = _create_approval(adapter, [choice["token"]])
    assert adapter.set_enabled(row["token"], True)
    adapter.set_page_active(True)
    row = next(item for item in _workflow_rows(adapter) if item["name"] == row["name"])
    preview = adapter.prepare_invocation(row["token"], "权限撤销", choice["token"])
    assert preview["token"]
    workspace_id = _workspace_id(adapter, choice)
    item = core.tasks.store.workspace_items(workspace_id)[0]
    if item["target_type"] == "application":
        target_id = int(item["target_id"])
        core.tasks.set_application_enabled(target_id, False)
    else:
        target_id = int(item["target_id"])
        core.tasks.set_file_directory_grant(
            target_id, "filesystem.open_directory", "filesystem.open_directory", False,
        )
    assert not adapter.confirm_invocation(preview["token"])
    assert not adapter.unresolved
    assert core.tasks.store.connection.execute("SELECT COUNT(*) FROM workflows").fetchone()[0] == 0


def test_cancel_and_replay_have_zero_workflow_side_effects(lab):
    core, adapter = lab
    choice = _workspace_with_target(adapter, core)
    row = _create_approval(adapter, [choice["token"]])
    assert adapter.set_enabled(row["token"], True)
    adapter.set_page_active(True)
    row = next(item for item in _workflow_rows(adapter) if item["name"] == row["name"])
    with _readonly(core) as db:
        before = _counts(db)
    preview = adapter.prepare_invocation(row["token"], "取消工作流", choice["token"])
    assert adapter.cancel_preview(preview["token"])
    assert not adapter.confirm_invocation(preview["token"])
    with _readonly(core) as db:
        assert _counts(db) == before


def test_confirm_creates_disabled_unauthorized_workflow_and_independent_sqlite_facts(lab):
    core, adapter = lab
    choice = _workspace_with_target(adapter, core)
    row = _create_approval(adapter, [choice["token"]])
    assert adapter.set_enabled(row["token"], True)
    adapter.set_page_active(True)
    row = next(item for item in _workflow_rows(adapter) if item["name"] == row["name"])
    with _readonly(core) as db:
        before = _counts(db)
    preview = adapter.prepare_invocation(row["token"], "生成审批工作流", choice["token"])
    assert preview["token"] and preview["kind"] == "workflow"
    assert adapter.confirm_invocation(preview["token"])
    with _readonly(core) as db:
        after = _counts(db)
        assert after == (before[0], before[1], before[2], before[3] + 1, before[4] + 1, before[5] + 1)
        workflow = db.execute(
            "SELECT workflow_id,name,description,version,enabled,authorized_version FROM workflows WHERE name=?",
            ("生成审批工作流",),
        ).fetchone()
        assert workflow is not None and workflow["version"] == 1
        assert workflow["enabled"] == 0 and workflow["authorized_version"] is None
        version = db.execute(
            "SELECT version,definition_json FROM workflow_versions WHERE workflow_id=?", (workflow["workflow_id"],),
        ).fetchone()
        definition = json.loads(version["definition_json"])
        assert version["version"] == 1
        assert [step["type"] for step in definition["steps"]] == [
            "workspace_check", "approval", "workspace_launch",
        ]
        assert all(step.get("workspace_id") == _workspace_id(adapter, choice) for step in definition["steps"])
        event = db.execute(
            "SELECT workflow_version,event_name,details_json FROM workflow_config_events WHERE workflow_id=?",
            (workflow["workflow_id"],),
        ).fetchall()
        assert len(event) == 1 and event[0]["workflow_version"] == 1 and event[0]["event_name"] == "created"
        assert json.loads(event[0]["details_json"])["step_count"] == 3


def test_confirmation_token_is_one_shot_and_correct_card_identity_is_kept(lab):
    core, adapter = lab
    choice = _workspace_with_target(adapter, core)
    first = _create_approval(adapter, [choice["token"]], "同名卡")
    second = _create_device(adapter, "同名卡")
    assert first["token"] != second["token"]
    assert adapter.set_enabled(first["token"], True)
    adapter.set_page_active(True)
    current = next(row for row in _workflow_rows(adapter) if row["token"] == adapter.selected_token)
    preview = adapter.prepare_invocation(current["token"], "一次性配置", choice["token"])
    assert adapter.confirm_invocation(preview["token"])
    assert not adapter.confirm_invocation(preview["token"])
    assert core.tasks.store.connection.execute("SELECT COUNT(*) FROM workflows").fetchone()[0] == 1


def test_illegal_workflow_steps_and_kind_swaps_are_rejected(lab):
    _core, adapter = lab
    row = _create_device(adapter)
    raw_id = adapter._card_token_to_ref[row["token"]][0]
    card = adapter._service.get_card(raw_id)
    invalid = {"on_failure": "stop", "steps": [
        {"id": "custom", "type": "python", "code": "run shell"},
        {"id": "diagnostic_summary", "type": "diagnostic_summary"},
    ]}
    with pytest.raises(PersonalSkillTemplateError, match="未审核"):
        adapter._service.update_card(raw_id, card["version"], card["name"], card["description"],
                                     {"definition": invalid}, [])
    assert not adapter.update_workflow_card(row["token"], "workspace_approval", "类型替换", "", "", [])
    assert adapter._service.get_card(raw_id)["version"] == 1


def test_stale_card_version_and_target_revision_reject_workflow_preview(lab):
    core, adapter = lab
    choice = _workspace_with_target(adapter, core)
    row = _create_approval(adapter, [choice["token"]])
    card_id = adapter._card_token_to_ref[row["token"]][0]
    assert adapter.set_enabled(row["token"], True)
    adapter.set_page_active(True)
    current = next(row for row in _workflow_rows(adapter) if row["name"] == "审批流程卡")
    adapter._service.update_card(card_id, current["version"], "外部版本", "", 
                                 adapter._service.get_card(card_id)["template"],
                                 adapter._service.get_card(card_id)["bindings"])
    assert adapter.prepare_invocation(current["token"], "旧卡版本", choice["token"]) == {}
    assert adapter._service.get_card(card_id)["name"] == "外部版本"


def test_unknown_workflow_commit_blocks_both_card_kinds_until_readonly_recovery(lab, monkeypatch):
    core, adapter = lab
    choice = _workspace_with_target(adapter, core)
    workflow = _create_approval(adapter, [choice["token"]])
    device = _create_device(adapter)
    assert adapter.set_enabled(workflow["token"], True)
    adapter.set_page_active(True)
    workflow = next(row for row in _workflow_rows(adapter) if row["name"] == workflow["name"])
    preview = adapter.prepare_invocation(workflow["token"], "未知结果工作流", choice["token"])
    original_verify = adapter._verify_created_workflow
    monkeypatch.setattr(adapter, "_verify_created_workflow", lambda *args, **kwargs: False)
    assert not adapter.confirm_invocation(preview["token"])
    assert adapter.unresolved and not adapter.writable
    with pytest.raises(SkillLabError, match="未核验"):
        adapter.set_enabled(device["token"], True)
    with pytest.raises(RuntimeError, match="refused to close"):
        core.close()
    assert core.isolated_database_path.exists()
    monkeypatch.setattr(adapter, "_verify_created_workflow", original_verify)
    assert adapter.verify_unknown()
    assert not adapter.unresolved
    with _readonly(core) as db:
        assert int(db.execute("SELECT COUNT(*) FROM workflows WHERE name=?", ("未知结果工作流",)).fetchone()[0]) == 1
        assert int(db.execute("SELECT COUNT(*) FROM workflow_runs").fetchone()[0]) == 0
    core.close()


def test_workflow_confirmation_rechecks_workspace_identity_before_materialize(lab):
    core, adapter = lab
    choice = _workspace_with_target(adapter, core)
    row = _create_approval(adapter, [choice["token"]])
    assert adapter.set_enabled(row["token"], True)
    adapter.set_page_active(True)
    row = next(item for item in _workflow_rows(adapter) if item["name"] == row["name"])
    preview = adapter.prepare_invocation(row["token"], "身份复核", choice["token"])
    workspace_id = _workspace_id(adapter, choice)
    row = core.tasks.store.workspace(workspace_id)
    items = [(str(item["target_type"]), int(item["target_id"]))
             for item in core.tasks.store.workspace_items(workspace_id)]
    core.tasks.store.update_workspace(workspace_id, "替换后的名称", str(row["description"]), items)
    assert not adapter.confirm_invocation(preview["token"])
    assert core.tasks.store.connection.execute("SELECT COUNT(*) FROM workflows").fetchone()[0] == 0


def _qml_context():
    core = create_isolated_bridge(REPOSITORY_ROOT)
    adapter = PersonalSkillLabAdapter.create_isolated(core)
    bridge = PersonalSkillBridge(adapter)
    QQuickStyle.setStyle("Basic")
    app = QGuiApplication.instance() or QGuiApplication([])
    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty("personalSkills", bridge)
    from personal_knowledge_bridge import PersonalKnowledgeBridge
    engine.rootContext().setContextProperty("personalKnowledge", PersonalKnowledgeBridge())
    engine.addImportPath(str(APP_ROOT / "qml"))
    source = '''
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Window
import "pages"
Window {
    width: 1100; height: 760; visible: true
    property string testRoute: "all"
    ColumnLayout { anchors.fill: parent
        Button { objectName: "backToFeatureList"; text: "返回"; visible: testRoute === "skills"; onClicked: testRoute = "all" }
        Loader { Layout.fillWidth: true; Layout.fillHeight: true; sourceComponent: testRoute === "all" ? allPage : skillPage }
    }
    Component { id: allPage; AllFeaturesPage { onOpenSkills: testRoute = "skills" } }
    Component { id: skillPage; PersonalSkillsPage { } }
}
'''
    component = QQmlComponent(engine)
    component.setData(source.encode("utf-8"), QUrl.fromLocalFile(str(APP_ROOT / "qml" / "skill-core02-test.qml")))
    window = component.create()
    if window is None:
        raise AssertionError("QML load failed: " + " | ".join(error.toString() for error in component.errors()))
    QCoreApplication.processEvents()
    QTest.qWait(20)
    return core, adapter, bridge, engine, window, component, app


def _qml_find(root, name):
    candidates = root.findChildren(QObject, name)
    if candidates:
        visible = [item for item in candidates if callable(getattr(item, "isVisible", None)) and item.isVisible()]
        return visible[0] if visible else candidates[0]
    stack = [root.contentItem()]
    while stack:
        item = stack.pop()
        if item.objectName() == name:
            return item
        stack.extend(item.childItems())
    raise AssertionError(f"missing QML object {name}")


def test_qml_editor_exposes_fixed_template_choices_and_only_allowed_fields(lab):
    core, adapter = lab
    bridge = PersonalSkillBridge(adapter)
    qml = (APP_ROOT / "qml" / "pages" / "PersonalSkillsPage.qml").read_text(encoding="utf-8")
    import hashlib
    assert hashlib.sha256(qml.encode("utf-8")).hexdigest() == PERSONAL_SKILLS_QML_SHA256
    assert "skillTemplateKind" in qml and "skillApprovalPrompt" in qml
    assert "createWorkflowCard" in qml and "updateWorkflowCard" in qml
    assert "不运行" in qml and "不执行工作流步骤" in qml
    assert not hasattr(bridge, "rawDatabasePath")
    assert str(core.isolated_root) not in qml


def test_qml_workflow_card_create_select_preview_cancel_and_confirm_offscreen():
    core, adapter, bridge, engine, window, component, _app = _qml_context()
    try:
        choice = _workspace_with_target(adapter, core)
        choices = _workspace_choices(adapter)
        choice_index = next(index for index, item in enumerate(choices)
                            if item["token"] == choice["token"])
        _qml_find(window, "openPersonalSkills").click()
        QCoreApplication.processEvents()
        _qml_find(window, "newPersonalSkill").click()
        QCoreApplication.processEvents()
        _qml_find(window, "skillTemplateKind").setProperty("currentIndex", 2)
        QCoreApplication.processEvents()
        _qml_find(window, "skillEditorName").setProperty("text", "QML 审批卡")
        _qml_find(window, "skillEditorDescription").setProperty("text", "隔离配置预览")
        _qml_find(window, "skillApprovalPrompt").setProperty("text", "请检查工作空间。")
        assert choices
        _qml_find(window, "skillWorkspaceChoice").setProperty("currentIndex", choice_index)
        QCoreApplication.processEvents()
        _qml_find(window, "addSkillWorkspace").click()
        _qml_find(window, "savePersonalSkill").click()
        QCoreApplication.processEvents()
        assert any(row["name"] == "QML 审批卡" for row in _workflow_rows(adapter)), adapter.status
        card = next(row for row in _workflow_rows(adapter) if row["name"] == "QML 审批卡")
        assert not card["enabled"]
        _qml_find(window, "editPersonalSkill").click()
        QCoreApplication.processEvents()
        _qml_find(window, "skillEditorName").setProperty("text", "QML 审批卡二版")
        _qml_find(window, "skillApprovalPrompt").setProperty("text", "请复核当前合成工作空间。")
        _qml_find(window, "savePersonalSkill").click()
        QCoreApplication.processEvents()
        card = next(row for row in _workflow_rows(adapter) if row["name"] == "QML 审批卡二版")
        assert card["version"] == 2
        _qml_find(window, "togglePersonalSkill").click()
        QCoreApplication.processEvents()
        _qml_find(window, "skillOutputName").setProperty("text", "QML 隔离工作流")
        _qml_find(window, "workflowWorkspaceChoice").setProperty("currentIndex", choice_index)
        QCoreApplication.processEvents()
        _qml_find(window, "previewPersonalSkill").click()
        QCoreApplication.processEvents()
        assert adapter.preview.get("token"), adapter.status
        dialog = _qml_find(window, "skillInvocationConfirmation")
        assert dialog.property("visible")
        assert "停用" in adapter.preview["notice"]
        assert "不会执行工作流" in adapter.preview["notice"]
        token = dialog.property("capturedToken")
        _qml_find(window, "cancelSkillInvocation").click()
        QCoreApplication.processEvents()
        assert not adapter.confirm_invocation(str(token))
        assert core.tasks.store.connection.execute("SELECT COUNT(*) FROM workflows").fetchone()[0] == 0

        row = next(row for row in _workflow_rows(adapter) if row["name"] == "QML 审批卡二版")
        _qml_find(window, "skillOutputName").setProperty("text", "QML 隔离工作流")
        _qml_find(window, "workflowWorkspaceChoice").setProperty("currentIndex", choice_index)
        QCoreApplication.processEvents()
        _qml_find(window, "previewPersonalSkill").click()
        QCoreApplication.processEvents()
        dialog = _qml_find(window, "skillInvocationConfirmation")
        token = dialog.property("capturedToken")
        _qml_find(window, "confirmSkillInvocation").click()
        QCoreApplication.processEvents()
        assert not adapter.confirm_invocation(str(token))
        assert core.tasks.store.connection.execute("SELECT COUNT(*) FROM workflows").fetchone()[0] == 1
        assert core.tasks.store.connection.execute("SELECT COUNT(*) FROM workflow_runs").fetchone()[0] == 0
    finally:
        window.close()
        engine.deleteLater()
        QCoreApplication.processEvents()
        core.close()


def test_qml_device_template_call_generates_configuration_without_running_steps_offscreen():
    core, adapter, bridge, engine, window, component, _app = _qml_context()
    try:
        _qml_find(window, "openPersonalSkills").click()
        QCoreApplication.processEvents()
        _qml_find(window, "newPersonalSkill").click()
        QCoreApplication.processEvents()
        _qml_find(window, "skillTemplateKind").setProperty("currentIndex", 1)
        QCoreApplication.processEvents()
        _qml_find(window, "skillEditorName").setProperty("text", "QML 设备信息卡")
        _qml_find(window, "skillEditorDescription").setProperty("text", "不采集真实设备")
        _qml_find(window, "savePersonalSkill").click()
        QCoreApplication.processEvents()
        assert any(row["name"] == "QML 设备信息卡" for row in _workflow_rows(adapter)), adapter.status
        row = next(row for row in _workflow_rows(adapter) if row["name"] == "QML 设备信息卡")
        assert adapter.set_enabled(row["token"], True)
        bridge.changed.emit()
        QCoreApplication.processEvents()
        _qml_find(window, "skillOutputName").setProperty("text", "QML 设备整理配置")
        QCoreApplication.processEvents()
        _qml_find(window, "previewPersonalSkill").click()
        QCoreApplication.processEvents()
        dialog = _qml_find(window, "skillInvocationConfirmation")
        token = dialog.property("capturedToken")
        assert "只生成" in adapter.preview["notice"]
        assert "读取已有设备状态" in " ".join(adapter.preview["steps"])
        _qml_find(window, "confirmSkillInvocation").click()
        QCoreApplication.processEvents()
        assert not adapter.confirm_invocation(str(token))
        assert core.tasks.store.connection.execute("SELECT COUNT(*) FROM workflows").fetchone()[0] == 1
        assert core.tasks.store.connection.execute("SELECT COUNT(*) FROM workflow_runs").fetchone()[0] == 0
        definition = core.tasks.store.connection.execute(
            "SELECT definition_json FROM workflow_versions"
        ).fetchone()[0]
        assert [item["type"] for item in json.loads(definition)["steps"]] == [
            "device_status", "diagnostic_summary",
        ]
    finally:
        window.close()
        engine.deleteLater()
        QCoreApplication.processEvents()
        core.close()


def test_workflow_template_and_preview_never_expose_full_workspace_ids_or_paths(lab):
    core, adapter = lab
    choice = _workspace_with_target(adapter, core)
    row = _create_approval(adapter, [choice["token"]])
    serialized = json.dumps({"cards": adapter.cards, "workspaces": adapter.workspace_choices}, ensure_ascii=False)
    assert _workspace_id(adapter, choice) not in serialized
    assert str(core.isolated_root) not in serialized
    assert str(core.isolated_database_path) not in serialized
    assert "workflow_id" not in serialized and "card_id" not in serialized

