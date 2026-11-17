"""Narrow QML bridge for explicit, persisted and non-executing plan previews."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import Property, QObject, Signal, Slot

if TYPE_CHECKING:
    from domain.plan_preview import PlanPreviewAdapter


class PlanPreviewBridge(QObject):
    changed = Signal()

    def __init__(self, adapter: PlanPreviewAdapter | None = None, parent=None):
        super().__init__(parent)
        self.adapter = adapter
        self.coordinator = None
        self._disabled_status = (
            "启动前计划仅在 --dev-isolated-db --dev-plan-lab 显式启用。"
            "默认模式不加载 V1 服务或数据库。"
        )

    @Property(bool, notify=changed)
    def enabled(self) -> bool:
        return self.adapter is not None

    @Property(str, notify=changed)
    def status(self) -> str:
        return self.adapter.status if self.adapter is not None else self._disabled_status

    @Property(str, notify=changed)
    def lifecycle(self) -> str:
        return self.adapter.lifecycle if self.adapter is not None else "disabled"

    @Property(bool, notify=changed)
    def hasPreview(self) -> bool:
        return bool(self.adapter and self.adapter.has_preview)

    @Property(bool, notify=changed)
    def belongsToSelectedWorkspace(self) -> bool:
        return bool(self.adapter and self.adapter.belongs_to_selected_workspace)

    @Property(bool, notify=changed)
    def canGenerate(self) -> bool:
        return bool(self.adapter and self.adapter.can_generate)

    @Property(bool, notify=changed)
    def canCancel(self) -> bool:
        return bool(self.adapter and self.adapter.can_cancel)

    @Property(bool, notify=changed)
    def canRecheck(self) -> bool:
        return bool(self.adapter and self.adapter.can_recheck)

    @Property(str, notify=changed)
    def workspaceIdShort(self) -> str:
        view = self.adapter.view if self.adapter is not None else None
        return view.workspace_id_short if view else ""

    @Property(str, notify=changed)
    def workspaceName(self) -> str:
        view = self.adapter.view if self.adapter is not None else None
        return view.workspace_name if view else ""

    @Property(int, notify=changed)
    def workspaceVersion(self) -> int:
        view = self.adapter.view if self.adapter is not None else None
        return view.workspace_version if view else 0

    @Property(str, notify=changed)
    def deviceState(self) -> str:
        view = self.adapter.view if self.adapter is not None else None
        return view.device_state if view else "unknown"

    @Property(bool, notify=changed)
    def hasDeviceWarning(self) -> bool:
        view = self.adapter.view if self.adapter is not None else None
        return view.has_device_warning if view else False

    @Property(bool, notify=changed)
    def draftExcluded(self) -> bool:
        view = self.adapter.view if self.adapter is not None else None
        return view.draft_excluded if view else False

    @Property(bool, notify=changed)
    def stale(self) -> bool:
        view = self.adapter.view if self.adapter is not None else None
        return view.stale if view else False

    @Property("QVariantList", notify=changed)
    def items(self) -> list[dict[str, object]]:
        view = self.adapter.view if self.adapter is not None else None
        return [item.to_dict() for item in view.items] if view else []

    @Slot()
    def generate(self) -> None:
        if self.adapter is not None:
            self._run_plan_action(self.adapter.generate)
            self.changed.emit()

    @Slot()
    def cancelPlan(self) -> None:
        if self.adapter is not None:
            self._run_plan_action(self.adapter.cancel)
            self.changed.emit()

    @Slot()
    def recheck(self) -> None:
        if self.adapter is not None:
            self.adapter.recheck()
            self.changed.emit()

    @Slot()
    def leavePage(self) -> None:
        if self.adapter is not None:
            self.adapter.leave_page()
            self.changed.emit()

    @Slot()
    def shutdown(self) -> None:
        if self.adapter is not None:
            self.adapter.shutdown()
            self.changed.emit()

    def set_coordinator(self, coordinator) -> None:
        if coordinator is not None and coordinator.plan_adapter is not self.adapter:
            raise ValueError("PlanPreviewBridge and WorkspaceCoordinator must share PlanPreviewAdapter")
        self.coordinator = coordinator

    def notify_changed(self) -> None:
        self.changed.emit()

    def _run_plan_action(self, operation) -> None:
        if self.coordinator is None:
            operation()
        else:
            self.coordinator.run_plan_action(operation)
