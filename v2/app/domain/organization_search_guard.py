"""Thread-independent, read-only verification of a bound search session."""
from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
import sqlite3
import threading
import time

from super_brain.file_operations import DirectoryIdentity
from super_brain.authorization_lock import FileAuthorizationMutex


class SearchSessionChanged(RuntimeError):
    pass


class SearchAuthorizationChanged(PermissionError):
    pass


class SearchVerificationUnavailable(RuntimeError):
    pass


@dataclass(frozen=True)
class OwnerThreadSearchGuard:
    """Compatibility for nonpersistent adapters, never callable by a worker."""
    adapter: object
    context: dict
    owner: int

    def check(self) -> None:
        if threading.get_ident() != self.owner:
            raise SearchVerificationUnavailable("搜索服务缺少跨线程核验能力；未继续操作。")
        if not self.adapter._organization_plan_authorization_is_current(self.context):
            raise SearchSessionChanged("搜索会话已变化；请重新规划。")


@dataclass(frozen=True)
class OrganizationSearchGuard:
    database: Path
    registry_key: str
    directory_id: int
    canonical_path: str
    identity: DirectoryIdentity
    recursive: bool
    marker: tuple
    invalidated: threading.Event
    expires_at: float

    def operation_lock(self):
        # The same named mutex is used by V1 permission mutations. Hold it only
        # for the bounded native step, including the final authorization check.
        return FileAuthorizationMutex(self.database).acquire(timeout_seconds=0.5)

    def check(self) -> None:
        if self.invalidated.is_set() or time.monotonic() >= self.expires_at:
            raise SearchSessionChanged("搜索会话已变化或过期；请重新规划。")
        try:
            # Each caller owns its connection. Never use the UI's LocalStore.
            connection = sqlite3.connect(self.database.as_uri() + "?mode=ro", uri=True, timeout=0.5)
            try:
                connection.row_factory = sqlite3.Row
                connection.execute("BEGIN")
                record = connection.execute(
                    "SELECT * FROM v2_registered_file_directories WHERE directory_key=?",
                    (self.registry_key,),
                ).fetchone()
                directory = connection.execute(
                    "SELECT * FROM file_directories WHERE id=?", (self.directory_id,),
                ).fetchone()
                grant = connection.execute(
                    "SELECT * FROM file_directory_grants WHERE directory_id=? "
                    "AND skill_id='file.search' AND permission='filesystem.search'",
                    (self.directory_id,),
                ).fetchone()
                skill = connection.execute(
                    "SELECT enabled FROM skills WHERE skill_id='file.search'",
                ).fetchone()
                audit = connection.execute(
                    "SELECT COALESCE(MAX(id),0) FROM permission_audit "
                    "WHERE skill_id='file.search' AND permission='filesystem.search' "
                    "AND action IN ('file_directory_authorization','file_directory_grant_changed') "
                    "AND json_valid(details_json)=1 "
                    "AND CAST(json_extract(details_json,'$.directory_id') AS INTEGER)=?",
                    (self.directory_id,),
                ).fetchone()[0]
                identity = (DirectoryIdentity.from_mapping(json.loads(record["identity_json"]))
                            if record is not None else None)
                directory_identity = (DirectoryIdentity.from_mapping(
                    json.loads(directory["directory_identity_json"])) if directory is not None else None)
                if (record is None or directory is None or grant is None
                        or skill is None or not skill["enabled"]
                        or not record["active"] or record["requires_reauthorization"]
                        or record["v1_directory_id"] != self.directory_id
                        or bool(record["recursive"]) != self.recursive
                        or identity != self.identity or directory_identity != self.identity
                        or not directory["enabled"] or not grant["enabled"]
                        or bool(grant["recursive"]) != self.recursive
                        or os.path.normcase(str(record["canonical_path"])) != os.path.normcase(self.canonical_path)
                        or os.path.normcase(str(directory["canonical_path"])) != os.path.normcase(self.canonical_path)):
                    raise SearchAuthorizationChanged("搜索目录授权或身份已变化；请重新规划。")
                marker = (int(grant["id"]), str(grant["updated_at_utc"]), int(audit),
                          str(directory["updated_at_utc"]), int(directory["enabled"]), int(grant["recursive"]))
                if marker != self.marker:
                    raise SearchAuthorizationChanged("搜索授权版本已变化；请重新规划。")
            finally:
                connection.close()
        except (SearchSessionChanged, SearchAuthorizationChanged):
            raise
        except (OSError, sqlite3.Error, ValueError, TypeError, KeyError) as exc:
            raise SearchVerificationUnavailable("搜索授权核验服务异常；未继续操作。") from exc
        if self.invalidated.is_set() or time.monotonic() >= self.expires_at:
            raise SearchSessionChanged("搜索会话已变化或过期；请重新规划。")
