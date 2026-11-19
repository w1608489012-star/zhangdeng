"""Narrow Qt bridge for fixed isolated application execution scenarios."""
from __future__ import annotations

import secrets
from typing import TYPE_CHECKING

from PySide6.QtCore import QObject, Property, Signal, Slot

if TYPE_CHECKING:
    from domain.application_execution_lab import ApplicationExecutionLabAdapter


class ApplicationExecutionLabBridge(QObject):
    changed = Signal()

    def __init__(self, adapter: ApplicationExecutionLabAdapter | None = None, parent=None) -> None:
        super().__init__(parent)
        self._adapter = adapter

    @Property(bool, notify=changed)
    def enabled(self) -> bool:
        return bool(self._adapter and self._adapter.enabled)

    @Property(bool, notify=changed)
    def available(self) -> bool:
        return bool(self._adapter and self._adapter.available)

    @Property(str, notify=changed)
    def modeNotice(self) -> str:
        return (self._adapter.mode_notice if self._adapter is not None else
                "固定测试替身模拟仅在专属隔离模式中启用；当前没有执行入口。")

    @Property(str, notify=changed)
    def status(self) -> str:
        return (self._adapter.status if self._adapter is not None else
                "模拟执行未启用；没有创建任务或读取应用任务历史。")

    @Property("QVariantMap", notify=changed)
    def preview(self) -> dict[str, object]:
        return self._adapter.preview if self._adapter is not None else {}

    @Property(bool, notify=changed)
    def previewOpen(self) -> bool:
        return bool(self._adapter and self._adapter.preview_open)

    @Property(bool, notify=changed)
    def confirmationVisible(self) -> bool:
        return bool(self._adapter and self._adapter.confirmation_open)

    @Property("QVariantList", notify=changed)
    def history(self) -> list[dict[str, str]]:
        return self._adapter.history if self._adapter is not None else []

    @Property(bool, notify=changed)
    def historyTruncated(self) -> bool:
        return bool(self._adapter and self._adapter.history_truncated)

    @Property(str, notify=changed)
    def historyNotice(self) -> str:
        return self._adapter.history_notice if self._adapter is not None else ""

    @Property(bool, notify=changed)
    def recoveryAvailable(self) -> bool:
        return bool(self._adapter and self._adapter.recovery_available)

    @Property("QVariantList", notify=changed)
    def scenarios(self) -> list[dict[str, str]]:
        return self._adapter.scenarios if self._adapter is not None else []

    @Property(bool, notify=changed)
    def closeDecisionRequired(self) -> bool:
        return bool(self._adapter and self._adapter.close_decision_required)

    @Property(str, notify=changed)
    def closePrompt(self) -> str:
        return self._adapter.close_prompt if self._adapter is not None else ""

    @Slot(str, str)
    def prepareSimulation(self, candidate_token: str, scenario: str) -> None:
        if self._adapter is not None:
            self._adapter.prepare_simulation(candidate_token, scenario)
        self.changed.emit()

    @Slot(str, bool)
    def confirmSimulation(self, token: str, acknowledge_warning: bool) -> None:
        if self._adapter is None or not self._matches(token):
            return
        self._adapter.confirm_simulation(token, bool(acknowledge_warning))
        self.changed.emit()

    @Slot()
    def openConfirmation(self) -> None:
        if self._adapter is not None:
            self._adapter.open_confirmation()
        self.changed.emit()

    @Slot(str)
    def cancelPreview(self, token: str) -> None:
        if self._adapter is not None and self._matches(token):
            self._adapter.cancel_preview(token)
            self.changed.emit()

    @Slot()
    def refreshHistory(self) -> None:
        if self._adapter is not None:
            self._adapter.refresh_history()
        self.changed.emit()

    @Slot()
    def recoverReadOnly(self) -> None:
        if self._adapter is not None:
            self._adapter.recover_read_only()
        self.changed.emit()

    @Slot()
    def cancelUnattempted(self) -> None:
        if self._adapter is not None:
            self._adapter.cancel_unattempted()
        self.changed.emit()

    @Slot(bool)
    def setPageActive(self, active: bool) -> None:
        if self._adapter is not None:
            self._adapter.set_page_active(bool(active))
        self.changed.emit()

    @Slot(result=bool)
    def prepareClose(self) -> bool:
        result = self._adapter.prepare_close() if self._adapter is not None else True
        self.changed.emit()
        return result

    @Slot(result=bool)
    def confirmAbandonTemporaryRecord(self) -> bool:
        result = self._adapter.confirm_abandon_temporary_record() if self._adapter is not None else False
        self.changed.emit()
        return result

    @Slot(result=bool)
    def invalidateOnShutdown(self) -> bool:
        if self._adapter is None:
            result = True
        else:
            self._adapter.set_page_active(False)
            result = self._adapter.prepare_close()
        self.changed.emit()
        return result

    def _matches(self, token: str) -> bool:
        if self._adapter is None or not token:
            return False
        current = self._adapter.preview.get("token", "")
        return bool(current and secrets.compare_digest(str(current), token))
