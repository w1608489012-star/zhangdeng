"""Isolated V2 application catalog adapter backed by the existing V1 services."""
from __future__ import annotations

import ctypes
from ctypes import wintypes
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass
import json
import os
from pathlib import Path
import secrets
import stat
import threading
import time
from typing import Iterator, Mapping

from super_brain.applications import ApplicationValidationError, inspect_executable


_SKILL = "app.launch"
_PERMISSION = "application.launch"
_AUDIT_ACTIONS = ("application_registered", "application_reauthorized", "application_grant_changed")
_ACTION_LABELS = {
    "application_registered": "登记合成应用并写入授权",
    "application_reauthorized": "重新登记并恢复授权",
    "application_grant_changed": "变更目标授权",
}
_REPARSE = 0x400
_DIRECTORY = 0x10
_SHARE_READ = 1
_GENERIC_READ = 0x80000000
_OPEN_EXISTING = 3
_OPEN_REPARSE_POINT = 0x00200000
_BACKUP_SEMANTICS = 0x02000000
_FILE_READ_ATTRIBUTES = 0x00000080


class ApplicationCatalogError(ValueError):
    """Safe, user-facing validation failure."""


@dataclass(frozen=True)
class _Candidate:
    key: str
    name: str
    location: str
    path: Path
    canonical: str
    kind: str


class _FILETIME(ctypes.Structure):
    _fields_ = [("low", wintypes.DWORD), ("high", wintypes.DWORD)]


class _FILE_INFO(ctypes.Structure):
    _fields_ = [
        ("attributes", wintypes.DWORD),
        ("created", _FILETIME), ("accessed", _FILETIME), ("written", _FILETIME),
        ("volume", wintypes.DWORD), ("size_high", wintypes.DWORD), ("size_low", wintypes.DWORD),
        ("links", wintypes.DWORD), ("index_high", wintypes.DWORD), ("index_low", wintypes.DWORD),
    ]


@contextmanager
def _hold_read_only_file(path: Path, isolated_root: Path) -> Iterator[None]:
    """Hold every isolated directory and the file while V1 reopens the path."""
    if os.name == "nt":
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        create = kernel.CreateFileW
        create.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
                           wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
        create.restype = wintypes.HANDLE
        get_info = kernel.GetFileInformationByHandle
        get_info.argtypes = [wintypes.HANDLE, ctypes.POINTER(_FILE_INFO)]
        get_info.restype = wintypes.BOOL
        close = kernel.CloseHandle
        close.argtypes = [wintypes.HANDLE]
        close.restype = wintypes.BOOL

        get_final = kernel.GetFinalPathNameByHandleW
        get_final.argtypes = [wintypes.HANDLE, wintypes.LPWSTR, wintypes.DWORD, wintypes.DWORD]
        get_final.restype = wintypes.DWORD

        def final_path(handle: int) -> str:
            buffer = ctypes.create_unicode_buffer(32768)
            length = get_final(handle, buffer, len(buffer), 0)
            if length == 0 or length >= len(buffer):
                raise ApplicationCatalogError("无法核对隔离目录最终路径；未执行操作。")
            value = buffer.value
            if value.startswith("\\\\?\\"):
                value = value[4:]
            return os.path.normcase(os.path.normpath(value))

        def info():
            items = []
            for directory, handle in directory_handles:
                result = _FILE_INFO()
                if not get_info(handle, ctypes.byref(result)):
                    raise ApplicationCatalogError("无法核对隔离目录身份；未执行操作。")
                if not (result.attributes & _DIRECTORY) or result.attributes & _REPARSE:
                    raise ApplicationCatalogError("隔离目录存在链接或重解析变化；已拒绝操作。")
                if final_path(handle) != os.path.normcase(os.path.normpath(str(directory))):
                    raise ApplicationCatalogError("隔离目录最终路径发生变化；已拒绝操作。")
                items.append((
                    result.volume, result.index_high, result.index_low,
                    result.attributes, result.links,
                ))
            result = _FILE_INFO()
            if not get_info(file_handle, ctypes.byref(result)):
                raise ApplicationCatalogError("无法核对合成文件身份；未执行操作。")
            if result.attributes & (_REPARSE | _DIRECTORY) or result.links != 1:
                raise ApplicationCatalogError("目标存在链接或不是无链接普通文件；为保护范围已拒绝操作。")
            if final_path(file_handle) != os.path.normcase(os.path.normpath(str(path))):
                raise ApplicationCatalogError("合成文件最终路径发生变化；已拒绝操作。")
            items.append((
                result.volume, result.index_high, result.index_low,
                result.size_high, result.size_low, result.written.high,
                result.written.low, result.attributes, result.links,
            ))
            return tuple(items)

        directory_handles: list[tuple[Path, int]] = []
        file_handle = None
        root = isolated_root.absolute()
        current = path.absolute().parent
        directories: list[Path] = []
        while True:
            directories.append(current)
            if os.path.normcase(str(current)) == os.path.normcase(str(root)):
                break
            if root not in current.parents:
                raise ApplicationCatalogError("目标父目录超出隔离根；未执行操作。")
            current = current.parent
        directories.reverse()

        try:
            for directory in directories:
                handle = create(
                    str(directory), _FILE_READ_ATTRIBUTES, _SHARE_READ, None, _OPEN_EXISTING,
                    _OPEN_REPARSE_POINT | _BACKUP_SEMANTICS, None,
                )
                if handle == ctypes.c_void_p(-1).value:
                    raise ApplicationCatalogError("无法锁定核对合成目录；未执行操作。")
                directory_handles.append((directory, handle))
            file_handle = create(
                str(path), _GENERIC_READ, _SHARE_READ, None, _OPEN_EXISTING,
                _OPEN_REPARSE_POINT, None,
            )
            if file_handle == ctypes.c_void_p(-1).value:
                file_handle = None
                raise ApplicationCatalogError("无法锁定核对合成文件；未执行操作。")
            before = info()
            yield
            if before != info():
                raise ApplicationCatalogError("合成路径或身份在 V1 核对期间变化；未确认结果。")
        finally:
            if file_handle is not None:
                close(file_handle)
            for _directory, handle in reversed(directory_handles):
                close(handle)
        return

    directory_fds: list[int] = []
    fd = None
    try:
        current = path.absolute().parent
        directories = []
        root = isolated_root.absolute()
        while True:
            directories.append(current)
            if current == root:
                break
            if root not in current.parents:
                raise ApplicationCatalogError("目标父目录超出隔离根；未执行操作。")
            current = current.parent
        for directory in reversed(directories):
            directory_fds.append(os.open(directory, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0)))
        fd = os.open(path, os.O_RDONLY)
    except OSError as exc:
        for directory_fd in reversed(directory_fds):
            os.close(directory_fd)
        raise ApplicationCatalogError("无法核对合成文件身份；未执行操作。") from exc
    try:
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode) or getattr(before, "st_nlink", 1) != 1:
            raise ApplicationCatalogError("目标不是无链接的普通文件；为保护范围已拒绝操作。")
        yield
        after, current = os.fstat(fd), path.lstat()
        if ((before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns)
            != (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns)
            or (before.st_dev, before.st_ino) != (current.st_dev, current.st_ino)
            or stat.S_ISLNK(current.st_mode)):
            raise ApplicationCatalogError("合成文件身份在操作期间变化；未确认结果。")
    finally:
        if fd is not None:
            os.close(fd)
        for directory_fd in reversed(directory_fds):
            os.close(directory_fd)


class ApplicationCatalogAdapter:
    """Owns session tokens and presentation-safe rows, never the shared LocalStore."""

    def __init__(self, tasks, *, isolated_root: str | Path) -> None:
        self._tasks, self._store = tasks, tasks.store
        self._root = Path(isolated_root).resolve(strict=True)
        self._fixture_root = self._root / "synthetic-application-catalog"
        self._lock = threading.RLock()
        self._closed, self._active = False, True
        self._generation = 0
        self._candidate_tokens: dict[str, str] = {}
        self._keys_by_token: dict[str, str] = {}
        self._expected_target_ids: dict[str, int] = {}
        self._selected_key: str | None = None
        self._preview: dict[str, object] | None = None
        self._preview_public: dict[str, str] = {}
        self._status = "应用实验尚未刷新。"
        self._candidates: dict[str, _Candidate] = {}
        self._rows: list[dict[str, object]] = []
        self._history: list[dict[str, str]] = []
        self._history_truncated = False
        self._history_scope_limited = False
        self._create_fixtures()
        # Install database-wide path/identity guards before V1 registers or reads
        # any application target supplied by SQLite.
        self.enable_execution_safety_guard()
        self._seed_disabled_candidate()
        self.refresh()

    @property
    def status(self) -> str:
        return self._status

    @property
    def candidates(self) -> list[dict[str, object]]:
        return [dict(row) for row in self._rows]

    @property
    def selected(self) -> dict[str, object]:
        return next((dict(row) for row in self._rows if row.get("selected")), {})

    @property
    def history(self) -> list[dict[str, str]]:
        return [dict(row) for row in self._history]

    @property
    def history_truncated(self) -> bool:
        return self._history_truncated

    @property
    def history_notice(self) -> str:
        if self._history_truncated:
            return "仅显示该合成目标最近 20 条相关记录。"
        if self._history_scope_limited:
            return "历史查询以最近 1000 个记录序号为边界，目标可能还有更早记录未显示。"
        return ""

    @property
    def preview(self) -> dict[str, str]:
        return dict(self._preview_public)

    @property
    def preview_open(self) -> bool:
        return self._preview is not None

    @property
    def selected_token(self) -> str:
        return self._candidate_tokens.get(self._selected_key or "", "")

    @property
    def session_notice(self) -> str:
        return ("仅使用本次临时数据库与不可运行的合成 .exe。登记、重新授权、停用或启用会写入隔离记录；"
                "应用启动、系统应用扫描和外部进程始终锁定。")

    def _create_fixtures(self) -> None:
        self._fixture_root.mkdir(parents=False, exist_ok=False)
        layout = (
            ("same_a", "同名样例.exe", "合成目录 A", "duplicates/a", "未登记样例"),
            ("same_b", "同名样例.exe", "合成目录 B", "duplicates/b", "未登记样例"),
            ("different", "演示工具.exe", "合成目录 C", "unique", "未登记样例"),
            ("disabled", "预置停用样例.exe", "预置目录 D", "registered", "预置停用样例"),
        )
        payload = b"Zhangdeng V2 synthetic marker only; intentionally not a runnable PE executable.\n"
        for key, name, label, relative, kind in layout:
            directory = self._fixture_root.joinpath(*relative.split("/"))
            directory.mkdir(parents=True, exist_ok=False)
            path = directory / name
            with path.open("xb") as stream:
                stream.write(payload)
            self._candidates[key] = _Candidate(
                key, name, label, path, os.path.normcase(str(path.resolve(strict=True))), kind,
            )

    def _seed_disabled_candidate(self) -> None:
        # Fixture setup uses V1's real registration and grant path, then leaves the sample revoked.
        seeded = self._candidates["disabled"]
        with self._guarded_candidate(seeded.key):
            target_id = self._tasks.register_application(str(seeded.path))
            self._tasks.set_application_enabled(target_id, False)
            self._expected_target_ids[seeded.key] = int(target_id)

    def enable_execution_safety_guard(self) -> None:
        """Pin isolated application rows to fixed synthetic identities across connections."""
        with self._lock:
            if self._closed:
                raise ApplicationCatalogError("应用目录已关闭；目标读取保持锁定。")
            candidate_facts: list[tuple[str, str, str]] = []
            for key, candidate in self._candidates.items():
                with self._guarded_candidate(key) as (canonical, identity):
                    identity_json = json.dumps(dict(identity), sort_keys=True)
                    candidate_facts.append((str(candidate.path), str(canonical), identity_json))
            if not candidate_facts:
                raise ApplicationCatalogError("固定合成目标清单为空；相关功能保持锁定。")

            connection = self._store.connection
            quote = lambda value: str(connection.execute("SELECT quote(?)", (value,)).fetchone()[0])
            pairs = [
                f"(NEW.executable_path = {quote(exe)} AND NEW.canonical_path = {quote(canonical)} "
                f"AND NEW.file_identity_json = {quote(identity)})"
                for exe, canonical, identity in candidate_facts
            ]
            executables = ", ".join(quote(exe) for exe, _canonical, _identity in candidate_facts)
            canonicals = ", ".join(quote(canonical) for _exe, canonical, _identity in candidate_facts)
            statements = {
                "app_core03_target_insert_guard":
                    """CREATE TRIGGER app_core03_target_insert_guard
                       BEFORE INSERT ON application_targets
                       WHEN NOT (""" + " OR ".join(pairs) + """)
                       BEGIN SELECT RAISE(ABORT, 'isolated synthetic target is not allowlisted'); END""",
                "app_core03_target_identity_guard":
                    """CREATE TRIGGER app_core03_target_identity_guard
                       BEFORE UPDATE OF id, executable_path, canonical_path, file_identity_json ON application_targets
                       WHEN (OLD.executable_path IN (""" + executables + """) OR OLD.canonical_path IN (""" + canonicals + """))
                       AND (NEW.id IS NOT OLD.id OR NEW.executable_path IS NOT OLD.executable_path OR
                            NEW.canonical_path IS NOT OLD.canonical_path OR
                            NEW.file_identity_json IS NOT OLD.file_identity_json)
                       BEGIN SELECT RAISE(ABORT, 'isolated synthetic target identity is immutable'); END""",
                "app_core03_target_delete_guard":
                    """CREATE TRIGGER app_core03_target_delete_guard
                       BEFORE DELETE ON application_targets
                       WHEN OLD.executable_path IN (""" + executables + """) OR OLD.canonical_path IN (""" + canonicals + """)
                       BEGIN SELECT RAISE(ABORT, 'isolated synthetic target cannot be deleted'); END""",
            }
            expected_paths = {
                (os.path.normcase(os.path.normpath(exe)),
                 os.path.normcase(os.path.normpath(canonical)), identity)
                for exe, canonical, identity in candidate_facts
            }
            try:
                if connection.in_transaction:
                    raise ApplicationCatalogError("隔离数据库已有未完成事务；路径保护无法原子核验。")
                connection.execute("BEGIN IMMEDIATE")
                rows = connection.execute(
                    """SELECT id, executable_path, canonical_path, file_identity_json
                         FROM application_targets ORDER BY id LIMIT 1001"""
                ).fetchall()
                if len(rows) > 1000:
                    raise ApplicationCatalogError("隔离应用目录记录超出安全核验上限。")
                for row in rows:
                    observed = (
                        os.path.normcase(os.path.normpath(str(row["executable_path"]))),
                        os.path.normcase(os.path.normpath(str(row["canonical_path"]))),
                        str(row["file_identity_json"]),
                    )
                    if observed not in expected_paths or int(row["id"]) <= 0:
                        raise ApplicationCatalogError(
                            "隔离数据库存在范围外或身份不匹配的应用登记；目标读取保持锁定。"
                        )

                existing = {
                    str(row["name"]): str(row["sql"] or "")
                    for row in connection.execute(
                        "SELECT name, sql FROM sqlite_master WHERE type='trigger' "
                        "AND name IN (?, ?, ?)",
                        tuple(statements),
                    ).fetchall()
                }
                normalize_sql = lambda value: " ".join(str(value).split()).casefold()
                for name, sql in statements.items():
                    if name in existing:
                        if normalize_sql(existing[name]) != normalize_sql(sql):
                            raise ApplicationCatalogError(
                                "隔离数据库路径保护定义与预期不一致；目标读取保持锁定。"
                            )
                    else:
                        connection.execute(sql)

                verified = {
                    str(row["name"]): str(row["sql"] or "")
                    for row in connection.execute(
                        "SELECT name, sql FROM sqlite_master WHERE type='trigger' "
                        "AND name IN (?, ?, ?)",
                        tuple(statements),
                    ).fetchall()
                }
                if set(verified) != set(statements) or any(
                    normalize_sql(verified[name]) != normalize_sql(sql)
                    for name, sql in statements.items()
                ):
                    raise ApplicationCatalogError(
                        "隔离数据库跨连接路径保护未完整核实；目标读取保持锁定。"
                    )
                connection.commit()
            except Exception:
                if connection.in_transaction:
                    connection.rollback()
                raise

    def _assert_fixture_path(self, candidate: _Candidate) -> None:
        path = candidate.path
        try:
            # Reject links before calling resolve so an untrusted link is never followed first.
            lexical_root = os.path.normcase(str(self._fixture_root.absolute()))
            lexical_path = os.path.normcase(str(path.absolute()))
            if os.path.commonpath([lexical_root, lexical_path]) != lexical_root:
                raise ApplicationCatalogError("合成目标超出隔离目录；已拒绝访问。")
            current = path
            while True:
                facts = current.lstat()
                attrs = int(getattr(facts, "st_file_attributes", 0))
                if stat.S_ISLNK(facts.st_mode) or attrs & _REPARSE:
                    raise ApplicationCatalogError("检测到链接或重解析点；为保护范围已拒绝操作。")
                if current == path:
                    if not stat.S_ISREG(facts.st_mode) or getattr(facts, "st_nlink", 1) != 1:
                        raise ApplicationCatalogError("目标不是无链接的普通合成文件；已拒绝操作。")
                elif not stat.S_ISDIR(facts.st_mode):
                    raise ApplicationCatalogError("隔离路径组件不是普通目录；已拒绝操作。")
                if current == Path(current.anchor):
                    break
                current = current.parent

            resolved_root = self._fixture_root.resolve(strict=True)
            resolved_path = path.resolve(strict=True)
            if (os.path.normcase(str(resolved_root)) != lexical_root
                or os.path.normcase(str(resolved_path)) != lexical_path):
                raise ApplicationCatalogError("隔离实验路径身份异常；已拒绝访问。")
            if os.path.commonpath([os.path.normcase(str(resolved_root)),
                                   os.path.normcase(str(resolved_path))]) != os.path.normcase(str(resolved_root)):
                raise ApplicationCatalogError("合成目标超出隔离目录；已拒绝访问。")
        except ApplicationCatalogError:
            raise
        except (OSError, RuntimeError, ValueError) as exc:
            raise ApplicationCatalogError("无法核对隔离实验路径；未执行操作。") from exc

    @contextmanager
    def _guarded_candidate(self, key: str) -> Iterator[tuple[str, dict[str, int]]]:
        candidate = self._candidates.get(key)
        if candidate is None:
            raise ApplicationCatalogError("没有匹配的合成目标；未执行操作。")
        self._assert_fixture_path(candidate)
        with _hold_read_only_file(candidate.path, self._root):
            self._assert_fixture_path(candidate)
            try:
                resolved, canonical, identity = inspect_executable(candidate.path)
            except ApplicationValidationError as exc:
                raise ApplicationCatalogError("合成应用身份核对失败；未执行操作。") from exc
            if (os.path.normcase(str(resolved)) != os.path.normcase(str(candidate.path))
                or canonical != candidate.canonical):
                raise ApplicationCatalogError("合成应用实际位置发生变化；未执行操作。")
            self._assert_fixture_path(candidate)
            yield canonical, dict(identity)

    @contextmanager
    def guarded_launch_target(self, token: str) -> Iterator[dict[str, object]]:
        """Bind one listed synthetic target to its exact DB grant and held file path."""
        with self._lock:
            if self._closed or not self._active:
                raise ApplicationCatalogError("应用页面未激活；未读取启动目标。")
            key = self._keys_by_token.get(token)
            if key is None:
                raise ApplicationCatalogError("应用列表已变化；请刷新后重新选择目标。")
            candidate = self._candidates[key]
            with self._guarded_candidate(key) as (_canonical, current_identity):
                facts = self._facts(key)
                targets = facts["target_rows"]
                target = targets[0] if len(targets) == 1 else None
                grants = facts["grant_rows"] if target is not None else []
                if target is None or len(grants) != 1:
                    raise ApplicationCatalogError("目标或授权记录缺失、重复；启动预览已阻断。")
                target_id = int(target["id"])
                if (not bool(target["enabled"]) or not bool(grants[0]["enabled"])
                        or bool(facts["skill_enabled"]) is not True):
                    raise ApplicationCatalogError("目标授权或全局启动技能未启用；启动预览已阻断。")
                if not self._target_path_bound(candidate, target, current_identity):
                    raise ApplicationCatalogError("登记路径、完整目标身份与合成文件不匹配；V1 文件检查已阻断。")
                if not isinstance(current_identity, dict):
                    raise ApplicationCatalogError("合成文件身份未知；启动预览已阻断。")
                checked = self._tasks.permissions.check_application_launch(_SKILL, target_id)
                if (checked.target_id != target_id
                        or not self._path_matches_candidate(checked.executable_path, candidate)
                        or not self._path_matches_candidate(checked.canonical_path, candidate)
                        or dict(checked.file_identity) != current_identity):
                    raise ApplicationCatalogError("V1 权限门回读了其他目标身份；启动预览已阻断。")
                fingerprint_facts = {
                    "candidate_key": key,
                    "canonical_path": candidate.canonical,
                    "file_identity": current_identity,
                    "target_rows": facts["target_rows"],
                    "grant_rows": facts["grant_rows"],
                    "skill_enabled": facts["skill_enabled"],
                }
                binding = {
                    "candidate_token": token,
                    "candidate_key": key,
                    "display_name": candidate.name,
                    "location_label": candidate.location,
                    "target_id": target_id,
                    "executable_path": str(candidate.path),
                    "canonical_path": candidate.canonical,
                    "file_identity": dict(current_identity),
                    "fingerprint": self._fingerprint(fingerprint_facts),
                    "facts": fingerprint_facts,
                }
                try:
                    yield binding
                finally:
                    after = self._facts(key)
                    after_target = after["target_rows"][0] if len(after["target_rows"]) == 1 else None
                    after_facts = {
                        "candidate_key": key,
                        "canonical_path": candidate.canonical,
                        "file_identity": after["file_identity"],
                        "target_rows": after["target_rows"],
                        "grant_rows": after["grant_rows"],
                        "skill_enabled": after["skill_enabled"],
                    }
                    if (after_target is None or not after["target_path_bound"]
                            or self._fingerprint(after_facts) != binding["fingerprint"]):
                        raise ApplicationCatalogError("目标、文件身份或授权在启动操作期间变化；结果未核验。")

    @staticmethod
    def _path_matches_candidate(value: object, candidate: _Candidate) -> bool:
        """Compare untrusted DB path text without resolving or opening it."""
        if not isinstance(value, str) or not value or len(value) > 32767 or "\x00" in value:
            return False
        if os.name == "nt":
            drive, tail = os.path.splitdrive(value)
            if (not drive or len(drive) != 2 or drive[1] != ":" or not tail.startswith("\\")
                    or value.startswith(("\\\\", "//")) or "\\\\?\\" in value
                    or "\\\\.\\" in value or ":" in tail):
                return False
            if any(part.endswith((".", " ")) for part in Path(value).parts[1:]):
                return False
        elif not Path(value).is_absolute():
            return False
        try:
            # Allow only Windows' case-insensitive spelling rule. Do not normalize
            # separators, dot segments, device aliases, or trailing-dot spellings.
            return (value.casefold() == candidate.canonical.casefold()
                    if os.name == "nt" else value == candidate.canonical)
        except (OSError, RuntimeError, ValueError):
            return False

    def _target_path_bound(
        self, candidate: _Candidate, target: Mapping[str, object], identity: object,
    ) -> bool:
        stored_identity = self._decode_identity(target.get("file_identity_json"))
        return bool(
            self._path_matches_candidate(target.get("executable_path"), candidate)
            and self._path_matches_candidate(target.get("canonical_path"), candidate)
            and isinstance(identity, dict) and stored_identity == identity
            and int(target.get("id") or 0) > 0
        )

    def _target_rows(self, canonical: str, expected_target_id: int | None = None) -> list[dict[str, object]]:
        rows = self._store.connection.execute(
            """SELECT id, display_name, executable_path, canonical_path, file_identity_json,
                      enabled, created_at_utc, updated_at_utc
                 FROM application_targets WHERE canonical_path = ? ORDER BY id LIMIT 2""",
            (canonical,),
        ).fetchall()
        found = {int(row["id"]): dict(row) for row in rows}
        if expected_target_id is not None:
            expected = self._store.connection.execute(
                """SELECT id, display_name, executable_path, canonical_path, file_identity_json,
                          enabled, created_at_utc, updated_at_utc
                     FROM application_targets WHERE id = ? LIMIT 2""",
                (int(expected_target_id),),
            ).fetchall()
            found.update({int(row["id"]): dict(row) for row in expected})
        return [found[target_id] for target_id in sorted(found)]

    def _grant_rows(self, target_id: int) -> list[dict[str, object]]:
        rows = self._store.connection.execute(
            """SELECT id, skill_id, permission, target_id, enabled, created_at_utc, updated_at_utc
                 FROM permission_grants
                WHERE target_id = ? AND skill_id = ? AND permission = ? ORDER BY id LIMIT 2""",
            (target_id, _SKILL, _PERMISSION),
        ).fetchall()
        return [dict(row) for row in rows]

    def _skill_enabled(self) -> bool | None:
        try:
            return bool(self._tasks.skills.get(_SKILL).enabled)
        except Exception:
            return None

    def _audit_max(self) -> int:
        # Global primary-key watermark is cheap and conservatively invalidates a preview
        # if any newer audit fact appears while the user is confirming.
        row = self._store.connection.execute(
            "SELECT COALESCE(MAX(id), 0) AS latest_id FROM permission_audit"
        ).fetchone()
        return int(row["latest_id"]) if row else 0

    def _facts(self, key: str) -> dict[str, object]:
        candidate = self._candidates[key]
        identity = None
        file_error = ""
        try:
            with self._guarded_candidate(key) as (_canonical, current):
                identity = current
        except ApplicationCatalogError as exc:
            file_error = str(exc)
        targets = self._target_rows(candidate.canonical, self._expected_target_ids.get(key))
        target = targets[0] if len(targets) == 1 else None
        grants = self._grant_rows(int(target["id"])) if target else []
        target_path_bound = bool(
            target is not None and self._target_path_bound(candidate, target, identity)
        )
        return {
            "candidate_key": key, "canonical_path": candidate.canonical,
            "file_identity": identity, "file_error": file_error,
            "target_rows": targets, "grant_rows": grants,
            "target_path_bound": target_path_bound,
            "skill_enabled": self._skill_enabled(),
            # Always capture a real pre-operation watermark, even before target registration.
            "audit_max": self._audit_max(),
        }

    @staticmethod
    def _decode_identity(value: object) -> dict[str, int] | None:
        try:
            parsed = json.loads(str(value))
            if not isinstance(parsed, dict):
                return None
            return {str(k): int(v) for k, v in parsed.items()}
        except (TypeError, ValueError, json.JSONDecodeError):
            return None

    def _public_row(self, key: str, token: str, facts: dict[str, object]) -> dict[str, object]:
        candidate = self._candidates[key]
        targets = facts["target_rows"]
        target = targets[0] if len(targets) == 1 else None
        grants = facts["grant_rows"] if target else []
        skill = facts["skill_enabled"]
        current_identity = facts["file_identity"]
        path_bound = bool(facts.get("target_path_bound"))
        registered = target is not None
        conflict = len(targets) > 1

        if not registered:
            registration = "未登记"
            identity_text = "文件身份可核验" if current_identity is not None else "文件身份不可核验"
            grant_text, target_enabled, grant_enabled = "尚无目标授权", False, None
        else:
            target_enabled = bool(target["enabled"])
            stored_identity = self._decode_identity(target["file_identity_json"])
            identity_ok = current_identity is not None and stored_identity == current_identity
            identity_text = ("登记路径与合成目标不一致" if identity_ok and not path_bound else
                             "身份一致" if identity_ok else
                             "身份已变化，需重新登记" if current_identity is not None else "身份不可核验")
            if len(grants) == 1:
                grant_enabled = bool(grants[0]["enabled"])
                conflict = target_enabled != grant_enabled
                grant_text = (("已授权" if grant_enabled else "已撤权")
                              if not conflict else "目标与授权记录矛盾")
            else:
                grant_enabled, conflict, grant_text = None, True, "授权记录缺失或重复"
            registration = "已登记且启用" if target_enabled else "已登记但已停用"

        check_ok = bool(
            registered and target_enabled and grant_enabled is True and skill is True
            and current_identity is not None and identity_text == "身份一致"
            and path_bound and not conflict
        )
        check_text = "未满足只读权限检查"
        if registered and not path_bound and identity_text == "登记路径与合成目标不一致":
            check_text = "登记路径与合成目标不一致；已阻断 V1 文件检查。"
        if check_ok and target is not None:
            try:
                with self._guarded_candidate(key) as (_canonical, locked_identity):
                    if not self._target_path_bound(candidate, target, locked_identity):
                        raise ApplicationCatalogError("登记路径或文件身份不匹配。")
                    checked = self._tasks.permissions.check_application_launch(
                        _SKILL, int(target["id"]),
                    )
                    if (not self._path_matches_candidate(checked.executable_path, candidate)
                            or not self._path_matches_candidate(checked.canonical_path, candidate)
                            or dict(checked.file_identity) != locked_identity):
                        raise ApplicationCatalogError("V1 权限核验返回了不同目标身份。")
                    check_text = ("V1 权限门只读检查通过" if os.name == "nt" else
                                  "V1 权限门只读检查通过；非 Windows 路径锁保证未等同原生 Windows")
            except Exception:
                check_text = "V1 权限门只读检查未通过；未创建启动任务。"

        return {
            "token": token,
            "display_name": candidate.name,
            "location_label": candidate.location,
            "fixture_label": candidate.kind,
            "selected": key == self._selected_key,
            "registration_text": registration,
            "registered": registered,
            "target_enabled": target_enabled,
            "grant_text": grant_text,
            "grant_enabled": grant_enabled,
            "skill_text": ("全局启动技能已启用" if skill is True else
                           "全局启动技能已停用" if skill is False else "全局技能状态未知"),
            "skill_enabled": skill is True,
            "identity_text": identity_text,
            "file_safe": current_identity is not None,
            "permission_check_text": check_text,
            "can_launch_preview": bool(check_ok and check_text.startswith("V1 权限门只读检查通过")
                                       and os.name == "nt"),
            "execution_text": "本批应用启动锁定",
            "status_text": ("授权记录需核查" if conflict else
                            "登记路径与合成目标不一致；已阻断启动预览" if registered and not path_bound else
                            "目标身份需重新登记" if registered and identity_text != "身份一致" else
                            "文件范围无法核验" if current_identity is None else
                            "已登记；目标授权与全局技能状态分别显示" if registered else
                            "可预览登记；登记会同时授予目标启动权限"),
            "can_register": current_identity is not None and len(targets) <= 1 and not conflict,
            "can_enable": bool(registered and not conflict and path_bound and not target_enabled
                               and grant_enabled is False and identity_text == "身份一致"),
            # Revocation remains available for a stale/missing file if the exact DB target/grant agree.
            "can_disable": bool(registered and not conflict and target_enabled and grant_enabled is True),
            "has_conflict": conflict,
        }

    def _read_history(self, target_id: int | None) -> None:
        self._history, self._history_truncated = [], False
        self._history_scope_limited = False
        if target_id is None:
            return
        latest = int(self._store.connection.execute(
            "SELECT COALESCE(MAX(id), 0) FROM permission_audit"
        ).fetchone()[0])
        lower = max(1, latest - 999)
        self._history_scope_limited = lower > 1
        rows = self._store.connection.execute(
            """SELECT id, action, decision, occurred_at_utc FROM permission_audit
                WHERE id >= ? AND id <= ? AND target_id = ? AND skill_id = ? AND permission = ?
                  AND action IN (?, ?, ?)
                ORDER BY occurred_at_utc DESC, id DESC LIMIT 21""",
            (lower, latest, target_id, _SKILL, _PERMISSION, *_AUDIT_ACTIONS),
        ).fetchall()
        self._history_truncated = len(rows) > 20
        for row in rows[:20]:
            action, decision = str(row["action"]), str(row["decision"])
            if action not in _ACTION_LABELS or decision not in {"granted", "revoked"}:
                continue
            self._history.append({
                "action_text": _ACTION_LABELS[action],
                "decision_text": "已授予" if decision == "granted" else "已撤权",
                "occurred_at": str(row["occurred_at_utc"]),
                "source_text": "本次隔离实验记录",
            })

    @staticmethod
    def _fingerprint(value: object) -> str:
        return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"))

    def _refresh_rows_only(self) -> None:
        self._rows = [
            self._public_row(key, self._candidate_tokens[key], self._facts(key))
            for key in self._candidates
        ]
        target_id = None
        if self._selected_key:
            rows = self._target_rows(
                self._candidates[self._selected_key].canonical,
                self._expected_target_ids.get(self._selected_key),
            )
            if len(rows) == 1:
                target_id = int(rows[0]["id"])
        self._read_history(target_id)

    def _refresh(self, status: str | None = None) -> None:
        previous = self._selected_key
        self._generation += 1
        self._preview, self._preview_public = None, {}
        self._candidate_tokens.clear()
        self._keys_by_token.clear()
        for key in self._candidates:
            token = secrets.token_urlsafe(24)
            self._candidate_tokens[key] = token
            self._keys_by_token[token] = key
        if previous not in self._candidates:
            self._selected_key = next(iter(self._candidates), None)
        self._refresh_rows_only()
        for row in self._rows:
            if row["selected"]:
                row["history_count"] = len(self._history)
        self._status = status or (
            "应用与权限页面未激活；确认令牌已失效。" if not self._active
            else "已从本次临时数据库刷新应用、目标授权及有限相关历史。"
        )

    def refresh(self) -> None:
        with self._lock:
            if not self._closed:
                self._refresh()

    def select_candidate(self, token: str) -> bool:
        with self._lock:
            if self._closed or not self._active:
                self._status = "页面未激活；未选择目标。"
                return False
            key = self._keys_by_token.get(token)
            if key is None:
                self._status = "目标列表已变化；未选择旧项目，请刷新。"
                return False
            self._selected_key = key
            self._preview, self._preview_public = None, {}
            self._refresh(status="已选择合成目标；登记状态、授权及历史均来自隔离数据库。")
            return True

    def prepare_action(self, token: str, action: str) -> bool:
        with self._lock:
            if self._closed or not self._active:
                self._status = "应用页面未激活；未生成操作确认。"
                return False
            key = self._keys_by_token.get(token)
            if key is None or action not in {"register", "enable", "disable"}:
                self._status = "目标或操作已失效；未生成确认，也未写入记录。"
                return False
            self._selected_key = key
            self._preview, self._preview_public = None, {}
            try:
                if action == "disable":
                    # Revocation is DB-only and remains available if the fixture file is stale.
                    facts = self._facts(key)
                else:
                    with self._guarded_candidate(key):
                        facts = self._facts(key)
            except ApplicationCatalogError as exc:
                self._status = str(exc)
                self._refresh()
                return False

            targets = facts["target_rows"]
            target = targets[0] if len(targets) == 1 else None
            grants = facts["grant_rows"] if target else []
            identity = facts["file_identity"]
            if action != "disable" and identity is None:
                self._status = "文件身份无法核验；未生成确认。请检查隔离实验状态。"
                self._refresh(status=self._status)
                return False
            if len(targets) > 1:
                self._status = "发现重复目标记录；拒绝登记或授权变更。"
                self._refresh(status=self._status)
                return False
            if action == "register" and target is not None and (
                len(grants) != 1 or bool(target["enabled"]) != bool(grants[0]["enabled"])
            ):
                self._status = "目标与授权记录不一致；拒绝重新登记，未自动修复或变更。"
                self._refresh(status=self._status)
                return False
            if action in {"enable", "disable"}:
                if target is None or len(grants) != 1:
                    self._status = "目标或授权记录不完整；请先核查，未生成确认。"
                    self._refresh(status=self._status)
                    return False
                if bool(target["enabled"]) != bool(grants[0]["enabled"]):
                    self._status = "目标与授权状态矛盾；未自动修复或变更。"
                    self._refresh(status=self._status)
                    return False
                if action == "enable":
                    if bool(target["enabled"]):
                        self._status = "目标和授权已经启用；没有新增写入。"
                        self._refresh(status=self._status)
                        return False
                    if self._decode_identity(target["file_identity_json"]) != identity:
                        self._status = "文件身份已变化；需单独预览并确认重新登记。"
                        self._refresh(status=self._status)
                        return False
                else:
                    if not bool(target["enabled"]):
                        self._status = "目标已停用并撤权；没有新增写入。"
                        self._refresh(status=self._status)
                        return False

            if action == "register":
                if target is None:
                    title, label = "登记合成应用并确认授权", "登记并授权"
                    summary = (f"位置：{self._candidates[key].location}。V1 登记会同时建立应用目标并授予 "
                               "app.launch / application.launch；只写入本次隔离数据库。")
                else:
                    title, label = "重新登记并恢复目标授权", "重新登记并授权"
                    summary = (f"位置：{self._candidates[key].location}。V1 会更新文件身份、重新启用目标并恢复 "
                               "application.launch 授权；这是明确的重新授权操作，只影响本次隔离数据库。")
            elif action == "enable":
                title, label = "重新启用并授权", "启用并恢复授权"
                summary = (f"位置：{self._candidates[key].location}。将启用该目标并恢复其 application.launch "
                           "授权；不会开启全局技能，也不会启动应用。")
            else:
                title, label = "停用并撤销目标授权", "停用并撤权"
                summary = (f"位置：{self._candidates[key].location}。将停用该目标并撤销其 application.launch "
                           "授权；不会停止正在运行的程序。")

            self._preview = {
                "token": secrets.token_urlsafe(32),
                "generation": self._generation,
                "candidate_key": key,
                "action": action,
                "fingerprint": self._fingerprint(facts),
                "expires_at": time.monotonic() + 120.0,
            }
            self._preview_public = {
                "title": title, "summary": summary, "action_label": label,
                "token_hint": "确认只对当前所选合成目标及其当前状态有效。",
                "token": str(self._preview["token"]),
            }
            self._status = "已生成只读确认预览；尚未登记、授权或变更记录。"
            self._refresh_rows_only()
            return True

    def _operation_snapshot(self, key: str) -> dict[str, object]:
        facts = self._facts(key)
        tasks_count = int(self._store.connection.execute("SELECT COUNT(*) FROM tasks").fetchone()[0])
        return {"facts": facts, "tasks_count": tasks_count}

    def _audit_target_from_operation(
        self, before: dict, action: str, decision: str,
    ) -> int | None:
        watermark = int(before["facts"]["audit_max"])
        rows = self._store.connection.execute(
            """SELECT id, task_id, action, decision, skill_id, permission, target_id
                 FROM permission_audit WHERE id > ? ORDER BY id LIMIT 2""",
            (watermark,),
        ).fetchall()
        if len(rows) != 1:
            return None
        row = rows[0]
        try:
            if (row["task_id"] is None and str(row["action"]) == action
                    and str(row["decision"]) == decision
                    and str(row["skill_id"]) == _SKILL
                    and str(row["permission"]) == _PERMISSION
                    and int(row["target_id"] or 0) > 0):
                return int(row["target_id"])
        except (TypeError, ValueError):
            return None
        return None

    def _verify_written(
        self, key: str, action: str, before: dict, after: dict,
        *, expected_target_id: int | None,
    ) -> bool:
        facts = after["facts"]
        targets = facts["target_rows"]
        if len(targets) != 1 or expected_target_id is None:
            return False
        target = targets[0]
        target_id = int(target["id"])
        before_targets = before["facts"]["target_rows"]
        grants = facts["grant_rows"]
        if (len(grants) != 1 or int(after["tasks_count"]) != int(before["tasks_count"])
                or target_id != expected_target_id):
            return False
        candidate = self._candidates[key]
        current_identity = facts.get("file_identity")
        paths_bound = bool(
            self._path_matches_candidate(target["canonical_path"], candidate)
            and self._path_matches_candidate(target["executable_path"], candidate)
        )
        if not paths_bound:
            return False
        if action != "disable" and (
                not facts.get("target_path_bound")
                or not isinstance(current_identity, dict)
                or self._decode_identity(target["file_identity_json"]) != current_identity):
            return False

        expected_enabled = action != "disable"
        if action == "register":
            if (not bool(target["enabled"])
                    or str(target["display_name"]) != candidate.path.stem
                    or not bool(grants[0]["enabled"])):
                return False
            if before_targets:
                if len(before_targets) != 1 or int(before_targets[0]["id"]) != target_id:
                    return False
                expected_action = "application_reauthorized"
            else:
                expected_action = "application_registered"
            expected_decision = "granted"
        else:
            if len(before_targets) != 1:
                return False
            before_target = before_targets[0]
            before_grants = before["facts"]["grant_rows"]
            if len(before_grants) != 1 or int(before_target["id"]) != target_id:
                return False
            # Enabling/disabling may only change the target/grant enabled flags and update times.
            for field in ("display_name", "executable_path", "canonical_path", "file_identity_json", "created_at_utc"):
                if target[field] != before_target[field]:
                    return False
            previous_grant = before_grants[0]
            for field in ("id", "skill_id", "permission", "target_id", "created_at_utc"):
                if grants[0][field] != previous_grant[field]:
                    return False
            if (bool(target["enabled"]) != expected_enabled
                    or bool(grants[0]["enabled"]) != expected_enabled
                    or facts["skill_enabled"] != before["facts"]["skill_enabled"]):
                return False
            expected_action = "application_grant_changed"
            expected_decision = "granted" if expected_enabled else "revoked"

        before_watermark = int(before["facts"]["audit_max"])
        after_max = int(facts["audit_max"])
        if after_max <= before_watermark:
            return False
        # Require one and only one new global audit row in the observed watermark
        # interval. A concurrent unrelated or same-target writer makes the result unknown.
        audit = self._store.connection.execute(
            """SELECT id, task_id, action, decision, skill_id, permission, target_id
                 FROM permission_audit WHERE id > ? AND id <= ? ORDER BY id LIMIT 2""",
            (before_watermark, after_max),
        ).fetchall()
        return (
            len(audit) == 1
            and audit[0]["task_id"] is None
            and int(audit[0]["target_id"] or 0) == target_id
            and str(audit[0]["action"]) == expected_action
            and str(audit[0]["decision"]) == expected_decision
            and str(audit[0]["skill_id"]) == _SKILL
            and str(audit[0]["permission"]) == _PERMISSION
        )

    def confirm_action(self, token: str) -> bool:
        with self._lock:
            preview = self._preview
            if self._closed or not self._active:
                self._preview, self._preview_public = None, {}
                self._refresh(status="应用页面未激活；确认已失效，未写入记录。")
                return False
            if not preview:
                self._refresh(status="没有有效操作确认；未写入记录。")
                return False
            if (not isinstance(token, str) or not token
                    or not secrets.compare_digest(token, str(preview["token"]))):
                self._status = "确认事件与当前预览不匹配；当前预览仍保留，未写入记录。"
                return False
            self._preview, self._preview_public = None, {}
            if (int(preview["generation"]) != self._generation
                or time.monotonic() > float(preview["expires_at"])):
                self._refresh(status="确认已过期或列表已变化；未写入记录，请重新核对。")
                return False

            key, action = str(preview["candidate_key"]), str(preview["action"])
            guard = nullcontext() if action == "disable" else self._guarded_candidate(key)
            try:
                with guard:
                    before = self._operation_snapshot(key)
                    if self._fingerprint(before["facts"]) != str(preview["fingerprint"]):
                        self._refresh(status="目标、权限或全局技能状态已变化；旧确认失效，未执行写入。")
                        return False
                    error = None
                    expected_target_id = None
                    try:
                        if action == "register":
                            prior_targets = before["facts"]["target_rows"]
                            if len(prior_targets) == 1:
                                expected_target_id = int(prior_targets[0]["id"])
                            try:
                                registered_id = self._tasks.register_application(str(self._candidates[key].path))
                            except Exception:
                                # A post-commit notification can fail after V1 wrote its
                                # operation audit. Recover identity only from that exact
                                # causal audit row, never from the newest target row.
                                expected_action = (
                                    "application_reauthorized" if prior_targets
                                    else "application_registered"
                                )
                                expected_target_id = self._audit_target_from_operation(
                                    before, expected_action, "granted",
                                )
                                raise
                            else:
                                returned_id = int(registered_id)
                                if expected_target_id is not None and returned_id != expected_target_id:
                                    expected_target_id = None
                                else:
                                    expected_target_id = returned_id
                        else:
                            target = before["facts"]["target_rows"][0]
                            expected_target_id = int(target["id"])
                            self._tasks.set_application_enabled(int(target["id"]), action == "enable")
                    except Exception as exc:
                        error = exc
                    after = self._operation_snapshot(key)
                    verified = self._verify_written(
                        key, action, before, after, expected_target_id=expected_target_id,
                    )
                    if verified:
                        if action == "register":
                            self._expected_target_ids[key] = int(after["facts"]["target_rows"][0]["id"])
                        status = ("操作已提交并回读核验；应用启动仍锁定。" if error is None else
                                  "授权记录已提交并回读核验，但后续通知异常；请刷新，不要重复操作。")
                        result = True
                    elif (self._fingerprint(after["facts"]) == self._fingerprint(before["facts"])
                          and after["tasks_count"] == before["tasks_count"]):
                        status, result = "操作未完成；回读确认数据未变化，没有自动重试。", False
                    else:
                        status, result = "操作结果不确定；已禁止自动重试，请刷新核对隔离记录。", False
            except ApplicationCatalogError as exc:
                status, result = str(exc), False
            except Exception:
                status, result = "无法核实操作结果；已禁止自动重试，请刷新记录。", False
            self._refresh(status=status)
            return result

    def cancel_preview(self, token: str = "") -> bool:
        with self._lock:
            pending = self._preview is not None
            if pending and (not isinstance(token, str) or not token
                    or not secrets.compare_digest(token, str(self._preview["token"]))):
                self._status = "取消事件与当前预览不匹配；当前预览仍保留，未写入记录。"
                return False
            self._preview, self._preview_public = None, {}
            if not self._closed:
                message = ("已取消确认预览；登记、授权与审计记录未因取消而写入。"
                           if pending else "没有待取消的确认预览；未写入记录。")
                self._refresh(status=message)
            return True

    def open_confirmation(self) -> bool:
        with self._lock:
            if (self._closed or not self._active or self._preview is None
                    or time.monotonic() > float(self._preview["expires_at"])
                    or int(self._preview["generation"]) != self._generation):
                self._preview, self._preview_public = None, {}
                self._status = "没有仍有效的应用操作预览；请重新核对。"
                return False
            return True

    def set_page_active(self, active: bool) -> None:
        with self._lock:
            if self._closed:
                return
            active = bool(active)
            if self._active == active:
                if active:
                    self._refresh()
                return
            self._active = active
            if active:
                self._refresh(status="已返回应用页面；选择及权限状态已重新读取。")
            else:
                self._preview, self._preview_public = None, {}
                self._generation += 1
                self._status = "已离开应用页面；所有待确认操作均已失效。"

    def close(self) -> None:
        with self._lock:
            self._active = False
            self._preview, self._preview_public = None, {}
            self._candidate_tokens.clear()
            self._keys_by_token.clear()
            self._rows.clear()
            self._history.clear()
            self._closed = True
            self._status = "应用实验适配器已关闭。"
