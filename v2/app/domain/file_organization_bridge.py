"""Qt-facing adapter for controlled V2 file-organization services.

The ordinary application does not construct or register this bridge in this
candidate. Its default state is disconnected and execution-disabled.
"""
from __future__ import annotations

import json
import sqlite3
from typing import Any, Mapping

from PySide6.QtCore import QObject, Property, Signal, Slot

from .file_organization_executor import FileOrganizationExecutionError, FileOrganizationExecutor, source_retention_facts
from .file_organization_permissions import FileOrganizationAuthorizationError
from .file_organization_plan import FileOrganizationPlanner, FileOrganizationPlanError
from .file_organization_windows import FileOrganizationWindowsError


_PLAN_STATE = {
    "planned": "待首次复核",
    "reviewed": "已复核，等待最终确认",
    "ready": "已确认，等待执行",
    "running": "正在逐项处理",
    "cancel_requested": "已请求停止后续项目",
    "succeeded": "已完成",
    "partial": "部分完成或仍有项目未处理",
    "failed": "确认未留下文件结果",
    "cancelled": "已取消，文件未改变",
    "invalidated": "规划已失效，请重新核对",
    "unknown": "结果尚未确认，已停止后续操作",
    "needs_manual": "需要人工核验，不会自动继续",
    "archived_unresolved": "未决记录已人工归档，文件结果仍未确认",
}
_ITEM_STATE = {
    "planned": "待处理",
    "skipped_conflict": "冲突或不安全，已跳过",
    "skipped_by_user": "未纳入本次操作",
    "not_attempted": "未开始",
    "running": "处理中",
    "succeeded_move": "已移至目标位置",
    "succeeded_copy_source_retained": "已复制，原文件保留",
    "failed_no_effect": "失败，确认没有留下文件结果",
    "unknown": "结果尚未确认",
    "needs_manual": "需要人工核验",
}


class FileOrganizationBridge(QObject):
    changed = Signal()

    def __init__(self, planner: FileOrganizationPlanner | None = None,
                 executor: FileOrganizationExecutor | None = None,
                 search_adapter: object | None = None,
                 parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._planner = planner
        self._executor = executor
        self._search_adapter = search_adapter
        self._status_code = "unavailable"
        self._status = "文件整理服务尚未接入此会话；未操作文件。"
        self._last_plan_id = ""
        self._tickets: dict[str, str] = {}
        self._last_result: dict[str, Any] = {}
        if planner is not None and executor is not None:
            if planner.store is not executor.store:
                raise ValueError("planner and executor must share the same sidecar store")
            self._status_code = "ready" if executor.enabled else "disabled"
            self._status = executor.status

    @Property(bool, notify=changed)
    def connected(self) -> bool:
        return self._planner is not None and self._executor is not None

    @Property(bool, notify=changed)
    def executionEnabled(self) -> bool:
        return bool(self._executor is not None and self._executor.enabled)

    @Property(bool, notify=changed)
    def busy(self) -> bool:
        return bool(self._executor is not None and self._executor.active_count > 0)

    @Property(str, notify=changed)
    def statusCode(self) -> str:
        return self._status_code

    @Property(str, notify=changed)
    def statusText(self) -> str:
        if self._executor is not None and self._executor.latched:
            return self._executor.status
        return self._status

    @Property(str, notify=changed)
    def lastPlanId(self) -> str:
        return self._last_plan_id

    @Property("QVariantMap", notify=changed)
    def lastResult(self) -> dict[str, Any]:
        return dict(self._last_result)

    @Slot(result="QVariantList")
    def inspectRecovery(self) -> list[dict[str, Any]]:
        if self._executor is None:
            return [{"outcome": "unreadable", "status": "文件整理执行记录服务未接入；无法核实恢复状态。",
                     "automaticResume": False}]
        try:
            result = list(self._executor.inspect_incomplete_readonly())
            self._status_code = "recovery_review_required" if result else self._status_code
            if result:
                self._status = "发现尚待人工核验的整理记录；没有恢复执行或修改文件。"
                self.changed.emit()
            return result
        except (FileOrganizationExecutionError, PermissionError, OSError, RuntimeError, sqlite3.Error) as exc:
            self._status_code = "recovery_unreadable"
            self._status = self._safe_error(exc)
            self.changed.emit()
            return [{"outcome": "unreadable", "status": self._status, "automaticResume": False}]

    @Slot(str, str, str, bool, result="QVariantMap")
    def confirmRecoveryReview(self, planId: str, decision: str, evidenceSha256: str,
                              userConfirmed: bool) -> dict[str, Any]:
        if self._executor is None:
            return self._error("service_unavailable", "文件整理复核服务未接入；没有写入复核记录。")
        try:
            result = self._executor.confirm_recovery_review(
                planId, decision, evidenceSha256, user_confirmed=userConfirmed
            )
            if decision == "maintain_block":
                self._status_code = "recovery_review_recorded"
                self._status = "已记录本次人工观察；待核验状态仍保持锁定。"
            elif result["profile_blocked"]:
                self._status_code = "recovery_review_required"
                self._status = "已记录人工确认事实；档案仍有待核验操作，执行保持锁定。"
            else:
                self._status_code = "recovery_facts_accepted"
                self._status = "已按人工确认的只读事实收敛记录；没有自动执行或补偿文件操作。"
            self.changed.emit()
            return {"ok": True, **result, "status": self._status}
        except (FileOrganizationExecutionError, PermissionError, OSError, RuntimeError, sqlite3.Error) as exc:
            return self._error("recovery_review_rejected", self._safe_error(exc))

    @Slot(str, str, result="QVariantMap")
    def preparePlan(self, sourceGrantId: str, destinationGrantId: str) -> dict[str, Any]:
        if not self._ready_for_planning():
            return self._error("service_unavailable", self._status)
        try:
            plan = self._planner.prepare_from_search(
                self._search_adapter, sourceGrantId, destinationGrantId
            )
            self._last_plan_id = plan.plan_id
            self._status_code = plan.state
            self._status = plan.status
            result = {"ok": True, "planId": plan.plan_id, "state": plan.state,
                      "status": plan.status, "expiresAtUtc": plan.expires_at_utc,
                      "itemCount": plan.item_count}
            self.changed.emit()
            return result
        except (FileOrganizationPlanError, PermissionError, OSError, RuntimeError) as exc:
            return self._error("plan_rejected", self._safe_error(exc))

    @Slot(str, result="QVariantMap")
    def readPlan(self, planId: str) -> dict[str, Any]:
        if self._planner is None:
            return self._error("service_unavailable", self._status)
        try:
            plan, rows = self._planner._load_plan(planId)
            audits = self._planner.store.query(
                "SELECT item_id,decision,details_json FROM organize_audit "
                "WHERE plan_id=? AND action='operation_finished' ORDER BY audit_id DESC", (planId,))
            latest = {}
            for audit in audits:
                latest.setdefault(str(audit["item_id"]), audit)
            items = []
            for row in rows:
                try:
                    source_parts = json.loads(str(row["source_relative_parts_json"]))
                    target_parts = json.loads(str(row["target_relative_parts_json"]))
                    if not isinstance(source_parts, list) or not isinstance(target_parts, list):
                        raise ValueError
                except (TypeError, ValueError, json.JSONDecodeError):
                    return self._error("unknown", "规划记录无法完整读取；请停止操作并联系支持人员。")
                audit = latest.get(str(row["item_id"]))
                facts = {}
                if audit is not None and audit["decision"] == row["state"]:
                    try:
                        parsed = json.loads(audit["details_json"])
                        if isinstance(parsed, dict):
                            # Legacy UNKNOWN false never proves source removal.
                            facts = parsed
                    except (TypeError, ValueError):
                        pass
                # Old failed rows did not carry proof that the source was checked.
                if row["state"] == "failed_no_effect" and "source_retention_status" not in facts:
                    facts = {}
                retention = source_retention_facts(str(row["state"]), facts)
                expected = retention["source_retention_status"]
                if "source_retention_status" in facts and facts["source_retention_status"] != expected:
                    retention = source_retention_facts("unknown", {})
                retention_text = {
                    "confirmed_retained": "已确认保留原文件",
                    "confirmed_not_retained": "已移至目标位置（原位置已移除）",
                    "unknown": "原文件状态尚未确认，请人工核对（软件不会自动重试或删改）",
                }[retention["source_retention_status"]]
                items.append({
                    "sourceRetained": retention["source_retained"],
                    "sourceRetentionStatus": retention["source_retention_status"],
                    "sourceRetentionText": retention_text,
                    "itemId": str(row["item_id"]), "ordinal": int(row["ordinal"]),
                    "sourceName": source_parts[-1] if source_parts else "",
                    "targetName": target_parts[-1] if target_parts else "",
                    "targetCategory": target_parts[0] if len(target_parts) > 1 else "",
                    "state": str(row["state"]),
                    "stateText": (_ITEM_STATE.get(str(row["state"]), "状态未知；已停止操作")
                                  + (" · " + retention_text if row["state"] in {
                                      "succeeded_move", "succeeded_copy_source_retained", "failed_no_effect",
                                      "unknown", "needs_manual"} else "")),
                    "operationMode": str(row["operation_mode"]),
                    "operationText": ("移至目标位置" if row["operation_mode"] == "same_volume_move"
                                      else "复制到目标位置，原文件保留"),
                    "bytes": int(row["source_size_bytes"]),
                    "phase": str(row["phase"]),
                })
            result = {"ok": True, "planId": planId, "state": str(plan["state"]),
                      "stateText": _PLAN_STATE.get(str(plan["state"]), "状态未知；已停止操作"),
                      "expiresAtUtc": str(plan["expires_at_utc"]),
                      "items": items,
                      "status": str(plan["terminal_detail_safe"] or _PLAN_STATE.get(str(plan["state"]), "状态未知"))}
            if any(item["state"] in {"unknown", "needs_manual"} for item in items):
                result["stateText"] = "结果尚未确认，已停止后续操作"
                result["status"] = result["stateText"]
            return result
        except (FileOrganizationPlanError, PermissionError, OSError, RuntimeError, sqlite3.Error) as exc:
            return self._error("plan_unavailable", self._safe_error(exc))

    @Slot(str, bool, result="QVariantMap")
    def reviewPlan(self, planId: str, userConfirmed: bool) -> dict[str, Any]:
        if not self._ready_for_planning():
            return self._error("service_unavailable", self._status)
        try:
            result = self._planner.review_plan(planId, user_confirmed=userConfirmed)
            self._status_code = "reviewed"
            self._status = str(result.get("status", "已复核此版规划；尚未操作文件。"))
            self.changed.emit()
            return {"ok": True, **result}
        except (FileOrganizationPlanError, PermissionError, OSError, RuntimeError) as exc:
            return self._error("review_rejected", self._safe_error(exc))

    @Slot(str, bool, result="QVariantMap")
    def prepareFinalConfirmation(self, planId: str, userConfirmed: bool) -> dict[str, Any]:
        if not self._ready_for_planning() or not self._executor.enabled:
            return self._error("execution_disabled", "当前会话未获准执行文件操作；没有签发执行票据。")
        try:
            ticket = self._planner.prepare_final_ticket(planId, user_confirmed=userConfirmed)
            self._tickets[planId] = ticket
            self._last_plan_id = planId
            self._status_code = "ready"
            self._status = "已确认此版规划；等待最后一次明确执行确认。"
            self.changed.emit()
            return {"ok": True, "planId": planId, "state": "ready",
                    "status": self._status, "automaticExecution": False}
        except (FileOrganizationPlanError, PermissionError, OSError, RuntimeError) as exc:
            return self._error("final_confirmation_rejected", self._safe_error(exc))

    @Slot(str, bool, result="QVariantMap")
    def executePlan(self, planId: str, userConfirmed: bool) -> dict[str, Any]:
        if self._executor is None or not self._executor.enabled:
            return self._error("execution_disabled", "正式产品当前未开放文件整理执行；没有操作文件。")
        ticket = self._tickets.get(planId)
        if not ticket:
            return self._error("ticket_missing", "最终确认票据不存在或已消费；没有操作文件。")
        try:
            receipt = self._executor.execute(planId, ticket, user_confirmed=userConfirmed)
            self._tickets.pop(planId, None)
            self._status_code = receipt.state
            self._status = receipt.status
            self._last_result = {
                "planId": receipt.plan_id, "state": receipt.state,
                "completedItems": receipt.completed_items, "failedItems": receipt.failed_items,
                "notAttemptedItems": receipt.not_attempted_items, "status": receipt.status,
            }
            self.changed.emit()
            return {"ok": receipt.state in {"succeeded", "partial"}, **self._last_result}
        except (FileOrganizationExecutionError, PermissionError, OSError, RuntimeError) as exc:
            self._tickets.pop(planId, None)
            return self._error("execution_stopped", self._safe_error(exc))

    @Slot(str, bool, result="QVariantMap")
    def cancelPlan(self, planId: str, userConfirmed: bool) -> dict[str, Any]:
        if self._planner is None:
            return self._error("service_unavailable", self._status)
        try:
            active = self._executor.request_cancel(planId, user_confirmed=userConfirmed) if self._executor else False
            changed = self._planner.cancel_plan(planId, user_confirmed=userConfirmed) if not active else True
            if changed:
                self._tickets.pop(planId, None)
            self._status_code = "cancel_requested" if active else "cancelled"
            self._status = "已请求停止后续项目；已确认的文件操作不会自动回滚。" if active else "规划已取消；文件未改变。"
            self.changed.emit()
            return {"ok": changed, "activeExecution": active, "status": self._status}
        except (FileOrganizationPlanError, PermissionError, OSError, RuntimeError) as exc:
            return self._error("cancel_rejected", self._safe_error(exc))

    @Slot(result=bool)
    def prepareClose(self) -> bool:
        if self.busy:
            self._status_code = "close_blocked"
            self._status = "文件整理仍在处理；请等待结果确认后再关闭。"
            self.changed.emit()
            return False
        if self._executor is not None and self._executor.latched:
            # Closing the application is required to clear only the process
            # latch; this does not resolve the persisted plan or grant execution.
            self._status_code = "execution_locked_until_exit"
            self._status = self._executor.status
            self.changed.emit()
        return True

    def _ready_for_planning(self) -> bool:
        return self._planner is not None and self._search_adapter is not None

    @staticmethod
    def _safe_error(exc: BaseException) -> str:
        if isinstance(exc, FileOrganizationPlanError):
            return str(exc)
        if isinstance(exc, FileOrganizationExecutionError):
            return str(exc)
        if isinstance(exc, FileOrganizationAuthorizationError):
            return str(exc)
        if isinstance(exc, FileOrganizationWindowsError):
            return str(exc)
        # Never expose raw native paths, traces, or arbitrary exception text.
        return "操作未能安全完成；文件状态请按规划记录复核。"

    def _error(self, code: str, text: str) -> dict[str, Any]:
        self._status_code = code
        self._status = text
        self.changed.emit()
        return {"ok": False, "state": code, "status": text}
