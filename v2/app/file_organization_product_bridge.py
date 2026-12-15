"""Product composition boundary for the still-closed file organizer.

Only the persistent product profile and the explicitly approved persistent lab
profile may create the organizer sidecar. The service is always constructed
with execution disabled; this module adds user-confirmed, identity-bound grant
management without exposing raw filesystem paths to QML.
"""
from __future__ import annotations

import ntpath
import os
import secrets
from pathlib import Path
from typing import Any

from PySide6.QtCore import QObject, Property, Signal, Slot

from domain.file_organization_bridge import FileOrganizationBridge
from domain.file_organization_permissions import FileOrganizationPermissions
from domain.file_organization_plan import FileOrganizationPlanner
from domain.file_organization_store import FileOrganizationStore
from domain.file_organization_executor import FileOrganizationExecutor
from domain.file_organization_windows import WindowsFileSystem


_ROLE_LABELS = {
    FileOrganizationPermissions.SOURCE: "整理来源",
    FileOrganizationPermissions.DESTINATION: "整理目标",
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
}

_RECOVERY_OUTCOME_LABELS = {
    "observed_no_effect": "只读核验未发现已记录的文件变化",
    "observed_source_and_target": "来源与目标均存在，需核验实际结果",
    "observed_target_only": "仅观察到目标，需核验实际结果",
    "observed_temp_only": "观察到临时对象，需人工核验",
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
    """Qt bridge exposing explicit grant and review actions, never execution."""

    changed = Signal()

    def __init__(self, planner: FileOrganizationPlanner | None = None,
                 executor: FileOrganizationExecutor | None = None,
                 search_adapter: object | None = None,
                 *, store: FileOrganizationStore | None = None,
                 permissions: FileOrganizationPermissions | None = None,
                 filesystem: WindowsFileSystem | None = None,
                 directory_registry: object | None = None,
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
    def busy(self) -> bool:
        return self._core.busy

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
            self._permissions.set_skill_enabled(enabled, user_confirmed=userConfirmed)
            self._status_code = "planning_authorized" if enabled else "planning_disabled"
            self._status = ("只读整理规划授权已启用；实际文件整理执行仍保持关闭。"
                            if enabled else "整理规划授权已停用；实际文件执行仍保持关闭。")
            self.changed.emit()
            return {"ok": True, "enabled": bool(enabled), "status": self._status}
        except Exception as exc:
            return self._error("authorization_rejected", self._safe_error(exc))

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
            self._status = _ROLE_LABELS[str(pending["role"])] + "授权已记录；实际文件执行仍保持关闭。"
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
            self._status = "目录授权已撤销；已有规划可能失效，执行能力仍保持关闭。" if changed else "目录授权没有变化。"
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
        result = self._core.prepareFinalConfirmation(self._last_plan_id, True)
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
            raw = self._core.inspectRecovery()
            safe_rows = []
            for row in raw:
                safe_rows.append({
                    "planId": str(row.get("plan_id", "")),
                    "planState": str(row.get("plan_state", "unknown")),
                    "planStateLabel": _RECOVERY_PLAN_STATE_LABELS.get(
                        str(row.get("plan_state", "unknown")), "计划状态无法核实"
                    ),
                    "outcome": str(row.get("outcome", "unreadable")),
                    "outcomeLabel": _RECOVERY_OUTCOME_LABELS.get(
                        str(row.get("outcome", "unreadable")), "观察结果无法识别，需人工核验"
                    ),
                    "reason": str(row.get("reason", row.get("status", "恢复状态无法读取"))),
                    "profileBlocked": bool(row.get("profile_blocked", True)),
                    "automaticResume": bool(row.get("automatic_resume", False)),
                    "filesystemChanged": bool(row.get("filesystem_changed", False)),
                    "databaseChanged": bool(row.get("database_changed", False)),
                    "fileContentsRead": bool(row.get("file_contents_read", False)),
                    "evidenceSha256": str(row.get("evidence_sha256", "")),
                    "canAcceptFacts": bool(row.get("evidence_sha256"))
                        and row.get("outcome") in {"observed_no_effect", "observed_target_only", "observed_source_and_target"}
                        and bool(row.get("items"))
                        and all(item.get("outcome") in {"observed_no_effect", "observed_target_only", "observed_source_and_target"}
                                for item in row.get("items", [])),
                    "itemCount": len(row.get("items", [])) if isinstance(row.get("items", []), list) else 0,
                })
            self._recovery = safe_rows
        except Exception:
            self._recovery = [{"planId": "", "outcome": "unreadable",
                               "reason": "恢复记录无法安全读取；文件整理执行保持锁定。",
                               "profileBlocked": True, "automaticResume": False}]
        self.changed.emit()
        return [dict(item) for item in self._recovery]

    @Slot(str, str, bool, result="QVariantMap")
    def recordRecoveryReview(self, planId: str, decision: str,
                             userConfirmed: bool) -> dict[str, Any]:
        row = next((item for item in self._recovery if item.get("planId") == planId), None)
        if row is None or not row.get("evidenceSha256"):
            return self._error("recovery_unreadable", "没有当前有效的只读复核摘要；请重新读取恢复记录。")
        return self.recordRecoveryReviewForObservation(
            planId, decision, str(row["evidenceSha256"]), userConfirmed
        )

    @Slot(str, str, str, bool, result="QVariantMap")
    def recordRecoveryReviewForObservation(self, planId: str, decision: str, receipt: str,
                                           userConfirmed: bool) -> dict[str, Any]:
        row = next((item for item in self._recovery if item.get("planId") == planId), None)
        if row is None or not receipt or row.get("evidenceSha256") != receipt:
            return self._error("recovery_unreadable", "复核观察已变化；请关闭对话框并重新读取。")
        if decision == "accept_observed_facts" and not row.get("canAcceptFacts"):
            return self._error("recovery_review_rejected", "现场或授权无法核实；必须保持阻断。")
        result = self._core.confirmRecoveryReview(planId, decision, receipt, userConfirmed)
        self.refreshRecovery()
        return result

    @Slot(result=bool)
    def closeSidecar(self) -> bool:
        if self._store is None or self._store_closed:
            self.unbindSearchBridge()
            return True
        if not self._core.prepareClose():
            return False
        try:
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
        return self._core.inspectRecovery()

    @Slot(str, str, str, bool, result="QVariantMap")
    def confirmRecoveryReview(self, planId: str, decision: str, evidenceSha256: str,
                              userConfirmed: bool) -> dict[str, Any]:
        return self._core.confirmRecoveryReview(planId, decision, evidenceSha256, userConfirmed)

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
        return self._core.prepareFinalConfirmation(planId, userConfirmed)

    @Slot(str, bool, result="QVariantMap")
    def executePlan(self, planId: str, userConfirmed: bool) -> dict[str, Any]:
        return self._core.executePlan(planId, userConfirmed)

    @Slot(str, bool, result="QVariantMap")
    def cancelPlan(self, planId: str, userConfirmed: bool) -> dict[str, Any]:
        return self._core.cancelPlan(planId, userConfirmed)

    @Slot(result=bool)
    def prepareClose(self) -> bool:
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
