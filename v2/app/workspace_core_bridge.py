"""Narrow Qt bridge for the isolated V1-backed workspace configuration mode."""

from __future__ import annotations

import hashlib
from pathlib import Path

from PySide6.QtCore import Property, QObject, Signal, Slot

from domain.workspace_core import (
    WorkspaceCoreError,
    WorkspaceCoreSaveError,
    WorkspaceCoreValidationError,
    WorkspaceEditor,
    WorkspaceRepository,
    WorkspaceSnapshot,
    WorkspaceTargetView,
)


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
        self._workspace_execution_adapter = None
        self._workspace_associations = None
        self._management_intent: dict[str, object] | None = None
        self._management_unresolved = False
        self._navigation_guard_shell = None
        self._navigation_guard_remove = None
        self._navigation_discard_authorized = False
        self._close_discard_snapshot = None

    @Property(bool, notify=changed)
    def enabled(self) -> bool:
        return self.editor is not None

    @Property(str, notify=changed)
    def dataDirectoryPath(self) -> str:
        """Read-only local data location for the settings status page."""
        resource = getattr(self, "_isolated_resource", None)
        root = getattr(resource, "root", None) if resource is not None else None
        return str(root) if root is not None else ""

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

    @Property(bool, notify=changed)
    def managementUnresolved(self) -> bool:
        return self._management_unresolved

    @Property(bool, notify=changed)
    def canManageWorkspaces(self) -> bool:
        if (self.editor is None or self._management_unresolved or self.editor.dirty
                or self.editor.stale):
            return False
        plan = getattr(self.coordinator, "plan_adapter", None)
        if plan is not None and bool(getattr(plan, "has_unresolved_plan", False)):
            return False
        execution = self._workspace_execution_adapter
        if execution is not None and bool(getattr(execution, "navigation_blocked", False)):
            return False
        registration = getattr(self, "_user_application_adapter", None)
        if registration is not None and bool(getattr(registration, "unresolved", False)):
            return False
        return True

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

    @Property("QVariantList", notify=changed)
    def workspaceDirectoryTargets(self) -> list[dict[str, object]]:
        adapter = getattr(self, "_file_search_adapter", None)
        if adapter is None:
            return []
        result = []
        try:
            # Directory grants may change through the file page while this
            # workspace page remains alive. Re-read registry identity and V1
            # grants at the point the candidate list is requested instead of
            # trusting FileSearchAdapter's last UI snapshot.
            records = adapter._persistent_directory_records()
        except Exception:
            return []
        for record in records:
            if (not bool(getattr(record, "registered", False))
                    or not bool(getattr(record, "enabled", False))
                    or not bool(getattr(record, "identity_valid", False))
                    or not bool(getattr(record, "open_grant_enabled", False))
                    or bool(getattr(record, "requires_reauthorization", False))):
                continue
            result.append({
                "directory_id": int(record.directory_id),
                "label": str(record.label)[:100],
                "status": "已登记且具有独立打开授权",
            })
        return result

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

    def install_navigation_guard(self, shell):
        """Protect the workspace editor draft at the shared route boundary."""
        if shell is None:
            return lambda: None
        if self._navigation_guard_shell is shell and self._navigation_guard_remove is not None:
            return self._navigation_guard_remove
        if self._navigation_guard_remove is not None:
            self._navigation_guard_remove()

        def allow_navigation() -> bool:
            if shell.currentPage != "workspace" or not self.enabled or not self.dirty:
                return True
            if self._navigation_discard_authorized:
                self._navigation_discard_authorized = False
                return True
            return False

        self._navigation_guard_shell = shell
        self._navigation_guard_remove = shell.add_navigation_guard(allow_navigation)
        return self._navigation_guard_remove

    @Slot(result=bool)
    def authorizeNavigationDiscard(self) -> bool:
        """Allow one guarded route preflight after an explicit discard choice."""
        if (self._navigation_guard_shell is None
                or self._navigation_guard_shell.currentPage != "workspace"
                or not self.enabled or not self.dirty):
            return False
        self._navigation_discard_authorized = True
        return True

    @Slot()
    def clearNavigationDiscardAuthorization(self) -> None:
        self._navigation_discard_authorized = False

    def _current_draft_identity(self):
        editor = self.editor
        if editor is None or editor.saved is None:
            return None
        return (
            str(editor.saved.workspace_id), int(editor.saved.version),
            str(editor.draft_name), str(editor.draft_description),
            tuple((item.target_type, int(item.target_id), item.display_name,
                   bool(item.enabled), item.state) for item in editor.selected_draft_items),
        )

    @Slot(result=bool)
    def authorizeCloseDiscard(self) -> bool:
        """Record one explicit close-time discard choice without mutating the draft."""
        editor = self.editor
        if (editor is None or not editor.dirty or editor.stale
                or self._management_unresolved):
            self._close_discard_snapshot = None
            self.changed.emit()
            return False
        self._close_discard_snapshot = self._current_draft_identity()
        self.changed.emit()
        return self._close_discard_snapshot is not None

    @Slot()
    def clearCloseDiscardAuthorization(self) -> None:
        self._close_discard_snapshot = None

    @Slot(result=bool)
    def prepareClose(self) -> bool:
        """Final lifecycle gate: dirty state needs an unchanged explicit decision."""
        editor = self.editor
        if editor is None:
            self._close_discard_snapshot = None
            return True
        if editor.stale or self._management_unresolved:
            return False
        if not editor.dirty:
            self._close_discard_snapshot = None
            return True
        return self._close_discard_snapshot is not None and (
            self._close_discard_snapshot == self._current_draft_identity()
        )

    @Slot(result="QVariantMap")
    def captureDraftSnapshot(self) -> dict[str, object]:
        editor = self.editor
        if editor is None or editor.saved is None or not editor.dirty:
            return {"valid": False}
        saved = editor.saved
        return {
            "valid": True,
            "workspace_id": saved.workspace_id,
            "saved_name": saved.name,
            "saved_description": saved.description,
            "version": saved.version,
            "enabled": saved.enabled,
            "saved_items": [item.to_dict() for item in saved.items],
            "draft_name": editor.draft_name,
            "draft_description": editor.draft_description,
            "draft_items": [item.to_dict() for item in editor.selected_draft_items],
        }

    @Slot("QVariantMap", result=bool)
    def restoreDraftSnapshot(self, snapshot: dict[str, object]) -> bool:
        """Restore an explicitly discarded draft if its prepared route cannot commit."""
        editor = self.editor
        if editor is None or not isinstance(snapshot, dict) or not snapshot.get("valid"):
            return False
        try:
            workspace_id = str(snapshot["workspace_id"])
            version = int(snapshot["version"])
            saved_items = tuple(WorkspaceTargetView(
                str(item["target_type"]), int(item["target_id"]),
                str(item["display_name"]), bool(item["enabled"]), str(item["state"]),
            ) for item in snapshot["saved_items"])
            draft_items = tuple(WorkspaceTargetView(
                str(item["target_type"]), int(item["target_id"]),
                str(item["display_name"]), bool(item["enabled"]), str(item["state"]),
            ) for item in snapshot["draft_items"])
            original = WorkspaceSnapshot(
                workspace_id, str(snapshot["saved_name"]),
                str(snapshot["saved_description"]), version,
                bool(snapshot["enabled"]), saved_items,
            )
        except (KeyError, TypeError, ValueError):
            return False

        current = editor.saved
        if current is not None and current.workspace_id != workspace_id:
            return False
        editor.saved = original if current is None else current
        editor.selected_workspace_id = workspace_id
        editor.draft_name = str(snapshot["draft_name"])
        editor.draft_description = str(snapshot["draft_description"])
        editor.draft_items = draft_items
        editor.stale = editor.saved != original
        editor.status = (
            "导航未能提交；原工作空间草稿已恢复，但数据库版本变化，保存前需重新核验。"
            if editor.stale else "导航未能提交；原工作空间草稿已恢复。"
        )
        if not any(row.workspace_id == workspace_id for row in editor.workspaces):
            editor.workspaces = editor.workspaces + (original,)
        self._close_discard_snapshot = None
        self.changed.emit()
        return True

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
                or not self.editor.saved.enabled or self._management_unresolved):
            return False
        plan = getattr(self.coordinator, "plan_adapter", None)
        execution = self._workspace_execution_adapter
        return not bool(plan and plan.has_unresolved_plan) and not bool(
            execution and execution.navigation_blocked
        )

    def _target_view_is_registered(self, item) -> bool:
        if self.tasks is None:
            return False
        if item.target_type == "application":
            adapter = getattr(self, "_user_application_adapter", None)
            return bool(adapter is not None and adapter._record(int(item.target_id)) is not None)
        if item.target_type == "directory":
            try:
                return self.tasks.store.get_file_directory(int(item.target_id)) is not None
            except Exception:
                return False
        return False

    def set_file_search_adapter(self, adapter) -> None:
        self._file_search_adapter = adapter
        self.changed.emit()

    @Slot(int, int, result=bool)
    def moveDraftTarget(self, target_id: int, delta: int) -> bool:
        if not self._user_draft_edit_allowed() or delta not in {-1, 1}:
            if self.editor is not None:
                self.editor.status = "当前工作空间状态不允许调整目标顺序；未修改草稿。"
                self.changed.emit()
            return False
        items = list(self.editor.selected_draft_items)
        if any(not self._target_view_is_registered(item) for item in items):
            self.editor.status = "草稿含有不属于本次明确登记的应用；没有调整顺序。"
            self.changed.emit()
            return False
        target_type = "application"
        index = next((i for i, item in enumerate(items)
                      if item.target_type == target_type and int(item.target_id) == int(target_id)), -1)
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
        if any(not self._target_view_is_registered(item) for item in items):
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

    @Slot(str, int, int, result=bool)
    def moveDraftTargetByType(self, target_type: str, target_id: int, delta: int) -> bool:
        if not self._user_draft_edit_allowed() or delta not in {-1, 1}:
            if self.editor is not None:
                self.editor.status = "当前工作空间状态不允许调整目标顺序；未修改草稿。"
                self.changed.emit()
            return False
        items = list(self.editor.selected_draft_items)
        if any(not self._target_view_is_registered(item) for item in items):
            self.editor.status = "草稿含有未登记目标；没有调整顺序。"
            self.changed.emit()
            return False
        index = next((i for i, item in enumerate(items)
                      if item.target_type == target_type and int(item.target_id) == int(target_id)), -1)
        destination = index + int(delta)
        if index < 0 or destination < 0 or destination >= len(items):
            return False
        items[index], items[destination] = items[destination], items[index]
        self.editor.edit_items(tuple(items))
        self.changed.emit()
        return True

    @Slot(str, int, result=bool)
    def removeDraftTargetByType(self, target_type: str, target_id: int) -> bool:
        if not self._user_draft_edit_allowed():
            if self.editor is not None:
                self.editor.status = "当前工作空间状态不允许移除目标；未修改草稿。"
                self.changed.emit()
            return False
        items = list(self.editor.selected_draft_items)
        if any(not self._target_view_is_registered(item) for item in items):
            self.editor.status = "草稿含有未登记目标；没有移除配置。"
            self.changed.emit()
            return False
        kept = [item for item in items if not (
            item.target_type == target_type and int(item.target_id) == int(target_id)
        )]
        if len(kept) == len(items):
            return False
        self.editor.edit_items(tuple(kept))
        self.changed.emit()
        return True

    @Slot(int, result=bool)
    def addRegisteredDirectoryTarget(self, directory_id: int) -> bool:
        if not self._user_draft_edit_allowed() or self.editor is None:
            return False
        adapter = getattr(self, "_file_search_adapter", None)
        record = next((item for item in getattr(adapter, "_directories", ())
                       if int(getattr(item, "directory_id", -1)) == int(directory_id)), None)
        if (record is None or not bool(getattr(record, "registered", False))
                or not bool(getattr(record, "enabled", False))
                or not bool(getattr(record, "identity_valid", False))
                or not bool(getattr(record, "open_grant_enabled", False))
                or bool(getattr(record, "requires_reauthorization", False))):
            self.editor.status = "该目录没有当前有效的独立打开授权；没有加入工作空间。"
            self.changed.emit()
            return False
        items = tuple(self.editor.selected_draft_items)
        if any(item.target_type == "directory" and int(item.target_id) == int(directory_id)
               for item in items):
            self.editor.status = "该目录已经位于当前草稿中；没有重复添加。"
            self.changed.emit()
            return False
        from domain.workspace_core import WorkspaceTargetView
        from super_brain.automation import WorkspaceService
        if len(items) >= int(WorkspaceService.MAX_ITEMS):
            self.editor.status = f"已达到 V1 工作空间目标数量上限 {WorkspaceService.MAX_ITEMS}；没有修改草稿。"
            self.changed.emit()
            return False
        self.editor.edit_items(items + (WorkspaceTargetView(
            "directory", int(directory_id), str(record.label), True, "available",
        ),))
        self.editor.status = f"已按顺序加入第 {len(items) + 1} 个已授权目录；尚未保存、重新核验或打开。"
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

    def set_execution_adapter(self, adapter) -> None:
        self._workspace_execution_adapter = adapter
        self.changed.emit()

    def set_workspace_associations(self, associations) -> None:
        self._workspace_associations = associations
        self.changed.emit()

    def _management_ready(self) -> bool:
        if not self.canManageWorkspaces:
            if self.editor is not None:
                self.editor.status = (
                    "工作空间存在未保存草稿、过期状态、未决计划或活动操作；"
                    "先保存、核验或结束当前操作。"
                )
                self.changed.emit()
            return False
        return True

    def _refresh_and_select(self, workspace_id: str | None) -> bool:
        editor = self.editor
        if editor is None or not editor.refresh_workspaces():
            return False
        if workspace_id and editor.select_workspace(workspace_id):
            return True
        if editor.workspaces:
            return editor.select_workspace(editor.workspaces[0].workspace_id)
        editor.clear_selection("当前没有工作空间；可创建一个新的空白工作空间。")
        return True

    def _persistent_workspace_delete_guard(self, connection, workspace_id: str) -> str | None:
        """Keep the V2 bootstrap anchor inside the V1 delete transaction."""
        if not self._persistent_mode:
            return None
        resource = getattr(self, "_isolated_resource", None)
        lease = getattr(resource, "persistent_lease", None) if resource is not None else None
        if lease is None:
            raise WorkspaceCoreSaveError(
                "持久化身份保护未连接；没有删除工作空间。", "persistence_unavailable",
            )
        markers = connection.execute(
            f"SELECT schema_version, workspace_id FROM {lease.meta_table} LIMIT 2"
        ).fetchall()
        if (len(markers) != 1 or int(markers[0]["schema_version"]) != lease.meta_schema_version
                or not str(markers[0]["workspace_id"])):
            raise WorkspaceCoreSaveError(
                "档案工作空间身份无法核验；没有删除配置。", "persistence_identity_invalid",
            )
        workspaces = connection.execute(
            "SELECT workspace_id FROM workspaces ORDER BY created_at_utc, workspace_id"
        ).fetchall()
        if len(workspaces) <= 1:
            raise WorkspaceCoreValidationError(
                "至少保留一个工作空间；最后一个工作空间没有删除。", "last_workspace_protected",
            )
        anchor_id = str(markers[0]["workspace_id"])
        if anchor_id != str(workspace_id):
            return None
        fallback = connection.execute(
            "SELECT workspace_id FROM workspaces WHERE workspace_id <> ? "
            "ORDER BY created_at_utc, workspace_id LIMIT 1",
            (str(workspace_id),),
        ).fetchone()
        if fallback is None:
            raise WorkspaceCoreValidationError(
                "找不到可承接档案身份的工作空间；没有删除。", "workspace_anchor_successor_missing",
            )
        successor_id = str(fallback["workspace_id"])
        updated = connection.execute(
            f"UPDATE {lease.meta_table} SET workspace_id=? "
            "WHERE schema_version=? AND workspace_id=?",
            (successor_id, lease.meta_schema_version, anchor_id),
        )
        if updated.rowcount != 1:
            raise WorkspaceCoreSaveError(
                "档案身份在删除期间发生变化；没有删除工作空间。", "persistence_identity_changed",
            )
        return successor_id

    def _persistent_anchor_id(self) -> str | None:
        resource = getattr(self, "_isolated_resource", None)
        lease = getattr(resource, "persistent_lease", None) if resource is not None else None
        store = getattr(resource, "store", None) if resource is not None else None
        if lease is None or store is None or getattr(resource, "closed", True):
            return None
        try:
            rows = store.connection.execute(
                f"SELECT schema_version, workspace_id FROM {lease.meta_table} LIMIT 2"
            ).fetchall()
            if (len(rows) != 1 or int(rows[0]["schema_version"]) != lease.meta_schema_version):
                return None
            workspace_id = str(rows[0]["workspace_id"] or "")
            return workspace_id if store.workspace(workspace_id) is not None else None
        except Exception:
            return None

    def _sync_user_application_workspace_id(self, workspace_id: str | None) -> None:
        if not workspace_id:
            return
        fixture = self._user_application_fixture
        if fixture is not None and fixture.get("user_selected"):
            fixture["workspace_id"] = str(workspace_id)

    def _remember_management_intent(self, intent: dict[str, object]) -> None:
        self._management_intent = intent

    def _handle_management_error(self, exc: Exception) -> None:
        if self.editor is None:
            return
        code = getattr(exc, "code", "")
        if code == "management_uncertain":
            self._management_unresolved = True
            self.editor.status = str(getattr(exc, "public_message", "工作空间操作状态未知；需只读核验。"))
        else:
            self._management_intent = None
            self.editor.status = str(getattr(exc, "public_message", "工作空间操作失败；没有报告成功。"))
        self.changed.emit()

    @Slot(str, str, result=bool)
    def createWorkspace(self, name: str, description: str) -> bool:
        if self.editor is None or not self._management_ready():
            return False
        before = {row.workspace_id for row in self.editor.repository.list_workspaces()}
        self._remember_management_intent({
            "kind": "create", "before": before, "name": str(name).strip(),
            "description": str(description).strip(), "items": (),
        })
        try:
            created = self.editor.repository.create_workspace(name, description)
            if not self._refresh_and_select(created.workspace_id):
                raise WorkspaceCoreSaveError(
                    "工作空间已提交，但列表回读失败；请执行只读核验，不要重复创建。",
                    "management_uncertain",
                )
            self.editor.status = f"已创建并回读工作空间 v{created.version}；尚未授予任何目标权限。"
            self._management_intent = None
            self._management_unresolved = False
            self.changed.emit()
            return True
        except Exception as exc:
            self._handle_management_error(exc)
            return False

    @Slot(str, result=bool)
    def copySelectedWorkspace(self, name: str) -> bool:
        if (self.editor is None or self.editor.saved is None
                or not self._management_ready()):
            return False
        expected = self.editor.saved
        before = {row.workspace_id for row in self.editor.repository.list_workspaces()}
        self._remember_management_intent({
            "kind": "copy", "before": before, "name": str(name).strip(),
            "description": expected.description, "items": expected.items,
            "expected": expected,
        })
        try:
            copied = self.editor.repository.copy_workspace(expected, name)
            association_copy_ok = True
            if self._workspace_associations is not None:
                association_copy_ok = bool(
                    self._workspace_associations.copyWorkspace(expected.workspace_id, copied.workspace_id)
                )
            if not self._refresh_and_select(copied.workspace_id):
                raise WorkspaceCoreSaveError(
                    "副本已提交，但列表回读失败；请只读核验，不要重复复制。",
                    "management_uncertain",
                )
            self.editor.status = (
                f"已复制为独立工作空间 v{copied.version}；权限仍由各目标单独控制。"
                if association_copy_ok else
                f"工作空间副本 v{copied.version} 已创建，但关联引用未能确认复制；"
                "没有复制权限，可在副本中重新关联。不要重复复制。"
            )
            self._management_intent = None
            self._management_unresolved = False
            self.changed.emit()
            return True
        except Exception as exc:
            self._handle_management_error(exc)
            return False

    @Slot(bool, result=bool)
    def setSelectedWorkspaceEnabled(self, enabled: bool) -> bool:
        if (self.editor is None or self.editor.saved is None
                or not self._management_ready()):
            return False
        expected = self.editor.saved
        self._remember_management_intent({
            "kind": "enable", "expected": expected, "enabled": bool(enabled),
        })
        try:
            updated = self.editor.repository.set_workspace_enabled(expected, bool(enabled))
            if not self._refresh_and_select(updated.workspace_id):
                raise WorkspaceCoreSaveError(
                    "状态已提交，但回读失败；请只读核验，不要重复操作。", "management_uncertain",
                )
            self.editor.status = (
                f"工作空间已{'启用' if enabled else '停用'}并回读 v{updated.version}；"
                "目标权限没有改变。"
            )
            self._management_intent = None
            self._management_unresolved = False
            self.changed.emit()
            return True
        except Exception as exc:
            self._handle_management_error(exc)
            return False

    @Slot(result=bool)
    def deleteSelectedWorkspace(self) -> bool:
        if (self.editor is None or self.editor.saved is None
                or not self._management_ready()):
            return False
        expected = self.editor.saved
        self._remember_management_intent({"kind": "delete", "expected": expected})
        try:
            anchor_successor: str | None = None

            def keep_profile_identity(connection) -> None:
                nonlocal anchor_successor
                anchor_successor = self._persistent_workspace_delete_guard(
                    connection, expected.workspace_id,
                )

            self.editor.repository.delete_workspace(
                expected,
                before_delete=keep_profile_identity if self._persistent_mode else None,
            )
            self._sync_user_application_workspace_id(anchor_successor)
            associations_clean = True
            if self._workspace_associations is not None:
                associations_clean = bool(
                    self._workspace_associations.deleteWorkspace(expected.workspace_id)
                )
            if not self._refresh_and_select(anchor_successor):
                raise WorkspaceCoreSaveError(
                    "删除已提交，但列表回读失败；请只读核验。", "management_uncertain",
                )
            self.editor.status = (
                "已删除工作空间配置及其 V2 关联；目标登记、权限及历史记录不由此删除。"
                if associations_clean else
                "工作空间已删除；V2 关联清理仍待只读核验。目标登记、权限及历史记录未删除。"
            )
            self._management_intent = None
            self._management_unresolved = False
            self.changed.emit()
            return True
        except Exception as exc:
            self._handle_management_error(exc)
            return False

    @Slot(result=bool)
    def recheckWorkspaceManagement(self) -> bool:
        if self.editor is None or not self._management_unresolved or not self._management_intent:
            return False
        intent = self._management_intent
        repository = self.editor.repository
        try:
            rows = repository.list_workspaces()
            by_id = {row.workspace_id: row for row in rows}
            kind = str(intent.get("kind", ""))
            if kind in {"create", "copy"}:
                before = set(intent.get("before", set()))
                expected = intent.get("expected")
                candidates = [row for row in rows if row.workspace_id not in before
                              and row.name == intent.get("name")
                              and row.description == intent.get("description")
                              and row.enabled and row.version == 1
                              and row.items == (tuple(expected.items) if expected is not None else ())
                              and repository._audit_confirms(
                                  "workspace_created", row.workspace_id,
                                  item_count=len(row.items))]
                if len(candidates) == 1:
                    recovered_id = candidates[0].workspace_id
                    self._management_unresolved = False
                    self._management_intent = None
                    self._refresh_and_select(recovered_id)
                    self.editor.status = "只读核验确认唯一工作空间创建记录；没有重复创建。"
                    self.changed.emit()
                    return True
                if not any(row.workspace_id not in before for row in rows):
                    self._management_unresolved = False
                    self._management_intent = None
                    self._refresh_and_select(self.editor.selected_workspace_id)
                    self.editor.status = "只读核验确认没有新增工作空间；原操作未提交，可重新操作。"
                    self.changed.emit()
                    return True
            elif kind == "enable":
                expected = intent.get("expected")
                current = by_id.get(expected.workspace_id) if expected is not None else None
                enabled = bool(intent.get("enabled"))
                if current == expected:
                    self._management_unresolved = False
                    self._management_intent = None
                    self._refresh_and_select(expected.workspace_id)
                    self.editor.status = "只读核验确认原工作空间版本未变；状态操作未提交。"
                    self.changed.emit()
                    return True
                if (current is not None and current.version == expected.version + 1
                        and current.enabled is enabled and current.name == expected.name
                        and current.description == expected.description and current.items == expected.items
                        and repository._audit_confirms(
                            "workspace_enabled" if enabled else "workspace_disabled",
                            expected.workspace_id, version=current.version)):
                    self._management_unresolved = False
                    self._management_intent = None
                    self._refresh_and_select(expected.workspace_id)
                    self.editor.status = "只读核验确认工作空间状态及版本审计；没有重复操作。"
                    self.changed.emit()
                    return True
            elif kind == "delete":
                expected = intent.get("expected")
                current = by_id.get(expected.workspace_id) if expected is not None else None
                if current == expected:
                    self._management_unresolved = False
                    self._management_intent = None
                    self._refresh_and_select(expected.workspace_id)
                    self.editor.status = "只读核验确认工作空间仍存在；删除没有提交。"
                    self.changed.emit()
                    return True
                if current is None and repository._audit_confirms(
                        "workspace_deleted", expected.workspace_id, version=expected.version):
                    anchor_id = self._persistent_anchor_id()
                    self._sync_user_application_workspace_id(anchor_id)
                    self._management_unresolved = False
                    self._management_intent = None
                    self._refresh_and_select(anchor_id)
                    self.editor.status = "只读核验确认删除审计；配置已删除，其他目标和历史未操作。"
                    self.changed.emit()
                    return True
        except Exception:
            pass
        self.editor.status = "只读核验仍无法唯一证明原工作空间操作结果；UNKNOWN 保持锁定。"
        self.changed.emit()
        return False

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
        self._close_order = None
        self._close_index = 0
        self.closed = False

    def register_closer(self, callback) -> None:
        if self.closed or self._close_order is not None:
            raise RuntimeError("isolated resources are already closed")
        if callback not in self._closers:
            self._closers.append(callback)

    def close(self) -> None:
        if self.closed:
            return
        # Worker owners must finish before the store or temporary root can go away.
        if self._close_order is None:
            self._close_order = tuple(reversed(self._closers))
        while self._close_index < len(self._close_order):
            callback = self._close_order[self._close_index]
            if callback() is False:
                raise RuntimeError("an isolated resource owner refused to close")
            self._close_index += 1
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
    import uuid
    from datetime import datetime, timezone
    source = str(Path(repository_root) / "src")
    if source not in sys.path:
        sys.path.insert(0, source)

    from domain.persistent_app_workspace import (
        DATABASE_NAME, PersistentDataLease,
        PersistentWorkspaceError, WORKSPACE_DESCRIPTION, WORKSPACE_NAME,
        has_confirmed_workspace_deletion,
        resolve_persistent_data_root,
    )
    from super_brain.automation import WorkspaceService
    from super_brain.storage import LocalStore, _iso
    from super_brain.tasking import TaskService

    root = resolve_persistent_data_root(local_app_data_root, profile=profile)
    lease = PersistentDataLease(root, profile=profile)
    meta_table = lease.meta_table
    meta_schema_version = lease.meta_schema_version
    path = root / DATABASE_NAME
    new_database = not path.exists()
    store = None
    recovery_status = ""
    try:
        store = LocalStore(path)
        # The persistent-session LocalStore connection is shared by the V2
        # workspace, task, workflow, automation, coordination and audit
        # adapters.  Install the SQLite-level snapshot failure gate before
        # constructing any of those consumers so a later unclean read
        # snapshot can stop every consumer of this exact connection.
        from domain.scenario_insight_lab import install_shared_snapshot_connection_guard
        install_shared_snapshot_connection_guard(store)

        # Existing files have already passed PersistentDataLease's read-only
        # identity preflight. Only a genuinely new database may receive the
        # first-boot seed; an existing markerless file remains fail-closed.
        bootstrap_required = new_database
        tasks = TaskService(store, sample_interval_seconds=10)
        service = WorkspaceService(tasks)
        if bootstrap_required:
            connection = store.connection
            if connection.in_transaction:
                raise PersistentWorkspaceError(
                    "首次初始化前发现未结束事务；没有创建默认工作空间。"
                )
            workspace_id = str(uuid.uuid4())
            timestamp = _iso(datetime.now(timezone.utc))
            with store._file_authorization_mutation():
                if connection.in_transaction:
                    raise PersistentWorkspaceError(
                        "首次初始化前发现未结束事务；没有创建默认工作空间。"
                    )
                connection.execute("BEGIN IMMEDIATE")
                try:
                    connection.execute(
                        """INSERT INTO workspaces
                           (workspace_id, name, description, enabled, version,
                            created_at_utc, updated_at_utc)
                           VALUES (?, ?, ?, 1, 1, ?, ?)""",
                        (workspace_id, WORKSPACE_NAME, WORKSPACE_DESCRIPTION,
                         timestamp, timestamp),
                    )
                    store._insert_permission_audit(
                        task_id=None, skill_id="workspace.launch",
                        permission="workspace.configuration", target_id=None,
                        action="workspace_created", decision="completed",
                        reason="系统首次启动初始化本地默认工作空间配置；未授予应用或目录权限",
                        occurred_at_utc=timestamp,
                        details={
                            "workspace_id": workspace_id,
                            "item_count": 0,
                            "origin": "initial_bootstrap",
                        },
                    )
                    connection.execute(
                        f"CREATE TABLE {meta_table} ("
                        "schema_version INTEGER NOT NULL, workspace_id TEXT NOT NULL UNIQUE)"
                    )
                    connection.execute(
                        f"INSERT INTO {meta_table}(schema_version, workspace_id) VALUES (?, ?)",
                        (meta_schema_version, workspace_id),
                    )
                    connection.commit()
                    if connection.in_transaction:
                        raise PersistentWorkspaceError(
                            "首次初始化提交后事务状态仍未结束；拒绝继续打开档案。"
                        )
                except BaseException:
                    if connection.in_transaction:
                        connection.rollback()
                    raise
            # Keep the same process-local change notification as the V1
            # create_workspace path, after the atomic bootstrap has committed.
            store.notify_scenario_target_state_changed()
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
                if not has_confirmed_workspace_deletion(store.connection, workspace_id):
                    raise PersistentWorkspaceError(
                        "已保存工作空间身份不存在且没有匹配的删除审计；原数据保持不变并拒绝写入。"
                    )
                # Recovery is one transaction: the selected identity and any
                # empty replacement workspace become durable together. Do not
                # call WorkspaceService.create_workspace here; its V1 store
                # method owns and commits its own transaction.
                connection = store.connection
                if connection.in_transaction:
                    raise PersistentWorkspaceError(
                        "恢复档案身份前发现未结束事务；原数据保持不变并拒绝写入。"
                    )
                previous_workspace_id = str(rows[0]["workspace_id"])
                created_recovery_workspace = False
                with store._file_authorization_mutation():
                    if connection.in_transaction:
                        raise PersistentWorkspaceError(
                            "恢复档案身份前发现未结束事务；原数据保持不变并拒绝写入。"
                        )
                    connection.execute("BEGIN IMMEDIATE")
                    try:
                        latest = connection.execute(
                            f"SELECT schema_version, workspace_id FROM {meta_table} LIMIT 2"
                        ).fetchall()
                        if (len(latest) != 1
                                or int(latest[0]["schema_version"]) != meta_schema_version
                                or str(latest[0]["workspace_id"]) != previous_workspace_id
                                or not has_confirmed_workspace_deletion(connection, previous_workspace_id)):
                            raise PersistentWorkspaceError(
                                "恢复档案身份的审计或标记发生变化；原数据保持不变。"
                            )
                        fallback = connection.execute(
                            "SELECT workspace_id FROM workspaces "
                            "ORDER BY created_at_utc, workspace_id LIMIT 1"
                        ).fetchone()
                        if fallback is None:
                            # Preserve every existing history row. Create one
                            # empty recovery record and its V1-format audit in
                            # the same transaction as the identity update.
                            workspace_id = str(uuid.uuid4())
                            timestamp = _iso(datetime.now(timezone.utc))
                            connection.execute(
                                """INSERT INTO workspaces
                                   (workspace_id, name, description, enabled, version,
                                    created_at_utc, updated_at_utc)
                                   VALUES (?, ?, ?, 1, 1, ?, ?)""",
                                (workspace_id, WORKSPACE_NAME,
                                 "自动恢复的空白工作空间；尚未配置启动目标。",
                                 timestamp, timestamp),
                            )
                            store._insert_permission_audit(
                                task_id=None, skill_id="workspace.launch",
                                permission="workspace.configuration", target_id=None,
                                action="workspace_created", decision="completed",
                                reason="系统依据历史删除审计自动恢复本地工作空间配置；未授予应用或目录权限",
                                occurred_at_utc=timestamp,
                                details={
                                    "workspace_id": workspace_id,
                                    "item_count": 0,
                                    "origin": "automatic_recovery",
                                },
                            )
                            created_recovery_workspace = True
                        else:
                            workspace_id = str(fallback["workspace_id"])

                        changed = connection.execute(
                            f"UPDATE {meta_table} SET workspace_id=? "
                            "WHERE schema_version=? AND workspace_id=?",
                            (workspace_id, meta_schema_version, previous_workspace_id),
                        )
                        if changed.rowcount != 1:
                            raise PersistentWorkspaceError(
                                "恢复档案身份更新未能唯一提交；原数据保持并拒绝继续。"
                            )
                        if connection.execute(
                            "SELECT 1 FROM workspaces WHERE workspace_id=? LIMIT 1",
                            (workspace_id,),
                        ).fetchone() is None:
                            raise PersistentWorkspaceError(
                                "恢复后的工作空间身份无法核验；原数据保持并拒绝继续。"
                            )
                        connection.commit()
                    except BaseException:
                        if connection.in_transaction:
                            connection.rollback()
                        raise
                if created_recovery_workspace:
                    store.notify_scenario_target_state_changed()
                    recovery_status = (
                        "已核实历史删除记录并创建空白工作空间以恢复档案访问；"
                        "原数据库及其他历史数据均予以保留。"
                    )
                else:
                    recovery_status = (
                        "已依据历史删除审计恢复到现存工作空间；"
                        "原数据库及其他工作空间均予以保留。"
                    )
                workspace = store.workspace(workspace_id)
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
            ) + (" " + recovery_status if recovery_status else ""),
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
