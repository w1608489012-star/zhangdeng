"""On-demand Tk window switcher. Captions remain only in the live view."""

from __future__ import annotations

import sqlite3
import threading
import tkinter as tk
from concurrent.futures import Future
from tkinter import messagebox, ttk
from typing import Any

from .permissions import PermissionDenied
from .window_service import WindowSwitchRequest, WindowSwitchService
from .windowing import (
    WindowInfo, WindowListing, filter_and_sort_windows, match_workspace_windows,
)
from .s1_ui_theme import apply_s1_styles, font_family_for, infer_manual_theme, tokens_for_theme


class WindowCenterWindow:
    def __init__(
        self, parent: tk.Misc, service: WindowSwitchService,
        tasks, executor: Any,
    ) -> None:
        self.service = service
        self.tasks = tasks
        self.executor = executor
        self.window = tk.Toplevel(parent)
        self.window.title("运行窗口与快速切换")
        self.window.geometry("1050x650")
        self.window.minsize(820, 500)
        self.window.transient(parent)
        self.window.protocol("WM_DELETE_WINDOW", self.close)
        self._closed = False
        self._listing: WindowListing | None = None
        self._listing_generation = 0
        self._visible_windows: dict[str, WindowInfo] = {}
        self._workspace_windows: dict[str, WindowInfo] = {}
        self._enumeration_future: Future | None = None
        self._workspace_check_future: Future | None = None
        self._workspace_check_poll_id: str | None = None
        self._workspace_check_generation = 0
        self._workspace_check_listing_generation: int | None = None
        self._workspace_check_listing: WindowListing | None = None
        self._switch_future: Future | None = None
        self._switch_request: WindowSwitchRequest | None = None
        self._cancel_if_waiting = threading.Event()
        self._poll_id: str | None = None
        self._s1_style = ttk.Style(self.window)
        self._font_family = font_family_for(self.window)
        self._applied_theme = infer_manual_theme(self._s1_style)
        self._apply_s1_theme(self._applied_theme)
        # Settings can change the shared ttk palette while this Toplevel stays
        # open. FocusIn is a cheap, event-driven point to synchronize its frame.
        self.window.bind("<FocusIn>", self._on_focus, add="+")
        self._build()
        self.refresh_windows()

    def _on_focus(self, event=None) -> None:
        if self._closed:
            return
        if event is not None:
            try:
                # Toplevel bind tags also see FocusIn from descendant controls.
                # Those events are safe here because this handler only applies
                # theme tokens; it never refreshes or rebuilds window rows.
                if event.widget.winfo_toplevel() is not self.window:
                    return
            except (AttributeError, tk.TclError):
                return
        theme = infer_manual_theme(self._s1_style)
        if theme != self._applied_theme:
            self._apply_s1_theme(theme)
            self._applied_theme = theme
            return
        self._restore_s1_theme_if_overridden(theme)

    def _restore_s1_theme_if_overridden(self, theme: str) -> bool:
        try:
            background = str(self.window.cget("background"))
        except (AttributeError, tk.TclError):
            return False
        if background.casefold() == tokens_for_theme(theme).window_bg.casefold():
            return False
        self._apply_s1_theme(theme)
        return True

    def _apply_s1_theme(self, theme: str):
        tokens = apply_s1_styles(self._s1_style, theme, self._font_family)
        try:
            self.window.configure(background=tokens.window_bg)
        except tk.TclError:
            pass
        return tokens

    def _build(self) -> None:
        outer = ttk.Frame(self.window, padding=10, style="S1.TFrame")
        outer.pack(fill="both", expand=True)
        ttk.Label(
            outer,
            text="窗口仅在本面板打开时按需读取。窗口标题只用于当前筛选和选择，不保存到历史；不读取输入框、不截图、不关闭或重排窗口。",
            wraplength=1010, style="S1.TLabel",
        ).pack(anchor="w", pady=(0, 8))
        self.status = tk.StringVar(value="尚未读取窗口")
        ttk.Label(outer, textvariable=self.status, style="S1.Muted.TLabel", wraplength=1010).pack(anchor="w", pady=(0, 6))

        self.tabs = ttk.Notebook(outer, style="S1.TNotebook")
        self.tabs.pack(fill="both", expand=True)
        running = ttk.Frame(self.tabs, padding=7, style="S1.TFrame")
        workspace = ttk.Frame(self.tabs, padding=7, style="S1.TFrame")
        self.tabs.add(running, text="运行窗口")
        self.tabs.add(workspace, text="工作空间窗口")

        filter_row = ttk.Frame(running, style="S1.TFrame")
        filter_row.pack(fill="x", pady=(0, 6))
        ttk.Label(filter_row, text="按应用或当前窗口标题筛选", style="S1.TLabel").pack(side="left")
        self.filter_var = tk.StringVar()
        entry = ttk.Entry(filter_row, textvariable=self.filter_var, width=34, style="S1.TEntry")
        entry.pack(side="left", padx=6)
        entry.bind("<KeyRelease>", lambda _event: self._render_windows())
        ttk.Button(filter_row, text="刷新窗口", command=self.refresh_windows, style="S1.TButton").pack(side="left")
        self.window_tree = ttk.Treeview(
            running, columns=("application", "title", "pid", "minimized", "operable"),
            show="headings", selectmode="browse", style="S1.Treeview",
        )
        for key, label, width in (
            ("application", "应用", 180), ("title", "当前窗口标题", 420),
            ("pid", "程序编号", 80), ("minimized", "最小化", 80),
            ("operable", "可操作", 100),
        ):
            self.window_tree.heading(key, text=label)
            self.window_tree.column(key, width=width, anchor="w")
        self.window_tree.pack(fill="both", expand=True)
        controls = ttk.Frame(running, style="S1.TFrame")
        controls.pack(fill="x", pady=(7, 0))
        ttk.Button(controls, text="切换到选中窗口…", command=self.switch_selected_running, style="S1.TButton").pack(side="left")
        ttk.Label(controls, text="最小化窗口会在确认后尝试恢复；Windows 可拒绝前台切换。", style="S1.Muted.TLabel").pack(side="left", padx=10)

        ttk.Label(
            workspace,
            text="仅按登记的完整可执行文件路径匹配现有应用窗口。目录项不会被匹配或打开；未能可靠匹配时显示未知，不会自动启动应用。",
            wraplength=990, style="S1.TLabel",
        ).pack(anchor="w", pady=(0, 6))
        workspace_controls = ttk.Frame(workspace, style="S1.TFrame")
        workspace_controls.pack(fill="x", pady=(0, 6))
        ttk.Button(workspace_controls, text="检查工作空间窗口", command=self.check_workspaces, style="S1.TButton").pack(side="left")
        ttk.Button(workspace_controls, text="切换到选中窗口…", command=self.switch_selected_workspace, style="S1.TButton").pack(side="left", padx=6)
        self.workspace_tree = ttk.Treeview(
            workspace, columns=("workspace", "application", "status", "title", "pid", "minimized", "operable"),
            show="headings", selectmode="browse", style="S1.Treeview",
        )
        for key, label, width in (
            ("workspace", "工作空间", 150), ("application", "登记应用", 170),
            ("status", "匹配状态", 95), ("title", "当前窗口标题", 380),
            ("pid", "程序编号", 80), ("minimized", "最小化", 80), ("operable", "可操作", 90),
        ):
            self.workspace_tree.heading(key, text=label)
            self.workspace_tree.column(key, width=width, anchor="w")
        self.workspace_tree.pack(fill="both", expand=True)

        footer = ttk.Frame(outer, style="S1.TFrame")
        footer.pack(fill="x", pady=(7, 0))
        ttk.Label(
            footer,
            text="需要排列窗口时，可使用 Windows 自带的贴靠布局功能。",
            style="S1.Muted.TLabel",
        ).pack(side="left", fill="x", expand=True)
        ttk.Button(footer, text="关闭面板", command=self.close, style="S1.TButton").pack(side="right")

    def refresh_windows(self) -> None:
        if self._closed:
            return
        self._listing_generation += 1
        self._invalidate_workspace_check(clear=True)
        if self._enumeration_future is not None and not self._enumeration_future.done():
            self.status.set("正在读取窗口；请稍候。")
            return
        self.status.set("正在按需枚举可见顶层窗口…")
        try:
            self._enumeration_future = self.executor.submit(self.service.enumerate_windows)
        except RuntimeError:
            self.status.set("窗口读取未能开始；应用正在关闭。")
            return
        self._watch_enumeration()

    def _watch_enumeration(self) -> None:
        if self._closed or self._enumeration_future is None:
            return
        if not self._enumeration_future.done():
            self._poll_id = self.window.after(80, self._watch_enumeration)
            return
        future, self._enumeration_future = self._enumeration_future, None
        self._poll_id = None
        try:
            listing = future.result()
        except Exception:
            self._listing = None
            self.status.set("窗口枚举失败；没有执行任何窗口操作。")
            self._render_windows()
            return
        self._listing = listing
        self._render_windows()
        if listing.enumeration_ok:
            suffix = f"；{listing.skipped_unidentified} 个不可访问窗口已安全跳过" if listing.skipped_unidentified else ""
            self.status.set(f"已读取 {len(listing.windows)} 个可交互顶层窗口{suffix}。")
        else:
            self.status.set(listing.reason or "窗口列表不完整；未匹配到的工作空间窗口会标记为未知。")

    def _render_windows(self) -> None:
        self.window_tree.delete(*self.window_tree.get_children())
        self._visible_windows.clear()
        if self._listing is None:
            return
        rows = filter_and_sort_windows(self._listing.windows, self.filter_var.get())
        for index, item in enumerate(rows):
            iid = f"window-{index}"
            self._visible_windows[iid] = item
            self.window_tree.insert("", "end", iid=iid, values=(
                item.application_name, item.title, item.identity.process_id,
                "是" if item.minimized else "否", "是" if item.operable else f"否（{item.reason}）",
            ))

    def check_workspaces(self) -> None:
        if self._listing is None:
            self.status.set("先刷新运行窗口，再检查工作空间。")
            return
        if self._enumeration_future is not None:
            self.status.set("窗口刷新尚未完成；完成后再检查工作空间。")
            return
        if (self._workspace_check_future is not None
                and not self._workspace_check_future.done()):
            self.status.set("工作空间检查仍在进行；请稍候。")
            return
        self.workspace_tree.delete(*self.workspace_tree.get_children())
        self._workspace_windows.clear()
        try:
            # WorkspaceService uses the Tk-owned SQLite connection. Read a
            # bounded immutable snapshot here; path/window matching is the
            # potentially slow part and runs on the existing worker executor.
            workspaces = self.service.workspaces.list_workspaces()
        except (sqlite3.Error, ValueError, OSError):
            self.status.set("工作空间配置读取失败；没有启动或切换任何应用。")
            return
        listing = self._listing
        self._workspace_check_generation += 1
        generation = self._workspace_check_generation
        self._workspace_check_listing_generation = self._listing_generation
        self._workspace_check_listing = listing
        try:
            self._workspace_check_future = self.executor.submit(
                match_workspace_windows, workspaces, listing,
            )
        except RuntimeError:
            self._workspace_check_future = None
            self.status.set("工作空间检查未能开始；应用正在关闭。")
            return
        self.status.set(
            f"正在按完整路径检查 {sum(len(row.get('items', ())) for row in workspaces)} "
            "个工作空间应用目标；不会自动启动或切换应用。"
        )
        self._watch_workspace_check(generation)

    def _watch_workspace_check(self, generation: int) -> None:
        if self._closed or generation != self._workspace_check_generation:
            return
        future = self._workspace_check_future
        if future is None:
            return
        if not future.done():
            try:
                self._workspace_check_poll_id = self.window.after(
                    80, lambda: self._watch_workspace_check(generation),
                )
            except tk.TclError:
                self._workspace_check_poll_id = None
            return
        self._workspace_check_poll_id = None
        self._workspace_check_future = None
        listing = self._workspace_check_listing
        listing_generation = self._workspace_check_listing_generation
        self._workspace_check_listing = None
        self._workspace_check_listing_generation = None
        if (listing is None or listing is not self._listing
                or listing_generation != self._listing_generation):
            self.status.set("窗口列表已更新；工作空间检查结果已作废，请重新检查。")
            return
        try:
            statuses = future.result()
        except Exception:
            self.status.set("工作空间窗口检查失败；没有启动或切换任何应用。")
            return
        self._render_workspace_statuses(statuses)

    def _render_workspace_statuses(self, statuses) -> None:
        labels = {"present": "已找到", "not_found": "未发现", "unknown": "未知"}
        row_index = 0
        for status in statuses:
            if status.windows:
                for window in status.windows:
                    iid = f"workspace-{row_index}"
                    row_index += 1
                    self._workspace_windows[iid] = window
                    self.workspace_tree.insert("", "end", iid=iid, values=(
                        status.workspace_name, status.application_name,
                        labels.get(status.status, "未知"), window.title,
                        window.identity.process_id, "是" if window.minimized else "否",
                        "是" if window.operable else "否",
                    ))
            else:
                self.workspace_tree.insert("", "end", iid=f"workspace-{row_index}", values=(
                    status.workspace_name, status.application_name,
                    labels.get(status.status, "未知"), "", "", "", "",
                ))
                row_index += 1
        self.status.set(f"已按完整路径检查 {len(statuses)} 个工作空间应用目标；不会自动启动未匹配的应用。")

    def _invalidate_workspace_check(self, *, clear: bool) -> None:
        self._workspace_check_generation += 1
        future, self._workspace_check_future = self._workspace_check_future, None
        self._workspace_check_listing = None
        self._workspace_check_listing_generation = None
        if future is not None:
            future.cancel()
        if self._workspace_check_poll_id is not None:
            try:
                self.window.after_cancel(self._workspace_check_poll_id)
            except tk.TclError:
                pass
            self._workspace_check_poll_id = None
        if clear:
            for row_id in self.workspace_tree.get_children():
                self.workspace_tree.delete(row_id)
            self._workspace_windows.clear()

    def switch_selected_running(self) -> None:
        selection = self.window_tree.selection()
        item = self._visible_windows.get(selection[0]) if selection else None
        self._request_switch(item)

    def switch_selected_workspace(self) -> None:
        selection = self.workspace_tree.selection()
        item = self._workspace_windows.get(selection[0]) if selection else None
        self._request_switch(item)

    def _request_switch(self, item: WindowInfo | None) -> None:
        if item is None:
            messagebox.showinfo("快速切换", "请选择一个已可靠匹配且当前可操作的运行窗口。", parent=self.window)
            return
        if not item.operable:
            messagebox.showinfo("快速切换", "该窗口当前不可操作；没有调用 Windows 激活接口。", parent=self.window)
            return
        if self._switch_future is not None and not self._switch_future.done():
            messagebox.showinfo("快速切换", "已有窗口切换请求正在处理；请等待其结果。", parent=self.window)
            return
        prompt = (
            f"将请求 Windows 切换到此窗口：\n\n"
            f"应用：{item.application_name}\n窗口：{item.title or '（无标题）'}\n"
            f"程序路径：{item.identity.executable_path}\n窗口实例：PID {item.identity.process_id}\n\n"
            "权限：desktop.window.activate（本次确认，仅一次尝试；技能状态会在执行前复核）。\n"
            "执行前会重新核验窗口身份。若目标最小化，将尝试恢复。Windows 可能拒绝前台切换。"
        )
        confirmed = messagebox.askyesno("确认本次窗口切换", prompt, parent=self.window)
        try:
            request = self.service.prepare_switch(item.identity, user_confirmed=confirmed)
        except (PermissionDenied, ValueError, sqlite3.Error, OSError) as exc:
            self.status.set(_safe_error_category(exc))
            if confirmed:
                messagebox.showerror("快速切换", _safe_error_category(exc), parent=self.window)
            return
        if request is None:
            self.status.set("本次切换已取消并留下本地状态记录。")
            return
        self._switch_request = request
        self._cancel_if_waiting = threading.Event()
        self.status.set("已确认一次性操作；正在重新核验授权与窗口身份…")
        try:
            self._switch_future = self.executor.submit(
                self.service.execute_switch, request, self._cancel_if_waiting,
            )
        except RuntimeError:
            self.service.cancel_request(request)
            self._switch_request = None
            self.status.set("窗口正在关闭；本次尚未开始的操作已取消。")
            return
        self._watch_switch()

    def _watch_switch(self) -> None:
        if self._closed or self._switch_future is None:
            return
        if not self._switch_future.done():
            self._poll_id = self.window.after(80, self._watch_switch)
            return
        future, self._switch_future = self._switch_future, None
        self._poll_id = None
        self._switch_request = None
        try:
            result = future.result()
        except PermissionDenied:
            self.status.set("执行前权限或窗口身份复核未通过；未切换窗口。")
        except Exception:
            self.status.set("窗口切换未能确认；请检查当前桌面和本地任务记录。")
        else:
            self.status.set(_result_message(result.category, result.restored, result.foreground_confirmed))

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        self._invalidate_workspace_check(clear=True)
        enumeration = self._enumeration_future
        self._enumeration_future = None
        if enumeration is not None:
            enumeration.cancel()
        if self._switch_future is not None and not self._switch_future.done():
            # The worker checks this before claiming the one-shot execution gate.
            # Once claimed, it safely finishes the one native call and records it.
            self._cancel_if_waiting.set()
        request = self._switch_request
        if request is not None:
            try:
                # The existing executor keeps this bounded DB cancellation off Tk.
                # Its authorization mutex orders cancellation against the claim.
                self.executor.submit(self.service.cancel_request, request)
            except RuntimeError:
                # Startup recovery cancels a still-unstarted, process-bound approval.
                pass
        self._switch_future = None
        self._switch_request = None
        if self._poll_id is not None:
            try:
                self.window.after_cancel(self._poll_id)
            except tk.TclError:
                pass
            self._poll_id = None
        self._visible_windows.clear()
        self._workspace_windows.clear()
        self._listing = None
        try:
            self.window.destroy()
        except tk.TclError:
            pass

    def close_from_app(self) -> None:
        self.close()


def _safe_error_category(error: BaseException) -> str:
    message = str(error).casefold()
    if "停用" in message:
        return "桌面窗口技能已停用；没有切换窗口。"
    if "队列已满" in message:
        return "本地任务队列已满；没有切换窗口。"
    if "已有待执行" in message:
        return "该窗口已有待执行或运行中的请求；没有重复提交。"
    return "授权、任务状态或本地存储校验失败；没有切换窗口。"


def _result_message(category: str, restored: bool, foreground_confirmed: bool) -> str:
    if foreground_confirmed:
        return "Windows 已确认目标窗口处于前台。"
    if category == "stale_window_identity":
        return "目标窗口已关闭或身份变化；没有对新窗口执行操作。"
    if category == "foreground_activation_denied":
        return "Windows 未允许前台切换；没有绕过系统限制。"
    if category == "foreground_not_confirmed":
        return "已请求切换，但 Windows 未确认目标窗口处于前台。"
    if category == "windows_only":
        return "窗口操作仅在 Windows 上可用。"
    if restored:
        return "已尝试恢复最小化窗口，但前台切换未确认。"
    return "窗口切换未成功；请查看本地任务结果。"
