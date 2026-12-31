"""Bounded local file search, preview-only organization, and safe rename primitives."""

from __future__ import annotations

import ctypes
import json
import os
import re
import stat
import sqlite3
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path, PureWindowsPath
from threading import Event
from typing import Iterable, Mapping

from .authorization_lock import AuthorizationLockTimeout
from .storage import LocalStore


_HANDLE_RELEASE_UNCERTAIN = Event()


MAX_SEARCH_DEPTH = 16
MAX_SEARCH_ENTRIES = 10_000
MAX_SEARCH_RESULTS = 2_000
MAX_PAGE_SIZE = 200
PLAN_VERSION = 1
MAX_RENAME_ITEMS = 500
_REPARSE_POINT = 0x400
_WINDOWS_RESERVED = {"CON", "PRN", "AUX", "NUL"} | {
    f"COM{i}" for i in range(1, 10)
} | {f"LPT{i}" for i in range(1, 10)}
_WINDOWS_RESERVED |= {"CONIN$", "CONOUT$"}
_WINDOWS_RESERVED |= {f"COM{i}" for i in ("¹", "²", "³")}
_WINDOWS_RESERVED |= {f"LPT{i}" for i in ("¹", "²", "³")}


class FileSafetyError(ValueError):
    """A path or file state is outside the explicitly supported safety envelope."""


class FileHandleReleaseError(FileSafetyError):
    """A verified file operation could not confirm release of an owned handle."""

    def __init__(
        self,
        message: str,
        *,
        handle_value: int | None = None,
        handle_kind: str = "unknown",
        resource_state: str = "unknown",
        close_error: str | None = None,
        outstanding: tuple[dict[str, object], ...] = (),
    ) -> None:
        super().__init__(message)
        self.handle_value = handle_value
        self.handle_kind = handle_kind
        self.resource_state = resource_state
        self.close_error = close_error
        self.outstanding = outstanding


@dataclass(frozen=True)
class FileIdentity:
    device: int
    inode: int
    size: int
    modified_ns: int

    def as_dict(self) -> dict[str, int]:
        return {
            "device": self.device,
            "inode": self.inode,
            "size": self.size,
            "modified_ns": self.modified_ns,
        }

    @classmethod
    def from_mapping(cls, value: Mapping[str, object]) -> "FileIdentity":
        return cls(*(int(value[key]) for key in ("device", "inode", "size", "modified_ns")))


@dataclass(frozen=True)
class DirectoryIdentity:
    device: int
    inode: int

    def as_dict(self) -> dict[str, int]:
        return {"device": self.device, "inode": self.inode}

    @classmethod
    def from_mapping(cls, value: Mapping[str, object]) -> "DirectoryIdentity":
        return cls(int(value["device"]), int(value["inode"]))


@dataclass(frozen=True)
class FileSearchOptions:
    keyword: str = ""
    extensions: tuple[str, ...] = ()
    minimum_size: int | None = None
    maximum_size: int | None = None
    modified_after_utc: datetime | None = None
    modified_before_utc: datetime | None = None
    sort_by: str = "name"
    descending: bool = False
    page: int = 1
    page_size: int = 50


@dataclass(frozen=True)
class FileSearchHit:
    path: str
    name: str
    extension: str
    size: int
    modified_at_utc: datetime
    identity: FileIdentity | None = field(default=None, compare=False, repr=False)
    relative_parts: tuple[str, ...] = field(default=(), compare=False, repr=False)
    parent_identity_chain: tuple[DirectoryIdentity, ...] = field(default=(), compare=False, repr=False)
    attributes: int | None = field(default=None, compare=False, repr=False)


@dataclass(frozen=True)
class FileSearchReport:
    directory_id: int
    hits: tuple[FileSearchHit, ...]
    total_matches: int
    scanned_entries: int
    skipped_links: int
    errors: tuple[str, ...]
    cancelled: bool
    truncated: bool
    page: int
    page_size: int
    truncation_reason: str | None = None


@dataclass(frozen=True)
class RenameRule:
    mode: str
    value: str = ""
    replacement: str = ""
    start_number: int = 1
    width: int = 3
    keep_extension: bool = True


@dataclass(frozen=True)
class RenamePreviewItem:
    source_path: str
    destination_path: str
    source_identity: FileIdentity
    parent_identity: DirectoryIdentity
    preflight_state: str
    detail: str = ""


@dataclass(frozen=True)
class RenamePreview:
    directory_id: int
    task_id: str | None
    plan_id: str | None
    plan_version: int
    items: tuple[RenamePreviewItem, ...]
    conflicts: tuple[str, ...]


@dataclass(frozen=True)
class OrganizationSuggestion:
    source_path: str
    suggested_directory: str
    suggested_path: str
    status: str
    detail: str


@dataclass(frozen=True)
class SecureDirectoryEntry:
    """Metadata returned by a handle-bound Windows directory enumeration."""

    relative_parts: tuple[str, ...]
    name: str
    attributes: int
    reparse_tag: int
    size: int
    modified_ns: int
    identity: DirectoryIdentity
    parent_identity_chain: tuple[DirectoryIdentity, ...] = ()

    @property
    def is_directory(self) -> bool:
        return bool(self.attributes & 0x10)

    @property
    def is_reparse_point(self) -> bool:
        return bool(self.attributes & _REPARSE_POINT)


@dataclass(frozen=True)
class SecureDirectorySnapshot:
    root_state: tuple[int, int, int, int]
    entries: tuple[SecureDirectoryEntry, ...]
    scanned_entries: int
    skipped_links: int
    cancelled: bool
    truncated: bool
    truncation_reason: str | None
    errors: tuple[str, ...]
    obj_dont_reparse_fallbacks: int


@dataclass
class _OwnedHandleRecord:
    value: int
    kind: str
    state: str = "owned"
    close_error: str | None = None


class _UNICODE_STRING(ctypes.Structure):
    _fields_ = [
        ("Length", ctypes.c_ushort),
        ("MaximumLength", ctypes.c_ushort),
        ("Buffer", ctypes.c_wchar_p),
    ]


class _OBJECT_ATTRIBUTES(ctypes.Structure):
    _fields_ = [
        ("Length", ctypes.c_ulong),
        ("RootDirectory", ctypes.c_void_p),
        ("ObjectName", ctypes.POINTER(_UNICODE_STRING)),
        ("Attributes", ctypes.c_ulong),
        ("SecurityDescriptor", ctypes.c_void_p),
        ("SecurityQualityOfService", ctypes.c_void_p),
    ]


class _IO_STATUS_BLOCK(ctypes.Structure):
    _fields_ = [("Status", ctypes.c_void_p), ("Information", ctypes.c_size_t)]


class _FILE_ID_INFO(ctypes.Structure):
    _fields_ = [("VolumeSerialNumber", ctypes.c_ulonglong), ("FileId", ctypes.c_ubyte * 16)]


class _FILE_ID_DESCRIPTOR(ctypes.Structure):
    """Win32 FILE_ID_DESCRIPTOR used to reopen only a previously verified object."""

    _fields_ = [
        ("dwSize", ctypes.c_ulong),
        ("Type", ctypes.c_int),
        ("Identifier", ctypes.c_ubyte * 16),
    ]


class _FILE_ATTRIBUTE_TAG_INFO(ctypes.Structure):
    _fields_ = [("FileAttributes", ctypes.c_ulong), ("ReparseTag", ctypes.c_ulong)]


class _FILE_BASIC_INFO(ctypes.Structure):
    _fields_ = [
        ("CreationTime", ctypes.c_longlong),
        ("LastAccessTime", ctypes.c_longlong),
        ("LastWriteTime", ctypes.c_longlong),
        ("ChangeTime", ctypes.c_longlong),
        ("FileAttributes", ctypes.c_ulong),
    ]


class _FILE_STANDARD_INFO(ctypes.Structure):
    _fields_ = [
        ("AllocationSize", ctypes.c_longlong),
        ("EndOfFile", ctypes.c_longlong),
        ("NumberOfLinks", ctypes.c_ulong),
        ("DeletePending", ctypes.c_ubyte),
        ("Directory", ctypes.c_ubyte),
    ]


class _FILE_ID_EXTD_DIR_INFO(ctypes.Structure):
    _fields_ = [
        ("NextEntryOffset", ctypes.c_ulong),
        ("FileIndex", ctypes.c_ulong),
        ("CreationTime", ctypes.c_longlong),
        ("LastAccessTime", ctypes.c_longlong),
        ("LastWriteTime", ctypes.c_longlong),
        ("ChangeTime", ctypes.c_longlong),
        ("EndOfFile", ctypes.c_longlong),
        ("AllocationSize", ctypes.c_longlong),
        ("FileAttributes", ctypes.c_ulong),
        ("FileNameLength", ctypes.c_ulong),
        ("EaSize", ctypes.c_ulong),
        ("ReparsePointTag", ctypes.c_ulong),
        ("FileId", ctypes.c_ubyte * 16),
        ("FileName", ctypes.c_wchar * 1),
    ]


_FILE_NAME_OFFSET = _FILE_ID_EXTD_DIR_INFO.FileName.offset
_FILETIME_EPOCH = 116444736000000000


def _win_filetime_to_unix_ns(value: int) -> int:
    return (int(value) - _FILETIME_EPOCH) * 100


def _ntstatus_name(status: int) -> str:
    return f"NTSTATUS 0x{status & 0xFFFFFFFF:08X}"


class _WindowsSafeDirectoryRoot:
    """Own a short-lived, no-reparse handle chain to one registered directory."""

    _OBJ_CASE_INSENSITIVE = 0x40
    _OBJ_DONT_REPARSE = 0x1000
    _FILE_OPEN = 1
    _FILE_DIRECTORY_FILE = 0x1
    _FILE_NON_DIRECTORY_FILE = 0x40
    _FILE_SYNCHRONOUS_IO_NONALERT = 0x20
    _FILE_OPEN_REPARSE_POINT = 0x00200000
    _FILE_LIST_DIRECTORY = 0x1
    _FILE_READ_ATTRIBUTES = 0x80
    _FILE_READ_DATA = 0x1
    _SYNCHRONIZE = 0x00100000
    _FILE_SHARE_READ = 0x1
    _FILE_SHARE_WRITE = 0x2
    _FILE_SHARE_DELETE = 0x4
    _FILE_FLAG_BACKUP_SEMANTICS = 0x02000000
    _FILE_FLAG_OPEN_REPARSE_POINT = 0x00200000
    _FILE_INFO_BASIC = 0
    _FILE_INFO_STANDARD = 1
    _FILE_INFO_ATTRIBUTE_TAG = 9
    _FILE_INFO_ID = 18
    _FILE_INFO_ID_EXTD_DIRECTORY = 19
    _FILE_INFO_ID_EXTD_DIRECTORY_RESTART = 20
    _EXTENDED_FILE_ID_TYPE = 2
    _STATUS_INVALID_PARAMETER = 0xC000000D
    _ERROR_NO_MORE_FILES = {18, 38}

    def __init__(self, root_path: str | Path, expected_identity: DirectoryIdentity) -> None:
        if not isinstance(expected_identity, DirectoryIdentity):
            raise FileSafetyError("缺少可信的已登记目录身份；已拒绝目录访问")
        self.path = Path(root_path)
        self.expected_identity = expected_identity
        self.handles: list[int] = []
        self._owned_handles: list[_OwnedHandleRecord] = []
        self._active_handles: dict[int, _OwnedHandleRecord] = {}
        self.root_handle: int | None = None
        self.volume_root_handle: int | None = None
        self.obj_dont_reparse_fallbacks = 0
        self._kernel32 = None
        self._get_info = None
        self._nt_create_file = None
        self._rtl_status_to_dos = None
        self._close_handle = None

    @staticmethod
    def _raise_if_process_handle_state_unknown() -> None:
        if _HANDLE_RELEASE_UNCERTAIN.is_set():
            raise FileHandleReleaseError(
                "本进程已有安全文件句柄释放状态未知；已停止新的安全文件访问。"
                "请保存工作、退出应用并重新启动后再试。",
                resource_state="unknown",
                close_error="进程级 fail-closed 状态；不会重复关闭未知句柄",
            )

    def __enter__(self) -> "_WindowsSafeDirectoryRoot":
        self._raise_if_process_handle_state_unknown()
        if os.name != "nt":
            raise FileSafetyError("此文件系统尚无经验证的句柄安全枚举实现；已拒绝访问")
        try:
            _reject_network_path(str(self.path))
            windows_path = PureWindowsPath(str(self.path))
            if (not windows_path.is_absolute() or not windows_path.drive
                    or windows_path.drive.startswith("\\\\")
                    or windows_path.drive.startswith("\\\\?\\")
                    or ".." in windows_path.parts):
                raise FileSafetyError("仅支持绝对本地卷路径且禁止路径跳转")
            if any(not self._valid_component(part) for part in windows_path.parts[1:]):
                raise FileSafetyError("目录路径包含不支持的路径组件")
            self._load_apis()
            volume_root = windows_path.drive + "\\"
            drive_type = int(self._kernel32.GetDriveTypeW(volume_root))
            if drive_type not in {2, 3}:  # DRIVE_REMOVABLE / DRIVE_FIXED
                raise FileSafetyError("仅支持可验证的本地固定或可移动卷；已拒绝目录访问")
            handle = self._kernel32.CreateFileW(
                volume_root,
                self._FILE_LIST_DIRECTORY | self._FILE_READ_ATTRIBUTES | self._SYNCHRONIZE,
                self._FILE_SHARE_READ | self._FILE_SHARE_WRITE | self._FILE_SHARE_DELETE,
                None, 3,
                self._FILE_FLAG_BACKUP_SEMANTICS | self._FILE_FLAG_OPEN_REPARSE_POINT,
                None,
            )
            invalid = ctypes.c_void_p(-1).value
            if handle == invalid or not handle:
                raise ctypes.WinError(ctypes.get_last_error())
            self.handles.append(int(handle))
            self._track_handle(int(handle), "volume-root")
            self.volume_root_handle = int(handle)
            self._verify_volume_root_handle(int(handle), volume_root)
            self._check_directory_handle(int(handle), expected=None)
            current = int(handle)
            for component in windows_path.parts[1:]:
                current = self._open_component(current, component, directory=True)
                self._active_handles[current].kind = "root-path-component"
                self.handles.append(current)
            actual = self.identity(current)
            if actual != self.expected_identity:
                raise FileSafetyError("安全打开的目录身份与获准登记身份不一致")
            self.root_handle = current
            return self
        except BaseException as exc:
            try:
                self._release_owned_handles()
            except FileHandleReleaseError as release_error:
                self.handles.clear()
                raise release_error from exc
            self.handles.clear()
            raise

    def __exit__(self, exc_type, exc, tb) -> bool:
        release_error: FileHandleReleaseError | None = None
        try:
            self._release_owned_handles()
        except FileHandleReleaseError as error:
            release_error = error
        self.handles.clear()
        self.root_handle = None
        if release_error is None and _HANDLE_RELEASE_UNCERTAIN.is_set():
            release_error = FileHandleReleaseError(
                "本进程安全文件访问已停止；其他操作的句柄释放状态未知。",
                resource_state="unknown",
                close_error="进程级 fail-closed 状态；拒绝发布本次操作结果",
            )
        if release_error is not None:
            if exc is not None and hasattr(exc, "add_note"):
                exc.add_note(f"安全目录句柄释放失败：{release_error}")
            if exc is not None:
                raise release_error from exc
            raise release_error
        return False

    def _track_handle(self, value: int, kind: str) -> _OwnedHandleRecord:
        record = _OwnedHandleRecord(int(value), kind)
        self._owned_handles.append(record)
        self._active_handles[int(value)] = record
        return record

    @staticmethod
    def _record_dict(record: _OwnedHandleRecord) -> dict[str, object]:
        return {
            "handle_value": record.value,
            "kind": record.kind,
            "state": record.state,
            "close_error": record.close_error,
        }

    def _close_record_once(self, record: _OwnedHandleRecord) -> None:
        if record.state != "owned":
            raise FileHandleReleaseError(
                f"拒绝重复关闭状态为 {record.state} 的 {record.kind} 句柄",
                handle_value=record.value,
                handle_kind=record.kind,
                resource_state=record.state,
                close_error=record.close_error,
                outstanding=(self._record_dict(record),),
            )
        try:
            closed = bool(self._close_handle(ctypes.c_void_p(record.value)))
        except BaseException as exc:
            _HANDLE_RELEASE_UNCERTAIN.set()
            record.state = "unknown"
            record.close_error = f"{type(exc).__name__}: {exc}"
            self._active_handles.pop(record.value, None)
            raise FileHandleReleaseError(
                f"{record.kind} 句柄关闭结果未知：{record.close_error}",
                handle_value=record.value,
                handle_kind=record.kind,
                resource_state="unknown",
                close_error=record.close_error,
                outstanding=(self._record_dict(record),),
            ) from exc
        if not closed:
            _HANDLE_RELEASE_UNCERTAIN.set()
            close_error = ctypes.WinError(ctypes.get_last_error())
            record.state = "unknown"
            record.close_error = f"{type(close_error).__name__}: {close_error}"
            self._active_handles.pop(record.value, None)
            raise FileHandleReleaseError(
                f"{record.kind} 句柄关闭结果未知：{record.close_error}",
                handle_value=record.value,
                handle_kind=record.kind,
                resource_state="unknown",
                close_error=record.close_error,
                outstanding=(self._record_dict(record),),
            ) from close_error
        record.state = "released"
        self._active_handles.pop(record.value, None)

    def _release_owned_handles(self) -> None:
        failures: list[dict[str, object]] = []
        for record in reversed(self._owned_handles):
            if record.state != "owned":
                continue
            try:
                self._close_record_once(record)
            except FileHandleReleaseError:
                failures.append(self._record_dict(record))
        outstanding = tuple(
            self._record_dict(record)
            for record in self._owned_handles
            if record.state == "unknown"
        )
        if failures or outstanding:
            details = outstanding or tuple(failures)
            raise FileHandleReleaseError(
                "一个或多个安全文件句柄未能确认释放；拒绝发布操作结果",
                handle_kind="multiple" if len(details) != 1 else str(details[0]["kind"]),
                resource_state="unknown",
                close_error="; ".join(str(item.get("close_error")) for item in details),
                outstanding=details,
            )

    @staticmethod
    def _valid_component(value: str) -> bool:
        return bool(value) and value not in {".", ".."} and not any(
            char in value for char in ("\\", "/", ":", "\0")
        )

    def _load_apis(self) -> None:
        if self._kernel32 is not None:
            return
        self._kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self._kernel32.GetDriveTypeW.argtypes = (ctypes.c_wchar_p,)
        self._kernel32.GetDriveTypeW.restype = ctypes.c_uint
        self._kernel32.GetVolumeNameForVolumeMountPointW.argtypes = (
            ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_ulong,
        )
        self._kernel32.GetVolumeNameForVolumeMountPointW.restype = ctypes.c_int
        self._kernel32.GetFinalPathNameByHandleW.argtypes = (
            ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_ulong, ctypes.c_ulong,
        )
        self._kernel32.GetFinalPathNameByHandleW.restype = ctypes.c_ulong
        self._close_handle = self._kernel32.CloseHandle
        self._close_handle.argtypes = (ctypes.c_void_p,)
        self._close_handle.restype = ctypes.c_int
        self._get_info = self._kernel32.GetFileInformationByHandleEx
        self._get_info.argtypes = (ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_ulong)
        self._get_info.restype = ctypes.c_int
        try:
            self._open_file_by_id = self._kernel32.OpenFileById
        except AttributeError:
            # Directory metadata search must not depend on this body-read-only
            # API being present. The body path below fails closed when absent.
            self._open_file_by_id = None
        if self._open_file_by_id is not None:
            self._open_file_by_id.argtypes = (
                ctypes.c_void_p, ctypes.POINTER(_FILE_ID_DESCRIPTOR), ctypes.c_ulong,
                ctypes.c_ulong, ctypes.c_void_p, ctypes.c_ulong,
            )
            self._open_file_by_id.restype = ctypes.c_void_p
        ntdll = ctypes.WinDLL("ntdll")
        self._nt_create_file = ntdll.NtCreateFile
        self._nt_create_file.argtypes = (
            ctypes.POINTER(ctypes.c_void_p), ctypes.c_ulong,
            ctypes.POINTER(_OBJECT_ATTRIBUTES), ctypes.POINTER(_IO_STATUS_BLOCK),
            ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong,
            ctypes.c_ulong, ctypes.c_void_p, ctypes.c_ulong,
        )
        self._nt_create_file.restype = ctypes.c_long
        self._rtl_status_to_dos = ntdll.RtlNtStatusToDosError
        self._rtl_status_to_dos.argtypes = (ctypes.c_long,)
        self._rtl_status_to_dos.restype = ctypes.c_ulong

    def _verify_volume_root_handle(self, handle: int, volume_root: str) -> None:
        volume_name = ctypes.create_unicode_buffer(32768)
        if not self._kernel32.GetVolumeNameForVolumeMountPointW(
            volume_root, volume_name, len(volume_name),
        ):
            raise ctypes.WinError(ctypes.get_last_error())
        final_name = ctypes.create_unicode_buffer(32768)
        length = int(self._kernel32.GetFinalPathNameByHandleW(
            ctypes.c_void_p(handle), final_name, len(final_name), 0x1,
        ))
        if not length:
            raise ctypes.WinError(ctypes.get_last_error())
        if length >= len(final_name):
            raise FileSafetyError("卷根句柄最终路径超出验证缓冲区；已拒绝目录访问")
        expected_root = volume_name.value.rstrip("\\").casefold()
        actual_root = final_name.value.rstrip("\\").casefold()
        if not expected_root or actual_root != expected_root:
            raise FileSafetyError("起始句柄不是已验证的本地卷根；已拒绝目录访问")

    def _native_open(
        self, parent: int, name: str, directory: bool, no_reparse_flag: bool,
        *, read_file_data: bool = False, share_mode: int | None = None,
    ) -> tuple[int | None, int]:
        encoded = name.encode("utf-16-le", "surrogatepass")
        if len(encoded) > 0xFFFC:
            raise FileSafetyError("路径组件过长")
        buffer = ctypes.create_unicode_buffer(name)
        unicode_name = _UNICODE_STRING(
            len(encoded), len(encoded), ctypes.cast(buffer, ctypes.c_wchar_p),
        )
        attributes = self._OBJ_CASE_INSENSITIVE | (
            self._OBJ_DONT_REPARSE if no_reparse_flag else 0
        )
        object_attributes = _OBJECT_ATTRIBUTES(
            ctypes.sizeof(_OBJECT_ATTRIBUTES), ctypes.c_void_p(parent),
            ctypes.pointer(unicode_name), attributes, None, None,
        )
        io_status = _IO_STATUS_BLOCK()
        result = ctypes.c_void_p()
        options = self._FILE_DIRECTORY_FILE if directory else self._FILE_NON_DIRECTORY_FILE
        options |= self._FILE_SYNCHRONOUS_IO_NONALERT | self._FILE_OPEN_REPARSE_POINT
        desired_access = self._FILE_READ_ATTRIBUTES | self._SYNCHRONIZE
        if directory:
            desired_access |= self._FILE_LIST_DIRECTORY
        elif read_file_data:
            desired_access |= 0x0001  # FILE_READ_DATA; never write/create/delete.
        status = int(self._nt_create_file(
            ctypes.byref(result),
            desired_access,
            ctypes.byref(object_attributes), ctypes.byref(io_status), None, 0,
            self._FILE_SHARE_READ | self._FILE_SHARE_WRITE if share_mode is None else share_mode,
            self._FILE_OPEN, options, None, 0,
        ))
        return (int(result.value) if status >= 0 and result.value else None, status)

    def _open_component(
        self, parent: int, name: str, *, directory: bool,
        read_file_data: bool = False, share_mode: int | None = None,
    ) -> int:
        self._raise_if_process_handle_state_unknown()
        if not self._valid_component(name):
            raise FileSafetyError("仅允许逐个打开合法路径组件")
        handle, status = self._native_open(
            parent, name, directory, True,
            read_file_data=read_file_data, share_mode=share_mode,
        )
        if handle is None and (status & 0xFFFFFFFF) == self._STATUS_INVALID_PARAMETER:
            # Use the compatibility path only when the otherwise identical
            # relative open succeeds without OBJ_DONT_REPARSE.
            handle, fallback_status = self._native_open(
                parent, name, directory, False,
                read_file_data=read_file_data, share_mode=share_mode,
            )
            if handle is None:
                self._raise_ntstatus(fallback_status, "打开目录组件")
            self.obj_dont_reparse_fallbacks += 1
        elif handle is None:
            self._raise_ntstatus(status, "打开目录组件")
        self._track_handle(
            handle,
            "directory" if directory else ("file-read" if read_file_data else "file-metadata"),
        )
        try:
            if directory:
                self._check_directory_handle(handle, expected=None)
            else:
                self._check_non_directory_handle(handle)
            return handle
        except BaseException as error:
            try:
                self.close_handle(handle)
            except FileHandleReleaseError as close_error:
                if hasattr(error, "add_note"):
                    error.add_note(f"打开组件校验失败后的句柄释放异常：{close_error}")
                raise close_error from error
            raise

    def _raise_ntstatus(self, status: int, operation: str) -> None:
        dos_error = int(self._rtl_status_to_dos(status))
        detail = ctypes.FormatError(dos_error).strip() if dos_error else "未知系统错误"
        raise FileSafetyError(f"{operation}失败（{_ntstatus_name(status)}）：{detail}")

    def _query(self, handle: int, information_class: int, result: ctypes.Structure) -> ctypes.Structure:
        if not self._get_info(handle, information_class, ctypes.byref(result), ctypes.sizeof(result)):
            raise ctypes.WinError(ctypes.get_last_error())
        return result

    def identity(self, handle: int) -> DirectoryIdentity:
        info = self._query(handle, self._FILE_INFO_ID, _FILE_ID_INFO())
        return DirectoryIdentity(
            int(info.VolumeSerialNumber), int.from_bytes(bytes(info.FileId), "little", signed=False),
        )

    def _attributes(self, handle: int) -> _FILE_ATTRIBUTE_TAG_INFO:
        return self._query(handle, self._FILE_INFO_ATTRIBUTE_TAG, _FILE_ATTRIBUTE_TAG_INFO())

    def _check_directory_handle(self, handle: int, expected: DirectoryIdentity | None) -> None:
        info = self._attributes(handle)
        if not info.FileAttributes & 0x10 or info.FileAttributes & _REPARSE_POINT:
            raise FileSafetyError("句柄对象不是普通目录或属于重解析点")
        if expected is not None and self.identity(handle) != expected:
            raise FileSafetyError("目录项与相对打开后的句柄身份不一致")

    def _check_non_directory_handle(self, handle: int) -> None:
        info = self._attributes(handle)
        if info.FileAttributes & (0x10 | _REPARSE_POINT):
            raise FileSafetyError("文件项是目录或重解析点")

    def _open_verified_file_data_by_id(self, expected: DirectoryIdentity) -> int:
        """Obtain FILE_READ_DATA only by a full identity verified on a held handle.

        The parent chain and metadata-only file handle stay open throughout the
        read. The metadata handle is opened without write/delete sharing, so a
        replacement cannot take its name while OpenFileById resolves the 128-bit
        identity. Unsupported filesystems and API failures fail closed; there is
        no string-path fallback.
        """
        self._raise_if_process_handle_state_unknown()
        if self.volume_root_handle is None:
            raise FileSafetyError("缺少已验证的本地卷句柄；拒绝取得正文读取权限")
        if self._open_file_by_id is None:
            raise FileSafetyError("系统不支持按完整文件身份打开；拒绝取得正文读取权限")
        if self.identity(self.volume_root_handle).device != expected.device:
            raise FileSafetyError("文件身份不属于已验证的本地卷；拒绝取得正文读取权限")
        identifier = int(expected.inode)
        if identifier < 0 or identifier >= 1 << 128:
            raise FileSafetyError("文件身份超出完整128位范围；拒绝取得正文读取权限")
        descriptor = _FILE_ID_DESCRIPTOR()
        descriptor.dwSize = ctypes.sizeof(_FILE_ID_DESCRIPTOR)
        descriptor.Type = self._EXTENDED_FILE_ID_TYPE
        for index, value in enumerate(identifier.to_bytes(16, "little", signed=False)):
            descriptor.Identifier[index] = value
        handle = self._open_file_by_id(
            ctypes.c_void_p(self.volume_root_handle), ctypes.byref(descriptor),
            self._FILE_READ_DATA | self._FILE_READ_ATTRIBUTES | self._SYNCHRONIZE,
            self._FILE_SHARE_READ, None, self._FILE_FLAG_OPEN_REPARSE_POINT,
        )
        invalid = ctypes.c_void_p(-1).value
        if handle is None or int(handle) == invalid:
            error = ctypes.WinError(ctypes.get_last_error())
            raise FileSafetyError(
                f"无法按已核验的完整文件身份取得正文读取权限；已拒绝读取：{error}"
            ) from error
        value = int(handle)
        self._track_handle(value, "file-read")
        try:
            self._check_non_directory_handle(value)
            if self.identity(value) != expected:
                raise FileSafetyError("按文件身份打开后的句柄不匹配；正文未读取")
            return value
        except BaseException as error:
            try:
                self.close_handle(value)
            except FileHandleReleaseError as close_error:
                if hasattr(error, "add_note"):
                    error.add_note(f"文件身份打开失败后的句柄释放异常：{close_error}")
                raise close_error from error
            raise

    def open_child_directory(self, parent: int, name: str, expected: DirectoryIdentity) -> int:
        handle = self._open_component(parent, name, directory=True)
        self._active_handles[handle].kind = "recursive-directory"
        try:
            if self.identity(handle) != expected:
                raise FileSafetyError("子目录在枚举与相对打开之间发生身份变化")
            return handle
        except BaseException as error:
            try:
                self.close_handle(handle)
            except FileHandleReleaseError as close_error:
                if hasattr(error, "add_note"):
                    error.add_note(f"子目录身份不匹配后的句柄释放异常：{close_error}")
                raise close_error from error
            raise

    def open_direct_file(self, name: str, expected: FileIdentity | None = None) -> FileIdentity:
        if self.root_handle is None:
            raise FileSafetyError("授权目录句柄未打开")
        handle = self._open_component(self.root_handle, name, directory=False)
        error: BaseException | None = None
        try:
            identity = self.identity(handle)
            standard = self._query(handle, self._FILE_INFO_STANDARD, _FILE_STANDARD_INFO())
            basic = self._query(handle, self._FILE_INFO_BASIC, _FILE_BASIC_INFO())
            if standard.DeletePending or standard.NumberOfLinks != 1:
                raise FileSafetyError("文件正在删除或具有多个硬链接名称")
            actual = FileIdentity(
                identity.device, identity.inode, int(standard.EndOfFile),
                _win_filetime_to_unix_ns(basic.LastWriteTime),
            )
            if expected is not None and actual != expected:
                raise FileSafetyError("文件在选择后或预览期间发生身份或元数据变化")
            return actual
        except BaseException as exc:
            error = exc
            raise
        finally:
            record = self._active_handles.get(handle)
            if record is None:
                raise FileHandleReleaseError(
                    "文件身份句柄所有权记录缺失；拒绝假定其已释放",
                    handle_value=handle,
                    handle_kind="file-metadata",
                    resource_state="unknown",
                ) from error
            try:
                self._close_record_once(record)
            except FileHandleReleaseError as close_error:
                if error is not None and hasattr(error, "add_note"):
                    error.add_note(f"文件身份句柄释放失败：{close_error}")
                if error is not None:
                    raise close_error from error
                raise close_error

    def read_relative_file(
        self,
        relative_parts: tuple[str, ...],
        parent_identity_chain: tuple[DirectoryIdentity, ...],
        expected: FileIdentity,
        *,
        max_bytes: int,
    ) -> bytes:
        """Read one file through the verified root-relative handle chain."""
        if self.root_handle is None or not relative_parts:
            raise FileSafetyError("缺少已验证的授权目录或相对文件身份")
        if len(parent_identity_chain) != len(relative_parts):
            raise FileSafetyError("缺少完整的逐级父目录身份链；已拒绝正文读取")
        if parent_identity_chain[0] != self.expected_identity:
            raise FileSafetyError("搜索结果的根目录身份与当前授权不一致")
        current = self.root_handle
        for index, component in enumerate(relative_parts[:-1], start=1):
            if not self._valid_component(component):
                raise FileSafetyError("相对路径包含非法目录组件")
            current = self.open_child_directory(
                current, component, parent_identity_chain[index],
            )
        final_name = relative_parts[-1]
        if not self._valid_component(final_name):
            raise FileSafetyError("相对路径包含非法文件组件")
        # Validate the leaf using a metadata-only handle first. It is held with
        # no write/delete sharing so the name cannot be replaced while the
        # exact verified 128-bit identity is reopened for data access.
        metadata_handle = self._open_component(
            current, final_name, directory=False, read_file_data=False,
            share_mode=self._FILE_SHARE_READ,
        )
        metadata_attributes = self._attributes(metadata_handle)
        metadata_standard = self._query(
            metadata_handle, self._FILE_INFO_STANDARD, _FILE_STANDARD_INFO(),
        )
        metadata_basic = self._query(
            metadata_handle, self._FILE_INFO_BASIC, _FILE_BASIC_INFO(),
        )
        metadata_identity = self.identity(metadata_handle)
        verified = FileIdentity(
            metadata_identity.device, metadata_identity.inode,
            int(metadata_standard.EndOfFile),
            _win_filetime_to_unix_ns(metadata_basic.LastWriteTime),
        )
        if (metadata_attributes.FileAttributes & _REPARSE_POINT
                or metadata_standard.Directory or metadata_standard.DeletePending
                or metadata_standard.NumberOfLinks != 1 or verified != expected):
            raise FileSafetyError("文件身份、类型或授权路径已变化；正文读取权限未取得")
        if int(metadata_standard.EndOfFile) > max_bytes:
            raise FileSafetyError("文本文件超过索引大小限制；正文读取权限未取得")

        # ReOpenFile is intentionally avoided because its documented source
        # handle is CreateFile-created; this handle came from root-relative
        # NtCreateFile. OpenFileById uses only the verified full identity and
        # failure never falls back to a path string.
        handle = self._open_verified_file_data_by_id(metadata_identity)
        attributes = self._attributes(handle)
        standard = self._query(handle, self._FILE_INFO_STANDARD, _FILE_STANDARD_INFO())
        basic = self._query(handle, self._FILE_INFO_BASIC, _FILE_BASIC_INFO())
        opened_identity = self.identity(handle)
        actual = FileIdentity(
            opened_identity.device, opened_identity.inode,
            int(standard.EndOfFile), _win_filetime_to_unix_ns(basic.LastWriteTime),
        )
        if (attributes.FileAttributes & _REPARSE_POINT or standard.Directory
                or standard.DeletePending or standard.NumberOfLinks != 1
                or opened_identity != metadata_identity or actual != verified):
            raise FileSafetyError("正文句柄与已核验元数据对象不一致；正文未读取")
        if int(standard.EndOfFile) > max_bytes:
            raise FileSafetyError("文本文件超过索引大小限制；正文未读取")

        read_file = self._kernel32.ReadFile
        read_file.argtypes = (
            ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong,
            ctypes.POINTER(ctypes.c_ulong), ctypes.c_void_p,
        )
        read_file.restype = ctypes.c_int
        output = bytearray()
        while len(output) <= max_bytes:
            self._raise_if_process_handle_state_unknown()
            chunk = ctypes.create_string_buffer(min(64 * 1024, max_bytes + 1 - len(output)))
            received = ctypes.c_ulong(0)
            if not read_file(
                ctypes.c_void_p(handle), ctypes.cast(chunk, ctypes.c_void_p),
                ctypes.sizeof(chunk), ctypes.byref(received), None,
            ):
                raise ctypes.WinError(ctypes.get_last_error())
            if received.value == 0:
                break
            output.extend(ctypes.string_at(ctypes.addressof(chunk), received.value))
            if len(output) > max_bytes:
                raise FileSafetyError("文本文件超过索引大小限制")
        self._raise_if_process_handle_state_unknown()

        after_standard = self._query(handle, self._FILE_INFO_STANDARD, _FILE_STANDARD_INFO())
        after_basic = self._query(handle, self._FILE_INFO_BASIC, _FILE_BASIC_INFO())
        after_identity = self.identity(handle)
        after = FileIdentity(
            after_identity.device, after_identity.inode,
            int(after_standard.EndOfFile), _win_filetime_to_unix_ns(after_basic.LastWriteTime),
        )
        if after != expected or len(output) != expected.size:
            raise FileSafetyError("文件在同一只读句柄读取期间发生变化")
        return bytes(output)

    def _basic_state(self, handle: int) -> tuple[int, int, int, int]:
        identity = self.identity(handle)
        basic = self._query(handle, self._FILE_INFO_BASIC, _FILE_BASIC_INFO())
        return (
            identity.device, identity.inode,
            _win_filetime_to_unix_ns(basic.LastWriteTime),
            _win_filetime_to_unix_ns(basic.ChangeTime),
        )

    def _read_directory_batch(self, handle: int, restart: bool) -> tuple[tuple[SecureDirectoryEntry, ...], bool]:
        self._raise_if_process_handle_state_unknown()
        buffer = ctypes.create_string_buffer(64 * 1024)
        info_class = self._FILE_INFO_ID_EXTD_DIRECTORY_RESTART if restart else self._FILE_INFO_ID_EXTD_DIRECTORY
        if not self._get_info(handle, info_class, ctypes.byref(buffer), ctypes.sizeof(buffer)):
            error = ctypes.get_last_error()
            if error in self._ERROR_NO_MORE_FILES:
                return (), True
            raise ctypes.WinError(error)
        entries: list[SecureDirectoryEntry] = []
        offset = 0
        size = ctypes.sizeof(buffer)
        while True:
            if offset + _FILE_NAME_OFFSET > size:
                raise FileSafetyError("目录枚举缓冲区结构越界")
            info = _FILE_ID_EXTD_DIR_INFO.from_buffer_copy(buffer, offset)
            name_length = int(info.FileNameLength)
            next_offset = int(info.NextEntryOffset)
            end = offset + _FILE_NAME_OFFSET + name_length
            if name_length % 2 or end > size:
                raise FileSafetyError("目录项名称长度无效")
            raw_name = ctypes.string_at(ctypes.addressof(buffer) + offset + _FILE_NAME_OFFSET, name_length)
            name = raw_name.decode("utf-16-le", "surrogatepass")
            if name not in {".", ".."}:
                entry_id = DirectoryIdentity(
                    self.expected_identity.device,
                    int.from_bytes(bytes(info.FileId), "little", signed=False),
                )
                entries.append(SecureDirectoryEntry(
                    (), name, int(info.FileAttributes), int(info.ReparsePointTag),
                    max(0, int(info.EndOfFile)), _win_filetime_to_unix_ns(info.LastWriteTime), entry_id,
                ))
            if next_offset == 0:
                break
            minimum = _FILE_NAME_OFFSET + name_length
            if next_offset < minimum or next_offset % 8 or offset + next_offset > size:
                raise FileSafetyError("目录枚举 NextEntryOffset 无效")
            offset += next_offset
        return tuple(entries), False

    def enumerate_handle(self, handle: int) -> tuple[SecureDirectoryEntry, ...]:
        rows: list[SecureDirectoryEntry] = []
        batch, done = self._read_directory_batch(handle, True)
        rows.extend(batch)
        while not done:
            batch, done = self._read_directory_batch(handle, False)
            rows.extend(batch)
        return tuple(rows)

    def close_handle(self, handle: int) -> None:
        record = self._active_handles.get(int(handle))
        if record is None:
            previous = next(
                (item for item in reversed(self._owned_handles) if item.value == int(handle)),
                None,
            )
            prior_state = previous.state if previous is not None else "unknown"
            raise FileHandleReleaseError(
                f"句柄没有活动所有权记录（最近状态：{prior_state}）；没有再次调用 CloseHandle",
                handle_value=int(handle),
                handle_kind=previous.kind if previous is not None else "unknown",
                resource_state=prior_state,
                close_error=previous.close_error if previous is not None else None,
                outstanding=(self._record_dict(previous),) if previous is not None else (),
            )
        self._close_record_once(record)


def _is_cloud_sync_directory_lexical(root: Path, relative_parts: tuple[str, ...]) -> bool:
    names = {part.casefold() for part in (*root.parts, *relative_parts)}
    if names & {"onedrive", "dropbox", "googledrive", "google drive", "iclouddrive", "icloud drive", "my drive"}:
        return True
    if any(name.startswith("onedrive - ") for name in names):
        return True
    candidate = os.path.normcase(os.path.abspath(os.fspath(root.joinpath(*relative_parts))))
    for raw_root in (
        os.environ.get("OneDrive"), os.environ.get("OneDriveCommercial"),
        os.environ.get("OneDriveConsumer"), os.environ.get("Dropbox"),
        os.environ.get("GoogleDrive"), os.environ.get("iCloudDrive"),
    ):
        if not raw_root:
            continue
        try:
            normalized = os.path.normcase(os.path.abspath(raw_root))
            if os.path.commonpath((normalized, candidate)) == normalized:
                return True
        except (OSError, ValueError):
            continue
    return False


def secure_directory_snapshot(
    root_path: str | Path,
    expected_identity: DirectoryIdentity,
    *,
    max_depth: int = 0,
    max_entries: int = 100_000,
    cancel_event: Event | None = None,
    skip_cloud_sync: bool = False,
) -> SecureDirectorySnapshot:
    """Enumerate directory metadata through identity-checked, held Windows handles.

    No file data is opened. Active ancestor handles omit FILE_SHARE_DELETE so
    directories cannot be moved out of the authorized tree during enumeration.
    Sharing conflicts fail closed instead of retrying with weaker sharing.
    """
    if max_depth < 0 or max_entries < 1:
        raise ValueError("invalid secure enumeration bounds")
    if os.name != "nt":
        raise FileSafetyError("当前平台没有经验证的句柄安全枚举实现")
    entries: list[SecureDirectoryEntry] = []
    errors: list[str] = []
    scanned = skipped_links = 0
    cancelled = truncated = False
    truncation_reason: str | None = None
    stop = False
    root = Path(root_path)
    with _WindowsSafeDirectoryRoot(root, expected_identity) as access:
        assert access.root_handle is not None
        root_state = access._basic_state(access.root_handle)
        root_identity = access.identity(access.root_handle)

        def walk(
            handle: int, relative: tuple[str, ...], depth: int,
            parent_identity_chain: tuple[DirectoryIdentity, ...],
        ) -> None:
            nonlocal scanned, skipped_links, cancelled, truncated, truncation_reason, stop
            if stop:
                return
            before = access._basic_state(handle)
            try:
                rows = access.enumerate_handle(handle)
            except FileHandleReleaseError:
                raise
            except (OSError, FileSafetyError) as exc:
                if not relative:
                    raise
                errors.append(f"{root.joinpath(*relative)}: {exc}")
                return
            for row in rows:
                if cancel_event is not None and cancel_event.is_set():
                    cancelled = stop = True
                    return
                scanned += 1
                if scanned > max_entries:
                    truncated = stop = True
                    truncation_reason = "entry_limit"
                    return
                parts = relative + (row.name,)
                entry = SecureDirectoryEntry(
                    parts, row.name, row.attributes, row.reparse_tag, row.size,
                    row.modified_ns, row.identity, parent_identity_chain,
                )
                entries.append(entry)
                if entry.is_reparse_point:
                    skipped_links += 1
                    continue
                if not entry.is_directory or depth >= max_depth:
                    continue
                child_path = root.joinpath(*parts)
                if skip_cloud_sync and _is_cloud_sync_directory_lexical(root, parts):
                    continue
                child_handle: int | None = None
                try:
                    child_handle = access.open_child_directory(handle, row.name, row.identity)
                    walk(
                        child_handle, parts, depth + 1,
                        parent_identity_chain + (row.identity,),
                    )
                except FileHandleReleaseError:
                    raise
                except (OSError, FileSafetyError) as exc:
                    errors.append(f"{child_path}: {exc}")
                finally:
                    if child_handle is not None:
                        access.close_handle(child_handle)
            after = access._basic_state(handle)
            if after != before:
                errors.append(f"{root.joinpath(*relative)}: directory metadata changed during enumeration")

        walk(access.root_handle, (), 0, (root_identity,))
        final_state = access._basic_state(access.root_handle)
        if final_state != root_state:
            errors.append("authorized root directory changed during enumeration")
        fallback_count = access.obj_dont_reparse_fallbacks
    return SecureDirectorySnapshot(
        root_state, tuple(entries), scanned, skipped_links, cancelled, truncated,
        truncation_reason, tuple(errors), fallback_count,
    )


def secure_direct_file_identity(
    root_path: str | Path,
    expected_root_identity: DirectoryIdentity,
    name: str,
    *,
    expected_file_identity: FileIdentity | None = None,
) -> FileIdentity:
    """Open one direct child relative to the authorized directory handle, metadata only."""
    if not _WindowsSafeDirectoryRoot._valid_component(name):
        raise FileSafetyError("仅允许当前授权目录中的单一文件名")
    with _WindowsSafeDirectoryRoot(root_path, expected_root_identity) as access:
        return access.open_direct_file(name, expected_file_identity)


def secure_directory_identity(
    root_path: str | Path,
    expected_identity: DirectoryIdentity,
) -> DirectoryIdentity:
    """Confirm a registered Windows directory identity without path-following stat calls."""
    if os.name != "nt":
        actual = directory_identity(root_path)
        if actual != expected_identity:
            raise FileSafetyError("目录身份与登记值不一致")
        return actual
    with _WindowsSafeDirectoryRoot(root_path, expected_identity) as access:
        if access.root_handle is None:
            raise FileSafetyError("授权目录句柄未建立")
        return access.identity(access.root_handle)


def secure_read_file_by_identity(
    root_path: str | Path,
    expected_root_identity: DirectoryIdentity,
    relative_parts: tuple[str, ...],
    parent_identity_chain: tuple[DirectoryIdentity, ...],
    expected_file_identity: FileIdentity,
    *,
    max_bytes: int,
) -> bytes:
    """Read a bounded file from an authorized root using one verified handle chain."""
    if max_bytes < 0:
        raise ValueError("文件读取上限不能为负数")
    with _WindowsSafeDirectoryRoot(root_path, expected_root_identity) as access:
        return access.read_relative_file(
            tuple(relative_parts), tuple(parent_identity_chain),
            expected_file_identity, max_bytes=max_bytes,
        )


def _is_reparse_stat(result: os.stat_result) -> bool:
    attributes = getattr(result, "st_file_attributes", 0)
    return stat.S_ISLNK(result.st_mode) or bool(attributes & _REPARSE_POINT)


def _is_cloud_placeholder_stat(result: os.stat_result) -> bool:
    if os.name != "nt":
        return False
    attributes = int(getattr(result, "st_file_attributes", 0))
    # FILE_ATTRIBUTE_OFFLINE, RECALL_ON_OPEN and RECALL_ON_DATA_ACCESS.
    return bool(attributes & (0x1000 | 0x40000 | 0x400000))


def _reject_network_path(raw_path: str) -> None:
    if raw_path.startswith(("\\\\", "//")):
        raise FileSafetyError("不支持 UNC 或网络共享路径")
    windows = PureWindowsPath(raw_path)
    if windows.anchor.startswith("\\\\"):
        raise FileSafetyError("不支持 UNC 或网络共享路径")
    if os.name == "nt" and windows.drive:
        try:
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel32.GetDriveTypeW.argtypes = (ctypes.c_wchar_p,)
            kernel32.GetDriveTypeW.restype = ctypes.c_uint
            drive_root = windows.drive + "\\"
            if kernel32.GetDriveTypeW(drive_root) == 4:  # DRIVE_REMOTE
                raise FileSafetyError("不支持映射网络驱动器")
        except AttributeError:
            raise FileSafetyError("无法确认驱动器类型，已拒绝使用该路径")


def _path_components(path: Path) -> Iterable[Path]:
    anchor = Path(path.anchor)
    current = anchor
    yield current
    for part in path.parts[1:]:
        current = current / part
        yield current


def _assert_no_reparse_components(path: Path, *, include_missing_leaf: bool = False) -> None:
    for index, component in enumerate(_path_components(path)):
        try:
            result = component.lstat()
        except FileNotFoundError:
            if include_missing_leaf and index == len(path.parts) - 1:
                return
            raise FileSafetyError(f"路径组件不存在：{component}")
        except OSError as exc:
            raise FileSafetyError(f"无法检查路径组件 {component}：{exc}") from exc
        if _is_reparse_stat(result):
            raise FileSafetyError(f"不支持符号链接或重解析路径：{component}")


def _windows_long_path(path: Path) -> Path:
    """Expand 8.3 names for comparisons; callers still reject every reparse component."""
    raw = os.path.abspath(os.fspath(path))
    if os.name != "nt":
        return Path(raw)

    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    get_long_path = kernel32.GetLongPathNameW
    get_long_path.argtypes = (wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD)
    get_long_path.restype = wintypes.DWORD
    buffer = ctypes.create_unicode_buffer(32768)
    length = int(get_long_path(raw, buffer, len(buffer)))
    if 0 < length < len(buffer):
        normalized = buffer.value
        if normalized.startswith("\\\\?\\UNC\\"):
            normalized = "\\\\" + normalized[8:]
        elif normalized.startswith("\\\\?\\"):
            normalized = normalized[4:]
        return Path(normalized)
    if length >= len(buffer):
        raise FileSafetyError("Windows 规范路径超过支持长度")

    current = Path(raw)
    parent = current.parent
    if parent == current:
        raise ctypes.WinError(ctypes.get_last_error() or 3)
    # GetLongPathNameW fails for a missing destination leaf. Expand the
    # nearest existing parent and retain the leaf spelling for collision checks.
    return _windows_long_path(parent) / current.name


def _canonical_key(path: Path) -> str:
    normalized = _windows_long_path(path) if os.name == "nt" else path
    text = os.path.normpath(str(normalized))
    return text.casefold() if os.name == "nt" else text


def _directory_is_case_sensitive(directory: Path) -> bool:
    """Read the actual per-directory Windows case-sensitivity flag; fail closed."""
    if os.name != "nt":
        return True

    from ctypes import wintypes

    expected_identity = directory_identity(directory)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    create_file = kernel32.CreateFileW
    create_file.argtypes = (
        wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
        wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE,
    )
    create_file.restype = wintypes.HANDLE
    get_information = kernel32.GetFileInformationByHandleEx
    get_information.argtypes = (
        wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD,
    )
    get_information.restype = wintypes.BOOL
    close_handle = kernel32.CloseHandle
    close_handle.argtypes = (wintypes.HANDLE,)
    close_handle.restype = wintypes.BOOL

    class FILE_CASE_SENSITIVE_INFO(ctypes.Structure):
        _fields_ = [("Flags", wintypes.DWORD)]

    invalid = ctypes.c_void_p(-1).value
    handle = create_file(
        str(directory), 0x80, 0x1 | 0x2 | 0x4, None, 3,
        0x00200000 | 0x02000000, None,
    )
    if handle == invalid:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        handle_stat = _stat_for_windows_handle(handle)
        opened_identity = DirectoryIdentity(int(handle_stat.st_dev), int(handle_stat.st_ino))
        if not stat.S_ISDIR(handle_stat.st_mode) or opened_identity != expected_identity:
            raise FileSafetyError("读取目录大小写属性时父目录身份已变化")
        info = FILE_CASE_SENSITIVE_INFO()
        # FileCaseSensitiveInfo is FILE_INFO_BY_HANDLE_CLASS value 23.
        if not get_information(handle, 23, ctypes.byref(info), ctypes.sizeof(info)):
            error = ctypes.get_last_error()
            raise FileSafetyError(
                f"无法确认目录大小写语义（WinError {error}）；已拒绝名称冲突检查"
            )
        return bool(info.Flags & 0x1)  # FILE_CS_FLAG_CASE_SENSITIVE_DIR
    finally:
        close_handle(handle)


def _collision_key(path: Path) -> tuple[DirectoryIdentity, str]:
    """Key a target by its physical parent and that directory's name semantics."""
    parent_identity = directory_identity(path.parent)
    name = path.name
    if not _directory_is_case_sensitive(path.parent):
        name = name.casefold()
    return parent_identity, name


def _is_within(root: Path, candidate: Path) -> bool:
    root_text = _canonical_key(root)
    candidate_text = _canonical_key(candidate)
    try:
        return os.path.commonpath((root_text, candidate_text)) == root_text
    except ValueError:
        return False


def _windows_is_root(path: Path) -> bool:
    if os.name != "nt":
        return path.parent == path
    return PureWindowsPath(str(path)).anchor.rstrip("\\/").casefold() == str(path).rstrip("\\/").casefold()


def _protected_write_roots() -> tuple[Path, ...]:
    if os.name != "nt":
        return ()
    raw = [
        os.environ.get("WINDIR", r"C:\Windows"),
        os.environ.get("ProgramFiles", r"C:\Program Files"),
        os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
        os.environ.get("ProgramData", r"C:\ProgramData"),
    ]
    return tuple(Path(item) for item in raw if item)


def _is_cloud_sync_directory(path: Path) -> bool:
    names = {part.casefold() for part in path.parts}
    if names & {"onedrive", "dropbox", "googledrive", "google drive", "iclouddrive", "icloud drive", "my drive"}:
        return True
    if any(name.startswith("onedrive - ") for name in names):
        return True
    roots = (
        os.environ.get("OneDrive"), os.environ.get("OneDriveCommercial"),
        os.environ.get("OneDriveConsumer"), os.environ.get("Dropbox"),
        os.environ.get("GoogleDrive"), os.environ.get("iCloudDrive"),
    )
    for raw_root in roots:
        if raw_root:
            try:
                if _is_within(Path(raw_root).resolve(strict=False), path.resolve(strict=False)):
                    return True
            except OSError:
                continue
    return False


def validate_authorized_directory(raw_path: str, *, for_write: bool = False) -> tuple[Path, DirectoryIdentity]:
    raw = str(raw_path).strip()
    if not raw:
        raise FileSafetyError("目录路径不能为空")
    _reject_network_path(raw)
    path = Path(raw)
    if not path.is_absolute():
        raise FileSafetyError("必须选择绝对本地目录路径")
    if ".." in path.parts:
        raise FileSafetyError("授权目录路径不能包含上级目录跳转")
    try:
        _assert_no_reparse_components(path)
        normalized = _windows_long_path(path) if os.name == "nt" else path
        _assert_no_reparse_components(normalized)
        resolved = normalized.resolve(strict=True)
        info = resolved.stat()
    except OSError as exc:
        raise FileSafetyError(f"无法验证所选目录：{exc}") from exc
    if not stat.S_ISDIR(info.st_mode):
        raise FileSafetyError("授权目标必须是本地目录")
    if _windows_is_root(resolved):
        raise FileSafetyError("不允许授权磁盘根目录")
    if for_write:
        if _is_cloud_sync_directory(resolved):
            raise FileSafetyError("默认不支持云同步目录的批量写入")
        for protected in _protected_write_roots():
            try:
                protected_resolved = protected.resolve(strict=True)
            except OSError:
                protected_resolved = protected
            if _is_within(protected_resolved, resolved):
                raise FileSafetyError("默认禁止在 Windows、Program Files 或 ProgramData 目录批量写入")
    return resolved, DirectoryIdentity(int(info.st_dev), int(info.st_ino))


def validate_file_in_directory(
    root_path: str | Path,
    file_path: str | Path,
    *,
    allow_missing_leaf: bool = False,
) -> Path:
    root = Path(root_path)
    candidate = Path(file_path)
    if not candidate.is_absolute():
        raise FileSafetyError("文件路径必须是绝对路径")
    _reject_network_path(str(candidate))
    candidate_spelling = Path(os.path.abspath(candidate))
    candidate_norm = candidate_spelling
    root_norm = Path(os.path.abspath(root))
    if not _is_within(root_norm, candidate_norm) or candidate_norm == root_norm:
        raise FileSafetyError("文件路径超出用户授权目录")
    try:
        _assert_no_reparse_components(root_norm)
        _assert_no_reparse_components(candidate_norm, include_missing_leaf=allow_missing_leaf)
        if os.name == "nt":
            root_norm = _windows_long_path(root_norm)
            candidate_norm = _windows_long_path(candidate_norm)
        if len(str(candidate_norm).encode("utf-16-le")) // 2 >= 240:
            raise FileSafetyError("Windows 兼容路径长度过长，已拒绝执行")
        _assert_no_reparse_components(root_norm)
        _assert_no_reparse_components(candidate_norm, include_missing_leaf=allow_missing_leaf)
        resolved_root = root_norm.resolve(strict=True)
        resolved_candidate = candidate_norm.resolve(strict=not allow_missing_leaf)
    except FileSafetyError:
        raise
    except OSError as exc:
        raise FileSafetyError(f"无法规范化文件路径：{exc}") from exc
    if (
        not _is_within(resolved_root, resolved_candidate)
        or not _physically_within_authorized_directory(resolved_root, resolved_candidate)
    ):
        raise FileSafetyError("规范化后的文件路径超出授权目录")
    return candidate_spelling


def file_identity(path: str | Path) -> FileIdentity:
    candidate = Path(path)
    _assert_no_reparse_components(candidate)
    result = candidate.lstat()
    if not stat.S_ISREG(result.st_mode) or _is_reparse_stat(result):
        raise FileSafetyError("仅支持普通文件；链接、目录和重解析点均被拒绝")
    if result.st_nlink > 1:
        raise FileSafetyError("不支持具有多个硬链接名称的文件")
    return FileIdentity(
        int(result.st_dev), int(result.st_ino), int(result.st_size), int(result.st_mtime_ns),
    )


def directory_identity(path: str | Path) -> DirectoryIdentity:
    candidate = Path(path)
    _assert_no_reparse_components(candidate)
    result = candidate.lstat()
    if not stat.S_ISDIR(result.st_mode) or _is_reparse_stat(result):
        raise FileSafetyError("父目录已变化或不是普通目录")
    return DirectoryIdentity(int(result.st_dev), int(result.st_ino))


def _physically_within_authorized_directory(root: Path, candidate: Path) -> bool:
    """Check real directory ancestry by identity, not case-folded path text."""
    try:
        root_identity = directory_identity(root)
        try:
            candidate_info = candidate.stat()
        except FileNotFoundError:
            # A single missing destination leaf is authorized through its
            # existing parent; callers separately control this allowance.
            candidate_is_directory = False
        else:
            candidate_is_directory = stat.S_ISDIR(candidate_info.st_mode)
        if candidate_is_directory and directory_identity(candidate) == root_identity:
            return False
        current = candidate if candidate_is_directory else candidate.parent
        while True:
            if directory_identity(current) == root_identity:
                return True
            parent = current.parent
            if parent == current:
                return False
            current = parent
    except (OSError, ValueError):
        return False


def is_direct_file_in_directory(
    root_path: str | Path,
    file_path: str | Path,
    *,
    allow_missing_leaf: bool = False,
) -> bool:
    """Compare only the containing directory; callers validate the leaf separately."""
    del allow_missing_leaf  # A missing destination leaf does not change its parent scope.
    try:
        candidate = Path(file_path)
        if not candidate.is_absolute():
            return False
        _reject_network_path(str(candidate))
        return directory_identity(candidate.parent) == directory_identity(root_path)
    except (OSError, ValueError):
        return False


def validate_windows_component(name: str) -> None:
    if not name or name in {".", ".."}:
        raise FileSafetyError("目标文件名不能为空或为相对路径片段")
    if any(ord(character) < 32 or character in '<>:"/\\|?*' for character in name):
        raise FileSafetyError(f"文件名包含 Windows 非法字符：{name}")
    if name.endswith((".", " ")):
        raise FileSafetyError("Windows 文件名不能以句点或空格结尾")
    stem = name.split(".", 1)[0].rstrip(" .").upper()
    if stem in _WINDOWS_RESERVED:
        raise FileSafetyError(f"文件名使用 Windows 保留设备名：{name}")
    if len(name.encode("utf-16-le")) // 2 > 255:
        raise FileSafetyError("单个文件名超过 Windows 组件长度限制")


def _normalize_extensions(values: Iterable[str]) -> tuple[str, ...]:
    result = []
    for value in values:
        extension = str(value).strip().casefold()
        if not extension:
            continue
        if not extension.startswith("."):
            extension = "." + extension
        result.append(extension)
    return tuple(dict.fromkeys(result))


def _validate_search_options(options: FileSearchOptions) -> None:
    if options.minimum_size is not None and options.minimum_size < 0:
        raise ValueError("最小文件大小不能为负数")
    if options.maximum_size is not None and options.maximum_size < 0:
        raise ValueError("最大文件大小不能为负数")
    if (options.minimum_size is not None and options.maximum_size is not None
            and options.minimum_size > options.maximum_size):
        raise ValueError("最小文件大小不能大于最大文件大小")
    for bound in (options.modified_after_utc, options.modified_before_utc):
        if bound is not None and bound.tzinfo is None:
            raise ValueError("修改时间筛选必须包含时区")
    if (options.modified_after_utc is not None and options.modified_before_utc is not None
            and options.modified_after_utc > options.modified_before_utc):
        raise ValueError("修改时间起点不能晚于终点")
    if options.sort_by not in {"name", "size", "modified", "path"}:
        raise ValueError("不支持的搜索排序字段")
    if options.page < 1 or options.page_size < 1 or options.page_size > MAX_PAGE_SIZE:
        raise ValueError("页码或分页大小超出允许范围")


def search_directory(
    directory_id: int,
    root_path: str | Path,
    options: FileSearchOptions,
    *,
    expected_identity: DirectoryIdentity | None = None,
    cancel_event: Event | None = None,
    max_depth: int = MAX_SEARCH_DEPTH,
    max_entries: int = MAX_SEARCH_ENTRIES,
    max_results: int = MAX_SEARCH_RESULTS,
    skip_cloud_sync: bool = False,
    skip_cloud_placeholders: bool = False,
    mark_depth_limited: bool = False,
    return_all: bool = False,
) -> FileSearchReport:
    _validate_search_options(options)
    root = Path(root_path)
    extensions = _normalize_extensions(options.extensions)
    keyword = options.keyword.casefold()
    matches: list[FileSearchHit] = []
    errors: list[str] = []
    scanned = skipped_links = 0
    cancelled = truncated = False
    truncation_reason: str | None = None
    snapshot_ready = False
    after = options.modified_after_utc.timestamp() if options.modified_after_utc else None
    before = options.modified_before_utc.timestamp() if options.modified_before_utc else None
    try:
        snapshot = secure_directory_snapshot(
            root, expected_identity,
            max_depth=max_depth, max_entries=max_entries,
            cancel_event=cancel_event, skip_cloud_sync=skip_cloud_sync,
        )
        snapshot_ready = True
        scanned = snapshot.scanned_entries
        skipped_links = snapshot.skipped_links
        errors.extend(snapshot.errors)
        cancelled = snapshot.cancelled
        truncated = snapshot.truncated
        truncation_reason = snapshot.truncation_reason
    except FileHandleReleaseError:
        # An uncertain handle state invalidates the entire result. Never publish
        # a partial listing after a failed close.
        raise
    except (OSError, ValueError, FileSafetyError) as exc:
        errors.append(f"{root}: secure directory enumeration failed: {exc}")
        snapshot = SecureDirectorySnapshot(
            (0, 0, 0, 0), (), 0, 0, False, False, None, (), 0,
        )

    if snapshot_ready and not cancelled:
        for entry in snapshot.entries:
            entry_path = root.joinpath(*entry.relative_parts)
            depth = len(entry.relative_parts) - 1
            if entry.is_reparse_point:
                continue
            if skip_cloud_placeholders and entry.attributes & (0x1000 | 0x40000 | 0x400000):
                skipped_links += 1
                continue
            if entry.is_directory:
                if skip_cloud_sync and _is_cloud_sync_directory_lexical(root, entry.relative_parts):
                    skipped_links += 1
                    continue
                if depth >= max_depth and mark_depth_limited:
                    truncated = True
                    truncation_reason = truncation_reason or "depth_limit"
                continue
            if entry.attributes & 0x10:
                continue
            name = entry.name
            extension = Path(name).suffix.casefold()
            if keyword and keyword not in name.casefold():
                continue
            if extensions and extension not in extensions:
                continue
            if options.minimum_size is not None and entry.size < options.minimum_size:
                continue
            if options.maximum_size is not None and entry.size > options.maximum_size:
                continue
            modified_seconds = entry.modified_ns / 1_000_000_000
            modified = datetime.fromtimestamp(modified_seconds, timezone.utc)
            if after is not None and modified_seconds < after:
                continue
            if before is not None and modified_seconds > before:
                continue
            matches.append(FileSearchHit(
                str(entry_path), name, extension, int(entry.size), modified,
                FileIdentity(
                    entry.identity.device, entry.identity.inode,
                    int(entry.size), int(entry.modified_ns),
                ),
                entry.relative_parts,
                entry.parent_identity_chain,
                int(entry.attributes),
            ))
            if len(matches) >= max_results:
                truncated = True
                truncation_reason = "result_limit"
                break
    key = {
        "name": lambda hit: (hit.name.casefold(), hit.path.casefold()),
        "path": lambda hit: hit.path.casefold(),
        "size": lambda hit: (hit.size, hit.path.casefold()),
        "modified": lambda hit: (hit.modified_at_utc, hit.path.casefold()),
    }[options.sort_by]
    matches.sort(key=key, reverse=options.descending)
    total = len(matches)
    start = (options.page - 1) * options.page_size
    page_hits = tuple(matches if return_all else matches[start:start + options.page_size])
    return FileSearchReport(
        directory_id, page_hits, total, scanned, skipped_links, tuple(errors),
        cancelled, truncated, options.page, options.page_size,
        truncation_reason,
    )


def _target_name(source_name: str, index: int, rule: RenameRule) -> str:
    source = Path(source_name)
    suffix = source.suffix if rule.keep_extension else ""
    stem = source.name[:-len(source.suffix)] if suffix else source.name
    if rule.mode == "prefix":
        target_stem = rule.value + stem
    elif rule.mode == "suffix":
        target_stem = stem + rule.value
    elif rule.mode == "replace":
        if not rule.value:
            raise ValueError("文件名查找内容不能为空")
        target_stem = stem.replace(rule.value, rule.replacement)
    elif rule.mode == "sequence":
        if rule.start_number < 0 or not 1 <= rule.width <= 12:
            raise ValueError("连续编号起点或位数无效")
        target_stem = f"{rule.value}{rule.start_number + index:0{rule.width}d}"
    else:
        raise ValueError(f"不支持的重命名规则：{rule.mode}")
    name = target_stem + suffix
    validate_windows_component(name)
    return name


def build_rename_preview(
    directory_id: int,
    root_path: str | Path,
    source_paths: Iterable[str | Path],
    rule: RenameRule,
    *,
    plan_version: int = PLAN_VERSION,
) -> RenamePreview:
    root, _ = validate_authorized_directory(str(root_path), for_write=True)
    sources: list[Path] = []
    seen_source_spellings: set[str] = set()
    for raw_path in source_paths:
        spelling = os.path.abspath(os.fspath(raw_path))
        if spelling not in seen_source_spellings:
            seen_source_spellings.add(spelling)
            sources.append(Path(spelling))
    if not sources:
        raise ValueError("请至少选择一个普通文件")
    if len(sources) > MAX_RENAME_ITEMS:
        raise FileSafetyError(f"单个计划最多处理 {MAX_RENAME_ITEMS} 个文件")
    entries: list[RenamePreviewItem] = []
    conflicts: list[str] = []
    planned_keys: dict[tuple[DirectoryIdentity, str], str] = {}
    source_keys: set[tuple[DirectoryIdentity, str]] = set()
    for source_path in sources:
        try:
            validated_source = validate_file_in_directory(root, source_path)
            file_identity(validated_source)
            source_keys.add(_collision_key(validated_source))
        except (OSError, ValueError):
            # Invalid sources are reported in the per-item loop below. They
            # cannot participate in the set of authorized source destinations.
            continue
    for index, raw_source in enumerate(sources):
        try:
            source = validate_file_in_directory(root, raw_source)
            identity = file_identity(source)
            parent_id = directory_identity(source.parent)
            new_name = _target_name(source.name, index, rule)
            destination = source.with_name(new_name)
            validate_windows_component(destination.name)
            validate_file_in_directory(root, destination, allow_missing_leaf=True)
            target_key = _collision_key(destination)
            same_path = _collision_key(source) == target_key
            if same_path:
                raise FileSafetyError("新旧名称相同")
            if target_key in planned_keys:
                raise FileSafetyError(f"同批次目标名称冲突：{planned_keys[target_key]} 与 {source}")
            planned_keys[target_key] = str(source)
            if target_key in source_keys:
                raise FileSafetyError("目标与本批次另一项源文件重合；拒绝循环或交换重命名")
            if _directory_contains_name_collision(source.parent, destination.name):
                raise FileSafetyError("目标名称已存在或大小写不敏感名称冲突")
            entries.append(RenamePreviewItem(
                str(source), str(destination), identity, parent_id, "ready", "预检通过",
            ))
        except (OSError, ValueError, FileSafetyError) as exc:
            conflicts.append(f"{raw_source}: {exc}")
    return RenamePreview(directory_id, None, None, plan_version, tuple(entries), tuple(conflicts))


def _directory_contains_name_collision(directory: Path, target_name: str) -> bool:
    case_sensitive = _directory_is_case_sensitive(directory)
    target = target_name if case_sensitive else target_name.casefold()
    with os.scandir(directory) as entries:
        for entry in entries:
            current = entry.name if case_sensitive else entry.name.casefold()
            if current == target:
                return True
    return False


def suggest_extension_organization(
    root_path: str | Path,
    source_paths: Iterable[str | Path],
) -> tuple[OrganizationSuggestion, ...]:
    root, _ = validate_authorized_directory(str(root_path))
    result: list[OrganizationSuggestion] = []
    for raw_source in source_paths:
        try:
            source = validate_file_in_directory(root, raw_source)
            file_identity(source)
            extension = source.suffix.casefold().lstrip(".") or "no_extension"
            category = re.sub(r"[^a-z0-9_-]", "_", extension)[:40] or "other"
            target = root / category / source.name
            validate_windows_component(category)
            validate_windows_component(source.name)
            try:
                validate_file_in_directory(root, target.parent, allow_missing_leaf=True)
            except FileSafetyError as exc:
                status, detail = "conflict", f"建议目录路径不安全：{exc}"
            else:
                if target.parent.exists() and not target.parent.is_dir():
                    status, detail = "conflict", "建议目录名称已被普通文件占用"
                elif target.parent.exists() and _directory_contains_name_collision(target.parent, target.name):
                    status, detail = "conflict", "建议目录中存在同名或大小写冲突项"
                else:
                    status, detail = "preview_only", "按扩展名归类建议；本批不执行跨目录移动"
            if status == "preview_only" and target.exists():
                status, detail = "conflict", "建议目录中已存在同名项；未执行任何操作"
            result.append(OrganizationSuggestion(str(source), category, str(target), status, detail))
        except (OSError, ValueError, FileSafetyError) as exc:
            result.append(OrganizationSuggestion(str(raw_source), "", "", "invalid", str(exc)))
    return tuple(result)


def rename_without_replacement(
    source: str | Path,
    destination: str | Path,
    *,
    source_identity: FileIdentity,
    parent_identity: DirectoryIdentity,
) -> None:
    source_path, destination_path = Path(source), Path(destination)
    if source_path.parent != destination_path.parent:
        raise FileSafetyError("首批只支持同目录内重命名，不支持跨目录移动")
    if file_identity(source_path) != source_identity:
        raise FileSafetyError("文件在预览后发生变化")
    if directory_identity(source_path.parent) != parent_identity:
        raise FileSafetyError("父目录在预览后发生变化")
    validate_windows_component(destination_path.name)
    if _directory_contains_name_collision(source_path.parent, destination_path.name):
        raise FileSafetyError("目标路径已存在或发生大小写不敏感冲突")
    if os.name == "nt":
        _windows_rename_by_handle(source_path, destination_path, source_identity, parent_identity)
    else:
        # POSIX os.rename can overwrite. A hard-link create is an atomic no-clobber
        # operation for regular files; unlinking the old name completes the move.
        os.link(source_path, destination_path, follow_symlinks=False)
        try:
            os.unlink(source_path)
        except OSError as exc:
            raise FileSafetyError(
                f"目标硬链接已创建但源名称无法移除，状态需人工检查：{exc}"
            ) from exc
    if source_path.exists() or not destination_path.exists():
        raise FileSafetyError("重命名后状态验证失败")
    if file_identity(destination_path) != source_identity:
        raise FileSafetyError("重命名后目标文件身份与计划不符")


def _stat_for_windows_handle(handle: object) -> os.stat_result:
    """Read a Windows handle's identity using Python's os.stat field units."""
    import msvcrt
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    get_current_process = kernel32.GetCurrentProcess
    get_current_process.argtypes = ()
    get_current_process.restype = wintypes.HANDLE
    duplicate_handle = kernel32.DuplicateHandle
    duplicate_handle.argtypes = (
        wintypes.HANDLE, wintypes.HANDLE, wintypes.HANDLE,
        ctypes.POINTER(wintypes.HANDLE), wintypes.DWORD, wintypes.BOOL, wintypes.DWORD,
    )
    duplicate_handle.restype = wintypes.BOOL
    close_handle = kernel32.CloseHandle
    close_handle.argtypes = (wintypes.HANDLE,)
    close_handle.restype = wintypes.BOOL

    process = get_current_process()
    duplicate = wintypes.HANDLE()
    if not duplicate_handle(
        process, handle, process, ctypes.byref(duplicate), 0, False, 0x2,
    ):
        raise ctypes.WinError(ctypes.get_last_error())
    descriptor = -1
    try:
        descriptor = msvcrt.open_osfhandle(
            int(duplicate.value), os.O_RDONLY | getattr(os, "O_BINARY", 0),
        )
        duplicate = wintypes.HANDLE()
        return os.fstat(descriptor)
    finally:
        if descriptor >= 0:
            os.close(descriptor)
        elif duplicate.value:
            close_handle(duplicate)


def _windows_rename_by_handle(
    source: Path,
    destination: Path,
    expected_file: FileIdentity,
    expected_parent: DirectoryIdentity,
) -> None:
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    create_file = kernel32.CreateFileW
    create_file.argtypes = (
        wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
        wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE,
    )
    create_file.restype = wintypes.HANDLE
    close_handle = kernel32.CloseHandle
    close_handle.argtypes = (wintypes.HANDLE,)
    close_handle.restype = wintypes.BOOL

    class BY_HANDLE_FILE_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("dwFileAttributes", wintypes.DWORD),
            ("ftCreationTimeLow", wintypes.DWORD),
            ("ftCreationTimeHigh", wintypes.DWORD),
            ("ftLastAccessTimeLow", wintypes.DWORD),
            ("ftLastAccessTimeHigh", wintypes.DWORD),
            ("ftLastWriteTimeLow", wintypes.DWORD),
            ("ftLastWriteTimeHigh", wintypes.DWORD),
            ("dwVolumeSerialNumber", wintypes.DWORD),
            ("nFileSizeHigh", wintypes.DWORD),
            ("nFileSizeLow", wintypes.DWORD),
            ("nNumberOfLinks", wintypes.DWORD),
            ("nFileIndexHigh", wintypes.DWORD),
            ("nFileIndexLow", wintypes.DWORD),
        ]

    class FILE_RENAME_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("ReplaceIfExists", ctypes.c_ubyte),
            ("RootDirectory", wintypes.HANDLE),
            ("FileNameLength", wintypes.DWORD),
            ("FileName", wintypes.WCHAR * 1),
        ]

    class IO_STATUS_BLOCK(ctypes.Structure):
        _fields_ = [
            ("Status", wintypes.LONG),
            ("Information", ctypes.c_size_t),
        ]

    handle_alignment = ctypes.alignment(wintypes.HANDLE)
    expected_root_offset = (
        (ctypes.sizeof(ctypes.c_ubyte) + handle_alignment - 1) // handle_alignment
    ) * handle_alignment
    expected_length_offset = expected_root_offset + ctypes.sizeof(wintypes.HANDLE)
    expected_name_offset = expected_length_offset + ctypes.sizeof(wintypes.DWORD)
    io_alignment = ctypes.alignment(ctypes.c_size_t)
    expected_information_offset = (
        (ctypes.sizeof(wintypes.LONG) + io_alignment - 1) // io_alignment
    ) * io_alignment
    if (
        FILE_RENAME_INFORMATION.ReplaceIfExists.offset != 0
        or FILE_RENAME_INFORMATION.RootDirectory.offset != expected_root_offset
        or FILE_RENAME_INFORMATION.FileNameLength.offset != expected_length_offset
        or FILE_RENAME_INFORMATION.FileName.offset != expected_name_offset
        or IO_STATUS_BLOCK.Status.offset != 0
        or IO_STATUS_BLOCK.Information.offset != expected_information_offset
    ):
        raise FileSafetyError("当前 ctypes ABI 与 Windows 重命名结构布局不兼容；已拒绝操作")

    get_info = kernel32.GetFileInformationByHandle
    get_info.argtypes = (wintypes.HANDLE, ctypes.POINTER(BY_HANDLE_FILE_INFORMATION))
    get_info.restype = wintypes.BOOL
    # The Win32 SetFileInformationByHandle wrapper rejects a non-NULL
    # RootDirectory for this rename operation on supported Windows runners.
    # NtSetInformationFile accepts the verified directory handle as the
    # relative-name anchor, avoiding a second path lookup after validation.
    ntdll = ctypes.WinDLL("ntdll")
    nt_set_info = ntdll.NtSetInformationFile
    nt_set_info.argtypes = (
        wintypes.HANDLE, ctypes.POINTER(IO_STATUS_BLOCK), wintypes.LPVOID,
        wintypes.ULONG, ctypes.c_int,
    )
    nt_set_info.restype = wintypes.LONG
    status_to_dos_error = ntdll.RtlNtStatusToDosError
    status_to_dos_error.argtypes = (wintypes.LONG,)
    status_to_dos_error.restype = wintypes.ULONG
    invalid = ctypes.c_void_p(-1).value
    share = 0x1 | 0x2 | 0x4
    open_existing = 3
    open_reparse_point = 0x00200000
    backup_semantics = 0x02000000
    file_read_attributes = 0x80
    file_add_file = 0x2
    synchronize = 0x00100000
    delete_access = 0x00010000

    source_handle = create_file(
        str(source), delete_access | file_read_attributes, share, None,
        open_existing, open_reparse_point, None,
    )
    if source_handle == invalid:
        raise ctypes.WinError(ctypes.get_last_error())
    parent_handle = create_file(
        str(destination.parent), file_read_attributes | file_add_file | synchronize, share, None,
        open_existing, open_reparse_point | backup_semantics, None,
    )
    if parent_handle == invalid:
        error = ctypes.get_last_error()
        close_handle(source_handle)
        raise ctypes.WinError(error)
    try:
        source_info = BY_HANDLE_FILE_INFORMATION()
        parent_info = BY_HANDLE_FILE_INFORMATION()
        if not get_info(source_handle, ctypes.byref(source_info)):
            raise ctypes.WinError(ctypes.get_last_error())
        if not get_info(parent_handle, ctypes.byref(parent_info)):
            raise ctypes.WinError(ctypes.get_last_error())
        if source_info.dwFileAttributes & _REPARSE_POINT:
            raise FileSafetyError("实际操作点发现源文件是重解析点")
        if parent_info.dwFileAttributes & _REPARSE_POINT:
            raise FileSafetyError("实际操作点发现父目录是重解析点")
        if not parent_info.dwFileAttributes & 0x10:  # FILE_ATTRIBUTE_DIRECTORY
            raise FileSafetyError("实际操作点的目标父路径不是目录")
        source_stat = _stat_for_windows_handle(source_handle)
        parent_stat = _stat_for_windows_handle(parent_handle)
        actual_file = FileIdentity(
            int(source_stat.st_dev), int(source_stat.st_ino),
            int(source_stat.st_size), int(source_stat.st_mtime_ns),
        )
        actual_parent = DirectoryIdentity(
            int(parent_stat.st_dev), int(parent_stat.st_ino),
        )
        if (not stat.S_ISREG(source_stat.st_mode)
                or source_info.nNumberOfLinks != 1
                or actual_file != expected_file):
            raise FileSafetyError("实际操作点的文件身份与已确认计划不一致")
        if (not stat.S_ISDIR(parent_stat.st_mode)
                or actual_parent != expected_parent):
            raise FileSafetyError("实际操作点的父目录身份与已确认计划不一致")
        if (source_stat.st_dev != parent_stat.st_dev
                or source_info.dwVolumeSerialNumber != parent_info.dwVolumeSerialNumber):
            raise FileSafetyError("实际操作点的文件与父目录不在同一卷")
        encoded_name = destination.name.encode("utf-16-le")
        name_offset = FILE_RENAME_INFORMATION.FileName.offset
        buffer_size = name_offset + len(encoded_name)
        buffer = ctypes.create_string_buffer(buffer_size)
        info = FILE_RENAME_INFORMATION()
        info.ReplaceIfExists = 0  # existing destinations must remain untouched
        info.RootDirectory = parent_handle
        info.FileNameLength = len(encoded_name)
        ctypes.memmove(ctypes.addressof(buffer), ctypes.addressof(info), name_offset)
        ctypes.memmove(ctypes.addressof(buffer) + name_offset, encoded_name, len(encoded_name))
        io_status = IO_STATUS_BLOCK()
        status = int(nt_set_info(
            source_handle, ctypes.byref(io_status), buffer, buffer_size, 10,
        ))  # FileRenameInformation
        if status != 0 or io_status.Status != 0:
            failed_status = status if status != 0 else int(io_status.Status)
            error = int(status_to_dos_error(failed_status))
            if error not in (0, 317):  # ERROR_MR_MID_NOT_FOUND
                raise ctypes.WinError(error)
            raise FileSafetyError(
                f"Windows 文件系统拒绝了安全重命名操作（NTSTATUS 0x{failed_status & 0xFFFFFFFF:08X}）"
            )
    finally:
        close_handle(parent_handle)
        close_handle(source_handle)


class FileOperationService:
    """Persists user previews and executes only permission-gated one-shot plans."""

    def __init__(self, store: LocalStore) -> None:
        self.store = store

    def prepare_rename(
        self,
        directory_id: int,
        root_path: str,
        source_paths: Iterable[str | Path],
        rule: RenameRule,
        *,
        source_task_id: str | None = None,
    ) -> RenamePreview:
        preview = build_rename_preview(directory_id, root_path, source_paths, rule)
        if not preview.items:
            reasons = "；".join(preview.conflicts[:5]) or "没有可执行项目"
            raise FileSafetyError(f"重命名预检没有通过的文件：{reasons}")
        task_id, plan_id = str(uuid.uuid4()), str(uuid.uuid4())
        self.store.create_task(
            task_id, "file.rename", origin="user", target_path=root_path,
        )
        self.store.transition_task(
            task_id, "awaiting_authorization", event_name="file_rename_preview_created",
            details={"plan_id": plan_id, "plan_version": preview.plan_version,
                     "item_count": len(preview.items)},
        )
        items = [
            {
                "item_index": index,
                "source_path": item.source_path,
                "destination_path": item.destination_path,
                "source_identity": item.source_identity.as_dict(),
                "parent_identity": item.parent_identity.as_dict(),
                "preflight_state": item.preflight_state,
                "preflight_details": {"detail": item.detail},
            }
            for index, item in enumerate(preview.items)
        ]
        self.store.create_file_operation_plan(
            plan_id, task_id, directory_id, items,
            plan_version=preview.plan_version,
            source_task_id=source_task_id,
        )
        self.store.update_file_plan(
            task_id, "awaiting_authorization",
            summary={"item_count": len(items), "preflight_conflicts": list(preview.conflicts)},
        )
        return RenamePreview(
            directory_id, task_id, plan_id, preview.plan_version,
            preview.items, preview.conflicts,
        )

    def execute_rename(
        self,
        permit: object,
        permission_service: object,
        *,
        cancel_event: Event | None = None,
    ) -> dict[str, object]:
        from .permissions import FilePlanPermit, is_valid_file_plan_permit

        if not is_valid_file_plan_permit(permit) or not isinstance(permit, FilePlanPermit):
            raise PermissionError("重命名缺少统一权限服务的一次性计划许可")
        worker_store = LocalStore(self.store.database_path)
        try:
            plan = worker_store.file_operation_plan(permit.task_id)
            directory = worker_store.get_file_directory(permit.directory_id)
            items = worker_store.file_operation_items(permit.task_id)
            if (
                plan is None or directory is None or plan["plan_id"] != permit.plan_id
                or plan["plan_version"] != permit.plan_version or plan["state"] != "running"
            ):
                raise FileSafetyError("运行中的计划与已领取授权不一致")
            success_count = failure_count = unknown_count = not_attempted_count = 0
            stop_reason: str | None = None
            root = Path(str(directory["canonical_path"]))
            for item in items:
                index = int(item["item_index"])
                source = Path(str(item["source_path"]))
                destination = Path(str(item["destination_path"]))
                item_state: str | None = None
                item_detail: str | None = None
                claim_error: Exception | None = None
                was_cancelled = False
                if cancel_event is not None and cancel_event.is_set():
                    was_cancelled = True
                    stop_reason = "用户在批次执行过程中请求取消；未开始的项目不会继续。"
                    worker_store.record_file_item_result(
                        permit.task_id, index, "not_attempted", {"reason": stop_reason},
                        event_name="file_item_cancelled_before_attempt",
                    )
                else:
                    def perform_item(authorized_item: Mapping[str, object]) -> tuple[str, Mapping[str, object]]:
                        item_source = Path(str(authorized_item["source_path"]))
                        item_destination = Path(str(authorized_item["destination_path"]))
                        try:
                            # PermissionService holds the cross-service mutex from
                            # its final grant/path check through this native
                            # no-replace operation and the durable result record.
                            validate_file_in_directory(root, item_source)
                            validate_file_in_directory(root, item_destination, allow_missing_leaf=True)
                            expected_file = FileIdentity.from_mapping(
                                json.loads(str(authorized_item["source_identity_json"]))
                            )
                            expected_parent = DirectoryIdentity.from_mapping(
                                json.loads(str(authorized_item["parent_identity_json"]))
                            )
                            rename_without_replacement(
                                item_source, item_destination,
                                source_identity=expected_file,
                                parent_identity=expected_parent,
                            )
                            return "succeeded", {
                                "source_path": str(item_source),
                                "destination_path": str(item_destination),
                                "verification": "same file identity observed at destination",
                            }
                        except Exception as exc:
                            classified, detail = self._classify_after_attempt(
                                item_source, item_destination, authorized_item, exc,
                            )
                            detail = f"{detail} 原因：{exc}"[:1000]
                            return classified, {
                                "source_path": str(item_source),
                                "destination_path": str(item_destination),
                                "verification": detail if classified == "succeeded" else None,
                                "reason": detail if classified != "succeeded" else None,
                            }

                    try:
                        item_state, result = permission_service.execute_file_item(
                            permit, index, perform_item,
                        )
                        item_detail = str(result.get("verification") or result.get("reason") or "")
                    except Exception as exc:
                        # The item state is durable evidence of whether the
                        # authorization commit point was crossed. Never label a
                        # running item "not attempted": the filesystem outcome
                        # may be uncertain after a crash or database failure.
                        refreshed = next(
                            row for row in worker_store.file_operation_items(permit.task_id)
                            if int(row["item_index"]) == index
                        )
                        source = Path(str(refreshed["source_path"]))
                        destination = Path(str(refreshed["destination_path"]))
                        recorded_state = str(refreshed["state"])
                        if recorded_state == "running":
                            item_state = "unknown"
                            item_detail = f"写入结果未能保存或确认，需人工核对：{exc}"[:1000]
                            worker_store.record_file_item_result(
                                permit.task_id, index, "unknown",
                                {"source_path": str(source), "destination_path": str(destination),
                                 "reason": item_detail},
                                event_name="file_item_outcome_uncertain",
                            )
                        elif recorded_state in {"succeeded", "failed", "unknown"}:
                            item_state = recorded_state
                            try:
                                persisted = json.loads(str(refreshed["result_json"] or "{}"))
                                item_detail = str(persisted.get("verification") or persisted.get("reason") or "")
                            except (AttributeError, TypeError, ValueError, json.JSONDecodeError):
                                item_detail = f"已保存结果状态：{recorded_state}"
                        else:
                            claim_error = exc
                if was_cancelled:
                    not_attempted_count += 1
                    continue
                if claim_error is not None:
                    stop_reason = f"逐项权限复核失败；后续项目已停止：{claim_error}"
                    if isinstance(claim_error, AuthorizationLockTimeout):
                        worker_store.record_permission_decision(
                            task_id=permit.task_id, skill_id="file.rename",
                            permission="filesystem.rename", target_id=None,
                            action="file_item_authorization_timeout", decision="not_committed",
                            reason="互斥等待超时；本次文件项没有进入执行区间",
                            details={"directory_id": permit.directory_id,
                                     "item_index": index, "wait_error": str(claim_error)},
                        )
                    worker_store.record_file_item_result(
                        permit.task_id, index, "not_attempted", {"reason": stop_reason},
                        event_name="file_item_permission_rejected",
                    )
                    not_attempted_count += 1
                    for later in items:
                        later_index = int(later["item_index"])
                        if later_index <= index or later["state"] != "pending":
                            continue
                        worker_store.record_file_item_result(
                            permit.task_id, later_index, "not_attempted",
                            {"reason": "此前项目权限复核失败，批次已停止。"},
                            event_name="file_item_not_attempted",
                        )
                        not_attempted_count += 1
                    break
                if item_state == "succeeded":
                    success_count += 1
                elif item_state == "failed":
                    failure_count += 1
                else:
                    unknown_count += 1
                    stop_reason = "文件操作结果无法安全确认；批次已停止，需人工处理。"
                    for later in items:
                        later_index = int(later["item_index"])
                        if later_index <= index or later["state"] != "pending":
                            continue
                        worker_store.record_file_item_result(
                            permit.task_id, later_index, "not_attempted",
                            {"reason": stop_reason}, event_name="file_item_not_attempted",
                        )
                        not_attempted_count += 1
                    break
            summary = {
                "plan_id": permit.plan_id,
                "plan_version": permit.plan_version,
                "total": len(items),
                "succeeded": success_count,
                "failed": failure_count,
                "unknown": unknown_count,
                "not_attempted": not_attempted_count,
                "cancelled": bool(cancel_event and cancel_event.is_set()),
                "detail": stop_reason,
            }
            cancelled = bool(cancel_event and cancel_event.is_set()) and success_count == 0 and failure_count == 0 and unknown_count == 0
            all_success = success_count == len(items) and not failure_count and not unknown_count
            if cancelled:
                plan_state, task_state = "cancelled", "cancelled"
            elif all_success:
                plan_state, task_state = "completed", "completed"
            elif unknown_count:
                plan_state, task_state = "needs_manual_intervention", "failed"
            elif success_count:
                plan_state, task_state = "partial_failure", "failed"
            else:
                plan_state, task_state = "failed", "failed"
            worker_store.update_file_plan(permit.task_id, plan_state, summary=summary, ended=True)
            worker_store.transition_task(
                permit.task_id, task_state,
                event_name="file_plan_finished" if task_state != "cancelled" else "file_plan_cancelled",
                result=summary,
                failure_reason=None if task_state == "completed" else str(stop_reason or "批量操作未能全部完成")[:1000],
                details=summary,
            )
            return summary
        except BaseException as exc:
            task = worker_store.get_task(permit.task_id)
            if task is not None and task["status"] == "running":
                worker_store.update_file_plan(
                    permit.task_id, "needs_manual_intervention",
                    summary={"file_operation": "needs_recovery_review", "reason": str(exc)[:1000]},
                    ended=True,
                )
                worker_store.transition_task(
                    permit.task_id, "failed", event_name="file_plan_runner_failed",
                    failure_reason=f"批次状态未能确认：{exc}"[:1000],
                    result={"file_operation": "needs_recovery_review", "reason": str(exc)[:1000]},
                    details={"reason": str(exc)[:1000]},
                )
            raise
        finally:
            worker_store.close()

    @staticmethod
    def _classify_after_attempt(
        source: Path,
        destination: Path,
        item: Mapping[str, object],
        error: BaseException,
    ) -> tuple[str, str]:
        try:
            expected = FileIdentity.from_mapping(json.loads(str(item["source_identity_json"])))
            source_exists = source.exists()
            destination_exists = destination.exists()
            if not source_exists and destination_exists and file_identity(destination) == expected:
                return "succeeded", "目标文件身份与原文件一致，源名称不存在；按已完成记录。"
            if source_exists and not destination_exists and file_identity(source) == expected:
                return "failed", "源文件仍是预览时的同一文件且目标不存在；确认未发生重命名。"
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError):
            pass
        return "unknown", f"无法确认写入结果：{error}"

    def inspect_recovery(self, task_id: str, permission_service: object) -> list[dict[str, object]]:
        plan = self.store.file_operation_plan(task_id)
        if plan is None:
            raise ValueError("没有可检查的文件操作计划")
        task = self.store.get_task(task_id)
        if (
            task is None or task["status"] != "failed"
            or plan["state"] not in {
                "needs_recovery_review", "needs_manual_intervention", "partial_failure", "failed",
            }
        ):
            raise ValueError("仅可检查失败或中断后的文件计划")
        directory_id = int(plan["directory_id"])
        recursive = False
        try:
            root, recursive = permission_service.check_file_directory(
                "file.rename", directory_id, "filesystem.rename",
            )
            permission_valid = True
            permission_reason = "写入权限和目录授权仍有效"
        except Exception as exc:
            directory = self.store.get_file_directory(directory_id)
            root = Path(str(directory["canonical_path"])) if directory is not None else Path(".")
            permission_valid = False
            permission_reason = f"当前权限不可用：{exc}"
        outcomes: list[dict[str, object]] = []
        for item in self.store.file_operation_items(task_id):
            if item["state"] not in {
                "running", "unknown", "pending", "not_attempted", "failed",
                "safe_to_retry", "needs_manual",
            }:
                continue
            index = int(item["item_index"])
            source = Path(str(item["source_path"]))
            destination = Path(str(item["destination_path"]))
            identity_error: str | None = None
            try:
                expected_file = FileIdentity.from_mapping(json.loads(str(item["source_identity_json"])))
                expected_parent = DirectoryIdentity.from_mapping(json.loads(str(item["parent_identity_json"])))
            except (TypeError, ValueError, KeyError, json.JSONDecodeError) as exc:
                identity_error = str(exc)
            if identity_error is not None:
                state, reason = "needs_manual", f"已保存的文件身份记录损坏：{identity_error}"
            elif not permission_valid:
                state, reason = "needs_manual", permission_reason
            elif not recursive and any(
                not is_direct_file_in_directory(root, path, allow_missing_leaf=True)
                for path in (source, destination)
            ):
                state, reason = "needs_manual", "当前目录授权不包含该项目所在的子目录；未读取文件状态"
            else:
                try:
                    validate_file_in_directory(root, source, allow_missing_leaf=True)
                    validate_file_in_directory(root, destination, allow_missing_leaf=True)
                    parent_ok = directory_identity(source.parent) == expected_parent
                    source_ok = source.exists() and file_identity(source) == expected_file
                    destination_ok = destination.exists() and file_identity(destination) == expected_file
                    destination_absent = not destination.exists()
                    if not parent_ok:
                        state, reason = "needs_manual", "源父目录身份已变化"
                    elif not source.exists() and destination_ok:
                        state, reason = "completed", "发现原文件身份位于目标路径，可安全确认该项已完成"
                    elif source_ok and destination_absent:
                        state, reason = "safe_to_retry", "原文件和父目录均未变化且目标不存在；可重新预览并再次确认"
                    else:
                        state, reason = "needs_manual", "源/目标当前状态与已保存证据不唯一匹配"
                except (OSError, ValueError, FileSafetyError) as exc:
                    state, reason = "needs_manual", f"恢复检查无法安全验证路径：{exc}"
            details = {
                "reason": reason,
                "source_path": str(source),
                "destination_path": str(destination),
                "permission_valid": permission_valid,
                "operation_performed": False,
            }
            self.store.record_file_recovery(task_id, index, state, details)
            outcomes.append({"item_index": index, "state": state, **details})
        if any(result["state"] == "needs_manual" for result in outcomes):
            plan_state = "needs_manual_intervention"
        else:
            plan_state = "needs_recovery_review"
        self.store.update_file_plan(
            task_id, plan_state,
            summary={"recovery_checked": True, "items": outcomes},
        )
        return outcomes

    def prepare_recovery(
        self,
        task_id: str,
        permission_service: object,
    ) -> RenamePreview:
        outcomes = self.inspect_recovery(task_id, permission_service)
        retry_indices = {int(item["item_index"]) for item in outcomes if item["state"] == "safe_to_retry"}
        if not retry_indices:
            raise FileSafetyError("没有可安全重新预览的文件项；其余项目需要人工处理或已经完成")
        plan = self.store.file_operation_plan(task_id)
        directory_id = int(plan["directory_id"])
        root, recursive = permission_service.check_file_directory(
            "file.rename", directory_id, "filesystem.rename",
        )
        safe_sources: list[str] = []
        for item in self.store.file_operation_items(task_id):
            if int(item["item_index"]) not in retry_indices:
                continue
            safe_sources.append(str(item["source_path"]))
        # Rebuild the proposal from the original destination names, then require a
        # fresh preview/confirmation. Only same-directory rename plans are supported.
        preview_items: list[RenamePreviewItem] = []
        conflicts: list[str] = []
        by_source = {
            str(item["source_path"]): str(item["destination_path"])
            for item in self.store.file_operation_items(task_id)
            if int(item["item_index"]) in retry_indices
        }
        for source_text in safe_sources:
            source = Path(source_text)
            destination = Path(by_source[source_text])
            try:
                if not recursive and not is_direct_file_in_directory(root, source):
                    raise FileSafetyError("目录授权不包含子目录")
                validate_file_in_directory(root, source)
                validate_file_in_directory(root, destination, allow_missing_leaf=True)
                identity, parent_id = file_identity(source), directory_identity(source.parent)
                if _directory_contains_name_collision(source.parent, destination.name):
                    raise FileSafetyError("恢复时目标名称已被占用")
                preview_items.append(RenamePreviewItem(
                    str(source), str(destination), identity, parent_id, "ready", "恢复预览重新校验通过",
                ))
            except (OSError, ValueError, FileSafetyError) as exc:
                conflicts.append(f"{source}: {exc}")
        if not preview_items:
            raise FileSafetyError("恢复文件项在重新检查时均不再安全：" + "；".join(conflicts))
        task_id_new, plan_id_new = str(uuid.uuid4()), str(uuid.uuid4())
        self.store.create_task(
            task_id_new, "file.rename", origin="user", target_path=str(root),
        )
        self.store.transition_task(
            task_id_new, "awaiting_authorization", event_name="file_recovery_preview_created",
            details={"source_task_id": task_id, "item_count": len(preview_items)},
        )
        items = [
            {"item_index": index, "source_path": item.source_path,
             "destination_path": item.destination_path,
             "source_identity": item.source_identity.as_dict(),
             "parent_identity": item.parent_identity.as_dict(),
             "preflight_state": "ready", "preflight_details": {"recovery_source_task": task_id}}
            for index, item in enumerate(preview_items)
        ]
        self.store.create_file_operation_plan(
            plan_id_new, task_id_new, directory_id, items,
            plan_version=PLAN_VERSION, source_task_id=task_id,
        )
        self.store.update_file_plan(
            task_id_new, "awaiting_authorization",
            summary={"source_task_id": task_id, "recovery_conflicts": conflicts},
        )
        return RenamePreview(directory_id, task_id_new, plan_id_new, PLAN_VERSION,
                             tuple(preview_items), tuple(conflicts))
