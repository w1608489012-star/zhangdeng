"""Single, explicitly confirmed V1 application launch for registered targets."""
from __future__ import annotations

import secrets
import threading
import time
from typing import Any

from .application_task_facts import verify_application_task, verify_real_application_launch_task


class _PinnedRegisteredLauncher:
    """Recheck the registered executable identity at the V1 process-creation gate."""

    def __init__(self, applications, delegate, target_id: int, task_id: str):
        self._applications = applications
        self._delegate = delegate
        self._target_id = int(target_id)
        self._task_id = str(task_id)

    def launch(self, authorization):
        record = self._applications._record(self._target_id)
        if record is None or str(authorization.task_id) != self._task_id:
            raise RuntimeError("V1 启动授权与当前已登记目标不一致")
        if (int(authorization.application.target_id) != self._target_id
                or str(authorization.application.executable_path) != str(record["path"])
                or str(authorization.application.canonical_path) != str(record["canonical"])
                or dict(authorization.application.file_identity) != dict(record["identity"])):
            raise RuntimeError("V1 启动授权中的应用身份已变化")
        with self._applications.pin_file_for_launch(self._target_id):
            if not self._applications.validate_file_fingerprint(self._target_id):
                raise RuntimeError("应用内容指纹在启动前已变化")
            return self._delegate.launch(authorization)


class ApplicationDirectLaunchAdapter:
    """Routes one user-selected app through V1 TaskService with no alternate launcher."""

    PREVIEW_TTL_SECONDS = 120.0

    def __init__(self, tasks, applications, *, launcher_factory=None):
        self._tasks = tasks
        self._applications = applications
        self._launcher_factory = launcher_factory
        self._owner_thread = threading.get_ident()
        self._lock = threading.RLock()
        self._closed = False
        self._pending: dict[str, Any] | None = None
        self._public: dict[str, Any] = {}
        self._token = ""
        self._worker: threading.Thread | None = None
        self._worker_result = None
        self._worker_error = False
        self._state = "idle"
        self._task_id = ""
        self._target_id = 0
        self._canonical = ""
        self._executable = ""
        self._name = ""
        self._process_id: int | None = None
        self._process_created: bool | None = None
        self._process_active: bool | None = None
        self._status = "每次单应用启动均须重新预览并明确确认；不会自动重试。"

    def _assert_owner(self) -> None:
        if self._closed or threading.get_ident() != self._owner_thread:
            raise RuntimeError("单应用启动入口不可用；操作保持阻断。")

    @property
    def enabled(self) -> bool:
        return not self._closed and self._tasks is not None and self._applications is not None

    @property
    def state(self) -> str:
        return self._state

    @property
    def status(self) -> str:
        return self._status

    @property
    def preview(self) -> dict[str, Any]:
        return dict(self._public)

    @property
    def preview_open(self) -> bool:
        return self._pending is not None

    @property
    def confirmation_available(self) -> bool:
        return bool(self._pending and self._token and self._state == "awaiting_confirmation")

    @property
    def busy(self) -> bool:
        return self._state in {"starting", "running"} or bool(self._worker and self._worker.is_alive())

    @property
    def unresolved(self) -> bool:
        return self._state == "unknown"

    @property
    def navigation_blocked(self) -> bool:
        return self._state in {"awaiting_confirmation", "starting", "running", "unknown"}

    @property
    def process_created(self) -> bool | None:
        return self._process_created

    @property
    def process_active(self) -> bool | None:
        return self._process_active

    @property
    def process_id(self) -> int | None:
        return self._process_id

    @property
    def can_prepare(self) -> bool:
        if not self.enabled or self.navigation_blocked:
            return False
        target_id = self._applications.target_id
        if target_id is None or not self._applications.authorized:
            return False
        return bool(self._applications.validate_file_fingerprint(int(target_id)))

    def _persisted_unknown_allows_close(self) -> bool:
        # A stopped worker is necessary but does not establish durable evidence.
        if (self._state != "unknown" or not self._task_id
                or (self._worker is not None and self._worker.is_alive())):
            return False
        # An owned temporary executable could be removed during shutdown while
        # its process is still active. Keep that resource owner open if unknown.
        try:
            from pathlib import Path
            executable = Path(self._executable).resolve(strict=True)
            owned_root = self._applications._root.resolve(strict=True)
            if executable.is_relative_to(owned_root):
                return False
            facts = self._read_real_facts()
            return (facts.get("verified") is True and facts.get("state") == "unknown"
                    and facts.get("execution_attempted") is True)
        except Exception:
            return False

    @property
    def can_close(self) -> bool:
        if self.busy:
            return False
        if self.unresolved:
            return self._persisted_unknown_allows_close()
        if self._pending is not None:
            return False
        if self._process_id and self._process_created:
            try:
                from .workspace_execution_lab import WorkspaceExecutionLabAdapter
                facts = WorkspaceExecutionLabAdapter._process_facts(self._process_id)
                if (facts and facts.get("active") is True
                        and self._is_inside_owned_root(str(facts.get("image_path") or ""))):
                    return False
            except Exception:
                if self._is_inside_owned_root(self._executable):
                    return False
        return True

    @property
    def close_reason(self) -> str:
        if self.unresolved:
            return "启动结果尚未确认；持久记录或资源释放条件未核实，暂不能关闭。"
        if self.busy:
            return "V1 启动任务仍在处理；不能提前关闭资源。"
        if self._pending is not None:
            return "仍有待确认启动预览；请先取消或明确完成确认。"
        if not self.can_close:
            return "隔离目标进程仍运行；等待其自然退出后再清理隔离资源。"
        return ""

    def _is_inside_owned_root(self, value: str) -> bool:
        try:
            from pathlib import Path
            path = Path(value).resolve(strict=False)
            root = self._applications._root.resolve(strict=True)
            return path.is_relative_to(root)
        except (OSError, ValueError, AttributeError):
            return False

    def prepare_preview(self, target_id: int) -> bool:
        self._assert_owner()
        with self._lock:
            if not self.can_prepare or int(target_id) != int(self._applications.target_id or 0):
                self._status = "当前没有已登记、已授权且身份可复核的选中应用。"
                return False
            try:
                self._applications._assert_registered_target(
                    target_id=int(target_id), require_authorized=True,
                )
                record = self._applications._record(int(target_id))
                if record is None:
                    raise RuntimeError("选中目标不是本次会话登记的应用")
                task_preview = self._tasks.prepare_launch("app.launch", int(target_id))
                task_id = str(task_preview.task_id)
                if (str(task_preview.application.canonical_path) != str(record["canonical"])
                        or str(task_preview.application.executable_path) != str(record["path"])
                        or dict(task_preview.application.file_identity) != dict(record["identity"])):
                    raise RuntimeError("V1 预览身份与已登记目标不一致")
                self._pending = {
                    "task_id": task_id,
                    "target_id": int(target_id),
                    "canonical": str(record["canonical"]),
                    "executable": str(record["path"]),
                    "identity": dict(record["identity"]),
                    "sha256": str(record["sha256"]),
                    "name": str(record["name"]),
                    "device_state": str(task_preview.device_status.state),
                    "warning_required": bool(task_preview.resource_decision.warn_user),
                    "created": time.monotonic(),
                }
                self._token = secrets.token_urlsafe(32)
                self._task_id = task_id
                self._target_id = int(target_id)
                self._canonical = str(record["canonical"])
                self._executable = str(record["path"])
                self._name = str(record["name"])
                self._state = "awaiting_confirmation"
                self._public = {
                    "token": self._token,
                    "target_id": int(target_id),
                    "name": self._name[:120],
                    "identity_text": "已复核注册身份与 SHA-256 内容指纹",
                    "permission_text": "V1 app.launch 目标权限有效；本次任务尚未确认",
                    "resource_text": self._resource_label(str(task_preview.device_status.state)),
                    "warning_required": bool(task_preview.resource_decision.warn_user),
                    "execution_text": "预览已写入 V1 任务和预检记录；尚未消费启动权限",
                }
                self._status = "V1 启动预览已生成；尚未确认、消费授权或创建进程。"
                return True
            except Exception as exc:
                self._pending = None
                self._token = ""
                self._state = "failed"
                self._status = str(exc)[:200]
                return False

    @staticmethod
    def _resource_label(state: str) -> str:
        return {
            "normal": "资源状态：V1 当前读取为正常",
            "warning": "资源状态：V1 当前读取到警告",
            "severe": "资源状态：V1 当前读取到严重候选状态",
            "unknown": "资源状态：未知；不会启动额外采样",
        }.get(state, "资源状态：待复核")

    def cancel_preview(self, token: str) -> bool:
        self._assert_owner()
        with self._lock:
            if not self._token or not secrets.compare_digest(self._token, str(token or "")):
                self._status = "预览令牌已失效；没有执行操作。"
                return False
            pending = self._pending
            if pending is None or self._state != "awaiting_confirmation":
                return False
            try:
                self._tasks.cancel_task(str(pending["task_id"]))
                facts = verify_application_task(
                    self._tasks.store, str(pending["task_id"]), int(pending["target_id"]),
                    str(pending["canonical"]), str(pending["executable"]),
                )
                if not facts.get("verified") or facts.get("status") != "cancelled":
                    raise RuntimeError("V1 取消结果无法独立回读")
            except Exception:
                self._state = "unknown"
                self._status = "预览取消结果无法核实；保持 UNKNOWN，不会启动。"
                self._public["execution_text"] = self._status
                return False
            self._pending = None
            self._token = ""
            self._public = {}
            self._state = "cancelled"
            self._status = "已取消启动预览；V1 任务和拒绝授权审计已回读，没有创建进程。"
            return True

    def confirm(self, token: str, acknowledge_warning: bool = False) -> bool:
        self._assert_owner()
        with self._lock:
            pending = self._pending
            if (pending is None or self._state != "awaiting_confirmation" or not self._token
                    or not secrets.compare_digest(self._token, str(token or ""))):
                self._status = "确认令牌过期或已使用；没有重复提交。"
                return False
            if time.monotonic() - float(pending["created"]) > self.PREVIEW_TTL_SECONDS:
                self._status = "启动预览已过期；请重新核验目标。"
                return False
            try:
                self._applications._assert_registered_target(
                    target_id=int(pending["target_id"]), require_authorized=True,
                )
                record = self._applications._record(int(pending["target_id"]))
                if (record is None or str(record["canonical"]) != str(pending["canonical"])
                        or str(record["path"]) != str(pending["executable"])
                        or dict(record["identity"]) != dict(pending["identity"])
                        or not secrets.compare_digest(str(record["sha256"]), str(pending["sha256"]))
                        or not self._applications.validate_file_fingerprint(int(pending["target_id"]))):
                    raise RuntimeError("应用目标身份或内容指纹发生变化")
                task = self._tasks.store.get_task(str(pending["task_id"]))
                if task is None or str(task["status"]) != "awaiting_authorization":
                    raise RuntimeError("V1 任务不再等待本次启动确认")
                result = self._tasks.approve_launch(
                    str(pending["task_id"]), user_confirmed=True,
                    acknowledged_device_state=(str(pending["device_state"])
                                               if acknowledge_warning else ""),
                )
                if result.requires_warning_acknowledgement:
                    self._public["warning_required"] = True
                    self._public["execution_text"] = "V1 要求用户确认当前资源警告；尚未消费启动授权。"
                    self._status = "V1 要求明确确认资源警告；请阅读后再次确认。"
                    return False
                if result.request is None:
                    self._state = "failed"
                    self._token = ""
                    self._status = "V1 未签发一次性启动授权；没有调用启动器。"
                    return False
                self._token = ""
                self._public["execution_text"] = "V1 已签发一次性授权；正在启动并核验进程结果。"
                self._request = result.request
                self._worker_result = None
                self._worker_error = False
                self._state = "starting"
                self._worker = threading.Thread(
                    target=self._execute_worker,
                    args=(result.request, int(pending["target_id"]), str(pending["task_id"])),
                    name="zhangdeng-app-direct-launch", daemon=False,
                )
                self._worker.start()
                self._state = "running"
                self._pending = None
                self._status = "V1 已取得本次一次性授权；应用正在启动。"
                return True
            except Exception:
                self._state = "unknown"
                self._status = "授权或启动结果无法确认；保持 UNKNOWN，不会自动重试。"
                self._public["execution_text"] = self._status
                self._token = ""
                return False

    def _execute_worker(self, request, target_id: int, task_id: str) -> None:
        try:
            if self._launcher_factory is None:
                from super_brain.launcher import WindowsApplicationLauncher
                launcher = WindowsApplicationLauncher(observation_milliseconds=250)
            else:
                launcher = self._launcher_factory()
            guarded = _PinnedRegisteredLauncher(self._applications, launcher, target_id, task_id)
            self._worker_result = self._tasks.execute_launch_request(request, guarded)
        except Exception:
            self._worker_error = True

    def poll(self) -> bool:
        self._assert_owner()
        with self._lock:
            worker = self._worker
            if worker is None or worker.is_alive():
                return False
            worker.join(timeout=0)
            self._worker = None
            try:
                if self._worker_error:
                    task = self._tasks.store.get_task(self._task_id)
                    if task is not None and str(task["status"]) == "running":
                        self._tasks.mark_launch_unknown(self._task_id, "launcher_response_unknown")
                    elif (task is not None and str(task["status"]) == "pending"
                          and task["execution_attempted_at_utc"] is None):
                        self._tasks.cancel_task(self._task_id)
                        cancelled = verify_application_task(
                            self._tasks.store, self._task_id, self._target_id,
                            self._canonical, self._executable,
                        )
                        if not cancelled.get("verified") or cancelled.get("status") != "cancelled":
                            raise RuntimeError("V1 未执行任务取消事实无法核验")
                        self._state = "cancelled"
                        self._status = "V1 执行门未消费授权；已取消待执行任务并独立回读。"
                        return True
                    else:
                        self._state = "unknown"
                        self._status = "V1 执行回读不能证明授权是否已消费；保持 UNKNOWN。"
                        self._public["execution_text"] = self._status
                        return False
                elif self._worker_result is not None:
                    self._tasks.finish_launch(self._task_id, self._worker_result)
                else:
                    self._state = "unknown"
                    self._status = "工作线程结束但没有返回结果；保持 UNKNOWN。"
                    self._public["execution_text"] = self._status
                    return False
            except Exception:
                self._state = "unknown"
                self._status = "V1 结果写入或读取未能确认；保持 UNKNOWN，不会重试。"
                self._public["execution_text"] = self._status
                return False
            facts = self._read_real_facts()
            return self._apply_verified_facts(facts)

    def _read_real_facts(self) -> dict[str, Any]:
        return verify_real_application_launch_task(
            self._tasks.store, self._task_id, self._target_id, self._canonical, self._executable,
        )

    def _apply_verified_facts(self, facts: dict[str, Any]) -> bool:
        if not facts.get("verified"):
            self._state = "unknown"
            self._status = "启动结果无法核对，请人工检查；不会自动重试。"
            self._public["execution_text"] = self._status
            return False
        self._process_created = facts.get("process_created")
        self._process_id = facts.get("process_id")
        self._process_active = self._observe_process(self._process_id, self._process_created)
        self._state = str(facts["state"])
        if self._state == "unknown":
            self._status = "启动结果尚无法确认，请人工核对；不会自动重试。"
            self._public["execution_text"] = self._status
            return False
        if self._state == "completed":
            self._status = ("V1 任务与审计已独立回读：进程创建已确认；"
                            + ("目标进程仍运行。" if self._process_active is True else
                               "目标进程已退出。" if self._process_active is False else
                               "当前进程状态暂不可读。")
                            + " 应用任务结果需另行确认。")
            self._public["execution_text"] = self._status
            return True
        if self._state == "failed":
            if self._process_created is True:
                code = facts.get("exit_code")
                self._status = ("进程已创建并已退出，退出码为 " + str(code)
                                + "；无法据此确认应用任务完成。"
                                if type(code) is int else
                                "进程已创建，但无法确认其持续运行；应用任务结果尚未确认。")
            elif self._process_created is False:
                self._status = "启动请求未提交，未创建进程。"
            else:
                self._status = "启动结果尚无法确认，请人工核对；不会自动重试。"
            self._public["execution_text"] = self._status
            return True
        self._status = str(facts["label"])
        self._public["execution_text"] = self._status
        return True

    @staticmethod
    def _observe_process(process_id: int | None, process_created: bool | None) -> bool | None:
        if process_created is False:
            return False
        if process_created is not True or process_id is None:
            return None
        try:
            from .workspace_execution_lab import WorkspaceExecutionLabAdapter
            facts = WorkspaceExecutionLabAdapter._process_facts(int(process_id))
            return bool(facts["active"]) if facts is not None else None
        except Exception:
            return None

    def recover_readonly(self) -> bool:
        self._assert_owner()
        with self._lock:
            if self._state != "unknown" or not self._task_id:
                return False
            return self._apply_verified_facts(self._read_real_facts())

    def prepare_close(self) -> bool:
        self._assert_owner()
        with self._lock:
            if self.can_close:
                return True
            self._status = self.close_reason or "单应用启动操作尚未完成；拒绝清理业务资源。"
            return False

    def close(self) -> bool:
        if self._closed:
            return True
        if not self.prepare_close():
            return False
        with self._lock:
            # Discard only volatile UI capabilities after durable verification.
            # The V1 task and its authorization/audit records are untouched.
            self._token = ""
            self._pending = None
            self._closed = True
        return True
