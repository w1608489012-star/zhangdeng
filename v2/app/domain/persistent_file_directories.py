"""Persistent, V2-owned directory registration for the REALUSE04 session.

The registry stores only user-selected directory identity and display metadata
in the existing REALUSE04 LocalStore database.  V1 remains authoritative for
search and open-directory grants and for every operation-time recheck.
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import secrets
import threading
import unicodedata
from typing import Any

from super_brain.file_operations import DirectoryIdentity, validate_authorized_directory


_TABLE = "v2_registered_file_directories"
_MAX_DIRECTORIES = 20
_REMOTE_DRIVE_TYPE = 4


class PersistentFileDirectoryRegistry:
    """Keep registrations separate from permissions in the shared V1 store."""

    def __init__(self, tasks: Any, store: Any, *, isolated_root: str | Path,
                 database_path: str | Path) -> None:
        if tasks.store is not store:
            raise ValueError("directory registry and TaskService must share LocalStore")
        self.tasks = tasks
        self.store = store
        self.isolated_root = Path(isolated_root).resolve(strict=True)
        self.database_path = Path(database_path).resolve(strict=True)
        if not self._within(self.database_path, self.isolated_root):
            raise ValueError("directory registry database must stay inside the persistent V2 root")
        self._owner_thread = threading.get_ident()
        self._closed = False
        # This is V2 registration metadata in the same already-owned SQLite DB,
        # not a second permission table or a parallel V1 business database.
        self.store.connection.execute(
            f"""CREATE TABLE IF NOT EXISTS {_TABLE} (
                directory_key TEXT PRIMARY KEY,
                canonical_path TEXT NOT NULL UNIQUE,
                display_name TEXT NOT NULL,
                identity_json TEXT NOT NULL,
                recursive INTEGER NOT NULL CHECK(recursive IN (0, 1)),
                active INTEGER NOT NULL CHECK(active IN (0, 1)),
                requires_reauthorization INTEGER NOT NULL CHECK(requires_reauthorization IN (0, 1)),
                v1_directory_id INTEGER,
                created_at_utc TEXT NOT NULL,
                updated_at_utc TEXT NOT NULL
            )"""
        )
        self.store.connection.commit()

    @staticmethod
    def _within(path: Path, root: Path) -> bool:
        try:
            return os.path.commonpath((os.path.normcase(str(path)), os.path.normcase(str(root)))) == os.path.normcase(str(root))
        except (OSError, ValueError):
            return False

    @classmethod
    def _overlaps(cls, left: Path, right: Path) -> bool:
        return cls._within(left, right) or cls._within(right, left)

    def _assert_owner(self) -> None:
        if self._closed:
            raise RuntimeError("directory registry is closed")
        if threading.get_ident() != self._owner_thread:
            raise RuntimeError("directory registry and LocalStore must be used on their owner thread")

    @staticmethod
    def _check_local_drive(path: Path) -> None:
        if os.name != "nt":
            return
        drive = path.drive
        if not drive:
            raise ValueError("only a local drive directory can be registered")
        try:
            import ctypes
            get_drive_type = ctypes.windll.kernel32.GetDriveTypeW
            get_drive_type.argtypes = [ctypes.c_wchar_p]
            get_drive_type.restype = ctypes.c_uint
            drive_type = int(get_drive_type(drive + "\\"))
        except (AttributeError, OSError, TypeError):
            raise ValueError("local drive identity could not be verified") from None
        if drive_type == _REMOTE_DRIVE_TYPE:
            raise ValueError("mapped network drives are not supported")

    def _validated_path(self, raw_path: str) -> tuple[Path, DirectoryIdentity]:
        if type(raw_path) is not str or not raw_path.strip():
            raise ValueError("select a local directory first")
        path, identity = validate_authorized_directory(raw_path)
        self._check_local_drive(path)
        if self._overlaps(path, self.isolated_root):
            raise ValueError("the persistent V2 data area cannot be registered as a search directory")
        return path, identity

    def validate_candidate(self, raw_path: str) -> tuple[Path, DirectoryIdentity]:
        """Validate a user-selected directory before its registration write."""
        self._assert_owner()
        return self._validated_path(raw_path)

    @staticmethod
    def _display_name(path: Path) -> str:
        value = path.name or "本机目录"
        safe = "".join(
            "�" if unicodedata.category(character) in {"Cc", "Cf", "Cs", "Co", "Cn"} else character
            for character in value
        ).strip()
        return (safe[:80] + "…") if len(safe) > 80 else (safe or "本机目录")

    @staticmethod
    def _identity_from_json(value: object) -> DirectoryIdentity | None:
        try:
            parsed = json.loads(str(value))
            if not isinstance(parsed, dict):
                return None
            return DirectoryIdentity.from_mapping(parsed)
        except (TypeError, ValueError, KeyError, json.JSONDecodeError):
            return None

    def records(self) -> tuple[dict[str, object], ...]:
        self._assert_owner()
        rows = self.store.connection.execute(
            f"SELECT * FROM {_TABLE} ORDER BY created_at_utc, directory_key LIMIT ?",
            (_MAX_DIRECTORIES + 1,),
        ).fetchall()
        records: list[dict[str, object]] = []
        for row in rows[:_MAX_DIRECTORIES]:
            records.append({
                "key": str(row["directory_key"]),
                "canonical_path": str(row["canonical_path"]),
                "display_name": str(row["display_name"]),
                "identity": self._identity_from_json(row["identity_json"]),
                "recursive": bool(row["recursive"]),
                "active": bool(row["active"]),
                "requires_reauthorization": bool(row["requires_reauthorization"]),
                "v1_directory_id": int(row["v1_directory_id"]) if row["v1_directory_id"] is not None else None,
            })
        return tuple(records)

    def get(self, directory_key: str) -> dict[str, object] | None:
        self._assert_owner()
        if type(directory_key) is not str or not directory_key:
            return None
        row = self.store.connection.execute(
            f"SELECT * FROM {_TABLE} WHERE directory_key = ?", (directory_key,),
        ).fetchone()
        if row is None:
            return None
        return {
            "key": str(row["directory_key"]),
            "canonical_path": str(row["canonical_path"]),
            "display_name": str(row["display_name"]),
            "identity": self._identity_from_json(row["identity_json"]),
            "recursive": bool(row["recursive"]),
            "active": bool(row["active"]),
            "requires_reauthorization": bool(row["requires_reauthorization"]),
            "v1_directory_id": int(row["v1_directory_id"]) if row["v1_directory_id"] is not None else None,
        }

    def validate_record(self, record: dict[str, object]) -> tuple[Path, DirectoryIdentity]:
        self._assert_owner()
        if not bool(record.get("active")) or bool(record.get("requires_reauthorization")):
            raise ValueError("directory registration is inactive or requires new authorization")
        return self.validate_path_identity(record)

    def validate_path_identity(self, record: dict[str, object]) -> tuple[Path, DirectoryIdentity]:
        """Recheck current identity even when the stored consent is disabled."""
        self._assert_owner()
        path, current = self._validated_path(str(record.get("canonical_path", "")))
        stored = record.get("identity")
        if not isinstance(stored, DirectoryIdentity) or current != stored:
            raise ValueError("registered directory identity changed")
        return path, current

    def register(self, raw_path: str, *, recursive: bool = True) -> str:
        self._assert_owner()
        path, identity = self._validated_path(raw_path)
        canonical = str(path)
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        existing = None
        for candidate in self.records():
            if os.path.normcase(str(candidate["canonical_path"])) == os.path.normcase(canonical):
                existing = candidate
                break
        if existing is not None:
            old_identity = existing.get("identity")
            changed = not isinstance(old_identity, DirectoryIdentity) or old_identity != identity
            v1_id = existing.get("v1_directory_id")
            if changed and isinstance(v1_id, int):
                self.tasks.set_file_directory_enabled(v1_id, False)
            with self.store.connection:
                self.store.connection.execute(
                    f"""UPDATE {_TABLE} SET display_name = ?, identity_json = ?, recursive = ?,
                        active = 1, requires_reauthorization = ?, updated_at_utc = ?
                        WHERE directory_key = ?""",
                    (self._display_name(path), json.dumps(identity.as_dict(), sort_keys=True),
                     int(bool(recursive)), int(changed or bool(existing["requires_reauthorization"])),
                     now, str(existing["key"])),
                )
            return str(existing["key"])
        count = int(self.store.connection.execute(f"SELECT COUNT(*) FROM {_TABLE}").fetchone()[0])
        if count >= _MAX_DIRECTORIES:
            raise ValueError("at most 20 local directories can be registered")
        key = secrets.token_urlsafe(24)
        with self.store.connection:
            self.store.connection.execute(
                f"""INSERT INTO {_TABLE} (
                    directory_key, canonical_path, display_name, identity_json, recursive,
                    active, requires_reauthorization, v1_directory_id, created_at_utc, updated_at_utc
                ) VALUES (?, ?, ?, ?, ?, 1, 0, NULL, ?, ?)""",
                (key, canonical, self._display_name(path), json.dumps(identity.as_dict(), sort_keys=True),
                 int(bool(recursive)), now, now),
            )
        return key

    def set_active(self, directory_key: str, active: bool) -> bool:
        self._assert_owner()
        record = self.get(directory_key)
        if record is None:
            return False
        v1_id = record.get("v1_directory_id")
        if not active and isinstance(v1_id, int):
            row = self.store.get_file_directory(v1_id)
            if row is not None and bool(row["enabled"]):
                self.tasks.set_file_directory_enabled(v1_id, False)
        with self.store.connection:
            self.store.connection.execute(
                f"UPDATE {_TABLE} SET active = ?, requires_reauthorization = ?, updated_at_utc = ? WHERE directory_key = ?",
                (int(bool(active)), int(bool(record["requires_reauthorization"]) or (active and isinstance(v1_id, int))),
                 datetime.now(timezone.utc).isoformat(timespec="seconds"), directory_key),
            )
        return True

    def permission_states(self, record: dict[str, object]) -> tuple[bool, bool, bool]:
        self._assert_owner()
        v1_id = record.get("v1_directory_id")
        if not isinstance(v1_id, int):
            return False, False, False
        directory = self.store.get_file_directory(v1_id)
        if directory is None or os.path.normcase(str(directory["canonical_path"])) != os.path.normcase(str(record["canonical_path"])):
            return False, False, False
        search = self.store.file_directory_grant(v1_id, "file.search", "filesystem.search")
        opened = self.store.file_directory_grant(v1_id, "filesystem.open_directory", "filesystem.open_directory")
        usable = bool(directory["enabled"] and record["active"] and not record["requires_reauthorization"])
        return (usable and bool(search and search["enabled"]),
                usable and bool(opened and opened["enabled"]), bool(directory["enabled"]))

    def grant(self, directory_key: str, permission: str) -> int:
        self._assert_owner()
        if permission not in {"filesystem.search", "filesystem.open_directory"}:
            raise ValueError("permission is outside the read-only file feature")
        record = self.get(directory_key)
        if record is None:
            raise ValueError("registered directory no longer exists")
        if not bool(record.get("active")):
            raise ValueError("directory registration is inactive")
        # A fresh explicit confirmation can clear a prior reauthorization flag
        # after the current path identity has been independently validated.
        path, identity = self.validate_path_identity(record)
        old_id = record.get("v1_directory_id")
        preserve_search = preserve_open = False
        if isinstance(old_id, int):
            old = self.store.get_file_directory(old_id)
            if old is None or os.path.normcase(str(old["canonical_path"])) != os.path.normcase(str(path)):
                raise ValueError("existing V1 directory identity needs review")
            old_identity = self._identity_from_json(old["directory_identity_json"])
            if bool(old["enabled"]) and old_identity == identity and not record["requires_reauthorization"]:
                search = self.store.file_directory_grant(old_id, "file.search", "filesystem.search")
                opened = self.store.file_directory_grant(old_id, "filesystem.open_directory", "filesystem.open_directory")
                preserve_search = bool(search and search["enabled"])
                preserve_open = bool(opened and opened["enabled"])
        directory_id = self.tasks.register_file_directory(
            str(path), allow_search=preserve_search or permission == "filesystem.search",
            allow_rename=False, allow_open_directory=preserve_open or permission == "filesystem.open_directory",
            recursive=bool(record["recursive"]),
        )
        with self.store.connection:
            self.store.connection.execute(
                f"""UPDATE {_TABLE} SET v1_directory_id = ?,
                    identity_json = ?, requires_reauthorization = 0, active = 1, updated_at_utc = ?
                    WHERE directory_key = ?""",
                (directory_id, json.dumps(identity.as_dict(), sort_keys=True),
                 datetime.now(timezone.utc).isoformat(timespec="seconds"), directory_key),
            )
        return directory_id

    def revoke(self, directory_key: str, permission: str) -> bool:
        self._assert_owner()
        mapping = {
            "filesystem.search": ("file.search", "filesystem.search"),
            "filesystem.open_directory": ("filesystem.open_directory", "filesystem.open_directory"),
        }
        if permission not in mapping:
            return False
        record = self.get(directory_key)
        if record is None:
            return False
        v1_id = record.get("v1_directory_id")
        if not isinstance(v1_id, int):
            return True
        grant = self.store.file_directory_grant(v1_id, *mapping[permission])
        if grant is not None and bool(grant["enabled"]):
            self.tasks.set_file_directory_grant(v1_id, *mapping[permission], False)
        return True

    def close(self) -> None:
        self._closed = True

