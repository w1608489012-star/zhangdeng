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
INDEX_INTENT_TTL_SECONDS = 180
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

    def __init__(self, service: Any, isolated_root: Path, main_database_path: Path, *,
                 tasks=None, persistent_mode: bool = False, directory_registry=None):
        self._service = service
        self._root = Path(isolated_root)
        self._main_path = Path(main_database_path)
        self._data_dir = self._root / "app-data" / "knowledge"
        self._database_path = self._data_dir / "personal-knowledge.sqlite3"
        self._persistent_mode = bool(persistent_mode)
        self._directory_registry = directory_registry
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
        self._persistent_index_records: dict[str, dict[str, object]] = {}
        self._index_selected_alias = ""
        self._index_status: dict[str, object] = {
            "state": "disabled", "bodyAuthorized": False,
            "fileCount": 0, "textBytes": 0, "reason": "正文索引仅在明确授权后可用。",
        }
        self._index_results: list[dict[str, str]] = []
        # Source-opening authority is kept only for the current result snapshot.
        # The paths and file identities never cross the QML boundary.
        self._index_open_targets: dict[str, dict[str, object]] = {}
        self._index_open_intent: dict[str, object] = {}
        self._index_query = ""
        self._index_view_active = False
        self._index_intent: dict[str, object] = {}
        self._index_intent_watch: sqlite3.Connection | None = None
        self._index_intent_watch_version: int | None = None
        self._index_unresolved = False
        self._index_unknown_operation: dict[str, object] | None = None
        self._index_active_operation: dict[str, object] | None = None
        self._index_job_auth_version: tuple[object, ...] | None = None
        self._index_job_watch: sqlite3.Connection | None = None
        self._index_job_watch_version: int | None = None
        self._index_future: Future | None = None
        self._index_busy = False
        self._index_generation = 0
        self._index_job_generation = 0
        self._index_job_kind = ""
        self._index_job_operation_id = ""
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

    @classmethod
    def from_persistent_paths(
        cls, isolated_root: Path, main_database_path: Path, *, tasks, directory_registry,
    ) -> "PersonalKnowledgeLabAdapter":
        """Open only this V2 private store; never reuse the main LocalStore file."""
        root = Path(isolated_root)
        main_path = Path(main_database_path)
        data_dir = root / "app-data" / "knowledge"
        cls._validate_owner_path(
            root, main_path, data_dir, data_dir / "personal-knowledge.sqlite3",
            allow_existing_database=True,
        )
        source = str(Path(__file__).resolve().parents[3] / "src")
        import sys
        if source not in sys.path:
            sys.path.insert(0, source)
        from super_brain.personal_knowledge import PersonalKnowledgeService
        service = PersonalKnowledgeService(main_path, data_dir)
        return cls(
            service, root, main_path, tasks=tasks, persistent_mode=True,
            directory_registry=directory_registry,
        )

    def _verify_existing_private_database(self) -> None:
        """Validate the known V1 private schema read-only before restoring it."""
        if not self._database_path.exists():
            return
        try:
            uri = self._database_path.resolve(strict=True).as_uri() + "?mode=ro"
            connection = sqlite3.connect(uri, uri=True, timeout=1.0)
            try:
                check = tuple(str(row[0]) for row in connection.execute("PRAGMA quick_check").fetchall())
                version = int(connection.execute("PRAGMA user_version").fetchone()[0])
                tables = {
                    str(row[0]) for row in connection.execute(
                        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
                    ).fetchall()
                }
                expected_columns = {
                    "flash_notes": ("note_id", "title", "tags_json", "source_note", "body",
                                    "created_at_utc", "updated_at_utc"),
                    "directory_index_consents": (
                        "directory_id", "canonical_path", "directory_identity_json", "state",
                        "indexed_at_utc", "file_count", "text_bytes", "reason",
                        "consent_recursive", "first_layer_audit_id",
                    ),
                    "indexed_text_files": (
                        "directory_id", "relative_path", "file_name", "body", "identity_json",
                        "file_size", "modified_ns", "indexed_at_utc",
                    ),
                }
                if check != ("ok",) or version != 3 or tables != set(expected_columns):
                    raise KnowledgeLabError(
                        "private_database_untrusted",
                        "私人资料库完整性或版本不受支持；原数据保留且写入已阻止。",
                    )
                for table, expected in expected_columns.items():
                    columns = tuple(
                        str(row[1]) for row in connection.execute(f"PRAGMA table_info({table})").fetchall()
                    )
                    if columns != expected:
                        raise KnowledgeLabError(
                            "private_database_untrusted",
                            "私人资料库结构无法核验；原数据保留且写入已阻止。",
                        )
            finally:
                connection.close()
        except KnowledgeLabError:
            raise
        except (OSError, sqlite3.Error, ValueError):
            raise KnowledgeLabError(
                "private_database_untrusted",
                "私人资料库无法只读核验；原数据保留且写入已阻止。",
            ) from None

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
        self._validate_owner_path(
            self._root, self._main_path, self._data_dir, self._database_path,
            allow_existing_database=self._persistent_mode,
        )
        try:
            for directory in (self._data_dir.parent, self._data_dir):
                if not directory.exists():
                    directory.mkdir()
                info = os.lstat(directory)
                if not stat.S_ISDIR(info.st_mode) or self._is_reparse(info):
                    raise KnowledgeLabError("path_untrusted", "隔离存储目录身份检查失败；闪记保持停用。")
            if self._persistent_mode and self._database_path.exists():
                self._verify_existing_private_database()
                self._capture_database_identity()
                self._state = "ready"
                self._status = "本机私人资料库已完成只读完整性核验；内容仅在明确打开相应功能时读取。"
            else:
                self._state = "not_initialized"
                self._status = "私人闪记尚未初始化；浏览不会创建数据库。"
            self._assert_store_path()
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

    def attach_persistent_index_registry(self, tasks, directory_registry) -> None:
        """Use only user-registered REALUSE06 directories and V1 search grants."""
        self._assert_owner()
        if (tasks is None or getattr(tasks, "store", None) is None
                or directory_registry is None or directory_registry.tasks is not tasks
                or directory_registry.store is not tasks.store):
            raise KnowledgeLabError("owner_missing", "文件目录登记与搜索授权所有者不一致；正文索引保持停用。")
        if self._index_roots or self._persistent_mode is False:
            raise KnowledgeLabError("owner_conflict", "持久资料索引只能接入当前持久化文件目录登记。")
        self._tasks = tasks
        self._directory_registry = directory_registry
        self._refresh_persistent_index_roots()
        self._index_status = {
            "state": "not_authorized", "bodyAuthorized": False,
            "fileCount": 0, "textBytes": 0,
            "reason": "仅显示文件工具中已登记的本机目录；目录搜索与正文读取需要分别授权。",
        }

    def _refresh_persistent_index_roots(self) -> None:
        registry = self._directory_registry
        if not self._persistent_mode or registry is None:
            return
        try:
            records = registry.records()
        except BaseException:
            self._clear_index_results()
            self._index_roots.clear()
            self._index_root_identities.clear()
            self._index_directory_ids.clear()
            self._persistent_index_records.clear()
            self._clear_index_intent()
            self._index_generation += 1
            self._index_status = {
                "state": "blocked", "bodyAuthorized": False,
                "fileCount": 0, "textBytes": 0,
                "reason": "文件工具目录登记暂时无法核验；未读取正文。",
            }
            return
        next_roots: dict[str, Path] = {}
        next_identities: dict[str, tuple[int, int]] = {}
        next_directory_ids: dict[str, int] = {}
        next_records: dict[str, dict[str, object]] = {}
        from super_brain.file_operations import DirectoryIdentity
        for record in records:
            key = str(record.get("key", ""))
            identity = record.get("identity")
            raw_path = record.get("canonical_path")
            if not key or not isinstance(identity, DirectoryIdentity):
                continue
            if not isinstance(raw_path, str) or not raw_path:
                continue
            next_roots[key] = Path(raw_path)
            next_identities[key] = (int(identity.device), int(identity.inode))
            v1_id = record.get("v1_directory_id")
            if isinstance(v1_id, int) and v1_id > 0:
                next_directory_ids[key] = v1_id
            next_records[key] = dict(record)
        if self._index_selected_alias and self._index_selected_alias not in next_roots:
            self._index_selected_alias = ""
            self._clear_index_results()
            self._index_query = ""
            self._clear_index_intent()
            self._index_generation += 1
        if (self._index_roots != next_roots or self._index_root_identities != next_identities
                or self._index_directory_ids != next_directory_ids
                or self._persistent_index_records != next_records):
            self._clear_index_results()
            self._index_query = ""
            self._clear_index_intent()
            self._index_generation += 1
        self._index_roots = next_roots
        self._index_root_identities = next_identities
        self._index_directory_ids = next_directory_ids
        self._persistent_index_records = next_records

    @staticmethod
    def _sql_quote(value: str) -> str:
        return "'" + value.replace("'", "''") + "'"

    def _install_fixed_directory_guards(self) -> None:
        expected = {}
        for alias, path in self._index_roots.items():
            root = str(path.resolve(strict=True))
            device, inode = self._index_root_identities[alias]
            identity_json = json.dumps(
                {"device": int(device), "inode": int(inode)}, sort_keys=True,
            )
            expected[root] = identity_json
        if not expected:
            raise KnowledgeLabError("fixture_untrusted", "固定合成目录缺失；索引保持停用。")
        allowed = ",".join(self._sql_quote(value) for value in sorted(expected))
        allowed_rows = ",".join(
            f"({self._sql_quote(root)},{self._sql_quote(root)},{self._sql_quote(identity_json)})"
            for root, identity_json in sorted(expected.items())
        )
        expected_triggers = {
            "v2_kc02_index_insert_guard": f"""CREATE TRIGGER v2_kc02_index_insert_guard
                BEFORE INSERT ON file_directories
                WHEN (NEW.canonical_path,NEW.display_path,NEW.directory_identity_json) NOT IN ({allowed_rows})
                  OR EXISTS (SELECT 1 FROM file_directories WHERE canonical_path=NEW.canonical_path)
                BEGIN SELECT RAISE(ABORT, 'knowledge lab permits one fixed identity per synthetic root'); END""",
            "v2_kc02_index_path_guard": f"""CREATE TRIGGER v2_kc02_index_path_guard
                BEFORE UPDATE ON file_directories
                WHEN (OLD.canonical_path IN ({allowed}) OR NEW.canonical_path IN ({allowed})) AND (
                    NEW.id IS NOT OLD.id
                    OR NEW.canonical_path IS NOT OLD.canonical_path
                    OR NEW.display_path IS NOT OLD.display_path
                    OR NEW.directory_identity_json IS NOT OLD.directory_identity_json
                )
                BEGIN SELECT RAISE(ABORT, 'knowledge lab directory identity is immutable'); END""",
            "v2_kc02_index_delete_guard": f"""CREATE TRIGGER v2_kc02_index_delete_guard
                BEFORE DELETE ON file_directories
                WHEN OLD.canonical_path IN ({allowed})
                BEGIN SELECT RAISE(ABORT, 'knowledge lab directory identity is immutable'); END""",
        }
        normalize_sql = lambda value: " ".join(str(value or "").strip().rstrip(";").casefold().split())
        connection = sqlite3.connect(self._main_path, timeout=2.0)
        try:
            connection.execute("BEGIN IMMEDIATE")
            rows = connection.execute(
                "SELECT display_path,canonical_path,directory_identity_json FROM file_directories"
            ).fetchall()
            if any(
                str(row[0]) != str(row[1])
                or str(row[1]) not in expected
                or str(row[2]) != expected.get(str(row[1]))
                for row in rows
            ):
                raise KnowledgeLabError(
                    "fixture_guard", "隔离数据库含非本次固定目录身份；文件索引保持停用。",
                )
            existing = {
                str(row[0]): str(row[1])
                for row in connection.execute(
                    "SELECT name,sql FROM sqlite_master WHERE type='trigger' AND tbl_name='file_directories'"
                ).fetchall()
            }
            if set(existing) - set(expected_triggers):
                raise KnowledgeLabError(
                    "fixture_guard", "目录权限表存在未核验触发器；文件索引保持停用。",
                )
            for name, sql in existing.items():
                if normalize_sql(sql) != normalize_sql(expected_triggers[name]):
                    raise KnowledgeLabError(
                        "fixture_guard", "目录身份保护定义与预期不符；文件索引保持停用。",
                    )
            for name, sql in expected_triggers.items():
                if name not in existing:
                    connection.execute(sql)
            installed = {
                str(row[0]): str(row[1])
                for row in connection.execute(
                    "SELECT name,sql FROM sqlite_master WHERE type='trigger' AND tbl_name='file_directories'"
                ).fetchall()
            }
            if (set(installed) != set(expected_triggers) or any(
                normalize_sql(installed.get(name)) != normalize_sql(sql)
                for name, sql in expected_triggers.items()
            )):
                raise KnowledgeLabError(
                    "fixture_guard", "目录身份保护无法完整回读；文件索引保持停用。",
                )
            connection.commit()
        except KnowledgeLabError:
            connection.rollback()
            raise
        except sqlite3.Error:
            connection.rollback()
            raise KnowledgeLabError("fixture_guard", "合成目录身份保护未能安装；索引保持停用。") from None
        finally:
            connection.close()

    def _expected_directory_identity_json(self, alias: str) -> str:
        if self._persistent_mode:
            record = self._persistent_index_records.get(alias)
            if record is None and self._directory_registry is not None:
                record = self._directory_registry.get(alias)
            identity = record.get("identity") if isinstance(record, dict) else None
            from super_brain.file_operations import DirectoryIdentity
            if not isinstance(identity, DirectoryIdentity):
                raise KnowledgeLabError("directory_unknown", "已登记目录身份无法核验；资料操作已阻止。")
            return json.dumps(identity.as_dict(), sort_keys=True)
        identity = self._index_root_identities.get(alias)
        if identity is None:
            raise KnowledgeLabError("directory_unknown", "固定目录身份无法核验；资料操作已阻止。")
        return json.dumps(
            {"device": int(identity[0]), "inode": int(identity[1])}, sort_keys=True,
        )

    def _validate_fixed_root(self, alias: str) -> Path:
        if self._persistent_mode:
            self._refresh_persistent_index_roots()
            record = self._persistent_index_records.get(alias)
            registry = self._directory_registry
            if record is None or registry is None:
                raise KnowledgeLabError("directory_unknown", "只能使用文件工具中已登记的本机目录。")
            try:
                root, identity = registry.validate_path_identity(record)
                stored_identity = record.get("identity")
                info = os.lstat(root)
                if (stored_identity != identity or not stat.S_ISDIR(info.st_mode)
                        or self._is_reparse(info)
                        or (int(info.st_dev), int(info.st_ino)) != (identity.device, identity.inode)
                        or root.resolve(strict=True) != root):
                    raise KnowledgeLabError("directory_changed", "已登记目录身份已变化；索引已阻止。")
                from super_brain.file_operations import validate_authorized_directory
                canonical, verified = validate_authorized_directory(str(root))
                if canonical != root or verified != identity:
                    raise KnowledgeLabError("directory_changed", "已登记目录身份已变化；索引已阻止。")
                return root
            except KnowledgeLabError:
                raise
            except BaseException:
                raise KnowledgeLabError("directory_changed", "已登记目录身份无法核验；索引已阻止。") from None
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
        if self._persistent_mode:
            self._refresh_persistent_index_roots()
            record = self._persistent_index_records.get(alias)
            if (record is None or self._directory_registry is None or not bool(record.get("active"))
                    or bool(record.get("requires_reauthorization"))):
                return None
            root = self._validate_fixed_root(alias)
            directory_id = record.get("v1_directory_id")
            if not isinstance(directory_id, int) or directory_id <= 0 or self._tasks is None:
                return None
            row = self._tasks.store.get_file_directory(directory_id)
            canonical = str(root.resolve(strict=True))
            if (row is None or str(row["canonical_path"]) != canonical
                    or str(row["display_path"]) != canonical
                    or str(row["directory_identity_json"]) != self._expected_directory_identity_json(alias)):
                raise KnowledgeLabError("directory_changed", "目录权限身份已变化；资料内容未返回。")
            if not bool(row["enabled"]):
                return None
            grant = self._tasks.store.file_directory_grant(directory_id, "file.search", "filesystem.search")
            if grant is None or not bool(grant["enabled"]):
                return None
            self._index_directory_ids[alias] = directory_id
            return directory_id
        directory_id = self._index_directory_ids.get(alias)
        if directory_id is None or self._tasks is None:
            return None
        root = self._validate_fixed_root(alias)
        row = self._tasks.store.get_file_directory(directory_id)
        canonical = str(root.resolve(strict=True))
        if (row is None or str(row["canonical_path"]) != canonical
                or str(row["display_path"]) != canonical
                or str(row["directory_identity_json"]) != self._expected_directory_identity_json(alias)):
            raise KnowledgeLabError("directory_changed", "目录权限身份已变化；资料内容未返回。")
        grant = self._tasks.store.file_directory_grant(directory_id, "file.search", "filesystem.search")
        if not bool(row["enabled"]) or grant is None or not bool(grant["enabled"]):
            return None
        return directory_id

    def _index_directory_id_for_root(self, alias: str, root: Path) -> int | None:
        if self._persistent_mode:
            self._refresh_persistent_index_roots()
            record = self._persistent_index_records.get(alias)
            if record is None:
                return None
            directory_id = record.get("v1_directory_id")
            if not isinstance(directory_id, int) or directory_id <= 0 or self._tasks is None:
                return None
            canonical = str(root.resolve(strict=True))
            row = self._tasks.store.get_file_directory(directory_id)
            if (row is None or str(row["canonical_path"]) != canonical
                    or str(row["display_path"]) != canonical
                    or str(row["directory_identity_json"]) != self._expected_directory_identity_json(alias)):
                raise KnowledgeLabError("directory_changed", "目录数据库身份已变化；资料操作已阻止。")
            self._index_directory_ids[alias] = directory_id
            return directory_id
        directory_id = self._index_directory_ids.get(alias)
        if self._tasks is None:
            return directory_id
        canonical = str(root.resolve(strict=True))
        expected_identity = self._expected_directory_identity_json(alias)
        if directory_id is not None:
            row = self._tasks.store.get_file_directory(directory_id)
            if (row is None or str(row["canonical_path"]) != canonical
                    or str(row["display_path"]) != canonical
                    or str(row["directory_identity_json"]) != expected_identity):
                raise KnowledgeLabError("directory_changed", "目录数据库身份已变化；资料操作已阻止。")
            return directory_id
        try:
            rows = self._tasks.store.list_file_directories(limit=64)
            expected_roots = {
                str(path.resolve(strict=True)): self._expected_directory_identity_json(name)
                for name, path in self._index_roots.items()
            }
            match = None
            for row in rows:
                row_path = str(row.get("canonical_path", ""))
                if (row_path not in expected_roots
                        or str(row.get("display_path", "")) != row_path
                        or str(row.get("directory_identity_json", "")) != expected_roots[row_path]):
                    raise KnowledgeLabError("directory_unknown", "隔离数据库含其他目录登记；索引保持停用。")
                if row_path == canonical:
                    match = row
            if len(rows) >= 64:
                raise KnowledgeLabError("directory_unknown", "隔离目录登记超过核验上限；索引保持停用。")
            if match is not None:
                directory_id = int(match["id"])
                self._index_directory_ids[alias] = directory_id
                return directory_id
        except KnowledgeLabError:
            raise
        except BaseException:
            raise KnowledgeLabError("permission_read", "目录授权版本暂时无法核验；操作已阻止。") from None
        return None

    def _index_facts(self, alias: str) -> dict[str, object]:
        """Read fixed-root, permission and consent facts for a token or result."""
        if self._persistent_mode:
            self._refresh_persistent_index_roots()
        root = self._validate_fixed_root(alias)
        root_info = os.lstat(root)
        root_identity = (int(root_info.st_dev), int(root_info.st_ino))
        directory_id = self._index_directory_id_for_root(alias, root)
        grants: tuple[tuple[object, ...], ...] = ()
        audit_version = 0
        directory_enabled = False
        search_authorized = False
        search_recursive = False
        if self._tasks is not None:
            try:
                audit_version = int(self._tasks.store.connection.execute(
                    "SELECT COALESCE(MAX(id),0) FROM permission_audit",
                ).fetchone()[0])
                if directory_id is not None:
                    row = self._tasks.store.get_file_directory(directory_id)
                    grants = tuple(tuple(item) for item in self._tasks.store.connection.execute(
                        """SELECT skill_id,permission,enabled,recursive,updated_at_utc
                           FROM file_directory_grants WHERE directory_id=? ORDER BY skill_id,permission""",
                        (directory_id,),
                    ).fetchall())
                    allowed_grants = {
                        ("file.search", "filesystem.search"),
                        ("file.rename", "filesystem.rename"),
                        ("filesystem.open_directory", "filesystem.open_directory"),
                    }
                    index_grants = {
                        ("file.search", "filesystem.search"),
                        ("filesystem.open_directory", "filesystem.open_directory"),
                    }
                    if any(
                        (str(item[0]), str(item[1])) not in allowed_grants
                        or (bool(item[2]) and (str(item[0]), str(item[1])) not in index_grants)
                        for item in grants
                    ):
                        raise KnowledgeLabError(
                            "directory_permission", "目录登记包含不属于资料索引的权限；访问保持阻止。",
                        )
                    registry_available = True
                    if self._persistent_mode:
                        record = self._persistent_index_records.get(alias)
                        registry_available = bool(
                            record and record.get("active")
                            and not record.get("requires_reauthorization")
                            and record.get("v1_directory_id") == directory_id
                        )
                    directory_enabled = bool(
                        row and row["enabled"]
                        and registry_available
                        and str(row["canonical_path"]) == str(root.resolve(strict=True))
                        and str(row["display_path"]) == str(root.resolve(strict=True))
                        and str(row["directory_identity_json"]) == self._expected_directory_identity_json(alias)
                    )
                    search_authorized = bool(
                        directory_enabled and any(
                            str(item[0]) == "file.search" and str(item[1]) == "filesystem.search"
                            and bool(item[2]) for item in grants
                        )
                    )
                    search_recursive = bool(
                        search_authorized and any(
                            str(item[0]) == "file.search" and str(item[1]) == "filesystem.search"
                            and bool(item[2]) and bool(item[3]) for item in grants
                        )
                    )
            except BaseException:
                raise KnowledgeLabError("permission_read", "目录权限状态暂时无法核验；操作已阻止。") from None
        store_exists = self._assert_store_path()
        status = None
        cache_rows = 0
        cache_bytes = 0
        nested_cache_rows = 0
        consent_facts: tuple[object, ...] | None = None
        if directory_id is not None and store_exists:
            try:
                if search_authorized:
                    status = self._service.index_status(directory_id)
                connection = sqlite3.connect(self._database_path, timeout=1.0)
                try:
                    connection.execute("BEGIN")
                    consent = connection.execute(
                        """SELECT canonical_path,directory_identity_json,state,consent_recursive,
                                  first_layer_audit_id,indexed_at_utc,file_count,text_bytes
                           FROM directory_index_consents WHERE directory_id=?""",
                        (directory_id,),
                    ).fetchone()
                    cached = connection.execute(
                        "SELECT COUNT(*),COALESCE(SUM(file_size),0) FROM indexed_text_files WHERE directory_id=?",
                        (directory_id,),
                    ).fetchone()
                    cache_rows, cache_bytes = int(cached[0]), int(cached[1])
                    nested_cache_rows = int(connection.execute(
                        """SELECT COUNT(*) FROM indexed_text_files WHERE directory_id=?
                           AND (instr(relative_path,'/')>0 OR instr(relative_path,char(92))>0)""",
                        (directory_id,),
                    ).fetchone()[0])
                    if consent is not None:
                        if (str(consent[0]) != str(root.resolve(strict=True))
                                or str(consent[1]) != self._expected_directory_identity_json(alias)):
                            raise KnowledgeLabError(
                                "consent_identity", "正文授权目录身份无法核验；正文访问保持阻止。",
                            )
                        consent_facts = tuple(consent[2:])
                    elif cache_rows:
                        raise KnowledgeLabError(
                            "consent_missing", "发现没有正文授权依据的索引缓存；正文访问保持阻止。",
                        )
                finally:
                    try:
                        connection.rollback()
                    except sqlite3.Error:
                        pass
                    connection.close()
                self._capture_database_identity()
            except BaseException:
                raise KnowledgeLabError("index_read", "正文授权或缓存状态暂时无法核验；资料操作已阻止。") from None
        body_authorized = status is not None and consent_facts is not None
        consent_recursive = bool(consent_facts and consent_facts[1])
        consent_authorization_version = (
            (consent_recursive, int(consent_facts[2])) if consent_facts is not None else None
        )
        if body_authorized:
            if (consent_recursive and not search_recursive) or (not consent_recursive and nested_cache_rows):
                raise KnowledgeLabError(
                    "consent_scope", "正文授权范围或缓存超出当前目录权限；正文访问保持阻止。",
                )
        elif status is not None or (consent_facts is not None and search_authorized):
            raise KnowledgeLabError(
                "consent_mismatch", "V1 正文授权与隔离数据库事实不一致；正文访问保持阻止。",
            )
        registry_record = self._persistent_index_records.get(alias) if self._persistent_mode else None
        registry_version = (
            str(registry_record.get("key")), bool(registry_record.get("active")),
            bool(registry_record.get("requires_reauthorization")),
            registry_record.get("v1_directory_id"),
            self._expected_directory_identity_json(alias),
        ) if registry_record is not None else None
        permission_version = (audit_version, directory_id, directory_enabled, grants, registry_version)
        private_identity = self._db_identity if store_exists else None
        auth_version = (
            alias, root_identity, permission_version, search_authorized, body_authorized,
            search_recursive, consent_authorization_version, private_identity,
        )
        return {
            "alias": alias, "root_identity": root_identity,
            "directory_id": directory_id, "directory_enabled": directory_enabled,
            "search_authorized": search_authorized, "body_authorized": body_authorized,
            "search_recursive": search_recursive, "consent_recursive": consent_recursive,
            "consent_facts": consent_facts, "nested_cache_rows": nested_cache_rows,
            "private_identity": private_identity,
            "permission_version": permission_version, "auth_version": auth_version,
            "body_state": str(status.state) if status is not None else "not_authorized",
            "cache_rows": cache_rows, "cache_bytes": cache_bytes,
        }

    def _open_private_watch(self) -> tuple[sqlite3.Connection | None, int | None]:
        """Open a short-lived read-only data-version watch without holding a transaction."""
        if not os.path.lexists(self._database_path):
            return None, None
        self._assert_store_path()
        connection = None
        try:
            uri = f"{self._database_path.resolve(strict=True).as_uri()}?mode=ro"
            connection = sqlite3.connect(uri, uri=True, timeout=0.5)
            connection.execute("PRAGMA query_only=ON")
            version = int(connection.execute("PRAGMA data_version").fetchone()[0])
            return connection, version
        except BaseException:
            if connection is not None:
                connection.close()
            raise KnowledgeLabError(
                "index_watch", "私人授权变化暂时无法观察；本次操作已安全阻止。",
            ) from None

    @staticmethod
    def _watch_changed(connection: sqlite3.Connection | None, baseline: int | None) -> bool:
        if connection is None:
            return baseline is not None
        if baseline is None:
            return True
        try:
            return int(connection.execute("PRAGMA data_version").fetchone()[0]) != baseline
        except BaseException:
            return True

    def _clear_index_intent(self) -> None:
        connection = self._index_intent_watch
        self._index_intent_watch = None
        self._index_intent_watch_version = None
        self._index_intent = {}
        if connection is not None:
            try:
                connection.close()
            except sqlite3.Error:
                pass

    def _clear_index_job_watch(self) -> None:
        connection = self._index_job_watch
        self._index_job_watch = None
        self._index_job_watch_version = None
        if connection is not None:
            try:
                connection.close()
            except sqlite3.Error:
                pass

    def _new_index_intent(self, kind: str, operation: str, alias: str, **public) -> dict[str, object]:
        if (not self._index_view_active or not alias or alias != self._index_selected_alias):
            raise KnowledgeLabError("intent_target", "请先选择本次操作对应的已登记或实验目录。")
        facts = self._index_facts(alias)
        self._clear_index_intent()
        watch, watch_version = self._open_private_watch()
        intent = {
            "token": secrets.token_urlsafe(32), "kind": kind, "alias": alias,
            "label": (
                str(self._persistent_index_records.get(alias, {}).get("display_name", "已登记目录"))
                if self._persistent_mode else
                {"research": "研究资料", "briefs": "项目摘录", "empty": "空目录演练"}[alias]
            ),
            "operation": operation, "expiresAt": time.monotonic() + INDEX_INTENT_TTL_SECONDS,
            "_selection_generation": self._index_generation,
            "_root_identity": facts["root_identity"],
            "_directory_id": facts["directory_id"],
            "_permission_version": facts["permission_version"],
            "_auth_version": facts["auth_version"],
            "_cache_rows": facts["cache_rows"],
            "_cache_bytes": facts["cache_bytes"],
            "_private_identity": facts["private_identity"],
            **public,
        }
        self._index_intent = intent
        self._index_intent_watch = watch
        self._index_intent_watch_version = watch_version
        return self.index_confirmation

    def _consume_index_intent(self, token: str, kind: str) -> tuple[dict[str, object], dict[str, object]] | None:
        intent = self._index_intent
        if not self._index_view_active or not token or token != intent.get("token"):
            # A delayed callback from an older dialog must never clear a newer intent.
            return None
        if intent.get("kind") != kind:
            return None
        if (time.monotonic() > float(intent.get("expiresAt", 0.0))
                or int(intent.get("_selection_generation", -1)) != self._index_generation
                or str(intent.get("alias", "")) != self._index_selected_alias):
            self._clear_index_intent()
            self._status = "本次资料操作确认已过期、对象变化或已使用；没有继续操作。"
            return None
        try:
            facts = self._index_facts(str(intent["alias"]))
        except KnowledgeLabError as exc:
            self._clear_index_intent()
            self._status = exc.public_message
            return None
        if (facts["root_identity"] != intent.get("_root_identity")
                or facts["directory_id"] != intent.get("_directory_id")
                or facts["permission_version"] != intent.get("_permission_version")
                or facts["auth_version"] != intent.get("_auth_version")
                or facts["cache_rows"] != intent.get("_cache_rows")
                or facts["cache_bytes"] != intent.get("_cache_bytes")
                or facts["private_identity"] != intent.get("_private_identity")
                or self._watch_changed(self._index_intent_watch, self._index_intent_watch_version)):
            self._clear_index_intent()
            self._status = "目录身份或权限版本已变化；本次确认失效，没有执行资料操作。"
            return None
        self._clear_index_intent()
        return dict(intent), facts

    @property
    def index_enabled(self) -> bool:
        return bool(
            self._tasks is not None and not self._closed
            and ((self._persistent_mode and self._directory_registry is not None) or self._index_roots)
        )

    @property
    def persistent_mode(self) -> bool:
        return self._persistent_mode

    @property
    def index_directories(self) -> tuple[dict[str, object], ...]:
        if self._persistent_mode:
            self._refresh_persistent_index_roots()
            rows = []
            for key, record in self._persistent_index_records.items():
                available = bool(record.get("active")) and not bool(record.get("requires_reauthorization"))
                try:
                    authorized = self._authorized_directory_id(key) is not None
                except KnowledgeLabError:
                    available = False
                    authorized = False
                recursive = False
                directory_id = self._index_directory_ids.get(key)
                if directory_id is not None and self._tasks is not None:
                    grant = self._tasks.store.file_directory_grant(
                        directory_id, "file.search", "filesystem.search",
                    )
                    recursive = bool(grant and grant["recursive"] and grant["enabled"])
                rows.append({
                    "key": key,
                    "label": str(record.get("display_name", "本机目录")),
                    "authorized": authorized,
                    "recursive": recursive,
                    "available": available,
                    "reason": "" if available else "目录停用、需要重新授权或身份无法核验。",
                })
            return tuple(rows)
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

    def _clear_index_results(self) -> None:
        self._index_results.clear()
        self._index_open_targets.clear()
        self._index_open_intent.clear()

    def preview_index_source_open(self, result_token: str) -> dict[str, object]:
        """Prepare one explicit, short-lived source-open confirmation."""
        self._assert_owner()
        self._assert_not_busy()
        self._assert_mutation_allowed()
        if (not self._persistent_mode or not self._index_view_active
                or not self._index_status.get("bodyAuthorized") or not result_token):
            self._status = "当前私人资料结果不可打开；请重新核验目录与正文授权。"
            return {}
        target = self._index_open_targets.get(str(result_token))
        visible = next((row for row in self._index_results
                        if row.get("sourceToken") == str(result_token)), None)
        if (target is None or visible is None
                or str(target.get("alias", "")) != self._index_selected_alias
                or int(target.get("generation", -1)) != self._index_generation):
            self._status = "该搜索结果已过期；没有打开原件，请重新搜索。"
            return {}
        try:
            facts = self._index_facts(self._index_selected_alias)
            if (not facts["search_authorized"] or not facts["body_authorized"]
                    or facts["auth_version"] != target.get("auth_version")):
                raise KnowledgeLabError("authorization_changed", "目录或正文授权已变化。")
            candidate = self._service.validate_source_for_open(
                int(target["directory_id"]), str(target["source_path"]),
            )
            if candidate.suffix.casefold() not in {".txt", ".md", ".csv"}:
                raise KnowledgeLabError("source_type", "只允许打开已授权索引的 TXT、MD 或 CSV 原件。")
            token = secrets.token_urlsafe(32)
            self._index_open_intent = {
                "token": token,
                "result_token": str(result_token),
                "alias": self._index_selected_alias,
                "directory_id": int(target["directory_id"]),
                "source_path": str(candidate),
                "identity": target["identity"],
                "auth_version": facts["auth_version"],
                "generation": self._index_generation,
                "expires_at": time.monotonic() + 90.0,
            }
            self._status = "请确认通过 Windows 文件关联打开此条已授权索引原件；可能启动关联应用。"
            return {
                "token": token,
                "fileName": str(visible.get("fileName", "")),
                "relativePath": str(visible.get("relativePath", "")),
                "operation": "open_indexed_source",
                "expiresInSeconds": 90,
                "warning": "将重新核验目录搜索授权、正文同意及文件身份；不会记录正文。",
            }
        except BaseException:
            self._index_open_intent.clear()
            self._status = "目录授权、正文同意或源文件身份无法核验；没有打开原件。"
            return {}

    def cancel_index_source_open(self, token: str) -> bool:
        self._assert_owner()
        if token and token == self._index_open_intent.get("token"):
            self._index_open_intent.clear()
            self._status = "已取消打开原件；没有调用 Windows 文件关联。"
            return True
        return False

    def confirm_index_source_open(self, token: str) -> bool:
        """Consume one confirmation and delegate the protected handoff to V1."""
        self._assert_owner()
        self._assert_not_busy()
        self._assert_mutation_allowed()
        intent = self._index_open_intent
        if not intent or not token or token != intent.get("token"):
            self._status = "原件打开确认已过期、替换或重复使用；没有打开文件。"
            return False
        # Consume before any external handoff so a duplicate click cannot reopen it.
        consumed = dict(intent)
        self._index_open_intent.clear()
        if (time.monotonic() > float(consumed.get("expires_at", 0.0))
                or not self._index_view_active
                or str(consumed.get("alias", "")) != self._index_selected_alias
                or int(consumed.get("generation", -1)) != self._index_generation
                or not any(row.get("sourceToken") == consumed.get("result_token")
                           for row in self._index_results)):
            self._status = "原件打开确认已过期或搜索结果变化；没有打开文件。"
            return False
        target = self._index_open_targets.get(str(consumed.get("result_token", "")))
        if target is None:
            self._status = "原件打开目标已失效；没有打开文件。"
            return False
        handoff_attempted = False
        try:
            facts = self._index_facts(str(consumed["alias"]))
            if (not facts["search_authorized"] or not facts["body_authorized"]
                    or facts["auth_version"] != consumed.get("auth_version")
                    or target.get("auth_version") != consumed.get("auth_version")):
                self._status = "目录搜索授权或正文同意已变化；没有打开原件。"
                return False
            candidate = self._service.validate_source_for_open(
                int(consumed["directory_id"]), str(consumed["source_path"]),
            )
            if candidate.suffix.casefold() not in {".txt", ".md", ".csv"}:
                self._status = "文件类型不属于允许的索引原件；没有打开文件。"
                return False
            expected_identity = target["identity"]
            tasks = self._tasks
            if tasks is None or not hasattr(tasks, "open_authorized_indexed_text_file"):
                self._status = "V1 文件关联打开服务不可用；没有打开原件。"
                return False
            directory_id = int(consumed["directory_id"])
            service = self._service
            handoff_attempted = True
            tasks.open_authorized_indexed_text_file(
                directory_id, str(candidate), expected_identity=expected_identity,
                second_layer_guard=lambda root, checked, recursive, authorization_connection:
                    service.source_open_guard(
                        directory_id, root, checked, expected_identity, recursive,
                        authorization_connection,
                    ),
            )
            self._status = "已向 Windows 请求使用文件关联打开原件；未确认关联应用是否完成加载。"
            return True
        except BaseException:
            # The one-shot token stays consumed. A failed handoff never triggers
            # an automatic retry and the UI receives no local path or body text.
            self._status = (
                "打开请求失败或结果无法确认；未自动重试，请按需重新搜索并检查系统状态。"
                if handoff_attempted else
                "授权或文件身份复核失败；没有打开原件，请重新搜索并核验目录状态。"
            )
            return False

    @property
    def index_confirmation(self) -> dict[str, object]:
        return {
            key: value for key, value in self._index_intent.items()
            if not str(key).startswith("_")
        }

    @property
    def index_busy(self) -> bool:
        return self._index_busy

    @property
    def index_unresolved(self) -> bool:
        return self._index_unresolved

    @property
    def index_cleanup_retry_available(self) -> bool:
        operation = self._index_unknown_operation
        if not self._index_unresolved or not isinstance(operation, dict):
            return False
        if operation.get("operation") not in {"revoke_body", "revoke_directory"}:
            return False
        facts = operation.get("post_facts")
        if not isinstance(facts, dict):
            return False
        access_blocked = not bool(facts.get("search_authorized", True)) or not bool(
            facts.get("body_authorized", True)
        )
        return access_blocked and int(facts.get("cache_rows", 0) or 0) > 0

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
        if self._persistent_mode:
            self._refresh_persistent_index_roots()
        if not self._index_view_active:
            self._status = "请先打开本地资料索引页，再选择已登记目录。"
            return False
        if alias not in self._index_roots:
            self._status = ("只能选择文件工具中已登记的目录。" if self._persistent_mode
                            else "只能选择本次实验提供的固定合成目录。")
            return False
        pending = self._index_unknown_operation
        if self._index_unresolved and pending and alias != pending.get("alias"):
            self._status = "原目录仍有未核验操作；已阻止切换，需回到原对象完成只读复核。"
            return False
        if alias != self._index_selected_alias or self._persistent_mode:
            self._clear_index_intent()
            self._index_generation += 1
            self._clear_index_results()
            self._index_query = ""
        self._index_selected_alias = alias
        if self._index_unresolved:
            self._status = "此目录保留原有未核验操作；请执行针对该目录的只读复核。"
            return True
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
                "reason": ("请先在文件工具中登记此目录并单独授予搜索权限；不会读取目录内容。"
                           if self._persistent_mode else
                           "该固定目录尚未取得第一层搜索授权；不会读取目录内容。"),
            }
            self._status = ("请先在文件工具中登记目录并授予目录搜索权限；此时不会读取文件名或正文。"
                            if self._persistent_mode else
                            "尚未授权目录搜索；此时不会读取文件名或正文。")
            return True
        return self.refresh_index_status()

    def preview_index_directory_authorization(self, alias: str, recursive: bool = False) -> dict[str, object]:
        self._assert_owner()
        self._assert_not_busy()
        self._assert_mutation_allowed()
        if not self._index_view_active:
            self._status = "请先打开本地资料索引页，再确认目录授权。"
            return {}
        if not self._require_fresh_index_status():
            return {}
        if self._persistent_mode:
            self._status = "目录登记与第一层搜索权限由文件工具管理；本页只处理独立的正文读取同意。"
            return {}
        if self._closing_requested or alias not in self._index_roots:
            self._status = "只能对固定合成目录发起本次实验授权。"
            return {}
        try:
            if recursive and alias != "research":
                raise KnowledgeLabError("scope", "只有研究资料演练目录提供受限子目录范围。")
            facts = self._index_facts(alias)
            preview = self._new_index_intent(
                "directory", "登记或更新目录搜索授权", alias,
                recursive=bool(recursive),
                clearsCache=bool(facts["cache_rows"] or facts["body_authorized"]),
                cacheRows=int(facts["cache_rows"]),
            )
            self._status = "请确认固定合成目录、搜索范围及可能清除的旧索引缓存。"
            return preview
        except KnowledgeLabError as exc:
            self._status = exc.public_message
            return {}

    def confirm_index_directory_authorization(self, token: str) -> bool:
        self._assert_owner()
        self._assert_not_busy()
        self._assert_mutation_allowed()
        if self._persistent_mode:
            self._clear_index_intent()
            self._status = "持久目录搜索权限必须通过文件工具的登记与授权流程管理。"
            return False
        if not self._index_view_active:
            self._clear_index_intent()
            self._status = "本地资料索引页已关闭；旧确认已失效。"
            return False
        consumed = self._consume_index_intent(token, "directory")
        if consumed is None:
            return False
        intent, facts = consumed
        alias = str(intent["alias"])
        anchor = self._begin_index_operation("directory", alias, facts)
        try:
            root = self._validate_fixed_root(alias)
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
                raise KnowledgeLabError("authorization_readback", "目录授权提交后回读不一致。")
            self._index_directory_ids[alias] = directory_id
            self._index_selected_alias = alias
            post = self._index_facts(alias)
            if not post["search_authorized"]:
                raise KnowledgeLabError("authorization_readback", "目录搜索权限提交后未能回读。")
            if post["body_authorized"]:
                if ((post["consent_recursive"] and not post["search_recursive"])
                        or (not post["consent_recursive"] and int(post["nested_cache_rows"]))):
                    raise KnowledgeLabError("authorization_readback", "V1 正文范围或缓存超出当前目录权限。")
                self._index_status = {
                    "state": str(post["body_state"]), "bodyAuthorized": True,
                    "fileCount": int(post["cache_rows"]), "textBytes": int(post["cache_bytes"]),
                    "reason": (
                        "目录权限已更新；V1 保留正文同意，并将有效范围限制在目录第一层。"
                        if not post["consent_recursive"] else
                        "目录权限已更新；正文同意、有效范围和缓存已按 V1 结果回读。"
                    ),
                }
            else:
                if int(post["cache_rows"]):
                    raise KnowledgeLabError("authorization_readback", "目录授权调整后仍有无正文同意依据的缓存。")
                self._index_status = {
                    "state": "first_layer_only", "bodyAuthorized": False,
                    "fileCount": 0, "textBytes": 0,
                    "reason": "目录搜索权限已登记；读取正文仍需第二次单独授权。",
                }
            self._settle_index_operation(anchor, {"outcome": "registered", "directoryId": directory_id}, post)
            self._clear_index_results()
            self._status = "第一层目录搜索权限已登记；正文索引仍关闭，来源文件未读取。"
            return True
        except BaseException:
            self._retain_index_unknown(anchor, {"outcome": "raised_or_unverified"}, self._try_index_facts(alias))
            self._status = "目录授权结果无法核验；已锁定写入，请执行只读状态复核或放弃本次实验。"
            return False

    def preview_index_body_consent(self) -> dict[str, object]:
        self._assert_owner()
        self._assert_not_busy()
        self._assert_mutation_allowed()
        if not self._index_view_active:
            self._status = "请先打开本地资料索引页，再确认正文授权。"
            return {}
        if not self._require_fresh_index_status():
            return {}
        alias = self._index_selected_alias
        try:
            facts = self._index_facts(alias)
            if not alias or not facts["search_authorized"]:
                raise KnowledgeLabError("directory_permission", "请先完成第一层目录搜索授权。")
            preview = self._new_index_intent(
                "body", "重新确认正文索引授权" if facts["body_authorized"] else "单独授权读取正文",
                alias, clearsCache=bool(facts["cache_rows"] or facts["body_authorized"]),
                cacheRows=int(facts["cache_rows"]),
            )
            self._status = "请确认 V1 正文授权；重新同意会清除该目录现有索引缓存。"
            return preview
        except KnowledgeLabError as exc:
            self._status = exc.public_message
            return {}

    def confirm_index_body_consent(self, token: str) -> bool:
        self._assert_owner()
        self._assert_not_busy()
        self._assert_mutation_allowed()
        if not self._index_view_active:
            self._clear_index_intent()
            self._status = "本地资料索引页已关闭；旧确认已失效。"
            return False
        consumed = self._consume_index_intent(token, "body")
        if consumed is None:
            return False
        intent, facts = consumed
        alias = str(intent["alias"])
        directory_id = int(facts["directory_id"] or 0)
        anchor = self._begin_index_operation("body", alias, facts)
        was_missing = not self._assert_store_path()
        try:
            if not directory_id:
                raise KnowledgeLabError("directory_permission", "第一层目录搜索授权已失效。")
            self._service.enable_indexing(directory_id, user_confirmed=True)
            self._capture_explicit_index_database_creation(was_missing)
            status = self._service.index_status(directory_id)
            if status is None:
                raise KnowledgeLabError("body_consent", "正文授权写入后未能读回。")
            post = self._index_facts(alias)
            if not post["body_authorized"]:
                raise KnowledgeLabError("body_consent", "正文授权回读不一致。")
            self._index_status = self._index_status_value(status)
            self._index_status["reason"] = "正文授权已保存；尚未读取文件正文。请主动开始建立索引。"
            self._clear_index_results()
            self._settle_index_operation(anchor, {"outcome": "consent_enabled", "directoryId": directory_id}, post)
            self._status = "正文授权已单独记录；尚未启动索引或读取来源文件。"
            return True
        except BaseException:
            if was_missing and os.path.lexists(self._database_path):
                try:
                    self._capture_explicit_index_database_creation(True)
                except BaseException:
                    pass
            post = self._try_index_facts(alias)
            self._retain_index_unknown(anchor, {"outcome": "raised_or_unverified", "directoryId": directory_id}, post)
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
            self._clear_index_intent()
            self._status = "已取消确认；授权和正文索引均未改变。"
            return True
        return False

    def _require_index_view(self) -> bool:
        if self._index_view_active:
            return True
        self._status = "本地资料索引页已关闭；不会继续读取或授权正文。"
        return False

    def _require_fresh_index_status(self) -> bool:
        if str(self._index_status.get("state", "")) != "stale":
            return True
        self._status = "授权状态已过期；请先主动复核，再进行搜索或授权操作。"
        return False

    def set_index_view_active(self, active: bool) -> bool:
        self._assert_owner()
        active = bool(active)
        if self._index_view_active == active:
            if active and self._persistent_mode:
                self._refresh_persistent_index_roots()
            return True
        self._index_view_active = active
        self._clear_index_intent()
        if active and self._persistent_mode:
            self._refresh_persistent_index_roots()
        if not active:
            self._clear_index_results()
            self._index_query = ""
            self._index_generation += 1
            if not self._index_unresolved:
                self._index_status.update({
                    "state": "stale", "bodyAuthorized": False,
                    "reason": "索引页已离开；旧授权状态不再用于操作。请返回后主动复核。",
                })
            self._status = "已离开正文索引页；旧结果与确认已清除，运行中的搜索结果不会发布。"
        return True

    def set_index_query(self, query: str) -> bool:
        self._assert_owner()
        if not self._require_index_view():
            return False
        if not isinstance(query, str) or len(query) > MAX_QUERY_CHARS:
            self._clear_index_results()
            self._index_query = ""
            self._status = "本地查询最多 120 个字符；旧结果已清除。"
            return False
        if query != self._index_query:
            self._clear_index_results()
            self._index_query = query
            self._index_generation += 1
        return True

    def _submit_index_job(
        self, kind: str, callback, *, cancel_event: threading.Event | None = None,
        auth_version: tuple[object, ...] | None = None,
        operation: dict[str, object] | None = None,
        watch: sqlite3.Connection | None = None,
        watch_version: int | None = None,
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
        self._index_job_auth_version = auth_version
        self._index_job_watch = watch
        self._index_job_watch_version = watch_version
        if operation is not None:
            self._index_active_operation = operation
            self._index_unknown_operation = operation
            self._index_unresolved = True
            self._index_job_operation_id = str(operation.get("operation_id", ""))
        self._index_cancel_event = cancel_event
        try:
            future = self._executor.submit(callback)
        except BaseException:
            self._clear_index_job_watch()
            self._index_busy = False
            self._status = "本地资料读取任务未能启动；没有发布结果。"
            return False
        self._index_busy = True
        self._index_future = future
        self._status = {
            "status": "正在核验本地索引状态；核验可能清理已失效缓存。",
            "build": "正在逐项读取授权的合成资料；最多处理 1000 个文件且每个不超过 1 MiB。",
            "search": "正在本地搜索已授权索引；查询词不会写入任务、审计或日志。",
            "revoke_body": "正在撤销正文授权并核验该目录缓存清理结果。",
            "revoke_directory": "目录搜索权限已撤回；正在核验并清除正文缓存。",
        }.get(kind, "正在执行本地资料操作。")
        return True

    def refresh_index_status(self) -> bool:
        self._assert_owner()
        self._assert_not_busy()
        if not self._require_index_view():
            self._clear_index_results()
            self._index_query = ""
            return False
        if self._index_unresolved:
            self._status = "存在未核验操作；刷新不能解除原操作锁定，请按原对象执行只读复核。"
            return False
        alias = self._index_selected_alias
        try:
            facts = self._index_facts(alias)
            directory_id = int(facts["directory_id"] or 0)
            if not directory_id or not facts["search_authorized"]:
                self._clear_index_results()
                self._index_query = ""
                cache_rows = int(facts["cache_rows"])
                self._index_status = {
                    "state": "not_authorized", "bodyAuthorized": False,
                    "fileCount": cache_rows, "textBytes": 0,
                    "reason": "访问已阻止；"
                    + (f"仍有 {cache_rows} 条旧索引缓存，尚未清除。" if cache_rows
                       else "没有发现索引缓存。"),
                }
                self._status = "目录搜索授权未开启；正文访问已阻止，缓存事实已单独显示。"
                return True
            if not facts["body_authorized"]:
                self._clear_index_results()
                self._index_query = ""
                cache_rows = int(facts["cache_rows"])
                self._index_status = {
                    "state": "not_authorized", "bodyAuthorized": False,
                    "fileCount": cache_rows, "textBytes": 0,
                    "reason": "正文访问已阻止；"
                    + (f"仍有 {cache_rows} 条旧索引缓存，尚未清除。" if cache_rows
                       else "没有发现索引缓存。"),
                }
                self._status = "正文授权不可用；旧命中已清除，未返回任何索引内容。"
                return True
        except KnowledgeLabError as exc:
            self._clear_index_results()
            self._index_query = ""
            self._index_status = {
                "state": "blocked", "bodyAuthorized": False,
                "fileCount": 0, "textBytes": 0, "reason": exc.public_message,
            }
            self._status = exc.public_message
            return False
        self._clear_index_results()
        self._index_query = ""
        return self._submit_index_job(
            "status", lambda: self._service.index_status(directory_id),
            auth_version=facts["auth_version"],
        )

    def preview_index_build(self) -> dict[str, object]:
        self._assert_owner()
        self._assert_not_busy()
        self._assert_mutation_allowed()
        if not self._require_index_view():
            return {}
        if not self._require_fresh_index_status():
            return {}
        alias = self._index_selected_alias
        try:
            facts = self._index_facts(alias)
            if not facts["search_authorized"] or not facts["body_authorized"]:
                raise KnowledgeLabError("body_consent", "目录及正文授权必须同时有效后才能建立索引。")
            preview = self._new_index_intent(
                "build", "建立或更新本地正文索引", alias,
                clearsCache=bool(facts["cache_rows"]), cacheRows=int(facts["cache_rows"]),
            )
            self._status = "确认后将逐项更新本地索引；V1 服务会先清除该目录旧缓存。"
            return preview
        except KnowledgeLabError as exc:
            self._status = exc.public_message
            return {}

    def confirm_index_build(self, token: str) -> bool:
        self._assert_owner()
        self._assert_not_busy()
        self._assert_mutation_allowed()
        if not self._require_index_view():
            self._clear_index_intent()
            return False
        consumed = self._consume_index_intent(token, "build")
        if consumed is None:
            return False
        _intent, facts = consumed
        alias = self._index_selected_alias
        directory_id = int(facts["directory_id"] or 0)
        if not directory_id or not facts["search_authorized"] or not facts["body_authorized"]:
            self._status = "授权已变化；没有提交索引。"
            return False
        event = threading.Event()
        anchor = self._begin_index_operation("build", alias, facts)
        started = self._submit_index_job(
            "build", lambda: self._service.build_index(
                directory_id, user_requested=True, cancel_event=event,
            ), cancel_event=event, auth_version=facts["auth_version"], operation=anchor,
        )
        if not started:
            self._retain_index_unknown(anchor, {"outcome": "submission_not_verified"}, self._try_index_facts(alias))
        return started

    def start_index_build(self, token: str = "") -> bool:
        if not token:
            self._status = "建立或更新索引需要先预览并确认本次操作。"
            return False
        return self.confirm_index_build(token)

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
        if not self._require_index_view():
            self._clear_index_results()
            self._index_query = ""
            return False
        if not self._require_fresh_index_status():
            self._clear_index_results()
            self._index_query = ""
            return False
        if not isinstance(query, str) or len(query) > MAX_QUERY_CHARS:
            self._clear_index_results()
            self._index_query = ""
            self._status = "本地查询最多 120 个字符；没有保存查询词。"
            return False
        self._clear_index_results()
        if not query.strip():
            self._index_query = ""
            self._status = "请输入查询词；没有读取索引正文。"
            return False
        alias = self._index_selected_alias
        watch = None
        try:
            watch, watch_version = self._open_private_watch()
            facts = self._index_facts(alias)
            directory_id = int(facts["directory_id"] or 0)
            if not directory_id or not facts["search_authorized"]:
                raise KnowledgeLabError("directory_permission", "目录搜索权限已撤回；没有返回缓存正文。")
            if not facts["body_authorized"]:
                if watch is not None:
                    watch.close()
                    watch = None
                self._clear_index_results()
                self._index_query = ""
                self._status = "正文搜索需要第二层独立授权；查询尚未发送给索引服务。"
                return False
            if watch is None:
                raise KnowledgeLabError("index_watch", "授权变化观察不可用；没有返回缓存正文。")
            if self._watch_changed(watch, watch_version):
                raise KnowledgeLabError("authorization_changed", "正文授权在搜索开始前发生变化；请重新复核。")
        except KnowledgeLabError as exc:
            if watch is not None:
                try:
                    watch.close()
                except sqlite3.Error:
                    pass
            self._clear_index_results()
            self._index_query = ""
            # Do not leave a previously true authorization badge visible after
            # the first-layer directory grant or its identity has changed.
            try:
                current = self._index_facts(alias)
                if not current["search_authorized"] or not current["body_authorized"]:
                    cache_rows = int(current["cache_rows"])
                    self._index_status = {
                        "state": "not_authorized", "bodyAuthorized": False,
                        "fileCount": cache_rows, "textBytes": 0,
                        "reason": (
                            "访问已阻止；"
                            + (f"仍有 {cache_rows} 条旧索引缓存，尚未清除。" if cache_rows
                               else "没有发现索引缓存。")
                        ),
                    }
                    self._status = "目录或正文授权已失效；结果已隐藏，缓存事实已单独显示。"
                    return False
            except BaseException:
                self._index_status = {
                    "state": "blocked", "bodyAuthorized": False,
                    "fileCount": int(self._index_status.get("fileCount", 0)), "textBytes": 0,
                    "reason": "目录身份或授权无法核验；正文访问已阻止，当前缓存数量未知。",
                }
            self._status = exc.public_message
            return False
        self._index_query = query
        self._index_generation += 1
        if not self._submit_index_job(
            "search", lambda: self._service.search_index(directory_id, query, MAX_INDEX_RESULTS),
            auth_version=facts["auth_version"], watch=watch, watch_version=watch_version,
        ):
            if watch is not None and self._index_job_watch is not watch:
                try:
                    watch.close()
                except sqlite3.Error:
                    pass
            return False
        self._status = "正在本地搜索已授权正文；搜索词不会写入任务、权限审计、诊断或日志。"
        return True

    def preview_index_body_revoke(self) -> dict[str, object]:
        self._assert_owner()
        self._assert_not_busy()
        self._assert_mutation_allowed()
        if not self._require_index_view():
            return {}
        if not self._require_fresh_index_status():
            return {}
        alias = self._index_selected_alias
        try:
            facts = self._index_facts(alias)
            if not facts["body_authorized"] and not facts["cache_rows"]:
                raise KnowledgeLabError("body_consent", "该目录没有有效正文授权或待清理缓存。")
            preview = self._new_index_intent(
                "revoke_body", "撤销正文授权并清除该目录索引缓存", alias,
                clearsCache=True, cacheRows=int(facts["cache_rows"]),
            )
            self._status = "确认后将撤销第二层正文同意，并由 V1 服务清除该目录旧索引缓存。"
            return preview
        except KnowledgeLabError as exc:
            self._status = exc.public_message
            return {}

    def confirm_index_body_revoke(self, token: str) -> bool:
        self._assert_owner()
        self._assert_not_busy()
        self._assert_mutation_allowed()
        if not self._require_index_view():
            self._clear_index_intent()
            return False
        consumed = self._consume_index_intent(token, "revoke_body")
        if consumed is None:
            return False
        _intent, facts = consumed
        alias = self._index_selected_alias
        directory_id = int(facts["directory_id"] or 0)
        if not directory_id:
            self._status = "目录身份已变化；未提交正文撤权。"
            return False
        anchor = self._begin_index_operation("revoke_body", alias, facts)
        self._clear_index_results()
        self._index_query = ""
        self._index_status.update({
            "state": "unknown", "bodyAuthorized": False,
            "reason": "正文撤权已提交；访问结果已隐藏，等待 V1 撤权及缓存回读。",
        })

        def revoke_and_verify():
            removed = bool(self._service.disable_indexing(directory_id))
            self._assert_store_path()
            connection = sqlite3.connect(self._database_path, timeout=2.0)
            try:
                cache_rows = int(connection.execute(
                    "SELECT COUNT(*) FROM indexed_text_files WHERE directory_id=?", (directory_id,),
                ).fetchone()[0])
            finally:
                connection.close()
            return {"removed": removed, "cacheRows": cache_rows, "directoryId": directory_id}

        return self._submit_index_job(
            "revoke_body", revoke_and_verify, auth_version=facts["auth_version"], operation=anchor,
        )

    def revoke_index_body_consent(self, token: str = "") -> bool:
        if not token:
            self._status = "撤销正文授权需要先预览并确认清理影响。"
            return False
        return self.confirm_index_body_revoke(token)

    def preview_index_directory_revoke(self) -> dict[str, object]:
        self._assert_owner()
        self._assert_not_busy()
        self._assert_mutation_allowed()
        if not self._require_index_view():
            return {}
        if not self._require_fresh_index_status():
            return {}
        alias = self._index_selected_alias
        try:
            facts = self._index_facts(alias)
            if not facts["search_authorized"]:
                raise KnowledgeLabError("directory_permission", "该目录没有有效的第一层搜索授权。")
            preview = self._new_index_intent(
                "revoke_directory", "撤销目录搜索授权并清除正文缓存", alias,
                clearsCache=True, cacheRows=int(facts["cache_rows"]),
            )
            self._status = "确认后将撤销第一层目录搜索授权、正文同意及现有索引缓存。"
            return preview
        except KnowledgeLabError as exc:
            self._status = exc.public_message
            return {}

    def confirm_index_directory_revoke(self, token: str) -> bool:
        self._assert_owner()
        self._assert_not_busy()
        self._assert_mutation_allowed()
        if not self._require_index_view():
            self._clear_index_intent()
            return False
        consumed = self._consume_index_intent(token, "revoke_directory")
        if consumed is None:
            return False
        _intent, facts = consumed
        alias = self._index_selected_alias
        directory_id = int(facts["directory_id"] or 0)
        if not directory_id:
            self._status = "目录身份已变化；未提交目录撤权。"
            return False
        anchor = self._begin_index_operation("revoke_directory", alias, facts)
        self._clear_index_results()
        self._index_query = ""
        self._index_status.update({
            "state": "unknown", "bodyAuthorized": False,
            "reason": "目录撤权已提交；正文结果已隐藏，等待授权与缓存回读。",
        })
        try:
            if self._persistent_mode:
                if self._directory_registry is None or not self._directory_registry.revoke(
                        alias, "filesystem.search"):
                    raise KnowledgeLabError("directory_permission", "文件工具目录搜索撤权未能提交。")
            else:
                self._tasks.set_file_directory_grant(
                    directory_id, "file.search", "filesystem.search", False,
                )
            grant = self._tasks.store.file_directory_grant(
                directory_id, "file.search", "filesystem.search",
            )
            if grant is None or bool(grant["enabled"]):
                raise KnowledgeLabError("directory_permission", "目录搜索撤权未能回读。")
            post_revoke = self._index_facts(alias)
            if post_revoke["search_authorized"]:
                raise KnowledgeLabError("directory_permission", "目录搜索授权仍然有效。")
            anchor["permission_after_revoke"] = post_revoke["permission_version"]
            anchor["receipt"] = {"outcome": "permission_revoked", "directoryId": directory_id}
            self._clear_index_results()
        except BaseException:
            self._retain_index_unknown(
                anchor, {"outcome": "revoke_write_unverified", "directoryId": directory_id},
                self._try_index_facts(alias),
            )
            self._status = "目录授权撤回结果未知；已立即阻断正文结果，缓存状态待复核。"
            return False

        def revoke_cache():
            removed = bool(self._service.disable_indexing(directory_id))
            self._assert_store_path()
            connection = sqlite3.connect(self._database_path, timeout=2.0)
            try:
                cache_rows = int(connection.execute(
                    "SELECT COUNT(*) FROM indexed_text_files WHERE directory_id=?", (directory_id,),
                ).fetchone()[0])
            finally:
                connection.close()
            return {"removed": removed, "cacheRows": cache_rows, "directoryId": directory_id}

        return self._submit_index_job(
            "revoke_directory", revoke_cache, auth_version=facts["auth_version"], operation=anchor,
        )

    def revoke_index_directory_search(self, token: str = "") -> bool:
        if not token:
            self._status = "撤销目录搜索授权需要先预览并确认清理影响。"
            return False
        return self.confirm_index_directory_revoke(token)

    def preview_index_cleanup_retry(self) -> dict[str, object]:
        """Offer only a token-bound cleanup retry for an already blocked target."""
        self._assert_owner()
        self._assert_not_busy()
        if not self._require_index_view():
            return {}
        operation = self._index_unknown_operation
        if (not self._index_unresolved or not isinstance(operation, dict)
                or operation.get("operation") not in {"revoke_body", "revoke_directory"}):
            self._status = "当前未决对象没有可安全重试的缓存清理操作。"
            return {}
        alias = str(operation.get("alias", ""))
        try:
            facts = self._index_facts(alias)
            if (facts["directory_id"] != operation.get("directory_id")
                    or facts["root_identity"] != operation.get("root_identity")):
                raise KnowledgeLabError("intent_target", "原目录身份已变化；不允许重试清理。")
            if facts["search_authorized"] and facts["body_authorized"]:
                raise KnowledgeLabError("access_active", "资料访问尚未被阻止；不允许单独重试清理。")
            if int(facts["cache_rows"]) <= 0:
                raise KnowledgeLabError("cache_absent", "当前未发现待清理缓存；需对照原回执复核。")
            preview = self._new_index_intent(
                "cleanup_retry", "重试清理已阻止访问的旧索引缓存", alias,
                clearsCache=True, cacheRows=int(facts["cache_rows"]),
                _unresolved_operation_id=operation.get("operation_id"),
            )
            self._status = "访问已阻止但缓存仍存在；请确认再次调用 V1 撤权清理并核验结果。"
            return preview
        except KnowledgeLabError as exc:
            self._status = exc.public_message
            return {}

    def confirm_index_cleanup_retry(self, token: str) -> bool:
        self._assert_owner()
        self._assert_not_busy()
        if not self._require_index_view():
            self._clear_index_intent()
            return False
        operation = self._index_unknown_operation
        if not self._index_unresolved or not isinstance(operation, dict):
            self._clear_index_intent()
            self._status = "原未决操作已变化；没有启动缓存清理。"
            return False
        consumed = self._consume_index_intent(token, "cleanup_retry")
        if consumed is None:
            return False
        intent, facts = consumed
        if (intent.get("_unresolved_operation_id") != operation.get("operation_id")
                or facts["directory_id"] != operation.get("directory_id")
                or facts["root_identity"] != operation.get("root_identity")
                or (facts["search_authorized"] and facts["body_authorized"])
                or int(facts["cache_rows"]) <= 0):
            self._status = "清理确认对应的原对象、访问状态或缓存已变化；需要重新复核。"
            return False
        attempts = operation.setdefault("cleanup_attempts", [])
        attempt_id = secrets.token_urlsafe(18)
        attempts.append({"attempt_id": attempt_id, "outcome": "pending", "cache_rows_before": facts["cache_rows"]})
        operation["receipt"] = {"outcome": "cleanup_retry_pending", "attempt_id": attempt_id}
        self._clear_index_results()
        self._index_query = ""

        def retry_cleanup():
            directory_id = int(facts["directory_id"])
            removed = bool(self._service.disable_indexing(directory_id))
            self._assert_store_path()
            connection = sqlite3.connect(self._database_path, timeout=2.0)
            try:
                cache_rows = int(connection.execute(
                    "SELECT COUNT(*) FROM indexed_text_files WHERE directory_id=?", (directory_id,),
                ).fetchone()[0])
            finally:
                connection.close()
            return {"removed": removed, "cacheRows": cache_rows, "directoryId": directory_id}

        if not self._submit_index_job(
            "cleanup_retry", retry_cleanup, auth_version=facts["auth_version"], operation=operation,
        ):
            attempts[-1]["outcome"] = "submission_not_verified"
            self._retain_index_unknown(operation, operation["receipt"], self._try_index_facts(operation["alias"]))
            return False
        self._index_job_operation_id = attempt_id
        return True

    def _begin_index_operation(self, kind: str, alias: str, facts: dict[str, object]) -> dict[str, object]:
        anchor = {
            "operation_id": secrets.token_urlsafe(24),
            "operation": kind, "alias": alias, "directory_id": facts.get("directory_id"),
            "root_identity": facts.get("root_identity"),
            "permission_before": facts.get("permission_version"),
            "auth_before": facts.get("auth_version"),
            "before_cache_rows": facts.get("cache_rows"),
            "before_cache_bytes": facts.get("cache_bytes"),
            "receipt": {"outcome": "pending"}, "receipts": [], "post_facts": None,
        }
        self._index_active_operation = anchor
        self._index_unknown_operation = anchor
        self._index_unresolved = True
        return anchor

    def _settle_index_operation(self, anchor, receipt, post) -> None:
        anchor.setdefault("receipts", []).append(dict(receipt))
        anchor["receipt"] = dict(receipt)
        anchor["post_facts"] = {
            "permission_version": post.get("permission_version"),
            "auth_version": post.get("auth_version"),
            "body_state": post.get("body_state"),
            "cache_rows": post.get("cache_rows"),
            "cache_bytes": post.get("cache_bytes"),
        }
        anchor["verified"] = True
        if self._index_active_operation is anchor:
            self._index_active_operation = None
        if self._index_unknown_operation is anchor:
            self._index_unknown_operation = None
        self._index_unresolved = False

    def _retain_index_unknown(self, anchor, receipt, post=None) -> None:
        anchor.setdefault("receipts", []).append(dict(receipt))
        anchor["receipt"] = dict(receipt)
        if post is not None:
            anchor["post_facts"] = {
                "permission_version": post.get("permission_version"),
                "auth_version": post.get("auth_version"),
                "body_state": post.get("body_state"),
                "cache_rows": post.get("cache_rows"),
                "cache_bytes": post.get("cache_bytes"),
                "search_authorized": post.get("search_authorized"),
                "body_authorized": post.get("body_authorized"),
            }
        anchor["verified"] = False
        self._index_active_operation = None
        self._index_unknown_operation = anchor
        self._index_unresolved = True
        self._index_status.update({
            "state": "unknown", "bodyAuthorized": False,
            "fileCount": int(post.get("cache_rows", 0)) if post is not None else 0,
            "reason": (
                ("访问已阻止；" if post is not None and
                 (not post.get("search_authorized") or not post.get("body_authorized")) else "访问状态未知；")
                + ("索引缓存仍存在，尚未清除。" if post is not None and int(post.get("cache_rows", 0))
                   else "缓存状态未能完整核验。")
                + "原操作回执已保留，后续访问保持阻断。"
            ),
        })
        self._clear_index_results()
        self._index_query = ""

    def _try_index_facts(self, alias):
        try:
            return self._index_facts(alias)
        except BaseException:
            return None

    def finish_index_job(self, generation: int, future: Future) -> bool:
        self._assert_owner()
        if future is not self._index_future:
            return False
        kind = self._index_job_kind
        alias = self._index_job_alias
        auth_version = self._index_job_auth_version
        anchor = self._index_active_operation
        self._index_future = None
        self._index_busy = False
        self._index_cancel_event = None
        try:
            result = future.result()
        except BaseException:
            self._clear_index_job_watch()
            if kind in {"build", "revoke_body", "revoke_directory", "cleanup_retry"}:
                operation = anchor or self._index_unknown_operation or {
                    "operation": kind, "alias": alias, "directory_id": self._index_directory_ids.get(alias),
                    "permission_before": None, "auth_before": auth_version, "before_cache_rows": None,
                }
                self._retain_index_unknown(
                    operation, {"outcome": "worker_raised", "directoryId": operation.get("directory_id")},
                    self._try_index_facts(alias),
                )
                if kind == "cleanup_retry":
                    for attempt in operation.get("cleanup_attempts", []):
                        if attempt.get("attempt_id") == self._index_job_operation_id:
                            attempt["outcome"] = "worker_raised"
                self._status = "资料写入线程异常；原操作对象与结果证据已保留，继续阻止读取和切换。"
            else:
                self._clear_index_results()
                self._index_status.update({
                    "state": "unknown", "bodyAuthorized": False,
                    "reason": "资料读取或状态查询异常；已隐藏旧结果并阻止正文展示。",
                })
                self._status = "资料读取异常；权限、索引和缓存状态需要只读复核。"
            return False

        context_current = (
            generation == self._index_generation and alias == self._index_selected_alias
            and self._index_view_active and not self._closed and not self._closing_requested
        )
        if kind == "search":
            if not context_current:
                self._clear_index_job_watch()
                self._clear_index_results()
                self._index_query = ""
                self._status = "搜索结果已过期或索引页已离开；旧正文已清除。"
                return False
            watch_changed = self._watch_changed(
                self._index_job_watch, self._index_job_watch_version,
            )
            if watch_changed:
                self._clear_index_job_watch()
                current = self._try_index_facts(alias)
                cache_rows = int(current.get("cache_rows", 0)) if isinstance(current, dict) else 0
                self._clear_index_results()
                self._index_query = ""
                self._index_status = {
                    "state": "stale", "bodyAuthorized": False,
                    "fileCount": cache_rows, "textBytes": 0,
                    "reason": "搜索期间私人授权数据库发生变化；旧结果已丢弃，请重新核验授权。",
                }
                self._status = "搜索期间授权版本发生变化；已拒绝发布原工作线程结果。"
                return False
            try:
                current = self._index_facts(alias)
            except KnowledgeLabError as exc:
                self._clear_index_job_watch()
                self._clear_index_results()
                self._index_status.update({
                    "state": "blocked", "bodyAuthorized": False,
                    "reason": exc.public_message,
                })
                self._status = exc.public_message
                return False
            if self._watch_changed(self._index_job_watch, self._index_job_watch_version):
                self._clear_index_job_watch()
                self._clear_index_results()
                self._index_query = ""
                self._index_status = {
                    "state": "stale", "bodyAuthorized": False,
                    "fileCount": int(current["cache_rows"]), "textBytes": 0,
                    "reason": "授权在结果发布复核期间发生变化；旧结果已丢弃，请重新核验。",
                }
                self._status = "授权在结果发布复核期间发生变化；正文未展示。"
                return False
            if (not current["search_authorized"] or not current["body_authorized"]
                    or current["auth_version"] != auth_version):
                self._clear_index_job_watch()
                self._clear_index_results()
                state = "blocked" if not current["search_authorized"] else "not_authorized"
                reason = (
                    "目录权限或正文同意已变化；搜索访问已阻止，"
                    + ("索引缓存仍存在，尚未清除。" if int(current["cache_rows"]) else "当前未发现该目录索引缓存。")
                )
                self._index_status = {
                    "state": state, "bodyAuthorized": False,
                    "fileCount": int(current["cache_rows"]), "textBytes": 0,
                    "reason": reason,
                }
                self._status = "权限或授权版本已变化；已丢弃工作线程结果，未展示正文。"
                return False
            self._clear_index_job_watch()
            safe_rows = []
            self._index_open_targets.clear()
            self._index_open_intent.clear()
            root = self._index_roots.get(alias)
            for hit in result.hits[:MAX_INDEX_RESULTS]:
                try:
                    path = Path(hit.source_path)
                    relative = path.relative_to(root).as_posix() if root else ""
                    parts = PurePosixPath(relative)
                    if not relative or parts.is_absolute() or ".." in parts.parts:
                        continue
                    row = {
                        "fileName": str(hit.file_name)[:180],
                        "relativePath": relative[:300],
                        "snippet": str(hit.snippet)[:MAX_INDEX_SNIPPET_CHARS],
                    }
                    if self._persistent_mode and path.suffix.casefold() in {".txt", ".md", ".csv"}:
                        source_token = secrets.token_urlsafe(32)
                        self._index_open_targets[source_token] = {
                            "alias": alias,
                            "directory_id": int(hit.directory_id),
                            "source_path": str(path),
                            "identity": hit.identity,
                            "auth_version": auth_version,
                            "generation": generation,
                        }
                        row["sourceToken"] = source_token
                    safe_rows.append(row)
                except (OSError, ValueError, TypeError):
                    continue
            self._index_results = safe_rows
            self._index_status.update({
                "state": str(result.state), "bodyAuthorized": True,
                "reason": self._safe_index_reason(result.reason),
            })
            self._status = f"本地搜索完成，共找到 {len(safe_rows)} 条匹配。"
            return True

        if kind == "status":
            if not context_current or self._index_unresolved:
                self._clear_index_results()
                self._index_query = ""
                return False
            try:
                current = self._index_facts(alias)
            except BaseException:
                self._clear_index_results()
                self._index_query = ""
                self._index_status.update({
                    "state": "blocked", "bodyAuthorized": False,
                    "reason": "状态复核期间权限或目录身份无法验证；旧结果已清除。",
                })
                self._status = "状态复核无法确认权限和目录身份；旧结果已清除。"
                return False
            if (not current["search_authorized"] or not current["body_authorized"]
                    or current["auth_version"] != auth_version):
                cache_rows = int(current["cache_rows"])
                self._clear_index_results()
                self._index_query = ""
                self._index_status = {
                    "state": "not_authorized", "bodyAuthorized": False,
                    "fileCount": cache_rows, "textBytes": 0,
                    "reason": "访问已阻止；"
                    + (f"仍有 {cache_rows} 条索引缓存，尚未清除。" if cache_rows
                       else "未发现索引缓存。"),
                }
                self._status = "状态工作线程返回前授权已变化；旧状态已丢弃。"
                return False
            try:
                stats_match = (
                    int(result.file_count) == int(current["cache_rows"])
                    and int(result.text_bytes) == int(current["cache_bytes"])
                )
            except (AttributeError, TypeError, ValueError):
                stats_match = False
            if not stats_match:
                self._clear_index_results()
                self._index_query = ""
                self._index_status = {
                    "state": "unknown", "bodyAuthorized": False,
                    "fileCount": int(current["cache_rows"]), "textBytes": 0,
                    "reason": "V1 状态统计与实际缓存行数或字节数不一致；结果未展示。",
                }
                self._status = "索引状态与隔离数据库事实不一致；搜索保持阻止。"
                return False
            self._index_status = self._index_status_value(result)
            self._status = str(self._index_status["reason"])
            return True

        if kind not in {"build", "revoke_body", "revoke_directory", "cleanup_retry"}:
            return False
        operation = anchor or self._index_unknown_operation
        if operation is None:
            operation = {
                "operation": kind, "alias": alias, "directory_id": self._index_directory_ids.get(alias),
                "permission_before": None, "auth_before": auth_version, "before_cache_rows": None,
            }
        directory_id = int(operation.get("directory_id") or self._index_directory_ids.get(alias) or 0)
        receipt = {"outcome": "worker_returned", "directoryId": directory_id}
        if kind == "cleanup_retry":
            receipt["retryAttemptId"] = self._index_job_operation_id
        if kind == "build":
            receipt.update({
                "state": str(result.state), "fileCount": int(result.file_count),
                "textBytes": int(result.text_bytes), "indexedAt": str(result.indexed_at_utc or ""),
                "skippedCount": int(result.skipped_files),
            })
        else:
            if isinstance(result, dict):
                receipt.update({
                    "removed": bool(result.get("removed")),
                    "cacheRows": int(result.get("cacheRows", -1)),
                    "directoryId": int(result.get("directoryId", -1)),
                })
            else:
                receipt["outcome"] = "worker_result_invalid"
        if kind == "cleanup_retry":
            for attempt in operation.get("cleanup_attempts", []):
                if attempt.get("attempt_id") == self._index_job_operation_id:
                    attempt["outcome"] = receipt["outcome"]
                    attempt["cache_rows_after"] = receipt.get("cacheRows")
        try:
            post = self._index_facts(alias)
        except KnowledgeLabError:
            post = None
        if not context_current:
            self._retain_index_unknown(operation, receipt, post)
            self._status = "工作线程已结束但页面对象已变化；操作状态未核验，原目标仍受保护。"
            return False
        if post is None or post["directory_id"] != directory_id:
            self._retain_index_unknown(operation, receipt, post)
            self._status = "提交后目录身份无法回读；原操作保持未知并锁定。"
            return False

        if kind == "build":
            try:
                current_status = self._service.index_status(directory_id)
            except BaseException:
                current_status = None
            matches = bool(
                post["search_authorized"] and post["body_authorized"] and current_status is not None
                and str(current_status.state) == receipt["state"]
                and int(current_status.file_count) == receipt["fileCount"]
                and int(current_status.text_bytes) == receipt["textBytes"]
                and int(post["cache_rows"]) == receipt["fileCount"]
                and int(post["cache_bytes"]) == receipt["textBytes"]
                and post["auth_version"] == auth_version
                and str(current_status.indexed_at_utc or "") == receipt["indexedAt"]
            )
            if not matches:
                self._retain_index_unknown(operation, receipt, self._try_index_facts(alias))
                self._status = "索引任务已返回，但权限或提交后索引状态与回执不一致；保持未知。"
                return False
            self._index_status = {
                "state": receipt["state"], "bodyAuthorized": True,
                "fileCount": receipt["fileCount"], "textBytes": receipt["textBytes"],
                "indexedAt": receipt["indexedAt"], "skippedCount": receipt["skippedCount"],
                "reason": self._safe_index_reason(result.reason),
            }
            self._settle_index_operation(operation, receipt, post)
            self._status = "索引完成并已按同一目录、授权和 V1 状态回读核验。" if receipt["state"] == "complete" else "索引部分完成；V1 状态与回执一致，授权范围原因见详情。"
            return True

        cache_clean = receipt.get("outcome") == "worker_returned" and receipt.get("cacheRows") == 0
        original_kind = str(operation.get("operation", kind))
        permission_disabled = not post["search_authorized"]
        body_disabled = not post["body_authorized"]
        access_blocked = permission_disabled or body_disabled
        expected_scope = (
            operation.get("permission_after_revoke")
            if original_kind == "revoke_directory"
            else operation.get("permission_before")
        )
        scope_matches = post.get("permission_version") == expected_scope
        if (not cache_clean or not body_disabled or not scope_matches
                or (original_kind == "revoke_directory" and not permission_disabled)):
            self._retain_index_unknown(operation, receipt, post)
            access = "访问已阻止" if access_blocked else "授权状态未知"
            cache = "缓存已核验清除" if cache_clean else "缓存仍存在或清理未核验"
            self._index_status = {
                "state": "unknown", "bodyAuthorized": False,
                "fileCount": int(post["cache_rows"]), "textBytes": 0,
                "reason": f"{access}；{cache}，搜索保持阻断。",
            }
            self._status = "撤权或缓存清理未能完整核验；访问状态与缓存事实已分开保留。"
            return False
        self._clear_index_results()
        self._index_status = {
            "state": "not_authorized", "bodyAuthorized": False,
            "fileCount": 0, "textBytes": 0,
            "reason": "访问已阻止；该目录正文缓存已由回读核验清除。",
        }
        self._settle_index_operation(operation, receipt, post)
        self._status = "授权已撤回且缓存已核验清除；来源文件没有修改。"
        return True

    def verify_index_state(self) -> bool:
        self._assert_owner()
        if self._index_busy:
            self._status = "资料工作线程仍在运行；等待其完成并保留原操作对象后再核验。"
            return False
        if not self._index_unresolved:
            return self.verify_uncertain() if self._uncertain else False
        operation = self._index_unknown_operation
        if operation is None:
            self._status = "未决资料操作缺少准确对象锚点；锁定保持，不能用其他状态刷新解除。"
            return False
        alias = str(operation.get("alias", ""))
        if alias != self._index_selected_alias:
            self._status = "未决操作属于另一个固定目录；切换或刷新不能解除原操作锁定。"
            return False
        try:
            facts = self._index_facts(alias)
        except BaseException:
            self._status = "原对象权限、身份或缓存复核失败；未决操作锁定保持。"
            return False
        receipt = operation.get("receipt") if isinstance(operation.get("receipt"), dict) else {}
        kind = str(operation.get("operation", ""))
        directory_id = int(operation.get("directory_id") or 0)
        if facts["directory_id"] != directory_id or facts["root_identity"] != operation.get("root_identity"):
            self._status = "只读复核发现原对象身份变化；未决状态保留并继续阻断。"
            return False
        if kind == "build" and receipt.get("outcome") == "worker_returned":
            try:
                status = self._service.index_status(directory_id)
                matched = bool(
                    facts["search_authorized"] and facts["body_authorized"] and status is not None
                    and str(status.state) == str(receipt.get("state"))
                    and int(status.file_count) == int(receipt.get("fileCount", -1))
                    and int(status.text_bytes) == int(receipt.get("textBytes", -1))
                    and str(status.indexed_at_utc or "") == str(receipt.get("indexedAt", ""))
                )
            except BaseException:
                matched = False
            if matched:
                self._index_status = self._index_status_value(status)
                self._settle_index_operation(operation, receipt, facts)
                self._status = "原索引操作与 V1 任务回执、权限及状态回读一致；未决状态已核验。"
                return True
        elif kind in {"revoke_body", "revoke_directory"} and receipt.get("outcome") == "worker_returned":
            retry_id = str(receipt.get("retryAttemptId", ""))
            retry_attempt = next((
                attempt for attempt in operation.get("cleanup_attempts", [])
                if attempt.get("attempt_id") == retry_id
            ), None) if retry_id else None
            retry_verified = (
                not retry_id or (
                    retry_attempt is not None
                    and retry_attempt.get("outcome") == "worker_returned"
                    and int(retry_attempt.get("cache_rows_after", -1)) == 0
                    and int(receipt.get("directoryId", -1)) == directory_id
                    and receipt.get("removed") is True
                )
            )
            matched = bool(
                not facts["body_authorized"] and int(facts["cache_rows"]) == 0
                and (kind != "revoke_directory" or not facts["search_authorized"])
                and int(receipt.get("cacheRows", -1)) == 0
                and retry_verified
            )
            if matched:
                self._index_status = {
                    "state": "not_authorized", "bodyAuthorized": False,
                    "fileCount": 0, "textBytes": 0,
                    "reason": "访问已阻止；该目录正文缓存已由回读核验清除。",
                }
                self._settle_index_operation(operation, receipt, facts)
                self._status = "原撤权操作、授权状态及缓存清理回执一致；未决状态已核验。"
                return True
        self._clear_index_results()
        self._index_status.update({
            "state": "unknown", "bodyAuthorized": False,
            "fileCount": int(facts["cache_rows"]), "textBytes": 0,
            "reason": "原操作回执与当前权限、状态或缓存事实仍不能完整对应；锁定保持。",
        })
        self._status = "原操作仍未核验；刷新或其他操作的成功不能解除此锁定。"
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

    def _capture_explicit_index_database_creation(self, was_missing: bool) -> None:
        """Adopt only a DB created during this explicit V1 consent operation."""
        if self._db_identity is not None:
            self._assert_store_path()
            return
        if not was_missing or not os.path.lexists(self._database_path):
            raise KnowledgeLabError("path_changed", "私人资料库首次身份无法绑定；操作保持未决。")
        self._validate_owner_path(
            self._root, self._main_path, self._data_dir, self._database_path,
            allow_existing_database=True,
        )
        try:
            info = os.lstat(self._database_path)
            if (not stat.S_ISREG(info.st_mode) or self._is_reparse(info)
                    or int(getattr(info, "st_nlink", 1)) != 1):
                raise KnowledgeLabError("path_untrusted", "私人资料库首次身份不安全；操作保持未决。")
            self._db_identity = (int(info.st_dev), int(info.st_ino))
            self._assert_store_path()
        except KnowledgeLabError:
            raise
        except BaseException:
            raise KnowledgeLabError("path_untrusted", "私人资料库首次身份无法核验；操作保持未决。") from None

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
            self._clear_index_results()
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
        self._clear_index_results()
        self._index_query = ""
        self._clear_index_intent()
        self._index_view_active = False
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
            category = getattr(exc, "category", getattr(exc, "code", ""))
            self._state = "blocked" if category in {"path_changed", "path_untrusted", "unexpected_database", "sidecar_present", "database_path_conflict"} else "error"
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

    def import_clipboard_text_to_draft(self, text: str) -> bool:
        """Prepare an explicitly imported clipboard snapshot as an unsaved note draft."""
        self._assert_owner()
        self._assert_not_busy()
        if self.unresolved or self._index_unresolved:
            raise KnowledgeLabError("unresolved", "私人资料操作仍需只读核验；没有替换当前草稿。")
        if self.dirty:
            raise KnowledgeLabError("dirty", "当前闪记有未保存修改；请先保存或明确放弃。")
        if not isinstance(text, str) or not text.strip():
            raise KnowledgeLabError("invalid", "剪贴板导入仅接受非空纯文本。")
        try:
            body_size = len(text.encode("utf-8", errors="strict"))
        except UnicodeEncodeError:
            raise KnowledgeLabError("invalid", "剪贴板内容无法安全导入。") from None
        if body_size > MAX_NOTE_BODY_BYTES:
            raise KnowledgeLabError("too_large", "剪贴板文本超过闪记正文的 64 KiB 限制。")
        if not self.new_note():
            raise KnowledgeLabError("dirty", "当前闪记状态不允许替换；没有导入正文。")
        self.edit_draft(
            body=text,
            source_note="用户从掌灯剪贴板页显式导入；保存前仍为未保存草稿。",
        )
        self._status = "剪贴板文本已载入闪记草稿；请检查内容并通过保存预览确认后才会写入。"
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
            full_notes = self._full_snapshot(summaries)
            current = self._service.get_note(self._selected_id)
            full_target = next((note for note in full_notes if str(note.note_id) == self._selected_id), None)
            if (current is None or current != self._baseline or full_target is None
                    or _note_value(current) != _note_value(full_target)):
                self._state = "conflict"
                self._status = "所选笔记已变化；删除预览未生成。"
                return {}
            self._generation += 1
            self._intent = _Intent(
                secrets.token_urlsafe(32), "delete", self._generation,
                self._selected_id, current, None, summaries, full_notes, time.monotonic() + 300,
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
        try:
            remaining_full = self._full_snapshot(remaining)
        except BaseException:
            return False
        expected_full = tuple(note for note in intent.full_notes if str(note.note_id) != intent.target_id)
        if tuple(map(_note_value, remaining_full)) != tuple(map(_note_value, expected_full)):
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
            current_full = self._full_snapshot(current)
            if tuple(map(_note_value, current_full)) != tuple(map(_note_value, intent.full_notes)):
                self._state = "conflict"
                self._status = "确认前闪记正文或来源已变化；没有执行" + ("删除。" if expected_kind == "delete" else "清空。")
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
                remaining_full = self._full_snapshot(remaining)
                absent = self._service.get_note(intent.target_id) is None
                expected_full = tuple(note for note in intent.full_notes if str(note.note_id) != intent.target_id)
                unchanged_after_delete = tuple(map(_note_value, remaining_full)) == tuple(map(_note_value, expected_full))
                if returned is True and absent and unchanged_after_delete and self._complete_delete(intent, remaining):
                    self._uncertain = False
                    self._unknown_intent = None
                    self._uncertain_receipt = None
                    return True
                if (self._same_summaries(remaining, intent.summaries) and not absent
                        and tuple(map(_note_value, remaining_full)) == tuple(map(_note_value, intent.full_notes))):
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
            current_summaries = self._summaries()
            if not self._same_summaries(current_summaries, intent.summaries):
                return {"outcome": "changed_before_write"}
            current = self._full_snapshot(current_summaries)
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
        # A completed Future still owns an unread result/receipt until the UI
        # owner consumes it through the matching finish_* method.
        return not self.busy and all(future is None for future in futures)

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
        self._clear_index_intent()
        # A search/status job can retain a read-only authorization watch even
        # after its Future has been consumed. Release it before the owner
        # closes the shared database and removes a temporary session root.
        self._clear_index_job_watch()
        self._clear_index_results()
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


def create_persistent_knowledge_adapter(workspace_core: Any, directory_registry) -> PersonalKnowledgeLabAdapter:
    """Join notes/index to REALUSE04 without sharing its main business database."""
    root = workspace_core.isolated_root
    main_database_path = workspace_core.isolated_database_path
    if (root is None or main_database_path is None or workspace_core.tasks is None
            or directory_registry is None or directory_registry.tasks is not workspace_core.tasks
            or directory_registry.store is not workspace_core.tasks.store):
        raise KnowledgeLabError("owner_missing", "持久化文件登记或隔离资源不可用；私人资料功能保持停用。")
    adapter = PersonalKnowledgeLabAdapter.from_persistent_paths(
        root, main_database_path, tasks=workspace_core.tasks,
        directory_registry=directory_registry,
    )
    try:
        adapter.attach_persistent_index_registry(workspace_core.tasks, directory_registry)
        workspace_core.register_resource_closer(adapter.close)
    except BaseException:
        adapter.close()
        raise
    return adapter
