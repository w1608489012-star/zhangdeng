"""Narrow Qt bridge for explicit, compare-and-swap clipboard actions."""

from __future__ import annotations

import secrets
import time
import uuid
from typing import Callable

from PySide6.QtCore import QObject, Property, QRunnable, QThreadPool, Signal, Slot


class _ClipboardExecutionSignals(QObject):
    finished = Signal(str, str)


class _ClipboardExecutionRunnable(QRunnable):
    def __init__(self, database_path, sample_interval, request, backend):
        super().__init__()
        self.database_path = str(database_path)
        self.sample_interval = int(sample_interval)
        self.request = request
        self.backend = backend
        self.signals = _ClipboardExecutionSignals()

    def run(self):
        try:
            from super_brain.automation import execute_clipboard_request_and_audit
            result = execute_clipboard_request_and_audit(
                self.database_path, self.sample_interval, self.request, self.backend,
            )
            self.signals.finished.emit(self.request.task_id, result.category)
        except Exception:
            # Exception text may contain OS details; only the fixed category crosses the bridge.
            self.signals.finished.emit(self.request.task_id, "write_state_uncertain")


class ClipboardReadBridge(QObject):
    """Read and write only after explicit calls; clipboard text stays in memory."""

    changed = Signal()

    def __init__(self, backend_factory: Callable[[], object] | None = None, *, tasks=None, parent=None):
        super().__init__(parent)
        self._backend_factory = backend_factory or self._default_backend
        self._snapshots: dict[str, object] = {}
        self._clear_intents: dict[str, tuple[str, str, float]] = {}
        self._clear_intent_ttl_seconds = 45.0
        self._tasks = tasks
        self._clipboard_service = None
        self._transform_previews: dict[str, object] = {}
        self._thread_pool = QThreadPool(self)
        self._thread_pool.setMaxThreadCount(1)
        self._active_task_id = ""
        self._last_task_id = ""
        self._status = "剪贴板不会自动读取；请先由用户明确点击读取。"
        self._closed = False

    @Property("QVariantList", constant=True)
    def operationOptions(self) -> list[dict[str, str]]:
        from super_brain.clipboard import TRANSFORM_OPERATION_LABELS
        return [
            {"id": key, "label": label}
            for key, label in TRANSFORM_OPERATION_LABELS.items()
        ]

    @Property(bool, notify=changed)
    def enabled(self) -> bool:
        """Report whether the audited bridge is attached; never probes the clipboard."""
        return self._tasks is not None and not self._closed

    @Property(bool, notify=changed)
    def transformEnabled(self) -> bool:
        return self._tasks is not None and not self._closed

    @Property(bool, notify=changed)
    def busy(self) -> bool:
        return bool(self._active_task_id)

    @Property(str, notify=changed)
    def status(self) -> str:
        return self._status

    @Property(str, notify=changed)
    def lastTaskId(self) -> str:
        return self._last_task_id

    @staticmethod
    def _default_backend():
        from PySide6.QtGui import QGuiApplication
        from super_brain.clipboard import WindowsClipboard

        owner_handle = None
        for window in QGuiApplication.topLevelWindows():
            if window.isVisible():
                owner_handle = int(window.winId())
                break
        return WindowsClipboard(owner_handle=owner_handle)

    @Slot(result="QVariant")
    def readText(self) -> dict[str, object]:
        task_id = self._begin_direct_operation("clipboard.read")
        if not task_id:
            return {"success": False, "code": "authorization_denied",
                    "message": self._status}
        try:
            from super_brain.clipboard import ClipboardOperationError

            snapshot = self._backend_factory().read_snapshot()
            if not self._finish_direct_operation(task_id, "clipboard.read", True, "read_completed"):
                self._snapshots.clear()
                return {"success": False, "code": "result_unknown",
                        "message": self._status}
            token = secrets.token_urlsafe(24)
            self._snapshots.clear()
            self._clear_intents.clear()
            self._snapshots[token] = snapshot
            self._status = "已按用户请求读取一次纯文本；正文仅在当前界面内存中。"
            self._last_task_id = task_id
            self.changed.emit()
            return {
                "success": True, "text": snapshot.text,
                "byte_count": snapshot.byte_count, "snapshot_token": token,
            }
        except ClipboardOperationError as exc:
            if not self._finish_direct_operation(task_id, "clipboard.read", False, exc.category):
                self._snapshots.clear()
                return {"success": False, "code": "result_unknown", "message": self._status}
            self._snapshots.clear()
            self._status = self._safe_clipboard_message(exc.category)
            self.changed.emit()
            return {"success": False, "code": exc.category, "message": self._status}
        except Exception:
            if not self._finish_direct_operation(task_id, "clipboard.read", False, "read_failed"):
                self._snapshots.clear()
                return {"success": False, "code": "result_unknown", "message": self._status}
            self._snapshots.clear()
            self._status = "系统剪贴板暂不可读取；没有显示内容。"
            self.changed.emit()
            return {"success": False, "code": "read_failed",
                    "message": "系统剪贴板暂不可读取；没有显示内容。"}

    @staticmethod
    def _safe_clipboard_message(category: str) -> str:
        messages = {
            "unsupported_format": "剪贴板当前不是受支持的纯文本格式。",
            "too_large": "剪贴板文本超过本工具的大小限制。",
            "empty_input": "剪贴板文本为空；没有创建转换预览。",
            "changed": "剪贴板内容已变化；没有覆盖新内容。",
            "open_failed": "剪贴板当前不可用；没有修改内容。",
        }
        return messages.get(str(category), "剪贴板操作未能安全完成；请重新读取核验。")

    def _begin_direct_operation(self, action: str) -> str:
        """Create an audited task and consume the V1 one-use permission gate."""
        tasks = self._tasks
        if self._closed or tasks is None:
            self._status = "剪贴板操作不可用；没有访问系统剪贴板。"
            self.changed.emit()
            return ""
        task_id = str(uuid.uuid4())
        store = tasks.store
        self._last_task_id = task_id
        try:
            store.create_task(task_id, "clipboard.transform_text", origin="user")
            store.transition_task(
                task_id, "awaiting_authorization", event_name="clipboard_operation_requested",
                details={"operation": action},
            )
            authorization = tasks.permissions.issue_local_operation(
                task_id, "clipboard.transform_text", "clipboard.transform_text",
                user_confirmed=True,
            )
        except Exception:
            self._fail_unclaimed_task(task_id, action, "authorization_denied")
            self._status = "剪贴板技能已停用、权限不足或任务状态已变化；没有访问系统剪贴板。"
            self.changed.emit()
            return ""

        try:
            store.record_permission_decision(
                task_id=task_id, skill_id="clipboard.transform_text",
                permission="clipboard.transform_text", target_id=None,
                action=action, decision="approved",
                reason="用户在剪贴板页面主动发起本次操作；正文不写入审计。",
                details={"operation": action},
            )
            store.transition_task(
                task_id, "pending", event_name="clipboard_operation_authorized",
                authorization_decision="approved", details={"operation": action},
            )
            tasks.permissions.claim_local_operation(authorization)
            self._status = "已通过技能和权限复核；正在执行本次剪贴板操作。"
            self.changed.emit()
            return task_id
        except Exception:
            current = store.get_task(task_id)
            if current is not None and str(current["status"]) in {"pending", "awaiting_authorization"}:
                self._fail_unclaimed_task(task_id, action, "authorization_gate_failed")
            self._status = "剪贴板执行授权未能核验；没有发起本次系统操作。"
            self.changed.emit()
            return ""

    def _fail_unclaimed_task(self, task_id: str, action: str, category: str) -> None:
        if self._closed or self._tasks is None:
            return
        store = self._tasks.store
        try:
            current = store.get_task(task_id)
            if current is None or str(current["status"]) not in {"pending", "awaiting_authorization"}:
                return
            store.record_permission_decision(
                task_id=task_id, skill_id="clipboard.transform_text",
                permission="clipboard.transform_text", target_id=None,
                action="execution_gate", decision="denied",
                reason="剪贴板操作的技能或权限检查未通过；未访问系统剪贴板。",
                details={"operation": action, "category": category},
            )
            store.transition_task(
                task_id, "failed", event_name="clipboard_operation_denied",
                authorization_decision="denied", failure_reason=category,
                result={"operation": action, "category": category},
                details={"operation": action, "category": category},
            )
        except Exception:
            # The system clipboard is still untouched; callers fail closed.
            return

    def _finish_direct_operation(
        self, task_id: str, action: str, succeeded: bool, category: str,
    ) -> bool:
        if self._closed or self._tasks is None:
            return False
        safe_category = str(category)
        if not safe_category.replace("_", "").isalnum():
            safe_category = "operation_failed"
        decision = "completed" if succeeded else "failed"
        try:
            self._tasks.store.record_permission_decision(
                task_id=task_id, skill_id="clipboard.transform_text",
                permission="clipboard.transform_text", target_id=None,
                action=f"{action}_result", decision=decision,
                reason="剪贴板操作结果已核验；正文不写入审计。",
                details={"operation": action, "category": safe_category},
            )
            self._tasks.finish_local_operation(task_id, succeeded, safe_category)
            return True
        except Exception:
            self._status = "剪贴板操作结果未知；请只读核验本地任务记录，不要重试。"
            self.changed.emit()
            return False

    @Slot(str, "QVariantList", result="QVariant")
    def previewTransform(self, snapshot_token: str, operations: list[str]) -> dict[str, object]:
        snapshot = self._snapshots.get(str(snapshot_token))
        if self._closed or snapshot is None or self._tasks is None:
            return {"success": False, "message": "转换预览不可用；请重新主动读取。"}
        try:
            from super_brain.automation import ClipboardTaskService
            if self._clipboard_service is None:
                self._clipboard_service = ClipboardTaskService(self._tasks)
            preview = self._clipboard_service.prepare_preview(snapshot, tuple(operations))
            token = secrets.token_urlsafe(24)
            self._transform_previews.clear()
            self._transform_previews[token] = preview
            self._last_task_id = preview.task_id
            self._status = "转换预览已准备；尚未获得写回许可，也没有修改剪贴板。"
            self.changed.emit()
            return {
                "success": True, "preview_token": token,
                "text": preview.transformed_text,
                "operations": list(preview.operations),
                "input_bytes": preview.input_bytes,
                "output_bytes": preview.output_bytes,
                "task_id": preview.task_id,
            }
        except Exception as exc:
            # V1 errors are already bounded and do not contain clipboard text.
            message = str(exc) if exc.__class__.__name__ == "ClipboardOperationError" else "转换预览失败；未修改剪贴板。"
            self._status = message
            self.changed.emit()
            return {"success": False, "message": message}

    @Slot(str, result=bool)
    def cancelTransformPreview(self, preview_token: str) -> bool:
        if self._closed:
            return False
        preview = self._transform_previews.pop(str(preview_token), None)
        if preview is None or self._clipboard_service is None:
            return False
        try:
            self._clipboard_service.approve_preview(preview, user_confirmed=False)
            self._status = "已取消转换预览；没有写回剪贴板。"
        except Exception:
            self._status = "取消状态未能回读；需要核验本地任务记录。"
            self.changed.emit()
            return False
        self.changed.emit()
        return True

    @Slot(str, result=bool)
    def confirmTransformPreview(self, preview_token: str) -> bool:
        if self._closed or self._active_task_id or self._tasks is None or self._clipboard_service is None:
            self._status = "剪贴板任务不可用或仍在执行；没有启动新操作。"
            self.changed.emit()
            return False
        preview = self._transform_previews.pop(str(preview_token), None)
        if preview is None:
            self._status = "转换预览已过期；没有写回。"
            self.changed.emit()
            return False
        try:
            # Create the OS adapter before committing the one-use permission.
            backend = self._backend_factory()
            request = self._clipboard_service.approve_preview(preview, user_confirmed=True)
            if request is None:
                self._status = "写回请求未获批准；没有修改剪贴板。"
                self.changed.emit()
                return False
            runnable = _ClipboardExecutionRunnable(
                self._tasks.store.database_path,
                getattr(self._tasks, "sample_interval_seconds", 10),
                request, backend,
            )
            runnable.signals.finished.connect(self._on_transform_finished)
            self._active_task_id = request.task_id
            self._last_task_id = request.task_id
            self._snapshots.clear()
            self._status = "已确认本次转换；正在按 V1 权限与剪贴板快照校验执行。"
            self.changed.emit()
            self._thread_pool.start(runnable)
            return True
        except Exception:
            self._status = "写回未能确认；请查看本地任务状态，不会自动重试。"
            self.changed.emit()
            return False

    def _on_transform_finished(self, task_id: str, category: str) -> None:
        if self._closed or task_id != self._active_task_id:
            return
        self._active_task_id = ""
        state = "unknown"
        try:
            row = self._tasks.store.get_task(task_id)
            if row is not None:
                state = str(row["status"])
        except Exception:
            state = "unknown"
        labels = {
            "completed": "已完成：V1 任务记录已回读。",
            "failed": f"写回失败或已阻止（{category}）；未自动重试。",
            "cancelled": "已取消；未报告为成功。",
            "unknown": "结果未知；请通过任务记录只读核验，不能重放。",
        }
        self._status = labels.get(state, "结果需要核验；未报告为成功。")
        self.changed.emit()

    @Slot(result=bool)
    def prepareClose(self) -> bool:
        if self._closed:
            return True
        if self._active_task_id:
            self._status = "剪贴板写回仍在执行；主窗口关闭等待任务与审计完成。"
            self.changed.emit()
            return False
        for token in tuple(self._transform_previews):
            self.cancelTransformPreview(token)
        self._snapshots.clear()
        self._clear_intents.clear()
        return True

    def close(self) -> bool:
        if self._closed:
            return True
        if not self.prepareClose():
            return False
        if not self._thread_pool.waitForDone(1000):
            self._status = "剪贴板后台任务尚未安全结束；服务保持可核验状态。"
            self.changed.emit()
            return False
        self._closed = True
        self._active_task_id = ""
        self._snapshots.clear()
        self._clear_intents.clear()
        self._transform_previews.clear()
        self._clipboard_service = None
        self._tasks = None
        self._status = "剪贴板服务已关闭；不会继续读取或修改系统剪贴板。"
        self.changed.emit()
        return True

    @Slot(str, result=bool)
    def discardSnapshot(self, token: str) -> bool:
        """Invalidate a page-local preview without touching the system clipboard."""
        if self._closed:
            return False
        removed = self._snapshots.pop(str(token), None) is not None
        self._discard_clear_intents(str(token))
        return removed

    def _discard_clear_intents(self, snapshot_token: str) -> None:
        for confirmation, (bound_token, _digest, _expires) in tuple(self._clear_intents.items()):
            if bound_token == snapshot_token:
                self._clear_intents.pop(confirmation, None)

    def _write_from_snapshot(
        self, token: str, replacement: str, action: str,
    ) -> dict[str, object]:
        if self._closed:
            return {"success": False, "code": "service_closed",
                    "message": "剪贴板服务已关闭；没有访问系统剪贴板。"}
        snapshot = self._snapshots.get(str(token))
        if snapshot is None:
            self._record_denied_request(action, "stale_preview")
            return {"success": False, "code": "stale_preview",
                    "message": "预览已过期；请重新读取后再操作。"}
        task_id = self._begin_direct_operation(action)
        if not task_id:
            self.discardSnapshot(str(token))
            return {"success": False, "code": "authorization_denied",
                    "message": self._status}
        try:
            from super_brain.clipboard import ClipboardOperationError
            self._backend_factory().write_if_unchanged(snapshot.digest, replacement)
            self._snapshots.pop(str(token), None)
            if not self._finish_direct_operation(task_id, action, True, "write_completed"):
                self._clear_intents = {
                    key: value for key, value in self._clear_intents.items()
                    if value[0] != str(token)
                }
                return {"success": False, "code": "result_unknown",
                        "message": self._status}
            self._status = "系统剪贴板已按当前有效预览更新；本地结果已记录。"
            self.changed.emit()
            return {"success": True, "code": "written",
                    "message": "系统剪贴板已按当前有效预览更新；本地结果已记录。"}
        except ClipboardOperationError as exc:
            self._snapshots.pop(str(token), None)
            if not self._finish_direct_operation(task_id, action, False, exc.category):
                return {"success": False, "code": "result_unknown", "message": self._status}
            self._status = self._safe_clipboard_message(exc.category)
            self.changed.emit()
            return {"success": False, "code": exc.category, "message": self._status}
        except Exception:
            self._snapshots.pop(str(token), None)
            self._finish_direct_operation(task_id, action, False, "write_state_uncertain")
            self._status = "系统剪贴板写入结果未知；请重新读取核验，系统不会自动重试。"
            self.changed.emit()
            return {"success": False, "code": "write_state_uncertain",
                    "message": self._status}

    @Slot(str, result="QVariant")
    def copyPreview(self, token: str) -> dict[str, object]:
        snapshot = self._snapshots.get(str(token))
        if snapshot is None:
            self._record_denied_request("clipboard.copy_preview", "stale_preview")
            return {"success": False, "code": "stale_preview",
                    "message": "预览已过期；请重新读取后再操作。"}
        return self._write_from_snapshot(str(token), snapshot.text, "clipboard.copy_preview")

    @Slot(str, result="QVariant")
    def snapshotTextForPrivateImport(self, token: str) -> dict[str, object]:
        """Return only the already-read in-memory snapshot; this never rereads the OS clipboard."""
        if self._closed:
            return {"success": False, "message": "剪贴板服务已关闭；没有提供导入内容。"}
        snapshot = self._snapshots.get(str(token))
        if snapshot is None:
            return {"success": False, "message": "读取快照已过期；没有导入内容，请重新明确读取。"}
        text = getattr(snapshot, "text", None)
        if not isinstance(text, str) or not text.strip():
            return {"success": False, "message": "当前快照不是可导入的非空纯文本。"}
        return {"success": True, "text": text}

    @Slot(str, result="QVariant")
    def prepareClearClipboard(self, snapshot_token: str) -> dict[str, object]:
        if self._closed:
            return {"success": False, "code": "service_closed",
                    "message": "剪贴板服务已关闭；没有生成清空确认。"}
        snapshot = self._snapshots.get(str(snapshot_token))
        if snapshot is None:
            return {"success": False, "code": "stale_preview",
                    "message": "预览已过期；请重新读取后再操作。"}
        now = time.monotonic()
        for existing, (_snapshot, _digest, expires_at) in tuple(self._clear_intents.items()):
            if expires_at <= now or _snapshot == str(snapshot_token):
                self._clear_intents.pop(existing, None)
        confirmation = secrets.token_urlsafe(32)
        self._clear_intents[confirmation] = (
            str(snapshot_token), str(snapshot.digest), now + self._clear_intent_ttl_seconds,
        )
        self._status = "已生成绑定当前剪贴板快照的一次性清空确认；尚未修改剪贴板。"
        self.changed.emit()
        return {"success": True, "confirmation_token": confirmation}

    @Slot(str, result=bool)
    def cancelClearClipboard(self, confirmation_token: str) -> bool:
        if self._closed:
            return False
        return self._clear_intents.pop(str(confirmation_token), None) is not None

    @Slot(str, result="QVariant")
    @Slot(str, str, result="QVariant")
    def clearClipboard(
        self, token: str, confirmation_token: str = "",
    ) -> dict[str, object]:
        if self._closed:
            return {"success": False, "code": "service_closed",
                    "message": "剪贴板服务已关闭；系统剪贴板未改变。"}
        intent = self._clear_intents.pop(str(confirmation_token), None)
        if not confirmation_token or intent is None:
            self._record_denied_request("clipboard.clear", "confirmation_required")
            return {"success": False, "code": "confirmation_required",
                    "message": "清空需要本次弹窗确认；系统剪贴板未改变。"}
        snapshot = self._snapshots.get(str(token))
        if (intent[0] != str(token) or intent[2] <= time.monotonic()
                or snapshot is None or intent[1] != str(snapshot.digest)):
            self._record_denied_request("clipboard.clear", "stale_confirmation")
            return {"success": False, "code": "stale_confirmation",
                    "message": "清空确认已过期或目标内容变化；系统剪贴板未改变。"}
        return self._write_from_snapshot(token, "", "clipboard.clear")

    def _record_denied_request(self, action: str, category: str) -> None:
        """Audit a rejected direct invocation without touching the OS clipboard."""
        if self._closed or self._tasks is None:
            return
        task_id = str(uuid.uuid4())
        store = self._tasks.store
        self._last_task_id = task_id
        try:
            store.create_task(task_id, "clipboard.transform_text", origin="user")
            store.transition_task(
                task_id, "awaiting_authorization", event_name="clipboard_operation_requested",
                details={"operation": action},
            )
            self._fail_unclaimed_task(task_id, action, category)
        except Exception:
            self._status = "剪贴板操作被拒绝；本地记录暂不可用，系统剪贴板未改变。"
            self.changed.emit()
