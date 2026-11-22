"""Explicit, one-shot clipboard text read bridge for the GUI-04 page."""

from __future__ import annotations

from PySide6.QtCore import QObject, Slot


class ClipboardReadBridge(QObject):
    """Read text only when the QML user explicitly invokes ``readText``.

    This object does not subscribe to clipboard change notifications, cache
    content, log content, or provide a write operation.
    """

    @Slot(result="QVariant")
    def readText(self) -> dict[str, object]:
        try:
            from super_brain.clipboard import ClipboardOperationError, WindowsClipboard

            snapshot = WindowsClipboard().read_snapshot()
            return {"success": True, "text": snapshot.text, "byte_count": snapshot.byte_count}
        except ClipboardOperationError as exc:
            return {"success": False, "message": str(exc)}
        except Exception as exc:
            _ = exc
            return {"success": False, "message": "系统剪贴板暂不可读取；没有显示内容。"}

