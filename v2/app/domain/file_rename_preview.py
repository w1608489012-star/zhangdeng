"""Narrow V2 bridge to V1's temporary-file rename preview and cancellation APIs."""

from __future__ import annotations

from dataclasses import dataclass
import json
import os
import threading
import tempfile
import unicodedata
from pathlib import Path
from typing import Any

from super_brain.file_operations import (
    FileSafetyError, RenameRule, directory_identity, file_identity,
    validate_file_in_directory,
)
from super_brain.permissions import PermissionDenied
from super_brain.storage import LocalStore
from super_brain.tasking import TaskService

from .file_search import FileSearchAdapter, _SelectedFile


_MAX_ITEMS = 20
_ALLOWED_RULES = {"prefix", "suffix", "replace"}
_CONTROL = {"Cc", "Cf", "Cs", "Co", "Cn"}
_CANCEL_AUDIT = ("file.rename", "filesystem.rename", "user_cancel", "denied")
_RULE_FILE = "file-rename-preview-rules.json"
_RULE_SCHEMA_VERSION = 1
_RULE_MAX_BYTES = 4096


class FileRenameRulePreferenceStore:
    """Persist only the user's preview rule; never stores paths or execution grants."""

    def __init__(self, root_dir: str | Path | None):
        self.root_dir = Path(root_dir) if root_dir is not None else None
        self.path = self.root_dir / _RULE_FILE if self.root_dir is not None else None

    @staticmethod
    def _rule_from_document(document: object) -> RenameRule | None:
        if not isinstance(document, dict) or set(document) != {
            "schema_version", "mode", "value", "replacement",
        } or type(document.get("schema_version")) is not int \
                or document["schema_version"] != _RULE_SCHEMA_VERSION:
            return None
        mode, value, replacement = document.get("mode"), document.get("value"), document.get("replacement")
        if (mode not in _ALLOWED_RULES or not isinstance(value, str)
                or not isinstance(replacement, str) or len(value) > 80 or len(replacement) > 80
                or any(unicodedata.category(char) in _CONTROL for char in value + replacement)
                or mode == "replace" and not value):
            return None
        return RenameRule(mode, value, replacement)

    def load(self) -> tuple[RenameRule | None, str]:
        if self.path is None:
            return None, "path_unavailable"
        try:
            if self.path.is_symlink():
                return None, "untrusted_path"
            with self.path.open("rb") as stream:
                raw = stream.read(_RULE_MAX_BYTES + 1)
        except FileNotFoundError:
            return None, "missing"
        except OSError:
            return None, "unreadable"
        if len(raw) > _RULE_MAX_BYTES:
            return None, "too_large"
        try:
            document = json.loads(raw.decode("utf-8"))
        except (UnicodeError, ValueError, json.JSONDecodeError):
            return None, "corrupt"
        rule = self._rule_from_document(document)
        return (rule, "loaded") if rule is not None else (None, "invalid_fields")

    def save(self, rule: RenameRule) -> tuple[bool, str]:
        if self.path is None or self.root_dir is None:
            return False, "path_unavailable"
        if self._rule_from_document({
            "schema_version": _RULE_SCHEMA_VERSION, "mode": rule.mode,
            "value": rule.value, "replacement": rule.replacement,
        }) is None:
            return False, "invalid_fields"
        temporary: str | None = None
        try:
            self.root_dir.mkdir(parents=True, exist_ok=True)
            if self.root_dir.is_symlink() or self.path.is_symlink():
                return False, "untrusted_path"
            root = self.root_dir.resolve(strict=True)
            if not root.is_dir() or self.path.parent.resolve(strict=True) != root:
                return False, "untrusted_path"
            raw = (json.dumps({
                "schema_version": _RULE_SCHEMA_VERSION, "mode": rule.mode,
                "value": rule.value, "replacement": rule.replacement,
            }, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
            if len(raw) > _RULE_MAX_BYTES:
                return False, "too_large"
            with tempfile.NamedTemporaryFile(
                mode="wb", dir=root, prefix=".file-rules-", suffix=".tmp", delete=False,
            ) as stream:
                temporary = stream.name
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
            if self.path.is_symlink() or self.path.parent.resolve(strict=True) != root:
                return False, "untrusted_path"
            os.replace(temporary, self.path)
            temporary = None
            return True, "saved"
        except OSError:
            return False, "save_failed"
        finally:
            if temporary is not None:
                try:
                    Path(temporary).unlink(missing_ok=True)
                except OSError:
                    pass


@dataclass(frozen=True)
class _ActivePlan:
    task_id: str
    plan_id: str
    directory_id: int
    plan_version: int
    search_generation: int


class FileRenamePreviewAdapter:
    """Keeps paths, full V1 IDs, identities, and SQLite records inside Python."""

    def __init__(
        self,
        tasks: TaskService,
        store: LocalStore,
        search: FileSearchAdapter,
        *,
        isolated_root: str | Path,
        rule_preference_store: FileRenameRulePreferenceStore | None = None,
    ) -> None:
        if tasks.store is not store or search.store is not store or search.tasks is not tasks:
            raise ValueError("file rename preview must share the file-search TaskService and LocalStore")
        self.tasks = tasks
        self.store = store
        self.search = search
        self.isolated_root = Path(isolated_root).resolve(strict=True)
        if not FileSearchAdapter._is_within_root(search.database_path, self.isolated_root):
            raise ValueError("file rename preview requires the same isolated SQLite root")
        self._owner_thread = threading.get_ident()
        self._rule = RenameRule("prefix", "copy-", "")
        self._rule_store = rule_preference_store
        self._rule_valid = True
        self._rule_store_blocked = False
        self._active: _ActivePlan | None = None
        self._items: tuple[dict[str, str], ...] = ()
        self._lifecycle = "idle"
        self._status = "只对当前搜索结果生成临时重命名预览；不会执行文件操作。"
        self._conflict_count = 0
        self._omitted_count = 0
        self._conflict_count_known = False
        self._historical_plan_version = 0
        self._historical_conflict_count = 0
        self._historical_omitted_count = 0
        self._historical_conflict_count_known = False
        self._cancellation_verified = False
        self._closed = False
        self._locked_unknown = False
        self.search.set_plan_guard(self.guard_before_source_change)
        if self._rule_store is not None:
            saved, load_status = self._rule_store.load()
            if saved is not None:
                self._rule = saved
                self._status = "已从掌灯本地设置恢复重命名预览规则；不保存目录或文件身份。"
            elif load_status not in {"missing", "path_unavailable"}:
                self._rule_valid = False
                self._rule_store_blocked = True
                self._status = "本地预览规则无法安全读取；原文件未更改，规则保存保持阻断。"

    def _assert_owner_thread(self) -> None:
        if threading.get_ident() != self._owner_thread:
            raise RuntimeError("rename preview and SQLite state must stay on the owner thread")

    @staticmethod
    def _safe_name(value: object) -> str:
        raw = str(value or "")
        safe = "".join("�" if unicodedata.category(char) in _CONTROL else char for char in raw)
        safe = safe.strip()
        return safe[:119] + "…" if len(safe) > 120 else safe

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
    def lifecycle(self) -> str:
        return self._lifecycle

    @property
    def status(self) -> str:
        return self._status

    @property
    def items(self) -> tuple[dict[str, str], ...]:
        return self._items

    @property
    def plan_version(self) -> int:
        return self._active.plan_version if self._active is not None else 0

    @property
    def historical_plan_version(self) -> int:
        return self._historical_plan_version

    @property
    def conflict_count(self) -> int:
        return self._conflict_count

    @property
    def conflict_count_known(self) -> bool:
        return self._conflict_count_known

    @property
    def omitted_count(self) -> int:
        return self._omitted_count

    @property
    def historical_conflict_count(self) -> int:
        return self._historical_conflict_count

    @property
    def historical_omitted_count(self) -> int:
        return self._historical_omitted_count

    @property
    def historical_conflict_count_known(self) -> bool:
        return self._historical_conflict_count_known

    @property
    def selected_count(self) -> int:
        return self.search.selected_count

    @property
    def cancellation_verified(self) -> bool:
        return self._cancellation_verified

    @property
    def has_unresolved_plan(self) -> bool:
        return self._active is not None or self._locked_unknown

    @property
    def has_current_plan(self) -> bool:
        return self._active is not None

    @property
    def can_cancel(self) -> bool:
        return self._active is not None and not self._closed

    @property
    def can_generate(self) -> bool:
        return bool(
            not self._closed and not self._locked_unknown and self._active is None and self.selected_count > 0
            and self.search.selected_directory_rename_enabled and self._rule_valid
        )

    def set_rule(self, mode: str, value: str, replacement: str) -> bool:
        self._assert_owner_thread()
        if self._closed or mode not in _ALLOWED_RULES:
            self._rule_valid = False
            self._set_status("permission_denied", "只支持前缀、后缀或替换规则。")
            return False
        if self._locked_unknown:
            self._set_status("unknown", "临时任务记录不一致；本次实验已锁定，不能更改规则。")
            return False
        if self._rule_store_blocked:
            self._set_status("permission_denied", "本地规则文件状态无法核验；没有覆盖原文件。")
            return False
        if not self.guard_before_source_change():
            self._set_status("unknown", "现有预览取消状态无法核实；重命名规则未更改。")
            return False
        value, replacement = str(value or ""), str(replacement or "")
        if len(value) > 80 or len(replacement) > 80:
            self._rule_valid = False
            self._set_status("permission_denied", "每个规则字段最多 80 个字符；未更改当前规则。")
            return False
        if any(unicodedata.category(char) in _CONTROL for char in value + replacement):
            self._rule_valid = False
            self._set_status("permission_denied", "规则内容含不可用字符；未生成计划。")
            return False
        if mode == "replace" and not value:
            self._rule_valid = False
            self._set_status("permission_denied", "查找内容不能为空；未生成计划。")
            return False
        candidate = RenameRule(mode, value, replacement)
        if self._rule_store is not None:
            saved, save_status = self._rule_store.save(candidate)
            if not saved:
                self._set_status("failed", "本地预览规则保存失败；当前规则保持不变。")
                return False
        self._rule = candidate
        self._rule_valid = True
        self._lifecycle = "idle"
        self._cancellation_verified = False
        self._status = ("预览规则已保存到掌灯本地设置；当前没有待确认计划。"
                        if self._rule_store is not None else
                        "规则已更新；当前没有待确认计划。点击生成预览后才写入临时计划。")
        if self._historical_plan_version:
            self._status += f"最近历史计划版本 {self._historical_plan_version} 已取消并核验。"
        return True

    def generate_preview(self) -> bool:
        self._assert_owner_thread()
        if self._closed:
            self._set_status("permission_denied", "临时预览服务已关闭。")
            return False
        if self._active is not None:
            self._set_status("unknown", "仍有未核验结束的预览；请先取消并核对计划。")
            return False
        if self._locked_unknown:
            self._set_status("unknown", "实验状态仍未核实；保留历史证据并阻止新预览。")
            return False
        self._clear_current_preview()
        if not self.search.selected_directory_rename_enabled:
            self._set_status("permission_denied", "当前合成目录未同时授予搜索和重命名预览权限。")
            return False
        if not self.can_generate:
            self._set_status("permission_denied", "请先从当前搜索结果选择至少一个文件。")
            return False
        sources = self.search.selected_source_records()
        if not sources or len(sources) > _MAX_ITEMS:
            self._set_status("permission_denied", "所选结果已失效或超过单次 20 项上限。")
            return False
        directory_id = self.search.selected_directory_id
        if directory_id is None:
            self._set_status("permission_denied", "当前合成目录已变化；没有生成计划。")
            return False
        try:
            root = self._recheck_scope(directory_id, sources)
        except PermissionDenied:
            self._set_status("permission_denied", "V1 已拒绝当前目录授权或身份；没有生成计划。")
            return False
        except (OSError, ValueError, TypeError):
            self._set_status("unknown", "当前目录或所选文件身份无法核实；没有生成计划。")
            return False

        before_ids = self._task_ids()
        try:
            preview = self.tasks.prepare_file_rename(
                directory_id, [str(item.source_path) for item in sources], self._rule,
            )
        except PermissionDenied:
            after_ids = self._task_ids()
            if after_ids != before_ids:
                self._set_status("unknown", "V1 拒绝返回时临时任务记录发生变化；状态需核查。")
                self._lifecycle = "unknown"
                self._locked_unknown = True
            else:
                self._set_status("permission_denied", "V1 在预览前拒绝了授权；没有显示文件计划。")
            return False
        except (FileSafetyError, OSError, ValueError):
            after_ids = self._task_ids()
            if after_ids != before_ids:
                self._set_status("unknown", "V1 返回异常且临时任务记录发生变化；状态需核查。")
                self._lifecycle = "unknown"
                self._locked_unknown = True
            else:
                self._set_status("conflict", "所选项目均未通过 V1 预检；没有建立可取消计划。")
                self._lifecycle = "conflict"
            return False
        except Exception:
            after_ids = self._task_ids()
            self._set_status(
                "unknown" if after_ids != before_ids else "failed",
                "V1 预览返回异常；不会显示路径或猜测任务状态。",
            )
            self._lifecycle = "unknown" if after_ids != before_ids else "failed"
            self._locked_unknown = after_ids != before_ids
            return False

        facts = self._read_facts(preview.task_id) if preview.task_id else None
        if facts is None or not self._preview_facts_match(preview, facts, root, sources):
            self._set_status("unknown", "V1 已返回预览，但任务、计划或逐项记录无法一致核验。")
            self._lifecycle = "unknown"
            self._active = _ActivePlan(
                str(preview.task_id or ""), str(preview.plan_id or ""), directory_id,
                int(preview.plan_version), self.search.generation,
            )
            if self._safe_to_cancel_mismatched_preview(preview, facts):
                if self.cancel_preview():
                    self._set_status(
                        "permission_denied", "V1 预览记录与已选文件身份不一致；计划已取消并核验，未显示预览。",
                    )
                else:
                    self._locked_unknown = True
            else:
                self._locked_unknown = True
            return False

        safe_items = []
        for item in preview.items:
            safe_items.append({
                "source_name": self._safe_name(Path(item.source_path).name),
                "destination_name": self._safe_name(Path(item.destination_path).name),
                "precheck_status": "预检通过" if item.preflight_state == "ready" else "预检受限",
            })
        self._items = tuple(safe_items)
        self._conflict_count = len(preview.conflicts)
        self._omitted_count = max(0, len(sources) - len(preview.items))
        self._conflict_count_known = True
        self._cancellation_verified = False
        self._active = _ActivePlan(
            str(preview.task_id), str(preview.plan_id), directory_id,
            int(preview.plan_version), self.search.generation,
        )
        self._lifecycle = "awaiting_authorization"
        self._status = (
            f"V1 已记录 {len(self._items)} 项重命名预览；{self._omitted_count} 项因冲突未纳入。"
            "计划和逐项记录位于本次临时 SQLite；尚未确认，不会执行。"
        )
        return True

    def _recheck_scope(self, directory_id: int, sources: tuple[_SelectedFile, ...]) -> Path:
        current = self.store.get_file_directory(directory_id)
        if current is None or not bool(current["enabled"]):
            raise PermissionDenied("directory unavailable")
        canonical = str(current["canonical_path"])
        if not FileSearchAdapter._is_within_root(Path(os.path.normcase(canonical)), self.isolated_root):
            raise PermissionDenied("directory outside file laboratory")
        search_root, _ = self.tasks.permissions.check_file_directory(
            "file.search", directory_id, "filesystem.search",
        )
        rename_root, _ = self.tasks.permissions.check_file_directory(
            "file.rename", directory_id, "filesystem.rename",
        )
        search_root = search_root.resolve(strict=True)
        rename_root = rename_root.resolve(strict=True)
        if (
            os.path.normcase(str(search_root)) != os.path.normcase(canonical)
            or os.path.normcase(str(rename_root)) != os.path.normcase(canonical)
            or not FileSearchAdapter._is_within_root(rename_root, self.isolated_root)
        ):
            raise PermissionDenied("directory scope changed")
        if self.search.selected_directory_id != directory_id:
            raise PermissionDenied("search selection changed")
        for source in sources:
            if source.generation != self.search.generation or source.directory_id != directory_id:
                raise PermissionDenied("search result generation changed")
            validated = validate_file_in_directory(rename_root, source.source_path)
            if (
                validated != source.source_path
                or file_identity(validated) != source.identity
                or directory_identity(validated.parent) != source.parent_identity
            ):
                raise PermissionDenied("selected file identity changed")
        return rename_root

    def _task_ids(self) -> frozenset[str]:
        return frozenset(str(row[0]) for row in self.store.connection.execute("SELECT task_id FROM tasks"))

    def _read_facts(self, task_id: str | None) -> dict[str, Any] | None:
        if not task_id:
            return None
        before = int(self.store.connection.total_changes)
        task = self.store.get_task(task_id)
        plan = self.store.file_operation_plan(task_id)
        items = self.store.file_operation_items(task_id)
        events = self.store.task_events(task_id)
        audits = self.store.connection.execute(
            "SELECT skill_id, permission, action, decision FROM permission_audit "
            "WHERE task_id = ? ORDER BY id LIMIT 21", (task_id,),
        ).fetchall()
        after = int(self.store.connection.total_changes)
        if task is None or plan is None or before != after or len(audits) > 20:
            return None
        return {"task": task, "plan": plan, "items": tuple(items),
                "events": tuple(events), "audits": tuple(tuple(row) for row in audits)}

    @staticmethod
    def _preview_facts_match(preview: Any, facts: dict[str, Any], root: Path,
                             sources: tuple[_SelectedFile, ...]) -> bool:
        task, plan = facts["task"], facts["plan"]
        if (
            task["skill_id"] != "file.rename" or task["status"] != "awaiting_authorization"
            or Path(str(task["target_path"])) != root
            or plan["plan_id"] != preview.plan_id
            or plan["operation"] != "rename"
            or int(plan["directory_id"]) != int(preview.directory_id)
            or int(plan["plan_version"]) != int(preview.plan_version)
            or plan["state"] != "awaiting_authorization"
            or "file_rename_preview_created" not in {str(row["event_name"]) for row in facts["events"]}
            or facts["audits"]
            or len(facts["items"]) != len(preview.items)
            or not facts["items"]
        ):
            return False
        source_by_path = {str(item.source_path): item for item in sources}
        expected = {
            (str(item.source_path), str(item.destination_path), item.preflight_state,
             json.dumps(item.source_identity.as_dict(), sort_keys=True),
             json.dumps(item.parent_identity.as_dict(), sort_keys=True))
            for item in preview.items
        }
        selected_paths = {str(item.source_path) for item in sources}
        actual = set()
        preview_identities_match = True
        for preview_item, row in zip(preview.items, facts["items"]):
            selected = source_by_path.get(str(preview_item.source_path))
            preview_identities_match = preview_identities_match and bool(
                selected is not None
                and preview_item.source_identity == selected.identity
                and preview_item.parent_identity == selected.parent_identity
            )
            actual.add((
                str(row["source_path"]), str(row["destination_path"]), str(row["preflight_state"]),
                str(row["source_identity_json"]), str(row["parent_identity_json"]),
            ))
            if row["state"] != "pending" or str(row["source_path"]) not in selected_paths:
                return False
        return actual == expected and preview_identities_match

    @staticmethod
    def _safe_to_cancel_mismatched_preview(preview: Any, facts: dict[str, Any] | None) -> bool:
        if facts is None or not preview.task_id or not preview.plan_id:
            return False
        task, plan = facts["task"], facts["plan"]
        return bool(
            task["skill_id"] == "file.rename" and task["status"] == "awaiting_authorization"
            and plan["plan_id"] == preview.plan_id and plan["operation"] == "rename"
            and int(plan["directory_id"]) == int(preview.directory_id)
            and int(plan["plan_version"]) == int(preview.plan_version)
            and plan["state"] == "awaiting_authorization"
        )

    def cancel_preview(self) -> bool:
        self._assert_owner_thread()
        active = self._active
        if active is None or self._closed:
            return False
        try:
            self.tasks.cancel_file_plan(active.task_id)
        except Exception:
            self._lifecycle = "unknown"
            self._cancellation_verified = False
            self._status = "V1 取消接口返回异常；保留计划锁定，取消结果未知。"
            return False
        facts = self._read_facts(active.task_id)
        if not self._cancel_facts_match(active, facts):
            self._lifecycle = "unknown"
            self._cancellation_verified = False
            self._status = "取消返回后，任务、计划、逐项结果或审计不一致；保留锁定并标记未知。"
            return False
        self._historical_plan_version = active.plan_version
        self._historical_conflict_count = self._conflict_count
        self._historical_omitted_count = self._omitted_count
        self._historical_conflict_count_known = self._conflict_count_known
        self._active = None
        self._clear_current_preview()
        self._lifecycle = "cancelled"
        self._cancellation_verified = True
        self._status = "V1 取消及临时任务、计划、逐项结果和权限审计均已核验；没有执行文件操作。"
        return True

    def _cancel_facts_match(self, active: _ActivePlan, facts: dict[str, Any] | None) -> bool:
        if facts is None:
            return False
        task, plan = facts["task"], facts["plan"]
        event_names = {str(row["event_name"]) for row in facts["events"]}
        return bool(
            task["skill_id"] == "file.rename" and task["status"] == "cancelled"
            and plan["plan_id"] == active.plan_id and int(plan["directory_id"]) == active.directory_id
            and int(plan["plan_version"]) == active.plan_version and plan["state"] == "cancelled"
            and "file_plan_cancelled_before_execution" in event_names
            and facts["audits"] == (_CANCEL_AUDIT,)
            and facts["items"]
            and all(row["state"] == "not_attempted" for row in facts["items"])
            and all(row["preflight_state"] == "ready" for row in facts["items"])
        )

    def guard_before_source_change(self) -> bool:
        self._assert_owner_thread()
        if self._locked_unknown:
            return False
        if self._active is None:
            return True
        return self.cancel_preview()

    def _set_status(self, lifecycle: str, status: str) -> None:
        self._lifecycle = lifecycle
        self._status = status

    def _clear_current_preview(self) -> None:
        self._items = ()
        self._conflict_count = 0
        self._omitted_count = 0
        self._conflict_count_known = False
        self._cancellation_verified = False

    def close(self) -> None:
        if self._closed:
            return
        if self._active is not None:
            self.cancel_preview()
        self.search.set_plan_guard(None)
        self._closed = True
