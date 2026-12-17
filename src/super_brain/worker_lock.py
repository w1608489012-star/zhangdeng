"""Small, process-owned advisory locks for durable automation workers.

Locks live beside the local database. The OS releases them when a process exits,
so recovery can distinguish a live worker from an abandoned run without polling
or adding a service dependency.
"""

from __future__ import annotations

import errno
import hashlib
import os
import threading
import uuid
import weakref
from pathlib import Path
from typing import BinaryIO


_registry_lock = threading.RLock()
_live_workers: weakref.WeakValueDictionary[str, "WorkerFileLock"] = weakref.WeakValueDictionary()


def _worker_lock_directory(database_path: Path) -> Path:
    resolved = database_path.resolve()
    identity = os.path.normcase(str(resolved))
    digest = hashlib.sha256(identity.encode("utf-8", "surrogatepass")).hexdigest()[:24]
    return resolved.parent / f".super-brain-workers-{digest}"


def _lock_path(database_path: Path, worker_id: str) -> Path:
    if len(worker_id) != 32 or any(character not in "0123456789abcdef" for character in worker_id):
        raise ValueError("无效的自动化工作进程编号")
    return _worker_lock_directory(database_path) / f"{worker_id}.lock"


def _try_lock(handle: BinaryIO) -> None:
    handle.seek(0)
    if os.name == "nt":
        import msvcrt

        try:
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as exc:
            if exc.errno in {errno.EACCES, errno.EAGAIN, errno.EDEADLK} or getattr(exc, "winerror", None) == 33:
                raise BlockingIOError("工作进程锁已占用") from exc
            raise
        return

    import fcntl

    try:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        raise


def _unlock(handle: BinaryIO) -> None:
    handle.seek(0)
    if os.name == "nt":
        import msvcrt

        msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        return
    import fcntl

    fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


class WorkerFileLock:
    """One random identity held from task claim through durable completion."""

    def __init__(self, database_path: Path) -> None:
        self.database_path = Path(database_path)
        self.worker_id = uuid.uuid4().hex
        self.path = _lock_path(self.database_path, self.worker_id)
        self._handle: BinaryIO | None = None

    @property
    def held(self) -> bool:
        return self._handle is not None

    def acquire(self) -> bool:
        with _registry_lock:
            if self._handle is not None:
                return True
            other = _live_workers.get(self.worker_id)
            if other is not None and other is not self:
                return False
            self.path.parent.mkdir(parents=True, exist_ok=True)
            handle = self.path.open("a+b")
            try:
                handle.seek(0, os.SEEK_END)
                if handle.tell() == 0:
                    handle.write(b"\0")
                    handle.flush()
                try:
                    _try_lock(handle)
                except BlockingIOError:
                    handle.close()
                    return False
            except BaseException:
                handle.close()
                raise
            self._handle = handle
            _live_workers[self.worker_id] = self
            return True

    def release(self) -> None:
        with _registry_lock:
            handle, self._handle = self._handle, None
            if handle is None:
                return
            try:
                _unlock(handle)
            finally:
                handle.close()
                if _live_workers.get(self.worker_id) is self:
                    _live_workers.pop(self.worker_id, None)
                try:
                    self.path.unlink(missing_ok=True)
                except OSError:
                    # A stale one-byte lock file is harmless; the OS lock is gone.
                    pass

    def __del__(self) -> None:
        try:
            self.release()
        except Exception:
            # Interpreter shutdown may already have torn down lock primitives.
            pass

    @classmethod
    def owner_is_live(cls, database_path: Path, worker_id: str) -> bool | None:
        """Return True/False for proven liveness/death, None when unprovable."""
        path = _lock_path(Path(database_path), worker_id)
        with _registry_lock:
            if worker_id in _live_workers:
                return True
            try:
                handle = path.open("r+b")
            except FileNotFoundError:
                return False
            except OSError:
                return None
            try:
                handle.seek(0, os.SEEK_END)
                if handle.tell() == 0:
                    handle.write(b"\0")
                    handle.flush()
                try:
                    _try_lock(handle)
                except BlockingIOError:
                    return True
                try:
                    _unlock(handle)
                except OSError:
                    return None
                return False
            except OSError:
                return None
            finally:
                handle.close()

    @classmethod
    def remove_dead_owner_file(cls, database_path: Path, worker_id: str) -> None:
        """Best-effort cleanup of an orphaned per-worker lock file."""
        try:
            if cls.owner_is_live(database_path, worker_id) is False:
                _lock_path(Path(database_path), worker_id).unlink(missing_ok=True)
        except (OSError, ValueError):
            pass
