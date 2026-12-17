"""Chinese Tkinter desktop interface for local monitoring."""

from __future__ import annotations

import argparse
import json
import platform
import sqlite3
import sys
import threading
import time
import tkinter as tk
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

from . import BRAND_NAME, PRODUCT_NAME, VERSION_LABEL, WINDOW_TITLE
from .config import MonitorConfig, default_data_dir, load_config
from .control_center import ControlStatus, project_runtime_status
from .brand_assets import apply_brand, load_brand_image
from .coordination import CoordinationService, SchedulingWait
from .quick_commands import QuickCommandService
from .device_profile import DeviceProfileService, fact_label, provenance_label
from .automation_rules import AutomationRuleRuntime, AutomationRuleService
from .proactive_coordination import (
    CoordinationConfigError,
    CoordinationSnapshot,
    ProactiveCoordinationService,
    RouteResolution,
)
from .workflow import WorkflowRunner, WorkflowService
from .applications import ApplicationValidationError
from .launcher import LaunchOutcome, WindowsApplicationLauncher
from .models import Sample
from .monitor import MonitorController
from .resource_policy import DeviceHealthSnapshot, evaluate_resource_policy
from .report import write_html_report
from .sampler import create_system_sampler
from .session import open_monitor_store
from .s1_ui_theme import FONT_BODY_PT, font_family_for
from .single_instance import SingleInstanceGuard
from .storage import LocalStore
from .ui_preferences import (
    DEFAULT_PREFERENCES, UIPreferences, apply_preferences, configure_ui_styles,
    load_preferences, preferences_path, save_preferences, ui_palette,
)
from .tasking import (
    ApplicationLaunchRequest,
    TaskPreview,
    TaskService,
    execute_application_launch_and_audit,
)
from .trends import TrendAnalyzer
from .window_lifecycle import raise_if_open, reuse_or_create_window
from .ui_copy import decision_label, event_label, safe_error_message, skill_label, task_state_label

INSTANCE_MUTEX_NAME = r"Local\SuperBrain.V01.SingleInstance"


def responsive_main_window_geometry(screen_width: int, screen_height: int) -> tuple[str, tuple[int, int]]:
    """Return a centered main-window geometry that fits Tk's current screen coordinates."""
    width_px = max(1, int(screen_width))
    height_px = max(1, int(screen_height))
    width = min(1220, max(320, width_px - 48))
    height = min(790, max(320, height_px - 96))
    min_width = min(640, width)
    min_height = min(360, height)
    x = max(0, (width_px - width) // 2)
    y = max(0, (height_px - height) // 2)
    return f"{width}x{height}+{x}+{y}", (min_width, min_height)


def apply_responsive_main_window_geometry(root) -> None:
    geometry, minimum_size = responsive_main_window_geometry(
        root.winfo_screenwidth(), root.winfo_screenheight(),
    )
    root.geometry(geometry)
    root.minsize(*minimum_size)


def build_main_monitor_controls(parent, toggle_callback, close_callback):
    """Create the persistent bottom-row controls and return the monitor button."""
    controls = ttk.Frame(parent, style="SB.TFrame")
    controls.pack(side="bottom", fill="x", pady=(8, 0))
    toggle_button = ttk.Button(
        controls, text="开始监测", command=toggle_callback,
        style="SB.Home.Monitor.TButton", width=18,
    )
    toggle_button.pack(side="left")
    ttk.Button(controls, text="退出", command=close_callback, width=14).pack(
        side="right",
    )
    return toggle_button


def _show_list_or_empty(
    list_widget: tk.Widget,
    empty_label: ttk.Label,
    scrollbar_packs: tuple[tuple[ttk.Scrollbar, dict[str, object]], ...],
    *,
    has_items: bool,
    list_pack: dict[str, object],
) -> None:
    """Show either a native list and its scrollbars or one non-overlapping empty state."""
    list_widget.pack_forget()
    for scrollbar, _options in scrollbar_packs:
        scrollbar.pack_forget()
    if has_items:
        empty_label.pack_forget()
        for scrollbar, options in scrollbar_packs:
            scrollbar.pack(**options)
        list_widget.pack(**list_pack)
    else:
        empty_label.pack(fill="both", expand=True, padx=12, pady=12)


class _TrackedExecutor:
    """Executor facade that lets Tk shutdown poll outstanding work without waiting."""

    def __init__(self, executor: ThreadPoolExecutor, on_submit) -> None:
        self._executor = executor
        self._on_submit = on_submit

    def submit(self, function, /, *args, **kwargs):
        future = self._executor.submit(function, *args, **kwargs)
        self._on_submit(future)
        return future


class SuperBrainApp:
    def __init__(self, root: tk.Tk, data_dir: Path, config: MonitorConfig, store: LocalStore) -> None:
        self.root = root
        self.root.title(WINDOW_TITLE)
        apply_responsive_main_window_geometry(self.root)
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.config = config
        self.store = store
        self.data_dir = data_dir
        self.ui_preferences_path = preferences_path(data_dir)
        self.ui_preferences, self._ui_preferences_notice = load_preferences(self.ui_preferences_path)
        self._brand_logo = None
        sampler = create_system_sampler()
        self.profile = DeviceProfileService(self.store, sampler)
        self.profile.initialize_profile()
        self.trends = TrendAnalyzer(self.store, config.sample_interval_seconds)
        self.controller = MonitorController(self.store, sampler, config)
        self.task_service = TaskService(self.store, config.sample_interval_seconds)
        self.window_switch_service = None
        self.coordination = CoordinationService(
            self.store, sample_interval_seconds=config.sample_interval_seconds,
        )
        self.automation_rule_service = AutomationRuleService(self.store, self.task_service, config)
        self.launcher = WindowsApplicationLauncher()
        self.workflow_service = WorkflowService(self.store, self.task_service)
        self.proactive_coordination = ProactiveCoordinationService(
            self.store, self.workflow_service, self.automation_rule_service,
            data_dir, config.sample_interval_seconds,
        )
        self._closing = False
        self._task_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="SuperBrainTask")
        self._pending_futures: set[Future] = set()
        self._pending_futures_lock = threading.Lock()
        self._tracked_executor = _TrackedExecutor(self._task_executor, self._track_future)
        self._workflow_runner = WorkflowRunner(
            self.store.database_path,
            sample_interval_seconds=config.sample_interval_seconds,
            launcher=self.launcher,
        )
        self._workflow_submissions_lock = threading.Lock()
        self._workflow_submissions: set[str] = set()
        self.automation_runtime = AutomationRuleRuntime(
            self.automation_rule_service, config,
            on_workflow_queued=self._submit_workflow,
            on_state_changed=self._on_automation_state_changed,
        )
        self.workflow_service.recover_abandoned()
        self.automation_runtime.refresh()
        self._task_future: Future[LaunchOutcome] | None = None
        self._active_task_id: str | None = None
        self._active_launch_request: ApplicationLaunchRequest | None = None
        self._task_poll_id: str | None = None
        self._skills_window: tk.Toplevel | None = None
        self._skills_refresh_callback = None
        self._file_workspace = None
        self._automation_window = None
        self._automation_rules_window = None
        self._workflow_window = None
        self._coordination_window = None
        self._window_center = None
        self._diagnostics_window = None
        self._personal_knowledge_window = None
        self._personal_skill_window = None
        self._insight_window = None
        self._navigation_window = None
        self._settings_window = None
        self._quick_control_panel = None
        self._diagnostics_service = None
        self._scenario_window = None
        self._scenario_service = None
        self._scenario_advice_service = None
        self._scenario_advice_future: Future | None = None
        self._scenario_advice_future_ui_generation = 0
        self._scenario_advice_validation_future: Future | None = None
        self._scenario_advice_validation_ui_generation = 0
        self._scenario_advice_validation_pending = None
        self._scenario_advice_ui_generation = 0
        self._scenario_advice_event: threading.Event | None = None
        self._scenario_advice_poll_id: str | None = None
        self._scenario_advice_debounce_id: str | None = None
        self._scenario_advice_last_request = 0.0
        self._scenario_advice_pending_trigger: str | None = None
        self._latest_scenario_evaluation = None
        self._proactive_snapshot = self.proactive_coordination.latest()
        self._proactive_future: Future | None = None
        self._proactive_pending_refresh = False
        self._proactive_action_future: Future | None = None
        self._proactive_action_kind: str | None = None
        self._proactive_action_signature: str | None = None
        self._proactive_window = None
        self._scenario_focus_active = False
        self._scenario_target_change_unsubscribe = None
        self._quick_command_window = None
        self._quick_command_service: QuickCommandService | None = None
        self._simple_windows: dict[str, tk.Toplevel] = {}
        self._skills_navigation_callback = None
        self._shutdown_poll_id: str | None = None
        self.after_id: str | None = None
        self.latest_sample: Sample | None = None
        self._dashboard_ready = False
        self._build_widgets(data_dir)
        apply_preferences(ttk.Style(self.root), self.root, self.ui_preferences)
        self._configure_dashboard_styles(ttk.Style(self.root))
        self._brand_logo = apply_brand(self.root, theme=self.ui_preferences.theme)
        self._dashboard_ready = True
        self._render_proactive_summary(self._proactive_snapshot)
        self._scenario_target_change_unsubscribe = self.store.subscribe_scenario_target_changes(
            self._on_scenario_target_state_changed,
        )
        self._render_history()
        self._render_status()
        self._render_coordination_alert()
        self.root.bind("<FocusIn>", self._on_scenario_focus_in, add="+")
        self.root.bind("<FocusOut>", self._on_scenario_focus_out, add="+")
        self._scenario_advice_debounce_id = self.root.after(
            500, self._initial_scenario_advice,
        )
        for queued_run in self.workflow_service.pending_runs():
            self._submit_workflow(queued_run)

    def _configure_dashboard_styles(self, style=None) -> None:
        """Apply the approved home palette using the existing shared S1 tokens."""
        style = style or ttk.Style(self.root)
        configure_ui_styles(style, self.ui_preferences)
        palette = ui_palette(self.ui_preferences)
        family = font_family_for(self.root)
        dark = self.ui_preferences.theme == "dark"
        home_blue = "#A9B8F5" if dark else "#5574DB"
        home_blue_text = "#172033" if dark else "#FFFFFF"
        link_blue = "#A9B8F5" if dark else "#4D69CC"
        nav_selected_bg = "#34425A" if dark else "#EEF2FC"
        nav_selected_hover = "#3B4B65" if dark else "#E3EAFB"
        nav_selected_fg = "#D6DFFC" if dark else "#3657B7"
        primary_bg = home_blue if dark else "#DDE6FC"
        primary_hover = "#B9C6F8" if dark else "#CFDCFA"
        primary_fg = home_blue_text if dark else "#253247"
        soft_border = "#354155" if dark else "#E7ECF3"
        action_surface = "#202B3B" if dark else "#F5F7FB"
        metric_surface = "#1F2A3A" if dark else "#F6F8FB"
        accent_text = palette["warning"]

        style.configure("SB.Home.TFrame", background=palette["bg"])
        style.configure("SB.Home.Sidebar.TFrame", background=palette["bg"])
        style.configure(
            "SB.Home.Card.TFrame", background=palette["surface"],
            bordercolor=soft_border, borderwidth=1, relief="flat",
        )
        style.configure(
            "SB.Home.Inner.TFrame", background=palette["surface"],
            borderwidth=0, relief="flat",
        )
        style.configure(
            "SB.Home.Metric.TFrame", background=metric_surface,
            bordercolor=metric_surface, borderwidth=0, relief="flat",
        )
        style.configure(
            "SB.Home.Action.TFrame", background=action_surface,
            bordercolor=action_surface, borderwidth=0, relief="flat",
        )
        style.configure(
            "SB.Home.StatusTile.TFrame", background=metric_surface,
            bordercolor=metric_surface, borderwidth=0, relief="flat",
        )
        style.configure(
            "SB.Home.Dnd.TCheckbutton",
            background=metric_surface, foreground=palette["fg"],
            focuscolor=palette["focus"], focusthickness=2,
            font=(family, FONT_BODY_PT), padding=(0, 0),
        )
        style.map(
            "SB.Home.Dnd.TCheckbutton",
            background=[
                ("disabled", metric_surface), ("active", metric_surface),
                ("pressed", metric_surface),
            ],
            foreground=[
                ("disabled", palette["muted"]), ("focus", palette["fg"]),
                ("active", palette["fg"]),
            ],
        )
        self._home_divider_color = soft_border
        for divider_name in ("home_device_divider", "home_runtime_divider"):
            divider = getattr(self, divider_name, None)
            if isinstance(divider, tk.Frame):
                divider.configure(background=soft_border)
        style.configure(
            "SB.Home.PageTitle.TLabel", background=palette["bg"],
            foreground=palette["fg"], font=(family, 20, "bold"),
        )
        style.configure(
            "SB.Home.PageSubtitle.TLabel", background=palette["bg"],
            foreground=palette["muted"], font=(family, 11),
        )
        style.configure(
            "SB.Home.Brand.TLabel", background=palette["bg"],
            foreground=palette["fg"], font=(family, 14, "bold"),
        )
        style.configure(
            "SB.Home.BrandCaption.TLabel", background=palette["bg"],
            foreground=palette["muted"], font=(family, 9),
        )
        style.configure(
            "SB.Home.CardTitle.TLabel", background=palette["surface"],
            foreground=palette["fg"], font=(family, 13, "bold"),
        )
        style.configure(
            "SB.Home.ActionDescription.TLabel", background=action_surface,
            foreground=palette["muted"], font=(family, 10),
        )
        style.configure(
            "SB.Home.MetricLabel.TLabel", background=metric_surface,
            foreground=palette["muted"], font=(family, 10),
        )
        style.configure(
            "SB.Home.MetricValue.TLabel", background=metric_surface,
            foreground=palette["fg"], font=(family, 15, "bold"),
        )
        style.configure(
            "SB.Home.Body.TLabel", background=metric_surface,
            foreground=palette["fg"], font=(family, 10),
        )
        style.configure(
            "SB.Home.DeviceSummary.TLabel", background=palette["surface"],
            foreground=palette["fg"], font=(family, 10),
        )
        style.configure(
            "SB.Home.Muted.TLabel", background=palette["surface"],
            foreground=palette["muted"], font=(family, 9),
        )
        style.configure(
            "SB.Home.Nav.TButton", background=palette["bg"], foreground=palette["fg"],
            bordercolor=palette["bg"], borderwidth=0, relief="flat",
            anchor="w", padding=(10, 9), focuscolor=palette["focus"],
            focusthickness=2, font=(family, 10),
        )
        style.map(
            "SB.Home.Nav.TButton",
            background=[("active", palette["hover"]), ("pressed", palette["hover"])],
            foreground=[("disabled", palette["muted"])],
            bordercolor=[("focus", palette["focus"])],
        )
        style.configure(
            "SB.Home.NavActive.TButton", background=nav_selected_bg,
            foreground=nav_selected_fg, bordercolor=nav_selected_bg,
            borderwidth=0, relief="flat", anchor="w", padding=(10, 9),
            focuscolor=palette["focus"], focusthickness=2,
            font=(family, 10, "bold"),
        )
        style.map(
            "SB.Home.NavActive.TButton",
            background=[("active", nav_selected_hover), ("pressed", nav_selected_hover)],
            foreground=[("disabled", nav_selected_fg)],
            bordercolor=[("focus", palette["focus"])],
        )
        style.configure(
            "SB.Home.Search.TButton", background=palette["surface"],
            foreground=palette["muted"], bordercolor=soft_border,
            borderwidth=1, relief="solid", anchor="w", padding=(14, 9),
            focuscolor=palette["focus"], focusthickness=2, font=(family, 10),
        )
        style.map(
            "SB.Home.Search.TButton",
            background=[("active", palette["hover"]), ("pressed", palette["hover"])],
            foreground=[("focus", palette["fg"]), ("active", palette["fg"])],
            bordercolor=[("focus", palette["focus"])],
        )
        style.configure(
            "SB.Home.Primary.TButton", background=primary_bg,
            foreground=primary_fg, bordercolor=primary_bg,
            focuscolor=palette["focus"], focusthickness=2,
            borderwidth=0, relief="flat", anchor="w", padding=(12, 9),
            font=(family, 10, "bold"),
        )
        style.map(
            "SB.Home.Primary.TButton",
            background=[("disabled", palette["border"]), ("pressed", primary_hover),
                        ("active", primary_hover)],
            foreground=[("disabled", palette["muted"])],
            bordercolor=[("focus", palette["focus"])],
        )
        style.configure(
            "SB.Home.Action.TButton", background=palette["surface"],
            foreground=palette["fg"], bordercolor=soft_border,
            focuscolor=palette["focus"], focusthickness=2,
            borderwidth=0, relief="flat", anchor="w", padding=(12, 10),
            font=(family, 10, "bold"),
        )
        style.map(
            "SB.Home.Action.TButton",
            background=[("active", palette["hover"]), ("pressed", palette["hover"])],
            bordercolor=[("focus", palette["focus"])],
        )
        style.configure(
            "SB.Home.Link.TButton", background=palette["surface"],
            foreground=link_blue, borderwidth=0, relief="flat",
            padding=(4, 2), focuscolor=palette["focus"],
            font=(family, 9, "bold"),
        )
        style.map(
            "SB.Home.Link.TButton",
            background=[("active", palette["hover"]), ("pressed", palette["hover"])],
            foreground=[("disabled", palette["muted"])],
        )
        style.configure(
            "SB.Home.Status.TLabel", background=palette["surface"],
            foreground=palette["muted"], font=(family, 9, "bold"),
        )
        style.configure(
            "SB.Home.StatusAlert.TLabel", background=palette["surface"],
            foreground=palette["error"], font=(family, 9, "bold"),
        )
        style.configure(
            "SB.Home.StatusActive.TLabel", background=palette["surface"],
            foreground=palette["success"], font=(family, 9, "bold"),
        )
        style.configure(
            "SB.Home.Accent.TLabel", background=palette["surface"],
            foreground=accent_text, font=(family, 9, "bold"),
        )
        style.configure(
            "SB.Home.BrandRule.TFrame", background="#D9A052" if dark else "#E9AD62",
        )
        style.configure(
            "SB.Home.Monitor.TButton", background=palette["surface"],
            foreground=link_blue, bordercolor=soft_border, borderwidth=1,
            relief="solid", focuscolor=palette["focus"], focusthickness=2,
            padding=(12, 8), font=(family, 10, "bold"),
        )
        style.map(
            "SB.Home.Monitor.TButton",
            background=[("disabled", palette["surface"]), ("pressed", palette["hover"]),
                        ("active", palette["hover"])],
            foreground=[("disabled", palette["muted"])],
            bordercolor=[("focus", palette["focus"])],
        )

    def _dashboard_action_specs(self):
        """Return the four approved home shortcuts, each backed by an existing route."""
        return (
            ("启动工作空间", lambda: self.open_automation_center(tab="workspace")),
            ("管理应用权限", lambda: self.open_skills_center(tab="apps")),
            ("查看设备监测", self.open_trends),
            ("打开设置", self.open_settings_center),
        )

    def _dashboard_header_action_specs(self):
        """Expose the real command center and quick-control panel on the home header."""
        return (
            ("⌕  搜索功能、文件、设备…    Ctrl+K", self.open_quick_command_center),
            ("快速控制", self.open_quick_control_panel),
        )

    def _history_list_theme_options(self) -> dict[str, str]:
        palette = ui_palette(self.ui_preferences)
        return {
            "background": palette["surface"],
            "foreground": palette["fg"],
            "selectbackground": palette["accent"],
            "selectforeground": palette["accent_fg"],
            "highlightbackground": palette["border"],
            "highlightcolor": palette["focus"],
        }

    def _build_widgets(self, data_dir: Path) -> None:
        self._configure_dashboard_styles()
        self.computer_var = tk.StringVar(value="硬件信息将在有效采样后显示")
        self.cpu_var = tk.StringVar(value="等待采样")
        self.freq_var = tk.StringVar(value="等待采样")
        self.memory_var = tk.StringVar(value="等待采样")
        self.power_var = tk.StringVar(value="未知")
        self.status_var = tk.StringVar(value="监测已暂停")
        self.sample_time_var = tk.StringVar(value="")
        self.reason_var = tk.StringVar(value="")
        self.alert_var = tk.StringVar(value="暂无设备提醒")
        self.scenario_advice_var = tk.StringVar(value="主动情境建议状态未知")
        self.proactive_status_var = tk.StringVar(value="未知")
        self.dnd_status_var = tk.StringVar(value="未知")
        self.home_dnd_var = tk.BooleanVar(value=False)
        self.home_dnd_label_var = tk.StringVar(value="勿扰模式：状态未知")
        self.home_dnd_toggle_button: ttk.Checkbutton | None = None
        self.approvals_status_var = tk.StringVar(value="待确认数量未知")
        self.freshness_var = tk.StringVar(value="等待首次采样")
        self.control_status: ControlStatus | None = None
        self.proactive_attention_var = tk.StringVar(value="没有当前可提示事项；关注开关默认关闭。")
        self.preferences_note_var = tk.StringVar(value=self._ui_preferences_notice or "")
        self._dashboard_wrapped_labels = []
        self.home_sample_summary_var = tk.StringVar(value=self.freshness_var.get())

        spacing = 8 if self.ui_preferences.density == "compact" else 12
        self._home_spacing = spacing
        outer = ttk.Frame(self.root, padding=(14, 10), style="SB.TFrame")
        outer.pack(fill="both", expand=True)
        self.toggle_button = build_main_monitor_controls(
            outer, self.toggle_monitoring, self.close,
        )

        body = ttk.Frame(outer, style="SB.TFrame")
        body.pack(fill="both", expand=True)
        body.grid_rowconfigure(0, weight=1)
        body.grid_columnconfigure(1, weight=1)

        sidebar = ttk.Frame(
            body, padding=(0, 0, 14, 0), style="SB.Home.Sidebar.TFrame",
            width=248,
        )
        sidebar.grid(row=0, column=0, sticky="ns")
        # The sidebar's children use pack; grid_propagate does not constrain
        # their requested width.  Keep the navigation at its intended width
        # so the decorative Canvas cannot expand the entire sidebar column.
        sidebar.pack_propagate(False)
        self.dashboard_sidebar = sidebar

        brand = ttk.Frame(sidebar, style="SB.Home.Sidebar.TFrame")
        brand.pack(fill="x", pady=(2, 18))
        self.header_logo_image = load_brand_image(
            self.root, theme=self.ui_preferences.theme, role="A3",
        )
        self.header_logo_label = None
        if self.header_logo_image is not None:
            self.header_logo_label = ttk.Label(
                brand, image=self.header_logo_image, style="SB.Home.Brand.TLabel",
            )
            self.header_logo_label.pack(side="left", padx=(0, 8))
        brand_text = ttk.Frame(brand, style="SB.Home.Sidebar.TFrame")
        brand_text.pack(side="left", fill="x", expand=True)
        ttk.Label(brand_text, text=BRAND_NAME, style="SB.Home.Brand.TLabel").pack(anchor="w")
        ttk.Label(
            brand_text, text="本机工作台", style="SB.Home.BrandCaption.TLabel",
        ).pack(anchor="w", pady=(1, 0))

        nav = ttk.Frame(sidebar, style="SB.Home.Sidebar.TFrame")
        nav.pack(fill="x")
        self.dashboard_nav_buttons = {}
        self.dashboard_nav_routes = {
            "home": self._show_monitor_home,
            "device": self.open_trends,
            "workspace": lambda: self.open_automation_center(tab="workspace"),
            "apps": lambda: self.open_skills_center(tab="apps"),
            "settings": self.open_settings_center,
        }
        for key, label, icon in (
            ("home", "工作台", "⌂"),
            ("device", "设备监测", "▣"),
            ("workspace", "工作空间", "▤"),
            ("apps", "应用与权限", "▦"),
            ("settings", "设置与状态", "⚙"),
        ):
            button = ttk.Button(
                nav, text=f"{icon}   {label}",
                style="SB.Home.NavActive.TButton" if key == "home" else "SB.Home.Nav.TButton",
                command=self.dashboard_nav_routes[key],
            )
            button.pack(fill="x", pady=2)
            self.dashboard_nav_buttons[key] = button

        ttk.Separator(sidebar).pack(fill="x", pady=(14, 8))
        self.dashboard_all_features_button = ttk.Button(
            sidebar, text="全部功能", style="SB.Home.Nav.TButton",
            command=self.open_feature_navigation,
        )
        self.dashboard_all_features_button.pack(fill="x", pady=2)
        self.dashboard_scenario_button = None

        sidebar_motif = tk.Canvas(
            sidebar, height=78, background=ui_palette(self.ui_preferences)["bg"],
            borderwidth=0, highlightthickness=0, takefocus=False,
        )
        sidebar_motif.pack(side="bottom", fill="x", pady=(8, 0))
        self.sidebar_brand_motif = sidebar_motif
        sidebar_motif.bind("<Configure>", lambda _event: self._draw_home_brand_motif(), add="+")

        dashboard_view = ttk.Frame(body, style="SB.Home.TFrame")
        dashboard_view.grid(row=0, column=1, sticky="nsew")
        dashboard_view.grid_rowconfigure(1, weight=1)
        dashboard_view.grid_columnconfigure(0, weight=1)

        header = ttk.Frame(dashboard_view, style="SB.Home.TFrame")
        header.grid(row=0, column=0, sticky="ew", pady=(0, spacing + 2))
        header.grid_columnconfigure(0, weight=1)
        self.dashboard_header_actions_frame = header
        self.dashboard_header_buttons = []
        search_label, search_command = self._dashboard_header_action_specs()[0]
        self.command_search_button = ttk.Button(
            header, text=search_label, command=search_command,
            style="SB.Home.Search.TButton", takefocus=True,
        )
        self.command_search_button.grid(row=0, column=0, sticky="ew", padx=(0, 12))
        self.dashboard_header_buttons.append(self.command_search_button)
        self.header_version_label = ttk.Label(
            header, text=VERSION_LABEL, style="SB.Home.BrandCaption.TLabel",
        )
        self.header_version_label.grid(row=0, column=1, padx=(0, 12))
        quick_label, quick_command = self._dashboard_header_action_specs()[1]
        quick_button = ttk.Button(
            header, text=quick_label, command=quick_command, style="SB.TButton",
        )
        quick_button.grid(row=0, column=2, sticky="e")
        self.dashboard_header_buttons.append(quick_button)
        self.dashboard_quick_control_button = quick_button
        if self._ui_preferences_notice:
            ttk.Label(
                dashboard_view, textvariable=self.preferences_note_var,
                style="SB.Subdued.TLabel", wraplength=600, justify="left",
            ).grid(row=1, column=0, sticky="ew", pady=(0, 6))
            dashboard_view.grid_rowconfigure(1, weight=0)

        palette = ui_palette(self.ui_preferences)
        dashboard_row = 2 if self._ui_preferences_notice else 1
        dashboard_view.grid_rowconfigure(dashboard_row, weight=1)
        self.dashboard_canvas = tk.Canvas(
            dashboard_view, background=palette["bg"], borderwidth=0,
            highlightthickness=0, takefocus=False,
        )
        self.dashboard_canvas.grid(row=dashboard_row, column=0, sticky="nsew")
        self.dashboard_scrollbar = ttk.Scrollbar(
            dashboard_view, orient="vertical", command=self.dashboard_canvas.yview,
        )
        self.dashboard_scrollbar.grid(row=dashboard_row, column=1, sticky="ns")
        self.dashboard_canvas.configure(yscrollcommand=self.dashboard_scrollbar.set)
        main = ttk.Frame(
            self.dashboard_canvas, style="SB.Home.TFrame",
            padding=(0, 0, 8, 0),
        )
        self._dashboard_canvas_window = self.dashboard_canvas.create_window(
            (0, 0), window=main, anchor="nw",
        )
        main.bind("<Configure>", self._update_dashboard_scrollregion, add="+")
        self.dashboard_canvas.bind("<Configure>", self._resize_dashboard_content, add="+")
        for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.dashboard_canvas.bind(sequence, self._scroll_dashboard, add="+")
        self.dashboard_main = main

        page_heading = ttk.Frame(main, style="SB.Home.TFrame")
        page_heading.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, spacing))
        page_heading.grid_columnconfigure(0, weight=1)
        title_area = ttk.Frame(page_heading, style="SB.Home.TFrame")
        title_area.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        ttk.Label(title_area, text="本机工作台", style="SB.Home.PageTitle.TLabel").pack(anchor="w")
        ttk.Label(
            title_area, text="掌握设备状态，进入高效的工作节奏。",
            style="SB.Home.PageSubtitle.TLabel",
        ).pack(anchor="w", pady=(3, 0))
        self.home_brand_rule = ttk.Frame(
            title_area, style="SB.Home.BrandRule.TFrame", width=36, height=3,
        )
        self.home_brand_rule.pack(anchor="w", pady=(8, 0))
        self.home_brand_motif = tk.Canvas(
            page_heading, width=176, height=58,
            background=palette["bg"], borderwidth=0,
            highlightthickness=0, takefocus=False,
        )
        self.home_brand_motif.grid(row=0, column=1, sticky="e")
        self.home_brand_motif.bind(
            "<Configure>", lambda _event: self._draw_home_brand_motif(), add="+",
        )

        card_padding = 10
        device = ttk.Frame(main, padding=card_padding, style="SB.Home.Card.TFrame")
        self.home_device_card = device
        device.grid(row=1, column=0, sticky="nsew", pady=(0, spacing))
        device_header = ttk.Frame(device, style="SB.Home.Inner.TFrame")
        device_header.pack(fill="x", pady=(0, 7))
        ttk.Label(device_header, text="设备状态", style="SB.Home.CardTitle.TLabel").pack(side="left")
        self.home_monitor_status_label = ttk.Label(
            device_header, textvariable=self.status_var, style="SB.Home.Status.TLabel",
        )
        self.home_monitor_status_label.pack(side="right")
        device_summary = ttk.Frame(device, style="SB.Home.Inner.TFrame")
        # Share the overview row's height with the illustration and truthful
        # summary instead of leaving an empty block beneath the device card.
        device_summary.pack(fill="x", expand=True, pady=(2, 0))
        self.home_device_mark = tk.Canvas(
            device_summary, width=64, height=48,
            background=ui_palette(self.ui_preferences)["surface"],
            borderwidth=0, highlightthickness=0, takefocus=False,
        )
        self.home_device_mark.pack(side="left", padx=(0, 12), pady=(4, 0))
        self.home_device_mark.bind(
            "<Configure>", lambda _event: self._draw_home_device_mark(), add="+",
        )
        computer = ttk.Label(
            device_summary, textvariable=self.computer_var, style="SB.Home.DeviceSummary.TLabel",
            justify="left", wraplength=420,
        )
        computer.pack(side="left", anchor="center", fill="x", expand=True, pady=(4, 0))
        self.home_device_summary_label = computer
        self.home_device_summary_frame = device_summary
        self.home_device_divider = tk.Frame(
            device, background=self._home_divider_color, height=1,
            borderwidth=0, highlightthickness=0, takefocus=False,
        )
        self.home_device_divider.pack(fill="x", padx=8, pady=(4, 4))
        meta = ttk.Frame(device, style="SB.Home.Inner.TFrame")
        meta.pack(fill="x")
        self._dashboard_wrapped_labels.append(computer)
        self.home_device_status_frame = ttk.Frame(meta, style="SB.Home.Inner.TFrame")
        self.home_device_status_frame.pack(fill="x")
        for column in range(2):
            self.home_device_status_frame.grid_columnconfigure(
                column, weight=1, uniform="home-device-status",
            )
        power_tile = ttk.Frame(
            self.home_device_status_frame, padding=(8, 6),
            style="SB.Home.StatusTile.TFrame",
        )
        power_tile.grid(row=0, column=0, sticky="nsew", padx=(0, 5))
        self.home_power_row = power_tile
        ttk.Label(power_tile, text="电源", style="SB.Home.MetricLabel.TLabel").pack(anchor="w")
        ttk.Label(power_tile, textvariable=self.power_var, style="SB.Home.Body.TLabel").pack(
            anchor="w", pady=(2, 0),
        )
        sample_tile = ttk.Frame(
            self.home_device_status_frame, padding=(8, 6),
            style="SB.Home.StatusTile.TFrame",
        )
        sample_tile.grid(row=0, column=1, sticky="nsew", padx=(5, 0))
        self.home_sample_tile = sample_tile
        ttk.Label(sample_tile, text="采样状态", style="SB.Home.MetricLabel.TLabel").pack(anchor="w")
        sample_value = ttk.Label(
            sample_tile, textvariable=self.home_sample_summary_var,
            style="SB.Home.Body.TLabel", wraplength=190, justify="left",
        )
        sample_value.pack(anchor="w", fill="x", pady=(2, 0))
        self.home_sample_value_label = sample_value
        self._dashboard_wrapped_labels.append(sample_value)
        self.reason_label = ttk.Label(
            device, textvariable=self.reason_var, style="SB.Home.Muted.TLabel",
            wraplength=440, justify="left",
        )
        self.reason_label.pack(anchor="w", pady=(5, 0))
        self._dashboard_wrapped_labels.append(self.reason_label)
        self.home_device_detail_button = ttk.Button(
            device, text="查看设备详情  ›", style="SB.Home.Link.TButton",
            command=self.open_device_profile,
        )
        self.home_device_detail_button.pack(anchor="w", pady=(4, 0))
        self.reason_var.trace_add("write", lambda *_args: self._sync_home_reason_visibility())
        self.freshness_var.trace_add("write", lambda *_args: self._refresh_home_sample_summary())
        self.sample_time_var.trace_add("write", lambda *_args: self._refresh_home_sample_summary())
        self._refresh_home_sample_summary()
        self._sync_home_reason_visibility()

        runtime = ttk.Frame(main, padding=card_padding, style="SB.Home.Card.TFrame")
        self.home_runtime_card = runtime
        runtime.grid(row=1, column=1, sticky="nsew", pady=(0, spacing))
        runtime_heading = ttk.Frame(runtime, style="SB.Home.Inner.TFrame")
        runtime_heading.pack(fill="x", pady=(0, 2))
        ttk.Label(runtime_heading, text="运行概况", style="SB.Home.CardTitle.TLabel").pack(side="left")
        ttk.Label(
            runtime_heading, text="应用状态", style="SB.Home.Accent.TLabel",
        ).pack(side="right")
        self.dashboard_metric_frame = ttk.Frame(runtime, style="SB.Home.Inner.TFrame")
        self.dashboard_metric_frame.pack(fill="x")
        self.dashboard_metric_tiles = []
        for label, variable in (
            ("CPU", self.cpu_var),
            ("内存", self.memory_var),
            ("频率", self.freq_var),
        ):
            tile = ttk.Frame(
                self.dashboard_metric_frame, padding=(5, 4),
                style="SB.Home.Metric.TFrame",
            )
            ttk.Label(tile, text=label, style="SB.Home.MetricLabel.TLabel").pack(anchor="w")
            ttk.Label(tile, textvariable=variable, style="SB.Home.MetricValue.TLabel").pack(
                anchor="w", pady=(1, 0),
            )
            self.dashboard_metric_tiles.append(tile)
        self.home_runtime_divider = tk.Frame(
            runtime, background=self._home_divider_color, height=1,
            borderwidth=0, highlightthickness=0, takefocus=False,
        )
        self.home_runtime_divider.pack(fill="x", padx=8, pady=(0, 1))
        self.dashboard_runtime_status_frame = ttk.Frame(runtime, style="SB.Home.Inner.TFrame")
        self.dashboard_runtime_status_frame.pack(fill="x")
        self.dashboard_runtime_status_tiles = []
        self.dashboard_runtime_value_labels = []
        self.dashboard_approval_tile = None
        self._dashboard_show_approvals = True
        for label, variable in (
            ("待确认", self.approvals_status_var),
            ("主动建议", self.proactive_status_var),
            ("勿扰模式", self.dnd_status_var),
        ):
            tile = ttk.Frame(
                self.dashboard_runtime_status_frame, padding=(4, 1),
                style="SB.Home.StatusTile.TFrame",
            )
            self.dashboard_runtime_status_tiles.append(tile)
            if label == "待确认":
                self.dashboard_approval_tile = tile
            if label == "勿扰模式":
                self.home_dnd_toggle_button = ttk.Checkbutton(
                    tile,
                    textvariable=self.home_dnd_label_var,
                    variable=self.home_dnd_var,
                    command=self._toggle_home_dnd,
                    style="SB.Home.Dnd.TCheckbutton",
                )
                self.home_dnd_toggle_button.state(["disabled"])
                self.home_dnd_toggle_button.pack(anchor="w", fill="x", expand=True)
                continue
            ttk.Label(tile, text=label, style="SB.Home.MetricLabel.TLabel").pack(anchor="w")
            value = ttk.Label(
                tile, textvariable=variable, style="SB.Home.Body.TLabel",
                wraplength=180, justify="left",
            )
            value.pack(anchor="w", fill="x", expand=True, pady=(1, 0))
            self.dashboard_runtime_value_labels.append(value)
        ttk.Label(
            runtime, textvariable=self.alert_var, style="SB.Home.Muted.TLabel",
            wraplength=320, justify="left",
        ).pack(anchor="w", fill="x", pady=(2, 0))
        self._dashboard_wrapped_labels.append(runtime.winfo_children()[-1])
        ttk.Label(
            runtime, textvariable=self.proactive_attention_var,
            style="SB.Home.Muted.TLabel", wraplength=320, justify="left",
        ).pack(anchor="w", fill="x", pady=(0, 0))
        self._dashboard_wrapped_labels.append(runtime.winfo_children()[-1])
        runtime_actions = ttk.Frame(runtime, style="SB.Home.Inner.TFrame")
        runtime_actions.pack(fill="x")
        ttk.Button(
            runtime_actions, text="关注收件箱", style="SB.Home.Link.TButton",
            command=self.open_proactive_coordination,
        ).pack(side="left")
        self.dashboard_scenario_button = ttk.Button(
            runtime_actions, text="情境建议", style="SB.Home.Link.TButton",
            command=self.open_scenario_center,
        )
        self.dashboard_scenario_button.pack(side="right")

        actions = ttk.Frame(main, padding=card_padding, style="SB.Home.Card.TFrame")
        self.home_actions_card = actions
        actions.grid(row=2, column=0, sticky="nsew", pady=(0, spacing))
        ttk.Label(actions, text="常用操作", style="SB.Home.CardTitle.TLabel").pack(
            anchor="w", pady=(0, 7),
        )
        self.dashboard_actions = ttk.Frame(actions, style="SB.Home.Inner.TFrame")
        self.dashboard_actions.pack(fill="x")
        action_specs = self._dashboard_action_specs()
        descriptions = {
            "启动工作空间": "预览并确认后启动已保存的工作空间。",
            "管理应用权限": "查看已登记应用及其权限。",
            "查看设备监测": "查看本机采样状态与历史趋势。",
            "打开设置": "调整界面偏好，查看功能状态。",
        }
        icons = ("▤", "▦", "▣", "⚙")
        self.dashboard_action_buttons = []
        self.dashboard_action_tiles = []
        self.dashboard_action_descriptions = []
        for index, (label, command) in enumerate(action_specs):
            tile = ttk.Frame(
                self.dashboard_actions, padding=(6, 6),
                style="SB.Home.Action.TFrame",
            )
            self.dashboard_action_tiles.append(tile)
            button = ttk.Button(
                tile, text=f"{icons[index]}  {label}",
                style="SB.Home.Primary.TButton" if index == 0 else "SB.Home.Action.TButton",
                command=command,
            )
            button.pack(fill="x")
            description = ttk.Label(
                tile, text=descriptions[label],
                style="SB.Home.ActionDescription.TLabel",
                wraplength=240, justify="left",
            )
            description.pack(anchor="w", fill="x", pady=(4, 0))
            self._dashboard_wrapped_labels.append(description)
            self.dashboard_action_descriptions.append(description)
            self.dashboard_action_buttons.append(button)
            tile.grid(row=0, column=index % 2, sticky="nsew", padx=(0 if index % 2 == 0 else 7, 0))

        history_frame = ttk.Frame(main, padding=card_padding, style="SB.Home.Card.TFrame")
        self.home_history_card = history_frame
        history_frame.grid(row=2, column=1, sticky="nsew", pady=(0, spacing))
        history_header = ttk.Frame(history_frame, style="SB.Home.Inner.TFrame")
        history_header.pack(fill="x")
        ttk.Label(history_header, text="近期记录", style="SB.Home.CardTitle.TLabel").pack(side="left")
        ttk.Button(
            history_header, text="查看全部", style="SB.Home.Link.TButton",
            command=self.open_health_records,
        ).pack(side="right")
        ttk.Label(
            history_frame, text="本地保存的设备异常记录",
            style="SB.Home.Muted.TLabel",
        ).pack(anchor="w", pady=(2, 7))
        self.history_list = tk.Listbox(
            history_frame, height=4, activestyle="none", relief="flat",
            borderwidth=0, highlightthickness=1,
            **self._history_list_theme_options(),
        )
        self.history_empty_label = ttk.Label(
            history_frame, text="暂无已保存异常记录。",
            style="SB.Home.Muted.TLabel",
        )
        self.history_empty_label.pack(anchor="w", fill="x", pady=(8, 0))

        self._dashboard_cards = (page_heading, device, runtime, actions, history_frame)
        self._dashboard_columns = None
        self._dashboard_action_columns = None
        self._dashboard_metric_columns = None
        self._dashboard_status_columns = None
        self._dashboard_status_signature = None
        main.bind("<Configure>", self._resize_dashboard_labels, add="+")
        self.dashboard_canvas.bind("<Configure>", self._layout_dashboard, add="+")
        self._bind_dashboard_scroll_support(main)
        self.root.after_idle(self._layout_dashboard)
        self.root.after_idle(self._resize_dashboard_labels)
        self.root.bind("<Control-k>", lambda _event: self.open_quick_command_center())
        self.root.bind("<Control-K>", lambda _event: self.open_quick_command_center())
        self.root.bind("<Control-Shift-space>", lambda _event: self.open_quick_control_panel())
        self._draw_home_brand_motif()
        self._draw_home_device_mark()
        self._update_home_status_style()

    def _draw_home_device_mark(self) -> None:
        """Draw a neutral local-device silhouette without implying hardware data."""
        canvas = getattr(self, "home_device_mark", None)
        if canvas is None:
            return
        palette = ui_palette(self.ui_preferences)
        dark = self.ui_preferences.theme == "dark"
        try:
            width = max(64, int(canvas.winfo_width()))
            height = max(48, int(canvas.winfo_height()))
            canvas.configure(background=palette["surface"])
            canvas.delete("all")
            left, right = 10, width - 10
            top, bottom = 6, height - 15
            outline = "#46556B" if dark else "#AAB8D0"
            screen = "#34425A" if dark else "#E6EDFA"
            base = "#71819B" if dark else "#9AA9C0"
            canvas.create_rectangle(
                left, top, right, bottom, fill=screen,
                outline=outline, width=1,
            )
            canvas.create_rectangle(
                left + 4, top + 4, right - 4, bottom - 4,
                fill=palette["surface"], outline="",
            )
            canvas.create_polygon(
                left - 7, bottom + 1, right + 7, bottom + 1,
                right + 12, height - 5, left - 12, height - 5,
                fill=base, outline="",
            )
            canvas.create_line(
                left - 7, height - 4, right + 7, height - 4,
                fill="#5574DB" if not dark else "#A9B8F5", width=2,
            )
        except tk.TclError:
            pass

    def _refresh_home_sample_summary(self) -> None:
        """Present the existing freshness and timestamp without repeating the time."""
        variable = getattr(self, "home_sample_summary_var", None)
        if variable is None:
            return
        try:
            freshness = str(self.freshness_var.get()).strip()
            sample_time = str(self.sample_time_var.get()).strip()
            if sample_time.startswith("最近样本："):
                sample_time = sample_time.removeprefix("最近样本：").strip()
            if sample_time:
                if freshness.startswith("实时采样"):
                    state = "实时"
                elif "非实时" in freshness:
                    state = "非实时"
                else:
                    state = freshness or "状态未知"
                summary = f"{state} · {sample_time}"
            else:
                summary = freshness or "状态未知"
            variable.set(summary)
        except (AttributeError, tk.TclError):
            pass

    def _sync_home_reason_visibility(self) -> None:
        """Hide an empty explanation row; restore it before device details when needed."""
        label = getattr(self, "reason_label", None)
        detail = getattr(self, "home_device_detail_button", None)
        variable = getattr(self, "reason_var", None)
        if label is None or detail is None or variable is None:
            return
        try:
            if str(variable.get()).strip():
                if not label.winfo_manager():
                    label.pack(before=detail, anchor="w", pady=(4, 0))
            elif label.winfo_manager():
                label.pack_forget()
        except tk.TclError:
            pass

    def _draw_home_brand_motif(self) -> None:
        """Draw a small, static brand landscape with native Canvas primitives."""
        palette = ui_palette(self.ui_preferences)
        dark = self.ui_preferences.theme == "dark"
        amber = "#D9A052" if dark else "#E9AD62"
        hill_back = "#303D52" if dark else "#EDF2FB"
        hill_front = "#2A374B" if dark else "#E5EBF6"
        canvases = (
            getattr(self, "home_brand_motif", None),
            getattr(self, "sidebar_brand_motif", None),
        )
        for canvas in canvases:
            if canvas is None:
                continue
            try:
                width = max(1, canvas.winfo_width())
                height = max(1, canvas.winfo_height())
                canvas.configure(background=palette["bg"])
                canvas.delete("all")
                if width < 20 or height < 20:
                    continue
                sun_x, sun_y = width * 0.78, height * 0.36
                radius = min(17, max(9, height * 0.19))
                canvas.create_oval(
                    sun_x - radius, sun_y - radius, sun_x + radius, sun_y + radius,
                    fill=amber, outline="", tags=("home-brand",),
                )
                canvas.create_polygon(
                    0, height * 0.78, width * 0.25, height * 0.64,
                    width * 0.47, height * 0.76, width * 0.73, height * 0.49,
                    width, height * 0.68, width, height, 0, height,
                    fill=hill_back, outline="", smooth=True, splinesteps=12,
                    tags=("home-brand",),
                )
                canvas.create_polygon(
                    0, height * 0.88, width * 0.29, height * 0.71,
                    width * 0.57, height * 0.86, width * 0.8, height * 0.69,
                    width, height * 0.82, width, height, 0, height,
                    fill=hill_front, outline="", smooth=True, splinesteps=12,
                    tags=("home-brand",),
                )
                if canvas is getattr(self, "sidebar_brand_motif", None):
                    x = width * 0.22
                    base = height * 0.82
                    top = height * 0.47
                    canvas.create_polygon(
                        x - 5, base, x + 5, base, x + 3, top,
                        x - 3, top, fill=amber, outline="", tags=("home-brand",),
                    )
                    canvas.create_rectangle(
                        x - 7, top - 4, x + 7, top,
                        fill=amber, outline="", tags=("home-brand",),
                    )
                    canvas.create_polygon(
                        x - 5, top - 4, x, top - 10, x + 5, top - 4,
                        fill=amber, outline="", tags=("home-brand",),
                    )
            except tk.TclError:
                continue


    def _update_dashboard_scrollregion(self, _event=None) -> None:
        try:
            self.dashboard_canvas.configure(scrollregion=self.dashboard_canvas.bbox("all"))
            self._update_dashboard_scrollbar_visibility()
        except tk.TclError:
            pass

    def _resize_dashboard_content(self, event) -> None:
        try:
            self.dashboard_canvas.itemconfigure(self._dashboard_canvas_window, width=max(1, event.width))
            self._layout_dashboard(event)
            self.dashboard_canvas.configure(scrollregion=self.dashboard_canvas.bbox("all"))
        except tk.TclError:
            pass

    def _layout_dashboard(self, event=None) -> None:
        """Reflow the home grid without replacing any focused or stateful controls."""
        canvas = getattr(self, "dashboard_canvas", None)
        if canvas is None:
            return
        try:
            width = int(getattr(event, "width", 0) or canvas.winfo_width())
            width = max(1, width)
            columns = 2 if width >= 580 else 1
            action_columns = 2 if width >= 420 else 1
            metric_columns = 3 if width >= 560 else 2 if width >= 420 else 1
            status_column_limit = 3 if width >= 560 else 2 if width >= 420 else 1
            if columns != self._dashboard_columns:
                for column in range(2):
                    self.dashboard_main.grid_columnconfigure(
                        column, weight=1 if column < columns else 0,
                        uniform="dashboard" if columns == 2 else "",
                    )
                placements = (
                    (0, 0, 0, 2),  # heading
                    (1, 1, 0, 1),  # device
                    (2, 1, 1, 1),  # runtime
                    (3, 2, 0, 1),  # actions
                    (4, 2, 1, 1),  # recent records
                )
                if columns == 1:
                    placements = tuple((index, index, 0, 1) for index in range(5))
                for card_index, row, column, span in placements:
                    card = self._dashboard_cards[card_index]
                    if columns == 2 and card_index in (1, 3):
                        padx = (0, self._home_spacing // 2)
                    elif columns == 2 and card_index in (2, 4):
                        padx = (self._home_spacing // 2, 0)
                    else:
                        padx = 0
                    card.grid_configure(
                        row=row, column=column, columnspan=span,
                        sticky="nsew", padx=padx, pady=(0, self._home_spacing),
                    )
                self._dashboard_columns = columns
            if action_columns != self._dashboard_action_columns:
                for column in range(2):
                    self.dashboard_actions.grid_columnconfigure(
                        column, weight=1 if column < action_columns else 0,
                        uniform="dashboard-actions" if action_columns == 2 else "",
                    )
                for index, tile in enumerate(self.dashboard_action_tiles):
                    column = index % action_columns
                    tile.grid_configure(
                        row=index // action_columns, column=column,
                        sticky="nsew",
                        padx=(0 if column == 0 else 7, 0),
                        pady=(0 if index < action_columns else 7, 0),
                    )
                self._dashboard_action_columns = action_columns
            if metric_columns != self._dashboard_metric_columns:
                for column in range(4):
                    self.dashboard_metric_frame.grid_columnconfigure(
                        column, weight=1 if column < metric_columns else 0,
                        uniform=(
                            "dashboard-metrics"
                            if metric_columns > 1 and column < metric_columns else ""
                        ),
                    )
                for index, tile in enumerate(self.dashboard_metric_tiles):
                    column = index % metric_columns
                    tile.grid_configure(
                        row=index // metric_columns, column=column,
                        sticky="ew",
                        padx=(0 if column == 0 else 6, 0),
                        pady=(0 if index < metric_columns else 6, 0),
                    )
                self._dashboard_metric_columns = metric_columns
            approval_tile = getattr(self, "dashboard_approval_tile", None)
            status_tiles = [
                tile for tile in self.dashboard_runtime_status_tiles
                if self._dashboard_show_approvals or tile is not approval_tile
            ]
            status_columns = min(status_column_limit, max(1, len(status_tiles)))
            status_signature = (status_columns, tuple(id(tile) for tile in status_tiles))
            if status_signature != getattr(self, "_dashboard_status_signature", None):
                for column in range(3):
                    self.dashboard_runtime_status_frame.grid_columnconfigure(
                        column, weight=1 if column < status_columns else 0,
                        uniform=(
                            "dashboard-status"
                            if status_columns > 1 and column < status_columns else ""
                        ),
                    )
                if status_columns == 2 and len(status_tiles) == 3:
                    placements = ((0, 0, 2), (1, 0, 1), (1, 1, 1))
                else:
                    placements = tuple(
                        (index // status_columns, index % status_columns, 1)
                        for index in range(len(status_tiles))
                    )
                visible_tiles = set(status_tiles)
                for tile in self.dashboard_runtime_status_tiles:
                    if tile not in visible_tiles:
                        tile.grid_remove()
                for tile, (row, column, span) in zip(status_tiles, placements):
                    tile.grid_configure(
                        row=row, column=column, columnspan=span, sticky="nsew",
                        padx=(0 if column == 0 else 5, 0),
                        pady=(0 if row == 0 else 5, 0),
                    )
                self._dashboard_status_columns = status_columns
                self._dashboard_status_signature = status_signature
            self._resize_dashboard_labels()
            self.dashboard_main.update_idletasks()
            self.dashboard_canvas.configure(scrollregion=self.dashboard_canvas.bbox("all"))
            self._update_dashboard_scrollbar_visibility()
        except (tk.TclError, AttributeError, TypeError, ValueError):
            pass


    def _update_dashboard_scrollbar_visibility(self) -> None:
        try:
            bounds = self.dashboard_canvas.bbox("all")
            if not bounds or self.dashboard_canvas.winfo_height() <= 1:
                return
            content_height = bounds[3] - bounds[1]
            if content_height > self.dashboard_canvas.winfo_height() + 1:
                if not self.dashboard_scrollbar.winfo_ismapped():
                    self.dashboard_scrollbar.grid()
            elif self.dashboard_scrollbar.winfo_ismapped():
                self.dashboard_scrollbar.grid_remove()
        except tk.TclError:
            pass

    def _bind_dashboard_scroll_support(self, widget) -> None:
        try:
            # Native scrollable controls keep their class bindings; otherwise the
            # dashboard callback would return "break" before they can scroll.
            if not isinstance(widget, tk.Listbox):
                widget.bind("<MouseWheel>", self._scroll_dashboard, add="+")
                widget.bind("<Button-4>", self._scroll_dashboard, add="+")
                widget.bind("<Button-5>", self._scroll_dashboard, add="+")
            widget.bind("<FocusIn>", self._reveal_dashboard_focus, add="+")
            for child in widget.winfo_children():
                self._bind_dashboard_scroll_support(child)
        except tk.TclError:
            pass

    def _scroll_dashboard(self, event):
        try:
            number = getattr(event, "num", None)
            if number == 4:
                amount = -1
            elif number == 5:
                amount = 1
            else:
                delta = int(getattr(event, "delta", 0) or 0)
                amount = -1 if delta > 0 else 1
                if delta and abs(delta) >= 120:
                    amount = -max(1, abs(delta) // 120) if delta > 0 else max(1, abs(delta) // 120)
            self.dashboard_canvas.yview_scroll(amount, "units")
        except (tk.TclError, TypeError, ValueError):
            pass
        return "break"

    def _reveal_dashboard_focus(self, event) -> None:
        try:
            widget = event.widget
            top = self.dashboard_canvas.canvasy(
                widget.winfo_rooty() - self.dashboard_canvas.winfo_rooty(),
            )
            bottom = top + max(1, widget.winfo_height())
            visible_top = self.dashboard_canvas.canvasy(0)
            visible_height = max(1, self.dashboard_canvas.winfo_height())
            visible_bottom = visible_top + visible_height
            content_height = max(1, self.dashboard_main.winfo_height())
            if top < visible_top:
                self.dashboard_canvas.yview_moveto(max(0.0, top / content_height))
            elif bottom > visible_bottom:
                target = max(0.0, (bottom - visible_height) / content_height)
                self.dashboard_canvas.yview_moveto(min(1.0, target))
        except (AttributeError, tk.TclError, TypeError, ValueError):
            pass

    def _resize_dashboard_labels(self, _event=None) -> None:
        main = getattr(self, "dashboard_main", None)
        labels = getattr(self, "_dashboard_wrapped_labels", ())
        if main is None:
            return
        column_count = getattr(self, "_dashboard_columns", 2) or 1
        width = max(180, main.winfo_width() - 36) if column_count == 1 else max(180, (main.winfo_width() - 72) // 2)
        for label in labels:
            try:
                label.configure(wraplength=width)
            except tk.TclError:
                pass
        try:
            device_width = max(180, self.home_device_card.winfo_width() - 2 * 12)
            sample_width = max(72, (device_width - 10) // 2 - 16)
            self.home_sample_value_label.configure(wraplength=sample_width)

            action_width = max(140, self.home_actions_card.winfo_width() - 2 * 12)
            action_columns = max(1, getattr(self, "_dashboard_action_columns", 2) or 1)
            tile_width = max(100, (action_width - 7 * (action_columns - 1)) // action_columns - 12)
            for label in self.dashboard_action_descriptions:
                label.configure(wraplength=tile_width)

            runtime_width = max(180, self.home_runtime_card.winfo_width() - 2 * 12)
            status_columns = max(1, getattr(self, "_dashboard_status_columns", 2) or 1)
            status_width = max(72, (runtime_width - 5 * (status_columns - 1)) // status_columns - 14)
            for label in self.dashboard_runtime_value_labels:
                label.configure(wraplength=status_width)
        except (AttributeError, tk.TclError, TypeError, ValueError):
            pass

    def _track_future(self, future: Future) -> None:
        with self._pending_futures_lock:
            self._pending_futures.add(future)
        future.add_done_callback(self._forget_future)

    def _forget_future(self, future: Future) -> None:
        with self._pending_futures_lock:
            self._pending_futures.discard(future)

    def _submit_workflow(self, run_id: str) -> Future | None:
        if self._closing:
            return None
        with self._workflow_submissions_lock:
            if run_id in self._workflow_submissions:
                return None
            self._workflow_submissions.add(run_id)
        try:
            future = self._tracked_executor.submit(self._workflow_runner.run_to_checkpoint, run_id)
            future.add_done_callback(lambda _finished, workflow_run_id=run_id:
                                     self._forget_workflow_submission(workflow_run_id))
            future.add_done_callback(lambda _finished: self._dispatch_proactive_refresh_from_worker())
            if threading.current_thread() is threading.main_thread():
                self.automation_runtime.refresh()
            return future
        except RuntimeError:
            # The durable queued run is picked up after the next normal start.
            self._forget_workflow_submission(run_id)
            return None

    def _forget_workflow_submission(self, run_id: str) -> None:
        with self._workflow_submissions_lock:
            self._workflow_submissions.discard(run_id)

    def _dispatch_proactive_refresh_from_worker(self) -> None:
        if self._closing:
            return
        if threading.current_thread() is threading.main_thread():
            self._queue_proactive_refresh()
            return
        try:
            self.root.after(0, self._queue_proactive_refresh)
        except tk.TclError:
            pass

    def _on_automation_state_changed(self) -> None:
        """Reuse the existing scheduler callback; never add another watcher."""
        self._dispatch_proactive_refresh_from_worker()

    def _queue_proactive_refresh(self, evaluation=None) -> None:
        if self._closing or not hasattr(self, "proactive_coordination"):
            return
        if evaluation is not None:
            self._latest_scenario_evaluation = evaluation
        current = self._proactive_future
        if current is not None and not current.done():
            self._proactive_pending_refresh = True
            return
        chosen = self._latest_scenario_evaluation
        try:
            self._proactive_future = self._tracked_executor.submit(
                self.proactive_coordination.refresh, chosen,
            )
        except RuntimeError:
            self._proactive_future = None
            return
        self._schedule_scenario_advice_poll()

    def _render_proactive_summary(self, snapshot: CoordinationSnapshot) -> None:
        if not getattr(self, "_dashboard_ready", False):
            return
        if snapshot.paused:
            value = "当前不显示主动提示；可手动打开收件箱查看历史。"
        elif snapshot.do_not_disturb:
            value = "当前不显示主动提示；可手动打开收件箱查看历史。"
        elif snapshot.candidates:
            labels = {"important": "重要", "general": "一般", "reference": "参考"}
            value = "\n".join(
                f"{labels.get(item.priority, '参考')}｜{item.title}"
                for item in snapshot.home_candidates
            )
        elif snapshot.status:
            value = snapshot.status
        else:
            value = "当前没有符合条件的事项；工作流和自动化关注默认关闭。"
        try:
            self.proactive_attention_var.set(value)
        except (AttributeError, tk.TclError):
            pass

    def _open_proactive_snapshot(self) -> None:
        future = self._proactive_future
        if future is None or not future.done():
            return
        self._proactive_future = None
        try:
            snapshot = future.result()
        except Exception:
            snapshot = CoordinationSnapshot(status="本地关注状态无法读取；未执行任何操作。")
        self._proactive_snapshot = snapshot
        self._render_proactive_summary(snapshot)
        if self._proactive_window is not None:
            try:
                self._proactive_window.update_snapshot(snapshot)
            except (AttributeError, tk.TclError):
                self._proactive_window = None
        if self._proactive_pending_refresh and not self._closing:
            self._proactive_pending_refresh = False
            self._queue_proactive_refresh()

    def _submit_proactive_action(self, kind: str, signature: str, value: str | None = None) -> None:
        if self._closing or self._proactive_action_future is not None:
            return
        if kind == "route":
            function, args = self.proactive_coordination.resolve_route, (signature,)
        elif kind == "disposition":
            function, args = self.proactive_coordination.set_disposition, (signature, value or "")
        else:
            return
        try:
            self._proactive_action_future = self._tracked_executor.submit(function, *args)
        except RuntimeError:
            self._proactive_action_future = None
            return
        self._proactive_action_kind = kind
        self._proactive_action_signature = signature
        if self._proactive_window is not None:
            self._proactive_window.set_status("正在重新检查当前状态；此入口不会执行操作。")
        self._schedule_scenario_advice_poll()

    def _open_resolved_proactive_route(self, resolution: RouteResolution) -> None:
        if not resolution.allowed:
            if self._proactive_window is not None:
                self._proactive_window.set_status(resolution.reason)
            return
        if resolution.route == "scenario_center" and resolution.target_id:
            self.open_scenario_center(select_scenario_id=resolution.target_id)
        elif resolution.route == "workflow_center" and resolution.target_id:
            self.open_workflow_center(select_run_id=resolution.target_id)
        elif resolution.route == "automation_center":
            self.open_automation_rules(select_activity_id=resolution.target_id)

    def _poll_proactive_work(self) -> None:
        if not hasattr(self, "_proactive_future"):
            return
        self._open_proactive_snapshot()
        future = self._proactive_action_future
        if future is None or not future.done() or self._closing:
            return
        kind = self._proactive_action_kind
        self._proactive_action_future = None
        self._proactive_action_kind = None
        self._proactive_action_signature = None
        try:
            result = future.result()
        except Exception:
            if self._proactive_window is not None:
                self._proactive_window.set_status("本地状态复核失败；没有打开模块或改变提醒状态。")
            return
        if kind == "route" and isinstance(result, RouteResolution):
            self._open_resolved_proactive_route(result)
        elif kind == "disposition":
            self._queue_proactive_refresh()

    def open_workflow_center(
        self, *, select_workflow_id: str | None = None,
        start_selected_workflow: bool = False,
        expected_workflow_version: int | None = None,
        select_run_id: str | None = None,
    ) -> str | None:
        def select_and_maybe_start(window) -> None:
            selected = True
            if select_workflow_id is not None:
                selected = window.select_workflow_id(select_workflow_id)
            if select_run_id is not None:
                window.select_run_id(select_run_id)
            if not start_selected_workflow or not selected:
                return None
            if expected_workflow_version is not None:
                current = self.workflow_service.get_workflow(select_workflow_id)
                if (current is None
                        or int(current["version"]) != expected_workflow_version):
                    messagebox.showwarning(
                        "工作流已变化",
                        "工作流定义已在命令检索后变更。没有创建运行任务；请重新查看计划。",
                        parent=self.root,
                    )
                    return None
                return window.start(expected_version=expected_workflow_version)
            else:
                return window.start()

        if self._workflow_window is not None:
            try:
                if self._workflow_window.window.winfo_exists():
                    self._workflow_window.window.lift()
                    return select_and_maybe_start(self._workflow_window)
            except tk.TclError:
                pass
        from .workflow_gui import WorkflowCenterWindow
        self._workflow_window = WorkflowCenterWindow(
            self.root, self.workflow_service, self._submit_workflow,
        )
        return select_and_maybe_start(self._workflow_window)

    def open_coordination_center(self) -> None:
        if self._coordination_window is not None:
            try:
                if self._coordination_window.window.winfo_exists():
                    self._coordination_window.window.lift()
                    self._coordination_window.refresh()
                    return
            except tk.TclError:
                self._coordination_window = None
        from .coordination_gui import CoordinationWindow
        self._coordination_window = CoordinationWindow(
            self.root, self.store, self.coordination, self._tracked_executor,
        )

    def open_window_center(self) -> None:
        if self._window_center is not None:
            try:
                if self._window_center.window.winfo_exists():
                    self._window_center.window.lift()
                    return
            except tk.TclError:
                pass
        from .window_service import WindowSwitchService
        from .window_gui import WindowCenterWindow
        if self.window_switch_service is None:
            self.window_switch_service = WindowSwitchService(self.task_service)
        self._window_center = WindowCenterWindow(
            self.root, self.window_switch_service, self.task_service,
            self._tracked_executor,
        )

    def open_diagnostic_center(self) -> None:
        if self._diagnostics_window is not None:
            try:
                if self._diagnostics_window.window.winfo_exists():
                    self._diagnostics_window.window.lift()
                    return
            except tk.TclError:
                self._diagnostics_window = None
        from .diagnostics_gui import DiagnosticCenterWindow
        self._diagnostics_window = DiagnosticCenterWindow(
            self.root,
            self._get_diagnostics_service(),
            self._tracked_executor,
        )

    def open_personal_knowledge_center(self) -> None:
        if self._personal_knowledge_window is not None:
            try:
                if self._personal_knowledge_window.window.winfo_exists():
                    self._personal_knowledge_window.window.lift()
                    return
            except tk.TclError:
                self._personal_knowledge_window = None
        from .personal_knowledge import PersonalKnowledgeService
        from .personal_knowledge_gui import PersonalKnowledgeWindow
        service = PersonalKnowledgeService(self.store.database_path, self.data_dir)
        self._personal_knowledge_window = PersonalKnowledgeWindow(
            self.root, service, self.task_service, self.store, self._tracked_executor,
            on_close=self._release_personal_knowledge_center,
        )

    def _release_personal_knowledge_center(self) -> None:
        self._personal_knowledge_window = None

    def open_personal_skill_center(self) -> None:
        if self._personal_skill_window is not None:
            try:
                if self._personal_skill_window.window.winfo_exists():
                    self._personal_skill_window.window.lift()
                    self._personal_skill_window.refresh()
                    return
            except tk.TclError:
                self._personal_skill_window = None
        from .personal_skill_templates import PersonalSkillTemplateService
        from .personal_skill_templates_gui import PersonalSkillCenterWindow
        service = PersonalSkillTemplateService(
            self.store, self.task_service, self.data_dir, self.workflow_service,
        )
        self._personal_skill_window = PersonalSkillCenterWindow(
            self.root, service,
            on_workspace_created=lambda workspace_id, version: self.open_automation_center(
                workspace_id=workspace_id, expected_workspace_version=version,
            ),
            on_workflow_created=lambda workflow_id: self.open_workflow_center(
                select_workflow_id=workflow_id,
            ),
            on_close=self._release_personal_skill_center,
        )

    def _release_personal_skill_center(self) -> None:
        self._personal_skill_window = None

    def open_settings_center(self) -> None:
        existing = getattr(self, "_settings_window", None)
        if raise_if_open(existing):
            try:
                existing.refresh_state()
            except Exception:
                pass
            return
        from .settings_gui import SettingsCenterWindow
        self._settings_window = SettingsCenterWindow(
            self.root, self._open_settings_route, self._settings_status_projection,
            on_close=self._release_settings_center,
            controls_provider=self._settings_control_values,
            on_control_change=self._save_scenario_control,
            preferences_provider=self._settings_preferences_provider,
            on_preferences_change=self._save_ui_preferences,
        )

    def _release_settings_center(self) -> None:
        self._settings_window = None

    def _load_ui_preferences_from_disk(self) -> tuple[UIPreferences, str | None]:
        preferences, notice = load_preferences(self.ui_preferences_path)
        changed = preferences != self.ui_preferences
        self.ui_preferences = preferences
        self._ui_preferences_notice = notice
        if changed and getattr(self, "_dashboard_ready", False):
            self._apply_ui_preferences()
        note_var = getattr(self, "preferences_note_var", None)
        if note_var is not None:
            try:
                note_var.set(notice or "")
            except tk.TclError:
                pass
        return preferences, notice

    def _settings_preferences_provider(self) -> tuple[UIPreferences, str | None]:
        return self._load_ui_preferences_from_disk()

    def _save_ui_preferences(self, preferences: UIPreferences) -> bool:
        try:
            save_preferences(self.ui_preferences_path, preferences)
        except (OSError, ValueError, TypeError):
            return False
        self.ui_preferences = preferences
        self._ui_preferences_notice = None
        if getattr(self, "_dashboard_ready", False):
            self._apply_ui_preferences()
        return True

    def _apply_ui_preferences(self) -> None:
        apply_preferences(ttk.Style(self.root), self.root, self.ui_preferences)
        self._configure_dashboard_styles(ttk.Style(self.root))
        try:
            palette = ui_palette(self.ui_preferences)
            self.dashboard_canvas.configure(background=palette["bg"])
            self.history_list.configure(**self._history_list_theme_options())
            file_workspace = getattr(self, "_file_workspace", None)
            refresh_file_theme = getattr(file_workspace, "apply_theme_background", None)
            if callable(refresh_file_theme):
                refresh_file_theme(palette["bg"])
        except (AttributeError, tk.TclError):
            pass
        self._brand_logo = apply_brand(self.root, theme=self.ui_preferences.theme)
        self.header_logo_image = load_brand_image(
            self.root, theme=self.ui_preferences.theme, role="A3",
        )
        try:
            self.preferences_note_var.set("")
            if self.header_logo_label is not None and self.header_logo_image is not None:
                self.header_logo_label.configure(image=self.header_logo_image)
        except (tk.TclError, AttributeError):
            pass
        try:
            self._draw_home_brand_motif()
            self._draw_home_device_mark()
        except (AttributeError, tk.TclError):
            pass
        if self._quick_control_panel is not None:
            try:
                self._quick_control_panel.refresh()
            except Exception:
                pass
        # SettingsCenterWindow applies the same preference event after this
        # callback returns. Rebuilding it here destroys the active combobox.

    def _settings_control_values(self) -> dict[str, bool | None]:
        settings = self._ui_status_snapshot.get("advice_settings") if isinstance(self._ui_status_snapshot, dict) else None
        if not isinstance(settings, dict):
            return {"paused": None, "do_not_disturb": None}
        return {
            "paused": settings.get("paused") if type(settings.get("paused")) is bool else None,
            "do_not_disturb": settings.get("do_not_disturb") if type(settings.get("do_not_disturb")) is bool else None,
        }

    def _save_scenario_control(self, control_id: str, value: bool) -> bool:
        if type(value) is not bool or control_id not in {"pause", "dnd"}:
            return False
        try:
            advice = self._get_scenario_advice_service()
            if control_id == "pause":
                advice.set_global(paused=value)
                key = "paused"
            else:
                advice.set_global(do_not_disturb=value)
                key = "do_not_disturb"
            snapshot = self.store.read_only_ui_status()
            settings = snapshot.get("advice_settings")
            if not isinstance(settings, dict) or settings.get(key) is not value:
                self._ui_status_snapshot = snapshot
                self._refresh_control_status()
                return False
            self._ui_status_snapshot = snapshot
        except Exception:
            try:
                self._ui_status_snapshot = self.store.read_only_ui_status()
            except Exception:
                self._ui_status_snapshot = {}
            self._refresh_control_status()
            return False
        label = "已暂停主动建议" if control_id == "pause" and value else (
            "已恢复主动建议" if control_id == "pause" else "勿扰已开启" if value else "勿扰已关闭"
        )
        self._on_scenario_advice_controls_changed(label)
        if self._scenario_window is not None:
            try:
                self._scenario_window.refresh()
            except Exception:
                pass
        return True

    def _refresh_settings_window(self) -> None:
        window = self._settings_window
        if window is not None:
            try:
                window.refresh_state()
            except Exception:
                pass

    def open_quick_control_panel(self) -> None:
        if self._quick_control_panel is not None:
            try:
                if self._quick_control_panel.window.winfo_exists():
                    self._quick_control_panel.refresh()
                    self._quick_control_panel.window.deiconify()
                    self._quick_control_panel.window.lift()
                    self._quick_control_panel.window.focus_set()
                    return
            except tk.TclError:
                self._quick_control_panel = None
        from .quick_control_gui import QuickControlPanel
        routes = {
            "diagnostics": self.open_insight_center,
            "files": self.open_file_workspace,
            "apps": lambda: self.open_skills_center(tab="apps"),
            "workspace": lambda: self.open_automation_center(tab="workspace"),
            "windows": self.open_window_center,
            "automation": self.open_automation_rules,
        }
        self._load_ui_preferences_from_disk()
        self._quick_control_panel = QuickControlPanel(
            self.root,
            status_provider=self._refresh_control_status,
            settings_provider=self._settings_control_values,
            preferences_provider=lambda: self._load_ui_preferences_from_disk()[0],
            on_toggle=self._save_scenario_control,
            routes=routes,
            on_close=self._release_quick_control_panel,
        )

    def _release_quick_control_panel(self) -> None:
        self._quick_control_panel = None

    def _open_settings_route(self, route_id: str) -> None:
        routes = {
            "scenarios": self.open_scenario_center,
            "coordination": self.open_coordination_center,
            "workflow": self.open_workflow_center,
            "personal_knowledge": self.open_personal_knowledge_center,
            "files": self.open_file_workspace,
            "clipboard": lambda: self.open_automation_center(tab="clipboard"),
            "skills": lambda: self.open_skills_center(tab="apps"),
            "workspaces": lambda: self.open_automation_center(tab="workspace"),
            "window_center": self.open_window_center,
            "personal_skills": self.open_personal_skill_center,
            "automation_rules": self.open_automation_rules,
            "insights": self.open_insight_center,
            "quick_commands": self.open_quick_command_center,
            "diagnostics": self.open_diagnostic_center,
        }
        route = routes.get(route_id)
        if route is None:
            messagebox.showwarning("设置与功能状态", "该功能尚未接入；没有修改任何设置。", parent=self.root)
            return
        route()

    def _settings_status_projection(self) -> dict[str, str]:
        status = self._refresh_control_status()
        preferences = getattr(self, "ui_preferences", DEFAULT_PREFERENCES)
        schema_version = getattr(self, "_ui_status_snapshot", {}).get("schema_version")
        schema_label = (
            "已读取本地数据结构信息；没有修改任何数据。"
            if type(schema_version) is int else "暂时无法检查本地数据结构；没有修改任何数据。"
        )
        result = {
            "proactive.status": status.proactive,
            "proactive.pause": "暂停状态保存在本机；修改后会确认是否保存成功。",
            "notifications.dnd": status.do_not_disturb,
            "approvals.count": status.approvals,
            "device.sample": (
                f"{status.sample_freshness}；CPU {status.cpu}；频率 {status.frequency}；"
                f"内存 {status.memory}；供电 {status.power}。"
            ),
            "advanced.schema": schema_label,
            "appearance.theme": (
                f"当前界面使用{'深色' if preferences.theme == 'dark' else '浅色'}主题；"
                "主题仅影响掌灯界面。"
            ),
            "appearance.density": f"当前为{'紧凑' if preferences.density == 'compact' else '标准'}控件间距。",
            "appearance.shortcuts": "可调整常用入口的顺序和显示状态；Ctrl+K 命令中心保持不变。",
        }
        route_labels = {
            "proactive.manage": "可查看、暂停或调整已有情境建议；打开面板会显示当前状态。",
            "approvals.queue": "可查看待处理事项；实际操作前会再次确认权限。",
            "approvals.workflows": "可查看工作流；确认操作时会核对当前方案。",
            "privacy.personal": "私人资料仅保存在本机；此页面不会读取正文。",
            "privacy.files": "仅能操作你已经授权的文件夹。",
            "privacy.clipboard": "剪贴板内容会先展示预览，由你确认后才写入。",
            "skills.center": "可查看内置功能状态、应用登记和任务记录；启动应用前仍需单独确认。",
            "skills.workflows": "可以使用已保存的工作流；执行前须确认当前方案。",
            "skills.templates": "可以查看个人模板；此处不会运行任何操作。",
            "skills.rules": "可以管理自动化规则；打开此页不会触发任务。",
            "notifications.manage": "可以管理情境提醒；不会因此开启新的常驻提醒。",
            "device.health": "可以查看设备状况及历史变化。",
            "advanced.diagnostics": "可以检查本机状态；导出文件前会先征求确认。",
        }
        skill_for_entry = {
            "privacy.files": ("file.search", "file.rename"),
            "privacy.clipboard": ("clipboard.transform_text",),
            "skills.center": ("app.launch",),
            "skills.workspaces": ("workspace.launch",),
            "skills.windows": ("desktop.window.switch",),
            "skills.rules": ("automation.rules",),
            "skills.workflows": ("workflow.engine",),
        }
        registered_skills = getattr(self, "_ui_status_snapshot", {}).get("skills")
        for entry_id, skill_ids in skill_for_entry.items():
            if not isinstance(registered_skills, dict):
                route_labels[entry_id] = "暂时无法确认该功能是否开启；操作前仍会检查权限和目标。"
                continue
            missing = [skill_id for skill_id in skill_ids if skill_id not in registered_skills]
            disabled = [skill_id for skill_id in skill_ids if registered_skills.get(skill_id) is False]
            unknown = [skill_id for skill_id in skill_ids if registered_skills.get(skill_id) is None]
            if missing or unknown:
                route_labels[entry_id] = "暂时无法确认该功能是否准备就绪；没有执行任何操作。"
            elif disabled:
                route_labels[entry_id] = "该功能当前已关闭，暂时不能使用。"
            else:
                # Preserve action-specific plain-language guidance for enabled features.
                detail = route_labels.get(entry_id, "")
                route_labels[entry_id] = (
                    f"{detail} 该功能已开启；使用前仍需核对目标和权限，并由你确认。"
                )
        platform_label = "当前平台：Windows" if platform.system() == "Windows" else "当前系统不支持运行掌灯"
        for entry_id in ("privacy.files", "privacy.clipboard", "skills.center", "skills.workspaces", "skills.windows"):
            route_labels[entry_id] = f"{route_labels.get(entry_id, '状态未知')} {platform_label}。"
        result.update(route_labels)
        return result

    def open_insight_center(self) -> None:
        if self._insight_window is not None:
            try:
                if self._insight_window.window.winfo_exists():
                    self._insight_window.window.lift()
                    self._insight_window.refresh_brief()
                    return
            except tk.TclError:
                self._insight_window = None
        from .insights import LocalInsightService
        from .insights_gui import LocalInsightWindow
        service = LocalInsightService(self.store.database_path, self.config)
        self._insight_window = LocalInsightWindow(
            self.root, service, self._tracked_executor,
            self.open_trends, self.open_health_records,
            self.open_coordination_center, self.open_workflow_center,
            on_close=self._release_insight_center,
        )

    def _release_insight_center(self) -> None:
        self._insight_window = None

    def open_scenario_center(self, *, select_scenario_id: str | None = None) -> None:
        if self._scenario_window is not None:
            try:
                if self._scenario_window.window.winfo_exists():
                    self._request_scenario_advice("app_return")
                    self._scenario_window.refresh()
                    if select_scenario_id is not None:
                        self._scenario_window.select_card(select_scenario_id)
                    self._scenario_window.window.lift()
                    return
            except tk.TclError:
                self._scenario_window = None
        from .scenarios import ScenarioService
        from .scenario_advice import ScenarioAdviceService
        from .scenarios_gui import ScenarioCenterWindow
        if self._scenario_service is None:
            self._scenario_service = ScenarioService(
                self.store, self.data_dir, self.config.sample_interval_seconds,
            )
        if self._scenario_advice_service is None:
            self._scenario_advice_service = ScenarioAdviceService(self._scenario_service)
        self._scenario_window = ScenarioCenterWindow(
            self.root, self._scenario_service, self._tracked_executor,
            self._open_scenario_target, on_close=self._release_scenario_center,
            on_prepare_target=self._prepare_scenario_target,
            advice_service=self._scenario_advice_service,
            on_evaluation=self._queue_scenario_advice_presentation,
            on_advice_controls_changed=self._on_scenario_advice_controls_changed,
        )
        try:
            self._scenario_window.window.bind("<FocusIn>", self._on_scenario_window_focus, add="+")
        except (AttributeError, tk.TclError):
            pass
        if select_scenario_id is not None:
            self._scenario_window.select_card(select_scenario_id)

    def open_proactive_coordination(self) -> None:
        if self._proactive_window is not None:
            try:
                if self._proactive_window.window.winfo_exists():
                    self._proactive_window.window.lift()
                    self._queue_proactive_refresh()
                    return
            except tk.TclError:
                self._proactive_window = None
        from .proactive_coordination_gui import ProactiveCoordinationWindow

        self._proactive_window = ProactiveCoordinationWindow(
            self.root, self._proactive_snapshot,
            on_refresh=self._queue_proactive_refresh,
            on_route=lambda signature: self._submit_proactive_action("route", signature),
            on_disposition=lambda signature, disposition: self._submit_proactive_action(
                "disposition", signature, disposition,
            ),
            on_subscription=self._set_proactive_subscription,
            on_close=self._release_proactive_window,
        )
        self._queue_proactive_refresh()

    def _release_proactive_window(self) -> None:
        self._proactive_window = None

    def _set_proactive_subscription(self, source: str, enabled: bool):
        try:
            preferences = self.proactive_coordination.set_subscription(source, enabled)
        except (CoordinationConfigError, OSError, ValueError):
            preferences, _error = self.proactive_coordination.preferences.load()
            self._queue_proactive_refresh()
            return False, "关注设置未能安全保存；保留当前设置。", preferences
        self._queue_proactive_refresh()
        return True, "关注设置已保存；不会自动批准或执行任务。", preferences

    def _on_scenario_window_focus(self, event=None) -> None:
        window = self._scenario_window
        if self._closing or window is None:
            return
        try:
            if event is not None and event.widget.winfo_toplevel() != window.window:
                return
            self._load_ui_preferences_from_disk()
            self._refresh_control_status()
            window.refresh()
        except (tk.TclError, sqlite3.Error):
            pass

    def _release_scenario_center(self) -> None:
        self._scenario_window = None
        self._scenario_service = None
        self._scenario_advice_service = None

    def _get_scenario_advice_service(self):
        if self._scenario_advice_service is None:
            from .scenarios import ScenarioService
            from .scenario_advice import ScenarioAdviceService
            self._scenario_service = ScenarioService(
                self.store, self.data_dir, self.config.sample_interval_seconds,
            )
            self._scenario_advice_service = ScenarioAdviceService(self._scenario_service)
        return self._scenario_advice_service

    def _request_scenario_advice(self, trigger: str, *, force: bool = False) -> None:
        if self._closing:
            return
        try:
            advice = self._get_scenario_advice_service()
        except Exception:
            self.scenario_advice_var.set("情境建议状态未知；可手动打开面板检查")
            return

        if (self._scenario_advice_future is not None
                or self._scenario_advice_validation_future is not None):
            self._scenario_advice_pending_trigger = trigger
            if ((self._scenario_advice_future is not None and self._scenario_advice_future.done())
                    or (self._scenario_advice_validation_future is not None
                        and self._scenario_advice_validation_future.done())):
                self._poll_scenario_advice()
            return
        now = time.monotonic()
        remaining = 5.0 - (now - self._scenario_advice_last_request)
        if not force and remaining > 0:
            self._scenario_advice_pending_trigger = trigger
            if self._scenario_advice_debounce_id is None:
                try:
                    self._scenario_advice_debounce_id = self.root.after(
                        max(100, int(remaining * 1000)), self._dispatch_pending_scenario_advice,
                    )
                except tk.TclError:
                    self._scenario_advice_debounce_id = None
            return
        if self._scenario_advice_debounce_id is not None:
            try:
                self.root.after_cancel(self._scenario_advice_debounce_id)
            except tk.TclError:
                pass
            self._scenario_advice_debounce_id = None
        self._scenario_advice_pending_trigger = None
        self._scenario_advice_last_request = now
        self._scenario_advice_event = threading.Event()
        try:
            self._scenario_advice_future = self._tracked_executor.submit(
                advice.evaluate, trigger, self._scenario_advice_event,
            )
            self._scenario_advice_future_ui_generation = self._scenario_advice_ui_generation
        except RuntimeError:
            self._scenario_advice_future = None
            return
        self._schedule_scenario_advice_poll()

    def _queue_scenario_advice_presentation(self, evaluation) -> None:
        """Recheck persisted reminder controls off the Tk thread before rendering."""
        if self._closing or not evaluation.controls_are_current():
            return
        generation = self._scenario_advice_ui_generation
        pending = (evaluation, generation)
        current = self._scenario_advice_validation_future
        if current is not None and not current.done():
            # Keep only the newest completed snapshot; never build an unbounded queue.
            self._scenario_advice_validation_pending = pending
            return
        if current is not None and current.done():
            self._poll_scenario_advice()
            if self._scenario_advice_validation_future is not None:
                self._scenario_advice_validation_pending = pending
                return
        try:
            from .scenario_advice import ScenarioAdviceService

            advice = ScenarioAdviceService(evaluation._revision_owner)
            self._scenario_advice_validation_future = self._tracked_executor.submit(
                advice.revalidate_presentation, evaluation,
            )
            self._scenario_advice_validation_ui_generation = generation
        except RuntimeError:
            if generation == self._scenario_advice_ui_generation:
                self.scenario_advice_var.set("情境建议状态未知；未显示旧提示，请稍后刷新")
            self._scenario_advice_validation_future = None
            return
        self._schedule_scenario_advice_poll()

    def _on_scenario_advice_controls_changed(self, message: str) -> None:
        """Remove stale markers immediately when the user changes reminder controls."""
        if self._closing:
            return
        self._scenario_advice_ui_generation += 1
        self._scenario_advice_pending_trigger = None
        self._scenario_advice_validation_pending = None
        if self._scenario_advice_event is not None:
            self._scenario_advice_event.set()
        if self._scenario_advice_future is not None:
            self._scenario_advice_future.cancel()
        if self._scenario_advice_validation_future is not None:
            self._scenario_advice_validation_future.cancel()
        if self._scenario_advice_debounce_id is not None:
            try:
                self.root.after_cancel(self._scenario_advice_debounce_id)
            except tk.TclError:
                pass
            self._scenario_advice_debounce_id = None
        self.scenario_advice_var.set(message)
        if getattr(self, "_dashboard_ready", False):
            try:
                self._refresh_control_status()
                self.root.after_idle(self._refresh_control_views)
            except (tk.TclError, sqlite3.Error):
                pass

    def _refresh_control_views(self) -> None:
        if self._closing:
            return
        if self._quick_control_panel is not None:
            try:
                self._quick_control_panel.refresh()
            except Exception:
                pass
        self._refresh_settings_window()

    def _on_scenario_target_state_changed(self) -> None:
        """Invalidate visible / pending advice after a committed local target change."""
        if self._closing:
            return
        message = "目标或授权状态已变化；旧情境提示已撤下，请刷新后重评。"

        def invalidate_on_ui_thread() -> None:
            if not self._closing:
                self._on_scenario_advice_controls_changed(message)

        if threading.current_thread() is threading.main_thread():
            invalidate_on_ui_thread()
            return
        try:
            # Store observers can be called by a worker. Keep every Tk mutation
            # on the UI thread and recheck the closing state when dispatched.
            self.root.after(0, invalidate_on_ui_thread)
        except tk.TclError:
            # The store revision still invalidates Future snapshots; the window
            # is already unavailable if Tk has stopped accepting callbacks.
            return

    def _dispatch_pending_scenario_advice(self) -> None:
        self._scenario_advice_debounce_id = None
        trigger, self._scenario_advice_pending_trigger = self._scenario_advice_pending_trigger, None
        if trigger is not None:
            self._request_scenario_advice(trigger, force=True)

    def _initial_scenario_advice(self) -> None:
        self._scenario_advice_debounce_id = None
        self._request_scenario_advice("app_open", force=True)

    def _schedule_scenario_advice_poll(self) -> None:
        if self._closing or self._scenario_advice_poll_id is not None:
            return
        try:
            self._scenario_advice_poll_id = self.root.after(100, self._poll_scenario_advice)
        except tk.TclError:
            self._scenario_advice_poll_id = None

    def _poll_scenario_advice(self) -> None:
        self._scenario_advice_poll_id = None
        if self._closing:
            return
        self._poll_proactive_work()
        future = self._scenario_advice_future
        if future is not None and future.done():
            self._scenario_advice_future = None
            generation = self._scenario_advice_future_ui_generation
            if generation == self._scenario_advice_ui_generation:
                try:
                    evaluation = future.result()
                except Exception:
                    self.scenario_advice_var.set("情境建议状态未知；未执行操作，可稍后刷新")
                else:
                    self._queue_scenario_advice_presentation(evaluation)

        validation = self._scenario_advice_validation_future
        if validation is not None and validation.done():
            self._scenario_advice_validation_future = None
            generation = self._scenario_advice_validation_ui_generation
            if generation == self._scenario_advice_ui_generation:
                try:
                    evaluation = validation.result()
                except Exception:
                    self.scenario_advice_var.set("情境建议状态未知；旧提示未显示，请稍后刷新")
                else:
                    self._render_scenario_advice_evaluation(
                        evaluation, expected_ui_generation=generation,
                    )
            pending_validation, self._scenario_advice_validation_pending = (
                self._scenario_advice_validation_pending, None,
            )
            if pending_validation is not None:
                evaluation, pending_generation = pending_validation
                if pending_generation == self._scenario_advice_ui_generation:
                    self._queue_scenario_advice_presentation(evaluation)

        if (self._scenario_advice_future is None
                and self._scenario_advice_validation_future is None):
            pending, self._scenario_advice_pending_trigger = self._scenario_advice_pending_trigger, None
            if pending is not None:
                self._request_scenario_advice(pending)

        if (self._scenario_advice_future is not None
                or self._scenario_advice_validation_future is not None
                or self._scenario_advice_validation_pending is not None
                or getattr(self, "_proactive_future", None) is not None
                or getattr(self, "_proactive_action_future", None) is not None):
            self._schedule_scenario_advice_poll()

    def _render_scenario_advice_evaluation(
        self, evaluation, *, expected_ui_generation: int | None = None,
    ) -> None:
        if self._closing:
            return
        if (expected_ui_generation is not None
                and expected_ui_generation != self._scenario_advice_ui_generation):
            return
        if not evaluation.presentation_revalidated or not evaluation.controls_are_current():
            if expected_ui_generation is None:
                try:
                    self.scenario_advice_var.set("情境状态或目标已变化；旧提示未显示，请刷新后重评")
                except (AttributeError, tk.TclError):
                    pass
            return
        if evaluation.paused:
            value = "情境建议已暂停"
        elif evaluation.do_not_disturb:
            value = "勿扰已开启；打开情境面板可手动查看"
        elif evaluation.evidence_expired:
            value = "情境建议证据已过期；等待下一次合格事件重新检查"
        else:
            enabled = evaluation.active_card_count > 0
            # The home view contains only a bounded summary. Recompute the
            # freshness of currently opted-in cards on each render; stale
            # worker results are never shown as current. No names or targets
            # leave the detailed scenario panel.
            recommendations = getattr(evaluation, "recommendations", None)
            if recommendations is None:  # compatibility with older UI test doubles
                if evaluation.newly_presented_ids:
                    value = f"有 {len(evaluation.newly_presented_ids)} 条新情境建议（只读）"
                else:
                    value = "主动建议已开启；当前无新的状态变化" if enabled else "主动情境建议默认关闭"
            else:
                from .scenario_explanation import assess_evidence_timing

                by_id = {item.scenario_id: item for item in recommendations}
                ttl = max(15, int(getattr(getattr(self, "config", None), "sample_interval_seconds", 10)) * 3)
                current_ids = (
                    evaluation.newly_presented_ids
                    if evaluation.newly_presented_ids
                    else tuple(
                        item.scenario_id for item in recommendations
                        if item.enabled and item.proactive_enabled
                    )
                )
                current = [by_id.get(scenario_id) for scenario_id in current_ids]
                timings = [assess_evidence_timing(item, ttl) for item in current if item is not None]
                if current_ids and len(timings) != len(current_ids):
                    value = "情境检查结果不完整；打开查看依据并手动刷新"
                elif any(item.status == "expired" for item in timings):
                    value = "上次只读检查的证据已过期；打开查看依据并刷新"
                elif any(item.status != "fresh" for item in timings):
                    value = "情境状态未知；打开查看依据并手动刷新"
                elif evaluation.newly_presented_ids:
                    value = f"有 {len(timings)} 条新情境建议（只读）"
                else:
                    value = "主动建议已开启；当前无新的状态变化" if enabled else "主动情境建议默认关闭"
        try:
            self.scenario_advice_var.set(value)
        except (AttributeError, tk.TclError):
            pass
        queue_refresh = getattr(self, "_queue_proactive_refresh", None)
        if callable(queue_refresh):
            queue_refresh(evaluation)

    def _on_scenario_focus_in(self, _event: object = None) -> None:
        if self._scenario_focus_active or self._closing:
            return
        self._scenario_focus_active = True
        if getattr(self, "_dashboard_ready", False):
            self._load_ui_preferences_from_disk()
            self._refresh_control_status()
        if self._scenario_advice_debounce_id is None:
            try:
                self._scenario_advice_debounce_id = self.root.after(
                    900, self._scenario_focus_return,
                )
            except tk.TclError:
                self._scenario_advice_debounce_id = None

    def _scenario_focus_return(self) -> None:
        self._scenario_advice_debounce_id = None
        self._request_scenario_advice("app_return")

    def _on_scenario_focus_out(self, _event: object = None) -> None:
        if self._closing:
            return
        try:
            self.root.after_idle(self._confirm_scenario_focus_out)
        except tk.TclError:
            self._scenario_focus_active = False

    def _confirm_scenario_focus_out(self) -> None:
        if self._closing:
            self._scenario_focus_active = False
            return
        try:
            focused = self.root.focus_displayof()
            if focused is None or focused.winfo_toplevel() != self.root:
                self._scenario_focus_active = False
        except tk.TclError:
            self._scenario_focus_active = False

    def _get_diagnostics_service(self):
        if self._diagnostics_service is None:
            from .diagnostics import DiagnosticsService
            self._diagnostics_service = DiagnosticsService(self.store, self.data_dir)
        return self._diagnostics_service

    def open_feature_navigation(self) -> None:
        if raise_if_open(self._navigation_window):
            return
        from .navigation_gui import FeatureNavigationCenter
        self._navigation_window = FeatureNavigationCenter(
            self.root,
            self._get_diagnostics_service(),
            self._tracked_executor,
            self._open_navigation_feature,
            on_close=self._release_feature_navigation,
        )

    def _release_feature_navigation(self) -> None:
        self._navigation_window = None

    def _open_navigation_feature(self, feature_id: str) -> tk.Misc | None:
        routes = {
            "device.home": self._show_monitor_home,
            "device.profile": self.open_device_profile,
            "device.trends": self.open_trends,
            "device.health": self.open_health_records,
            "device.report": self.generate_report,
            "files.center": self.open_file_workspace,
            "apps.center": lambda: self.open_skills_center(tab="apps"),
            "workspaces.center": lambda: self.open_automation_center(tab="workspace"),
            "windows.center": self.open_window_center,
            "skills.center": lambda: self.open_skills_center(tab="tasks"),
            "rules.center": self.open_automation_rules,
            "workflows.center": self.open_workflow_center,
            "coordination.center": self.open_coordination_center,
            "scenario.center": self.open_scenario_center,
            "commands.center": self.open_quick_command_center,
            "clipboard.center": lambda: self.open_automation_center(tab="clipboard"),
            "personal.center": self.open_personal_knowledge_center,
            "personal.skills": self.open_personal_skill_center,
            "diagnostics.center": self.open_diagnostic_center,
        }
        route = routes.get(feature_id)
        if route is None:
            messagebox.showwarning("功能导航", "该功能入口已失效；没有执行任何操作。", parent=self.root)
            return None
        route()

        # Return the existing review window so the navigator can restore focus
        # when that window closes. Report generation and the home route have no
        # child review window and keep their existing behavior.
        target_windows = {
            "device.profile": lambda: getattr(self, "_simple_windows", {}).get("device_profile"),
            "device.trends": lambda: getattr(self, "_simple_windows", {}).get("device_trends"),
            "device.health": lambda: getattr(self, "_simple_windows", {}).get("health_records"),
            "files.center": lambda: getattr(self, "_file_workspace", None),
            "apps.center": lambda: getattr(self, "_skills_window", None),
            "workspaces.center": lambda: getattr(self, "_automation_window", None),
            "windows.center": lambda: getattr(self, "_window_center", None),
            "skills.center": lambda: getattr(self, "_skills_window", None),
            "rules.center": lambda: getattr(self, "_automation_rules_window", None),
            "workflows.center": lambda: getattr(self, "_workflow_window", None),
            "coordination.center": lambda: getattr(self, "_coordination_window", None),
            "scenario.center": lambda: getattr(self, "_scenario_window", None),
            "commands.center": lambda: getattr(self, "_quick_command_window", None),
            "clipboard.center": lambda: getattr(self, "_automation_window", None),
            "personal.center": lambda: getattr(self, "_personal_knowledge_window", None),
            "personal.skills": lambda: getattr(self, "_personal_skill_window", None),
            "diagnostics.center": lambda: getattr(self, "_diagnostics_window", None),
        }
        get_target = target_windows.get(feature_id)
        candidate = get_target() if get_target is not None else None
        target = getattr(candidate, "window", candidate)
        try:
            return target if target is not None and target.winfo_exists() else None
        except (AttributeError, tk.TclError):
            return None

    def _open_scenario_target(self, target_type: str, target_id: str) -> None:
        """Route a revalidated scenario reference to an existing review UI only."""
        if target_type == "feature":
            self._open_navigation_feature(target_id)
        elif target_type == "workspace":
            self.open_automation_center(select_workspace_id=target_id)
        elif target_type == "workflow":
            self.open_workflow_center(select_workflow_id=target_id)
        else:
            messagebox.showwarning("情境建议", "此入口类型不在审核范围内。", parent=self.root)

    def _prepare_scenario_target(self, target_type: str, target_id: str) -> None:
        """Open the existing target review UI without starting its work."""
        if target_type == "workspace":
            self.open_automation_center(workspace_id=target_id)
        elif target_type == "workflow":
            # Scenario advice is a read-only navigation surface. Even its
            # "prepare / preview" path must not call WorkflowCenterWindow.start.
            self.open_workflow_center(select_workflow_id=target_id)
        else:
            messagebox.showwarning(
                "情境建议", "此入口没有可审核的准备预览；未创建或执行任何操作。",
                parent=self.root,
            )

    def _show_monitor_home(self) -> None:
        try:
            self.root.deiconify()
            self.root.lift()
            self.root.focus_set()
        except tk.TclError:
            pass

    def open_quick_command_center(self) -> None:
        if self._quick_command_window is not None:
            try:
                if self._quick_command_window.window.winfo_exists():
                    self._quick_command_service.refresh()
                    self._quick_command_window.render_results()
                    self._quick_command_window.window.lift()
                    self._quick_command_window.query_entry.focus_set()
                    return
            except tk.TclError:
                pass
        from .quick_commands_gui import QuickCommandCenter
        self._quick_command_service = QuickCommandService(self.task_service)
        self._quick_command_window = QuickCommandCenter(
            self.root, self._quick_command_service, self.activate_quick_command,
            on_close=self._release_quick_command_center,
        )

    def _release_quick_command_center(self) -> None:
        self._quick_command_window = None
        if self._quick_command_service is not None:
            self._quick_command_service.clear()
        self._quick_command_service = None

    def _activate_quick_favorite(self, target_type: str, target_id: str) -> None:
        temporary_service = self._quick_command_service is None
        if temporary_service:
            self._quick_command_service = QuickCommandService(self.task_service)
        service = self._quick_command_service
        try:
            command = service.for_favorite(target_type, target_id)
            if command is None:
                messagebox.showwarning(
                    "快捷入口已变化", "该技能或功能已不属于当前审核的内置清单。", parent=self.root,
                )
                return
            self.activate_quick_command(command.command_id)
        finally:
            if temporary_service:
                service.clear()
                self._quick_command_service = None

    def activate_quick_command(self, command_id: str) -> bool:
        """Re-resolve the selected row and route only to existing reviewed services."""
        service = self._quick_command_service
        if service is None:
            messagebox.showwarning("快速命令中心", "命令清单已关闭，请重新打开后选择。", parent=self.root)
            return False
        command = service.get(command_id, refresh=True)
        if command is None:
            messagebox.showwarning("快速入口已变化", "所选项目已经失效；请刷新清单后重试。", parent=self.root)
            return False
        read_only_workflow_view = (
            command.route_intent == "view_workflow" and command.target_type == "workflow"
        )
        if not command.enabled and not read_only_workflow_view:
            messagebox.showwarning(
                "当前不可执行", command.unavailable_reason or "此入口当前不可执行。", parent=self.root,
            )
            if command.required_skill and command.unavailable_reason.startswith("技能已停用"):
                if messagebox.askyesno("打开技能中心", "是否查看并重新启用此技能？", parent=self.root):
                    self.open_skills_center(skill_id=command.required_skill)
                    return True
            if command.action == "application" and command.target_id:
                if messagebox.askyesno("检查应用登记", "是否打开技能中心查看此应用登记？", parent=self.root):
                    self.open_skills_center(application_id=int(command.target_id))
                    return True
            return False
        if command.required_skill:
            try:
                current_skill = self.task_service.skills.get(command.required_skill)
            except ValueError as exc:
                messagebox.showwarning("技能不可用", safe_error_message("当前操作", exc), parent=self.root)
                return False
            if not current_skill.enabled:
                messagebox.showwarning(
                    "技能不可用", f"技能已停用，不能调用：{current_skill.manifest.name}",
                    parent=self.root,
                )
                return False

        if command.action == "application" and command.target_id:
            self.open_skills_center(
                application_id=int(command.target_id), preview_application=True,
            )
        elif command.action == "directory" and command.target_id:
            self.open_automation_center(directory_id=int(command.target_id))
        elif command.action == "workspace" and command.target_id:
            self.open_automation_center(workspace_id=str(command.target_id))
        elif command.action == "prepare_workspace" and command.target_id:
            self.open_automation_center(
                workspace_id=str(command.target_id),
                expected_workspace_version=command.target_version,
            )
        elif command.action == "workflow_target" and command.target_id:
            self.open_workflow_center(select_workflow_id=str(command.target_id))
        elif command.action == "view_workflow" and command.target_id:
            self.open_workflow_center(select_workflow_id=str(command.target_id))
        elif command.action == "start_workflow" and command.target_id:
            self.open_workflow_center(
                select_workflow_id=str(command.target_id), start_selected_workflow=True,
                expected_workflow_version=command.target_version,
            )
        elif command.action == "apps":
            self.open_skills_center(tab="apps")
        elif command.action == "directories":
            self.open_automation_center(tab="favorites")
        elif command.action == "workspaces":
            self.open_automation_center(tab="workspace")
        elif command.action == "windows":
            self.open_window_center()
        elif command.action == "files":
            self.open_file_workspace()
        elif command.action == "rules":
            self.open_automation_rules()
        elif command.action == "workflows":
            self.open_workflow_center()
        elif command.action == "clipboard":
            self.open_automation_center(tab="clipboard")
        elif command.action == "personal_knowledge":
            self.open_personal_knowledge_center()
        elif command.action == "personal_skills":
            self.open_personal_skill_center()
        elif command.action == "device_profile":
            self.open_device_profile()
        elif command.action == "device_trends":
            self.open_trends()
        elif command.action == "diagnostics":
            self.open_diagnostic_center()
        elif command.action == "health_records":
            self.open_health_records()
        elif command.action == "coordination":
            self.open_coordination_center()
        elif command.action == "scenarios":
            self.open_scenario_center()
        elif command.action == "task_logs":
            self.open_skills_center(tab="tasks")
        elif command.action == "skills":
            self.open_skills_center(tab="skills")
        elif command.action == "stale_favorite":
            messagebox.showwarning(
                "收藏目标失效", command.unavailable_reason or "请在常用入口管理中检查。", parent=self.root,
            )
            return False
        else:
            messagebox.showwarning("快速命令中心", "该内置入口没有可用的路由。", parent=self.root)
            return False
        return True

    def toggle_monitoring(self) -> None:
        if self.controller.running:
            self.pause_monitoring()
            return
        self.controller.start()
        self.toggle_button.configure(text="暂停监测")
        self._render_status()
        self._poll()

    def pause_monitoring(self) -> None:
        if self.after_id is not None:
            try:
                self.root.after_cancel(self.after_id)
            except tk.TclError:
                pass
            self.after_id = None
        self.controller.pause()
        self.toggle_button.configure(text="开始监测")
        self._render_status()
        self._render_history()

    def _poll(self) -> None:
        self.after_id = None
        if self._closing or not self.controller.running:
            return
        try:
            previous_sample_row = self.store.latest_sample()
            previous_sample = (
                dict(previous_sample_row) if previous_sample_row is not None else None
            )
            result = self.controller.tick()
        except Exception as exc:
            self._pause_monitoring_after_error("本地采集或记录", exc)
            return
        errors: list[tuple[str, Exception]] = []
        try:
            if result:
                sample, transition = result
                # controller.tick() already persisted this sample. Project it before
                # ancillary work so later failures cannot leave the visible time stale.
                self.latest_sample = sample
                self._run_monitor_update(errors, "样本界面更新", lambda: self._render_sample(sample))
                self._run_monitor_update(errors, "诊断状态更新", self._render_status)
                self._run_monitor_update(
                    errors, "等待任务协调", self.coordination.recheck_waiting,
                )
                if (previous_sample is not None
                        and previous_sample["power_state"] in {"plugged_in", "unplugged"}
                        and sample.power_state in {"plugged_in", "unplugged"}
                        and previous_sample["power_state"] != sample.power_state):
                    occurred = sample.timestamp_utc.isoformat(timespec="seconds")
                    self._run_monitor_update(
                        errors,
                        "供电状态事件记录",
                        lambda: self.coordination.record_device_event(
                            "power_changed", source_kind="device_monitor",
                            source_id=f"power:{occurred}", occurred_at_utc=occurred,
                        ),
                    )
                self._run_monitor_update(
                    errors, "设备提醒更新", self.coordination.refresh_device_alert,
                )
                self._run_monitor_update(
                    errors, "提醒界面更新", self._render_coordination_alert,
                )
                self._run_monitor_update(
                    errors,
                    "自动化设备观察",
                    lambda: self.automation_runtime.submit_device_observation(
                        previous_sample, sample, transition,
                    ),
                )
                if (transition.started is not None or transition.ended_at is not None
                        or (previous_sample is not None
                            and previous_sample["power_state"] != sample.power_state)):
                    self._run_monitor_update(
                        errors, "情境建议触发", lambda: self._request_scenario_advice("device_state_changed"),
                    )
                self._run_monitor_update(errors, "历史记录界面更新", self._render_history)
        except Exception as exc:
            errors.append(("采样后处理", exc))
        finally:
            try:
                if errors:
                    self._show_monitor_update_warning(errors)
            finally:
                self._schedule_next_monitor_poll()

    @staticmethod
    def _run_monitor_update(errors: list[tuple[str, Exception]], name: str, callback) -> None:
        try:
            callback()
        except Exception as exc:
            errors.append((name, exc))

    def _show_monitor_update_warning(self, errors: list[tuple[str, Exception]]) -> None:
        stage_labels = {
            "样本界面更新": "设备信息显示",
            "诊断状态更新": "设备状态检查",
            "等待任务协调": "待处理事项检查",
            "设备提醒更新": "设备提醒检查",
            "提醒界面更新": "设备提醒显示",
            "自动化设备观察": "自动化状态检查",
            "情境建议触发": "情境建议检查",
            "历史记录界面更新": "历史记录显示",
        }
        affected = [stage_labels.get(name, "其他设备信息") for name, _exc in errors[:4]]
        if len(errors) > 4:
            affected.append("其他信息")
        try:
            self.status_var.set("监测仍在运行；部分信息暂未更新。")
            if affected:
                self.reason_var.set(
                    "本次样本已记录；以下信息暂时无法更新："
                    + "、".join(affected)
                    + "。其余监测会继续。"
                )
            else:
                self.reason_var.set("本次样本已记录；其余监测会继续。")
        except Exception:
            # A broken Tk variable must not stop timer recovery.
            pass

    def _schedule_next_monitor_poll(self) -> None:
        if self._closing or not self.controller.running:
            return
        try:
            self.after_id = self.root.after(
                self.config.sample_interval_seconds * 1000, self._poll,
            )
        except Exception as exc:
            self.after_id = None
            self._pause_monitoring_after_error("采样定时器调度", exc)

    def _pause_monitoring_after_error(self, stage: str, exc: Exception) -> None:
        stage_labels = {
            "本地采集或记录": "设备信息采集",
            "采样定时器调度": "下次检查安排",
        }
        operation = stage_labels.get(stage, "设备状态检查")
        pause_error = None
        try:
            self.controller.pause()
        except Exception as close_exc:
            pause_error = close_exc
        self.after_id = None
        try:
            paused = not bool(self.controller.running)
        except Exception:
            paused = False
        state_text = (
            "监测已暂停"
            if paused else "无法确认监测已暂停，请立即核对监测状态"
        )
        detail = (
            f"{operation}未完成；{state_text}。\n"
            f"{safe_error_message('监测更新', exc)}"
        )
        if pause_error is not None:
            detail += "\n监测暂停状态需要核对；请重新查看当前状态。"
        try:
            self.toggle_button.configure(text="开始监测" if paused else "停止监测")
            self.status_var.set(f"{operation}未完成；{state_text}。")
            self.reason_var.set(detail)
            self._update_home_status_style()
        except Exception:
            pass
        try:
            messagebox.showerror("掌灯", detail, parent=self.root)
        except Exception:
            pass

    def _render_sample(self, sample: Sample) -> None:
        self.cpu_var.set(_percent(sample.cpu_percent))
        self.freq_var.set(_frequency(sample.cpu_frequency_ghz))
        if sample.memory_total_bytes is None:
            self.memory_var.set("不可用")
            memory_total = "数据不可用"
        else:
            memory_total = f"{sample.memory_total_bytes / (1024 ** 3):.1f} GiB"
            self.memory_var.set(_percent(sample.memory_percent))
        self.power_var.set(_power_label(sample.power_state))
        self.computer_var.set(
            f"操作系统：Windows {platform.release()}（当前版本 {platform.version()}）\n"
            f"CPU：{sample.cpu_name or '数据不可用'}\n物理内存总量：{memory_total}"
        )
        self.sample_time_var.set(f"最近样本：{_local_time(sample.timestamp_utc)}")
        reasons = list(sample.unavailable_reasons.values())
        self.reason_var.set(
            "数据说明：" + "；".join(dict.fromkeys(reasons[:3]))
            if reasons else "数据来自 Windows 设备状态；仅查看，不修改系统设置。"
        )

    def _render_status(self) -> None:
        if not self.controller.running:
            self.status_var.set("监测已暂停")
        elif self.controller.rule.active_event:
            self.status_var.set("疑似异常降频（满足初始候选规则；不是硬件故障结论）")
        else:
            sample = self.latest_sample
            if sample is None:
                self.status_var.set("等待采样")
            elif sample.power_state == "unknown" or sample.cpu_frequency_ghz is None or sample.cpu_percent is None:
                self.status_var.set("数据不完整，当前不可判定")
            elif sample.power_state == "unplugged":
                self.status_var.set("电池供电，当前规则不适用")
            elif sample.cpu_percent < self.config.min_average_cpu_percent:
                self.status_var.set("CPU 当前负载较低，不能据此判定异常")
            elif sample.cpu_frequency_ghz > self.config.max_frequency_ghz:
                self.status_var.set("当前频率未触发候选规则")
            else:
                self.status_var.set("观察窗口尚未完成，继续采样")
        self._update_home_status_style()
        if getattr(self, "_dashboard_ready", False):
            self._refresh_control_status()

    def _update_home_status_style(self) -> None:
        label = getattr(self, "home_monitor_status_label", None)
        if label is None:
            return
        try:
            message = str(self.status_var.get())
            if "异常" in message or "无法确认" in message:
                style = "SB.Home.StatusAlert.TLabel"
            elif bool(getattr(getattr(self, "controller", None), "running", False)):
                style = "SB.Home.StatusActive.TLabel"
            else:
                style = "SB.Home.Status.TLabel"
            label.configure(style=style)
        except (AttributeError, tk.TclError):
            pass

    def _toggle_home_dnd(self) -> None:
        value = bool(self.home_dnd_var.get())
        if not self._save_scenario_control("dnd", value):
            # The existing service path rereads and restores the authoritative
            # value on failure; avoid a duplicate database read here.
            messagebox.showwarning(
                "勿扰模式未更改",
                "设置未能确认保存；已恢复最近读取的状态。",
                parent=self.root,
            )
            return
        self._refresh_control_status()

    def _refresh_control_status(self) -> ControlStatus:
        """Project small read-only values already owned by existing services."""
        snapshot = {}
        try:
            snapshot = self.store.read_only_ui_status()
        except (sqlite3.Error, OSError, ValueError, AttributeError):
            pass
        self._ui_status_snapshot = snapshot

        status = project_runtime_status(
            sample=getattr(self, "latest_sample", None),
            monitoring=bool(self.controller.running),
            diagnosis=self.status_var.get(),
            advice_settings=snapshot.get("advice_settings"),
            active_advice_cards=snapshot.get("active_advice_cards"),
            total_advice_cards=snapshot.get("total_advice_cards"),
            pending_confirmations=snapshot.get("pending_confirmations"),
            sample_interval_seconds=self.config.sample_interval_seconds,
        )
        self.control_status = status
        self.proactive_status_var.set(status.proactive)
        self.dnd_status_var.set(status.do_not_disturb)
        toggle = getattr(self, "home_dnd_toggle_button", None)
        if toggle is not None:
            settings = snapshot.get("advice_settings")
            value = settings.get("do_not_disturb") if isinstance(settings, dict) else None
            if type(value) is bool:
                self.home_dnd_var.set(value)
                self.home_dnd_label_var.set(f"勿扰模式：{'已开启' if value else '已关闭'}")
                toggle.state(["!disabled"])
            else:
                self.home_dnd_var.set(False)
                self.home_dnd_label_var.set("勿扰模式：状态未知")
                toggle.state(["disabled"])
        self.approvals_status_var.set(status.approvals)
        pending_confirmations = snapshot.get("pending_confirmations")
        show_approval_tile = not (
            type(pending_confirmations) is int and pending_confirmations == 0
        )
        if show_approval_tile != getattr(self, "_dashboard_show_approvals", True):
            self._dashboard_show_approvals = show_approval_tile
            self._layout_dashboard()
        freshness = status.sample_freshness
        captured_at = status.captured_at
        if sample := getattr(self, "latest_sample", None):
            if freshness != "新鲜" or not bool(self.controller.running):
                self.freshness_var.set("最近样本 · 非实时")
            else:
                self.freshness_var.set(f"实时采样 · {captured_at}")
        else:
            self.freshness_var.set("等待首次采样")
        if sample is not None and (status.sample_freshness != "新鲜" or not bool(self.controller.running)):
            self.cpu_var.set(_percent(sample.cpu_percent))
            self.freq_var.set(_frequency(sample.cpu_frequency_ghz))
            if sample.memory_total_bytes is None:
                self.memory_var.set("不可用")
            else:
                self.memory_var.set(_percent(sample.memory_percent))
            self.power_var.set(_power_label(sample.power_state))
        return status

    def _render_coordination_alert(self) -> None:
        try:
            rows = self.coordination.list_alerts(1)
        except sqlite3.Error:
            self.alert_var.set("本地提醒记录暂时不可读取")
            return
        if not rows:
            self.alert_var.set("暂无设备提醒")
            return
        alert = rows[0]
        translated = {
            "new": "新提醒", "ongoing": "持续中", "acknowledged": "已确认",
            "silenced": "暂时静默（监测仍继续）", "resolved": "已解除",
            "unknown": "状态未知",
        }.get(str(alert["state"]), "状态待核实")
        self.alert_var.set(f"{translated}｜{alert['title']}")

    def _render_history(self) -> None:
        self.history_list.delete(0, tk.END)
        events = self.store.recent_events(5)
        for event in events:
            start = _local_time(event["started_at_utc"])
            if event["status"] == "active":
                end_text = "进行中"
            elif event["status"] == "interrupted":
                end_text = "上次监测中断（结束时间未知）"
            else:
                end_text = f"结束于 {_local_time(event['ended_at_utc'])}"
            self.history_list.insert(tk.END, f"疑似异常降频｜开始 {start}｜{end_text}")
        if not events:
            self.history_list.pack_forget()
            self.history_empty_label.pack(anchor="w", fill="x", pady=(8, 0))
        else:
            self.history_empty_label.pack_forget()
            self.history_list.pack(fill="both", expand=True, pady=(8, 0))

    def open_skills_center(
        self, *, skill_id: str | None = None, application_id: int | None = None,
        tab: str | None = None, preview_application: bool = False,
    ) -> None:
        if self._skills_window is not None:
            try:
                if self._skills_window.winfo_exists():
                    self._skills_window.lift()
                    if self._skills_navigation_callback is not None:
                        self._skills_navigation_callback(
                            skill_id=skill_id, application_id=application_id,
                            tab=tab, preview_application=preview_application,
                        )
                    return
            except tk.TclError:
                pass

        window = tk.Toplevel(self.root)
        self._skills_window = window
        window.title("技能中心与任务记录")
        window.geometry("1050x720")
        window.minsize(850, 580)
        window.transient(self.root)
        window.protocol("WM_DELETE_WINDOW", lambda: self._close_skills_window(window))
        frame = ttk.Frame(window, padding=12, style="SB.TFrame")
        frame.pack(fill="both", expand=True)
        ttk.Label(
            frame, text="技能中心与任务记录", style="SB.PageTitle.TLabel",
        ).pack(anchor="w", pady=(0, 4))
        ttk.Label(
            frame,
            text="掌灯内置功能不具备联网权限。文件整理只作用于已授权目录；修改前会展示计划，并由你逐次确认。",
            wraplength=1000, style="SB.Subtitle.TLabel",
        ).pack(anchor="w", pady=(0, 8))

        tabs = ttk.Notebook(frame)
        tabs.pack(fill="both", expand=True)
        skills_tab = ttk.Frame(tabs, padding=8, style="SB.TFrame")
        apps_tab = ttk.Frame(tabs, padding=8, style="SB.TFrame")
        tasks_tab = ttk.Frame(tabs, padding=8, style="SB.TFrame")
        tabs.add(skills_tab, text="技能清单")
        tabs.add(apps_tab, text="授权应用与执行")
        tabs.add(tasks_tab, text="任务日志与权限审计")

        skill_list_frame = ttk.Frame(skills_tab, style="SB.CardInner.TFrame")
        skill_list_frame.pack(fill="x", expand=False)
        skill_list = tk.Listbox(skill_list_frame, activestyle="none", height=8)
        skill_list_vscroll = ttk.Scrollbar(skill_list_frame, orient="vertical", command=skill_list.yview)
        skill_list.configure(yscrollcommand=skill_list_vscroll.set)
        self._style_device_native_widget(skill_list)
        skill_empty_label = ttk.Label(
            skill_list_frame, text="暂无可用技能记录。", style="SB.Muted.TLabel",
        )
        skill_ids: list[str] = []
        skill_details_frame = ttk.Frame(skills_tab, style="SB.CardInner.TFrame")
        skill_details_frame.pack(fill="both", expand=True, pady=(8, 4))
        skill_details = tk.Text(skill_details_frame, height=8, wrap="word", state="disabled")
        self._style_device_native_widget(skill_details)
        skill_details_vscroll = ttk.Scrollbar(
            skill_details_frame, orient="vertical", command=skill_details.yview,
        )
        skill_details.configure(yscrollcommand=skill_details_vscroll.set)
        skill_details_vscroll.pack(side="right", fill="y")
        skill_details.pack(side="left", fill="both", expand=True)
        skill_details_advanced = tk.BooleanVar(master=window, value=False)
        skill_toggle = ttk.Button(skills_tab, text="启用 / 停用选中技能")
        skill_toggle.pack(anchor="w")

        def render_skills() -> None:
            skill_list.delete(0, tk.END)
            skill_ids.clear()
            for item in self.task_service.skills.list():
                skill_ids.append(item.manifest.skill_id)
                skill_list.insert(tk.END, _skill_list_label(item.manifest, item.enabled))
            _show_list_or_empty(
                skill_list, skill_empty_label,
                ((skill_list_vscroll, {"side": "right", "fill": "y"}),),
                has_items=bool(skill_ids),
                list_pack={"side": "left", "fill": "x", "expand": True},
            )
            if skill_ids:
                skill_list.selection_set(0)
                render_skill_detail()

        def render_skill_detail(_event: object = None) -> None:
            selection = skill_list.curselection()
            if not selection:
                return
            skill = self.task_service.skills.get(skill_ids[selection[0]])
            manifest = skill.manifest
            content = _skill_detail_text(
                manifest,
                skill.enabled,
                advanced=bool(skill_details_advanced.get()),
            )
            skill_details.configure(state="normal")
            skill_details.delete("1.0", tk.END)
            skill_details.insert("1.0", content)
            skill_details.configure(state="disabled")

        ttk.Checkbutton(
            skills_tab,
            text="显示技术记录（高级）",
            variable=skill_details_advanced,
            command=render_skill_detail,
        ).pack(anchor="e", pady=(4, 0))

        def toggle_skill() -> None:
            selection = skill_list.curselection()
            if not selection:
                return
            skill_id = skill_ids[selection[0]]
            current = self.task_service.skills.get(skill_id)
            try:
                self.task_service.set_skill_enabled(skill_id, not current.enabled)
            except (ValueError, sqlite3.Error) as exc:
                messagebox.showerror("技能中心", safe_error_message("当前操作", exc), parent=window)
                return
            render_skills()
            render_task_logs()

        skill_toggle.configure(command=toggle_skill)
        skill_list.bind("<<ListboxSelect>>", render_skill_detail)

        ttk.Label(
            apps_tab,
            text="登记只保存你选定的 .exe 路径。停用会撤销启动授权但保留档案与历史；更换路径需重新登记。",
            wraplength=980, style="SB.Subtitle.TLabel",
        ).pack(anchor="w", pady=(0, 6))
        app_list_frame = ttk.Frame(apps_tab, style="SB.CardInner.TFrame")
        app_list_frame.pack(fill="both", expand=True)
        app_list = tk.Listbox(app_list_frame, activestyle="none", height=8)
        app_list_vscroll = ttk.Scrollbar(app_list_frame, orient="vertical", command=app_list.yview)
        app_list_hscroll = ttk.Scrollbar(app_list_frame, orient="horizontal", command=app_list.xview)
        app_list.configure(yscrollcommand=app_list_vscroll.set, xscrollcommand=app_list_hscroll.set)
        self._style_device_native_widget(app_list)
        app_empty_label = ttk.Label(
            app_list_frame,
            text="还没有登记应用。选择“登记应用路径”后，授权状态会显示在这里。",
            style="SB.Muted.TLabel", wraplength=820, justify="center",
        )
        app_ids: list[int] = []

        def render_apps() -> None:
            app_list.delete(0, tk.END)
            app_ids.clear()
            for item in self.store.application_targets():
                app_ids.append(int(item["id"]))
                state = "已授权" if item["enabled"] else "已停用"
                app_list.insert(
                    tk.END,
                    f"#{item['id']}｜{item['display_name']}｜{state}\n  {item['executable_path']}",
                )
            _show_list_or_empty(
                app_list, app_empty_label,
                (
                    (app_list_vscroll, {"side": "right", "fill": "y"}),
                    (app_list_hscroll, {"side": "bottom", "fill": "x"}),
                ),
                has_items=bool(app_ids),
                list_pack={"side": "left", "fill": "both", "expand": True},
            )
            if app_ids:
                app_list.selection_set(0)

        def register_app() -> None:
            selected_path = filedialog.askopenfilename(
                parent=window,
                title="选择明确授权的 Windows 应用",
                filetypes=(("Windows 应用（.exe）", "*.exe"),),
            )
            if not selected_path:
                return
            try:
                self.task_service.register_application(selected_path)
            except (ApplicationValidationError, sqlite3.Error, ValueError) as exc:
                messagebox.showerror("授权应用", safe_error_message("当前操作", exc), parent=window)
                return
            render_apps()
            render_task_logs()

        def toggle_app() -> None:
            selection = app_list.curselection()
            if not selection:
                messagebox.showinfo("授权应用", "请先选择一个已登记应用。", parent=window)
                return
            target_id = app_ids[selection[0]]
            target = self.store.get_application_target(target_id)
            if target is None:
                render_apps()
                return
            enabled = not bool(target["enabled"])
            action = "启用此应用的启动授权？" if enabled else "停用此应用的启动授权？"
            if not messagebox.askyesno("确认授权变更", action, parent=window):
                return
            try:
                self.task_service.set_application_enabled(target_id, enabled)
            except (ValueError, sqlite3.Error) as exc:
                messagebox.showerror("授权应用", safe_error_message("当前操作", exc), parent=window)
                return
            render_apps()
            render_task_logs()

        app_buttons = ttk.Frame(apps_tab, style="SB.TFrame")
        app_buttons.pack(fill="x", pady=(6, 8))
        ttk.Button(app_buttons, text="登记应用路径", command=register_app).pack(side="left", padx=(0, 6))
        ttk.Button(app_buttons, text="启用 / 停用授权", command=toggle_app).pack(side="left")

        command_row = ttk.Frame(apps_tab, style="SB.TFrame")
        command_row.pack(fill="x", pady=(2, 4))
        # Built-in application launch command remains fixed; users do not edit internal IDs.
        command_id = tk.StringVar(value="app.launch")
        execute_button = ttk.Button(command_row, text="预览并启动选中应用")
        execute_button.pack(side="left")
        cancel_queued_button = ttk.Button(command_row, text="取消排队任务", state="disabled")
        cancel_queued_button.pack(side="left", padx=(6, 0))
        ttk.Label(
            apps_tab,
            text="关闭 / 取消确认不会启动。启动后只记录系统是否接受请求及初次观察到的进程状态；不会控制或结束已启动程序。",
            wraplength=980, style="SB.Subtitle.TLabel",
        ).pack(anchor="w", pady=(5, 0))

        ttk.Label(
            tasks_tab,
            text="任务记录保存状态变化、授权决定、时间、目标路径和结果；不记录密码、令牌或应用内容。",
            wraplength=980, style="SB.Subtitle.TLabel",
        ).pack(anchor="w", pady=(0, 6))
        task_pane = ttk.Panedwindow(tasks_tab, orient="horizontal", style="SB.Paned.TPanedwindow")
        task_pane.pack(fill="both", expand=True)
        task_list_frame = ttk.Frame(task_pane, style="SB.CardInner.TFrame")
        task_detail_frame = ttk.Frame(task_pane, style="SB.CardInner.TFrame")
        task_pane.add(task_list_frame, weight=1)
        task_pane.add(task_detail_frame, weight=2)
        task_list_host = ttk.Frame(task_list_frame, style="SB.CardInner.TFrame")
        task_list_host.pack(fill="both", expand=True)
        task_list = tk.Listbox(task_list_host, activestyle="none")
        task_list_vscroll = ttk.Scrollbar(task_list_host, orient="vertical", command=task_list.yview)
        task_list.configure(yscrollcommand=task_list_vscroll.set)
        self._style_device_native_widget(task_list)
        task_empty_label = ttk.Label(
            task_list_host, text="暂无任务执行记录。", style="SB.Muted.TLabel",
        )
        task_details = tk.Text(task_detail_frame, wrap="word", state="disabled")
        self._style_device_native_widget(task_details)
        task_details_vscroll = ttk.Scrollbar(
            task_detail_frame, orient="vertical", command=task_details.yview,
        )
        task_details.configure(yscrollcommand=task_details_vscroll.set)
        task_details_vscroll.pack(side="right", fill="y")
        task_details.pack(side="left", fill="both", expand=True)
        task_ids: list[str] = []
        task_details_advanced = tk.BooleanVar(value=False)

        def render_task_detail(_event: object = None) -> None:
            selection = task_list.curselection()
            if not selection:
                return
            task_id = task_ids[selection[0]]
            task = self.store.get_task(task_id)
            if task is None:
                return
            target_display = (
                "窗口身份摘要（不含标题或路径）"
                if task["skill_id"] == "desktop.window.switch"
                else task["target_path"] or "无"
            )
            events = self.store.task_events(task_id)
            related_audit = [
                item for item in self.store.permission_audit(200)
                if item["task_id"] == task_id or item["target_id"] == task["target_id"]
            ]
            status = str(task["status"])
            source_labels = {"user": "你发起", "automation": "自动化规则", "workflow": "工作流"}
            result_summary = _task_result_summary(
                status, str(task["skill_id"]), task["result_json"],
            )
            lines = [
                f"操作：{skill_label(task['skill_id'])}",
                f"发起方式：{source_labels.get(str(task['origin']), '本地操作')}",
                f"当前状态：{_task_status_label(status)}",
                f"授权决定：{decision_label(task['authorization_decision'])}",
                f"目标：{target_display}",
                f"创建时间：{task['created_at_utc']}",
                f"开始时间：{task['started_at_utc'] or '尚未开始'}",
                f"结束时间：{task['ended_at_utc'] or '尚未结束'}",
                f"执行情况：{result_summary}",
            ]
            if events:
                lines.append("\n状态变化：")
                lines.extend(
                    f"  {event['occurred_at_utc']}｜"
                    f"{_task_status_label(str(event['previous_status'])) if event['previous_status'] else '开始'} → "
                    f"{_task_status_label(str(event['status']))}｜{event_label(event['event_name'])}"
                    for event in events
                )
            if related_audit:
                lines.append("\n授权记录：")
                lines.extend(
                    f"  {item['occurred_at_utc']}｜{decision_label(item['decision'])}"
                    for item in related_audit
                )
            if task_details_advanced.get():
                lines.extend((
                    f"任务编号：{task['task_id']}",
                    f"内部操作名称：{task['skill_id']}｜来源：{task['origin']}",
                    f"原始授权决定：{task['authorization_decision']}",
                    f"原始执行结果：{_pretty_task_result(task['result_json'])}",
                    f"失败记录：{task['failure_reason'] or '无'}",
                    "\n详细状态事件：",
                ))
                lines.extend(
                    f"  {event['occurred_at_utc']}｜{event['previous_status'] or '—'} → "
                    f"{event['status']}｜{event['event_name']}｜{event['details_json']}"
                    for event in events
                )
                lines.append("\n详细授权记录：")
                lines.extend(
                    f"  {item['occurred_at_utc']}｜{item['action']}｜{item['decision']}｜{item['reason']}"
                    for item in related_audit
                )
            task_details.configure(state="normal")
            task_details.delete("1.0", tk.END)
            task_details.insert("1.0", "\n".join(lines))
            task_details.configure(state="disabled")

        ttk.Checkbutton(
            task_detail_frame, text="显示详细记录（高级）", variable=task_details_advanced,
            command=render_task_detail,
        ).pack(anchor="e", pady=(0, 4))

        def render_task_logs() -> None:
            task_list.delete(0, tk.END)
            task_ids.clear()
            for task in self.store.list_tasks(100):
                task_ids.append(str(task["task_id"]))
                task_list.insert(
                    tk.END,
                    f"{task['created_at_utc']}｜{skill_label(task['skill_id'])}｜{_task_status_label(str(task['status']))}",
                )
            _show_list_or_empty(
                task_list, task_empty_label,
                ((task_list_vscroll, {"side": "right", "fill": "y"}),),
                has_items=bool(task_ids),
                list_pack={"side": "left", "fill": "both", "expand": True},
            )
            task_details.configure(state="normal")
            task_details.delete("1.0", tk.END)
            task_details.configure(state="disabled")
            if task_ids:
                task_list.selection_set(0)
                render_task_detail()

        self._skills_refresh_callback = render_task_logs

        def confirm_preview(preview: TaskPreview, *, state_changed: bool = False) -> bool:
            health = preview.device_status
            lines = [
                f"技能：{preview.skill.manifest.name}（{preview.skill.manifest.version}）",
                "操作：启动此应用，不附加参数。",
                f"真实可执行文件路径：\n{preview.application.executable_path}",
                "启动权限：该应用路径已登记，本次仍须单独确认。",
                f"设备状态：{_device_status_label(health)}",
            ]
            if preview.resource_decision.warn_user:
                lines.append(f"提示：{preview.resource_decision.reason}")
            title = "监测状态已变化，请再次确认" if state_changed else "任务执行预览"
            return messagebox.askyesno(title, "\n\n".join(lines), parent=window)

        def run_command() -> None:
            if self._task_future is not None and not self._task_future.done():
                messagebox.showinfo("任务执行", "已有启动任务正在处理，请等待其记录完成。", parent=window)
                return
            queued_request = self._active_launch_request
            if queued_request is not None:
                queued_task_id = queued_request.authorization.task_id
                queued_task = self.store.get_task(queued_task_id)
                if (queued_task is not None and queued_task["status"] == "pending"
                        and queued_task["execution_attempted_at_utc"] is None):
                    try:
                        cancel_queued_button.configure(state="disabled")
                        self._active_task_id = queued_task_id
                        self._task_future = self._tracked_executor.submit(
                            execute_application_launch_and_audit,
                            self.store.database_path, self.config.sample_interval_seconds,
                            queued_request, self.launcher,
                        )
                    except RuntimeError as exc:
                        self._active_task_id = None
                        cancel_queued_button.configure(state="normal")
                        messagebox.showerror("任务未能重试", safe_error_message("当前操作", exc), parent=window)
                        return
                    self._watch_task_completion(execute_button, cancel_queued_button)
                    return
                self._active_launch_request = None
                cancel_queued_button.configure(state="disabled")
                execute_button.configure(text="预览并启动选中应用")
            selection = app_list.curselection()
            if not selection:
                messagebox.showinfo("任务执行", "请先登记并选择一个应用。", parent=window)
                return
            try:
                preview = self.task_service.prepare_launch(command_id.get(), app_ids[selection[0]])
            except (ValueError, sqlite3.Error) as exc:
                messagebox.showerror("任务未能准备", safe_error_message("当前操作", exc), parent=window)
                render_task_logs()
                return

            confirmed = confirm_preview(preview)
            try:
                approval = self.task_service.approve_launch(
                    preview.task_id,
                    user_confirmed=confirmed,
                    acknowledged_device_state=preview.device_status.state,
                )
                if not confirmed:
                    render_task_logs()
                    return
                if approval.requires_warning_acknowledgement:
                    updated = approval.device_status
                    if updated is None:
                        raise RuntimeError("设备状态复核没有返回状态说明")
                    # Recompute the label and warning semantics using the latest health snapshot.
                    changed_preview = TaskPreview(
                        preview.task_id, preview.skill, preview.application, updated,
                        evaluate_resource_policy(preview.skill.manifest, origin="user", device_status=updated),
                    )
                    confirmed = confirm_preview(changed_preview, state_changed=True)
                    approval = self.task_service.approve_launch(
                        preview.task_id,
                        user_confirmed=confirmed,
                        acknowledged_device_state=updated.state,
                    )
                    if not confirmed:
                        render_task_logs()
                        return
                    if approval.requires_warning_acknowledgement:
                        self.task_service.cancel_task(preview.task_id)
                        messagebox.showwarning(
                            "设备状态持续变化", "设备状态在确认过程中持续变化，任务已取消。",
                            parent=window,
                        )
                        render_task_logs()
                        return
                if approval.request is None:
                    raise RuntimeError("任务授权未生成启动请求")
                self._active_launch_request = approval.request
                cancel_queued_button.configure(state="disabled")
                execute_button.configure(state="disabled")
                self._active_task_id = preview.task_id
                try:
                    self._task_future = self._tracked_executor.submit(
                        execute_application_launch_and_audit,
                        self.store.database_path, self.config.sample_interval_seconds,
                        approval.request, self.launcher,
                    )
                except RuntimeError as exc:
                    self.task_service.fail_launch(preview.task_id, str(exc))
                    self._active_task_id = None
                    self._active_launch_request = None
                    cancel_queued_button.configure(state="disabled")
                    raise
                render_task_logs()
                self._watch_task_completion(execute_button, cancel_queued_button)
            except (ValueError, PermissionError, sqlite3.Error, RuntimeError) as exc:
                messagebox.showerror("任务未能启动", safe_error_message("当前操作", exc), parent=window)
                render_task_logs()

        def cancel_waiting_launch() -> None:
            request = self._active_launch_request
            if request is None:
                return
            try:
                self.task_service.cancel_task(request.authorization.task_id)
            except (ValueError, PermissionError, sqlite3.Error) as exc:
                messagebox.showwarning("不能取消排队任务", safe_error_message("当前操作", exc , uncertain=True), parent=window)
                return
            self._active_launch_request = None
            cancel_queued_button.configure(state="disabled")
            execute_button.configure(text="预览并启动选中应用")
            render_task_logs()

        execute_button.configure(command=run_command)
        cancel_queued_button.configure(command=cancel_waiting_launch)
        render_skills()
        render_apps()
        render_task_logs()

        def navigate(
            *, skill_id: str | None = None, application_id: int | None = None,
            tab: str | None = None, preview_application: bool = False,
        ) -> None:
            if application_id is not None:
                render_apps()
                if int(application_id) not in app_ids:
                    messagebox.showwarning("应用目标已变化", "该应用登记已被删除或无法读取。", parent=window)
                    return
                tabs.select(apps_tab)
                index = app_ids.index(int(application_id))
                app_list.selection_clear(0, tk.END)
                app_list.selection_set(index)
                app_list.activate(index)
                if preview_application:
                    run_command()
                return
            if skill_id is not None and skill_id in skill_ids:
                tabs.select(skills_tab)
                index = skill_ids.index(skill_id)
                skill_list.selection_clear(0, tk.END)
                skill_list.selection_set(index)
                skill_list.activate(index)
                render_skill_detail()
            elif tab == "apps":
                tabs.select(apps_tab)
            elif tab == "tasks":
                tabs.select(tasks_tab)
            else:
                tabs.select(skills_tab)

        self._skills_navigation_callback = navigate
        navigate(
            skill_id=skill_id, application_id=application_id,
            tab=tab, preview_application=preview_application,
        )

    def open_file_workspace(self) -> None:
        if self._file_workspace is not None:
            try:
                if self._file_workspace.window.winfo_exists():
                    self._file_workspace.window.lift()
                    return
            except tk.TclError:
                self._file_workspace = None
        from .file_gui import FileWorkspaceWindow
        self._file_workspace = FileWorkspaceWindow(
            self.root, self.task_service, self.store, self._tracked_executor,
        )

    def open_automation_center(
        self, *, tab: str | None = None, workspace_id: str | None = None,
        directory_id: int | None = None, favorite_id: int | None = None,
        select_workspace_id: str | None = None,
        expected_workspace_version: int | None = None,
    ) -> None:
        if self._automation_window is not None:
            try:
                if self._automation_window.window.winfo_exists():
                    self._automation_window.window.lift()
                    window = self._automation_window
                else:
                    self._automation_window = None
            except tk.TclError:
                self._automation_window = None
        else:
            window = None
        if self._automation_window is None:
            from .automation_gui import AutomationCenterWindow
            self._automation_window = AutomationCenterWindow(
                self.root, self.task_service, self.launcher, self._tracked_executor,
                on_quick_favorite=self._activate_quick_favorite,
            )
        window = self._automation_window
        if tab:
            window.select_tab(tab)
        if select_workspace_id is not None:
            window.select_tab("workspace")
            window.refresh_workspaces(select_id=select_workspace_id)
        if workspace_id is not None:
            if expected_workspace_version is not None:
                current = self.store.workspace(workspace_id)
                if (current is None
                        or int(current["version"]) != expected_workspace_version):
                    window.select_tab("workspace")
                    window.refresh_workspaces(select_id=workspace_id)
                    messagebox.showwarning(
                        "工作空间已变化",
                        "工作空间配置已在命令检索后变更。没有创建启动计划；请重新选择并预览。",
                        parent=self.root,
                    )
                    return
                window.preview_workspace_id(
                    workspace_id, expected_version=expected_workspace_version,
                )
            else:
                window.preview_workspace_id(workspace_id)
        if directory_id is not None:
            window.open_directory_target_id(directory_id)
        if favorite_id is not None:
            window.activate_favorite_id(favorite_id)

    def open_automation_rules(self, *, select_activity_id: str | None = None) -> None:
        if self._automation_rules_window is not None:
            try:
                if self._automation_rules_window.window.winfo_exists():
                    self._automation_rules_window.window.lift()
                    self._automation_rules_window.refresh()
                    if select_activity_id is not None:
                        self._automation_rules_window.select_activity_id(select_activity_id)
                    return
            except tk.TclError:
                pass
        from .automation_rules_gui import AutomationRulesWindow
        self._automation_rules_window = AutomationRulesWindow(
            self.root, self.automation_rule_service, self.automation_runtime,
            self.task_service, self.launcher, self._tracked_executor,
        )
        if select_activity_id is not None:
            self._automation_rules_window.select_activity_id(select_activity_id)

    def _watch_task_completion(
        self, execute_button: ttk.Button | None = None,
        cancel_queued_button: ttk.Button | None = None,
    ) -> None:
        self._task_poll_id = None
        future = self._task_future
        task_id = self._active_task_id
        if future is None or task_id is None:
            if execute_button is not None:
                execute_button.configure(state="normal")
            return
        if not future.done():
            # Approval remains "待执行" until the worker claims it; refresh the
            # persisted state so the GUI reflects the worker's running transition.
            self._refresh_skills_task_logs()
            self._task_poll_id = self.root.after(
                100, lambda: self._watch_task_completion(execute_button, cancel_queued_button),
            )
            return
        try:
            outcome = future.result()
        except SchedulingWait as exc:
            task = self.store.get_task(task_id)
            if (task is not None and task["status"] == "pending"
                    and task["execution_attempted_at_utc"] is None):
                # No execution attempt or one-shot authorization consumption occurred.
                # Keep this exact approved request as the retry target.
                if execute_button is not None:
                    execute_button.configure(text="重试已确认的排队任务")
                if cancel_queued_button is not None:
                    cancel_queued_button.configure(state="normal")
                messagebox.showinfo(
                    "任务等待调度",
                    f"任务尚未进入执行区间，也没有启动应用。\n\n等待原因：{reason_label(getattr(exc, 'reason_code', None))}\n\n"
                    "队列状态和等待原因已保存。队列条件改变后，可再次点击同一按钮重试这次已确认的请求。",
                    parent=self.root,
                )
            else:
                self._active_launch_request = None
                if cancel_queued_button is not None:
                    cancel_queued_button.configure(state="disabled")
                messagebox.showwarning("任务需要复核", "调度等待期间任务状态已变化；请查看队列和任务记录。", parent=self.root)
        except Exception as exc:
            self._active_launch_request = None
            if cancel_queued_button is not None:
                cancel_queued_button.configure(state="disabled")
            task = self.store.get_task(task_id)
            if task is not None and task["status"] == "running":
                self.task_service.mark_launch_unknown(task_id)
            elif task is not None and task["status"] in {"pending", "awaiting_authorization"}:
                self.task_service.fail_launch(task_id, "启动未能开始；失败状态已记录，不会自动重试。")
            task = self.store.get_task(task_id)
            result = {}
            if task is not None:
                try:
                    result = json.loads(str(task["result_json"] or "{}"))
                except (TypeError, ValueError, json.JSONDecodeError):
                    result = {}
            if result.get("outcome") == "unknown_needs_review":
                messagebox.showwarning(
                    "应用启动结果待复核", "启动结果未知。请人工检查目标应用；程序不会自动重试。",
                    parent=self.root,
                )
            else:
                messagebox.showerror("应用启动失败", safe_error_message("当前操作", exc), parent=self.root)
        else:
            self._active_launch_request = None
            if cancel_queued_button is not None:
                cancel_queued_button.configure(state="disabled")
            if execute_button is not None:
                execute_button.configure(text="预览并启动选中应用")
            task = self.store.get_task(task_id)
            if task is None or task["status"] not in {"completed", "failed"}:
                messagebox.showwarning(
                    "任务结果待复核", "后台结果未能确认；任务状态保留为待复核。", parent=self.root,
                )
            else:
                if not outcome.request_accepted:
                    messagebox.showwarning(
                        "启动未发起", "系统未接受应用启动请求；任务失败原因已保存。",
                        parent=self.root,
                    )
                else:
                    messagebox.showinfo(
                        "启动请求已记录",
                        "已向 Windows 发起启动请求。\n" +
                        ("初次观察已确认目标进程仍在运行，任务记为完成。" if outcome.process_confirmed_running
                         else "系统未确认目标进程仍在运行，任务记为未确认 / 失败；请检查应用和任务记录。"),
                        parent=self.root,
                    )
        self._task_future = None
        self._active_task_id = None
        if execute_button is not None:
            try:
                execute_button.configure(state="normal")
            except tk.TclError:
                pass
        self._refresh_skills_task_logs()
        self._request_scenario_advice("task_state_changed")

    def _refresh_skills_task_logs(self) -> None:
        window = self._skills_window
        if window is not None:
            try:
                if window.winfo_exists():
                    callback = self._skills_refresh_callback
                    if callable(callback):
                        callback()
            except tk.TclError:
                self._skills_window = None

    def _close_skills_window(self, window: tk.Toplevel) -> None:
        try:
            window.destroy()
        finally:
            if self._skills_window is window:
                self._skills_window = None
                self._skills_refresh_callback = None
                self._skills_navigation_callback = None

    def _open_simple_window(self, key: str) -> tuple[tk.Toplevel, bool]:
        window, created = reuse_or_create_window(
            self._simple_windows.get(key), lambda: tk.Toplevel(self.root),
        )
        if created:
            self._simple_windows[key] = window
            window.protocol("WM_DELETE_WINDOW", lambda: self._close_simple_window(key, window))
        return window, created

    def _close_simple_window(self, key: str, window: tk.Toplevel) -> None:
        try:
            window.destroy()
        except tk.TclError:
            pass
        finally:
            if self._simple_windows.get(key) is window:
                self._simple_windows.pop(key, None)

    def _style_device_native_widget(self, widget: tk.Widget) -> None:
        """Keep native Text/Listbox controls aligned with the current S1 palette."""
        palette = ui_palette(getattr(self, "ui_preferences", DEFAULT_PREFERENCES))
        options = dict(
            background=palette["surface"], foreground=palette["fg"],
            font=(font_family_for(widget), FONT_BODY_PT),
            selectbackground=palette["accent"], selectforeground=palette["accent_fg"],
            highlightbackground=palette["border"], highlightcolor=palette["focus"],
            highlightthickness=1, borderwidth=0, relief="flat",
        )
        if isinstance(widget, tk.Text):
            options.update(
                insertbackground=palette["fg"], padx=8, pady=5,
            )
        widget.configure(**options)

    def open_device_profile(self) -> None:
        window, created = self._open_simple_window("device_profile")
        if not created:
            return
        window.title("设备档案中心")
        window.geometry("900x700")
        window.transient(self.root)
        page_shell = ttk.Frame(window, style="SB.TFrame")
        page_shell.pack(fill="both", expand=True)
        page_canvas = tk.Canvas(
            page_shell, background=ui_palette(self.ui_preferences)["bg"],
            borderwidth=0, highlightthickness=0,
        )
        page_scroll = ttk.Scrollbar(page_shell, orient="vertical", command=page_canvas.yview)
        page_canvas.configure(yscrollcommand=page_scroll.set)
        page_canvas.pack(side="left", fill="both", expand=True)
        page_scroll.pack(side="right", fill="y")
        content = ttk.Frame(page_canvas, padding=12, style="SB.TFrame")
        content_item = page_canvas.create_window((0, 0), window=content, anchor="nw")
        content.bind(
            "<Configure>",
            lambda _event: page_canvas.configure(scrollregion=page_canvas.bbox("all")),
            add="+",
        )
        page_canvas.bind(
            "<Configure>",
            lambda event: page_canvas.itemconfigure(content_item, width=event.width),
            add="+",
        )

        def scroll_page(event: tk.Event) -> str:
            if event.delta:
                units = int(-event.delta / 120) or (-1 if event.delta > 0 else 1)
                page_canvas.yview_scroll(units, "units")
            return "break"

        def bind_page_scroll(widget: tk.Widget) -> None:
            if not isinstance(widget, (tk.Text, tk.Listbox, ttk.Combobox)):
                widget.bind("<MouseWheel>", scroll_page, add="+")
            for child in widget.winfo_children():
                bind_page_scroll(child)
        ttk.Label(
            content, text="设备档案中心", style="SB.PageTitle.TLabel",
        ).pack(anchor="w", pady=(0, 4))
        ttk.Label(
            content,
            text="自动采集值只在本机读取；人工补录会单独标记来源。档案记载的是检测时信息，不会改写实时采样。",
            wraplength=850, style="SB.Subtitle.TLabel",
        ).pack(anchor="w", pady=(0, 8))
        archive_panel = ttk.LabelFrame(
            content, text="设备信息与历史", style="SB.Card.TLabelframe", padding=8,
        )
        archive_panel.pack(fill="both", expand=True, pady=(0, 8))
        archive_body = ttk.Frame(archive_panel, style="SB.CardInner.TFrame")
        archive_body.pack(fill="both", expand=True)
        display = tk.Text(archive_body, height=8, wrap="word", state="disabled")
        self._style_device_native_widget(display)
        display.pack(side="left", fill="both", expand=True)
        display_scroll = ttk.Scrollbar(archive_body, orient="vertical", command=display.yview)
        display.configure(yscrollcommand=display_scroll.set)
        display_scroll.pack(side="right", fill="y")

        def render() -> None:
            lines = ["当前设备档案（每项均显示来源与记录时间）"]
            facts = self.store.latest_device_facts()
            automatic_history = [
                item for item in self.store.device_fact_history()
                if item["provenance"] == "automatic"
            ]
            if automatic_history:
                lines.append(
                    f"档案首次自动检测：{automatic_history[0]['recorded_at_utc']} UTC"
                )
            else:
                lines.append("档案首次自动检测：暂无自动硬件档案记录")
            if not facts:
                lines.append("暂无设备档案")
            for fact in facts:
                value = str(fact["fact_value"])
                if fact["fact_key"] == "physical_memory_bytes":
                    try:
                        value += f"（{int(value) / (1024 ** 3):.2f} GiB）"
                    except ValueError:
                        pass
                lines.extend((
                    f"\n{fact_label(str(fact['fact_key']))}：{value}",
                    f"  来源类型：{provenance_label(str(fact['provenance']))}",
                    f"  证据来源：{fact['evidence_source']}",
                    f"  检测 / 记录时间：{fact['recorded_at_utc']} UTC",
                ))
                if fact["notes"]:
                    lines.append(f"  说明：{fact['notes']}")
            history = self.store.device_fact_history()
            lines.append("\n档案变化记录（最近 100 项）")
            if not history:
                lines.append("暂无档案变化记录")
            for fact in history[-100:]:
                lines.append(
                    f"  {fact['recorded_at_utc']} UTC｜{fact_label(str(fact['fact_key']))}："
                    f"{fact['fact_value']}｜{provenance_label(str(fact['provenance']))}"
                )
            diagnostics = self.store.diagnostic_records(50)
            lines.append("\n人工补录的第三方诊断结果")
            if not diagnostics:
                lines.append("暂无记录")
            for record in diagnostics:
                lines.append(
                    f"  {record['occurred_at_utc']} UTC｜{record['provider']}：{record['result']} "
                    f"（来源：{record['evidence_source']}；可信程度：{_confidence_label(record['confidence'])}）"
                )
            display.configure(state="normal")
            display.delete("1.0", tk.END)
            display.insert("1.0", "\n".join(lines))
            display.configure(state="disabled")

        ttk.Button(
            content,
            text="重新读取当前可用硬件档案",
            command=lambda: self._refresh_profile(render),
        ).pack(anchor="w", pady=(6, 10))

        manual = ttk.LabelFrame(
            content, text="人工补录设备信息", style="SB.Card.TLabelframe", padding=8,
        )
        manual.pack(fill="x", pady=(0, 8))
        manual_key = tk.StringVar()
        manual_value = tk.StringVar()
        manual_source = tk.StringVar(value="用户人工记录")
        manual_confidence = tk.StringVar()
        manual_note = tk.StringVar()
        for field_index, (label, variable, width) in enumerate((
            ("项目名称", manual_key, 18), ("项目值", manual_value, 28),
            ("证据来源", manual_source, 22), ("可信程度 0–1（可留空）", manual_confidence, 12),
        )):
            row = (field_index // 2) * 2
            column = (field_index % 2) * 2
            ttk.Label(manual, text=label).grid(row=row, column=column, columnspan=2, sticky="w", padx=3)
            ttk.Entry(manual, textvariable=variable, width=width).grid(
                row=row + 1, column=column, columnspan=2, sticky="ew", padx=3, pady=(0, 4)
            )
        manual.grid_columnconfigure(1, weight=1)
        manual.grid_columnconfigure(3, weight=1)
        ttk.Label(manual, text="补充说明").grid(row=4, column=0, sticky="w", padx=3)
        ttk.Entry(manual, textvariable=manual_note).grid(
            row=5, column=0, columnspan=4, sticky="ew", padx=3
        )

        def save_manual_fact() -> None:
            key = manual_key.get().strip()
            if not key:
                messagebox.showerror("设备档案", "请填写项目名称。", parent=window)
                return
            try:
                confidence = _parse_optional_confidence(manual_confidence.get())
                self.profile.add_manual_fact(
                    f"manual:{key}", manual_value.get(), manual_source.get(),
                    manual_note.get(), confidence,
                )
            except (ValueError, sqlite3.Error) as exc:
                messagebox.showerror("设备档案", safe_error_message("当前操作", exc), parent=window)
                return
            manual_key.set("")
            manual_value.set("")
            manual_note.set("")
            render()

        ttk.Button(manual, text="保存人工档案", command=save_manual_fact).grid(
            row=6, column=0, sticky="w", padx=3, pady=(5, 0)
        )

        diagnostic = ttk.LabelFrame(
            content, text="补录第三方诊断结果", style="SB.Card.TLabelframe", padding=8,
        )
        diagnostic.pack(fill="x")
        provider = tk.StringVar()
        source = tk.StringVar()
        confidence_text = tk.StringVar()
        diagnostic_case_choices = ["不关联健康记录"] + [
            f"{case['id']}｜{case['title']}" for case in self.store.health_cases()
        ]
        diagnostic_case = tk.StringVar(value=diagnostic_case_choices[0])
        result_body = ttk.Frame(diagnostic, style="SB.CardInner.TFrame")
        result_text = tk.Text(result_body, height=3, wrap="word")
        self._style_device_native_widget(result_text)
        for column, (label, variable, width) in enumerate((
            ("机构 / 工具", provider, 28), ("证据来源", source, 32),
            ("可信程度 0–1（可留空）", confidence_text, 16),
        )):
            ttk.Label(diagnostic, text=label).grid(row=0, column=column, sticky="w", padx=3)
            ttk.Entry(diagnostic, textvariable=variable, width=width).grid(
                row=1, column=column, sticky="ew", padx=3, pady=(0, 5)
            )
        ttk.Label(diagnostic, text="关联健康记录（可选）").grid(row=0, column=3, sticky="w", padx=3)
        ttk.Combobox(
            diagnostic, textvariable=diagnostic_case, values=diagnostic_case_choices,
            state="readonly", width=28,
        ).grid(row=1, column=3, sticky="ew", padx=3, pady=(0, 5))
        ttk.Label(diagnostic, text="诊断内容").grid(row=2, column=0, sticky="nw", padx=3)
        result_body.grid(row=2, column=1, columnspan=3, sticky="nsew", padx=3)
        result_text.pack(side="left", fill="both", expand=True)
        result_scroll = ttk.Scrollbar(result_body, orient="vertical", command=result_text.yview)
        result_text.configure(yscrollcommand=result_scroll.set)
        result_scroll.pack(side="right", fill="y")
        diagnostic.grid_columnconfigure(1, weight=1)

        def save_diagnostic() -> None:
            try:
                confidence = _parse_optional_confidence(confidence_text.get())
                selected_case = diagnostic_case.get()
                health_case_id = (
                    int(selected_case.split("｜", 1)[0])
                    if selected_case != "不关联健康记录"
                    else None
                )
                self.store.add_diagnostic_record(
                    provider.get(), result_text.get("1.0", "end-1c"),
                    evidence_source=source.get() or provider.get(), confidence=confidence,
                    health_case_id=health_case_id,
                )
            except (ValueError, sqlite3.Error) as exc:
                messagebox.showerror("第三方诊断记录", safe_error_message("当前操作", exc), parent=window)
                return
            result_text.delete("1.0", tk.END)
            render()

        ttk.Button(diagnostic, text="保存诊断结果", command=save_diagnostic).grid(
            row=3, column=0, sticky="w", padx=3, pady=(5, 0)
        )
        render()
        bind_page_scroll(content)

    def _refresh_profile(self, render: object) -> None:
        try:
            self.profile.refresh_automatic_facts()
        except (OSError, sqlite3.Error, ValueError) as exc:
            messagebox.showerror("设备档案", safe_error_message("设备信息读取", exc), parent=self.root)
        if callable(render):
            render()

    def open_trends(self) -> None:
        window, created = self._open_simple_window("device_trends")
        if not created:
            return
        window.title("历史趋势分析")
        window.geometry("900x680")
        window.transient(self.root)
        frame = ttk.Frame(window, padding=12)
        frame.pack(fill="both", expand=True)
        ttk.Label(
            frame, text="历史趋势分析", style="SB.PageTitle.TLabel",
        ).pack(anchor="w", pady=(0, 4))
        ttk.Label(
            frame,
            text="汇总只描述数据库中实际记录的数据；缺失和采样空档会单独说明，不作预测。",
            wraplength=850, style="SB.Subtitle.TLabel",
        ).pack(anchor="w", pady=(0, 8))
        status_var = tk.StringVar(value="正在读取本机已保存的趋势记录…")
        status_card = ttk.LabelFrame(
            frame, text="数据状态", padding=8, style="SB.Card.TLabelframe",
        )
        status_card.pack(fill="x", pady=(0, 8))
        ttk.Label(
            status_card, textvariable=status_var, style="SB.Subtitle.TLabel",
            wraplength=820, justify="left",
        ).pack(anchor="w")
        text_panel = ttk.LabelFrame(
            frame, text="历史趋势摘要", style="SB.Card.TLabelframe", padding=8,
        )
        text_panel.pack(fill="both", expand=True)
        text_body = ttk.Frame(text_panel, style="SB.CardInner.TFrame")
        text_body.pack(fill="both", expand=True)
        text = tk.Text(text_body, wrap="word", state="disabled", height=12)
        self._style_device_native_widget(text)
        y_scroll = ttk.Scrollbar(text_body, orient="vertical", command=text.yview)
        text.configure(yscrollcommand=y_scroll.set)
        text.pack(side="left", fill="both", expand=True)
        y_scroll.pack(side="right", fill="y")

        def refresh() -> None:
            summary = self.trends.summarize()
            sample_count = int(summary.get("sample_count", 0) or 0)
            if sample_count <= 0:
                status_var.set("暂无有效采样；CPU、频率、内存和供电趋势暂不可计算。")
                lines = [
                    "暂无设备采样记录。开始本机监测并保存样本后，才会显示指标趋势。",
                    "本页不会用 0 代替缺失数据。",
                ]
                event_count = int(summary.get("event_count", 0) or 0)
                unresolved_count = len(summary.get("unresolved_cases", ()) or ())
                if event_count:
                    lines.append(f"已保存的本地候选异常事件：{event_count} 条。")
                if unresolved_count:
                    lines.append(f"尚有待处理或观察的健康记录：{unresolved_count} 条。")
                content = "\n\n".join(lines)
            else:
                status_var.set(
                    f"已读取 {sample_count} 条本机采样；以下汇总仅基于有效历史记录。"
                )
                content = self.trends.format_text(summary)
            text.configure(state="normal")
            text.delete("1.0", tk.END)
            text.insert("1.0", content)
            text.configure(state="disabled")

        ttk.Button(
            frame, text="刷新趋势", style="SB.Primary.TButton", command=refresh,
        ).pack(anchor="w", pady=(8, 0))
        refresh()

    def open_health_records(self) -> None:
        window, created = self._open_simple_window("health_records")
        if not created:
            return
        window.title("故障与健康记录")
        window.geometry("900x650")
        window.transient(self.root)
        frame = ttk.Frame(window, padding=12)
        frame.pack(fill="both", expand=True)
        ttk.Label(
            frame, text="故障与健康记录", style="SB.PageTitle.TLabel",
        ).pack(anchor="w", pady=(0, 4))
        ttk.Label(
            frame,
            text="本地候选异常会按规则类别关联；人工记录可补充排查过程与待确认问题。",
            style="SB.Subtitle.TLabel",
        ).pack(anchor="w", pady=(0, 8))
        panes = ttk.Panedwindow(frame, orient="horizontal")
        left = ttk.LabelFrame(
            panes, text="记录列表", style="SB.Card.TLabelframe", padding=6,
        )
        right = ttk.LabelFrame(
            panes, text="记录详情", style="SB.Card.TLabelframe", padding=6,
        )
        panes.add(left, weight=1)
        panes.add(right, weight=3)
        list_body = ttk.Frame(left, style="SB.CardInner.TFrame")
        list_body.pack(fill="both", expand=True)
        case_list = tk.Listbox(list_body, activestyle="none", exportselection=False)
        self._style_device_native_widget(case_list)
        case_list.grid(row=0, column=0, sticky="nsew")
        case_y_scroll = ttk.Scrollbar(list_body, orient="vertical", command=case_list.yview)
        case_x_scroll = ttk.Scrollbar(list_body, orient="horizontal", command=case_list.xview)
        case_list.configure(yscrollcommand=case_y_scroll.set, xscrollcommand=case_x_scroll.set)
        case_y_scroll.grid(row=0, column=1, sticky="ns")
        case_x_scroll.grid(row=1, column=0, sticky="ew")
        list_body.grid_rowconfigure(0, weight=1)
        list_body.grid_columnconfigure(0, weight=1)
        detail_body = ttk.Frame(right, style="SB.CardInner.TFrame")
        detail_body.pack(fill="both", expand=True)
        detail = tk.Text(detail_body, wrap="word", state="disabled")
        self._style_device_native_widget(detail)
        detail.pack(side="left", fill="both", expand=True)
        detail_scroll = ttk.Scrollbar(detail_body, orient="vertical", command=detail.yview)
        detail.configure(yscrollcommand=detail_scroll.set)
        detail_scroll.pack(side="right", fill="y")
        buttons = ttk.Frame(frame, style="SB.TFrame")
        buttons.pack(side="bottom", fill="x", pady=(8, 0))
        button_rows = [ttk.Frame(buttons, style="SB.TFrame") for _ in range(2)]
        for row_index, button_row in enumerate(button_rows):
            button_row.pack(fill="x", pady=(0, 4 if row_index == 0 else 0))
        case_ids: list[int] = []

        rendered_case_id: int | None = None

        def render_detail() -> None:
            nonlocal rendered_case_id
            selection = case_list.curselection()
            if not selection:
                return
            case_id = case_ids[selection[0]]
            detail_scroll_position = detail.yview()[0] if rendered_case_id == case_id else 0.0
            case = next((item for item in self.store.health_cases() if int(item["id"]) == case_id), None)
            if case is None:
                return
            status = {"open": "待处理", "monitoring": "观察中", "resolved": "已解决"}.get(
                str(case["status"]), str(case["status"])
            )
            lines = [
                f"{case['title']}（{status}）",
                f"类别：{case['category']}；关联发生次数：{case['occurrence_count']}",
                f"来源类型：{provenance_label(str(case['provenance']))}",
                f"证据来源：{case['evidence_source']}；可信程度：{_confidence_label(case['confidence'])}",
                f"首次记录：{case['created_at_utc']} UTC；最近更新：{case['updated_at_utc']} UTC",
                f"说明：{case['details'] or '无'}",
                "\n关联事件：",
            ]
            occurrences = self.store.case_occurrences(case_id)
            lines.extend(
                f"  {item['occurred_at_utc']} UTC｜{item['evidence_source']}"
                for item in occurrences
            )
            if not occurrences:
                lines.append("  暂无自动关联事件")
            lines.append("\n处理记录 / 待确认事项：")
            notes = self.store.health_notes(case_id)
            note_names = {"observation": "观察", "action": "处理动作", "result": "处理结果", "question": "待确认问题"}
            for note in notes:
                kind = str(note["note_kind"])
                note_state = (
                    f"｜{'已确认' if note['resolved_at_utc'] is not None else '待确认'}"
                    if kind == "question" else ""
                )
                lines.append(
                    f"  [#{note['id']} {note_names.get(kind, kind)}{note_state}] "
                    f"{note['created_at_utc']} UTC｜{note['content']}"
                )
            if not notes:
                lines.append("  暂无")
            linked_diagnostics = [
                item for item in self.store.diagnostic_records()
                if item["health_case_id"] == case_id
            ]
            lines.append("\n关联的第三方诊断：")
            lines.extend(f"  {item['provider']}｜{item['result']}" for item in linked_diagnostics)
            if not linked_diagnostics:
                lines.append("  暂无")
            detail.configure(state="normal")
            detail.delete("1.0", tk.END)
            detail.insert("1.0", "\n".join(lines))
            detail.configure(state="disabled")
            detail.yview_moveto(detail_scroll_position)
            rendered_case_id = case_id

        def refresh_cases(select_id: int | None = None) -> None:
            previous_selection = case_list.curselection()
            previous_case_id = case_ids[previous_selection[0]] if previous_selection else None
            previous_index = previous_selection[0] if previous_selection else 0
            previous_y = case_list.yview()
            previous_x = case_list.xview()
            case_list.delete(0, tk.END)
            case_ids.clear()
            for case in self.store.health_cases():
                case_ids.append(int(case["id"]))
                status = {"open": "待处理", "monitoring": "观察中", "resolved": "已解决"}.get(
                    str(case["status"]), str(case["status"])
                )
                case_list.insert(
                    tk.END,
                    f"{case['title']}｜{status}｜关联 {case['occurrence_count']} 次",
                )
            if case_ids:
                target_id = select_id if select_id is not None else previous_case_id
                index = case_ids.index(target_id) if target_id in case_ids else min(previous_index, len(case_ids) - 1)
                case_list.selection_set(index)
                case_list.activate(index)
                if select_id is not None:
                    case_list.see(index)
                else:
                    case_list.yview_moveto(previous_y[0])
                    case_list.xview_moveto(previous_x[0])
                render_detail()
            else:
                detail.configure(state="normal")
                detail.delete("1.0", tk.END)
                detail.insert("1.0", "暂无故障或健康记录")
                detail.configure(state="disabled")

        case_list.bind("<<ListboxSelect>>", lambda _event: render_detail())
        def new_case() -> None:
            title = simpledialog.askstring("新建健康记录", "记录标题：", parent=window)
            if not title or not title.strip():
                return
            category = simpledialog.askstring(
                "新建健康记录", "类别 / 关联键（例如 battery_health）：", parent=window
            )
            if not category or not category.strip():
                return
            try:
                case_id = self.store.create_health_case(
                    title.strip(), category.strip(), provenance="manual",
                    evidence_source="用户人工记录",
                )
            except (ValueError, sqlite3.Error) as exc:
                messagebox.showerror("故障记录", safe_error_message("当前操作", exc), parent=window)
                return
            refresh_cases(case_id)

        def add_note(note_kind: str) -> None:
            selection = case_list.curselection()
            if not selection:
                messagebox.showinfo("故障记录", "请先选择一条记录。", parent=window)
                return
            case_id = case_ids[selection[0]]
            prompt = {
                "question": "待确认问题：",
                "action": "处理动作：",
                "observation": "观察内容：",
                "result": "处理结果：",
            }[note_kind]
            content = simpledialog.askstring("添加记录", prompt, parent=window)
            if not content or not content.strip():
                return
            try:
                self.store.add_health_note(case_id, note_kind, content.strip())
            except (ValueError, sqlite3.Error) as exc:
                messagebox.showerror("故障记录", safe_error_message("当前操作", exc), parent=window)
                return
            refresh_cases(case_id)

        def resolve_case() -> None:
            selection = case_list.curselection()
            if not selection:
                return
            case_id = case_ids[selection[0]]
            try:
                self.store.resolve_health_case(case_id)
            except (ValueError, sqlite3.Error) as exc:
                messagebox.showerror("故障记录", safe_error_message("当前操作", exc), parent=window)
                return
            refresh_cases(case_id)

        def confirm_question() -> None:
            selection = case_list.curselection()
            if not selection:
                messagebox.showinfo("故障记录", "请先选择一条记录。", parent=window)
                return
            case_id = case_ids[selection[0]]
            pending = [
                note for note in self.store.health_notes(case_id)
                if note["note_kind"] == "question" and note["resolved_at_utc"] is None
            ]
            if not pending:
                messagebox.showinfo("故障记录", "当前记录没有待确认问题。", parent=window)
                return

            dialog = tk.Toplevel(window)
            dialog.title("确认问题")
            dialog.transient(window)
            dialog.geometry("540x300")
            ttk.Label(dialog, text="选择已得到回答的问题：").pack(anchor="w", padx=12, pady=(12, 4))
            question_list = tk.Listbox(dialog, activestyle="none")
            question_list.pack(fill="both", expand=True, padx=12, pady=4)
            pending_ids: list[int] = []
            for note in pending:
                pending_ids.append(int(note["id"]))
                question_list.insert(tk.END, f"#{note['id']}｜{note['content']}")
            question_list.selection_set(0)

            def mark_confirmed() -> None:
                chosen = question_list.curselection()
                if not chosen:
                    messagebox.showinfo("确认问题", "请先选择一个问题。", parent=dialog)
                    return
                try:
                    self.store.resolve_health_note(pending_ids[chosen[0]])
                except (ValueError, sqlite3.Error) as exc:
                    messagebox.showerror("确认问题", safe_error_message("当前操作", exc), parent=dialog)
                    return
                dialog.destroy()
                refresh_cases(case_id)

            dialog_buttons = ttk.Frame(dialog, padding=(12, 4, 12, 12))
            dialog_buttons.pack(fill="x")
            ttk.Button(dialog_buttons, text="标记为已确认", command=mark_confirmed).pack(side="left")
            ttk.Button(dialog_buttons, text="取消", command=dialog.destroy).pack(side="left", padx=(8, 0))
            dialog.grab_set()

        for index, (label, command) in enumerate((
            ("新建人工记录", new_case),
            ("添加处理动作", lambda: add_note("action")),
            ("添加观察记录", lambda: add_note("observation")),
            ("添加处理结果", lambda: add_note("result")),
            ("添加待确认问题", lambda: add_note("question")),
            ("确认单个问题", confirm_question),
            ("标记为已解决", resolve_case),
            ("刷新", refresh_cases),
        )):
            style = "SB.Primary.TButton" if label == "新建人工记录" else "SB.TButton"
            ttk.Button(button_rows[index // 4], text=label, style=style, command=command).pack(
                side="left", padx=(0, 6),
            )
        panes.pack(fill="both", expand=True)
        refresh_cases()

    def generate_report(self) -> None:
        timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        path = filedialog.asksaveasfilename(
            parent=self.root,
            title="保存本地健康报告",
            initialdir=str(self.data_dir),
            initialfile=f"SuperBrain-health-{timestamp}.html",
            defaultextension=".html",
            filetypes=(("HTML 报告", "*.html"), ("所有文件", "*.*")),
        )
        if not path:
            return
        try:
            destination = write_html_report(
                Path(path), self.store, sample_interval_seconds=self.config.sample_interval_seconds
            )
        except (OSError, sqlite3.Error, ValueError) as exc:
            messagebox.showerror("健康报告", safe_error_message("报告生成", exc), parent=self.root)
            return
        messagebox.showinfo("健康报告", f"离线 HTML 报告已保存：\n{destination}", parent=self.root)

    def close(self) -> None:
        if self._closing:
            return
        automation_window = getattr(self, "_automation_window", None)
        confirm_workspace_close = getattr(automation_window, "confirm_close_for_app", None)
        if callable(confirm_workspace_close):
            try:
                if not confirm_workspace_close():
                    return
            except Exception as exc:
                messagebox.showerror(
                    "工作空间尚未关闭",
                    safe_error_message("关闭工作空间窗口", exc, uncertain=True),
                    parent=self.root,
                )
                return
        pending_request = self._active_launch_request
        if pending_request is not None:
            queued_task = self.store.get_task(pending_request.authorization.task_id)
            if (queued_task is not None and queued_task["status"] == "pending"
                    and queued_task["execution_attempted_at_utc"] is None):
                # A volatile one-shot confirmation cannot resume across process
                # exit. Closing cancels only this still-unstarted request.
                try:
                    self.task_service.cancel_task(pending_request.authorization.task_id)
                    self._active_launch_request = None
                except (ValueError, PermissionError, sqlite3.Error):
                    pass
        self._closing = True
        unsubscribe = self._scenario_target_change_unsubscribe
        self._scenario_target_change_unsubscribe = None
        if unsubscribe is not None:
            unsubscribe()
        if self._scenario_advice_event is not None:
            self._scenario_advice_event.set()
        if self._scenario_advice_future is not None:
            self._scenario_advice_future.cancel()
        if self._scenario_advice_validation_future is not None:
            self._scenario_advice_validation_future.cancel()
        self._scenario_advice_validation_pending = None
        for timer_id in (self._scenario_advice_poll_id, self._scenario_advice_debounce_id):
            if timer_id is not None:
                try:
                    self.root.after_cancel(timer_id)
                except tk.TclError:
                    pass
        self._scenario_advice_poll_id = None
        self._scenario_advice_debounce_id = None
        if self._scenario_window is not None:
            try:
                self._scenario_window.close()
            except Exception:
                pass
            self._scenario_window = None
            self._scenario_service = None
        if self._proactive_window is not None:
            try:
                self._proactive_window.close()
            except Exception:
                pass
            self._proactive_window = None
        if self._quick_command_window is not None:
            try:
                self._quick_command_window.close()
            except Exception:
                pass
            self._quick_command_window = None
            self._quick_command_service = None
        if self._quick_control_panel is not None:
            try:
                self._quick_control_panel.close()
            except Exception:
                pass
            self._quick_control_panel = None
        if self._navigation_window is not None:
            try:
                self._navigation_window.close()
            except Exception:
                pass
            self._navigation_window = None
        if self._settings_window is not None:
            try:
                self._settings_window.close()
            except Exception:
                pass
            self._settings_window = None
        if self._window_center is not None:
            try:
                self._window_center.close_from_app()
            except Exception:
                pass
            self._window_center = None
        if self._diagnostics_window is not None:
            try:
                self._diagnostics_window.close()
            except Exception:
                pass
            self._diagnostics_window = None
        if self._personal_knowledge_window is not None:
            try:
                self._personal_knowledge_window.close_from_app()
            except Exception:
                pass
            self._personal_knowledge_window = None
        if self._personal_skill_window is not None:
            try:
                self._personal_skill_window.close()
            except Exception:
                pass
            self._personal_skill_window = None
        if self._insight_window is not None:
            try:
                self._insight_window.close()
            except Exception:
                pass
            self._insight_window = None
        if self._coordination_window is not None:
            try:
                self._coordination_window.close()
            except Exception:
                pass
            self._coordination_window = None
        if self._automation_window is not None:
            try:
                self._automation_window.close_from_app()
            except Exception as exc:
                messagebox.showerror("工作空间与剪贴板", safe_error_message("关闭功能窗口", exc, uncertain=True), parent=self.root)
            self._automation_window = None
        if self._automation_rules_window is not None:
            try:
                self._automation_rules_window.close_from_app()
            except Exception as exc:
                messagebox.showerror("自动化规则", safe_error_message("关闭规则窗口", exc, uncertain=True), parent=self.root)
            self._automation_rules_window = None
        if self._workflow_window is not None:
            try:
                self._workflow_window.close()
            except Exception as exc:
                messagebox.showerror("本地工作流", safe_error_message("关闭工作流窗口", exc, uncertain=True), parent=self.root)
            self._workflow_window = None
        if self._file_workspace is not None:
            try:
                self._file_workspace.close_from_app()
            except Exception as exc:
                messagebox.showerror("本地文件任务", safe_error_message("关闭文件任务窗口", exc, uncertain=True), parent=self.root)
            self._file_workspace = None
        for key, window in tuple(self._simple_windows.items()):
            self._close_simple_window(key, window)
        self._diagnostics_service = None
        self.window_switch_service = None
        if self.after_id is not None:
            try:
                self.root.after_cancel(self.after_id)
            except tk.TclError:
                pass
            self.after_id = None
        if self._task_poll_id is not None:
            try:
                self.root.after_cancel(self._task_poll_id)
            except tk.TclError:
                pass
            self._task_poll_id = None
        # Stop monitor writes, but retain its SQLite connection until every
        # accepted worker has completed its own durable audit operation.
        try:
            self.controller.pause()
        except Exception as exc:
            messagebox.showerror("掌灯", safe_error_message("暂停监测", exc, uncertain=True), parent=self.root)
        self.automation_runtime.stop()
        self.root.title(f"{WINDOW_TITLE}｜正在完成已授权任务并保存记录")
        self._disable_widget_tree(self.root)
        # Previously approved tasks are allowed to finish once. User cancellation
        # already marks workspace/file runs and stops their unstarted items.
        self._task_executor.shutdown(wait=False, cancel_futures=False)
        self._schedule_shutdown_check()

    @staticmethod
    def _disable_widget_tree(widget: tk.Misc) -> None:
        try:
            widget.configure(state="disabled")
        except (tk.TclError, TypeError):
            pass
        try:
            children = widget.winfo_children()
        except tk.TclError:
            children = []
        for child in children:
            SuperBrainApp._disable_widget_tree(child)

    def _schedule_shutdown_check(self) -> None:
        if self._shutdown_poll_id is None:
            self._shutdown_poll_id = self.root.after(50, self._finish_shutdown_when_idle)

    def _finish_shutdown_when_idle(self) -> None:
        self._shutdown_poll_id = None
        with self._pending_futures_lock:
            pending = bool(self._pending_futures)
        if pending or self.automation_runtime.is_alive:
            self._schedule_shutdown_check()
            return
        try:
            self.controller.close()
        except Exception as exc:
            try:
                messagebox.showerror("掌灯", safe_error_message("保存本地记录", exc, uncertain=True), parent=self.root)
            except tk.TclError:
                pass
        finally:
            self.root.destroy()


def _percent(value: float | None) -> str:
    return f"{value:.1f}%" if value is not None else "数据不可用"


def _frequency(value: float | None) -> str:
    return f"{value:.2f} GHz" if value is not None else "数据不可用"


def _power_label(value: str) -> str:
    return {"plugged_in": "已插电", "unplugged": "未插电", "unknown": "未知 / 数据不可用"}[value]


def _local_time(value: str | None) -> str:
    if not value:
        return "未知"
    try:
        return datetime.fromisoformat(value).astimezone().strftime("%Y-%m-%d %H:%M:%S")
    except ValueError:
        return value


def _parse_optional_confidence(value: str) -> float | None:
    if not value.strip():
        return None
    try:
        confidence = float(value.strip())
    except ValueError as exc:
        raise ValueError("可信程度请填写 0 至 1 的数字，或留空") from exc
    if not 0.0 <= confidence <= 1.0:
        raise ValueError("可信程度必须在 0 至 1 之间")
    return confidence


def _confidence_label(value: object) -> str:
    return "未量化 / 未校准" if value is None else f"{float(value):.2f}（人工填写）"


_SKILL_PERMISSION_LABELS = {
    "application.launch": "启动已登记的应用",
    "filesystem.search": "在已授权目录搜索文件名和基础信息，不读取正文",
    "filesystem.rename": "按已确认的计划重命名已授权目录中的文件",
    "workspace.launch": "按已确认的计划启动工作空间",
    "filesystem.open_directory": "打开单独授权的本地目录",
    "clipboard.transform_text": "在预览和确认后处理当前剪贴板文本",
    "automation.rules": "管理本地自动化规则",
    "workflow.execute": "运行本地工作流；审批步骤仍需逐次确认",
    "desktop.window.activate": "切换到本次确认的运行窗口",
}


_SKILL_USER_COPY = {
    "app.launch": ("打开已登记应用", "启动你已登记并授权的 Windows 应用。"),
    "file.search": (
        "搜索本地文件",
        "在你明确授权的文件夹中查找文件，不读取文件内容或建立常驻索引。",
    ),
    "file.rename": (
        "调整文件名称",
        "先查看改名计划，再逐项调整已授权文件夹中的普通文件名称。",
    ),
    "workspace.launch": (
        "打开工作空间",
        "按你预览并确认的顺序，打开所选应用和文件夹。",
    ),
    "filesystem.open_directory": (
        "打开已授权文件夹",
        "打开你单独授权的本地文件夹。",
    ),
    "clipboard.transform_text": (
        "整理剪贴板文字",
        "主动读取纯文本，先预览整理结果，经你确认后写回当前剪贴板。",
    ),
    "automation.rules": (
        "管理自动化规则",
        "按你明确设置的本地规则生成提醒、诊断摘要或待你确认的操作请求。",
    ),
    "workflow.engine": (
        "我的工作流程",
        "按保存的步骤使用内置功能；需要审批时会暂停，等你确认。",
    ),
    "desktop.window.switch": (
        "切换已打开窗口",
        "列出可切换的已打开窗口，并在你每次确认后切换到所选窗口。",
    ),
}


def _skill_user_copy(manifest) -> tuple[str, str]:
    return _SKILL_USER_COPY.get(
        manifest.skill_id,
        ("其他内置功能", "具体用途请查看高级技术记录。"),
    )


def _skill_list_label(manifest, enabled: bool) -> str:
    name, _purpose = _skill_user_copy(manifest)
    return f"{name}｜{'已启用' if enabled else '已停用'}"


def _skill_detail_text(manifest, enabled: bool, *, advanced: bool = False) -> str:
    permissions = tuple(str(item) for item in manifest.permissions)
    permission_labels = [
        _SKILL_PERMISSION_LABELS.get(item, "其他已登记权限（详见技术记录）")
        for item in permissions
    ]
    permission_summary = (
        "；".join(dict.fromkeys(permission_labels))
        if permission_labels else "无需额外权限"
    )
    network_declared = bool(
        manifest.requires_network
        or any(item == "network" or item.startswith("network.") for item in permissions)
    )
    network_summary = (
        "此功能声明包含联网能力；当前仅允许本机功能，联网操作会被拒绝。"
        if network_declared else "掌灯不会通过此功能连接网络。"
    )
    display_name, display_purpose = _skill_user_copy(manifest)
    lines = [
        f"功能：{display_name}",
        f"用途：{display_purpose}",
        f"当前状态：{'已启用' if enabled else '已停用'}",
        f"权限范围：{permission_summary}",
        f"联网限制：{network_summary}",
    ]
    if advanced:
        lines.extend((
            f"原始功能名称：{manifest.name}",
            f"原始用途说明：{manifest.purpose}",
            f"技能编号：{manifest.skill_id}",
            f"版本：{manifest.version}",
            f"完整权限标识：{', '.join(permissions) or '无'}",
            f"联网声明：{'需要联网' if network_declared else '不需要联网'}",
            f"调度属性：{'必要' if manifest.essential else '非必要'}；"
            f"{'高资源消耗' if manifest.high_resource else '未标记为高资源消耗'}",
            "来源：随程序提供的固定功能；不会从外部目录导入或执行代码。",
        ))
    return "\n".join(lines)


def _task_status_label(value: str) -> str:
    return task_state_label(value)


def _device_status_label(snapshot: DeviceHealthSnapshot) -> str:
    if snapshot.state == "severe":
        return f"疑似严重异常已由有效样本与既有规则共同确认；{snapshot.reason}"
    if snapshot.state == "normal":
        age = "未知" if snapshot.age_seconds is None else f"{snapshot.age_seconds:.1f} 秒前"
        return f"有效监测样本（{age}），没有进行中的严重异常规则"
    return f"未知 / 数据不可用；{snapshot.reason}"


def _task_result_summary(status: str, skill_id: str, value: object) -> str:
    if skill_id == "app.launch" and value:
        try:
            result = json.loads(str(value))
        except (TypeError, json.JSONDecodeError):
            result = {}
        if isinstance(result, dict):
            request_state = result.get("launch_request")
            if request_state == "submitted":
                if result.get("process_confirmed_running"):
                    return "启动请求已提交；首次观察时进程仍在运行。"
                return "启动请求已提交；尚未确认进程是否仍在运行。"
            if request_state == "unknown":
                return "启动结果未知；请检查目标应用，掌灯不会自动重试。"
    if status == "completed":
        return "任务处理已结束；请按记录中的目标核对具体结果。"
    if status == "failed":
        return "本次操作未能完成；具体原因可在详细记录中查看。"
    if status in {"unknown", "needs_review"}:
        return "结果尚未确认；请核对记录后再决定下一步。"
    return "尚无完成结果。"


def _pretty_task_result(value: object) -> str:
    if not value:
        return "尚无执行结果"
    try:
        result = json.loads(str(value))
    except (TypeError, json.JSONDecodeError):
        return str(value)
    if not isinstance(result, dict):
        return str(result)
    request_state = result.get("launch_request")
    if request_state == "submitted":
        started = "已向系统发起启动请求"
    elif request_state == "unknown":
        started = "程序异常退出，启动请求状态未知"
    else:
        started = "未发起启动请求"
    process = "初次观察确认进程仍在运行" if result.get("process_confirmed_running") else "未确认进程仍在运行"
    detail = str(result.get("detail", ""))
    return f"{started}；{process}。{detail}".strip()


def main() -> None:
    parser = argparse.ArgumentParser(
        description=f"{PRODUCT_NAME} {VERSION_LABEL}｜本地离线监测与授权任务执行",
    )
    parser.add_argument(
        "--version", action="version", version=f"{PRODUCT_NAME} {VERSION_LABEL}",
    )
    parser.parse_args()
    if sys.platform != "win32":
        sys.stderr.write(f"{PRODUCT_NAME} {VERSION_LABEL} 仅支持 Windows；当前平台不会启动监测界面。\n")
        raise SystemExit(2)
    instance_guard = SingleInstanceGuard(INSTANCE_MUTEX_NAME)
    store: LocalStore | None = None
    try:
        if not instance_guard.acquire():
            _show_instance_conflict()
            raise SystemExit(3)
        data_dir = default_data_dir()
        config = load_config(data_dir)
        store = open_monitor_store(data_dir / "super-brain.sqlite3", instance_guard)
        root = tk.Tk()
        SuperBrainApp(root, data_dir, config, store)
        store = None  # The application owns and closes it from this point.
        root.mainloop()
    except (OSError, ValueError, RuntimeError, sqlite3.Error, tk.TclError) as exc:
        try:
            messagebox.showerror("掌灯无法启动", safe_error_message("程序启动", exc))
        except tk.TclError:
            sys.stderr.write(f"掌灯无法启动：{exc}\n")
        raise SystemExit(1) from exc
    finally:
        try:
            if store is not None:
                store.close()
        finally:
            instance_guard.release()


def _show_instance_conflict() -> None:
    root: tk.Tk | None = None
    try:
        root = tk.Tk()
        root.withdraw()
        messagebox.showwarning(
            "掌灯已在运行",
            "当前 Windows 会话中已有一个掌灯实例。请切换到现有窗口。",
            parent=root,
        )
    except tk.TclError:
        sys.stderr.write("掌灯已在当前 Windows 会话中运行。\n")
    finally:
        if root is not None:
            try:
                root.destroy()
            except tk.TclError:
                pass


if __name__ == "__main__":
    main()


