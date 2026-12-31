"""Isolated V2 adapter for V1 personal skill templates.

Workflow skills are restricted to two reviewed V1 templates. Confirming one
may create a disabled, unauthorized workflow configuration, but never runs it.
"""
from __future__ import annotations

import copy
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import stat
import tempfile
import threading
from contextlib import contextmanager
from typing import Any


MAX_CARDS = 100
MAX_TARGETS = 30
MAX_READBACK_WORKSPACES = 501
_REPARSE_POINT = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)


class SkillLabError(RuntimeError):
    """A user-safe lab error that contains no paths or database identities."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.public_message = message


@dataclass(frozen=True)
class _TargetRef:
    target_type: str
    target_id: int
    revision: str | None
    available: bool


@dataclass(frozen=True)
class _WorkspaceChoiceRef:
    workspace_id: str
    version: int
    revision: str | None
    available: bool


@dataclass(frozen=True)
class _PendingInvocation:
    token: str
    card_id: str
    card_version: int
    preview: Any
    output_name: str
    description: str
    items: tuple[tuple[str, int], ...]
    kind: str = "workspace"
    selected_workspace_id: str | None = None
    definition: dict[str, Any] | None = None
    template_digest: str = ""
    binding_snapshot: tuple[tuple[str, int, str], ...] = ()


@dataclass(frozen=True)
class _PendingWorkspaceSkillCall:
    token: str
    card_id: str
    card_version: int
    card_digest: str
    workspace_id: str
    workspace_version: int
    workspace_revision: str
    execution_token: str


@dataclass(frozen=True)
class _UnknownMaterialization:
    output_name: str
    description: str
    items: tuple[tuple[str, int], ...]
    before_workspace_ids: frozenset[str]
    before_workspace_digest: str
    before_counts: tuple[int, int, int, int]
    returned_workspace_id: str = ""


@dataclass(frozen=True)
class _UnknownWorkflowMaterialization:
    card_id: str
    card_version: int
    preview_id: str
    output_name: str
    description: str
    selected_workspace_id: str | None
    definition: dict[str, Any]
    template_digest: str
    binding_snapshot: tuple[tuple[str, int, str], ...]
    before_workflow_ids: frozenset[str]
    before_workflow_digest: str
    before_counts: tuple[int, int, int, int, int, int]
    returned_workflow_id: str = ""


class PersonalSkillLabAdapter:
    """Single-owner bridge to V1 template services inside one temporary root."""

    def __init__(self, service: Any, tasks: Any, isolated_root: Path,
                 database_path: Path, config_dir: Path, *,
                 workspace_execution: Any = None, workspace_coordinator: Any = None,
                 persistent_workspace_binding: bool = False):
        self._service = service
        self._tasks = tasks
        self._root = Path(isolated_root)
        self._database_path = Path(database_path)
        self._config_dir = Path(config_dir)
        self._workspace_execution = workspace_execution
        self._workspace_coordinator = workspace_coordinator
        self._persistent_workspace_binding = bool(persistent_workspace_binding)
        self._owner_thread = threading.get_ident()
        self._closed = False
        self._page_active = False
        self._card_token_to_ref: dict[str, tuple[str, int]] = {}
        self._card_ref_to_token: dict[tuple[str, int], str] = {}
        self._target_token_to_ref: dict[str, _TargetRef] = {}
        self._target_ref_to_token: dict[tuple[str, int, str | None, bool], str] = {}
        self._workspace_token_to_ref: dict[str, _WorkspaceChoiceRef] = {}
        self._workspace_ref_to_token: dict[tuple[str, int, str | None, bool], str] = {}
        self._cards: list[dict[str, object]] = []
        self._targets: list[dict[str, object]] = []
        self._workspace_choices: list[dict[str, object]] = []
        self._selected_token = ""
        self._status = "个人技能卡仅在隔离实验中可用。"
        self._state = "disabled"
        self._pending: _PendingInvocation | None = None
        self._pending_workspace_call: _PendingWorkspaceSkillCall | None = None
        self._active_execution = False
        self._unknown: _UnknownMaterialization | _UnknownWorkflowMaterialization | None = None
        self._workspace_bindings: dict[str, dict[str, object]] = {}
        self._assert_paths()
        self.refresh()

    @classmethod
    def create_isolated(cls, workspace_core: Any) -> "PersonalSkillLabAdapter":
        """Create only fixed, non-runnable targets and V1 services in the lab root."""
        root = Path(workspace_core.isolated_root)
        database_path = Path(workspace_core.isolated_database_path)
        tasks = workspace_core.tasks
        cls._validate_root_and_database(root, database_path)
        target_root = root / "synthetic-skill-targets"
        target_root.mkdir(exist_ok=False)
        app_path = target_root / "Synthetic Target Fixture.exe"
        app_path.write_bytes(b"Zhangdeng V2 synthetic marker; never executable.\n")
        directory_path = target_root / "Synthetic Authorized Folder"
        directory_path.mkdir()
        tasks.register_application(str(app_path))
        tasks.register_file_directory(
            str(directory_path), allow_search=False, allow_rename=False,
            allow_open_directory=True, recursive=False,
        )

        source = str(Path(__file__).resolve().parents[3] / "src")
        import sys
        if source not in sys.path:
            sys.path.insert(0, source)
        from super_brain.personal_skill_templates import PersonalSkillTemplateService

        config_dir = root / "app-data" / "personal-skills"
        cls._validate_config_location(root, database_path, config_dir)
        service = PersonalSkillTemplateService(tasks.store, tasks, config_dir)
        adapter = cls(service, tasks, root, database_path, config_dir)
        try:
            # A disabled, synthetic sample makes the first view useful without
            # granting invocation capability or importing a user template.
            if not service.list_cards():
                options, _truncated = service.workspace_target_options()
                first = next((row for row in options if row.available), None)
                if first is None:
                    raise SkillLabError("fixture_unavailable", "合成技能目标未能通过 V1 身份与权限检查；技能卡保持停用。")
                service.create_workspace_card(
                    "合成工作空间技能卡", "隔离示例；确认后只生成工作空间配置，不会启动目标。",
                    [(first.target_type, first.target_id)],
                )
                adapter.refresh()
                adapter._status = "已载入一张停用的合成技能卡；目标可用性由本地服务实时核验。"
            workspace_core.register_resource_closer(adapter.close)
            return adapter
        except BaseException:
            adapter.close()
            raise

    @classmethod
    def create_persistent(cls, workspace_core: Any, workspace_execution: Any,
                          workspace_coordinator: Any) -> "PersonalSkillLabAdapter":
        """Use the REALUSE04 V2 LocalStore and a separate V2 skill-template store."""
        root = Path(workspace_core.isolated_root)
        database_path = Path(workspace_core.isolated_database_path)
        tasks = workspace_core.tasks
        cls._validate_root_and_database(root, database_path)
        source = str(Path(__file__).resolve().parents[3] / "src")
        import sys
        if source not in sys.path:
            sys.path.insert(0, source)
        from super_brain.personal_skill_templates import PersonalSkillTemplateService

        config_dir = root / "app-data" / "personal-skills"
        cls._validate_config_location(root, database_path, config_dir)
        config_dir.mkdir(parents=True, exist_ok=True)
        cls._validate_config_location(root, database_path, config_dir)
        service = PersonalSkillTemplateService(tasks.store, tasks, config_dir)
        adapter = cls(
            service, tasks, root, database_path, config_dir,
            workspace_execution=workspace_execution,
            workspace_coordinator=workspace_coordinator,
            persistent_workspace_binding=True,
        )
        workspace_core.register_resource_closer(adapter.close)
        return adapter

    @staticmethod
    def _is_reparse(info: os.stat_result) -> bool:
        return bool(getattr(info, "st_file_attributes", 0) & _REPARSE_POINT)

    @classmethod
    def _validate_root_and_database(cls, root: Path, database_path: Path) -> None:
        try:
            root_info = os.lstat(root)
            root_real = root.resolve(strict=True)
            db_info = os.lstat(database_path)
            db_real = database_path.resolve(strict=True)
            if (not stat.S_ISDIR(root_info.st_mode) or cls._is_reparse(root_info)
                    or not stat.S_ISREG(db_info.st_mode) or cls._is_reparse(db_info)
                    or int(getattr(db_info, "st_nlink", 1)) != 1
                    or db_real.parent != root_real):
                raise SkillLabError("path_untrusted", "隔离数据库或临时目录身份无法核验；技能卡功能保持关闭。")
        except SkillLabError:
            raise
        except (OSError, ValueError):
            raise SkillLabError("path_untrusted", "隔离数据库或临时目录身份无法核验；技能卡功能保持关闭。") from None

    @classmethod
    def _validate_config_location(cls, root: Path, database_path: Path, config_dir: Path) -> None:
        cls._validate_root_and_database(root, database_path)
        root_real = root.resolve(strict=True)
        if Path(os.path.abspath(config_dir)) == Path(os.path.abspath(database_path)):
            raise SkillLabError("path_conflict", "技能卡配置与隔离数据库路径冲突；写入已阻止。")
        try:
            relative = config_dir.relative_to(root)
            if any(part in {"", ".", ".."} for part in relative.parts):
                raise ValueError
            cursor = root
            for part in relative.parts:
                cursor = cursor / part
                if os.path.lexists(cursor):
                    info = os.lstat(cursor)
                    if not stat.S_ISDIR(info.st_mode) or cls._is_reparse(info):
                        raise ValueError
                    cursor.resolve(strict=True).relative_to(root_real)
            for file_name, size_limit in (("personal-skill-templates.json", 1024 * 1024),
                                          ("personal-skill-bindings.json", 256 * 1024)):
                candidate = config_dir / file_name
                if os.path.lexists(candidate):
                    info = os.lstat(candidate)
                    if (not stat.S_ISREG(info.st_mode) or cls._is_reparse(info)
                            or int(getattr(info, "st_nlink", 1)) != 1 or info.st_size > size_limit):
                        raise ValueError
                    candidate.resolve(strict=True).relative_to(root_real)
        except (OSError, ValueError):
            raise SkillLabError("path_untrusted", "技能卡配置位置不属于本次隔离会话；写入已阻止。") from None

    def _assert_owner(self) -> None:
        if threading.get_ident() != self._owner_thread:
            raise SkillLabError("wrong_thread", "技能卡操作必须由当前界面会话处理。")
        if self._closed:
            raise SkillLabError("closed", "隔离技能会话已关闭。")
        self._validate_config_location(self._root, self._database_path, self._config_dir)

    def _assert_paths(self) -> None:
        self._validate_config_location(self._root, self._database_path, self._config_dir)

    @property
    def enabled(self) -> bool:
        return not self._closed

    @property
    def writable(self) -> bool:
        return not self._closed and self._state != "blocked" and self._unknown is None

    @property
    def cards(self) -> list[dict[str, object]]:
        return [dict(row) for row in self._cards]

    @property
    def favorite_targets(self) -> list[dict[str, object]]:
        """Internal stable-ID view used by FavoritesBridge; not a QML card DTO."""
        result: list[dict[str, object]] = []
        for row in self._cards:
            ref = self._card_token_to_ref.get(str(row.get("token", "")))
            if ref is None:
                continue
            card_id, version = ref
            result.append({
                "target_id": str(card_id), "name": str(row.get("name", "个人技能卡")),
                "version": int(version), "enabled": bool(row.get("enabled", False)),
                "available": bool(row.get("available", False)),
            })
        return result

    def select_by_stable_id(self, card_id: str) -> bool:
        expected = str(card_id)
        row = next((item for item in self.favorite_targets
                    if item["target_id"] == expected), None)
        if row is None or not row["available"]:
            self._status = "收藏技能卡已不存在或当前不可用；没有选择。"
            return False
        token = next((str(item["token"]) for item in self._cards
                      if self._card_token_to_ref.get(str(item.get("token", "")))
                      == (expected, int(row["version"]))), "")
        return bool(token and self.select_card(token))

    @property
    def target_choices(self) -> list[dict[str, object]]:
        return [dict(row) for row in self._targets]

    @property
    def workspace_choices(self) -> list[dict[str, object]]:
        return [dict(row) for row in self._workspace_choices]

    @property
    def persistent_workspace_binding(self) -> bool:
        return self._persistent_workspace_binding

    @property
    def workspace_execution_active(self) -> bool:
        return bool(self._active_execution and self._workspace_execution is not None)

    @property
    def status(self) -> str:
        if self.workspace_execution_active:
            return str(self._workspace_execution.status)
        return self._status

    @property
    def state(self) -> str:
        if self.workspace_execution_active:
            return str(self._workspace_execution.state)
        return self._state

    @property
    def selected_token(self) -> str:
        return self._selected_token

    @property
    def preview(self) -> dict[str, object]:
        if self._pending_workspace_call is not None:
            pending_call = self._pending_workspace_call
            card = self._service.get_card(pending_call.card_id) or {}
            return {
                "token": pending_call.token,
                "name": self._safe_text(card.get("name", "工作空间技能")),
                "version": pending_call.card_version,
                "workspaceVersion": pending_call.workspace_version,
                "kind": "workspace_execution",
                "targets": self._bound_workspace_target_labels(pending_call.workspace_id),
                "notice": "这是已保存工作空间的 V1 启动计划。再次确认后将逐项复核授权并尝试创建应用进程；技能卡启用不代替本次启动确认。",
            }
        if self._pending is None:
            return {}
        row = self._card_summary_by_ref(self._pending.card_id, self._pending.card_version)
        if self._pending.kind == "workflow":
            card = self._service.get_card(self._pending.card_id) or {}
            template_key = self._workflow_template_key(card)
            steps = self._workflow_step_summaries(card, template_key)
            return {
                "token": self._pending.token,
                "name": self._pending.output_name,
                "version": self._pending.card_version,
                "kind": "workflow",
                "steps": steps,
                "targets": [self._safe_workspace_label(self._pending.selected_workspace_id)]
                    if self._pending.selected_workspace_id else [],
                "notice": "确认后只生成停用、未经授权的隔离工作流配置；不会执行工作流步骤或创建运行记录，不启动工作空间、不消费授权。",
            }
        return {
            "token": self._pending.token,
            "name": self._pending.output_name,
            "version": self._pending.card_version,
            "targets": list(row.get("targets", [])) if row else [],
            "notice": "确认后只创建新的隔离工作空间配置；不会启动应用、打开目录或创建工作流。",
        }

    @property
    def unresolved(self) -> bool:
        return self._unknown is not None

    @property
    def close_prompt(self) -> str:
        if self._unknown is not None:
            return "配置生成结果仍未知；请在本页对原操作进行只读复核。未核清前不能关闭临时数据库。"
        if self._pending_workspace_call is not None:
            return "技能调用已生成 V1 启动计划，尚未确认或取消；请先完成本次明确选择。"
        if self._pending is not None:
            return "技能卡预览尚未结束；关闭前会先取消本次预览，不会生成配置。"
        return self._status

    @property
    def page_active(self) -> bool:
        return self._page_active

    def set_page_active(self, active: bool) -> bool:
        self._assert_owner()
        self._page_active = bool(active)
        if not self._page_active and self._pending is not None:
            return self.cancel_preview(self._pending.token)
        if not self._page_active and self._pending_workspace_call is not None:
            return False
        return True

    def refresh(self, select_token: str = "") -> bool:
        try:
            self._assert_owner()
            # Tokens are session-scoped references to the full card identity and
            # version. Keep the selected reference across an ordinary refresh,
            # but never carry it through a version or availability change.
            requested_ref = (
                self._card_token_to_ref.get(select_token)
                if select_token else self._card_token_to_ref.get(self._selected_token)
            )
            cards = self._service.list_cards()
            options, truncated = self._service.workspace_target_options()
            workspace_choices, workspaces_truncated = self._service.workspace_choices()
            bindings = self._read_workspace_bindings() if self._persistent_workspace_binding else {}
        except SkillLabError as exc:
            if exc.code in {"wrong_thread", "closed"}:
                raise
            self._state = "blocked"
            self._status = "技能卡配置或目标状态不可安全读取；原配置未覆盖，所有写入已阻止。"
            self._cards = []
            self._targets = []
            self._workspace_choices = []
            self._card_token_to_ref.clear()
            self._card_ref_to_token.clear()
            self._target_token_to_ref.clear()
            self._target_ref_to_token.clear()
            self._workspace_token_to_ref.clear()
            self._workspace_ref_to_token.clear()
            if self._pending is not None:
                self._service.discard_preview(self._pending.preview)
                self._pending = None
            return False
        except Exception:
            self._state = "blocked"
            self._status = "技能卡配置或目标状态不可读；原配置未覆盖，所有写入已阻止。"
            self._cards = []
            self._targets = []
            self._workspace_choices = []
            self._card_token_to_ref.clear()
            self._card_ref_to_token.clear()
            self._target_token_to_ref.clear()
            self._target_ref_to_token.clear()
            self._workspace_token_to_ref.clear()
            self._workspace_ref_to_token.clear()
            if self._pending is not None:
                self._service.discard_preview(self._pending.preview)
                self._pending = None
            return False

        self._state = "ready"
        self._workspace_bindings = bindings
        valid_card_refs = {(str(card["card_id"]), int(card["version"])) for card in cards}
        self._card_ref_to_token = {
            key: token for key, token in self._card_ref_to_token.items()
            if key in valid_card_refs
        }
        self._card_token_to_ref = {
            token: key for key, token in self._card_ref_to_token.items()
        }
        valid_target_refs = {
            (str(option.target_type), int(option.target_id), option.revision, bool(option.available))
            for option in options
        }
        self._target_ref_to_token = {
            key: token for key, token in self._target_ref_to_token.items()
            if key in valid_target_refs
        }
        self._target_token_to_ref = {
            token: _TargetRef(*key) for key, token in self._target_ref_to_token.items()
        }
        valid_workspace_refs = {
            (item.workspace_id, int(item.version), item.revision, bool(item.available))
            for item in workspace_choices
        }
        self._workspace_ref_to_token = {
            key: token for key, token in self._workspace_ref_to_token.items()
            if key in valid_workspace_refs
        }
        self._workspace_token_to_ref = {
            token: _WorkspaceChoiceRef(*key) for key, token in self._workspace_ref_to_token.items()
        }
        target_rows: list[dict[str, object]] = []
        for option in options:
            token = self._token_for_target(
                option.target_type, int(option.target_id), option.revision, bool(option.available),
            )
            reason = self._safe_text(option.reason) if option.reason else ""
            target_rows.append({
                "token": token, "label": self._safe_text(option.label),
                "displayLabel": self._safe_text(option.label) + " · 需 V1 权限 " + (
                    "app.launch" if option.target_type == "application"
                    else "filesystem.open_directory"
                ),
                "available": bool(option.available),
                "reason": reason,
                "kind": "应用" if option.target_type == "application" else "授权目录",
            })
        self._targets = target_rows

        workspace_rows: list[dict[str, object]] = []
        for choice in workspace_choices:
            token = self._token_for_workspace(
                choice.workspace_id, int(choice.version), choice.revision, bool(choice.available),
            )
            workspace_rows.append({
                "token": token,
                "workspaceName": self._safe_text(choice.name),
                "version": int(choice.version),
                "available": bool(choice.available),
                "reason": self._safe_text(choice.reason) if choice.reason else "",
                "label": f"{self._safe_text(choice.name)} · v{int(choice.version)} · "
                         f"{'可用' if choice.available else '不可用'}",
            })
        self._workspace_choices = workspace_rows

        rows: list[dict[str, object]] = []
        selected = ""
        selected_fallback = ""
        for card in cards:
            card_id = str(card["card_id"])
            version = int(card["version"])
            token = self._token_for_card(card_id, version)
            status = self._service.card_status(card)
            available = bool(status.get("available"))
            if card.get("kind") == "workspace":
                binding_row = bindings.get(card_id)
                binding_available = True
                binding_label = ""
                binding_reason = ""
                if self._persistent_workspace_binding:
                    binding_available, binding_label, binding_reason = self._verify_card_workspace_binding(
                        card, binding_row, workspace_choices,
                    )
                    available = available and binding_available
                targets = [
                    self._safe_target_label(str(item.get("target_type", "")), int(item.get("target_id", 0)))
                    for item in card["template"]["items"]
                ]
                row = {
                    "token": token, "name": self._safe_text(card["name"]),
                    "description": self._safe_text(card["description"]),
                    "kind": "工作空间型", "typeKey": "workspace", "templateKey": "workspace",
                    "enabled": bool(card["enabled"]), "available": available,
                    "reason": self._safe_text(status.get("reason", "")) if not available else "",
                    "binding": binding_label,
                    "targets": targets, "steps": [], "version": version,
                    "updatedAt": str(card.get("updated_at_utc", "")),
                }
                if not binding_available and binding_reason:
                    row["reason"] = self._safe_text(binding_reason)
            elif card.get("kind") == "workflow":
                template_key = self._workflow_template_key(card)
                targets = [
                    self._safe_workspace_label(str(binding.get("workspace_id", "")))
                    for binding in card.get("bindings", [])
                ]
                step_rows = self._workflow_step_summaries(card, template_key)
                if template_key is None:
                    available = False
                row = {
                    "token": token, "name": self._safe_text(card["name"]),
                    "description": self._safe_text(card["description"]),
                    "kind": ("设备信息整理" if template_key == "device_info" else
                             "工作空间审批" if template_key == "workspace_approval" else
                             "结构化工作流模板" if template_key == "custom" else "工作流型（不支持）"),
                    "typeKey": "workflow", "templateKey": template_key or "unsupported",
                    "enabled": bool(card["enabled"]), "available": available,
                    "reason": self._safe_text(status.get("reason", "")) if not available else "",
                    "targets": targets, "steps": step_rows, "version": version,
                    "approvalPrompt": self._workflow_approval_prompt(card, template_key),
                    "requiresWorkspace": self._workflow_steps_require_workspace(
                        card["template"]["definition"]["steps"]
                    ) if template_key else False,
                    "updatedAt": str(card.get("updated_at_utc", "")),
                }
            else:
                continue
            rows.append(row)
            if not selected_fallback and available:
                selected_fallback = token
            if (card_id, version) == requested_ref and available:
                selected = token
        self._cards = rows
        self._selected_token = selected or selected_fallback or (str(rows[0]["token"]) if rows else "")
        self._status = (
            "合成目标清单已按 V1 上限截取；未显示目标不能用于本次卡片。"
            if truncated or workspaces_truncated else "技能卡与目标状态已从当前隔离会话重新读取。"
        )
        if self._persistent_workspace_binding:
            self._status = "技能卡从持久化 V2 配置与当前 V1 数据库重新读取；调用前仍需核验工作空间、应用身份和授权。"
        if self._unknown is not None:
            self._state = "unknown"
            self._status = "生成结果仍未知；本次刷新只读，不解除原操作锁。请核验原操作。"
        if self._pending is not None:
            try:
                current_card = self._service.get_card(self._pending.card_id)
                valid = bool(
                    current_card is not None
                    and int(current_card.get("version", -1)) == self._pending.card_version
                    and bool(current_card.get("enabled"))
                    and current_card.get("kind") == self._pending.kind
                    and self._service.card_status(current_card).get("available")
                    and (self._template_digest(current_card["template"]) == self._pending.template_digest
                         if self._pending.kind == "workflow" else
                         tuple((str(item["target_type"]), int(item["target_id"]))
                               for item in current_card["template"]["items"]) == self._pending.items)
                )
            except Exception:
                valid = False
            if not valid:
                self._service.discard_preview(self._pending.preview)
                self._pending = None
                self._status = "技能卡、目标或权限状态无法复核；旧预览已失效。"
        if self._pending_workspace_call is not None:
            if not self._workspace_skill_call_is_current(self._pending_workspace_call):
                self._pending_workspace_call = None
                self._status = "技能卡、绑定工作空间或授权状态发生变化；旧启动确认已失效。"
        return True

    def begin_edit(self, token: str) -> dict[str, object]:
        self._assert_mutable()
        card, _card_id = self._resolve_card(token)
        if card.get("kind") == "workflow":
            key = self._workflow_template_key(card)
            if key is None:
                raise SkillLabError("template_unsupported", "此工作流不符合 V1 结构化步骤合同，不能在 V2 编辑或调用。")
            workspace_tokens = []
            for binding in card.get("bindings", []):
                workspace_tokens.append(self._token_for_workspace_binding(binding))
            return {
                "token": token, "name": str(card["name"]),
                "description": str(card["description"]), "templateKey": key,
                "approvalPrompt": self._workflow_approval_prompt(card, key),
                "workspaceTokens": workspace_tokens, "targets": [],
                "workflowSteps": copy.deepcopy(card["template"]["definition"]["steps"]),
            }
        if card.get("kind") != "workspace":
            raise SkillLabError("kind_blocked", "当前技能卡类型不可编辑。")
        selected_targets = []
        for item in card["template"]["items"]:
            ref = (str(item["target_type"]), int(item["target_id"]))
            existing = self._target_ref_token(ref[0], ref[1])
            if not existing:
                # A missing target remains removable, but cannot be re-saved as
                # if it were still authorized.
                existing = self._token_for_target(ref[0], ref[1], None, False)
            selected_targets.append(existing)
        return {
            "token": token, "name": str(card["name"]), "templateKey": "workspace",
            "description": str(card["description"]), "targets": selected_targets,
            "workspaceToken": self._binding_token_for_card(card_id=str(card["card_id"])),
        }

    def create_workflow_card(self, template_key: str, name: str, description: str,
                             approval_prompt: str = "", workspace_tokens: list[str] | None = None) -> bool:
        self._assert_mutable()
        try:
            template = self._fixed_workflow_template(template_key, approval_prompt)
            return self.create_structured_workflow_card(
                name, description, template["steps"], workspace_tokens or [],
                fixed_template_key=template_key,
            )
        except Exception as exc:
            self._status = self._error_message(exc, "工作流技能卡未能保存；原配置保持不变。")
            self._state = "error"
            return False

    def create_structured_workflow_card(self, name: str, description: str,
                                        steps: list[dict[str, Any]],
                                        workspace_tokens: list[str] | None = None,
                                        *, fixed_template_key: str = "custom") -> bool:
        """Create a closed V1 workflow template from structured fields only."""
        self._assert_mutable()
        try:
            template = self._normalize_skill_workflow_template(steps)
            workspace_ids = self._resolve_workspace_tokens(
                workspace_tokens or [], required=self._workflow_steps_require_workspace(template["steps"]),
            )
            self._validate_skill_workflow_template(template, workspace_ids)
            created = self._service.create_workflow_card(
                name, description, template, workspace_ids,
            )
            selected = self._token_for_card(str(created["card_id"]), int(created["version"]))
            label = "固定" if fixed_template_key in {"device_info", "workspace_approval"} else "结构化"
            self._status = f"{label}工作流技能卡已保存为停用版本；没有执行任何步骤。"
            self.refresh(selected)
            return True
        except Exception as exc:
            self._status = self._error_message(exc, "工作流技能卡未能保存；原配置保持不变。")
            self._state = "error"
            return False

    def update_workflow_card(self, token: str, template_key: str, name: str, description: str,
                             approval_prompt: str = "", workspace_tokens: list[str] | None = None) -> bool:
        self._assert_mutable()
        try:
            card, card_id = self._resolve_card(token)
            if card.get("kind") != "workflow" or self._workflow_template_key(card) != template_key:
                raise SkillLabError("template_changed", "技能卡模板类型或版本已变化；请刷新后重新编辑。")
            template = self._fixed_workflow_template(template_key, approval_prompt)
            workspace_ids = self._resolve_workspace_tokens(
                workspace_tokens or [], required=template_key == "workspace_approval",
            )
            bindings = [{"workspace_id": workspace_id} for workspace_id in workspace_ids]
            updated = self._service.update_card(
                card_id, int(card["version"]), name, description,
                {"definition": template}, bindings,
            )
            self._invalidate_pending(card_id)
            selected = self._token_for_card(card_id, int(updated["version"]))
            self._status = "工作流技能卡已保存为新版本；旧预览已失效，没有执行步骤。"
            self.refresh(selected)
            return True
        except Exception as exc:
            self.refresh(token)
            self._state = "conflict" if "版本" in str(exc) or "变化" in str(exc) else "error"
            self._status = self._error_message(exc, "工作流技能卡未能保存；请重新读取当前版本。")
            return False

    def update_structured_workflow_card(self, token: str, name: str, description: str,
                                        steps: list[dict[str, Any]],
                                        workspace_tokens: list[str] | None = None) -> bool:
        self._assert_mutable()
        try:
            card, card_id = self._resolve_card(token)
            if card.get("kind") != "workflow":
                raise SkillLabError("kind_blocked", "当前技能卡不是工作流模板。")
            template = self._normalize_skill_workflow_template(steps)
            workspace_ids = self._resolve_workspace_tokens(
                workspace_tokens or [], required=self._workflow_steps_require_workspace(template["steps"]),
            )
            self._validate_skill_workflow_template(template, workspace_ids)
            bindings = [{"workspace_id": workspace_id} for workspace_id in workspace_ids]
            updated = self._service.update_card(
                card_id, int(card["version"]), name, description,
                {"definition": template}, bindings,
            )
            self._invalidate_pending(card_id)
            selected = self._token_for_card(card_id, int(updated["version"]))
            self._status = "工作流技能卡已保存为新停用版本；旧预览失效，没有执行步骤。"
            self.refresh(selected)
            return True
        except Exception as exc:
            self.refresh(token)
            self._state = "conflict" if "版本" in str(exc) or "变化" in str(exc) else "error"
            self._status = self._error_message(exc, "工作流技能卡未能保存；请重新读取当前版本。")
            return False

    @staticmethod
    def _workflow_steps_require_workspace(steps: list[dict[str, Any]]) -> bool:
        return any("workspace_id" in step for step in steps)

    def _normalize_skill_workflow_template(self, steps: list[dict[str, Any]]) -> dict[str, Any]:
        if not isinstance(steps, list):
            raise SkillLabError("template_invalid", "步骤必须通过受限字段编辑器提交。")
        from super_brain.personal_skill_templates import PersonalSkillTemplateError
        try:
            return self._service._normalize_workflow_template({"on_failure": "stop", "steps": steps})
        except PersonalSkillTemplateError as exc:
            raise SkillLabError("template_invalid", str(exc)) from None

    def _validate_skill_workflow_template(self, template: dict[str, Any], workspace_ids: list[str]) -> None:
        from super_brain.personal_skill_templates import PersonalSkillTemplateError
        bindings = [{"workspace_id": item} for item in workspace_ids]
        try:
            self._service._validate_workflow_template(template, bindings)
        except PersonalSkillTemplateError as exc:
            raise SkillLabError("template_invalid", str(exc)) from None

    def _fixed_workflow_template(self, template_key: str, approval_prompt: str) -> dict[str, Any]:
        from super_brain.personal_skill_templates import (
            example_workflow_template, example_workspace_approval_template,
        )
        if template_key == "device_info":
            if approval_prompt:
                raise SkillLabError("template_field", "设备信息整理模板不接受可编辑步骤或审批字段。")
            definition = example_workflow_template()
            expected = [("device_status", "device_status"),
                        ("diagnostic_summary", "diagnostic_summary")]
        elif template_key == "workspace_approval":
            definition = example_workspace_approval_template()
            prompt = str(approval_prompt).strip()
            if not prompt or len(prompt) > 300 or "\x00" in prompt:
                raise SkillLabError("prompt_invalid", "审批提示须填写且不得超过 300 个字符。")
            definition["steps"][1]["prompt"] = prompt
            expected = [("check_workspace", "workspace_check"),
                        ("approve_launch", "approval"),
                        ("launch_workspace", "workspace_launch")]
        else:
            raise SkillLabError("template_invalid", "仅支持本批审核过的两种固定工作流模板。")
        actual = [(str(step.get("id")), str(step.get("type"))) for step in definition["steps"]]
        if definition.get("on_failure") != "stop" or actual != expected:
            raise SkillLabError("template_invalid", "V1 固定模板结构与审核定义不一致；写入已阻止。")
        return definition

    def _resolve_workspace_tokens(self, tokens: list[str], *, required: bool) -> list[str]:
        if not isinstance(tokens, list) or len(tokens) > MAX_TARGETS:
            raise SkillLabError("workspace_count", "绑定工作空间数量超出 V1 上限。")
        if required and not tokens:
            raise SkillLabError("workspace_missing", "工作空间审批模板至少绑定一个当前可用的隔离工作空间。")
        if not required and tokens:
            raise SkillLabError("workspace_unexpected", "设备信息整理模板不接受工作空间绑定。")
        workspace_ids: list[str] = []
        refs: list[_WorkspaceChoiceRef] = []
        for token in tokens:
            ref = self._workspace_token_to_ref.get(str(token))
            if ref is None or not ref.available or not ref.revision:
                raise SkillLabError("workspace_stale", "工作空间已不可用或选择已过期；请刷新后重新选择。")
            refs.append(ref)
            workspace_ids.append(ref.workspace_id)
        if len(set(workspace_ids)) != len(workspace_ids):
            raise SkillLabError("workspace_duplicate", "同一工作空间不能重复绑定。")
        current, truncated = self._service.workspace_choices()
        if truncated:
            raise SkillLabError("workspace_truncated", "工作空间清单超出可核验范围；写入已阻止。")
        current_by_id = {item.workspace_id: item for item in current}
        for ref in refs:
            choice = current_by_id.get(ref.workspace_id)
            if (choice is None or not choice.available or int(choice.version) != ref.version
                    or choice.revision != ref.revision):
                raise SkillLabError("workspace_stale", "工作空间版本、目标身份或权限已变化；请重新读取。")
        return workspace_ids

    def _workflow_template_key(self, card: dict[str, Any]) -> str | None:
        if card.get("kind") != "workflow":
            return None
        definition = card.get("template", {}).get("definition")
        if not isinstance(definition, dict) or definition.get("on_failure") != "stop":
            return None
        steps = definition.get("steps")
        if not isinstance(steps, list):
            return None
        signature = [(str(step.get("id")), str(step.get("type"))) for step in steps
                     if isinstance(step, dict)]
        if len(signature) != len(steps):
            return None
        if signature == [("device_status", "device_status"),
                         ("diagnostic_summary", "diagnostic_summary")]:
            return "device_info" if not card.get("bindings") else None
        if signature == [("check_workspace", "workspace_check"),
                         ("approve_launch", "approval"),
                         ("launch_workspace", "workspace_launch")]:
            if (any(set(step) != {"id", "type", "workspace_id"} for step in (steps[0], steps[2]))
                    or set(steps[1]) != {"id", "type", "workspace_id", "prompt"}
                    or any(step.get("workspace_id") != "$workspace_target" for step in steps)
                    or not card.get("bindings")):
                return None
            prompt = steps[1].get("prompt")
            if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 300:
                return None
            return "workspace_approval"
        bindings = card.get("bindings", [])
        try:
            template = self._normalize_skill_workflow_template(steps)
            workspace_ids = [str(item.get("workspace_id", "")) for item in bindings]
            self._validate_skill_workflow_template(template, workspace_ids)
            return "custom"
        except Exception:
            return None

    def _workflow_approval_prompt(self, card: dict[str, Any], template_key: str | None) -> str:
        if template_key != "workspace_approval":
            return ""
        return self._safe_text(card["template"]["definition"]["steps"][1].get("prompt", ""))

    @staticmethod
    def _workflow_steps_require_workspace(steps: list[dict[str, Any]]) -> bool:
        return any(isinstance(step, dict) and "workspace_id" in step for step in steps)

    def _workflow_step_summaries(self, card: dict[str, Any], template_key: str | None) -> list[str]:
        if template_key == "device_info":
            return ["读取已有设备状态（本批不运行）", "生成只读诊断摘要（本批不运行）"]
        if template_key == "workspace_approval":
            prompt = self._workflow_approval_prompt(card, template_key)
            return ["检查工作空间配置", "等待人工审批：" + prompt, "保存工作空间启动步骤定义（不执行）"]
        if template_key == "custom":
            labels = {
                "device_status": "设备状态摘要", "diagnostic_summary": "本地诊断摘要",
                "execution_summary": "执行记录摘要", "notification": "本地提醒记录",
                "record_event": "本地事件记录", "workspace_check": "检查工作空间",
                "authorized_targets_check": "检查目标授权", "approval": "等待人工审批",
                "workspace_launch": "保存工作空间启动步骤定义（不自动执行）",
            }
            return [labels.get(str(step.get("type", "")), "不符合 V1 合同的步骤")
                    for step in card["template"]["definition"]["steps"]]
        return ["包含不符合 V1 合同的步骤；调用已阻止"]

    def _token_for_workspace(self, workspace_id: str, version: int,
                             revision: str | None, available: bool) -> str:
        key = (str(workspace_id), int(version), revision, bool(available))
        if key not in self._workspace_ref_to_token:
            token = secrets.token_urlsafe(24)
            self._workspace_ref_to_token[key] = token
            self._workspace_token_to_ref[token] = _WorkspaceChoiceRef(*key)
        return self._workspace_ref_to_token[key]

    def _token_for_workspace_binding(self, binding: dict[str, Any]) -> str:
        current = next((row for row in self._workspace_choices
                        if self._workspace_token_to_ref.get(str(row["token"]))
                        and self._workspace_token_to_ref[str(row["token"])].workspace_id
                        == str(binding.get("workspace_id"))), None)
        if current is not None:
            return str(current["token"])
        return self._token_for_workspace(str(binding.get("workspace_id", "")),
                                         int(binding.get("version", 0)), None, False)

    def _safe_workspace_label(self, workspace_id: str) -> str:
        ref = next((ref for ref in self._workspace_token_to_ref.values()
                    if ref.workspace_id == workspace_id), None)
        row = next((row for row in self._workspace_choices
                    if ref and str(row["token"]) == self._workspace_ref_to_token.get(
                        (ref.workspace_id, ref.version, ref.revision, ref.available))), None)
        return str(row["label"]) if row else "工作空间不可用；需重新核验"

    @staticmethod
    def _template_digest(template: Any) -> str:
        raw = json.dumps(template, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    @staticmethod
    def _workspace_items_digest(items: Any) -> str:
        normalized = []
        for item in items:
            if hasattr(item, "target_type"):
                normalized.append((str(item.target_type), int(item.target_id)))
            elif isinstance(item, (tuple, list)) and len(item) == 2:
                normalized.append((str(item[0]), int(item[1])))
            elif (callable(getattr(item, "keys", None))
                  and {"target_type", "target_id"} <= set(item.keys())):
                # LocalStore.workspace_items() returns sqlite3.Row objects;
                # treat them by explicit column names, never by column order.
                normalized.append((str(item["target_type"]), int(item["target_id"])))
            else:
                if not isinstance(item, dict) or not {"target_type", "target_id"} <= set(item):
                    raise ValueError("workspace target identity is malformed")
                normalized.append((str(item["target_type"]), int(item["target_id"])))
        raw = json.dumps(normalized, separators=(",", ":"), ensure_ascii=True)
        return hashlib.sha256(raw.encode("ascii")).hexdigest()

    def _binding_file(self) -> Path:
        return self._config_dir / "personal-skill-bindings.json"

    @staticmethod
    def _unique_json_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate JSON key")
            result[key] = value
        return result

    def _read_workspace_bindings(self) -> dict[str, dict[str, object]]:
        """Read a bounded V2-only sidecar; corrupt metadata blocks rather than repairs itself."""
        path = self._binding_file()
        self._validate_config_location(self._root, self._database_path, self._config_dir)
        if not os.path.lexists(path):
            return {}
        try:
            info = os.lstat(path)
            if (not stat.S_ISREG(info.st_mode) or self._is_reparse(info)
                    or int(getattr(info, "st_nlink", 1)) != 1 or info.st_size > 256 * 1024):
                raise ValueError
            raw = path.read_bytes()
            document = json.loads(raw.decode("utf-8"), object_pairs_hook=self._unique_json_object)
            if (not isinstance(document, dict) or set(document) != {"schema_version", "bindings"}
                    or document.get("schema_version") != 1 or not isinstance(document.get("bindings"), list)
                    or len(document["bindings"]) > MAX_CARDS):
                raise ValueError
            result: dict[str, dict[str, object]] = {}
            for row in document["bindings"]:
                if not isinstance(row, dict) or set(row) != {
                    "card_id", "card_version", "workspace_id", "workspace_version",
                    "workspace_revision", "target_digest",
                }:
                    raise ValueError
                card_id = str(row["card_id"])
                workspace_id = str(row["workspace_id"])
                if (not re.fullmatch(r"[0-9a-f]{32}", card_id)
                        or not re.fullmatch(r"[0-9a-f-]{32,36}", workspace_id)
                        or type(row["card_version"]) is not int or int(row["card_version"]) < 1
                        or type(row["workspace_version"]) is not int or int(row["workspace_version"]) < 1
                        or not re.fullmatch(r"[0-9a-f]{64}", str(row["workspace_revision"]))
                        or not re.fullmatch(r"[0-9a-f]{64}", str(row["target_digest"]))
                        or card_id in result):
                    raise ValueError
                result[card_id] = dict(row)
            return result
        except (OSError, UnicodeError, json.JSONDecodeError, TypeError, ValueError):
            raise SkillLabError("binding_store_invalid", "技能卡工作空间绑定记录无法安全读取；配置保持原样且写入已阻止。") from None

    def _write_workspace_bindings(self, rows: dict[str, dict[str, object]]) -> None:
        if not self._persistent_workspace_binding:
            raise SkillLabError("binding_mode", "当前技能卡模式不支持持久化工作空间绑定。")
        if len(rows) > MAX_CARDS:
            raise SkillLabError("binding_limit", "技能卡绑定记录超过安全上限；写入已阻止。")
        safe_rows = []
        for card_id, row in sorted(rows.items()):
            expected = {"card_id", "card_version", "workspace_id", "workspace_version",
                        "workspace_revision", "target_digest"}
            if (not isinstance(row, dict) or set(row) != expected
                    or not re.fullmatch(r"[0-9a-f]{32}", card_id)
                    or row.get("card_id") != card_id
                    or type(row.get("card_version")) is not int or int(row["card_version"]) < 1
                    or not re.fullmatch(r"[0-9a-f-]{32,36}", str(row.get("workspace_id", "")))
                    or type(row.get("workspace_version")) is not int or int(row["workspace_version"]) < 1
                    or not re.fullmatch(r"[0-9a-f]{64}", str(row.get("workspace_revision", "")))
                    or not re.fullmatch(r"[0-9a-f]{64}", str(row.get("target_digest", "")))):
                raise SkillLabError("binding_invalid", "技能卡绑定字段不符合 V2 白名单；写入已阻止。")
            # Reuse the same strict parser contract before any file replacement.
            safe_rows.append(dict(row))
        payload = json.dumps(
            {"schema_version": 1, "bindings": safe_rows},
            ensure_ascii=False, sort_keys=True, separators=(",", ":"),
        ).encode("utf-8")
        if len(payload) > 256 * 1024:
            raise SkillLabError("binding_limit", "技能卡绑定记录超过文件大小上限；写入已阻止。")
        self._validate_config_location(self._root, self._database_path, self._config_dir)
        path = self._binding_file()
        temp_name = ""
        try:
            with tempfile.NamedTemporaryFile(
                    mode="wb", prefix=".skill-bindings-", suffix=".tmp",
                    dir=self._config_dir, delete=False) as stream:
                temp_name = stream.name
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
            temp_path = Path(temp_name)
            info = os.lstat(temp_path)
            if (not stat.S_ISREG(info.st_mode) or self._is_reparse(info)
                    or int(getattr(info, "st_nlink", 1)) != 1):
                raise OSError("temporary binding file identity is invalid")
            self._validate_config_location(self._root, self._database_path, self._config_dir)
            os.replace(temp_path, path)
            self._validate_config_location(self._root, self._database_path, self._config_dir)
        except Exception:
            if temp_name:
                try:
                    Path(temp_name).unlink(missing_ok=True)
                except OSError:
                    pass
            raise SkillLabError("binding_write", "技能卡绑定记录未能安全保存；调用保持不可用，请刷新复核。") from None

    def _binding_for_workspace(self, card_id: str, card_version: int, ref: _WorkspaceChoiceRef,
                               items: Any) -> dict[str, object]:
        if not ref.available or not ref.revision:
            raise SkillLabError("workspace_unavailable", "所选工作空间当前不可用或版本未知；技能卡未保存。")
        return {
            "card_id": card_id,
            "card_version": int(card_version),
            "workspace_id": ref.workspace_id,
            "workspace_version": int(ref.version),
            "workspace_revision": str(ref.revision),
            "target_digest": self._workspace_items_digest(items),
        }

    def _resolve_saved_workspace(self, token: str) -> tuple[_WorkspaceChoiceRef, Any]:
        ref = self._workspace_token_to_ref.get(str(token or ""))
        if ref is None or not ref.available or not ref.revision:
            raise SkillLabError("workspace_selection", "请选择一个当前已保存且可用的工作空间。")
        choices, truncated = self._service.workspace_choices()
        choice = next((item for item in choices if item.workspace_id == ref.workspace_id), None)
        snapshot = self._tasks.store.workspace(ref.workspace_id)
        if (truncated or choice is None or not choice.available or int(choice.version) != ref.version
                or choice.revision != ref.revision or snapshot is None or not bool(snapshot["enabled"])
                or int(snapshot["version"]) != ref.version):
            raise SkillLabError("workspace_stale", "工作空间版本、目标身份或权限已变化；请刷新后重试。")
        saved = self._tasks.store.workspace_items(ref.workspace_id)
        if (not saved or len(saved) > MAX_TARGETS
                or any(str(item["target_type"]) != "application" for item in saved)):
            raise SkillLabError("workspace_targets", "本批技能调用只支持含已登记应用的工作空间；未执行操作。")
        return ref, saved

    def _target_tokens_for_saved_items(self, saved_items: Any) -> list[str]:
        tokens: list[str] = []
        for item in saved_items:
            target_type, target_id = str(item["target_type"]), int(item["target_id"])
            token = self._target_ref_token(target_type, target_id)
            reference = self._target_token_to_ref.get(token)
            if not token or reference is None or not reference.available:
                raise SkillLabError("target_unavailable", "工作空间中的应用身份或独立授权不可用；保存被阻止。")
            tokens.append(token)
        return tokens

    def _verify_card_workspace_binding(self, card: dict[str, Any], binding: Any,
                                       workspace_choices: Any) -> tuple[bool, str, str]:
        if not self._persistent_workspace_binding:
            return True, "", ""
        if not isinstance(binding, dict):
            return False, "未绑定真实工作空间", "尚未绑定真实已保存工作空间；请编辑并选择工作空间。"
        workspace_id = str(binding.get("workspace_id", ""))
        choice = next((item for item in workspace_choices if item.workspace_id == workspace_id), None)
        saved = self._tasks.store.workspace_items(workspace_id) if choice is not None else None
        current_digest = self._workspace_items_digest(saved) if saved is not None else ""
        valid = bool(
            choice is not None and choice.available
            and int(binding.get("card_version", -1)) == int(card["version"])
            and int(binding.get("workspace_version", -1)) == int(choice.version)
            and str(binding.get("workspace_revision", "")) == str(choice.revision or "")
            and str(binding.get("target_digest", "")) == current_digest
            and tuple((str(x["target_type"]), int(x["target_id"])) for x in saved or [])
                == tuple((str(x["target_type"]), int(x["target_id"]))
                         for x in card["template"]["items"])
        )
        label = self._safe_workspace_label(workspace_id) if choice is not None else "绑定工作空间不可用"
        reason = "" if valid else "绑定工作空间版本、目标顺序、应用身份或权限已变化；请重新绑定。"
        return valid, label, reason

    def _bound_workspace_target_labels(self, workspace_id: str) -> list[str]:
        saved = self._tasks.store.workspace_items(workspace_id) or []
        return [self._safe_target_label(str(item["target_type"]), int(item["target_id"])) for item in saved]

    def _binding_token_for_card(self, card_id: str) -> str:
        binding = self._workspace_bindings.get(card_id)
        if not binding:
            return ""
        ref = next((ref for ref in self._workspace_token_to_ref.values()
                    if ref.workspace_id == str(binding.get("workspace_id"))), None)
        if ref is None:
            return ""
        return self._workspace_ref_to_token.get(
            (ref.workspace_id, ref.version, ref.revision, ref.available), "",
        )

    def _prepare_workspace_skill_call(self, token: str) -> dict[str, object]:
        if (self._workspace_execution is None or self._workspace_coordinator is None
                or not self._persistent_workspace_binding):
            raise SkillLabError("execution_unavailable", "工作空间技能调用服务未接入；没有生成计划。")
        card, card_id = self._resolve_card(token)
        if card.get("kind") != "workspace" or not bool(card.get("enabled")):
            raise SkillLabError("skill_disabled", "仅启用的工作空间型技能卡可以调用。")
        if not self._service.card_status(card).get("available"):
            raise SkillLabError("targets_unavailable", "技能卡的 V1 目标权限或身份不可用；没有生成计划。")
        binding = self._workspace_bindings.get(card_id)
        choices, truncated = self._service.workspace_choices()
        available, _label, reason = self._verify_card_workspace_binding(card, binding, choices)
        if truncated or not available or binding is None:
            raise SkillLabError("workspace_binding", reason or "技能卡没有可核验的已保存工作空间绑定。")
        if self._pending_workspace_call is not None or self._workspace_execution.navigation_blocked:
            raise SkillLabError("execution_pending", "已有启动计划或执行需要先完成、取消或核验。")
        workspace_id = str(binding["workspace_id"])
        # Revalidate the exact saved object before selecting it through the same
        # coordinator used by workspace-list and Ctrl+K routes.
        ref_token = self._binding_token_for_card(card_id)
        ref = self._workspace_token_to_ref.get(ref_token)
        if (ref is None or not ref.available or ref.workspace_id != workspace_id
                or int(ref.version) != int(binding["workspace_version"])
                or str(ref.revision) != str(binding["workspace_revision"])):
            raise SkillLabError("workspace_stale", "绑定工作空间版本或底层应用身份已变化；没有生成计划。")
        if not self._workspace_coordinator.select_workspace(workspace_id):
            raise SkillLabError("workspace_guard", "当前工作空间草稿或计划保护阻止切换；请先处理后重试。")
        if not self._workspace_execution.prepare_preview():
            raise SkillLabError("preview_blocked", str(self._workspace_execution.status))
        execution_token = self._workspace_execution.issue_confirmation()
        if not execution_token:
            raise SkillLabError("confirmation_blocked", str(self._workspace_execution.status))
        # Capture the exact card, target definition and workspace revision. The
        # V1 execution adapter independently captures app identity and grants.
        pending = _PendingWorkspaceSkillCall(
            secrets.token_urlsafe(24), card_id, int(card["version"]),
            self._template_digest(card["template"]), workspace_id,
            int(binding["workspace_version"]), str(binding["workspace_revision"]),
            execution_token,
        )
        self._pending_workspace_call = pending
        self._selected_token = token
        self._active_execution = True
        self._status = "V1 已生成工作空间启动预览；应用未启动。请再次明确确认，或取消并核验计划。"
        return dict(self.preview)

    def _cancel_workspace_skill_call(self, token: str) -> bool:
        pending = self._pending_workspace_call
        if pending is None or not secrets.compare_digest(str(token), pending.token):
            self._status = "技能调用确认已过期；没有改变当前计划。"
            return False
        execution = self._workspace_execution
        coordinator = self._workspace_coordinator
        if execution is None or coordinator is None:
            self._status = "V1 计划核验服务不可用；状态保持锁定。"
            return False
        if execution.state == "awaiting_authorization" and execution._token:
            execution.cancel_confirmation(pending.execution_token)
        plan = execution.plan
        if not plan.can_cancel:
            execution.sync_plan_state()
            if plan.lifecycle not in {"cancelled", "partial_cancelled"}:
                self._status = "V1 计划不能安全取消或核验；状态保持锁定，请在工作空间只读复核。"
                return False
        else:
            try:
                coordinator.run_plan_action(plan.cancel)
            except Exception:
                pass
        execution.sync_plan_state()
        if plan.lifecycle not in {"cancelled", "partial_cancelled"}:
            self._status = "V1 尚未证明计划取消；UNKNOWN/待核验保护保持有效。"
            return False
        self._pending_workspace_call = None
        self._active_execution = False
        self._status = str(execution.status)
        return True

    def _confirm_workspace_skill_call(self, token: str) -> bool:
        pending = self._pending_workspace_call
        if pending is None or not secrets.compare_digest(str(token), pending.token):
            self._status = "技能调用确认已过期或已使用；没有重复启动。"
            return False
        if not self._workspace_skill_call_is_current(pending):
            self._pending_workspace_call = None
            if self._workspace_execution is not None:
                self._workspace_execution.recheck()
            self._state = "conflict"
            self._status = "技能卡、绑定工作空间、版本或权限发生变化；旧确认失效。请重新预览。"
            return False
        self._pending_workspace_call = None  # consume the skill confirmation once
        ok = bool(self._workspace_execution.confirm_and_start(pending.execution_token))
        self._active_execution = True
        self._status = str(self._workspace_execution.status)
        self._state = str(self._workspace_execution.state)
        return ok

    def _workspace_skill_call_is_current(self, pending: _PendingWorkspaceSkillCall) -> bool:
        try:
            card = self._service.get_card(pending.card_id)
            if (card is None or int(card["version"]) != pending.card_version or not bool(card["enabled"])
                    or card.get("kind") != "workspace"
                    or self._template_digest(card["template"]) != pending.card_digest):
                return False
            binding = self._read_workspace_bindings().get(pending.card_id)
            choices, truncated = self._service.workspace_choices()
            valid, _label, _reason = self._verify_card_workspace_binding(card, binding, choices)
            return bool(not truncated and valid and binding
                        and str(binding["workspace_id"]) == pending.workspace_id
                        and int(binding["workspace_version"]) == pending.workspace_version
                        and str(binding["workspace_revision"]) == pending.workspace_revision)
        except Exception:
            return False

    def create_card(self, name: str, description: str, target_tokens: list[str],
                    workspace_token: str = "") -> bool:
        self._assert_mutable()
        created: dict[str, Any] | None = None
        try:
            binding_ref = None
            if self._persistent_workspace_binding:
                binding_ref, saved_items = self._resolve_saved_workspace(workspace_token)
                target_tokens = self._target_tokens_for_saved_items(saved_items)
            items = self._resolve_targets(target_tokens)
            created = self._service.create_workspace_card(name, description, items)
            if binding_ref is not None:
                bindings = self._read_workspace_bindings()
                bindings[str(created["card_id"])] = self._binding_for_workspace(
                    str(created["card_id"]), int(created["version"]), binding_ref, items,
                )
                try:
                    self._write_workspace_bindings(bindings)
                except SkillLabError:
                    self.refresh(self._token_for_card(str(created["card_id"]), int(created["version"])))
                    self._status = "技能卡已保存，但绑定元数据未能核验保存；该卡保持不可调用，请重新编辑绑定。"
                    return False
            self._status = "技能卡已保存为停用版本；启用技能卡不会授予或消费目标权限。"
            self.refresh(self._token_for_card(str(created["card_id"]), int(created["version"])))
            return True
        except Exception as exc:
            if isinstance(created, dict) and created.get("card_id") and created.get("version"):
                # V1 already returned the committed object. A later sidecar or
                # refresh failure must not be described as an unchanged store.
                self._selected_token = self._token_for_card(
                    str(created["card_id"]), int(created["version"]),
                )
                self._state = "error"
                self._status = (
                    "技能卡已写入 V1 存储，但绑定或列表回读未能核验；"
                    "请先刷新复核，当前调用保持不可用。"
                )
                return False
            self._status = self._error_message(
                exc, "技能卡保存结果未能确认；请先刷新只读复核，勿重复创建。",
            )
            self._state = "error"
            return False

    def update_card(self, token: str, name: str, description: str, target_tokens: list[str],
                    workspace_token: str = "") -> bool:
        self._assert_mutable()
        try:
            card, card_id = self._resolve_card(token)
            binding_ref = None
            if self._persistent_workspace_binding:
                binding_ref, saved_items = self._resolve_saved_workspace(workspace_token)
                target_tokens = self._target_tokens_for_saved_items(saved_items)
            items = self._resolve_targets(target_tokens)
            updated = self._service.update_card(
                card_id, int(card["version"]), name, description,
                {"items": [{"target_type": kind, "target_id": target_id} for kind, target_id in items]}, [],
            )
            if binding_ref is not None:
                bindings = self._read_workspace_bindings()
                bindings[card_id] = self._binding_for_workspace(
                    card_id, int(updated["version"]), binding_ref, items,
                )
                try:
                    self._write_workspace_bindings(bindings)
                except SkillLabError:
                    self._invalidate_pending(card_id)
                    self.refresh(self._token_for_card(card_id, int(updated["version"])))
                    self._status = "技能卡新版本已保存，但绑定记录未能核验；该版本保持不可调用，请重新编辑绑定。"
                    return False
            self._status = "技能卡已保存为新版本；旧预览已失效。"
            self._invalidate_pending(card_id)
            self.refresh(self._token_for_card(card_id, int(updated["version"])))
            return True
        except Exception as exc:
            # A stale token may point to a replaced version. Refresh facts before
            # the QML view continues presenting the old selection.
            refreshed = self.refresh(token)
            if not refreshed:
                return False
            self._state = "conflict"
            self._status = self._error_message(exc, "技能卡未能保存；请重新读取当前版本。")
            return False

    def copy_card(self, token: str) -> bool:
        self._assert_mutable()
        try:
            _card, card_id = self._resolve_card(token)
            copied = self._service.copy_card(card_id)
            if self._persistent_workspace_binding:
                try:
                    bindings = self._read_workspace_bindings()
                    source = bindings.get(card_id)
                    if source is not None:
                        copied_binding = dict(source)
                        copied_binding["card_id"] = str(copied["card_id"])
                        copied_binding["card_version"] = int(copied["version"])
                        bindings[str(copied["card_id"])] = copied_binding
                        self._write_workspace_bindings(bindings)
                except Exception:
                    selected = self._token_for_card(str(copied["card_id"]), int(copied["version"]))
                    self.refresh(selected)
                    self._status = "复制卡片已写入技能存储，但工作空间绑定元数据未能核验；副本保持不可调用。"
                    return False
            selected = self._token_for_card(str(copied["card_id"]), int(copied["version"]))
            self._status = "已复制为新的停用技能卡；来源卡片保持不变。"
            self.refresh(selected)
            return True
        except Exception as exc:
            self._status = self._error_message(exc, "复制未完成；原有技能卡保持不变。")
            self._state = "error"
            return False

    def set_enabled(self, token: str, enabled: bool) -> bool:
        self._assert_mutable()
        try:
            card, card_id = self._resolve_card(token)
            if card.get("kind") == "workflow" and self._workflow_template_key(card) is None and enabled:
                raise SkillLabError("template_unsupported", "此工作流技能不符合 V1 结构化步骤合同，不能启用。")
            updated = self._service.set_card_enabled(card_id, int(card["version"]), bool(enabled))
            if self._persistent_workspace_binding and card.get("kind") == "workspace":
                try:
                    bindings = self._read_workspace_bindings()
                    binding = bindings.get(card_id)
                    if binding is not None:
                        binding = dict(binding)
                        binding["card_version"] = int(updated["version"])
                        bindings[card_id] = binding
                        self._write_workspace_bindings(bindings)
                except Exception:
                    self._invalidate_pending(card_id)
                    selected = self._token_for_card(card_id, int(updated["version"]))
                    self.refresh(selected)
                    outcome = "已启用" if enabled else "已停用"
                    self._status = f"技能卡{outcome}并已写入 V1 存储，但绑定版本未能安全更新；该卡当前不可调用，请重新绑定。"
                    return False
            self._invalidate_pending(card_id)
            selected = self._token_for_card(card_id, int(updated["version"]))
            self._status = (
                "技能卡已启用；目标权限仍由 V1 原有授权页面控制。"
                if enabled else "技能卡已停用；旧预览已失效。"
            )
            self.refresh(selected)
            return True
        except Exception as exc:
            self._status = self._error_message(exc, "技能卡状态未能更新；请刷新核对。")
            self._state = "error"
            return False

    def delete_card(self, token: str, user_confirmed: bool) -> bool:
        self._assert_mutable()
        if type(user_confirmed) is not bool or not user_confirmed:
            self._status = "删除已取消；技能卡未改变。"
            return False
        try:
            card, card_id = self._resolve_card(token)
            self._service.delete_card(card_id, int(card["version"]), user_confirmed=True)
            if self._persistent_workspace_binding:
                try:
                    bindings = self._read_workspace_bindings()
                    bindings.pop(card_id, None)
                    self._write_workspace_bindings(bindings)
                except Exception:
                    self._invalidate_pending(card_id)
                    self.refresh()
                    self._state = "error"
                    self._status = "技能卡删除已提交；绑定元数据清理未能核验。已生成的工作空间与历史记录未受影响。"
                    return False
            self._invalidate_pending(card_id)
            self._status = "技能卡已删除；已生成的工作空间及其历史记录保留。"
            self.refresh()
            return True
        except Exception as exc:
            self._status = self._error_message(exc, "删除未完成；请重新读取技能卡状态。")
            self._state = "error"
            return False

    def prepare_invocation(self, token: str, output_name: str,
                           workspace_token: str = "") -> dict[str, object]:
        self._assert_mutable()
        if not self._page_active:
            self._status = "技能卡页面未激活；请重新打开页面后生成预览。"
            return {}
        # Retire the previous preview before asking V1 for a replacement; an
        # old QML callback can then never clear or consume the new one.
        if self._pending is not None:
            self._service.discard_preview(self._pending.preview)
            self._pending = None
        if self._pending_workspace_call is not None:
            self._status = "现有工作空间启动计划仍待明确取消或确认；没有创建新预览。"
            return {}
        if self._persistent_workspace_binding:
            try:
                card, _card_id = self._resolve_card(token)
                if card.get("kind") == "workspace":
                    if output_name.strip():
                        raise SkillLabError("output_name_unused", "本次调用直接使用已保存工作空间，不创建新配置名称。")
                    return self._prepare_workspace_skill_call(token)
            except Exception as exc:
                self._status = self._error_message(exc, "技能调用预览失败；没有确认或启动。")
                self._state = "error"
                return {}
        preview = None
        try:
            card, card_id = self._resolve_card(token)
            if not bool(card["enabled"]):
                raise SkillLabError("disabled", "技能卡已停用；启用并重新读取后才能预览。")
            status = self._service.card_status(card)
            if not status.get("available"):
                raise SkillLabError("unavailable", "绑定目标不可用；请检查原有授权或身份后重新编辑。")
            if card.get("kind") == "workspace":
                if workspace_token:
                    raise SkillLabError("workspace_unexpected", "工作空间型技能卡不接受工作流目标选择。")
                items = tuple((str(item["target_type"]), int(item["target_id"]))
                              for item in card["template"]["items"])
                preview = self._service.prepare_invocation(
                    card_id, int(card["version"]), output_name=output_name,
                )
                if preview.kind != "workspace":
                    self._service.discard_preview(preview)
                    raise SkillLabError("kind_blocked", "V2 只允许生成工作空间配置。")
                pending = _PendingInvocation(
                    secrets.token_urlsafe(24), card_id, int(card["version"]), preview,
                    str(preview.output_name), str(preview.description), items,
                )
            elif card.get("kind") == "workflow":
                template_key = self._workflow_template_key(card)
                if template_key is None:
                    raise SkillLabError("template_unsupported", "工作流步骤不符合 V1 结构化模板合同；调用已阻止。")
                selected_workspace_id = None
                binding_snapshot = tuple(
                    (str(binding["workspace_id"]), int(binding["version"]), str(binding["revision"]))
                    for binding in card.get("bindings", [])
                )
                requires_workspace = self._workflow_steps_require_workspace(
                    card["template"]["definition"]["steps"]
                )
                if requires_workspace:
                    selected = self._workspace_token_to_ref.get(str(workspace_token))
                    if selected is None or not selected.available or not selected.revision:
                        raise SkillLabError("workspace_required", "每次预览都必须明确选择一个当前可用的绑定工作空间。")
                    binding = next((item for item in card.get("bindings", [])
                                    if str(item.get("workspace_id")) == selected.workspace_id), None)
                    if (binding is None or int(binding.get("version", -1)) != selected.version
                            or str(binding.get("revision", "")) != selected.revision):
                        raise SkillLabError("workspace_changed", "所选工作空间不属于当前技能卡版本或目标已变化。")
                    selected_workspace_id = selected.workspace_id
                elif workspace_token:
                    raise SkillLabError("workspace_unexpected", "此技能模板不需要工作空间；请移除当前选择。")
                from super_brain.workflow import validate_definition
                resolved_definition = self._service._resolve_workflow_definition(
                    card["template"]["definition"], selected_workspace_id,
                )
                resolved_definition = validate_definition(resolved_definition, self._service.store)
                preview = self._service.prepare_invocation(
                    card_id, int(card["version"]), output_name=output_name,
                    selected_workspace_id=selected_workspace_id,
                )
                if preview.kind != "workflow" or preview.selected_workspace_id != selected_workspace_id:
                    self._service.discard_preview(preview)
                    raise SkillLabError("kind_blocked", "V1 返回的工作流预览目标不一致；操作已阻止。")
                pending = _PendingInvocation(
                    secrets.token_urlsafe(24), card_id, int(card["version"]), preview,
                    str(preview.output_name), str(preview.description), (),
                    kind="workflow", selected_workspace_id=selected_workspace_id,
                    definition=resolved_definition, template_digest=self._template_digest(card["template"]),
                    binding_snapshot=binding_snapshot,
                )
            else:
                raise SkillLabError("kind_blocked", "当前技能卡类型不受支持。")
            self._pending = pending
            self._selected_token = token
            self._status = ("预览已生成；尚未写入工作流配置，也不会执行工作流步骤。"
                            if pending.kind == "workflow"
                            else "预览已生成；尚未写入工作空间配置。")
            self.refresh(token)
            return dict(self.preview)
        except Exception as exc:
            self._pending = None
            if preview is not None:
                self._service.discard_preview(preview)
            self._status = self._error_message(exc, "预览未能生成；没有创建新工作空间。")
            self._state = "error"
            return {}

    def cancel_preview(self, token: str) -> bool:
        self._assert_owner()
        if self._pending_workspace_call is not None:
            return self._cancel_workspace_skill_call(token)
        pending = self._pending
        if pending is None or not secrets.compare_digest(str(token), pending.token):
            return False
        self._pending = None
        self._service.discard_preview(pending.preview)
        self._status = "本次预览已取消；没有生成新配置。"
        self._state = "ready"
        return True

    def confirm_invocation(self, token: str) -> bool:
        self._assert_owner()
        pending_token = (
            self._pending_workspace_call.token if self._pending_workspace_call is not None
            else self._pending.token if self._pending is not None else ""
        )
        if not pending_token or not secrets.compare_digest(str(token), pending_token):
            if self._unknown is not None or self._state == "blocked":
                self._assert_mutable()
            if (self._active_execution and self._workspace_execution is not None
                    and self._workspace_execution.state in {"starting", "running", "unknown"}):
                self._status = "确认已过期或已使用；当前执行状态仍受保护。"
                return False
            self._status = "确认已过期或已使用；当前预览保持不变。"
            return False
        self._assert_mutable()
        if self._pending_workspace_call is not None:
            return self._confirm_workspace_skill_call(token)
        pending = self._pending
        if pending is None or not secrets.compare_digest(str(token), pending.token):
            self._status = "确认已过期或已使用；当前预览保持不变。"
            return False
        if not self._page_active:
            self._pending = None
            self._service.discard_preview(pending.preview)
            self._status = "技能卡页面已离开；旧确认已取消，没有生成配置。"
            return False
        self._pending = None  # consume V2 confirmation before any call into V1
        if pending.kind == "workflow":
            return self._confirm_workflow_invocation(pending)
        try:
            card, card_id = self._resolve_card(self._token_for_card(pending.card_id, pending.card_version))
            if card_id != pending.card_id or int(card["version"]) != pending.card_version or not card["enabled"]:
                raise SkillLabError("stale_card", "技能卡身份、版本或启用状态已变化；旧确认失效。")
            if card.get("kind") != "workspace":
                raise SkillLabError("kind_blocked", "V2 不允许调用工作流型技能模板。")
            status = self._service.card_status(card)
            if not status.get("available"):
                raise SkillLabError("stale_target", "目标权限或身份已变化；旧确认失效。")
            current_items = tuple((str(item["target_type"]), int(item["target_id"])) for item in card["template"]["items"])
            if current_items != pending.items:
                raise SkillLabError("stale_targets", "技能卡目标顺序或身份已变化；旧确认失效。")
            before_ids, before_digest, before_counts = self._readonly_snapshot()
        except Exception as exc:
            self._service.discard_preview(pending.preview)
            self._status = self._error_message(exc, "确认前复核失败；没有请求生成配置。")
            self._state = "conflict"
            return False

        returned_id = ""
        try:
            result = self._service.materialize(pending.preview, user_confirmed=True)
            if result.kind != "workspace":
                raise SkillLabError("kind_blocked", "V1 返回了不允许的配置类型；状态需要核查。")
            returned_id = str(result.target_id)
            if not self._verify_created_workspace(
                returned_id, pending, before_ids, before_digest, before_counts,
            ):
                raise SkillLabError("readback_unknown", "写入后独立数据库事实未能完整核验。")
            self._status = f"已生成并独立核验工作空间配置 v{result.target_version}；没有启动任何目标。"
            self._state = "success"
            self.refresh()
            return True
        except Exception as exc:
            # materialize() consumes its V1 preview. Never retry it here. Keep
            # the exact intent and allow only an independent read-only check.
            self._unknown = _UnknownMaterialization(
                pending.output_name, pending.description, pending.items,
                before_ids, before_digest, before_counts, returned_id,
            )
            self._state = "unknown"
            self._status = "配置生成结果未知；已阻止重复确认。请只读复核本次结果。"
            return False

    def _confirm_workflow_invocation(self, pending: _PendingInvocation) -> bool:
        try:
            card, card_id = self._resolve_card(self._token_for_card(pending.card_id, pending.card_version))
            if (card_id != pending.card_id or int(card["version"]) != pending.card_version
                    or not bool(card["enabled"]) or card.get("kind") != "workflow"):
                raise SkillLabError("stale_card", "技能卡身份、版本或启用状态已变化；旧确认失效。")
            if (self._workflow_template_key(card) is None
                    or self._template_digest(card["template"]) != pending.template_digest):
                raise SkillLabError("stale_template", "固定步骤定义已变化；旧确认失效。")
            status = self._service.card_status(card)
            if not status.get("available"):
                raise SkillLabError("stale_workspace", "绑定工作空间或权限已变化；旧确认失效。")
            current_bindings = tuple(
                (str(item["workspace_id"]), int(item["version"]), str(item["revision"]))
                for item in card.get("bindings", [])
            )
            if current_bindings != pending.binding_snapshot:
                raise SkillLabError("stale_binding", "工作空间绑定版本或身份已变化；旧确认失效。")
            if pending.selected_workspace_id is not None:
                choices, truncated = self._service.workspace_choices()
                choice = next((item for item in choices
                               if item.workspace_id == pending.selected_workspace_id), None)
                bound = next((item for item in card.get("bindings", [])
                              if item["workspace_id"] == pending.selected_workspace_id), None)
                if (truncated or choice is None or bound is None or not choice.available
                        or int(choice.version) != int(bound["version"])
                        or choice.revision != bound["revision"]):
                    raise SkillLabError("stale_workspace", "所选工作空间版本、目标身份或权限已变化；旧确认失效。")
            resolved = self._service._resolve_workflow_definition(
                card["template"]["definition"], pending.selected_workspace_id,
            )
            from super_brain.workflow import validate_definition
            resolved = validate_definition(resolved, self._service.store)
            if resolved != pending.definition:
                raise SkillLabError("stale_definition", "预览步骤或工作空间选择已变化；旧确认失效。")
            before_ids, before_digest, before_counts = self._readonly_workflow_snapshot()
            unknown = _UnknownWorkflowMaterialization(
                pending.card_id, pending.card_version, str(pending.preview.preview_id),
                pending.output_name, pending.description, pending.selected_workspace_id,
                resolved, pending.template_digest, pending.binding_snapshot,
                before_ids, before_digest, before_counts,
            )
        except Exception as exc:
            self._service.discard_preview(pending.preview)
            self._status = self._error_message(exc, "确认前复核失败；没有请求生成工作流配置。")
            self._state = "conflict"
            return False

        returned_id = ""
        try:
            result = self._service.materialize(pending.preview, user_confirmed=True)
            if result.kind != "workflow":
                raise SkillLabError("kind_blocked", "V1 返回了非工作流配置；状态需要核查。")
            returned_id = str(result.target_id)
            if not self._verify_created_workflow(returned_id, unknown):
                raise SkillLabError("readback_unknown", "写入后工作流数据库事实未能完整核验。")
            self._status = "已生成并独立核验工作流配置 v1；状态为停用、未经授权，且没有执行步骤。"
            self._state = "success"
            self.refresh()
            return True
        except Exception:
            self._unknown = _UnknownWorkflowMaterialization(
                unknown.card_id, unknown.card_version, unknown.preview_id,
                unknown.output_name, unknown.description, unknown.selected_workspace_id,
                unknown.definition, unknown.template_digest, unknown.binding_snapshot,
                unknown.before_workflow_ids, unknown.before_workflow_digest,
                unknown.before_counts, returned_id,
            )
            self._state = "unknown"
            self._status = "工作流配置生成结果未知；已阻止两类技能卡的新写入。请只读复核原操作。"
            return False

    def verify_unknown(self) -> bool:
        self._assert_owner()
        if self._unknown is None:
            self._status = "没有未核验的技能卡生成操作。"
            return False
        return self._try_readonly_resolution()

    def prepare_close(self) -> bool:
        self._assert_owner()
        if self._unknown is not None:
            self._status = "生成结果仍未知；先在本页只读复核，临时数据库继续保持打开。"
            return False
        if self._pending_workspace_call is not None:
            self._status = "技能调用关联的 V1 启动计划仍待处理；请明确取消并核验或完成确认。"
            return False
        if self._pending is not None:
            self.cancel_preview(self._pending.token)
        return True

    def confirm_abandon(self) -> bool:
        self._assert_owner()
        # There is intentionally no force-abandon path for an unknown write.
        if self._unknown is not None:
            return False
        if self._pending_workspace_call is not None:
            return False
        if self._pending is not None:
            self.cancel_preview(self._pending.token)
        return True

    def close(self) -> bool:
        if self._closed:
            return True
        if threading.get_ident() != self._owner_thread:
            return False
        if self._unknown is not None:
            return False
        if self._pending_workspace_call is not None:
            return False
        if self._pending is not None:
            self._service.discard_preview(self._pending.preview)
            self._pending = None
        self._card_token_to_ref.clear()
        self._target_token_to_ref.clear()
        self._workspace_token_to_ref.clear()
        self._closed = True
        return True

    def _assert_mutable(self) -> None:
        self._assert_owner()
        if self._unknown is not None:
            raise SkillLabError("unresolved", "原生成操作仍未核验；禁止新写入。")
        if self._state == "blocked":
            raise SkillLabError("blocked", "技能卡配置或隔离身份检查失败；写入保持关闭。")
        if (self._active_execution and self._workspace_execution is not None
                and self._workspace_execution.state in {"starting", "running", "unknown"}):
            raise SkillLabError("execution_active", "工作空间启动仍在执行或待核验；技能卡写入保持阻断。")

    def _resolve_card(self, token: str) -> tuple[dict[str, Any], str]:
        if not isinstance(token, str) or not token:
            raise SkillLabError("selection_missing", "请先选择一张工作空间型技能卡。")
        reference = self._card_token_to_ref.get(token)
        if reference is None:
            raise SkillLabError("selection_stale", "技能卡选择已过期；请刷新后重新选择。")
        card_id, version = reference
        card = self._service.get_card(card_id)
        if (card is None or card.get("kind") not in {"workspace", "workflow"}
                or int(card.get("version", -1)) != version):
            raise SkillLabError("selection_stale", "技能卡身份或版本已变化；请刷新后重新选择。")
        return card, card_id

    def select_card(self, token: str) -> bool:
        self._assert_owner()
        try:
            self._resolve_card(token)
            self._selected_token = token
            self._status = "已选择个人技能卡；版本、授权与目标身份仍会在操作前复核。"
            return True
        except Exception as exc:
            refreshed = self.refresh(token)
            if not refreshed:
                return False
            self._state = "conflict"
            self._status = self._error_message(exc, "技能卡选择已过期；当前版本已重新读取。")
            return False

    def _resolve_targets(self, tokens: list[str]) -> list[tuple[str, int]]:
        if not isinstance(tokens, list) or not 1 <= len(tokens) <= MAX_TARGETS:
            raise SkillLabError("target_count", f"工作空间型技能卡须包含 1 至 {MAX_TARGETS} 个目标。")
        refs: list[_TargetRef] = []
        for token in tokens:
            ref = self._target_token_to_ref.get(str(token))
            if ref is None or not ref.available or not ref.revision:
                raise SkillLabError("target_stale", "目标已不可用或选择已过期；请刷新并重新授权。")
            refs.append(ref)
        pairs = [(row.target_type, row.target_id) for row in refs]
        if len(set(pairs)) != len(pairs):
            raise SkillLabError("target_duplicate", "同一目标不能重复添加。")
        options, _ = self._service.workspace_target_options()
        current = {(row.target_type, int(row.target_id)): row for row in options}
        for ref in refs:
            option = current.get((ref.target_type, ref.target_id))
            if (option is None or not option.available or option.revision != ref.revision):
                raise SkillLabError("target_stale", "目标权限、身份或版本已变化；请重新读取并编辑。")
        return pairs

    def _token_for_card(self, card_id: str, version: int) -> str:
        key = (str(card_id), int(version))
        if key not in self._card_ref_to_token:
            token = secrets.token_urlsafe(24)
            self._card_ref_to_token[key] = token
            self._card_token_to_ref[token] = key
        return self._card_ref_to_token[key]

    def _token_for_target(self, target_type: str, target_id: int,
                          revision: str | None, available: bool) -> str:
        key = (str(target_type), int(target_id), revision, bool(available))
        if key not in self._target_ref_to_token:
            token = secrets.token_urlsafe(24)
            self._target_ref_to_token[key] = token
            self._target_token_to_ref[token] = _TargetRef(*key)
        return self._target_ref_to_token[key]

    def _target_ref_token(self, target_type: str, target_id: int) -> str:
        for key, token in self._target_ref_to_token.items():
            if key[0] == target_type and key[1] == target_id:
                return token
        return ""

    def _safe_target_label(self, target_type: str, target_id: int) -> str:
        # UI shows only the basename/display name, never an absolute path or ID.
        for row in self._targets:
            ref = self._target_token_to_ref.get(str(row["token"]))
            if ref and (ref.target_type, ref.target_id) == (target_type, target_id):
                permission = "app.launch" if target_type == "application" else "filesystem.open_directory"
                suffix = "已核验" if row["available"] else "需复核"
                return f"{row['label']}（V1 权限 {permission} {suffix}）"
        return "目标不可用；请选择当前可用目标"

    def _card_summary_by_ref(self, card_id: str, version: int) -> dict[str, object] | None:
        return next((row for row in self._cards
                     if self._card_token_to_ref.get(str(row["token"])) == (card_id, version)), None)

    @staticmethod
    def _safe_text(value: object) -> str:
        text = str(value or "")
        # A path may contain spaces, so redact the entire user-facing string once
        # an absolute path marker appears instead of leaving a suffix behind.
        if (re.search(r"(?i)(?<![A-Za-z0-9])[A-Z]:[\\/]", text)
                or re.search(r"\\\\[^\\/\r\n]+\\[^\\/\r\n]+", text)
                or re.search(r"(?<![A-Za-z0-9])/(?:[^/\s]+/){1,}[^/\s]*", text)):
            return "[隔离目标]"
        text = re.sub(r"(?i)\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b", "[标识]", text)
        text = re.sub(r"(?i)\b[0-9a-f]{32}\b", "[标识]", text)
        text = re.sub(r"\s*（ID\s+\d+）", "", text)
        text = re.sub(r"\b(?:target|workspace|card)\s*id\s*[=:]?\s*[A-Za-z0-9_-]{6,}", "目标", text, flags=re.I)
        return text[:600]

    def _error_message(self, exc: Exception, fallback: str) -> str:
        # Known V1 validation messages are useful; filesystem/SQLite exception
        # strings are intentionally suppressed because they may contain paths.
        from super_brain.personal_skill_templates import PersonalSkillTemplateError
        if isinstance(exc, (PersonalSkillTemplateError, SkillLabError)):
            return self._safe_text(getattr(exc, "public_message", str(exc)))
        if isinstance(exc, (OSError, sqlite3.Error)):
            return fallback
        return fallback

    def _invalidate_pending(self, card_id: str) -> None:
        if self._pending is not None and self._pending.card_id == card_id:
            self._service.discard_preview(self._pending.preview)
            self._pending = None

    @contextmanager
    def _readonly_connection(self):
        self._assert_owner()
        self._validate_root_and_database(self._root, self._database_path)
        uri = self._database_path.resolve(strict=True).as_uri() + "?mode=ro"
        connection = sqlite3.connect(uri, uri=True, timeout=0.5)
        try:
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA query_only=ON")
            connection.execute("PRAGMA busy_timeout=500")
            connection.execute("BEGIN")
            yield connection
        finally:
            connection.close()

    @staticmethod
    def _workspace_facts(connection: sqlite3.Connection, *, exclude_id: str = "") -> tuple[frozenset[str], str]:
        if exclude_id:
            rows = connection.execute(
                "SELECT workspace_id,name,description,enabled,version FROM workspaces "
                "WHERE workspace_id<>? ORDER BY workspace_id LIMIT ?",
                (exclude_id, MAX_READBACK_WORKSPACES),
            ).fetchall()
        else:
            rows = connection.execute(
                "SELECT workspace_id,name,description,enabled,version FROM workspaces "
                "ORDER BY workspace_id LIMIT ?", (MAX_READBACK_WORKSPACES,),
            ).fetchall()
        if len(rows) >= MAX_READBACK_WORKSPACES:
            raise SkillLabError("workspace_limit", "隔离工作空间数量超过安全核验上限；未请求生成。")
        facts = []
        ids = set()
        for row in rows:
            workspace_id = str(row["workspace_id"])
            ids.add(workspace_id)
            items = connection.execute(
                "SELECT target_type,target_id FROM workspace_items WHERE workspace_id=? ORDER BY item_index",
                (workspace_id,),
            ).fetchall()
            facts.append((
                workspace_id, str(row["name"]), str(row["description"]),
                int(row["enabled"]), int(row["version"]),
                tuple((str(item["target_type"]), int(item["target_id"])) for item in items),
            ))
        serialized = json.dumps(facts, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        return frozenset(ids), hashlib.sha256(serialized).hexdigest()

    def _readonly_snapshot(self) -> tuple[frozenset[str], str, tuple[int, int, int, int]]:
        with self._readonly_connection() as connection:
            workspace_ids, workspace_digest = self._workspace_facts(connection)
            counts = tuple(int(connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
                           for table in ("tasks", "workspace_runs", "workflow_runs", "workflows"))
        return workspace_ids, workspace_digest, counts  # type: ignore[return-value]

    @staticmethod
    def _workflow_facts(connection: sqlite3.Connection, *, exclude_id: str = "") -> tuple[frozenset[str], str]:
        clauses = (" WHERE workflow_id<>?" if exclude_id else "")
        params: tuple[Any, ...] = (exclude_id,) if exclude_id else ()
        workflows = connection.execute(
            "SELECT workflow_id,name,description,version,enabled,authorized_version,"
            "created_at_utc,updated_at_utc,deleted_at_utc FROM workflows" + clauses +
            " ORDER BY workflow_id LIMIT 501", params,
        ).fetchall()
        versions = connection.execute(
            "SELECT workflow_id,version,definition_json,created_at_utc FROM workflow_versions" + clauses +
            " ORDER BY workflow_id,version LIMIT 5001", params,
        ).fetchall()
        events = connection.execute(
            "SELECT event_id,workflow_id,workflow_version,event_name,occurred_at_utc,details_json "
            "FROM workflow_config_events" + clauses + " ORDER BY event_id LIMIT 10001", params,
        ).fetchall()
        if len(workflows) >= 501 or len(versions) >= 5001 or len(events) >= 10001:
            raise SkillLabError("workflow_limit", "工作流记录超过只读核验上限；操作保持未决。")
        ids = frozenset(str(row["workflow_id"]) for row in workflows)
        payload = {
            "workflows": [tuple(row) for row in workflows],
            "versions": [tuple(row) for row in versions],
            "events": [tuple(row) for row in events],
        }
        serialized = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), default=str).encode("utf-8")
        return ids, hashlib.sha256(serialized).hexdigest()

    def _readonly_workflow_snapshot(self) -> tuple[frozenset[str], str, tuple[int, int, int, int, int, int]]:
        with self._readonly_connection() as connection:
            workflow_ids, digest = self._workflow_facts(connection)
            counts = tuple(int(connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]) for table in (
                "tasks", "workspace_runs", "workflow_runs", "workflows", "workflow_versions",
                "workflow_config_events",
            ))
        return workflow_ids, digest, counts  # type: ignore[return-value]

    def _verify_created_workflow(self, workflow_id: str,
                                 operation: _UnknownWorkflowMaterialization) -> bool:
        if not workflow_id or workflow_id in operation.before_workflow_ids:
            return False
        with self._readonly_connection() as connection:
            row = connection.execute(
                "SELECT workflow_id,name,description,version,enabled,authorized_version,deleted_at_utc "
                "FROM workflows WHERE workflow_id=?", (workflow_id,),
            ).fetchone()
            versions = connection.execute(
                "SELECT version,definition_json FROM workflow_versions WHERE workflow_id=? ORDER BY version",
                (workflow_id,),
            ).fetchall()
            events = connection.execute(
                "SELECT workflow_version,event_name,details_json FROM workflow_config_events "
                "WHERE workflow_id=? ORDER BY event_id", (workflow_id,),
            ).fetchall()
            other_ids, other_digest = self._workflow_facts(connection, exclude_id=workflow_id)
            counts = tuple(int(connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]) for table in (
                "tasks", "workspace_runs", "workflow_runs", "workflows", "workflow_versions",
                "workflow_config_events",
            ))
        try:
            details = json.loads(str(events[0]["details_json"])) if len(events) == 1 else None
            definition = json.loads(str(versions[0]["definition_json"])) if len(versions) == 1 else None
        except (TypeError, ValueError, json.JSONDecodeError):
            return False
        before = operation.before_counts
        expected_counts = (before[0], before[1], before[2], before[3] + 1, before[4] + 1, before[5] + 1)
        return bool(
            row is not None and str(row["name"]) == operation.output_name
            and str(row["description"]) == operation.description
            and int(row["version"]) == 1 and int(row["enabled"]) == 0
            and row["authorized_version"] is None and row["deleted_at_utc"] is None
            and len(versions) == 1 and int(versions[0]["version"]) == 1
            and definition == operation.definition
            and len(events) == 1 and int(events[0]["workflow_version"]) == 1
            and str(events[0]["event_name"]) == "created"
            and isinstance(details, dict) and details == {"step_count": len(operation.definition["steps"])}
            and counts == expected_counts
            and other_ids == operation.before_workflow_ids
            and other_digest == operation.before_workflow_digest
        )

    def _verify_created_workspace(self, workspace_id: str, pending: _PendingInvocation,
                                  before_ids: frozenset[str],
                                  before_digest: str,
                                  before_counts: tuple[int, int, int, int]) -> bool:
        if not workspace_id or workspace_id in before_ids:
            return False
        with self._readonly_connection() as connection:
            row = connection.execute(
                "SELECT workspace_id,name,description,enabled,version FROM workspaces WHERE workspace_id=?",
                (workspace_id,),
            ).fetchone()
            if row is None:
                return False
            items = connection.execute(
                "SELECT target_type,target_id FROM workspace_items WHERE workspace_id=? ORDER BY item_index",
                (workspace_id,),
            ).fetchall()
            current_ids, current_digest = self._workspace_facts(connection, exclude_id=workspace_id)
            counts = tuple(int(connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
                           for table in ("tasks", "workspace_runs", "workflow_runs", "workflows"))
        actual_items = tuple((str(item["target_type"]), int(item["target_id"])) for item in items)
        return bool(
            str(row["name"]) == pending.output_name
            and str(row["description"]) == pending.description
            and int(row["enabled"]) == 1 and int(row["version"]) == 1
            and actual_items == pending.items and counts == before_counts
            and current_ids == before_ids and current_digest == before_digest
        )

    def _try_readonly_resolution(self) -> bool:
        operation = self._unknown
        if operation is None:
            return False
        if isinstance(operation, _UnknownWorkflowMaterialization):
            return self._try_readonly_workflow_resolution(operation)
        try:
            with self._readonly_connection() as connection:
                rows = connection.execute(
                    "SELECT workspace_id,name,description,enabled,version FROM workspaces ORDER BY workspace_id LIMIT ?",
                    (MAX_READBACK_WORKSPACES,),
                ).fetchall()
                if len(rows) >= MAX_READBACK_WORKSPACES:
                    raise SkillLabError("workspace_limit", "隔离工作空间数量超过安全核验上限；未决状态保持。")
                candidates: list[str] = []
                for row in rows:
                    workspace_id = str(row["workspace_id"])
                    if workspace_id in operation.before_workspace_ids:
                        continue
                    items = connection.execute(
                        "SELECT target_type,target_id FROM workspace_items WHERE workspace_id=? ORDER BY item_index",
                        (workspace_id,),
                    ).fetchall()
                    actual_items = tuple((str(item["target_type"]), int(item["target_id"])) for item in items)
                    if (str(row["name"]) == operation.output_name
                            and str(row["description"]) == operation.description
                            and int(row["enabled"]) == 1 and int(row["version"]) == 1
                            and actual_items == operation.items):
                        candidates.append(workspace_id)
                counts = tuple(int(connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
                               for table in ("tasks", "workspace_runs", "workflow_runs", "workflows"))
                if len(candidates) == 1 and (
                        not operation.returned_workspace_id
                        or candidates[0] == operation.returned_workspace_id):
                    unchanged_workspace_facts = self._workspace_facts(
                        connection, exclude_id=candidates[0],
                    )
                elif len(candidates) == 0 and operation.returned_workspace_id == "":
                    unchanged_workspace_facts = self._workspace_facts(connection)
                else:
                    unchanged_workspace_facts = None
            if counts != operation.before_counts:
                raise SkillLabError("side_effect", "数据库副作用与预期不一致；未决状态保持。")
            if len(candidates) == 1 and (
                    not operation.returned_workspace_id
                    or candidates[0] == operation.returned_workspace_id):
                if unchanged_workspace_facts != (
                        operation.before_workspace_ids, operation.before_workspace_digest):
                    raise SkillLabError("workspace_changed", "其他工作空间事实发生变化；原操作仍无法独立核验。")
                self._unknown = None
                self.refresh()
                self._state = "success"
                self._status = "已通过独立只读回读核验本次生成配置；未执行任何目标。"
                return True
            if len(candidates) == 0 and operation.returned_workspace_id == "":
                if unchanged_workspace_facts == (
                        operation.before_workspace_ids, operation.before_workspace_digest):
                    self._unknown = None
                    self._state = "ready"
                    self._status = "只读回读确认没有提交新配置；可重新开始一项新预览。"
                    self.refresh()
                    return True
            self._state = "unknown"
            self._status = "独立只读回读仍无法唯一确认原操作；写入继续阻断。"
            return False
        except Exception:
            self._state = "unknown"
            self._status = "独立只读回读失败；原操作保持未知，新的写入继续阻断。"
            return False

    def _try_readonly_workflow_resolution(self, operation: _UnknownWorkflowMaterialization) -> bool:
        try:
            with self._readonly_connection() as connection:
                rows = connection.execute(
                    "SELECT workflow_id,name,description,version,enabled,authorized_version "
                    "FROM workflows ORDER BY workflow_id LIMIT 501",
                ).fetchall()
                if len(rows) >= 501:
                    raise SkillLabError("workflow_limit", "工作流记录超过只读核验上限；未决状态保持。")
                candidates = [str(row["workflow_id"]) for row in rows
                              if str(row["workflow_id"]) not in operation.before_workflow_ids
                              and str(row["name"]) == operation.output_name
                              and str(row["description"]) == operation.description
                              and int(row["version"]) == 1 and int(row["enabled"]) == 0
                              and row["authorized_version"] is None]
                current_ids, current_digest = self._workflow_facts(connection)
                counts = tuple(int(connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]) for table in (
                    "tasks", "workspace_runs", "workflow_runs", "workflows", "workflow_versions",
                    "workflow_config_events",
                ))
            if operation.returned_workflow_id:
                candidates = [item for item in candidates if item == operation.returned_workflow_id]
            if len(candidates) == 1 and self._verify_created_workflow(candidates[0], operation):
                self._unknown = None
                self.refresh()
                self._state = "success"
                self._status = "已通过独立只读回读核验原工作流配置；配置仍停用、未经授权，未执行步骤。"
                return True
            if (not operation.returned_workflow_id and not candidates
                    and current_ids == operation.before_workflow_ids
                    and current_digest == operation.before_workflow_digest
                    and counts == operation.before_counts):
                self._unknown = None
                self.refresh()
                self._state = "ready"
                self._status = "独立只读回读确认原操作未提交工作流配置；可以开始新的预览。"
                return True
            self._state = "unknown"
            self._status = "独立只读回读无法唯一确认原工作流操作；所有写入继续阻断。"
            return False
        except Exception:
            self._state = "unknown"
            self._status = "工作流原操作的独立只读回读失败；原状态仍未知，所有写入继续阻断。"
            return False
