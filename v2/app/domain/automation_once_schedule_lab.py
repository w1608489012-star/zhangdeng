"""V2 UI adapter for one explicitly authorized local one-time schedule."""

from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
import sqlite3
import threading
import time
from typing import Any

from domain.automation_once_schedule import OnceScheduleAutomationService, local_timezone_signature
from domain.automation_rule_lab import AutomationRuleLabAdapter


class AutomationOnceScheduleLabAdapter(AutomationRuleLabAdapter):
    """Keep the V1 schedule and execution services as the sole business engine."""

    fixed_definition = {
        "trigger": {"type": "schedule", "schedule_kind": "once",
                    "local_datetime": "2099-01-01T00:00", "timezone": "local"},
        "action": {"type": "record_event", "title": "本地活动记录", "note": "隔离一次性日程记录。"},
        "concurrency": {"policy": "skip", "cooldown_seconds": 0},
    }

    _STATE_LABELS = {
        "waiting_authorization": "等待授权",
        "waiting_time": "等待到点",
        "scheduled_run_queued": "已到期，等待资源准入",
        "waiting_resource": "等待资源准入",
        "claimed": "正在领取",
        "running": "正在执行",
        "completed": "已完成",
        "missed": "已错过",
        "skipped": "已跳过",
        "failed": "已失败",
        "cancelled": "已取消",
        "unknown": "UNKNOWN，需要核查",
        "timezone_changed": "本机时区变化，旧授权已阻断",
        "blocked_queue": "队列范围不安全，自动处理已阻断",
        "blocked_scope": "日程范围不安全，自动处理已阻断",
    }

    def __init__(self, tasks, store, *, database_path, autostart: bool = False, clock=None) -> None:
        if tasks is None or store is None or tasks.store is not store:
            raise ValueError("一次性日程必须绑定同一个隔离 V1 store 与 TaskService")
        self.once_schedule_enabled = True
        self._database_path = Path(database_path).resolve(strict=True)
        if self._database_path != Path(store.database_path).resolve(strict=True):
            raise ValueError("一次性日程数据库身份与隔离 LocalStore 不一致")
        self._activation_epoch = time.time()
        self._clock = clock or time.time
        self._authorized_snapshot: dict[str, Any] | None = None
        self._authorized_timezone_signature: tuple[Any, ...] | None = None
        self._timezone_reauthorization_required = False
        self._timezone_invalidated = False
        self._listener_requested = False
        self._close_requested = False
        self._worker_lock = threading.Lock()
        self._worker_active = False
        self._worker_thread: threading.Thread | None = None
        self._worker_result: dict[str, Any] | None = None
        self._worker_recovery_resources: tuple[Any, Any] | None = None
        self._schedule_unresolved: dict[str, Any] | None = None
        self._schedule_run_id = ""
        self._last_schedule_status_code = "waiting_authorization"
        self._last_schedule_status = "一次性日程实验已隔离；未授权规则不会被调度。"
        self._next_schedule_poll_seconds = 60
        self._draft_schedule_local_datetime = self._future_default()
        super().__init__(tasks, store, manual_run_enabled=True, once_schedule_enabled=True)
        # This adapter's editor is specifically for a one-time schedule; do not
        # expose a manual-trigger draft that hides the only supported time field.
        self._draft_trigger_type = "schedule"
        self._draft_schedule_kind = "once"
        self.service = OnceScheduleAutomationService(store, tasks)
        self._schedule_service: OnceScheduleAutomationService = self.service
        # A previously authorized local schedule has no durable V2 proof of the
        # exact OS timezone that the user confirmed. Require disable/re-enable.
        try:
            old = [row for row in self.service.list_rules()
                   if row["definition"].get("trigger", {}).get("type") == "schedule"
                   and (row["enabled"] or row["authorized_version"] is not None)]
            self._timezone_reauthorization_required = bool(old)
            if old:
                self._last_schedule_status_code = "waiting_authorization"
                self._last_schedule_status = "已有定时授权需要在本次会话重新核验；请停用后重新启用。"
        except Exception:
            self._last_schedule_status_code = "unknown"
            self._schedule_unresolved = {"operation": "startup_read", "before_ids": set()}
            self._last_schedule_status = "启动时无法核验既有日程；自动处理保持阻断。"
        if autostart:
            raise RuntimeError("定时监听只能在显式实验模式并完成用户授权后启动")

    @staticmethod
    def _future_default() -> str:
        from datetime import datetime, timedelta
        return (datetime.now() + timedelta(minutes=5)).replace(second=0, microsecond=0).strftime("%Y-%m-%dT%H:%M")

    @property
    def manual_execution_available(self) -> bool:
        return False

    @property
    def schedule_mode_enabled(self) -> bool:
        return bool(getattr(self, "_schedule_mode_enabled", True))

    @schedule_mode_enabled.setter
    def schedule_mode_enabled(self, value: bool) -> None:
        # Preserve AutomationRuleLabAdapter's initialization contract while
        # keeping the explicit one-shot adapter's mode visible to its base.
        self._schedule_mode_enabled = bool(value)

    @property
    def schedule_listener_active(self) -> bool:
        return bool(
            self._listener_requested and not self._closed and not self._close_requested
            and not self.unresolved and not self._timezone_invalidated
            and not self._timezone_reauthorization_required
        )

    @property
    def schedule_worker_active(self) -> bool:
        with self._worker_lock:
            return self._worker_active or self._worker_result is not None

    @property
    def schedule_status_code(self) -> str:
        return self._last_schedule_status_code

    @property
    def schedule_status(self) -> str:
        return self._last_schedule_status

    @property
    def schedule_status_label(self) -> str:
        return self._STATE_LABELS.get(self._last_schedule_status_code, self._last_schedule_status_code)

    @property
    def next_schedule_poll_seconds(self) -> int:
        return max(1, min(60, int(self._next_schedule_poll_seconds)))

    @property
    def schedule_local_datetime(self) -> str:
        if self._schedule_run_id:
            try:
                row = self.service.run(self._schedule_run_id)
                if row:
                    rule = self.service.get_rule(str(row["rule_id"]))
                    if rule:
                        return str(rule["definition"]["trigger"].get("local_datetime", ""))
            except Exception:
                return ""
        try:
            return str(self._draft_definition()["trigger"]["local_datetime"])
        except Exception:
            return ""

    @property
    def schedule_timezone(self) -> str:
        return ", ".join(str(item) for item in time.tzname)

    @property
    def schedule_occurrence_warning(self) -> str:
        if not self.once_schedule_enabled:
            return ""
        try:
            trigger = self._draft_definition()["trigger"]
            _key, due_epoch = self.service._once_occurrence(trigger)
            if due_epoch is None:
                return "V1 将按本机时间合同记录为错过；不会改到其他时间执行。"
            return ""
        except Exception:
            return "无法核验本机时间换算；定时授权保持阻断。"

    @property
    def schedule_next_local_time(self) -> str:
        rule_id = self._schedule_rule_id()
        if not rule_id:
            return ""
        try:
            due = self.service.next_local_occurrence(rule_id)
            if due is None:
                rule = self.service.get_rule(rule_id)
                value = rule["definition"]["trigger"]["local_datetime"] if rule else ""
                return f"{value}（本机时间；V1 检查后可能标记为错过）" if value else ""
            return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(due))
        except Exception:
            return "无法读取下次执行时间"

    @property
    def unresolved(self) -> bool:
        return super().unresolved or self._schedule_unresolved is not None

    @property
    def has_active_run(self) -> bool:
        return self.schedule_worker_active or super().has_active_run

    @property
    def draft_schedule_local_datetime(self) -> str:
        return self._draft_schedule_local_datetime

    @property
    def current_run_id(self) -> str:
        return self._schedule_run_id or super().current_run_id

    def set_draft_schedule_local_datetime(self, value: str) -> None:
        if self._closed or self.unresolved:
            return
        self._draft_schedule_local_datetime = value if isinstance(value, str) else ""
        self._update_dirty()

    def _load_draft_definition(self, definition: dict[str, Any]) -> None:
        super()._load_draft_definition(definition)
        trigger = definition.get("trigger", {}) if isinstance(definition, dict) else {}
        self._draft_schedule_local_datetime = str(trigger.get("local_datetime", self._future_default()))

    def _draft_definition(self) -> dict[str, Any]:
        definition = super()._draft_definition()
        definition["trigger"] = {
            "type": "schedule", "schedule_kind": "once",
            "local_datetime": self._draft_schedule_local_datetime, "timezone": "local",
        }
        return definition

    def _authorization_verified(self, pending: dict[str, Any], *, enabled: bool) -> None:
        if pending["operation"] in {"global_disable", "rule_disable"}:
            self._listener_requested = False
            if pending["operation"] == "rule_disable":
                self._authorized_snapshot = None
                self._authorized_timezone_signature = None
                self._timezone_invalidated = False
                self._timezone_reauthorization_required = False
            return
        if not enabled:
            return
        if pending["operation"] == "rule_enable":
            self._timezone_reauthorization_required = False
            self._timezone_invalidated = False
            self._authorized_snapshot = {
                "rule_id": str(pending["rule_id"]),
                "version": int(pending["expected_version"]),
                "definition": deepcopy(pending["definition"]),
            }
            self._authorized_timezone_signature = local_timezone_signature()
            self._activation_epoch = self._clock()
        elif pending["operation"] == "global_enable" and not self._timezone_reauthorization_required:
            self._authorized_snapshot = self._authorized_rule_snapshot()
            self._authorized_timezone_signature = local_timezone_signature()
            self._activation_epoch = self._clock()
        self._listener_requested = self._authorized_rule_is_current()
        if self._listener_requested:
            # Kick the Qt timer once promptly; the V1 worker then computes the
            # authoritative bounded wait for the next occurrence.
            self._next_schedule_poll_seconds = 1
        self._last_schedule_status_code = "waiting_time" if self._listener_requested else "waiting_authorization"
        self._last_schedule_status = (
            "一次性规则已单独授权；只在本程序运行期间等待本机计划时间。"
            if self._listener_requested else "总开关已确认；一次性规则仍需单独授权。"
        )

    def _after_verified_write(self, intent: dict[str, Any], result_id: str, result_version: int) -> None:
        super()._after_verified_write(intent, result_id, result_version)
        if intent["operation"] in {"create", "update", "delete"}:
            self._authorized_snapshot = None
            self._listener_requested = False
            self._authorized_timezone_signature = None
            self._last_schedule_status_code = "waiting_authorization"
            self._last_schedule_status = "规则配置已回读；保存不等于授权，日程仍保持停用。"

    def prepare_manual_run(self) -> str:
        self._last_schedule_status_code = "waiting_authorization"
        self._last_schedule_status = "一次性定时模式不开放手动触发。"
        return ""

    def list_items(self) -> list[dict[str, Any]]:
        items = super().list_items()
        for item in items:
            if item["enabled"]:
                item["statusLabel"] = "已授权 · 到点自动执行本地动作"
                if item["ruleId"] == self._schedule_rule_id() and self._schedule_run_id:
                    item["statusLabel"] += " · " + self.schedule_status_label
            else:
                item["statusLabel"] = "已停用 · 等待明确授权"
        return items

    def _schedule_rule_id(self) -> str:
        if self._closed:
            return ""
        rows = self.store.connection.execute(
            "SELECT rule_id FROM automation_rules WHERE trigger_type='schedule' "
            "AND deleted_at_utc IS NULL ORDER BY rule_id LIMIT 2"
        ).fetchall()
        return str(rows[0]["rule_id"]) if len(rows) == 1 else ""

    def _authorized_rule_snapshot(self) -> dict[str, Any] | None:
        rule_id = self._schedule_rule_id()
        if not rule_id or not self.service.global_enabled():
            return None
        row = self.service.get_rule(rule_id)
        if (row is None or not bool(row["enabled"])
                or row["authorized_version"] != int(row["version"])
                or not self._schedule_service._valid_definition(row["definition"])):
            return None
        return {"rule_id": str(rule_id), "version": int(row["version"]),
                "definition": deepcopy(row["definition"])}

    def _authorized_rule_is_current(self) -> bool:
        try:
            return self._authorized_rule_snapshot() is not None
        except sqlite3.Error:
            return False

    def process_due_once_for_test(self, *, now_epoch: float, activation_epoch: float,
                                  current_timezone_signature=None) -> dict[str, Any]:
        """Deterministic program test hook; production calls the worker path."""
        if self.unresolved:
            return self._set_schedule_status(
                "unknown", "存在未核验的一次性日程结果；拒绝再次调用 V1 到期处理，仅允许只读核验。",
                run_id=self._schedule_run_id,
            )
        snapshot = self._authorized_rule_snapshot()
        if snapshot is None:
            return self._set_schedule_status("waiting_authorization", "授权未同时满足总开关、规则版本与权限核验。")
        current_tz = current_timezone_signature or local_timezone_signature()
        if (self._authorized_timezone_signature is None
                or self._authorized_timezone_signature != current_tz):
            return self._block_changed_timezone()
        before = self._capture_schedule_anchor(snapshot)
        result = self._schedule_service.process_once(
            **snapshot, now_epoch=float(now_epoch), activation_epoch=float(activation_epoch),
            timezone_signature=self._authorized_timezone_signature,
            current_timezone_signature=current_tz,
        )
        return self._apply_schedule_result(result, before=before)

    def _capture_schedule_anchor(self, snapshot: dict[str, Any]) -> dict[str, Any]:
        """Capture bounded pre-write facts in one independent read-only snapshot."""
        path = self._database_path.resolve(strict=True)
        connection = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=0.5)
        connection.row_factory = sqlite3.Row
        try:
            connection.execute("BEGIN")
            rows = connection.execute(
                "SELECT run_id FROM automation_runs ORDER BY rowid LIMIT 5001"
            ).fetchall()
            if len(rows) > 5000:
                raise RuntimeError("日程运行事实超过有界核验上限")
            schedule = connection.execute(
                "SELECT last_occurrence_key FROM automation_schedule_state WHERE rule_id=?",
                (snapshot["rule_id"],),
            ).fetchone()
            if schedule is None:
                raise RuntimeError("V1 日程状态行缺失")
            return {
                "rule_id": snapshot["rule_id"], "version": snapshot["version"],
                "definition": deepcopy(snapshot["definition"]),
                "before_ids": {str(row["run_id"]) for row in rows},
                "before_run_count": len(rows),
                "before_event_count": int(connection.execute(
                    "SELECT COUNT(*) FROM automation_run_events"
                ).fetchone()[0]),
                "before_activity_count": int(connection.execute(
                    "SELECT COUNT(*) FROM automation_activities"
                ).fetchone()[0]),
                "before_schedule_key": schedule[0],
            }
        finally:
            connection.rollback()
            connection.close()

    def _set_schedule_status(self, code: str, message: str, *, run_id: str = "") -> dict[str, Any]:
        self._last_schedule_status_code = code
        self._last_schedule_status = message
        if run_id:
            self._schedule_run_id = str(run_id)
            self._current_run_id = str(run_id)
        return {"status": code, "runId": run_id}

    def _apply_schedule_result(self, result: dict[str, Any], *, before: dict[str, Any]) -> dict[str, Any]:
        code = str(result.get("status", "unknown"))
        run_id = str(result.get("runId", ""))
        if code == "unknown":
            self._schedule_unresolved = {"anchor": before, "result": deepcopy(result)}
            self._listener_requested = False
            return self._set_schedule_status("unknown", "一次性日程结果无法核实；已阻止重复派发，仅允许只读核验。", run_id=run_id)
        if code == "timezone_changed":
            return self._block_changed_timezone()
        if code in {"completed", "missed", "skipped", "failed", "cancelled"}:
            self._listener_requested = False
            messages = {
                "completed": "V1 日程 occurrence、运行事件及本地活动均已从独立 SQLite 核验为完成。",
                "missed": "V1 按本机时间与20秒迟到宽限将该一次性日程记录为错过；未补执行。",
                "skipped": "V1 将该一次性日程记录为跳过；没有显示为完成。",
                "failed": "V1 将本地动作记录为失败；没有重试。",
                "cancelled": "V1 将该运行记录为已取消。",
            }
            return self._set_schedule_status(code, messages[code], run_id=run_id)
        if code == "waiting_resource":
            self._next_schedule_poll_seconds = 1
            return self._set_schedule_status(code, "已到期并由 V1 记录；资源准入尚未通过，不能显示为完成。", run_id=run_id)
        if code == "waiting_time":
            return self._set_schedule_status(code, "等待 V1 确认的本机计划时间；尚未创建运行。")
        if code in {"blocked_queue", "blocked_scope", "blocked_evidence_limit"}:
            self._listener_requested = False
            return self._set_schedule_status(code, "V1 全局队列或日程范围未通过核验；自动处理已停止。", run_id=run_id)
        return self._set_schedule_status(code, self._STATE_LABELS.get(code, "状态待核查。"), run_id=run_id)

    def _block_changed_timezone(self) -> dict[str, Any]:
        self._timezone_invalidated = True
        self._listener_requested = False
        self._last_schedule_status_code = "timezone_changed"
        self._last_schedule_status = "检测到本机时区变化；旧确认不再适用于新的本机时间。请停用并重新授权。"
        return {"status": "timezone_changed", "runId": ""}

    def schedule_tick(self) -> None:
        """Start one bounded worker; no V1 business operation runs on the Qt thread."""
        if not self.schedule_listener_active:
            return
        if self._worker_result is not None:
            return
        with self._worker_lock:
            if self._worker_active:
                return
            self._worker_active = True
        snapshot = deepcopy(self._authorized_snapshot)
        if snapshot is None:
            with self._worker_lock:
                self._worker_active = False
            self._listener_requested = False
            self._set_schedule_status("waiting_authorization", "授权或日程版本已变化；自动处理已停止。")
            return
        args = (snapshot, self._authorized_timezone_signature, self._activation_epoch)
        thread = threading.Thread(target=self._schedule_worker_entry, args=args,
                                  name="ZhangdengV2OnceSchedule", daemon=False)
        self._worker_thread = thread
        thread.start()

    def _schedule_worker_entry(self, snapshot, timezone_signature, activation_epoch) -> None:
        from super_brain.storage import LocalStore
        from super_brain.tasking import TaskService

        store = None
        service = None
        anchor = None
        keep_resources = False
        result: dict[str, Any] = {"status": "unknown", "runId": ""}
        try:
            store = LocalStore(self._database_path)
            tasks = TaskService(store, sample_interval_seconds=10)
            service = OnceScheduleAutomationService(store, tasks)
            anchor = self._capture_schedule_anchor(snapshot)
            current_tz = local_timezone_signature()
            if timezone_signature is None or timezone_signature != current_tz:
                result = {"status": "timezone_changed", "runId": ""}
            else:
                row = service.get_rule(snapshot["rule_id"])
                if (row is None or int(row["version"]) != snapshot["version"]
                        or row["definition"] != snapshot["definition"]
                        or not bool(row["enabled"])
                        or row["authorized_version"] != snapshot["version"]
                        or not service.global_enabled()):
                    result = {"status": "authorization_changed", "runId": ""}
                else:
                    now = self._clock()
                    wait_seconds = service.scheduler_wait_seconds(now)
                    due_epoch = service._once_occurrence(snapshot["definition"]["trigger"])[1]
                    if ((due_epoch is not None and due_epoch > now)
                            or (due_epoch is None and wait_seconds is not None and wait_seconds > 0)):
                        result = {"status": "waiting_time", "runId": "",
                                  "waitSeconds": max(1, min(60, int(wait_seconds or 1)))}
                    elif store.connection.execute(
                        "SELECT 1 FROM coordination_jobs WHERE state='queued' LIMIT 1"
                    ).fetchone() is not None:
                        result = {"status": "waiting_resource", "runId": ""}
                    else:
                        result = service.process_once(
                            **snapshot, now_epoch=now, activation_epoch=activation_epoch,
                            timezone_signature=timezone_signature,
                            current_timezone_signature=current_tz,
                        )
                        result["waitSeconds"] = (
                            1 if result.get("status") == "waiting_resource"
                            else max(1, min(60, int(service.scheduler_wait_seconds(self._clock()) or 60)))
                        )
            if service is not None and service._owned_run_ids:
                keep_resources = True
            elif service is not None:
                service.release_worker_after_shutdown()
        except Exception as exc:
            result = {"status": "unknown", "runId": "",
                      "diagnostic": type(exc).__name__}
            if service is not None and service._owned_run_ids:
                keep_resources = True
        finally:
            if store is not None and not keep_resources:
                try:
                    store.close()
                except Exception:
                    result["status"] = "unknown"
                    result["resourceCloseFailed"] = True
            with self._worker_lock:
                self._worker_active = False
                self._worker_result = {
                    **result,
                    "anchor": anchor,
                    "rule_id": snapshot["rule_id"],
                    "version": snapshot["version"],
                    "definition": deepcopy(snapshot["definition"]),
                }
                if keep_resources and store is not None and service is not None:
                    self._worker_recovery_resources = (service, store)

    def take_schedule_worker_result(self) -> dict[str, Any] | None:
        with self._worker_lock:
            if self._worker_active or self._worker_result is None:
                return None
            result = self._worker_result
            self._worker_result = None
        thread = self._worker_thread
        if thread is not None:
            thread.join(timeout=0)
        self._worker_thread = None
        if result.get("status") == "timezone_changed":
            return self._block_changed_timezone()
        if result.get("status") == "authorization_changed":
            self._listener_requested = False
            return self._set_schedule_status("waiting_authorization", "规则、版本或授权在到点前变化；未派发。")
        anchor = result.pop("anchor")
        code = str(result.get("status", "unknown"))
        self._next_schedule_poll_seconds = max(1, min(60, int(result.get("waitSeconds", 60))))
        if result.pop("resourceCloseFailed", False):
            code = "unknown"
        if code == "unknown":
            self._schedule_unresolved = {"anchor": anchor, "result": deepcopy(result)}
            self._listener_requested = False
            return self._set_schedule_status("unknown", "运行线程结果或资源关闭无法核验；隔离资源保持保留。",
                                             run_id=str(result.get("runId", "")))
        if code in {"completed", "missed", "skipped", "failed", "cancelled"}:
            self._listener_requested = False
        return self._apply_schedule_result(result, before=anchor)

    def read_current_schedule_facts(self) -> dict[str, Any]:
        run_id = self._schedule_run_id
        if not run_id:
            return {}
        row = self.service.run(run_id)
        if row is None:
            return {}
        rule = self.service.get_rule(str(row["rule_id"]))
        if rule is None:
            return {}
        expected = {"rule_id": str(row["rule_id"]), "version": int(row["rule_version"]),
                    "definition": deepcopy(rule["definition"])}
        return self._schedule_service.read_run_facts(run_id, expected=expected)

    def review_schedule_unknown_readonly(self) -> bool:
        unresolved = self._schedule_unresolved
        if unresolved is None or self._closed or self.schedule_worker_active:
            return False
        anchor = unresolved.get("anchor")
        if not isinstance(anchor, dict):
            self._last_schedule_status = "缺少原操作事实锚点；UNKNOWN 保持锁定。"
            return False
        try:
            # Independent read-only connection; no retry, recovery write, or V1 scheduler call.
            path = self._database_path.resolve(strict=True)
            connection = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=0.5)
            connection.row_factory = sqlite3.Row
            try:
                connection.execute("BEGIN")
                rows = connection.execute(
                    "SELECT * FROM automation_runs ORDER BY rowid LIMIT 5001"
                ).fetchall()
                if len(rows) > 5000:
                    raise RuntimeError("只读候选超出有界核验上限")
                new_rows = [row for row in rows if str(row["run_id"]) not in anchor["before_ids"]]
                rule = connection.execute(
                    "SELECT * FROM automation_rules WHERE rule_id=?", (anchor["rule_id"],),
                ).fetchone()
                if rule is None or int(rule["version"]) != int(anchor["version"]):
                    raise RuntimeError("原日程身份或版本已变化")
                definition = json.loads(str(rule["definition_json"]))
                expected_key = "schedule:once:" + anchor["definition"]["trigger"]["local_datetime"]
                if definition != anchor["definition"]:
                    raise RuntimeError("原日程定义已变化")
                if not new_rows:
                    current_key_row = connection.execute(
                        "SELECT last_occurrence_key FROM automation_schedule_state WHERE rule_id=?",
                        (anchor["rule_id"],),
                    ).fetchone()
                    run_count = int(connection.execute("SELECT COUNT(*) FROM automation_runs").fetchone()[0])
                    event_count = int(connection.execute("SELECT COUNT(*) FROM automation_run_events").fetchone()[0])
                    activity_count = int(connection.execute("SELECT COUNT(*) FROM automation_activities").fetchone()[0])
                    if (len(rows) != anchor["before_run_count"]
                            or event_count != anchor["before_event_count"]
                            or activity_count != anchor["before_activity_count"]
                            or run_count != anchor["before_run_count"]
                            or (current_key_row[0] if current_key_row else None) != anchor["before_schedule_key"]):
                        raise RuntimeError("数据库事实有变化，但没有唯一匹配的 occurrence")
                    self._schedule_unresolved = None
                    self._last_schedule_status_code = "waiting_time"
                    self._last_schedule_status = "只读核验确认原到期操作没有提交；没有重试。可以重新等待本机时间。"
                    self._listener_requested = self._authorized_rule_is_current()
                    return True
                candidates = [row for row in new_rows if (
                    str(row["rule_id"]) == anchor["rule_id"]
                    and int(row["rule_version"]) == anchor["version"]
                    and str(row["trigger_kind"]) == "schedule"
                    and str(row["dedupe_key"]) == expected_key
                    and str(row["action_type_v8"] or row["action_type"])
                    == anchor["definition"]["action"]["type"]
                )]
                if len(new_rows) != 1 or len(candidates) != 1:
                    raise RuntimeError("到期运行候选不唯一或身份不一致")
                run_id = str(candidates[0]["run_id"])
            finally:
                connection.rollback()
                connection.close()
            facts = self._schedule_service.read_run_facts(
                run_id, expected={"rule_id": anchor["rule_id"], "version": anchor["version"],
                                  "definition": anchor["definition"]},
            )
            state = str(facts["run"]["state"])
            if state in {"claimed", "running", "unknown"}:
                self._last_schedule_status_code = "unknown"
                self._last_schedule_status = "只读事实显示运行仍未终结；UNKNOWN 与资源保护继续保留。"
                self._schedule_run_id = run_id
                return False
            if state not in {"queued", "completed", "missed", "skipped", "failed", "cancelled"}:
                raise RuntimeError("运行状态不是可核验的 V1 状态")
            self._schedule_unresolved = None
            self._schedule_run_id = run_id
            self._current_run_id = run_id
            self._last_schedule_status_code = "waiting_resource" if state == "queued" else state
            self._last_schedule_status = (
                "只读核验找到唯一已到期运行；仍等待 V1 资源准入，没有重试创建。"
                if state == "queued" else self._STATE_LABELS.get(state, state)
            )
            self._listener_requested = bool(state == "queued" and self._authorized_rule_is_current())
            resources = self._worker_recovery_resources
            if resources is not None and state in {"completed", "missed", "skipped", "failed", "cancelled"}:
                worker_service, worker_store = resources
                worker_service.release_worker_after_shutdown()
                worker_store.close()
                self._worker_recovery_resources = None
            return True
        except Exception:
            self._last_schedule_status_code = "unknown"
            self._last_schedule_status = "独立只读核验仍不能唯一证明到期结果；写入及关闭保护继续保留。"
            self._listener_requested = False
            return False

    def resume_schedule_listener(self) -> bool:
        if (self._closed or self.unresolved or self._timezone_invalidated
                or self._timezone_reauthorization_required or not self._authorized_rule_is_current()
                or self._authorized_timezone_signature != local_timezone_signature()):
            return False
        self._close_requested = False
        self._listener_requested = True
        self._last_schedule_status_code = "waiting_time"
        self._last_schedule_status = "一次性日程监听已恢复；仍由 V1 核对到期、去重、准入和执行状态。"
        return True

    def prepare_close(self) -> bool:
        if self.schedule_worker_active:
            self._last_schedule_status = "V1 日程线程仍在运行；关闭被阻止，隔离数据库保持打开。"
            return False
        if self._worker_recovery_resources is not None or self._schedule_unresolved is not None:
            self._last_schedule_status = "日程结果或 WorkerFileLock 尚未核验；关闭被阻止。"
            return False
        if not super().prepare_close():
            return False
        self._listener_requested = False
        self._close_requested = True
        return True

    def close(self) -> bool:
        if self._closed:
            return True
        self._listener_requested = False
        if not self.prepare_close():
            return False
        thread = self._worker_thread
        if thread is not None:
            thread.join(timeout=0.1)
            if thread.is_alive():
                self._last_schedule_status = "V1 日程线程尚未退出；拒绝关闭隔离资源。"
                return False
        return super().close()

