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
from .single_instance import SingleInstanceGuard
from .storage import LocalStore
from .ui_preferences import (
    DEFAULT_PREFERENCES, UIPreferences, apply_preferences, load_preferences,
    preferences_path, save_preferences,
)
from .tasking import (
    ApplicationLaunchRequest,
    TaskPreview,
    TaskService,
    execute_application_launch_and_audit,
)
from .trends import TrendAnalyzer
from .window_lifecycle import raise_if_open, reuse_or_create_window

INSTANCE_MUTEX_NAME = r"Local\SuperBrain.V01.SingleInstance"


def responsive_main_window_geometry(screen_width: int, screen_height: int) -> tuple[str, tuple[int, int]]:
    """Return a centered main-window geometry that fits Tk's current screen coordinates."""
    width_px = max(1, int(screen_width))
    height_px = max(1, int(screen_height))
    width = min(1220, max(320, width_px - 48))
    height = min(790, max(320, height_px - 96))
    min_width = min(820, width)
    min_height = min(520, height)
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
    toggle_button = ttk.Button(controls, text="开始监测", command=toggle_callback)
    toggle_button.pack(side="left", fill="x", expand=True)
    ttk.Button(controls, text="退出", command=close_callback).pack(
        side="left", fill="x", expand=True, padx=(6, 0),
    )
    return toggle_button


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
        self._local_ai_window = None
        self._local_ai_service = None
        self._ai_core_window = None
        self._ai_core_service = None
        self._ai_core_workers: set[threading.Thread] = set()
        self._ai_core_workers_lock = threading.Lock()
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
        self._brand_logo = apply_brand(self.root, theme=self.ui_preferences.theme)
        if self.ui_preferences.theme == "dark":
            self.history_list.configure(background="#222e3e", foreground="#e7edf5", selectbackground="#35577a")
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

    def _build_widgets(self, data_dir: Path) -> None:
        # Retain all public StringVar names used by the existing monitor/render path.
        style = ttk.Style(self.root)
        try:
            style.configure("SB.TFrame", background="#f4f7fb")
            style.configure("SB.Card.TLabelframe", padding=10)
            style.configure("SB.Card.TLabelframe.Label", font=("Microsoft YaHei UI", 10, "bold"))
            style.configure("SB.Title.TLabel", font=("Microsoft YaHei UI", 19, "bold"), foreground="#14243a")
            style.configure("SB.Subtitle.TLabel", foreground="#5e6d81")
            style.configure("SB.Value.TLabel", font=("Microsoft YaHei UI", 12, "bold"), foreground="#14243a")
        except tk.TclError:
            pass

        self.computer_var = tk.StringVar(
            value=f"操作系统：Windows {platform.release()}（当前版本 {platform.version()}）\nCPU：等待采样\n物理内存：等待采样",
        )
        self.cpu_var = tk.StringVar(value="CPU 使用率：数据不可用")
        self.freq_var = tk.StringVar(value="CPU 当前频率：数据不可用")
        self.memory_var = tk.StringVar(value="物理内存使用率：数据不可用")
        self.power_var = tk.StringVar(value="电源状态：未知")
        self.status_var = tk.StringVar(value="监测已暂停")
        self.sample_time_var = tk.StringVar(value="最近采样时间：尚无")
        self.reason_var = tk.StringVar(value="")
        self.alert_var = tk.StringVar(value="设备提醒：暂无历史提醒")
        self.scenario_advice_var = tk.StringVar(value="主动情境建议状态未知")
        self.task_input_var = tk.StringVar(value="")
        self.ai_status_var = tk.StringVar(value="未知")
        self.proactive_status_var = tk.StringVar(value="未知")
        self.dnd_status_var = tk.StringVar(value="未知")
        self.approvals_status_var = tk.StringVar(value="待确认数量未知")
        self.freshness_var = tk.StringVar(value="尚无有效采样")
        self.control_status: ControlStatus | None = None

        outer = ttk.Frame(self.root, padding=16, style="SB.TFrame")
        outer.pack(fill="both", expand=True)

        header = ttk.Frame(outer, style="SB.TFrame")
        header.pack(fill="x", pady=(0, 14))
        heading = ttk.Frame(header, style="SB.TFrame")
        heading.pack(side="left", fill="x", expand=True)
        self.header_logo_image = load_brand_image(
            self.root, theme=self.ui_preferences.theme, role="A2",
        )
        self.header_logo_label = None
        if self.header_logo_image is not None:
            self.header_logo_label = ttk.Label(heading, image=self.header_logo_image)
            self.header_logo_label.pack(side="left", padx=(0, 9))
        heading_text = ttk.Frame(heading, style="SB.TFrame")
        heading_text.pack(side="left", fill="x", expand=True)
        ttk.Label(heading_text, text=BRAND_NAME, style="SB.Title.TLabel").pack(anchor="w")
        ttk.Label(
            heading_text,
            text="本机工作台  ·  离线优先  ·  操作按原有授权流程进行",
            style="SB.Subtitle.TLabel",
        ).pack(anchor="w", pady=(2, 0))
        ttk.Label(header, text=VERSION_LABEL, foreground="#60738a").pack(side="right", padx=(8, 0))
        ttk.Button(header, text="快速控制", command=self.open_quick_control_panel).pack(side="right", padx=(6, 0))
        ttk.Button(header, text="设置与状态", command=self.open_settings_center).pack(side="right")
        self.preferences_note_var = tk.StringVar(value=self._ui_preferences_notice or "")
        if self._ui_preferences_notice:
            ttk.Label(header, textvariable=self.preferences_note_var, foreground="#9a6700").pack(side="right", padx=8)

        self.toggle_button = build_main_monitor_controls(
            outer, self.toggle_monitoring, self.close,
        )

        body = ttk.Frame(outer, style="SB.TFrame")
        body.pack(fill="both", expand=True)
        sidebar = ttk.Frame(body, padding=(0, 0, 12, 0), style="SB.TFrame")
        sidebar.pack(side="left", fill="y")
        ttk.Label(sidebar, text="工作台", font=("Microsoft YaHei UI", 10, "bold")).pack(anchor="w", pady=(0, 7))
        for label, command in (
            ("总览", self._show_monitor_home),
            ("功能导航", self.open_feature_navigation),
            ("AI 任务计划（实验）", self.open_ai_core_center),
            ("本机 AI 手动面板", self.open_local_ai_center),
            ("情境建议", self.open_scenario_center),
        ):
            ttk.Button(sidebar, text=label, command=command).pack(fill="x", pady=2)
        ttk.Button(sidebar, text="快速命令…", command=self.open_quick_command_center).pack(fill="x", pady=2)
        ttk.Label(sidebar, text="快捷键：Ctrl+K", foreground="#64748b").pack(anchor="w", pady=(1, 0))
        ttk.Button(sidebar, text="快速控制…", command=self.open_quick_control_panel).pack(fill="x", pady=2)
        ttk.Separator(sidebar).pack(fill="x", pady=10)
        ttk.Label(sidebar, text="常用功能", font=("Microsoft YaHei UI", 10, "bold")).pack(anchor="w", pady=(0, 7))
        for label, command in (
            ("设备诊断", self.open_insight_center),
            ("文件搜索", self.open_file_workspace),
            ("应用与权限", lambda: self.open_skills_center(tab="apps")),
            ("工作空间", lambda: self.open_automation_center(tab="workspace")),
            ("自动化规则", self.open_automation_rules),
            ("工作流", self.open_workflow_center),
            ("任务协调", self.open_coordination_center),
        ):
            ttk.Button(sidebar, text=label, command=command).pack(fill="x", pady=2)
        ttk.Label(
            sidebar,
            text="主界面只读取现有状态；不会新建采样器或后台服务。",
            foreground="#64748b", wraplength=165, justify="left",
        ).pack(anchor="w", pady=(14, 0))

        center = ttk.Frame(body, style="SB.TFrame")
        center.pack(side="left", fill="both", expand=True)
        welcome = ttk.LabelFrame(center, text="今天想处理什么？", style="SB.Card.TLabelframe")
        welcome.pack(fill="x", pady=(0, 10))
        ttk.Label(
            welcome,
            text="输入框只保留在本次界面内存。当前版本不会自动理解或执行任务。",
            foreground="#5e6d81", wraplength=530,
        ).pack(anchor="w")
        prompt_row = ttk.Frame(welcome)
        prompt_row.pack(fill="x", pady=(8, 4))
        self.task_entry = ttk.Entry(prompt_row, textvariable=self.task_input_var)
        self.task_entry.pack(side="left", fill="x", expand=True)
        self.task_entry.bind("<Return>", self._submit_home_prompt)
        ttk.Button(prompt_row, text="转入手动面板", command=self._submit_home_prompt).pack(side="left", padx=(7, 0))
        ttk.Label(
            welcome,
            text="转入现有本机 AI 面板后仍需用户启用、预览并逐次确认；本按钮不会发送文本。",
            foreground="#64748b", wraplength=530,
        ).pack(anchor="w", pady=(2, 0))

        quick = ttk.LabelFrame(center, text="常用入口", style="SB.Card.TLabelframe")
        quick.pack(fill="x", pady=(0, 10))
        for row_items in (
            (("设备诊断与简报", self.open_insight_center), ("本地文件工具", self.open_file_workspace)),
            (("应用登记与启动", lambda: self.open_skills_center(tab="apps")),
             ("工作空间管理", lambda: self.open_automation_center(tab="workspace"))),
            (("运行窗口切换", self.open_window_center), ("自动化与工作流", self.open_workflow_center)),
        ):
            row = ttk.Frame(quick)
            row.pack(fill="x", pady=3)
            for label, command in row_items:
                ttk.Button(row, text=label, command=command).pack(side="left", fill="x", expand=True, padx=(0, 6))
        ttk.Label(
            quick,
            text="快捷入口只负责打开原模块；技能启停、目标权限和逐次确认仍由原服务复核。",
            foreground="#64748b", wraplength=530,
        ).pack(anchor="w", pady=(5, 0))

        history_frame = ttk.LabelFrame(center, text="最近异常记录", style="SB.Card.TLabelframe")
        history_frame.pack(fill="both", expand=True)
        self.history_list = tk.Listbox(
            history_frame, height=6, activestyle="none", relief="flat",
            background="#ffffff", foreground="#26364a", selectbackground="#dceaff",
        )
        self.history_list.pack(fill="both", expand=True)

        right = ttk.Frame(body, padding=(12, 0, 0, 0), style="SB.TFrame")
        right.pack(side="left", fill="y")
        device = ttk.LabelFrame(right, text="设备状态", style="SB.Card.TLabelframe")
        device.pack(fill="x", pady=(0, 10))
        ttk.Label(device, textvariable=self.cpu_var, style="SB.Value.TLabel").pack(anchor="w", pady=(0, 3))
        ttk.Label(device, textvariable=self.freq_var).pack(anchor="w", pady=2)
        ttk.Label(device, textvariable=self.memory_var).pack(anchor="w", pady=2)
        ttk.Label(device, textvariable=self.power_var).pack(anchor="w", pady=2)
        ttk.Separator(device).pack(fill="x", pady=6)
        ttk.Label(device, textvariable=self.computer_var, justify="left", wraplength=255).pack(anchor="w")
        ttk.Label(device, textvariable=self.sample_time_var, foreground="#64748b", wraplength=255).pack(anchor="w", pady=(4, 0))
        ttk.Label(device, textvariable=self.freshness_var, foreground="#64748b").pack(anchor="w", pady=(2, 0))

        health = ttk.LabelFrame(right, text="诊断与提醒", style="SB.Card.TLabelframe")
        health.pack(fill="x", pady=(0, 10))
        ttk.Label(health, textvariable=self.status_var, style="SB.Value.TLabel", wraplength=250).pack(anchor="w")
        ttk.Label(health, textvariable=self.alert_var, wraplength=250).pack(anchor="w", pady=(5, 0))
        ttk.Label(health, textvariable=self.reason_var, foreground="#64748b", wraplength=250).pack(anchor="w", pady=(4, 0))

        proactive = ttk.LabelFrame(right, text="主动协调｜本地状态摘要", style="SB.Card.TLabelframe")
        proactive.pack(fill="x", pady=(0, 10))
        self.proactive_attention_var = tk.StringVar(value="没有当前可提示事项；关注开关默认关闭。")
        ttk.Label(
            proactive, textvariable=self.proactive_attention_var,
            wraplength=255, justify="left",
        ).pack(anchor="w")
        ttk.Button(
            proactive, text="打开关注收件箱…", command=self.open_proactive_coordination,
        ).pack(anchor="w", pady=(6, 0))

        status = ttk.LabelFrame(right, text="运行概况", style="SB.Card.TLabelframe")
        status.pack(fill="x", pady=(0, 10))
        for label, variable in (
            ("本机 AI", self.ai_status_var),
            ("主动建议", self.proactive_status_var),
            ("勿扰", self.dnd_status_var),
            ("审批", self.approvals_status_var),
        ):
            line = ttk.Frame(status)
            line.pack(fill="x", pady=2)
            ttk.Label(line, text=label, width=9).pack(side="left")
            ttk.Label(line, textvariable=variable, wraplength=170).pack(side="left", fill="x", expand=True)

        self.scenario_advice_var.set("主动情境建议状态读取中")
        ttk.Label(right, textvariable=self.scenario_advice_var, foreground="#64748b", wraplength=250).pack(
            anchor="w", pady=(0, 7),
        )
        ttk.Button(right, text="查看判断依据", command=self.open_scenario_center).pack(
            anchor="w", pady=(0, 8),
        )
        self.root.bind("<Control-k>", lambda _event: self.open_quick_command_center())
        self.root.bind("<Control-Shift-space>", lambda _event: self.open_quick_control_panel())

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

    def _submit_home_prompt(self, _event=None):
        """Move a volatile draft into the existing manual AI panel; never send it."""
        text = self.task_input_var.get()
        if not text.strip():
            messagebox.showinfo("本地助手输入", "请先输入一段文本；尚未执行或发送任何内容。", parent=self.root)
            return "break"
        from .local_ai import MAX_PROMPT_BYTES
        try:
            size = len(text.encode("utf-8", errors="strict"))
        except UnicodeEncodeError:
            messagebox.showwarning("本地助手输入", "文本不能按 UTF-8 编码；没有转交内容。", parent=self.root)
            return "break"
        if size > MAX_PROMPT_BYTES:
            messagebox.showwarning("本地助手输入", "文本超过 8 KiB 上限；没有转交内容。", parent=self.root)
            return "break"
        existing = self._local_ai_window
        if existing is not None and hasattr(existing, "has_prompt_text"):
            try:
                if existing.has_prompt_text() and not messagebox.askyesno(
                    "替换手动输入",
                    "本机 AI 面板已有未清除文本。是否用当前草稿替换？文本不会自动发送。",
                    parent=self.root,
                ):
                    return "break"
            except (tk.TclError, AttributeError):
                pass
        self.open_local_ai_center(initial_prompt=text)
        self.task_input_var.set("")
        return "break"

    def open_local_ai_center(self, *, initial_prompt: str | None = None):
        if self._local_ai_window is not None:
            try:
                if self._local_ai_window.window.winfo_exists():
                    self._local_ai_window.window.lift()
                    if initial_prompt is not None and hasattr(self._local_ai_window, "set_prompt_text"):
                        self._local_ai_window.set_prompt_text(initial_prompt)
                    return self._local_ai_window
            except tk.TclError:
                self._local_ai_window = None
        from .local_ai_gui import LocalAIWindow
        service = self._get_local_ai_service()
        self._local_ai_window = LocalAIWindow(
            self.root, service, on_close=self._release_local_ai_center,
        )
        try:
            self._local_ai_window.on_state_change = self._local_ai_state_changed
        except (AttributeError, TypeError):
            pass
        if initial_prompt is not None and hasattr(self._local_ai_window, "set_prompt_text"):
            self._local_ai_window.set_prompt_text(initial_prompt)
        if getattr(self, "_dashboard_ready", False):
            self._refresh_control_status()
            self._refresh_control_views()
        return self._local_ai_window

    def _get_local_ai_service(self):
        """Return the single G5 service shared by manual and AI-Core panels."""
        if getattr(self, "_local_ai_service", None) is None:
            from .local_ai import LocalAIService
            self._local_ai_service = LocalAIService(
                self.store.database_path, self.config.sample_interval_seconds,
            )
        return self._local_ai_service

    def open_ai_core_center(self) -> None:
        if self._ai_core_window is not None:
            try:
                if self._ai_core_window.window.winfo_exists():
                    self._ai_core_window.window.lift()
                    self._ai_core_window.window.focus_set()
                    return
            except tk.TclError:
                self._ai_core_window = None
                self._ai_core_service = None
        from .ai_core import AICoreService
        from .ai_core_gui import AICoreWindow
        from .ai_personalization import (
            CollaborationPreferencesStore, PersonalContextService,
        )
        from .personal_knowledge import PersonalKnowledgeService
        from .personal_skill_templates import PersonalSkillTemplateService
        task_service = getattr(self, "task_service", None)
        workflow_service = getattr(self, "workflow_service", None)
        personal_context = None
        if task_service is not None and workflow_service is not None:
            personal_context = PersonalContextService(
                PersonalKnowledgeService(self.store.database_path, self.data_dir),
                PersonalSkillTemplateService(
                    self.store, task_service, self.data_dir, workflow_service,
                ),
            )
        collaboration_preferences = CollaborationPreferencesStore(self.data_dir)
        service = AICoreService(
            self._get_local_ai_service(), self.store.database_path, self.data_dir,
            self.config.sample_interval_seconds,
            skill_registry=getattr(getattr(self, "task_service", None), "skills", None),
            personal_context_service=personal_context,
            collaboration_preferences_store=collaboration_preferences,
        )
        self._ai_core_service = service
        self._ai_core_window = AICoreWindow(
            self.root, service,
            on_close=self._release_ai_core_center,
            on_state_change=self._local_ai_state_changed,
            on_worker_started=self._register_ai_core_worker,
            on_worker_finished=self._forget_ai_core_worker,
            workflow_options_provider=self._ai_core_workflow_options,
            on_start_selected_workflow=self._start_ai_core_selected_workflow,
            workflow_run_status_provider=self._ai_core_workflow_run_status,
            on_open_workflow_run=self._open_ai_core_workflow_run,
            personal_context_service=personal_context,
            collaboration_preferences_store=collaboration_preferences,
        )

    def _ai_core_workflow_options(self):
        """Build local workflow choices without exposing paths to the model."""
        from .ai_core import (
            WorkflowSelection, workflow_authorization_fingerprint,
            workflow_target_authorization_fingerprint,
        )

        choices = []
        try:
            workflow_skill_enabled = bool(self.task_service.skills.get("workflow.engine").enabled)
        except (ValueError, sqlite3.Error):
            workflow_skill_enabled = False
        for row in self.workflow_service.list_workflows(limit=100):
            workflow_id = str(row["workflow_id"])
            version = int(row["version"])
            definition_json = str(row.get("definition_json", ""))
            enabled = bool(row["enabled"])
            authorized_version = (int(row["authorized_version"])
                                  if row["authorized_version"] is not None else None)
            deleted_at = row.get("deleted_at_utc")
            skill_row = self.store.get_skill("workflow.engine")
            event_row = self.store.connection.execute(
                "SELECT COALESCE(MAX(event_id), 0) FROM workflow_config_events WHERE workflow_id = ?",
                (workflow_id,),
            ).fetchone()
            target_fingerprint = workflow_target_authorization_fingerprint(
                self.store.connection, definition_json,
            )
            fingerprint = workflow_authorization_fingerprint(
                workflow_id=workflow_id, name=str(row["name"]), version=version,
                authorized_version=authorized_version, enabled=enabled,
                deleted_at_utc=str(deleted_at) if deleted_at is not None else None,
                definition_json=definition_json, workflow_skill_enabled=workflow_skill_enabled,
                workflow_skill_updated_at=(str(skill_row["updated_at_utc"]) if skill_row else ""),
                latest_config_event_id=int(event_row[0]) if event_row else 0,
                target_authorization_fingerprint=target_fingerprint,
            )
            definition = row.get("definition")
            steps = definition.get("steps", []) if isinstance(definition, dict) else []
            summary = tuple(
                f"{str(step.get('id', '未知'))[:32]}：{str(step.get('type', '未知'))[:40]}"
                for step in steps[:8] if isinstance(step, dict)
            )
            has_launch = any(
                isinstance(step, dict) and step.get("type") == "workspace_launch" for step in steps
            )
            available = bool(
                workflow_skill_enabled and enabled and authorized_version == version
                and row.get("definition_error") is None
            )
            reason = ""
            if not workflow_skill_enabled:
                available, reason = False, "本地工作流技能已停用"
            elif row.get("definition_error") is not None:
                available, reason = False, "工作流定义无法验证"
            elif not enabled or authorized_version != version:
                available, reason = False, "工作流未启用或当前版本未授权"
            elif has_launch and sys.platform != "win32":
                available, reason = False, "当前平台不支持工作空间启动交接"
            elif has_launch:
                available, reason = self._ai_core_workspace_targets_authorized(steps)
                if not available:
                    reason = "工作空间目标授权或状态无法验证"
            choices.append(WorkflowSelection(
                workflow_id, str(row["name"]), version, fingerprint, target_fingerprint,
                available, reason, summary, has_launch,
            ))
        return tuple(choices)

    def _ai_core_workspace_targets_authorized(self, steps) -> tuple[bool, str]:
        """Read-only preflight for a selected workflow's existing launch targets."""
        try:
            if not self.task_service.skills.get("workspace.launch").enabled:
                return False, "workspace_skill_disabled"
            workspaces = {
                str(step.get("workspace_id")) for step in steps
                if isinstance(step, dict) and step.get("type") == "workspace_launch"
            }
            if not workspaces:
                return True, ""
            for workspace_id in workspaces:
                workspace = self.store.workspace(workspace_id)
                if workspace is None or not bool(workspace["enabled"]):
                    return False, "workspace_unavailable"
                items = self.store.workspace_items(workspace_id)
                if not items:
                    return False, "workspace_empty"
                for item in items:
                    target_type, target_id = str(item["target_type"]), int(item["target_id"])
                    if target_type == "application":
                        self.task_service.permissions.check_application_launch("app.launch", target_id)
                    elif target_type == "directory":
                        self.task_service.permissions.check_file_directory(
                            "filesystem.open_directory", target_id, "filesystem.open_directory",
                        )
                    else:
                        return False, "workspace_target_type_unknown"
            return True, ""
        except Exception:
            return False, "workspace_target_authorization_unknown"

    def _start_ai_core_selected_workflow(self, selection) -> str | None:
        current = next((item for item in self._ai_core_workflow_options()
                        if item.workflow_id == selection.workflow_id), None)
        if (current is None or not current.available or current.version != selection.version
                or current.authorization_fingerprint != selection.authorization_fingerprint):
            messagebox.showwarning(
                "工作流不可用", "所选工作流的版本、权限或目标状态已变化。没有创建运行任务，请重新检查。",
                parent=self.root,
            )
            return None
        return self.open_workflow_center(
            select_workflow_id=selection.workflow_id,
            start_selected_workflow=True,
            expected_workflow_version=selection.version,
        )

    def _ai_core_workflow_run_status(self, run_id: str):
        connection = None
        try:
            uri = self.store.database_path.resolve().as_uri() + "?mode=ro"
            connection = sqlite3.connect(uri, uri=True, timeout=0.15)
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA query_only = ON")
            connection.execute("PRAGMA busy_timeout = 150")
            run = connection.execute(
                "SELECT run_id, workflow_name, workflow_version, state FROM workflow_runs WHERE run_id = ?",
                (run_id,),
            ).fetchone()
            if run is None:
                return None
            safe_steps = []
            for item in connection.execute(
                """SELECT step_id, step_type, state, verification_status
                     FROM workflow_run_steps WHERE run_id = ? ORDER BY step_order LIMIT 8""",
                (run_id,),
            ):
                safe_steps.append({
                    "step_id": str(item["step_id"])[:40],
                    "type": str(item["step_type"])[:40],
                    "state": str(item["state"])[:40],
                    "verification_status": str(item["verification_status"])[:40],
                })
            return {
                "run_id": str(run["run_id"]), "state": str(run["state"]),
                "workflow_name": str(run["workflow_name"])[:100],
                "workflow_version": int(run["workflow_version"]),
                "steps": tuple(safe_steps),
            }
        except (sqlite3.Error, OSError, TypeError, ValueError):
            return None
        finally:
            if connection is not None:
                try:
                    connection.close()
                except sqlite3.Error:
                    pass

    def _open_ai_core_workflow_run(self, run_id: str, workflow_id: str) -> None:
        self.open_workflow_center(select_workflow_id=workflow_id, select_run_id=run_id)

    def _register_ai_core_worker(self, worker: threading.Thread) -> None:
        with self._ai_core_workers_lock:
            self._ai_core_workers.add(worker)

    def _forget_ai_core_worker(self, worker: threading.Thread) -> None:
        with self._ai_core_workers_lock:
            self._ai_core_workers.discard(worker)

    def _release_ai_core_center(self) -> None:
        self._ai_core_window = None
        self._ai_core_service = None

    def _local_ai_state_changed(self) -> None:
        """Synchronize both panels around the shared G5 session generation."""
        if getattr(self, "_local_ai_window", None) is not None:
            try:
                self._local_ai_window.sync_shared_state()
            except (tk.TclError, AttributeError):
                pass
        if getattr(self, "_ai_core_window", None) is not None:
            try:
                self._ai_core_window.shared_local_ai_state_changed()
            except (tk.TclError, AttributeError):
                pass
        if not getattr(self, "_closing", False) and getattr(self, "_dashboard_ready", False):
            self._refresh_control_status()
            try:
                self.root.after_idle(self._refresh_control_views)
            except tk.TclError:
                pass

    def _release_local_ai_center(self) -> None:
        self._local_ai_window = None
        if not getattr(self, "_closing", False) and getattr(self, "_dashboard_ready", False):
            self._refresh_control_status()
            try:
                self.root.after_idle(self._refresh_control_views)
            except tk.TclError:
                pass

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
        self._brand_logo = apply_brand(self.root, theme=self.ui_preferences.theme)
        self.header_logo_image = load_brand_image(
            self.root, theme=self.ui_preferences.theme, role="A2",
        )
        try:
            self.preferences_note_var.set("")
            if self.header_logo_label is not None and self.header_logo_image is not None:
                self.header_logo_label.configure(image=self.header_logo_image)
        except (tk.TclError, AttributeError):
            pass
        try:
            if self.ui_preferences.theme == "dark":
                self.history_list.configure(background="#222e3e", foreground="#e7edf5", selectbackground="#35577a")
            else:
                self.history_list.configure(background="#ffffff", foreground="#26364a", selectbackground="#dceaff")
        except (AttributeError, tk.TclError):
            pass
        if self._quick_control_panel is not None:
            try:
                self._quick_control_panel.refresh()
            except Exception:
                pass
        self._refresh_settings_window()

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
            on_ai=self._quick_panel_ai_action,
            ai_active_provider=lambda: bool(
                self._local_ai_window is not None
                and getattr(getattr(self._local_ai_window, "service", None), "enabled", False)
            ),
            routes=routes,
            on_close=self._release_quick_control_panel,
        )

    def _release_quick_control_panel(self) -> None:
        self._quick_control_panel = None

    def _quick_panel_ai_action(self) -> None:
        panel = self._local_ai_window
        if panel is None:
            self.open_local_ai_center()
            return
        try:
            if not panel.window.winfo_exists():
                self._local_ai_window = None
                self.open_local_ai_center()
                return
        except tk.TclError:
            self._local_ai_window = None
            self.open_local_ai_center()
            return
        if not getattr(panel.service, "enabled", False):
            panel.window.deiconify()
            panel.window.lift()
            panel.window.focus_set()
            return
        token = getattr(panel, "_active_token", None)
        phase = getattr(token, "phase", "") if token is not None else ""
        possibly_sent = phase in {"sending_prompt", "awaiting_model_response", "reading_prompt_response"}
        if getattr(panel, "_busy", False) and not messagebox.askyesno(
            "关闭本机 AI 面板", "请求正在处理中。关闭会走原取消路径；已发送请求的外部结果可能未知。仍要关闭吗？",
            parent=panel.window,
        ):
            return
        panel.close(confirm_busy=False)
        if possibly_sent and not self._closing:
            messagebox.showinfo(
                "本机 AI 结果未知", "面板已关闭。已发送请求的外部服务可能仍在处理，结果状态未知；掌灯没有自动重试。",
                parent=self.root,
            )

    def _open_settings_route(self, route_id: str) -> None:
        routes = {
            "local_ai": self.open_local_ai_center,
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
        preferences_file = getattr(self, "ui_preferences_path", "本地 UI 偏好文件")
        schema_version = getattr(self, "_ui_status_snapshot", {}).get("schema_version")
        schema_label = (
            f"SQLite schema v{schema_version}（只读检查）。"
            if type(schema_version) is int else "数据库结构版本无法检查；未执行迁移。"
        )
        result = {
            "ai.status": f"{status.ai}；无自动连接或发送。",
            "proactive.status": status.proactive,
            "proactive.pause": "从数据库读取暂停状态；切换后会回读验证。",
            "notifications.dnd": status.do_not_disturb,
            "approvals.count": status.approvals,
            "device.sample": (
                f"{status.sample_freshness}；CPU {status.cpu}；频率 {status.frequency}；"
                f"内存 {status.memory}；供电 {status.power}。"
            ),
            "advanced.schema": schema_label,
            "appearance.theme": (
                f"当前为{'深色' if preferences.theme == 'dark' else '浅色'}主题；只影响掌灯界面。"
                f"本地偏好文件：{preferences_file}。"
            ),
            "appearance.density": f"当前为{'紧凑' if preferences.density == 'compact' else '标准'}控件间距。",
            "appearance.shortcuts": "快捷入口顺序与显示保存在本机偏好文件；Ctrl+K 命令中心保持不变。",
        }
        route_labels = {
            "ai.manual": "复用本机 AI 手动面板；仍需手动启用、预览和逐次确认。",
            "proactive.manage": "现有情境建议面板；配置状态由原服务读取。",
            "approvals.queue": "已接入原任务协调服务；权限在执行时复核。",
            "approvals.workflows": "已接入原工作流服务；审批绑定原运行版本。",
            "privacy.personal": "已接入独立本地资料中心；本页不读取正文。",
            "privacy.files": "已接入原本地文件服务；仅按授权目录操作。",
            "privacy.clipboard": "已接入原主动剪贴板流程；预览与确认不绕过。",
            "skills.center": "已接入原技能与应用登记；停用和权限由原服务检查。",
            "skills.workflows": "已接入原工作流服务；使用原版本与审批检查。",
            "skills.templates": "已接入原模板中心；不在此页执行模板。",
            "skills.rules": "已接入原自动化规则中心；本页不会触发规则。",
            "notifications.manage": "已接入原情境面板；不新增后台通知服务。",
            "device.health": "已接入既有健康诊断与历史趋势。",
            "advanced.diagnostics": "已接入现有只读自检；导出仍需用户确认。",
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
                route_labels[entry_id] = "功能已接入；技能启用状态未知，权限和目标仍由原服务核验。"
                continue
            missing = [skill_id for skill_id in skill_ids if skill_id not in registered_skills]
            disabled = [skill_id for skill_id in skill_ids if registered_skills.get(skill_id) is False]
            unknown = [skill_id for skill_id in skill_ids if registered_skills.get(skill_id) is None]
            if missing or unknown:
                route_labels[entry_id] = "功能已接入；技能登记状态未知或配置缺失，没有执行操作。"
            elif disabled:
                route_labels[entry_id] = "功能已接入；技能已停用，原执行入口将拒绝调用。"
            else:
                route_labels[entry_id] = (
                    "功能已接入，技能已启用；使用时仍由原权限服务检查目标并逐次确认。"
                )
        platform_label = "当前平台：Windows" if platform.system() == "Windows" else "当前平台不支持主程序运行；此为开发环境状态"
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

    def _open_navigation_feature(self, feature_id: str) -> None:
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
            "ai.local": self.open_local_ai_center,
            "diagnostics.center": self.open_diagnostic_center,
        }
        route = routes.get(feature_id)
        if route is None:
            messagebox.showwarning("功能导航", "该功能入口已失效；没有执行任何操作。", parent=self.root)
            return
        route()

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
                messagebox.showwarning("技能不可用", str(exc), parent=self.root)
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
        elif command.action == "local_ai":
            self.open_local_ai_center()
        elif command.action == "device_profile":
            self.open_device_profile()
        elif command.action == "device_trends":
            self.open_trends()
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
            previous_sample = self.store.latest_sample()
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
                        and previous_sample.power_state in {"plugged_in", "unplugged"}
                        and sample.power_state in {"plugged_in", "unplugged"}
                        and previous_sample.power_state != sample.power_state):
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
                            and previous_sample.power_state != sample.power_state)):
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
        details = "；".join(
            f"{name}（{type(exc).__name__}）" for name, exc in errors[:4]
        )
        try:
            self.status_var.set("监测仍在运行；部分状态更新失败")
            self.reason_var.set(f"本次样本已记录；受影响步骤：{details}")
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
        pause_error = None
        try:
            self.controller.pause()
        except Exception as close_exc:
            pause_error = close_exc
        self.after_id = None
        detail = f"{type(exc).__name__}: {exc}"
        if pause_error is not None:
            detail += f"\n关闭当前事件记录也失败：{pause_error}"
        try:
            self.toggle_button.configure(text="开始监测")
            self.status_var.set(f"{stage}失败，监测已暂停")
            self.reason_var.set(detail)
        except Exception:
            pass
        try:
            messagebox.showerror(
                "最强大脑", f"{stage}失败，监测已暂停：\n{detail}", parent=self.root,
            )
        except Exception:
            pass

    def _render_sample(self, sample: Sample) -> None:
        self.cpu_var.set(f"CPU 使用率：{_percent(sample.cpu_percent)}")
        self.freq_var.set(f"CPU 当前频率：{_frequency(sample.cpu_frequency_ghz)}")
        if sample.memory_total_bytes is None:
            self.memory_var.set("物理内存使用率：数据不可用")
            memory_total = "数据不可用"
        else:
            memory_total = f"{sample.memory_total_bytes / (1024 ** 3):.1f} GiB"
            self.memory_var.set(f"物理内存使用率：{_percent(sample.memory_percent)}")
        self.power_var.set(f"电源状态：{_power_label(sample.power_state)}")
        self.computer_var.set(
            f"操作系统：Windows {platform.release()}（当前版本 {platform.version()}）\n"
            f"CPU：{sample.cpu_name or '数据不可用'}\n物理内存总量：{memory_total}"
        )
        self.sample_time_var.set(f"最近采样时间：{_local_time(sample.timestamp_utc)}")
        reasons = list(sample.unavailable_reasons.values())
        self.reason_var.set("数据说明：" + "；".join(dict.fromkeys(reasons[:3])) if reasons else "数据来源：Windows 只读系统 API")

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
        if getattr(self, "_dashboard_ready", False):
            self._refresh_control_status()

    def _refresh_control_status(self) -> ControlStatus:
        """Project small read-only values already owned by existing services."""
        snapshot = {}
        try:
            snapshot = self.store.read_only_ui_status()
        except (sqlite3.Error, OSError, ValueError, AttributeError):
            pass
        self._ui_status_snapshot = snapshot

        ai_enabled = False
        ai_busy = False
        ai_detail = None
        panel = getattr(self, "_local_ai_window", None)
        if panel is not None:
            service = getattr(panel, "service", None)
            value = getattr(service, "enabled", None)
            ai_enabled = value if type(value) is bool else None
            ai_busy = bool(getattr(panel, "_busy", False))
            label = getattr(panel, "status_var", None)
            if label is not None and hasattr(label, "get"):
                try:
                    ai_detail = label.get()
                except tk.TclError:
                    ai_detail = None
        status = project_runtime_status(
            sample=getattr(self, "latest_sample", None),
            monitoring=bool(self.controller.running),
            diagnosis=self.status_var.get(),
            ai_enabled=ai_enabled,
            ai_busy=ai_busy,
            ai_detail=ai_detail,
            ai_panel_open=panel is not None,
            advice_settings=snapshot.get("advice_settings"),
            active_advice_cards=snapshot.get("active_advice_cards"),
            pending_confirmations=snapshot.get("pending_confirmations"),
            sample_interval_seconds=self.config.sample_interval_seconds,
        )
        self.control_status = status
        self.ai_status_var.set(status.ai)
        self.proactive_status_var.set(status.proactive)
        self.dnd_status_var.set(status.do_not_disturb)
        self.approvals_status_var.set(status.approvals)
        self.freshness_var.set(f"采样时效：{status.sample_freshness} · {status.captured_at}")
        sample = getattr(self, "latest_sample", None)
        if sample is not None and (status.sample_freshness != "新鲜" or not bool(self.controller.running)):
            prefix = "最近样本（非实时）"
            self.cpu_var.set(f"{prefix} CPU 使用率：{_percent(sample.cpu_percent)}")
            self.freq_var.set(f"{prefix} CPU 频率：{_frequency(sample.cpu_frequency_ghz)}")
            if sample.memory_total_bytes is None:
                self.memory_var.set(f"{prefix} 内存使用率：数据不可用")
            else:
                self.memory_var.set(f"{prefix} 内存使用率：{_percent(sample.memory_percent)}")
            self.power_var.set(f"{prefix} 电源状态：{_power_label(sample.power_state)}")
        return status

    def _render_coordination_alert(self) -> None:
        try:
            rows = self.coordination.list_alerts(1)
        except sqlite3.Error:
            self.alert_var.set("设备提醒：本地提醒记录暂时不可读取")
            return
        if not rows:
            self.alert_var.set("设备提醒：暂无历史提醒")
            return
        alert = rows[0]
        translated = {
            "new": "新提醒", "ongoing": "持续中", "acknowledged": "已确认",
            "silenced": "暂时静默（监测仍继续）", "resolved": "已解除",
            "unknown": "状态未知",
        }.get(str(alert["state"]), "状态待核实")
        self.alert_var.set(
            f"设备提醒：{translated}｜{alert['title']}｜{alert['reason_code']}"
        )

    def _render_history(self) -> None:
        self.history_list.delete(0, tk.END)
        for event in self.store.recent_events(5):
            start = _local_time(event["started_at_utc"])
            if event["status"] == "active":
                end_text = "进行中"
            elif event["status"] == "interrupted":
                end_text = "上次监测中断（结束时间未知）"
            else:
                end_text = f"结束于 {_local_time(event['ended_at_utc'])}"
            self.history_list.insert(tk.END, f"疑似异常降频｜开始 {start}｜{end_text}")
        if self.history_list.size() == 0:
            self.history_list.insert(tk.END, "暂无异常记录")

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
        frame = ttk.Frame(window, padding=12)
        frame.pack(fill="both", expand=True)
        ttk.Label(
            frame,
            text="仅运行随程序审核的内置技能。命令 ID 精确匹配；文件写入需要授权目录、计划预览和逐次确认。",
            wraplength=1000,
        ).pack(anchor="w", pady=(0, 8))

        tabs = ttk.Notebook(frame)
        tabs.pack(fill="both", expand=True)
        skills_tab = ttk.Frame(tabs, padding=8)
        apps_tab = ttk.Frame(tabs, padding=8)
        tasks_tab = ttk.Frame(tabs, padding=8)
        tabs.add(skills_tab, text="技能清单")
        tabs.add(apps_tab, text="授权应用与执行")
        tabs.add(tasks_tab, text="任务日志与权限审计")

        skill_list = tk.Listbox(skills_tab, activestyle="none", height=8)
        skill_list.pack(fill="x", expand=False)
        skill_ids: list[str] = []
        skill_details = tk.Text(skills_tab, height=8, wrap="word", state="disabled")
        skill_details.pack(fill="both", expand=True, pady=(8, 4))
        skill_toggle = ttk.Button(skills_tab, text="启用 / 停用选中技能")
        skill_toggle.pack(anchor="w")

        def render_skills() -> None:
            skill_list.delete(0, tk.END)
            skill_ids.clear()
            for item in self.task_service.skills.list():
                skill_ids.append(item.manifest.skill_id)
                state = "已启用" if item.enabled else "已停用"
                skill_list.insert(
                    tk.END,
                    f"{item.manifest.name}｜{item.manifest.skill_id}｜{state}｜v{item.manifest.version}",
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
            content = "\n".join((
                f"技能：{manifest.name}（{manifest.skill_id}）",
                f"版本：{manifest.version}",
                f"用途：{manifest.purpose}",
                f"声明权限：{', '.join(manifest.permissions) or '无'}",
                f"运行状态：{'已启用' if skill.enabled else '已停用'}",
                f"联网声明：{'是（当前执行关口会拒绝）' if manifest.requires_network else '否'}",
                f"调度属性：{'必要' if manifest.essential else '非必要'}；"
                f"{'高资源消耗' if manifest.high_resource else '未标记为高资源消耗'}",
                "来源：程序内审核的内置实现；不会从外部目录导入或执行代码。",
            ))
            skill_details.configure(state="normal")
            skill_details.delete("1.0", tk.END)
            skill_details.insert("1.0", content)
            skill_details.configure(state="disabled")

        def toggle_skill() -> None:
            selection = skill_list.curselection()
            if not selection:
                return
            skill_id = skill_ids[selection[0]]
            current = self.task_service.skills.get(skill_id)
            try:
                self.task_service.set_skill_enabled(skill_id, not current.enabled)
            except (ValueError, sqlite3.Error) as exc:
                messagebox.showerror("技能中心", str(exc), parent=window)
                return
            render_skills()
            render_task_logs()

        skill_toggle.configure(command=toggle_skill)
        skill_list.bind("<<ListboxSelect>>", render_skill_detail)

        ttk.Label(
            apps_tab,
            text="登记只保存你选定的 .exe 路径。停用会撤销启动授权但保留档案与历史；更换路径需重新登记。",
            wraplength=980,
        ).pack(anchor="w", pady=(0, 6))
        app_list = tk.Listbox(apps_tab, activestyle="none", height=8)
        app_list.pack(fill="both", expand=True)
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
                messagebox.showerror("授权应用", str(exc), parent=window)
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
                messagebox.showerror("授权应用", str(exc), parent=window)
                return
            render_apps()
            render_task_logs()

        app_buttons = ttk.Frame(apps_tab)
        app_buttons.pack(fill="x", pady=(6, 8))
        ttk.Button(app_buttons, text="登记应用路径", command=register_app).pack(side="left", padx=(0, 6))
        ttk.Button(app_buttons, text="启用 / 停用授权", command=toggle_app).pack(side="left")

        command_row = ttk.Frame(apps_tab)
        command_row.pack(fill="x", pady=(2, 4))
        ttk.Label(command_row, text="确定性命令 ID：").pack(side="left")
        command_id = tk.StringVar(value="app.launch")
        ttk.Entry(command_row, textvariable=command_id, width=24).pack(side="left", padx=(4, 12))
        execute_button = ttk.Button(command_row, text="预览并启动选中应用")
        execute_button.pack(side="left")
        cancel_queued_button = ttk.Button(command_row, text="取消排队任务", state="disabled")
        cancel_queued_button.pack(side="left", padx=(6, 0))
        ttk.Label(
            apps_tab,
            text="关闭 / 取消确认不会启动。启动后只记录系统是否接受请求及初次观察到的进程状态；不会控制或结束已启动程序。",
            wraplength=980,
            foreground="#4b5563",
        ).pack(anchor="w", pady=(5, 0))

        ttk.Label(
            tasks_tab,
            text="任务记录保存状态变化、授权决定、时间、目标路径和结果；不记录密码、令牌或应用内容。",
            wraplength=980,
        ).pack(anchor="w", pady=(0, 6))
        task_pane = ttk.Panedwindow(tasks_tab, orient="horizontal")
        task_pane.pack(fill="both", expand=True)
        task_list_frame = ttk.Frame(task_pane)
        task_detail_frame = ttk.Frame(task_pane)
        task_pane.add(task_list_frame, weight=1)
        task_pane.add(task_detail_frame, weight=2)
        task_list = tk.Listbox(task_list_frame, activestyle="none")
        task_list.pack(fill="both", expand=True)
        task_details = tk.Text(task_detail_frame, wrap="word", state="disabled")
        task_details.pack(fill="both", expand=True)
        task_ids: list[str] = []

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
            lines = [
                f"任务 ID：{task['task_id']}",
                f"调用技能：{task['skill_id']}",
                f"来源：{task['origin']}",
                f"状态：{_task_status_label(str(task['status']))}",
                f"授权决定：{task['authorization_decision']}",
                f"目标：{target_display}",
                f"创建：{task['created_at_utc']}",
                f"开始：{task['started_at_utc'] or '尚未开始'}",
                f"结束：{task['ended_at_utc'] or '尚未结束'}",
                f"执行结果：{_pretty_task_result(task['result_json'])}",
                f"失败原因：{task['failure_reason'] or '无'}",
                "\n状态事件：",
            ]
            lines.extend(
                f"  {event['occurred_at_utc']}｜{event['previous_status'] or '—'} → "
                f"{event['status']}｜{event['event_name']}｜{event['details_json']}"
                for event in self.store.task_events(task_id)
            )
            lines.append("\n授权审计：")
            related_audit = [
                item for item in self.store.permission_audit(200)
                if item["task_id"] == task_id or item["target_id"] == task["target_id"]
            ]
            lines.extend(
                f"  {item['occurred_at_utc']}｜{item['action']}｜{item['decision']}｜{item['reason']}"
                for item in related_audit
            )
            task_details.configure(state="normal")
            task_details.delete("1.0", tk.END)
            task_details.insert("1.0", "\n".join(lines))
            task_details.configure(state="disabled")

        def render_task_logs() -> None:
            task_list.delete(0, tk.END)
            task_ids.clear()
            for task in self.store.list_tasks(100):
                task_ids.append(str(task["task_id"]))
                task_list.insert(
                    tk.END,
                    f"{task['created_at_utc']}｜{task['skill_id']}｜{_task_status_label(str(task['status']))}",
                )
            if task_ids:
                task_list.selection_set(0)
                render_task_detail()
            else:
                task_details.configure(state="normal")
                task_details.delete("1.0", tk.END)
                task_details.insert("1.0", "暂无任务执行记录")
                task_details.configure(state="disabled")

        self._skills_refresh_callback = render_task_logs

        def confirm_preview(preview: TaskPreview, *, state_changed: bool = False) -> bool:
            health = preview.device_status
            lines = [
                f"技能：{preview.skill.manifest.name}（{preview.skill.manifest.version}）",
                "操作：启动此应用，不附加参数。",
                f"真实可执行文件路径：\n{preview.application.executable_path}",
                "权限：application.launch（该精确路径已登记；本次仍需单独确认）",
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
                        messagebox.showerror("任务未能重试", str(exc), parent=window)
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
                messagebox.showerror("任务未能准备", str(exc), parent=window)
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
                messagebox.showerror("任务未能启动", str(exc), parent=window)
                render_task_logs()

        def cancel_waiting_launch() -> None:
            request = self._active_launch_request
            if request is None:
                return
            try:
                self.task_service.cancel_task(request.authorization.task_id)
            except (ValueError, PermissionError, sqlite3.Error) as exc:
                messagebox.showwarning("不能取消排队任务", str(exc), parent=window)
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
                    "任务等待调度", f"任务尚未进入执行区间，也没有启动应用。\n\n{exc}\n\n"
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
                messagebox.showerror("应用启动失败", str(exc), parent=self.root)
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

    def open_device_profile(self) -> None:
        window, created = self._open_simple_window("device_profile")
        if not created:
            return
        window.title("设备档案中心")
        window.geometry("900x700")
        window.transient(self.root)
        content = ttk.Frame(window, padding=12)
        content.pack(fill="both", expand=True)
        ttk.Label(
            content,
            text="自动采集值只在本机读取；人工补录会单独标记来源。档案记载的是检测时信息，不会改写实时采样。",
            wraplength=850,
        ).pack(anchor="w", pady=(0, 8))
        display = tk.Text(content, height=17, wrap="word", state="disabled")
        display.pack(fill="both", expand=True)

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

        manual = ttk.LabelFrame(content, text="人工补录设备信息", padding=8)
        manual.pack(fill="x", pady=(0, 8))
        manual_key = tk.StringVar()
        manual_value = tk.StringVar()
        manual_source = tk.StringVar(value="用户人工记录")
        manual_confidence = tk.StringVar()
        manual_note = tk.StringVar()
        for column, (label, variable, width) in enumerate((
            ("项目名称", manual_key, 18), ("项目值", manual_value, 28),
            ("证据来源", manual_source, 22), ("可信程度 0–1（可留空）", manual_confidence, 12),
        )):
            ttk.Label(manual, text=label).grid(row=0, column=column, sticky="w", padx=3)
            ttk.Entry(manual, textvariable=variable, width=width).grid(
                row=1, column=column, sticky="ew", padx=3, pady=(0, 4)
            )
        ttk.Label(manual, text="补充说明").grid(row=2, column=0, sticky="w", padx=3)
        ttk.Entry(manual, textvariable=manual_note).grid(
            row=2, column=1, columnspan=3, sticky="ew", padx=3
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
                messagebox.showerror("设备档案", str(exc), parent=window)
                return
            manual_key.set("")
            manual_value.set("")
            manual_note.set("")
            render()

        ttk.Button(manual, text="保存人工档案", command=save_manual_fact).grid(
            row=3, column=0, sticky="w", padx=3, pady=(5, 0)
        )

        diagnostic = ttk.LabelFrame(content, text="补录第三方诊断结果", padding=8)
        diagnostic.pack(fill="x")
        provider = tk.StringVar()
        source = tk.StringVar()
        confidence_text = tk.StringVar()
        diagnostic_case_choices = ["不关联健康记录"] + [
            f"{case['id']}｜{case['title']}" for case in self.store.health_cases()
        ]
        diagnostic_case = tk.StringVar(value=diagnostic_case_choices[0])
        result_text = tk.Text(diagnostic, height=3, wrap="word")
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
        result_text.grid(row=2, column=1, columnspan=3, sticky="ew", padx=3)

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
                messagebox.showerror("第三方诊断记录", str(exc), parent=window)
                return
            result_text.delete("1.0", tk.END)
            render()

        ttk.Button(diagnostic, text="保存诊断结果", command=save_diagnostic).grid(
            row=3, column=0, sticky="w", padx=3, pady=(5, 0)
        )
        render()

    def _refresh_profile(self, render: object) -> None:
        try:
            self.profile.refresh_automatic_facts()
        except (OSError, sqlite3.Error, ValueError) as exc:
            messagebox.showerror("设备档案", f"当前设备信息读取失败：\n{exc}", parent=self.root)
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
            frame,
            text="汇总只描述数据库中实际记录的数据；缺失和采样空档会单独说明，不作预测。",
            wraplength=850,
        ).pack(anchor="w", pady=(0, 8))
        text = tk.Text(frame, wrap="none", state="disabled")
        y_scroll = ttk.Scrollbar(frame, orient="vertical", command=text.yview)
        x_scroll = ttk.Scrollbar(frame, orient="horizontal", command=text.xview)
        text.configure(yscrollcommand=y_scroll.set, xscrollcommand=x_scroll.set)
        text.pack(side="left", fill="both", expand=True)
        y_scroll.pack(side="right", fill="y")
        x_scroll.pack(side="bottom", fill="x")

        def refresh() -> None:
            content = self.trends.format_text()
            text.configure(state="normal")
            text.delete("1.0", tk.END)
            text.insert("1.0", content)
            text.configure(state="disabled")

        ttk.Button(frame, text="刷新趋势", command=refresh).pack(anchor="w", pady=(8, 0))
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
            frame,
            text="本地候选异常会按规则类别关联；人工记录可补充排查过程与待确认问题。",
        ).pack(anchor="w", pady=(0, 8))
        panes = ttk.Panedwindow(frame, orient="horizontal")
        panes.pack(fill="both", expand=True)
        left = ttk.Frame(panes)
        right = ttk.Frame(panes)
        panes.add(left, weight=1)
        panes.add(right, weight=3)
        case_list = tk.Listbox(left, activestyle="none")
        case_list.pack(fill="both", expand=True)
        detail = tk.Text(right, wrap="word", state="disabled")
        detail.pack(fill="both", expand=True)
        case_ids: list[int] = []

        def render_detail() -> None:
            selection = case_list.curselection()
            if not selection:
                return
            case_id = case_ids[selection[0]]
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

        def refresh_cases(select_id: int | None = None) -> None:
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
                index = case_ids.index(select_id) if select_id in case_ids else 0
                case_list.selection_set(index)
                case_list.activate(index)
                render_detail()
            else:
                detail.configure(state="normal")
                detail.delete("1.0", tk.END)
                detail.insert("1.0", "暂无故障或健康记录")
                detail.configure(state="disabled")

        case_list.bind("<<ListboxSelect>>", lambda _event: render_detail())
        buttons = ttk.Frame(frame)
        buttons.pack(fill="x", pady=(8, 0))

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
                messagebox.showerror("故障记录", str(exc), parent=window)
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
                messagebox.showerror("故障记录", str(exc), parent=window)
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
                messagebox.showerror("故障记录", str(exc), parent=window)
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
                    messagebox.showerror("确认问题", str(exc), parent=dialog)
                    return
                dialog.destroy()
                refresh_cases(case_id)

            dialog_buttons = ttk.Frame(dialog, padding=(12, 4, 12, 12))
            dialog_buttons.pack(fill="x")
            ttk.Button(dialog_buttons, text="标记为已确认", command=mark_confirmed).pack(side="left")
            ttk.Button(dialog_buttons, text="取消", command=dialog.destroy).pack(side="left", padx=(8, 0))
            dialog.grab_set()

        for label, command in (
            ("新建人工记录", new_case),
            ("添加处理动作", lambda: add_note("action")),
            ("添加观察记录", lambda: add_note("observation")),
            ("添加处理结果", lambda: add_note("result")),
            ("添加待确认问题", lambda: add_note("question")),
            ("确认单个问题", confirm_question),
            ("标记为已解决", resolve_case),
            ("刷新", refresh_cases),
        ):
            ttk.Button(buttons, text=label, command=command).pack(side="left", padx=(0, 6))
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
            messagebox.showerror("健康报告", f"报告生成失败：\n{exc}", parent=self.root)
            return
        messagebox.showinfo("健康报告", f"离线 HTML 报告已保存：\n{destination}", parent=self.root)

    def close(self) -> None:
        if self._closing:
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
        if self._ai_core_window is not None:
            try:
                self._ai_core_window.close(confirm_busy=False)
            except Exception:
                pass
            self._ai_core_window = None
            self._ai_core_service = None
        if self._local_ai_window is not None:
            try:
                self._local_ai_window.close(confirm_busy=False)
            except Exception:
                pass
            self._local_ai_window = None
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
                messagebox.showerror("工作空间与剪贴板", f"关闭功能窗口时出错：\n{exc}", parent=self.root)
            self._automation_window = None
        if self._automation_rules_window is not None:
            try:
                self._automation_rules_window.close_from_app()
            except Exception as exc:
                messagebox.showerror("自动化规则", f"关闭规则窗口时出错：\n{exc}", parent=self.root)
            self._automation_rules_window = None
        if self._workflow_window is not None:
            try:
                self._workflow_window.close()
            except Exception as exc:
                messagebox.showerror("本地工作流", f"关闭工作流窗口时出错：\n{exc}", parent=self.root)
            self._workflow_window = None
        if self._file_workspace is not None:
            try:
                self._file_workspace.close_from_app()
            except Exception as exc:
                messagebox.showerror("本地文件任务", f"关闭文件任务窗口时出错：\n{exc}", parent=self.root)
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
            messagebox.showerror("最强大脑", f"暂停监测时出错：\n{exc}", parent=self.root)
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
        with self._ai_core_workers_lock:
            pending_ai_core = any(worker.is_alive() for worker in self._ai_core_workers)
            self._ai_core_workers = {worker for worker in self._ai_core_workers if worker.is_alive()}
        if pending or pending_ai_core or self.automation_runtime.is_alive:
            self._schedule_shutdown_check()
            return
        try:
            self.controller.close()
        except Exception as exc:
            try:
                messagebox.showerror("最强大脑", f"关闭本地数据库失败：\n{exc}", parent=self.root)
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


def _task_status_label(value: str) -> str:
    return {
        "pending": "待执行",
        "awaiting_authorization": "待授权",
        "running": "运行中",
        "completed": "已完成",
        "failed": "失败",
        "cancelled": "已取消",
        "deferred": "已暂缓",
    }.get(value, value)


def _device_status_label(snapshot: DeviceHealthSnapshot) -> str:
    if snapshot.state == "severe":
        return f"疑似严重异常已由有效样本与既有规则共同确认；{snapshot.reason}"
    if snapshot.state == "normal":
        age = "未知" if snapshot.age_seconds is None else f"{snapshot.age_seconds:.1f} 秒前"
        return f"有效监测样本（{age}），没有进行中的严重异常规则"
    return f"未知 / 数据不可用；{snapshot.reason}"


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
    parser.add_argument(
        "--ui", choices=("tk", "qt"), default="tk",
        help="选择桌面界面；Qt Quick 当前只提供只读状态，Tk 保留完整旧版工作台。",
    )
    args = parser.parse_args()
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
        if args.ui == "qt":
            root.withdraw()
        desktop_app = SuperBrainApp(root, data_dir, config, store)
        store = None  # The application owns and closes it from this point.
        if args.ui == "qt":
            from .qt_app import run_qt_app

            run_qt_app(root, desktop_app)
        else:
            root.mainloop()
    except (OSError, ValueError, RuntimeError, sqlite3.Error, tk.TclError) as exc:
        try:
            messagebox.showerror("最强大脑无法启动", str(exc))
        except tk.TclError:
            sys.stderr.write(f"最强大脑无法启动：{exc}\n")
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
            "最强大脑已在运行",
            "当前 Windows 会话中已有一个最强大脑实例。请切换到现有窗口。",
            parent=root,
        )
    except tk.TclError:
        sys.stderr.write("最强大脑已在当前 Windows 会话中运行。\n")
    finally:
        if root is not None:
            try:
                root.destroy()
            except tk.TclError:
                pass


if __name__ == "__main__":
    main()
