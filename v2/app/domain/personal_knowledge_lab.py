"""V2 bounded adapter for the V1 personal flash-note service.

Private note IDs and content remain Python-side except when the selected note
is intentionally displayed in the dedicated page. No task/audit service is called.
"""
from __future__ import annotations

from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
import os
from pathlib import Path
import secrets
import stat
import threading
import time
import uuid
from typing import Any


MAX_NOTE_BODY_BYTES = 64 * 1024
MAX_NOTE_TITLE_CHARS = 160
MAX_NOTE_TAGS = 20
MAX_NOTE_TAG_CHARS = 50
MAX_NOTE_SOURCE_CHARS = 1000
MAX_FLASH_NOTES = 500
MAX_QUERY_CHARS = 120
_REPARSE_POINT = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)


class KnowledgeLabError(RuntimeError):
    """Safe state error; never carries a note body, query, or filesystem path."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.public_message = message


@dataclass(frozen=True)
class _Draft:
    title: str
    body: str
    tags: tuple[str, ...]
    source_note: str


@dataclass(frozen=True)
class _Intent:
    token: str
    kind: str
    generation: int
    target_id: str | None
    baseline: Any
    draft: _Draft | None
    summaries: tuple[Any, ...]
    full_notes: tuple[Any, ...] = ()
    expires_at: float = 0.0


def _draft_from_note(note: Any) -> _Draft:
    return _Draft(note.title, note.body, tuple(note.tags), note.source_note)


def _summary_key(row: Any) -> tuple[object, ...]:
    return (str(row.note_id), str(row.title), tuple(row.tags), str(row.updated_at_utc))


def _note_value(note: Any) -> tuple[object, ...]:
    return (
        str(note.note_id), str(note.title), str(note.body), tuple(note.tags),
        str(note.source_note), str(note.created_at_utc), str(note.updated_at_utc),
    )


class PersonalKnowledgeLabAdapter:
    """Single-session owner over a fresh V1 private database.

    V1 opens and closes a SQLite connection for each call. V2 serializes its
    foreground calls and moves the bounded full-text search to one worker.
    The guard detects observed path replacement and observed snapshot drift; it
    is not a cross-process SQLite compare-and-swap guarantee.
    """

    def __init__(self, service: Any, isolated_root: Path, main_database_path: Path):
        self._service = service
        self._root = Path(isolated_root)
        self._main_path = Path(main_database_path)
        self._data_dir = self._root / "app-data" / "knowledge"
        self._database_path = self._data_dir / "personal-knowledge.sqlite3"
        self._owner_thread = threading.get_ident()
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="v2-knowledge")
        self._future: Future | None = None
        self._search_busy = False
        self._closed = False
        self._page_active = False
        self._generation = 0
        self._token_to_id: dict[str, str] = {}
        self._rows: list[dict[str, object]] = []
        self._selected_id: str | None = None
        self._selected_token = ""
        self._baseline: Any | None = None
        self._draft = _Draft("", "", (), "")
        self._new_id: str | None = None
        self._intent: _Intent | None = None
        self._unknown_intent: _Intent | None = None
        self._uncertain = False
        self._abandoned_for_close = False
        self._db_identity: tuple[int, int] | None = None
        self._status = "闪记仅在隔离实验中可用。"
        self._state = "disabled"
        self._query = ""
        self._prepare_private_directory()

    @classmethod
    def from_isolated_paths(
        cls, isolated_root: Path, main_database_path: Path,
    ) -> "PersonalKnowledgeLabAdapter":
        root = Path(isolated_root)
        main_path = Path(main_database_path)
        data_dir = root / "app-data" / "knowledge"
        cls._validate_owner_path(root, main_path, data_dir, data_dir / "personal-knowledge.sqlite3")
        source = str(Path(__file__).resolve().parents[3] / "src")
        import sys
        if source not in sys.path:
            sys.path.insert(0, source)
        from super_brain.personal_knowledge import PersonalKnowledgeService
        service = PersonalKnowledgeService(main_path, data_dir)
        return cls(service, root, main_path)

    @staticmethod
    def _is_reparse(info: os.stat_result) -> bool:
        return bool(getattr(info, "st_file_attributes", 0) & _REPARSE_POINT)

    @classmethod
    def _validate_owner_path(
        cls, root: Path, main_path: Path, data_dir: Path, database_path: Path,
        *, allow_existing_database: bool = False,
    ) -> None:
        try:
            root_info = os.lstat(root)
            root_real = root.resolve(strict=True)
            if not stat.S_ISDIR(root_info.st_mode) or cls._is_reparse(root_info):
                raise KnowledgeLabError("path_untrusted", "隔离存储身份检查失败；闪记保持停用。")
            main_lstat = os.lstat(main_path)
            main_real = main_path.resolve(strict=True)
            if not stat.S_ISREG(main_lstat.st_mode) or cls._is_reparse(main_lstat):
                raise KnowledgeLabError("path_untrusted", "隔离主库身份检查失败；闪记保持停用。")
            # Compare normalized names without resolving a candidate database link.
            if Path(os.path.abspath(main_path)) == Path(os.path.abspath(database_path)):
                raise KnowledgeLabError("path_conflict", "私人资料库与主业务数据库路径冲突；未打开数据库。")
            for candidate in (data_dir.parent, data_dir):
                if os.path.lexists(candidate):
                    info = os.lstat(candidate)
                    if not stat.S_ISDIR(info.st_mode) or cls._is_reparse(info):
                        raise KnowledgeLabError("path_untrusted", "隔离存储目录身份检查失败；闪记保持停用。")
                    candidate.resolve(strict=True).relative_to(root_real)
            data_dir.parent.resolve(strict=False).relative_to(root_real)
            if os.path.lexists(database_path):
                info = os.lstat(database_path)
                if (
                    not stat.S_ISREG(info.st_mode) or cls._is_reparse(info)
                    or int(getattr(info, "st_nlink", 1)) != 1
                ):
                    raise KnowledgeLabError("path_untrusted", "发现未知私人资料库文件；闪记保持停用。")
                if not allow_existing_database:
                    raise KnowledgeLabError("unexpected_database", "隔离会话中已存在未预期的私人资料库；未读取数据。")
            if os.path.lexists(data_dir):
                allowed = {database_path.name} if allow_existing_database and os.path.lexists(database_path) else set()
                if any(child.name not in allowed for child in data_dir.iterdir()):
                    raise KnowledgeLabError("unexpected_database", "私人资料库目录包含未预期文件；闪记保持停用。")
            for suffix in ("-wal", "-shm", "-journal"):
                if os.path.lexists(Path(str(database_path) + suffix)):
                    raise KnowledgeLabError("sidecar_present", "发现未核验的私人资料库附属文件；闪记保持停用。")
        except KnowledgeLabError:
            raise
        except (OSError, ValueError):
            raise KnowledgeLabError("path_untrusted", "隔离存储身份检查失败；闪记保持停用。") from None

    def _prepare_private_directory(self) -> None:
        self._validate_owner_path(self._root, self._main_path, self._data_dir, self._database_path)
        try:
            for directory in (self._data_dir.parent, self._data_dir):
                if not directory.exists():
                    directory.mkdir()
                info = os.lstat(directory)
                if not stat.S_ISDIR(info.st_mode) or self._is_reparse(info):
                    raise KnowledgeLabError("path_untrusted", "隔离存储目录身份检查失败；闪记保持停用。")
            self._assert_store_path()
            self._state = "not_initialized"
            self._status = "私人闪记尚未初始化；浏览不会创建数据库。"
        except KnowledgeLabError:
            self._state = "blocked"
            self._status = "隔离存储检查未通过；闪记保持停用。"
            raise
        except OSError:
            self._state = "blocked"
            self._status = "隔离存储不可用；闪记保持停用。"
            raise KnowledgeLabError("path_untrusted", self._status) from None

    @property
    def enabled(self) -> bool:
        return not self._closed and self._state != "blocked"

    @property
    def initialized(self) -> bool:
        return os.path.lexists(self._database_path)

    @property
    def rows(self) -> tuple[dict[str, object], ...]:
        return tuple(dict(row) for row in self._rows)

    @property
    def selected_token(self) -> str:
        return self._selected_token

    @property
    def draft_title(self) -> str:
        return self._draft.title

    @property
    def draft_body(self) -> str:
        return self._draft.body

    @property
    def draft_tags(self) -> tuple[str, ...]:
        return self._draft.tags

    @property
    def draft_source(self) -> str:
        return self._draft.source_note

    @property
    def dirty(self) -> bool:
        if self._baseline is None:
            return self._draft != _Draft("", "", (), "")
        return self._draft != _draft_from_note(self._baseline)

    @property
    def busy(self) -> bool:
        return self._search_busy

    @property
    def unresolved(self) -> bool:
        return self._uncertain and not self._abandoned_for_close

    @property
    def close_prompt(self) -> str:
        if not self.unresolved:
            return ""
        return "仍有闪记写入结果未知。临时数据库会保留到核验或明确放弃；关闭前请再次只读核验。"

    @property
    def status(self) -> str:
        return self._status

    @property
    def state(self) -> str:
        return self._state

    @property
    def count(self) -> int:
        return len(self._rows)

    @property
    def capacity(self) -> int:
        return MAX_FLASH_NOTES

    @property
    def preview(self) -> dict[str, object]:
        if self._intent is None:
            return {}
        intent = self._intent
        if intent.kind == "save" and intent.draft is not None:
            body_bytes = intent.draft.body.encode("utf-8", errors="strict")
            return {
                "token": intent.token, "kind": "save",
                "operation": "新建闪记" if intent.target_id is None else "保存修改",
                "title": intent.draft.title, "body": intent.draft.body,
                "tags": list(intent.draft.tags), "source": intent.draft.source_note,
                "characters": len(intent.draft.body), "utf8Bytes": len(body_bytes),
                "lines": 0 if not intent.draft.body else intent.draft.body.count("\n") + 1,
            }
        if intent.kind == "delete":
            return {
                "token": intent.token, "kind": "delete",
                "operation": "删除一条闪记", "title": str(intent.baseline.title),
            }
        return {
            "token": intent.token, "kind": "clear", "operation": "清空本次实验闪记",
            "count": len(intent.full_notes),
        }

    def _assert_owner(self) -> None:
        if threading.get_ident() != self._owner_thread:
            raise KnowledgeLabError("thread_violation", "闪记操作需要由当前应用会话串行处理。")
        if self._closed:
            raise KnowledgeLabError("closed", "闪记会话已关闭。")

    def _assert_not_busy(self) -> None:
        if self._search_busy:
            raise KnowledgeLabError("busy", "正在搜索本地闪记，请稍后再操作。")

    def _assert_mutation_allowed(self) -> None:
        if self._uncertain:
            self._status = "上次写入结果仍需核验；后续写入已锁定，请先只读复核。"
            raise KnowledgeLabError("unknown", self._status)

    def _assert_store_path(self) -> bool:
        self._validate_owner_path(
            self._root, self._main_path, self._data_dir, self._database_path,
            allow_existing_database=True,
        )
        try:
            root_real = self._root.resolve(strict=True)
            for candidate in (self._data_dir.parent, self._data_dir):
                info = os.lstat(candidate)
                if not stat.S_ISDIR(info.st_mode) or self._is_reparse(info):
                    raise KnowledgeLabError("path_untrusted", "私人资料库目录身份已变化；操作已阻止。")
                candidate.resolve(strict=True).relative_to(root_real)
            if not os.path.lexists(self._database_path):
                if self._db_identity is not None:
                    raise KnowledgeLabError("path_changed", "私人资料库文件身份已变化；操作已阻止。")
                return False
            info = os.lstat(self._database_path)
            identity = (int(info.st_dev), int(info.st_ino))
            if (
                not stat.S_ISREG(info.st_mode) or self._is_reparse(info)
                or int(getattr(info, "st_nlink", 1)) != 1
                or self._db_identity is None
                or (self._db_identity is not None and identity != self._db_identity)
            ):
                raise KnowledgeLabError("path_untrusted", "私人资料库文件身份不安全或已变化；操作已阻止。")
            self._capture_database_identity()
            return True
        except KnowledgeLabError:
            raise
        except (OSError, ValueError):
            raise KnowledgeLabError("path_untrusted", "隔离存储身份检查失败；操作已阻止。") from None

    def _capture_database_identity(self) -> None:
        if not os.path.lexists(self._database_path):
            return
        info = os.lstat(self._database_path)
        if (
            not stat.S_ISREG(info.st_mode) or self._is_reparse(info)
            or int(getattr(info, "st_nlink", 1)) != 1
        ):
            raise KnowledgeLabError("path_untrusted", "私人资料库文件身份不安全；操作已阻止。")
        identity = (int(info.st_dev), int(info.st_ino))
        if self._db_identity is not None and identity != self._db_identity:
            raise KnowledgeLabError("path_changed", "私人资料库文件身份已变化；操作已阻止。")
        self._db_identity = identity

    def _summaries(self) -> tuple[Any, ...]:
        self._assert_store_path()
        rows = tuple(self._service.list_notes(limit=MAX_FLASH_NOTES))
        self._capture_database_identity()
        return rows

    def _full_snapshot(self, summaries: tuple[Any, ...]) -> tuple[Any, ...]:
        self._assert_store_path()
        notes = []
        for row in summaries:
            note = self._service.get_note(str(row.note_id))
            if note is None:
                raise KnowledgeLabError("stale", "闪记内容已变化或无法读取；没有执行本次操作。")
            notes.append(note)
        self._capture_database_identity()
        return tuple(notes)

    @staticmethod
    def _summary_views(summaries: tuple[Any, ...]) -> tuple[list[dict[str, object]], dict[str, str]]:
        rows: list[dict[str, object]] = []
        token_map: dict[str, str] = {}
        for summary in summaries:
            token = secrets.token_urlsafe(24)
            token_map[token] = str(summary.note_id)
            rows.append({
                "token": token, "title": str(summary.title),
                "tags": list(summary.tags), "updatedAt": str(summary.updated_at_utc),
            })
        return rows, token_map

    def _replace_rows(self, summaries: tuple[Any, ...]) -> None:
        rows, token_map = self._summary_views(summaries)
        self._rows = rows
        self._token_to_id = token_map
        self._selected_token = next(
            (str(row["token"]) for row in rows if token_map.get(str(row["token"])) == self._selected_id),
            "",
        )

    def _safe_error(self, exc: BaseException, fallback: str) -> str:
        # V1 categories are safe, but exception text is never forwarded to QML or logs.
        category = getattr(exc, "category", getattr(exc, "code", ""))
        return {
            "database_read": "私人闪记暂时无法读取；原内容未写入主任务记录。",
            "database_write": "本次操作未能立即核验；请先只读复核，不要重复提交。",
            "not_initialized": "私人闪记尚未初始化。",
            "database_newer": "私人闪记版本较新；当前会话保持停用。",
            "database_unversioned": "私人闪记结构未知；当前会话保持停用。",
            "database_migration": "私人闪记结构无法安全处理；当前会话保持停用。",
            "database_initialize": "私人闪记未能安全初始化。",
            "note_limit": "闪记已达到 500 条上限；已有笔记仍可编辑。",
            "invalid_note": "闪记内容不符合标题、标签或来源说明限制。",
            "note_too_large": "闪记正文超过 64 KiB。",
            "invalid_text": "闪记包含无法安全保存的字符。",
            "invalid_query": "搜索词超过 120 个字符。",
            "database_path_conflict": "私人资料库与主业务数据库冲突；操作已阻止。",
            "path_untrusted": "隔离存储身份检查失败；闪记保持停用。",
            "path_changed": "私人资料库文件身份已变化；操作已阻止。",
            "unexpected_database": "发现未预期的私人资料库；闪记保持停用。",
            "sidecar_present": "私人资料库仍有未核验事务文件；操作已阻止。",
        }.get(category, fallback)

    def activate(self) -> bool:
        self._assert_owner()
        self._page_active = True
        return self.refresh()

    def leave_page(self) -> bool:
        self._assert_owner()
        if self.dirty:
            self._status = "还有未保存草稿；请明确保存或放弃后再离开。"
            return False
        self._page_active = False
        self._intent = None
        self._generation += 1
        self._selected_id = None
        self._selected_token = ""
        self._baseline = None
        self._new_id = None
        self._draft = _Draft("", "", (), "")
        self._rows = []
        self._token_to_id.clear()
        self._query = ""
        self._state = "inactive"
        self._status = "已离开私人闪记页面；草稿与详情已从页面状态清除。"
        return True

    def refresh(self) -> bool:
        self._assert_owner()
        self._assert_not_busy()
        self._intent = None
        self._generation += 1
        try:
            initialized = self._assert_store_path()
            summaries = self._summaries() if initialized else ()
            if self._selected_id is not None:
                current = self._service.get_note(self._selected_id) if initialized else None
                if self.dirty and current != self._baseline:
                    self._state = "conflict"
                    self._status = "已发现记录变化；本地草稿仍保留，没有覆盖数据库。"
                elif current is not None and not self.dirty:
                    self._baseline = current
                    self._draft = _draft_from_note(current)
                    self._state = "ready"
                    self._status = "列表已更新；当前记录已重新读取。"
                elif current is None:
                    self._state = "stale"
                    self._status = "当前记录已不存在；草稿仍保留，保存会被阻止。"
            else:
                self._state = "not_initialized" if not initialized else ("empty" if not summaries else "ready")
                self._status = (
                    "私人闪记尚未初始化；浏览不会创建数据库。"
                    if not initialized else ("暂无闪记。" if not summaries else "本地闪记列表已更新。")
                )
            self._replace_rows(summaries)
            self._capture_database_identity()
            return True
        except BaseException as exc:
            self._state = "error"
            self._status = self._safe_error(exc, "私人闪记读取失败；请稍后只读复核。")
            self._replace_rows(())
            return False

    def _draft_values(self, title: str, body: str, tags: tuple[str, ...], source: str) -> _Draft:
        if not all(isinstance(value, str) for value in (title, body, source)):
            raise KnowledgeLabError("invalid", "闪记输入格式无效。")
        clean_title = title.strip()
        if not clean_title or len(clean_title) > MAX_NOTE_TITLE_CHARS:
            raise KnowledgeLabError("invalid", "标题不能为空，且不超过 160 个字符。")
        if any(ord(c) < 32 for c in clean_title):
            raise KnowledgeLabError("invalid", "标题包含不支持的控制字符。")
        if not isinstance(tags, (tuple, list)) or len(tags) > MAX_NOTE_TAGS:
            raise KnowledgeLabError("invalid", "标签最多 20 个。")
        clean_tags: list[str] = []
        for value in tags:
            if not isinstance(value, str):
                raise KnowledgeLabError("invalid", "标签格式无效。")
            tag = value.strip()
            if not tag:
                continue
            if len(tag) > MAX_NOTE_TAG_CHARS or any(ord(c) < 32 for c in tag):
                raise KnowledgeLabError("invalid", "标签长度或字符无效。")
            if tag not in clean_tags:
                clean_tags.append(tag)
        if len(source) > MAX_NOTE_SOURCE_CHARS:
            raise KnowledgeLabError("invalid", "来源说明不能超过 1000 个字符。")
        if any(ord(c) < 32 and c not in "\t\n\r" for c in source):
            raise KnowledgeLabError("invalid", "来源说明包含不支持的控制字符。")
        source = source.strip()
        try:
            body_size = len(body.encode("utf-8", errors="strict"))
            source.encode("utf-8", errors="strict")
        except UnicodeEncodeError:
            raise KnowledgeLabError("invalid", "闪记包含无法安全保存的字符。") from None
        if body_size > MAX_NOTE_BODY_BYTES:
            raise KnowledgeLabError("too_large", "闪记正文最多 64 KiB。")
        return _Draft(clean_title, body, tuple(clean_tags), source)

    def edit_draft(
        self, *, title: str | None = None, body: str | None = None,
        tags: tuple[str, ...] | None = None, source_note: str | None = None,
    ) -> None:
        self._assert_owner()
        self._intent = None
        self._generation += 1
        self._draft = _Draft(
            self._draft.title if title is None else title,
            self._draft.body if body is None else body,
            self._draft.tags if tags is None else tuple(tags),
            self._draft.source_note if source_note is None else source_note,
        )
        self._status = "草稿尚未保存；不会自动写入私人资料库。"

    def new_note(self, *, discard_dirty: bool = False) -> bool:
        self._assert_owner()
        self._assert_not_busy()
        if self.dirty and not discard_dirty:
            self._status = "还有未保存草稿；确认放弃后才能新建。"
            return False
        self._intent = None
        self._generation += 1
        self._selected_id = None
        self._selected_token = ""
        self._baseline = None
        self._new_id = str(uuid.uuid4())
        self._draft = _Draft("", "", (), "")
        self._state = "draft"
        self._status = "新建草稿已打开；确认保存前不会写入。"
        return True

    def discard_draft(self) -> bool:
        self._assert_owner()
        self._intent = None
        self._generation += 1
        if self._baseline is not None:
            self._draft = _draft_from_note(self._baseline)
            self._state = "ready"
        else:
            self._draft = _Draft("", "", (), "")
            self._state = "empty" if not self.initialized else "ready"
        self._status = "未保存草稿已放弃；数据库没有被改写。"
        return True

    def select_note(self, token: str, *, discard_dirty: bool = False) -> bool:
        self._assert_owner()
        self._assert_not_busy()
        note_id = self._token_to_id.get(token)
        if not token or note_id is None:
            self._status = "列表已过期；请刷新后重新选择。"
            return False
        if self.dirty and not discard_dirty:
            self._status = "还有未保存草稿；确认放弃后才能切换笔记。"
            return False
        self._intent = None
        self._generation += 1
        try:
            self._assert_store_path()
            note = self._service.get_note(note_id)
            self._capture_database_identity()
            if note is None:
                self._state = "stale"
                self._status = "该笔记已不存在；未恢复或覆盖旧记录。"
                return False
            self._selected_id = str(note.note_id)
            self._selected_token = token
            self._baseline = note
            self._draft = _draft_from_note(note)
            self._new_id = None
            self._state = "ready"
            self._status = "已读取所选闪记；内容仅显示在当前页面。"
            return True
        except BaseException as exc:
            self._state = "error"
            self._status = self._safe_error(exc, "所选闪记无法读取；草稿仍保留。")
            return False

    def begin_search(self, query: str) -> tuple[int, Future | None]:
        self._assert_owner()
        if self._search_busy:
            self._status = "正在搜索本地闪记，请稍后再操作。"
            return self._generation, None
        if not isinstance(query, str) or len(query) > MAX_QUERY_CHARS:
            self._status = "搜索词不能超过 120 个字符。"
            return self._generation, None
        self._intent = None
        self._generation += 1
        generation = self._generation
        self._query = query
        self._search_busy = True
        self._state = "searching"
        self._status = "正在本地搜索；查询词不会写入日志或主业务数据库。"
        try:
            initialized = self._assert_store_path()
            if not initialized:
                future = self._executor.submit(lambda: ())
            elif not query.strip():
                future = self._executor.submit(self._service.list_notes, MAX_FLASH_NOTES)
            else:
                future = self._executor.submit(self._service.search_notes, query, MAX_FLASH_NOTES)
            self._future = future
            return generation, future
        except BaseException as exc:
            self._search_busy = False
            self._state = "error"
            self._status = self._safe_error(exc, "本地搜索无法启动；未访问其他数据。")
            return generation, None

    def finish_search(self, generation: int, future: Future) -> bool:
        self._assert_owner()
        if future is not self._future:
            return False
        self._search_busy = False
        self._future = None
        try:
            summaries = tuple(future.result())
            self._capture_database_identity()
        except BaseException as exc:
            if generation == self._generation and self._page_active:
                self._state = "error"
                self._status = self._safe_error(exc, "私人闪记搜索失败；查询词未记录。")
            return False
        if generation != self._generation or not self._page_active or self._closed:
            if self._page_active and not self._closed:
                self._state = "draft" if self.dirty else ("ready" if self._rows else "empty")
                self._status = "已丢弃过期搜索结果；当前编辑状态未更改。"
            return False
        self._replace_rows(summaries)
        if not self._service.initialized:
            self._state = "not_initialized"
            self._status = "私人闪记尚未初始化；搜索没有创建数据库。"
        elif not summaries:
            self._state = "no_results" if self._query.strip() else "empty"
            self._status = "没有匹配的闪记。" if self._query.strip() else "暂无闪记。"
        else:
            self._state = "ready"
            self._status = f"找到 {len(summaries)} 条本地闪记。"
        return True

    def search_sync_for_test(self, query: str) -> bool:
        generation, future = self.begin_search(query)
        if future is None:
            return False
        return self.finish_search(generation, future)

    def preview_save(self) -> dict[str, object]:
        self._assert_owner()
        self._assert_not_busy()
        self._assert_mutation_allowed()
        try:
            draft = self._draft_values(
                self._draft.title, self._draft.body, self._draft.tags, self._draft.source_note,
            )
            if self._baseline is not None and draft == _draft_from_note(self._baseline):
                self._status = "内容没有变化；未创建保存操作。"
                return {}
            self._assert_store_path()
            summaries = self._summaries()
            if self._selected_id is not None:
                current = self._service.get_note(self._selected_id)
                if current != self._baseline:
                    self._state = "conflict"
                    self._status = "数据库记录已变化；草稿仍保留，没有覆盖数据库。"
                    return {}
            else:
                target = self._new_id or str(uuid.uuid4())
                if self._service.get_note(target) is not None:
                    self._status = "新建笔记身份冲突；请重新开始。"
                    return {}
                self._new_id = target
                if len(summaries) >= MAX_FLASH_NOTES:
                    self._status = "闪记已达到 500 条上限；编辑已有笔记仍可继续。"
                    return {}
            self._generation += 1
            token = secrets.token_urlsafe(32)
            self._intent = _Intent(
                token, "save", self._generation, self._selected_id,
                self._baseline, draft, summaries, (), time.monotonic() + 300,
            )
            self._state = "preview"
            self._status = "请核对保存预览；只有明确确认后才写入隔离私人资料库。"
            return self.preview
        except BaseException as exc:
            self._status = self._safe_error(exc, "保存预览无法生成；没有写入笔记。")
            return {}

    def cancel_confirmation(self, token: str) -> bool:
        self._assert_owner()
        if self._intent is None or not token or token != self._intent.token:
            return False
        self._intent = None
        self._generation += 1
        self._state = "draft" if self.dirty else "ready"
        self._status = "确认已取消；笔记数据库没有写入。"
        return True

    @staticmethod
    def _same_summaries(actual: tuple[Any, ...], expected: tuple[Any, ...]) -> bool:
        return {str(row.note_id): _summary_key(row)[1:] for row in actual} == {
            str(row.note_id): _summary_key(row)[1:] for row in expected
        }

    def _expected_after_save(self, intent: _Intent, actual: tuple[Any, ...], note: Any) -> bool:
        if intent.draft is None or intent.target_id is None:
            return False
        expected_created = (
            str(intent.baseline.created_at_utc) if intent.baseline is not None
            else str(note.created_at_utc)
        )
        if _note_value(note)[:6] != (
            intent.target_id, intent.draft.title, intent.draft.body, intent.draft.tags,
            intent.draft.source_note, expected_created,
        ):
            return False
        before = {str(row.note_id): row for row in intent.summaries}
        after = {str(row.note_id): row for row in actual}
        if intent.baseline is None:
            if len(after) != len(before) + 1 or intent.target_id not in after:
                return False
        elif len(after) != len(before) or str(intent.baseline.note_id) not in before:
            return False
        for note_id, old in before.items():
            if note_id == intent.target_id:
                continue
            new = after.get(note_id)
            if new is None or _summary_key(new) != _summary_key(old):
                return False
        target_summary = after.get(intent.target_id)
        return bool(
            target_summary is not None
            and target_summary.title == intent.draft.title
            and tuple(target_summary.tags) == intent.draft.tags
            and target_summary.updated_at_utc == note.updated_at_utc
        )

    def _complete_save(self, intent: _Intent, note: Any) -> None:
        self._selected_id = str(note.note_id)
        self._baseline = note
        self._draft = _draft_from_note(note)
        self._new_id = None
        self._uncertain = False
        self._unknown_intent = None
        self._state = "ready"
        self._status = "保存已写入并通过准确身份、字段和数量回读核验。"

    def _readback_save(self, intent: _Intent) -> str:
        try:
            # A missing identity is accepted here only after this adapter has
            # already invoked its explicit save; this covers an exception after
            # SQLite commit. The isolated single-owner race boundary is documented.
            if self._db_identity is None and os.path.lexists(self._database_path):
                self._capture_database_identity()
            self._assert_store_path()
            current_summaries = self._summaries()
            target = self._service.get_note(intent.target_id) if intent.target_id else None
            self._capture_database_identity()
            if target is not None and self._expected_after_save(intent, current_summaries, target):
                self._complete_save(intent, target)
                self._replace_rows(current_summaries)
                return "saved"
            if target == intent.baseline and self._same_summaries(current_summaries, intent.summaries):
                self._uncertain = False
                self._unknown_intent = None
                self._state = "draft"
                self._status = "保存未完成；原数据库记录未变化，草稿仍保留。"
                return "unchanged"
        except BaseException:
            pass
        self._uncertain = True
        self._unknown_intent = intent
        self._state = "unknown"
        self._status = "保存结果未知；写入已锁定，请执行只读复核。"
        return "unknown"

    def confirm_save(self, token: str) -> bool:
        self._assert_owner()
        self._assert_not_busy()
        self._assert_mutation_allowed()
        intent = self._intent
        if intent is None or intent.kind != "save" or not token or token != intent.token:
            self._status = "保存确认已过期或已使用；没有重复写入。"
            return False
        self._intent = None
        if time.monotonic() > intent.expires_at:
            self._status = "保存预览已超过有效时间；草稿仍保留，请重新预览。"
            return False
        if intent.generation != self._generation:
            self._status = "保存预览已过期；草稿仍保留。"
            return False
        try:
            self._assert_store_path()
            current_summaries = self._summaries()
            if not self._same_summaries(current_summaries, intent.summaries):
                self._state = "conflict"
                self._status = "私人资料库记录在预览后变化；草稿仍保留，没有写入。"
                return False
            if intent.target_id is None:
                target_id = self._new_id or str(uuid.uuid4())
                if self._selected_id is not None or self._service.get_note(target_id) is not None:
                    self._status = "新建笔记身份已变化；操作已阻止。"
                    return False
            else:
                target_id = intent.target_id
                current = self._service.get_note(target_id)
                if current is None or current != intent.baseline or self._selected_id != target_id:
                    self._state = "conflict"
                    self._status = "原笔记已变化或删除；草稿仍保留，没有覆盖或恢复记录。"
                    return False
            intent = _Intent(
                intent.token, intent.kind, intent.generation, target_id,
                intent.baseline, intent.draft, intent.summaries, (), intent.expires_at,
            )
            try:
                actual_id = self._service.save_note(
                    intent.draft.title, intent.draft.body, intent.draft.tags,
                    intent.draft.source_note, note_id=target_id,
                )
                self._capture_database_identity()
                if str(actual_id) != target_id:
                    self._uncertain = True
                    self._unknown_intent = intent
                    self._state = "unknown"
                    self._status = "保存返回身份不一致；写入已锁定，请只读复核。"
                    return False
            except BaseException:
                return self._readback_save(intent) == "saved"
            return self._readback_save(intent) == "saved"
        except BaseException as exc:
            self._status = self._safe_error(exc, "保存未执行；草稿仍保留，请重新核对状态。")
            return False

    def prepare_delete(self) -> dict[str, object]:
        self._assert_owner()
        self._assert_not_busy()
        self._assert_mutation_allowed()
        if self.dirty or self._baseline is None or self._selected_id is None:
            self._status = "请先选择一条已保存且没有未保存草稿的笔记。"
            return {}
        try:
            self._assert_store_path()
            summaries = self._summaries()
            current = self._service.get_note(self._selected_id)
            if current is None or current != self._baseline:
                self._state = "conflict"
                self._status = "所选笔记已变化；删除预览未生成。"
                return {}
            self._generation += 1
            self._intent = _Intent(
                secrets.token_urlsafe(32), "delete", self._generation,
                self._selected_id, current, None, summaries, (), time.monotonic() + 300,
            )
            self._status = "请确认只删除当前隔离私人资料库中的这一条闪记。"
            return self.preview
        except BaseException as exc:
            self._status = self._safe_error(exc, "删除预览无法生成；没有删除笔记。")
            return {}

    def _complete_delete(self, intent: _Intent, remaining: tuple[Any, ...]) -> bool:
        expected = tuple(row for row in intent.summaries if str(row.note_id) != intent.target_id)
        if not self._same_summaries(remaining, expected):
            return False
        self._selected_id = None
        self._selected_token = ""
        self._baseline = None
        self._draft = _Draft("", "", (), "")
        self._new_id = None
        self._replace_rows(remaining)
        self._state = "empty" if not remaining else "ready"
        self._status = "删除已通过目标缺失、返回状态及其他闪记保留情况核验。"
        return True

    def confirm_delete(self, token: str) -> bool:
        return self._confirm_delete_or_clear(token, "delete")

    def prepare_clear(self) -> dict[str, object]:
        self._assert_owner()
        self._assert_not_busy()
        self._assert_mutation_allowed()
        if self.dirty:
            self._status = "请先保存或明确放弃未保存草稿，再预览清空。"
            return {}
        try:
            self._assert_store_path()
            summaries = self._summaries()
            if not summaries:
                self._status = "没有已保存闪记；未创建清空操作或数据库。"
                return {}
            full_notes = self._full_snapshot(summaries)
            if not self._same_summaries(self._summaries(), summaries):
                self._status = "闪记集合已变化；清空预览已取消。"
                return {}
            self._generation += 1
            self._intent = _Intent(
                secrets.token_urlsafe(32), "clear", self._generation,
                None, None, None, summaries, full_notes, time.monotonic() + 300,
            )
            self._status = f"请确认清空本次隔离私人资料库中的 {len(full_notes)} 条闪记。"
            return self.preview
        except BaseException as exc:
            self._status = self._safe_error(exc, "清空预览无法生成；笔记没有删除。")
            return {}

    def confirm_clear(self, token: str) -> bool:
        return self._confirm_delete_or_clear(token, "clear")

    def _confirm_delete_or_clear(self, token: str, expected_kind: str) -> bool:
        self._assert_owner()
        self._assert_not_busy()
        self._assert_mutation_allowed()
        intent = self._intent
        if intent is None or intent.kind != expected_kind or not token or token != intent.token:
            self._status = "操作确认已过期或已使用；没有重复删除。"
            return False
        self._intent = None
        if time.monotonic() > intent.expires_at:
            self._status = "删除预览已超过有效时间；笔记仍保留，请重新预览。"
            return False
        if intent.generation != self._generation:
            self._status = "操作预览已过期；笔记仍保留。"
            return False
        try:
            self._assert_store_path()
            current = self._summaries()
            if not self._same_summaries(current, intent.summaries):
                self._state = "conflict"
                self._status = "确认前闪记集合已变化；没有执行删除。"
                return False
            if expected_kind == "delete":
                target = self._service.get_note(intent.target_id)
                if target is None or target != intent.baseline:
                    self._state = "conflict"
                    self._status = "目标闪记已变化；没有执行删除。"
                    return False
                try:
                    returned = self._service.delete_note(intent.target_id)
                except BaseException:
                    returned = None
                self._capture_database_identity()
                remaining = self._summaries()
                absent = self._service.get_note(intent.target_id) is None
                if returned is True and absent and self._complete_delete(intent, remaining):
                    return True
                if self._same_summaries(remaining, intent.summaries) and not absent:
                    self._state = "ready"
                    self._status = "删除未完成；原数据库记录仍在。"
                    return False
                self._uncertain = True
                self._unknown_intent = intent
                self._state = "unknown"
                self._status = "删除结果或因果无法确认；后续写入已锁定。"
                return False
            current_full = self._full_snapshot(current)
            if tuple(map(_note_value, current_full)) != tuple(map(_note_value, intent.full_notes)):
                self._state = "conflict"
                self._status = "确认前闪记内容已变化；没有执行清空。"
                return False
            try:
                returned_count = self._service.clear_notes()
            except BaseException:
                returned_count = None
            self._capture_database_identity()
            remaining = self._summaries()
            if returned_count == len(intent.full_notes) and not remaining:
                self._selected_id = None
                self._selected_token = ""
                self._baseline = None
                self._draft = _Draft("", "", (), "")
                self._new_id = None
                self._replace_rows(())
                self._state = "empty"
                self._status = "清空结果已通过返回数量与空集合回读核验。"
                return True
            if tuple(map(_note_value, self._full_snapshot(remaining))) == tuple(map(_note_value, intent.full_notes)):
                self._state = "ready"
                self._status = "清空未完成；原闪记均仍在。"
                return False
            self._uncertain = True
            self._unknown_intent = intent
            self._state = "unknown"
            self._status = "清空结果未知；写入已锁定，请只读复核。"
            return False
        except BaseException as exc:
            self._status = self._safe_error(exc, "删除结果无法核验；请勿重复提交。")
            return False

    def verify_uncertain(self) -> bool:
        self._assert_owner()
        if not self._uncertain or self._unknown_intent is None:
            self._status = "当前没有待复核的写入结果。"
            return False
        intent = self._unknown_intent
        try:
            self._assert_store_path()
            if intent.kind == "save":
                outcome = self._readback_save(intent)
                return outcome == "saved"
            if intent.kind == "delete":
                remaining = self._summaries()
                absent = self._service.get_note(intent.target_id) is None
                if absent and self._same_summaries(
                    remaining, tuple(row for row in intent.summaries if str(row.note_id) != intent.target_id),
                ):
                    self._status = "只读复核确认目标已不存在；因操作返回未知，写入仍保持锁定。"
                    return False
                if self._same_summaries(remaining, intent.summaries):
                    self._status = "只读复核确认删除未发生；原记录仍保留。"
                    self._uncertain = False
                    self._unknown_intent = None
                    return False
            if intent.kind == "clear":
                remaining = self._summaries()
                if not remaining:
                    self._status = "只读复核确认闪记集合为空；因操作返回未知，写入仍保持锁定。"
                    return False
                full = self._full_snapshot(remaining)
                if tuple(map(_note_value, full)) == tuple(map(_note_value, intent.full_notes)):
                    self._uncertain = False
                    self._unknown_intent = None
                    self._status = "只读复核确认清空未发生；原闪记仍保留。"
                    return False
        except BaseException:
            pass
        self._status = "结果仍未知；写入继续锁定，隔离数据库保持打开。"
        return False

    def prepare_close(self) -> bool:
        self._assert_owner()
        if not self.unresolved:
            return True
        self.verify_uncertain()
        return not self.unresolved

    def confirm_abandon_temporary_record(self) -> bool:
        self._assert_owner()
        if not self.unresolved:
            return False
        self._abandoned_for_close = True
        self._status = "已明确放弃本次未核验临时闪记记录；关闭后隔离数据库将清理。"
        return True

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        self._generation += 1
        # Do not remove the isolated owner while search can use a SQLite connection.
        self._executor.shutdown(wait=True, cancel_futures=False)
        self._future = None
        self._search_busy = False
        self._rows.clear()
        self._token_to_id.clear()
        self._intent = None
        self._unknown_intent = None
        self._draft = _Draft("", "", (), "")
        self._baseline = None
        self._selected_id = None
        self._selected_token = ""


def create_isolated_knowledge_adapter(workspace_core: Any) -> PersonalKnowledgeLabAdapter:
    """Bind private storage to the current owner-created isolated WorkspaceCore."""
    root = workspace_core.isolated_root
    main_database_path = workspace_core.isolated_database_path
    if root is None or main_database_path is None or workspace_core.tasks is None:
        raise KnowledgeLabError("owner_missing", "隔离会话资源不可用；闪记保持停用。")
    adapter = PersonalKnowledgeLabAdapter.from_isolated_paths(root, main_database_path)
    workspace_core.register_resource_closer(adapter.close)
    return adapter
