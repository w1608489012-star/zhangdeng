"""Small Qt bridge for the isolated V1-backed application preview task flow."""
from __future__ import annotations

import secrets
from typing import TYPE_CHECKING

from PySide6.QtCore import QObject, Property, Signal, Slot

if TYPE_CHECKING:
    from domain.application_launch_preview import ApplicationLaunchPreviewAdapter


class ApplicationLaunchPreviewBridge(QObject):
    changed = Signal()

    def __init__(self, adapter: ApplicationLaunchPreviewAdapter | None = None, parent=None) -> None:
        super().__init__(parent)
        self._adapter = adapter

    @Property(bool, notify=changed)
    def enabled(self) -> bool:
        return self._adapter is not None

    @Property(bool, notify=changed)
    def drillAvailable(self) -> bool:
        return bool(self._adapter and self._adapter.drill_available)

    @Property(str, notify=changed)
    def modeNotice(self) -> str:
        if self._adapter is None:
            return "应用启动预览仅在显式隔离应用实验中接入；当前没有创建应用任务。"
        return self._adapter.mode_notice

    @Property(str, notify=changed)
    def status(self) -> str:
        if self._adapter is None:
            return "当前模式未连接启动预览服务；没有创建任务或读取权限历史。"
        return self._adapter.status

    @Property(bool, notify=changed)
    def previewOpen(self) -> bool:
        return bool(self._adapter and self._adapter.preview_open)

    @Property(bool, notify=changed)
    def confirmationVisible(self) -> bool:
        return bool(self._adapter and self._adapter.confirmation_open)

    @Property("QVariantMap", notify=changed)
    def preview(self) -> dict[str, object]:
        return self._adapter.preview if self._adapter is not None else {}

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

    @Property(bool, notify=changed)
    def closeDecisionRequired(self) -> bool:
        return bool(self._adapter and self._adapter.close_decision_required)

    @Property(str, notify=changed)
    def closePrompt(self) -> str:
        return self._adapter.close_prompt if self._adapter is not None else ""

    @Slot(str)
    def preparePreview(self, candidate_token: str) -> None:
        if self._adapter is not None:
            self._adapter.prepare_preview(candidate_token)
        self.changed.emit()

    @Slot(str, bool)
    def confirmAuthorizationDrill(self, token: str, acknowledge_warning: bool) -> None:
        if self._adapter is None or not self._matches_current_preview(token):
            return
        self._adapter.confirm_authorization_drill(token, acknowledge_warning)
        self.changed.emit()

    @Slot(str)
    def cancelPreview(self, token: str) -> None:
        if self._adapter is None or not self._matches_current_preview(token):
            return
        self._adapter.cancel_preview(token)
        self.changed.emit()

    @Slot()
    def openConfirmation(self) -> None:
        if self._adapter is not None:
            self._adapter.open_confirmation()
        self.changed.emit()

    @Slot(str)
    def dismissConfirmation(self, token: str) -> None:
        if self._adapter is not None:
            self._adapter.dismiss_confirmation(token)
            if self._matches_current_preview(token):
                self.changed.emit()

    def _matches_current_preview(self, token: str) -> bool:
        if self._adapter is None or not isinstance(token, str) or not token:
            return False
        current = self._adapter.preview.get("token", "")
        return bool(current and secrets.compare_digest(token, str(current)))

    @Slot()
    def refreshHistory(self) -> None:
        if self._adapter is not None:
            self._adapter.refresh_history()
        self.changed.emit()

    @Slot()
    def recoverCancellation(self) -> None:
        if self._adapter is not None:
            self._adapter.recover_cancellation()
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
        result = (self._adapter.confirm_abandon_temporary_record()
                  if self._adapter is not None else False)
        self.changed.emit()
        return result

    @Slot(result=bool)
    def invalidateOnShutdown(self) -> bool:
        if self._adapter is not None:
            self._adapter.set_page_active(False)
            result = self._adapter.prepare_close()
        else:
            result = True
        self.changed.emit()
        return result
