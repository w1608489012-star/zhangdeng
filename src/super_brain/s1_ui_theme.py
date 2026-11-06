"""Local semantic colors and typography for the S1 Tk pilot pages only."""

from __future__ import annotations

from dataclasses import dataclass
import re
import tkinter as tk
import tkinter.font as tkfont


@dataclass(frozen=True)
class S1Tokens:
    window_bg: str
    surface: str
    field: str
    text: str
    muted: str
    selection_bg: str
    selection_fg: str
    border: str
    focus: str
    success: str
    warning: str
    error: str


_LIGHT = S1Tokens(
    window_bg="#F6F8FB",
    surface="#FFFFFF",
    field="#FFFFFF",
    text="#253247",
    muted="#536174",
    selection_bg="#4D68C8",
    selection_fg="#FFFFFF",
    border="#8191A8",
    focus="#4562C4",
    success="#166534",
    warning="#854D0E",
    error="#B42318",
)
_DARK = S1Tokens(
    window_bg="#1B2230",
    surface="#253041",
    field="#1B2433",
    text="#E8ECF3",
    muted="#B4BDCC",
    selection_bg="#A9B8F5",
    selection_fg="#172033",
    border="#8391A6",
    focus="#A9B8F5",
    success="#86EFAC",
    warning="#FCD34D",
    error="#FDA4AF",
)

FONT_BODY_PT = 11
FONT_DETAIL_PT = 10
FONT_SECTION_PT = 13
FONT_TITLE_PT = 17
_FONT_CANDIDATES = (
    "Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI", "Arial",
)
_HEX_COLOR = re.compile(r"^#[0-9A-Fa-f]{6}$")


@dataclass(frozen=True)
class ContrastCheck:
    label: str
    foreground: str
    background: str
    minimum: float

    @property
    def ratio(self) -> float:
        return contrast_ratio(self.foreground, self.background)

    @property
    def passed(self) -> bool:
        return self.ratio >= self.minimum


def tokens_for_theme(theme: str) -> S1Tokens:
    if theme == "light":
        return _LIGHT
    if theme == "dark":
        return _DARK
    raise ValueError("theme must be 'light' or 'dark'")


def relative_luminance(color: str) -> float:
    if not isinstance(color, str) or not _HEX_COLOR.fullmatch(color):
        raise ValueError("color must be a six-digit sRGB hex value")
    channels = [
        int(color[index:index + 2], 16) / 255
        for index in (1, 3, 5)
    ]
    linear = [
        value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4
        for value in channels
    ]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast_ratio(foreground: str, background: str) -> float:
    first = relative_luminance(foreground)
    second = relative_luminance(background)
    lighter, darker = max(first, second), min(first, second)
    return (lighter + 0.05) / (darker + 0.05)


def contrast_audit(theme: str) -> tuple[ContrastCheck, ...]:
    tokens = tokens_for_theme(theme)
    return (
        ContrastCheck("正文 / 窗底", tokens.text, tokens.window_bg, 4.5),
        ContrastCheck("正文 / 卡片", tokens.text, tokens.surface, 4.5),
        ContrastCheck("正文 / 输入框", tokens.text, tokens.field, 4.5),
        ContrastCheck("次要文字 / 窗底", tokens.muted, tokens.window_bg, 4.5),
        ContrastCheck("次要文字 / 卡片", tokens.muted, tokens.surface, 4.5),
        ContrastCheck("次要文字 / 输入框", tokens.muted, tokens.field, 4.5),
        ContrastCheck("禁用文字 / 卡片", tokens.muted, tokens.surface, 4.5),
        ContrastCheck("选中项文字 / 选中底色", tokens.selection_fg, tokens.selection_bg, 4.5),
        ContrastCheck("选中底色 / 窗底", tokens.selection_bg, tokens.window_bg, 3.0),
        ContrastCheck("选中底色 / 卡片", tokens.selection_bg, tokens.surface, 3.0),
        ContrastCheck("必要边界 / 窗底", tokens.border, tokens.window_bg, 3.0),
        ContrastCheck("必要边界 / 卡片", tokens.border, tokens.surface, 3.0),
        ContrastCheck("键盘焦点 / 窗底", tokens.focus, tokens.window_bg, 3.0),
        ContrastCheck("键盘焦点 / 卡片", tokens.focus, tokens.surface, 3.0),
        ContrastCheck("键盘焦点 / 输入框", tokens.focus, tokens.field, 3.0),
        ContrastCheck("成功文字 / 窗底", tokens.success, tokens.window_bg, 4.5),
        ContrastCheck("成功文字 / 卡片", tokens.success, tokens.surface, 4.5),
        ContrastCheck("警告文字 / 窗底", tokens.warning, tokens.window_bg, 4.5),
        ContrastCheck("警告文字 / 卡片", tokens.warning, tokens.surface, 4.5),
        ContrastCheck("错误文字 / 窗底", tokens.error, tokens.window_bg, 4.5),
        ContrastCheck("错误文字 / 卡片", tokens.error, tokens.surface, 4.5),
    )
def choose_font_family(available_families) -> str:
    """Prefer the Windows Chinese UI family, then use platform-safe fallbacks."""
    try:
        names = {str(item).casefold(): str(item) for item in available_families}
    except (TypeError, ValueError):
        names = {}
    for candidate in _FONT_CANDIDATES:
        match = names.get(candidate.casefold())
        if match is not None:
            return match
    return "TkDefaultFont"


def font_family_for(widget) -> str:
    try:
        families = tkfont.families(widget)
    except Exception:
        families = ()
    return choose_font_family(families)


def infer_manual_theme(style) -> str:
    """Read the current in-process ttk palette; never monitor system theme."""
    try:
        background = style.lookup(".", "background")
        luminance = relative_luminance(background)
    except (tk.TclError, TypeError, ValueError):
        return "light"
    return "dark" if luminance < 0.25 else "light"


def apply_s1_styles(style, theme: str, font_family: str) -> S1Tokens:
    """Update named S1 styles in place; do not recreate widgets or change their state."""
    tokens = tokens_for_theme(theme)
    body = (font_family, FONT_BODY_PT)
    detail = (font_family, FONT_DETAIL_PT)
    section = (font_family, FONT_SECTION_PT, "bold")
    title = (font_family, FONT_TITLE_PT, "bold")
    row_title = (font_family, FONT_BODY_PT, "bold")

    style.configure("S1.TFrame", background=tokens.window_bg)
    style.configure("S1.Surface.TFrame", background=tokens.surface)
    style.configure("S1.TLabel", background=tokens.window_bg, foreground=tokens.text, font=body)
    style.configure("S1.Surface.TLabel", background=tokens.surface, foreground=tokens.text, font=body)
    style.configure("S1.Muted.TLabel", background=tokens.window_bg, foreground=tokens.muted, font=detail)
    style.configure("S1.SurfaceMuted.TLabel", background=tokens.surface, foreground=tokens.muted, font=detail)
    style.configure("S1.Title.TLabel", background=tokens.window_bg, foreground=tokens.text, font=title)
    style.configure("S1.Section.TLabel", background=tokens.window_bg, foreground=tokens.text, font=section)
    style.configure("S1.SurfaceSection.TLabel", background=tokens.surface, foreground=tokens.text, font=section)
    style.configure("S1.RowTitle.TLabel", background=tokens.surface, foreground=tokens.text, font=row_title)
    style.configure("S1.TSeparator", background=tokens.border)

    style.configure(
        "S1.TLabelframe", background=tokens.surface, foreground=tokens.text,
        bordercolor=tokens.border, borderwidth=0, relief="flat",
    )
    style.configure(
        "S1.TLabelframe.Label", background=tokens.surface, foreground=tokens.text,
        font=(font_family, FONT_DETAIL_PT, "bold"),
    )
    style.configure(
        "S1.TButton", background=tokens.surface, foreground=tokens.text,
        bordercolor=tokens.border, focuscolor=tokens.focus, focusthickness=2,
        borderwidth=1, relief="flat", font=detail,
    )
    style.map(
        "S1.TButton",
        background=[("disabled", tokens.surface), ("pressed", tokens.selection_bg), ("active", tokens.surface)],
        foreground=[("disabled", tokens.muted), ("pressed", tokens.selection_fg), ("active", tokens.text)],
        bordercolor=[("focus", tokens.focus), ("pressed", tokens.focus)],
    )
    style.configure(
        "S1.Nav.TButton", background=tokens.surface, foreground=tokens.text,
        bordercolor=tokens.border, focuscolor=tokens.focus, focusthickness=2,
        borderwidth=1, relief="flat", font=detail,
    )
    style.map(
        "S1.Nav.TButton",
        background=[("disabled", tokens.surface), ("pressed", tokens.selection_bg), ("active", tokens.surface)],
        foreground=[("disabled", tokens.muted), ("pressed", tokens.selection_fg), ("active", tokens.text)],
        bordercolor=[("focus", tokens.focus), ("pressed", tokens.focus)],
    )
    style.configure(
        "S1.TCheckbutton", background=tokens.window_bg, foreground=tokens.text,
        focuscolor=tokens.focus, focusthickness=2, font=body,
    )
    style.map(
        "S1.TCheckbutton",
        foreground=[("disabled", tokens.muted), ("focus", tokens.text)],
        background=[("active", tokens.window_bg)],
    )
    style.configure(
        "S1.Surface.TCheckbutton", background=tokens.surface, foreground=tokens.text,
        focuscolor=tokens.focus, focusthickness=2, font=body,
    )
    style.map("S1.Surface.TCheckbutton", foreground=[("disabled", tokens.muted)])
    style.configure(
        "S1.TEntry", fieldbackground=tokens.field, foreground=tokens.text,
        selectbackground=tokens.selection_bg, selectforeground=tokens.selection_fg,
        insertcolor=tokens.focus, insertwidth=2, bordercolor=tokens.border,
        focuscolor=tokens.focus, focusthickness=2, font=body,
    )
    style.map(
        "S1.TEntry",
        fieldbackground=[("disabled", tokens.surface), ("focus", tokens.field)],
        foreground=[("disabled", tokens.muted)],
        bordercolor=[("focus", tokens.focus)],
    )
    style.configure(
        "S1.TCombobox", fieldbackground=tokens.field, foreground=tokens.text,
        selectbackground=tokens.selection_bg, selectforeground=tokens.selection_fg,
        bordercolor=tokens.border, focuscolor=tokens.focus, focusthickness=2,
        font=body,
    )
    style.map(
        "S1.TCombobox",
        fieldbackground=[("disabled", tokens.surface), ("readonly", tokens.field), ("focus", tokens.field)],
        foreground=[("disabled", tokens.muted), ("readonly", tokens.text)],
        bordercolor=[("focus", tokens.focus)],
    )
    style.configure("S1.TNotebook", background=tokens.window_bg, bordercolor=tokens.border)
    style.configure(
        "S1.TNotebook.Tab", background=tokens.surface, foreground=tokens.text,
        bordercolor=tokens.border, focuscolor=tokens.focus, focusthickness=2,
        padding=(12, 8), font=body,
    )
    style.map(
        "S1.TNotebook.Tab",
        background=[("selected", tokens.selection_bg), ("active", tokens.surface)],
        foreground=[("selected", tokens.selection_fg), ("active", tokens.text)],
        bordercolor=[("focus", tokens.focus)],
    )
    style.configure(
        "S1.Treeview", background=tokens.surface, fieldbackground=tokens.surface,
        foreground=tokens.text, font=body, rowheight=30, bordercolor=tokens.border,
        focuscolor=tokens.focus, focusthickness=2, selectborderwidth=1,
    )
    style.map(
        "S1.Treeview",
        background=[("selected", tokens.selection_bg)],
        foreground=[("selected", tokens.selection_fg)],
        bordercolor=[("focus", tokens.focus)],
    )
    style.configure(
        "S1.Treeview.Heading", background=tokens.surface, foreground=tokens.text,
        font=(font_family, FONT_DETAIL_PT, "bold"), bordercolor=tokens.border,
        relief="solid",
    )
    style.map(
        "S1.Treeview.Heading",
        background=[("active", tokens.window_bg)],
        foreground=[("active", tokens.text)],
    )
    return tokens

