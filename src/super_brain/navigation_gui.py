"""On-demand grouped feature navigator with live, read-only module status."""

from __future__ import annotations

import threading
import tkinter as tk
from concurrent.futures import Future
from tkinter import ttk
from typing import Callable

from .diagnostics import DiagnosticCancelled, DiagnosticSnapshot, DiagnosticsService
from .navigation import (
    NAVIGATION_FEATURES,
    NAVIGATION_GROUPS,
    NavigationFeature,
    feature_detail_lines,
    feature_status,
)


class FeatureNavigationCenter:
    def __init__(
        self,
        parent: tk.Misc,
        diagnostics: DiagnosticsService,
        executor,
        on_open: Callable[[str], None],
        *,
        on_close: Callable[[], None] | None = None,
    ) -> None:
        self.diagnostics = diagnostics
        self.executor = executor
        self.on_open = on_open
        self.on_close = on_close
        self.snapshot: DiagnosticSnapshot | None = None
        self.future: Future | None = None
        self.cancel_event = threading.Event()
        self.closed = False
        self._poll_id: str | None = None
        self._features = {item.feature_id: item for item in NAVIGATION_FEATURES}

        self.window = tk.Toplevel(parent)
        self.window.title("掌灯 · 功能导航")
        self.window.geometry("900x620")
        self.window.minsize(760, 500)
        self.window.transient(parent)
        self.window.protocol("WM_DELETE_WINDOW", self.close)

        outer = ttk.Frame(self.window, padding=12)
        outer.pack(fill="both", expand=True)
        ttk.Label(outer, text="功能导航", font=("Microsoft YaHei UI", 16, "bold")).pack(anchor="w")
        ttk.Label(
            outer,
            text="按使用场景打开现有功能。状态来自本地只读检查；这里仅负责导航，不替代权限、预览或逐次确认。",
            wraplength=850,
        ).pack(anchor="w", pady=(4, 10))

        body = ttk.Panedwindow(outer, orient="horizontal")
        body.pack(fill="both", expand=True)
        left = ttk.Frame(body, padding=(0, 0, 8, 0))
        right = ttk.Frame(body, padding=(8, 0, 0, 0))
        body.add(left, weight=1)
        body.add(right, weight=2)
        self.tree = ttk.Treeview(left, columns=("state",), show="tree headings", selectmode="browse")
        self.tree.heading("#0", text="功能模块")
        self.tree.heading("state", text="当前状态")
        self.tree.column("#0", width=245, anchor="w")
        self.tree.column("state", width=95, anchor="w")
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self._on_select)
        self._populate_catalog()

        self.details = tk.Text(right, wrap="word", state="disabled", height=18)
        self.details.pack(fill="both", expand=True)
        self.status_var = tk.StringVar(value="尚未读取模块状态。")
        ttk.Label(right, textvariable=self.status_var, wraplength=540).pack(anchor="w", pady=(8, 0))

        controls = ttk.Frame(outer)
        controls.pack(fill="x", pady=(10, 0))
        self.refresh_button = ttk.Button(controls, text="刷新模块状态", command=self.refresh_status)
        self.refresh_button.pack(side="left")
        self.open_button = ttk.Button(controls, text="打开所选功能", command=self.open_selected, state="disabled")
        self.open_button.pack(side="left", padx=(7, 0))
        ttk.Button(controls, text="关闭导航", command=self.close).pack(side="right")
        if NAVIGATION_FEATURES:
            first = NAVIGATION_FEATURES[0]
            self.tree.selection_set(first.feature_id)
            self.tree.focus(first.feature_id)
        self._render_selected()
        self.refresh_status()

    def _populate_catalog(self) -> None:
        for group in NAVIGATION_GROUPS:
            group_iid = f"group:{group.group_id}"
            self.tree.insert("", "end", iid=group_iid, text=group.title, values=("",), open=True)
            for feature in (item for item in NAVIGATION_FEATURES if item.group_id == group.group_id):
                self.tree.insert(group_iid, "end", iid=feature.feature_id,
                                 text=feature.title, values=("检查中",))

    def refresh_status(self) -> None:
        if self.closed or (self.future is not None and not self.future.done()):
            return
        self.snapshot = None
        self.cancel_event = threading.Event()
        self._update_tree_status()
        self.status_var.set("正在读取技能、平台、依赖与授权状态…")
        self.refresh_button.configure(state="disabled")
        try:
            self.future = self.executor.submit(self.diagnostics.run, self.cancel_event)
        except RuntimeError:
            self.future = None
            self.refresh_button.configure(state="normal")
            self.status_var.set("状态检查未能开始；后台工作线程不可用。")
            self._render_selected()
            return
        self._schedule_poll()

    def _schedule_poll(self) -> None:
        if not self.closed and self._poll_id is None:
            self._poll_id = self.window.after(100, self._poll)

    def _poll(self) -> None:
        self._poll_id = None
        if self.closed or self.future is None:
            return
        if not self.future.done():
            self._schedule_poll()
            return
        future, self.future = self.future, None
        self.refresh_button.configure(state="normal")
        try:
            result = future.result()
        except DiagnosticCancelled:
            self.status_var.set("状态检查已取消；没有修改配置或数据库。")
        except Exception:
            self.status_var.set("状态检查失败；没有执行任何模块操作。")
        else:
            self.snapshot = result
            self.status_var.set("状态来自本地只读检查；操作时仍由原业务服务复核。")
        self._update_tree_status()
        self._render_selected()

    def _update_tree_status(self) -> None:
        for feature in NAVIGATION_FEATURES:
            try:
                self.tree.set(feature.feature_id, "state", feature_status(self.snapshot, feature))
            except tk.TclError:
                return

    def _on_select(self, _event: object = None) -> None:
        self._render_selected()

    def _selected_feature(self) -> NavigationFeature | None:
        selection = self.tree.selection()
        if not selection:
            return None
        return self._features.get(selection[0])

    def _render_selected(self) -> None:
        feature = self._selected_feature()
        self.open_button.configure(state="normal" if feature is not None else "disabled")
        if feature is None:
            self._set_details(("选择一个功能查看状态。",))
            return
        lines = list(feature_detail_lines(self.snapshot, feature))
        if self.snapshot is None and self.future is not None:
            lines.append("状态检查正在后台运行；该等待不会阻塞界面。")
        self._set_details(lines)

    def _set_details(self, lines: tuple[str, ...] | list[str]) -> None:
        self.details.configure(state="normal")
        self.details.delete("1.0", tk.END)
        self.details.insert("1.0", "\n\n".join(lines))
        self.details.configure(state="disabled")

    def open_selected(self) -> None:
        feature = self._selected_feature()
        if feature is None or self.closed:
            return
        # The callback only opens the existing module interface. Execution,
        # approval, and authorization continue through that module's services.
        self.on_open(feature.feature_id)

    def close(self) -> None:
        if self.closed:
            return
        self.closed = True
        self.cancel_event.set()
        if self.future is not None:
            self.future.cancel()
            self.future = None
        if self._poll_id is not None:
            try:
                self.window.after_cancel(self._poll_id)
            except tk.TclError:
                pass
            self._poll_id = None
        self.snapshot = None
        try:
            self.window.destroy()
        except tk.TclError:
            pass
        callback, self.on_close = self.on_close, None
        if callback is not None:
            callback()
