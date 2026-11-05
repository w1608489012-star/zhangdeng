"""Versioned, bounded UI-only preferences stored outside the main database."""

from __future__ import annotations

import json
import math
import os
import re
import stat
import tempfile
from dataclasses import dataclass
from pathlib import Path

from .s1_ui_theme import (
    FONT_BODY_PT,
    FONT_DETAIL_PT,
    FONT_SECTION_PT,
    FONT_TITLE_PT,
    font_family_for,
    tokens_for_theme,
)

PREFERENCES_VERSION = 2
LEGACY_PREFERENCES_VERSION = 1
MAX_PREFERENCES_BYTES = 4096
THEME_MODES = ("light", "dark", "sunrise_sunset")
_IANA_TIMEZONE_PATTERN = re.compile(r"^[A-Za-z0-9._+-]+(?:/[A-Za-z0-9._+-]+)*$")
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
    # This four-field structure is retained for existing callers and V1 data.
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


@dataclass(frozen=True)
class ScheduledUIPreferences(UIPreferences):
    """V2 UI preferences; effective theme stays light/dark in the base type."""
    theme_mode: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    timezone: str | None = None

    def __post_init__(self) -> None:
        if self.theme_mode is None:
            object.__setattr__(self, "theme_mode", self.theme)

    def validate(self) -> None:
        super().validate()
        if type(self.theme_mode) is not str or self.theme_mode not in THEME_MODES:
            raise ValueError("主题选择方式无效")
        if self.theme_mode in {"light", "dark"} and self.theme_mode != self.theme:
            raise ValueError("手动主题选择与当前生效主题不一致")
        coordinates = (self.latitude, self.longitude, self.timezone)
        if any(value is not None for value in coordinates) and not all(value is not None for value in coordinates):
            raise ValueError("自动主题地区必须同时包含纬度、经度和时区")
        if self.latitude is not None:
            for value, minimum, maximum, label in (
                (self.latitude, -90.0, 90.0, "纬度"),
                (self.longitude, -180.0, 180.0, "经度"),
            ):
                if type(value) not in (int, float) or not math.isfinite(value) or not minimum <= value <= maximum:
                    raise ValueError(f"{label}必须是有效坐标")
            if (type(self.timezone) is not str or len(self.timezone) > 100
                    or not _IANA_TIMEZONE_PATTERN.fullmatch(self.timezone)
                    or any(part in {"", ".", ".."} for part in self.timezone.split("/"))):
                raise ValueError("时区必须是有效的 IANA 名称")


def theme_mode_of(preferences: UIPreferences) -> str:
    return getattr(preferences, "theme_mode", preferences.theme)


def solar_location_of(preferences: UIPreferences) -> tuple[float | None, float | None, str | None]:
    return (
        getattr(preferences, "latitude", None),
        getattr(preferences, "longitude", None),
        getattr(preferences, "timezone", None),
    )


def as_scheduled_preferences(preferences: UIPreferences) -> ScheduledUIPreferences:
    if isinstance(preferences, ScheduledUIPreferences):
        return preferences
    return ScheduledUIPreferences(
        theme=preferences.theme,
        density=preferences.density,
        shortcut_order=preferences.shortcut_order,
        hidden_shortcuts=preferences.hidden_shortcuts,
        theme_mode=preferences.theme,
    )


def replace_preferences(preferences: UIPreferences, **changes) -> ScheduledUIPreferences:
    """Update UI preferences while preserving any V2 schedule fields."""
    from dataclasses import replace

    return replace(as_scheduled_preferences(preferences), **changes)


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


def _reject_json_constant(value: str):
    raise PreferenceFileError(f"偏好文件包含无效数值：{value}")


def decode_preferences(raw: bytes) -> UIPreferences:
    if not isinstance(raw, bytes) or len(raw) > MAX_PREFERENCES_BYTES:
        raise PreferenceFileError("偏好文件超过大小上限")
    try:
        value = json.loads(
            raw.decode("utf-8", errors="strict"),
            object_pairs_hook=_reject_duplicate_keys,
            parse_constant=_reject_json_constant,
        )
    except (UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise PreferenceFileError("偏好文件不是有效 UTF-8 JSON") from exc
    if type(value) is not dict:
        raise PreferenceFileError("偏好文件字段不符合白名单")
    version = value.get("version")
    if type(version) is not int:
        raise PreferenceFileError("偏好文件版本不受支持")
    legacy_fields = {
        "version", "theme", "density", "shortcut_order", "hidden_shortcuts",
    }
    current_fields = legacy_fields | {
        "theme_mode", "latitude", "longitude", "timezone",
    }
    if version == LEGACY_PREFERENCES_VERSION:
        if set(value) != legacy_fields:
            raise PreferenceFileError("偏好文件字段不符合白名单")
        theme_mode = value.get("theme")
        latitude = longitude = timezone = None
    elif version == PREFERENCES_VERSION:
        if set(value) != current_fields:
            raise PreferenceFileError("偏好文件字段不符合白名单")
        theme_mode = value.get("theme_mode")
        latitude = value.get("latitude")
        longitude = value.get("longitude")
        timezone = value.get("timezone")
    else:
        raise PreferenceFileError("偏好文件版本不受支持")

    if (type(value["theme"]) is not str or type(value["density"]) is not str
            or type(value["shortcut_order"]) is not list
            or type(value["hidden_shortcuts"]) is not list
            or any(type(item) is not str for item in value["shortcut_order"] + value["hidden_shortcuts"])):
        raise PreferenceFileError("偏好文件字段类型无效")
    if version == PREFERENCES_VERSION:
        if (type(theme_mode) is not str
                or any(item is not None and type(item) not in (int, float)
                       for item in (latitude, longitude))
                or type(latitude) is bool or type(longitude) is bool
                or (timezone is not None and type(timezone) is not str)):
            raise PreferenceFileError("偏好文件字段类型无效")

    preference_type = UIPreferences if version == LEGACY_PREFERENCES_VERSION else ScheduledUIPreferences
    if version == LEGACY_PREFERENCES_VERSION:
        preferences = preference_type(
            theme=value["theme"], density=value["density"],
            shortcut_order=tuple(value["shortcut_order"]),
            hidden_shortcuts=tuple(value["hidden_shortcuts"]),
        )
    else:
        preferences = preference_type(
            theme=value["theme"], density=value["density"],
            shortcut_order=tuple(value["shortcut_order"]),
            hidden_shortcuts=tuple(value["hidden_shortcuts"]),
            theme_mode=theme_mode,
            latitude=latitude,
            longitude=longitude,
            timezone=timezone,
        )
    try:
        preferences.validate()
    except (ValueError, TypeError) as exc:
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
    common = {
        "theme": preferences.theme,
        "density": preferences.density,
        "shortcut_order": list(preferences.shortcut_order),
        "hidden_shortcuts": list(preferences.hidden_shortcuts),
    }
    if not isinstance(preferences, ScheduledUIPreferences):
        # Keep ordinary/manual preferences in the exact strict V1 shape.
        value = {"version": LEGACY_PREFERENCES_VERSION, **common}
    else:
        latitude, longitude, timezone_name = solar_location_of(preferences)
        value = {
            "version": PREFERENCES_VERSION,
            **common,
            "theme_mode": theme_mode_of(preferences),
            "latitude": latitude,
            "longitude": longitude,
            "timezone": timezone_name,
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


def ui_palette(preferences: UIPreferences) -> dict[str, str]:
    """Return the shared semantic palette used by all Tk pages."""
    preferences.validate()
    tokens = tokens_for_theme(preferences.theme)
    return {
        "bg": tokens.window_bg,
        "surface": tokens.surface,
        "fg": tokens.text,
        "muted": tokens.muted,
        "accent": tokens.selection_bg,
        "accent_fg": tokens.selection_fg,
        "hover": "#324157" if preferences.theme == "dark" else "#E8EEF9",
        "primary_hover": "#9BADEF" if preferences.theme == "dark" else "#415FC9",
        "field": tokens.field,
        "border": tokens.border,
        "focus": tokens.focus,
        "success": tokens.success,
        "warning": tokens.warning,
        "error": tokens.error,
    }


def configure_ui_styles(style, preferences: UIPreferences, font_family: str | None = None) -> None:
    """Apply shared typography, color, focus, and density to existing ttk styles."""
    preferences.validate()
    palette = ui_palette(preferences)
    if not font_family:
        try:
            font_family = font_family_for(style.master)
        except Exception:
            font_family = "TkDefaultFont"
    body_font = (font_family, FONT_BODY_PT)
    detail_font = (font_family, FONT_DETAIL_PT)
    pad = (5, 2) if preferences.density == "compact" else (9, 5)
    rowheight = 27 if preferences.density == "compact" else 33
    try:
        if "clam" in style.theme_names() and style.theme_use() != "clam":
            style.theme_use("clam")
    except Exception:
        pass

    style.configure(".", background=palette["bg"], foreground=palette["fg"], font=body_font)
    style.configure("TFrame", background=palette["bg"])
    style.configure("TLabel", background=palette["bg"], foreground=palette["fg"], font=body_font)
    style.configure(
        "TButton", background=palette["surface"], foreground=palette["fg"],
        bordercolor=palette["border"], focuscolor=palette["focus"],
        focusthickness=2, borderwidth=1, relief="flat", padding=pad, font=body_font,
    )
    style.map(
        "TButton",
        background=[("disabled", palette["surface"]), ("pressed", palette["accent"]),
                    ("active", palette["hover"])],
        foreground=[("disabled", palette["muted"]), ("pressed", palette["accent_fg"]),
                    ("active", palette["fg"])],
        bordercolor=[("focus", palette["focus"]), ("pressed", palette["focus"])],
    )
    for style_name in ("TCheckbutton", "TRadiobutton"):
        style.configure(
            style_name, background=palette["bg"], foreground=palette["fg"],
            focuscolor=palette["focus"], focusthickness=2, padding=pad, font=body_font,
        )
        style.map(
            style_name,
            background=[("active", palette["bg"])],
            foreground=[("disabled", palette["muted"]), ("active", palette["fg"])],
        )
    style.configure(
        "TEntry", fieldbackground=palette["field"], foreground=palette["fg"],
        bordercolor=palette["border"], focuscolor=palette["focus"],
        focusthickness=2, padding=pad, font=body_font,
    )
    style.map(
        "TEntry",
        fieldbackground=[("disabled", palette["surface"]), ("readonly", palette["surface"])],
        foreground=[("disabled", palette["muted"])],
        bordercolor=[("focus", palette["focus"])],
    )
    style.configure(
        "TCombobox", fieldbackground=palette["field"], foreground=palette["fg"],
        background=palette["surface"], bordercolor=palette["border"],
        focuscolor=palette["focus"], padding=pad, font=body_font,
    )
    style.map(
        "TCombobox",
        fieldbackground=[("disabled", palette["surface"]), ("readonly", palette["field"])],
        foreground=[("disabled", palette["muted"]), ("readonly", palette["fg"])],
        selectbackground=[("readonly", palette["accent"])],
        selectforeground=[("readonly", palette["accent_fg"])],
        bordercolor=[("focus", palette["focus"])],
    )
    style.configure(
        "TLabelframe", background=palette["bg"], foreground=palette["fg"],
        bordercolor=palette["border"], borderwidth=0, relief="flat", padding=pad,
    )
    style.configure(
        "TLabelframe.Label", background=palette["bg"], foreground=palette["fg"],
        font=(font_family, FONT_DETAIL_PT, "bold"),
    )
    style.configure(
        "Treeview", background=palette["surface"], fieldbackground=palette["surface"],
        foreground=palette["fg"], rowheight=rowheight, font=body_font,
        bordercolor=palette["border"], borderwidth=0, relief="flat",
        focuscolor=palette["focus"], focusthickness=2,
    )
    style.map(
        "Treeview",
        background=[("selected", palette["accent"])],
        foreground=[("selected", palette["accent_fg"])],
        bordercolor=[("focus", palette["focus"])],
    )
    style.configure(
        "Treeview.Heading", background=palette["bg"], foreground=palette["fg"],
        font=(font_family, FONT_DETAIL_PT, "bold"), padding=(10, 7),
        borderwidth=0, relief="flat", bordercolor=palette["border"],
    )
    style.map(
        "Treeview.Heading",
        background=[("active", palette["hover"])],
        foreground=[("active", palette["fg"])],
    )
    style.configure(
        "TNotebook", background=palette["bg"], bordercolor=palette["border"],
        borderwidth=0, relief="flat",
    )
    style.configure(
        "TNotebook.Tab", background=palette["surface"], foreground=palette["fg"],
        padding=(10, 7) if preferences.density == "compact" else (14, 9),
        font=body_font, borderwidth=0, relief="flat",
        focuscolor=palette["focus"], focusthickness=2,
    )
    style.map(
        "TNotebook.Tab",
        background=[("selected", palette["bg"]), ("active", palette["hover"])],
        foreground=[("selected", palette["fg"]), ("active", palette["fg"])],
        bordercolor=[("focus", palette["focus"])],
    )
    style.configure(
        "Horizontal.TProgressbar", background=palette["focus"],
        troughcolor=palette["surface"],
    )

    style.configure("SB.TFrame", background=palette["bg"])
    style.configure("SB.CardInner.TFrame", background=palette["surface"])
    style.configure("SB.Paned.TPanedwindow", background=palette["bg"], borderwidth=0, relief="flat")
    style.configure(
        "SB.Title.TLabel", background=palette["bg"], foreground=palette["fg"],
        font=(font_family, FONT_TITLE_PT, "bold"),
    )
    style.configure(
        "SB.PageTitle.TLabel", background=palette["bg"], foreground=palette["fg"],
        font=(font_family, FONT_TITLE_PT, "bold"),
    )
    style.configure(
        "SB.Section.TLabel", background=palette["bg"], foreground=palette["fg"],
        font=(font_family, FONT_SECTION_PT, "bold"),
    )
    style.configure(
        "SB.Subtitle.TLabel", background=palette["bg"], foreground=palette["muted"],
        font=body_font,
    )
    style.configure(
        "SB.Value.TLabel", background=palette["surface"], foreground=palette["fg"],
        font=(font_family, FONT_SECTION_PT, "bold"),
    )
    style.configure("SB.Body.TLabel", background=palette["surface"], foreground=palette["fg"], font=body_font)
    style.configure("SB.Muted.TLabel", background=palette["surface"], foreground=palette["muted"], font=detail_font)
    style.configure("SB.Subdued.TLabel", background=palette["bg"], foreground=palette["muted"], font=detail_font)
    style.configure(
        "SB.Card.TLabelframe", background=palette["surface"], foreground=palette["fg"],
        padding=pad, bordercolor=palette["border"], borderwidth=0, relief="flat",
    )
    style.configure(
        "SB.Card.TLabelframe.Label", background=palette["surface"],
        foreground=palette["fg"], font=(font_family, FONT_DETAIL_PT, "bold"),
    )
    style.configure(
        "SB.Nav.TButton", anchor="w", background=palette["surface"],
        foreground=palette["fg"], bordercolor=palette["border"],
        focuscolor=palette["focus"], focusthickness=2, borderwidth=1,
        relief="flat", padding=pad, font=body_font,
    )
    style.map(
        "SB.Nav.TButton",
        background=[("disabled", palette["surface"]), ("pressed", palette["accent"]),
                    ("active", palette["hover"])],
        foreground=[("disabled", palette["muted"]), ("pressed", palette["accent_fg"]),
                    ("active", palette["fg"])],
        bordercolor=[("focus", palette["focus"]), ("pressed", palette["focus"])],
    )
    style.configure(
        "SB.Primary.TButton", background=palette["accent"],
        foreground=palette["accent_fg"], bordercolor=palette["accent"],
        focuscolor=palette["focus"], focusthickness=2, borderwidth=1,
        relief="flat", padding=pad, font=body_font,
    )
    style.map(
        "SB.Primary.TButton",
        background=[("disabled", palette["surface"]),
                    ("pressed", palette["primary_hover"]),
                    ("active", palette["accent"])],
        foreground=[("disabled", palette["muted"]),
                    ("pressed", palette["accent_fg"]),
                    ("active", palette["accent_fg"])],
        bordercolor=[("focus", palette["focus"]), ("pressed", palette["focus"])],
    )

    for style_name, color in (
        ("SB.Success.TLabel", palette["success"]),
        ("SB.Warning.TLabel", palette["warning"]),
        ("SB.Error.TLabel", palette["error"]),
    ):
        style.configure(style_name, background=palette["bg"], foreground=color, font=body_font)


def create_scrolled_treeview(parent, *args, horizontal: bool = False, **kwargs):
    """Create a Treeview with a visible native vertical bar and optional horizontal bar."""
    from tkinter import ttk

    container = ttk.Frame(parent, style="SB.CardInner.TFrame")
    container.pack(fill="both", expand=True)
    kwargs.setdefault("style", "Treeview")
    tree = ttk.Treeview(container, *args, **kwargs)
    vertical = ttk.Scrollbar(container, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=vertical.set)
    tree.grid(row=0, column=0, sticky="nsew")
    vertical.grid(row=0, column=1, sticky="ns")
    container.grid_rowconfigure(0, weight=1)
    container.grid_columnconfigure(0, weight=1)
    horizontal_scrollbar = None
    if horizontal:
        horizontal_scrollbar = ttk.Scrollbar(container, orient="horizontal", command=tree.xview)
        tree.configure(xscrollcommand=horizontal_scrollbar.set)
        horizontal_scrollbar.grid(row=1, column=0, sticky="ew")
    return tree, vertical, horizontal_scrollbar


def apply_preferences(style, root, preferences: UIPreferences) -> None:
    """Apply preferences to the existing Tk theme; this creates no windows or workers."""
    preferences.validate()
    palette = ui_palette(preferences)
    configure_ui_styles(style, preferences)
    try:
        root.configure(background=palette["bg"])
    except Exception:
        pass
    try:
        for pattern, color in (
            ("*Background", palette["bg"]), ("*Foreground", palette["fg"]),
            ("*Entry.Background", palette["field"]), ("*Text.Background", palette["field"]),
            ("*Listbox.Background", palette["surface"]), ("*Canvas.Background", palette["bg"]),
            ("*selectBackground", palette["accent"]), ("*selectForeground", palette["accent_fg"]),
            ("*insertBackground", palette["fg"]), ("*highlightBackground", palette["border"]),
            ("*highlightColor", palette["focus"]),
            ("*Text.relief", "flat"), ("*Text.borderWidth", 0),
            ("*Text.highlightThickness", 1), ("*Text.padX", 7), ("*Text.padY", 5),
            ("*Listbox.relief", "flat"), ("*Listbox.borderWidth", 0),
            ("*Listbox.highlightThickness", 1),
            ("*Listbox.selectBorderWidth", 0),
        ):
            root.option_add(pattern, color, "userDefault")
        root.option_add("*Font", (font_family_for(root), FONT_BODY_PT), "userDefault")
    except Exception:
        pass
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
                if widget_class in {
                    "Frame", "LabelFrame", "Labelframe", "Label", "Button", "Entry",
                    "Listbox", "Text", "Canvas", "Toplevel",
                }:
                    background = palette["surface"] if widget_class in {"Listbox", "Text", "Entry"} else palette["bg"]
                    widget.configure(background=background)
                if widget_class in {"Label", "Button", "Entry", "Listbox", "Text"}:
                    widget.configure(foreground=palette["fg"])
                if widget_class in {"Label", "Button", "Entry", "Listbox", "Text", "Checkbutton", "Radiobutton"}:
                    widget.configure(font=(font_family_for(root), FONT_BODY_PT))
                if widget_class in {"Entry", "Text"}:
                    widget.configure(insertbackground=palette["fg"])
                if widget_class in {"Entry", "Text", "Listbox"}:
                    widget.configure(
                        selectbackground=palette["accent"],
                        selectforeground=palette["accent_fg"],
                    )
                if widget_class in {"Button", "Checkbutton", "Radiobutton"}:
                    widget.configure(
                        activebackground=palette["hover"],
                        activeforeground=palette["fg"],
                    )
                if widget_class == "Listbox":
                    widget.configure(
                        highlightbackground=palette["border"],
                        highlightcolor=palette["focus"],
                        highlightthickness=1, borderwidth=0, relief="flat",
                        selectborderwidth=0,
                    )
                elif widget_class == "Text":
                    widget.configure(
                        highlightbackground=palette["border"],
                        highlightcolor=palette["focus"],
                        highlightthickness=1, borderwidth=0, relief="flat",
                        padx=7, pady=5,
                    )
            except Exception:
                pass
    except Exception:
        pass


