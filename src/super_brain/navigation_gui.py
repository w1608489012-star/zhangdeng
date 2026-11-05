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
    filter_navigation_features,
)


class FeatureNavigationCenter:
    def __init__(
        self,
        parent: tk.Misc,
        diagnostics: DiagnosticsService,
        executor,
        on_open: Callable[[str], tk.Misc | None],
        *,
        on_close: Callable[[], None] | None = None,
    ) -> None:
        self.parent = parent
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
        self._visible_feature_ids: set[str] = set()
        self._return_target_bindings: dict[tk.Misc, str | None] = {}
        self._return_target_focus: dict[tk.Misc, tk.Misc | None] = {}

        self.window = tk.Toplevel(parent)
        self.window.title("掌灯 · 功能导航")
        self.window.geometry("900x620")
        self.window.minsize(760, 500)
        self.window.transient(parent)
        self.window.protocol("WM_DELETE_WINDOW", self.close)
        self.window.bind("<Escape>", self._close_on_escape, add="+")

        outer = ttk.Frame(self.window, padding=12)
        outer.pack(fill="both", expand=True)
        ttk.Label(outer, text="功能导航", style="SB.PageTitle.TLabel").pack(anchor="w")
        ttk.Label(
            outer,
            text="按需要查找并打开功能。打开页面不会直接执行操作；涉及实际操作时仍须确认。",
            wraplength=850, style="SB.Subtitle.TLabel",
        ).pack(anchor="w", pady=(4, 10))

        body = ttk.Panedwindow(outer, orient="horizontal")
        body.pack(fill="both", expand=True)
        left = ttk.Frame(body, width=300, padding=(0, 0, 8, 0))
        right = ttk.Frame(body, padding=(8, 0, 0, 0))
        body.add(left, weight=0)
        body.add(right, weight=1)
        sash_initialized = False

        def place_initial_sash(_event: tk.Event | None = None) -> None:
            nonlocal sash_initialized
            width = body.winfo_width()
            if sash_initialized or width <= 1:
                return
            body.sashpos(0, min(300, max(280, int(width * 0.42))))
            sash_initialized = True

        body.bind("<Configure>", place_initial_sash, add="+")
        search_frame = ttk.Frame(left)
        search_frame.pack(fill="x", pady=(0, 6))
        ttk.Label(search_frame, text="查找功能").pack(anchor="w")
        search_row = ttk.Frame(search_frame)
        search_row.pack(fill="x", pady=(3, 0))
        self.query_var = tk.StringVar(master=self.window, value="")
        self.search_entry = ttk.Entry(search_row, textvariable=self.query_var)
        self.search_entry.pack(side="left", fill="x", expand=True)
        self.search_entry.bind("<Escape>", self._clear_search, add="+")
        ttk.Button(search_row, text="清空", command=lambda: self.query_var.set("")).pack(
            side="left", padx=(5, 0),
        )

        self.tree = ttk.Treeview(left, columns=("state",), show="tree headings", selectmode="browse")
        self.tree.heading("#0", text="功能")
        self.tree.heading("state", text="状态")
        self.tree.column("#0", width=185, minwidth=155, anchor="w", stretch=True)
        self.tree.column("state", width=70, minwidth=64, anchor="w", stretch=False)
        self.tree_vscrollbar = ttk.Scrollbar(left, orient="vertical", command=self.tree.yview)
        self.tree_scrollbar = ttk.Scrollbar(left, orient="horizontal", command=self.tree.xview)
        self.tree.configure(
            yscrollcommand=self.tree_vscrollbar.set,
            xscrollcommand=self.tree_scrollbar.set,
        )
        self.tree_vscrollbar.pack(side="right", fill="y")
        self.tree_scrollbar.pack(side="bottom", fill="x")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self._on_select)
        self.details = tk.Text(right, wrap="word", state="disabled", height=18)
        self.details.pack(fill="both", expand=True)
        self.status_var = tk.StringVar(value="尚未检查功能状态。")
        ttk.Label(right, textvariable=self.status_var, wraplength=540).pack(anchor="w", pady=(8, 0))

        controls = ttk.Frame(outer)
        controls.pack(fill="x", pady=(10, 0))
        self.refresh_button = ttk.Button(controls, text="刷新功能状态", command=self.refresh_status)
        self.refresh_button.pack(side="left")
        self.open_button = ttk.Button(controls, text="打开所选功能", command=self.open_selected, state="disabled")
        self.open_button.pack(side="left", padx=(7, 0))
        ttk.Button(controls, text="关闭导航", command=self.close).pack(side="right")
        self.query_var.trace_add("write", self._populate_catalog)
        self._populate_catalog()
        self.refresh_status()

    def _populate_catalog(self, *_args) -> None:
        previous = next(
            (iid for iid in self.tree.selection() if iid in self._features), None,
        )
        roots = self.tree.get_children("")
        if roots:
            self.tree.delete(*roots)
        features = filter_navigation_features(self.query_var.get())
        self._visible_feature_ids = {item.feature_id for item in features}
        for group in NAVIGATION_GROUPS:
            group_features = tuple(item for item in features if item.group_id == group.group_id)
            if not group_features:
                continue
            group_iid = f"group:{group.group_id}"
            self.tree.insert("", "end", iid=group_iid, text=group.title, values=("",), open=True)
            for feature in group_features:
                self.tree.insert(
                    group_iid, "end", iid=feature.feature_id,
                    text=feature.title, values=(feature_status(self.snapshot, feature),),
                )
        query = self.query_var.get().strip()
        selected = (
            previous
            if not query and previous in self._visible_feature_ids
            else features[0].feature_id if features else None
        )
        if selected is None:
            self.open_button.configure(state="disabled")
            self.status_var.set("没有匹配的功能。")
            self._set_details(("没有匹配的功能。", "试试更短的关键词。"))
            return
        self.tree.selection_set(selected)
        self.tree.focus(selected)
        self._render_selected()

    def refresh_status(self) -> None:
        if self.closed or (self.future is not None and not self.future.done()):
            return
        self.snapshot = None
        self.cancel_event = threading.Event()
        self._update_tree_status()
        self.status_var.set("正在检查功能是否可用及所需权限…")
        self.refresh_button.configure(state="disabled")
        try:
            self.future = self.executor.submit(self.diagnostics.run, self.cancel_event)
        except RuntimeError:
            self.future = None
            self.refresh_button.configure(state="normal")
            self.status_var.set("暂时无法检查功能状态，请稍后重试。")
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
            self.status_var.set("已取消检查，没有修改任何设置或数据。")
        except Exception:
            self.status_var.set("检查未成功；没有执行任何操作。")
        else:
            self.snapshot = result
            self.status_var.set("已检查本机功能状态；实际操作前仍会再次确认。")
        self._update_tree_status()
        self._render_selected()

    def _update_tree_status(self) -> None:
        for feature in NAVIGATION_FEATURES:
            if not self.tree.exists(feature.feature_id):
                continue
            self.tree.set(feature.feature_id, "state", feature_status(self.snapshot, feature))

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
            message = "没有匹配的功能。" if not self._visible_feature_ids else "选择一个功能查看状态。"
            self._set_details((message,))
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
        try:
            previous_focus = self.window.focus_get()
        except tk.TclError:
            previous_focus = None
        target = self.on_open(feature.feature_id)
        self._track_return_target(target, previous_focus)

    def _track_return_target(
        self, target: tk.Misc | None, previous_focus: tk.Misc | None,
    ) -> None:
        if target is None or target is self.parent or target is self.window:
            return
        try:
            if not target.winfo_exists():
                return
            target.transient(self.parent)
            if target not in self._return_target_bindings:
                binding_id = target.bind(
                    "<Destroy>",
                    lambda event, item=target: self._on_return_target_destroy(item, event),
                    add="+",
                )
                self._return_target_bindings[target] = binding_id
            self._return_target_focus[target] = previous_focus
        except (AttributeError, tk.TclError):
            # A non-window route (such as a report dialog) keeps its own owner.
            return

    def _on_return_target_destroy(self, target: tk.Misc, event: tk.Event) -> None:
        if event.widget is not target:
            return
        binding_id = self._return_target_bindings.pop(target, None)
        focus_target = self._return_target_focus.pop(target, None)
        if binding_id:
            try:
                target.unbind("<Destroy>", binding_id)
            except tk.TclError:
                pass
        if not self.closed:
            try:
                self.window.after_idle(
                    lambda target=focus_target: self._restore_navigation_focus(target)
                )
            except tk.TclError:
                pass

    def _restore_navigation_focus(self, focus_target: tk.Misc | None = None) -> None:
        if self.closed:
            return
        try:
            if not self.window.winfo_exists():
                return
            self.window.lift()
            if focus_target is not None:
                try:
                    if focus_target.winfo_exists():
                        focus_target.focus_set()
                        return
                except tk.TclError:
                    pass
            self.window.focus_set()
        except tk.TclError:
            pass

    def _clear_search(self, _event: tk.Event | None = None) -> str:
        if self.query_var.get():
            self.query_var.set("")
            self.search_entry.focus_set()
            return "break"
        return self._close_on_escape(_event)

    def _close_on_escape(self, _event: tk.Event | None = None) -> str:
        self.close()
        return "break"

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
        for target, binding_id in tuple(self._return_target_bindings.items()):
            try:
                if target.winfo_exists():
                    target.transient(self.parent)
                    if binding_id:
                        target.unbind("<Destroy>", binding_id)
            except tk.TclError:
                pass
        self._return_target_bindings.clear()
        self._return_target_focus.clear()
        try:
            self.window.destroy()
        except tk.TclError:
            pass
        callback, self.on_close = self.on_close, None
        if callback is not None:
            callback()
