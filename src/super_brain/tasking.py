"""Task lifecycle for deterministic commands and explicitly authorized launches."""

from __future__ import annotations

import uuid
import threading
import os
from contextlib import nullcontext
from threading import Event
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, ContextManager

from .applications import ApplicationRegistry, ApplicationSnapshot
from .coordination import SchedulingWait
from .launcher import ApplicationLauncher, LaunchOutcome
from .file_operations import (
    FileIdentity,
    FileOperationService,
    FileSearchOptions,
    FileSearchReport,
    RenamePreview,
    RenameRule,
    suggest_extension_organization,
    validate_authorized_directory,
    validate_file_in_directory,
    search_directory,
    file_identity,
    is_direct_file_in_directory,
)
from .permissions import (
    AuthorizedApplicationLaunch,
    AuthorizedFileRename,
    AuthorizedFileSearch,
    PermissionDenied,
    PermissionService,
    is_valid_file_rename_authorization,
    is_valid_application_launch_authorization,
)
from .resource_policy import (
    DeviceHealthSnapshot,
    DeviceStatusProvider,
    ResourceDecision,
    evaluate_resource_policy,
)
from .skills import CommandRouter, RegisteredSkill, SkillRegistry
from .storage import LocalStore


def _open_local_text_file_with_association(path: Path) -> None:
    """Ask Windows to open one already-validated local text file by association."""
    if path.suffix.casefold() not in {".txt", ".md", ".csv"}:
        raise PermissionDenied("只允许打开已索引的 TXT、MD 或 CSV 原件")
    if os.name != "nt" or not hasattr(os, "startfile"):
        raise OSError("Windows 文件关联打开接口仅能在 Windows 上调用")
    os.startfile(str(path))


def _is_direct_file_in_root(root: Path, file_path: str | Path) -> bool:
    candidate = Path(file_path)
    return candidate.is_absolute() and is_direct_file_in_directory(root, candidate)


@dataclass(frozen=True)
class TaskPreview:
    task_id: str
    skill: RegisteredSkill
    application: ApplicationSnapshot
    device_status: DeviceHealthSnapshot
    resource_decision: ResourceDecision


@dataclass(frozen=True)
class ApplicationLaunchRequest:
    authorization: AuthorizedApplicationLaunch


@dataclass(frozen=True)
class FileSearchRequest:
    authorization: AuthorizedFileSearch
    options: FileSearchOptions
    recursive: bool


@dataclass(frozen=True)
class FileRenameRequest:
    authorization: AuthorizedFileRename


@dataclass(frozen=True)
class ApprovalResult:
    request: ApplicationLaunchRequest | None
    requires_warning_acknowledgement: bool = False
    device_status: DeviceHealthSnapshot | None = None


class TaskService:
    """All storage access stays on the caller thread; only the launcher runs in a worker."""

    def __init__(self, store: LocalStore, sample_interval_seconds: int) -> None:
        self.store = store
        self.sample_interval_seconds = sample_interval_seconds
        self.skills = SkillRegistry(store)
        self.router = CommandRouter(self.skills)
        self.applications = ApplicationRegistry(store)
        self.permissions = PermissionService(store, self.skills, self.applications)
        self.file_operations = FileOperationService(store)
        self.device_status = DeviceStatusProvider(store, sample_interval_seconds)
        self._execution_lock = threading.RLock()
        self._file_cancel_events: dict[str, Event] = {}

    def set_skill_enabled(self, skill_id: str, enabled: bool) -> None:
        with self._execution_lock:
            self.skills.set_enabled(skill_id, enabled)
            self.store.notify_scenario_target_state_changed()

    def set_application_enabled(self, target_id: int, enabled: bool) -> None:
        with self._execution_lock:
            self.store.set_application_enabled(target_id, enabled)
            self.store.notify_scenario_target_state_changed()

    def register_application(self, executable_path: str) -> int:
        with self._execution_lock:
            target_id = self.applications.register(executable_path)
            self.store.notify_scenario_target_state_changed()
            return target_id

    def register_file_directory(
        self,
        directory_path: str,
        *,
        allow_search: bool,
        allow_rename: bool,
        allow_open_directory: bool = False,
        recursive: bool = True,
    ) -> int:
        if not allow_search and not allow_rename and not allow_open_directory:
            raise ValueError("至少需要选择一项明确目录权限")
        with self._execution_lock:
            path, identity = validate_authorized_directory(
                directory_path, for_write=allow_rename,
            )
            grants = []
            if allow_search:
                grants.append("filesystem.search")
            if allow_rename:
                grants.append("filesystem.rename")
            if allow_open_directory:
                grants.append("filesystem.open_directory")
            directory_id = self.store.register_file_directory(
                str(path), str(path), identity.as_dict(), grants, recursive=recursive,
            )
            self.store.notify_scenario_target_state_changed()
            return directory_id

    def set_file_directory_enabled(self, directory_id: int, enabled: bool) -> None:
        with self._execution_lock:
            self.store.set_file_directory_enabled(directory_id, enabled)
            self.store.notify_scenario_target_state_changed()

    def set_file_directory_grant(
        self, directory_id: int, skill_id: str, permission: str, enabled: bool,
    ) -> None:
        with self._execution_lock:
            self.store.set_file_directory_grant(directory_id, skill_id, permission, enabled)
            self.store.notify_scenario_target_state_changed()

    def prepare_file_search(
        self, directory_id: int, options: FileSearchOptions,
    ) -> FileSearchRequest:
        with self._execution_lock:
            skill = self.router.resolve("file.search")
            root, recursive = self.permissions.check_file_directory(
                "file.search", directory_id, "filesystem.search",
            )
            task_id = str(uuid.uuid4())
            self.store.create_task(task_id, "file.search", origin="user", target_path=str(root))
            self.store.transition_task(
                task_id, "awaiting_authorization", event_name="file_search_requested",
                details={"directory_id": directory_id, "recursive": recursive},
            )
            self.store.record_permission_decision(
                task_id=task_id, skill_id=skill.manifest.skill_id,
                permission="filesystem.search", target_id=None,
                action="user_search_request", decision="approved",
                reason="用户从本地文件搜索界面主动发起只读目录搜索",
                details={"directory_id": directory_id},
            )
            self.store.transition_task(
                task_id, "pending", event_name="file_search_queued",
                authorization_decision="approved",
                details={"directory_id": directory_id},
            )
            authorization = self.permissions.issue_file_search(task_id, directory_id)
            return FileSearchRequest(authorization, options, recursive)

    def execute_file_search_request(
        self, request: FileSearchRequest, cancel_event: Event | None = None,
    ) -> FileSearchReport:
        authorization = request.authorization
        permit = self.permissions.claim_file_search(authorization)
        return search_directory(
            permit.directory_id, permit.canonical_path, request.options,
            cancel_event=cancel_event,
            # The execution permit carries the current grant state. The value
            # captured when the request was queued may have become stale.
            max_depth=16 if permit.recursive else 0,
        )

    def finish_file_search(self, task_id: str, report: FileSearchReport) -> None:
        result = {
            "directory_id": report.directory_id,
            "total_matches": report.total_matches,
            "scanned_entries": report.scanned_entries,
            "skipped_links": report.skipped_links,
            "error_count": len(report.errors),
            "cancelled": report.cancelled,
            "truncated": report.truncated,
            "page": report.page,
            "page_size": report.page_size,
        }
        self.store.transition_task(
            task_id, "cancelled" if report.cancelled else "completed",
            event_name="file_search_cancelled" if report.cancelled else "file_search_completed",
            result=result, details=result,
        )

    def fail_file_search(self, task_id: str, reason: str) -> None:
        task = self.store.get_task(task_id)
        if task is None or task["status"] not in {"pending", "running"}:
            return
        self.store.transition_task(
            task_id, "failed", event_name="file_search_failed",
            authorization_decision="denied" if task["status"] == "pending" else None,
            failure_reason=reason[:1000], result={"error": reason[:1000]},
            details={"error": reason[:1000]},
        )

    def fail_file_plan_before_claim(self, task_id: str, reason: str) -> None:
        task = self.store.get_task(task_id)
        if task is None or task["status"] not in {"awaiting_authorization", "pending"}:
            return
        for item in self.store.file_operation_items(task_id):
            if item["state"] == "pending":
                self.store.record_file_item_result(
                    task_id, int(item["item_index"]), "not_attempted",
                    {"reason": reason[:1000]}, event_name="file_plan_not_attempted",
                )
        self.store.update_file_plan(
            task_id, "failed", summary={"failure": reason[:1000]}, ended=True,
        )
        self.store.transition_task(
            task_id, "failed", event_name="file_plan_failed_before_claim",
            authorization_decision="denied", failure_reason=reason[:1000],
            result={"error": reason[:1000]}, details={"error": reason[:1000]},
        )

    def open_file_containing_directory(
        self, directory_id: int, file_path: str,
        *, expected_identity: FileIdentity | None = None,
        second_layer_guard: Callable[[Path, Path], ContextManager[object]] | None = None,
    ) -> None:
        """Open a selected result's parent only after an operation-point check."""
        connection = self.store.connection
        with self.store.file_authorization_lock.acquire(timeout_seconds=3.0):
            connection.execute("BEGIN IMMEDIATE")
            try:
                root, recursive = self.permissions.check_file_directory_in_transaction(
                    connection, "file.search", directory_id, "filesystem.search",
                )
                candidate = validate_file_in_directory(root, file_path)
                if not recursive and not is_direct_file_in_directory(root, candidate):
                    raise PermissionDenied("当前目录授权不包含子目录，不能打开子目录中的文件位置")
                current_identity = file_identity(candidate)
                if expected_identity is not None and current_identity != expected_identity:
                    raise PermissionDenied("源文件身份已变化；请重新搜索后再打开")
                if not candidate.is_file():
                    raise ValueError("所选结果不再是有效文件")
                second_guard = (
                    second_layer_guard(root, candidate)
                    if second_layer_guard is not None else nullcontext()
                )
                with second_guard:
                    if os.name != "nt" or not hasattr(os, "startfile"):
                        raise OSError("打开文件目录的 Windows Shell 接口仅能在 Windows 上调用")
                    os.startfile(str(candidate.parent))
                connection.commit()
            except BaseException:
                if connection.in_transaction:
                    connection.rollback()
                raise

    def open_authorized_indexed_text_file(
        self,
        directory_id: int,
        file_path: str,
        *,
        expected_identity: FileIdentity,
        second_layer_guard: Callable[[Path, Path, bool, sqlite3.Connection], ContextManager[object]],
    ) -> None:
        """Open one selected indexed text source after both grants are rechecked.

        This is an explicit per-result handoff, not a general file launcher. It
        accepts only the indexed text formats and requires the private index
        consent guard supplied by the caller.
        """
        if not callable(second_layer_guard):
            raise PermissionDenied("打开索引原件需要独立正文授权复核")
        connection = self.store.connection
        with self.store.file_authorization_lock.acquire(timeout_seconds=3.0):
            connection.execute("BEGIN IMMEDIATE")
            try:
                root, recursive = self.permissions.check_file_directory_in_transaction(
                    connection, "file.search", directory_id, "filesystem.search",
                )
                candidate = validate_file_in_directory(root, file_path)
                if candidate.suffix.casefold() not in {".txt", ".md", ".csv"}:
                    raise PermissionDenied("只允许打开已索引的 TXT、MD 或 CSV 原件")
                if file_identity(candidate) != expected_identity or not candidate.is_file():
                    raise PermissionDenied("源文件身份已变化；请重新建立索引后再打开")
                with second_layer_guard(root, candidate, recursive, connection):
                    # The guard rechecks the exact cached identity and holds
                    # the private consent transaction through this one handoff.
                    if not recursive and not is_direct_file_in_directory(root, candidate):
                        raise PermissionDenied("当前目录授权不包含此子目录，不能打开索引原件")
                    if file_identity(candidate) != expected_identity:
                        raise PermissionDenied("源文件身份在打开前发生变化；没有打开原件")
                    _open_local_text_file_with_association(candidate)
                connection.commit()
            except BaseException:
                if connection.in_transaction:
                    connection.rollback()
                raise

    def suggest_file_organization(
        self, directory_id: int, source_paths: list[str],
    ):
        root, recursive = self.permissions.check_file_directory(
            "file.search", directory_id, "filesystem.search",
        )
        scoped_paths = []
        for path in source_paths:
            if not recursive and Path(path).is_absolute() and not _is_direct_file_in_root(root, path):
                raise PermissionDenied("该目录授权不包含子目录")
            scoped_paths.append(path)
        self.store.record_permission_decision(
            task_id=None, skill_id="file.search", permission="filesystem.search",
            target_id=None, action="organization_preview", decision="approved",
            reason="用户请求按扩展名生成只读整理建议；未创建目录或移动文件",
            details={"directory_id": directory_id, "item_count": len(source_paths)},
        )
        return suggest_extension_organization(root, scoped_paths)

    def prepare_file_rename(
        self,
        directory_id: int,
        source_paths: list[str],
        rule: RenameRule,
    ) -> RenamePreview:
        with self._execution_lock:
            self.router.resolve("file.rename")
            root, recursive = self.permissions.check_file_directory(
                "file.rename", directory_id, "filesystem.rename",
            )
            scoped_paths = []
            for path in source_paths:
                if not recursive and Path(path).is_absolute() and not _is_direct_file_in_root(root, path):
                    raise PermissionDenied("该目录授权不包含子目录")
                scoped_paths.append(path)
            return self.file_operations.prepare_rename(
                directory_id, str(root), scoped_paths, rule,
            )

    def approve_file_rename(
        self, task_id: str, *, user_confirmed: bool,
    ) -> FileRenameRequest | None:
        with self._execution_lock:
            task = self.store.get_task(task_id)
            plan = self.store.file_operation_plan(task_id)
            if (
                task is None or task["skill_id"] != "file.rename"
                or task["status"] != "awaiting_authorization"
                or plan is None or plan["state"] != "awaiting_authorization"
            ):
                raise ValueError("重命名计划已结束或不再等待确认")
            directory_id = int(plan["directory_id"])
            if not user_confirmed:
                self.store.record_permission_decision(
                    task_id=task_id, skill_id="file.rename",
                    permission="filesystem.rename", target_id=None,
                    action="user_confirmation", decision="denied",
                    reason="用户取消本次文件重命名计划",
                    details={"directory_id": directory_id, "plan_id": plan["plan_id"]},
                )
                self.store.update_file_plan(task_id, "cancelled", ended=True,
                                            summary={"cancelled_by_user": True})
                for item in self.store.file_operation_items(task_id):
                    if item["state"] == "pending":
                        self.store.record_file_item_result(
                            task_id, int(item["item_index"]), "not_attempted",
                            {"reason": "用户取消计划"}, event_name="file_item_cancelled",
                        )
                self.store.transition_task(
                    task_id, "cancelled", event_name="file_plan_declined",
                    authorization_decision="denied", details={"plan_id": plan["plan_id"]},
                )
                return None
            try:
                authorization = self.permissions.issue_file_rename(
                    task_id, str(plan["plan_id"]), user_confirmed=True,
                )
            except (PermissionDenied, ValueError, OSError) as exc:
                reason = str(exc)
                self.store.record_permission_decision(
                    task_id=task_id, skill_id="file.rename", permission="filesystem.rename",
                    target_id=None, action="user_confirmation_recheck", decision="denied",
                    reason=reason,
                    details={"directory_id": directory_id, "plan_id": plan["plan_id"]},
                )
                for item in self.store.file_operation_items(task_id):
                    if item["state"] == "pending":
                        self.store.record_file_item_result(
                            task_id, int(item["item_index"]), "not_attempted",
                            {"reason": reason}, event_name="file_item_authorization_failed",
                        )
                self.store.update_file_plan(task_id, "failed", ended=True,
                                            summary={"failure": reason})
                self.store.transition_task(
                    task_id, "failed", event_name="file_plan_authorization_failed",
                    authorization_decision="denied", failure_reason=reason,
                    details={"reason": reason},
                )
                raise ValueError(f"文件授权或目录在预览后已变化，计划已拒绝：{reason}") from exc
            self.store.record_permission_decision(
                task_id=task_id, skill_id="file.rename", permission="filesystem.rename",
                target_id=None, action="user_confirmation", decision="approved",
                reason="用户确认了显示的逐项重命名计划；执行线程仍会再次验证权限和文件状态",
                details={"directory_id": directory_id, "plan_id": plan["plan_id"],
                         "plan_version": int(plan["plan_version"]),
                         "item_count": len(self.store.file_operation_items(task_id))},
            )
            self.store.transition_task(
                task_id, "pending", event_name="file_plan_approved_waiting",
                authorization_decision="approved",
                details={"plan_id": plan["plan_id"], "plan_version": int(plan["plan_version"])},
            )
            self.store.update_file_plan(task_id, "pending", confirmed=True)
            self._file_cancel_events[task_id] = Event()
            return FileRenameRequest(authorization)

    def execute_file_rename_request(self, request: FileRenameRequest) -> dict[str, object]:
        authorization = request.authorization
        if not is_valid_file_rename_authorization(authorization):
            raise PermissionDenied("重命名请求缺少统一权限服务签发的用户确认")
        permit = self.permissions.claim_file_rename(authorization)
        with self._execution_lock:
            cancel_event = self._file_cancel_events.setdefault(authorization.task_id, Event())
        return self.file_operations.execute_rename(
            permit, self.permissions, cancel_event=cancel_event,
        )

    def cancel_file_plan(self, task_id: str) -> None:
        with self._execution_lock:
            task = self.store.get_task(task_id)
            plan = self.store.file_operation_plan(task_id)
            if task is None or plan is None:
                raise ValueError("文件操作计划不存在")
            status = str(task["status"])
            if status == "running":
                event = self._file_cancel_events.get(task_id)
                if event is None:
                    raise ValueError("当前批次已开始且无法安全中断")
                event.set()
                return
            if status not in {"awaiting_authorization", "pending"}:
                raise ValueError("文件计划已经结束")
            self.store.record_permission_decision(
                task_id=task_id, skill_id="file.rename", permission="filesystem.rename",
                target_id=None, action="user_cancel", decision="denied",
                reason="用户取消尚未开始的文件计划",
                details={"directory_id": int(plan["directory_id"]), "plan_id": plan["plan_id"]},
            )
            for item in self.store.file_operation_items(task_id):
                if item["state"] == "pending":
                    self.store.record_file_item_result(
                        task_id, int(item["item_index"]), "not_attempted",
                        {"reason": "用户取消计划"}, event_name="file_item_cancelled",
                    )
            self.store.update_file_plan(task_id, "cancelled", ended=True,
                                        summary={"cancelled_by_user": True})
            self.store.transition_task(
                task_id, "cancelled", event_name="file_plan_cancelled_before_execution",
                authorization_decision="denied", details={"plan_id": plan["plan_id"]},
            )

    def inspect_file_recovery(self, task_id: str) -> list[dict[str, object]]:
        return self.file_operations.inspect_recovery(task_id, self.permissions)

    def prepare_file_recovery(self, task_id: str) -> RenamePreview:
        with self._execution_lock:
            self.router.resolve("file.rename")
            return self.file_operations.prepare_recovery(task_id, self.permissions)

    def prepare_launch(
        self, command: str, target_id: int, *, task_id: str | None = None,
    ) -> TaskPreview:
        with self._execution_lock:
            return self._prepare_launch_locked(command, target_id, task_id=task_id)

    def _prepare_launch_locked(
        self, command: str, target_id: int, *, task_id: str | None = None,
    ) -> TaskPreview:
        skill = self.router.match(command)
        target_row = self.store.get_application_target(target_id)
        stored_target_id = target_id if target_row is not None else None
        task_id = task_id or str(uuid.uuid4())
        self.store.create_task(
            task_id, skill.manifest.skill_id, origin="user", target_id=stored_target_id,
            target_path=str(target_row["executable_path"]) if target_row is not None else None,
        )
        self.store.transition_task(
            task_id, "awaiting_authorization", event_name="preview_created",
            details={"command_id": skill.manifest.skill_id},
        )

        if not skill.enabled:
            self._deny_task(task_id, stored_target_id, "技能已停用，不能执行")
            raise ValueError(f"任务 {task_id} 已拒绝：技能已停用")
        if target_row is None:
            self._deny_task(task_id, None, "所选应用未登记或已不存在")
            raise ValueError(f"任务 {task_id} 已拒绝：所选应用未登记或已不存在")
        try:
            authorized = self.permissions.check_application_launch(skill.manifest.skill_id, target_id)
        except (PermissionDenied, ValueError, OSError) as exc:
            self._deny_task(task_id, target_id, str(exc))
            raise ValueError(f"任务 {task_id} 未通过执行前检查：{exc}") from exc

        self.store.record_permission_decision(
            task_id=task_id, skill_id=skill.manifest.skill_id,
            permission="application.launch", target_id=target_id,
            action="preflight", decision="awaiting_user_confirmation",
            reason="技能、精确应用授权和文件状态检查通过；仍需本次用户确认",
            details={"canonical_path": authorized.canonical_path},
        )
        device = self.device_status.current()
        resource_decision = evaluate_resource_policy(skill.manifest, origin="user", device_status=device)
        return TaskPreview(task_id, skill, authorized, device, resource_decision)

    def approve_launch(
        self,
        task_id: str,
        *,
        user_confirmed: bool,
        acknowledged_device_state: str,
        workspace_id: str | None = None,
        workspace_version: int | None = None,
    ) -> ApprovalResult:
        with self._execution_lock:
            return self._approve_launch_locked(
                task_id,
                user_confirmed=user_confirmed,
                acknowledged_device_state=acknowledged_device_state,
                workspace_id=workspace_id,
                workspace_version=workspace_version,
            )

    def _approve_launch_locked(
        self,
        task_id: str,
        *,
        user_confirmed: bool,
        acknowledged_device_state: str,
        workspace_id: str | None = None,
        workspace_version: int | None = None,
    ) -> ApprovalResult:
        task = self.store.get_task(task_id)
        if task is None or task["status"] != "awaiting_authorization":
            raise ValueError("任务已结束或不再等待授权")
        skill_id = str(task["skill_id"])
        target_id = int(task["target_id"])

        if not user_confirmed:
            self.store.record_permission_decision(
                task_id=task_id, skill_id=skill_id, permission="application.launch",
                target_id=target_id, action="user_confirmation", decision="denied",
                reason="用户取消本次启动确认",
            )
            self.store.transition_task(
                task_id, "cancelled", event_name="user_cancelled",
                authorization_decision="denied", details={"reason": "user_cancelled"},
            )
            return ApprovalResult(None)

        device = self.device_status.current()
        current_decision = evaluate_resource_policy(
            self.skills.get(skill_id).manifest, origin="user", device_status=device,
        )
        if current_decision.warn_user and acknowledged_device_state != device.state:
            return ApprovalResult(None, True, device)

        try:
            authorized = self.permissions.issue_application_launch(
                task_id, skill_id, target_id, user_confirmed=True,
                workspace_id=workspace_id, workspace_version=workspace_version,
            )
        except (PermissionDenied, ValueError, OSError) as exc:
            self._deny_task(task_id, target_id, str(exc))
            raise ValueError(f"授权或目标在确认后发生变化，任务已拒绝：{exc}") from exc

        self.store.record_permission_decision(
            task_id=task_id, skill_id=skill_id, permission=authorized.permission,
            target_id=target_id, action="user_confirmation", decision="approved",
            reason="用户确认了预览；授权和目标路径已在执行前重新校验",
            details={"canonical_path": authorized.application.canonical_path},
        )
        self.store.transition_task(
            task_id, "pending", event_name="execution_approved_waiting",
            authorization_decision="approved",
            details={"target_path": authorized.application.executable_path,
                     "reason": "授权已确认；等待工作线程执行前复核"},
        )
        return ApprovalResult(ApplicationLaunchRequest(authorized))

    def execute_launch_request(
        self,
        request: ApplicationLaunchRequest,
        launcher: ApplicationLauncher,
    ) -> LaunchOutcome:
        """Worker entry: serialize state changes and consume the request exactly once."""
        authorization = request.authorization
        if not is_valid_application_launch_authorization(authorization):
            raise PermissionDenied("执行请求缺少统一权限服务签发的用户确认")
        with self._execution_lock:
            self.permissions.claim_application_launch(authorization)
            return launcher.launch(authorization)

    def cancel_task(self, task_id: str) -> None:
        with self._execution_lock:
            self._cancel_task_locked(task_id)

    def _cancel_task_locked(self, task_id: str) -> None:
        task = self.store.get_task(task_id)
        if task is None:
            raise ValueError(f"未找到任务 id={task_id}")
        status = str(task["status"])
        if status not in {"pending", "awaiting_authorization", "deferred"}:
            raise ValueError("启动请求已发起或任务已结束，不能取消系统中的应用进程")
        approved_but_not_started = (
            status == "pending" and task["authorization_decision"] == "approved"
        )
        if status == "awaiting_authorization" or approved_but_not_started:
            self.store.record_permission_decision(
                task_id=task_id, skill_id=str(task["skill_id"]),
                permission="application.launch", target_id=task["target_id"],
                action="user_cancel", decision="denied",
                reason="用户取消待授权任务" if status == "awaiting_authorization"
                else "用户在启动尝试前取消已批准任务",
            )
        self.store.transition_task(
            task_id, "cancelled", event_name="task_cancelled",
            details={"previous_status": status},
            authorization_decision="denied"
            if status == "awaiting_authorization" or approved_but_not_started else None,
        )

    def finish_launch(self, task_id: str, outcome: LaunchOutcome) -> None:
        result = {
            "launch_request": "submitted" if outcome.request_accepted else "not_submitted",
            "process_confirmed_running": outcome.process_confirmed_running,
            "process_id": outcome.process_id,
            "detail": outcome.detail,
            "exit_code": outcome.exit_code,
        }
        if outcome.request_accepted and outcome.process_confirmed_running:
            self.store.transition_task(
                task_id, "completed", event_name="launch_request_completed",
                result=result, details=result,
            )
        else:
            reason = outcome.detail
            if outcome.request_accepted:
                reason = f"已向系统发起启动，但未确认目标进程仍在运行：{outcome.detail}"
            self.store.transition_task(
                task_id, "failed", event_name="launch_not_confirmed",
                result=result, failure_reason=reason,
                details={**result, "failure_reason": reason[:1000]},
            )

    def mark_launch_unknown(self, task_id: str, category: str = "launch_outcome_unknown") -> None:
        task = self.store.get_task(task_id)
        if task is None or task["status"] != "running":
            return
        safe_category = category if category.replace("_", "").isalnum() else "launch_outcome_unknown"
        reason = "启动操作进入执行区间后未能确认最终结果；请人工核对，不会自动重试。"
        result = {
            "launch_request": "unknown",
            "process_confirmed_running": None,
            "outcome": "unknown_needs_review",
            "category": safe_category,
        }
        self.store.transition_task(
            task_id, "failed", event_name="launch_outcome_unknown",
            result=result, failure_reason=reason,
            details={**result, "failure_reason": reason},
        )

    def fail_launch(self, task_id: str, reason: str) -> None:
        self.store.transition_task(
            task_id, "failed", event_name="launch_failed",
            failure_reason=reason,
            details={"failure_reason": reason[:1000]},
        )

    def finish_local_operation(
        self, task_id: str, succeeded: bool, category: str, detail: str = "",
    ) -> None:
        """Persist a non-clipboard local action result without arbitrary payloads."""
        safe_category = category if category.replace("_", "").isalnum() else "operation_failed"
        result = {"category": safe_category, "detail": detail[:1000]}
        self.store.transition_task(
            task_id, "completed" if succeeded else "failed",
            event_name="local_operation_completed" if succeeded else "local_operation_failed",
            result=result,
            failure_reason=None if succeeded else safe_category,
            details={"category": safe_category},
        )

    def create_background_task(
        self,
        skill_id: str,
        *,
        target_id: int | None = None,
        target_path: str | None = None,
    ) -> tuple[str, ResourceDecision]:
        """Create an internal scheduler record and defer only under confirmed conditions."""
        skill = self.skills.get(skill_id)
        if not skill.enabled:
            raise ValueError("技能已停用，不能安排后台任务")
        task_id = str(uuid.uuid4())
        self.store.create_task(
            task_id, skill_id, origin="assistant_background",
            target_id=target_id, target_path=target_path,
        )
        device = self.device_status.current()
        decision = evaluate_resource_policy(skill.manifest, origin="assistant_background", device_status=device)
        if decision.defer:
            self.store.transition_task(
                task_id, "deferred", event_name="resource_policy_deferred",
                details={"reason": decision.reason, "device_state": device.state},
            )
        return task_id, decision

    def reevaluate_deferred_task(self, task_id: str) -> ResourceDecision:
        task = self.store.get_task(task_id)
        if task is None or task["status"] != "deferred":
            raise ValueError("任务当前不是已暂缓状态")
        skill = self.skills.get(str(task["skill_id"]))
        if not skill.enabled:
            reason = "技能已停用；已暂缓任务不会继续执行。"
            self.store.transition_task(
                task_id, "failed", event_name="skill_disabled_during_deferral",
                failure_reason=reason, details={"reason": reason},
            )
            return ResourceDecision(False, False, reason)
        device = self.device_status.current()
        decision = evaluate_resource_policy(skill.manifest, origin=str(task["origin"]), device_status=device)
        if not decision.defer:
            self.store.transition_task(
                task_id, "pending", event_name="resource_policy_released",
                details={"reason": decision.reason, "device_state": device.state},
            )
        return decision

    def _deny_task(self, task_id: str, target_id: int | None, reason: str) -> None:
        task = self.store.get_task(task_id)
        if task is None or task["status"] != "awaiting_authorization":
            return
        self.store.record_permission_decision(
            task_id=task_id, skill_id=str(task["skill_id"]),
            permission="application.launch", target_id=target_id,
            action="execution_gate", decision="denied", reason=reason,
        )
        self.store.transition_task(
            task_id, "failed", event_name="authorization_failed",
            authorization_decision="denied", failure_reason=reason,
            details={"reason": reason[:1000]},
        )


def execute_application_launch_and_audit(
    database_path: str | Path,
    sample_interval_seconds: int,
    request: ApplicationLaunchRequest,
    launcher: ApplicationLauncher,
) -> LaunchOutcome:
    """Execute and persist the launch result on a worker-owned SQLite store."""
    task_id = request.authorization.task_id
    worker_store = LocalStore(Path(database_path))
    try:
        worker_tasks = TaskService(worker_store, sample_interval_seconds)
        try:
            outcome = worker_tasks.execute_launch_request(request, launcher)
        except SchedulingWait:
            raise
        except Exception:
            task = worker_store.get_task(task_id)
            if task is not None and task["status"] == "running":
                worker_tasks.mark_launch_unknown(task_id)
            elif task is not None and task["status"] in {"pending", "awaiting_authorization"}:
                worker_tasks.fail_launch(task_id, "启动未能开始；失败状态已记录，不会自动重试。")
            raise
        worker_tasks.finish_launch(task_id, outcome)
        return outcome
    finally:
        worker_store.close()


def execute_file_search_and_audit(
    database_path: str | Path,
    sample_interval_seconds: int,
    request: FileSearchRequest,
    cancel_event: Event | None = None,
) -> FileSearchReport:
    """Run and persist a file search without depending on a Tk-owned store."""
    task_id = request.authorization.task_id
    worker_store = LocalStore(Path(database_path))
    try:
        worker_tasks = TaskService(worker_store, sample_interval_seconds)
        try:
            result = worker_tasks.execute_file_search_request(request, cancel_event)
        except SchedulingWait:
            raise
        except Exception as exc:
            worker_tasks.fail_file_search(task_id, str(exc))
            raise
        worker_tasks.finish_file_search(task_id, result)
        return result
    finally:
        worker_store.close()
