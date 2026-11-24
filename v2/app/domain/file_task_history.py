"""Read-only history for the explicitly enabled synthetic FILE-LAB session."""

from __future__ import annotations

from datetime import datetime
import json
import os
import secrets
import stat
import threading
from pathlib import Path
from typing import Any

from .file_search import FileSearchAdapter


_PAGE_LIMIT = 20
_FACT_LIMIT = 21
_ALLOWED_SKILLS = ("file.search", "file.rename")
_SEARCH_TERMINAL_EVENTS = frozenset({
    "file_search_completed",
    "file_search_cancelled",
    "file_search_failed",
    "file_execution_gate_rejected",
})
_SEARCH_TERMINALS_BY_STATUS = {
    "completed": frozenset({"file_search_completed"}),
    "cancelled": frozenset({"file_search_cancelled"}),
    "failed": frozenset({"file_search_failed", "file_execution_gate_rejected"}),
}
_RENAME_TERMINAL_EVENTS = frozenset({
    "file_plan_cancelled_before_execution",
    "file_plan_declined",
    "file_plan_failed_before_claim",
    "file_plan_authorization_failed",
    "file_plan_finished",
    "file_plan_cancelled",
    "file_plan_runner_failed",
})
_RENAME_ADVANCED_EVENTS = _RENAME_TERMINAL_EVENTS | frozenset({
    "file_plan_approved_waiting",
})
_RENAME_PENDING_EVENTS = frozenset({
    "task_created",
    "file_rename_preview_created",
})
_RENAME_PRE_EXECUTION_CANCEL_EVENTS = frozenset({
    "task_created",
    "file_rename_preview_created",
    "file_item_cancelled",
    "file_plan_cancelled_before_execution",
})
_STATUS_LABELS = {
    "pending": "等待中",
    "awaiting_authorization": "等待确认",
    "running": "进行中",
    "completed": "已完成",
    "cancelled": "已取消",
    "failed": "未完成",
    "deferred": "已延后",
}
_VERIFY_LABELS = {
    "verified": "记录已核对",
    "inconsistent": "记录存在矛盾",
    "insufficient": "记录尚不完整",
    "unknown": "需核查",
}
_PLAN_STATUS_LABELS = {
    "awaiting_authorization": "等待确认",
    "cancelled": "已取消",
    "running": "进行中",
    "completed": "已完成",
    "failed": "未完成",
}
_TASKS_SQL = """SELECT task.task_id, task.skill_id, task.status, task.target_path,
                        task.created_at_utc, task.result_json
                 FROM tasks AS task
                 JOIN file_directories AS directory
                   ON directory.canonical_path = task.target_path
                 WHERE task.skill_id IN ({skill_placeholders}) AND ({scope_predicate})
                 ORDER BY task.created_at_utc DESC, task.task_id DESC LIMIT ?"""
_EVENTS_SQL = """SELECT previous_status, status, event_name, occurred_at_utc, details_json
                  FROM task_events WHERE task_id = ?
                  ORDER BY occurred_at_utc, id LIMIT ?"""
_AUDITS_SQL = """SELECT skill_id, permission, action, decision, target_id, details_json
                  FROM permission_audit WHERE task_id = ? ORDER BY id LIMIT ?"""
_PLAN_SQL = """SELECT plan_id, task_id, directory_id, operation, plan_version, state
                FROM file_operation_plans WHERE task_id = ? LIMIT 2"""
_ITEMS_SQL = """SELECT item_index, source_path, destination_path, preflight_state, state
                 FROM file_operation_items WHERE task_id = ?
                 ORDER BY item_index LIMIT ?"""


class FileTaskHistoryAdapter:
    """Expose only safe history DTOs; every V1 ID and path stays in Python."""

    def __init__(
        self,
        store: Any,
        search: FileSearchAdapter,
        *,
        isolated_root: str | Path,
    ) -> None:
        if store is not search.store:
            raise ValueError("file task history and search must share the same LocalStore")
        self.store = store
        self.search = search
        self.isolated_root = Path(isolated_root).resolve(strict=True)
        self.database_path = search.database_path.resolve(strict=True)
        if not FileSearchAdapter._is_within_root(self.database_path, self.isolated_root):
            raise ValueError("file task history database must be inside the isolated root")
        self._owner_thread = threading.get_ident()
        self._scopes: dict[int, tuple[Path, str, bool]] = {}
        self._refresh_scopes()
        self._entries: tuple[dict[str, object], ...] = ()
        self._keys: dict[str, tuple[str, str]] = {}
        self._selected: dict[str, object] = {}
        self._status = (
            "刷新可读取已登记目录的搜索记录；历史浏览不会发起文件任务。"
            if search.persistent_mode else "刷新可读取本次临时会话的文件记录；历史浏览不会发起文件任务。"
        )
        self._has_more = False
        self._closed = False

    def _refresh_scopes(self) -> None:
        scopes: dict[int, tuple[Path, str, bool]] = {}
        for row in self.search._directories:
            try:
                directory_id = int(row.directory_id)
                directory = Path(row.canonical_path).resolve(strict=True)
            except (AttributeError, OSError, TypeError, ValueError):
                continue
            in_temp = (FileSearchAdapter._is_within_root(directory, self.isolated_root)
                       and directory != self.isolated_root)
            registered_persistent = bool(
                self.search.persistent_mode and row.registered and row.identity_valid
            )
            if directory.is_dir() and (in_temp or registered_persistent):
                if registered_persistent and self.search.directory_registry is not None:
                    try:
                        registered = self.search.directory_registry.get(str(row.registry_key))
                        if registered is None:
                            continue
                        current, identity = self.search.directory_registry.validate_path_identity(registered)
                        if (identity != registered["identity"]
                                or os.path.normcase(str(current)) != os.path.normcase(str(directory))):
                            continue
                    except (OSError, TypeError, ValueError, AttributeError):
                        continue
                scopes[directory_id] = (directory, str(row.label), bool(row.recursive))
        self._scopes = scopes

    def _assert_owner_thread(self) -> None:
        if threading.get_ident() != self._owner_thread:
            raise RuntimeError("file task history and its SQLite store must be read on the owner thread")

    @staticmethod
    def _inside(path: Path, root: Path) -> bool:
        return FileSearchAdapter._is_within_root(path, root)

    @staticmethod
    def _normal(path: Path) -> str:
        return os.path.normcase(os.path.normpath(str(path)))

    def _lexical_path(self, value: object) -> Path | None:
        if not isinstance(value, str) or not value:
            return None
        candidate = Path(value)
        if not candidate.is_absolute():
            return None
        try:
            normalized = Path(os.path.abspath(os.path.normpath(str(candidate))))
        except (OSError, TypeError, ValueError):
            return None
        if self._inside(normalized, self.isolated_root):
            return normalized
        if self.search.persistent_mode and any(
                self._inside(normalized, scope) for scope, _label, _recursive in self._scopes.values()):
            return normalized
        return None

    def _contains_reparse_component(self, path: Path) -> bool:
        roots = [self.isolated_root]
        if self.search.persistent_mode:
            roots.extend(scope for scope, _label, _recursive in self._scopes.values())
        applicable = [root for root in roots if self._inside(path, root)]
        if not applicable:
            return True
        root = max(applicable, key=lambda value: len(value.parts))
        try:
            relative = path.relative_to(root)
        except ValueError:
            return True
        current = root
        for part in relative.parts:
            current = current / part
            try:
                metadata = os.lstat(current)
            except FileNotFoundError:
                return False
            except OSError:
                return True
            attributes = int(getattr(metadata, "st_file_attributes", 0))
            if stat.S_ISLNK(metadata.st_mode) or attributes & 0x400:
                return True
        return False

    @staticmethod
    def _parse_json_object(value: object) -> dict[str, Any] | None:
        try:
            decoded = json.loads(str(value))
        except (TypeError, ValueError, json.JSONDecodeError):
            return None
        return decoded if isinstance(decoded, dict) else None

    @staticmethod
    def _safe_time(value: object) -> str:
        try:
            timestamp = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
            return timestamp.astimezone().strftime("%Y-%m-%d %H:%M:%S")
        except (TypeError, ValueError, OverflowError):
            return "时间需核查"

    @staticmethod
    def _directory_id(details_json: object) -> int | None:
        details = FileTaskHistoryAdapter._parse_json_object(details_json)
        value = details.get("directory_id") if details is not None else None
        return value if type(value) is int and value > 0 else None

    @staticmethod
    def _event_details(event: Any) -> dict[str, Any] | None:
        return FileTaskHistoryAdapter._parse_json_object(event["details_json"])

    def _scope_for_target(self, target_path: object) -> tuple[int, Path, str, bool] | None:
        candidate = self._lexical_path(target_path)
        if candidate is None:
            return None
        normalized = self._normal(candidate)
        for directory_id, (scope, label, recursive) in self._scopes.items():
            if self._normal(scope) != normalized or self._contains_reparse_component(scope):
                continue
            current = self.store.connection.execute(
                "SELECT canonical_path FROM file_directories WHERE id = ? LIMIT 1",
                (directory_id,),
            ).fetchone()
            current_path = self._lexical_path(current["canonical_path"]) if current is not None else None
            if current_path is not None and self._normal(current_path) == self._normal(scope):
                return directory_id, scope, label, recursive
        return None

    def _scoped_item_paths(
        self, rows: list[Any], scope: Path, recursive: bool,
    ) -> bool:
        if not rows:
            return False
        for row in rows:
            for field in ("source_path", "destination_path"):
                raw = row[field]
                if not isinstance(raw, str) or not raw:
                    return False
                candidate = self._lexical_path(raw)
                # Reject paths outside the synthetic root before inspecting any component.
                if candidate is None or self._contains_reparse_component(candidate):
                    return False
                parent = candidate.parent
                if (not self._inside(candidate, scope)
                        or not self._inside(parent, scope)
                        or (not recursive and self._normal(parent) != self._normal(scope))):
                    return False
            source_path = self._lexical_path(row["source_path"])
            destination_path = self._lexical_path(row["destination_path"])
            if source_path is None or destination_path is None:
                return False
            source_parent = source_path.parent
            destination_parent = destination_path.parent
            if self._normal(source_parent) != self._normal(destination_parent):
                return False
        return True

    def _read_facts(self, task_id: str) -> dict[str, Any] | None:
        connection = self.store.connection
        before = int(connection.total_changes)
        task = connection.execute(
            "SELECT task_id, skill_id, status, target_path, created_at_utc, result_json "
            "FROM tasks WHERE task_id = ?", (task_id,),
        ).fetchone()
        if task is None or str(task["skill_id"]) not in _ALLOWED_SKILLS:
            return None
        events = list(connection.execute(_EVENTS_SQL, (task_id, _FACT_LIMIT)))
        audits = list(connection.execute(_AUDITS_SQL, (task_id, _FACT_LIMIT)))
        plans = list(connection.execute(_PLAN_SQL, (task_id,))) if task["skill_id"] == "file.rename" else []
        items = list(connection.execute(_ITEMS_SQL, (task_id, _FACT_LIMIT))) if task["skill_id"] == "file.rename" else []
        after = int(connection.total_changes)
        if before != after:
            return None
        if len(events) >= _FACT_LIMIT or len(audits) >= _FACT_LIMIT or len(items) >= _FACT_LIMIT:
            return {
                "task": task, "events": tuple(events), "audits": tuple(audits),
                "plans": tuple(plans), "items": tuple(items), "facts_capped": True,
            }
        return {
            "task": task, "events": tuple(events), "audits": tuple(audits),
            "plans": tuple(plans), "items": tuple(items), "facts_capped": False,
        }

    @staticmethod
    def _audit_tuple(row: Any) -> tuple[str, str, str, str]:
        return tuple(str(row[name]) for name in ("skill_id", "permission", "action", "decision"))

    def _check_search(self, facts: dict[str, Any], scope_id: int) -> tuple[str, str, dict[str, int]]:
        task = facts["task"]
        status = str(task["status"])
        events = facts["events"]
        audits = facts["audits"]
        if facts["facts_capped"]:
            return "insufficient", "事件或审计超过核验上限，当前信息不足。", {}
        terminal_events = [
            event for event in events
            if event["event_name"] in _SEARCH_TERMINAL_EVENTS
        ]
        if status in {"pending", "awaiting_authorization", "running"} and terminal_events:
            return "inconsistent", "搜索任务仍处于非终态，但已出现终态事件。", {}
        if len(terminal_events) > 1:
            return "inconsistent", "搜索任务含有重复或互相矛盾的终态事件。", {}
        allowed_terminals = _SEARCH_TERMINALS_BY_STATUS.get(status)
        if (terminal_events and allowed_terminals is not None
                and terminal_events[0]["event_name"] not in allowed_terminals):
            return "inconsistent", "搜索任务终态与事件类型不一致。", {}

        request_events = [event for event in events if event["event_name"] == "file_search_requested"]
        queued_events = [event for event in events if event["event_name"] == "file_search_queued"]
        claims = [event for event in events if event["event_name"] == "file_search_claimed"]
        request_audits = [row for row in audits if row["action"] == "user_search_request"]
        gates = [row for row in audits if row["action"] == "execution_gate"]
        expected_request = ("file.search", "filesystem.search", "user_search_request", "approved")
        if (len(request_events) > 1 or len(queued_events) > 1 or len(request_audits) > 1):
            return "inconsistent", "搜索请求、排队记录或授权审计重复。", {}
        if not request_events or not queued_events or not request_audits:
            return "insufficient", "搜索请求、排队记录或授权审计不完整。", {}
        if (self._audit_tuple(request_audits[0]) != expected_request
                or request_audits[0]["target_id"] is not None
                or self._directory_id(request_audits[0]["details_json"]) != scope_id):
            return "inconsistent", "搜索授权审计与合成目录不匹配。", {}
        if (str(request_events[0]["status"]) != "awaiting_authorization"
                or str(queued_events[0]["status"]) != "pending"):
            return "inconsistent", "搜索请求事件状态不一致。", {}
        for event in (request_events[0], queued_events[0]):
            details = self._event_details(event)
            if details is None or details.get("directory_id") != scope_id:
                return "inconsistent", "搜索事件与合成目录不匹配。", {}
        if any(self._audit_tuple(row)[:3] != ("file.search", "filesystem.search", "execution_gate")
               or row["target_id"] is not None
               or self._directory_id(row["details_json"]) != scope_id
               for row in gates) or len(gates) > 1:
            return "inconsistent", "搜索执行审计记录不一致。", {}
        recognized_audits = len(request_audits) + len(gates)
        if recognized_audits != len(audits):
            return "inconsistent", "搜索任务含有无法解释的授权审计。", {}

        if status in {"pending", "awaiting_authorization"}:
            if gates or claims:
                return "inconsistent", "任务状态与已记录的执行许可不一致。", {}
            return "insufficient", "搜索任务尚未完成，只有当前已记录状态。", {}
        if status == "running":
            if (len(gates) != 1 or self._audit_tuple(gates[0]) !=
                    ("file.search", "filesystem.search", "execution_gate", "approved")
                    or len(claims) != 1):
                return "inconsistent", "进行中状态与执行许可记录不一致。", {}
            return "insufficient", "搜索仍在进行，尚无可核验的终态结果。", {}

        if status == "completed":
            terminal_name = "file_search_completed"
            expected_gate = ("file.search", "filesystem.search", "execution_gate", "approved")
        elif status == "cancelled":
            terminal_name = "file_search_cancelled"
            expected_gate = ("file.search", "filesystem.search", "execution_gate", "approved")
        elif status == "failed":
            gate_tuple = self._audit_tuple(gates[0]) if len(gates) == 1 else None
            if gate_tuple == ("file.search", "filesystem.search", "execution_gate", "denied"):
                terminal_name = "file_execution_gate_rejected"
                expected_gate = gate_tuple
            elif not gates:
                terminal_events = [event for event in events if event["event_name"] == "file_search_failed"]
                if len(terminal_events) == 1 and str(terminal_events[0]["status"]) == "failed":
                    return "insufficient", "搜索失败记录缺少完整的执行许可证据。", {}
                return "inconsistent", "失败任务与事件记录不一致。", {}
            else:
                terminal_name = "file_search_failed"
                expected_gate = ("file.search", "filesystem.search", "execution_gate", "approved")
        else:
            return "unknown", "任务状态不在可核验范围内。", {}

        if not gates:
            return "insufficient", "任务终态缺少执行许可审计。", {}
        if self._audit_tuple(gates[0]) != expected_gate:
            return "inconsistent", "任务终态与执行许可审计不一致。", {}
        expected_claims = 0 if expected_gate[-1] == "denied" else 1
        if len(claims) < expected_claims:
            return "insufficient", "执行许可已记录，但领取事件不完整。", {}
        if len(gates) != 1 or len(claims) != expected_claims:
            return "inconsistent", "任务终态与执行许可审计不一致。", {}
        if claims:
            claim_details = self._event_details(claims[0])
            if (str(claims[0]["status"]) != "running" or claim_details is None
                    or claim_details.get("directory_id") != scope_id):
                return "inconsistent", "搜索领取事件与合成目录不匹配。", {}
        terminal_events = [event for event in events if event["event_name"] == terminal_name]
        if not terminal_events:
            known_terminal_events = [
                event for event in events
                if event["event_name"] in {
                    "file_search_completed", "file_search_cancelled",
                    "file_search_failed", "file_execution_gate_rejected",
                }
            ]
            if known_terminal_events:
                return "inconsistent", "任务终态与已记录事件不一致。", {}
            return "insufficient", "任务终态事件尚未记录完整。", {}
        if len(terminal_events) != 1 or str(terminal_events[0]["status"]) != status:
            return "inconsistent", "任务终态与事件记录不一致。", {}
        if status == "failed":
            return "verified", "搜索任务已失败；原始错误详情已隐藏。", {}

        result = self._parse_json_object(task["result_json"])
        if result is None:
            return "insufficient", "搜索结果记录无法读取。", {}
        numeric_keys = ("total_matches", "scanned_entries", "skipped_links", "error_count", "page", "page_size")
        if any(type(result.get(key)) is not int or result[key] < 0 for key in numeric_keys):
            return "inconsistent", "搜索结果计数格式不一致。", {}
        if (type(result.get("directory_id")) is not int or result["directory_id"] != scope_id
                or type(result.get("cancelled")) is not bool
                or type(result.get("truncated")) is not bool
                or result["page"] < 1 or result["page_size"] < 1
                or result["total_matches"] < 0
                or result["scanned_entries"] < result["total_matches"] and not result["truncated"]):
            return "inconsistent", "搜索结果与授权目录或计数不一致。", {}
        cancelled = result["cancelled"]
        if cancelled != (status == "cancelled"):
            return "inconsistent", "取消结果与任务终态不一致。", {}
        terminal_details = self._event_details(terminal_events[0])
        if terminal_details is None or any(terminal_details.get(key) != result.get(key)
                                           for key in ("directory_id", *numeric_keys, "cancelled", "truncated")):
            return "inconsistent", "搜索事件与已保存结果不一致。", {}
        metrics = {key: result[key] for key in numeric_keys}
        if status == "cancelled":
            summary = f"搜索已取消 · 取消前记录到 {metrics['total_matches']} 项匹配。"
        else:
            summary = f"搜索完成 · 匹配 {metrics['total_matches']} 项，扫描 {metrics['scanned_entries']} 项。"
        return "verified", summary, metrics

    def _check_rename(self, facts: dict[str, Any], scope_id: int, scope: Path,
                      recursive: bool) -> tuple[str, str, int]:
        task = facts["task"]
        status = str(task["status"])
        events = facts["events"]
        audits = facts["audits"]
        plans = facts["plans"]
        items = facts["items"]
        if facts["facts_capped"]:
            return "insufficient", "计划事件、审计或条目超过核验上限。", len(items)
        if not plans:
            return "unknown", "预览计划记录缺失。", len(items)
        if len(plans) != 1:
            return "inconsistent", "预览计划记录不唯一。", len(items)
        plan = plans[0]
        try:
            plan_id = str(plan["plan_id"])
            plan_version = int(plan["plan_version"])
            plan_directory_id = int(plan["directory_id"])
        except (TypeError, ValueError):
            return "unknown", "预览计划字段无法读取。", len(items)
        if (plan["task_id"] != task["task_id"] or plan["operation"] != "rename"
                or plan_directory_id != scope_id or not plan_id or plan_version < 1):
            return "inconsistent", "预览计划与任务或合成目录不匹配。", len(items)
        if not items:
            return "insufficient", "预览计划没有可核验条目。", len(items)
        if len(items) > 20 or not self._scoped_item_paths(list(items), scope, recursive):
            return "inconsistent", "预览条目数量或合成目录范围不一致。", len(items)

        created = [event for event in events if event["event_name"] == "file_rename_preview_created"]
        if not created:
            return "insufficient", "预览创建事件缺失。", len(items)
        if len(created) != 1:
            return "inconsistent", "预览创建事件重复。", len(items)
        details = self._event_details(created[0])
        if (details is None or details.get("plan_id") != plan_id
                or details.get("plan_version") != plan_version
                or details.get("item_count") != len(items)
                or str(created[0]["status"]) != "awaiting_authorization"):
            return "inconsistent", "预览事件与计划版本或条目数量不一致。", len(items)

        item_states = [str(row["state"]) for row in items]
        preflight = [str(row["preflight_state"]) for row in items]
        try:
            item_indices = [int(row["item_index"]) for row in items]
        except (TypeError, ValueError):
            return "inconsistent", "预览条目索引无法核对。", len(items)
        if item_indices != list(range(len(items))):
            return "inconsistent", "预览条目索引不连续。", len(items)
        advanced_events = [
            event for event in events
            if event["event_name"] in _RENAME_ADVANCED_EVENTS
        ]
        if len(advanced_events) > 1:
            return "inconsistent", "预览任务包含重复或互相矛盾的后续事件。", len(items)
        if status == "awaiting_authorization" and plan["state"] == "awaiting_authorization":
            if (any(str(event["event_name"]) not in _RENAME_PENDING_EVENTS for event in events)
                    or advanced_events
                    or any(event["event_name"] == "file_plan_approved_waiting" for event in events)
                    or audits or any(state != "pending" for state in item_states)
                    or any(value != "ready" for value in preflight)):
                return "inconsistent", "待确认预览含有非预览事件、条目或授权审计不一致。", len(items)
            return "verified", f"重命名预览待确认 · {len(items)} 项；没有修改文件。", len(items)

        if status == "cancelled" and plan["state"] == "cancelled":
            if len(advanced_events) == 1:
                terminal_name = str(advanced_events[0]["event_name"])
                if terminal_name == "file_plan_declined":
                    return "insufficient", "拒绝确认路径不在本次核验范围；记录状态未核验。", len(items)
                if terminal_name == "file_plan_cancelled":
                    return "insufficient", "记录来自已开始计划的取消路径；本页不核验执行结果。", len(items)
                if terminal_name != "file_plan_cancelled_before_execution":
                    return "inconsistent", "取消状态与计划后续事件类型不一致。", len(items)
            elif len(advanced_events) > 1:
                return "inconsistent", "取消任务包含多个互相矛盾的后续事件。", len(items)
            if any(str(event["event_name"]) not in _RENAME_PRE_EXECUTION_CANCEL_EVENTS
                   for event in events):
                return "inconsistent", "取消记录包含预览取消范围外的任务事件。", len(items)
            cancel_events = [event for event in events
                             if event["event_name"] == "file_plan_cancelled_before_execution"]
            item_cancel_events = [event for event in events if event["event_name"] == "file_item_cancelled"]
            cancel_audits = [row for row in audits if row["action"] == "user_cancel"]
            if not cancel_events or not cancel_audits or len(item_cancel_events) < len(items):
                return "insufficient", "取消事件、逐项事件或权限审计尚不完整。", len(items)
            if (len(cancel_events) != 1 or len(item_cancel_events) != len(items)
                    or len(cancel_audits) != 1 or len(audits) != 1):
                return "inconsistent", "取消事件或权限审计与计划不一致。", len(items)
            if (self._audit_tuple(cancel_audits[0]) !=
                    ("file.rename", "filesystem.rename", "user_cancel", "denied")
                    or cancel_audits[0]["target_id"] is not None
                    or self._directory_id(cancel_audits[0]["details_json"]) != scope_id):
                return "inconsistent", "取消权限审计与计划不一致。", len(items)
            cancel_details = self._event_details(cancel_events[0])
            audit_details = self._parse_json_object(cancel_audits[0]["details_json"])
            item_cancel_indices = []
            for event in item_cancel_events:
                event_details = self._event_details(event)
                if (event_details is None or type(event_details.get("item_index")) is not int
                        or event_details.get("item_state") != "not_attempted"
                        or str(event["status"]) != "awaiting_authorization"):
                    return "inconsistent", "逐项取消事件与未尝试状态不一致。", len(items)
                item_cancel_indices.append(event_details["item_index"])
            if (cancel_details is None or cancel_details.get("plan_id") != plan_id
                    or str(cancel_events[0]["status"]) != "cancelled"
                    or audit_details is None or audit_details.get("plan_id") != plan_id
                    or sorted(item_cancel_indices) != list(range(len(items)))
                    or any(state != "not_attempted" for state in item_states)
                    or any(value != "ready" for value in preflight)):
                return "inconsistent", "取消终态或未尝试条目与计划不一致。", len(items)
            return "verified", f"预览已取消并核验 · {len(items)} 项均未尝试。", len(items)

        if status in {"pending", "running", "completed", "failed"}:
            return "insufficient", "此计划含有非预览终态；本页面不核验重命名执行。", len(items)
        if status == "cancelled" or plan["state"] == "cancelled":
            return "inconsistent", "取消状态、任务和计划状态互相矛盾。", len(items)
        return "unknown", "计划状态不在本批只读核验范围内。", len(items)

    def _build_entry(self, task: Any) -> tuple[dict[str, object], tuple[str, str]] | None:
        task_id = str(task["task_id"])
        skill = str(task["skill_id"])
        scope_info = self._scope_for_target(task["target_path"])
        if scope_info is None:
            return None
        scope_id, scope, directory_label, recursive = scope_info
        facts = self._read_facts(task_id)
        if facts is None:
            verification, summary, item_count = "unknown", "记录暂时无法读取；请重新刷新核查。", 0
        elif str(facts["task"]["skill_id"]) != skill:
            verification, summary, item_count = "inconsistent", "任务类型在读取期间发生变化。", 0
        elif skill == "file.search":
            verification, summary, metrics = self._check_search(facts, scope_id)
            item_count = 0
            if verification == "verified" and not summary.startswith("搜索"):
                summary = "搜索记录已核对。"
        else:
            verification, summary, item_count = self._check_rename(
                facts, scope_id, scope, recursive,
            )
        if not _STATUS_LABELS.get(str(task["status"])):
            status_label = "未知状态"
        else:
            status_label = _STATUS_LABELS[str(task["status"])]
        occurred_at = self._safe_time(task["created_at_utc"])
        key = secrets.token_urlsafe(18)
        view = {
            "selection_key": key,
            "kind": "文件搜索" if skill == "file.search" else "重命名预览",
            "occurred_at": occurred_at,
            "task_status": status_label,
            "verification": verification,
            "verification_label": _VERIFY_LABELS[verification],
            "directory_label": directory_label,
            "summary": summary,
        }
        return view, (task_id, skill)

    @property
    def entries(self) -> tuple[dict[str, object], ...]:
        return self._entries

    @property
    def selected_detail(self) -> dict[str, object]:
        return dict(self._selected)

    @property
    def status(self) -> str:
        return self._status

    @property
    def has_more(self) -> bool:
        return self._has_more

    @property
    def can_refresh(self) -> bool:
        return not self._closed and not self.search.busy

    def refresh(self) -> bool:
        self._assert_owner_thread()
        if self._closed:
            self._status = "历史查看已关闭。"
            return False
        if self.search.busy:
            self._status = "文件搜索正在进行；保留上次历史快照，完成后再刷新。"
            return False
        self._refresh_scopes()
        connection = self.store.connection
        before = int(connection.total_changes)
        scope_pairs = [
            (directory_id, str(scope))
            for directory_id, (scope, _label, _recursive) in self._scopes.items()
            if not self._contains_reparse_component(scope)
        ]
        if scope_pairs:
            scope_predicate = " OR ".join(
                "(directory.id = ? AND directory.canonical_path = ?)"
                for _ in scope_pairs
            )
            allowed_skills = ("file.search",) if self.search.persistent_mode else _ALLOWED_SKILLS
            query = _TASKS_SQL.format(
                skill_placeholders=",".join("?" for _ in allowed_skills),
                scope_predicate=scope_predicate,
            )
            scope_parameters = tuple(
                value for directory_id, path in scope_pairs for value in (directory_id, path)
            )
            rows = list(connection.execute(
                query, (*allowed_skills, *scope_parameters, _PAGE_LIMIT + 1),
            ))
        else:
            rows = []
        views: list[dict[str, object]] = []
        keys: dict[str, tuple[str, str]] = {}
        has_more = False
        ownership_changed = False
        for task in rows:
            built = self._build_entry(task)
            if built is None:
                ownership_changed = True
                break
            if len(views) == _PAGE_LIMIT:
                has_more = True
                break
            view, internal = built
            views.append(view)
            keys[str(view["selection_key"])] = internal
        after = int(connection.total_changes)
        if before != after:
            self._entries = ()
            self._keys = {}
            self._selected = {}
            self._has_more = False
            self._status = "读取期间数据库发生变化；本次结果未展示，请稍后刷新。"
            return False
        if ownership_changed:
            self._entries = ()
            self._keys = {}
            self._selected = {}
            self._has_more = False
            self._status = "合成目录归属在读取期间变化；本次列表未展示，请重新刷新。"
            return False
        self._entries = tuple(views)
        self._keys = keys
        self._selected = {}
        self._has_more = has_more
        if self.search.persistent_mode:
            self._status = (
                f"显示已登记目录最近 {len(views)} 条只读搜索记录。历史核验只代表当时事实，不代表当前权限有效。"
                if views else "已登记目录还没有可显示的文件搜索记录。"
            )
        else:
            self._status = (
                f"显示本次临时会话最近 {len(views)} 条文件记录。历史核验只代表当时事实，不代表当前权限有效。"
                if views else "本次临时会话还没有可显示的文件搜索或预览记录。"
            )
        if has_more:
            self._status += "列表最多读取 20 条；有更早记录未载入。"
        return True

    def select_entry(self, selection_key: str) -> bool:
        self._assert_owner_thread()
        if self._closed or self.search.busy or type(selection_key) is not str:
            self._selected = {}
            self._status = "当前无法重读记录详情；搜索完成后可再次选择。"
            return False
        internal = self._keys.get(selection_key)
        if internal is None:
            self._selected = {}
            self._status = "这条列表记录已失效；请刷新后重新选择。"
            return False
        self._refresh_scopes()
        task_id, expected_skill = internal
        before = int(self.store.connection.total_changes)
        task = self.store.connection.execute(
            "SELECT task_id, skill_id, status, target_path, created_at_utc, result_json "
            "FROM tasks WHERE task_id = ?", (task_id,),
        ).fetchone()
        after = int(self.store.connection.total_changes)
        if before != after or task is None or str(task["skill_id"]) != expected_skill:
            self._selected = {}
            self._status = "任务记录已变化或无法读取；旧详情已清除，请刷新核查。"
            return False
        scope_info = self._scope_for_target(task["target_path"])
        if scope_info is None:
            self._selected = {}
            self._status = "记录不再属于本次合成目录；旧详情已清除。"
            return False
        facts = self._read_facts(task_id)
        if facts is None:
            verification, summary, item_count, event_count, audit_count = (
                "unknown", "记录暂时无法读取；没有沿用旧详情。", 0, 0, 0,
            )
            plan_status = "需核查"
        elif expected_skill == "file.search":
            verification, summary, metrics = self._check_search(facts, scope_info[0])
            item_count = (
                metrics.get("total_matches", "无结果数据")
                if verification == "verified" else "需核查"
            )
            plan_status = "不适用（搜索任务）"
            event_count = "20+" if len(facts["events"]) >= _FACT_LIMIT else len(facts["events"])
            audit_count = "20+" if len(facts["audits"]) >= _FACT_LIMIT else len(facts["audits"])
        else:
            verification, summary, item_count = self._check_rename(
                facts, scope_info[0], scope_info[1], scope_info[3],
            )
            plans = facts["plans"]
            if len(plans) == 1:
                plan_status = _PLAN_STATUS_LABELS.get(str(plans[0]["state"]), "未知状态")
            elif not plans:
                plan_status = "计划记录缺失"
            else:
                plan_status = "计划记录需核查"
            event_count = "20+" if len(facts["events"]) >= _FACT_LIMIT else len(facts["events"])
            audit_count = "20+" if len(facts["audits"]) >= _FACT_LIMIT else len(facts["audits"])
            item_count = "20+" if len(facts["items"]) >= _FACT_LIMIT else item_count
        self._selected = {
            "kind": "文件搜索" if expected_skill == "file.search" else "重命名预览",
            "occurred_at": self._safe_time(task["created_at_utc"]),
            "directory_label": scope_info[2],
            "task_status": _STATUS_LABELS.get(str(task["status"]), "未知状态"),
            "verification": verification,
            "verification_label": _VERIFY_LABELS[verification],
            "summary": summary,
            "plan_status": plan_status,
            "item_count": item_count,
            "event_count": event_count,
            "audit_count": audit_count,
            "history_notice": "仅核验临时数据库中的历史事实，不代表当前授权，也不提供文件操作。",
        }
        self._status = "已重新读取所选任务；详情未包含路径、完整标识或审计正文。"
        return True

    def clear_selection(self) -> None:
        self._assert_owner_thread()
        self._selected = {}
        if not self._closed:
            self._status = "已清除历史详情；任务记录未改变。"

    def close(self) -> None:
        self._closed = True
        self._entries = ()
        self._keys = {}
        self._selected = {}

