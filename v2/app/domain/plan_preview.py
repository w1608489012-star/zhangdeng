"""V2 adapter for the V1 persisted workspace-plan preview lifecycle.

Generating a plan writes task, run, item, and permission-audit records. This
adapter deliberately exposes only a small, path-free display DTO and the V1
pre-execution cancellation path. It never approves or executes a plan.
"""

from __future__ import annotations

from dataclasses import dataclass
import threading
from typing import Any

from domain.workspace_core import WorkspaceEditor, WorkspaceRepository


_SAFE_CATEGORIES = {"preflight_blocked"}
_SAFE_TARGET_TYPES = {"application", "directory"}
_TERMINAL_ITEM_STATES = {"blocked", "not_attempted"}


@dataclass(frozen=True)
class PlanItemView:
    order: int
    target_type: str
    display_name: str
    state: str
    result_category: str
    status_text: str

    def to_dict(self) -> dict[str, object]:
        return {
            "order": self.order,
            "target_type": self.target_type,
            "display_name": self.display_name,
            "state": self.state,
            "result_category": self.result_category,
            "status_text": self.status_text,
        }


@dataclass(frozen=True)
class PlanPreviewView:
    lifecycle: str
    workspace_id_short: str
    workspace_name: str
    workspace_version: int
    device_state: str
    has_device_warning: bool
    draft_excluded: bool
    stale: bool
    items: tuple[PlanItemView, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "lifecycle": self.lifecycle,
            "workspace_id_short": self.workspace_id_short,
            "workspace_name": self.workspace_name,
            "workspace_version": self.workspace_version,
            "device_state": self.device_state,
            "has_device_warning": self.has_device_warning,
            "draft_excluded": self.draft_excluded,
            "stale": self.stale,
            "items": [item.to_dict() for item in self.items],
        }


@dataclass(frozen=True)
class _RecordIds:
    task_ids: frozenset[str]
    run_ids: frozenset[str]
    audit_ids: frozenset[int]


class PlanPreviewAdapter:
    """Own one V1 plan preview and its verified cancel/unknown state."""

    def __init__(
        self,
        workspace_service: Any,
        repository: WorkspaceRepository,
        editor: WorkspaceEditor,
    ) -> None:
        if workspace_service.store is not repository.store:
            raise ValueError("PlanPreviewAdapter and WorkspaceRepository must share LocalStore")
        if getattr(repository.workspace_service, "tasks", None) is not workspace_service.tasks:
            raise ValueError("PlanPreviewAdapter and WorkspaceRepository must share TaskService")
        if editor.repository is not repository:
            raise ValueError("PlanPreviewAdapter and WorkspaceEditor must share WorkspaceRepository")
        self.workspace_service = workspace_service
        self.repository = repository
        self.editor = editor
        self.store = workspace_service.store
        self._owner_thread = threading.get_ident()
        self._preview = None
        self._partial_ids: tuple[str, str] | None = None
        self._partial_summary = ""
        self._state = "idle"
        self._locked = False
        self._stale = False
        self._cancel_attempted = False
        self._draft_excluded = False
        self._verified_items: tuple[PlanItemView, ...] | None = None
        self._owner_workspace_id: str | None = None
        self._status = "请先显式生成启动前计划；生成会写入隔离 SQLite。"

    def _assert_owner_thread(self) -> None:
        if threading.get_ident() != self._owner_thread:
            raise RuntimeError("工作空间计划和 SQLite 仅能由创建它的界面线程访问。")

    @property
    def status(self) -> str:
        return self._status

    @property
    def lifecycle(self) -> str:
        return self._state

    @property
    def has_preview(self) -> bool:
        return self._preview is not None

    @property
    def owner_workspace_id(self) -> str | None:
        """Internal stable workspace ID owning the current in-memory plan state."""
        return self._owner_workspace_id

    @property
    def belongs_to_selected_workspace(self) -> bool:
        """Whether this preview state belongs to the editor's full selected ID."""
        owner_id = self._owner_workspace_id
        selected_id = self.editor.selected_workspace_id
        if not owner_id or owner_id != selected_id:
            return False
        if self._preview is not None and self._preview.workspace_id != owner_id:
            return False
        return self._preview is not None or self._partial_ids is not None

    @property
    def has_unresolved_plan(self) -> bool:
        return self._state in {
            "awaiting_authorization", "stale", "unknown",
            "execution_running", "execution_unknown",
        }

    @property
    def can_generate(self) -> bool:
        return not self._locked and self._state not in {
            "awaiting_authorization", "unknown", "stale",
            "execution_running", "execution_unknown",
        }

    @property
    def can_cancel(self) -> bool:
        return (
            self._preview is not None
            and not self._cancel_attempted
            and self._state in {"awaiting_authorization", "stale", "unknown"}
        )

    @property
    def can_recheck(self) -> bool:
        return (self._state in {"awaiting_authorization", "stale", "unknown"}
                and (self._preview is not None or self._partial_ids is not None))

    @property
    def view(self) -> PlanPreviewView | None:
        if self._preview is None:
            return None
        preview = self._preview
        if self._verified_items is not None:
            items = self._verified_items
        else:
            items = tuple(self._view_item(item) for item in preview.items)
        return PlanPreviewView(
            lifecycle=self._state,
            workspace_id_short=_safe_short_id(preview.workspace_id),
            workspace_name=_safe_label(preview.workspace_name),
            workspace_version=int(preview.workspace_version),
            device_state=_safe_device_state(preview.device_state),
            has_device_warning=bool(preview.device_warning),
            draft_excluded=self._draft_excluded,
            stale=self._stale,
            items=items,
        )

    def generate(self) -> PlanPreviewView | None:
        """Explicitly call V1 prepare_launch once for the saved editor version."""
        self._assert_owner_thread()
        if self._state in {"awaiting_authorization", "stale"} and self._preview is not None:
            self._status = "已有未结束计划；不会重复写入任务或运行记录。请取消或复核现有计划。"
            return self.view
        if self._locked or self._state == "unknown":
            self._status = "UNKNOWN / 需核查；计划状态未解决，已封锁新的预览。"
            return self.view

        saved = self.editor.saved
        workspace_id = self.editor.selected_workspace_id
        if saved is None or not workspace_id:
            self._status = "没有已选中的已保存工作空间；未生成计划。"
            return None
        self._owner_workspace_id = workspace_id
        if self.editor.stale:
            self._status = "工作空间版本已标记冲突；请先重新读取并核对，未生成计划。"
            return None
        if saved.workspace_id != workspace_id:
            self._status = "所选 ID 与编辑器快照不一致；未生成计划。"
            return None
        try:
            current = self.repository.get_workspace(workspace_id)
        except Exception:
            self._status = "当前工作空间无法复核；未生成计划。"
            return None
        if current is None:
            self._status = "工作空间已删除；未生成计划。"
            return None
        if not current.enabled:
            self._status = "工作空间已停用；未生成计划。"
            return None
        if current.version != self.editor.version or current.version != saved.version:
            self._status = "已保存版本与数据库当前版本不一致；请重新读取后再预览。"
            return None
        if current != saved:
            self._status = "工作空间或目标状态已变化；请重新读取后再预览。"
            return None
        if not current.items:
            self._status = "工作空间没有登记目标；未生成计划。"
            return None

        try:
            before = self._capture_record_ids()
        except Exception:
            self._locked = True
            self._state = "unknown"
            self._status = "无法取得计划记录基线；为避免重复副作用，已封锁预览。"
            return None

        try:
            preview = self.workspace_service.prepare_launch(
                workspace_id, expected_version=self.editor.version,
            )
        except Exception as exc:
            self._handle_prepare_failure(before, exc)
            return None

        self._preview = preview
        self._partial_ids = None
        self._state = "awaiting_authorization"
        self._locked = False
        self._stale = False
        self._cancel_attempted = False
        self._verified_items = None
        self._draft_excluded = self.editor.dirty
        if not self._matches_created_records(preview):
            self._state = "unknown"
            self._locked = True
            self._status = "UNKNOWN / 需核查；V1 已返回预览，但 task/run/item/audit 状态未能完整核实。"
            return self.view

        self._status = (
            f"V1 已持久化生成 v{preview.workspace_version} 计划："
            f"{len(preview.items)} 项、task/run/权限审计待处理；未授权、未执行。"
        )
        if self._draft_excluded:
            self._status += " 未保存草稿不在计划中。"
        if preview.device_warning:
            self._status += " V1 设备状态有提示；原始详情不向界面暴露。"
        return self.view

    def cancel(self) -> bool:
        """Invoke V1 WorkspaceService.cancel once, then verify both records/items/audit."""
        self._assert_owner_thread()
        if self._state == "cancelled":
            self._status = "上次计划已核验取消；不会再次调用 V1 取消接口。"
            return False
        if self._preview is None:
            self._status = "没有可取消的已返回计划；如存在部分写入，请复核 UNKNOWN 状态。"
            return False
        if self._cancel_attempted:
            self._status = "取消结果仍为 UNKNOWN / 需核查；不会自动重试或复用旧 run_id。"
            return False

        preview = self._preview
        try:
            task = self.store.get_task(preview.task_id)
            run = self.store.workspace_run(preview.run_id)
        except Exception:
            return self._mark_unknown("取消前 task/run 无法读取，未调用取消接口。")
        if task is None or run is None:
            return self._mark_unknown("取消前 task/run 记录不完整，未调用取消接口。")
        if task["status"] == "cancelled" and run["state"] == "cancelled":
            return self._verify_cancelled_preview("已有记录显示取消；正在只读核验。")
        if task["status"] != "awaiting_authorization" or run["state"] != "awaiting_authorization":
            return self._mark_unknown("取消前 task/run 并非都处于待授权预览状态，未调用取消接口。")

        self._cancel_attempted = True
        cancel_error = False
        try:
            self.workspace_service.cancel(preview.run_id)
        except Exception:
            cancel_error = True
        return self._verify_cancelled_preview(
            "V1 取消接口返回异常；正在核对持久化结果。" if cancel_error else "正在核对 V1 取消结果。",
            cancel_error=cancel_error,
        )

    def recheck(self) -> bool:
        """Read-only check of pending plan records, saved version and V1 preflight state."""
        self._assert_owner_thread()
        if self._partial_ids is not None and self._preview is None:
            task_id, run_id = self._partial_ids
            if self._verify_cancelled_ids(task_id, run_id, expected_item_count=None):
                self._state = "partial_cancelled"
                self._locked = False
                self._status = (
                    "生成调用曾部分写入数据库；task/run、逐项终态与取消审计现已核实。"
                    "记录保留；如需重试，请再次显式生成新计划。"
                )
                return True
            self._state = "unknown"
            self._locked = True
            detail = self._partial_summary or "部分 task/run/item/audit 记录"
            self._status = f"UNKNOWN / 需核查；{detail}仍未能确认为安全终态。未重试取消。"
            return False

        if self._preview is None:
            self._status = "当前没有待复核计划。"
            return False
        if self._cancel_attempted:
            return self._verify_cancelled_preview("只读复核取消状态；不会再次调用取消接口。")
        if self._state == "cancelled":
            self._status = "计划已核验取消；旧 run_id/task_id 不会重用。"
            return True
        if not self._matches_created_records(self._preview):
            self._locked = True
            self._state = "unknown"
            self._status = "UNKNOWN / 需核查；task/run/item/audit 记录已不一致。未授权、未执行。"
            return False

        try:
            current = self.repository.get_workspace(self._preview.workspace_id)
        except Exception:
            current = None
        stale = (
            current is None
            or not current.enabled
            or current.version != self._preview.workspace_version
            or current.workspace_id != self._preview.workspace_id
            or tuple((x.target_type, x.target_id) for x in current.items)
            != tuple((x.target_type, x.target_id) for x in self._preview.items)
        )
        if not stale:
            for item in self._preview.items:
                try:
                    self._check_target(item.target_type, item.target_id)
                    current_state = "ready"
                except Exception:
                    current_state = "blocked"
                if current_state != item.state:
                    stale = True
                    break
        self._stale = stale
        self._state = "stale" if stale else "awaiting_authorization"
        self._status = (
            "当前计划可能过期：配置版本、目标状态或权限与预览时不同。取消旧计划后再重新检查。"
            if stale
            else "只读复核完成：task/run 仍待授权，配置版本与逐项 V1 预检状态未见变化；本批不授权、不执行。"
        )
        return not stale

    def leave_page(self) -> None:
        """Best-effort one-time cancellation when the workspace page is left."""
        self._assert_owner_thread()
        if (
            self._preview is not None
            and self._state in {"awaiting_authorization", "stale", "unknown"}
            and not self._cancel_attempted
        ):
            self.cancel()

    def shutdown(self) -> None:
        """Best effort on normal application shutdown; unknown states are not retried."""
        self.leave_page()

    def clear_terminal_view_for_workspace_switch(self, workspace_id: str) -> bool:
        """Drop only a safely terminal in-memory view; persisted history remains intact."""
        self._assert_owner_thread()
        if (
            not workspace_id
            or self._owner_workspace_id != workspace_id
            or self._state not in {
                "cancelled", "partial_cancelled", "failed",
                "execution_completed", "execution_partial_success",
                "execution_failed", "execution_cancelled",
            }
        ):
            return False
        self._preview = None
        self._partial_ids = None
        self._partial_summary = ""
        self._owner_workspace_id = None
        self._state = "idle"
        self._locked = False
        self._stale = False
        self._cancel_attempted = False
        self._draft_excluded = False
        self._verified_items = None
        self._status = "当前工作空间尚无启动前计划。"
        return True

    def set_execution_lifecycle(self, state: str, status: str) -> None:
        """Attach a controlled execution result to the exact persisted preview."""
        self._assert_owner_thread()
        allowed = {
            "execution_running", "execution_completed", "execution_partial_success",
            "execution_failed", "execution_cancelled", "execution_unknown",
        }
        if state not in allowed or self._preview is None:
            raise ValueError("执行生命周期与当前计划不匹配")
        if self._state not in {
            "awaiting_authorization", "stale", "execution_running", "execution_unknown",
        }:
            raise ValueError("当前计划不允许进入该执行状态")
        self._state = state
        self._locked = state in {"execution_running", "execution_unknown"}
        self._status = status

    def _check_target(self, target_type: str, target_id: int) -> None:
        if target_type == "application":
            self.workspace_service.tasks.permissions.check_application_launch("app.launch", target_id)
        elif target_type == "directory":
            self.workspace_service.tasks.permissions.check_file_directory(
                "filesystem.open_directory", target_id, "filesystem.open_directory",
            )
        else:
            raise ValueError("unknown target type")

    def _capture_record_ids(self) -> _RecordIds:
        tasks = self.store.list_tasks(limit=100000)
        runs = self.store.workspace_runs(limit=100000)
        audits = self.store.permission_audit(limit=100000)
        return _RecordIds(
            frozenset(str(row["task_id"]) for row in tasks),
            frozenset(str(row["run_id"]) for row in runs),
            frozenset(int(row["id"]) for row in audits),
        )

    def _handle_prepare_failure(self, before: _RecordIds, error: Exception) -> None:
        try:
            after = self._capture_record_ids()
            tasks = [
                row for row in self.store.list_tasks(limit=100000)
                if str(row["task_id"]) not in before.task_ids
                and str(row["skill_id"]) == "workspace.launch"
            ]
            runs = [
                row for row in self.store.workspace_runs(limit=100000)
                if str(row["run_id"]) not in before.run_ids
            ]
            new_audit_count = sum(1 for row in self.store.permission_audit(limit=100000)
                                  if int(row["id"]) not in before.audit_ids)
        except Exception:
            self._locked = True
            self._state = "unknown"
            self._status = "UNKNOWN / 需核查；V1 生成调用失败且 task/run/audit 残留无法完整读取，已封锁重试。"
            return

        if not tasks and not runs and new_audit_count == 0:
            self._state = "failed"
            self._status = _safe_prepare_error(error) + " 核查未发现新增 task/run/audit 记录。"
            return

        if len(tasks) == 1 and len(runs) == 1 and str(runs[0]["task_id"]) == str(tasks[0]["task_id"]):
            task_id, run_id = str(tasks[0]["task_id"]), str(runs[0]["run_id"])
            self._partial_ids = (task_id, run_id)
            self._partial_summary = (
                f"发现 {len(tasks)} 个 task、{len(runs)} 个 run、{new_audit_count} 条审计记录；"
            )
            task, run = self.store.get_task(task_id), self.store.workspace_run(run_id)
            if (task is not None and run is not None
                    and task["status"] == "awaiting_authorization"
                    and run["state"] == "awaiting_authorization"):
                self._cancel_attempted = True
                try:
                    self.workspace_service.cancel(run_id)
                except Exception:
                    pass
                if self._verify_cancelled_ids(task_id, run_id, expected_item_count=None):
                    self._locked = False
                    self._state = "partial_cancelled"
                    self._status = (
                        "V1 生成调用失败但已部分写入 task/run；已调用 V1 取消并核验任务、运行、逐项状态和取消审计。"
                        "原记录保留；没有执行。"
                    )
                    return

        self._locked = True
        self._state = "unknown"
        if not self._partial_summary:
            self._partial_summary = (
                f"发现 {len(tasks)} 个 task、{len(runs)} 个 run、{new_audit_count} 条审计记录；"
            )
        self._status = (
            "UNKNOWN / 需核查；V1 生成调用失败后 " + self._partial_summary
            + "未声称无副作用；已封锁继续生成。"
        )

    def _matches_created_records(self, preview: Any) -> bool:
        try:
            task = self.store.get_task(str(preview.task_id))
            run = self.store.workspace_run(str(preview.run_id))
            items = self.store.workspace_run_items(str(preview.run_id))
            audits = self.store.permission_audit(limit=100000)
        except Exception:
            return False
        if (task is None or run is None
                or str(task["task_id"]) != str(preview.task_id)
                or str(task["skill_id"]) != "workspace.launch"
                or str(task["status"]) != "awaiting_authorization"
                or str(run["run_id"]) != str(preview.run_id)
                or str(run["task_id"]) != str(preview.task_id)
                or str(run["workspace_id"]) != str(preview.workspace_id)
                or int(run["workspace_version"]) != int(preview.workspace_version)
                or str(run["state"]) != "awaiting_authorization"
                or run["confirmed_at_utc"] is not None
                or run["started_at_utc"] is not None
                or len(items) != len(preview.items)):
            return False
        for index, (row, item) in enumerate(zip(items, preview.items)):
            if (int(row["item_index"]) != index
                    or int(item.item_index) != index
                    or str(row["target_type"]) != str(item.target_type)
                    or int(row["target_id"]) != int(item.target_id)
                    or str(row["state"]) != str(item.state)):
                return False
        return any(
            str(row["task_id"]) == str(preview.task_id)
            and row["action"] == "workspace_preview"
            and row["decision"] == "awaiting_user_confirmation"
            for row in audits
        )

    def _verify_cancelled_preview(self, prefix: str, *, cancel_error: bool = False) -> bool:
        preview = self._preview
        if preview is None:
            return self._mark_unknown("当前预览对象缺失，取消状态无法核验。")
        verified = self._verify_cancelled_ids(
            str(preview.task_id), str(preview.run_id), expected_item_count=len(preview.items),
        )
        if not verified:
            return self._mark_unknown(prefix + " task/run/item/audit 未能全部核验为安全取消。")
        try:
            rows = self.store.workspace_run_items(str(preview.run_id))
        except Exception:
            return self._mark_unknown("task/run 显示取消，但逐项终态复读失败。")
        self._verified_items = tuple(self._view_item_from_row(row) for row in rows)
        self._state = "cancelled"
        self._stale = False
        self._locked = False
        counts: dict[str, int] = {}
        for row in rows:
            state = str(row["state"])
            counts[state] = counts.get(state, 0) + 1
        self._status = (
            "V1 已核验取消：task/run 均 cancelled，逐项终态与 workspace_cancel 拒绝审计匹配；"
            f"项目状态 {self._counts_text(counts)}。没有执行。"
        )
        if cancel_error:
            self._status += " 取消接口曾返回异常，但持久化结果已核验。"
        return True

    def _verify_cancelled_ids(
        self, task_id: str, run_id: str, *, expected_item_count: int | None,
    ) -> bool:
        try:
            task = self.store.get_task(task_id)
            run = self.store.workspace_run(run_id)
            items = self.store.workspace_run_items(run_id)
            audits = self.store.permission_audit(limit=100000)
        except Exception:
            return False
        if (task is None or run is None
                or str(task["task_id"]) != task_id
                or str(run["run_id"]) != run_id
                or str(run["task_id"]) != task_id
                or str(task["status"]) != "cancelled"
                or str(run["state"]) != "cancelled"
                or not bool(run["cancellation_requested"])
                or run["ended_at_utc"] is None
                or run["confirmed_at_utc"] is not None
                or run["started_at_utc"] is not None
                or task["execution_attempted_at_utc"] is not None
                or not items
                or (expected_item_count is not None and len(items) != expected_item_count)):
            return False
        if any(
            str(row["state"]) not in _TERMINAL_ITEM_STATES
            or row["child_task_id"] is not None
            or bool(row["request_submitted"])
            or bool(row["process_confirmed_running"])
            for row in items
        ):
            return False
        return any(
            str(row["task_id"]) == task_id
            and row["action"] == "workspace_cancel"
            and row["decision"] == "denied"
            for row in audits
        )

    def _mark_unknown(self, detail: str) -> bool:
        self._state = "unknown"
        self._locked = True
        self._status = "UNKNOWN / 需核查；" + detail + "不会授权、执行或静默重试。"
        return False

    @staticmethod
    def _counts_text(counts: dict[str, int]) -> str:
        labels = {"not_attempted": "未执行", "blocked": "预检受限"}
        return "、".join(f"{labels.get(key, '需核查')} {value} 项" for key, value in sorted(counts.items()))

    @staticmethod
    def _view_item(item: Any) -> PlanItemView:
        state = str(item.state) if str(item.state) in {"ready", "blocked", "not_attempted"} else "unknown"
        category = str(item.result_category) if item.result_category in _SAFE_CATEGORIES else ""
        if state == "ready":
            status = "V1 预检 ready；不代表已授权或已执行。"
        elif state == "blocked":
            status = f"V1 预检 blocked：{_safe_block_reason(item.result_detail)}；原始错误细节已隐藏。"
        elif state == "not_attempted":
            status = "计划已取消；该项未执行。"
        else:
            status = "UNKNOWN / 需核查。"
        return PlanItemView(
            order=int(item.item_index) + 1,
            target_type=str(item.target_type) if str(item.target_type) in _SAFE_TARGET_TYPES else "unknown",
            display_name=_safe_label(item.display_name),
            state=state,
            result_category=category,
            status_text=status,
        )

    @staticmethod
    def _view_item_from_row(row: Any) -> PlanItemView:
        state = str(row["state"])
        if state == "blocked":
            status = f"V1 预检 blocked：{_safe_block_reason(row['result_detail'])}；原始错误细节已隐藏。"
        elif state == "not_attempted":
            status = "计划已取消；该项未执行。"
        else:
            status = "UNKNOWN / 需核查。"
        category = str(row["result_category"] or "")
        return PlanItemView(
            order=int(row["item_index"]) + 1,
            target_type=str(row["target_type"]) if str(row["target_type"]) in _SAFE_TARGET_TYPES else "unknown",
            display_name=_safe_label(row["display_name"]),
            state=state if state in _TERMINAL_ITEM_STATES else "unknown",
            result_category=category if category in _SAFE_CATEGORIES else "",
            status_text=status,
        )


def _safe_label(value: object) -> str:
    text = str(value or "未命名目标").strip()
    if "/" in text or "\\" in text:
        text = text.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1]
    return text[:120] or "未命名目标"


def _safe_short_id(value: object) -> str:
    return str(value or "")[:8]


def _safe_device_state(value: object) -> str:
    state = str(value or "unknown")
    return state if state in {"normal", "severe", "unknown"} else "unknown"


def _safe_block_reason(value: object) -> str:
    """Map V1's internal error detail to path-free categories, never echo it."""
    detail = str(value or "")
    if "停用" in detail:
        return "目标已停用"
    if "授权" in detail or "权限" in detail:
        return "目标授权或权限预检未通过"
    if "指纹" in detail or "发生变化" in detail or "实际路径" in detail:
        return "登记目标状态与当前文件状态不一致"
    if "不存在" in detail or "缺失" in detail:
        return "登记目标不存在或不可用"
    return "V1 预检未通过"


def _safe_prepare_error(error: Exception) -> str:
    message = str(error)
    if "没有可执行项目" in message:
        return "V1 拒绝空目标工作空间，未生成预览。"
    if "不存在或已停用" in message:
        return "V1 拒绝已删除或停用的工作空间，未生成预览。"
    if "版本" in message or "变化" in message:
        return "V1 发现工作空间版本或状态变化，未完成预览。"
    return "V1 预检未能完成；原始错误细节已隐藏。"
