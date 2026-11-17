"""Narrow Qt bridge for the isolated V1-backed workspace configuration mode."""

from __future__ import annotations

from PySide6.QtCore import Property, QObject, Signal, Slot

from domain.workspace_core import WorkspaceEditor, WorkspaceRepository


class WorkspaceCoreBridge(QObject):
    changed = Signal()

    def __init__(
        self, editor: WorkspaceEditor | None = None, *, tasks=None,
        coordinator=None, parent=None,
    ):
        super().__init__(parent)
        self.editor = editor
        self.tasks = tasks
        self.coordinator = coordinator

    @Property(bool, notify=changed)
    def enabled(self) -> bool:
        return self.editor is not None

    @Property("QVariantList", notify=changed)
    def workspaces(self) -> list[dict[str, object]]:
        if self.editor is None:
            return []
        return [row.to_dict() for row in self.editor.workspaces]

    @Property(str, notify=changed)
    def selectedId(self) -> str:
        if self.editor is None:
            return ""
        return self.editor.selected_workspace_id or ""

    @Property(str, notify=changed)
    def draftName(self) -> str:
        return self.editor.draft_name if self.editor else ""

    @Property(str, notify=changed)
    def draftDescription(self) -> str:
        return self.editor.draft_description if self.editor else ""

    @Property(str, notify=changed)
    def savedName(self) -> str:
        return self.editor.saved_name if self.editor else ""

    @Property(str, notify=changed)
    def savedDescription(self) -> str:
        return self.editor.saved_description if self.editor else ""

    @Property(int, notify=changed)
    def version(self) -> int:
        return self.editor.version if self.editor else 0

    @Property(bool, notify=changed)
    def selectedEnabled(self) -> bool:
        return bool(self.editor and self.editor.saved and self.editor.saved.enabled)

    @Property(bool, notify=changed)
    def dirty(self) -> bool:
        return bool(self.editor and self.editor.dirty)

    @Property(bool, notify=changed)
    def stale(self) -> bool:
        return bool(self.editor and self.editor.stale)

    @Property("QVariantList", notify=changed)
    def items(self) -> list[dict[str, object]]:
        if self.editor is None:
            return []
        return [item.to_dict() for item in self.editor.selected_items]

    @Property(str, notify=changed)
    def status(self) -> str:
        return self.editor.status if self.editor else "默认合成模式；V1 服务与数据库未初始化。"

    @Slot(str)
    def selectWorkspace(self, workspace_id: str) -> None:
        if self.editor is not None:
            if self.coordinator is not None:
                self.coordinator.select_workspace(workspace_id)
            else:
                self.editor.select_workspace(workspace_id)
            self.changed.emit()

    def set_coordinator(self, coordinator) -> None:
        if coordinator is not None and coordinator.editor is not self.editor:
            raise ValueError("WorkspaceCoreBridge and WorkspaceCoordinator must share WorkspaceEditor")
        self.coordinator = coordinator

    @Slot(str)
    def editName(self, value: str) -> None:
        if self.editor is not None:
            self.editor.edit_name(value)
            self.changed.emit()

    @Slot(str)
    def editDescription(self, value: str) -> None:
        if self.editor is not None:
            self.editor.edit_description(value)
            self.changed.emit()

    @Slot()
    def refreshWorkspaces(self) -> None:
        if self.editor is not None:
            self.editor.refresh_workspaces()
            self.changed.emit()

    @Slot()
    def saveWorkspace(self) -> None:
        if self.editor is not None:
            self.editor.save()
            self.changed.emit()

    @Slot()
    def reloadSelected(self) -> None:
        if self.editor is not None:
            self.editor.reload_selected()
            self.changed.emit()

    @Slot()
    def discardAndReload(self) -> None:
        if self.editor is not None:
            self.editor.discard_and_reload()
            self.changed.emit()

    def set_navigation_status(self, message: str) -> None:
        if self.editor is not None:
            self.editor.status = message
            self.changed.emit()

    def close(self) -> None:
        """Close resources attached by the isolated-mode factory, if any."""
        resource = getattr(self, "_isolated_resource", None)
        if resource is not None:
            self._isolated_resource = None
            resource.close()


class _IsolatedResource:
    def __init__(self, store, tasks, temporary_directory):
        self.store = store
        self.tasks = tasks
        self.temporary_directory = temporary_directory
        self.closed = False

    def close(self) -> None:
        if self.closed:
            return
        self.closed = True
        try:
            self.store.close()
        finally:
            self.temporary_directory.cleanup()


def create_isolated_bridge(repository_root, *, include_plan_fixture: bool = False) -> WorkspaceCoreBridge:
    """Create a brand-new V1 LocalStore in a temporary folder with synthetic rows."""
    import sys
    import tempfile
    from pathlib import Path

    source = str(Path(repository_root) / "src")
    if source not in sys.path:
        sys.path.insert(0, source)

    from super_brain.automation import WorkspaceService
    from super_brain.storage import LocalStore
    from super_brain.tasking import TaskService

    temporary_directory = tempfile.TemporaryDirectory(prefix="zhangdeng-v2-workspace-core01-")
    store = None
    try:
        store = LocalStore(Path(temporary_directory.name) / "isolated-test.sqlite3")
        tasks = TaskService(store, sample_interval_seconds=10)
        service = WorkspaceService(tasks)
        service.create_workspace("合成研究工作空间", "仅用于 V2 隔离配置验收。", [])
        service.create_workspace("合成只读样例", "无可执行目标；名称与说明可编辑。", [])
        plan_workspace_id = None
        if include_plan_fixture:
            fixture_root = Path(temporary_directory.name) / "synthetic-plan-targets"
            fixture_root.mkdir()
            ready_path = fixture_root / "Synthetic Ready Target.exe"
            blocked_path = fixture_root / "Synthetic Blocked Target.exe"
            ready_path.write_bytes(b"synthetic non-runnable plan preview fixture\n")
            blocked_path.write_bytes(b"synthetic blocked plan preview fixture\n")
            ready_id = tasks.register_application(str(ready_path))
            blocked_id = tasks.register_application(str(blocked_path))
            tasks.set_application_enabled(blocked_id, False)
            plan_workspace_id = service.create_workspace(
                "合成启动前计划样例",
                "两个合成目标；一个 V1 预检 ready，一个 disabled/blocked。",
                [("application", ready_id), ("application", blocked_id)],
            )
        editor = WorkspaceEditor(WorkspaceRepository(store, service))
        if plan_workspace_id is not None:
            editor.select_workspace(plan_workspace_id)
        bridge = WorkspaceCoreBridge(editor, tasks=tasks)
        bridge._isolated_resource = _IsolatedResource(store, tasks, temporary_directory)
        return bridge
    except Exception:
        if store is not None:
            store.close()
        temporary_directory.cleanup()
        raise
