"""V2 adapter for isolated, disabled V1 automation-rule configuration."""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime
import json
import sqlite3
from pathlib import Path
import time
import uuid
from contextlib import contextmanager
from typing import Any


class AutomationRuleLabAdapter:
    """Expose only versioned rule CRUD; never construct a rule runtime/scheduler."""

    fixed_definition = {
        "trigger": {"type": "manual"},
        "action": {
            "type": "record_event",
            "title": "本地记录",
            "note": "隔离规则配置样例；本批不会自动触发或执行。",
        },
        "concurrency": {"policy": "skip", "cooldown_seconds": 0},
    }

    _SIDE_EFFECT_TABLES = (
        "automation_runs", "automation_activities", "automation_run_events",
        "workspace_runs", "workflow_runs",
    )

    def __init__(self, tasks, store, *, manual_run_enabled: bool = False,
                 once_schedule_enabled: bool = False, schedule_mode_enabled: bool = False,
                 schedule_execution_enabled: bool = False) -> None:
        from super_brain.automation_rules import AutomationRuleService

        if tasks is None or store is None or tasks.store is not store:
            raise ValueError("规则实验必须绑定同一隔离 LocalStore 与 TaskService")
        self.tasks = tasks
        self.store = store
        if type(manual_run_enabled) is not bool:
            raise ValueError("manual_run_enabled must be an explicit boolean")
        if type(once_schedule_enabled) is not bool or (once_schedule_enabled and not manual_run_enabled):
            raise ValueError("once_schedule_enabled requires the explicitly isolated automation execution service")
        self.manual_run_enabled = manual_run_enabled
        self.once_schedule_enabled = once_schedule_enabled
        self.schedule_mode_enabled = bool(once_schedule_enabled or schedule_mode_enabled)
        self.schedule_execution_enabled = bool(schedule_execution_enabled)
        if self.schedule_execution_enabled and not manual_run_enabled:
            raise ValueError("schedule execution requires the explicit local automation execution permit")
        if manual_run_enabled:
            from domain.automation_manual_execution import ManualAutomationRuleService

            self.service = ManualAutomationRuleService(store, tasks)
        else:
            self.service = AutomationRuleService(store, tasks)
        self._closed = False
        self._selected_id = ""
        self._selected_version = 0
        self._saved_name = ""
        self._saved_description = ""
        self._draft_name = ""
        self._draft_description = ""
        self._saved_definition = deepcopy(self.fixed_definition)
        self._draft_action_type = "record_event"
        self._draft_action_title = self.fixed_definition["action"]["title"]
        self._draft_action_content = self.fixed_definition["action"]["note"]
        self._draft_trigger_type = "manual"
        self._draft_schedule_kind = "once"
        self._draft_schedule_local_time = "09:00"
        self._draft_schedule_weekdays = [0]
        self._draft_schedule_local_datetime = self._future_default_datetime()
        self._dirty = False
        self._generation = 0
        self._pending: dict[str, Any] | None = None
        self._unresolved: dict[str, Any] | None = None
        self._manual_pending: dict[str, Any] | None = None
        self._manual_unresolved: dict[str, Any] | None = None
        self._current_run_id = ""
        self._current_run_intent: dict[str, Any] | None = None
        self._selected_run_id = ""
        self._manual_status_code = "idle"
        self._manual_status = ""
        self._run_history: list[dict[str, Any]] = []
        self._activity_history: list[dict[str, Any]] = []
        self._run_details: dict[str, Any] | None = None
        self._status = "隔离规则服务已接入；所有规则保持禁用，自动化总开关保持关闭。"

        # LocalStore's V1 schema defaults this gate to enabled. In this fresh
        # isolated database it must be explicitly off before the UI can write.
        if self.service.global_enabled():
            self.service.set_global_enabled(False, user_confirmed=True)
        if self.service.global_enabled():
            raise RuntimeError("隔离数据库无法确认自动化总开关已关闭")

    @property
    def enabled(self) -> bool:
        return not self._closed

    @property
    def manual_execution_available(self) -> bool:
        return self.manual_run_enabled and not self.once_schedule_enabled

    @property
    def status(self) -> str:
        return self._status

    @property
    def unresolved(self) -> bool:
        return self._unresolved is not None or self._manual_unresolved is not None

    @property
    def global_enabled(self) -> bool:
        if self._closed:
            return False
        return self.service.global_enabled()

    @property
    def selected_rule_id(self) -> str:
        return self._selected_id

    @property
    def selected_version(self) -> int:
        return self._selected_version

    @property
    def draft_name(self) -> str:
        return self._draft_name

    @property
    def draft_description(self) -> str:
        return self._draft_description

    @property
    def dirty(self) -> bool:
        return self._dirty

    @property
    def manual_pending_token(self) -> str:
        return str(self._manual_pending["token"]) if self._manual_pending else ""

    @property
    def has_pending(self) -> bool:
        return self._pending is not None or self._manual_pending is not None

    @property
    def has_active_run(self) -> bool:
        if not self._current_run_id or self._closed:
            return False
        try:
            row = self.service.run(self._current_run_id)
        except sqlite3.Error:
            return True
        return bool(row and row.get("state") in {"queued", "claimed", "running", "unknown"})

    @property
    def protected(self) -> bool:
        return bool(self.unresolved or self.has_pending or self.dirty or self.has_active_run)

    @property
    def manual_status(self) -> str:
        return self._manual_status

    @property
    def status_code(self) -> str:
        return self._manual_status_code

    @property
    def current_run_id(self) -> str:
        return self._current_run_id

    @property
    def current_run(self) -> dict[str, Any] | None:
        if not self._current_run_id or self._closed:
            return None
        details = self.select_run(self._current_run_id)
        return details

    @property
    def current_run_state(self) -> str:
        run = self.service.run(self._current_run_id) if self._current_run_id and not self._closed else None
        return str(run.get("state", "unknown")) if run else "unknown"

    @property
    def run_unresolved(self) -> bool:
        return self._manual_unresolved is not None

    @property
    def runtime_started(self) -> bool:
        # This mode never constructs AutomationRuleRuntime or a consumer thread.
        return False

    @property
    def draft_action_type(self) -> str:
        return self._draft_action_type

    @property
    def draft_action_title(self) -> str:
        return self._draft_action_title

    @property
    def draft_action_content(self) -> str:
        return self._draft_action_content

    @property
    def manual_preview(self) -> dict[str, Any] | None:
        return deepcopy(self._manual_pending.get("preview")) if self._manual_pending else None

    @property
    def run_history(self) -> list[dict[str, Any]]:
        return deepcopy(self._run_history)

    @property
    def activity_history(self) -> list[dict[str, Any]]:
        return deepcopy(self._activity_history)

    @property
    def run_details(self) -> dict[str, Any] | None:
        return deepcopy(self._run_details)

    @property
    def pending_token(self) -> str:
        return str(self._pending["token"]) if self._pending else ""

    @property
    def selected_detail(self) -> dict[str, Any] | None:
        if not self._selected_id or self._closed:
            return None
        row = self.service.get_rule(self._selected_id)
        if row is None or int(row["version"]) != self._selected_version:
            return None
        trigger = row["definition"].get("trigger", {})
        if trigger.get("type") == "schedule":
            kind = str(trigger.get("schedule_kind", ""))
            trigger_label = {
                "once": "本机一次性 " + str(trigger.get("local_datetime", "")),
                "daily": "每日 " + str(trigger.get("local_time", "")) + "（本机时间）",
                "weekly": "每周 " + ",".join(str(x) for x in trigger.get("weekdays", []))
                          + " · " + str(trigger.get("local_time", "")) + "（本机时间）",
            }.get(kind, "定时触发（需复核）")
        else:
            trigger_label = "手动触发"
        return {
            "ruleId": self._selected_id,
            "name": str(row["name"]),
            "description": str(row["description"]),
            "version": int(row["version"]),
            "enabled": bool(row["enabled"]),
            "authorizedVersion": row["authorized_version"],
            "trigger": trigger_label,
            "action": str(row["definition"]["action"]["type"]),
            "definition": deepcopy(row["definition"]),
        }

    def list_items(self) -> list[dict[str, Any]]:
        if self._closed:
            return []
        result = []
        for row in self.service.list_rules():
            trigger = row["definition"].get("trigger", {})
            kind = str(trigger.get("schedule_kind", "manual"))
            result.append({
                "ruleId": str(row["rule_id"]),
                "shortId": str(row["rule_id"])[:8],
                "name": str(row["name"]),
                "description": str(row["description"]),
                "version": int(row["version"]),
                "enabled": bool(row["enabled"]),
                "statusLabel": (
                    ("已启用并授权当前版本" if self.manual_run_enabled
                     else "状态异常：请停止写入并复核")
                    if bool(row["enabled"])
                    else "已停用"
                ),
                "category": {"once": "一次性", "daily": "每日", "weekly": "每周"}.get(
                    kind, "手动" if trigger.get("type") == "manual" else "未识别"
                ),
                "trigger": deepcopy(trigger),
            })
        return result

    def search_rules(self, query: str = "", category: str = "all") -> list[dict[str, Any]]:
        """Filter the already bounded V1 rule list without issuing writes."""
        if self._closed:
            return []
        needle = str(query or "").strip().casefold()
        category = str(category or "all")
        items = self.list_items()
        if category not in {"all", "manual", "once", "daily", "weekly"}:
            return []
        return [item for item in items
                if (category == "all" or item["category"] == {
                    "manual": "手动", "once": "一次性", "daily": "每日", "weekly": "每周",
                }[category])
                and (not needle or needle in item["name"].casefold()
                     or needle in item["description"].casefold()
                     or needle in item["category"].casefold())]

    def copy_rule(self, rule_id: str) -> bool:
        """Start a disabled, unbound draft copy of one current rule."""
        if self._closed or self.unresolved or self._pending or self._manual_pending or self._dirty:
            self._status = "当前草稿、确认或未决操作未结束；没有复制规则。"
            return False
        try:
            row = self.service.get_rule(str(rule_id))
        except sqlite3.Error:
            self._status = "规则读取失败；没有创建副本草稿。"
            return False
        if row is None:
            self._status = "原规则已不存在或已删除；没有创建副本草稿。"
            return False
        self._generation += 1
        self._selected_id = ""
        self._selected_version = 0
        self._saved_name = self._saved_description = ""
        self._saved_definition = deepcopy(self.fixed_definition)
        self._draft_name = (str(row["name"]) + " - 副本")[:100]
        self._draft_description = str(row["description"])
        self._load_draft_definition(deepcopy(row["definition"]))
        self._dirty = True
        self._status = "已载入副本草稿；保存后会创建一条默认停用且未经授权的新规则。"
        return True

    def select_rule(self, rule_id: str) -> bool:
        if self._closed or self.unresolved or self._pending or self._dirty:
            self._status = "当前草稿或确认状态未结束；请先取消或完成当前操作。"
            return False
        try:
            row = self.service.get_rule(str(rule_id))
        except sqlite3.Error:
            self._status = "规则读取失败；未改变当前选择。"
            return False
        if row is None:
            self._status = "所选规则已不存在或已删除，请刷新列表。"
            return False
        valid_enabled = bool(
            self.manual_run_enabled and bool(row["enabled"])
            and row["authorized_version"] == int(row["version"])
            and self.service.global_enabled()
        )
        if ((bool(row["enabled"]) or row["authorized_version"] is not None) and not valid_enabled):
            self._status = "发现启用或已授权规则；为保持本实验只读安全，已阻止继续操作。"
            self._unresolved = {"operation": "unexpected_enabled_rule", "rule_id": str(rule_id)}
            return False
        self._generation += 1
        self._selected_id = str(rule_id)
        self._selected_version = int(row["version"])
        self._saved_name = str(row["name"])
        self._saved_description = str(row["description"])
        self._saved_definition = deepcopy(row["definition"])
        self._load_draft_definition(self._saved_definition)
        self._draft_name = self._saved_name
        self._draft_description = self._saved_description
        self._load_draft_definition(self._saved_definition)
        self._dirty = False
        self._status = (f"已读取规则版本 v{self._selected_version}；"
                        + (("当前版本已授权，到点将自动执行一次。" if self.once_schedule_enabled
                            else "当前版本已授权，仍须逐次手动触发。")
                           if valid_enabled else "规则保持禁用。"))
        return True

    def begin_new(self) -> bool:
        if self._closed or self.unresolved or self._pending or self._dirty:
            self._status = "当前草稿或未决操作未结束；未创建新草稿。"
            return False
        self._generation += 1
        self._selected_id = ""
        self._selected_version = 0
        self._saved_name = ""
        self._saved_description = ""
        self._saved_definition = deepcopy(self.fixed_definition)
        self._load_draft_definition(self._saved_definition)
        self._draft_name = ""
        self._draft_description = ""
        self._dirty = False
        self._status = ("新规则草稿：确认后仅保存为禁用配置；日程与动作须在受控模式中另行授权。"
                        if self.once_schedule_enabled else
                        "新规则草稿：固定为手动触发和本地记录，确认前不会写入。")
        return True

    @staticmethod
    def _future_default_datetime() -> str:
        from datetime import datetime, timedelta
        return (datetime.now() + timedelta(minutes=10)).replace(second=0, microsecond=0).strftime("%Y-%m-%dT%H:%M")

    @property
    def draft_trigger_type(self) -> str:
        return self._draft_trigger_type

    @property
    def draft_schedule_kind(self) -> str:
        return self._draft_schedule_kind

    @property
    def draft_schedule_local_time(self) -> str:
        return self._draft_schedule_local_time

    @property
    def draft_schedule_weekdays(self) -> str:
        return ",".join(str(day) for day in self._draft_schedule_weekdays)

    @property
    def draft_schedule_local_datetime(self) -> str:
        return self._draft_schedule_local_datetime

    def set_draft_trigger_type(self, value: str) -> bool:
        if self._closed or self.unresolved or not self.schedule_mode_enabled:
            return False
        if value not in {"manual", "schedule"}:
            self._status = "当前仅支持手动或本机定时触发；其他触发条件暂未接入。"
            return False
        self._draft_trigger_type = value
        self._update_dirty()
        return True

    def set_draft_schedule_kind(self, value: str) -> bool:
        if self._closed or self.unresolved or not self.schedule_mode_enabled:
            return False
        if value not in {"once", "daily", "weekly"}:
            self._status = "仅支持一次性、每日或每周本机时间；未保存其他条件。"
            return False
        self._draft_schedule_kind = value
        self._update_dirty()
        return True

    def set_draft_schedule_local_datetime(self, value: str) -> None:
        if self._closed or self.unresolved or not self.schedule_mode_enabled:
            return
        self._draft_schedule_local_datetime = value if isinstance(value, str) else ""
        self._update_dirty()

    def set_draft_schedule_local_time(self, value: str) -> None:
        if self._closed or self.unresolved or not self.schedule_mode_enabled:
            return
        self._draft_schedule_local_time = value if isinstance(value, str) else ""
        self._update_dirty()

    def set_draft_schedule_weekdays(self, value: str) -> bool:
        if self._closed or self.unresolved or not self.schedule_mode_enabled:
            return False
        try:
            weekdays = [int(part.strip()) for part in str(value).split(",") if part.strip()]
        except (TypeError, ValueError):
            self._status = "每周日期请使用 0 至 6 的逗号分隔数字；周一为 0。"
            return False
        if not weekdays or any(day < 0 or day > 6 for day in weekdays):
            self._status = "每周日期必须是 0 至 6 的非空列表；周一为 0。"
            return False
        self._draft_schedule_weekdays = sorted(set(weekdays))
        self._update_dirty()
        return True

    def set_draft_name(self, value: str) -> None:
        if self._closed or self.unresolved:
            return
        self._draft_name = value if isinstance(value, str) else ""
        self._update_dirty()

    def set_draft_description(self, value: str) -> None:
        if self._closed or self.unresolved:
            return
        self._draft_description = value if isinstance(value, str) else ""
        self._update_dirty()

    def set_draft_action_type(self, value: str) -> bool:
        if self._closed or self.unresolved or not (self.manual_run_enabled or self.schedule_mode_enabled):
            return False
        if value not in {"record_event", "diagnostic_summary"}:
            self._status = "本实验仅允许本地记录和隔离历史摘要；已拒绝其他动作。"
            return False
        self._draft_action_type = value
        if value == "diagnostic_summary":
            self._draft_action_title = "隔离历史摘要"
            self._draft_action_content = ""
        elif self._saved_definition.get("action", {}).get("type") != "record_event":
            self._draft_action_title = "本地记录"
            self._draft_action_content = "仅写入本次隔离活动记录。"
        self._update_dirty()
        return True

    def set_draft_action_title(self, value: str) -> None:
        if (self._closed or self.unresolved or not (self.manual_run_enabled or self.schedule_mode_enabled)
                or self._draft_action_type != "record_event"):
            return
        self._draft_action_title = value if isinstance(value, str) else ""
        self._update_dirty()

    def set_draft_action_content(self, value: str) -> None:
        if (self._closed or self.unresolved or not (self.manual_run_enabled or self.schedule_mode_enabled)
                or self._draft_action_type != "record_event"):
            return
        self._draft_action_content = value if isinstance(value, str) else ""
        self._update_dirty()

    def cancel_draft(self) -> bool:
        if self._closed or self.unresolved:
            return False
        if self._pending is not None or self._manual_pending is not None:
            self._status = "请先取消当前确认预览；草稿尚未改变。"
            return False
        self._pending = None
        self._generation += 1
        if self._selected_id:
            row = self.service.get_rule(self._selected_id)
            if row is None or int(row["version"]) != self._selected_version:
                self._selected_id = ""
                self._selected_version = 0
                self._saved_name = self._saved_description = ""
        self._draft_name = self._saved_name
        self._draft_description = self._saved_description
        self._load_draft_definition(self._saved_definition)
        self._dirty = False
        self._status = "草稿已取消；没有写入规则、审计或运行记录。"
        return True

    def prepare_save(self) -> str:
        if not self._can_prepare():
            return ""
        name = self._validate_text(self._draft_name, 100, required=True)
        description = self._validate_text(self._draft_description, 500, required=False)
        if name is None or description is None:
            self._status = "规则名称或说明无效；请检查长度与空字符。"
            return ""
        if self._selected_id and not self._dirty:
            self._status = "规则内容没有变化；未创建新版本或写入记录。"
            return ""
        if self.service.global_enabled() and not self.manual_run_enabled:
            self._status = "自动化总开关不是关闭状态，已阻止规则写入。"
            return ""
        from super_brain.automation_rules import validate_definition

        schedule_warning = ""
        try:
            definition = validate_definition(self._draft_definition(), self.store)
            trigger = definition["trigger"]
            trigger_ok = trigger == {"type": "manual"} or bool(
                self.schedule_mode_enabled and trigger.get("type") == "schedule"
                and trigger.get("schedule_kind") in {"once", "daily", "weekly"}
            )
            if (not trigger_ok
                    or definition["action"].get("type") not in {"record_event", "diagnostic_summary"}):
                self._status = "当前实验仅支持已明确许可的触发方式和本地动作。"
                return ""
            if self.schedule_mode_enabled and trigger.get("type") == "schedule" \
                    and trigger.get("schedule_kind") == "once":
                _occurrence_key, due_epoch = self.service._once_occurrence(definition["trigger"])
                if due_epoch is None:
                    from datetime import datetime
                    from super_brain.automation_rules import _local_wakeup_epoch
                    local_due = datetime.strptime(
                        definition["trigger"]["local_datetime"], "%Y-%m-%dT%H:%M"
                    )
                    wake_epoch = _local_wakeup_epoch(local_due)
                    if local_due <= datetime.now() or wake_epoch is None:
                        self._status = "V1 无法安全唤醒此本机时间；没有创建确认。"
                        return ""
                    schedule_warning = "\n注意：本机时间不存在或不唯一；V1 到点后将记录为错过，不会改到其他时间执行。"
                    self._status = schedule_warning.strip()
                elif due_epoch <= time.time():
                    self._status = "一次性日程必须设为未来时间；没有创建确认。"
                    return ""
            before = self._capture_facts()
        except Exception:
            self._status = "规则预检失败；未创建确认，也未写入。"
            return ""
        token = str(uuid.uuid4())
        operation = "update" if self._selected_id else "create"
        self._pending = {
            "token": token, "operation": operation, "rule_id": self._selected_id,
            "expected_version": self._selected_version, "generation": self._generation,
            "name": name, "description": description, "definition": definition,
            "before": before,
        }
        self._status = ("请确认保存本机定时规则配置。规则保持停用；保存不会授权或创建运行。"
                        + schedule_warning
                        if self.once_schedule_enabled else
                        "请确认保存规则配置。配置保持禁用；必须分别确认总开关与规则授权后才会触发。"
                        if self.schedule_mode_enabled else
                        "请确认：仅保存本次隔离规则配置；不会自动调度或触发动作。"
                        if self.manual_run_enabled else
                        "请确认：仅在本次隔离数据库保存禁用规则配置；不启用、不调度、不执行。")
        return token

    def prepare_delete(self) -> str:
        if not self._can_prepare() or not self._selected_id:
            self._status = "请先选择一条已保存的规则；未删除任何内容。"
            return ""
        try:
            row = self.service.get_rule(self._selected_id)
            before = self._capture_facts()
        except sqlite3.Error:
            self._status = "规则读取失败；没有创建删除确认。"
            return ""
        if row is None or int(row["version"]) != self._selected_version:
            self._status = "规则版本已变化；请刷新后重新确认删除。"
            return ""
        token = str(uuid.uuid4())
        self._pending = {
            "token": token, "operation": "delete", "rule_id": self._selected_id,
            "expected_version": self._selected_version, "generation": self._generation,
            "definition": deepcopy(row["definition"]), "before": before,
        }
        self._status = "请确认软删除此规则；V1 会保留删除与审计历史。"
        return token

    def cancel_intent(self, token: str) -> bool:
        if not self._pending or str(token) != self._pending["token"]:
            return False
        self._pending = None
        self._status = "已取消确认；没有写入规则或审计记录。"
        return True

    def prepare_global_toggle(self, enabled: bool) -> str:
        if (not (self.manual_run_enabled or self.once_schedule_enabled) or type(enabled) is not bool
                or not self._can_prepare()):
            self._manual_status = "当前模式没有自动化运行授权入口。"
            return ""
        if self.service.global_enabled() is enabled:
            self._manual_status = "自动化总开关已经处于所选状态；没有写入。"
            return ""
        try:
            active_rows = self._manual_active_rows()
        except Exception:
            self._manual_status = "运行队列无法安全读取；没有创建授权确认。"
            return ""
        if active_rows and (enabled or any(row["state"] != "queued" for row in active_rows)):
            self._manual_status = "仍有已领取、执行中或待核查运行；不能改变总开关。"
            return ""
        try:
            before = self._capture_facts()
        except Exception:
            self._manual_status = "无法读取隔离授权状态；没有创建确认。"
            return ""
        operation = "global_enable" if enabled else "global_disable"
        token = str(uuid.uuid4())
        self._pending = {"token": token, "operation": operation, "generation": self._generation,
                         "before": before, "expected_enabled": enabled,
                         "queued_run_ids": [row["run_id"] for row in active_rows if row["state"] == "queued"]}
        self._manual_status = (
            ("请明确确认总开关。仍需单独授权一次性规则；规则获授权后，到点将自动执行本地动作。"
             if self.once_schedule_enabled else
             "请单独确认自动化总开关。开启后仍不会自动调度或运行，具体规则仍须单独授权。")
            if enabled else "请确认关闭自动化总开关；V1 会阻止新的规则任务领取。"
        )
        return token

    def prepare_rule_toggle(self, rule_id: str, enabled: bool) -> str:
        if (not (self.manual_run_enabled or self.once_schedule_enabled) or type(enabled) is not bool
                or not self._can_prepare()):
            self._manual_status = "当前模式没有规则授权入口。"
            return ""
        if enabled and not self.service.global_enabled():
            self._manual_status = "请先单独确认自动化总开关；当前规则尚未启用。"
            return ""
        try:
            active_rows = self._manual_active_rows()
        except Exception:
            self._manual_status = "运行队列无法安全读取；没有创建规则授权确认。"
            return ""
        if active_rows and (enabled or any(
            row["state"] != "queued" or row["rule_id"] != str(rule_id) for row in active_rows
        )):
            self._manual_status = "仍有其他或已领取运行；不能改变此规则授权。"
            return ""
        try:
            row = self.service.get_rule(str(rule_id))
            before = self._capture_facts()
        except Exception:
            self._manual_status = "规则权限读取失败；没有创建确认。"
            return ""
        if (row is None or int(row["version"]) != self._selected_version
                or str(rule_id) != self._selected_id):
            self._manual_status = "请先重新选择并核对规则身份与版本。"
            return ""
        from super_brain.automation_rules import validate_definition
        try:
            definition = validate_definition(row["definition"], self.store)
        except Exception:
            self._manual_status = "V1 拒绝了当前规则定义；没有变更授权。"
            return ""
        trigger = definition["trigger"]
        trigger_ok = bool(
            (trigger == {"type": "manual"} and self.manual_run_enabled)
            or (trigger.get("type") == "schedule" and self.once_schedule_enabled
                and self._is_allowed_once_schedule(trigger))
            or (trigger.get("type") == "schedule" and self.schedule_execution_enabled
                and trigger.get("schedule_kind") in {"once", "daily", "weekly"})
        )
        if (not trigger_ok
                or definition["action"].get("type") not in {"record_event", "diagnostic_summary"}):
            self._manual_status = "当前规则超出本实验触发或动作许可；没有变更授权。"
            return ""
        if bool(row["enabled"]) is enabled and (not enabled or row["authorized_version"] == row["version"]):
            self._manual_status = "规则已经处于所选授权状态；没有写入。"
            return ""
        operation = "rule_enable" if enabled else "rule_disable"
        token = str(uuid.uuid4())
        self._pending = {"token": token, "operation": operation, "rule_id": str(rule_id),
                         "expected_version": int(row["version"]), "definition": definition,
                         "generation": self._generation, "before": before,
                         "expected_enabled": enabled,
                         "queued_run_ids": [item["run_id"] for item in active_rows
                                            if item["state"] == "queued" and item["rule_id"] == str(rule_id)]}
        self._manual_status = (
            ("请明确确认授权此规则及当前本机时区。授权后，到点将自动执行本地动作，无需再次点击运行。"
             if self.once_schedule_enabled else
             "请确认仅授权此规则当前版本及其本地动作；不会自动触发。")
            if enabled else "请确认停用此规则并撤销当前版本授权；不会启动任何任务。"
        )
        return token

    def cancel_manual_run(self, token: str) -> bool:
        if not self._manual_pending or str(token) != self._manual_pending["token"]:
            return False
        self._manual_pending = None
        self._manual_status_code = "preview_cancelled"
        self._manual_status = "手动运行预览已取消；没有创建运行、活动或协调任务。"
        return True

    def prepare_manual_run(self) -> str:
        if not self.manual_run_enabled or self._pending is not None or not self._can_prepare():
            self._manual_status = "手动触发仅在明确隔离执行模式中可用。"
            return ""
        if self._dirty or not self._selected_id:
            self._manual_status = "请先保存草稿并选择一条已保存规则。"
            return ""
        try:
            before = self._capture_manual_facts(self._selected_id)
        except Exception:
            self._manual_status = "无法读取规则、任务队列或隔离副作用事实；没有创建预览。"
            return ""
        rule = before["rule"]
        if rule is None or not before["global_enabled"]:
            self._manual_status = "自动化总开关或规则不可用；没有创建预览。"
            return ""
        definition = rule["definition"]
        if (not rule["enabled"] or rule["authorized_version"] != rule["version"]
                or rule["version"] != self._selected_version
                or rule["rule_id"] != self._selected_id
                or definition.get("trigger") != {"type": "manual"}
                or definition.get("action", {}).get("type") not in {"record_event", "diagnostic_summary"}):
            self._manual_status = "规则版本、授权或本地动作定义未通过复核；没有创建预览。"
            return ""
        if before["active_run_ids"]:
            self._manual_status = "隔离数据库已有未终结规则运行；完成复核前不创建新的运行。"
            return ""
        token = str(uuid.uuid4())
        preview = {
            "ruleId": rule["rule_id"], "ruleName": rule["name"], "version": rule["version"],
            "trigger": "manual", "triggerLabel": "手动触发（不会自动调度）",
            "action": deepcopy(definition["action"]),
            "expectedLocalEffects": ["一条 V1 运行记录", "一条运行事件链", "动作对应的一条本地活动"],
            "externalEffects": "不启动应用、不操作文件、不启动工作流、不产生权限消费",
        }
        self._manual_pending = {"token": token, "generation": self._generation,
                                "rule_id": rule["rule_id"], "version": rule["version"],
                                "definition": deepcopy(definition), "before": before,
                                "preview": preview}
        self._manual_status_code = "preview_ready"
        self._manual_status = "请检查完整规则身份、版本、手动触发方式和本地动作；再次确认才会创建 V1 运行。"
        return token

    def confirm_manual_run(self, token: str) -> bool:
        pending = self._manual_pending
        if pending is None or str(token) != pending["token"]:
            return False
        self._manual_pending = None
        if (self._closed or self.unresolved or self._dirty
                or pending["generation"] != self._generation):
            self._manual_status_code = "preview_expired"
            self._manual_status = "预览状态已变化；未请求运行。"
            return False
        try:
            if self._capture_manual_facts(pending["rule_id"]) != pending["before"]:
                self._manual_status_code = "preview_expired"
                self._manual_status = "规则、授权或运行事实发生变化；旧预览失效，没有写入。"
                return False
        except Exception:
            self._manual_unresolved = {"intent": deepcopy(pending), "phase": "prewrite_read"}
            self._manual_status_code = "unknown"
            self._manual_status = "确认前只读复核失败；未能证明运行未创建，状态锁定为 UNKNOWN。"
            return False

        self._manual_unresolved = {"intent": deepcopy(pending), "phase": "request_invoked"}
        try:
            run_id = self.service.request_manual_run(pending["rule_id"])
        except Exception:
            try:
                candidates, _run, _events, _activity = self._read_manual_run_snapshot(pending)
                after = self._capture_manual_facts(pending["rule_id"])
            except Exception:
                candidates, after = ["unreadable"], None
            if not candidates and after == pending["before"]:
                self._manual_unresolved = None
                self._manual_status_code = "request_rejected"
                self._manual_status = "V1 手动请求未提交；只读事实确认无运行记录，没有自动重试。"
                return False
            self._manual_unresolved["phase"] = "request_response_lost"
            self._manual_status_code = "unknown"
            self._manual_status = "V1 请求结果无法确认；UNKNOWN 锁定，禁止重试，仅允许只读复核。"
            return False

        self._current_run_id = str(run_id)
        self._current_run_intent = deepcopy(pending)
        try:
            self._verify_manual_request(pending, self._current_run_id)
        except Exception:
            self._manual_unresolved["phase"] = "request_readback_unknown"
            self._manual_status_code = "unknown"
            self._manual_status = "运行请求回读与操作前事实不一致；状态保持 UNKNOWN。"
            return False
        self._manual_unresolved = None
        self._manual_status_code = "requested"
        self._manual_status = "V1 已接受手动运行请求；正在尝试资源准入，不代表运行成功。"
        row = self.service.run(self._current_run_id)
        if row is None or row.get("state") != "queued":
            self.refresh_history()
            return True
        return self._drive_queued_run(pending)

    def continue_queued_run(self) -> bool:
        if not self.manual_run_enabled or self.unresolved or not self._current_run_id:
            return False
        try:
            row = self.service.run(self._current_run_id)
        except Exception:
            self._manual_unresolved = {"run_id": self._current_run_id, "phase": "run_read_failed"}
            self._manual_status_code = "unknown"
            self._manual_status = "运行状态读取失败；UNKNOWN 与关闭保护继续保留。"
            return False
        if row is None or row.get("state") != "queued":
            self.refresh_history()
            return False
        pending = self._current_run_intent
        if (pending is None or pending["rule_id"] != str(row["rule_id"])
                or int(pending["version"]) != int(row["rule_version"])):
            self._manual_unresolved = {"run_id": self._current_run_id, "phase": "missing_original_anchor"}
            self._manual_status_code = "unknown"
            self._manual_status = "缺少原预览的操作前事实锚点；为避免错配，不能继续领取。"
            return False
        try:
            snapshot = self._read_manual_run_snapshot(pending)
            queue_job = snapshot[1].get("coordination_job") if snapshot[1] else None
        except Exception:
            self._manual_unresolved = {"intent": deepcopy(pending), "run_id": self._current_run_id,
                                       "phase": "queue_read_failed"}
            self._manual_status_code = "unknown"
            self._manual_status = "运行的 V1 协调队列无法只读核验；保持关闭保护。"
            return False
        if queue_job is None or queue_job.get("state") != "queued":
            self._manual_status_code = "resource_blocked"
            self._manual_status = "V1 协调器将请求置于人工核查或其他非可领取状态；不会重试或报告成功。"
            return False
        rule = self.service.get_rule(str(row["rule_id"]))
        if (rule is None or not self.service.global_enabled() or not bool(rule["enabled"])
                or rule["authorized_version"] != rule["version"]
                or int(rule["version"]) != int(row["rule_version"])):
            self._manual_status_code = "authorization_blocked"
            self._manual_status = "总开关、规则授权或版本已变化；V1 不会领取该运行。"
            return False
        return self._drive_queued_run(pending)

    def _drive_queued_run(self, pending: dict[str, Any]) -> bool:
        run_id = self._current_run_id
        if not run_id:
            return False
        try:
            before = self._capture_manual_facts(pending["rule_id"])
        except Exception:
            self._manual_unresolved = {"intent": deepcopy(pending), "run_id": run_id,
                                       "phase": "preclaim_read"}
            self._manual_status_code = "unknown"
            self._manual_status = "领取前事实读取失败；UNKNOWN 锁定，未重复创建运行。"
            return False
        if before["queued_run_ids"] != [run_id] or before["active_run_ids"] != [run_id]:
            self._manual_status_code = "waiting_admission"
            self._manual_status = "队列中存在其他未决运行；不会让 V1 领取非本次预览对应的任务。"
            return False
        try:
            self.service.arm_dispatch(
                run_id=run_id, rule_id=pending["rule_id"],
                version=pending["version"], definition=pending["definition"],
            )
            claimed_id = self.service.claim_next()
        except Exception:
            self.service.disarm_dispatch()
            self._manual_unresolved = {"intent": deepcopy(pending), "run_id": run_id,
                                       "phase": "claim_or_execute_exception"}
            self._manual_status_code = "unknown"
            self._manual_status = "V1 领取链异常；未确认结果前禁止重复运行。"
            return False
        if claimed_id is None:
            self.service.disarm_dispatch()
            try:
                row = self.service.run(run_id)
            except Exception:
                self._manual_unresolved = {"intent": deepcopy(pending), "run_id": run_id,
                                           "phase": "admission_readback_failed"}
                self._manual_status_code = "unknown"
                self._manual_status = "资源准入结果无法回读；状态保持 UNKNOWN。"
                return False
            if row is not None and row.get("state") == "queued":
                try:
                    _ids, snapshot_run, _events, _activity = self._read_manual_run_snapshot(pending)
                except Exception:
                    self._manual_unresolved = {"intent": deepcopy(pending), "run_id": run_id,
                                               "phase": "admission_queue_readback_failed"}
                    self._manual_status_code = "unknown"
                    self._manual_status = "V1 资源准入队列回读失败；UNKNOWN 与关闭保护继续保留。"
                    return False
                job = snapshot_run.get("coordination_job") if snapshot_run else None
                if job is None or job.get("state") != "queued":
                    self._manual_status_code = "resource_blocked"
                    self._manual_status = "V1 协调准入未通过或进入人工核查；请求仍未执行，不能显示成功。"
                    self.refresh_history()
                    return True
                self._manual_status_code = "waiting_admission"
                self._manual_status = "V1 尚未准入该任务；当前为等待资源准入，不是成功。可在条件允许后显式继续。"
                self.refresh_history()
                return True
            self._manual_unresolved = {"intent": deepcopy(pending), "run_id": run_id,
                                       "phase": "admission_state_changed"}
            self._manual_status_code = "unknown"
            self._manual_status = "V1 准入后状态发生变化；需要只读核查。"
            return False
        if str(claimed_id) != run_id:
            self.service.disarm_dispatch()
            self._manual_unresolved = {"intent": deepcopy(pending), "run_id": run_id,
                                       "claimed_run_id": str(claimed_id),
                                       "phase": "unexpected_claim"}
            self._manual_status_code = "unknown"
            self._manual_status = "V1 领取了不同的队列项目；未派发任何动作，UNKNOWN 与资源保护继续保留。"
            return False
        try:
            self.service.execute_action(run_id)
        except Exception:
            self.service.disarm_dispatch()
            self._manual_unresolved = {"intent": deepcopy(pending), "run_id": run_id,
                                       "phase": "execute_response_unknown"}
            self._manual_status_code = "unknown"
            self._manual_status = "动作结果无法确认；禁止再次派发，只允许只读复核。"
            return False
        self.service.disarm_dispatch()
        try:
            self._verify_terminal_manual_run_from_store(pending, run_id)
        except Exception:
            self._manual_unresolved = {"intent": deepcopy(pending), "run_id": run_id,
                                       "phase": "post_dispatch_unknown"}
            self._manual_status_code = "unknown"
            self._manual_status = "运行、事件或活动事实不一致；保持 UNKNOWN，不会重复派发。"
            return False
        run = self.service.run(run_id)
        state = str(run["state"])
        dispatch_rejection = getattr(self.service, "dispatch_rejection", "")
        self._manual_status_code = (
            "dispatch_rejected" if dispatch_rejection == "dispatch_rejected"
            else self._display_state_code(state)
        )
        self._manual_status = (
            "V1 隔离本地手动运行状态：" + self._display_state_label(state) + "。"
            if state == "completed" else
            "V1 手动运行已结束：" + self._display_state_label(state) + "；未显示为成功。"
        )
        self.refresh_history()
        return state == "completed"

    def review_manual_run_unresolved(self) -> bool:
        pending_record = self._manual_unresolved
        if pending_record is None or self._closed:
            return False
        phase = pending_record["phase"]
        if phase == "prewrite_read":
            try:
                if self._capture_manual_facts(pending_record["intent"]["rule_id"]) != pending_record["intent"]["before"]:
                    return False
            except Exception:
                self._manual_status = "确认前读取失败后的事实仍无法比较；UNKNOWN 保留。"
                return False
            self._manual_unresolved = None
            self._manual_status_code = "request_rejected"
            self._manual_status = "独立只读事实确认请求前没有写入；未重试，可以重新预览。"
            return True
        if phase in {"request_invoked", "request_response_lost", "request_readback_unknown"}:
            pending = pending_record["intent"]
            try:
                candidates, run, events, activity = self._read_manual_run_snapshot(pending)
                after = self._capture_manual_facts(pending["rule_id"])
            except Exception:
                self._manual_status = "提交响应丢失后的独立只读复核失败；UNKNOWN 继续阻断。"
                return False
            if not candidates and after == pending["before"]:
                self._manual_unresolved = None
                self._manual_status_code = "request_rejected"
                self._manual_status = "只读事实证明运行请求没有提交；没有自动重试。"
                return True
            if len(candidates) != 1 or run is None or activity is not None:
                self._manual_status = "运行候选不唯一或已有意外活动；UNKNOWN 与关闭保护继续保留。"
                return False
            try:
                self._verify_manual_request_snapshot(pending, str(candidates[0]), run, events, after)
            except Exception:
                self._manual_status = "运行请求、版本或初始事件无法匹配；UNKNOWN 继续保留。"
                return False
            self._current_run_id = str(candidates[0])
            self._current_run_intent = deepcopy(pending)
            self._manual_unresolved = None
            self._manual_status_code = "waiting_admission"
            self._manual_status = "只读复核唯一找回已提交的 V1 运行；未重试、未领取、未执行。可在页面显式继续。"
            self.refresh_history()
            return True
        run_id = str(pending_record.get("run_id") or "")
        if not run_id:
            self._manual_status = "未决操作缺少运行身份；UNKNOWN 保留。"
            return False
        pending = pending_record.get("intent")
        if not pending:
            self._manual_status = "原始预览锚点缺失；不能根据运行记录猜测操作，UNKNOWN 保留。"
            return False
        try:
            candidates, row, events, activity = self._read_manual_run_snapshot(pending)
            if candidates != [run_id]:
                raise RuntimeError("manual run candidate is not unique")
        except Exception:
            self._manual_status = "运行、事件或活动的只读核验仍失败；UNKNOWN 保留。"
            return False
        if row is None:
            self._manual_status = "V1 运行记录缺失；UNKNOWN 保留。"
            return False
        if row.get("state") == "queued" and not events[1:]:
            job = row.get("coordination_job")
            if job is None or job.get("state") != "queued":
                self._manual_status_code = "resource_blocked"
                self._manual_status = "V1 协调器将运行置于非可领取状态；请求未执行，UNKNOWN 保护继续保留。"
                return False
            self._current_run_id = run_id
            self._current_run_intent = deepcopy(pending)
            if pending_record.get("intent"):
                self._current_run_intent = deepcopy(pending_record["intent"])
            self._manual_unresolved = None
            self._manual_status_code = "waiting_admission"
            self._manual_status = "只读复核确认任务仍排队，尚未领取或执行；可显式继续。"
            return True
        if row.get("state") in {"completed", "failed", "skipped", "cancelled", "missed"}:
            try:
                self._verify_terminal_manual_run(pending, run_id, row, events, activity)
            except Exception:
                self._manual_status = "终态运行与事件或活动不一致；UNKNOWN 继续保留。"
                return False
            self._current_run_id = run_id
            self._current_run_intent = deepcopy(pending)
            self._manual_unresolved = None
            self._manual_status_code = self._display_state_code(str(row["state"]))
            self._manual_status = "只读复核确认 V1 终态：" + self._display_state_label(str(row["state"])) + "；未重试。"
            self.refresh_history()
            return True
        self._manual_status = "运行仍活动或 UNKNOWN；只读事实不足以解除保护。"
        return False

    def refresh_history(self) -> bool:
        if self._closed:
            return False
        try:
            runs = self.service.list_runs(limit=100)
            activities = self.service.activities(limit=100)
        except sqlite3.Error:
            self._manual_status = "V1 自动化历史读取失败；不能把错误显示为空历史。"
            return False
        self._run_history = [{
            "runId": str(row["run_id"]), "shortId": str(row["run_id"])[:8],
            "ruleId": str(row["rule_id"]), "ruleName": str(row["rule_name"]),
            "version": int(row["rule_version"]), "actionType": str(row["action_type"]),
            "trigger": str(row["trigger_kind"]), "state": str(row["state"]),
            "stateLabel": self._display_state_label(str(row["state"])),
            "occurredAt": str(row["triggered_at_utc"]),
        } for row in runs]
        self._activity_history = [{
            "activityId": int(row["activity_id"]), "runId": str(row["run_id"]),
            "type": str(row["activity_type"]), "title": str(row["title"]),
            "content": str(row["content"]), "createdAt": str(row["created_at_utc"]),
        } for row in activities]
        if self._selected_run_id and not self.select_run(self._selected_run_id):
            self._selected_run_id = ""
            self._run_details = None
        return deepcopy(self._run_history)

    def select_run(self, run_id: str) -> dict[str, Any] | None:
        if self._closed:
            return None
        try:
            row = self.service.run(str(run_id))
            if row is None:
                self._manual_status = "运行记录不存在；没有触发新任务。"
                return None
            events = self.service.run_events(str(run_id))
            activity = next((item for item in self.service.activities(limit=500)
                             if str(item.get("run_id")) == str(run_id)), None)
        except sqlite3.Error:
            self._manual_status = "运行历史详情读取失败；未触发新任务。"
            return None
        details = {
            "runId": str(row["run_id"]), "ruleId": str(row["rule_id"]),
            "ruleName": str(row["rule_name"]), "version": int(row["rule_version"]),
            "actionType": str(row["action_type"]), "trigger": str(row["trigger_kind"]),
            "trigger_kind": str(row["trigger_kind"]),
            "rule_version": int(row["rule_version"]),
            "state": str(row["state"]), "stateLabel": self._display_state_label(str(row["state"])),
            "result": deepcopy(row.get("result")), "events": deepcopy(events),
            "activity": deepcopy(activity),
        }
        self._selected_run_id = str(run_id)
        self._run_details = details
        return deepcopy(details)

    def confirm_intent(self, token: str) -> bool:
        pending = self._pending
        if pending is None or str(token) != pending["token"]:
            # A stale callback must not clear or modify a newer confirmation.
            return False
        self._pending = None
        if self._closed or self.unresolved:
            self._status = "存在未决状态；已阻止确认。"
            return False
        if pending["generation"] != self._generation:
            self._status = "确认已过期；当前规则选择或草稿已变化。"
            return False
        try:
            if self.service.global_enabled() and not self.manual_run_enabled:
                self._status = "自动化总开关已变化；确认失效且没有写入。"
                return False
            if self._capture_facts() != pending["before"]:
                self._status = "规则或运行数据已在外部变化；旧确认失效，请重新读取。"
                return False
        except sqlite3.Error:
            self._mark_unresolved(pending, None, None, phase="pre_write_read")
            self._status = "确认前数据库读取失败；写入尚未开始，操作已锁定等待只读核验。"
            return False

        result_id = None
        result_version = None
        try:
            if pending["operation"] == "create":
                result_id = self.service.create_rule(
                    pending["name"], pending["description"], pending["definition"],
                )
                result_version = 1
            elif pending["operation"] == "update":
                result_id = pending["rule_id"]
                result_version = self.service.update_rule(
                    result_id, pending["expected_version"], pending["name"],
                    pending["description"], pending["definition"],
                )
            elif pending["operation"] == "delete":
                result_id = pending["rule_id"]
                self.service.delete_rule(
                    result_id, pending["expected_version"], user_confirmed=True,
                )
                result_version = pending["expected_version"] + 1
            elif pending["operation"] in {"global_enable", "global_disable"}:
                enabled = pending["operation"] == "global_enable"
                self.service.set_global_enabled(enabled, user_confirmed=True)
                self._verify_authorization_operation(pending, enabled=enabled)
                self._authorization_verified(pending, enabled=enabled)
                self._status = "自动化总开关已明确" + ("开启" if enabled else "关闭") + "；规则仍须单独授权。"
                self._manual_status = self._status
                return True
            elif pending["operation"] in {"rule_enable", "rule_disable"}:
                enabled = pending["operation"] == "rule_enable"
                self.service.set_rule_enabled(
                    pending["rule_id"], enabled, pending["expected_version"], user_confirmed=True,
                )
                self._verify_authorization_operation(pending, enabled=enabled)
                self._authorization_verified(pending, enabled=enabled)
                self._status = "规则当前版本已明确" + ("启用并授权" if enabled else "停用并撤权") + "；未自动触发。"
                self._manual_status = self._status
                return True
            else:
                self._status = "不支持的规则操作；没有写入。"
                return False
            self._verify_operation(pending, result_id, result_version)
        except Exception as exc:
            if self._write_was_unchanged(pending["before"]):
                self._status = self._safe_failure(exc)
                return False
            self._mark_unresolved(pending, result_id, result_version)
            self._status = "规则写入后的事实无法完成核验；禁止重试，仅允许只读复核。"
            return False

        self._after_verified_write(pending, str(result_id), int(result_version or 0))
        if pending["operation"] == "delete":
            self._status = "规则已软删除并回读核验；删除历史保留，未触发或执行。"
        else:
            self._status = "规则配置已保存并回读；本地规则保持禁用，未触发或执行。"
        return True

    def review_unresolved(self) -> bool:
        if self._unresolved is None and self._manual_unresolved is not None:
            return self.review_manual_run_unresolved()
        unresolved = self._unresolved
        if unresolved is None or self._closed:
            return False
        pending = unresolved["intent"]
        if pending.get("operation") in {
            "global_enable", "global_disable", "rule_enable", "rule_disable",
        }:
            enabled = pending["operation"] in {"global_enable", "rule_enable"}
            try:
                self._verify_authorization_operation(pending, enabled=enabled)
            except Exception:
                try:
                    if self._capture_facts() == pending["before"]:
                        self._unresolved = None
                        self._status = "只读复核确认授权变更未提交；没有重试，可重新预览。"
                        return True
                except Exception:
                    pass
                self._status = "授权提交结果仍无法独立核验；写入锁继续保留。"
                return False
            self._unresolved = None
            self._status = "原授权操作已通过只读事实与审计核验；没有重试。"
            return True
        if unresolved.get("phase") == "pre_write_read":
            try:
                current_facts = self._capture_facts()
            except Exception:
                self._status = "写入前读取失败后的只读核验仍不可用；操作继续锁定。"
                return False
            if current_facts != pending["before"]:
                self._status = "写入前读取失败后的只读核验与原状态不一致；无法证明操作未发生，写入锁继续保留。"
                return False
            self._unresolved = None
            self._status = "写入前读取失败；只读核验确认规则、审计与运行事实均未变化，没有发生本次操作。草稿保留，可重新预览。"
            return True
        result_id = unresolved.get("result_id")
        result_version = unresolved.get("result_version")
        try:
            if result_id is None and pending["operation"] == "create":
                before_ids = set(unresolved["before_ids"])
                candidates = [
                    row for row in self.service.list_rules(include_deleted=True)
                    if row["rule_id"] not in before_ids
                    and row["name"] == pending["name"]
                    and row["description"] == pending["description"]
                    and row["definition"] == pending["definition"]
                    and not bool(row["enabled"]) and row["authorized_version"] is None
                ]
                if len(candidates) != 1:
                    self._status = "只读复核未能唯一识别原操作结果；写入锁继续保留。"
                    return False
                result_id = str(candidates[0]["rule_id"])
                result_version = int(candidates[0]["version"])
            self._verify_operation(pending, result_id, result_version)
        except Exception:
            self._status = "只读复核仍无法证明原操作结果；写入锁继续保留。"
            return False
        self._unresolved = None
        self._after_verified_write(pending, str(result_id), int(result_version or 0))
        self._status = "原操作已通过独立只读事实核验；没有重试或新增写入。"
        return True

    def refresh(self) -> bool:
        if self._closed:
            return False
        try:
            rows = self.service.list_rules()
            if self._selected_id:
                row = self.service.get_rule(self._selected_id)
                if row is None:
                    self._selected_id = ""
                    self._selected_version = 0
                    self._saved_name = self._saved_description = ""
                    self._draft_name = self._draft_description = ""
                    self._dirty = False
                elif int(row["version"]) != self._selected_version:
                    if self._dirty:
                        self._status = "数据库版本已变化；保留当前草稿并阻止写入。"
                        return False
                    self.select_rule(self._selected_id)
            if (not self.manual_run_enabled
                    and any(bool(row["enabled"]) or row["authorized_version"] is not None for row in rows)):
                self._unresolved = {"operation": "unexpected_enabled_rule"}
                self._status = "检测到非禁用规则；本实验写入已锁定。"
                return False
        except sqlite3.Error:
            self._status = "规则刷新失败；未改变数据库。"
            return False
        self._status = "规则列表已从隔离数据库重新读取。"
        return True

    def close(self) -> bool:
        if self._closed:
            return True
        if not self.prepare_close():
            return False
        self.service.release_worker_after_shutdown()
        self._closed = True
        return True

    def prepare_close(self) -> bool:
        if self._closed:
            return True
        if self.unresolved:
            self._status = "存在未核验的自动化运行结果；临时数据库拒绝关闭。"
            return False
        try:
            active = bool(self._manual_active_rows())
        except Exception:
            self._status = "无法读取运行队列；为保护临时数据，关闭被阻止。"
            return False
        if active:
            self._status = "手动运行仍在等待准入或处理中；请先按 V1 状态完成或显式停用排队项。"
            return False
        if self.has_pending:
            self._status = "仍有保存、授权或手动运行预览；请明确确认或取消。"
            return False
        if self.dirty:
            self._status = "自动化规则草稿尚未保存；请明确继续编辑或放弃。"
            return False
        return True

    def note_navigation_blocked(self) -> None:
        if self.unresolved:
            self._status = "自动化运行结果尚未核实；请先只读复核，不能离开此页。"
        elif self.has_pending:
            self._status = "自动化规则仍有待确认操作；请先确认或取消。"
        elif self.has_active_run:
            self._status = "手动运行仍在排队、执行或待核查；不能离开此页。"
        elif self.dirty:
            self._status = "自动化规则草稿尚未保存；请先保存或明确取消。"

    def _manual_active_rows(self) -> list[dict[str, Any]]:
        with self._readonly_connection() as connection:
            rows = connection.execute(
                "SELECT run_id, rule_id, state FROM automation_runs WHERE state IN "
                "('queued','claimed','running','awaiting_confirmation','unknown') ORDER BY rowid LIMIT 501"
            ).fetchall()
        if len(rows) > 500:
            raise sqlite3.DataError("active automation rows exceed safe bound")
        return [dict(row) for row in rows]

    def _can_prepare(self) -> bool:
        if self._closed or self.unresolved:
            self._status = "当前存在未决状态；已阻止新写入。"
            return False
        if self._manual_pending is not None:
            self._status = "手动运行确认仍待处理；请先确认或取消当前预览。"
            return False
        # A newly prepared preview replaces the previous one. Old tokens stay
        # invalid and cannot clear or consume the replacement confirmation.
        return True

    def _update_dirty(self) -> None:
        self._dirty = (
            self._draft_name != self._saved_name
            or self._draft_description != self._saved_description
            or self._draft_definition() != self._saved_definition
        )

    def _load_draft_definition(self, definition: dict[str, Any]) -> None:
        action = definition.get("action", {}) if isinstance(definition, dict) else {}
        trigger = definition.get("trigger", {}) if isinstance(definition, dict) else {}
        self._draft_trigger_type = str(trigger.get("type", "manual"))
        self._draft_schedule_kind = str(trigger.get("schedule_kind", "once"))
        self._draft_schedule_local_datetime = str(
            trigger.get("local_datetime", self._future_default_datetime())
        )
        self._draft_schedule_local_time = str(trigger.get("local_time", "09:00"))
        days = trigger.get("weekdays", [0])
        self._draft_schedule_weekdays = sorted({int(x) for x in days if type(x) is int and 0 <= x <= 6}) or [0]
        self._draft_action_type = str(action.get("type", "record_event"))
        self._draft_action_title = str(action.get("title", "本地记录"))
        self._draft_action_content = str(action.get("note", ""))

    def _draft_definition(self) -> dict[str, Any]:
        definition = deepcopy(self._saved_definition)
        if self.schedule_mode_enabled and self._draft_trigger_type == "schedule":
            if self._draft_schedule_kind == "once":
                definition["trigger"] = {
                    "type": "schedule", "schedule_kind": "once",
                    "local_datetime": self._draft_schedule_local_datetime, "timezone": "local",
                }
            else:
                definition["trigger"] = {
                    "type": "schedule", "schedule_kind": self._draft_schedule_kind,
                    "local_time": self._draft_schedule_local_time, "timezone": "local",
                    **({"weekdays": list(self._draft_schedule_weekdays)}
                       if self._draft_schedule_kind == "weekly" else {}),
                }
        else:
            definition["trigger"] = {"type": "manual"}
        if self._draft_action_type == "record_event":
            definition["action"] = {
                "type": "record_event", "title": self._draft_action_title,
                "note": self._draft_action_content,
            }
        elif self._draft_action_type == "diagnostic_summary":
            definition["action"] = {"type": "diagnostic_summary"}
        else:
            # The validator will reject unknown types; never persist a widened action.
            definition["action"] = {"type": str(self._draft_action_type)}
        definition.setdefault("concurrency", {"policy": "skip", "cooldown_seconds": 0})
        return definition

    @staticmethod
    def _is_allowed_once_schedule(trigger: Any) -> bool:
        if not isinstance(trigger, dict) or set(trigger) != {
            "type", "schedule_kind", "local_datetime", "timezone",
        }:
            return False
        value = trigger.get("local_datetime")
        if (trigger.get("type") != "schedule" or trigger.get("schedule_kind") != "once"
                or trigger.get("timezone") != "local" or not isinstance(value, str)):
            return False
        try:
            return datetime.strptime(value, "%Y-%m-%dT%H:%M").strftime("%Y-%m-%dT%H:%M") == value
        except ValueError:
            return False

    def _authorization_verified(self, pending: dict[str, Any], *, enabled: bool) -> None:
        """Hook for a narrowly scoped execution mode after V1 fact verification."""
        return None

    @staticmethod
    def _validate_text(value: str, maximum: int, *, required: bool) -> str | None:
        if not isinstance(value, str):
            return None
        result = value.strip()
        if len(result) > maximum or "\x00" in result or (required and not result):
            return None
        return result

    def _capture_facts(self) -> dict[str, Any]:
        rows = self.service.list_rules(include_deleted=True)
        normalized = [
            (str(row["rule_id"]), str(row["name"]), str(row["description"]),
             int(row["version"]), bool(row["enabled"]), row["authorized_version"],
             row["deleted_at_utc"], json.dumps(row["definition"], ensure_ascii=False, sort_keys=True))
            for row in rows
        ]
        side_counts = self._side_effect_counts()
        audit_count = int(self.store.connection.execute(
            "SELECT COUNT(*) FROM automation_rule_audit"
        ).fetchone()[0])
        return {
            "rows": normalized,
            "side_counts": side_counts,
            "audit_count": audit_count,
            "global_enabled": self.service.global_enabled(),
        }

    def _side_effect_counts(self) -> dict[str, int]:
        return {
            table: int(self.store.connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
            for table in self._SIDE_EFFECT_TABLES
        }

    def _write_was_unchanged(self, before: dict[str, Any]) -> bool:
        try:
            return self._capture_facts() == before
        except Exception:
            return False

    def _verify_operation(self, intent: dict[str, Any], result_id: str | None,
                          result_version: int | None) -> None:
        if (not result_id
                or self.service.global_enabled() is not bool(intent["before"]["global_enabled"])):
            raise RuntimeError("global gate or operation identity mismatch")
        operation = intent["operation"]
        if operation in {"create", "update"}:
            row = self.service.get_rule(result_id)
            expected_version = 1 if operation == "create" else int(intent["expected_version"]) + 1
            if (row is None or row["name"] != intent["name"]
                    or row["description"] != intent["description"]
                    or int(row["version"]) != expected_version
                    or result_version != expected_version
                    or bool(row["enabled"]) or row["authorized_version"] is not None
                    or row["definition"] != intent["definition"]):
                raise RuntimeError("saved rule facts did not match the confirmed definition")
            expected_event = "rule_created" if operation == "create" else "rule_updated_approval_invalidated"
        elif operation == "delete":
            if self.service.get_rule(result_id) is not None:
                raise RuntimeError("soft-deleted rule is still active")
            row = next((item for item in self.service.list_rules(include_deleted=True)
                        if item["rule_id"] == result_id), None)
            expected_version = int(intent["expected_version"]) + 1
            if (row is None or not row["deleted_at_utc"] or bool(row["enabled"])
                    or row["authorized_version"] is not None or int(row["version"]) != expected_version
                    or result_version != expected_version):
                raise RuntimeError("soft-delete facts did not match the confirmed rule")
            expected_event = "rule_deleted_history_retained"
        else:
            raise RuntimeError("unknown rule operation")

        audit = self.store.connection.execute(
            "SELECT rule_version, action_type FROM automation_rule_audit "
            "WHERE rule_id=? AND event_name=? ORDER BY audit_id DESC LIMIT 1",
            (result_id, expected_event),
        ).fetchone()
        expected_action = intent.get("definition", {}).get("action", {}).get("type")
        if (not expected_action or audit is None
                or int(audit["rule_version"]) != int(result_version or 0)
                or audit["action_type"] != expected_action):
            raise RuntimeError("V1 audit event was not read back")
        if self._side_effect_counts() != intent["before"]["side_counts"]:
            raise RuntimeError("a rule write unexpectedly changed run/task facts")

    def _mark_unresolved(self, intent: dict[str, Any], result_id: str | None,
                         result_version: int | None, *,
                         phase: str = "post_write_unknown") -> None:
        self._unresolved = {
            "intent": deepcopy(intent), "result_id": result_id,
            "result_version": result_version,
            "phase": phase,
            "before_ids": [record[0] for record in intent["before"]["rows"]],
        }

    def _after_verified_write(self, intent: dict[str, Any], rule_id: str, version: int) -> None:
        self._generation += 1
        if intent["operation"] == "delete":
            self._selected_id = ""
            self._selected_version = 0
            self._saved_name = self._saved_description = ""
            self._draft_name = self._draft_description = ""
        else:
            self._selected_id = rule_id
            self._selected_version = version
            self._saved_name = intent["name"]
            self._saved_description = intent["description"]
            self._saved_definition = deepcopy(intent["definition"])
            self._draft_name = self._saved_name
            self._draft_description = self._saved_description
            self._load_draft_definition(self._saved_definition)
        self._dirty = False

    @staticmethod
    def _safe_failure(exc: Exception) -> str:
        from super_brain.automation_rules import RuleAuthorizationError, RuleValidationError

        if isinstance(exc, RuleValidationError):
            return f"规则定义不符合 V1 规范；未保存。{exc}"
        if isinstance(exc, RuleAuthorizationError):
            return f"规则版本或权限校验拒绝了保存；未保存。{exc}"
        if isinstance(exc, sqlite3.Error):
            return "隔离数据库保存失败，已回读确认本次没有提交。"
        return "规则保存失败，已回读确认本次没有提交。"

    def _verify_authorization_operation(self, intent: dict[str, Any], *, enabled: bool) -> None:
        operation = str(intent["operation"])
        if operation.startswith("global_"):
            if self.service.global_enabled() is not enabled:
                raise RuntimeError("global authorization state did not match confirmation")
            before = intent["before"]
            after = self._capture_facts()
            if after["rows"] != before["rows"]:
                raise RuntimeError("global authorization unexpectedly changed rules or run facts")
            self._verify_authorization_queue_effect(intent, "automation_globally_disabled" if not enabled else None)
            if not enabled:
                audit = self.store.connection.execute(
                    "SELECT event_name FROM automation_rule_audit WHERE rule_id='system' "
                    "ORDER BY audit_id DESC LIMIT 1"
                ).fetchone()
                if audit is None or audit["event_name"] != "automation_disabled":
                    raise RuntimeError("global disable audit fact missing")
            return

        rule_id = str(intent["rule_id"])
        row = self.service.get_rule(rule_id)
        expected_version = int(intent["expected_version"])
        if row is None or int(row["version"]) != expected_version:
            raise RuntimeError("authorized rule identity/version changed")
        if (bool(row["enabled"]) is not enabled
                or (enabled and row["authorized_version"] != expected_version)
                or (not enabled and row["authorized_version"] is not None)):
            raise RuntimeError("rule authorization state did not match confirmation")
        expected_event = "rule_enabled_authorized" if enabled else "rule_disabled_authorization_revoked"
        audit = self.store.connection.execute(
            "SELECT rule_version, event_name FROM automation_rule_audit WHERE rule_id=? "
            "ORDER BY audit_id DESC LIMIT 1", (rule_id,),
        ).fetchone()
        if (audit is None or int(audit["rule_version"]) != expected_version
                or audit["event_name"] != expected_event):
            raise RuntimeError("V1 authorization audit did not match confirmation")
        after = self._capture_facts()
        before = intent["before"]
        self._verify_authorization_queue_effect(
            intent, "rule_disabled" if not enabled else None,
            fallback_event="unstarted_run_invalidated",
            expected_reason="rule_disabled",
        )

    def _verify_authorization_queue_effect(self, intent: dict[str, Any], event_name: str | None,
                                           fallback_event: str | None = None,
                                           expected_reason: str | None = None) -> None:
        before = intent["before"]["side_counts"]
        after = self._side_effect_counts()
        queued_ids = [str(item) for item in intent.get("queued_run_ids", [])]
        expected = dict(before)
        expected["automation_run_events"] = expected.get("automation_run_events", 0) + len(queued_ids)
        if after != expected:
            raise RuntimeError("authorization changed unexpected run/task facts")
        if event_name is None:
            if queued_ids:
                raise RuntimeError("an enable operation unexpectedly carried queued runs")
            return
        for run_id in queued_ids:
            row = self.service.run(run_id)
            events = self.service.run_events(run_id)
            activity = next((item for item in self.service.activities(limit=500)
                             if str(item.get("run_id")) == run_id), None)
            allowed_events = {event_name}
            if fallback_event:
                allowed_events.add(fallback_event)
            latest = events[-1] if events else None
            details = self._json_object(latest.get("details_json")) if latest else {}
            if (row is None or row.get("state") != "skipped" or activity is not None
                    or latest is None or latest["event_name"] not in allowed_events
                    or (expected_reason is not None and details.get("reason") != expected_reason)):
                raise RuntimeError("V1 did not safely terminate the queued run after authorization change")

    def _capture_manual_facts(self, rule_id: str) -> dict[str, Any]:
        """Read a bounded, transactionally consistent snapshot through read-only SQLite."""
        with self._readonly_connection() as connection:
            connection.execute("BEGIN")
            rule_row = connection.execute(
                "SELECT * FROM automation_rules WHERE rule_id=?", (str(rule_id),),
            ).fetchone()
            rule = self._decode_rule_snapshot(rule_row) if rule_row is not None else None
            settings = connection.execute(
                "SELECT enabled FROM automation_settings WHERE singleton_id=1"
            ).fetchone()
            all_runs = connection.execute(
                "SELECT run_id FROM automation_runs ORDER BY rowid LIMIT 5001"
            ).fetchall()
            if len(all_runs) > 5000:
                raise sqlite3.DataError("automation run evidence exceeds bounded snapshot")
            run_ids = sorted(str(row["run_id"]) for row in all_runs)
            queued = sorted(str(row[0]) for row in connection.execute(
                "SELECT run_id FROM automation_runs WHERE state='queued' ORDER BY rowid LIMIT 5001"
            ).fetchall())
            if len(queued) > 5000:
                raise sqlite3.DataError("automation queue exceeds bounded snapshot")
            active = sorted(str(row[0]) for row in connection.execute(
                "SELECT run_id FROM automation_runs WHERE state IN ('queued','claimed','running',"
                "'awaiting_confirmation','unknown') ORDER BY rowid LIMIT 5001"
            ).fetchall())
            if len(active) > 5000:
                raise sqlite3.DataError("active automation evidence exceeds bounded snapshot")
            counts = {}
            for table in (
                "automation_run_events", "automation_activities", "coordination_jobs",
                "coordination_decisions",
                "tasks", "task_events", "workspace_runs", "workflow_runs", "permission_audit",
            ):
                counts[table] = int(connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
            counts["automation_runs"] = len(run_ids)
            return {
                "rule": rule,
                "global_enabled": bool(settings and settings["enabled"]),
                "run_ids": run_ids,
                "queued_run_ids": queued,
                "active_run_ids": active,
                "external_counts": {key: value for key, value in counts.items()
                                    if key not in {"automation_run_events", "automation_activities", "automation_runs"}},
                "counts": counts,
            }

    def _read_manual_run_snapshot(self, pending: dict[str, Any]):
        before_ids = set(pending["before"]["run_ids"])
        with self._readonly_connection() as connection:
            connection.execute("BEGIN")
            rows = connection.execute(
                "SELECT * FROM automation_runs ORDER BY rowid LIMIT 5001"
            ).fetchall()
            if len(rows) > 5000:
                raise sqlite3.DataError("automation run evidence exceeds bounded recovery snapshot")
            candidates = []
            expected_definition = pending["definition"]
            for row in rows:
                if str(row["run_id"]) in before_ids:
                    continue
                evidence = self._json_object(row["trigger_evidence_json"])
                if (str(row["rule_id"]) == pending["rule_id"]
                        and int(row["rule_version"]) == int(pending["version"])
                        and str(row["trigger_kind"]) == "manual"
                        and str(row["action_type_v8"] or row["action_type"])
                        == expected_definition["action"]["type"]
                        and evidence == {"source": "user_interface"}):
                    candidates.append(str(row["run_id"]))
            run = None
            events: list[dict[str, Any]] = []
            activity = None
            if len(candidates) == 1:
                raw_run = connection.execute(
                    "SELECT * FROM automation_runs WHERE run_id=?", (candidates[0],),
                ).fetchone()
                run = dict(raw_run)
                run["action_type"] = str(run.get("action_type_v8") or run.get("action_type"))
                run["trigger_evidence"] = self._json_object(run.get("trigger_evidence_json"))
                run["result"] = self._json_object(run.get("result_json")) if run.get("result_json") else None
                events = [dict(row) for row in connection.execute(
                    "SELECT * FROM automation_run_events WHERE run_id=? ORDER BY event_id", (candidates[0],),
                ).fetchall()]
                job = connection.execute(
                    "SELECT * FROM coordination_jobs WHERE source_kind='automation' AND source_id=?",
                    (candidates[0],),
                ).fetchone()
                run["coordination_job"] = dict(job) if job is not None else None
                run["coordination_decisions"] = ([dict(item) for item in connection.execute(
                    "SELECT d.* FROM coordination_decisions d JOIN coordination_jobs j ON j.queue_id=d.queue_id "
                    "WHERE j.source_kind='automation' AND j.source_id=? ORDER BY d.decision_id",
                    (candidates[0],),
                ).fetchall()] if job is not None else [])
                raw_activity = connection.execute(
                    "SELECT * FROM automation_activities WHERE run_id=? ORDER BY activity_id", (candidates[0],),
                ).fetchall()
                if len(raw_activity) == 1:
                    activity = dict(raw_activity[0])
                    activity["payload"] = self._json_object(activity.get("payload_json"))
                elif raw_activity:
                    activity = {"duplicate_activity_count": len(raw_activity)}
            return candidates, run, events, activity

    def _verify_manual_request(self, pending: dict[str, Any], run_id: str) -> None:
        candidates, run, events, activity = self._read_manual_run_snapshot(pending)
        after = self._capture_manual_facts(pending["rule_id"])
        if candidates != [str(run_id)] or activity is not None:
            raise RuntimeError("manual request did not produce exactly one expected queued run")
        self._verify_manual_request_snapshot(pending, str(run_id), run, events, after)

    def _verify_manual_request_snapshot(self, pending: dict[str, Any], run_id: str,
                                        run: dict[str, Any] | None, events: list[dict[str, Any]],
                                        after: dict[str, Any]) -> None:
        before = pending["before"]
        if (run is None or run["state"] != "queued"
                or run["run_id"] != run_id or run["rule_id"] != pending["rule_id"]
                or int(run["rule_version"]) != int(pending["version"])
                or run["trigger_kind"] != "manual"
                or run["action_type"] != pending["definition"]["action"]["type"]
                or run["trigger_evidence"] != {"source": "user_interface"}
                or run.get("coordination_job") is None
                or run["coordination_job"].get("source_kind") != "automation"
                or run["coordination_job"].get("source_id") != run_id
                or run["coordination_job"].get("state") != "queued"
                or len(events) != 1 or events[0]["event_name"] != "manual_run_requested"
                or events[0]["previous_state"] is not None or events[0]["state"] != "queued"):
            raise RuntimeError("manual request, rule identity, or initial V1 event mismatch")
        added = sorted(set(after["run_ids"]) - set(before["run_ids"]))
        if (added != [run_id] or after["queued_run_ids"] != [run_id]
                or after["active_run_ids"] != [run_id]
                or after["global_enabled"] is not True
                or not self._external_counts_match_request(before["external_counts"], after["external_counts"])
                or after["counts"]["automation_runs"] != before["counts"]["automation_runs"] + 1
                or after["counts"]["automation_run_events"] != before["counts"]["automation_run_events"] + 1
                or after["counts"]["automation_activities"] != before["counts"]["automation_activities"]):
            raise RuntimeError("manual request changed unexpected database facts")

    def _verify_terminal_manual_run_from_store(self, pending: dict[str, Any], run_id: str) -> None:
        candidates, row, events, activity = self._read_manual_run_snapshot(pending)
        if candidates != [run_id]:
            raise RuntimeError("manual run identity is no longer unique against its prewrite anchor")
        self._verify_terminal_manual_run(pending, run_id, row, events, activity)

    def _verify_completed_manual_run(self, pending: dict[str, Any], run_id: str) -> None:
        self._verify_terminal_manual_run_from_store(pending, run_id)
        row = self.service.run(run_id)
        if row is None or row.get("state") != "completed":
            raise RuntimeError("manual run did not complete")

    def _verify_terminal_manual_run(self, pending: dict[str, Any], run_id: str,
                                    row: dict[str, Any] | None, events: list[dict[str, Any]],
                                    activity: dict[str, Any] | None) -> None:
        if (row is None or str(row["run_id"]) != run_id
                or str(row["rule_id"]) != pending["rule_id"]
                or int(row["rule_version"]) != int(pending["version"])
                or row["trigger_kind"] != "manual"
                or str(row["action_type"]) != pending["definition"]["action"]["type"]):
            raise RuntimeError("terminal run identity does not match confirmed manual request")
        names = [str(event["event_name"]) for event in events]
        if not names or names[0] != "manual_run_requested":
            raise RuntimeError("manual run event chain has no initial request fact")
        state = str(row["state"])
        job = row.get("coordination_job")
        if (job is None or job.get("source_kind") != "automation"
                or job.get("source_id") != run_id or job.get("state") != state):
            raise RuntimeError("V1 coordination queue fact does not match the automation run")
        decisions = row.get("coordination_decisions", [])
        if state == "completed":
            if names != ["manual_run_requested", "run_claimed", "action_started", "action_completed"]:
                raise RuntimeError("completed manual run event chain is inconsistent")
            if (activity is None or str(activity.get("activity_type"))
                    != pending["definition"]["action"]["type"]):
                raise RuntimeError("completed manual run has no matching V1 activity")
            if not any(item.get("decision") == "claimed"
                       and item.get("reason_code") == "priority_and_resource_admitted"
                       for item in decisions):
                raise RuntimeError("V1 coordination resource admission was not independently recorded")
            if pending["definition"]["action"]["type"] == "record_event":
                if (activity.get("title") != pending["definition"]["action"].get("title")
                        or activity.get("content") != pending["definition"]["action"].get("note")):
                    raise RuntimeError("local activity does not match the confirmed action")
            elif self._json_object(activity.get("payload_json")) != {"source": "local_health_history"}:
                raise RuntimeError("diagnostic summary did not identify its isolated history source")
        elif state == "skipped":
            if names[-1] not in {"v2_manual_dispatch_rejected", "claim_rejected_stale_rule",
                                 "claim_rejected_disabled_skill", "action_gate_rejected",
                                 "automation_globally_disabled", "rule_disabled", "rule_version_changed"}:
                raise RuntimeError("skipped manual run has no recognized V1 rejection event")
            if activity is not None:
                raise RuntimeError("rejected manual run unexpectedly created an activity")
            if names[-1] == "v2_manual_dispatch_rejected" and not any(
                item.get("decision") == "claimed" for item in decisions
            ):
                raise RuntimeError("dispatch rejection lacks the prior V1 queue admission fact")
        elif state == "failed":
            if names[-1] != "action_failed" or activity is not None:
                raise RuntimeError("failed manual run has inconsistent V1 event/activity facts")
        elif state in {"cancelled", "missed"}:
            if activity is not None:
                raise RuntimeError("non-executed terminal manual run unexpectedly created activity")
        else:
            raise RuntimeError("manual run is not in a verifiable terminal state")
        claimed_decisions = any(item.get("decision") == "claimed" for item in decisions)
        after = self._capture_manual_facts(pending["rule_id"])
        if not self._external_counts_match_request(
            pending["before"]["external_counts"], after["external_counts"],
            allow_claim=claimed_decisions,
        ):
            raise RuntimeError("manual local action changed an unapproved external or task table")
        expected_runs = pending["before"]["counts"]["automation_runs"] + 1
        if after["counts"]["automation_runs"] != expected_runs:
            raise RuntimeError("unexpected automation run count after manual action")
        if after["counts"]["automation_activities"] != (
            pending["before"]["counts"]["automation_activities"] + (1 if state == "completed" else 0)
        ):
            raise RuntimeError("automation activity count does not match verified terminal state")

    @staticmethod
    def _external_counts_match_request(before: dict[str, int], after: dict[str, int], *,
                                       allow_claim: bool = False) -> bool:
        expected = dict(before)
        expected["coordination_jobs"] = expected.get("coordination_jobs", 0) + 1
        decisions_before = expected.get("coordination_decisions", 0)
        decisions_after = after.get("coordination_decisions", decisions_before)
        if allow_claim:
            if decisions_after not in {decisions_before, decisions_before + 1}:
                return False
        elif decisions_after != decisions_before:
            return False
        return all(after.get(key) == expected.get(key) for key in expected
                   if key != "coordination_decisions")

    def _pending_intent_from_run(self, row: dict[str, Any]) -> dict[str, Any]:
        # Reconstructing the old authorization snapshot from a run row is unsafe.
        raise RuntimeError("original manual run confirmation facts are unavailable")

    @contextmanager
    def _readonly_connection(self):
        path = Path(self.store.database_path).resolve()
        connection = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=0.5)
        connection.row_factory = sqlite3.Row
        try:
            yield connection
        finally:
            connection.close()

    @staticmethod
    def _json_object(value: Any) -> dict[str, Any]:
        try:
            result = json.loads(str(value))
        except (TypeError, ValueError, json.JSONDecodeError):
            return {}
        return result if isinstance(result, dict) else {}

    @classmethod
    def _decode_rule_snapshot(cls, row: sqlite3.Row) -> dict[str, Any]:
        result = dict(row)
        result["definition"] = cls._json_object(result.get("definition_json"))
        result["authorization_scope"] = (
            cls._json_object(result.get("authorization_scope_json"))
            if result.get("authorization_scope_json") else None
        )
        return result

    @staticmethod
    def _display_state_code(state: str) -> str:
        return {
            "queued": "requested", "claimed": "running", "running": "running",
            "completed": "completed", "failed": "failed", "skipped": "skipped",
            "cancelled": "cancelled", "missed": "not_run", "unknown": "unknown",
            "awaiting_confirmation": "needs_review",
        }.get(state, "unknown")

    @staticmethod
    def _display_state_label(state: str) -> str:
        return {
            "queued": "等待资源准入", "claimed": "已领取", "running": "正在执行",
            "completed": "已完成（隔离本地动作）", "failed": "失败",
            "skipped": "已跳过", "cancelled": "已取消", "missed": "未执行",
            "unknown": "需要核查", "awaiting_confirmation": "等待确认",
        }.get(state, "未知状态")
