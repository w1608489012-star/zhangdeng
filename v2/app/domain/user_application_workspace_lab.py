"""Explicitly selected, single-application registration for an isolated workspace lab.

The adapter owns no launch engine: V1 TaskService/ApplicationRegistry owns target
registration and grants, while WorkspaceEditor owns the saved workspace model.
Only a path returned by the explicit picker is inspected; no directory scan occurs.
"""
from __future__ import annotations

from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import secrets
import threading
from typing import Iterator


class UserApplicationLabError(ValueError):
    pass


class UserSelectedApplicationAdapter:
    def __init__(self, tasks, editor, fixture: dict, *, isolated_root, database_path, plan_adapter=None):
        self._tasks = tasks
        self._store = tasks.store
        self._editor = editor
        self._fixture = fixture
        self._root = Path(isolated_root).resolve(strict=True)
        self._database_path = Path(database_path)
        self._plan = plan_adapter
        self._lock = threading.RLock()
        self._owner_thread = threading.get_ident()
        self._closed = False
        self._unresolved = False
        self._unknown_operation = ""
        self._selected_path: Path | None = None
        self._canonical = ""
        self._identity: dict[str, int] = {}
        self._sha256 = ""
        self._target_id: int | None = None
        self._selected_name = ""
        self._status = "仅检查用户在文件选择器中明确选中的一个本机 .exe；不会扫描目录。"

    def _assert_owner(self):
        if self._closed or threading.get_ident() != self._owner_thread:
            raise UserApplicationLabError("应用登记实验不可用；操作保持阻断。")

    @property
    def enabled(self) -> bool:
        return not self._closed

    @property
    def status(self) -> str:
        return self._status

    @property
    def selected_name(self) -> str:
        return self._selected_name

    @property
    def content_sha256(self) -> str:
        return self._sha256

    @property
    def target_id(self) -> int | None:
        return self._target_id

    @property
    def registered(self) -> bool:
        return self._target_id is not None and not self._unresolved

    @property
    def authorized(self) -> bool:
        facts = self._read_target_facts()
        return bool(facts and facts["target"]["enabled"] and facts["grant"] is True)

    @property
    def unresolved(self) -> bool:
        return self._unresolved

    @property
    def can_register(self) -> bool:
        return bool(self._selected_path and self._target_id is None and not self._unresolved and not self._closed)

    @property
    def can_add_to_workspace(self) -> bool:
        if not self.registered or self._editor is None or self._editor.saved is None:
            return False
        if (self._editor.selected_workspace_id != self._fixture.get("workspace_id")
                or self._editor.dirty or self._editor.stale):
            return False
        return not self._editor.selected_draft_items

    @property
    def can_authorize(self) -> bool:
        if not self.registered or self._editor is None or self._editor.saved is None:
            return False
        saved = self._editor.saved
        if (self._editor.selected_workspace_id != self._fixture.get("workspace_id")
                or self._editor.dirty or self._editor.stale or len(saved.items) != 1
                or saved.items[0].target_id != self._target_id):
            return False
        facts = self._read_target_facts()
        return bool(facts and not facts["target"]["enabled"] and facts["grant"] is False)

    @property
    def can_revoke(self) -> bool:
        if not self.registered:
            return False
        if self._plan is not None and bool(getattr(self._plan, "has_unresolved_plan", False)):
            return False
        facts = self._read_target_facts()
        return bool(facts and facts["target"]["enabled"] and facts["grant"] is True)

    def select_executable(self, value: str) -> bool:
        self._assert_owner()
        with self._lock:
            if self._target_id is not None or self._unresolved:
                self._status = "登记已开始或状态未决；不能替换当前目标。"
                return False
            try:
                path, canonical, identity, digest = self._inspect_selected(value)
            except Exception as exc:
                self._status = str(exc)[:200]
                return False
            self._selected_path, self._canonical = path, canonical
            self._identity, self._sha256 = identity, digest
            self._selected_name = path.stem[:100]
            self._status = "已核对一个明确选中的本机 .exe。登记只建立目标记录，不保留启动授权。"
            return True

    @staticmethod
    def _is_local_path(path: Path) -> bool:
        value = str(path)
        if value.startswith(("\\\\", "\\\\?\\", "\\\\.\\")):
            return False
        drive, _tail = os.path.splitdrive(value)
        if os.name == "nt":
            if not drive:
                return False
            import ctypes
            get_drive_type = ctypes.windll.kernel32.GetDriveTypeW
            get_drive_type.argtypes = [ctypes.c_wchar_p]
            get_drive_type.restype = ctypes.c_uint
            root = drive + "\\"
            # Fixed and removable local disks only; reject mapped/network drives.
            return int(get_drive_type(root)) in {2, 3}
        return path.is_absolute()

    def _inspect_selected(self, value: str):
        from super_brain.applications import inspect_executable
        try:
            source = Path(str(value))
            if not source.is_absolute() or source.suffix.casefold() != ".exe":
                raise UserApplicationLabError("只接受用户明确选择的绝对路径 .exe 文件。")
            if not self._is_local_path(source):
                raise UserApplicationLabError("拒绝网络、设备或非本机路径；没有读取目标内容。")
            if source.is_symlink():
                raise UserApplicationLabError("拒绝符号链接目标；请直接选择本机 .exe 文件。")
            path, canonical, identity = inspect_executable(source)
            if path.is_symlink():
                raise UserApplicationLabError("拒绝解析到符号链接的目标。")
            attributes = getattr(path.stat(), "st_file_attributes", 0)
            if attributes & getattr(__import__("stat"), "FILE_ATTRIBUTE_REPARSE_POINT", 0x400):
                raise UserApplicationLabError("拒绝重解析点目标。")
            digest = self._hash_pinned_file(path, canonical, identity)
            return path, canonical, dict(identity), digest
        except UserApplicationLabError:
            raise
        except Exception as exc:
            raise UserApplicationLabError("所选应用不存在或无法安全核验；没有登记。") from exc

    @contextmanager
    def _pinned_file(self, path: Path, canonical: str, identity: dict[str, int]) -> Iterator[None]:
        """Keep the selected file read-only and non-replaceable while its bytes are hashed/launched."""
        if os.name != "nt":
            before = path.stat()
            if path.is_symlink():
                raise UserApplicationLabError("目标身份发生变化。")
            yield
            after = path.stat()
            if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns) != (
                after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns
            ):
                raise UserApplicationLabError("目标文件在核验期间发生变化。")
            return
        import ctypes
        from ctypes import wintypes
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        create_file = kernel32.CreateFileW
        create_file.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                                ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
        create_file.restype = wintypes.HANDLE
        close_handle = kernel32.CloseHandle
        close_handle.argtypes = [wintypes.HANDLE]
        close_handle.restype = wintypes.BOOL
        final_name = kernel32.GetFinalPathNameByHandleW
        final_name.argtypes = [wintypes.HANDLE, wintypes.LPWSTR, wintypes.DWORD, wintypes.DWORD]
        final_name.restype = wintypes.DWORD
        info = kernel32.GetFileInformationByHandle
        class FileInfo(ctypes.Structure):
            _fields_ = [("attributes", wintypes.DWORD), ("creation_low", wintypes.DWORD),
                        ("creation_high", wintypes.DWORD), ("access_low", wintypes.DWORD),
                        ("access_high", wintypes.DWORD), ("write_low", wintypes.DWORD),
                        ("write_high", wintypes.DWORD), ("volume", wintypes.DWORD),
                        ("size_high", wintypes.DWORD), ("size_low", wintypes.DWORD),
                        ("links", wintypes.DWORD), ("index_high", wintypes.DWORD),
                        ("index_low", wintypes.DWORD)]
        info.argtypes = [wintypes.HANDLE, ctypes.POINTER(FileInfo)]
        info.restype = wintypes.BOOL
        handle = create_file(str(path), 0x80000000, 0x00000001, None, 3, 0x00200000, None)
        invalid = wintypes.HANDLE(-1).value
        if handle == invalid:
            raise UserApplicationLabError("无法安全锁定所选应用文件；没有继续登记或启动。")
        try:
            file_info = FileInfo()
            if not info(handle, ctypes.byref(file_info)):
                raise UserApplicationLabError("无法核验所选应用文件身份。")
            if file_info.attributes & 0x400 or file_info.attributes & 0x10:
                raise UserApplicationLabError("所选目标是重解析点或目录；已拒绝。")
            buffer = ctypes.create_unicode_buffer(32768)
            length = int(final_name(handle, buffer, len(buffer), 0))
            if not length or length >= len(buffer):
                raise UserApplicationLabError("无法核验所选应用规范路径。")
            actual = buffer.value
            if actual.startswith("\\\\?\\"):
                actual = actual[4:]
            if os.path.normcase(os.path.normpath(actual)) != os.path.normcase(os.path.normpath(canonical)):
                raise UserApplicationLabError("所选应用规范路径发生变化。")
            from super_brain.applications import inspect_executable
            _current, _canonical, current_identity = inspect_executable(path)
            if dict(current_identity) != identity:
                raise UserApplicationLabError("所选应用文件身份已变化。")
            yield
            _current, _canonical, current_identity = inspect_executable(path)
            if dict(current_identity) != identity:
                raise UserApplicationLabError("所选应用在操作期间发生变化。")
        finally:
            close_handle(handle)

    def _hash_pinned_file(self, path: Path, canonical: str, identity: dict[str, int]) -> str:
        digest = hashlib.sha256()
        with self._pinned_file(path, canonical, identity):
            with path.open("rb") as stream:
                for block in iter(lambda: stream.read(1024 * 1024), b""):
                    digest.update(block)
        return digest.hexdigest()

    def validate_file_fingerprint(self) -> bool:
        """File-only recheck safe for the launch worker; no SQLite access."""
        with self._lock:
            if not self._selected_path or not self._canonical or not self._sha256:
                return False
            try:
                current = self._hash_pinned_file(self._selected_path, self._canonical, self._identity)
                return secrets.compare_digest(current, self._sha256)
            except Exception:
                return False

    def pin_file_for_launch(self):
        if not self._selected_path:
            raise UserApplicationLabError("没有已登记的所选应用。")
        return self._pinned_file(self._selected_path, self._canonical, self._identity)

    def register_selected(self) -> bool:
        self._assert_owner()
        with self._lock:
            if not self.can_register or not self._selected_path:
                self._status = "当前没有可登记的已核验目标。"
                return False
            try:
                self._assert_file_unchanged()
                self._install_target_guard()
                try:
                    returned_id = self._tasks.register_application(str(self._selected_path))
                except Exception:
                    returned_id = None
                    # V1 may have committed before a notification failed. Recover only by exact path facts.
                target_id = int(returned_id) if returned_id is not None else self._find_exact_target_id()
                if target_id is None:
                    self._unresolved = True
                    self._unknown_operation = "register"
                    self._status = "登记结果未知；没有重试，目标身份保持锁定。请只读核验。"
                    return False
                target = self._store.get_application_target(target_id)
                if target is not None and bool(target["enabled"]):
                    try:
                        self._tasks.set_application_enabled(target_id, False)
                    except Exception:
                        pass
                verified = self._read_target_facts(target_id)
                if not self._facts_prove_registered_ungranted(verified):
                    self._unresolved = True
                    self._unknown_operation = "register"
                    self._status = "V1 登记回读无法证明目标处于未授权状态；登记保持 UNKNOWN，禁止启动。"
                    return False
                self._target_id = target_id
                self._fixture.update({
                    "user_selected": True,
                    "workspace_id": str(self._fixture["workspace_id"]),
                    "target_id": target_id,
                    "executable_path": str(self._selected_path),
                    "canonical_path": self._canonical,
                    "file_identity_json": json.dumps(self._identity, sort_keys=True),
                    "sha256": self._sha256,
                    "root": self._root,
                })
                self._status = "V1 已登记并独立回读；权限当前为未授权。请先加入工作空间并保存。"
                return True
            except Exception as exc:
                self._status = str(exc)[:200]
                return False

    def _assert_file_unchanged(self):
        if not self._selected_path:
            raise UserApplicationLabError("没有已选择的本机 .exe。")
        digest = self._hash_pinned_file(self._selected_path, self._canonical, self._identity)
        if not secrets.compare_digest(digest, self._sha256):
            raise UserApplicationLabError("所选应用内容指纹已变化；请重新选择，未执行启动。")

    def _install_target_guard(self):
        connection = self._store.connection
        if connection.in_transaction:
            raise UserApplicationLabError("隔离数据库事务状态不明；登记入口保持阻断。")
        existing = connection.execute("SELECT COUNT(*) FROM application_targets").fetchone()[0]
        if int(existing) != 0:
            raise UserApplicationLabError("隔离数据库已有其他应用目标；拒绝把用户应用加入此会话。")
        quote = lambda value: str(connection.execute("SELECT quote(?)", (value,)).fetchone()[0])
        path, canonical = quote(str(self._selected_path)), quote(self._canonical)
        identity = quote(json.dumps(self._identity, sort_keys=True))
        statements = {
            "user_app_target_insert_guard": f"""CREATE TRIGGER user_app_target_insert_guard
                BEFORE INSERT ON application_targets
                WHEN NEW.executable_path != {path} OR NEW.canonical_path != {canonical}
                  OR NEW.file_identity_json != {identity}
                BEGIN SELECT RAISE(ABORT, 'user-selected app identity is not allowlisted'); END""",
            "user_app_target_identity_guard": f"""CREATE TRIGGER user_app_target_identity_guard
                BEFORE UPDATE OF id, executable_path, canonical_path, file_identity_json ON application_targets
                WHEN OLD.executable_path = {path} OR OLD.canonical_path = {canonical}
                BEGIN SELECT RAISE(ABORT, 'user-selected app identity is immutable'); END""",
            "user_app_target_delete_guard": f"""CREATE TRIGGER user_app_target_delete_guard
                BEFORE DELETE ON application_targets
                WHEN OLD.executable_path = {path} OR OLD.canonical_path = {canonical}
                BEGIN SELECT RAISE(ABORT, 'user-selected app target is retained for audit'); END""",
        }
        names = {str(row[0]) for row in connection.execute("SELECT name FROM sqlite_master WHERE type='trigger'")}
        if names.intersection(statements):
            raise UserApplicationLabError("应用身份保护已存在但来源无法核验；拒绝写入。")
        with connection:
            for statement in statements.values():
                connection.execute(statement)

    def _find_exact_target_id(self) -> int | None:
        rows = self._store.connection.execute(
            "SELECT id, executable_path, canonical_path, file_identity_json FROM application_targets WHERE canonical_path=? LIMIT 2",
            (self._canonical,),
        ).fetchall()
        if len(rows) != 1:
            return None
        row = rows[0]
        if (str(row["executable_path"]) != str(self._selected_path)
                or json.loads(str(row["file_identity_json"])) != self._identity):
            return None
        return int(row["id"])

    def _read_target_facts(self, target_id: int | None = None):
        expected = self._target_id if target_id is None else target_id
        if expected is None:
            return None
        from super_brain.storage import LocalStore
        reader = LocalStore(self._database_path)
        try:
            rows = reader.connection.execute(
                "SELECT id, display_name, executable_path, canonical_path, file_identity_json, enabled "
                "FROM application_targets WHERE canonical_path=? ORDER BY id LIMIT 2", (self._canonical,),
            ).fetchall()
            grants = reader.connection.execute(
                "SELECT id, enabled, updated_at_utc FROM permission_grants "
                "WHERE target_id=? AND skill_id='app.launch' AND permission='application.launch' ORDER BY id LIMIT 2",
                (int(expected),),
            ).fetchall()
            grant_audit = reader.connection.execute(
                "SELECT id, decision, occurred_at_utc FROM permission_audit "
                "WHERE target_id=? AND skill_id='app.launch' AND permission='application.launch' "
                "AND action='application_grant_changed' ORDER BY id DESC LIMIT 1",
                (int(expected),),
            ).fetchone()
            if len(rows) != 1 or int(rows[0]["id"]) != int(expected):
                return None
            row = dict(rows[0])
            if (str(row["executable_path"]) != str(self._selected_path)
                    or str(row["canonical_path"]) != self._canonical
                    or json.loads(str(row["file_identity_json"])) != self._identity
                    or len(grants) != 1 or grant_audit is None
                    or bool(grants[0]["enabled"]) != (str(grant_audit["decision"]) == "granted")
                    or str(grants[0]["updated_at_utc"]) != str(grant_audit["occurred_at_utc"])):
                return None
            audits = reader.permission_audit(limit=1000)
            bound = [dict(x) for x in audits if int(x["target_id"] or -1) == int(expected)
                     and str(x["permission"]) == "application.launch" and str(x["skill_id"]) == "app.launch"]
            return {"target": row, "grant": bool(grants[0]["enabled"]),
                    "grant_updated_at": str(grants[0]["updated_at_utc"]),
                    "grant_epoch": int(grant_audit["id"]), "audits": bound}
        except Exception:
            return None
        finally:
            reader.close()

    @staticmethod
    def _facts_prove_registered_ungranted(facts) -> bool:
        if not facts or facts["target"]["enabled"] or facts["grant"] is not False:
            return False
        rows = facts["audits"]
        registered = [x for x in rows if x["action"] in {"application_registered", "application_reauthorized"}
                      and x["decision"] == "granted"]
        revoked = [x for x in rows if x["action"] == "application_grant_changed" and x["decision"] == "revoked"]
        return len(registered) == 1 and bool(revoked)

    def add_selected_target_to_workspace(self) -> bool:
        self._assert_owner()
        with self._lock:
            if not self.registered or not self.can_add_to_workspace:
                self._status = "请选择专用隔离工作空间并解决草稿、版本或未决状态。"
                return False
            try:
                self._assert_registered_target(require_authorized=False)
                from domain.workspace_core import WorkspaceTargetView
                self._editor.edit_items((WorkspaceTargetView(
                    "application", int(self._target_id), self._selected_name,
                    False, "disabled",
                ),))
                self._status = "所选应用已加入工作空间草稿；尚未保存、授权或启动。"
                return True
            except Exception:
                self._status = "应用身份无法复核；没有加入工作空间草稿。"
                return False

    def authorize_selected_target(self) -> bool:
        self._assert_owner()
        with self._lock:
            if not self.can_authorize or not self._assert_registered_target(require_authorized=False):
                self._status = "仅在目标已加入并保存到当前隔离工作空间后，才能单独确认启动授权。"
                return False
            target_id = int(self._target_id)
            try:
                self._tasks.set_application_enabled(target_id, True)
            except Exception:
                # A committed grant can be recovered only by an independent read.
                pass
            facts = self._read_target_facts(target_id)
            if facts and bool(facts["target"]["enabled"]) and facts["grant"] is True:
                refreshed = self._editor.reload_selected()
                suffix = (
                    "工作空间状态已重新读取。" if refreshed
                    else "授权事实已确认；请重新读取工作空间后再预览。"
                )
                self._status = (
                    "V1 逐项目标启动权限已单独确认并回读；" + suffix
                    + "仍须生成预览并再次授权本次启动。"
                )
                return True
            self._unresolved = True
            self._unknown_operation = "authorize"
            self._status = "授权结果未能核实；UNKNOWN，禁止预览和启动。"
            return False

    def revoke_selected_target(self) -> bool:
        self._assert_owner()
        with self._lock:
            if not self.can_revoke:
                self._status = "存在待处理计划或当前没有可撤销的目标授权。"
                return False
            target_id = int(self._target_id)
            try:
                self._tasks.set_application_enabled(target_id, False)
            except Exception:
                pass
            facts = self._read_target_facts(target_id)
            if facts and not facts["target"]["enabled"] and facts["grant"] is False:
                self._status = "V1 已撤销此目标权限并独立回读；旧预览不能继续使用。"
                return True
            self._unresolved = True
            self._unknown_operation = "revoke"
            self._status = "撤权结果未能核实；UNKNOWN，禁止新操作。"
            return False

    def _assert_registered_target(self, *, require_authorized: bool, verify_content: bool = True) -> bool:
        if not self._target_id or (verify_content and not self.validate_file_fingerprint()):
            raise UserApplicationLabError("应用文件身份或内容指纹已变化；拒绝继续。")
        from super_brain.applications import inspect_executable
        path, canonical, identity = inspect_executable(self._selected_path)
        if (str(path) != str(self._selected_path) or canonical != self._canonical
                or identity != self._identity):
            raise UserApplicationLabError("应用规范路径或 V1 文件身份发生变化。")
        target = self._store.get_application_target(int(self._target_id))
        if (target is None or str(target["executable_path"]) != str(self._selected_path)
                or str(target["canonical_path"]) != self._canonical
                or json.loads(str(target["file_identity_json"])) != self._identity):
            raise UserApplicationLabError("隔离 SQLite 中的应用身份与当前所选文件不一致。")
        facts = self._read_target_facts(int(self._target_id))
        if not facts or (require_authorized and (not facts["target"]["enabled"] or not facts["grant"])):
            raise UserApplicationLabError("隔离 SQLite 中的目标权限状态无法证明。")
        return True

    def _assert_fixture_binding(self):
        if (self._editor is None or self._editor.saved is None
                or self._editor.selected_workspace_id != self._fixture.get("workspace_id")
                or self._editor.dirty or self._editor.stale):
            raise UserApplicationLabError("当前不是已保存且无草稿的专用隔离工作空间。")
        snapshot = self._editor.repository.get_workspace(self._fixture["workspace_id"])
        if snapshot != self._editor.saved or len(snapshot.items) != 1:
            raise UserApplicationLabError("工作空间保存版本或目标数量无法核验。")
        if snapshot.items[0].target_id != self._target_id or snapshot.items[0].target_type != "application":
            raise UserApplicationLabError("保存工作空间没有绑定当前唯一目标。")

    def recheck(self) -> bool:
        self._assert_owner()
        with self._lock:
            if not self._unresolved:
                return False
            target_id = self._target_id or self._find_exact_target_id()
            facts = self._read_target_facts(target_id) if target_id else None
            if not facts or not self.validate_file_fingerprint():
                self._status = "只读事实仍不足；UNKNOWN 锁保持有效。"
                return False
            if self._unknown_operation == "register" and not self._facts_prove_registered_ungranted(facts):
                self._status = "登记事实尚未证明处于未授权状态；UNKNOWN 锁保持有效。"
                return False
            if self._unknown_operation == "authorize" and not (facts["target"]["enabled"] and facts["grant"] is True):
                self._status = "授权事实尚未证明；UNKNOWN 锁保持有效。"
                return False
            if self._unknown_operation == "revoke" and (facts["target"]["enabled"] or facts["grant"] is not False):
                self._status = "撤权事实尚未证明；UNKNOWN 锁保持有效。"
                return False
            self._target_id = int(target_id)
            if self._unknown_operation == "register":
                self._fixture.update({
                    "user_selected": True, "target_id": int(target_id),
                    "executable_path": str(self._selected_path),
                    "canonical_path": self._canonical,
                    "file_identity_json": json.dumps(self._identity, sort_keys=True),
                    "sha256": self._sha256, "root": self._root,
                })
            self._unresolved = False
            self._unknown_operation = ""
            self._status = "只读回读确认原操作结果；没有重放。"
            return True

    def close(self):
        with self._lock:
            if self._unresolved:
                self._status = "登记或授权 UNKNOWN 未解决；拒绝关闭并保留隔离数据库。"
                return False
            self._closed = True
            self._status = "本机应用登记实验已关闭。"
            return True
