"""Small Tkinter center for local workflow definitions, runs, and approvals."""

from __future__ import annotations

import json
import tkinter as tk
from tkinter import messagebox, ttk
from typing import Callable

from .workflow import (
    WorkflowAuthorizationError,
    WorkflowService,
    WorkflowValidationError,
)
from .workflow_examples import (
    device_health_example,
    local_health_followup_example,
    workspace_review_example,
)
from .ui_copy import reason_label, safe_error_message, state_label
from .ui_preferences import create_scrolled_treeview

RUN_LABELS = {
    "queued": "等待处理", "running": "正在处理", "awaiting_approval": "等待确认",
    "completed": "已完成", "failed": "未完成", "cancelled": "已取消",
    "skipped": "已跳过", "unknown": "结果未知", "needs_review": "需要核实",
}
WORKFLOW_STEP_TITLES = {
    "device_status": "查看设备状态",
    "diagnostic_summary": "生成设备情况摘要",
    "workspace_check": "检查工作空间",
    "authorized_targets_check": "核对操作权限",
    "notification": "显示提醒",
    "record_event": "保存本地记录",
    "execution_summary": "生成本次操作摘要",
    "approval": "等待你确认操作计划",
    "workspace_launch": "按已确认的计划启动工作空间",
}

STEP_LABELS = {
    "pending": "等待执行", "claimed": "已开始处理", "running": "正在处理",
    "awaiting_approval": "等待你确认", "completed": "已完成", "failed": "未完成",
    "cancelled": "已取消", "skipped": "未执行", "unknown": "结果未知",
    "needs_review": "需要人工核实",
}


class WorkflowCenterWindow:
    """User-facing configuration and review UI; execution always uses WorkflowRunner."""

    def __init__(
        self, parent: tk.Misc, service: WorkflowService,
        submit_run: Callable[[str], object],
    ) -> None:
        self.service = service
        self.submit_run = submit_run
        self.window = tk.Toplevel(parent)
        self.window.title("本地工作流中心")
        self.window.geometry("1080x760")
        self.window.minsize(900, 620)
        self.window.transient(parent)
        self.window.protocol("WM_DELETE_WINDOW", self.close)
        self._workflow_ids: list[str] = []
        self._run_ids: list[str] = []
        self._approval_ids: list[str] = []
        self._closed = False
        self._compact_layout: bool | None = None
        self._advanced_details = tk.BooleanVar(value=False)
        self._build()
        self.window.bind("<Configure>", self._on_window_configure, add="+")
        self.refresh()
        self._poll_id = self.window.after(5000, self._poll)

    def _build(self) -> None:
        outer = ttk.Frame(self.window, padding=12, style="SB.TFrame")
        outer.pack(fill="both", expand=True)
        ttk.Label(outer, text="本地工作流中心", style="SB.PageTitle.TLabel").pack(anchor="w")
        ttk.Label(
            outer,
            text="只运行掌灯支持的步骤。涉及打开工作空间时，会先展示完整计划并请你确认权限。",
            wraplength=1000, style="SB.Subtitle.TLabel",
        ).pack(anchor="w", pady=(0, 4))
        ttk.Label(
            outer, text="配置并保存 → 预览计划 → 按需审批 → 查看执行记录",
            style="SB.Subtitle.TLabel",
        ).pack(anchor="w", pady=(0, 8))
        panes = ttk.Panedwindow(outer, orient="horizontal", style="SB.Paned.TPanedwindow")
        panes.pack(fill="both", expand=True)

        left = ttk.Frame(panes, padding=(0, 0, 8, 0), style="SB.TFrame")
        right = ttk.Frame(panes, style="SB.TFrame")
        panes.add(left, weight=1)
        panes.add(right, weight=2)
        workflow_section = ttk.LabelFrame(
            left, text="1 · 配置工作流", padding=8, style="SB.Card.TLabelframe",
        )
        workflow_section.pack(fill="both", expand=True)
        workflow_list_host = ttk.Frame(workflow_section, style="SB.CardInner.TFrame")
        workflow_list_host.pack(fill="both", expand=True, pady=(0, 5))
        self.workflow_list = tk.Listbox(workflow_list_host, activestyle="none", height=5)
        self.workflow_list_vscroll = ttk.Scrollbar(
            workflow_list_host, orient="vertical", command=self.workflow_list.yview,
        )
        self.workflow_list.configure(yscrollcommand=self.workflow_list_vscroll.set)
        self.workflow_list_vscroll.pack(side="right", fill="y")
        self.workflow_list.pack(side="left", fill="both", expand=True)
        self.workflow_empty_label = ttk.Label(
            workflow_list_host,
            text="暂无工作流。新建后可配置本地步骤。",
            style="SB.Subdued.TLabel", wraplength=360, justify="center",
        )
        self.workflow_empty_label.place(relx=0.5, rely=0.5, anchor="center")
        self.workflow_list.bind("<<ListboxSelect>>", self._render_workflow)
        workflow_detail_frame = ttk.Frame(workflow_section, style="SB.CardInner.TFrame")
        workflow_detail_frame.pack(fill="both", expand=True)
        self.workflow_detail = tk.Text(workflow_detail_frame, height=7, wrap="word", state="disabled")
        self.workflow_detail_vscroll = ttk.Scrollbar(
            workflow_detail_frame, orient="vertical", command=self.workflow_detail.yview,
        )
        self.workflow_detail.configure(yscrollcommand=self.workflow_detail_vscroll.set)
        self.workflow_detail_vscroll.pack(side="right", fill="y")
        self.workflow_detail.pack(side="left", fill="both", expand=True)
        controls = ttk.Frame(workflow_section, style="SB.CardInner.TFrame")
        controls.pack(fill="x", pady=(6, 0))
        edit_row = ttk.Frame(controls, style="SB.CardInner.TFrame")
        edit_row.pack(fill="x")
        for text, command in (
            ("新建", self.create), ("编辑", self.edit), ("复制", self.copy),
            ("启用 / 停用", self.toggle_enabled),
        ):
            ttk.Button(edit_row, text=text, command=command).pack(side="left", padx=(0, 3))
        action_row = ttk.Frame(controls, style="SB.CardInner.TFrame")
        action_row.pack(fill="x", pady=(4, 0))
        ttk.Button(
            action_row, text="预览并运行", command=self.start,
            style="SB.Primary.TButton",
        ).pack(side="left")
        ttk.Button(action_row, text="创建两个内置示例", command=self.create_demos).pack(
            side="left", padx=(6, 0),
        )
        ttk.Button(action_row, text="删除配置", command=self.delete).pack(side="right")

        self.approval_section = ttk.LabelFrame(
            right, text="2 · 待确认操作", padding=8, style="SB.Card.TLabelframe",
        )
        self.approval_section.pack(fill="x", expand=False)
        approval_list_host = ttk.Frame(self.approval_section, style="SB.CardInner.TFrame")
        approval_list_host.pack(fill="x", pady=(0, 3))
        self.approval_list = tk.Listbox(approval_list_host, activestyle="none", height=3)
        self.approval_list_vscroll = ttk.Scrollbar(
            approval_list_host, orient="vertical", command=self.approval_list.yview,
        )
        self.approval_list.configure(yscrollcommand=self.approval_list_vscroll.set)
        self.approval_list_vscroll.pack(side="right", fill="y")
        self.approval_list.pack(side="left", fill="x", expand=True)
        self.approval_empty_label = ttk.Label(
            approval_list_host, text="暂无待审批操作计划。", style="SB.Subdued.TLabel",
        )
        self.approval_empty_label.place(relx=0.5, rely=0.5, anchor="center")
        self.approval_list.bind("<<ListboxSelect>>", self._render_approval)
        approval_buttons = ttk.Frame(self.approval_section, style="SB.CardInner.TFrame")
        approval_buttons.pack(fill="x")
        ttk.Button(approval_buttons, text="查看完整计划", command=self.show_approval).pack(side="left")
        ttk.Button(
            approval_buttons, text="批准并继续", command=lambda: self.decide(True),
            style="SB.Primary.TButton",
        ).pack(side="left", padx=6)
        ttk.Button(approval_buttons, text="拒绝并停止", command=lambda: self.decide(False)).pack(side="left")
        approval_detail_frame = ttk.Frame(self.approval_section, style="SB.CardInner.TFrame")
        approval_detail_frame.pack(fill="x", expand=False, pady=(4, 0))
        self.approval_detail = tk.Text(approval_detail_frame, height=3, wrap="word", state="disabled")
        self.approval_detail_vscroll = ttk.Scrollbar(
            approval_detail_frame, orient="vertical", command=self.approval_detail.yview,
        )
        self.approval_detail.configure(yscrollcommand=self.approval_detail_vscroll.set)
        self.approval_detail_vscroll.pack(side="right", fill="y")
        self.approval_detail.pack(side="left", fill="x", expand=True)

        self.run_section = ttk.LabelFrame(
            right, text="3 · 执行记录", padding=8, style="SB.Card.TLabelframe",
        )
        self.run_section.pack(fill="both", expand=True, pady=(8, 0))
        run_list_host = ttk.Frame(self.run_section, style="SB.CardInner.TFrame")
        run_list_host.pack(fill="x", expand=False, pady=(0, 3))
        self.run_list, self.run_list_vscroll, self.run_list_hscroll = create_scrolled_treeview(
            run_list_host, columns=("created", "name", "version", "state", "progress"),
            show="headings", height=4, horizontal=True,
        )
        for key, title, width in (
            ("created", "开始时间", 140), ("name", "工作流", 180),
            ("version", "版本", 55), ("state", "状态", 90), ("progress", "进度", 140),
        ):
            self.run_list.heading(key, text=title)
            self.run_list.column(key, width=width, stretch=key in {"name", "progress"})
        self.run_empty_label = ttk.Label(
            run_list_host,
            text="暂无运行记录。完成审批并执行后，结果会保存在这里。",
            style="SB.Subdued.TLabel", wraplength=720, justify="center",
        )
        self.run_empty_label.place(relx=0.5, rely=0.62, anchor="center")
        self.run_list.bind("<<TreeviewSelect>>", self._render_run)
        run_buttons = ttk.Frame(self.run_section, style="SB.CardInner.TFrame")
        run_buttons.pack(fill="x", pady=(0, 4))
        ttk.Button(run_buttons, text="刷新状态", command=self.refresh).pack(side="left")
        ttk.Button(run_buttons, text="取消后续步骤", command=self.cancel_run).pack(side="left", padx=6)
        advanced_row = ttk.Frame(self.run_section, style="SB.CardInner.TFrame")
        advanced_row.pack(fill="x", pady=(0, 3))
        self._advanced_details_check = ttk.Checkbutton(
            advanced_row, text="显示详细运行记录（高级）", variable=self._advanced_details,
            command=lambda: (self._render_workflow(), self._render_run()),
        )
        self._advanced_details_check.pack(side="right")
        run_detail_frame = ttk.Frame(self.run_section, style="SB.CardInner.TFrame")
        run_detail_frame.pack(fill="x", expand=False)
        self.run_detail = tk.Text(run_detail_frame, height=5, wrap="word", state="disabled")
        self.run_detail_vscroll = ttk.Scrollbar(
            run_detail_frame, orient="vertical", command=self.run_detail.yview,
        )
        self.run_detail.configure(yscrollcommand=self.run_detail_vscroll.set)
        self.run_detail_vscroll.pack(side="right", fill="y")
        self.run_detail.pack(side="left", fill="x", expand=True)

    def _on_window_configure(self, event: tk.Event) -> None:
        if event.widget is not self.window:
            return
        compact = int(event.height) < 780
        if compact == self._compact_layout:
            return
        self._compact_layout = compact
        # Keep both the approval controls and execution details within the
        # visible work area on shorter Windows desktops.
        self.approval_list.configure(height=2 if compact else 3)
        self.approval_detail.configure(height=2 if compact else 3)
        self.run_list.configure(height=2 if compact else 4)
        self.run_detail.configure(height=2 if compact else 5)

    def refresh(self) -> None:
        if self._closed:
            return
        selected_workflow = self._selected_workflow_id()
        self._workflow_ids = []
        self.workflow_list.delete(0, tk.END)
        for row in self.service.list_workflows():
            self._workflow_ids.append(str(row["workflow_id"]))
            state = "已启用" if row["enabled"] and row["authorized_version"] == row["version"] else "已停用 / 未授权"
            self.workflow_list.insert(
                tk.END, f"{row['name']}｜v{row['version']}｜{state}｜{len(row['definition'].get('steps', []))} 步",
            )
        if self._workflow_ids:
            self.workflow_empty_label.place_forget()
        else:
            self.workflow_empty_label.place(relx=0.5, rely=0.5, anchor="center")
        if selected_workflow in self._workflow_ids:
            index = self._workflow_ids.index(selected_workflow)
        else:
            index = 0 if self._workflow_ids else None
        if index is not None:
            self.workflow_list.selection_clear(0, tk.END)
            self.workflow_list.selection_set(index)
            self._render_workflow()
        else:
            self._set_text(self.workflow_detail, "选择工作流后，这里显示步骤与当前启用状态。")

        selected_run = self._selected_run_id()
        self._run_ids = []
        for item in self.run_list.get_children():
            self.run_list.delete(item)
        for row in self.service.list_runs(limit=100):
            run_id = str(row["run_id"])
            self._run_ids.append(run_id)
            steps = self.service.run_steps(run_id)
            complete = sum(1 for step in steps if step["state"] == "completed")
            current = next((step for step in steps
                             if step["state"] in {"claimed", "running", "awaiting_approval"}), None)
            current_label = (
                WORKFLOW_STEP_TITLES.get(str(current.get("step_type")), "其他步骤")
                if current else None
            )
            progress = f"{complete}/{len(steps)}" + (f"｜{current_label}" if current_label else "")
            self.run_list.insert("", "end", iid=run_id, values=(
                row["created_at_utc"], row["workflow_name"], f"v{row['workflow_version']}",
                state_label(row["state"], RUN_LABELS), progress,
            ))
        if self._run_ids:
            self.run_empty_label.place_forget()
        else:
            self.run_empty_label.place(relx=0.5, rely=0.62, anchor="center")
        if selected_run in self._run_ids:
            self.run_list.selection_set(selected_run)
            self._render_run()
        elif self._run_ids:
            self.run_list.selection_set(self._run_ids[0])
            self._render_run()
        else:
            self._set_text(self.run_detail, "选择运行记录后，这里显示逐步状态和结果。")

        approvals = self.service.pending_approvals()
        selected_approval = self._selected_approval_id()
        self._approval_ids = []
        self.approval_list.delete(0, tk.END)
        for approval in approvals:
            self._approval_ids.append(str(approval["approval_id"]))
            target = approval["target"]
            self.approval_list.insert(
                tk.END,
                f"{approval['workflow_name']}｜{target.get('workspace_name', '目标未知')}｜到期 {approval['expires_at_utc']}",
            )
        if self._approval_ids:
            self.approval_empty_label.place_forget()
        else:
            self.approval_empty_label.place(relx=0.5, rely=0.5, anchor="center")
        if selected_approval in self._approval_ids:
            index = self._approval_ids.index(selected_approval)
        else:
            index = 0 if self._approval_ids else None
        if index is not None:
            self.approval_list.selection_set(index)
            self._render_approval()
        else:
            self._set_text(self.approval_detail, "选择待确认计划后，核对目标与操作内容。")

    def select_workflow_id(self, workflow_id: str) -> bool:
        """Select an existing workflow without previewing or starting a run."""
        index = next((i for i, item in enumerate(self._workflow_ids) if item == workflow_id), None)
        if index is None:
            messagebox.showwarning(
                "工作流已变化", "该工作流已删除或不可用；没有创建运行任务。", parent=self.window,
            )
            return False
        self.workflow_list.selection_clear(0, tk.END)
        self.workflow_list.selection_set(index)
        self.workflow_list.activate(index)
        self._render_workflow()
        return True

    def select_run_id(self, run_id: str) -> bool:
        """Focus an existing run without approving or advancing it."""
        if self._closed:
            return False
        self.refresh()
        if run_id not in self._run_ids:
            return False
        try:
            self.run_list.selection_set(run_id)
            self.run_list.focus(run_id)
            self._render_run()
        except tk.TclError:
            return False
        return True

    def _selected_workflow_id(self) -> str | None:
        selected = self.workflow_list.curselection()
        return self._workflow_ids[selected[0]] if selected and selected[0] < len(self._workflow_ids) else None

    def _selected_run_id(self) -> str | None:
        selected = self.run_list.selection()
        return str(selected[0]) if selected else None

    def _selected_approval_id(self) -> str | None:
        selected = self.approval_list.curselection()
        return self._approval_ids[selected[0]] if selected and selected[0] < len(self._approval_ids) else None

    def _render_workflow(self, _event: object = None) -> None:
        workflow_id = self._selected_workflow_id()
        row = self.service.get_workflow(workflow_id) if workflow_id else None
        if row is None:
            self._set_text(self.workflow_detail, "选择工作流后，这里显示步骤与当前启用状态。")
            return
        lines = [
            row["name"],
            f"说明：{row['description'] or '无'}",
            "步骤顺序：",
        ]
        for index, step in enumerate(row["definition"].get("steps", []), 1):
            step_name = WORKFLOW_STEP_TITLES.get(str(step.get("type")), "其他已保存步骤")
            lines.append(f"  {index}. {step_name}")
            if self._advanced_details.get():
                lines.append(f"     详细记录：{json.dumps(step, ensure_ascii=False, sort_keys=True)}")
        if self._advanced_details.get():
            lines.append(f"配置版本：v{row['version']}｜内部编号：{row['workflow_id']}")
            lines.append(f"当前授权版本：{row['authorized_version'] or '无'}")
        self._set_text(self.workflow_detail, "\n".join(lines))

    def _render_run(self, _event: object = None) -> None:
        run_id = self._selected_run_id()
        run = self.service.run(run_id) if run_id else None
        if run is None:
            self._set_text(self.run_detail, "选择运行记录后，这里显示逐步状态和结果。")
            return
        lines = [
            f"工作流：{run['workflow_name']}（版本 {run['workflow_version']}）",
            f"状态：{state_label(run['state'], RUN_LABELS)}",
            f"失败说明：{'本次未能完成；请查看详细运行记录。' if run['failure_reason'] and not self._advanced_details.get() else run['failure_reason'] or '无'}",
            "步骤：",
        ]
        for step in run["steps"]:
            lines.append(
                f"  {step['step_order'] + 1}. {WORKFLOW_STEP_TITLES.get(str(step['step_type']), '其他已保存步骤')}｜"
                f"{state_label(step['state'], STEP_LABELS)}"
            )
            if step.get("result"):
                lines.append("     结果已保存在本机。" if not self._advanced_details.get()
                             else f"     详细结果：{json.dumps(step['result'], ensure_ascii=False, sort_keys=True)}")
            if self._advanced_details.get():
                lines.append(f"     尝试次数：{step['attempt_count']}")
            if step.get("failure_reason"):
                lines.append("     本步骤未成功，详细原因见高级记录。" if not self._advanced_details.get()
                             else f"     详细原因：{step['failure_reason']}")
        activities = self.service.activities_for_run(str(run["run_id"]))
        if activities:
            lines.append("本地提醒与记录：")
            for activity in activities:
                lines.append(f"  {activity['title']}｜{activity['created_at_utc']}")
                lines.append(f"     {activity['content']}")
        self._set_text(self.run_detail, "\n".join(lines))

    def _render_approval(self, _event: object = None) -> None:
        approval_id = self._selected_approval_id()
        approval = next((item for item in self.service.pending_approvals()
                         if item["approval_id"] == approval_id), None)
        if approval is None:
            self._set_text(self.approval_detail, "选择待确认计划后，核对目标与操作内容。")
            return
        self._set_text(self.approval_detail, _approval_text(approval))

    def show_approval(self) -> None:
        approval_id = self._selected_approval_id()
        approval = next((item for item in self.service.pending_approvals()
                         if item["approval_id"] == approval_id), None)
        if approval is None:
            messagebox.showinfo("工作流审批", "当前没有待审批计划。", parent=self.window)
            return
        dialog = tk.Toplevel(self.window)
        dialog.title("完整工作流操作计划")
        dialog.geometry("760x600")
        body = ttk.Frame(dialog, padding=10, style="SB.TFrame")
        body.pack(fill="both", expand=True)
        text = tk.Text(body, wrap="word")
        vertical = ttk.Scrollbar(body, orient="vertical", command=text.yview)
        text.configure(yscrollcommand=vertical.set)
        vertical.pack(side="right", fill="y")
        text.pack(side="left", fill="both", expand=True)
        text.insert("1.0", _approval_text(approval))
        text.configure(state="disabled")

    def create(self) -> None:
        self._definition_dialog(None)

    def edit(self) -> None:
        workflow_id = self._selected_workflow_id()
        workflow = self.service.get_workflow(workflow_id) if workflow_id else None
        if workflow is None:
            messagebox.showinfo("工作流", "请先选择工作流。", parent=self.window)
            return
        self._definition_dialog(workflow)

    def _definition_dialog(self, workflow: dict | None) -> None:
        dialog = tk.Toplevel(self.window)
        dialog.title("新建工作流" if workflow is None else f"编辑工作流 v{workflow['version']}（生成新版本）")
        dialog.geometry("760x720")
        dialog.transient(self.window)
        frame = ttk.Frame(dialog, padding=10, style="SB.TFrame")
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(1, weight=1)
        ttk.Label(frame, text="名称").grid(row=0, column=0, sticky="w", pady=3)
        name = tk.StringVar(value=str(workflow["name"]) if workflow else "")
        ttk.Entry(frame, textvariable=name).grid(row=0, column=1, sticky="ew", pady=3)
        ttk.Label(frame, text="说明").grid(row=1, column=0, sticky="w", pady=3)
        description = tk.StringVar(value=str(workflow["description"]) if workflow else "")
        ttk.Entry(frame, textvariable=description).grid(row=1, column=1, sticky="ew", pady=3)
        # Simple presets make ordinary workflow creation possible without exposing JSON.
        # Existing/custom definitions remain unchanged unless explicitly edited.
        templates = {
            "设备健康巡查": device_health_example(),
            "健康巡查并记录": local_health_followup_example(),
        }
        keep_label = "保留当前步骤"
        selected = tk.StringVar(value=keep_label if workflow else "设备健康巡查")
        options = ([keep_label] if workflow else []) + list(templates)
        ttk.Label(frame, text="执行方案").grid(row=2, column=0, sticky="w", pady=(8, 4))
        template_combo = ttk.Combobox(frame, textvariable=selected, values=options, state="readonly")
        template_combo.grid(row=2, column=1, sticky="ew", pady=(8, 4))
        steps_summary = tk.StringVar()
        ttk.Label(frame, textvariable=steps_summary, wraplength=700, justify="left", style="SB.Subtitle.TLabel").grid(
            row=3, column=0, columnspan=2, sticky="w", pady=(6, 6),
        )
        technical_note = ttk.Label(
            frame, text="仅供需要自定义复杂步骤的人使用；保存前仍会检查步骤及权限。",
            wraplength=700, style="SB.Subtitle.TLabel",
        )
        technical_note.grid(row=4, column=0, columnspan=2, sticky="w")
        technical_note.grid_remove()
        definition_frame = ttk.Frame(frame, style="SB.CardInner.TFrame")
        definition_frame.grid(row=5, column=0, columnspan=2, sticky="nsew")
        definition_text = tk.Text(definition_frame, wrap="none", height=21)
        definition_vscroll = ttk.Scrollbar(
            definition_frame, orient="vertical", command=definition_text.yview,
        )
        definition_hscroll = ttk.Scrollbar(
            definition_frame, orient="horizontal", command=definition_text.xview,
        )
        definition_text.configure(
            yscrollcommand=definition_vscroll.set, xscrollcommand=definition_hscroll.set,
        )
        definition_vscroll.grid(row=0, column=1, sticky="ns")
        definition_hscroll.grid(row=1, column=0, sticky="ew")
        definition_text.grid(row=0, column=0, sticky="nsew")
        definition_frame.grid_rowconfigure(0, weight=1)
        definition_frame.grid_columnconfigure(0, weight=1)
        definition_frame.grid_remove()
        advanced_open = tk.BooleanVar(value=False)

        def current_definition() -> dict:
            if selected.get() == keep_label and workflow is not None:
                return workflow["definition"]
            return templates[selected.get()][2]

        def refresh_template(_event=None) -> None:
            definition = current_definition()
            step_titles = [WORKFLOW_STEP_TITLES.get(str(step.get("type")), "其他已保存步骤")
                           for step in definition.get("steps", [])]
            steps_summary.set("将按顺序完成：\n" + "\n".join(
                f"{index}. {label}" for index, label in enumerate(step_titles, 1)
            ))
            definition_text.delete("1.0", "end")
            definition_text.insert("1.0", json.dumps(definition, ensure_ascii=False, indent=2))
            if workflow is None:
                name_value, desc_value, _ = templates[selected.get()]
                name.set(name_value)
                description.set(desc_value)

        def toggle_advanced() -> None:
            advanced_open.set(not advanced_open.get())
            if advanced_open.get():
                technical_note.grid()
                definition_frame.grid()
                frame.rowconfigure(5, weight=1)
                advanced_button.configure(text="收起高级编辑")
            else:
                technical_note.grid_remove()
                definition_frame.grid_remove()
                frame.rowconfigure(5, weight=0)
                advanced_button.configure(text="高级编辑步骤…")

        template_combo.bind("<<ComboboxSelected>>", refresh_template)
        advanced_button = ttk.Button(frame, text="高级编辑步骤…", command=toggle_advanced)
        advanced_button.grid(row=6, column=0, columnspan=2, sticky="w", pady=(4, 4))
        refresh_template()

        buttons = ttk.Frame(frame)
        buttons.grid(row=7, column=0, columnspan=2, sticky="w", pady=(8, 0))

        def save() -> None:
            try:
                parsed = (json.loads(definition_text.get("1.0", "end-1c"))
                          if advanced_open.get() else current_definition())
                if workflow is None:
                    self.service.create_workflow(name.get(), description.get(), parsed)
                else:
                    self.service.update_workflow(
                        str(workflow["workflow_id"]), int(workflow["version"]),
                        name.get(), description.get(), parsed,
                    )
            except (json.JSONDecodeError, WorkflowValidationError, WorkflowAuthorizationError, ValueError) as exc:
                messagebox.showerror("工作流未保存", safe_error_message("工作流", exc), parent=dialog)
                return
            dialog.destroy()
            self.refresh()

        ttk.Button(buttons, text="保存（新建 / 新版本均保持停用）", command=save).pack(side="left")
        ttk.Button(buttons, text="取消", command=dialog.destroy).pack(side="left", padx=6)

    def copy(self) -> None:
        workflow_id = self._selected_workflow_id()
        if not workflow_id:
            return
        try:
            copied = self.service.copy_workflow(workflow_id)
            self.refresh()
            if copied in self._workflow_ids:
                self.workflow_list.selection_set(self._workflow_ids.index(copied))
                self._render_workflow()
        except (ValueError, WorkflowAuthorizationError) as exc:
            messagebox.showerror("复制失败", safe_error_message("工作流", exc), parent=self.window)

    def create_demos(self) -> None:
        existing = {str(row["name"]) for row in self.service.list_workflows()}
        created: list[str] = []
        for factory in (device_health_example, local_health_followup_example):
            name, description, definition = factory()
            if name not in existing:
                self.service.create_workflow(name, description, definition)
                created.append(name)
        workspaces = self.service.store.connection.execute(
            "SELECT workspace_id FROM workspaces WHERE enabled = 1 ORDER BY name COLLATE NOCASE, workspace_id LIMIT 1"
        ).fetchone()
        if workspaces is not None:
            name, description, definition = workspace_review_example(str(workspaces["workspace_id"]))
            if name not in existing:
                self.service.create_workflow(name, description, definition)
                created.append(name)
        self.refresh()
        messagebox.showinfo(
            "内置工作流示例",
            "已创建并保持停用：\n" + ("\n".join(created) if created else "这些示例已经存在。")
            + ("\n包含工作空间审批示例。" if workspaces is not None else "\n配置并授权工作空间后，可另建工作空间审批示例。"),
            parent=self.window,
        )

    def toggle_enabled(self) -> None:
        workflow_id = self._selected_workflow_id()
        row = self.service.get_workflow(workflow_id) if workflow_id else None
        if row is None:
            return
        enable = not (bool(row["enabled"]) and row["authorized_version"] == row["version"])
        prompt = (
            f"启用并确认工作流 v{row['version']}？执行前仍会逐步检查权限，工作空间启动还需审批。"
            if enable else "停用该工作流？尚未开始的步骤和待审批计划会停止；已经进入执行区间的当前步骤可安全收尾，后续步骤会停止。"
        )
        if not messagebox.askyesno("确认工作流状态", prompt, parent=self.window):
            return
        try:
            self.service.set_workflow_enabled(
                str(row["workflow_id"]), enable, int(row["version"]), user_confirmed=True,
            )
            self.refresh()
        except (ValueError, WorkflowAuthorizationError) as exc:
            messagebox.showerror("状态未变更", safe_error_message("工作流状态", exc), parent=self.window)

    def delete(self) -> None:
        workflow_id = self._selected_workflow_id()
        row = self.service.get_workflow(workflow_id) if workflow_id else None
        if row is None:
            return
        if not messagebox.askyesno(
            "删除工作流配置", "删除配置并保留所有版本和运行历史？", parent=self.window,
        ):
            return
        try:
            self.service.delete_workflow(
                str(row["workflow_id"]), int(row["version"]), user_confirmed=True,
            )
            self.refresh()
        except (ValueError, WorkflowAuthorizationError) as exc:
            messagebox.showerror("删除失败", safe_error_message("工作流配置", exc), parent=self.window)

    def start(self, *, expected_version: int | None = None) -> str | None:
        workflow_id = self._selected_workflow_id()
        row = self.service.get_workflow(workflow_id) if workflow_id else None
        if row is None:
            messagebox.showinfo("工作流运行", "请先选择一个工作流。", parent=self.window)
            return None
        if expected_version is not None and int(row["version"]) != expected_version:
            messagebox.showwarning(
                "工作流已变化",
                "所选工作流在命令检索后已修改。没有创建运行任务；请重新查看完整计划后再启动。",
                parent=self.window,
            )
            self.refresh()
            return None
        preview = "\n".join(
            _workflow_step_summary(self.service, index, step)
            for index, step in enumerate(row["definition"]["steps"], 1)
        )
        if not messagebox.askyesno(
            "确认启动工作流", f"启动 {row['name']}？\n\n执行计划：\n{preview}\n\n"
            "涉及具体应用或目录时，仍会再次显示目标并请求相应确认。",
            parent=self.window,
        ):
            return None
        try:
            run_id = self.service.start_run(
                str(row["workflow_id"]), expected_version=int(row["version"]), user_confirmed=True,
            )
            self.submit_run(run_id)
            self.refresh()
            return run_id
        except (ValueError, WorkflowAuthorizationError) as exc:
            messagebox.showerror("无法启动工作流", safe_error_message("工作流", exc), parent=self.window)
            return None

    def cancel_run(self) -> None:
        run_id = self._selected_run_id()
        if not run_id:
            return
        if not messagebox.askyesno(
            "取消后续步骤", "停止后续尚未执行的步骤？当前已经进入执行区间的单项可能先完成。",
            parent=self.window,
        ):
            return
        try:
            state = self.service.cancel(run_id)
            label = state_label(state, RUN_LABELS)
            if state in {"unknown", "needs_review"}:
                messagebox.showwarning(
                    "工作流状态需要核实",
                    f"取消请求已处理，但当前结果为“{label}”。请检查运行记录；未核实前不要再次启动。",
                    parent=self.window,
                )
            else:
                messagebox.showinfo(
                    "工作流", f"当前状态：{label}。涉及中的单项可能已完成；后续步骤会按现有取消规则处理。",
                    parent=self.window,
                )
            self.refresh()
        except (ValueError, WorkflowAuthorizationError) as exc:
            messagebox.showerror("无法取消", safe_error_message("取消请求", exc, uncertain=True), parent=self.window)

    def decide(self, approved: bool) -> None:
        approval_id = self._selected_approval_id()
        if not approval_id:
            messagebox.showinfo("工作流审批", "请先选择待审批计划。", parent=self.window)
            return
        approval = next((item for item in self.service.pending_approvals()
                         if item["approval_id"] == approval_id), None)
        if approval is None:
            self.refresh()
            return
        title = "批准并继续" if approved else "拒绝并停止"
        if not messagebox.askyesno(title, _approval_text(approval), parent=self.window):
            return
        try:
            run_id = self.service.decide_approval(approval_id, approved=approved)
            if approved:
                self.submit_run(run_id)
            self.refresh()
        except (ValueError, WorkflowAuthorizationError) as exc:
            messagebox.showerror("审批未提交", safe_error_message("审批", exc, uncertain=True), parent=self.window)
            self.refresh()

    def _poll(self) -> None:
        self._poll_id = None
        if self._closed:
            return
        self.refresh()
        try:
            self._poll_id = self.window.after(5000, self._poll)
        except tk.TclError:
            self._poll_id = None

    def close(self) -> None:
        self._closed = True
        if getattr(self, "_poll_id", None) is not None:
            try:
                self.window.after_cancel(self._poll_id)
            except tk.TclError:
                pass
        self.window.destroy()

    @staticmethod
    def _set_text(widget: tk.Text, value: str) -> None:
        widget.configure(state="normal")
        widget.delete("1.0", tk.END)
        widget.insert("1.0", value)
        widget.configure(state="disabled")


def _workflow_step_summary(service: WorkflowService, index: int, step: dict) -> str:
    kind = str(step.get("type", ""))
    title = WORKFLOW_STEP_TITLES.get(kind, "其他已保存步骤")
    lines = [f"{index}. {title}"]
    if kind in {"workspace_check", "authorized_targets_check", "workspace_launch", "approval"}:
        workspace_id = step.get("workspace_id")
        store = getattr(service, "store", None)
        try:
            workspace = store.workspace(str(workspace_id)) if workspace_id and store is not None else None
        except Exception:
            workspace = None
        lines.append(f"   工作空间：{workspace['name'] if workspace else '当前无法核对'}")
    if kind == "approval" and step.get("prompt"):
        lines.append(f"   确认提示：{step['prompt']}")
    elif kind == "notification":
        if step.get("title"):
            lines.append(f"   提醒标题：{step['title']}")
        if step.get("message"):
            lines.append(f"   提醒内容：{step['message']}")
    elif kind == "record_event":
        if step.get("title"):
            lines.append(f"   记录标题：{step['title']}")
        if step.get("note"):
            lines.append(f"   记录内容：{step['note']}")
    elif kind not in WORKFLOW_STEP_TITLES:
        lines.append("   此步骤类型当前无法识别；工作流服务仍会按原规则复核。")
    return "\n".join(lines)


def _approval_text(approval: dict) -> str:
    target = approval["target"]
    permission_labels = {
        "application.launch": "启动已登记应用",
        "filesystem.search": "搜索已授权目录",
        "filesystem.rename": "按已确认计划重命名",
        "filesystem.open_directory": "打开已授权目录",
        "workspace.launch": "打开已确认的工作空间",
        "desktop.window.switch": "切换已确认的窗口",
    }
    permissions = [
        permission_labels.get(str(item), "其他已授权操作")
        for item in approval["required_permissions"]
    ]
    lines = [
        f"工作流：{approval['workflow_name']}",
        f"到期时间：{approval['expires_at_utc']}",
        f"需要确认的操作：{', '.join(permissions) or '请查看下面的具体计划'}",
        f"操作：{'打开工作空间' if target.get('operation') == 'workspace.launch' else '启动已登记应用' if target.get('operation') == 'application.launch' else '请核对下方具体计划'}",
        f"工作空间：{target.get('workspace_name', '未知工作空间')}",
        f"设备状态：{'正常' if target.get('device_state') == 'normal' else '检测到严重异常' if target.get('device_state') == 'severe' else '未知，无法判定'}",
    ]
    if target.get("device_warning"):
        lines.append(f"设备提醒：{reason_label(target['device_warning'])}")
    if target.get("prompt"):
        lines.append(f"审批提示：{target['prompt']}")
    lines.append("逐项计划：")
    for item in target.get("items", []):
        lines.append(
            f"  {item.get('item_index', 0) + 1}. "
            f"{'应用' if item.get('target_type') == 'application' else '目录' if item.get('target_type') == 'directory' else '其他目标'}｜"
            f"{item.get('display_name')}｜{item.get('target_path')}｜"
            f"{state_label(item.get('state'), {'ready': '可执行，仍会再次核对', 'blocked': '暂不可执行', 'unknown': '状态未知'})}"
        )
    lines.append("批准只消费一次本计划；底层应用与目录权限仍会在执行前复核。")
    return "\n".join(lines)


def _demo_definition() -> dict:
    return device_health_example()[2]

