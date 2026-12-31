"""Explicitly selected application registration for an isolated workspace lab.

The adapter owns no launch engine: V1 TaskService/ApplicationRegistry owns target
registration and grants, while WorkspaceEditor owns the saved workspace model.
Only paths returned one at a time by the explicit picker are inspected; no directory scan occurs.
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
    def __init__(self, tasks, editor, fixture: dict | None, *, isolated_root, database_path, plan_adapter=None):
        self._tasks = tasks
        self._store = tasks.store
        self._editor = editor
        self._fixture = fixture if isinstance(fixture, dict) else None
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
        self._selected_conflict_id: int | None = None
        self._registered_targets: dict[int, dict] = {}
        self._canonical_targets: dict[str, int] = {}
        self._availability: dict[int, str] = {}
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
        return (self._target_id is not None and self._target_id in self._registered_targets
                and self._selected_conflict_id is None and not self._unresolved)

    @property
    def registered_targets(self) -> tuple[dict, ...]:
        rows = []
        for target_id, record in self._registered_targets.items():
            facts = self._read_target_facts(target_id)
            fingerprint_ok = self.validate_file_fingerprint(target_id)
            reason = self._availability.get(int(target_id), "")
            if not fingerprint_ok:
                reason = "文件缺失或身份/内容指纹已变化；启动入口保持阻断。"
            elif facts is None:
                reason = "V1 登记或权限事实无法核验；启动入口保持阻断。"
            elif not facts["target"]["enabled"] or not facts["grant"]:
                reason = "V1 启动权限当前未启用；需重新单独确认后才能生成计划。"
            rows.append({
                "target_id": int(target_id), "display_name": str(record["name"]),
                "authorized": bool(fingerprint_ok and facts and facts["grant"] and facts["target"]["enabled"]),
                "available": bool(fingerprint_ok and facts),
                "reason": reason,
            })
        return tuple(rows)

    def window_target_snapshots(self) -> tuple[dict, ...]:
        """Return registered identities for explicit window refresh only.

        Paths and file identities remain inside Python. The window page receives
        only safe application labels, live HWND summaries, and opaque tokens.
        Launch permission is reported separately; it is not silently treated as
        window-switch permission.
        """
        self._assert_owner()
        with self._lock:
            if self._unresolved:
                return ()
            if len(self._registered_targets) > 1000:
                raise UserApplicationLabError("已登记应用数量超出窗口核验上限；窗口刷新保持阻断。")
            result = []
            for target_id, record in self._registered_targets.items():
                facts = self._read_target_facts(int(target_id))
                # Window refresh is a read-only, bounded metadata check. It does
                # not hash entire executables; the V1 launch/activation path
                # rechecks the full registered fingerprint before acting.
                path_valid = False
                if facts:
                    from super_brain.applications import inspect_executable
                    try:
                        path, canonical, identity = inspect_executable(record["path"])
                        path_valid = True
                        identity_valid = (
                            str(path) == str(record["path"])
                            and canonical == str(record["canonical"])
                            and dict(identity) == record["identity"]
                            and str(facts["target"]["executable_path"]) == str(record["path"])
                            and str(facts["target"]["canonical_path"]) == str(record["canonical"])
                        )
                    except Exception:
                        path_valid = False
                        identity_valid = False
                else:
                    identity_valid = False
                available = bool(path_valid and identity_valid)
                result.append({
                    "target_id": int(target_id),
                    "path": str(record["path"]),
                    "canonical_path": str(record["canonical"]),
                    "file_identity": dict(record["identity"]),
                    # Kept internal for the activation gate; the backend does
                    # not read it during enumeration and QML never receives it.
                    "sha256": str(record["sha256"]),
                    "display_name": str(record["name"]),
                    "available": available,
                    "launch_authorized": bool(available and facts["grant"]
                                              and facts["target"]["enabled"]),
                    "reason": "身份与内容已复核" if available
                        else "登记事实、文件身份或内容指纹无法核验",
                })
            return tuple(result)

    def restore_registered_targets(self) -> int:
        """Rehydrate only V2-bound app identities, then recheck files read-only."""
        self._assert_owner()
        with self._lock:
            table = self._store.connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='v2_selected_app_targets'"
            ).fetchone()
            if table is None:
                self._status = "已打开持久工作空间；尚无已登记应用。"
                return 0
            rows = self._store.connection.execute(
                "SELECT target_id, executable_path, canonical_path, file_identity_json, sha256, registration_pending "
                "FROM v2_selected_app_targets ORDER BY canonical_path LIMIT 1001"
            ).fetchall()
            if len(rows) > 1000:
                self._unresolved = True
                self._unknown_operation = "restore"
                self._status = "已登记应用数量超出安全核验上限；只读保留并阻断写入。"
                return 0
            restored = 0
            for row in rows:
                try:
                    path = str(row["executable_path"])
                    canonical = str(row["canonical_path"])
                    identity = json.loads(str(row["file_identity_json"]))
                    digest = str(row["sha256"])
                    if (not Path(path).is_absolute() or not canonical or not isinstance(identity, dict)
                            or len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest)):
                        raise ValueError("invalid persisted identity")
                    target_id = int(row["target_id"]) if row["target_id"] is not None else None
                    record = {
                        "target_id": target_id, "path": Path(path), "canonical": canonical,
                        "identity": {str(k): int(v) for k, v in identity.items()},
                        "sha256": digest, "name": Path(path).stem[:100],
                    }
                    if bool(row["registration_pending"]):
                        if target_id is not None:
                            raise ValueError("pending binding has target id")
                        self._selected_path = Path(path)
                        self._canonical = canonical
                        self._identity = dict(record["identity"])
                        self._sha256 = digest
                        self._selected_name = record["name"]
                        self._unresolved = True
                        self._unknown_operation = "register"
                        self._status = "发现上次登记尚未核验的记录；启动和新登记均被阻断，请进行只读核验。"
                        continue
                    if target_id is None:
                        raise ValueError("registered binding has no target id")
                    target = self._store.get_application_target(target_id)
                    if (target is None or str(target["executable_path"]) != path
                            or str(target["canonical_path"]) != canonical
                            or json.loads(str(target["file_identity_json"])) != record["identity"]):
                        raise ValueError("V1 target identity differs from V2 binding")
                    record["name"] = str(target["display_name"])
                    self._registered_targets[target_id] = record
                    self._canonical_targets[canonical] = target_id
                    if self.validate_file_fingerprint(target_id):
                        self._availability[target_id] = "已重新核对本机文件身份与 SHA-256。"
                    else:
                        self._availability[target_id] = "文件缺失或身份/内容指纹已变化；启动入口保持阻断。"
                    restored += 1
                except Exception:
                    self._unresolved = True
                    self._unknown_operation = "restore"
                    self._status = "已保存应用身份与 V1 登记事实不一致；保持只读并阻断新操作。"
                    return restored
            if not self._unresolved:
                self._status = f"已恢复 {restored} 条应用登记；权限从 V1 事实读取，文件身份已重新核验。"
            return restored

    def select_registered_target(self, target_id: int) -> bool:
        """Select a previously registered target without accepting a path from QML."""
        self._assert_owner()
        with self._lock:
            if self._unresolved:
                self._status = "存在未决登记或授权；不能切换已登记目标。"
                return False
            record = self._record(int(target_id))
            if record is None:
                self._status = "该目标不是本次隔离会话明确登记的应用。"
                return False
            try:
                path, canonical, identity, digest = self._inspect_selected(str(record["path"]))
                if (canonical != record["canonical"] or identity != record["identity"]
                        or not secrets.compare_digest(digest, record["sha256"])):
                    raise UserApplicationLabError("已登记目标身份或内容指纹已变化；拒绝选择。")
                self._selected_path, self._canonical = path, canonical
                self._identity, self._sha256 = identity, digest
                self._target_id = int(target_id)
                self._selected_name = str(record["name"])
                self._selected_conflict_id = None
                self._assert_registered_target(
                    target_id=int(target_id), require_authorized=False, verify_content=False,
                )
                self._status = "已选择本次会话登记目标；其授权状态按当前 V1 事实显示。"
                return True
            except Exception as exc:
                self._selected_conflict_id = int(target_id)
                self._status = str(exc)[:200]
                return False

    @property
    def authorized(self) -> bool:
        if not self.registered:
            return False
        facts = self._read_target_facts(self._target_id)
        return bool(facts and facts["target"]["enabled"] and facts["grant"] is True)

    @property
    def unresolved(self) -> bool:
        return self._unresolved

    @property
    def can_register(self) -> bool:
        return bool(self._selected_path and self._target_id is None and self._selected_conflict_id is None
                    and not self._unresolved and not self._closed)

    @property
    def can_add_to_workspace(self) -> bool:
        if not self.registered or self._editor is None or self._editor.saved is None:
            return False
        if (self._editor.selected_workspace_id is None
                or self._editor.stale or not self._editor.saved.enabled):
            return False
        return not any(x.target_type == "application" and int(x.target_id) == int(self._target_id)
                       for x in self._editor.selected_draft_items)

    @property
    def can_authorize(self) -> bool:
        if not self.registered or self._editor is None or self._editor.saved is None:
            return False
        saved = self._editor.saved
        if (self._editor.selected_workspace_id is None
                or self._editor.dirty or self._editor.stale
                or not any(x.target_type == "application" and x.target_id == self._target_id
                           for x in saved.items)):
            return False
        facts = self._read_target_facts(self._target_id)
        return bool(facts and not facts["target"]["enabled"] and facts["grant"] is False)

    @property
    def can_authorize_standalone(self) -> bool:
        """Whether a registered app can receive an explicit app-page launch grant."""
        if not self.registered or self._unresolved or not self.validate_file_fingerprint(self._target_id):
            return False
        try:
            self._assert_registered_target(
                target_id=int(self._target_id), require_authorized=False,
            )
        except Exception:
            return False
        facts = self._read_target_facts(int(self._target_id))
        # sqlite3 returns 0/1 here, not Python's singleton False/True. Compare
        # the persisted state semantically so an actually disabled target can
        # receive its explicit standalone grant.
        return bool(facts and not bool(facts["target"]["enabled"]) and facts["grant"] is False)

    @property
    def can_revoke(self) -> bool:
        if not self.registered:
            return False
        if self._plan is not None and bool(getattr(self._plan, "has_unresolved_plan", False)):
            return False
        facts = self._read_target_facts(self._target_id)
        return bool(facts and facts["target"]["enabled"] and facts["grant"] is True)

    def select_executable(self, value: str) -> bool:
        self._assert_owner()
        with self._lock:
            if self._unresolved:
                self._status = "登记或授权状态未决；不能切换目标。"
                return False
            try:
                path, canonical, identity, digest = self._inspect_selected(value)
            except Exception as exc:
                self._status = str(exc)[:200]
                return False
            self._selected_path, self._canonical = path, canonical
            self._identity, self._sha256 = identity, digest
            self._selected_name = path.stem[:100]
            self._selected_conflict_id = None
            existing_id = self._canonical_targets.get(canonical)
            if existing_id is not None:
                record = self._registered_targets[existing_id]
                self._target_id = int(existing_id)
                self._selected_name = str(record["name"])
                if record["identity"] != identity or not secrets.compare_digest(record["sha256"], digest):
                    self._selected_conflict_id = int(existing_id)
                    self._status = "所选路径已登记为不同文件身份；旧身份保留，本次选择不能重新登记。"
                    return False
                self._status = "已重新选择当前会话中登记的目标；请按其现有授权状态继续。"
                return True
            rows = self._store.connection.execute(
                "SELECT id FROM application_targets WHERE canonical_path=? ORDER BY id LIMIT 2",
                (canonical,),
            ).fetchall()
            if rows:
                self._selected_conflict_id = int(rows[0]["id"])
                self._target_id = int(rows[0]["id"])
                self._status = "所选路径已存在于隔离登记表，但不属于本次明确登记链；拒绝接管其身份。"
                return False
            self._target_id = None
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
        from super_brain.file_operations import FileSafetyError, _assert_no_reparse_components
        try:
            source = Path(str(value))
            if not source.is_absolute() or source.suffix.casefold() != ".exe":
                raise UserApplicationLabError("只接受用户明确选择的绝对路径 .exe 文件。")
            if not self._is_local_path(source):
                raise UserApplicationLabError("拒绝网络、设备或非本机路径；没有读取目标内容。")
            # Inspect the original spelling before any canonicalization. This
            # rejects a Junction or other reparse point in an ancestor, not
            # just a reparse point on the selected executable itself.
            def explain_path_check_failure(exc: BaseException) -> str:
                cause = exc.__cause__ or exc.__context__
                if isinstance(exc, FileNotFoundError) or isinstance(cause, FileNotFoundError) \
                        or str(exc).startswith("路径组件不存在："):
                    return "所选应用路径不存在；没有登记。"
                if isinstance(exc, PermissionError) or isinstance(cause, PermissionError):
                    if getattr(cause or exc, "winerror", None) == 32:
                        return "所选应用当前无法读取（可能正被占用）；没有登记。"
                    return "没有足够权限核验所选应用路径；没有登记。"
                if str(exc).startswith("不支持符号链接或重解析路径："):
                    return "所选应用路径包含符号链接或重解析点；拒绝登记。"
                if isinstance(cause, OSError):
                    return "读取所选应用路径时发生系统错误；没有登记。"
                return "所选应用路径无法安全核验；没有登记。"

            try:
                _assert_no_reparse_components(Path(os.path.abspath(source)))
            except FileSafetyError as exc:
                raise UserApplicationLabError(explain_path_check_failure(exc)) from exc
            except (FileNotFoundError, PermissionError) as exc:
                raise UserApplicationLabError(explain_path_check_failure(exc)) from exc
            path, canonical, identity = inspect_executable(source)
            try:
                _assert_no_reparse_components(Path(os.path.abspath(path)))
            except FileSafetyError as exc:
                message = explain_path_check_failure(exc)
                if message.startswith("所选应用路径包含符号链接或重解析点"):
                    message = "解析后的应用路径包含重解析点；拒绝登记。"
                raise UserApplicationLabError(message) from exc
            except (FileNotFoundError, PermissionError) as exc:
                raise UserApplicationLabError(explain_path_check_failure(exc)) from exc
            attributes = getattr(path.stat(), "st_file_attributes", 0)
            if attributes & getattr(__import__("stat"), "FILE_ATTRIBUTE_REPARSE_POINT", 0x400):
                raise UserApplicationLabError("拒绝重解析点目标。")
            digest = self._hash_pinned_file(path, canonical, identity)
            return path, canonical, dict(identity), digest
        except UserApplicationLabError:
            raise
        except FileNotFoundError as exc:
            raise UserApplicationLabError("所选应用不存在；没有登记。") from exc
        except PermissionError as exc:
            if getattr(exc, "winerror", None) == 32:
                raise UserApplicationLabError("所选应用当前无法读取（可能正被占用）；没有登记。") from exc
            raise UserApplicationLabError("没有足够权限核验所选应用；没有登记。") from exc
        except FileSafetyError as exc:
            raise UserApplicationLabError("所选应用身份或路径属性无法安全核验；没有登记。") from exc
        except Exception as exc:
            raise UserApplicationLabError("读取所选应用信息失败；没有登记。") from exc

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

    def _record(self, target_id: int | None = None) -> dict | None:
        target_id = self._target_id if target_id is None else int(target_id)
        return self._registered_targets.get(target_id) if target_id is not None else None

    def validate_file_fingerprint(self, target_id: int | None = None) -> bool:
        """File-only recheck safe for the launch worker; no SQLite access."""
        with self._lock:
            record = self._record(target_id)
            path = record["path"] if record else self._selected_path
            canonical = record["canonical"] if record else self._canonical
            identity = record["identity"] if record else self._identity
            expected_hash = record["sha256"] if record else self._sha256
            if not path or not canonical or not expected_hash:
                return False
            try:
                current = self._hash_pinned_file(path, canonical, identity)
                return secrets.compare_digest(current, expected_hash)
            except Exception:
                return False

    def pin_file_for_launch(self, target_id: int | None = None):
        record = self._record(target_id)
        path = record["path"] if record else self._selected_path
        canonical = record["canonical"] if record else self._canonical
        identity = record["identity"] if record else self._identity
        if not path:
            raise UserApplicationLabError("没有已登记的所选应用。")
        return self._pinned_file(path, canonical, identity)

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
                record = {
                    "target_id": target_id, "path": self._selected_path,
                    "canonical": self._canonical, "identity": dict(self._identity),
                    "sha256": self._sha256, "name": self._selected_name,
                }
                self._registered_targets[target_id] = record
                self._canonical_targets[self._canonical] = target_id
                self._availability[target_id] = "已在本次操作中核对本机文件身份与 SHA-256。"
                with self._store.connection:
                    self._store.connection.execute(
                        "UPDATE v2_selected_app_targets SET target_id=?, registration_pending=0 "
                        "WHERE canonical_path=? AND executable_path=? AND file_identity_json=?",
                        (target_id, self._canonical, str(self._selected_path),
                         json.dumps(self._identity, sort_keys=True)),
                    )
                if self._fixture is not None:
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
                self._status = "V1 已登记并独立回读；权限当前为未授权。请将此目标加入工作空间并保存。"
                return True
            except Exception as exc:
                self._status = str(exc)[:200]
                return False

    def _assert_file_unchanged(self, target_id: int | None = None):
        record = self._record(target_id)
        path = record["path"] if record else self._selected_path
        canonical = record["canonical"] if record else self._canonical
        identity = record["identity"] if record else self._identity
        expected_hash = record["sha256"] if record else self._sha256
        if not path:
            raise UserApplicationLabError("没有已选择的本机 .exe。")
        digest = self._hash_pinned_file(path, canonical, identity)
        if not secrets.compare_digest(digest, expected_hash):
            raise UserApplicationLabError("所选应用内容指纹已变化；请重新选择，未执行启动。")

    def _install_target_guard(self):
        connection = self._store.connection
        if connection.in_transaction:
            raise UserApplicationLabError("隔离数据库事务状态不明；登记入口保持阻断。")
        existing = connection.execute("SELECT name FROM sqlite_master WHERE type='table' "
                                       "AND name='v2_selected_app_targets'").fetchone()
        names = {str(row[0]) for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='trigger'")}
        required = {"user_app_target_insert_guard", "user_app_target_identity_guard",
                    "user_app_target_delete_guard"}
        if existing is None and names.intersection(required):
            raise UserApplicationLabError("应用身份保护不完整；拒绝登记。")
        if existing is None:
            existing_targets = connection.execute("SELECT COUNT(*) FROM application_targets").fetchone()[0]
            if int(existing_targets) != 0:
                raise UserApplicationLabError("隔离数据库已有未由本次用户选择建立的应用目标；拒绝接管。")
            with connection:
                connection.execute("""CREATE TABLE v2_selected_app_targets (
                    target_id INTEGER UNIQUE, executable_path TEXT NOT NULL UNIQUE,
                    canonical_path TEXT PRIMARY KEY, file_identity_json TEXT NOT NULL,
                    sha256 TEXT NOT NULL, registration_pending INTEGER NOT NULL CHECK(registration_pending IN (0,1)))""")
                connection.execute("""CREATE TRIGGER user_app_target_insert_guard
                    BEFORE INSERT ON application_targets
                    WHEN NOT EXISTS (SELECT 1 FROM v2_selected_app_targets a
                        WHERE a.registration_pending=1 AND a.executable_path=NEW.executable_path
                          AND a.canonical_path=NEW.canonical_path
                          AND a.file_identity_json=NEW.file_identity_json)
                    BEGIN SELECT RAISE(ABORT, 'user-selected app identity is not allowlisted'); END""")
                connection.execute("""CREATE TRIGGER user_app_target_identity_guard
                    BEFORE UPDATE OF id, executable_path, canonical_path, file_identity_json ON application_targets
                    WHEN EXISTS (SELECT 1 FROM v2_selected_app_targets a WHERE a.target_id=OLD.id)
                    BEGIN SELECT RAISE(ABORT, 'user-selected app identity is immutable'); END""")
                connection.execute("""CREATE TRIGGER user_app_target_delete_guard
                    BEFORE DELETE ON application_targets
                    WHEN EXISTS (SELECT 1 FROM v2_selected_app_targets a WHERE a.target_id=OLD.id)
                    BEGIN SELECT RAISE(ABORT, 'user-selected app target is retained for audit'); END""")
        elif names.intersection(required) != required:
            raise UserApplicationLabError("应用身份保护不完整；拒绝登记。")
        row = connection.execute(
            "SELECT target_id, executable_path, file_identity_json, sha256, registration_pending "
            "FROM v2_selected_app_targets WHERE canonical_path=?", (self._canonical,),
        ).fetchone()
        identity_json = json.dumps(self._identity, sort_keys=True)
        if row is not None:
            if (row["target_id"] is not None or not bool(row["registration_pending"])
                    or str(row["executable_path"]) != str(self._selected_path)
                    or str(row["file_identity_json"]) != identity_json
                    or not secrets.compare_digest(str(row["sha256"]), self._sha256)):
                raise UserApplicationLabError("所选目标已绑定其他登记事实；拒绝重复登记。")
            return
        with connection:
            connection.execute(
                "INSERT INTO v2_selected_app_targets"
                "(executable_path, canonical_path, file_identity_json, sha256, registration_pending) "
                "VALUES (?, ?, ?, ?, 1)",
                (str(self._selected_path), self._canonical, identity_json, self._sha256),
            )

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
        record = self._record(int(expected))
        if record is not None:
            executable_path = str(record["path"])
            canonical_path = str(record["canonical"])
            identity = dict(record["identity"])
            identity_json = json.dumps(identity, sort_keys=True)
            expected_sha = str(record["sha256"])
        elif self._target_id == int(expected) or self._target_id is None:
            executable_path = str(self._selected_path or "")
            canonical_path = self._canonical
            identity = dict(self._identity)
            identity_json = json.dumps(identity, sort_keys=True)
            expected_sha = self._sha256
        else:
            return None
        from super_brain.storage import LocalStore
        reader = LocalStore(self._database_path)
        try:
            rows = reader.connection.execute(
                "SELECT id, display_name, executable_path, canonical_path, file_identity_json, enabled "
                "FROM application_targets WHERE id=? ORDER BY id LIMIT 2", (int(expected),),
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
            binding = reader.connection.execute(
                "SELECT target_id, executable_path, canonical_path, file_identity_json, sha256, registration_pending "
                "FROM v2_selected_app_targets WHERE target_id=? OR canonical_path=? ORDER BY canonical_path LIMIT 2",
                (int(expected), canonical_path),
            ).fetchall()
            if len(rows) != 1 or int(rows[0]["id"]) != int(expected) or len(binding) != 1:
                return None
            row = dict(rows[0])
            binding_matches_target = (
                (int(binding[0]["target_id"] or -1) == int(expected)
                 and not bool(binding[0]["registration_pending"]))
                or (binding[0]["target_id"] is None and bool(binding[0]["registration_pending"])
                    and str(binding[0]["executable_path"]) == executable_path
                    and str(binding[0]["canonical_path"]) == canonical_path
                    and json.loads(str(binding[0]["file_identity_json"])) == identity
                    and secrets.compare_digest(str(binding[0]["sha256"]), expected_sha))
            )
            if (str(row["executable_path"]) != executable_path
                    or str(row["canonical_path"]) != canonical_path
                    or json.loads(str(row["file_identity_json"])) != identity
                    or not binding_matches_target
                    or str(binding[0]["executable_path"]) != executable_path
                    or str(binding[0]["canonical_path"]) != canonical_path
                    or json.loads(str(binding[0]["file_identity_json"])) != identity
                    or not secrets.compare_digest(str(binding[0]["sha256"]), expected_sha)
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
                self._status = "请选择一个已保存且启用的工作空间，并解决版本或权限未决状态。"
                return False
            try:
                self._assert_registered_target(target_id=int(self._target_id), require_authorized=False)
                from domain.workspace_core import WorkspaceTargetView
                from super_brain.automation import WorkspaceService
                current_items = tuple(self._editor.selected_draft_items)
                if len(current_items) >= int(WorkspaceService.MAX_ITEMS):
                    self._status = "已达到 V1 工作空间目标数量上限；没有修改草稿。"
                    return False
                self._editor.edit_items(current_items + (WorkspaceTargetView(
                    "application", int(self._target_id), self._selected_name,
                    False, "disabled",
                ),))
                self._status = f"已按顺序将第 {len(current_items) + 1} 个应用加入工作空间草稿；尚未保存、授权或启动。"
                return True
            except UserApplicationLabError as exc:
                self._status = str(exc)[:200]
                return False
            except Exception:
                self._status = "应用身份无法复核；没有加入工作空间草稿。"
                return False

    def authorize_selected_target(self) -> bool:
        self._assert_owner()
        with self._lock:
            if not self.can_authorize or not self._assert_registered_target(
                    target_id=int(self._target_id), require_authorized=False):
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

    def authorize_selected_target_standalone(self) -> bool:
        """Explicitly grant the existing V1 per-app permission without workspace membership."""
        self._assert_owner()
        with self._lock:
            if not self.can_authorize_standalone:
                self._status = "仅已登记、文件身份可复核且尚未授权的应用可单独确认启动权限。"
                return False
            target_id = int(self._target_id)
            try:
                self._assert_registered_target(
                    target_id=target_id, require_authorized=False,
                )
                self._tasks.set_application_enabled(target_id, True)
            except Exception:
                # The V1 write may have committed before a response was lost.
                # Resolve only by an independent exact target/grant/audit read.
                pass
            facts = self._read_target_facts(target_id)
            if (facts and bool(facts["target"]["enabled"]) and facts["grant"] is True
                    and self.validate_file_fingerprint(target_id)):
                self._status = "已单独确认 V1 应用启动权限并回读；每次启动仍须预览和再次确认。"
                return True
            self._unresolved = True
            self._unknown_operation = "authorize"
            self._status = "单应用授权结果未能核实；UNKNOWN，禁止启动。"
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

    def _assert_registered_target(self, *, require_authorized: bool, verify_content: bool = True,
                                  target_id: int | None = None) -> bool:
        target_id = self._target_id if target_id is None else int(target_id)
        record = self._record(target_id)
        if record is None or (verify_content and not self.validate_file_fingerprint(target_id)):
            raise UserApplicationLabError("应用文件身份或内容指纹已变化；拒绝继续。")
        from super_brain.applications import inspect_executable
        path, canonical, identity = inspect_executable(record["path"])
        if (str(path) != str(record["path"]) or canonical != record["canonical"]
                or identity != record["identity"]):
            raise UserApplicationLabError("应用规范路径或 V1 文件身份发生变化。")
        target = self._store.get_application_target(target_id)
        if (target is None or str(target["executable_path"]) != str(record["path"])
                or str(target["canonical_path"]) != record["canonical"]
                or json.loads(str(target["file_identity_json"])) != record["identity"]):
            raise UserApplicationLabError("隔离 SQLite 中的应用身份与当前所选文件不一致。")
        facts = self._read_target_facts(target_id)
        if not facts or (require_authorized and (not facts["target"]["enabled"] or not facts["grant"])):
            raise UserApplicationLabError("隔离 SQLite 中的目标权限状态无法证明。")
        return True

    def _assert_fixture_binding(self):
        if (self._fixture is None or self._editor is None or self._editor.saved is None
                or self._editor.selected_workspace_id != self._fixture.get("workspace_id")
                or self._editor.dirty or self._editor.stale):
            raise UserApplicationLabError("当前不是已保存且无草稿的专用隔离工作空间。")
        snapshot = self._editor.repository.get_workspace(self._fixture["workspace_id"])
        if snapshot != self._editor.saved or not snapshot.items:
            raise UserApplicationLabError("工作空间保存版本或目标数量无法核验。")
        if any(item.target_type != "application" or int(item.target_id) not in self._registered_targets
               for item in snapshot.items):
            raise UserApplicationLabError("工作空间含有未由本实验登记的应用目标。")

    def recheck(self) -> bool:
        self._assert_owner()
        with self._lock:
            if not self._unresolved:
                return False
            if self._unknown_operation == "register" and self._target_id is None:
                pending = self._store.connection.execute(
                    "SELECT executable_path, canonical_path, file_identity_json, sha256, registration_pending "
                    "FROM v2_selected_app_targets WHERE canonical_path=? ORDER BY canonical_path LIMIT 2",
                    (self._canonical,),
                ).fetchall() if self._canonical else []
                if len(pending) != 1 or not bool(pending[0]["registration_pending"]):
                    self._status = "登记结果仍无法唯一核验；UNKNOWN 锁保持有效。"
                    return False
                binding = pending[0]
                expected_identity_json = json.dumps(self._identity, sort_keys=True)
                if (str(binding["executable_path"]) != str(self._selected_path)
                        or str(binding["file_identity_json"]) != expected_identity_json
                        or not secrets.compare_digest(str(binding["sha256"]), self._sha256)):
                    self._status = "待核验登记身份已变化；UNKNOWN 锁保持有效。"
                    return False
                exact_targets = self._store.connection.execute(
                    "SELECT id, executable_path, canonical_path, file_identity_json FROM application_targets "
                    "WHERE canonical_path=? ORDER BY id LIMIT 2", (self._canonical,),
                ).fetchall()
                if not exact_targets:
                    # Read-only absence proves the V1 registration did not commit.
                    with self._store.connection:
                        self._store.connection.execute(
                            "DELETE FROM v2_selected_app_targets WHERE canonical_path=? "
                            "AND registration_pending=1 AND executable_path=? AND file_identity_json=? AND sha256=?",
                            (self._canonical, str(self._selected_path), expected_identity_json, self._sha256),
                        )
                    remaining = self._store.connection.execute(
                        "SELECT COUNT(*) FROM v2_selected_app_targets WHERE canonical_path=?",
                        (self._canonical,),
                    ).fetchone()
                    if remaining is None or int(remaining[0]) != 0:
                        self._status = "待登记标记清理结果无法核验；UNKNOWN 锁保持有效。"
                        return False
                    self._unresolved = False
                    self._unknown_operation = ""
                    self._status = "只读核验确认 V1 中没有登记记录；没有重放，现可重新预览所选文件。"
                    return True
                if len(exact_targets) != 1:
                    self._status = "V1 中存在多个同路径目标；UNKNOWN 锁保持有效。"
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
                record = {
                    "target_id": int(target_id), "path": self._selected_path,
                    "canonical": self._canonical, "identity": dict(self._identity),
                    "sha256": self._sha256, "name": self._selected_name,
                }
                self._registered_targets[int(target_id)] = record
                self._canonical_targets[self._canonical] = int(target_id)
                with self._store.connection:
                    self._store.connection.execute(
                        "UPDATE v2_selected_app_targets SET target_id=?, registration_pending=0 "
                        "WHERE canonical_path=? AND executable_path=? AND file_identity_json=?",
                        (int(target_id), self._canonical, str(self._selected_path),
                         json.dumps(self._identity, sort_keys=True)),
                    )
                if self._fixture is not None:
                    self._fixture.update({
                        "user_selected": True, "target_id": int(target_id),
                        "executable_path": str(self._selected_path),
                        "canonical_path": self._canonical,
                        "file_identity_json": json.dumps(self._identity, sort_keys=True),
                        "sha256": self._sha256, "root": self._root,
                    })
            self._unresolved = False
            self._unknown_operation = ""
            if target_id is not None:
                self._availability[int(target_id)] = "已通过只读核验恢复登记结果，并重新核对文件身份。"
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
