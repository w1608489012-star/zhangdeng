"""Local settings center backed by existing services and bounded UI preferences."""

from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk
from typing import Callable, Mapping

from .brand_assets import apply_brand
from .control_center import SETTINGS_CATEGORIES, SettingCategory, SettingEntry, search_settings
from .ui_preferences import DEFAULT_PREFERENCES, SHORTCUT_IDS, SHORTCUT_LABELS, UIPreferences


class SettingsCenterWindow:
    def __init__(
        self,
        master: tk.Misc,
        on_navigate: Callable[[str], None],
        status_provider: Callable[[], Mapping[str, str]],
        *,
        on_close: Callable[[], None] | None = None,
        controls_provider: Callable[[], Mapping[str, bool | None]] | None = None,
        on_control_change: Callable[[str, bool], bool] | None = None,
        preferences_provider: Callable[[], tuple[UIPreferences, str | None]] | None = None,
        on_preferences_change: Callable[[UIPreferences], bool] | None = None,
    ) -> None:
        self.on_navigate = on_navigate
        self.status_provider = status_provider
        self.on_close = on_close
        self.controls_provider = controls_provider or (lambda: {})
        self.on_control_change = on_control_change or (lambda _key, _value: False)
        self.preferences_provider = preferences_provider or (lambda: (DEFAULT_PREFERENCES, None))
        self.on_preferences_change = on_preferences_change or (lambda _value: False)
        self._closed = False
        self._selected_category = SETTINGS_CATEGORIES[0]
        self._category_buttons: dict[str, ttk.Button] = {}
        self._row_frame: ttk.Frame | None = None
        self._statuses: Mapping[str, str] = {}
        self._control_values: Mapping[str, bool | None] = {}
        self._preferences = DEFAULT_PREFERENCES
        self._applied_theme = None
        self._preferences_notice: str | None = None
        self._shortcut_editor: ShortcutEditor | None = None
        self._logo = None

        self.window = tk.Toplevel(master)
        self.window.title("掌灯 · 设置与功能状态")
        self.window.geometry("940x660")
        self.window.minsize(800, 540)
        self.window.transient(master.winfo_toplevel())
        self.window.protocol("WM_DELETE_WINDOW", self.close)
        self.window.bind("<FocusIn>", self._on_focus, add="+")
        self.query_var = tk.StringVar(value="")
        self.status_var = tk.StringVar(value="状态来自现有本地服务；未在此页修改权限或系统设置。")
        self._build()
        self.refresh_state(redraw=False)
        try:
            self.results_canvas.configure(background="#18212f" if self._preferences.theme == "dark" else "#ffffff")
        except tk.TclError:
            pass
        self.show_category(self._selected_category, reload=False)

    def _build(self) -> None:
        self._logo = apply_brand(self.window, theme=self._preferences.theme, title="掌灯 · 设置与功能状态")
        outer = ttk.Frame(self.window, padding=14)
        outer.pack(fill="both", expand=True)
        header = ttk.Frame(outer)
        header.pack(fill="x", pady=(0, 10))
        ttk.Label(header, text="掌灯 · 设置与功能状态", font=("Microsoft YaHei UI", 17, "bold")).pack(side="left")
        ttk.Label(header, textvariable=self.status_var, foreground="#64748b", wraplength=420).pack(side="right")
        ttk.Button(header, text="刷新状态", command=self.refresh_state).pack(side="right", padx=(8, 0))

        body = ttk.Frame(outer)
        body.pack(fill="both", expand=True)
        navigation = ttk.Frame(body, padding=(0, 0, 10, 0))
        navigation.pack(side="left", fill="y")
        ttk.Label(navigation, text="设置分类", font=("Microsoft YaHei UI", 10, "bold")).pack(anchor="w", pady=(0, 6))
        for category in SETTINGS_CATEGORIES:
            button = ttk.Button(navigation, text=category.title, command=lambda value=category: self.show_category(value))
            button.pack(fill="x", pady=2)
            self._category_buttons[category.category_id] = button

        content = ttk.Frame(body)
        content.pack(side="left", fill="both", expand=True)
        search = ttk.LabelFrame(content, text="查找设置或功能", padding=8)
        search.pack(fill="x", pady=(0, 10))
        self.search_entry = ttk.Entry(search, textvariable=self.query_var)
        self.search_entry.pack(side="left", fill="x", expand=True)
        ttk.Button(search, text="清除", command=self.clear_search).pack(side="left", padx=(6, 0))
        self.query_var.trace_add("write", self._search_changed)
        self.heading_var = tk.StringVar(value="")
        self.description_var = tk.StringVar(value="")
        ttk.Label(content, textvariable=self.heading_var, font=("Microsoft YaHei UI", 13, "bold")).pack(anchor="w")
        ttk.Label(content, textvariable=self.description_var, foreground="#64748b", wraplength=720).pack(
            anchor="w", fill="x", pady=(2, 8),
        )
        self.results_canvas = tk.Canvas(content, highlightthickness=0, borderwidth=0)
        self.results_canvas.pack(side="left", fill="both", expand=True)
        scroll = ttk.Scrollbar(content, orient="vertical", command=self.results_canvas.yview)
        scroll.pack(side="right", fill="y")
        self.results_canvas.configure(yscrollcommand=scroll.set)
        self._row_frame = ttk.Frame(self.results_canvas)
        self._canvas_window = self.results_canvas.create_window((0, 0), window=self._row_frame, anchor="nw")
        self._row_frame.bind("<Configure>", self._update_scroll_region)
        self.results_canvas.bind("<Configure>", self._resize_content)

    def _on_focus(self, event=None) -> None:
        if self._closed:
            return
        # The toplevel bind tag also receives FocusIn from descendant widgets.
        # Redrawing rows there destroys the focused control before its click or
        # key action can run. Only handle a focus event for the window itself,
        # and keep that refresh non-destructive.
        if event is not None:
            try:
                if event.widget is not self.window:
                    return
            except AttributeError:
                return
        self.refresh_state(redraw=False)

    def _update_scroll_region(self, _event=None) -> None:
        if not self._closed:
            self.results_canvas.configure(scrollregion=self.results_canvas.bbox("all"))

    def _resize_content(self, event) -> None:
        if not self._closed:
            self.results_canvas.itemconfigure(self._canvas_window, width=event.width)

    def _search_changed(self, *_args) -> None:
        if self._closed:
            return
        query = self.query_var.get().strip()
        if not query:
            self.show_category(self._selected_category, reload=False)
            return
        self.heading_var.set("搜索结果")
        self.description_var.set("仅搜索内置设置目录；不会扫描文件、窗口、任务正文或剪贴板。最多显示 30 项。")
        try:
            results = search_settings(query, limit=30)
        except (TypeError, ValueError):
            results = ()
        self._replace_rows()
        if not results:
            ttk.Label(self._row_frame, text="没有匹配的设置或功能。", foreground="#64748b").pack(anchor="w", pady=12)
            return
        for result in results:
            entry = SettingEntry(
                result.entry_id, result.entry_title, result.description,
                route_id=result.route_id, integrated=result.integrated, control_id=result.control_id,
            )
            self._render_entry(entry, result.category_title)

    def clear_search(self) -> None:
        self.query_var.set("")
        self.search_entry.focus_set()

    def show_category(self, category: SettingCategory, *, reload: bool = True) -> None:
        if self._closed:
            return
        self._selected_category = category
        self.heading_var.set(category.title)
        self.description_var.set(category.description)
        if reload:
            self.refresh_state(redraw=False)
        self._replace_rows()
        for category_id, button in self._category_buttons.items():
            button.state(["pressed"] if category_id == category.category_id else ["!pressed"])
        for entry in category.entries:
            self._render_entry(entry, category.title)

    def refresh_state(self, *, redraw: bool = True) -> None:
        if self._closed:
            return
        try:
            values = self.status_provider()
            self._statuses = values if isinstance(values, Mapping) else {}
        except Exception:
            self._statuses = {}
        try:
            controls = self.controls_provider()
            self._control_values = controls if isinstance(controls, Mapping) else {}
        except Exception:
            self._control_values = {}
        try:
            self._preferences, self._preferences_notice = self.preferences_provider()
            if not isinstance(self._preferences, UIPreferences):
                self._preferences = DEFAULT_PREFERENCES
                self._preferences_notice = "界面偏好未知；使用默认设置。"
        except Exception:
            self._preferences, self._preferences_notice = DEFAULT_PREFERENCES, "界面偏好无法读取；使用默认设置。"
        self.status_var.set(self._preferences_notice or "状态已从当前本地服务刷新。")
        if self._applied_theme != self._preferences.theme:
            self._logo = apply_brand(self.window, theme=self._preferences.theme, title="掌灯 · 设置与功能状态")
            self._applied_theme = self._preferences.theme
        try:
            self.results_canvas.configure(background="#18212f" if self._preferences.theme == "dark" else "#ffffff")
        except tk.TclError:
            pass
        if redraw:
            if self.query_var.get().strip():
                self._search_changed()
            else:
                self.show_category(self._selected_category, reload=False)

    def _replace_rows(self) -> None:
        assert self._row_frame is not None
        for child in self._row_frame.winfo_children():
            child.destroy()

    def _render_entry(self, entry: SettingEntry, category_title: str) -> None:
        assert self._row_frame is not None
        row = ttk.Frame(self._row_frame, padding=(10, 8))
        row.pack(fill="x", pady=(0, 6))
        row.columnconfigure(0, weight=1)
        ttk.Label(row, text=entry.title, font=("Microsoft YaHei UI", 10, "bold")).grid(row=0, column=0, sticky="w")
        ttk.Label(row, text=category_title, foreground="#64748b").grid(row=0, column=1, sticky="e", padx=(8, 0))
        ttk.Label(row, text=entry.description, foreground="#475569", wraplength=560, justify="left").grid(
            row=1, column=0, columnspan=2, sticky="w", pady=(3, 4),
        )
        status = self._status_for(entry.entry_id, entry)
        ttk.Label(row, text=status, foreground="#64748b", wraplength=520).grid(row=2, column=0, sticky="w")
        if entry.control_id in {"pause", "dnd"}:
            key = "paused" if entry.control_id == "pause" else "do_not_disturb"
            value = self._control_values.get(key)
            variable = tk.BooleanVar(value=value if type(value) is bool else False)
            widget = ttk.Checkbutton(
                row,
                text="暂停主动建议" if entry.control_id == "pause" else "勿扰模式（监测仍继续）",
                variable=variable,
                command=lambda control=entry.control_id, var=variable: self._change_control(control, var),
            )
            if type(value) is not bool:
                widget.state(["disabled"])
            widget.grid(row=2, column=1, sticky="e", padx=(8, 0))
        elif entry.control_id in {"theme", "density"}:
            variable = tk.StringVar(value=("深色" if self._preferences.theme == "dark" else "浅色")
                                    if entry.control_id == "theme" else
                                    ("紧凑" if self._preferences.density == "compact" else "标准"))
            values = ("浅色", "深色") if entry.control_id == "theme" else ("标准", "紧凑")
            widget = ttk.Combobox(row, textvariable=variable, values=values, state="readonly", width=10)
            widget.bind("<<ComboboxSelected>>", lambda _e, control=entry.control_id, var=variable: self._change_preference(control, var))
            widget.grid(row=2, column=1, sticky="e", padx=(8, 0))
        elif entry.control_id == "shortcuts":
            ttk.Button(row, text="编辑显示与顺序", command=self.open_shortcut_editor).grid(
                row=2, column=1, sticky="e", padx=(8, 0),
            )
        elif entry.control_id == "reset":
            ttk.Button(row, text="恢复默认界面设置", command=self.reset_preferences).grid(
                row=2, column=1, sticky="e", padx=(8, 0),
            )
        elif entry.route_id is not None and entry.integrated:
            ttk.Button(row, text="打开原功能", command=lambda value=entry.route_id: self._navigate(value)).grid(
                row=2, column=1, sticky="e", padx=(8, 0),
            )
        else:
            ttk.Button(row, text="尚未接入", state="disabled").grid(row=2, column=1, sticky="e", padx=(8, 0))
        ttk.Separator(row).grid(row=3, column=0, columnspan=2, sticky="ew", pady=(8, 0))

    def _status_for(self, entry_id: str, entry: SettingEntry) -> str:
        value = self._statuses.get(entry_id)
        if isinstance(value, str) and value:
            return value
        if entry.route_id is not None and entry.integrated:
            return "入口已接入；权限、目标和实时状态由原功能再次核验。"
        if entry.integrated:
            return "状态未知；刷新后重试。"
        return "尚未接入；当前不可配置。"

    def _change_control(self, control_id: str, variable: tk.BooleanVar) -> None:
        try:
            saved = self.on_control_change(control_id, bool(variable.get()))
        except Exception:
            saved = False
        self.refresh_state()
        if not saved:
            messagebox.showwarning("设置未保存", "更改未能确认写入；界面已重新读取权威状态。", parent=self.window)

    def _change_preference(self, control_id: str, variable: tk.StringVar) -> None:
        if control_id == "theme":
            updated = UIPreferences(
                "dark" if variable.get() == "深色" else "light", self._preferences.density,
                self._preferences.shortcut_order, self._preferences.hidden_shortcuts,
            )
        else:
            updated = UIPreferences(
                self._preferences.theme, "compact" if variable.get() == "紧凑" else "standard",
                self._preferences.shortcut_order, self._preferences.hidden_shortcuts,
            )
        try:
            saved = self.on_preferences_change(updated)
        except Exception:
            saved = False
        self.refresh_state(redraw=not saved)
        if not saved:
            messagebox.showwarning("界面设置", "设置保存失败；已保留当前主题和布局。", parent=self.window)
            return
        label = "深色" if updated.theme == "dark" else "浅色"
        if control_id == "density":
            label = "紧凑" if updated.density == "compact" else "标准"
            self.status_var.set(f"内容密度已保存为{label}。")
        else:
            self.status_var.set(f"界面主题已保存为{label}。")

    def open_shortcut_editor(self) -> None:
        if self._shortcut_editor is not None and self._shortcut_editor.exists():
            self._shortcut_editor.window.lift()
            return
        self._shortcut_editor = ShortcutEditor(
            self.window, self._preferences, self.on_preferences_change,
            on_change=self.refresh_state, base_preferences=self._preferences,
        )

    def reset_preferences(self) -> None:
        if not messagebox.askyesno(
            "恢复界面默认设置",
            "这只会恢复掌灯界面主题、内容密度和常用入口显示；不会修改数据库、授权或业务数据。继续吗？",
            parent=self.window,
        ):
            return
        try:
            saved = self.on_preferences_change(DEFAULT_PREFERENCES)
        except Exception:
            saved = False
        if not saved:
            messagebox.showwarning("界面设置", "默认界面设置没有保存。", parent=self.window)
            self.refresh_state()
            return
        self.refresh_state()
        self.status_var.set("默认界面设置已恢复并保存。")

    def _navigate(self, route_id: str) -> None:
        if not self._closed:
            self.on_navigate(route_id)

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        if self._shortcut_editor is not None:
            self._shortcut_editor.close()
            self._shortcut_editor = None
        try:
            self.window.destroy()
        except tk.TclError:
            pass
        if self.on_close is not None:
            self.on_close()


class ShortcutEditor:
    def __init__(self, master, preferences: UIPreferences, save: Callable[[UIPreferences], bool], on_change=None,
                 base_preferences: UIPreferences = DEFAULT_PREFERENCES):
        self.save = save
        self.on_change = on_change
        self._closed = False
        self.order = list(preferences.shortcut_order)
        self.hidden = set(preferences.hidden_shortcuts)
        self.base_preferences = base_preferences
        self.vars: dict[str, tk.BooleanVar] = {}
        self.window = tk.Toplevel(master)
        self.window.title("掌灯 · 常用快捷入口")
        self.window.geometry("600x480")
        self.window.transient(master.winfo_toplevel())
        self.window.protocol("WM_DELETE_WINDOW", self.close)
        self._logo = apply_brand(self.window, theme=preferences.theme, title="掌灯 · 常用快捷入口")
        frame = ttk.Frame(self.window, padding=14)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="调整显示和顺序", font=("Microsoft YaHei UI", 14, "bold")).pack(anchor="w")
        ttk.Label(frame, text="仅显示固定的内置页面；点击不会执行技能或启动操作。", foreground="#64748b").pack(anchor="w", pady=(3, 10))
        self.list_frame = ttk.Frame(frame)
        self.list_frame.pack(fill="both", expand=True)
        controls = ttk.Frame(frame)
        controls.pack(fill="x", pady=(10, 0))
        ttk.Button(controls, text="恢复此页默认", command=self.reset).pack(side="left")
        ttk.Button(controls, text="保存", command=self.commit).pack(side="right")
        ttk.Button(controls, text="取消", command=self.close).pack(side="right", padx=(0, 6))
        self._render()

    def exists(self) -> bool:
        try:
            return bool(self.window.winfo_exists())
        except tk.TclError:
            return False

    def _render(self) -> None:
        for child in self.list_frame.winfo_children():
            child.destroy()
        self.vars = {}
        for index, shortcut_id in enumerate(self.order):
            row = ttk.Frame(self.list_frame, padding=(4, 3))
            row.pack(fill="x")
            variable = tk.BooleanVar(value=shortcut_id not in self.hidden)
            self.vars[shortcut_id] = variable
            ttk.Checkbutton(row, text=SHORTCUT_LABELS[shortcut_id], variable=variable,
                            command=lambda value=shortcut_id: self._toggle(value)).pack(side="left", fill="x", expand=True)
            ttk.Button(row, text="上移", width=5, command=lambda value=shortcut_id: self._move(value, -1),
                       state="normal" if index else "disabled").pack(side="right", padx=(4, 0))
            ttk.Button(row, text="下移", width=5, command=lambda value=shortcut_id: self._move(value, 1),
                       state="normal" if index < len(self.order) - 1 else "disabled").pack(side="right")

    def _toggle(self, shortcut_id: str) -> None:
        if self.vars[shortcut_id].get():
            self.hidden.discard(shortcut_id)
        else:
            self.hidden.add(shortcut_id)

    def _move(self, shortcut_id: str, delta: int) -> None:
        index = self.order.index(shortcut_id)
        target = index + delta
        if not 0 <= target < len(self.order):
            return
        self.order[index], self.order[target] = self.order[target], self.order[index]
        self._render()

    def reset(self) -> None:
        if not messagebox.askyesno("恢复快捷入口", "只恢复快捷入口的显示顺序，不会改动任何业务数据。继续吗？", parent=self.window):
            return
        self.order = list(SHORTCUT_IDS)
        self.hidden.clear()
        self._render()

    def commit(self) -> None:
        current, _notice = self._current_preferences()
        if not self.save(current):
            messagebox.showwarning("快捷入口", "保存失败；偏好没有应用。", parent=self.window)
            return
        if self.on_change is not None:
            self.on_change()
        self.close()

    def _current_preferences(self) -> tuple[UIPreferences, None]:
        # The caller updates only shortcut fields while preserving current theme/density.
        base = DEFAULT_PREFERENCES
        try:
            base = self.base_preferences
        except Exception:
            pass
        hidden = tuple(item for item in self.order if item in self.hidden)
        return UIPreferences(base.theme, base.density, tuple(self.order), hidden), None

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            self.window.destroy()
        except tk.TclError:
            pass
