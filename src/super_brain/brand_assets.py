"""Static, local 掌灯 brand assets with safe Tk fallbacks."""

from __future__ import annotations

import sys
from pathlib import Path

from . import BRAND_NAME, WINDOW_TITLE

ASSET_ROOT = Path(__file__).resolve().parent / "assets" / "zhangdeng"


def brand_png(theme: str, role: str = "A1") -> Path:
    sizes = {"A1": 24, "A2": 64, "A3": 20}
    if role not in sizes or theme not in {"light", "dark"}:
        raise ValueError("未知品牌素材")
    return ASSET_ROOT / "png" / f"zhangdeng_{role}_{theme}_{sizes[role]}.png"


def load_brand_image(master, *, theme: str = "light", role: str = "A1"):
    """Load one approved PNG directly through Tk; return None when unsupported."""
    try:
        import tkinter as tk
        return tk.PhotoImage(master=master, file=str(brand_png(theme, role)))
    except Exception:
        return None


def apply_brand(window, *, theme: str = "light", title: str | None = None) -> object | None:
    """Set window identity and return the Tk image owner should retain, if available."""
    try:
        window.title(title or WINDOW_TITLE)
    except Exception:
        pass
    if sys.platform == "win32":
        icon = ASSET_ROOT / "ico" / f"zhangdeng_windows_adaptive_{theme}.ico"
        try:
            if icon.is_file():
                window.iconbitmap(str(icon))
        except Exception:
            pass
    try:
        logo = load_brand_image(window, theme=theme, role="A1")
        if logo is None:
            return None
        window.iconphoto(True, logo)
        return logo
    except Exception:
        return None


def brand_name() -> str:
    return BRAND_NAME

