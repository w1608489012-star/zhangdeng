"""Small on-demand view of persisted scheduler jobs and device alerts."""

from __future__ import annotations

import sqlite3
import tkinter as tk
from concurrent.futures import Future
from tkinter import messagebox, ttk
from typing import Any

from .coordination import CoordinationService, execute_diagnostic_summary_job
from .storage import LocalStore

_PRIORITY = {0: "P0 用户", 1: "P1 自动化", 2: "P2 后台"}
_STATE = {
    "queued": "等待领取", "claimed": "已领取", "running": "运行中",
    "waiting_authorization": "等待授权", "waiting_approval": "等待审批",
    "deferred": "已暂缓", "completed": "已完成", "failed": "失败",
    "cancelled": "已取消", "skipped": "已跳过", "missed": "已错过",
    "unknown": "状态未知", "needs_review": "待人工复核", "expired": "已失效",
}


class CoordinationWindow:
    def __init__(self, parent: tk.Misc, store: LocalStore, service: CoordinationService, executor: Any) -> None:
        self.store = store
        self.service = service
        self.executor = executor
        self.window = tk.Toplevel(parent)
        self.window.title("统一任务协调与设备提醒")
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
        self._build()
        self.refresh()

    def _build(self) -> None:
        outer = ttk.Frame(self.window, padding=12)
        outer.pack(fill="both", expand=True)
        ttk.Label(outer, text="统一任务协调与设备提醒", style="SB.PageTitle.TLabel").pack(anchor="w")
        ttk.Label(outer, text="任务领取按优先级和稳定入队顺序执行；运行中的助手任务不会被抢占。", wraplength=990).pack(anchor="w")
        self.status = tk.StringVar(value="正在读取本地队列…")
        ttk.Label(outer, textvariable=self.status).pack(anchor="w", pady=(4, 8))
        pane = ttk.Panedwindow(outer, orient="vertical")
        pane.pack(fill="both", expand=True)
        jobs_frame = ttk.LabelFrame(pane, text="助手任务队列", padding=6)
        alerts_frame = ttk.LabelFrame(pane, text="设备提醒历史", padding=6)
        pane.add(jobs_frame, weight=3)
        pane.add(alerts_frame, weight=2)
        self.jobs = ttk.Treeview(
            jobs_frame, columns=("priority", "source", "state", "load", "reason"),
            show="headings", height=11,
        )
        for col, title, width in (
            ("priority", "优先级", 92), ("source", "任务", 230), ("state", "状态", 95),
            ("load", "资源类别", 185), ("reason", "等待原因 / 最近决定", 360),
        ):
            self.jobs.heading(col, text=title)
            self.jobs.column(col, width=width, anchor="w")
        self.jobs.pack(fill="both", expand=True)
        self.alerts = ttk.Treeview(
            alerts_frame, columns=("state", "title", "count", "last", "reason"),
            show="headings", height=7,
        )
        for col, title, width in (
            ("state", "状态", 90), ("title", "提醒", 210), ("count", "次数", 65),
            ("last", "最近发生", 190), ("reason", "证据", 360),
        ):
            self.alerts.heading(col, text=title)
            self.alerts.column(col, width=width, anchor="w")
        self.alerts.pack(fill="both", expand=True)
        controls = ttk.Frame(outer)
        controls.pack(fill="x", pady=(8, 0))
        for label, command in (
            ("生成本地只读诊断摘要", self.create_summary),
            ("重新运行选中的等待摘要", self.retry_selected_summary),
            ("重新检查等待任务", self.recheck),
            ("取消选中的未执行任务", self.cancel_selected_job),
            ("确认选中提醒", self.acknowledge_alert),
            ("静默提醒 1 小时", self.silence_alert),
            ("启用 / 停用协调器", self.toggle_enabled),
            ("刷新", self.refresh),
        ):
            ttk.Button(controls, text=label, command=command).pack(side="left", padx=(0, 5))
        ttk.Label(
            outer,
            text="资源类别是调度估算，不是操作系统级限额。仅复用已有本地采样；未知状态不会被当成正常或严重异常。",
            wraplength=990,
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
                f"协调器：{'启用' if enabled else '停用'}｜设备状态：{snapshot.state}（{snapshot.reason}）｜"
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
                          or ("队列优先级排序，尚未领取" if item["state"] == "queued"
                              else item["latest_decision"]))
                self.jobs.insert("", "end", values=(
                    _PRIORITY.get(int(item["priority"]), "未知"),
                    f"{item['job_type']} · {str(item['source_id'])[:12]}",
                    _STATE.get(str(item["state"]), "未知"), load, reason,
                ))
            self.alerts.delete(*self.alerts.get_children())
            self._alert_ids.clear()
            for item in alerts:
                self._alert_ids.append(int(item["alert_id"]))
                self.alerts.insert("", "end", values=(
                    str(item["state"]), str(item["title"]), str(item["occurrence_count"]),
                    str(item["last_seen_at_utc"]), str(item["reason_code"]),
                ))
        except (sqlite3.Error, ValueError):
            self.status.set("本地队列读取失败；当前数据未被修改。")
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
            messagebox.showerror("任务协调", str(exc), parent=self.window)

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
            messagebox.showinfo("任务协调", "请选择尚未领取的本地只读摘要任务。", parent=self.window)
            return
        self._execute_summary(job_id)

    def _execute_summary(self, job_id: str) -> None:
        self._future = self.executor.submit(
            execute_diagnostic_summary_job, self.store.database_path, job_id,
            self.service.sample_interval_seconds,
        )
        self.status.set("本地只读摘要按同一队列重新申请领取；原有请求和优先级不变。")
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
            self.status.set("摘要任务未能开始；等待或失败原因已保存在本地队列。")
        else:
            if result.get("state") == "completed":
                self.status.set("本地只读摘要已生成并留下队列审计。")
                messagebox.showinfo("设备诊断摘要", str(result.get("summary", "")), parent=self.window)
            else:
                self.status.set(f"摘要仍在等待：{result.get('wait_reason') or result.get('reason_code')}")
        self.refresh()

    def recheck(self) -> None:
        try:
            result = self.service.recheck_waiting()
            self.status.set(
                f"设备状态：{result['device_state']}｜{result['reason']}｜重新排入 {result['released']} 项｜"
                f"已失效 {result.get('expired', 0)} 项"
            )
            self.refresh()
        except (sqlite3.Error, ValueError) as exc:
            messagebox.showerror("任务协调", str(exc), parent=self.window)

    def cancel_selected_job(self) -> None:
        selection = self.jobs.selection()
        if not selection:
            return
        index = self.jobs.index(selection[0])
        if index >= len(self._job_ids):
            return
        kind, source_id = self._job_ids[index]
        if self.service.cancel_job(source_id):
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
            messagebox.showerror("设备提醒", str(exc), parent=self.window)

    def toggle_enabled(self) -> None:
        try:
            self.service.set_enabled(not self.service.enabled)
            self.refresh()
        except sqlite3.Error as exc:
            messagebox.showerror("任务协调", str(exc), parent=self.window)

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
