"""Deterministic, sidecar-backed plans for the controlled file-organizing layer.

Planning never reads file bodies or performs filesystem writes. Every object
fact used here is obtained through the native handle-relative layer.
"""
from __future__ import annotations

from contextlib import ExitStack, contextmanager, nullcontext
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
import re
import time
import uuid
from typing import Any, Mapping, Sequence

from .file_organization_permissions import (
    FileOrganizationAuthorizationError,
    FileOrganizationPermissions,
    GrantSnapshot,
)
from .file_organization_store import FileOrganizationStore
from .file_organization_windows import (
    FileIdentity as NativeFileIdentity,
    FileOrganizationWindowsError,
    WindowsFileSystem,
    _FILE_ADD_FILE,
)


PLAN_TTL_SECONDS = 300
MAX_ITEMS = 100
MAX_FILE_BYTES = 512 * 1024 * 1024
MAX_CROSS_VOLUME_BYTES = 2 * 1024 * 1024 * 1024
MIN_FREE_SPACE_MARGIN = 64 * 1024 * 1024


def _required_destination_free_bytes(planned_bytes: int) -> int:
    if planned_bytes <= 0:
        return 0
    margin = max(MIN_FREE_SPACE_MARGIN, (planned_bytes * 5 + 99) // 100)
    return planned_bytes + margin
MAX_RELATIVE_UTF16_UNITS = 30_000
RULE_VERSION = "extension-folder-v1"


class FileOrganizationPlanError(RuntimeError):
    pass


@dataclass(frozen=True)
class PreparedPlan:
    plan_id: str
    profile_id: str
    digest_sha256: str
    state: str
    created_at_utc: str
    expires_at_utc: str
    item_count: int
    status: str


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _utc_text(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _parse_utc(value: str) -> datetime:
    """Parse a persisted instant only when it carries an explicit timezone."""
    if type(value) is not str or not value or value != value.strip():
        raise ValueError("invalid UTC timestamp")
    text = value[:-1] + "+00:00" if value.endswith("Z") else value
    parsed = datetime.fromisoformat(text)
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("timestamp has no explicit timezone")
    return parsed.astimezone(timezone.utc)


def _canonical_json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _hex_u64(value: int) -> str:
    number = int(value)
    if number < 0 or number >= 1 << 64:
        raise FileOrganizationPlanError("源身份不符合完整 Windows 卷身份格式")
    return f"{number:016x}"


def _native_file_identity(identity: object) -> NativeFileIdentity:
    """Map Windows Python stat identities losslessly; fail closed on overflow."""
    device = getattr(identity, "device", None)
    inode = getattr(identity, "inode", None)
    if type(device) is not int or type(inode) is not int or inode < 0 or inode >= 1 << 128:
        raise FileOrganizationPlanError("搜索结果未提供可无损映射的完整文件身份")
    try:
        return NativeFileIdentity(_hex_u64(device), inode.to_bytes(16, "little", signed=False).hex())
    except (OverflowError, ValueError) as exc:
        raise FileOrganizationPlanError("搜索结果文件身份无法无损映射") from exc


def _native_directory_identity(identity: object) -> NativeFileIdentity:
    return _native_file_identity(identity)


def _safe_parts(value: object, fs: WindowsFileSystem) -> tuple[str, ...]:
    if not isinstance(value, (tuple, list)) or not value:
        raise FileOrganizationPlanError("来源相对位置为空或格式异常")
    parts = tuple(fs._check_component(str(part)) for part in value)
    if sum(len(part.encode("utf-16-le")) // 2 + 1 for part in parts) > MAX_RELATIVE_UTF16_UNITS:
        raise FileOrganizationPlanError("来源相对位置超出当前长度限制")
    return parts


def _decode_parts(value: str, fs: WindowsFileSystem) -> tuple[str, ...]:
    try:
        parsed = json.loads(value)
    except (TypeError, json.JSONDecodeError) as exc:
        raise ValueError("persisted relative path is invalid") from exc
    return _safe_parts(parsed, fs)


def _extension_category(filename: str, fs: WindowsFileSystem) -> str:
    suffix = os.path.splitext(filename)[1].casefold().lstrip(".")
    category = re.sub(r"[^a-z0-9_-]", "_", suffix)[:40] or "other"
    return fs._check_component(category)


def _case_key(name: str, case_sensitive: bool) -> str:
    return name if case_sensitive else name.casefold()


class FileOrganizationPlanner:
    """Build, verify and persist immutable authorization-bound plans."""

    def __init__(self, store: FileOrganizationStore,
                 permissions: FileOrganizationPermissions,
                 filesystem: WindowsFileSystem) -> None:
        self.store = store
        self.permissions = permissions
        self.fs = filesystem
        # Search provenance is session-scoped. A persisted plan without its live
        # source-search session can only be inspected, never executed.
        self._session_sources: dict[str, tuple[object, int]] = {}

    def prepare_from_search(self, search_adapter: object, source_grant_id: str,
                            destination_grant_id: str) -> PreparedPlan:
        """Bind the accepted read-only search plan to explicit organize grants."""
        if self.store.faulted:
            raise FileOrganizationPlanError("整理记录状态异常，不能生成规划")
        self._assert_profile_recovery_clear()
        context = getattr(search_adapter, "_organization_plan_context", None)
        public_items = tuple(getattr(search_adapter, "organization_plan", ()))
        # FileSearchAdapter exposes organization_plan as a property. A callable
        # here is rejected rather than guessed at, to avoid a stale UI snapshot.
        if callable(public_items):
            public_items = tuple(public_items())
        state = str(getattr(search_adapter, "organization_plan_state", ""))
        if callable(getattr(search_adapter, "organization_plan_state", None)):
            state = str(search_adapter.organization_plan_state)
        if state != "ready" or not isinstance(context, dict):
            raise FileOrganizationPlanError("当前搜索规划尚未完成或已失效")
        expiry = float(getattr(search_adapter, "_organization_plan_expires_at", 0.0))
        if expiry <= time.monotonic():
            raise FileOrganizationPlanError("搜索规划已超过有效期，请重新核对")
        if getattr(search_adapter, "_organization_plan_future", None) is not None:
            raise FileOrganizationPlanError("搜索规划仍在核验")
        try:
            if not search_adapter._organization_plan_authorization_is_current(context):
                raise FileOrganizationPlanError("文件搜索授权或身份已变化")
        except AttributeError as exc:
            raise FileOrganizationPlanError("无法核验当前搜索授权") from exc

        raw_context_items = context.get("items")
        if not isinstance(raw_context_items, tuple) or len(raw_context_items) > MAX_ITEMS:
            raise FileOrganizationPlanError("当前规划项目数量超出上限")
        context_by_id: dict[str, Mapping[str, object]] = {}
        for item in raw_context_items:
            if not isinstance(item, Mapping):
                raise FileOrganizationPlanError("搜索规划身份数据格式异常")
            item_id = item.get("item_id")
            if type(item_id) is not str or not item_id or item_id in context_by_id:
                raise FileOrganizationPlanError("搜索规划项目身份重复或缺失")
            context_by_id[item_id] = item
        if not public_items or len(public_items) != len(context_by_id):
            raise FileOrganizationPlanError("搜索规划显示数据与来源身份不一致")

        source_grant = self.permissions.snapshot(source_grant_id, FileOrganizationPermissions.SOURCE)
        destination_grant = self.permissions.snapshot(
            destination_grant_id, FileOrganizationPermissions.DESTINATION
        )
        if source_grant.profile_id != destination_grant.profile_id:
            raise FileOrganizationAuthorizationError("来源与目标授权不属于同一产品档案")
        source_dir = self._directory_record(source_grant)
        dest_dir = self._directory_record(destination_grant)

        # The ordinary file-search permission does not become organize permission.
        # It is only a freshness constraint on the already accepted candidate list.
        search_root = str(context.get("root", ""))
        if os.path.normcase(search_root) != os.path.normcase(source_dir["canonical_path"]):
            raise FileOrganizationAuthorizationError("搜索目录与独立整理来源授权不一致")
        search_root_identity = _native_directory_identity(context.get("root_identity"))
        source_identity = NativeFileIdentity(source_grant.volume_serial_hex, source_grant.file_id_hex)
        dest_identity = NativeFileIdentity(destination_grant.volume_serial_hex,
                                           destination_grant.file_id_hex)
        if search_root_identity != source_identity:
            raise FileOrganizationAuthorizationError("搜索结果根身份与来源授权身份不一致")

        # Equal source/destination roots are allowed for category folders; strict
        # ancestor relationships are rejected using the verified, canonical paths.
        source_path = str(source_dir["canonical_path"])
        dest_path = str(dest_dir["canonical_path"])
        if source_identity != dest_identity:
            source_key, dest_key = os.path.normcase(source_path).rstrip("\\"), os.path.normcase(dest_path).rstrip("\\")
            if source_key.startswith(dest_key + "\\") or dest_key.startswith(source_key + "\\"):
                raise FileOrganizationAuthorizationError("来源与目标目录存在嵌套关系")

        selected_rows = []
        for public in public_items:
            if not isinstance(public, Mapping):
                raise FileOrganizationPlanError("搜索规划显示数据格式异常")
            item_id = str(public.get("item_id", ""))
            source = context_by_id.get(item_id)
            if source is None:
                raise FileOrganizationPlanError("显示项目没有对应的已核验来源身份")
            selected_rows.append((public, source))
        if not any(public.get("included") is True and public.get("state") == "ready"
                   for public, _ in selected_rows):
            raise FileOrganizationPlanError("没有可纳入的新整理规划项目")
        if len(selected_rows) > MAX_ITEMS:
            raise FileOrganizationPlanError("整理规划超过 100 项上限")

        created = _utc_now()
        expires = created + timedelta(seconds=PLAN_TTL_SECONDS)
        plan_id = str(uuid.uuid4())
        source_root_expected = NativeFileIdentity(source_grant.volume_serial_hex,
                                                  source_grant.file_id_hex)
        dest_root_expected = NativeFileIdentity(destination_grant.volume_serial_hex,
                                                destination_grant.file_id_hex)
        plan_items: list[dict[str, object]] = []
        cross_volume_bytes = 0
        with self.fs.open_directory(source_path, source_root_expected) as source_root, \
             self.fs.open_directory(dest_path, dest_root_expected) as destination_root:
            root_entries = self.fs.enumerate_directory(destination_root)
            dest_case_sensitive = self.fs.directory_case_sensitive(destination_root.handle)
            category_index: dict[str, list[object]] = {}
            for entry in root_entries:
                category_index.setdefault(_case_key(entry.name, dest_case_sensitive), []).append(entry)
            for ordinal, (public, source) in enumerate(selected_rows):
                item_id = str(public["item_id"])
                parts = _safe_parts(source.get("source_parts"), self.fs)
                if not source_grant.recursive_scope and len(parts) != 1:
                    raise FileOrganizationAuthorizationError("来源授权仅覆盖当前目录，不允许递归项目")
                if len(parts) > 1 and not source_grant.recursive_scope:
                    raise FileOrganizationAuthorizationError("来源授权不允许访问子目录")
                filename = parts[-1]
                category = _extension_category(filename, self.fs)
                target_parts = (category, filename)
                source_expected = _native_file_identity(source.get("expected_file"))
                parent_expected = _native_directory_identity(source.get("expected_parent"))
                include = public.get("included") is True and public.get("state") == "ready"
                expected_size = int(getattr(source.get("expected_file"), "size"))
                expected_mtime = int(getattr(source.get("expected_file"), "modified_ns"))
                if include:
                    parent_context = (self.fs.open_directory_relative(source_root, parts[:-1], parent_expected)
                                      if parts[:-1] else nullcontext(source_root))
                    with parent_context as source_parent:
                        with self.fs.open_file(source_parent, filename, source_expected, 0x80) as source_handle:
                            facts = self.fs.file_facts(source_handle)
                            if facts["size"] != expected_size or facts["modified_ns"] != expected_mtime:
                                raise FileOrganizationPlanError("来源文件已变化；请重新搜索")
                            if facts["size"] > MAX_FILE_BYTES:
                                raise FileOrganizationPlanError("来源文件超过 512 MiB 上限")
                        source_parent_identity = source_parent.verified.identity
                    category_key = _case_key(category, dest_case_sensitive)
                    rows = category_index.get(category_key, [])
                    if not destination_grant.recursive_scope:
                        state, reason, dest_parent_id = "skipped_conflict", "目标授权不允许访问或创建分类子目录。", None
                    elif len(rows) > 1:
                        state, reason, dest_parent_id = "unknown", "目标目录存在大小写冲突，无法确认唯一目录。", None
                    elif rows and not rows[0].is_directory:
                        state, reason, dest_parent_id = "skipped_conflict", "建议分类目录名称已被文件占用。", None
                    elif rows and (rows[0].attributes & 0x400):
                        state, reason, dest_parent_id = "unknown", "建议分类目录是重解析点，不能安全使用。", None
                    elif rows:
                        folder_entry = rows[0]
                        with self.fs.open_directory_relative(
                            destination_root, (folder_entry.name,), folder_entry.identity, leaf_access=_FILE_ADD_FILE
                        ) as folder:
                            folder_case_sensitive = self.fs.directory_case_sensitive(folder.handle)
                            target_rows = self.fs.enumerate_directory(folder)
                            conflicts = [entry for entry in target_rows
                                         if _case_key(entry.name, folder_case_sensitive)
                                         == _case_key(filename, folder_case_sensitive)]
                            if source_parent_identity == folder.verified.identity:
                                state, reason = "skipped_conflict", "来源和目标父目录相同；此规划不提供改名操作。"
                            elif conflicts:
                                state, reason = "skipped_conflict", "目标位置已经存在同名文件；不会覆盖。"
                            else:
                                state, reason = "planned", "目标位置可用；等待两次明确确认。"
                            dest_parent_id = folder.verified.identity
                    elif not destination_grant.recursive_scope:
                        state, reason, dest_parent_id = "skipped_conflict", "目标授权未包含创建分类子目录所需范围。", None
                    elif source_parent_identity == dest_root_expected:
                        # This is the intended root-to-category move. The actual
                        # target parent will be the newly created child directory.
                        state, reason, dest_parent_id = "planned", "将按授权在目标根下创建分类目录。", None
                    else:
                        state, reason, dest_parent_id = "planned", "将按授权在目标根下创建分类目录。", None
                else:
                    # Unselected, already-conflicting, invalid, or unknown rows
                    # remain visible in the durable plan but are never opened.
                    label = str(public.get("state", ""))
                    state = "unknown" if label == "unknown" else (
                        "skipped_conflict" if label in {"conflict", "invalid", "already"}
                        else "skipped_by_user")
                    reason = str(public.get("message") or "用户未将此项目纳入本次规划。")
                    source_parent_identity = parent_expected
                    facts = {"size": expected_size, "modified_ns": expected_mtime}
                    dest_parent_id = None

                op_mode = ("same_volume_move" if source_expected.volume_serial_hex
                           == dest_root_expected.volume_serial_hex else "cross_volume_copy_keep_source")
                if state == "planned" and op_mode == "cross_volume_copy_keep_source":
                    cross_volume_bytes += facts["size"]
                plan_items.append({
                    "item_id": str(uuid.uuid4()), "source_search_item_id": item_id,
                    "ordinal": ordinal, "operation_mode": op_mode,
                    "state": state, "phase": "not_started",
                    "source_parts": parts, "target_parts": target_parts,
                    "source_root_identity": source_root_expected,
                    "source_parent_identity": source_parent_identity,
                    "source_file_identity": source_expected,
                    "source_size": facts["size"], "source_modified_ns": facts["modified_ns"],
                    "destination_root_identity": dest_root_expected,
                    "destination_parent_identity": dest_parent_id,
                    "reason": reason,
                })
        if cross_volume_bytes > MAX_CROSS_VOLUME_BYTES:
            raise FileOrganizationPlanError("跨卷复制规划总量超过 2 GiB 上限")
        target_groups: dict[tuple[str, str], list[dict[str, object]]] = {}
        for item in plan_items:
            if item["state"] == "planned":
                parts = tuple(str(part).casefold() for part in item["target_parts"])
                target_groups.setdefault(parts, []).append(item)
        for group in target_groups.values():
            if len(group) > 1:
                for item in group:
                    item["state"] = "skipped_conflict"
                    item["reason"] = "本次规划中多个来源对应同一 Windows 目标名称；没有项目被选为优先项。"
        if not any(item["state"] == "planned" for item in plan_items):
            raise FileOrganizationPlanError("没有可执行的无冲突项目；文件未改变")
        planned_cross_volume_bytes = sum(
            int(item["source_size"]) for item in plan_items
            if item["state"] == "planned" and item["operation_mode"] == "cross_volume_copy_keep_source"
        )
        if planned_cross_volume_bytes:
            try:
                with self.fs.open_directory(dest_path, dest_root_expected) as destination_root:
                    self._require_destination_space(destination_root, planned_cross_volume_bytes)
            except FileOrganizationPlanError:
                raise
            except Exception as exc:
                raise FileOrganizationPlanError("目标卷空间无法安全核验；没有建立规划") from exc
        if not self._search_still_current(search_adapter, context):
            raise FileOrganizationPlanError("整理授权或搜索身份在规划期间发生变化")
        from .organization_search_guard import OwnerThreadSearchGuard
        import threading
        factory = getattr(search_adapter, "organization_execution_guard", None)
        try:
            search_guard = (factory(context) if callable(factory) else
                            OwnerThreadSearchGuard(search_adapter, context, threading.get_ident()))
        except (ValueError, RuntimeError, PermissionError) as exc:
            raise FileOrganizationPlanError("无法绑定搜索授权核验；没有建立规划。") from exc

        skill_rows = self.store.query(
            "SELECT revision,enabled FROM organize_skill_state WHERE skill_id='file.organize'"
        )
        if not skill_rows or not int(skill_rows[0]["enabled"]):
            raise FileOrganizationAuthorizationError("file.organize is not currently enabled")
        skill_revision = int(skill_rows[0]["revision"])
        digest_payload = self._digest_payload(plan_id, source_grant, destination_grant,
                                              skill_revision, created, expires, plan_items)
        digest = hashlib.sha256(_canonical_json(digest_payload).encode("utf-8")).hexdigest()
        state = "unknown" if any(item["state"] == "unknown" for item in plan_items) else "planned"
        summary = f"已建立 {len(plan_items)} 项整理规划；当前状态为 {state}，未操作文件。"
        with self.store.transaction() as connection:
            self._assert_profile_recovery_clear(connection)
            self._assert_grants_current(connection, source_grant, destination_grant,
                                        expected_skill_revision=skill_revision)
            connection.execute(
                "INSERT INTO organize_plans(plan_id,profile_id,state,schema_version,plan_digest_sha256,"
                "source_directory_id,destination_directory_id,source_grant_id,destination_grant_id,"
                "source_grant_revision,destination_grant_revision,source_recursive_scope,"
                "destination_recursive_scope,skill_revision,rule_version,created_at_utc,expires_at_utc) "
                "VALUES (?,?,?,1,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (plan_id, self.store.profile_id, state, digest,
                 source_grant.directory_id, destination_grant.directory_id,
                 source_grant.grant_id, destination_grant.grant_id,
                 source_grant.revision, destination_grant.revision,
                 int(source_grant.recursive_scope), int(destination_grant.recursive_scope),
                 skill_revision, RULE_VERSION, _utc_text(created), _utc_text(expires)),
            )
            for item in plan_items:
                connection.execute(
                    "INSERT INTO organize_plan_items(item_id,plan_id,ordinal,operation_mode,state,phase,"
                    "source_relative_parts_json,target_relative_parts_json,source_root_volume_hex,"
                    "source_root_file_id_hex,source_parent_volume_hex,source_parent_file_id_hex,"
                    "source_file_volume_hex,source_file_id_hex,source_size_bytes,source_modified_ns,"
                    "destination_root_volume_hex,destination_root_file_id_hex,destination_parent_volume_hex,"
                    "destination_parent_file_id_hex,updated_at_utc) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (item["item_id"], plan_id, item["ordinal"], item["operation_mode"], item["state"],
                     item["phase"], _canonical_json(item["source_parts"]), _canonical_json(item["target_parts"]),
                     item["source_root_identity"].volume_serial_hex, item["source_root_identity"].file_id_hex,
                     item["source_parent_identity"].volume_serial_hex, item["source_parent_identity"].file_id_hex,
                     item["source_file_identity"].volume_serial_hex, item["source_file_identity"].file_id_hex,
                     item["source_size"], item["source_modified_ns"],
                     item["destination_root_identity"].volume_serial_hex,
                     item["destination_root_identity"].file_id_hex,
                     item["destination_parent_identity"].volume_serial_hex
                     if item["destination_parent_identity"] else None,
                     item["destination_parent_identity"].file_id_hex
                     if item["destination_parent_identity"] else None,
                     _utc_text(_utc_now())),
                )
            self._audit(connection, plan_id, "plan_created", state,
                        {"item_count": len(plan_items), "digest": digest, "rule_version": RULE_VERSION,
                         "initial_item_states": [{"item_id": item["item_id"], "state": item["state"]}
                                                  for item in plan_items]})
        self._session_sources[plan_id] = (search_guard, int(context.get("generation", -1)))
        return PreparedPlan(plan_id, self.store.profile_id, digest, state,
                            _utc_text(created), _utc_text(expires), len(plan_items), summary)

    def preflight_plan(self, plan_id: str) -> dict[str, object]:
        """Refresh current file and grant facts; never opens file data."""
        self._assert_profile_recovery_clear()
        plan, items = self._load_plan(plan_id)
        if plan["state"] not in {"planned", "reviewed", "ready"}:
            raise FileOrganizationPlanError("此规划当前不能继续核对")
        if _parse_utc(str(plan["expires_at_utc"])) <= _utc_now():
            self._invalidate_plan(plan_id, "plan_expired")
            raise FileOrganizationPlanError("规划已超过 5 分钟有效期")
        if self._recompute_plan_digest(plan, items) != str(plan["plan_digest_sha256"]):
            self._mark_plan_unknown(plan_id, "plan_digest_mismatch")
            raise FileOrganizationPlanError("规划摘要与持久记录不一致；状态已锁定待核查")
        session = self._session_sources.get(plan_id)
        if session is None:
            raise FileOrganizationPlanError("原搜索会话不存在；只能查看记录，不能继续执行")
        self.assert_search_guard(plan_id)

        source = self.permissions.snapshot(str(plan["source_grant_id"]), FileOrganizationPermissions.SOURCE)
        dest = self.permissions.snapshot(str(plan["destination_grant_id"]), FileOrganizationPermissions.DESTINATION)
        if (source.revision != int(plan["source_grant_revision"])
                or dest.revision != int(plan["destination_grant_revision"])
                or source.recursive_scope != bool(plan["source_recursive_scope"])
                or dest.recursive_scope != bool(plan["destination_recursive_scope"])):
            self._invalidate_plan(plan_id, "grant_snapshot_changed")
            raise FileOrganizationPlanError("目录授权已变化；旧规划已失效")
        source_dir, dest_dir = self._directory_record(source), self._directory_record(dest)
        source_root_id = NativeFileIdentity(str(items[0]["source_root_volume_hex"]),
                                           str(items[0]["source_root_file_id_hex"]))
        dest_root_id = NativeFileIdentity(str(items[0]["destination_root_volume_hex"]),
                                          str(items[0]["destination_root_file_id_hex"]))
        if (source_root_id.volume_serial_hex != source.volume_serial_hex
                or source_root_id.file_id_hex != source.file_id_hex
                or dest_root_id.volume_serial_hex != dest.volume_serial_hex
                or dest_root_id.file_id_hex != dest.file_id_hex):
            self._invalidate_plan(plan_id, "root_snapshot_changed")
            raise FileOrganizationPlanError("授权目录身份与规划快照不一致")

        planned_cross_volume_bytes = sum(
            int(item["source_size_bytes"]) for item in items
            if item["state"] == "planned" and item["operation_mode"] == "cross_volume_copy_keep_source"
        )

        checked = 0
        with self.fs.open_directory(str(source_dir["canonical_path"]), source_root_id) as source_root, \
             self.fs.open_directory(str(dest_dir["canonical_path"]), dest_root_id) as dest_root:
            if planned_cross_volume_bytes:
                self._require_destination_space(dest_root, planned_cross_volume_bytes)
            for item in items:
                if item["state"] != "planned":
                    continue
                self.assert_search_guard(plan_id)
                source_parts = _decode_parts(str(item["source_relative_parts_json"]), self.fs)
                target_parts = _decode_parts(str(item["target_relative_parts_json"]), self.fs)
                if (not source.recursive_scope and len(source_parts) != 1
                        or len(target_parts) != 2 or not dest.recursive_scope):
                    self._invalidate_plan(plan_id, "scope_changed")
                    raise FileOrganizationPlanError("规划路径超出已授权范围")
                parent_id = NativeFileIdentity(str(item["source_parent_volume_hex"]),
                                               str(item["source_parent_file_id_hex"]))
                file_id = NativeFileIdentity(str(item["source_file_volume_hex"]),
                                             str(item["source_file_id_hex"]))
                parent_context = (self.fs.open_directory_relative(source_root, source_parts[:-1], parent_id)
                                  if source_parts[:-1] else nullcontext(source_root))
                with parent_context as source_parent:
                    with self.fs.open_file(source_parent, source_parts[-1], file_id, 0x80) as source_file:
                        facts = self.fs.file_facts(source_file)
                    if (facts["size"] != int(item["source_size_bytes"])
                            or facts["modified_ns"] != int(item["source_modified_ns"])):
                        self._invalidate_plan(plan_id, "source_file_changed")
                        raise FileOrganizationPlanError("来源文件身份或属性已变化；规划已失效")

                category = target_parts[0]
                dest_case = self.fs.directory_case_sensitive(dest_root.handle)
                entries = self.fs.enumerate_directory(dest_root)
                matches = [entry for entry in entries
                           if _case_key(entry.name, dest_case) == _case_key(category, dest_case)]
                snapshot_parent_volume = item["destination_parent_volume_hex"]
                snapshot_parent_file = item["destination_parent_file_id_hex"]
                if snapshot_parent_volume is None or snapshot_parent_file is None:
                    if matches:
                        self._invalidate_plan(plan_id, "destination_directory_appeared")
                        raise FileOrganizationPlanError("原规划中的目标分类目录已变化；请重新规划")
                    checked += 1
                    continue
                if len(matches) != 1 or not matches[0].is_directory or matches[0].attributes & 0x400:
                    self._invalidate_plan(plan_id, "destination_directory_changed")
                    raise FileOrganizationPlanError("目标分类目录状态已变化；规划已失效")
                expected_parent = NativeFileIdentity(str(snapshot_parent_volume), str(snapshot_parent_file))
                if matches[0].identity != expected_parent:
                    self._invalidate_plan(plan_id, "destination_directory_identity_changed")
                    raise FileOrganizationPlanError("目标分类目录身份已变化；规划已失效")
                with self.fs.open_directory_relative(
                    dest_root, (matches[0].name,), expected_parent, leaf_access=_FILE_ADD_FILE
                ) as target_parent:
                    existing = self.fs.enumerate_directory(target_parent)
                    target_case = self.fs.directory_case_sensitive(target_parent.handle)
                    conflicts = [entry for entry in existing
                                 if _case_key(entry.name, target_case) == _case_key(target_parts[1], target_case)]
                    if conflicts:
                        self._invalidate_plan(plan_id, "target_conflict_appeared")
                        raise FileOrganizationPlanError("目标位置已出现同名项目；规划已失效")
                    if parent_id == expected_parent:
                        self._invalidate_plan(plan_id, "same_parent_move")
                        raise FileOrganizationPlanError("来源父目录与目标父目录相同；不提供改名操作")
                checked += 1
        if checked != sum(1 for item in items if item["state"] == "planned"):
            raise FileOrganizationPlanError("规划项目未能全部完成前置核对")
        self.assert_search_guard(plan_id)
        return {"plan_id": plan_id, "state": str(plan["state"]),
                "digest_sha256": str(plan["plan_digest_sha256"]),
                "checked_items": checked, "source": "metadata_only",
                "file_contents_read": False, "filesystem_changed": False}

    def review_plan(self, plan_id: str, *, user_confirmed: bool) -> dict[str, object]:
        if user_confirmed is not True:
            raise FileOrganizationPlanError("用户未确认首次规划复核")
        result = self.preflight_plan(plan_id)
        now = _utc_text(_utc_now())
        with self.store.transaction() as connection:
            self._assert_profile_recovery_clear(connection)
            plan = connection.execute("SELECT * FROM organize_plans WHERE plan_id=? AND profile_id=?",
                                      (plan_id, self.store.profile_id)).fetchone()
            items = connection.execute("SELECT * FROM organize_plan_items WHERE plan_id=? ORDER BY ordinal",
                                       (plan_id,)).fetchall()
            if (plan is None or plan["state"] != "planned"
                    or self._recompute_plan_digest(plan, items, connection=connection) != str(plan["plan_digest_sha256"])):
                raise FileOrganizationPlanError("规划在复核期间变化；没有确认旧版本")
            source, dest = self._snapshots_from_plan(plan, connection=connection)
            self._assert_grants_current(connection, source, dest,
                                        expected_skill_revision=int(plan["skill_revision"]))
            connection.execute(
                "UPDATE organize_plans SET state='reviewed',first_confirmed_at_utc=? "
                "WHERE plan_id=? AND state='planned'", (now, plan_id),
            )
            if connection.execute("SELECT changes()").fetchone()[0] != 1:
                raise FileOrganizationPlanError("规划状态已变化；没有确认")
            self._audit(connection, plan_id, "plan_reviewed", "reviewed",
                        {"digest": str(plan["plan_digest_sha256"]), "checked_items": result["checked_items"]})
        return {**result, "state": "reviewed", "status": "已审核此版规划；尚未操作文件。"}

    def prepare_final_ticket(self, plan_id: str, *, user_confirmed: bool) -> str:
        """Record the second explicit confirmation and issue one opaque ticket."""
        if user_confirmed is not True:
            raise FileOrganizationPlanError("用户未作出最终执行确认")
        self._assert_profile_recovery_clear()
        self.preflight_plan(plan_id)
        token = os.urandom(32).hex()
        token_hash = hashlib.sha256(bytes.fromhex(token)).hexdigest()
        now = _utc_text(_utc_now())
        with self.store.transaction() as connection:
            self._assert_profile_recovery_clear(connection)
            plan = connection.execute("SELECT * FROM organize_plans WHERE plan_id=? AND profile_id=?",
                                      (plan_id, self.store.profile_id)).fetchone()
            items = connection.execute("SELECT * FROM organize_plan_items WHERE plan_id=? ORDER BY ordinal",
                                       (plan_id,)).fetchall()
            if (plan is None or plan["state"] != "reviewed"
                    or self._recompute_plan_digest(plan, items, connection=connection) != str(plan["plan_digest_sha256"])):
                raise FileOrganizationPlanError("最终确认期间规划已变化；没有签发执行票据")
            source, dest = self._snapshots_from_plan(plan, connection=connection)
            self._assert_grants_current(connection, source, dest,
                                        expected_skill_revision=int(plan["skill_revision"]))
            connection.execute(
                "UPDATE organize_plans SET state='ready',final_confirmed_at_utc=?,ticket_hash_sha256=? "
                "WHERE plan_id=? AND state='reviewed'",
                (now, token_hash, plan_id),
            )
            if connection.execute("SELECT changes()").fetchone()[0] != 1:
                raise FileOrganizationPlanError("最终确认票据签发失败")
            self._audit(connection, plan_id, "final_confirmation_recorded", "ready",
                        {"digest": str(plan["plan_digest_sha256"]), "ticket_expires_at_utc": str(plan["expires_at_utc"])})
        return token

    def _assert_profile_recovery_clear(self, connection: object | None = None) -> None:
        sql = ("SELECT plan_id,state FROM organize_plans WHERE profile_id=? "
               "AND state IN ('running','cancel_requested','unknown','needs_manual') LIMIT 1")
        rows = (connection.execute(sql, (self.store.profile_id,)).fetchall()
                if connection is not None else self.store.query(sql, (self.store.profile_id,)))
        if rows:
            raise FileOrganizationPlanError(
                "此档案有尚待人工核验的整理操作；完成复核前不会建立新规划或签发执行票据"
            )

    def _require_destination_space(self, destination_root: object, planned_bytes: int) -> None:
        required = _required_destination_free_bytes(int(planned_bytes))
        available = int(self.fs.volume_free_bytes(destination_root))
        if available < required:
            raise FileOrganizationPlanError(
                "目标卷可用空间不足；规划已停止，文件未改变"
            )

    def cancel_plan(self, plan_id: str, *, user_confirmed: bool) -> bool:
        if user_confirmed is not True:
            raise FileOrganizationPlanError("取消操作需要用户确认")
        now = _utc_text(_utc_now())
        changed = False
        with self.store.transaction() as connection:
            row = connection.execute("SELECT state FROM organize_plans WHERE plan_id=? AND profile_id=?",
                                     (plan_id, self.store.profile_id)).fetchone()
            if row is None:
                raise FileOrganizationPlanError("规划记录不存在")
            state = str(row["state"])
            if state in {"planned", "reviewed", "ready"}:
                connection.execute("UPDATE organize_plans SET state='cancelled' WHERE plan_id=?", (plan_id,))
                changed = True
            elif state == "running":
                connection.execute(
                    "UPDATE organize_plans SET state='cancel_requested',cancel_requested_at_utc=? "
                    "WHERE plan_id=?", (now, plan_id),
                )
                changed = True
            if changed:
                self._audit(connection, plan_id, "plan_cancel_requested", "cancelled" if state != "running"
                            else "cancel_requested", {"previous_state": state})
        if changed and state != "running":
            self._session_sources.pop(plan_id, None)
        return changed

    def _load_plan(self, plan_id: str) -> tuple[Mapping[str, object], tuple[Mapping[str, object], ...]]:
        rows = self.store.query(
            "SELECT * FROM organize_plans WHERE plan_id=? AND profile_id=?",
            (plan_id, self.store.profile_id),
        )
        if not rows:
            raise FileOrganizationPlanError("规划记录不存在")
        items = self.store.query(
            "SELECT * FROM organize_plan_items WHERE plan_id=? ORDER BY ordinal", (plan_id,)
        )
        return rows[0], tuple(items)

    def _snapshots_from_plan(self, plan: Mapping[str, object], *,
                             connection: object | None = None) -> tuple[GrantSnapshot, GrantSnapshot]:
        sql = ("SELECT volume_serial_hex,file_id_hex FROM organize_directories "
               "WHERE directory_id=? AND profile_id=?")
        if connection is None:
            source_rows = self.store.query(sql, (plan["source_directory_id"], plan["profile_id"]))
            dest_rows = self.store.query(sql, (plan["destination_directory_id"], plan["profile_id"]))
        else:
            source_rows = connection.execute(sql, (plan["source_directory_id"], plan["profile_id"])).fetchall()
            dest_rows = connection.execute(sql, (plan["destination_directory_id"], plan["profile_id"])).fetchall()
        if not source_rows or not dest_rows:
            raise FileOrganizationPlanError("规划绑定目录记录缺失")
        return (
            GrantSnapshot(str(plan["source_grant_id"]), str(plan["profile_id"]),
                          FileOrganizationPermissions.SOURCE, str(plan["source_directory_id"]),
                          str(source_rows[0]["volume_serial_hex"]), str(source_rows[0]["file_id_hex"]),
                          int(plan["source_grant_revision"]), bool(plan["source_recursive_scope"])),
            GrantSnapshot(str(plan["destination_grant_id"]), str(plan["profile_id"]),
                          FileOrganizationPermissions.DESTINATION, str(plan["destination_directory_id"]),
                          str(dest_rows[0]["volume_serial_hex"]), str(dest_rows[0]["file_id_hex"]),
                          int(plan["destination_grant_revision"]), bool(plan["destination_recursive_scope"])),
        )

    def _recompute_plan_digest(self, plan: Mapping[str, object],
                               items: Sequence[Mapping[str, object]], *,
                               connection: object | None = None) -> str:
        if not items or str(plan["rule_version"]) != RULE_VERSION:
            return ""
        audit_sql = ("SELECT details_json FROM organize_audit WHERE plan_id=? AND action='plan_created' "
                     "ORDER BY audit_id LIMIT 1")
        audit_rows = (self.store.query(audit_sql, (plan["plan_id"],)) if connection is None
                      else connection.execute(audit_sql, (plan["plan_id"],)).fetchall())
        try:
            details = json.loads(str(audit_rows[0]["details_json"])) if audit_rows else {}
            state_items = details["initial_item_states"]
            initial_states = {str(entry["item_id"]): str(entry["state"]) for entry in state_items}
            if len(initial_states) != len(items):
                return ""
            source, destination = self._snapshots_from_plan(plan, connection=connection)
            payload_items: list[dict[str, object]] = []
            for item in items:
                item_id = str(item["item_id"])
                if item_id not in initial_states:
                    return ""
                payload_items.append({
                    "item_id": item_id, "ordinal": int(item["ordinal"]),
                    "operation_mode": str(item["operation_mode"]), "state": initial_states[item_id],
                    "source_parts": _decode_parts(str(item["source_relative_parts_json"]), self.fs),
                    "target_parts": _decode_parts(str(item["target_relative_parts_json"]), self.fs),
                    "source_root_identity": NativeFileIdentity(str(item["source_root_volume_hex"]),
                                                                str(item["source_root_file_id_hex"])),
                    "source_parent_identity": NativeFileIdentity(str(item["source_parent_volume_hex"]),
                                                                 str(item["source_parent_file_id_hex"])),
                    "source_file_identity": NativeFileIdentity(str(item["source_file_volume_hex"]),
                                                               str(item["source_file_id_hex"])),
                    "source_size": int(item["source_size_bytes"]),
                    "source_modified_ns": int(item["source_modified_ns"]),
                    "destination_root_identity": NativeFileIdentity(str(item["destination_root_volume_hex"]),
                                                                     str(item["destination_root_file_id_hex"])),
                    "destination_parent_identity": (
                        NativeFileIdentity(str(item["destination_parent_volume_hex"]),
                                           str(item["destination_parent_file_id_hex"]))
                        if item["destination_parent_volume_hex"] is not None
                        and item["destination_parent_file_id_hex"] is not None else None
                    ),
                })
            created = _parse_utc(str(plan["created_at_utc"]))
            expires = _parse_utc(str(plan["expires_at_utc"]))
            payload = self._digest_payload(str(plan["plan_id"]), source, destination,
                                           int(plan["skill_revision"]), created, expires,
                                           payload_items)
            return hashlib.sha256(_canonical_json(payload).encode("utf-8")).hexdigest()
        except (KeyError, TypeError, ValueError, json.JSONDecodeError):
            return ""

    def _invalidate_plan(self, plan_id: str, reason: str) -> None:
        with self.store.transaction() as connection:
            row = connection.execute(
                "SELECT state FROM organize_plans WHERE plan_id=? AND profile_id=?",
                (plan_id, self.store.profile_id),
            ).fetchone()
            if row is None or str(row["state"]) not in {"planned", "reviewed", "ready"}:
                return
            connection.execute(
                "UPDATE organize_plans SET state='invalidated',invalidation_reason_code=? WHERE plan_id=?",
                (reason, plan_id),
            )
            self._audit(connection, plan_id, "plan_invalidated", reason,
                        {"previous_state": str(row["state"])})
        self._session_sources.pop(plan_id, None)

    def _mark_plan_unknown(self, plan_id: str, reason: str) -> None:
        with self.store.transaction() as connection:
            row = connection.execute(
                "SELECT state FROM organize_plans WHERE plan_id=? AND profile_id=?",
                (plan_id, self.store.profile_id),
            ).fetchone()
            if row is None or str(row["state"]) in {"succeeded", "partial", "failed", "cancelled", "invalidated"}:
                return
            connection.execute(
                "UPDATE organize_plans SET state='unknown',terminal_reason_code=? WHERE plan_id=?",
                (reason, plan_id),
            )
            self._audit(connection, plan_id, "plan_outcome_unknown", reason,
                        {"previous_state": str(row["state"])})
        self._session_sources.pop(plan_id, None)

    def _directory_record(self, grant: GrantSnapshot) -> dict[str, object]:
        rows = self.store.query(
            "SELECT canonical_path,filesystem_kind,enabled,volume_serial_hex,file_id_hex "
            "FROM organize_directories WHERE directory_id=? AND profile_id=?",
            (grant.directory_id, grant.profile_id),
        )
        if not rows or not int(rows[0]["enabled"]):
            raise FileOrganizationAuthorizationError("授权目录不可用")
        row = rows[0]
        if (str(row["volume_serial_hex"]) != grant.volume_serial_hex
                or str(row["file_id_hex"]) != grant.file_id_hex):
            raise FileOrganizationAuthorizationError("目录授权身份快照不一致")
        return {"canonical_path": str(row["canonical_path"]),
                "filesystem_kind": str(row["filesystem_kind"])}

    @staticmethod
    def _search_still_current(search_adapter: object, context: dict[str, Any]) -> bool:
        try:
            return bool(search_adapter._organization_plan_authorization_is_current(context))
        except RuntimeError as exc:
            raise FileOrganizationPlanError("搜索服务线程或内部状态异常；没有继续操作。") from exc

    def assert_search_guard(self, plan_id: str) -> None:
        from .organization_search_guard import (
            SearchAuthorizationChanged, SearchSessionChanged, SearchVerificationUnavailable,
        )
        session = self._session_sources.get(plan_id)
        if session is None:
            raise FileOrganizationPlanError("原搜索会话不存在；只能查看记录，不能继续执行")
        try:
            session[0].check()
        except SearchAuthorizationChanged as exc:
            self._invalidate_plan(plan_id, "search_authorization_changed")
            raise FileOrganizationPlanError(str(exc)) from exc
        except SearchSessionChanged as exc:
            self._invalidate_plan(plan_id, "search_session_changed")
            raise FileOrganizationPlanError(str(exc)) from exc
        except SearchVerificationUnavailable as exc:
            raise FileOrganizationPlanError(str(exc)) from exc

    @contextmanager
    def search_operation_guard(self, plan_id: str):
        session = self._session_sources.get(plan_id)
        if session is None:
            raise FileOrganizationPlanError("原搜索会话不存在；不能继续执行。")
        with ExitStack() as stack:
            lock = getattr(session[0], "operation_lock", None)
            if callable(lock):
                try:
                    stack.enter_context(lock())
                except (OSError, TimeoutError) as exc:
                    raise FileOrganizationPlanError("搜索授权正在变更或无法核验；已停止本次操作。") from exc
            self.assert_search_guard(plan_id)
            yield

    @staticmethod
    def _skill_revision(connection: object) -> int:
        row = connection.execute(
            "SELECT revision,enabled FROM organize_skill_state WHERE skill_id='file.organize'"
        ).fetchone()
        if row is None or not int(row["enabled"]):
            raise FileOrganizationAuthorizationError("file.organize is not enabled")
        return int(row["revision"])

    @staticmethod
    def _assert_grants_current(connection: object, source: GrantSnapshot,
                               destination: GrantSnapshot,
                               *, expected_skill_revision: int | None = None) -> None:
        for snapshot, role in ((source, FileOrganizationPermissions.SOURCE),
                               (destination, FileOrganizationPermissions.DESTINATION)):
            row = connection.execute(
                "SELECT g.permission_id,g.revision,g.recursive_scope,g.enabled,g.revoked_at_utc,"
                "d.enabled AS directory_enabled,d.volume_serial_hex,d.file_id_hex "
                "FROM organize_grants g JOIN organize_directories d USING(directory_id) "
                "WHERE g.grant_id=? AND g.profile_id=? AND g.skill_id='file.organize'",
                (snapshot.grant_id, snapshot.profile_id),
            ).fetchone()
            if (row is None or row["permission_id"] != role or not int(row["enabled"])
                    or row["revoked_at_utc"] is not None or not int(row["directory_enabled"])
                    or int(row["revision"]) != snapshot.revision
                    or bool(row["recursive_scope"]) != snapshot.recursive_scope
                    or str(row["volume_serial_hex"]) != snapshot.volume_serial_hex
                    or str(row["file_id_hex"]) != snapshot.file_id_hex):
                raise FileOrganizationAuthorizationError("授权状态在规划期间变化")
        current_skill_revision = FileOrganizationPlanner._skill_revision(connection)
        if expected_skill_revision is not None and current_skill_revision != expected_skill_revision:
            raise FileOrganizationAuthorizationError("file.organize authorization revision changed")

    @staticmethod
    def _digest_payload(plan_id: str, source: GrantSnapshot, destination: GrantSnapshot,
                        skill_revision: int,
                        created: datetime, expires: datetime,
                        items: Sequence[Mapping[str, object]]) -> dict[str, object]:
        serialized_items = []
        for item in items:
            serialized_items.append({
                "item_id": item["item_id"], "ordinal": item["ordinal"],
                "operation_mode": item["operation_mode"], "state": item["state"],
                "source_parts": list(item["source_parts"]), "target_parts": list(item["target_parts"]),
                "source_root_identity": item["source_root_identity"].__dict__,
                "source_parent_identity": item["source_parent_identity"].__dict__,
                "source_file_identity": item["source_file_identity"].__dict__,
                "source_size": item["source_size"], "source_modified_ns": item["source_modified_ns"],
                "destination_root_identity": item["destination_root_identity"].__dict__,
                "destination_parent_identity": (item["destination_parent_identity"].__dict__
                                                 if item["destination_parent_identity"] else None),
            })
        return {
            "digest_version": 1, "plan_id": plan_id, "profile_id": source.profile_id,
            "source": {"grant_id": source.grant_id, "role": source.permission_id,
                       "directory_id": source.directory_id, "volume": source.volume_serial_hex,
                       "file_id": source.file_id_hex, "revision": source.revision,
                       "recursive_scope": source.recursive_scope},
            "destination": {"grant_id": destination.grant_id, "role": destination.permission_id,
                            "directory_id": destination.directory_id, "volume": destination.volume_serial_hex,
                            "file_id": destination.file_id_hex, "revision": destination.revision,
                            "recursive_scope": destination.recursive_scope},
            "skill_revision": skill_revision, "rule_version": RULE_VERSION,
            "created_at_utc": _utc_text(created), "expires_at_utc": _utc_text(expires),
            "items": serialized_items,
        }

    def _audit(self, connection: object, plan_id: str, action: str, decision: str,
               details: Mapping[str, object]) -> None:
        connection.execute(
            "INSERT INTO organize_audit(profile_id,plan_id,actor_kind,action,decision,occurred_at_utc,details_json) "
            "VALUES (?,?,'user',?,?,?,?)",
            (self.store.profile_id, plan_id, action, decision, _utc_text(_utc_now()), _canonical_json(details)),
        )
