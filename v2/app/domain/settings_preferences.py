"""V2-only persistent storage for harmless interface preferences."""

from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
import tempfile
from typing import Callable, Mapping

from PySide6.QtCore import QObject, Property, Signal, Slot


SCHEMA_VERSION = 1
DEFAULT_THEME = "light"
DEFAULT_DENSITY = "standard"
VALID_THEMES = frozenset({"light", "dark"})
VALID_DENSITIES = frozenset({"standard", "compact"})
PREFERENCE_FILENAME = "preferences.json"
PREFERENCE_DIRECTORY = "ZhangdengV2-Lab"
SHORTCUT_FILENAME = "shortcuts.json"
SHORTCUT_SCHEMA_VERSION = 1
DEFAULT_OPEN_SHORTCUT = "Ctrl+K"
DEFAULT_CLOSE_SHORTCUT = "Escape"
MAX_SHORTCUT_BYTES = 1024
_SHIFTED_DIGIT_SYMBOLS = {
    "0": ")", "1": "!", "2": "@", "3": "#", "4": "$",
    "5": "%", "6": "^", "7": "&", "8": "*", "9": "(",
}


def normalize_app_shortcut(value: object, *, action: str) -> str | None:
    """Accept a narrow, app-local single-stroke shortcut vocabulary."""
    if action not in {"open_palette", "close_palette"} or not isinstance(value, str):
        return None
    parts = [part.strip().lower() for part in value.split("+")]
    if not parts or any(not part for part in parts):
        return None
    key_aliases = {"esc": "Escape", "escape": "Escape", "space": "Space",
                   "enter": "Enter", "tab": "Tab", "backspace": "Backspace",
                   "delete": "Delete"}
    modifiers = {"ctrl": "Ctrl", "control": "Ctrl", "alt": "Alt", "shift": "Shift"}
    key_part = parts[-1]
    modifier_parts = parts[:-1]
    if any(part not in modifiers for part in modifier_parts):
        return None
    canonical_modifiers = [modifiers[part] for part in modifier_parts]
    if len(set(canonical_modifiers)) != len(canonical_modifiers):
        return None
    key: str | None = key_aliases.get(key_part)
    if key is None and len(key_part) == 1 and key_part.isascii() and key_part.isalnum():
        key = key_part.upper()
    if key is None and key_part.startswith("f") and key_part[1:].isdigit():
        number = int(key_part[1:])
        if 1 <= number <= 12:
            key = f"F{number}"
    if key is None:
        return None
    if key == "Escape" and not canonical_modifiers and action == "close_palette":
        return key
    # Bare typing keys must remain available to forms; app shortcuts require Ctrl/Alt.
    if not ({"Ctrl", "Alt"} & set(canonical_modifiers)):
        return None
    if key == "F4" and "Alt" in canonical_modifiers:
        return None
    canonical = "+".join([*canonical_modifiers, key])
    reserved = {"Ctrl+C", "Ctrl+V", "Ctrl+X", "Ctrl+A", "Ctrl+Z", "Ctrl+Y",
                "Ctrl+S", "Ctrl+P", "Ctrl+W", "Ctrl+Q", "Ctrl+N", "Ctrl+O",
                "Ctrl+F", "Ctrl+Shift+Space", "Alt+F4", "Ctrl+Alt+Delete"}
    if canonical in reserved:
        return None
    return canonical


def shortcut_sequences_for(value: str) -> list[str]:
    """Include Qt's shifted-symbol keycode form for modified digit shortcuts."""
    canonical = str(value)
    parts = canonical.split("+")
    aliases = [canonical]
    if len(parts) >= 3 and "Shift" in parts[:-1] and parts[-1] in _SHIFTED_DIGIT_SYMBOLS:
        shifted_parts = parts[:]
        shifted_parts[-1] = _SHIFTED_DIGIT_SYMBOLS[parts[-1]]
        alias = "+".join(shifted_parts)
        if alias != canonical:
            aliases.append(alias)
    return aliases


class ShortcutPreferenceStore:
    """Separate, bounded JSON file for app-window shortcuts; never registers OS hotkeys."""

    def __init__(self, root_dir: Path | str | None):
        self.root_dir = Path(root_dir) if root_dir is not None else None
        self.path = self.root_dir / SHORTCUT_FILENAME if self.root_dir is not None else None
        self.status_code = "missing"

    def load(self) -> tuple[str, str, str]:
        if self.path is None:
            self.status_code = "path_unavailable"
            return DEFAULT_OPEN_SHORTCUT, DEFAULT_CLOSE_SHORTCUT, self.status_code
        try:
            with self.path.open("rb") as stream:
                raw = stream.read(MAX_SHORTCUT_BYTES + 1)
        except FileNotFoundError:
            self.status_code = "missing"
            return DEFAULT_OPEN_SHORTCUT, DEFAULT_CLOSE_SHORTCUT, self.status_code
        except OSError:
            self.status_code = "unreadable"
            return DEFAULT_OPEN_SHORTCUT, DEFAULT_CLOSE_SHORTCUT, self.status_code
        if len(raw) > MAX_SHORTCUT_BYTES:
            self.status_code = "too_large"
            return DEFAULT_OPEN_SHORTCUT, DEFAULT_CLOSE_SHORTCUT, self.status_code
        try:
            document = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object)
        except (UnicodeDecodeError, json.JSONDecodeError, _DuplicateKeyError):
            self.status_code = "corrupt"
            return DEFAULT_OPEN_SHORTCUT, DEFAULT_CLOSE_SHORTCUT, self.status_code
        if not isinstance(document, dict) or set(document) != {
            "schema_version", "open_palette", "close_palette"
        } or type(document.get("schema_version")) is not int or document["schema_version"] != SHORTCUT_SCHEMA_VERSION:
            self.status_code = "invalid_fields"
            return DEFAULT_OPEN_SHORTCUT, DEFAULT_CLOSE_SHORTCUT, self.status_code
        opened = normalize_app_shortcut(document["open_palette"], action="open_palette")
        closed = normalize_app_shortcut(document["close_palette"], action="close_palette")
        if opened is None or closed is None or opened.casefold() == closed.casefold():
            self.status_code = "invalid_fields"
            return DEFAULT_OPEN_SHORTCUT, DEFAULT_CLOSE_SHORTCUT, self.status_code
        self.status_code = "loaded"
        return opened, closed, self.status_code

    def save(self, open_palette: str, close_palette: str) -> tuple[bool, str, str, str]:
        opened = normalize_app_shortcut(open_palette, action="open_palette")
        closed = normalize_app_shortcut(close_palette, action="close_palette")
        if opened is None or closed is None or opened.casefold() == closed.casefold():
            return False, open_palette, close_palette, "invalid_fields"
        if self.path is None or self.root_dir is None:
            return False, opened, closed, "path_unavailable"
        raw = (json.dumps({"schema_version": SHORTCUT_SCHEMA_VERSION,
                           "open_palette": opened, "close_palette": closed},
                          ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
        if len(raw) > MAX_SHORTCUT_BYTES:
            return False, opened, closed, "too_large"
        temporary: str | None = None
        try:
            self.root_dir.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(mode="wb", dir=self.root_dir,
                    prefix=".shortcuts-", suffix=".tmp", delete=False) as stream:
                temporary = stream.name
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, self.path)
            temporary = None
            self.status_code = "saved"
            return True, opened, closed, self.status_code
        except OSError:
            self.status_code = "save_failed"
            return False, opened, closed, self.status_code
        finally:
            if temporary is not None:
                try:
                    Path(temporary).unlink(missing_ok=True)
                except OSError:
                    pass


@dataclass(frozen=True)
class PreferenceLoadResult:
    theme: str
    density: str
    status_code: str


@dataclass(frozen=True)
class PreferenceSaveResult:
    success: bool
    status_code: str


class _DuplicateKeyError(ValueError):
    pass


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise _DuplicateKeyError("duplicate preference key")
        result[key] = value
    return result


def _reject_constant(value):
    raise ValueError(f"nonstandard JSON constant: {value}")


class PreferenceStore:
    """Read/write the strict three-field V2 preference document."""

    MAX_BYTES = 1024

    def __init__(
        self,
        root_dir: Path | str | None = None,
        *,
        env: Mapping[str, str] | None = None,
        replace_func: Callable[[str, str], None] = os.replace,
    ):
        if root_dir is not None:
            self.root_dir: Path | None = Path(root_dir)
        else:
            source = os.environ if env is None else env
            local_app_data = source.get("LOCALAPPDATA")
            self.root_dir = (
                Path(local_app_data) / PREFERENCE_DIRECTORY
                if local_app_data
                else None
            )
        self.path: Path | None = (
            self.root_dir / PREFERENCE_FILENAME if self.root_dir is not None else None
        )
        self._replace_func = replace_func

    def load(self) -> PreferenceLoadResult:
        if self.path is None:
            return self._defaults("path_unavailable")
        try:
            with self.path.open("rb") as stream:
                content = stream.read(self.MAX_BYTES + 1)
        except FileNotFoundError:
            return self._defaults("missing")
        except OSError:
            return self._defaults("unreadable")

        if len(content) > self.MAX_BYTES:
            return self._defaults("too_large")
        try:
            decoded = content.decode("utf-8")
            document = json.loads(
                decoded,
                object_pairs_hook=_unique_object,
                parse_constant=_reject_constant,
            )
        except _DuplicateKeyError:
            return self._defaults("corrupt")
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError):
            return self._defaults("corrupt")

        if not isinstance(document, dict):
            return self._defaults("invalid_fields")
        if set(document) != {"schema_version", "theme", "density"}:
            return self._defaults("invalid_fields")
        version = document["schema_version"]
        if isinstance(version, bool) or not isinstance(version, int):
            return self._defaults("invalid_fields")
        if version != SCHEMA_VERSION:
            return self._defaults("unsupported_version")
        theme = document["theme"]
        density = document["density"]
        if not isinstance(theme, str) or theme not in VALID_THEMES or not isinstance(density, str) or density not in VALID_DENSITIES:
            return self._defaults("invalid_fields")
        return PreferenceLoadResult(theme, density, "loaded")

    @staticmethod
    def _defaults(status_code: str) -> PreferenceLoadResult:
        return PreferenceLoadResult(DEFAULT_THEME, DEFAULT_DENSITY, status_code)

    def save(self, theme: str, density: str) -> PreferenceSaveResult:
        if not isinstance(theme, str) or theme not in VALID_THEMES or not isinstance(density, str) or density not in VALID_DENSITIES:
            return PreferenceSaveResult(False, "invalid_fields")
        if self.path is None or self.root_dir is None:
            return PreferenceSaveResult(False, "path_unavailable")

        document = {
            "schema_version": SCHEMA_VERSION,
            "theme": theme,
            "density": density,
        }
        content = (
            json.dumps(document, ensure_ascii=False, separators=(",", ":")) + "\n"
        ).encode("utf-8")
        if len(content) > self.MAX_BYTES:
            return PreferenceSaveResult(False, "too_large")

        temporary_path: str | None = None
        try:
            self.root_dir.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(
                mode="wb",
                dir=self.root_dir,
                prefix=".preferences-",
                suffix=".tmp",
                delete=False,
            ) as stream:
                temporary_path = stream.name
                stream.write(content)
                stream.flush()
                os.fsync(stream.fileno())
            self._replace_func(temporary_path, str(self.path))
            temporary_path = None
            return PreferenceSaveResult(True, "saved")
        except OSError:
            return PreferenceSaveResult(False, "save_failed")
        finally:
            if temporary_path is not None:
                try:
                    Path(temporary_path).unlink(missing_ok=True)
                except OSError:
                    pass


class SettingsPreferenceService(QObject):
    """Qt bridge for explicit preference changes and truthful persistence state."""

    themeChanged = Signal(str)
    densityChanged = Signal(str)
    storageChanged = Signal()
    shortcutsChanged = Signal()

    def __init__(
        self,
        store: PreferenceStore | None = None,
        parent: QObject | None = None,
    ):
        super().__init__(parent)
        self.store = store or PreferenceStore()
        loaded = self.store.load()
        self._theme = loaded.theme
        self._density = loaded.density
        self._status_code = loaded.status_code
        self.shortcut_store = ShortcutPreferenceStore(self.store.root_dir)
        (self._open_palette_shortcut, self._close_palette_shortcut,
         self._shortcut_status_code) = self.shortcut_store.load()

    @Property(str, notify=themeChanged)
    def theme(self) -> str:
        return self._theme

    @Property(str, notify=densityChanged)
    def density(self) -> str:
        return self._density

    @Property(str, notify=shortcutsChanged)
    def openPaletteShortcut(self) -> str:
        return self._open_palette_shortcut

    @Property("QVariantList", notify=shortcutsChanged)
    def openPaletteShortcutSequences(self) -> list[str]:
        return shortcut_sequences_for(self._open_palette_shortcut)

    @Property(str, notify=shortcutsChanged)
    def closePaletteShortcut(self) -> str:
        return self._close_palette_shortcut

    @Property(str, notify=shortcutsChanged)
    def shortcutStatusCode(self) -> str:
        return self._shortcut_status_code

    @Property(str, notify=shortcutsChanged)
    def shortcutStatus(self) -> str:
        return {
            "missing": "快捷键文件尚不存在；当前使用应用内默认组合。",
            "loaded": "已读取 V2 专属应用内快捷键；不注册系统全局热键。",
            "saved": "快捷键已保存并应用于当前掌灯窗口。",
            "path_unavailable": "快捷键目录不可用；当前窗口组合未更改。",
            "unreadable": "快捷键文件无法读取；使用安全默认值。",
            "corrupt": "快捷键文件损坏；使用安全默认值并保留原文件。",
            "invalid_fields": "快捷键字段无效或冲突；使用安全默认值并保留原文件。",
            "too_large": "快捷键文件超过限制；使用安全默认值并保留原文件。",
            "save_failed": "快捷键未保存；当前窗口仍使用上一次已应用组合。",
        }.get(self._shortcut_status_code, "快捷键状态未知；当前窗口保持原组合。")

    @Property(str, notify=storageChanged)
    def statusCode(self) -> str:
        return self._status_code

    @Property(str, notify=storageChanged)
    def sessionStatus(self) -> str:
        theme = "深色" if self._theme == "dark" else "浅色"
        density = "紧凑" if self._density == "compact" else "标准"
        return f"本次窗口：{theme} / {density}"

    @Property(str, notify=storageChanged)
    def diskStatus(self) -> str:
        labels = {
            "missing": "磁盘：未找到已保存值，当前使用默认值",
            "loaded": "磁盘：已从 V2 专属偏好文件读取",
            "saved": "磁盘：已保存到 V2 专属偏好文件",
            "corrupt": "磁盘：文件格式损坏，已安全回退到默认值",
            "unsupported_version": "磁盘：配置版本不支持，已安全回退到默认值",
            "invalid_fields": "磁盘：配置字段不合法，已安全回退到默认值",
            "too_large": "磁盘：文件超出读取限制，已安全回退到默认值",
            "unreadable": "磁盘：文件无法访问，已安全回退到默认值",
            "path_unavailable": "磁盘：本机应用数据目录不可用，当前使用会话值",
            "save_failed": "磁盘：保存失败",
        }
        return labels.get(self._status_code, "磁盘：状态未知")

    @Property(str, notify=storageChanged)
    def nextLaunchStatus(self) -> str:
        if self._status_code in {"loaded", "saved"}:
            return "下次启动可从 V2 专属偏好文件恢复当前值"
        if self._status_code == "missing":
            return "当前使用浅色/标准默认值；下次启动仍使用默认值"
        if self._status_code == "save_failed":
            return "本次已生效，未能保存到下次启动"
        if self._status_code == "path_unavailable":
            return "本次会话可用；偏好目录不可用，未能保存到下次启动"
        return "当前会话已使用默认值；下次启动将重新读取并安全回退"

    @Property(str, notify=storageChanged)
    def feedback(self) -> str:
        if self._status_code == "loaded":
            return "已载入本机 V2 界面偏好。"
        if self._status_code == "saved":
            return "界面偏好已保存；下次启动可恢复。"
        if self._status_code == "save_failed":
            return "本次已生效，未能保存到下次启动。"
        if self._status_code == "missing":
            return "没有已保存偏好；本次使用浅色/标准默认值。"
        if self._status_code == "path_unavailable":
            return "无法使用本机 V2 偏好目录；当前会话仍可调整。"
        return "偏好读取遇到问题，已安全回退到浅色/标准；可在本次会话继续调整。"

    def _save_current(self) -> bool:
        result = self.store.save(self._theme, self._density)
        self._status_code = "saved" if result.success else "save_failed"
        self.storageChanged.emit()
        return result.success

    @Slot(str, str, result="QVariantMap")
    def validateShortcuts(self, open_palette: str, close_palette: str) -> dict[str, object]:
        opened = normalize_app_shortcut(open_palette, action="open_palette")
        closed = normalize_app_shortcut(close_palette, action="close_palette")
        if opened is None or closed is None:
            return {"success": False, "message": "快捷键格式不受支持；未注册或保存。"}
        if opened.casefold() == closed.casefold():
            return {"success": False, "message": "存在冲突：两个掌灯操作不能使用同一组合。"}
        return {"success": True, "open": opened, "close": closed,
                "message": "没有冲突；保存前仍只是草稿，快捷键仅作用于掌灯窗口。"}

    @Slot(str, str, result=bool)
    def saveShortcuts(self, open_palette: str, close_palette: str) -> bool:
        valid = self.validateShortcuts(open_palette, close_palette)
        if not valid["success"]:
            self._shortcut_status_code = "invalid_fields"
            self.shortcutsChanged.emit()
            return False
        result, opened, closed, status = self.shortcut_store.save(
            str(valid["open"]), str(valid["close"]),
        )
        self._shortcut_status_code = status
        if result:
            self._open_palette_shortcut = opened
            self._close_palette_shortcut = closed
        self.shortcutsChanged.emit()
        return bool(result)

    @Slot(str, result=bool)
    def setTheme(self, value: str) -> bool:
        if value not in VALID_THEMES:
            return False
        if value == self._theme:
            return True
        self._theme = value
        self.themeChanged.emit(value)
        return self._save_current()

    @Slot(str, result=bool)
    def setDensity(self, value: str) -> bool:
        if value not in VALID_DENSITIES:
            return False
        if value == self._density:
            return True
        self._density = value
        self.densityChanged.emit(value)
        return self._save_current()

    @Slot(result=bool)
    def restoreDefaults(self) -> bool:
        if self._theme != DEFAULT_THEME:
            self._theme = DEFAULT_THEME
            self.themeChanged.emit(self._theme)
        if self._density != DEFAULT_DENSITY:
            self._density = DEFAULT_DENSITY
            self.densityChanged.emit(self._density)
        appearance_saved = self._save_current()
        shortcuts_saved = self.saveShortcuts(DEFAULT_OPEN_SHORTCUT, DEFAULT_CLOSE_SHORTCUT)
        return bool(appearance_saved and shortcuts_saved)
