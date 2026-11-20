"""V2 bounded adapter for the V1 personal flash-note service.

Private note IDs and content remain Python-side except when the selected note
is intentionally displayed in the dedicated page. No task/audit service is called.
"""
from __future__ import annotations

from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
import json
import os
from pathlib import Path, PurePosixPath
import secrets
import sqlite3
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
MAX_INDEX_RESULTS = 100
MAX_INDEX_SNIPPET_CHARS = 240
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

    def __init__(self, service: Any, isolated_root: Path, main_database_path: Path, *, tasks=None):
        self._service = service
        self._root = Path(isolated_root)
        self._main_path = Path(main_database_path)
        self._data_dir = self._root / "app-data" / "knowledge"
        self._database_path = self._data_dir / "personal-knowledge.sqlite3"
        self._owner_thread = threading.get_ident()
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="v2-knowledge")
        self._future: Future | None = None
        self._clear_future: Future | None = None
        self._clear_intent: _Intent | None = None
        self._search_busy = False
        self._closed = False
        self._closing_requested = False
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
        self._uncertain_receipt: dict[str, object] | None = None
        self._uncertain = False
        self._abandoned_for_close = False
        self._db_identity: tuple[int, int] | None = None
        self._status = "闪记仅在隔离实验中可用。"
        self._state = "disabled"
        self._query = ""
        self._tasks = tasks
        self._index_roots: dict[str, Path] = {}
        self._index_root_identities: dict[str, tuple[int, int]] = {}
        self._index_directory_ids: dict[str, int] = {}
        self._index_selected_alias = ""
        self._index_status: dict[str, object] = {
            "state": "disabled", "bodyAuthorized": False,
            "fileCount": 0, "textBytes": 0, "reason": "正文索引仅在明确授权后可用。",
        }
        self._index_results: list[dict[str, str]] = []
        self._index_query = ""
        self._index_intent: dict[str, object] = {}
        self._index_unresolved = False
        self._index_future: Future | None = None
        self._index_busy = False
        self._index_generation = 0
        self._index_job_generation = 0
        self._index_job_kind = ""
        self._index_cancel_event: threading.Event | None = None
        self._index_job_alias = ""
        self._prepare_private_directory()

    @classmethod
    def from_isolated_paths(
        cls, isolated_root: Path, main_database_path: Path, *, tasks=None,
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
        return cls(service, root, main_path, tasks=tasks)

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

    def attach_fixed_index_lab(self, tasks) -> None:
        """Create only the three fixed synthetic roots and guard their identity."""
        self._assert_owner()
        if tasks is None or getattr(tasks, "store", None) is None:
            raise KnowledgeLabError("owner_missing", "隔离目录授权服务不可用；资料索引保持停用。")
        if self._index_roots:
            if self._tasks is not tasks:
                raise KnowledgeLabError("owner_conflict", "资料索引必须复用当前隔离资源所有者。")
            return
        self._tasks = tasks
        base = self._root / "knowledge-synthetic-sources"
        if os.path.lexists(base):
            info = os.lstat(base)
            if not stat.S_ISDIR(info.st_mode) or self._is_reparse(info):
                raise KnowledgeLabError("fixture_untrusted", "合成资料目录身份检查失败；索引保持停用。")
            if any(base.iterdir()):
                raise KnowledgeLabError("fixture_untrusted", "合成资料目录包含未预期内容；索引保持停用。")
        else:
            base.mkdir()
        definitions = {
            "research": ("研究资料", True),
            "briefs": ("项目摘录", False),
            "empty": ("空目录演练", False),
        }
        try:
            for alias, (label, recursive) in definitions.items():
                root = base / alias
                root.mkdir()
                self._index_roots[alias] = root
                info = os.lstat(root)
                self._index_root_identities[alias] = (int(info.st_dev), int(info.st_ino))
                if alias == "research":
                    (root / "同名资料.md").write_text(
                        "合成研究资料：灯光与模型的离线摘录。\n关键词：纸灯、材质、渲染。\n", encoding="utf-8",
                    )
                    (root / "摘要.txt").write_text(
                        "合成摘要：仅用于本地正文索引测试，不是真实个人资料。", encoding="utf-8",
                    )
                    (root / "表格.csv").write_text(
                        "主题,内容\n渲染,合成数据\n", encoding="utf-8",
                    )
                    nested = root / "子目录"
                    nested.mkdir()
                    (nested / "观察.md").write_text("嵌套合成词：夜航。", encoding="utf-8")
                    (root / "不支持.pdf").write_bytes(b"synthetic unsupported format")
                    (root / "无效编码.txt").write_bytes(b"\xff\xfe\x00\x81")
                elif alias == "briefs":
                    (root / "同名资料.md").write_text(
                        "第二个固定根的同名文件；正文内容仍只在本地授权后读取。", encoding="utf-8",
                    )
                    (root / "a_摘要.txt").write_text(
                        "仅用于受限容量边界前的合成文本。", encoding="utf-8",
                    )
                    (root / "zz_oversize.txt").write_bytes(b"x" * (1024 * 1024 + 1))
            self._install_fixed_directory_guards()
        except BaseException:
            self._index_roots.clear()
            self._index_root_identities.clear()
            raise
        self._index_status = {
            "state": "not_authorized", "bodyAuthorized": False,
            "fileCount": 0, "textBytes": 0,
            "reason": "已准备固定合成目录；尚未登记目录搜索权限或读取正文。",
        }

    @staticmethod
    def _sql_quote(value: str) -> str:
        return "'" + value.replace("'", "''") + "'"

    def _install_fixed_directory_guards(self) -> None:
        roots = [str(path.resolve(strict=True)) for path in self._index_roots.values()]
        if not roots:
            raise KnowledgeLabError("fixture_untrusted", "固定合成目录缺失；索引保持停用。")
        allowed = ",".join(self._sql_quote(value) for value in roots)
        connection = sqlite3.connect(self._main_path, timeout=2.0)
        try:
            connection.executescript(f"""
                CREATE TRIGGER IF NOT EXISTS v2_kc02_index_insert_guard
                BEFORE INSERT ON file_directories
                WHEN NEW.canonical_path NOT IN ({allowed})
                  OR NEW.display_path != NEW.canonical_path
                BEGIN SELECT RAISE(ABORT, 'knowledge lab permits fixed synthetic roots only'); END;
                CREATE TRIGGER IF NOT EXISTS v2_kc02_index_path_guard
                BEFORE UPDATE OF canonical_path, display_path, directory_identity_json ON file_directories
                WHEN OLD.canonical_path IN ({allowed}) AND (
                    NEW.canonical_path IS NOT OLD.canonical_path
                    OR NEW.display_path IS NOT OLD.display_path
                    OR NEW.directory_identity_json IS NOT OLD.directory_identity_json
                )
                BEGIN SELECT RAISE(ABORT, 'knowledge lab directory identity is immutable'); END;
                CREATE TRIGGER IF NOT EXISTS v2_kc02_index_delete_guard
                BEFORE DELETE ON file_directories
                WHEN OLD.canonical_path IN ({allowed})
                BEGIN SELECT RAISE(ABORT, 'knowledge lab directory identity is immutable'); END;
            """)
            connection.commit()
        except sqlite3.Error:
            connection.rollback()
            raise KnowledgeLabError("fixture_guard", "合成目录身份保护未能安装；索引保持停用。") from None
        finally:
            connection.close()

    def _validate_fixed_root(self, alias: str) -> Path:
        root = self._index_roots.get(alias)
        if root is None:
            raise KnowledgeLabError("directory_unknown", "只能选择本次实验提供的固定合成目录。")
        try:
            info = os.lstat(root)
            if (not stat.S_ISDIR(info.st_mode) or self._is_reparse(info)
                    or (int(info.st_dev), int(info.st_ino)) != self._index_root_identities[alias]
                    or root.resolve(strict=True) != root):
                raise KnowledgeLabError("directory_changed", "合成目录身份已变化；索引已阻止。")
            from super_brain.file_operations import validate_authorized_directory
            canonical, _identity = validate_authorized_directory(str(root))
            if canonical != root:
                raise KnowledgeLabError("directory_changed", "合成目录身份已变化；索引已阻止。")
            return root
        except KnowledgeLabError:
            raise
        except BaseException:
            raise KnowledgeLabError("directory_changed", "合成目录身份无法核验；索引已阻止。") from None

    def _authorized_directory_id(self, alias: str) -> int | None:
        directory_id = self._index_directory_ids.get(alias)
        if directory_id is None or self._tasks is None:
            return None
        root = self._validate_fixed_root(alias)
        row = self._tasks.store.get_file_directory(directory_id)
        if row is None or str(row["canonical_path"]) != str(root.resolve(strict=True)):
            raise KnowledgeLabError("directory_changed", "目录权限身份已变化；资料内容未返回。")
        grant = self._tasks.store.file_directory_grant(directory_id, "file.search", "filesystem.search")
        if not bool(row["enabled"]) or grant is None or not bool(grant["enabled"]):
            return None
        return directory_id

    @property
    def index_enabled(self) -> bool:
        return bool(self._tasks is not None and self._index_roots and not self._closed)

    @property
    def index_directories(self) -> tuple[dict[str, object], ...]:
        labels = {"research": "研究资料", "briefs": "项目摘录", "empty": "空目录演练"}
        rows = []
        for alias, label in labels.items():
            if alias not in self._index_roots:
                continue
            try:
                authorized = self._authorized_directory_id(alias) is not None
            except KnowledgeLabError:
                authorized = False
            recursive = False
            directory_id = self._index_directory_ids.get(alias)
            if directory_id is not None and self._tasks is not None:
                grant = self._tasks.store.file_directory_grant(
                    directory_id, "file.search", "filesystem.search",
                )
                recursive = bool(grant and grant["recursive"] and grant["enabled"])
            rows.append({"key": alias, "label": label, "authorized": authorized, "recursive": recursive})
        return tuple(rows)

    @property
    def index_selected_alias(self) -> str:
        return self._index_selected_alias

    @property
    def index_status(self) -> dict[str, object]:
        return dict(self._index_status)

    @property
    def index_results(self) -> tuple[dict[str, str], ...]:
        return tuple(dict(row) for row in self._index_results)

    @property
    def index_confirmation(self) -> dict[str, object]:
        return dict(self._index_intent)

    @property
    def index_busy(self) -> bool:
        return self._index_busy

    @property
    def index_query(self) -> str:
        return self._index_query

    def _safe_index_reason(self, value: object) -> str:
        reason = str(value or "")[:300]
        for root in self._index_roots.values():
            if str(root).casefold() in reason.casefold():
                return "部分来源无法读取或核验；状态已按不完整处理。"
        return reason

    def _index_status_value(self, status: Any) -> dict[str, object]:
        if status is None:
            return {
                "state": "not_authorized", "bodyAuthorized": False,
                "fileCount": 0, "textBytes": 0,
                "reason": "目录搜索权限尚未登记，或正文授权和缓存已失效。",
            }
        return {
            "state": str(status.state), "bodyAuthorized": True,
            "fileCount": int(status.file_count), "textBytes": int(status.text_bytes),
            "indexedAt": str(status.indexed_at_utc or ""),
            "reason": self._safe_index_reason(status.reason),
        }

    def select_index_directory(self, alias: str) -> bool:
        self._assert_owner()
        self._assert_not_busy()
        if alias not in self._index_roots:
            self._status = "只能选择本次实验提供的固定合成目录。"
            return False
        self._index_selected_alias = alias
        self._index_generation += 1
        self._index_results.clear()
        self._index_query = ""
        try:
            directory_id = self._authorized_directory_id(alias)
        except KnowledgeLabError as exc:
            self._index_status = {
                "state": "blocked", "bodyAuthorized": False,
                "fileCount": 0, "textBytes": 0, "reason": exc.public_message,
            }
            self._status = exc.public_message
            return False
        if directory_id is None:
            self._index_status = {
                "state": "not_authorized", "bodyAuthorized": False,
                "fileCount": 0, "textBytes": 0,
                "reason": "该固定目录尚未取得第一层搜索授权；不会读取目录内容。",
            }
            self._status = "尚未授权目录搜索；此时不会读取文件名或正文。"
            return True
        return self.refresh_index_status()

    def preview_index_directory_authorization(self, alias: str, recursive: bool = False) -> dict[str, object]:
        self._assert_owner()
        self._assert_not_busy()
        self._assert_mutation_allowed()
        if self._closing_requested or alias not in self._index_roots:
            self._status = "只能对固定合成目录发起本次实验授权。"
            return {}
        try:
            self._validate_fixed_root(alias)
            if recursive and alias != "research":
                raise KnowledgeLabError("scope", "只有研究资料演练目录提供受限子目录范围。")
            label = {"research": "研究资料", "briefs": "项目摘录", "empty": "空目录演练"}[alias]
            token = secrets.token_urlsafe(32)
            self._index_intent = {
                "token": token, "kind": "directory", "alias": alias,
                "label": label, "recursive": bool(recursive),
                "operation": "登记目录搜索授权",
            }
            self._status = "请核对固定合成目录及范围；确认后才记录第一层 file.search 权限。"
            return dict(self._index_intent)
        except KnowledgeLabError as exc:
            self._status = exc.public_message
            return {}

    def confirm_index_directory_authorization(self, token: str) -> bool:
        self._assert_owner()
        self._assert_not_busy()
        self._assert_mutation_allowed()
        intent = self._index_intent
        if not token or token != intent.get("token") or intent.get("kind") != "directory":
            self._status = "目录授权确认已过期或已使用；没有登记权限。"
            return False
        self._index_intent = {}
        alias = str(intent["alias"])
        try:
            root = self._validate_fixed_root(alias)
            self._index_unresolved = True
            directory_id = self._tasks.register_file_directory(
                str(root), allow_search=True, allow_rename=False,
                allow_open_directory=False, recursive=bool(intent["recursive"]),
            )
            self._index_directory_ids[alias] = directory_id
            stored = self._tasks.store.get_file_directory(directory_id)
            grant = self._tasks.store.file_directory_grant(
                directory_id, "file.search", "filesystem.search",
            )
            rename_grant = self._tasks.store.file_directory_grant(
                directory_id, "file.rename", "filesystem.rename",
            )
            if (stored is None or str(stored["canonical_path"]) != str(root.resolve(strict=True))
                    or not bool(stored["enabled"]) or grant is None or not bool(grant["enabled"])
                    or (rename_grant is not None and bool(rename_grant["enabled"]))):
                self._index_unresolved = True
                self._index_status = {
                    "state": "unknown", "bodyAuthorized": False,
                    "fileCount": 0, "textBytes": 0,
                    "reason": "第一层权限已经提交，但读取回验不一致；已阻止后续资料操作。",
                }
                self._status = "目录授权提交后无法核验；写入操作已锁定。"
                return False
            self._index_directory_ids[alias] = directory_id
            self._index_selected_alias = alias
            self._index_status = {
                "state": "first_layer_only", "bodyAuthorized": False,
                "fileCount": 0, "textBytes": 0,
                "reason": "目录搜索权限已登记；读取正文仍需第二次单独授权。",
            }
            self._index_unresolved = False
            self._status = "第一层目录搜索权限已登记；正文索引仍关闭，来源文件未读取。"
            return True
        except BaseException:
            self._index_unresolved = True
            self._index_status = {
                "state": "unknown", "bodyAuthorized": False,
                "fileCount": 0, "textBytes": 0,
                "reason": "目录权限提交或审计回验失败；状态未知并已阻止后续操作。",
            }
            self._status = "目录授权结果无法核验；已锁定写入，请执行只读状态复核或放弃本次实验。"
            return False

    def preview_index_body_consent(self) -> dict[str, object]:
        self._assert_owner()
        self._assert_not_busy()
        self._assert_mutation_allowed()
        alias = self._index_selected_alias
        try:
            if not alias or self._authorized_directory_id(alias) is None:
                raise KnowledgeLabError("directory_permission", "请先完成第一层目录搜索授权。")
            self._validate_fixed_root(alias)
            token = secrets.token_urlsafe(32)
            body_authorized = bool(self._index_status.get("bodyAuthorized"))
            self._index_intent = {
                "token": token, "kind": "body", "alias": alias,
                "label": {"research": "研究资料", "briefs": "项目摘录", "empty": "空目录演练"}[alias],
                "operation": "重新确认正文索引授权" if body_authorized else "单独授权读取正文",
                "clearsCache": body_authorized,
            }
            self._status = "请确认 V1 正文授权；重新同意会先清除该目录旧索引缓存。"
            return dict(self._index_intent)
        except KnowledgeLabError as exc:
            self._status = exc.public_message
            return {}

    def confirm_index_body_consent(self, token: str) -> bool:
        self._assert_owner()
        self._assert_not_busy()
        self._assert_mutation_allowed()
        intent = self._index_intent
        if not token or token != intent.get("token") or intent.get("kind") != "body":
            self._status = "正文授权确认已过期或已使用；没有改变授权。"
            return False
        alias = str(intent["alias"])
        directory_id = self._index_directory_ids.get(alias)
        self._index_intent = {}
        try:
            if directory_id is None:
                raise KnowledgeLabError("directory_permission", "第一层目录搜索授权已失效。")
            self._validate_fixed_root(alias)
            self._index_unresolved = True
            self._service.enable_indexing(directory_id, user_confirmed=True)
            status = self._service.index_status(directory_id)
            if status is None:
                raise KnowledgeLabError("body_consent", "正文授权写入后未能读回。")
            self._index_status = self._index_status_value(status)
            self._index_status["reason"] = "正文授权已保存；尚未读取文件正文。请主动开始建立索引。"
            self._index_results.clear()
            self._index_unresolved = False
            self._status = "正文授权已单独记录；尚未启动索引或读取来源文件。"
            return True
        except BaseException:
            self._index_unresolved = True
            self._index_status = {
                "state": "unknown", "bodyAuthorized": False,
                "fileCount": 0, "textBytes": 0,
                "reason": "正文授权写入结果未能回验；资料读取和后续写入已锁定。",
            }
            self._status = "正文授权结果未知；已阻止建立索引，请只读复核或放弃本次实验。"
            return False

    def cancel_index_confirmation(self, token: str) -> bool:
        self._assert_owner()
        if token and token == self._index_intent.get("token"):
            self._index_intent = {}
            self._status = "已取消确认；授权和正文索引均未改变。"
            return True
        return False

    def _submit_index_job(
        self, kind: str, callback, *, cancel_event: threading.Event | None = None,
    ) -> bool:
        self._assert_owner()
        self._assert_not_busy()
        if self._closing_requested:
            self._status = "私人资料会话正在关闭；已阻止新的索引操作。"
            return False
        self._index_generation += 1
        self._index_job_generation = self._index_generation
        self._index_job_kind = kind
        self._index_job_alias = self._index_selected_alias
        self._index_cancel_event = cancel_event
        self._index_busy = True
        self._index_future = self._executor.submit(callback)
        self._status = {
            "status": "正在核验本地索引状态；核验可能清理已失效缓存。",
            "build": "正在逐项读取授权的合成资料；最多处理 1000 个文件且每个不超过 1 MiB。",
            "search": "正在本地搜索已授权索引；查询词不会写入任务、审计或日志。",
            "revoke": "正在撤销授权并清除该目录索引缓存。",
            "revoke_directory": "目录搜索权限已撤回；正在核验并清除正文缓存。",
        }.get(kind, "正在执行本地资料操作。")
        return True

    def refresh_index_status(self) -> bool:
        self._assert_owner()
        self._assert_not_busy()
        alias = self._index_selected_alias
        try:
            directory_id = self._authorized_directory_id(alias)
            if directory_id is None:
                self._index_status = {
                    "state": "not_authorized", "bodyAuthorized": False,
                    "fileCount": 0, "textBytes": 0,
                    "reason": "正文授权不可用；未返回任何索引内容。",
                }
                self._status = "目录搜索授权未开启；没有读取正文。"
                return True
        except KnowledgeLabError as exc:
            self._index_status = {
                "state": "blocked", "bodyAuthorized": False,
                "fileCount": 0, "textBytes": 0, "reason": exc.public_message,
            }
            self._status = exc.public_message
            return False
        return self._submit_index_job("status", lambda: self._service.index_status(directory_id))

    def start_index_build(self) -> bool:
        self._assert_owner()
        self._assert_not_busy()
        self._assert_mutation_allowed()
        alias = self._index_selected_alias
        try:
            directory_id = self._authorized_directory_id(alias)
            if directory_id is None:
                raise KnowledgeLabError("directory_permission", "请先完成第一层目录搜索授权。")
            self._validate_fixed_root(alias)
            event = threading.Event()
            return self._submit_index_job(
                "build", lambda: self._service.build_index(
                    directory_id, user_requested=True, cancel_event=event,
                ), cancel_event=event,
            )
        except KnowledgeLabError as exc:
            self._status = exc.public_message
            return False

    def cancel_index_build(self) -> bool:
        self._assert_owner()
        if not self._index_busy or self._index_job_kind != "build" or self._index_cancel_event is None:
            return False
        self._index_cancel_event.set()
        self._index_status["reason"] = "已请求取消；当前有界读取完成前不会声明已停止。"
        self._status = "取消请求已发出；等待当前文件读取安全结束，已写入部分内容会标记为不完整。"
        return True

    def search_index(self, query: str) -> bool:
        self._assert_owner()
        self._assert_not_busy()
        self._assert_mutation_allowed()
        if not isinstance(query, str) or len(query) > MAX_QUERY_CHARS:
            self._status = "本地查询最多 120 个字符；没有保存查询词。"
            return False
        alias = self._index_selected_alias
        try:
            directory_id = self._authorized_directory_id(alias)
            if directory_id is None:
                raise KnowledgeLabError("directory_permission", "目录搜索权限已撤回；没有返回缓存正文。")
        except KnowledgeLabError as exc:
            self._index_results.clear()
            self._status = exc.public_message
            return False
        if not bool(self._index_status.get("bodyAuthorized")):
            self._index_results.clear()
            self._status = "正文搜索需要第二层独立授权；查询尚未发送给索引服务。"
            return False
        self._index_query = query
        self._index_results.clear()
        self._index_generation += 1
        generation = self._index_generation
        self._index_job_generation = generation
        self._index_job_kind = "search"
        self._index_job_alias = alias
        self._index_busy = True
        self._index_future = self._executor.submit(
            self._service.search_index, directory_id, query, MAX_INDEX_RESULTS,
        )
        self._status = "正在本地搜索已授权正文；搜索词不会写入任务、权限审计、诊断或日志。"
        return True

    def revoke_index_body_consent(self) -> bool:
        self._assert_owner()
        self._assert_not_busy()
        self._assert_mutation_allowed()
        alias = self._index_selected_alias
        directory_id = self._index_directory_ids.get(alias)
        if directory_id is None:
            self._status = "该目录没有正文索引授权；无需清理缓存。"
            return False
        self._index_results.clear()
        self._index_generation += 1
        self._index_unresolved = True

        def revoke_and_verify():
            removed = self._service.disable_indexing(directory_id)
            if not self._service.initialized:
                return {"removed": bool(removed), "cacheRows": 0}
            connection = sqlite3.connect(self._database_path, timeout=2.0)
            try:
                row = connection.execute(
                    "SELECT COUNT(*) FROM indexed_text_files WHERE directory_id=?", (directory_id,),
                ).fetchone()
                return {"removed": bool(removed), "cacheRows": int(row[0])}
            finally:
                connection.close()

        return self._submit_index_job("revoke", revoke_and_verify)

    def revoke_index_directory_search(self) -> bool:
        self._assert_owner()
        self._assert_not_busy()
        self._assert_mutation_allowed()
        alias = self._index_selected_alias
        directory_id = self._index_directory_ids.get(alias)
        if directory_id is None or self._tasks is None:
            self._status = "该目录尚无第一层搜索权限。"
            return False
        try:
            self._tasks.set_file_directory_grant(
                directory_id, "file.search", "filesystem.search", False,
            )
            grant = self._tasks.store.file_directory_grant(
                directory_id, "file.search", "filesystem.search",
            )
            if grant is None or bool(grant["enabled"]):
                self._index_unresolved = True
                self._status = "目录搜索撤权未能回读；资料访问保持锁定。"
                return False
            self._index_unresolved = True
        except BaseException:
            self._index_unresolved = True
            self._status = "目录搜索撤权结果未知；正文访问保持锁定。"
            return False
        self._index_results.clear()

        def revoke_cache():
            removed = self._service.disable_indexing(directory_id)
            count = 0
            if self._service.initialized:
                connection = sqlite3.connect(self._database_path, timeout=2.0)
                try:
                    count = int(connection.execute(
                        "SELECT COUNT(*) FROM indexed_text_files WHERE directory_id=?", (directory_id,),
                    ).fetchone()[0])
                finally:
                    connection.close()
            return {"removed": bool(removed), "cacheRows": count}
        return self._submit_index_job("revoke_directory", revoke_cache)

    def finish_index_job(self, generation: int, future: Future) -> bool:
        self._assert_owner()
        if future is not self._index_future:
            return False
        kind = self._index_job_kind
        alias = self._index_job_alias
        self._index_future = None
        self._index_busy = False
        self._index_cancel_event = None
        try:
            result = future.result()
        except BaseException:
            if generation == self._index_generation and alias == self._index_selected_alias:
                self._index_unresolved = True
                self._index_results.clear()
                self._index_status = {
                    "state": "unknown", "bodyAuthorized": False,
                    "fileCount": 0, "textBytes": 0,
                    "reason": "本地资料操作异常；权限与缓存状态需重新核验。",
                }
                self._status = "本地资料操作失败或状态未知；已隐藏结果，避免展示陈旧缓存。"
            return False
        if generation != self._index_generation or alias != self._index_selected_alias or self._closed:
            return False
        if kind == "status":
            self._index_status = self._index_status_value(result)
            self._status = str(self._index_status["reason"])
        elif kind == "build":
            self._index_status = {
                "state": str(result.state), "bodyAuthorized": True,
                "fileCount": int(result.file_count), "textBytes": int(result.text_bytes),
                "indexedAt": str(result.indexed_at_utc or ""),
                "skippedCount": int(result.skipped_files),
                "reason": self._safe_index_reason(result.reason),
            }
            self._status = "索引完成。" if result.state == "complete" else "索引部分完成；可查看范围原因并主动更新。"
        elif kind == "search":
            self._index_status = {
                **self._index_status,
                "state": str(result.state),
                "bodyAuthorized": result.state not in {"not_indexed", "empty_query"},
            }
            safe_rows = []
            root = self._index_roots.get(alias)
            for hit in result.hits[:MAX_INDEX_RESULTS]:
                try:
                    path = Path(hit.source_path)
                    relative = path.relative_to(root).as_posix() if root else ""
                    parts = PurePosixPath(relative)
                    if not relative or parts.is_absolute() or ".." in parts.parts:
                        continue
                    safe_rows.append({
                        "fileName": str(hit.file_name)[:180],
                        "relativePath": relative[:300],
                        "snippet": str(hit.snippet)[:MAX_INDEX_SNIPPET_CHARS],
                    })
                except (OSError, ValueError, TypeError):
                    continue
            self._index_results = safe_rows
            self._index_status["reason"] = self._safe_index_reason(result.reason)
            self._status = f"本地搜索完成，共找到 {len(safe_rows)} 条匹配。"
        elif kind in {"revoke", "revoke_directory"}:
            removed = bool(result.get("removed"))
            clean = int(result.get("cacheRows", -1)) == 0
            if not clean:
                self._index_unresolved = True
                self._index_status = {
                    "state": "unknown", "bodyAuthorized": False,
                    "fileCount": 0, "textBytes": 0,
                    "reason": "撤权已发出，但缓存行数未核实为零；搜索保持阻断。",
                }
                self._status = "授权已撤回，缓存清理结果未知；正文搜索继续阻断。"
            else:
                self._index_status = {
                    "state": "not_authorized", "bodyAuthorized": False,
                    "fileCount": 0, "textBytes": 0,
                    "reason": "索引授权已撤回，缓存已核验清除。",
                }
                self._index_results.clear()
                self._index_unresolved = False
                self._status = "正文授权和该目录缓存已撤回；来源文件没有修改。"
                if kind == "revoke_directory":
                    self._index_status["reason"] = "目录搜索授权已撤回；正文索引缓存已清除。"
            if removed is False and clean:
                self._status = "没有有效索引授权；缓存已核验为空。"
        return True

    def verify_index_state(self) -> bool:
        self._assert_owner()
        if self._index_busy:
            self._status = "资料工作线程仍在运行；等待结束后再核验。"
            return False
        if not self._index_unresolved:
            return self.verify_uncertain() if self._uncertain else False
        alias = self._index_selected_alias
        try:
            directory_id = self._index_directory_ids.get(alias)
            if directory_id is None and self._tasks is not None:
                root = self._validate_fixed_root(alias)
                row = next((item for item in self._tasks.store.list_file_directories(limit=64)
                            if str(item.get("canonical_path", "")) == str(root.resolve(strict=True))), None)
                if row is not None:
                    directory_id = int(row["id"])
                    self._index_directory_ids[alias] = directory_id
            if directory_id is None or self._authorized_directory_id(alias) is None:
                self._index_status = {
                    "state": "not_authorized", "bodyAuthorized": False,
                    "fileCount": 0, "textBytes": 0,
                    "reason": "第一层授权不可用；资料内容保持隐藏。",
                }
                if self._service.initialized and directory_id is not None:
                    connection = sqlite3.connect(self._database_path, timeout=1.0)
                    try:
                        cached = int(connection.execute(
                            "SELECT COUNT(*) FROM indexed_text_files WHERE directory_id=?", (directory_id,),
                        ).fetchone()[0])
                    finally:
                        connection.close()
                    if cached:
                        self._index_status["state"] = "unknown"
                        self._index_status["reason"] = "权限已撤回但缓存仍存在；保持阻断，需重试受控清理。"
                        self._status = "第一层权限已撤回，但缓存事实尚未清除；操作继续锁定。"
                        return False
                self._index_unresolved = False
                self._status = "只读复核确认目录权限不可用且缓存为空；正文保持阻断。"
                return True
            status = self._service.index_status(directory_id)
            self._index_status = self._index_status_value(status)
            if self._service.initialized:
                connection = sqlite3.connect(self._database_path, timeout=1.0)
                try:
                    cached = int(connection.execute(
                        "SELECT COUNT(*) FROM indexed_text_files WHERE directory_id=?", (directory_id,),
                    ).fetchone()[0])
                finally:
                    connection.close()
                expected = int(status.file_count) if status is not None else 0
                if cached != expected:
                    raise KnowledgeLabError("index_cache_unknown", "索引缓存数量与授权状态不一致。")
            self._index_unresolved = False
            self._status = "资料索引状态已重新读取；后续操作仍需对应授权。"
            return True
        except BaseException:
            self._index_status["state"] = "unknown"
            self._index_status["reason"] = "只读权限和缓存复核仍失败；操作继续锁定。"
            self._status = "只读状态复核仍失败；操作继续锁定。"
            return False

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
        return self._search_busy or self._index_busy or self._clear_future is not None

    @property
    def unresolved(self) -> bool:
        return (self._uncertain or self._index_unresolved) and not self._abandoned_for_close

    @property
    def close_prompt(self) -> str:
        if self.busy:
            return "私人资料读取或索引工作仍在运行；关闭会先请求取消并等待有界操作安全结束。"
        if self.unresolved:
            return "仍有私人资料写入或权限结果未知。隔离数据库会保留到核验或明确放弃；关闭前请再次复核。"
        if self.dirty:
            return "仍有未保存闪记草稿；请明确放弃草稿或返回编辑。"
        return ""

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
        if self.busy:
            raise KnowledgeLabError("busy", "本地资料操作仍在运行；请等待其安全结束。")

    def _assert_mutation_allowed(self) -> None:
        if self._closing_requested:
            self._status = "私人资料会话正在关闭；已阻止新的读取或写入。"
            raise KnowledgeLabError("closing", self._status)
        if self._uncertain or self._index_unresolved:
            self._status = "上次私人资料操作结果仍需核验；后续写入和正文读取已锁定。"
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
        """Read one bounded confirmation snapshot without per-note connection churn.

        V1 remains the only writer. This single read-only query is confined to the
        already validated private database and capped at the V1 500-note limit.
        """
        self._assert_store_path()
        expected_ids = {str(row.note_id) for row in summaries}
        connection = sqlite3.connect(self._database_path, timeout=2.0)
        connection.row_factory = sqlite3.Row
        try:
            rows = connection.execute(
                """SELECT note_id,title,tags_json,source_note,created_at_utc,updated_at_utc,body
                   FROM flash_notes ORDER BY updated_at_utc DESC,note_id LIMIT ?""",
                (MAX_FLASH_NOTES + 1,),
            ).fetchall()
            if len(rows) > MAX_FLASH_NOTES:
                raise KnowledgeLabError("capacity", "闪记数量超出安全预览上限；没有执行清空。")
            notes_by_id = {}
            from super_brain.personal_knowledge import FlashNote
            for row in rows:
                try:
                    tags_value = json.loads(str(row["tags_json"]))
                except (TypeError, ValueError, json.JSONDecodeError):
                    tags_value = []
                tags = tuple(tags_value) if isinstance(tags_value, list) and all(
                    isinstance(item, str) and len(item) <= MAX_NOTE_TAG_CHARS
                    for item in tags_value[:MAX_NOTE_TAGS]
                ) and len(tags_value) <= MAX_NOTE_TAGS else ()
                note_id = str(row["note_id"])
                notes_by_id[note_id] = FlashNote(
                    note_id, str(row["title"]), tags, str(row["source_note"]),
                    str(row["created_at_utc"]), str(row["updated_at_utc"]), str(row["body"]),
                )
        except KnowledgeLabError:
            raise
        except (OSError, sqlite3.Error, TypeError, ValueError):
            raise KnowledgeLabError("database_read", "私人闪记快照暂时无法核验；没有执行清空。") from None
        finally:
            connection.close()
        if set(notes_by_id) != expected_ids:
            raise KnowledgeLabError("stale", "闪记集合已变化；没有执行本次操作。")
        self._capture_database_identity()
        return tuple(notes_by_id[str(row.note_id)] for row in summaries)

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
        if self.busy:
            if self._index_cancel_event is not None:
                self._index_cancel_event.set()
            self._index_generation += 1
            self._index_results.clear()
            self._status = "本地资料操作仍在结束；页面切换已阻止，结果不会覆盖其他选择。"
            return False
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
        self._index_generation += 1
        self._index_results.clear()
        self._index_query = ""
        self._index_intent = {}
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
        if self._closing_requested:
            self._status = "私人资料会话正在关闭；已阻止新的搜索。"
            return self._generation, None
        if self.busy:
            self._status = "本地资料读取、写入或索引仍在运行；请等待其安全结束。"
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
                # Preserve the exact user intent before entering a V1 mutator.
                # Any exception after this point may follow a committed write.
                self._uncertain = True
                self._unknown_intent = intent
                self._uncertain_receipt = {"kind": "delete", "outcome": "pending"}
                self._state = "unknown"
                mutation_started = True
                try:
                    returned = self._service.delete_note(intent.target_id)
                    self._uncertain_receipt = {
                        "kind": "delete",
                        "outcome": "returned_true" if returned is True
                        else ("returned_false" if returned is False else "returned_other"),
                    }
                except BaseException:
                    returned = None
                    self._uncertain_receipt = {"kind": "delete", "outcome": "raised"}
                self._capture_database_identity()
                remaining = self._summaries()
                absent = self._service.get_note(intent.target_id) is None
                if returned is True and absent and self._complete_delete(intent, remaining):
                    self._uncertain = False
                    self._unknown_intent = None
                    self._uncertain_receipt = None
                    return True
                if self._same_summaries(remaining, intent.summaries) and not absent:
                    self._uncertain = False
                    self._unknown_intent = None
                    self._uncertain_receipt = None
                    self._state = "ready"
                    self._status = "删除未完成；原数据库记录仍在。"
                    return False
                self._uncertain = True
                self._unknown_intent = intent
                self._state = "unknown"
                self._status = "删除结果或因果无法确认；后续写入已锁定。"
                return False
            self._uncertain = True
            self._unknown_intent = intent
            self._uncertain_receipt = {"kind": "clear", "outcome": "pending"}
            self._clear_intent = intent
            self._state = "unknown"
            try:
                self._clear_future = self._executor.submit(self._run_confirmed_clear, intent)
            except BaseException:
                self._clear_intent = None
                self._clear_future = None
                self._uncertain = False
                self._unknown_intent = None
                self._uncertain_receipt = None
                self._state = "ready"
                self._status = "清空工作无法启动；闪记仍保留。"
                return False
            self._status = "已提交清空；正在后台处理并回读核验，完成前不会宣称成功。"
            return True
        except BaseException as exc:
            if locals().get("mutation_started", False):
                self._uncertain = True
                self._unknown_intent = intent
                self._state = "unknown"
                self._status = "删除或清空可能已经写入，但结果回读失败；已锁定后续写入，请只读复核。"
            else:
                self._status = self._safe_error(exc, "删除结果无法核验；请勿重复提交。")
            return False

    def finish_clear(self, future: Future) -> bool:
        """Verify a confirmed bulk clear after its worker returns; never block the UI."""
        self._assert_owner()
        if future is not self._clear_future:
            return False
        intent = self._clear_intent
        self._clear_future = None
        self._clear_intent = None
        if intent is None:
            self._uncertain = True
            self._state = "unknown"
            self._status = "清空工作已结束但确认锚点缺失；写入保持锁定。"
            return False
        try:
            worker_result = future.result()
            outcome = str(worker_result.get("outcome", "unknown"))
            if outcome == "changed_before_write":
                self._uncertain = False
                self._unknown_intent = None
                self._uncertain_receipt = None
                self._state = "conflict"
                self._status = "清空确认前闪记内容已变化；没有执行清空，请重新核对。"
                return False
            if outcome == "preflight_failed":
                self._uncertain = False
                self._unknown_intent = None
                self._uncertain_receipt = None
                self._state = "error"
                self._status = "清空前的只读核验失败；没有调用删除操作，请检查隔离资料库。"
                return False
            if outcome == "raised":
                self._uncertain_receipt = {"kind": "clear", "outcome": "raised"}
                try:
                    current = self._summaries()
                    full = self._full_snapshot(current)
                    if tuple(map(_note_value, full)) == tuple(map(_note_value, intent.full_notes)):
                        self._uncertain = False
                        self._unknown_intent = None
                        self._uncertain_receipt = None
                        self._state = "ready"
                        self._status = "清空操作未改变记录；原闪记仍保留。"
                        return False
                except BaseException:
                    pass
                self._uncertain = True
                self._unknown_intent = intent
                self._state = "unknown"
                self._status = "清空返回异常且结果不一致或无法核验；写入保持锁定。"
                return False
            if outcome != "returned":
                raise RuntimeError("unknown private clear worker outcome")
            returned_count = worker_result.get("count")
            self._uncertain_receipt = {"kind": "clear", "outcome": "returned", "count": returned_count}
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
                self._uncertain = False
                self._unknown_intent = None
                self._uncertain_receipt = None
                return True
            if tuple(map(_note_value, self._full_snapshot(remaining))) == tuple(map(_note_value, intent.full_notes)):
                self._uncertain = False
                self._unknown_intent = None
                self._uncertain_receipt = None
                self._state = "ready"
                self._status = "清空未完成；原闪记均仍在。"
                return False
        except BaseException:
            self._uncertain = True
            self._unknown_intent = intent
            self._state = "unknown"
            self._status = "清空已提交或可能已提交，但回读失败；写入保持锁定，请只读复核。"
            return False
        self._uncertain = True
        self._unknown_intent = intent
        self._state = "unknown"
        self._status = "清空结果未知；写入已锁定，请只读复核。"
        return False

    def _run_confirmed_clear(self, intent: _Intent) -> dict[str, object]:
        """Recheck the captured full snapshot immediately before using the V1 writer."""
        try:
            current = self._full_snapshot(intent.summaries)
            if tuple(map(_note_value, current)) != tuple(map(_note_value, intent.full_notes)):
                return {"outcome": "changed_before_write"}
            self._assert_store_path()
        except BaseException:
            return {"outcome": "preflight_failed"}
        try:
            returned_count = self._service.clear_notes()
        except BaseException:
            return {"outcome": "raised"}
        return {"outcome": "returned", "count": returned_count}

    def verify_uncertain(self) -> bool:
        self._assert_owner()
        if self._index_unresolved:
            return self.verify_index_state()
        if not self._uncertain or self._unknown_intent is None:
            self._status = "当前没有待复核的写入结果。"
            return False
        intent = self._unknown_intent
        receipt = self._uncertain_receipt or {}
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
                    if receipt.get("kind") == "delete" and receipt.get("outcome") == "returned_true":
                        self._complete_delete(intent, remaining)
                        self._uncertain = False
                        self._unknown_intent = None
                        self._uncertain_receipt = None
                        self._status = "只读复核确认删除已提交且目标缺失；隔离数据库事实与本次操作回执一致。"
                        return True
                    self._status = "目标已不存在，但缺少与本次确认一致的删除回执；写入仍锁定。"
                    return False
                if self._same_summaries(remaining, intent.summaries):
                    self._status = "只读复核确认删除未发生；原记录仍保留。"
                    self._uncertain = False
                    self._unknown_intent = None
                    self._uncertain_receipt = None
                    return False
            if intent.kind == "clear":
                remaining = self._summaries()
                if not remaining:
                    if (receipt.get("kind") == "clear" and receipt.get("outcome") == "returned"
                            and receipt.get("count") == len(intent.full_notes)):
                        self._selected_id = None
                        self._selected_token = ""
                        self._baseline = None
                        self._draft = _Draft("", "", (), "")
                        self._new_id = None
                        self._replace_rows(())
                        self._uncertain = False
                        self._unknown_intent = None
                        self._uncertain_receipt = None
                        self._state = "empty"
                        self._status = "只读复核确认清空已提交且集合为空；记录数与本次回执一致。"
                        return True
                    self._status = "闪记集合为空，但缺少与本次确认一致的清空回执；写入仍锁定。"
                    return False
                full = self._full_snapshot(remaining)
                if tuple(map(_note_value, full)) == tuple(map(_note_value, intent.full_notes)):
                    self._uncertain = False
                    self._unknown_intent = None
                    self._uncertain_receipt = None
                    self._status = "只读复核确认清空未发生；原闪记仍保留。"
                    return False
        except BaseException:
            pass
        self._status = "结果仍未知；写入继续锁定，隔离数据库保持打开。"
        return False

    def prepare_close(self) -> bool:
        self._assert_owner()
        if self._closing_requested and self.busy:
            self._status = "正在取消并等待私人资料工作线程结束；资料库仍保持打开。"
            return False
        if self.busy:
            self.begin_shutdown()
            self._status = "正在取消并等待私人资料工作线程结束；关闭尚未获准。"
            return False
        if self.dirty and not self._abandoned_for_close:
            self._status = "仍有未保存闪记草稿；请先明确放弃草稿或返回编辑。"
            return False
        if self._abandoned_for_close:
            return True
        if not self.unresolved:
            return True
        self.verify_uncertain()
        return not self.unresolved

    def confirm_abandon_temporary_record(self) -> bool:
        self._assert_owner()
        if self.busy:
            self.begin_shutdown()
            self._status = "私人资料工作线程仍在退出；完成前不能清理隔离资料库。"
            return False
        if not self.unresolved and not self.dirty:
            return False
        self._abandoned_for_close = True
        self._status = "已明确放弃本次未核验操作或草稿；等待工作线程结束后清理隔离资料库。"
        return True

    def begin_shutdown(self) -> None:
        """Stop new private work and request cancellation without waiting."""
        self._assert_owner()
        if self._closed:
            return
        self._closing_requested = True
        self._page_active = False
        self._generation += 1
        future = self._future
        if future is not None:
            future.cancel()
        if self._clear_future is not None:
            self._clear_future.cancel()
        if self._index_cancel_event is not None and self._index_job_kind == "build":
            self._index_cancel_event.set()
        self._status = "正在取消或排空私人资料工作线程；临时数据库保持打开。"

    @property
    def shutdown_ready(self) -> bool:
        futures = (self._future, self._clear_future, getattr(self, "_index_future", None))
        return all(future is None or future.done() for future in futures)

    def close(self) -> bool:
        """Close only after explicit intent review and worker drain; never wait on UI thread."""
        if self._closed:
            return True
        self._assert_owner()
        if self.unresolved and not self._abandoned_for_close:
            self._status = "未核验写入证据仍待处理；拒绝关闭或清理私人资料库。"
            return False
        if self.dirty and not self._abandoned_for_close:
            self._status = "未保存草稿仍待处理；拒绝关闭私人资料库。"
            return False
        if not self.shutdown_ready:
            self.begin_shutdown()
            self._status = "工作线程尚未结束；拒绝关闭或清理私人资料库。"
            return False
        # A completed future no longer owns a V1 SQLite connection. Release its
        # result and executor references without waiting on the GUI thread.
        for name in ("_future", "_clear_future", "_index_future"):
            future = getattr(self, name, None)
            if future is not None and future.done():
                try:
                    future.result()
                except BaseException:
                    pass
                setattr(self, name, None)
        self._closed = True
        self._closing_requested = True
        self._generation += 1
        self._executor.shutdown(wait=False, cancel_futures=True)
        self._search_busy = False
        self._rows.clear()
        self._token_to_id.clear()
        self._intent = None
        self._clear_intent = None
        self._index_intent = {}
        self._index_results.clear()
        if self._abandoned_for_close:
            self._unknown_intent = None
            self._uncertain_receipt = None
            self._uncertain = False
        self._draft = _Draft("", "", (), "")
        self._baseline = None
        self._selected_id = None
        self._selected_token = ""
        return True


def create_isolated_knowledge_adapter(workspace_core: Any) -> PersonalKnowledgeLabAdapter:
    """Bind private storage to the current owner-created isolated WorkspaceCore."""
    root = workspace_core.isolated_root
    main_database_path = workspace_core.isolated_database_path
    if root is None or main_database_path is None or workspace_core.tasks is None:
        raise KnowledgeLabError("owner_missing", "隔离会话资源不可用；闪记保持停用。")
    adapter = PersonalKnowledgeLabAdapter.from_isolated_paths(
        root, main_database_path, tasks=workspace_core.tasks,
    )
    adapter.attach_fixed_index_lab(workspace_core.tasks)
    workspace_core.register_resource_closer(adapter.close)
    return adapter
