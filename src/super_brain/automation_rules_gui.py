"""Chinese management window for reviewed local automation rules."""

from __future__ import annotations

import json
import tkinter as tk
from concurrent.futures import Future
from datetime import datetime, timedelta
from tkinter import messagebox, ttk
from typing import Any

from .automation import WorkspaceLaunchPreview, WorkspaceService
from .automation_rules import (
    AutomationRuleRuntime,
    AutomationRuleService,
    RuleAuthorizationError,
    RuleValidationError,
    _local_epoch,
    local_timezone_label,
)
from .launcher import ApplicationLauncher
from .tasking import TaskService
from .ui_copy import event_label, reason_label, safe_error_message, state_label
from .ui_preferences import create_scrolled_treeview


TRIGGER_LABELS = {"手动": "manual", "本机时间": "schedule", "设备状态事件": "device_event"}
SCHEDULE_LABELS = {"一次": "once", "每日": "daily", "每周": "weekly"}
DEVICE_EVENT_LABELS = {
    "持续严重异常开始": "severe_anomaly_started",
    "异常规则状态解除": "severe_anomaly_ended",
    "已验证的供电变化": "power_changed",
}
ACTION_LABELS = {
    "界面提醒": "notification",
    "保存本地事件": "record_event",
    "只读诊断摘要": "diagnostic_summary",
    "工作空间待确认请求": "workspace_confirmation",
    "启动指定工作流": "start_workflow",
}
RUN_LABELS = {
    "queued": "等待处理", "claimed": "已开始处理", "running": "正在处理",
    "awaiting_confirmation": "等待你确认", "completed": "已完成",
    "failed": "未完成", "cancelled": "已取消", "skipped": "已跳过",
    "missed": "错过未补执行", "unknown": "结果未知",
}


class AutomationRulesWindow:
    """Rules UI. Submitted work is detached safely on close; it is never replayed."""

    def __init__(
        self, parent: tk.Misc, rules: AutomationRuleService, runtime: AutomationRuleRuntime,
        tasks: TaskService, launcher: ApplicationLauncher, executor,
    ) -> None:
        self.parent = parent
        self.rules = rules
        self.runtime = runtime
        self.tasks = tasks
        self.launcher = launcher
        self.executor = executor
        self.workspaces = WorkspaceService(tasks)
        self.window = tk.Toplevel(parent)
        self.window.title("自动化规则中心｜本地离线")
        self.window.geometry("1120x790")
        self.window.minsize(900, 650)
        self.window.transient(parent)
        self.window.protocol("WM_DELETE_WINDOW", self.close)
        self._rule_ids: list[str] = []
        self._run_ids: list[str] = []
        self._activity_rows: list[dict[str, Any]] = []
        self._active_future: Future | None = None
        self._active_run_id: str | None = None
        self._poll_id: str | None = None
        self._refresh_id: str | None = None
        self._closed = False
        self.status_var = tk.StringVar(value="规则默认停用；启用时会单独确认本规则范围。")
        self._advanced_details = tk.BooleanVar(value=False)
        self._build()
        self.refresh()
        self._schedule_refresh()

    def _build(self) -> None:
        outer = ttk.Frame(self.window, padding=10, style="SB.TFrame")
        outer.pack(fill="both", expand=True)
        ttk.Label(outer, text="自动化规则中心", style="SB.PageTitle.TLabel").pack(anchor="w")
        header = ttk.Frame(outer, style="SB.TFrame")
        header.pack(fill="x", pady=(0, 8))
        self.global_button = ttk.Button(header, command=self.toggle_global)
        self.global_button.pack(side="left")
        ttk.Checkbutton(
            header, text="显示详细记录（高级）", variable=self._advanced_details,
            command=self._refresh_selected_details,
        ).pack(side="right")
        ttk.Label(
            header,
            text=f"时间使用本机时区：{local_timezone_label()}。程序关闭期间错过的日程只记录，不补执行。",
            wraplength=850, style="SB.Subtitle.TLabel",
        ).pack(side="left", padx=(10, 0))

        self.tabs = ttk.Notebook(outer)
        self.tabs.pack(fill="both", expand=True)
        self.rules_tab = ttk.Frame(self.tabs, padding=8, style="SB.TFrame")
        self.runs_tab = ttk.Frame(self.tabs, padding=8, style="SB.TFrame")
        self.activity_tab = ttk.Frame(self.tabs, padding=8, style="SB.TFrame")
        self.tabs.add(self.rules_tab, text="规则管理")
        self.tabs.add(self.runs_tab, text="执行历史")
        self.tabs.add(self.activity_tab, text="提醒与待确认请求")
        self._build_rules_tab()
        self._build_runs_tab()
        self._build_activity_tab()
        ttk.Label(
            outer, textvariable=self.status_var, wraplength=1080, style="SB.Subtitle.TLabel",
        ).pack(anchor="w", pady=(8, 0))

    def _build_rules_tab(self) -> None:
        pane = ttk.Panedwindow(self.rules_tab, orient="vertical", style="SB.Paned.TPanedwindow")
        pane.pack(fill="both", expand=True)
        top = ttk.Frame(pane, style="SB.CardInner.TFrame")
        bottom = ttk.Frame(pane, style="SB.CardInner.TFrame")
        pane.add(top, weight=3)
        pane.add(bottom, weight=2)
        columns = ("enabled", "version", "name", "trigger", "action", "authorization", "next")
        self.rule_tree, self.rule_tree_vscroll, self.rule_tree_hscroll = create_scrolled_treeview(
            top, columns=columns, show="headings", height=10, horizontal=True,
        )
        headers = {
            "enabled": ("状态", 72), "version": ("版本", 56), "name": ("规则名称", 160),
            "trigger": ("触发条件", 145), "action": ("动作", 150),
            "authorization": ("授权", 110), "next": ("预计下次触发", 220),
        }
        for column in columns:
            title, width = headers[column]
            self.rule_tree.heading(column, text=title)
            self.rule_tree.column(column, width=width, stretch=column in {"name", "next"})
        self.rule_tree.bind("<<TreeviewSelect>>", self._show_rule_detail)

        buttons = ttk.Frame(top, style="SB.CardInner.TFrame")
        buttons.pack(fill="x", pady=(5, 4))
        for label, command in (
            ("新建", self.create_rule), ("编辑", self.edit_rule),
            ("启用 / 授权", self.toggle_selected_rule), ("删除配置", self.delete_rule),
            ("立即运行", self.run_now), ("刷新", self.refresh),
        ):
            ttk.Button(buttons, text=label, command=command).pack(side="left", padx=(0, 5))

        self.rule_detail = tk.Text(bottom, height=8, wrap="word", state="disabled")
        self.rule_detail_vscroll = ttk.Scrollbar(bottom, orient="vertical", command=self.rule_detail.yview)
        self.rule_detail.configure(yscrollcommand=self.rule_detail_vscroll.set)
        self.rule_detail_vscroll.pack(side="right", fill="y")
        self.rule_detail.pack(side="left", fill="both", expand=True)

    def _build_runs_tab(self) -> None:
        pane = ttk.Panedwindow(self.runs_tab, orient="horizontal", style="SB.Paned.TPanedwindow")
        pane.pack(fill="both", expand=True)
        left = ttk.Frame(pane, style="SB.CardInner.TFrame")
        right = ttk.Frame(pane, style="SB.CardInner.TFrame")
        pane.add(left, weight=2)
        pane.add(right, weight=3)
        self.run_tree, self.run_tree_vscroll, self.run_tree_hscroll = create_scrolled_treeview(
            left, columns=("time", "rule", "trigger", "state"), show="headings", height=18,
        )
        for key, title, width in (
            ("time", "触发时间", 160), ("rule", "规则", 150), ("trigger", "来源", 85),
            ("state", "状态", 120),
        ):
            self.run_tree.heading(key, text=title)
            self.run_tree.column(key, width=width, stretch=key == "rule")
        self.run_tree.bind("<<TreeviewSelect>>", self._show_run_detail)
        self.run_detail = tk.Text(right, wrap="word", state="disabled")
        self.run_detail_vscroll = ttk.Scrollbar(right, orient="vertical", command=self.run_detail.yview)
        self.run_detail.configure(yscrollcommand=self.run_detail_vscroll.set)
        self.run_detail_vscroll.pack(side="right", fill="y")
        self.run_detail.pack(side="left", fill="both", expand=True)

    def _build_activity_tab(self) -> None:
        pane = ttk.Panedwindow(self.activity_tab, orient="horizontal", style="SB.Paned.TPanedwindow")
        pane.pack(fill="both", expand=True)
        left = ttk.Frame(pane, style="SB.CardInner.TFrame")
        right = ttk.Frame(pane, style="SB.CardInner.TFrame")
        pane.add(left, weight=2)
        pane.add(right, weight=3)
        self.activity_tree, self.activity_tree_vscroll, self.activity_tree_hscroll = create_scrolled_treeview(
            left, columns=("time", "type", "title", "state"), show="headings", height=18,
        )
        for key, title, width in (
            ("time", "时间", 150), ("type", "类型", 130), ("title", "标题", 180),
            ("state", "处理状态", 110),
        ):
            self.activity_tree.heading(key, text=title)
            self.activity_tree.column(key, width=width, stretch=key == "title")
        self.activity_tree.bind("<<TreeviewSelect>>", self._show_activity_detail)
        self.activity_detail = tk.Text(right, wrap="word", state="disabled")
        self.activity_detail_vscroll = ttk.Scrollbar(right, orient="vertical", command=self.activity_detail.yview)
        self.activity_detail.configure(yscrollcommand=self.activity_detail_vscroll.set)
        self.activity_detail_vscroll.pack(side="right", fill="y")
        self.activity_detail.pack(side="left", fill="both", expand=True)
        buttons = ttk.Frame(self.activity_tab, style="SB.TFrame")
        buttons.pack(fill="x", pady=(6, 0))
        ttk.Button(buttons, text="审查并启动工作空间…", command=self.review_workspace_request).pack(side="left")
        ttk.Button(buttons, text="标记已读", command=self.acknowledge_activity).pack(side="left", padx=6)

    def refresh(self) -> None:
        if self._closed:
            return
        global_enabled = self.rules.global_enabled()
        self.global_button.configure(text="关闭自动化功能" if global_enabled else "开启自动化功能")
        self._rule_ids.clear()
        for item in self.rule_tree.get_children():
            self.rule_tree.delete(item)
        rules = self.rules.list_rules()
        selected_id = self._selected_rule_id()
        for row in rules:
            rule_id = str(row["rule_id"])
            self._rule_ids.append(rule_id)
            definition = row["definition"]
            trigger = _trigger_label(definition)
            action = _action_label(definition)
            authorized = bool(row["enabled"]) and row["authorized_version"] == row["version"]
            next_text = self._next_occurrence_text(row)
            self.rule_tree.insert("", "end", iid=rule_id, values=(
                "启用" if row["enabled"] else "停用", f"v{row['version']}", row["name"],
                trigger, action, "已授权" if authorized else "需确认", next_text,
            ))
        if selected_id in self._rule_ids:
            self.rule_tree.selection_set(selected_id)
            self._show_rule_detail()
        elif self._rule_ids:
            self.rule_tree.selection_set(self._rule_ids[0])
            self._show_rule_detail()
        else:
            self._set_text(self.rule_detail, "暂无规则。创建后仍需逐条启用和确认授权范围。")
        self._refresh_runs()
        self._refresh_activities()

    def _schedule_refresh(self) -> None:
        if self._closed or self._refresh_id is not None:
            return
        self._refresh_id = self.window.after(2500, self._refresh_timer)

    def _refresh_timer(self) -> None:
        self._refresh_id = None
        self.refresh()
        self._schedule_refresh()

    def _refresh_selected_details(self) -> None:
        self._show_rule_detail()
        self._show_run_detail()
        self._show_activity_detail()

    def _selected_rule_id(self) -> str | None:
        selection = self.rule_tree.selection()
        return str(selection[0]) if selection else None

    def _next_occurrence_text(self, rule: dict[str, Any]) -> str:
        rule_id = str(rule["rule_id"])
        due = self.rules.next_local_occurrence(rule_id)
        if due is not None:
            return _format_local_epoch(due)
        trigger = rule.get("definition", {}).get("trigger", {})
        if trigger.get("type") == "schedule" and trigger.get("schedule_kind") == "once":
            cursor = self.rules.store.connection.execute(
                "SELECT last_occurrence_key FROM automation_schedule_state WHERE rule_id = ?",
                (rule_id,),
            ).fetchone()
            if cursor is not None and cursor["last_occurrence_key"] is not None:
                return "已执行 / 已错过"
            try:
                target = datetime.strptime(str(trigger["local_datetime"]), "%Y-%m-%dT%H:%M")
                if _local_epoch(target) is None:
                    return f"{target:%Y-%m-%d %H:%M}（DST 时间不存在，将记错过）"
                if target <= datetime.now():
                    return "已过计划时间；不补执行"
            except (KeyError, TypeError, ValueError):
                return "时间定义无效"
        return "无 / 需手动或设备事件"

    def _selected_run_id(self) -> str | None:
        selection = self.run_tree.selection()
        if not selection:
            return None
        index = self.run_tree.index(selection[0])
        return self._run_ids[index] if index < len(self._run_ids) else None

    def _selected_activity(self) -> dict[str, Any] | None:
        selection = self.activity_tree.selection()
        if not selection:
            return None
        index = self.activity_tree.index(selection[0])
        return self._activity_rows[index] if index < len(self._activity_rows) else None

    def _show_rule_detail(self, _event: object = None) -> None:
        rule_id = self._selected_rule_id()
        rule = self.rules.get_rule(rule_id) if rule_id else None
        if rule is None:
            return
        definition = rule["definition"]
        scope = rule.get("authorization_scope")
        action_text = _action_description(definition.get("action", {}))
        lines = [
            rule["name"],
            f"说明：{rule['description'] or '无'}",
            f"触发条件：{_trigger_description(definition)}",
            f"操作：{action_text}",
            f"运行间隔：至少间隔 {rule['cooldown_seconds']} 秒",
            f"规则授权：{'已授权' if rule['enabled'] and rule['authorized_version'] == rule['version'] else '未授权或已撤销'}",
            "权限范围：仅限本地规则；不会直接授予应用或目录权限。",
            f"预计下次触发：{self._next_occurrence_text(rule)}",
            "工作空间请求仍须逐次预览和确认；底层权限会再次核对。",
        ]
        if self._advanced_details.get():
            lines.extend((
                f"规则编号：{rule['rule_id']}｜版本：{rule['version']}",
                f"详细授权范围：{json.dumps(scope, ensure_ascii=False, sort_keys=True) if scope else '无记录'}",
                f"并发处理设置：{definition.get('concurrency', {}).get('policy', 'unknown')}",
            ))
        self._set_text(self.rule_detail, "\n".join(lines))

    def _refresh_runs(self) -> None:
        self._run_ids.clear()
        for item in self.run_tree.get_children():
            self.run_tree.delete(item)
        for run in self.rules.list_runs(limit=100):
            self._run_ids.append(str(run["run_id"]))
            self.run_tree.insert("", "end", iid=run["run_id"], values=(
                run["triggered_at_utc"], run["rule_name"],
                {"manual": "手动", "schedule": "按计划", "device_event": "设备状态变化"}.get(
                    str(run["trigger_kind"]), "其他来源",
                ),
                state_label(run["state"], RUN_LABELS),
            ))

    def select_run_id(self, run_id: str) -> bool:
        """Open the read-only history tab and select an existing automation run."""
        if self._closed or not isinstance(run_id, str) or len(run_id) > 64:
            return False
        self.refresh()
        if run_id not in self._run_ids:
            return False
        self.tabs.select(self.runs_tab)
        self.run_tree.selection_set(run_id)
        self.run_tree.focus(run_id)
        self._show_run_detail()
        return True

    def select_activity_id(self, activity_id: str) -> bool:
        """Open the existing activity tab without approving or acknowledging it."""
        if self._closed or not isinstance(activity_id, str) or len(activity_id) > 20:
            return False
        self.refresh()
        iid = next((str(row["activity_id"]) for row in self._activity_rows
                    if str(row["activity_id"]) == activity_id), None)
        if iid is None:
            return False
        self.tabs.select(self.activity_tab)
        self.activity_tree.selection_set(iid)
        self.activity_tree.focus(iid)
        self._show_activity_detail()
        return True

    def _show_run_detail(self, _event: object = None) -> None:
        run_id = self._selected_run_id()
        run = self.rules.run(run_id) if run_id else None
        if run is None:
            return
        events = self.rules.run_events(run_id)
        lines = [
            f"规则：{run['rule_name']}",
            f"触发时间：{run['triggered_at_utc']}",
            f"触发方式：{'手动' if run['trigger_kind'] == 'manual' else '按计划' if run['trigger_kind'] == 'schedule' else '设备状态变化' if run['trigger_kind'] == 'device_event' else '其他来源'}",
            f"当前状态：{state_label(run['state'], RUN_LABELS)}",
            f"操作：{'界面提醒' if run['action_type'] == 'notification' else '保存本地记录' if run['action_type'] == 'record_event' else '查看设备情况摘要' if run['action_type'] == 'diagnostic_summary' else '工作空间待确认请求' if run['action_type'] == 'workspace_confirmation' else '启动工作流' if run['action_type'] == 'start_workflow' else '其他已保存操作'}",
            f"计划时间：{run['scheduled_for_utc'] or '不适用'}",
        ]
        if run.get("failure_reason"):
            lines.append(
                "本次操作未完成；请检查下方状态记录。" if not self._advanced_details.get()
                else f"详细失败类别：{run['failure_reason']}"
            )
        if events:
            lines.append("状态记录：")
            lines.extend(
                f"  {event['occurred_at_utc']}｜{event_label(event['event_name'])}｜"
                f"{state_label(event['state'], RUN_LABELS)}"
                for event in events
            )
        if self._advanced_details.get():
            lines.extend((
                f"运行编号：{run['run_id']}｜规则版本：{run['rule_version']}",
                f"触发证据：{json.dumps(run['trigger_evidence'], ensure_ascii=False, sort_keys=True)}",
                "详细状态记录：",
            ))
            lines.extend(
                f"  {event['occurred_at_utc']}｜{event['event_name']}｜{event['state']}｜{event['details_json']}"
                for event in events
            )
        self._set_text(self.run_detail, "\n".join(lines))

    def _refresh_activities(self) -> None:
        self._activity_rows = self.rules.activities(limit=100)
        for item in self.activity_tree.get_children():
            self.activity_tree.delete(item)
        for row in self._activity_rows:
            run = self.rules.run(str(row["run_id"]))
            pending = bool(run and run["state"] == "awaiting_confirmation")
            type_label = {
                "notification": "界面提醒", "record_event": "本地事件",
                "diagnostic_summary": "诊断摘要", "workspace_confirmation": "工作空间请求",
            }.get(str(row["activity_type"]), "其他本地提醒")
            self.activity_tree.insert("", "end", iid=str(row["activity_id"]), values=(
                row["created_at_utc"], type_label, row["title"],
                "待确认" if pending else "未读" if row["acknowledged_at_utc"] is None else "已读",
            ))
        if self._activity_rows and not self.activity_tree.selection():
            self.activity_tree.selection_set(str(self._activity_rows[0]["activity_id"]))
            self._show_activity_detail()

    def _show_activity_detail(self, _event: object = None) -> None:
        row = self._selected_activity()
        if row is None:
            return
        run = self.rules.run(str(row["run_id"]))
        state = state_label(run["state"], RUN_LABELS) if run else "状态未知"
        detail = f"{row['title']}\n\n{row['content']}\n\n当前状态：{state}"
        if self._advanced_details.get():
            detail += f"\n运行编号：{row['run_id']}｜活动编号：{row['activity_id']}"
        self._set_text(self.activity_detail, detail)

    def create_rule(self) -> None:
        self._rule_dialog(None)

    def edit_rule(self) -> None:
        rule_id = self._selected_rule_id()
        rule = self.rules.get_rule(rule_id) if rule_id else None
        if rule is None:
            messagebox.showinfo("自动化规则", "请先选择一条规则。", parent=self.window)
            return
        self._rule_dialog(rule)

    def _rule_dialog(self, rule: dict[str, Any] | None) -> None:
        dialog = tk.Toplevel(self.window)
        dialog.title("编辑规则并创建新版本" if rule else "新建自动化规则")
        dialog.geometry("720x760")
        dialog.minsize(650, 700)
        dialog.transient(self.window)
        frame = ttk.Frame(dialog, padding=12)
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(1, weight=1)
        variables: dict[str, tk.StringVar] = {}

        def row(label: str, key: str, value: str = "") -> ttk.Entry:
            ttk.Label(frame, text=label).grid(row=len(variables), column=0, sticky="w", pady=3)
            variable = tk.StringVar(value=value)
            variables[key] = variable
            entry = ttk.Entry(frame, textvariable=variable)
            entry.grid(row=len(variables) - 1, column=1, sticky="ew", pady=3)
            return entry

        def choice(label: str, key: str, values: list[str], value: str) -> None:
            ttk.Label(frame, text=label).grid(row=len(variables), column=0, sticky="w", pady=3)
            variable = tk.StringVar(value=value)
            variables[key] = variable
            box = ttk.Combobox(frame, textvariable=variable, values=values, state="readonly")
            box.grid(row=len(variables) - 1, column=1, sticky="ew", pady=3)

        definition = rule["definition"] if rule else {
            "trigger": {"type": "manual"},
            "action": {"type": "notification", "title": "掌灯提醒", "message": ""},
            "concurrency": {"policy": "skip", "cooldown_seconds": 0},
        }
        trigger = definition.get("trigger", {})
        action = definition.get("action", {})
        concurrency = definition.get("concurrency", {})
        row("规则名称", "name", str(rule["name"]) if rule else "")
        row("说明", "description", str(rule["description"]) if rule else "")
        choice("触发类型", "trigger_type", list(TRIGGER_LABELS), _reverse(TRIGGER_LABELS, trigger.get("type"), "手动"))
        choice("时间类型", "schedule_kind", list(SCHEDULE_LABELS), _reverse(SCHEDULE_LABELS, trigger.get("schedule_kind"), "每日"))
        default_datetime = (datetime.now() + timedelta(days=1)).replace(second=0, microsecond=0).strftime("%Y-%m-%d %H:%M")
        row("一次性本地时间", "local_datetime", str(trigger.get("local_datetime", default_datetime.replace(" ", "T"))).replace("T", " "))
        row("每日 / 每周时间", "local_time", str(trigger.get("local_time", "09:00")))
        row("每周日期（0=周一…6=周日）", "weekdays", ",".join(map(str, trigger.get("weekdays", [0, 1, 2, 3, 4]))))
        choice("设备事件", "device_event", list(DEVICE_EVENT_LABELS), _reverse(DEVICE_EVENT_LABELS, trigger.get("event"), "持续严重异常开始"))
        choice("执行动作", "action_type", list(ACTION_LABELS), _reverse(ACTION_LABELS, action.get("type"), "界面提醒"))
        row("动作标题", "action_title", str(action.get("title", "掌灯提醒")))
        row("提醒 / 记录内容", "action_content", str(action.get("message", action.get("note", ""))))
        workspace_rows = [row for row in self.tasks.store.workspaces() if bool(row["enabled"])]
        workspace_map = {f"{row['name']} · {row['workspace_id']}": str(row["workspace_id"]) for row in workspace_rows}
        workspace_label = next((label for label, wid in workspace_map.items()
                                if wid == action.get("workspace_id")), "")
        choice("待确认工作空间", "workspace", list(workspace_map) or ["（没有已启用工作空间）"], workspace_label)
        workflow_rows = self.tasks.store.connection.execute(
            """SELECT workflow_id, name, version FROM workflows
               WHERE enabled = 1 AND authorized_version = version AND deleted_at_utc IS NULL
               ORDER BY name COLLATE NOCASE, workflow_id"""
        ).fetchall()
        workflow_map = {
            f"{row['name']} · v{row['version']} · {row['workflow_id']}": (
                str(row["workflow_id"]), int(row["version"])
            )
            for row in workflow_rows
        }
        workflow_label = next((
            label for label, (workflow_id, version) in workflow_map.items()
            if workflow_id == action.get("workflow_id") and version == action.get("workflow_version")
        ), "")
        choice("已启用工作流", "workflow", list(workflow_map) or ["（没有可用的已授权工作流）"], workflow_label)
        choice("重复任务处理", "concurrency", ["跳过重复", "最多等待一项"],
               "跳过重复" if concurrency.get("policy", "skip") == "skip" else "最多排队一个")
        row("冷却秒数（0 至 86400）", "cooldown", str(concurrency.get("cooldown_seconds", 0)))
        ttk.Label(
            frame,
            text="规则只接受结构化字段，不执行代码或命令。编辑会创建新版本并撤销旧授权；新版本须再次确认。",
            wraplength=680,
        ).grid(row=len(variables), column=0, columnspan=2, sticky="w", pady=(8, 12))
        buttons = ttk.Frame(frame)
        buttons.grid(row=len(variables) + 1, column=0, columnspan=2, sticky="ew")

        def save() -> None:
            try:
                trigger_id = TRIGGER_LABELS[variables["trigger_type"].get()]
                if trigger_id == "manual":
                    trigger_data = {"type": "manual"}
                elif trigger_id == "schedule":
                    kind = SCHEDULE_LABELS[variables["schedule_kind"].get()]
                    if kind == "once":
                        trigger_data = {"type": "schedule", "schedule_kind": "once",
                                        "local_datetime": variables["local_datetime"].get().strip().replace(" ", "T"),
                                        "timezone": "local"}
                    elif kind == "daily":
                        trigger_data = {"type": "schedule", "schedule_kind": "daily",
                                        "local_time": variables["local_time"].get().strip(), "timezone": "local"}
                    else:
                        weekdays = [int(part.strip()) for part in variables["weekdays"].get().split(",") if part.strip()]
                        trigger_data = {"type": "schedule", "schedule_kind": "weekly",
                                        "local_time": variables["local_time"].get().strip(),
                                        "weekdays": weekdays, "timezone": "local"}
                else:
                    trigger_data = {"type": "device_event",
                                    "event": DEVICE_EVENT_LABELS[variables["device_event"].get()]}
                action_id = ACTION_LABELS[variables["action_type"].get()]
                if action_id in {"notification", "record_event"}:
                    field = "message" if action_id == "notification" else "note"
                    action_data = {"type": action_id, "title": variables["action_title"].get(),
                                   field: variables["action_content"].get()}
                elif action_id == "workspace_confirmation":
                    selected_workspace = variables["workspace"].get()
                    if selected_workspace not in workspace_map:
                        raise RuleValidationError("请选择一个已启用的工作空间")
                    action_data = {"type": action_id, "workspace_id": workspace_map[selected_workspace]}
                elif action_id == "start_workflow":
                    selected_workflow = variables["workflow"].get()
                    if selected_workflow not in workflow_map:
                        raise RuleValidationError("请选择一个已启用且版本已确认的工作流")
                    workflow_id, workflow_version = workflow_map[selected_workflow]
                    action_data = {"type": action_id, "workflow_id": workflow_id,
                                   "workflow_version": workflow_version}
                else:
                    action_data = {"type": action_id}
                concurrency_data = {
                    "policy": "skip" if variables["concurrency"].get() == "跳过重复" else "queue_one",
                    "cooldown_seconds": int(variables["cooldown"].get()),
                }
                definition_data = {"trigger": trigger_data, "action": action_data,
                                   "concurrency": concurrency_data}
                name = variables["name"].get()
                description = variables["description"].get()
                if rule is None:
                    self.rules.create_rule(name, description, definition_data)
                else:
                    self.rules.update_rule(
                        str(rule["rule_id"]), int(rule["version"]), name, description, definition_data,
                    )
                self.runtime.refresh()
                dialog.destroy()
                self.refresh()
                if rule is not None:
                    messagebox.showinfo(
                        "规则版本已更新", "旧版本授权已撤销。请重新选择规则并确认新版本授权。",
                        parent=self.window,
                    )
            except (RuleValidationError, RuleAuthorizationError, ValueError, OSError) as exc:
                messagebox.showerror("规则未保存", safe_error_message("规则", exc), parent=dialog)

        ttk.Button(buttons, text="保存（新建保持停用）", command=save).pack(side="left")
        ttk.Button(buttons, text="取消", command=dialog.destroy).pack(side="left", padx=6)

    def toggle_global(self) -> None:
        desired = not self.rules.global_enabled()
        message = (
            "关闭后不再领取新自动化动作；尚未开始的排队与工作空间请求会被跳过或取消。"
            "已经进入动作执行区间的本地动作会完成。"
            if not desired else "开启自动化中心；逐条规则仍须单独启用并授权。"
        )
        if not messagebox.askyesno("自动化总开关", message, parent=self.window):
            return
        try:
            self.rules.set_global_enabled(desired, user_confirmed=True)
            self.runtime.refresh()
            self.refresh()
        except Exception as exc:
            messagebox.showerror("总开关未变更", safe_error_message("自动化设置", exc), parent=self.window)

    def toggle_selected_rule(self) -> None:
        rule_id = self._selected_rule_id()
        rule = self.rules.get_rule(rule_id) if rule_id else None
        if rule is None:
            messagebox.showinfo("规则授权", "请先选择一条规则。", parent=self.window)
            return
        enabled = not bool(rule["enabled"])
        if enabled:
            scope = {
                "规则类型": "本地自动化规则",
                "触发条件": _trigger_description(rule["definition"]),
                "动作": _action_description(rule["definition"].get("action", {})),
                "权限": "规则授权不等于应用或目录权限；每次工作空间操作仍会逐项预览并再次核对授权。",
            }
            prompt = "启用并授权此规则？\n\n" + "\n".join(f"{key}：{value}" for key, value in scope.items())
        else:
            prompt = "停用并撤销当前版本授权？尚未开始的任务会停止；已进入动作区间的单项会按审计边界完成。"
        if not messagebox.askyesno("确认规则授权", prompt, parent=self.window):
            return
        try:
            self.rules.set_rule_enabled(
                rule_id, enabled, int(rule["version"]), user_confirmed=True,
            )
            self.runtime.refresh()
            self.refresh()
        except Exception as exc:
            messagebox.showerror("规则状态未变更", safe_error_message("规则状态", exc), parent=self.window)

    def delete_rule(self) -> None:
        rule_id = self._selected_rule_id()
        rule = self.rules.get_rule(rule_id) if rule_id else None
        if rule is None:
            messagebox.showinfo("删除规则", "请先选择一条规则。", parent=self.window)
            return
        if not messagebox.askyesno(
            "删除规则配置", "删除配置并撤销其后续运行？既有运行记录和活动不会删除。",
            parent=self.window,
        ):
            return
        try:
            self.rules.delete_rule(rule_id, int(rule["version"]), user_confirmed=True)
            self.runtime.refresh()
            self.refresh()
        except Exception as exc:
            messagebox.showerror("规则未删除", safe_error_message("规则", exc), parent=self.window)

    def run_now(self) -> None:
        rule_id = self._selected_rule_id()
        if not rule_id:
            messagebox.showinfo("手动运行", "请先选择一条规则。", parent=self.window)
            return
        try:
            run_id = self.rules.request_manual_run(rule_id)
            self.runtime.refresh()
            self.status_var.set("本次请求已提交，正在处理；结果会保存在本机记录中。")
            self.refresh()
        except Exception as exc:
            messagebox.showerror("规则未运行", safe_error_message("规则运行", exc), parent=self.window)

    def _show_workspace_plan(self, preview: WorkspaceLaunchPreview, automation_run_id: str) -> None:
        dialog = tk.Toplevel(self.window)
        dialog.title(f"复核自动化请求：{preview.workspace_name}")
        dialog.geometry("820x570")
        dialog.transient(self.window)
        frame = ttk.Frame(dialog, padding=10)
        frame.pack(fill="both", expand=True)
        ttk.Label(
            frame,
            text="规则只创建了待确认请求。以下是当前真实目标；逐项授权和启动状态仍由原工作空间服务处理。",
            wraplength=780,
        ).pack(anchor="w")
        text = tk.Text(frame, wrap="word", height=21)
        text.pack(fill="both", expand=True, pady=6)
        device_state = {"normal": "正常", "healthy": "正常", "severe": "检测到严重异常", "unknown": "未知，无法判定"}.get(str(preview.device_state), "未知，无法判定")
        lines = [f"工作空间：{preview.workspace_name}", f"设备状态：{device_state}"]
        if preview.device_warning:
            lines.append(f"设备提醒：{reason_label(preview.device_warning)}")
        for item in preview.items:
            lines.extend((
                f"\n{item.item_index + 1}. {'应用' if item.target_type == 'application' else '目录'}｜{item.display_name}",
                f"目标：{item.target_path}",
                f"状态：{'可执行，执行时仍会复核' if item.state == 'ready' else '未执行：' + reason_label(item.result_detail, fallback='目标状态或授权需要核实')}",
            ))
        text.insert("1.0", "\n".join(lines))
        text.configure(state="disabled")
        buttons = ttk.Frame(frame)
        buttons.pack(fill="x")

        def decline() -> None:
            try:
                self.workspaces.approve_launch(preview, user_confirmed=False)
                self.rules.resolve_workspace_request(automation_run_id, accepted=False)
            except Exception:
                pass
            dialog.destroy()
            self.refresh()

        def confirm() -> None:
            request = None
            if self._active_future is not None and not self._active_future.done():
                messagebox.showinfo(
                    "工作空间仍在执行", "当前已有一个工作空间任务正在处理，完成前不能再提交新的任务。",
                    parent=dialog,
                )
                return
            try:
                action = self.rules.authorize_workspace_confirmation(automation_run_id)
                if action is None:
                    self.workspaces.approve_launch(preview, user_confirmed=False)
                    dialog.destroy()
                    self.refresh()
                    messagebox.showwarning(
                        "规则授权已撤销", "规则或底层技能状态已变化；没有启动工作空间。",
                        parent=self.window,
                    )
                    return
                if action["workspace_id"] != preview.workspace_id:
                    raise RuleAuthorizationError("请求目标在预览后发生变化")
                request = self.workspaces.approve_launch(preview, user_confirmed=True)
                if request is None:
                    self.rules.fail_workspace_request(automation_run_id, "authorization_failed")
                    dialog.destroy()
                    self.refresh()
                    return
                # Persist the accepted automation request before the asynchronous
                # worker can begin an application or directory action.
                self.rules.resolve_workspace_request(
                    automation_run_id, accepted=True, workspace_run_id=request.run_id,
                )
                future = self.executor.submit(
                    self.workspaces.execute_launch_request,
                    request, self.launcher, self.workspaces.cancel_event(request.run_id),
                )
                self._active_future = future
                self._active_run_id = automation_run_id
                self._schedule_future_poll()
                self.status_var.set("本次工作空间计划已完成两次确认，正在逐项处理并记录结果。")
            except Exception as exc:
                if request is not None:
                    try:
                        self.tasks.cancel_task(request.task_id)
                    except Exception:
                        pass
                try:
                    self.rules.fail_workspace_request(automation_run_id, "request_submission_failed")
                except Exception:
                    pass
                messagebox.showerror("工作空间未启动", safe_error_message("工作空间", exc, uncertain=request is not None), parent=dialog)
            dialog.destroy()
            self.refresh()

        ttk.Button(buttons, text="确认本次完整计划", command=confirm).pack(side="left")
        ttk.Button(buttons, text="取消", command=decline).pack(side="left", padx=6)

    def review_workspace_request(self) -> None:
        activity = self._selected_activity()
        if activity is None or activity["activity_type"] != "workspace_confirmation":
            messagebox.showinfo("工作空间请求", "请选择一个工作空间待确认请求。", parent=self.window)
            return
        run_id = str(activity["run_id"])
        run = self.rules.run(run_id)
        if run is None or run["state"] != "awaiting_confirmation":
            messagebox.showinfo("工作空间请求", "此请求已处理或已撤销。", parent=self.window)
            self.refresh()
            return
        rule = self.rules.get_rule(str(run["rule_id"]))
        if (rule is None or not bool(rule["enabled"])
                or int(rule["version"]) != int(run["rule_version"])):
            messagebox.showwarning("规则已变化", "原规则已停用或修改；该请求不能继续。", parent=self.window)
            self.refresh()
            return
        workspace_id = str(rule["definition"].get("action", {}).get("workspace_id", ""))
        try:
            preview = self.workspaces.prepare_launch(workspace_id)
        except Exception as exc:
            messagebox.showerror("不能生成工作空间计划", safe_error_message("工作空间预览", exc), parent=self.window)
            return
        self._show_workspace_plan(preview, run_id)

    def acknowledge_activity(self) -> None:
        row = self._selected_activity()
        if row is None:
            return
        run = self.rules.run(str(row["run_id"]))
        if run is not None and run["state"] == "awaiting_confirmation":
            messagebox.showinfo("待确认请求", "请先处理请求或停用规则；不能把待确认请求直接标成已读。", parent=self.window)
            return
        self.rules.acknowledge_activity(int(row["activity_id"]))
        self.refresh()

    def _schedule_future_poll(self) -> None:
        if not self._closed and self._poll_id is None and self._active_future is not None:
            self._poll_id = self.window.after(120, self._poll_future)

    def _poll_future(self) -> None:
        self._poll_id = None
        future = self._active_future
        if future is None or self._closed:
            return
        if not future.done():
            self._schedule_future_poll()
            return
        run_id = self._active_run_id
        self._active_future = None
        self._active_run_id = None
        try:
            result = future.result()
            self.status_var.set(f"工作空间任务已结束：{state_label(result.get('state'), RUN_LABELS)}；逐项记录已保存。")
        except Exception as exc:
            self.status_var.set(safe_error_message("工作空间任务结果", exc, uncertain=True))
        self.refresh()

    @staticmethod
    def _set_text(widget: tk.Text, value: str) -> None:
        widget.configure(state="normal")
        widget.delete("1.0", tk.END)
        widget.insert("1.0", value)
        widget.configure(state="disabled")

    def close_from_app(self) -> None:
        self.close()

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        for callback_id in (self._poll_id, self._refresh_id):
            if callback_id is not None:
                try:
                    self.window.after_cancel(callback_id)
                except tk.TclError:
                    pass
        self._poll_id = self._refresh_id = None
        # Any submitted workspace operation is already authorized once and
        # tracked by the application's executor; closing this view cannot replay it.
        self._active_future = None
        try:
            if self.window.winfo_exists():
                self.window.destroy()
        except tk.TclError:
            pass


def _reverse(mapping: dict[str, str], value: Any, fallback: str) -> str:
    return next((label for label, key in mapping.items() if key == value), fallback)


def _trigger_label(definition: dict[str, Any]) -> str:
    trigger = definition.get("trigger", {})
    if trigger.get("type") == "schedule":
        return f"本机时间 · {SCHEDULE_LABELS.get(trigger.get('schedule_kind'), '未知')}"
    if trigger.get("type") == "device_event":
        return f"设备事件 · {_reverse(DEVICE_EVENT_LABELS, trigger.get('event'), '未知')}"
    return "用户手动"


def _trigger_description(definition: dict[str, Any]) -> str:
    trigger = definition.get("trigger", {})
    if trigger.get("type") == "manual":
        return "用户在规则中心主动点击立即运行"
    if trigger.get("type") == "schedule":
        kind = trigger.get("schedule_kind")
        if kind == "once":
            return f"一次性本机时间 {trigger.get('local_datetime', '无效')}（本机时区）"
        if kind == "daily":
            return f"每天 {trigger.get('local_time', '无效')}（本机时区）"
        if kind == "weekly":
            weekdays = trigger.get("weekdays", [])
            labels = ("周一", "周二", "周三", "周四", "周五", "周六", "周日")
            days = "、".join(labels[day] for day in weekdays if type(day) is int and 0 <= day < 7)
            return f"每周 {days or '日期无效'} {trigger.get('local_time', '无效')}（本机时区）"
    if trigger.get("type") == "device_event":
        return "监测事件：" + _reverse(DEVICE_EVENT_LABELS, trigger.get("event"), "状态未知")
    return "触发定义无效"


def _action_label(definition: dict[str, Any]) -> str:
    return _reverse(ACTION_LABELS, definition.get("action", {}).get("type"), "未知动作")


def _action_description(action: dict[str, Any]) -> str:
    label = _reverse(ACTION_LABELS, action.get("type"), "未知动作")
    if action.get("type") == "workspace_confirmation":
        return f"{label}（工作空间 {action.get('workspace_id', '未知')}；不直接启动）"
    if action.get("type") == "start_workflow":
        return (f"{label}（工作流 {action.get('workflow_id', '未知')} v{action.get('workflow_version', '未知')}；"
                "只创建版本固定的持久运行）")
    if action.get("type") == "notification":
        return f"{label}：{action.get('title', '')}；内容：{action.get('message', '')}"
    if action.get("type") == "record_event":
        return f"{label}：{action.get('title', '')}；内容：{action.get('note', '')}"
    if action.get("type") == "diagnostic_summary":
        return f"{label}（只读本地健康历史，并在规则中心保存摘要）"
    return label


def _format_local_epoch(epoch: float | None) -> str:
    if epoch is None:
        return "—"
    return datetime.fromtimestamp(epoch).astimezone().strftime("%Y-%m-%d %H:%M %Z")

