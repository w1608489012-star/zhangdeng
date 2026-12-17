from __future__ import annotations

from datetime import datetime, timedelta, timezone
import sqlite3
import time

import pytest

from super_brain.control_center import (
    SETTINGS_CATEGORIES,
    normalize_search_text,
    project_runtime_status,
    search_settings,
    visible_setting_entries,
)
from super_brain.models import Sample


def test_settings_catalog_has_eight_planned_categories_and_read_only_placeholders():
    assert [item.category_id for item in SETTINGS_CATEGORIES] == [
        "proactive", "approvals", "privacy", "skills",
        "notifications", "device", "appearance", "advanced",
    ]
    entries = [entry for category in SETTINGS_CATEGORIES for entry in category.entries]
    assert len(entries) >= 25
    assert all(entry.entry_id != "proactive.autonomy" for entry in entries)
    assert all(entry.title and entry.description for entry in entries)
    assert all(not entry.integrated or entry.route_id is not None or entry.control_id is not None
               or entry.entry_id.endswith(("status", "count", "dnd", "sample", "schema"))
               for entry in entries)
    assert any(entry.entry_id == "appearance.theme" and entry.integrated and entry.control_id == "theme" for entry in entries)


def test_settings_search_is_static_chinese_friendly_normalized_and_bounded():
    assert normalize_search_text("  ＣＰＵ\t状态 ") == "cpu 状态"
    assert any(item.entry_id == "device.sample" for item in search_settings("ＣＰＵ"))
    assert any(item.entry_id == "privacy.clipboard" for item in search_settings("剪贴板"))
    assert any(item.entry_id == "appearance.shortcuts" for item in search_settings("Ctrl+K"))
    assert search_settings("不存在的设置") == ()
    assert len(search_settings("状态", limit=3)) <= 3
    with pytest.raises(ValueError):
        search_settings("状态", limit=31)


def test_runtime_status_projects_only_current_fresh_sample_and_real_controls():
    now = datetime(2026, 10, 24, 12, 0, tzinfo=timezone.utc)
    sample = Sample(
        collected_at=now - timedelta(seconds=5), monotonic_seconds=10,
        cpu_name="CPU fixture", cpu_percent=27.4, cpu_frequency_ghz=2.63,
        memory_total_bytes=16 * 1024**3, memory_percent=46.0, power_state="plugged_in",
    )
    status = project_runtime_status(
        sample=sample, monitoring=True, diagnosis="当前正常",
        advice_settings={"paused": False, "do_not_disturb": True},
        active_advice_cards=2, pending_confirmations=3,
        sample_interval_seconds=10, now=now,
    )
    assert status.proactive == "勿扰中"
    assert status.do_not_disturb == "开启"
    assert status.approvals == "3 项待确认"
    assert status.monitoring == "监测中"
    assert status.sample_freshness == "新鲜"
    assert status.cpu == "27%"
    assert status.frequency == "2.63 GHz"
    assert status.memory == "46%"
    assert status.power == "已接电源"


def test_runtime_status_shows_unknown_or_expired_instead_of_guessing():
    now = datetime(2026, 10, 24, 12, 0, tzinfo=timezone.utc)
    assert project_runtime_status(now=now).sample_freshness == "未知"
    stale = {
        "timestamp_utc": (now - timedelta(seconds=90)).isoformat(),
        "cpu_percent": None,
        "cpu_frequency_ghz": None,
        "memory_percent": None,
        "power_state": "unknown",
    }
    status = project_runtime_status(sample=stale, sample_interval_seconds=10, now=now)
    assert status.sample_freshness == "过期"
    assert status.cpu == status.frequency == status.memory == "未知"
    assert status.power == "未知"
    assert status.approvals == "待确认数量未知"


def test_settings_route_calls_existing_feature_method_and_ignores_unknown_route():
    from super_brain.app import SuperBrainApp

    app = object.__new__(SuperBrainApp)
    app.open_file_workspace = lambda: setattr(app, "opened", "files")
    SuperBrainApp._open_settings_route(app, "files")
    assert app.opened == "files"
    app.root = object()
    app.open_file_workspace = lambda: pytest.fail("unknown route cannot dispatch")
    from tkinter import messagebox
    original = messagebox.showwarning
    messages = []
    messagebox.showwarning = lambda *args, **kwargs: messages.append(args[1])
    try:
        SuperBrainApp._open_settings_route(app, "not_registered")
    finally:
        messagebox.showwarning = original
    assert messages and "尚未接入" in messages[0]


def test_settings_projection_reports_real_skill_disable_and_schema_state():
    from super_brain.app import SuperBrainApp
    from super_brain.control_center import ControlStatus

    class Store:
        def schema_version(self):
            return 12

    entries = {
        "file.search": True,
        "file.rename": False,
        "clipboard.transform_text": True,
        "app.launch": True,
        "workspace.launch": True,
        "desktop.window.switch": True,
        "automation.rules": True,
        "workflow.engine": True,
    }
    app = object.__new__(SuperBrainApp)
    app.store = Store()
    app._ui_status_snapshot = {
        "schema_version": 12,
        "skills": entries,
    }
    app._refresh_control_status = lambda: ControlStatus(
        proactive="未知", do_not_disturb="未知",
        approvals="0 项待确认", monitoring="已暂停", diagnosis="未知",
        sample_freshness="未知", cpu="未知", frequency="未知", memory="未知",
        power="未知", captured_at="尚无有效采样",
    )
    result = SuperBrainApp._settings_status_projection(app)
    assert "该功能当前已关闭" in result["privacy.files"]
    assert "暂时不能使用" in result["privacy.files"]
    assert "由你确认后才写入" in result["privacy.clipboard"]
    assert "已读取本地数据结构信息" in result["advanced.schema"]
    assert "SQLite" not in result["advanced.schema"]


def test_local_store_ui_snapshot_is_bounded_read_only_and_aggregated(tmp_path):
    from super_brain.storage import LocalStore
    from super_brain.tasking import TaskService

    store = LocalStore(tmp_path / "ui-status.sqlite3")
    try:
        TaskService(store, 10)
        before_version = store.schema_version
        snapshot = store.read_only_ui_status()
        assert snapshot["schema_version"] == before_version == 12
        assert isinstance(snapshot["advice_settings"], dict)
        assert snapshot["active_advice_cards"] == 0
        assert snapshot["pending_confirmations"] == 0
        assert snapshot["skills"]["app.launch"] is True
        assert store.schema_version == before_version
        assert not store.connection.in_transaction
    finally:
        store.close()


def test_local_store_ui_snapshot_degrades_to_unknown_under_database_lock(tmp_path):
    from super_brain.storage import LocalStore

    store = LocalStore(tmp_path / "ui-status-lock.sqlite3")
    locker = sqlite3.connect(store.database_path, timeout=0.3)
    try:
        locker.execute("BEGIN EXCLUSIVE")
        started = time.perf_counter()
        snapshot = store.read_only_ui_status()
        elapsed = time.perf_counter() - started
        assert elapsed < 1.0
        assert snapshot["advice_settings"] is None
        assert snapshot["active_advice_cards"] is None
        assert snapshot["pending_confirmations"] is None
    finally:
        locker.rollback()
        locker.close()
        store.close()




def test_unavailable_settings_placeholders_are_hidden_from_display_and_search():
    expected_hidden = {
        "notifications.layout", "device.resource_budget", "advanced.backup",
    }
    visible = {
        entry.entry_id
        for category in SETTINGS_CATEGORIES
        for entry in visible_setting_entries(category)
    }
    all_entries = {
        entry.entry_id
        for category in SETTINGS_CATEGORIES
        for entry in category.entries
    }
    assert all_entries - visible == expected_hidden
    for query in ("浮窗", "采样 资源", "备份 回退"):
        results = search_settings(query)
        assert expected_hidden.isdisjoint({item.entry_id for item in results})


def test_runtime_status_distinguishes_proactive_card_lifecycle_states():
    fixed_time = datetime(2026, 11, 5, 12, 0, tzinfo=timezone.utc)
    base = {
        "advice_settings": {"paused": False, "do_not_disturb": False},
        "pending_confirmations": 0,
        "now": fixed_time,
    }
    assert project_runtime_status(
        **base, total_advice_cards=0, active_advice_cards=0,
    ).proactive == "尚未创建场景卡"
    assert project_runtime_status(
        **base, total_advice_cards=2, active_advice_cards=0,
    ).proactive == "场景卡已创建，未启用"
    assert project_runtime_status(
        **base, total_advice_cards=2, active_advice_cards=1,
    ).proactive == "已启用 · 1 张场景卡"
    assert project_runtime_status(
        **{**base, "advice_settings": {"paused": True, "do_not_disturb": False}},
        total_advice_cards=2, active_advice_cards=0,
    ).proactive == "主动建议已暂停"
    assert project_runtime_status(
        **{**base, "advice_settings": {"paused": False, "do_not_disturb": True}},
        total_advice_cards=2, active_advice_cards=0,
    ).proactive == "勿扰中"
    assert project_runtime_status(
        **base, total_advice_cards=0, active_advice_cards=1,
    ).proactive == "未知"
    assert project_runtime_status(
        **base, total_advice_cards=None, active_advice_cards=0,
    ).proactive == "场景卡数量未知"
