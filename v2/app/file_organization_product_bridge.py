"""Product composition boundary for explicitly confirmed file organization."""
from __future__ import annotations

import ntpath
import os
import secrets
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any

from PySide6.QtCore import QObject, Property, Signal, Slot

from domain.file_organization_bridge import FileOrganizationBridge
from domain.file_organization_permissions import FileOrganizationPermissions
from domain.file_organization_plan import FileOrganizationPlanner
from domain.file_organization_store import FileOrganizationStore
from domain.file_organization_executor import FileOrganizationExecutor, FileOrganizationExecutionError
from domain.file_organization_windows import WindowsFileSystem


_ROLE_LABELS = {
    FileOrganizationPermissions.SOURCE: "整理来源",
    FileOrganizationPermissions.DESTINATION: "整理目标",
}

_RECOVERY_BLOCK_REASONS = {
    "规划缺少项目记录，无法核验；请保留记录，继续阻止执行并联系支持。":
        ("empty_plan", "记录缺少可核对的文件项，执行仍被阻止。请保留现场，人工检查目录并联系支持。"),
    "历史执行进程身份记录缺失":
        ("owner_missing", "缺少原执行进程身份记录，执行仍被阻止。请确认旧实例已关闭，人工检查并保留目录现场。"),
    "计划仍在处理": ("plan_active", "本次整理仍在处理或安全锁存已触发。请等待处理结束后重新检查。"),
    "无法确认原执行进程已退出":
        ("owner_unconfirmed", "无法确认原执行进程已退出，执行仍被阻止。请确认旧实例已关闭并保留现场。"),
    "需要明确授予一次只读恢复审查许可":
        ("consent_required", "需要单独确认一次只读核查；执行仍被阻止。"),
    "恢复审查许可已失效": ("consent_expired", "核查许可已失效，请重新申请只读核查。"),
    "恢复审查目录身份不一致": ("identity_changed", "目录身份与历史记录不一致，请保留现场并人工检查。"),
    "原执行进程状态已变化": ("owner_unconfirmed", "原执行进程状态已变化，执行仍被阻止。请保留现场并重新核查。"),
}

_RECOVERY_PLAN_STATE_LABELS = {
    "running": "操作过程中断，结果待核验",
    "cancel_requested": "已请求取消，结果待核验",
    "unknown": "结果尚未确认",
    "needs_manual": "需要人工处理",
    "planned": "尚未执行",
    "reviewed": "已完成只读复核",
    "ready": "等待最终确认",
    "succeeded": "已完成",
    "partial": "部分结果待核验",
    "failed": "已记录失败",
    "cancelled": "已取消",
    "invalidated": "规划已失效",
    "archived_unresolved": "未决记录已人工归档，文件结果仍未确认",
}

_RECOVERY_OUTCOME_LABELS = {
    "observed_no_effect": "只读核验未发现已记录的文件变化",
    "observed_source_and_target": "来源与目标均存在，需核验实际结果",
    "observed_target_only": "仅观察到目标，需核验实际结果",
    "observed_temp_only": "观察到临时对象，需人工核验",
    "temp_cleanup_confirmed": "审计确认本次临时对象已清理",
    "identity_changed": "文件身份发生变化，无法确认结果",
    "access_denied": "授权或目录身份无法核实",
    "unreadable": "恢复记录或目录事实无法读取",
    "ambiguous": "观察结果不明确，需人工核验",
}

_SAFE_PRODUCT_REJECTIONS = frozenset({
    "目录范围与当前登记状态不一致；请刷新后重新确认",
    "文件整理权限服务未接入",
    "确认期间目录或身份已变化；没有授予权限",
    "当前会话没有可用的持久化目录授权服务",
    "请先选择已登记的本机目录",
    "所选目录已停用或需要重新核验",
    "所选目录已停用",
    "整理来源必须具有独立有效的文件搜索授权",
    "整理目标必须是已经登记并核验的本机目录",
    "目录对象身份与登记记录不一致；没有授予权限",
})


def _identity_matches(directory_identity: object, native_identity: object) -> bool:
    """Compare the full legacy device/inode identity with the native 64/128-bit identity."""
    device = getattr(directory_identity, "device", None)
    inode = getattr(directory_identity, "inode", None)
    volume = getattr(native_identity, "volume_serial_hex", None)
    file_id = getattr(native_identity, "file_id_hex", None)
    if (type(device) is not int or device < 0 or device >= 1 << 64
            or type(inode) is not int or inode < 0 or inode >= 1 << 128):
        return False
    try:
        return (f"{device:016x}" == str(volume).casefold()
                and inode.to_bytes(16, "little", signed=False).hex() == str(file_id).casefold())
    except (OverflowError, ValueError):
        return False


class FileOrganizationProductBridge(QObject):
    """Qt bridge for explicit grants, reviews and session-scoped execution."""

    changed = Signal()
    executionFinished = Signal(str, object, object)

    def __init__(self, planner: FileOrganizationPlanner | None = None,
                 executor: FileOrganizationExecutor | None = None,
                 search_adapter: object | None = None,
                 *, store: FileOrganizationStore | None = None,
                 permissions: FileOrganizationPermissions | None = None,
                 filesystem: WindowsFileSystem | None = None,
                 directory_registry: object | None = None, activation_key=None,
                 parent=None) -> None:
        super().__init__(parent)
        self._core = FileOrganizationBridge(planner, executor, search_adapter)
        self._core.changed.connect(self.changed.emit)
        self._planner = planner
        self._executor = executor
        self._search_adapter = search_adapter
        self._store = store
        self._permissions = permissions
        self._filesystem = filesystem
        self._directory_registry = directory_registry
        self._activation_key = activation_key
        self._activation_challenge = None
        self._execution_worker = None
        self._execution_plan = ""
        self.executionFinished.connect(self._finish_execution)
        self._pending_grant: dict[str, Any] | None = None
        self._current_plan: dict[str, Any] = {}
        self._recovery: list[dict[str, Any]] = []
        self._store_closed = store is None
        self._search_notifier = None
        self._search_notifier_signal = None
        self._can_request_directory_grant = False
        if executor is not None and executor.enabled:
            raise ValueError("product file organization execution must remain disabled")

    @property
    def _status_code(self) -> str:
        return self._core._status_code

    @_status_code.setter
    def _status_code(self, value: str) -> None:
        self._core._status_code = value

    @property
    def _status(self) -> str:
        return self._core._status

    @_status.setter
    def _status(self, value: str) -> None:
        self._core._status = value

    @property
    def _last_plan_id(self) -> str:
        return self._core._last_plan_id

    @_last_plan_id.setter
    def _last_plan_id(self, value: str) -> None:
        self._core._last_plan_id = value

    @property
    def _tickets(self) -> dict[str, str]:
        return self._core._tickets

    @Property(bool, notify=changed)
    def serviceAvailable(self) -> bool:
        return self.connected and self._store is not None and not self._store_closed

    @Property(bool, notify=changed)
    def connected(self) -> bool:
        return self._core.connected

    @Property(bool, notify=changed)
    def executionEnabled(self) -> bool:
        return self._core.executionEnabled

    @Property(bool, notify=changed)
    def executionActivationAvailable(self) -> bool:
        return self._activation_key is not None and not self._store_closed

    @Property(bool, notify=changed)
    def busy(self) -> bool:
        return self._execution_worker is not None or self._core.busy

    @Property(str, notify=changed)
    def statusCode(self) -> str:
        return self._core.statusCode

    @Property(str, notify=changed)
    def statusText(self) -> str:
        return self._core.statusText

    @Property(str, notify=changed)
    def lastPlanId(self) -> str:
        return self._core.lastPlanId

    @Property("QVariantMap", notify=changed)
    def lastResult(self) -> dict[str, Any]:
        return self._core.lastResult

    @Property(bool, notify=changed)
    def planningAuthorizationEnabled(self) -> bool:
        if self._store is None or self._store_closed:
            return False
        try:
            rows = self._store.query(
                "SELECT enabled FROM organize_skill_state WHERE skill_id='file.organize'"
            )
            return len(rows) == 1 and int(rows[0]["enabled"]) == 1
        except Exception:
            return False

    @Property(bool, notify=changed)
    def profileRecoveryBlocked(self) -> bool:
        if self._planner is None or self._store is None or self._store_closed:
            return True
        try:
            self._planner._assert_profile_recovery_clear()
            return False
        except Exception:
            return True

    @Property(str, notify=changed)
    def selectedDirectoryLabel(self) -> str:
        adapter = self._search_adapter
        registry = self._directory_registry
        if adapter is None or registry is None:
            return "未选择已登记目录"
        try:
            key = adapter.selected_directory_registry_key
            record = registry.get(key) if key else None
            if not record or not bool(record.get("active")):
                return "未选择有效的已登记目录"
            return str(record.get("display_name") or "已登记目录")
        except Exception:
            return "目录状态无法核实"

    @Property(bool, notify=changed)
    def canRequestDirectoryGrant(self) -> bool:
        return self._can_request_directory_grant and self.serviceAvailable and not self.busy

    def bindSearchBridge(self, file_search_bridge: object) -> None:
        """Bind the actual FileSearchBridge notification source exactly once."""
        if file_search_bridge is self._search_notifier:
            return
        adapter = getattr(file_search_bridge, "adapter", None)
        if adapter is not self._search_adapter:
            raise ValueError("文件搜索通知源与当前档案服务不匹配")
        self.unbindSearchBridge()
        signal = getattr(file_search_bridge, "changed", None)
        if signal is None:
            raise TypeError("文件搜索通知源不可用")
        signal.connect(self.refreshSearchContext)
        self._search_notifier = file_search_bridge
        self._search_notifier_signal = signal
        self.refreshSearchContext()

    def unbindSearchBridge(self) -> None:
        signal = self._search_notifier_signal
        if signal is not None:
            try:
                signal.disconnect(self.refreshSearchContext)
            except (RuntimeError, TypeError):
                pass
        self._search_notifier = None
        self._search_notifier_signal = None
        self._can_request_directory_grant = False

    @Slot()
    def refreshSearchContext(self) -> None:
        """Refresh the advisory gate on source changes; the action revalidates identity."""
        available = False
        if self.serviceAvailable and not self.busy:
            try:
                self._selected_verified_directory(FileOrganizationPermissions.DESTINATION)
                available = True
            except Exception:
                available = False
        self._can_request_directory_grant = available
        self.changed.emit()

    @Property("QVariantList", notify=changed)
    def sourceGrants(self) -> list[dict[str, Any]]:
        return self._grant_rows(FileOrganizationPermissions.SOURCE)

    @Property("QVariantList", notify=changed)
    def destinationGrants(self) -> list[dict[str, Any]]:
        return self._grant_rows(FileOrganizationPermissions.DESTINATION)

    @Property(str, notify=changed)
    def currentPlanState(self) -> str:
        return str(self._current_plan.get("state", ""))

    @Property(str, notify=changed)
    def currentPlanStateText(self) -> str:
        return str(self._current_plan.get("stateText", "尚未生成文件整理规划。"))

    @Property(str, notify=changed)
    def currentPlanId(self) -> str:
        return self._last_plan_id

    @Property("QVariantList", notify=changed)
    def currentPlanItems(self) -> list[dict[str, Any]]:
        value = self._current_plan.get("items", [])
        return list(value) if isinstance(value, list) else []

    @Property("QVariantList", notify=changed)
    def recoveryObservations(self) -> list[dict[str, Any]]:
        return [dict(item) for item in self._recovery]

    @Slot(bool, bool, result="QVariantMap")
    def setPlanningAuthorization(self, enabled: bool, userConfirmed: bool) -> dict[str, Any]:
        if self._permissions is None or self._store_closed:
            return self._error("service_unavailable", "文件整理规划服务未接入；没有更改授权。")
        try:
            if enabled is False and userConfirmed is True and self._activation_key is not None:
                self.disableExecution()
            self._permissions.set_skill_enabled(enabled, user_confirmed=userConfirmed)
            self._status_code = "planning_authorized" if enabled else "planning_disabled"
            self._status = ("只读整理规划授权已启用；实际文件整理执行仍保持关闭。"
                            if enabled else "整理规划授权已停用；实际文件执行仍保持关闭。")
            self.changed.emit()
            return {"ok": True, "enabled": bool(enabled), "status": self._status}
        except Exception as exc:
            return self._error("authorization_rejected", self._safe_error(exc))

    @Slot(result="QVariantMap")
    def requestExecutionActivation(self):
        if self._activation_key is None:
            return self._error("execution_disabled", "本发行版本未开放文件整理执行；没有操作文件。")
        if (self._store_closed or not self.planningAuthorizationEnabled
                or self.profileRecoveryBlocked or self.busy):
            return self._error("execution_disabled", "请先启用规划授权并处理未决记录。")
        token = secrets.token_hex(32)
        self._activation_challenge = (token, time.monotonic() + 120)
        return {"ok": True, "token": token, "automaticExecution": False}

    @Slot(str, bool, result="QVariantMap")
    def confirmExecutionActivation(self, token, confirmed):
        challenge, self._activation_challenge = self._activation_challenge, None
        if (confirmed is not True or not challenge or time.monotonic() >= challenge[1]
                or not secrets.compare_digest(str(token), challenge[0]) or not self.planningAuthorizationEnabled
                or self.profileRecoveryBlocked or self.busy or self._activation_key is None):
            return self._error("execution_disabled", "执行启用确认已失效；没有开启执行。")
        try:
            self._executor._set_product_activation(self._activation_key, True)
            self._status = "本次会话已启用执行；每份规划仍须单独复核和最终确认。"
            self.changed.emit()
            return {"ok": True}
        except RuntimeError as exc:
            return self._error("execution_disabled", self._safe_error(exc))

    @Slot(result=bool)
    def disableExecution(self):
        self._activation_challenge = None
        if self._activation_key is None:
            return False
        self._executor._set_product_activation(self._activation_key, False)
        self._core._tickets.clear()
        self._status = "执行已关闭；正在处理的项目将安全停止，已发生的操作不会撤销。"
        self.changed.emit()
        return True

    @Slot()
    def cancelExecutionActivation(self):
        self._activation_challenge = None

    @Slot(bool, result="QVariantMap")
    def executeCurrentPlan(self, userConfirmed):
        return self.executePlan(self._last_plan_id, userConfirmed)

    @Slot(str, object, object)
    def _finish_execution(self, plan_id, receipt, error):
        worker = self._execution_worker
        if worker is not None:
            worker.join(timeout=0.5)
        self._execution_worker = None
        self._execution_plan = ""
        if error is not None:
            self._error("execution_stopped", self._core._safe_error(error))
        elif receipt is not None:
            self._core._status_code = receipt.state
            self._core._status = receipt.status
            self._core._last_result = {
                "planId": plan_id, "state": receipt.state,
                "completedItems": receipt.completed_items, "failedItems": receipt.failed_items,
                "notAttemptedItems": receipt.not_attempted_items, "status": receipt.status,
            }
        self.refreshCurrentPlan()
        self.changed.emit()

    @Slot(str, bool, result="QVariantMap")
    def requestDirectoryGrantConfirmation(self, role: str, userSelectedRecursive: bool) -> dict[str, Any]:
        if role not in _ROLE_LABELS:
            return self._error("authorization_rejected", "不支持此目录授权类型；没有更改授权。")
        if type(userSelectedRecursive) is not bool:
            return self._error("authorization_rejected", "目录范围无法核实；没有更改授权。")
        try:
            record, path, identity, proof = self._selected_verified_directory(role)
            registered_recursive = bool(record.get("recursive"))
            if userSelectedRecursive != registered_recursive:
                raise ValueError("目录范围与当前登记状态不一致；请刷新后重新确认")
            token = secrets.token_urlsafe(24)
            self._pending_grant = {
                "token": token, "role": role, "key": str(record["key"]),
                "path": str(path), "directory_identity": identity,
                "native_identity": proof.identity, "recursive": registered_recursive,
                "label": str(record.get("display_name") or "已登记目录"),
            }
            self.changed.emit()
            return {"ok": True, "token": token, "role": role,
                    "roleLabel": _ROLE_LABELS[role], "directoryLabel": self._pending_grant["label"],
                    "recursive": registered_recursive}
        except Exception as exc:
            return self._error("authorization_rejected", self._safe_error(exc))

    @Slot(str, bool, result="QVariantMap")
    def confirmDirectoryGrant(self, token: str, userConfirmed: bool) -> dict[str, Any]:
        pending = self._pending_grant
        self._pending_grant = None
        if (not userConfirmed or pending is None or type(token) is not str
                or not secrets.compare_digest(token, str(pending.get("token", "")))):
            return self._error("authorization_cancelled", "没有确认目录授权；当前授权未改变。")
        try:
            if self._permissions is None:
                raise RuntimeError("文件整理权限服务未接入")
            record, path, identity, proof = self._selected_verified_directory(str(pending["role"]))
            if (str(record["key"]) != pending["key"] or str(path) != pending["path"]
                    or identity != pending["directory_identity"]
                    or proof.identity != pending["native_identity"]
                    or bool(record.get("recursive")) != bool(pending["recursive"])):
                raise ValueError("确认期间目录或身份已变化；没有授予权限")
            grant = self._permissions.grant_directory(
                proof, str(pending["role"]), recursive_scope=bool(pending["recursive"]),
                user_confirmed=True,
            )
            self._status_code = "directory_granted"
            self._status = _ROLE_LABELS[str(pending["role"])] + "授权已记录；" + (
                "执行能力已启用，仍需逐份确认规划。" if self.executionEnabled else "实际文件执行仍保持关闭。")
            self.changed.emit()
            return {"ok": True, "grantId": grant.grant_id,
                    "permission": grant.permission_id, "status": self._status}
        except Exception as exc:
            return self._error("authorization_rejected", self._safe_error(exc))

    @Slot(str, result=bool)
    def cancelDirectoryGrantConfirmation(self, token: str) -> bool:
        if self._pending_grant is None or str(self._pending_grant.get("token", "")) != str(token):
            return False
        self._pending_grant = None
        self.changed.emit()
        return True

    @Slot(str, bool, result="QVariantMap")
    def revokeDirectoryGrant(self, grantId: str, userConfirmed: bool) -> dict[str, Any]:
        if self._permissions is None:
            return self._error("service_unavailable", "文件整理权限服务未接入；没有更改授权。")
        try:
            changed = self._permissions.revoke_grant(grantId, user_confirmed=userConfirmed)
            self._status_code = "grant_revoked" if changed else "grant_unchanged"
            self._status = ("目录授权已撤销；相关规划可能失效。" + (
                "执行能力仍已启用。" if self.executionEnabled else "执行能力保持关闭。")) if changed else "目录授权没有变化。"
            self.changed.emit()
            return {"ok": True, "changed": changed, "status": self._status}
        except Exception as exc:
            return self._error("authorization_rejected", self._safe_error(exc))

    @Slot(str, str, result="QVariantMap")
    def prepareOrganizationPlan(self, sourceGrantId: str, destinationGrantId: str) -> dict[str, Any]:
        if not self.planningAuthorizationEnabled:
            return self._error("planning_disabled", "请先明确启用只读整理规划授权；文件执行仍保持关闭。")
        result = self._core.preparePlan(sourceGrantId, destinationGrantId)
        if result.get("ok"):
            self.refreshCurrentPlan()
        return result

    @Slot(result="QVariantMap")
    def refreshCurrentPlan(self) -> dict[str, Any]:
        if not self._last_plan_id:
            self._current_plan = {}
            self.changed.emit()
            return {"ok": True, "items": []}
        result = self._core.readPlan(self._last_plan_id)
        if result.get("ok"):
            self._current_plan = dict(result)
        self.changed.emit()
        return result

    @Slot(result="QVariantMap")
    def reviewCurrentPlan(self) -> dict[str, Any]:
        if not self._last_plan_id:
            return self._error("plan_missing", "没有可复核的文件整理规划。")
        result = self._core.reviewPlan(self._last_plan_id, True)
        self.refreshCurrentPlan()
        return result

    @Slot(result="QVariantMap")
    def checkFinalConfirmationGate(self) -> dict[str, Any]:
        if not self._last_plan_id:
            return self._error("plan_missing", "没有可确认的文件整理规划。")
        result = self.prepareFinalConfirmation(self._last_plan_id, True)
        self.refreshCurrentPlan()
        return result

    @Slot(result="QVariantMap")
    def cancelCurrentPlan(self) -> dict[str, Any]:
        if not self._last_plan_id:
            return self._error("plan_missing", "没有可取消的文件整理规划。")
        result = self._core.cancelPlan(self._last_plan_id, True)
        self.refreshCurrentPlan()
        return result

    @Slot(result="QVariantList")
    def refreshRecovery(self) -> list[dict[str, Any]]:
        try:
            rows = self._store.query(
                "SELECT plan_id,state FROM organize_plans WHERE profile_id=? "
                "AND state IN ('running','cancel_requested','unknown','needs_manual') "
                "ORDER BY created_at_utc,plan_id", (self._store.profile_id,)
            ) if self._store and not self._store_closed else []
            self._recovery = [{"planId": str(r["plan_id"]), "planState": str(r["state"]),
                               "planStateLabel": _RECOVERY_PLAN_STATE_LABELS.get(r["state"], "结果尚未确认"),
                               "reason": "请先授权一次只读核查；软件不会自动处理文件。"} for r in rows]
        except Exception:
            self._recovery = [{"planId": "", "planStateLabel": "记录无法读取",
                               "reason": "恢复记录无法安全读取；文件整理执行保持锁定。"}]
        self.changed.emit()
        return [dict(item) for item in self._recovery]

    @Slot(str, str, bool, result="QVariantMap")
    def recordRecoveryReview(self, planId, decision, userConfirmed):
        return self._error("recovery_review_rejected", "请先申请一次只读核查。")

    @Slot(str, str, str, bool, result="QVariantMap")
    def recordRecoveryReviewForObservation(self, planId, decision, receipt, userConfirmed):
        return self._error("recovery_review_rejected", "请先申请一次只读核查。")

    @Slot(str, bool, result="QVariantMap")
    def inspectRecoveryWithConsent(self, planId, confirmed):
        if not self._executor:
            return self._error("service_unavailable", "恢复审查服务未连接。")
        try:
            return dict(self._executor.recovery_review.inspect(planId, user_confirmed=confirmed), ok=True)
        except FileOrganizationExecutionError as exc:
            code, message = _RECOVERY_BLOCK_REASONS.get(
                str(exc), ("recovery_review_rejected", "无法安全核查；保持阻断。"))
            return self._error(code, message)
        except (OSError, RuntimeError, ValueError, sqlite3.Error):
            return self._error("recovery_review_rejected", "无法安全核查；保持阻断。")

    @Slot(str, str, str, bool, bool, str, result="QVariantMap")
    def confirmLimitedRecovery(self, planId, token, decision, confirmed, acknowledged, phrase):
        if not self._executor:
            return self._error("service_unavailable", "恢复审查服务未连接。")
        try:
            result = self._executor.recovery_review.confirm(planId, token, decision,
                user_confirmed=confirmed, acknowledged=acknowledged, phrase=phrase)
            self.refreshRecovery()
            return result
        except (OSError, RuntimeError, ValueError, sqlite3.Error):
            return self._error("recovery_review_rejected", "复核条件不满足；保持阻断。")

    @Slot(str, str, result=bool)
    def cancelLimitedRecovery(self, token, grantId):
        if not self._executor: return False
        try:
            return self._executor.recovery_review.revoke(grantId, user_confirmed=True, token=token)
        except (OSError, RuntimeError, ValueError, sqlite3.Error):
            self._status = "核查凭据已停止使用；撤销记录未能确认，请保持阻断。"
            self.changed.emit()
            return False

    @Slot(str, bool, result=bool)
    def revokeLimitedRecovery(self, grantId, confirmed):
        if not self._executor: return False
        try:
            self._executor.recovery_review.revoke(grantId, user_confirmed=confirmed)
            return True
        except (OSError, RuntimeError, ValueError, sqlite3.Error):
            return False

    @Slot(result=bool)
    def closeSidecar(self) -> bool:
        if self._store is None or self._store_closed:
            self.unbindSearchBridge()
            return True
        if not self.prepareClose():
            return False
        try:
            if self._activation_key is not None:
                self.disableExecution()
            self._store.checkpoint_and_close()
            self._store_closed = True
            self.unbindSearchBridge()
            self.changed.emit()
            return True
        except Exception:
            # The store retains its faulted state and remains fail-closed.
            self._status_code = "sidecar_close_unknown"
            self._status = "文件整理记录库关闭结果无法确认；相关档案保持锁定。"
            self.changed.emit()
            return False

    @Slot(result="QVariantList")
    def inspectRecovery(self) -> list[dict[str, Any]]:
        rejection = self._error("recovery_review_rejected", "旧恢复入口已停用，请使用单独授权的只读核查。")
        return [dict(rejection, automaticResume=False)]

    @Slot(str, str, str, bool, result="QVariantMap")
    def confirmRecoveryReview(self, planId: str, decision: str, evidenceSha256: str,
                              userConfirmed: bool) -> dict[str, Any]:
        return self._error("recovery_review_rejected", "请使用单独授权的只读核查与受限恢复确认。")

    @Slot(str, str, result="QVariantMap")
    def preparePlan(self, sourceGrantId: str, destinationGrantId: str) -> dict[str, Any]:
        return self._core.preparePlan(sourceGrantId, destinationGrantId)

    @Slot(str, result="QVariantMap")
    def readPlan(self, planId: str) -> dict[str, Any]:
        return self._core.readPlan(planId)

    @Slot(str, bool, result="QVariantMap")
    def reviewPlan(self, planId: str, userConfirmed: bool) -> dict[str, Any]:
        return self._core.reviewPlan(planId, userConfirmed)

    @Slot(str, bool, result="QVariantMap")
    def prepareFinalConfirmation(self, planId: str, userConfirmed: bool) -> dict[str, Any]:
        if self._activation_key is not None and not self.executionEnabled:
            return self._error("execution_disabled", "请先单独启用本次执行能力；没有操作文件。")
        result = self._core.prepareFinalConfirmation(planId, userConfirmed)
        if result.get("ok") and self._activation_key is not None:
            try:
                self._executor._register_product_ticket(self._activation_key, self._core._tickets[planId])
            except RuntimeError as exc:
                self._core._tickets.pop(planId, None)
                return self._error("final_confirmation_rejected", self._safe_error(exc))
        return result

    @Slot(str, result=bool)
    def cancelFinalConfirmation(self, planId: str) -> bool:
        ticket = self._core._tickets.pop(planId, None)
        if ticket is None:
            return False
        if self._activation_key is not None:
            self._executor._discard_product_ticket(self._activation_key, ticket)
        self._status = "已取消本次执行确认；文件未因此改变。"
        self.changed.emit()
        return True

    @Slot(str, bool, result="QVariantMap")
    def executePlan(self, planId: str, userConfirmed: bool) -> dict[str, Any]:
        if self._activation_key is None:
            return self._core.executePlan(planId, userConfirmed)
        if userConfirmed is not True or self.busy or not self.executionEnabled:
            return self._error("execution_disabled", "执行尚未确认、已关闭或已有操作正在处理。")
        ticket = self._core._tickets.pop(planId, None)
        if not ticket:
            return self._error("ticket_missing", "最终确认票据不存在或已消费；没有操作文件。")

        def run():
            try:
                receipt = self._executor.execute(planId, ticket, user_confirmed=True)
            except Exception as exc:
                self.executionFinished.emit(planId, None, exc)
            else:
                self.executionFinished.emit(planId, receipt, None)

        self._execution_plan = planId
        self._execution_worker = threading.Thread(target=run, name="file-organization", daemon=False)
        try:
            self._execution_worker.start()
        except RuntimeError as exc:
            self._execution_worker = None
            self._execution_plan = ""
            self._executor._discard_product_ticket(self._activation_key, ticket)
            return self._error("execution_stopped", self._core._safe_error(exc))
        self._core._status = "正在处理已确认的规划；可以请求停止后续项目。"
        self.changed.emit()
        return {"ok": True, "state": "running", "planId": planId}

    @Slot(str, bool, result="QVariantMap")
    def cancelPlan(self, planId: str, userConfirmed: bool) -> dict[str, Any]:
        return self._core.cancelPlan(planId, userConfirmed)

    @Slot(result=bool)
    def prepareClose(self) -> bool:
        if self._execution_worker is not None:
            self._core._status = "文件整理仍在收尾；请等待结果确认后关闭。"
            self.changed.emit()
            return False
        return self._core.prepareClose()

    def _ready_for_planning(self) -> bool:
        return self._planner is not None and self._search_adapter is not None

    @staticmethod
    def _safe_error(exc: BaseException) -> str:
        if type(exc) in {ValueError, RuntimeError} and str(exc) in _SAFE_PRODUCT_REJECTIONS:
            return str(exc)
        return FileOrganizationBridge._safe_error(exc)

    def _error(self, code: str, text: str) -> dict[str, Any]:
        self._status_code = code
        self._status = text
        self.changed.emit()
        return {"ok": False, "state": code, "status": text}

    def _grant_rows(self, role: str) -> list[dict[str, Any]]:
        if self._store is None or self._store_closed:
            return []
        try:
            rows = self._store.query(
                "SELECT g.grant_id,g.permission_id,g.recursive_scope,g.enabled,d.canonical_path "
                "FROM organize_grants g JOIN organize_directories d USING(directory_id) "
                "WHERE g.profile_id=? AND g.permission_id=? ORDER BY g.granted_at_utc,g.grant_id",
                (self._store.profile_id, role),
            )
            return [{
                "grantId": str(row["grant_id"]), "role": role,
                "label": ntpath.basename(str(row["canonical_path"]).rstrip("\\/")) or "本机目录",
                "recursive": bool(row["recursive_scope"]), "enabled": bool(row["enabled"]),
            } for row in rows]
        except Exception:
            self._status_code = "grant_state_unknown"
            self._status = "目录授权状态无法核实；请勿继续生成规划。"
            return []

    def _selected_verified_directory(self, role: str):
        adapter = self._search_adapter
        registry = self._directory_registry
        filesystem = self._filesystem
        if (self._store is None or self._store_closed or adapter is None
                or registry is None or filesystem is None):
            raise RuntimeError("当前会话没有可用的持久化目录授权服务")
        key = adapter.selected_directory_registry_key
        if type(key) is not str or not key:
            raise ValueError("请先选择已登记的本机目录")
        record = registry.get(key)
        if (record is None or not bool(record.get("active"))
                or bool(record.get("requires_reauthorization"))):
            raise ValueError("所选目录已停用或需要重新核验")
        path, identity = registry.validate_record(record)
        search_granted, open_granted, directory_enabled = registry.permission_states(record)
        if not directory_enabled:
            raise ValueError("所选目录已停用")
        if role == FileOrganizationPermissions.SOURCE and not search_granted:
            raise ValueError("整理来源必须具有独立有效的文件搜索授权")
        if role == FileOrganizationPermissions.DESTINATION and not (search_granted or open_granted):
            raise ValueError("整理目标必须是已经登记并核验的本机目录")
        proof = filesystem.verify_directory(str(path))
        if not _identity_matches(identity, proof.identity):
            raise ValueError("目录对象身份与登记记录不一致；没有授予权限")
        return record, path, identity, proof


def create_file_organization_service(*, profile_root: str | Path, profile_id: str,
                                     search_adapter: object | None,
                                     directory_registry: object | None
                                     ) -> tuple[FileOrganizationProductBridge, FileOrganizationStore | None]:
    """Create a profile-local sidecar only for an approved persistent profile."""
    if os.name != "nt":
        return FileOrganizationProductBridge(), None
    if profile_id not in {"product", "lab"}:
        raise ValueError("file organizer profile must be product or explicitly approved lab")
    root = Path(profile_root)
    database = root / FileOrganizationStore.DATABASE_NAME
    store = FileOrganizationStore(database, profile_id)
    try:
        filesystem = WindowsFileSystem()
        permissions = FileOrganizationPermissions(store)
        planner = FileOrganizationPlanner(store, permissions, filesystem)
        # Release builds retain planning and recovery but issue no execution key.
        # The executor and bridge therefore cannot activate a product session.
        executor = FileOrganizationExecutor(planner, filesystem, store, execution_enabled=False)
        if executor.enabled:
            raise RuntimeError("file organizer executor unexpectedly enabled")
        bridge = FileOrganizationProductBridge(
            planner, executor, search_adapter, store=store, permissions=permissions,
            filesystem=filesystem, directory_registry=directory_registry,
        )
        return bridge, store
    except BaseException:
        try:
            store.checkpoint_and_close()
        except Exception:
            pass
        raise
