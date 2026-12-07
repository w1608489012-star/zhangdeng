"""Bounded V2 favorites persistence, separate from V1 business records."""

from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
import secrets
import tempfile
from typing import Any

from PySide6.QtCore import QObject, Property, Signal, Slot

from domain.workspace_state import ROUTES


FAVORITES_FILENAME = "favorites.json"
FAVORITES_SCHEMA_VERSION = 1
MAX_FAVORITES_BYTES = 64 * 1024
MAX_FAVORITE_ENTRIES = 64
MAX_LABEL_LENGTH = 120
_ID_CHARS = frozenset("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._:-")

_ROUTE_LABELS = {
    "home": "工作台", "workspace": "工作空间", "files": "文件工具",
    "device": "设备监测", "apps": "应用与权限", "running-windows": "运行窗口",
    "settings": "设置与状态", "personal-knowledge": "私人资料",
    "personal-skills": "个人技能卡", "automation": "自动化规则",
    "workflow-center": "工作流中心", "coordination": "协调与洞察",
    "quick-control": "快捷控制", "skills-catalog": "通用技能目录",
    "clipboard": "剪贴板文本", "favorites": "常用入口", "all": "全部功能",
}


@dataclass(frozen=True)
class FavoritesLoadResult:
    entries: tuple[dict[str, str], ...]
    status_code: str


@dataclass(frozen=True)
class FavoritesSaveResult:
    success: bool
    status_code: str


class _DuplicateKeyError(ValueError):
    pass


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise _DuplicateKeyError("duplicate key")
        result[key] = value
    return result


def _valid_id(value: object) -> bool:
    return (
        isinstance(value, str) and 0 < len(value) <= 128
        and all(char in _ID_CHARS for char in value)
    )


def _valid_label(value: object) -> bool:
    return (
        isinstance(value, str) and 0 < len(value.strip()) <= MAX_LABEL_LENGTH
        and not any(ord(char) < 32 for char in value)
        and "/" not in value and "\\" not in value
    )


def _normalize_entries(value: object) -> tuple[dict[str, str], ...] | None:
    if not isinstance(value, list) or len(value) > MAX_FAVORITE_ENTRIES:
        return None
    result: list[dict[str, str]] = []
    identities: set[tuple[str, str]] = set()
    for item in value:
        if not isinstance(item, dict) or set(item) != {"kind", "target_id", "label"}:
            return None
        kind, target_id, label = item["kind"], item["target_id"], item["label"]
        if kind == "route":
            if not isinstance(target_id, str) or target_id not in ROUTES:
                return None
        elif kind in {"workspace", "skill", "application", "directory"}:
            if not _valid_id(target_id):
                return None
        else:
            return None
        if not _valid_label(label):
            return None
        identity = (kind, target_id)
        if identity in identities:
            return None
        identities.add(identity)
        result.append({"kind": kind, "target_id": target_id, "label": label.strip()})
    return tuple(result)


class FavoritesStore:
    """An atomic, bounded store containing navigation identities and labels only."""

    MAX_BYTES = MAX_FAVORITES_BYTES

    def __init__(self, root_dir: Path | str | None):
        self.root_dir = Path(root_dir) if root_dir is not None else None
        self.path = self.root_dir / FAVORITES_FILENAME if self.root_dir is not None else None
        self._load_status = "missing"

    def load(self) -> FavoritesLoadResult:
        if self.path is None:
            self._load_status = "path_unavailable"
            return FavoritesLoadResult((), self._load_status)
        try:
            with self.path.open("rb") as stream:
                raw = stream.read(self.MAX_BYTES + 1)
        except FileNotFoundError:
            self._load_status = "missing"
            return FavoritesLoadResult((), self._load_status)
        except OSError:
            self._load_status = "unreadable"
            return FavoritesLoadResult((), self._load_status)
        if len(raw) > self.MAX_BYTES:
            self._load_status = "too_large"
            return FavoritesLoadResult((), self._load_status)
        try:
            document = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object)
        except _DuplicateKeyError:
            self._load_status = "corrupt"
            return FavoritesLoadResult((), self._load_status)
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError):
            self._load_status = "corrupt"
            return FavoritesLoadResult((), self._load_status)
        if not isinstance(document, dict) or set(document) != {"schema_version", "entries"}:
            self._load_status = "invalid_fields"
            return FavoritesLoadResult((), self._load_status)
        version = document["schema_version"]
        if isinstance(version, bool) or not isinstance(version, int):
            self._load_status = "invalid_fields"
            return FavoritesLoadResult((), self._load_status)
        if version != FAVORITES_SCHEMA_VERSION:
            self._load_status = "unsupported_version"
            return FavoritesLoadResult((), self._load_status)
        entries = _normalize_entries(document["entries"])
        if entries is None:
            self._load_status = "invalid_fields"
            return FavoritesLoadResult((), self._load_status)
        self._load_status = "loaded"
        return FavoritesLoadResult(entries, self._load_status)

    def save(self, entries: object) -> FavoritesSaveResult:
        normalized = _normalize_entries(list(entries) if isinstance(entries, (list, tuple)) else entries)
        if normalized is None:
            return FavoritesSaveResult(False, "invalid_fields")
        if self.path is None or self.root_dir is None:
            return FavoritesSaveResult(False, "path_unavailable")
        latest = self.load()
        if latest.status_code not in {"missing", "loaded"}:
            return FavoritesSaveResult(False, "unsafe_existing_data")
        if self._load_status in {"corrupt", "invalid_fields", "too_large", "unsupported_version", "unreadable"}:
            return FavoritesSaveResult(False, "unsafe_existing_data")
        payload = {
            "schema_version": FAVORITES_SCHEMA_VERSION,
            "entries": list(normalized),
        }
        raw = (json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
        if len(raw) > self.MAX_BYTES:
            return FavoritesSaveResult(False, "too_large")
        temporary: str | None = None
        try:
            self.root_dir.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(
                mode="wb", dir=self.root_dir, prefix=".favorites-", suffix=".tmp", delete=False,
            ) as stream:
                temporary = stream.name
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, self.path)
            temporary = None
            self._load_status = "loaded"
            return FavoritesSaveResult(True, "saved")
        except OSError:
            return FavoritesSaveResult(False, "save_failed")
        finally:
            if temporary is not None:
                try:
                    Path(temporary).unlink(missing_ok=True)
                except OSError:
                    pass


class FavoritesBridge(QObject):
    """Qt facade: favorite actions route only after the normal navigation guard."""

    changed = Signal()

    def __init__(self, store: FavoritesStore, workspace_core=None, personal_skills=None,
                 application_adapter=None, directory_registry=None, file_search_adapter=None,
                 legacy_store=None, parent=None):
        super().__init__(parent)
        self.store = store
        self.workspace_core = workspace_core
        self.personal_skills = personal_skills
        self.application_adapter = application_adapter
        self.directory_registry = directory_registry
        self.file_search_adapter = file_search_adapter
        loaded = store.load()
        self._entries = list(loaded.entries)
        self._status_code = loaded.status_code
        self._status = self._status_label(loaded.status_code)
        if loaded.status_code == "missing" and legacy_store is not None:
            self._import_legacy_favorites(legacy_store)
        self._entry_refs: dict[str, tuple[str, str]] = {}
        self._entry_tokens: dict[tuple[str, str], str] = {}
        self._candidate_refs: dict[str, dict[str, str]] = {}
        self._candidate_rows: list[dict[str, object]] = []
        self._refresh_entry_refs()
        self._refresh_candidates()
        for source in (workspace_core, personal_skills, application_adapter, file_search_adapter):
            signal = getattr(source, "changed", None) if source is not None else None
            if signal is not None and hasattr(signal, "connect"):
                signal.connect(self.refreshTargets)

    @staticmethod
    def _status_label(code: str) -> str:
        return {
            "missing": "本机 V2 收藏文件尚不存在；添加后会保存。",
            "loaded": "常用入口已从 V2 专属收藏文件读取。",
            "path_unavailable": "V2 收藏目录不可用；本次变更无法保存。",
            "corrupt": "收藏文件损坏；已保留原文件并阻止覆盖。",
            "invalid_fields": "收藏文件字段不合法；已保留原文件并阻止覆盖。",
            "unsupported_version": "收藏文件版本不支持；已保留原文件并阻止覆盖。",
            "too_large": "收藏文件超过大小限制；已保留原文件并阻止覆盖。",
            "unreadable": "收藏文件无法读取；为保护已有数据，已阻止写入。",
            "unsafe_existing_data": "已有收藏状态未能核验；没有覆盖原文件。",
            "save_failed": "收藏本次未保存；原有收藏数据保持不变。",
        }.get(code, "收藏状态未知；没有执行任何业务操作。")

    @Property(str, notify=changed)
    def status(self) -> str:
        return self._status

    @Property(str, notify=changed)
    def diskStatus(self) -> str:
        return self._status_label(self._status_code)

    @Property(str, notify=changed)
    def statusCode(self) -> str:
        """Expose the structured load/save state without parsing display text."""
        return self._status_code

    @Property("QVariantList", notify=changed)
    def entries(self) -> list[dict[str, object]]:
        return [self._present(item) for item in self._entries]

    @Property("QVariantList", notify=changed)
    def candidates(self) -> list[dict[str, object]]:
        return [dict(row) for row in self._candidate_rows]

    def _refresh_candidates(self) -> None:
        rows = [
            {"kind": "route", "route": route,
             "label": label, "source": "掌灯功能入口"}
            for route, label in _ROUTE_LABELS.items()
        ]
        core = self.workspace_core
        if core is not None and bool(getattr(core, "enabled", False)):
            try:
                editor = getattr(core, "editor", None)
                workspaces = list(editor.workspaces) if editor is not None else []
                for row in workspaces:
                    target_id = str(row.workspace_id)
                    rows.append({
                        "kind": "workspace", "_target_id": target_id, "route": "workspace",
                        "label": self._safe_label(row.name), "source": f"工作空间 · v{row.version}",
                    })
            except Exception:
                pass
        skills = self.personal_skills
        if skills is not None and bool(getattr(skills, "enabled", False)):
            try:
                for row in skills.favoriteTargets:
                    rows.append({
                        "kind": "skill", "_target_id": str(row["target_id"]), "route": "personal-skills",
                        "label": self._safe_label(row.get("name", "个人技能卡")),
                        "source": f"个人技能卡 · v{int(row.get('version', 0))}",
                    })
            except Exception:
                pass
        applications = self.application_adapter
        if applications is not None and bool(getattr(applications, "enabled", False)):
            try:
                for row in applications.registered_targets:
                    rows.append({
                        "kind": "application", "_target_id": str(row["target_id"]),
                        "route": "workspace", "label": self._safe_label(row.get("display_name", "本机应用")),
                        "source": ("本机应用 · 已重新核验"
                                   if row.get("available") else "本机应用 · 身份需核查"),
                    })
            except Exception:
                pass
        registry = self.directory_registry
        if registry is not None:
            try:
                for record in registry.records():
                    if not bool(record.get("active")):
                        continue
                    key = str(record.get("key", ""))
                    search, open_directory, _enabled = registry.permission_states(record)
                    if not key or not (search or open_directory):
                        continue
                    # V1 favorites use the numeric file_directory ID. Keep that
                    # stable identity at the V2 boundary so migration and a new
                    # directory favorite resolve to the same entry.
                    directory_id = record.get("v1_directory_id")
                    rows.append({
                        "kind": "directory",
                        "_target_id": str(directory_id) if directory_id is not None else key,
                        "route": "files",
                        "label": self._safe_label(record.get("display_name", "本机目录")),
                        "source": "授权目录 · 搜索" if search else "授权目录 · 定位",
                    })
            except Exception:
                pass
        self._candidate_refs = {}
        self._candidate_rows = []
        for row in rows:
            token = secrets.token_urlsafe(18)
            kind = str(row["kind"])
            target_id = str(row.get("_target_id", row.get("route", "")))
            internal = {"kind": kind, "target_id": target_id,
                        "route": str(row["route"]), "label": str(row["label"])}
            self._candidate_refs[token] = internal
            self._candidate_rows.append({
                "token": token, "kind": kind, "route": internal["route"],
                "label": internal["label"], "source": str(row["source"]),
            })

    def _refresh_entry_refs(self) -> None:
        live = {(row["kind"], row["target_id"]) for row in self._entries}
        self._entry_tokens = {key: token for key, token in self._entry_tokens.items() if key in live}
        self._entry_refs = {}
        for item in self._entries:
            identity = (item["kind"], item["target_id"])
            token = self._entry_tokens.setdefault(identity, secrets.token_urlsafe(18))
            self._entry_refs[token] = identity

    @staticmethod
    def _safe_label(value: object) -> str:
        text = str(value or "").strip()
        if "/" in text or "\\" in text:
            text = text.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1]
        text = "".join(char for char in text if ord(char) >= 32)
        return text[:MAX_LABEL_LENGTH] or "未命名入口"

    def _resolve(self, item: dict[str, str]) -> tuple[bool, str, str]:
        kind, target_id = item["kind"], item["target_id"]
        if kind == "route":
            return (target_id in ROUTES, "掌灯功能入口", "")
        if kind == "workspace":
            core = self.workspace_core
            if core is None or not bool(getattr(core, "enabled", False)):
                return False, "工作空间服务未接入当前会话", "配置与权限状态不可用"
            try:
                current = core.editor.repository.get_workspace(target_id)
            except Exception:
                return False, "工作空间状态暂不可读", "保留收藏；请刷新服务"
            if current is None:
                return False, "工作空间已不存在", "目标失效；可移除收藏"
            return True, f"工作空间配置 · v{current.version}", (
                "可打开查看；启动仍需本次预览与授权" if current.enabled
                else "配置当前停用；收藏不改变权限"
            )
        if kind == "skill":
            bridge = self.personal_skills
            if bridge is None or not bool(getattr(bridge, "enabled", False)):
                return False, "个人技能服务未接入当前会话", "配置状态不可用"
            try:
                current = next(
                    (row for row in bridge.favoriteTargets if str(row["target_id"]) == target_id),
                    None,
                )
            except Exception:
                current = None
            if current is None:
                return False, "个人技能卡已不存在或版本失效", "目标失效；可移除收藏"
            if not bool(current.get("available", True)):
                return False, "个人技能卡依赖目标当前不可用", "目标失效；收藏不会恢复权限"
            return True, f"个人技能卡 · v{int(current['version'])}", (
                "可打开查看；启用不代表获得执行授权" if current.get("enabled")
                else "技能卡当前停用；收藏不改变权限"
            )
        if kind == "application":
            adapter = self.application_adapter
            if adapter is None or not bool(getattr(adapter, "enabled", False)):
                return False, "本机应用服务未接入当前会话", "保留收藏；当前无法核验目标"
            try:
                current = next(
                    (row for row in adapter.registered_targets
                     if str(row.get("target_id")) == target_id),
                    None,
                )
            except Exception:
                current = None
            if current is None:
                return False, "登记应用已不存在或无法读取", "目标失效；可移除收藏"
            if not bool(current.get("available")):
                return False, "应用文件身份或内容指纹无法核验", str(current.get("reason", "目标失效"))
            authorized = bool(current.get("launch_authorized", current.get("authorized", False)))
            return True, "本机应用登记 · 身份已重新核验", (
                "可打开应用管理；启动仍需本次预览与确认"
                if authorized else "当前没有有效启动授权；收藏不会授予权限"
            )
        if kind == "directory":
            registry = self.directory_registry
            search_adapter = self.file_search_adapter
            if registry is None or search_adapter is None:
                return False, "授权目录服务未接入当前会话", "保留收藏；当前无法核验目标"
            try:
                record = registry.get(target_id)
                if record is None and target_id.isdigit():
                    record = next(
                        (row for row in registry.records()
                         if row.get("v1_directory_id") == int(target_id)),
                        None,
                    )
                if record is None:
                    return False, "登记目录已不存在", "目标失效；可移除收藏"
                if not bool(record.get("active")) or bool(record.get("requires_reauthorization")):
                    return False, "目录已停用或需要重新授权", "收藏不会恢复目录权限"
                search, open_directory, _enabled = registry.permission_states(record)
                if not (search or open_directory):
                    return False, "目录搜索和定位权限均未启用", "请回到文件页面单独管理授权"
                registry.validate_path_identity(record)
            except Exception:
                return False, "目录身份或权限无法复核", "状态未知；没有读取目录内容"
            return True, "本机授权目录 · 身份已重新核验", (
                "可打开文件页面；搜索与定位仍分别受原权限控制"
            )
        return False, "入口类型未知", "拒绝使用"

    def _present(self, item: dict[str, str]) -> dict[str, object]:
        available, source, state = self._resolve(item)
        token = self._entry_tokens.get((item["kind"], item["target_id"]), "")
        return {
            "token": token, "kind": item["kind"],
            "route": item["target_id"] if item["kind"] == "route" else
                     {"workspace": "workspace", "skill": "personal-skills",
                      "application": "workspace", "directory": "files"}.get(item["kind"], "all"),
            "label": item["label"], "source": source, "availability": state,
            "available": bool(available),
        }

    @Slot(result=bool)
    def refresh(self) -> bool:
        loaded = self.store.load()
        if loaded.status_code not in {"loaded", "missing"}:
            self._status_code = loaded.status_code
            self._status = self._status_label(loaded.status_code)
            self.changed.emit()
            return False
        self._entries = list(loaded.entries)
        self._status_code = loaded.status_code
        self._status = self._status_label(loaded.status_code)
        self._refresh_entry_refs()
        self._refresh_candidates()
        self.changed.emit()
        return True

    def _persist(self, entries: list[dict[str, str]]) -> bool:
        result = self.store.save(entries)
        if not result.success:
            self._status_code = result.status_code
            self._status = self._status_label(result.status_code)
            self.changed.emit()
            return False
        self._entries = entries
        self._status_code = "loaded"
        self._status = "常用入口已保存；收藏不改变权限或执行状态。"
        self._refresh_entry_refs()
        self._refresh_candidates()
        self.changed.emit()
        return True

    @Slot(str, result=bool)
    def addRoute(self, route: str) -> bool:
        if route not in ROUTES or route not in _ROUTE_LABELS:
            self._status = "入口不在本机审核清单内；没有写入。"
            self.changed.emit()
            return False
        return self._add({"kind": "route", "target_id": route, "label": _ROUTE_LABELS[route]})

    @Slot(str, str, result=bool)
    def addTarget(self, kind: str, target_id: str) -> bool:
        if kind not in {"workspace", "skill", "application", "directory"}:
            self._status = "对象类型不受支持；没有写入。"
            self.changed.emit()
            return False
        candidate = next(
            (row for row in self._candidate_refs.values()
             if row["kind"] == kind and str(row["target_id"]) == target_id),
            None,
        )
        if candidate is None:
            self._status = "对象当前未通过身份复核；没有添加收藏。"
            self.changed.emit()
            return False
        return self._add({
            "kind": kind, "target_id": target_id, "label": str(candidate["label"]),
        })

    @Slot(str, result=bool)
    def addCandidate(self, token: str) -> bool:
        candidate = self._candidate_refs.get(str(token))
        if candidate is None:
            self._status = "候选入口已过期；请刷新后重新选择。"
            self.changed.emit()
            return False
        if candidate["kind"] == "route":
            return self.addRoute(candidate["route"])
        available, _source, _state = self._resolve(candidate)
        if not available:
            self._status = "目标当前不可用；没有添加收藏。"
            self.changed.emit()
            return False
        return self._add({"kind": candidate["kind"],
                          "target_id": candidate["target_id"],
                          "label": candidate["label"]})

    def _add(self, item: dict[str, str]) -> bool:
        identity = (item["kind"], item["target_id"])
        if any((row["kind"], row["target_id"]) == identity for row in self._entries):
            self._status = "该目标已在常用入口中；没有重复收藏。"
            self.changed.emit()
            return False
        if len(self._entries) >= MAX_FAVORITE_ENTRIES:
            self._status = f"最多保存 {MAX_FAVORITE_ENTRIES} 个常用入口。"
            self.changed.emit()
            return False
        return self._persist([*self._entries, item])

    @Slot(str, result="QVariantMap")
    def resolveToken(self, token: str) -> dict[str, object]:
        identity = self._entry_refs.get(str(token))
        if identity is None:
            return {"available": False, "message": "该常用入口已过期；请刷新列表。"}
        item = next((row for row in self._entries
                     if (row["kind"], row["target_id"]) == identity), None)
        return self._present(item) if item is not None else {
            "available": False, "message": "该常用入口已移除。"}

    @Slot(str, result=bool)
    def selectTarget(self, token: str) -> bool:
        identity = self._entry_refs.get(str(token))
        if identity is None:
            self._status = "该常用入口已过期；没有选择任何目标。"
            self.changed.emit()
            return False
        kind, target_id = identity
        item = next((row for row in self._entries
                     if (row["kind"], row["target_id"]) == identity), None)
        if item is None:
            return False
        available, _source, reason = self._resolve(item)
        if not available:
            self._status = reason or "目标当前不可用；没有选择。"
            self.changed.emit()
            return False
        try:
            if kind == "workspace":
                self.workspace_core.selectWorkspace(target_id)
                editor = self.workspace_core.editor
                current = editor.repository.get_workspace(target_id)
                selected = (editor.selected_workspace_id == target_id and current is not None
                            and editor.version == current.version)
            elif kind == "skill":
                selected = bool(self.personal_skills.selectByStableId(target_id))
            elif kind == "application":
                selected = bool(
                    self.application_adapter
                    and self.application_adapter.select_registered_target(int(target_id))
                )
            elif kind == "directory":
                key = target_id
                if key.isdigit() and self.directory_registry is not None:
                    record = next(
                        (row for row in self.directory_registry.records()
                         if row.get("v1_directory_id") == int(key)),
                        None,
                    )
                    key = str(record["key"]) if record is not None else ""
                selected = bool(
                    key and self.file_search_adapter
                    and self.file_search_adapter.select_registered_directory(key)
                )
            else:
                selected = kind == "route"
        except Exception:
            selected = False
        self._status = ("已选择当前常用对象；执行仍须经过原页面授权与确认。"
                        if selected else "目标状态已变化或无法复核；没有报告选择成功。")
        self.changed.emit()
        return bool(selected)

    @Slot(int, int, result=bool)
    def move(self, index: int, delta: int) -> bool:
        target = index + (-1 if delta < 0 else 1)
        if not 0 <= index < len(self._entries) or not 0 <= target < len(self._entries):
            return False
        updated = list(self._entries)
        updated[index], updated[target] = updated[target], updated[index]
        return self._persist(updated)

    @Slot(int, result=bool)
    def remove(self, index: int) -> bool:
        if not 0 <= index < len(self._entries):
            return False
        updated = list(self._entries)
        updated.pop(index)
        return self._persist(updated)

    @Slot(int, str, result=bool)
    def rename(self, index: int, label: str) -> bool:
        if not 0 <= index < len(self._entries) or not _valid_label(label):
            self._status = "名称不符合限制；没有更改收藏。"
            self.changed.emit()
            return False
        updated = list(self._entries)
        updated[index] = {**updated[index], "label": label.strip()}
        return self._persist(updated)

    @Slot(int, result="QVariantMap")
    def resolve(self, index: int) -> dict[str, object]:
        if not 0 <= index < len(self._entries):
            return {}
        return self._present(self._entries[index])

    @Slot()
    def refreshTargets(self) -> None:
        self._refresh_candidates()
        self.changed.emit()

    def _import_legacy_favorites(self, legacy_store) -> None:
        """Copy recognized V1 favorites once without mutating their source rows."""
        try:
            total = int(legacy_store.favorite_count())
            if total > MAX_FAVORITE_ENTRIES:
                self._status = (
                    f"V1 收藏共有 {total} 项，超过当前导入上限；原记录保持不变，未作部分迁移。"
                )
                return
            rows = list(legacy_store.favorites(limit=MAX_FAVORITE_ENTRIES + 1))
            if len(rows) != total:
                self._status = "V1 收藏列表读取不完整；原记录保持不变，没有迁移。"
                return
            imported: list[dict[str, str]] = []
            skipped = 0
            for row in rows:
                if not bool(row["enabled"]):
                    continue
                kind = str(row["target_type"])
                if kind not in {"application", "directory", "workspace", "skill"}:
                    skipped += 1
                    continue
                target_id = str(row["target_id"])
                if not _valid_id(target_id):
                    skipped += 1
                    continue
                imported.append({
                    "kind": kind, "target_id": target_id,
                    "label": self._safe_label(row["label"]),
                })
            normalized = _normalize_entries(imported)
            if normalized is None:
                self._status = "V1 收藏身份或字段不一致；原记录保持不变，没有迁移。"
                return
            if not normalized:
                if skipped:
                    self._status = (
                        f"未迁移 {skipped} 项旧版命令收藏；它们仍保留在 V1，不会被执行。"
                    )
                return
            result = self.store.save(normalized)
            if not result.success:
                self._status_code = result.status_code
                self._status = self._status_label(result.status_code) + " V1 原收藏未更改。"
                return
            self._entries = list(normalized)
            self._status_code = "loaded"
            self._status = (
                f"已将 {len(normalized)} 项旧版收藏复制到 V2；V1 原记录保留，收藏不改变权限。"
                + (f" {skipped} 项不支持的旧命令收藏仍留在 V1。" if skipped else "")
            )
        except Exception:
            self._status = "V1 收藏读取失败或状态未知；没有更改源记录，也没有部分迁移。"
