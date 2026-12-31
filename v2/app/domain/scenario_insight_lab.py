"""Persistent-session adapter over V1 scenario, coordination and insight services."""

from __future__ import annotations

import json
import hashlib
import hmac
from pathlib import Path
import re
import secrets
import sqlite3
import threading
import time
from datetime import datetime, timezone
from typing import Any

from super_brain.automation_rules import AutomationRuleService
from super_brain.coordination import CoordinationService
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
MAX_TASK_HISTORY = 50
MAX_TASK_EVENTS = 8
MAX_TASK_AUDITS = 8
MAX_STANDALONE_PERMISSION_AUDITS = 50
TASK_HISTORY_TYPES = ("全部类型", "应用启动", "工作空间启动", "文件搜索", "文件预览",
                      "工作流", "自动化规则", "设备监测", "私人资料", "本地任务")
TASK_HISTORY_STATUSES = ("全部状态", "等待处理", "等待授权", "正在执行", "已完成记录",
                         "失败记录", "已取消记录", "等待资源", "需核查")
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

# Exact task-independent audit contracts traced to V1 writers, plus the
# compatible V2 automatic-recovery workspace_created record.
_STANDALONE_PERMISSION_AUDIT_CONTRACTS = {
    ("app.launch", "application.launch", "application_registered", "granted"): ("应用授权", "登记应用", "已授权", "positive-id"),
    ("app.launch", "application.launch", "application_reauthorized", "granted"): ("应用授权", "重新核验应用", "已授权", "positive-id"),
    ("app.launch", "application.launch", "application_grant_changed", "granted"): ("应用授权", "变更应用授权", "已授权", "positive-id"),
    ("app.launch", "application.launch", "application_grant_changed", "revoked"): ("应用授权", "变更应用授权", "已撤权", "positive-id"),
    ("file.search", "filesystem.search", "file_directory_authorization", "granted"): ("文件目录授权", "目录搜索权限", "已授权", "none"),
    ("file.search", "filesystem.search", "file_directory_authorization", "not_granted"): ("文件目录授权", "目录搜索权限", "未授权", "none"),
    ("file.rename", "filesystem.rename", "file_directory_authorization", "granted"): ("文件目录授权", "重命名权限记录", "已授权", "none"),
    ("file.rename", "filesystem.rename", "file_directory_authorization", "not_granted"): ("文件目录授权", "重命名权限记录", "未授权", "none"),
    ("filesystem.open_directory", "filesystem.open_directory", "file_directory_authorization", "granted"): ("文件目录授权", "目录定位权限", "已授权", "none"),
    ("filesystem.open_directory", "filesystem.open_directory", "file_directory_authorization", "not_granted"): ("文件目录授权", "目录定位权限", "未授权", "none"),
    ("file.search", "filesystem.search", "file_directory_grant_changed", "granted"): ("文件目录授权", "变更目录搜索权限", "已授权", "none"),
    ("file.search", "filesystem.search", "file_directory_grant_changed", "revoked"): ("文件目录授权", "变更目录搜索权限", "已撤权", "none"),
    ("file.rename", "filesystem.rename", "file_directory_grant_changed", "granted"): ("文件目录授权", "变更重命名权限记录", "已授权", "none"),
    ("file.rename", "filesystem.rename", "file_directory_grant_changed", "revoked"): ("文件目录授权", "变更重命名权限记录", "已撤权", "none"),
    ("filesystem.open_directory", "filesystem.open_directory", "file_directory_grant_changed", "granted"): ("文件目录授权", "变更目录定位权限", "已授权", "none"),
    ("filesystem.open_directory", "filesystem.open_directory", "file_directory_grant_changed", "revoked"): ("文件目录授权", "变更目录定位权限", "已撤权", "none"),
    ("file.rename", "filesystem.directory", "file_directory_state_changed", "enabled"): ("文件目录授权", "目录授权状态", "目录已启用", "none"),
    ("file.rename", "filesystem.directory", "file_directory_state_changed", "revoked"): ("文件目录授权", "目录授权状态", "目录已撤权", "none"),
    ("workspace.launch", "workspace.configuration", "workspace_created", "completed"): ("工作空间配置", "创建配置", "已记录", "none"),
    ("workspace.launch", "workspace.configuration", "workspace_updated", "completed"): ("工作空间配置", "更新配置", "已记录", "none"),
    ("workspace.launch", "workspace.configuration", "workspace_enabled", "enabled"): ("工作空间配置", "启用配置", "已启用", "none"),
    ("workspace.launch", "workspace.configuration", "workspace_disabled", "revoked"): ("工作空间配置", "停用配置", "已停用", "none"),
    ("workspace.launch", "workspace.configuration", "workspace_deleted", "deleted"): ("工作空间配置", "删除配置", "已删除", "none"),
    ("workspace.launch", "favorite.configuration", "favorite_added", "completed"): ("快捷入口收藏", "添加收藏", "已记录", "none"),
    ("workspace.launch", "favorite.configuration", "favorite_enabled", "enabled"): ("快捷入口收藏", "启用收藏", "已启用", "none"),
    ("workspace.launch", "favorite.configuration", "favorite_disabled", "disabled"): ("快捷入口收藏", "停用收藏", "已停用", "none"),
    ("workspace.launch", "favorite.configuration", "favorite_deleted", "deleted"): ("快捷入口收藏", "删除收藏", "已删除", "none"),
    ("file.search", "filesystem.search", "organization_preview", "approved"): ("文件整理建议", "生成只读整理建议", "已允许", "none"),
}


def install_shared_snapshot_connection_guard(store):
    """Guard every consumer of the persistent LocalStore connection after an
    owned read snapshot can no longer prove that SQLite returned to a safe
    state.  SQLite's authorizer is connection-wide; re-registering it on
    poison also invalidates Python sqlite's cached prepared statements.
    """
    state = getattr(store, "_scenario_snapshot_connection_guard", None)
    if state is not None:
        return state
    connection = store.connection
    state = {
        "lock": threading.RLock(),
        "poisoned": False,
        "reason": "",
        "recovery_active": False,
        "recovery_thread": None,
        "active_snapshot": None,
        "snapshot_savepoint": "",
        "snapshot_attempted": False,
        "snapshot_owner_thread": None,
        "authorizer": None,
    }

    def authorize(action, arg1, arg2, _database, _trigger):
        with state["lock"]:
            if not state["poisoned"]:
                return sqlite3.SQLITE_OK
            if (state["recovery_active"]
                    and state["recovery_thread"] == threading.get_ident()):
                if action == sqlite3.SQLITE_TRANSACTION and str(arg1).upper() == "ROLLBACK":
                    return sqlite3.SQLITE_OK
                # The only read permitted while recovering is the literal
                # SELECT 1 health probe; it has no table reads or functions.
                if action == sqlite3.SQLITE_SELECT and arg1 is None and arg2 is None:
                    return sqlite3.SQLITE_OK
            return sqlite3.SQLITE_DENY

    state["authorizer"] = authorize
    connection.set_authorizer(authorize)
    store._scenario_snapshot_connection_guard = state
    return state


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
        self._snapshot_connection_guard = install_shared_snapshot_connection_guard(self.store)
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
        self._last_snapshot: dict[str, Any] = self._empty_snapshot("尚未读取本地状态；未知不表示没有待处理事项。")
        self._last_insights: dict[str, Any] = self._empty_insights()
        self._task_history_salt = secrets.token_bytes(32)
        self._task_history: tuple[dict[str, Any], ...] = ()
        self._task_history_details: dict[str, dict[str, Any]] = {}
        self._standalone_permission_audits: tuple[dict[str, Any], ...] = ()
        self._standalone_permission_audit_status = "尚未读取独立权限审计记录。"
        self._standalone_permission_audit_cursor: tuple[str, int] | None = None
        self._standalone_permission_audit_has_more = False
        self._task_history_filter_type = "全部类型"
        self._task_history_filter_status = "全部状态"
        self._task_history_approval_summary: dict[str, int] = {
            "pending": 0, "activePending": 0, "approved": 0,
            "rejected": 0, "cancelled": 0, "expired": 0, "superseded": 0,
        }
        self._selected_task: dict[str, Any] = {}
        self._coordination_rows: tuple[dict[str, Any], ...] = ()
        self._coordination_alerts: tuple[dict[str, Any], ...] = ()
        self._coordination_job_ids: dict[str, int] = {}
        self._coordination_alert_ids: dict[str, int] = {}
        self.coordination_status = "尚未只读刷新统一协调队列。"
        self.task_history_status = "尚未读取统一任务历史；本页不会自动刷新。"
        self.last_refresh_ms = 0.0

    @property
    def enabled(self) -> bool:
        return not self._closed

    @property
    def status(self) -> str:
        return str(self._last_snapshot.get("status", "状态未知"))

    @property
    def home_summary(self) -> str:
        if self._closed:
            return "当前会话已关闭；没有读取协调与洞察数据。"
        snapshot = self._last_snapshot
        if not snapshot.get("readable", False):
            return "本地待处理状态未知；打开协调与洞察页面后可手动刷新核验。"
        items = list(snapshot.get("homeCandidates", ()))[:3]
        if not items:
            return "本次已读取本地协调记录；暂无活动提醒，这不表示设备或任务整体正常。"
        return " · ".join(str(item.get("title", "待核验事项"))[:60] for item in items)

    def _assert_owner(self) -> None:
        if self._closed:
            raise RuntimeError("情境服务已关闭")
        if threading.get_ident() != self._owner_thread:
            raise RuntimeError("V1 情境业务连接只能由其所属界面线程访问")

    def _check_scope(self) -> None:
        root = self.isolated_root.resolve(strict=True)
        database = self.database_path.resolve(strict=True)
        data_dir = self.data_dir.resolve(strict=True)
        if (database != Path(self.store.database_path).resolve(strict=True)
                or not database.is_relative_to(root) or not data_dir.is_relative_to(root)):
            raise RuntimeError("持久化会话身份或目录范围已变化；拒绝继续访问")

    def _snapshot_connection_unavailable(self) -> str:
        state = self._snapshot_connection_guard
        with state["lock"]:
            if state["poisoned"]:
                return "共享数据库连接事务状态无法确认；已停止继续读取和写入，请关闭会话后重新核验。"
        return ""

    def _begin_read_snapshot(self, connection, savepoint: str) -> str:
        state = self._snapshot_connection_guard
        unavailable = self._snapshot_connection_unavailable()
        if unavailable:
            raise sqlite3.OperationalError(unavailable)
        if connection.in_transaction:
            raise sqlite3.OperationalError(
                "只读快照未开始：共享连接已有调用方事务，不能取得事务所有权。"
            )
        token = secrets.token_hex(16)
        with state["lock"]:
            if state["active_snapshot"] is not None:
                raise sqlite3.OperationalError("另一个共享连接快照尚未结束。")
            state["active_snapshot"] = token
            state["snapshot_savepoint"] = savepoint
            state["snapshot_attempted"] = True
            state["snapshot_owner_thread"] = threading.get_ident()
        try:
            connection.execute(f"SAVEPOINT {savepoint}")
        except Exception:
            # This operation started with a clean connection. If SQLite now
            # reports an open transaction, only this attempted SAVEPOINT can
            # have created it on the connection's owning thread.
            if connection.in_transaction:
                self._cleanup_owned_read_snapshot(token, savepoint)
            else:
                self._clear_read_snapshot_owner(token)
            raise
        return token

    def _clear_read_snapshot_owner(self, token: str) -> None:
        state = self._snapshot_connection_guard
        with state["lock"]:
            if state["active_snapshot"] == token:
                state["active_snapshot"] = None
                state["snapshot_savepoint"] = ""
                state["snapshot_attempted"] = False
                state["snapshot_owner_thread"] = None

    def _finish_read_snapshot(self, connection, token: str, savepoint: str) -> None:
        connection.execute(f"RELEASE SAVEPOINT {savepoint}")
        if connection.in_transaction:
            raise sqlite3.DatabaseError("读取快照释放后事务仍处于打开状态")
        self._clear_read_snapshot_owner(token)

    def _cleanup_owned_read_snapshot(self, token: str, savepoint: str) -> str:
        """Release an owned read snapshot or poison the whole shared connection.

        A whole-connection rollback is allowed only for the token that began
        on a confirmed transaction-free connection. Recovery is accepted only
        after SQLite reports no active transaction and a read-only SELECT 1
        succeeds. Otherwise the authorizer remains fail-closed for all users
        of this LocalStore connection.
        """
        state = self._snapshot_connection_guard
        connection = self.store.connection
        with state["lock"]:
            owns_snapshot = (
                state["active_snapshot"] == token
                and state["snapshot_savepoint"] == savepoint
                and bool(state["snapshot_attempted"])
                and state["snapshot_owner_thread"] == threading.get_ident()
            )
        if not owns_snapshot:
            return "没有确认本次读取拥有事务；未执行连接级回滚。"
        try:
            connection.execute(f"ROLLBACK TO SAVEPOINT {savepoint}")
            connection.execute(f"RELEASE SAVEPOINT {savepoint}")
            if connection.in_transaction:
                raise sqlite3.DatabaseError("只读快照释放后事务仍处于打开状态")
            self._clear_read_snapshot_owner(token)
            return "读取快照已回滚并释放；没有回滚外部事务。"
        except Exception as savepoint_cleanup_error:
            with state["lock"]:
                state["poisoned"] = True
                state["reason"] = (
                    f"savepoint cleanup failed: {type(savepoint_cleanup_error).__name__}: "
                    f"{savepoint_cleanup_error}"
                )
                state["recovery_active"] = True
                state["recovery_thread"] = threading.get_ident()
            try:
                # Re-registering the already-installed state-aware authorizer
                # flushes statements prepared before contamination; cached
                # SQL cannot bypass the fail-closed gate. Keep the prior
                # callback installed throughout this transition.
                authorizer = state["authorizer"]
                connection.set_authorizer(authorizer)
                if connection.in_transaction:
                    if not owns_snapshot:
                        raise sqlite3.DatabaseError("不能确认事务所有权；拒绝连接级回滚")
                    connection.rollback()
                if connection.in_transaction:
                    raise sqlite3.DatabaseError("兜底回滚后事务仍处于打开状态")
                row = connection.execute("SELECT 1").fetchone()
                if row is None or tuple(row) != (1,) or connection.in_transaction:
                    raise sqlite3.DatabaseError("兜底回滚后的连接健康探针未通过")
                with state["lock"]:
                    state["poisoned"] = False
                    state["reason"] = ""
                self._clear_read_snapshot_owner(token)
                return (
                    "SAVEPOINT 清理失败；仅回滚了本次拥有的事务，且 SELECT 1 已确认连接恢复。"
                )
            except Exception as recovery_error:
                with state["lock"]:
                    state["poisoned"] = True
                    state["reason"] = (
                        f"{state['reason']}; recovery failed: "
                        f"{type(recovery_error).__name__}: {recovery_error}"
                    )
                self._clear_read_snapshot_owner(token)
                return "共享数据库连接未能通过恢复核验；连接保持持续 fail-closed。"
            finally:
                with state["lock"]:
                    state["recovery_active"] = False
                    state["recovery_thread"] = None

    def cards(self) -> list[dict[str, Any]]:
        self._assert_owner()
        self._check_scope()
        result = []
        for row in self.scenarios.list_cards()[:MAX_CARDS]:
            try:
                conditions = json.loads(str(row.get("conditions_json", "{}")))
                if not isinstance(conditions, dict):
                    conditions = {}
            except (TypeError, ValueError, json.JSONDecodeError):
                conditions = {}
            result.append({
                "scenarioId": str(row["scenario_id"]), "name": str(row["name"]),
                "description": str(row["description"]), "version": int(row["version"]),
                "enabled": bool(row["enabled"]),
                "proactiveEnabled": bool(row.get("proactive_enabled", False)),
                "conditions": conditions,
                "items": [{
                    "itemOrder": int(item["item_order"]),
                    "targetType": str(item["target_type"]),
                    "targetId": str(item["target_id"]),
                } for item in row.get("items", ())[:16]],
            })
        return result

    def targets(self) -> list[dict[str, Any]]:
        self._assert_owner()
        self._check_scope()
        return [{
            "targetType": item.target_type, "targetId": item.target_id,
            "label": item.label[:100], "available": bool(item.available),
        } for item in self.scenarios.available_targets()[:MAX_TARGETS]]

    def save_card(
        self, name: str, description: str, items: list[dict[str, Any]],
        conditions: dict[str, Any], *, scenario_id: str = "", expected_version: int = 0,
    ) -> dict[str, Any]:
        self._assert_owner()
        self._check_scope()
        if not isinstance(items, list) or len(items) > 16:
            raise ValueError("情境入口数量超出当前 V1 上限")
        normalized = [(str(item.get("target_type", "")), str(item.get("target_id", "")))
                      for item in items if isinstance(item, dict)]
        if len(normalized) != len(items):
            raise ValueError("情境入口格式无效")
        if scenario_id:
            version = self.scenarios.update_card(
                scenario_id, expected_version, name, description, normalized, conditions,
            )
            actual_id = scenario_id
        else:
            actual_id = self.scenarios.create_card(name, description, normalized, conditions)
            version = 1
        row = self.store.scenario_card(actual_id)
        if (row is None or str(row["scenario_id"]) != actual_id
                or int(row["version"]) != version
                or str(row["name"]) != name.strip()):
            raise RuntimeError("保存后的情境卡无法由 V1 数据库独立回读；请刷新核验")
        self._last_recommendations.pop(actual_id, None)
        return self._card_view(row)

    @staticmethod
    def _card_view(row: dict[str, Any]) -> dict[str, Any]:
        try:
            conditions = json.loads(str(row.get("conditions_json", "{}")))
        except (TypeError, ValueError, json.JSONDecodeError):
            conditions = {}
        if not isinstance(conditions, dict):
            conditions = {}
        return {
            "scenarioId": str(row["scenario_id"]), "name": str(row["name"]),
            "description": str(row["description"]), "version": int(row["version"]),
            "enabled": bool(row["enabled"]),
            "proactiveEnabled": bool(row.get("proactive_enabled", False)),
            "conditions": conditions,
            "items": [{"itemOrder": int(i["item_order"]), "targetType": str(i["target_type"]),
                       "targetId": str(i["target_id"])} for i in row.get("items", ())[:16]],
        }

    def set_card_enabled(self, scenario_id: str, expected_version: int, enabled: bool) -> int:
        self._assert_owner()
        self._check_scope()
        result = self.scenarios.set_enabled(scenario_id, expected_version, enabled)
        self._last_recommendations.pop(scenario_id, None)
        return result

    def set_proactive_enabled(self, scenario_id: str, enabled: bool) -> bool:
        self._assert_owner()
        self._check_scope()
        if type(enabled) is not bool:
            raise ValueError("主动建议状态必须是明确布尔值")
        row = self.store.scenario_card(scenario_id)
        if row is None or not bool(row["enabled"]):
            raise ValueError("情境卡已失效或停用；没有更改主动建议状态")
        self.advice.set_card_enabled(scenario_id, enabled)
        self._last_recommendations.pop(scenario_id, None)
        return bool(self.store.scenario_card(scenario_id).get("proactive_enabled", False))

    def delete_card(self, scenario_id: str, expected_version: int, *, user_confirmed: bool) -> bool:
        self._assert_owner()
        self._check_scope()
        self.scenarios.delete_card(scenario_id, expected_version, user_confirmed=user_confirmed)
        self._last_recommendations.pop(scenario_id, None)
        return self.store.scenario_card(scenario_id) is None

    def refresh(self) -> dict[str, Any]:
        self._assert_owner()
        self._check_scope()
        unavailable = self._snapshot_connection_unavailable()
        if not unavailable and self.store.connection.in_transaction:
            unavailable = (
                "共享数据库连接已有调用方事务；本次刷新已停止，没有读取或回滚该事务。"
            )
        if unavailable:
            self._last_snapshot = self._empty_snapshot(unavailable)
            self.task_history_status = unavailable
            self._standalone_permission_audit_status = unavailable
            self.coordination_status = unavailable
            return self.snapshot()
        started = time.perf_counter()
        try:
            evaluation = self.advice.evaluate_and_revalidate("manual_refresh", manual_view=True)
            self._last_recommendations = {item.scenario_id: item for item in evaluation.recommendations}
            # Scenario advice and proactive freshness must use one clock
            # snapshot. Apart from deterministic tests, this also avoids
            # inconsistent expiry decisions if the system clock changes
            # between the two bounded reads.
            coordination_now = self._now() if self._now is not None else datetime.now(timezone.utc)
            snapshot = self.coordination.refresh(evaluation, now=coordination_now)
            self._last_insights = self.insights()
            self._last_snapshot = self._snapshot_view(snapshot, evaluation)
            self._last_snapshot["status"] = snapshot.status or (
                "本地事实已重新读取；建议不会自动执行。" if self._last_snapshot["readable"]
                else "本地状态读取不完整；未知不表示没有待处理事项。"
            )
        except (OSError, sqlite3.Error, ValueError, TypeError, KeyError, RuntimeError):
            self._last_snapshot = self._empty_snapshot(
                "本地状态读取失败或结构未知；没有显示为无记录，也未执行任何建议。"
            )
        finally:
            self.last_refresh_ms = max(0.0, (time.perf_counter() - started) * 1000.0)
        return self.snapshot()

    def _snapshot_view(self, snapshot, evaluation) -> dict[str, Any]:
        recommendations = [self._recommendation_view(item) for item in evaluation.recommendations[:MAX_RECOMMENDATIONS]]
        candidates = [self._candidate_view(item) for item in snapshot.candidates[:MAX_CANDIDATES]]
        history = [self._ledger_view(item) for item in snapshot.history[:MAX_HISTORY]]
        return {
            "readable": not bool(snapshot.status and ("失败" in snapshot.status or "未知" in snapshot.status)),
            "status": str(snapshot.status or ""),
            "recommendations": recommendations,
            "candidates": candidates,
            "homeCandidates": [self._candidate_view(item) for item in snapshot.home_candidates[:3]],
            "history": history,
            "paused": bool(snapshot.paused), "doNotDisturb": bool(snapshot.do_not_disturb),
            "workflowAttention": bool(snapshot.preferences.workflow_attention),
            "automationAttention": bool(snapshot.preferences.automation_attention),
            "truncatedCount": int(snapshot.truncated_count),
            "evidenceExpired": bool(evaluation.evidence_expired),
            "activeCardCount": int(evaluation.active_card_count),
        }

    @staticmethod
    def _recommendation_view(item) -> dict[str, Any]:
        evidence = item.evidence
        state = str(item.state)
        conclusion = {
            "recommended": "本地规则条件匹配；这只是建议，不是执行许可。",
            "caution": "条件匹配但存在需谨慎核验的事实；建议不构成执行许可。",
            "not_matched": "当前本地事实不满足已保存条件。",
            "unknown": "依据不足或已过期；不能解释为正常。",
            "unavailable": "引用目标不可用；本建议不能作为操作入口。",
            "disabled": "情境卡已停用；没有生成有效建议。",
        }.get(state, "情境状态无法识别；请回到来源页面核验。")
        reasons = [str(x)[:320] for x in item.reasons[:16]]
        captured_at = str(evidence.captured_at_utc or "")[:48]
        if evidence.sample_time_utc and evidence.sample_age_seconds is not None:
            freshness = (
                f"设备样本时间（UTC）：{str(evidence.sample_time_utc)[:48]}；"
                f"读取时样本年龄 {max(0, int(evidence.sample_age_seconds))} 秒。"
            )
        else:
            freshness = "本次评估没有可用设备采样时间；不据此推断设备正常。"
        limitations = [str(evidence.device_reason or "本建议仅使用本地证据。")[0:240]]
        limitations.extend(
            f"{str(target.label)[:80]}：{str(target.reason)[:180]}"
            for target in item.items[:8]
            if str(target.state) in {"unknown", "unavailable", "attention"}
        )
        if not limitations:
            limitations = ["建议不授权、不批准，也不自动执行目标操作。"]
        available_targets = sum(1 for target in item.items if str(target.state) == "available")
        safe_next_step = (
            "如需继续，请逐个选择“重新核验并打开”回到原业务页面；该操作不会自动执行。"
            if available_targets else "先打开原业务页面刷新事实与权限；在可用目标得到核验前不要执行。"
        )
        return {
            "scenarioId": item.scenario_id, "name": item.name[:48],
            "description": item.description[:240], "version": int(item.version),
            "enabled": bool(item.enabled), "proactiveEnabled": bool(item.proactive_enabled),
            "state": state, "reasons": reasons,
            "explanation": {
                "conclusion": conclusion,
                "basis": "；".join(reasons)[:1200] or "没有可用的条件评估说明。",
                "timeliness": (f"证据读取时间（UTC）：{captured_at}。{freshness}"
                               if captured_at else freshness),
                "limitations": "；".join(limitations)[:1200],
                "safeNextStep": safe_next_step,
            },
            "conditions": dict(item.conditions),
            "evidence": {
                "capturedAtUtc": str(evidence.captured_at_utc)[:48],
                "sampleTimeUtc": str(evidence.sample_time_utc or "")[:48],
                "sampleAgeSeconds": evidence.sample_age_seconds,
                "powerState": str(evidence.power_state), "deviceState": str(evidence.device_state),
                "queueCongested": evidence.queue_congested,
                "queueWaiting": evidence.queue_waiting, "queueCapacity": evidence.queue_capacity,
            },
            "items": [{
                "itemOrder": int(x.item_order), "targetType": str(x.target_type),
                "targetId": str(x.target_id), "label": str(x.label)[:100],
                "state": str(x.state), "reason": str(x.reason)[:320],
                "targetVersion": x.target_version,
                "permissionState": str(x.permission_state)[:80],
            } for x in item.items[:16]],
        }

    @staticmethod
    def _candidate_view(item) -> dict[str, Any]:
        return {
            "sourceKind": str(item.source_kind), "signature": str(item.signature),
            "title": str(item.title)[:100], "stateCode": str(item.state_code),
            "priority": str(item.priority), "freshness": str(item.freshness),
            "evidenceTime": str(item.evidence_time or "")[:48],
            "why": str(item.why)[:320], "nextRoute": str(item.next_route),
        }

    @staticmethod
    def _ledger_view(item) -> dict[str, Any]:
        return {
            "sourceKind": str(item.source_kind), "signature": str(item.signature),
            "stateCode": str(item.state_code), "priority": str(item.priority),
            "freshness": str(item.freshness), "evidenceTime": str(item.evidence_time or "")[:48],
            "firstSeenUtc": str(item.first_seen_utc)[:48], "lastSeenUtc": str(item.last_seen_utc)[:48],
            "disposition": str(item.disposition), "snoozeUntilUtc": str(item.snooze_until_utc or "")[:48],
        }

    def snapshot(self) -> dict[str, Any]:
        self._assert_owner()
        return {
            **self._last_snapshot,
            "refreshMs": round(self.last_refresh_ms, 3),
            "insights": self._last_insights,
        }

    @property
    def task_history(self) -> tuple[dict[str, Any], ...]:
        self._assert_owner()
        return tuple(row for row in self._task_history
                     if (self._task_history_filter_type == "全部类型"
                         or row["skill"] == self._task_history_filter_type)
                     and (self._task_history_filter_status == "全部状态"
                          or row["status"] == self._task_history_filter_status))

    @property
    def task_history_filter_type(self) -> str:
        return self._task_history_filter_type

    @property
    def task_history_filter_status(self) -> str:
        return self._task_history_filter_status

    @property
    def task_history_approval_summary(self) -> dict[str, int]:
        self._assert_owner()
        return dict(self._task_history_approval_summary)

    @property
    def standalone_permission_audits(self) -> tuple[dict[str, Any], ...]:
        self._assert_owner()
        return tuple(dict(row) for row in self._standalone_permission_audits)

    @property
    def standalone_permission_audit_status(self) -> str:
        self._assert_owner()
        return self._standalone_permission_audit_status

    @property
    def standalone_permission_audit_has_more(self) -> bool:
        self._assert_owner()
        return bool(self._standalone_permission_audit_has_more)

    def set_task_history_filters(self, *, skill: str | None = None, status: str | None = None) -> bool:
        self._assert_owner()
        self._check_scope()
        next_skill = self._task_history_filter_type if skill is None else str(skill)
        next_status = self._task_history_filter_status if status is None else str(status)
        if next_skill not in TASK_HISTORY_TYPES or next_status not in TASK_HISTORY_STATUSES:
            return False
        self._task_history_filter_type = next_skill
        self._task_history_filter_status = next_status
        selected_key = str(self._selected_task.get("selectionKey", ""))
        if selected_key and not any(row["selectionKey"] == selected_key for row in self.task_history):
            self._selected_task = {}
        return True

    @property
    def selected_task(self) -> dict[str, Any]:
        self._assert_owner()
        return dict(self._selected_task)

    @staticmethod
    def _safe_history_timestamp(value: Any) -> str:
        raw = str(value or "")
        if not re.fullmatch(
                r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?"
                r"(?:Z|[+-]\d{2}:\d{2})",
                raw,
        ):
            return "时间未知"
        try:
            parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
            if parsed.tzinfo is None or parsed.utcoffset() is None:
                return "时间未知"
            return parsed.astimezone(timezone.utc).isoformat(timespec="seconds")
        except (ValueError, OverflowError):
            return "时间未知"

    def _standalone_permission_audit_row(
        self, row: Any, registered_skill_ids: set[str],
    ) -> dict[str, Any]:
        skill_id = str(row["skill_id"] or "")
        permission = str(row["permission"] or "")
        action = str(row["action"] or "")
        decision = str(row["decision"] or "")
        target_id = row["target_id"]
        target_is_positive_id = isinstance(target_id, int) and not isinstance(target_id, bool) and target_id > 0
        category = "其他独立权限记录"
        action_label = "记录需核查"
        decision_label = "状态需核查"
        recognized = False
        contract = _STANDALONE_PERMISSION_AUDIT_CONTRACTS.get(
            (skill_id, permission, action, decision),
        )
        if contract is not None:
            expected_category, expected_action, expected_decision, target_rule = contract
            target_matches = (
                target_is_positive_id if target_rule == "positive-id" else target_id is None
            )
            if target_matches:
                category = expected_category
                action_label = expected_action
                decision_label = expected_decision
                recognized = True
        elif (skill_id in registered_skill_ids and permission == "skill.enable"
              and action == "skill_state_changed" and target_id is None
              and decision in {"enabled", "disabled"}):
            # LocalStore.set_skill_enabled writes the built-in V1 skill
            # registry. Personal skill cards use a separate store.
            category = "通用技能状态"
            action_label = "更改技能状态"
            decision_label = "已启用" if decision == "enabled" else "已停用"
            recognized = True

        safe_timestamp = self._safe_history_timestamp(row["occurred_at_utc"])

        audit_id = int(row["id"])
        opaque_key = hmac.new(
            self._task_history_salt, f"permission-audit:{audit_id}".encode("ascii"), hashlib.sha256,
        ).hexdigest()[:24]
        return {
            "recordKey": opaque_key,
            "category": category,
            "action": action_label,
            "decision": decision_label,
            "timeUtc": safe_timestamp,
            # "verified" means the row matches a known writer schema and a
            # valid explicit timezone, not independent proof of the event.
            "verification": (
                "verified" if recognized and safe_timestamp != "时间未知" else "needs_review"
            ),
        }

    def _read_standalone_permission_audit_page(
        self, connection: sqlite3.Connection, before: tuple[str, int] | None,
        registered_skill_ids: set[str],
    ) -> tuple[tuple[dict[str, Any], ...], tuple[str, int] | None, bool]:
        limit = MAX_STANDALONE_PERMISSION_AUDITS + 1
        if before is None:
            rows = connection.execute(
                """SELECT id, skill_id, permission, target_id, action, decision, occurred_at_utc
                   FROM permission_audit WHERE task_id IS NULL
                   ORDER BY occurred_at_utc DESC, id DESC LIMIT ?""",
                (limit,),
            ).fetchall()
        else:
            rows = connection.execute(
                """SELECT id, skill_id, permission, target_id, action, decision, occurred_at_utc
                   FROM permission_audit WHERE task_id IS NULL
                     AND (occurred_at_utc < ? OR (occurred_at_utc = ? AND id < ?))
                   ORDER BY occurred_at_utc DESC, id DESC LIMIT ?""",
                (str(before[0]), str(before[0]), int(before[1]), limit),
            ).fetchall()
        has_more = len(rows) > MAX_STANDALONE_PERMISSION_AUDITS
        page = rows[:MAX_STANDALONE_PERMISSION_AUDITS]
        entries = tuple(self._standalone_permission_audit_row(item, registered_skill_ids) for item in page)
        cursor = (
            (str(page[-1]["occurred_at_utc"] or ""), int(page[-1]["id"]))
            if page else before
        )
        return entries, cursor, has_more

    def clear_selected_task_history_item(self) -> None:
        self._assert_owner()
        self._check_scope()
        self._selected_task = {}

    def refresh_task_history(self) -> bool:
        """Read a bounded, redacted view of V1 task and audit facts without writes."""
        self._assert_owner()
        self._check_scope()
        unavailable = self._snapshot_connection_unavailable()
        if unavailable:
            self._task_history = ()
            self._task_history_details = {}
            self._selected_task = {}
            self._task_history_approval_summary = {}
            self._standalone_permission_audits = ()
            self._standalone_permission_audit_cursor = None
            self._standalone_permission_audit_has_more = False
            self.task_history_status = unavailable
            self._standalone_permission_audit_status = unavailable
            return False
        connection = self.store.connection
        savepoint = "task_history_read_snapshot"
        snapshot_token: str | None = None
        try:
            snapshot_token = self._begin_read_snapshot(connection, savepoint)
            before = int(self.store.connection.total_changes)
            rows = self.store.list_tasks(limit=MAX_TASK_HISTORY)
            entries: list[dict[str, Any]] = []
            details_by_key: dict[str, dict[str, Any]] = {}
            approval_summary = {"pending": 0, "activePending": 0, "approved": 0,
                                "rejected": 0, "cancelled": 0, "expired": 0, "superseded": 0}
            approval_statuses = set(approval_summary) - {"activePending"}
            approval_rows = connection.execute(
                "SELECT status, COUNT(*) AS amount FROM workflow_approvals GROUP BY status",
            ).fetchall()
            for approval_row in approval_rows:
                state = str(approval_row["status"])
                if state not in approval_statuses:
                    raise sqlite3.DatabaseError("unknown approval state")
                approval_summary[state] = int(approval_row["amount"])
            now = self._now() if self._now is not None else datetime.now(timezone.utc)
            if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
                raise sqlite3.DatabaseError("approval clock is not timezone-aware")
            now_utc = now.astimezone(timezone.utc).isoformat(timespec="microseconds")
            approval_summary["activePending"] = int(connection.execute(
                """SELECT COUNT(*) FROM workflow_approvals a
                   JOIN workflow_runs r ON r.run_id=a.run_id
                   WHERE a.status='pending' AND a.expires_at_utc>? AND r.state='awaiting_approval'""",
                (now_utc,),
            ).fetchone()[0])
            registered_skill_ids = {
                str(item[0]) for item in connection.execute("SELECT skill_id FROM skills").fetchall()
            }
            standalone_permission_audits, standalone_cursor, standalone_has_more = (
                self._read_standalone_permission_audit_page(
                    connection, None, registered_skill_ids,
                )
            )
            for row in rows:
                task_id = str(row["task_id"])
                task_key = hmac.new(self._task_history_salt, task_id.encode("utf-8"), hashlib.sha256).hexdigest()[:24]
                events = self.store.connection.execute(
                    """SELECT status, event_name, occurred_at_utc FROM task_events
                       WHERE task_id = ? ORDER BY id DESC LIMIT ?""",
                    (task_id, MAX_TASK_EVENTS),
                ).fetchall()
                audits = self.store.connection.execute(
                    """SELECT action, decision, occurred_at_utc FROM permission_audit
                       WHERE task_id = ? ORDER BY id DESC LIMIT ?""",
                    (task_id, MAX_TASK_AUDITS + 1),
                ).fetchall()
                raw_status = str(row["status"])
                event_statuses = {"pending", "awaiting_authorization", "running", "completed", "failed", "cancelled", "deferred"}
                event_names = [str(item["event_name"]) for item in reversed(events)]
                safe_skill = {
                    "file.search": "文件搜索", "file.rename": "文件预览",
                    "app.launch": "应用启动", "workspace.launch": "工作空间启动",
                    "workflow.engine": "工作流", "automation.rules": "自动化规则",
                    "device.monitor": "设备监测", "personal.knowledge": "私人资料",
                }.get(str(row["skill_id"]), "本地任务")
                event_rows = [{
                    "status": (str(item["status"]) if str(item["status"]) in event_statuses
                               else "unknown_status"),
                    "event": (str(item["event_name"])
                              if re.fullmatch(r"[a-z][a-z0-9_]{0,63}", str(item["event_name"]))
                              else "unknown_event"),
                    "timeUtc": self._safe_history_timestamp(item["occurred_at_utc"]),
                } for item in reversed(events)]
                audit_rows = [{
                    "action": (str(item["action"])
                               if re.fullmatch(r"[a-z][a-z0-9_.-]{0,63}", str(item["action"]))
                               else "unknown_action"),
                    "decision": (str(item["decision"])
                                 if re.fullmatch(r"[a-z][a-z0-9_.-]{0,63}", str(item["decision"]))
                                 else "unknown_decision"),
                    "timeUtc": self._safe_history_timestamp(item["occurred_at_utc"]),
                } for item in audits[:MAX_TASK_AUDITS]]
                fields_valid = (
                    raw_status in event_statuses
                    and all(str(item["status"]) in event_statuses for item in events)
                    and all(re.fullmatch(r"[a-z][a-z0-9_]{0,63}", name) for name in event_names)
                    and all(re.fullmatch(r"[a-z][a-z0-9_.-]{0,63}", str(item["action"])) for item in audits)
                    and all(re.fullmatch(r"[a-z][a-z0-9_.-]{0,63}", str(item["decision"])) for item in audits)
                )
                consistent = bool(events and str(events[0]["status"]) == raw_status and fields_valid)
                status_label = {
                    "pending": "等待处理", "awaiting_authorization": "等待授权",
                    "running": "正在执行", "completed": "已完成记录",
                    "failed": "失败记录", "cancelled": "已取消记录", "deferred": "等待资源",
                }.get(raw_status, "需核查") if consistent else "需核查"
                entry = {
                    "selectionKey": task_key,
                    "skill": safe_skill,
                    "origin": str(row["origin"]) if str(row["origin"]) in {"user", "assistant_background"} else "unknown",
                    "status": status_label,
                    "createdAtUtc": self._safe_history_timestamp(row["created_at_utc"]),
                    "verification": "verified" if consistent else "needs_review",
                    "eventCount": len(events), "auditCount": min(len(audits), MAX_TASK_AUDITS),
                    "auditTruncated": len(audits) > MAX_TASK_AUDITS,
                }
                entries.append(entry)
                details_by_key[task_key] = {
                    **entry,
                    "startedAtUtc": self._safe_history_timestamp(row["started_at_utc"]),
                    "endedAtUtc": self._safe_history_timestamp(row["ended_at_utc"]),
                    "events": event_rows, "permissionDecisions": audit_rows,
                }
            if int(self.store.connection.total_changes) != before:
                raise sqlite3.DatabaseError("read-only history query changed SQLite data")
            self._finish_read_snapshot(connection, snapshot_token, savepoint)
            snapshot_token = None
        except Exception as read_error:
            cleanup_status = (
                self._cleanup_owned_read_snapshot(snapshot_token, savepoint)
                if snapshot_token else ""
            )
            unavailable = self._snapshot_connection_unavailable()
            ownership_status = (
                "共享连接已有调用方事务；快照未启动，也没有回滚该外部事务。"
                if "已有调用方事务" in str(read_error) else ""
            )
            self._task_history = ()
            self._task_history_details = {}
            self._selected_task = {}
            self._task_history_approval_summary = {}
            self._standalone_permission_audits = ()
            self._standalone_permission_audit_cursor = None
            self._standalone_permission_audit_has_more = False
            self._standalone_permission_audit_status = (
                "独立权限审计读取失败或结构未知"
                f"（{type(read_error).__name__}）；没有显示为空记录。"
                + (f" {unavailable}" if unavailable else f" {cleanup_status}" if cleanup_status
                   else f" {ownership_status}" if ownership_status else "")
            )
            self.task_history_status = (
                "任务历史读取失败或结构未知"
                f"（{type(read_error).__name__}）；没有将未知显示为空记录。"
                + (f" {unavailable}" if unavailable else f" {cleanup_status}" if cleanup_status
                   else f" {ownership_status}" if ownership_status else "")
            )
            return False
        previous_key = str(self._selected_task.get("selectionKey", ""))
        self._task_history = tuple(entries)
        self._task_history_details = details_by_key
        self._task_history_approval_summary = approval_summary
        self._standalone_permission_audits = standalone_permission_audits
        self._standalone_permission_audit_cursor = standalone_cursor
        self._standalone_permission_audit_has_more = standalone_has_more
        self._selected_task = dict(details_by_key.get(previous_key, {}))
        unknown_standalone = any(
            row["verification"] != "verified" for row in standalone_permission_audits
        )
        if not standalone_permission_audits:
            self._standalone_permission_audit_status = "已只读核验；没有独立权限审计记录。"
        elif standalone_has_more:
            self._standalone_permission_audit_status = (
                f"已只读读取最近 {len(standalone_permission_audits)} 条独立权限记录；"
                "仍有更早记录可继续读取。"
            )
        elif unknown_standalone:
            self._standalone_permission_audit_status = (
                f"已只读读取 {len(standalone_permission_audits)} 条独立权限记录；"
                "其中有记录需核查，未展示原始原因或目标内容。"
            )
        else:
            self._standalone_permission_audit_status = (
                f"已只读读取 {len(standalone_permission_audits)} 条独立权限记录。"
            )
        self.task_history_status = (
            f"已只读回读最近 {len(entries)} 条 V1 任务记录；事件与权限审计摘要已脱敏。"
            if len(rows) == MAX_TASK_HISTORY else
            f"已只读回读 {len(entries)} 条 V1 任务记录；事件与权限审计摘要已脱敏。"
        )
        return True

    def load_more_standalone_permission_audits(self) -> bool:
        """Read the next bounded page of task-independent permission facts."""
        self._assert_owner()
        self._check_scope()
        unavailable = self._snapshot_connection_unavailable()
        if unavailable:
            self._standalone_permission_audit_status = (
                f"{unavailable} 当前列表是上次成功读取的记录；没有读取新一页。"
            )
            return False
        if not self._standalone_permission_audit_has_more:
            return False
        connection = self.store.connection
        savepoint = "standalone_permission_audit_read_page"
        previous_cursor = self._standalone_permission_audit_cursor
        snapshot_token: str | None = None
        try:
            before = int(connection.total_changes)
            snapshot_token = self._begin_read_snapshot(connection, savepoint)
            registered_skill_ids = {
                str(item[0]) for item in connection.execute("SELECT skill_id FROM skills").fetchall()
            }
            page, cursor, has_more = self._read_standalone_permission_audit_page(
                connection, previous_cursor, registered_skill_ids,
            )
            if int(connection.total_changes) != before:
                raise sqlite3.DatabaseError("permission audit read page changed SQLite data")
            self._finish_read_snapshot(connection, snapshot_token, savepoint)
            snapshot_token = None
        except Exception as read_error:
            cleanup_status = (
                self._cleanup_owned_read_snapshot(snapshot_token, savepoint)
                if snapshot_token else ""
            )
            unavailable = self._snapshot_connection_unavailable()
            ownership_status = (
                "共享连接已有调用方事务；快照未启动，也没有回滚该外部事务。"
                if "已有调用方事务" in str(read_error) else ""
            )
            self._standalone_permission_audit_status = (
                "更早的独立权限记录本次读取失败"
                f"（{type(read_error).__name__}）；当前显示仍是上次成功读取的记录，结果不完整。"
                + (f" {unavailable}" if unavailable else f" {cleanup_status}" if cleanup_status
                   else f" {ownership_status}" if ownership_status else "")
            )
            return False
        existing = {row["recordKey"] for row in self._standalone_permission_audits}
        appended = tuple(row for row in page if row["recordKey"] not in existing)
        self._standalone_permission_audits += appended
        self._standalone_permission_audit_cursor = cursor
        self._standalone_permission_audit_has_more = has_more
        unknown = any(
            row["verification"] != "verified" for row in self._standalone_permission_audits
        )
        if has_more:
            self._standalone_permission_audit_status = (
                f"已只读读取 {len(self._standalone_permission_audits)} 条独立权限记录；"
                "仍有更早记录可继续读取。"
            )
        elif unknown:
            self._standalone_permission_audit_status = (
                f"已只读读取 {len(self._standalone_permission_audits)} 条独立权限记录；"
                "其中有记录需核查，未展示原始原因或目标内容。"
            )
        else:
            self._standalone_permission_audit_status = (
                f"已只读读取 {len(self._standalone_permission_audits)} 条独立权限记录。"
            )
        return True

    def select_task_history_item(self, selection_key: str) -> bool:
        self._assert_owner()
        self._check_scope()
        item = self._task_history_details.get(str(selection_key))
        if item is None:
            self._selected_task = {}
            self.task_history_status = "任务记录已变化或已离开当前列表；请刷新后重新选择。"
            return False
        self._selected_task = dict(item)
        return True

    @property
    def coordination_jobs(self) -> tuple[dict[str, Any], ...]:
        self._assert_owner()
        return self._coordination_rows

    @property
    def coordination_alerts(self) -> tuple[dict[str, Any], ...]:
        self._assert_owner()
        return self._coordination_alerts

    @staticmethod
    def _coordination_state_label(value: Any) -> str:
        return {
            "queued": "排队中", "deferred": "已暂缓", "waiting_authorization": "等待授权",
            "waiting_approval": "等待审批", "claimed": "已领取", "running": "执行中",
            "completed": "已完成", "failed": "失败", "cancelled": "已取消",
            "expired": "已过期", "unknown": "需核查",
        }.get(str(value), "需核查")

    def refresh_coordination(self) -> bool:
        """Read V1's real priority queue, limits and device alerts without exposing raw IDs."""
        self._assert_owner()
        self._check_scope()
        unavailable = self._snapshot_connection_unavailable()
        if unavailable:
            self._coordination_rows = ()
            self._coordination_alerts = ()
            self._coordination_job_ids = {}
            self._coordination_alert_ids = {}
            self.coordination_status = unavailable
            return False
        connection = self.store.connection
        savepoint = "coordination_read_snapshot"
        snapshot_token: str | None = None
        try:
            snapshot_token = self._begin_read_snapshot(connection, savepoint)
            before = int(connection.total_changes)
            service = CoordinationService(self.store, sample_interval_seconds=self.sample_interval_seconds)
            settings = connection.execute(
                "SELECT enabled, max_active, max_background, queue_capacity FROM coordination_settings WHERE singleton_id = 1"
            ).fetchone()
            if settings is None:
                raise sqlite3.DatabaseError("coordination settings missing")
            jobs = service.list_jobs(100)
            alerts = service.list_alerts(50)
            job_ids: dict[str, int] = {}
            job_rows: list[dict[str, Any]] = []
            job_types = {
                "health.diagnostic_summary": "本地诊断摘要",
                "workflow.run": "工作流任务", "workflow_step": "工作流步骤",
                "automation.run": "自动化任务", "automation_action": "自动化动作",
                "task.execution": "本地任务",
            }
            reason_labels = {
                "higher_priority_waiting": "等待更高优先级任务",
                "active_limit_reached": "达到并发上限",
                "wait_capacity": "达到并发上限",
                "queue_capacity_reached": "等待队列达到容量",
                "deferred_resource": "严重设备异常，任务已暂缓",
                "device_unknown": "设备证据未知",
                "device_state_not_ready": "设备状态暂不满足准入",
                "worker_lock_busy": "执行锁正被占用",
                "authorization_required": "等待授权核验",
                "approval_required": "等待人工审批",
                "user_cancelled_before_start": "用户在开始前取消",
                "task_expired": "已超过有效等待期限",
            }
            for row in jobs:
                raw_id = int(row["queue_id"])
                key = hmac.new(self._task_history_salt, f"queue:{raw_id}".encode(), hashlib.sha256).hexdigest()[:24]
                job_ids[key] = raw_id
                priority = int(row.get("priority", -1))
                source = str(row.get("source_kind", ""))
                reason = str(row.get("latest_decision", ""))
                wait = str(row.get("wait_reason", ""))
                job_rows.append({
                    "selectionKey": key,
                    "priority": priority if priority in {0, 1, 2} else -1,
                    "priorityLabel": {0: "P0 · 用户请求", 1: "P1 · 自动化/工作流", 2: "P2 · 后台任务"}.get(priority, "优先级未知"),
                    "sourceLabel": {"task": "用户任务", "automation": "自动化", "workflow": "工作流",
                                    "maintenance": "维护任务", "assistant_background": "后台任务"}.get(source, "本地来源"),
                    "jobLabel": job_types.get(str(row.get("job_type", "")), "本地协调任务"),
                    "state": str(row.get("state", "unknown")) if str(row.get("state", "")) in {
                        "queued", "deferred", "waiting_authorization", "waiting_approval", "claimed",
                        "running", "completed", "failed", "cancelled", "expired", "unknown",
                    } else "unknown",
                    "stateLabel": self._coordination_state_label(row.get("state")),
                    "waitReason": reason_labels.get(reason, reason_labels.get(wait, "资源状态需回到来源核验"))
                        if reason or wait else "",
                    "longWait": bool(row.get("long_wait_reason")),
                })
            alert_ids: dict[str, int] = {}
            alert_rows: list[dict[str, Any]] = []
            for row in alerts:
                raw_id = int(row["alert_id"])
                key = hmac.new(self._task_history_salt, f"alert:{raw_id}".encode(), hashlib.sha256).hexdigest()[:24]
                alert_ids[key] = raw_id
                state = str(row.get("state", "unknown"))
                alert_rows.append({
                    "selectionKey": key,
                    "title": {"device_health": "设备候选异常", "device_power": "供电状态变化"}.get(
                        str(row.get("category", "")), "本地设备提醒"),
                    "state": state if state in {"new", "ongoing", "acknowledged", "silenced", "resolved", "unknown"} else "unknown",
                    "stateLabel": {"new": "新提醒", "ongoing": "持续中", "acknowledged": "已确认",
                                   "silenced": "已静默", "resolved": "已解除", "unknown": "状态未知"}.get(state, "状态未知"),
                    "evidenceState": "可核验" if row.get("evidence_state") == "valid" else "证据未知",
                    "occurrenceCount": max(1, int(row.get("occurrence_count", 1))),
                })
            if int(connection.total_changes) != before:
                raise sqlite3.DatabaseError("coordination read changed SQLite data")
            self._finish_read_snapshot(connection, snapshot_token, savepoint)
            snapshot_token = None
            self._coordination_job_ids = job_ids
            self._coordination_alert_ids = alert_ids
            self._coordination_rows = tuple(job_rows)
            self._coordination_alerts = tuple(alert_rows)
            queued = sum(row["state"] in {"queued", "deferred", "waiting_authorization", "waiting_approval"} for row in job_rows)
            active = sum(row["state"] in {"claimed", "running"} for row in job_rows)
            self.coordination_status = (
                f"V1 协调队列已只读核验：P0 {sum(x['priority'] == 0 for x in job_rows)}、"
                f"P1 {sum(x['priority'] == 1 for x in job_rows)}、P2 {sum(x['priority'] == 2 for x in job_rows)}；"
                f"排队 {queued}/{int(settings['queue_capacity'])}，活动 {active}/{int(settings['max_active'])}。"
                f"协调器{'已启用' if bool(settings['enabled']) else '已停用'}；没有领取或执行任务。"
            )
            return True
        except (sqlite3.Error, OSError, ValueError, TypeError, KeyError, RuntimeError) as read_error:
            cleanup_status = (
                self._cleanup_owned_read_snapshot(snapshot_token, savepoint)
                if snapshot_token else ""
            )
            unavailable = self._snapshot_connection_unavailable()
            ownership_status = (
                "共享连接已有调用方事务；快照未启动，也没有回滚该外部事务。"
                if "已有调用方事务" in str(read_error) else ""
            )
            self._coordination_rows = ()
            self._coordination_alerts = ()
            self._coordination_job_ids = {}
            self._coordination_alert_ids = {}
            self.coordination_status = (
                "V1 协调状态读取失败或结构未知；没有显示为空队列。"
                + (f" {unavailable}" if unavailable else f" {cleanup_status}" if cleanup_status
                   else f" {ownership_status}" if ownership_status else "")
            )
            return False

    def acknowledge_coordination_alert(self, selection_key: str) -> bool:
        self._assert_owner()
        self._check_scope()
        alert_id = self._coordination_alert_ids.get(str(selection_key))
        if alert_id is None:
            return False
        CoordinationService(self.store, sample_interval_seconds=self.sample_interval_seconds).acknowledge_alert(alert_id)
        return self.refresh_coordination()

    def silence_coordination_alert(self, selection_key: str, seconds: int = 3600) -> bool:
        self._assert_owner()
        self._check_scope()
        alert_id = self._coordination_alert_ids.get(str(selection_key))
        if alert_id is None:
            return False
        CoordinationService(self.store, sample_interval_seconds=self.sample_interval_seconds).silence_alert(alert_id, seconds)
        return self.refresh_coordination()

    def _empty_snapshot(self, status: str) -> dict[str, Any]:
        return {
            "readable": False, "status": status, "recommendations": [], "candidates": [],
            "homeCandidates": [], "history": [], "paused": False, "doNotDisturb": False,
            "workflowAttention": False, "automationAttention": False, "truncatedCount": 0,
            "evidenceExpired": False, "activeCardCount": 0,
        }

    @staticmethod
    def _empty_insights() -> dict[str, Any]:
        return {
            "brief": {"state": "unknown", "items": [],
                      "notices": ["尚未读取本地摘要；未生成诊断结论。"],
                      "unavailableReason": ""},
            "device": {"state": "unknown", "summary": "尚未读取设备解释。",
                       "evidence": [], "limitations": [], "nextSteps": []},
        }

    def insights(self) -> dict[str, Any]:
        self._assert_owner()
        self._check_scope()
        brief = self.insight_service.today_brief()
        device = self.insight_service.explain_device()
        return {
            "brief": {
                "state": str(brief.state),
                "items": [{
                    "itemId": str(item.item_id), "category": str(item.category)[:40],
                    "title": str(item.title)[:100], "summary": str(item.summary)[:320],
                    "timestampUtc": str(item.timestamp_utc or "")[:48],
                    "sourceId": str(item.source_id or "")[:64], "entryPoint": str(item.entry_point)[:40],
                } for item in brief.items[:5]],
                "notices": [str(item)[:240] for item in brief.notices[:12]],
                "unavailableReason": str(brief.unavailable_reason)[:240],
            },
            "device": {
                "state": str(device.state), "summary": str(device.current_summary)[:320],
                "sampleTimeUtc": str(device.current_sample_time_utc or "")[:48],
                "sampleAgeSeconds": device.sample_age_seconds,
                "eventStatus": str(device.event_status or ""),
                "eventSummary": str(device.event_summary)[:320],
                "evidence": [str(item)[:240] for item in device.evidence_lines[:12]],
                "limitations": [str(item)[:240] for item in device.limitations[:12]],
                "nextSteps": [str(item)[:240] for item in device.next_steps[:12]],
                "unavailableReason": str(device.unavailable_reason)[:240],
            },
        }

    def resolve_brief_route(self, item_id: str) -> dict[str, Any]:
        """Re-read one brief item and return only its fixed, read-only module route."""
        self._assert_owner()
        self._check_scope()
        if type(item_id) is not str or not item_id or len(item_id) > 64:
            return {"allowed": False, "reason": "简报入口身份无效；没有导航。"}
        try:
            brief = self.insight_service.today_brief()
        except Exception:
            return {"allowed": False, "reason": "今日简报无法重新核验；没有导航。"}
        item = next((row for row in brief.items if str(row.item_id) == item_id), None)
        if item is None:
            return {"allowed": False, "reason": "简报项目已变化或过期；请刷新后重新选择。"}
        destinations = {
            "health_records": ("device", "health"),
            "device_trends": ("device", "trends"),
            "coordination": ("coordination", "queue"),
            "workflows": ("workflow-center", "workflows"),
        }
        destination = destinations.get(str(item.entry_point))
        if destination is None:
            return {"allowed": False, "reason": "该简报项目没有已核验的模块入口；没有导航或执行。"}
        return {
            "allowed": True, "route": destination[0], "section": destination[1],
            "label": str(item.title)[:100],
            "reason": "已从 V1 本地简报重新读取对应来源；这里只打开查看页面，不授权或执行。",
        }

    def explain_device(self) -> dict[str, Any]:
        """Return V1's bounded read-only device explanation without normalization loss."""
        self._assert_owner()
        self._check_scope()
        item = self.insight_service.explain_device()
        return {
            "state": str(item.state),
            "summary": str(item.current_summary)[:320],
            "sampleId": item.current_sample_id,
            "sampleTimeUtc": str(item.current_sample_time_utc or "")[:48],
            "sampleAgeSeconds": item.sample_age_seconds,
            "eventId": item.event_id,
            "eventStatus": str(item.event_status or ""),
            "eventStartedAtUtc": str(item.event_started_at_utc or "")[:48],
            "eventDetectedAtUtc": str(item.event_detected_at_utc or "")[:48],
            "eventEndedAtUtc": str(item.event_ended_at_utc or "")[:48],
            "eventSummary": str(item.event_summary)[:320],
            "evidence": [str(value)[:240] for value in item.evidence_lines[:12]],
            "limitations": [str(value)[:240] for value in item.limitations[:12]],
            "nextSteps": [str(value)[:240] for value in item.next_steps[:12]],
            "unavailableReason": str(item.unavailable_reason)[:240],
        }

    def set_global_controls(self, *, paused: bool | None = None,
                            do_not_disturb: bool | None = None) -> dict[str, bool]:
        self._assert_owner()
        self._check_scope()
        return self.advice.set_global(paused=paused, do_not_disturb=do_not_disturb)

    def set_subscription(self, source: str, enabled: bool) -> dict[str, bool]:
        self._assert_owner()
        self._check_scope()
        result = self.coordination.set_subscription(source, enabled)
        return {"workflow_attention": bool(result.workflow_attention),
                "automation_attention": bool(result.automation_attention)}

    def set_disposition(self, signature: str, disposition: str, minutes: int = 60) -> dict[str, Any]:
        self._assert_owner()
        self._check_scope()
        if disposition not in {"active", "ignored", "snoozed", "resolved"}:
            raise ValueError("提醒处理状态无效")
        candidate = self.coordination.candidate_for(signature)
        if candidate is None:
            raise ValueError("提醒已变化；请刷新后重新选择")
        if candidate.source_kind == "scenario" and disposition == "resolved":
            raise ValueError("情境建议可忽略或稍后提醒；底层状态须由原业务页面确认")
        self.coordination.set_disposition(signature, disposition, minutes=minutes)
        # Source-level dispositions (notably scenario ignore/snooze) are
        # persisted by their V1 owner. Re-read that owner before returning so
        # the page cannot keep showing an already-dismissed candidate.
        snapshot = self.refresh()
        return {
            "status": str(snapshot.get("status", "")),
            "history": list(snapshot.get("history", ())[:MAX_HISTORY]),
        }

    def resolve_attention_route(self, signature: str) -> dict[str, Any]:
        self._assert_owner()
        self._check_scope()
        resolved = self.coordination.resolve_route(signature)
        if not resolved.allowed:
            return {"allowed": False, "reason": str(resolved.reason)[:240]}
        route = {"workflow_center": "workflow-center", "automation_center": "automation",
                 "scenario_center": "coordination"}.get(resolved.route or "")
        if route is None:
            return {"allowed": False, "reason": "原业务入口无法映射；没有执行或改变状态。"}
        return {"allowed": True, "route": route,
                "targetId": str(resolved.target_id or "")[:128],
                "runId": str(resolved.run_id or "")[:128],
                "section": "scenarios" if resolved.route == "scenario_center" else "",
                "reason": str(resolved.reason)[:240]}

    def resolve_scenario_route(self, scenario_id: str, item_order: int) -> dict[str, Any]:
        self._assert_owner()
        self._check_scope()
        if type(item_order) is not int or not 0 <= item_order < 16:
            return {"allowed": False, "reason": "入口选择无效；没有导航。"}
        recommendation = self._last_recommendations.get(scenario_id)
        if recommendation is None:
            return {"allowed": False, "reason": "建议快照已过期；请重新刷新后选择。"}
        result = self.scenarios.revalidate_route(recommendation, item_order)
        if not result.allowed:
            return {"allowed": False, "reason": str(result.reason)[:240]}
        if result.target_type == "feature":
            route = _FEATURE_ROUTES.get(str(result.target_id))
        elif result.target_type == "workspace":
            route = "workspace"
        elif result.target_type == "workflow":
            route = "workflow-center"
        else:
            route = None
        if route is None:
            return {"allowed": False, "reason": "目标没有已核验的本地页面入口；没有执行或改变状态。"}
        return {"allowed": True, "route": route,
                "targetId": str(result.target_id or "")[:128], "targetType": str(result.target_type or ""),
                "reason": str(result.reason)[:240]}

    def snapshot_for_route(self, signature: str) -> dict[str, Any]:
        result = self.resolve_attention_route(signature)
        if result.get("allowed"):
            result["signature"] = signature
        return result

    def close(self) -> bool:
        if self._closed:
            return True
        self._closed = True
        self._last_recommendations.clear()
        self._task_history = ()
        self._task_history_details.clear()
        self._selected_task = {}
        self._last_snapshot = self._empty_snapshot("当前情境服务已关闭。")
        self._last_insights = self._empty_insights()
        return True
