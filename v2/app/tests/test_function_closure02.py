"""Exact FUNCTION-CLOSURE02 tests: isolated, disabled V1 workflow definitions only."""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys

import pytest
from PySide6.QtCore import QObject, QCoreApplication, QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine, QQmlComponent
from PySide6.QtQuickControls2 import QQuickStyle

APP_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = APP_ROOT.parents[1]
for candidate in (APP_ROOT, REPOSITORY_ROOT / "src"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))


@pytest.fixture(scope="module", autouse=True)
def qapp():
    assert os.environ.get("QT_QPA_PLATFORM") == "offscreen"
    assert os.environ.get("QT_QUICK_BACKEND") == "software"
    QQuickStyle.setStyle("Basic")
    return QGuiApplication.instance() or QGuiApplication([])


@pytest.fixture
def workflow_lab():
    from workspace_core_bridge import create_isolated_bridge
    from domain.workflow_center_lab import WorkflowCenterLabAdapter
    from workflow_center_bridge import WorkflowCenterBridge

    core = create_isolated_bridge(REPOSITORY_ROOT)
    adapter = WorkflowCenterLabAdapter.create_isolated(core)
    core.register_resource_closer(adapter.close)
    bridge = WorkflowCenterBridge(adapter)
    try:
        yield core, adapter, bridge
    finally:
        assert adapter.close() is True
        core.close()


def _counts(store):
    return {
        table: int(store.connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
        for table in ("workflows", "workflow_versions", "workflow_config_events",
                      "workflow_runs", "workspace_runs")
    }


def _begin(adapter, name="隔离只读工作流"):
    assert adapter.begin_new()
    adapter.set_draft_name(name)
    adapter.set_draft_description("仅保存受限只读步骤，不会运行。")


def _confirm(adapter):
    if not adapter.dirty:
        _begin(adapter)
    token = adapter.prepare_save()
    assert token
    assert adapter.confirm_intent(token)
    return adapter.selected_workflow_id


def test_workflow_lab_requires_isolation_and_excludes_every_other_lab():
    from main import resolve_session_mode

    with pytest.raises(ValueError, match="isolated"):
        resolve_session_mode(isolated_db=False, plan_lab=False, workflow_lab=True)
    assert resolve_session_mode(isolated_db=True, plan_lab=False, workflow_lab=True) == "isolated_workflowlab"
    for other in ("plan_lab", "file_lab", "device_lab", "app_lab", "window_lab",
                  "knowledge_lab", "skill_lab", "automation_lab"):
        kwargs = {"isolated_db": True, "plan_lab": False, "workflow_lab": True, other: True}
        with pytest.raises(ValueError, match="mutually exclusive"):
            resolve_session_mode(**kwargs)
    assert resolve_session_mode(isolated_db=False, plan_lab=False) == "demo"


def test_adapter_uses_real_v1_service_and_only_isolated_workflow_registration(workflow_lab):
    core, adapter, _bridge = workflow_lab
    assert adapter._service.__class__.__module__ == "super_brain.workflow"
    skill = core.tasks.store.get_skill("workflow.engine")
    assert skill is not None and bool(skill["enabled"])
    assert adapter.database_path.is_relative_to(Path(core.isolated_root).resolve())
    assert adapter.list_items() == []
    assert adapter.refresh() is True


def test_preview_cancel_and_replay_have_zero_configuration_or_run_writes(workflow_lab):
    _core, adapter, _bridge = workflow_lab
    _begin(adapter)
    before = _counts(adapter.store)
    token = adapter.prepare_save()
    assert token
    assert _counts(adapter.store) == before
    assert adapter.cancel_intent(token)
    assert _counts(adapter.store) == before
    assert not adapter.confirm_intent(token)
    assert _counts(adapter.store) == before


def test_create_persists_disabled_definition_versions_events_and_independent_readback(workflow_lab):
    core, adapter, _bridge = workflow_lab
    before = _counts(adapter.store)
    workflow_id = _confirm(adapter)
    from super_brain.storage import LocalStore
    from super_brain.workflow import WorkflowService

    second_store = LocalStore(core.isolated_database_path)
    try:
        second = WorkflowService(second_store)
        row = second.get_workflow(workflow_id)
        assert row is not None
        assert row["name"] == "隔离只读工作流" and row["version"] == 1
        assert row["enabled"] == 0 and row["authorized_version"] is None
        assert row["definition"] == {
            "on_failure": "stop",
            "steps": [
                {"id": "step_01", "type": "device_status"},
                {"id": "step_02", "type": "diagnostic_summary"},
            ],
        }
        assert [entry["version"] for entry in second.definition_versions(workflow_id)] == [1]
        event = second_store.connection.execute(
            "SELECT workflow_version,event_name FROM workflow_config_events WHERE workflow_id=?",
            (workflow_id,),
        ).fetchone()
        assert tuple(event) == (1, "created")
        after = _counts(second_store)
        assert after == {
            "workflows": before["workflows"] + 1,
            "workflow_versions": before["workflow_versions"] + 1,
            "workflow_config_events": before["workflow_config_events"] + 1,
            "workflow_runs": before["workflow_runs"],
            "workspace_runs": before["workspace_runs"],
        }
    finally:
        second_store.close()


def test_edit_increments_version_and_stale_preview_cannot_overwrite_newer_version(workflow_lab):
    core, adapter, _bridge = workflow_lab
    workflow_id = _confirm(adapter)
    assert adapter.select_workflow(workflow_id)
    adapter.set_draft_name("V2正式版本")
    version_two = adapter.prepare_save()
    assert version_two and adapter.confirm_intent(version_two)
    assert adapter.selected_version == 2
    adapter.set_draft_name("本地旧草稿")
    token = adapter.prepare_save()
    assert token
    from super_brain.workflow import WorkflowService
    external = WorkflowService(core.tasks.store, core.tasks)
    assert external.update_workflow(
        workflow_id, 2, "外部版本", "并发变更", adapter._selected["definition"]
    ) == 3
    assert not adapter.confirm_intent(token)
    row = external.get_workflow(workflow_id)
    assert row["version"] == 3 and row["name"] == "外部版本"
    assert row["enabled"] == 0 and row["authorized_version"] is None
    assert adapter.status.startswith("确认预览已过期")
    assert _counts(core.tasks.store)["workflow_runs"] == 0


def test_expired_confirmation_has_no_write_and_does_not_poison_the_next_preview(workflow_lab):
    _core, adapter, _bridge = workflow_lab
    _begin(adapter)
    now = [100.0]
    adapter._clock = lambda: now[0]
    expired = adapter.prepare_save()
    assert expired
    before = _counts(adapter.store)
    now[0] += adapter.INTENT_TTL_SECONDS + 1
    assert not adapter.confirm_intent(expired)
    assert "已过期" in adapter.status
    assert _counts(adapter.store) == before
    fresh = adapter.prepare_save()
    assert fresh and fresh != expired
    assert adapter.cancel_intent(fresh)


def test_unchanged_content_does_not_create_another_version(workflow_lab):
    _core, adapter, _bridge = workflow_lab
    workflow_id = _confirm(adapter)
    assert adapter.select_workflow(workflow_id)
    before = _counts(adapter.store)
    assert adapter.prepare_save() == ""
    assert "没有变化" in adapter.status
    assert _counts(adapter.store) == before


def test_soft_delete_keeps_history_and_never_creates_runs(workflow_lab):
    _core, adapter, _bridge = workflow_lab
    workflow_id = _confirm(adapter)
    assert adapter.select_workflow(workflow_id)
    before = _counts(adapter.store)
    token = adapter.prepare_delete()
    assert token
    assert _counts(adapter.store) == before
    assert adapter.confirm_intent(token)
    assert adapter._service.get_workflow(workflow_id) is None
    historical = adapter._service.list_workflows(include_deleted=True)
    deleted = next(row for row in historical if row["workflow_id"] == workflow_id)
    assert deleted["deleted_at_utc"] is not None and deleted["enabled"] == 0
    assert deleted["authorized_version"] is None
    event = adapter.store.connection.execute(
        "SELECT event_name FROM workflow_config_events WHERE workflow_id=? ORDER BY event_id DESC LIMIT 1",
        (workflow_id,),
    ).fetchone()
    assert event[0] == "deleted_soft"
    counts = _counts(adapter.store)
    assert counts["workflow_versions"] == before["workflow_versions"]
    assert counts["workflow_runs"] == before["workflow_runs"]
    assert counts["workspace_runs"] == before["workspace_runs"]


def test_v1_definition_validation_rejects_unapproved_steps_fields_and_bad_order(workflow_lab):
    _core, adapter, _bridge = workflow_lab
    _begin(adapter)
    valid = adapter.draft_steps
    assert adapter.validate_draft()
    unsupported = [dict(valid[0]), {"id": "step_02", "type": "workspace_launch", "workspace_id": "missing"}]
    assert adapter.set_draft_steps(unsupported)
    assert adapter.prepare_save() == ""
    assert "仅允许" in adapter.status
    extra_field = [dict(valid[0], code="print(1)"), dict(valid[1])]
    assert adapter.set_draft_steps(extra_field)
    assert adapter.prepare_save() == ""
    assert not adapter.set_draft_steps([dict(valid[0]) for _ in range(9)])
    duplicate_id = [dict(valid[0]), dict(valid[1], id=valid[0]["id"])]
    assert adapter.set_draft_steps(duplicate_id)
    assert adapter.prepare_save() == ""
    assert _counts(adapter.store)["workflows"] == 0


def test_post_write_unknown_recovers_by_independent_readback_without_replaying(workflow_lab, monkeypatch):
    core, adapter, _bridge = workflow_lab
    _begin(adapter)
    token = adapter.prepare_save()
    assert token
    original = adapter._service.create_workflow
    calls = []

    def commit_then_raise(*args, **kwargs):
        calls.append(1)
        original(*args, **kwargs)
        raise RuntimeError("injected post-commit response loss")

    monkeypatch.setattr(adapter._service, "create_workflow", commit_then_raise)
    assert not adapter.confirm_intent(token)
    assert adapter.unresolved
    assert not adapter.begin_new()
    assert adapter.close() is False
    with pytest.raises(RuntimeError, match="resource owner refused to close"):
        core.close()
    assert not core._isolated_resource.closed
    assert Path(core.isolated_database_path).is_file()
    assert _counts(adapter.store)["workflows"] == 1
    assert adapter.review_unresolved()
    assert not adapter.unresolved and adapter.selected_version == 1
    assert _counts(adapter.store)["workflows"] == 1
    assert len(calls) == 1
    assert not adapter.confirm_intent(token)


def test_prewrite_read_failure_is_unknown_then_read_only_proves_no_write_and_allows_close(workflow_lab, monkeypatch):
    _core, adapter, _bridge = workflow_lab
    _begin(adapter)
    token = adapter.prepare_save()
    assert token
    original = adapter._snapshot

    def read_failure():
        raise OSError("injected pre-write read failure")

    monkeypatch.setattr(adapter, "_snapshot", read_failure)
    assert not adapter.confirm_intent(token)
    assert adapter.unresolved and adapter.status.startswith("确认前")
    assert _counts(adapter.store)["workflows"] == 0
    monkeypatch.setattr(adapter, "_snapshot", original)
    assert adapter.review_unresolved()
    assert not adapter.unresolved
    assert _counts(adapter.store)["workflows"] == 0


def test_qml_save_preview_cancel_and_confirm_use_bridge_without_execution(qapp, workflow_lab):
    core, adapter, bridge = workflow_lab
    from PySide6.QtCore import QUrl
    from PySide6.QtQuickControls2 import QQuickStyle

    QQuickStyle.setStyle("Basic")
    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty("workflowCenter", bridge)
    engine.addImportPath(str(APP_ROOT / "qml"))
    source = '''
import QtQuick
import QtQuick.Window
import "pages"
Window { width: 900; height: 650; visible: true; WorkflowCenterPage { anchors.fill: parent } }
'''
    component = QQmlComponent(engine)
    component.setData(source.encode("utf-8"), QUrl.fromLocalFile(str(APP_ROOT / "qml" / "workflow-center-test.qml")))
    window = component.create()
    assert window is not None, " | ".join(error.toString() for error in component.errors())
    QCoreApplication.processEvents()
    try:
        page = next(item for item in window.findChildren(QObject) if item.objectName() == "workflowCenterPage")
        assert page.selectSection("editor")
        assert bridge.beginNew()
        bridge.setDraftName("界面确认工作流")
        bridge.setDraftDescription("QML 程序交互测试。")
        QCoreApplication.processEvents()
        before = _counts(core.tasks.store)
        button = next(item for item in window.findChildren(QObject) if item.objectName() == "openWorkflowDraftPreview")
        button.click()
        QCoreApplication.processEvents()
        dialog = next(item for item in window.findChildren(QObject) if item.objectName() == "workflowDraftPreviewDialog")
        assert bool(dialog.property("visible"))
        assert _counts(core.tasks.store) == before
        cancel = next(item for item in window.findChildren(QObject) if item.objectName() == "cancelWorkflowPreview")
        cancel.click()
        QCoreApplication.processEvents()
        assert not bool(dialog.property("visible"))
        assert _counts(core.tasks.store) == before
        button.click()
        QCoreApplication.processEvents()
        confirm = next(item for item in window.findChildren(QObject) if item.objectName() == "confirmWorkflowSave")
        confirmed_token = adapter._pending["token"]
        confirm.click()
        QCoreApplication.processEvents()
        counts_after_confirm = _counts(core.tasks.store)
        assert not bridge.confirmIntent(confirmed_token)
        assert len(adapter.list_items()) == 1
        assert adapter.list_items()[0]["enabled"] is False
        assert adapter.store.connection.execute("SELECT COUNT(*) FROM workflow_runs").fetchone()[0] == 0
        assert _counts(core.tasks.store) == counts_after_confirm
    finally:
        window.close()
        QCoreApplication.processEvents()
        engine.deleteLater()
        QCoreApplication.processEvents()
