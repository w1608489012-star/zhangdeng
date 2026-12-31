"""Bounded V2-owned device sampling preferences for the persistent lab session."""
from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
import secrets
import stat


MIN_INTERVAL_SECONDS = 5
MAX_INTERVAL_SECONDS = 3600
MAX_BYTES = 512
FILENAME = "device-monitor-preferences.json"


@dataclass(frozen=True)
class DeviceMonitorPreference:
    interval_seconds: int
    status: str


def _is_reparse_point(path: Path) -> bool:
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, "st_file_attributes", 0) & 0x400)


class DeviceMonitorPreferenceStore:
    """Store only one bounded interval setting under an already-verified V2 data root."""

    def __init__(self, root: Path | str):
        self.root = Path(root)
        self.path = self.root / FILENAME

    def load(self) -> DeviceMonitorPreference:
        try:
            self._verify_root()
            if _is_reparse_point(self.path):
                return DeviceMonitorPreference(10, "unsafe_path")
            with self.path.open("rb") as stream:
                content = stream.read(MAX_BYTES + 1)
        except FileNotFoundError:
            return DeviceMonitorPreference(10, "missing")
        except OSError:
            return DeviceMonitorPreference(10, "unreadable")
        if len(content) > MAX_BYTES:
            return DeviceMonitorPreference(10, "too_large")
        try:
            value = json.loads(content.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return DeviceMonitorPreference(10, "corrupt")
        if (not isinstance(value, dict) or set(value) != {"schema_version", "sample_interval_seconds"}
                or value.get("schema_version") != 1
                or isinstance(value.get("sample_interval_seconds"), bool)
                or not isinstance(value.get("sample_interval_seconds"), int)
                or not MIN_INTERVAL_SECONDS <= value["sample_interval_seconds"] <= MAX_INTERVAL_SECONDS):
            return DeviceMonitorPreference(10, "invalid")
        return DeviceMonitorPreference(value["sample_interval_seconds"], "loaded")

    def save(self, seconds: int) -> bool:
        if isinstance(seconds, bool) or not isinstance(seconds, int):
            return False
        if not MIN_INTERVAL_SECONDS <= seconds <= MAX_INTERVAL_SECONDS:
            return False
        temp_path = self.root / (FILENAME + ".tmp-" + secrets.token_hex(8))
        created_identity = None
        try:
            self._verify_root()
            if _is_reparse_point(self.path) or self.path.exists():
                if _is_reparse_point(self.path):
                    return False
            content = json.dumps(
                {"schema_version": 1, "sample_interval_seconds": seconds},
                sort_keys=True, separators=(",", ":"),
            ).encode("utf-8")
            fd = os.open(temp_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            try:
                created_identity = os.fstat(fd)
                with os.fdopen(fd, "wb", closefd=False) as stream:
                    stream.write(content)
                    stream.flush()
                    os.fsync(stream.fileno())
            finally:
                os.close(fd)
            if _is_reparse_point(temp_path):
                return False
            current = temp_path.stat()
            if (created_identity is None or current.st_ino != created_identity.st_ino
                    or current.st_dev != created_identity.st_dev):
                return False
            self._verify_root()
            os.replace(temp_path, self.path)
            loaded = self.load()
            return loaded.status == "loaded" and loaded.interval_seconds == seconds
        except OSError:
            return False
        finally:
            try:
                if temp_path.exists() and not _is_reparse_point(temp_path):
                    current = temp_path.stat()
                    if (created_identity is not None and current.st_ino == created_identity.st_ino
                            and current.st_dev == created_identity.st_dev):
                        temp_path.unlink()
            except OSError:
                pass

    def _verify_root(self) -> None:
        root = self.root.resolve(strict=True)
        if not root.is_dir() or root != self.root:
            raise OSError("device preference root changed")
        if _is_reparse_point(self.root):
            raise OSError("device preference root is a reparse point")
