"""Small Tkinter surface for authorized search and reviewed file rename plans."""

from __future__ import annotations

import json
import threading
import tkinter as tk
from concurrent.futures import Future
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from .file_operations import FileSearchOptions, RenamePreview, RenameRule
from .coordination import SchedulingWait
from .storage import LocalStore
from .tasking import (
    FileRenameRequest,
    FileSearchRequest,
    TaskService,
    execute_file_search_and_audit,
)
from .ui_copy import decision_label, event_label, reason_label, safe_error_message, skill_label, state_label, task_state_label
from .ui_preferences import create_scrolled_treeview


class FileWorkspaceWindow:
    def __init__(self, parent: tk.Misc, service: TaskService, store: LocalStore, executor) -> None:
        self.parent = parent
        self.service = service
        self.store = store
        self.executor = executor
        self.window = tk.Toplevel(parent)
        self.window.title("本地文件搜索与安全整理")
        self.window.geometry("1120x820")
        self.window.minsize(900, 650)
        self.window.protocol("WM_DELETE_WINDOW", self.close)
        self._directories: list[dict] = []
        self._hits: dict[str, str] = {}
        self._results_generation = 0
        self._active_search_generation: int | None = None
        self._refreshing_directories = False
        self._plan_task_id: str | None = None
        self._active_future: Future | None = None
        self._active_kind: str | None = None
        self._active_cancel: threading.Event | None = None
        self._active_task_id: str | None = None
        self._active_request: object | None = None
        self._waiting_request: tuple[str, object, threading.Event | None, str, int | None] | None = None
        self._waiting_cancel_uncertain_task_id: str | None = None
        self._poll_id: str | None = None
        self._current_options = FileSearchOptions()
        self._current_rule = RenameRule("prefix")
        self._rename_preview_dialog: tk.Toplevel | None = None
        self._rename_preview_preview: RenamePreview | None = None
        self._rename_preview_task_id: str | None = None
        self._rename_preview_resolving = False
        self._closing_after_task = False
        self._closed = False
        self._build()
        self.refresh_directories()
        self.refresh_plans()

    def _build(self) -> None:
        page = ttk.Frame(self.window, style="SB.TFrame")
        page.pack(fill="both", expand=True)
        self.page_canvas = tk.Canvas(
            page, background=ttk.Style(self.window).lookup("SB.TFrame", "background"),
            borderwidth=0, highlightthickness=0, takefocus=False,
        )
        self.page_canvas.pack(side="left", fill="both", expand=True)
        self.page_scrollbar = ttk.Scrollbar(
            page, orient="vertical", command=self.page_canvas.yview,
        )
        self.page_scrollbar.pack(side="right", fill="y")
        self.page_canvas.configure(yscrollcommand=self.page_scrollbar.set)
        outer = ttk.Frame(self.page_canvas, padding=10, style="SB.TFrame")
        self._page_canvas_window = self.page_canvas.create_window(
            (0, 0), window=outer, anchor="nw",
        )
        outer.bind("<Configure>", self._update_page_scrollregion, add="+")
        self.page_canvas.bind("<Configure>", self._resize_page_content, add="+")
        for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.page_canvas.bind(sequence, self._scroll_page, add="+")
        self._page_content = outer
        ttk.Label(outer, text="本地文件搜索与安全整理", style="SB.PageTitle.TLabel").pack(anchor="w")
        self.page_intro_label = ttk.Label(
            outer,
            text="仅按需扫描你登记的本地目录；搜索读取文件名和元数据，不读取正文。重命名逐项预览、再次确认并记录结果。",
            wraplength=1050, style="SB.Subtitle.TLabel",
        )
        self.page_intro_label.pack(anchor="w", pady=(0, 8))

        roots = ttk.LabelFrame(outer, text="授权目录", padding=8, style="SB.Card.TLabelframe")
        roots.pack(fill="x", pady=(0, 8))
        self.directory_var = tk.StringVar()
        directory_row = ttk.Frame(roots, style="SB.CardInner.TFrame")
        directory_row.pack(fill="x")
        self.directory_combo = ttk.Combobox(directory_row, textvariable=self.directory_var, state="readonly")
        self.directory_combo.pack(side="left", fill="x", expand=True)
        self.directory_combo.bind("<<ComboboxSelected>>", self._on_directory_selection_changed)
        ttk.Button(directory_row, text="登记本地目录…", command=self.register_directory).pack(side="left", padx=(6, 0))
        permission_actions = ttk.Frame(roots, style="SB.CardInner.TFrame")
        permission_actions.pack(fill="x", pady=(6, 0))
        ttk.Button(permission_actions, text="停用 / 恢复目录", command=self.toggle_directory).pack(side="left")
        ttk.Button(permission_actions, text="切换搜索授权", command=lambda: self.toggle_grant("file.search", "filesystem.search")).pack(side="left", padx=(6, 0))
        ttk.Button(permission_actions, text="切换重命名授权", command=lambda: self.toggle_grant("file.rename", "filesystem.rename")).pack(side="left", padx=(6, 0))
        ttk.Button(permission_actions, text="切换打开目录授权", command=lambda: self.toggle_grant("filesystem.open_directory", "filesystem.open_directory")).pack(side="left", padx=(6, 0))

        search = ttk.LabelFrame(outer, text="只读搜索条件", padding=8, style="SB.Card.TLabelframe")
        search.pack(fill="x", pady=(0, 8))
        self.keyword_var = tk.StringVar()
        self.extensions_var = tk.StringVar()
        self.minimum_size_var = tk.StringVar()
        self.maximum_size_var = tk.StringVar()
        self.after_var = tk.StringVar()
        self.before_var = tk.StringVar()
        self.sort_var = tk.StringVar(value="name")
        row1 = ttk.Frame(search, style="SB.CardInner.TFrame")
        row1.pack(fill="x")
        for label, variable, width in (
            ("名称关键词", self.keyword_var, 20),
            ("扩展名（逗号分隔）", self.extensions_var, 18),
        ):
            ttk.Label(row1, text=label).pack(side="left", padx=(0, 3))
            ttk.Entry(row1, textvariable=variable, width=width).pack(side="left", padx=(0, 10))
        self.advanced_filters_var = tk.BooleanVar(value=False)
        self.advanced_filters_toggle = ttk.Checkbutton(
            search, text="更多筛选条件（文件大小、修改时间）",
            variable=self.advanced_filters_var, command=self._toggle_advanced_filters,
        )
        self.advanced_filters_toggle.pack(anchor="w", pady=(5, 0))
        self.advanced_filters_frame = ttk.Frame(search, style="SB.CardInner.TFrame")
        row2 = ttk.Frame(self.advanced_filters_frame, style="SB.CardInner.TFrame")
        row2.pack(fill="x")
        for label, variable, width in (
            ("最小字节数", self.minimum_size_var, 12),
            ("最大字节数", self.maximum_size_var, 12),
        ):
            ttk.Label(row2, text=label).pack(side="left", padx=(0, 3))
            ttk.Entry(row2, textvariable=variable, width=width).pack(side="left", padx=(0, 10))
        row3 = ttk.Frame(self.advanced_filters_frame, style="SB.CardInner.TFrame")
        row3.pack(fill="x", pady=(5, 0))
        ttk.Label(row3, text="修改时间起（ISO 8601）").pack(side="left")
        ttk.Entry(row3, textvariable=self.after_var, width=24).pack(side="left", padx=(4, 10))
        ttk.Label(row3, text="止（ISO 8601）").pack(side="left")
        ttk.Entry(row3, textvariable=self.before_var, width=24).pack(side="left", padx=(4, 10))
        row4 = ttk.Frame(search, style="SB.CardInner.TFrame")
        row4.pack(fill="x", pady=(6, 0))
        # The common name/extension filters and search actions remain visible;
        # less-used size/time constraints are available on demand above.
        self.search_filter_rows = (row1, row4)
        ttk.Label(row4, text="排序").pack(side="left")
        ttk.Combobox(
            row4, textvariable=self.sort_var, values=("name", "path", "size", "modified"),
            state="readonly", width=11,
        ).pack(side="left", padx=(4, 10))
        self.page_var = tk.IntVar(value=1)
        ttk.Label(row4, text="每页").pack(side="left")
        self.page_size_var = tk.StringVar(value="50")
        ttk.Combobox(
            row4, textvariable=self.page_size_var, values=("25", "50", "100", "200"),
            state="readonly", width=6,
        ).pack(side="left", padx=4)
        self.search_button = ttk.Button(
            row4, text="搜索", command=self.start_search, style="SB.Primary.TButton",
        )
        self.search_button.pack(side="left", padx=(4, 4))
        self.cancel_button = ttk.Button(row4, text="取消当前任务", command=self.cancel_active, state="disabled")
        self.cancel_button.pack(side="left")
        self.retry_button = ttk.Button(row4, text="重试等待任务", command=self.retry_waiting, state="disabled")
        self.retry_button.pack(side="left", padx=(5, 0))

        results_frame = ttk.LabelFrame(
            outer, text="搜索结果（支持单项或多项选择）", padding=6, style="SB.Card.TLabelframe",
        )
        results_frame.pack(fill="both", expand=True)
        columns = ("name", "extension", "size", "modified", "path")
        self.results, self.results_vscroll, self.results_hscroll = create_scrolled_treeview(
            results_frame, columns=columns, show="headings", selectmode="extended", horizontal=True,
        )
        self.results_frame = results_frame
        for name, label, width in (
            ("name", "文件名", 230), ("extension", "扩展名", 90),
            ("size", "字节数", 100), ("modified", "修改时间 UTC", 180),
            ("path", "本地路径", 470),
        ):
            self.results.heading(name, text=label)
            self.results.column(name, width=width, anchor="w")
        results_frame.bind("<Configure>", self._resize_result_columns, add="+")
        self.results.bind("<Double-1>", lambda _event: self.open_containing_directory())

        result_controls = ttk.Frame(results_frame, style="SB.CardInner.TFrame")
        result_controls.pack(fill="x", pady=(6, 0))
        self.result_status = tk.StringVar(value="尚未搜索")
        ttk.Label(result_controls, textvariable=self.result_status, style="SB.Subtitle.TLabel").pack(side="left", fill="x", expand=True)
        ttk.Button(result_controls, text="上一页", command=lambda: self.change_page(-1)).pack(side="left", padx=2)
        ttk.Button(result_controls, text="下一页", command=lambda: self.change_page(1)).pack(side="left", padx=2)
        ttk.Button(result_controls, text="打开文件所在目录", command=self.open_containing_directory).pack(side="left", padx=(6, 2))
        ttk.Button(result_controls, text="按扩展名整理建议", command=self.show_organization_suggestions).pack(side="left", padx=2)

        rename = ttk.LabelFrame(outer, text="批量重命名预览", padding=8, style="SB.Card.TLabelframe")
        rename.pack(fill="x", pady=(8, 4))
        self.rule_var = tk.StringVar(value="添加前缀")
        self.rule_value_var = tk.StringVar()
        self.replacement_var = tk.StringVar()
        self.sequence_var = tk.StringVar(value="1")
        self.width_var = tk.StringVar(value="3")
        rule_row = ttk.Frame(rename, style="SB.CardInner.TFrame")
        rule_row.pack(fill="x")
        ttk.Label(rule_row, text="规则").pack(side="left")
        ttk.Combobox(
            rule_row, textvariable=self.rule_var,
            values=("添加前缀", "添加后缀", "查找并替换", "连续编号"),
            state="readonly", width=14,
        ).pack(side="left", padx=(4, 8))
        ttk.Label(rule_row, text="前缀 / 后缀 / 查找文本").pack(side="left")
        ttk.Entry(rule_row, textvariable=self.rule_value_var, width=20).pack(side="left", padx=4)
        value_row = ttk.Frame(rename, style="SB.CardInner.TFrame")
        value_row.pack(fill="x", pady=(6, 0))
        self.rename_input_rows = (rule_row, value_row)
        ttk.Label(value_row, text="替换文本 / 编号前缀").pack(side="left")
        ttk.Entry(value_row, textvariable=self.replacement_var, width=18).pack(side="left", padx=4)
        ttk.Label(value_row, text="起始编号").pack(side="left")
        ttk.Entry(value_row, textvariable=self.sequence_var, width=5).pack(side="left", padx=3)
        ttk.Label(value_row, text="位数").pack(side="left")
        ttk.Entry(value_row, textvariable=self.width_var, width=4).pack(side="left", padx=3)
        self.rename_preview_button = ttk.Button(rename, text="生成计划预览", command=self.preview_rename)
        self.rename_preview_button.pack(anchor="e", pady=(6, 0))
        ttk.Label(
            outer,
            text="规则默认保留扩展名。系统目录、网络/云同步目录、链接和跨目录移动不支持；不覆盖已有文件。",
            style="SB.Subtitle.TLabel",
        ).pack(anchor="w", pady=(0, 8))

        history = ttk.LabelFrame(outer, text="最近文件任务与恢复检查", padding=6, style="SB.Card.TLabelframe")
        history.pack(fill="x")
        self.plans, self.plans_vscroll, self.plans_hscroll = create_scrolled_treeview(
            history, columns=("state", "created", "count"), show="headings", height=4,
        )
        for key, label, width in (
            ("state", "当前状态", 180), ("created", "创建时间", 220), ("count", "项目数", 90),
        ):
            self.plans.heading(key, text=label)
            self.plans.column(key, width=width, anchor="w")
        plan_buttons = ttk.Frame(history, style="SB.CardInner.TFrame")
        plan_buttons.pack(fill="x", pady=(4, 0))
        ttk.Button(plan_buttons, text="刷新任务", command=self.refresh_plans).pack(side="left")
        ttk.Button(plan_buttons, text="检查异常中断文件状态", command=self.inspect_selected_recovery).pack(side="left", padx=4)
        ttk.Button(plan_buttons, text="重新预览可安全继续项", command=self.prepare_selected_recovery).pack(side="left")
        ttk.Button(plan_buttons, text="查看详细记录（高级）", command=self.show_selected_plan_details).pack(side="left", padx=4)

        self._bind_page_scroll_support(outer)
        self._update_page_scrollregion()

    def _toggle_advanced_filters(self) -> None:
        if self.advanced_filters_var.get():
            self.advanced_filters_frame.pack(fill="x", pady=(4, 0), before=self.search_filter_rows[1])
        else:
            self.advanced_filters_frame.pack_forget()
        try:
            self.window.after_idle(self._update_page_scrollregion)
        except tk.TclError:
            self._update_page_scrollregion()

    def _resize_result_columns(self, _event=None) -> None:
        try:
            available = max(360, self.results.winfo_width() - 2)
            widths = {
                "name": max(100, int(available * 0.20)),
                "extension": max(55, int(available * 0.08)),
                "size": max(65, int(available * 0.10)),
                "modified": max(110, int(available * 0.17)),
            }
            widths["path"] = max(100, available - sum(widths.values()))
            for name, width in widths.items():
                self.results.column(name, width=width)
        except (AttributeError, tk.TclError, TypeError, ValueError):
            pass

    def _update_page_scrollregion(self, _event=None) -> None:
        try:
            self.page_canvas.configure(scrollregion=self.page_canvas.bbox("all"))
        except tk.TclError:
            pass

    def _resize_page_content(self, event) -> None:
        try:
            self.page_canvas.itemconfigure(self._page_canvas_window, width=max(1, event.width))
            self.page_intro_label.configure(wraplength=max(320, event.width - 24))
            self._update_page_scrollregion()
        except tk.TclError:
            pass

    def _bind_page_scroll_support(self, widget) -> None:
        try:
            if not isinstance(widget, (tk.Listbox, tk.Text, ttk.Treeview, ttk.Combobox, ttk.Spinbox)):
                for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
                    widget.bind(sequence, self._scroll_page, add="+")
            widget.bind("<FocusIn>", self._reveal_page_focus, add="+")
            for child in widget.winfo_children():
                self._bind_page_scroll_support(child)
        except tk.TclError:
            pass

    def _scroll_page(self, event):
        try:
            if getattr(event, "num", None) == 4:
                amount = -1
            elif getattr(event, "num", None) == 5:
                amount = 1
            else:
                delta = int(getattr(event, "delta", 0) or 0)
                amount = -1 if delta > 0 else 1
                if delta and abs(delta) >= 120:
                    amount = -max(1, abs(delta) // 120) if delta > 0 else max(1, abs(delta) // 120)
            self.page_canvas.yview_scroll(amount, "units")
        except (tk.TclError, TypeError, ValueError):
            pass
        return "break"

    def _reveal_page_focus(self, event) -> None:
        try:
            self.page_canvas.update_idletasks()
            widget = event.widget
            top = self.page_canvas.canvasy(
                widget.winfo_rooty() - self.page_canvas.winfo_rooty(),
            )
            bottom = top + max(1, widget.winfo_height())
            visible_top = self.page_canvas.canvasy(0)
            visible_height = max(1, self.page_canvas.winfo_height())
            visible_bottom = visible_top + visible_height
            content_height = max(1, self._page_content.winfo_height())
            if top < visible_top:
                self.page_canvas.yview_moveto(max(0.0, top / content_height))
            elif bottom > visible_bottom:
                target = max(0.0, (bottom - visible_height) / content_height)
                self.page_canvas.yview_moveto(min(1.0, target))
        except (AttributeError, tk.TclError, TypeError, ValueError):
            pass

    def apply_theme_background(self, background: str) -> None:
        """Keep the non-ttk scroll surface aligned with the shared UI theme."""
        try:
            self.page_canvas.configure(background=background)
            self.window.configure(background=background)
        except tk.TclError:
            pass

    def _selected_directory(self) -> dict | None:
        index = self.directory_combo.current()
        if index < 0 or index >= len(self._directories):
            messagebox.showinfo("本地文件", "请先登记并选择一个授权目录。", parent=self.window)
            return None
        return self._directories[index]

    def refresh_directories(self) -> None:
        self._directories = self.store.list_file_directories()
        values = []
        selected_id = None
        old_index = self.directory_combo.current()
        if 0 <= old_index < len(self._directories):
            selected_id = int(self._directories[old_index]["id"])
        for item in self._directories:
            grants = {grant["permission"]: bool(grant["enabled"]) for grant in item["grants"]}
            state = "已启用" if item["enabled"] else "已停用"
            values.append(
                f"{state}｜搜索:{'允许' if grants.get('filesystem.search') else '未授权'}｜"
                f"重命名:{'允许' if grants.get('filesystem.rename') else '未授权'}｜"
                f"打开目录:{'允许' if grants.get('filesystem.open_directory') else '未授权'}｜{item['canonical_path']}"
            )
        self._refreshing_directories = True
        try:
            self.directory_combo.configure(values=values)
            if not values:
                self.directory_var.set("")
            else:
                index = next((i for i, item in enumerate(self._directories) if item["id"] == selected_id), 0)
                self.directory_combo.current(index)
        finally:
            self._refreshing_directories = False

    def _on_directory_selection_changed(self, _event=None) -> None:
        if not self._refreshing_directories:
            self._invalidate_search_results("已切换授权目录；旧搜索结果已清除。")

    def _invalidate_search_results(self, message: str) -> None:
        self._results_generation += 1
        status_message = message
        if self._active_kind == "search" and self._active_cancel is not None:
            self._active_cancel.set()
        if self._waiting_request is not None and self._waiting_request[0] == "search":
            kind, request, cancel_event, task_id, search_generation = self._waiting_request
            try:
                self.service.cancel_task(task_id)
            except Exception as exc:
                self._retain_waiting_task_after_cancel_failure(
                    kind, request, cancel_event, task_id, search_generation,
                    "目录或授权已变化；旧搜索结果已清除。", exc,
                )
                self.refresh_plans()
                status_message = (
                    f"{message}排队任务取消状态未知；不能重试执行。"
                    "请再次尝试取消，并在详细记录中核对当前状态。"
                    f"任务编号：{task_id}。"
                )
            else:
                self._waiting_request = None
                self._waiting_cancel_uncertain_task_id = None
                self._active_request = None
                self.retry_button.configure(state="disabled")
                self.cancel_button.configure(state="disabled")
        for row_id in self.results.get_children():
            self.results.delete(row_id)
        self._hits.clear()
        self.result_status.set(status_message)

    def _retain_waiting_task_after_cancel_failure(
        self,
        kind: str,
        request: object,
        cancel_event: threading.Event | None,
        task_id: str,
        search_generation: int | None,
        context: str,
        error: Exception,
    ) -> None:
        """Keep an unconfirmed queued task visible and prevent accidental retry."""
        self._waiting_request = (kind, request, cancel_event, task_id, search_generation)
        self._waiting_cancel_uncertain_task_id = task_id
        # A close request cannot outlive an unconfirmed cancellation: keep the
        # task controls and its status visible until the user resolves it.
        self._closing_after_task = False
        self._active_request = request
        self.retry_button.configure(state="disabled")
        self.cancel_button.configure(state="normal")
        self.result_status.set(
            f"{context}排队任务取消状态未知；不能重试执行。"
            "请再次尝试取消，并在详细记录中核对当前状态。"
            f"任务编号：{task_id}。"
        )

    def register_directory(self) -> None:
        path = filedialog.askdirectory(parent=self.window, title="选择明确授权的本地目录")
        if not path:
            return
        allow_search = messagebox.askyesno(
            "本地目录授权", "允许文件搜索功能在此目录及其子目录中读取文件名和基础信息吗？\n不会读取文件正文。",
            parent=self.window,
        )
        allow_rename = messagebox.askyesno(
            "写入授权确认", "另行允许文件重命名功能在此目录内更改你选定的普通文件名吗？\n每个计划仍需逐项预览并再次确认。",
            parent=self.window,
        )
        allow_open_directory = messagebox.askyesno(
            "打开目录授权", "允许掌灯在你主动确认后通过 Windows 打开此目录吗？\n工作空间和收藏不会替代这项授权。",
            parent=self.window,
        )
        if not allow_search and not allow_rename and not allow_open_directory:
            return
        try:
            self.service.register_file_directory(
                path, allow_search=allow_search, allow_rename=allow_rename,
                allow_open_directory=allow_open_directory,
            )
        except (OSError, ValueError) as exc:
            messagebox.showerror("目录未授权", safe_error_message("当前操作", exc), parent=self.window)
            return
        self._invalidate_search_results("目录登记已变化；旧搜索结果已清除。")
        self.refresh_directories()

    def toggle_directory(self) -> None:
        item = self._selected_directory()
        if item is None:
            return
        enabled = not bool(item["enabled"])
        action = "恢复此目录授权？" if enabled else (
            "停用此目录的所有文件权限？\n"
            "已进入单项文件操作区间的项目会完成；撤权提交前若下一项先取得提交点，也会先完成。"
        )
        if not messagebox.askyesno("确认目录权限变更", action, parent=self.window):
            return
        try:
            self.service.set_file_directory_enabled(int(item["id"]), enabled)
        except Exception as exc:
            messagebox.showerror("目录权限未改变", safe_error_message("当前操作", exc), parent=self.window)
            return
        self._invalidate_search_results("目录权限已变化；旧搜索结果已清除。")
        self.refresh_directories()

    def toggle_grant(self, skill_id: str, permission: str) -> None:
        item = self._selected_directory()
        if item is None:
            return
        grant = next((grant for grant in item["grants"] if grant["skill_id"] == skill_id), None)
        if grant is None:
            messagebox.showinfo("目录权限", "此技能尚未登记此项权限。重新登记目录并选择对应权限。", parent=self.window)
            return
        enabled = not bool(grant["enabled"])
        action = "重新授权" if enabled else "撤销"
        timing = (
            "尚未执行的文件项会在运行前重新检查新授权。"
            if enabled else
            "撤权成功提交后，尚未进入单项执行区间的文件项会被拒绝。"
            "写入先取得提交点时该项会完成；等待超时会明确报告撤权未提交。"
        )
        if not messagebox.askyesno(
            "确认目录权限变更",
            f"{action}此目录的 {permission} 权限？\n{timing}",
            parent=self.window,
        ):
            return
        try:
            self.service.set_file_directory_grant(int(item["id"]), skill_id, permission, enabled)
        except Exception as exc:
            messagebox.showerror("目录权限未改变", safe_error_message("当前操作", exc), parent=self.window)
            return
        self._invalidate_search_results("目录权限已变化；旧搜索结果已清除。")
        self.refresh_directories()

    @staticmethod
    def _parse_datetime(value: str) -> datetime | None:
        value = value.strip()
        if not value:
            return None
        result = datetime.fromisoformat(value)
        if result.tzinfo is None:
            raise ValueError("修改时间必须包含时区，例如 2026-10-22T12:00:00+00:00")
        return result

    def _options(self, page: int | None = None) -> FileSearchOptions:
        minimum = self.minimum_size_var.get().strip()
        maximum = self.maximum_size_var.get().strip()
        return FileSearchOptions(
            keyword=self.keyword_var.get().strip(),
            extensions=tuple(value.strip() for value in self.extensions_var.get().split(",") if value.strip()),
            minimum_size=int(minimum) if minimum else None,
            maximum_size=int(maximum) if maximum else None,
            modified_after_utc=self._parse_datetime(self.after_var.get()),
            modified_before_utc=self._parse_datetime(self.before_var.get()),
            sort_by=self.sort_var.get(),
            page=page or self.page_var.get(),
            page_size=int(self.page_size_var.get()),
        )

    def start_search(self, page: int | None = None) -> None:
        if self._waiting_request is not None:
            self.retry_waiting()
            return
        if self._active_future is not None and not self._active_future.done():
            messagebox.showinfo("本地文件搜索", "已有文件任务正在运行，请等待或取消后再操作。", parent=self.window)
            return
        directory = self._selected_directory()
        if directory is None:
            return
        try:
            options = self._options(page)
            request = self.service.prepare_file_search(int(directory["id"]), options)
            cancel_event = threading.Event()
            future = self.executor.submit(
                execute_file_search_and_audit,
                self.store.database_path, self.service.sample_interval_seconds,
                request, cancel_event,
            )
            self._invalidate_search_results("搜索中…旧结果已清除。")
        except Exception as exc:
            messagebox.showerror("搜索未能开始", safe_error_message("当前操作", exc), parent=self.window)
            return
        self.page_var.set(options.page)
        self._current_options = options
        self._active_future = future
        self._active_kind = "search"
        self._active_request = request
        self._active_cancel = cancel_event
        self._active_task_id = request.authorization.task_id
        self._active_search_generation = self._results_generation
        self.cancel_button.configure(state="normal")
        self.result_status.set("搜索中…旧结果已清除；只遍历此授权目录，扫描有最大深度与项目数限制。")
        self._schedule_poll()

    def change_page(self, delta: int) -> None:
        new_page = self.page_var.get() + delta
        if new_page < 1:
            return
        self.start_search(new_page)

    def cancel_active(self) -> None:
        if self._waiting_request is not None:
            kind, request, cancel_event, task_id, search_generation = self._waiting_request
            try:
                if kind == "rename":
                    self.service.cancel_file_plan(task_id)
                else:
                    self.service.cancel_task(task_id)
            except Exception as exc:
                self._retain_waiting_task_after_cancel_failure(
                    kind, request, cancel_event, task_id, search_generation,
                    "排队任务取消失败。", exc,
                )
                self.refresh_plans()
                messagebox.showwarning("不能取消排队任务", safe_error_message("当前操作", exc , uncertain=True), parent=self.window)
                return
            self._waiting_request = None
            self._waiting_cancel_uncertain_task_id = None
            self._active_request = None
            self.retry_button.configure(state="disabled")
            self.cancel_button.configure(state="disabled")
            self.result_status.set("排队任务已取消；没有开始文件遍历或写入。")
            self.refresh_plans()
            return
        if self._active_kind == "search" and self._active_cancel is not None:
            self._active_cancel.set()
            self.result_status.set("正在停止搜索并记录取消状态…")
        elif self._active_kind == "rename" and self._active_task_id is not None:
            try:
                self.service.cancel_file_plan(self._active_task_id)
                self.result_status.set("已请求停止批次；当前文件操作完成后会停止后续项目。")
            except Exception as exc:
                messagebox.showwarning("不能取消当前计划", safe_error_message("当前操作", exc , uncertain=True), parent=self.window)

    def _schedule_poll(self) -> None:
        if self._poll_id is None and not self._closed:
            self._poll_id = self.parent.after(120, self._poll)

    def _poll(self) -> None:
        self._poll_id = None
        future = self._active_future
        if future is None:
            return
        if not future.done():
            self._schedule_poll()
            return
        kind, task_id = self._active_kind, self._active_task_id
        request, cancel_event = self._active_request, self._active_cancel
        search_generation = self._active_search_generation
        self._active_search_generation = None
        self._active_future = None
        self._active_kind = None
        self._active_cancel = None
        self._active_task_id = None
        self.cancel_button.configure(state="disabled")
        try:
            result = future.result()
        except SchedulingWait as exc:
            current_task = self.store.get_task(str(task_id)) if task_id else None
            if kind == "search" and search_generation != self._results_generation:
                cancel_error = None
                if task_id and current_task is not None and current_task["status"] == "pending":
                    try:
                        self.service.cancel_task(str(task_id))
                    except Exception as cancel_exc:
                        cancel_error = cancel_exc
                elif task_id and current_task is None:
                    cancel_error = RuntimeError("任务记录当前不可读取")
                if cancel_error is not None:
                    self._retain_waiting_task_after_cancel_failure(
                        kind, request, cancel_event, str(task_id), search_generation,
                        "目录或授权已变化；旧搜索结果未显示。", cancel_error,
                    )
                else:
                    if current_task is None:
                        state = "未知"
                    else:
                        state = str(current_task["status"])
                    if state not in {"cancelled", "failed", "completed"}:
                        self._waiting_request = (
                            kind, request, cancel_event, str(task_id), search_generation,
                        )
                        self._closing_after_task = False
                        self._active_request = request
                        self.retry_button.configure(state="disabled")
                        self.cancel_button.configure(state="normal")
                        self.result_status.set(
                            f"目录或授权已变化；旧搜索不会重试，当前状态：{task_state_label(state)}。"
                            "请在详细记录中核对任务队列。"
                        )
                    else:
                        self._waiting_request = None
                        self._waiting_cancel_uncertain_task_id = None
                        self._active_request = None
                        self.retry_button.configure(state="disabled")
                        self.cancel_button.configure(state="disabled")
                        self.result_status.set(
                            f"目录或授权已变化；旧搜索未重试，当前状态：{task_state_label(state)}。"
                        )
                self.refresh_plans()
                if self._closing_after_task:
                    self._destroy()
                return
            if self._closing_after_task:
                if task_id and current_task is None:
                    self._retain_waiting_task_after_cancel_failure(
                        str(kind), request, cancel_event, str(task_id), search_generation,
                        "关闭期间无法读取排队任务状态。",
                        RuntimeError("任务记录当前不可读取"),
                    )
                    self.refresh_plans()
                    return
                status = str(current_task["status"]) if current_task is not None else "unknown"
                cancelable_states = {"pending", "awaiting_authorization"}
                if kind != "rename":
                    cancelable_states.add("deferred")
                if task_id and current_task is not None and status in cancelable_states:
                    try:
                        if kind == "rename":
                            self.service.cancel_file_plan(str(task_id))
                        else:
                            self.service.cancel_task(str(task_id))
                    except Exception as cancel_exc:
                        self._retain_waiting_task_after_cancel_failure(
                            str(kind), request, cancel_event, str(task_id), search_generation,
                            "关闭期间未能确认排队任务已取消。", cancel_exc,
                        )
                        self.refresh_plans()
                        return
                    self._destroy()
                    return
                if status in {"cancelled", "failed", "completed"}:
                    self._destroy()
                    return
                if kind is not None and request is not None and task_id:
                    self._retain_waiting_task_after_cancel_failure(
                        kind, request, cancel_event, str(task_id), search_generation,
                        "关闭期间，排队任务最终状态尚未确认。",
                        RuntimeError(f"不能安全确认任务 {task_id} 已停止"),
                    )
                    self.refresh_plans()
                    return
                self._closing_after_task = False
                self.result_status.set("关闭已暂缓；当前文件任务状态无法确认，请检查任务记录。")
                return
            if (kind is not None and request is not None and current_task is not None
                    and current_task["status"] == "pending"
                    and current_task["execution_attempted_at_utc"] is None):
                # Admission was denied before traversal or the first filesystem
                # authorization commit point. Keep this exact one-shot request.
                self._waiting_request = (
                    kind, request, cancel_event, str(task_id), search_generation,
                )
                self._waiting_cancel_uncertain_task_id = None
                self._active_request = request
                self.cancel_button.configure(state="normal")
                self.retry_button.configure(state="normal")
                self.result_status.set(
                    f"尚未开始文件读取或写入；任务仍在本地队列。等待原因：{reason_label(getattr(exc, 'reason_code', None))}"
                )
            else:
                self._active_request = None
                self.result_status.set("调度等待期间任务状态发生变化；请查看计划与队列记录。")
            self.refresh_plans()
            if self._closing_after_task:
                self._destroy()
            return
        except Exception as exc:
            self._active_request = None
            current_task = self.store.get_task(str(task_id)) if task_id else None
            if current_task is not None and current_task["status"] == "cancelled":
                self.result_status.set("文件任务已取消；未执行的文件保持原样。")
                self.refresh_plans()
                if self._closing_after_task:
                    self._destroy()
                return
            self.result_status.set(safe_error_message("文件任务", exc))
            if task_id:
                if kind == "search":
                    self.service.fail_file_search(task_id, str(exc))
                elif kind == "rename":
                    self.service.fail_file_plan_before_claim(task_id, str(exc))
            messagebox.showerror("文件任务失败", safe_error_message("当前操作", exc), parent=self.window)
        else:
            self._active_request = None
            self._waiting_request = None
            self.retry_button.configure(state="disabled")
            if kind == "search" and search_generation != self._results_generation:
                self.result_status.set("目录或授权已变化；旧搜索结果已丢弃，请重新搜索。")
                self.refresh_plans()
                if self._closing_after_task:
                    self._destroy()
                return
            if kind == "search":
                for row_id in self.results.get_children():
                    self.results.delete(row_id)
                self._hits.clear()
                for hit in result.hits:
                    row_id = self.results.insert(
                        "", "end", values=(hit.name, hit.extension or "（无扩展名）", hit.size,
                                           hit.modified_at_utc.isoformat(timespec="seconds"), hit.path),
                    )
                    self._hits[row_id] = hit.path
                errors = f"；读取错误 {len(result.errors)} 项" if result.errors else ""
                self.result_status.set(
                    f"匹配 {result.total_matches} 项｜扫描 {result.scanned_entries} 项｜"
                    f"跳过链接/联接点 {result.skipped_links} 项{errors}"
                    f"{'｜结果受资源上限截断' if result.truncated else ''}"
                    f"{'｜已取消' if result.cancelled else ''}"
                )
                if result.errors:
                    messagebox.showwarning(
                        "部分目录无法读取",
                        f"搜索已完成，但有 {len(result.errors)} 项无法读取。请检查目录是否仍存在且已授权，再决定是否重新搜索。",
                        parent=self.window,
                    )
            elif kind == "rename":
                self.result_status.set(
                    f"重命名任务结束｜成功 {result['succeeded']}｜失败 {result['failed']}｜"
                    f"状态未知 {result['unknown']}｜未尝试 {result['not_attempted']}"
                )
                messagebox.showinfo("重命名任务记录", self.result_status.get(), parent=self.window)
        self.refresh_plans()
        if self._closing_after_task:
            self._destroy()

    def _selected_paths(self) -> list[str]:
        return [self._hits[row_id] for row_id in self.results.selection() if row_id in self._hits]

    def open_containing_directory(self) -> None:
        directory = self._selected_directory()
        paths = self._selected_paths()
        if directory is None or not paths:
            messagebox.showinfo("打开目录", "请先选择一个搜索结果。", parent=self.window)
            return
        try:
            self.service.open_file_containing_directory(int(directory["id"]), paths[0])
        except Exception as exc:
            messagebox.showerror("不能打开文件目录", safe_error_message("当前操作", exc), parent=self.window)

    def show_organization_suggestions(self) -> None:
        directory = self._selected_directory()
        paths = self._selected_paths()
        if directory is None or not paths:
            messagebox.showinfo("整理建议", "请先选择一个或多个搜索结果。", parent=self.window)
            return
        try:
            suggestions = self.service.suggest_file_organization(int(directory["id"]), paths)
        except Exception as exc:
            messagebox.showerror("无法生成建议", safe_error_message("当前操作", exc), parent=self.window)
            return
        text = "按扩展名生成的只读方案；没有创建目录或移动文件：\n\n"
        text += "\n".join(
            f"{Path(item.source_path).name} → {Path(item.suggested_path).name}｜"
            f"{'可作为整理建议' if item.status in {'ready', 'suggested', 'ok'} else '当前不能用于整理'}"
            for item in suggestions
        )
        messagebox.showinfo("整理建议预览", text, parent=self.window)

    def _rule(self) -> RenameRule:
        labels = {
            "添加前缀": "prefix", "添加后缀": "suffix",
            "查找并替换": "replace", "连续编号": "sequence",
        }
        return RenameRule(
            mode=labels[self.rule_var.get()],
            value=self.rule_value_var.get(),
            replacement=self.replacement_var.get(),
            start_number=int(self.sequence_var.get()),
            width=int(self.width_var.get()),
            keep_extension=True,
        )

    def _focus_existing_rename_preview(self) -> bool:
        dialog = self._rename_preview_dialog
        if dialog is None:
            return False
        try:
            if dialog.winfo_exists():
                dialog.lift()
                return True
        except (AttributeError, tk.TclError):
            self.result_status.set(
                "重命名预览窗口状态未知；预览仍保留，取消状态尚未核实。"
            )
            return True
        preview = self._rename_preview_preview
        if preview is None:
            self.result_status.set(
                "重命名预览窗口已关闭，但任务状态仍未知；记录已保留供再次检查。"
            )
            return True
        self._close_rename_preview(preview, dialog)
        return True

    def _release_rename_preview(self, dialog: tk.Toplevel) -> None:
        if self._rename_preview_dialog is dialog:
            self._rename_preview_dialog = None
            self._rename_preview_preview = None
            self._rename_preview_task_id = None
            self._rename_preview_resolving = False

    def _close_rename_preview(
        self, preview: RenamePreview, dialog: tk.Toplevel, *, notify: bool = True,
    ) -> None:
        if self._rename_preview_dialog is not dialog or self._rename_preview_resolving:
            return
        self._rename_preview_resolving = True
        task_id = str(preview.task_id or "")
        try:
            if not task_id:
                raise RuntimeError("预览没有可核对的任务 ID")
            task = self.store.get_task(task_id)
            if task is None:
                raise RuntimeError("文件任务记录当前不可读取")
            status = str(task["status"])
            if status == "awaiting_authorization":
                self.service.cancel_file_plan(task_id)
                current = self.store.get_task(task_id)
                if current is None or str(current["status"]) != "cancelled":
                    raise RuntimeError("取消请求后未能确认任务已进入取消状态")
                message = "重命名计划已取消。"
            elif status == "cancelled":
                message = "重命名计划已取消。"
            elif status in {"pending", "running"}:
                message = (
                    f"当前状态为“{task_state_label(status)}”；关闭预览不会撤销已确认的任务。"
                    "请在详细记录中核对执行状态。"
                )
            elif status in {"failed", "completed"}:
                message = f"计划已结束，当前状态为“{task_state_label(status)}”；关闭预览不会改写结果。"
            else:
                raise RuntimeError(f"无法安全判定文件任务状态：{status}")
        except Exception as exc:
            current = None
            try:
                current = self.store.get_task(task_id) if task_id else None
            except Exception:
                pass
            if current is not None and str(current["status"]) == "cancelled":
                message = "重命名计划已取消。"
            else:
                self._rename_preview_resolving = False
                task_reference = f"任务编号：{task_id}。" if task_id else "任务编号暂不可读取。"
                self.result_status.set(
                    "取消状态未知；预览仍保留，没有宣称已取消。"
                    "请勿重试，先在详细记录中核对当前状态。"
                    + task_reference
                )
                if notify:
                    try:
                        messagebox.showwarning(
                            "计划取消状态未知", self.result_status.get(), parent=dialog,
                        )
                    except tk.TclError:
                        pass
                try:
                    self.refresh_plans()
                except Exception:
                    pass
                return
        self._release_rename_preview(dialog)
        self.result_status.set(message)
        try:
            self.refresh_plans()
        except Exception:
            pass
        try:
            dialog.destroy()
        except tk.TclError:
            pass

    def preview_rename(self) -> None:
        if self._focus_existing_rename_preview():
            return
        if self._active_future is not None and not self._active_future.done():
            messagebox.showinfo("重命名预览", "请先等待或取消当前文件任务。", parent=self.window)
            return
        directory = self._selected_directory()
        paths = self._selected_paths()
        if directory is None or not paths:
            messagebox.showinfo("重命名预览", "请在搜索结果中选择一个或多个普通文件。", parent=self.window)
            return
        try:
            rule = self._rule()
            preview = self.service.prepare_file_rename(int(directory["id"]), paths, rule)
        except Exception as exc:
            messagebox.showerror("不能建立重命名预览", safe_error_message("当前操作", exc), parent=self.window)
            self.refresh_plans()
            return
        self._current_rule = rule
        self._show_rename_preview(preview)

    def _show_rename_preview(self, preview: RenamePreview) -> None:
        dialog = tk.Toplevel(self.window)
        self._rename_preview_dialog = dialog
        self._rename_preview_preview = preview
        self._rename_preview_task_id = str(preview.task_id or "")
        self._rename_preview_resolving = False
        dialog.title("核对重命名计划")
        dialog.geometry("900x560")
        dialog.transient(self.window)

        def close_preview(_event=None):
            self._close_rename_preview(preview, dialog)
            return "break"

        dialog.protocol("WM_DELETE_WINDOW", close_preview)
        dialog.bind("<Escape>", close_preview, add="+")
        ttk.Label(
            dialog,
            text=f"计划版本 {preview.plan_version}｜共 {len(preview.items)} 项。仅在再次确认后执行；每项写入前会重新检查权限、路径与文件身份。",
            wraplength=860, style="SB.Subtitle.TLabel",
        ).pack(anchor="w", padx=10, pady=8)
        view, view_vscroll, view_hscroll = create_scrolled_treeview(
            dialog, columns=("source", "destination", "detail"), show="headings", height=16,
            horizontal=True,
        )
        view.heading("source", text="原路径")
        view.heading("destination", text="目标路径")
        view.heading("detail", text="预检")
        view.column("source", width=340)
        view.column("destination", width=340)
        view.column("detail", width=180)
        for item in preview.items:
            view.insert("", "end", values=(item.source_path, item.destination_path, item.detail))
        if preview.conflicts:
            notes_frame = ttk.Frame(dialog, padding=(10, 4), style="SB.TFrame")
            notes_frame.pack(fill="x")
            notes = tk.Text(notes_frame, height=min(5, max(2, len(preview.conflicts))), wrap="word")
            notes_vscroll = ttk.Scrollbar(notes_frame, orient="vertical", command=notes.yview)
            notes.configure(yscrollcommand=notes_vscroll.set)
            notes_vscroll.pack(side="right", fill="y")
            notes.pack(side="left", fill="x", expand=True)
            notes.insert("1.0", "未纳入计划的冲突项：\n" + "\n".join(preview.conflicts[:20]))
            notes.configure(state="disabled")

        buttons = ttk.Frame(dialog, padding=8, style="SB.TFrame")
        buttons.pack(fill="x")

        def cancel_plan() -> None:
            close_preview()

        def confirm_plan() -> None:
            if self._rename_preview_dialog is not dialog or self._rename_preview_resolving:
                return
            directory = self.store.get_file_directory(preview.directory_id)
            directory_path = (
                str(directory["canonical_path"]) if directory is not None else "（授权目录不可用）"
            )
            if not messagebox.askyesno(
                "确认文件写入",
                f"即将对以下目录中的 {len(preview.items)} 个文件执行本次重命名。\n\n"
                f"{directory_path}\n\n确认执行？",
                parent=dialog,
            ):
                return
            self._rename_preview_resolving = True
            try:
                task_id = str(preview.task_id or "")
                task = self.store.get_task(task_id) if task_id else None
                if task is None or str(task["status"]) != "awaiting_authorization":
                    raise RuntimeError("重命名计划已结束或当前状态无法确认")
                request = self.service.approve_file_rename(task_id, user_confirmed=True)
                if request is None:
                    raise RuntimeError("本次计划未获用户确认")
                self._start_rename(request)
            except Exception as exc:
                current = None
                try:
                    current = self.store.get_task(str(preview.task_id)) if preview.task_id else None
                except Exception:
                    pass
                self.result_status.set(
                    "确认或提交状态需要核对；没有将未知结果当作成功。"
                    "请勿重复提交，先在详细记录中核对当前状态。"
                )
                try:
                    messagebox.showwarning("重命名计划状态需核对", self.result_status.get(), parent=dialog)
                except tk.TclError:
                    pass
                try:
                    self.refresh_plans()
                except Exception:
                    pass
                if current is not None and str(current["status"]) == "awaiting_authorization":
                    self._rename_preview_resolving = False
                    return
                self._release_rename_preview(dialog)
                try:
                    dialog.destroy()
                except tk.TclError:
                    pass
                return
            self._release_rename_preview(dialog)
            try:
                dialog.destroy()
            except tk.TclError:
                pass

        ttk.Button(buttons, text="取消计划", command=cancel_plan).pack(side="left")
        ttk.Button(buttons, text="确认并执行", command=confirm_plan).pack(side="right")

    def _start_rename(self, request: FileRenameRequest) -> None:
        try:
            future = self.executor.submit(self.service.execute_file_rename_request, request)
        except RuntimeError as exc:
            self.service.cancel_file_plan(request.authorization.task_id)
            raise RuntimeError(f"后台线程不可用，计划已取消：{exc}") from exc
        self._active_future = future
        self._active_kind = "rename"
        self._active_request = request
        self._active_task_id = request.authorization.task_id
        self._active_cancel = None
        self.cancel_button.configure(state="normal")
        self.result_status.set("重命名批次运行中；取消会在当前项目结束后停止后续项目。")
        self._schedule_poll()

    def retry_waiting(self) -> None:
        waiting = self._waiting_request
        if waiting is None or (self._active_future is not None and not self._active_future.done()):
            return
        kind, request, cancel_event, task_id, search_generation = waiting
        if self._waiting_cancel_uncertain_task_id == task_id:
            self.result_status.set(
                "取消结果尚未确认；本次计划不会重试。"
                "请先在详细记录中核对任务状态，再决定下一步。"
                f"任务编号：{task_id}。"
            )
            return
        try:
            task = self.store.get_task(task_id)
        except Exception as exc:
            self._retain_waiting_task_after_cancel_failure(
                kind, request, cancel_event, task_id, search_generation,
                "无法确认排队任务状态。", exc,
            )
            self.refresh_plans()
            return
        if kind == "search" and search_generation != self._results_generation:
            if task is None or (
                task["status"] == "pending"
                and task["execution_attempted_at_utc"] is None
            ):
                try:
                    self.service.cancel_task(task_id)
                except Exception as exc:
                    self._retain_waiting_task_after_cancel_failure(
                        kind, request, cancel_event, task_id, search_generation,
                        "目录或授权已变化；旧搜索没有重试。", exc,
                    )
                    self.refresh_plans()
                    return
                final_status = "已取消"
            elif task["status"] == "cancelled":
                final_status = "已取消"
            else:
                self._waiting_request = None
                self._waiting_cancel_uncertain_task_id = None
                self._active_request = None
                self.retry_button.configure(state="disabled")
                self.cancel_button.configure(state="disabled")
                self.result_status.set(
                    f"旧搜索未重试；当前状态为“{task_state_label(task['status'])}”。"
                    "请在详细记录中核对任务。"
                )
                self.refresh_plans()
                return
            self._waiting_request = None
            self._waiting_cancel_uncertain_task_id = None
            self._active_request = None
            self.retry_button.configure(state="disabled")
            self.cancel_button.configure(state="disabled")
            self.result_status.set(
                f"目录或授权已变化；旧搜索任务{final_status}，未重新提交。"
            )
            self.refresh_plans()
            return
        if (task is None or task["status"] != "pending"
                or task["execution_attempted_at_utc"] is not None):
            self._waiting_request = None
            self._waiting_cancel_uncertain_task_id = None
            self._active_request = None
            self.retry_button.configure(state="disabled")
            self.cancel_button.configure(state="disabled")
            self.result_status.set("该排队任务已失效或进入其他状态；没有重复提交。")
            self.refresh_plans()
            return
        try:
            if kind == "search":
                event = cancel_event or threading.Event()
                future = self.executor.submit(
                    execute_file_search_and_audit,
                    self.store.database_path, self.service.sample_interval_seconds,
                    request, event,
                )
                self._active_cancel = event
            else:
                future = self.executor.submit(self.service.execute_file_rename_request, request)
                self._active_cancel = None
        except Exception as exc:
            self.result_status.set(
                "任务仍在队列；本次重新提交未开始。请核对当前状态后再操作。"
            )
            return
        self._waiting_request = None
        self._active_future = future
        self._active_kind = kind
        self._active_request = request
        self._active_task_id = task_id
        self._active_search_generation = search_generation if kind == "search" else None
        self._waiting_cancel_uncertain_task_id = None
        self.retry_button.configure(state="disabled")
        self.cancel_button.configure(state="normal")
        self.result_status.set("使用原有用户确认再次请求调度；仍会重新检查授权和设备状态。")
        self._schedule_poll()

    def show_selected_plan_details(self) -> None:
        task_id = self._selected_plan_id()
        if not task_id:
            messagebox.showinfo("文件任务记录", "请先选择一条记录。", parent=self.window)
            return
        try:
            task = self.store.get_task(task_id)
            events = self.store.task_events(task_id)
        except Exception as exc:
            messagebox.showerror("文件任务记录", safe_error_message("详细记录", exc), parent=self.window)
            return
        if task is None:
            messagebox.showwarning("文件任务记录", "这条记录当前无法读取；请刷新列表后再查看。", parent=self.window)
            return
        lines = [
            "详细本地记录（仅在当前电脑显示）",
            f"记录编号：{task['task_id']}",
            f"当前状态：{task_state_label(task['status'])}",
            f"操作类型：{skill_label(task['skill_id'])}",
            f"授权决定：{decision_label(task['authorization_decision'])}",
            f"创建时间：{task['created_at_utc']}",
            f"详细失败原因：{task['failure_reason'] or '无'}",
            "状态变化：",
        ]
        lines.extend(
            f"  {event['occurred_at_utc']}｜{event_label(event['event_name'])}｜"
            f"{task_state_label(event['status'])}｜{event['details_json']}"
            for event in events
        )
        dialog = tk.Toplevel(self.window)
        dialog.title("文件任务详细记录（高级）")
        dialog.transient(self.window)
        dialog.geometry("760x520")
        body = ttk.Frame(dialog, padding=10, style="SB.TFrame")
        body.pack(fill="both", expand=True)
        view = tk.Text(body, wrap="word", height=20)
        view_vscroll = ttk.Scrollbar(body, orient="vertical", command=view.yview)
        view.configure(yscrollcommand=view_vscroll.set)
        view_vscroll.pack(side="right", fill="y")
        view.pack(side="left", fill="both", expand=True)
        view.insert("1.0", "\n".join(lines))
        view.configure(state="disabled")
        ttk.Button(body, text="关闭", command=dialog.destroy).pack(anchor="e", pady=(6, 0))

    def refresh_plans(self) -> None:
        for row_id in self.plans.get_children():
            self.plans.delete(row_id)
        for plan in self.store.list_file_operation_plans(30):
            items = self.store.file_operation_items(str(plan["task_id"]))
            self.plans.insert(
                "", "end", iid=str(plan["task_id"]),
                values=(task_state_label(plan["state"]), plan["created_at_utc"], len(items)),
            )

    def _selected_plan_id(self) -> str | None:
        selection = self.plans.selection()
        return selection[0] if selection else None

    def inspect_selected_recovery(self) -> None:
        task_id = self._selected_plan_id()
        if not task_id:
            messagebox.showinfo("恢复检查", "请先选择一个文件计划。", parent=self.window)
            return
        try:
            outcomes = self.service.inspect_file_recovery(task_id)
        except Exception as exc:
            messagebox.showerror("恢复检查失败", safe_error_message("当前操作", exc), parent=self.window)
            return
        if not outcomes:
            messagebox.showinfo("恢复检查", "没有待检查项目。", parent=self.window)
            self.refresh_plans()
            return
        messagebox.showinfo(
            "恢复检查结果",
            "本次只检查状态，没有执行写入：\n\n" + "\n".join(
                f"项目 {int(item['item_index']) + 1}：{task_state_label(item['state'])}｜{reason_label(item['reason'])}"
                for item in outcomes
            ),
            parent=self.window,
        )
        self.refresh_plans()

    def prepare_selected_recovery(self) -> None:
        if self._focus_existing_rename_preview():
            return
        task_id = self._selected_plan_id()
        if not task_id:
            messagebox.showinfo("恢复预览", "请先选择一个文件计划。", parent=self.window)
            return
        try:
            preview = self.service.prepare_file_recovery(task_id)
        except Exception as exc:
            messagebox.showerror("不能建立恢复预览", safe_error_message("当前操作", exc), parent=self.window)
            self.refresh_plans()
            return
        self._show_rename_preview(preview)

    def _prepare_preview_for_parent_close(self, *, force: bool) -> bool:
        dialog = getattr(self, "_rename_preview_dialog", None)
        if dialog is None:
            return True
        preview = getattr(self, "_rename_preview_preview", None)
        if preview is None:
            self.result_status.set(
                "重命名预览状态未知；正常关闭已暂缓，应用退出时会保留记录供再次检查。"
            )
            return force

        self._close_rename_preview(preview, dialog, notify=not force)
        if getattr(self, "_rename_preview_dialog", None) is None:
            return True
        if force:
            task_id = str(getattr(preview, "task_id", "") or "")
            task_reference = f"任务编号：{task_id}。" if task_id else "任务编号暂不可读取。"
            self.result_status.set(
                "应用正在退出；重命名任务的取消状态未知。"
                "未宣称已取消；记录已保留供再次检查。"
                + task_reference
            )
            return True
        return False

    def close(self) -> None:
        if self._closed:
            return
        if not self._prepare_preview_for_parent_close(force=False):
            return
        if self._waiting_request is not None:
            self.cancel_active()
            if self._waiting_request is None:
                self._destroy()
            return
        if self._active_future is not None:
            self._closing_after_task = True
            if not self._active_future.done():
                self.cancel_active()
                self.result_status.set("取消请求已提交；等待安全停止并记录当前结果后关闭窗口。")
                return
            self._poll_id = None
            self._poll()
            return
        self._destroy()

    def close_from_app(self) -> None:
        """Request cancellation and detach without blocking Tk shutdown."""
        if self._closed:
            return
        self._prepare_preview_for_parent_close(force=True)
        if self._waiting_request is not None:
            self.cancel_active()
        if self._active_future is not None:
            self.cancel_active()
        self._destroy()

    def _destroy(self) -> None:
        self._closed = True
        if self._poll_id is not None:
            try:
                self.parent.after_cancel(self._poll_id)
            except tk.TclError:
                pass
            self._poll_id = None
        try:
            if self.window.winfo_exists():
                self.window.destroy()
        except tk.TclError:
            pass


