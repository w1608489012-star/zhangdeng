"""User initiated workspace, favorite, and clipboard controls for Tkinter."""

from __future__ import annotations

import json
import tkinter as tk
from concurrent.futures import Future
from tkinter import messagebox, simpledialog, ttk

from .automation import (
    ClipboardExecutionResult,
    ClipboardTaskService,
    DirectoryOpenPreview,
    DirectoryOpenRequest,
    WorkspaceLaunchPreview,
    WorkspaceLaunchRequest,
    WorkspaceService,
    execute_clipboard_request_and_audit,
)
from .clipboard import (
    ClipboardOperationError, ClipboardSnapshot, TRANSFORM_OPERATION_LABELS,
    WindowsClipboard, transform_snapshot, validate_transform_operations,
)
from .launcher import LaunchOutcome
from .permissions import PermissionDenied
from .tasking import ApplicationLaunchRequest, TaskService, execute_application_launch_and_audit
from .ui_copy import reason_label, safe_error_message, state_label, task_state_label


class AutomationCenterWindow:
    def __init__(self, parent: tk.Misc, tasks: TaskService, launcher, executor,
                 on_quick_favorite=None) -> None:
        self.parent = parent
        self.tasks = tasks
        self.launcher = launcher
        self.executor = executor
        self.on_quick_favorite = on_quick_favorite
        self.workspaces = WorkspaceService(tasks)
        self.clipboard_tasks = ClipboardTaskService(tasks)
        self.clipboard = WindowsClipboard(owner_handle=int(parent.winfo_id()))
        self.store = tasks.store
        try:
            self._return_focus_widget = parent.focus_get()
        except (AttributeError, tk.TclError):
            self._return_focus_widget = None
        self.window = tk.Toplevel(parent)
        self.window.title("掌灯 · 工作空间")
        self.window.geometry("1040x760")
        self.window.minsize(820, 620)
        self.window.protocol("WM_DELETE_WINDOW", self.close)
        self._workspace_ids: list[str] = []
        self._workspace_items: list[tuple[str, int]] = []
        self._loaded_workspace_id: str | None = None
        self._workspace_saved_snapshot: tuple[str, str, tuple[tuple[str, int], ...]] = ("", "", ())
        self._target_options: list[tuple[str, int, str]] = []
        self._favorite_rows: list[dict] = []
        self._current_workspace_run_id: str | None = None
        self._active_future: Future | None = None
        self._active_kind: str | None = None
        self._active_meta: dict = {}
        self._poll_id: str | None = None
        self._clipboard_preview = None
        self._clipboard_render_after: str | None = None
        self._clipboard_generation = 0
        self._workspace_preview_dialog: tk.Toplevel | None = None
        self._workspace_preview: WorkspaceLaunchPreview | None = None
        self._workspace_preview_resolving = False
        self._closed = False
        self.status_var = tk.StringVar(value="就绪。功能均按用户主动操作执行。")
        self._build()
        self.refresh_workspaces()
        self.refresh_targets()
        self.refresh_favorites()
        self.refresh_recent_run()

    def _build(self) -> None:
        outer = ttk.Frame(self.window, padding=10)
        outer.pack(fill="both", expand=True)
        header = ttk.Frame(outer, style="SB.TFrame")
        header.pack(fill="x")
        ttk.Label(header, text="工作空间", style="SB.PageTitle.TLabel").pack(side="left", anchor="w")
        ttk.Label(
            header, text="1 选择　·　2 配置并保存　·　3 预览后按提示确认",
            style="SB.Subdued.TLabel",
        ).pack(side="right", anchor="e")
        ttk.Label(
            outer,
            text="整理已登记的应用与目录；实际权限仍由原服务逐项复核。",
            wraplength=980, style="SB.Subtitle.TLabel",
        ).pack(anchor="w", pady=(2, 8))
        self.status_label = ttk.Label(
            outer, textvariable=self.status_var, wraplength=780,
            style="SB.Subtitle.TLabel",
        )
        self.status_label.pack(side="bottom", anchor="w", fill="x", pady=(8, 0))
        self.tabs = ttk.Notebook(outer)
        self.tabs.pack(fill="both", expand=True)
        self.workspace_tab = ttk.Frame(self.tabs, padding=8)
        self.favorites_tab = ttk.Frame(self.tabs, padding=8)
        self.clipboard_tab = ttk.Frame(self.tabs, padding=8)
        self.tabs.add(self.workspace_tab, text="场景工作空间")
        self.tabs.add(self.favorites_tab, text="常用入口")
        self.tabs.add(self.clipboard_tab, text="剪贴板文本")
        self._build_workspace_tab()
        self._build_favorites_tab()
        self._build_clipboard_tab()

    def select_tab(self, tab: str) -> None:
        """Select one of the existing, reviewed workspace-center pages."""
        target = {
            "workspace": self.workspace_tab,
            "favorites": self.favorites_tab,
            "clipboard": self.clipboard_tab,
        }.get(tab)
        if target is not None:
            self.tabs.select(target)

    def _build_workspace_tab(self) -> None:
        pane = ttk.Panedwindow(self.workspace_tab, orient="horizontal")
        pane.pack(fill="both", expand=True)
        left = ttk.Frame(pane, padding=(0, 0, 10, 0))
        right = ttk.Frame(pane)
        pane.add(left, weight=1)
        pane.add(right, weight=2)

        self.workspace_group = ttk.LabelFrame(
            left, text="1 · 选择工作空间", style="SB.Card.TLabelframe",
        )
        self.workspace_group.pack(fill="x")
        self.workspace_list = tk.Listbox(
            self.workspace_group, activestyle="none", height=10,
            relief="flat", borderwidth=0, highlightthickness=1,
        )
        self.workspace_list.configure(xscrollcommand=lambda first, last: self.workspace_list_xscrollbar.set(first, last))
        self.workspace_list_xscrollbar = ttk.Scrollbar(
            self.workspace_group, orient="horizontal", command=self.workspace_list.xview,
        )
        self.workspace_list.bind("<<ListboxSelect>>", self._on_workspace_selection)
        self.workspace_empty_label = ttk.Label(
            self.workspace_group,
            text="还没有已保存的工作空间。\n点“新建”开始；添加目标并保存后，再预览启动计划。",
            style="SB.Subdued.TLabel", wraplength=220, justify="left",
        )

        manage_group = ttk.LabelFrame(
            left, text="草稿与配置操作", style="SB.Card.TLabelframe",
        )
        manage_group.pack(fill="x", pady=(8, 0))
        self.workspace_actions = ttk.Frame(manage_group, style="SB.CardInner.TFrame")
        self.workspace_actions.pack(fill="x")
        for column in range(2):
            self.workspace_actions.grid_columnconfigure(column, weight=1, uniform="workspace-actions")
        self.workspace_manage_buttons = {}
        for index, (label, command) in enumerate((
            ("新建", self.new_workspace), ("复制", self.copy_workspace),
            ("启用 / 停用", self.toggle_workspace), ("删除配置", self.delete_workspace),
        )):
            button = ttk.Button(self.workspace_actions, text=label, command=command)
            button.grid(
                row=index // 2, column=index % 2, sticky="ew", padx=3, pady=3,
            )
            self.workspace_manage_buttons[label] = button
        self.workspace_preview_button = ttk.Button(
            left, text="3 · 预览计划并启动…", command=self.preview_workspace,
            style="SB.Primary.TButton",
        )
        self.workspace_preview_button.pack(fill="x", pady=(8, 0))
        self.workspace_favorite_button = ttk.Button(
            left, text="收藏选中工作空间", command=self.favorite_selected_workspace,
        )
        self.workspace_favorite_button.pack(fill="x", pady=(4, 0))

        form = ttk.LabelFrame(
            right, text="2 · 编辑启动顺序并保存", padding=10, style="SB.Card.TLabelframe",
        )
        form.pack(fill="x", pady=(0, 8))
        self.workspace_name = tk.StringVar()
        self.workspace_description = tk.StringVar()
        name_row = ttk.Frame(form, style="SB.CardInner.TFrame")
        name_row.pack(fill="x")
        ttk.Label(name_row, text="名称", width=8, anchor="w").pack(side="left")
        self.workspace_name_entry = ttk.Entry(name_row, textvariable=self.workspace_name)
        self.workspace_name_entry.pack(side="left", fill="x", expand=True)
        description_row = ttk.Frame(form, style="SB.CardInner.TFrame")
        description_row.pack(fill="x", pady=(5, 0))
        ttk.Label(description_row, text="说明", width=8, anchor="w").pack(side="left")
        self.workspace_description_entry = ttk.Entry(
            description_row, textvariable=self.workspace_description,
        )
        self.workspace_description_entry.pack(side="left", fill="x", expand=True)

        ttk.Label(
            form, text="启动目标顺序", style="SB.Section.TLabel",
        ).pack(anchor="w", pady=(10, 4))
        target_row = ttk.Frame(form, style="SB.CardInner.TFrame")
        target_row.pack(fill="x", pady=(0, 5))
        self.target_var = tk.StringVar()
        self.target_combo = ttk.Combobox(
            target_row, textvariable=self.target_var, state="readonly",
        )
        self.target_combo.pack(side="left", fill="x", expand=True)
        ttk.Button(
            target_row, text="添加到顺序", command=self.add_workspace_item,
        ).pack(side="left", padx=(6, 0))

        self.workspace_item_list = tk.Listbox(
            form, activestyle="none", height=5,
            relief="flat", borderwidth=0, highlightthickness=1,
        )
        self.workspace_item_list.configure(
            xscrollcommand=lambda first, last: self.workspace_item_xscrollbar.set(first, last),
        )
        self.workspace_item_xscrollbar = ttk.Scrollbar(
            form, orient="horizontal", command=self.workspace_item_list.xview,
        )
        self.workspace_items_empty_label = ttk.Label(
            form, text="尚未添加目标；请从上方选择已登记的应用或目录。",
            style="SB.Subdued.TLabel", wraplength=430, justify="left",
        )
        self.workspace_items_empty_label.pack(fill="x", pady=(2, 4))
        item_actions = ttk.Frame(form, style="SB.CardInner.TFrame")
        item_actions.pack(fill="x", pady=(6, 0))
        ttk.Button(
            item_actions, text="从列表移除", command=self.remove_workspace_item,
        ).pack(side="left")
        ttk.Button(
            item_actions, text="上移", command=lambda: self.move_workspace_item(-1),
        ).pack(side="left", padx=(6, 0))
        ttk.Button(
            item_actions, text="下移", command=lambda: self.move_workspace_item(1),
        ).pack(side="left", padx=(6, 0))
        ttk.Button(
            item_actions, text="保存配置", command=self.save_workspace,
            style="SB.Primary.TButton",
        ).pack(side="right")

        preview_frame = ttk.LabelFrame(
            right, text="预览与最近结果", padding=10,
            style="SB.Card.TLabelframe",
        )
        self.workspace_preview_frame = preview_frame
        preview_frame.pack(fill="x")
        self.run_content = ttk.Frame(preview_frame, style="SB.CardInner.TFrame")
        self.run_content.pack(fill="both", expand=True)
        columns = ("order", "target", "status", "request", "ready", "details", "path")
        self.run_tree = ttk.Treeview(
            self.run_content, columns=columns, show="headings", height=10,
        )
        self.run_tree_xscrollbar = ttk.Scrollbar(
            self.run_content, orient="horizontal", command=self.run_tree.xview,
        )
        self.run_tree.configure(xscrollcommand=self.run_tree_xscrollbar.set)
        headings = {
            "order": "顺序", "target": "目标", "status": "状态", "request": "启动请求",
            "ready": "运行确认", "details": "结果说明", "path": "目标路径",
        }
        widths = {"order": 48, "target": 110, "status": 92, "request": 90,
                  "ready": 92, "details": 250, "path": 280}
        for column in columns:
            self.run_tree.heading(column, text=headings[column])
            self.run_tree.column(column, width=widths[column], stretch=column in {"details", "path"})
        self.run_empty_label = ttk.Label(
            self.run_content, text="暂无执行记录。选择工作空间并确认预览后，结果会显示在这里。",
            style="SB.Subdued.TLabel", wraplength=460, justify="left",
        )
        self.run_actions = ttk.Frame(preview_frame, style="SB.CardInner.TFrame")
        self.run_actions.pack(fill="x", pady=(8, 0))
        ttk.Button(
            self.run_actions, text="刷新最近执行", command=self.refresh_recent_run,
        ).pack(side="left")
        self.cancel_workspace_button = ttk.Button(
            self.run_actions, text="取消后续项目", command=self.cancel_workspace_run,
            state="disabled",
        )
        self.cancel_workspace_button.pack(side="left", padx=(6, 0))
        self._update_workspace_action_states()

    def _on_workspace_selection(self, _event=None) -> None:
        self._update_workspace_action_states()
        self.load_selected_workspace()

    def _workspace_draft_snapshot(self) -> tuple[str, str, tuple[tuple[str, int], ...]]:
        try:
            name = str(self.workspace_name.get())
            description = str(self.workspace_description.get())
        except (AttributeError, tk.TclError):
            name, description = "", ""
        items = tuple(getattr(self, "_workspace_items", ()))
        return name, description, items

    def _workspace_draft_is_dirty(self) -> bool:
        current = self._workspace_draft_snapshot()
        saved = getattr(self, "_workspace_saved_snapshot", current)
        return current != saved

    def _confirm_discard_workspace_draft(self, action: str) -> bool:
        if not self._workspace_draft_is_dirty():
            return True
        try:
            return bool(messagebox.askyesno(
                "未保存的工作空间更改",
                f"当前编辑尚未保存；{action}会放弃这些编辑。是否继续？",
                parent=self.window,
            ))
        except (AttributeError, tk.TclError):
            return False

    def _restore_workspace_list_selection(self) -> None:
        try:
            self.workspace_list.selection_clear(0, tk.END)
            current = getattr(self, "_loaded_workspace_id", None)
            if current in self._workspace_ids:
                index = self._workspace_ids.index(current)
                self.workspace_list.selection_set(index)
                self.workspace_list.activate(index)
            self._update_workspace_action_states()
        except (AttributeError, tk.TclError):
            pass

    def _update_workspace_action_states(self) -> None:
        buttons = getattr(self, "workspace_manage_buttons", None)
        if not buttons:
            return
        try:
            selected = self.selected_workspace_id() is not None
        except (AttributeError, tk.TclError):
            selected = False
        for label, button in buttons.items():
            if label != "新建":
                button.configure(state="normal" if selected else "disabled")
        preview = getattr(self, "workspace_preview_button", None)
        if preview is not None:
            preview.configure(state="normal" if selected else "disabled")
        favorite = getattr(self, "workspace_favorite_button", None)
        if favorite is not None:
            favorite.configure(state="normal" if selected else "disabled")
    def _build_favorites_tab(self) -> None:
        controls = ttk.Frame(self.favorites_tab)
        controls.pack(fill="x", pady=(0, 6))
        self.favorite_query = tk.StringVar()
        ttk.Label(controls, text="筛选").pack(side="left")
        ttk.Entry(controls, textvariable=self.favorite_query, width=30).pack(side="left", padx=5)
        ttk.Button(controls, text="应用筛选", command=self.refresh_favorites).pack(side="left")
        self.favorite_enabled_only = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            controls, text="仅显示已启用", variable=self.favorite_enabled_only,
            command=self.refresh_favorites,
        ).pack(side="left", padx=10)
        ttk.Label(
            self.favorites_tab,
            text="每次点击都会重新检查对应技能、应用路径或目录授权，并要求本次确认。",
        ).pack(anchor="w", pady=(0, 5))
        columns = ("type", "name", "favorite", "access", "path")
        self.favorite_tree = ttk.Treeview(self.favorites_tab, columns=columns, show="headings", height=20)
        for column, title, width in (
            ("type", "类型", 100), ("name", "名称", 180), ("favorite", "入口状态", 90),
            ("access", "当前授权", 100), ("path", "本地目标", 500),
        ):
            self.favorite_tree.heading(column, text=title)
            self.favorite_tree.column(column, width=width, stretch=column == "path")
        self.favorite_tree.pack(fill="both", expand=True)
        buttons = ttk.Frame(self.favorites_tab)
        buttons.pack(fill="x", pady=(6, 0))
        for label, command in (
            ("打开 / 启动", self.activate_favorite), ("启用 / 停用入口", self.toggle_favorite),
            ("删除收藏", self.delete_favorite), ("上移", lambda: self.move_favorite(-1)),
            ("下移", lambda: self.move_favorite(1)), ("添加应用 / 目录…", self.add_favorite_dialog),
        ):
            ttk.Button(buttons, text=label, command=command).pack(side="left", padx=(0, 5))

    def _build_clipboard_tab(self) -> None:
        ttk.Label(
            self.clipboard_tab,
            text="仅在点击读取后访问 Windows 的 CF_UNICODETEXT。不会监听剪贴板、保存正文或上传数据。",
            wraplength=960,
        ).pack(anchor="w", pady=(0, 8))
        options = ttk.LabelFrame(self.clipboard_tab, text="转换规则", padding=8)
        options.pack(fill="x", pady=(0, 8))
        changed = self._update_clipboard_order_text
        self.trim_var = tk.BooleanVar(value=True)
        self.newline_var = tk.BooleanVar(value=True)
        self.trailing_var = tk.BooleanVar(value=False)
        self.collapse_blank_var = tk.BooleanVar(value=False)
        self.dedupe_var = tk.BooleanVar(value=False)
        self.tabs_var = tk.BooleanVar(value=False)
        self.tab_width_var = tk.StringVar(value="4")
        self.format_json_var = tk.BooleanVar(value=False)
        self.case_var = tk.StringVar(value="none")
        row_one = ttk.Frame(options)
        row_one.pack(fill="x")
        ttk.Checkbutton(row_one, text="统一换行为 LF", variable=self.newline_var,
                        command=changed).pack(side="left", padx=(0, 12))
        ttk.Checkbutton(row_one, text="清理首尾空白", variable=self.trim_var,
                        command=changed).pack(side="left", padx=(0, 12))
        ttk.Checkbutton(row_one, text="清理每行行尾空白", variable=self.trailing_var,
                        command=changed).pack(side="left", padx=(0, 12))
        row_two = ttk.Frame(options)
        row_two.pack(fill="x", pady=(5, 0))
        ttk.Checkbutton(row_two, text="连续空行合并为一行", variable=self.collapse_blank_var,
                        command=changed).pack(side="left", padx=(0, 12))
        ttk.Checkbutton(row_two, text="按首次出现顺序删除重复行", variable=self.dedupe_var,
                        command=changed).pack(side="left", padx=(0, 12))
        ttk.Checkbutton(row_two, text="制表符替换为空格", variable=self.tabs_var,
                        command=changed).pack(side="left", padx=(0, 4))
        self.tab_width_combo = ttk.Combobox(
            row_two, textvariable=self.tab_width_var, values=("2", "4", "8"),
            width=3, state="readonly",
        )
        self.tab_width_combo.pack(side="left")
        self.tab_width_combo.bind("<<ComboboxSelected>>", lambda _event: changed())
        row_three = ttk.Frame(options)
        row_three.pack(fill="x", pady=(5, 0))
        ttk.Checkbutton(row_three, text="按 JSON 格式整理（需单独执行）",
                        variable=self.format_json_var, command=changed).pack(side="left", padx=(0, 12))
        ttk.Label(row_three, text="英文字母").pack(side="left")
        for label, value in (("不变", "none"), ("大写", "uppercase"), ("小写", "lowercase")):
            ttk.Radiobutton(
                row_three, text=label, variable=self.case_var, value=value,
                command=changed,
            ).pack(side="left")
        self.clipboard_order_var = tk.StringVar(value="")
        ttk.Label(options, textvariable=self.clipboard_order_var, wraplength=930).pack(
            anchor="w", pady=(6, 0),
        )
        ttk.Label(
            options,
            text="提示：首尾 / 行尾清理会删除空白；合并空行和去重会删除重复内容；换行、制表符和 JSON 格式整理会改变内容。请检查预览后再确认。",
            wraplength=930,
        ).pack(anchor="w", pady=(4, 0))
        self._update_clipboard_order_text()
        actions = ttk.Frame(self.clipboard_tab)
        actions.pack(fill="x", pady=(0, 6))
        ttk.Button(actions, text="主动读取并生成预览", command=self.read_clipboard).pack(side="left")
        self.write_clipboard_button = ttk.Button(
            actions, text="确认写回预览文本", command=self.write_clipboard, state="disabled",
        )
        self.write_clipboard_button.pack(side="left", padx=(6, 0))
        ttk.Button(actions, text="清除预览", command=self.clear_clipboard_preview).pack(side="left", padx=(6, 0))
        self.clipboard_info = tk.StringVar(value="尚未主动读取剪贴板。")
        ttk.Label(self.clipboard_tab, textvariable=self.clipboard_info).pack(anchor="w", pady=(0, 4))
        self.clipboard_text = tk.Text(self.clipboard_tab, wrap="word", height=20, undo=False)
        self.clipboard_text.pack(fill="both", expand=True)

    def refresh_targets(self) -> None:
        self._target_options = []
        for row in self.store.application_targets():
            self._target_options.append(("application", int(row["id"]), str(row["display_name"])))
        for row in self.store.list_file_directories():
            grant = self.store.file_directory_grant(
                int(row["id"]), "filesystem.open_directory", "filesystem.open_directory",
            )
            if bool(row["enabled"]) and grant is not None and bool(grant["enabled"]):
                self._target_options.append(("directory", int(row["id"]), str(row["canonical_path"])))
        values = [
            f"{'应用' if kind == 'application' else '目录'}｜{name}｜#{target_id}"
            for kind, target_id, name in self._target_options
        ]
        self.target_combo.configure(values=values)
        if values and self.target_combo.current() < 0:
            self.target_combo.current(0)

    def refresh_workspaces(self, select_id: str | None = None) -> None:
        try:
            rows = self.workspaces.list_workspaces()
        except Exception:
            self.status_var.set("工作空间读取失败；列表未更新，未将错误显示为空列表。")
            return
        self._workspace_ids = [str(row["workspace_id"]) for row in rows]
        self.workspace_list.delete(0, tk.END)
        for row in rows:
            state = "启用" if row["enabled"] else "停用"
            self.workspace_list.insert(tk.END, f"{state}｜{row['name']}｜{len(row['items'])} 个启动目标")
        empty_label = getattr(self, "workspace_empty_label", None)
        if empty_label is not None:
            if rows:
                empty_label.pack_forget()
                self.workspace_list.configure(height=min(len(rows), 10))
                if len(rows) <= 3:
                    self.workspace_group.pack_configure(fill="x", expand=False)
                else:
                    self.workspace_group.pack_configure(fill="both", expand=True)
                if not self.workspace_list.winfo_manager():
                    self.workspace_list.pack(fill="both", expand=True)
                scrollbar = getattr(self, "workspace_list_xscrollbar", None)
                if scrollbar is not None and not scrollbar.winfo_manager():
                    scrollbar.pack(fill="x")
            else:
                self.workspace_group.pack_configure(fill="x", expand=False)
                self.workspace_list.pack_forget()
                scrollbar = getattr(self, "workspace_list_xscrollbar", None)
                if scrollbar is not None:
                    scrollbar.pack_forget()
                if not empty_label.winfo_manager():
                    empty_label.pack(fill="x", padx=10, pady=10)
        if not rows:
            self.status_var.set("当前没有已保存的工作空间。")
        if rows:
            target_count = sum(len(row["items"]) for row in rows)
            self.status_var.set(
                f"已读取 {len(rows)} 个工作空间，共 {target_count} 个启动目标。"
            )
        if select_id in self._workspace_ids:
            index = self._workspace_ids.index(select_id)
            self.workspace_list.selection_set(index)
            self.workspace_list.activate(index)
            self.load_selected_workspace()
        else:
            self._update_workspace_action_states()

    def selected_workspace_id(self) -> str | None:
        selection = self.workspace_list.curselection()
        if not selection or selection[0] >= len(self._workspace_ids):
            return None
        return self._workspace_ids[selection[0]]

    def load_selected_workspace(self, *, force: bool = False) -> bool:
        workspace_id = self.selected_workspace_id()
        self._update_workspace_action_states()
        if workspace_id is None:
            return False
        if (workspace_id == getattr(self, "_loaded_workspace_id", None)
                and not force):
            # Refreshing the list or clicking the selected row must not overwrite
            # an in-progress edit with the same persisted workspace.
            return True
        if not force and not self._confirm_discard_workspace_draft(
            "切换工作空间",
        ):
            self._restore_workspace_list_selection()
            return False
        row = self.store.workspace(workspace_id)
        if row is None:
            return False
        self.workspace_name.set(str(row["name"]))
        self.workspace_description.set(str(row["description"]))
        self._workspace_items = [
            (str(item["target_type"]), int(item["target_id"]))
            for item in self.store.workspace_items(workspace_id)
        ]
        self._loaded_workspace_id = workspace_id
        self._workspace_saved_snapshot = self._workspace_draft_snapshot()
        self._render_workspace_items()
        self.refresh_recent_run()
        return True

    def new_workspace(self, *, force: bool = False) -> None:
        if not force and not self._confirm_discard_workspace_draft("新建工作空间"):
            return
        self.workspace_list.selection_clear(0, tk.END)
        self._update_workspace_action_states()
        self.workspace_name.set("")
        self.workspace_description.set("")
        self._workspace_items = []
        self._loaded_workspace_id = None
        self._workspace_saved_snapshot = self._workspace_draft_snapshot()
        self._render_workspace_items()
        self.status_var.set("新建工作空间草稿已就绪；添加目标并保存后才会写入本机配置。")

    def _render_workspace_items(self) -> None:
        self.workspace_item_list.delete(0, tk.END)
        for index, (kind, target_id) in enumerate(self._workspace_items, 1):
            target = self.workspaces._describe_target(kind, target_id)
            self.workspace_item_list.insert(
                tk.END, f"{index}. {'应用' if kind == 'application' else '目录'}｜"
                f"{target['display_name']}｜{target['target_path']}",
            )
        empty_label = getattr(self, "workspace_items_empty_label", None)
        if empty_label is not None:
            if self._workspace_items:
                empty_label.pack_forget()
                if not self.workspace_item_list.winfo_manager():
                    self.workspace_item_list.pack(fill="x")
                scrollbar = getattr(self, "workspace_item_xscrollbar", None)
                if scrollbar is not None and not scrollbar.winfo_manager():
                    scrollbar.pack(fill="x")
            else:
                self.workspace_item_list.pack_forget()
                scrollbar = getattr(self, "workspace_item_xscrollbar", None)
                if scrollbar is not None:
                    scrollbar.pack_forget()
                if not empty_label.winfo_manager():
                    empty_label.pack(fill="x", pady=(2, 4))

    def add_workspace_item(self) -> None:
        index = self.target_combo.current()
        if index < 0 or index >= len(self._target_options):
            messagebox.showinfo("工作空间", "请先选择已登记应用或目录。", parent=self.window)
            return
        kind, target_id, _name = self._target_options[index]
        if (kind, target_id) in self._workspace_items:
            messagebox.showinfo("工作空间", "该启动目标已在计划中。", parent=self.window)
            return
        self._workspace_items.append((kind, target_id))
        self._render_workspace_items()
        self.workspace_item_list.selection_set(tk.END)

    def remove_workspace_item(self) -> None:
        selection = self.workspace_item_list.curselection()
        if selection:
            del self._workspace_items[selection[0]]
            self._render_workspace_items()

    def move_workspace_item(self, delta: int) -> None:
        selection = self.workspace_item_list.curselection()
        if not selection:
            return
        index = selection[0]
        destination = index + delta
        if not 0 <= destination < len(self._workspace_items):
            return
        self._workspace_items[index], self._workspace_items[destination] = (
            self._workspace_items[destination], self._workspace_items[index],
        )
        self._render_workspace_items()
        self.workspace_item_list.selection_set(destination)

    def save_workspace(self) -> None:
        try:
            selected = self.selected_workspace_id()
            if selected is None:
                workspace_id = self.workspaces.create_workspace(
                    self.workspace_name.get(), self.workspace_description.get(), self._workspace_items,
                )
            else:
                self.workspaces.update_workspace(
                    selected, self.workspace_name.get(), self.workspace_description.get(),
                    self._workspace_items,
                )
                workspace_id = selected
        except Exception as exc:
            messagebox.showerror("工作空间未保存", safe_error_message("当前操作", exc), parent=self.window)
            return
        self._loaded_workspace_id = workspace_id
        self._workspace_saved_snapshot = self._workspace_draft_snapshot()
        self.refresh_workspaces(workspace_id)
        self.status_var.set("工作空间配置已保存；目标授权仍由各技能单独控制。")

    def copy_workspace(self) -> None:
        selected = self.selected_workspace_id()
        if selected is None:
            return
        if not self._confirm_discard_workspace_draft("复制工作空间"):
            return
        if self._workspace_draft_is_dirty():
            self.load_selected_workspace(force=True)
        source = self.store.workspace(selected)
        name = simpledialog.askstring(
            "复制工作空间", "新名称：", initialvalue=f"{source['name']}（副本）", parent=self.window,
        )
        if not name:
            return
        try:
            copied = self.workspaces.copy_workspace(selected, name)
        except Exception as exc:
            messagebox.showerror("复制失败", safe_error_message("当前操作", exc), parent=self.window)
            return
        self.refresh_workspaces(copied)
        self.status_var.set("工作空间副本已建立；仍可调整目标顺序后再保存。")
 
    def toggle_workspace(self) -> None:
        selected = self.selected_workspace_id()
        if selected is None:
            return
        if not self._confirm_discard_workspace_draft("更改工作空间启用状态"):
            return
        if self._workspace_draft_is_dirty():
            self.load_selected_workspace(force=True)
        row = self.store.workspace(selected)
        try:
            self.workspaces.set_workspace_enabled(selected, not bool(row["enabled"]))
            self.refresh_workspaces(selected)
        except Exception as exc:
            messagebox.showerror("状态未改变", safe_error_message("当前操作", exc), parent=self.window)

    def delete_workspace(self) -> None:
        selected = self.selected_workspace_id()
        if selected is None:
            return
        if not messagebox.askyesno("删除工作空间配置", "仅删除此工作空间及其收藏入口；已生成的执行记录保留。继续？", parent=self.window):
            return
        if not self._confirm_discard_workspace_draft("删除工作空间配置"):
            return
        try:
            self.workspaces.delete_workspace(selected)
        except Exception as exc:
            messagebox.showerror("删除失败", safe_error_message("当前操作", exc), parent=self.window)
            return
        self.new_workspace(force=True)
        self.refresh_workspaces()
        self.refresh_favorites()

    def favorite_selected_workspace(self) -> None:
        selected = self.selected_workspace_id()
        if selected is None:
            return
        try:
            self.workspaces.add_favorite("workspace", selected)
            self.refresh_favorites()
        except Exception as exc:
            messagebox.showerror("未收藏", safe_error_message("当前操作", exc), parent=self.window)

    def _focus_existing_workspace_preview(self) -> bool:
        dialog = self._workspace_preview_dialog
        if dialog is None:
            return False
        try:
            if dialog.winfo_exists():
                dialog.lift()
                return True
        except (AttributeError, tk.TclError):
            self.status_var.set(
                "工作空间预览窗口状态未知；记录仍被保留，请从本地运行记录核对。"
            )
            return True
        preview = self._workspace_preview
        if preview is None:
            self.status_var.set("工作空间预览已关闭，但当前任务状态未知。")
            return True
        self._decline_workspace(preview, dialog)
        return True

    def _release_workspace_preview(self, dialog: tk.Toplevel) -> None:
        if self._workspace_preview_dialog is dialog:
            self._workspace_preview_dialog = None
            self._workspace_preview = None
            self._workspace_preview_resolving = False

    def preview_workspace(self, *, expected_version: int | None = None) -> None:
        if self._focus_existing_workspace_preview():
            return
        selected = self.selected_workspace_id()
        if selected is None:
            messagebox.showinfo("工作空间", "请先选择工作空间。", parent=self.window)
            return
        try:
            if expected_version is None:
                preview = self.workspaces.prepare_launch(selected)
            else:
                preview = self.workspaces.prepare_launch(
                    selected, expected_version=expected_version,
                )
        except Exception as exc:
            messagebox.showerror("不能生成执行计划", safe_error_message("当前操作", exc), parent=self.window)
            return
        self._current_workspace_run_id = preview.run_id
        self.refresh_recent_run()
        self._show_workspace_preview(preview)

    def preview_workspace_id(
        self, workspace_id: str, *, expected_version: int | None = None,
    ) -> None:
        """Open the existing reviewed plan flow for a current workspace id."""
        self.refresh_workspaces(select_id=workspace_id)
        if self.selected_workspace_id() != workspace_id:
            messagebox.showwarning("工作空间已变化", "该工作空间已被删除或无法读取。", parent=self.window)
            return
        if expected_version is None:
            self.preview_workspace()
        else:
            self.preview_workspace(expected_version=expected_version)

    def open_directory_target_id(self, directory_id: int) -> None:
        """Use the existing permission, confirmation, execution, and audit path."""
        try:
            preview = self.workspaces.prepare_directory_open(directory_id)
        except Exception as exc:
            messagebox.showerror("不能打开授权目录", safe_error_message("当前操作", exc), parent=self.window)
            return
        confirmed = messagebox.askyesno(
            "确认打开目录",
            f"通过 Windows Shell 打开此授权目录？\n\n{preview.display_path}",
            parent=self.window,
        )
        if not confirmed:
            self.workspaces.approve_directory_open(preview, user_confirmed=False)
            return
        try:
            request = self.workspaces.approve_directory_open(preview, user_confirmed=True)
            if request is not None:
                self._start_future(
                    "directory", self.workspaces.execute_directory_open_request,
                    request, meta={"request": request},
                )
        except Exception as exc:
            messagebox.showerror("目录打开请求未能提交", safe_error_message("当前操作", exc), parent=self.window)

    def _show_workspace_preview(self, preview: WorkspaceLaunchPreview) -> None:
        dialog = tk.Toplevel(self.window)
        self._workspace_preview_dialog = dialog
        self._workspace_preview = preview
        self._workspace_preview_resolving = False
        dialog.title("确认工作空间启动")
        dialog.geometry("820x580")
        dialog.transient(self.window)

        def close_preview(_event=None):
            self._decline_workspace(preview, dialog)
            return "break"

        dialog.protocol("WM_DELETE_WINDOW", close_preview)
        dialog.bind("<Escape>", close_preview, add="+")
        frame = ttk.Frame(dialog, padding=10)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="以下为完整执行顺序。每项运行前仍会复核技能、授权和目标。", wraplength=780).pack(anchor="w")
        text_colors = {}
        try:
            style = ttk.Style(dialog)
            foreground = style.lookup("TEntry", "foreground")
            text_colors = {
                "background": style.lookup("TEntry", "fieldbackground") or "white",
                "foreground": foreground or "black",
                "insertbackground": foreground or "black",
                "selectbackground": style.lookup("TCombobox", "selectbackground") or "#4D68C8",
            }
        except (AttributeError, tk.TclError):
            pass
        preview_body = ttk.Frame(frame, style="SB.CardInner.TFrame")
        preview_body.pack(fill="both", expand=True, pady=6)
        text = tk.Text(preview_body, wrap="word", height=22, **text_colors)
        text.pack(side="left", fill="both", expand=True)
        if hasattr(text, "yview"):
            text_scrollbar = ttk.Scrollbar(preview_body, orient="vertical", command=text.yview)
            text.configure(yscrollcommand=text_scrollbar.set)
            text_scrollbar.pack(side="right", fill="y")
        lines = [f"工作空间：{preview.workspace_name}", f"设备状态：{_device_state_label(preview.device_state)}"]
        if preview.device_warning:
            lines.append(f"设备提醒：{reason_label(preview.device_warning)}")
        for item in preview.items:
            state = (
                "可执行（执行时仍会复核）" if item.state == "ready"
                else "当前目标未通过状态或授权核对；此项目未启动。"
            )
            lines.extend((
                f"\n{item.item_index + 1}. {'应用' if item.target_type == 'application' else '目录'}｜{item.display_name}",
                f"目标：{item.target_path}", f"预览状态：{state}",
            ))
        text.insert("1.0", "\n".join(lines))
        text.configure(state="disabled")
        buttons = ttk.Frame(frame)
        buttons.pack(fill="x")

        def confirm() -> None:
            if self._workspace_preview_dialog is not dialog or self._workspace_preview_resolving:
                return
            self._workspace_preview_resolving = True
            try:
                request = self.workspaces.approve_launch(preview, user_confirmed=True)
                if request is None:
                    raise RuntimeError("工作空间服务未返回本次已确认的执行请求")
                self._start_future(
                    "workspace", self.workspaces.execute_launch_request,
                    request, self.launcher, self.workspaces.cancel_event(request.run_id),
                    meta={"request": request},
                )
            except Exception as exc:
                task = None
                run = None
                try:
                    task = self.store.get_task(preview.task_id)
                    run = self.store.workspace_run(preview.run_id)
                except Exception:
                    pass
                self.status_var.set(
                    "工作空间确认或提交状态尚未确认；没有重复提交。"
                    "请勿重试，先查看运行记录并核对当前状态。"
                )
                try:
                    messagebox.showerror("工作空间任务状态需核对", self.status_var.get(), parent=dialog)
                except tk.TclError:
                    pass
                try:
                    self.refresh_recent_run()
                except Exception:
                    pass
                if task is not None and run is not None and task["status"] == "awaiting_authorization" and run["state"] == "awaiting_authorization":
                    self._workspace_preview_resolving = False
                    return
                self._release_workspace_preview(dialog)
                try:
                    dialog.destroy()
                except tk.TclError:
                    pass
                return
            self._release_workspace_preview(dialog)
            try:
                dialog.destroy()
            except tk.TclError:
                pass

        ttk.Button(buttons, text="确认本次计划", command=confirm).pack(side="left")
        ttk.Button(buttons, text="取消", command=close_preview).pack(side="left", padx=6)

    def _decline_workspace(
        self, preview: WorkspaceLaunchPreview, dialog: tk.Toplevel, *, notify: bool = True,
    ) -> None:
        if self._workspace_preview_dialog is not dialog or self._workspace_preview_resolving:
            return
        self._workspace_preview_resolving = True
        try:
            task = self.store.get_task(preview.task_id)
            run = self.store.workspace_run(preview.run_id)
            if task is None or run is None:
                raise RuntimeError("工作空间任务或运行记录当前不可读取")
            task_state = str(task["status"])
            run_state = str(run["state"])
            if task_state == "awaiting_authorization" and run_state == "awaiting_authorization":
                self.workspaces.approve_launch(preview, user_confirmed=False)
                task = self.store.get_task(preview.task_id)
                run = self.store.workspace_run(preview.run_id)
                if task is None or run is None or task["status"] != "cancelled" or run["state"] != "cancelled":
                    raise RuntimeError("拒绝请求后未能确认任务和运行记录均已取消")
                message = "工作空间计划已取消。"
            elif task_state == "cancelled" and run_state == "cancelled":
                message = "工作空间计划已取消。"
            elif (task_state, run_state) in {
                ("pending", "pending"), ("pending", "running"),
                ("running", "pending"), ("running", "running"),
                ("completed", "completed"),
                ("failed", "failed"), ("failed", "partial_failure"),
            }:
                message = (
                    f"工作空间当前状态为“{task_state_label(task_state)}”；"
                    "关闭预览不会更改已保存结果，请在运行记录中核对。"
                )
            else:
                raise RuntimeError(f"任务和运行记录状态不一致或无法安全判定：{task_state}/{run_state}")
        except Exception as exc:
            task = None
            run = None
            try:
                task = self.store.get_task(preview.task_id)
                run = self.store.workspace_run(preview.run_id)
            except Exception:
                pass
            if task is not None and run is not None and task["status"] == "cancelled" and run["state"] == "cancelled":
                message = "工作空间计划已取消。"
            else:
                self._workspace_preview_resolving = False
                state_parts = []
                if task is not None:
                    state_parts.append(f"任务状态：{task_state_label(task['status'])}")
                if run is not None:
                    state_parts.append(f"运行状态：{_workspace_state(str(run['state']))}")
                current_state = (
                    "当前记录：" + "；".join(state_parts) + "。"
                    if state_parts else "任务和运行状态暂时无法读取。"
                )
                self.status_var.set(
                    "工作空间取消状态未知；预览仍保留，没有宣称已取消。"
                    "请勿重试，先查看运行记录并核对当前状态。"
                    f"任务编号：{preview.task_id}；运行编号：{preview.run_id}。"
                    + current_state
                )
                if notify:
                    try:
                        messagebox.showwarning(
                            "工作空间取消状态未知", self.status_var.get(), parent=dialog,
                        )
                    except tk.TclError:
                        pass
                try:
                    self.refresh_recent_run()
                except Exception:
                    pass
                return
        self._release_workspace_preview(dialog)
        self.status_var.set(message)
        try:
            self.refresh_recent_run()
        except Exception:
            pass
        try:
            dialog.destroy()
        except tk.TclError:
            pass

    def refresh_recent_run(self) -> None:
        for item in self.run_tree.get_children():
            self.run_tree.delete(item)
        active = (self.store.workspace_run(self._current_workspace_run_id)
                  if self._current_workspace_run_id else None)
        selected = self.selected_workspace_id()
        runs = ([active] if active is not None else
                (self.store.workspace_runs(selected, 1) if selected else self.store.workspace_runs(limit=1)))
        if not runs:
            self.run_tree.pack_forget()
            run_scrollbar = getattr(self, "run_tree_xscrollbar", None)
            if run_scrollbar is not None:
                run_scrollbar.pack_forget()
            self.run_empty_label.configure(
                text=(
                    "此工作空间没有执行记录。预览确认后，结果会显示在这里。"
                    if selected else
                    "暂无执行记录。选择工作空间并确认预览后，结果会显示在这里。"
                ),
            )
            self.workspace_preview_frame.pack_configure(fill="x", expand=False)
            if not self.run_empty_label.winfo_manager():
                self.run_empty_label.pack(fill="x", padx=10, pady=8)
            self.cancel_workspace_button.configure(state="disabled")
            return
        self.workspace_preview_frame.pack_configure(fill="both", expand=True)
        self.run_empty_label.pack_forget()
        if not self.run_tree.winfo_manager():
            self.run_tree.pack(fill="both", expand=True)
        run_scrollbar = getattr(self, "run_tree_xscrollbar", None)
        if run_scrollbar is not None and not run_scrollbar.winfo_manager():
            run_scrollbar.pack(fill="x")
        run_id = str(runs[0]["run_id"])
        for item in self.store.workspace_run_items(run_id):
            self.run_tree.insert("", "end", values=(
                int(item["item_index"]) + 1,
                f"{'应用' if item['target_type'] == 'application' else '目录'}｜{item['display_name']}",
                _workspace_state(str(item["state"])),
                _truth_label(item["request_submitted"]),
                _truth_label(item["process_confirmed_running"]),
                _workspace_result_summary(item["state"], item["result_category"]),
                item["target_path"],
            ))
        self.cancel_workspace_button.configure(
            state="normal" if runs[0]["state"] in {"pending", "running", "awaiting_authorization"} else "disabled",
        )

    def cancel_workspace_run(self) -> None:
        run = self.store.workspace_run(self._current_workspace_run_id) if self._current_workspace_run_id else None
        if run is None:
            selected = self.selected_workspace_id()
            latest = self.store.workspace_runs(selected, 1) if selected else []
            run = latest[0] if latest else None
        if run is None:
            return
        if not messagebox.askyesno(
            "取消工作空间", "停止后续尚未启动项目；当前已经进入系统启动调用的项目可能完成后再停止。继续？",
            parent=self.window,
        ):
            return
        try:
            self.workspaces.cancel(str(run["run_id"]))
            self.status_var.set("已提交取消；当前已进入执行区间的单项会返回结果后停止后续项目。")
        except Exception as exc:
            messagebox.showerror("无法取消", safe_error_message("当前操作", exc , uncertain=True), parent=self.window)

    def refresh_favorites(self) -> None:
        self._favorite_rows = self.workspaces.list_favorites(
            query=self.favorite_query.get(), enabled_only=self.favorite_enabled_only.get(),
        )
        for row_id in self.favorite_tree.get_children():
            self.favorite_tree.delete(row_id)
        for row in self._favorite_rows:
            kind = {
                "application": "应用", "directory": "目录", "workspace": "工作空间",
                "skill": "技能", "command": "功能入口",
            }.get(str(row["target_type"]), "未知入口")
            favorite_state = "启用" if row["enabled"] else "停用"
            permission = "有效" if row["currently_authorized"] else "需检查 / 无效"
            self.favorite_tree.insert("", "end", iid=str(row["favorite_id"]), values=(
                kind, row["display_name"], favorite_state, permission, row["target_path"],
            ))

    def selected_favorite(self) -> dict | None:
        selection = self.favorite_tree.selection()
        if not selection:
            return None
        favorite_id = int(selection[0])
        return next((row for row in self._favorite_rows if int(row["favorite_id"]) == favorite_id), None)

    def add_favorite_dialog(self) -> None:
        self.refresh_targets()
        options = [item for item in self._target_options]
        if not options:
            messagebox.showinfo("收藏入口", "尚无登记的应用或目录。", parent=self.window)
            return
        dialog = tk.Toplevel(self.window)
        dialog.title("添加常用入口")
        dialog.geometry("660x140")
        dialog.transient(self.window)
        selected = tk.StringVar()
        combo = ttk.Combobox(
            dialog, textvariable=selected, state="readonly",
            values=[f"{'应用' if kind == 'application' else '目录'}｜{name}｜#{target_id}"
                    for kind, target_id, name in options],
        )
        combo.pack(fill="x", padx=12, pady=12)
        combo.current(0)

        def add() -> None:
            kind, target_id, _ = options[combo.current()]
            try:
                self.workspaces.add_favorite(kind, target_id)
            except Exception as exc:
                messagebox.showerror("未收藏", safe_error_message("当前操作", exc), parent=dialog)
                return
            self.refresh_favorites()
            dialog.destroy()

        ttk.Button(dialog, text="添加", command=add).pack(anchor="e", padx=12)

    def toggle_favorite(self) -> None:
        row = self.selected_favorite()
        if row is None:
            return
        self.workspaces.set_favorite_enabled(int(row["favorite_id"]), not bool(row["enabled"]))
        self.refresh_favorites()

    def delete_favorite(self) -> None:
        row = self.selected_favorite()
        if row is None:
            return
        self.workspaces.delete_favorite(int(row["favorite_id"]))
        self.refresh_favorites()

    def move_favorite(self, delta: int) -> None:
        row = self.selected_favorite()
        if row is None or self.favorite_query.get().strip():
            messagebox.showinfo("收藏排序", "请清除筛选条件后再排序。", parent=self.window)
            return
        rows = self.store.favorites()
        ids = [int(item["favorite_id"]) for item in rows]
        index = ids.index(int(row["favorite_id"]))
        destination = index + delta
        if not 0 <= destination < len(ids):
            return
        ids[index], ids[destination] = ids[destination], ids[index]
        self.workspaces.reorder_favorites(ids)
        self.refresh_favorites()
        self.favorite_tree.selection_set(str(ids[destination]))

    def activate_favorite(self) -> None:
        row = self.selected_favorite()
        if row is None:
            return
        if not bool(row["enabled"]):
            messagebox.showinfo("常用入口", "此收藏入口已停用。", parent=self.window)
            return
        if not row["currently_authorized"]:
            messagebox.showwarning("需要重新授权", "收藏不包含执行权限；请检查技能和目标授权。", parent=self.window)
            return
        kind, target_id = str(row["target_type"]), str(row["target_id"])
        if kind == "workspace":
            self.preview_workspace_id(target_id)
        elif kind == "directory":
            self.open_directory_target_id(int(target_id))
        elif kind == "application":
            self._launch_application_favorite(int(target_id))
        elif kind in {"skill", "command"}:
            if self.on_quick_favorite is None:
                messagebox.showinfo("快速命令收藏", "请从主界面的快速命令中心打开此入口。", parent=self.window)
            else:
                self.on_quick_favorite(kind, target_id)

    def activate_favorite_id(self, favorite_id: int) -> None:
        """Refresh and activate an existing favorite without trusting a stale row."""
        self.refresh_favorites()
        row = next((item for item in self._favorite_rows
                    if int(item["favorite_id"]) == int(favorite_id)), None)
        if row is None:
            messagebox.showwarning("快捷入口已变化", "该收藏已被删除。", parent=self.window)
            return
        self.favorite_tree.selection_set(str(favorite_id))
        self.favorite_tree.focus(str(favorite_id))
        self.activate_favorite()

    def _launch_application_favorite(self, target_id: int) -> None:
        try:
            preview = self.tasks.prepare_launch("app.launch", target_id)
        except Exception as exc:
            messagebox.showerror("不能启动应用", safe_error_message("当前操作", exc), parent=self.window)
            return
        warning = preview.resource_decision.reason if preview.resource_decision.warn_user else ""
        prompt = f"确认通过掌灯启动以下已授权程序？\n\n{preview.application.executable_path}"
        if warning:
            prompt += f"\n\n设备状态提醒：{warning}"
        confirmed = messagebox.askyesno("确认应用启动", prompt, parent=self.window)
        approval = self.tasks.approve_launch(
            preview.task_id, user_confirmed=confirmed,
            acknowledged_device_state=preview.device_status.state if confirmed else "",
        )
        if approval.requires_warning_acknowledgement:
            status = approval.device_status.state if approval.device_status else "未知"
            messagebox.showwarning("设备状态变化", f"设备状态已变化（{status}），请重新预览后确认。", parent=self.window)
            return
        if approval.request is None:
            return
        self._start_future("application", execute_application_launch_and_audit,
                           self.store.database_path, self.tasks.sample_interval_seconds,
                           approval.request, self.launcher,
                           meta={"task_id": preview.task_id})

    def read_clipboard(self) -> None:
        if not self._ensure_idle():
            return
        try:
            self.tasks.router.resolve("clipboard.transform_text")
        except Exception as exc:
            messagebox.showwarning("剪贴板技能不可用", safe_error_message("当前操作", exc), parent=self.window)
            return
        try:
            operations = self._clipboard_operations()
        except ValueError as exc:
            messagebox.showwarning("转换规则不相容", safe_error_message("当前操作", exc), parent=self.window)
            return
        self.clear_clipboard_preview()
        generation = self._clipboard_generation
        self.clipboard_info.set("正在按用户请求读取文本……")
        self._start_future("clipboard_read", self.clipboard.read_snapshot,
                           meta={"operations": operations, "generation": generation})

    def _clipboard_operations(self) -> tuple[str, ...]:
        operations = []
        if self.newline_var.get():
            operations.append("normalize_newlines")
        if self.trim_var.get():
            operations.append("trim")
        if self.trailing_var.get():
            operations.append("trim_line_trailing")
        if self.tabs_var.get():
            width = self.tab_width_var.get()
            if width not in {"2", "4", "8"}:
                raise ValueError("制表符空格数量只能选择 2、4 或 8")
            operations.append(f"tabs_to_spaces_{width}")
        if self.collapse_blank_var.get():
            operations.append("collapse_blank_lines")
        if self.dedupe_var.get():
            operations.append("dedupe_lines")
        if self.case_var.get() != "none":
            operations.append(self.case_var.get())
        if self.format_json_var.get():
            operations.append("format_json")
        return validate_transform_operations(operations)

    def _update_clipboard_order_text(self) -> None:
        preview_pending = getattr(self, "_clipboard_preview", None) is not None
        work_pending = getattr(self, "_active_kind", None) in {
            "clipboard_read", "clipboard_transform",
        }
        if preview_pending or work_pending:
            # This method is the callback for every option control. A rule edit
            # invalidates the displayed approval and makes in-flight results stale.
            self.clear_clipboard_preview()
        if not hasattr(self, "clipboard_order_var"):
            return
        try:
            operations = self._clipboard_operations()
        except ValueError as exc:
            self.clipboard_order_var.set(
                "当前转换选择不相容；请调整选项后重新生成预览。"
            )
            return
        labels = [TRANSFORM_OPERATION_LABELS[item] for item in operations]
        sequence = " → ".join(labels) if labels else "无转换"
        self.clipboard_order_var.set(f"执行顺序（从左到右）：{sequence}")

    def _show_clipboard_preview(
        self, snapshot: ClipboardSnapshot, operations: tuple[str, ...], transform_result,
    ) -> None:
        try:
            preview = self.clipboard_tasks.prepare_preview(
                snapshot, operations, transform_result=transform_result,
            )
        except ClipboardOperationError as exc:
            self.clipboard_tasks.record_preview_failure(exc.category, operations)
            self.clipboard_info.set(
                safe_error_message("剪贴板预览", exc)
            )
            return
        except Exception as exc:
            self.clipboard_tasks.record_preview_failure("read_failed", operations)
            self.clipboard_info.set("没有创建预览：内部转换错误；没有写回剪贴板。")
            return
        self._clipboard_preview = preview
        self.clipboard_text.configure(state="normal")
        self.clipboard_text.delete("1.0", tk.END)
        self.write_clipboard_button.configure(state="disabled")
        self.clipboard_info.set(
            f"预览生成｜字符 {preview.input_chars} → {preview.output_chars}｜"
            f"UTF-8 字节 {preview.input_bytes} → {preview.output_bytes}｜"
            f"行数 {preview.input_lines} → {preview.output_lines}｜正文仅暂存于当前界面内存；正在显示预览"
        )
        self._render_clipboard_preview_chunk(preview, 0)

    def _render_clipboard_preview_chunk(self, preview, offset: int) -> None:
        self._clipboard_render_after = None
        if self._closed or self._clipboard_preview is not preview:
            return
        chunk_size = 16_384
        end = min(offset + chunk_size, len(preview.transformed_text))
        if end > offset:
            self.clipboard_text.insert(tk.END, preview.transformed_text[offset:end])
        if end < len(preview.transformed_text):
            self._clipboard_render_after = self.window.after(
                1, self._render_clipboard_preview_chunk, preview, end,
            )
            return
        self.clipboard_text.configure(state="disabled")
        self.write_clipboard_button.configure(state="normal")
        self.clipboard_info.set(
            f"预览生成｜字符 {preview.input_chars} → {preview.output_chars}｜"
            f"UTF-8 字节 {preview.input_bytes} → {preview.output_bytes}｜"
            f"行数 {preview.input_lines} → {preview.output_lines}｜正文仅暂存于当前界面内存"
        )

    def write_clipboard(self) -> None:
        preview = self._clipboard_preview
        if preview is None:
            return
        try:
            current_operations = self._clipboard_operations()
        except ValueError as exc:
            self.clear_clipboard_preview()
            messagebox.showwarning(
                "预览规则已失效",
                "当前转换选择无效，旧预览不能写回。请调整选项并重新生成预览。",
                parent=self.window,
            )
            return
        if current_operations != preview.operations:
            self.clear_clipboard_preview()
            messagebox.showwarning(
                "预览规则已变化", "转换选项与当前预览不一致；旧预览已清除，请重新读取并预览。",
                parent=self.window,
            )
            return
        if not self._ensure_idle():
            return
        if not messagebox.askyesno(
            "确认剪贴板写回",
            "已显示的预览文本将替换当前剪贴板文本。写回前会再次检查内容是否被其他程序更改。继续？",
            parent=self.window,
        ):
            self.clipboard_tasks.approve_preview(preview, user_confirmed=False)
            self.clear_clipboard_preview()
            return
        try:
            request = self.clipboard_tasks.approve_preview(preview, user_confirmed=True)
        except Exception as exc:
            self.clipboard_info.set("授权状态已变化；没有写回。")
            self.clear_clipboard_preview()
            messagebox.showerror("剪贴板任务已拒绝", safe_error_message("当前操作", exc), parent=self.window)
            return
        self._clipboard_preview = None
        if request is None:
            self.clear_clipboard_preview()
            return
        self.write_clipboard_button.configure(state="disabled")
        self._start_future("clipboard_write", execute_clipboard_request_and_audit,
                           self.store.database_path, self.tasks.sample_interval_seconds,
                           request, self.clipboard,
                           meta={"task_id": request.task_id})

    def clear_clipboard_preview(self) -> None:
        self._clipboard_generation = getattr(self, "_clipboard_generation", 0) + 1
        if getattr(self, "_active_kind", None) in {"clipboard_read", "clipboard_transform"}:
            active_future = getattr(self, "_active_future", None)
            if active_future is not None:
                active_future.cancel()
            self._active_future = None
            self._active_kind = None
            self._active_meta = {}
            if hasattr(self, "status_var"):
                self.status_var.set("剪贴板读取 / 预览已取消。")
        if getattr(self, "_clipboard_render_after", None) is not None:
            try:
                self.window.after_cancel(self._clipboard_render_after)
            except tk.TclError:
                pass
            self._clipboard_render_after = None
        if self._clipboard_preview is not None:
            try:
                self.clipboard_tasks.approve_preview(self._clipboard_preview, user_confirmed=False)
            except Exception:
                pass
        self._clipboard_preview = None
        if hasattr(self, "clipboard_text"):
            self.clipboard_text.configure(state="normal")
            self.clipboard_text.delete("1.0", tk.END)
            self.clipboard_text.configure(state="disabled")
        if hasattr(self, "write_clipboard_button"):
            self.write_clipboard_button.configure(state="disabled")
        if hasattr(self, "clipboard_info"):
            self.clipboard_info.set("预览已清除；没有创建剪贴板历史。")

    def _ensure_idle(self) -> bool:
        if self._active_future is None:
            return True
        messagebox.showinfo("任务进行中", "当前操作完成或取消后再开始下一项。", parent=self.window)
        return False

    def _start_future(self, kind: str, function, *args, meta: dict | None = None) -> None:
        if self._active_future is not None:
            raise RuntimeError("automation window already has an active task")
        self._active_kind = kind
        self._active_meta = meta or {}
        self._active_future = self.executor.submit(function, *args)
        self.status_var.set({
            "workspace": "工作空间逐项执行中……",
            "application": "正在执行已确认的应用启动请求……",
            "directory": "正在执行已确认的目录打开请求……",
            "clipboard_read": "正在按用户请求读取剪贴板文本……",
            "clipboard_write": "正在复核并写入剪贴板……",
        }.get(kind, "任务运行中……"))
        self._schedule_poll()

    def _schedule_poll(self) -> None:
        if self._closed or self._poll_id is not None:
            return
        self._poll_id = self.window.after(80, self._poll)

    def _poll(self) -> None:
        self._poll_id = None
        future = self._active_future
        if future is None or not future.done():
            if future is not None:
                self._schedule_poll()
            return
        kind, meta = self._active_kind, self._active_meta
        self._active_future = None
        self._active_kind = None
        self._active_meta = {}
        try:
            result = future.result()
        except Exception as exc:
            self._finish_failed_future(kind, meta, exc)
        else:
            self._finish_successful_future(kind, meta, result)
        if self._active_future is None and not self._closed:
            self.status_var.set("就绪。")

    def _finish_failed_future(self, kind: str | None, meta: dict, exc: Exception) -> None:
        if kind == "clipboard_read":
            category = exc.category if isinstance(exc, ClipboardOperationError) else "read_failed"
            self.clipboard_tasks.record_read_failure(category)
            self.clipboard_info.set("剪贴板读取未完成；没有保存正文。请检查当前内容后再试。")
        elif kind == "clipboard_transform":
            category = exc.category if isinstance(exc, ClipboardOperationError) else "read_failed"
            operations = tuple(meta.get("operations", ()))
            self.clipboard_tasks.record_preview_failure(category, operations)
            self.clipboard_info.set(
                "文本转换未完成；没有写回剪贴板。请检查所选规则与文本后再试。"
            )
        elif kind == "clipboard_write":
            task_id = str(meta.get("task_id", ""))
            task = self.store.get_task(task_id) if task_id else None
            result = {}
            if task is not None:
                try:
                    result = json.loads(str(task["result_json"] or "{}"))
                except (TypeError, ValueError, json.JSONDecodeError):
                    result = {}
            message = (
                "剪贴板最终状态未知，请人工检查；不会自动重试。"
                if result.get("category") == "write_state_uncertain"
                else "剪贴板写回未完成；仅记录状态类别，正文不会进入日志。"
            )
            self.clear_clipboard_preview()
            self.clipboard_info.set(message)
        elif kind == "application":
            task_id = str(meta.get("task_id", ""))
            task = self.store.get_task(task_id) if task_id else None
            if task is not None and task["status"] == "running":
                self.tasks.mark_launch_unknown(task_id)
            elif task is not None and task["status"] in {"pending", "awaiting_authorization"}:
                self.tasks.fail_launch(task_id, "启动未能开始；失败状态已记录，不会自动重试。")
            task = self.store.get_task(task_id) if task_id else None
            result = {}
            if task is not None:
                try:
                    result = json.loads(str(task["result_json"] or "{}"))
                except (TypeError, ValueError, json.JSONDecodeError):
                    result = {}
            if result.get("outcome") == "unknown_needs_review":
                messagebox.showwarning(
                    "应用启动结果待复核", "启动结果未知。请人工检查目标应用；程序不会自动重试。",
                    parent=self.window,
                )
            else:
                messagebox.showerror(
                    "应用启动失败", safe_error_message("应用启动", exc, uncertain=True), parent=self.window,
                )
        elif kind == "workspace":
            self.refresh_recent_run()
            messagebox.showerror(
                "工作空间执行异常", safe_error_message("工作空间任务", exc, uncertain=True), parent=self.window,
            )
        elif kind == "directory":
            messagebox.showerror("目录打开失败", safe_error_message("打开目录", exc), parent=self.window)
        self.write_clipboard_button.configure(state="disabled")

    def _finish_successful_future(self, kind: str | None, meta: dict, result) -> None:
        if kind == "clipboard_read":
            if meta.get("generation") != getattr(self, "_clipboard_generation", 0):
                return
            operations = tuple(meta.get("operations", ()))
            self._start_future(
                "clipboard_transform", transform_snapshot, result, operations,
                meta={"snapshot": result, "operations": operations,
                      "generation": meta.get("generation")},
            )
        elif kind == "clipboard_transform":
            if meta.get("generation") != getattr(self, "_clipboard_generation", 0):
                return
            self._show_clipboard_preview(
                meta["snapshot"], tuple(meta.get("operations", ())), result,
            )
        elif kind == "clipboard_write":
            if result.succeeded:
                message = "剪贴板已更新；预览正文已从当前界面清除。"
            elif result.category == "write_state_uncertain":
                message = "剪贴板最终状态未知，请人工检查；不会自动重试。"
            else:
                message = "剪贴板操作未完成。预览正文已清除；请检查当前内容后再试。"
            self.clear_clipboard_preview()
            self.clipboard_info.set(message)
        elif kind == "application":
            self.status_var.set(
                "应用启动请求已发起并确认进程运行。" if result.request_accepted and result.process_confirmed_running
                else "应用启动状态未能确认；请查看任务记录。"
            )
        elif kind == "workspace":
            self.refresh_recent_run()
            state = result.get("state", "未知")
            self.status_var.set(f"工作空间执行结束：{_workspace_state(state)}。逐项结果已记录。")
            self.cancel_workspace_button.configure(state="disabled")
        elif kind == "directory":
            if result.get("succeeded"):
                self.status_var.set("目录打开请求已提交；是否显示资源管理器由 Windows 决定。")
            else:
                self.status_var.set("目录打开未完成；请检查任务记录后再决定下一步。")

    def close_from_app(self) -> bool:
        self.close(from_app=True)
        return self._closed

    def confirm_close_for_app(self) -> bool:
        """Ask before the application begins shutdown when this editor is dirty."""
        if not self._confirm_discard_workspace_draft("退出掌灯"):
            return False
        self._app_close_approved = True
        return True

    def _restore_parent_focus(self) -> None:
        parent = getattr(self, "parent", None)
        if parent is None:
            return
        original = getattr(self, "_return_focus_widget", None)

        def restore() -> None:
            for candidate in (original, parent):
                if candidate is None:
                    continue
                try:
                    if candidate.winfo_exists():
                        candidate.focus_set()
                        return
                except (AttributeError, tk.TclError):
                    continue

        try:
            parent.after_idle(restore)
        except (AttributeError, tk.TclError):
            restore()

    def _prepare_preview_for_parent_close(self, *, force: bool) -> bool:
        dialog = getattr(self, "_workspace_preview_dialog", None)
        preview = getattr(self, "_workspace_preview", None)
        if dialog is None:
            return True
        if preview is None:
            self.status_var.set(
                "工作空间预览任务状态未知；正常关闭已暂缓，"
                "应用退出时依赖持久运行记录供下次检查。"
            )
            return force

        self._decline_workspace(preview, dialog, notify=not force)
        if getattr(self, "_workspace_preview_dialog", None) is None:
            return True
        if force:
            preview = getattr(self, "_workspace_preview", None)
            if preview is None:
                references = "任务编号及运行编号暂不可读取。"
            else:
                references = f"任务编号：{preview.task_id}；运行编号：{preview.run_id}。"
            self.status_var.set(
                "应用正在退出；工作空间取消状态未知。"
                "未宣称已取消；记录已保留供再次检查。"
                + references
            )
            return True
        return False

    def close(self, from_app: bool = False) -> None:
        if self._closed:
            return
        if from_app:
            if not getattr(self, "_app_close_approved", False):
                if not self._confirm_discard_workspace_draft("退出掌灯"):
                    return
        elif not self._confirm_discard_workspace_draft("关闭工作空间窗口"):
            return
        if not self._prepare_preview_for_parent_close(force=from_app):
            return
        if self._active_kind == "workspace":
            request = self._active_meta.get("request")
            if request is not None:
                try:
                    self.workspaces.cancel(request.run_id)
                except Exception:
                    pass
        if self._clipboard_preview is not None:
            try:
                self.clipboard_tasks.approve_preview(self._clipboard_preview, user_confirmed=False)
            except Exception:
                pass
            self._clipboard_preview = None
        if getattr(self, "_clipboard_render_after", None) is not None:
            try:
                self.window.after_cancel(self._clipboard_render_after)
            except tk.TclError:
                pass
            self._clipboard_render_after = None
        if self._active_kind in {"clipboard_read", "clipboard_transform"} and self._active_future is not None:
            # Read and transform work are bounded. If not started, cancel them; if already
            # running, dropping the Future reference lets its result be freed
            # when the executor releases the completed work item.
            self._active_future.cancel()
            self._active_future = None
        if hasattr(self, "clipboard_text"):
            self.clipboard_text.configure(state="normal")
            self.clipboard_text.delete("1.0", tk.END)
            self.clipboard_text.configure(state="disabled")
        # Execution and audit are owned by the worker. Dropping this window's
        # reference never cancels an already authorized write or launch.
        self._active_future = None
        self._active_kind = None
        self._active_meta = {}
        self._closed = True
        if self._poll_id is not None:
            try:
                self.window.after_cancel(self._poll_id)
            except tk.TclError:
                pass
            self._poll_id = None
        try:
            self.window.destroy()
        except tk.TclError:
            pass
        if not from_app:
            self._restore_parent_focus()


def _workspace_result_summary(state: object, category: object = None) -> str:
    if state == "completed":
        return "已完成"
    if state == "ready":
        return "等待执行"
    if state in {"cancelled", "not_attempted", "skipped"}:
        return "未执行或已取消"
    if state in {"failed", "partial_failure"}:
        return "未能完成；请查看本地任务记录"
    if state in {"unknown", "needs_review"}:
        return "结果未知；请核对本地任务记录"
    if category:
        return reason_label(category)
    return "需要核对"


def _workspace_state(value: str) -> str:
    return {
        "awaiting_authorization": "待确认", "pending": "待执行", "running": "运行中",
        "completed": "已完成", "partial_failure": "部分项目未完成，请检查记录",
        "failed": "未完成", "cancelled": "已取消", "ready": "等待执行",
        "blocked": "被权限阻止", "not_attempted": "未执行", "unknown": "结果未知",
    }.get(value, "需要核对")


def _device_state_label(value: object) -> str:
    return {
        "normal": "正常", "healthy": "正常", "severe": "检测到严重异常",
        "unknown": "未知，无法判定",
    }.get(str(value), "未知，无法判定")


def _truth_label(value) -> str:
    if value is None:
        return "未适用 / 未知"
    return "是" if value else "否"


