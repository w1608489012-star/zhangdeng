"""Permission-gated, user-driven window switching and workspace matching."""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from .automation import WorkspaceService
from .permissions import (
    AuthorizedLocalOperation,
    PermissionDenied,
    is_valid_local_operation_authorization,
)
from .storage import LocalStore
from .tasking import TaskService
from .windowing import (
    WindowBackend,
    WindowIdentity,
    WindowListing,
    WindowSwitchResult,
    WindowsWindowBackend,
    identity_token,
    match_workspace_windows,
)

WINDOW_SKILL_ID = "desktop.window.switch"
WINDOW_PERMISSION = "desktop.window.activate"


@dataclass(frozen=True)
class WindowSwitchRequest:
    target: WindowIdentity
    authorization: AuthorizedLocalOperation


class WindowSwitchService:
    """Uses the existing TaskService and PermissionService for one-shot switches."""

    def __init__(self, tasks: TaskService, backend: WindowBackend | None = None) -> None:
        self.tasks = tasks
        self.store = tasks.store
        self.backend = backend or WindowsWindowBackend()
        self.workspaces = WorkspaceService(tasks)

    def enumerate_windows(self) -> WindowListing:
        """Enumerate only when explicitly called by the visible window panel."""
        return self.backend.enumerate_windows()

    def workspace_window_statuses(self, listing: WindowListing):
        return match_workspace_windows(self.workspaces.list_workspaces(), listing)

    def prepare_switch(
        self, target: WindowIdentity, *, user_confirmed: bool,
    ) -> WindowSwitchRequest | None:
        """Create an auditable task and bind approval to this exact live window identity."""
        task_id = str(uuid.uuid4())
        token = identity_token(target)
        self.store.create_window_switch_task(task_id, token)
        if not user_confirmed:
            self._audit(task_id, "cancelled", "用户取消了本次窗口切换确认")
            self.store.transition_task(
                task_id, "cancelled", event_name="window_switch_user_cancelled",
                authorization_decision="denied", details={"operation": "activate_selected_window"},
            )
            return None
        try:
            authorization = self.tasks.permissions.issue_local_operation(
                task_id, WINDOW_SKILL_ID, WINDOW_PERMISSION,
                user_confirmed=True, resource_id=token,
            )
        except (PermissionDenied, ValueError) as exc:
            self._audit(task_id, "denied", _safe_permission_category(exc))
            self.store.transition_task(
                task_id, "failed", event_name="window_switch_authorization_denied",
                authorization_decision="denied", failure_reason="window_permission_denied",
                details={"category": "window_permission_denied"},
            )
            raise
        self._audit(task_id, "approved", "用户确认切换到所选窗口")
        self.store.transition_task(
            task_id, "pending", event_name="window_switch_approved",
            authorization_decision="approved", details={"operation": "activate_selected_window"},
        )
        return WindowSwitchRequest(target, authorization)

    def execute_switch(
        self, request: WindowSwitchRequest, cancel_if_waiting: threading.Event | None = None,
    ) -> WindowSwitchResult:
        """Claim on a worker-owned connection, then revalidate and call one Win32 action."""
        auth = request.authorization
        token = identity_token(request.target)
        if (not is_valid_local_operation_authorization(auth)
                or auth.skill_id != WINDOW_SKILL_ID or auth.permission != WINDOW_PERMISSION
                or auth.resource_id != token):
            raise PermissionDenied("窗口切换请求与本次用户选择不一致；未调用 Windows 窗口接口")
        worker_store = LocalStore(Path(self.store.database_path))
        try:
            worker_tasks = TaskService(worker_store, self.tasks.sample_interval_seconds)
            if cancel_if_waiting is not None and cancel_if_waiting.is_set():
                self.cancel_pending_task(worker_store, auth.task_id)
                raise PermissionDenied("窗口切换在执行领取前已取消")
            try:
                permit = worker_tasks.permissions.claim_local_operation(auth)
            except Exception as exc:
                if _is_scheduling_wait(exc) and cancel_if_waiting is not None and cancel_if_waiting.is_set():
                    self.cancel_pending_task(worker_store, auth.task_id)
                raise
            if permit.resource_id != token:
                worker_tasks.finish_local_operation(
                    auth.task_id, False, "window_target_binding_failed",
                    "授权窗口身份与选择不一致；没有切换窗口。",
                )
                return WindowSwitchResult(False, "window_target_binding_failed",
                                           detail="授权窗口身份与选择不一致")
            try:
                result = self.backend.activate_window(request.target)
            except Exception:
                result = WindowSwitchResult(
                    False, "window_switch_result_unknown",
                    detail="窗口切换结果未知；请检查当前桌面状态。",
                )
            worker_tasks.finish_local_operation(
                auth.task_id, result.succeeded, result.category,
                _safe_result_detail(result),
            )
            return result
        finally:
            worker_store.close()

    def cancel_request(self, request: WindowSwitchRequest) -> bool:
        local_store = LocalStore(Path(self.store.database_path))
        try:
            return self.cancel_pending_task(local_store, request.authorization.task_id)
        finally:
            local_store.close()

    @staticmethod
    def cancel_pending_task(store: LocalStore, task_id: str) -> bool:
        from .authorization_lock import AuthorizationLockTimeout

        try:
            with store.file_authorization_lock.acquire(timeout_seconds=3.0):
                connection = store.connection
                connection.execute("BEGIN IMMEDIATE")
                try:
                    task = connection.execute(
                        """SELECT status, execution_attempted_at_utc FROM tasks
                           WHERE task_id = ? AND skill_id = ?""",
                        (task_id, WINDOW_SKILL_ID),
                    ).fetchone()
                    if (task is None
                            or task["status"] not in {"pending", "awaiting_authorization"}
                            or task["execution_attempted_at_utc"] is not None):
                        connection.rollback()
                        return False
                    timestamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
                    previous = str(task["status"])
                    changed = connection.execute(
                        """UPDATE tasks SET status = 'cancelled', authorization_decision = 'denied',
                                  ended_at_utc = ?
                           WHERE task_id = ? AND status = ?
                             AND execution_attempted_at_utc IS NULL""",
                        (timestamp, task_id, previous),
                    ).rowcount
                    if changed != 1:
                        connection.rollback()
                        return False
                    store._insert_task_event(
                        task_id, previous, "cancelled",
                        "window_switch_cancelled_before_activation", timestamp,
                        {"operation": "activate_selected_window"},
                    )
                    store._insert_permission_audit(
                        task_id=task_id, skill_id=WINDOW_SKILL_ID,
                        permission=WINDOW_PERMISSION, target_id=None,
                        action="window_switch_cancel", decision="denied",
                        reason="窗口切换在调用 Windows API 前取消",
                        occurred_at_utc=timestamp,
                        details={"operation": "activate_selected_window"},
                    )
                    connection.commit()
                    return True
                except BaseException:
                    if connection.in_transaction:
                        connection.rollback()
                    raise
        except AuthorizationLockTimeout:
            return False

    def _audit(self, task_id: str, decision: str, reason: str) -> None:
        self.store.record_permission_decision(
            task_id=task_id, skill_id=WINDOW_SKILL_ID, permission=WINDOW_PERMISSION,
            target_id=None, action="window_switch_confirmation", decision=decision,
            reason=reason[:300], details={"operation": "activate_selected_window"},
        )


def _safe_permission_category(exc: BaseException) -> str:
    message = str(exc).casefold()
    return "desktop_window_skill_disabled" if "停用" in message else "desktop_window_permission_unavailable"


def _safe_result_detail(result: WindowSwitchResult) -> str:
    safe_categories = {
        "foreground_confirmed": "Windows 已确认所选窗口处于前台。",
        "foreground_activation_denied": "Windows 未允许前台切换；没有绕过系统限制。",
        "foreground_not_confirmed": "已请求前台切换，但 Windows 未确认目标窗口。",
        "window_restore_failed": "窗口恢复失败，未确认前台切换。",
        "stale_window_identity": "目标窗口已关闭或身份变化；没有对新窗口执行操作。",
        "window_switch_result_unknown": "切换结果未知；请检查当前桌面状态。",
        "window_target_binding_failed": "授权目标无法与窗口选择对应；没有切换窗口。",
        "windows_only": "Windows 窗口接口不可用。",
    }
    if result.restored and not result.foreground_confirmed:
        return "已尝试恢复最小化窗口，但 Windows 未确认前台切换。"
    return safe_categories.get(result.category, "窗口切换未成功；结果已记录。")


def _is_scheduling_wait(exc: BaseException) -> bool:
    from .coordination import SchedulingWait
    return isinstance(exc, SchedulingWait)
