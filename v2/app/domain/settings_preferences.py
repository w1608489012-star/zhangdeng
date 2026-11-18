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

    @Property(str, notify=themeChanged)
    def theme(self) -> str:
        return self._theme

    @Property(str, notify=densityChanged)
    def density(self) -> str:
        return self._density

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
        return self._save_current()


