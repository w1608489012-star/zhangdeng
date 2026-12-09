"""V2-owned, reference-only associations for saved workspaces.

These rows live beside the existing workspace SQLite data, but never alter
V1 ``workspace_items`` or copy permissions, application data, or clipboard
contents.  The only clipboard data accepted here is a validated operation
sequence used as a named preset.
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
import re
import secrets
from typing import Any

from PySide6.QtCore import QObject, Property, Signal, Slot


_TABLE = "v2_workspace_associations"
_MAX_ROWS = 64
_MAX_JSON_BYTES = 64 * 1024
_IDENTITY = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")
_FAVORITE_KINDS = {"workspace", "skill", "application", "directory"}
_SHORTCUT_ACTIONS = {"ui_feature", "application", "directory", "workspace", "workflow"}


def _valid_identity(value: object) -> bool:
    return isinstance(value, str) and bool(_IDENTITY.fullmatch(value))


def _json_array(raw: object, *, validator) -> list[dict[str, Any]] | None:
    try:
        value = json.loads(str(raw))
    except (TypeError, ValueError, json.JSONDecodeError):
        return None
    if not isinstance(value, list) or len(value) > _MAX_ROWS:
        return None
    rows = []
    for item in value:
        if not isinstance(item, dict):
            return None
        normalized = validator(item)
        if normalized is None:
            return None
        rows.append(normalized)
    return rows


class WorkspaceAssociationStore:
    """Small SQLite table owned by V2 and attached to the existing LocalStore."""

    def __init__(self, local_store: Any):
        if local_store is None or not hasattr(local_store, "connection"):
            raise ValueError("workspace associations require the current LocalStore")
        self.local_store = local_store
        self.connection = local_store.connection
        self.connection.execute(
            f"""CREATE TABLE IF NOT EXISTS {_TABLE} (
                workspace_id TEXT PRIMARY KEY,
                schema_version INTEGER NOT NULL CHECK(schema_version = 1),
                favorites_json TEXT NOT NULL,
                clipboard_presets_json TEXT NOT NULL,
                shortcuts_json TEXT NOT NULL,
                updated_at_utc TEXT NOT NULL
            )"""
        )
        self.connection.commit()

    @staticmethod
    def empty() -> dict[str, list[dict[str, Any]]]:
        return {"favorites": [], "clipboard_presets": [], "shortcuts": []}

    @staticmethod
    def _favorite(item: dict[str, Any]) -> dict[str, str] | None:
        if set(item) != {"kind", "target_id"}:
            return None
        kind, target_id = item.get("kind"), item.get("target_id")
        if kind not in _FAVORITE_KINDS or not _valid_identity(target_id):
            return None
        return {"kind": kind, "target_id": target_id}

    @staticmethod
    def _preset(item: dict[str, Any]) -> dict[str, Any] | None:
        if set(item) != {"preset_id", "name", "operations"}:
            return None
        preset_id, name, operations = item.get("preset_id"), item.get("name"), item.get("operations")
        if not _valid_identity(preset_id) or not isinstance(name, str):
            return None
        name = name.strip()
        if not name or len(name) > 80 or any(ord(char) < 32 for char in name):
            return None
        try:
            from super_brain.clipboard import validate_transform_operations
            normalized_operations = list(validate_transform_operations(operations))
        except (TypeError, ValueError):
            return None
        if not normalized_operations:
            return None
        return {"preset_id": preset_id, "name": name, "operations": normalized_operations}

    @staticmethod
    def _shortcut(item: dict[str, Any]) -> dict[str, str] | None:
        if set(item) != {"command_id"} or not _valid_identity(item.get("command_id")):
            return None
        return {"command_id": item["command_id"]}

    @classmethod
    def normalize(cls, associations: object) -> dict[str, list[dict[str, Any]]] | None:
        if not isinstance(associations, dict) or set(associations) != {
            "favorites", "clipboard_presets", "shortcuts",
        }:
            return None
        result: dict[str, list[dict[str, Any]]] = {}
        validators = {
            "favorites": cls._favorite,
            "clipboard_presets": cls._preset,
            "shortcuts": cls._shortcut,
        }
        for key, validator in validators.items():
            values = associations[key]
            if not isinstance(values, list) or len(values) > _MAX_ROWS:
                return None
            rows = []
            seen = set()
            for value in values:
                if not isinstance(value, dict):
                    return None
                row = validator(value)
                if row is None:
                    return None
                unique = (row.get("kind"), row.get("target_id")) if key == "favorites" else (
                    row.get("preset_id") if key == "clipboard_presets" else row.get("command_id")
                )
                if unique in seen:
                    return None
                seen.add(unique)
                rows.append(row)
            result[key] = rows
        encoded = json.dumps(result, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        return result if len(encoded) <= _MAX_JSON_BYTES else None

    def load(self, workspace_id: str) -> tuple[dict[str, list[dict[str, Any]]], str]:
        try:
            row = self.connection.execute(
                f"SELECT * FROM {_TABLE} WHERE workspace_id = ?", (workspace_id,),
            ).fetchone()
        except Exception:
            return self.empty(), "unreadable"
        if row is None:
            return self.empty(), "missing"
        if int(row["schema_version"]) != 1:
            return self.empty(), "unsupported_version"
        values = {
            "favorites": _json_array(row["favorites_json"], validator=self._favorite),
            "clipboard_presets": _json_array(row["clipboard_presets_json"], validator=self._preset),
            "shortcuts": _json_array(row["shortcuts_json"], validator=self._shortcut),
        }
        if any(value is None for value in values.values()):
            return self.empty(), "corrupt"
        normalized = self.normalize(values)
        return (normalized, "loaded") if normalized is not None else (self.empty(), "corrupt")

    def save(self, workspace_id: str, associations: object) -> tuple[bool, str]:
        if not _valid_identity(workspace_id):
            return False, "invalid_workspace"
        normalized = self.normalize(associations)
        if normalized is None:
            return False, "invalid_fields"
        current, status = self.load(workspace_id)
        if status not in {"missing", "loaded"}:
            return False, "unsafe_existing_data"
        if all(not normalized[key] for key in normalized):
            self.connection.execute(f"DELETE FROM {_TABLE} WHERE workspace_id = ?", (workspace_id,))
            self.connection.commit()
            return True, "removed"
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        payloads = [json.dumps(normalized[key], ensure_ascii=False, separators=(",", ":"))
                    for key in ("favorites", "clipboard_presets", "shortcuts")]
        try:
            with self.connection:
                self.connection.execute(
                    f"""INSERT INTO {_TABLE} (
                        workspace_id, schema_version, favorites_json,
                        clipboard_presets_json, shortcuts_json, updated_at_utc
                    ) VALUES (?, 1, ?, ?, ?, ?)
                    ON CONFLICT(workspace_id) DO UPDATE SET
                        favorites_json=excluded.favorites_json,
                        clipboard_presets_json=excluded.clipboard_presets_json,
                        shortcuts_json=excluded.shortcuts_json,
                        updated_at_utc=excluded.updated_at_utc""",
                    (workspace_id, *payloads, now),
                )
            return True, "saved"
        except Exception:
            return False, "save_failed"

    def copy_workspace(self, source_id: str, target_id: str) -> tuple[bool, str]:
        data, status = self.load(source_id)
        if status == "missing":
            return True, "missing"
        if status != "loaded":
            return False, "unsafe_existing_data"
        return self.save(target_id, data)

    def delete_workspace(self, workspace_id: str) -> tuple[bool, str]:
        try:
            with self.connection:
                self.connection.execute(f"DELETE FROM {_TABLE} WHERE workspace_id = ?", (workspace_id,))
            return True, "removed"
        except Exception:
            return False, "delete_failed"


class WorkspaceAssociationBridge(QObject):
    """UI bridge for reference-only, non-executable workspace associations."""

    changed = Signal()

    def __init__(self, core, favorites, clipboard, command_navigation, parent=None):
        super().__init__(parent)
        self.core = core
        self.favorites = favorites
        self.clipboard = clipboard
        self.command_navigation = command_navigation
        self.store = WorkspaceAssociationStore(core.tasks.store) if core and core.tasks else None
        self._status = "只保存对象身份与转换规则；不会取得权限或操作剪贴板。"
        for source in (core, favorites):
            signal = getattr(source, "changed", None) if source is not None else None
            if signal is not None:
                signal.connect(self.refresh)

    @Property(bool, notify=changed)
    def enabled(self) -> bool:
        return bool(self.store and self.core and self.core.editor)

    @Property(str, notify=changed)
    def status(self) -> str:
        return self._status

    @Property("QVariantList", notify=changed)
    def favoriteOptions(self) -> list[dict[str, str]]:
        if not self.favorites:
            return []
        try:
            loaded = self.favorites.store.load()
        except Exception:
            self._status = "收藏状态暂不可读取；没有建立新关联。"
            return []
        result = []
        for item in loaded.entries:
            if item.get("kind") not in _FAVORITE_KINDS:
                continue
            available, _source, reason = self.favorites._resolve(item)
            result.append({
                "kind": str(item["kind"]), "target_id": str(item["target_id"]),
                "label": f"{item['label']} · {item['kind']} · {'可用' if available else '失效'}",
                "available": bool(available), "reason": str(reason),
            })
        return result

    @Property("QVariantList", notify=changed)
    def shortcutOptions(self) -> list[dict[str, str]]:
        navigator = self.command_navigation
        commands = getattr(getattr(navigator, "commands", None), "commands", None)
        if not callable(commands):
            return []
        result = []
        try:
            current = commands()
        except Exception:
            return []
        for item in current:
            action = str(item.action)
            if action not in _SHORTCUT_ACTIONS or not item.command_id:
                continue
            result.append({
                "command_id": str(item.command_id),
                "label": f"{str(item.name)[:96]} · {str(item.target_type or action)}",
                "available": bool(item.enabled),
            })
        return result

    @Property("QVariantList", notify=changed)
    def associations(self) -> list[dict[str, Any]]:
        workspace_id = self.core.selectedId if self.core else ""
        if not self.enabled or not workspace_id:
            return []
        try:
            data, status = self.store.load(str(workspace_id))
        except Exception:
            self._status = "关联状态暂不可读取；原记录保留，暂停修改。"
            return []
        if status not in {"missing", "loaded"}:
            self._status = "关联数据无法安全读取；原记录保留，暂停修改。"
            return []
        rows: list[dict[str, Any]] = []
        try:
            favorite_entries = {(row["kind"], row["target_id"]): row
                                for row in self.favorites.store.load().entries} if self.favorites else {}
        except Exception:
            favorite_entries = {}
        for item in data["favorites"]:
            favorite = favorite_entries.get((item["kind"], item["target_id"]))
            presentation = self.favorites._present(favorite) if favorite is not None else {}
            available = bool(presentation.get("available") and presentation.get("token"))
            rows.append({"kind": "favorite", "identity": f"{item['kind']}:{item['target_id']}",
                         "reference_kind": item["kind"], "reference_id": item["target_id"],
                         "label": (favorite["label"] if favorite else "收藏对象已移除") +
                         ("" if available else " · 当前失效"), "available": available,
                         "favorite_route": str(presentation.get("route", "")),
                         "favorite_token": str(presentation.get("token", ""))})
        for item in data["clipboard_presets"]:
            options = list(self.clipboard.operationOptions) if self.clipboard else []
            label_map = {str(row["id"]): str(row["label"]) for row in options}
            details = "、".join(label_map.get(op, op) for op in item["operations"])
            available = bool(
                self.clipboard and self.clipboard.enabled and self.clipboard.transformEnabled
                and item["operations"] and all(op in label_map for op in item["operations"])
            )
            rows.append({"kind": "clipboard_preset", "identity": item["preset_id"],
                         "reference_id": item["preset_id"],
                         "label": f"{item['name']} · {details}", "available": available})
        navigator = self.command_navigation
        command_service = getattr(navigator, "commands", None)
        if command_service is not None:
            try:
                command_service.refresh()
            except Exception:
                command_service = None
        for item in data["shortcuts"]:
            latest = command_service.get(item["command_id"]) if command_service else None
            rows.append({"kind": "shortcut", "identity": item["command_id"],
                         "reference_id": item["command_id"],
                         "label": (str(latest.name) if latest else item["command_id"][:96]) +
                         ("" if latest and latest.enabled else " · 入口失效或不可用"),
                         "available": bool(latest and latest.enabled)})
        return rows

    @Property(str, notify=changed)
    def selectedWorkspaceId(self) -> str:
        return str(self.core.selectedId) if self.core else ""

    @Slot(str, str, result="QVariantMap")
    def prepareClipboardPreset(self, preset_id: str, expected_workspace_id: str) -> dict[str, Any]:
        """Return a validated operation preset, never clipboard text or an action token."""
        workspace_id = str(expected_workspace_id or "")
        if (not self.enabled or not self.clipboard or not self.clipboard.enabled
                or not self.clipboard.transformEnabled or not workspace_id
                or not self.core or str(self.core.selectedId) != workspace_id):
            self._status = "剪贴板预设或工作空间当前不可用；没有读取剪贴板。"
            self.changed.emit()
            return {"success": False, "message": self._status}
        try:
            snapshot = self.core.editor.repository.get_workspace(workspace_id)
            selected_id = str(self.core.editor.selected_workspace_id or "")
            data, status = self.store.load(workspace_id)
        except Exception:
            snapshot, selected_id, data, status = None, "", self.store.empty(), "unreadable"
        if snapshot is None or selected_id != workspace_id or status not in {"missing", "loaded"}:
            self._status = "工作空间身份或关联记录无法核验；没有应用预设。"
            self.changed.emit()
            return {"success": False, "message": self._status}
        preset = next((row for row in data["clipboard_presets"]
                       if row.get("preset_id") == str(preset_id)), None)
        normalized = self.store._preset(preset) if preset is not None else None
        if normalized is None:
            self._status = "该预设已移除或无法核验；没有应用预设。"
            self.changed.emit()
            return {"success": False, "message": self._status}
        available_operations = {
            str(row.get("id", "")) for row in self.clipboard.operationOptions
            if isinstance(row, dict)
        }
        operations = list(normalized["operations"])
        if not operations or any(operation not in available_operations for operation in operations):
            self._status = "该预设包含当前不支持的转换项；没有应用预设。"
            self.changed.emit()
            return {"success": False, "message": self._status}
        self._status = "已核验工作空间预设；只会填入转换选项，不会读取或写入剪贴板。"
        self.changed.emit()
        return {
            "success": True, "workspace_id": workspace_id,
            "preset_id": normalized["preset_id"], "name": normalized["name"],
            "operations": operations, "message": self._status,
        }

    @Slot(str, str, result="QVariantMap")
    def prepareShortcut(self, command_id: str, expected_workspace_id: str) -> dict[str, Any]:
        """Resolve one saved shortcut to an audited page route, never an action token."""
        command_id = str(command_id or "")
        workspace_id = str(expected_workspace_id or "")
        if (not self.enabled or not self.core or not self.command_navigation
                or not workspace_id or str(self.core.selectedId) != workspace_id
                or str(self.core.editor.selected_workspace_id or "") != workspace_id):
            self._status = "工作空间已切换或当前不可用；没有打开快捷入口。"
            self.changed.emit()
            return {"success": False, "message": self._status}
        try:
            snapshot = self.core.editor.repository.get_workspace(workspace_id)
            data, status = self.store.load(workspace_id)
            command_service = getattr(self.command_navigation, "commands", None)
            latest = command_service.get(command_id, refresh=True) if command_service else None
        except Exception:
            snapshot, data, status, latest = None, self.store.empty(), "unreadable", None
        if (snapshot is None or snapshot.workspace_id != workspace_id
                or status not in {"missing", "loaded"}
                or not any(row.get("command_id") == command_id for row in data["shortcuts"])):
            self._status = "快捷入口或工作空间关联已失效；没有导航。"
            self.changed.emit()
            return {"success": False, "message": self._status}
        if latest is None or not latest.enabled or latest.action not in _SHORTCUT_ACTIONS:
            self._status = "快捷入口已失效或受限；没有导航。"
            self.changed.emit()
            return {"success": False, "message": self._status}

        target_type = str(latest.target_type or "")
        target_id = str(latest.target_id or "")
        route = ""
        section = ""
        try:
            mapped = self.command_navigation._map_command(latest)
            if latest.action == "ui_feature" and target_type == "ui_feature":
                route = str(mapped.feature_route or "")
                section = str(mapped.feature_section or "")
                from domain.ui_feature_commands import ALLOWED_ROUTES
                if not route or route not in ALLOWED_ROUTES:
                    raise ValueError("feature route outside the reviewed catalog")
            elif (latest.action, target_type) in {
                ("application", "application"),
                ("directory", "directory"),
                ("workflow", "workflow"),
            }:
                routes = {
                    "application": "workspace",
                    "directory": "files",
                    "workflow": "workflow-center",
                }
                checked, reason = self.command_navigation.validate_dynamic_target(mapped)
                if checked is None:
                    raise ValueError(reason or "dynamic target is not available")
                route = routes[target_type]
                target_id = str(checked.target_id or "")
            elif latest.action == "workspace" and target_type == "workspace" and target_id:
                if (mapped.version is None or latest.target_version != mapped.version
                        or snapshot is None):
                    raise ValueError("workspace target version is unavailable")
                target = self.core.editor.repository.get_workspace(target_id)
                if target is None or target.version != mapped.version or not target.enabled:
                    raise ValueError("workspace target identity or version changed")
                route = "workspace"
            else:
                raise ValueError("shortcut action/target pair is not a reviewed navigation route")
        except Exception:
            self._status = "快捷入口的页面或对象身份无法核验；没有导航或执行。"
            self.changed.emit()
            return {"success": False, "message": self._status}

        self._status = "已核验快捷入口；只会定位到对应页面，不会启动、授权或执行。"
        self.changed.emit()
        return {
            "success": True, "workspace_id": workspace_id,
            "command_id": command_id, "route": route, "section": section,
            "target_id": target_id, "target_type": target_type,
            "label": str(latest.name or "快捷入口")[:96], "message": self._status,
        }

    def _mutate(self, section: str, item: dict[str, Any], *, remove=False) -> bool:
        if not self.enabled or not self.core.selectedId or section not in {
            "favorites", "clipboard_presets", "shortcuts",
        }:
            self._status = "先选择已保存工作空间；未写入关联。"
            self.changed.emit()
            return False
        workspace_id = str(self.core.selectedId)
        try:
            snapshot = self.core.editor.repository.get_workspace(workspace_id)
        except Exception:
            snapshot = None
        if snapshot is None or self.core.editor.selected_workspace_id != workspace_id:
            self._status = "工作空间身份已失效或无法回读；未写入关联。"
            self.changed.emit()
            return False
        try:
            data, status = self.store.load(workspace_id)
        except Exception:
            data, status = self.store.empty(), "unreadable"
        if status not in {"missing", "loaded"}:
            self._status = "关联文件或记录状态不安全；原内容保留，未写入。"
            self.changed.emit()
            return False
        rows = list(data[section])
        validator = {"favorites": self.store._favorite,
                     "clipboard_presets": self.store._preset,
                     "shortcuts": self.store._shortcut}[section]
        normalized = validator(item)
        if normalized is None:
            self._status = "关联字段不符合本机审核规则；没有保存。"
            self.changed.emit()
            return False
        key = (normalized.get("kind"), normalized.get("target_id")) if section == "favorites" else (
            normalized.get("preset_id") if section == "clipboard_presets" else normalized.get("command_id")
        )
        current_key = [
            ((row.get("kind"), row.get("target_id")) if section == "favorites" else
             row.get("preset_id") if section == "clipboard_presets" else row.get("command_id"))
            for row in rows
        ]
        if remove:
            if key not in current_key:
                self._status = "关联已失效或已移除；没有其他更改。"
                self.changed.emit()
                return False
            rows.pop(current_key.index(key))
        else:
            if key in current_key:
                self._status = "该对象已经关联；没有重复写入。"
                self.changed.emit()
                return False
            rows.append(normalized)
        data[section] = rows
        ok, code = self.store.save(workspace_id, data)
        if not ok:
            self._status = "关联保存失败或写入结果未知；请先独立回读，不要重复操作。"
        else:
            self._status = "工作空间关联已保存；没有恢复权限或执行任何关联对象。"
        self.changed.emit()
        return ok

    @Slot(str, str, result=bool)
    def associateFavorite(self, kind: str, target_id: str) -> bool:
        item = {"kind": str(kind), "target_id": str(target_id)}
        if not any((row["kind"], row["target_id"]) == (item["kind"], item["target_id"])
                   and row["available"] for row in self.favoriteOptions):
            self._status = "收藏对象当前不可用或已撤权；没有关联。"
            self.changed.emit()
            return False
        return self._mutate("favorites", item)

    @Slot(str, str, result=bool)
    def disassociateFavorite(self, kind: str, target_id: str) -> bool:
        return self._mutate("favorites", {"kind": kind, "target_id": target_id}, remove=True)

    @Slot(str, str, "QVariantList", result=bool)
    def associateClipboardPreset(self, name: str, preset_id: str, operations: list[str]) -> bool:
        return self._mutate("clipboard_presets", {
            "name": str(name), "preset_id": str(preset_id or secrets.token_hex(12)),
            "operations": list(operations),
        })

    @Slot(str, result=bool)
    def removeClipboardPreset(self, preset_id: str) -> bool:
        return self._mutate("clipboard_presets", {
            "name": "placeholder", "preset_id": str(preset_id), "operations": ["trim"],
        }, remove=True)

    @Slot(str, result=bool)
    def associateShortcut(self, command_id: str) -> bool:
        command_id = str(command_id)
        command_service = getattr(self.command_navigation, "commands", None)
        latest = command_service.get(command_id, refresh=True) if command_service else None
        if latest is None or latest.action not in _SHORTCUT_ACTIONS or not latest.enabled:
            self._status = "快捷入口已失效或受限；没有关联。"
            self.changed.emit()
            return False
        return self._mutate("shortcuts", {"command_id": command_id})

    @Slot(str, result=bool)
    def removeShortcut(self, command_id: str) -> bool:
        return self._mutate("shortcuts", {"command_id": str(command_id)}, remove=True)

    def copyWorkspace(self, source_id: str, target_id: str) -> bool:
        if not self.store or not source_id or not target_id:
            return False
        ok, code = self.store.copy_workspace(source_id, target_id)
        self._status = ("副本关联引用已复制；权限仍独立核验。" if ok and code != "missing"
                        else "源工作空间没有关联引用；副本保持无关联。" if ok
                        else "副本已创建，但关联复制失败；可在新空间重新关联。")
        self.changed.emit()
        return ok

    def deleteWorkspace(self, workspace_id: str) -> bool:
        if not self.store:
            return False
        ok, _code = self.store.delete_workspace(workspace_id)
        self._status = "工作空间关联记录已清除。" if ok else "工作空间已删除，但关联清理待核验。"
        self.changed.emit()
        return ok

    @Slot()
    def refresh(self) -> None:
        self.changed.emit()
