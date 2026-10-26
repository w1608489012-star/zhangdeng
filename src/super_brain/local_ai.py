"""On-demand, loopback-only text inference adapter for the G5 experiment.

No model is installed, loaded, or started here. This module is imported only
when the user opens the experimental panel. Prompts and answers are transient
process memory and are never sent to storage, diagnostics, or loggers.
"""

from __future__ import annotations

import hashlib
import http.client
import json
import math
import sqlite3
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

from .resource_policy import DeviceHealthSnapshot, DeviceStatusProvider, ResourceDecision, evaluate_resource_policy

LOOPBACK_HOST = "127.0.0.1"
MODELS_PATH = "/v1/models"
CHAT_PATH = "/v1/chat/completions"
MAX_PROMPT_BYTES = 8 * 1024
MAX_MODEL_ID_CHARS = 200
MAX_MODELS = 500
MAX_MODELS_RESPONSE_BYTES = 128 * 1024
MAX_CHAT_RESPONSE_BYTES = 1024 * 1024
MAX_DISPLAY_ANSWER_BYTES = 256 * 1024
MIN_AVAILABLE_MEMORY_BYTES = 1024 * 1024 * 1024
LOW_AVAILABLE_MEMORY_WARNING_BYTES = 2 * 1024 * 1024 * 1024
_BINARY_GIB = 1024 * 1024 * 1024


class LocalAIError(RuntimeError):
    """Safe, categorized error. Never includes request/response content."""

    def __init__(
        self, category: str, message: str, *, prompt_send_started: bool = False,
    ) -> None:
        super().__init__(message)
        self.category = category
        self.prompt_send_started = bool(prompt_send_started)
        # Transient, content-free attempt measurements. These are never stored.
        self.first_response_ms: float | None = None
        self.elapsed_ms: float | None = None
        self.input_bytes: int | None = None
        self.end_assessment: LocalAIResourceAssessment | None = None

    @property
    def result_unknown(self) -> bool:
        return self.prompt_send_started


@dataclass(frozen=True)
class LocalAIResourceAssessment:
    device_state: str
    observed_at_utc: str | None
    available_memory_bytes: int | None
    allowed: bool
    reason: str
    warning: str = ""

    @property
    def fingerprint(self) -> tuple[object, ...]:
        return (
            self.device_state, self.observed_at_utc,
            self.available_memory_bytes, self.allowed, self.reason, self.warning,
        )


@dataclass(frozen=True)
class LocalAIRequestPreview:
    preview_id: str
    port: int
    model_id: str = field(repr=False)
    input_sha256: str = field(repr=False)
    input_bytes: int
    assessment: LocalAIResourceAssessment
    _issuer: object = field(repr=False, compare=False)


@dataclass(frozen=True)
class LocalAIRequestResult:
    answer: str = field(repr=False)
    model_id: str = field(repr=False)
    input_bytes: int
    first_response_ms: float
    elapsed_ms: float
    start_assessment: LocalAIResourceAssessment
    end_assessment: LocalAIResourceAssessment


class LocalAICancelToken:
    """Per-request cooperative cancellation with a best-effort socket abort."""

    def __init__(self) -> None:
        self._event = threading.Event()
        self._lock = threading.Lock()
        self._connection: http.client.HTTPConnection | None = None
        self._socket: Any | None = None
        self._phase = "idle"
        self._prompt_send_started = False

    @property
    def cancelled(self) -> bool:
        return self._event.is_set()

    @property
    def phase(self) -> str:
        with self._lock:
            return self._phase

    @property
    def prompt_send_started(self) -> bool:
        with self._lock:
            return self._prompt_send_started

    def cancel(self) -> str:
        self._event.set()
        with self._lock:
            connection = self._connection
            sock = self._socket or (connection.sock if connection is not None else None)
            prompt_send_started = self._prompt_send_started
            if not prompt_send_started:
                self._phase = "cancelled_before_prompt"
        if sock is not None:
            try:
                # SD_BOTH / SHUT_RDWR is value 2 on the supported Windows and
                # POSIX socket APIs. Keep the underlying socket reference even
                # after HTTPConnection detaches it for a close-delimited body.
                sock.shutdown(2)
            except OSError:
                pass
        if connection is not None:
            try:
                connection.close()
            except OSError:
                pass
        if sock is not None:
            try:
                sock.close()
            except OSError:
                pass
        return "result_unknown" if prompt_send_started else "prompt_not_sent"

    def check(self) -> None:
        if self._event.is_set():
            raise LocalAIError(
                "cancelled", "本次请求已取消。",
                prompt_send_started=self.prompt_send_started,
            )

    def attach(self, connection: http.client.HTTPConnection, operation: str) -> None:
        with self._lock:
            if self._event.is_set():
                raise LocalAIError("cancelled", "本次请求已取消。",
                                   prompt_send_started=self._prompt_send_started)
            self._connection = connection
            self._socket = connection.sock
            self._phase = f"connecting_{operation}"

    def attach_socket(self, sock: Any) -> None:
        with self._lock:
            cancelled = self._event.is_set()
            if not cancelled:
                self._socket = sock
        if cancelled:
            if sock is not None:
                try:
                    sock.shutdown(2)
                except OSError:
                    pass
                try:
                    sock.close()
                except OSError:
                    pass
            raise LocalAIError(
                "cancelled", "本次请求已取消。",
                prompt_send_started=self.prompt_send_started,
            )

    def set_phase(self, phase: str) -> None:
        with self._lock:
            if not self._event.is_set():
                self._phase = phase

    def begin_send(self, *, prompt: bool) -> None:
        with self._lock:
            if self._event.is_set():
                raise LocalAIError("cancelled", "本次请求已取消。",
                                   prompt_send_started=self._prompt_send_started)
            self._phase = "sending_prompt" if prompt else "sending_model_list_request"
            if prompt:
                # From this point cancellation cannot prove the service got no
                # prompt bytes, so the UI reports an unknown external result.
                self._prompt_send_started = True

    def sent(self, *, prompt: bool) -> None:
        with self._lock:
            if not self._event.is_set():
                self._phase = "awaiting_model_response" if prompt else "awaiting_model_list"

    def detach(self, connection: http.client.HTTPConnection) -> None:
        with self._lock:
            if self._connection is connection:
                self._connection = None
                self._socket = None
                if not self._event.is_set():
                    self._phase = "idle"

    def set_socket_timeout(
        self, connection: http.client.HTTPConnection, timeout: float,
    ) -> None:
        with self._lock:
            sock = self._socket if self._connection is connection else connection.sock
        if sock is not None:
            sock.settimeout(timeout)


class LocalAITransport:
    """Strict OpenAI-compatible subset over literal IPv4 loopback only."""

    def __init__(self, *, connect_timeout_seconds: float = 2.0,
                 request_timeout_seconds: float = 120.0):
        self.connect_timeout_seconds = max(0.05, float(connect_timeout_seconds))
        self.request_timeout_seconds = max(0.1, float(request_timeout_seconds))

    @staticmethod
    def validate_port(port: int | str) -> int:
        if isinstance(port, bool):
            raise LocalAIError("invalid_port", "请输入 1 到 65535 之间的本机端口号。")
        if isinstance(port, str):
            candidate = port.strip()
            if not candidate.isascii() or not candidate.isdigit():
                raise LocalAIError("invalid_port", "端口只能填写数字。")
            value = int(candidate)
        elif isinstance(port, int):
            value = port
        else:
            raise LocalAIError("invalid_port", "请输入 1 到 65535 之间的本机端口号。")
        if not 1 <= value <= 65535:
            raise LocalAIError("invalid_port", "端口必须在 1 到 65535 之间。")
        return value

    @staticmethod
    def validate_model_id(model_id: str) -> str:
        if not isinstance(model_id, str):
            raise LocalAIError("model_not_selected", "请选择一个本机服务报告的模型。")
        value = model_id.strip()
        if (not value or len(value) > MAX_MODEL_ID_CHARS
                or any(ord(char) < 32 or ord(char) == 127 for char in value)):
            raise LocalAIError("model_not_selected", "模型标识无效或尚未选择。")
        return value

    @staticmethod
    def validate_prompt(prompt: str) -> tuple[str, bytes]:
        if not isinstance(prompt, str) or not prompt.strip() or "\x00" in prompt:
            raise LocalAIError("empty_input", "请输入非空的纯文本试用内容。")
        try:
            encoded = prompt.encode("utf-8", errors="strict")
        except UnicodeEncodeError:
            raise LocalAIError("invalid_input", "输入文本不能按 UTF-8 编码。") from None
        if len(encoded) > MAX_PROMPT_BYTES:
            raise LocalAIError("input_too_large", "单次输入不得超过 8 KiB（UTF-8 字节）。")
        return prompt, encoded

    def list_models(self, port: int | str, token: LocalAICancelToken) -> tuple[str, ...]:
        port_value = self.validate_port(port)
        status, payload, _first_ms = self._request_json(
            port_value, "GET", MODELS_PATH, None, token, operation="models",
            maximum_bytes=MAX_MODELS_RESPONSE_BYTES,
        )
        if status != 200:
            self._raise_http_error(status, operation="models", token=token,
                                   first_response_ms=_first_ms)
        data = _decode_json(payload)
        if not isinstance(data, Mapping) or not isinstance(data.get("data"), list):
            raise LocalAIError("invalid_response", "本机服务返回的模型清单格式无法识别。")
        entries = data["data"]
        if len(entries) > MAX_MODELS:
            raise LocalAIError("response_too_large", "本机模型数量超过安全显示上限。")
        result: list[str] = []
        seen: set[str] = set()
        for entry in entries:
            if not isinstance(entry, Mapping) or "id" not in entry:
                raise LocalAIError("invalid_response", "本机服务返回的模型清单格式无法识别。")
            model_id = self.validate_model_id(entry["id"])
            if model_id not in seen:
                result.append(model_id)
                seen.add(model_id)
        return tuple(result)

    def complete(self, port: int, model_id: str, prompt: str,
                 token: LocalAICancelToken) -> tuple[str, float, float]:
        port_value = self.validate_port(port)
        selected_model = self.validate_model_id(model_id)
        prompt, prompt_bytes = self.validate_prompt(prompt)
        payload = json.dumps(
            {"model": selected_model, "messages": [{"role": "user", "content": prompt}]},
            ensure_ascii=False, separators=(",", ":"),
        ).encode("utf-8")
        if len(payload) > MAX_PROMPT_BYTES + 4096:
            raise LocalAIError("input_too_large", "请求内容超过安全容量上限。")
        status, body, first_response_ms = self._request_json(
            port_value, "POST", CHAT_PATH, payload, token, operation="chat",
            maximum_bytes=MAX_CHAT_RESPONSE_BYTES,
        )
        if status != 200:
            self._raise_http_error(status, operation="chat", token=token,
                                   first_response_ms=first_response_ms)
        try:
            decoded = _decode_json(body)
        except LocalAIError as exc:
            exc.first_response_ms = first_response_ms
            raise
        try:
            choice = decoded["choices"][0]
            message = choice["message"]
        except (KeyError, IndexError, TypeError):
            error = LocalAIError("invalid_response", "本机服务没有返回可显示的纯文本回答。",
                                 prompt_send_started=True)
            error.first_response_ms = first_response_ms
            raise error from None
        finish_reason = choice.get("finish_reason") if isinstance(choice, Mapping) else None
        if (not isinstance(message, Mapping) or "tool_calls" in message or "function_call" in message
                or (isinstance(finish_reason, str)
                    and finish_reason in {"tool_calls", "function_call"})):
            error = LocalAIError("unsupported_response", "本机服务返回了工具调用；本应用不会执行或接受它。",
                                 prompt_send_started=True)
            error.first_response_ms = first_response_ms
            raise error
        answer = message.get("content")
        if not isinstance(answer, str):
            error = LocalAIError("unsupported_response", "本机服务返回了不支持的非纯文本内容。",
                                 prompt_send_started=True)
            error.first_response_ms = first_response_ms
            raise error
        try:
            answer_bytes = answer.encode("utf-8", errors="strict")
        except UnicodeEncodeError:
            error = LocalAIError("invalid_response", "回答文本编码无效。",
                                 prompt_send_started=True)
            error.first_response_ms = first_response_ms
            raise error from None
        if len(answer_bytes) > MAX_DISPLAY_ANSWER_BYTES:
            error = LocalAIError("response_too_large", "回答超过安全容量上限。",
                                 prompt_send_started=True)
            error.first_response_ms = first_response_ms
            raise error
        elapsed_ms = first_response_ms
        return answer, first_response_ms, elapsed_ms

    def _request_json(
        self, port: int, method: str, path: str, body: bytes | None,
        token: LocalAICancelToken, *, operation: str, maximum_bytes: int,
    ) -> tuple[int, bytes, float]:
        token.check()
        connection = http.client.HTTPConnection(
            LOOPBACK_HOST, port, timeout=self.connect_timeout_seconds,
        )
        token.attach(connection, operation)
        first_response_ms = 0.0
        started = time.monotonic()
        operation_timeout = min(self.request_timeout_seconds, 5.0) if operation == "models" else self.request_timeout_seconds
        deadline = started + operation_timeout
        try:
            connection.connect()
            token.attach_socket(connection.sock)
            token.check()
            token.set_phase("sending_prompt" if operation == "chat" else "checking_models")
            connection.putrequest(method, path, skip_accept_encoding=True)
            connection.putheader("Accept", "application/json")
            connection.putheader("Connection", "close")
            if body is not None:
                connection.putheader("Content-Type", "application/json; charset=utf-8")
                connection.putheader("Content-Length", str(len(body)))
            if body is None:
                connection.putheader("Content-Length", "0")
            token.begin_send(prompt=operation == "chat")
            connection.endheaders(body)
            token.sent(prompt=operation == "chat")

            self._set_timeout(connection, deadline, token)
            response = connection.getresponse()
            first_response_ms = (time.monotonic() - started) * 1000.0
            if response.status in {301, 302, 303, 307, 308}:
                raise LocalAIError("redirect_blocked", "本机服务尝试重定向；为防止外发，已拒绝。",
                                   prompt_send_started=token.prompt_send_started)
            length_header = response.getheader("Content-Length")
            if length_header is not None:
                try:
                    declared_length = int(length_header)
                except ValueError:
                    raise LocalAIError("invalid_response", "本机服务响应长度无效。",
                                       prompt_send_started=token.prompt_send_started) from None
                if declared_length < 0 or declared_length > maximum_bytes:
                    raise LocalAIError("response_too_large", "本机服务响应超过安全容量上限。",
                                       prompt_send_started=token.prompt_send_started)
            chunks: list[bytes] = []
            total = 0
            token.set_phase("reading_prompt_response" if operation == "chat" else "reading_model_list")
            while True:
                token.check()
                self._set_timeout(connection, deadline, token)
                reader = getattr(response, "read1", response.read)
                chunk = reader(min(8192, maximum_bytes + 1 - total))
                if not chunk:
                    break
                total += len(chunk)
                if total > maximum_bytes:
                    raise LocalAIError("response_too_large", "本机服务响应超过安全容量上限。",
                                       prompt_send_started=token.prompt_send_started)
                chunks.append(chunk)
            token.check()
            return response.status, b"".join(chunks), first_response_ms
        except LocalAIError as exc:
            if first_response_ms and exc.first_response_ms is None:
                exc.first_response_ms = first_response_ms
            raise
        except TimeoutError:
            error = LocalAIError("timeout", "本机服务响应超时；请检查外部推理服务。",
                                 prompt_send_started=token.prompt_send_started)
            error.first_response_ms = first_response_ms or None
            raise error from None
        except (OSError, http.client.HTTPException, ValueError):
            if token.cancelled:
                error = LocalAIError(
                    "cancelled", "请求已中断；外部服务端是否继续处理无法确认。",
                    prompt_send_started=token.prompt_send_started,
                )
            else:
                error = LocalAIError("connection_error", "无法安全完成与本机服务的连接。",
                                     prompt_send_started=token.prompt_send_started)
            error.first_response_ms = first_response_ms or None
            raise error from None
        finally:
            token.detach(connection)
            connection.close()

    def _set_timeout(
        self, connection: http.client.HTTPConnection, deadline: float,
        token: LocalAICancelToken,
    ) -> None:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise LocalAIError("timeout", "本机服务响应超时。",
                               prompt_send_started=token.prompt_send_started)
        token.set_socket_timeout(connection, remaining)

    @staticmethod
    def _raise_http_error(
        status: int, *, operation: str, token: LocalAICancelToken,
        first_response_ms: float,
    ) -> None:
        if 300 <= status < 400:
            error = LocalAIError("redirect_blocked", "本机服务尝试重定向；为防止外发，已拒绝。",
                                 prompt_send_started=token.prompt_send_started)
        elif operation == "models" and status == 404:
            error = LocalAIError("service_incompatible", "本机服务未提供兼容的模型清单接口。")
        elif operation == "chat" and status == 404:
            error = LocalAIError("model_not_found", "所选模型未找到，或本机服务接口不兼容。",
                                 prompt_send_started=token.prompt_send_started)
        elif status in {401, 403}:
            error = LocalAIError("authentication_required", "本机服务要求额外认证；本应用不会发送凭据。",
                                 prompt_send_started=token.prompt_send_started)
        elif status in {400, 422}:
            error = LocalAIError("request_rejected", "本机服务拒绝了此次请求；回答详情未保存。",
                                 prompt_send_started=token.prompt_send_started)
        else:
            error = LocalAIError("server_error", f"本机服务返回 HTTP {status}。",
                                 prompt_send_started=token.prompt_send_started)
        error.first_response_ms = first_response_ms
        raise error


def _reject_duplicate_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate key")
        result[key] = value
    return result


def _decode_json(payload: bytes) -> Any:
    try:
        return json.loads(payload.decode("utf-8", errors="strict"), object_pairs_hook=_reject_duplicate_pairs)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError, RecursionError):
        raise LocalAIError("invalid_response", "本机服务返回了无法识别的 JSON；响应正文未保存。") from None


class LocalAIResourceGate:
    """Read-only reuse of cached device evidence; it never samples hardware."""

    def __init__(self, database_path: Path, sample_interval_seconds: int):
        if sample_interval_seconds < 1:
            raise ValueError("sample_interval_seconds must be positive")
        self.database_path = Path(database_path)
        self.sample_interval_seconds = int(sample_interval_seconds)
        self.max_age_seconds = max(15, self.sample_interval_seconds * 3)

    def assess(self) -> LocalAIResourceAssessment:
        connection: sqlite3.Connection | None = None
        try:
            uri = self.database_path.resolve().as_uri() + "?mode=ro"
            connection = sqlite3.connect(uri, uri=True, timeout=0.3)
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA query_only = ON")
            snapshot = DeviceStatusProvider.current_from_connection(
                connection, max_age_seconds=self.max_age_seconds,
            )
            row = connection.execute(
                "SELECT collected_at_utc, memory_total_bytes, memory_percent FROM samples "
                "ORDER BY collected_at_utc DESC, id DESC LIMIT 1",
            ).fetchone()
            return self._assess_snapshot(snapshot, row)
        except (OSError, sqlite3.Error, ValueError, TypeError):
            return LocalAIResourceAssessment(
                "unknown", None, None, False,
                "现有设备数据不可读取，状态未知；为保护设备，本次 AI 请求未发送。",
            )
        finally:
            if connection is not None:
                connection.close()

    @staticmethod
    def _assess_snapshot(
        snapshot: DeviceHealthSnapshot, row: sqlite3.Row | None,
    ) -> LocalAIResourceAssessment:
        observed = snapshot.observed_at_utc.isoformat() if snapshot.observed_at_utc else None
        decision: ResourceDecision = evaluate_resource_policy(
            None, origin="user", device_status=snapshot,
        )
        if snapshot.state == "severe":
            return LocalAIResourceAssessment(
                "severe", observed, None, False,
                "设备监测证据确认严重异常；为降低额外负载，本次 AI 请求已阻止。",
            )
        try:
            row_observed = (
                datetime.fromisoformat(str(row["collected_at_utc"])).astimezone(timezone.utc).isoformat()
                if row is not None else None
            )
        except (TypeError, ValueError, OverflowError):
            row_observed = None
        if snapshot.state != "normal" or row is None or row_observed != observed:
            return LocalAIResourceAssessment(
                "unknown", observed, None, False,
                f"设备状态未知：{snapshot.reason}；本次 AI 请求未发送。",
            )
        total_value, load_value = row["memory_total_bytes"], row["memory_percent"]
        if (isinstance(total_value, bool) or not isinstance(total_value, int) or total_value <= 0
                or isinstance(load_value, bool) or not isinstance(load_value, (int, float))):
            return LocalAIResourceAssessment(
                "unknown", observed, None, False,
                "最新样本没有可靠的内存数据；设备资源状态未知，本次 AI 请求未发送。",
            )
        load = float(load_value)
        if not math.isfinite(load) or not 0 <= load <= 100:
            return LocalAIResourceAssessment(
                "unknown", observed, None, False,
                "最新内存样本无效；设备资源状态未知，本次 AI 请求未发送。",
            )
        available = max(0, int(total_value * (100.0 - load) / 100.0))
        if available < MIN_AVAILABLE_MEMORY_BYTES:
            return LocalAIResourceAssessment(
                "low_memory", observed, available, False,
                "估算可用物理内存低于 1 GiB；本次 AI 请求已阻止。",
            )
        warning = ""
        if available < LOW_AVAILABLE_MEMORY_WARNING_BYTES:
            warning = "估算可用物理内存低于 2 GiB；外部模型可能仍需要更多 CPU/GPU 内存。"
        return LocalAIResourceAssessment(
            "normal", observed, available, True,
            decision.reason if decision.warn_user else "监测样本新鲜，且未确认严重异常。",
            warning,
        )


class LocalAIService:
    """Volatile, user-enabled service; no persisted switch, model, prompt, or answer."""

    def __init__(self, database_path: Path, sample_interval_seconds: int,
                 transport: LocalAITransport | None = None,
                 resource_gate: LocalAIResourceGate | None = None):
        self.transport = transport or LocalAITransport()
        self.resource_gate = resource_gate or LocalAIResourceGate(database_path, sample_interval_seconds)
        self._lock = threading.RLock()
        self._enabled = False
        self._active_token: LocalAICancelToken | None = None
        self._available_port: int | None = None
        self._model_ids: tuple[str, ...] = ()
        self._preview: LocalAIRequestPreview | None = None
        self._preview_issuer = object()
        # A volatile generation lets sibling UI panels detect that the shared
        # local-AI session was toggled while a staged request was waiting.
        self._session_revision = 0

    @property
    def enabled(self) -> bool:
        with self._lock:
            return self._enabled

    @property
    def busy(self) -> bool:
        with self._lock:
            return self._active_token is not None

    @property
    def session_revision(self) -> int:
        with self._lock:
            return self._session_revision

    def set_enabled(self, enabled: bool) -> None:
        if type(enabled) is not bool:
            raise LocalAIError("invalid_state", "AI 试用开关状态无效。")
        token = None
        with self._lock:
            self._enabled = enabled
            self._session_revision += 1
            self._preview = None
            if not enabled:
                self._model_ids = ()
                self._available_port = None
                token = self._active_token
        if token is not None:
            token.cancel()

    def list_models(self, port: int | str, token: LocalAICancelToken) -> tuple[str, ...]:
        port_value = self.transport.validate_port(port)
        self._claim_request(token)
        try:
            models = self.transport.list_models(port_value, token)
            with self._lock:
                if not self._enabled or token.cancelled:
                    raise LocalAIError("cancelled", "本机检查已取消。")
                self._available_port = port_value
                self._model_ids = models
                self._preview = None
            return models
        finally:
            self._release_request(token)

    def prepare_preview(
        self, port: int | str, model_id: str, prompt: str,
    ) -> LocalAIRequestPreview:
        port_value = self.transport.validate_port(port)
        model = self.transport.validate_model_id(model_id)
        _prompt, encoded = self.transport.validate_prompt(prompt)
        with self._lock:
            if not self._enabled:
                raise LocalAIError("disabled", "本地 AI 试用当前已关闭。")
            if self._active_token is not None:
                raise LocalAIError("busy", "已有本机 AI 请求正在处理。")
            if self._available_port != port_value or model not in self._model_ids:
                raise LocalAIError("model_not_selected", "请先读取此端口的模型清单，再明确选择一个模型。")
        assessment = self.resource_gate.assess()
        preview = LocalAIRequestPreview(
            uuid.uuid4().hex, port_value, model,
            hashlib.sha256(encoded).hexdigest(), len(encoded), assessment,
            self._preview_issuer,
        )
        with self._lock:
            if not self._enabled or self._active_token is not None:
                raise LocalAIError("disabled", "AI 试用状态已变化；请重新预览。")
            self._preview = preview
        return preview

    def discard_preview(self, preview: LocalAIRequestPreview | None = None) -> None:
        with self._lock:
            if preview is None or self._preview is preview:
                self._preview = None

    def execute_preview(
        self, preview: LocalAIRequestPreview, *, port: int | str,
        model_id: str, prompt: str, token: LocalAICancelToken,
    ) -> LocalAIRequestResult:
        port_value = self.transport.validate_port(port)
        model = self.transport.validate_model_id(model_id)
        _prompt, encoded = self.transport.validate_prompt(prompt)
        with self._lock:
            if not self._enabled:
                raise LocalAIError("disabled", "本地 AI 试用已关闭；请求未发送。")
            if self._active_token is not None:
                raise LocalAIError("busy", "已有本机 AI 请求正在处理。")
            if (not isinstance(preview, LocalAIRequestPreview)
                    or preview._issuer is not self._preview_issuer
                    or self._preview is not preview):
                raise LocalAIError("stale_preview", "预览已取消、过期或已使用；请重新预览。")
            self._preview = None
            if (port_value != preview.port or model != preview.model_id
                    or hashlib.sha256(encoded).hexdigest() != preview.input_sha256
                    or len(encoded) != preview.input_bytes):
                raise LocalAIError("stale_preview", "端口、模型或文本已变化；请重新预览。")
            self._active_token = token
        started = time.monotonic()
        try:
            token.check()
            current = self.resource_gate.assess()
            if current.fingerprint != preview.assessment.fingerprint:
                raise LocalAIError("stale_preview", "设备状态在预览后发生变化；请重新检查并预览。")
            if not current.allowed:
                raise LocalAIError("resource_blocked", current.reason)
            models = self.transport.list_models(port_value, token)
            with self._lock:
                if not self._enabled:
                    raise LocalAIError("disabled", "AI 试用已关闭；提示文本未发送。")
                self._available_port = port_value
                self._model_ids = models
            if model not in models:
                raise LocalAIError("model_not_found", "所选模型已不可用；提示文本未发送。")
            token.check()
            latest = self.resource_gate.assess()
            if latest.fingerprint != preview.assessment.fingerprint:
                raise LocalAIError("stale_preview", "设备状态在发送前发生变化；请重新预览。")
            if not latest.allowed:
                raise LocalAIError("resource_blocked", latest.reason)
            answer, first_response_ms, _transport_elapsed = self.transport.complete(
                port_value, model, prompt, token,
            )
            elapsed_ms = (time.monotonic() - started) * 1000.0
            end_assessment = self.resource_gate.assess()
            return LocalAIRequestResult(
                answer, model, len(encoded), first_response_ms, elapsed_ms,
                current, end_assessment,
            )
        except LocalAIError as exc:
            exc.input_bytes = len(encoded)
            exc.elapsed_ms = (time.monotonic() - started) * 1000.0
            try:
                exc.end_assessment = self.resource_gate.assess()
            except Exception:
                exc.end_assessment = LocalAIResourceAssessment(
                    "unknown", None, None, False,
                    "结束设备状态无法从现有样本确认。",
                )
            raise
        finally:
            self._release_request(token)

    def _claim_request(self, token: LocalAICancelToken) -> None:
        with self._lock:
            if not self._enabled:
                raise LocalAIError("disabled", "本地 AI 试用当前已关闭。")
            if self._active_token is not None:
                raise LocalAIError("busy", "已有本机 AI 请求正在处理。")
            self._active_token = token

    def _release_request(self, token: LocalAICancelToken) -> None:
        with self._lock:
            if self._active_token is token:
                self._active_token = None


def format_available_memory(value: int | None) -> str:
    if value is None:
        return "未知"
    return f"{value / _BINARY_GIB:.2f} GiB"
