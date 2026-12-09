"""Fail-closed execution service for explicitly isolated file-organize runs.

This module is not registered in ordinary product sessions. The default gate is
closed, and an enabled instance is restricted to exact, handle-verified roots
provided by a controlled validation harness.
"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
from dataclasses import dataclass
import hashlib
import hmac
import json
import ntpath
import os
import sqlite3
import threading
from typing import Iterator, Mapping, Sequence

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
    _FILE_ADD_FILE,
    _FILE_ADD_SUBDIRECTORY,
)


class FileOrganizationExecutionError(RuntimeError):
    pass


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
                 allowed_roots: Sequence[str] = ()) -> None:
        self.planner = planner
        self.fs = filesystem
        self.store = store
        self._enabled = execution_enabled is True
        self._lock = threading.RLock()
        self._active: dict[str, threading.Event] = {}
        self._latched_reason: str | None = None
        self._allowlisted: dict[str, FileIdentity] = {}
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
        return self._enabled and self._latched_reason is None and not PROCESS_SAFETY_LATCH.latched

    @property
    def active_count(self) -> int:
        with self._lock:
            return len(self._active)

    @property
    def status(self) -> str:
        if not self._enabled:
            return "文件整理执行能力当前关闭；没有操作文件。"
        if self._latched_reason:
            return "执行状态未能确认；本进程已停止后续文件操作。"
        if PROCESS_SAFETY_LATCH.latched:
            return "文件句柄状态未能确认；执行能力锁定至应用进程退出。"
        return "受控隔离执行已就绪；仅对明确登记的合成目录有效。"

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
        if not self.enabled:
            raise FileOrganizationExecutionError(self.status)
        if self.store.faulted:
            raise FileOrganizationExecutionError("执行记录状态异常；没有开始文件操作")
        if type(ticket) is not str or len(ticket) != 64:
            raise FileOrganizationExecutionError("执行确认票据格式无效")
        try:
            token = bytes.fromhex(ticket)
        except ValueError as exc:
            raise FileOrganizationExecutionError("执行确认票据格式无效") from exc
        ticket_hash = hashlib.sha256(token).hexdigest()

        self.planner.preflight_plan(plan_id)
        plan, items = self.planner._load_plan(plan_id)
        self._assert_isolated_plan(plan)
        event = threading.Event()
        with self._lock:
            if plan_id in self._active:
                raise FileOrganizationExecutionError("此规划已在处理中")
            self._active[plan_id] = event
        try:
            self._claim(plan_id, ticket_hash)
            for item in items:
                item_id = str(item["item_id"])
                latest_plan, latest_items = self.planner._load_plan(plan_id)
                latest = next((row for row in latest_items if str(row["item_id"]) == item_id), None)
                if latest is None or str(latest["state"]) != "planned":
                    continue
                if event.is_set() or str(latest_plan["state"]) == "cancel_requested":
                    break
                try:
                    self._run_item(plan_id, item_id, ticket_hash, event)
                except _StopPlan:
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
            self._mark_unstarted_not_attempted(plan_id)
            return self._finalize(plan_id)
        finally:
            with self._lock:
                self._active.pop(plan_id, None)

    def incomplete_readonly(self) -> tuple[dict[str, object], ...]:
        """Report interrupted plans without resuming, cleaning, or mutating them."""
        rows = self.store.query(
            "SELECT plan_id,state,terminal_reason_code FROM organize_plans "
            "WHERE profile_id=? AND state IN ('running','cancel_requested','unknown','needs_manual') "
            "ORDER BY created_at_utc,plan_id", (self.store.profile_id,),
        )
        return tuple({"plan_id": str(row["plan_id"]), "state": str(row["state"]),
                      "reason": str(row["terminal_reason_code"] or "restart_review_required"),
                      "automatic_resume": False} for row in rows)

    def _assert_isolated_plan(self, plan: Mapping[str, object]) -> None:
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

    def _claim(self, plan_id: str, ticket_hash: str) -> None:
        now = _utc_text(_utc_now())
        with self.store.transaction() as connection:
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
            if self.planner._recompute_plan_digest(plan, items) != str(plan["plan_digest_sha256"]):
                raise FileOrganizationExecutionError("规划摘要已变化；没有启动文件操作")
            source, destination = self.planner._snapshots_from_plan(plan)
            self.planner._assert_grants_current(connection, source, destination,
                                                expected_skill_revision=int(plan["skill_revision"]))
            changed = connection.execute(
                "UPDATE organize_plans SET state='running',claimed_at_utc=? "
                "WHERE plan_id=? AND state='ready' AND claimed_at_utc IS NULL",
                (now, plan_id),
            ).rowcount
            if changed != 1:
                raise FileOrganizationExecutionError("执行票据未能唯一领取")
            connection.execute(
                "INSERT INTO organize_audit(profile_id,plan_id,actor_kind,action,decision,occurred_at_utc,details_json) "
                "VALUES (?,?,'user','execution_ticket_claimed','running',?,?)",
                (self.store.profile_id, plan_id, now,
                 _canonical_json({"digest": str(plan["plan_digest_sha256"]),
                                  "ticket_hash": stored_hash})),
            )

    def _run_item(self, plan_id: str, item_id: str, ticket_hash: str,
                  cancel_event: threading.Event) -> None:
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
        source_parent_path = _join(source_path, source_parts[:-1])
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
            with self.fs.open_directory(source_parent_path, source_parent_id) as source_parent:
                with self.fs.open_directory(destination_path, destination_root_id) as destination_root:
                    target_parent, category_exists = self._open_or_check_target(
                        destination_root, destination_path, item, category, target_leaf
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
                            # Hold the authorization write transaction across the
                            # native create. A concurrent revocation linearizes
                            # either before this operation (and blocks it) or
                            # after the operation has completed.
                            try:
                                with self._chunk_guard(plan_id, item_id, ticket_hash) as operation_connection:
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
                                target_parent = self.fs.open_directory(
                                    _join(destination_path, (category,)), created_identity,
                                    leaf_access=_FILE_ADD_FILE,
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
                            with self._chunk_guard(plan_id, item_id, ticket_hash) as operation_connection:
                                identity = self.fs.move_same_volume(
                                    source_parent, source_parts[-1], source_file_id, target_parent, target_leaf,
                                    expected_size=int(item["source_size_bytes"]),
                                    expected_modified_ns=int(item["source_modified_ns"]),
                                )
                                operation_result = {
                                    "state": "succeeded_move", "side_effect": "same_volume_move_published",
                                    "identity": identity,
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
                                chunk_guard=lambda: self._chunk_guard(plan_id, item_id, ticket_hash),
                                phase_callback=lambda phase: phase_callback(
                                    phase, cleanup_phase=(phase == "cleaning_temp")
                                ),
                                expected_size=int(item["source_size_bytes"]),
                                expected_modified_ns=int(item["source_modified_ns"]),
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

    def _open_or_check_target(self, destination_root: object, destination_path: str,
                              item: Mapping[str, object], category: str,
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
        target_parent = self.fs.open_directory(_join(destination_path, (matches[0].name,)), expected,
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
            if self.planner._recompute_plan_digest(plan, rows) != str(plan["plan_digest_sha256"]):
                raise _StopPlan("plan digest changed")
            source, dest = self.planner._snapshots_from_plan(plan)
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
    def _chunk_guard(self, plan_id: str, item_id: str, ticket_hash: str) -> Iterator[object]:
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
            if self.planner._recompute_plan_digest(plan, rows) != str(plan["plan_digest_sha256"]):
                raise _StopPlan("plan digest changed during cross-volume copy")
            source, destination = self.planner._snapshots_from_plan(plan)
            self.planner._assert_grants_current(connection, source, destination,
                                                expected_skill_revision=int(plan["skill_revision"]))
            item = connection.execute("SELECT state FROM organize_plan_items WHERE item_id=?",
                                      (item_id,)).fetchone()
            if item is None or item["state"] != "running":
                raise _StopPlan("item stopped during cross-volume copy")
            yield connection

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
        elif state == "failed_no_effect" and side_effect not in {
            "none", "temp_cleanup_confirmed", "temp_cleanup_requested", "temp_cleanup_failed"
        }:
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
                         "source_retained": bool(result.get("source_retained", False))})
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

    def _audit(self, connection: object, plan_id: str, item_id: str | None,
               action: str, decision: str, details: Mapping[str, object]) -> None:
        connection.execute(
            "INSERT INTO organize_audit(profile_id,plan_id,item_id,actor_kind,action,decision,occurred_at_utc,details_json) "
            "VALUES (?,?,?,'system',?,?,?,?)",
            (self.store.profile_id, plan_id, item_id, action, decision, _utc_text(_utc_now()), _canonical_json(details)),
        )

    def _latch(self, reason: str) -> None:
        with self._lock:
            if self._latched_reason is None:
                self._latched_reason = reason
            for event in self._active.values():
                event.set()


class _StopPlan(FileOrganizationExecutionError):
    pass
