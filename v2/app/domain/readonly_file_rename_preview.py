"""In-memory rename-name suggestions for an explicitly search-authorized folder.

This adapter deliberately does not use TaskService's file-rename preparation
API. It reads names and file metadata only and never creates an executable
task, plan, token, or persistent preview record.
"""

from __future__ import annotations

import os
import stat
import threading
import time
import unicodedata
from datetime import datetime, timezone
from pathlib import Path, PureWindowsPath
from typing import Any

from super_brain.file_operations import (
    DirectoryIdentity,
    FileSafetyError,
    RenameRule,
    _target_name,
    directory_identity,
    file_identity,
    validate_file_in_directory,
    validate_windows_component,
)
from super_brain.permissions import PermissionDenied

from .file_rename_preview import FileRenameRulePreferenceStore
from .file_search import FileSearchAdapter, _SelectedFile


_MAX_ITEMS = 20
_MAX_DIRECTORY_ENTRIES = 100_000
_PREVIEW_TTL_SECONDS = 5 * 60
_ALLOWED_RULES = {"prefix", "suffix", "replace"}
_CONTROL_CATEGORIES = {"Cc", "Cf", "Cs", "Co", "Cn"}
_REPARSE_POINT = 0x400


class ReadOnlyAuthorizedRenamePreviewAdapter:
    """Generate short-lived, non-executable filename suggestions in memory."""

    read_only_mode = True
    preview_ttl_ms = _PREVIEW_TTL_SECONDS * 1000

    def __init__(
        self,
        tasks: Any,
        search: FileSearchAdapter,
        directory_registry: Any,
        *,
        protected_roots: tuple[str | Path, ...] = (),
        rule_preference_store: FileRenameRulePreferenceStore | None = None,
    ) -> None:
        if tasks.store is not search.store or search.tasks is not tasks:
            raise ValueError("read-only preview must share the authorized search session")
        if search.directory_registry is not directory_registry or not search.read_only_rename_preview:
            raise ValueError("read-only preview requires the formal registered-directory search adapter")
        self.tasks = tasks
        self.store = tasks.store
        self.search = search
        self.directory_registry = directory_registry
        self._owner_thread = threading.get_ident()
        self._closed = False
        self._rule = RenameRule("prefix", "copy-", "")
        self._rule_store = rule_preference_store
        self._rule_valid = True
        self._rule_store_blocked = False
        self._items: tuple[dict[str, str], ...] = ()
        self._status = "选择已授权搜索目录中的文件后，可生成名称预览；不会修改文件。"
        self._lifecycle = "idle"
        self._conflict_count = 0
        self._omitted_count = 0
        self._preview_generation: int | None = None
        self._preview_directory_id: int | None = None
        self._preview_directory_key: str | None = None
        self._preview_selection_keys: tuple[str, ...] = ()
        self._preview_authorization_marker: tuple[int, str, int, str, int] | None = None
        self._preview_file_records: tuple[_SelectedFile, ...] = ()
        self._snapshot_created_at_utc = ""
        self._expires_at_utc = ""
        self._expires_monotonic: float | None = None
        self.search.set_plan_guard(self.guard_before_source_change)
        if self._rule_store is not None:
            saved, load_status = self._rule_store.load()
            if saved is not None:
                self._rule = saved
            elif load_status not in {"missing", "path_unavailable"}:
                self._rule_valid = False
                self._rule_store_blocked = True
                self._status = "本地预览规则无法安全读取；没有覆盖原设置。"

        self._protected_roots = tuple(
            Path(value) for value in protected_roots if value is not None and str(value)
        )

    def _assert_owner_thread(self) -> None:
        if threading.get_ident() != self._owner_thread:
            raise RuntimeError("read-only preview state must stay on its owner thread")

    @staticmethod
    def _safe_name(value: object) -> str:
        raw = str(value or "")
        safe = "".join("�" if unicodedata.category(char) in _CONTROL_CATEGORIES else char for char in raw)
        safe = safe.strip()
        return safe[:120] + "…" if len(safe) > 120 else safe

    @property
    def enabled(self) -> bool:
        return not self._closed

    @property
    def rule(self) -> RenameRule:
        return self._rule

    @property
    def rule_mode(self) -> str:
        return self._rule.mode

    @property
    def selected_count(self) -> int:
        return int(self.search.selected_count)

    @property
    def conflict_count(self) -> int:
        self._expire_if_needed()
        return self._conflict_count

    @property
    def conflict_count_known(self) -> bool:
        self._expire_if_needed()
        return self.has_current_plan

    @property
    def omitted_count(self) -> int:
        self._expire_if_needed()
        return self._omitted_count

    @property
    def historical_plan_version(self) -> int:
        return 0

    @property
    def historical_conflict_count(self) -> int:
        return 0

    @property
    def historical_omitted_count(self) -> int:
        return 0

    @property
    def historical_conflict_count_known(self) -> bool:
        return False

    @property
    def has_current_plan(self) -> bool:
        self._expire_if_needed()
        return bool(self._preview_file_records)

    @property
    def has_unresolved_plan(self) -> bool:
        return False

    @property
    def plan_version(self) -> int:
        return 0

    @property
    def cancellation_verified(self) -> bool:
        return False

    @property
    def lifecycle(self) -> str:
        self._expire_if_needed()
        return self._lifecycle

    @property
    def preview_created_at_utc(self) -> str:
        self._expire_if_needed()
        return self._snapshot_created_at_utc

    @property
    def preview_expires_at_utc(self) -> str:
        self._expire_if_needed()
        return self._expires_at_utc

    @property
    def status(self) -> str:
        self._expire_if_needed()
        return self._status

    @property
    def items(self) -> tuple[dict[str, str], ...]:
        self._expire_if_needed()
        return self._items

    @property
    def can_cancel(self) -> bool:
        return self.has_current_plan and not self._closed

    @property
    def can_generate(self) -> bool:
        if self._closed or not self._rule_valid or self._rule_store_blocked:
            return False
        try:
            return bool(
                0 < self.search.selected_count <= _MAX_ITEMS
                and self.search.selected_directory_rename_enabled
            )
        except (RuntimeError, ValueError, TypeError):
            return False

    def set_rule(self, mode: str, value: str, replacement: str) -> bool:
        self._assert_owner_thread()
        if self._closed:
            self._set_status("disabled", "预览服务已关闭。")
            return False
        if mode not in _ALLOWED_RULES:
            self._rule_valid = False
            self._set_status("invalid", "仅支持前缀、后缀或替换规则。")
            return False
        if self._rule_store_blocked:
            self._set_status("failed", "本地预览规则状态无法核验；当前规则保持不变。")
            return False
        value, replacement = str(value or ""), str(replacement or "")
        if (len(value) > 80 or len(replacement) > 80
                or any(unicodedata.category(char) in _CONTROL_CATEGORIES for char in value + replacement)
                or mode == "replace" and not value):
            self._rule_valid = False
            self._set_status("invalid", "规则内容无效；当前规则保持不变。")
            return False
        candidate = RenameRule(mode, value, replacement)
        if self._rule_store is not None:
            saved, _reason = self._rule_store.save(candidate)
            if not saved:
                self._set_status("failed", "本地预览规则保存失败；当前规则保持不变。")
                return False
        self._clear_preview()
        self._rule = candidate
        self._rule_valid = True
        self._set_status("idle", "预览规则已更新；现有名称预览已清除。")
        return True

    def generate_preview(self) -> bool:
        self._assert_owner_thread()
        self._clear_preview()
        if self._closed:
            self._set_status("disabled", "预览服务已关闭。")
            return False
        if not self._rule_valid or self._rule_store_blocked:
            self._set_status("invalid", "预览规则无法核验；没有生成名称预览。")
            return False
        selected_count = self.search.selected_count
        if selected_count <= 0:
            self._set_status("idle", "请先从当前搜索结果中选择文件。")
            return False
        if selected_count > _MAX_ITEMS:
            self._set_status("invalid", "单次最多选择 20 项；没有生成名称预览。")
            return False
        records = self.search.selected_source_records()
        if len(records) != selected_count or not records:
            self._set_status("stale", "当前选择与搜索结果不一致；请重新搜索后再预览。")
            return False
        directory_id = self.search.selected_directory_id
        directory_key = self.search.selected_directory_registry_key
        generation = self.search.generation
        if directory_id is None or not directory_key:
            self._set_status("permission_denied", "当前目录没有有效的本机登记；无法生成名称预览。")
            return False
        if any(record.directory_id != directory_id or record.directory_key != directory_key
               or record.generation != generation for record in records):
            self._set_status("stale", "搜索结果已变化；请重新搜索后再预览。")
            return False
        marker = records[0].search_authorization_marker
        if marker is None or any(record.search_authorization_marker != marker for record in records):
            self._set_status("permission_denied", "搜索授权历史无法核验；没有生成名称预览。")
            return False
        try:
            root, root_identity = self._validate_scope(directory_id, directory_key, marker)
            initial_directory_state, existing_names = self._read_directory_names(root, root_identity)
        except PermissionDenied:
            self._set_status("permission_denied", "搜索授权已撤销、目录已停用或目录身份变化；请重新核验授权。")
            return False
        except (OSError, ValueError, TypeError, RuntimeError, FileSafetyError):
            self._set_status("unavailable", "目录状态无法安全核验；没有生成名称预览。")
            return False

        candidates: list[dict[str, Any]] = []
        selected_source_names: set[str] = set()
        for index, record in enumerate(records):
            source_name = self._safe_name(record.source_path.name)
            selected_source_names.add(record.source_path.name.casefold())
            item: dict[str, Any] = {
                "source_name": source_name,
                "destination_name": "无法生成",
                "precheck_status": "",
                "status_code": "blocked",
            }
            try:
                relative = self._normalized_relative_path(root, record.source_path)
                if len(relative.parts) != 1:
                    item["precheck_status"] = "仅支持当前目录中的文件；此项未纳入预览。"
                    candidates.append(item)
                    continue
                safe_source = validate_file_in_directory(root, record.source_path)
                if (directory_identity(root) != root_identity
                        or directory_identity(record.source_path.parent) != record.parent_identity
                        or record.parent_identity != root_identity
                        or file_identity(safe_source) != record.identity):
                    item["precheck_status"] = "文件或目录状态已变化，请重新搜索。"
                    candidates.append(item)
                    continue
                target_name = _target_name(record.source_path.name, index, self._rule)
                validate_windows_component(target_name)
                destination = root / target_name
                if self._path_length_units(destination) >= 240:
                    raise FileSafetyError("Windows 兼容路径长度过长")
                item["destination_name"] = self._safe_name(target_name)
                item["target_name"] = target_name
                item["status_code"] = "candidate"
                candidates.append(item)
            except FileSafetyError as exc:
                item["precheck_status"] = self._invalid_name_reason(str(exc))
                item["status_code"] = "invalid"
                candidates.append(item)
            except (OSError, ValueError, TypeError):
                item["precheck_status"] = "文件身份或路径无法核验，请重新搜索。"
                item["status_code"] = "blocked"
                candidates.append(item)

        target_positions: dict[str, list[int]] = {}
        for index, item in enumerate(candidates):
            if item["status_code"] == "candidate":
                key = str(item["target_name"]).casefold()
                target_positions.setdefault(key, []).append(index)
        for positions in target_positions.values():
            if len(positions) > 1:
                for position in positions:
                    candidates[position]["status_code"] = "conflict"
                    candidates[position]["precheck_status"] = "多个所选文件会生成相同名称。"

        for record, item in zip(records, candidates):
            if item["status_code"] != "candidate":
                continue
            source_key = record.source_path.name.casefold()
            raw_target_name = str(item["target_name"])
            target_key = raw_target_name.casefold()
            if target_key == source_key and raw_target_name == record.source_path.name:
                item["status_code"] = "unchanged"
                item["precheck_status"] = "规则不会改变此文件名称。"
            elif target_key == source_key:
                item["status_code"] = "conflict"
                item["precheck_status"] = "新旧名称在 Windows 名称比较下相同。"
            elif target_key in selected_source_names:
                item["status_code"] = "conflict"
                item["precheck_status"] = "目标名称与另一项所选文件重合。"
            elif target_key in existing_names:
                item["status_code"] = "conflict"
                item["precheck_status"] = "目标名称已存在或大小写不敏感地冲突。"
            else:
                item["status_code"] = "ready"
                item["precheck_status"] = "名称变化建议；不会执行文件操作。"

        try:
            current_root, current_identity = self._validate_scope(directory_id, directory_key, marker)
            final_directory_state, _names_after = self._read_directory_names(current_root, current_identity)
            if (current_identity != root_identity or final_directory_state != initial_directory_state
                    or self.search.generation != generation
                    or self.search.selected_directory_id != directory_id
                    or self.search.selected_directory_registry_key != directory_key
                    or self.search.selected_source_records() != records):
                raise PermissionDenied("directory or search snapshot changed")
            if any(file_identity(record.source_path) != record.identity
                   or directory_identity(record.source_path.parent) != record.parent_identity
                   for record in records):
                raise PermissionDenied("selected file identity changed")
        except PermissionDenied:
            self._set_status("stale", "预览期间目录、授权或文件状态发生变化；请重新搜索。")
            return False
        except (OSError, ValueError, TypeError, RuntimeError, FileSafetyError):
            self._set_status("unavailable", "预览期间无法复核目录状态；结果未保留。")
            return False

        self._items = tuple({
            "source_name": str(item["source_name"]),
            "destination_name": str(item["destination_name"]),
            "precheck_status": str(item["precheck_status"]),
            "status_code": str(item["status_code"]),
        } for item in candidates)
        self._conflict_count = sum(item["status_code"] != "ready" for item in candidates)
        self._omitted_count = self._conflict_count
        self._preview_generation = generation
        self._preview_directory_id = directory_id
        self._preview_directory_key = directory_key
        self._preview_selection_keys = tuple(sorted(record.selection_key for record in records))
        self._preview_authorization_marker = marker
        self._preview_file_records = tuple(records)
        now_utc = datetime.now(timezone.utc)
        self._snapshot_created_at_utc = now_utc.isoformat(timespec="seconds")
        expires_utc = datetime.fromtimestamp(
            now_utc.timestamp() + _PREVIEW_TTL_SECONDS, timezone.utc,
        )
        self._expires_at_utc = expires_utc.isoformat(timespec="seconds")
        self._expires_monotonic = time.monotonic() + _PREVIEW_TTL_SECONDS
        self._lifecycle = "preview_ready" if self._conflict_count == 0 else "preview_with_warnings"
        self._status = (
            f"已生成 {len(candidates)} 项名称预览，其中 {self._conflict_count} 项需要核查。"
            "预览仅供查看，不会修改文件或创建执行任务。"
        )
        return True

    def cancel_preview(self) -> bool:
        self._assert_owner_thread()
        if not self.has_current_plan:
            self._clear_preview()
            self._set_status("cancelled", "名称预览已清除；文件未更改。")
            return True
        self._clear_preview()
        self._set_status("cancelled", "名称预览已取消；文件未更改。")
        return True

    def guard_before_source_change(self) -> bool:
        self._assert_owner_thread()
        if self._preview_file_records:
            self._clear_preview()
            self._set_status("stale", "搜索结果或规则变化；旧名称预览已清除，文件未更改。")
        return True

    def on_search_changed(self) -> None:
        self._assert_owner_thread()
        if not self._preview_file_records:
            return
        self._expire_if_needed()
        if not self._preview_file_records:
            return
        if (self.search.generation != self._preview_generation
                or self.search.selected_directory_id != self._preview_directory_id
                or self.search.selected_directory_registry_key != self._preview_directory_key
                or tuple(sorted(record.selection_key for record in self.search.selected_source_records()))
                != self._preview_selection_keys):
            self._clear_preview()
            self._set_status("stale", "搜索结果或选择已变化；旧名称预览已清除。")
            return
        try:
            self._validate_scope(
                int(self._preview_directory_id), str(self._preview_directory_key),
                self._preview_authorization_marker,
            )
            if any(file_identity(record.source_path) != record.identity
                   or directory_identity(record.source_path.parent) != record.parent_identity
                   for record in self._preview_file_records):
                raise PermissionDenied("selected file identity changed")
        except (PermissionDenied, OSError, ValueError, TypeError, RuntimeError, FileSafetyError):
            self._clear_preview()
            self._set_status("stale", "授权或文件状态已变化；旧名称预览已清除。")

    def expire_preview(self) -> None:
        self._assert_owner_thread()
        if self._expires_monotonic is not None and time.monotonic() >= self._expires_monotonic:
            self._expire_if_needed(force=True)

    def _expire_if_needed(self, *, force: bool = False) -> None:
        if self._expires_monotonic is None:
            return
        if force or time.monotonic() >= self._expires_monotonic:
            self._clear_preview()
            self._set_status("expired", "名称预览已过期；请重新搜索并生成。")

    def _validate_scope(
        self,
        directory_id: int,
        directory_key: str,
        expected_marker: tuple[int, str, int, str, int] | None,
    ) -> tuple[Path, DirectoryIdentity]:
        if self._closed or self.directory_registry is None:
            raise PermissionDenied("preview service unavailable")
        registration = self.directory_registry.get(directory_key)
        if (registration is None or not bool(registration.get("active"))
                or bool(registration.get("requires_reauthorization"))
                or registration.get("v1_directory_id") != directory_id):
            raise PermissionDenied("directory registration unavailable")
        registered_identity = registration.get("identity")
        if not isinstance(registered_identity, DirectoryIdentity):
            raise PermissionDenied("directory identity is invalid")
        try:
            root, current_identity = self.directory_registry.validate_record(registration)
            permission_root, _recursive = self.tasks.permissions.check_file_directory(
                "file.search", directory_id, "filesystem.search",
            )
        except (PermissionDenied, OSError, ValueError, TypeError, RuntimeError) as exc:
            raise PermissionDenied("search authorization or directory identity unavailable") from exc
        v1_directory = self.store.get_file_directory(directory_id)
        if v1_directory is None or not bool(v1_directory["enabled"]):
            raise PermissionDenied("V1 directory is disabled")
        grant = self.store.file_directory_grant(directory_id, "file.search", "filesystem.search")
        if grant is None or not bool(grant["enabled"]):
            raise PermissionDenied("search grant is disabled")
        if (registered_identity != current_identity
                or current_identity != directory_identity(root)
                or os.path.normcase(str(root)) != os.path.normcase(str(registration["canonical_path"]))
                or os.path.normcase(str(permission_root.resolve(strict=True))) != os.path.normcase(str(root))
                or os.path.normcase(str(v1_directory["canonical_path"])) != os.path.normcase(str(root))
                or self.directory_registry._overlaps(root, self.search.isolated_root)
                or self._is_sensitive_directory(root)):
            raise PermissionDenied("directory identity is outside the preview boundary")
        marker = self.search._search_authorization_marker(directory_id, fresh=True)
        if marker is None or (expected_marker is not None and marker != expected_marker):
            raise PermissionDenied("search authorization history changed")
        if expected_marker is not None and marker != expected_marker:
            raise PermissionDenied("search authorization history changed")
        return root, current_identity

    def _is_sensitive_directory(self, root: Path) -> bool:
        roots = list(self._protected_roots)
        for variable in (
            "WINDIR", "ProgramFiles", "ProgramFiles(x86)", "ProgramData",
            "LOCALAPPDATA", "APPDATA",
        ):
            value = os.environ.get(variable)
            if value:
                roots.append(Path(value))
        normalized_root = Path(os.path.abspath(root))
        for protected in roots:
            try:
                protected_path = Path(os.path.abspath(protected))
                if self.directory_registry._overlaps(normalized_root, protected_path):
                    return True
            except (OSError, ValueError, TypeError):
                return True
        return False

    @staticmethod
    def _normalized_relative_path(root: Path, source: Path) -> Path:
        if not source.is_absolute():
            raise FileSafetyError("relative source required")
        normalized_root = Path(os.path.abspath(root))
        normalized_source = Path(os.path.abspath(source))
        try:
            relative = normalized_source.relative_to(normalized_root)
        except ValueError as exc:
            raise FileSafetyError("source outside selected directory") from exc
        windows_relative = PureWindowsPath(str(relative))
        if (windows_relative.is_absolute() or not relative.parts
                or any(part in {"", ".", ".."} or ":" in part
                       or "/" in part or "\\" in part
                       or any(unicodedata.category(char) in _CONTROL_CATEGORIES for char in part)
                       for part in relative.parts)):
            raise FileSafetyError("unsafe relative path")
        return relative

    def _read_directory_names(
        self, root: Path, expected_identity: DirectoryIdentity,
    ) -> tuple[tuple[int, int, int, int], set[str]]:
        self._assert_no_reparse_chain(root)
        before = root.lstat()
        identity = directory_identity(root)
        if identity != expected_identity or not stat.S_ISDIR(before.st_mode):
            raise PermissionDenied("directory changed")
        names: set[str] = set()
        with os.scandir(root) as entries:
            for entry in entries:
                names.add(entry.name.casefold())
                if len(names) > _MAX_DIRECTORY_ENTRIES:
                    raise FileSafetyError("目录条目数量超过预览完整核验上限")
        after = root.lstat()
        after_identity = directory_identity(root)
        state = (
            int(after.st_dev), int(after.st_ino), int(getattr(after, "st_mtime_ns", 0)),
            int(getattr(after, "st_ctime_ns", 0)),
        )
        if (after_identity != expected_identity
                or int(before.st_mtime_ns) != int(after.st_mtime_ns)
                or int(before.st_ctime_ns) != int(after.st_ctime_ns)):
            raise PermissionDenied("directory contents changed while reading")
        return state, names

    @staticmethod
    def _assert_no_reparse_chain(path: Path) -> None:
        current = Path(path.anchor)
        components = [current]
        for part in path.parts[1:]:
            current = current / part
            components.append(current)
        for component in components:
            details = component.lstat()
            if stat.S_ISLNK(details.st_mode) or int(getattr(details, "st_file_attributes", 0)) & _REPARSE_POINT:
                raise FileSafetyError("link or reparse point")

    @staticmethod
    def _path_length_units(path: Path) -> int:
        return len(str(path).encode("utf-16-le")) // 2

    @staticmethod
    def _invalid_name_reason(message: str) -> str:
        lowered = message.casefold()
        if "保留设备名" in message:
            return "目标名称属于 Windows 保留名称。"
        if "非法字符" in message:
            return "目标名称包含 Windows 不支持的字符。"
        if "句点或空格结尾" in message:
            return "目标名称不能以空格或句点结尾。"
        if "长度" in message:
            return "目标名称或完整路径超过 Windows 支持长度。"
        if "不能为空" in message or "相对路径片段" in message:
            return "无法生成有效的目标名称。"
        if "unsupported" in lowered:
            return "当前规则不能生成名称。"
        return "目标名称不符合 Windows 文件名规则。"

    def _clear_preview(self) -> None:
        self._items = ()
        self._conflict_count = 0
        self._omitted_count = 0
        self._preview_generation = None
        self._preview_directory_id = None
        self._preview_directory_key = None
        self._preview_selection_keys = ()
        self._preview_authorization_marker = None
        self._preview_file_records = ()
        self._snapshot_created_at_utc = ""
        self._expires_at_utc = ""
        self._expires_monotonic = None

    def _set_status(self, lifecycle: str, status: str) -> None:
        self._lifecycle = lifecycle
        self._status = status

    def close(self) -> None:
        self._assert_owner_thread()
        if self._closed:
            return
        self._clear_preview()
        self.search.set_plan_guard(None)
        self._closed = True
        self._set_status("disabled", "名称预览服务已关闭。")
