"""SB-003C workspaces, favorites, and manual clipboard text workflows.

The services in this module orchestrate the existing SkillRegistry,
PermissionService, TaskService, and SQLite store. They do not create a second
permission model and they contain no dynamic code execution.
"""

from __future__ import annotations

import json
import os
import threading
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .clipboard import (
    ClipboardBackend,
    ClipboardOperationError,
    ClipboardSnapshot,
    ClipboardTransformResult,
    make_snapshot,
    text_metrics,
    transform_text,
    validate_transform_operations,
)
from .launcher import ApplicationLauncher, LaunchOutcome
from .permissions import (
    AuthorizedApplicationLaunch,
    AuthorizedLocalOperation,
    PermissionDenied,
)
from .resource_policy import evaluate_resource_policy
from .storage import LocalStore
from .tasking import ApplicationLaunchRequest, TaskService

QUICK_COMMAND_FAVORITES = {
    "quick.device.profile": "设备档案中心",
    "quick.device.trends": "历史趋势分析",
    "quick.device.records": "故障与健康记录",
    "quick.coordination": "统一任务协调",
    "quick.task.logs": "任务执行记录",
    "quick.skills": "技能中心",
}


@dataclass(frozen=True)
class WorkspacePlanItem:
    item_index: int
    target_type: str
    target_id: int
    display_name: str
    target_path: str
    state: str
    result_category: str | None = None
    result_detail: str = ""


@dataclass(frozen=True)
class WorkspaceLaunchPreview:
    run_id: str
    task_id: str
    workspace_id: str
    workspace_name: str
    workspace_version: int
    device_state: str
    device_warning: str
    items: tuple[WorkspacePlanItem, ...]


@dataclass(frozen=True)
class WorkspaceLaunchRequest:
    run_id: str
    task_id: str
    workspace_id: str
    workspace_version: int
    acknowledged_device_state: str
    authorization: AuthorizedLocalOperation = field(repr=False, compare=False)


@dataclass(frozen=True)
class DirectoryOpenPreview:
    task_id: str
    directory_id: int
    display_path: str


@dataclass(frozen=True)
class DirectoryOpenRequest:
    task_id: str
    directory_id: int
    authorization: AuthorizedLocalOperation = field(repr=False, compare=False)


@dataclass(frozen=True)
class ClipboardTransformPreview:
    task_id: str
    operations: tuple[str, ...]
    input_bytes: int
    output_bytes: int
    input_chars: int
    output_chars: int
    input_lines: int
    output_lines: int
    expected_digest: str = field(repr=False, compare=False)
    transformed_text: str = field(repr=False, compare=False)


@dataclass(frozen=True)
class ClipboardTransformRequest:
    task_id: str
    operations: tuple[str, ...]
    expected_digest: str = field(repr=False, compare=False)
    transformed_text: str = field(repr=False, compare=False)
    authorization: AuthorizedLocalOperation = field(repr=False, compare=False)


@dataclass(frozen=True)
class ClipboardExecutionResult:
    succeeded: bool
    category: str


class WorkspaceService:
    """Workspace/favorite coordinator that delegates every execution to the shared gate."""

    MAX_ITEMS = 30

    def __init__(self, tasks: TaskService) -> None:
        self.tasks = tasks
        self.store = tasks.store
        self._cancel_events: dict[str, threading.Event] = {}
        self._cancel_lock = threading.Lock()

    def create_workspace(
        self, name: str, description: str, items: list[tuple[str, int]],
    ) -> str:
        name = _required(name, "工作空间名称")
        description = description.strip()
        checked = self._validate_workspace_items(items)
        workspace_id = str(uuid.uuid4())
        self.store.create_workspace(workspace_id, name, description, checked)
        self.store.notify_scenario_target_state_changed()
        return workspace_id

    def update_workspace(
        self, workspace_id: str, name: str, description: str,
        items: list[tuple[str, int]],
    ) -> None:
        name = _required(name, "工作空间名称")
        self.store.update_workspace(
            workspace_id, name, description.strip(), self._validate_workspace_items(items),
        )
        self.store.notify_scenario_target_state_changed()

    def copy_workspace(self, workspace_id: str, name: str | None = None) -> str:
        source = self.store.workspace(workspace_id)
        if source is None:
            raise ValueError("工作空间不存在")
        items = [
            (str(row["target_type"]), int(row["target_id"]))
            for row in self.store.workspace_items(workspace_id)
        ]
        return self.create_workspace(
            name or f"{source['name']}（副本）", str(source["description"]), items,
        )

    def set_workspace_enabled(self, workspace_id: str, enabled: bool) -> None:
        self.store.set_workspace_enabled(workspace_id, enabled)
        self.store.notify_scenario_target_state_changed()

    def delete_workspace(self, workspace_id: str) -> None:
        self.store.delete_workspace(workspace_id)
        self.store.notify_scenario_target_state_changed()

    def list_workspaces(self) -> list[dict[str, Any]]:
        result = []
        for workspace in self.store.workspaces():
            items = []
            for item in self.store.workspace_items(str(workspace["workspace_id"])):
                items.append(self._describe_target(str(item["target_type"]), int(item["target_id"])))
            result.append({**dict(workspace), "items": items})
        return result

    def _validate_workspace_items(self, items: list[tuple[str, int]]) -> list[tuple[str, int]]:
        if len(items) > self.MAX_ITEMS:
            raise ValueError(f"一个工作空间最多包含 {self.MAX_ITEMS} 项")
        checked: list[tuple[str, int]] = []
        seen: set[tuple[str, int]] = set()
        for target_type, target_id in items:
            if target_type not in {"application", "directory"} or int(target_id) <= 0:
                raise ValueError("工作空间仅支持已登记应用和已授权目录")
            key = (target_type, int(target_id))
            if key in seen:
                raise ValueError("工作空间不能重复登记同一启动目标")
            seen.add(key)
            if target_type == "application":
                if self.store.get_application_target(int(target_id)) is None:
                    raise ValueError(f"应用登记不存在：id={target_id}")
            else:
                if self.store.get_file_directory(int(target_id)) is None:
                    raise ValueError(f"目录登记不存在：id={target_id}")
                if self.store.file_directory_grant(
                    int(target_id), "filesystem.open_directory", "filesystem.open_directory",
                ) is None:
                    raise ValueError(f"目录没有单独登记打开权限：id={target_id}")
            checked.append(key)
        return checked

    def _describe_target(self, target_type: str, target_id: int) -> dict[str, Any]:
        if target_type == "application":
            row = self.store.get_application_target(target_id)
            if row is None:
                return {"target_type": target_type, "target_id": target_id,
                        "display_name": "登记目标缺失", "target_path": "", "enabled": False}
            return {"target_type": target_type, "target_id": target_id,
                    "display_name": str(row["display_name"]),
                    "target_path": str(row["executable_path"]), "enabled": bool(row["enabled"])}
        row = self.store.get_file_directory(target_id)
        if row is None:
            return {"target_type": target_type, "target_id": target_id,
                    "display_name": "登记目录缺失", "target_path": "", "enabled": False}
        return {"target_type": target_type, "target_id": target_id,
                "display_name": Path(str(row["display_path"])).name or str(row["display_path"]),
                "target_path": str(row["canonical_path"]), "enabled": bool(row["enabled"])}

    def prepare_directory_open(self, directory_id: int) -> DirectoryOpenPreview:
        skill = self.tasks.router.resolve("filesystem.open_directory")
        path, _ = self.tasks.permissions.check_file_directory(
            "filesystem.open_directory", directory_id, "filesystem.open_directory",
        )
        task_id = str(uuid.uuid4())
        self.store.create_task(
            task_id, skill.manifest.skill_id, origin="user", target_path=str(path),
        )
        self.store.transition_task(
            task_id, "awaiting_authorization", event_name="directory_open_previewed",
            details={"directory_id": directory_id},
        )
        self.store.record_permission_decision(
            task_id=task_id, skill_id=skill.manifest.skill_id,
            permission="filesystem.open_directory", target_id=None,
            action="directory_open_preview", decision="awaiting_user_confirmation",
            reason="显示已登记的完整目录路径；收藏本身不授予启动权限",
            details={"directory_id": directory_id},
        )
        return DirectoryOpenPreview(task_id, directory_id, str(path))

    def approve_directory_open(
        self, preview: DirectoryOpenPreview, *, user_confirmed: bool,
    ) -> DirectoryOpenRequest | None:
        task = self.store.get_task(preview.task_id)
        if task is None or task["status"] != "awaiting_authorization":
            raise ValueError("目录打开预览已结束或不再等待确认")
        if not user_confirmed:
            self.store.record_permission_decision(
                task_id=preview.task_id, skill_id="filesystem.open_directory",
                permission="filesystem.open_directory", target_id=None,
                action="directory_open_confirmation", decision="denied",
                reason="用户取消本次打开目录请求",
                details={"directory_id": preview.directory_id},
            )
            self.store.transition_task(
                preview.task_id, "cancelled", event_name="directory_open_cancelled",
                authorization_decision="denied", details={"category": "user_cancelled"},
            )
            return None
        try:
            authorization = self.tasks.permissions.issue_local_operation(
                preview.task_id, "filesystem.open_directory", "filesystem.open_directory",
                user_confirmed=True, resource_id=str(preview.directory_id),
            )
        except (PermissionDenied, ValueError, OSError) as exc:
            self.store.record_permission_decision(
                task_id=preview.task_id, skill_id="filesystem.open_directory",
                permission="filesystem.open_directory", target_id=None,
                action="directory_open_confirmation_recheck", decision="denied",
                reason=str(exc), details={"directory_id": preview.directory_id},
            )
            self.store.transition_task(
                preview.task_id, "failed", event_name="directory_open_authorization_failed",
                authorization_decision="denied", failure_reason=str(exc),
                result={"category": "authorization_changed"},
                details={"category": "authorization_changed"},
            )
            raise
        self.store.record_permission_decision(
            task_id=preview.task_id, skill_id="filesystem.open_directory",
            permission="filesystem.open_directory", target_id=None,
            action="directory_open_confirmation", decision="approved",
            reason="用户确认了目标目录；执行关口仍会重新检查目录身份和授权",
            details={"directory_id": preview.directory_id},
        )
        self.store.transition_task(
            preview.task_id, "pending", event_name="directory_open_approved",
            authorization_decision="approved", details={"directory_id": preview.directory_id},
        )
        return DirectoryOpenRequest(preview.task_id, preview.directory_id, authorization)

    def execute_directory_open_request(self, request: DirectoryOpenRequest) -> dict[str, Any]:
        worker_store = LocalStore(self.store.database_path)
        worker_tasks: TaskService | None = None
        try:
            worker_tasks = TaskService(worker_store, self.tasks.sample_interval_seconds)
            permit = worker_tasks.permissions.claim_local_operation(request.authorization)
            try:
                self._request_directory_open(Path(str(permit.canonical_path)))
            except Exception:
                worker_tasks.finish_local_operation(
                    request.task_id, False, "shell_request_failed",
                    "Windows Shell 未能接受打开目录请求。",
                )
                return {"succeeded": False, "category": "shell_request_failed"}
            detail = "已向 Windows Shell 发起打开目录请求；不确认资源管理器已就绪。"
            worker_tasks.finish_local_operation(
                request.task_id, True, "shell_request_submitted", detail,
            )
            return {"succeeded": True, "category": "shell_request_submitted"}
        except PermissionDenied as exc:
            current = worker_store.get_task(request.task_id)
            if current is not None and current["status"] in {"pending", "awaiting_authorization", "running"}:
                worker_tasks.finish_local_operation(
                    request.task_id, False, "authorization_recheck_failed", str(exc),
                )
            raise
        finally:
            worker_store.close()

    def add_favorite(self, target_type: str, target_id: int | str) -> int:
        if target_type == "application":
            checked_id = int(target_id)
            target = self.tasks.permissions.check_application_launch("app.launch", checked_id)
            label = target.display_name
            stored_id = str(checked_id)
        elif target_type == "directory":
            checked_id = int(target_id)
            path, _ = self.tasks.permissions.check_file_directory(
                "filesystem.open_directory", checked_id, "filesystem.open_directory",
            )
            label = path.name or str(path)
            stored_id = str(checked_id)
        elif target_type == "workspace":
            stored_id = str(target_id)
            workspace = self.store.workspace(stored_id)
            if workspace is None:
                raise ValueError("工作空间不存在")
            label = str(workspace["name"])
        elif target_type == "skill":
            stored_id = str(target_id)
            skill = self.tasks.skills.get(stored_id)
            label = skill.manifest.name
        elif target_type == "command":
            stored_id = str(target_id)
            label = QUICK_COMMAND_FAVORITES.get(stored_id, "")
            if not label:
                raise ValueError("不能收藏未审核的快速入口")
        else:
            raise ValueError("不支持此类收藏入口")
        return self.store.add_favorite(target_type, stored_id, label)

    def list_favorites(
        self, *, target_type: str | None = None, query: str = "", enabled_only: bool = False,
    ) -> list[dict[str, Any]]:
        term = query.strip().casefold()
        result: list[dict[str, Any]] = []
        for row in self.store.favorites():
            kind = str(row["target_type"])
            target = str(row["target_id"])
            if target_type is not None and kind != target_type:
                continue
            if enabled_only and not bool(row["enabled"]):
                continue
            if kind == "skill":
                try:
                    skill = self.tasks.skills.get(target)
                except ValueError:
                    valid, authorized = False, False
                    display = str(row["label"])
                else:
                    valid = True
                    authorized = bool(skill.enabled)
                    display = skill.manifest.name
                path = ""
            elif kind == "command":
                display = QUICK_COMMAND_FAVORITES.get(target, str(row["label"]))
                valid = target in QUICK_COMMAND_FAVORITES
                authorized = valid
                path = ""
            elif kind == "workspace":
                workspace = self.store.workspace(target)
                valid = workspace is not None
                display = str(workspace["name"]) if workspace is not None else str(row["label"])
                path = ""
                authorized = bool(valid and workspace["enabled"])
                try:
                    self.tasks.router.resolve("workspace.launch")
                    workspace_items = self.store.workspace_items(target) if workspace is not None else []
                    if not workspace_items:
                        authorized = False
                    for workspace_item in workspace_items:
                        item_id = int(workspace_item["target_id"])
                        if workspace_item["target_type"] == "application":
                            self.tasks.permissions.check_application_launch("app.launch", item_id)
                        else:
                            self.tasks.permissions.check_file_directory(
                                "filesystem.open_directory", item_id, "filesystem.open_directory",
                            )
                except (PermissionDenied, OSError, ValueError):
                    authorized = False
            elif kind == "application":
                app = self.store.get_application_target(int(target))
                valid = app is not None
                display = str(app["display_name"]) if app is not None else str(row["label"])
                path = str(app["executable_path"]) if app is not None else ""
                try:
                    if app is not None:
                        self.tasks.permissions.check_application_launch("app.launch", int(target))
                    authorized = app is not None and bool(app["enabled"])
                except (PermissionDenied, OSError, ValueError):
                    authorized = False
            else:
                directory = self.store.get_file_directory(int(target))
                valid = directory is not None
                display = (Path(str(directory["display_path"])).name or str(directory["display_path"])) \
                    if directory is not None else str(row["label"])
                path = str(directory["canonical_path"]) if directory is not None else ""
                try:
                    if directory is not None:
                        self.tasks.permissions.check_file_directory(
                            "filesystem.open_directory", int(target), "filesystem.open_directory",
                        )
                    authorized = directory is not None and bool(directory["enabled"])
                except (PermissionDenied, OSError, ValueError):
                    authorized = False
            if term and term not in display.casefold() and term not in path.casefold():
                continue
            result.append({**dict(row), "display_name": display, "target_path": path,
                           "valid": valid, "currently_authorized": authorized})
        return result

    def set_favorite_enabled(self, favorite_id: int, enabled: bool) -> None:
        self.store.set_favorite_enabled(favorite_id, enabled)

    def reorder_favorites(self, favorite_ids: list[int]) -> None:
        self.store.reorder_favorites(favorite_ids)

    def delete_favorite(self, favorite_id: int) -> None:
        self.store.delete_favorite(favorite_id)

    def prepare_launch(
        self, workspace_id: str, *, expected_version: int | None = None,
    ) -> WorkspaceLaunchPreview:
        registered = self.tasks.router.resolve("workspace.launch")
        workspace = self.store.workspace(workspace_id)
        if workspace is None or not bool(workspace["enabled"]):
            raise PermissionDenied("工作空间不存在或已停用")
        if expected_version is not None and int(workspace["version"]) != expected_version:
            raise ValueError("工作空间配置已在检索后发生变化；没有创建执行计划，请重新选择并预览")
        configured = self.store.workspace_items(workspace_id)
        if not configured:
            raise ValueError("工作空间没有可执行项目")
        run_id, task_id = str(uuid.uuid4()), str(uuid.uuid4())
        device = self.tasks.device_status.current()
        resource_decision = evaluate_resource_policy(
            registered.manifest, origin="user", device_status=device,
        )
        plan_items: list[WorkspacePlanItem] = []
        persisted: list[dict[str, Any]] = []
        for index, source in enumerate(configured):
            target_type, target_id = str(source["target_type"]), int(source["target_id"])
            target = self._describe_target(target_type, target_id)
            state, category, detail = "ready", None, ""
            try:
                if target_type == "application":
                    checked = self.tasks.permissions.check_application_launch("app.launch", target_id)
                    target["target_path"] = checked.executable_path
                    target["display_name"] = checked.display_name
                else:
                    root, _ = self.tasks.permissions.check_file_directory(
                        "filesystem.open_directory", target_id, "filesystem.open_directory",
                    )
                    target["target_path"] = str(root)
                    target["display_name"] = root.name or str(root)
            except (PermissionDenied, OSError, ValueError) as exc:
                state, category, detail = "blocked", "preflight_blocked", str(exc)[:1000]
            plan_items.append(WorkspacePlanItem(
                index, target_type, target_id, str(target["display_name"]),
                str(target["target_path"]), state, category, detail,
            ))
            persisted.append({
                "target_type": target_type, "target_id": target_id,
                "display_name": str(target["display_name"]), "target_path": str(target["target_path"]),
                "state": state, "result_category": category, "result_detail": detail,
            })
        self.store.create_task(task_id, "workspace.launch", origin="user")
        self.store.transition_task(
            task_id, "awaiting_authorization", event_name="workspace_plan_previewed",
            details={"workspace_id": workspace_id, "workspace_version": int(workspace["version"]),
                     "item_count": len(plan_items), "device_state": device.state,
                     "device_warning": resource_decision.reason if resource_decision.warn_user else ""},
        )
        try:
            self.store.create_workspace_run(
                run_id=run_id, task_id=task_id, workspace_id=workspace_id,
                expected_version=int(workspace["version"]), workspace_name=str(workspace["name"]),
                items=persisted,
            )
        except Exception as exc:
            self.store.transition_task(
                task_id, "failed", event_name="workspace_preview_stale",
                authorization_decision="denied", failure_reason=str(exc),
                result={"operation": "workspace.launch", "category": "preview_stale"},
            )
            raise
        self.store.record_permission_decision(
            task_id=task_id, skill_id=registered.manifest.skill_id,
            permission="workspace.launch", target_id=None,
            action="workspace_preview", decision="awaiting_user_confirmation",
            reason="生成了包含真实应用路径和目录权限状态的逐项工作空间计划",
            details={"workspace_id": workspace_id, "item_count": len(plan_items)},
        )
        return WorkspaceLaunchPreview(
            run_id, task_id, workspace_id, str(workspace["name"]),
            int(workspace["version"]), device.state,
            resource_decision.reason if resource_decision.warn_user else "",
            tuple(plan_items),
        )

    def approve_launch(
        self, preview: WorkspaceLaunchPreview, *, user_confirmed: bool,
    ) -> WorkspaceLaunchRequest | None:
        task = self.store.get_task(preview.task_id)
        run = self.store.workspace_run(preview.run_id)
        if (task is None or run is None or task["status"] != "awaiting_authorization"
                or run["state"] != "awaiting_authorization"
                or str(run["workspace_id"]) != preview.workspace_id
                or int(run["workspace_version"]) != preview.workspace_version
                or str(run["run_id"]) != preview.run_id
                or str(run["task_id"]) != preview.task_id):
            raise ValueError("工作空间计划已结束或不再等待确认")
        persisted_items = self.store.workspace_run_items(preview.run_id)
        if len(persisted_items) != len(preview.items) or any(
            int(row["item_index"]) != item.item_index
            or str(row["target_type"]) != item.target_type
            or int(row["target_id"]) != item.target_id
            or str(row["target_path"]) != item.target_path
            or str(row["state"]) != item.state
            for row, item in zip(persisted_items, preview.items)
        ):
            raise PermissionDenied("显示计划与本地持久化预览不一致；请重新生成计划")
        if not user_confirmed:
            self._cancel_unstarted(preview.run_id, preview.task_id, "用户取消本次工作空间启动")
            return None
        current = self.tasks.device_status.current()
        if current.state != preview.device_state:
            current_decision = evaluate_resource_policy(
                self.tasks.skills.get("workspace.launch").manifest,
                origin="user", device_status=current,
            )
            if current_decision.warn_user:
                self._cancel_unstarted(
                    preview.run_id, preview.task_id,
                    "设备状态在预览后变化；工作空间计划需要重新确认。",
                )
                raise ValueError("设备状态在预览后发生变化；请重新查看工作空间计划")
        try:
            authorization = self.tasks.permissions.issue_local_operation(
                preview.task_id, "workspace.launch", "workspace.launch", user_confirmed=True,
                resource_id=preview.workspace_id, expected_version=preview.workspace_version,
            )
        except (PermissionDenied, ValueError, OSError) as exc:
            self.store.record_permission_decision(
                task_id=preview.task_id, skill_id="workspace.launch", permission="workspace.launch",
                target_id=None, action="workspace_confirmation_recheck", decision="denied",
                reason=str(exc), details={"workspace_id": preview.workspace_id},
            )
            self.store.update_workspace_run(
                preview.run_id, "failed", ended=True, summary={"category": "authorization_changed"},
            )
            self.store.transition_task(
                preview.task_id, "failed", event_name="workspace_authorization_failed",
                authorization_decision="denied", failure_reason=str(exc),
                result={"operation": "workspace.launch", "category": "authorization_changed"},
            )
            raise
        self.store.record_permission_decision(
            task_id=preview.task_id, skill_id="workspace.launch", permission="workspace.launch",
            target_id=None, action="workspace_user_confirmation", decision="approved",
            reason="用户确认了完整计划；每个目标仍会分别通过原有权限执行关口",
            details={"workspace_id": preview.workspace_id,
                     "workspace_version": preview.workspace_version,
                     "item_count": len(preview.items)},
        )
        self.store.transition_task(
            preview.task_id, "pending", event_name="workspace_plan_approved",
            authorization_decision="approved",
            details={"workspace_id": preview.workspace_id,
                     "workspace_version": preview.workspace_version},
        )
        self.store.update_workspace_run(preview.run_id, "pending", confirmed=True)
        return WorkspaceLaunchRequest(
            preview.run_id, preview.task_id, preview.workspace_id,
            preview.workspace_version, preview.device_state, authorization,
        )

    def execute_launch_request(
        self, request: WorkspaceLaunchRequest, launcher: ApplicationLauncher,
        cancel_event: threading.Event | None = None,
    ) -> dict[str, Any]:
        """Worker entry. A private store keeps all SQLite access on this thread."""
        if (request.authorization.skill_id != "workspace.launch"
                or request.authorization.permission != "workspace.launch"
                or request.authorization.task_id != request.task_id
                or request.authorization.resource_id != request.workspace_id
                or request.authorization.expected_version != request.workspace_version):
            raise PermissionDenied("工作空间执行请求与一次性授权目标不一致")
        worker_store = LocalStore(self.store.database_path)
        worker_tasks: TaskService | None = None
        claimed = False
        try:
            worker_tasks = TaskService(worker_store, self.tasks.sample_interval_seconds)
            event = cancel_event or threading.Event()
            parent = worker_store.get_task(request.task_id)
            if event.is_set() and parent is not None and parent["status"] == "cancelled":
                return {"run_id": request.run_id, "state": "cancelled", "items": self._run_counts(worker_store, request.run_id)}
            worker_tasks.permissions.claim_local_operation(request.authorization)
            claimed = True
            run = worker_store.workspace_run_by_task(request.task_id)
            if run is None or str(run["run_id"]) != request.run_id:
                raise PermissionDenied("工作空间运行记录与确认请求不一致")
            if (str(run["workspace_id"]) != request.workspace_id
                    or int(run["workspace_version"]) != request.workspace_version):
                raise PermissionDenied("工作空间运行记录与授权版本不一致")
            had_failure = False
            any_success = False
            stopped_for_change = False
            for item in worker_store.workspace_run_items(request.run_id):
                if item["state"] != "ready":
                    had_failure = had_failure or item["state"] == "blocked"
                    continue
                if event.is_set() or self._cancel_requested(worker_store, request.run_id):
                    self._mark_remaining_not_attempted(worker_store, request.run_id, "用户取消后续项目")
                    break
                live_workspace = worker_store.workspace(request.workspace_id)
                if (live_workspace is None or not bool(live_workspace["enabled"])
                        or int(live_workspace["version"]) != request.workspace_version):
                    worker_store.update_workspace_run_item(
                        request.run_id, int(item["item_index"]), "failed",
                        result_category="workspace_changed", result_detail="工作空间已停用或版本变化；该项未启动。",
                    )
                    self._mark_remaining_not_attempted(
                        worker_store, request.run_id, "工作空间状态变化；未继续启动后续项目。",
                    )
                    had_failure = True
                    stopped_for_change = True
                    break
                worker_store.update_workspace_run_item(
                    request.run_id, int(item["item_index"]), "running",
                )
                try:
                    if item["target_type"] == "application":
                        outcome = self._run_application_item(
                            worker_tasks, request, item, launcher,
                        )
                        if outcome is None:
                            worker_store.update_workspace_run_item(
                                request.run_id, int(item["item_index"]), "failed",
                                result_category="confirmation_recheck_required",
                                result_detail="设备状态已变化，需要重新预览并确认。",
                            )
                            had_failure = True
                            self._mark_remaining_not_attempted(
                                worker_store, request.run_id,
                                "设备状态在预览后变化；未继续启动后续项目。",
                            )
                            stopped_for_change = True
                            break
                        child_id, launch_outcome = outcome
                        succeeded = launch_outcome.request_accepted and launch_outcome.process_confirmed_running
                        worker_tasks.finish_launch(child_id, launch_outcome)
                        worker_store.update_workspace_run_item(
                            request.run_id, int(item["item_index"]),
                            "completed" if succeeded else "failed", child_task_id=child_id,
                            request_submitted=launch_outcome.request_accepted,
                            process_confirmed_running=launch_outcome.process_confirmed_running,
                            result_category="process_running_confirmed" if succeeded else "process_not_confirmed",
                            result_detail=launch_outcome.detail,
                        )
                        any_success |= succeeded
                        had_failure |= not succeeded
                    else:
                        result = self._run_directory_item(worker_tasks, request, item)
                        child_id, succeeded, category, detail = result
                        if not succeeded:
                            worker_tasks.finish_local_operation(child_id, False, category, detail)
                        else:
                            worker_tasks.finish_local_operation(child_id, True, category, detail)
                        worker_store.update_workspace_run_item(
                            request.run_id, int(item["item_index"]),
                            "completed" if succeeded else "failed", child_task_id=child_id,
                            request_submitted=succeeded, process_confirmed_running=None,
                            result_category=category, result_detail=detail,
                        )
                        any_success |= succeeded
                        had_failure |= not succeeded
                except Exception as exc:
                    child_id = item["child_task_id"]
                    worker_store.update_workspace_run_item(
                        request.run_id, int(item["item_index"]), "failed",
                        child_task_id=child_id, result_category="execution_failed",
                        result_detail=str(exc)[:1000],
                    )
                    had_failure = True
                    if child_id:
                        child = worker_store.get_task(str(child_id))
                        if child is not None and child["status"] in {"pending", "awaiting_authorization", "running"}:
                            worker_tasks.fail_launch(str(child_id), str(exc))

            cancelled = event.is_set() or self._cancel_requested(worker_store, request.run_id)
            counts = self._run_counts(worker_store, request.run_id)
            if cancelled:
                run_state, task_state = "cancelled", "cancelled"
            elif had_failure or counts.get("blocked", 0) or counts.get("failed", 0):
                run_state, task_state = "partial_failure", "failed"
            else:
                run_state, task_state = "completed", "completed"
            summary = {"items": counts, "workspace_changed": stopped_for_change,
                       "cancelled": cancelled}
            worker_store.update_workspace_run(
                request.run_id, run_state, ended=True,
                cancellation_requested=cancelled, summary=summary,
            )
            worker_store.transition_task(
                request.task_id, task_state,
                event_name="workspace_run_cancelled" if cancelled else "workspace_run_finished",
                result={"workspace_run": run_state, **summary},
                failure_reason="工作空间包含失败或未执行项目" if task_state == "failed" else None,
                details={"workspace_run": run_state, **summary},
            )
            return {"run_id": request.run_id, "state": run_state, **summary}
        except Exception as exc:
            task = worker_store.get_task(request.task_id)
            if claimed and task is not None and task["status"] == "running":
                for item in worker_store.workspace_run_items(request.run_id):
                    if item["state"] == "running":
                        worker_store.update_workspace_run_item(
                            request.run_id, int(item["item_index"]), "unknown",
                            result_category="worker_state_unknown",
                            result_detail="工作线程异常；该项结果无法确认，需要人工检查。",
                        )
                    elif item["state"] == "ready":
                        worker_store.update_workspace_run_item(
                            request.run_id, int(item["item_index"]), "not_attempted",
                            result_category="worker_stopped", result_detail="工作线程异常后未执行。",
                        )
                run = worker_store.workspace_run_by_task(request.task_id)
                if run is not None:
                    worker_store.update_workspace_run(
                        request.run_id, "partial_failure", ended=True,
                        summary={"category": "worker_failed", "detail": str(exc)[:500]},
                    )
                worker_store.transition_task(
                    request.task_id, "failed", event_name="workspace_worker_failed",
                    failure_reason=str(exc)[:1000],
                    result={"workspace_run": "partial_failure", "category": "worker_failed"},
                    details={"category": "worker_failed"},
                )
            raise
        finally:
            worker_store.close()
            with self._cancel_lock:
                self._cancel_events.pop(request.run_id, None)

    def _run_application_item(self, tasks: TaskService, request: WorkspaceLaunchRequest,
                              item, launcher: ApplicationLauncher):
        target_id = int(item["target_id"])
        current = tasks.store.get_application_target(target_id)
        if current is None or str(current["executable_path"]) != str(item["target_path"]):
            raise PermissionDenied("登记的应用路径与预览计划不一致")
        child_id = str(uuid.uuid4())
        try:
            preview = tasks.prepare_launch("app.launch", target_id, task_id=child_id)
        except Exception:
            if tasks.store.get_task(child_id) is not None:
                tasks.store.update_workspace_run_item(
                    request.run_id, int(item["item_index"]), "running", child_task_id=child_id,
                )
            raise
        tasks.store.update_workspace_run_item(
            request.run_id, int(item["item_index"]), "running", child_task_id=child_id,
        )
        if preview.resource_decision.warn_user and preview.device_status.state != request.acknowledged_device_state:
            tasks.cancel_task(preview.task_id)
            return None
        approval = tasks.approve_launch(
            preview.task_id, user_confirmed=True,
            acknowledged_device_state=request.acknowledged_device_state,
            workspace_id=request.workspace_id, workspace_version=request.workspace_version,
        )
        if approval.requires_warning_acknowledgement:
            tasks.cancel_task(preview.task_id)
            return None
        if approval.request is None:
            raise PermissionDenied("应用启动没有取得有效的逐项确认")
        # Persist the link before the one-shot claim. An abnormal exit is then
        # reported as unknown and recovery will never blindly replay it.
        try:
            outcome = tasks.execute_launch_request(approval.request, launcher)
        except Exception as exc:
            current_task = tasks.store.get_task(preview.task_id)
            if current_task is not None and current_task["status"] in {"pending", "awaiting_authorization", "running"}:
                tasks.fail_launch(preview.task_id, str(exc))
            raise
        return preview.task_id, outcome

    def _run_directory_item(self, tasks: TaskService, request: WorkspaceLaunchRequest, item):
        directory_id = int(item["target_id"])
        directory = tasks.store.get_file_directory(directory_id)
        if directory is None or str(directory["canonical_path"]) != str(item["target_path"]):
            raise PermissionDenied("登记目录与预览计划不一致")
        path = Path(str(directory["canonical_path"]))
        child_id = str(uuid.uuid4())
        tasks.store.create_task(
            child_id, "filesystem.open_directory", origin="user", target_path=str(path),
        )
        tasks.store.transition_task(
            child_id, "awaiting_authorization", event_name="workspace_directory_item_previewed",
            details={"directory_id": directory_id, "workspace_run_id": request.run_id},
        )
        tasks.store.update_workspace_run_item(
            request.run_id, int(item["item_index"]), "running", child_task_id=child_id,
        )
        try:
            path, _ = tasks.permissions.check_file_directory(
                "filesystem.open_directory", directory_id, "filesystem.open_directory",
            )
            authorization = tasks.permissions.issue_local_operation(
                child_id, "filesystem.open_directory", "filesystem.open_directory",
                user_confirmed=True, resource_id=str(directory_id),
                workspace_id=request.workspace_id, workspace_version=request.workspace_version,
            )
            tasks.store.record_permission_decision(
                task_id=child_id, skill_id="filesystem.open_directory",
                permission="filesystem.open_directory", target_id=None,
                action="workspace_item_confirmation", decision="approved",
                reason="用户已确认包含此目录的完整工作空间计划；目录授权仍单独复核",
                details={"directory_id": directory_id, "workspace_run_id": request.run_id},
            )
            tasks.store.transition_task(
                child_id, "pending", event_name="directory_open_approved",
                authorization_decision="approved", details={"directory_id": directory_id},
            )
            tasks.store.update_workspace_run_item(
                request.run_id, int(item["item_index"]), "running", child_task_id=child_id,
            )
            tasks.permissions.claim_local_operation(authorization)
        except Exception as exc:
            child = tasks.store.get_task(child_id)
            if child is not None and child["status"] in {"awaiting_authorization", "pending", "running"}:
                tasks.store.transition_task(
                    child_id, "failed", event_name="directory_open_recheck_failed",
                    authorization_decision="denied", failure_reason=str(exc)[:1000],
                    result={"category": "authorization_recheck_failed"},
                    details={"category": "authorization_recheck_failed"},
                )
            raise
        try:
            self._request_directory_open(path)
        except Exception as exc:
            return child_id, False, "shell_request_failed", str(exc)[:1000]
        return child_id, True, "shell_request_submitted", "已向 Windows Shell 发起打开目录请求；不确认资源管理器已就绪。"

    @staticmethod
    def _request_directory_open(path: Path) -> None:
        if os.name != "nt" or not hasattr(os, "startfile"):
            raise OSError("打开授权目录的 Windows Shell 接口仅能在 Windows 上调用")
        os.startfile(str(path))

    @staticmethod
    def _cancel_requested(store: LocalStore, run_id: str) -> bool:
        run = store.workspace_run(run_id)
        return bool(run is None or run["cancellation_requested"])

    @staticmethod
    def _mark_remaining_not_attempted(store: LocalStore, run_id: str, reason: str) -> None:
        for item in store.workspace_run_items(run_id):
            if item["state"] == "ready":
                store.update_workspace_run_item(
                    run_id, int(item["item_index"]), "not_attempted",
                    result_category="not_started", result_detail=reason,
                )

    @staticmethod
    def _run_counts(store: LocalStore, run_id: str) -> dict[str, int]:
        counts: dict[str, int] = {}
        for item in store.workspace_run_items(run_id):
            state = str(item["state"])
            counts[state] = counts.get(state, 0) + 1
        return counts

    def cancel(self, run_id: str) -> None:
        run = self.store.workspace_run(run_id)
        if run is None:
            raise ValueError("工作空间运行记录不存在")
        task_id = str(run["task_id"])
        task = self.store.get_task(task_id)
        if task is None:
            raise ValueError("工作空间任务记录不存在")
        if task["status"] in {"awaiting_authorization", "pending"}:
            self._cancel_unstarted(run_id, task_id, "用户在执行前取消工作空间任务")
            return
        if task["status"] != "running":
            raise ValueError("工作空间任务已经结束")
        with self._cancel_lock:
            event = self._cancel_events.setdefault(run_id, threading.Event())
            event.set()
        self.store.update_workspace_run(
            run_id, "running", cancellation_requested=True,
            summary={"cancellation_requested": True},
        )

    def cancel_event(self, run_id: str) -> threading.Event:
        with self._cancel_lock:
            return self._cancel_events.setdefault(run_id, threading.Event())

    def _cancel_unstarted(self, run_id: str, task_id: str, reason: str) -> None:
        self.cancel_event(run_id).set()
        self.store.record_permission_decision(
            task_id=task_id, skill_id="workspace.launch", permission="workspace.launch",
            target_id=None, action="workspace_cancel", decision="denied", reason=reason,
        )
        self._mark_remaining_not_attempted(self.store, run_id, reason)
        self.store.update_workspace_run(
            run_id, "cancelled", ended=True, cancellation_requested=True,
            summary={"cancelled_before_execution": True},
        )
        self.store.transition_task(
            task_id, "cancelled", event_name="workspace_cancelled_before_execution",
            authorization_decision="denied", details={"reason": reason},
        )


class ClipboardTaskService:
    """Text-only preview and one-shot clipboard write backed by PermissionService."""

    def __init__(self, tasks: TaskService) -> None:
        self.tasks = tasks
        self.store = tasks.store

    def record_read_failure(self, category: str) -> str:
        registered = self.tasks.router.match("clipboard.transform_text")
        task_id = str(uuid.uuid4())
        self.store.create_task(task_id, registered.manifest.skill_id, origin="user")
        self.store.transition_task(
            task_id, "awaiting_authorization", event_name="clipboard_read_failed",
            details={"category": _safe_clipboard_category(category)},
        )
        self.store.transition_task(
            task_id, "failed", event_name="clipboard_read_failed",
            authorization_decision="not_granted", failure_reason=_safe_clipboard_category(category),
            result={"operation": "clipboard.read_text", "category": _safe_clipboard_category(category)},
            details={"category": _safe_clipboard_category(category)},
        )
        return task_id

    def record_preview_failure(self, category: str, operations: tuple[str, ...]) -> str:
        registered = self.tasks.router.match("clipboard.transform_text")
        safe_category = _safe_clipboard_category(category)
        task_id = str(uuid.uuid4())
        self.store.create_task(task_id, registered.manifest.skill_id, origin="user")
        details = {"category": safe_category, "operations": list(operations)}
        self.store.transition_task(
            task_id, "awaiting_authorization", event_name="clipboard_preview_failed",
            details=details,
        )
        self.store.transition_task(
            task_id, "failed", event_name="clipboard_preview_failed",
            authorization_decision="not_granted", failure_reason=safe_category,
            result={"operation": "clipboard.preview_text", "category": safe_category},
            details=details,
        )
        return task_id

    def prepare_preview(
        self, snapshot: ClipboardSnapshot, operations: tuple[str, ...] | list[str],
        *, transform_result: ClipboardTransformResult | None = None,
    ) -> ClipboardTransformPreview:
        skill = self.tasks.router.resolve("clipboard.transform_text")
        verified = make_snapshot(snapshot.text)
        if verified.digest != snapshot.digest or verified.byte_count != snapshot.byte_count:
            raise ClipboardOperationError("read_failed", "剪贴板读取结果无法验证。")
        if not snapshot.text:
            raise ClipboardOperationError("empty_input", "剪贴板文本为空；没有创建转换预览。")
        selected = validate_transform_operations(operations)
        if transform_result is None:
            transformed = transform_text(snapshot.text, selected)
        else:
            if (
                not isinstance(transform_result, ClipboardTransformResult)
                or transform_result.input_digest != snapshot.digest
                or transform_result.operations != selected
            ):
                raise ClipboardOperationError("read_failed", "剪贴板转换结果与预览计划不匹配。")
            transformed = transform_result.text
        if not isinstance(transformed, str):
            raise ClipboardOperationError("unsupported_format", "转换结果无法验证。")
        output = make_snapshot(transformed)
        input_chars, input_bytes, input_lines = text_metrics(snapshot.text)
        output_chars, output_bytes, output_lines = text_metrics(transformed)
        task_id = str(uuid.uuid4())
        self.store.create_task(task_id, skill.manifest.skill_id, origin="user")
        self.store.transition_task(
            task_id, "awaiting_authorization", event_name="clipboard_preview_created",
            details={"operations": list(selected), "input_bytes": input_bytes,
                     "output_bytes": output_bytes},
        )
        self.store.record_permission_decision(
            task_id=task_id, skill_id=skill.manifest.skill_id,
            permission="clipboard.transform_text", target_id=None,
            action="clipboard_preview", decision="awaiting_user_confirmation",
            reason="用户主动读取并预览剪贴板文本；正文仅保存在当前内存中",
            details={"operations": list(selected), "input_bytes": input_bytes,
                     "output_bytes": output_bytes},
        )
        return ClipboardTransformPreview(
            task_id, selected, input_bytes, output_bytes,
            input_chars, output_chars, input_lines, output_lines,
            snapshot.digest, transformed,
        )

    def approve_preview(
        self, preview: ClipboardTransformPreview, *, user_confirmed: bool,
    ) -> ClipboardTransformRequest | None:
        task = self.store.get_task(preview.task_id)
        if task is None or task["status"] != "awaiting_authorization":
            raise ValueError("剪贴板预览已结束或不再等待确认")
        if not user_confirmed:
            self.store.record_permission_decision(
                task_id=preview.task_id, skill_id="clipboard.transform_text",
                permission="clipboard.transform_text", target_id=None,
                action="clipboard_confirmation", decision="denied",
                reason="用户取消剪贴板文本写回",
                details={"operations": list(preview.operations)},
            )
            self.store.transition_task(
                preview.task_id, "cancelled", event_name="clipboard_write_cancelled",
                authorization_decision="denied", details={"category": "user_cancelled"},
            )
            return None
        try:
            authorization = self.tasks.permissions.issue_local_operation(
                preview.task_id, "clipboard.transform_text", "clipboard.transform_text",
                user_confirmed=True,
            )
        except (PermissionDenied, ValueError, OSError) as exc:
            self.store.record_permission_decision(
                task_id=preview.task_id, skill_id="clipboard.transform_text",
                permission="clipboard.transform_text", target_id=None,
                action="clipboard_confirmation_recheck", decision="denied",
                reason=_safe_clipboard_category("authorization_recheck_failed"),
                details={"category": "authorization_recheck_failed"},
            )
            self.store.transition_task(
                preview.task_id, "failed", event_name="clipboard_authorization_failed",
                authorization_decision="denied", failure_reason="authorization_recheck_failed",
                result={"operation": "clipboard.transform_text", "category": "authorization_recheck_failed"},
                details={"category": "authorization_recheck_failed"},
            )
            raise PermissionDenied("剪贴板技能或任务授权已变化；没有写入剪贴板。") from exc
        self.store.record_permission_decision(
            task_id=preview.task_id, skill_id="clipboard.transform_text",
            permission="clipboard.transform_text", target_id=None,
            action="clipboard_confirmation", decision="approved",
            reason="用户确认了文本预览；执行时会重新比对剪贴板内容",
            details={"operations": list(preview.operations),
                     "input_bytes": preview.input_bytes, "output_bytes": preview.output_bytes},
        )
        self.store.transition_task(
            preview.task_id, "pending", event_name="clipboard_write_approved",
            authorization_decision="approved",
            details={"operations": list(preview.operations)},
        )
        return ClipboardTransformRequest(
            preview.task_id, preview.operations, preview.expected_digest,
            preview.transformed_text, authorization,
        )

    def execute_request(
        self, request: ClipboardTransformRequest, backend: ClipboardBackend,
    ) -> ClipboardExecutionResult:
        try:
            self.tasks.permissions.claim_local_operation(request.authorization)
            backend.write_if_unchanged(request.expected_digest, request.transformed_text)
            return ClipboardExecutionResult(True, "write_completed")
        except ClipboardOperationError as exc:
            return ClipboardExecutionResult(False, _safe_clipboard_category(exc.category))
        except PermissionDenied:
            raise
        except Exception:
            # Never interpolate arbitrary exception text near clipboard data.
            # The backend may have failed after EmptyClipboard; report uncertainty.
            return ClipboardExecutionResult(False, "write_state_uncertain")

    def finish_request(
        self, task_id: str, result: ClipboardExecutionResult,
    ) -> None:
        safe_category = _safe_clipboard_category(result.category)
        if result.succeeded:
            self.store.transition_task(
                task_id, "completed", event_name="clipboard_write_completed",
                result={"operation": "clipboard.transform_text", "category": safe_category},
                details={"category": safe_category},
            )
        else:
            self.store.transition_task(
                task_id, "failed", event_name="clipboard_write_failed",
                failure_reason=safe_category,
                result={"operation": "clipboard.transform_text", "category": safe_category},
                details={"category": safe_category},
            )
        self.store.record_permission_decision(
            task_id=task_id, skill_id="clipboard.transform_text",
            permission="clipboard.transform_text", target_id=None,
            action="clipboard_result", decision="completed" if result.succeeded else "failed",
            reason=safe_category, details={"category": safe_category},
        )


def execute_clipboard_request_and_audit(
    database_path: str | os.PathLike[str], sample_interval_seconds: int,
    request: ClipboardTransformRequest, backend: ClipboardBackend,
) -> ClipboardExecutionResult:
    """Run and persist a clipboard write entirely on a worker-owned store."""
    worker_store = LocalStore(Path(database_path))
    try:
        worker_tasks = TaskService(worker_store, sample_interval_seconds)
        worker_service = ClipboardTaskService(worker_tasks)
        try:
            result = worker_service.execute_request(request, backend)
        except Exception:
            task = worker_store.get_task(request.task_id)
            if task is not None and task["status"] in {"pending", "running"}:
                category = "write_state_uncertain" if task["status"] == "running" else "authorization_recheck_failed"
                worker_service.finish_request(
                    request.task_id, ClipboardExecutionResult(False, category),
                )
            raise
        worker_service.finish_request(request.task_id, result)
        return result
    finally:
        worker_store.close()


def _required(value: str, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label}不能为空")
    if len(value.strip()) > 160:
        raise ValueError(f"{label}不能超过 160 个字符")
    return value.strip()


def _safe_clipboard_category(category: str) -> str:
    allowed = {
        "empty_input", "too_large", "unsupported_format", "busy", "read_failed",
        "changed", "write_failed", "write_state_uncertain", "windows_only", "write_completed",
        "authorization_recheck_failed", "invalid_owner", "invalid_json",
    }
    return category if category in allowed else "operation_failed"
