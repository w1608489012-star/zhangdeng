"""Guarded, V2-only persistence for the explicitly selected app workspace lab.

The V1 LocalStore database remains the single source of business facts.  This
module owns only the fixed V2 app-data location, a single-session lock and a
small V2 bootstrap marker; it never migrates an existing database.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import sqlite3
import stat
import tempfile
import uuid
from datetime import datetime, timezone


class PersistentWorkspaceError(RuntimeError):
    """Persistent mode is unsafe or cannot be read without modifying old data."""


class PersistentWorkspaceBusyError(PersistentWorkspaceError):
    """The operating system confirmed that the session byte range is locked."""

    def __init__(self, message: str, *, windows_error_code=None, source_errno=None):
        super().__init__(message)
        self.windows_error_code = windows_error_code
        self.source_errno = source_errno


class PersistentWorkspaceAccessError(PersistentWorkspaceError):
    """The current process cannot access or verify the session lock safely."""

    def __init__(self, message: str, *, windows_error_code=None, source_errno=None):
        super().__init__(message)
        self.windows_error_code = windows_error_code
        self.source_errno = source_errno


class PersistentWorkspaceUnverifiedError(PersistentWorkspaceError):
    """The lock failure could not be safely classified; startup must stop."""

    def __init__(self, message: str, *, windows_error_code=None, source_errno=None):
        super().__init__(message)
        self.windows_error_code = windows_error_code
        self.source_errno = source_errno


def _probe_windows_lock_failure(lock_file) -> int | None:
    """Return a raw Win32 lock error after the CRT collapsed one to errno 13.

    The probe uses the same byte range as ``msvcrt.locking``. A successful
    probe is immediately released and is not treated as permission to open the
    profile; it means only that the original failure could not be confirmed as
    another process holding the range.
    """
    import ctypes
    import msvcrt
    from ctypes import wintypes

    class _OverlappedOffset(ctypes.Structure):
        _fields_ = [("Offset", wintypes.DWORD), ("OffsetHigh", wintypes.DWORD)]

    class _OverlappedUnion(ctypes.Union):
        _fields_ = [("offset", _OverlappedOffset), ("Pointer", ctypes.c_void_p)]

    class _Overlapped(ctypes.Structure):
        _anonymous_ = ("u",)
        _fields_ = [
            ("Internal", ctypes.c_size_t),
            ("InternalHigh", ctypes.c_size_t),
            ("u", _OverlappedUnion),
            ("hEvent", wintypes.HANDLE),
        ]

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    lock_file_ex = kernel32.LockFileEx
    lock_file_ex.argtypes = [
        wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD,
        wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(_Overlapped),
    ]
    lock_file_ex.restype = wintypes.BOOL
    unlock_file_ex = kernel32.UnlockFileEx
    unlock_file_ex.argtypes = [
        wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD,
        wintypes.DWORD, ctypes.POINTER(_Overlapped),
    ]
    unlock_file_ex.restype = wintypes.BOOL

    overlapped = _Overlapped()
    handle = msvcrt.get_osfhandle(lock_file.fileno())
    ctypes.set_last_error(0)
    if lock_file_ex(handle, 0x00000003, 0, 1, 0, ctypes.byref(overlapped)):
        if not unlock_file_ex(handle, 0, 1, 0, ctypes.byref(overlapped)):
            error = ctypes.get_last_error()
            raise OSError(error, ctypes.FormatError(error))
        return None
    return ctypes.get_last_error()


def has_confirmed_workspace_deletion(connection: sqlite3.Connection, workspace_id: str) -> bool:
    """Require a durable V1 audit fact before repairing an orphaned profile anchor."""
    identity = str(workspace_id or "")
    if not identity:
        return False
    try:
        # Page through the exact V1 deletion contract. A fixed newest-N window
        # can hide a still-valid durable fact in a long-lived profile.
        last_id: int | None = None
        while True:
            if last_id is None:
                rows = connection.execute(
                    """SELECT id, target_id, reason, occurred_at_utc, details_json
                       FROM permission_audit
                       WHERE task_id IS NULL AND skill_id = 'workspace.launch'
                         AND permission = 'workspace.configuration'
                         AND action = 'workspace_deleted' AND decision = 'deleted'
                       ORDER BY id DESC LIMIT 256"""
                ).fetchall()
            else:
                rows = connection.execute(
                    """SELECT id, target_id, reason, occurred_at_utc, details_json
                       FROM permission_audit
                       WHERE task_id IS NULL AND skill_id = 'workspace.launch'
                         AND permission = 'workspace.configuration'
                         AND action = 'workspace_deleted' AND decision = 'deleted'
                         AND id < ?
                       ORDER BY id DESC LIMIT 256""",
                    (last_id,),
                ).fetchall()
            for row in rows:
                # Match the V1 writer's complete deletion identity; a similar
                # but malformed audit row is not sufficient recovery evidence.
                if (row[1] is not None
                        or str(row[2] or "") != "用户删除工作空间配置；既有运行记录保留"
                        or not str(row[3] or "")):
                    continue
                try:
                    occurred = datetime.fromisoformat(str(row[3]).replace("Z", "+00:00"))
                except (TypeError, ValueError, OverflowError):
                    continue
                if (occurred.tzinfo is None or occurred.utcoffset() is None
                        or occurred.utcoffset() != timezone.utc.utcoffset(occurred)):
                    continue
                try:
                    details = json.loads(str(row[4] or "{}"))
                except (TypeError, ValueError):
                    continue
                version = details.get("version") if isinstance(details, dict) else None
                if (isinstance(details, dict)
                        and set(details) == {"workspace_id", "version"}
                        and str(details.get("workspace_id") or "") == identity
                        and isinstance(version, int) and not isinstance(version, bool)
                        and version >= 1):
                    return True
            if len(rows) < 256:
                return False
            last_id = int(rows[-1][0])
    except sqlite3.Error:
        return False


PRODUCT_DIRECTORY = "ZhangdengV2-Lab"
MODE_DIRECTORY = "product-realuse04"
DATABASE_NAME = "workspace.sqlite3"
LOCK_NAME = "session.lock"
META_TABLE = "v2_product_realuse04_meta"
META_SCHEMA_VERSION = 1
PRODUCT_PROFILE_LAYOUT = {
    "lab": (PRODUCT_DIRECTORY, MODE_DIRECTORY, META_TABLE, META_SCHEMA_VERSION),
    "product": ("ZhangdengV2", "profile", "v2_product_profile_meta", 1),
}
WORKSPACE_NAME = "本机应用工作空间"
WORKSPACE_DESCRIPTION = "由掌灯管理的本机应用工作空间；启动目标仍须重新核验并逐次确认。"


def _has_reparse_point(path: str | Path) -> bool:
    try:
        info = Path(path).lstat()
    except FileNotFoundError:
        return False
    if stat.S_ISLNK(info.st_mode):
        return True
    return bool(getattr(info, "st_file_attributes", 0) & 0x400)


def _reject_reparse_chain(path: Path) -> None:
    chain = list(reversed((path, *path.parents)))
    for candidate in chain:
        if candidate.exists() or candidate.is_symlink():
            if _has_reparse_point(candidate):
                raise PersistentWorkspaceError("持久化目录路径包含符号链接或重解析点；已拒绝打开。")


def _check_windows_acl(path: Path) -> None:
    """Reject broad write ACEs and unreadable ACLs without changing permissions."""
    if os.name != "nt":
        mode = path.stat().st_mode
        if mode & (stat.S_IWGRP | stat.S_IWOTH):
            raise PersistentWorkspaceError("持久化目录对其他用户可写；已拒绝打开。")
        return
    import ctypes
    from ctypes import wintypes

    advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL
    open_process_token = advapi32.OpenProcessToken
    open_process_token.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)]
    open_process_token.restype = wintypes.BOOL
    get_token_information = advapi32.GetTokenInformation
    get_token_information.argtypes = [
        wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD),
    ]
    get_token_information.restype = wintypes.BOOL
    equal_sid = advapi32.EqualSid
    equal_sid.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    equal_sid.restype = wintypes.BOOL
    get_security = advapi32.GetNamedSecurityInfoW
    get_security.argtypes = [
        wintypes.LPWSTR, wintypes.DWORD, wintypes.DWORD,
        ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(ctypes.c_void_p),
        ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(ctypes.c_void_p),
        ctypes.POINTER(ctypes.c_void_p),
    ]
    get_security.restype = wintypes.DWORD
    descriptor = ctypes.c_void_p()
    owner = ctypes.c_void_p()
    dacl = ctypes.c_void_p()
    result = int(get_security(
        str(path), 1, 0x00000001 | 0x00000004,
        ctypes.byref(owner), None, ctypes.byref(dacl), None, ctypes.byref(descriptor),
    ))
    if result != 0 or not owner.value or not dacl.value:
        raise PersistentWorkspaceError("无法核验持久化目录权限；已拒绝打开。")
    try:
        class AclInfo(ctypes.Structure):
            _fields_ = [("AceCount", wintypes.DWORD), ("AclBytesInUse", wintypes.DWORD),
                        ("AclBytesFree", wintypes.DWORD)]

        acl_info = AclInfo()
        get_acl_information = advapi32.GetAclInformation
        get_acl_information.argtypes = [ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.c_int]
        get_acl_information.restype = wintypes.BOOL
        if not get_acl_information(dacl, ctypes.byref(acl_info), ctypes.sizeof(acl_info), 2):
            raise PersistentWorkspaceError("无法读取持久化目录权限；已拒绝打开。")
        token = wintypes.HANDLE()
        if not open_process_token(kernel32.GetCurrentProcess(), 0x0008, ctypes.byref(token)):
            raise PersistentWorkspaceError("无法核验持久化数据目录所有者；已拒绝打开。")
        try:
            needed = wintypes.DWORD()
            get_token_information(token, 1, None, 0, ctypes.byref(needed))
            if not needed.value:
                raise PersistentWorkspaceError("无法核验持久化数据目录所有者；已拒绝打开。")
            token_user = ctypes.create_string_buffer(needed.value)
            if not get_token_information(token, 1, token_user, needed.value, ctypes.byref(needed)):
                raise PersistentWorkspaceError("无法核验持久化数据目录所有者；已拒绝打开。")
            current_user_sid = ctypes.cast(token_user, ctypes.POINTER(ctypes.c_void_p))[0]
            if not current_user_sid or not equal_sid(owner, current_user_sid):
                raise PersistentWorkspaceError("持久化数据目录所有者与当前用户不一致；已拒绝打开。")
        finally:
            kernel32.CloseHandle(token)
        is_well_known = advapi32.IsWellKnownSid
        is_well_known.argtypes = [ctypes.c_void_p, ctypes.c_int]
        is_well_known.restype = wintypes.BOOL
        is_valid_sid = advapi32.IsValidSid
        is_valid_sid.argtypes = [ctypes.c_void_p]
        is_valid_sid.restype = wintypes.BOOL
        get_ace = advapi32.GetAce
        get_ace.argtypes = [ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(ctypes.c_void_p)]
        get_ace.restype = wintypes.BOOL
        broad_sids = (1, 11, 17, 27, 28)  # World, Interactive, Authenticated Users, Users, Guests.
        broad_write = 0x40000000 | 0x10000000 | 0x00000002 | 0x00000004 | 0x00000010 \
            | 0x00000040 | 0x00000100 | 0x00010000 | 0x00040000 | 0x00080000
        for index in range(int(acl_info.AceCount)):
            ace = ctypes.c_void_p()
            if not get_ace(dacl, index, ctypes.byref(ace)) or not ace.value:
                raise PersistentWorkspaceError("持久化目录 ACL 无法完整核验；已拒绝打开。")
            ace_type = ctypes.cast(ace, ctypes.POINTER(ctypes.c_ubyte))[0]
            if ace_type not in (0, 5, 9, 11):  # allow and callback allow ACEs
                continue
            raw_ace = ctypes.cast(ace, ctypes.POINTER(ctypes.c_ubyte))
            ace_size = int(raw_ace[2]) | (int(raw_ace[3]) << 8)
            mask = int(ctypes.cast(ace, ctypes.POINTER(wintypes.DWORD))[1])
            sid_offset = 8
            if ace_type in (5, 11):
                # ACCESS_ALLOWED_OBJECT_ACE has flags and optional GUIDs
                # between the mask and SID. Do not interpret the flags as a SID.
                object_flags = int(ctypes.cast(ace, ctypes.POINTER(wintypes.DWORD))[2])
                sid_offset = 12 + (16 if object_flags & 0x1 else 0) + (16 if object_flags & 0x2 else 0)
            if ace_size < sid_offset + 8:
                raise PersistentWorkspaceError("持久化目录 ACL 结构无法完整核验；已拒绝打开。")
            sid = ctypes.c_void_p(ace.value + sid_offset)
            if not is_valid_sid(sid):
                raise PersistentWorkspaceError("持久化目录 ACL 主体无法完整核验；已拒绝打开。")
            if int(mask) & broad_write and any(is_well_known(sid, kind) for kind in broad_sids):
                raise PersistentWorkspaceError("持久化目录允许其他用户写入；已拒绝打开。")
    finally:
        kernel32.LocalFree.argtypes = [ctypes.c_void_p]
        kernel32.LocalFree.restype = ctypes.c_void_p
        kernel32.LocalFree(descriptor)


def _verify_write_access(root: Path) -> None:
    probe = root / (".write-check-" + uuid.uuid4().hex)
    try:
        fd = os.open(probe, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        try:
            os.write(fd, b"v2-persistent-store-check")
            os.fsync(fd)
        finally:
            os.close(fd)
        probe.unlink()
    except OSError as exc:
        try:
            probe.unlink(missing_ok=True)
        except OSError:
            pass
        raise PersistentWorkspaceError("持久化目录无法完成受控写入核验；已拒绝打开。") from exc


def resolve_persistent_data_root(
    local_app_data_root: str | Path | None = None, *, profile: str = "lab",
) -> Path:
    """Resolve a guarded V2 data root; injected parents are test-only."""
    if profile not in PRODUCT_PROFILE_LAYOUT:
        raise PersistentWorkspaceError("持久化数据类型不受支持；已拒绝打开。")
    raw = local_app_data_root if local_app_data_root is not None else os.environ.get("LOCALAPPDATA")
    if not raw:
        raise PersistentWorkspaceError("Windows 本地应用数据位置不可用；未创建持久化数据。")
    base = Path(raw)
    if not base.is_absolute() or ".." in base.parts or str(base).startswith(("\\\\", "//")):
        raise PersistentWorkspaceError("持久化数据根路径不符合本机目录边界；已拒绝。")
    _reject_reparse_chain(base)
    if base.exists() and not base.is_dir():
        raise PersistentWorkspaceError("本地应用数据位置不是目录；已拒绝。")
    if not base.exists():
        raise PersistentWorkspaceError("本地应用数据位置不存在；不会自行创建用户配置根目录。")
    product_name, mode_name, _meta_table, _schema_version = PRODUCT_PROFILE_LAYOUT[profile]
    product = base / product_name
    if profile == "product" and (product / ".profile-migration.lock").exists():
        raise PersistentWorkspaceError("本地资料迁移正在进行；产品数据库保持关闭。")
    mode = product / mode_name
    for directory in (product, mode):
        if directory.exists() and not directory.is_dir():
            raise PersistentWorkspaceError("持久化目录路径已被非目录占用；已拒绝。")
        if not directory.exists():
            directory.mkdir()
        _reject_reparse_chain(directory)
        _check_windows_acl(directory)
    _verify_write_access(mode)
    return mode.resolve(strict=True)


class PersistentDataLease:
    """Single-process owner; close releases the lock but retains all data files."""

    def __init__(self, root: Path, *, profile: str = "lab"):
        if profile not in PRODUCT_PROFILE_LAYOUT:
            raise PersistentWorkspaceError("持久化数据类型不受支持；已拒绝打开。")
        self.profile = profile
        _product_name, _mode_name, self.meta_table, self.meta_schema_version = PRODUCT_PROFILE_LAYOUT[profile]
        self.root = root
        self.database_path = root / DATABASE_NAME
        self.lock_path = root / LOCK_NAME
        self._lock_file = None
        self._lock_kind = ""
        try:
            _reject_reparse_chain(root)
            _reject_reparse_chain(self.lock_path)
            if self.lock_path.exists():
                _check_windows_acl(self.lock_path)
            self._lock_file = self.lock_path.open("a+b")
            _reject_reparse_chain(self.lock_path)
            _check_windows_acl(self.lock_path)
            self._lock_file.seek(0, os.SEEK_END)
            if self._lock_file.tell() == 0:
                self._lock_file.write(b"0")
                self._lock_file.flush()
                os.fsync(self._lock_file.fileno())
            self._lock_file.seek(0)
            if os.name == "nt":
                import msvcrt
                try:
                    msvcrt.locking(self._lock_file.fileno(), msvcrt.LK_NBLCK, 1)
                except OSError as exc:
                    try:
                        lock_error = _probe_windows_lock_failure(self._lock_file)
                    except Exception as probe_exc:
                        raise PersistentWorkspaceUnverifiedError(
                            "无法安全确认本机资料会话锁状态；启动已阻断。"
                        ) from probe_exc
                    if lock_error == 33:  # ERROR_LOCK_VIOLATION
                        raise PersistentWorkspaceBusyError(
                            "本机资料会话锁正被占用；启动已阻断。",
                            windows_error_code=lock_error, source_errno=exc.errno,
                        ) from exc
                    if lock_error == 5:  # ERROR_ACCESS_DENIED
                        raise PersistentWorkspaceAccessError(
                            "当前账户无法访问本机资料会话锁；启动已阻断。",
                            windows_error_code=lock_error, source_errno=exc.errno,
                        ) from exc
                    raise PersistentWorkspaceUnverifiedError(
                        "Windows 未能确认本机资料会话锁状态；启动已阻断。",
                        windows_error_code=lock_error, source_errno=exc.errno,
                    ) from exc
                self._lock_kind = "windows"
            else:
                import fcntl
                try:
                    fcntl.flock(self._lock_file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    raise PersistentWorkspaceBusyError(
                        "本机资料会话锁正被占用；启动已阻断。"
                    ) from None
                self._lock_kind = "posix"
            self._preflight_database()
        except Exception as exc:
            self.close()
            if isinstance(exc, PersistentWorkspaceError):
                raise
            if isinstance(exc, PermissionError):
                raise PersistentWorkspaceAccessError(
                    "当前账户无法访问或核验本机资料；启动已阻断。",
                    source_errno=exc.errno,
                ) from exc
            raise PersistentWorkspaceUnverifiedError(
                "本机资料会话锁或持久化状态无法安全核验；启动已阻断。"
            ) from exc

    def _preflight_database(self) -> None:
        _reject_reparse_chain(self.root)
        if not self.database_path.exists():
            return
        _reject_reparse_chain(self.database_path)
        if not self.database_path.is_file():
            raise PersistentWorkspaceError("持久化数据库不是普通文件；已保留原数据并拒绝打开。")
        _check_windows_acl(self.database_path)
        try:
            uri = self.database_path.resolve(strict=True).as_uri() + "?mode=ro"
            connection = sqlite3.connect(uri, uri=True, timeout=1)
            try:
                checks = [str(row[0]) for row in connection.execute("PRAGMA quick_check").fetchall()]
                version = int(connection.execute("PRAGMA user_version").fetchone()[0])
                meta = connection.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name=?", (self.meta_table,),
                ).fetchone()
                if meta is None:
                    raise PersistentWorkspaceError(
                        "现有数据库没有本模式的身份标记；原数据保持不变并拒绝接管。"
                    )
                columns = [str(row[1]) for row in connection.execute(f"PRAGMA table_info({self.meta_table})")]
                if columns != ["schema_version", "workspace_id"]:
                    raise PersistentWorkspaceError("持久化模式标记结构不受支持；原数据保持不变。")
                markers = connection.execute(
                    f"SELECT schema_version, workspace_id FROM {self.meta_table} LIMIT 2"
                ).fetchall()
                if (len(markers) != 1 or int(markers[0][0]) != self.meta_schema_version
                        or not str(markers[0][1])):
                    raise PersistentWorkspaceError("持久化模式标记缺失或版本不受支持；原数据保持不变。")
                workspace = connection.execute(
                    "SELECT workspace_id FROM workspaces WHERE workspace_id=? LIMIT 2",
                    (str(markers[0][1]),),
                ).fetchall()
                if len(workspace) != 1 and not has_confirmed_workspace_deletion(
                        connection, str(markers[0][1])):
                    raise PersistentWorkspaceError("已保存工作空间身份无法核验；原数据保持不变。")
            finally:
                connection.close()
        except PersistentWorkspaceError:
            raise
        except Exception as exc:
            raise PersistentWorkspaceError("持久化数据库无法只读检查；原文件保持不变并拒绝写入。") from exc
        if checks != ["ok"]:
            raise PersistentWorkspaceError("持久化数据库完整性检查未通过；原文件保持不变并拒绝写入。")
        from super_brain.storage import SCHEMA_VERSION
        if version != int(SCHEMA_VERSION):
            raise PersistentWorkspaceError(
                "持久化数据库版本与当前 V1 LocalStore 不兼容；原数据保持不变，未执行迁移。"
            )

    def verify_database_after_open(self, expected_workspace_id: str) -> None:
        """Check newly created or reopened storage without changing its facts."""
        _reject_reparse_chain(self.root)
        _reject_reparse_chain(self.database_path)
        if not self.database_path.is_file():
            raise PersistentWorkspaceError("持久化数据库未形成普通文件；数据保持原样并拒绝继续。")
        _check_windows_acl(self.database_path)
        try:
            uri = self.database_path.resolve(strict=True).as_uri() + "?mode=ro"
            connection = sqlite3.connect(uri, uri=True, timeout=1)
            try:
                checks = [str(row[0]) for row in connection.execute("PRAGMA quick_check").fetchall()]
                version = int(connection.execute("PRAGMA user_version").fetchone()[0])
                marker = connection.execute(
                    f"SELECT schema_version, workspace_id FROM {self.meta_table} LIMIT 2"
                ).fetchall()
                workspaces = connection.execute(
                    "SELECT workspace_id FROM workspaces WHERE workspace_id=? LIMIT 2",
                    (expected_workspace_id,),
                ).fetchall()
            finally:
                connection.close()
        except Exception as exc:
            raise PersistentWorkspaceError(
                "持久化数据库初始化后无法只读复核；原文件已保留并拒绝继续。"
            ) from exc
        from super_brain.storage import SCHEMA_VERSION
        if (checks != ["ok"] or version != int(SCHEMA_VERSION)
                or len(marker) != 1
                or int(marker[0][0]) != self.meta_schema_version
                or str(marker[0][1]) != str(expected_workspace_id)
                or len(workspaces) != 1):
            raise PersistentWorkspaceError(
                "持久化数据库初始化后的完整性或身份核验失败；原文件已保留并拒绝继续。"
            )

    def close(self) -> None:
        lock_file, self._lock_file = self._lock_file, None
        if lock_file is None:
            return
        try:
            lock_file.seek(0)
            if self._lock_kind == "windows":
                import msvcrt
                msvcrt.locking(lock_file.fileno(), msvcrt.LK_UNLCK, 1)
            elif self._lock_kind == "posix":
                import fcntl
                fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)
        finally:
            lock_file.close()
            self._lock_kind = ""
