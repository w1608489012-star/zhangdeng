"""Read-only Qt bridge for synthetic file task history."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import Property, QObject, Signal, Slot

if TYPE_CHECKING:
    from domain.file_task_history import FileTaskHistoryAdapter


class FileTaskHistoryBridge(QObject):
    changed = Signal()

    def __init__(self, adapter: FileTaskHistoryAdapter | None = None,
                 search_bridge=None, parent=None):
        super().__init__(parent)
        self.adapter = adapter
        self.search_bridge = search_bridge
        self._closed = False
        self._disabled_status = (
            "文件历史仅在显式临时文件实验中可用；当前模式没有读取文件任务记录。"
        )
        if self.search_bridge is not None:
            self.search_bridge.changed.connect(self._on_search_changed)

    @Property(bool, notify=changed)
    def enabled(self) -> bool:
        return self.adapter is not None and not self._closed

    @Property("QVariantList", notify=changed)
    def entries(self) -> list[dict[str, object]]:
        return list(self.adapter.entries) if self.adapter is not None else []

    @Property("QVariantMap", notify=changed)
    def selectedDetail(self) -> dict[str, object]:
        return self.adapter.selected_detail if self.adapter is not None else {}

    @Property(str, notify=changed)
    def status(self) -> str:
        if self.adapter is None:
            return self._disabled_status
        return self.adapter.status

    @Property(bool, notify=changed)
    def hasMore(self) -> bool:
        return bool(self.adapter and self.adapter.has_more)

    @Property(bool, notify=changed)
    def canRefresh(self) -> bool:
        return bool(self.adapter and not self._closed and self.adapter.can_refresh)

    @Slot()
    def refresh(self) -> None:
        if self.adapter is not None and not self._closed:
            self.adapter.refresh()
            self.changed.emit()

    @Slot(str)
    def selectEntry(self, selection_key: str) -> None:
        if self.adapter is not None and not self._closed:
            self.adapter.select_entry(selection_key)
            self.changed.emit()

    @Slot()
    def clearSelection(self) -> None:
        if self.adapter is not None and not self._closed:
            self.adapter.clear_selection()
            self.changed.emit()

    @Slot()
    def _on_search_changed(self) -> None:
        if self.adapter is not None and not self._closed:
            self.adapter.clear_selection()
            self.changed.emit()

    @Slot()
    def shutdown(self) -> None:
        if self._closed:
            return
        self._closed = True
        if self.adapter is not None:
            self.adapter.close()
        self.changed.emit()
