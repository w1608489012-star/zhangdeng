"""Qt-facing adapter for the SHELL01 in-memory domain state."""

from __future__ import annotations

from typing import Literal

from PySide6.QtCore import QObject, Property, Signal, Slot

from domain.workspace_state import ROUTES, WorkspaceState, load_fixture

SessionMode = Literal["demo", "isolated_workspace", "isolated_planlab", "isolated_filelab"]

_SESSION_MODE_COPY: dict[SessionMode, tuple[str, str, str]] = {
    "demo": (
        "演示数据",
        "当前展示合成示例，仅保存在内存；不连接正式用户数据库、不读取个人文件，也不授权或执行。",
        "内存中的合成示例",
    ),
    "isolated_workspace": (
        "临时测试数据",
        "当前使用临时测试数据库。保存会写入本次会话的临时工作空间数据；正常退出后清理，"
        "崩溃时不保证清理，也不能作为持久审计。"
        "未连接正式用户数据库，不访问个人文件，不授权或执行。",
        "临时数据库 · 保存有写入",
    ),
    "isolated_planlab": (
        "启动前计划实验",
        "当前使用临时测试数据库。保存配置会写入临时工作空间数据；显式生成或取消计划会写入任务、计划和审计记录；"
        "正常退出后清理；崩溃时不保证清理，也不能作为持久审计。"
        "未连接正式用户数据库，不访问个人文件，不授权、不执行。",
        "预览写入临时记录 · 不执行",
    ),
    "isolated_filelab": (
        "临时文件搜索实验",
        "当前使用专属临时数据库与合成目录；初始化会登记合成目录及各自授权状态。显式搜索才会扫描文件名和元数据，"
        "并写入临时任务与搜索审计；只有单独标明可预览的合成目录，才允许显式生成 V1 重命名预览，"
        "其任务、计划和取消审计写入同一临时数据库。不会读取正文、确认执行或修改文件。"
        "正常退出后清理；崩溃时不保证清理，也不能作为持久审计。正式用户目录与正式数据库未接入。",
        "合成目录 · 搜索与预览写临时记录",
    ),
}


class ShellBridge(QObject):
    changed = Signal()

    def __init__(self, session_mode: SessionMode = "demo"):
        super().__init__()
        if session_mode not in _SESSION_MODE_COPY:
            raise ValueError(f"unsupported V2 session mode: {session_mode}")
        self._session_mode: SessionMode = session_mode
        self.fixture = load_fixture()
        self.workspace = WorkspaceState.from_fixture(self.fixture)
        self._current_page = "home"
        self._navigation_guard = None

    @Property(str, notify=changed)
    def sessionMode(self) -> str:
        return self._session_mode

    @Property(str, notify=changed)
    def modeLabel(self) -> str:
        return _SESSION_MODE_COPY[self._session_mode][0]

    @Property(str, notify=changed)
    def modeNotice(self) -> str:
        return _SESSION_MODE_COPY[self._session_mode][1]

    @Property(str, notify=changed)
    def sidebarModeNotice(self) -> str:
        return _SESSION_MODE_COPY[self._session_mode][2]

    @Property(str, notify=changed)
    def currentPage(self) -> str:
        return self._current_page

    @Property(str, notify=changed)
    def status(self) -> str:
        return self.workspace.status

    @Property(str, notify=changed)
    def workspaceName(self) -> str:
        return self.workspace.draft_name

    @Property(str, notify=changed)
    def workspaceDescription(self) -> str:
        return self.workspace.draft_description

    @Property("QVariantList", notify=changed)
    def workspaceTargets(self) -> list[str]:
        return list(self.workspace.draft_targets)

    @Property(str, notify=changed)
    def savedName(self) -> str:
        return self.workspace.saved.name

    @Property(str, notify=changed)
    def savedDescription(self) -> str:
        return self.workspace.saved.description

    @Property("QVariantList", notify=changed)
    def savedTargets(self) -> list[str]:
        return list(self.workspace.saved.targets)

    @Property(bool, notify=changed)
    def dirty(self) -> bool:
        return self.workspace.dirty

    @Property(int, notify=changed)
    def revision(self) -> int:
        return self.workspace.revision

    @Property(bool, notify=changed)
    def hasPreview(self) -> bool:
        return self.workspace.preview is not None

    @Property(bool, notify=changed)
    def previewHasDirtyWarning(self) -> bool:
        return self.workspace.preview_has_dirty_warning

    @Property(int, notify=changed)
    def previewRevision(self) -> int:
        return self.workspace.preview_revision or 0

    @Property(str, notify=changed)
    def previewName(self) -> str:
        return self.workspace.preview.name if self.workspace.preview else ""

    @Property(str, notify=changed)
    def previewDescription(self) -> str:
        return self.workspace.preview.description if self.workspace.preview else ""

    @Property("QVariantList", notify=changed)
    def previewTargets(self) -> list[str]:
        return list(self.workspace.preview.targets) if self.workspace.preview else []

    @Property(str, notify=changed)
    def homeDeviceStatus(self) -> str:
        return self.fixture["home"]["device_status"]

    @Property(str, notify=changed)
    def homeRunStatus(self) -> str:
        return self.fixture["home"]["run_status"]

    @Property(str, notify=changed)
    def homeRecentStatus(self) -> str:
        return self.fixture["home"]["recent_status"]

    @Slot(str, result=bool)
    def navigate(self, route: str) -> bool:
        if route not in ROUTES:
            return False
        if route != self._current_page and self._navigation_guard is not None:
            if not self._navigation_guard():
                return False
        self._current_page = route
        self.changed.emit()
        return True

    def prepare_navigation(self, route: str) -> bool:
        """Run the page-leave guard before a bridge performs its own state change."""
        if route not in ROUTES:
            return False
        if route == self._current_page or self._navigation_guard is None:
            return True
        return bool(self._navigation_guard())

    def set_navigation_guard(self, guard) -> None:
        """Install a narrow owner-side check before leaving a stateful page."""
        self._navigation_guard = guard

    @Slot(str)
    def editName(self, value: str) -> None:
        self.workspace.edit_name(value)
        self.changed.emit()

    @Slot(str)
    def editDescription(self, value: str) -> None:
        self.workspace.edit_description(value)
        self.changed.emit()

    @Slot(int, str)
    def editTarget(self, index: int, value: str) -> None:
        self.workspace.edit_target(index, value)
        self.changed.emit()

    @Slot(int, int)
    def moveTarget(self, index: int, offset: int) -> None:
        self.workspace.move_target(index, offset)
        self.changed.emit()

    @Slot()
    def saveWorkspace(self) -> None:
        self.workspace.save()
        self.changed.emit()

    @Slot()
    def previewWorkspace(self) -> None:
        self.workspace.preview_saved()
        self.changed.emit()
