"""Isolated V2 adapter for V1 personal workspace skill templates.

This lab deliberately exposes workspace cards only. Workflow templates remain
outside the V2 route, and confirming an invocation can create a workspace
configuration but never starts an application, directory, or workflow.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import stat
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
class _PendingInvocation:
    token: str
    card_id: str
    card_version: int
    preview: Any
    output_name: str
    description: str
    items: tuple[tuple[str, int], ...]


@dataclass(frozen=True)
class _UnknownMaterialization:
    output_name: str
    description: str
    items: tuple[tuple[str, int], ...]
    before_workspace_ids: frozenset[str]
    before_workspace_digest: str
    before_counts: tuple[int, int, int, int]
    returned_workspace_id: str = ""


class PersonalSkillLabAdapter:
    """Single-owner bridge to V1 template services inside one temporary root."""

    def __init__(self, service: Any, tasks: Any, isolated_root: Path,
                 database_path: Path, config_dir: Path):
        self._service = service
        self._tasks = tasks
        self._root = Path(isolated_root)
        self._database_path = Path(database_path)
        self._config_dir = Path(config_dir)
        self._owner_thread = threading.get_ident()
        self._closed = False
        self._page_active = False
        self._card_token_to_ref: dict[str, tuple[str, int]] = {}
        self._card_ref_to_token: dict[tuple[str, int], str] = {}
        self._target_token_to_ref: dict[str, _TargetRef] = {}
        self._target_ref_to_token: dict[tuple[str, int, str | None, bool], str] = {}
        self._cards: list[dict[str, object]] = []
        self._targets: list[dict[str, object]] = []
        self._selected_token = ""
        self._status = "个人技能卡仅在隔离实验中可用。"
        self._state = "disabled"
        self._pending: _PendingInvocation | None = None
        self._unknown: _UnknownMaterialization | None = None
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
            template_path = config_dir / "personal-skill-templates.json"
            if os.path.lexists(template_path):
                info = os.lstat(template_path)
                if (not stat.S_ISREG(info.st_mode) or cls._is_reparse(info)
                        or int(getattr(info, "st_nlink", 1)) != 1 or info.st_size > 1024 * 1024):
                    raise ValueError
                template_path.resolve(strict=True).relative_to(root_real)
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
    def target_choices(self) -> list[dict[str, object]]:
        return [dict(row) for row in self._targets]

    @property
    def status(self) -> str:
        return self._status

    @property
    def state(self) -> str:
        return self._state

    @property
    def selected_token(self) -> str:
        return self._selected_token

    @property
    def preview(self) -> dict[str, object]:
        if self._pending is None:
            return {}
        row = self._card_summary_by_ref(self._pending.card_id, self._pending.card_version)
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
            return "工作空间配置生成结果仍未知；请在本页对原操作进行只读复核。未核清前不能关闭临时数据库。"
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
        return True

    def refresh(self, select_token: str = "") -> bool:
        try:
            self._assert_owner()
            requested_ref = self._card_token_to_ref.get(select_token)
            cards = self._service.list_cards()
            options, truncated = self._service.workspace_target_options()
        except SkillLabError as exc:
            if exc.code in {"wrong_thread", "closed"}:
                raise
            self._state = "blocked"
            self._status = "技能卡配置或目标状态不可安全读取；原配置未覆盖，所有写入已阻止。"
            self._cards = []
            self._targets = []
            self._card_token_to_ref.clear()
            self._card_ref_to_token.clear()
            self._target_token_to_ref.clear()
            self._target_ref_to_token.clear()
            if self._pending is not None:
                self._service.discard_preview(self._pending.preview)
                self._pending = None
            return False
        except Exception:
            self._state = "blocked"
            self._status = "技能卡配置或目标状态不可读；原配置未覆盖，所有写入已阻止。"
            self._cards = []
            self._targets = []
            self._card_token_to_ref.clear()
            self._card_ref_to_token.clear()
            self._target_token_to_ref.clear()
            self._target_ref_to_token.clear()
            if self._pending is not None:
                self._service.discard_preview(self._pending.preview)
                self._pending = None
            return False

        self._state = "ready"
        valid_card_refs = {
            (str(card["card_id"]), int(card["version"]))
            for card in cards if card.get("kind") == "workspace"
        }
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

        rows: list[dict[str, object]] = []
        selected = ""
        for card in cards:
            if card.get("kind") != "workspace":
                # V1 workflow cards are preserved in JSON but never surfaced or
                # mutated by this workspace-only V2 adapter.
                continue
            card_id = str(card["card_id"])
            version = int(card["version"])
            token = self._token_for_card(card_id, version)
            status = self._service.card_status(card)
            targets = [
                self._safe_target_label(str(item.get("target_type", "")), int(item.get("target_id", 0)))
                for item in card["template"]["items"]
            ]
            available = bool(status.get("available"))
            rows.append({
                "token": token, "name": self._safe_text(card["name"]),
                "description": self._safe_text(card["description"]),
                "kind": "工作空间型", "enabled": bool(card["enabled"]),
                "available": available,
                "reason": self._safe_text(status.get("reason", "")) if not available else "",
                "targets": targets, "version": version,
            })
            if (card_id, version) == requested_ref:
                selected = token
        self._cards = rows
        self._selected_token = selected or (str(rows[0]["token"]) if rows else "")
        self._status = (
            "合成目标清单已按 V1 上限截取；未显示目标不能用于本次卡片。"
            if truncated else "技能卡与目标状态已从当前隔离会话重新读取。"
        )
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
                    and current_card.get("kind") == "workspace"
                    and self._service.card_status(current_card).get("available")
                    and tuple((str(item["target_type"]), int(item["target_id"]))
                              for item in current_card["template"]["items"]) == self._pending.items
                )
            except Exception:
                valid = False
            if not valid:
                self._service.discard_preview(self._pending.preview)
                self._pending = None
                self._status = "技能卡、目标或权限状态无法复核；旧预览已失效。"
        return True

    def begin_edit(self, token: str) -> dict[str, object]:
        self._assert_mutable()
        card, _card_id = self._resolve_card(token)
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
            "token": token, "name": str(card["name"]),
            "description": str(card["description"]), "targets": selected_targets,
        }

    def create_card(self, name: str, description: str, target_tokens: list[str]) -> bool:
        self._assert_mutable()
        try:
            items = self._resolve_targets(target_tokens)
            created = self._service.create_workspace_card(name, description, items)
            self._status = "技能卡已保存为停用版本；启用技能卡不会授予或消费目标权限。"
            self.refresh(self._token_for_card(str(created["card_id"]), int(created["version"])))
            return True
        except Exception as exc:
            self._status = self._error_message(exc, "技能卡未能保存；原有配置保持不变。")
            self._state = "error"
            return False

    def update_card(self, token: str, name: str, description: str, target_tokens: list[str]) -> bool:
        self._assert_mutable()
        try:
            card, card_id = self._resolve_card(token)
            items = self._resolve_targets(target_tokens)
            updated = self._service.update_card(
                card_id, int(card["version"]), name, description,
                {"items": [{"target_type": kind, "target_id": target_id} for kind, target_id in items]}, [],
            )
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
            updated = self._service.set_card_enabled(card_id, int(card["version"]), bool(enabled))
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
            self._invalidate_pending(card_id)
            self._status = "技能卡已删除；已生成的工作空间及其历史记录保留。"
            self.refresh()
            return True
        except Exception as exc:
            self._status = self._error_message(exc, "删除未完成；请重新读取技能卡状态。")
            self._state = "error"
            return False

    def prepare_invocation(self, token: str, output_name: str) -> dict[str, object]:
        self._assert_mutable()
        if not self._page_active:
            self._status = "技能卡页面未激活；请重新打开页面后生成预览。"
            return {}
        # Retire the previous preview before asking V1 for a replacement; an
        # old QML callback can then never clear or consume the new one.
        if self._pending is not None:
            self._service.discard_preview(self._pending.preview)
            self._pending = None
        preview = None
        try:
            card, card_id = self._resolve_card(token)
            if card.get("kind") != "workspace":
                raise SkillLabError("kind_blocked", "V2 当前只支持工作空间型技能卡。")
            if not bool(card["enabled"]):
                raise SkillLabError("disabled", "技能卡已停用；启用并重新读取后才能预览。")
            status = self._service.card_status(card)
            if not status.get("available"):
                raise SkillLabError("unavailable", "绑定目标不可用；请检查原有授权或身份后重新编辑。")
            items = tuple((str(item["target_type"]), int(item["target_id"])) for item in card["template"]["items"])
            description = f"由个人技能模板“{card['name']}”生成。{card['description']}".strip()
            preview = self._service.prepare_invocation(
                card_id, int(card["version"]), output_name=output_name,
            )
            if preview.kind != "workspace":
                self._service.discard_preview(preview)
                raise SkillLabError("kind_blocked", "V2 当前只允许生成工作空间配置。")
            pending = _PendingInvocation(
                secrets.token_urlsafe(24), card_id, int(card["version"]),
                preview, str(preview.output_name), str(preview.description), items,
            )
            self._pending = pending
            self._selected_token = token
            self._status = "预览已生成；尚未写入工作空间配置。"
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
        pending = self._pending
        if pending is None or not secrets.compare_digest(str(token), pending.token):
            return False
        self._pending = None
        self._service.discard_preview(pending.preview)
        self._status = "本次预览已取消；没有生成新配置。"
        self._state = "ready"
        return True

    def confirm_invocation(self, token: str) -> bool:
        self._assert_mutable()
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
        if self._pending is not None:
            self.cancel_preview(self._pending.token)
        return True

    def confirm_abandon(self) -> bool:
        self._assert_owner()
        # There is intentionally no force-abandon path for an unknown write.
        if self._unknown is not None:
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
        if self._pending is not None:
            self._service.discard_preview(self._pending.preview)
            self._pending = None
        self._card_token_to_ref.clear()
        self._target_token_to_ref.clear()
        self._closed = True
        return True

    def _assert_mutable(self) -> None:
        self._assert_owner()
        if self._unknown is not None:
            raise SkillLabError("unresolved", "原生成操作仍未核验；禁止新写入。")
        if self._state == "blocked":
            raise SkillLabError("blocked", "技能卡配置或隔离身份检查失败；写入保持关闭。")

    def _resolve_card(self, token: str) -> tuple[dict[str, Any], str]:
        if not isinstance(token, str) or not token:
            raise SkillLabError("selection_missing", "请先选择一张工作空间型技能卡。")
        reference = self._card_token_to_ref.get(token)
        if reference is None:
            raise SkillLabError("selection_stale", "技能卡选择已过期；请刷新后重新选择。")
        card_id, version = reference
        card = self._service.get_card(card_id)
        if (card is None or card.get("kind") != "workspace"
                or int(card.get("version", -1)) != version):
            raise SkillLabError("selection_stale", "技能卡身份或版本已变化；请刷新后重新选择。")
        return card, card_id

    def select_card(self, token: str) -> bool:
        self._assert_owner()
        try:
            self._resolve_card(token)
            self._selected_token = token
            self._status = "已选择工作空间型技能卡；版本、授权与目标身份仍会在操作前复核。"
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
