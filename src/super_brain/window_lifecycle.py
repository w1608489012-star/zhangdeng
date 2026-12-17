"""Small Tk window reuse helpers; no event loop, timers, or global state."""

from __future__ import annotations

import tkinter as tk
from typing import Callable, TypeVar

T = TypeVar("T")


def raise_if_open(reference: object | None) -> bool:
    """Lift an existing Toplevel or controller and report whether it is alive."""
    if reference is None:
        return False
    window = getattr(reference, "window", reference)
    try:
        if window is not None and window.winfo_exists():
            window.lift()
            return True
    except tk.TclError:
        return False
    return False


def reuse_or_create_window(
    reference: T | None, factory: Callable[[], T],
) -> tuple[T, bool]:
    """Reuse one live panel; create exactly once after its prior window closes."""
    if raise_if_open(reference):
        return reference, False  # type: ignore[return-value]
    return factory(), True
