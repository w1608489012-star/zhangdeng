"""Narrow QML bridge for read-only, current-workspace task history."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import Property, QObject, Signal, Slot

if TYPE_CHECKING:
    from domain.workspace_history import WorkspaceHistoryAdapter


class WorkspaceHistoryBridge(QObject):
    changed = Signal()

    def __init__(self, adapter: WorkspaceHistoryAdapter | None = None, parent=None):
        super().__init__(parent)
        self.adapter = adapter
        self._disabled_status = "当前模式尚未接入任务历史；没有读取记录。"

    @Property(bool, notify=changed)
    def enabled(self) -> bool:
        return self.adapter is not None

    @Property(str, notify=changed)
    def workspaceId(self) -> str:
        return self.adapter.workspace_id if self.adapter is not None else ""

    @Property(str, notify=changed)
    def status(self) -> str:
        return self.adapter.status if self.adapter is not None else self._disabled_status

    @Property("QVariantList", notify=changed)
    def runs(self) -> list[dict[str, object]]:
        if self.adapter is None:
            return []
        return [row.to_dict() for row in self.adapter.runs]

    @Property(bool, notify=changed)
    def hasSelection(self) -> bool:
        return bool(self.adapter and self.adapter.has_selection)

    @Property(bool, notify=changed)
    def detailIsLatestForCurrentWorkspace(self) -> bool:
        return bool(self.adapter and self.adapter.detail_is_latest_for_current_workspace)

    @Property(str, notify=changed)
    def detailStatus(self) -> str:
        detail = self.adapter.detail if self.adapter is not None else None
        return detail.status_text if detail is not None else "选择一条当前工作空间的记录查看详情。"

    @Property(str, notify=changed)
    def detailConsistency(self) -> str:
        detail = self.adapter.detail if self.adapter is not None else None
        return detail.consistency if detail is not None else "none"

    @Property(str, notify=changed)
    def detailRunIdShort(self) -> str:
        detail = self.adapter.detail if self.adapter is not None else None
        return detail.run_id_short if detail is not None else ""

    @Property(str, notify=changed)
    def detailTaskIdShort(self) -> str:
        detail = self.adapter.detail if self.adapter is not None else None
        return detail.task_id_short if detail is not None else ""

    @Property(int, notify=changed)
    def detailWorkspaceVersion(self) -> int:
        detail = self.adapter.detail if self.adapter is not None else None
        return detail.workspace_version if detail is not None else 0

    @Property(str, notify=changed)
    def detailCreatedAt(self) -> str:
        detail = self.adapter.detail if self.adapter is not None else None
        return detail.created_at if detail is not None else ""

    @Property(str, notify=changed)
    def detailEndedAt(self) -> str:
        detail = self.adapter.detail if self.adapter is not None else None
        return detail.ended_at if detail is not None else ""

    @Property(str, notify=changed)
    def detailRunState(self) -> str:
        detail = self.adapter.detail if self.adapter is not None else None
        return detail.run_state if detail is not None else ""

    @Property(str, notify=changed)
    def detailTaskState(self) -> str:
        detail = self.adapter.detail if self.adapter is not None else None
        return detail.task_state if detail is not None else ""

    @Property(bool, notify=changed)
    def cancellationVerified(self) -> bool:
        detail = self.adapter.detail if self.adapter is not None else None
        return bool(detail and detail.cancellation_verified)

    @Property("QVariantList", notify=changed)
    def items(self) -> list[dict[str, object]]:
        detail = self.adapter.detail if self.adapter is not None else None
        return [item.to_dict() for item in detail.items] if detail is not None else []

    @Property("QVariantList", notify=changed)
    def events(self) -> list[dict[str, object]]:
        detail = self.adapter.detail if self.adapter is not None else None
        return [event.to_dict() for event in detail.events] if detail is not None else []

    @Property("QVariantList", notify=changed)
    def audits(self) -> list[dict[str, object]]:
        detail = self.adapter.detail if self.adapter is not None else None
        return [audit.to_dict() for audit in detail.audits] if detail is not None else []

    @Slot(str)
    def setWorkspaceId(self, workspace_id: str) -> None:
        if self.adapter is not None:
            self.adapter.set_workspace_id(workspace_id)
            self.changed.emit()

    @Slot()
    def refresh(self) -> None:
        if self.adapter is not None:
            self.adapter.refresh()
            self.changed.emit()

    @Slot(str)
    def refreshForWorkspace(self, workspace_id: str) -> None:
        if self.adapter is not None:
            self.adapter.refresh(expected_workspace_id=workspace_id)
            self.changed.emit()

    @Slot(int)
    def selectRun(self, index: int) -> None:
        if self.adapter is not None:
            self.adapter.select_run(index)
            self.changed.emit()

    @Slot(int, str)
    def selectRunForWorkspace(self, index: int, workspace_id: str) -> None:
        if self.adapter is not None:
            self.adapter.select_run(index, expected_workspace_id=workspace_id)
            self.changed.emit()

    @Slot()
    def clearSelection(self) -> None:
        if self.adapter is not None:
            self.adapter.select_run(-1)
            self.changed.emit()
