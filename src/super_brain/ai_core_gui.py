"""On-demand Tk window for controlled local AI planning."""

from __future__ import annotations

import queue
import threading
import time
import tkinter as tk
from tkinter import messagebox, ttk
from typing import Callable

from .ai_core import (
    AICoreError,
    AICoreRequestPreview,
    AICoreService,
    ModelPlanOutcome,
    PlanApproval,
    PlanExecutionReport,
    TOOL_PRESENTATION,
    PLAN_PROTOCOL_V2,
    TOOL_SELECTED_WORKFLOW_HANDOFF,
    ValidatedPlan,
    WorkflowSelection,
)
from .local_ai import LocalAICancelToken, LocalAIError, LocalAIRequestPreview
from .ai_personalization import (
    CollaborationPreferencesError,
    CollaborationPreferencesStore,
    PersonalContextError,
    PersonalContextSelection,
    PersonalContextService,
)


_LOCAL_AI_ERROR_TEXT = {
    "invalid_port": "本机端口无效。",
    "model_not_selected": "请先从本机模型清单选择模型。",
    "model_not_found": "模型已不可用；未生成计划。",
    "connection_error": "无法连接本机模型服务。",
    "service_incompatible": "本机服务接口不兼容或未提供模型清单。",
    "response_too_large": "本机服务返回内容超过安全上限；未解析或执行。",
    "invalid_response": "本机服务响应格式无效；未生成计划。",
    "unsupported_response": "本机服务返回了不支持的格式或工具调用；应用不会执行工具调用。",
    "model_not_found": "所选模型已不可用；未生成计划。",
    "server_error": "本机服务返回错误；未自动重试。",
    "request_rejected": "本机服务拒绝本次请求。",
    "authentication_required": "本机服务要求认证；本应用不会发送凭据。",
    "timeout": "本机模型请求超时；不会自动重试。",
    "cancelled": "请求已取消；如果提示内容已发送，外部结果可能未知。",
    "resource_blocked": "设备资源状态不满足发送条件。",
    "stale_preview": "目标、设备状态或预览已变化；请重新检查。",
    "disabled": "本地 AI 会话已关闭。",
    "busy": "已有本机 AI 请求正在运行。",
    "input_too_large": "提示内容超过上限。",
}
_CORE_ERROR_TEXT = {
    "session_inactive_or_changed": "会话未启用或已变化，请重新启用。",
    "session_closed": "此窗口会话已经关闭。",
    "session_changed": "本地 AI 会话已变化，请重新读取模型。",
    "session_changed_after_request": "会话在模型响应期间变化；计划未获准执行。",
    "explicit_model_list_required": "请先从当前本机服务读取模型清单并选择模型。",
    "local_ai_busy": "手动 AI 面板或另一请求正在使用共享服务。",
    "request_preview_stale": "请求预览已失效，请重新生成预览。",
    "plan_stale": "计划已变化或过期；请重新生成并确认。",
    "approval_stale": "审批已失效；请重新查看完整计划。",
    "approval_already_used": "该审批或计划已使用，不能重复执行。",
    "plan_already_executed": "该计划已经执行过，不能重复运行。",
    "goal_invalid": "请输入有效的 UTF-8 目标文本。",
    "goal_too_large": "用户目标超过 4 KiB。",
    "prompt_too_large": "安全提示与用户目标总长度超过 G5 限制。",
    "model_result_invalid": "本机服务结果格式无效。",
    "session_changed_after_request": "会话在模型响应期间变化；计划未获准执行。",
    "workflow_selection_stale": "所选工作流版本、启用状态或授权已变化；请重新选择并生成计划。",
    "workflow_binding_protocol_mismatch": "工作流交接必须使用受限的 ac_plan.v2 协议。",
    "personal_context_protocol_mismatch": "个人参考资料只支持受限的 ac_plan.v2 请求。",
    "personal_context_unavailable": "个人参考资料功能当前不可用；未读取或发送资料。",
    "personal_context_stale": "参考资料或其授权状态已变化；旧预览和批准已失效。请重新选择并预览。",
    "collaboration_preferences_unavailable": "协作偏好文件无法安全读取；没有覆盖或继续使用旧审批。",
    "collaboration_preferences_stale": "协作偏好已变化；旧预览和批准已失效，请重新预览。",
    "collaboration_preferences_invalid": "协作偏好格式无效；未改变工具权限或审批。",
    "protocol_unsupported": "计划协议版本不受支持。",
}
_PROTOCOL_ERROR_TEXT = {
    "duplicate_key": "JSON 含重复字段。",
    "non_finite_number": "JSON 含不允许的非有限数值。",
    "invalid_json": "回复不是单个合法 JSON 对象。",
    "answer_not_text": "回复不是纯文本。",
    "invalid_utf8": "回复不是有效 UTF-8 文本。",
    "answer_size_invalid": "回复为空或超过 16 KiB。",
    "root_fields_invalid": "计划顶层字段不符合协议。",
    "protocol_unsupported": "计划协议版本不受支持。",
    "goal_summary_invalid": "计划摘要字段无效。",
    "limitations_invalid": "计划限制说明字段无效。",
    "step_count_invalid": "计划必须包含 1 至 3 个步骤。",
    "step_fields_invalid": "步骤字段不符合固定协议。",
    "step_id_invalid": "步骤标识无效或重复。",
    "tool_not_allowed": "计划包含白名单以外的工具。",
    "step_reason_invalid": "步骤说明字段无效。",
    "step_count_v2_invalid": "ac_plan.v2 必须包含 1 至 5 个步骤。",
    "workflow_handoff_order_invalid": "工作流交接最多一次且必须是计划最后一步。",
    "workflow_handoff_unavailable": "计划请求了工作流交接，但当前没有已核验可用的用户选定工作流。",
    "personal_context_invalid": "参考资料格式不符合固定数据白名单；未发送。",
}

_PERSONAL_CONTEXT_ERROR_TEXT = {
    "personal_context_notes_unavailable": "闪记清单暂时无法安全读取。",
    "personal_context_skill_cards_unavailable": "个人技能卡清单暂时无法安全读取。",
    "personal_context_selection_invalid": "参考资料选择无效。",
    "personal_context_selection_empty": "请至少选择一条闪记或一张技能卡，或清除本次选择。",
    "personal_context_note_unavailable": "所选闪记无法安全读取。",
    "personal_context_note_missing": "所选闪记已删除；旧预览已失效。",
    "personal_context_note_too_large": "所选闪记正文超过 2 KiB；未截断、未发送。",
    "personal_context_note_invalid": "所选闪记编码或格式无法安全处理。",
    "personal_context_skill_card_missing": "所选技能卡已删除；旧预览已失效。",
    "personal_context_skill_card_disabled": "所选技能卡已停用；旧预览已失效。",
    "personal_context_skill_card_unavailable": "所选技能卡绑定目标已变化或不可用；未发送。",
    "personal_context_skill_card_invalid": "所选技能卡字段无效；未发送。",
    "personal_context_reference_payload_too_large": "本次参考资料总量超过安全上限；未发送。",
}


class _Mailbox:
    def __init__(self) -> None:
        self.queue: queue.Queue[tuple[str, str, object]] = queue.Queue(maxsize=1)
        self._lock = threading.Lock()
        self._closed = False

    def publish(self, value: tuple[str, str, object]) -> None:
        with self._lock:
            if self._closed:
                return
            try:
                self.queue.put_nowait(value)
            except queue.Full:
                return

    def close(self) -> None:
        with self._lock:
            self._closed = True
            while True:
                try:
                    self.queue.get_nowait()
                except queue.Empty:
                    break


class AICoreWindow:
    """One on-demand planning panel; worker threads never call Tk."""

    def __init__(
        self,
        master: tk.Misc,
        service: AICoreService,
        *,
        on_close: Callable[[], None] | None = None,
        on_state_change: Callable[[], None] | None = None,
        on_worker_started: Callable[[threading.Thread], None] | None = None,
        on_worker_finished: Callable[[threading.Thread], None] | None = None,
        workflow_options_provider: Callable[[], tuple[WorkflowSelection, ...]] | None = None,
        on_start_selected_workflow: Callable[[WorkflowSelection], str | None] | None = None,
        workflow_run_status_provider: Callable[[str], object] | None = None,
        on_open_workflow_run: Callable[[str, str], None] | None = None,
        personal_context_service: PersonalContextService | None = None,
        collaboration_preferences_store: CollaborationPreferencesStore | None = None,
    ) -> None:
        self.service = service
        self.on_close = on_close
        self.on_state_change = on_state_change
        self.on_worker_started = on_worker_started
        self.on_worker_finished = on_worker_finished
        self.workflow_options_provider = workflow_options_provider
        self.on_start_selected_workflow = on_start_selected_workflow
        self.workflow_run_status_provider = workflow_run_status_provider
        self.on_open_workflow_run = on_open_workflow_run
        self.personal_context_service = personal_context_service
        self.collaboration_preferences_store = collaboration_preferences_store
        self.window = tk.Toplevel(master)
        self.window.title("AI 任务计划（实验）")
        self.window.geometry("1050x860")
        self.window.minsize(860, 680)
        self.window.transient(master.winfo_toplevel())
        self.window.protocol("WM_DELETE_WINDOW", self.close)
        self._closed = False
        self._busy = False
        self._busy_action = ""
        self._poll_id: str | None = None
        self._mailbox = _Mailbox()
        self._worker: threading.Thread | None = None
        self._active_token: LocalAICancelToken | None = None
        self._execution_cancel: threading.Event | None = None
        self._request_preview: AICoreRequestPreview | None = None
        self._plan: ValidatedPlan | None = None
        self._approval: PlanApproval | None = None
        self._last_outcome: ModelPlanOutcome | None = None
        self._last_execution_report: PlanExecutionReport | None = None
        self._workflow_handoff_attempted = False
        self._goal_modified = False
        self._suppress_context_events = False
        self._job_context: object | None = None
        self._known_session_revision = service.local_ai.session_revision
        self._job_started_at = 0.0
        self._workflow_options: tuple[WorkflowSelection, ...] = ()
        self._selected_workflow: WorkflowSelection | None = None
        self._workflow_run_id: str | None = None
        self._workflow_run_workflow_id: str | None = None
        self._workflow_status_poll_id: str | None = None
        self._personal_context_selection: PersonalContextSelection | None = None
        self._has_personal_context_in_flight = False
        self._feedback_outcome: str | None = None
        self._feedback_recorded = False

        self.enabled_var = tk.BooleanVar(value=False)
        self.port_var = tk.StringVar(value="")
        self.model_var = tk.StringVar(value="")
        self.reference_status_var = tk.StringVar(value="未选择闪记或技能卡；不会自动检索或附加资料。")
        self.status_var = tk.StringVar(value="实验功能默认关闭；启用后仍须读取模型、预览完整请求并逐次批准计划。")
        self._build()
        self._refresh_workflow_options(initial=True)
        self._render_capability_directory()
        self._refresh_controls()

    def _build(self) -> None:
        frame = ttk.Frame(self.window, padding=12)
        frame.pack(fill="both", expand=True)
        ttk.Label(
            frame,
            text=("仅手动请求本机模型规划。模型建议是不可信数据；本窗口只允许读取现有设备状态与"
                  "脱敏诊断摘要，不启动软件、不操作文件、不运行命令。"),
            wraplength=990,
        ).pack(anchor="w", pady=(0, 8))
        ttk.Label(
            frame,
            text="连接范围固定为 127.0.0.1。环回连接不等于外部模型服务保证离线；请确认该服务未配置转发。",
            wraplength=990,
        ).pack(anchor="w", pady=(0, 8))

        settings = ttk.LabelFrame(frame, text="本次模型会话（关闭本窗口即禁用）", padding=8)
        settings.pack(fill="x")
        self.enabled_check = ttk.Checkbutton(
            settings, text="主动启用本次 AI 计划会话（默认关闭）",
            variable=self.enabled_var, command=self._toggle_enabled,
        )
        self.enabled_check.grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 6))
        ttk.Label(settings, text="本机端口").grid(row=1, column=0, sticky="w")
        self.port_entry = ttk.Entry(settings, textvariable=self.port_var, width=10)
        self.port_entry.grid(row=1, column=1, sticky="w", padx=(6, 12))
        ttk.Label(settings, text="模型 ID").grid(row=1, column=2, sticky="w")
        self.model_box = ttk.Combobox(settings, textvariable=self.model_var, state="readonly", width=45)
        self.model_box.grid(row=1, column=3, sticky="ew", padx=(6, 8))
        self.model_box.bind("<<ComboboxSelected>>", self._model_changed)
        self.models_button = ttk.Button(settings, text="读取本机模型清单", command=self.load_models)
        self.models_button.grid(row=1, column=4, sticky="ew")
        settings.columnconfigure(3, weight=1)
        self.port_var.trace_add("write", self._port_changed)

        handoff = ttk.LabelFrame(frame, text="既有工作流交接（可选，仅本地选择）", padding=8)
        handoff.pack(fill="x", pady=(8, 0))
        self.workflow_var = tk.StringVar(value="不交接：仅生成本地只读计划")
        self.workflow_box = ttk.Combobox(
            handoff, textvariable=self.workflow_var, state="readonly", width=64,
        )
        self.workflow_box.pack(side="left", fill="x", expand=True)
        self.workflow_box.bind("<<ComboboxSelected>>", self._workflow_changed)
        self.workflow_refresh_button = ttk.Button(handoff, text="刷新工作流", command=self.refresh_workflows)
        self.workflow_refresh_button.pack(side="left", padx=(6, 0))
        self.workflow_status_var = tk.StringVar(value="工作流名称、版本和定义只留在本机；不会发送给模型。")
        ttk.Label(handoff, textvariable=self.workflow_status_var, wraplength=930).pack(
            anchor="w", fill="x", pady=(5, 0),
        )

        ttk.Label(frame, text="用户目标（仅本次内存；不会自动附加设备、文件、知识库或窗口上下文）").pack(
            anchor="w", pady=(10, 3),
        )
        goal_wrap = ttk.Frame(frame)
        goal_wrap.pack(fill="x")
        self.goal_text = tk.Text(goal_wrap, height=5, wrap="word", undo=True)
        goal_scroll = ttk.Scrollbar(goal_wrap, orient="vertical", command=self.goal_text.yview)
        self.goal_text.configure(yscrollcommand=goal_scroll.set)
        self.goal_text.pack(side="left", fill="both", expand=True)
        goal_scroll.pack(side="right", fill="y")
        self.goal_text.bind("<<Modified>>", self._goal_changed)

        personal = ttk.LabelFrame(frame, text="本次参考资料（默认不选）", padding=7)
        personal.pack(fill="x", pady=(6, 0))
        ttk.Label(personal, textvariable=self.reference_status_var, wraplength=760).pack(
            side="left", fill="x", expand=True,
        )
        self.reference_button = ttk.Button(
            personal, text="选择闪记 / 技能卡…", command=self.open_personal_context_dialog,
        )
        self.reference_button.pack(side="left", padx=(6, 0))
        self.clear_reference_button = ttk.Button(
            personal, text="清除本次资料", command=self.clear_personal_context,
        )
        self.clear_reference_button.pack(side="left", padx=(6, 0))
        self.preferences_button = ttk.Button(
            personal, text="协作偏好 / 反馈…", command=self.open_collaboration_preferences,
        )
        self.preferences_button.pack(side="left", padx=(6, 0))

        controls = ttk.Frame(frame)
        controls.pack(fill="x", pady=(8, 4))
        self.preview_button = ttk.Button(controls, text="生成发送预览", command=self.prepare_preview)
        self.preview_button.pack(side="left")
        self.send_button = ttk.Button(controls, text="请求生成计划…", command=self.send_once)
        self.send_button.pack(side="left", padx=6)
        self.approve_button = ttk.Button(controls, text="批准计划并读取只读项…", command=self.approve_and_execute)
        self.approve_button.pack(side="left", padx=6)
        self.reject_button = ttk.Button(controls, text="拒绝并清除计划", command=self.reject_plan)
        self.reject_button.pack(side="left", padx=(0, 6))
        self.workflow_handoff_button = ttk.Button(
            controls, text="转到原工作流中心复核…", command=self._confirm_workflow_handoff,
            state="disabled",
        )
        self.workflow_handoff_button.pack(side="left", padx=6)
        self.cancel_button = ttk.Button(controls, text="取消", command=self.cancel)
        self.cancel_button.pack(side="left")
        self.clear_button = ttk.Button(controls, text="清空本次内容", command=self.clear)
        self.clear_button.pack(side="right")
        ttk.Label(frame, textvariable=self.status_var, wraplength=990).pack(fill="x", pady=(3, 6))

        self.feedback_frame = ttk.LabelFrame(frame, text="本次计划反馈（主动选择；默认不记录）", padding=6)
        self.feedback_status_var = tk.StringVar(value="")
        ttk.Label(self.feedback_frame, textvariable=self.feedback_status_var).pack(side="left", padx=(0, 8))
        ttk.Button(self.feedback_frame, text="有用", command=lambda: self._record_feedback("useful")).pack(side="left")
        ttk.Button(self.feedback_frame, text="不适合", command=lambda: self._record_feedback("unsuitable")).pack(side="left", padx=4)
        ttk.Button(self.feedback_frame, text="暂不评价", command=self._skip_feedback).pack(side="left")

        notebook = ttk.Notebook(frame)
        notebook.pack(fill="both", expand=True)
        self.request_view = self._add_text_tab(notebook, "完整发送预览")
        self.raw_view = self._add_text_tab(notebook, "模型建议（不可信）")
        self.plan_view = self._add_text_tab(notebook, "已校验计划（待授权）")
        self.authorized_view = self._add_text_tab(notebook, "已授权计划（一次性）")
        self.result_view = self._add_text_tab(notebook, "实际执行结果")
        self.capability_view = self._add_text_tab(notebook, "本地能力目录")

        ttk.Label(
            frame,
            text=("计划不等于授权。每步执行前会复核会话、审批、步骤版本和设备资源；只读结果不会回传模型。"
                  "发送后取消可能无法证明本机服务未收到文本，结果未知时不会重试。"),
            wraplength=990,
        ).pack(anchor="w", pady=(7, 0))

    def open_personal_context_dialog(self) -> None:
        if self._closed or self._busy or self.personal_context_service is None:
            return
        try:
            notes = self.personal_context_service.flash_note_options()
            cards = self.personal_context_service.skill_card_options()
        except PersonalContextError:
            messagebox.showerror("参考资料不可用", "个人资料清单无法安全读取；没有更改或发送资料。", parent=self.window)
            return
        dialog = tk.Toplevel(self.window)
        dialog.title("选择本次参考资料")
        dialog.transient(self.window)
        dialog.resizable(True, True)
        body = ttk.Frame(dialog, padding=12)
        body.pack(fill="both", expand=True)
        ttk.Label(
            body,
            text="只选择本次计划需要的资料。闪记最多 1 条、正文最多 2 KiB；技能卡最多 2 张。"
                 "选择不会执行技能，也不会授予权限。",
            wraplength=640,
        ).pack(anchor="w", pady=(0, 8))
        ttk.Label(body, text="闪记（不选择即不附加）").pack(anchor="w")
        note_values = ["不使用闪记"] + [
            f"{index + 1}. {option.title[:100]}"
            for index, option in enumerate(notes)
        ]
        note_ids = [None] + [option.note_id for option in notes]
        note_var = tk.StringVar(value=note_values[0])
        note_box = ttk.Combobox(body, textvariable=note_var, values=note_values, state="readonly", width=72)
        note_box.current(0)
        note_box.pack(fill="x", pady=(3, 8))
        if not notes:
            ttk.Label(body, text="未发现已保存闪记；此界面不会创建私人资料库。", foreground="#666666").pack(anchor="w")
        ttk.Label(body, text="已启用的技能卡（按住 Ctrl 可多选，最多 2 张）").pack(anchor="w")
        list_frame = ttk.Frame(body)
        list_frame.pack(fill="both", expand=True, pady=(3, 4))
        card_list = tk.Listbox(list_frame, selectmode=tk.EXTENDED, height=min(8, max(3, len(cards))))
        card_scroll = ttk.Scrollbar(list_frame, orient="vertical", command=card_list.yview)
        card_list.configure(yscrollcommand=card_scroll.set)
        card_list.pack(side="left", fill="both", expand=True)
        card_scroll.pack(side="right", fill="y")
        enabled_cards = [card for card in cards if card.enabled]
        for card in enabled_cards:
            kind = "工作空间" if card.kind == "workspace" else "工作流"
            description = " ".join(card.description.split())[:100]
            label = f"{card.name[:100]}｜{kind}｜{description}"
            card_list.insert(tk.END, label)
        if not enabled_cards:
            ttk.Label(body, text="没有已启用的个人技能卡。技能卡绑定将在预览前重新校验。", foreground="#666666").pack(anchor="w")

        buttons = ttk.Frame(body)
        buttons.pack(fill="x", pady=(8, 0))

        def accept() -> None:
            indices = tuple(int(item) for item in card_list.curselection())
            if len(indices) > 2:
                messagebox.showwarning("选择过多", "技能卡最多选择 2 张。", parent=dialog)
                return
            selected_ids = tuple(enabled_cards[index].card_id for index in indices)
            note_index = note_box.current()
            selected_note_id = note_ids[note_index] if 0 <= note_index < len(note_ids) else None
            selection = (PersonalContextSelection(selected_note_id, selected_ids)
                         if selected_note_id is not None or selected_ids else None)
            self._set_personal_context_selection(selection)
            try:
                dialog.grab_release()
            except tk.TclError:
                pass
            dialog.destroy()

        ttk.Button(buttons, text="本次采用", command=accept).pack(side="right")
        ttk.Button(buttons, text="取消", command=dialog.destroy).pack(side="right", padx=6)
        dialog.protocol("WM_DELETE_WINDOW", dialog.destroy)
        dialog.grab_set()
        dialog.focus_set()

    def _set_personal_context_selection(self, selection: PersonalContextSelection | None) -> None:
        self._personal_context_selection = selection
        self._has_personal_context_in_flight = selection is not None
        self._invalidate_context("本次资料选择已变化；旧预览、计划和审批已失效。")
        if selection is None:
            self.reference_status_var.set("未选择资料；不会自动检索或附加私人内容。")
            return
        note_count = int(selection.note_id is not None)
        card_count = len(selection.skill_card_ids)
        self.reference_status_var.set(
            f"已选择 {note_count} 条闪记、{card_count} 张技能卡；生成预览后会完整显示，确认后仅用于本次请求。"
        )

    def clear_personal_context(self) -> None:
        if self._closed or self._busy:
            return
        if not self._has_personal_context_in_flight and self._personal_context_selection is None:
            return
        self._has_personal_context_in_flight = False
        self._set_personal_context_selection(None)
        self._clear_staged_views("本次参考资料及其预览、计划和审批已清除；用户目标仍保留。")

    def open_collaboration_preferences(self) -> None:
        if self._closed or self._busy or self.collaboration_preferences_store is None:
            return
        try:
            state = self.collaboration_preferences_store.load()
        except CollaborationPreferencesError:
            messagebox.showerror(
                "协作偏好不可用",
                "偏好文件损坏、链接状态不安全或无法读取；未覆盖文件，也未写入反馈。",
                parent=self.window,
            )
            return
        dialog = tk.Toplevel(self.window)
        dialog.title("协作偏好与反馈")
        dialog.transient(self.window)
        body = ttk.Frame(dialog, padding=12)
        body.pack(fill="both", expand=True)
        ttk.Label(
            body,
            text="偏好只影响表达方式；不会改变工具白名单、风险级别、执行权限或审批要求。反馈仅在你主动选择后保存。",
            wraplength=580,
        ).pack(anchor="w", pady=(0, 10))
        ttk.Label(body, text="计划说明长度").grid(row=1, column=0, sticky="w", pady=3)
        verbosity_labels = {"balanced": "平衡", "concise": "简洁", "detailed": "较详细"}
        label_to_value = {label: value for value, label in verbosity_labels.items()}
        verbosity_var = tk.StringVar(value=verbosity_labels[state.preferences.verbosity])
        ttk.Combobox(
            body, textvariable=verbosity_var, state="readonly",
            values=tuple(verbosity_labels.values()), width=16,
        ).grid(row=1, column=1, sticky="w", padx=8, pady=3)
        readonly_var = tk.BooleanVar(value=state.preferences.read_only_checks_first)
        ttk.Checkbutton(
            body, text="计划摘要优先说明只读核验（不改步骤执行顺序）",
            variable=readonly_var,
        ).grid(row=2, column=0, columnspan=2, sticky="w", pady=4)
        counts = {
            (outcome, rating): sum(
                1 for item in state.feedback
                if item.outcome == outcome and item.rating == rating
            )
            for outcome in ("completed", "rejected")
            for rating in ("useful", "unsuitable")
        }
        feedback_var = tk.StringVar(value=(
            f"已保存反馈：完成/有用 {counts[('completed', 'useful')]}，"
            f"完成/不适合 {counts[('completed', 'unsuitable')]}，"
            f"拒绝/有用 {counts[('rejected', 'useful')]}，"
            f"拒绝/不适合 {counts[('rejected', 'unsuitable')]}。"
            "不含目标、笔记正文、模型回答、路径或工具结果。"
        ))
        ttk.Label(body, textvariable=feedback_var, wraplength=580).grid(
            row=3, column=0, columnspan=2, sticky="w", pady=(8, 4),
        )

        def refresh_feedback() -> None:
            try:
                current = self.collaboration_preferences_store.load()
            except CollaborationPreferencesError:
                feedback_var.set("反馈状态无法安全读取；没有自动修复或清除。")
                return
            values = {
                (outcome, rating): sum(
                    1 for item in current.feedback
                    if item.outcome == outcome and item.rating == rating
                )
                for outcome in ("completed", "rejected")
                for rating in ("useful", "unsuitable")
            }
            feedback_var.set(
                f"已保存反馈：完成/有用 {values[('completed', 'useful')]}，"
                f"完成/不适合 {values[('completed', 'unsuitable')]}，"
                f"拒绝/有用 {values[('rejected', 'useful')]}，"
                f"拒绝/不适合 {values[('rejected', 'unsuitable')]}。"
                "不含目标、笔记正文、模型回答、路径或工具结果。"
            )

        def save_preferences() -> None:
            try:
                self.collaboration_preferences_store.update_preferences(
                    verbosity=label_to_value[verbosity_var.get()],
                    read_only_checks_first=readonly_var.get(),
                )
            except CollaborationPreferencesError:
                messagebox.showerror("保存失败", "偏好未保存；原文件保持不变。", parent=dialog)
                return
            self._invalidate_context("协作偏好已更改；旧预览和计划已失效。")
            dialog.destroy()

        def restore_defaults() -> None:
            if not messagebox.askyesno("恢复默认偏好", "恢复默认表达偏好？已保存反馈会保留。", parent=dialog):
                return
            try:
                updated = self.collaboration_preferences_store.restore_defaults()
            except CollaborationPreferencesError:
                messagebox.showerror("恢复失败", "偏好未改变；原文件保持不变。", parent=dialog)
                return
            verbosity_var.set(verbosity_labels[updated.preferences.verbosity])
            readonly_var.set(updated.preferences.read_only_checks_first)
            self._invalidate_context("协作偏好已恢复默认；旧预览和计划已失效。")
            refresh_feedback()

        def clear_feedback() -> None:
            if not messagebox.askyesno("清除反馈", "清除本地保存的全部简短反馈记录？偏好设置会保留。", parent=dialog):
                return
            try:
                self.collaboration_preferences_store.clear_feedback()
            except CollaborationPreferencesError:
                messagebox.showerror("清除失败", "反馈未清除；原文件保持不变。", parent=dialog)
                return
            refresh_feedback()

        buttons = ttk.Frame(body)
        buttons.grid(row=4, column=0, columnspan=2, sticky="ew", pady=(10, 0))
        ttk.Button(buttons, text="保存偏好", command=save_preferences).pack(side="left")
        ttk.Button(buttons, text="恢复默认", command=restore_defaults).pack(side="left", padx=5)
        ttk.Button(buttons, text="清除反馈…", command=clear_feedback).pack(side="left")
        ttk.Button(buttons, text="关闭", command=dialog.destroy).pack(side="right")
        dialog.columnconfigure(0, weight=1)
        dialog.protocol("WM_DELETE_WINDOW", dialog.destroy)
        dialog.grab_set()
        dialog.focus_set()

    def _show_feedback(self, outcome: str | None) -> None:
        self._feedback_outcome = outcome if outcome in {"completed", "rejected"} else None
        self._feedback_recorded = False
        if self._feedback_outcome is None:
            self.feedback_frame.pack_forget()
        else:
            title = "计划已完成" if outcome == "completed" else "计划已拒绝"
            self.feedback_status_var.set(f"{title}；选择后才会保存反馈。")
            self.feedback_frame.pack(fill="x", pady=(3, 0))

    def _record_feedback(self, rating: str) -> None:
        if (self._feedback_outcome is None or self._feedback_recorded
                or rating not in {"useful", "unsuitable"}):
            return
        if self.collaboration_preferences_store is None:
            self.status_var.set("反馈存储不可用；没有保存本次选择。")
            return
        try:
            self.collaboration_preferences_store.record_feedback(
                outcome=self._feedback_outcome, rating=rating,
            )
        except CollaborationPreferencesError:
            self.status_var.set("反馈未保存；偏好文件状态不安全或已达到记录上限。")
            return
        self._feedback_recorded = True
        self.feedback_status_var.set("本次反馈已本地保存；未包含目标或模型内容。")
        self.status_var.set("反馈只记录你的显式选择，不代表自动授权或模型训练。")

    def _skip_feedback(self) -> None:
        self._show_feedback(None)
        self.status_var.set("本次不评价；没有新增反馈记录。")

    def _refresh_workflow_options(self, *, initial: bool = False) -> None:
        previous = self._selected_workflow
        try:
            options = self.workflow_options_provider() if self.workflow_options_provider else ()
            checked = tuple(item for item in options[:100] if isinstance(item, WorkflowSelection))
        except Exception:
            checked = ()
        self._workflow_options = checked
        labels = ["不交接：仅生成本地只读计划"]
        for item in checked:
            name = " ".join(item.name.split())[:80] or "未命名工作流"
            state = "可交接" if item.available else (item.unavailable_reason or "不可用")
            labels.append(f"{name}｜v{item.version}｜{state}")
        self.workflow_box.configure(values=tuple(labels))
        self.workflow_box.current(0)
        self._selected_workflow = None
        if previous is not None:
            current = next((item for item in checked if item.workflow_id == previous.workflow_id), None)
            if (current is not None and current.available and previous.available
                    and current.version == previous.version
                    and current.authorization_fingerprint == previous.authorization_fingerprint):
                index = checked.index(current) + 1
                self.workflow_box.current(index)
                self._selected_workflow = current
        if previous is not None and self._selected_workflow is None and not initial:
            self._invalidate_context("工作流状态已变化；旧计划和审批已清除，请重新选择。")
        self._update_workflow_status()

    def refresh_workflows(self) -> None:
        if self._closed or self._busy:
            return
        self._refresh_workflow_options()

    def _workflow_changed(self, _event=None) -> None:
        if self._closed or self._busy:
            return
        index = self.workflow_box.current()
        selected = self._workflow_options[index - 1] if 1 <= index <= len(self._workflow_options) else None
        self._selected_workflow = selected if selected is not None and selected.available else None
        if selected is not None and not selected.available:
            self.workflow_status_var.set(f"交接不可用：{selected.unavailable_reason or '当前权限或平台状态无法确认'}。只读计划仍可使用。")
        else:
            self._update_workflow_status()
        self._invalidate_context("工作流选择已变化；旧请求预览、计划和审批已失效。")

    def _update_workflow_status(self) -> None:
        selected = self._selected_workflow
        if selected is None:
            self.workflow_status_var.set("未选择可交接工作流。工作流名称、版本和定义不会发送给模型。")
            return
        lines = [
            f"本机选择：{selected.name} v{selected.version}；授权指纹已绑定。",
            "模型只会看到固定的“使用当前已选工作流”能力，不会看到工作流名称、ID、路径或权限明细。",
            "步骤：" + ("；".join(selected.step_summary) if selected.step_summary else "定义步骤无法展示"),
        ]
        if selected.has_workspace_launch:
            lines.append("此工作流可能进入应用启动边界；工作流中心将再次显示计划，内部审批仍须单独通过。")
        self.workflow_status_var.set("\n".join(lines))

    def _render_capability_directory(self) -> None:
        try:
            entries = self.service.capability_directory()
        except Exception:
            entries = ()
        lines = [
            "只读目录来自本地 SkillRegistry。此处展示用途与启停状态，不展示权限范围、真实路径或凭据。",
            "AI-CORE-02 允许的模型工具仍是固定只读工具；工作流交接仅绑定用户当前选择。",
            "",
        ]
        if not entries:
            lines.append("技能注册表不可用或尚未注入；模型能力仍保持固定白名单。")
        for item in entries:
            state = "已启用" if item.get("enabled") else "已停用"
            lines.append(f"{item.get('name', '未知')}｜{item.get('skill_id', 'unknown')}｜v{item.get('version', '?')}｜{state}")
            lines.append(f"用途：{item.get('purpose', '')}")
        self._set_text(self.capability_view, "\n".join(lines))

    @staticmethod
    def _add_text_tab(notebook: ttk.Notebook, title: str) -> tk.Text:
        container = ttk.Frame(notebook)
        notebook.add(container, text=title)
        text_frame = ttk.Frame(container)
        text_frame.pack(fill="both", expand=True, padx=6, pady=6)
        widget = tk.Text(text_frame, wrap="word", state="disabled", height=10)
        scrollbar = ttk.Scrollbar(text_frame, orient="vertical", command=widget.yview)
        widget.configure(yscrollcommand=scrollbar.set)
        widget.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        return widget

    def _toggle_enabled(self) -> None:
        if self._closed or self._busy:
            return
        try:
            if self.enabled_var.get():
                self.service.enable_session()
                self.status_var.set("AI 计划会话已启用；还需手动读取本机模型清单。")
            else:
                self.service.disable_session()
                self._clear_sensitive_views()
                self.status_var.set("AI 计划会话已关闭；暂存内容与审批已清除。")
        except AICoreError as exc:
            self.enabled_var.set(False)
            self.status_var.set(_CORE_ERROR_TEXT.get(exc.category, "会话状态无法确认。"))
        self._notify_state_change()
        self._refresh_controls()

    def _port_changed(self, *_args) -> None:
        if self._closed or self._suppress_context_events or not hasattr(self, "service"):
            return
        self.service.context_changed(reload_models=True)
        self._request_preview = None
        self._plan = None
        self._approval = None
        self._last_outcome = None
        self._last_execution_report = None
        self._job_context = None
        if hasattr(self, "model_box"):
            self.model_box.configure(values=())
            self.model_var.set("")
        self._clear_staged_views("端口已变化；旧模型清单、预览和计划已失效。")
        self._refresh_controls()

    def _model_changed(self, _event=None) -> None:
        if self._closed or self._suppress_context_events:
            return
        self._invalidate_context("模型选择已变化；旧预览和计划已清除。")

    def _goal_changed(self, _event=None) -> None:
        try:
            modified = self.goal_text.edit_modified()
            self.goal_text.edit_modified(False)
        except tk.TclError:
            return
        if not modified or self._closed or self._suppress_context_events:
            return
        self._invalidate_context("目标已变化；旧预览、计划和审批已失效。")

    def _invalidate_context(self, message: str) -> None:
        if self._busy:
            # Text and target fields are disabled while a task is running, but
            # invalidate anyway if an embedding/test changes them programmatically.
            if self._active_token is not None:
                self._active_token.cancel()
            if self._execution_cancel is not None:
                self._execution_cancel.set()
        try:
            self.service.context_changed()
        except AICoreError:
            pass
        self._request_preview = None
        self._plan = None
        self._approval = None
        self._last_outcome = None
        self._last_execution_report = None
        self._job_context = None
        self._show_feedback(None)
        self._clear_staged_views(message)
        self._refresh_controls()

    def _clear_staged_views(self, status: str | None = None) -> None:
        self._set_text(self.request_view, "")
        self._set_text(self.raw_view, "")
        self._set_text(self.plan_view, "")
        self._set_text(self.authorized_view, "")
        self._set_text(self.result_view, "")
        if status is not None:
            self.status_var.set(status)

    def _clear_sensitive_views(self) -> None:
        self._request_preview = None
        self._plan = None
        self._approval = None
        self._last_outcome = None
        self._last_execution_report = None
        self._job_context = None
        self._personal_context_selection = None
        self._has_personal_context_in_flight = False
        if hasattr(self, "reference_status_var"):
            self.reference_status_var.set("未选择资料；不会自动检索或附加私人内容。")
        if hasattr(self, "feedback_frame"):
            self._show_feedback(None)
        try:
            self.goal_text.delete("1.0", tk.END)
            self.goal_text.edit_modified(False)
            self.model_var.set("")
            self.model_box.configure(values=())
            self.port_var.set("")
        except tk.TclError:
            pass
        self._clear_staged_views()

    def load_models(self) -> None:
        if self._closed or self._busy or not self.service.session_enabled:
            return
        port = self.port_var.get()
        token = LocalAICancelToken()
        self.status_var.set("正在访问固定的 127.0.0.1 地址读取模型清单；尚未发送用户目标。")
        self._start_job("models", token, lambda: self.service.list_models(port, token), context=port)

    def prepare_preview(self) -> None:
        if self._closed or self._busy or not self.service.session_enabled:
            return
        self._show_feedback(None)
        port = self.port_var.get()
        model = self.model_var.get()
        goal = self.goal_text.get("1.0", "end-1c")
        workflow_selection = self._selected_workflow
        personal_context_selection = self._personal_context_selection
        self.status_var.set("正在校验模型选择、目标长度并检查现有设备资源；尚未发送。")
        token = LocalAICancelToken()
        self._start_job(
            "preview", token,
            lambda: self.service.prepare_request_preview(
                port, model, goal, protocol=PLAN_PROTOCOL_V2,
                workflow_selection=workflow_selection,
                personal_context_selection=personal_context_selection,
            ),
            context=(port, model, goal, self.service.revision, workflow_selection,
                     personal_context_selection),
        )

    def send_once(self) -> None:
        preview = self._request_preview
        if (self._closed or self._busy or preview is None
                or not self.service.session_enabled
                or not preview.local_preview.assessment.allowed):
            return
        if not messagebox.askyesno(
            "确认请求本机计划",
            (f"将向 http://127.0.0.1:{preview.port}/v1/chat/completions 发送一次文本，"
             f"模型 ID：{preview.model_id}。\n\n已在“完整发送预览”页显示将发送的全部实际内容："
             "固定安全指令、本次用户目标，以及本次主动选择的引用资料（如有）。"
             "不会附加未选择资料、自动检索内容、文件索引、剪贴板或窗口上下文。"
             "本机服务本身可能配置网络转发。确认发送？"),
            parent=self.window,
        ):
            if preview.personal_context is not None:
                self.clear_personal_context()
            return
        token = LocalAICancelToken()
        self._request_preview = None
        # Context selections are single-request. Only the consumed request and
        # its plan retain a volatile binding; a subsequent request starts empty.
        self._personal_context_selection = None
        self.reference_status_var.set("本次资料已绑定到当前请求；不会自动带入下一次请求。")
        self._has_personal_context_in_flight = preview.personal_context is not None
        self.status_var.set("本次模型请求已提交；回答仍是不可信建议，未授权任何操作。")
        self._start_job(
            "generate", token,
            lambda: self.service.generate_plan(preview, token),
            context=preview.request_id,
        )

    def approve_and_execute(self) -> None:
        plan = self._plan
        if self._closed or self._busy or plan is None:
            return
        if not messagebox.askyesno(
            "确认本次 AI 计划",
            self._approval_text(plan),
            parent=self.window,
        ):
            return
        cancel_event = threading.Event()
        self._approval = None
        self._last_execution_report = None
        self._workflow_handoff_attempted = False
        self._execution_cancel = cancel_event
        self._set_text(self.authorized_view, "用户已确认本次计划；后台正在复核资料、偏好、会话和审批状态。")
        self._set_text(self.result_view, "尚未开始步骤；执行前仍会核验引用资料与权限。")
        self.status_var.set("用户已确认本计划一次；执行前复核在后台进行。")
        self._start_job(
            "execute", None,
            lambda: self._approve_then_execute(plan, cancel_event),
            context=plan.plan_id,
        )

    def _approve_then_execute(self, plan: ValidatedPlan, cancel_event: threading.Event):
        approval = self.service.approve_plan(plan)
        report = self.service.execute_approved_plan(plan, approval, cancel_event)
        return approval, report

    def reject_plan(self) -> None:
        plan = self._plan
        if self._closed or self._busy or plan is None:
            return
        if not messagebox.askyesno(
            "拒绝本次计划",
            "拒绝并清除此计划？不会执行任何步骤；随后可选择是否保存简短反馈。",
            parent=self.window,
        ):
            return
        try:
            self.service.reject_plan(plan)
        except AICoreError as exc:
            self.status_var.set(_CORE_ERROR_TEXT.get(exc.category, "计划已失效；没有执行步骤。"))
            return
        self._plan = None
        self._approval = None
        self._last_outcome = None
        self._last_execution_report = None
        self._set_text(self.plan_view, "用户已拒绝并清除此计划；没有执行步骤。")
        self.status_var.set("计划已拒绝；不会自动记录反馈或改变后续权限。")
        self._show_feedback("rejected")
        self._refresh_controls()

    def _confirm_workflow_handoff(self) -> None:
        if self._closed or self._busy:
            return
        if self._workflow_run_id is not None:
            if self._workflow_run_workflow_id is not None and self.on_open_workflow_run is not None:
                self.on_open_workflow_run(self._workflow_run_id, self._workflow_run_workflow_id)
            return
        plan = self._plan
        selection = plan.workflow_selection if plan is not None else None
        if (plan is None or selection is None or self._workflow_handoff_attempted
                or self._last_execution_report is None
                or self._last_execution_report.final_status != "awaiting_handoff"
                or not any(step.tool_id == TOOL_SELECTED_WORKFLOW_HANDOFF for step in plan.steps)):
            return
        if selection != self._selected_workflow or not self.service._workflow_selection_is_current(selection):
            self._workflow_handoff_attempted = True
            self._set_text(self.result_view, "所选工作流已经变化或授权失效；未创建工作流运行。请重新选择并规划。")
            self.status_var.set("工作流交接已失效；没有重试。")
            self._refresh_controls()
            return
        if self.on_start_selected_workflow is None:
            self._workflow_handoff_attempted = True
            self._set_text(self.result_view, "工作流中心不可用；未创建运行。")
            self._refresh_controls()
            return
        # Consume this handoff attempt before entering modal UI. Reopening or a
        # delayed callback cannot create a second workflow run from the same AI approval.
        self._workflow_handoff_attempted = True
        self._refresh_controls()
        try:
            run_id = self.on_start_selected_workflow(selection)
        except Exception:
            run_id = None
            self._set_text(self.result_view, "工作流启动状态无法确认；不会从此 AI 计划自动重试。请在工作流中心核实运行历史。")
            self.status_var.set("工作流交接结果未知；没有自动重试。")
            return
        if not isinstance(run_id, str) or not run_id or len(run_id) > 80:
            self._set_text(
                self.result_view,
                "未收到运行 ID：用户可能取消了原工作流确认，或启动前复核未通过。没有自动重试。",
            )
            self.status_var.set("未确认创建工作流运行；可重新规划后再决定。")
            return
        self._workflow_run_id = run_id
        self._workflow_run_workflow_id = selection.workflow_id
        self._set_text(
            self.result_view,
            f"原工作流中心已返回运行 ID：{run_id}\n启动请求已提交；这不表示工作流完成。\n正在读取原工作流运行状态。",
        )
        self.status_var.set("工作流启动已由用户在原界面确认；审批、权限和实际结果仍由原工作流执行器管理。")
        self._schedule_workflow_status_poll()
        self._refresh_controls()

    def _schedule_workflow_status_poll(self) -> None:
        if self._closed or self._workflow_run_id is None or self._workflow_status_poll_id is not None:
            return
        try:
            self._workflow_status_poll_id = self.window.after(5000, self._poll_workflow_status)
        except tk.TclError:
            self._workflow_status_poll_id = None

    def _poll_workflow_status(self) -> None:
        self._workflow_status_poll_id = None
        if self._closed or self._workflow_run_id is None:
            return
        try:
            status = (self.workflow_run_status_provider(self._workflow_run_id)
                      if self.workflow_run_status_provider else None)
        except Exception:
            status = None
        if not isinstance(status, dict):
            self._set_text(self.result_view, "工作流运行状态当前无法读取；请在工作流中心核实。")
            self.status_var.set("工作流状态未知；不会自动重启或重试。")
            self._schedule_workflow_status_poll()
            return
        lines = [
            f"工作流运行状态：{self._status_label(str(status.get('state', 'unknown')))}",
            f"运行 ID：{str(status.get('run_id', ''))[:80]}",
            f"工作流：{str(status.get('workflow_name', '未知'))[:100]} v{status.get('workflow_version', '?')}",
            "步骤状态：",
        ]
        for item in status.get("steps", ())[:8]:
            if isinstance(item, dict):
                lines.append(
                    f"  {str(item.get('step_id', ''))[:40]}｜{str(item.get('type', 'unknown'))[:40]}｜"
                    f"{self._status_label(str(item.get('state', 'unknown')))}｜核验 {str(item.get('verification_status', 'unknown'))[:40]}"
                )
        lines.append("需要工作流内部审批时，请打开原工作流中心；本地 AI 不代替该审批。")
        self._set_text(self.result_view, "\n".join(lines))
        self.status_var.set(f"工作流当前状态：{self._status_label(str(status.get('state', 'unknown')))}。")
        if status.get("state") not in {"completed", "failed", "cancelled", "skipped", "unknown", "needs_review"}:
            self._schedule_workflow_status_poll()

    @staticmethod
    def _approval_text(plan: ValidatedPlan) -> str:
        lines = [
            "请确认本次最多 5 步的 ac_plan.v2。模型建议不是授权；此确认只授权当前计划一次。",
            f"计划说明：{plan.goal_summary}",
        ]
        for index, step in enumerate(plan.steps, 1):
            spec = TOOL_PRESENTATION[step.tool_id]
            lines.extend((
                f"\n{index}. {spec['name']}（{step.tool_id}）",
                f"模型理由（不可信文本）：{step.reason}",
                f"实际调用：{spec['method']}",
                f"读取范围：{spec['source']}；{spec['scope']}",
                f"预计结果：{spec['expected']}",
            ))
        if any(step.tool_id == TOOL_SELECTED_WORKFLOW_HANDOFF for step in plan.steps):
            lines.append(
                "\n工作流交接：本次 AI 确认仅允许生成一个待复核交接，不会启动工作流。"
                "随后原工作流中心会再次展示完整定义并要求单独确认；工作流内部审批仍由原界面处理。"
            )
        lines.extend((f"\n限制：{plan.limitations}", "\n确认批准本计划一次？"))
        return "\n".join(lines)

    @classmethod
    def _format_authorized_plan(cls, plan: ValidatedPlan, approval: PlanApproval) -> str:
        return (
            "用户已明确批准此计划一次。授权不是模型签名，也不会转移到其他计划或会话。\n"
            f"计划 ID：{plan.plan_id}\n审批 ID：{approval.approval_id}\n"
            f"授权步骤数：{len(plan.steps)}（最多 3）\n\n"
            + cls._format_validated_plan(plan)
            + "\n\n执行前仍会逐步复核：当前会话、计划身份、单次审批、取消状态与设备资源。"
        )

    def cancel(self) -> None:
        if not self._busy:
            if self._request_preview is not None:
                self.service.cancel_request()
                self._request_preview = None
                self._job_context = None
                self._personal_context_selection = None
                self._has_personal_context_in_flight = False
                self.reference_status_var.set("取消后本次待发资料已清除。")
                self._set_text(self.request_view, "预览已取消；未发送模型请求。")
                self.status_var.set("发送预览已取消；尚未发送用户目标。")
                self._refresh_controls()
            elif self._has_personal_context_in_flight or self._personal_context_selection is not None:
                self.clear_personal_context()
            return
        if self._active_token is not None:
            disposition = self._active_token.cancel()
            self.status_var.set(
                "请求已取消；提示尚未发送。" if disposition == "prompt_not_sent"
                else "本应用已中断连接；模型服务可能仍在处理，外部结果未知，不会重试。"
            )
        if self._execution_cancel is not None:
            self._execution_cancel.set()
            self.status_var.set("已请求取消；正在读取的只读步骤会安全收尾，后续步骤停止。")
        if self._has_personal_context_in_flight:
            self._personal_context_selection = None
            self._has_personal_context_in_flight = False
            self.reference_status_var.set("取消后本次参考资料已清除；请求结果可能未知。")
            try:
                self.service.context_changed()
            except AICoreError:
                pass
            self._request_preview = None
            self._plan = None
            self._approval = None
            self._clear_staged_views("本次资料已清除；若请求已发送，外部结果仍可能未知。")

    def clear(self) -> None:
        if self._busy or self._closed:
            return
        try:
            self.service.context_changed(reload_models=True)
        except AICoreError:
            pass
        self._request_preview = None
        self._plan = None
        self._approval = None
        self._last_outcome = None
        self._last_execution_report = None
        self._job_context = None
        self._personal_context_selection = None
        self._has_personal_context_in_flight = False
        self.reference_status_var.set("未选择资料；不会自动检索或附加私人内容。")
        self._show_feedback(None)
        self._suppress_context_events = True
        try:
            self.goal_text.delete("1.0", tk.END)
            self.goal_text.edit_modified(False)
            self.port_var.set("")
            self.model_var.set("")
            self.model_box.configure(values=())
        finally:
            self._suppress_context_events = False
        self._clear_staged_views("本次目标、预览、模型建议、计划和结果已从界面清除。")
        self._refresh_controls()

    def _start_job(
        self,
        action: str,
        token: LocalAICancelToken | None,
        function: Callable[[], object],
        *,
        context: object,
    ) -> None:
        if self._closed or self._busy:
            return
        self._busy = True
        self._busy_action = action
        self._active_token = token
        self._job_context = context
        self._job_started_at = time.monotonic()
        self._refresh_controls()
        mailbox = self._mailbox

        def worker_main() -> None:
            try:
                value = function()
                outcome = ("ok", action, value)
            except (AICoreError, LocalAIError) as exc:
                outcome = ("error", action, exc)
            except Exception:
                # Do not stringify exceptions: they can contain private paths or
                # user/model text from an unexpected dependency boundary.
                outcome = ("unexpected", action, None)
            finally:
                if self.on_worker_finished is not None:
                    try:
                        self.on_worker_finished(threading.current_thread())
                    except Exception:
                        pass
            mailbox.publish(outcome)

        worker = threading.Thread(
            target=worker_main, name="SuperBrainAICoreOneShot", daemon=False,
        )
        self._worker = worker
        if self.on_worker_started is not None:
            try:
                self.on_worker_started(worker)
            except Exception:
                pass
        try:
            worker.start()
        except RuntimeError:
            self._busy = False
            self._active_token = None
            self._execution_cancel = None
            self._worker = None
            if self.on_worker_finished is not None:
                try:
                    self.on_worker_finished(worker)
                except Exception:
                    pass
            self.status_var.set("本地工作线程无法启动；没有提交工具步骤。")
            self._refresh_controls()
            self._notify_state_change()
            return
        self._schedule_poll()
        self._notify_state_change()

    def _schedule_poll(self) -> None:
        if not self._closed and self._busy and self._poll_id is None:
            self._poll_id = self.window.after(100, self._poll_job)

    def _poll_job(self) -> None:
        self._poll_id = None
        if self._closed:
            return
        try:
            outcome = self._mailbox.queue.get_nowait()
        except queue.Empty:
            token = self._active_token
            if token is not None and token.prompt_send_started:
                self.status_var.set("本机模型请求可能已发送；等待本次响应。取消后结果可能未知。")
            self._schedule_poll()
            return
        self._busy = False
        action = self._busy_action
        self._busy_action = ""
        self._active_token = None
        self._execution_cancel = None
        self._worker = None
        self._handle_outcome(outcome)
        self._refresh_controls()
        self._notify_state_change()

    def _handle_outcome(self, outcome: tuple[str, str, object]) -> None:
        state, action, value = outcome
        if state == "unexpected":
            self.status_var.set("本次操作未能完成；原始异常和用户文本未保存。")
            if action == "execute":
                self._set_text(self.result_view, "执行结果未知；未自动重试。请检查后再决定是否重新规划。")
            elif action == "generate":
                self._set_text(self.raw_view, "模型请求结果未知或无法安全读取；未授权执行任何步骤。")
            return
        if state == "error":
            category = getattr(value, "category", "unknown")
            if isinstance(value, LocalAIError):
                message = _LOCAL_AI_ERROR_TEXT.get(category, "本机 AI 请求失败或状态未知；没有自动重试。")
                if action == "generate" and value.result_unknown:
                    self._set_text(self.raw_view, "请求可能已发送；外部结果未知。未执行任何计划，也不会自动重试。")
                self.status_var.set(message)
            elif isinstance(value, AICoreError):
                self.status_var.set(_PERSONAL_CONTEXT_ERROR_TEXT.get(
                    category, _CORE_ERROR_TEXT.get(category, "本次操作的授权或状态无法确认。"),
                ))
                if action == "execute":
                    self._plan = None
                    self._approval = None
                    self._set_text(self.authorized_view, "执行前复核失败；没有确认执行步骤。")
            else:
                self.status_var.set("操作失败；未显示或保存异常正文。")
            return
        if action == "models":
            models = value
            if (not isinstance(models, tuple)
                    or any(type(model_id) is not str or not model_id for model_id in models)):
                self._suppress_context_events = True
                try:
                    self.model_box.configure(values=())
                    self.model_var.set("")
                finally:
                    self._suppress_context_events = False
                self.status_var.set("本机模型清单结果格式无效；未选择模型。")
                return
            self._suppress_context_events = True
            try:
                self.model_box.configure(values=models)
                self.model_var.set("")
            finally:
                self._suppress_context_events = False
            self.status_var.set(
                f"已从本机服务读取 {len(models)} 个模型；请选择一个。读取清单没有发送用户目标。"
                if models else "本机服务可连接但未报告模型；未发送用户目标。"
            )
            return
        if action == "preview":
            if not isinstance(value, AICoreRequestPreview):
                self.status_var.set("请求预览格式异常。")
                return
            if not self.service.session_enabled:
                self.service.cancel_request()
                self.status_var.set("AI 会话已变化；预览已作废。")
                return
            current_goal = self.goal_text.get("1.0", "end-1c")
            current = (
                self.port_var.get(), self.model_var.get(), current_goal,
                self.service.revision, self._selected_workflow,
                self._personal_context_selection,
            )
            if current != self._job_context:
                self.service.cancel_request()
                self.status_var.set("目标、模型或会话在预览期间变化；请重新预览。")
                return
            self._request_preview = value
            assessment = value.local_preview.assessment
            display = (
                f"目标地址：http://127.0.0.1:{value.port}/v1/chat/completions\n"
                f"模型 ID：{value.model_id}\n"
                f"实际发送字符串 UTF-8：{value.local_preview.input_bytes} 字节\n"
                f"资源准入：{'允许进入逐次确认' if assessment.allowed else '已阻止'}\n"
                f"资源状态：{assessment.device_state}\n"
                "消息：单条 user 纯文本；无 tools/function calling；不会附加应用上下文。\n"
                "下面是将发送的完整实际字符串（含固定安全指令和用户目标）：\n\n"
                f"{value.prompt}"
            )
            self._set_text(self.request_view, display)
            self.status_var.set(
                "ac_plan.v2 完整发送内容已显示，包含本次选择的资料（如有）；"
                "未发送工作流名称、目标 ID 或路径。只有再次确认才会发送。"
            )
            return
        if action == "generate":
            if not isinstance(value, ModelPlanOutcome):
                self.status_var.set("模型响应结构无效。")
                return
            self._last_outcome = value
            self._last_execution_report = None
            self._workflow_handoff_attempted = False
            self._show_feedback(None)
            self._set_text(self.raw_view, value.raw_answer)
            if value.plan is None:
                code = value.validation_error or "invalid_json"
                raw_display = value.raw_answer
                if code == "answer_size_invalid" and not raw_display:
                    raw_display = "回复超过 16 KiB 上限，已拒绝且未显示。"
                self._set_text(self.raw_view, raw_display)
                self._set_text(
                    self.plan_view,
                    "规划失败，请人工修改目标重试。\n"
                    "模型建议整体未通过严格协议校验；没有任何工具执行。\n"
                    f"拒绝类别：{code}（{_PROTOCOL_ERROR_TEXT.get(code, '计划格式无效。')}）",
                )
                self._plan = None
                self._approval = None
                self.status_var.set(f"模型建议不符合 {PLAN_PROTOCOL_V2}；未生成可执行计划。")
                return
            self._plan = value.plan
            self._approval = None
            self._set_text(self.plan_view, self._format_validated_plan(value.plan))
            self.status_var.set("结构化计划已通过 ac_plan.v2 白名单校验；尚未批准，也未执行。")
            return
        if action == "execute":
            if (not isinstance(value, tuple) or len(value) != 2
                    or not isinstance(value[0], PlanApproval)
                    or not isinstance(value[1], PlanExecutionReport)):
                self._set_text(self.result_view, "执行报告状态未知。")
                self.status_var.set("执行状态未知；不会自动重试。")
                return
            self._approval = value[0]
            report = value[1]
            if self._plan is not None:
                self._set_text(self.authorized_view, self._format_authorized_plan(self._plan, value[0]))
            self._set_text(self.result_view, self._format_execution(report))
            self._last_execution_report = report
            self._approval = None
            if report.final_status == "awaiting_handoff":
                self.status_var.set("AI 计划只读步骤已结束；等待你转到原工作流中心复核并单独确认启动。")
            else:
                self.status_var.set(f"本次计划结束：{self._status_label(report.final_status)}。实际事实已与模型建议分开展示。")
                self._show_feedback("completed" if report.final_status == "completed" else None)

    @staticmethod
    def _format_validated_plan(plan: ValidatedPlan) -> str:
        lines = [
            "已校验计划（由应用白名单解析；不是用户授权，也未执行）",
            f"协议：{plan.version}",
            f"计划 ID：{plan.plan_id}",
            f"计划摘要（模型建议）：{plan.goal_summary}",
            f"限制（模型建议）：{plan.limitations}",
            "",
            "计划步骤：",
        ]
        for index, step in enumerate(plan.steps, 1):
            spec = TOOL_PRESENTATION[step.tool_id]
            lines.extend((
                f"\n{index}. {spec['name']} [{step.step_id}]",
                f"固定工具：{step.tool_id}",
                f"模型理由（未信任）：{step.reason}",
                f"执行方法：{spec['method']}",
                f"证据来源：{spec['source']}",
                f"只读范围：{spec['scope']}",
                f"预计结果（不是执行事实）：{spec['expected']}",
            ))
        if plan.workflow_selection is not None and any(
            step.tool_id == TOOL_SELECTED_WORKFLOW_HANDOFF for step in plan.steps
        ):
            selected = plan.workflow_selection
            lines.extend((
                "\n用户本机选择的工作流：",
                f"名称：{selected.name}；定义版本：v{selected.version}；授权指纹已绑定。",
                "定义步骤（类型摘要）：" + ("；".join(selected.step_summary) or "不可用"),
                "潜在副作用边界：" + (
                    "此工作流包含工作空间启动步骤；必须再次经过原工作流完整预览、用户启动确认及内部审批。"
                    if selected.has_workspace_launch else
                    "工作流是否存在其他既有副作用，以该工作流原定义和原审批流程为准。"
                ),
                "工作流名称、ID、版本、路径和权限细节没有发送给模型。",
            ))
        lines.extend((
            f"\n安全边界：最多 {5 if plan.version == PLAN_PROTOCOL_V2 else 3} 步；"
            "固定白名单，不接受模型动态动作、路径、网址或脚本。",
            "AI 计划批准与工作流启动确认、工作流内部审批相互独立。",
        ))
        return "\n".join(lines)

    @classmethod
    def _format_execution(cls, report: PlanExecutionReport) -> str:
        lines = [f"实际执行结果｜计划 {report.plan_id}｜总体：{cls._status_label(report.final_status)}"]
        for step in report.steps:
            lines.extend((
                f"\n步骤 {step.step_id}｜{cls._status_label(step.status)}｜{step.tool_id}",
                f"实际调用：{step.method or '未调用'}",
                f"实际事实：{step.summary}",
            ))
            lines.extend(f"  · {fact}" for fact in step.facts[:64])
        if not report.steps:
            lines.append("没有可确认的步骤结果。")
        return "\n".join(lines)

    @staticmethod
    def _status_label(value: str) -> str:
        return {
            "completed": "完成",
            "awaiting_handoff": "等待原工作流中心复核",
            "awaiting_approval": "等待原工作流审批",
            "queued": "排队中",
            "running": "运行中",
            "needs_review": "需要人工核实",
            "skipped": "未启动",
            "unknown": "未知 / 待复核",
            "failed": "失败",
            "cancelled": "取消",
            "not_run": "未执行",
        }.get(value, "未知 / 待复核")

    @staticmethod
    def _set_text(widget: tk.Text, value: str) -> None:
        try:
            widget.configure(state="normal")
            widget.delete("1.0", tk.END)
            widget.insert("1.0", value)
            widget.configure(state="disabled")
        except tk.TclError:
            pass

    def _refresh_controls(self) -> None:
        if self._closed:
            return
        enabled = self.service.session_enabled
        busy = self._busy
        self.enabled_var.set(enabled)
        self.port_entry.configure(state="disabled" if busy or not enabled else "normal")
        self.model_box.configure(state="disabled" if busy or not enabled else "readonly")
        self.workflow_box.configure(state="disabled" if busy else "readonly")
        self.workflow_refresh_button.configure(state="disabled" if busy else "normal")
        self.goal_text.configure(state="disabled" if busy else "normal")
        self.enabled_check.configure(state="disabled" if busy else "normal")
        self.reference_button.configure(
            state="normal" if enabled and not busy and self.personal_context_service is not None else "disabled",
        )
        self.clear_reference_button.configure(
            state="normal" if not busy and self._has_personal_context_in_flight else "disabled",
        )
        self.preferences_button.configure(
            state="normal" if not busy and self.collaboration_preferences_store is not None else "disabled",
        )
        self.models_button.configure(state="normal" if enabled and not busy else "disabled")
        has_model = bool(self.model_var.get())
        has_goal = bool(self.goal_text.get("1.0", "end-1c").strip())
        self.preview_button.configure(state="normal" if enabled and not busy and has_model and has_goal else "disabled")
        can_send = bool(
            self._request_preview is not None
            and self._request_preview.local_preview.assessment.allowed
            and enabled and not busy
        )
        self.send_button.configure(state="normal" if can_send else "disabled")
        self.approve_button.configure(state="normal" if enabled and not busy and self._plan is not None else "disabled")
        self.reject_button.configure(state="normal" if not busy and self._plan is not None else "disabled")
        handoff_ready = bool(
            enabled and not busy and self._plan is not None
            and self._last_execution_report is not None
            and self._last_execution_report.final_status == "awaiting_handoff"
            and self._plan.workflow_selection is not None
            and not self._workflow_handoff_attempted
        )
        has_run = self._workflow_run_id is not None
        self.workflow_handoff_button.configure(
            text="打开原工作流进度 / 审批" if has_run else "转到原工作流中心复核…",
            state="normal" if (has_run or handoff_ready) and not busy else "disabled",
        )
        self.cancel_button.configure(
            state="normal" if busy or self._request_preview is not None
            or self._personal_context_selection is not None else "disabled",
        )
        self.clear_button.configure(state="disabled" if busy else "normal")

    def shared_local_ai_state_changed(self) -> None:
        """Called by the app when the existing manual G5 panel toggles/closes."""
        if self._closed:
            return
        old_revision = self._known_session_revision
        self.service.local_ai_state_changed()
        now_enabled = self.service.session_enabled
        new_revision = self.service.local_ai.session_revision
        if new_revision != old_revision and not now_enabled:
            self._request_preview = None
            self._plan = None
            self._approval = None
            self._clear_sensitive_views()
            self.status_var.set("共享本地 AI 会话发生变化；计划与授权已废弃，请重新启用。")
        self._known_session_revision = new_revision
        self._refresh_controls()

    def _notify_state_change(self) -> None:
        if self.on_state_change is not None:
            try:
                self.on_state_change()
            except Exception:
                pass

    def close(self, *, confirm_busy: bool = True) -> None:
        if self._closed:
            return
        if self._busy and confirm_busy:
            sent = bool(self._active_token and self._active_token.prompt_send_started)
            message = (
                "请求可能已发送；关闭后外部结果未知，应用不会重试。关闭将清空本窗口的目标与结果。"
                if sent else
                "当前只读步骤可能正在收尾；关闭会取消后续步骤并清空本窗口内容。"
            )
            if not messagebox.askyesno("关闭 AI 计划窗口", message, parent=self.window):
                return
        self._closed = True
        if self._poll_id is not None:
            try:
                self.window.after_cancel(self._poll_id)
            except tk.TclError:
                pass
            self._poll_id = None
        if self._workflow_status_poll_id is not None:
            try:
                self.window.after_cancel(self._workflow_status_poll_id)
            except tk.TclError:
                pass
            self._workflow_status_poll_id = None
        self._mailbox.close()
        if self._active_token is not None:
            self._active_token.cancel()
        if self._execution_cancel is not None:
            self._execution_cancel.set()
        self.service.close_session()
        for widget in (self.goal_text, self.request_view, self.raw_view, self.plan_view,
                       self.authorized_view, self.result_view, self.capability_view):
            try:
                if isinstance(widget, tk.Text):
                    widget.configure(state="normal")
                    widget.delete("1.0", tk.END)
            except tk.TclError:
                pass
        self._request_preview = None
        self._plan = None
        self._approval = None
        self._last_outcome = None
        self._last_execution_report = None
        self._job_context = None
        self._personal_context_selection = None
        self._has_personal_context_in_flight = False
        self.reference_status_var.set("")
        self.feedback_status_var.set("")
        self._show_feedback(None)
        try:
            self.window.destroy()
        except tk.TclError:
            pass
        self._notify_state_change()
        if self.on_close is not None:
            self.on_close()

