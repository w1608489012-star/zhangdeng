"""User-requested, non-blocking local diagnostic and daily brief window."""

from __future__ import annotations

import tkinter as tk
from concurrent.futures import Future
from tkinter import ttk
from typing import Callable

from .insights import DailyBrief, DiagnosticExplanation, InsightCancelled, LocalInsightService


class LocalInsightWindow:
    def __init__(
        self, parent: tk.Misc, service: LocalInsightService, executor,
        open_trends: Callable[[], None], open_health: Callable[[], None],
        open_coordination: Callable[[], None], open_workflows: Callable[[], None],
        *, on_close: Callable[[], None] | None = None,
    ) -> None:
        self.service = service
        self.executor = executor
        self.open_trends = open_trends
        self.open_health = open_health
        self.open_coordination = open_coordination
        self.open_workflows = open_workflows
        self.on_close = on_close
        self.window = tk.Toplevel(parent)
        self.window.title("设备诊断说明与今日简报")
        self.window.geometry("850x650")
        self.window.minsize(700, 500)
        self.window.transient(parent)
        self.window.protocol("WM_DELETE_WINDOW", self.close)
        self.closed = False
        self.future: Future | None = None
        self.cancel_event = None
        self.poll_id: str | None = None
        self._build()
        self.refresh_brief()

    def _build(self) -> None:
        outer = ttk.Frame(self.window, padding=12, style="SB.TFrame")
        outer.pack(fill="both", expand=True)
        ttk.Label(outer, text="设备诊断说明与今日简报", style="SB.PageTitle.TLabel").pack(anchor="w")
        ttk.Label(
            outer,
            text=("只读读取本地采样、事件和状态数量。此窗口不会发出系统提醒、启动任务、"
                  "修改配置或保存摘要正文。"),
            wraplength=800, style="SB.Subtitle.TLabel",
        ).pack(anchor="w", pady=(3, 8))
        controls = ttk.Frame(outer, style="SB.TFrame")
        controls.pack(fill="x", pady=(0, 8))
        ttk.Button(
            controls, text="更新今日简报", command=self.refresh_brief, style="SB.Primary.TButton",
        ).pack(side="left")
        ttk.Button(controls, text="生成设备诊断说明", command=self.explain_device).pack(side="left", padx=6)
        ttk.Button(controls, text="历史趋势", command=self.open_trends).pack(side="left", padx=6)
        ttk.Button(controls, text="健康记录", command=self.open_health).pack(side="left", padx=6)
        ttk.Button(controls, text="任务协调", command=self.open_coordination).pack(side="left", padx=6)
        ttk.Button(controls, text="工作流审批", command=self.open_workflows).pack(side="left", padx=6)
        self.status_var = tk.StringVar(value="正在读取简报…")
        ttk.Label(outer, textvariable=self.status_var, style="SB.Subtitle.TLabel").pack(anchor="w", pady=(0, 5))
        self.entry_actions = ttk.Frame(outer, style="SB.TFrame")
        self.entry_actions.pack(fill="x", pady=(0, 5))
        frame = ttk.Frame(outer, style="SB.CardInner.TFrame")
        frame.pack(fill="both", expand=True)
        self.output = tk.Text(frame, wrap="word", state="disabled")
        scroll = ttk.Scrollbar(frame, orient="vertical", command=self.output.yview)
        self.output.configure(yscrollcommand=scroll.set)
        self.output.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self._set_text("本地数据读取后会显示在这里；没有记录时会显示明确的空状态。")

    def refresh_brief(self) -> None:
        self._submit(self.service.today_brief, "正在读取本地状态与当前关注事项…")

    def explain_device(self) -> None:
        self._submit(self.service.explain_device, "正在核对最新采样与既有候选事件…")

    def _submit(self, method, status: str) -> None:
        if self.closed or self.future is not None:
            return
        import threading
        self.cancel_event = threading.Event()
        self.status_var.set(status)
        try:
            self.future = self.executor.submit(method, self.cancel_event)
        except RuntimeError:
            self.future = None
            self.cancel_event = None
            self.status_var.set("后台执行器已关闭；没有启动任务或修改数据。")
            return
        self._schedule_poll()

    def _schedule_poll(self) -> None:
        if self.closed or self.poll_id is not None:
            return
        try:
            self.poll_id = self.window.after(80, self._poll)
        except tk.TclError:
            self.poll_id = None

    def _poll(self) -> None:
        self.poll_id = None
        if self.closed:
            return
        future = self.future
        if future is None:
            return
        if not future.done():
            self._schedule_poll()
            return
        self.future = None
        self.cancel_event = None
        try:
            result = future.result()
        except InsightCancelled:
            self.status_var.set("读取已取消；没有执行操作。")
            return
        except Exception:
            self.status_var.set("读取失败；当前状态未知，没有执行操作。")
            self._set_text("数据暂不可判定。请稍后刷新或打开原有设备记录模块查看。")
            return
        if isinstance(result, DailyBrief):
            self._render_brief(result)
        elif isinstance(result, DiagnosticExplanation):
            self._render_explanation(result)
        else:
            self.status_var.set("返回状态未知；没有执行操作。")
            self._set_text("无法识别本次只读摘要结果。")

    def _render_brief(self, brief: DailyBrief) -> None:
        self.status_var.set({
            "available": f"简报已读取｜{brief.generated_at_local}",
            "partial": f"简报部分可读｜{brief.generated_at_local}",
            "unknown": f"简报状态未知｜{brief.generated_at_local}",
        }.get(brief.state, "简报状态未知"))
        lines = ["今日简报 · 当前已记录事项", ""]
        if brief.items:
            for index, item in enumerate(brief.items, 1):
                lines.extend((f"{index}. {item.title}（{item.category}）", item.summary))
                if item.timestamp_utc:
                    lines.append(f"   来源时间（UTC）：{item.timestamp_utc}")
                if item.source_id:
                    lines.append(f"   本地记录标识：{item.source_id}")
                lines.append(f"   查看入口：{self._entry_label(item.entry_point)}")
                lines.append("")
        else:
            lines.append("当前没有列出的待关注事项。请结合以下来源可读性说明理解结果。")
            lines.append("")
        if brief.unavailable_reason:
            lines.extend(("读取状态：", brief.unavailable_reason, ""))
        if brief.notices:
            lines.append("说明：")
            lines.extend(f"• {notice}" for notice in brief.notices)
        self._set_text("\n".join(lines))
        self._render_entry_actions(brief.items)

    def _render_entry_actions(self, items) -> None:
        frame = getattr(self, "entry_actions", None)
        if frame is None:
            return
        try:
            for child in frame.winfo_children():
                child.destroy()
        except tk.TclError:
            return
        routes = {
            "device_trends": ("打开历史趋势", self.open_trends),
            "health_records": ("打开健康记录", self.open_health),
            "coordination": ("打开任务协调", self.open_coordination),
            "workflows": ("打开工作流审批", self.open_workflows),
        }
        seen = set()
        for item in items:
            if item.entry_point in seen or item.entry_point not in routes:
                continue
            seen.add(item.entry_point)
            label, route = routes[item.entry_point]
            ttk.Button(frame, text=label, command=route).pack(side="left", padx=(0, 6))

    def _render_explanation(self, result: DiagnosticExplanation) -> None:
        label = "状态未知" if result.state.startswith("unknown") else result.state
        self.status_var.set(f"设备诊断说明｜{label}｜{result.generated_at_local}")
        lines = ["设备异常解释（只读、规则可追溯）", "", result.current_summary, "", result.event_summary]
        if result.evidence_lines:
            lines.extend(("", "证据来源与数值："))
            lines.extend(f"• {line}" for line in result.evidence_lines)
        if result.unavailable_reason:
            lines.extend(("", f"读取说明：{result.unavailable_reason}"))
        lines.extend(("", "判定边界："))
        lines.extend(f"• {line}" for line in result.limitations)
        lines.extend(("", "安全排查顺序："))
        lines.extend(f"• {line}" for line in result.next_steps)
        self._set_text("\n".join(lines))
        self._render_entry_actions(())

    @staticmethod
    def _entry_label(entry: str) -> str:
        return {
            "device_trends": "历史趋势",
            "health_records": "故障与健康记录",
            "coordination": "任务协调与提醒",
            "workflows": "工作流审批",
        }.get(entry, "状态未知")

    def _set_text(self, value: str) -> None:
        self.output.configure(state="normal")
        self.output.delete("1.0", tk.END)
        self.output.insert("1.0", value)
        self.output.configure(state="disabled")

    def close(self) -> None:
        if self.closed:
            return
        self.closed = True
        if self.cancel_event is not None:
            self.cancel_event.set()
        if self.future is not None:
            self.future.cancel()
            self.future = None
        if self.poll_id is not None:
            try:
                self.window.after_cancel(self.poll_id)
            except tk.TclError:
                pass
            self.poll_id = None
        try:
            self.window.destroy()
        except tk.TclError:
            pass
        callback, self.on_close = self.on_close, None
        if callback is not None:
            callback()
