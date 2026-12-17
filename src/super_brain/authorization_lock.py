"""Cross-service, cross-process lock for file permission changes and writes."""

from __future__ import annotations

import hashlib
import os
import stat
import threading
import time
import weakref
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator


class AuthorizationLockTimeout(TimeoutError):
    """The authorization boundary is busy; the requested change did not commit."""


class FileAuthorizationMutex:
    """Serialize file writes and their revocations across services and processes.

    Windows uses a named Local mutex, which the OS releases on process exit.
    POSIX uses an advisory `flock` file lock with the same crash-release behavior.
    A process-level lock is included because POSIX lock semantics across separate
    descriptors in one process differ from Windows mutex semantics.
    """

    _process_locks: weakref.WeakValueDictionary[str, threading.Lock] = weakref.WeakValueDictionary()
    _process_locks_guard = threading.Lock()

    def __init__(self, database_path: Path) -> None:
        canonical = Path(database_path).resolve(strict=False)
        self._key = os.path.normcase(str(canonical))
        self._digest = hashlib.sha256(self._key.encode("utf-8")).hexdigest()[:32]
        self._lock_file_path = canonical.with_name(f".{canonical.name}.{self._digest}.file-auth.lock")
        with self._process_locks_guard:
            self._process_lock = self._process_locks.setdefault(self._key, threading.Lock())

    @contextmanager
    def acquire(self, timeout_seconds: float) -> Iterator[None]:
        timeout = max(0.0, float(timeout_seconds))
        started = time.monotonic()
        if not self._process_lock.acquire(timeout=timeout):
            raise AuthorizationLockTimeout(self._timeout_message(timeout))
        os_lock = None
        try:
            remaining = max(0.0, timeout - (time.monotonic() - started))
            os_lock = self._acquire_os_lock(remaining)
            yield
        finally:
            try:
                if os_lock is not None:
                    self._release_os_lock(os_lock)
            finally:
                self._process_lock.release()

    @staticmethod
    def _timeout_message(timeout: float) -> str:
        return (
            f"文件操作或授权变更正在提交（等待上限 {timeout:.1f} 秒）；"
            "本次文件写入尚未开始或授权变更尚未提交，请稍候重试。"
        )

    def _acquire_os_lock(self, timeout: float):
        if os.name == "nt":
            return self._acquire_windows_mutex(timeout)
        return self._acquire_posix_lock(timeout)

    def _acquire_windows_mutex(self, timeout: float):
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        create_mutex = kernel32.CreateMutexW
        create_mutex.argtypes = (wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR)
        create_mutex.restype = wintypes.HANDLE
        wait_for_single_object = kernel32.WaitForSingleObject
        wait_for_single_object.argtypes = (wintypes.HANDLE, wintypes.DWORD)
        wait_for_single_object.restype = wintypes.DWORD
        release_mutex = kernel32.ReleaseMutex
        release_mutex.argtypes = (wintypes.HANDLE,)
        release_mutex.restype = wintypes.BOOL
        close_handle = kernel32.CloseHandle
        close_handle.argtypes = (wintypes.HANDLE,)
        close_handle.restype = wintypes.BOOL

        name = f"Local\\SuperBrain.FileAuthorization.{self._digest}"
        handle = create_mutex(None, False, name)
        if not handle:
            raise ctypes.WinError(ctypes.get_last_error())
        milliseconds = min(0xFFFFFFFE, max(0, int(timeout * 1000)))
        result = int(wait_for_single_object(handle, milliseconds))
        if result in (0, 0x80):  # WAIT_OBJECT_0 / WAIT_ABANDONED
            return ("windows", handle, release_mutex, close_handle)
        error = ctypes.get_last_error()
        close_handle(handle)
        if result == 0x102:  # WAIT_TIMEOUT
            raise AuthorizationLockTimeout(self._timeout_message(timeout))
        if result == 0xFFFFFFFF:  # WAIT_FAILED
            raise ctypes.WinError(error)
        raise OSError(f"文件授权互斥等待返回意外状态：0x{result:08x}")

    def _acquire_posix_lock(self, timeout: float):
        import fcntl

        flags = os.O_CREAT | os.O_RDWR
        if hasattr(os, "O_NOFOLLOW"):
            flags |= os.O_NOFOLLOW
        descriptor = os.open(self._lock_file_path, flags, 0o600)
        try:
            info = os.fstat(descriptor)
            if not stat.S_ISREG(info.st_mode):
                raise OSError("文件授权锁路径不是普通文件")
            if info.st_nlink != 1:
                raise OSError("文件授权锁路径存在额外硬链接")
            if hasattr(os, "getuid") and info.st_uid != os.getuid():
                raise OSError("文件授权锁不属于当前用户")
            if stat.S_IMODE(info.st_mode) & 0o077:
                raise OSError("文件授权锁权限过宽；拒绝复用该锁文件")
            deadline = time.monotonic() + timeout
            while True:
                try:
                    fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    return ("posix", descriptor)
                except BlockingIOError:
                    if time.monotonic() >= deadline:
                        raise AuthorizationLockTimeout(self._timeout_message(timeout))
                    time.sleep(min(0.01, max(0.0, deadline - time.monotonic())))
        except BaseException:
            os.close(descriptor)
            raise

    @staticmethod
    def _release_os_lock(os_lock) -> None:
        kind = os_lock[0]
        if kind == "windows":
            import ctypes

            _, handle, release_mutex, close_handle = os_lock
            try:
                if not release_mutex(handle):
                    raise ctypes.WinError(ctypes.get_last_error())
            finally:
                close_handle(handle)
            return
        import fcntl

        _, descriptor = os_lock
        try:
            fcntl.flock(descriptor, fcntl.LOCK_UN)
        finally:
            os.close(descriptor)
