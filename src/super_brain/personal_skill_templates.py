"""User-taught personal skill templates backed by closed local configuration.

Templates are data only. They can create existing workspace/workflow
configurations after a fresh preview; they cannot launch applications, run
workflow steps, evaluate expressions, or load external code.
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
import re
import sqlite3
import tempfile
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

from .automation import WorkspaceService
from .permissions import PermissionDenied
from .storage import LocalStore
from .tasking import TaskService
from .workflow import WorkflowService, WorkflowValidationError, validate_definition

TEMPLATE_SCHEMA_VERSION = 1
CARD_TEMPLATE_VERSION = 1
MAX_CARD_COUNT = 100
MAX_CONFIG_BYTES = 1024 * 1024
MAX_WORKSPACE_ITEMS = 30
MAX_BOUND_WORKSPACES = 30
MAX_TARGET_CHOICES = 512
WORKSPACE_TARGET_PARAMETER = "$workspace_target"
_CARD_ID_RE = re.compile(r"^[0-9a-f]{32}$")
_STEP_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,40}$")
_LOCKS_GUARD = threading.Lock()
_PATH_LOCKS: dict[str, threading.RLock] = {}


class PersonalSkillTemplateError(ValueError):
    """A template, target, preview, or authorization state is invalid."""


class PersonalSkillTemplateStoreError(RuntimeError):
    """The local template configuration is damaged or cannot be safely saved."""


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _clean_text(value: Any, label: str, maximum: int, *, allow_empty: bool = False) -> str:
    if not isinstance(value, str):
        raise PersonalSkillTemplateError(f"{label}必须是文字")
    cleaned = value.strip()
    if (not allow_empty and not cleaned) or len(cleaned) > maximum or "\x00" in cleaned:
        raise PersonalSkillTemplateError(f"{label}不能为空且不得超过 {maximum} 个字符")
    return cleaned


def _positive_int(value: Any, label: str) -> int:
    if type(value) is not int or value <= 0:
        raise PersonalSkillTemplateError(f"{label}必须是正整数")
    return value


def _sha256_json(value: Any) -> str:
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _reject_duplicate_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("JSON 配置包含重复字段")
        result[key] = value
    return result


def _parse_json(payload: bytes) -> Any:
    try:
        text = payload.decode("utf-8", errors="strict")
        return json.loads(text, object_pairs_hook=_reject_duplicate_keys)
    except (UnicodeDecodeError, ValueError, json.JSONDecodeError):
        raise PersonalSkillTemplateStoreError("个人技能模板配置损坏或编码无效；已拒绝读取且未覆盖原文件。") from None


def _step_shape(step: Any) -> dict[str, Any]:
    if not isinstance(step, Mapping):
        raise PersonalSkillTemplateError("每个步骤必须是受审核的结构化项目")
    kind = step.get("type")
    if not isinstance(kind, str):
        raise PersonalSkillTemplateError("步骤类型必须来自已审核的文字标识")
    step_id = step.get("id")
    if not isinstance(step_id, str) or _STEP_ID_RE.fullmatch(step_id) is None:
        raise PersonalSkillTemplateError("步骤标识只允许英文字母、数字、下划线和短横线")
    if kind in {"device_status", "diagnostic_summary", "execution_summary"}:
        if set(step) != {"id", "type"}:
            raise PersonalSkillTemplateError("只读步骤不能包含额外字段")
        return {"id": step_id, "type": kind}
    if kind in {"workspace_check", "authorized_targets_check", "workspace_launch"}:
        if set(step) != {"id", "type", "workspace_id"}:
            raise PersonalSkillTemplateError("工作空间步骤字段无效")
        if step.get("workspace_id") != WORKSPACE_TARGET_PARAMETER:
            raise PersonalSkillTemplateError("模板只能通过已绑定的“工作空间目标”参数引用目标")
        return {"id": step_id, "type": kind, "workspace_id": WORKSPACE_TARGET_PARAMETER}
    if kind == "approval":
        if set(step) != {"id", "type", "workspace_id", "prompt"}:
            raise PersonalSkillTemplateError("审批步骤字段无效")
        if step.get("workspace_id") != WORKSPACE_TARGET_PARAMETER:
            raise PersonalSkillTemplateError("审批步骤必须使用已绑定的工作空间目标")
        return {
            "id": step_id, "type": "approval",
            "workspace_id": WORKSPACE_TARGET_PARAMETER,
            "prompt": _clean_text(step.get("prompt"), "审批提示", 300),
        }
    if kind in {"notification", "record_event"}:
        content_key = "message" if kind == "notification" else "note"
        if set(step) != {"id", "type", "title", content_key}:
            raise PersonalSkillTemplateError("提醒或记录步骤字段无效")
        return {
            "id": step_id, "type": kind,
            "title": _clean_text(step.get("title"), "标题", 100),
            content_key: _clean_text(step.get(content_key), "文字参数", 1000),
        }
    raise PersonalSkillTemplateError("模板包含未审核的工作流步骤类型")


def _validate_template_record(record: Any) -> dict[str, Any]:
    required = {
        "card_id", "name", "description", "kind", "version", "template_version",
        "enabled", "created_at_utc", "updated_at_utc", "bindings", "template",
    }
    if not isinstance(record, Mapping) or set(record) != required:
        raise PersonalSkillTemplateStoreError("个人技能卡字段不符合当前白名单；已拒绝读取。")
    if not isinstance(record["card_id"], str) or _CARD_ID_RE.fullmatch(record["card_id"]) is None:
        raise PersonalSkillTemplateStoreError("个人技能卡编号无效；已拒绝读取。")
    kind = record["kind"]
    if not isinstance(kind, str) or kind not in {"workspace", "workflow"}:
        raise PersonalSkillTemplateStoreError("个人技能卡类型不在白名单中；已拒绝读取。")
    if type(record["version"]) is not int or record["version"] < 1:
        raise PersonalSkillTemplateStoreError("个人技能卡版本无效；已拒绝读取。")
    if type(record["template_version"]) is not int or record["template_version"] != CARD_TEMPLATE_VERSION:
        raise PersonalSkillTemplateStoreError("个人技能卡模板版本不受支持；已拒绝读取。")
    if type(record["enabled"]) is not bool:
        raise PersonalSkillTemplateStoreError("个人技能卡状态无效；已拒绝读取。")
    try:
        _clean_text(record["name"], "技能卡名称", 100)
        _clean_text(record["description"], "技能卡说明", 240, allow_empty=True)
        for field_name in ("created_at_utc", "updated_at_utc"):
            parsed = datetime.fromisoformat(str(record[field_name]))
            if parsed.tzinfo is None:
                raise ValueError("timestamp timezone missing")
    except (PersonalSkillTemplateError, TypeError, ValueError):
        raise PersonalSkillTemplateStoreError("个人技能卡名称、说明或时间字段无效；已拒绝读取。") from None
    bindings = record["bindings"]
    template = record["template"]
    if not isinstance(bindings, list) or len(bindings) > MAX_BOUND_WORKSPACES:
        raise PersonalSkillTemplateStoreError("个人技能卡绑定数量超出上限；已拒绝读取。")
    if not isinstance(template, Mapping):
        raise PersonalSkillTemplateStoreError("个人技能卡模板结构无效；已拒绝读取。")

    if kind == "workspace":
        if set(template) != {"items"} or not isinstance(template["items"], list):
            raise PersonalSkillTemplateStoreError("工作空间模板结构无效；已拒绝读取。")
        items = template["items"]
        if not 1 <= len(items) <= MAX_WORKSPACE_ITEMS or len(bindings) != len(items):
            raise PersonalSkillTemplateStoreError("工作空间模板项目数量无效；已拒绝读取。")
        seen: set[tuple[str, int]] = set()
        normalized_items = []
        normalized_bindings = []
        for item, binding in zip(items, bindings):
            if not isinstance(item, Mapping) or set(item) != {"target_type", "target_id"}:
                raise PersonalSkillTemplateStoreError("工作空间目标字段无效；已拒绝读取。")
            target_type = item["target_type"]
            if not isinstance(target_type, str) or target_type not in {"application", "directory"}:
                raise PersonalSkillTemplateStoreError("工作空间模板目标类型不在白名单中。")
            target_id = _positive_int(item["target_id"], "目标编号")
            key = (target_type, target_id)
            if key in seen:
                raise PersonalSkillTemplateStoreError("工作空间模板包含重复目标。")
            seen.add(key)
            if (not isinstance(binding, Mapping)
                    or set(binding) != {"target_type", "target_id", "revision"}
                    or binding.get("target_type") != target_type
                    or binding.get("target_id") != target_id
                    or not isinstance(binding.get("revision"), str)
                    or not re.fullmatch(r"[0-9a-f]{64}", binding["revision"])):
                raise PersonalSkillTemplateStoreError("工作空间目标版本绑定无效。")
            normalized_items.append({"target_type": target_type, "target_id": target_id})
            normalized_bindings.append(dict(binding))
        return {
            **dict(record), "template": {"items": normalized_items},
            "bindings": normalized_bindings,
        }

    if set(template) != {"definition"}:
        raise PersonalSkillTemplateStoreError("工作流模板结构无效；已拒绝读取。")
    definition = template["definition"]
    if (not isinstance(definition, Mapping) or set(definition) != {"on_failure", "steps"}
            or definition.get("on_failure") != "stop"
            or not isinstance(definition.get("steps"), list)
            or not 2 <= len(definition["steps"]) <= 8):
        raise PersonalSkillTemplateStoreError("工作流模板必须有 2 至 8 个步骤且失败后停止。")
    normalized_steps = [_step_shape(step) for step in definition["steps"]]
    if len({step["id"] for step in normalized_steps}) != len(normalized_steps):
        raise PersonalSkillTemplateStoreError("工作流模板步骤标识重复。")
    has_workspace_parameter = any("workspace_id" in step for step in normalized_steps)
    if has_workspace_parameter != bool(bindings):
        raise PersonalSkillTemplateStoreError("工作流的工作空间参数与目标绑定不匹配。")
    normalized_bindings = []
    seen_workspaces: set[str] = set()
    for binding in bindings:
        if (not isinstance(binding, Mapping)
                or set(binding) != {"workspace_id", "version", "revision"}
                or not isinstance(binding.get("workspace_id"), str)
                or not binding["workspace_id"] or len(binding["workspace_id"]) > 80
                or type(binding.get("version")) is not int or binding["version"] < 1
                or not isinstance(binding.get("revision"), str)
                or not re.fullmatch(r"[0-9a-f]{64}", binding["revision"])):
            raise PersonalSkillTemplateStoreError("工作流工作空间版本绑定无效。")
        if binding["workspace_id"] in seen_workspaces:
            raise PersonalSkillTemplateStoreError("工作流模板包含重复的工作空间绑定。")
        seen_workspaces.add(binding["workspace_id"])
        normalized_bindings.append(dict(binding))
    return {
        **dict(record),
        "template": {"definition": {"on_failure": "stop", "steps": normalized_steps}},
        "bindings": normalized_bindings,
    }


class PersonalSkillTemplateStore:
    """Bounded, atomic JSON configuration; no database schema or code loading."""

    def __init__(self, data_dir: Path):
        self.data_dir = Path(data_dir)
        self.path = self.data_dir / "personal-skill-templates.json"
        lock_key = os.path.normcase(str(self.path.resolve(strict=False)))
        with _LOCKS_GUARD:
            self._lock = _PATH_LOCKS.setdefault(lock_key, threading.RLock())

    def _read_locked(self) -> list[dict[str, Any]]:
        if not self.path.exists() and not self.path.is_symlink():
            return []
        try:
            info = self.path.lstat()
            if self.path.is_symlink() or not self.path.is_file() or info.st_nlink != 1:
                raise PersonalSkillTemplateStoreError("个人技能模板路径不是独立普通文件；拒绝读取。")
            if info.st_size > MAX_CONFIG_BYTES:
                raise PersonalSkillTemplateStoreError("个人技能模板配置超过大小上限；拒绝读取且不覆盖。")
            payload = self.path.read_bytes()
        except PersonalSkillTemplateStoreError:
            raise
        except OSError:
            raise PersonalSkillTemplateStoreError("个人技能模板配置无法读取；未修改原文件。") from None
        raw = _parse_json(payload)
        if not isinstance(raw, Mapping) or set(raw) != {"schema_version", "cards"}:
            raise PersonalSkillTemplateStoreError("个人技能模板配置结构无效；未覆盖原文件。")
        if (type(raw.get("schema_version")) is not int
            or raw.get("schema_version") != TEMPLATE_SCHEMA_VERSION
            or not isinstance(raw.get("cards"), list)):
            raise PersonalSkillTemplateStoreError("个人技能模板配置版本不受支持；未覆盖原文件。")
        if len(raw["cards"]) > MAX_CARD_COUNT:
            raise PersonalSkillTemplateStoreError("个人技能卡数量超过上限；拒绝读取。")
        cards = [_validate_template_record(item) for item in raw["cards"]]
        identifiers = [card["card_id"] for card in cards]
        if len(set(identifiers)) != len(identifiers):
            raise PersonalSkillTemplateStoreError("个人技能卡编号重复；拒绝读取。")
        return cards

    def _write_locked(self, cards: list[dict[str, Any]]) -> None:
        if len(cards) > MAX_CARD_COUNT:
            raise PersonalSkillTemplateError(f"最多保存 {MAX_CARD_COUNT} 张个人技能卡")
        checked = [_validate_template_record(card) for card in cards]
        envelope = {"schema_version": TEMPLATE_SCHEMA_VERSION, "cards": checked}
        payload = (json.dumps(envelope, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8")
        if len(payload) > MAX_CONFIG_BYTES:
            raise PersonalSkillTemplateError("个人技能模板配置达到本地容量上限")
        try:
            self.data_dir.mkdir(parents=True, exist_ok=True)
            if self.path.exists() or self.path.is_symlink():
                info = self.path.lstat()
                if self.path.is_symlink() or not self.path.is_file() or info.st_nlink != 1:
                    raise PersonalSkillTemplateStoreError("个人技能模板路径不安全；未覆盖。")
            descriptor, temporary_name = tempfile.mkstemp(
                prefix=".personal-skill-templates-", suffix=".tmp", dir=self.data_dir,
            )
            try:
                if os.name != "nt":
                    os.fchmod(descriptor, 0o600)
                with os.fdopen(descriptor, "wb") as output:
                    output.write(payload)
                    output.flush()
                    os.fsync(output.fileno())
                os.replace(temporary_name, self.path)
                if os.name != "nt":
                    try:
                        directory_fd = os.open(self.data_dir, os.O_RDONLY)
                        try:
                            os.fsync(directory_fd)
                        finally:
                            os.close(directory_fd)
                    except OSError:
                        pass
            except BaseException:
                try:
                    os.close(descriptor)
                except OSError:
                    pass
                try:
                    Path(temporary_name).unlink(missing_ok=True)
                except OSError:
                    pass
                raise
        except PersonalSkillTemplateStoreError:
            raise
        except OSError:
            raise PersonalSkillTemplateStoreError("个人技能模板保存失败；原有配置保持不变。") from None

    def list_cards(self) -> list[dict[str, Any]]:
        with self._lock:
            return copy.deepcopy(self._read_locked())

    def get_card(self, card_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = next((item for item in self._read_locked() if item["card_id"] == card_id), None)
            return copy.deepcopy(row) if row is not None else None

    def create(self, kind: str, name: str, description: str, template: Mapping[str, Any],
               bindings: list[dict[str, Any]]) -> dict[str, Any]:
        with self._lock:
            cards = self._read_locked()
            if len(cards) >= MAX_CARD_COUNT:
                raise PersonalSkillTemplateError(f"个人技能卡已达到 {MAX_CARD_COUNT} 张上限")
            now = _utc_now()
            record = _validate_template_record({
                "card_id": uuid.uuid4().hex,
                "name": _clean_text(name, "技能卡名称", 100),
                "description": _clean_text(description, "技能卡说明", 240, allow_empty=True),
                "kind": kind,
                "version": 1,
                "template_version": CARD_TEMPLATE_VERSION,
                "enabled": False,
                "created_at_utc": now,
                "updated_at_utc": now,
                "bindings": bindings,
                "template": template,
            })
            cards.append(record)
            self._write_locked(cards)
            return copy.deepcopy(record)

    def update(self, card_id: str, expected_version: int, name: str, description: str,
               template: Mapping[str, Any], bindings: list[dict[str, Any]]) -> dict[str, Any]:
        with self._lock:
            cards = self._read_locked()
            index = next((i for i, item in enumerate(cards) if item["card_id"] == card_id), None)
            if index is None or cards[index]["version"] != expected_version:
                raise PersonalSkillTemplateError("技能卡已删除或版本发生变化；请刷新后重新预览。")
            old = cards[index]
            updated = _validate_template_record({
                **old,
                "name": _clean_text(name, "技能卡名称", 100),
                "description": _clean_text(description, "技能卡说明", 240, allow_empty=True),
                "version": expected_version + 1,
                "updated_at_utc": _utc_now(),
                "bindings": bindings,
                "template": template,
            })
            cards[index] = updated
            self._write_locked(cards)
            return copy.deepcopy(updated)

    def copy(self, card_id: str, name: str | None = None) -> dict[str, Any]:
        with self._lock:
            cards = self._read_locked()
            source = next((item for item in cards if item["card_id"] == card_id), None)
            if source is None:
                raise PersonalSkillTemplateError("技能卡不存在；可能已被删除。")
            if len(cards) >= MAX_CARD_COUNT:
                raise PersonalSkillTemplateError(f"个人技能卡已达到 {MAX_CARD_COUNT} 张上限")
            now = _utc_now()
            copied = _validate_template_record({
                **copy.deepcopy(source),
                "card_id": uuid.uuid4().hex,
                "name": _clean_text(name or f"{source['name']}（副本）", "技能卡名称", 100),
                "version": 1,
                "enabled": False,
                "created_at_utc": now,
                "updated_at_utc": now,
            })
            cards.append(copied)
            self._write_locked(cards)
            return copy.deepcopy(copied)

    def set_enabled(self, card_id: str, expected_version: int, enabled: bool) -> dict[str, Any]:
        if type(enabled) is not bool:
            raise PersonalSkillTemplateError("技能卡状态必须是布尔值")
        with self._lock:
            cards = self._read_locked()
            index = next((i for i, item in enumerate(cards) if item["card_id"] == card_id), None)
            if index is None or cards[index]["version"] != expected_version:
                raise PersonalSkillTemplateError("技能卡已删除或版本发生变化；请刷新后重试。")
            old = cards[index]
            updated = dict(old)
            if bool(old["enabled"]) != enabled:
                updated["enabled"] = enabled
                updated["version"] = expected_version + 1
                updated["updated_at_utc"] = _utc_now()
                updated = _validate_template_record(updated)
                cards[index] = updated
                self._write_locked(cards)
            return copy.deepcopy(updated)

    def delete(self, card_id: str, expected_version: int, *, user_confirmed: bool) -> None:
        if type(user_confirmed) is not bool or not user_confirmed:
            raise PersonalSkillTemplateError("删除个人技能卡需要本次明确确认")
        with self._lock:
            cards = self._read_locked()
            index = next((i for i, item in enumerate(cards) if item["card_id"] == card_id), None)
            if index is None or cards[index]["version"] != expected_version:
                raise PersonalSkillTemplateError("技能卡已删除或版本发生变化；未执行删除。")
            del cards[index]
            self._write_locked(cards)


@dataclass(frozen=True)
class WorkspaceTargetOption:
    target_type: str
    target_id: int
    label: str
    revision: str | None
    available: bool
    reason: str
    dependency: str


@dataclass(frozen=True)
class WorkspaceTargetChoice:
    workspace_id: str
    name: str
    version: int
    revision: str | None
    available: bool
    reason: str


@dataclass(frozen=True)
class PersonalSkillInvocationPreview:
    preview_id: str
    card_id: str
    card_version: int
    kind: str
    output_name: str
    description: str
    selected_workspace_id: str | None
    plan_lines: tuple[str, ...]
    dependencies: tuple[str, ...]
    _issuer: object = field(repr=False, compare=False)


@dataclass(frozen=True)
class PersonalSkillMaterialization:
    kind: str
    target_id: str
    target_version: int
    display_name: str


class PersonalSkillTemplateService:
    """Creates existing configs through WorkspaceService / WorkflowService only."""

    def __init__(self, store: LocalStore, tasks: TaskService, data_dir: Path,
                 workflows: WorkflowService | None = None):
        self.store = store
        self.tasks = tasks
        self.workspaces = WorkspaceService(tasks)
        self.workflows = workflows or WorkflowService(store, tasks)
        self.templates = PersonalSkillTemplateStore(data_dir)
        self._preview_lock = threading.Lock()
        self._preview_issuer = object()
        self._previews: dict[str, PersonalSkillInvocationPreview] = {}
        self._preview_by_card: dict[str, str] = {}

    def list_cards(self) -> list[dict[str, Any]]:
        return self.templates.list_cards()

    def get_card(self, card_id: str) -> dict[str, Any] | None:
        return self.templates.get_card(card_id)

    def workspace_target_options(self) -> tuple[list[WorkspaceTargetOption], bool]:
        """Return a bounded catalogue, including unavailable targets and reasons."""
        options: list[WorkspaceTargetOption] = []
        apps = self.store.application_targets(limit=MAX_TARGET_CHOICES + 1)
        dirs = self.store.list_file_directories(limit=MAX_TARGET_CHOICES + 1)
        truncated = len(apps) > MAX_TARGET_CHOICES or len(dirs) > MAX_TARGET_CHOICES
        for row in apps[:MAX_TARGET_CHOICES]:
            target_id = int(row["id"])
            label = str(row["display_name"])
            revision = None
            available = False
            reason = ""
            try:
                self.tasks.permissions.check_application_launch("app.launch", target_id)
                revision = self._application_revision(target_id)
                available = True
            except Exception as exc:
                reason = self._target_error(exc, "应用授权或文件身份无法验证")
            options.append(WorkspaceTargetOption(
                "application", target_id, label, revision, available, reason,
                "app.launch / application.launch；生成工作空间不启动应用，后续逐项预览确认",
            ))
        for row in dirs[:MAX_TARGET_CHOICES]:
            target_id = int(row["id"])
            display_path = str(row["display_path"])
            label = Path(display_path.replace("\\", "/")).name or "授权目录"
            revision = None
            available = False
            reason = ""
            try:
                self.tasks.permissions.check_file_directory(
                    "filesystem.open_directory", target_id, "filesystem.open_directory",
                )
                revision = self._directory_revision(target_id)
                available = True
            except Exception as exc:
                reason = self._target_error(exc, "目录授权或目录身份无法验证")
            options.append(WorkspaceTargetOption(
                "directory", target_id, label, revision, available, reason,
                "filesystem.open_directory；生成工作空间不打开目录，后续逐项预览确认",
            ))
        options.sort(key=lambda item: (item.label.casefold(), item.target_type, item.target_id))
        return options, truncated

    def workspace_choices(self) -> tuple[list[WorkspaceTargetChoice], bool]:
        rows = self.store.workspaces(limit=MAX_BOUND_WORKSPACES + 1)
        truncated = len(rows) > MAX_BOUND_WORKSPACES
        result = []
        for row in rows[:MAX_BOUND_WORKSPACES]:
            workspace_id = str(row["workspace_id"])
            version = int(row["version"])
            name = str(row["name"])
            revision = None
            available = False
            reason = ""
            try:
                revision = self._workspace_revision(workspace_id)
                available = True
            except Exception as exc:
                reason = self._target_error(exc, "工作空间或其底层目标已变化或不可用")
            result.append(WorkspaceTargetChoice(
                workspace_id, name, version, revision, available, reason,
            ))
        return result, truncated

    def create_workspace_card(self, name: str, description: str,
                              items: list[tuple[str, int]]) -> dict[str, Any]:
        bindings = self._workspace_item_bindings(items)
        return self.templates.create(
            "workspace", name, description,
            {"items": [{"target_type": kind, "target_id": target_id} for kind, target_id in items]},
            bindings,
        )

    def create_workflow_card(self, name: str, description: str,
                             definition_template: Mapping[str, Any],
                             workspace_ids: list[str]) -> dict[str, Any]:
        template = self._normalize_workflow_template(definition_template)
        bindings = self._workspace_bindings(workspace_ids)
        self._validate_workflow_template(template, bindings)
        return self.templates.create(
            "workflow", name, description, {"definition": template}, bindings,
        )

    def update_card(self, card_id: str, expected_version: int, name: str, description: str,
                    template: Mapping[str, Any], bindings: list[dict[str, Any]]) -> dict[str, Any]:
        card = self.templates.get_card(card_id)
        if card is None or int(card["version"]) != expected_version:
            raise PersonalSkillTemplateError("技能卡版本已变化；请刷新并重新编辑。")
        if card["kind"] == "workspace":
            if not isinstance(template, Mapping) or set(template) != {"items"}:
                raise PersonalSkillTemplateError("工作空间模板结构无效")
            items = template.get("items")
            if not isinstance(items, list) or any(
                not isinstance(item, Mapping) or set(item) != {"target_type", "target_id"}
                for item in items
            ):
                raise PersonalSkillTemplateError("工作空间模板结构无效")
            pairs = [(item["target_type"], item["target_id"]) for item in items]
            expected_bindings = self._workspace_item_bindings(pairs)
            return self.templates.update(
                card_id, expected_version, name, description,
                {"items": [{"target_type": kind, "target_id": target_id} for kind, target_id in pairs]},
                expected_bindings,
            )
        if not isinstance(template, Mapping) or set(template) != {"definition"}:
            raise PersonalSkillTemplateError("工作流模板结构无效")
        normalized_template = self._normalize_workflow_template(template["definition"])
        workspace_ids = [str(item.get("workspace_id")) for item in bindings
                          if isinstance(item, Mapping) and isinstance(item.get("workspace_id"), str)]
        expected_bindings = self._workspace_bindings(workspace_ids)
        self._validate_workflow_template(normalized_template, expected_bindings)
        return self.templates.update(
            card_id, expected_version, name, description,
            {"definition": normalized_template}, expected_bindings,
        )

    def copy_card(self, card_id: str, name: str | None = None) -> dict[str, Any]:
        return self.templates.copy(card_id, name)

    def set_card_enabled(self, card_id: str, expected_version: int, enabled: bool) -> dict[str, Any]:
        card = self.templates.get_card(card_id)
        if card is None:
            raise PersonalSkillTemplateError("技能卡不存在")
        if enabled:
            status = self.card_status(card)
            if not status["available"]:
                raise PersonalSkillTemplateError(status["reason"] or "目标当前不可用；未启用技能卡")
        return self.templates.set_enabled(card_id, expected_version, enabled)

    def delete_card(self, card_id: str, expected_version: int, *, user_confirmed: bool) -> None:
        self.templates.delete(card_id, expected_version, user_confirmed=user_confirmed)

    def card_status(self, card: Mapping[str, Any]) -> dict[str, Any]:
        if card["kind"] == "workspace":
            reasons = []
            lines = []
            for item, binding in zip(card["template"]["items"], card["bindings"]):
                try:
                    label = self._target_display(item["target_type"], int(item["target_id"]))
                except Exception:
                    label = f"目标 ID {item['target_id']}（状态未知）"
                try:
                    current = self._target_revision(item["target_type"], int(item["target_id"]))
                    if current != binding["revision"]:
                        raise PersonalSkillTemplateError("目标授权、身份或配置版本已变化")
                    lines.append(f"{label}｜可用")
                except Exception as exc:
                    reason = self._target_error(exc, "目标授权已失效")
                    reasons.append(reason)
                    lines.append(f"{label}｜不可用：{reason}")
            return {
                "available": not reasons,
                "reason": reasons[0] if reasons else "",
                "targets": lines,
                "dependencies": [
                    "应用启动由 app.launch 授权，运行时仍逐项预览确认",
                    "目录打开由 filesystem.open_directory 授权，运行时仍逐项预览确认",
                    "技能卡本身不保存或授予执行授权",
                ],
            }
        reasons = []
        choices = []
        for binding in card["bindings"]:
            try:
                current = self._workspace_revision(binding["workspace_id"])
                row = self.store.workspace(binding["workspace_id"])
                if (row is None or not bool(row["enabled"])
                        or int(row["version"]) != binding["version"]
                        or current != binding["revision"]):
                    raise PersonalSkillTemplateError("绑定工作空间版本或底层授权已变化")
                choices.append(str(row["name"]))
            except Exception as exc:
                reasons.append(self._target_error(exc, "绑定工作空间已变化或不可用"))
        needs_workspace = any("workspace_id" in step
                              for step in card["template"]["definition"]["steps"])
        available = not reasons and (not needs_workspace or bool(choices))
        return {
            "available": available,
            "reason": reasons[0] if reasons else ("没有可选择的工作空间目标" if needs_workspace and not choices else ""),
            "targets": choices,
            "dependencies": [
                "工作流仅由原 WorkflowService 创建，初始停用且未授权",
                "启动工作空间须保持原工作流人工审批与逐项授权",
                "技能卡不启用工作流，也不创建工作流运行",
            ],
        }

    def prepare_invocation(
        self, card_id: str, expected_version: int, *, output_name: str,
        selected_workspace_id: str | None = None,
    ) -> PersonalSkillInvocationPreview:
        card = self.templates.get_card(card_id)
        if card is None or int(card["version"]) != expected_version:
            raise PersonalSkillTemplateError("技能卡版本已变化；旧预览失效，请重新打开。")
        if not bool(card["enabled"]):
            raise PersonalSkillTemplateError("个人技能卡已停用；不能调用。")
        name = _clean_text(output_name, "新配置名称", 100)
        description = f"由个人技能模板“{card['name']}”生成。{card['description']}".strip()
        plan_lines: list[str] = []
        dependencies: list[str] = []
        chosen_workspace = None
        if card["kind"] == "workspace":
            for item, binding in zip(card["template"]["items"], card["bindings"]):
                current_revision = self._target_revision(item["target_type"], int(item["target_id"]))
                if current_revision != binding["revision"]:
                    raise PersonalSkillTemplateError("目标授权、身份或配置已变化；请编辑或重新创建技能卡。")
                plan_lines.append(self._target_display(item["target_type"], int(item["target_id"])))
                dependencies.append(
                    "应用：原 app.launch 逐项复核" if item["target_type"] == "application"
                    else "目录：原 filesystem.open_directory 逐项复核"
                )
        else:
            definition_template = card["template"]["definition"]
            required_workspace = any("workspace_id" in step for step in definition_template["steps"])
            if required_workspace:
                choices = {item.workspace_id: item for item in self._workspace_choices_for_card(card)}
                if selected_workspace_id is None:
                    if len(choices) == 1:
                        raise PersonalSkillTemplateError("请明确选择本次使用的工作空间目标。")
                    raise PersonalSkillTemplateError("存在多个工作空间目标；请明确选择本次使用的目标。")
                chosen_workspace = choices.get(selected_workspace_id)
                if chosen_workspace is None or not chosen_workspace.available:
                    raise PersonalSkillTemplateError("所选工作空间未在技能卡中绑定，或目标已失效。")
            elif selected_workspace_id is not None:
                raise PersonalSkillTemplateError("此工作流模板不接受工作空间参数。")
            definition = self._resolve_workflow_definition(
                definition_template, selected_workspace_id,
            )
            normalized = validate_definition(definition, self.store)
            for index, step in enumerate(normalized["steps"], 1):
                label = self._workflow_step_label(step)
                plan_lines.append(f"{index}. {label}")
            if chosen_workspace is not None:
                plan_lines.append(
                    f"本次工作空间目标：{chosen_workspace.name}（ID {chosen_workspace.workspace_id}，版本 {chosen_workspace.version}）"
                )
            dependencies.extend([
                "工作流配置由原 WorkflowService 创建，默认停用且无授权",
                "启用必须返回原工作流中心并由用户确认指定版本",
                "工作空间启动必须保留审批步骤和原始逐项权限检查",
            ])

        preview = PersonalSkillInvocationPreview(
            uuid.uuid4().hex, card_id, expected_version, str(card["kind"]), name,
            description, selected_workspace_id, tuple(plan_lines), tuple(dict.fromkeys(dependencies)),
            self._preview_issuer,
        )
        with self._preview_lock:
            previous_preview_id = self._preview_by_card.get(card_id)
            if previous_preview_id is not None:
                self._previews.pop(previous_preview_id, None)
            if len(self._previews) >= 64:
                expired_id = next(iter(self._previews))
                expired = self._previews.pop(expired_id)
                if self._preview_by_card.get(expired.card_id) == expired_id:
                    self._preview_by_card.pop(expired.card_id, None)
            self._previews[preview.preview_id] = preview
            self._preview_by_card[card_id] = preview.preview_id
        return preview

    def discard_preview(self, preview: PersonalSkillInvocationPreview) -> None:
        if preview._issuer is not self._preview_issuer:
            return
        with self._preview_lock:
            self._previews.pop(preview.preview_id, None)
            if self._preview_by_card.get(preview.card_id) == preview.preview_id:
                self._preview_by_card.pop(preview.card_id, None)

    def materialize(
        self, preview: PersonalSkillInvocationPreview, *, user_confirmed: bool,
    ) -> PersonalSkillMaterialization:
        if type(user_confirmed) is not bool or not user_confirmed:
            self.discard_preview(preview)
            raise PersonalSkillTemplateError("生成新配置需要本次明确确认")
        if not isinstance(preview, PersonalSkillInvocationPreview) or preview._issuer is not self._preview_issuer:
            raise PersonalSkillTemplateError("预览不是由当前个人技能中心生成的")
        with self._preview_lock:
            issued = self._previews.pop(preview.preview_id, None)
            if self._preview_by_card.get(preview.card_id) == preview.preview_id:
                self._preview_by_card.pop(preview.card_id, None)
        if issued is not preview:
            raise PersonalSkillTemplateError("预览已取消、过期或已使用；请重新预览")
        card = self.templates.get_card(preview.card_id)
        if (card is None or int(card["version"]) != preview.card_version
                or not bool(card["enabled"]) or str(card["kind"]) != preview.kind):
            raise PersonalSkillTemplateError("技能卡已停用、删除或升版；旧预览失效。")
        if preview.kind == "workspace":
            items = card["template"]["items"]
            self._assert_workspace_items_current(items, card["bindings"])
            pairs = [(str(item["target_type"]), int(item["target_id"])) for item in items]
            workspace_id = self.workspaces.create_workspace(
                preview.output_name, preview.description, pairs,
            )
            row = self.store.workspace(workspace_id)
            if row is None:
                raise PersonalSkillTemplateError("工作空间配置未能重新读取；没有启动任何目标。")
            return PersonalSkillMaterialization("workspace", workspace_id, int(row["version"]), str(row["name"]))

        template = card["template"]["definition"]
        selected_workspace_id = preview.selected_workspace_id
        if selected_workspace_id is not None:
            bound = next((item for item in card["bindings"]
                          if item["workspace_id"] == selected_workspace_id), None)
            if bound is None:
                raise PersonalSkillTemplateError("预览引用的工作空间已不在当前模板绑定范围内。")
            current = self._workspace_revision(selected_workspace_id)
            row = self.store.workspace(selected_workspace_id)
            if (row is None or not bool(row["enabled"])
                    or int(row["version"]) != bound["version"] or current != bound["revision"]):
                raise PersonalSkillTemplateError("工作空间或其底层授权已变化；旧预览失效。")
        definition = self._resolve_workflow_definition(template, selected_workspace_id)
        normalized = validate_definition(definition, self.store)
        workflow_id = self.workflows.create_workflow(
            preview.output_name, preview.description, normalized,
        )
        row = self.workflows.get_workflow(workflow_id)
        if row is None or bool(row["enabled"]) or row.get("authorized_version") is not None:
            raise PersonalSkillTemplateError("新工作流状态无法确认；未启动运行。")
        return PersonalSkillMaterialization("workflow", workflow_id, int(row["version"]), str(row["name"]))

    def _workspace_item_bindings(self, items: list[tuple[str, int]]) -> list[dict[str, Any]]:
        if not isinstance(items, list) or not 1 <= len(items) <= MAX_WORKSPACE_ITEMS:
            raise PersonalSkillTemplateError(f"工作空间技能卡须包含 1 至 {MAX_WORKSPACE_ITEMS} 个目标")
        seen: set[tuple[str, int]] = set()
        result = []
        for target_type, target_id in items:
            if (not isinstance(target_type, str) or target_type not in {"application", "directory"}
                    or type(target_id) is not int or target_id <= 0):
                raise PersonalSkillTemplateError("仅允许已登记应用或已授权目录")
            key = (target_type, target_id)
            if key in seen:
                raise PersonalSkillTemplateError("技能卡不能重复绑定同一目标")
            seen.add(key)
            result.append({
                "target_type": target_type, "target_id": target_id,
                "revision": self._target_revision(target_type, target_id),
            })
        return result

    def _workspace_bindings(self, workspace_ids: list[str]) -> list[dict[str, Any]]:
        if not isinstance(workspace_ids, list) or len(workspace_ids) > MAX_BOUND_WORKSPACES:
            raise PersonalSkillTemplateError("工作空间目标绑定数量超出上限")
        if any(not isinstance(item, str) for item in workspace_ids):
            raise PersonalSkillTemplateError("工作空间目标编号必须是文字")
        if len(set(workspace_ids)) != len(workspace_ids):
            raise PersonalSkillTemplateError("不能重复绑定同一工作空间")
        result = []
        for workspace_id in workspace_ids:
            if not isinstance(workspace_id, str) or not workspace_id or len(workspace_id) > 80:
                raise PersonalSkillTemplateError("工作空间目标编号无效")
            row = self.store.workspace(workspace_id)
            if row is None or not bool(row["enabled"]):
                raise PersonalSkillTemplateError("工作空间不存在或已停用；不能绑定该目标")
            result.append({
                "workspace_id": workspace_id,
                "version": int(row["version"]),
                "revision": self._workspace_revision(workspace_id),
            })
        return result

    def _normalize_workflow_template(self, definition_template: Mapping[str, Any]) -> dict[str, Any]:
        if (not isinstance(definition_template, Mapping)
                or set(definition_template) != {"on_failure", "steps"}
                or definition_template.get("on_failure") != "stop"
                or not isinstance(definition_template.get("steps"), (list, tuple))
                or not 2 <= len(definition_template["steps"]) <= 8):
            raise PersonalSkillTemplateError("工作流模板必须有 2 至 8 个步骤，并采用失败后停止")
        steps = [_step_shape(step) for step in definition_template["steps"]]
        if len({step["id"] for step in steps}) != len(steps):
            raise PersonalSkillTemplateError("工作流模板步骤标识必须唯一")
        return {"on_failure": "stop", "steps": steps}

    def _validate_workflow_template(self, template: Mapping[str, Any], bindings: list[dict[str, Any]]) -> None:
        needs_workspace = any("workspace_id" in step for step in template["steps"])
        if needs_workspace and not bindings:
            raise PersonalSkillTemplateError("工作流步骤需要先绑定一个或多个有效工作空间")
        if not needs_workspace and bindings:
            raise PersonalSkillTemplateError("此工作流没有工作空间参数；请移除多余绑定")
        selected = bindings[0]["workspace_id"] if bindings else None
        definition = self._resolve_workflow_definition(template, selected)
        try:
            validate_definition(definition, self.store)
        except WorkflowValidationError as exc:
            raise PersonalSkillTemplateError(f"工作流结构未通过原有校验：{exc}") from None

    def _resolve_workflow_definition(
        self, template: Mapping[str, Any], workspace_id: str | None,
    ) -> dict[str, Any]:
        steps = []
        for step in template["steps"]:
            resolved = dict(step)
            if "workspace_id" in resolved:
                if workspace_id is None:
                    raise PersonalSkillTemplateError("请选择工作空间目标后预览工作流")
                resolved["workspace_id"] = workspace_id
            steps.append(resolved)
        return {"on_failure": "stop", "steps": steps}

    def _workspace_choices_for_card(self, card: Mapping[str, Any]) -> list[WorkspaceTargetChoice]:
        result = []
        for binding in card["bindings"]:
            row = self.store.workspace(binding["workspace_id"])
            name = str(row["name"]) if row is not None else "工作空间已删除"
            available = False
            reason = ""
            revision = None
            try:
                revision = self._workspace_revision(binding["workspace_id"])
                if (row is None or not bool(row["enabled"])
                        or int(row["version"]) != binding["version"]
                        or revision != binding["revision"]):
                    raise PersonalSkillTemplateError("工作空间版本或底层授权已变化")
                available = True
            except Exception as exc:
                reason = self._target_error(exc, "工作空间已变化或不可用")
            result.append(WorkspaceTargetChoice(
                binding["workspace_id"], name,
                int(row["version"]) if row is not None else binding["version"],
                revision, available, reason,
            ))
        return result

    def _assert_workspace_items_current(
        self, items: list[Mapping[str, Any]], bindings: list[Mapping[str, Any]],
    ) -> None:
        if len(items) != len(bindings):
            raise PersonalSkillTemplateError("技能卡目标绑定结构已变化；拒绝生成")
        for item, binding in zip(items, bindings):
            revision = self._target_revision(str(item["target_type"]), int(item["target_id"]))
            if revision != binding["revision"]:
                raise PersonalSkillTemplateError("应用或目录授权已变化；旧预览失效，请重新编辑卡片")

    def _target_revision(self, target_type: str, target_id: int) -> str:
        try:
            if target_type == "application":
                self.tasks.permissions.check_application_launch("app.launch", target_id)
                return self._application_revision(target_id)
            if target_type == "directory":
                self.tasks.permissions.check_file_directory(
                    "filesystem.open_directory", target_id, "filesystem.open_directory",
                )
                return self._directory_revision(target_id)
            raise PersonalSkillTemplateError("目标类型不在工作空间模板白名单中")
        except PersonalSkillTemplateError:
            raise
        except Exception as exc:
            raise PersonalSkillTemplateError(
                self._target_error(exc, "目标授权或身份已变化；请在现有权限页面重新确认。")
            ) from None

    def _application_revision(self, target_id: int) -> str:
        row = self.store.get_application_target(target_id)
        grant = self.store.connection.execute(
            """SELECT enabled,updated_at_utc FROM permission_grants
               WHERE skill_id='app.launch' AND permission='application.launch' AND target_id=?""",
            (target_id,),
        ).fetchone()
        if row is None or grant is None or not bool(grant["enabled"]):
            raise PersonalSkillTemplateError("应用登记或启动授权已撤销")
        return _sha256_json({
            "id": target_id, "display_name": str(row["display_name"]),
            "canonical_path": str(row["canonical_path"]),
            "file_identity_json": str(row["file_identity_json"]),
            "enabled": bool(row["enabled"]), "updated_at_utc": str(row["updated_at_utc"]),
            "grant_enabled": bool(grant["enabled"]), "grant_updated_at_utc": str(grant["updated_at_utc"]),
        })

    def _directory_revision(self, target_id: int) -> str:
        row = self.store.get_file_directory(target_id)
        grants = self.store.connection.execute(
            """SELECT skill_id,permission,recursive,enabled,updated_at_utc
               FROM file_directory_grants WHERE directory_id=? ORDER BY skill_id,permission""",
            (target_id,),
        ).fetchall()
        if row is None:
            raise PersonalSkillTemplateError("授权目录已删除")
        return _sha256_json({
            "id": target_id, "display_path": str(row["display_path"]),
            "canonical_path": str(row["canonical_path"]),
            "identity_json": str(row["directory_identity_json"]),
            "enabled": bool(row["enabled"]), "updated_at_utc": str(row["updated_at_utc"]),
            "grants": [dict(grant) for grant in grants],
        })

    def _workspace_revision(self, workspace_id: str) -> str:
        row = self.store.workspace(workspace_id)
        if row is None or not bool(row["enabled"]):
            raise PersonalSkillTemplateError("工作空间不存在或已停用")
        items = self.store.workspace_items(workspace_id)
        if len(items) > MAX_WORKSPACE_ITEMS:
            raise PersonalSkillTemplateError("工作空间项目数量超过受支持上限")
        target_snapshots = []
        seen: set[tuple[str, int]] = set()
        for item in items:
            target_type = str(item["target_type"])
            target_id = int(item["target_id"])
            key = (target_type, target_id)
            if target_type not in {"application", "directory"} or key in seen:
                raise PersonalSkillTemplateError("工作空间目标结构无效或包含重复项")
            seen.add(key)
            revision = self._target_revision(target_type, target_id)
            target_snapshots.append({
                "target_type": target_type, "target_id": target_id, "revision": revision,
            })
        return _sha256_json({
            "workspace_id": workspace_id, "name": str(row["name"]),
            "version": int(row["version"]), "enabled": bool(row["enabled"]),
            "items": target_snapshots,
        })

    def _target_display(self, target_type: str, target_id: int) -> str:
        if target_type == "application":
            row = self.store.get_application_target(target_id)
            return f"应用：{row['display_name']}（ID {target_id}）" if row else f"应用目标已删除（ID {target_id}）"
        row = self.store.get_file_directory(target_id)
        display_path = str(row["display_path"]) if row else ""
        label = Path(display_path.replace("\\", "/")).name or "授权目录"
        return f"授权目录：{label}（ID {target_id}）"

    @staticmethod
    def _workflow_step_label(step: Mapping[str, Any]) -> str:
        labels = {
            "device_status": "读取已有设备状态",
            "diagnostic_summary": "生成只读健康诊断摘要",
            "execution_summary": "生成本工作流执行摘要",
            "workspace_check": "检查工作空间配置",
            "authorized_targets_check": "检查目标当前授权",
            "approval": f"等待用户审批：{step.get('prompt', '操作计划')}",
            "workspace_launch": "经原工作流审批请求启动工作空间",
            "notification": f"显示本地提醒：{step.get('title', '')}",
            "record_event": f"保存本地事件：{step.get('title', '')}",
        }
        return labels.get(str(step.get("type")), "未识别步骤")

    @staticmethod
    def _target_error(exc: Exception, fallback: str) -> str:
        if isinstance(exc, PersonalSkillTemplateError):
            return str(exc)
        if isinstance(exc, PermissionDenied):
            return "原有技能或目标授权无效；请在既有授权页面重新检查。"
        if isinstance(exc, WorkflowValidationError):
            return f"原工作流校验拒绝：{exc}"
        if isinstance(exc, (sqlite3.Error, OSError)):
            return fallback
        return fallback


def example_workflow_template() -> dict[str, Any]:
    """A ready-to-edit reviewed example; it is never saved or enabled implicitly."""
    return {
        "on_failure": "stop",
        "steps": [
            {"id": "device_status", "type": "device_status"},
            {"id": "diagnostic_summary", "type": "diagnostic_summary"},
        ],
    }


def example_workspace_approval_template() -> dict[str, Any]:
    """A reviewed placeholder example with an approval immediately before launch."""
    return {
        "on_failure": "stop",
        "steps": [
            {"id": "check_workspace", "type": "workspace_check",
             "workspace_id": WORKSPACE_TARGET_PARAMETER},
            {"id": "approve_launch", "type": "approval",
             "workspace_id": WORKSPACE_TARGET_PARAMETER, "prompt": "请检查启动计划并决定是否继续。"},
            {"id": "launch_workspace", "type": "workspace_launch",
             "workspace_id": WORKSPACE_TARGET_PARAMETER},
        ],
    }
