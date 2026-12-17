"""Explicit local flash notes and separately authorized bounded text indexing.

Private note bodies and indexed text live only in a lazily-created, independent
SQLite database. This module never writes private content to the main task/audit
database and performs no background scan or clipboard polling.
"""

from __future__ import annotations

import json
import os
import sqlite3
import stat
import threading
import unicodedata
import uuid
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Iterator, Mapping

from .authorization_lock import AuthorizationLockTimeout, FileAuthorizationMutex
from .file_operations import (
    DirectoryIdentity,
    FileSearchOptions,
    FileIdentity,
    FileSafetyError,
    _assert_no_reparse_components,
    _is_cloud_sync_directory,
    _is_cloud_placeholder_stat,
    _is_reparse_stat,
    _stat_for_windows_handle,
    file_identity,
    search_directory,
    validate_authorized_directory,
    validate_file_in_directory,
)
from .permissions import PermissionDenied, PermissionService
from .applications import ApplicationRegistry
from .skills import SkillRegistry
from .storage import LocalStore


PERSONAL_SCHEMA_VERSION = 3
MAX_NOTE_BODY_BYTES = 64 * 1024
MAX_NOTE_TITLE_CHARS = 160
MAX_NOTE_TAGS = 20
MAX_NOTE_TAG_CHARS = 50
MAX_NOTE_SOURCE_CHARS = 1000
MAX_FLASH_NOTES = 500
MAX_TEXT_FILE_BYTES = 1 * 1024 * 1024
MAX_INDEXED_FILES = 1000
MAX_INDEXED_TEXT_BYTES = 20 * 1024 * 1024
MAX_INDEX_DEPTH = 4
MAX_INDEX_ENTRIES = 5000
MAX_INDEX_RESULTS = 100
MAX_QUERY_CHARS = 120
MAX_SNIPPET_CHARS = 240
_SUPPORTED_SUFFIXES = {".txt", ".md", ".csv"}


class PersonalKnowledgeError(RuntimeError):
    """User-safe failure category; exception text never includes private text."""

    def __init__(self, category: str, message: str) -> None:
        super().__init__(message)
        self.category = category


@dataclass(frozen=True)
class FlashNote:
    note_id: str
    title: str
    tags: tuple[str, ...]
    source_note: str
    created_at_utc: str
    updated_at_utc: str
    body: str = field(repr=False)


@dataclass(frozen=True)
class FlashNoteSummary:
    note_id: str
    title: str
    tags: tuple[str, ...]
    updated_at_utc: str


@dataclass(frozen=True)
class DirectoryIndexStatus:
    directory_id: int
    state: str
    indexed_at_utc: str | None
    file_count: int
    text_bytes: int
    reason: str = ""


@dataclass(frozen=True)
class IndexBuildResult:
    directory_id: int
    state: str
    indexed_at_utc: str | None
    file_count: int
    text_bytes: int
    skipped_files: int
    reason: str = ""


@dataclass(frozen=True)
class IndexedSearchHit:
    directory_id: int
    file_name: str
    source_path: str = field(repr=False)
    snippet: str = field(repr=False)
    indexed_at_utc: str
    identity: FileIdentity = field(repr=False)


@dataclass(frozen=True)
class IndexedSearchResult:
    directory_id: int
    state: str
    hits: tuple[IndexedSearchHit, ...]
    reason: str = ""


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _utf8_size(value: str) -> int:
    try:
        return len(value.encode("utf-8", errors="strict"))
    except UnicodeEncodeError as exc:
        raise PersonalKnowledgeError("invalid_text", "文本包含无法安全保存的字符。") from exc


def _size_label(byte_count: int) -> str:
    mib = 1024 * 1024
    kib = 1024
    if byte_count % mib == 0:
        return f"{byte_count // mib} MiB"
    if byte_count % kib == 0:
        return f"{byte_count // kib} KiB"
    return f"{byte_count} 字节"


def _clean_title(value: str) -> str:
    if not isinstance(value, str):
        raise PersonalKnowledgeError("invalid_note", "标题格式无效。")
    title = value.strip()
    if not title or len(title) > MAX_NOTE_TITLE_CHARS:
        raise PersonalKnowledgeError("invalid_note", "标题不能为空，且长度不能超过 160 个字符。")
    if any(ord(character) < 32 for character in title):
        raise PersonalKnowledgeError("invalid_note", "标题包含不支持的控制字符。")
    return title


def _clean_tags(values: tuple[str, ...] | list[str]) -> tuple[str, ...]:
    if not isinstance(values, (tuple, list)) or len(values) > MAX_NOTE_TAGS:
        raise PersonalKnowledgeError("invalid_note", "标签最多 20 个。")
    tags: list[str] = []
    for value in values:
        if not isinstance(value, str):
            raise PersonalKnowledgeError("invalid_note", "标签格式无效。")
        tag = value.strip()
        if not tag:
            continue
        if len(tag) > MAX_NOTE_TAG_CHARS or any(ord(character) < 32 for character in tag):
            raise PersonalKnowledgeError("invalid_note", "单个标签不能为空或超过 50 个字符。")
        if tag not in tags:
            tags.append(tag)
    return tuple(tags)


def _safe_source_note(value: str) -> str:
    if not isinstance(value, str) or len(value) > MAX_NOTE_SOURCE_CHARS:
        raise PersonalKnowledgeError("invalid_note", "来源说明不能超过 1000 个字符。")
    if any(ord(character) < 32 and character not in "\t\n\r" for character in value):
        raise PersonalKnowledgeError("invalid_note", "来源说明包含不支持的控制字符。")
    _utf8_size(value)
    return value.strip()


def _safe_connection(path: Path, *, create: bool) -> sqlite3.Connection:
    if create:
        path.parent.mkdir(parents=True, exist_ok=True)
    elif not path.exists():
        raise PersonalKnowledgeError("not_initialized", "私人资料库尚未创建。")
    try:
        if path.exists():
            info = path.lstat()
            if (stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode)
                    or _is_reparse_stat(info) or info.st_nlink != 1):
                raise PersonalKnowledgeError("unsafe_database", "私人资料库文件类型或链接状态不安全，已拒绝打开。")
        connection = sqlite3.connect(path, timeout=1.0)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout = 1000")
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA secure_delete = ON")
        connection.execute("PRAGMA journal_mode = DELETE")
        if os.name != "nt":
            try:
                os.chmod(path, 0o600)
            except OSError:
                connection.close()
                raise PersonalKnowledgeError("database_access", "无法设置私人资料库的本地文件权限。")
        return connection
    except PersonalKnowledgeError:
        raise
    except sqlite3.OperationalError as exc:
        category = "database_busy" if "locked" in str(exc).casefold() or "busy" in str(exc).casefold() else "database_open"
        raise PersonalKnowledgeError(category, "私人资料库暂时不可用；请稍后重试。") from None
    except (OSError, sqlite3.Error):
        raise PersonalKnowledgeError("database_open", "私人资料库无法安全打开。") from None


@contextmanager
def _transaction(connection: sqlite3.Connection) -> Iterator[None]:
    connection.execute("BEGIN IMMEDIATE")
    try:
        yield
    except BaseException:
        connection.rollback()
        raise
    else:
        connection.commit()


def _decode_tags(raw: object) -> tuple[str, ...]:
    try:
        value = json.loads(str(raw))
        if isinstance(value, list) and len(value) <= MAX_NOTE_TAGS and all(
            isinstance(item, str) and len(item) <= MAX_NOTE_TAG_CHARS for item in value
        ):
            return tuple(value)
    except (TypeError, ValueError, json.JSONDecodeError):
        pass
    return ()


class PersonalKnowledgeService:
    """Lazy, offline notes and opt-in text cache, isolated from main schema v12."""

    def __init__(self, main_database_path: Path, data_dir: Path) -> None:
        self.main_database_path = Path(main_database_path)
        self.database_path = Path(data_dir) / "personal-knowledge.sqlite3"
        if (self.main_database_path.resolve(strict=False)
                == self.database_path.resolve(strict=False)):
            raise PersonalKnowledgeError(
                "database_path_conflict", "私人资料库路径与主业务数据库冲突；未打开或修改数据库。",
            )

    @property
    def initialized(self) -> bool:
        return self.database_path.exists()

    def _initialize(self, connection: sqlite3.Connection) -> None:
        version = int(connection.execute("PRAGMA user_version").fetchone()[0])
        if version > PERSONAL_SCHEMA_VERSION:
            raise PersonalKnowledgeError("database_newer", "私人资料库版本高于当前程序支持范围，未修改数据。")
        if version == PERSONAL_SCHEMA_VERSION:
            return
        if version in {1, 2}:
            consent_columns = {
                str(row[1]) for row in connection.execute("PRAGMA table_info(directory_index_consents)")
            }
            required = {
                "directory_id", "canonical_path", "directory_identity_json", "state",
                "indexed_at_utc", "file_count", "text_bytes", "reason",
            }
            if not required.issubset(consent_columns):
                raise PersonalKnowledgeError("database_unversioned", "旧版私人资料库结构无法安全升级，未修改原有数据。")
            try:
                # Older private schemas did not bind second-layer consent to a
                # particular first-layer authorization revision. Migrate
                # conservatively to root-only scope; recursive use needs fresh
                # explicit consent and an audit high-water mark.
                with _transaction(connection):
                    if "consent_recursive" not in consent_columns:
                        connection.execute(
                            """ALTER TABLE directory_index_consents
                               ADD COLUMN consent_recursive INTEGER NOT NULL DEFAULT 0
                               CHECK (consent_recursive IN (0,1))"""
                        )
                    if "first_layer_audit_id" not in consent_columns:
                        connection.execute(
                            """ALTER TABLE directory_index_consents
                               ADD COLUMN first_layer_audit_id INTEGER NOT NULL DEFAULT 0
                               CHECK (first_layer_audit_id >= 0)"""
                        )
                    connection.execute(f"PRAGMA user_version = {PERSONAL_SCHEMA_VERSION}")
                return
            except sqlite3.Error:
                raise PersonalKnowledgeError("database_migration", "私人资料库升级失败；原有记录未清空。") from None
        objects = connection.execute(
            "SELECT name FROM sqlite_master WHERE type IN ('table','index') AND name NOT LIKE 'sqlite_%'"
        ).fetchall()
        if objects:
            raise PersonalKnowledgeError("database_unversioned", "发现未识别的私人资料库结构，未覆盖已有数据。")
        try:
            with _transaction(connection):
                connection.execute(
                    """CREATE TABLE flash_notes (
                        note_id TEXT PRIMARY KEY,
                        title TEXT NOT NULL,
                        tags_json TEXT NOT NULL,
                        source_note TEXT NOT NULL,
                        body TEXT NOT NULL,
                        created_at_utc TEXT NOT NULL,
                        updated_at_utc TEXT NOT NULL,
                        CHECK (length(title) BETWEEN 1 AND 160),
                        CHECK (length(CAST(body AS BLOB)) <= 65536)
                    )"""
                )
                connection.execute(
                    "CREATE INDEX idx_flash_notes_updated ON flash_notes(updated_at_utc DESC, note_id)"
                )
                connection.execute(
                    """CREATE TABLE directory_index_consents (
                        directory_id INTEGER PRIMARY KEY CHECK (directory_id > 0),
                        canonical_path TEXT NOT NULL,
                        directory_identity_json TEXT NOT NULL,
                        state TEXT NOT NULL CHECK (state IN ('never','building','complete','incomplete')),
                        indexed_at_utc TEXT,
                        file_count INTEGER NOT NULL DEFAULT 0 CHECK (file_count >= 0),
                        text_bytes INTEGER NOT NULL DEFAULT 0 CHECK (text_bytes >= 0),
                        reason TEXT NOT NULL DEFAULT '',
                        consent_recursive INTEGER NOT NULL DEFAULT 0 CHECK (consent_recursive IN (0,1)),
                        first_layer_audit_id INTEGER NOT NULL DEFAULT 0 CHECK (first_layer_audit_id >= 0)
                    )"""
                )
                connection.execute(
                    """CREATE TABLE indexed_text_files (
                        directory_id INTEGER NOT NULL REFERENCES directory_index_consents(directory_id) ON DELETE CASCADE,
                        relative_path TEXT NOT NULL,
                        file_name TEXT NOT NULL,
                        body TEXT NOT NULL,
                        identity_json TEXT NOT NULL,
                        file_size INTEGER NOT NULL CHECK (file_size >= 0),
                        modified_ns INTEGER NOT NULL,
                        indexed_at_utc TEXT NOT NULL,
                        PRIMARY KEY(directory_id, relative_path),
                        CHECK (length(CAST(body AS BLOB)) <= 1048576)
                    )"""
                )
                connection.execute("CREATE INDEX idx_indexed_text_name ON indexed_text_files(directory_id, file_name)")
                connection.execute(f"PRAGMA user_version = {PERSONAL_SCHEMA_VERSION}")
        except sqlite3.Error:
            raise PersonalKnowledgeError("database_initialize", "私人资料库初始化失败；原有文件未被清空。") from None

    def _connect(self, *, create: bool = False) -> sqlite3.Connection:
        connection = _safe_connection(self.database_path, create=create)
        version = int(connection.execute("PRAGMA user_version").fetchone()[0])
        if create or version != PERSONAL_SCHEMA_VERSION:
            try:
                self._initialize(connection)
            except BaseException:
                connection.close()
                raise
        elif int(connection.execute("PRAGMA user_version").fetchone()[0]) != PERSONAL_SCHEMA_VERSION:
            connection.close()
            raise PersonalKnowledgeError("database_version", "私人资料库版本未知或尚未初始化。")
        return connection

    def _open_for_write(self) -> sqlite3.Connection:
        return self._connect(create=True)

    @contextmanager
    def _authorization_session(self):
        """Open one permission facade for an explicit foreground operation."""
        store = LocalStore(self.main_database_path)
        permissions = PermissionService(
            store, SkillRegistry(store), ApplicationRegistry(store),
        )
        try:
            yield store, permissions
        finally:
            store.close()

    def list_notes(self, limit: int = MAX_FLASH_NOTES) -> tuple[FlashNoteSummary, ...]:
        if not 1 <= int(limit) <= MAX_FLASH_NOTES:
            raise ValueError("笔记列表上限无效")
        if not self.initialized:
            return ()
        connection = self._connect()
        try:
            rows = connection.execute(
                "SELECT note_id,title,tags_json,updated_at_utc FROM flash_notes "
                "ORDER BY updated_at_utc DESC,note_id LIMIT ?", (limit,),
            ).fetchall()
            return tuple(FlashNoteSummary(
                str(row["note_id"]), str(row["title"]), _decode_tags(row["tags_json"]),
                str(row["updated_at_utc"]),
            ) for row in rows)
        except sqlite3.Error:
            raise PersonalKnowledgeError("database_read", "私人笔记暂时无法读取。") from None
        finally:
            connection.close()

    def get_note(self, note_id: str) -> FlashNote | None:
        if not self.initialized:
            return None
        connection = self._connect()
        try:
            row = connection.execute("SELECT * FROM flash_notes WHERE note_id = ?", (note_id,)).fetchone()
            if row is None:
                return None
            return FlashNote(
                str(row["note_id"]), str(row["title"]), _decode_tags(row["tags_json"]),
                str(row["source_note"]), str(row["created_at_utc"]),
                str(row["updated_at_utc"]), str(row["body"]),
            )
        except sqlite3.Error:
            raise PersonalKnowledgeError("database_read", "私人笔记暂时无法读取。") from None
        finally:
            connection.close()

    def search_notes(self, query: str, limit: int = MAX_FLASH_NOTES) -> tuple[FlashNoteSummary, ...]:
        if not isinstance(query, str) or len(query) > MAX_QUERY_CHARS:
            raise PersonalKnowledgeError("invalid_query", "搜索词不能为空且不能超过 120 个字符。")
        needle = unicodedata.normalize("NFKC", query).casefold().strip()
        if not needle:
            return ()
        if not 1 <= int(limit) <= MAX_FLASH_NOTES:
            raise ValueError("笔记搜索上限无效")
        if not self.initialized:
            return ()
        connection = self._connect()
        try:
            # Bounded scan: 500 notes × 64 KiB maximum. No text is copied to the
            # main database or application logs.
            rows = connection.execute(
                "SELECT note_id,title,tags_json,body,updated_at_utc FROM flash_notes "
                "ORDER BY updated_at_utc DESC,note_id LIMIT ?", (MAX_FLASH_NOTES,),
            ).fetchall()
            output = []
            for row in rows:
                fields = (str(row["title"]), str(row["tags_json"]), str(row["body"]))
                if any(needle in unicodedata.normalize("NFKC", value).casefold() for value in fields):
                    output.append(FlashNoteSummary(
                        str(row["note_id"]), str(row["title"]), _decode_tags(row["tags_json"]),
                        str(row["updated_at_utc"]),
                    ))
                    if len(output) >= limit:
                        break
            return tuple(output)
        except sqlite3.Error:
            raise PersonalKnowledgeError("database_read", "私人笔记搜索暂时不可用。") from None
        finally:
            connection.close()

    def save_note(
        self, title: str, body: str, tags: tuple[str, ...] | list[str] = (),
        source_note: str = "", *, note_id: str | None = None,
    ) -> str:
        normalized_title = _clean_title(title)
        normalized_tags = _clean_tags(tags)
        normalized_source = _safe_source_note(source_note)
        if not isinstance(body, str) or _utf8_size(body) > MAX_NOTE_BODY_BYTES:
            raise PersonalKnowledgeError("note_too_large", "闪记正文最多 64 KiB。")
        connection = self._open_for_write()
        now = _utc_now()
        actual_id = note_id or str(uuid.uuid4())
        try:
            with _transaction(connection):
                current = connection.execute(
                    "SELECT created_at_utc FROM flash_notes WHERE note_id = ?", (actual_id,),
                ).fetchone()
                if current is None:
                    count = int(connection.execute("SELECT COUNT(*) FROM flash_notes").fetchone()[0])
                    if count >= MAX_FLASH_NOTES:
                        raise PersonalKnowledgeError("note_limit", "闪记数量已达到 500 条上限。")
                    created = now
                else:
                    created = str(current["created_at_utc"])
                connection.execute(
                    """INSERT INTO flash_notes
                       (note_id,title,tags_json,source_note,body,created_at_utc,updated_at_utc)
                       VALUES (?,?,?,?,?,?,?) ON CONFLICT(note_id) DO UPDATE SET
                       title=excluded.title,tags_json=excluded.tags_json,
                       source_note=excluded.source_note,body=excluded.body,
                       updated_at_utc=excluded.updated_at_utc""",
                    (actual_id, normalized_title, json.dumps(normalized_tags, ensure_ascii=False),
                     normalized_source, body, created, now),
                )
            return actual_id
        except PersonalKnowledgeError:
            raise
        except sqlite3.Error:
            raise PersonalKnowledgeError("database_write", "闪记保存失败；未写入主任务日志。") from None
        finally:
            connection.close()

    def delete_note(self, note_id: str) -> bool:
        if not self.initialized:
            return False
        connection = self._connect()
        try:
            with _transaction(connection):
                result = connection.execute("DELETE FROM flash_notes WHERE note_id = ?", (note_id,))
            return result.rowcount > 0
        except sqlite3.Error:
            raise PersonalKnowledgeError("database_write", "闪记删除失败。") from None
        finally:
            connection.close()

    def clear_notes(self) -> int:
        if not self.initialized:
            return 0
        connection = self._connect()
        try:
            with _transaction(connection):
                count = int(connection.execute("SELECT COUNT(*) FROM flash_notes").fetchone()[0])
                connection.execute("DELETE FROM flash_notes")
            return count
        except sqlite3.Error:
            raise PersonalKnowledgeError("database_write", "清空闪记失败。") from None
        finally:
            connection.close()

    def enable_indexing(self, directory_id: int, *, user_confirmed: bool = False) -> None:
        if not user_confirmed:
            raise PersonalKnowledgeError("confirmation_required", "启用正文索引需要明确的本次确认。")
        connection = self._open_for_write()
        try:
            with self._authorization_session() as session:
                with self._authorized_scope(directory_id, session=session) as (root, recursive, main_guard):
                    if _is_cloud_sync_directory(root):
                        raise PersonalKnowledgeError("unsupported_directory", "不支持对云同步目录建立本地正文索引。")
                    _, identity = validate_authorized_directory(str(root))
                    # Bind private body consent to the current authorization
                    # history. Any later directory permission mutation will
                    # invalidate this consent, including a narrow-then-expand
                    # sequence that happens between private-index calls.
                    audit_marker = int(main_guard.execute(
                        "SELECT COALESCE(MAX(id),0) FROM permission_audit"
                    ).fetchone()[0])
                    with _transaction(connection):
                        connection.execute("DELETE FROM directory_index_consents WHERE directory_id = ?", (directory_id,))
                        connection.execute(
                            """INSERT INTO directory_index_consents
                               (directory_id,canonical_path,directory_identity_json,state,consent_recursive,
                                first_layer_audit_id)
                               VALUES (?,?,?,'never',?,?)""",
                            (directory_id, str(root), json.dumps(identity.as_dict(), sort_keys=True),
                             int(recursive), audit_marker),
                        )
        except PersonalKnowledgeError:
            raise
        except PermissionDenied:
            raise PersonalKnowledgeError("file_permission", "现有文件搜索技能或目录授权无效；未启用正文索引。") from None
        except AuthorizationLockTimeout:
            raise PersonalKnowledgeError("authorization_busy", "文件授权正在变更；请稍后重试。") from None
        except sqlite3.Error:
            raise PersonalKnowledgeError("database_write", "正文索引授权状态未能保存。") from None
        finally:
            connection.close()

    def disable_indexing(self, directory_id: int) -> bool:
        """Revoke second-layer consent and delete its text cache in one transaction."""
        if not self.initialized:
            return False
        connection = None
        try:
            # Share the existing cross-process authorization boundary with
            # each bounded source read and source-open handoff. Once this
            # revocation commits, no later index read can start under consent.
            with FileAuthorizationMutex(self.main_database_path).acquire(timeout_seconds=3.0):
                connection = self._connect()
                with _transaction(connection):
                    row = connection.execute(
                        "SELECT 1 FROM directory_index_consents WHERE directory_id = ?", (directory_id,),
                    ).fetchone()
                    connection.execute(
                        "DELETE FROM directory_index_consents WHERE directory_id = ?", (directory_id,),
                    )
                return row is not None
        except AuthorizationLockTimeout:
            raise PersonalKnowledgeError(
                "authorization_busy", "正文索引正在完成一个有界操作；撤权尚未提交，请稍后重试。",
            ) from None
        except sqlite3.Error:
            raise PersonalKnowledgeError("database_write", "索引授权撤销失败；缓存未确认清除。") from None
        finally:
            if connection is not None:
                connection.close()

    def index_status(self, directory_id: int) -> DirectoryIndexStatus | None:
        if not self.initialized:
            return None
        connection = self._connect()
        session = None
        try:
            auth_store = LocalStore(self.main_database_path)
            auth_permissions = PermissionService(
                auth_store, SkillRegistry(auth_store), ApplicationRegistry(auth_store),
            )
            session = (auth_store, auth_permissions)
            with self._authorized_scope(directory_id, session=session) as (root, recursive, main_guard):
                with _transaction(connection):
                    try:
                        consent = self._consent_row(connection, directory_id, root)
                    except PersonalKnowledgeError as exc:
                        if exc.category == "index_not_authorized":
                            return None
                        raise
                    self._reconcile_index_scope(
                        connection, directory_id, recursive, consent, main_guard,
                    )
                    row = connection.execute(
                        "SELECT * FROM directory_index_consents WHERE directory_id = ?", (directory_id,),
                    ).fetchone()
                    state = str(row["state"])
                    reason = str(row["reason"])
                    if state == "building":
                        state = "incomplete"
                        reason = "上次索引在完成前中断；请主动重新建立索引。"
                    return DirectoryIndexStatus(
                        directory_id, state, row["indexed_at_utc"], int(row["file_count"]),
                        int(row["text_bytes"]), reason,
                    )
        except PermissionDenied:
            self._revoke_stale_index(directory_id)
            return None
        except AuthorizationLockTimeout:
            raise PersonalKnowledgeError("authorization_busy", "文件授权正在变更；索引状态暂不可读。") from None
        except sqlite3.Error:
            raise PersonalKnowledgeError("database_read", "索引状态暂时无法读取。") from None
        finally:
            connection.close()
            if session is not None:
                session[0].close()

    @contextmanager
    def _authorized_scope(self, directory_id: int, *, session=None):
        """Hold the existing cross-process auth mutex and a short DB write gate.

        The permission check runs against the same transaction that prevents a
        completed revocation/skill-disable from racing a bounded file read.
        The caller must keep this scope to one file (at most 1 MiB) or metadata
        queries; no user approval wait or directory-wide lock is held.
        """
        if directory_id <= 0:
            raise PermissionDenied("invalid directory target")
        owned_session = session is None
        if session is None:
            store = LocalStore(self.main_database_path)
            permissions = PermissionService(
                store, SkillRegistry(store), ApplicationRegistry(store),
            )
        else:
            store, permissions = session
        guard: sqlite3.Connection | None = None
        try:
            with store.file_authorization_lock.acquire(timeout_seconds=3.0):
                guard = sqlite3.connect(self.main_database_path, timeout=1.0)
                guard.row_factory = sqlite3.Row
                guard.execute("PRAGMA busy_timeout = 1000")
                guard.execute("BEGIN IMMEDIATE")
                root, recursive = permissions.check_file_directory_in_transaction(
                    guard, "file.search", directory_id, "filesystem.search",
                )
                yield root, recursive, guard
                guard.commit()
        except BaseException:
            if guard is not None and guard.in_transaction:
                guard.rollback()
            raise
        finally:
            if guard is not None:
                guard.close()
            if owned_session:
                store.close()

    def _consent_row(self, connection: sqlite3.Connection, directory_id: int, root: Path) -> sqlite3.Row:
        row = connection.execute(
            "SELECT * FROM directory_index_consents WHERE directory_id = ?", (directory_id,),
        ).fetchone()
        if row is None:
            raise PersonalKnowledgeError("index_not_authorized", "该目录尚未单独同意读取正文；搜索没有返回内容。")
        try:
            stored_identity = DirectoryIdentity.from_mapping(json.loads(str(row["directory_identity_json"])))
            current_root, current_identity = validate_authorized_directory(str(root))
        except (TypeError, ValueError, OSError, FileSafetyError, json.JSONDecodeError):
            raise PersonalKnowledgeError("directory_unknown", "目录身份无法验证；正文搜索已停止。") from None
        if (str(row["canonical_path"]) != str(current_root)
                or stored_identity != current_identity):
            raise PersonalKnowledgeError("directory_changed", "授权目录已发生变化；正文索引需要重新确认。")
        return row

    @staticmethod
    def _is_nested_relative(relative_path: str) -> bool:
        # Stored paths are canonical POSIX-relative paths. Treat a backslash as
        # nested too, so malformed or old rows fail closed on every platform.
        return "/" in relative_path or "\\" in relative_path

    @classmethod
    def _purge_nested_cache(cls, connection: sqlite3.Connection, directory_id: int) -> int:
        rows = connection.execute(
            """SELECT relative_path FROM indexed_text_files WHERE directory_id=?
               AND (instr(relative_path,'/')>0 OR instr(relative_path,char(92))>0)""",
            (directory_id,),
        ).fetchall()
        if rows:
            connection.executemany(
                "DELETE FROM indexed_text_files WHERE directory_id=? AND relative_path=?",
                [(directory_id, str(row["relative_path"])) for row in rows],
            )
        return len(rows)

    def _reconcile_index_scope(
        self,
        connection: sqlite3.Connection,
        directory_id: int,
        current_recursive: bool,
        consent,
        authorization_connection: sqlite3.Connection | None = None,
    ) -> tuple[bool, str | None]:
        """Shrink cached scope on permission reduction and require re-consent to expand."""
        try:
            raw_scope = int(consent["consent_recursive"])
        except (KeyError, TypeError, ValueError, IndexError):
            raise PersonalKnowledgeError(
                "scope_unknown", "正文索引的授权范围无法验证；没有返回子目录内容，请重新确认。",
            ) from None
        if raw_scope not in (0, 1):
            raise PersonalKnowledgeError(
                "scope_unknown", "正文索引的授权范围记录无效；没有返回子目录内容，请重新确认。",
            )
        consent_recursive = bool(raw_scope)
        try:
            audit_marker = int(consent["first_layer_audit_id"])
        except (KeyError, TypeError, ValueError, IndexError):
            audit_marker = 0
        authorization_changed = (
            consent_recursive and self._first_layer_authorization_changed(
                authorization_connection, directory_id, audit_marker,
            )
        )
        if authorization_changed:
            # Never infer that a changed first-layer grant still matches an
            # earlier body-consent decision. This also catches False->True
            # toggles that occur without an intervening index operation.
            connection.execute(
                "UPDATE directory_index_consents SET consent_recursive=0 WHERE directory_id=?",
                (directory_id,),
            )
            consent_recursive = False
        allow_nested = bool(current_recursive and consent_recursive)
        purged = 0
        if not allow_nested:
            purged = self._purge_nested_cache(connection, directory_id)

        if consent_recursive and not current_recursive:
            # The first-layer grant was narrowed. Persist that narrowing so a
            # later expansion cannot revive the prior nested-text consent.
            connection.execute(
                "UPDATE directory_index_consents SET consent_recursive=0 WHERE directory_id=?",
                (directory_id,),
            )
            reason = "目录授权已收窄；子目录索引缓存已清理。恢复子目录索引前需重新明确同意。"
            connection.execute(
                "UPDATE directory_index_consents SET state='incomplete',reason=? WHERE directory_id=?",
                (reason, directory_id),
            )
            return False, reason
        if authorization_changed:
            reason = "目录授权在正文同意后发生变化；子目录缓存已清理，需重新明确同意。"
            connection.execute(
                "UPDATE directory_index_consents SET state='incomplete',reason=? WHERE directory_id=?",
                (reason, directory_id),
            )
            return False, reason
        if current_recursive and not consent_recursive:
            reason = "当前目录授权已包含子目录，但正文同意仅覆盖本层；需重新明确同意后才能索引子目录。"
            connection.execute(
                "UPDATE directory_index_consents SET state='incomplete',reason=? WHERE directory_id=?",
                (reason, directory_id),
            )
            return False, reason
        if purged:
            reason = "已清理超出当前正文授权范围的子目录缓存；请按当前范围重新索引。"
            connection.execute(
                "UPDATE directory_index_consents SET state='incomplete',reason=? WHERE directory_id=?",
                (reason, directory_id),
            )
            return False, reason
        return allow_nested, None

    @staticmethod
    def _first_layer_authorization_changed(
        authorization_connection: sqlite3.Connection | None,
        directory_id: int,
        audit_marker: int,
    ) -> bool:
        """Fail closed if a scoped file authorization changed after consent.

        The scan is bounded. If the audit marker is absent, malformed, or
        there are too many subsequent relevant records to inspect safely, the
        old recursive consent is invalidated and the user must confirm again.
        """
        if authorization_connection is None or audit_marker <= 0:
            return True
        try:
            current_marker = int(authorization_connection.execute(
                "SELECT COALESCE(MAX(id),0) FROM permission_audit"
            ).fetchone()[0])
            if current_marker < audit_marker:
                return True
            rows = authorization_connection.execute(
                """SELECT id,details_json FROM permission_audit
                   WHERE id>? AND action IN (
                       'file_directory_authorization','file_directory_grant_changed',
                       'file_directory_state_changed'
                   )
                   ORDER BY id LIMIT 257""",
                (audit_marker,),
            ).fetchall()
        except sqlite3.Error:
            return True
        if len(rows) > 256:
            return True
        for row in rows:
            try:
                details = json.loads(str(row["details_json"]))
                changed_directory_id = details.get("directory_id") if isinstance(details, dict) else None
                if type(changed_directory_id) is int and changed_directory_id == directory_id:
                    return True
            except (TypeError, ValueError, json.JSONDecodeError):
                # An unparseable scope-changing audit entry cannot safely be
                # assumed to refer to a different directory.
                return True
        return False

    def _revoke_stale_index(self, directory_id: int) -> None:
        if not self.initialized:
            return
        try:
            self.disable_indexing(directory_id)
        except PersonalKnowledgeError:
            # Search is already fail-closed. A busy cache remains inaccessible
            # until a later explicit retry can clear it.
            return

    def build_index(
        self,
        directory_id: int,
        *,
        user_requested: bool = False,
        cancel_event: threading.Event | None = None,
    ) -> IndexBuildResult:
        if not user_requested:
            raise PersonalKnowledgeError("manual_action_required", "建立或更新索引只能由用户主动启动。")
        cancel_event = cancel_event or threading.Event()
        connection = self._open_for_write()
        count = total_bytes = skipped = 0
        state = "incomplete"
        reason = "索引未完成。"
        indexed_at: str | None = None
        session = None
        scope_notice: str | None = None
        scope_requires_consent = False
        try:
            auth_store = LocalStore(self.main_database_path)
            auth_permissions = PermissionService(
                auth_store, SkillRegistry(auth_store), ApplicationRegistry(auth_store),
            )
            session = (auth_store, auth_permissions)
            with self._authorized_scope(directory_id, session=session) as (root, recursive, main_guard):
                with _transaction(connection):
                    consent = self._consent_row(connection, directory_id, root)
                    if str(consent["state"]) not in {"never", "complete", "incomplete", "building"}:
                        raise PersonalKnowledgeError("index_not_authorized", "目录索引授权状态未知。")
                    allow_nested, scope_notice = self._reconcile_index_scope(
                        connection, directory_id, recursive, consent, main_guard,
                    )
                    if recursive and not allow_nested:
                        scope_requires_consent = True
                    else:
                        connection.execute("DELETE FROM indexed_text_files WHERE directory_id = ?", (directory_id,))
                        connection.execute(
                            """UPDATE directory_index_consents SET state='building',indexed_at_utc=NULL,
                               file_count=0,text_bytes=0,reason='' WHERE directory_id=?""",
                            (directory_id,),
                        )
            if scope_requires_consent:
                raise PersonalKnowledgeError(
                    "scope_consent_required",
                    "文件授权现已包含子目录，但正文同意只覆盖本层；请重新明确同意后再建立索引。",
                )
            if _is_cloud_sync_directory(root):
                raise PersonalKnowledgeError("unsupported_directory", "不支持对云同步目录建立本地正文索引。")
            report = search_directory(
                directory_id, root, FileSearchOptions(sort_by="path"),
                cancel_event=cancel_event,
                max_depth=MAX_INDEX_DEPTH if recursive else 0,
                max_entries=MAX_INDEX_ENTRIES,
                max_results=MAX_INDEXED_FILES + 1,
                skip_cloud_sync=True,
                skip_cloud_placeholders=True,
                mark_depth_limited=recursive,
                return_all=True,
            )
            complete = not report.cancelled and not report.truncated and not report.errors
            issue_reasons: list[str] = []
            if scope_notice:
                issue_reasons.append(scope_notice)
            skipped += report.skipped_links
            if report.skipped_links:
                complete = False
                issue_reasons.append(
                    f"跳过 {report.skipped_links} 个链接、重解析点或不支持的云同步项目；范围不完整。"
                )
            if report.cancelled:
                issue_reasons.append("用户取消了索引；未标记为完整。")
            elif report.truncated:
                issue_reasons.append({
                    "depth_limit": f"扫描达到深度 {MAX_INDEX_DEPTH} 上限，未覆盖完整范围。",
                    "entry_limit": f"扫描达到 {MAX_INDEX_ENTRIES} 个目录项上限，未覆盖完整范围。",
                    "result_limit": f"扫描达到 {MAX_INDEXED_FILES} 个普通文件上限，未覆盖完整范围。",
                }.get(report.truncation_reason, "扫描达到资源限制，未覆盖完整范围。"))
            if report.errors:
                issue_reasons.append("部分目录无法读取或验证，索引范围不完整。")

            def add_issue(message: str) -> None:
                nonlocal complete
                complete = False
                if message not in issue_reasons:
                    issue_reasons.append(message)

            hits = report.hits[:MAX_INDEXED_FILES]
            if report.truncated and report.truncation_reason == "result_limit":
                skipped += max(0, len(report.hits) - MAX_INDEXED_FILES)
            for hit in hits:
                if cancel_event.is_set():
                    add_issue("用户取消了索引；未标记为完整。")
                    break
                candidate = Path(hit.path)
                if _is_cloud_sync_directory(candidate):
                    skipped += 1
                    add_issue("部分云同步目录文件未读取；索引范围不完整。")
                    continue
                if hit.extension.casefold() not in _SUPPORTED_SUFFIXES:
                    skipped += 1
                    continue
                try:
                    validate_file_in_directory(root, candidate)
                    info = candidate.lstat()
                    if _is_cloud_placeholder_stat(info):
                        skipped += 1
                        add_issue("部分云端占位文件未读取；索引范围不完整。")
                        continue
                    if int(info.st_size) > MAX_TEXT_FILE_BYTES:
                        skipped += 1
                        add_issue(
                            f"发现超过单文件 {_size_label(MAX_TEXT_FILE_BYTES)} 上限的文本；"
                            "为保持边界，索引在此停止。"
                        )
                        break
                    with self._authorized_scope(directory_id, session=session) as (current_root, current_recursive, main_guard):
                        if current_root != root or current_recursive != recursive:
                            raise PermissionDenied("directory authorization changed")
                        with _transaction(connection):
                            consent = self._consent_row(connection, directory_id, current_root)
                            allow_nested, scope_notice = self._reconcile_index_scope(
                                connection, directory_id, current_recursive, consent, main_guard,
                            )
                            if current_recursive and not allow_nested:
                                raise PersonalKnowledgeError(
                                    "scope_consent_required",
                                    scope_notice or "子目录授权发生变化；请重新明确同意后再索引。",
                                )
                            consent = connection.execute(
                                "SELECT * FROM directory_index_consents WHERE directory_id=?",
                                (directory_id,),
                            ).fetchone()
                            if str(consent["state"]) != "building":
                                raise PersonalKnowledgeError("index_not_authorized", "正文索引授权已撤销。")
                            expected_identity = file_identity(candidate)
                            raw = _read_file_no_reparse(current_root, candidate, expected_identity)
                            if b"\x00" in raw:
                                skipped += 1
                                add_issue("部分文件包含二进制数据，未纳入索引。")
                                continue
                            try:
                                text = raw.decode("utf-8-sig", errors="strict")
                            except UnicodeDecodeError:
                                skipped += 1
                                add_issue("部分文件不是有效 UTF-8，未纳入索引。")
                                continue
                            size = _utf8_size(text)
                            if total_bytes + size > MAX_INDEXED_TEXT_BYTES:
                                add_issue(
                                    f"索引达到 {_size_label(MAX_INDEXED_TEXT_BYTES)} 文本容量上限，"
                                    "未覆盖完整范围。"
                                )
                                break
                            relative = candidate.relative_to(root).as_posix()
                            rel = PurePosixPath(relative)
                            if rel.is_absolute() or ".." in rel.parts:
                                skipped += 1
                                add_issue("发现无法安全规范化的相对路径，索引未标记完整。")
                                continue
                            now = _utc_now()
                            connection.execute(
                                """INSERT INTO indexed_text_files
                                   (directory_id,relative_path,file_name,body,identity_json,
                                    file_size,modified_ns,indexed_at_utc)
                                   VALUES (?,?,?,?,?,?,?,?)""",
                                (directory_id, relative, hit.name, text,
                                 json.dumps(expected_identity.as_dict(), sort_keys=True),
                                 expected_identity.size, expected_identity.modified_ns, now),
                            )
                            total_bytes += size
                            count += 1
                except PersonalKnowledgeError:
                    raise
                except PermissionDenied:
                    raise
                except sqlite3.Error:
                    raise
                except (OSError, ValueError, FileSafetyError):
                    skipped += 1
                    add_issue("部分目录或文件无法读取或验证，索引范围不完整。")
            if cancel_event.is_set():
                add_issue("用户取消了索引；未标记为完整。")
            reason = "；".join(issue_reasons) if issue_reasons else "已扫描所选范围；仅索引 UTF-8 TXT、MD、CSV 普通文件。"
            reason = reason[:300]
            state = "complete" if complete else "incomplete"
            indexed_at = _utc_now()
            with self._authorized_scope(directory_id, session=session) as (current_root, current_recursive, main_guard):
                with _transaction(connection):
                    consent = self._consent_row(connection, directory_id, current_root)
                    if str(consent["state"]) != "building":
                        raise PersonalKnowledgeError("index_not_authorized", "正文索引授权已撤销。")
                    allow_nested, final_scope_notice = self._reconcile_index_scope(
                        connection, directory_id, current_recursive, consent, main_guard,
                    )
                    if current_recursive != recursive or (current_recursive and not allow_nested):
                        complete = False
                        state = "incomplete"
                        if final_scope_notice:
                            reason = (reason + "；" + final_scope_notice)[:300]
                        else:
                            reason = (reason + "；目录授权范围在索引期间发生变化，需重新检查。")[:300]
                        counts = connection.execute(
                            """SELECT COUNT(*) AS files,COALESCE(SUM(length(CAST(body AS BLOB))),0) AS bytes
                               FROM indexed_text_files WHERE directory_id=?""", (directory_id,),
                        ).fetchone()
                        count, total_bytes = int(counts["files"]), int(counts["bytes"])
                    connection.execute(
                        """UPDATE directory_index_consents SET state=?,indexed_at_utc=?,file_count=?,
                           text_bytes=?,reason=? WHERE directory_id=?""",
                        (state, indexed_at, count, total_bytes, reason, directory_id),
                    )
            return IndexBuildResult(
                directory_id, state, indexed_at, count, total_bytes, skipped, reason,
            )
        except PermissionDenied:
            self._revoke_stale_index(directory_id)
            raise PersonalKnowledgeError("file_permission", "现有文件搜索授权已撤销或失效；正文索引已停止。") from None
        except AuthorizationLockTimeout:
            state = "incomplete"
            reason = "文件授权正在变更；索引没有标记为完成。"
            self._mark_incomplete_best_effort(connection, directory_id, count, total_bytes, reason)
            return IndexBuildResult(directory_id, state, None, count, total_bytes, skipped, reason)
        except PersonalKnowledgeError as exc:
            if exc.category in {"index_not_authorized", "directory_changed", "directory_unknown"}:
                self._revoke_stale_index(directory_id)
            reason = exc.args[0]
            self._mark_incomplete_best_effort(connection, directory_id, count, total_bytes, reason)
            raise
        except sqlite3.Error:
            reason = "私人资料库忙碌或写入失败；索引状态保持未完成。"
            self._mark_incomplete_best_effort(connection, directory_id, count, total_bytes, reason)
            raise PersonalKnowledgeError("database_busy", reason) from None
        finally:
            connection.close()
            if session is not None:
                session[0].close()

    @staticmethod
    def _mark_incomplete_best_effort(
        connection: sqlite3.Connection, directory_id: int, count: int, size: int, reason: str,
    ) -> None:
        try:
            with _transaction(connection):
                connection.execute(
                    """UPDATE directory_index_consents SET state='incomplete',file_count=?,
                       text_bytes=?,reason=? WHERE directory_id=?""",
                    (count, size, reason[:300], directory_id),
                )
        except sqlite3.Error:
            # A persisted 'building' state is presented as interrupted/incomplete.
            pass

    def search_index(self, directory_id: int, query: str, limit: int = 50) -> IndexedSearchResult:
        if not isinstance(query, str) or len(query) > MAX_QUERY_CHARS:
            raise PersonalKnowledgeError("invalid_query", "搜索词最多 120 个字符。")
        needle = unicodedata.normalize("NFKC", query).casefold().strip()
        if not needle:
            return IndexedSearchResult(directory_id, "empty_query", (), "请输入搜索词。")
        if not 1 <= int(limit) <= MAX_INDEX_RESULTS:
            raise ValueError("索引搜索结果上限无效")
        if not self.initialized:
            return IndexedSearchResult(directory_id, "not_indexed", (), "尚无本地正文索引。")
        connection = self._connect()
        session = None
        try:
            auth_store = LocalStore(self.main_database_path)
            auth_permissions = PermissionService(
                auth_store, SkillRegistry(auth_store), ApplicationRegistry(auth_store),
            )
            session = (auth_store, auth_permissions)
            with self._authorized_scope(directory_id, session=session) as (root, recursive, main_guard):
                with _transaction(connection):
                    try:
                        consent = self._consent_row(connection, directory_id, root)
                    except PersonalKnowledgeError as exc:
                        if exc.category == "index_not_authorized":
                            return IndexedSearchResult(
                                directory_id, "not_indexed", (),
                                "此目录没有独立正文索引授权；没有返回缓存内容。",
                            )
                        raise
                    allow_nested, scope_reason = self._reconcile_index_scope(
                        connection, directory_id, recursive, consent, main_guard,
                    )
                    consent = connection.execute(
                        "SELECT * FROM directory_index_consents WHERE directory_id = ?", (directory_id,),
                    ).fetchone()
                    state = str(consent["state"])
                    if state == "building":
                        state = "incomplete"
                    if state not in {"complete", "incomplete"}:
                        return IndexedSearchResult(directory_id, "not_indexed", (), "请先主动建立或更新此目录的索引。")
                    if allow_nested:
                        rows = connection.execute(
                            """SELECT relative_path,file_name,body,identity_json,indexed_at_utc
                               FROM indexed_text_files WHERE directory_id = ?
                               ORDER BY relative_path COLLATE NOCASE LIMIT ?""",
                            (directory_id, MAX_INDEXED_FILES),
                        ).fetchall()
                    else:
                        rows = connection.execute(
                            """SELECT relative_path,file_name,body,identity_json,indexed_at_utc
                               FROM indexed_text_files WHERE directory_id = ?
                                 AND instr(relative_path,'/')=0 AND instr(relative_path,char(92))=0
                               ORDER BY relative_path COLLATE NOCASE LIMIT ?""",
                            (directory_id, MAX_INDEXED_FILES),
                        ).fetchall()
                    hits: list[IndexedSearchHit] = []
                    stale: list[str] = []
                    for row in rows:
                        relative = PurePosixPath(str(row["relative_path"]))
                        if relative.is_absolute() or ".." in relative.parts:
                            stale.append(str(row["relative_path"]))
                            continue
                        candidate = root.joinpath(*relative.parts)
                        try:
                            validate_file_in_directory(root, candidate)
                            identity = file_identity(candidate)
                            expected = FileIdentity.from_mapping(json.loads(str(row["identity_json"])))
                        except (OSError, ValueError, TypeError, FileSafetyError, json.JSONDecodeError):
                            stale.append(str(row["relative_path"]))
                            continue
                        if identity != expected:
                            stale.append(str(row["relative_path"]))
                            continue
                        body = str(row["body"])
                        position = unicodedata.normalize("NFKC", body).casefold().find(needle)
                        if position < 0:
                            continue
                        start = max(0, position - MAX_SNIPPET_CHARS // 3)
                        snippet = body[start:start + MAX_SNIPPET_CHARS]
                        hits.append(IndexedSearchHit(
                            directory_id, str(row["file_name"]), str(candidate), snippet,
                            str(row["indexed_at_utc"]), expected,
                        ))
                        if len(hits) >= limit:
                            break
                    if stale:
                        connection.executemany(
                            "DELETE FROM indexed_text_files WHERE directory_id=? AND relative_path=?",
                            [(directory_id, item) for item in stale],
                        )
                        connection.execute(
                            "UPDATE directory_index_consents SET state='incomplete',reason=? WHERE directory_id=?",
                            ("源文件身份已变化或已移除；请主动更新索引。", directory_id),
                        )
                        state = "incomplete"
                    reason_parts = []
                    if scope_reason:
                        reason_parts.append(scope_reason)
                    if stale:
                        reason_parts.append("源文件身份已变化或已移除；请主动更新索引。")
                        connection.execute(
                            "UPDATE directory_index_consents SET state='incomplete',reason=? WHERE directory_id=?",
                            ("；".join(reason_parts)[:300], directory_id),
                        )
                        state = "incomplete"
                    elif not scope_reason and str(consent["reason"]):
                        reason_parts.append(str(consent["reason"]))
                    reason = "；".join(reason_parts)[:300]
                    return IndexedSearchResult(directory_id, state, tuple(hits), reason)
        except PermissionDenied:
            self._revoke_stale_index(directory_id)
            raise PersonalKnowledgeError("file_permission", "现有文件搜索授权已撤销或失效；结果已拒绝。") from None
        except AuthorizationLockTimeout:
            raise PersonalKnowledgeError("authorization_busy", "文件授权正在变更；搜索没有返回正文。") from None
        except PersonalKnowledgeError as exc:
            if exc.category in {"index_not_authorized", "directory_changed", "directory_unknown"}:
                self._revoke_stale_index(directory_id)
            raise
        except sqlite3.Error:
            raise PersonalKnowledgeError("database_busy", "私人索引暂时不可用；没有返回正文。") from None
        finally:
            connection.close()
            if session is not None:
                session[0].close()

    def validate_source_for_open(self, directory_id: int, source_path: str) -> Path:
        """Revalidate both grants and cached file identity before handing off to file tools."""
        if not self.initialized:
            raise PersonalKnowledgeError("not_initialized", "私人索引尚未建立。")
        connection = self._connect()
        session = None
        try:
            auth_store = LocalStore(self.main_database_path)
            auth_permissions = PermissionService(
                auth_store, SkillRegistry(auth_store), ApplicationRegistry(auth_store),
            )
            session = (auth_store, auth_permissions)
            with self._authorized_scope(directory_id, session=session) as (root, recursive, main_guard):
                denial: PersonalKnowledgeError | None = None
                candidate = validate_file_in_directory(root, source_path)
                with _transaction(connection):
                    consent = self._consent_row(connection, directory_id, root)
                    allow_nested, _scope_reason = self._reconcile_index_scope(
                        connection, directory_id, recursive, consent, main_guard,
                    )
                    relative = candidate.relative_to(root).as_posix()
                    if self._is_nested_relative(relative) and not allow_nested:
                        denial = PersonalKnowledgeError(
                            "scope_denied", "当前文件授权或正文同意不包含子目录；请重新确认授权范围。",
                        )
                    else:
                        row = connection.execute(
                            """SELECT identity_json FROM indexed_text_files
                               WHERE directory_id=? AND relative_path=?""", (directory_id, relative),
                        ).fetchone()
                        if row is None:
                            denial = PersonalKnowledgeError("source_changed", "该索引结果已失效；请重新搜索。")
                        else:
                            current = file_identity(candidate)
                            expected = FileIdentity.from_mapping(json.loads(str(row["identity_json"])))
                            if current != expected:
                                denial = PersonalKnowledgeError(
                                    "source_changed", "源文件已变化；请主动更新索引后再打开。",
                                )
                if denial is not None:
                    raise denial
                return candidate
        except PermissionDenied:
            self._revoke_stale_index(directory_id)
            raise PersonalKnowledgeError("file_permission", "现有文件搜索授权已撤销或失效。") from None
        except AuthorizationLockTimeout:
            raise PersonalKnowledgeError("authorization_busy", "文件授权正在变更；没有打开文件位置。") from None
        except PersonalKnowledgeError:
            raise
        except (sqlite3.Error, OSError, ValueError, FileSafetyError, json.JSONDecodeError):
            raise PersonalKnowledgeError("source_changed", "源文件或索引状态无法验证；没有打开文件位置。") from None
        finally:
            connection.close()
            if session is not None:
                session[0].close()

    @contextmanager
    def source_open_guard(
        self, directory_id: int, root: Path, candidate: Path,
        expected_identity: FileIdentity, recursive: bool,
        authorization_connection: sqlite3.Connection,
    ):
        """Hold the second-layer consent while an existing file-scope API opens a result."""
        if not self.initialized:
            raise PersonalKnowledgeError("index_not_initialized", "独立正文索引授权已失效。")
        connection = self._connect()
        try:
            denial: PersonalKnowledgeError | None = None
            with _transaction(connection):
                consent = self._consent_row(connection, directory_id, root)
                allow_nested, _scope_reason = self._reconcile_index_scope(
                    connection, directory_id, recursive, consent, authorization_connection,
                )
                relative = candidate.relative_to(root).as_posix()
                if self._is_nested_relative(relative) and not allow_nested:
                    denial = PersonalKnowledgeError(
                        "scope_denied", "当前文件授权或正文同意不包含子目录；没有打开原件。",
                    )
                else:
                    row = connection.execute(
                        """SELECT identity_json FROM indexed_text_files
                           WHERE directory_id=? AND relative_path=?""", (directory_id, relative),
                    ).fetchone()
                    if row is None or str(consent["state"]) not in {"complete", "incomplete"}:
                        denial = PersonalKnowledgeError("index_stale", "索引结果或独立授权已失效。")
                    else:
                        stored = FileIdentity.from_mapping(json.loads(str(row["identity_json"])))
                        current = file_identity(candidate)
                        if stored != expected_identity or current != expected_identity:
                            denial = PersonalKnowledgeError("source_changed", "源文件身份已变化；没有打开文件位置。")
                # Commit any nested-cache purge before refusing the open.
            if denial is not None:
                raise denial
            with _transaction(connection):
                consent = self._consent_row(connection, directory_id, root)
                allow_nested, _scope_reason = self._reconcile_index_scope(
                    connection, directory_id, recursive, consent, authorization_connection,
                )
                relative = candidate.relative_to(root).as_posix()
                if self._is_nested_relative(relative) and not allow_nested:
                    raise PersonalKnowledgeError(
                        "scope_denied", "目录授权范围已变化；没有打开原件。",
                    )
                row = connection.execute(
                    """SELECT identity_json FROM indexed_text_files
                       WHERE directory_id=? AND relative_path=?""", (directory_id, relative),
                ).fetchone()
                if row is None or str(consent["state"]) not in {"complete", "incomplete"}:
                    raise PersonalKnowledgeError("index_stale", "索引结果或独立授权已失效。")
                stored = FileIdentity.from_mapping(json.loads(str(row["identity_json"])))
                if stored != expected_identity or file_identity(candidate) != expected_identity:
                    raise PersonalKnowledgeError("source_changed", "源文件身份已变化；没有打开文件位置。")
                yield
        except sqlite3.Error:
            raise PersonalKnowledgeError("database_busy", "无法重新确认正文索引授权；没有打开文件位置。") from None
        finally:
            connection.close()


def _read_file_no_reparse(root: Path, path: Path, expected: FileIdentity) -> bytes:
    """Read at most 1 MiB through a no-follow handle and verify before/after identity."""
    validate_file_in_directory(root, path)
    _assert_no_reparse_components(root)
    _assert_no_reparse_components(path)
    if os.name == "nt":
        return _read_windows_handle(root, path, expected)
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    descriptor = os.open(path, flags)
    try:
        before = os.fstat(descriptor)
        if (not stat.S_ISREG(before.st_mode) or _is_reparse_stat(before)
                or FileIdentity(int(before.st_dev), int(before.st_ino), int(before.st_size), int(before.st_mtime_ns)) != expected):
            raise PersonalKnowledgeError("file_changed", "文件身份在读取时发生变化。")
        with os.fdopen(descriptor, "rb", closefd=False) as stream:
            data = stream.read(MAX_TEXT_FILE_BYTES + 1)
        after = os.fstat(descriptor)
        if (int(after.st_dev), int(after.st_ino), int(after.st_size), int(after.st_mtime_ns)) != (
            expected.device, expected.inode, expected.size, expected.modified_ns,
        ):
            raise PersonalKnowledgeError("file_changed", "文件在读取期间发生变化。")
        if len(data) > MAX_TEXT_FILE_BYTES:
            raise PersonalKnowledgeError("file_too_large", "文本文件超过索引大小限制。")
        return data
    finally:
        os.close(descriptor)


def _read_windows_handle(root: Path, path: Path, expected: FileIdentity) -> bytes:
    """Use CreateFileW with OPEN_REPARSE_POINT; confirm final path and file identity."""
    import ctypes
    import msvcrt
    from ctypes import wintypes

    class BY_HANDLE_FILE_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("dwFileAttributes", wintypes.DWORD),
            ("ftCreationTimeLow", wintypes.DWORD), ("ftCreationTimeHigh", wintypes.DWORD),
            ("ftLastAccessTimeLow", wintypes.DWORD), ("ftLastAccessTimeHigh", wintypes.DWORD),
            ("ftLastWriteTimeLow", wintypes.DWORD), ("ftLastWriteTimeHigh", wintypes.DWORD),
            ("dwVolumeSerialNumber", wintypes.DWORD),
            ("nFileSizeHigh", wintypes.DWORD), ("nFileSizeLow", wintypes.DWORD),
            ("nNumberOfLinks", wintypes.DWORD), ("nFileIndexHigh", wintypes.DWORD),
            ("nFileIndexLow", wintypes.DWORD),
        ]

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    create_file = kernel32.CreateFileW
    create_file.argtypes = (
        wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
        wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE,
    )
    create_file.restype = wintypes.HANDLE
    get_info = kernel32.GetFileInformationByHandle
    get_info.argtypes = (wintypes.HANDLE, ctypes.POINTER(BY_HANDLE_FILE_INFORMATION))
    get_info.restype = wintypes.BOOL
    final_path = kernel32.GetFinalPathNameByHandleW
    final_path.argtypes = (wintypes.HANDLE, wintypes.LPWSTR, wintypes.DWORD, wintypes.DWORD)
    final_path.restype = wintypes.DWORD
    close_handle = kernel32.CloseHandle
    close_handle.argtypes = (wintypes.HANDLE,)
    close_handle.restype = wintypes.BOOL
    invalid = ctypes.c_void_p(-1).value
    handle = create_file(
        # Permit concurrent readers only; deny write/delete sharing while the
        # bounded snapshot is being read through this verified handle.
        str(path), 0x80000000, 0x1, None, 3,
        0x00200000 | 0x08000000, None,  # OPEN_REPARSE_POINT | SEQUENTIAL_SCAN
    )
    if handle == invalid:
        raise PersonalKnowledgeError("file_open", "文件无法通过安全只读句柄打开。")
    descriptor = -1
    try:
        info = BY_HANDLE_FILE_INFORMATION()
        if not get_info(handle, ctypes.byref(info)):
            raise PersonalKnowledgeError("file_open", "无法确认 Windows 文件身份。")
        if info.dwFileAttributes & 0x400 or info.dwFileAttributes & 0x10:
            raise PersonalKnowledgeError("reparse_or_directory", "链接、重解析点和目录均不建立正文索引。")
        handle_stat = _stat_for_windows_handle(handle)
        identity = FileIdentity(
            int(handle_stat.st_dev), int(handle_stat.st_ino),
            int(handle_stat.st_size), int(handle_stat.st_mtime_ns),
        )
        if (not stat.S_ISREG(handle_stat.st_mode)
                or identity != expected or info.nNumberOfLinks != 1):
            raise PersonalKnowledgeError("file_changed", "Windows 文件身份已变化或存在额外硬链接。")
        buffer = ctypes.create_unicode_buffer(32768)
        length = int(final_path(handle, buffer, len(buffer), 0))
        if length <= 0 or length >= len(buffer):
            raise PersonalKnowledgeError("file_path_unknown", "无法核对文件实际路径。")
        actual = buffer.value
        if actual.startswith("\\\\?\\UNC\\"):
            raise PersonalKnowledgeError("network_path", "不支持网络共享路径。")
        if actual.startswith("\\\\?\\"):
            actual = actual[4:]
        actual_path = Path(actual)
        try:
            validate_file_in_directory(root, actual_path)
        except (FileSafetyError, OSError, ValueError):
            raise PersonalKnowledgeError("path_escape", "文件实际路径超出授权目录。") from None
        descriptor = msvcrt.open_osfhandle(int(handle), os.O_RDONLY | getattr(os, "O_BINARY", 0))
        handle = None
        with os.fdopen(descriptor, "rb", closefd=False) as stream:
            data = stream.read(MAX_TEXT_FILE_BYTES + 1)
        after = os.fstat(descriptor)
        if (int(after.st_dev), int(after.st_ino), int(after.st_size), int(after.st_mtime_ns)) != (
            expected.device, expected.inode, expected.size, expected.modified_ns,
        ):
            raise PersonalKnowledgeError("file_changed", "文件在读取期间发生变化。")
        if len(data) > MAX_TEXT_FILE_BYTES:
            raise PersonalKnowledgeError("file_too_large", "文本文件超过索引大小限制。")
        return data
    finally:
        if descriptor >= 0:
            os.close(descriptor)
        elif handle not in (None, invalid):
            close_handle(handle)
