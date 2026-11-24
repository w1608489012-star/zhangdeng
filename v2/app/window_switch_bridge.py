"""Narrow Qt bridge for the explicit fixed-substitute window lab."""
from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import QObject, Property, Signal, Slot

if TYPE_CHECKING:
    from domain.window_switch_lab import WindowSwitchLabAdapter


class WindowSwitchLabBridge(QObject):
    changed = Signal()

    def __init__(self, adapter: WindowSwitchLabAdapter | None = None, shell=None, parent=None):
        super().__init__(parent)
        self.adapter = adapter
        self.shell = shell
        self._page_active = False
        if self.shell is not None:
            self.shell.add_navigation_guard(self._before_navigation)

    @Property(bool, notify=changed)
    def enabled(self) -> bool:
        return bool(self.adapter and self.adapter.enabled)

    @Property(bool, notify=changed)
    def liveMode(self) -> bool:
        return bool(self.adapter and self.adapter.live_mode)

    @Property(str, notify=changed)
    def status(self) -> str:
        return self.adapter.status if self.adapter else "当前模式未连接窗口实验；不会读取真实桌面。"

    @Property(str, notify=changed)
    def modeNotice(self) -> str:
        return self.adapter.mode_notice if self.adapter else (
            "运行窗口实验仅在显式隔离模式启用；当前不扫描真实窗口、不恢复或激活窗口。"
        )

    @Property("QVariantList", notify=changed)
    def windowRows(self) -> list[dict[str, object]]:
        return self.adapter.window_rows if self.adapter else []

    @Property("QVariantList", notify=changed)
    def workspaceRows(self) -> list[dict[str, object]]:
        return self.adapter.workspace_rows if self.adapter else []

    @Property("QVariantList", notify=changed)
    def scenarioOptions(self) -> list[dict[str, str]]:
        return self.adapter.scenario_options if self.adapter else []

    @Property(str, notify=changed)
    def scenario(self) -> str:
        return self.adapter.scenario if self.adapter else "disabled"

    @Property(str, notify=changed)
    def viewMode(self) -> str:
        return self.adapter.view_mode if self.adapter else "all"

    @Property(str, notify=changed)
    def query(self) -> str:
        return self.adapter.query if self.adapter else ""

    @Property(str, notify=changed)
    def selectedToken(self) -> str:
        return self.adapter.selected_token if self.adapter else ""

    @Property(str, notify=changed)
    def selectedWorkspaceToken(self) -> str:
        return self.adapter.selected_workspace_token if self.adapter else ""

    @Property("QVariantMap", notify=changed)
    def selected(self) -> dict[str, object]:
        return self.adapter.selected if self.adapter else {}

    @Property("QVariantMap", notify=changed)
    def preview(self) -> dict[str, str]:
        return self.adapter.preview if self.adapter else {}

    @Property(bool, notify=changed)
    def previewOpen(self) -> bool:
        return bool(self.adapter and self.adapter.preview_open)

    @Property("QVariantList", notify=changed)
    def historyRows(self) -> list[dict[str, str]]:
        return self.adapter.history_rows if self.adapter else []

    @Property(bool, notify=changed)
    def historyTruncated(self) -> bool:
        return bool(self.adapter and self.adapter.history_truncated)

    @Property(str, notify=changed)
    def historyNotice(self) -> str:
        return self.adapter.history_notice if self.adapter else ""

    @Property(bool, notify=changed)
    def listingPartial(self) -> bool:
        return bool(self.adapter and self.adapter.listing_partial)

    @Property(str, notify=changed)
    def listingNotice(self) -> str:
        return self.adapter.listing_notice if self.adapter else "当前没有读取窗口列表。"

    @Property("QVariantMap", notify=changed)
    def lastResult(self) -> dict[str, str]:
        return self.adapter.last_result if self.adapter else {}

    @Property(bool, notify=changed)
    def unresolved(self) -> bool:
        return bool(self.adapter and self.adapter.unresolved)

    @Property(str, notify=changed)
    def closePrompt(self) -> str:
        return self.adapter.close_prompt if self.adapter else ""

    @Property(int, notify=changed)
    def backendActivationCount(self) -> int:
        return self.adapter.backend_activation_count if self.adapter else 0

    @Slot()
    def refresh(self) -> None:
        if self.adapter:
            self.adapter.refresh()
            self.changed.emit()

    @Slot()
    def refreshWorkspaceRuntime(self) -> None:
        if self.adapter:
            self.adapter.refresh_workspace_runtime()
            self.changed.emit()

    @Slot(str)
    def setScenario(self, scenario: str) -> None:
        if self.adapter:
            self.adapter.set_scenario(scenario)
            self.changed.emit()

    @Slot(str)
    def setSearchQuery(self, value: str) -> None:
        if self.adapter:
            self.adapter.set_search_query(value)
            self.changed.emit()

    @Slot(str)
    def setViewMode(self, value: str) -> None:
        if self.adapter:
            self.adapter.set_view_mode(value)
            self.changed.emit()

    @Slot(str)
    def selectWorkspace(self, token: str) -> None:
        if self.adapter:
            self.adapter.select_workspace(token)
            self.changed.emit()

    @Slot()
    def showAllWindows(self) -> None:
        if self.adapter:
            self.adapter.show_all_windows()
            self.changed.emit()

    @Slot(str)
    def selectWindow(self, token: str) -> None:
        if self.adapter:
            self.adapter.select_window(token)
            self.changed.emit()

    @Slot(str)
    def preparePreview(self, token: str) -> None:
        if self.adapter:
            self.adapter.prepare_preview(token)
            self.changed.emit()

    @Slot(str)
    def cancelPreview(self, token: str) -> None:
        if self.adapter:
            self.adapter.cancel_preview(token)
            self.changed.emit()

    @Slot(str)
    def confirmSwitch(self, token: str) -> None:
        if self.adapter:
            self.adapter.confirm_switch(token)
            self.changed.emit()

    @Slot()
    def refreshHistory(self) -> None:
        if self.adapter:
            self.adapter.refresh_history()
            self.changed.emit()

    @Slot()
    def cancelUnattempted(self) -> None:
        if self.adapter:
            self.adapter.cancel_unattempted()
            self.changed.emit()

    @Slot(bool)
    def setPageActive(self, active: bool) -> None:
        self._page_active = bool(active)
        if self.adapter:
            self.adapter.set_page_active(self._page_active)
            self.changed.emit()

    @Slot(result=bool)
    def prepareClose(self) -> bool:
        result = self.adapter.prepare_close() if self.adapter else True
        self.changed.emit()
        return result

    @Slot(result=bool)
    def confirmAbandonTemporaryRecord(self) -> bool:
        result = bool(self.adapter and self.adapter.confirm_abandon())
        self.changed.emit()
        return result

    def invalidateOnShutdown(self) -> bool:
        return self.prepareClose()

    def _before_navigation(self) -> bool:
        allowed = self.prepareClose()
        if not allowed and self.adapter is not None:
            self.adapter.navigation_blocked()
            self.changed.emit()
        return allowed
