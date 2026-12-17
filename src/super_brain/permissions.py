"""Single permission gate for execution-capable built-in skills."""

from __future__ import annotations

import json
import os
import sqlite3
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Mapping

from .applications import ApplicationRegistry, ApplicationSnapshot
from .coordination import CoordinationService, SchedulingWait
from .file_operations import (
    DirectoryIdentity,
    FileSafetyError,
    validate_authorized_directory,
    validate_file_in_directory,
    is_direct_file_in_directory,
)
from .skills import SkillRegistry
from .storage import LocalStore


class PermissionDenied(PermissionError):
    pass


_AUTHORIZATION_ISSUER = object()
_FILE_AUTHORIZATION_ISSUER = object()
_FILE_PLAN_PERMIT_ISSUER = object()
_FILE_SEARCH_PERMIT_ISSUER = object()
_LOCAL_OPERATION_ISSUER = object()
_LOCAL_OPERATION_PERMIT_ISSUER = object()


@dataclass(frozen=True)
class AuthorizedApplicationLaunch:
    task_id: str
    skill_id: str
    permission: str
    application: ApplicationSnapshot
    user_confirmed: bool
    _issuer_token: object = field(repr=False, compare=False)
    workspace_id: str | None = None
    workspace_version: int | None = None


@dataclass(frozen=True)
class AuthorizedFileRename:
    task_id: str
    plan_id: str
    directory_id: int
    plan_version: int
    user_confirmed: bool
    _issuer_token: object = field(repr=False, compare=False)


@dataclass(frozen=True)
class AuthorizedFileSearch:
    task_id: str
    directory_id: int
    _issuer_token: object = field(repr=False, compare=False)


@dataclass(frozen=True)
class FilePlanPermit:
    task_id: str
    plan_id: str
    directory_id: int
    plan_version: int
    _issuer_token: object = field(repr=False, compare=False)


@dataclass(frozen=True)
class FileSearchPermit:
    task_id: str
    directory_id: int
    canonical_path: str
    recursive: bool
    _issuer_token: object = field(repr=False, compare=False)


@dataclass(frozen=True)
class AuthorizedLocalOperation:
    """One user-confirmed local operation; contains no clipboard text."""
    task_id: str
    skill_id: str
    permission: str
    user_confirmed: bool
    _issuer_token: object = field(repr=False, compare=False)
    resource_id: str | None = None
    expected_version: int | None = None
    canonical_path: str | None = None
    workspace_id: str | None = None
    workspace_version: int | None = None


@dataclass(frozen=True)
class LocalOperationPermit:
    task_id: str
    skill_id: str
    permission: str
    resource_id: str | None
    canonical_path: str | None
    _issuer_token: object = field(repr=False, compare=False)


def is_valid_local_operation_authorization(value: object) -> bool:
    return (
        isinstance(value, AuthorizedLocalOperation)
        and value._issuer_token is _LOCAL_OPERATION_ISSUER
        and value.user_confirmed
        and bool(value.task_id and value.skill_id and value.permission)
    )


def is_valid_local_operation_permit(value: object) -> bool:
    return isinstance(value, LocalOperationPermit) and value._issuer_token is _LOCAL_OPERATION_PERMIT_ISSUER


def is_valid_application_launch_authorization(value: object) -> bool:
    return (
        isinstance(value, AuthorizedApplicationLaunch)
        and value._issuer_token is _AUTHORIZATION_ISSUER
        and value.user_confirmed
        and value.skill_id == "app.launch"
        and value.permission == "application.launch"
        and bool(value.task_id)
    )


def is_valid_file_rename_authorization(value: object) -> bool:
    return (
        isinstance(value, AuthorizedFileRename)
        and value._issuer_token is _FILE_AUTHORIZATION_ISSUER
        and value.user_confirmed
        and value.task_id != ""
        and value.plan_id != ""
        and value.directory_id > 0
        and value.plan_version > 0
    )


def is_valid_file_plan_permit(value: object) -> bool:
    return isinstance(value, FilePlanPermit) and value._issuer_token is _FILE_PLAN_PERMIT_ISSUER


def is_valid_file_search_permit(value: object) -> bool:
    return isinstance(value, FileSearchPermit) and value._issuer_token is _FILE_SEARCH_PERMIT_ISSUER


class PermissionService:
    """Revalidates the exact operation and exact registered target before execution."""

    def __init__(
        self,
        store: LocalStore,
        skills: SkillRegistry,
        applications: ApplicationRegistry,
    ) -> None:
        self.store = store
        self.skills = skills
        self.applications = applications

    def check_application_launch(
        self, skill_id: str, target_id: int
    ) -> ApplicationSnapshot:
        registered = self.skills.get(skill_id)
        if not registered.enabled:
            raise PermissionDenied("技能已停用")
        manifest = registered.manifest
        if manifest.requires_network or any(
            item == "network" or item.startswith("network.")
            for item in manifest.permissions
        ):
            raise PermissionDenied("当前版本拒绝执行声明联网的技能")
        permission = "application.launch"
        if permission not in manifest.permissions:
            raise PermissionDenied("技能清单没有声明应用启动权限")
        if not self.store.has_permission_grant(skill_id, permission, target_id):
            raise PermissionDenied("没有针对该应用路径的有效授权")
        snapshot = self.applications.validate_target(target_id)
        return snapshot

    def check_file_directory(
        self, skill_id: str, directory_id: int, permission: str,
    ) -> tuple[Path, bool]:
        expected = {
            ("file.search", "filesystem.search"),
            ("file.rename", "filesystem.rename"),
            ("filesystem.open_directory", "filesystem.open_directory"),
        }
        if (skill_id, permission) not in expected:
            raise PermissionDenied("技能与目录权限不匹配")
        registered = self.skills.get(skill_id)
        if not registered.enabled:
            raise PermissionDenied("文件技能已停用")
        manifest = registered.manifest
        if manifest.requires_network or permission not in manifest.permissions:
            raise PermissionDenied("技能没有声明本地文件操作权限，或声明联网权限")
        if any(item == "network" or item.startswith("network.") for item in manifest.permissions):
            raise PermissionDenied("离线文件技能不能声明联网权限")
        directory = self.store.get_file_directory(directory_id)
        grant = self.store.file_directory_grant(directory_id, skill_id, permission)
        if directory is None or not bool(directory["enabled"]):
            raise PermissionDenied("授权目录不存在或已停用")
        if grant is None or not bool(grant["enabled"]):
            raise PermissionDenied("没有该技能对应的有效目录授权")
        try:
            path, identity = validate_authorized_directory(
                str(directory["canonical_path"]), for_write=(permission == "filesystem.rename"),
            )
            stored_identity = DirectoryIdentity.from_mapping(
                json.loads(str(directory["directory_identity_json"]))
            )
        except (OSError, ValueError, TypeError, KeyError) as exc:
            raise PermissionDenied(f"授权目录状态无法验证：{exc}") from exc
        if identity != stored_identity:
            raise PermissionDenied("授权目录在登记后已被替换；请重新登记并确认")
        return path, bool(grant["recursive"])

    def check_file_directory_in_transaction(
        self, connection: sqlite3.Connection, skill_id: str, directory_id: int, permission: str,
    ) -> tuple[Path, bool]:
        """Revalidate a file scope using the caller's active SQLite transaction.

        The caller owns transaction lifetime. Using this at an operation point
        lets a short ``BEGIN IMMEDIATE`` serialize skill/grant revocation with a
        bounded local read, while retaining the same validation rules as the
        ordinary PermissionService entry point.
        """
        error, directory_path, recursive = self._file_access_state(
            connection, skill_id, directory_id, permission,
        )
        if error is not None or directory_path is None:
            raise PermissionDenied(error or "文件授权状态未知")
        return Path(directory_path), recursive

    def issue_local_operation(
        self,
        task_id: str,
        skill_id: str,
        permission: str,
        *,
        user_confirmed: bool,
        resource_id: str | None = None,
        expected_version: int | None = None,
        workspace_id: str | None = None,
        workspace_version: int | None = None,
    ) -> AuthorizedLocalOperation:
        """Issue a narrow one-shot token after the caller's explicit confirmation."""
        if not user_confirmed:
            raise PermissionDenied("此项本地操作需要本次用户确认")
        registered = self.skills.get(skill_id)
        manifest = registered.manifest
        if not registered.enabled:
            raise PermissionDenied("技能已停用")
        if manifest.requires_network or permission not in manifest.permissions or any(
            item == "network" or item.startswith("network.") for item in manifest.permissions
        ):
            raise PermissionDenied("技能当前未声明允许的离线操作")
        task = self.store.get_task(task_id)
        if (task is None or str(task["skill_id"]) != skill_id
                or task["status"] != "awaiting_authorization"):
            raise PermissionDenied("本地操作任务不再等待用户确认")

        canonical_path = None
        if skill_id == "filesystem.open_directory" and permission == "filesystem.open_directory":
            if resource_id is None:
                raise PermissionDenied("打开目录操作缺少目录授权目标")
            directory_id = int(resource_id)
            path, _ = self.check_file_directory(skill_id, directory_id, permission)
            canonical_path = str(path)
            if task["target_path"] != canonical_path:
                raise PermissionDenied("任务路径与明确授予的目录不一致")
        elif skill_id == "workspace.launch" and permission == "workspace.launch":
            if not resource_id or expected_version is None:
                raise PermissionDenied("工作空间操作缺少版本化预览目标")
            workspace = self.store.workspace(resource_id)
            if (workspace is None or not bool(workspace["enabled"])
                    or int(workspace["version"]) != expected_version):
                raise PermissionDenied("工作空间已停用或预览后发生变化")
        elif skill_id == "clipboard.transform_text" and permission == "clipboard.transform_text":
            if resource_id is not None:
                raise PermissionDenied("剪贴板任务不能携带额外目标")
        elif skill_id == "desktop.window.switch" and permission == "desktop.window.activate":
            if (not isinstance(resource_id, str) or len(resource_id) != 64
                    or any(character not in "0123456789abcdef" for character in resource_id)
                    or expected_version is not None or workspace_id is not None
                    or workspace_version is not None
                    or task["target_path"] != f"window:{resource_id}"):
                raise PermissionDenied("窗口切换请求缺少本次选择的有效窗口身份")
        else:
            raise PermissionDenied("统一权限服务不支持该本地操作组合")
        return AuthorizedLocalOperation(
            task_id, skill_id, permission, True, _LOCAL_OPERATION_ISSUER,
            resource_id, expected_version, canonical_path, workspace_id, workspace_version,
        )

    def claim_local_operation(
        self, authorization: AuthorizedLocalOperation,
    ) -> LocalOperationPermit:
        """Atomically consume confirmation and recheck live skill/target state."""
        if not is_valid_local_operation_authorization(authorization):
            raise PermissionDenied("本地操作缺少统一权限服务签发的一次性确认")
        with self.store.file_authorization_lock.acquire(timeout_seconds=3.0):
            timestamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
            connection = self._worker_connection()
            try:
                connection.execute("BEGIN IMMEDIATE")
                task = connection.execute(
                    """SELECT task_id, skill_id, status, authorization_decision,
                              execution_attempted_at_utc, target_path
                         FROM tasks WHERE task_id = ?""",
                    (authorization.task_id,),
                ).fetchone()
                if task is None:
                    raise PermissionDenied("本地操作任务不存在")
                if (str(task["skill_id"]) != authorization.skill_id
                        or task["status"] != "pending"
                        or task["authorization_decision"] != "approved"
                        or task["execution_attempted_at_utc"] is not None):
                    self._deny_local_claim(connection, authorization, timestamp,
                                           "任务状态已变化或一次性确认已使用")
                    connection.commit()
                    raise PermissionDenied("任务状态已变化或一次性确认已使用")

                skill = connection.execute(
                    "SELECT enabled, permissions_json, requires_network FROM skills WHERE skill_id = ?",
                    (authorization.skill_id,),
                ).fetchone()
                try:
                    permissions = json.loads(str(skill["permissions_json"])) if skill else None
                except (TypeError, ValueError, json.JSONDecodeError):
                    permissions = None
                if (skill is None or not bool(skill["enabled"]) or bool(skill["requires_network"])
                        or not isinstance(permissions, list)
                        or authorization.permission not in permissions
                        or any(not isinstance(item, str) or item == "network"
                               or item.startswith("network.") for item in permissions)):
                    reason = "技能已停用或当前权限记录不符合离线执行要求"
                    self._deny_local_claim(connection, authorization, timestamp, reason)
                    connection.commit()
                    raise PermissionDenied(reason)

                canonical_path = authorization.canonical_path
                if authorization.skill_id == "workspace.launch":
                    workspace = connection.execute(
                        "SELECT enabled, version FROM workspaces WHERE workspace_id = ?",
                        (authorization.resource_id,),
                    ).fetchone()
                    if (workspace is None or not bool(workspace["enabled"])
                            or int(workspace["version"]) != authorization.expected_version):
                        reason = "工作空间已停用或预览后发生变化"
                        self._deny_local_claim(connection, authorization, timestamp, reason)
                        connection.commit()
                        raise PermissionDenied(reason)
                elif authorization.skill_id == "filesystem.open_directory":
                    try:
                        directory_id = int(authorization.resource_id or "")
                        error, path, _ = self._file_access_state(
                            connection, authorization.skill_id, directory_id,
                            "filesystem.open_directory",
                        )
                    except (TypeError, ValueError):
                        error, path = "目录授权目标无效", None
                    if (error is not None or path is None or path != authorization.canonical_path
                            or str(task["target_path"]) != authorization.canonical_path):
                        reason = error or "打开目录目标与用户确认的路径不一致"
                        self._deny_local_claim(connection, authorization, timestamp, reason)
                        connection.commit()
                        raise PermissionDenied(reason)
                    canonical_path = path
                elif authorization.skill_id == "desktop.window.switch":
                    token = authorization.resource_id
                    if (authorization.permission != "desktop.window.activate"
                            or not isinstance(token, str) or len(token) != 64
                            or any(character not in "0123456789abcdef" for character in token)
                            or task["target_path"] != f"window:{token}"):
                        reason = "窗口切换目标绑定无效；未调用 Windows 窗口接口"
                        self._deny_local_claim(connection, authorization, timestamp, reason)
                        connection.commit()
                        raise PermissionDenied(reason)

                if authorization.workspace_id is not None:
                    coordinator = connection.execute(
                        "SELECT enabled, requires_network, permissions_json FROM skills WHERE skill_id = 'workspace.launch'"
                    ).fetchone()
                    workspace_context = connection.execute(
                        "SELECT enabled, version FROM workspaces WHERE workspace_id = ?",
                        (authorization.workspace_id,),
                    ).fetchone()
                    try:
                        coordinator_permissions = json.loads(str(coordinator["permissions_json"])) if coordinator else None
                    except (TypeError, ValueError, json.JSONDecodeError):
                        coordinator_permissions = None
                    if (coordinator is None or not bool(coordinator["enabled"])
                            or bool(coordinator["requires_network"])
                            or not isinstance(coordinator_permissions, list)
                            or any(not isinstance(item, str) or item == "network"
                                   or item.startswith("network.") for item in coordinator_permissions)
                            or "workspace.launch" not in coordinator_permissions
                            or workspace_context is None or not bool(workspace_context["enabled"])
                            or int(workspace_context["version"]) != authorization.workspace_version):
                        reason = "工作空间在该项目执行前已停用或发生变化"
                        self._deny_local_claim(connection, authorization, timestamp, reason)
                        connection.commit()
                        raise PermissionDenied(reason)

                admission = CoordinationService.claim_job_tx(
                    connection, "task", authorization.task_id, owner_id=uuid.uuid4().hex,
                )
                if not admission.admitted:
                    connection.commit()
                    raise SchedulingWait(admission.explanation, admission.reason_code)

                cursor = connection.execute(
                    """UPDATE tasks SET execution_attempted_at_utc = ?, status = 'running',
                              started_at_utc = ?
                         WHERE task_id = ? AND status = 'pending'
                           AND authorization_decision = 'approved'
                           AND execution_attempted_at_utc IS NULL""",
                    (timestamp, timestamp, authorization.task_id),
                )
                if cursor.rowcount != 1:
                    self._deny_local_claim(connection, authorization, timestamp,
                                           "一次性确认已被其他请求领取")
                    connection.commit()
                    raise PermissionDenied("一次性确认已被其他请求领取")
                self._insert_task_event(
                    connection, authorization.task_id, "pending", "running",
                    "local_operation_claimed", timestamp,
                    {"permission": authorization.permission},
                )
                details: dict[str, object] = {}
                if authorization.skill_id == "workspace.launch":
                    details = {"workspace_id": authorization.resource_id,
                               "workspace_version": authorization.expected_version}
                elif authorization.skill_id == "filesystem.open_directory":
                    details = {"directory_id": int(authorization.resource_id or "")}
                elif authorization.skill_id == "desktop.window.switch":
                    details = {"operation": "activate_selected_window"}
                self._insert_permission_audit(
                    connection, authorization.task_id, authorization.skill_id,
                    authorization.permission, None, "execution_gate", "approved",
                    "用户确认已在执行关口复核并一次性领取", timestamp, details,
                )
                if authorization.skill_id == "workspace.launch":
                    connection.execute(
                        """UPDATE workspace_runs SET state = 'running', started_at_utc = ?
                           WHERE task_id = ? AND state = 'pending'""",
                        (timestamp, authorization.task_id),
                    )
                connection.commit()
                return LocalOperationPermit(
                    authorization.task_id, authorization.skill_id,
                    authorization.permission, authorization.resource_id,
                    canonical_path, _LOCAL_OPERATION_PERMIT_ISSUER,
                )
            except PermissionDenied:
                if connection.in_transaction:
                    connection.rollback()
                raise
            except sqlite3.Error:
                if connection.in_transaction:
                    connection.rollback()
                raise
            finally:
                connection.close()

    def _deny_local_claim(
        self, connection: sqlite3.Connection, authorization: AuthorizedLocalOperation,
        timestamp: str, reason: str,
    ) -> None:
        task = connection.execute(
            "SELECT status, authorization_decision FROM tasks WHERE task_id = ?",
            (authorization.task_id,),
        ).fetchone()
        if task is not None and task["status"] == "pending":
            connection.execute(
                """UPDATE tasks SET execution_attempted_at_utc = COALESCE(execution_attempted_at_utc, ?),
                          status = 'failed', authorization_decision = 'denied',
                          ended_at_utc = ?, failure_reason = ? WHERE task_id = ? AND status = 'pending'""",
                (timestamp, timestamp, reason[:1000], authorization.task_id),
            )
            self._insert_task_event(
                connection, authorization.task_id, "pending", "failed",
                "local_operation_execution_denied", timestamp,
                {"category": "execution_gate_denied"},
            )
            if authorization.skill_id == "workspace.launch":
                connection.execute(
                    """UPDATE workspace_runs SET state = 'failed', ended_at_utc = ?,
                              summary_json = ? WHERE task_id = ? AND state IN ('pending', 'running')""",
                    (timestamp, json.dumps({"category": "execution_gate_denied"}), authorization.task_id),
                )
                connection.execute(
                    """UPDATE workspace_run_items SET state = 'not_attempted',
                              result_category = 'execution_gate_denied',
                              result_detail = '工作空间执行关口拒绝；没有启动项目。'
                       WHERE run_id = (SELECT run_id FROM workspace_runs WHERE task_id = ?)
                         AND state = 'ready'""",
                    (authorization.task_id,),
                )
        self._insert_permission_audit(
            connection, authorization.task_id, authorization.skill_id,
            authorization.permission, None, "execution_gate", "denied",
            reason[:1000], timestamp,
            ({"resource_id": authorization.resource_id}
             if authorization.skill_id not in {"clipboard.transform_text", "desktop.window.switch"} else {}),
        )

    def issue_file_rename(
        self, task_id: str, plan_id: str, *, user_confirmed: bool,
    ) -> AuthorizedFileRename:
        if not user_confirmed:
            raise PermissionDenied("每个批量重命名计划都需要本次用户确认")
        task = self.store.get_task(task_id)
        plan = self.store.file_operation_plan(task_id)
        if (
            task is None or task["skill_id"] != "file.rename"
            or task["status"] != "awaiting_authorization"
            or plan is None or plan["plan_id"] != plan_id
            or plan["state"] != "awaiting_authorization"
        ):
            raise PermissionDenied("文件计划已变化或不再等待本次确认")
        items = self.store.file_operation_items(task_id)
        if not items or any(item["preflight_state"] != "ready" for item in items):
            raise PermissionDenied("文件计划为空或含有未通过预检的项目")
        root, _ = self.check_file_directory("file.rename", int(plan["directory_id"]), "filesystem.rename")
        if str(task["target_path"]) != str(root):
            raise PermissionDenied("任务登记目标与授权目录不一致")
        return AuthorizedFileRename(
            task_id, plan_id, int(plan["directory_id"]), int(plan["plan_version"]),
            True, _FILE_AUTHORIZATION_ISSUER,
        )

    def issue_file_search(self, task_id: str, directory_id: int) -> AuthorizedFileSearch:
        task = self.store.get_task(task_id)
        if (
            task is None or task["skill_id"] != "file.search"
            or task["status"] != "pending" or task["authorization_decision"] != "approved"
        ):
            raise PermissionDenied("搜索任务状态无效")
        root, _ = self.check_file_directory("file.search", directory_id, "filesystem.search")
        if str(task["target_path"]) != str(root):
            raise PermissionDenied("搜索任务登记目标与授权目录不一致")
        return AuthorizedFileSearch(task_id, directory_id, _FILE_AUTHORIZATION_ISSUER)

    def claim_file_search(self, authorization: AuthorizedFileSearch) -> FileSearchPermit:
        if (
            not isinstance(authorization, AuthorizedFileSearch)
            or authorization._issuer_token is not _FILE_AUTHORIZATION_ISSUER
        ):
            raise PermissionDenied("搜索请求缺少授权服务签发的许可")
        return self._claim_file_read_only(authorization)

    def _claim_file_read_only(self, authorization: AuthorizedFileSearch) -> FileSearchPermit:
        timestamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
        connection = self._worker_connection()
        try:
            connection.execute("BEGIN IMMEDIATE")
            task = connection.execute(
                "SELECT * FROM tasks WHERE task_id = ?", (authorization.task_id,),
            ).fetchone()
            if task is None:
                raise PermissionDenied("搜索任务不存在")
            if task["execution_attempted_at_utc"] is not None:
                self._record_execution_denial(
                    connection, authorization.task_id, "file.search", None, timestamp,
                    "搜索请求的一次性授权已经使用", action="duplicate_submission",
                )
                connection.commit()
                raise PermissionDenied("搜索任务已执行，拒绝重复提交")
            if task["skill_id"] != "file.search" or task["status"] != "pending" or task["authorization_decision"] != "approved":
                raise PermissionDenied("搜索任务状态已变化")
            error, directory_path, recursive = self._file_access_state(
                connection, "file.search", authorization.directory_id, "filesystem.search",
            )
            if error is None and str(task["target_path"]) != directory_path:
                error = "搜索任务目标目录与当前授权目录不一致"
            if error:
                self._record_file_claim_failure(
                    connection, authorization.task_id, "file.search", authorization.directory_id,
                    timestamp, error,
                )
                connection.commit()
                raise PermissionDenied(error)
            admission = CoordinationService.claim_job_tx(
                connection, "task", authorization.task_id, owner_id=uuid.uuid4().hex,
            )
            if not admission.admitted:
                connection.commit()
                raise SchedulingWait(admission.explanation, admission.reason_code)
            claimed = connection.execute(
                """UPDATE tasks SET execution_attempted_at_utc = ?, status = 'running', started_at_utc = ?
                     WHERE task_id = ? AND status = 'pending' AND execution_attempted_at_utc IS NULL""",
                (timestamp, timestamp, authorization.task_id),
            )
            if claimed.rowcount != 1:
                raise PermissionDenied("搜索任务的一次性执行许可已被占用")
            self._insert_task_event(
                connection, authorization.task_id, "pending", "running", "file_search_claimed",
                timestamp, {"directory_id": authorization.directory_id},
            )
            self._insert_permission_audit(
                connection, authorization.task_id, "file.search", "filesystem.search",
                None, "execution_gate", "approved", "搜索前重新核对技能、目录授权和路径",
                timestamp, {"directory_id": authorization.directory_id},
            )
            connection.commit()
            assert directory_path is not None
            return FileSearchPermit(
                authorization.task_id, authorization.directory_id,
                directory_path, recursive, _FILE_SEARCH_PERMIT_ISSUER,
            )
        except PermissionDenied:
            if connection.in_transaction:
                connection.rollback()
            raise
        except sqlite3.Error:
            if connection.in_transaction:
                connection.rollback()
            raise
        finally:
            connection.close()

    def claim_file_rename(self, authorization: AuthorizedFileRename) -> FilePlanPermit:
        if not is_valid_file_rename_authorization(authorization):
            raise PermissionDenied("重命名请求缺少本次用户确认的有效授权")
        timestamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
        connection = self._worker_connection()
        try:
            connection.execute("BEGIN IMMEDIATE")
            task = connection.execute(
                "SELECT * FROM tasks WHERE task_id = ?", (authorization.task_id,),
            ).fetchone()
            if task is None:
                raise PermissionDenied("文件任务不存在")
            if task["execution_attempted_at_utc"] is not None:
                self._record_execution_denial(
                    connection, authorization.task_id, "file.rename", authorization.directory_id,
                    timestamp, "该重命名计划的一次性授权已经使用", action="duplicate_submission",
                )
                connection.commit()
                raise PermissionDenied("该重命名确认已使用，拒绝重复提交")
            plan = connection.execute(
                "SELECT * FROM file_operation_plans WHERE task_id = ?", (authorization.task_id,),
            ).fetchone()
            error = None
            if task["skill_id"] != "file.rename":
                reason = "任务调用技能与文件重命名请求不符"
                self._record_execution_denial(
                    connection, authorization.task_id, "file.rename", authorization.directory_id,
                    timestamp, reason, action="execution_state_check",
                )
                connection.commit()
                raise PermissionDenied(reason)
            if task["status"] != "pending" or task["authorization_decision"] != "approved":
                reason = "任务已取消、结束或未获批准；旧请求不能执行"
                self._record_execution_denial(
                    connection, authorization.task_id, "file.rename", authorization.directory_id,
                    timestamp, reason, action="execution_state_check",
                )
                connection.commit()
                raise PermissionDenied(reason)
            elif (
                plan is None or plan["plan_id"] != authorization.plan_id
                or plan["plan_version"] != authorization.plan_version
                or plan["directory_id"] != authorization.directory_id
                or plan["state"] != "pending"
            ):
                error = "计划版本、目录或状态与用户确认内容不一致"
            if error is None:
                error, current_root, _ = self._file_access_state(
                    connection, "file.rename", authorization.directory_id, "filesystem.rename",
                )
                if error is None and str(task["target_path"]) != current_root:
                    error = "任务目标目录与当前授权目录不一致"
            if error is None:
                item_rows = connection.execute(
                    "SELECT preflight_state FROM file_operation_items WHERE task_id = ?",
                    (authorization.task_id,),
                ).fetchall()
                if not item_rows or any(row["preflight_state"] != "ready" for row in item_rows):
                    error = "计划项目为空或预检状态已变化"
            if error is not None:
                self._record_file_claim_failure(
                    connection, authorization.task_id, "file.rename", authorization.directory_id,
                    timestamp, error,
                )
                connection.commit()
                raise PermissionDenied(error)
            admission = CoordinationService.claim_job_tx(
                connection, "task", authorization.task_id, owner_id=uuid.uuid4().hex,
            )
            if not admission.admitted:
                connection.commit()
                raise SchedulingWait(admission.explanation, admission.reason_code)
            claimed = connection.execute(
                """UPDATE tasks SET execution_attempted_at_utc = ?, status = 'running', started_at_utc = ?
                     WHERE task_id = ? AND status = 'pending' AND execution_attempted_at_utc IS NULL""",
                (timestamp, timestamp, authorization.task_id),
            )
            if claimed.rowcount != 1:
                self._record_execution_denial(
                    connection, authorization.task_id, "file.rename", authorization.directory_id,
                    timestamp, "一次性文件计划已被另一个请求领取", action="duplicate_submission",
                )
                connection.commit()
                raise PermissionDenied("一次性文件计划已被占用，拒绝重复执行")
            connection.execute(
                """UPDATE file_operation_plans SET state = 'running', started_at_utc = ?
                   WHERE task_id = ? AND state = 'pending'""",
                (timestamp, authorization.task_id),
            )
            self._insert_task_event(
                connection, authorization.task_id, "pending", "running", "file_plan_claimed",
                timestamp, {"plan_id": authorization.plan_id, "plan_version": authorization.plan_version},
            )
            self._insert_permission_audit(
                connection, authorization.task_id, "file.rename", "filesystem.rename",
                None, "execution_gate", "approved",
                "重命名开始前重新核对技能、目录授权、计划版本和用户批准",
                timestamp, {"directory_id": authorization.directory_id, "plan_id": authorization.plan_id},
            )
            connection.commit()
            return FilePlanPermit(
                authorization.task_id, authorization.plan_id, authorization.directory_id,
                authorization.plan_version, _FILE_PLAN_PERMIT_ISSUER,
            )
        except PermissionDenied:
            if connection.in_transaction:
                connection.rollback()
            raise
        except sqlite3.Error:
            if connection.in_transaction:
                connection.rollback()
            raise
        finally:
            connection.close()

    def execute_file_item(
        self,
        permit: FilePlanPermit,
        item_index: int,
        operation: Callable[[Mapping[str, object]], tuple[str, Mapping[str, object]]],
    ) -> tuple[str, dict[str, object]]:
        """Run the irreversible item inside the cross-service authorization interval.

        The file authorization mutex is the linearization boundary. The current
        skill, grant, task, plan, scope and paths are checked while holding it;
        the item is marked running before invoking the native operation, and the
        result is persisted before releasing it. A revocation that acquires the
        mutex first is observed here; otherwise it cannot commit until this item
        and its result audit finish.
        """
        if not is_valid_file_plan_permit(permit):
            raise PermissionDenied("文件项缺少统一权限服务签发的计划许可")
        with self.store.file_authorization_lock.acquire(timeout_seconds=3.0):
            timestamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
            connection = self._worker_connection()
            try:
                connection.execute("BEGIN IMMEDIATE")
                task = connection.execute(
                    "SELECT status, execution_attempted_at_utc, target_path FROM tasks WHERE task_id = ?",
                    (permit.task_id,),
                ).fetchone()
                plan = connection.execute(
                    "SELECT directory_id, plan_id, plan_version, state FROM file_operation_plans WHERE task_id = ?",
                    (permit.task_id,),
                ).fetchone()
                item = connection.execute(
                    """SELECT source_path, destination_path, source_identity_json,
                              parent_identity_json, preflight_state, state
                         FROM file_operation_items WHERE task_id = ? AND item_index = ?""",
                    (permit.task_id, item_index),
                ).fetchone()
                if (
                    task is None or task["status"] != "running"
                    or task["execution_attempted_at_utc"] is None
                    or plan is None or plan["plan_id"] != permit.plan_id
                    or plan["directory_id"] != permit.directory_id
                    or plan["plan_version"] != permit.plan_version or plan["state"] != "running"
                    or item is None or item["state"] != "pending"
                    or item["preflight_state"] != "ready"
                ):
                    raise PermissionDenied("文件计划、项目状态或执行权限已经变化")
                error, root_path, recursive = self._file_access_state(
                    connection, "file.rename", permit.directory_id, "filesystem.rename",
                )
                if error is None and str(task["target_path"]) != root_path:
                    error = "任务目标目录与当前授权目录不一致"
                if error is None and not recursive and (
                    not is_direct_file_in_directory(root_path, item["source_path"])
                    or not is_direct_file_in_directory(
                        root_path, item["destination_path"], allow_missing_leaf=True,
                    )
                ):
                    error = "当前目录授权不包含子目录；该文件项已停止"
                if error is None:
                    try:
                        validate_file_in_directory(root_path, item["source_path"])
                        validate_file_in_directory(
                            root_path, item["destination_path"], allow_missing_leaf=True,
                        )
                    except (OSError, ValueError) as exc:
                        error = f"文件路径执行前复核失败：{exc}"
                if error:
                    self._record_execution_denial(
                        connection, permit.task_id, "file.rename", permit.directory_id,
                        timestamp, error, action="file_item_recheck",
                    )
                    connection.commit()
                    raise PermissionDenied(error)
                cursor = connection.execute(
                    """UPDATE file_operation_items SET state = 'running'
                       WHERE task_id = ? AND item_index = ? AND state = 'pending'""",
                    (permit.task_id, item_index),
                )
                if cursor.rowcount != 1:
                    raise PermissionDenied("该文件项已被领取或状态已变化")
                self._insert_task_event(
                    connection, permit.task_id, "running", "running",
                    "file_item_authorization_commit_point", timestamp,
                    {"item_index": item_index, "plan_id": permit.plan_id,
                     "plan_version": permit.plan_version},
                )
                self._insert_permission_audit(
                    connection, permit.task_id, "file.rename", "filesystem.rename", None,
                    "file_item_authorization_commit_point", "approved",
                    "已在跨服务互斥区间内复核权限；本项写入完成并保存结果前，撤权不能提交",
                    timestamp, {"directory_id": permit.directory_id, "item_index": item_index},
                )
                connection.commit()
                # The OS mutex remains held from the checks above through the
                # native operation and durable result record below.
                try:
                    state, details = operation(dict(item))
                except Exception as exc:
                    state, details = "unknown", {
                        "reason": f"文件操作回调异常，需重新核对文件状态：{exc}"[:1000],
                    }
                if state not in {"succeeded", "failed", "unknown"}:
                    state, details = "unknown", {
                        "reason": f"文件操作返回未知状态 {state!r}；需人工核对",
                    }
                result = dict(details)
                result_timestamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
                connection.execute("BEGIN IMMEDIATE")
                current_task = connection.execute(
                    "SELECT status FROM tasks WHERE task_id = ?", (permit.task_id,),
                ).fetchone()
                previous_item = connection.execute(
                    "SELECT state FROM file_operation_items WHERE task_id = ? AND item_index = ?",
                    (permit.task_id, item_index),
                ).fetchone()
                if current_task is None or previous_item is None:
                    raise PermissionDenied("文件操作完成后无法找到对应任务记录")
                connection.execute(
                    "UPDATE file_operation_items SET state = ?, result_json = ? "
                    "WHERE task_id = ? AND item_index = ?",
                    (state, json.dumps(result, ensure_ascii=False, sort_keys=True),
                     permit.task_id, item_index),
                )
                self._insert_task_event(
                    connection, permit.task_id, str(current_task["status"]),
                    str(current_task["status"]), "file_item_result_recorded", result_timestamp,
                    {"item_index": item_index, "previous_item_state": str(previous_item["state"]),
                     "item_state": state, "result": result},
                )
                self._insert_permission_audit(
                    connection, permit.task_id, "file.rename", "filesystem.rename", None,
                    "file_item_result", state, "逐项文件操作结果已保存",
                    result_timestamp, {"directory_id": permit.directory_id,
                                       "item_index": item_index},
                )
                connection.commit()
                return state, result
            except PermissionDenied:
                if connection.in_transaction:
                    connection.rollback()
                raise
            except sqlite3.Error:
                if connection.in_transaction:
                    connection.rollback()
                raise
            finally:
                connection.close()

    def _file_access_state(
        self,
        connection: sqlite3.Connection,
        skill_id: str,
        directory_id: int,
        permission: str,
    ) -> tuple[str | None, str | None, bool]:
        expected = {
            ("file.search", "filesystem.search"),
            ("file.rename", "filesystem.rename"),
            ("filesystem.open_directory", "filesystem.open_directory"),
        }
        if (skill_id, permission) not in expected:
            return "文件技能与目录权限不匹配", None, False
        skill = connection.execute(
            "SELECT enabled, permissions_json, requires_network FROM skills WHERE skill_id = ?",
            (skill_id,),
        ).fetchone()
        if skill is None or not bool(skill["enabled"]):
            return "文件技能已停用或配置不存在", None, False
        if bool(skill["requires_network"]):
            return "文件技能不得依赖联网", None, False
        try:
            skill_permissions = json.loads(str(skill["permissions_json"]))
        except (TypeError, ValueError, json.JSONDecodeError):
            return "文件技能权限记录损坏", None, False
        if (
            not isinstance(skill_permissions, list)
            or any(not isinstance(item, str) for item in skill_permissions)
            or permission not in skill_permissions
            or any(item == "network" or item.startswith("network.") for item in skill_permissions)
        ):
            return "文件技能当前权限声明不符合离线执行要求", None, False
        directory = connection.execute(
            "SELECT canonical_path, directory_identity_json, enabled FROM file_directories WHERE id = ?",
            (directory_id,),
        ).fetchone()
        grant = connection.execute(
            """SELECT enabled, recursive FROM file_directory_grants
               WHERE directory_id = ? AND skill_id = ? AND permission = ?""",
            (directory_id, skill_id, permission),
        ).fetchone()
        if directory is None or not bool(directory["enabled"]):
            return "授权目录已撤销或配置不存在", None, False
        if grant is None or not bool(grant["enabled"]):
            return "该文件技能的目录授权已撤销", None, False
        try:
            path, identity = validate_authorized_directory(
                str(directory["canonical_path"]), for_write=(permission == "filesystem.rename"),
            )
            stored = DirectoryIdentity.from_mapping(json.loads(str(directory["directory_identity_json"])))
        except (OSError, ValueError, TypeError, KeyError) as exc:
            return f"授权目录执行前验证失败：{exc}", None, False
        if identity != stored:
            return "授权目录身份已变化，需要重新登记", None, False
        return None, str(path), bool(grant["recursive"])

    def _record_file_claim_failure(
        self,
        connection: sqlite3.Connection,
        task_id: str,
        skill_id: str,
        directory_id: int,
        occurred_at: str,
        reason: str,
    ) -> None:
        task = connection.execute(
            "SELECT status, execution_attempted_at_utc FROM tasks WHERE task_id = ?", (task_id,),
        ).fetchone()
        if task is None:
            return
        previous = str(task["status"])
        connection.execute(
            """UPDATE tasks SET execution_attempted_at_utc = COALESCE(execution_attempted_at_utc, ?),
                   status = 'failed', authorization_decision = 'denied', ended_at_utc = ?,
                   failure_reason = ? WHERE task_id = ?""",
            (occurred_at, occurred_at, reason[:2000], task_id),
        )
        connection.execute(
            """UPDATE file_operation_plans SET state = 'failed', ended_at_utc = ?, summary_json = ?
               WHERE task_id = ? AND state IN ('awaiting_authorization', 'pending')""",
            (occurred_at, json.dumps({"failure": reason}, ensure_ascii=False), task_id),
        )
        connection.execute(
            """UPDATE file_operation_items SET state = 'not_attempted', result_json = ?
               WHERE task_id = ? AND state = 'pending'""",
            (json.dumps({"reason": reason}, ensure_ascii=False), task_id),
        )
        self._insert_task_event(
            connection, task_id, previous, "failed", "file_execution_gate_rejected",
            occurred_at, {"directory_id": directory_id, "reason": reason[:1000]},
        )
        self._insert_permission_audit(
            connection, task_id, skill_id,
            "filesystem.search" if skill_id == "file.search" else "filesystem.rename",
            None, "execution_gate", "denied", reason, occurred_at,
            {"directory_id": directory_id},
        )

    def _worker_connection(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.store.database_path, timeout=3.0)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 3000")
        return connection

    def issue_application_launch(
        self,
        task_id: str,
        skill_id: str,
        target_id: int,
        *,
        user_confirmed: bool,
        workspace_id: str | None = None,
        workspace_version: int | None = None,
    ) -> AuthorizedApplicationLaunch:
        if not user_confirmed:
            raise PermissionDenied("每次应用启动都需要本次用户确认")
        checked = self.check_application_launch(skill_id, target_id)
        if (workspace_id is None) != (workspace_version is None):
            raise PermissionDenied("工作空间上下文不完整")
        if workspace_id is not None:
            workspace = self.store.workspace(workspace_id)
            if (workspace is None or not bool(workspace["enabled"])
                    or int(workspace["version"]) != workspace_version):
                raise PermissionDenied("工作空间已停用或预览后发生变化")
        return AuthorizedApplicationLaunch(
            task_id, skill_id, "application.launch", checked, True, _AUTHORIZATION_ISSUER,
            workspace_id, workspace_version,
        )

    def claim_application_launch(self, authorization: AuthorizedApplicationLaunch) -> None:
        """Atomically consume one authorization and recheck persisted execution state."""
        if not is_valid_application_launch_authorization(authorization):
            raise PermissionDenied("执行请求缺少有效的一次性授权")

        occurred_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        connection = sqlite3.connect(self.store.database_path, timeout=3.0)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 3000")
        try:
            connection.execute("BEGIN IMMEDIATE")
            task = connection.execute(
                """SELECT task_id, skill_id, target_id, target_path, status,
                          authorization_decision, execution_attempted_at_utc
                     FROM tasks WHERE task_id = ?""",
                (authorization.task_id,),
            ).fetchone()
            if task is None:
                connection.rollback()
                raise PermissionDenied("任务记录不存在，已拒绝启动")

            task_id = str(task["task_id"])
            target_id = int(task["target_id"]) if task["target_id"] is not None else None
            if task["execution_attempted_at_utc"] is not None:
                self._record_execution_denial(
                    connection, task_id, authorization.skill_id, target_id, occurred_at,
                    "该任务的一次性启动授权已经使用；重复请求已拒绝",
                    action="duplicate_submission",
                )
                connection.commit()
                raise PermissionDenied("该任务的一次性启动授权已经使用，拒绝重复提交")
            if task["status"] != "pending" or task["authorization_decision"] != "approved":
                self._record_execution_denial(
                    connection, task_id, authorization.skill_id, target_id, occurred_at,
                    "任务不再处于已批准的待执行状态",
                    action="execution_state_check",
                )
                connection.commit()
                raise PermissionDenied("任务状态已变化，不能执行启动")

            admission = CoordinationService.claim_job_tx(
                connection, "task", task_id, owner_id=uuid.uuid4().hex,
            )
            if not admission.admitted:
                connection.commit()
                raise SchedulingWait(admission.explanation, admission.reason_code)

            claimed = connection.execute(
                """UPDATE tasks SET execution_attempted_at_utc = ?, status = 'running',
                       started_at_utc = ?
                     WHERE task_id = ? AND status = 'pending'
                       AND execution_attempted_at_utc IS NULL""",
                (occurred_at, occurred_at, task_id),
            )
            if claimed.rowcount != 1:
                self._record_execution_denial(
                    connection, task_id, authorization.skill_id, target_id, occurred_at,
                    "一次性启动授权已被另一个请求占用",
                    action="duplicate_submission",
                )
                connection.commit()
                raise PermissionDenied("一次性启动授权已被占用，拒绝重复提交")

            self._insert_task_event(
                connection, task_id, "pending", "running", "execution_attempt_claimed",
                occurred_at, {"target_id": target_id},
            )
            denial_reason = self._execution_denial_reason(connection, task, authorization)
            if denial_reason is not None:
                self._fail_claimed_execution(
                    connection, task_id, authorization.skill_id, target_id,
                    occurred_at, denial_reason,
                )
                connection.commit()
                raise PermissionDenied(denial_reason)

            self._insert_permission_audit(
                connection, task_id, authorization.skill_id, "application.launch",
                target_id, "execution_gate", "approved",
                "启动前已复核任务、技能、目标授权和可执行文件；一次性授权已消费",
                occurred_at,
                {"canonical_path": authorization.application.canonical_path},
            )
            connection.commit()
        except PermissionDenied:
            if connection.in_transaction:
                connection.rollback()
            raise
        except sqlite3.Error:
            if connection.in_transaction:
                connection.rollback()
            raise
        finally:
            connection.close()

    @staticmethod
    def _execution_denial_reason(
        connection: sqlite3.Connection,
        task: sqlite3.Row,
        authorization: AuthorizedApplicationLaunch,
    ) -> str | None:
        application = authorization.application
        target_id = int(task["target_id"]) if task["target_id"] is not None else None
        if (
            str(task["skill_id"]) != authorization.skill_id
            or target_id != application.target_id
            or task["authorization_decision"] != "approved"
            or task["target_path"] != application.executable_path
        ):
            return "任务目标或批准状态与一次性授权不一致"

        if authorization.workspace_id is not None:
            coordinator = connection.execute(
                "SELECT enabled, requires_network, permissions_json FROM skills WHERE skill_id = 'workspace.launch'"
            ).fetchone()
            try:
                coordinator_permissions = json.loads(str(coordinator["permissions_json"])) if coordinator else None
            except (TypeError, ValueError, json.JSONDecodeError):
                coordinator_permissions = None
            workspace = connection.execute(
                "SELECT enabled, version FROM workspaces WHERE workspace_id = ?",
                (authorization.workspace_id,),
            ).fetchone()
            if (coordinator is None or not bool(coordinator["enabled"])
                    or bool(coordinator["requires_network"])
                    or not isinstance(coordinator_permissions, list)
                    or any(not isinstance(item, str) or item == "network"
                           or item.startswith("network.") for item in coordinator_permissions)
                    or "workspace.launch" not in coordinator_permissions
                    or workspace is None or not bool(workspace["enabled"])
                    or int(workspace["version"]) != authorization.workspace_version):
                return "工作空间在该应用启动前已停用或发生变化"

        skill = connection.execute(
            "SELECT enabled, permissions_json, requires_network FROM skills WHERE skill_id = ?",
            (authorization.skill_id,),
        ).fetchone()
        if skill is None or not bool(skill["enabled"]):
            return "技能已停用或技能记录缺失；任务已停止"
        if bool(skill["requires_network"]):
            return "当前版本拒绝执行声明联网的技能"
        try:
            permissions = json.loads(str(skill["permissions_json"]))
        except (TypeError, ValueError, json.JSONDecodeError):
            return "技能权限记录损坏；任务已停止"
        if (
            not isinstance(permissions, list)
            or any(not isinstance(item, str) for item in permissions)
            or "application.launch" not in permissions
            or any(item == "network" or item.startswith("network.") for item in permissions)
        ):
            return "技能当前权限与离线应用启动要求不符"

        target = connection.execute(
            """SELECT enabled, executable_path, canonical_path, file_identity_json
                 FROM application_targets WHERE id = ?""",
            (application.target_id,),
        ).fetchone()
        grant = connection.execute(
            """SELECT enabled FROM permission_grants
                 WHERE skill_id = ? AND permission = 'application.launch' AND target_id = ?""",
            (authorization.skill_id, application.target_id),
        ).fetchone()
        if target is None or not bool(target["enabled"]) or grant is None or not bool(grant["enabled"]):
            return "应用启动授权已撤销或目标已停用；任务已停止"
        if (
            str(target["executable_path"]) != application.executable_path
            or str(target["canonical_path"]) != application.canonical_path
        ):
            return "登记的应用路径已变化；任务已停止"
        try:
            stored_identity = json.loads(str(target["file_identity_json"]))
        except (TypeError, ValueError, json.JSONDecodeError):
            return "登记的应用文件指纹损坏；任务已停止"
        if not isinstance(stored_identity, dict) or stored_identity != dict(application.file_identity):
            return "登记的应用文件指纹与确认时不同；任务已停止"
        try:
            ApplicationRegistry.validate_launch_snapshot(
                application.executable_path,
                application.canonical_path,
                application.file_identity,
            )
        except (OSError, ValueError) as exc:
            return f"启动前目标文件复核失败：{exc}"
        return None

    @classmethod
    def _fail_claimed_execution(
        cls,
        connection: sqlite3.Connection,
        task_id: str,
        skill_id: str,
        target_id: int | None,
        occurred_at: str,
        reason: str,
    ) -> None:
        connection.execute(
            """UPDATE tasks SET status = 'failed', authorization_decision = 'denied',
                   ended_at_utc = ?, failure_reason = ?
                 WHERE task_id = ? AND status = 'running'""",
            (occurred_at, reason[:2000], task_id),
        )
        cls._insert_task_event(
            connection, task_id, "running", "failed", "execution_gate_rejected",
            occurred_at, {"reason": reason[:1000]},
        )
        cls._insert_permission_audit(
            connection, task_id, skill_id, "application.launch", target_id,
            "execution_gate", "denied", reason, occurred_at, {},
        )

    @staticmethod
    def _record_execution_denial(
        connection: sqlite3.Connection,
        task_id: str,
        skill_id: str,
        target_id: int | None,
        occurred_at: str,
        reason: str,
        *,
        action: str,
    ) -> None:
        permission = {
            "file.search": "filesystem.search",
            "file.rename": "filesystem.rename",
        }.get(skill_id, "application.launch")
        audit_target_id = target_id if skill_id == "app.launch" else None
        details = {} if skill_id == "app.launch" else {"directory_id": target_id}
        PermissionService._insert_permission_audit(
            connection, task_id, skill_id, permission, audit_target_id,
            action, "denied", reason, occurred_at, details,
        )

    @staticmethod
    def _insert_task_event(
        connection: sqlite3.Connection,
        task_id: str,
        previous_status: str,
        status: str,
        event_name: str,
        occurred_at: str,
        details: dict[str, object],
    ) -> None:
        connection.execute(
            """INSERT INTO task_events (
                   task_id, previous_status, status, event_name, occurred_at_utc, details_json
               ) VALUES (?, ?, ?, ?, ?, ?)""",
            (
                task_id, previous_status, status, event_name, occurred_at,
                json.dumps(details, ensure_ascii=False, sort_keys=True),
            ),
        )

    @staticmethod
    def _insert_permission_audit(
        connection: sqlite3.Connection,
        task_id: str,
        skill_id: str,
        permission: str,
        target_id: int | None,
        action: str,
        decision: str,
        reason: str,
        occurred_at: str,
        details: dict[str, object],
    ) -> None:
        connection.execute(
            """INSERT INTO permission_audit (
                   task_id, skill_id, permission, target_id, action,
                   decision, reason, occurred_at_utc, details_json
               ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                task_id, skill_id, permission, target_id, action, decision,
                reason[:1000], occurred_at,
                json.dumps(details, ensure_ascii=False, sort_keys=True),
            ),
        )
