"""Keyboard-first local quick command center; search state is memory-only."""

from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk
from .ui_copy import reason_label, safe_error_message, skill_label
from typing import Callable

from .quick_commands import QuickCommand, QuickCommandService


def _availability_reason(value: object) -> str:
    text = str(value or "")
    if text.startswith("技能已停用：") or text.startswith("启动技能已停用"):
        return "此功能当前已停用。"
    return reason_label(text, fallback="当前状态无法核实。")


def _module_label(value: object) -> str:
    known = {
        "应用管理", "文件与入口", "工作空间", "桌面窗口", "文件管理", "自动化",
        "工作流", "文字工具", "私人资料", "个人技能", "设备健康", "任务管理",
        "技能管理", "情境建议", "已登记应用", "已授权目录", "已登记工作流", "常用入口",
    }
    return str(value) if str(value) in known else "本地功能"


class QuickCommandCenter:
    def __init__(
        self, parent: tk.Misc, service: QuickCommandService,
        on_activate: Callable[[str], bool | None], on_close: Callable[[], None] | None = None,
    ) -> None:
        self.service = service
        self.on_activate = on_activate
        self.on_close = on_close
        self.window = tk.Toplevel(parent)
        self.window.title("掌灯 · 快速命令中心")
        self.window.geometry("820x590")
        self.window.minsize(680, 460)
        self.window.transient(parent)
        self.window.protocol("WM_DELETE_WINDOW", self.close)
        self._closed = False
        self._activating = False
        self._compact_layout: bool | None = None
        self._rows: tuple[QuickCommand, ...] = ()
        self._row_by_id: dict[str, QuickCommand] = {}
        self._build()
        self.render_results()
        self.query_entry.focus_set()

    def _build(self) -> None:
        outer = ttk.Frame(self.window, padding=12)
        self.outer = outer
        outer.pack(fill="both", expand=True)
        ttk.Label(outer, text="快速命令中心", style="SB.PageTitle.TLabel").pack(anchor="w")
        self.subtitle_label = ttk.Label(
            outer,
            text="只检索本机已登记功能；文件搜索与窗口枚举仅在进入对应工具后按需运行。",
            wraplength=780, style="SB.Subtitle.TLabel",
        )
        self.subtitle_label.pack(anchor="w", pady=(0, 8))
        self.catalog_notice_var = tk.StringVar(value="")
        self.catalog_notice_label = ttk.Label(
            outer, textvariable=self.catalog_notice_var, wraplength=780,
            style="SB.Warning.TLabel",
        )
        self.search_row = ttk.Frame(outer)
        self.search_row.pack(fill="x", pady=(0, 8))
        self.query_label = ttk.Label(self.search_row, text="查找")
        self.query_label.pack(side="left")
        self.query = tk.StringVar()
        self.query_entry = ttk.Entry(self.search_row, textvariable=self.query)
        self.query_entry.pack(side="left", fill="x", expand=True, padx=(8, 6))
        self.query_entry.bind("<KeyRelease>", lambda _event: self.render_results())
        self.clear_query_button = ttk.Button(
            self.search_row, text="清除", width=5, command=self.clear_query,
        )
        self.clear_query_button.pack(side="left")
        self.refresh_button = ttk.Button(
            self.search_row, text="刷新清单", width=10, command=self.refresh_catalog,
        )
        self.refresh_button.pack(side="left", padx=(6, 0))

        tree_host = ttk.Frame(outer)
        self.tree = ttk.Treeview(
            tree_host, columns=("name", "module", "state"), show="headings", height=7,
            selectmode="browse",
        )
        for key, title, width in (
            ("name", "功能 / 名称", 300), ("module", "所属模块", 150), ("state", "状态", 220),
        ):
            self.tree.heading(key, text=title)
            self.tree.column(key, width=width, anchor="w", stretch=key == "name")
        self.tree_scrollbar = ttk.Scrollbar(tree_host, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=self.tree_scrollbar.set)
        self.tree_scrollbar.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", lambda _event: self.render_details())
        self.tree.bind("<Double-1>", lambda _event: self.activate_selected())
        self.tree.bind("<Return>", lambda _event: self.activate_selected())
        self.tree.bind("<Up>", self.move_selection_up)
        self.tree.bind("<Down>", self.move_selection_down)
        self.window.bind("<Escape>", lambda _event: self.close())
        self.query_entry.bind("<Return>", lambda _event: self.activate_selected())
        self.query_entry.bind("<Down>", self.focus_results)
        self.window.bind("<Configure>", self._on_window_configure, add="+")

        self.detail_var = tk.StringVar(value="选择一项以查看用途、模块和可用状态。")
        self.detail_label = ttk.Label(
            outer, textvariable=self.detail_var, justify="left", wraplength=780,
            style="SB.Subtitle.TLabel",
        )
        self.count_var = tk.StringVar(value="")
        footer = ttk.Frame(outer)
        footer.pack(side="bottom", fill="x", pady=(5, 0))
        self.count_label = ttk.Label(footer, textvariable=self.count_var, anchor="w")
        self.count_label.pack(fill="x", pady=(0, 4))
        action_row = ttk.Frame(footer)
        action_row.pack(fill="x")
        self.favorite_button = ttk.Button(
            action_row, text="收藏 / 取消收藏", width=16, command=self.toggle_pin,
        )
        self.favorite_button.pack(side="left", padx=3)
        self.move_up_button = ttk.Button(
            action_row, text="上移", width=6, command=lambda: self.move_pin(-1),
        )
        self.move_up_button.pack(side="left", padx=3)
        self.move_down_button = ttk.Button(
            action_row, text="下移", width=6, command=lambda: self.move_pin(1),
        )
        self.move_down_button.pack(side="left", padx=3)
        self.activate_button = ttk.Button(
            action_row, text="打开 / 进入预览", width=18, command=self.activate_selected,
            style="SB.Primary.TButton",
        )
        self.activate_button.pack(side="left", padx=3)
        self.close_button = ttk.Button(action_row, text="关闭", width=6, command=self.close)
        self.close_button.pack(side="left", padx=(3, 0))
        self.detail_label.pack(side="bottom", fill="x", anchor="w", pady=(8, 4))
        tree_host.pack(fill="both", expand=True)

    def _on_window_configure(self, event: tk.Event) -> None:
        if event.widget is not self.window:
            return
        compact = int(event.height) < 520 or int(event.width) < 720
        if compact != self._compact_layout:
            self._compact_layout = compact
            self.outer.configure(padding=8 if compact else 12)
            self.tree.configure(height=3 if compact else 7)
            self.search_row.pack_configure(pady=(0, 4 if compact else 8))
            self.detail_label.pack_configure(pady=(4, 2) if compact else (8, 4))
            if compact:
                self.favorite_button.configure(text="收藏/取消", width=6)
                self.move_up_button.configure(width=4)
                self.move_down_button.configure(width=4)
                self.activate_button.configure(text="打开/预览", width=10)
                self.close_button.configure(width=4)
            else:
                self.favorite_button.configure(text="收藏 / 取消收藏", width=16)
                self.move_up_button.configure(width=6)
                self.move_down_button.configure(width=6)
                self.activate_button.configure(text="打开 / 进入预览", width=18)
                self.close_button.configure(width=6)
        wraplength = max(300, int(event.width) - 40)
        for label in (
            self.subtitle_label,
            self.catalog_notice_label,
            self.detail_label,
            self.count_label,
        ):
            try:
                label.configure(wraplength=wraplength)
            except tk.TclError:
                pass

    def clear_query(self) -> None:
        self.query.set("")
        self.render_results()
        self.query_entry.focus_set()

    def refresh_catalog(self) -> None:
        self.service.refresh()
        self.render_results()

    def render_results(self) -> None:
        if self._closed:
            return
        notice = str(self.service.catalog_notice or "").strip()
        self.catalog_notice_var.set(notice)
        if notice:
            if not self.catalog_notice_label.winfo_manager():
                self.catalog_notice_label.pack(
                    before=self.search_row, anchor="w", pady=(0, 6),
                )
        else:
            self.catalog_notice_label.pack_forget()
        self._rows = self.service.search(self.query.get())
        self._row_by_id = {item.command_id: item for item in self._rows}
        self.tree.delete(*self.tree.get_children())
        if not self._rows:
            if self.service.last_search_intent == "prepare_workspace":
                self.detail_var.set("未找到匹配工作空间。请先在工作空间中心建立配置；没有创建配置或执行操作。")
            elif self.service.last_search_intent in {"view_workflow", "start_workflow"}:
                self.detail_var.set("未找到匹配工作流。请检查名称或先登记工作流；没有创建运行任务。")
            else:
                self.detail_var.set("没有匹配的功能。请尝试更短的关键词或中文别名。")
            self.count_var.set("未找到结果；目录容量提示见上方。" if self.service.catalog_notice
                               else "未找到结果")
            return
        for item in self._rows:
            if item.route_intent == "prepare_workspace":
                state = ("已匹配；进入完整计划预览" if item.enabled else
                         f"不可准备：{_availability_reason(item.unavailable_reason or '目标状态无效')}")
            elif item.route_intent == "view_workflow":
                state = ("已匹配；可查看当前版本" if item.enabled else
                         f"可查看；不可启动：{_availability_reason(item.unavailable_reason or '工作流状态无效')}")
            elif item.route_intent == "start_workflow":
                state = ("已匹配；启动前仍需确认版本与步骤" if item.enabled else
                         f"不可启动：{_availability_reason(item.unavailable_reason or '工作流状态无效')}")
            elif item.unavailable_reason:
                state = f"不可执行：{_availability_reason(item.unavailable_reason)}"
            elif item.pinned:
                state = "已收藏"
            elif item.favorite_id is not None:
                state = "收藏入口已停用"
            else:
                state = "可用；操作前仍会复核"
            self.tree.insert("", "end", iid=item.command_id, values=(item.name, _module_label(item.module), state))
        ambiguous_intent = len(self._rows) > 1 and all(item.route_intent for item in self._rows)
        if ambiguous_intent:
            self.count_var.set(f"匹配到 {len(self._rows)} 个候选；请选择目标，不会默认启动第一项。")
            selected_ids = self.tree.selection()
            if selected_ids:
                self.tree.selection_remove(*selected_ids)
            self.detail_var.set("存在多个名称匹配的目标。请用方向键或鼠标明确选择名称、类型和有效状态。")
            return
        self.count_var.set(f"显示 {len(self._rows)} 项（最多 30 项）")
        self.tree.selection_set(self._rows[0].command_id)
        self.tree.focus(self._rows[0].command_id)
        self.render_details()

    def selected(self) -> QuickCommand | None:
        selection = self.tree.selection()
        if not selection:
            return None
        return self._row_by_id.get(selection[0])

    def render_details(self) -> None:
        item = self.selected()
        if item is None:
            return
        # The module is already visible in the results table; keep the detail
        # area focused on purpose and any authorization-relevant follow-up.
        lines = [item.name, f"所属功能：{_module_label(item.module)}", f"用途：{item.purpose}"]
        if item.required_skill:
            lines.append(f"关联功能：{skill_label(item.required_skill)}")
        if item.pinned:
            lines.append("快捷收藏：已固定；收藏不包含执行授权。")
        elif item.favorite_id is not None:
            lines.append("快捷收藏：已停用；底层技能和目标仍以当前授权状态为准。")
        if item.route_intent == "prepare_workspace":
            lines.append("后续：打开此工作空间的完整逐项计划预览；取消不会启动任何目标。")
        elif item.route_intent == "view_workflow":
            lines.append("后续：只选择并查看此工作流；不会创建运行任务。")
        elif item.route_intent == "start_workflow":
            lines.append("后续：打开原工作流步骤确认；只有再次确认后才提交运行。")
        if item.unavailable_reason:
            lines.append(f"当前不可执行：{_availability_reason(item.unavailable_reason)}")
        self.detail_var.set("\n".join(lines))

    def activate_selected(self) -> None:
        if self._activating:
            return
        item = self.selected()
        if item is None:
            return
        command_id = item.command_id
        self._activating = True
        try:
            routed = self.on_activate(command_id)
        except Exception:
            self._activating = False
            raise
        if routed is not False:
            self.close()
        else:
            self._activating = False

    def toggle_pin(self) -> None:
        item = self.selected()
        if item is None:
            return
        try:
            self.service.toggle_pin(item.command_id)
        except Exception as exc:
            messagebox.showwarning("收藏状态未改变", safe_error_message("收藏设置", exc), parent=self.window)
            return
        self.render_results()

    def move_pin(self, delta: int) -> None:
        item = self.selected()
        if item is None:
            return
        if self.query.get().strip():
            messagebox.showinfo("收藏排序", "请先清除关键词，再调整固定入口顺序。", parent=self.window)
            return
        try:
            self.service.move_pin(item.command_id, delta)
        except Exception as exc:
            messagebox.showwarning("收藏顺序未改变", safe_error_message("收藏顺序", exc), parent=self.window)
            return
        self.render_results()

    def focus_results(self, _event=None):
        children = self.tree.get_children()
        if children:
            self.tree.focus(children[0])
            self.tree.selection_set(children[0])
            self.tree.focus_set()
        return "break"

    def move_selection_up(self, _event=None):
        self._move_selection(-1)
        return "break"

    def move_selection_down(self, _event=None):
        self._move_selection(1)
        return "break"

    def _move_selection(self, delta: int) -> None:
        children = self.tree.get_children()
        if not children:
            return
        selected = self.tree.selection()
        current = children.index(selected[0]) if selected and selected[0] in children else 0
        destination = max(0, min(len(children) - 1, current + delta))
        target = children[destination]
        self.tree.focus(target)
        self.tree.selection_set(target)
        self.tree.see(target)

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        self._rows = ()
        self._row_by_id.clear()
        self.service.clear()
        try:
            self.window.destroy()
        finally:
            if self.on_close is not None:
                self.on_close()
