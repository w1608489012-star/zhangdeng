"""V2 adapter over V1 WorkspaceService/LocalStore for workspace configuration."""

from __future__ import annotations

from dataclasses import dataclass, replace
import json
import sqlite3
import threading
from typing import Any, Callable


class WorkspaceCoreError(Exception):
    """Safe, user-displayable workspace error without database paths."""

    def __init__(self, message: str, code: str):
        super().__init__(message)
        self.code = code
        self.public_message = message


class WorkspaceCoreConflict(WorkspaceCoreError):
    pass


class WorkspaceCoreValidationError(WorkspaceCoreError):
    pass


class WorkspaceCoreSaveError(WorkspaceCoreError):
    pass


@dataclass(frozen=True)
class WorkspaceTargetView:
    target_type: str
    target_id: int
    display_name: str
    enabled: bool
    state: str

    def to_dict(self) -> dict[str, object]:
        return {
            "target_type": self.target_type,
            "target_id": self.target_id,
            "display_name": self.display_name,
            "enabled": self.enabled,
            "state": self.state,
        }


@dataclass(frozen=True)
class WorkspaceSnapshot:
    workspace_id: str
    name: str
    description: str
    version: int
    enabled: bool
    items: tuple[WorkspaceTargetView, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "workspace_id": self.workspace_id,
            "name": self.name,
            "description": self.description,
            "version": self.version,
            "enabled": self.enabled,
            "items": [item.to_dict() for item in self.items],
        }


class WorkspaceRepository:
    """Map V1 service DTOs and provide a compare-and-save boundary.

    The V1 WorkspaceService.update_workspace API has no expected-version argument.
    A changed save therefore holds `BEGIN IMMEDIATE` on the same LocalStore
    connection across the version read and the call to WorkspaceService. V1's
    LocalStore connection context commits that transaction only after the
    service update and audit row complete. No schema or business SQL is copied
    here. The store and service remain owned by the creating thread.
    """

    def __init__(self, store: Any, workspace_service: Any):
        if getattr(workspace_service, "store", None) is not store:
            raise ValueError("WorkspaceService and LocalStore must share one store instance")
        self.store = store
        self.workspace_service = workspace_service
        self._owner_thread = threading.get_ident()

    def _assert_owner_thread(self) -> None:
        if threading.get_ident() != self._owner_thread:
            raise WorkspaceCoreSaveError(
                "工作空间 SQLite 服务只能在创建它的界面线程访问。", "thread_violation"
            )

    @staticmethod
    def _safe_display_name(value: object) -> str:
        # WorkspaceService returns target_path alongside display_name. Keep only
        # the display field, and collapse it to a leaf if an installation has
        # stored a path as the display name by mistake.
        text = str(value or "未命名目标").strip()
        if "/" in text or "\\" in text:
            text = text.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1]
        return text or "未命名目标"

    @classmethod
    def _snapshot(cls, row: dict[str, Any]) -> WorkspaceSnapshot:
        items: list[WorkspaceTargetView] = []
        for item in row.get("items", ()):
            display_name = cls._safe_display_name(item.get("display_name"))
            enabled = bool(item.get("enabled", False))
            if display_name in {"登记目标缺失", "登记目录缺失"}:
                state = "missing"
            elif not enabled:
                state = "disabled"
            else:
                state = "available"
            items.append(WorkspaceTargetView(
                target_type=str(item["target_type"]),
                target_id=int(item["target_id"]),
                display_name=display_name,
                enabled=enabled,
                state=state,
            ))
        return WorkspaceSnapshot(
            workspace_id=str(row["workspace_id"]),
            name=str(row["name"]),
            description=str(row["description"]),
            version=int(row["version"]),
            enabled=bool(row["enabled"]),
            items=tuple(items),
        )

    def list_workspaces(self) -> tuple[WorkspaceSnapshot, ...]:
        self._assert_owner_thread()
        # V1's DTO contains target_path. _snapshot deliberately drops it before
        # values can cross the adapter/UI boundary or reach test logs.
        return tuple(self._snapshot(row) for row in self.workspace_service.list_workspaces())

    def get_workspace(self, workspace_id: str) -> WorkspaceSnapshot | None:
        return next(
            (row for row in self.list_workspaces() if row.workspace_id == workspace_id),
            None,
        )

    @staticmethod
    def _validate_workspace_fields(name: str, description: str) -> tuple[str, str]:
        if not isinstance(name, str) or not name.strip():
            raise WorkspaceCoreValidationError("工作空间名称不能为空。", "empty_name")
        normalized_name = name.strip()
        if len(normalized_name) > 160:
            raise WorkspaceCoreValidationError("工作空间名称不能超过 160 个字符。", "name_too_long")
        if not isinstance(description, str):
            raise WorkspaceCoreValidationError("工作空间说明格式无效。", "invalid_description")
        return normalized_name, description.strip()

    def _audit_confirms(
        self, action: str, workspace_id: str, *, version: int | None = None,
        item_count: int | None = None,
    ) -> bool:
        try:
            for row in self.store.permission_audit(limit=5000):
                if (str(row["skill_id"]) != "workspace.launch"
                        or str(row["permission"]) != "workspace.configuration"
                        or str(row["action"]) != action):
                    continue
                try:
                    details = json.loads(str(row["details_json"] or "{}"))
                except (TypeError, ValueError):
                    continue
                if str(details.get("workspace_id") or "") != workspace_id:
                    continue
                if version is not None and int(details.get("version", -1)) != version:
                    continue
                if item_count is not None and int(details.get("item_count", -1)) != item_count:
                    continue
                return True
        except Exception:
            return False
        return False

    def create_workspace(self, name: str, description: str) -> WorkspaceSnapshot:
        """Create an empty V1 workspace and verify the committed row and audit."""
        self._assert_owner_thread()
        normalized_name, normalized_description = self._validate_workspace_fields(name, description)
        before = {row.workspace_id for row in self.list_workspaces()}
        connection = self.store.connection
        if connection.in_transaction:
            raise WorkspaceCoreSaveError("SQLite 尚有未结束事务；没有创建工作空间。", "transaction_already_open")
        returned_id: str | None = None
        call_error: Exception | None = None
        try:
            connection.execute("BEGIN IMMEDIATE")
            returned_id = str(self.workspace_service.create_workspace(
                normalized_name, normalized_description, [],
            ))
            if connection.in_transaction:
                raise RuntimeError("V1 service did not commit workspace creation")
        except Exception as exc:
            call_error = exc
            if connection.in_transaction:
                connection.rollback()

        try:
            rows = self.list_workspaces()
        except Exception as exc:
            raise WorkspaceCoreSaveError(
                "创建结果无法回读；状态未决，禁止重复创建，先重新核验工作空间列表。",
                "management_uncertain",
            ) from (call_error or exc)
        created = [row for row in rows if row.workspace_id not in before]
        candidates = [row for row in created if (
            row.name == normalized_name and row.description == normalized_description
            and row.enabled and row.version == 1 and not row.items
            and self._audit_confirms("workspace_created", row.workspace_id, item_count=0)
        )]
        if returned_id and len(candidates) == 1 and candidates[0].workspace_id == returned_id:
            return candidates[0]
        if not returned_id and len(candidates) == 1:
            # The V1 call may have committed before a post-commit callback failed.
            return candidates[0]
        if not created and call_error is not None:
            raise WorkspaceCoreSaveError(
                "V1 未创建工作空间；只读回读确认列表未变化。", "service_rejected"
            ) from call_error
        raise WorkspaceCoreSaveError(
            "创建结果与唯一审计事实不一致；状态未决，禁止重复创建。",
            "management_uncertain",
        ) from call_error

    def copy_workspace(self, expected: WorkspaceSnapshot, name: str) -> WorkspaceSnapshot:
        """Copy a current workspace through V1 and independently verify the new row."""
        self._assert_owner_thread()
        normalized_name, _ = self._validate_workspace_fields(name, expected.description)
        current = self.get_workspace(expected.workspace_id)
        if current != expected:
            raise WorkspaceCoreConflict("来源工作空间已变化；没有复制。", "source_changed")
        before = {row.workspace_id for row in self.list_workspaces()}
        connection = self.store.connection
        if connection.in_transaction:
            raise WorkspaceCoreSaveError("SQLite 尚有未结束事务；没有复制工作空间。", "transaction_already_open")
        returned_id: str | None = None
        call_error: Exception | None = None
        try:
            connection.execute("BEGIN IMMEDIATE")
            returned_id = str(self.workspace_service.copy_workspace(expected.workspace_id, normalized_name))
            if connection.in_transaction:
                raise RuntimeError("V1 service did not commit workspace copy")
        except Exception as exc:
            call_error = exc
            if connection.in_transaction:
                connection.rollback()
        try:
            rows = self.list_workspaces()
        except Exception as exc:
            raise WorkspaceCoreSaveError(
                "复制结果无法回读；状态未决，禁止重复复制。", "management_uncertain",
            ) from (call_error or exc)
        candidates = [row for row in rows if row.workspace_id not in before and (
            row.name == normalized_name and row.description == expected.description
            and row.enabled and row.version == 1 and row.items == expected.items
            and self._audit_confirms(
                "workspace_created", row.workspace_id, item_count=len(expected.items),
            )
        )]
        if len(candidates) == 1 and (not returned_id or candidates[0].workspace_id == returned_id):
            return candidates[0]
        if not any(row.workspace_id not in before for row in rows) and call_error is not None:
            raise WorkspaceCoreSaveError("V1 未复制工作空间；只读回读确认列表未变化。", "service_rejected") from call_error
        raise WorkspaceCoreSaveError("复制结果无法唯一核验；状态未决，禁止重复复制。", "management_uncertain") from call_error

    def set_workspace_enabled(
        self, expected: WorkspaceSnapshot, enabled: bool,
    ) -> WorkspaceSnapshot:
        self._assert_owner_thread()
        if not isinstance(enabled, bool):
            raise WorkspaceCoreValidationError("工作空间状态无效。", "invalid_enabled_state")
        current = self.get_workspace(expected.workspace_id)
        if current != expected:
            raise WorkspaceCoreConflict("工作空间版本或状态已变化；没有更改启停状态。", "state_changed")
        if current.enabled is enabled:
            return current
        connection = self.store.connection
        if connection.in_transaction:
            raise WorkspaceCoreSaveError("SQLite 尚有未结束事务；没有更改工作空间状态。", "transaction_already_open")
        call_error: Exception | None = None
        try:
            connection.execute("BEGIN IMMEDIATE")
            self.workspace_service.set_workspace_enabled(expected.workspace_id, enabled)
            if connection.in_transaction:
                raise RuntimeError("V1 service did not commit workspace state change")
        except Exception as exc:
            call_error = exc
            if connection.in_transaction:
                connection.rollback()
        try:
            result = self.get_workspace(expected.workspace_id)
        except Exception as exc:
            raise WorkspaceCoreSaveError(
                "启停结果无法回读；状态未决，禁止再次操作。", "management_uncertain",
            ) from (call_error or exc)
        if (result is not None and result.enabled is enabled
                and result.version == expected.version + 1
                and result.name == expected.name and result.description == expected.description
                and result.items == expected.items
                and self._audit_confirms("workspace_enabled" if enabled else "workspace_disabled",
                                         expected.workspace_id, version=result.version)):
            return result
        if result == expected and call_error is not None:
            raise WorkspaceCoreSaveError(
                "V1 未更改工作空间状态；只读回读确认原版本仍在。", "service_rejected",
            ) from call_error
        raise WorkspaceCoreSaveError(
            "启停结果与版本、审计事实不一致；状态未决，禁止重试。", "management_uncertain",
        ) from call_error

    def delete_workspace(
        self, expected: WorkspaceSnapshot, *, before_delete: Callable[[sqlite3.Connection], object] | None = None,
    ) -> object | None:
        self._assert_owner_thread()
        current = self.get_workspace(expected.workspace_id)
        if current != expected:
            raise WorkspaceCoreConflict("工作空间版本或状态已变化；没有删除。", "state_changed")
        connection = self.store.connection
        if connection.in_transaction:
            raise WorkspaceCoreSaveError("SQLite 尚有未结束事务；没有删除工作空间。", "transaction_already_open")
        call_error: Exception | None = None
        hook_result: object | None = None
        try:
            connection.execute("BEGIN IMMEDIATE")
            if before_delete is not None:
                hook_result = before_delete(connection)
            self.workspace_service.delete_workspace(expected.workspace_id)
            if connection.in_transaction:
                raise RuntimeError("V1 service did not commit workspace deletion")
        except Exception as exc:
            call_error = exc
            if connection.in_transaction:
                connection.rollback()
        try:
            result = self.get_workspace(expected.workspace_id)
        except Exception as exc:
            raise WorkspaceCoreSaveError(
                "删除结果无法回读；状态未决，禁止重试。", "management_uncertain",
            ) from (call_error or exc)
        if result is None:
            # V1 deletion writes its own durable workspace_deleted audit record.
            if self._audit_confirms("workspace_deleted", expected.workspace_id, version=expected.version):
                return hook_result
            raise WorkspaceCoreSaveError("工作空间已不存在，但删除审计无法核验；状态未决。", "management_uncertain") from call_error
        if result == expected and call_error is not None:
            if isinstance(call_error, WorkspaceCoreError):
                raise call_error
            raise WorkspaceCoreSaveError(
                "删除未提交；只读回读确认原工作空间仍存在。运行历史可能要求保留。", "service_rejected",
            ) from call_error
        raise WorkspaceCoreSaveError("删除后状态与预期不一致；状态未决，禁止重试。", "management_uncertain") from call_error

    @staticmethod
    def _check_current(
        expected: WorkspaceSnapshot,
        current: WorkspaceSnapshot | None,
    ) -> WorkspaceSnapshot:
        if current is None:
            raise WorkspaceCoreConflict(
                "该工作空间已被删除；本地草稿仍保留。", "deleted"
            )
        if not current.enabled:
            raise WorkspaceCoreConflict(
                "该工作空间已停用；拒绝覆盖，草稿仍保留。", "disabled"
            )
        if current.version != expected.version:
            raise WorkspaceCoreConflict(
                "数据库版本已变化；没有覆盖较新的版本，本地草稿仍保留。",
                "version_changed",
            )
        if current != expected:
            raise WorkspaceCoreConflict(
                "工作空间或目标状态已变化；没有覆盖数据库，本地草稿仍保留。",
                "state_changed",
            )
        return current

    def save_if_version(
        self,
        expected: WorkspaceSnapshot,
        name: str,
        description: str,
        items: tuple[WorkspaceTargetView, ...] | None = None,
    ) -> tuple[WorkspaceSnapshot, bool]:
        """Return (read-back snapshot, changed); failed saves never mutate draft."""
        self._assert_owner_thread()
        desired_items = expected.items if items is None else tuple(items)
        if not isinstance(name, str) or not name.strip():
            raise WorkspaceCoreValidationError("工作空间名称不能为空。", "empty_name")
        normalized_name = name.strip()
        if len(normalized_name) > 160:
            raise WorkspaceCoreValidationError("工作空间名称不能超过 160 个字符。", "name_too_long")
        if not isinstance(description, str):
            raise WorkspaceCoreValidationError("工作空间说明格式无效。", "invalid_description")
        normalized_description = description.strip()

        if (normalized_name, normalized_description, desired_items) == (
            expected.name, expected.description, expected.items
        ):
            current = self.get_workspace(expected.workspace_id)
            current = self._check_current(expected, current)
            return current, False

        connection = self.store.connection
        if connection.in_transaction:
            raise WorkspaceCoreSaveError(
                "SQLite 连接已有未结束事务；为避免混合提交，保存已拒绝。草稿仍保留。",
                "transaction_already_open",
            )

        update_called = False
        try:
            # SQLite's RESERVED write lock blocks another connection from
            # changing the row after the version check and before V1 commits.
            connection.execute("BEGIN IMMEDIATE")
            current = self.get_workspace(expected.workspace_id)
            current = self._check_current(expected, current)

            update_called = True
            self.workspace_service.update_workspace(
                expected.workspace_id,
                normalized_name,
                normalized_description,
                [(item.target_type, item.target_id) for item in desired_items],
            )
            if connection.in_transaction:
                raise WorkspaceCoreSaveError(
                    "V1 服务没有完成 SQLite 提交；保存结果未确认，草稿仍保留。",
                    "commit_not_confirmed",
                )

            # Read through V1 WorkspaceService after the service-owned commit.
            read_back = self.get_workspace(expected.workspace_id)
            if read_back is None or read_back.version != expected.version + 1:
                raise WorkspaceCoreConflict(
                    "保存后数据库版本再次变化；本地草稿仍保留，请重新读取核对。",
                    "changed_after_commit",
                )
            if (
                (read_back.name, read_back.description)
                != (normalized_name, normalized_description)
                or read_back.items != desired_items
                or read_back.enabled != expected.enabled
            ):
                raise WorkspaceCoreConflict(
                    "保存后名称、说明或目标状态与预期不一致；本地草稿仍保留。",
                    "readback_mismatch",
                )
            return read_back, True
        except WorkspaceCoreError:
            if connection.in_transaction:
                connection.rollback()
            raise
        except sqlite3.Error as exc:
            if connection.in_transaction:
                connection.rollback()
            if update_called:
                try:
                    current = self.get_workspace(expected.workspace_id)
                except Exception:
                    current = None
                if current == expected:
                    raise WorkspaceCoreSaveError(
                        "隔离测试数据库保存失败；重新读取确认原版本未变，草稿仍保留。",
                        "sqlite_failure",
                    ) from exc
                if current is not None and current.version == expected.version + 1 and (
                    current.name, current.description
                ) == (normalized_name, normalized_description) and (
                    current.items, current.enabled
                ) == (desired_items, expected.enabled):
                    raise WorkspaceCoreSaveError(
                        "V1 服务返回错误，但数据库已出现新版本；草稿保留，请重新读取确认。",
                        "commit_uncertain",
                    ) from exc
                raise WorkspaceCoreSaveError(
                    "V1 服务异常后数据库状态与原版本不同；未覆盖新状态，草稿仍保留，请重新读取。",
                    "state_after_error",
                ) from exc
            raise WorkspaceCoreSaveError(
                "隔离测试数据库保存失败；没有报告成功，本地草稿仍保留。",
                "sqlite_failure",
            ) from exc
        except ValueError as exc:
            if connection.in_transaction:
                connection.rollback()
            message = str(exc)
            if "/" in message or "\\" in message:
                message = "V1 服务拒绝当前配置；详细内容未显示以避免泄露本地路径。"
            else:
                message = f"V1 服务拒绝当前配置：{message[:180]}"
            raise WorkspaceCoreSaveError(
                f"{message} 本地草稿仍保留。", "service_rejected"
            ) from exc
        except Exception as exc:
            if connection.in_transaction:
                connection.rollback()
            message = (
                "V1 更新后发生未预期错误；保存状态需重新读取确认，本地草稿仍保留。"
                if update_called
                else "保存失败；没有报告成功，本地草稿仍保留。"
            )
            code = "update_state_uncertain" if update_called else "unexpected_failure"
            raise WorkspaceCoreSaveError(message, code) from exc


class WorkspaceEditor:
    """Draft protection and selection state shared by the Qt bridge and tests."""

    def __init__(self, repository: WorkspaceRepository):
        self.repository = repository
        self.workspaces: tuple[WorkspaceSnapshot, ...] = ()
        self.saved: WorkspaceSnapshot | None = None
        self.selected_workspace_id: str | None = None
        self.draft_name = ""
        self.draft_description = ""
        self.draft_items: tuple[WorkspaceTargetView, ...] = ()
        self.stale = False
        self.status = "准备读取隔离 SQLite 工作空间。"
        self.refresh_workspaces()
        if self.workspaces:
            self.select_workspace(self.workspaces[0].workspace_id)
        elif not self.selected_workspace_id:
            self.status = "隔离测试数据库中没有工作空间。"

    @property
    def dirty(self) -> bool:
        if self.saved is None:
            return False
        return (self.draft_name, self.draft_description, self.draft_items) != (
            self.saved.name, self.saved.description, self.saved.items
        )

    @property
    def version(self) -> int:
        return self.saved.version if self.saved is not None else 0

    @property
    def saved_name(self) -> str:
        return self.saved.name if self.saved is not None else ""

    @property
    def saved_description(self) -> str:
        return self.saved.description if self.saved is not None else ""

    @property
    def selected_items(self) -> tuple[WorkspaceTargetView, ...]:
        return self.saved.items if self.saved is not None else ()

    @property
    def selected_draft_items(self) -> tuple[WorkspaceTargetView, ...]:
        return self.draft_items if self.saved is not None else ()

    def _load(self, snapshot: WorkspaceSnapshot) -> None:
        self.saved = snapshot
        self.selected_workspace_id = snapshot.workspace_id
        self.draft_name = snapshot.name
        self.draft_description = snapshot.description
        self.draft_items = snapshot.items
        self.stale = False

    def clear_selection(self, message: str = "没有选中的工作空间。") -> None:
        self.saved = None
        self.selected_workspace_id = None
        self.draft_name = ""
        self.draft_description = ""
        self.draft_items = ()
        self.stale = False
        self.status = message

    def refresh_workspaces(self) -> bool:
        try:
            rows = self.repository.list_workspaces()
        except Exception:
            self.status = "读取隔离 SQLite 失败；当前草稿和列表保持不变。"
            return False
        self.workspaces = rows
        if self.selected_workspace_id is not None:
            current = next(
                (row for row in rows if row.workspace_id == self.selected_workspace_id), None
            )
            if current is None:
                self.stale = True
                self.status = "所选工作空间已从数据库删除；当前草稿仍保留。"
            elif self.saved is not None and current != self.saved:
                if self.dirty:
                    self.stale = True
                    self.status = "数据库版本或目标状态已变化；当前草稿仍保留。"
                else:
                    self._load(current)
                    self.status = f"已重新读取 v{current.version}。"
        else:
            self.status = f"已读取 {len(rows)} 个隔离工作空间。"
        return True

    def select_workspace(self, workspace_id: str) -> bool:
        same_selection = (
            self.selected_workspace_id == workspace_id and self.saved is not None
        )
        if self.dirty and not same_selection:
            self.status = "当前有未保存草稿；没有切换工作空间或丢弃草稿。"
            return False
        try:
            snapshot = self.repository.get_workspace(workspace_id)
        except Exception:
            self.status = "读取所选工作空间失败；当前状态保持不变。"
            return False
        if snapshot is None:
            if same_selection and self.dirty:
                self.stale = True
                self.status = "所选工作空间已删除；当前未保存草稿仍保留。"
                return False
            self.status = "该工作空间已不存在；当前状态保持不变。"
            return False

        if same_selection and self.dirty:
            if snapshot != self.saved:
                self.stale = True
                self.status = "工作空间版本或目标状态已变化；当前未保存草稿仍保留。"
                return False
            self.status = "当前工作空间存在未保存草稿；草稿仍保留。"
            return True

        self._load(snapshot)
        self.workspaces = tuple(
            snapshot if row.workspace_id == snapshot.workspace_id else row
            for row in self.workspaces
        )
        self.status = (
            f"已重新读取工作空间 v{snapshot.version}。"
            if same_selection
            else f"已选择工作空间 v{snapshot.version}。"
        )
        return True

    def edit_name(self, value: str) -> None:
        if self.saved is None:
            self.status = "没有选中的工作空间，不能编辑。"
            return
        self.draft_name = value
        self.status = "存在未保存草稿。" if self.dirty else "草稿与已保存版本一致。"

    def edit_description(self, value: str) -> None:
        if self.saved is None:
            self.status = "没有选中的工作空间，不能编辑。"
            return
        self.draft_description = value
        self.status = "存在未保存草稿。" if self.dirty else "草稿与已保存版本一致。"

    def edit_items(self, items: tuple[WorkspaceTargetView, ...]) -> None:
        if self.saved is None:
            self.status = "没有选中的工作空间，不能编辑目标草稿。"
            return
        if not isinstance(items, tuple) or any(
            not isinstance(item, WorkspaceTargetView) for item in items
        ):
            self.status = "目标草稿格式无效；没有修改配置。"
            return
        self.draft_items = items
        self.status = "存在未保存草稿。" if self.dirty else "草稿与已保存版本一致。"

    def save(self) -> bool:
        if self.saved is None:
            self.status = "没有选中的工作空间，无法保存。"
            return False
        try:
            snapshot, changed = self.repository.save_if_version(
                self.saved, self.draft_name, self.draft_description, self.draft_items
            )
        except WorkspaceCoreConflict as exc:
            self.stale = True
            self.status = exc.public_message
            return False
        except WorkspaceCoreValidationError as exc:
            self.status = exc.public_message
            return False
        except WorkspaceCoreSaveError as exc:
            if exc.code in {
                "commit_uncertain", "state_after_error", "update_state_uncertain",
            }:
                self.stale = True
            self.status = exc.public_message
            return False
        self._load(snapshot)
        self.workspaces = tuple(
            snapshot if row.workspace_id == snapshot.workspace_id else row
            for row in self.workspaces
        )
        self.status = (
            f"没有变化；仍为 v{snapshot.version}。"
            if not changed
            else f"已通过 V1 WorkspaceService 保存并重新读取 v{snapshot.version}。"
        )
        return True

    def reload_selected(self, *, discard_draft: bool = False) -> bool:
        if self.saved is None or self.selected_workspace_id is None:
            self.status = "没有选中的工作空间可重新读取。"
            return False
        if self.dirty and not discard_draft:
            self.status = "重新读取会放弃草稿；请先明确选择“丢弃草稿并重新读取”。"
            return False
        try:
            snapshot = self.repository.get_workspace(self.selected_workspace_id)
        except Exception:
            self.status = "重新读取失败；本地草稿仍保留。"
            return False
        if snapshot is None:
            if discard_draft:
                self.saved = None
                self.selected_workspace_id = None
                self.draft_name = ""
                self.draft_description = ""
                self.draft_items = ()
                self.stale = False
                self.status = "所选工作空间已删除；草稿已按明确操作丢弃。"
            else:
                self.stale = True
                self.status = "所选工作空间已删除；当前草稿仍保留。"
            return False
        self._load(snapshot)
        self.workspaces = tuple(
            snapshot if row.workspace_id == snapshot.workspace_id else row
            for row in self.workspaces
        )
        self.status = f"已重新读取 v{snapshot.version}。"
        return True

    def discard_and_reload(self) -> bool:
        return self.reload_selected(discard_draft=True)
