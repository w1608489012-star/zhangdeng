"""On-demand quick controls using existing authoritative local services."""

from __future__ import annotations

import tkinter as tk
from datetime import datetime
from tkinter import messagebox, ttk
from typing import Callable, Mapping

from .brand_assets import apply_brand, load_brand_image
from .control_center import ControlStatus
from .ui_preferences import SHORTCUT_LABELS, UIPreferences


class QuickControlPanel:
    def __init__(
        self,
        master: tk.Misc,
        status_provider: Callable[[], ControlStatus],
        settings_provider: Callable[[], Mapping[str, bool | None]],
        preferences_provider: Callable[[], UIPreferences],
        on_toggle: Callable[[str, bool], bool],
        routes: Mapping[str, Callable[[], None]],
        *, on_close: Callable[[], None] | None = None,
    ) -> None:
        self.status_provider = status_provider
        self.settings_provider = settings_provider
        self.preferences_provider = preferences_provider
        self.on_toggle = on_toggle
        self.routes = routes
        self.on_close = on_close
        self._closed = False
        self._logo = None
        self.values = {key: tk.StringVar(value="读取中") for key in (
            "proactive", "dnd", "approvals", "sample", "read_at",
        )}
        self.pause_var = tk.BooleanVar(value=False)
        self.dnd_var = tk.BooleanVar(value=False)
        self._applied_theme = None
        self._header_logo_label = None
        self._rendered_shortcut_signature = None

        self.window = tk.Toplevel(master)
        self.window.title("掌灯 · 快速控制")
        self.window.geometry("590x590")
        self.window.minsize(500, 500)
        self.window.transient(master.winfo_toplevel())
        self.window.protocol("WM_DELETE_WINDOW", self.close)
        self.window.bind("<Escape>", lambda _event: self.close())
        self.window.bind("<FocusIn>", self._on_focus, add="+")
        self._build()
        self.refresh()

    def _build(self) -> None:
        outer = ttk.Frame(self.window, padding=14, style="SB.TFrame")
        outer.pack(fill="both", expand=True)
        header = ttk.Frame(outer, style="SB.TFrame")
        header.pack(fill="x")
        self._logo = apply_brand(
            self.window, theme=self.preferences_provider().theme, title="掌灯 · 快速控制",
        )
        self._header_logo = load_brand_image(
            self.window, theme=self.preferences_provider().theme, role="A3",
        )
        if self._header_logo is not None:
            self._header_logo_label = ttk.Label(header, image=self._header_logo)
            self._header_logo_label.pack(side="left", padx=(0, 6))
        self._title_label = ttk.Label(header, text="掌灯 · 快速控制", style="SB.PageTitle.TLabel")
        self._title_label.pack(side="left")
        ttk.Button(header, text="刷新", command=self.refresh).pack(side="right")

        status_frame = ttk.LabelFrame(outer, text="当前状态（来自本地服务）", padding=9, style="SB.Card.TLabelframe")
        status_frame.pack(fill="x", pady=(12, 8))
        for label, key in (
            ("主动建议", "proactive"), ("勿扰", "dnd"), ("待确认", "approvals"),
            ("设备样本", "sample"), ("最近读取", "read_at"),
        ):
            line = ttk.Frame(status_frame, style="SB.CardInner.TFrame")
            line.pack(fill="x", pady=2)
            ttk.Label(line, text=label, width=11).pack(side="left")
            ttk.Label(line, textvariable=self.values[key], wraplength=410, justify="left").pack(
                side="left", fill="x", expand=True,
            )

        controls = ttk.LabelFrame(outer, text="设置控制", padding=9, style="SB.Card.TLabelframe")
        controls.pack(fill="x", pady=(0, 8))
        self.pause_check = ttk.Checkbutton(
            controls, text="暂停主动建议", variable=self.pause_var,
            command=lambda: self._toggle("pause", self.pause_var),
        )
        self.pause_check.pack(anchor="w", pady=2)
        self.dnd_check = ttk.Checkbutton(
            controls, text="勿扰模式（监测仍继续）", variable=self.dnd_var,
            command=lambda: self._toggle("dnd", self.dnd_var),
        )
        self.dnd_check.pack(anchor="w", pady=2)

        shortcuts = ttk.LabelFrame(outer, text="常用快捷入口", padding=9, style="SB.Card.TLabelframe")
        shortcuts.pack(fill="both", expand=True)
        ttk.Label(
            shortcuts, text="打开入口只显示原功能界面，不会自动执行技能。",
        ).pack(anchor="w", pady=(0, 5))
        shortcut_view = ttk.Frame(shortcuts, style="SB.CardInner.TFrame")
        shortcut_view.pack(fill="both", expand=True)
        self.shortcut_canvas = tk.Canvas(shortcut_view, highlightthickness=0, borderwidth=0)
        self.shortcut_scrollbar = ttk.Scrollbar(
            shortcut_view, orient="vertical", command=self.shortcut_canvas.yview,
        )
        self.shortcut_canvas.configure(yscrollcommand=self.shortcut_scrollbar.set)
        self.shortcut_canvas.pack(side="left", fill="both", expand=True)
        self.shortcut_scrollbar.pack(side="right", fill="y")
        self.shortcut_frame = ttk.Frame(self.shortcut_canvas, style="SB.CardInner.TFrame")
        self._shortcut_window = self.shortcut_canvas.create_window(
            (0, 0), window=self.shortcut_frame, anchor="nw",
        )
        self.shortcut_frame.bind("<Configure>", self._update_shortcut_scrollregion, add="+")
        self.shortcut_canvas.bind("<Configure>", self._resize_shortcut_content, add="+")
        for widget in (self.shortcut_frame, self.shortcut_canvas):
            widget.bind("<MouseWheel>", self._scroll_shortcuts_wheel, add="+")
            widget.bind("<Button-4>", self._scroll_shortcuts_wheel, add="+")
            widget.bind("<Button-5>", self._scroll_shortcuts_wheel, add="+")
        self._render_shortcuts()

    def _update_shortcut_scrollregion(self, _event=None) -> None:
        if self._closed:
            return
        try:
            self.shortcut_canvas.configure(scrollregion=self.shortcut_canvas.bbox("all"))
        except tk.TclError:
            pass

    def _resize_shortcut_content(self, event) -> None:
        if self._closed:
            return
        try:
            self.shortcut_canvas.itemconfigure(self._shortcut_window, width=max(1, event.width))
            self.shortcut_canvas.configure(scrollregion=self.shortcut_canvas.bbox("all"))
        except tk.TclError:
            pass

    def _scroll_shortcuts_wheel(self, event):
        if self._closed:
            return "break"
        try:
            if getattr(event, "num", None) == 4:
                amount = -1
            elif getattr(event, "num", None) == 5:
                amount = 1
            else:
                delta = int(getattr(event, "delta", 0) or 0)
                amount = -1 if delta > 0 else 1
                if delta and abs(delta) >= 120:
                    amount = -max(1, abs(delta) // 120) if delta > 0 else max(1, abs(delta) // 120)
            self.shortcut_canvas.yview_scroll(amount, "units")
        except (tk.TclError, TypeError, ValueError):
            pass
        return "break"

    def _reveal_focused_shortcut(self, event) -> None:
        if self._closed:
            return
        try:
            self.shortcut_canvas.update_idletasks()
            widget = event.widget
            top = widget.winfo_y()
            bottom = top + widget.winfo_height()
            frame_height = max(1, self.shortcut_frame.winfo_height())
            visible_top = self.shortcut_canvas.canvasy(0)
            visible_bottom = visible_top + self.shortcut_canvas.winfo_height()
            if top < visible_top:
                self.shortcut_canvas.yview_moveto(max(0.0, top / frame_height))
            elif bottom > visible_bottom:
                target = max(0.0, (bottom - self.shortcut_canvas.winfo_height()) / frame_height)
                self.shortcut_canvas.yview_moveto(min(1.0, target))
        except (AttributeError, tk.TclError):
            pass

    def _render_shortcuts(self) -> None:
        preferences = self.preferences_provider()
        visible = [item for item in preferences.shortcut_order if item not in preferences.hidden_shortcuts]
        signature = tuple(
            (shortcut_id, SHORTCUT_LABELS[shortcut_id], id(self.routes.get(shortcut_id)))
            for shortcut_id in visible
        )
        if signature == self._rendered_shortcut_signature:
            return

        for child in self.shortcut_frame.winfo_children():
            child.destroy()
        for index, shortcut_id in enumerate(visible):
            route = self.routes.get(shortcut_id)
            button = ttk.Button(
                self.shortcut_frame,
                text=SHORTCUT_LABELS[shortcut_id],
                command=route if route is not None else lambda: None,
                state="normal" if route is not None else "disabled",
            )
            button.grid(row=index // 2, column=index % 2, sticky="ew", padx=3, pady=3)
            button.bind("<FocusIn>", self._reveal_focused_shortcut, add="+")
            button.bind("<MouseWheel>", self._scroll_shortcuts_wheel, add="+")
            button.bind("<Button-4>", self._scroll_shortcuts_wheel, add="+")
            button.bind("<Button-5>", self._scroll_shortcuts_wheel, add="+")
        self.shortcut_frame.columnconfigure(0, weight=1)
        self.shortcut_frame.columnconfigure(1, weight=1)
        if not visible:
            ttk.Label(self.shortcut_frame, text="当前没有显示快捷入口；可在设置中恢复。").grid(
                row=0, column=0, columnspan=2, sticky="w",
            )
        self._rendered_shortcut_signature = signature

    def _on_focus(self, event=None) -> None:
        if self._closed:
            return
        if event is None:
            self.refresh()
            return
        try:
            is_window_focus = event.widget == self.window
        except (AttributeError, tk.TclError):
            is_window_focus = False
        if is_window_focus:
            self.refresh()

    def refresh(self) -> None:
        if self._closed:
            return
        try:
            status = self.status_provider()
            settings = self.settings_provider()
            preferences = self.preferences_provider()
            if self._applied_theme != preferences.theme:
                self._logo = apply_brand(self.window, theme=preferences.theme, title="掌灯 · 快速控制")
                self._header_logo = load_brand_image(self.window, theme=preferences.theme, role="A3")
                if self._header_logo is None:
                    if self._header_logo_label is not None:
                        self._header_logo_label.pack_forget()
                elif self._header_logo_label is None:
                    self._header_logo_label = ttk.Label(self._title_label.master, image=self._header_logo)
                    self._header_logo_label.pack(side="left", padx=(0, 6), before=self._title_label)
                else:
                    self._header_logo_label.configure(image=self._header_logo)
                self._applied_theme = preferences.theme
            self.values["proactive"].set(status.proactive)
            self.values["dnd"].set(status.do_not_disturb)
            self.values["approvals"].set(status.approvals)
            sample_label = "监测" + status.monitoring + "；" + status.sample_freshness
            if status.monitoring != "监测中" and status.sample_freshness == "新鲜":
                sample_label = "监测" + status.monitoring + "；最近样本（非实时）"
            self.values["sample"].set(
                f"{sample_label}；CPU {status.cpu} · 频率 {status.frequency} · "
                f"内存 {status.memory} · 电源 {status.power}；样本时间 {status.captured_at}"
            )
            self.values["read_at"].set(datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %Z"))
            self._set_control(self.pause_check, self.pause_var, settings.get("paused"))
            self._set_control(self.dnd_check, self.dnd_var, settings.get("do_not_disturb"))
            self._render_shortcuts()
        except tk.TclError:
            return
        except Exception:
            for variable in self.values.values():
                variable.set("状态未知；请重试")
            self.pause_check.state(["disabled"])
            self.dnd_check.state(["disabled"])

    @staticmethod
    def _set_control(widget, variable, value: bool | None) -> None:
        if type(value) is bool:
            variable.set(value)
            widget.state(["!disabled"])
        else:
            widget.state(["disabled"])

    def _toggle(self, control_id: str, variable: tk.BooleanVar) -> None:
        requested = bool(variable.get())
        try:
            saved = self.on_toggle(control_id, requested)
        except Exception:
            saved = False
        self.refresh()
        if not saved:
            messagebox.showwarning(
                "掌灯设置", "设置未能确认保存；已重新读取本地权威状态。",
                parent=self.window,
            )

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            for widget in (getattr(self, "shortcut_frame", None), getattr(self, "shortcut_canvas", None)):
                if widget is not None:
                    widget.unbind("<MouseWheel>")
                    widget.unbind("<Button-4>")
                    widget.unbind("<Button-5>")
            self.window.destroy()
        except tk.TclError:
            pass
        if self.on_close is not None:
            self.on_close()

