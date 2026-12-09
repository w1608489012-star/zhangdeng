"""Independent source/destination grants for the V2 file organizer."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
import uuid
from typing import Callable, Literal, Mapping

from .file_organization_store import FileOrganizationStore
from .file_organization_windows import VerifiedDirectory


PermissionRole = Literal["filesystem.organize_source", "filesystem.organize_dest"]


class FileOrganizationAuthorizationError(PermissionError):
    pass


@dataclass(frozen=True)
class GrantSnapshot:
    grant_id: str
    profile_id: str
    permission_id: PermissionRole
    directory_id: str
    volume_serial_hex: str
    file_id_hex: str
    revision: int
    recursive_scope: bool


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


class FileOrganizationPermissions:
    """Mutates only the V2 sidecar; it never reads or writes V1 permission tables."""

    SKILL_ID = "file.organize"
    SOURCE = "filesystem.organize_source"
    DESTINATION = "filesystem.organize_dest"

    def __init__(self, store: FileOrganizationStore,
                 change_callback: Callable[[tuple[str, ...]], None] | None = None) -> None:
        self.store = store
        self._change_callback = change_callback
        self._change_listeners: list[Callable[[tuple[str, ...]], None]] = []

    def add_change_listener(self, callback: Callable[[tuple[str, ...]], None]) -> None:
        """Register a post-commit observer for plans invalidated by permission changes."""
        if not callable(callback):
            raise TypeError("permission change listener must be callable")
        if callback not in self._change_listeners:
            self._change_listeners.append(callback)

    def _notify_changed(self, plan_ids: tuple[str, ...]) -> None:
        if not plan_ids:
            return
        callbacks = ([self._change_callback] if self._change_callback is not None else [])
        callbacks.extend(callback for callback in self._change_listeners if callback not in callbacks)
        for callback in tuple(callbacks):
            callback(plan_ids)

    def set_skill_enabled(self, enabled: bool, *, user_confirmed: bool = False) -> int:
        if type(enabled) is not bool or user_confirmed is not True:
            raise FileOrganizationAuthorizationError("explicit user confirmation is required")
        now = _utc_now()
        changed_plans: tuple[str, ...] = ()
        with self.store.transaction() as connection:
            before = self._active_plan_states(connection)
            row = connection.execute(
                "SELECT enabled,revision FROM organize_skill_state WHERE skill_id=?", (self.SKILL_ID,)
            ).fetchone()
            if row is None:
                raise FileOrganizationAuthorizationError("skill record is missing")
            current = int(row["enabled"])
            if current != int(enabled):
                revision = int(row["revision"]) + 1
                connection.execute(
                    "UPDATE organize_skill_state SET enabled=?,revision=?,updated_at_utc=? WHERE skill_id=?",
                    (int(enabled), revision, now, self.SKILL_ID),
                )
                after = self._active_plan_states(connection)
                changed_plans = tuple(sorted(pid for pid, state in before.items()
                                             if after.get(pid) != state))
                self._audit_plan_state_changes(connection, before, after, "skill_state_changed")
                self._audit(connection, action="skill_state_changed",
                            decision="enabled" if enabled else "disabled",
                            details={"revision": revision, "affected_plan_count": len(changed_plans)})
        self._notify_changed(changed_plans)
        return revision if current != int(enabled) else int(row["revision"])

    def grant_directory(self, verified_directory: VerifiedDirectory, permission_id: PermissionRole,
                        *, recursive_scope: bool, user_confirmed: bool) -> GrantSnapshot:
        if not user_confirmed:
            raise FileOrganizationAuthorizationError("explicit user confirmation is required")
        if type(recursive_scope) is not bool:
            raise FileOrganizationAuthorizationError("recursive scope must be explicitly selected")
        if permission_id not in (self.SOURCE, self.DESTINATION):
            raise FileOrganizationAuthorizationError("unsupported permission role")
        if not isinstance(verified_directory, VerifiedDirectory):
            raise FileOrganizationAuthorizationError("directory proof must come from the native handle layer")
        try:
            verified_directory.require_proof()
        except Exception as exc:
            raise FileOrganizationAuthorizationError("directory proof is invalid") from exc
        identity = verified_directory.identity
        path = verified_directory.canonical_path
        filesystem = verified_directory.filesystem_kind.upper()
        if identity is None or not path or filesystem != "NTFS":
            raise FileOrganizationAuthorizationError("a verified local NTFS directory is required")
        volume = str(getattr(identity, "volume_serial_hex", "")).lower()
        file_id = str(getattr(identity, "file_id_hex", "")).lower()
        if (len(volume) != 16 or len(file_id) != 32
                or any(c not in "0123456789abcdef" for c in volume + file_id)):
            raise FileOrganizationAuthorizationError("complete stable directory identity is required")
        profile_id = self.store.profile_id
        now = _utc_now()
        affected: tuple[str, ...] = ()
        with self.store.transaction() as connection:
            before = self._active_plan_states(connection)
            existing_dir = connection.execute(
                "SELECT directory_id,canonical_path,enabled,revision FROM organize_directories "
                "WHERE profile_id=? AND volume_serial_hex=? AND file_id_hex=?",
                (profile_id, volume, file_id),
            ).fetchone()
            if existing_dir is None:
                directory_id = str(uuid.uuid4())
                connection.execute(
                    "INSERT INTO organize_directories(directory_id,profile_id,canonical_path,"
                    "volume_serial_hex,file_id_hex,identity_format,filesystem_kind,enabled,revision,"
                    "created_at_utc,updated_at_utc) VALUES (?,?,?,?,?,1,'NTFS',1,1,?,?)",
                    (directory_id, profile_id, path, volume, file_id, now, now),
                )
            else:
                directory_id = str(existing_dir["directory_id"])
                # A moved/rebound path is not silently accepted as the same grant.
                if str(existing_dir["canonical_path"]).casefold() != path.casefold():
                    raise FileOrganizationAuthorizationError("directory path binding changed; re-register explicitly")
                if not int(existing_dir["enabled"]):
                    raise FileOrganizationAuthorizationError("directory is disabled")
            old = connection.execute(
                "SELECT grant_id,revision FROM organize_grants WHERE profile_id=? AND skill_id=? "
                "AND permission_id=? AND directory_id=?",
                (profile_id, self.SKILL_ID, permission_id, directory_id),
            ).fetchone()
            grant_id = str(old["grant_id"]) if old else str(uuid.uuid4())
            revision = int(old["revision"]) + 1 if old else 1
            connection.execute(
                "INSERT INTO organize_grants(grant_id,profile_id,skill_id,permission_id,directory_id,"
                "recursive_scope,enabled,revision,granted_at_utc,revoked_at_utc) VALUES (?,?,?,?,?,?,?,?,?,NULL) "
                "ON CONFLICT(profile_id,skill_id,permission_id,directory_id) DO UPDATE SET "
                "recursive_scope=excluded.recursive_scope,enabled=1,revision=excluded.revision,"
                "granted_at_utc=excluded.granted_at_utc,revoked_at_utc=NULL",
                (grant_id, profile_id, self.SKILL_ID, permission_id, directory_id,
                 int(recursive_scope), 1, revision, now),
            )
            self._audit(connection, action="directory_grant_created",
                        decision="granted", details={"permission": permission_id,
                        "directory_id": directory_id, "recursive_scope": bool(recursive_scope),
                        "revision": revision})
            after = self._active_plan_states(connection)
            self._audit_plan_state_changes(connection, before, after, "grant_changed")
            affected = tuple(sorted(pid for pid, state in before.items() if after.get(pid) != state))
            snapshot = GrantSnapshot(grant_id, profile_id, permission_id, directory_id,
                                     volume, file_id, revision, bool(recursive_scope))
        self._notify_changed(affected)
        return snapshot

    def revoke_grant(self, grant_id: str, *, user_confirmed: bool) -> bool:
        if user_confirmed is not True:
            raise FileOrganizationAuthorizationError("explicit user confirmation is required")
        now = _utc_now()
        with self.store.transaction() as connection:
            before = self._active_plan_states(connection)
            row = connection.execute(
                "SELECT revision,enabled,permission_id,directory_id FROM organize_grants "
                "WHERE grant_id=? AND profile_id=?", (grant_id, self.store.profile_id)
            ).fetchone()
            if row is None:
                raise FileOrganizationAuthorizationError("grant does not belong to this profile")
            if not int(row["enabled"]):
                return False
            connection.execute(
                "UPDATE organize_grants SET enabled=0,revision=?,revoked_at_utc=? WHERE grant_id=?",
                (int(row["revision"]) + 1, now, grant_id),
            )
            self._audit(connection, action="directory_grant_revoked", decision="revoked",
                        details={"permission": str(row["permission_id"]),
                                 "directory_id": str(row["directory_id"]),
                                 "grant_id": grant_id})
            after = self._active_plan_states(connection)
            self._audit_plan_state_changes(connection, before, after, "grant_revoked")
            affected = tuple(sorted(pid for pid, state in before.items() if after.get(pid) != state))
        self._notify_changed(affected)
        return True

    def set_directory_enabled(self, directory_id: str, enabled: bool,
                              *, user_confirmed: bool) -> None:
        if type(enabled) is not bool or user_confirmed is not True:
            raise FileOrganizationAuthorizationError("explicit user confirmation is required")
        now = _utc_now()
        with self.store.transaction() as connection:
            row = connection.execute(
                "SELECT enabled,revision FROM organize_directories WHERE directory_id=? AND profile_id=?",
                (directory_id, self.store.profile_id),
            ).fetchone()
            if row is None:
                raise FileOrganizationAuthorizationError("directory does not belong to this profile")
            if int(row["enabled"]) == int(enabled):
                return
            affected_before = self._active_plan_states(connection)
            connection.execute(
                "UPDATE organize_directories SET enabled=?,revision=?,updated_at_utc=? WHERE directory_id=?",
                (int(enabled), int(row["revision"]) + 1, now, directory_id),
            )
            if not enabled:
                grants = connection.execute(
                    "SELECT grant_id,revision FROM organize_grants WHERE directory_id=? AND enabled=1",
                    (directory_id,),
                ).fetchall()
                for grant in grants:
                    connection.execute(
                        "UPDATE organize_grants SET enabled=0,revision=?,revoked_at_utc=? WHERE grant_id=?",
                        (int(grant["revision"]) + 1, now, str(grant["grant_id"])),
                    )
            self._audit(connection, action="directory_state_changed",
                        decision="enabled" if enabled else "disabled",
                        details={"directory_id": directory_id, "grant_count": len(grants) if not enabled else 0})
            affected_after = self._active_plan_states(connection)
            self._audit_plan_state_changes(connection, affected_before, affected_after, "directory_disabled")
            affected = tuple(sorted(pid for pid, state in affected_before.items()
                                    if affected_after.get(pid) != state))
        self._notify_changed(affected)

    def snapshot(self, grant_id: str, expected_permission: PermissionRole) -> GrantSnapshot:
        rows = self.store.query(
            "SELECT g.grant_id,g.profile_id,g.permission_id,g.directory_id,g.revision,g.recursive_scope,"
            "g.enabled,g.revoked_at_utc,d.volume_serial_hex,d.file_id_hex,d.enabled AS directory_enabled "
            "FROM organize_grants g JOIN organize_directories d USING(directory_id) "
            "JOIN organize_skill_state s ON s.skill_id=g.skill_id "
            "WHERE g.grant_id=? AND g.profile_id=? AND s.enabled=1",
            (grant_id, self.store.profile_id),
        )
        if not rows:
            raise FileOrganizationAuthorizationError("grant is missing")
        r = rows[0]
        if (r["permission_id"] != expected_permission or not int(r["enabled"])
                or r["revoked_at_utc"] is not None or not int(r["directory_enabled"])):
            raise FileOrganizationAuthorizationError("grant is not currently authorized for this role")
        return GrantSnapshot(str(r["grant_id"]), str(r["profile_id"]), expected_permission,
                             str(r["directory_id"]), str(r["volume_serial_hex"]),
                             str(r["file_id_hex"]), int(r["revision"]), bool(r["recursive_scope"]))

    @staticmethod
    def _active_plan_states(connection: object) -> dict[str, str]:
        rows = connection.execute(
            "SELECT plan_id,state FROM organize_plans"
        ).fetchall()
        return {str(row["plan_id"]): str(row["state"]) for row in rows}

    def _audit_plan_state_changes(self, connection: object, before: Mapping[str, str],
                                  after: Mapping[str, str], reason: str) -> None:
        for plan_id, old_state in before.items():
            new_state = after.get(plan_id)
            if new_state is None or new_state == old_state:
                continue
            connection.execute(
                "INSERT INTO organize_audit(profile_id,plan_id,actor_kind,action,decision,"
                "occurred_at_utc,details_json) VALUES (?,?,'system','plan_invalidated',?,?,?)",
                (self.store.profile_id, plan_id, new_state, _utc_now(),
                 json.dumps({"reason": reason, "previous_state": old_state, "new_state": new_state},
                            ensure_ascii=False, sort_keys=True, separators=(",", ":"))),
            )

    def _audit(self, connection: object, *, action: str, decision: str,
               details: Mapping[str, object]) -> None:
        connection.execute(
            "INSERT INTO organize_audit(profile_id,actor_kind,action,decision,occurred_at_utc,details_json) "
            "VALUES (?,'user',?,?,?,?)",
            (self.store.profile_id, action, decision, _utc_now(),
             json.dumps(dict(details), ensure_ascii=False, sort_keys=True, separators=(",", ":"))),
        )
