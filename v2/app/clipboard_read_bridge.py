"""Narrow Qt bridge for explicit, compare-and-swap clipboard actions."""

from __future__ import annotations

import secrets
from typing import Callable

from PySide6.QtCore import QObject, Slot


class ClipboardReadBridge(QObject):
    """Read and write only after explicit calls; clipboard text stays in memory."""

    def __init__(self, backend_factory: Callable[[], object] | None = None, parent=None):
        super().__init__(parent)
        self._backend_factory = backend_factory or self._default_backend
        self._snapshots: dict[str, object] = {}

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
            return {
                "success": True, "text": snapshot.text,
                "byte_count": snapshot.byte_count, "snapshot_token": token,
            }
        except ClipboardOperationError as exc:
            self._snapshots.clear()
            return {"success": False, "code": exc.category, "message": str(exc)}
        except Exception:
            self._snapshots.clear()
            return {"success": False, "code": "read_failed",
                    "message": "系统剪贴板暂不可读取；没有显示内容。"}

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
            return {"success": True, "code": "written",
                    "message": "系统剪贴板已按当前有效预览更新。"}
        except ClipboardOperationError as exc:
            return {"success": False, "code": exc.category, "message": str(exc)}
        except Exception:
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

