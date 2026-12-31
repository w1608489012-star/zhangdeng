"""Persistent-session V2 automation adapter backed by V1 rule services."""
from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
import sqlite3
import threading
import time
from typing import Any

from domain.automation_rule_lab import AutomationRuleLabAdapter
from domain.automation_once_schedule import local_timezone_signature
from super_brain.automation_rules import _local_epoch


class PersistentAutomationRuleLabAdapter(AutomationRuleLabAdapter):
    """Join the REALUSE04 LocalStore and run only explicitly reauthorized rules."""

    _ACTIVE_STATES = {"queued", "claimed", "running", "awaiting_confirmation", "unknown"}
    _STATUS_LABELS = {
        "waiting_authorization": "等待授权", "waiting_time": "等待到点",
        "waiting_resource": "等待资源准入", "completed": "已完成",
        "partial": "部分完成",
        "workflow_requested": "已请求工作流运行，尚未代表工作流完成",
        "missed": "已错过", "skipped": "已跳过", "failed": "已失败",
        "cancelled": "已取消", "unknown": "UNKNOWN，需要只读核查",
        "timezone_changed": "本机时区变化，旧确认已阻断",
        "blocked_scope": "规则或动作超出本批允许范围",
    }

    def __init__(self, tasks, store, *, database_path, manual_run_enabled: bool = False,
                 schedule_execution_enabled: bool = False, workflow_link_enabled: bool = False,
                 device_event_enabled: bool = False, clock=None) -> None:
        if tasks is None or store is None or tasks.store is not store:
            raise ValueError("持久化自动化必须共享 REALUSE04 的 TaskService 与 LocalStore")
        self._database_path = Path(database_path).resolve(strict=True)
        if self._database_path != Path(store.database_path).resolve(strict=True):
            raise ValueError("自动化数据库身份与持久化工作空间不一致")
        if schedule_execution_enabled and not manual_run_enabled:
            raise ValueError("日程执行许可必须依赖显式自动化执行许可")
        if type(workflow_link_enabled) is not bool or (workflow_link_enabled and not (
                manual_run_enabled and schedule_execution_enabled)):
            raise ValueError("工作流联动许可需要手动执行与持久化日程许可")
        if type(device_event_enabled) is not bool or (device_event_enabled and not schedule_execution_enabled):
            raise ValueError("设备事件授权需要定时执行许可及显式设备采样模式")
        self.device_event_enabled = bool(device_event_enabled)
        self.extended_actions_enabled = bool(schedule_execution_enabled)
        from domain.automation_persistent_schedule import PersistentScheduleAutomationService

        # Validate existing definitions and install only V2 guard triggers before
        # the base adapter revokes the previous session's global authorization.
        self._schedule_service = PersistentScheduleAutomationService(
            store, tasks, workflow_link_enabled=workflow_link_enabled,
            extended_actions_enabled=self.extended_actions_enabled,
            device_events_enabled=self.device_event_enabled,
        )
        self._clock = clock or time.time
        self._activation_epoch = float(self._clock())
        self._timezone_signature: tuple[Any, ...] | None = None
        self._session_global_authorized = False
        self._session_rule_authorizations: dict[str, dict[str, Any]] = {}
        self._listener_requested = False
        self._worker_guard = threading.Lock()
        self._worker_active = False
        self._worker_thread: threading.Thread | None = None
        self._worker_result: dict[str, Any] | None = None
        self._recovery_resources: tuple[Any, Any] | None = None
        self._schedule_unresolved: dict[str, Any] | None = None
        self._schedule_run_id = ""
        self._schedule_status_code = "waiting_authorization"
        self._schedule_status = "持久化自动化规则已接入；旧会话授权不会自动恢复。"
        self._next_schedule_poll_seconds = 60
        super().__init__(
            tasks, store, manual_run_enabled=manual_run_enabled,
            schedule_mode_enabled=True, schedule_execution_enabled=schedule_execution_enabled,
            workflow_link_enabled=workflow_link_enabled,
        )
        self.service = self._schedule_service
        self._schedule_service.release_worker_after_shutdown()
        self._expire_prior_session_authorizations()

    @property
    def schedule_mode_enabled(self) -> bool:
        return bool(getattr(self, "_schedule_mode_enabled", True))

    @schedule_mode_enabled.setter
    def schedule_mode_enabled(self, value: bool) -> None:
        # AutomationRuleLabAdapter writes this compatibility flag during its
        # initializer; keep the inherited contract without shadowing the mode.
        self._schedule_mode_enabled = bool(value)

    @property
    def schedule_listener_active(self) -> bool:
        if (self._closed or not self.schedule_execution_enabled or not self._listener_requested
                or self._schedule_unresolved is not None or not self._session_global_authorized
                or self._timezone_signature != local_timezone_signature()):
            return False
        try:
            snapshots = self._authorized_schedule_snapshots()
            return bool(snapshots)
        except Exception:
            return False

    @property
    def device_event_listener_active(self) -> bool:
        if (self._closed or not self.device_event_enabled or not self.schedule_execution_enabled
                or self._schedule_unresolved is not None or not self._session_global_authorized
                or not self.service.global_enabled()):
            return False
        try:
            return bool(self._authorized_device_event_snapshots())
        except Exception:
            return False

    @property
    def schedule_worker_active(self) -> bool:
        with self._worker_guard:
            return self._worker_active

    @property
    def schedule_status(self) -> str:
        return self._schedule_status

    @property
    def schedule_status_code(self) -> str:
        return self._schedule_status_code

    @property
    def schedule_status_label(self) -> str:
        return self._STATUS_LABELS.get(self._schedule_status_code, "状态待核验")

    @property
    def schedule_timezone(self) -> str:
        import time as _time
        try:
            return _time.tzname[_time.localtime().tm_isdst > 0]
        except Exception:
            return "本机时区（无法读取）"

    @property
    def schedule_occurrence_warning(self) -> str:
        return (
            "按 V1 本机时间规则计算；夏令时不存在的本地时刻会记为错过，不会自动改到其他时间。"
            "程序关闭期间不会后台补执行。"
        )

    @property
    def schedule_next_local_time(self) -> str:
        if self._closed:
            return ""
        try:
            wait = self.service.scheduler_wait_seconds(self._clock())
            if wait is None:
                return "没有已授权的下一次本机计划时间"
            return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(self._clock() + wait))
        except Exception:
            return "无法核验下一次本机计划时间"

    @property
    def next_schedule_poll_seconds(self) -> int:
        return max(1, min(60, int(self._next_schedule_poll_seconds)))

    @property
    def unresolved(self) -> bool:
        return super().unresolved or self._schedule_unresolved is not None

    @property
    def has_active_run(self) -> bool:
        if self.schedule_worker_active:
            return True
        if not super().has_active_run:
            return False
        try:
            row = self.service.run(self._current_run_id)
            if row and row.get("state") == "unknown" and self.prepare_close():
                return False
        except (OSError, sqlite3.Error):
            pass
        return True

    @property
    def protected(self) -> bool:
        return bool(self.unresolved or self.has_pending or self.dirty or self.has_active_run)

    def _expire_prior_session_authorizations(self) -> None:
        """Never resume old global or per-rule authorization after process restart."""
        try:
            active = self._manual_active_rows()
        except Exception:
            self._schedule_unresolved = {"operation": "startup_active_run_read"}
            self._schedule_status_code = "unknown"
            self._schedule_status = "启动时无法核验旧运行队列；执行与关闭保持阻断。"
            return
        if active:
            self._schedule_unresolved = {
                "operation": "startup_active_runs",
                "active_ids": [str(row["run_id"]) for row in active],
                "before_ids": [],
            }
            self._schedule_status_code = "unknown"
            self._schedule_status = "发现上次会话未终结运行；自动恢复与重放均已阻断，仅允许只读核验。"
            return
        try:
            rows = self.service.list_rules()
            for row in rows:
                if bool(row["enabled"]) or row["authorized_version"] is not None:
                    self.service.set_rule_enabled(
                        str(row["rule_id"]), False, int(row["version"]), user_confirmed=True,
                    )
        except Exception:
            self._schedule_unresolved = {"operation": "startup_authorization_expiry"}
            self._schedule_status_code = "unknown"
            self._schedule_status = "无法确认旧规则授权已失效；自动触发和新写入保持阻断。"
            return
        self._session_rule_authorizations.clear()
        self._session_global_authorized = False
        self._listener_requested = False
        self._schedule_status = "规则已从持久化数据库读取；上次会话授权已撤销，须重新明确确认。"

    def _authorization_verified(self, pending: dict[str, Any], *, enabled: bool) -> None:
        operation = str(pending.get("operation", ""))
        if operation == "global_disable":
            self._session_global_authorized = False
            self._session_rule_authorizations.clear()
            self._listener_requested = False
        elif operation == "global_enable":
            self._session_global_authorized = True
            self._timezone_signature = local_timezone_signature()
            self._activation_epoch = float(self._clock())
            self._listener_requested = bool(self.schedule_execution_enabled)
        elif operation == "rule_disable":
            self._session_rule_authorizations.pop(str(pending.get("rule_id")), None)
        elif operation == "rule_enable":
            rule_id = str(pending.get("rule_id", ""))
            row = self.service.get_rule(rule_id)
            if row is not None and row["authorized_version"] == int(row["version"]):
                definition = deepcopy(row["definition"])
                trigger_type = definition.get("trigger", {}).get("type")
                if trigger_type in {"schedule", "device_event"}:
                    binding = self._workflow_binding_snapshot(self.store.connection, row)
                    action = definition.get("action", {})
                    if trigger_type == "schedule" and action.get("type") == "start_workflow" and (
                            not self.workflow_link_enabled or not isinstance(binding, dict)
                            or not binding.get("available")
                            or not self._schedule_service._workflow_binding_is_current(binding)):
                        self._session_rule_authorizations.pop(rule_id, None)
                        self._listener_requested = False
                        self._schedule_status_code = "waiting_authorization"
                        self._schedule_status = "定时工作流绑定未通过当前身份、版本与授权复核；本次会话不会派发。"
                        return
                    self._session_rule_authorizations[rule_id] = {
                        "rule_id": rule_id, "version": int(row["version"]),
                        "definition": definition, "workflow_binding": deepcopy(binding),
                    }
                    self._timezone_signature = local_timezone_signature()
                    self._activation_epoch = float(self._clock())
                    if trigger_type == "schedule":
                        self._listener_requested = bool(self.schedule_execution_enabled)
        self._schedule_status_code = "waiting_time" if self.schedule_listener_active else "waiting_authorization"
        self._schedule_status = (
            "本机日程已按当前规则版本与本次时区确认；仅在掌灯运行期间等待 V1 到期检查。"
            if self.schedule_listener_active else
            "规则授权已回读；自动日程仍需本机显式执行许可与当前会话授权。"
        )

    def _after_verified_write(self, intent: dict[str, Any], rule_id: str, version: int) -> None:
        super()._after_verified_write(intent, rule_id, version)
        if intent["operation"] in {"create", "update", "delete"}:
            self._session_rule_authorizations.pop(str(intent.get("rule_id", "")), None)
            self._session_rule_authorizations.pop(str(rule_id), None)
            self._listener_requested = False
            self._schedule_status_code = "waiting_authorization"
            self._schedule_status = "规则配置已保存并回读；保存不会自动授权或调度。"

    def list_items(self) -> list[dict[str, Any]]:
        items = super().list_items()
        for item in items:
            rule_id = str(item["ruleId"])
            if item["trigger"].get("type") == "schedule":
                current = self._session_rule_authorizations.get(rule_id)
                same = bool(current and current["version"] == item["version"]
                            and current["definition"].get("trigger") == item["trigger"])
                item["statusLabel"] = (
                    "已授权本次会话 · 等待本机计划时间"
                    if item["enabled"] and same and self.schedule_listener_active
                    else "已保存 · 需要当前会话重新确认"
                )
            elif item["trigger"].get("type") == "device_event":
                current = self._session_rule_authorizations.get(rule_id)
                same = bool(current and current["version"] == item["version"]
                            and current["definition"].get("trigger") == item["trigger"])
                item["statusLabel"] = (
                    "已授权 · 等待用户启动设备监测时的 V1 事件"
                    if item["enabled"] and same and self.device_event_listener_active
                    else "已保存 · 需要当前会话重新确认"
                )
            else:
                item["statusLabel"] = "已授权当前版本 · 仅手动触发" if item["enabled"] else "已停用"
        return items

    def prepare_manual_run(self) -> str:
        if self.schedule_execution_enabled and self._listener_requested and self.schedule_listener_active:
            return super().prepare_manual_run()
        if self.manual_run_enabled:
            return super().prepare_manual_run()
        self._manual_status = "本模式未开放手动执行许可。"
        return ""

    def _authorized_schedule_snapshots(self) -> dict[str, dict[str, Any]]:
        if (not self.schedule_execution_enabled or not self._session_global_authorized
                or not self.service.global_enabled() or self._timezone_signature != local_timezone_signature()):
            return {}
        rows = self.service.list_rules()
        snapshots: dict[str, dict[str, Any]] = {}
        enabled_schedule_ids = set()
        for row in rows:
            definition = row["definition"]
            trigger = definition.get("trigger", {})
            if trigger.get("type") != "schedule" or not bool(row["enabled"]):
                continue
            rule_id = str(row["rule_id"])
            enabled_schedule_ids.add(rule_id)
            session = self._session_rule_authorizations.get(rule_id)
            if (session is None or session["version"] != int(row["version"])
                    or session["definition"] != definition
                    or row["authorized_version"] != int(row["version"])):
                return {}
            current = deepcopy(session)
            if definition.get("action", {}).get("type") == "start_workflow":
                binding = self._workflow_binding_snapshot(self.store.connection, row)
                if (not self.workflow_link_enabled or not isinstance(binding, dict)
                        or not binding.get("available")
                        or binding != session.get("workflow_binding")
                        or not self._schedule_service._workflow_binding_is_current(binding)):
                    return {}
                current["workflow_binding"] = binding
            snapshots[rule_id] = current
        return snapshots if enabled_schedule_ids == set(snapshots) else {}

    def _authorized_device_event_snapshots(self) -> dict[str, dict[str, Any]]:
        if (not self.device_event_enabled or not self.schedule_execution_enabled
                or not self._session_global_authorized or not self.service.global_enabled()):
            return {}
        snapshots: dict[str, dict[str, Any]] = {}
        for row in self.service.list_rules():
            definition = row["definition"]
            if definition.get("trigger", {}).get("type") != "device_event" or not bool(row["enabled"]):
                continue
            rule_id = str(row["rule_id"])
            session = self._session_rule_authorizations.get(rule_id)
            if (session is None or session["version"] != int(row["version"])
                    or session["definition"] != definition
                    or row["authorized_version"] != int(row["version"])
                    or definition.get("action", {}).get("type") not in self._schedule_service.dispatchable_actions):
                return {}
            snapshots[rule_id] = deepcopy(session)
        return snapshots

    def _set_schedule_status(self, code: str, message: str, run_id: str = "") -> dict[str, Any]:
        self._schedule_status_code = str(code)
        self._schedule_status = str(message)
        if run_id:
            self._schedule_run_id = str(run_id)
            self._current_run_id = str(run_id)
        return {"status": code, "runId": run_id}

    def schedule_tick(self) -> None:
        if not self.schedule_listener_active or self._worker_result is not None:
            return
        with self._worker_guard:
            if self._worker_active:
                return
            self._worker_active = True
        snapshots = self._authorized_schedule_snapshots()
        if not snapshots:
            with self._worker_guard:
                self._worker_active = False
            self._listener_requested = False
            self._set_schedule_status("waiting_authorization", "规则身份、版本、总开关或会话授权变化；日程监听已停止。")
            return
        args = (snapshots, float(self._activation_epoch), self._timezone_signature, float(self._clock()))
        self._worker_thread = threading.Thread(
            target=self._worker_entry, args=args, name="ZhangdengV2AutomationSchedule", daemon=False,
        )
        self._worker_thread.start()

    def submit_device_observation(self, previous, sample, transition) -> bool:
        """Queue one verified V1 monitor transition; never run work on the GUI thread."""
        if not self.device_event_listener_active:
            return False
        power_changed = bool(
            previous is not None
            and getattr(previous, "power_state", "unknown") in {"plugged_in", "unplugged"}
            and getattr(sample, "power_state", "unknown") in {"plugged_in", "unplugged"}
            and previous.power_state != sample.power_state
        )
        if (getattr(transition, "started", None) is None
                and getattr(transition, "ended_at", None) is None and not power_changed):
            return False
        if self._worker_result is not None:
            self._schedule_status_code = "waiting_resource"
            self._schedule_status = "上一自动化执行结果尚未由界面核验；设备事件不会覆盖该结果。"
            return False
        snapshots = self._authorized_device_event_snapshots()
        if not snapshots:
            return False
        with self._worker_guard:
            if self._worker_active:
                self._schedule_status_code = "waiting_resource"
                self._schedule_status = "自动化 worker 忙碌；本次设备事件未进入运行队列。"
                return False
            self._worker_active = True
        self._worker_thread = threading.Thread(
            target=self._device_event_worker_entry,
            args=(previous, sample, transition, deepcopy(snapshots), float(self._clock())),
            name="ZhangdengV2AutomationDeviceEvent", daemon=False,
        )
        self._worker_thread.start()
        return True

    def _device_event_worker_entry(self, previous, sample, transition, snapshots, now_epoch) -> None:
        result = self._run_device_event_cycle(previous, sample, transition, snapshots, now_epoch)
        with self._worker_guard:
            self._worker_active = False
            self._worker_result = result

    def _run_device_event_cycle(self, previous, sample, transition, snapshots, now_epoch) -> dict[str, Any]:
        from super_brain.storage import LocalStore
        from super_brain.tasking import TaskService
        store = None
        service = None
        keep_resources = False
        anchor = None
        phase = "open_isolated_database"
        try:
            store = LocalStore(self._database_path)
            tasks = TaskService(store, sample_interval_seconds=10)
            from domain.automation_persistent_schedule import PersistentScheduleAutomationService
            service = PersistentScheduleAutomationService(
                store, tasks, workflow_link_enabled=self.workflow_link_enabled,
                extended_actions_enabled=self.extended_actions_enabled,
                device_events_enabled=self.device_event_enabled,
            )
            if not self.device_event_enabled or not service.global_enabled():
                return {"kind": "device_event", "status": "waiting_authorization", "runId": ""}
            service.validate_database_scope()
            for rule_id, snapshot in snapshots.items():
                row = service.get_rule(rule_id)
                if (row is None or int(row["version"]) != int(snapshot["version"])
                        or row["definition"] != snapshot["definition"] or not bool(row["enabled"])
                        or row["authorized_version"] != int(snapshot["version"])
                        or row["definition"].get("trigger", {}).get("type") != "device_event"
                        or row["definition"].get("action", {}).get("type") not in service.dispatchable_actions):
                    return {"kind": "device_event", "status": "waiting_authorization", "runId": ""}
            before_rows = store.connection.execute(
                "SELECT run_id FROM automation_runs ORDER BY rowid LIMIT 5001"
            ).fetchall()
            if len(before_rows) > 5000:
                return {"kind": "device_event", "status": "blocked_scope", "runId": ""}
            queued_before = store.connection.execute(
                "SELECT run_id FROM automation_runs WHERE state='queued' ORDER BY rowid LIMIT 501"
            ).fetchall()
            active_before = store.connection.execute(
                "SELECT run_id FROM automation_runs WHERE state IN ('claimed','running','awaiting_confirmation','unknown') "
                "ORDER BY rowid LIMIT 501"
            ).fetchall()
            if len(queued_before) > 500 or len(active_before) > 500:
                return {"kind": "device_event", "status": "blocked_scope", "runId": ""}
            if queued_before or active_before:
                return {"kind": "device_event", "status": "waiting_resource", "runId": ""}
            before_ids = [str(row["run_id"]) for row in before_rows]
            before_event_count = int(store.connection.execute(
                "SELECT COUNT(*) FROM automation_run_events"
            ).fetchone()[0])
            before_activity_count = int(store.connection.execute(
                "SELECT COUNT(*) FROM automation_activities"
            ).fetchone()[0])
            anchor = {"kind": "device_event", "before_ids": before_ids,
                      "before_run_count": len(before_ids), "before_event_count": before_event_count,
                      "before_activity_count": before_activity_count,
                      "snapshots": deepcopy(snapshots)}
            phase = "request_verified_v1_device_observation"
            created = service.request_device_observation(previous, sample, transition, now_epoch=float(now_epoch))
            rows = store.connection.execute(
                "SELECT * FROM automation_runs ORDER BY rowid LIMIT 5001"
            ).fetchall()
            if len(rows) > 5000:
                return {"kind": "device_event", "status": "unknown", "runId": "", "anchor": anchor}
            before_set = set(before_ids)
            new_rows = [row for row in rows if str(row["run_id"]) not in before_set]
            if len(new_rows) != int(created):
                return {"kind": "device_event", "status": "unknown", "runId": "", "anchor": anchor}
            if not new_rows:
                if (int(store.connection.execute("SELECT COUNT(*) FROM automation_run_events").fetchone()[0])
                        != before_event_count
                        or int(store.connection.execute("SELECT COUNT(*) FROM automation_activities").fetchone()[0])
                        != before_activity_count):
                    return {"kind": "device_event", "status": "unknown", "runId": "", "anchor": anchor}
                return {"kind": "device_event", "status": "no_event", "runId": "", "anchor": anchor}
            queued_new: list[dict[str, Any]] = []
            outcomes: dict[str, str] = {}
            for row in new_rows:
                rule_id = str(row["rule_id"])
                snapshot = snapshots.get(rule_id)
                try:
                    evidence = json.loads(str(row["trigger_evidence_json"] or "{}"))
                except (TypeError, ValueError, json.JSONDecodeError):
                    return {"kind": "device_event", "status": "unknown", "runId": "", "anchor": anchor}
                if (snapshot is None or int(row["rule_version"]) != int(snapshot["version"])
                        or str(row["trigger_kind"]) != "device_event"
                        or str(row["action_type_v8"] or row["action_type"])
                        != snapshot["definition"]["action"]["type"]
                        or not str(row["dedupe_key"]).startswith("device:")
                        or evidence.get("event") != snapshot["definition"]["trigger"].get("event")):
                    return {"kind": "device_event", "status": "unknown", "runId": "", "anchor": anchor}
                item = {"run_id": str(row["run_id"]), "rule_id": rule_id,
                        "version": int(row["rule_version"]), "definition": snapshot["definition"],
                        "evidence": evidence, "dedupe_key": str(row["dedupe_key"]),
                        "state": str(row["state"])}
                anchor.setdefault("new_facts", []).append(item)
                if item["state"] == "queued":
                    queued_new.append(item)
                outcomes[item["run_id"]] = item["state"]
            queued_now = [str(row["run_id"]) for row in store.connection.execute(
                "SELECT run_id FROM automation_runs WHERE state='queued' ORDER BY rowid LIMIT 501"
            ).fetchall()]
            allowed_queued = [item["run_id"] for item in queued_new]
            if queued_now != allowed_queued:
                return {"kind": "device_event", "status": "waiting_resource", "runId": "",
                        "anchor": anchor}
            for item in queued_new:
                phase = "claim_exact_v1_device_event"
                snapshot = snapshots[item["rule_id"]]
                service.arm_device_event_dispatch(
                    run_id=item["run_id"], snapshot=snapshot, evidence=item["evidence"],
                    dedupe_key=item["dedupe_key"], allowed_queued_ids=allowed_queued,
                )
                claimed_id = service.claim_next(now_epoch=float(now_epoch))
                if claimed_id is None or str(claimed_id) != item["run_id"]:
                    service.disarm_device_event_dispatch()
                    return {"kind": "device_event", "status": "waiting_resource",
                            "runId": item["run_id"], "anchor": anchor}
                phase = "execute_v1_approved_device_action"
                service.execute_action(str(claimed_id))
                phase = "independent_readback"
                facts = self._read_device_event_result(item)
                outcomes[item["run_id"]] = str(facts["run"]["state"])
            ordered_outcomes = [
                {"runId": str(row["run_id"]), "state": outcomes[str(row["run_id"])]}
                for row in new_rows
            ]
            states = {item["state"] for item in ordered_outcomes}
            status = ("no_event" if not ordered_outcomes else
                      next(iter(states)) if len(states) == 1 else "partial")
            run_id = queued_new[-1]["run_id"] if queued_new else str(new_rows[-1]["run_id"])
            return {"kind": "device_event", "status": status, "runId": run_id,
                    "facts": ordered_outcomes, "anchor": anchor}
        except Exception as exc:
            result = {"kind": "device_event", "status": "unknown", "runId": "",
                      "diagnostic": type(exc).__name__, "phase": phase, "anchor": anchor}
            if service is not None and service._owned_run_ids:
                keep_resources = True
                result["keep_resources"] = True
            return result
        finally:
            if store is not None and not keep_resources:
                try:
                    if service is not None and not service._owned_run_ids:
                        service.release_worker_after_shutdown()
                    store.close()
                except Exception:
                    pass

    def _read_device_event_result(self, expected: dict[str, Any]) -> dict[str, Any]:
        path = self._database_path.resolve(strict=True)
        connection = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=1.0)
        connection.row_factory = sqlite3.Row
        try:
            connection.execute("BEGIN")
            row = connection.execute("SELECT * FROM automation_runs WHERE run_id=?",
                                     (expected["run_id"],)).fetchone()
            if row is None:
                raise RuntimeError("V1 device event run missing")
            run = dict(row)
            events = [dict(item) for item in connection.execute(
                "SELECT * FROM automation_run_events WHERE run_id=? ORDER BY event_id",
                (expected["run_id"],),
            ).fetchall()]
            activity_row = connection.execute(
                "SELECT * FROM automation_activities WHERE run_id=?", (expected["run_id"],),
            ).fetchone()
            activity = dict(activity_row) if activity_row else None
            evidence = json.loads(str(run["trigger_evidence_json"] or "{}"))
            definition = expected["definition"]
            if (str(run["rule_id"]) != expected["rule_id"]
                    or int(run["rule_version"]) != int(expected["version"])
                    or str(run["trigger_kind"]) != "device_event"
                    or str(run["dedupe_key"]) != expected["dedupe_key"]
                    or str(run["action_type_v8"] or run["action_type"]) != definition["action"]["type"]
                    or evidence != expected["evidence"]):
                raise RuntimeError("V1 device occurrence identity mismatch")
            names = [str(item["event_name"]) for item in events]
            state = str(run["state"])
            if state == "completed":
                if names != ["verified_device_event_queued", "run_claimed", "action_started", "action_completed"]:
                    raise RuntimeError("V1 device action event chain incomplete")
                if activity is None or json.loads(str(run["result_json"] or "{}")).get("activity_persisted") is not True:
                    raise RuntimeError("V1 device action lacks durable activity")
                action = definition["action"]
                if action["type"] == "notification":
                    payload = json.loads(str(activity["payload_json"] or "{}"))
                    if (activity["activity_type"] != "record_event" or activity["title"] != "设备提醒已归并"
                            or payload.get("alert_grouped") is not True
                            or payload.get("event_type") != evidence.get("event")):
                        raise RuntimeError("V1 grouped device notification facts mismatch")
                elif action["type"] == "record_event":
                    if (activity["activity_type"] != "record_event" or activity["title"] != action["title"]
                            or activity["content"] != action["note"]):
                        raise RuntimeError("V1 device record activity differs from authorized definition")
                elif action["type"] == "diagnostic_summary":
                    if activity["activity_type"] != "diagnostic_summary" or not str(activity["content"]).strip():
                        raise RuntimeError("V1 diagnostic activity is missing")
            elif state == "awaiting_confirmation":
                if names != ["verified_device_event_queued", "run_claimed", "action_started",
                             "user_confirmation_requested"] or activity is None:
                    raise RuntimeError("V1 workspace request facts incomplete")
                payload = json.loads(str(activity["payload_json"] or "{}"))
                if (definition["action"]["type"] != "workspace_confirmation"
                        or activity["activity_type"] != "workspace_confirmation"
                        or payload != {"workspace_id": definition["action"]["workspace_id"]}):
                    raise RuntimeError("V1 workspace request target differs from authorized rule")
            elif state in {"failed", "skipped", "cancelled"}:
                if not events:
                    raise RuntimeError("V1 terminal device run has no events")
            else:
                raise RuntimeError("V1 device run is not terminal; preserve UNKNOWN")
            return {"run": run, "events": events, "activity": activity}
        finally:
            connection.rollback()
            connection.close()

    def process_due_for_test(self, *, now_epoch: float, activation_epoch: float | None = None) -> dict[str, Any]:
        """Deterministic V1-backed cycle for approved program tests."""
        snapshots = self._authorized_schedule_snapshots()
        if not snapshots:
            return self._set_schedule_status("waiting_authorization", "没有本次会话内仍有效的定时授权。")
        result = self._run_schedule_cycle(
            snapshots, float(activation_epoch if activation_epoch is not None else self._activation_epoch),
            self._timezone_signature, float(now_epoch),
        )
        return self._apply_worker_result(result)

    def _worker_entry(self, snapshots, activation, timezone_signature, now_epoch) -> None:
        result = self._run_schedule_cycle(snapshots, activation, timezone_signature, now_epoch)
        with self._worker_guard:
            self._worker_active = False
            self._worker_result = result

    def _run_schedule_cycle(self, snapshots, activation, timezone_signature, now_epoch) -> dict[str, Any]:
        from super_brain.storage import LocalStore
        from super_brain.tasking import TaskService
        store = None
        service = None
        keep_resources = False
        anchor: dict[str, Any] | None = None
        claimed_run_id = ""
        result: dict[str, Any] = {"status": "unknown", "runId": ""}
        phase = "open_isolated_database"
        try:
            if timezone_signature is None or timezone_signature != local_timezone_signature():
                return {"status": "timezone_changed", "runId": "", "anchor": None}
            store = LocalStore(self._database_path)
            tasks = TaskService(store, sample_interval_seconds=10)
            from domain.automation_persistent_schedule import PersistentScheduleAutomationService
            service = PersistentScheduleAutomationService(
                store, tasks, workflow_link_enabled=self.workflow_link_enabled,
                extended_actions_enabled=self.extended_actions_enabled,
                device_events_enabled=self.device_event_enabled,
            )
            phase = "verify_authorized_rules"
            if not service.global_enabled():
                return {"status": "waiting_authorization", "runId": "", "anchor": None}
            service.validate_database_scope()
            for rule_id, snapshot in snapshots.items():
                row = service.get_rule(rule_id)
                if (row is None or int(row["version"]) != int(snapshot["version"])
                        or row["definition"] != snapshot["definition"] or not bool(row["enabled"])
                        or row["authorized_version"] != int(snapshot["version"])):
                    return {"status": "waiting_authorization", "runId": "", "anchor": None}
            ids = [str(row[0]) for row in store.connection.execute(
                "SELECT run_id FROM automation_runs ORDER BY rowid LIMIT 5001"
            ).fetchall()]
            if len(ids) > 5000:
                return {"status": "blocked_scope", "runId": "", "anchor": None}
            before = {
                "before_ids": ids,
                "before_run_count": len(ids),
                "before_event_count": int(store.connection.execute("SELECT COUNT(*) FROM automation_run_events").fetchone()[0]),
                "before_activity_count": int(store.connection.execute("SELECT COUNT(*) FROM automation_activities").fetchone()[0]),
                "before_schedule_state": {
                    str(row["rule_id"]): row["last_occurrence_key"]
                    for row in store.connection.execute(
                        "SELECT rule_id,last_occurrence_key FROM automation_schedule_state"
                    ).fetchall()
                },
                "snapshots": deepcopy(snapshots),
                "timezone_signature": timezone_signature,
            }
            anchor = deepcopy(before)
            phase = "inspect_existing_queue"
            queued = store.connection.execute(
                "SELECT run_id FROM automation_runs WHERE state='queued' ORDER BY rowid LIMIT 501"
            ).fetchall()
            if len(queued) > 500:
                return {"status": "blocked_scope", "runId": "", "anchor": anchor}
            if queued:
                # Existing manual/foreign work is left for its own confirmed path.
                if not self._all_queued_runs_are_approved_schedules(service, snapshots):
                    return {"status": "waiting_resource", "runId": "", "anchor": anchor}
            else:
                phase = "process_due_occurrences"
                service.process_due_schedules(float(now_epoch), float(activation))
            after_rows = store.connection.execute(
                "SELECT * FROM automation_runs ORDER BY rowid LIMIT 5001"
            ).fetchall()
            if len(after_rows) > 5000:
                return {"status": "unknown", "runId": "", "anchor": anchor}
            before_ids = set(ids)
            new_rows = [row for row in after_rows if str(row["run_id"]) not in before_ids]
            new_facts = []
            for row in new_rows:
                snapshot = snapshots.get(str(row["rule_id"]))
                if (snapshot is None or int(row["rule_version"]) != int(snapshot["version"])
                        or str(row["trigger_kind"]) != "schedule"
                        or str(row["action_type_v8"] or row["action_type"])
                        != snapshot["definition"]["action"]["type"]):
                    return {"status": "unknown", "runId": "", "anchor": anchor}
                new_facts.append({"run_id": str(row["run_id"]), "rule_id": str(row["rule_id"]),
                                  "version": int(row["rule_version"]), "definition": snapshot["definition"],
                                  "dedupe_key": str(row["dedupe_key"]), "state": str(row["state"])})
            anchor["new_facts"] = new_facts
            queue_rows = store.connection.execute(
                "SELECT * FROM automation_runs WHERE state='queued' ORDER BY rowid LIMIT 501"
            ).fetchall()
            if len(queue_rows) > 500:
                return {"status": "blocked_scope", "runId": "", "anchor": anchor}
            if queue_rows:
                row = queue_rows[0]
                snapshot = snapshots.get(str(row["rule_id"]))
                if snapshot is None or not self._all_queued_runs_are_approved_schedules(service, snapshots):
                    return {"status": "unknown", "runId": "", "anchor": anchor}
                occurrence_key = str(row["dedupe_key"])[len("schedule:"):]
                service.arm_scheduled_dispatch(
                    run_id=str(row["run_id"]), snapshot=snapshot, occurrence_key=occurrence_key,
                )
                phase = "claim_v1_scheduled_run"
                claimed = service.claim_next(now_epoch=float(now_epoch))
                if claimed is None:
                    service.disarm_dispatch()
                    service._armed_schedule = None
                    return {"status": "waiting_resource", "runId": str(row["run_id"]), "anchor": anchor}
                if str(claimed) != str(row["run_id"]):
                    return {"status": "unknown", "runId": str(claimed), "anchor": anchor}
                claimed_run_id = str(claimed)
                phase = "execute_v1_local_action"
                service.execute_action(str(claimed))
                phase = "verify_v1_run_facts"
                facts = service.read_run_facts(str(claimed), expected=snapshot)
                state = str(facts["run"]["state"])
                if facts.get("workflowRequestState"):
                    return {
                        "status": "unknown", "runId": str(claimed), "facts": facts,
                        "anchor": anchor, "workflow_run_id": str(facts.get("workflowRunId") or ""),
                    }
                if state in {"claimed", "running", "unknown"}:
                    keep_resources = bool(service._owned_run_ids)
                    return {"status": "unknown", "runId": str(claimed), "facts": facts,
                            "anchor": anchor, "keep_resources": keep_resources}
                return {"status": state, "runId": str(claimed), "facts": facts, "anchor": anchor}
            if new_facts:
                state = str(new_facts[-1]["state"])
                return {"status": state, "runId": str(new_facts[-1]["run_id"]), "anchor": anchor}
            return {"status": "waiting_time", "runId": "", "anchor": anchor}
        except Exception as exc:
            result = {"status": "unknown", "runId": claimed_run_id,
                      "diagnostic": type(exc).__name__,
                      "phase": phase, "anchor": anchor}
            if service is not None and service._owned_run_ids:
                keep_resources = True
                result["keep_resources"] = True
            return result
        finally:
            if store is not None and not keep_resources:
                try:
                    if service is not None and not service._owned_run_ids:
                        service.release_worker_after_shutdown()
                    store.close()
                except Exception:
                    result["status"] = "unknown"
                    result["resource_close_failed"] = True
            if keep_resources and service is not None and store is not None:
                result["recovery_resources"] = (service, store)

    @staticmethod
    def _all_queued_runs_are_approved_schedules(service, snapshots) -> bool:
        rows = service.store.connection.execute(
            "SELECT * FROM automation_runs WHERE state='queued' ORDER BY rowid LIMIT 501"
        ).fetchall()
        if len(rows) > 500:
            return False
        for row in rows:
            snapshot = snapshots.get(str(row["rule_id"]))
            if (snapshot is None or str(row["trigger_kind"]) != "schedule"
                    or int(row["rule_version"]) != int(snapshot["version"])
                    or str(row["action_type_v8"] or row["action_type"])
                    != snapshot["definition"]["action"]["type"]):
                return False
            try:
                evidence = json.loads(str(row["trigger_evidence_json"] or "{}"))
            except Exception:
                return False
            occurrence = str(row["dedupe_key"])[len("schedule:"):] if str(row["dedupe_key"]).startswith("schedule:") else ""
            if not occurrence or evidence.get("local_occurrence_key") != occurrence:
                return False
        return True

    def _apply_worker_result(self, result: dict[str, Any]) -> dict[str, Any]:
        if result.get("recovery_resources"):
            self._recovery_resources = result["recovery_resources"]
        if result.get("kind") == "device_event":
            return self._apply_device_event_result(result)
        code = str(result.get("status", "unknown"))
        run_id = str(result.get("runId", ""))
        if (code == "completed" and self.workflow_link_enabled
                and isinstance(result.get("facts"), dict)
                and result["facts"].get("workflowRunId")):
            code = "workflow_requested"
        if result.get("resource_close_failed"):
            code = "unknown"
        if code == "unknown":
            self._schedule_unresolved = {"anchor": deepcopy(result.get("anchor")),
                                         "result": {k: v for k, v in result.items() if k != "recovery_resources"}}
            self._listener_requested = False
            return self._set_schedule_status("unknown", "V1 运行结果或资源关闭未能核验；禁止重放，仅允许独立只读复核。", run_id)
        self._schedule_run_id = run_id or self._schedule_run_id
        recommended_poll = self._recommended_poll()
        if code == "workflow_requested" or (
                code in {"completed", "awaiting_confirmation", "failed", "missed", "skipped", "cancelled"}
                and recommended_poll is None):
            # V1 has no future occurrence (for example, a consumed once rule).
            # Stop the timer instead of retaining a needless idle poll.
            self._listener_requested = False
            self._next_schedule_poll_seconds = 60
        else:
            self._next_schedule_poll_seconds = 1 if code == "waiting_resource" else int(recommended_poll or 60)
        messages = {
            "completed": "V1 occurrence、运行事件与本地活动已独立回读；只确认本地记录动作。",
            "awaiting_confirmation": "V1 已创建待确认工作空间计划；尚未授权或启动工作空间。",
            "workflow_requested": "V1 occurrence 与唯一工作流请求已独立回读；工作流步骤、审批和最终结果仍在单独核验。",
            "failed": "V1 记录本地动作失败；没有自动重试。",
            "missed": "V1 按本机时间、停用时间及迟到宽限记录为错过；没有补执行。",
            "skipped": "V1 记录为跳过；没有执行动作。",
            "cancelled": "V1 记录为取消；没有显示为完成。",
            "waiting_resource": "V1 运行仍等待资源准入；不会显示为成功。",
            "waiting_time": "没有到期运行；下次时间由 V1 调度服务计算。",
        }
        return self._set_schedule_status(code, messages.get(code, self._STATUS_LABELS.get(code, "状态待核验。")), run_id)

    def _apply_device_event_result(self, result: dict[str, Any]) -> dict[str, Any]:
        code = str(result.get("status", "unknown"))
        run_id = str(result.get("runId", ""))
        if result.get("resource_close_failed"):
            code = "unknown"
        if code == "unknown":
            self._schedule_unresolved = {
                "operation": "device_event_result", "anchor": deepcopy(result.get("anchor")),
                "result": {key: value for key, value in result.items() if key != "recovery_resources"},
            }
            self._listener_requested = False
            return self._set_schedule_status(
                "unknown", "设备事件运行事实或资源关闭无法确认；禁止重放，仅允许独立只读核验。", run_id,
            )
        messages = {
            "completed": "V1 设备事件、运行事件与本地活动已独立回读；本次动作没有外部副作用。",
            "partial": "多条设备事件分别回读为不同结果；每条运行状态保留，没有合并为整体成功。",
            "awaiting_confirmation": "V1 已创建待确认工作空间计划；自动化未授权或启动工作空间。",
            "waiting_resource": "V1 请求等待资源准入；尚未报告动作成功。",
            "failed": "V1 记录本次设备事件动作失败；没有自动重试。",
            "skipped": "V1 将设备事件标记为跳过；没有执行动作。",
            "cancelled": "V1 将设备事件运行标记为取消。",
            "no_event": "V1 校验本次采样后没有匹配的已授权事件；没有创建运行。",
            "waiting_authorization": "自动化规则、总开关或会话授权已变化；本次事件没有派发。",
            "blocked_scope": "V1 数据超出安全核验上限；设备事件执行保持阻断。",
        }
        self._schedule_run_id = run_id or self._schedule_run_id
        if run_id:
            self._current_run_id = run_id
        self._schedule_status_code = code
        self._schedule_status = messages.get(code, self._STATUS_LABELS.get(code, "设备事件状态待核验。"))
        if code in {"completed", "awaiting_confirmation", "failed", "skipped", "cancelled"}:
            self._schedule_unresolved = None
            self.refresh_history()
        return {"status": code, "runId": run_id}

    def _recommended_poll(self) -> int | None:
        try:
            wait = self.service.scheduler_wait_seconds(float(self._clock()))
            return None if wait is None else max(1, min(60, int(wait)))
        except Exception:
            return 60

    def take_schedule_worker_result(self) -> dict[str, Any] | None:
        with self._worker_guard:
            if self._worker_active or self._worker_result is None:
                return None
            result, self._worker_result = self._worker_result, None
        thread = self._worker_thread
        if thread is not None:
            thread.join(timeout=0)
        self._worker_thread = None
        if result.get("status") == "timezone_changed":
            self._listener_requested = False
            return self._set_schedule_status("timezone_changed", "本机时区变化；停止旧监听并要求重新授权。")
        return self._apply_worker_result(result)

    def resume_schedule_listener(self) -> bool:
        if (self._closed or not self.schedule_execution_enabled or self.unresolved
                or not self._session_global_authorized or self._timezone_signature != local_timezone_signature()
                or not self._authorized_schedule_snapshots()):
            return False
        self._listener_requested = True
        self._schedule_status_code = "waiting_time"
        self._schedule_status = "V1 本机调度监听已恢复；关闭程序期间不会后台补执行。"
        return True

    def _expire_schedule_on_timezone_change(self) -> None:
        if self._timezone_signature is not None and self._timezone_signature != local_timezone_signature():
            self._listener_requested = False
            self._session_global_authorized = False
            self._session_rule_authorizations.clear()
            self._schedule_status_code = "timezone_changed"
            self._schedule_status = "本机时区已变化；旧规则确认失效，请重新确认总开关与每条规则。"

    def review_schedule_unknown_readonly(self) -> bool:
        unresolved = self._schedule_unresolved
        if unresolved is None or self._closed or self.schedule_worker_active:
            return False
        if unresolved.get("operation") == "device_event_result":
            return self._review_device_event_unknown(unresolved)
        if unresolved.get("operation") == "startup_active_runs":
            try:
                rows = self._manual_active_rows()
            except Exception:
                return False
            if rows:
                self._schedule_status = "上次活动运行仍未终结；UNKNOWN 保持锁定。"
                return False
            self._schedule_unresolved = None
            self._schedule_status_code = "waiting_authorization"
            self._schedule_status = "独立只读核验确认没有未终结运行；本次会话仍需重新授权。"
            return True
        anchor = unresolved.get("anchor")
        if not isinstance(anchor, dict):
            self._schedule_status = "缺少原操作只读锚点；UNKNOWN 保持锁定。"
            return False
        try:
            path = self._database_path.resolve(strict=True)
            connection = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=0.5)
            connection.row_factory = sqlite3.Row
            try:
                connection.execute("BEGIN")
                rows = connection.execute("SELECT * FROM automation_runs ORDER BY rowid LIMIT 5001").fetchall()
                if len(rows) > 5000:
                    raise RuntimeError("只读候选超出上限")
                before_ids = set(anchor["before_ids"])
                new_rows = [row for row in rows if str(row["run_id"]) not in before_ids]
                if not new_rows:
                    counts = (
                        len(rows), int(connection.execute("SELECT COUNT(*) FROM automation_run_events").fetchone()[0]),
                        int(connection.execute("SELECT COUNT(*) FROM automation_activities").fetchone()[0]),
                    )
                    expected_counts = (anchor["before_run_count"], anchor["before_event_count"], anchor["before_activity_count"])
                    schedule_state = {
                        str(row["rule_id"]): row["last_occurrence_key"]
                        for row in connection.execute(
                            "SELECT rule_id,last_occurrence_key FROM automation_schedule_state"
                        ).fetchall()
                    }
                    if counts != expected_counts or schedule_state != anchor.get("before_schedule_state", {}):
                        raise RuntimeError("写入后数据库事实已变化")
                    self._schedule_unresolved = None
                    self._schedule_status_code = "waiting_time"
                    self._schedule_status = "只读事实确认没有创建运行；没有重试。"
                    self._listener_requested = bool(self.schedule_execution_enabled and self._authorized_schedule_snapshots())
                    return True
                # Recover only one newly committed run that maps to one
                # authorized full rule snapshot. Never guess among candidates.
                if len(new_rows) != 1 or len(rows) != int(anchor["before_run_count"]) + 1:
                    raise RuntimeError("新增运行不是唯一且连续的原操作结果")
                candidate = new_rows[0]
                snapshot = anchor.get("snapshots", {}).get(str(candidate["rule_id"]))
                if (snapshot is None
                        or int(candidate["rule_version"]) != int(snapshot["version"])
                        or str(candidate["trigger_kind"]) != "schedule"
                        or str(candidate["action_type_v8"] or candidate["action_type"])
                        != snapshot["definition"]["action"]["type"]):
                    raise RuntimeError("运行身份与授权快照不符")
                run_id = str(candidate["run_id"])
                state = str(candidate["state"])
                facts = self.service.read_run_facts(run_id, expected=snapshot)
                occurrence = str(facts["occurrenceKey"])
                if (str(candidate["dedupe_key"]) != "schedule:" + occurrence
                        or int(connection.execute(
                            "SELECT COUNT(*) FROM automation_run_events"
                        ).fetchone()[0]) - int(anchor["before_event_count"]) != len(facts["events"])
                        or int(connection.execute(
                            "SELECT COUNT(*) FROM automation_activities"
                        ).fetchone()[0]) - int(anchor["before_activity_count"])
                        != int(facts["activity"] is not None)):
                    raise RuntimeError("事件、活动与唯一 occurrence 事实不一致")
                request_state = str(facts.get("workflowRequestState", ""))
                if request_state == "queued":
                    self._schedule_status = (
                        "只读核验发现唯一已提交的工作流请求，但自动化响应丢失；请求仍排队，"
                        "UNKNOWN 锁定且禁止重放。请在工作流中心显式取消该未执行请求后再复核。"
                    )
                    self._schedule_run_id = run_id
                    self._current_run_id = run_id
                    return False
                if request_state == "cancelled":
                    if state != "failed":
                        raise RuntimeError("已取消的孤立工作流与自动化运行状态不一致")
                    self._schedule_unresolved = None
                    self._schedule_run_id = run_id
                    self._current_run_id = run_id
                    self._schedule_status_code = "failed"
                    self._schedule_status = (
                        "只读事实确认自动化请求失败，唯一关联的排队工作流已由用户取消，"
                        "所有步骤均未执行；没有重放。"
                    )
                    return True
                if request_state:
                    self._schedule_status = "关联工作流仍处于未知或活动状态；UNKNOWN 与关闭保护继续保留。"
                    self._schedule_run_id = run_id
                    self._current_run_id = run_id
                    return False
                trigger = snapshot["definition"]["trigger"]
                if trigger["schedule_kind"] == "once":
                    expected_occurrence = "once:" + trigger["local_datetime"]
                    due_epoch = self.service._once_occurrence(trigger)[1]
                else:
                    from datetime import date, datetime
                    from datetime import time as wall_time
                    try:
                        occurrence_day = date.fromisoformat(occurrence)
                    except ValueError as exc:
                        raise RuntimeError("周期性 occurrence 日期无效") from exc
                    weekdays = set(trigger.get("weekdays", []))
                    if trigger["schedule_kind"] == "weekly" and occurrence_day.weekday() not in weekdays:
                        raise RuntimeError("weekly occurrence 不属于已确认的星期")
                    scheduled_local = datetime.combine(
                        occurrence_day, wall_time.fromisoformat(trigger["local_time"]),
                    )
                    due_epoch = _local_epoch(scheduled_local)
                    expected_occurrence = occurrence
                schedule_state_row = connection.execute(
                    "SELECT last_occurrence_key FROM automation_schedule_state WHERE rule_id=?",
                    (str(candidate["rule_id"]),),
                ).fetchone()
                evidence = json.loads(str(candidate["trigger_evidence_json"] or "{}"))
                if (occurrence != expected_occurrence or schedule_state_row is None
                        or str(schedule_state_row["last_occurrence_key"]) != occurrence
                        or evidence.get("local_occurrence_key") != occurrence
                        or ((state == "queued") != (due_epoch is not None))):
                    raise RuntimeError("计划定义、V1 日程去重与运行 occurrence 不一致")
                if state in {"claimed", "running", "unknown"}:
                    self._schedule_status = "只读事实显示运行仍活动；UNKNOWN 与资源保护继续保留。"
                    self._schedule_run_id = run_id
                    return False
                if state not in {"queued", "completed", "failed", "skipped", "cancelled", "missed"}:
                    raise RuntimeError("未知 V1 终态")
                self._schedule_unresolved = None
                self._schedule_run_id = run_id
                self._current_run_id = run_id
                self._schedule_status_code = "waiting_resource" if state == "queued" else state
                self._schedule_status = "只读核验唯一匹配原 occurrence；没有重复创建或执行。"
                if state == "queued":
                    self._listener_requested = bool(self.schedule_execution_enabled and self._authorized_schedule_snapshots())
                resources = self._recovery_resources
                if resources and state not in {"queued", "claimed", "running", "unknown"}:
                    worker_service, worker_store = resources
                    worker_service.release_worker_after_shutdown()
                    worker_store.close()
                    self._recovery_resources = None
                return True
            finally:
                connection.rollback()
                connection.close()
        except Exception:
            self._schedule_status = "独立只读复核仍不能唯一证明原运行；写入锁继续保留。"
            return False

    def _review_device_event_unknown(self, unresolved: dict[str, Any]) -> bool:
        anchor = unresolved.get("anchor")
        if not isinstance(anchor, dict) or anchor.get("kind") != "device_event":
            self._schedule_status = "设备事件 UNKNOWN 缺少原操作事实锚点；保持锁定。"
            return False
        connection = None
        try:
            path = self._database_path.resolve(strict=True)
            connection = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=0.5)
            connection.row_factory = sqlite3.Row
            connection.execute("BEGIN")
            rows = connection.execute("SELECT * FROM automation_runs ORDER BY rowid LIMIT 5001").fetchall()
            if len(rows) > 5000:
                raise RuntimeError("设备事件只读候选超过上限")
            before_ids = set(str(item) for item in anchor.get("before_ids", []))
            new_rows = [row for row in rows if str(row["run_id"]) not in before_ids]
            event_count = int(connection.execute("SELECT COUNT(*) FROM automation_run_events").fetchone()[0])
            activity_count = int(connection.execute("SELECT COUNT(*) FROM automation_activities").fetchone()[0])
            if not new_rows:
                if (len(rows) != int(anchor.get("before_run_count", -1))
                        or event_count != int(anchor.get("before_event_count", -1))
                        or activity_count != int(anchor.get("before_activity_count", -1))):
                    raise RuntimeError("无新增设备事件运行但数据库计数已经变化")
                self._schedule_unresolved = None
                self._schedule_status_code = "waiting_authorization"
                self._schedule_status = "只读事实确认设备事件请求没有创建运行；没有重试。"
                return True
            if len(new_rows) > 100 or len(new_rows) != len({str(row["run_id"]) for row in new_rows}):
                raise RuntimeError("设备事件候选重复或超出上限")
            snapshots = anchor.get("snapshots", {})
            expected_runs = []
            expected_states = []
            expected_event_count = 0
            expected_activity_count = 0
            for row in new_rows:
                rule_id = str(row["rule_id"])
                snapshot = snapshots.get(rule_id)
                evidence = json.loads(str(row["trigger_evidence_json"] or "{}"))
                if (snapshot is None or str(row["trigger_kind"]) != "device_event"
                        or int(row["rule_version"]) != int(snapshot["version"])
                        or snapshot["definition"].get("trigger", {}).get("type") != "device_event"
                        or snapshot["definition"].get("trigger", {}).get("event") != evidence.get("event")
                        or str(row["dedupe_key"]).strip() != str(row["dedupe_key"])
                        or not str(row["dedupe_key"]).startswith("device:")
                        or str(row["action_type_v8"] or row["action_type"])
                        != snapshot["definition"].get("action", {}).get("type")):
                    raise RuntimeError("新运行不符合当次设备事件授权快照")
                expected = {"run_id": str(row["run_id"]), "rule_id": rule_id,
                            "version": int(row["rule_version"]), "definition": snapshot["definition"],
                            "evidence": evidence, "dedupe_key": str(row["dedupe_key"])}
                facts = self._read_device_event_result(expected)
                state = str(facts["run"]["state"])
                if state in {"queued", "claimed", "running", "unknown"}:
                    self._schedule_run_id = expected["run_id"]
                    self._current_run_id = expected["run_id"]
                    self._schedule_status = "只读事实显示设备事件仍活动或排队；UNKNOWN 锁定，没有重放。"
                    return False
                expected_runs.append(expected["run_id"])
                expected_states.append(state)
                expected_event_count += len(facts["events"])
                expected_activity_count += int(facts["activity"] is not None)
            actual_event_delta = event_count - int(anchor.get("before_event_count", event_count))
            actual_activity_delta = activity_count - int(anchor.get("before_activity_count", activity_count))
            if (len(rows) != int(anchor.get("before_run_count", -1)) + len(new_rows)
                    or actual_event_delta != expected_event_count
                    or actual_activity_delta != expected_activity_count):
                raise RuntimeError("设备事件运行、事件和活动增量不一致")
            self._schedule_run_id = expected_runs[-1]
            self._current_run_id = expected_runs[-1]
            self._schedule_unresolved = None
            unique_states = set(expected_states)
            state = next(iter(unique_states)) if len(unique_states) == 1 else "partial"
            self._schedule_status_code = state
            self._schedule_status = (
                "独立只读事实唯一匹配设备事件运行、逐项状态和动作结果；没有重试或重放。"
                if state != "partial" else
                "独立只读事实显示多条设备事件运行结果不同；逐条状态保留，没有重试或重放。"
            )
            self.refresh_history()
            return True
        except Exception:
            self._schedule_status = "独立只读复核仍不能唯一证明设备事件结果；UNKNOWN 与关闭保护继续保留。"
            return False
        finally:
            if connection is not None:
                try:
                    connection.rollback()
                finally:
                    connection.close()

    def review_unresolved(self) -> bool:
        """Route schedule and inherited manual/config UNKNOWN through their owners."""
        if self._schedule_unresolved is not None:
            return self.review_schedule_unknown_readonly()
        return super().review_unresolved()

    def prepare_close(self) -> bool:
        if self._closed:
            return True
        if self.schedule_worker_active:
            self._schedule_status = "V1 调度线程仍在运行；关闭被阻止，持久数据库保持打开。"
            return False
        if self._recovery_resources is not None:
            self._schedule_status = "存在未核验运行或 worker 资源；关闭被阻止。"
            return False
        if self._schedule_unresolved is not None:
            # A previous session's UNKNOWN is durable evidence, not a live worker.
            # Never clear the block or infer a terminal outcome from a display state.
            pending = self._schedule_unresolved
            ids = pending.get("active_ids")
            if pending.get("operation") in {None, "device_event_result"}:
                result = pending.get("result")
                if (isinstance(result, dict) and result.get("status") == "unknown"
                        and not result.get("resource_close_failed")
                        and isinstance(result.get("runId"), str) and result["runId"]):
                    ids = [result["runId"]]
            known_unknown = (pending.get("operation") == "startup_active_runs"
                             or (isinstance(pending.get("result"), dict)
                                 and pending["result"].get("status") == "unknown"
                                 and not pending["result"].get("resource_close_failed")))
            stopped = False
            if (known_unknown and isinstance(ids, list) and ids and len(ids) <= 500
                    and all(isinstance(run_id, str) and run_id for run_id in ids)
                    and len(set(ids)) == len(ids)
                    and not (self._worker_thread and self._worker_thread.is_alive())):
                from .shutdown_evidence import persisted_unknown_only
                try:
                    with self._readonly_connection() as connection:
                        if persisted_unknown_only(connection, "automation"):
                            unknown_ids = {str(row[0]) for row in connection.execute(
                                "SELECT run_id FROM automation_runs WHERE state='unknown'")}
                            stopped = set(ids).issubset(unknown_ids)
                except (OSError, sqlite3.Error):
                    stopped = False
            if not stopped:
                self._schedule_status = "存在未核验运行或 worker 资源；关闭被阻止。"
                return False
        if not super().prepare_close():
            return False
        self._listener_requested = False
        return True

    def close(self) -> bool:
        if self._closed:
            return True
        self._listener_requested = False
        if not self.prepare_close():
            return False
        thread = self._worker_thread
        if thread is not None:
            thread.join(timeout=0.2)
            if thread.is_alive():
                self._schedule_status = "调度线程尚未退出；持久化资源保持打开。"
                return False
        return super().close()
