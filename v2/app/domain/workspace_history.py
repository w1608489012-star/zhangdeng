"""Read-only, evidence-consistent history for V1 workspace runs.

This adapter deliberately exposes no task mutation, authorization, cancellation,
or execution interface. It reads only records belonging to the currently selected
workspace and returns path-free allowlisted view objects.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
import threading
from typing import Any


_MAX_RUNS = 20
_MAX_AUDITS = 20
_AUDIT_SQL = """
    SELECT id, skill_id, permission, action, decision, occurred_at_utc
      FROM permission_audit
     WHERE task_id = ?
     ORDER BY id ASC
     LIMIT ?
"""
_RUN_STATES = {
    "awaiting_authorization", "pending", "running", "completed",
    "partial_failure", "failed", "cancelled",
}
_TASK_STATES = {
    "pending", "awaiting_authorization", "running", "completed",
    "failed", "cancelled", "deferred",
}
_ITEM_STATES = {
    "ready", "blocked", "running", "completed", "failed",
    "not_attempted", "cancelled", "unknown",
}
_TARGET_TYPES = {"application", "directory"}
_RUN_TASK_STATE = {
    "awaiting_authorization": "awaiting_authorization",
    "pending": "pending",
    "running": "running",
    "completed": "completed",
    "partial_failure": "failed",
    "failed": "failed",
    "cancelled": "cancelled",
}
_EVENT_LABELS = {
    "task_created": ("task_created", "创建了任务记录（尚未授权或执行）"),
    "workspace_plan_previewed": ("preview_created", "生成了启动前预览（未授权）"),
    "workspace_plan_approved": ("authorization_granted", "用户已确认计划；各目标仍须通过独立执行关口"),
    "local_operation_claimed": ("execution_claimed", "V1 执行关口已一次性领取任务"),
    "local_operation_execution_denied": ("execution_denied", "V1 执行关口拒绝了任务"),
    "workspace_preview_stale": ("preview_rejected", "预览提交时工作空间已变化"),
    "workspace_authorization_failed": ("authorization_recheck_failed", "确认时权限或版本复核未通过"),
    "workspace_run_finished": ("workspace_run_finished", "V1 工作空间执行链已结束"),
    "workspace_run_cancelled": ("workspace_run_cancelled", "V1 工作空间执行链已取消"),
    "workspace_worker_failed": ("workspace_worker_failed", "V1 工作空间执行线程报告失败"),
    "workspace_cancelled_before_execution": (
        "cancelled_before_execution", "记录了预执行取消",
    ),
    "workspace_started": ("workspace_started", "记录为运行中"),
    "workspace_completed": ("workspace_completed", "记录为完成"),
    "workspace_failed": ("workspace_failed", "记录为失败"),
    "workspace_cancel_requested": ("cancel_requested", "记录了取消请求"),
}


@dataclass(frozen=True)
class HistoryRunView:
    index: int
    run_id_short: str
    task_id_short: str
    workspace_version: int
    created_at: str
    run_state: str
    task_state: str
    consistency: str
    status_text: str

    def to_dict(self) -> dict[str, object]:
        return {
            "index": self.index,
            "run_id_short": self.run_id_short,
            "task_id_short": self.task_id_short,
            "workspace_version": self.workspace_version,
            "created_at": self.created_at,
            "run_state": self.run_state,
            "task_state": self.task_state,
            "consistency": self.consistency,
            "status_text": self.status_text,
        }


@dataclass(frozen=True)
class HistoryItemView:
    order: int
    target_type: str
    display_name: str
    state: str
    status_text: str

    def to_dict(self) -> dict[str, object]:
        return {
            "order": self.order,
            "target_type": self.target_type,
            "display_name": self.display_name,
            "state": self.state,
            "status_text": self.status_text,
        }


@dataclass(frozen=True)
class HistoryEventView:
    kind: str
    occurred_at: str
    label: str
    status: str

    def to_dict(self) -> dict[str, object]:
        return {
            "kind": self.kind,
            "occurred_at": self.occurred_at,
            "label": self.label,
            "status": self.status,
        }


@dataclass(frozen=True)
class HistoryAuditView:
    kind: str
    occurred_at: str
    label: str

    def to_dict(self) -> dict[str, object]:
        return {"kind": self.kind, "occurred_at": self.occurred_at, "label": self.label}


@dataclass(frozen=True)
class HistoryDetailView:
    consistency: str
    status_text: str
    run_id_short: str
    task_id_short: str
    workspace_version: int
    created_at: str
    ended_at: str
    run_state: str
    task_state: str
    cancellation_verified: bool
    items: tuple[HistoryItemView, ...]
    events: tuple[HistoryEventView, ...]
    audits: tuple[HistoryAuditView, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "consistency": self.consistency,
            "status_text": self.status_text,
            "run_id_short": self.run_id_short,
            "task_id_short": self.task_id_short,
            "workspace_version": self.workspace_version,
            "created_at": self.created_at,
            "ended_at": self.ended_at,
            "run_state": self.run_state,
            "task_state": self.task_state,
            "cancellation_verified": self.cancellation_verified,
            "items": [item.to_dict() for item in self.items],
            "events": [event.to_dict() for event in self.events],
            "audits": [audit.to_dict() for audit in self.audits],
        }


class WorkspaceHistoryAdapter:
    """Read a bounded history for one workspace without altering LocalStore."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._owner_thread = threading.get_ident()
        self._workspace_id = ""
        self._entries: list[dict[str, Any]] = []
        self._runs: tuple[HistoryRunView, ...] = ()
        self._selected_run_id: str | None = None
        self._detail_run_id: str | None = None
        self._detail: HistoryDetailView | None = None
        self._status = "请先选择工作空间查看历史。"

    @property
    def workspace_id(self) -> str:
        return self._workspace_id

    @property
    def runs(self) -> tuple[HistoryRunView, ...]:
        return self._runs

    @property
    def detail(self) -> HistoryDetailView | None:
        return self._detail

    @property
    def has_selection(self) -> bool:
        return self._detail is not None

    @property
    def detail_is_latest_for_current_workspace(self) -> bool:
        """Whether the loaded detail belongs to this workspace's latest full run ID."""
        if (
            not self._workspace_id
            or self._detail is None
            or self._detail_run_id is None
            or self._selected_run_id is None
            or not self._entries
        ):
            return False
        latest = self._entries[0]
        latest_run_id = str(latest.get("run_id") or "")
        latest_workspace_id = str(latest.get("run", {}).get("workspace_id") or "")
        return bool(
            latest_run_id
            and latest_run_id == self._detail_run_id
            and latest_run_id == self._selected_run_id
            and latest_workspace_id == self._workspace_id
        )

    @property
    def status(self) -> str:
        return self._status

    def set_workspace_id(self, workspace_id: str | None) -> bool:
        self._assert_owner_thread()
        value = str(workspace_id or "").strip()
        if value == self._workspace_id:
            return False
        self._workspace_id = value
        self._selected_run_id = None
        self._detail_run_id = None
        self._detail = None
        return self.refresh()

    def refresh(self, expected_workspace_id: str | None = None) -> bool:
        """Reload at most 20 runs for the current workspace; SELECT-only."""
        self._assert_owner_thread()
        if expected_workspace_id is not None and str(expected_workspace_id) != self._workspace_id:
            self._workspace_id = str(expected_workspace_id or "").strip()
            self._selected_run_id = None
            self._detail_run_id = None
            self._detail = None
        previous_id = self._selected_run_id
        self._selected_run_id = None
        self._detail_run_id = None
        self._detail = None
        self._entries = []
        self._runs = ()
        if not self._workspace_id:
            self._status = "请先选择工作空间查看历史。"
            return True
        try:
            rows = self.store.workspace_runs(self._workspace_id, limit=_MAX_RUNS)
            entries: list[dict[str, Any]] = []
            views: list[HistoryRunView] = []
            for index, row in enumerate(rows):
                run = dict(row)
                run_id = str(run.get("run_id") or "")
                task_id = str(run.get("task_id") or "")
                task = self.store.get_task(task_id) if task_id else None
                events = self.store.task_events(task_id) if task_id else []
                entry = {"run": run, "run_id": run_id, "task_id": task_id}
                entries.append(entry)
                view = self._build_run_view(index, run, task, events)
                views.append(view)
            self._entries = entries
            self._runs = tuple(views)
            if not views:
                self._status = "当前工作空间没有任务记录。"
            elif any(view.consistency == "unknown" for view in views):
                self._status = f"已读取 {len(views)} 条当前工作空间记录；部分记录需核查。"
            else:
                self._status = f"已读取当前工作空间最近 {len(views)} 条记录；详情中的审计证据待核对。"
            if previous_id:
                index = next(
                    (i for i, entry in enumerate(entries) if entry["run_id"] == previous_id),
                    None,
                )
                if index is not None:
                    self.select_run(index)
            return True
        except Exception:
            self._entries = []
            self._runs = ()
            self._detail = None
            self._selected_run_id = None
            self._detail_run_id = None
            self._status = "历史读取失败；记录状态需核查。"
            return False

    def select_run(self, index: int, expected_workspace_id: str | None = None) -> bool:
        """Select by current list position; full run/task IDs remain Python-only."""
        self._assert_owner_thread()
        self._detail_run_id = None
        self._detail = None
        if expected_workspace_id is not None and str(expected_workspace_id) != self._workspace_id:
            self._selected_run_id = None
            self._status = "当前工作空间已变化；拒绝显示旧来源的历史记录。"
            return False
        if type(index) is not int or index < 0 or index >= len(self._entries):
            self._selected_run_id = None
            self._detail_run_id = None
            self._status = "所选历史记录已变化或不属于当前工作空间；需核查。"
            return False
        entry = self._entries[index]
        run_id = entry["run_id"]
        task_id = entry["task_id"]
        if not run_id or not task_id or str(entry["run"].get("workspace_id")) != self._workspace_id:
            self._selected_run_id = None
            self._detail_run_id = None
            self._status = "历史记录与当前工作空间不匹配；需核查。"
            return False
        try:
            before_changes = int(self.store.connection.total_changes)
            run_row = self.store.workspace_run(run_id)
            task_row = self.store.get_task(task_id)
            linked_run = self.store.workspace_run_by_task(task_id)
            items = self.store.workspace_run_items(run_id)
            events = self.store.task_events(task_id)
            audits, audit_complete = self._read_task_audits(task_id)
            after_changes = int(self.store.connection.total_changes)
        except Exception:
            self._selected_run_id = run_id
            self._detail = self._unknown_detail(entry["run"], entry.get("task"), "记录读取不完整；需核查。")
            self._status = self._detail.status_text
            return False
        if before_changes != after_changes:
            self._selected_run_id = run_id
            self._detail = self._unknown_detail(
                entry["run"], task_row, "读取期间数据库发生变化；本次详情不作一致性结论。",
            )
            self._status = self._detail.status_text
            return False
        if (run_row is None or task_row is None or linked_run is None
                or str(run_row["run_id"]) != run_id
                or str(run_row["task_id"]) != task_id
                or str(linked_run["run_id"]) != run_id
                or str(run_row["workspace_id"]) != self._workspace_id):
            self._selected_run_id = run_id
            self._detail = self._unknown_detail(
                run_row or entry["run"], task_row, "task/run 关联缺失或工作空间不一致；需核查。",
            )
            self._status = self._detail.status_text
            return True
        self._selected_run_id = run_id
        self._detail_run_id = run_id
        self._detail = self._build_detail(
            run_row, task_row, items, events, audits, audit_complete,
        )
        self._status = self._detail.status_text
        return True  # Selection succeeded; consistency is reported independently.

    def _read_task_audits(self, task_id: str) -> tuple[list[dict[str, Any]], bool]:
        """Use fixed task-filtered SELECT; the global V1 list API is not task-scoped."""
        rows = self.store.connection.execute(
            _AUDIT_SQL, (task_id, _MAX_AUDITS + 1),
        ).fetchall()
        complete = len(rows) <= _MAX_AUDITS
        safe_rows = []
        for row in rows[:_MAX_AUDITS]:
            safe_rows.append({
                "id": int(row["id"]),
                "skill_id": str(row["skill_id"]),
                "permission": str(row["permission"]),
                "action": str(row["action"]),
                "decision": str(row["decision"]),
                "occurred_at_utc": row["occurred_at_utc"],
            })
        return safe_rows, complete

    def _build_run_view(self, index: int, run: dict[str, Any], task: Any, events: list[Any]) -> HistoryRunView:
        run_id = str(run.get("run_id") or "")
        task_id = str(run.get("task_id") or "")
        task_data = dict(task) if task is not None else None
        issue = self._identity_issue(run, task_data, events)
        created, time_valid = _safe_time(run.get("created_at_utc"))
        if not time_valid:
            issue = "时间格式异常，需核查。"
        run_state = str(run.get("state") or "")
        task_state = str(task_data.get("status") or "") if task_data else "missing"
        safe_run_state = run_state if run_state in _RUN_STATES else "unknown"
        safe_task_state = task_state if task_state in _TASK_STATES else "unknown"
        if issue:
            consistency = "unknown"
            status_text = issue
        elif run_state == "cancelled":
            consistency = "detail_pending"
            status_text = "记录标记已取消；逐项结果和审计尚待详情核对。"
        elif run_state == "awaiting_authorization":
            consistency = "consistent_pending"
            status_text = "等待授权（当前未获授权）；审计详情尚待核对。"
        elif run_state == "pending":
            consistency = "consistent_pending"
            status_text = "记录为待处理；本页不推断实际启动。"
        elif run_state == "running":
            consistency = "consistent_pending"
            status_text = "记录为运行中；实际过程未由本批验证。"
        elif run_state == "completed":
            consistency = "consistent_pending"
            status_text = "记录显示完成；实际效果未经本批验证。"
        elif run_state == "partial_failure":
            consistency = "consistent_pending"
            status_text = "记录为部分失败；不据此推断启动效果。"
        elif run_state == "failed":
            consistency = "consistent_pending"
            status_text = "记录为失败；详情不能证明实际启动效果。"
        else:
            consistency = "unknown"
            status_text = "运行状态未识别；需核查。"
        return HistoryRunView(
            index=index,
            run_id_short=run_id[:8] if run_id else "未知",
            task_id_short=task_id[:8] if task_id else "未知",
            workspace_version=_safe_version(run.get("workspace_version")),
            created_at=created,
            run_state=safe_run_state,
            task_state=safe_task_state,
            consistency=consistency,
            status_text=status_text,
        )

    def _identity_issue(self, run: dict[str, Any], task: dict[str, Any] | None, events: list[Any]) -> str:
        if task is None:
            return "缺少关联任务；记录需核查。"
        run_id, task_id = str(run.get("run_id") or ""), str(run.get("task_id") or "")
        if (not run_id or not task_id or str(task.get("task_id") or "") != task_id
                or str(run.get("workspace_id") or "") != self._workspace_id
                or str(task.get("skill_id") or "") != "workspace.launch"):
            return "task/run 关联或工作空间不一致；需核查。"
        run_state, task_state = str(run.get("state") or ""), str(task.get("status") or "")
        if run_state not in _RUN_STATES or task_state not in _TASK_STATES:
            return "存在未识别状态；需核查。"
        if _RUN_TASK_STATE.get(run_state) != task_state:
            return "task 与 run 状态不一致；需核查。"
        version = _safe_version(run.get("workspace_version"))
        if version < 1:
            return "工作空间版本无效；需核查。"
        created_events = [row for row in events if str(row["event_name"]) == "task_created"]
        if (len(created_events) != 1 or str(created_events[0]["status"]) != "pending"
                or created_events[0]["previous_status"] is not None
                or not _safe_time(created_events[0]["occurred_at_utc"])[1]):
            return "任务创建事件缺失或异常；需核查。"
        preview_events = [row for row in events if str(row["event_name"]) == "workspace_plan_previewed"]
        if len(preview_events) != 1:
            return "预览事件缺失或重复；需核查。"
        if str(preview_events[0]["status"]) != "awaiting_authorization":
            return "预览事件状态与运行记录不一致；需核查。"
        if not _safe_time(preview_events[0]["occurred_at_utc"])[1]:
            return "预览事件时间格式异常；需核查。"
        try:
            details = json.loads(str(preview_events[0]["details_json"]))
        except (TypeError, ValueError, json.JSONDecodeError):
            return "预览事件记录内容异常；需核查。"
        if (not isinstance(details, dict)
                or str(details.get("workspace_id") or "") != str(run.get("workspace_id") or "")
                or _safe_version(details.get("workspace_version")) != version
                or type(details.get("item_count")) is not int
                or details.get("item_count", 0) < 1):
            return "预览事件与工作空间版本不一致；需核查。"
        for stamp in (
            run.get("created_at_utc"), run.get("confirmed_at_utc"),
            run.get("started_at_utc"), run.get("ended_at_utc"),
            task.get("created_at_utc"), task.get("started_at_utc"),
            task.get("ended_at_utc"),
        ):
            if stamp is not None and not _safe_time(stamp)[1]:
                return "时间格式异常，需核查。"
        state_time_issue = _state_time_issue(run, task)
        if state_time_issue:
            return state_time_issue
        return ""

    def _build_detail(
        self,
        run_row: Any,
        task_row: Any,
        item_rows: list[Any],
        event_rows: list[Any],
        audit_rows: list[dict[str, Any]],
        audit_complete: bool,
    ) -> HistoryDetailView:
        run, task = dict(run_row), dict(task_row)
        issue = self._identity_issue(run, task, event_rows)
        created, run_created_valid = _safe_time(run.get("created_at_utc"))
        ended, run_ended_valid = _safe_time(run.get("ended_at_utc"))
        _, task_created_valid = _safe_time(task.get("created_at_utc"))
        _, task_ended_valid = _safe_time(task.get("ended_at_utc"))
        if not run_created_valid or not task_created_valid:
            issue = "时间格式异常，需核查。"
        if run.get("ended_at_utc") and not run_ended_valid:
            issue = "结束时间格式异常，需核查。"
        if task.get("ended_at_utc") and not task_ended_valid:
            issue = "任务结束时间格式异常，需核查。"
        if bool(run.get("ended_at_utc")) != bool(task.get("ended_at_utc")):
            issue = "task/run 结束时间记录不一致；需核查。"

        expected_item_count = None
        try:
            preview_event = next(
                row for row in event_rows if str(row["event_name"]) == "workspace_plan_previewed"
            )
            preview_details = json.loads(str(preview_event["details_json"]))
            expected_item_count = int(preview_details["item_count"])
        except (StopIteration, TypeError, ValueError, KeyError, json.JSONDecodeError):
            issue = issue or "预览事件记录内容异常；需核查。"
        if expected_item_count is None or len(item_rows) != expected_item_count:
            issue = issue or "逐项计划数量与预览记录不一致；需核查。"

        items: list[HistoryItemView] = []
        for index, row in enumerate(item_rows):
            item = dict(row)
            state = str(item.get("state") or "")
            safe_state = state if state in _ITEM_STATES else "unknown"
            try:
                stored_index = int(item.get("item_index", -1))
            except (TypeError, ValueError, OverflowError):
                stored_index = -1
            if stored_index != index:
                issue = issue or "逐项记录顺序异常；需核查。"
            if str(item.get("target_type") or "") not in _TARGET_TYPES:
                issue = issue or "目标类型未识别；需核查。"
            if safe_state == "unknown":
                issue = issue or "逐项状态未识别；需核查。"
            if item.get("child_task_id") is not None:
                # Never render child task IDs; their presence means execution-linked evidence exists.
                pass
            items.append(HistoryItemView(
                order=index + 1,
                target_type=str(item.get("target_type")) if item.get("target_type") in _TARGET_TYPES else "unknown",
                display_name=_safe_label(item.get("display_name")),
                state=safe_state,
                status_text=_item_status(safe_state),
            ))

        events = tuple(_event_view(row) for row in event_rows)
        audits = tuple(_audit_view(row) for row in audit_rows)
        if not audit_complete:
            issue = issue or "审计记录数量超过安全读取上限；证据不足，需核查。"
        if any(event.kind == "unknown" for event in events):
            issue = issue or "存在未识别任务事件；需核查。"
        if any(not _safe_time(row["occurred_at_utc"])[1] for row in event_rows):
            issue = issue or "任务事件时间格式异常；需核查。"
        if any(audit.kind == "unknown" for audit in audits):
            issue = issue or "存在未识别审计记录；需核查。"
        audit_facts = _audit_facts(audit_rows)
        audit_shape_ok = bool(audit_facts["shape_ok"])
        preview_audit_count = int(audit_facts["preview"])
        cancel_audit_count = int(audit_facts["cancel"])
        if not audit_shape_ok:
            issue = issue or "审计状态未识别或互相冲突；需核查。"

        run_state, task_state = str(run.get("state") or ""), str(task.get("status") or "")
        cancellation_verified = False
        if run_state == "awaiting_authorization" and task_state == "awaiting_authorization":
            if any(item.state not in {"ready", "blocked"} for item in items):
                issue = issue or "待授权预览中存在异常逐项状态；需核查。"
            if (run.get("confirmed_at_utc") is not None
                    or run.get("started_at_utc") is not None
                    or run.get("ended_at_utc") is not None
                    or task.get("started_at_utc") is not None
                    or task.get("ended_at_utc") is not None):
                issue = issue or "待授权记录存在确认、启动或结束时间；需核查。"
            if (preview_audit_count != 1 or cancel_audit_count != 0
                    or audit_facts["confirmation"] or audit_facts["execution_gate"]
                    or audit_facts["confirmation_recheck"]):
                issue = issue or "预览审计缺失或取消审计状态不一致；需核查。"
        elif run_state == "cancelled" and task_state == "cancelled":
            cancel_events = [
                row for row in event_rows
                if str(row["event_name"]) == "workspace_cancelled_before_execution"
                and str(row["status"]) == "cancelled"
                and str(row["previous_status"]) == "awaiting_authorization"
            ]
            no_execution = (
                run.get("confirmed_at_utc") is None
                and run.get("started_at_utc") is None
                and task.get("started_at_utc") is None
                and task.get("authorization_decision") == "denied"
                and bool(run.get("cancellation_requested"))
                and bool(run.get("ended_at_utc"))
                and bool(task.get("ended_at_utc"))
                and not any(
                    row.get("child_task_id") is not None
                    or bool(row.get("request_submitted"))
                    or bool(row.get("process_confirmed_running"))
                    for row in (dict(value) for value in item_rows)
                )
                and all(item.state in {"not_attempted", "blocked"} for item in items)
                and bool(cancel_events)
                and preview_audit_count == 1
                and cancel_audit_count == 1
                and audit_facts["confirmation"] == 0
                and audit_facts["execution_gate"] == 0
                and audit_facts["confirmation_recheck"] == 0
                and audit_complete
            )
            if not no_execution:
                issue = issue or "取消记录的任务、运行、逐项或审计证据不足；需核查。"
            else:
                cancellation_verified = True
        elif run_state in _RUN_TASK_STATE and task_state == _RUN_TASK_STATE[run_state]:
            if run_state in {"pending", "running", "completed", "partial_failure", "failed"}:
                confirmed_count = int(audit_facts["confirmation"])
                claim_count = int(audit_facts["execution_gate"])
                recheck_count = int(audit_facts["confirmation_recheck"])
                if run_state == "pending":
                    valid_authorization_audits = (
                        preview_audit_count == 1 and confirmed_count == 1
                        and claim_count == 0 and recheck_count == 0
                    )
                elif run_state == "failed" and recheck_count == 1:
                    valid_authorization_audits = (
                        preview_audit_count == 1 and confirmed_count == 0
                        and claim_count == 0
                    )
                elif run_state == "failed" and int(audit_facts["execution_gate_denied"]) == 1:
                    valid_authorization_audits = (
                        preview_audit_count == 1 and confirmed_count == 1
                        and claim_count == 0 and recheck_count == 0
                    )
                else:
                    valid_authorization_audits = (
                        preview_audit_count == 1 and confirmed_count == 1
                        and claim_count == 1 and recheck_count == 0
                    )
                if not valid_authorization_audits or cancel_audit_count:
                    issue = issue or "执行授权、领取或复核审计与运行状态不一致；需核查。"
                if not _execution_events_match(run, task, event_rows):
                    issue = issue or "执行状态事件与任务、运行记录不一致；需核查。"
            if run_state == "pending" and (
                run.get("confirmed_at_utc") is None or run.get("started_at_utc") is not None
                or run.get("ended_at_utc") is not None or task.get("started_at_utc") is not None
                or task.get("ended_at_utc") is not None
            ):
                issue = issue or "待处理状态的确认/启动时间不一致；需核查。"
            if run_state == "running" and (
                not run.get("started_at_utc") or not task.get("started_at_utc")
                or run.get("ended_at_utc") is not None or task.get("ended_at_utc") is not None
            ):
                issue = issue or "运行中状态的时间记录不一致；需核查。"
            if run_state in {"completed", "failed", "partial_failure"}:
                if not run.get("ended_at_utc") or not task.get("ended_at_utc"):
                    issue = issue or "终态记录缺少结束时间；需核查。"
            if run_state in {"running", "completed", "failed", "partial_failure"}:
                if not run.get("started_at_utc") or not task.get("started_at_utc"):
                    issue = issue or "运行记录缺少启动时间；需核查。"
        else:
            issue = issue or "task 与 run 状态不一致；需核查。"

        if issue:
            consistency = "unknown"
            status_text = issue
            cancellation_verified = False
        elif cancellation_verified:
            consistency = "verified_cancelled"
            status_text = "已核验取消；task/run、逐项和预览/拒绝授权审计一致。没有执行。"
        elif run_state == "awaiting_authorization":
            consistency = "consistent_pending"
            status_text = "等待授权（当前未获授权）；预览审计已记录，计划未执行。"
        elif run_state == "cancelled":
            consistency = "consistent_cancelled_unverified"
            status_text = "记录标记已取消，但不能证明未执行；需人工核查执行证据。"
        else:
            consistency = "consistent_recorded_state"
            status_text = _run_status(run_state)
        return HistoryDetailView(
            consistency=consistency,
            status_text=status_text,
            run_id_short=str(run.get("run_id") or "")[:8] or "未知",
            task_id_short=str(task.get("task_id") or "")[:8] or "未知",
            workspace_version=_safe_version(run.get("workspace_version")),
            created_at=created,
            ended_at=ended,
            run_state=run_state if run_state in _RUN_STATES else "unknown",
            task_state=task_state if task_state in _TASK_STATES else "unknown",
            cancellation_verified=cancellation_verified,
            items=tuple(items),
            events=events,
            audits=audits,
        )

    def _unknown_detail(self, run: Any, task: Any, reason: str) -> HistoryDetailView:
        run_data = dict(run) if run is not None else {}
        task_data = dict(task) if task is not None else {}
        created, _ = _safe_time(run_data.get("created_at_utc"))
        ended, _ = _safe_time(run_data.get("ended_at_utc"))
        return HistoryDetailView(
            consistency="unknown",
            status_text=reason,
            run_id_short=str(run_data.get("run_id") or "")[:8] or "未知",
            task_id_short=str(run_data.get("task_id") or "")[:8] or "未知",
            workspace_version=_safe_version(run_data.get("workspace_version")),
            created_at=created,
            ended_at=ended,
            run_state=str(run_data.get("state")) if run_data.get("state") in _RUN_STATES else "unknown",
            task_state=str(task_data.get("status")) if task_data.get("status") in _TASK_STATES else "unknown",
            cancellation_verified=False,
            items=(),
            events=(),
            audits=(),
        )

    def _assert_owner_thread(self) -> None:
        if threading.get_ident() != self._owner_thread:
            raise RuntimeError("工作空间历史只允许在创建它的界面线程读取。")


def _state_time_issue(run: dict[str, Any], task: dict[str, Any]) -> str:
    state = str(run.get("state") or "")
    confirmed = run.get("confirmed_at_utc") is not None
    run_started = run.get("started_at_utc") is not None
    task_started = task.get("started_at_utc") is not None
    run_ended = run.get("ended_at_utc") is not None
    task_ended = task.get("ended_at_utc") is not None
    if run_ended != task_ended:
        return "task/run 结束时间记录不一致；需核查。"
    if state == "awaiting_authorization" and (confirmed or run_started or task_started or run_ended):
        return "待授权记录存在确认、启动或结束时间；需核查。"
    if state == "pending" and (not confirmed or run_started or task_started or run_ended):
        return "待处理状态的确认/启动时间不一致；需核查。"
    if state == "running" and (not run_started or not task_started or run_ended):
        return "运行中状态的时间记录不一致；需核查。"
    if state in {"completed", "failed", "partial_failure"} and (
        not run_started or not task_started or not run_ended or not task_ended
    ):
        return "终态运行记录缺少启动或结束时间；需核查。"
    if state == "cancelled" and (not run_ended or not task_ended):
        return "取消状态缺少结束时间；需核查。"
    return ""


def _safe_time(value: object) -> tuple[str, bool]:
    if not isinstance(value, str) or not value:
        return "时间格式异常", False
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            return "时间格式异常", False
        return parsed.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"), True
    except (ValueError, OverflowError):
        return "时间格式异常", False


def _safe_version(value: object) -> int:
    try:
        version = int(value)
    except (TypeError, ValueError, OverflowError):
        return 0
    return version if version >= 0 else 0


def _safe_label(value: object) -> str:
    label = str(value or "未命名目标").replace("\\", "/").strip()
    if "/" in label:
        label = label.rstrip("/").rsplit("/", 1)[-1]
    label = "".join(char for char in label if ord(char) >= 32 and ord(char) != 127)
    return label[:100] or "未命名目标"


def _item_status(state: str) -> str:
    return {
        "ready": "预检就绪；不代表已经授权或执行。",
        "blocked": "预检受限；这不是启动失败记录。",
        "running": "记录为运行中；真实过程未由本批验证。",
        "completed": "记录为完成；实际效果未经本批验证。",
        "failed": "记录为失败；不能据此确定启动效果。",
        "not_attempted": "未尝试；不是执行失败。",
        "cancelled": "记录为取消；是否已执行需结合整条记录核查。",
        "unknown": "状态未知；需核查。",
    }.get(state, "状态未知；需核查。")


def _event_view(row: Any) -> HistoryEventView:
    name = str(row["event_name"])
    kind, label = _EVENT_LABELS.get(name, ("unknown", "其他任务事件（含义未映射）"))
    occurred_at, _ = _safe_time(row["occurred_at_utc"])
    state = str(row["status"])
    safe_state = state if state in _TASK_STATES else "unknown"
    if kind == "unknown":
        label = "未识别任务事件；需核查。"
    return HistoryEventView(kind, occurred_at, label, safe_state)


def _audit_view(row: dict[str, Any]) -> HistoryAuditView:
    action, decision = str(row["action"]), str(row["decision"])
    permission_valid = (
        row.get("skill_id") == "workspace.launch"
        and row.get("permission") == "workspace.launch"
    )
    occurred_at, valid = _safe_time(row.get("occurred_at_utc"))
    if (permission_valid and action == "workspace_preview"
            and decision == "awaiting_user_confirmation"):
        kind, label = "preview_recorded", "预检计划已记录；等待用户确认（未授权）。"
    elif permission_valid and action == "workspace_cancel" and decision == "denied":
        kind, label = "authorization_denied", "预执行取消时由 V1 拒绝授权。"
    elif permission_valid and action == "workspace_user_confirmation" and decision == "approved":
        kind, label = "user_confirmation", "用户明确确认了本次工作空间计划。"
    elif permission_valid and action == "execution_gate" and decision == "approved":
        kind, label = "execution_gate_approved", "V1 执行关口已复核并一次性领取。"
    elif permission_valid and action == "execution_gate" and decision == "denied":
        kind, label = "execution_gate_denied", "V1 执行关口拒绝了本次执行。"
    elif permission_valid and action == "workspace_confirmation_recheck" and decision == "denied":
        kind, label = "confirmation_recheck_denied", "确认时的权限或版本复核拒绝了操作。"
    else:
        kind, label = "unknown", "存在未识别审计记录；需核查。"
    if not valid:
        kind, label = "unknown", "审计时间格式异常；需核查。"
    return HistoryAuditView(kind, occurred_at, label)


def _audit_facts(rows: list[dict[str, Any]]) -> dict[str, int | bool]:
    counts = {
        "shape_ok": True, "preview": 0, "cancel": 0, "confirmation": 0,
        "execution_gate": 0, "execution_gate_denied": 0,
        "confirmation_recheck": 0,
    }
    shape_ok = True
    for row in rows:
        action, decision = str(row.get("action") or ""), str(row.get("decision") or "")
        if action == "workspace_preview":
            if (decision != "awaiting_user_confirmation"
                    or row.get("skill_id") != "workspace.launch"
                    or row.get("permission") != "workspace.launch"):
                shape_ok = False
            counts["preview"] = int(counts["preview"]) + 1
        elif action == "workspace_cancel":
            if (decision != "denied"
                    or row.get("skill_id") != "workspace.launch"
                    or row.get("permission") != "workspace.launch"):
                shape_ok = False
            counts["cancel"] = int(counts["cancel"]) + 1
        elif action == "workspace_user_confirmation":
            if (decision != "approved" or row.get("skill_id") != "workspace.launch"
                    or row.get("permission") != "workspace.launch"):
                shape_ok = False
            counts["confirmation"] = int(counts["confirmation"]) + 1
        elif action == "execution_gate":
            if row.get("skill_id") != "workspace.launch" or row.get("permission") != "workspace.launch":
                shape_ok = False
            if decision == "approved":
                counts["execution_gate"] = int(counts["execution_gate"]) + 1
            elif decision == "denied":
                counts["execution_gate_denied"] = int(counts["execution_gate_denied"]) + 1
            else:
                shape_ok = False
        elif action == "workspace_confirmation_recheck":
            if (decision != "denied" or row.get("skill_id") != "workspace.launch"
                    or row.get("permission") != "workspace.launch"):
                shape_ok = False
            counts["confirmation_recheck"] = int(counts["confirmation_recheck"]) + 1
        else:
            shape_ok = False
    counts["shape_ok"] = shape_ok
    return counts


def _execution_events_match(run: dict[str, Any], task: dict[str, Any], rows: list[Any]) -> bool:
    """Check the persisted V1 transition chain without inferring external effects."""
    state = str(run.get("state") or "")
    task_state = str(task.get("status") or "")
    approved = [row for row in rows if str(row["event_name"]) == "workspace_plan_approved"]
    claimed = [row for row in rows if str(row["event_name"]) == "local_operation_claimed"]
    finished = [row for row in rows if str(row["event_name"]) == "workspace_run_finished"]
    cancelled = [row for row in rows if str(row["event_name"]) == "workspace_run_cancelled"]
    worker_failed = [row for row in rows if str(row["event_name"]) == "workspace_worker_failed"]
    auth_failed = [row for row in rows if str(row["event_name"]) == "workspace_authorization_failed"]
    gate_denied = [row for row in rows if str(row["event_name"]) == "local_operation_execution_denied"]
    preview_stale = [row for row in rows if str(row["event_name"]) == "workspace_preview_stale"]
    if state == "pending":
        return (len(approved) == 1 and approved[0]["previous_status"] == "awaiting_authorization"
                and approved[0]["status"] == "pending" and not claimed and not finished
                and not cancelled and not worker_failed and not auth_failed and not gate_denied)
    if state == "running":
        return (len(approved) == 1 and len(claimed) == 1 and claimed[0]["previous_status"] == "pending"
                and claimed[0]["status"] == "running" and not finished and not cancelled and not worker_failed)
    if state == "completed":
        return (len(approved) == 1 and len(claimed) == 1 and len(finished) == 1
                and finished[0]["previous_status"] == "running" and finished[0]["status"] == "completed"
                and not cancelled and not worker_failed and task_state == "completed")
    if state == "partial_failure":
        return (len(approved) == 1 and len(claimed) == 1
                and ((len(finished) == 1 and finished[0]["previous_status"] == "running"
                      and finished[0]["status"] == "failed" and not worker_failed)
                     or (len(worker_failed) == 1 and worker_failed[0]["previous_status"] == "running"
                         and worker_failed[0]["status"] == "failed" and not finished))
                and not cancelled and task_state == "failed")
    if state == "cancelled":
        pre_execution = [row for row in rows if str(row["event_name"]) == "workspace_cancelled_before_execution"]
        return (len(pre_execution) == 1 and pre_execution[0]["status"] == "cancelled"
                and not claimed and not finished and not cancelled and task_state == "cancelled")
    if state == "failed":
        return ((len(auth_failed) == 1 and auth_failed[0]["previous_status"] == "awaiting_authorization"
                 and auth_failed[0]["status"] == "failed" and not approved and not claimed)
                or (len(gate_denied) == 1 and gate_denied[0]["previous_status"] == "pending"
                    and gate_denied[0]["status"] == "failed" and len(approved) == 1 and not claimed)
                or (len(preview_stale) == 1 and preview_stale[0]["status"] == "failed"))
    return False


def _run_status(state: str) -> str:
    return {
        "pending": "记录为待处理；不能仅凭该状态断言已启动。",
        "running": "记录为运行中；实际过程未由本批验证。",
        "completed": "记录显示完成；实际效果未经本批验证。",
        "partial_failure": "记录为部分失败；实际效果未经本批验证。",
        "failed": "记录为失败；不能仅凭该状态推断启动效果。",
    }.get(state, "状态需核查。")
