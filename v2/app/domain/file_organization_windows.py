"""Windows-only, handle-relative primitives for isolated V2 file organizing.

There is intentionally no path-based move/delete fallback. This module is not
registered in the ordinary product session by this implementation candidate.
"""
from __future__ import annotations

from contextlib import ExitStack, nullcontext
from dataclasses import dataclass, field
import ctypes
from ctypes import wintypes
import ntpath
import os
import secrets
import threading
from typing import Callable, ContextManager, Iterator


class FileOrganizationWindowsError(OSError):
    def __init__(self, message: str, *, ntstatus: int | None = None,
                 winerror: int | None = None, outcome_unknown: bool = False,
                 operation_result: dict[str, object] | None = None) -> None:
        super().__init__(message)
        self.ntstatus = ntstatus
        self.winerror = winerror
        self.outcome_unknown = outcome_unknown
        self.operation_result = operation_result


class NativeApiUnavailable(FileOrganizationWindowsError):
    pass


class FileHandleReleaseError(FileOrganizationWindowsError):
    pass


class SafetyLatch:
    """Process-lifetime latch; deliberately exposes no reset/clear method."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._reason: str | None = None

    @property
    def latched(self) -> bool:
        with self._lock:
            return self._reason is not None

    @property
    def reason(self) -> str | None:
        with self._lock:
            return self._reason

    def trip(self, reason: str) -> None:
        with self._lock:
            if self._reason is None:
                self._reason = reason

    def require_clear(self) -> None:
        with self._lock:
            if self._reason is not None:
                raise FileOrganizationWindowsError(
                    "file organizing is locked until this process exits: " + self._reason,
                    outcome_unknown=True,
                )


PROCESS_SAFETY_LATCH = SafetyLatch()


def is_appcontainer_process() -> bool:
    """Query the current process primary token; an unverified result is an error."""
    if os.name != "nt":
        raise NativeApiUnavailable("Windows process token is unavailable")
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    security = ctypes.WinDLL("advapi32", use_last_error=True)
    kernel.GetCurrentProcess.argtypes = []
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.CloseHandle.restype = wintypes.BOOL
    security.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)]
    security.OpenProcessToken.restype = wintypes.BOOL
    security.GetTokenInformation.argtypes = [
        wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)
    ]
    security.GetTokenInformation.restype = wintypes.BOOL
    token = wintypes.HANDLE()
    if not security.OpenProcessToken(kernel.GetCurrentProcess(), 0x0008, ctypes.byref(token)):  # TOKEN_QUERY
        raise NativeApiUnavailable("OpenProcessToken failed", winerror=ctypes.get_last_error())
    try:
        def query_dword(info_class: int) -> int:
            value, size = wintypes.DWORD(), wintypes.DWORD()
            if not security.GetTokenInformation(token, info_class, ctypes.byref(value),
                                                ctypes.sizeof(value), ctypes.byref(size)):
                raise NativeApiUnavailable("GetTokenInformation failed", winerror=ctypes.get_last_error())
            if size.value != ctypes.sizeof(value):
                raise NativeApiUnavailable("Unexpected token information length")
            return int(value.value)
        # OpenProcessToken returns the process primary token. Reject any unexpected type.
        if query_dword(8) != 1:  # TokenType == TokenPrimary
            raise NativeApiUnavailable("Process token type cannot be verified")
        value = query_dword(29)  # TokenIsAppContainer
        if value not in (0, 1):
            raise NativeApiUnavailable("Unexpected AppContainer token value")
        return bool(value)
    finally:
        if not kernel.CloseHandle(token):
            error = ctypes.get_last_error()
            PROCESS_SAFETY_LATCH.trip("process token handle close outcome unknown")
            raise NativeApiUnavailable("Process token handle close failed", winerror=error)
_VERIFIED_DIRECTORY_TOKEN = object()
_FILETIME_TO_UNIX_EPOCH_100NS = 116444736000000000
_FILE_ADD_FILE = 0x00000002
_FILE_ADD_SUBDIRECTORY = 0x00000004


@dataclass(frozen=True)
class FileIdentity:
    volume_serial_hex: str
    file_id_hex: str

    def __post_init__(self) -> None:
        volume = self.volume_serial_hex.casefold()
        file_id = self.file_id_hex.casefold()
        if (len(volume) != 16 or len(file_id) != 32
                or any(c not in "0123456789abcdef" for c in volume + file_id)):
            raise ValueError("identity must contain a 64-bit volume serial and full 128-bit FileId")


@dataclass(frozen=True)
class VerifiedDirectory:
    canonical_path: str
    identity: FileIdentity
    filesystem_kind: str
    _token: object = field(repr=False, compare=False)

    def require_proof(self) -> None:
        if self._token is not _VERIFIED_DIRECTORY_TOKEN:
            raise FileOrganizationWindowsError("directory identity was not verified by the handle layer")


@dataclass(frozen=True)
class DirectoryEntry:
    name: str
    identity: FileIdentity
    attributes: int
    reparse_tag: int
    is_directory: bool
    size: int
    modified_ns: int


if os.name != "nt":
    class WindowsFileSystem:
        def __init__(self) -> None:
            raise NativeApiUnavailable("file.organize execution requires verified Windows APIs")
else:
    _HANDLE = ctypes.c_void_p
    _INVALID_HANDLE = ctypes.c_void_p(-1).value
    _FILE_LIST_DIRECTORY = 0x00000001
    _FILE_ADD_FILE = 0x00000002
    _FILE_ADD_SUBDIRECTORY = 0x00000004
    _FILE_TRAVERSE = 0x00000020
    _FILE_READ_DATA = 0x00000001
    _FILE_WRITE_DATA = 0x00000002
    _FILE_READ_ATTRIBUTES = 0x00000080
    _DELETE = 0x00010000
    _SYNCHRONIZE = 0x00100000
    _FILE_SHARE_READ = 0x00000001
    _FILE_SHARE_WRITE = 0x00000002
    _FILE_SHARE_DELETE = 0x00000004
    _OPEN_EXISTING = 3
    _FILE_FLAG_BACKUP_SEMANTICS = 0x02000000
    _FILE_FLAG_OPEN_REPARSE_POINT = 0x00200000
    _FILE_ATTRIBUTE_DIRECTORY = 0x10
    _FILE_ATTRIBUTE_REPARSE_POINT = 0x400
    _FILE_ATTRIBUTE_OFFLINE = 0x1000
    _FILE_ATTRIBUTE_RECALL_ON_OPEN = 0x00040000
    _FILE_ATTRIBUTE_PINNED = 0x00080000
    _FILE_ATTRIBUTE_UNPINNED = 0x00100000
    _FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS = 0x00400000
    _SAFE_KNOWN_FILE_ATTRIBUTES = (
        0x00000001 | 0x00000002 | 0x00000004 | _FILE_ATTRIBUTE_DIRECTORY | 0x00000020
        | 0x00000080 | 0x00000100 | 0x00000200 | _FILE_ATTRIBUTE_REPARSE_POINT | 0x00000800
        | _FILE_ATTRIBUTE_OFFLINE | 0x00002000 | 0x00004000 | 0x00008000 | 0x00010000
        | 0x00020000 | _FILE_ATTRIBUTE_RECALL_ON_OPEN | _FILE_ATTRIBUTE_PINNED
        | _FILE_ATTRIBUTE_UNPINNED | _FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS
    )
    _OBJ_CASE_INSENSITIVE = 0x40
    _OBJ_DONT_REPARSE = 0x1000
    _FILE_OPEN = 1
    _FILE_CREATE = 2
    _FILE_DIRECTORY_FILE = 0x00000001
    _FILE_NON_DIRECTORY_FILE = 0x00000040
    _FILE_SYNCHRONOUS_IO_NONALERT = 0x00000020
    _FILE_OPEN_REPARSE_POINT = 0x00200000
    _FILE_ID_INFO_CLASS = 18
    _FILE_STANDARD_INFO_CLASS = 1
    _FILE_ATTRIBUTE_TAG_INFO_CLASS = 9
    _FILE_CASE_SENSITIVE_INFO_CLASS = 23
    _FILE_BASIC_INFO_CLASS = 0
    _FILE_ID_EXTD_DIRECTORY_INFORMATION = 60
    _FILE_RENAME_INFORMATION_CLASS = 10
    _FILE_DISPOSITION_INFORMATION_CLASS = 13
    _STATUS_SUCCESS = 0
    _STATUS_NO_MORE_FILES = ctypes.c_long(0x80000006).value
    _STATUS_OBJECT_NAME_NOT_FOUND = ctypes.c_long(0xC0000034).value
    _STATUS_OBJECT_PATH_NOT_FOUND = ctypes.c_long(0xC000003A).value
    _STATUS_OBJECT_NAME_COLLISION = ctypes.c_long(0xC0000035).value
    _STATUS_NOT_SAME_DEVICE = ctypes.c_long(0xC00000D4).value

    class _FILE_ID_INFO(ctypes.Structure):
        _fields_ = [("VolumeSerialNumber", ctypes.c_ulonglong), ("FileId", ctypes.c_ubyte * 16)]

    class _FILE_ATTRIBUTE_TAG_INFO(ctypes.Structure):
        _fields_ = [("FileAttributes", wintypes.DWORD), ("ReparseTag", wintypes.DWORD)]

    class _FILE_STANDARD_INFO(ctypes.Structure):
        _fields_ = [
            ("AllocationSize", ctypes.c_longlong), ("EndOfFile", ctypes.c_longlong),
            ("NumberOfLinks", wintypes.DWORD), ("DeletePending", wintypes.BOOLEAN),
            ("Directory", wintypes.BOOLEAN),
        ]

    class _FILE_CASE_SENSITIVE_INFO(ctypes.Structure):
        _fields_ = [("Flags", wintypes.ULONG)]

    class _FILE_BASIC_INFO(ctypes.Structure):
        _fields_ = [
            ("CreationTime", ctypes.c_longlong), ("LastAccessTime", ctypes.c_longlong),
            ("LastWriteTime", ctypes.c_longlong), ("ChangeTime", ctypes.c_longlong),
            ("FileAttributes", wintypes.ULONG),
        ]

    class _UNICODE_STRING(ctypes.Structure):
        _fields_ = [("Length", wintypes.USHORT), ("MaximumLength", wintypes.USHORT),
                    ("Buffer", ctypes.c_wchar_p)]

    class _OBJECT_ATTRIBUTES(ctypes.Structure):
        _fields_ = [("Length", wintypes.ULONG), ("RootDirectory", _HANDLE),
                    ("ObjectName", ctypes.POINTER(_UNICODE_STRING)),
                    ("Attributes", wintypes.ULONG), ("SecurityDescriptor", _HANDLE),
                    ("SecurityQualityOfService", _HANDLE)]

    class _IO_STATUS_BLOCK(ctypes.Structure):
        _fields_ = [("Status", ctypes.c_long), ("_padding", wintypes.ULONG),
                    ("Information", ctypes.c_size_t)]

    class _FILE_RENAME_INFORMATION_CLASS10(ctypes.Structure):
        _fields_ = [("ReplaceIfExists", wintypes.BOOLEAN), ("RootDirectory", _HANDLE),
                    ("FileNameLength", wintypes.ULONG), ("FileName", wintypes.WCHAR * 1)]

    class _FILE_RENAME_INFORMATION_CLASS65(ctypes.Structure):
        _fields_ = [("Flags", wintypes.ULONG), ("RootDirectory", _HANDLE),
                    ("FileNameLength", wintypes.ULONG), ("FileName", wintypes.WCHAR * 1)]

    class _FILE_DISPOSITION_INFORMATION(ctypes.Structure):
        _fields_ = [("DeleteFile", wintypes.BOOLEAN)]

    class _FILE_ID_EXTD_DIRECTORY_INFORMATION_HEADER(ctypes.Structure):
        _fields_ = [
            ("NextEntryOffset", wintypes.ULONG), ("FileIndex", wintypes.ULONG),
            ("CreationTime", ctypes.c_longlong), ("LastAccessTime", ctypes.c_longlong),
            ("LastWriteTime", ctypes.c_longlong), ("ChangeTime", ctypes.c_longlong),
            ("EndOfFile", ctypes.c_longlong), ("AllocationSize", ctypes.c_longlong),
            ("FileAttributes", wintypes.ULONG), ("FileNameLength", wintypes.ULONG),
            ("EaSize", wintypes.ULONG), ("ReparsePointTag", wintypes.ULONG),
            ("FileId", ctypes.c_ubyte * 16),
        ]

    if ctypes.sizeof(ctypes.c_void_p) != 8 or ctypes.sizeof(ctypes.c_wchar) != 2:
        _ABI_SUPPORTED = False
    else:
        _ABI_SUPPORTED = (
            _FILE_RENAME_INFORMATION_CLASS10.RootDirectory.offset == 8
            and _FILE_RENAME_INFORMATION_CLASS10.FileNameLength.offset == 16
            and _FILE_RENAME_INFORMATION_CLASS10.FileName.offset == 20
            and _FILE_RENAME_INFORMATION_CLASS65.Flags.offset == 0
            and _FILE_RENAME_INFORMATION_CLASS65.RootDirectory.offset == 8
        )

    class _OwnedHandle:
        def __init__(self, value: int, label: str, close_fn: object) -> None:
            if value in (0, None, _INVALID_HANDLE):
                raise FileOrganizationWindowsError("invalid native handle")
            self.value = int(value)
            self.label = label
            self._close_fn = close_fn
            self._attempted = False
            self._closed = False
            self._lock = threading.Lock()

        @property
        def closed(self) -> bool:
            return self._closed

        def close(self) -> None:
            with self._lock:
                if self._attempted:
                    if self._closed:
                        return
                    raise FileHandleReleaseError(
                        f"{self.label} CloseHandle outcome remains unknown", outcome_unknown=True
                    )
                self._attempted = True
                ok = bool(self._close_fn(_HANDLE(self.value)))
                if not ok:
                    error = ctypes.get_last_error()
                    PROCESS_SAFETY_LATCH.trip(f"{self.label} CloseHandle failed ({error})")
                    raise FileHandleReleaseError(
                        f"{self.label} CloseHandle failed; handle was not retried",
                        winerror=error, outcome_unknown=True,
                    )
                self._closed = True

        def __enter__(self) -> "_OwnedHandle":
            PROCESS_SAFETY_LATCH.require_clear()
            return self

        def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
            try:
                self.close()
            except BaseException as close_error:
                if exc is not None:
                    raise close_error from exc
                raise

    class DirectoryHandleChain:
        def __init__(self, path: str, handles: list[_OwnedHandle], leaf: _OwnedHandle,
                     verified: VerifiedDirectory, fs: "WindowsFileSystem") -> None:
            self.path = path
            self.handles = handles
            self.handle = leaf
            self.verified = verified
            self._fs = fs
            self._closed = False

        def close(self) -> None:
            if self._closed:
                return
            errors: list[BaseException] = []
            for handle in reversed(self.handles):
                try:
                    handle.close()
                except BaseException as exc:
                    errors.append(exc)
            self._closed = all(h.closed for h in self.handles)
            if errors:
                raise errors[0]

        def __enter__(self) -> "DirectoryHandleChain":
            PROCESS_SAFETY_LATCH.require_clear()
            return self

        def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
            try:
                self.close()
            except BaseException as close_error:
                if exc is not None:
                    raise close_error from exc
                raise

    class WindowsFileSystem:
        """Handle-relative local NTFS operations; class 65 is deliberately disabled."""

        def __init__(self) -> None:
            if not _ABI_SUPPORTED:
                raise NativeApiUnavailable("unsupported process ABI for verified rename structure")
            self.kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            self.ntdll = ctypes.WinDLL("ntdll")
            self._bind_apis()

        def _bind_apis(self) -> None:
            k = self.kernel32
            k.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                                      _HANDLE, wintypes.DWORD, wintypes.DWORD, _HANDLE]
            k.CreateFileW.restype = _HANDLE
            k.CloseHandle.argtypes = [_HANDLE]
            k.CloseHandle.restype = wintypes.BOOL
            k.GetDriveTypeW.argtypes = [wintypes.LPCWSTR]
            k.GetDriveTypeW.restype = wintypes.UINT
            k.GetVolumeInformationW.argtypes = [wintypes.LPCWSTR, wintypes.LPWSTR,
                wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), ctypes.POINTER(wintypes.DWORD),
                ctypes.POINTER(wintypes.DWORD), wintypes.LPWSTR, wintypes.DWORD]
            k.GetVolumeInformationW.restype = wintypes.BOOL
            k.GetDiskFreeSpaceExW.argtypes = [wintypes.LPCWSTR,
                                              ctypes.POINTER(ctypes.c_ulonglong),
                                              ctypes.POINTER(ctypes.c_ulonglong),
                                              ctypes.POINTER(ctypes.c_ulonglong)]
            k.GetDiskFreeSpaceExW.restype = wintypes.BOOL
            k.GetFileInformationByHandleEx.argtypes = [_HANDLE, ctypes.c_int, _HANDLE, wintypes.DWORD]
            k.GetFileInformationByHandleEx.restype = wintypes.BOOL
            k.GetFileType.argtypes = [_HANDLE]
            k.GetFileType.restype = wintypes.DWORD
            k.ReadFile.argtypes = [_HANDLE, _HANDLE, wintypes.DWORD,
                                   ctypes.POINTER(wintypes.DWORD), _HANDLE]
            k.ReadFile.restype = wintypes.BOOL
            k.WriteFile.argtypes = [_HANDLE, _HANDLE, wintypes.DWORD,
                                    ctypes.POINTER(wintypes.DWORD), _HANDLE]
            k.WriteFile.restype = wintypes.BOOL
            k.FlushFileBuffers.argtypes = [_HANDLE]
            k.FlushFileBuffers.restype = wintypes.BOOL
            k.SetFilePointerEx.argtypes = [_HANDLE, ctypes.c_longlong,
                                           ctypes.POINTER(ctypes.c_longlong), wintypes.DWORD]
            k.SetFilePointerEx.restype = wintypes.BOOL
            self.ntdll.NtCreateFile.restype = ctypes.c_long
            self.ntdll.NtCreateFile.argtypes = [
                ctypes.POINTER(_HANDLE), wintypes.ULONG, ctypes.POINTER(_OBJECT_ATTRIBUTES),
                ctypes.POINTER(_IO_STATUS_BLOCK), ctypes.c_void_p, wintypes.ULONG,
                wintypes.ULONG, wintypes.ULONG, wintypes.ULONG, ctypes.c_void_p, wintypes.ULONG,
            ]
            self.ntdll.NtSetInformationFile.restype = ctypes.c_long
            self.ntdll.NtSetInformationFile.argtypes = [
                _HANDLE, ctypes.POINTER(_IO_STATUS_BLOCK), ctypes.c_void_p,
                wintypes.ULONG, wintypes.ULONG,
            ]
            self.ntdll.NtQueryDirectoryFile.restype = ctypes.c_long
            self.ntdll.NtQueryDirectoryFile.argtypes = [
                _HANDLE, _HANDLE, ctypes.c_void_p, ctypes.c_void_p,
                ctypes.POINTER(_IO_STATUS_BLOCK), ctypes.c_void_p, wintypes.ULONG,
                wintypes.ULONG, wintypes.BOOLEAN, ctypes.POINTER(_UNICODE_STRING), wintypes.BOOLEAN,
            ]
            self.ntdll.RtlNtStatusToDosError.argtypes = [wintypes.ULONG]
            self.ntdll.RtlNtStatusToDosError.restype = wintypes.ULONG

        @staticmethod
        def _check_component(name: str) -> str:
            if (not name or name in {".", ".."} or "\x00" in name
                    or any(ch in name for ch in '<>:"/\\|?*')
                    or any(ord(ch) < 32 for ch in name)
                    or len(name.encode("utf-16-le")) // 2 > 255
                    or name.endswith((" ", "."))):
                raise FileOrganizationWindowsError("invalid single path component")
            stem = name.split(".", 1)[0].upper()
            if stem in {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)),
                        *(f"LPT{i}" for i in range(1, 10))}:
                raise FileOrganizationWindowsError("reserved Windows file name")
            return name

        @classmethod
        def _split_absolute_local_path(cls, path: str) -> tuple[str, tuple[str, ...], str]:
            if (not isinstance(path, str) or not path or "/" in path
                    or len(path.encode("utf-16-le")) // 2 > 30000
                    or path.startswith(("\\\\", "//"))):
                raise FileOrganizationWindowsError("UNC and device paths are not supported")
            normalized_input = path.replace("/", "\\")
            drive, tail = ntpath.splitdrive(normalized_input)
            if not drive or len(drive) != 2 or drive[1] != ":" or not tail.startswith("\\"):
                raise FileOrganizationWindowsError("an absolute local drive path is required")
            if normalized_input.startswith("\\\\?\\") or normalized_input.startswith("\\\\.\\"):
                raise FileOrganizationWindowsError("device namespace paths are not supported")
            raw_parts = tail.split("\\")[1:]
            if raw_parts and raw_parts[-1] == "":
                raw_parts.pop()
            if any(not part for part in raw_parts):
                raise FileOrganizationWindowsError("empty path component is not supported")
            parts = tuple(cls._check_component(part) for part in raw_parts)
            return drive.upper(), parts, drive.upper() + "\\" + "\\".join(parts)

        def _nt_error(self, status: int, message: str, *, outcome_unknown: bool = False) -> FileOrganizationWindowsError:
            status_u = status & 0xFFFFFFFF
            try:
                mapped = int(self.ntdll.RtlNtStatusToDosError(status_u))
                if mapped == 317:  # ERROR_MR_MID_NOT_FOUND
                    mapped = None
            except Exception:
                mapped = None
            suffix = f" (NTSTATUS=0x{status_u:08X}"
            if mapped is not None:
                suffix += f", Win32={mapped}"
            suffix += ")"
            return FileOrganizationWindowsError(message + suffix, ntstatus=status_u,
                                                 winerror=mapped, outcome_unknown=outcome_unknown)

        def _check_nt(self, status: int, message: str, *, outcome_unknown: bool = False) -> None:
            if status < 0:
                raise self._nt_error(status, message, outcome_unknown=outcome_unknown)

        def _check_sync_result(self, status: int, iosb: object, message: str,
                               *, outcome_unknown: bool = True) -> None:
            """Require a synchronous native return and IOSB to agree exactly."""
            self._check_nt(status, message, outcome_unknown=outcome_unknown)
            final_status = int(getattr(iosb, "Status"))
            if status == 0x00000103 or final_status != status:
                raise self._nt_error(final_status,
                    message + "; completion status did not match synchronous return",
                    outcome_unknown=outcome_unknown)

        def _query_info(self, handle: _OwnedHandle, info_class: int, structure: ctypes.Structure) -> ctypes.Structure:
            buffer = ctypes.byref(structure)
            ok = self.kernel32.GetFileInformationByHandleEx(
                _HANDLE(handle.value), info_class, buffer, ctypes.sizeof(structure)
            )
            if not ok:
                error = ctypes.get_last_error()
                raise FileOrganizationWindowsError("handle information query failed",
                                                   winerror=error, outcome_unknown=True)
            return structure

        def identity(self, handle: _OwnedHandle) -> FileIdentity:
            PROCESS_SAFETY_LATCH.require_clear()
            info = self._query_info(handle, _FILE_ID_INFO_CLASS, _FILE_ID_INFO())
            return FileIdentity(f"{info.VolumeSerialNumber:016x}", bytes(info.FileId).hex())

        def _attributes(self, handle: _OwnedHandle) -> _FILE_ATTRIBUTE_TAG_INFO:
            info = self._query_info(handle, _FILE_ATTRIBUTE_TAG_INFO_CLASS,
                                    _FILE_ATTRIBUTE_TAG_INFO())  # type: ignore[assignment]
            attributes = int(info.FileAttributes)
            if attributes & ~_SAFE_KNOWN_FILE_ATTRIBUTES:
                raise FileOrganizationWindowsError("file system returned unknown attributes", outcome_unknown=True)
            if attributes & (_FILE_ATTRIBUTE_REPARSE_POINT | _FILE_ATTRIBUTE_OFFLINE
                             | _FILE_ATTRIBUTE_RECALL_ON_OPEN | _FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS
                             | _FILE_ATTRIBUTE_PINNED | _FILE_ATTRIBUTE_UNPINNED):
                raise FileOrganizationWindowsError("reparse, cloud, or uncertain file is not supported")
            return info

        def _standard(self, handle: _OwnedHandle) -> _FILE_STANDARD_INFO:
            return self._query_info(handle, _FILE_STANDARD_INFO_CLASS,
                                    _FILE_STANDARD_INFO())  # type: ignore[return-value]

        def _basic(self, handle: _OwnedHandle) -> _FILE_BASIC_INFO:
            return self._query_info(handle, _FILE_BASIC_INFO_CLASS,
                                    _FILE_BASIC_INFO())  # type: ignore[return-value]

        @staticmethod
        def _mtime_ns(filetime_100ns: int) -> int:
            return (int(filetime_100ns) - _FILETIME_TO_UNIX_EPOCH_100NS) * 100

        def directory_case_sensitive(self, handle: _OwnedHandle) -> bool:
            info = self._query_info(handle, _FILE_CASE_SENSITIVE_INFO_CLASS,
                                    _FILE_CASE_SENSITIVE_INFO())
            flags = int(info.Flags)
            if flags & ~0x1:
                raise FileOrganizationWindowsError("directory case-sensitivity flags are unknown",
                                                   outcome_unknown=True)
            return bool(flags & 0x1)

        def file_facts(self, handle: _OwnedHandle) -> dict[str, int]:
            basic = self._basic(handle)
            standard = self._standard(handle)
            if standard.Directory or standard.DeletePending or standard.NumberOfLinks != 1:
                raise FileOrganizationWindowsError("file type or hard-link state is not supported")
            return {"size": int(standard.EndOfFile),
                    "modified_ns": self._mtime_ns(int(basic.LastWriteTime)),
                    "number_of_links": int(standard.NumberOfLinks)}

        def _open_root(self, drive: str, leaf_access: int = 0) -> tuple[_OwnedHandle, str, FileIdentity]:
            root_path = drive + "\\"
            if self.kernel32.GetDriveTypeW(root_path) != 3:  # DRIVE_FIXED
                raise FileOrganizationWindowsError("only fixed local volumes are supported")
            handle_value = self.kernel32.CreateFileW(
                root_path, _FILE_LIST_DIRECTORY | _FILE_READ_ATTRIBUTES | _FILE_TRAVERSE
                | _SYNCHRONIZE | leaf_access,
                _FILE_SHARE_READ | _FILE_SHARE_WRITE, None, _OPEN_EXISTING,
                _FILE_FLAG_BACKUP_SEMANTICS | _FILE_FLAG_OPEN_REPARSE_POINT, None,
            )
            if handle_value in (None, _INVALID_HANDLE):
                raise FileOrganizationWindowsError("local volume root open failed",
                                                   winerror=ctypes.get_last_error())
            handle = _OwnedHandle(handle_value, "volume-root", self.kernel32.CloseHandle)
            try:
                fs_name = ctypes.create_unicode_buffer(64)
                serial = wintypes.DWORD()
                max_component = wintypes.DWORD()
                flags = wintypes.DWORD()
                if not self.kernel32.GetVolumeInformationW(root_path, None, 0, ctypes.byref(serial),
                                                           ctypes.byref(max_component), ctypes.byref(flags),
                                                           fs_name, len(fs_name)):
                    raise FileOrganizationWindowsError("volume information is unavailable",
                                                       winerror=ctypes.get_last_error())
                filesystem = fs_name.value.upper()
                if filesystem != "NTFS":
                    raise FileOrganizationWindowsError("only verified local NTFS is supported")
                tag = self._attributes(handle)
                if (tag.FileAttributes & (_FILE_ATTRIBUTE_DIRECTORY | _FILE_ATTRIBUTE_REPARSE_POINT
                                          | _FILE_ATTRIBUTE_OFFLINE | _FILE_ATTRIBUTE_RECALL_ON_OPEN
                                          | _FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS)) != _FILE_ATTRIBUTE_DIRECTORY:
                    raise FileOrganizationWindowsError("volume root is not a safe ordinary directory")
                identity = self.identity(handle)
                self.directory_case_sensitive(handle)
            except BaseException as original_error:
                try:
                    handle.close()
                except BaseException as close_error:
                    raise close_error from original_error
                raise
            return handle, filesystem, identity

        def _open_relative(self, parent: _OwnedHandle, name: str, desired_access: int,
                           share: int, disposition: int, options: int,
                           *, label: str) -> _OwnedHandle:
            PROCESS_SAFETY_LATCH.require_clear()
            name = self._check_component(name)
            storage = ctypes.create_unicode_buffer(name)
            name_bytes = len(name.encode("utf-16-le"))
            us = _UNICODE_STRING(name_bytes, name_bytes + 2, ctypes.cast(storage, ctypes.c_wchar_p))
            oa = _OBJECT_ATTRIBUTES(ctypes.sizeof(_OBJECT_ATTRIBUTES), _HANDLE(parent.value),
                                    ctypes.pointer(us), _OBJ_CASE_INSENSITIVE | _OBJ_DONT_REPARSE,
                                    None, None)
            iosb = _IO_STATUS_BLOCK()
            out = _HANDLE()
            status = int(self.ntdll.NtCreateFile(
                ctypes.byref(out), desired_access, ctypes.byref(oa), ctypes.byref(iosb),
                None, 0, share, disposition, options, None, 0,
            ))
            if status < 0:
                original_error = self._nt_error(status, "handle-relative component open failed")
                if out.value:
                    orphan = _OwnedHandle(out.value, label + "-failed-open", self.kernel32.CloseHandle)
                    try:
                        orphan.close()
                    except BaseException as close_error:
                        raise close_error from original_error
                raise original_error
            if not out.value:
                raise FileOrganizationWindowsError("native open returned no handle", outcome_unknown=True)
            self._check_sync_result(status, iosb, "handle-relative component open completion mismatch")
            return _OwnedHandle(out.value, label, self.kernel32.CloseHandle)

        def open_directory(self, path: str, expected: FileIdentity | None = None,
                           *, leaf_access: int | None = None) -> "DirectoryHandleChain":
            PROCESS_SAFETY_LATCH.require_clear()
            drive, parts, canonical = self._split_absolute_local_path(path)
            root, filesystem, _root_identity = self._open_root(
                drive, leaf_access if not parts and leaf_access is not None else 0
            )
            handles = [root]
            parent = root
            try:
                for index, part in enumerate(parts):
                    final = index == len(parts) - 1
                    access = (_FILE_LIST_DIRECTORY | _FILE_TRAVERSE | _FILE_READ_ATTRIBUTES | _SYNCHRONIZE)
                    if final and leaf_access is not None:
                        access |= leaf_access
                    child = self._open_relative(
                        parent, part, access, _FILE_SHARE_READ | _FILE_SHARE_WRITE, _FILE_OPEN,
                        _FILE_DIRECTORY_FILE | _FILE_OPEN_REPARSE_POINT | _FILE_SYNCHRONOUS_IO_NONALERT,
                        label="directory-component",
                    )
                    handles.append(child)
                    tag = self._attributes(child)
                    if (tag.FileAttributes & (_FILE_ATTRIBUTE_DIRECTORY | _FILE_ATTRIBUTE_REPARSE_POINT
                                              | _FILE_ATTRIBUTE_OFFLINE | _FILE_ATTRIBUTE_RECALL_ON_OPEN
                                              | _FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS)) != _FILE_ATTRIBUTE_DIRECTORY:
                        raise FileOrganizationWindowsError("directory component is not a safe ordinary directory")
                    parent = child
                identity = self.identity(parent)
                if expected is not None and identity != expected:
                    raise FileOrganizationWindowsError("directory identity changed", outcome_unknown=True)
                # Require the case-sensitivity information API; inability to
                # establish it is not treated as a safe default.
                self.directory_case_sensitive(parent)
                verified = VerifiedDirectory(canonical, identity, filesystem, _VERIFIED_DIRECTORY_TOKEN)
                return DirectoryHandleChain(canonical, handles, parent, verified, self)
            except Exception as original_error:
                close_errors: list[BaseException] = []
                for handle in reversed(handles):
                    try:
                        handle.close()
                    except BaseException as close_error:
                        close_errors.append(close_error)
                if close_errors:
                    raise close_errors[0] from original_error
                raise

        def open_directory_relative(self, root: "DirectoryHandleChain", parts: tuple[str, ...],
                                    expected: FileIdentity | None = None,
                                    *, leaf_access: int | None = None) -> "DirectoryHandleChain":
            """Open descendants from an already verified root handle, one component at a time.

            The returned chain owns only descendant handles. The caller must keep
            ``root`` alive until this chain is closed.
            """
            PROCESS_SAFETY_LATCH.require_clear()
            if root._closed or root._fs is not self or not parts:
                raise FileOrganizationWindowsError("relative directory root or components are invalid")
            if any(type(part) is not str for part in parts):
                raise FileOrganizationWindowsError("relative directory components are invalid")
            handles: list[_OwnedHandle] = []
            parent = root.handle
            try:
                for index, part in enumerate(parts):
                    final = index == len(parts) - 1
                    access = _FILE_LIST_DIRECTORY | _FILE_TRAVERSE | _FILE_READ_ATTRIBUTES | _SYNCHRONIZE
                    if final and leaf_access is not None:
                        access |= leaf_access
                    child = self._open_relative(
                        parent, part, access, _FILE_SHARE_READ | _FILE_SHARE_WRITE, _FILE_OPEN,
                        _FILE_DIRECTORY_FILE | _FILE_OPEN_REPARSE_POINT | _FILE_SYNCHRONOUS_IO_NONALERT,
                        label="relative-directory-component",
                    )
                    handles.append(child)
                    tag = self._attributes(child)
                    if (tag.FileAttributes & (_FILE_ATTRIBUTE_DIRECTORY | _FILE_ATTRIBUTE_REPARSE_POINT
                                              | _FILE_ATTRIBUTE_OFFLINE | _FILE_ATTRIBUTE_RECALL_ON_OPEN
                                              | _FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS)) != _FILE_ATTRIBUTE_DIRECTORY:
                        raise FileOrganizationWindowsError("relative directory is not a safe ordinary directory")
                    parent = child
                identity = self.identity(parent)
                if expected is not None and identity != expected:
                    raise FileOrganizationWindowsError("relative directory identity changed", outcome_unknown=True)
                self.directory_case_sensitive(parent)
                canonical = root.path.rstrip("\\") + "\\" + "\\".join(parts)
                verified = VerifiedDirectory(canonical, identity, root.verified.filesystem_kind,
                                             _VERIFIED_DIRECTORY_TOKEN)
                return DirectoryHandleChain(canonical, handles, parent, verified, self)
            except BaseException as original_error:
                close_errors: list[BaseException] = []
                for handle in reversed(handles):
                    try:
                        handle.close()
                    except BaseException as close_error:
                        close_errors.append(close_error)
                if close_errors:
                    raise close_errors[0] from original_error
                raise

        def volume_free_bytes(self, directory: "DirectoryHandleChain") -> int:
            """Return caller-available bytes for the verified local volume containing a directory."""
            PROCESS_SAFETY_LATCH.require_clear()
            if directory._closed or directory._fs is not self:
                raise FileOrganizationWindowsError("destination directory handle is not available")
            if not directory.handles or directory.handles[0].label != "volume-root":
                raise FileOrganizationWindowsError("destination directory has no verified volume-root handle")
            drive, _, _ = self._split_absolute_local_path(directory.path)
            volume_root = drive + "\\"
            root_handle = directory.handles[0]
            root_identity = self.identity(root_handle)
            if (root_identity.volume_serial_hex != directory.verified.identity.volume_serial_hex
                    or self.identity(directory.handle) != directory.verified.identity):
                raise FileOrganizationWindowsError("destination directory identity changed", outcome_unknown=True)
            available = ctypes.c_ulonglong()
            # Query the fixed local-volume root represented by the still-open
            # verified root handle. A replaceable leaf path must not select a
            # different volume for this preflight fact.
            if not self.kernel32.GetDiskFreeSpaceExW(volume_root, ctypes.byref(available), None, None):
                raise FileOrganizationWindowsError("destination volume space could not be verified",
                                                   winerror=ctypes.get_last_error())
            if (self.identity(root_handle) != root_identity
                    or self.identity(directory.handle) != directory.verified.identity):
                raise FileOrganizationWindowsError("destination directory identity changed during space check",
                                                   outcome_unknown=True)
            return int(available.value)

        def verify_directory(self, path: str, expected: FileIdentity | None = None) -> VerifiedDirectory:
            chain = self.open_directory(path, expected)
            verified = chain.verified
            chain.close()
            return verified

        def enumerate_directory(self, directory: DirectoryHandleChain) -> tuple[DirectoryEntry, ...]:
            PROCESS_SAFETY_LATCH.require_clear()
            if directory._closed:
                raise FileOrganizationWindowsError("directory handle chain is closed")
            entries: list[DirectoryEntry] = []
            buffer_size = 1024 * 1024
            buffer = ctypes.create_string_buffer(buffer_size)
            restart = True
            while True:
                iosb = _IO_STATUS_BLOCK()
                status = int(self.ntdll.NtQueryDirectoryFile(
                    _HANDLE(directory.handle.value), None, None, None, ctypes.byref(iosb),
                    ctypes.byref(buffer), buffer_size, _FILE_ID_EXTD_DIRECTORY_INFORMATION,
                    False, None, bool(restart),
                ))
                restart = False
                if status == _STATUS_NO_MORE_FILES:
                    if int(iosb.Status) != status:
                        raise self._nt_error(int(iosb.Status),
                            "directory enumeration completion status mismatch", outcome_unknown=True)
                    break
                self._check_sync_result(status, iosb, "handle-relative directory enumeration failed")
                used = int(iosb.Information)
                offset = 0
                if used <= 0 or used > buffer_size:
                    raise FileOrganizationWindowsError("directory enumeration returned invalid buffer length",
                                                       outcome_unknown=True)
                raw = ctypes.string_at(ctypes.addressof(buffer), used)
                while offset < used:
                    header_size = _FILE_ID_EXTD_DIRECTORY_INFORMATION_HEADER.FileId.offset + 16
                    name_offset = header_size
                    if used - offset < name_offset:
                        raise FileOrganizationWindowsError("truncated extended directory entry",
                                                           outcome_unknown=True)
                    header = _FILE_ID_EXTD_DIRECTORY_INFORMATION_HEADER.from_buffer_copy(
                        raw[offset:offset + header_size]
                    )
                    next_offset = int(header.NextEntryOffset)
                    attrs = int(header.FileAttributes)
                    name_length = int(header.FileNameLength)
                    reparse_tag = int(header.ReparsePointTag)
                    file_id = bytes(header.FileId)
                    if attrs & ~_SAFE_KNOWN_FILE_ATTRIBUTES:
                        raise FileOrganizationWindowsError("directory entry has unknown attributes",
                                                           outcome_unknown=True)
                    if name_length % 2 or name_length > used - offset - name_offset:
                        raise FileOrganizationWindowsError("invalid UTF-16 directory entry length",
                                                           outcome_unknown=True)
                    name = raw[offset + name_offset:offset + name_offset + name_length].decode("utf-16-le", errors="strict")
                    if name not in {".", ".."}:
                        self._check_component(name)
                        if attrs & (_FILE_ATTRIBUTE_OFFLINE | _FILE_ATTRIBUTE_RECALL_ON_OPEN
                                    | _FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS | _FILE_ATTRIBUTE_PINNED
                                    | _FILE_ATTRIBUTE_UNPINNED):
                            raise FileOrganizationWindowsError("directory contains an unsupported cloud-state object",
                                                               outcome_unknown=True)
                        entries.append(DirectoryEntry(name,
                            FileIdentity(directory.verified.identity.volume_serial_hex, file_id.hex()),
                            attrs, reparse_tag, bool(attrs & _FILE_ATTRIBUTE_DIRECTORY),
                            int(header.EndOfFile), self._mtime_ns(int(header.LastWriteTime))))
                        if len(entries) > 100_000:
                            raise FileOrganizationWindowsError("directory entry limit exceeded", outcome_unknown=True)
                    if next_offset == 0:
                        break
                    if next_offset < name_offset or next_offset % 8 != 0 or offset + next_offset > used:
                        raise FileOrganizationWindowsError("invalid directory entry chain",
                                                           outcome_unknown=True)
                    offset += next_offset
                if used == 0:
                    break
            return tuple(entries)

        def open_file(self, parent: DirectoryHandleChain, name: str, expected: FileIdentity | None,
                      access: int, *, share: int = _FILE_SHARE_READ) -> _OwnedHandle:
            handle = self._open_relative(
                # FILE_SYNCHRONOUS_IO_NONALERT requires SYNCHRONIZE even for
                # metadata-only handles that otherwise request only attributes.
                parent.handle, name, access | _SYNCHRONIZE, share, _FILE_OPEN,
                _FILE_NON_DIRECTORY_FILE | _FILE_OPEN_REPARSE_POINT | _FILE_SYNCHRONOUS_IO_NONALERT,
                label="file-object",
            )
            try:
                tag = self._attributes(handle)
                if tag.FileAttributes & (_FILE_ATTRIBUTE_DIRECTORY | _FILE_ATTRIBUTE_REPARSE_POINT
                                         | _FILE_ATTRIBUTE_OFFLINE | _FILE_ATTRIBUTE_RECALL_ON_OPEN
                                         | _FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS):
                    raise FileOrganizationWindowsError("source file is not an ordinary available file")
                if expected is not None and self.identity(handle) != expected:
                    raise FileOrganizationWindowsError("file identity changed", outcome_unknown=True)
                standard = self._standard(handle)
                if standard.Directory or standard.DeletePending or standard.NumberOfLinks != 1:
                    raise FileOrganizationWindowsError("directory, deleting, or multiply linked file rejected")
                if tag.FileAttributes & (_FILE_ATTRIBUTE_OFFLINE | _FILE_ATTRIBUTE_RECALL_ON_OPEN
                                         | _FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS):
                    raise FileOrganizationWindowsError("cloud or recall file rejected")
                return handle
            except Exception as original_error:
                try:
                    handle.close()
                except Exception as close_error:
                    raise close_error from original_error
                raise

        def _set_rename(self, file_handle: _OwnedHandle, target_parent: DirectoryHandleChain,
                        target_name: str, *, same_directory: bool = False) -> None:
            target_name = self._check_component(target_name)
            encoded = target_name.encode("utf-16-le")
            base_size = _FILE_RENAME_INFORMATION_CLASS10.FileName.offset
            buffer_length = max(
                base_size + len(encoded),
                ctypes.sizeof(_FILE_RENAME_INFORMATION_CLASS10) + len(encoded),
            )
            raw = ctypes.create_string_buffer(buffer_length)
            info = ctypes.cast(raw, ctypes.POINTER(_FILE_RENAME_INFORMATION_CLASS10)).contents
            info.ReplaceIfExists = 0
            # FILE_RENAME_INFORMATION requires RootDirectory=NULL for an
            # in-place rename. A relative target-directory handle is used
            # only when the source is moving across directory entries.
            info.RootDirectory = None if same_directory else _HANDLE(target_parent.handle.value)
            info.FileNameLength = len(encoded)
            ctypes.memmove(ctypes.addressof(raw) + base_size, encoded, len(encoded))
            source_type = int(self.kernel32.GetFileType(_HANDLE(file_handle.value)))
            target_type = int(self.kernel32.GetFileType(_HANDLE(target_parent.handle.value)))
            if source_type != 1 or target_type != 1:
                raise FileOrganizationWindowsError("rename source or target handle is not a valid disk handle",
                                                   winerror=ctypes.get_last_error(), outcome_unknown=True)
            iosb = _IO_STATUS_BLOCK()
            status = int(self.ntdll.NtSetInformationFile(
                _HANDLE(file_handle.value), ctypes.byref(iosb), ctypes.byref(raw),
                buffer_length, _FILE_RENAME_INFORMATION_CLASS,
            ))
            try:
                self._check_sync_result(status, iosb, "no-overwrite handle-relative rename failed",
                                        outcome_unknown=True)
            except FileOrganizationWindowsError as exc:
                setattr(exc, "handle_diagnostics", {
                    "source_get_file_type": source_type,
                    "target_get_file_type": target_type,
                    "target_handle_matches_root_field": int(info.RootDirectory or 0)
                    == target_parent.handle.value,
                    "root_directory_offset": _FILE_RENAME_INFORMATION_CLASS10.RootDirectory.offset,
                    "filename_length_offset": _FILE_RENAME_INFORMATION_CLASS10.FileNameLength.offset,
                    "filename_offset": base_size,
                    "filename_length_bytes": len(encoded),
                    "buffer_length": buffer_length,
                    "buffer_prefix_hex": bytes(raw[:base_size]).hex(),
                })
                raise

        def move_same_volume(self, source_parent: DirectoryHandleChain, source_name: str,
                             source_identity: FileIdentity, target_parent: DirectoryHandleChain,
                             target_name: str, *, expected_size: int | None = None,
                             expected_modified_ns: int | None = None,
                             progress_callback: Callable[[str, dict[str, object]], None] | None = None
                             ) -> FileIdentity:
            PROCESS_SAFETY_LATCH.require_clear()
            if source_parent.verified.identity == target_parent.verified.identity:
                raise FileOrganizationWindowsError("same-parent rename is prohibited by FILE-CORE03")
            if source_identity.volume_serial_hex != target_parent.verified.identity.volume_serial_hex:
                raise FileOrganizationWindowsError("same-volume move requested across volumes")
            with self.open_file(source_parent, source_name, source_identity,
                                _DELETE | _FILE_READ_ATTRIBUTES | _SYNCHRONIZE) as source:
                facts = self.file_facts(source)
                if ((expected_size is not None and facts["size"] != expected_size)
                        or (expected_modified_ns is not None
                            and facts["modified_ns"] != expected_modified_ns)):
                    raise FileOrganizationWindowsError("source metadata changed after confirmation")
                self._set_rename(source, target_parent, target_name)
                moved = {"state": "unknown", "side_effect": "same_volume_move_published",
                         "identity": source_identity}
                if progress_callback is not None:
                    try:
                        progress_callback("same_volume_move_published", moved)
                    except BaseException as exc:
                        raise FileOrganizationWindowsError(
                            "move occurred but its durable progress record is uncertain",
                            outcome_unknown=True, operation_result=moved,
                        ) from exc
                try:
                    opened_target = self.open_file(target_parent, target_name, source_identity,
                                                   _FILE_READ_ATTRIBUTES | _SYNCHRONIZE)
                    try:
                        actual = self.identity(opened_target)
                        actual_facts = self.file_facts(opened_target)
                        if (actual != source_identity
                                or (expected_size is not None and actual_facts["size"] != expected_size)
                                or (expected_modified_ns is not None
                                    and actual_facts["modified_ns"] != expected_modified_ns)):
                            raise FileOrganizationWindowsError("published target identity mismatch",
                                                               outcome_unknown=True)
                    finally:
                        opened_target.close()
                    if not self._confirm_absent(source_parent, source_name):
                        raise FileOrganizationWindowsError(
                            "source name remains after move; outcome requires review", outcome_unknown=True
                        )
                except BaseException as exc:
                    if not getattr(exc, "operation_result", None):
                        setattr(exc, "operation_result", moved)
                    setattr(exc, "outcome_unknown", True)
                    raise
                return source_identity

        def create_directory(self, parent: DirectoryHandleChain, leaf: str) -> tuple[_OwnedHandle, FileIdentity]:
            PROCESS_SAFETY_LATCH.require_clear()
            leaf = self._check_component(leaf)
            child = self._open_relative(
                parent.handle, leaf,
                _FILE_LIST_DIRECTORY | _FILE_TRAVERSE | _FILE_READ_ATTRIBUTES | _SYNCHRONIZE,
                _FILE_SHARE_READ | _FILE_SHARE_WRITE, _FILE_CREATE,
                _FILE_DIRECTORY_FILE | _FILE_OPEN_REPARSE_POINT | _FILE_SYNCHRONOUS_IO_NONALERT,
                label="created-directory",
            )
            try:
                tag = self._attributes(child)
                if (tag.FileAttributes & (_FILE_ATTRIBUTE_DIRECTORY | _FILE_ATTRIBUTE_REPARSE_POINT
                                          | _FILE_ATTRIBUTE_OFFLINE | _FILE_ATTRIBUTE_RECALL_ON_OPEN
                                          | _FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS)) != _FILE_ATTRIBUTE_DIRECTORY:
                    raise FileOrganizationWindowsError("created directory is not a safe ordinary directory",
                                                       outcome_unknown=True)
                identity = self.identity(child)
                self._query_info(child, _FILE_CASE_SENSITIVE_INFO_CLASS, _FILE_CASE_SENSITIVE_INFO())
                return child, identity
            except BaseException as original_error:
                try:
                    child.close()
                except BaseException as close_error:
                    raise close_error from original_error
                if isinstance(original_error, FileOrganizationWindowsError):
                    raise FileOrganizationWindowsError(
                        str(original_error), ntstatus=original_error.ntstatus,
                        winerror=original_error.winerror, outcome_unknown=True,
                    ) from original_error
                raise FileOrganizationWindowsError(
                    "directory was created but its identity could not be fully verified",
                    outcome_unknown=True,
                ) from original_error

        def create_temp_file(self, parent: DirectoryHandleChain) -> tuple[str, _OwnedHandle, FileIdentity]:
            PROCESS_SAFETY_LATCH.require_clear()
            for _ in range(8):
                name = ".zd-org-tmp-" + secrets.token_hex(16) + ".partial"
                try:
                    handle = self._open_relative(
                        parent.handle, name,
                        _FILE_READ_DATA | _FILE_WRITE_DATA | _FILE_READ_ATTRIBUTES | _DELETE | _SYNCHRONIZE,
                        0, _FILE_CREATE,
                        _FILE_NON_DIRECTORY_FILE | _FILE_OPEN_REPARSE_POINT | _FILE_SYNCHRONOUS_IO_NONALERT,
                        label="operation-temp-file",
                    )
                    try:
                        identity = self.identity(handle)
                    except BaseException as original_error:
                        try:
                            handle.close()
                        except BaseException as close_error:
                            raise close_error from original_error
                        raise FileOrganizationWindowsError(
                            "temporary file identity could not be confirmed", outcome_unknown=True
                        ) from original_error
                    return name, handle, identity
                except FileOrganizationWindowsError as exc:
                    if exc.ntstatus == (_STATUS_OBJECT_NAME_COLLISION & 0xFFFFFFFF):
                        continue
                    raise
            raise FileOrganizationWindowsError("could not create unique operation temp", outcome_unknown=True)

        def _read(self, handle: _OwnedHandle, size: int) -> bytes:
            buffer = ctypes.create_string_buffer(size)
            count = wintypes.DWORD()
            if not self.kernel32.ReadFile(_HANDLE(handle.value), ctypes.byref(buffer), size,
                                          ctypes.byref(count), None):
                raise FileOrganizationWindowsError("file read failed", winerror=ctypes.get_last_error(),
                                                   outcome_unknown=True)
            return buffer.raw[:count.value]

        def _write_all(self, handle: _OwnedHandle, data: bytes) -> None:
            offset = 0
            while offset < len(data):
                chunk = data[offset:]
                buffer = ctypes.create_string_buffer(chunk, len(chunk))
                count = wintypes.DWORD()
                if not self.kernel32.WriteFile(_HANDLE(handle.value), ctypes.byref(buffer), len(chunk),
                                               ctypes.byref(count), None) or count.value == 0:
                    raise FileOrganizationWindowsError("file write failed", winerror=ctypes.get_last_error(),
                                                       outcome_unknown=True)
                offset += count.value

        def _seek_start(self, handle: _OwnedHandle) -> None:
            out = ctypes.c_longlong()
            if not self.kernel32.SetFilePointerEx(_HANDLE(handle.value), 0, ctypes.byref(out), 0):
                raise FileOrganizationWindowsError("file seek failed", winerror=ctypes.get_last_error(),
                                                   outcome_unknown=True)

        def _flush(self, handle: _OwnedHandle) -> None:
            if not self.kernel32.FlushFileBuffers(_HANDLE(handle.value)):
                raise FileOrganizationWindowsError("FlushFileBuffers failed", winerror=ctypes.get_last_error(),
                                                   outcome_unknown=True)

        def _set_delete_disposition(self, handle: _OwnedHandle) -> None:
            info = _FILE_DISPOSITION_INFORMATION(True)
            iosb = _IO_STATUS_BLOCK()
            status = int(self.ntdll.NtSetInformationFile(
                _HANDLE(handle.value), ctypes.byref(iosb), ctypes.byref(info),
                ctypes.sizeof(info), _FILE_DISPOSITION_INFORMATION_CLASS,
            ))
            self._check_sync_result(status, iosb, "handle-only temp disposition failed",
                                    outcome_unknown=True)

        def _confirm_absent(self, parent: DirectoryHandleChain, name: str) -> bool:
            PROCESS_SAFETY_LATCH.require_clear()
            storage = ctypes.create_unicode_buffer(name)
            byte_len = len(name.encode("utf-16-le"))
            us = _UNICODE_STRING(byte_len, byte_len + 2, ctypes.cast(storage, ctypes.c_wchar_p))
            oa = _OBJECT_ATTRIBUTES(ctypes.sizeof(_OBJECT_ATTRIBUTES), _HANDLE(parent.handle.value),
                                    ctypes.pointer(us), _OBJ_CASE_INSENSITIVE | _OBJ_DONT_REPARSE,
                                    None, None)
            iosb = _IO_STATUS_BLOCK()
            out = _HANDLE()
            status = int(self.ntdll.NtCreateFile(
                ctypes.byref(out), _FILE_READ_ATTRIBUTES | _SYNCHRONIZE,
                ctypes.byref(oa), ctypes.byref(iosb),
                None, 0, _FILE_SHARE_READ | _FILE_SHARE_WRITE, _FILE_OPEN,
                _FILE_OPEN_REPARSE_POINT | _FILE_SYNCHRONOUS_IO_NONALERT, None, 0,
            ))

            def close_unexpected_handle(primary_error: BaseException) -> None:
                value = out.value
                if not value or value == _INVALID_HANDLE:
                    return
                unexpected = _OwnedHandle(value, "temp-absence-check-unexpected",
                                          self.kernel32.CloseHandle)
                try:
                    unexpected.close()
                except BaseException as close_error:
                    raise close_error from primary_error

            if status in (_STATUS_OBJECT_NAME_NOT_FOUND, _STATUS_OBJECT_PATH_NOT_FOUND):
                if out.value:
                    error = self._nt_error(
                        status, "absence query returned a handle with a not-found status",
                        outcome_unknown=True,
                    )
                    close_unexpected_handle(error)
                    raise error
                iosb_status = int(iosb.Status)
                if iosb_status not in (_STATUS_SUCCESS, status):
                    raise self._nt_error(
                        iosb_status, "temporary absence completion status was inconsistent",
                        outcome_unknown=True,
                    )
                return True
            if status < 0:
                error = self._nt_error(status, "temp absence could not be verified", outcome_unknown=True)
                close_unexpected_handle(error)
                raise error
            if not out.value:
                self._check_sync_result(status, iosb, "temp absence check completion mismatch")
                raise FileOrganizationWindowsError("temp absence query returned no handle", outcome_unknown=True)
            handle = _OwnedHandle(out.value, "temp-absence-check", self.kernel32.CloseHandle)
            try:
                self._check_sync_result(status, iosb, "temp absence check completion mismatch")
            except BaseException as original_error:
                try:
                    handle.close()
                except BaseException as close_error:
                    raise close_error from original_error
                raise
            handle.close()
            return False

        def cleanup_temp(self, parent: DirectoryHandleChain, name: str,
                         handle: _OwnedHandle, expected: FileIdentity) -> None:
            PROCESS_SAFETY_LATCH.require_clear()
            if self.identity(handle) != expected:
                raise FileOrganizationWindowsError("temp identity changed; cleanup refused", outcome_unknown=True)
            self._set_delete_disposition(handle)
            # A CloseHandle failure is latched by _OwnedHandle and is never retried.
            handle.close()
            if not self._confirm_absent(parent, name):
                raise FileOrganizationWindowsError("temp cleanup could not be confirmed", outcome_unknown=True)

        def copy_cross_volume(self, source_parent: DirectoryHandleChain, source_name: str,
                              source_identity: FileIdentity, target_parent: DirectoryHandleChain,
                              target_name: str, cancel_event: threading.Event,
                              before_chunk: Callable[[], None] | None = None,
                              chunk_guard: Callable[[], ContextManager[object]] | None = None,
                              phase_callback: Callable[[str], None] | None = None,
                              progress_callback: Callable[[str, dict[str, object], object | None], None] | None = None,
                              expected_size: int | None = None,
                              expected_modified_ns: int | None = None,
                              chunk_size: int = 1024 * 1024) -> dict[str, object]:
            PROCESS_SAFETY_LATCH.require_clear()
            if source_identity.volume_serial_hex == target_parent.verified.identity.volume_serial_hex:
                raise FileOrganizationWindowsError("cross-volume copy requested on the same volume")
            target_name = self._check_component(target_name)
            # No digest exists before the source bytes have been read; omit it
            # from early progress records instead of persisting a fake empty hash.
            result: dict[str, object] = {"side_effect": "none", "bytes_copied": 0}

            def report(event: str, connection: object | None = None) -> None:
                if progress_callback is None:
                    return
                try:
                    progress_callback(event, result, connection)
                except BaseException as exc:
                    setattr(exc, "stop_file_actions", True)
                    setattr(exc, "outcome_unknown", True)
                    raise

            with self.open_file(source_parent, source_name, source_identity,
                                _FILE_READ_DATA | _FILE_READ_ATTRIBUTES | _SYNCHRONIZE,
                                share=_FILE_SHARE_READ) as source:
                source_info = self._standard(source)
                source_size = int(source_info.EndOfFile)
                source_facts = self.file_facts(source)
                if ((expected_size is not None and source_size != expected_size)
                        or (expected_modified_ns is not None
                            and source_facts["modified_ns"] != expected_modified_ns)):
                    raise FileOrganizationWindowsError("source metadata changed after confirmation")
                temp_name: str | None = None
                temp: _OwnedHandle | None = None
                temp_identity: FileIdentity | None = None
                published = False
                digest_source = __import__("hashlib").sha256()
                guard = chunk_guard() if chunk_guard is not None else nullcontext()
                try:
                    with guard as operation_connection:
                        temp_name, temp, temp_identity = self.create_temp_file(target_parent)
                        result["temp_name"] = temp_name
                        result["temp_identity"] = temp_identity
                        result["side_effect"] = "temp_created"
                        report("temp_created", operation_connection)
                except BaseException as exc:
                    if temp is None:
                        raise
                    result["state"] = "unknown"
                    result["outcome_unknown"] = True
                    if not temp._attempted:
                        try:
                            temp.close()
                        except BaseException:
                            pass
                    raise FileOrganizationWindowsError(
                        "temporary file was created but its ledger transaction is uncertain; no cleanup attempted",
                        outcome_unknown=True, operation_result=result,
                    ) from exc
                try:
                    copied = 0
                    while True:
                        guard = chunk_guard() if chunk_guard is not None else nullcontext()
                        with guard as operation_connection:
                            if cancel_event.is_set():
                                raise FileOrganizationWindowsError("copy cancellation requested",
                                                                   outcome_unknown=False)
                            if before_chunk is not None:
                                before_chunk()
                            block = self._read(source, chunk_size)
                            if not block:
                                break
                            digest_source.update(block)
                            self._write_all(temp, block)
                            copied += len(block)
                            result["bytes_copied"] = copied
                            result["side_effect"] = "temp_data_written"
                            report("temp_data_written", operation_connection)
                    if copied != source_size:
                        raise FileOrganizationWindowsError("source size changed during copy", outcome_unknown=True)
                    if phase_callback is not None:
                        phase_callback("flushing_temp")
                    expected_hash = digest_source.hexdigest()
                    guard = chunk_guard() if chunk_guard is not None else nullcontext()
                    with guard as operation_connection:
                        self._flush(temp)
                        result["side_effect"] = "temp_flushed"
                        result["sha256"] = expected_hash
                        report("temp_flushed", operation_connection)
                    if phase_callback is not None:
                        phase_callback("verifying_temp")
                    guard = chunk_guard() if chunk_guard is not None else nullcontext()
                    with guard:
                        self._seek_start(temp)
                    digest_target = __import__("hashlib").sha256()
                    verified = 0
                    while True:
                        guard = chunk_guard() if chunk_guard is not None else nullcontext()
                        with guard:
                            block = self._read(temp, chunk_size)
                            if block:
                                digest_target.update(block)
                                verified += len(block)
                        if not block:
                            break
                    if verified != copied or digest_target.hexdigest() != expected_hash:
                        raise FileOrganizationWindowsError("temporary copy integrity check failed", outcome_unknown=True)
                    guard = chunk_guard() if chunk_guard is not None else nullcontext()
                    with guard as operation_connection:
                        result["sha256"] = expected_hash
                        report("temp_verified", operation_connection)
                    if phase_callback is not None:
                        phase_callback("publishing")
                    guard = chunk_guard() if chunk_guard is not None else nullcontext()
                    with guard as operation_connection:
                        self._set_rename(temp, target_parent, target_name, same_directory=True)
                        published = True
                        result["side_effect"] = "cross_volume_copy_published_source_retained"
                        report("cross_volume_copy_published_source_retained", operation_connection)
                    temp.close()
                    guard = chunk_guard() if chunk_guard is not None else nullcontext()
                    with guard:
                        dest = self.open_file(
                            target_parent, target_name, temp_identity,
                            _FILE_READ_DATA | _FILE_READ_ATTRIBUTES | _SYNCHRONIZE,
                        )
                    try:
                        guard = chunk_guard() if chunk_guard is not None else nullcontext()
                        with guard:
                            if self.identity(dest) != temp_identity:
                                raise FileOrganizationWindowsError("published copy identity mismatch", outcome_unknown=True)
                            self._seek_start(dest)
                        check_hash = __import__("hashlib").sha256()
                        check_bytes = 0
                        while True:
                            guard = chunk_guard() if chunk_guard is not None else nullcontext()
                            with guard:
                                block = self._read(dest, chunk_size)
                                if block:
                                    check_hash.update(block)
                                    check_bytes += len(block)
                            if not block:
                                break
                        if check_bytes != copied or check_hash.hexdigest() != expected_hash:
                            raise FileOrganizationWindowsError("published copy read-back mismatch", outcome_unknown=True)
                    finally:
                        dest.close()
                    guard = chunk_guard() if chunk_guard is not None else nullcontext()
                    with guard:
                        after_source = self.file_facts(source)
                        if (self.identity(source) != source_identity
                                or int(self._standard(source).EndOfFile) != source_size
                                or after_source["modified_ns"] != source_facts["modified_ns"]):
                            raise FileOrganizationWindowsError("source changed; copy outcome requires review", outcome_unknown=True)
                    result["state"] = "succeeded_copy_source_retained"
                    result["source_retained"] = True
                    return result
                except Exception as exc:
                    if getattr(exc, "stop_file_actions", False):
                        result["state"] = "unknown"
                        result["outcome_unknown"] = True
                        if not temp._attempted:
                            try:
                                temp.close()
                            except BaseException:
                                pass
                        raise FileOrganizationWindowsError(
                            "operation ledger is uncertain; no further file action was attempted",
                            outcome_unknown=True, operation_result=result,
                        ) from exc
                    if published:
                        if not temp._attempted:
                            try:
                                temp.close()
                            except BaseException as close_error:
                                exc = close_error
                        result["state"] = "unknown"
                        result["outcome_unknown"] = True
                        raise FileOrganizationWindowsError(
                            "copy may have been published; no cleanup attempted", outcome_unknown=True,
                            operation_result=result,
                        ) from exc
                    # Only this operation's un-published temp, on the held
                    # original handle and identity, may be cleaned.
                    try:
                        if phase_callback is not None:
                            phase_callback("cleaning_temp")
                        result["side_effect"] = "temp_cleanup_requested"
                        report("temp_cleanup_requested")
                        self.cleanup_temp(target_parent, temp_name, temp, temp_identity)
                        result["side_effect"] = "temp_cleanup_confirmed"
                        report("temp_cleanup_confirmed")
                    except Exception as cleanup_exc:
                        if getattr(cleanup_exc, "stop_file_actions", False):
                            result["state"] = "unknown"
                            result["outcome_unknown"] = True
                            if not temp._attempted:
                                try:
                                    temp.close()
                                except BaseException:
                                    pass
                            raise FileOrganizationWindowsError(
                                "cleanup ledger is uncertain; no further cleanup was attempted",
                                outcome_unknown=True, operation_result=result,
                            ) from cleanup_exc
                        if not temp._attempted:
                            try:
                                temp.close()
                            except Exception as close_error:
                                cleanup_exc = close_error
                        result["side_effect"] = "temp_cleanup_failed"
                        result["state"] = "unknown"
                        result["outcome_unknown"] = True
                        try:
                            report("temp_cleanup_failed")
                        except BaseException:
                            pass
                        raise FileOrganizationWindowsError(
                            "temporary result and cleanup are unknown", outcome_unknown=True,
                            operation_result=result,
                        ) from cleanup_exc
                    result["state"] = "failed_no_effect"
                    raise FileOrganizationWindowsError(
                        str(exc), outcome_unknown=False, operation_result=result
                    ) from exc

        def move(self, source_parent: DirectoryHandleChain, source_name: str,
                 source_identity: FileIdentity, target_parent: DirectoryHandleChain,
                 target_name: str) -> dict[str, object]:
            identity = self.move_same_volume(source_parent, source_name, source_identity,
                                             target_parent, target_name)
            return {"state": "succeeded_move", "side_effect": "same_volume_move_published",
                    "identity": identity}
