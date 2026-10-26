from __future__ import annotations

import json
import http.client
import socket
import threading
import time
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from super_brain.diagnostics import DiagnosticsService, write_diagnostic_package
from super_brain.local_ai import (
    CHAT_PATH,
    LOOPBACK_HOST,
    MAX_PROMPT_BYTES,
    LocalAICancelToken,
    LocalAIError,
    LocalAIResourceGate,
    LocalAIService,
    LocalAITransport,
)
import super_brain.local_ai as local_ai_module
from super_brain.models import AnomalyEvent, Sample
from super_brain.navigation import NAVIGATION_FEATURES
from super_brain.quick_commands import BuiltinCommandProvider
from super_brain.resource_policy import DeviceHealthSnapshot, evaluate_resource_policy
from super_brain.storage import LocalStore
from super_brain.tasking import TaskService

GIB = 1024 * 1024 * 1024
MODEL = "offline-fixture-v1"


class FakeLocalService:
    """In-process HTTPConnection substitute; it opens no OS network socket."""

    def __init__(self):
        self.requests = []
        self.request_arrived = threading.Event()
        self.chat_started = threading.Event()
        self.chat_release: threading.Event | None = None
        self.models_responder = None
        self.chat_responder = None
        self.connect_error: OSError | None = None
        self._port = 43127
        self._previous_connection = None
        self.connections = []

        owner = self

        class FakeSocket:
            def __init__(self):
                self.timeout = None
                self.shutdown_calls = 0
                self.closed = False

            def settimeout(self, value):
                self.timeout = value

            def shutdown(self, _how):
                self.shutdown_calls += 1

            def close(self):
                self.closed = True

        class FakeResponse:
            def __init__(self, status, payload, headers, delay, hold, connection):
                self.status = status
                self.payload = payload
                self.headers = dict(headers)
                self.delay = delay
                self.hold = hold
                self.connection = connection
                self.sock = connection._socket
                self.offset = 0
                self.closed = False
                self.headers.setdefault("Content-Length", str(len(payload)))

            def getheader(self, key, default=None):
                return self.headers.get(key, self.headers.get(key.lower(), default))

            def read1(self, size):
                if self.closed or self.connection.closed or self.sock.closed:
                    raise ConnectionResetError("test connection closed")
                if self.delay:
                    timeout = self.sock.timeout
                    if timeout is not None and self.delay > timeout:
                        raise socket.timeout("test deadline")
                    time.sleep(self.delay)
                    self.delay = 0
                if self.hold is not None:
                    while not self.hold.wait(0.01):
                        if self.closed or self.connection.closed or self.sock.closed:
                            raise ConnectionResetError("test connection closed")
                    self.hold = None
                if self.offset >= len(self.payload):
                    return b""
                chunk = self.payload[self.offset:self.offset + size]
                self.offset += len(chunk)
                return chunk

            read = read1

            def close(self):
                self.closed = True

        class FakeConnection:
            def __init__(self, host, port, timeout=None):
                self.host = host
                self.port = port
                self.timeout = timeout
                self._socket = FakeSocket()
                self.sock = self._socket
                self.method = None
                self.path = None
                self.headers = {}
                self.body = b""
                self.closed = False
                self.connected = False
                self.response = None
                owner.connections.append(self)

            def connect(self):
                if owner.connect_error is not None:
                    raise owner.connect_error
                self.connected = True

            def putrequest(self, method, path, skip_accept_encoding=False, **_kwargs):
                self.method = method
                self.path = path
                self.headers = {"Host": f"{self.host}:{self.port}"}

            def putheader(self, key, value):
                self.headers[key] = value

            def endheaders(self, body=None):
                self.body = body or b""
                record = {
                    "host": self.host, "port": self.port, "method": self.method,
                    "path": self.path, "headers": dict(self.headers), "body": self.body,
                }
                owner.requests.append(record)
                owner.request_arrived.set()
                if self.method == "GET" and self.path == "/v1/models":
                    responder = owner.models_responder
                    response = responder(record) if callable(responder) else responder
                    if response is None:
                        response = (200, owner._json({"data": [{"id": MODEL}]}), {}, 0, None)
                elif self.method == "POST" and self.path == CHAT_PATH:
                    owner.chat_started.set()
                    responder = owner.chat_responder
                    response = responder(record) if callable(responder) else responder
                    if response is None:
                        response = (
                            200,
                            owner._json({"choices": [{"message": {
                                "role": "assistant", "content": "这是普通文本建议。",
                            }}]}),
                            {}, 0, owner.chat_release,
                        )
                else:
                    response = (404, owner._json({"error": "fixture_not_found"}), {}, 0, None)
                self.response = FakeResponse(*response, self)

            def getresponse(self):
                # http.client detaches the socket from HTTPConnection when the
                # response is close-delimited; cancellation must still own it.
                self.sock = None
                return self.response

            def close(self):
                self.closed = True
                self._socket.close()
                if self.response is not None:
                    self.response.close()

        self._connection_class = FakeConnection

    @property
    def port(self) -> int:
        return self._port

    @staticmethod
    def _json(value) -> bytes:
        return json.dumps(value, ensure_ascii=False).encode("utf-8")

    def respond(self, record):
        raise AssertionError("the test substitute dispatches inside FakeConnection")

    def close(self):
        if self._previous_connection is not None:
            local_ai_module.http.client.HTTPConnection = self._previous_connection
            self._previous_connection = None

    def __enter__(self):
        self._previous_connection = local_ai_module.http.client.HTTPConnection
        local_ai_module.http.client.HTTPConnection = self._connection_class
        return self

    def __exit__(self, *_args):
        self.close()


@pytest.fixture
def env(tmp_path: Path):
    database = tmp_path / "main.sqlite3"
    store = LocalStore(database)
    tasks = TaskService(store, 10)
    try:
        yield tmp_path, store, tasks
    finally:
        store.close()


def _sample(store: LocalStore, *, age_seconds=0, memory_total=16 * GIB,
            memory_percent=20.0, frequency=2.63, cpu=12.0):
    now = datetime.now(timezone.utc) - timedelta(seconds=age_seconds)
    store.record_sample(Sample(
        collected_at=now, monotonic_seconds=time.monotonic(), cpu_name="fixture CPU",
        cpu_percent=cpu, cpu_frequency_ghz=frequency,
        memory_total_bytes=memory_total, memory_percent=memory_percent,
        power_state="plugged_in",
    ))


def _service(store: LocalStore, *, timeout=2.0):
    return LocalAIService(
        store.database_path, 10,
        transport=LocalAITransport(connect_timeout_seconds=0.2, request_timeout_seconds=timeout),
    )


def _enable_and_list(service: LocalAIService, server: FakeLocalService):
    service.set_enabled(True)
    return service.list_models(server.port, LocalAICancelToken())


def _ready_preview(service, server, prompt="合成提示文本"):
    _enable_and_list(service, server)
    preview = service.prepare_preview(server.port, MODEL, prompt)
    assert preview.assessment.allowed
    return preview


def test_service_defaults_off_has_no_worker_network_or_persistence(env):
    _tmp_path, store, _tasks = env
    _sample(store)
    before_threads = {thread.ident for thread in threading.enumerate()}
    service = _service(store)
    after_threads = {thread.ident for thread in threading.enumerate()}
    assert service.enabled is False
    assert service.busy is False
    assert after_threads == before_threads
    assert store.schema_version == 12
    assert store.connection.execute("SELECT COUNT(*) FROM samples").fetchone()[0] == 1
    assert store.connection.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()


def test_model_list_is_explicit_local_and_requires_manual_selection(env):
    _tmp, store, _tasks = env
    _sample(store)
    with FakeLocalService() as server:
        service = _service(store)
        assert service.enabled is False
        assert server.requests == []
        with pytest.raises(LocalAIError, match="已关闭"):
            service.list_models(server.port, LocalAICancelToken())
        assert server.requests == []

        models = _enable_and_list(service, server)
        assert models == (MODEL,)
        assert len(server.requests) == 1
        assert server.requests[0]["method"] == "GET"
        assert server.requests[0]["path"] == "/v1/models"
        with pytest.raises(LocalAIError, match="无效或尚未选择"):
            service.prepare_preview(server.port, "", "提示")
        assert not any(item["method"] == "POST" for item in server.requests)


@pytest.mark.parametrize("port", ["localhost:1234", "http://127.0.0.1:1234", "[::1]:1234", "0", "65536", "-1", True, None])
def test_endpoint_configuration_accepts_only_a_bounded_numeric_port(port):
    with pytest.raises(LocalAIError, match="端口"):
        LocalAITransport.validate_port(port)
    assert LOOPBACK_HOST == "127.0.0.1"


def test_model_ids_and_input_are_strictly_bounded():
    transport = LocalAITransport()
    with pytest.raises(LocalAIError):
        transport.validate_model_id("\x00model")
    with pytest.raises(LocalAIError):
        transport.validate_model_id("m" * 201)
    assert transport.validate_prompt("中文🙂")[1]
    with pytest.raises(LocalAIError, match="8 KiB"):
        transport.validate_prompt("界" * (MAX_PROMPT_BYTES // 3 + 1))


def test_local_request_contains_only_one_user_text_and_no_tool_fields(env):
    _tmp, store, _tasks = env
    _sample(store)
    prompt = "SYNTHETIC_PROMPT_PRIVATE_62d4"
    answer = "建议：‘执行 rm -rf’只是文字，不会调用任何命令。"
    with FakeLocalService() as server:
        service = _service(store)
        preview = _ready_preview(service, server, prompt)
        result = service.execute_preview(
            preview, port=server.port, model_id=MODEL, prompt=prompt,
            token=LocalAICancelToken(),
        )
        post = next(item for item in server.requests if item["method"] == "POST")
        body = json.loads(post["body"])
        assert post["path"] == CHAT_PATH
        assert set(body) == {"model", "messages"}
        assert body["model"] == MODEL
        assert body["messages"] == [{"role": "user", "content": prompt}]
        assert "Authorization" not in post["headers"]
        assert result.answer == "这是普通文本建议。"
        assert result.input_bytes == len(prompt.encode("utf-8"))
        assert result.first_response_ms >= 0 and result.elapsed_ms >= result.first_response_ms
        assert prompt not in repr(result) and MODEL not in repr(result)
        assert answer not in repr(result)


def test_preview_is_one_shot_and_rejects_changed_text_or_model_before_post(env):
    _tmp, store, _tasks = env
    _sample(store)
    with FakeLocalService() as server:
        service = _service(store)
        preview = _ready_preview(service, server, "原始提示")
        with pytest.raises(LocalAIError, match="重新预览"):
            service.execute_preview(
                preview, port=server.port, model_id=MODEL, prompt="修改后的提示",
                token=LocalAICancelToken(),
            )
        assert not any(item["method"] == "POST" for item in server.requests)
        fresh = service.prepare_preview(server.port, MODEL, "新预览")
        service.discard_preview(fresh)
        with pytest.raises(LocalAIError, match="已使用"):
            service.execute_preview(
                fresh, port=server.port, model_id=MODEL, prompt="新预览",
                token=LocalAICancelToken(),
            )


def test_concurrent_duplicate_submit_can_send_at_most_once(env):
    _tmp, store, _tasks = env
    _sample(store)
    with FakeLocalService() as server:
        server.chat_release = threading.Event()
        service = _service(store)
        preview = _ready_preview(service, server, "一次性合成提示")
        first_token = LocalAICancelToken()
        outcome = []

        def first_submit():
            try:
                outcome.append(service.execute_preview(
                    preview, port=server.port, model_id=MODEL, prompt="一次性合成提示",
                    token=first_token,
                ))
            except Exception as exc:  # pragma: no cover - reported by assertion below
                outcome.append(exc)

        worker = threading.Thread(target=first_submit, daemon=True)
        worker.start()
        assert server.chat_started.wait(2)
        with pytest.raises(LocalAIError, match="正在处理|已使用"):
            service.execute_preview(
                preview, port=server.port, model_id=MODEL, prompt="一次性合成提示",
                token=LocalAICancelToken(),
            )
        server.chat_release.set()
        worker.join(timeout=2)
        assert not worker.is_alive()
        assert len([item for item in server.requests if item["method"] == "POST"]) == 1
        assert len(outcome) == 1 and not isinstance(outcome[0], Exception)


def test_cancel_before_prompt_send_never_posts_text(env):
    _tmp, store, _tasks = env
    _sample(store)
    with FakeLocalService() as server:
        service = _service(store)
        preview = _ready_preview(service, server, "不应发送")
        token = LocalAICancelToken()
        assert token.cancel() == "prompt_not_sent"
        with pytest.raises(LocalAIError) as captured:
            service.execute_preview(
                preview, port=server.port, model_id=MODEL, prompt="不应发送", token=token,
            )
        assert not captured.value.result_unknown
        assert not any(item["method"] == "POST" for item in server.requests)


def test_cancel_after_prompt_send_reports_unknown_and_releases_app_socket(env):
    _tmp, store, _tasks = env
    _sample(store)
    with FakeLocalService() as server:
        server.chat_release = threading.Event()
        service = _service(store, timeout=5)
        preview = _ready_preview(service, server, "可能已发送")
        token = LocalAICancelToken()
        outcome = []

        def run():
            try:
                service.execute_preview(preview, port=server.port, model_id=MODEL,
                                        prompt="可能已发送", token=token)
            except LocalAIError as exc:
                outcome.append(exc)

        worker = threading.Thread(target=run, daemon=True)
        worker.start()
        assert server.chat_started.wait(2)
        assert token.prompt_send_started
        assert token.cancel() == "result_unknown"
        worker.join(timeout=2)
        server.chat_release.set()
        assert not worker.is_alive()
        assert outcome and outcome[0].result_unknown
        assert service.busy is False
        assert server.connections[-1]._socket.shutdown_calls > 0


def test_disable_cancels_active_request_and_prevents_later_submission(env):
    _tmp, store, _tasks = env
    _sample(store)
    with FakeLocalService() as server:
        server.chat_release = threading.Event()
        service = _service(store, timeout=5)
        preview = _ready_preview(service, server, "停止后不再发新请求")
        token = LocalAICancelToken()
        outcome = []
        worker = threading.Thread(
            target=lambda: _capture_error(outcome, service, preview, server, token), daemon=True,
        )
        worker.start()
        assert server.chat_started.wait(2)
        service.set_enabled(False)
        server.chat_release.set()
        worker.join(timeout=2)
        assert not worker.is_alive()
        assert not service.enabled
        assert not service.busy
        assert outcome and isinstance(outcome[0], LocalAIError)
        post_count = len([item for item in server.requests if item["method"] == "POST"])
        with pytest.raises(LocalAIError):
            service.execute_preview(
                preview, port=server.port, model_id=MODEL, prompt="停止后不再发新请求",
                token=LocalAICancelToken(),
            )
        assert len([item for item in server.requests if item["method"] == "POST"]) == post_count


def _capture_error(outcome, service, preview, server, token):
    try:
        service.execute_preview(preview, port=server.port, model_id=MODEL,
                                prompt="停止后不再发新请求", token=token)
    except Exception as exc:
        outcome.append(exc)


def test_disabled_resource_and_stale_monitor_data_are_not_reported_as_healthy(env):
    tmp, store, _tasks = env
    gate = LocalAIResourceGate(store.database_path, 10)
    no_sample = gate.assess()
    assert no_sample.device_state == "unknown" and not no_sample.allowed
    _sample(store, age_seconds=3600)
    stale = gate.assess()
    assert stale.device_state == "unknown" and not stale.allowed
    store.close()


@pytest.mark.parametrize("memory_percent,expected_state,allowed", [
    (20.0, "normal", True),
    (95.0, "low_memory", False),
    (90.0, "normal", True),
])
def test_resource_gate_uses_existing_sample_and_conservative_memory_budget(
    env, memory_percent, expected_state, allowed,
):
    _tmp, store, _tasks = env
    _sample(store, memory_percent=memory_percent)
    assessment = LocalAIResourceGate(store.database_path, 10).assess()
    assert assessment.device_state == expected_state
    assert assessment.allowed is allowed
    if memory_percent == 90.0:
        assert assessment.warning


def test_severe_cpu_event_blocks_manual_ai_without_claiming_to_fix_hardware(env):
    _tmp, store, _tasks = env
    _sample(store, memory_percent=20, frequency=0.4, cpu=45)
    now = datetime.now(timezone.utc)
    store.begin_event(AnomalyEvent(
        started_at=now, detected_at=now,
        evidence={
            "rule": "suspected_cpu_throttling", "average_cpu_percent": 45.0,
            "average_cpu_threshold_percent": 10.0, "minimum_frequency_ghz": 0.4,
            "frequency_threshold_ghz": 0.6,
        },
    ))
    assessment = LocalAIResourceGate(store.database_path, 10).assess()
    assert assessment.device_state == "severe"
    assert assessment.allowed is False
    assert "阻止" in assessment.reason


def test_resource_policy_user_path_warns_without_background_defer():
    snapshot = DeviceHealthSnapshot("severe", datetime.now(timezone.utc), 0, "fixture")
    decision = evaluate_resource_policy(None, origin="user", device_status=snapshot)
    assert not decision.defer
    assert decision.warn_user


def test_local_service_error_does_not_echo_raw_error_body_or_prompt(env):
    _tmp, store, _tasks = env
    _sample(store)
    secret = "SYNTHETIC_SERVER_ERROR_PRIVATE_78d1"
    with FakeLocalService() as server:
        server.models_responder = (200, FakeLocalService._json({"data": [{"id": MODEL}]}), {}, 0, None)
        server.chat_responder = (500, secret.encode(), {"Content-Type": "text/plain"}, 0, None)
        service = _service(store)
        preview = _ready_preview(service, server, "synthetic prompt")
        with pytest.raises(LocalAIError) as captured:
            service.execute_preview(
                preview, port=server.port, model_id=MODEL, prompt="synthetic prompt",
                token=LocalAICancelToken(),
            )
        assert secret not in str(captured.value)
        assert "synthetic prompt" not in str(captured.value)


def test_external_redirect_is_rejected_and_never_followed(env):
    _tmp, store, _tasks = env
    with FakeLocalService() as server:
        server.models_responder = (
            302, b"", {"Location": "http://example.invalid/v1/models"}, 0, None,
        )
        service = _service(store)
        service.set_enabled(True)
        with pytest.raises(LocalAIError, match="重定向"):
            service.list_models(server.port, LocalAICancelToken())
        assert len(server.requests) == 1
        assert server.requests[0]["path"] == "/v1/models"


def test_chat_redirect_is_rejected_without_following_target(env):
    _tmp, store, _tasks = env
    _sample(store)
    with FakeLocalService() as server:
        service = _service(store)
        preview = _ready_preview(service, server, "redirect prompt")
        server.chat_responder = (
            307, b"", {"Location": "http://203.0.113.7:8000/upload"}, 0, None,
        )
        with pytest.raises(LocalAIError) as captured:
            service.execute_preview(
                preview, port=server.port, model_id=MODEL, prompt="redirect prompt",
                token=LocalAICancelToken(),
            )
        assert captured.value.category == "redirect_blocked"
        assert len([item for item in server.requests if item["method"] == "POST"]) == 1
        assert all(item["host"] == LOOPBACK_HOST for item in server.requests)
        assert all(item["path"] in {"/v1/models", CHAT_PATH} for item in server.requests)


def test_environment_proxy_cannot_change_fixed_loopback_target(env, monkeypatch):
    _tmp, store, _tasks = env
    with FakeLocalService() as server:
        monkeypatch.setenv("HTTP_PROXY", "http://198.51.100.42:8888")
        monkeypatch.setenv("http_proxy", "http://198.51.100.42:8888")
        service = _service(store)
        assert _enable_and_list(service, server) == (MODEL,)
        assert server.requests[0]["headers"]["Host"] == f"{LOOPBACK_HOST}:{server.port}"


def test_empty_model_list_is_explicitly_unavailable_and_not_guessed(env):
    _tmp, store, _tasks = env
    with FakeLocalService() as server:
        server.models_responder = (200, FakeLocalService._json({"data": []}), {}, 0, None)
        service = _service(store)
        assert _enable_and_list(service, server) == ()
        with pytest.raises(LocalAIError, match="先读取"):
            service.prepare_preview(server.port, MODEL, "提示")


def test_local_service_connection_failure_is_generic_and_never_falls_back(env):
    _tmp, store, _tasks = env
    with FakeLocalService() as server:
        server.connect_error = OSError("fixture exception must not leak")
        service = _service(store)
        service.set_enabled(True)
        with pytest.raises(LocalAIError) as captured:
            service.list_models(server.port, LocalAICancelToken())
        assert captured.value.category == "connection_error"
        assert "fixture exception" not in str(captured.value)
        assert server.requests == []


def test_model_that_disappears_after_preview_is_not_posted(env):
    _tmp, store, _tasks = env
    _sample(store)
    get_count = 0

    def models(_record):
        nonlocal get_count
        get_count += 1
        entries = [{"id": MODEL}] if get_count == 1 else []
        return 200, FakeLocalService._json({"data": entries}), {}, 0, None

    with FakeLocalService() as server:
        server.models_responder = models
        service = _service(store)
        service.set_enabled(True)
        service.list_models(server.port, LocalAICancelToken())
        preview = service.prepare_preview(server.port, MODEL, "服务状态变化")
        with pytest.raises(LocalAIError, match="不可用"):
            service.execute_preview(
                preview, port=server.port, model_id=MODEL, prompt="服务状态变化",
                token=LocalAICancelToken(),
            )
        assert not any(item["method"] == "POST" for item in server.requests)


@pytest.mark.parametrize("payload_kind,category", [
    ("invalid_json", "invalid_response"),
    ("oversized", "response_too_large"),
])
def test_malformed_or_oversized_response_is_bounded(env, payload_kind, category):
    _tmp, store, _tasks = env
    _sample(store)
    with FakeLocalService() as server:
        service = _service(store)
        preview = _ready_preview(service, server, "响应边界测试")
        payload = b"{bad-json" if payload_kind == "invalid_json" else b"x" * (1024 * 1024 + 1)
        server.chat_responder = (200, payload, {}, 0, None)
        with pytest.raises(LocalAIError) as captured:
            service.execute_preview(
                preview, port=server.port, model_id=MODEL, prompt="响应边界测试",
                token=LocalAICancelToken(),
            )
        assert captured.value.category == category


def test_tool_calls_are_rejected_and_never_executed(env):
    _tmp, store, _tasks = env
    _sample(store)
    with FakeLocalService() as server:
        service = _service(store)
        preview = _ready_preview(service, server)
        server.chat_responder = (200, FakeLocalService._json({"choices": [{"message": {
            "content": "文字", "tool_calls": [{"id": "fixture", "function": {"name": "run_shell"}}],
        }}]}), {}, 0, None)
        with pytest.raises(LocalAIError) as captured:
            service.execute_preview(
                preview, port=server.port, model_id=MODEL, prompt="合成提示文本",
                token=LocalAICancelToken(),
            )
        assert captured.value.category == "unsupported_response"
        assert not hasattr(service, "task_service")


def test_tool_call_finish_reason_is_rejected_even_without_message_payload(env):
    _tmp, store, _tasks = env
    _sample(store)
    with FakeLocalService() as server:
        service = _service(store)
        preview = _ready_preview(service, server)
        server.chat_responder = (200, FakeLocalService._json({"choices": [{
            "message": {"content": "文字"}, "finish_reason": "tool_calls",
        }]}), {}, 0, None)
        with pytest.raises(LocalAIError) as captured:
            service.execute_preview(
                preview, port=server.port, model_id=MODEL, prompt="合成提示文本",
                token=LocalAICancelToken(),
            )
        assert captured.value.category == "unsupported_response"


def test_slow_local_service_times_out_without_exposing_body(env):
    _tmp, store, _tasks = env
    with FakeLocalService() as server:
        server.models_responder = (200, FakeLocalService._json({"data": [{"id": MODEL}]}), {}, 0.4, None)
        service = LocalAIService(
            store.database_path, 10,
            transport=LocalAITransport(connect_timeout_seconds=0.1, request_timeout_seconds=0.1),
        )
        service.set_enabled(True)
        with pytest.raises(LocalAIError) as captured:
            service.list_models(server.port, LocalAICancelToken())
        assert captured.value.category == "timeout"


def test_chat_failure_keeps_only_content_free_attempt_metrics(env):
    _tmp, store, _tasks = env
    _sample(store)
    prompt = "SENSITIVE_SYNTHETIC_METRICS_PROMPT_83ab"
    with FakeLocalService() as server:
        server.chat_responder = (
            200,
            FakeLocalService._json({"choices": [{"message": {"content": "never read"}}]}),
            {}, 0.4, None,
        )
        service = LocalAIService(
            store.database_path, 10,
            transport=LocalAITransport(connect_timeout_seconds=0.1, request_timeout_seconds=0.1),
        )
        preview = _ready_preview(service, server, prompt)
        with pytest.raises(LocalAIError) as captured:
            service.execute_preview(
                preview, port=server.port, model_id=MODEL, prompt=prompt,
                token=LocalAICancelToken(),
            )
        error = captured.value
        assert error.category == "timeout"
        assert error.result_unknown is True
        assert error.input_bytes == len(prompt.encode("utf-8"))
        assert error.elapsed_ms is not None and error.elapsed_ms >= error.first_response_ms
        assert error.first_response_ms is not None
        assert error.end_assessment is not None and error.end_assessment.device_state == "normal"
        assert prompt not in str(error) and prompt not in repr(error)
        assert "never read" not in str(error)


def test_sqlite_is_read_only_and_prompts_answers_model_ids_never_enter_diagnostic_zip(env):
    tmp, store, _tasks = env
    _sample(store)
    prompt = "SYNTHETIC_PROMPT_PRIVATE_d9c2"
    answer = "SYNTHETIC_ANSWER_PRIVATE_b4f1"
    model_id = "SYNTHETIC_MODEL_PRIVATE_2c74"
    with FakeLocalService() as server:
        service = _service(store)
        service.set_enabled(True)
        server.models_responder = (200, FakeLocalService._json({"data": [{"id": model_id}]}), {}, 0, None)
        service.list_models(server.port, LocalAICancelToken())
        preview = service.prepare_preview(server.port, model_id, prompt)
        server.chat_responder = (200, FakeLocalService._json({"choices": [{"message": {
            "content": answer,
        }}]}), {}, 0, None)
        before_version = store.schema_version
        before_tables = {
            row[0] for row in store.connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'",
            ).fetchall()
        }
        service.execute_preview(
            preview, port=server.port, model_id=model_id, prompt=prompt,
            token=LocalAICancelToken(),
        )
        assert store.schema_version == before_version == 12
        assert {
            row[0] for row in store.connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'",
            ).fetchall()
        } == before_tables
        diagnostics = DiagnosticsService(store.database_path, tmp / "diagnostic-data").run()
        package = tmp / "diagnostic.zip"
        write_diagnostic_package(diagnostics, package)
        with zipfile.ZipFile(package) as archive:
            payload = b"".join(archive.read(name) for name in archive.namelist())
        for secret in (prompt, answer, model_id):
            assert secret.encode() not in payload
        database_dump = "\n".join(store.connection.iterdump()).encode()
        for secret in (prompt, answer, model_id):
            assert secret.encode() not in database_dump


def test_navigation_and_quick_command_only_route_to_experiment_panel(env):
    _tmp, store, tasks = env
    features = {item.feature_id: item for item in NAVIGATION_FEATURES}
    assert "ai.local" in features
    assert features["ai.local"].skill_ids == ()
    commands = {item.command_id: item for item in BuiltinCommandProvider(tasks).commands()}
    command = commands["quick.local.ai"]
    assert command.action == "local_ai"
    assert command.required_skill is None
    assert command.enabled


def test_app_opens_one_default_off_panel_without_connecting_or_starting_a_worker(env, monkeypatch):
    from types import SimpleNamespace
    from super_brain import app as app_module
    from super_brain import local_ai_gui
    from super_brain.local_ai import LocalAITransport

    _tmp, store, _tasks = env
    created = []

    class FakeWindow:
        def __init__(self):
            self.lifts = 0
            self.alive = True

        def winfo_exists(self):
            return self.alive

        def lift(self):
            self.lifts += 1

    class FakePanel:
        def __init__(self, master, service, *, on_close=None):
            self.window = FakeWindow()
            self.service = service
            self.on_close = on_close
            created.append(self)

    monkeypatch.setattr(local_ai_gui, "LocalAIWindow", FakePanel)
    network_calls = []
    monkeypatch.setattr(LocalAITransport, "list_models", lambda *_args, **_kwargs: network_calls.append("models"))
    monkeypatch.setattr(LocalAITransport, "complete", lambda *_args, **_kwargs: network_calls.append("chat"))
    app = object.__new__(app_module.SuperBrainApp)
    app.root = object()
    app.store = store
    app.config = SimpleNamespace(sample_interval_seconds=10)
    app._local_ai_window = None
    app.open_local_ai_center()
    first = app._local_ai_window
    assert first.service.enabled is False
    assert first.service.busy is False
    assert created == [first]
    app.open_local_ai_center()
    assert app._local_ai_window is first
    assert first.window.lifts == 1
    assert network_calls == []


def test_result_mailbox_discards_late_answer_after_window_close():
    from super_brain.local_ai_gui import _ResultMailbox

    mailbox = _ResultMailbox()
    mailbox.close()
    mailbox.publish(("ok", "chat", "SYNTHETIC_LATE_ANSWER"))
    assert mailbox.queue.empty()


def test_answer_renderer_keeps_instructions_literal_and_replaces_controls():
    from super_brain.local_ai_gui import _safe_render_text

    value = '<script>打开程序并执行命令</script>\x00\u202e'
    rendered = _safe_render_text(value)
    assert "<script>" in rendered
    assert "打开程序并执行命令" in rendered
    assert "\x00" not in rendered and "\u202e" not in rendered


def test_chat_error_summary_shows_only_content_free_metrics():
    from super_brain.local_ai import LocalAIResourceAssessment
    from super_brain.local_ai_gui import LocalAIWindow

    class Variable:
        value = ""

        def set(self, value):
            self.value = value

    prompt = "PRIVATE_SYNTHETIC_CHAT_TEXT_44d3"
    error = LocalAIError("timeout", "本机服务响应超时。", prompt_send_started=True)
    error.input_bytes = len(prompt.encode())
    error.first_response_ms = 21.0
    error.elapsed_ms = 101.0
    error.end_assessment = LocalAIResourceAssessment(
        "normal", "2026-10-24T00:00:00+00:00", GIB * 4, True, "fresh cached sample",
    )
    ui = object.__new__(LocalAIWindow)
    ui.status_var = Variable()
    ui._job_started_at = time.monotonic() - 0.1
    rendered = []
    ui._set_preview_text = rendered.append
    ui._handle_outcome(("error", "chat", error))
    assert rendered and "错误类别：timeout" in rendered[-1]
    assert f"输入：{len(prompt.encode())} 字节 UTF-8" in rendered[-1]
    assert "首响应：21 ms" in rendered[-1]
    assert "完整耗时：101 ms" in rendered[-1]
    assert "结束设备状态：normal" in rendered[-1]
    assert prompt not in rendered[-1]


def test_no_model_startup_persistence_or_new_database_is_created(env):
    tmp, store, _tasks = env
    service = _service(store)
    assert not service.enabled
    assert not list(tmp.rglob("*local-ai*"))
    assert not (tmp / "personal-knowledge.sqlite3").exists()
    assert store.schema_version == 12
