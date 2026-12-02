"""Reviewed offscreen tests for the isolated workspace-skill vertical slice.

No child process, Tk window, desktop API, real user data, workflow run, or
application execution is used. Business tests use V1 services and a fresh
SQLite database owned by WorkspaceCore's temporary resource scope.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

import pytest

os.environ["QT_QPA_PLATFORM"] = "offscreen"

APP_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = APP_ROOT.parents[1]
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))
if str(REPOSITORY_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT / "src"))

from PySide6.QtCore import QCoreApplication, QObject, Qt, QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine, QQmlComponent
from PySide6.QtQuickControls2 import QQuickStyle
from PySide6.QtTest import QTest

from super_brain.automation import WorkspaceService
from super_brain.storage import LocalStore
from super_brain.tasking import TaskService
from domain.personal_skill_lab import PersonalSkillLabAdapter, SkillLabError
from main import resolve_session_mode
from personal_skill_bridge import PersonalSkillBridge
from shell_bridge import ShellBridge
from workspace_core_bridge import WorkspaceCoreBridge, create_isolated_bridge


@pytest.fixture
def skill_lab():
    core = create_isolated_bridge(REPOSITORY_ROOT)
    adapter = PersonalSkillLabAdapter.create_isolated(core)
    try:
        yield core, adapter
    finally:
        core.close()


def _selected(adapter: PersonalSkillLabAdapter, name: str | None = None):
    row = next(row for row in adapter.cards if name is None or row["name"] == name)
    return row


def _enabled_card(adapter: PersonalSkillLabAdapter) -> str:
    token = str(_selected(adapter)["token"])
    assert adapter.set_enabled(token, True)
    return adapter.selected_token


def _counts(core: WorkspaceCoreBridge) -> tuple[int, int, int, int, int]:
    store = core.tasks.store
    return tuple(int(store.connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
                 for table in ("workspaces", "tasks", "workspace_runs", "workflow_runs", "workflows"))


def test_skill_lab_requires_explicit_isolation_and_is_mutually_exclusive():
    assert resolve_session_mode(isolated_db=True, plan_lab=False, skill_lab=True) == "isolated_skilllab"
    with pytest.raises(ValueError, match="require the isolated"):
        resolve_session_mode(isolated_db=False, plan_lab=False, skill_lab=True)
    with pytest.raises(ValueError, match="mutually exclusive"):
        resolve_session_mode(isolated_db=True, plan_lab=True, skill_lab=True)
    with pytest.raises(ValueError, match="mutually exclusive"):
        resolve_session_mode(isolated_db=True, plan_lab=False, file_lab=True, skill_lab=True)
    unavailable = PersonalSkillBridge()
    assert not unavailable.enabled and unavailable.cards == [] and unavailable.targetChoices == []
    assert "不会读取正式个人配置" in unavailable.status


def test_isolated_factory_uses_real_v1_services_fixed_targets_and_no_paths_in_view(skill_lab):
    core, adapter = skill_lab
    assert adapter.enabled and adapter.state == "ready"
    assert len(adapter.cards) == 1
    card = adapter.cards[0]
    assert card["kind"] == "工作空间型" and card["enabled"] is False and card["available"] is True
    assert len(adapter.target_choices) == 2
    assert all(row["available"] for row in adapter.target_choices)
    assert any("app.launch" in row["displayLabel"] for row in adapter.target_choices)
    assert any("filesystem.open_directory" in row["displayLabel"] for row in adapter.target_choices)
    app_ref = next(ref for ref in adapter._target_token_to_ref.values() if ref.target_type == "application")
    directory_ref = next(ref for ref in adapter._target_token_to_ref.values() if ref.target_type == "directory")
    assert core.tasks.store.has_permission_grant("app.launch", "application.launch", app_ref.target_id)
    directory_grant = core.tasks.store.file_directory_grant(
        directory_ref.target_id, "filesystem.open_directory", "filesystem.open_directory",
    )
    assert directory_grant is not None and bool(directory_grant["enabled"])
    view = json.dumps({"cards": adapter.cards, "targets": adapter.target_choices}, ensure_ascii=False)
    assert str(core.isolated_root) not in view
    assert str(core.isolated_database_path) not in view
    assert all("target_id" not in row and "card_id" not in row for row in adapter.cards)
    assert all("target_id" not in row and "target_path" not in row for row in adapter.target_choices)
    config_path = core.isolated_root / "app-data" / "personal-skills" / "personal-skill-templates.json"
    payload = json.loads(config_path.read_text(encoding="utf-8"))
    assert payload["schema_version"] == 1
    assert len(payload["cards"]) == 1 and payload["cards"][0]["kind"] == "workspace"
    assert str(core.isolated_root) not in config_path.read_text(encoding="utf-8")
    assert core.tasks.store.connection.execute("SELECT COUNT(*) FROM workflow_runs").fetchone()[0] == 0
    assert core.tasks.store.connection.execute("SELECT COUNT(*) FROM tasks").fetchone()[0] == 0


def test_qml_safe_text_never_returns_windows_unc_or_unix_absolute_paths(skill_lab):
    _core, adapter = skill_lab
    for candidate in (
        r"C:\Users\Private Person\Documents\secret file.txt",
        r"\\server\private share\secret file.txt",
        "/home/private person/secret folder/item.txt",
        "引用 ID 12345678-1234-5678-90ab-cdef12345678 的说明",
    ):
        safe = adapter._safe_text(candidate)
        assert "private" not in safe.casefold()
        assert "secret" not in safe.casefold()
        assert "12345678-1234-5678-90ab-cdef12345678" not in safe


def test_create_edit_reorder_copy_enable_disable_and_confirmed_delete(skill_lab):
    core, adapter = skill_lab
    choices = [str(row["token"]) for row in adapter.target_choices if row["available"]]
    assert len(choices) == 2
    assert adapter.create_card("顺序卡", "合成目标说明", [choices[0], choices[1]])
    first = _selected(adapter, "顺序卡")
    assert first["enabled"] is False and first["version"] == 1
    first_token = str(first["token"])
    draft = adapter.begin_edit(first_token)
    assert len(draft["targets"]) == 2
    expected_order = [
        (adapter._target_token_to_ref[str(draft["targets"][1])].target_type,
         adapter._target_token_to_ref[str(draft["targets"][1])].target_id),
        (adapter._target_token_to_ref[str(draft["targets"][0])].target_type,
         adapter._target_token_to_ref[str(draft["targets"][0])].target_id),
    ]
    assert adapter.update_card(first_token, "顺序卡二版", "已调整目标顺序", list(reversed(draft["targets"])))
    updated = _selected(adapter, "顺序卡二版")
    assert updated["version"] == 2
    card = adapter._service.get_card(adapter._card_token_to_ref[str(updated["token"])][0])
    actual = [(item["target_type"], item["target_id"]) for item in card["template"]["items"]]
    assert actual == expected_order
    assert adapter.copy_card(str(updated["token"]))
    copied = _selected(adapter, "顺序卡二版（副本）")
    assert copied["version"] == 1 and copied["enabled"] is False
    copied_token = str(copied["token"])
    assert adapter.set_enabled(copied_token, True)
    copied_token = adapter.selected_token
    assert _selected(adapter, "顺序卡二版（副本）")["enabled"] is True
    assert adapter.set_enabled(copied_token, False)
    copied_token = adapter.selected_token
    assert adapter.delete_card(copied_token, False) is False
    assert any(row["name"] == "顺序卡二版（副本）" for row in adapter.cards)
    assert adapter.delete_card(copied_token, True)
    assert not any(row["name"] == "顺序卡二版（副本）" for row in adapter.cards)
    assert core.tasks.store.connection.execute("SELECT COUNT(*) FROM workspace_runs").fetchone()[0] == 0
    assert core.tasks.store.connection.execute("SELECT COUNT(*) FROM workflow_runs").fetchone()[0] == 0


def test_v1_card_and_target_limits_remain_authoritative(skill_lab):
    _core, adapter = skill_lab
    target_token = next(str(row["token"]) for row in adapter.target_choices if row["available"])
    original = adapter._service.templates.path.read_bytes()
    assert not adapter.create_card("超限目标卡", "", [target_token] * 31)
    assert adapter._service.templates.path.read_bytes() == original
    from super_brain.personal_skill_templates import PersonalSkillTemplateError
    target_ref = adapter._target_token_to_ref[target_token]
    for index in range(99):
        adapter._service.create_workspace_card(
            f"容量合成卡-{index:03d}", "", [(target_ref.target_type, target_ref.target_id)],
        )
    assert len(adapter._service.list_cards()) == 100
    with pytest.raises(PersonalSkillTemplateError):
        adapter._service.create_workspace_card(
            "第101张", "", [(target_ref.target_type, target_ref.target_id)],
        )
    assert len(adapter._service.list_cards()) == 100


def test_same_names_keep_distinct_cards_and_stale_selection_is_rejected(skill_lab):
    _core, adapter = skill_lab
    target = next(str(row["token"]) for row in adapter.target_choices if row["available"])
    assert adapter.create_card("同名卡", "第一张", [target])
    first = _selected(adapter, "同名卡")
    first_token = str(first["token"])
    assert adapter.refresh(first_token)
    assert adapter.selected_token == first_token
    assert adapter.create_card("同名卡", "第二张", [target])
    second = next(row for row in adapter.cards if row["name"] == "同名卡" and row["description"] == "第二张")
    assert first["token"] != second["token"]
    first_id, first_version = adapter._card_token_to_ref[str(first["token"])]
    original = adapter._service.get_card(first_id)
    adapter._service.update_card(
        first_id, first_version, "同名卡外部更新", "外部版本", original["template"], [],
    )
    assert not adapter.update_card(str(first["token"]), "错误旧选择", "拒绝", [target])
    assert adapter._service.get_card(first_id)["name"] == "同名卡外部更新"
    assert adapter.state == "conflict"
    assert adapter.selected_token != first["token"]
    assert adapter.selected_token in {row["token"] for row in adapter.cards}
    adapter.refresh()
    assert not adapter.update_card(str(first["token"]), "过期令牌", "拒绝", [target])


def test_cancel_and_stale_callbacks_have_zero_business_write_and_confirmation_is_once(skill_lab):
    core, adapter = skill_lab
    adapter.set_page_active(True)
    selected_targets = [str(row["token"]) for row in adapter.target_choices if row["available"]]
    assert len(selected_targets) == 2
    assert adapter.create_card("无执行合成技能卡", "只生成配置", selected_targets)
    assert adapter.set_enabled(adapter.selected_token, True)
    token = adapter.selected_token
    card_id, _version = adapter._card_token_to_ref[token]
    card = adapter._service.get_card(card_id)
    app_target_id = next(int(item["target_id"]) for item in card["template"]["items"]
                         if item["target_type"] == "application")
    directory_target_id = next(int(item["target_id"]) for item in card["template"]["items"]
                               if item["target_type"] == "directory")
    app_record = core.tasks.store.get_application_target(app_target_id)
    marker_path = Path(str(app_record["canonical_path"]))
    marker_before = (marker_path.stat().st_size, marker_path.stat().st_mtime_ns,
                     hashlib.sha256(marker_path.read_bytes()).hexdigest())
    directory_record = core.tasks.store.get_file_directory(directory_target_id)
    directory_path = Path(str(directory_record["canonical_path"]))
    directory_before = (directory_path.stat().st_mtime_ns, tuple(sorted(p.name for p in directory_path.iterdir())))
    before = _counts(core)
    config_path = core.isolated_root / "app-data" / "personal-skills" / "personal-skill-templates.json"
    config_before = config_path.read_bytes()
    first = adapter.prepare_invocation(token, "取消预览")
    assert first["token"]
    assert _counts(core) == before
    assert config_path.read_bytes() == config_before
    assert adapter.cancel_preview(str(first["token"]))
    assert not adapter.confirm_invocation(str(first["token"]))
    assert _counts(core) == before
    second = adapter.prepare_invocation(adapter.selected_token, "一次性生成")
    assert second["token"] and second["token"] != first["token"]
    assert not adapter.cancel_preview(str(first["token"]))
    assert not adapter.confirm_invocation(str(first["token"]))
    assert adapter.preview["token"] == second["token"]
    assert adapter.confirm_invocation(str(second["token"]))
    assert _counts(core) == (before[0] + 1, before[1], before[2], before[3], before[4])
    marker_after = (marker_path.stat().st_size, marker_path.stat().st_mtime_ns,
                    hashlib.sha256(marker_path.read_bytes()).hexdigest())
    directory_after = (directory_path.stat().st_mtime_ns, tuple(sorted(p.name for p in directory_path.iterdir())))
    assert marker_after == marker_before
    assert directory_after == directory_before
    assert not adapter.confirm_invocation(str(second["token"]))
    assert _counts(core) == (before[0] + 1, before[1], before[2], before[3], before[4])
    created_rows = core.tasks.store.workspaces(limit=10)
    assert any(row["name"] == "一次性生成" and int(row["version"]) == 1 for row in created_rows)


def test_target_revocation_invalidates_preview_without_creating_configuration(skill_lab):
    core, adapter = skill_lab
    adapter.set_page_active(True)
    app_choice = next(row for row in adapter.target_choices if row["available"] and row["kind"] == "应用")
    assert adapter.create_card("授权变化卡", "合成应用目标", [str(app_choice["token"])])
    card_token = adapter.selected_token
    assert adapter.set_enabled(card_token, True)
    card_token = adapter.selected_token
    card_id, _version = adapter._card_token_to_ref[card_token]
    card = adapter._service.get_card(card_id)
    app_target = next((int(item["target_id"]) for item in card["template"]["items"]
                       if item["target_type"] == "application"), None)
    assert app_target is not None
    preview = adapter.prepare_invocation(card_token, "撤权后不得创建")
    before = _counts(core)
    core.tasks.set_application_enabled(app_target, False)
    assert not adapter.confirm_invocation(str(preview["token"]))
    assert not adapter.unresolved
    assert _counts(core) == before
    assert not any(row["name"] == "撤权后不得创建" for row in core.tasks.store.workspaces(limit=10))


def test_directory_permission_revocation_invalidates_preview(skill_lab):
    core, adapter = skill_lab
    adapter.set_page_active(True)
    choice = next(row for row in adapter.target_choices if row["available"] and row["kind"] == "授权目录")
    assert adapter.create_card("目录权限卡", "临时目录", [str(choice["token"])])
    assert adapter.set_enabled(adapter.selected_token, True)
    token = adapter.selected_token
    card_id, _version = adapter._card_token_to_ref[token]
    card = adapter._service.get_card(card_id)
    directory_id = int(card["template"]["items"][0]["target_id"])
    preview = adapter.prepare_invocation(token, "撤销目录授权后不得创建")
    before = _counts(core)
    core.tasks.set_file_directory_grant(
        directory_id, "filesystem.open_directory", "filesystem.open_directory", False,
    )
    assert not adapter.confirm_invocation(str(preview["token"]))
    assert _counts(core) == before
    assert not any(row["name"] == "撤销目录授权后不得创建" for row in core.tasks.store.workspaces(limit=10))


def test_synthetic_application_identity_replacement_invalidates_preview(skill_lab):
    core, adapter = skill_lab
    adapter.set_page_active(True)
    choice = next(row for row in adapter.target_choices if row["available"] and row["kind"] == "应用")
    assert adapter.create_card("身份变化卡", "合成应用", [str(choice["token"])])
    assert adapter.set_enabled(adapter.selected_token, True)
    token = adapter.selected_token
    card_id, _version = adapter._card_token_to_ref[token]
    target_id = int(adapter._service.get_card(card_id)["template"]["items"][0]["target_id"])
    target = core.tasks.store.get_application_target(target_id)
    target_path = Path(str(target["canonical_path"]))
    preview = adapter.prepare_invocation(token, "替换应用样例后不得创建")
    before = _counts(core)
    target_path.write_bytes(b"Replacement synthetic fixture identity.\n")
    assert not adapter.confirm_invocation(str(preview["token"]))
    assert _counts(core) == before
    assert not any(row["name"] == "替换应用样例后不得创建" for row in core.tasks.store.workspaces(limit=10))


def test_leaving_skill_page_cancels_confirmation_without_side_effects(skill_lab):
    core, adapter = skill_lab
    adapter.set_page_active(True)
    token = _enabled_card(adapter)
    before = _counts(core)
    preview = adapter.prepare_invocation(token, "离页后不得生成")
    assert adapter.set_page_active(False)
    assert not adapter.preview
    assert not adapter.confirm_invocation(str(preview["token"]))
    assert _counts(core) == before
    assert not any(row["name"] == "离页后不得生成" for row in core.tasks.store.workspaces(limit=10))


def test_unknown_review_rejects_unrelated_workspace_mutation(skill_lab, monkeypatch):
    core, adapter = skill_lab
    target = next(row for row in adapter.target_choices if row["available"])
    ref = adapter._target_token_to_ref[str(target["token"])]
    existing_id = WorkspaceService(core.tasks).create_workspace(
        "既有配置", "原说明", [(ref.target_type, ref.target_id)],
    )
    adapter.set_page_active(True)
    token = _enabled_card(adapter)
    preview = adapter.prepare_invocation(token, "原操作配置")
    original_verify = adapter._verify_created_workspace
    monkeypatch.setattr(adapter, "_verify_created_workspace", lambda *_args: False)
    assert not adapter.confirm_invocation(str(preview["token"]))
    assert adapter.unresolved
    monkeypatch.setattr(adapter, "_verify_created_workspace", original_verify)
    with core.tasks.store.connection:
        core.tasks.store.connection.execute(
            "UPDATE workspaces SET description=? WHERE workspace_id=?", ("外部变化", existing_id),
        )
    assert not adapter.verify_unknown()
    assert adapter.unresolved
    root = core.isolated_root
    database = core.isolated_database_path
    with pytest.raises(RuntimeError, match="refused to close"):
        core.close()
    assert root.exists() and database.exists()
    with core.tasks.store.connection:
        core.tasks.store.connection.execute(
            "UPDATE workspaces SET description=? WHERE workspace_id=?", ("原说明", existing_id),
        )
    assert adapter.verify_unknown()
    assert not adapter.unresolved
    core.close()
    assert not root.exists()


def test_refresh_cannot_hide_or_clear_unresolved_materialization(skill_lab, monkeypatch):
    core, adapter = skill_lab
    adapter.set_page_active(True)
    token = _enabled_card(adapter)
    preview = adapter.prepare_invocation(token, "刷新不能解除未知")
    original_verify = adapter._verify_created_workspace
    before = _counts(core)
    monkeypatch.setattr(adapter, "_verify_created_workspace", lambda *_args: False)
    assert not adapter.confirm_invocation(str(preview["token"]))
    assert adapter.unresolved and not adapter.writable
    assert _counts(core)[0] == before[0] + 1
    assert adapter.refresh()
    assert adapter.unresolved and not adapter.writable
    assert adapter.state == "unknown"
    assert "仍未知" in adapter.status and "不解除" in adapter.status
    root = core.isolated_root
    database = core.isolated_database_path
    with pytest.raises(RuntimeError, match="refused to close"):
        core.close()
    assert root.exists() and database.exists()
    monkeypatch.setattr(adapter, "_verify_created_workspace", original_verify)
    assert adapter.verify_unknown()
    assert not adapter.unresolved and adapter.state == "success"
    assert _counts(core) == (before[0] + 1, before[1], before[2], before[3], before[4])
    core.close()
    assert not root.exists()


def test_materialization_readback_failure_is_unknown_and_only_manual_readonly_review_resolves(skill_lab, monkeypatch):
    core, adapter = skill_lab
    adapter.set_page_active(True)
    token = _enabled_card(adapter)
    preview = adapter.prepare_invocation(token, "回读异常样例")
    original_workspace_read = adapter._service.store.workspace
    raised = {"once": False}

    def fail_first_read(workspace_id):
        if not raised["once"]:
            raised["once"] = True
            raise OSError("injected readback failure")
        return original_workspace_read(workspace_id)

    monkeypatch.setattr(adapter._service.store, "workspace", fail_first_read)
    before = _counts(core)
    assert not adapter.confirm_invocation(str(preview["token"]))
    assert adapter.unresolved and adapter.state == "unknown"
    assert _counts(core)[0] == before[0] + 1
    with pytest.raises(SkillLabError, match="原生成操作仍未核验"):
        adapter.confirm_invocation(str(preview["token"]))
    assert adapter.unresolved and not adapter.writable
    assert _counts(core)[0] == before[0] + 1
    with pytest.raises(SkillLabError, match="原生成操作仍未核验"):
        adapter.create_card("未知期间不得写入", "", [str(adapter.target_choices[0]["token"])])
    assert _counts(core)[0] == before[0] + 1
    root = core.isolated_root
    database = core.isolated_database_path
    with pytest.raises(RuntimeError, match="refused to close"):
        core.close()
    assert root.exists() and database.exists()
    assert adapter.verify_unknown()
    assert not adapter.unresolved
    assert adapter.state == "success"
    assert _counts(core) == (before[0] + 1, before[1], before[2], before[3], before[4])
    core.close()
    assert not root.exists()


def test_corrupt_or_symlinked_config_fails_closed_without_overwrite(skill_lab, tmp_path):
    _core, adapter = skill_lab
    path = adapter._service.templates.path
    original = path.read_bytes()
    path.write_text('{"schema_version":1,"cards":[', encoding="utf-8")
    corrupt = path.read_bytes()
    assert not adapter.refresh()
    assert adapter.state == "blocked"
    assert adapter.enabled and not adapter.writable
    assert path.read_bytes() == corrupt
    with pytest.raises(SkillLabError):
        adapter.create_card("不得覆盖", "", ["stale"])
    assert path.read_bytes() == corrupt
    path.write_bytes(original)
    assert adapter.refresh()

    # V1 rejects a linked config file. This test uses a temporary symlink only;
    # where Windows policy denies link creation, the remainder still checks the
    # store's corrupted-file fail-closed behavior above.
    target = tmp_path / "linked-template.json"
    target.write_bytes(original)
    path.unlink()
    try:
        path.symlink_to(target)
    except OSError:
        pytest.skip("the current Windows account cannot create test symlinks")
    try:
        assert not adapter.refresh()
        assert target.read_bytes() == original
    finally:
        path.unlink(missing_ok=True)


def test_oversized_template_file_is_rejected_without_rewrite(skill_lab, monkeypatch):
    _core, adapter = skill_lab
    path = adapter._service.templates.path
    original = path.read_bytes()
    oversized = b" " * (1024 * 1024 + 1)
    path.write_bytes(oversized)
    assert not adapter.refresh()
    assert adapter.state == "blocked"
    assert not adapter.writable
    assert "不可安全读取" in adapter.status
    assert str(path) not in adapter.status
    assert path.stat().st_size == 1024 * 1024 + 1
    assert path.read_bytes() == oversized
    with pytest.raises(SkillLabError):
        adapter.create_card("超限时禁止写入", "", ["stale"])
    assert path.read_bytes() == oversized

    path.write_bytes(original)
    assert adapter.refresh()
    assert adapter.state == "ready" and adapter.writable
    assert path.read_bytes() == original

    bridge = PersonalSkillBridge(adapter)
    original_refresh = adapter.refresh

    def fail_refresh(_selected_token=""):
        raise RuntimeError(f"synthetic failure at {path}")

    monkeypatch.setattr(adapter, "refresh", fail_refresh)
    assert not bridge.refresh()
    assert bridge.state == "blocked" and not bridge.writable
    assert "无法安全读取" in bridge.status
    assert str(path) not in bridge.status
    monkeypatch.setattr(adapter, "refresh", original_refresh)
    assert bridge.refresh()
    assert bridge.state == "ready" and bridge.writable
    assert bridge.status == adapter.status


def test_atomic_write_error_preserves_template_and_business_rows(skill_lab, monkeypatch):
    core, adapter = skill_lab
    token = str(_selected(adapter)["token"])
    path = adapter._service.templates.path
    original = path.read_bytes()
    before = _counts(core)
    import super_brain.personal_skill_templates as templates_module

    def fail_replace(_source, _destination):
        raise OSError("synthetic atomic write failure")

    monkeypatch.setattr(templates_module.os, "replace", fail_replace)
    target = next(str(row["token"]) for row in adapter.target_choices if row["available"])
    assert not adapter.create_card("写入异常", "合成", [target])
    assert path.read_bytes() == original
    assert _counts(core) == before
    assert not any(row["name"] == "写入异常" for row in adapter.cards)


@pytest.fixture(scope="module")
def qml_app():
    QQuickStyle.setStyle("Basic")
    return QGuiApplication.instance() or QGuiApplication([])


class SkillQmlInteractionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        QQuickStyle.setStyle("Basic")
        cls.app = QGuiApplication.instance() or QGuiApplication([])

    def setUp(self):
        self.core = create_isolated_bridge(REPOSITORY_ROOT)
        self.adapter = PersonalSkillLabAdapter.create_isolated(self.core)
        self.bridge = PersonalSkillBridge(self.adapter)
        self.temporary = tempfile.TemporaryDirectory(prefix="skill-core01-qml-")
        self.engine = QQmlApplicationEngine()
        self.warnings = []
        self.engine.warnings.connect(lambda warnings: self.warnings.extend(w.toString() for w in warnings))
        self.engine.rootContext().setContextProperty("personalSkills", self.bridge)
        from personal_knowledge_bridge import PersonalKnowledgeBridge
        self.engine.rootContext().setContextProperty("personalKnowledge", PersonalKnowledgeBridge())
        self.engine.addImportPath(str(APP_ROOT / "qml"))
        source = '''
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Window
import "pages"
Window {
    id: root
    objectName: "skillTestWindow"
    visible: true
    width: 1100
    height: 760
    property string testRoute: "all"
    ColumnLayout {
        anchors.fill: parent
        Button {
            objectName: "backToFeatureList"
            text: "返回功能列表"
            visible: root.testRoute === "skills"
            onClicked: root.testRoute = "all"
        }
        Loader {
            objectName: "skillRouteLoader"
            Layout.fillWidth: true
            Layout.fillHeight: true
            sourceComponent: root.testRoute === "all" ? allPage : skillPage
        }
    }
    Component { id: allPage; AllFeaturesPage { onOpenSkills: root.testRoute = "skills" } }
    Component { id: skillPage; PersonalSkillsPage { } }
}
'''
        self.component = QQmlComponent(self.engine)
        self.component.setData(source.encode("utf-8"), QUrl.fromLocalFile(str(APP_ROOT / "qml" / "skill-test-root.qml")))
        self.window = self.component.create()
        if self.window is None:
            raise AssertionError("skill QML failed: " + " | ".join(self.warnings + [e.toString() for e in self.component.errors()]))
        self.engine.rootObjects()
        QCoreApplication.processEvents()
        QTest.qWait(30)

    def tearDown(self):
        try:
            if self.window is not None:
                self.window.close()
        finally:
            try:
                self.engine.clearComponentCache()
                self.engine.deleteLater()
                QCoreApplication.processEvents()
            finally:
                try:
                    self.core.close()
                finally:
                    self.temporary.cleanup()

    def find(self, name):
        candidates = self.window.findChildren(QObject, name)
        visible = []
        for candidate in candidates:
            checker = getattr(candidate, "isVisible", None)
            if callable(checker) and checker():
                visible.append(candidate)
        item = visible[0] if visible else (candidates[0] if candidates else None)
        if item is None:
            stack = [self.window.contentItem()]
            while stack and item is None:
                candidate = stack.pop()
                if candidate.objectName() == name:
                    item = candidate
                    break
                stack.extend(candidate.childItems())
        self.assertIsNotNone(item, f"QML object not found: {name}; warnings={self.warnings}")
        return item

    def find_all(self, name):
        matches = []
        stack = [self.window.contentItem()]
        while stack:
            candidate = stack.pop()
            if candidate.objectName() == name:
                matches.append(candidate)
            stack.extend(candidate.childItems())
        return matches

    def find_all_within(self, root, name):
        matches = []
        stack = [root]
        while stack:
            candidate = stack.pop()
            if candidate.objectName() == name:
                matches.append(candidate)
            stack.extend(candidate.childItems())
        return matches

    def click(self, object_name):
        control = self.find(object_name)
        self.assertTrue(control.isEnabled(), f"{object_name} unexpectedly disabled")
        control.click()
        QCoreApplication.processEvents()
        QTest.qWait(20)
        return control

    def click_enabled(self, object_name):
        target_list = next(item for item in self.find_all("skillEditorTargetOrder") if item.isVisible())
        controls = [item for item in self.find_all_within(target_list, object_name) if item.isEnabled()]
        self.assertEqual(len(controls), 1, f"expected one visible enabled {object_name} control")
        controls[0].click()
        QCoreApplication.processEvents()
        QTest.qWait(20)
        return controls[0]

    def test_qml_create_select_edit_preview_cancel_confirm_and_workspace_readback(self):
        baseline = len(self.adapter.cards)
        self.click("openPersonalSkills")
        self.assertEqual(self.window.property("testRoute"), "skills")
        self.click("newPersonalSkill")
        self.find("skillEditorName").setProperty("text", "QML 合成技能卡")
        self.find("skillEditorDescription").setProperty("text", "只用于离屏交互回归")
        self.find("skillTargetChoice").setProperty("currentIndex", 0)
        QCoreApplication.processEvents()
        self.click("addSkillTarget")
        self.find("skillTargetChoice").setProperty("currentIndex", 1)
        QCoreApplication.processEvents()
        self.click("addSkillTarget")
        self.assertEqual(len(self.find("skillEditorTargetOrder").property("model")), 2)
        self.click("savePersonalSkill")
        self.assertEqual(len(self.adapter.cards), baseline + 1)
        created = next(row for row in self.adapter.cards if row["name"] == "QML 合成技能卡")
        self.assertFalse(created["enabled"])
        delegates = self.find_all("skillCardDelegate")
        sample_card = next(row for row in self.adapter.cards if row["name"] == "合成工作空间技能卡")
        sample_delegate = next(item for item in delegates if item.property("skillCardName") == sample_card["name"])
        sample_delegate.click()
        QCoreApplication.processEvents()
        self.assertEqual(self.adapter.selected_token, sample_card["token"])
        sample_id, sample_version = self.adapter._card_token_to_ref[sample_card["token"]]
        current_sample = self.adapter._service.get_card(sample_id)
        self.adapter._service.update_card(
            sample_id, sample_version, "外部更新后的样例卡", "新版本", current_sample["template"], [],
        )
        self.assertFalse(self.adapter.select_card(sample_card["token"]))
        self.bridge.changed.emit()
        QCoreApplication.processEvents()
        self.assertEqual(self.window.property("testRoute"), "skills")
        self.assertEqual(self.find("skillSelectedName").property("text"), "外部更新后的样例卡")
        self.assertEqual(self.adapter.selected_token, self.find("personalSkillsPage").property("selectedToken"))
        created_delegate = next(item for item in self.find_all("skillCardDelegate")
                                if item.property("skillCardName") == created["name"])
        created_delegate.click()
        QCoreApplication.processEvents()
        self.assertEqual(self.adapter.selected_token, created["token"])
        self.click("editPersonalSkill")
        self.find("skillEditorName").setProperty("text", "QML 合成技能卡二版")
        self.find("skillEditorDescription").setProperty("text", "通过 QML 编辑顺序")
        before_edit = self.adapter._service.get_card(self.adapter._card_token_to_ref[created["token"]][0])
        before_order = [(item["target_type"], item["target_id"])
                        for item in before_edit["template"]["items"]]
        self.click_enabled("moveSkillTargetDown")
        self.click("savePersonalSkill")
        updated = next(row for row in self.adapter.cards if row["name"] == "QML 合成技能卡二版")
        updated_id, _updated_version = self.adapter._card_token_to_ref[updated["token"]]
        updated_card = self.adapter._service.get_card(updated_id)
        after_order = [(item["target_type"], item["target_id"])
                       for item in updated_card["template"]["items"]]
        self.assertEqual(after_order, list(reversed(before_order)))
        index_errors = [warning for warning in self.warnings
                        if "PersonalSkillsPage.qml" in warning and "ReferenceError: index is not defined" in warning]
        self.assertFalse(index_errors, "QML target delegates must expose their stable index: " + " | ".join(index_errors))
        self.click("togglePersonalSkill")
        self.assertTrue(next(row for row in self.adapter.cards if row["name"] == "QML 合成技能卡二版")["enabled"])
        self.click("togglePersonalSkill")
        self.assertFalse(next(row for row in self.adapter.cards if row["name"] == "QML 合成技能卡二版")["enabled"])
        self.click("togglePersonalSkill")
        self.find("skillOutputName").setProperty("text", "QML 生成工作空间")
        QCoreApplication.processEvents()
        before = _counts(self.core)
        self.click("previewPersonalSkill")
        self.assertTrue(self.find("skillInvocationConfirmation").property("visible"))
        self.assertEqual(self.find("skillSelectedName").property("text"), "QML 合成技能卡二版")
        captured = self.find("skillInvocationConfirmation").property("capturedToken")
        self.click("cancelSkillInvocation")
        self.assertEqual(_counts(self.core), before)
        self.assertFalse(self.adapter.confirm_invocation(str(captured)))

        self.click("backToFeatureList")
        self.assertEqual(self.window.property("testRoute"), "all")
        self.assertFalse(self.adapter.page_active)
        self.click("openPersonalSkills")
        self.assertEqual(self.window.property("testRoute"), "skills")
        returned_delegate = next(item for item in self.find_all("skillCardDelegate")
                                 if item.isVisible() and item.property("skillCardName") == "QML 合成技能卡二版")
        returned_delegate.click()
        QCoreApplication.processEvents()
        self.assertEqual(self.find("skillSelectedName").property("text"), "QML 合成技能卡二版")
        self.find("skillOutputName").setProperty("text", "QML 生成工作空间")
        QCoreApplication.processEvents()

        self.click("previewPersonalSkill")
        dialog = self.find("skillInvocationConfirmation")
        captured = dialog.property("capturedToken")
        self.click("confirmSkillInvocation")
        self.assertEqual(_counts(self.core), (before[0] + 1, before[1], before[2], before[3], before[4]))
        self.assertFalse(self.adapter.confirm_invocation(str(captured)))
        self.assertTrue(any(row["name"] == "QML 生成工作空间" for row in self.core.tasks.store.workspaces(limit=10)))
        self.assertEqual(self.core.tasks.store.connection.execute("SELECT COUNT(*) FROM workspace_runs").fetchone()[0], 0)
        current_delegate = next(item for item in self.find_all("skillCardDelegate")
                                if item.isVisible() and item.property("skillCardName") == "QML 合成技能卡二版")
        current_delegate.click()
        QCoreApplication.processEvents()
        self.assertEqual(self.find("skillSelectedName").property("text"), "QML 合成技能卡二版")
        self.click("deletePersonalSkill")
        delete_dialog = self.find("deleteSkillConfirmation")
        self.assertTrue(delete_dialog.property("visible"))
        qml_delete_token = self.find("personalSkillsPage").property("deleteToken")
        self.assertEqual(qml_delete_token, self.adapter.selected_token, "confirmation must capture the currently selected card")
        delete_calls = []
        delete_results = []
        original_delete_card = self.adapter.delete_card
        def observed_delete_card(token, confirmed):
            delete_calls.append((token, confirmed))
            result = original_delete_card(token, confirmed)
            delete_results.append(result)
            return result
        self.adapter.delete_card = observed_delete_card
        confirm_buttons = [item for item in self.find_all("confirmDeleteSkill")
                           if item.isVisible() and item.isEnabled()]
        self.assertEqual(len(confirm_buttons), 1, "one visible delete confirmation control should be active")
        confirm_buttons[0].click()
        QCoreApplication.processEvents()
        QTest.qWait(20)
        self.assertFalse(delete_dialog.property("visible"), "confirmed delete should close its own dialog")
        self.assertEqual(delete_calls, [(qml_delete_token, True)], "QML confirmation must call the adapter with its captured token")
        self.assertEqual(delete_results, [True], f"adapter deletion result: status={self.adapter.status!r}")
        remaining = [row for row in self.adapter.cards if row["name"] == "QML 合成技能卡二版"]
        service_names = [row["name"] for row in self.adapter._service.list_cards()]
        self.assertFalse(remaining, f"QML delete did not remove the selected card: status={self.adapter.status!r}, selected={self.adapter.selected_token!r}, rows={remaining!r}, service_names={service_names!r}")
        self.assertTrue(any(row["name"] == "QML 生成工作空间" for row in self.core.tasks.store.workspaces(limit=10)))


def test_skill_route_is_registered_and_not_a_workflow_route():
    shell = ShellBridge(session_mode="isolated_skilllab")
    assert shell.navigate("personal-skills")
    assert shell.currentPage == "personal-skills"
    workflow_shell = ShellBridge(session_mode="isolated_workflowlab")
    assert workflow_shell.navigate("workflow-center")
    assert workflow_shell.currentPage == "workflow-center"
    source = (APP_ROOT / "qml" / "App.qml").read_text(encoding="utf-8")
    assert 'if (window.shellUiCurrentPage === "personal-skills") return skillComponent' in source
    assert 'if (window.shellUiCurrentPage === "workflow-center") return workflowCenterComponent' in source
    assert 'Component { id: skillComponent; PersonalSkillsPage {} }' in source
    assert 'Component { id: workflowCenterComponent; WorkflowCenterPage {' in source
    assert 'if (window.shellUiCurrentPage === "personal-skills") return workflowCenterComponent' not in source

