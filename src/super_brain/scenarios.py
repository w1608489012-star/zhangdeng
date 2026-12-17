"""Bounded scenario cards and deterministic, read-only local recommendations."""

from __future__ import annotations

import json
import math
import sqlite3
import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

from .diagnostics import DiagnosticCancelled, DiagnosticsService
from .navigation import NAVIGATION_FEATURES
from .resource_policy import DeviceHealthSnapshot, DeviceStatusProvider
from .storage import MAX_SCENARIO_CARDS, MAX_SCENARIO_ITEMS, LocalStore

MAX_RECOMMENDATIONS = 12
MAX_NAME_CHARS = 48
MAX_DESCRIPTION_CHARS = 240
MAX_QUEUE_ROWS = 1000
_CONDITION_VALUES = {
    "power_state": {"plugged_in", "unplugged"},
    "device_state": {"normal", "severe"},
    "queue_congested": {False, True},
    "targets_configured": {False, True},
}


@dataclass(frozen=True)
class ScenarioTargetOption:
    target_type: str
    target_id: str
    label: str
    available: bool


@dataclass(frozen=True)
class ScenarioItemRecommendation:
    item_order: int
    target_type: str
    target_id: str
    label: str
    state: str
    reason: str
    target_version: int | None
    module_id: str | None
    permission_state: str


@dataclass(frozen=True)
class ScenarioEvidence:
    captured_at_utc: str
    sample_time_utc: str | None
    sample_age_seconds: float | None
    power_state: str
    device_state: str
    device_reason: str
    queue_congested: bool | None
    queue_waiting: int | None
    queue_capacity: int | None

    def signature(self) -> tuple[object, ...]:
        # Timestamps are shown to the user, but refreshed samples with the same
        # values do not invalidate a choice. State, queue count, and item status do.
        return (
            self.power_state, self.device_state, self.queue_congested,
            self.queue_waiting, self.queue_capacity,
        )


@dataclass(frozen=True)
class ScenarioRecommendation:
    scenario_id: str
    name: str
    description: str
    version: int
    enabled: bool
    state: str
    reasons: tuple[str, ...]
    evidence: ScenarioEvidence
    items: tuple[ScenarioItemRecommendation, ...]
    conditions: Mapping[str, object]
    _signature: tuple[object, ...]
    proactive_enabled: bool = False


@dataclass(frozen=True)
class ScenarioRouteCheck:
    allowed: bool
    reason: str
    target_type: str | None = None
    target_id: str | None = None


class ScenarioService:
    """Manage user cards and build a bounded view over existing local services."""

    def __init__(
        self,
        store: LocalStore,
        data_dir: Path,
        sample_interval_seconds: int = 10,
        *,
        now=None,
    ) -> None:
        self.store = store
        self.database_path = Path(store.database_path)
        self.data_dir = Path(data_dir)
        self.max_sample_age_seconds = max(15, int(sample_interval_seconds) * 3)
        self.now = now or (lambda: datetime.now(timezone.utc))
        self._advice_state_revision = 0
        self._advice_state_revision_lock = threading.Lock()
        self._features = {item.feature_id: item for item in NAVIGATION_FEATURES}
        self.target_catalog_notice = ""

    @property
    def advice_state_revision(self) -> tuple[int, int]:
        with self._advice_state_revision_lock:
            local_revision = self._advice_state_revision
        return local_revision, self.store.scenario_target_revision

    def invalidate_advice_state(self) -> None:
        """Invalidate async advice snapshots after local card/control changes."""
        with self._advice_state_revision_lock:
            self._advice_state_revision += 1

    def list_cards(self) -> list[dict[str, Any]]:
        return self.store.scenario_cards()

    def available_targets(self) -> tuple[ScenarioTargetOption, ...]:
        options: list[ScenarioTargetOption] = [
            ScenarioTargetOption("feature", feature.feature_id, feature.title, True)
            for feature in NAVIGATION_FEATURES
        ]
        workspaces = self.store.workspaces(limit=513)
        workflow_rows = self.store.connection.execute(
            """SELECT workflow_id, name, version, enabled, authorized_version
                 FROM workflows WHERE deleted_at_utc IS NULL
                 ORDER BY name COLLATE NOCASE, workflow_id LIMIT 513""",
        ).fetchall()
        truncated: list[str] = []
        if len(workspaces) > 512:
            truncated.append("工作空间超过 512 项")
        if len(workflow_rows) > 512:
            truncated.append("工作流超过 512 项")
        self.target_catalog_notice = (
            "目标选择器有界显示：" + "；".join(truncated) + "；请在原模块中筛选目标。"
            if truncated else ""
        )
        for row in workspaces[:512]:
            options.append(ScenarioTargetOption(
                "workspace", str(row["workspace_id"]),
                f"工作空间｜{str(row['name'])[:48]}", bool(row["enabled"]),
            ))
        for row in workflow_rows[:512]:
            active = bool(row["enabled"]) and row["authorized_version"] == row["version"]
            options.append(ScenarioTargetOption(
                "workflow", str(row["workflow_id"]),
                f"工作流｜{str(row['name'])[:40]}｜v{int(row['version'])}", active,
            ))
        # Each dynamic target category is independently bounded; the fixed
        # feature catalog can never be displaced by registered targets.
        return tuple(options)

    def create_card(
        self, name: str, description: str,
        items: list[tuple[str, str]], conditions: Mapping[str, object] | None = None,
    ) -> str:
        clean_name, clean_description = _validate_text(name, description)
        normalized_items = self._validate_items(items)
        normalized_conditions = _normalize_conditions({} if conditions is None else conditions)
        scenario_id = uuid.uuid4().hex
        self.store.create_scenario_card(
            scenario_id, clean_name, clean_description,
            _compact_json(normalized_conditions), normalized_items,
        )
        self.invalidate_advice_state()
        return scenario_id

    def update_card(
        self, scenario_id: str, expected_version: int, name: str, description: str,
        items: list[tuple[str, str]], conditions: Mapping[str, object] | None = None,
    ) -> int:
        clean_name, clean_description = _validate_text(name, description)
        normalized_items = self._validate_items(items)
        normalized_conditions = _normalize_conditions({} if conditions is None else conditions)
        version = self.store.update_scenario_card(
            scenario_id, expected_version, clean_name, clean_description,
            _compact_json(normalized_conditions), normalized_items,
        )
        self.invalidate_advice_state()
        return version

    def set_enabled(self, scenario_id: str, expected_version: int, enabled: bool) -> int:
        version = self.store.set_scenario_card_enabled(scenario_id, expected_version, enabled)
        self.invalidate_advice_state()
        return version

    def delete_card(self, scenario_id: str, expected_version: int, *, user_confirmed: bool) -> None:
        self.store.delete_scenario_card(
            scenario_id, expected_version, user_confirmed=user_confirmed,
        )
        self.invalidate_advice_state()

    def recommendations(
        self, cancel_event: threading.Event | None = None,
    ) -> tuple[ScenarioRecommendation, ...]:
        cancel = cancel_event or threading.Event()
        _raise_if_cancelled(cancel)
        diagnostic = DiagnosticsService(self.database_path, self.data_dir).run(cancel)
        _raise_if_cancelled(cancel)
        connection = self._open_read_only()
        try:
            connection.execute("BEGIN")
            evidence, device = self._read_evidence(connection)
            cards = connection.execute(
                "SELECT * FROM scenario_cards ORDER BY sort_order, scenario_id LIMIT ?",
                (MAX_SCENARIO_CARDS,),
            ).fetchall()
            skills = {item.skill_id: item for item in diagnostic.skills}
            modules = {item.module_id: item for item in diagnostic.modules}
            recommendations: list[ScenarioRecommendation] = []
            for card in cards[:MAX_RECOMMENDATIONS]:
                _raise_if_cancelled(cancel)
                items = connection.execute(
                    """SELECT item_order, target_type, target_id FROM scenario_card_items
                       WHERE scenario_id = ? ORDER BY item_order LIMIT ?""",
                    (card["scenario_id"], MAX_SCENARIO_ITEMS),
                ).fetchall()
                item_results = tuple(
                    self._resolve_item(connection, row, modules, skills)
                    for row in items
                )
                try:
                    raw_conditions = json.loads(str(card["conditions_json"]))
                    conditions = _normalize_conditions(raw_conditions)
                except (ValueError, TypeError, json.JSONDecodeError):
                    conditions = {}
                    card_state = "unknown"
                    condition_reasons = ["场景条件数据损坏，无法评估"]
                else:
                    card_state, condition_reasons = self._evaluate_conditions(
                        conditions, evidence, item_results,
                    )
                reasons = condition_reasons
                if not bool(card["enabled"]):
                    card_state = "disabled"
                    reasons = ["场景卡已停用"]
                elif any(item.state == "unavailable" for item in item_results):
                    card_state = "unavailable"
                    reasons = [*reasons, "至少一个引用目标当前不可用"]
                elif any(item.state == "unknown" for item in item_results):
                    if card_state not in {"not_matched", "unavailable"}:
                        card_state = "unknown"
                    reasons = [*reasons, "至少一个引用目标状态未知"]
                elif any(item.state == "attention" for item in item_results):
                    if card_state == "recommended":
                        card_state = "caution"
                    reasons = [*reasons, "至少一个引用入口需要检查技能或权限状态"]
                if (
                    device.state == "severe"
                    and any(item.target_type in {"workspace", "workflow"} for item in item_results)
                ):
                    if card_state == "recommended":
                        card_state = "caution"
                    reasons.append(
                        "已确认严重设备异常；此卡只提供导航，不会启动任务，建议先查看诊断或稍后再评估。"
                    )
                if not reasons:
                    reasons = ["当前只读状态符合此场景卡的条件"]
                signature = _recommendation_signature(
                    evidence, item_results, conditions=conditions, state=card_state,
                )
                recommendations.append(ScenarioRecommendation(
                    scenario_id=str(card["scenario_id"]), name=str(card["name"]),
                    description=str(card["description"]), version=int(card["version"]),
                    enabled=bool(card["enabled"]), state=card_state,
                    reasons=tuple(dict.fromkeys(reasons)), evidence=evidence,
                    items=item_results, conditions=conditions, _signature=signature,
                    proactive_enabled=bool(card["proactive_enabled"]),
                ))
            connection.commit()
            return tuple(recommendations)
        except BaseException:
            connection.rollback()
            raise
        finally:
            connection.close()

    def revalidate_route(
        self,
        recommendation: ScenarioRecommendation,
        item_order: int,
        cancel_event: threading.Event | None = None,
    ) -> ScenarioRouteCheck:
        """Re-read the card and evidence before opening its original module."""
        current_cards = self.recommendations(cancel_event)
        current = next((item for item in current_cards
                        if item.scenario_id == recommendation.scenario_id), None)
        if current is None or not current.enabled or current.version != recommendation.version:
            return ScenarioRouteCheck(False, "场景卡已删除、停用或改版；请刷新后重选。")
        if current._signature != recommendation._signature:
            return ScenarioRouteCheck(False, "场景条件、评价结果、设备、队列或目标状态已变化；旧建议已失效，请刷新后重选。")
        if current.state == "unknown":
            return ScenarioRouteCheck(False, "场景条件或当前证据未知、损坏或无法有效评估；请修复或刷新后再导航。")
        item = next((item for item in current.items if item.item_order == item_order), None)
        if item is None:
            return ScenarioRouteCheck(False, "场景卡入口顺序已变化；请刷新后重选。")
        if item.state == "unknown":
            return ScenarioRouteCheck(False, "目标状态未知；请刷新或查看原模块。")
        if item.state == "unavailable":
            return ScenarioRouteCheck(False, item.reason or "目标当前不可用；请查看原模块。")
        if item.target_type == "feature":
            return ScenarioRouteCheck(True, "已复核功能入口；业务操作仍由原服务检查。",
                                      "feature", item.target_id)
        if item.target_type == "workspace":
            return ScenarioRouteCheck(True, "已复核工作空间目标；打开原界面后仍须查看启动计划并逐项授权。",
                                      "workspace", item.target_id)
        if item.target_type == "workflow":
            return ScenarioRouteCheck(True, "已复核工作流目标；运行仍须经过原版本、审批和技能权限检查。",
                                      "workflow", item.target_id)
        return ScenarioRouteCheck(False, "场景入口类型未获允许。")

    def _validate_items(self, items: list[tuple[str, str]]) -> list[tuple[str, str]]:
        if not isinstance(items, list) or not 1 <= len(items) <= MAX_SCENARIO_ITEMS:
            raise ValueError(f"场景卡必须包含 1 至 {MAX_SCENARIO_ITEMS} 个入口")
        seen: set[tuple[str, str]] = set()
        result: list[tuple[str, str]] = []
        for item in items:
            if not isinstance(item, tuple) or len(item) != 2:
                raise ValueError("场景入口必须使用类型与稳定 ID 的二元组")
            kind, target = item
            if not isinstance(kind, str) or not isinstance(target, str):
                raise ValueError("场景入口类型和 ID 必须为文本")
            self._validate_reference(kind, target)
            key = (kind, target)
            if key in seen:
                raise ValueError("场景卡不能重复引用同一入口")
            seen.add(key)
            result.append(key)
        return result

    def _validate_reference(self, kind: str, target: str) -> None:
        if kind == "feature":
            if target not in self._features:
                raise ValueError("功能入口不属于当前审核的内置功能清单")
            return
        if kind == "workspace":
            if self.store.workspace(target) is None:
                raise ValueError("场景卡只能引用已经登记的工作空间 ID")
            return
        if kind == "workflow":
            row = self.store.connection.execute(
                "SELECT 1 FROM workflows WHERE workflow_id = ? AND deleted_at_utc IS NULL",
                (target,),
            ).fetchone()
            if row is None:
                raise ValueError("场景卡只能引用现存的工作流 ID")
            return
        raise ValueError("场景卡只允许工作空间、内置功能或工作流引用")

    def _open_read_only(self) -> sqlite3.Connection:
        uri = self.database_path.resolve().as_uri() + "?mode=ro"
        connection = sqlite3.connect(uri, uri=True, timeout=0.15)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA query_only = ON")
        connection.execute("PRAGMA busy_timeout = 150")
        return connection

    def _read_evidence(
        self, connection: sqlite3.Connection,
    ) -> tuple[ScenarioEvidence, DeviceHealthSnapshot]:
        now_value = self.now()
        if now_value.tzinfo is None:
            raise ValueError("场景状态检查时钟必须包含时区")
        now = now_value.astimezone(timezone.utc)
        captured = now.isoformat(timespec="seconds")
        try:
            sample = connection.execute(
                "SELECT collected_at_utc, power_state FROM samples "
                "ORDER BY collected_at_utc DESC, id DESC LIMIT 1",
            ).fetchone()
            sample_read_failed = False
        except sqlite3.Error:
            sample = None
            sample_read_failed = True
        sample_time: str | None = None
        sample_age: float | None = None
        power_state = "unknown"
        valid_sample_time = False
        if sample is not None:
            try:
                observed_value = datetime.fromisoformat(str(sample["collected_at_utc"]))
                if observed_value.tzinfo is None:
                    raise ValueError("sample timestamp has no timezone")
                observed = observed_value.astimezone(timezone.utc)
                sample_time = observed.isoformat(timespec="seconds")
                sample_age = (now - observed).total_seconds()
                valid_sample_time = 0 <= sample_age <= self.max_sample_age_seconds
                if (valid_sample_time and sample["power_state"] in {"plugged_in", "unplugged"}):
                    power_state = str(sample["power_state"])
            except (TypeError, ValueError, OverflowError):
                power_state = "unknown"
        try:
            device = DeviceStatusProvider.current_from_connection(
                connection, max_age_seconds=self.max_sample_age_seconds, now=now,
            )
        except sqlite3.Error:
            device = DeviceHealthSnapshot("unknown", None, None, "无法读取现有监测数据")
        if sample_read_failed or not valid_sample_time:
            device = DeviceHealthSnapshot(
                "unknown", device.observed_at_utc, device.age_seconds,
                "监测样本缺失、损坏或时间无效；设备状态未知",
                device.anomaly_event_id,
            )
        try:
            setting = connection.execute(
                "SELECT queue_capacity FROM coordination_settings WHERE singleton_id = 1",
            ).fetchone()
            if setting is None:
                raise sqlite3.DatabaseError("queue settings unavailable")
            capacity = int(setting["queue_capacity"])
            waiting = int(connection.execute(
                """SELECT COUNT(*) FROM (
                       SELECT 1 FROM coordination_jobs
                       WHERE state IN ('queued','deferred','waiting_authorization','waiting_approval')
                       LIMIT ?
                   )""",
                (MAX_QUEUE_ROWS,),
            ).fetchone()[0])
            threshold = max(4, math.ceil(capacity * 0.75))
            congested: bool | None = waiting >= threshold
        except (sqlite3.Error, TypeError, ValueError, OverflowError):
            capacity, waiting, congested = None, None, None
        evidence = ScenarioEvidence(
            captured_at_utc=captured, sample_time_utc=sample_time,
            sample_age_seconds=sample_age, power_state=power_state,
            device_state=device.state, device_reason=device.reason,
            queue_congested=congested, queue_waiting=waiting, queue_capacity=capacity,
        )
        return evidence, device

    def _resolve_item(
        self, connection: sqlite3.Connection, row: sqlite3.Row,
        modules: Mapping[str, Any], skills: Mapping[str, Any],
    ) -> ScenarioItemRecommendation:
        order = int(row["item_order"])
        kind, target_id = str(row["target_type"]), str(row["target_id"])
        if kind == "feature":
            feature = self._features.get(target_id)
            if feature is None:
                return _item(order, kind, target_id, "未知功能入口", "unavailable",
                             "此入口不在内置白名单中", None, None, "拒绝")
            module = modules.get(feature.module_id)
            if module is None:
                return _item(order, kind, target_id, feature.title, "unknown",
                             "模块状态未知；请刷新或查看自检", None, feature.module_id, "未知")
            state = "ready"
            reasons: list[str] = ["实际操作时由原模块复核目标与权限"]
            permission = str(module.permission_configured)
            if module.present is False or module.dependencies_available is False or module.platform_support == "unsupported":
                state = "unavailable"
                reasons.append("模块缺失、依赖不可用或当前平台不支持")
            elif module.present is None or module.dependencies_available is None or module.platform_support == "unknown":
                state = "unknown"
                reasons.append("模块 / 平台状态未知")
            disabled = [
                skill_id for skill_id in feature.skill_ids
                if skills.get(skill_id) is not None and skills[skill_id].enabled is False
            ]
            unknown_skills = [
                skill_id for skill_id in feature.skill_ids
                if skills.get(skill_id) is None or skills[skill_id].enabled is None
            ]
            if disabled:
                if state == "ready":
                    state = "attention"
                reasons.append("技能已停用：" + ", ".join(disabled))
            if unknown_skills:
                state = "unknown"
                reasons.append("技能状态未知：" + ", ".join(unknown_skills))
            if module.permission_configured == "not_configured":
                if state == "ready":
                    state = "attention"
                reasons.append("未配置全部目标授权；进入后仍可查看和配置")
            return _item(order, kind, target_id, feature.title, state,
                         "；".join(reasons), None, feature.module_id, permission)
        if kind == "workspace":
            workspace = connection.execute(
                "SELECT workspace_id, name, enabled, version FROM workspaces WHERE workspace_id = ?",
                (target_id,),
            ).fetchone()
            if workspace is None:
                return _item(order, kind, target_id, "工作空间目标已失效", "unavailable",
                             "工作空间已删除或无法读取", None, "workspaces", "不可用")
            label = f"工作空间｜{str(workspace['name'])[:48]}"
            version = int(workspace["version"])
            if not bool(workspace["enabled"]):
                return _item(order, kind, target_id, label, "unavailable",
                             "工作空间已停用", version, "workspaces", "需检查")
            if not _skill_enabled(skills, "workspace.launch"):
                return _item(order, kind, target_id, label, "unavailable",
                             "工作空间技能已停用或状态未知", version, "workspaces", "需检查")
            entries = connection.execute(
                "SELECT target_type, target_id FROM workspace_items WHERE workspace_id = ? ORDER BY item_index LIMIT 30",
                (target_id,),
            ).fetchall()
            if not entries:
                return _item(order, kind, target_id, label, "unavailable",
                             "工作空间没有有效入口", version, "workspaces", "需检查")
            valid, unknown = _workspace_targets_configured(connection, entries)
            if not valid:
                state = "unknown" if unknown else "unavailable"
                reason = "工作空间目标授权状态未知" if unknown else "工作空间中的应用 / 目录目标已失效、停用或授权撤销"
                return _item(order, kind, target_id, label, state, reason, version,
                             "workspaces", "需重新核验")
            return _item(order, kind, target_id, label, "ready",
                         "已登记目标当前可用；启动前仍会展示完整计划并逐项复核权限",
                         version, "workspaces", "执行时逐项复核")
        if kind == "workflow":
            workflow = connection.execute(
                """SELECT workflow_id, name, version, enabled, authorized_version
                     FROM workflows WHERE workflow_id = ? AND deleted_at_utc IS NULL""",
                (target_id,),
            ).fetchone()
            if workflow is None:
                return _item(order, kind, target_id, "工作流目标已失效", "unavailable",
                             "工作流已删除或无法读取", None, "workflows", "不可用")
            version = int(workflow["version"])
            label = f"工作流｜{str(workflow['name'])[:40]}｜v{version}"
            if not bool(workflow["enabled"]) or workflow["authorized_version"] != version:
                return _item(order, kind, target_id, label, "unavailable",
                             "工作流已停用或当前版本未授权", version, "workflows", "需重新确认版本")
            if not _skill_enabled(skills, "workflow.engine"):
                return _item(order, kind, target_id, label, "unavailable",
                             "工作流执行技能已停用或状态未知", version, "workflows", "需检查")
            return _item(order, kind, target_id, label, "ready",
                         "已启用的版本化工作流；打开后仍需按原流程复核版本和审批",
                         version, "workflows", "运行时复核")
        return _item(order, kind, target_id, "未知入口", "unavailable",
                     "场景入口类型未获允许", None, None, "拒绝")

    @staticmethod
    def _evaluate_conditions(
        conditions: Mapping[str, object], evidence: ScenarioEvidence,
        items: tuple[ScenarioItemRecommendation, ...],
    ) -> tuple[str, list[str]]:
        if not conditions:
            if evidence.sample_age_seconds is None or evidence.device_state == "unknown":
                state = "unknown"
                reasons = ["当前没有可验证的新鲜监测证据；状态未知，不按符合条件处理"]
            else:
                state = "recommended"
                reasons = ["未设置额外推荐条件"]
        else:
            checks: list[tuple[str, object, object]] = []
            values: dict[str, object] = {
                "power_state": evidence.power_state,
                "device_state": evidence.device_state,
                "queue_congested": evidence.queue_congested,
                "targets_configured": _targets_configured(items),
            }
            checks = [(key, expected, values.get(key)) for key, expected in conditions.items()]
            unknown = [(key, actual) for key, _, actual in checks if actual is None or actual == "unknown"]
            mismatch = [(key, expected, actual) for key, expected, actual in checks
                        if actual is not None and actual != "unknown" and actual != expected]
            reasons = []
            for key, _, actual in checks:
                observed_at = (
                    evidence.sample_time_utc
                    if key in {"power_state", "device_state"}
                    else evidence.captured_at_utc
                )
                reasons.append(
                    f"{_condition_label(key)}：{_condition_value(key, actual)}（读取于 {observed_at or '未知'}）"
                )
            if mismatch:
                state = "not_matched"
                reasons.append("当前状态与卡片条件不匹配")
            elif unknown:
                state = "unknown"
                reasons.append("相关数据缺失、过期或无法检查；未知不按正常处理")
            else:
                state = "recommended"
                reasons.append("只读条件全部匹配")
        if evidence.device_state == "unknown":
            reasons.append(f"设备状态未知：{evidence.device_reason}")
        if evidence.queue_congested is None:
            reasons.append("任务队列状态未知")
        elif evidence.queue_congested:
            reasons.append(f"任务队列拥堵：{evidence.queue_waiting}/{evidence.queue_capacity} 个等待项附近容量")
        return state, reasons


def _workspace_targets_configured(
    connection: sqlite3.Connection, entries: list[sqlite3.Row],
) -> tuple[bool, bool]:
    unknown = False
    for item in entries:
        try:
            target_id = int(item["target_id"])
        except (TypeError, ValueError, OverflowError):
            return False, True
        try:
            if item["target_type"] == "application":
                row = connection.execute(
                    """SELECT a.enabled, p.enabled AS grant_enabled
                         FROM application_targets a LEFT JOIN permission_grants p
                           ON p.target_id = a.id AND p.skill_id = 'app.launch'
                          AND p.permission = 'application.launch'
                        WHERE a.id = ?""",
                    (target_id,),
                ).fetchone()
            elif item["target_type"] == "directory":
                row = connection.execute(
                    """SELECT d.enabled, g.enabled AS grant_enabled
                         FROM file_directories d LEFT JOIN file_directory_grants g
                           ON g.directory_id = d.id AND g.skill_id = 'filesystem.open_directory'
                          AND g.permission = 'filesystem.open_directory'
                        WHERE d.id = ?""",
                    (target_id,),
                ).fetchone()
            else:
                return False, False
        except sqlite3.Error:
            return False, True
        if row is None:
            return False, False
        if row["grant_enabled"] is None:
            unknown = True
            continue
        if not bool(row["enabled"]) or not bool(row["grant_enabled"]):
            return False, False
    return not unknown, unknown


def _skill_enabled(skills: Mapping[str, Any], skill_id: str) -> bool:
    status = skills.get(skill_id)
    return status is not None and status.registered is True and status.enabled is True


def _item(
    order: int, kind: str, target_id: str, label: str, state: str,
    reason: str, version: int | None, module_id: str | None, permission: str,
) -> ScenarioItemRecommendation:
    return ScenarioItemRecommendation(order, kind, target_id, label, state, reason,
                                      version, module_id, permission)


def _recommendation_signature(
    evidence: ScenarioEvidence, items: tuple[ScenarioItemRecommendation, ...],
    *, conditions: Mapping[str, object], state: str,
) -> tuple[object, ...]:
    return (
        tuple(sorted(conditions.items())),
        state,
        evidence.signature(),
        tuple((item.item_order, item.target_type, item.target_id, item.state,
               item.target_version, item.permission_state, item.reason)
              for item in items),
    )


def _targets_configured(items: tuple[ScenarioItemRecommendation, ...]) -> bool | None:
    if any(item.state in {"unavailable", "attention"} for item in items):
        return False
    if any(item.state == "unknown" for item in items):
        return None
    return True


def _normalize_conditions(conditions: Mapping[str, object]) -> dict[str, object]:
    if not isinstance(conditions, Mapping):
        raise ValueError("场景条件必须是固定字段的对象")
    if len(conditions) > len(_CONDITION_VALUES):
        raise ValueError("场景条件数量超过上限")
    result: dict[str, object] = {}
    for key, value in conditions.items():
        if not isinstance(key, str) or key not in _CONDITION_VALUES:
            raise ValueError("场景包含未知条件字段")
        allowed = _CONDITION_VALUES[key]
        if key in {"power_state", "device_state"}:
            if not isinstance(value, str) or value not in allowed:
                raise ValueError(f"场景条件 {key} 的值无效")
        elif type(value) is not bool:
            raise ValueError(f"场景条件 {key} 必须为布尔值")
        result[key] = value
    return {key: result[key] for key in sorted(result)}


def _validate_text(name: str, description: str) -> tuple[str, str]:
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= MAX_NAME_CHARS:
        raise ValueError(f"场景卡名称不能为空且最多 {MAX_NAME_CHARS} 个字符")
    if not isinstance(description, str) or len(description.strip()) > MAX_DESCRIPTION_CHARS:
        raise ValueError(f"场景卡说明最多 {MAX_DESCRIPTION_CHARS} 个字符")
    for value in (name, description):
        if any(ord(char) < 32 and char not in "\t\n\r" for char in value):
            raise ValueError("场景卡文本包含不支持的控制字符")
    return name.strip(), description.strip()


def _compact_json(value: Mapping[str, object]) -> str:
    serialized = json.dumps(dict(value), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    if len(serialized.encode("utf-8")) > 512:
        raise ValueError("场景条件 JSON 超过容量上限")
    return serialized


def _condition_label(key: str) -> str:
    return {
        "power_state": "供电状态", "device_state": "设备异常状态",
        "queue_congested": "任务队列", "targets_configured": "引用目标配置",
    }.get(key, "场景条件")


def _condition_value(key: str, value: object) -> str:
    if value is None or value == "unknown":
        return "未知 / 数据不可用"
    if key == "power_state":
        return {"plugged_in": "已接电", "unplugged": "未接电"}.get(str(value), "未知")
    if key == "device_state":
        return {"normal": "未发现已确认异常", "severe": "已确认严重异常"}.get(str(value), "未知")
    if key == "queue_congested":
        return "拥堵" if value else "未拥堵"
    if key == "targets_configured":
        return "全部可用" if value else "存在不可用目标"
    return "未知"


def _raise_if_cancelled(event: threading.Event) -> None:
    if event.is_set():
        raise DiagnosticCancelled("scenario inspection cancelled")
