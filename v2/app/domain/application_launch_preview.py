"""Isolated V1-backed application launch preview and immediate cancellation drill."""
from __future__ import annotations

import json
import os
import secrets
import threading
import time
import uuid
from typing import Mapping

from super_brain import tasking as tasking_module


_SKILL = "app.launch"
_PERMISSION = "application.launch"
_PREVIEW_TTL_SECONDS = 120.0
_READ_LIMIT = 33


class ApplicationLaunchPreviewAdapter:
    """Owns one isolated preview task; never queues or returns a launch request."""

    def __init__(self, tasks, catalog, *, execution_consumers: tuple[object, ...]) -> None:
        self._tasks = tasks
        self._store = tasks.store
        self._catalog = catalog
        self._consumers_isolated = len(execution_consumers) == 0
        self._lock = threading.RLock()
        self._closed = False
        self._active = False
        self._preview: dict[str, object] | None = None
        self._public: dict[str, object] = {}
        self._confirmation_open = False
        self._unresolved: dict[str, object] | None = None
        self._history: list[dict[str, str]] = []
        self._history_truncated = False
        self._status = "启动前预览仅在显式隔离应用实验中接入。"

    @property
    def enabled(self) -> bool:
        return not self._closed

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
        return self._unresolved is not None

    @property
    def drill_available(self) -> bool:
        return self._consumers_isolated and os.name == "nt" and not self._closed

    @property
    def mode_notice(self) -> str:
        if not self.drill_available:
            return "当前环境不能证明启动执行消费者已隔离；仅可查看与取消预览，授权演练已锁定。"
        return ("仅允许合成目标与临时数据库。V1 任务/审计由真实服务生成；肯定确认只做隔离授权演练，"
                "随后立即取消未执行任务。没有真实启动器、任务消费者或执行许可消费接口。")

    @property
    def history_notice(self) -> str:
        return "仅显示所选合成目标最近 20 条任务；详情按任务、事件与权限审计逐项核对。" if self._history_truncated else ""

    @staticmethod
    def _json_details(value: object) -> dict[str, object] | None:
        if not isinstance(value, str) or len(value) > 8192:
            return None
        try:
            parsed = json.loads(value)
        except (TypeError, ValueError, json.JSONDecodeError):
            return None
        return parsed if isinstance(parsed, dict) else None

    def _task_rows(self, task_id: str) -> tuple[Mapping[str, object] | None, list[Mapping[str, object]], list[Mapping[str, object]]]:
        task_row = self._store.get_task(task_id)
        if task_row is None:
            return None, [], []
        events = list(self._store.connection.execute(
            """SELECT id, previous_status, status, event_name, occurred_at_utc, details_json
                 FROM task_events WHERE task_id = ? ORDER BY id LIMIT ?""",
            (task_id, _READ_LIMIT),
        ).fetchall())
        audits = list(self._store.connection.execute(
            """SELECT id, task_id, skill_id, permission, target_id, action, decision,
                      occurred_at_utc, details_json
                 FROM permission_audit WHERE task_id = ? ORDER BY id LIMIT ?""",
            (task_id, _READ_LIMIT),
        ).fetchall())
        return task_row, events, audits

    def _facts_for_task(
        self, task_id: str, target_id: int, canonical_path: str, executable_path: str,
    ) -> dict[str, object]:
        task, events, audits = self._task_rows(task_id)
        if task is None:
            return {"verified": False, "reason": "任务记录不可读取"}
        try:
            event_names = [str(row["event_name"]) for row in events]
            event_statuses = [str(row["status"]) for row in events]
            all_context_matches = (
                str(task["task_id"]) == task_id
                and str(task["skill_id"]) == _SKILL
                and task["target_id"] is not None and int(task["target_id"]) == target_id
                and str(task["origin"]) == "user"
                and str(task["target_path"]) == executable_path
                and task["execution_attempted_at_utc"] is None
                and len(events) < _READ_LIMIT and len(audits) < _READ_LIMIT
            )
        except (KeyError, TypeError, ValueError):
            all_context_matches = False

        audit_rows: list[dict[str, object]] = []
        for row in audits:
            try:
                details = self._json_details(row["details_json"])
                good = (
                    str(row["task_id"]) == task_id
                    and str(row["skill_id"]) == _SKILL
                    and str(row["permission"]) == _PERMISSION
                    and row["target_id"] is not None and int(row["target_id"]) == target_id
                    and details is not None
                )
                if str(row["action"]) in {"preflight", "user_confirmation"}:
                    good = bool(good and details.get("canonical_path") == canonical_path)
                audit_rows.append({
                    "action": str(row["action"]), "decision": str(row["decision"]),
                    "occurred_at": str(row["occurred_at_utc"]), "valid": bool(good),
                })
            except (KeyError, TypeError, ValueError):
                audit_rows.append({"action": "", "decision": "", "occurred_at": "", "valid": False})

        preview_events = [row for row in events if str(row["event_name"]) == "preview_created"]
        created_events = [row for row in events if str(row["event_name"]) == "task_created"]
        approved_events = [row for row in events if str(row["event_name"]) == "execution_approved_waiting"]
        cancelled_events = [row for row in events if str(row["event_name"]) == "task_cancelled"]
        preflight_audits = [row for row in audit_rows if row["action"] == "preflight"]
        approval_audits = [row for row in audit_rows if row["action"] == "user_confirmation"]
        cancel_audits = [row for row in audit_rows if row["action"] == "user_cancel"]
        statuses = set(event_statuses)
        preflight_valid = bool(
            len(preflight_audits) == 1
            and preflight_audits[0]["decision"] in {"awaiting_user_confirmation", "denied"}
        )
        verified = bool(
            all_context_matches and len(preview_events) == 1 and len(created_events) == 1
            and all(row["valid"] for row in audit_rows)
            and preflight_valid
        )
        if not verified:
            label = "未知：任务、事件、审计或目标身份不一致"
        elif str(task["status"]) == "awaiting_authorization":
            label = ("等待授权；尚未确认" if str(task["authorization_decision"]) == "pending"
                     and preflight_audits[0]["decision"] == "awaiting_user_confirmation"
                     and len(approval_audits) == 0 and len(cancel_audits) == 0
                     else "未知：等待状态与授权事实矛盾")
        elif str(task["status"]) == "cancelled" and task["authorization_decision"] == "denied":
            if (len(cancelled_events) != 1 or len(cancel_audits) != 1
                    or cancel_audits[0]["decision"] != "denied"):
                label = "未知：取消任务与权限审计不一致"
                verified = False
            elif (len(approval_audits) == 1 and approval_audits[0]["decision"] == "approved"
                  and len(approved_events) == 1 and statuses >= {"pending", "awaiting_authorization", "cancelled"}):
                label = "授权演练已记录；未尝试执行，任务已取消"
            elif not approval_audits and not approved_events:
                label = "已取消；未授权且未尝试执行"
            else:
                label = "未知：批准记录与任务状态矛盾"
                verified = False
        elif str(task["status"]) == "failed":
            label = ("预检受限；V1 已记录失败事实"
                     if preflight_audits[0]["decision"] == "denied" and not approval_audits
                     else "未知：失败任务缺少一致的拒绝审计")
            verified = bool(verified and label.startswith("预检受限"))
        else:
            label = "未知：任务尚未安全终止"
            verified = False
        return {
            "verified": bool(verified), "label": label,
            "status": str(task["status"]), "authorization_decision": str(task["authorization_decision"]),
            "execution_attempted": task["execution_attempted_at_utc"] is not None,
            "created_at": str(task["created_at_utc"]),
            "events": event_names,
            "audits": audit_rows,
        }

    @staticmethod
    def _resource_public(state: str, reason: str, warn: bool) -> tuple[str, str]:
        if state == "unknown":
            return "设备资源状态未知（本实验库没有可用新鲜样本）", "设备状态未知；此次任务不会触发真实采样。"
        if state == "severe":
            return "实验库记录了严重资源候选状态", "实验库已有严重状态记录；请确认后再进行不启动演练。"
        if state == "normal":
            return "实验库有可用资源状态记录", "实验库资源状态可读；不代表本次采集了真实硬件数据。"
        if state == "warning":
            return "实验库记录了资源警告状态", "资源状态需复核；这里只读取已有隔离记录。"
        # Provider reasons may contain machine-specific paths or raw diagnostics.
        # The UI receives only this fixed safe description, never the raw reason.
        return ("资源状态需留意" if warn else "资源状态待核对"), "资源状态来源无法归入已知类别；不会触发真实采样。"

    def _make_public(self, preview: Mapping[str, object], *, state_label: str) -> dict[str, object]:
        state, warning = self._resource_public(
            str(preview["device_state"]), str(preview["resource_reason"]), bool(preview["warn_user"]),
        )
        return {
            "token": str(preview["token"]),
            "title": "启动前检查与授权演练",
            "target_name": str(preview["display_name"]),
            "target_location": str(preview["location_label"]),
            "identity_text": "V1 文件身份已在合成目录内复核",
            "permission_text": "目标授权与全局 app.launch 技能均已通过 V1 复核",
            "resource_text": state,
            "resource_warning": warning,
            "warning_required": bool(preview["warn_user"]),
            "task_state_text": state_label,
            "execution_text": "真实启动、任务消费与授权许可消费均锁定",
            "confirm_label": "确认授权演练（不启动）",
            "cancel_label": "取消并核验未执行任务",
            "reconfirm_required": bool(preview.get("reconfirm_required")),
        }

    def _read_history_for(self, binding: Mapping[str, object]) -> None:
        target_id = int(binding["target_id"])
        canonical = str(binding["canonical_path"])
        executable = str(binding["executable_path"])
        rows = self._store.connection.execute(
            """SELECT task_id FROM tasks
                 WHERE skill_id = ? AND target_id = ? AND origin = 'user'
                   AND EXISTS (SELECT 1 FROM task_events e WHERE e.task_id = tasks.task_id
                               AND e.event_name = 'preview_created')
                 ORDER BY created_at_utc DESC, task_id DESC LIMIT 21""",
            (_SKILL, target_id),
        ).fetchall()
        self._history_truncated = len(rows) > 20
        entries: list[dict[str, str]] = []
        for row in rows[:20]:
            task_id = str(row["task_id"])
            facts = self._facts_for_task(task_id, target_id, canonical, executable)
            entries.append({
                "task_text": "应用启动前预览",
                "status_text": str(facts.get("label", "未知：记录不可核验")),
                "occurred_at": str(facts.get("created_at", "时间未知")),
                "source_text": "本次隔离数据库 · 任务与权限审计回读",
            })
        self._history = entries

    def refresh_history(self) -> None:
        with self._lock:
            if self._closed or not self._active:
                self._status = "应用页面未激活；未读取任务历史。"
                return
            try:
                token = self._catalog.selected_token
                with self._catalog.guarded_launch_target(token) as binding:
                    self._read_history_for(binding)
                self._status = "已只读同步所选合成目标的启动预览、任务事件与授权审计。"
            except Exception:
                self._history = []
                self._history_truncated = False
                self._status = "当前目标身份或授权无法核验；任务历史显示未知，未执行写入。"

    def _cancel_exact_task(self, record: Mapping[str, object], *, explicit: bool) -> dict[str, object]:
        task_id = str(record["task_id"])
        target_id = int(record["target_id"])
        canonical = str(record["canonical_path"])
        executable = str(record["executable_path"])
        task, _events, _audits = self._task_rows(task_id)
        if task is None:
            return {"verified": False, "label": "未知：预分配任务没有可回读记录"}
        try:
            matches = (
                str(task["task_id"]) == task_id
                and str(task["skill_id"]) == _SKILL
                and task["target_id"] is not None and int(task["target_id"]) == target_id
                and str(task["origin"]) == "user"
                and str(task["target_path"]) == executable
                and task["execution_attempted_at_utc"] is None
            )
        except (KeyError, TypeError, ValueError):
            matches = False
        if not matches:
            return {"verified": False, "label": "未知：任务身份或执行状态不符，已阻断取消"}
        if str(task["status"]) in {"pending", "awaiting_authorization"}:
            if explicit:
                self._tasks.cancel_task(task_id)
        facts = self._facts_for_task(task_id, target_id, canonical, executable)
        return facts

    def prepare_preview(self, candidate_token: str) -> bool:
        with self._lock:
            if self._closed or not self._active:
                self._status = "应用页面未激活；未创建任务。"
                return False
            if self._unresolved is not None:
                self._status = "上一次任务状态仍待核查；请先只核验或安全终止该准确任务。"
                return False
            if self._preview is not None:
                self._status = "已有启动预览任务仍待处理；请先确认或取消该准确任务。"
                return False
            if os.name != "nt":
                self._status = "当前非 Windows；无法提供与 Windows 同等的路径锁保证，未创建任务。"
                return False
            self._preview, self._public, self._confirmation_open = None, {}, False
            task_id = str(uuid.uuid4())
            cleanup_record: dict[str, object] | None = None
            try:
                with self._tasks._execution_lock:
                    with self._catalog.guarded_launch_target(candidate_token) as binding:
                        cleanup_record = {**binding, "task_id": task_id}
                        if self._store.get_task(task_id) is not None:
                            self._status = "任务标识意外重复；未触碰已有任务。"
                            return False
                        v1_preview = None
                        try:
                            v1_preview = self._tasks.prepare_launch("app.launch", int(binding["target_id"]), task_id=task_id)
                        except Exception:
                            task = self._store.get_task(task_id)
                            if task is not None:
                                record = {**binding, "task_id": task_id}
                                try:
                                    result = self._cancel_exact_task(record, explicit=True)
                                except Exception:
                                    result = {"verified": False, "label": "未知：任务写入后的取消结果未核验"}
                                if not result.get("verified"):
                                    self._unresolved = record
                                self._status = str(result.get("label", "未知：V1 预检失败后的任务待核验"))
                            else:
                                self._status = "V1 预检未创建可回读任务；未自动重试。"
                            self._read_history_for(binding)
                            return False
                        expected_app = v1_preview.application
                        if (str(v1_preview.task_id) != task_id
                                or str(v1_preview.skill.manifest.skill_id) != _SKILL
                                or int(expected_app.target_id) != int(binding["target_id"])
                                or not self._catalog._path_matches_candidate(expected_app.executable_path,
                                                                             self._catalog._candidates[str(binding["candidate_key"])])
                                or str(expected_app.canonical_path) != str(binding["canonical_path"])
                                or dict(expected_app.file_identity) != dict(binding["file_identity"])):
                            record = {**binding, "task_id": task_id}
                            try:
                                result = self._cancel_exact_task(record, explicit=True)
                            except Exception:
                                result = {"verified": False, "label": "未知：预览回读与任务不一致"}
                            if not result.get("verified"):
                                self._unresolved = record
                            self._status = "V1 预览返回的目标与已核验合成对象不一致；已阻断确认。"
                            return False
                        task_facts = self._facts_for_task(
                            task_id, int(binding["target_id"]), str(binding["canonical_path"]),
                            str(binding["executable_path"]),
                        )
                        if (not task_facts.get("verified")
                                or task_facts.get("status") != "awaiting_authorization"
                                or task_facts.get("authorization_decision") != "pending"):
                            record = {**binding, "task_id": task_id}
                            try:
                                result = self._cancel_exact_task(record, explicit=True)
                            except Exception:
                                result = {"verified": False, "label": "未知：任务与预检审计未能一致回读"}
                            if not result.get("verified"):
                                self._unresolved = record
                            self._status = "V1 任务、事件或权限审计不一致；未开放授权确认。"
                            self._read_history_for(binding)
                            return False
                        resource = v1_preview.resource_decision
                        device = v1_preview.device_status
                        internal = {
                            **binding,
                            "task_id": task_id,
                            "token": secrets.token_urlsafe(32),
                            "expires_at": time.monotonic() + _PREVIEW_TTL_SECONDS,
                            "device_state": str(device.state),
                            "resource_reason": str(resource.reason),
                            "warn_user": bool(resource.warn_user),
                            "reconfirm_required": False,
                        }
                        self._preview = internal
                        self._public = self._make_public(
                            internal, state_label="V1 已生成待授权任务；尚未确认，执行仍锁定",
                        )
                        self._confirmation_open = True
                        self._status = "启动前预览已写入真实隔离任务与预检审计；尚未批准，也未执行。"
                        self._read_history_for(binding)
                        return True
            except Exception:
                self._preview, self._public, self._confirmation_open = None, {}, False
                if cleanup_record is not None and self._store.get_task(task_id) is not None:
                    try:
                        with self._tasks._execution_lock:
                            cleanup = self._cancel_exact_task(cleanup_record, explicit=True)
                    except Exception:
                        cleanup = {"verified": False, "label": "未知：预检回读后的取消无法核验"}
                    if not cleanup.get("verified"):
                        self._unresolved = cleanup_record
                        self._status = "预检状态变化；准确任务取消未知，后续操作已锁定。"
                        return False
                    self._status = "预检状态变化；已回读并终止准确任务，没有自动确认。"
                    self._read_history_for_safe(cleanup_record)
                    return False
                self._status = "目标身份、路径、权限或 V1 预检无法安全核验；未继续确认。"
                return False

    def open_confirmation(self) -> bool:
        with self._lock:
            if (self._closed or not self._active or self._preview is None
                    or time.monotonic() > float(self._preview["expires_at"])):
                self._status = "没有仍有效的启动前预览；请重新核对。"
                self._confirmation_open = False
                return False
            self._confirmation_open = True
            return True

    def dismiss_confirmation(self, token: str) -> bool:
        with self._lock:
            preview = self._preview
            if preview is None:
                self._confirmation_open = False
                return True
            if (not isinstance(token, str) or not token
                    or not secrets.compare_digest(token, str(preview["token"]))):
                return False
            self._confirmation_open = False
            return True

    def _consume_preview(self) -> None:
        self._preview = None
        self._public = {}
        self._confirmation_open = False

    def cancel_preview(self, token: str) -> bool:
        with self._lock:
            preview = self._preview
            if preview is None:
                self._confirmation_open = False
                self._status = "没有待取消的启动预览；未新增写入。"
                return False
            if not isinstance(token, str) or not token or not secrets.compare_digest(token, str(preview["token"])):
                return False
            self._consume_preview()
            record = preview
            cancellation_started = False
            try:
                with self._tasks._execution_lock:
                    with self._catalog.guarded_launch_target(str(record["candidate_token"])) as binding:
                        if binding["fingerprint"] != record["fingerprint"]:
                            cancellation_started = True
                            facts = self._cancel_exact_task(record, explicit=True)
                        else:
                            cancellation_started = True
                            facts = self._cancel_exact_task(record, explicit=True)
            except Exception:
                if not cancellation_started:
                    try:
                        facts = self._cancel_exact_task(record, explicit=True)
                    except Exception:
                        facts = {"verified": False, "label": "未知：取消或目标复核失败；未自动重试"}
                else:
                    facts = {"verified": False, "label": "未知：取消尝试结果无法核验；没有自动重试"}
            if not facts.get("verified"):
                self._unresolved = record
                self._status = str(facts.get("label", "未知：未能核实安全取消"))
                self._read_history_for_safe(record)
                return False
            self._status = str(facts["label"])
            self._read_history_for_safe(record)
            return bool(str(facts["label"]).startswith("已取消"))

    def _read_history_for_safe(self, record: Mapping[str, object]) -> None:
        try:
            self._read_history_for(record)
        except Exception:
            self._history = []

    def confirm_authorization_drill(self, token: str, acknowledge_warning: bool) -> bool:
        with self._lock:
            preview = self._preview
            if preview is not None and (
                    not isinstance(token, str) or not token
                    or not secrets.compare_digest(token, str(preview["token"]))):
                return False
            if (not self.drill_available or self._closed or not self._active or preview is None):
                self._status = "授权演练确认已失效或被锁定；没有沿用其他预览，也未批准。"
                if preview is None:
                    self._confirmation_open = False
                return False
            if time.monotonic() > float(preview["expires_at"]):
                self._consume_preview()
                try:
                    with self._tasks._execution_lock:
                        facts = self._cancel_exact_task(preview, explicit=True)
                except Exception:
                    facts = {"verified": False, "label": "未知：过期预览的任务取消未核验"}
                if not facts.get("verified"):
                    self._unresolved = preview
                    self._status = "预览已过期；任务取消未知，已阻止新操作。"
                else:
                    self._status = "预览已过期；未授权任务已取消并回读核验。"
                    self._read_history_for_safe(preview)
                return False
            if bool(preview["warn_user"]) and not bool(acknowledge_warning):
                self._status = "当前资源状态需要明确确认；任务保持等待授权，未写入批准。"
                return False

            task_id = str(preview["task_id"])
            record = preview
            with self._tasks._execution_lock:
                try:
                    with self._catalog.guarded_launch_target(str(record["candidate_token"])) as binding:
                        if binding["fingerprint"] != record["fingerprint"]:
                            raise ValueError("target changed")
                        current_task = self._facts_for_task(
                            task_id, int(record["target_id"]), str(record["canonical_path"]),
                            str(record["executable_path"]),
                        )
                        if (not current_task.get("verified")
                                or current_task.get("status") != "awaiting_authorization"
                                or current_task.get("authorization_decision") != "pending"):
                            raise ValueError("task state changed")
                        self._consume_preview()
                        device_now = self._tasks.device_status.current()
                        skill = self._tasks.skills.get(_SKILL)
                        decision = tasking_module.evaluate_resource_policy(
                            skill.manifest, origin="user", device_status=device_now,
                        )
                        if decision.warn_user and (
                            not acknowledge_warning or str(device_now.state) != str(record["device_state"])
                        ):
                            self._rotate_for_reconfirmation(record, device_now, decision)
                            self._status = "资源状态已变化或仍需重新确认；新确认已生成，尚未批准。"
                            return False
                        if (str(device_now.state) != str(record["device_state"])
                                or bool(decision.warn_user) != bool(record["warn_user"])):
                            self._rotate_for_reconfirmation(record, device_now, decision)
                            self._status = "资源状态或警告级别已变化；必须重新查看新状态。"
                            return False
                        try:
                            approval = self._tasks.approve_launch(
                                task_id, user_confirmed=True,
                                acknowledged_device_state=(str(device_now.state)
                                                           if acknowledge_warning else ""),
                            )
                        except Exception:
                            task_after = self._store.get_task(task_id)
                            if task_after is not None and str(task_after["status"]) == "awaiting_authorization":
                                try:
                                    cancelled = self._cancel_exact_task(record, explicit=True)
                                except Exception:
                                    cancelled = {"verified": False, "label": "未知：确认失败后的取消未核验"}
                                if cancelled.get("verified"):
                                    self._status = "V1 授权未确认；准确任务已取消并核验，不会自动重试。"
                                    self._read_history_for_safe(record)
                                else:
                                    self._unresolved = record
                                    self._status = "V1 授权确认失败；任务取消状态未知，已锁定后续操作。"
                                return False
                            self._unresolved = record
                            self._status = "V1 授权确认可能已部分提交；状态未知，启动与新预览均已锁定。"
                            self._read_history_for_safe(record)
                            return False

                        if approval.requires_warning_acknowledgement:
                            device_changed = approval.device_status or self._tasks.device_status.current()
                            changed_decision = tasking_module.evaluate_resource_policy(
                                skill.manifest, origin="user", device_status=device_changed,
                            )
                            self._rotate_for_reconfirmation(record, device_changed, changed_decision)
                            self._status = "资源状态在确认期间变化；必须重新查看新状态并再次确认。"
                            return False
                        request = approval.request
                        valid_request = bool(
                            request is not None
                            and str(request.authorization.task_id) == task_id
                            and str(request.authorization.skill_id) == _SKILL
                            and str(request.authorization.permission) == _PERMISSION
                            and int(request.authorization.application.target_id) == int(record["target_id"])
                            and str(request.authorization.application.canonical_path) == str(record["canonical_path"])
                            and dict(request.authorization.application.file_identity) == dict(record["file_identity"])
                            and self._catalog._path_matches_candidate(
                                request.authorization.application.executable_path,
                                self._catalog._candidates[str(record["candidate_key"])],
                            )
                        )
                        # The approved request remains local to this stack frame and is never enqueued.
                        del request
                        del approval
                        if not valid_request:
                            self._unresolved = record
                            self._status = "V1 返回的授权对象与本次合成目标不一致；已阻断并保留核查入口。"
                            self._read_history_for_safe(record)
                            return False
                        try:
                            self._tasks.cancel_task(task_id)
                        except Exception:
                            self._unresolved = record
                            self._status = "授权批准事实已写入；取消核验未完成。执行仍无消费者，需显式恢复核查。"
                            self._read_history_for_safe(record)
                            return False
                        final = self._facts_for_task(
                            task_id, int(record["target_id"]), str(record["canonical_path"]),
                            str(record["executable_path"]),
                        )
                        if (not final.get("verified")
                                or final.get("label") != "授权演练已记录；未尝试执行，任务已取消"):
                            self._unresolved = record
                            self._status = "授权演练的取消、任务事件或审计未能一致核验；禁止新预览。"
                            self._read_history_for_safe(record)
                            return False
                        self._status = str(final["label"])
                        self._read_history_for(record)
                        return True
                except Exception:
                    self._consume_preview()
                    try:
                        cleanup = self._cancel_exact_task(record, explicit=True)
                    except Exception:
                        cleanup = {"verified": False, "label": "未知：状态变化后的准确任务取消未核验"}
                    if not cleanup.get("verified"):
                        self._unresolved = record
                        self._status = "目标、授权或任务状态发生变化；任务取消未知，后续操作已锁定。"
                    else:
                        self._status = "目标、授权或任务状态发生变化；授权未继续，准确任务已取消并核验。"
                        self._read_history_for_safe(record)
                    return False

    def _rotate_for_reconfirmation(self, record: Mapping[str, object], device, decision) -> None:
        renewed = dict(record)
        renewed["token"] = secrets.token_urlsafe(32)
        renewed["expires_at"] = time.monotonic() + _PREVIEW_TTL_SECONDS
        renewed["device_state"] = str(device.state)
        renewed["resource_reason"] = str(decision.reason)
        renewed["warn_user"] = bool(decision.warn_user)
        renewed["reconfirm_required"] = True
        self._preview = renewed
        self._public = self._make_public(
            renewed, state_label="资源状态变化；需重新查看并确认，原确认已失效",
        )
        self._confirmation_open = False

    def recover_cancellation(self) -> bool:
        with self._lock:
            record = self._unresolved
            if record is None or self._closed:
                self._status = "没有可恢复核验的准确任务。"
                return False
            try:
                with self._tasks._execution_lock:
                    facts = self._cancel_exact_task(record, explicit=True)
            except Exception:
                facts = {"verified": False, "label": "未知：准确任务仍无法安全取消；没有自动重试"}
            if facts.get("verified") and facts.get("execution_attempted") is False:
                self._unresolved = None
                self._status = str(facts["label"])
                self._read_history_for_safe(record)
                return str(facts["label"]).startswith(("已取消", "授权演练已记录"))
            self._status = str(facts.get("label", "未知：任务未安全终止"))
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
            self._confirmation_open = False
            preview = self._preview
            self._preview, self._public = None, {}
            if preview is not None:
                try:
                    with self._tasks._execution_lock:
                        facts = self._cancel_exact_task(preview, explicit=True)
                except Exception:
                    facts = {"verified": False, "label": "未知：离页时任务取消无法核验"}
                if not facts.get("verified"):
                    self._unresolved = preview
                    self._status = "已离开应用页面；原预览已失效，任务仍待安全核验。"
                else:
                    self._status = "已离开应用页面；待授权任务已取消并回读核验。"

    def close(self) -> None:
        with self._lock:
            if self._closed:
                return
            preview = self._preview
            self._preview, self._public, self._confirmation_open = None, {}, False
            if preview is not None:
                try:
                    with self._tasks._execution_lock:
                        facts = self._cancel_exact_task(preview, explicit=True)
                    if not facts.get("verified"):
                        self._unresolved = preview
                except Exception:
                    self._unresolved = preview
            self._active = False
            self._history.clear()
            self._closed = True
            self._status = "启动预览适配器已关闭。"
