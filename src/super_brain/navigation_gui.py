"""On-demand grouped feature navigator with live, read-only module status."""

from __future__ import annotations

import threading
import ctypes
import sys
import tkinter as tk
import tkinter.font as tkfont
from concurrent.futures import Future
from dataclasses import dataclass
from tkinter import ttk
from typing import Callable

from .diagnostics import DiagnosticCancelled, DiagnosticSnapshot, DiagnosticsService
from .navigation import (
    NAVIGATION_FEATURES,
    NAVIGATION_GROUPS,
    NavigationFeature,
    feature_detail_lines,
    feature_status,
    filter_navigation_features,
)


@dataclass(frozen=True)
class _ScreenRect:
    left: int
    top: int
    right: int
    bottom: int

    @property
    def width(self) -> int:
        return max(0, self.right - self.left)

    @property
    def height(self) -> int:
        return max(0, self.bottom - self.top)


class _Win32Rect(ctypes.Structure):
    _fields_ = (("left", ctypes.c_long), ("top", ctypes.c_long),
                ("right", ctypes.c_long), ("bottom", ctypes.c_long))


class _Win32MonitorInfo(ctypes.Structure):
    _fields_ = (("cbSize", ctypes.c_ulong), ("rcMonitor", _Win32Rect),
                ("rcWork", _Win32Rect), ("dwFlags", ctypes.c_ulong))


def _win32_user32():
    if sys.platform != "win32":
        return None
    return ctypes.WinDLL("user32", use_last_error=True)


def _native_window_handle(window: tk.Misc) -> int:
    """Return the native outer toplevel handle, rather than Tk's client HWND."""
    try:
        frame = window.tk.call("wm", "frame", window._w)
        return int(str(frame), 0)
    except (AttributeError, tk.TclError, TypeError, ValueError):
        return int(window.winfo_id())


def _get_window_work_area(window: tk.Misc) -> _ScreenRect:
    """Return the monitor work area in the same coordinate space as this Tk window."""
    try:
        user32 = _win32_user32()
        if user32 is not None:
            user32.MonitorFromWindow.argtypes = (ctypes.c_void_p, ctypes.c_uint)
            user32.MonitorFromWindow.restype = ctypes.c_void_p
            user32.GetMonitorInfoW.argtypes = (ctypes.c_void_p, ctypes.POINTER(_Win32MonitorInfo))
            user32.GetMonitorInfoW.restype = ctypes.c_int
            monitor = user32.MonitorFromWindow(ctypes.c_void_p(_native_window_handle(window)), 2)
            info = _Win32MonitorInfo()
            info.cbSize = ctypes.sizeof(info)
            if monitor and user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
                rect = info.rcWork
                return _ScreenRect(rect.left, rect.top, rect.right, rect.bottom)
            work_area = _Win32Rect()
            user32.SystemParametersInfoW.argtypes = (
                ctypes.c_uint, ctypes.c_uint, ctypes.POINTER(_Win32Rect), ctypes.c_uint,
            )
            user32.SystemParametersInfoW.restype = ctypes.c_int
            if user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(work_area), 0):
                return _ScreenRect(
                    work_area.left, work_area.top, work_area.right, work_area.bottom,
                )
    except (AttributeError, OSError, tk.TclError, TypeError, ValueError):
        pass
    return _ScreenRect(0, 0, max(1, window.winfo_screenwidth()), max(1, window.winfo_screenheight()))


def _get_window_outer_rect(window: tk.Misc) -> _ScreenRect:
    try:
        user32 = _win32_user32()
        if user32 is not None:
            user32.GetWindowRect.argtypes = (ctypes.c_void_p, ctypes.POINTER(_Win32Rect))
            user32.GetWindowRect.restype = ctypes.c_int
            rect = _Win32Rect()
            if user32.GetWindowRect(ctypes.c_void_p(_native_window_handle(window)), ctypes.byref(rect)):
                return _ScreenRect(rect.left, rect.top, rect.right, rect.bottom)
    except (AttributeError, OSError, tk.TclError, TypeError, ValueError):
        pass
    x, y = window.winfo_rootx(), window.winfo_rooty()
    return _ScreenRect(x, y, x + window.winfo_width(), y + window.winfo_height())


def _set_window_outer_position(window: tk.Misc, left: int, top: int) -> None:
    try:
        user32 = _win32_user32()
        if user32 is not None:
            user32.SetWindowPos.argtypes = (
                ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int, ctypes.c_int,
                ctypes.c_int, ctypes.c_int, ctypes.c_uint,
            )
            user32.SetWindowPos.restype = ctypes.c_int
            if user32.SetWindowPos(
                ctypes.c_void_p(_native_window_handle(window)), None,
                left, top, 0, 0, 0x0001 | 0x0004 | 0x0010,
            ):
                return
    except (AttributeError, OSError, tk.TclError, TypeError, ValueError):
        pass
    window.geometry(
        f"{max(1, window.winfo_width())}x{max(1, window.winfo_height())}"
        f"+{left}+{top}"
    )


class FeatureNavigationCenter:
    def __init__(
        self,
        parent: tk.Misc,
        diagnostics: DiagnosticsService,
        executor,
        on_open: Callable[[str], tk.Misc | None],
        *,
        on_close: Callable[[], None] | None = None,
    ) -> None:
        self.parent = parent
        self.diagnostics = diagnostics
        self.executor = executor
        self.on_open = on_open
        self.on_close = on_close
        self.snapshot: DiagnosticSnapshot | None = None
        self.future: Future | None = None
        self.cancel_event = threading.Event()
        self.closed = False
        self._poll_id: str | None = None
        self._features = {item.feature_id: item for item in NAVIGATION_FEATURES}
        self._visible_feature_ids: set[str] = set()
        self._return_target_bindings: dict[tk.Misc, str | None] = {}
        self._return_target_focus: dict[tk.Misc, tk.Misc | None] = {}
        self._pane_ratio = 0.5
        self._adjusting_pane = False
        self._tree_layout_after_id: str | None = None
        self._tree_hscroll_visible = False
        self._work_area_fit_after_id: str | None = None
        self._fitting_work_area = False
        self._work_area_initialized = False

        self.window = tk.Toplevel(parent)
        self.window.title("掌灯 · 功能导航")
        self.window.geometry("900x620")
        # The initial fit below sets a monitor-aware minimum. A fixed initial
        # minimum can otherwise force the toplevel below a short work area.
        self.window.minsize(1, 1)
        self.window.transient(parent)
        self.window.protocol("WM_DELETE_WINDOW", self.close)
        self.window.bind("<Escape>", self._close_on_escape, add="+")
        self.window.bind("<Configure>", self._schedule_work_area_fit, add="+")

        outer = ttk.Frame(self.window, padding=12)
        outer.pack(fill="both", expand=True)
        ttk.Label(outer, text="功能导航", style="SB.PageTitle.TLabel").pack(anchor="w")
        self.subtitle_label = ttk.Label(
            outer,
            text="按需要查找并打开功能。打开页面不会直接执行操作；涉及实际操作时仍须确认。",
            wraplength=850, style="SB.Subtitle.TLabel",
        )
        self.subtitle_label.pack(anchor="w", pady=(4, 10))
        outer.bind("<Configure>", self._update_subtitle_wraplength, add="+")

        body = ttk.Panedwindow(outer, orient="horizontal")
        self.body = body
        left = ttk.Frame(body, width=340, padding=(0, 0, 8, 0))
        right = ttk.Frame(body, padding=(8, 0, 0, 0))
        body.add(left, weight=1)
        body.add(right, weight=1)
        self.left_panel = left
        self.right_panel = right
        body.bind("<Configure>", self._layout_navigation_panes, add="+")
        body.bind("<ButtonRelease-1>", self._remember_navigation_pane_ratio, add="+")
        right.bind("<Configure>", self._update_status_wraplength, add="+")
        search_frame = ttk.Frame(left)
        search_frame.pack(fill="x", pady=(0, 6))
        ttk.Label(search_frame, text="查找功能").pack(anchor="w")
        search_row = ttk.Frame(search_frame)
        search_row.pack(fill="x", pady=(3, 0))
        self.query_var = tk.StringVar(master=self.window, value="")
        self.search_entry = ttk.Entry(search_row, textvariable=self.query_var)
        self.search_entry.pack(side="left", fill="x", expand=True)
        self.search_entry.bind("<Escape>", self._clear_search, add="+")
        ttk.Button(search_row, text="清空", command=lambda: self.query_var.set("")).pack(
            side="left", padx=(5, 0),
        )

        tree_font_name = ttk.Style(self.window).lookup("Treeview", "font") or "TkDefaultFont"
        self._tree_font = tkfont.Font(root=self.window, font=tree_font_name)
        state_labels = (
            "状态", "状态未知", "平台不支持", "需要注意", "使用前需检查", "使用前需确认", "可打开",
        )
        self._tree_state_column_width = max(
            96, max(self._tree_font.measure(label) for label in state_labels) + 24,
        )
        self.tree = ttk.Treeview(
            left, columns=("state",), show="tree headings", selectmode="browse", height=4,
        )
        self.tree.heading("#0", text="功能")
        self.tree.heading("state", text="状态")
        self.tree.column("#0", width=240, minwidth=160, anchor="w", stretch=True)
        self.tree.column(
            "state", width=self._tree_state_column_width,
            minwidth=self._tree_state_column_width, anchor="w", stretch=False,
        )
        self.tree_vscrollbar = ttk.Scrollbar(left, orient="vertical", command=self.tree.yview)
        self.tree_scrollbar = ttk.Scrollbar(left, orient="horizontal", command=self.tree.xview)
        self.tree.configure(
            yscrollcommand=self.tree_vscrollbar.set,
            xscrollcommand=self._set_tree_hscroll,
        )
        self.tree_vscrollbar.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<Configure>", self._schedule_tree_column_layout, add="+")
        self.tree.bind("<<TreeviewSelect>>", self._on_select)
        details_frame = ttk.Frame(right)
        details_frame.pack(fill="both", expand=True)
        self.details = tk.Text(details_frame, wrap="word", state="disabled", height=3)
        self.details_vscrollbar = ttk.Scrollbar(
            details_frame, orient="vertical", command=self.details.yview,
        )
        self.details.configure(yscrollcommand=self.details_vscrollbar.set)
        self.details.pack(side="left", fill="both", expand=True)
        self.details_vscrollbar.pack(side="right", fill="y", before=self.details)
        self.status_var = tk.StringVar(value="尚未检查功能状态。")
        self.status_label = ttk.Label(right, textvariable=self.status_var, wraplength=540)
        self.status_label.pack(anchor="w", pady=(8, 0))

        controls = ttk.Frame(outer)
        self.controls = controls
        # Reserve the footer first so the expanding panes yield vertical space
        # before the three actions can be clipped on short/high-DPI work areas.
        controls.pack(side="bottom", fill="x", pady=(10, 0))
        self.refresh_button = ttk.Button(controls, text="刷新功能状态", command=self.refresh_status)
        self.refresh_button.pack(side="left")
        self.open_button = ttk.Button(
            controls, text="打开所选功能", command=self.open_selected,
            state="disabled", style="SB.Primary.TButton",
        )
        self.open_button.pack(side="left", padx=(7, 0))
        self.close_button = ttk.Button(controls, text="关闭导航", command=self.close)
        self.close_button.pack(side="right")
        body.pack(fill="both", expand=True)
        self.query_var.trace_add("write", self._populate_catalog)
        self._populate_catalog()
        self._schedule_tree_column_layout()
        self._schedule_work_area_fit()
        self.refresh_status()

    def _schedule_work_area_fit(self, _event: tk.Event | None = None) -> None:
        if self.closed or self._fitting_work_area or self._work_area_fit_after_id is not None:
            return
        try:
            self._work_area_fit_after_id = self.window.after_idle(self._fit_to_work_area)
        except tk.TclError:
            self._work_area_fit_after_id = None

    def _fit_to_work_area(self) -> None:
        self._work_area_fit_after_id = None
        if self.closed:
            return
        self._fitting_work_area = True
        try:
            self.window.update_idletasks()
            area = _get_window_work_area(self.window)
            outer = _get_window_outer_rect(self.window)
            client_x, client_y = self.window.winfo_rootx(), self.window.winfo_rooty()
            client_width, client_height = self.window.winfo_width(), self.window.winfo_height()
            inset_left = max(0, client_x - outer.left)
            inset_top = max(0, client_y - outer.top)
            inset_right = max(0, outer.right - client_x - client_width)
            inset_bottom = max(0, outer.bottom - client_y - client_height)
            margin = 12
            max_client_width = max(1, area.width - margin * 2 - inset_left - inset_right)
            max_client_height = max(1, area.height - margin * 2 - inset_top - inset_bottom)
            current_width = client_width if client_width > 1 else 900
            current_height = client_height if client_height > 1 else 620
            target_width = min(current_width, max_client_width)
            target_height = min(current_height, max_client_height)
            self.window.minsize(min(480, max_client_width), min(300, max_client_height))
            if target_width != current_width or target_height != current_height:
                # Resize through Tk so its geometry manager relays out the
                # footer and panes. Native positioning is used only for the
                # final screen-coordinate move below.
                self.window.geometry(f"{target_width}x{target_height}")
                self.window.update_idletasks()
                client_x, client_y = self.window.winfo_rootx(), self.window.winfo_rooty()
                client_width, client_height = self.window.winfo_width(), self.window.winfo_height()
                outer = _get_window_outer_rect(self.window)
                inset_left = max(0, client_x - outer.left)
                inset_top = max(0, client_y - outer.top)
                inset_right = max(0, outer.right - client_x - client_width)
                inset_bottom = max(0, outer.bottom - client_y - client_height)

            outer_width = outer.width
            outer_height = outer.height
            if not self._work_area_initialized:
                target_left = area.left + max(margin, (area.width - outer_width) // 2)
                target_top = area.top + max(margin, (area.height - outer_height) // 2)
            else:
                target_left = min(
                    max(outer.left, area.left + margin),
                    max(area.left + margin, area.right - margin - outer_width),
                )
                target_top = min(
                    max(outer.top, area.top + margin),
                    max(area.top + margin, area.bottom - margin - outer_height),
                )
            if target_left != outer.left or target_top != outer.top:
                _set_window_outer_position(self.window, target_left, target_top)
            self._work_area_initialized = True
        except (AttributeError, OSError, tk.TclError, TypeError, ValueError):
            # Keep the ordinary Tk window usable if a platform cannot report
            # native work-area geometry.
            pass
        finally:
            self._fitting_work_area = False

    def _layout_navigation_panes(self, _event: tk.Event | None = None) -> None:
        width = self.body.winfo_width()
        if width <= 1 or self._adjusting_pane:
            return
        minimum_left = min(340, max(220, width - 320))
        maximum_left = min(600, max(minimum_left, width - 320))
        target = max(minimum_left, min(round(width * self._pane_ratio), maximum_left))
        try:
            current = self.body.sashpos(0)
            if abs(current - target) > 2:
                self._adjusting_pane = True
                self.body.sashpos(0, target)
        except tk.TclError:
            return
        finally:
            self._adjusting_pane = False
        self._schedule_tree_column_layout()

    def _remember_navigation_pane_ratio(self, _event: tk.Event | None = None) -> None:
        width = self.body.winfo_width()
        if width <= 1 or self._adjusting_pane:
            return
        try:
            position = self.body.sashpos(0)
        except tk.TclError:
            return
        self._pane_ratio = max(0.35, min(0.68, position / width))

    def _update_subtitle_wraplength(self, event: tk.Event | None = None) -> None:
        width = getattr(event, "width", self.subtitle_label.master.winfo_width())
        wraplength = max(240, int(width) - 28)
        if int(self.subtitle_label.cget("wraplength") or 0) != wraplength:
            self.subtitle_label.configure(wraplength=wraplength)

    def _update_status_wraplength(self, event: tk.Event | None = None) -> None:
        width = getattr(event, "width", self.right_panel.winfo_width())
        wraplength = max(180, int(width) - 20)
        if int(self.status_label.cget("wraplength") or 0) != wraplength:
            self.status_label.configure(wraplength=wraplength)

    def _schedule_tree_column_layout(self, _event: tk.Event | None = None) -> None:
        if self._tree_layout_after_id is not None:
            return
        try:
            self._tree_layout_after_id = self.tree.after_idle(self._configure_tree_columns)
        except tk.TclError:
            self._tree_layout_after_id = None

    def _configure_tree_columns(self) -> None:
        self._tree_layout_after_id = None
        if self.closed:
            return
        available = self.tree.winfo_width()
        if available <= 1:
            return
        title_width = max(160, available - self._tree_state_column_width - 8)
        try:
            self.tree.column("#0", width=title_width, minwidth=160, stretch=True)
            self.tree.column(
                "state", width=self._tree_state_column_width,
                minwidth=self._tree_state_column_width, stretch=False,
            )
            self._set_tree_hscroll(*self.tree.xview())
        except tk.TclError:
            pass

    def _set_tree_hscroll(self, first: str, last: str) -> None:
        self.tree_scrollbar.set(first, last)
        try:
            needs_scrollbar = float(first) > 0.001 or float(last) < 0.999
        except (TypeError, ValueError):
            needs_scrollbar = False
        if needs_scrollbar == self._tree_hscroll_visible:
            return
        if needs_scrollbar:
            self.tree_scrollbar.pack(side="bottom", fill="x", before=self.tree)
        else:
            self.tree_scrollbar.pack_forget()
        self._tree_hscroll_visible = needs_scrollbar

    def _populate_catalog(self, *_args) -> None:
        previous = next(
            (iid for iid in self.tree.selection() if iid in self._features), None,
        )
        roots = self.tree.get_children("")
        if roots:
            self.tree.delete(*roots)
        features = filter_navigation_features(self.query_var.get())
        self._visible_feature_ids = {item.feature_id for item in features}
        for group in NAVIGATION_GROUPS:
            group_features = tuple(item for item in features if item.group_id == group.group_id)
            if not group_features:
                continue
            group_iid = f"group:{group.group_id}"
            self.tree.insert("", "end", iid=group_iid, text=group.title, values=("",), open=True)
            for feature in group_features:
                self.tree.insert(
                    group_iid, "end", iid=feature.feature_id,
                    text=feature.title, values=(feature_status(self.snapshot, feature),),
                )
        query = self.query_var.get().strip()
        selected = (
            previous
            if not query and previous in self._visible_feature_ids
            else features[0].feature_id if features else None
        )
        if selected is None:
            self.open_button.configure(state="disabled")
            self.status_var.set("没有匹配的功能。")
            self._set_details(("没有匹配的功能。", "试试更短的关键词。"))
            return
        self.tree.selection_set(selected)
        self.tree.focus(selected)
        self._render_selected()

    def refresh_status(self) -> None:
        if self.closed or (self.future is not None and not self.future.done()):
            return
        self.snapshot = None
        self.cancel_event = threading.Event()
        self._update_tree_status()
        self.status_var.set("正在检查功能是否可用及所需权限…")
        self.refresh_button.configure(state="disabled")
        try:
            self.future = self.executor.submit(self.diagnostics.run, self.cancel_event)
        except RuntimeError:
            self.future = None
            self.refresh_button.configure(state="normal")
            self.status_var.set("暂时无法检查功能状态，请稍后重试。")
            self._render_selected()
            return
        self._schedule_poll()

    def _schedule_poll(self) -> None:
        if not self.closed and self._poll_id is None:
            self._poll_id = self.window.after(100, self._poll)

    def _poll(self) -> None:
        self._poll_id = None
        if self.closed or self.future is None:
            return
        if not self.future.done():
            self._schedule_poll()
            return
        future, self.future = self.future, None
        self.refresh_button.configure(state="normal")
        try:
            result = future.result()
        except DiagnosticCancelled:
            self.status_var.set("已取消检查，没有修改任何设置或数据。")
        except Exception:
            self.status_var.set("检查未成功；没有执行任何操作。")
        else:
            self.snapshot = result
            self.status_var.set("已检查本机功能状态；实际操作前仍会再次确认。")
        self._update_tree_status()
        self._render_selected()

    def _update_tree_status(self) -> None:
        for feature in NAVIGATION_FEATURES:
            if not self.tree.exists(feature.feature_id):
                continue
            self.tree.set(feature.feature_id, "state", feature_status(self.snapshot, feature))

    def _on_select(self, _event: object = None) -> None:
        self._render_selected()

    def _selected_feature(self) -> NavigationFeature | None:
        selection = self.tree.selection()
        if not selection:
            return None
        return self._features.get(selection[0])

    def _render_selected(self) -> None:
        feature = self._selected_feature()
        self.open_button.configure(state="normal" if feature is not None else "disabled")
        if feature is None:
            message = "没有匹配的功能。" if not self._visible_feature_ids else "选择一个功能查看状态。"
            self._set_details((message,))
            return
        lines = [
            f"功能：{feature.title}",
            f"状态：{feature_status(self.snapshot, feature)}",
            *feature_detail_lines(self.snapshot, feature),
        ]
        if self.snapshot is None and self.future is not None:
            lines.append("状态检查正在后台运行；该等待不会阻塞界面。")
        self._set_details(lines)

    def _set_details(self, lines: tuple[str, ...] | list[str]) -> None:
        self.details.configure(state="normal")
        self.details.delete("1.0", tk.END)
        self.details.insert("1.0", "\n".join(lines))
        self.details.configure(state="disabled")

    def open_selected(self) -> None:
        feature = self._selected_feature()
        if feature is None or self.closed:
            return
        # The callback only opens the existing module interface. Execution,
        # approval, and authorization continue through that module's services.
        try:
            previous_focus = self.window.focus_get()
        except tk.TclError:
            previous_focus = None
        target = self.on_open(feature.feature_id)
        self._track_return_target(target, previous_focus)

    def _track_return_target(
        self, target: tk.Misc | None, previous_focus: tk.Misc | None,
    ) -> None:
        if target is None or target is self.parent or target is self.window:
            return
        try:
            if not target.winfo_exists():
                return
            target.transient(self.parent)
            if target not in self._return_target_bindings:
                binding_id = target.bind(
                    "<Destroy>",
                    lambda event, item=target: self._on_return_target_destroy(item, event),
                    add="+",
                )
                self._return_target_bindings[target] = binding_id
            self._return_target_focus[target] = previous_focus
        except (AttributeError, tk.TclError):
            # A non-window route (such as a report dialog) keeps its own owner.
            return

    def _on_return_target_destroy(self, target: tk.Misc, event: tk.Event) -> None:
        if event.widget is not target:
            return
        binding_id = self._return_target_bindings.pop(target, None)
        focus_target = self._return_target_focus.pop(target, None)
        if binding_id:
            try:
                target.unbind("<Destroy>", binding_id)
            except tk.TclError:
                pass
        if not self.closed:
            try:
                self.window.after_idle(
                    lambda target=focus_target: self._restore_navigation_focus(target)
                )
            except tk.TclError:
                pass

    def _restore_navigation_focus(self, focus_target: tk.Misc | None = None) -> None:
        if self.closed:
            return
        try:
            if not self.window.winfo_exists():
                return
            self.window.lift()
            if focus_target is not None:
                try:
                    if focus_target.winfo_exists():
                        focus_target.focus_set()
                        return
                except tk.TclError:
                    pass
            self.window.focus_set()
        except tk.TclError:
            pass

    def _clear_search(self, _event: tk.Event | None = None) -> str:
        if self.query_var.get():
            self.query_var.set("")
            self.search_entry.focus_set()
            return "break"
        return self._close_on_escape(_event)

    def _close_on_escape(self, _event: tk.Event | None = None) -> str:
        self.close()
        return "break"

    def close(self) -> None:
        if self.closed:
            return
        self.closed = True
        self.cancel_event.set()
        if self.future is not None:
            self.future.cancel()
            self.future = None
        if self._poll_id is not None:
            try:
                self.window.after_cancel(self._poll_id)
            except tk.TclError:
                pass
            self._poll_id = None
        work_area_fit_after_id = getattr(self, "_work_area_fit_after_id", None)
        if work_area_fit_after_id is not None:
            try:
                self.window.after_cancel(work_area_fit_after_id)
            except tk.TclError:
                pass
            self._work_area_fit_after_id = None
        tree_layout_after_id = getattr(self, "_tree_layout_after_id", None)
        if tree_layout_after_id is not None:
            try:
                self.tree.after_cancel(tree_layout_after_id)
            except tk.TclError:
                pass
            self._tree_layout_after_id = None
        self.snapshot = None
        for target, binding_id in tuple(self._return_target_bindings.items()):
            try:
                if target.winfo_exists():
                    target.transient(self.parent)
                    if binding_id:
                        target.unbind("<Destroy>", binding_id)
            except tk.TclError:
                pass
        self._return_target_bindings.clear()
        self._return_target_focus.clear()
        try:
            self.window.destroy()
        except tk.TclError:
            pass
        callback, self.on_close = self.on_close, None
        if callback is not None:
            callback()
