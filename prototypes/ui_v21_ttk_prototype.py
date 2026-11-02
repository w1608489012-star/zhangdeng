"""Standalone Tk/ttk V2.1 workbench prototype with synthetic content only.

Run from this repository checkout; the prototype imports only the existing
S1 theme token module. It does not construct the application, open its data
directory, or invoke any business service.
"""

from __future__ import annotations

import argparse
import ctypes
from dataclasses import dataclass
from pathlib import Path
import sys
import tkinter as tk
from tkinter import ttk


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
SOURCE_ROOT = REPOSITORY_ROOT / "src"
if str(SOURCE_ROOT) not in sys.path:
    sys.path.insert(0, str(SOURCE_ROOT))

from super_brain.s1_ui_theme import (  # noqa: E402
    FONT_BODY_PT,
    FONT_DETAIL_PT,
    FONT_SECTION_PT,
    FONT_TITLE_PT,
    apply_s1_styles,
    font_family_for,
    tokens_for_theme,
)


@dataclass(frozen=True)
class Shortcut:
    route: str
    title: str
    description: str
    key_hint: str


SHORTCUTS = (
    Shortcut("commands", "快捷命令", "按关键词进入已有本地功能", "Ctrl+K"),
    Shortcut("windows", "运行窗口", "查看并切换当前窗口", "只读预览"),
    Shortcut("workspace", "工作空间", "整理常用场景与目标顺序", "逐次复核"),
    Shortcut("files", "文件工具", "搜索授权目录，重命名先预览", "权限保护"),
)

ROUTES = {
    "home": ("工作台", "当前首页由合成示例组成；没有读取本机设备、任务或数据。"),
    "commands": ("快捷命令", "对应现有快速命令中心。样机只展示入口映射，不检索技能或收藏。"),
    "windows": ("运行窗口", "对应现有运行窗口中心。样机不会枚举窗口或切换前台。"),
    "workspace": ("工作空间", "对应现有工作空间页。样机不会读取或启动工作空间。"),
    "files": ("文件工具", "对应现有本地文件工具。样机不会搜索、读取、重命名或打开文件。"),
    "automation": ("自动化规则", "对应现有自动化规则中心。样机不会读取或运行规则。"),
    "workflows": ("本地工作流", "对应现有工作流中心。样机不会创建、审批或执行工作流。"),
    "permissions": ("权限管理", "独立权限入口示意。样机不会读取、授予或撤销任何权限。"),
    "settings": ("设置", "独立设置入口示意。样机不会读取或写入 ui-preferences.json。"),
}


@dataclass(frozen=True)
class JobRow:
    time: str
    name: str
    status: str


NORMAL_JOBS = (
    JobRow("14:32", "设备状态采样（示例）", "完成（示例）"),
    JobRow("14:18", "工作流计划检查（示例）", "待确认（示例）"),
    JobRow("13:56", "授权目录搜索（示例）", "完成（示例）"),
)


class WorkbenchPrototype:
    """A navigable mock workbench; every value and action is local and synthetic."""

    def __init__(
        self,
        root: tk.Tk,
        *,
        theme: str = "light",
        state: str = "normal",
        width: int = 1280,
        height: int = 820,
    ) -> None:
        self.root = root
        self.theme = theme
        self.state = state
        self.width = width
        self.height = height
        self.font_family = font_family_for(root)
        self._layout_after: str | None = None
        self._last_columns: tuple[int, int, int] | None = None
        self._nav_buttons: dict[str, ttk.Button] = {}
        self._build()
        self._apply_theme()
        self._apply_state()
        self._layout_dashboard()

    def _build(self) -> None:
        self.root.title("掌灯 · 本地工作台样机")
        self.root.minsize(840, 650)
        self.root.geometry(f"{self.width}x{self.height}")
        self.root.grid_rowconfigure(0, weight=1)
        self.root.grid_columnconfigure(1, weight=1)

        self.sidebar = ttk.Frame(self.root, style="S1.Surface.TFrame", padding=(16, 18, 14, 14))
        self.sidebar.grid(row=0, column=0, sticky="ns")
        self.sidebar.configure(width=228)
        self.sidebar.grid_propagate(False)
        self.sidebar.grid_rowconfigure(0, weight=1)
        self.sidebar.grid_columnconfigure(0, weight=1)
        self.sidebar_canvas = tk.Canvas(
            self.sidebar,
            borderwidth=0,
            highlightthickness=0,
            background=tokens_for_theme(self.theme).surface,
        )
        self.sidebar_canvas.grid(row=0, column=0, sticky="nsew")
        self.sidebar_scrollbar = ttk.Scrollbar(
            self.sidebar,
            orient="vertical",
            command=self.sidebar_canvas.yview,
            style="S1.Vertical.TScrollbar",
        )
        self.sidebar_scrollbar.grid(row=0, column=1, sticky="ns")
        self.sidebar_canvas.configure(yscrollcommand=self.sidebar_scrollbar.set)
        self.sidebar_content = ttk.Frame(self.sidebar_canvas, style="S1.Surface.TFrame")
        self.sidebar_window = self.sidebar_canvas.create_window((0, 0), window=self.sidebar_content, anchor="nw")
        self.sidebar_content.bind("<Configure>", self._update_sidebar_scrollregion, add="+")
        self.sidebar_canvas.bind("<Configure>", self._resize_sidebar_content, add="+")

        self.main = ttk.Frame(self.root, style="S1.TFrame", padding=(24, 18, 24, 18))
        self.main.grid(row=0, column=1, sticky="nsew")
        self.main.configure(width=max(1, self.width - 228))
        self.main.grid_propagate(False)
        self.main.grid_rowconfigure(3, weight=1)
        self.main.grid_columnconfigure(0, weight=1)

        self._build_sidebar()
        self._build_header()

        self.page_host = ttk.Frame(self.main, style="S1.TFrame")
        self.page_host.grid(row=3, column=0, sticky="nsew", pady=(16, 0))
        self.page_host.grid_rowconfigure(0, weight=1)
        self.page_host.grid_columnconfigure(0, weight=1)

        self.dashboard_canvas = tk.Canvas(
            self.page_host,
            borderwidth=0,
            highlightthickness=0,
            background=tokens_for_theme(self.theme).window_bg,
        )
        self.dashboard_canvas.grid(row=0, column=0, sticky="nsew")
        self.dashboard_scrollbar = ttk.Scrollbar(
            self.page_host,
            orient="vertical",
            command=self.dashboard_canvas.yview,
            style="S1.Vertical.TScrollbar",
        )
        self.dashboard_scrollbar.grid(row=0, column=1, sticky="ns")
        self.dashboard_canvas.configure(yscrollcommand=self.dashboard_scrollbar.set)
        self.dashboard = ttk.Frame(self.dashboard_canvas, style="S1.TFrame")
        self.dashboard_window = self.dashboard_canvas.create_window(
            (0, 0), window=self.dashboard, anchor="nw",
        )
        self.dashboard.bind("<Configure>", self._update_dashboard_scrollregion, add="+")
        self.dashboard_canvas.bind("<Configure>", self._resize_dashboard_content, add="+")
        self.dashboard.grid_columnconfigure(0, weight=1)
        self._build_dashboard()

        self.preview_page = ttk.Frame(self.page_host, style="S1.TFrame", padding=(2, 18, 2, 2))
        self.preview_page.grid(row=0, column=0, columnspan=2, sticky="nsew")
        self.preview_page.grid_remove()
        self.preview_title = ttk.Label(self.preview_page, style="S1.Title.TLabel")
        self.preview_title.pack(anchor="w")
        self.preview_description = ttk.Label(
            self.preview_page,
            style="S1.Surface.TLabel",
            wraplength=760,
            justify="left",
        )
        self.preview_description.pack(anchor="w", pady=(8, 16))
        preview_card = self._make_card(self.preview_page, "样机边界")
        preview_card.pack(fill="x", pady=(0, 16))
        preview_body = self._card_body(preview_card)
        ttk.Label(
            preview_body,
            text="样机按钮只切换本地说明页。权限、任务、窗口、文件和偏好均未读取或修改。",
            style="S1.SurfaceMuted.TLabel",
            wraplength=760,
            justify="left",
        ).pack(anchor="w")
        self.preview_notice = ttk.Label(
            self.preview_page,
            style="S1.Muted.TLabel",
            text="本页只验证导航和 ttk 外观，不连接业务服务。",
            wraplength=760,
            justify="left",
        )
        self.preview_notice.pack(anchor="w", pady=(0, 16))
        ttk.Button(
            self.preview_page,
            text="返回工作台",
            command=self.show_dashboard,
            style="S1.Primary.TButton",
        ).pack(anchor="w")

        self.root.bind_all("<Control-k>", self._on_control_k)
        self.dashboard_canvas.bind("<Configure>", self._queue_dashboard_layout, add="+")

    def _build_sidebar(self) -> None:
        brand = ttk.Frame(self.sidebar_content, style="S1.Surface.TFrame")
        brand.pack(fill="x", pady=(0, 22))
        ttk.Label(brand, text="掌灯", style="S1.Title.TLabel").pack(anchor="w")
        ttk.Label(brand, text="任务优先 · 本地工作台", style="S1.SurfaceMuted.TLabel").pack(anchor="w", pady=(3, 8))
        ttk.Label(
            brand,
            text="独立样机  ·  合成数据",
            style="S1.Sample.TLabel",
            padding=(8, 4),
        ).pack(anchor="w")

        ttk.Label(self.sidebar_content, text="常用工作", style="S1.SurfaceSection.TLabel").pack(anchor="w", pady=(0, 5))
        primary_routes = (
            ("commands", "快捷命令"),
            ("windows", "运行窗口"),
            ("workspace", "工作空间"),
            ("files", "文件工具"),
        )
        for route, label in primary_routes:
            self._add_nav(route, label)

        ttk.Separator(self.sidebar_content, style="S1.TSeparator").pack(fill="x", pady=12)
        ttk.Label(self.sidebar_content, text="任务管理", style="S1.SurfaceSection.TLabel").pack(anchor="w", pady=(0, 5))
        self._add_nav("automation", "自动化规则")
        self._add_nav("workflows", "本地工作流")

        spacer = ttk.Frame(self.sidebar_content, style="S1.Surface.TFrame")
        spacer.pack(fill="both", expand=True)
        ttk.Separator(self.sidebar_content, style="S1.TSeparator").pack(fill="x", pady=(4, 10))
        ttk.Label(self.sidebar_content, text="系统入口", style="S1.SurfaceSection.TLabel").pack(anchor="w", pady=(0, 5))
        # Permissions and settings intentionally remain separate navigation actions.
        self._add_nav("permissions", "权限管理")
        self._add_nav("settings", "设置")
        ttk.Label(
            self.sidebar_content,
            text="所有示例均为虚构\n不连接本机服务",
            style="S1.SurfaceMuted.TLabel",
            justify="left",
        ).pack(anchor="w", pady=(14, 0))

    def _add_nav(self, route: str, label: str) -> None:
        button = ttk.Button(
            self.sidebar_content,
            text=label,
            command=lambda value=route: self.show_route(value),
            style="S1.Nav.TButton",
        )
        button.pack(fill="x", pady=2)
        self._nav_buttons[route] = button

    def _build_header(self) -> None:
        header = ttk.Frame(self.main, style="S1.TFrame")
        header.grid(row=0, column=0, sticky="ew")
        header.grid_columnconfigure(0, weight=1)
        self.heading = ttk.Label(header, text="今天，从重要任务开始", style="S1.Title.TLabel")
        self.heading.grid(row=0, column=0, sticky="w")
        right = ttk.Frame(header, style="S1.TFrame")
        right.grid(row=0, column=1, sticky="e")
        ttk.Label(right, text="样机 · 示例数据", style="S1.Sample.TLabel", padding=(8, 4)).pack(side="left", padx=(0, 8))
        self.theme_button = ttk.Button(right, command=self.toggle_theme, style="S1.TButton")
        self.theme_button.pack(side="left")

        self.subtitle = ttk.Label(
            self.main,
            text="本地任务集中查看；涉及权限或执行时，仍由原流程审阅确认。",
            style="S1.Muted.TLabel",
            wraplength=900,
        )
        self.subtitle.grid(row=1, column=0, sticky="w", pady=(5, 13))

        search = ttk.Frame(self.main, style="S1.Surface.TFrame", padding=(12, 9))
        search.grid(row=2, column=0, sticky="ew")
        search.grid_columnconfigure(1, weight=1)
        ttk.Label(search, text="快速查找", style="S1.SurfaceSection.TLabel").grid(row=0, column=0, sticky="w", padx=(0, 12))
        self.search_var = tk.StringVar()
        self.search_entry = ttk.Entry(search, textvariable=self.search_var, style="S1.TEntry")
        self.search_entry.grid(row=0, column=1, sticky="ew")
        self.search_entry.bind("<Return>", self._on_search)
        ttk.Button(
            search,
            text="打开快速命令",
            command=lambda: self.show_route("commands"),
            style="S1.Primary.TButton",
        ).grid(row=0, column=2, padx=(10, 0))

    def _build_dashboard(self) -> None:
        self.shortcut_section = ttk.Frame(self.dashboard, style="S1.TFrame")
        self.shortcut_section.grid(row=0, column=0, sticky="ew", pady=(0, 13))
        ttk.Label(self.shortcut_section, text="常用入口", style="S1.Section.TLabel").pack(anchor="w", pady=(0, 7))
        self.shortcut_grid = ttk.Frame(self.shortcut_section, style="S1.TFrame")
        self.shortcut_grid.pack(fill="x")
        self.shortcut_cards = [self._build_shortcut_card(item) for item in SHORTCUTS]

        self.middle_grid = ttk.Frame(self.dashboard, style="S1.TFrame")
        self.middle_grid.grid(row=1, column=0, sticky="ew", pady=(0, 13))
        self.pending_card = self._make_card(self.middle_grid, "待确认事项")
        self.pending_body = self._card_body(self.pending_card)
        self.device_card = self._make_card(self.middle_grid, "设备状态")
        self.device_body = self._card_body(self.device_card)

        self.lower_grid = ttk.Frame(self.dashboard, style="S1.TFrame")
        self.lower_grid.grid(row=2, column=0, sticky="ew")
        self.jobs_card = self._make_card(self.lower_grid, "最近作业")
        self.jobs_body = self._card_body(self.jobs_card)
        self.exceptions_card = self._make_card(self.lower_grid, "异常记录")
        self.exceptions_body = self._card_body(self.exceptions_card)

        self._build_pending_rows()
        self._build_device_rows()
        self._build_job_table()
        self._build_exception_view()

        ttk.Label(
            self.dashboard,
            text="演示提示：页面上的状态、记录和待确认事项全部为合成示例。点击入口只切换样机说明页。",
            style="S1.Muted.TLabel",
            wraplength=960,
        ).grid(row=3, column=0, sticky="w", pady=(10, 0))
        self.notice_var = tk.StringVar(value="样机已就绪；当前没有连接本地业务服务。")
        ttk.Label(
            self.dashboard,
            textvariable=self.notice_var,
            style="S1.SurfaceMuted.TLabel",
            wraplength=960,
        ).grid(row=4, column=0, sticky="w", pady=(5, 0))

    def _build_shortcut_card(self, shortcut: Shortcut) -> ttk.LabelFrame:
        card = self._make_card(self.shortcut_grid, shortcut.title)
        body = self._card_body(card)
        ttk.Label(body, text=shortcut.description, style="S1.SurfaceMuted.TLabel", wraplength=260, justify="left").pack(anchor="w")
        footer = ttk.Frame(body, style="S1.Surface.TFrame")
        footer.pack(fill="x", pady=(9, 0))
        ttk.Label(footer, text=shortcut.key_hint, style="S1.Sample.TLabel", padding=(6, 3)).pack(side="left")
        ttk.Button(
            footer,
            text="打开入口",
            command=lambda value=shortcut.route: self.show_route(value),
            style="S1.TButton",
        ).pack(side="right")
        return card

    def _build_pending_rows(self) -> None:
        self.pending_rows = ttk.Frame(self.pending_body, style="S1.Surface.TFrame")
        self.pending_rows.pack(fill="x")
        self.pending_empty = ttk.Label(
            self.pending_body,
            text="目前没有待确认事项。",
            style="S1.SurfaceMuted.TLabel",
        )
        self.pending_empty.pack(anchor="w", pady=4)

    def _build_device_rows(self) -> None:
        self.device_lines: list[ttk.Label] = []
        for _ in range(4):
            line = ttk.Label(self.device_body, style="S1.Surface.TLabel", anchor="w", padding=(0, 3))
            line.pack(fill="x")
            self.device_lines.append(line)
        ttk.Separator(self.device_body, style="S1.TSeparator").pack(fill="x", pady=(6, 5))
        self.device_note = ttk.Label(
            self.device_body,
            style="S1.SurfaceMuted.TLabel",
            text="设备数值为示例，不来自本机传感器。",
            wraplength=360,
            justify="left",
        )
        self.device_note.pack(anchor="w")

    def _build_job_table(self) -> None:
        self.job_tree = ttk.Treeview(
            self.jobs_body,
            columns=("time", "name", "status"),
            show="headings",
            height=3,
            selectmode="browse",
            style="S1.Treeview",
        )
        for key, title, width in (("time", "时间", 68), ("name", "作业", 210), ("status", "状态", 110)):
            self.job_tree.heading(key, text=title)
            self.job_tree.column(key, width=width, minwidth=55, stretch=(key == "name"), anchor="w")
        self.job_tree.pack(fill="x", expand=True)
        self.jobs_empty = ttk.Label(
            self.jobs_body,
            text="暂无作业记录。样机没有读取历史数据。",
            style="S1.SurfaceMuted.TLabel",
            padding=(2, 14),
            justify="left",
        )

    def _build_exception_view(self) -> None:
        self.exception_text = ttk.Label(
            self.exceptions_body,
            style="S1.Surface.TLabel",
            wraplength=430,
            justify="left",
            padding=(0, 3),
        )
        self.exception_text.pack(anchor="w", fill="x")
        self.exception_detail = ttk.Label(
            self.exceptions_body,
            style="S1.SurfaceMuted.TLabel",
            wraplength=430,
            justify="left",
        )
        self.exception_detail.pack(anchor="w", pady=(5, 0))
        self.exception_empty = ttk.Label(
            self.exceptions_body,
            text="没有异常记录。样机没有读取本机日志。",
            style="S1.SurfaceMuted.TLabel",
            padding=(2, 14),
            justify="left",
        )
        self.exception_empty.pack(anchor="w")

    def _make_card(self, parent: tk.Misc, title: str) -> ttk.LabelFrame:
        return ttk.LabelFrame(parent, text=title, style="S1.TLabelframe", padding=11)

    @staticmethod
    def _card_body(card: ttk.LabelFrame) -> ttk.Frame:
        body = ttk.Frame(card, style="S1.Surface.TFrame")
        body.pack(fill="both", expand=True)
        return body

    def _apply_theme(self) -> None:
        style = ttk.Style(self.root)
        tokens = apply_s1_styles(style, self.theme, self.font_family)
        # Use the exact S1 token palette; the derived styles only name semantic roles.
        style.configure(
            "S1.Sample.TLabel",
            background=tokens.surface,
            foreground=tokens.warning,
            font=(self.font_family, FONT_DETAIL_PT, "bold"),
        )
        style.configure(
            "S1.Success.TLabel",
            background=tokens.surface,
            foreground=tokens.success,
            font=(self.font_family, FONT_DETAIL_PT, "bold"),
        )
        style.configure(
            "S1.Warning.TLabel",
            background=tokens.surface,
            foreground=tokens.warning,
            font=(self.font_family, FONT_DETAIL_PT, "bold"),
        )
        style.configure(
            "S1.Error.TLabel",
            background=tokens.surface,
            foreground=tokens.error,
            font=(self.font_family, FONT_DETAIL_PT, "bold"),
        )
        style.configure(
            "S1.Vertical.TScrollbar",
            background=tokens.surface,
            troughcolor=tokens.window_bg,
            bordercolor=tokens.border,
            arrowcolor=tokens.muted,
        )
        style.configure(
            "S1.Primary.TButton",
            background=tokens.selection_bg,
            foreground=tokens.selection_fg,
            bordercolor=tokens.selection_bg,
            focuscolor=tokens.focus,
            focusthickness=2,
            font=(self.font_family, FONT_DETAIL_PT, "bold"),
            padding=(12, 7),
        )
        style.map(
            "S1.Primary.TButton",
            background=[("disabled", tokens.surface), ("pressed", tokens.selection_bg), ("active", tokens.selection_bg)],
            foreground=[("disabled", tokens.muted), ("pressed", tokens.selection_fg), ("active", tokens.selection_fg)],
            bordercolor=[("focus", tokens.focus), ("pressed", tokens.focus)],
        )
        style.configure(
            "S1.Nav.TButton",
            background=tokens.surface,
            foreground=tokens.text,
            anchor="w",
            bordercolor=tokens.surface,
            focuscolor=tokens.focus,
            focusthickness=2,
            font=(self.font_family, FONT_BODY_PT),
            padding=(10, 8),
        )
        style.map(
            "S1.Nav.TButton",
            background=[("disabled", tokens.surface), ("pressed", tokens.selection_bg), ("active", tokens.surface)],
            foreground=[("disabled", tokens.muted), ("pressed", tokens.selection_fg), ("active", tokens.text)],
            bordercolor=[("focus", tokens.focus), ("pressed", tokens.focus)],
        )
        style.configure(
            "S1.NavActive.TButton",
            background=tokens.selection_bg,
            foreground=tokens.selection_fg,
            anchor="w",
            bordercolor=tokens.focus,
            focuscolor=tokens.focus,
            focusthickness=2,
            font=(self.font_family, FONT_BODY_PT, "bold"),
            padding=(10, 8),
        )
        style.map(
            "S1.NavActive.TButton",
            background=[("disabled", tokens.surface), ("pressed", tokens.selection_bg), ("active", tokens.selection_bg)],
            foreground=[("disabled", tokens.muted), ("pressed", tokens.selection_fg), ("active", tokens.selection_fg)],
            bordercolor=[("focus", tokens.focus), ("pressed", tokens.focus)],
        )
        self.root.configure(background=tokens.window_bg)
        self.sidebar_canvas.configure(background=tokens.surface)
        self.dashboard_canvas.configure(background=tokens.window_bg)
        self.theme_button.configure(text="切换到深色" if self.theme == "light" else "切换到浅色")
        self._update_nav_styles()

    def _update_nav_styles(self, active: str = "home") -> None:
        for route, button in self._nav_buttons.items():
            button.configure(style="S1.NavActive.TButton" if route == active else "S1.Nav.TButton")

    def toggle_theme(self) -> None:
        self.theme = "dark" if self.theme == "light" else "light"
        self._apply_theme()

    def _apply_state(self) -> None:
        for item in self.pending_rows.winfo_children():
            item.destroy()
        if self.state == "empty":
            self.pending_empty.pack(anchor="w", pady=4)
            self.device_lines[0].configure(text="采样状态：尚未采集（示例）", style="S1.Warning.TLabel")
            self.device_lines[1].configure(text="CPU：未知（示例）", style="S1.Surface.TLabel")
            self.device_lines[2].configure(text="内存：未知（示例）", style="S1.Surface.TLabel")
            self.device_lines[3].configure(text="供电：未知（示例）", style="S1.Surface.TLabel")
            self.job_tree.pack_forget()
            self.jobs_empty.pack(fill="x")
            self.exception_text.pack_forget()
            self.exception_detail.pack_forget()
            self.exception_empty.pack(anchor="w")
            return

        self.pending_empty.pack_forget()
        pending = [
            ("工作流审批检查点（示例）", "完整计划待人工审阅；本样机不批准、不执行。"),
            ("文件重命名预览（示例）", "候选名称已准备；本样机不写入文件。"),
        ]
        for title, detail in pending:
            row = ttk.Frame(self.pending_rows, style="S1.Surface.TFrame")
            row.pack(fill="x", pady=4)
            text_col = ttk.Frame(row, style="S1.Surface.TFrame")
            text_col.pack(side="left", fill="x", expand=True)
            ttk.Label(text_col, text=title, style="S1.RowTitle.TLabel", wraplength=330).pack(anchor="w")
            ttk.Label(text_col, text=detail, style="S1.SurfaceMuted.TLabel", wraplength=330).pack(anchor="w", pady=(2, 0))
            ttk.Button(
                row,
                text="查看示例",
                style="S1.TButton",
                command=lambda: self.set_notice("仅展示示例内容；未查看真实计划或文件。"),
            ).pack(side="right", padx=(10, 0))

        if self.state == "exception":
            self.device_lines[0].configure(text="采样状态：异常（模拟）", style="S1.Error.TLabel")
            self.device_lines[1].configure(text="CPU：未知（示例）", style="S1.Surface.TLabel")
            self.device_lines[2].configure(text="内存：未知（示例）", style="S1.Surface.TLabel")
            self.device_lines[3].configure(text="供电：未知（示例）", style="S1.Surface.TLabel")
            self.exception_text.configure(text="采样读取失败（模拟异常）", style="S1.Error.TLabel")
            self.exception_detail.configure(text="示例原因：合成传感器返回不可用状态。不是本机故障报告。")
            self.exception_empty.pack_forget()
            self.job_tree.pack_forget()
            for row in NORMAL_JOBS[:2]:
                self.job_tree.insert("", "end", values=(row.time, row.name, row.status))
            self.job_tree.insert("", "end", values=("14:33", "设备状态采样（示例）", "失败（模拟）"))
            self.job_tree.pack(fill="x", expand=True)
            return

        self.device_lines[0].configure(text="采样状态：正常（示例）", style="S1.Success.TLabel")
        self.device_lines[1].configure(text="CPU：34%（示例）", style="S1.Surface.TLabel")
        self.device_lines[2].configure(text="内存：8.2 / 16 GB（示例）", style="S1.Surface.TLabel")
        self.device_lines[3].configure(text="供电：交流电（示例）", style="S1.Surface.TLabel")
        self.job_tree.pack_forget()
        for row in NORMAL_JOBS:
            self.job_tree.insert("", "end", values=(row.time, row.name, row.status))
        self.job_tree.pack(fill="x", expand=True)
        self.exception_text.pack_forget()
        self.exception_detail.pack_forget()
        self.exception_empty.pack(anchor="w")

    def show_route(self, route: str) -> None:
        title, description = ROUTES.get(route, ROUTES["home"])
        self.dashboard_canvas.grid_remove()
        self.dashboard_scrollbar.grid_remove()
        self.preview_page.grid()
        self.preview_title.configure(text=title)
        self.preview_description.configure(text=description)
        self._update_nav_styles(active=route)
        self.set_notice(f"已打开“{title}”样机说明页；没有调用现有功能。")

    def show_dashboard(self) -> None:
        self.preview_page.grid_remove()
        self.dashboard_canvas.grid()
        self.dashboard_scrollbar.grid()
        self.heading.configure(text="今天，从重要任务开始")
        self._update_nav_styles(active="home")

    def set_notice(self, message: str) -> None:
        self.notice_var.set(message)

    def _on_search(self, _event: tk.Event | None = None) -> str:
        query = self.search_var.get().strip().casefold()
        if any(word in query for word in ("窗口", "window")):
            route = "windows"
        elif any(word in query for word in ("工作空间", "场景", "workspace")):
            route = "workspace"
        elif any(word in query for word in ("文件", "搜索", "file")):
            route = "files"
        else:
            route = "commands"
        self.show_route(route)
        return "break"

    def _on_control_k(self, _event: tk.Event | None = None) -> str:
        self.show_route("commands")
        self.search_entry.focus_set()
        self.search_entry.selection_range(0, "end")
        return "break"

    def _queue_dashboard_layout(self, _event: tk.Event | None = None) -> None:
        if self._layout_after is not None:
            try:
                self.root.after_cancel(self._layout_after)
            except tk.TclError:
                pass
        self._layout_after = self.root.after_idle(self._layout_dashboard)

    def _layout_dashboard(self) -> None:
        if not self.dashboard.winfo_exists():
            return
        self._layout_after = None
        width = max(self.dashboard_canvas.winfo_width(), self.main.winfo_width() - 48)
        shortcut_columns = 4 if width >= 1120 else 2
        section_columns = 2 if width >= 700 else 1
        layout = (shortcut_columns, section_columns, section_columns)
        if self._last_columns == layout:
            return
        self._last_columns = layout

        for column in range(4):
            self.shortcut_grid.grid_columnconfigure(column, weight=1 if column < shortcut_columns else 0)
        for index, card in enumerate(self.shortcut_cards):
            card.grid_forget()
            card.grid(
                row=index // shortcut_columns,
                column=index % shortcut_columns,
                sticky="nsew",
                padx=(0 if index % shortcut_columns == 0 else 6, 0 if index % shortcut_columns == shortcut_columns - 1 else 6),
                pady=(0, 8),
            )

        for frame, cards, columns in (
            (self.middle_grid, (self.pending_card, self.device_card), section_columns),
            (self.lower_grid, (self.jobs_card, self.exceptions_card), section_columns),
        ):
            for column in range(2):
                frame.grid_columnconfigure(column, weight=1 if column < columns else 0)
            for index, card in enumerate(cards):
                card.grid_forget()
                card.grid(
                    row=index // columns,
                    column=index % columns,
                    sticky="nsew",
                    padx=(0 if index % columns == 0 else 7, 0 if index % columns == columns - 1 else 7),
                    pady=(0, 8),
                )

    def _resize_dashboard_content(self, event: tk.Event) -> None:
        self.dashboard_canvas.itemconfigure(self.dashboard_window, width=event.width)
        self._queue_dashboard_layout()

    def _update_dashboard_scrollregion(self, _event: tk.Event | None = None) -> None:
        self.dashboard_canvas.configure(scrollregion=self.dashboard_canvas.bbox("all"))

    def _resize_sidebar_content(self, event: tk.Event) -> None:
        self.sidebar_canvas.itemconfigure(self.sidebar_window, width=event.width)
        self._update_sidebar_scrollregion()

    def _update_sidebar_scrollregion(self, _event: tk.Event | None = None) -> None:
        self.sidebar_canvas.configure(scrollregion=self.sidebar_canvas.bbox("all"))
        if self.sidebar_canvas.winfo_height() <= 1:
            return
        if self.sidebar_content.winfo_reqheight() <= self.sidebar_canvas.winfo_height():
            self.sidebar_scrollbar.grid_remove()
        elif not self.sidebar_scrollbar.winfo_ismapped():
            self.sidebar_scrollbar.grid(row=0, column=1, sticky="ns")

def _configure_style(root: tk.Tk) -> ttk.Style:
    style = ttk.Style(root)
    if "clam" in style.theme_names() and style.theme_use() != "clam":
        style.theme_use("clam")
    return style


def _capture_window(root: tk.Tk, path: Path) -> None:
    """Save a real desktop capture of the Tk window; Pillow is capture-only."""
    try:
        from PIL import ImageGrab
    except ImportError as exc:
        raise RuntimeError("截图模式需要已存在的 Pillow；普通样机运行不需要 Pillow。") from exc

    path.parent.mkdir(parents=True, exist_ok=True)
    class RECT(ctypes.Structure):
        _fields_ = [(name, ctypes.c_long) for name in ("left", "top", "right", "bottom")]

    user32 = ctypes.windll.user32
    hwnd = user32.GetAncestor(root.winfo_id(), 2) or root.winfo_id()
    rect = RECT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        raise ctypes.WinError()
    # DWM returns the extended frame bounds in physical desktop pixels. Pillow's
    # desktop capture uses the same coordinate space, unlike DPI-virtualized
    # GetWindowRect coordinates from this process.
    screen = ImageGrab.grab(all_screens=True)
    frame = RECT()
    result = ctypes.windll.dwmapi.DwmGetWindowAttribute(
        hwnd, 9, ctypes.byref(frame), ctypes.sizeof(frame),  # DWMWA_EXTENDED_FRAME_BOUNDS
    )
    if result != 0:
        raise OSError(result, "DwmGetWindowAttribute(DWMWA_EXTENDED_FRAME_BOUNDS) failed.")
    virtual_left = user32.GetSystemMetrics(76)  # SM_XVIRTUALSCREEN
    virtual_top = user32.GetSystemMetrics(77)  # SM_YVIRTUALSCREEN
    scale_x = screen.width / user32.GetSystemMetrics(78)
    scale_y = screen.height / user32.GetSystemMetrics(79)
    box = (
        round(frame.left - virtual_left * scale_x),
        round(frame.top - virtual_top * scale_y),
        round(frame.right - virtual_left * scale_x),
        round(frame.bottom - virtual_top * scale_y),
    )
    if box[0] < 0 or box[1] < 0 or box[2] > screen.width or box[3] > screen.height:
        raise RuntimeError("Tk window is not fully inside the captured desktop; refusing a clipped screenshot.")
    image = screen.crop(box)
    image.save(path, format="PNG")
    print(f"Captured actual Tk window: {path} ({image.width}x{image.height}); DPI scaling is environment-specific.")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Standalone synthetic Tk/ttk V2.1 workbench prototype")
    parser.add_argument("--theme", choices=("light", "dark"), default="light")
    parser.add_argument("--state", choices=("normal", "exception", "empty"), default="normal")
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=820)
    parser.add_argument("--scroll-fraction", type=float, default=0.0, help="Capture view position: 0=top, 1=bottom.")
    parser.add_argument("--sidebar-scroll-fraction", type=float, default=0.0, help="Capture sidebar view: 0=top, 1=bottom.")
    parser.add_argument(
        "--tk-scale",
        type=float,
        default=1.0,
        help="Optional Tk font/metric simulation only; does not change Windows display DPI.",
    )
    parser.add_argument("--capture", type=Path, help="Optional real-window PNG capture path; Pillow is needed only for capture.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.width < 840 or args.height < 650:
        raise SystemExit("Minimum prototype geometry is 840 x 650 logical pixels.")
    if not 0.75 <= args.tk_scale <= 2.0:
        raise SystemExit("--tk-scale must be between 0.75 and 2.0.")
    if not 0.0 <= args.scroll_fraction <= 1.0:
        raise SystemExit("--scroll-fraction must be between 0 and 1.")
    if not 0.0 <= args.sidebar_scroll_fraction <= 1.0:
        raise SystemExit("--sidebar-scroll-fraction must be between 0 and 1.")

    root = tk.Tk()
    root.tk.call("tk", "scaling", args.tk_scale)
    _configure_style(root)
    app = WorkbenchPrototype(
        root,
        theme=args.theme,
        state=args.state,
        width=args.width,
        height=args.height,
    )
    if args.capture:
        error: list[BaseException] = []

        def capture_and_close() -> None:
            try:
                root.deiconify()
                root.attributes("-topmost", True)
                root.lift()
                root.focus_force()
                root.update_idletasks()
                root.update()
                root.after_idle(lambda: app.dashboard_canvas.yview_moveto(args.scroll_fraction))
                root.after_idle(lambda: app.sidebar_canvas.yview_moveto(args.sidebar_scroll_fraction))
                user32 = ctypes.windll.user32
                user32.SetCursorPos(user32.GetSystemMetrics(0) // 2, user32.GetSystemMetrics(1) // 2)
                root.after(700, capture_visible_window)
            except BaseException as exc:  # surfaced after the event loop exits
                error.append(exc)
                root.destroy()

        def capture_visible_window() -> None:
            try:
                root.update_idletasks()
                root.update()
                _capture_window(root, args.capture)
            except BaseException as exc:  # surfaced after the event loop exits
                error.append(exc)
            finally:
                root.destroy()

        root.after(900, capture_and_close)
        root.mainloop()
        if error:
            raise error[0]
    else:
        root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
