"""QML-facing controller for the bounded command search and safe navigation."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import Property, QObject, Signal, Slot

from workspace_core_bridge import WorkspaceCoreBridge

if TYPE_CHECKING:
    from domain.command_navigation import CommandNavigation


class CommandNavigationBridge(QObject):
    changed = Signal()

    def __init__(
        self,
        navigator: CommandNavigation | None = None,
        workspace_core: WorkspaceCoreBridge | None = None,
        shell=None,
        parent=None,
    ):
        super().__init__(parent)
        self.navigator = navigator
        self.workspace_core = workspace_core
        self.shell = shell
        self._palette_open = False
        self._restore_focus = True
        self._return_available = False
        self._blocked_navigation_action = ""
        self._source_route = "home"
        self._status = (
            "输入关键词，在已审核的本地命令目录中查找。"
            if navigator is not None
            else "当前演示模式未连接本地命令目录；没有读取或执行真实内容。"
        )

    @Property(bool, notify=changed)
    def enabled(self) -> bool:
        return self.navigator is not None

    @Property(bool, notify=changed)
    def paletteOpen(self) -> bool:
        return self._palette_open

    @Property(bool, notify=changed)
    def restoreFocus(self) -> bool:
        return self._restore_focus

    @Property(bool, notify=changed)
    def returnAvailable(self) -> bool:
        return self._return_available

    @Property(str, notify=changed)
    def blockedNavigationAction(self) -> str:
        return self._blocked_navigation_action

    @Property(str, notify=changed)
    def query(self) -> str:
        return self.navigator.query if self.navigator is not None else ""

    @Property("QVariantList", notify=changed)
    def results(self) -> list[dict[str, object]]:
        if self.navigator is None:
            return []
        return [row.to_dict() for row in self.navigator.results]

    @Property(int, notify=changed)
    def resultCount(self) -> int:
        return self.navigator.result_count if self.navigator is not None else 0

    @Property(int, notify=changed)
    def selectedIndex(self) -> int:
        return self.navigator.selected_index if self.navigator is not None else -1

    @Property(str, notify=changed)
    def selectedCommandId(self) -> str:
        return (self.navigator.selected_command_id or "") if self.navigator is not None else ""

    @Property(str, notify=changed)
    def selectedWorkspaceId(self) -> str:
        return (self.navigator.selected_workspace_id or "") if self.navigator is not None else ""

    @Property(str, notify=changed)
    def sourceRoute(self) -> str:
        return self.navigator.source_route if self.navigator is not None else self._source_route

    @Property(str, notify=changed)
    def status(self) -> str:
        return self.navigator.status if self.navigator is not None else self._status

    @Property(str, notify=changed)
    def catalogNotice(self) -> str:
        return self.navigator.catalog_notice if self.navigator is not None else ""

    @Slot(str)
    def openPalette(self, source_route: str) -> None:
        self._source_route = source_route
        self._restore_focus = True
        if self.navigator is None:
            self._status = (
                "当前演示模式未连接本地命令目录；没有读取或执行真实内容。"
            )
        else:
            self.navigator.open_palette(source_route)
            self._source_route = self.navigator.source_route
        self._blocked_navigation_action = ""
        self._palette_open = True
        self.changed.emit()

    @Slot(str)
    def updateQuery(self, query: str) -> None:
        if self.navigator is not None:
            self.navigator.search(query)
            self.changed.emit()

    @Slot(int)
    def selectResult(self, index: int) -> None:
        if self.navigator is not None:
            self.navigator.select_index(index)
            self.changed.emit()

    @Slot(int)
    def moveSelection(self, offset: int) -> None:
        if self.navigator is not None:
            self.navigator.move_selection(offset)
            self.changed.emit()

    @Slot()
    def confirmSelection(self) -> None:
        if self.navigator is None:
            self.changed.emit()
            return
        selected = self.navigator.selected_result
        if (
            selected is not None and selected.is_workspace and self.shell is not None
            and not self.shell.prepare_navigation("workspace")
        ):
            self._blocked_navigation_action = "select"
            self.changed.emit()
            return
        self._blocked_navigation_action = ""
        decision = self.navigator.confirm_selection()
        if decision.navigated:
            if self.workspace_core is not None:
                self.workspace_core.set_navigation_status(decision.message)
            if self.shell is not None and not self.shell.navigate("workspace"):
                self.changed.emit()
                return
            self._return_available = True
            self._palette_open = False
            self._restore_focus = False
        self.changed.emit()

    @Slot()
    def closePalette(self) -> None:
        self._palette_open = False
        self._restore_focus = True
        self._blocked_navigation_action = ""
        self.changed.emit()

    @Slot()
    def returnToSearch(self) -> None:
        if self.navigator is None or not self._return_available:
            return
        route = self.navigator.source_route
        if self.shell is not None and not self.shell.prepare_navigation(route):
            self._blocked_navigation_action = "return"
            self.changed.emit()
            return
        self._blocked_navigation_action = ""
        if self.shell is not None and not self.shell.navigate(route):
            self.changed.emit()
            return
        self.navigator.open_palette(route)
        self._source_route = self.navigator.source_route
        self._palette_open = True
        self._restore_focus = False
        self.changed.emit()

    @Slot(result=bool)
    def resumeBlockedNavigation(self) -> bool:
        action = self._blocked_navigation_action
        if action not in {"select", "return"}:
            return False
        self._blocked_navigation_action = ""
        if action == "select":
            before = self.shell.currentPage if self.shell is not None else ""
            self.confirmSelection()
            resumed = self.shell is not None and self.shell.currentPage != before
        else:
            before = self.shell.currentPage if self.shell is not None else ""
            self.returnToSearch()
            resumed = self.shell is not None and self.shell.currentPage != before
        self.changed.emit()
        return bool(resumed)

    @Slot()
    def clearBlockedNavigation(self) -> None:
        if self._blocked_navigation_action:
            self._blocked_navigation_action = ""
            self.changed.emit()
