"""Small on-demand view of persisted scheduler jobs and device alerts."""

from __future__ import annotations

import sqlite3
import tkinter as tk
from concurrent.futures import Future
from tkinter import messagebox, ttk
from typing import Any

from .coordination import CoordinationService, execute_diagnostic_summary_job
from .storage import LocalStore
from .ui_copy import reason_label, safe_error_message, state_label
from .ui_preferences import create_scrolled_treeview

_PRIORITY = {0: "优先处理", 1: "自动化任务", 2: "本地维护"}
_STATE = {
    "queued": "等待处理", "claimed": "已开始处理", "running": "正在处理",
    "waiting_authorization": "等待授权", "waiting_approval": "等待你确认",
    "deferred": "已暂缓", "completed": "已完成", "failed": "未完成",
    "cancelled": "已取消", "skipped": "已跳过", "missed": "已错过",
    "unknown": "状态未知", "needs_review": "需要核实", "expired": "已失效",
}


def _job_label(value: object) -> str:
    return {
        "health.diagnostic_summary": "设备情况摘要",
        "workflow.run": "本地工作流",
        "automation.rule": "本地自动化规则",
        "filesystem.search": "文件搜索",
        "filesystem.rename": "文件重命名",
        "workspace.launch": "工作空间任务",
        "application.launch": "应用启动",
    }.get(str(value), "本地任务")


def _device_state_label(value: object) -> str:
    return {
        "normal": "正常", "severe": "检测到严重异常",
        "unknown": "未知，无法判定",
    }.get(str(value), "未知，无法判定")


class CoordinationWindow:
    def __init__(self, parent: tk.Misc, store: LocalStore, service: CoordinationService, executor: Any) -> None:
        self.store = store
        self.service = service
        self.executor = executor
        self.window = tk.Toplevel(parent)
        self.window.title("任务与设备提醒")
        self.window.geometry("1040x680")
        self.window.minsize(820, 540)
        self.window.transient(parent)
        self.window.protocol("WM_DELETE_WINDOW", self.close)
        self._closed = False
        self._poll_id: str | None = None
        self._refresh_id: str | None = None
        self._future: Future | None = None
        self._job_ids: list[tuple[str, str]] = []
        self._retryable_jobs: list[bool] = []
        self._alert_ids: list[int] = []
        self._advanced_details = tk.BooleanVar(value=False)
        self._build()
        self.refresh()

    def _build(self) -> None:
        outer = ttk.Frame(self.window, padding=12, style="SB.TFrame")
        outer.pack(fill="both", expand=True)
        ttk.Label(outer, text="任务与设备提醒", style="SB.PageTitle.TLabel").pack(anchor="w")
        ttk.Checkbutton(
            outer, text="显示详细记录（高级）", variable=self._advanced_details,
            command=self.refresh,
        ).pack(anchor="e")
        ttk.Label(
            outer, text="任务按优先级和进入顺序处理；正在处理的任务会继续完成。",
            wraplength=990, style="SB.Subtitle.TLabel",
        ).pack(anchor="w", pady=(3, 0))
        self.status = tk.StringVar(value="正在读取本地任务…")
        ttk.Label(outer, textvariable=self.status, style="SB.Subtitle.TLabel").pack(anchor="w", pady=(4, 8))
        pane = ttk.Panedwindow(outer, orient="vertical", style="SB.Paned.TPanedwindow")
        pane.pack(fill="both", expand=True)
        jobs_frame = ttk.LabelFrame(pane, text="本地任务队列", padding=6, style="SB.Card.TLabelframe")
        alerts_frame = ttk.LabelFrame(pane, text="设备提醒历史", padding=6, style="SB.Card.TLabelframe")
        pane.add(jobs_frame, weight=3)
        pane.add(alerts_frame, weight=2)
        self.jobs, self.jobs_vscroll, self.jobs_hscroll = create_scrolled_treeview(
            jobs_frame, columns=("priority", "source", "state", "load", "reason"),
            show="headings", height=11, horizontal=True,
        )
        for col, title, width in (
            ("priority", "优先级", 92), ("source", "任务", 230), ("state", "状态", 95),
            ("load", "资源估算", 185), ("reason", "等待说明", 360),
        ):
            self.jobs.heading(col, text=title)
            self.jobs.column(col, width=width, anchor="w")
        self.alerts, self.alerts_vscroll, self.alerts_hscroll = create_scrolled_treeview(
            alerts_frame, columns=("state", "title", "count", "last", "reason"),
            show="headings", height=7, horizontal=True,
        )
        for col, title, width in (
            ("state", "状态", 90), ("title", "提醒", 210), ("count", "次数", 65),
            ("last", "最近发生", 190), ("reason", "状态说明", 360),
        ):
            self.alerts.heading(col, text=title)
            self.alerts.column(col, width=width, anchor="w")
        controls = ttk.Frame(outer, style="SB.TFrame")
        controls.pack(fill="x", pady=(8, 0))
        for label, command in (
            ("生成本地只读诊断摘要", self.create_summary),
            ("重新生成选中的摘要", self.retry_selected_summary),
            ("重新检查等待任务", self.recheck),
            ("取消选中的未执行任务", self.cancel_selected_job),
            ("确认选中提醒", self.acknowledge_alert),
            ("静默提醒 1 小时", self.silence_alert),
            ("自动安排任务：开启 / 暂停", self.toggle_enabled),
            ("刷新", self.refresh),
        ):
            ttk.Button(
                controls, text=label, command=command,
                style="SB.Primary.TButton" if label == "生成本地只读诊断摘要" else "TButton",
            ).pack(side="left", padx=(0, 5))
        ttk.Label(
            outer,
            text="此处显示任务的大致资源占用，不会限制 Windows 或其他程序。仅使用已有本地记录；状态未知时不会按正常状态处理。",
            wraplength=990, style="SB.Subtitle.TLabel",
        ).pack(anchor="w", pady=(7, 0))

    def refresh(self) -> None:
        if self._closed:
            return
        try:
            snapshot = self.service._snapshot_tx(
                self.store.connection, self.service.max_sample_age,
            )
            jobs = self.service.list_jobs(250)
            alerts = self.service.list_alerts(100)
            enabled = self.service.enabled
            active = sum(item["state"] in {"claimed", "running"} for item in jobs)
            queued = sum(item["state"] in {"queued", "deferred"} for item in jobs)
            self.status.set(
                f"自动安排：{'开启' if enabled else '关闭'}｜设备状态：{_device_state_label(snapshot.state)}（{reason_label(snapshot.reason)}）｜"
                f"运行中 {active}｜等待/暂缓 {queued}"
            )
            self.jobs.delete(*self.jobs.get_children())
            self._job_ids.clear()
            self._retryable_jobs.clear()
            for item in jobs:
                self._job_ids.append((str(item["source_kind"]), str(item["source_id"])))
                self._retryable_jobs.append(
                    str(item["source_kind"]) == "maintenance"
                    and str(item["job_type"]) == "health.diagnostic_summary"
                    and str(item["state"]) == "queued"
                )
                load = f"CPU {item['cpu_load']} / 内存 {item['memory_load']} / I/O {item['disk_io_load']}"
                reason = (item.get("long_wait_reason") or item["wait_reason"]
                          or ("正在等待处理" if item["state"] == "queued"
                              else item["latest_decision"]))
                self.jobs.insert("", "end", values=(
                    _PRIORITY.get(int(item["priority"]), "未知"),
                    _job_label(item["job_type"])
                    + (f"｜{item['source_id']}" if self._advanced_details.get() else ""),
                    state_label(item["state"], _STATE), load,
                    (str(item.get("latest_decision") or "") if self._advanced_details.get()
                     else reason_label(reason)),
                ))
            self.alerts.delete(*self.alerts.get_children())
            self._alert_ids.clear()
            for item in alerts:
                self._alert_ids.append(int(item["alert_id"]))
                self.alerts.insert("", "end", values=(
                    state_label(item["state"], {"new": "新提醒", "ongoing": "持续中", "acknowledged": "已确认", "silenced": "已静默", "resolved": "已解除", "unknown": "状态未知"}),
                    str(item["title"]), str(item["occurrence_count"]), str(item["last_seen_at_utc"]),
                    (str(item["reason_code"]) if self._advanced_details.get()
                     else reason_label(item["reason_code"])),
                ))
        except (sqlite3.Error, ValueError):
            self.status.set("无法读取本地任务列表；当前数据未被修改。")
        if self._refresh_id is None:
            self._refresh_id = self.window.after(15000, self._refresh_timer)

    def _refresh_timer(self) -> None:
        self._refresh_id = None
        self.refresh()

    def create_summary(self) -> None:
        if self._future is not None and not self._future.done():
            return
        try:
            job_id = self.service.create_diagnostic_summary_job()
            self.refresh()
            self._execute_summary(job_id)
        except (RuntimeError, ValueError, sqlite3.Error) as exc:
            messagebox.showerror("本地任务与设备提醒", safe_error_message("本地摘要", exc), parent=self.window)

    def retry_selected_summary(self) -> None:
        if self._future is not None and not self._future.done():
            return
        selection = self.jobs.selection()
        if not selection:
            return
        index = self.jobs.index(selection[0])
        if index >= len(self._job_ids) or index >= len(self._retryable_jobs):
            return
        kind, job_id = self._job_ids[index]
        if kind != "maintenance" or not self._retryable_jobs[index]:
            messagebox.showinfo("任务协调", "请选择一项等待处理的设备摘要。", parent=self.window)
            return
        self._execute_summary(job_id)

    def _execute_summary(self, job_id: str) -> None:
        self._future = self.executor.submit(
            execute_diagnostic_summary_job, self.store.database_path, job_id,
            self.service.sample_interval_seconds,
        )
        self.status.set("本地设备摘要重新申请处理；原有请求和优先顺序不变。")
        self._watch_future(job_id)

    def _watch_future(self, job_id: str) -> None:
        if self._closed or self._future is None:
            return
        if not self._future.done():
            self._poll_id = self.window.after(100, lambda: self._watch_future(job_id))
            return
        future, self._future = self._future, None
        self._poll_id = None
        try:
            result = future.result()
        except Exception:
            self.status.set("摘要结果尚未确认；请检查本地任务记录后再决定下一步。")
        else:
            if result.get("state") == "completed":
                self.status.set("本地设备摘要已生成，处理记录已保存。")
                messagebox.showinfo("设备诊断摘要", str(result.get("summary", "")), parent=self.window)
            else:
                self.status.set(f"摘要仍在等待：{reason_label(result.get('wait_reason') or result.get('reason_code'))}")
        self.refresh()

    def recheck(self) -> None:
        try:
            result = self.service.recheck_waiting()
            self.status.set(
                f"设备状态：{_device_state_label(result['device_state'])}｜{reason_label(result['reason'])}｜重新安排 {result['released']} 项｜"
                f"已失效 {result.get('expired', 0)} 项"
            )
            self.refresh()
        except (sqlite3.Error, ValueError) as exc:
            messagebox.showerror("任务协调", safe_error_message("任务状态检查", exc), parent=self.window)

    def cancel_selected_job(self) -> None:
        selection = self.jobs.selection()
        if not selection:
            return
        index = self.jobs.index(selection[0])
        if index >= len(self._job_ids):
            return
        kind, source_id = self._job_ids[index]
        try:
            cancelled = self.service.cancel_job(source_id)
        except Exception as exc:
            messagebox.showwarning(
                "取消状态需要核实",
                safe_error_message("取消请求", exc, uncertain=True),
                parent=self.window,
            )
            self.refresh()
            return
        if cancelled:
            self.refresh()
        else:
            messagebox.showinfo("任务协调", "此任务已开始或不能从协调界面取消；不会结束其他程序。", parent=self.window)

    def acknowledge_alert(self) -> None:
        self._alert_action("acknowledge")

    def silence_alert(self) -> None:
        self._alert_action("silence")

    def _alert_action(self, action: str) -> None:
        selection = self.alerts.selection()
        if not selection:
            return
        index = self.alerts.index(selection[0])
        if index >= len(self._alert_ids):
            return
        try:
            alert_id = self._alert_ids[index]
            if action == "acknowledge":
                self.service.acknowledge_alert(alert_id)
            else:
                self.service.silence_alert(alert_id, 3600)
            self.refresh()
        except (ValueError, sqlite3.Error) as exc:
            messagebox.showerror("设备提醒", safe_error_message("提醒状态", exc), parent=self.window)

    def toggle_enabled(self) -> None:
        try:
            self.service.set_enabled(not self.service.enabled)
            self.refresh()
        except sqlite3.Error as exc:
            messagebox.showerror("任务协调", safe_error_message("协调设置", exc), parent=self.window)

    def close(self) -> None:
        self._closed = True
        for item in (self._refresh_id, self._poll_id):
            if item is not None:
                try:
                    self.window.after_cancel(item)
                except tk.TclError:
                    pass
        self._refresh_id = self._poll_id = None
        try:
            self.window.destroy()
        except tk.TclError:
            pass
