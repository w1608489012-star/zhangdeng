"""Narrow Qt bridge for the isolated V1-backed workspace configuration mode."""

from __future__ import annotations

import hashlib
from pathlib import Path

from PySide6.QtCore import Property, QObject, Signal, Slot

from domain.workspace_core import WorkspaceEditor, WorkspaceRepository


class WorkspaceCoreBridge(QObject):
    changed = Signal()

    def __init__(
        self, editor: WorkspaceEditor | None = None, *, tasks=None,
        coordinator=None, execution_fixture=None, user_application_fixture=None,
        persistent_mode=False, persistence_status="", parent=None,
    ):
        super().__init__(parent)
        self.editor = editor
        self.tasks = tasks
        self.coordinator = coordinator
        self._execution_fixture = execution_fixture
        self._user_application_fixture = user_application_fixture
        self._persistent_mode = bool(persistent_mode)
        self._persistence_status = str(persistence_status)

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

    @Property("QVariantList", notify=changed)
    def draftItems(self) -> list[dict[str, object]]:
        if self.editor is None:
            return []
        return [item.to_dict() for item in self.editor.selected_draft_items]

    @Property(bool, notify=changed)
    def executionLabEnabled(self) -> bool:
        return self.editor is not None and self._execution_fixture is not None

    @Property(bool, notify=changed)
    def userApplicationLabEnabled(self) -> bool:
        return self.editor is not None and self._user_application_fixture is not None

    @Property(str, notify=changed)
    def userApplicationWorkspaceId(self) -> str:
        fixture = self._user_application_fixture
        return str(fixture["workspace_id"]) if fixture else ""

    @Property(bool, notify=changed)
    def persistentWorkspaceMode(self) -> bool:
        return self._persistent_mode

    @property
    def persistent_workspace_mode(self) -> bool:
        """Python-side mode fact for adapters and test harnesses."""
        return self._persistent_mode

    @Property(str, notify=changed)
    def persistenceStatus(self) -> str:
        return self._persistence_status

    @Property(bool, notify=changed)
    def executionFixtureInDraft(self) -> bool:
        fixture = self._execution_fixture
        return bool(self.editor and fixture and any(
            item.target_type == "application" and item.target_id == fixture["target_id"]
            for item in self.editor.selected_draft_items
        ))

    @Property(str, notify=changed)
    def executionFixtureWorkspaceId(self) -> str:
        fixture = self._execution_fixture
        return str(fixture["workspace_id"]) if fixture else ""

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
    def addExecutionFixtureToDraft(self) -> None:
        fixture = self._execution_fixture
        if self.editor is None or fixture is None or self.editor.saved is None:
            return
        if self.editor.selected_workspace_id != fixture["workspace_id"]:
            self.editor.status = "固定测试目标只允许加入本次隔离启动验证工作空间。"
        elif self.executionFixtureInDraft:
            self.editor.status = "固定测试目标已在当前草稿中；没有重复添加。"
        elif self.editor.stale or not self.editor.saved.enabled:
            self.editor.status = "工作空间版本或状态不可用；没有修改草稿。"
        elif self.editor.selected_draft_items:
            self.editor.status = "本实验工作空间仅允许一个固定应用目标；没有修改草稿。"
        else:
            from domain.workspace_core import WorkspaceTargetView
            self.editor.edit_items((WorkspaceTargetView(
                "application", int(fixture["target_id"]),
                "掌灯固定启动测试目标", True, "available",
            ),))
        self.changed.emit()

    def _user_draft_edit_allowed(self) -> bool:
        if (self.editor is None or self.editor.saved is None or self.editor.stale
                or self.editor.selected_workspace_id != self.userApplicationWorkspaceId
                or not self.editor.saved.enabled):
            return False
        plan = getattr(self.coordinator, "plan_adapter", None)
        return not bool(plan and plan.has_unresolved_plan)

    @Slot(int, int, result=bool)
    def moveDraftTarget(self, target_id: int, delta: int) -> bool:
        if not self._user_draft_edit_allowed() or delta not in {-1, 1}:
            if self.editor is not None:
                self.editor.status = "当前工作空间状态不允许调整目标顺序；未修改草稿。"
                self.changed.emit()
            return False
        items = list(self.editor.selected_draft_items)
        adapter = getattr(self, "_user_application_adapter", None)
        if adapter is None or any(
            item.target_type != "application" or adapter._record(int(item.target_id)) is None
            for item in items
        ):
            self.editor.status = "草稿含有不属于本次明确登记的应用；没有调整顺序。"
            self.changed.emit()
            return False
        index = next((i for i, item in enumerate(items)
                      if item.target_type == "application" and int(item.target_id) == int(target_id)), -1)
        destination = index + int(delta)
        if index < 0 or destination < 0 or destination >= len(items):
            return False
        items[index], items[destination] = items[destination], items[index]
        self.editor.edit_items(tuple(items))
        self.changed.emit()
        return True

    @Slot(int, result=bool)
    def removeDraftTarget(self, target_id: int) -> bool:
        if not self._user_draft_edit_allowed():
            if self.editor is not None:
                self.editor.status = "当前工作空间状态不允许移除目标；未修改草稿。"
                self.changed.emit()
            return False
        items = list(self.editor.selected_draft_items)
        adapter = getattr(self, "_user_application_adapter", None)
        if adapter is None or any(
            item.target_type != "application" or adapter._record(int(item.target_id)) is None
            for item in items
        ):
            self.editor.status = "草稿含有不属于本次明确登记的应用；没有移除目标。"
            self.changed.emit()
            return False
        kept = [item for item in items if not (
            item.target_type == "application" and int(item.target_id) == int(target_id)
        )]
        if len(kept) == len(items):
            return False
        self.editor.edit_items(tuple(kept))
        self.changed.emit()
        return True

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
            resource.close()
            self._isolated_resource = None

    @property
    def isolated_root(self):
        """Python-only root shared by synthetic fixtures in the isolated session."""
        resource = getattr(self, "_isolated_resource", None)
        return resource.root if resource is not None else None

    @property
    def isolated_database_path(self):
        """Python-only SQLite path; never exposed as a Qt/QML property."""
        resource = getattr(self, "_isolated_resource", None)
        return resource.database_path if resource is not None else None

    @property
    def isolated_file_fixture_root(self):
        """Synthetic search fixture root, available only in explicit file-lab mode."""
        resource = getattr(self, "_isolated_resource", None)
        return resource.file_fixture_root if resource is not None else None

    def register_resource_closer(self, callback) -> None:
        resource = getattr(self, "_isolated_resource", None)
        if resource is None:
            raise RuntimeError("background resources require an isolated session owner")
        resource.register_closer(callback)


class _IsolatedResource:
    def __init__(self, store, tasks, temporary_directory, database_path, file_fixture_root=None,
                 *, persistent_lease=None):
        self.store = store
        self.tasks = tasks
        self.temporary_directory = temporary_directory
        self.persistent_lease = persistent_lease
        self.root = (Path(temporary_directory.name) if temporary_directory is not None
                     else Path(persistent_lease.root))
        self.database_path = Path(database_path)
        self.file_fixture_root = Path(file_fixture_root) if file_fixture_root is not None else None
        self._closers = []
        self.closed = False

    def register_closer(self, callback) -> None:
        if self.closed:
            raise RuntimeError("isolated resources are already closed")
        if callback not in self._closers:
            self._closers.append(callback)

    def close(self) -> None:
        if self.closed:
            return
        # Worker owners must finish before the store or temporary root can go away.
        for callback in reversed(self._closers):
            if callback() is False:
                raise RuntimeError("an isolated resource owner refused to close")
        if self.temporary_directory is not None:
            self.closed = True
            try:
                self.store.close()
            finally:
                self.temporary_directory.cleanup()
            return
        # Persistent business data is never removed on normal shutdown. Keep
        # the single-instance lock if SQLite refuses to close.
        self.store.close()
        if self.persistent_lease is not None:
            self.persistent_lease.close()
        self.closed = True


def create_isolated_bridge(
    repository_root, *, include_plan_fixture: bool = False, include_file_fixture: bool = False,
    include_window_fixture: bool = False, include_execution_fixture: bool = False,
    include_user_application_fixture: bool = False,
) -> WorkspaceCoreBridge:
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
        execution_fixture = None
        if include_execution_fixture:
            fixture_source = Path(repository_root) / "v2" / "app" / "evidence" / "test_targets" / "workspace_launch_smoke.exe"
            fixture_bytes = fixture_source.read_bytes()
            fixture_digest = hashlib.sha256(fixture_bytes).hexdigest()
            if fixture_digest != "db374c2e6db8c372bd6393be5fad02c7dede91be960f17f4c61d1b5488540907":
                raise RuntimeError("固定启动测试目标校验失败；执行入口保持关闭。")
            fixture_root = Path(temporary_directory.name) / "fixed-workspace-launch-test"
            fixture_root.mkdir()
            # The visible label is derived by the V1 registry from path.stem.
            fixture_path = fixture_root / "掌灯固定启动测试目标.exe"
            fixture_path.write_bytes(fixture_bytes)
            target_id = tasks.register_application(str(fixture_path))
            target = store.get_application_target(target_id)
            if target is None:
                raise RuntimeError("隔离测试目标登记回读失败；执行入口保持关闭。")
            registered_snapshot = tasks.applications.validate_target(target_id)
            if registered_snapshot.canonical_path != str(target["canonical_path"]):
                raise RuntimeError("隔离测试目标登记回读不一致；执行入口保持关闭。")
            workspace_id = service.create_workspace(
                "合成启动验证工作空间", "仅包含一个固定、无害、短时运行的隔离测试目标。", [],
            )
            execution_fixture = {
                "workspace_id": workspace_id,
                "target_id": int(target_id),
                "executable_path": str(target["executable_path"]),
                "canonical_path": str(target["canonical_path"]),
                "file_identity_json": str(target["file_identity_json"]),
                "sha256": fixture_digest,
                "root": fixture_root,
            }
        user_application_fixture = None
        if include_user_application_fixture:
            if execution_fixture is not None:
                raise RuntimeError("user-selected application and fixed target labs are mutually exclusive")
            user_root = Path(temporary_directory.name) / "user-selected-application-session"
            user_root.mkdir()
            user_workspace_id = service.create_workspace(
                "本机应用隔离启动工作空间", "仅绑定本次明确选择并登记的单个本机应用。", [],
            )
            user_application_fixture = {
                "user_selected": True,
                "workspace_id": user_workspace_id,
                "root": user_root,
            }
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
        window_fixture = None
        if include_window_fixture:
            # The window lab owns only these non-runnable files and uses V1's
            # ordinary registration/workspace services to seed its isolated rows.
            window_root = Path(temporary_directory.name) / "synthetic-window-lab"
            alpha_dir = window_root / "editor-a"
            beta_dir = window_root / "editor-b"
            alpha_dir.mkdir(parents=True)
            beta_dir.mkdir(parents=True)
            alpha_path = alpha_dir / "Editor.exe"
            beta_path = beta_dir / "Editor.exe"
            alpha_path.write_bytes(b"Zhangdeng V2 synthetic marker; not an executable.\n")
            beta_path.write_bytes(b"Zhangdeng V2 synthetic marker; not an executable.\n")
            alpha_id = tasks.register_application(str(alpha_path))
            beta_id = tasks.register_application(str(beta_path))
            alpha_workspace_id = service.create_workspace(
                "合成研究工作空间 A", "运行窗口身份关联测试样例。",
                [("application", alpha_id)],
            )
            beta_workspace_id = service.create_workspace(
                "合成研究工作空间 B", "同名文件位于另一个合成应用身份。",
                [("application", beta_id)],
            )
            service.set_workspace_enabled(beta_workspace_id, False)
            window_fixture = {
                "root": window_root,
                "target_paths": {
                    "editor_a": str(store.get_application_target(alpha_id)["canonical_path"]),
                    "editor_b": str(store.get_application_target(beta_id)["canonical_path"]),
                },
                "target_ids": {"editor_a": alpha_id, "editor_b": beta_id},
                "workspace_ids": (alpha_workspace_id, beta_workspace_id),
                "workspace_target_ids": {
                    alpha_workspace_id: alpha_id,
                    beta_workspace_id: beta_id,
                },
            }
        file_fixture_root = None
        if include_file_fixture:
            file_fixture_root = Path(temporary_directory.name) / "synthetic-file-search"
            recursive_root = file_fixture_root / "recursive-search"
            nested_root = recursive_root / "子目录"
            nested_root.mkdir(parents=True)
            (recursive_root / "合成报告-00.txt").write_bytes(b"synthetic metadata only 00\n")
            (recursive_root / "合成报告-01.md").write_bytes(b"synthetic metadata only 01\n")
            (recursive_root / "report-fixture.txt").write_bytes(b"synthetic keyboard fixture\n")
            (recursive_root / "unrelated-notes.csv").write_bytes(b"synthetic metadata only 02\n")
            (nested_root / "深层报告-02.txt").write_bytes(b"synthetic metadata only 03\n")
            for index in range(24):
                (nested_root / f"分页样例-{index:02d}.txt").write_bytes(
                    f"synthetic metadata only {index:02d}\n".encode("ascii")
                )
            flat_root = file_fixture_root / "flat-search"
            flat_root.mkdir(parents=True)
            (flat_root / "当前层报告.txt").write_bytes(b"synthetic flat fixture\n")
            (flat_root / "子目录不可见").mkdir()
            (flat_root / "子目录不可见" / "不应递归.txt").write_bytes(b"synthetic nested fixture\n")
            disabled_root = file_fixture_root / "disabled-search"
            disabled_root.mkdir(parents=True)
            (disabled_root / "停用样例.txt").write_bytes(b"synthetic disabled fixture\n")
            revoked_root = file_fixture_root / "revoked-search"
            revoked_root.mkdir(parents=True)
            (revoked_root / "撤权样例.txt").write_bytes(b"synthetic revoked fixture\n")
            rename_root = file_fixture_root / "rename-preview"
            rename_root.mkdir(parents=True)
            (rename_root / "alpha.txt").write_bytes(b"synthetic rename preview fixture alpha\n")
            (rename_root / "beta.md").write_bytes(b"synthetic rename preview fixture beta\n")
            (rename_root / "collision-source.txt").write_bytes(b"synthetic rename collision fixture\n")
            (rename_root / "new-alpha.txt").write_bytes(b"synthetic existing rename target\n")
            rename_nested = rename_root / "nested-not-searched"
            rename_nested.mkdir()
            (rename_nested / "nested-fixture.txt").write_bytes(b"synthetic nonrecursive fixture\n")
            for directory_path, recursive in (
                (recursive_root, True), (flat_root, False),
                (disabled_root, True), (revoked_root, True),
            ):
                directory_id = tasks.register_file_directory(
                    str(directory_path), allow_search=True, allow_rename=False,
                    allow_open_directory=False, recursive=recursive,
                )
                if directory_path == disabled_root:
                    tasks.set_file_directory_enabled(directory_id, False)
                elif directory_path == revoked_root:
                    tasks.set_file_directory_grant(
                        directory_id, "file.search", "filesystem.search", False,
                    )
            tasks.register_file_directory(
                str(rename_root), allow_search=True, allow_rename=True,
                allow_open_directory=False, recursive=False,
            )
        editor = WorkspaceEditor(WorkspaceRepository(store, service))
        if plan_workspace_id is not None:
            editor.select_workspace(plan_workspace_id)
        if execution_fixture is not None:
            editor.select_workspace(execution_fixture["workspace_id"])
        if user_application_fixture is not None:
            editor.select_workspace(user_application_fixture["workspace_id"])
        bridge = WorkspaceCoreBridge(
            editor, tasks=tasks, execution_fixture=execution_fixture,
            user_application_fixture=user_application_fixture,
        )
        database_path = Path(temporary_directory.name) / "isolated-test.sqlite3"
        bridge._isolated_resource = _IsolatedResource(
            store, tasks, temporary_directory, database_path, file_fixture_root,
        )
        # Python-only fixture metadata; this is deliberately not a Qt property.
        bridge._window_fixture = window_fixture
        bridge._execution_fixture = execution_fixture
        bridge._user_application_fixture = user_application_fixture
        return bridge
    except Exception:
        if store is not None:
            store.close()
        temporary_directory.cleanup()
        raise


def create_persistent_app_workspace_bridge(
    repository_root, *, local_app_data_root=None, profile: str = "lab",
) -> WorkspaceCoreBridge:
    """Open a guarded V2 app-data store for the product or retained lab profile.

    Tests may inject a temporary LocalAppData parent. Production callers use
    the current user's LOCALAPPDATA and cannot choose an arbitrary database.
    Existing files are integrity/version checked read-only before LocalStore
    is allowed to open them.
    """
    import sys
    source = str(Path(repository_root) / "src")
    if source not in sys.path:
        sys.path.insert(0, source)

    from domain.persistent_app_workspace import (
        DATABASE_NAME, PersistentDataLease,
        PersistentWorkspaceError, WORKSPACE_DESCRIPTION, WORKSPACE_NAME,
        resolve_persistent_data_root,
    )
    from super_brain.automation import WorkspaceService
    from super_brain.storage import LocalStore
    from super_brain.tasking import TaskService

    root = resolve_persistent_data_root(local_app_data_root, profile=profile)
    lease = PersistentDataLease(root, profile=profile)
    meta_table = lease.meta_table
    meta_schema_version = lease.meta_schema_version
    path = root / DATABASE_NAME
    new_database = not path.exists()
    store = None
    try:
        store = LocalStore(path)
        tasks = TaskService(store, sample_interval_seconds=10)
        service = WorkspaceService(tasks)
        if new_database:
            workspace_id = service.create_workspace(
                WORKSPACE_NAME, WORKSPACE_DESCRIPTION, [],
            )
            with store.connection:
                store.connection.execute(
                    f"CREATE TABLE {meta_table} ("
                    "schema_version INTEGER NOT NULL, workspace_id TEXT NOT NULL UNIQUE)"
                )
                store.connection.execute(
                    f"INSERT INTO {meta_table}(schema_version, workspace_id) VALUES (?, ?)",
                    (meta_schema_version, workspace_id),
                )
        else:
            rows = store.connection.execute(
                f"SELECT schema_version, workspace_id FROM {meta_table} LIMIT 2"
            ).fetchall()
            if (len(rows) != 1 or int(rows[0]["schema_version"]) != meta_schema_version
                    or not str(rows[0]["workspace_id"])):
                raise PersistentWorkspaceError("持久化身份标记无法复核；原数据保持不变并拒绝写入。")
            workspace_id = str(rows[0]["workspace_id"])
            workspace = store.workspace(workspace_id)
            if workspace is None:
                raise PersistentWorkspaceError("已保存工作空间身份不存在；原数据保持不变并拒绝写入。")
        workspace = store.workspace(workspace_id)
        if workspace is None:
            raise PersistentWorkspaceError("持久化工作空间回读失败；数据库保持打开保护。")
        lease.verify_database_after_open(workspace_id)
        fixture = {
            "user_selected": True,
            "workspace_id": workspace_id,
            "root": root,
        }
        editor = WorkspaceEditor(WorkspaceRepository(store, service))
        editor.select_workspace(workspace_id)
        bridge = WorkspaceCoreBridge(
            editor, tasks=tasks, user_application_fixture=fixture,
            persistent_mode=True,
            persistence_status=(
                "已打开掌灯 V2 本地产品数据；业务设置和历史会保留。"
                "应用身份与授权会在本次会话重新核验，不恢复旧确认或执行状态。"
                if profile == "product" else
                "已打开 V2 专属本地数据库；工作空间与历史会保留。"
                "应用身份与授权会在本次会话重新核验，不恢复旧确认或执行状态。"
            ),
        )
        bridge._isolated_resource = _IsolatedResource(
            store, tasks, None, path, persistent_lease=lease,
        )
        bridge._user_application_fixture = fixture
        return bridge
    except Exception:
        if store is not None:
            try:
                store.close()
            except Exception:
                pass
        lease.close()
        raise
