"""Qt-facing adapter for the SHELL01 in-memory domain state."""

from __future__ import annotations

from PySide6.QtCore import QObject, Property, Signal, Slot

from domain.workspace_state import ROUTES, WorkspaceState, load_fixture


class ShellBridge(QObject):
    changed = Signal()

    def __init__(self):
        super().__init__()
        self.fixture = load_fixture()
        self.workspace = WorkspaceState.from_fixture(self.fixture)
        self._current_page = "home"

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

    @Slot(str)
    def navigate(self, route: str) -> None:
        if route in ROUTES:
            self._current_page = route
            self.changed.emit()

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
