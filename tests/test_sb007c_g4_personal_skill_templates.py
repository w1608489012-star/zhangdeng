from __future__ import annotations

import json
import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

import pytest

from super_brain.automation import WorkspaceService
from super_brain.navigation import NAVIGATION_FEATURES
from super_brain.personal_skill_templates import (
    MAX_CONFIG_BYTES,
    PersonalSkillTemplateError,
    PersonalSkillTemplateService,
    PersonalSkillTemplateStore,
    PersonalSkillTemplateStoreError,
    WORKSPACE_TARGET_PARAMETER,
    example_workflow_template,
    example_workspace_approval_template,
)
from super_brain.quick_commands import BuiltinCommandProvider
from super_brain.skills import SkillRegistry
from super_brain.storage import LocalStore
from super_brain.tasking import TaskService
from super_brain.workflow import WorkflowAuthorizationError, WorkflowService


def _services(tmp_path: Path):
    store = LocalStore(tmp_path / "main.sqlite3")
    tasks = TaskService(store, 10)
    workflows = WorkflowService(store, tasks)
    service = PersonalSkillTemplateService(store, tasks, tmp_path / "local-data", workflows)
    return store, tasks, workflows, service


def _application(tasks: TaskService, tmp_path: Path, name: str = "Fixture.exe") -> tuple[int, Path]:
    executable = tmp_path / name
    executable.write_bytes(b"fixture executable; it must never be launched by template creation")
    return tasks.register_application(str(executable)), executable


def _workspace(tasks: TaskService, tmp_path: Path, name: str = "工作空间") -> tuple[str, int, Path]:
    app_id, executable = _application(tasks, tmp_path, f"{name}.exe")
    workspace_id = WorkspaceService(tasks).create_workspace(
        name, "G4 隔离测试配置", [("application", app_id)],
    )
    return workspace_id, app_id, executable


def test_workspace_card_persists_then_only_creates_existing_workspace_configuration(tmp_path: Path):
    store, tasks, _workflows, service = _services(tmp_path)
    app_id, executable = _application(tasks, tmp_path)
    before_task_count = store.connection.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]
    try:
        card = service.create_workspace_card(
            "晨间工作", "打开已授权的工作目标", [("application", app_id)],
        )
        assert card["enabled"] is False
        assert service.templates.path.exists()
        assert str(executable) not in service.templates.path.read_text(encoding="utf-8")
        assert service.templates.path.read_text(encoding="utf-8").find("target_id") >= 0
        reloaded = PersonalSkillTemplateService(store, tasks, service.templates.data_dir, _workflows)
        persisted = reloaded.get_card(card["card_id"])
        assert persisted == card
        with pytest.raises(PersonalSkillTemplateError, match="已停用"):
            reloaded.prepare_invocation(card["card_id"], 1, output_name="调用")

        enabled = reloaded.set_card_enabled(card["card_id"], 1, True)
        assert enabled["enabled"] is True and enabled["version"] == 2
        preview = reloaded.prepare_invocation(
            card["card_id"], enabled["version"], output_name="晨间工作副本",
        )
        assert preview.kind == "workspace"
        assert "逐项复核" in " ".join(preview.dependencies)
        result = reloaded.materialize(preview, user_confirmed=True)
        assert result.kind == "workspace"
        created = store.workspace(result.target_id)
        assert created is not None and created["name"] == "晨间工作副本"
        assert store.workspace_items(result.target_id)[0]["target_id"] == app_id
        assert store.connection.execute("SELECT COUNT(*) FROM workspace_runs").fetchone()[0] == 0
        assert store.connection.execute("SELECT COUNT(*) FROM tasks").fetchone()[0] == before_task_count
        assert executable.read_bytes().startswith(b"fixture executable")

        reloaded.delete_card(card["card_id"], enabled["version"], user_confirmed=True)
        assert store.workspace(result.target_id) is not None
    finally:
        store.close()


def test_workspace_template_directory_target_requires_existing_open_permission(tmp_path: Path):
    store, tasks, _workflows, service = _services(tmp_path)
    directory = tmp_path / "authorized-folder"
    directory.mkdir()
    directory_id = tasks.register_file_directory(
        str(directory), allow_search=False, allow_rename=False, allow_open_directory=True,
    )
    try:
        card = service.create_workspace_card(
            "资料入口", "只引用已授权目录", [("directory", directory_id)],
        )
        assert service.card_status(card)["available"]
        tasks.set_file_directory_grant(
            directory_id, "filesystem.open_directory", "filesystem.open_directory", False,
        )
        assert not service.card_status(card)["available"]
        with pytest.raises(PersonalSkillTemplateError):
            service.prepare_invocation(card["card_id"], 1, output_name="不应生成")
        assert store.connection.execute("SELECT COUNT(*) FROM workspaces").fetchone()[0] == 0
    finally:
        store.close()


def test_preview_is_one_shot_and_stale_after_target_revocation_or_card_edit(tmp_path: Path):
    store, tasks, _workflows, service = _services(tmp_path)
    app_id, _executable = _application(tasks, tmp_path)
    try:
        card = service.create_workspace_card("卡片", "说明", [("application", app_id)])
        card = service.set_card_enabled(card["card_id"], 1, True)
        old_preview = service.prepare_invocation(card["card_id"], card["version"], output_name="旧预览")
        service.update_card(
            card["card_id"], card["version"], "卡片改版", "新说明",
            {"items": [{"target_type": "application", "target_id": app_id}]}, [],
        )
        with pytest.raises(PersonalSkillTemplateError, match="旧预览失效"):
            service.materialize(old_preview, user_confirmed=True)
        assert store.connection.execute("SELECT COUNT(*) FROM workspaces").fetchone()[0] == 0

        current = service.get_card(card["card_id"])
        assert current is not None
        pending = service.prepare_invocation(
            current["card_id"], current["version"], output_name="撤权后不得生成",
        )
        tasks.set_application_enabled(app_id, False)
        with pytest.raises(PersonalSkillTemplateError):
            service.materialize(pending, user_confirmed=True)
        assert store.connection.execute("SELECT COUNT(*) FROM workspaces").fetchone()[0] == 0
    finally:
        store.close()


def test_cancelled_or_replayed_preview_never_creates_workspace(tmp_path: Path):
    store, tasks, _workflows, service = _services(tmp_path)
    app_id, _executable = _application(tasks, tmp_path)
    try:
        card = service.create_workspace_card("可取消", "说明", [("application", app_id)])
        card = service.set_card_enabled(card["card_id"], card["version"], True)
        preview = service.prepare_invocation(card["card_id"], card["version"], output_name="取消")
        service.discard_preview(preview)
        with pytest.raises(PersonalSkillTemplateError, match="取消、过期或已使用"):
            service.materialize(preview, user_confirmed=True)
        replay = service.prepare_invocation(card["card_id"], card["version"], output_name="一次性")
        service.materialize(replay, user_confirmed=True)
        with pytest.raises(PersonalSkillTemplateError, match="取消、过期或已使用"):
            service.materialize(replay, user_confirmed=True)
        assert store.connection.execute("SELECT COUNT(*) FROM workspaces").fetchone()[0] == 1
        assert store.connection.execute("SELECT COUNT(*) FROM workspace_runs").fetchone()[0] == 0
    finally:
        store.close()


def test_new_preview_invalidates_other_window_preview_for_same_card(tmp_path: Path):
    store, tasks, _workflows, service = _services(tmp_path)
    app_id, _executable = _application(tasks, tmp_path)
    try:
        card = service.create_workspace_card("双窗口", "重复提交保护", [("application", app_id)])
        card = service.set_card_enabled(card["card_id"], card["version"], True)
        first_window = service.prepare_invocation(
            card["card_id"], card["version"], output_name="窗口一",
        )
        second_window = service.prepare_invocation(
            card["card_id"], card["version"], output_name="窗口二",
        )
        with pytest.raises(PersonalSkillTemplateError, match="取消、过期或已使用"):
            service.materialize(first_window, user_confirmed=True)
        service.materialize(second_window, user_confirmed=True)
        assert store.connection.execute("SELECT COUNT(*) FROM workspaces").fetchone()[0] == 1
    finally:
        store.close()


def test_workflow_card_validates_template_and_creates_disabled_unapproved_workflow_only(tmp_path: Path):
    store, tasks, workflows, service = _services(tmp_path)
    workspace_id, _app_id, executable = _workspace(tasks, tmp_path)
    try:
        definition = example_workspace_approval_template()
        card = service.create_workflow_card(
            "安全工作流模板", "设备检查后等待审批", definition, [workspace_id],
        )
        assert card["enabled"] is False
        assert card["template"]["definition"]["steps"][1]["type"] == "approval"
        card = service.set_card_enabled(card["card_id"], card["version"], True)
        preview = service.prepare_invocation(
            card["card_id"], card["version"], output_name="由模板生成",
            selected_workspace_id=workspace_id,
        )
        assert any("审批" in line for line in preview.plan_lines)
        assert any("工作空间目标" in line for line in preview.plan_lines)
        result = service.materialize(preview, user_confirmed=True)
        workflow = workflows.get_workflow(result.target_id)
        assert workflow is not None
        assert not workflow["enabled"]
        assert workflow["authorized_version"] is None
        steps = workflow["definition"]["steps"]
        assert steps[1]["type"] == "approval"
        assert steps[2]["type"] == "workspace_launch"
        assert steps[1]["workspace_id"] == workspace_id == steps[2]["workspace_id"]
        assert store.connection.execute("SELECT COUNT(*) FROM workflow_runs").fetchone()[0] == 0
        assert store.connection.execute("SELECT COUNT(*) FROM workspace_runs").fetchone()[0] == 0
        assert executable.read_bytes().startswith(b"fixture executable")
        with pytest.raises(WorkflowAuthorizationError):
            workflows.start_run(result.target_id, expected_version=1, user_confirmed=True)
        assert store.connection.execute("SELECT COUNT(*) FROM workflow_runs").fetchone()[0] == 0
    finally:
        store.close()


def test_workflow_target_replacement_requires_explicit_choice_and_version_recheck(tmp_path: Path):
    store, tasks, workflows, service = _services(tmp_path)
    first_id, _first_app, _ = _workspace(tasks, tmp_path, "第一工作空间")
    second_id, _second_app, _ = _workspace(tasks, tmp_path, "第二工作空间")
    try:
        card = service.create_workflow_card(
            "可替换目标", "只能从绑定目标中选", example_workspace_approval_template(),
            [first_id, second_id],
        )
        card = service.set_card_enabled(card["card_id"], card["version"], True)
        with pytest.raises(PersonalSkillTemplateError, match="明确选择"):
            service.prepare_invocation(card["card_id"], card["version"], output_name="需选择")
        preview = service.prepare_invocation(
            card["card_id"], card["version"], output_name="换到第二个",
            selected_workspace_id=second_id,
        )
        assert any(second_id in line for line in preview.plan_lines)
        row = store.workspace(second_id)
        items = [(str(item["target_type"]), int(item["target_id"]))
                 for item in store.workspace_items(second_id)]
        WorkspaceService(tasks).update_workspace(
            second_id, str(row["name"]), "版本已变化", items,
        )
        with pytest.raises(PersonalSkillTemplateError, match="已变化"):
            service.materialize(preview, user_confirmed=True)
        assert workflows.list_workflows() == []
        assert store.connection.execute("SELECT COUNT(*) FROM workflow_runs").fetchone()[0] == 0
    finally:
        store.close()


@pytest.mark.parametrize("bad_definition", [
    {"on_failure": "stop", "steps": [
        {"id": "a", "type": "device_status"},
        {"id": "b", "type": "run_shell", "command": "whoami"},
    ]},
    {"on_failure": "stop", "steps": [
        {"id": "a", "type": "device_status", "python": "__import__('os').system('id')"},
        {"id": "b", "type": "diagnostic_summary"},
    ]},
    {"on_failure": "continue", "steps": [
        {"id": "a", "type": "device_status"}, {"id": "b", "type": "diagnostic_summary"},
    ]},
    {"on_failure": "stop", "steps": [
        {"id": "a", "type": "device_status"},
    ]},
])
def test_unreviewed_or_invalid_workflow_templates_are_rejected(tmp_path: Path, bad_definition):
    store, tasks, workflows, service = _services(tmp_path)
    try:
        with pytest.raises(PersonalSkillTemplateError):
            service.create_workflow_card("非法模板", "拒绝", bad_definition, [])
        assert service.list_cards() == []
        assert workflows.list_workflows() == []
        assert store.connection.execute("SELECT COUNT(*) FROM workflow_runs").fetchone()[0] == 0
    finally:
        store.close()


def test_workspace_card_rejects_duplicate_missing_and_unavailable_targets(tmp_path: Path):
    store, tasks, _workflows, service = _services(tmp_path)
    app_id, _executable = _application(tasks, tmp_path)
    try:
        with pytest.raises(PersonalSkillTemplateError, match="重复"):
            service.create_workspace_card(
                "重复", "拒绝", [("application", app_id), ("application", app_id)],
            )
        with pytest.raises(PersonalSkillTemplateError):
            service.create_workspace_card("缺失", "拒绝", [("application", 9999)])
        tasks.set_application_enabled(app_id, False)
        with pytest.raises(PersonalSkillTemplateError):
            service.create_workspace_card("撤权", "拒绝", [("application", app_id)])
        assert service.list_cards() == []
    finally:
        store.close()


def test_card_copy_edit_disable_delete_do_not_change_created_workflow_history(tmp_path: Path):
    store, tasks, workflows, service = _services(tmp_path)
    try:
        card = service.create_workflow_card(
            "设备示例", "只读", example_workflow_template(), [],
        )
        copied = service.copy_card(card["card_id"], "副本")
        assert copied["enabled"] is False and copied["version"] == 1
        card = service.set_card_enabled(card["card_id"], 1, True)
        edited = service.update_card(
            card["card_id"], card["version"], "设备示例新版", "说明已更新",
            {"definition": example_workflow_template()}, [],
        )
        assert edited["version"] == card["version"] + 1
        disabled = service.set_card_enabled(edited["card_id"], edited["version"], False)
        assert not disabled["enabled"]
        preview_blocked = False
        with pytest.raises(PersonalSkillTemplateError, match="已停用"):
            service.prepare_invocation(disabled["card_id"], disabled["version"], output_name="不执行")
        service.delete_card(copied["card_id"], copied["version"], user_confirmed=True)
        assert len(service.list_cards()) == 1
        assert workflows.list_workflows() == []
        assert store.connection.execute("SELECT COUNT(*) FROM workflow_runs").fetchone()[0] == 0
    finally:
        store.close()


def test_concurrent_card_edits_use_version_compare_and_swap(tmp_path: Path):
    store = PersonalSkillTemplateStore(tmp_path / "config")
    card = store.create(
        "workflow", "并发卡", "版本检查",
        {"definition": example_workflow_template()}, [],
    )
    second_store = PersonalSkillTemplateStore(tmp_path / "config")
    barrier = threading.Barrier(2)

    def update(which: PersonalSkillTemplateStore, name: str):
        barrier.wait()
        try:
            return which.update(
                card["card_id"], 1, name, "并发版本", {"definition": example_workflow_template()}, [],
            )
        except PersonalSkillTemplateError as exc:
            return exc

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(lambda pair: update(*pair), [(store, "编辑甲"), (second_store, "编辑乙")]))
    assert sum(not isinstance(item, Exception) for item in outcomes) == 1
    assert sum(isinstance(item, PersonalSkillTemplateError) for item in outcomes) == 1
    assert store.get_card(card["card_id"])["version"] == 2


def test_corrupt_duplicate_or_oversized_config_fails_closed_without_overwrite(tmp_path: Path):
    data_dir = tmp_path / "broken-config"
    data_dir.mkdir()
    store = PersonalSkillTemplateStore(data_dir)
    store.path.write_text('{"schema_version":1,"schema_version":1,"cards":[]}', encoding="utf-8")
    original = store.path.read_bytes()
    with pytest.raises(PersonalSkillTemplateStoreError):
        store.list_cards()
    with pytest.raises(PersonalSkillTemplateStoreError):
        store.create("workflow", "安全示例", "", {"definition": example_workflow_template()}, [])
    assert store.path.read_bytes() == original

    store.path.write_bytes(b" " * (MAX_CONFIG_BYTES + 1))
    oversized = store.path.read_bytes()
    with pytest.raises(PersonalSkillTemplateStoreError, match="大小上限"):
        store.list_cards()
    assert store.path.read_bytes() == oversized


def test_atomic_write_failure_preserves_previous_template_file(tmp_path: Path, monkeypatch):
    import super_brain.personal_skill_templates as module

    store = PersonalSkillTemplateStore(tmp_path / "atomic")
    card = store.create("workflow", "保留", "旧值", {"definition": example_workflow_template()}, [])
    previous = store.path.read_bytes()

    def fail_replace(_source, _destination):
        raise OSError("injected replace failure")

    monkeypatch.setattr(module.os, "replace", fail_replace)
    with pytest.raises(PersonalSkillTemplateStoreError, match="保存失败"):
        store.update(card["card_id"], 1, "新值", "不能部分写入",
                     {"definition": example_workflow_template()}, [])
    assert store.path.read_bytes() == previous
    assert not list(store.data_dir.glob(".personal-skill-templates-*.tmp"))


def test_templates_do_not_change_main_or_private_database_schema_or_store_private_paths(tmp_path: Path):
    store, tasks, _workflows, service = _services(tmp_path)
    app_id, executable = _application(tasks, tmp_path)
    try:
        card = service.create_workspace_card("隐私卡", "只存 ID 与摘要", [("application", app_id)])
        payload = service.templates.path.read_text(encoding="utf-8")
        assert str(executable.resolve()) not in payload
        assert str(tmp_path.resolve()) not in payload
        assert store.connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='workspace_runs'",
        ).fetchone() is not None
        assert store.schema_version == 12
        assert not (tmp_path / "local-data" / "personal-knowledge.sqlite3").exists()
        assert card["bindings"][0]["revision"] in payload
    finally:
        store.close()


def test_navigation_and_command_center_expose_only_a_route_to_the_existing_center(tmp_path: Path):
    store, tasks, _workflows, _service = _services(tmp_path)
    try:
        features = {item.feature_id: item for item in NAVIGATION_FEATURES}
        assert "personal.skills" in features
        assert features["personal.skills"].skill_ids == ()
        commands = {item.command_id: item for item in BuiltinCommandProvider(tasks).commands()}
        command = commands["quick.personal.skills"]
        assert command.action == "personal_skills"
        assert command.required_skill is None
        assert command.enabled
    finally:
        store.close()
