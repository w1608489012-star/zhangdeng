"""Narrow Qt bridge for the isolated V2 application catalog."""
from __future__ import annotations

import secrets
from typing import TYPE_CHECKING

from PySide6.QtCore import QObject, Property, Signal, Slot

if TYPE_CHECKING:
    from domain.application_catalog import ApplicationCatalogAdapter


class ApplicationCatalogBridge(QObject):
    changed = Signal()

    def __init__(self, adapter: ApplicationCatalogAdapter | None = None, parent=None):
        super().__init__(parent)
        self._adapter = adapter
        self._page_active = False
        self._confirmation_visible = False
        if adapter is not None:
            adapter.set_page_active(False)

    @Property(bool, notify=changed)
    def enabled(self) -> bool:
        return self._adapter is not None

    @Property(str, notify=changed)
    def modeNotice(self) -> str:
        if self._adapter is None:
            return "应用登记与目标授权只在显式隔离应用实验中接入。当前没有扫描、读取或登记真实应用。"
        return self._adapter.session_notice

    @Property(str, notify=changed)
    def status(self) -> str:
        if self._adapter is None:
            return "当前会话未连接应用目录；没有读取或修改任何应用权限。"
        return self._adapter.status

    @Property("QVariantList", notify=changed)
    def candidates(self) -> list[dict[str, object]]:
        return self._adapter.candidates if self._adapter is not None else []

    @Property("QVariantMap", notify=changed)
    def selected(self) -> dict[str, object]:
        return self._adapter.selected if self._adapter is not None else {}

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
    def previewOpen(self) -> bool:
        return bool(self._adapter and self._adapter.preview_open)

    @Property(bool, notify=changed)
    def confirmationVisible(self) -> bool:
        return self._confirmation_visible

    @Property("QVariantMap", notify=changed)
    def preview(self) -> dict[str, str]:
        return self._adapter.preview if self._adapter is not None else {}

    @Slot()
    def refresh(self) -> None:
        self._confirmation_visible = False
        if self._adapter is not None and self._page_active:
            self._adapter.refresh()
        self.changed.emit()

    @Slot(str)
    def selectCandidate(self, token: str) -> None:
        self._confirmation_visible = False
        if self._adapter is not None:
            self._adapter.select_candidate(token)
        self.changed.emit()

    @Slot(str, str)
    def prepareAction(self, token: str, action: str) -> None:
        self._confirmation_visible = False
        if self._adapter is not None:
            self._confirmation_visible = self._adapter.prepare_action(token, action)
        self.changed.emit()

    @Slot(str)
    def confirmAction(self, token: str) -> None:
        if self._adapter is None or not self._matches_current_preview(token):
            return
        self._adapter.confirm_action(token)
        self._confirmation_visible = False
        self.changed.emit()

    @Slot(str)
    def cancelPreview(self, token: str) -> None:
        if self._adapter is None or not self._matches_current_preview(token):
            return
        self._adapter.cancel_preview(token)
        self._confirmation_visible = False
        self.changed.emit()

    @Slot()
    def openConfirmation(self) -> None:
        self._confirmation_visible = bool(self._adapter and self._adapter.open_confirmation())
        self.changed.emit()

    @Slot(str)
    def dismissConfirmation(self, token: str) -> None:
        if not self._matches_current_preview(token):
            return
        self._confirmation_visible = False
        self.changed.emit()

    def _matches_current_preview(self, token: str) -> bool:
        if self._adapter is None or not isinstance(token, str) or not token:
            return False
        current = self._adapter.preview.get("token", "")
        return bool(current and secrets.compare_digest(token, str(current)))

    @Slot(bool)
    def setPageActive(self, active: bool) -> None:
        active = bool(active)
        if self._adapter is not None and active != self._page_active:
            self._adapter.set_page_active(active)
        if not active:
            self._confirmation_visible = False
        self._page_active = active
        self.changed.emit()

    @Slot()
    def invalidateOnShutdown(self) -> None:
        self.setPageActive(False)
