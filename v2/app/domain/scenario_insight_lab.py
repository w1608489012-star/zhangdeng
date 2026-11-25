"""Persistent-session adapter over V1 scenario, coordination and insight services."""

from __future__ import annotations

import json
from pathlib import Path
import sqlite3
import threading
import time
from typing import Any

from super_brain.automation_rules import AutomationRuleService
from super_brain.config import MonitorConfig, write_default_config
from super_brain.insights import LocalInsightService
from super_brain.proactive_coordination import ProactiveCoordinationService
from super_brain.scenario_advice import ScenarioAdviceService
from super_brain.scenarios import ScenarioService
from super_brain.workflow import WorkflowService


MAX_CARDS = 64
MAX_TARGETS = 512
MAX_RECOMMENDATIONS = 12
MAX_CANDIDATES = 10
MAX_HISTORY = 64
_FEATURE_ROUTES = {
    "device.home": "device", "device.profile": "device", "device.trends": "device",
    "device.health": "device", "device.report": "device", "files.center": "files",
    "apps.center": "apps", "workspaces.center": "workspace", "windows.center": "running-windows",
    "skills.center": "skills-catalog", "rules.center": "automation",
    "workflows.center": "workflow-center", "coordination.center": "coordination",
    "scenario.center": "coordination", "commands.center": "commands",
    "clipboard.center": "clipboard", "personal.center": "personal-knowledge",
    "personal.skills": "personal-skills", "diagnostics.center": "device",
}


class ScenarioInsightLabAdapter:
    """Expose bounded V1-backed operations only inside the REALUSE04 session."""

    def __init__(
        self, workspace_core, *, data_dir: Path, persistent_session: bool,
        workflow_service=None, automation_service=None,
        sample_interval_seconds: int = 10, now=None,
    ) -> None:
        if persistent_session is not True:
            raise ValueError("情境建议与洞察仅能连接明确启用的 V2 持久化会话")
        if workspace_core is None or getattr(workspace_core, "tasks", None) is None:
            raise ValueError("情境建议与洞察需要现有持久化工作空间会话")
        self.tasks = workspace_core.tasks
        self.store = self.tasks.store
        raw_db = getattr(workspace_core, "isolated_database_path", None)
        raw_root = getattr(workspace_core, "isolated_root", None)
        if not raw_db or not raw_root:
            raise ValueError("持久化数据库身份不可读取")
        self.database_path = Path(raw_db).resolve(strict=True)
        self.isolated_root = Path(raw_root).resolve(strict=True)
        if (not self.database_path.is_file()
                or self.database_path != Path(self.store.database_path).resolve(strict=True)
                or not self.database_path.is_relative_to(self.isolated_root)):
            raise ValueError("情境服务数据库身份与当前 V2 持久化会话不一致")
        self.data_dir = Path(data_dir)
        if self.data_dir.is_symlink():
            raise ValueError("情境服务数据目录不能使用符号链接")
        self.data_dir.mkdir(parents=True, exist_ok=True)
        resolved_data = self.data_dir.resolve(strict=True)
        if not resolved_data.is_relative_to(self.isolated_root) or not resolved_data.is_dir():
            raise ValueError("情境协调偏好必须保存在当前 V2 专属数据目录内")
        self.data_dir = resolved_data
        config_path = self.data_dir / "config.ini"
        if not config_path.exists():
            write_default_config(config_path)
        if config_path.is_symlink() or not config_path.is_file():
            raise ValueError("情境诊断配置身份不可核验")
        self.sample_interval_seconds = max(1, int(sample_interval_seconds))
        self._owner_thread = threading.get_ident()
        self._closed = False
        self._now = now

        self.scenarios = ScenarioService(
            self.store, self.data_dir,
            sample_interval_seconds=self.sample_interval_seconds, now=now,
        )
        self.advice = ScenarioAdviceService(self.scenarios)
        self.workflow_service = workflow_service or WorkflowService(self.store, self.tasks)
        self.automation_service = automation_service or AutomationRuleService(self.store, self.tasks)
        self.coordination = ProactiveCoordinationService(
            self.store, self.workflow_service, self.automation_service,
            # Keep this leaf short: the V1 preference writer also creates a
            # temporary file in this directory, and Windows temp names can
            # otherwise exceed MAX_PATH under deeply nested isolated roots.
            self.data_dir / "c", self.sample_interval_seconds,
        )
        insight_config = MonitorConfig(
            sample_interval_seconds=self.sample_interval_seconds,
            observation_window_seconds=max(60, self.sample_interval_seconds),
        )
        self.insight_service = LocalInsightService(self.database_path, insight_config, now=now)
        self._last_recommendations: dict[str, Any] = {}
        self._last_s