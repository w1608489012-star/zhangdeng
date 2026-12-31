"""Explicit isolated application execution lab using only a fixed in-process test substitute."""
from __future__ import annotations

import json
import os
import secrets
import sqlite3
import threading
import time
import uuid
from typing import Mapping

from super_brain import tasking as tasking_module
from super_brain.coordination import SchedulingWait
from super_brain.launcher import LaunchOutcome
from super_brain.permissions import PermissionDenied, is_valid_application_launch_authorization
from super_brain.tasking import ApplicationLaunchRequest

from .application_task_facts import verify_application_task

_SKILL = "app.launch"
_PERMISSION = "application.launch"
_PREVIEW_TTL = 120.0
_HISTORY_LIMIT = 20

_SCENARIOS = {
    "success": ("模拟成功观察", "模拟结果：固定测试替身返回成功观察；不代表真实程序运行。"),
    "failure": ("模拟失败", "模拟结果：固定测试替身返回受控失败；不代表真实程序运行。"),
    "not_submitted": ("模拟请求未提交", "模拟结果：替身没有提交任何系统启动请求。"),
    "unconfirmed": ("模拟提交但未确认", "模拟结果：替身记录已提交但无法确认；不代表真实程序运行。"),
    "unknown": ("执行区间未知", "模拟结果：替身进入不确定区间；需要只读核查，不会重试。"),
}


class _FixedTestSubstitute:
    """Closed, deterministic stand-in; accepts no command, path or launcher from QML."""
    def __init__(self, scenario: str) -> None:
        if scenario not in _SCENARIOS:
            raise ValueError("不支持的固定模拟场景")
        self._scenario = scenario
        self.calls = 0

    def launch(self, authorization) -> LaunchOutcome:
        if not is_valid_application_launch_authorization(authorization):
            raise PermissionDenied("固定测试替身拒绝无效授权对象")
        self.calls += 1
        if self._scenario == "unknown":
            raise RuntimeError("fixed test substitute produced an unknown outcome")
        if self._scenario == "not_submitted":
            return LaunchOutcome(False, False, None, "固定测试替身：未提交请求")
        if self._scenario in {"failure", "unconfirmed"}:
            detail = ("固定测试替身：模拟失败结果" if self._scenario == "failure"
                      else "固定测试替身：已提交但未确认")
            return LaunchOutcome(True, False, None, detail)
        return LaunchOutcome(True, True, None, "固定测试替身：成功观察；没有真实进程")


class ApplicationExecutionLabAdapter:
    """Owns one approved task at a time and never constructs a real launcher."""
    def __init__(self, tasks, catalog, *, enabled: bool, execution_consumers: tuple[object, ...] = ()) -> None:
        self._tasks = tasks
        self._store = tasks.store
        self._catalog = catalog
        self._enabled = bool(enabled)
        self._consumers_isolated = not execution_consumers
        self._lock = threading.RLock()
        self._closed = False
        self._active = False
        self._safe_ready = False
        self._preview: dict[str, object] | None = None
        self._public: dict[str, object] = {}
        self._confirmation_open = False
        self._unresolved: dict[str, object] | None = None
        self._pending_admission: dict[str, object] | None = None
        self._history: list[dict[str, str]] = []
        self._history_truncated = False
        self._close_decision_required = False
        self._abandon_temporary_on_close = False
        self._last_substitute_calls = 0
        self._status = "隔离模拟执行未启用；未生成应用任务。"
        if self._enabled and self._consumers_isolated and os.name == "nt":
            try:
                self._catalog.enable_execution_safety_guard()
                self._safe_ready = True
                self._status = "固定测试替身执行已就绪；真实应用启动仍锁定。"
            except Exception:
                self._status = "隔离数据库路径身份保护未能确认；模拟授权消费保持锁定。"

    @property
    def enabled(self) -> bool:
        return self._enabled and not self._closed

    @property
    def available(self) -> bool:
        return self.enabled and self._active and self._safe_ready and self._consumers_isolated

    @property
    def status(self) -> str:
        return self._status

    @property
    def preview_open(self) -> bool:
        return self._preview is not None

    @property
    def confirmation_open(self) -> bool:
        return self._confirmation_open

    @property
    def preview(self) -> dict[str, object]:
        return dict(self._public)

    @property
    def history(self) -> list[dict[str, str]]:
        return [dict(row) for row in self._history]

    @property
    def history_truncated(self) -> bool:
        return self._history_truncated

    @property
    def recovery_available(self) -> bool:
        return self._unresolved is not None or self._pending_admission is not None

    @property
    def close_decision_required(self) -> bool:
        return self._close_decision_required

    @property
    def close_prompt(self) -> str:
        return ("仍有消费后或未知任务状态。可以再次只读核验；若确认退出，本次临时任务、事件和审计会随隔离数据库清理。"
                if self._close_decision_required else "")

    @property
    def scenarios(self) -> list[dict[str, str]]:
        return [{"key": key, "label": value[0]} for key, value in _SCENARIOS.items()]

    @property
    def mode_notice(self) -> str:
        if not self.enabled:
            return "固定测试替身模拟执行仅在显式隔离应用执行实验中接入；默认演示与普通应用实验均保持关闭。"
        if not self._safe_ready:
            return self._status
        return ("将消费 V1 的一次性 application.launch 授权，并写入本次临时任务、事件及模拟结果审计。"
                "执行端固定为进程内测试替身；不调用启动器、不创建进程、不激活窗口。")

    @property
    def history_notice(self) -> str:
        return "仅显示该合成目标最近 20 条应用任务；状态依任务、事件、V1执行门和结果审计回读。" if self._history_truncated else ""

    def _facts(self, record: Mapping[str, object]) -> dict[str, object]:
        return verify_application_task(
            self._store, str(record["task_id"]), int(record["target_id"]),
            str(record["canonical_path"]), str(record["executable_path"]), allow_simulation=True,
            scenario=(str(record["scenario"]) if record.get("scenario") in _SCENARIOS else None),
        )

    def _refresh_history(self, binding: Mapping[str, object]) -> None:
        target_id = int(binding["target_id"])
        rows = self._store.connection.execute(
            """SELECT task_id, created_at_utc FROM tasks
                 WHERE skill_id = ? AND target_id = ? AND origin = 'user'
                   AND EXISTS (SELECT 1 FROM task_events e WHERE e.task_id = tasks.task_id
                               AND e.event_name = 'preview_created')
                 ORDER BY created_at_utc DESC, task_id DESC LIMIT ?""",
            (_SKILL, target_id, _HISTORY_LIMIT + 1),
        ).fetchall()
        self._history_truncated = len(rows) > _HISTORY_LIMIT
        visible = []
        for row in rows[:_HISTORY_LIMIT]:
            record = {"task_id": str(row["task_id"]), "target_id": target_id,
                      "canonical_path": str(binding["canonical_path"]),
                      "executable_path": str(binding["executable_path"])}
            facts = self._facts(record)
            visible.append({"task_text": "应用任务",
                            "status_text": str(facts.get("label", "未知：记录不可核验")),
                            "occurred_at": str(facts.get("created_at", row["created_at_utc"])),
                            "source_text": "隔离数据库 · V1任务与权限审计回读"})
        self._history = visible

    def refresh_history(self) -> None:
        with self._lock:
            if not self.available:
                self._status = "应用实验未激活；没有读取任务历史。"
                return
            try:
                with self._catalog.guarded_launch_target(self._catalog.selected_token) as binding:
                    self._refresh_history(binding)
                self._status = "已只读读取所选合成目标的应用任务与结果。"
            except Exception:
                self._history = []
                self._history_truncated = False
                self._status = "当前目标身份无法核验；历史显示未知，未执行写入。"

    def _make_public(self, record: Mapping[str, object], label: str) -> dict[str, object]:
        title, _description = _SCENARIOS[str(record["scenario"])]
        return {"token": str(record["token"]), "target_name": str(record["display_name"]),
                "target_location": str(record["location_label"]),
                "identity_text": "完整文件身份已在固定合成目录中复核",
                "permission_text": "目标授权、全局技能及 V1 一次性确认均须再次核验",
                "scenario_text": title, "task_state_text": label,
                "execution_text": "仅调用固定进程内测试替身；真实应用启动、进程与窗口均锁定",
                "warning_required": bool(record["warn_user"]), "resource_text": str(record["resource_text"])}

    def prepare_simulation(self, candidate_token: str, scenario: str) -> bool:
        with self._lock:
            if not self.available:
                self._status = "显式模拟执行模式未就绪；没有创建任务。"
                return False
            if self._unresolved is not None or self._pending_admission is not None:
                self._status = "先核验或取消上一次准确任务；没有创建新任务。"
                return False
            if self._preview is not None or scenario not in _SCENARIOS:
                self._status = "已有模拟确认待处理或场景无效；没有创建新任务。"
                return False
            task_id = str(uuid.uuid4())
            record = None
            try:
                with self._tasks._execution_lock:
                    with self._catalog.guarded_launch_target(candidate_token) as binding:
                        record = {**binding, "task_id": task_id, "scenario": scenario}
                        if self._store.get_task(task_id) is not None:
                            self._status = "任务标识重复；未触碰已有记录。"
                            return False
                        preview = self._tasks.prepare_launch(_SKILL, int(binding["target_id"]), task_id=task_id)
                        application = preview.application
                        if (str(preview.task_id) != task_id or int(application.target_id) != int(binding["target_id"])
                                or str(application.executable_path) != str(binding["executable_path"])
                                or str(application.canonical_path) != str(binding["canonical_path"])
                                or dict(application.file_identity) != dict(binding["file_identity"])):
                            raise ValueError("V1 预览目标身份不匹配")
                        facts = self._facts(record)
                        if (not facts.get("verified") or facts.get("status") != "awaiting_authorization"
                                or facts.get("authorization_decision") != "pending"):
                            raise ValueError("V1 预检任务、事件或审计无法一致回读")
                        decision, device = preview.resource_decision, preview.device_status
                        record.update({"token": secrets.token_urlsafe(32),
                                       "expires_at": time.monotonic() + _PREVIEW_TTL,
                                       "device_state": str(device.state), "warn_user": bool(decision.warn_user),
                                       "resource_text": ("实验数据库已有资源状态" if str(device.state) != "unknown"
                                                         else "资源状态未知；本次不会触发采样")})
                        self._preview = record
                        self._public = self._make_public(record, "V1 已创建待授权任务；尚未批准或消费")
                        self._confirmation_open = True
                        self._status = "V1 预检与授权事实已写入临时数据库；等待本次模拟确认。"
                        self._refresh_history(binding)
                        return True
            except Exception:
                if record is None:
                    self._status = "目标身份、权限或 V1 预检未通过；没有创建可核验任务。"
                    return False
                try:
                    task = self._store.get_task(task_id)
                except Exception:
                    task = "read_error"
                if task is None:
                    self._status = "预览失败；已准确回读确认本次任务未写入。"
                    return False
                if task == "read_error":
                    self._unresolved = dict(record)
                    self._status = "预览失败；准确任务读取也失败，已锁定并保留恢复记录。"
                    return False
                try:
                    facts = self._facts(record)
                    if (facts.get("verified") and facts.get("execution_attempted") is False
                            and facts.get("status") in {"awaiting_authorization", "pending"}):
                        facts = self._cancel_exact(record)
                except Exception:
                    facts = {"verified": False, "label": "准确任务回读或取消核验失败"}
                if (facts.get("verified") and facts.get("status") == "cancelled"
                        and facts.get("execution_attempted") is False):
                    self._unresolved = None
                    self._status = "预览失败；本次准确任务已取消并核验，未尝试执行。"
                    return False
                self._unresolved = dict(record)
                self._status = "预览失败；准确任务未能证明安全终止，已锁定并保留恢复记录。"
                return False

    def _cancel_exact(self, record: Mapping[str, object]) -> dict[str, object]:
        facts = self._facts(record)
        if not facts.get("verified") or facts.get("execution_attempted") is not False:
            return {"verified": False, "label": "未知：任务事实不一致或执行门已尝试"}
        if facts.get("status") not in {"awaiting_authorization", "pending"}:
            return facts
        self._tasks.cancel_task(str(record["task_id"]))
        return self._facts(record)

    def _token_matches(self, token: object, record: Mapping[str, object]) -> bool:
        return (isinstance(token, str) and bool(token)
                and secrets.compare_digest(token, str(record.get("token", ""))))

    def cancel_preview(self, token: str) -> bool:
        with self._lock:
            record = self._preview
            if record is None or not self._token_matches(token, record):
                self._status = "确认令牌已失效；当前状态未变更。"
                return False
            self._preview = None
            self._public = {}
            self._confirmation_open = False
            try:
                with self._tasks._execution_lock:
                    facts = self._cancel_exact(record)
            except Exception:
                facts = {"verified": False, "label": "未知：取消结果不可核验；没有自动重试"}
            if facts.get("verified") and facts.get("status") == "cancelled":
                self._status = str(facts.get("label"))
                self._refresh_history(record)
                return True
            self._unresolved = dict(record)
            self._status = str(facts.get("label", "未知：准确任务待核查"))
            return False

    def open_confirmation(self) -> bool:
        with self._lock:
            record = self._preview
            if (not self.available or record is None
                    or time.monotonic() > float(record.get("expires_at", 0))):
                self._status = "没有仍有效的模拟确认；请重新核对。"
                self._confirmation_open = False
                return False
            self._confirmation_open = True
            return True

    def _rotate_confirmation(self, record: dict[str, object], device, decision) -> None:
        record["token"] = secrets.token_urlsafe(32)
        record["expires_at"] = time.monotonic() + _PREVIEW_TTL
        record["device_state"] = str(device.state)
        record["warn_user"] = bool(decision.warn_user)
        record["resource_text"] = ("实验数据库已有资源状态" if str(device.state) != "unknown"
                                   else "资源状态未知；本次不会触发采样")
        self._preview = record
        self._public = self._make_public(record, "资源状态变化；原确认失效，请重新审阅")
        self._confirmation_open = False

    def confirm_simulation(self, token: str, acknowledge_warning: bool) -> bool:
        with self._lock:
            record = self._preview
            if (not self.available or record is None or not self._token_matches(token, record)
                    or time.monotonic() > float(record.get("expires_at", 0))):
                self._status = "模拟确认已过期、失效或被锁定；没有消费授权。"
                return False
            if bool(record["warn_user"]) and not acknowledge_warning:
                self._status = "资源状态需要明确确认；授权仍未批准。"
                return False
            try:
                with self._tasks._execution_lock:
                    with self._catalog.guarded_launch_target(str(record["candidate_token"])) as binding:
                        if binding["fingerprint"] != record["fingerprint"]:
                            raise ValueError("target binding changed")
                        facts = self._facts(record)
                        if (not facts.get("verified") or facts.get("status") != "awaiting_authorization"
                                or facts.get("authorization_decision") != "pending"
                                or facts.get("execution_attempted") is not False):
                            raise ValueError("preapproval facts changed")
                        current_device = self._tasks.device_status.current()
                        skill = self._tasks.skills.get(_SKILL)
                        decision = tasking_module.evaluate_resource_policy(
                            skill.manifest, origin="user", device_status=current_device)
                        if (str(current_device.state) != str(record["device_state"])
                                or bool(decision.warn_user) != bool(record["warn_user"])):
                            self._rotate_confirmation(dict(record), current_device, decision)
                            self._status = "资源状态在确认前发生变化；旧令牌已失效，需再次审阅。"
                            return False
                        approval = self._tasks.approve_launch(
                            str(record["task_id"]), user_confirmed=True,
                            acknowledged_device_state=(str(current_device.state) if acknowledge_warning else ""))
                        if approval.requires_warning_acknowledgement:
                            device = approval.device_status or self._tasks.device_status.current()
                            decision = tasking_module.evaluate_resource_policy(
                                skill.manifest, origin="user", device_status=device)
                            self._rotate_confirmation(dict(record), device, decision)
                            self._status = "V1 在批准时发现资源警告变化；等待新的明确确认。"
                            return False
                        request = approval.request
                        if not isinstance(request, ApplicationLaunchRequest):
                            raise ValueError("V1 未返回本次有效授权请求")
                        authorization, app = request.authorization, request.authorization.application
                        if (not is_valid_application_launch_authorization(authorization)
                                or str(authorization.task_id) != str(record["task_id"])
                                or str(authorization.skill_id) != _SKILL
                                or str(authorization.permission) != _PERMISSION
                                or int(app.target_id) != int(record["target_id"])
                                or str(app.executable_path) != str(record["executable_path"])
                                or str(app.canonical_path) != str(record["canonical_path"])
                                or dict(app.file_identity) != dict(record["file_identity"])):
                            raise ValueError("V1 授权请求与精确合成目标不一致")
                        approved = self._facts(record)
                        if (not approved.get("verified") or approved.get("status") != "pending"
                                or approved.get("authorization_decision") != "approved"
                                or approved.get("execution_attempted") is not False):
                            raise ValueError("批准任务和审计事实不一致")
                        # The request stays in this stack frame; there is no queue or worker.
                        self._preview, self._public = None, {}
                        self._confirmation_open = False
                        self._execute_once(request, record)
                        self._refresh_history(binding)
                        return bool(self._status.startswith(("模拟成功", "模拟失败", "模拟请求未提交",
                                                            "模拟已提交但结果未确认", "执行结果未知",
                                                            "准入等待", "消费后门槛拒绝")))
            except SchedulingWait:
                self._preview, self._public = None, {}
                self._confirmation_open = False
                self._pending_admission = dict(record)
                facts = self._facts(record)
                if (facts.get("verified") and facts.get("status") == "pending"
                        and facts.get("execution_attempted") is False):
                    self._status = "准入等待：V1 未消费一次性授权，也未调用测试替身；可明确取消。"
                else:
                    self._unresolved = dict(record)
                    self._status = "准入等待返回后任务状态不一致；结果未知且已锁定。"
                return False
            except Exception:
                self._preview, self._public = None, {}
                self._confirmation_open = False
                facts = self._facts(record)
                if facts.get("verified") and facts.get("status") in {"cancelled", "failed", "completed"}:
                    self._status = str(facts.get("label", "任务已终止"))
                    return False
                if (facts.get("verified")
                        and facts.get("status") in {"awaiting_authorization", "pending"}
                        and facts.get("execution_attempted") is False):
                    try:
                        cancelled = self._cancel_exact(record)
                    except Exception:
                        cancelled = {"verified": False}
                    if cancelled.get("verified") and cancelled.get("status") == "cancelled":
                        self._status = "批准前复核失败；未消费，准确任务已取消并核验。"
                        return False
                self._unresolved = dict(record)
                self._status = str(facts.get("label", "未知：批准或消费阶段的准确任务需核查；不会重试"))
                return False

    def _execute_once(self, request: ApplicationLaunchRequest, record: Mapping[str, object]) -> None:
        substitute = _FixedTestSubstitute(str(record["scenario"]))
        self._last_substitute_calls = 0
        try:
            outcome = self._tasks.execute_launch_request(request, substitute)
        except SchedulingWait:
            raise
        except Exception:
            self._last_substitute_calls = substitute.calls
            try:
                task = self._store.get_task(str(record["task_id"]))
            except Exception:
                task = None
            try:
                if task is not None and str(task["status"]) == "running":
                    self._tasks.mark_launch_unknown(str(record["task_id"]), "fixed_test_substitute_unknown")
                elif task is not None and str(task["status"]) in {"pending", "awaiting_authorization"}:
                    self._tasks.cancel_task(str(record["task_id"]))
            except Exception:
                pass
            if substitute.calls:
                self._write_result_audit_once(record, "unknown", "unknown")
            try:
                facts = self._facts(record)
            except Exception:
                facts = {"verified": False, "label": "准确任务只读核验失败"}
            if (facts.get("verified") and facts.get("status") == "failed"
                    and facts.get("authorization_decision") == "denied"
                    and facts.get("execution_attempted") is True
                    and facts.get("result_category") == "gate_denied"
                    and substitute.calls == 0):
                self._unresolved = None
                self._pending_admission = None
                self._status = str(facts["label"])
                return
            if (facts.get("verified") and facts.get("status") == "cancelled"
                    and facts.get("execution_attempted") is False and substitute.calls == 0):
                self._unresolved = None
                self._status = str(facts["label"])
                return
            self._unresolved = dict(record)
            if facts.get("verified") and facts.get("result_category") == "unknown":
                self._status = str(facts["label"])
            elif facts.get("verified") and facts.get("status") == "running":
                self._status = "一次性授权已消费，准确任务仍处于运行中；结果未知并已锁定，不会重试。"
            else:
                self._status = "执行区间结果未知；只读核查未能证明完整事实，不会重试。"
            return
        self._last_substitute_calls = substitute.calls
        if substitute.calls != 1:
            self._unresolved = dict(record)
            self._status = "V1 执行门已消费，但测试替身调用次数不为一次；结果未知并已锁定。"
            return
        if str(record["scenario"]) == "success" and outcome.request_accepted and outcome.process_confirmed_running:
            category, succeeded, audit_decision = "simulated_success", True, "simulated_success"
        elif str(record["scenario"]) == "not_submitted" and not outcome.request_accepted:
            category, succeeded, audit_decision = "simulated_not_submitted", False, "simulated_not_submitted"
        elif str(record["scenario"]) == "failure" and outcome.request_accepted and not outcome.process_confirmed_running:
            category, succeeded, audit_decision = "simulated_failure", False, "simulated_failure"
        elif str(record["scenario"]) == "unconfirmed" and outcome.request_accepted and not outcome.process_confirmed_running:
            category, succeeded, audit_decision = "simulated_unconfirmed", False, "simulated_unconfirmed"
        else:
            category, succeeded, audit_decision = "simulated_failure", False, "simulated_failure"
        try:
            self._tasks.finish_local_operation(
                str(record["task_id"]), succeeded, category,
                "固定测试替身返回；未调用系统启动器或外部进程。")
        except Exception:
            try:
                facts = self._facts(record)
            except Exception:
                facts = {"verified": False, "status": "unknown", "label": "准确任务只读核验失败"}
            self._unresolved = dict(record)
            if facts.get("verified") and facts.get("status") == "running":
                self._status = "V1 任务仍在运行；结果写入异常，准确任务已锁定并保留只读恢复入口。"
            elif facts.get("verified") and facts.get("status") in {"completed", "failed"}:
                self._status = "V1 已有终态，但本次结果审计未完成核验；准确任务仍锁定，不会重试。"
            else:
                self._status = "模拟结果写入通知异常；准确任务已锁定并保留只读恢复入口。"
            return
        if not self._write_result_audit_once(record, audit_decision, category):
            self._unresolved = dict(record)
            self._status = "V1任务结果已保存，但结果审计无法完成因果核验；不会重试或宣称完成。"
            return
        facts = self._facts(record)
        if not facts.get("verified"):
            self._unresolved = dict(record)
            self._status = str(facts.get("label", "未知：执行门、模拟结果或审计不一致"))
            return
        self._status = str(facts["label"])

    def _write_result_audit_once(self, record: Mapping[str, object], decision: str, category: str) -> bool:
        before = int(self._store.connection.execute(
            "SELECT COALESCE(MAX(id), 0) FROM permission_audit").fetchone()[0])
        write_error = None
        try:
            self._store.record_permission_decision(
                task_id=str(record["task_id"]), skill_id=_SKILL, permission=_PERMISSION,
                target_id=int(record["target_id"]), action="simulation_result", decision=decision,
                reason="固定测试替身的隔离模拟结果；不表示真实程序运行。",
                details={"execution_mode": "fixed_test_substitute", "scenario": str(record["scenario"]),
                         "category": category})
        except Exception as exc:
            write_error = exc
        after = int(self._store.connection.execute(
            "SELECT COALESCE(MAX(id), 0) FROM permission_audit").fetchone()[0])
        rows = self._store.connection.execute(
            """SELECT task_id, skill_id, permission, target_id, action, decision, details_json
                 FROM permission_audit WHERE id > ? AND id <= ? ORDER BY id LIMIT 2""",
            (before, after)).fetchall()
        if len(rows) != 1:
            return False
        row = rows[0]
        details = self._safe_json(str(row["details_json"]))
        expected = {"category": category, "execution_mode": "fixed_test_substitute",
                    "scenario": str(record["scenario"])}
        return bool(write_error is None and row["task_id"] == str(record["task_id"])
                    and row["skill_id"] == _SKILL and row["permission"] == _PERMISSION
                    and int(row["target_id"] or 0) == int(record["target_id"])
                    and row["action"] == "simulation_result" and row["decision"] == decision
                    and details == expected)

    @staticmethod
    def _safe_json(value: str) -> dict[str, object] | None:
        if len(value) > 8192:
            return None
        try:
            parsed = json.loads(value)
        except (TypeError, ValueError, json.JSONDecodeError):
            return None
        return parsed if isinstance(parsed, dict) else None

    def cancel_unattempted(self) -> bool:
        with self._lock:
            record = self._pending_admission or self._unresolved
            if record is None or self._closed:
                self._status = "没有待取消的未尝试任务。"
                return False
            try:
                facts = self._facts(record)
                if (not facts.get("verified") or facts.get("execution_attempted") is not False
                        or facts.get("status") not in {"awaiting_authorization", "pending"}):
                    self._status = str(facts.get("label", "状态未知；拒绝取消"))
                    return False
                facts = self._cancel_exact(record)
            except Exception:
                facts = {"verified": False, "label": "未知：取消核验失败；未自动重试"}
            if facts.get("verified") and facts.get("status") == "cancelled":
                self._pending_admission = None
                self._unresolved = None
                self._status = str(facts["label"])
                return True
            self._unresolved = dict(record)
            self._status = str(facts.get("label", "未知：准确任务仍待核查"))
            return False

    def recover_read_only(self) -> bool:
        with self._lock:
            record = self._unresolved or self._pending_admission
            if record is None:
                self._status = "没有待恢复核验的准确任务。"
                return False
            facts = self._facts(record)
            if facts.get("verified") and facts.get("status") in {"cancelled", "completed", "failed"}:
                if facts.get("result_category") == "unknown":
                    self._unresolved = dict(record)
                    self._status = str(facts["label"])
                    self._refresh_history(record)
                    return True
                self._unresolved = None
                self._pending_admission = None
                self._status = str(facts["label"])
                self._refresh_history(record)
                return True
            self._status = str(facts.get("label", "未知：保持锁定；不会重新批准或执行"))
            return False

    def set_page_active(self, active: bool) -> None:
        with self._lock:
            if self._closed:
                return
            active = bool(active)
            if active == self._active:
                if active:
                    self.refresh_history()
                return
            self._active = active
            if active:
                self.refresh_history()
                return
            record = self._preview
            self._preview, self._public = None, {}
            self._confirmation_open = False
            if record is not None:
                self._unresolved = dict(record)
                try:
                    facts = self._cancel_exact(record)
                    if (facts.get("verified") and facts.get("status") == "cancelled"
                            and facts.get("execution_attempted") is False):
                        self._unresolved = None
                        self._status = "已离开页面；未尝试任务已取消并核验。"
                    else:
                        self._unresolved = dict(record)
                        self._status = "已离开页面；准确任务状态未知，执行入口已锁定。"
                except Exception:
                    self._status = "已离开页面；准确任务待核查，不会重试。"

    def prepare_close(self) -> bool:
        with self._lock:
            if self._closed or self._abandon_temporary_on_close:
                self._close_decision_required = False
                return True
            record = self._preview or self._pending_admission or self._unresolved
            self._preview, self._public = None, {}
            self._confirmation_open = False
            if record is None:
                self._close_decision_required = False
                return True
            facts = self._facts(record)
            if (facts.get("verified") and facts.get("execution_attempted") is False
                    and facts.get("status") in {"awaiting_authorization", "pending"}):
                try:
                    facts = self._cancel_exact(record)
                except Exception:
                    facts = {"verified": False, "label": "未知：关闭前取消不可核验"}
            if (facts.get("verified") and facts.get("status") in {"cancelled", "completed", "failed"}
                    and facts.get("result_category") != "unknown"):
                self._unresolved = None
                self._pending_admission = None
                self._close_decision_required = False
                self._status = str(facts["label"])
                return True
            self._unresolved = dict(record)
            self._close_decision_required = True
            self._status = str(facts.get("label", "未知：关闭前仍有任务待核查"))
            return False

    def confirm_abandon_temporary_record(self) -> bool:
        with self._lock:
            if not self._close_decision_required or self._closed:
                return False
            self._abandon_temporary_on_close = True
            self._close_decision_required = False
            self._status = "已确认放弃本次临时执行记录；关闭后隔离数据库将清理。"
            return True

    def close(self) -> None:
        with self._lock:
            if self._closed or not self.prepare_close():
                return
            self._active = False
            self._history.clear()
            self._closed = True
            self._status = "固定模拟实验适配器已关闭。"
