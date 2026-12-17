"""Process-wide single-instance guard for the interactive desktop session."""

from __future__ import annotations

import errno
import os
import sys
import threading
from pathlib import Path


class SingleInstanceGuard:
    """Own a named Windows mutex until normal shutdown.

    The POSIX file-lock branch exists for cross-process regression tests. The
    shipped application refuses to start outside Windows.
    """

    ERROR_ALREADY_EXISTS = 183

    def __init__(self, name: str, lock_path: Path | None = None) -> None:
        self.name = name
        self.lock_path = lock_path
        self.acquired = False
        self._mutex_handle = None
        self._kernel32 = None
        self._lock_file = None
        self._owner_thread: int | None = None

    def acquire(self) -> bool:
        if self.acquired:
            return True
        if sys.platform == "win32":
            return self._acquire_windows_mutex()
        if self.lock_path is None:
            raise RuntimeError("POSIX 回归测试必须提供临时锁文件路径")
        return self._acquire_posix_file_lock()

    def _acquire_windows_mutex(self) -> bool:
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        create_mutex = kernel32.CreateMutexW
        create_mutex.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
        create_mutex.restype = wintypes.HANDLE
        kernel32.ReleaseMutex.argtypes = [wintypes.HANDLE]
        kernel32.ReleaseMutex.restype = wintypes.BOOL
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel32.CloseHandle.restype = wintypes.BOOL
        ctypes.set_last_error(0)
        handle = create_mutex(None, True, self.name)
        error = ctypes.get_last_error()
        if not handle:
            raise ctypes.WinError(error)
        if error == self.ERROR_ALREADY_EXISTS:
            kernel32.CloseHandle(handle)
            return False
        self._kernel32 = kernel32
        self._mutex_handle = handle
        self._owner_thread = threading.get_ident()
        self.acquired = True
        return True

    def _acquire_posix_file_lock(self) -> bool:
        import fcntl

        assert self.lock_path is not None
        self.lock_path.parent.mkdir(parents=True, exist_ok=True)
        lock_file = self.lock_path.open("a+b")
        lock_file.seek(0, os.SEEK_END)
        if lock_file.tell() == 0:
            lock_file.write(b"\0")
            lock_file.flush()
        lock_file.seek(0)
        try:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            lock_file.close()
            if exc.errno in (errno.EACCES, errno.EAGAIN):
                return False
            raise
        self._lock_file = lock_file
        self.acquired = True
        return True

    def release(self) -> None:
        if not self.acquired:
            return
        if sys.platform == "win32":
            self._release_windows_mutex()
        else:
            self._release_posix_file_lock()

    def _release_windows_mutex(self) -> None:
        import ctypes
        from ctypes import wintypes

        if self._owner_thread != threading.get_ident():
            raise RuntimeError("Windows 命名互斥量必须由获取它的线程释放")
        kernel32 = self._kernel32
        handle = self._mutex_handle
        release_error: OSError | None = None
        if not kernel32.ReleaseMutex(handle):
            release_error = ctypes.WinError(ctypes.get_last_error())
        if not kernel32.CloseHandle(handle) and release_error is None:
            release_error = ctypes.WinError(ctypes.get_last_error())
        self._kernel32 = None
        self._mutex_handle = None
        self._owner_thread = None
        self.acquired = False
        if release_error:
            raise release_error

    def _release_posix_file_lock(self) -> None:
        import fcntl

        lock_file = self._lock_file
        self._lock_file = None
        self.acquired = False
        if lock_file is not None:
            try:
                fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)
            finally:
                lock_file.close()

