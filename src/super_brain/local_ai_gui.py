"""On-demand Tk UI for the local AI experiment; no network work on Tk thread."""

from __future__ import annotations

import queue
import threading
import time
import tkinter as tk
from tkinter import messagebox, ttk
from typing import Callable

from .local_ai import (
    MAX_PROMPT_BYTES,
    LocalAICancelToken,
    LocalAIError,
    LocalAIRequestPreview,
    LocalAIRequestResult,
    LocalAIService,
    format_available_memory,
)


class _ResultMailbox:
    """Drop late worker results after the window closes; never calls Tk from a worker."""

    def __init__(self) -> None:
        self.queue: queue.Queue[tuple[str, str, object]] = queue.Queue(maxsize=1)
        self._lock = threading.Lock()
        self._closed = False

    def publish(self, result: tuple[str, str, object]) -> None:
        with self._lock:
            if self._closed:
                return
            try:
                self.queue.put_nowait(result)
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


class LocalAIWindow:
    def __init__(self, master: tk.Misc, service: LocalAIService,
                 *, on_close: Callable[[], None] | None = None):
        self.service = service
        self.on_close = on_close
        self.on_state_change: Callable[[], None] | None = None
        self._closed = False
        self._busy = False
        self._active_token: LocalAICancelToken | None = None
        self._poll_id: str | None = None
        self._preview: LocalAIRequestPreview | None = None
        self._mailbox = _ResultMailbox()
        self._job_started_at = 0.0

        self.window = tk.Toplevel(master)
        self.window.title("本地 AI（实验）")
        self.window.geometry("900x720")
        self.window.minsize(760, 580)
        self.window.transient(master.winfo_toplevel())
        self.window.protocol("WM_DELETE_WINDOW", self.close)
        self.enabled_var = tk.BooleanVar(value=service.enabled)
        self._known_session_revision = service.session_revision
        self.port_var = tk.StringVar(value="")
        self.model_var = tk.StringVar(value="")
        self.status_var = tk.StringVar(
            value="未连接；只有点击“读取本机模型”时才访问 127.0.0.1。",
        )
        self._build()
        self._refresh_controls()

    def _build(self) -> None:
        frame = ttk.Frame(self.window, padding=12)
        frame.pack(fill="both", expand=True)
        ttk.Label(
            frame,
            text=("实验功能默认关闭。只接受本窗口手动输入的纯文本；模型建议仅显示为文字，"
                  "不会调用技能、命令、文件、工作流或剪贴板。"),
            wraplength=850,
        ).pack(anchor="w", pady=(0, 8))
        ttk.Label(
            frame,
            text=("连接范围固定为 http://127.0.0.1:<端口>。本应用不访问云端，但仅凭本机地址"
                  "无法证明外部推理服务自身没有网络转发；请只使用可信且离线配置的服务。"),
            wraplength=850,
        ).pack(anchor="w", pady=(0, 10))

        settings = ttk.LabelFrame(frame, text="本次本机服务", padding=8)
        settings.pack(fill="x")
        self.enabled_check = ttk.Checkbutton(
            settings,
            text="启用本地 AI 试用（仅本窗口有效；关闭窗口后自动关闭）",
            variable=self.enabled_var, command=self._toggle_enabled,
        )
        self.enabled_check.grid(row=0, column=0, columnspan=4, sticky="w", pady=(0, 5))
        ttk.Label(settings, text="本机端口").grid(row=1, column=0, sticky="w")
        self.port_entry = ttk.Entry(settings, textvariable=self.port_var, width=10)
        self.port_entry.grid(row=1, column=1, sticky="w", padx=(6, 14))
        ttk.Label(settings, text="模型 ID").grid(row=1, column=2, sticky="w")
        self.model_box = ttk.Combobox(
            settings, textvariable=self.model_var, state="readonly", width=46,
        )
        self.model_box.grid(row=1, column=3, sticky="ew", padx=(6, 8))
        self.model_box.bind("<<ComboboxSelected>>", self._inputs_changed)
        self.models_button = ttk.Button(settings, text="读取本机模型", command=self.load_models)
        self.models_button.grid(row=1, column=4, sticky="ew")
        settings.columnconfigure(3, weight=1)
        self.port_var.trace_add("write", self._inputs_changed)

        ttk.Label(frame, textvariable=self.status_var, wraplength=850).pack(fill="x", pady=(8, 6))
        self.resource_var = tk.StringVar(value="设备状态：未知；尚未读取新鲜状态。")
        ttk.Label(frame, textvariable=self.resource_var, wraplength=850).pack(fill="x", pady=(0, 8))

        input_frame = ttk.LabelFrame(frame, text="手动输入的试用文本（最多 8 KiB UTF-8）", padding=6)
        input_frame.pack(fill="both", expand=True)
        self.prompt_text = tk.Text(input_frame, height=8, wrap="word", undo=True)
        self.prompt_text.pack(fill="both", expand=True)
        self.prompt_text.bind("<<Modified>>", self._prompt_modified)
        self._prompt_modified_flag = False

        controls = ttk.Frame(frame)
        controls.pack(fill="x", pady=(8, 5))
        self.preview_button = ttk.Button(
            controls, text="检查资源并预览发送范围", command=self.prepare_preview,
        )
        self.preview_button.pack(side="left")
        self.send_button = ttk.Button(
            controls, text="本次发送", command=self.send_once,
        )
        self.send_button.pack(side="left", padx=7)
        self.cancel_button = ttk.Button(controls, text="取消请求", command=self.cancel_request)
        self.cancel_button.pack(side="left")
        ttk.Button(controls, text="清除文本与预览", command=self.clear_content).pack(side="right")

        preview_frame = ttk.LabelFrame(frame, text="预览 / 本次结果（仅保留在当前窗口内存）", padding=6)
        preview_frame.pack(fill="both", expand=True, pady=(4, 0))
        self.preview_text = tk.Text(preview_frame, height=8, wrap="word", state="disabled")
        self.preview_text.pack(fill="both", expand=True)
        ttk.Label(
            frame,
            text="取消已发出的请求只会中断本应用侧连接；外部服务可能继续推理，结果将视为未知。"
                  "关闭面板不会结束或卸载外部模型。",
            wraplength=850,
        ).pack(anchor="w", pady=(8, 0))

    def _toggle_enabled(self) -> None:
        if self._closed:
            return
        enabled = bool(self.enabled_var.get())
        self.service.set_enabled(enabled)
        self._known_session_revision = self.service.session_revision
        self._discard_preview()
        self.model_var.set("")
        self.model_box.configure(values=())
        self.resource_var.set("设备状态：未知；点击“检查资源并预览发送范围”读取已有新鲜样本。")
        if enabled:
            self.status_var.set("已启用（仅本窗口）；尚未连接。没有自动请求或模型扫描。")
        else:
            self.status_var.set("已关闭；后续不再发起请求。")
        self._refresh_controls()
        self._notify_state_change()

    def sync_shared_state(self) -> None:
        """Refresh this panel after the shared local-AI service changes elsewhere."""
        if self._closed:
            return
        revision = self.service.session_revision
        if revision != self._known_session_revision:
            self._known_session_revision = revision
            self._discard_preview()
            self.enabled_var.set(self.service.enabled)
            self.model_var.set("")
            self.model_box.configure(values=())
            self._set_preview_text("")
            self.status_var.set(
                "共享本机 AI 会话已变化；请重新启用并读取模型清单。"
                if self.service.enabled else "共享本机 AI 会话已关闭。"
            )
        self._refresh_controls()

    def has_prompt_text(self) -> bool:
        """Return whether this volatile window currently contains user text."""
        if self._closed:
            return False
        try:
            return bool(self.prompt_text.get("1.0", "end-1c"))
        except tk.TclError:
            return False

    def set_prompt_text(self, text: str) -> None:
        """Prefill a user-requested draft without enabling or sending anything."""
        if not isinstance(text, str):
            raise TypeError("手动输入必须是文本")
        try:
            size = len(text.encode("utf-8", errors="strict"))
        except UnicodeEncodeError:
            raise ValueError("手动输入不能按 UTF-8 编码") from None
        if size > MAX_PROMPT_BYTES:
            raise ValueError("手动输入超过 8 KiB 上限")
        if self._closed or self._busy:
            raise RuntimeError("本地 AI 面板关闭中或有请求正在处理")
        self._discard_preview()
        try:
            self.prompt_text.configure(state="normal")
            self.prompt_text.delete("1.0", tk.END)
            self.prompt_text.insert("1.0", text)
            self.prompt_text.edit_modified(False)
        except tk.TclError as exc:
            raise RuntimeError("无法填入本地 AI 面板") from exc
        self._set_preview_text("")
        self.status_var.set("已从主界面转入手动草稿；尚未启用、预览或发送。")
        self._refresh_controls()
        self._notify_state_change()

    def _inputs_changed(self, *_args) -> None:
        self._discard_preview()
        if self._preview is None and not self._busy and not self._closed:
            self._set_preview_text("")
        self._refresh_controls()
        self._notify_state_change()

    def _prompt_modified(self, _event=None) -> None:
        if self.prompt_text.edit_modified():
            self.prompt_text.edit_modified(False)
            self._discard_preview()
            self._set_preview_text("")
            self._refresh_controls()

    def load_models(self) -> None:
        if self._closed or not self.service.enabled or self._busy:
            return
        port = self.port_var.get()
        token = LocalAICancelToken()
        service = self.service
        self.status_var.set("正在连接固定的本机地址并读取模型清单；不会发送试用文本。")
        self._start_job("models", token, lambda: service.list_models(port, token), context=port)

    def prepare_preview(self) -> None:
        if self._closed or not self.service.enabled or self._busy:
            return
        port = self.port_var.get()
        model = self.model_var.get()
        prompt = self.prompt_text.get("1.0", "end-1c")
        service = self.service
        self.status_var.set("正在只读检查现有设备样本并准备本次发送预览。")
        token = LocalAICancelToken()
        self._start_job(
            "preview", token,
            lambda: service.prepare_preview(port, model, prompt),
            context=(port, model, prompt),
        )

    def send_once(self) -> None:
        preview = self._preview
        if (self._closed or not self.service.enabled or self._busy
                or preview is None or not preview.assessment.allowed):
            return
        prompt = self.prompt_text.get("1.0", "end-1c")
        try:
            prompt_bytes = len(prompt.encode("utf-8", errors="strict"))
        except UnicodeEncodeError:
            messagebox.showwarning("输入文本无效", "文本无法按 UTF-8 编码。", parent=self.window)
            return
        if prompt_bytes > MAX_PROMPT_BYTES:
            messagebox.showwarning("文本过大", "单次输入不得超过 8 KiB UTF-8。", parent=self.window)
            return
        if not messagebox.askyesno(
            "确认本次发送",
            f"本次将把 {prompt_bytes} 字节文本发送到 http://127.0.0.1:{preview.port}"
            f"/v1/chat/completions，模型 ID 为“{preview.model_id}”。\n\n"
            "请求正文只含这段文本、所选模型 ID 和 user 消息；不会调用工具或保存历史。\n"
            "本机服务的内部网络行为仍由外部运行时负责。确定发送吗？",
            parent=self.window,
        ):
            return
        token = LocalAICancelToken()
        port = self.port_var.get()
        model = self.model_var.get()
        service = self.service
        self._preview = None
        self._set_preview_text("本次请求正在处理。输入文本不会写入本地记录。")
        self.status_var.set("正在确认模型与设备状态；文本尚未发送。")
        self._start_job(
            "chat", token,
            lambda: service.execute_preview(
                preview, port=port, model_id=model,
                prompt=prompt, token=token,
            ),
            context=(preview.input_bytes, preview.assessment),
        )

    def cancel_request(self) -> None:
        token = self._active_token
        if token is None:
            if self._preview is not None:
                self._discard_preview()
                self.status_var.set("预览已取消；没有发送文本。")
                self._set_preview_text("")
            return
        disposition = token.cancel()
        if disposition == "prompt_not_sent":
            self.status_var.set("已取消；试用文本尚未发送。")
        else:
            self.status_var.set("已中断本应用侧连接；外部服务可能仍在处理，结果未知。")
        self.cancel_button.configure(state="disabled")

    def clear_content(self) -> None:
        if self._busy:
            return
        self._discard_preview()
        self.prompt_text.delete("1.0", tk.END)
        self.prompt_text.edit_modified(False)
        self._set_preview_text("")
        self.status_var.set("已清除当前窗口中的文本与预览。")
        self._refresh_controls()

    def _start_job(self, kind: str, token: LocalAICancelToken,
                   function: Callable[[], object], *, context: object) -> None:
        if self._closed or self._busy:
            return
        self._busy = True
        self._active_token = token
        self._job_kind = kind
        self._job_context = context
        self._job_started_at = time.monotonic()
        self._refresh_controls()
        self._notify_state_change()
        mailbox = self._mailbox

        def run() -> None:
            try:
                outcome = ("ok", kind, function())
            except LocalAIError as exc:
                outcome = ("error", kind, exc)
            except Exception:
                outcome = ("unexpected", kind, None)
            mailbox.publish(outcome)

        self._worker = threading.Thread(
            target=run, name="SuperBrainLocalAIRequest", daemon=True,
        )
        self._worker.start()
        self._schedule_poll()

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
            if token is not None:
                phase = token.phase
                if phase in {"sending_prompt", "awaiting_model_response", "reading_prompt_response"}:
                    self.status_var.set("本机请求已发送；等待文本回答。取消后外部服务可能仍会继续处理。")
                elif phase == "checking_models":
                    self.status_var.set("正在复核本机模型清单；试用文本尚未发送。")
            self._schedule_poll()
            return
        self._busy = False
        self._active_token = None
        self._worker = None
        self._handle_outcome(outcome)
        self._refresh_controls()
        self._notify_state_change()

    def _handle_outcome(self, outcome: tuple[str, str, object]) -> None:
        state, kind, value = outcome
        if state == "unexpected":
            self.status_var.set("操作未能完成；未保存请求内容或原始异常。")
            return
        if state == "error":
            assert isinstance(value, LocalAIError)
            self.status_var.set(value.safe_message if hasattr(value, "safe_message") else str(value))
            if kind == "models":
                self.model_box.configure(values=())
                self.model_var.set("")
                if value.category in {"connection_error", "timeout", "service_incompatible"}:
                    self.status_var.set("未连接：本机服务未运行、未安装或接口不兼容。")
            elif kind == "chat" and value.result_unknown:
                self._set_preview_text(
                    "请求结果未知。本机服务可能仍在处理；本应用没有自动重试。"
                    "原始输入和错误响应均未保存。",
                )
            if kind == "chat":
                lines = [
                    str(value),
                    f"错误类别：{value.category}",
                    f"输入：{value.input_bytes if value.input_bytes is not None else '未知'} 字节 UTF-8",
                    ("首响应：" + (f"{value.first_response_ms:.0f} ms" if value.first_response_ms is not None
                                    else "未收到响应")),
                    ("完整耗时：" + (f"{value.elapsed_ms:.0f} ms" if value.elapsed_ms is not None
                                    else f"{(time.monotonic() - self._job_started_at) * 1000:.0f} ms")),
                ]
                if value.end_assessment is not None:
                    lines.append(
                        f"结束设备状态：{value.end_assessment.device_state}；"
                        f"估算可用内存：{format_available_memory(value.end_assessment.available_memory_bytes)}"
                    )
                lines.append(
                    "外部请求结果：" + ("未知，可能仍在处理中" if value.result_unknown else "未确认成功")
                    + "。请求正文和原始响应未保存。"
                )
                self._set_preview_text("\n".join(lines))
            return
        if kind == "models":
            models = value
            assert isinstance(models, tuple)
            if not models:
                self.model_box.configure(values=())
                self.model_var.set("")
                self.status_var.set("本机服务可连接，但没有报告可用模型（未安装或尚未加载）。")
                return
            self.model_box.configure(values=models)
            self.model_var.set("")
            self.status_var.set(f"已读取 {len(models)} 个本机模型；请手动选择一个。未选择时不会发送。")
            return
        if kind == "preview":
            assert isinstance(value, LocalAIRequestPreview)
            if not self.service.enabled:
                self.service.discard_preview(value)
                return
            current = (
                self.port_var.get(), self.model_var.get(),
                self.prompt_text.get("1.0", "end-1c"),
            )
            if current != self._job_context:
                self.service.discard_preview(value)
                self.status_var.set("预览期间输入或目标发生变化；请重新生成预览。")
                return
            self._preview = value
            assessment = value.assessment
            memory = format_available_memory(assessment.available_memory_bytes)
            self.resource_var.set(
                f"设备状态：{assessment.device_state}；估算可用内存：{memory}。{assessment.reason}"
                + (f" 提醒：{assessment.warning}" if assessment.warning else "")
            )
            self._set_preview_text(
                f"发送目标：http://127.0.0.1:{value.port}{'/v1/chat/completions'}\n"
                f"模型 ID：{value.model_id}\n输入大小：{value.input_bytes} 字节 UTF-8\n"
                "消息类型：单条 user 纯文本；不含 tools、工具路由或系统权限。\n"
                "本应用不保存文本；外部服务内部是否转发需由用户另行确认。\n"
                f"资源准入：{'允许本次试用' if assessment.allowed else '已阻止'}\n"
                f"原因：{assessment.reason}"
                + (f"\n提醒：{assessment.warning}" if assessment.warning else "")
            )
            self.status_var.set("预览已生成；设备状态会在发送前再次核验。")
            return
        if kind == "chat":
            assert isinstance(value, LocalAIRequestResult)
            self._set_preview_text(
                "回答（纯文本，仅供参考；不会作为操作指令执行）：\n\n" + _safe_render_text(value.answer)
                + "\n\n"
                + f"输入 {value.input_bytes} 字节｜首响应 {value.first_response_ms:.0f} ms｜"
                + f"完整耗时 {value.elapsed_ms:.0f} ms\n"
                + f"结束设备状态：{value.end_assessment.device_state}；"
                + f"估算可用内存：{format_available_memory(value.end_assessment.available_memory_bytes)}\n"
                + "外部推理运行时负责模型驻留；本应用未验证模型或 GPU 显存卸载。"
            )
            self.status_var.set("本次文字试用已完成；回答仅供参考。没有执行模型建议。")

    def _discard_preview(self) -> None:
        if self._preview is not None:
            self.service.discard_preview(self._preview)
            self._preview = None
        if hasattr(self, "_job_context") and self._job_kind == "preview":
            self._job_context = None

    def _set_preview_text(self, value: str) -> None:
        if self._closed:
            return
        self.preview_text.configure(state="normal")
        self.preview_text.delete("1.0", tk.END)
        self.preview_text.insert("1.0", value)
        self.preview_text.configure(state="disabled")

    def _refresh_controls(self) -> None:
        if self._closed:
            return
        enabled = self.service.enabled
        busy = self._busy
        self.port_entry.configure(state="disabled" if busy else "normal")
        self.model_box.configure(state="disabled" if busy or not enabled else "readonly")
        self.models_button.configure(state="normal" if enabled and not busy else "disabled")
        self.prompt_text.configure(state="normal" if enabled and not busy else "disabled")
        self.preview_button.configure(state="normal" if enabled and not busy else "disabled")
        can_send = bool(self._preview and self._preview.assessment.allowed)
        self.send_button.configure(state="normal" if enabled and not busy and can_send else "disabled")
        self.cancel_button.configure(state="normal" if busy else "disabled")

    def _notify_state_change(self) -> None:
        callback = self.on_state_change
        if callback is not None:
            try:
                callback()
            except Exception:
                # UI status projections are advisory and must not break an action.
                pass

    def close(self, *, confirm_busy: bool = True) -> None:
        if self._closed:
            return
        if self._busy and confirm_busy:
            phase = getattr(self._active_token, "phase", "") if self._active_token is not None else ""
            sent = phase in {"sending_prompt", "awaiting_model_response", "reading_prompt_response"}
            detail = (
                "本次请求可能已经发送；关闭后外部服务仍可能继续处理，结果将保持未知且不会自动重试。"
                if sent else "当前本机操作尚未确认发送；关闭将走取消路径。"
            )
            if not messagebox.askyesno("关闭本机 AI 手动面板", f"{detail}\n仍要关闭吗？", parent=self.window):
                return
        self._closed = True
        if self._poll_id is not None:
            try:
                self.window.after_cancel(self._poll_id)
            except tk.TclError:
                pass
            self._poll_id = None
        self._mailbox.close()
        self._discard_preview()
        self.service.set_enabled(False)
        if self._active_token is not None:
            self._active_token.cancel()
        self._active_token = None
        self._job_context = None
        self._preview = None
        self._worker = None
        try:
            self.prompt_text.delete("1.0", tk.END)
            self._set_preview_text("")
            self.model_var.set("")
        except tk.TclError:
            pass
        try:
            self.window.destroy()
        except tk.TclError:
            pass
        if self.on_close is not None:
            self.on_close()
        self._notify_state_change()


def _safe_render_text(value: str) -> str:
    """Keep the answer literal in Tk and replace unsupported control characters."""
    return "".join(
        char if char in "\n\r\t" or (ord(char) >= 32 and not 0x7F <= ord(char) <= 0x9F
                                        and ord(char) not in {0x202A, 0x202B, 0x202D, 0x202E,
                                                              0x2066, 0x2067, 0x2068, 0x2069})
        else "�"
        for char in value
    )
