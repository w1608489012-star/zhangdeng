"""Narrow Qt bridge for explicit, compare-and-swap clipboard actions."""

from __future__ import annotations

import secrets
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
        self._tasks = tasks
        self._clipboard_service = None
        self._transform_previews: dict[str, object] = {}
        self._thread_pool = QThreadPool(self)
        self._thread_pool.setMaxThreadCount(1)
        self._active_task_id = ""
        self._last_task_id = ""
        self._status = "剪贴板不会自动读取；请先由用户明确点击读取。"

    @Property("QVariantList", constant=True)
    def operationOptions(self) -> list[dict[str, str]]:
        from super_brain.clipboard import TRANSFORM_OPERATION_LABELS
        return [
            {"id": key, "label": label}
            for key, label in TRANSFORM_OPERATION_LABELS.items()
        ]

    @Property(bool, notify=changed)
    def transformEnabled(self) -> bool:
        return self._tasks is not None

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
        try:
            from super_brain.clipboard import ClipboardOperationError

            snapshot = self._backend_factory().read_snapshot()
            token = secrets.token_urlsafe(24)
            self._snapshots.clear()
            self._snapshots[token] = snapshot
            self._status = "已按用户请求读取一次纯文本；正文仅在当前界面内存中。"
            return {
                "success": True, "text": snapshot.text,
                "byte_count": snapshot.byte_count, "snapshot_token": token,
            }
        except ClipboardOperationError as exc:
            self._snapshots.clear()
            self._status = str(exc)
            return {"success": False, "code": exc.category, "message": str(exc)}
        except Exception:
            self._snapshots.clear()
            self._status = "系统剪贴板暂不可读取；没有显示内容。"
            return {"success": False, "code": "read_failed",
                    "message": "系统剪贴板暂不可读取；没有显示内容。"}

    @Slot(str, "QVariantList", result="QVariant")
    def previewTransform(self, snapshot_token: str, operations: list[str]) -> dict[str, object]:
        snapshot = self._snapshots.get(str(snapshot_token))
        if snapshot is None or self._tasks is None:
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
        if self._active_task_id or self._tasks is None or self._clipboard_service is None:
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
        if task_id != self._active_task_id:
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
        if self._active_task_id:
            self._status = "剪贴板写回仍在执行；主窗口关闭等待任务与审计完成。"
            self.changed.emit()
            return False
        for token in tuple(self._transform_previews):
            self.cancelTransformPreview(token)
        self._snapshots.clear()
        return True

    def close(self) -> bool:
        if not self.prepareClose():
            return False
        return bool(self._thread_pool.waitForDone(1000))

    @Slot(str, result=bool)
    def discardSnapshot(self, token: str) -> bool:
        """Invalidate a page-local preview without touching the system clipboard."""
        return self._snapshots.pop(str(token), None) is not None

    def _write_from_snapshot(self, token: str, replacement: str) -> dict[str, object]:
        snapshot = self._snapshots.pop(str(token), None)
        if snapshot is None:
            return {"success": False, "code": "stale_preview",
                    "message": "预览已过期；请重新读取后再操作。"}
        try:
            from super_brain.clipboard import ClipboardOperationError
            self._backend_factory().write_if_unchanged(snapshot.digest, replacement)
            self._status = "系统剪贴板已按当前有效预览更新。"
            self.changed.emit()
            return {"success": True, "code": "written",
                    "message": "系统剪贴板已按当前有效预览更新。"}
        except ClipboardOperationError as exc:
            self._status = str(exc)
            self.changed.emit()
            return {"success": False, "code": exc.category, "message": str(exc)}
        except Exception:
            self._status = "系统剪贴板未能安全更新；状态需要重新读取确认。"
            self.changed.emit()
            return {"success": False, "code": "write_failed",
                    "message": "系统剪贴板未能安全更新；状态需要重新读取确认。"}

    @Slot(str, result="QVariant")
    def copyPreview(self, token: str) -> dict[str, object]:
        snapshot = self._snapshots.get(str(token))
        if snapshot is None:
            return {"success": False, "code": "stale_preview",
                    "message": "预览已过期；请重新读取后再操作。"}
        return self._write_from_snapshot(str(token), snapshot.text)

    @Slot(str, result="QVariant")
    def clearClipboard(self, token: str) -> dict[str, object]:
        return self._write_from_snapshot(token, "")
