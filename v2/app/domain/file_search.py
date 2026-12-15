"""V2 adapter for the explicitly enabled, synthetic V1 file-search experiment."""

from __future__ import annotations

from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
import json
import os
import re
import secrets
import threading
import time
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable
from contextlib import contextmanager

from super_brain.coordination import SchedulingWait
from super_brain.file_operations import (
    DirectoryIdentity, FileIdentity, FileSafetyError, FileSearchOptions,
    directory_identity, file_identity, secure_directory_snapshot,
    validate_file_in_directory, validate_windows_component,
)
from super_brain.permissions import PermissionDenied
from super_brain.tasking import FileSearchRequest, TaskService, execute_file_search_and_audit
from super_brain.storage import LocalStore


_MAX_DIRECTORIES = 20
_MAX_KEYWORD_LENGTH = 100
_MAX_EXTENSION_LENGTH = 12
_PAGE_SIZE = 20
_AUDIT_SQL = """SELECT skill_id, permission, action, decision
                   FROM permission_audit WHERE task_id = ? ORDER BY id LIMIT 21"""
_CONTROL = {"Cc", "Cf", "Cs", "Co", "Cn"}
_ORGANIZATION_PLAN_TTL_SECONDS = 300
_ORGANIZATION_SCAN_MAX_DEPTH = 32
_ORGANIZATION_SCAN_MAX_ENTRIES = 100_000


@dataclass(frozen=True)
class _DirectoryRecord:
    selection_index: int
    directory_id: int
    canonical_path: str
    recursive: bool
    enabled: bool
    grant_enabled: bool
    rename_grant_enabled: bool
    identity_valid: bool
    label: str
    open_grant_enabled: bool = False
    registry_key: str | None = None
    registered: bool = False
    requires_reauthorization: bool = False

    def to_dict(self) -> dict[str, object]:
        if self.registered and self.requires_reauthorization:
            status = "目录身份变化，需要重新授权"
        elif not self.enabled:
            status = "目录已停用"
        elif not self.grant_enabled:
            status = "搜索授权未启用"
        elif not self.identity_valid:
            status = "目录身份需核查"
        else:
            status = "已授权，可搜索"
        value = {
            "selection_index": self.selection_index,
            "label": self.label,
            "authorization_status": status,
            "search_enabled": bool(self.enabled and self.grant_enabled and self.identity_valid),
            "recursive": self.recursive,
            "scope_label": "包含子目录" if self.recursive else "仅当前目录",
            "rename_preview_enabled": bool(
                self.enabled and self.grant_enabled and self.rename_grant_enabled and self.identity_valid
            ),
        }
        if self.registered:
            value.update({
                "registered": True,
                "active": self.enabled,
                "search_authorized": self.grant_enabled,
                "open_directory_authorized": self.open_grant_enabled,
                "requires_reauthorization": self.requires_reauthorization,
                "location_enabled": bool(
                    self.enabled and self.grant_enabled and self.open_grant_enabled
                    and self.identity_valid and not self.requires_reauthorization
                ),
            })
        return value


@dataclass(frozen=True)
class _SelectedFile:
    selection_key: str
    generation: int
    directory_id: int
    source_path: Path
    identity: FileIdentity
    parent_identity: DirectoryIdentity
    directory_key: str | None = None
    search_authorization_marker: tuple[int, str, int, str, int, int] | None = None


class FileSearchAdapter:
    """Keeps V1 IDs, requests, paths and errors inside Python; emits safe view DTOs."""

    def __init__(
        self,
        tasks: TaskService,
        store: LocalStore,
        *,
        isolated_root: str | Path,
        database_path: str | Path,
        worker_fn: Callable[..., Any] | None = None,
        directory_registry: Any | None = None,
        read_only_rename_preview: bool = False,
    ) -> None:
        if tasks.store is not store:
            raise ValueError("FileSearchAdapter and TaskService must share LocalStore")
        self.tasks = tasks
        self.store = store
        self.isolated_root = Path(isolated_root).resolve(strict=True)
        self.database_path = Path(database_path).resolve(strict=True)
        if not self._is_within_root(self.database_path, self.isolated_root):
            raise ValueError("file search database must be inside the isolated root")
        if directory_registry is not None and (
                directory_registry.store is not store or directory_registry.tasks is not tasks):
            raise ValueError("persistent directory registry must share this TaskService and LocalStore")
        self.directory_registry = directory_registry
        self.read_only_rename_preview = bool(read_only_rename_preview)
        self._search_authorization_marker_cache: tuple[
            int, int, tuple[int, str, int, str, int, int] | None,
        ] | None = None
        self._owner_thread = threading.get_ident()
        self._worker_fn = worker_fn or execute_file_search_and_audit
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="v2-file-search")
        self._directories: tuple[_DirectoryRecord, ...] = ()
        self._selected_directory_index = 0
        self._keyword = ""
        self._extension_filter = ""
        self._minimum_size_filter = ""
        self._maximum_size_filter = ""
        self._modified_after_filter = ""
        self._modified_before_filter = ""
        self._page = 1
        self._results: tuple[dict[str, object], ...] = ()
        self._selected_files: dict[str, _SelectedFile] = {}
        self._selected_keys: set[str] = set()
        self._accepted_organization_suggestions: set[str] = set()
        self._organization_plan_items: tuple[dict[str, object], ...] = ()
        self._organization_plan_state = "idle"
        self._organization_plan_status = "尚未生成整理规划。"
        self._organization_plan_future: Future | None = None
        self._organization_plan_cancel_event: threading.Event | None = None
        self._organization_plan_context: dict[str, Any] | None = None
        self._organization_plan_invalidated = threading.Event()
        self._organization_plan_expires_at = 0.0
        self._organization_plan_last_auth_check = 0.0
        self._plan_guard: Callable[[], bool] | None = None
        self._total_matches = 0
        self._scanned_entries = 0
        self._skipped_links = 0
        self._error_count = 0
        self._truncated = False
        self._lifecycle = "idle"
        self._status = "选择本次会话生成的合成目录；输入条件不会自动搜索。"
        self._generation = 0
        self._future: Future | None = None
        self._cancel_event: threading.Event | None = None
        self._context: dict[str, Any] | None = None
        self._pending_task_id: str | None = None
        self._closed = False
        self._authorization_intent: dict[str, object] | None = None
        self._unresolved_directory_operation: dict[str, object] | None = None
        self.refresh_directories()

    def _assert_owner_thread(self) -> None:
        if threading.get_ident() != self._owner_thread:
            raise RuntimeError("file search and its SQLite store must be accessed on the owner thread")

    @staticmethod
    def _safe_text(value: object, maximum: int = 180) -> str:
        text = str(value or "")
        cleaned = "".join("�" if unicodedata.category(character) in _CONTROL else character for character in text)
        cleaned = cleaned.strip()
        if len(cleaned) > maximum:
            cleaned = cleaned[: maximum - 1] + "…"
        return cleaned or "（未命名）"

    @staticmethod
    def _is_within_root(path: Path, root: Path) -> bool:
        try:
            return os.path.commonpath((os.path.normcase(str(path)), os.path.normcase(str(root)))) == os.path.normcase(str(root))
        except (OSError, ValueError):
            return False

    @property
    def directories(self) -> tuple[dict[str, object], ...]:
        return tuple(directory.to_dict() for directory in self._directories)

    @property
    def selected_directory_index(self) -> int:
        return self._selected_directory_index

    @property
    def selected_directory_id(self) -> int | None:
        selected = self._selected_directory()
        return selected.directory_id if selected is not None and selected.directory_id > 0 else None

    @property
    def selected_directory_registry_key(self) -> str | None:
        selected = self._selected_directory()
        return selected.registry_key if selected is not None else None

    @property
    def selected_directory_path(self) -> str | None:
        selected = self._selected_directory()
        return selected.canonical_path if selected is not None else None

    @property
    def selected_directory_rename_enabled(self) -> bool:
        selected = self._selected_directory()
        if selected is None:
            return False
        if self.read_only_rename_preview and selected.registered:
            return bool(selected.to_dict()["search_enabled"])
        return bool(selected.to_dict()["rename_preview_enabled"])

    @property
    def persistent_mode(self) -> bool:
        return self.directory_registry is not None

    @property
    def rename_capability_enabled(self) -> bool:
        # Keep the preview-rule editor available in the persistent profile.
        # Actual preview generation remains gated by the exact V1 directory grant.
        return not self._closed

    @property
    def selected_open_directory_enabled(self) -> bool:
        selected = self._selected_directory()
        return bool(selected and selected.registered and selected.enabled
                    and selected.grant_enabled and selected.open_grant_enabled
                    and selected.identity_valid)

    @property
    def pending_authorization(self) -> dict[str, object]:
        intent = self._authorization_intent
        if not intent:
            return {}
        return {
            "token": str(intent["token"]),
            "permission": str(intent["permission"]),
            "directory_label": str(intent["directory_label"]),
            "scope_label": str(intent["scope_label"]),
        }

    @property
    def selected_count(self) -> int:
        return len(self._selected_keys)

    @property
    def generation(self) -> int:
        return self._generation

    def set_plan_guard(self, guard: Callable[[], bool] | None) -> None:
        self._plan_guard = guard

    def selected_source_records(self) -> tuple[_SelectedFile, ...]:
        """Return Python-owned identities for the current result generation only."""
        self._assert_owner_thread()
        selected = self._selected_directory()
        if selected is None or not self.selected_directory_rename_enabled:
            return ()
        records = []
        for row in self._results:
            key = str(row.get("selection_key", ""))
            record = self._selected_files.get(key)
            if key in self._selected_keys and record is not None:
                if (record.generation == self._generation
                        and record.directory_id == selected.directory_id):
                    records.append(record)
        return tuple(records)

    @property
    def keyword(self) -> str:
        return self._keyword

    @property
    def extension_filter(self) -> str:
        return self._extension_filter

    @property
    def minimum_size_filter(self) -> str:
        return self._minimum_size_filter

    @property
    def maximum_size_filter(self) -> str:
        return self._maximum_size_filter

    @property
    def modified_after_filter(self) -> str:
        return self._modified_after_filter

    @property
    def modified_before_filter(self) -> str:
        return self._modified_before_filter

    @property
    def results(self) -> tuple[dict[str, object], ...]:
        return self._results

    @property
    def lifecycle(self) -> str:
        return self._lifecycle

    @property
    def status(self) -> str:
        return self._status

    @property
    def page(self) -> int:
        return self._page

    @property
    def page_size(self) -> int:
        return _PAGE_SIZE

    @property
    def total_matches(self) -> int:
        return self._total_matches

    @property
    def scanned_entries(self) -> int:
        return self._scanned_entries

    @property
    def skipped_links(self) -> int:
        return self._skipped_links

    @property
    def error_count(self) -> int:
        return self._error_count

    @property
    def truncated(self) -> bool:
        return self._truncated

    @property
    def busy(self) -> bool:
        # A completed future still owns the only result context until poll()
        # verifies its task and audit. Do not let a second click replace it.
        return self._future is not None or self._organization_plan_future is not None

    @property
    def can_cancel(self) -> bool:
        return bool(self._future is not None and self._cancel_event is not None)

    @property
    def organization_plan_state(self) -> str:
        self._expire_organization_plan()
        return self._organization_plan_state

    @property
    def organization_plan_status(self) -> str:
        self._expire_organization_plan()
        return self._organization_plan_status

    @property
    def organization_plan(self) -> tuple[dict[str, object], ...]:
        self._expire_organization_plan()
        return tuple(dict(item) for item in self._organization_plan_items)

    @property
    def has_organization_plan(self) -> bool:
        self._expire_organization_plan()
        return bool(self._organization_plan_items)

    @property
    def can_prepare_organization_plan(self) -> bool:
        selected = self._selected_directory()
        return bool(
            not self._closed and self.persistent_mode and not self.busy
            and self._pending_task_id is None and selected is not None
            and selected.registered and selected.directory_id > 0
            and selected.to_dict()["search_enabled"]
            and any(str(row.get("organization_key", "")) in self._accepted_organization_suggestions
                    for row in self._results)
        )

    @property
    def can_cancel_organization_plan(self) -> bool:
        return bool(self._organization_plan_future is not None
                    or self._organization_plan_items)

    @property
    def can_search(self) -> bool:
        return bool(
            not self._closed
            and self._unresolved_directory_operation is None
            and not self.busy
            and self._pending_task_id is None
            and self._selected_directory() is not None
            and self._selected_directory().to_dict()["search_enabled"]
        )

    @property
    def can_previous_page(self) -> bool:
        return self._page > 1 and not self.busy and self._pending_task_id is None

    @property
    def can_next_page(self) -> bool:
        return (
            self._total_matches > self._page * _PAGE_SIZE
            and not self.busy
            and self._pending_task_id is None
        )

    @property
    def has_unresolved_pending_task(self) -> bool:
        return self._pending_task_id is not None

    def _selected_directory(self) -> _DirectoryRecord | None:
        return next(
            (item for item in self._directories if item.selection_index == self._selected_directory_index),
            None,
        )

    def _set_status(self, lifecycle: str, text: str) -> None:
        self._lifecycle = lifecycle
        self._status = text

    def _clear_results(self) -> None:
        self._invalidate_organization_plan()
        self._results = ()
        self._selected_files.clear()
        self._selected_keys.clear()
        self._accepted_organization_suggestions.clear()
        self._total_matches = 0
        self._scanned_entries = 0
        self._skipped_links = 0
        self._error_count = 0
        self._truncated = False

    def _invalidate_organization_plan(self, reason: str = "搜索条件或授权状态已变化；旧整理规划已清除。") -> None:
        self._organization_plan_invalidated.set()
        if self._organization_plan_future is None and not self._organization_plan_items:
            return
        if self._organization_plan_cancel_event is not None:
            self._organization_plan_cancel_event.set()
        self._organization_plan_items = ()
        self._organization_plan_context = None
        self._organization_plan_expires_at = 0.0
        self._organization_plan_state = "stale"
        self._organization_plan_status = reason

    def _expire_organization_plan(self) -> None:
        if (self._organization_plan_items and self._organization_plan_expires_at > 0
                and time.monotonic() >= self._organization_plan_expires_at):
            self._organization_plan_invalidated.set()
            self._organization_plan_items = ()
            self._organization_plan_context = None
            self._organization_plan_expires_at = 0.0
            self._organization_plan_state = "expired"
            self._organization_plan_status = "整理规划已超过 5 分钟有效期；请重新核对。"

    def _organization_search_authorization_marker(
        self, directory_id: int,
    ) -> tuple[int, str, int, str, int, int] | None:
        """Snapshot the current search grant independently of rename-preview capability."""
        try:
            directory = self.store.get_file_directory(directory_id)
            grant = self.store.file_directory_grant(
                directory_id, "file.search", "filesystem.search",
            )
            if (directory is None or grant is None or not bool(directory["enabled"])
                    or not bool(grant["enabled"])):
                return None
            audit = self.store.connection.execute(
                """SELECT COALESCE(MAX(id), 0) AS watermark FROM permission_audit
                   WHERE skill_id = 'file.search' AND permission = 'filesystem.search'
                     AND action IN ('file_directory_authorization', 'file_directory_grant_changed')
                     AND json_valid(details_json) = 1
                     AND CAST(json_extract(details_json, '$.directory_id') AS INTEGER) = ?""",
                (directory_id,),
            ).fetchone()
            return (
                int(grant["id"]), str(grant["updated_at_utc"]), int(audit["watermark"]),
                str(directory["updated_at_utc"]), int(directory["enabled"]),
                int(grant["recursive"]),
            )
        except Exception:
            return None

    def _persistent_directory_records(self) -> list[_DirectoryRecord]:
        registry = self.directory_registry
        if registry is None:
            return []
        records: list[_DirectoryRecord] = []
        for selection_index, registered in enumerate(registry.records(), start=1):
            directory_key = str(registered["key"])
            directory_id_value = registered.get("v1_directory_id")
            directory_id = int(directory_id_value) if isinstance(directory_id_value, int) else 0
            canonical = str(registered["canonical_path"])
            enabled = bool(registered["active"])
            identity_valid = False
            search_grant_enabled = False
            open_grant_enabled = False
            recursive = bool(registered["recursive"])
            try:
                checked_path, _ = registry.validate_path_identity(registered)
                identity_valid = os.path.normcase(str(checked_path)) == os.path.normcase(canonical)
            except (OSError, ValueError, TypeError):
                identity_valid = False
            if directory_id > 0:
                row = self.store.get_file_directory(directory_id)
                same_v1_target = bool(
                    row is not None
                    and os.path.normcase(str(row["canonical_path"])) == os.path.normcase(canonical)
                )
                if same_v1_target:
                    search = self.store.file_directory_grant(directory_id, "file.search", "filesystem.search")
                    opened = self.store.file_directory_grant(
                        directory_id, "filesystem.open_directory", "filesystem.open_directory",
                    )
                    search_grant_enabled = bool(search and search["enabled"])
                    open_grant_enabled = bool(opened and opened["enabled"])
                    recursive = bool(search["recursive"] if search is not None else registered["recursive"])
                    usable = bool(enabled and not registered["requires_reauthorization"] and identity_valid)
                    if usable and search_grant_enabled:
                        try:
                            checked_root, checked_recursive = self.tasks.permissions.check_file_directory(
                                "file.search", directory_id, "filesystem.search",
                            )
                            identity_valid = identity_valid and os.path.normcase(
                                str(checked_root.resolve(strict=True))
                            ) == os.path.normcase(canonical)
                            recursive = bool(checked_recursive)
                        except (PermissionDenied, OSError, ValueError, TypeError):
                            search_grant_enabled = False
                    if usable and open_grant_enabled:
                        try:
                            opened_root, _ = self.tasks.permissions.check_file_directory(
                                "filesystem.open_directory", directory_id, "filesystem.open_directory",
                            )
                            identity_valid = identity_valid and os.path.normcase(
                                str(opened_root.resolve(strict=True))
                            ) == os.path.normcase(canonical)
                        except (PermissionDenied, OSError, ValueError, TypeError):
                            open_grant_enabled = False
                else:
                    search_grant_enabled = False
                    open_grant_enabled = False
                    identity_valid = False
            if registered["requires_reauthorization"]:
                search_grant_enabled = False
                open_grant_enabled = False
            records.append(_DirectoryRecord(
                selection_index, directory_id, canonical, recursive, enabled,
                search_grant_enabled, False, identity_valid,
                str(registered["display_name"]), open_grant_enabled,
                directory_key, True, bool(registered["requires_reauthorization"]),
            ))
        return records

    def _invalidate(self, text: str, *, cancel_active: bool = True) -> None:
        self._generation += 1
        self._clear_results()
        if cancel_active and self.can_cancel:
            self._cancel_event.set()
            self._set_status("cancelling", text + "正在请求停止上一项搜索；尚未确认终态。")
        elif self._pending_task_id is not None:
            self._set_status("unknown", text + "上一次任务仍在队列中；V1 未提供安全的文件搜索排队取消接口。")
        else:
            self._set_status("idle", text)

    def refresh_directories(self) -> bool:
        self._assert_owner_thread()
        self._authorization_intent = None
        if self._plan_guard is not None and not self._plan_guard():
            self._set_status("unknown", "现有预览取消状态无法核实；目录列表未刷新。")
            return False
        self._invalidate("目录列表刷新使旧结果失效；", cancel_active=True)
        before_changes = int(self.store.connection.total_changes)
        try:
            if self.directory_registry is not None:
                records = self._persistent_directory_records()
            else:
                rows = self.store.list_file_directories(limit=_MAX_DIRECTORIES)
                records = []
                for selection_index, row in enumerate(rows, start=1):
                    directory_id = int(row["id"])
                    canonical = str(row["canonical_path"])
                    scoped = self._is_within_root(Path(os.path.normcase(canonical)), self.isolated_root)
                    grants = row.get("grants", [])
                    grant = next((item for item in grants if (
                        item.get("skill_id") == "file.search"
                        and item.get("permission") == "filesystem.search"
                    )), None)
                    enabled = bool(row.get("enabled"))
                    grant_enabled = bool(grant and grant.get("enabled"))
                    rename_grant = next((item for item in grants if (
                        item.get("skill_id") == "file.rename"
                        and item.get("permission") == "filesystem.rename"
                    )), None)
                    rename_grant_enabled = bool(rename_grant and rename_grant.get("enabled"))
                    recursive = bool(grant and grant.get("recursive"))
                    identity_valid = scoped
                    if enabled and grant_enabled and scoped:
                        try:
                            checked_root, checked_recursive = self.tasks.permissions.check_file_directory(
                                "file.search", directory_id, "filesystem.search",
                            )
                            identity_valid = (
                                self._is_within_root(checked_root.resolve(strict=True), self.isolated_root)
                                and os.path.normcase(str(checked_root)) == os.path.normcase(canonical)
                            )
                            recursive = bool(checked_recursive)
                        except (PermissionDenied, OSError, ValueError, TypeError):
                            identity_valid = False
                    if enabled and rename_grant_enabled and scoped:
                        try:
                            rename_root, _ = self.tasks.permissions.check_file_directory(
                                "file.rename", directory_id, "filesystem.rename",
                            )
                            identity_valid = identity_valid and (
                                self._is_within_root(rename_root.resolve(strict=True), self.isolated_root)
                                and os.path.normcase(str(rename_root)) == os.path.normcase(canonical)
                            )
                        except (PermissionDenied, OSError, ValueError, TypeError):
                            rename_grant_enabled = False
                    records.append(_DirectoryRecord(
                        selection_index, directory_id, canonical, recursive, enabled,
                        grant_enabled, rename_grant_enabled, identity_valid,
                        "合成重命名预览目录" if rename_grant_enabled else f"合成目录 {selection_index}",
                    ))
            after_changes = int(self.store.connection.total_changes)
        except Exception:
            self._directories = ()
            self._selected_directory_index = 0
            self._clear_results()
            self._set_status("unknown", "目录授权状态读取失败；没有显示搜索结果。")
            return False
        if before_changes != after_changes:
            self._directories = ()
            self._selected_directory_index = 0
            self._clear_results()
            self._set_status("unknown", "目录列表读取期间数据库发生变化；状态需核查。")
            return False
        old_selected = self._selected_directory()
        old_id = old_selected.directory_id if old_selected is not None else None
        old_key = old_selected.registry_key if old_selected is not None else None
        self._directories = tuple(records)
        preserved = next((item for item in records if (
            (old_key is not None and item.registry_key == old_key)
            or (old_key is None and item.directory_id == old_id)
        )), None)
        if preserved is not None:
            self._selected_directory_index = preserved.selection_index
        else:
            available = next((item for item in records if item.to_dict()["search_enabled"]), None)
            self._selected_directory_index = available.selection_index if available else 0
        if not records:
            self._set_status(
                "idle",
                "当前没有已登记本机目录。" if self.persistent_mode
                else "本次隔离会话没有可用的合成目录。",
            )
        elif self._selected_directory_index == 0:
            self._set_status(
                "permission_denied",
                "没有当前有效的目录搜索授权；未提交任务。" if self.persistent_mode
                else "没有当前有效的合成目录搜索授权；未提交任务。",
            )
        elif self._lifecycle in {"idle", "permission_denied"}:
            self._set_status("idle", "目录状态已刷新；输入条件不会自动搜索。")
        return True

    def select_directory(self, selection_index: int) -> bool:
        self._assert_owner_thread()
        if type(selection_index) is not int:
            return False
        record = next((item for item in self._directories if item.selection_index == selection_index), None)
        if record is None:
            self._set_status("permission_denied", "所选合成目录已变化；请刷新目录授权。")
            self._clear_results()
            return False
        if selection_index == self._selected_directory_index:
            return True
        if self._plan_guard is not None and not self._plan_guard():
            self._set_status("unknown", "现有预览取消状态无法核实；目录未切换。")
            return False
        self._invalidate("目录已切换；旧结果已清除。", cancel_active=True)
        self._selected_directory_index = selection_index
        self._authorization_intent = None
        if not record.to_dict()["search_enabled"]:
            self._set_status("permission_denied", record.to_dict()["authorization_status"] + "；未提交搜索任务。")
        elif not self.busy:
            self._set_status("idle", "已选择" + record.label + "（" + record.to_dict()["scope_label"] + "）；点击搜索后才会读取元数据。")
        return True

    def select_registered_directory(self, directory_key: str) -> bool:
        """Select one previously registered directory after fresh identity/grant checks."""
        self._assert_owner_thread()
        if (self.directory_registry is None or type(directory_key) is not str
                or not directory_key or not self.refresh_directories()):
            return False
        try:
            registered = self.directory_registry.get(directory_key)
            if (registered is None or not bool(registered.get("active"))
                    or bool(registered.get("requires_reauthorization"))):
                return False
            search_granted, open_granted, _enabled = self.directory_registry.permission_states(registered)
            if not (search_granted or open_granted):
                return False
            self.directory_registry.validate_path_identity(registered)
            record = next(
                (item for item in self._directories if item.registry_key == directory_key),
                None,
            )
            if record is None or not record.identity_valid:
                return False
            return self.select_directory(record.selection_index)
        except (OSError, RuntimeError, TypeError, ValueError):
            return False

    def register_directory(self, raw_path: str) -> bool:
        self._assert_owner_thread()
        if (self.directory_registry is None or self._closed or self.busy
                or self._unresolved_directory_operation is not None):
            return False
        try:
            candidate_path, candidate_identity = self.directory_registry.validate_candidate(raw_path)
        except (OSError, ValueError, TypeError):
            self._set_status("permission_denied", "无法安全登记此目录；请确认它是本机普通目录且身份可核验。")
            return False
        self._unresolved_directory_operation = {
            "kind": "registration", "canonical_path": str(candidate_path),
            "identity": candidate_identity,
        }
        try:
            key = self.directory_registry.register(raw_path, recursive=True)
            if not self.refresh_directories():
                return False
            record = next((item for item in self._directories if item.registry_key == key), None)
            if record is None:
                self._set_status("unknown", "目录已提交登记，但刷新结果无法核验；请只读复核。")
                return False
            self._selected_directory_index = record.selection_index
            self._unresolved_directory_operation = None
            self._set_status("idle", "目录已登记；尚未授予搜索或定位权限，也没有扫描目录内容。")
            return True
        except Exception:
            self._set_status("unknown", "登记操作结果无法核验；请执行只读状态核验。")
            return False

    def request_permission_confirmation(self, permission: str) -> dict[str, object]:
        self._assert_owner_thread()
        if (self.directory_registry is None or self._closed or self.busy
                or self._unresolved_directory_operation is not None):
            return {}
        if permission not in {"filesystem.search", "filesystem.open_directory"}:
            self._set_status("permission_denied", "不支持此目录权限。")
            return {}
        selected = self._selected_directory()
        if selected is None or not selected.registry_key:
            self._set_status("permission_denied", "请先选择并登记本机目录。")
            return {}
        record = self.directory_registry.get(selected.registry_key)
        if record is None:
            self._set_status("permission_denied", "目录登记已失效；请刷新后重试。")
            return {}
        try:
            self.directory_registry.validate_path_identity(record)
            if not bool(record["active"]):
                raise ValueError("directory inactive")
            search_enabled, open_enabled, _ = self.directory_registry.permission_states(record)
            if permission == "filesystem.search" and search_enabled:
                self._set_status("idle", "该目录已具有搜索授权。")
                return {}
            if permission == "filesystem.open_directory":
                if not search_enabled:
                    self._set_status("permission_denied", "先单独授予搜索权限，才能为搜索结果授权定位。")
                    return {}
                if open_enabled:
                    self._set_status("idle", "该目录已具有打开所在文件夹权限。")
                    return {}
        except (OSError, ValueError, TypeError):
            self._set_status("permission_denied", "目录身份或状态已变化；没有创建授权确认。")
            return {}
        token = secrets.token_urlsafe(24)
        intent = {
            "token": token,
            "permission": permission,
            "directory_key": selected.registry_key,
            "directory_label": selected.label,
            "scope_label": selected.to_dict()["scope_label"],
            "identity": record["identity"],
            "generation": self._generation,
            "selection_index": selected.selection_index,
            "expires_at": time.monotonic() + 300.0,
        }
        self._authorization_intent = intent
        return self.pending_authorization

    def cancel_permission_confirmation(self, token: str) -> bool:
        self._assert_owner_thread()
        intent = self._authorization_intent
        if (intent is None or type(token) is not str
                or not secrets.compare_digest(token, str(intent["token"]))):
            return False
        self._authorization_intent = None
        self._set_status("idle", "已取消目录授权；没有更改权限或扫描目录。")
        return True

    def confirm_permission(self, token: str) -> bool:
        self._assert_owner_thread()
        intent = self._authorization_intent
        if (intent is None or type(token) is not str
                or not secrets.compare_digest(token, str(intent["token"]))):
            return False
        self._authorization_intent = None
        selected = self._selected_directory()
        if (time.monotonic() > float(intent["expires_at"])
                or int(intent["generation"]) != self._generation
                or selected is None
                or selected.selection_index != int(intent["selection_index"])
                or selected.registry_key != intent["directory_key"]):
            self._set_status("permission_denied", "目录授权确认已过期或目标已变化；请重新核对。")
            return False
        self._unresolved_directory_operation = {
            "kind": "permission",
            "directory_key": str(intent["directory_key"]),
            "permission": str(intent["permission"]),
            "expected": True,
            "identity": intent["identity"],
        }
        try:
            record = self.directory_registry.get(str(intent["directory_key"]))
            if record is None:
                raise ValueError("registration missing")
            _path, identity = self.directory_registry.validate_record(record)
            if identity != intent["identity"]:
                raise ValueError("directory identity changed")
            directory_id = self.directory_registry.grant(
                str(intent["directory_key"]), str(intent["permission"]),
            )
            if directory_id <= 0:
                raise ValueError("V1 registration was not returned")
        except Exception:
            self._set_status("unknown", "授权写入结果无法确认；权限状态被阻断，请刷新并只读核验。")
            return False
        key = selected.registry_key
        if not self.refresh_directories():
            self._set_status("unknown", "授权已提交但界面回读失败；请刷新目录状态，不要重复确认。")
            return False
        refreshed = next((item for item in self._directories if item.registry_key == key), None)
        if refreshed is None or refreshed.directory_id != directory_id:
            self._set_status("unknown", "授权提交后的目录身份无法一致回读；请只读核验。")
            return False
        self._selected_directory_index = refreshed.selection_index
        self._unresolved_directory_operation = None
        label = "搜索" if intent["permission"] == "filesystem.search" else "打开所在文件夹"
        self._set_status("idle", f"已明确授予{label}权限；尚未搜索或打开任何目录。")
        return True

    @property
    def has_unresolved_directory_operation(self) -> bool:
        return self._unresolved_directory_operation is not None

    def verify_directory_operation(self) -> bool:
        """Read back an uncertain permission operation without replaying it."""
        self._assert_owner_thread()
        operation = self._unresolved_directory_operation
        if operation is None or self.directory_registry is None or self.busy:
            return False
        try:
            if operation.get("kind") == "registration":
                # Registration changes only V2 metadata; a fresh read can
                # establish whether its single row exists without replay.
                records = self.directory_registry.records()
                matches = [item for item in records if (
                    os.path.normcase(str(item["canonical_path"]))
                    == os.path.normcase(str(operation["canonical_path"]))
                    and item["identity"] == operation["identity"]
                )]
                if len(matches) != 1:
                    self._set_status("unknown", "只读核验未能唯一确认本次目录登记；仍保持阻断。")
                    return False
                self._unresolved_directory_operation = None
                if not self.refresh_directories():
                    self._unresolved_directory_operation = operation
                    self._set_status("unknown", "登记事实存在，但目录列表仍无法回读。")
                    return False
                self._set_status("completed", "只读核验确认登记目录已保存；尚未授予搜索或定位权限。")
                return True
            record = self.directory_registry.get(str(operation["directory_key"]))
            if record is None:
                raise ValueError("registered directory missing")
            path, identity = self.directory_registry.validate_path_identity(record)
            expected_identity = operation.get("identity")
            if expected_identity is not None and identity != expected_identity:
                raise ValueError("directory identity changed")
            if operation.get("kind") == "active":
                if bool(record["active"]) != bool(operation["expected"]):
                    raise ValueError("active state differs from requested state")
                self._unresolved_directory_operation = None
                if not self.refresh_directories():
                    self._unresolved_directory_operation = operation
                    self._set_status("unknown", "登记状态匹配，但目录列表回读失败。")
                    return False
                self._set_status("completed", "只读核验确认目录登记状态；没有改变权限。")
                return True
            v1_id = record.get("v1_directory_id")
            if not isinstance(v1_id, int):
                raise ValueError("V1 target binding has not been committed")
            target = self.store.get_file_directory(v1_id)
            if (target is None
                    or os.path.normcase(str(target["canonical_path"])) != os.path.normcase(str(path))
                    or self.directory_registry._identity_from_json(target["directory_identity_json"]) != identity):
                raise ValueError("V1 directory fact does not match registration")
            permission = str(operation["permission"])
            skill_id = "file.search" if permission == "filesystem.search" else "filesystem.open_directory"
            grant = self.store.file_directory_grant(v1_id, skill_id, permission)
            enabled = bool(target["enabled"] and grant and grant["enabled"])
            expected = bool(operation["expected"])
            if enabled != expected:
                self._set_status(
                    "permission_denied" if not enabled else "unknown",
                    "只读核验显示该权限未处于请求状态；未重复提交授权。"
                    if not enabled else "权限事实与请求不一致；仍保持阻断。",
                )
                if not enabled:
                    self._unresolved_directory_operation = None
                    self.refresh_directories()
                return False
            self._unresolved_directory_operation = None
            if not self.refresh_directories():
                self._unresolved_directory_operation = operation
                self._set_status("unknown", "权限事实已匹配，但目录列表回读失败；仍保持阻断。")
                return False
            matched = next((item for item in self._directories
                            if item.registry_key == operation["directory_key"]), None)
            if matched is None or matched.directory_id != v1_id:
                self._unresolved_directory_operation = operation
                self._set_status("unknown", "权限记录与登记目录无法关联；仍保持阻断。")
                return False
            self._selected_directory_index = matched.selection_index
            self._set_status("completed", "只读核验确认了既有权限事实；没有重放授权操作。")
            return True
        except Exception:
            self._set_status("unknown", "只读核验暂时无法确认权限事实；仍保持阻断。")
            return False

    def set_directory_active(self, selection_index: int, active: bool) -> bool:
        self._assert_owner_thread()
        if (self.directory_registry is None or type(active) is not bool
                or self._unresolved_directory_operation is not None):
            return False
        selected = next((item for item in self._directories if item.selection_index == selection_index), None)
        if selected is None or not selected.registry_key:
            return False
        current = self.directory_registry.get(selected.registry_key)
        if current is None:
            return False
        self._unresolved_directory_operation = {
            "kind": "active", "directory_key": selected.registry_key,
            "expected": active, "identity": current["identity"],
        }
        try:
            if not self.directory_registry.set_active(selected.registry_key, active):
                return False
            key = selected.registry_key
            self.refresh_directories()
            updated = next((item for item in self._directories if item.registry_key == key), None)
            if updated is not None:
                self._selected_directory_index = updated.selection_index
            self._unresolved_directory_operation = None
            self._set_status("idle", "目录已停用；原权限不会在重新启用时自动恢复。" if not active
                             else "目录已启用登记；已有权限仍需重新核验或明确授予。")
            return True
        except Exception:
            self._set_status("unknown", "目录状态变更无法确认；请刷新后只读核验。")
            return False

    def revoke_permission(self, permission: str) -> bool:
        self._assert_owner_thread()
        if permission not in {"filesystem.search", "filesystem.open_directory"}:
            return False
        selected = self._selected_directory()
        if (self.directory_registry is None or selected is None or not selected.registry_key
                or self._unresolved_directory_operation is not None):
            return False
        registered = self.directory_registry.get(selected.registry_key)
        if registered is None:
            return False
        self._unresolved_directory_operation = {
            "kind": "permission",
            "directory_key": selected.registry_key,
            "permission": permission,
            "expected": False,
            "identity": registered["identity"],
        }
        try:
            if not self.directory_registry.revoke(selected.registry_key, permission):
                raise ValueError("permission revocation was not applied")
            key = selected.registry_key
            if not self.refresh_directories():
                return False
            updated = next((item for item in self._directories if item.registry_key == key), None)
            if updated is not None:
                self._selected_directory_index = updated.selection_index
            self._unresolved_directory_operation = None
            self._set_status("idle", "目录权限已撤销；历史记录保留，旧搜索结果已失效。")
            return True
        except Exception:
            self._set_status("unknown", "撤销结果无法确认；请刷新并只读核验，不要重复执行。")
            return False

    def open_result_location(self, location_key: str) -> bool:
        self._assert_owner_thread()
        if (self.directory_registry is None or type(location_key) is not str
                or self._unresolved_directory_operation is not None):
            return False
        record = self._selected_files.get(location_key)
        selected = self._selected_directory()
        if (record is None or selected is None or record.generation != self._generation
                or record.directory_id != selected.directory_id
                or record.directory_key != selected.registry_key or record.directory_key is None):
            self._set_status("permission_denied", "搜索结果已失效；请重新搜索后再定位。")
            return False
        try:
            registered = self.directory_registry.get(record.directory_key)
            if registered is None:
                raise PermissionDenied("directory registration missing")
            root, root_identity = self.directory_registry.validate_record(registered)
            search_enabled, open_enabled, _ = self.directory_registry.permission_states(registered)
            if not search_enabled:
                raise PermissionDenied("search grant revoked")
            if not open_enabled:
                self._set_status("permission_denied", "打开所在文件夹需要单独授权；尚未打开任何文件夹。")
                return False
            if (root_identity != directory_identity(root)
                    or directory_identity(record.source_path.parent) != record.parent_identity
                    or file_identity(record.source_path) != record.identity):
                raise PermissionDenied("selected item identity changed")

            @contextmanager
            def open_grant_guard(expected_root: Path, candidate: Path):
                checked_root, _recursive = self.tasks.permissions.check_file_directory(
                    "filesystem.open_directory", record.directory_id, "filesystem.open_directory",
                )
                if (os.path.normcase(str(checked_root.resolve(strict=True))) != os.path.normcase(str(root))
                        or directory_identity(checked_root) != root_identity
                        or directory_identity(candidate.parent) != record.parent_identity
                        or file_identity(candidate) != record.identity):
                    raise PermissionDenied("directory or file identity changed")
                yield

            self.tasks.open_file_containing_directory(
                record.directory_id, str(record.source_path), expected_identity=record.identity,
                second_layer_guard=open_grant_guard,
            )
        except PermissionDenied:
            self._set_status("permission_denied", "V1 权限或文件身份复核拒绝定位；没有报告为已打开。")
            return False
        except (OSError, ValueError, TypeError):
            self._set_status("failed", "Windows 未能打开所在文件夹，或目标已变化；请重新搜索。")
            return False
        except Exception:
            self._set_status("unknown", "定位调用结果无法核实；未自动重试。")
            return False
        self._set_status("completed", "V1 已核验授权与文件身份，并请求 Windows 打开所在文件夹。")
        return True

    def update_keyword(self, value: str) -> None:
        self._assert_owner_thread()
        value = str(value or "")[:_MAX_KEYWORD_LENGTH]
        if value == self._keyword:
            return
        if self._plan_guard is not None and not self._plan_guard():
            self._set_status("unknown", "现有预览取消状态无法核实；搜索条件未更改。")
            return
        self._keyword = value
        self._page = 1
        self._invalidate("搜索条件已更改；旧结果已清除。点击搜索才会提交新的临时任务。", cancel_active=True)

    def update_extension_filter(self, value: str) -> None:
        self._assert_owner_thread()
        value = str(value or "")[:80]
        if value == self._extension_filter:
            return
        if self._plan_guard is not None and not self._plan_guard():
            self._set_status("unknown", "现有预览取消状态无法核实；搜索条件未更改。")
            return
        self._extension_filter = value
        self._page = 1
        self._invalidate("扩展名条件已更改；旧结果已清除。点击搜索才会提交新的临时任务。", cancel_active=True)

    def update_metadata_filters(
        self, minimum_size: str, maximum_size: str,
        modified_after: str, modified_before: str,
    ) -> None:
        """Store explicit size and timezone-aware time filters; do not search."""
        self._assert_owner_thread()
        values = tuple(str(value or "").strip()[:40] for value in (
            minimum_size, maximum_size, modified_after, modified_before,
        ))
        if values == (self._minimum_size_filter, self._maximum_size_filter,
                      self._modified_after_filter, self._modified_before_filter):
            return
        if self._plan_guard is not None and not self._plan_guard():
            self._set_status("unknown", "现有预览取消状态无法核实；搜索条件未更改。")
            return
        (self._minimum_size_filter, self._maximum_size_filter,
         self._modified_after_filter, self._modified_before_filter) = values
        self._page = 1
        self._invalidate("大小或修改时间条件已更改；旧结果已清除。点击搜索才会提交新的临时任务。", cancel_active=True)

    @staticmethod
    def _parse_optional_size(value: str) -> int | None:
        if not value:
            return None
        if not re.fullmatch(r"\d{1,18}", value):
            raise ValueError("文件大小必须是非负整数")
        return int(value)

    @staticmethod
    def _parse_optional_utc(value: str) -> datetime | None:
        if not value:
            return None
        candidate = value[:-1] + "+00:00" if value.endswith("Z") else value
        try:
            parsed = datetime.fromisoformat(candidate)
        except ValueError:
            raise ValueError("修改时间需使用 ISO 8601 日期时间") from None
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise ValueError("修改时间需显式带时区，例如 2026-11-28T09:30:00Z")
        return parsed.astimezone(timezone.utc)

    def _parse_extensions(self) -> tuple[str, ...] | None:
        raw = self._extension_filter.strip()
        if not raw:
            return ()
        values = []
        for item in raw.split(","):
            extension = item.strip().casefold()
            if not extension:
                continue
            if not extension.startswith("."):
                extension = "." + extension
            if len(extension) > _MAX_EXTENSION_LENGTH or not re.fullmatch(r"\.[a-z0-9]{1,10}", extension):
                return None
            values.append(extension)
        return tuple(dict.fromkeys(values))

    def start_search(self, page: int = 1) -> bool:
        self._assert_owner_thread()
        if self._plan_guard is not None and not self._plan_guard():
            self._set_status("unknown", "现有预览取消状态无法核实；没有开始新的搜索。")
            return False
        if not self.can_search:
            if self.busy:
                self._set_status("running", "已有一项搜索在运行；不会重复创建任务。")
            elif self._pending_task_id is not None:
                self._set_status("unknown", "上一次请求仍为排队状态；不会自动重试或重复提交。")
            else:
                self._set_status("permission_denied", "当前目录没有可核实的搜索授权；未提交任务。")
            return False
        if type(page) is not int or page < 1:
            self._set_status("permission_denied", "页码无效；未提交搜索任务。")
            return False
        extensions = self._parse_extensions()
        if extensions is None:
            self._set_status("permission_denied", "扩展名格式无效；请使用 .txt 或 .txt,.md。未提交任务。")
            return False
        try:
            minimum_size = self._parse_optional_size(self._minimum_size_filter)
            maximum_size = self._parse_optional_size(self._maximum_size_filter)
            modified_after = self._parse_optional_utc(self._modified_after_filter)
            modified_before = self._parse_optional_utc(self._modified_before_filter)
            if minimum_size is not None and maximum_size is not None and minimum_size > maximum_size:
                raise ValueError("最小文件大小不能大于最大文件大小")
            if (modified_after is not None and modified_before is not None
                    and modified_after > modified_before):
                raise ValueError("修改时间起点不能晚于终点")
        except ValueError as exc:
            self._set_status("permission_denied", f"搜索条件无效：{exc}；未提交任务。")
            return False
        if any(unicodedata.category(character) in _CONTROL for character in self._keyword):
            self._set_status("permission_denied", "关键词包含不可显示字符；未提交任务。")
            return False
        selected = self._selected_directory()
        if selected is None:
            self._set_status("permission_denied", "请先选择已登记且具有有效授权的目录。")
            return False
        try:
            checked_root, recursive = self.tasks.permissions.check_file_directory(
                "file.search", selected.directory_id, "filesystem.search",
            )
            current = self.store.get_file_directory(selected.directory_id)
            common_match = (
                current is None
                or not bool(current["enabled"])
                or os.path.normcase(str(current["canonical_path"])) != os.path.normcase(selected.canonical_path)
            )
            if self.directory_registry is not None:
                registered = self.directory_registry.get(str(selected.registry_key)) if selected.registry_key else None
                if registered is None:
                    raise PermissionDenied("登记目录不存在")
                registered_root, identity = self.directory_registry.validate_record(registered)
                search_enabled, _open_enabled, _directory_enabled = self.directory_registry.permission_states(registered)
                if (common_match or not search_enabled or identity != directory_identity(checked_root)
                        or os.path.normcase(str(registered_root)) != os.path.normcase(selected.canonical_path)
                        or os.path.normcase(str(checked_root.resolve(strict=True))) != os.path.normcase(str(registered_root))):
                    raise PermissionDenied("目录授权或身份发生变化")
            elif common_match or not self._is_within_root(checked_root.resolve(strict=True), self.isolated_root):
                raise PermissionDenied("授权目录身份已变化")
        except (PermissionDenied, OSError, ValueError, TypeError):
            self.refresh_directories()
            self._clear_results()
            self._set_status("permission_denied", "目录已停用、撤权或身份变化；V1 授权复核拒绝了新搜索。")
            return False
        options = FileSearchOptions(
            keyword=self._keyword.strip(), extensions=extensions,
            minimum_size=minimum_size, maximum_size=maximum_size,
            modified_after_utc=modified_after, modified_before_utc=modified_before,
            sort_by="name", page=page, page_size=_PAGE_SIZE,
        )
        self._generation += 1
        self._clear_results()
        try:
            request = self.tasks.prepare_file_search(selected.directory_id, options)
            if request.authorization.directory_id != selected.directory_id:
                raise PermissionDenied("V1 返回了不同的授权目录")
            cancel_event = threading.Event()
            task_id = request.authorization.task_id
            self._context = {
                "generation": self._generation,
                "directory_id": selected.directory_id,
                "selection_index": selected.selection_index,
                "task_id": task_id,
                "request": request,
                "options": options,
                "cancel_event": cancel_event,
            }
            try:
                future = self._executor.submit(
                    self._worker_fn, self.database_path, self.tasks.sample_interval_seconds,
                    request, cancel_event,
                )
            except Exception:
                self.tasks.fail_file_search(task_id, "isolated_worker_unavailable")
                self._context = None
                self._set_status("failed", "临时搜索工作线程不可用；V1 任务已标记未完成。")
                return False
            self._future = future
            self._cancel_event = cancel_event
            self._page = page
            self._set_status("pending", "搜索请求已写入临时任务与权限审计；正在由 V1 复核并扫描合成目录元数据。")
            return True
        except PermissionDenied:
            self._context = None
            self._set_status("permission_denied", "V1 拒绝了搜索授权；未显示文件结果。")
            return False
        except Exception:
            self._context = None
            self._set_status("unknown", "搜索请求准备状态无法确认；请核对临时任务记录。")
            return False

    def next_page(self) -> bool:
        self._assert_owner_thread()
        if not self.can_next_page:
            return False
        return self.start_search(self._page + 1)

    def previous_page(self) -> bool:
        self._assert_owner_thread()
        if not self.can_previous_page:
            return False
        return self.start_search(self._page - 1)

    def cancel(self) -> bool:
        self._assert_owner_thread()
        if not self.can_cancel:
            return False
        self._cancel_event.set()
        self._set_status("cancelling", "已请求停止；正在等待 V1 搜索返回并核验任务终态。")
        return True

    def leave_page(self) -> None:
        self._assert_owner_thread()
        if self._plan_guard is not None and not self._plan_guard():
            self._set_status("unknown", "现有预览取消状态无法核实；文件搜索状态保持锁定。")
            return
        self._invalidate("已离开文件搜索页；上一代结果已清除。", cancel_active=True)

    def _task_facts(self, task_id: str) -> dict[str, Any] | None:
        before = int(self.store.connection.total_changes)
        task = self.store.get_task(task_id)
        if task is None:
            return None
        events = self.store.task_events(task_id)
        audits = self.store.connection.execute(_AUDIT_SQL, (task_id,)).fetchall()
        after = int(self.store.connection.total_changes)
        if before != after or len(audits) > 20:
            return None
        return {
            "task": task,
            "events": tuple(str(row["event_name"]) for row in events),
            "audits": tuple((str(row["skill_id"]), str(row["permission"]), str(row["action"]), str(row["decision"])) for row in audits),
        }

    def _directory_still_matches(self, context: dict[str, Any]) -> bool:
        selected = self._selected_directory()
        if (
            selected is None
            or selected.selection_index != context["selection_index"]
            or selected.directory_id != context["directory_id"]
            or selected.selection_index != self._selected_directory_index
        ):
            return False
        try:
            if selected.registry_key is not None and self.directory_registry is not None:
                registered = self.directory_registry.get(selected.registry_key)
                if registered is None:
                    return False
                registered_root, _identity = self.directory_registry.validate_record(registered)
                search_enabled, _open_enabled, _directory_enabled = self.directory_registry.permission_states(registered)
                if (not search_enabled or selected.directory_id <= 0
                        or os.path.normcase(str(registered_root)) != os.path.normcase(selected.canonical_path)):
                    return False
                root, _ = self.tasks.permissions.check_file_directory(
                    "file.search", selected.directory_id, "filesystem.search",
                )
                return os.path.normcase(str(root.resolve(strict=True))) == os.path.normcase(str(registered_root))
            current = self.store.get_file_directory(selected.directory_id)
            if (
                current is None
                or not bool(current["enabled"])
                or os.path.normcase(str(current["canonical_path"])) != os.path.normcase(selected.canonical_path)
            ):
                return False
            root, _ = self.tasks.permissions.check_file_directory(
                "file.search", selected.directory_id, "filesystem.search",
            )
            if self.directory_registry is not None:
                registered = self.directory_registry.get(str(selected.registry_key)) if selected.registry_key else None
                if registered is None:
                    return False
                registered_root, identity = self.directory_registry.validate_record(registered)
                search_enabled, _open_enabled, _directory_enabled = self.directory_registry.permission_states(registered)
                return bool(
                    search_enabled
                    and identity == directory_identity(root)
                    and os.path.normcase(str(root.resolve(strict=True))) == os.path.normcase(str(registered_root))
                    and os.path.normcase(str(registered_root)) == os.path.normcase(selected.canonical_path)
                )
            return self._is_within_root(root.resolve(strict=True), self.isolated_root)
        except (PermissionDenied, OSError, ValueError, TypeError):
            return False

    @staticmethod
    def _recorded_result_matches(task: Any, report: Any) -> bool:
        try:
            result = json.loads(str(task["result_json"]))
        except (KeyError, TypeError, ValueError, json.JSONDecodeError):
            return False
        if not isinstance(result, dict):
            return False
        expected = {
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
        return all(result.get(key) == value for key, value in expected.items())

    def poll(self) -> bool:
        """Read task state and collect a completed worker on the owner thread."""
        self._assert_owner_thread()
        organization_changed = False
        if self._organization_plan_future is not None:
            if self._organization_plan_future.done():
                organization_changed = self._finish_organization_plan()
            else:
                return False
        if self._organization_plan_items:
            organization_changed = self.poll_organization_plan_authorization() or organization_changed
        future, context = self._future, self._context
        if future is None or context is None:
            return organization_changed
        previous = (self._lifecycle, self._status, self._results)
        facts = self._task_facts(context["task_id"])
        if not future.done():
            if facts is None:
                self._set_status("unknown", "搜索任务状态暂时无法读取；不会伪造结果或终态。")
            elif facts["task"]["status"] == "running":
                self._set_status("running", "V1 已领取本次请求；正在扫描选定合成目录的文件名与元数据。")
            elif facts["task"]["status"] == "pending":
                self._set_status("pending", "请求仍在本地队列；尚未确认开始扫描。")
            return previous != (self._lifecycle, self._status, self._results)

        self._future = None
        self._cancel_event = None
        # Keep authorization failures distinct from stale UI generations. The
        # worker's V1 claim is authoritative for revoke-between-prepare-and-run.
        stale = (
            context["generation"] != self._generation
            or self._selected_directory_index != context["selection_index"]
            or self._selected_directory() is None
            or self._selected_directory().directory_id != context["directory_id"]
        )
        try:
            report = future.result()
            worker_error = None
        except SchedulingWait:
            report = None
            worker_error = "scheduling_wait"
        except Exception:
            report = None
            worker_error = "worker_error"
        facts = self._task_facts(context["task_id"])
        if facts is None:
            self._clear_results()
            self._context = None
            self._pending_task_id = None
            self._set_status("unknown", "worker 已结束，但临时任务记录或审计无法核实；没有显示结果。")
            return True
        task = facts["task"]
        task_state = str(task["status"])
        request_audits = tuple(audit for audit in facts["audits"] if audit[2] == "user_search_request")
        execution_gates = tuple(audit for audit in facts["audits"] if audit[2] == "execution_gate")
        request_audit_ok = request_audits == (
            ("file.search", "filesystem.search", "user_search_request", "approved"),
        )
        execution_approved = execution_gates == (
            ("file.search", "filesystem.search", "execution_gate", "approved"),
        )
        self._context = None
        if stale:
            self._clear_results()
            self._pending_task_id = context["task_id"] if task_state == "pending" else None
            if task_state == "pending":
                self._set_status(
                    "pending",
                    "目录、条件或页面已变化；上一代结果已丢弃，但任务仍在队列中且没有安全取消接口。",
                )
            elif task_state in {"completed", "cancelled", "failed"}:
                self._set_status(
                    task_state,
                    "目录、条件或页面已变化；上一代结果已丢弃。任务终态已从临时记录读取。",
                )
            else:
                self._set_status(
                    "unknown",
                    "目录、条件或页面已变化；上一代结果已丢弃，但 worker 返回时任务状态未到终态。",
                )
            return True
        if worker_error == "scheduling_wait":
            self._clear_results()
            if task_state == "pending" and task["execution_attempted_at_utc"] is None and request_audit_ok:
                self._pending_task_id = context["task_id"]
                self._set_status(
                    "pending",
                    "排队等待：任务仍为 pending，尚未开始扫描；V1 没有安全的文件搜索排队取消接口。"
                    "不会自动重试或重复使用此授权，请先核对本地任务状态。",
                )
            else:
                self._pending_task_id = None
                self._set_status("unknown", "调度等待返回，但任务记录不一致；状态需核查。")
            return True
        if worker_error is not None:
            self._clear_results()
            self._pending_task_id = None
            if task_state == "failed" and "file_execution_gate_rejected" in facts["events"]:
                self._set_status(
                    "failed",
                    "V1 执行前二次授权或目录身份复核拒绝了搜索；未显示旧结果。",
                )
            elif task_state == "failed" and "file_search_failed" in facts["events"]:
                self._set_status("failed", "搜索未完成；V1 已记录失败状态，原始错误内容未显示。")
            else:
                self._set_status("unknown", "worker 异常后任务终态无法确认；没有显示搜索结果。")
            return True
        if (
            report is None
            or not request_audit_ok
            or not execution_approved
            or report.directory_id != context["directory_id"]
            or report.page != context["options"].page
            or report.page_size != context["options"].page_size
            or report.total_matches < len(report.hits)
            or not self._recorded_result_matches(task, report)
        ):
            self._clear_results()
            self._pending_task_id = None
            self._set_status("unknown", "搜索结果、授权审计或请求范围不一致；没有显示文件项。")
            return True
        if report.cancelled:
            if task_state == "cancelled" and "file_search_cancelled" in facts["events"]:
                self._clear_results()
                self._pending_task_id = None
                self._set_status("cancelled", "搜索已取消并由 V1 任务记录核验；目标文件未被修改。")
            else:
                self._clear_results()
                self._set_status("unknown", "worker 报告取消，但任务终态不匹配；需核查。")
            return True
        if task_state != "completed" or "file_search_completed" not in facts["events"]:
            self._clear_results()
            self._set_status("unknown", "worker 返回结果，但 V1 未记录匹配的完成终态；没有显示结果。")
            return True
        if not self._directory_still_matches(context):
            self._clear_results()
            self._set_status("permission_denied", "结果显示前目录授权或身份已变化；结果已丢弃。")
            return True
        try:
            self._results = tuple(
                self._result_dto(hit, context["directory_id"], context["generation"])
                for hit in report.hits
            )
        except (OSError, ValueError, RuntimeError):
            self._clear_results()
            self._set_status("unknown", "结果路径无法限制在本次合成目录内；没有显示文件项。")
            return True
        self._page = int(report.page)
        self._total_matches = int(report.total_matches)
        self._scanned_entries = int(report.scanned_entries)
        self._skipped_links = int(report.skipped_links)
        self._error_count = len(report.errors)
        self._truncated = bool(report.truncated)
        self._pending_task_id = None
        if self._total_matches == 0:
            if self._error_count or self._truncated:
                text = "扫描受限；目前没有显示匹配项，不能确认未检查范围的结果。"
            else:
                text = "此授权目录范围内没有匹配项；这不表示其它目录没有匹配。"
        else:
            text = (
                f"此授权目录范围内匹配 {self._total_matches} 项；本页 {len(self._results)} 项，"
                f"扫描 {self._scanned_entries} 项。"
            )
        if self._error_count:
            text += f"有 {self._error_count} 项读取受限；原始错误路径未显示。"
        if self._skipped_links:
            text += f"跳过链接或重解析点 {self._skipped_links} 项。"
        if self._truncated:
            text += "已达到单次安全扫描上限；当前计数不是整个目录的精确总数。"
        if context["cancel_event"].is_set():
            text += "取消请求到达时，V1 已先记录搜索完成。"
        self._set_status("completed", text + "目标文件未被修改；任务与审计写入临时数据库。")
        return True

    def _result_dto(self, hit: Any, directory_id: int, generation: int) -> dict[str, object]:
        selected = next((item for item in self._directories if item.directory_id == directory_id), None)
        if selected is None:
            raise ValueError("selected directory no longer exists")
        root = Path(selected.canonical_path).resolve(strict=True)
        candidate = Path(str(hit.path)).resolve(strict=True)
        if not self._is_within_root(candidate, root):
            raise ValueError("search hit escaped its authorized root")
        relative = candidate.relative_to(root)
        if any(part in {".", ".."} for part in relative.parts):
            raise ValueError("unsafe relative path")
        relative_name = "/".join(self._safe_text(part, 100) for part in relative.parts)
        selection_enabled = bool(
            selected.to_dict()["rename_preview_enabled"]
            or (self.read_only_rename_preview and selected.registered
                and selected.to_dict()["search_enabled"])
        )
        result = {
            "name": self._safe_text(hit.name, 120),
            "relative_path": relative_name,
            "extension": self._safe_text(hit.extension or "（无扩展名）", 16),
            "organization_suggestion": self._organization_category(hit.extension),
            "organization_adopted": False,
            "size_bytes": max(0, int(hit.size)),
            "modified_at": hit.modified_at_utc.isoformat(timespec="seconds"),
            "selectable": selection_enabled,
            "selected": False,
        }
        if selected.to_dict()["rename_preview_enabled"] or selected.registered:
            safe_source = validate_file_in_directory(root, candidate)
            key = secrets.token_urlsafe(18)
            authorization_marker = (
                self._search_authorization_marker(directory_id)
                if self.read_only_rename_preview and selected.registered else None
            )
            self._selected_files[key] = _SelectedFile(
                key, generation, directory_id, safe_source,
                file_identity(safe_source), directory_identity(safe_source.parent),
                selected.registry_key, authorization_marker,
            )
            if selection_enabled:
                result["selection_key"] = key
            if selected.registered:
                result["location_key"] = key
                result["organization_key"] = key
            elif selected.to_dict()["rename_preview_enabled"]:
                result["organization_key"] = key
        return result

    def _search_authorization_marker(
        self, directory_id: int,
        *, fresh: bool = False,
    ) -> tuple[int, str, int, str, int, int] | None:
        """Snapshot the exact search grant and its latest authorization audit identity."""
        if not self.read_only_rename_preview:
            return None
        cache = self._search_authorization_marker_cache
        generation = self._generation
        if (not fresh and cache is not None
                and cache[0] == generation and cache[1] == directory_id):
            return cache[2]
        marker = None
        try:
            directory = self.store.get_file_directory(directory_id)
            grant = self.store.file_directory_grant(
                directory_id, "file.search", "filesystem.search",
            )
            if directory is None or grant is None or not bool(directory["enabled"]) or not bool(grant["enabled"]):
                marker = None
            else:
                audit = self.store.connection.execute(
                    """SELECT COALESCE(MAX(id), 0) AS watermark FROM permission_audit
                       WHERE (
                           (skill_id = 'file.search' AND permission = 'filesystem.search'
                            AND action IN ('file_directory_authorization', 'file_directory_grant_changed'))
                           OR (skill_id = 'file.rename' AND permission = 'filesystem.directory'
                               AND action = 'file_directory_state_changed')
                       )
                       AND json_valid(details_json) = 1
                       AND CAST(json_extract(details_json, '$.directory_id') AS INTEGER) = ?""",
                    (directory_id,),
                ).fetchone()
                marker = (
                    int(grant["id"]), str(grant["updated_at_utc"]), int(audit["watermark"]),
                    str(directory["updated_at_utc"]), int(directory["enabled"]),
                    int(grant["recursive"]),
                )
        except Exception:
            # If the authorization history cannot be read, a later preview must fail closed.
            marker = None
        self._search_authorization_marker_cache = (generation, directory_id, marker)
        return marker

    @staticmethod
    def _organization_category(extension: object) -> str:
        value = str(extension or "").casefold().lstrip(".")
        categories = {
            "图片": {"png", "jpg", "jpeg", "gif", "bmp", "webp", "svg"},
            "视频": {"mp4", "mkv", "mov", "avi", "webm"},
            "音频": {"mp3", "wav", "flac", "m4a", "ogg"},
            "文档": {"pdf", "doc", "docx", "odt", "rtf"},
            "表格": {"csv", "xls", "xlsx", "ods"},
            "文本": {"txt", "md", "json", "xml", "yaml", "yml"},
            "压缩包": {"zip", "7z", "rar", "tar", "gz"},
        }
        return next((label for label, extensions in categories.items() if value in extensions),
                    "无扩展名" if not value else f".{value}")

    def accept_organization_suggestion(self, location_key: str, accepted: bool) -> bool:
        """Record a session-only choice; it never creates a directory or moves a file."""
        self._assert_owner_thread()
        if type(location_key) is not str or type(accepted) is not bool:
            return False
        record = self._selected_files.get(location_key)
        selected = self._selected_directory()
        if (record is None or selected is None or record.generation != self._generation
                or record.directory_id != selected.directory_id
                or record.directory_key != selected.registry_key):
            self._set_status("permission_denied", "当前搜索结果已失效；没有采纳整理建议。")
            return False
        context = {"selection_index": selected.selection_index,
                   "directory_id": record.directory_id}
        try:
            valid = (self._directory_still_matches(context)
                     and file_identity(record.source_path) == record.identity
                     and directory_identity(record.source_path.parent) == record.parent_identity)
        except (OSError, ValueError, TypeError, PermissionDenied):
            valid = False
        if not valid:
            self._set_status("permission_denied", "目录授权或文件身份变化；整理建议未采纳。")
            return False
        self._invalidate_organization_plan("搜索结果中的整理建议已变化；旧规划已清除。")
        if accepted:
            self._accepted_organization_suggestions.add(location_key)
            self._set_status("completed", "已采纳为本次会话整理建议草稿；没有移动、重命名或修改文件。")
        else:
            self._accepted_organization_suggestions.discard(location_key)
            self._set_status("idle", "已从本次会话整理建议草稿移除；没有修改文件。")
        self._results = tuple({
            **row,
            "organization_adopted": str(row.get("organization_key", ""))
            in self._accepted_organization_suggestions,
        } for row in self._results)
        return True

    def prepare_organization_plan(self) -> bool:
        """Build a session-only plan from currently accepted, authorized search results."""
        self._assert_owner_thread()
        if self._organization_plan_future is not None:
            self._organization_plan_status = "正在核对当前整理规划；不会重复启动检查。"
            return False
        if self.busy or self._pending_task_id is not None:
            self._organization_plan_status = "搜索仍在处理或结果状态未确认；暂不能生成整理规划。"
            return False
        if self._plan_guard is not None and not self._plan_guard():
            self._organization_plan_state = "unknown"
            self._organization_plan_status = "现有操作状态无法核实；没有生成整理规划。"
            return False

        selected = self._selected_directory()
        if (not self.persistent_mode or selected is None or not selected.registered
                or selected.directory_id <= 0 or not selected.to_dict()["search_enabled"]
                or self.directory_registry is None):
            self._organization_plan_state = "permission_denied"
            self._organization_plan_status = "需要当前已登记且有效的文件搜索授权；没有生成整理规划。"
            return False

        prior_inclusion = {str(item.get("item_id", "")): bool(item.get("included"))
                           for item in self._organization_plan_items}
        self._invalidate_organization_plan("正在重新核对整理规划。")
        accepted_rows = [
            row for row in self._results
            if str(row.get("organization_key", "")) in self._accepted_organization_suggestions
        ]
        if not accepted_rows:
            self._organization_plan_state = "idle"
            self._organization_plan_status = "请先在当前搜索结果中采纳至少一项整理建议。"
            return False
        if len(accepted_rows) > 100:
            self._organization_plan_state = "blocked"
            self._organization_plan_status = "当前规划项目过多；请缩小搜索结果后再核对。"
            return False

        try:
            registered = self.directory_registry.get(str(selected.registry_key or ""))
            if registered is None:
                raise ValueError("registration unavailable")
            root, root_identity = self.directory_registry.validate_record(registered)
            search_enabled, _open_enabled, directory_enabled = self.directory_registry.permission_states(registered)
            checked_root, recursive = self.tasks.permissions.check_file_directory(
                "file.search", selected.directory_id, "filesystem.search",
            )
            context_for_auth = {
                "selection_index": selected.selection_index,
                "directory_id": selected.directory_id,
            }
            marker = self._organization_search_authorization_marker(selected.directory_id)
            if (not search_enabled or not directory_enabled or not marker
                    or bool(registered.get("recursive")) != bool(recursive)
                    or bool(marker[-1]) != bool(recursive)
                    or not self._directory_still_matches(context_for_auth)
                    or os.path.normcase(str(root)) != os.path.normcase(selected.canonical_path)
                    or os.path.normcase(str(checked_root)) != os.path.normcase(selected.canonical_path)):
                raise ValueError("search authorization is not current")

            source_items: list[dict[str, object]] = []
            for row in accepted_rows:
                key = str(row.get("organization_key", ""))
                record = self._selected_files.get(key)
                if (not key or record is None or record.generation != self._generation
                        or record.directory_id != selected.directory_id
                        or record.directory_key != selected.registry_key):
                    raise ValueError("search result identity is stale")
                if (record.search_authorization_marker is None
                        or bool(record.search_authorization_marker[-1]) != bool(recursive)):
                    raise ValueError("search result was captured under a different directory scope")
                source_path = record.source_path
                if not self._is_within_root(source_path, root):
                    raise ValueError("source outside selected root")
                relative = Path(os.path.relpath(str(source_path), str(root)))
                parts = tuple(str(part) for part in relative.parts)
                if (relative.is_absolute() or not parts
                        or any(part in {"", ".", ".."} for part in parts)):
                    raise ValueError("source relative path is not safe")
                extension = source_path.suffix.casefold().lstrip(".")
                # Match the existing V1 suggestion's deterministic folder-name
                # contract without calling its path-based conflict probe. The
                # target conflict check below uses the DEF-08 handle snapshot.
                category = re.sub(r"[^a-z0-9_-]", "_", extension)[:40] or "other"
                source_items.append({
                    "item_id": key,
                    "source_parts": parts,
                    "source": self._safe_text("/".join(parts), 240),
                    "name": source_path.name,
                    "category": category,
                    "basis": (
                        f"扩展名 .{self._safe_text(extension, 40)}，建议放入 {category}/ 子目录"
                        if extension else "文件没有扩展名，建议放入 other/ 子目录"
                    ),
                    "expected_file": record.identity,
                    "expected_parent": record.parent_identity,
                    "included_before": prior_inclusion.get(key, True),
                })

            cancel_event = threading.Event()
            worker = self._executor.submit(
                secure_directory_snapshot,
                root,
                root_identity,
                max_depth=_ORGANIZATION_SCAN_MAX_DEPTH if recursive else 0,
                max_entries=_ORGANIZATION_SCAN_MAX_ENTRIES,
                cancel_event=cancel_event,
            )
        except (OSError, ValueError, TypeError, RuntimeError, PermissionDenied, FileSafetyError):
            self._organization_plan_state = "permission_denied"
            self._organization_plan_status = "授权、目录身份或搜索结果无法核验；没有生成整理规划。"
            return False

        self._organization_plan_invalidated = threading.Event()
        self._organization_plan_context = {
            "generation": self._generation,
            "selection_index": selected.selection_index,
            "directory_id": selected.directory_id,
            "registry_key": selected.registry_key,
            "root": str(root),
            "root_identity": root_identity,
            "recursive": bool(recursive),
            "authorization_marker": marker,
            "auth_context": context_for_auth,
            "items": tuple(source_items),
        }
        self._organization_plan_future = worker
        self._organization_plan_cancel_event = cancel_event
        self._organization_plan_state = "checking"
        self._organization_plan_status = "正在通过授权目录句柄核对文件身份与目标冲突；不会读取正文或修改文件。"
        self._organization_plan_expires_at = 0.0
        self._organization_plan_last_auth_check = time.monotonic()
        return True

    def cancel_organization_plan(self) -> bool:
        self._assert_owner_thread()
        if self._organization_plan_future is not None:
            self._organization_plan_invalidated.set()
            if self._organization_plan_cancel_event is not None:
                self._organization_plan_cancel_event.set()
            self._organization_plan_state = "cancelling"
            self._organization_plan_status = "已请求停止目录核对；结果未确认前不会显示规划。"
            return True
        if self._organization_plan_items:
            self._organization_plan_invalidated.set()
            self._organization_plan_items = ()
            self._organization_plan_context = None
            self._organization_plan_expires_at = 0.0
            self._organization_plan_state = "cancelled"
            self._organization_plan_status = "本次会话整理规划已取消；文件未改变。"
            return True
        return False

    def toggle_organization_plan_item(self, item_id: str, included: bool) -> bool:
        self._assert_owner_thread()
        self._expire_organization_plan()
        if type(item_id) is not str or type(included) is not bool or self.busy:
            return False
        context = self._organization_plan_context
        if not context or not self._organization_plan_items:
            return False
        if not self._organization_plan_authorization_is_current(context):
            self._invalidate_organization_plan("目录授权或身份已变化；旧规划已清除，请重新搜索。")
            return False
        changed = False
        updated = []
        for item in self._organization_plan_items:
            row = dict(item)
            if row.get("item_id") == item_id:
                if not row.get("editable"):
                    return False
                row["included"] = included
                changed = True
            updated.append(row)
        if not changed:
            return False
        self._organization_plan_items = tuple(updated)
        self._organization_plan_status = "规划仅在本次会话中保留；已更新纳入范围，尚未进行任何文件操作。"
        return True

    def organization_execution_guard(self, context: dict[str, Any]):
        """Bind a worker-readable proof on the owner thread, without transferring LocalStore."""
        self._assert_owner_thread()
        if (context is not self._organization_plan_context or self._organization_plan_state != "ready"
                or self.directory_registry is None
                or not self._organization_plan_authorization_is_current(context)):
            raise ValueError("搜索会话或授权已变化；请重新规划。")
        from .organization_search_guard import OrganizationSearchGuard
        return OrganizationSearchGuard(
            self.directory_registry.database_path, str(context["registry_key"]),
            int(context["directory_id"]), str(context["root"]), context["root_identity"],
            bool(context["recursive"]), tuple(context["authorization_marker"]),
            self._organization_plan_invalidated, self._organization_plan_expires_at,
        )

    def _organization_plan_authorization_is_current(self, context: dict[str, Any]) -> bool:
        self._assert_owner_thread()
        selected = self._selected_directory()
        if (selected is None or context.get("generation") != self._generation
                or context.get("selection_index") != selected.selection_index
                or context.get("directory_id") != selected.directory_id
                or context.get("registry_key") != selected.registry_key
                or self.directory_registry is None):
            return False
        try:
            registered = self.directory_registry.get(str(selected.registry_key or ""))
            if registered is None:
                return False
            root, identity = self.directory_registry.validate_record(registered)
            search_enabled, _open_enabled, directory_enabled = self.directory_registry.permission_states(registered)
            marker = self._organization_search_authorization_marker(selected.directory_id)
            return bool(
                search_enabled and directory_enabled and marker
                and bool(registered.get("recursive")) == bool(context.get("recursive"))
                and bool(marker[-1]) == bool(context.get("recursive"))
                and marker == context.get("authorization_marker")
                and identity == context.get("root_identity")
                and os.path.normcase(str(root)) == os.path.normcase(selected.canonical_path)
                and self._directory_still_matches(context["auth_context"])
            )
        except (OSError, ValueError, TypeError, RuntimeError, PermissionDenied):
            return False

    def _finish_organization_plan(self) -> bool:
        future = self._organization_plan_future
        if future is None or not future.done():
            return False
        context = self._organization_plan_context
        self._organization_plan_future = None
        self._organization_plan_cancel_event = None
        if context is None:
            return True
        try:
            snapshot = future.result()
        except Exception:
            self._organization_plan_items = ()
            self._organization_plan_context = None
            self._organization_plan_state = "unknown"
            self._organization_plan_status = "目录句柄核对失败；不能确认整理规划安全。"
            return True
        if snapshot.cancelled:
            self._organization_plan_items = ()
            self._organization_plan_context = None
            self._organization_plan_state = "cancelled"
            self._organization_plan_status = "目录核对已取消；没有生成整理规划。"
            return True
        if snapshot.truncated or snapshot.errors:
            self._organization_plan_items = ()
            self._organization_plan_context = None
            self._organization_plan_state = "unknown"
            self._organization_plan_status = "目录核对未完整完成；不能确认目标冲突或文件身份，未生成部分规划。"
            return True
        if (not bool(context.get("recursive"))
                and any(len(entry.relative_parts) > 1 for entry in snapshot.entries)):
            self._organization_plan_items = ()
            self._organization_plan_context = None
            self._organization_plan_state = "unknown"
            self._organization_plan_status = "核对结果超出当前目录授权范围；没有显示整理规划。"
            return True
        if not self._organization_plan_authorization_is_current(context):
            self._organization_plan_items = ()
            self._organization_plan_context = None
            self._organization_plan_state = "stale"
            self._organization_plan_status = "目录授权或身份在核对期间发生变化；规划已拒绝。"
            return True

        try:
            self._organization_plan_items = tuple(
                self._classify_organization_items(context["items"], snapshot.entries,
                                                  context["root_identity"],
                                                  recursive=bool(context["recursive"]))
            )
        except Exception:
            self._organization_plan_items = ()
            self._organization_plan_context = None
            self._organization_plan_state = "unknown"
            self._organization_plan_status = "规划内容无法完整核对；没有显示部分结果。"
            return True
        self._organization_plan_state = "ready"
        self._organization_plan_expires_at = time.monotonic() + _ORGANIZATION_PLAN_TTL_SECONDS
        self._organization_plan_last_auth_check = time.monotonic()
        ready_count = sum(1 for item in self._organization_plan_items if item.get("state") == "ready")
        conflict_count = sum(1 for item in self._organization_plan_items
                             if item.get("state") in {"conflict", "invalid"})
        unknown_count = sum(1 for item in self._organization_plan_items if item.get("state") == "unknown")
        already_count = sum(1 for item in self._organization_plan_items if item.get("state") == "already")
        included_count = sum(1 for item in self._organization_plan_items if item.get("included"))
        self._organization_plan_status = (
            f"只读规划已核对：{len(self._organization_plan_items)} 项，"
            f"{ready_count} 项可纳入，{included_count} 项当前纳入，"
            f"{conflict_count} 项冲突或名称无效，{unknown_count} 项无法核实，"
            f"{already_count} 项已在建议位置。"
            "规划只在本次会话保留，不会移动、复制、创建、删除或修改文件。"
        )
        return True

    @staticmethod
    def _classify_organization_items(
        source_items: tuple[dict[str, object], ...],
        entries: tuple[Any, ...],
        root_identity: DirectoryIdentity,
        *,
        recursive: bool,
    ) -> list[dict[str, object]]:
        by_path: dict[tuple[str, ...], list[Any]] = {}
        for entry in entries:
            key = tuple(part.casefold() for part in entry.relative_parts)
            by_path.setdefault(key, []).append(entry)
        prior_targets: dict[tuple[str, ...], int] = {}
        validated: list[dict[str, object]] = []
        for source in source_items:
            category = str(source["category"])
            name = str(source["name"])
            target_parts = (category, name)
            target_key = tuple(part.casefold() for part in target_parts)
            prior_targets[target_key] = prior_targets.get(target_key, 0) + 1
            validated.append({**source, "target_parts": target_parts, "target_key": target_key})

        result: list[dict[str, object]] = []
        root_entries = {key[0]: rows for key, rows in by_path.items() if len(key) == 1}
        for source in validated:
            item_id = str(source["item_id"])
            source_parts = tuple(str(part) for part in source["source_parts"])
            source_key = tuple(part.casefold() for part in source_parts)
            target_parts = tuple(str(part) for part in source["target_parts"])
            target_key = tuple(str(part) for part in source["target_key"])
            target_text = FileSearchAdapter._safe_text("/".join(target_parts), 240)
            try:
                validate_windows_component(target_parts[0])
                validate_windows_component(target_parts[1])
                invalid_target_name = False
            except (FileSafetyError, UnicodeError):
                invalid_target_name = True
            source_entries = by_path.get(source_key, [])
            state, message = "ready", "按文件扩展名归类建议；目前只作规划，不执行整理。"
            editable = True
            included = bool(source.get("included_before", True))
            if len(source_entries) != 1:
                state, message, editable, included = "unknown", "来源文件身份无法唯一核对；请重新搜索。", False, False
            else:
                entry = source_entries[0]
                identity = source.get("expected_file")
                parent = source.get("expected_parent")
                same_file = (
                    not entry.is_directory and not entry.is_reparse_point
                    and isinstance(identity, FileIdentity)
                    and entry.identity.device == identity.device
                    and entry.identity.inode == identity.inode
                    and int(entry.size) == identity.size
                    and int(entry.modified_ns) == identity.modified_ns
                    and bool(entry.parent_identity_chain)
                    and entry.parent_identity_chain[0] == root_identity
                    and entry.parent_identity_chain[-1] == parent
                )
                if not same_file:
                    state, message, editable, included = "unknown", "来源文件或所在目录身份已变化；请重新搜索。", False, False
                elif invalid_target_name:
                    state, message, editable, included = "invalid", "原文件名称不能作为 Windows 目标名称；此项不能纳入规划。", False, False
                elif len(target_parts) == len(source_parts) and target_key == source_key:
                    state, message, editable, included = "already", "文件已在建议位置；不会重复纳入。", False, False
                elif prior_targets[target_key] > 1:
                    state, message, editable, included = "conflict", "本次规划中有多个文件对应同一目标名称。", False, False
                else:
                    category_rows = root_entries.get(target_key[0], [])
                    if len(category_rows) > 1:
                        state, message, editable, included = "unknown", "目标目录名称存在大小写冲突；不能确认目标。", False, False
                    elif category_rows and category_rows[0].is_reparse_point:
                        state, message, editable, included = "unknown", "目标目录是重解析点；不能安全核对。", False, False
                    elif category_rows and not category_rows[0].is_directory:
                        state, message, editable, included = "conflict", "目标目录名称已被文件占用。", False, False
                    elif category_rows and not recursive:
                        state, message, editable, included = (
                            "unknown",
                            "当前目录未授予对子目录访问权限；无法安全核对目标子目录中的冲突。",
                            False,
                            False,
                        )
                    else:
                        target_rows = by_path.get(target_key, [])
                        if target_rows:
                            target_identity = target_rows[0].identity
                            source_identity = entry.identity
                            if (len(target_rows) == 1
                                    and target_identity == source_identity
                                    and target_rows[0].size == entry.size
                                    and target_rows[0].modified_ns == entry.modified_ns):
                                state, message, editable, included = "already", "建议位置已指向同一文件；不会重复纳入。", False, False
                            else:
                                state, message, editable, included = "conflict", "目标位置已有同名文件或大小写冲突项。", False, False
            result.append({
                "item_id": item_id,
                "source": source["source"],
                "target": target_text,
                "basis": source["basis"],
                "state": state,
                "state_label": {
                    "ready": "可纳入规划", "conflict": "目标冲突", "invalid": "名称无效",
                    "unknown": "无法核实", "already": "已在建议位置",
                }[state],
                "message": message,
                "editable": editable,
                "included": included,
            })
        return result

    def poll_organization_plan_authorization(self) -> bool:
        """Invalidate a visible in-memory plan promptly after revocation or expiry."""
        self._assert_owner_thread()
        before = (self._organization_plan_state, self._organization_plan_status,
                  self._organization_plan_items)
        self._expire_organization_plan()
        if (self._organization_plan_items and self._organization_plan_context
                and time.monotonic() - self._organization_plan_last_auth_check >= 1.0):
            self._organization_plan_last_auth_check = time.monotonic()
            if not self._organization_plan_authorization_is_current(self._organization_plan_context):
                self._invalidate_organization_plan("目录授权或身份已变化；旧整理规划已清除。")
        return before != (self._organization_plan_state, self._organization_plan_status,
                          self._organization_plan_items)

    def toggle_result_selection(self, selection_key: str, selected: bool) -> bool:
        self._assert_owner_thread()
        if type(selection_key) is not str or type(selected) is not bool:
            return False
        record = self._selected_files.get(selection_key)
        if record is None or record.generation != self._generation:
            self._set_status("permission_denied", "搜索结果已更新；请从当前结果重新选择文件。")
            return False
        if self._plan_guard is not None and not self._plan_guard():
            self._set_status("unknown", "现有预览取消状态无法核实；选择未更改。")
            return False
        if selected and selection_key not in self._selected_keys and len(self._selected_keys) >= 20:
            self._set_status("permission_denied", "单次最多选择 20 个当前搜索结果。")
            return False
        if selected:
            self._selected_keys.add(selection_key)
        else:
            self._selected_keys.discard(selection_key)
        self._results = tuple(
            {**row, "selected": str(row.get("selection_key", "")) in self._selected_keys}
            for row in self._results
        )
        return True

    def close(self) -> None:
        """Stop and join the worker before its owner removes the SQLite/temp root."""
        if self._closed:
            return
        self._closed = True
        self._organization_plan_invalidated.set()
        self._generation += 1
        if self._cancel_event is not None:
            self._cancel_event.set()
        if self._organization_plan_cancel_event is not None:
            self._organization_plan_cancel_event.set()
        self._executor.shutdown(wait=True, cancel_futures=False)
        self._future = None
        self._cancel_event = None
        self._context = None
        self._organization_plan_future = None
        self._organization_plan_cancel_event = None
        self._organization_plan_context = None
        self._organization_plan_items = ()
        self._organization_plan_expires_at = 0.0
