"""Explicit, non-blocking UI for private flash notes and local text indexing."""

from __future__ import annotations

import threading
import tkinter as tk
from concurrent.futures import Future
from pathlib import Path
from tkinter import messagebox, ttk
from .ui_copy import reason_label, safe_error_message

from .clipboard import WindowsClipboard
from .file_operations import FileSafetyError
from .personal_knowledge import (
    MAX_INDEXED_FILES,
    MAX_INDEX_DEPTH,
    MAX_INDEXED_TEXT_BYTES,
    MAX_NOTE_BODY_BYTES,
    MAX_TEXT_FILE_BYTES,
    MAX_SNIPPET_CHARS,
    FlashNote,
    FlashNoteSummary,
    IndexedSearchHit,
    PersonalKnowledgeError,
    PersonalKnowledgeService,
)
from .permissions import PermissionDenied
from .storage import LocalStore
from .tasking import TaskService
from .ui_preferences import create_scrolled_treeview


def _index_state_label(value: object) -> str:
    return {
        "complete": "完整",
        "incomplete": "不完整，需更新",
        "cancelled": "已取消，索引不完整",
        "unknown": "结果未知",
    }.get(str(value), "需要核实")


def _text_metrics(value: str) -> tuple[int, int, int]:
    line_count = value.count("\n") + value.count("\r") - value.count("\r\n")
    return len(value), len(value.encode("utf-8", errors="strict")), (line_count + 1 if value else 0)


def _format_time(value: str) -> str:
    return value.replace("T", " ").replace("+00:00", " UTC")


class PersonalKnowledgeWindow:
    """One reusable window; worker tasks are cancelled cooperatively on close."""

    def __init__(
        self,
        parent: tk.Misc,
        service: PersonalKnowledgeService,
        task_service: TaskService,
        store: LocalStore,
        executor,
        *,
        on_close=None,
    ) -> None:
        self.service = service
        self.task_service = task_service
        self.store = store
        self.executor = executor
        self.on_close = on_close
        self.closed = False
        self._future: Future | None = None
        self._future_kind: str | None = None
        self._cancel_event: threading.Event | None = None
        self._poll_id: str | None = None
        self._note_rows: tuple[FlashNoteSummary, ...] = ()
        self._directories: list[dict] = []
        self._hits: tuple[IndexedSearchHit, ...] = ()
        self._hit_by_id: dict[str, IndexedSearchHit] = {}
        self._pending_note: tuple[str, tuple[str, ...], str, str, str | None] | None = None
        self._selected_note_id: str | None = None
        self._index_status_pending_id: int | None = None
        self._index_status_loading_id: int | None = None

        self.window = tk.Toplevel(parent)
        self.window.title("掌灯 · 闪记与私人资料箱")
        self.window.geometry("1080x760")
        self.window.minsize(860, 600)
        self.window.transient(parent)
        self.window.protocol("WM_DELETE_WINDOW", self.close)

        outer = ttk.Frame(self.window, padding=12, style="SB.TFrame")
        outer.pack(fill="both", expand=True)
        ttk.Label(outer, text="闪记与私人资料箱", style="SB.PageTitle.TLabel").pack(anchor="w")
        ttk.Label(
            outer,
            text="内容只保存在独立本地资料库。不会进入任务日志、诊断包、云端或剪贴板历史；不会自动扫描目录。",
            wraplength=1020, style="SB.Subtitle.TLabel",
        ).pack(anchor="w", pady=(4, 9))
        self.status_var = tk.StringVar(value="资料箱尚未创建；打开此页面不会自动建立资料库。")
        ttk.Label(
            outer, textvariable=self.status_var, wraplength=1020, style="SB.Subtitle.TLabel",
        ).pack(anchor="w", pady=(0, 8))
        self.tabs = ttk.Notebook(outer)
        self.tabs.pack(fill="both", expand=True)
        self._build_notes_tab()
        self._build_index_tab()
        ttk.Label(
            outer,
            text="删除会从应用资料库和搜索结果中清除内容；SSD 闪存磨损均衡、文件系统快照或备份中的物理副本不作安全擦除保证。",
            wraplength=1020, style="SB.Subtitle.TLabel",
        ).pack(anchor="w", pady=(8, 0))
        self._submit("加载闪记列表", self.service.list_notes, self._render_notes)
        self.refresh_directories()

    def _build_notes_tab(self) -> None:
        tab = ttk.Frame(self.tabs, padding=8, style="SB.TFrame")
        self.tabs.add(tab, text="闪记")
        search = ttk.LabelFrame(
            tab, text="查找闪记（标题、标签、正文）", padding=6, style="SB.Card.TLabelframe",
        )
        search.pack(fill="x")
        self.note_search_var = tk.StringVar()
        ttk.Entry(search, textvariable=self.note_search_var).pack(side="left", fill="x", expand=True)
        ttk.Button(search, text="搜索", command=self.search_notes).pack(side="left", padx=(5, 0))
        ttk.Button(search, text="全部闪记", command=self.refresh_notes).pack(side="left", padx=(5, 0))

        body = ttk.Panedwindow(tab, orient="horizontal", style="SB.Paned.TPanedwindow")
        body.pack(fill="both", expand=True, pady=(8, 0))
        left = ttk.Frame(body, padding=(0, 0, 7, 0), style="SB.TFrame")
        right = ttk.Frame(body, padding=(7, 0, 0, 0), style="SB.TFrame")
        body.add(left, weight=1)
        body.add(right, weight=3)
        self.note_list, self.note_list_vscroll, self.note_list_hscroll = create_scrolled_treeview(
            left, columns=("tags", "updated"), show="tree headings", selectmode="browse",
            horizontal=True,
        )
        self.note_list.heading("#0", text="标题")
        self.note_list.heading("tags", text="标签")
        self.note_list.heading("updated", text="修改时间")
        self.note_list.column("#0", width=190, anchor="w")
        self.note_list.column("tags", width=110, anchor="w")
        self.note_list.column("updated", width=150, anchor="w")
        self.note_list.bind("<<TreeviewSelect>>", self._select_note)
        ttk.Label(right, text="标题").grid(row=0, column=0, sticky="w", padx=3, pady=3)
        self.note_title_var = tk.StringVar()
        ttk.Entry(right, textvariable=self.note_title_var).grid(row=0, column=1, sticky="ew", padx=3, pady=3)
        ttk.Label(right, text="标签（用逗号分隔）").grid(row=1, column=0, sticky="w", padx=3, pady=3)
        self.note_tags_var = tk.StringVar()
        ttk.Entry(right, textvariable=self.note_tags_var).grid(row=1, column=1, sticky="ew", padx=3, pady=3)
        ttk.Label(right, text="来源说明（选填）").grid(row=2, column=0, sticky="w", padx=3, pady=3)
        self.note_source_var = tk.StringVar()
        ttk.Entry(right, textvariable=self.note_source_var).grid(row=2, column=1, sticky="ew", padx=3, pady=3)
        ttk.Label(right, text="正文（上限 64 KiB）").grid(row=3, column=0, sticky="nw", padx=3, pady=3)
        editor_frame = ttk.Frame(right, style="SB.CardInner.TFrame")
        editor_frame.grid(row=3, column=1, sticky="nsew", padx=3, pady=3)
        self.note_body = tk.Text(editor_frame, wrap="word", height=10, undo=True)
        self.note_body_vscroll = ttk.Scrollbar(editor_frame, orient="vertical", command=self.note_body.yview)
        self.note_body.configure(yscrollcommand=self.note_body_vscroll.set)
        self.note_body_vscroll.pack(side="right", fill="y")
        self.note_body.pack(side="left", fill="both", expand=True)
        ttk.Button(right, text="主动读取当前纯文本剪贴板", command=self.read_clipboard_once).grid(
            row=4, column=1, sticky="w", padx=3, pady=4,
        )
        ttk.Label(right, text="预览（只有确认保存才会写入）").grid(row=5, column=0, sticky="nw", padx=3, pady=3)
        self.preview = tk.Text(right, wrap="word", height=6, state="disabled")
        self.preview.grid(row=5, column=1, sticky="nsew", padx=3, pady=3)
        self.preview_metrics_var = tk.StringVar(value="尚未预览")
        ttk.Label(right, textvariable=self.preview_metrics_var).grid(row=6, column=1, sticky="w", padx=3, pady=3)
        controls = ttk.Frame(right, style="SB.TFrame")
        controls.grid(row=7, column=1, sticky="ew", padx=3, pady=4)
        for column in range(3):
            controls.columnconfigure(column, weight=1)
        for column, (label, command) in enumerate((
            ("新建", self.new_note), ("预览", self.preview_note), ("清除预览", self.clear_preview),
        )):
            ttk.Button(controls, text=label, command=command).grid(
                row=0, column=column, sticky="ew", padx=2, pady=2,
            )
        self.save_button = ttk.Button(controls, text="确认保存到本地", command=self.confirm_save, state="disabled")
        self.save_button.grid(row=1, column=0, sticky="ew", padx=2, pady=2)
        ttk.Button(controls, text="删除所选", command=self.delete_selected_note).grid(
            row=1, column=1, sticky="ew", padx=2, pady=2,
        )
        ttk.Button(controls, text="清空全部闪记", command=self.clear_all_notes).grid(
            row=1, column=2, sticky="ew", padx=2, pady=2,
        )
        right.columnconfigure(1, weight=1)
        right.rowconfigure(3, weight=3)
        right.rowconfigure(5, weight=2)

    def _build_index_tab(self) -> None:
        tab = ttk.Frame(self.tabs, padding=8, style="SB.TFrame")
        self.tabs.add(tab, text="已授权目录的正文索引")
        ttk.Label(
            tab,
            text=("须先启用文件搜索并授权目录，再单独同意读取此目录正文。仅在你点击建立或更新时扫描；"
                  "只读 UTF-8 TXT、MD、CSV。单文件 ≤1 MiB，目录最多 1000 个普通文件、深度 4、正文总量 20 MiB。"),
            wraplength=980, style="SB.Subtitle.TLabel",
        ).pack(anchor="w", pady=(0, 8))
        line = ttk.Frame(tab, style="SB.TFrame")
        line.pack(fill="x")
        ttk.Label(line, text="当前授权目录").pack(side="left")
        self.directory_var = tk.StringVar()
        self.directory_combo = ttk.Combobox(line, textvariable=self.directory_var, state="readonly", width=90)
        self.directory_combo.pack(side="left", fill="x", expand=True, padx=5)
        self.directory_combo.bind("<<ComboboxSelected>>", lambda _event: self._render_index_status())
        ttk.Button(line, text="刷新授权目录", command=self.refresh_directories).pack(side="left")
        actions = ttk.Frame(tab, style="SB.TFrame")
        actions.pack(fill="x", pady=6)
        ttk.Button(actions, text="单独允许 / 重置正文索引授权", command=self.enable_indexing).pack(side="left")
        self.build_button = ttk.Button(actions, text="用户主动建立 / 更新索引", command=self.start_build)
        self.build_button.pack(side="left", padx=5)
        self.cancel_index_button = ttk.Button(actions, text="取消索引", command=self.cancel_active, state="disabled")
        self.cancel_index_button.pack(side="left")
        ttk.Button(actions, text="撤销正文权限并清除索引", command=self.disable_indexing).pack(side="left", padx=5)
        self.index_status_var = tk.StringVar(value="尚未选择目录")
        ttk.Label(
            tab, textvariable=self.index_status_var, wraplength=980, style="SB.Subtitle.TLabel",
        ).pack(anchor="w", pady=(0, 7))
        query = ttk.Frame(tab, style="SB.TFrame")
        query.pack(fill="x", pady=(0, 6))
        self.index_query_var = tk.StringVar()
        ttk.Entry(query, textvariable=self.index_query_var).pack(side="left", fill="x", expand=True)
        ttk.Button(query, text="搜索已索引正文", command=self.search_index).pack(side="left", padx=5)
        self.index_results, self.index_results_vscroll, self.index_results_hscroll = create_scrolled_treeview(
            tab, columns=("path", "indexed"), show="tree headings", selectmode="browse",
            horizontal=True,
        )
        self.index_results.heading("#0", text="文件名")
        self.index_results.heading("path", text="当前授权目录内的源路径")
        self.index_results.heading("indexed", text="索引时间")
        self.index_results.column("#0", width=230, anchor="w")
        self.index_results.column("path", width=580, anchor="w")
        self.index_results.column("indexed", width=180, anchor="w")
        self.index_results.bind("<<TreeviewSelect>>", self._select_index_hit)
        self.snippet = tk.Text(tab, wrap="word", height=6, state="disabled")
        self.snippet.pack(fill="x", pady=(6, 3))
        ttk.Label(tab, text=f"搜索摘要最多显示 {MAX_SNIPPET_CHARS} 个字符；源文件内容改变后旧索引结果会被跳过。").pack(anchor="w")
        footer = ttk.Frame(tab, style="SB.TFrame")
        footer.pack(fill="x", pady=(6, 0))
        ttk.Button(footer, text="打开所选原件（重新校验两层授权与身份）",
                   command=self.open_selected_source).pack(side="left")

    def _submit(self, label: str, function, on_success=None, *, kind: str = "read", cancel_event=None) -> bool:
        if self.closed or (self._future is not None and not self._future.done()):
            self.status_var.set("上一项资料操作仍在运行，请稍候。")
            return False
        self.status_var.set(label + "…")
        self._future_kind = kind
        self._cancel_event = cancel_event
        try:
            self._future = self.executor.submit(function)
        except RuntimeError:
            self._future = None
            self._future_kind = None
            self._cancel_event = None
            self.status_var.set("操作未能开始；请重新打开此窗口后再试。")
            return False
        self._on_success = on_success
        self._schedule_poll()
        return True

    def _schedule_poll(self) -> None:
        if not self.closed and self._poll_id is None:
            self._poll_id = self.window.after(100, self._poll)

    def _poll(self) -> None:
        self._poll_id = None
        if self.closed or self._future is None:
            return
        if not self._future.done():
            self._schedule_poll()
            return
        future, self._future = self._future, None
        kind, self._future_kind = self._future_kind, None
        self._cancel_event = None
        try:
            result = future.result()
        except PersonalKnowledgeError as exc:
            self.status_var.set(safe_error_message("私人资料操作", exc))
        except PermissionDenied:
            self.status_var.set("文件授权、技能状态或目标身份已变化；本次结果未打开，请刷新并重新核对。")
        except FileSafetyError:
            self.status_var.set("源路径无法通过安全检查；没有打开原件，请重新搜索。")
        except OSError:
            self.status_var.set("Windows 未确认文件关联打开请求；没有报告原件已成功打开。")
        except Exception:
            self.status_var.set("操作未完成或结果无法确认；没有把私人正文写入任务日志。")
        else:
            self.status_var.set("操作完成；私人正文只保存在本地资料库或当前界面内存。")
            callback = getattr(self, "_on_success", None)
            self._on_success = None
            if callback is not None:
                try:
                    callback(result)
                except tk.TclError:
                    pass
        finally:
            if kind == "index_build":
                self.build_button.configure(state="normal")
                self.cancel_index_button.configure(state="disabled")
            pending_id = self._index_status_pending_id
            if pending_id is not None and pending_id != self._index_status_loading_id:
                self._index_status_pending_id = None
                self._render_index_status()

    def _selected_directory(self) -> dict | None:
        index = self.directory_combo.current()
        if index < 0 or index >= len(self._directories):
            messagebox.showinfo("正文索引", "请先选择一个已获文件搜索授权的本地目录。", parent=self.window)
            return None
        return self._directories[index]

    def refresh_directories(self) -> None:
        old_id = self._selected_directory_id()
        self._directories = []
        try:
            skill_enabled = self.task_service.skills.get("file.search").enabled
            rows = self.store.list_file_directories(limit=512)
        except Exception:
            rows = []
            skill_enabled = False
        values: list[str] = []
        for row in rows:
            grant = next((item for item in row.get("grants", ())
                          if item.get("skill_id") == "file.search"
                          and item.get("permission") == "filesystem.search"), None)
            if not row.get("enabled") or not skill_enabled or not grant or not grant.get("enabled"):
                continue
            self._directories.append(row)
            state = "当前目录及子目录" if grant.get("recursive") else "仅当前目录"
            values.append(f"{state}｜{row['canonical_path']}")
        self.directory_combo.configure(values=values)
        if not values:
            self.directory_var.set("")
            self.index_status_var.set("没有发现可用的文件搜索目录授权；此页面不会自动登记目录。")
            self._render_index_results(())
            return
        selected = next((i for i, row in enumerate(self._directories) if int(row["id"]) == old_id), 0)
        self.directory_combo.current(selected)
        self._render_index_status()

    def _selected_directory_id(self) -> int | None:
        if not hasattr(self, "directory_combo"):
            return None
        index = self.directory_combo.current()
        if 0 <= index < len(self._directories):
            return int(self._directories[index]["id"])
        return None

    def _render_index_status(self) -> None:
        index = self.directory_combo.current()
        if index < 0 or index >= len(self._directories):
            self.index_status_var.set("尚未选择目录")
            return
        directory_id = int(self._directories[index]["id"])
        self._index_status_pending_id = directory_id
        if self._future is not None and not self._future.done():
            self.index_status_var.set("等待前一项资料操作完成后刷新索引状态。")
            return
        self._index_status_loading_id = directory_id
        self.index_status_var.set("正在读取本地索引状态…")
        if not self._submit(
            "正在读取本地索引状态",
            lambda: self.service.index_status(directory_id),
            lambda status: self._display_index_status(directory_id, status),
            kind="index_status",
        ):
            self._index_status_loading_id = None

    def _display_index_status(self, directory_id: int, status) -> None:
        if self._selected_directory_id() != directory_id:
            return
        self._index_status_loading_id = None
        self._index_status_pending_id = None
        if status is None:
            self.index_status_var.set("此目录尚未单独授权读取正文；正文索引默认关闭。")
            return
        if status.indexed_at_utc:
            self.index_status_var.set(
                f"索引状态：{_index_state_label(status.state)}｜"
                f"最后索引：{_format_time(status.indexed_at_utc)}｜文件 {status.file_count}｜正文 {status.text_bytes} 字节｜"
                f"{reason_label(status.reason)}（不是实时文件监控）"
            )
        else:
            self.index_status_var.set("已单独授权，但尚未建立索引；必须由用户主动启动。")

    def enable_indexing(self) -> None:
        directory = self._selected_directory()
        if directory is None:
            return
        path = str(directory["canonical_path"])
        search_grant = next((item for item in directory.get("grants", ())
                             if item.get("skill_id") == "file.search"
                             and item.get("permission") == "filesystem.search"), None)
        recursive_scope = bool(search_grant and search_grant.get("recursive"))
        scope_label = "当前已授权目录及其子目录" if recursive_scope else "当前已授权目录本层"
        approved = messagebox.askyesno(
            "单独授权读取文件正文",
            f"将为此目录新增独立于常规文件搜索授权的正文读取同意：\n\n{path}\n\n"
            f"本次同意范围：{scope_label}。只有你点击建立/更新索引时，掌灯才会读取并把此范围内支持的文本复制到本机独立搜索索引库。"
            "仅包含 UTF-8 TXT、MD、CSV；不会索引其他格式，不会自动更新。是否单独同意？",
            parent=self.window,
        )
        if not approved:
            return
        directory_id = int(directory["id"])
        self._submit(
            "保存单独正文索引授权",
            lambda: self.service.enable_indexing(directory_id, user_confirmed=True),
            lambda _result: self._render_index_status(), kind="consent",
        )

    def disable_indexing(self) -> None:
        directory = self._selected_directory()
        if directory is None:
            return
        if not messagebox.askyesno(
            "撤销正文授权", "撤销这份额外正文同意，并从应用资料库删除此目录的索引缓存？\n"
            "原始文件不会被修改；物理 SSD 擦除不作保证。", parent=self.window,
        ):
            return
        directory_id = int(directory["id"])
        self._clear_index_results()
        self._submit(
            "撤销正文授权并清除索引",
            lambda: self.service.disable_indexing(directory_id),
            lambda _result: self._render_index_status(), kind="revoke",
        )

    def start_build(self) -> None:
        directory = self._selected_directory()
        if directory is None:
            return
        directory_id = int(directory["id"])
        event = threading.Event()
        self.build_button.configure(state="disabled")
        self.cancel_index_button.configure(state="normal")
        if not self._submit(
            "正在按需扫描授权目录；关闭或取消会标记为不完整",
            lambda: self.service.build_index(directory_id, user_requested=True, cancel_event=event),
            self._after_index_build, kind="index_build", cancel_event=event,
        ):
            self.build_button.configure(state="normal")
            self.cancel_index_button.configure(state="disabled")

    def _after_index_build(self, result) -> None:
        label = _index_state_label(result.state)
        self.status_var.set(
            f"索引{label}｜已纳入 {result.file_count} 个文件｜跳过 {result.skipped_files} 项。{reason_label(result.reason)}"
        )
        self._render_index_status()
        self._clear_index_results()

    def cancel_active(self) -> None:
        if self._cancel_event is not None:
            self._cancel_event.set()
            self.status_var.set("已请求取消；当前单个文件读取安全收尾后会停止。")

    def search_index(self) -> None:
        directory = self._selected_directory()
        if directory is None:
            return
        query = self.index_query_var.get()
        directory_id = int(directory["id"])
        self._submit(
            "正在查询本地索引；未扫描磁盘",
            lambda: self.service.search_index(directory_id, query),
            self._render_index_result, kind="index_search",
        )

    def _render_index_result(self, result) -> None:
        self._render_index_results(result.hits)
        label = f"{_index_state_label(result.state)}索引"
        self.status_var.set(f"{label}｜命中 {len(result.hits)} 项。{reason_label(result.reason)}")

    def _render_index_results(self, hits) -> None:
        self.index_results.delete(*self.index_results.get_children())
        self._hits = tuple(hits)
        self._hit_by_id = {}
        for index, hit in enumerate(self._hits):
            iid = f"hit:{index}"
            self._hit_by_id[iid] = hit
            self.index_results.insert(
                "", "end", iid=iid, text=hit.file_name,
                values=(hit.source_path, _format_time(hit.indexed_at_utc)),
            )
        self._set_text(self.snippet, "")

    def _clear_index_results(self) -> None:
        self._render_index_results(())

    def _select_index_hit(self, _event=None) -> None:
        selection = self.index_results.selection()
        hit = self._hit_by_id.get(selection[0]) if selection else None
        self._set_text(self.snippet, hit.snippet if hit else "")

    def open_selected_source(self) -> None:
        selection = self.index_results.selection()
        hit = self._hit_by_id.get(selection[0]) if selection else None
        if hit is None:
            messagebox.showinfo("打开文件位置", "请先选择一条搜索结果。", parent=self.window)
            return
        if not messagebox.askyesno(
            "打开索引原件",
            f"将重新核对文件搜索授权、单独的正文读取同意和文件身份，然后请求 Windows 使用此文件类型的关联程序打开：\n\n"
            f"{hit.source_path}\n\n这可能会启动关联应用。继续？",
            parent=self.window,
        ):
            return

        def open_with_existing_service():
            store = LocalStore(self.service.main_database_path)
            try:
                tasks = TaskService(store, 10)
                tasks.open_authorized_indexed_text_file(
                    hit.directory_id, hit.source_path,
                    expected_identity=hit.identity,
                    second_layer_guard=lambda root, candidate, recursive, authorization_connection: self.service.source_open_guard(
                        hit.directory_id, root, candidate, hit.identity, recursive,
                        authorization_connection,
                    ),
                )
                return True
            finally:
                store.close()

        self._submit(
            "正在复核授权与文件身份",
            open_with_existing_service,
            lambda _result: self.status_var.set(
                "已向 Windows 请求使用关联程序打开原件；没有验证应用已完成加载。"
            ), kind="open_source",
        )

    def refresh_notes(self) -> None:
        self.note_search_var.set("")
        self._submit("正在读取闪记目录", self.service.list_notes, self._render_notes, kind="notes_list")

    def search_notes(self) -> None:
        query = self.note_search_var.get()
        self._submit(
            "正在搜索本地闪记",
            lambda: self.service.search_notes(query),
            self._render_notes,
            kind="notes_search",
        )

    def _render_notes(self, rows) -> None:
        self._note_rows = tuple(rows)
        self.note_list.delete(*self.note_list.get_children())
        for row in self._note_rows:
            self.note_list.insert(
                "", "end", iid=row.note_id, text=row.title,
                values=("、".join(row.tags), _format_time(row.updated_at_utc)),
            )
        self.status_var.set(f"闪记 {len(rows)} 条；正文只在本地资料箱读取。")

    def _select_note(self, _event=None) -> None:
        selection = self.note_list.selection()
        if not selection:
            return
        note_id = selection[0]
        self._submit(
            "正在打开本地闪记",
            lambda: self.service.get_note(note_id),
            self._load_note,
            kind="note_detail",
        )

    def _load_note(self, note: FlashNote | None) -> None:
        if note is None:
            self.status_var.set("该闪记已删除或不存在。")
            return
        self._selected_note_id = note.note_id
        self.note_title_var.set(note.title)
        self.note_tags_var.set(", ".join(note.tags))
        self.note_source_var.set(note.source_note)
        self.note_body.delete("1.0", "end")
        self.note_body.insert("1.0", note.body)
        self.clear_preview()
        self.status_var.set("已从私人资料库打开闪记；编辑需要重新预览并确认保存。")

    def new_note(self) -> None:
        self._selected_note_id = None
        self.note_title_var.set("")
        self.note_tags_var.set("")
        self.note_source_var.set("")
        self.note_body.delete("1.0", "end")
        self.note_list.selection_remove(self.note_list.selection())
        self.clear_preview()

    def read_clipboard_once(self) -> None:
        try:
            owner = int(self.window.winfo_id())
            snapshot = WindowsClipboard(owner_handle=owner).read_snapshot()
        except Exception as exc:
            if isinstance(exc, PersonalKnowledgeError):
                message = safe_error_message("剪贴板读取", exc)
            else:
                # Clipboard adapter exceptions may include backend details; do
                # not echo them into ordinary logs or UI state.
                message = "本次纯文本剪贴板读取失败；剪贴板没有被修改。"
            self.status_var.set(message)
            return
        self.note_body.delete("1.0", "end")
        self.note_body.insert("1.0", snapshot.text)
        # Do not retain the snapshot/digest beyond this explicit read action.
        del snapshot
        self.clear_preview()
        self.status_var.set("已主动读取一次当前纯文本剪贴板；没有修改剪贴板，也没有保存正文。")

    def preview_note(self) -> None:
        title = self.note_title_var.get().strip()
        tags = tuple(item.strip() for item in self.note_tags_var.get().split(",") if item.strip())
        source = self.note_source_var.get()
        body = self.note_body.get("1.0", "end-1c")
        try:
            character_count, byte_count, line_count = _text_metrics(body)
            if byte_count > MAX_NOTE_BODY_BYTES:
                raise PersonalKnowledgeError("note_too_large", "闪记正文最多 64 KiB；没有生成预览。")
        except (UnicodeError, PersonalKnowledgeError) as exc:
            self.status_var.set(safe_error_message("私人资料操作", exc))
            self.clear_preview()
            return
        self._pending_note = (title, tags, source, body, self._selected_note_id)
        self.preview.configure(state="normal")
        self.preview.delete("1.0", "end")
        self.preview.insert("1.0", body)
        self.preview.configure(state="disabled")
        self.preview_metrics_var.set(
            f"字符 {character_count}｜UTF-8 {byte_count} 字节｜行 {line_count}｜标题、标签和来源说明也会保存到独立资料库。"
        )
        self.save_button.configure(state="normal")
        self.status_var.set("预览已生成；关闭窗口或清除预览不会保存。")

    def clear_preview(self) -> None:
        self._pending_note = None
        if hasattr(self, "preview"):
            self.preview.configure(state="normal")
            self.preview.delete("1.0", "end")
            self.preview.configure(state="disabled")
            self.preview_metrics_var.set("尚未预览")
            self.save_button.configure(state="disabled")

    def confirm_save(self) -> None:
        pending = self._pending_note
        if pending is None:
            messagebox.showinfo("闪记", "请先生成保存预览。", parent=self.window)
            return
        title, tags, source, body, note_id = pending
        character_count, byte_count, _line_count = _text_metrics(body)
        if not messagebox.askyesno(
            "确认保存到本地", f"将保存闪记“{title}”，正文 {character_count} 字符 / {byte_count} 字节，"
            f"标签 {len(tags)} 个。\n\n只写入独立私人资料库；不写入主任务日志。确认保存？",
            parent=self.window,
        ):
            return
        self._pending_note = None
        self.save_button.configure(state="disabled")

        def save():
            saved_id = self.service.save_note(title, body, tags, source, note_id=note_id)
            return saved_id

        self._submit("正在保存闪记", save, self._after_save_note, kind="note_save")

    def _after_save_note(self, note_id: str) -> None:
        self._selected_note_id = note_id
        self.clear_preview()
        self.refresh_notes()

    def delete_selected_note(self) -> None:
        selection = self.note_list.selection()
        if not selection:
            messagebox.showinfo("删除闪记", "请先选择一条闪记。", parent=self.window)
            return
        note_id = selection[0]
        title = str(self.note_list.item(note_id, "text"))
        if not messagebox.askyesno(
            "删除闪记", f"从应用私人资料库删除“{title}”？\n不影响原始来源文件。",
            parent=self.window,
        ):
            return
        self.new_note()
        self._submit(
            "正在删除闪记", lambda: self.service.delete_note(note_id),
            lambda _result: self.refresh_notes(), kind="note_delete",
        )

    def clear_all_notes(self) -> None:
        if not messagebox.askyesno(
            "清空全部闪记", "从应用私人资料库删除全部闪记？\n此操作不会删除原始文件，且应用搜索会立即不再找到这些记录。",
            parent=self.window,
        ):
            return
        self.new_note()
        self._submit(
            "正在清空闪记", self.service.clear_notes,
            lambda _result: self.refresh_notes(), kind="notes_clear",
        )

    @staticmethod
    def _set_text(widget: tk.Text, value: str) -> None:
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        if value:
            widget.insert("1.0", value)
        widget.configure(state="disabled")

    def close_from_app(self) -> None:
        self.close()

    def close(self) -> None:
        if self.closed:
            return
        self.closed = True
        if self._cancel_event is not None:
            self._cancel_event.set()
        if self._future is not None and self._future_kind in {"index_build", "index_search", "notes_search", "note_detail"}:
            self._future.cancel()
        if self._poll_id is not None:
            try:
                self.window.after_cancel(self._poll_id)
            except tk.TclError:
                pass
            self._poll_id = None
        # Remove private bodies/snippets from the closed window's Tk buffers.
        try:
            self.note_body.delete("1.0", "end")
            self.preview.configure(state="normal")
            self.preview.delete("1.0", "end")
            self.snippet.configure(state="normal")
            self.snippet.delete("1.0", "end")
        except tk.TclError:
            pass
        self._pending_note = None
        self._note_rows = ()
        self._directories.clear()
        self._selected_note_id = None
        self._on_success = None
        # Clear non-body metadata too: titles, tags, paths, and search terms can
        # still be personal information held by this now-closed window object.
        for variable_name in (
            "note_title_var", "note_tags_var", "note_source_var",
            "note_search_var", "directory_var", "index_query_var",
        ):
            variable = getattr(self, variable_name, None)
            if variable is not None:
                try:
                    variable.set("")
                except tk.TclError:
                    pass
        try:
            self.directory_combo.configure(values=())
            self.note_list.delete(*self.note_list.get_children())
            self.index_results.delete(*self.index_results.get_children())
        except tk.TclError:
            pass
        self._hits = ()
        self._hit_by_id.clear()
        try:
            self.window.destroy()
        except tk.TclError:
            pass
        if self.on_close is not None:
            self.on_close()

