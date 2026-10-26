"""Versioned, bounded UI-only preferences stored outside the main database."""

from __future__ import annotations

import json
import os
import stat
import tempfile
from dataclasses import dataclass
from pathlib import Path

PREFERENCES_VERSION = 1
MAX_PREFERENCES_BYTES = 4096
SHORTCUT_IDS = ("diagnostics", "files", "apps", "workspace", "windows", "automation")
SHORTCUT_LABELS = {
    "diagnostics": "设备诊断",
    "files": "文件搜索",
    "apps": "应用与权限",
    "workspace": "工作空间",
    "windows": "运行窗口",
    "automation": "自动化规则",
}


@dataclass(frozen=True)
class UIPreferences:
    theme: str = "light"
    density: str = "standard"
    shortcut_order: tuple[str, ...] = SHORTCUT_IDS
    hidden_shortcuts: tuple[str, ...] = ()

    def validate(self) -> None:
        if type(self.theme) is not str or self.theme not in {"light", "dark"}:
            raise ValueError("主题值无效")
        if type(self.density) is not str or self.density not in {"standard", "compact"}:
            raise ValueError("内容密度值无效")
        if (type(self.shortcut_order) is not tuple
                or len(self.shortcut_order) != len(SHORTCUT_IDS)
                or any(type(item) is not str for item in self.shortcut_order)
                or set(self.shortcut_order) != set(SHORTCUT_IDS)):
            raise ValueError("快捷入口顺序必须是完整的内置入口清单")
        if (type(self.hidden_shortcuts) is not tuple
                or any(type(item) is not str for item in self.hidden_shortcuts)
                or len(set(self.hidden_shortcuts)) != len(self.hidden_shortcuts)
                or not set(self.hidden_shortcuts).issubset(SHORTCUT_IDS)):
            raise ValueError("隐藏入口必须来自内置清单且不能重复")


DEFAULT_PREFERENCES = UIPreferences()


class PreferenceFileError(ValueError):
    """A preference file is malformed, too large, or cannot be saved safely."""


def preferences_path(data_dir: Path) -> Path:
    return Path(data_dir) / "ui-preferences.json"


def _reject_duplicate_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise PreferenceFileError("偏好文件包含重复字段")
        result[key] = value
    return result


def decode_preferences(raw: bytes) -> UIPreferences:
    if not isinstance(raw, bytes) or len(raw) > MAX_PREFERENCES_BYTES:
        raise PreferenceFileError("偏好文件超过大小上限")
    try:
        value = json.loads(raw.decode("utf-8", errors="strict"), object_pairs_hook=_reject_duplicate_keys)
    except (UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise PreferenceFileError("偏好文件不是有效 UTF-8 JSON") from exc
    if type(value) is not dict or set(value) != {
        "version", "theme", "density", "shortcut_order", "hidden_shortcuts",
    }:
        raise PreferenceFileError("偏好文件字段不符合白名单")
    if type(value["version"]) is not int or value["version"] != PREFERENCES_VERSION:
        raise PreferenceFileError("偏好文件版本不受支持")
    if (type(value["theme"]) is not str or type(value["density"]) is not str
            or type(value["shortcut_order"]) is not list
            or type(value["hidden_shortcuts"]) is not list
            or any(type(item) is not str for item in value["shortcut_order"] + value["hidden_shortcuts"])):
        raise PreferenceFileError("偏好文件字段类型无效")
    preferences = UIPreferences(
        theme=value["theme"], density=value["density"],
        shortcut_order=tuple(value["shortcut_order"]),
        hidden_shortcuts=tuple(value["hidden_shortcuts"]),
    )
    try:
        preferences.validate()
    except ValueError as exc:
        raise PreferenceFileError(str(exc)) from exc
    return preferences


def load_preferences(path: Path) -> tuple[UIPreferences, str | None]:
    path = Path(path)
    descriptor = -1
    try:
        if path.is_symlink():
            return DEFAULT_PREFERENCES, "界面偏好路径不是普通文件；本次使用默认设置。"
        flags = os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
        descriptor = os.open(path, flags)
        if not stat.S_ISREG(os.fstat(descriptor).st_mode):
            os.close(descriptor)
            descriptor = -1
            return DEFAULT_PREFERENCES, "界面偏好路径不是普通文件；本次使用默认设置。"
        with os.fdopen(descriptor, "rb") as stream:
            descriptor = -1
            raw = stream.read(MAX_PREFERENCES_BYTES + 1)
    except FileNotFoundError:
        return DEFAULT_PREFERENCES, "尚无界面偏好文件；本次使用默认设置。"
    except OSError:
        return DEFAULT_PREFERENCES, "偏好文件无法读取；本次使用默认界面设置。"
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    try:
        return decode_preferences(raw), None
    except PreferenceFileError:
        return DEFAULT_PREFERENCES, "偏好文件格式无效或超出限制；本次使用默认界面设置。"


def encode_preferences(preferences: UIPreferences) -> bytes:
    preferences.validate()
    value = {
        "version": PREFERENCES_VERSION,
        "theme": preferences.theme,
        "density": preferences.density,
        "shortcut_order": list(preferences.shortcut_order),
        "hidden_shortcuts": list(preferences.hidden_shortcuts),
    }
    raw = (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")
    if len(raw) > MAX_PREFERENCES_BYTES:
        raise PreferenceFileError("偏好文件超过大小上限")
    return raw


def save_preferences(path: Path, preferences: UIPreferences) -> None:
    """Atomically replace a bounded UI preference file and verify the written value."""
    path = Path(path)
    raw = encode_preferences(preferences)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = -1
    temporary = None
    try:
        fd, temporary = tempfile.mkstemp(prefix=".ui-preferences-", suffix=".tmp", dir=path.parent)
        try:
            os.fchmod(fd, 0o600)
        except (AttributeError, OSError):
            pass
        with os.fdopen(fd, "wb") as stream:
            fd = -1
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        with Path(temporary).open("rb") as stream:
            saved = stream.read(MAX_PREFERENCES_BYTES + 1)
        if decode_preferences(saved) != preferences:
            raise PreferenceFileError("偏好文件回读校验失败")
        os.replace(temporary, path)
        temporary = None
    except (OSError, PreferenceFileError) as exc:
        raise PreferenceFileError("界面设置保存失败；未应用新设置。") from exc
    finally:
        if fd >= 0:
            os.close(fd)
        if temporary is not None:
            try:
                os.unlink(temporary)
            except OSError:
                pass


def apply_preferences(style, root, preferences: UIPreferences) -> None:
    """Apply preferences to the existing Tk theme; this creates no windows or workers."""
    preferences.validate()
    try:
        if "clam" in style.theme_names():
            style.theme_use("clam")
    except Exception:
        pass
    dark = preferences.theme == "dark"
    palette = {
        "bg": "#18212f" if dark else "#f4f7fb",
        "surface": "#222e3e" if dark else "#ffffff",
        "fg": "#e7edf5" if dark else "#1d2939",
        "muted": "#a8b4c4" if dark else "#64748b",
        "accent": "#4c8dce" if dark else "#d9e9fb",
        "field": "#101722" if dark else "#ffffff",
    }
    pad = (5, 2) if preferences.density == "compact" else (9, 5)
    try:
        root.configure(background=palette["bg"])
    except Exception:
        pass
    # Tk's option database also covers classic widgets created later by the
    # existing module windows; ttk styles below cover themed controls.
    try:
        for pattern, color in (
            ("*Background", palette["bg"]), ("*Foreground", palette["fg"]),
            ("*Entry.Background", palette["field"]), ("*Text.Background", palette["field"]),
            ("*Listbox.Background", palette["surface"]), ("*Canvas.Background", palette["bg"]),
            ("*selectBackground", palette["accent"]), ("*insertBackground", palette["fg"]),
        ):
            root.option_add(pattern, color, "userDefault")
    except Exception:
        pass
    style.configure(".", background=palette["bg"], foreground=palette["fg"], font=("Segoe UI", 10))
    style.configure("TFrame", background=palette["bg"])
    style.configure("TLabel", background=palette["bg"], foreground=palette["fg"])
    style.configure("TButton", background=palette["surface"], foreground=palette["fg"], padding=pad)
    style.configure("TCheckbutton", background=palette["bg"], foreground=palette["fg"], padding=pad)
    style.configure("TRadiobutton", background=palette["bg"], foreground=palette["fg"], padding=pad)
    style.configure("TEntry", fieldbackground=palette["field"], foreground=palette["fg"], padding=pad)
    style.configure("TCombobox", fieldbackground=palette["field"], foreground=palette["fg"], padding=pad)
    style.configure("TLabelframe", background=palette["bg"], foreground=palette["fg"])
    style.configure("TLabelframe.Label", background=palette["bg"], foreground=palette["fg"])
    style.configure("Treeview", background=palette["surface"], fieldbackground=palette["surface"], foreground=palette["fg"])
    style.map("TButton", background=[("active", palette["accent"])])
    # Existing app-specific styles are used by the dashboard and updated together.
    style.configure("SB.TFrame", background=palette["bg"])
    style.configure("SB.Card.TLabelframe", background=palette["surface"], padding=pad)
    style.configure("SB.Card.TLabelframe.Label", background=palette["bg"], foreground=palette["fg"])
    style.configure("SB.Title.TLabel", background=palette["bg"], foreground=palette["fg"])
    style.configure("SB.Subtitle.TLabel", background=palette["bg"], foreground=palette["muted"])
    style.configure("SB.Value.TLabel", background=palette["bg"], foreground=palette["fg"])
    try:
        from tkinter import ttk

        pending = list(root.winfo_children())
        while pending:
            widget = pending.pop()
            try:
                pending.extend(widget.winfo_children())
            except Exception:
                pass
            if isinstance(widget, ttk.Widget):
                continue
            try:
                widget_class = widget.winfo_class()
                if widget_class in {"Frame", "Label", "Button", "Entry", "Listbox", "Text", "Canvas", "Toplevel"}:
                    widget.configure(background=palette["surface"] if widget_class in {"Listbox", "Text", "Entry"} else palette["bg"])
                if widget_class in {"Label", "Button", "Entry", "Listbox", "Text"}:
                    widget.configure(foreground=palette["fg"])
                if widget_class in {"Entry", "Text"}:
                    widget.configure(insertbackground=palette["fg"])
            except Exception:
                pass
    except Exception:
        pass

