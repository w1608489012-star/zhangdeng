from __future__ import annotations

import json
from datetime import datetime, timezone
import os
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

APP_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = APP_ROOT.parents[1]
for candidate in (APP_ROOT, APP_ROOT / "tests", REPOSITORY_ROOT / "src"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from super_brain.automation import WorkspaceService
from super_brain.automation_rules import AutomationRuleService
from super_brain.config import MonitorConfig, write_default_config
from super_brain.models import Sample
from super_brain.scenarios import ScenarioService
from super_brain.scenario_advice import ScenarioAdviceService
from super_brain.proactive_coordination import ProactiveCoordinationService
from super_brain.insights import LocalInsightService
from super_brain.storage import LocalStore
from super_brain.tasking import TaskService
from super_brain.workflow import WorkflowService


NOW = datetime(2026, 11, 25, 9, 0, tzinfo=timezone.utc)


def _sample(store: LocalStore, at: datetime = NOW, *, power: str = "plugged_in") -> None:
    store.record_sample(Sample(
        collected_at=at, monotonic_seconds=10.0, cpu_name="Synthetic CPU",
        cpu_percent=18.0, cpu_frequency_ghz=2.4, memory_total_bytes=8 * 1024**3,
        memory_percent=38.0, power_state=power,
    ))


def _services(tmp_path: Path):
    db = tmp_path / "workspace.sqlite3"
    store = LocalStore(db)
    tasks = TaskService(store, 10)
    workspace = WorkspaceService(tasks)
    workflows = WorkflowService(store, tasks)
    automation = AutomationRuleService(store, tasks)
    data_dir = tmp_path / "scenario-insight"
    data_dir.mkdir()
    write_default_config(data_dir / "config.ini")
    core = SimpleNamespace(
        tasks=tasks, isolated_database_path=db, isolated_root=tmp_path,
    )
    return store, core, workflows, automation, data_dir


def test_scenario_insight_adapter_requires_explicit_persistent_session_and_matching_store(tmp_path):
    from domain.scenario_insight_lab import ScenarioInsightLabAdapter

    store, core, workflows, automation, data_dir = _services(tmp_path)
    try:
        with pytest.raises(ValueError, match="持久化会话"):
            ScenarioInsightLabAdapter(core, data_dir=data_dir, persistent_session=False)
        wrong = SimpleNamespace(
            tasks=TaskService(LocalStore(tmp_path / "other.sqlite3"), 10),
            isolated_database_path=tmp_path / "workspace.sqlite3", isolated_root=tmp_path,
        )
        with pytest.raises(ValueError, match="数据库身份"):
            ScenarioInsightLabAdapter(wrong, data_dir=data_dir, persistent_session=True)
        wrong.tasks.store.close()
    finally:
        automation.release_worker_after_shutdown()
        store.close()


def test_scenario_cards_crud_versions_and_reopen_through_v1_store(tmp_path):
    from domain.scenario_insight_lab import ScenarioInsightLabAdapter

    store, core, workflows, automation, data_dir = _services(tmp_path)
    adapter = ScenarioInsightLabAdapter(
        core, data_dir=data_dir, persistent_session=True,
        workflow_service=workflows, automation_service=automation,
    )
    try:
        created = adapter.save_card(
            "早间准备", "先检查状态再进入常用模块。",
            [{"target_type": "feature", "target_id": "device.home"}],
            {"power_state": "plugged_in"},
        )
        assert created["version"] == 1 and created["enabled"] is True
        edited = adapter.save_card(
            "早间准备", "查看设备与今日状态。",
            [{"target_type": "feature", "target_id": "coordination.center"}],
            {"power_state": "plugged_in"},
            scenario_id=created["scenarioId"], expected_version=1,
        )
        assert edited["version"] == 2
        with pytest.raises(ValueError, match="版本"):
            adapter.save_card(
                "过期修改", "", [{"target_type": "feature", "target_id": "device.home"}], {},
                scenario_id=created["scenarioId"], expected_version=1,
            )
        assert adapter.set_card_enabled(created["scenarioId"], 2, False) == 3
        assert adapter.set_card_enabled(created["scenarioId"], 3, True) == 4
        with pytest.raises(ValueError, match="明确确认"):
            adapter.delete_card(created["scenarioId"], 4, user_confirmed=False)
        adapter.close()
        reopened = LocalStore(store.database_path)
        try:
            row = reopened.scenario_card(created["scenarioId"])
            assert row is not None and row["version"] == 4 and row["enabled"] == 1
            assert json.loads(row["conditions_json"]) == {"power_state": "plugged_in"}
            assert row["items"][0]["target_id"] == "coordination.center"
            reopened.delete_scenario_card(created["scenarioId"], 4, user_confirmed=True)
            assert reopened.scenario_card(created["sc