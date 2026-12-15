"""Fail-closed execution service for explicitly isolated file-organize runs.

This module is not registered in ordinary product sessions. The default gate is
closed, and an enabled instance is restricted to exact, handle-verified roots
provided by a controlled validation harness.
"""
from __future__ import annotations

from contextlib import ExitStack, contextmanager, nullcontext
from datetime import datetime, timezone
from dataclasses import dataclass
import hashlib
import hmac
import json
import ntpath
import os
import sqlite3
import threading
import time
from typing import Callable, Iterator, Mapping, Sequence

from .file_organization_plan import (
    FileOrganizationPlanError,
    FileOrganizationPlanner,
    _canonical_json,
    _parse_utc,
    _utc_text,
    _utc_now,
)
from .file_organization_permissions import FileOrganizationAuthorizationError
from .file_organization_store import FileOrganizationStore, FileOrganizationStoreError, StoreOutcomeUnknown
from .file_organization_windows import (
    PROCESS_SAFETY_LATCH,
    FileOrganizationWindowsError,
    FileIdentity,
    WindowsFileSystem,
    is_appcontainer_process,
    _FILE_ADD_FILE,
    _FILE_ADD_SUBDIRECTORY,
    _FILE_READ_DATA,
)


class FileOrganizationExecutionError(RuntimeError):
    pass


MAX_BATCH_SECONDS = 120.0
RECOVERY_REVIEW_TTL_SECONDS = 120.0
_PROCESS_EXECUTION_LOCK = threading.RLock()
_PROCESS_ACTIVE_PLANS: set[tuple[str, str]] = set()
_RECOVERY_OUTCOMES = frozenset({
    "observed_no_effect", "observed_source_and_target", "observed_target_only",
    "observed_temp_only", "identity_changed", "access_denied", "unreadable", "ambiguous",
})
_RECOVERY_PLAN_FIELDS = (
    "plan_id", "profile_id", "state", "schema_version", "plan_digest_sha256",
    "source_directory_id", "destination_directory_id", "source_grant_id", "destination_grant_id",
    "source_grant_revision", "destination_grant_revision", "source_recursive_scope",
    "destination_recursive_scope", "skill_revision", "rule_version", "created_at_utc", "expires_at_utc",
    "first_confirmed_at_utc", "final_confirmed_at_utc", "ticket_hash_sha256", "claimed_at_utc",
    "cancel_requested_at_utc", "invalidation_reason_code", "terminal_reason_code", "terminal_detail_safe",
)
_RECOVERY_ITEM_FIELDS = (
    "item_id", "plan_id", "ordinal", "operation_mode", "state", "phase",
    "source_relative_parts_json", "target_relative_parts_json",
    "source_root_volume_hex", "source_root_file_id_hex",
    "source_parent_volume_hex", "source_parent_file_id_hex",
    "source_file_volume_hex", "source_file_id_hex", "source_size_bytes", "source_modified_ns",
    "destination_root_volume_hex", "destination_root_file_id_hex",
    "destination_parent_volume_hex", "destination_parent_file_id_hex",
    "created_directory_identity_json", "source_sha256", "destination_file_identity_json",
    "destination_sha256", "temp_leaf_name", "bytes_copied", "operation_started_at_utc",
    "operation_finished_at_utc", "side_effect_code", "error_class", "error_code", "updated_at_utc",
)


def source_retention_facts(state: str, result: Mapping[str, object]) -> dict[str, object]:
    """Only explicit, consistent terminal evidence can confirm source retention."""
    retained = result.get("source_retained")
    if (state == "succeeded_move" and retained is False
            and result.get("side_effect", result.get("side_effect_code")) == "same_volume_move_published"):
        status = "confirmed_not_retained"
    elif (state == "succeeded_copy_source_retained" and retained is True
          and result.get("side_effect", result.get("side_effect_code")) == "cross_volume_copy_published_source_retained"):
        status = "confirmed_retained"
    elif (state == "failed_no_effect" and retained is True
          and result.get("side_effect", result.get("side_effect_code")) in {"none", "temp_cleanup_confirmed"}):
        status = "confirmed_retained"
    else:
        retained, status = None, "unknown"
    return {"source_retained": retained, "source_retention_status": status}


def _recovery_row_sha256(row: Mapping[str, object], fields: Sequence[str]) -> str:
    return hashlib.sha256(_canonical_json({name: row[name] for name in fields}).encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class ExecutionReceipt:
    plan_id: str
    state: str
    completed_items: int
    failed_items: int
    not_attempted_items: int
    status: str


def _json_parts(value: object) -> tuple[str, ...]:
    try:
        result = json.loads(str(value))
    except (TypeError, json.JSONDecodeError) as exc:
        raise FileOrganizationExecutionError("持久化路径快照无法核验") from exc
    if (not isinstance(result, list) or not result
            or any(type(part) is not str or not part or part in {".", ".."}
                   or "\\" in part or "/" in part or ":" in part or "\x00" in part
                   for part in result)):
        raise FileOrganizationExecutionError("持久化路径组件不符合安全合同")
    if sum(len(part.encode("utf-16-le")) // 2 + 1 for part in result) > 30_000:
        raise FileOrganizationExecutionError("持久化路径超出安全长度限制")
    return tuple(result)


def _join(root: str, parts: Sequence[str]) -> str:
    result = root.rstrip("\\")
    if len(result) == 2 and result[1] == ":":
        result += "\\"
    for part in parts:
        result = ntpath.join(result, part)
    return result


class FileOrganizationExecutor:
    """Consumes one final-confirmation ticket and performs a single plan once."""

    def __init__(self, planner: FileOrganizationPlanner,
                 filesystem: WindowsFileSystem, store: FileOrganizationStore,
                 *, execution_enabled: bool = False,
                 controlled_validation: bool = False,
                 isolated_profile_id: str | None = None,
                 allowed_roots: Sequence[str] = (), product_activation_key=None) -> None:
        self.planner = planner
        self.fs = filesystem
        self.store = store
        self._enabled = execution_enabled is True
        self._lock = _PROCESS_EXECUTION_LOCK
        self._active: dict[str, threading.Event] = {}
        # One receipt per plan, valid only in this executor and this process.
        from .file_organization_recovery import RecoveryReview
        self.recovery_review = RecoveryReview(self)
        self._review_receipts: dict[str, tuple[str, str, float]] = {}
        self._latched_reason: str | None = None
        self._allowlisted: dict[str, FileIdentity] = {}
        if product_activation_key is not None and store.profile_id != "product":
            raise FileOrganizationExecutionError("正式执行门禁只适用于产品档案")
        self._product_activation_key = product_activation_key
        self._product_active = False
        self._product_tickets: set[str] = set()
        self.planner.permissions.add_change_listener(self.notify_authorization_changed)
        if not self._enabled:
            return
        if controlled_validation is not True or isolated_profile_id != store.profile_id:
            raise FileOrganizationExecutionError("实际文件操作仅允许明确隔离的验证档案")
        if not allowed_roots:
            raise FileOrganizationExecutionError("隔离执行未配置精确目录白名单")
        for raw_path in allowed_roots:
            if type(raw_path) is not str or not ntpath.isabs(raw_path):
                raise FileOrganizationExecutionError("隔离目录白名单必须使用绝对本地路径")
            verified = self.fs.verify_directory(raw_path)
            canonical = ntpath.normcase(ntpath.normpath(verified.canonical_path))
            if canonical in self._allowlisted:
                raise FileOrganizationExecutionError("隔离目录白名单重复")
            self._allowlisted[canonical] = verified.identity
        if not self._allowlisted:
            raise FileOrganizationExecutionError("未能建立隔离目录身份白名单")

    @property
    def enabled(self) -> bool:
        return (self._enabled or self._product_active) and self._latched_reason is None and not PROCESS_SAFETY_LATCH.latched

    def _set_product_activation(self, key, enabled: bool) -> None:
        with self._lock:
            if key is None or key is not self._product_activation_key or type(enabled) is not bool:
                raise FileOrganizationExecutionError("正式执行门禁凭据无效")
            if enabled and self.latched:
                raise FileOrganizationExecutionError("执行安全锁存仍有效")
            self._product_active = enabled
            if not enabled:
                self._product_tickets.clear()
                for event in self._active.values():
                    event.set()

    def _register_product_ticket(self, key, ticket: str) -> None:
        with self._lock:
            if key is None or key is not self._product_activation_key or not self._product_active or self.latched:
                raise FileOrganizationExecutionError("正式执行门禁未启用")
            self._product_tickets.add(hashlib.sha256(bytes.fromhex(ticket)).hexdigest())

    def _discard_product_ticket(self, key, ticket: str) -> None:
        with self._lock:
            if key is None or key is not self._product_activation_key:
                raise FileOrganizationExecutionError("正式执行门禁凭据无效")
            self._product_tickets.discard(hashlib.sha256(bytes.fromhex(ticket)).hexdigest())

    def _plan_active_in_process(self, plan_id: str) -> bool:
        with self._lock:
            return (os.path.normcase(str(self.store.path)), plan_id) in _PROCESS_ACTIVE_PLANS

    @property
    def active_count(self) -> int:
        with self._lock:
            return len(self._active)

    @property
    def status(self) -> str:
        if self._latched_reason:
            return "执行状态未能确认；本进程已停止后续文件操作。"
        if PROCESS_SAFETY_LATCH.latched:
            return "文件句柄状态未能确认；执行能力锁定至应用进程退出。"
        if not self._enabled and not self._product_active:
            return "文件整理执行能力当前关闭；没有操作文件。"
        return ("本次会话的整理执行已启用；每份规划仍需单独确认。"
                if self._product_active else "受控隔离执行已就绪；仅对明确登记的合成目录有效。")

    @property
    def latched(self) -> bool:
        return self._latched_reason is not None or PROCESS_SAFETY_LATCH.latched

    def notify_authorization_changed(self, plan_ids: tuple[str, ...]) -> None:
        """Cancel active plans only after the permission transaction has committed."""
        with self._lock:
            for plan_id in plan_ids:
                event = self._active.get(plan_id)
                if event is not None:
                    event.set()

    def request_cancel(self, plan_id: str, *, user_confirmed: bool) -> bool:
        if user_confirmed is not True:
            raise FileOrganizationExecutionError("取消执行需要用户明确确认")
        with self._lock:
            event = self._active.get(plan_id)
            if event is None:
                return False
            self.planner.cancel_plan(plan_id, user_confirmed=True)
            event.set()
            return True

    def execute(self, plan_id: str, ticket: str, *, user_confirmed: bool) -> ExecutionReceipt:
        if user_confirmed is not True:
            raise FileOrganizationExecutionError("最终执行需要用户明确确认")
        if self.latched:
            raise FileOrganizationExecutionError("文件句柄状态未能确认；执行能力锁定至应用进程退出")
        if not self.enabled:
            raise FileOrganizationExecutionError(self.status)
        if self._product_activation_key is not None:
            with self._lock:
                try:
                    digest = hashlib.sha256(bytes.fromhex(ticket)).hexdigest()
                except (TypeError, ValueError):
                    raise FileOrganizationExecutionError("执行票据格式无效") from None
                if not self._product_active or digest not in self._product_tickets:
                    raise FileOrganizationExecutionError("正式执行票据未获当前会话确认")
                self._product_tickets.remove(digest)
        if self.store.faulted:
            raise FileOrganizationExecutionError("执行记录状态异常；没有开始文件操作")
        self.planner._assert_profile_recovery_clear()
        if type(ticket) is not str or len(ticket) != 64:
            raise FileOrganizationExecutionError("执行确认票据格式无效")
        try:
            token = bytes.fromhex(ticket)
        except ValueError as exc:
            raise FileOrganizationExecutionError("执行确认票据格式无效") from exc
        ticket_hash = hashlib.sha256(token).hexdigest()

        deadline = time.monotonic() + MAX_BATCH_SECONDS
        self._require_before_deadline(deadline)
        self.planner.preflight_plan(plan_id)
        self._require_before_deadline(deadline)
        plan, items = self.planner._load_plan(plan_id)
        self._assert_isolated_plan(plan)
        # Both native modes publish through a handle-based rename. Reject before
        # claiming the ticket or recording operation_started in restricted hosts.
        if any(row["operation_mode"] in {"same_volume_move", "cross_volume_copy_keep_source"} for row in items):
            try:
                restricted = is_appcontainer_process()
            except (OSError, AttributeError, ValueError) as exc:
                self._record_environment_rejection(plan_id, "identity_unconfirmed",
                                                   getattr(exc, "winerror", None))
                raise FileOrganizationExecutionError(
                    "无法核实 Windows 进程安全环境；尚未开始任何文件操作。"
                ) from exc
            if restricted is not False:
                self._record_environment_rejection(plan_id, "appcontainer_unsupported", None)
                raise FileOrganizationExecutionError(
                    "当前运行环境处于 Windows 受限沙箱（AppContainer），不支持句柄式文件操作；未开始任何文件操作。"
                )
        event = threading.Event()
        with self._lock:
            if not self.enabled or self._plan_active_in_process(plan_id):
                raise FileOrganizationExecutionError("此规划已在处理中")
            self._active[plan_id] = event
            _PROCESS_ACTIVE_PLANS.add((os.path.normcase(str(self.store.path)), plan_id))
        try:
            self._claim(plan_id, ticket_hash, deadline=deadline)
            for item in items:
                item_id = str(item["item_id"])
                latest_plan, latest_items = self.planner._load_plan(plan_id)
                latest = next((row for row in latest_items if str(row["item_id"]) == item_id), None)
                if latest is None or str(latest["state"]) != "planned":
                    continue
                if event.is_set() or str(latest_plan["state"]) == "cancel_requested":
                    break
                if self.latched or not self.enabled:
                    raise FileOrganizationExecutionError(
                        "执行安全锁存已触发；当前计划保持待复核状态，应用进程退出前不会继续操作文件"
                    )
                if time.monotonic() >= deadline:
                    event.set()
                    self._record_batch_timeout(plan_id)
                    break
                try:
                    self._run_item(plan_id, item_id, ticket_hash, event, deadline=deadline)
                except _StopPlan:
                    if time.monotonic() >= deadline:
                        self._timeout_requested(plan_id, event)
                    break
                except (KeyboardInterrupt, SystemExit):
                    self._latch("execution interrupted before a confirmed terminal record")
                    raise
                except BaseException as exc:
                    outcome = self._outcome_from_exception(exc)
                    try:
                        self._record_item_outcome(plan_id, item_id, outcome, exc)
                    except BaseException:
                        self._latch("database result record after file action is uncertain")
                        raise FileOrganizationExecutionError(
                            "文件操作结果与执行记录未能一致确认；本进程停止后续操作"
                        ) from exc
                    if outcome["state"] == "unknown":
                        self._latch("file operation outcome is unknown")
                        break
            if self.latched:
                # Leave the in-flight plan visibly unresolved for read-only
                # review; a process latch is never normalized into success here.
                raise FileOrganizationExecutionError(
                    "执行安全锁存已触发；当前计划保持待复核状态，应用进程退出前不会继续操作文件"
                )
            if time.monotonic() >= deadline:
                event.set()
                self._record_batch_timeout(plan_id)
            self._mark_unstarted_not_attempted(plan_id)
            return self._finalize(plan_id)
        finally:
            with self._lock:
                self._active.pop(plan_id, None)
                _PROCESS_ACTIVE_PLANS.discard((os.path.normcase(str(self.store.path)), plan_id))

    def incomplete_readonly(self) -> tuple[dict[str, object], ...]:
        """Backward-compatible name for the full read-only recovery observer."""
        return self.inspect_incomplete_readonly()

    def inspect_incomplete_readonly(self, plan_id: str | None = None) -> tuple[dict[str, object], ...]:
        """Observe interrupted plans without changing files, plans, or execution state."""
        if plan_id is None:
            rows = self.store.query(
                "SELECT plan_id FROM organize_plans WHERE profile_id=? "
                "AND state IN ('running','cancel_requested','unknown','needs_manual') "
                "ORDER BY created_at_utc,plan_id", (self.store.profile_id,),
            )
            plan_ids = tuple(str(row["plan_id"]) for row in rows)
        else:
            plan_ids = (plan_id,)
        results = []
        for value in plan_ids:
            observation = self._observe_recovery_plan(value)
            digest = str(observation["evidence_sha256"])
            # Bind the receipt to the actual observation and a fresh nonce.
            # The public evidence_sha256 is the single-use receipt for the
            # existing bridge contract. The stable observation hash is separate.
            receipt = hashlib.sha256(bytes.fromhex(digest) + os.urandom(32)).hexdigest()
            with self._lock:
                now = time.monotonic()
                self._review_receipts = {
                    key: entry for key, entry in self._review_receipts.items()
                    if entry[0] != value and entry[2] > now
                }
                self._review_receipts[receipt] = (value, digest, now + RECOVERY_REVIEW_TTL_SECONDS)
            results.append({**observation, "observation_sha256": digest,
                            "evidence_sha256": receipt, "review_token": receipt})
        return tuple(results)

    def _observe_recovery_plan(self, plan_id: str) -> dict[str, object]:
        plan, items = self.planner._load_plan(plan_id)
        plan = dict(plan)
        items = tuple(dict(item) for item in items)
        if str(plan["state"]) not in {"running", "cancel_requested", "unknown", "needs_manual"}:
            raise FileOrganizationExecutionError("此规划不属于待复核状态")
        base: dict[str, object] = {
            "plan_id": plan_id, "plan_state": str(plan["state"]), "automatic_resume": False,
            "filesystem_changed": False, "database_changed": False, "file_contents_read": False,
            "profile_blocked": True, "observed_at_utc": _utc_text(_utc_now()),
            "plan_record_sha256": _recovery_row_sha256(plan, _RECOVERY_PLAN_FIELDS),
            "items": [],
        }

        # One SQL snapshot decides whether either authorization is currently
        # valid. No filesystem handle is opened until both rows are accepted.
        auth_rows = self.store.query(
            "SELECT g.grant_id,g.permission_id,g.directory_id,g.revision,g.recursive_scope,g.enabled AS grant_enabled,"
            "g.revoked_at_utc,d.canonical_path,d.volume_serial_hex,d.file_id_hex,d.enabled AS directory_enabled,"
            "s.enabled AS skill_enabled FROM organize_grants g "
            "JOIN organize_directories d USING(directory_id) "
            "JOIN organize_skill_state s ON s.skill_id=g.skill_id "
            "WHERE g.profile_id=? AND g.grant_id IN (?,?)",
            (self.store.profile_id, str(plan["source_grant_id"]), str(plan["destination_grant_id"])),
        )
        by_role = {str(row["permission_id"]): row for row in auth_rows}
        source_role = self.planner.permissions.SOURCE
        destination_role = self.planner.permissions.DESTINATION
        source_row = by_role.get(source_role)
        destination_row = by_role.get(destination_role)
        authorization_valid = (len(auth_rows) == 2 and source_row is not None and destination_row is not None)
        # Root identities live on the items, not the plan row. Bind them before
        # opening any root handle.
        first_item = items[0] if items else None
        for role_row, grant_id, directory_id, revision, recursive in (
            (source_row, str(plan["source_grant_id"]), str(plan["source_directory_id"]),
             int(plan["source_grant_revision"]), bool(plan["source_recursive_scope"])),
            (destination_row, str(plan["destination_grant_id"]), str(plan["destination_directory_id"]),
             int(plan["destination_grant_revision"]), bool(plan["destination_recursive_scope"])),
        ):
            if (role_row is None or str(role_row["grant_id"]) != grant_id
                    or str(role_row["directory_id"]) != directory_id
                    or int(role_row["revision"]) != revision
                    or bool(role_row["recursive_scope"]) != recursive
                    or not int(role_row["grant_enabled"]) or role_row["revoked_at_utc"] is not None
                    or not int(role_row["directory_enabled"]) or not int(role_row["skill_enabled"])):
                authorization_valid = False
        if first_item is not None:
            authorization_valid = authorization_valid and (
                str(source_row["volume_serial_hex"]) == str(first_item["source_root_volume_hex"])
                and str(source_row["file_id_hex"]) == str(first_item["source_root_file_id_hex"])
                and str(destination_row["volume_serial_hex"]) == str(first_item["destination_root_volume_hex"])
                and str(destination_row["file_id_hex"]) == str(first_item["destination_root_file_id_hex"])
            )
            for item in items:
                authorization_valid = authorization_valid and (
                    str(item["source_root_volume_hex"]) == str(first_item["source_root_volume_hex"])
                    and str(item["source_root_file_id_hex"]) == str(first_item["source_root_file_id_hex"])
                    and str(item["destination_root_volume_hex"]) == str(first_item["destination_root_volume_hex"])
                    and str(item["destination_root_file_id_hex"]) == str(first_item["destination_root_file_id_hex"])
                )
                if ((not bool(plan["source_recursive_scope"]) and len(_json_parts(item["source_relative_parts_json"])) != 1)
                        or not bool(plan["destination_recursive_scope"])):
                    authorization_valid = False
        if not authorization_valid or first_item is None:
            base.update(outcome="access_denied", handles_opened=0,
                        reason="当前授权或授权身份无法核实；未打开文件系统句柄")
            return self._seal_recovery_evidence(base)

        source_identity = FileIdentity(str(first_item["source_root_volume_hex"]),
                                       str(first_item["source_root_file_id_hex"]))
        destination_identity = FileIdentity(str(first_item["destination_root_volume_hex"]),
                                            str(first_item["destination_root_file_id_hex"]))
        base["handles_opened"] = 0
        item_results: list[dict[str, object]] = []
        content_read = [False]
        try:
            with ExitStack() as stack:
                source_root = stack.enter_context(self.fs.open_directory(
                    str(source_row["canonical_path"]), source_identity
                ))
                base["handles_opened"] = int(base["handles_opened"]) + len(source_root.handles)
                destination_root = stack.enter_context(self.fs.open_directory(
                    str(destination_row["canonical_path"]), destination_identity
                ))
                base["handles_opened"] = int(base["handles_opened"]) + len(destination_root.handles)

                # Recheck both grants after acquiring the pinned roots. If a
                # revoke raced the open, discard all observations.
                if not self._recovery_authorization_still_current(plan, source_identity, destination_identity):
                    base.update(outcome="access_denied", reason="授权在只读核验期间发生变化")
                    return self._seal_recovery_evidence(base)

                audit_rows = self.store.query(
                    "SELECT item_id,decision,details_json FROM organize_audit "
                    "WHERE plan_id=? AND action='file_operation_progress' ORDER BY audit_id",
                    (plan_id,),
                )
                audit_by_item: dict[str, list[dict[str, object]]] = {}
                for audit in audit_rows:
                    try:
                        detail = json.loads(str(audit["details_json"]))
                        if isinstance(detail, dict):
                            audit_by_item.setdefault(str(audit["item_id"]), []).append(
                                {"decision": str(audit["decision"]), **detail}
                            )
                    except (TypeError, json.JSONDecodeError):
                        continue

                for item in items:
                    item_results.append(self._observe_recovery_item(
                        source_root, destination_root, item, audit_by_item.get(str(item["item_id"]), []),
                        content_read=content_read,
                    ))
                base["file_contents_read"] = content_read[0]

                if not self._recovery_authorization_still_current(plan, source_identity, destination_identity):
                    base.update(outcome="access_denied", reason="授权在只读核验期间发生变化",
                                items=[], observations_discarded=True)
                    return self._seal_recovery_evidence(base)
        except Exception as exc:
            base["file_contents_read"] = content_read[0]
            reason = str(exc).casefold()
            outcome = "identity_changed" if "identity changed" in reason or "identity mismatch" in reason else "unreadable"
            if PROCESS_SAFETY_LATCH.latched:
                outcome = "ambiguous"
            failure_reason = ("已读取文件内容以计算哈希，但目录身份或后续核验无法安全确认；未修改状态或文件。"
                              if content_read[0] else "目录身份或元数据无法安全核实；未修改状态或文件。")
            base.update(outcome=outcome, reason=failure_reason,
                        items=item_results, resource_state=("unknown" if PROCESS_SAFETY_LATCH.latched else "closed_or_unreadable"))
            return self._seal_recovery_evidence(base)

        base["items"] = item_results
        outcomes = [str(row["outcome"]) for row in item_results]
        if not outcomes:
            aggregate = "ambiguous"
        elif PROCESS_SAFETY_LATCH.latched:
            aggregate = "ambiguous"
        elif len(set(outcomes)) == 1:
            aggregate = outcomes[0]
        elif "identity_changed" in outcomes:
            aggregate = "identity_changed"
        elif "unreadable" in outcomes:
            aggregate = "unreadable"
        elif "access_denied" in outcomes:
            aggregate = "access_denied"
        else:
            aggregate = "ambiguous"
        base["outcome"] = aggregate if aggregate in _RECOVERY_OUTCOMES else "ambiguous"
        base["reason"] = (
            "只读核验了持久记录及已授权目录中的文件元数据；为确认跨卷副本一致性读取了文件内容并计算哈希；未修改状态或文件。"
            if content_read[0] else
            "只读核验了持久记录及已授权目录中的文件元数据；未读取文件正文，也未修改状态或文件。"
        )
        return self._seal_recovery_evidence(base)

    def _recovery_authorization_still_current(self, plan: Mapping[str, object],
                                               source_identity: FileIdentity,
                                               destination_identity: FileIdentity) -> bool:
        rows = self.store.query(
            "SELECT g.grant_id,g.permission_id,g.directory_id,g.revision,g.recursive_scope,g.enabled AS grant_enabled,"
            "g.revoked_at_utc,d.volume_serial_hex,d.file_id_hex,d.enabled AS directory_enabled,s.enabled AS skill_enabled "
            "FROM organize_grants g JOIN organize_directories d USING(directory_id) "
            "JOIN organize_skill_state s ON s.skill_id=g.skill_id "
            "WHERE g.profile_id=? AND g.grant_id IN (?,?)",
            (self.store.profile_id, str(plan["source_grant_id"]), str(plan["destination_grant_id"])),
        )
        roles = {str(row["permission_id"]): row for row in rows}
        expectations = (
            (roles.get(self.planner.permissions.SOURCE), str(plan["source_grant_id"]),
             str(plan["source_directory_id"]), int(plan["source_grant_revision"]),
             bool(plan["source_recursive_scope"]), source_identity),
            (roles.get(self.planner.permissions.DESTINATION), str(plan["destination_grant_id"]),
             str(plan["destination_directory_id"]), int(plan["destination_grant_revision"]),
             bool(plan["destination_recursive_scope"]), destination_identity),
        )
        return len(rows) == 2 and all(
            row is not None and str(row["grant_id"]) == grant_id and str(row["directory_id"]) == directory_id
            and int(row["revision"]) == revision and bool(row["recursive_scope"]) == recursive
            and int(row["grant_enabled"]) == 1 and row["revoked_at_utc"] is None
            and int(row["directory_enabled"]) == 1 and int(row["skill_enabled"]) == 1
            and str(row["volume_serial_hex"]) == identity.volume_serial_hex
            and str(row["file_id_hex"]) == identity.file_id_hex
            for row, grant_id, directory_id, revision, recursive, identity in expectations
        )

    def _observe_recovery_item(self, source_root: object, destination_root: object,
                               item: Mapping[str, object], progress: Sequence[Mapping[str, object]], *,
                               content_read: list[bool]) -> dict[str, object]:
        record_snapshot = _recovery_row_sha256(item, _RECOVERY_ITEM_FIELDS)

        def result(**values: object) -> dict[str, object]:
            return {
                "item_id": str(item["item_id"]), "item_state": str(item["state"]),
                "operation_mode": str(item["operation_mode"]),
                "ledger_side_effect": str(item["side_effect_code"]),
                "record_snapshot_sha256": record_snapshot, **values,
            }

        try:
            source_parts = _json_parts(item["source_relative_parts_json"])
            target_parts = _json_parts(item["target_relative_parts_json"])
            source_parent_id = FileIdentity(str(item["source_parent_volume_hex"]),
                                            str(item["source_parent_file_id_hex"]))
            source_file_id = FileIdentity(str(item["source_file_volume_hex"]),
                                          str(item["source_file_id_hex"]))
            parent_context = (self.fs.open_directory_relative(source_root, source_parts[:-1], source_parent_id)
                              if source_parts[:-1] else nullcontext(source_root))
            with parent_context as source_parent:
                source_rows = self.fs.enumerate_directory(source_parent)
                source_case = self.fs.directory_case_sensitive(source_parent.handle)
                source_matches = self._recovery_name_matches(source_rows, source_parts[-1], source_case)
            if len(source_matches) > 1:
                return result(outcome="ambiguous", source="duplicate_name")
            source_entry = source_matches[0] if source_matches else None
            source_present = source_entry is not None and source_entry.identity == source_file_id
            changed_identity = source_entry is not None and source_entry.identity != source_file_id
            if source_entry is not None and (source_entry.is_directory or source_entry.attributes & 0x400):
                changed_identity = True

            target_category = target_parts[0]
            target_root_entries = self.fs.enumerate_directory(destination_root)
            target_root_case = self.fs.directory_case_sensitive(destination_root.handle)
            category_matches = self._recovery_name_matches(target_root_entries, target_category, target_root_case)
            if len(category_matches) > 1:
                return result(outcome="ambiguous", source_present=source_present,
                              target_category="multiple_matches")
            category_entry = category_matches[0] if category_matches else None
            category_id = None
            created_id = self._parse_recovery_identity(item.get("created_directory_identity_json"))
            target_entry = None
            category_untracked = False
            if item.get("created_directory_identity_json") and created_id is None:
                changed_identity = True
            if category_entry is not None:
                category_id = category_entry.identity
                category_untracked = (item.get("destination_parent_volume_hex") is None and created_id is None)
                if (not category_entry.is_directory or category_entry.attributes & 0x400
                        or (item.get("destination_parent_volume_hex") is not None and
                            category_id != FileIdentity(str(item["destination_parent_volume_hex"]),
                                                        str(item["destination_parent_file_id_hex"])))
                        or (created_id is not None and category_id != created_id)):
                    changed_identity = True
            elif item.get("destination_parent_volume_hex") is not None or created_id is not None:
                changed_identity = True

            target_present = False
            temp_present = False
            source_hash = None
            target_hash = None
            target_identity = self._parse_recovery_identity(item.get("destination_file_identity_json"))
            temp_name = str(item["temp_leaf_name"]) if item.get("temp_leaf_name") else None
            temp_identity = None
            for row in progress:
                value = row.get("file_identity")
                parsed = self._parse_recovery_identity(value)
                if parsed is not None and row.get("decision") in {
                    "temp_created", "temp_data_written", "temp_flushed", "temp_verified"
                }:
                    temp_identity = parsed
                if parsed is not None and row.get("decision") == "cross_volume_copy_published_source_retained":
                    target_identity = parsed
            if target_identity is None and str(item["operation_mode"]) == "cross_volume_copy_keep_source":
                target_identity = temp_identity
            if category_entry is not None and not changed_identity:
                dest_parent = self.fs.open_directory_relative(destination_root, (category_entry.name,), category_id)
                try:
                    target_rows = self.fs.enumerate_directory(dest_parent)
                    target_case = self.fs.directory_case_sensitive(dest_parent.handle)
                    target_matches = self._recovery_name_matches(target_rows, target_parts[-1], target_case)
                    temp_matches = (self._recovery_name_matches(target_rows, temp_name, target_case)
                                    if temp_name else [])
                    if len(target_matches) > 1 or len(temp_matches) > 1:
                        return result(outcome="ambiguous", source_present=source_present,
                                      target="duplicate_name")
                    target_entry = target_matches[0] if target_matches else None
                    temp_entry = temp_matches[0] if temp_matches else None
                    if target_entry is not None:
                        if target_entry.is_directory or target_entry.attributes & 0x400:
                            changed_identity = True
                        elif target_identity is not None and target_entry.identity != target_identity:
                            changed_identity = True
                        elif target_identity is None and str(item["operation_mode"]) == "same_volume_move":
                            changed_identity = target_entry.identity != source_file_id
                            target_present = not changed_identity
                        elif (target_identity is None and str(item["state"]) not in {
                                "skipped_conflict", "skipped_by_user"}):
                            changed_identity = True
                        else:
                            target_present = target_identity is not None or str(item["operation_mode"]) == "same_volume_move"
                        if (target_present and str(item["operation_mode"]) == "cross_volume_copy_keep_source"
                                and target_identity is not None):
                            with self.fs.open_file(dest_parent, target_parts[-1], target_identity,
                                                   _FILE_READ_DATA | 0x80) as target_handle:
                                target_hash = self._hash_recovery_file(
                                    target_handle, int(item["source_size_bytes"]), target_identity,
                                    on_content_read=lambda: content_read.__setitem__(0, True),
                                )
                            if source_present:
                                source_context = (self.fs.open_directory_relative(
                                    source_root, source_parts[:-1], source_parent_id
                                ) if source_parts[:-1] else nullcontext(source_root))
                                with source_context as source_parent:
                                    with self.fs.open_file(source_parent, source_parts[-1], source_file_id,
                                                           _FILE_READ_DATA | 0x80) as source_handle:
                                        source_hash = self._hash_recovery_file(
                                            source_handle, int(item["source_size_bytes"]), source_file_id,
                                            on_content_read=lambda: content_read.__setitem__(0, True),
                                        )
                    if temp_entry is not None:
                        if temp_entry.is_directory or temp_entry.attributes & 0x400:
                            changed_identity = True
                        elif temp_identity is None or temp_entry.identity != temp_identity:
                            changed_identity = True
                        else:
                            temp_present = True
                finally:
                    dest_parent.close()
            if changed_identity:
                outcome = "identity_changed"
            elif category_untracked:
                outcome = "ambiguous"
            elif source_present and target_present and not temp_present:
                if (str(item["operation_mode"]) == "cross_volume_copy_keep_source"
                        and item["source_sha256"] and source_hash == target_hash == str(item["source_sha256"])):
                    outcome = "observed_source_and_target"
                else:
                    outcome = "ambiguous"
            elif (not source_present and target_present and not temp_present
                  and str(item["operation_mode"]) == "same_volume_move"):
                outcome = "observed_target_only"
            elif not source_present and target_present and not temp_present:
                outcome = "ambiguous"
            elif source_present and not target_present and temp_present:
                outcome = "observed_temp_only"
            elif source_present and not target_present and not temp_present:
                effect = str(item["side_effect_code"])
                cleanup = [row for row in progress if row.get("decision") == "temp_cleanup_confirmed"]
                created = [row for row in progress if row.get("decision") == "temp_created"]
                # A missing temp alone cannot prove cleanup. Require the same
                # recorded temporary name and identity in both progress events.
                cleanup_proven = (
                    str(item["operation_mode"]) == "cross_volume_copy_keep_source" and effect == "temp_cleanup_confirmed" and bool(temp_name)
                    and bool(cleanup) and bool(created) and temp_identity is not None
                    and progress[-1].get("decision") == "temp_cleanup_confirmed"
                    and cleanup[-1].get("temp_leaf_name") == temp_name
                    and created[-1].get("temp_leaf_name") == temp_name
                    and self._parse_recovery_identity(cleanup[-1].get("file_identity")) == temp_identity
                    and self._parse_recovery_identity(created[-1].get("file_identity")) == temp_identity
                )
                outcome = ("observed_no_effect" if created_id is None and
                           ((effect in {"none", "intent_recorded"} and not progress)
                            or cleanup_proven) else "ambiguous")
            else:
                outcome = "ambiguous"
            return result(outcome=outcome, source_present=bool(source_present),
                          target_present=bool(target_present), temp_present=bool(temp_present),
                          target_identity_observed=target_entry.identity.__dict__ if category_entry and target_entry else None,
                          source_identity_expected=source_file_id.__dict__,
                          source_sha256_observed=source_hash, target_sha256_observed=target_hash,
                          target_sha256_verified=bool(source_hash and target_hash and source_hash == target_hash))
        except Exception as exc:
            return result(
                outcome="identity_changed" if "identity changed" in str(exc).casefold() else "unreadable",
                reason=("已读取文件内容以计算哈希，但后续核验无法安全确认。"
                        if content_read[0] else "授权范围内的文件元数据无法安全核实"),
            )

    def _hash_recovery_file(self, handle: object, expected_size: int,
                            expected_identity: FileIdentity, *,
                            on_content_read: Callable[[], None] | None = None) -> str:
        before = self.fs.file_facts(handle)
        if int(before["size"]) != expected_size or expected_size < 0:
            raise FileOrganizationWindowsError("recovery file size differs from the plan", outcome_unknown=True)
        digest = hashlib.sha256()
        total = 0
        while True:
            block = self.fs._read(handle, 1024 * 1024)
            if not block:
                break
            if on_content_read is not None:
                on_content_read()
            digest.update(block)
            total += len(block)
            if total > expected_size:
                raise FileOrganizationWindowsError("recovery hash exceeded the expected file size", outcome_unknown=True)
        after = self.fs.file_facts(handle)
        if (total != expected_size or before != after or self.fs.identity(handle) != expected_identity):
            raise FileOrganizationWindowsError("recovery file changed while hashing", outcome_unknown=True)
        return digest.hexdigest()

    @staticmethod
    def _recovery_name_matches(entries: Sequence[object], name: str | None,
                               case_sensitive: bool) -> list[object]:
        if not name:
            return []
        key = name if case_sensitive else name.casefold()
        return [entry for entry in entries
                if (str(entry.name) if case_sensitive else str(entry.name).casefold()) == key]

    @staticmethod
    def _parse_recovery_identity(value: object) -> FileIdentity | None:
        if value is None:
            return None
        try:
            decoded = json.loads(str(value)) if isinstance(value, str) else value
            if not isinstance(decoded, dict):
                return None
            return FileIdentity(str(decoded["volume_serial_hex"]), str(decoded["file_id_hex"]))
        except (KeyError, TypeError, ValueError, json.JSONDecodeError):
            return None

    @staticmethod
    def _seal_recovery_evidence(result: dict[str, object]) -> dict[str, object]:
        digest_payload = dict(result)
        digest_payload.pop("observed_at_utc", None)
        digest = hashlib.sha256(_canonical_json(digest_payload).encode("utf-8")).hexdigest()
        return {**result, "evidence_sha256": digest}

    def confirm_recovery_review(self, plan_id: str, decision: str, evidence_sha256: str, *,
                                user_confirmed: bool) -> dict[str, object]:
        with self._lock:
            if self.latched or self._plan_active_in_process(plan_id):
                raise FileOrganizationExecutionError("执行安全锁存或操作仍在进行；保持阻断")
            return self._confirm_recovery_review_locked(
                plan_id, decision, evidence_sha256, user_confirmed=user_confirmed)

    def _confirm_recovery_review_locked(self, plan_id: str, decision: str, evidence_sha256: str, *,
                                        user_confirmed: bool) -> dict[str, object]:
        """Append an explicit reviewer decision; optionally settle only proven facts."""
        if user_confirmed is not True:
            raise FileOrganizationExecutionError("人工恢复复核需要明确确认")
        with self._lock:
            if plan_id in self._active:
                raise FileOrganizationExecutionError("此整理操作仍在本进程处理中；不能并发确认恢复事实")
        if decision not in {"maintain_block", "accept_observed_facts"}:
            raise FileOrganizationExecutionError("人工复核决定不在允许范围")
        if (type(evidence_sha256) is not str or len(evidence_sha256) != 64
                or any(char not in "0123456789abcdef" for char in evidence_sha256)):
            raise FileOrganizationExecutionError("复核证据摘要格式无效")
        # Consume before observing again, including on any later failure.
        # Concurrent submissions and replay cannot append a second audit.
        with self._lock:
            receipt = self._review_receipts.get(evidence_sha256)
            if receipt is None or receipt[0] != plan_id or receipt[2] <= time.monotonic():
                raise FileOrganizationExecutionError("只读事实已变化或复核凭据已失效；请重新核验后再记录")
            del self._review_receipts[evidence_sha256]
        observed = self._observe_recovery_plan(plan_id)
        if not hmac.compare_digest(str(observed["evidence_sha256"]), receipt[1]):
            raise FileOrganizationExecutionError("只读事实已变化；请重新核验后再记录")
        if time.monotonic() >= receipt[2]:
            raise FileOrganizationExecutionError("复核观察已过期；请重新核验后再记录")
        if str(observed["outcome"]) not in _RECOVERY_OUTCOMES:
            raise FileOrganizationExecutionError("复核结果不在允许的观察范围")
        observed_items = {str(item["item_id"]): item for item in observed["items"]}
        resolved_facts: list[dict[str, object]] = []
        with self.store.transaction() as connection:
            row = connection.execute(
                "SELECT * FROM organize_plans WHERE plan_id=? AND profile_id=?",
                (plan_id, self.store.profile_id),
            ).fetchone()
            if row is None or str(row["state"]) not in {"running", "cancel_requested", "unknown", "needs_manual"}:
                raise FileOrganizationExecutionError("待复核计划状态已变化；没有追加复核记录")
            from .file_organization_recovery import _review_owner_safe
            owner = connection.execute(
                "SELECT * FROM organize_execution_owners WHERE plan_id=?", (plan_id,)).fetchone()
            if self.latched or not _review_owner_safe(row, owner, self):
                raise FileOrganizationExecutionError("原执行状态无法确认；保持阻断")
            if observed.get("plan_record_sha256") != _recovery_row_sha256(row, _RECOVERY_PLAN_FIELDS):
                raise FileOrganizationExecutionError("计划授权快照在观察后变化；没有收敛任何状态")
            item_rows = connection.execute(
                "SELECT * FROM organize_plan_items WHERE plan_id=? ORDER BY ordinal", (plan_id,)
            ).fetchall()
            profile_blocked_after = True
            if decision == "accept_observed_facts":
                source, destination = self.planner._snapshots_from_plan(row, connection=connection)
                self.planner._assert_grants_current(
                    connection, source, destination, expected_skill_revision=int(row["skill_revision"])
                )
                if not item_rows:
                    raise FileOrganizationExecutionError("规划没有可核对项目；保持阻断")
                first_item = item_rows[0]
                if (source.volume_serial_hex != str(first_item["source_root_volume_hex"])
                        or source.file_id_hex != str(first_item["source_root_file_id_hex"])
                        or destination.volume_serial_hex != str(first_item["destination_root_volume_hex"])
                        or destination.file_id_hex != str(first_item["destination_root_file_id_hex"])):
                    raise FileOrganizationExecutionError("授权目录身份在观察后变化；保持阻断")
                for item_row in item_rows:
                    item_id = str(item_row["item_id"])
                    fact = observed_items.get(item_id)
                    if (fact is None or str(fact.get("item_state", "")) != str(item_row["state"])
                            or fact.get("record_snapshot_sha256")
                            != _recovery_row_sha256(item_row, _RECOVERY_ITEM_FIELDS)):
                        raise FileOrganizationExecutionError("项目账本在观察后变化；没有收敛任何状态")
                    state = str(item_row["state"])
                    outcome = str(fact["outcome"])
                    if state in {"not_attempted", "skipped_conflict", "skipped_by_user"}:
                        if outcome != "observed_no_effect":
                            raise FileOrganizationExecutionError("未启动项目的实际事实不一致；保持阻断")
                        continue
                    if state in {"succeeded_move", "succeeded_copy_source_retained", "failed_no_effect"}:
                        # Already terminal facts must remain exactly as written;
                        # the observer's classification is a consistency check.
                        if outcome not in {"observed_no_effect", "observed_target_only", "observed_source_and_target"}:
                            raise FileOrganizationExecutionError("既有终态与现场事实不一致；保持阻断")
                        continue
                    if state not in {"running", "unknown", "needs_manual", "planned"}:
                        raise FileOrganizationExecutionError("项目状态不能通过人工事实收敛")
                    now = _utc_text(_utc_now())
                    if outcome == "observed_no_effect":
                        if state == "planned":
                            connection.execute(
                                "UPDATE organize_plan_items SET state='not_attempted',phase='terminal',updated_at_utc=? "
                                "WHERE item_id=? AND plan_id=? AND state='planned'",
                                (now, item_id, plan_id),
                            )
                            resolved_facts.append({"item_id": item_id, "state": "not_attempted"})
                        else:
                            existing_effect = str(item_row["side_effect_code"])
                            if existing_effect not in {"none", "intent_recorded", "temp_cleanup_confirmed"}:
                                raise FileOrganizationExecutionError("账本记录存在副作用；不能确认无效果")
                            connection.execute(
                                "UPDATE organize_plan_items SET state='failed_no_effect',phase='terminal',"
                                "side_effect_code=?,error_class='RecoveryReviewerConfirmedNoEffect',"
                                "operation_finished_at_utc=?,updated_at_utc=? "
                                "WHERE item_id=? AND plan_id=? AND state=?",
                                ("temp_cleanup_confirmed" if existing_effect == "temp_cleanup_confirmed" else "none",
                                 now, now, item_id, plan_id, state),
                            )
                            resolved_facts.append({"item_id": item_id, "state": "failed_no_effect"})
                    elif outcome == "observed_target_only":
                        if (str(fact.get("operation_mode")) != "same_volume_move"
                                or fact.get("target_identity_observed") != fact.get("source_identity_expected")
                                or item_row["operation_started_at_utc"] is None):
                            raise FileOrganizationExecutionError("目标事实不能证明本计划已完成移动")
                        identity_json = _canonical_json(fact["target_identity_observed"])
                        connection.execute(
                            "UPDATE organize_plan_items SET state='succeeded_move',phase='terminal',"
                            "side_effect_code='same_volume_move_published',destination_file_identity_json=?,"
                            "operation_finished_at_utc=?,updated_at_utc=? WHERE item_id=? AND plan_id=? AND state=?",
                            (identity_json, now, now, item_id, plan_id, state),
                        )
                        resolved_facts.append({"item_id": item_id, "state": "succeeded_move",
                                               "identity": fact["target_identity_observed"]})
                    elif outcome == "observed_source_and_target":
                        if (str(fact.get("operation_mode")) != "cross_volume_copy_keep_source"
                                or fact.get("target_sha256_verified") is not True
                                or not fact.get("target_identity_observed")
                                or item_row["operation_started_at_utc"] is None):
                            raise FileOrganizationExecutionError("跨卷目标身份或哈希不能证明本计划已完成复制")
                        identity_json = _canonical_json(fact["target_identity_observed"])
                        digest = str(fact["target_sha256_observed"])
                        connection.execute(
                            "UPDATE organize_plan_items SET state='succeeded_copy_source_retained',phase='terminal',"
                            "side_effect_code='cross_volume_copy_published_source_retained',"
                            "destination_file_identity_json=?,source_sha256=?,destination_sha256=?,"
                            "operation_finished_at_utc=?,updated_at_utc=? WHERE item_id=? AND plan_id=? AND state=?",
                            (identity_json, digest, digest, now, now, item_id, plan_id, state),
                        )
                        resolved_facts.append({"item_id": item_id, "state": "succeeded_copy_source_retained",
                                               "identity": fact["target_identity_observed"], "sha256": digest})
                    else:
                        raise FileOrganizationExecutionError("现场仍有临时对象或歧义；必须保持 Profile 阻断")
                    if connection.execute("SELECT changes()").fetchone()[0] != 1:
                        raise FileOrganizationExecutionError("人工复核状态未能唯一收敛")

                final_rows = connection.execute(
                    "SELECT state,side_effect_code FROM organize_plan_items WHERE plan_id=? ORDER BY ordinal",
                    (plan_id,),
                ).fetchall()
                states = [str(value["state"]) for value in final_rows]
                side_effects = [str(value["side_effect_code"]) for value in final_rows]
                if any(value in {"running", "unknown", "needs_manual", "planned"} for value in states):
                    raise FileOrganizationExecutionError("仍有未收敛项目；Profile 继续阻断")
                if states and all(value in {"succeeded_move", "succeeded_copy_source_retained"} for value in states):
                    final_state = "succeeded"
                elif (states and all(value == "failed_no_effect" for value in states)
                      and all(value in {"none", "temp_cleanup_confirmed"} for value in side_effects)):
                    final_state = "failed"
                else:
                    final_state = "partial"
                changed = connection.execute(
                    "UPDATE organize_plans SET state=?,terminal_reason_code='recovery_review_confirmed',"
                    "terminal_detail_safe=? WHERE plan_id=? AND profile_id=? "
                    "AND state IN ('running','cancel_requested','unknown','needs_manual')",
                    (final_state, "经人工确认的只读现场事实已记录；没有重试或补偿文件操作。",
                     plan_id, self.store.profile_id),
                ).rowcount
                if changed != 1:
                    raise FileOrganizationExecutionError("待复核计划状态未能唯一收敛")
                remaining = connection.execute(
                    "SELECT 1 FROM organize_plans WHERE profile_id=? "
                    "AND state IN ('running','cancel_requested','unknown','needs_manual') LIMIT 1",
                    (self.store.profile_id,),
                ).fetchone()
                profile_blocked_after = remaining is not None
            if time.monotonic() >= receipt[2]:
                raise FileOrganizationExecutionError("复核观察已过期；没有记录决定")
            details = {
                "decision": decision, "evidence_sha256": receipt[1],
                "review_receipt_sha256": hashlib.sha256(bytes.fromhex(evidence_sha256)).hexdigest(),
                "observed_outcome": str(observed["outcome"]),
                "item_outcomes": [{"item_id": str(item["item_id"]), "outcome": str(item["outcome"])}
                                  for item in observed["items"]],
                "resolved_facts": resolved_facts, "files_changed": False,
                "execution_resumed": False, "automatic_retry": False,
                "compensation_attempted": False,
                "profile_remains_blocked": profile_blocked_after,
            }
            connection.execute(
                "INSERT INTO organize_audit(profile_id,plan_id,item_id,actor_kind,action,decision,occurred_at_utc,details_json) "
                "VALUES (?,?,NULL,'recovery_reviewer','recovery_review_confirmed',?,?,?)",
                (self.store.profile_id, plan_id, decision, _utc_text(_utc_now()),
                 _canonical_json(details)),
            )
        return {"plan_id": plan_id, "outcome": str(observed["outcome"]),
                "decision": decision, "audit_recorded": True,
                "plan_state_changed": decision == "accept_observed_facts",
                "filesystem_changed": False, "profile_blocked": profile_blocked_after}

    def _assert_isolated_plan(self, plan: Mapping[str, object]) -> None:
        if self._product_activation_key is not None:
            with self._lock:
                if not self._product_active or self.latched or str(plan["profile_id"]) != self.store.profile_id:
                    raise FileOrganizationExecutionError("正式执行门禁未启用")
                with self.store.transaction() as connection:
                    source, destination = self.planner._snapshots_from_plan(plan, connection=connection)
                    self.planner._assert_grants_current(
                        connection, source, destination, expected_skill_revision=int(plan["skill_revision"]))
            # Native preflight and each item still verify the bound directory and file identities.
            return
        if not self._allowlisted or str(plan["profile_id"]) != self.store.profile_id:
            raise FileOrganizationExecutionError("规划不属于当前隔离验证档案")
        source_rows = self.store.query(
            "SELECT canonical_path,volume_serial_hex,file_id_hex FROM organize_directories "
            "WHERE directory_id=? AND profile_id=?", (plan["source_directory_id"], plan["profile_id"]),
        )
        dest_rows = self.store.query(
            "SELECT canonical_path,volume_serial_hex,file_id_hex FROM organize_directories "
            "WHERE directory_id=? AND profile_id=?", (plan["destination_directory_id"], plan["profile_id"]),
        )
        if not source_rows or not dest_rows:
            raise FileOrganizationExecutionError("隔离目录授权记录缺失")
        for row in (source_rows[0], dest_rows[0]):
            path = ntpath.normcase(ntpath.normpath(str(row["canonical_path"])))
            identity = FileIdentity(str(row["volume_serial_hex"]), str(row["file_id_hex"]))
            if self._allowlisted.get(path) != identity:
                raise FileOrganizationExecutionError("规划目录不在经句柄核验的隔离白名单内")

    def _claim(self, plan_id: str, ticket_hash: str, *, deadline: float | None = None) -> None:
        self.planner.assert_search_guard(plan_id)
        now = _utc_text(_utc_now())
        with self.store.transaction() as connection:
            if not self.enabled:
                raise FileOrganizationExecutionError("执行门禁已关闭")
            self.planner._assert_profile_recovery_clear(connection)
            if self.latched:
                raise FileOrganizationExecutionError("文件句柄安全锁存已触发；没有领取执行票据")
            if deadline is not None and time.monotonic() >= deadline:
                raise FileOrganizationExecutionError("文件整理批次超过 120 秒；没有开始文件操作")
            plan = connection.execute(
                "SELECT * FROM organize_plans WHERE plan_id=? AND profile_id=?", (plan_id, self.store.profile_id)
            ).fetchone()
            items = connection.execute(
                "SELECT * FROM organize_plan_items WHERE plan_id=? ORDER BY ordinal", (plan_id,)
            ).fetchall()
            if plan is None or plan["state"] != "ready" or plan["claimed_at_utc"] is not None:
                raise FileOrganizationExecutionError("规划票据已消费、失效或状态不允许执行")
            if _parse_utc(str(plan["expires_at_utc"])) <= _utc_now():
                raise FileOrganizationExecutionError("执行确认票据已过期")
            stored_hash = str(plan["ticket_hash_sha256"] or "")
            if not stored_hash or not hmac.compare_digest(stored_hash, ticket_hash):
                raise FileOrganizationExecutionError("执行确认票据与此规划不匹配")
            if self.latched:
                raise FileOrganizationExecutionError("文件句柄安全锁存已触发；没有启动文件操作")
            if self.planner._recompute_plan_digest(plan, items, connection=connection) != str(plan["plan_digest_sha256"]):
                raise FileOrganizationExecutionError("规划摘要已变化；没有启动文件操作")
            source, destination = self.planner._snapshots_from_plan(plan, connection=connection)
            self.planner._assert_grants_current(connection, source, destination,
                                                expected_skill_revision=int(plan["skill_revision"]))
            changed = connection.execute(
                "UPDATE organize_plans SET state='running',claimed_at_utc=? "
                "WHERE plan_id=? AND state='ready' AND claimed_at_utc IS NULL",
                (now, plan_id),
            ).rowcount
            if changed != 1:
                raise FileOrganizationExecutionError("执行票据未能唯一领取")
            from .file_organization_store import PROCESS_INSTANCE
            import os
            connection.execute("INSERT INTO organize_execution_owners VALUES (?,?,?)",
                               (plan_id, PROCESS_INSTANCE, os.getpid()))
            connection.execute(
                "INSERT INTO organize_audit(profile_id,plan_id,actor_kind,action,decision,occurred_at_utc,details_json) "
                "VALUES (?,?,'user','execution_ticket_claimed','running',?,?)",
                (self.store.profile_id, plan_id, now,
                 _canonical_json({"digest": str(plan["plan_digest_sha256"]),
                                  "ticket_hash": stored_hash})),
            )

    def _run_item(self, plan_id: str, item_id: str, ticket_hash: str,
                  cancel_event: threading.Event, *, deadline: float) -> None:
        if self.latched or not self.enabled:
            raise _StopPlan("process safety latch is active")
        plan, items = self.planner._load_plan(plan_id)
        item = next(row for row in items if str(row["item_id"]) == item_id)
        source, destination = self.planner._snapshots_from_plan(plan)
        source_path = str(self.planner._directory_record(source)["canonical_path"])
        destination_path = str(self.planner._directory_record(destination)["canonical_path"])
        source_parts = _json_parts(item["source_relative_parts_json"])
        target_parts = _json_parts(item["target_relative_parts_json"])
        source_root_id = FileIdentity(str(item["source_root_volume_hex"]),
                                      str(item["source_root_file_id_hex"]))
        source_parent_id = FileIdentity(str(item["source_parent_volume_hex"]),
                                        str(item["source_parent_file_id_hex"]))
        source_file_id = FileIdentity(str(item["source_file_volume_hex"]),
                                      str(item["source_file_id_hex"]))
        destination_root_id = FileIdentity(str(item["destination_root_volume_hex"]),
                                           str(item["destination_root_file_id_hex"]))
        target_leaf = target_parts[-1]
        category = target_parts[0]
        created_identity: FileIdentity | None = None
        created_directory = False
        intent_started = False
        operation_result: dict[str, object] | None = None

        def phase_callback(phase: str, *, cleanup_phase: bool = False) -> None:
            try:
                self._set_phase(plan_id, item_id, phase, source, destination,
                                cleanup_phase=cleanup_phase)
            except (FileOrganizationStoreError, sqlite3.Error) as exc:
                self._latch("execution phase ledger could not be durably confirmed")
                setattr(exc, "stop_file_actions", True)
                setattr(exc, "outcome_unknown", True)
                raise

        try:
            self._require_before_deadline(deadline)
            with ExitStack() as stack:
                source_root = stack.enter_context(self.fs.open_directory(source_path, source_root_id))
                source_parent_context = (self.fs.open_directory_relative(
                    source_root, source_parts[:-1], source_parent_id
                ) if source_parts[:-1] else nullcontext(source_root))
                source_parent = stack.enter_context(source_parent_context)
                with self.fs.open_directory(destination_path, destination_root_id) as destination_root:
                    target_parent, category_exists = self._open_or_check_target(
                        destination_root, item, category, target_leaf
                    )
                    try:
                        # Check the same source handle facts immediately before the
                        # durable operation-intent linearization transaction.
                        with self.fs.open_file(source_parent, source_parts[-1], source_file_id, 0x80) as source_check:
                            facts = self.fs.file_facts(source_check)
                        if (facts["size"] != int(item["source_size_bytes"])
                                or facts["modified_ns"] != int(item["source_modified_ns"])):
                            raise FileOrganizationExecutionError("来源文件属性与已确认规划不一致")
                        if cancel_event.is_set():
                            raise _StopPlan("cancel requested before item intent")
                        self._linearize_item(plan_id, item_id, ticket_hash)
                        intent_started = True

                        if not category_exists:
                            self._set_phase(plan_id, item_id, "creating_directory", source, destination)
                            # A short committed authorization gate linearizes this
                            # native create. Revocation blocks later steps; it does
                            # not hold SQLite's write lock during filesystem I/O.
                            try:
                                with self._chunk_guard(plan_id, item_id, ticket_hash,
                                                       cancel_event=cancel_event, deadline=deadline) as operation_connection:
                                    created_handle, created_identity = self.fs.create_directory(
                                        destination_root, category
                                    )
                                    created_directory = True
                                    self._record_created_directory(
                                        plan_id, item_id, created_identity, connection=operation_connection
                                    )
                            except BaseException as create_error:
                                if created_directory:
                                    setattr(create_error, "known_directory_side_effect", True)
                                    setattr(create_error, "operation_result", {
                                        "state": "unknown", "side_effect": "directory_created",
                                        "known_directory_side_effect": True,
                                    })
                                raise
                            try:
                                target_parent = self.fs.open_directory_relative(
                                    destination_root, (category,), created_identity, leaf_access=_FILE_ADD_FILE
                                )
                            finally:
                                created_handle.close()
                        assert target_parent is not None
                        if cancel_event.is_set():
                            raise _StopPlan("cancel requested before native operation")
                        phase_callback(
                            "moving" if str(item["operation_mode"]) == "same_volume_move"
                            else "creating_temp"
                        )
                        if str(item["operation_mode"]) == "same_volume_move":
                            with self._chunk_guard(plan_id, item_id, ticket_hash,
                                                   cancel_event=cancel_event, deadline=deadline) as operation_connection:
                                identity = self.fs.move_same_volume(
                                    source_parent, source_parts[-1], source_file_id, target_parent, target_leaf,
                                    expected_size=int(item["source_size_bytes"]),
                                    expected_modified_ns=int(item["source_modified_ns"]),
                                )
                                operation_result = {
                                    "state": "succeeded_move", "side_effect": "same_volume_move_published",
                                    "identity": identity, "source_retained": False,
                                }
                                self._record_operation_progress(
                                    plan_id, item_id, "same_volume_move_published", operation_result,
                                    connection=operation_connection,
                                )
                        else:
                            phase_callback("copying")
                            operation_result = self.fs.copy_cross_volume(
                                source_parent, source_parts[-1], source_file_id,
                                target_parent, target_leaf, cancel_event,
                                chunk_guard=lambda: self._chunk_guard(
                                    plan_id, item_id, ticket_hash, cancel_event=cancel_event, deadline=deadline
                                ),
                                phase_callback=lambda phase: phase_callback(
                                    phase, cleanup_phase=(phase == "cleaning_temp")
                                ),
                                expected_size=int(item["source_size_bytes"]),
                                expected_modified_ns=int(item["source_modified_ns"]),
                                before_chunk=lambda: self._require_before_deadline(deadline),
                                progress_callback=lambda code, facts, connection=None: self._record_operation_progress(
                                    plan_id, item_id, code, facts, connection=connection
                                ),
                            )
                    finally:
                        if target_parent is not None:
                            target_parent.close()
            self._record_item_outcome(plan_id, item_id, operation_result or {}, None)
        except BaseException as exc:
            if isinstance(exc, (KeyboardInterrupt, SystemExit)):
                self._latch("execution interrupted by process control")
                raise
            if isinstance(exc, FileOrganizationExecutionError) and "not started" in str(exc):
                # No item operation was linearized; caller will settle it as
                # failed_no_effect only after independent records show no effect.
                raise
            if getattr(exc, "stop_file_actions", False):
                if operation_result and not getattr(exc, "operation_result", None):
                    observed = dict(operation_result)
                    observed["state"] = "unknown"
                    setattr(exc, "operation_result", observed)
                if created_directory:
                    setattr(exc, "known_directory_side_effect", True)
                    if not getattr(exc, "operation_result", None):
                        setattr(exc, "operation_result", {
                            "state": "unknown", "side_effect": "directory_created",
                            "known_directory_side_effect": True,
                        })
                self._latch("operation progress or execution phase is uncertain")
                raise
            if isinstance(exc, StoreOutcomeUnknown):
                if operation_result and not getattr(exc, "operation_result", None):
                    observed = dict(operation_result)
                    observed["state"] = "unknown"
                    setattr(exc, "operation_result", observed)
                if created_directory:
                    setattr(exc, "known_directory_side_effect", True)
                    if not getattr(exc, "operation_result", None):
                        setattr(exc, "operation_result", {
                            "state": "unknown", "side_effect": "directory_created",
                            "known_directory_side_effect": True,
                        })
                self._latch("sidecar transaction outcome is unknown")
                raise
            if isinstance(exc, _StopPlan):
                if not intent_started:
                    raise
                stopped = FileOrganizationWindowsError(
                    "本项目在文件操作开始前收到停止请求",
                    outcome_unknown=False,
                    operation_result={"state": "failed_no_effect", "side_effect": "none"},
                )
                if created_directory:
                    setattr(stopped, "known_directory_side_effect", True)
                raise stopped from exc
            if getattr(exc, "outcome_unknown", False):
                self._latch("native file operation outcome is unknown")
            if operation_result and not getattr(exc, "operation_result", None):
                observed = dict(operation_result)
                observed["state"] = "unknown"
                setattr(exc, "operation_result", observed)
            if created_directory and not getattr(exc, "outcome_unknown", False):
                # A created category directory is a durable side effect and is
                # never silently removed as compensation.
                setattr(exc, "known_directory_side_effect", True)
            raise

    def _open_or_check_target(self, destination_root: object, item: Mapping[str, object], category: str,
                              target_leaf: str) -> tuple[object | None, bool]:
        entries = self.fs.enumerate_directory(destination_root)
        case_sensitive = self.fs.directory_case_sensitive(destination_root.handle)
        matches = [entry for entry in entries if entry.name == category if case_sensitive]
        if not case_sensitive:
            matches = [entry for entry in entries if entry.name.casefold() == category.casefold()]
        saved_volume = item["destination_parent_volume_hex"]
        saved_file_id = item["destination_parent_file_id_hex"]
        if saved_volume is None or saved_file_id is None:
            if matches:
                raise FileOrganizationExecutionError("已确认规划后目标分类目录出现；需重新规划")
            return None, False
        expected = FileIdentity(str(saved_volume), str(saved_file_id))
        if (len(matches) != 1 or not matches[0].is_directory or matches[0].identity != expected
                or matches[0].attributes & 0x400):
            raise FileOrganizationExecutionError("目标分类目录与已确认规划不一致")
        target_parent = self.fs.open_directory_relative(destination_root, (matches[0].name,), expected,
                                                        leaf_access=_FILE_ADD_FILE)
        try:
            child_entries = self.fs.enumerate_directory(target_parent)
            child_case = self.fs.directory_case_sensitive(target_parent.handle)
            conflict = any(entry.name == target_leaf for entry in child_entries) if child_case else any(
                entry.name.casefold() == target_leaf.casefold() for entry in child_entries
            )
            if conflict:
                target_parent.close()
                raise FileOrganizationExecutionError("目标位置出现同名项目；不会覆盖")
            if FileIdentity(str(item["source_parent_volume_hex"]),
                             str(item["source_parent_file_id_hex"])) == expected:
                target_parent.close()
                raise FileOrganizationExecutionError("来源与目标父目录相同；拒绝改名")
            return target_parent, True
        except BaseException:
            if not getattr(target_parent, "_attempted", False):
                target_parent.close()
            raise

    def _linearize_item(self, plan_id: str, item_id: str, ticket_hash: str) -> None:
        now = _utc_text(_utc_now())
        with self.store.transaction() as connection:
            plan = connection.execute("SELECT * FROM organize_plans WHERE plan_id=? AND profile_id=?",
                                      (plan_id, self.store.profile_id)).fetchone()
            rows = connection.execute("SELECT * FROM organize_plan_items WHERE plan_id=? ORDER BY ordinal",
                                      (plan_id,)).fetchall()
            if plan is None or plan["state"] != "running" or plan["claimed_at_utc"] is None:
                raise _StopPlan("plan no longer running")
            if not hmac.compare_digest(str(plan["ticket_hash_sha256"] or ""), ticket_hash):
                raise _StopPlan("claimed ticket changed")
            if _parse_utc(str(plan["expires_at_utc"])) <= _utc_now():
                raise _StopPlan("plan expired before this item")
            if self.latched:
                raise _StopPlan("process safety latch is active")
            if self.planner._recompute_plan_digest(plan, rows, connection=connection) != str(plan["plan_digest_sha256"]):
                raise _StopPlan("plan digest changed")
            source, dest = self.planner._snapshots_from_plan(plan, connection=connection)
            self.planner._assert_grants_current(connection, source, dest,
                                                expected_skill_revision=int(plan["skill_revision"]))
            item = connection.execute("SELECT state FROM organize_plan_items WHERE item_id=? AND plan_id=?",
                                      (item_id, plan_id)).fetchone()
            if item is None or item["state"] != "planned":
                raise _StopPlan("item no longer planned")
            connection.execute(
                "UPDATE organize_plan_items SET state='running',phase='preflight',side_effect_code='intent_recorded',"
                "operation_started_at_utc=?,updated_at_utc=? WHERE item_id=? AND plan_id=? AND state='planned'",
                (now, now, item_id, plan_id),
            )
            if connection.execute("SELECT changes()").fetchone()[0] != 1:
                raise _StopPlan("item intent was not unique")
            self._audit(connection, plan_id, item_id, "operation_started", "running",
                        {"source_grant_revision": source.revision,
                         "destination_grant_revision": dest.revision,
                         "skill_revision": int(plan["skill_revision"])})

    def _set_phase(self, plan_id: str, item_id: str, phase: str, source: object,
                   destination: object, *, cleanup_phase: bool = False) -> None:
        if not cleanup_phase:
            self.planner.assert_search_guard(plan_id)
        if phase not in {"moving", "creating_directory", "creating_temp", "copying",
                         "flushing_temp", "verifying_temp", "publishing", "cleaning_temp"}:
            raise FileOrganizationExecutionError("illegal execution phase")
        now = _utc_text(_utc_now())
        with self.store.transaction() as connection:
            plan = connection.execute("SELECT state,skill_revision FROM organize_plans WHERE plan_id=?",
                                      (plan_id,)).fetchone()
            allowed_state = plan is not None and (
                plan["state"] == "running"
                or (cleanup_phase and phase == "cleaning_temp" and plan["state"] == "cancel_requested")
            )
            if not allowed_state:
                raise _StopPlan("plan stop requested")
            if not cleanup_phase:
                self.planner._assert_grants_current(connection, source, destination,
                                                    expected_skill_revision=int(plan["skill_revision"]))
            connection.execute("UPDATE organize_plan_items SET phase=?,updated_at_utc=? "
                                "WHERE item_id=? AND plan_id=? AND state='running'",
                                (phase, now, item_id, plan_id))
            if connection.execute("SELECT changes()").fetchone()[0] != 1:
                raise StoreOutcomeUnknown("execution phase could not be associated with the active item")
            self._audit(connection, plan_id, item_id, "operation_phase", phase, {})

    @contextmanager
    def _chunk_guard(self, plan_id: str, item_id: str, ticket_hash: str, *,
                     cancel_event: threading.Event | None = None,
                     deadline: float | None = None) -> Iterator[object]:
        with self.planner.search_operation_guard(plan_id):
            with self._chunk_guard_locked(plan_id, item_id, ticket_hash,
                                          cancel_event=cancel_event, deadline=deadline) as connection:
                yield connection

    @contextmanager
    def _chunk_guard_locked(self, plan_id: str, item_id: str, ticket_hash: str, *,
                            cancel_event: threading.Event | None = None,
                            deadline: float | None = None) -> Iterator[object]:
        if self.latched:
            raise _StopPlan("process safety latch is active")
        if cancel_event is not None and cancel_event.is_set():
            raise _StopPlan("authorization or cancellation requested before next filesystem step")
        if deadline is not None and time.monotonic() >= deadline:
            self._timeout_requested(plan_id, cancel_event)
            raise _StopPlan("file-organize batch exceeded its 120 second limit")
        self.planner.assert_search_guard(plan_id)
        with self.store.transaction() as connection:
            plan = connection.execute("SELECT * FROM organize_plans WHERE plan_id=? AND profile_id=?",
                                      (plan_id, self.store.profile_id)).fetchone()
            if plan is None or plan["state"] != "running":
                raise _StopPlan("plan stopped during cross-volume copy")
            if not hmac.compare_digest(str(plan["ticket_hash_sha256"] or ""), ticket_hash):
                raise _StopPlan("ticket changed during cross-volume copy")
            if _parse_utc(str(plan["expires_at_utc"])) <= _utc_now():
                raise _StopPlan("plan expired during cross-volume copy")
            rows = connection.execute("SELECT * FROM organize_plan_items WHERE plan_id=? ORDER BY ordinal",
                                      (plan_id,)).fetchall()
            if self.planner._recompute_plan_digest(plan, rows, connection=connection) != str(plan["plan_digest_sha256"]):
                raise _StopPlan("plan digest changed during cross-volume copy")
            source, destination = self.planner._snapshots_from_plan(plan, connection=connection)
            self.planner._assert_grants_current(connection, source, destination,
                                                expected_skill_revision=int(plan["skill_revision"]))
            item = connection.execute("SELECT state FROM organize_plan_items WHERE item_id=?",
                                      (item_id,)).fetchone()
            if item is None or item["state"] != "running":
                raise _StopPlan("item stopped during cross-volume copy")
        # Commit the authorization snapshot before filesystem I/O. Revocations
        # notify the active plan after their own commit and stop later steps.
        if cancel_event is not None and cancel_event.is_set():
            raise _StopPlan("authorization or cancellation requested before next filesystem step")
        if self.latched:
            raise _StopPlan("process safety latch is active")
        if deadline is not None and time.monotonic() >= deadline:
            self._timeout_requested(plan_id, cancel_event)
            raise _StopPlan("file-organize batch exceeded its 120 second limit")
        yield None

    def _record_created_directory(self, plan_id: str, item_id: str, identity: FileIdentity,
                                  *, connection: object | None = None) -> None:
        now = _utc_text(_utc_now())
        def persist(db: object) -> None:
            cursor = db.execute(
                "UPDATE organize_plan_items SET phase='creating_directory',side_effect_code='directory_created',"
                "created_directory_identity_json=?,updated_at_utc=? WHERE item_id=? AND plan_id=? AND state='running'",
                (_canonical_json(identity.__dict__), now, item_id, plan_id),
            )
            if cursor.rowcount != 1:
                raise StoreOutcomeUnknown("created directory could not be recorded")
            self._audit(db, plan_id, item_id, "target_directory_created", "confirmed",
                        {"volume_serial_hex": identity.volume_serial_hex, "file_id_hex": identity.file_id_hex})
        try:
            if connection is not None:
                persist(connection)
            else:
                with self.store.transaction() as db:
                    persist(db)
        except BaseException as exc:
            self._latch("created directory could not be durably recorded")
            setattr(exc, "stop_file_actions", True)
            setattr(exc, "outcome_unknown", True)
            raise

    def _record_operation_progress(self, plan_id: str, item_id: str, event: str,
                                   facts: Mapping[str, object], *, connection: object | None = None) -> None:
        mapping = {
            "same_volume_move_published": ("moving", "same_volume_move_published"),
            "temp_created": ("creating_temp", "temp_created"),
            "temp_data_written": ("copying", "temp_data_written"),
            "temp_flushed": ("flushing_temp", "temp_flushed"),
            "temp_verified": ("verifying_temp", "temp_flushed"),
            "cross_volume_copy_published_source_retained": (
                "publishing", "cross_volume_copy_published_source_retained"
            ),
            "temp_cleanup_requested": ("cleaning_temp", "temp_cleanup_requested"),
            "temp_cleanup_confirmed": ("cleaning_temp", "temp_cleanup_confirmed"),
            "temp_cleanup_failed": ("cleaning_temp", "temp_cleanup_failed"),
        }
        if event not in mapping:
            raise FileOrganizationExecutionError("unrecognized file-operation progress event")
        phase, side_effect = mapping[event]
        identity = facts.get("identity") or facts.get("temp_identity")
        identity_json = (_canonical_json(identity.__dict__)
                         if isinstance(identity, FileIdentity) else None)
        temp_name = facts.get("temp_name")
        if temp_name is not None and (type(temp_name) is not str or len(temp_name) > 255):
            raise FileOrganizationExecutionError("temporary leaf name is invalid")
        byte_count = int(facts.get("bytes_copied", 0))
        if byte_count < 0:
            raise FileOrganizationExecutionError("copied byte count is invalid")
        digest = facts.get("sha256")
        if digest is not None and (type(digest) is not str or len(digest) != 64
                                   or any(ch not in "0123456789abcdef" for ch in digest)):
            raise FileOrganizationExecutionError("file digest is invalid")
        now = _utc_text(_utc_now())

        def persist(db: object) -> None:
            row = db.execute(
                "SELECT state FROM organize_plan_items WHERE plan_id=? AND item_id=?",
                (plan_id, item_id),
            ).fetchone()
            if row is None or row["state"] != "running":
                raise StoreOutcomeUnknown("active item disappeared while recording file progress")
            changed = db.execute(
                "UPDATE organize_plan_items SET phase=?,side_effect_code=?,"
                "temp_leaf_name=COALESCE(?,temp_leaf_name),bytes_copied=MAX(bytes_copied,?),"
                "source_sha256=COALESCE(?,source_sha256),"
                "destination_file_identity_json=COALESCE(?,destination_file_identity_json),"
                "updated_at_utc=? WHERE plan_id=? AND item_id=? AND state='running'",
                (phase, side_effect, temp_name, byte_count, digest,
                 identity_json if event in {"same_volume_move_published",
                                            "cross_volume_copy_published_source_retained"} else None,
                 now, plan_id, item_id),
            ).rowcount
            if changed != 1:
                raise StoreOutcomeUnknown("file progress could not be recorded exactly once")
            details: dict[str, object] = {"side_effect_code": side_effect,
                                          "bytes_copied": byte_count}
            if temp_name is not None:
                details["temp_leaf_name"] = temp_name
            if isinstance(identity, FileIdentity):
                details["file_identity"] = identity.__dict__
            if digest is not None:
                details["sha256"] = digest
            self._audit(db, plan_id, item_id, "file_operation_progress", event, details)

        try:
            if connection is not None:
                persist(connection)
            else:
                with self.store.transaction() as db:
                    persist(db)
        except BaseException as exc:
            self._latch("file side effect ledger could not be durably confirmed")
            setattr(exc, "stop_file_actions", True)
            setattr(exc, "outcome_unknown", True)
            raise

    def _record_item_outcome(self, plan_id: str, item_id: str,
                             result: Mapping[str, object], error: BaseException | None) -> None:
        state = str(result.get("state", ""))
        side_effect = str(result.get("side_effect", "unknown" if error else "none"))
        if state not in {"succeeded_move", "succeeded_copy_source_retained", "failed_no_effect", "unknown"}:
            state = "unknown" if error is None or getattr(error, "outcome_unknown", False) else "failed_no_effect"
        directory_created = bool(result.get("known_directory_side_effect")) or (
            side_effect == "directory_created"
        )
        if error is not None and getattr(error, "known_directory_side_effect", False):
            directory_created = True
        if directory_created and state == "failed_no_effect":
            state = "needs_manual"
            side_effect = "directory_created"
        if state == "succeeded_move":
            side_effect = "same_volume_move_published"
        elif state == "succeeded_copy_source_retained":
            side_effect = "cross_volume_copy_published_source_retained"
        elif state == "failed_no_effect" and side_effect not in {"none", "temp_cleanup_confirmed"}:
            state = "unknown"
        if side_effect == "temp_cleanup_failed" or getattr(error, "outcome_unknown", False):
            state = "unknown"
        if state == "unknown" and side_effect not in {
            "temp_cleanup_failed", "temp_cleanup_requested", "temp_created",
            "temp_data_written", "temp_flushed", "cross_volume_copy_published_source_retained",
            "same_volume_move_published", "directory_created",
        }:
            side_effect = "unknown"
        now = _utc_text(_utc_now())
        destination_identity = result.get("identity")
        if (destination_identity is None and side_effect in {
            "same_volume_move_published", "cross_volume_copy_published_source_retained"
        }):
            destination_identity = result.get("temp_identity")
        dest_json = _canonical_json(destination_identity.__dict__) if isinstance(destination_identity, FileIdentity) else None
        error_code = getattr(error, "ntstatus", None) if error is not None else None
        if error_code is None and error is not None:
            error_code = getattr(error, "winerror", None)
        with self.store.transaction() as connection:
            row = connection.execute("SELECT side_effect_code,created_directory_identity_json FROM organize_plan_items "
                                     "WHERE item_id=? AND plan_id=?", (item_id, plan_id)).fetchone()
            if row is None or row["side_effect_code"] == "unknown":
                raise StoreOutcomeUnknown("operation ledger state cannot be reconciled")
            existing_side_effect = str(row["side_effect_code"])
            if row["created_directory_identity_json"] is not None:
                directory_created = True
            if directory_created and state == "failed_no_effect":
                state = "needs_manual"
                side_effect = existing_side_effect if existing_side_effect != "intent_recorded" else "directory_created"
            if state == "unknown" and side_effect not in {
                "temp_cleanup_failed", "temp_cleanup_requested", "temp_created",
                "temp_data_written", "temp_flushed", "cross_volume_copy_published_source_retained",
                "same_volume_move_published", "directory_created",
            }:
                side_effect = "unknown"
            connection.execute(
                "UPDATE organize_plan_items SET state=?,phase='terminal',side_effect_code=?,"
                "destination_file_identity_json=COALESCE(?,destination_file_identity_json),"
                "source_sha256=COALESCE(?,source_sha256),destination_sha256=COALESCE(?,destination_sha256),"
                "bytes_copied=MAX(bytes_copied,?),error_class=?,error_code=?,operation_finished_at_utc=?,"
                "updated_at_utc=? WHERE item_id=? AND plan_id=? AND state IN ('planned','running')",
                (state, side_effect, dest_json, result.get("sha256"), result.get("sha256"),
                 int(result.get("bytes_copied", 0)), type(error).__name__ if error else None,
                 str(error_code) if error_code is not None else None, now, now, item_id, plan_id),
            )
            if connection.execute("SELECT changes()").fetchone()[0] != 1:
                raise StoreOutcomeUnknown("operation result could not be recorded exactly once")
            self._audit(connection, plan_id, item_id, "operation_finished", state,
                        {"side_effect_code": side_effect,
                         "bytes_copied": int(result.get("bytes_copied", 0)),
                         "error_class": type(error).__name__ if error else None,
                         "error_code": str(error_code) if error_code is not None else None,
                         "destination_identity": dest_json,
                         "temp_identity": (result.get("temp_identity").__dict__
                                           if isinstance(result.get("temp_identity"), FileIdentity) else None),
                         **source_retention_facts(state, {**result, "side_effect": side_effect})})
        if state == "unknown":
            self._latch("operation outcome unknown")

    def _outcome_from_exception(self, exc: BaseException) -> dict[str, object]:
        result = getattr(exc, "operation_result", None)
        outcome = dict(result) if isinstance(result, dict) else {}
        if getattr(exc, "known_directory_side_effect", False):
            outcome["known_directory_side_effect"] = True
        if getattr(exc, "outcome_unknown", False):
            outcome["state"] = "unknown"
            outcome.setdefault("side_effect", "unknown")
        elif not outcome:
            outcome.update(state="failed_no_effect", side_effect="none")
        return outcome

    def _mark_unstarted_not_attempted(self, plan_id: str) -> None:
        now = _utc_text(_utc_now())
        with self.store.transaction() as connection:
            plan = connection.execute("SELECT state FROM organize_plans WHERE plan_id=? AND profile_id=?",
                                      (plan_id, self.store.profile_id)).fetchone()
            if plan is None:
                raise StoreOutcomeUnknown("plan disappeared during execution")
            if plan["state"] not in {"running", "cancel_requested"}:
                raise StoreOutcomeUnknown("plan left an executable state before finalization")
            changed = connection.execute(
                "UPDATE organize_plan_items SET state='not_attempted',phase='terminal',updated_at_utc=? "
                "WHERE plan_id=? AND state='planned'", (now, plan_id),
            ).rowcount
            self._audit(connection, plan_id, None, "unstarted_items_settled", "not_attempted",
                        {"item_count": int(changed), "plan_state": str(plan["state"])})

    def _finalize(self, plan_id: str) -> ExecutionReceipt:
        now = _utc_text(_utc_now())
        with self.store.transaction() as connection:
            plan = connection.execute("SELECT state FROM organize_plans WHERE plan_id=? AND profile_id=?",
                                      (plan_id, self.store.profile_id)).fetchone()
            rows = connection.execute("SELECT state,side_effect_code FROM organize_plan_items "
                                      "WHERE plan_id=? ORDER BY ordinal", (plan_id,)).fetchall()
            if plan is None or not rows:
                raise StoreOutcomeUnknown("plan result could not be read")
            states = [str(row["state"]) for row in rows]
            side_effects = [str(row["side_effect_code"]) for row in rows]
            if "unknown" in states or "unknown" in side_effects or self._latched_reason:
                state = "unknown"
            elif all(value == "succeeded_move" for value in states):
                state = "succeeded"
            elif all(value == "succeeded_copy_source_retained" for value in states):
                state = "succeeded"
            elif all(value in {"succeeded_move", "succeeded_copy_source_retained"} for value in states):
                state = "succeeded"
            elif (states and all(value == "failed_no_effect" for value in states)
                  and all(value in {"none", "temp_cleanup_confirmed"} for value in side_effects)):
                state = "failed"
            else:
                state = "partial"
            changed = connection.execute(
                "UPDATE organize_plans SET state=?,terminal_reason_code=?,terminal_detail_safe=? "
                "WHERE plan_id=? AND profile_id=? AND state IN ('running','cancel_requested')",
                (state, "execution_outcome_" + state, "结果依逐项事实记录；未自动重试或补偿。", plan_id,
                 self.store.profile_id),
            ).rowcount
            if changed != 1:
                raise StoreOutcomeUnknown("plan terminal state was not committed exactly once")
            self._audit(connection, plan_id, None, "plan_execution_finished", state,
                        {"item_count": len(states), "unknown_count": states.count("unknown")})
            completed = sum(value.startswith("succeeded_") for value in states)
            failed = sum(value in {"failed_no_effect", "needs_manual", "unknown"} for value in states)
            not_attempted = states.count("not_attempted") + states.count("skipped_by_user") + states.count("skipped_conflict")
        status = {
            "succeeded": "已按逐项核验结果完成；跨卷项目保留原文件。",
            "partial": "部分项目已处理或未执行；请按逐项记录核对，不会自动补做。",
            "failed": "所有执行项目均确认未留下文件结果。",
            "unknown": "至少一项结果尚未确认；已停止后续操作，不会自动重试。",
        }[state]
        self.planner._session_sources.pop(plan_id, None)
        return ExecutionReceipt(plan_id, state, int(completed), int(failed), int(not_attempted), status)

    def _record_environment_rejection(self, plan_id: str, decision: str, error_code: int | None) -> None:
        # An audit is the only write on this path. Failure to record also rejects.
        try:
            with self.store.transaction() as connection:
                self._audit(connection, plan_id, None, "execution_environment_rejected", decision,
                            {"winerror": error_code, "file_operation_started": False})
        except (OSError, sqlite3.Error, FileOrganizationStoreError) as exc:
            raise FileOrganizationExecutionError("环境拒绝记录未能确认；没有开始文件操作。") from exc

    def _audit(self, connection: object, plan_id: str, item_id: str | None,
               action: str, decision: str, details: Mapping[str, object]) -> None:
        connection.execute(
            "INSERT INTO organize_audit(profile_id,plan_id,item_id,actor_kind,action,decision,occurred_at_utc,details_json) "
            "VALUES (?,?,?,'system',?,?,?,?)",
            (self.store.profile_id, plan_id, item_id, action, decision, _utc_text(_utc_now()), _canonical_json(details)),
        )

    def _latch(self, reason: str) -> None:
        PROCESS_SAFETY_LATCH.trip(reason)
        with self._lock:
            if self._latched_reason is None:
                self._latched_reason = reason
            for event in self._active.values():
                event.set()

    @staticmethod
    def _require_before_deadline(deadline: float) -> None:
        if time.monotonic() >= deadline:
            raise _StopPlan("file-organize batch exceeded its 120 second limit")

    def _timeout_requested(self, plan_id: str, event: threading.Event | None) -> None:
        if event is not None:
            event.set()
        self._record_batch_timeout(plan_id)

    def _record_batch_timeout(self, plan_id: str) -> None:
        now = _utc_text(_utc_now())
        try:
            with self.store.transaction() as connection:
                row = connection.execute(
                    "SELECT state FROM organize_plans WHERE plan_id=? AND profile_id=?",
                    (plan_id, self.store.profile_id),
                ).fetchone()
                if row is None or row["state"] not in {"running", "cancel_requested"}:
                    return
                already_recorded = connection.execute(
                    "SELECT 1 FROM organize_audit WHERE plan_id=? AND action='batch_deadline_reached' LIMIT 1",
                    (plan_id,),
                ).fetchone()
                if already_recorded is not None:
                    return
                if row["state"] == "running":
                    connection.execute(
                        "UPDATE organize_plans SET state='cancel_requested',cancel_requested_at_utc=? "
                        "WHERE plan_id=? AND state='running'", (now, plan_id),
                    )
                self._audit(connection, plan_id, None, "batch_deadline_reached", "stopped_no_retry",
                            {"deadline_seconds": int(MAX_BATCH_SECONDS), "automatic_retry": False})
        except BaseException:
            self._latch("batch timeout could not be durably recorded")
            raise


class _StopPlan(FileOrganizationExecutionError):
    pass
