"""QML-facing controller for the bounded command search and safe navigation."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import Property, QObject, Signal, Slot

from workspace_core_bridge import WorkspaceCoreBridge

if TYPE_CHECKING:
    from domain.command_navigation import CommandNavigation


class CommandNavigationBridge(QObject):
    changed = Signal()
    featureNavigationRequested = Signal(str, str, str)
    targetNavigationRequested = Signal(str, str, str, str)

    # Reviewed page routes only. These IDs locate a page; they never call a
    # business service or consume execution permission.
    _PAGE_ROUTES = {
        "skill.app.launch": "apps",
        "skill.directory.open": "files",
        "skill.workspace.launch": "workspace",
        "skill.desktop.window.switch": "running-windows",
        "skill.file.search": "files",
        "skill.file.rename": "files",
        "skill.automation.rules": "automation",
        "skill.workflow.engine": "workflow-center",
        "skill.clipboard.transform_text": "clipboard",
        "quick.personal.knowledge": "personal-knowledge",
        "quick.personal.skills": "personal-skills",
        "quick.device.profile": "device",
        "quick.device.trends": "device",
        "quick.diagnostics": "device",
        "quick.device.records": "device",
        "quick.coordination": "coordination",
        "quick.task.logs": "apps",
        "quick.skills": "skills-catalog",
        "quick.scenarios": "coordination",
    }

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
        self._status_override: str | None = None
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
        if self.navigator is None:
            return self._status
        if self._status_override is not None:
            return self._status_override
        return getattr(self.navigator, "status", "") or self._status

    @Property(str, notify=changed)
    def catalogNotice(self) -> str:
        return self.navigator.catalog_notice if self.navigator is not None else ""

    @Slot(str)
    def openPalette(self, source_route: str) -> None:
        self._status_override = None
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
        self._status_override = None
        if self.navigator is not None:
            self.navigator.search(query)
            self.changed.emit()

    @Slot(int)
    def selectResult(self, index: int) -> None:
        self._status_override = None
        if self.navigator is not None:
            self.navigator.select_index(index)
            self.changed.emit()

    @Slot(int)
    def moveSelection(self, offset: int) -> None:
        self._status_override = None
        if self.navigator is not None:
            self.navigator.move_selection(offset)
            self.changed.emit()

    @Slot()
    def confirmSelection(self) -> None:
        if self.navigator is None:
            self.changed.emit()
            return
        selected = self.navigator.selected_result
        if selected is not None and selected.is_workspace and self.shell is not None:
            same_page_dirty_retarget = (
                self.shell.currentPage == "workspace"
                and self.workspace_core is not None
                and self.workspace_core.dirty
                and str(selected.workspace_id) != str(self.workspace_core.selectedId)
            )
            prepared = (
                self.shell.prepare_retarget_navigation("workspace")
                if same_page_dirty_retarget
                else self.shell.prepare_navigation("workspace")
            )
            if not prepared:
                self._blocked_navigation_action = "select"
                self.changed.emit()
                return
        if selected is not None and getattr(selected, "target_type", None) == "ui_feature":
            route = str(getattr(selected, "feature_route", "") or "")
            section = str(getattr(selected, "feature_section", "") or "")
            if not route:
                self._status_override = "稳定功能入口无法核验；没有导航或调用业务服务。"
            elif route == "commands":
                self._status_override = "快捷命令面板已打开；可以继续输入中文功能名称。"
            else:
                self.featureNavigationRequested.emit(route, section, str(selected.name))
                return
            self._palette_open = False
            self._restore_focus = True
            self.changed.emit()
            return
        if selected is not None and getattr(selected, "target_type", None) in {
            "application", "directory", "workflow",
        }:
            latest, error = self.navigator.validate_dynamic_target(selected)
            if latest is None:
                self._status_override = str(error)
                self.changed.emit()
                return
            route = {
                "application": "workspace",
                "directory": "files",
                "workflow": "workflow-center",
            }[str(latest.target_type)]
            self.targetNavigationRequested.emit(
                route, str(latest.target_id), str(latest.target_type), str(latest.name),
            )
            return
        if selected is not None and not selected.is_workspace:
            route = self._PAGE_ROUTES.get(selected.command_id)
            if route is None:
                self._status_override = "该目录命令没有审核过的页面入口；没有执行或导航。"
                self.changed.emit()
                return
            if self.shell is None or not self.shell.navigate(route):
                self._status_override = "页面导航被现有安全守卫阻止；没有调用业务服务。"
                self._blocked_navigation_action = ""
                self.changed.emit()
                return
            state = selected.to_dict().get("availability", "功能状态暂不可用")
            self._status_override = (
                f"已定位到“{selected.name}”页面。{state}；本次只导航，没有执行命令或改变权限。"
            )
            self._return_available = True
            self._palette_open = False
            self._restore_focus = False
            self.changed.emit()
            return
        self._status_override = None
        self._blocked_navigation_action = ""
        decision = self.navigator.confirm_selection()
        if decision.navigated:
            if self.workspace_core is not None:
                self.workspace_core.set_navigation_status(decision.message)
            if self.shell is not None and not self.shell.navigate_prepared("workspace"):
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

    @Slot(bool, str)
    def completeFeatureNavigation(self, succeeded: bool, label: str) -> None:
        safe_label = str(label or "功能入口")[:96]
        self._status_override = (
            f"已定位到“{safe_label}”；本次只导航，功能仍按页面显示的状态和权限执行。"
            if succeeded else
            f"“{safe_label}”的导航请求未完成或被现有守卫阻止；没有调用业务操作。"
        )
        self._palette_open = False
        self._restore_focus = bool(not succeeded)
        self._return_available = bool(succeeded)
        self._blocked_navigation_action = ""
        self.changed.emit()

    @Slot(bool, bool, str)
    def completeTargetNavigation(self, opened: bool, located: bool, label: str) -> None:
        safe_label = str(label or "已登记对象")[:96]
        self._status_override = (
            f"已打开“{safe_label}”详情；对象选择经过页面内再次核验。"
            "本次只导航，没有启动、打开文件或执行工作流。"
            if opened and located else
            f"已打开“{safe_label}”所属页面，但对象已失效或当前不可用；"
            "未执行任何操作，请在页面查看状态。"
            if opened else
            f"“{safe_label}”的导航被现有离页守卫阻止；当前页面与草稿保持不变。"
        )
        self._return_available = bool(opened)
        self._palette_open = False if opened else self._palette_open
        self._restore_focus = not opened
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
        if self.shell is not None and not self.shell.navigate_prepared(route):
            self.changed.emit()
            return
        self.navigator.open_palette(route)
        self._status_override = None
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
