"""On-demand Windows enumeration restricted to V2-registered applications.

The V1 backend remains the authority for HWND/process identity validation and
activation.  This narrow subclass filters by the explicitly registered image
path before reading a window caption, so unrelated desktop titles are never
collected by the V2 window feature.
"""
from __future__ import annotations

import ntpath
import os
from typing import Iterable

from super_brain.windowing import (
    WindowIdentity,
    WindowInfo,
    WindowListing,
    WindowSwitchResult,
    WindowsWindowBackend,
    same_window_identity,
    sanitize_window_title,
)


_MAX_WINDOWS = 200
_SYSTEM_AUXILIARY_WINDOW_CLASSES = frozenset({
    "uac input indicator",
    "uac_inputindicatoroverlaywnd",
})


def is_known_system_auxiliary_window_class(class_name: str) -> bool:
    """Match only the two observed Windows 11 IME indicator window classes.

    The indicator can be injected into a registered application's process and
    otherwise looks like a visible, unowned top-level window. Filtering is by
    exact class name only; ordinary application windows remain eligible even
    when their caption is empty.
    """
    return str(class_name).casefold() in _SYSTEM_AUXILIARY_WINDOW_CLASSES


class RegisteredApplicationWindowBackend(WindowsWindowBackend):
    """Reuse V1 identity/activation, but read titles only for registered apps."""

    def __init__(self, application_adapter):
        super().__init__()
        self._application_adapter = application_adapter
        self._targets: dict[str, dict] = {}
        self._activation_count = 0
        self._enumeration_count = 0
        self._process_states: dict[int, str] = {}
        self._process_identities: dict[int, tuple[int, str, int]] = {}
        self._bind_refusal = ""

    @property
    def scenario(self) -> str:
        return "registered_windows"

    @property
    def activation_count(self) -> int:
        return self._activation_count

    @property
    def enumeration_count(self) -> int:
        return self._enumeration_count

    @property
    def process_states(self) -> dict[int, str]:
        return dict(self._process_states)

    def set_targets(self, rows: Iterable[dict]) -> None:
        targets: dict[str, dict] = {}
        for row in rows:
            if not isinstance(row, dict) or not bool(row.get("available")):
                continue
            path = str(row.get("path", ""))
            target_id = row.get("target_id")
            identity = row.get("file_identity")
            if (not path or type(target_id) is not int or not isinstance(identity, dict)
                    or not identity or not str(row.get("canonical_path", ""))):
                continue
            key = ntpath.normcase(ntpath.normpath(path))
            if key in targets:
                # Ambiguous registration bindings fail closed.
                targets.pop(key, None)
                continue
            targets[key] = dict(row)
        self._targets = targets

    def enumerate_windows(self) -> WindowListing:
        self._enumeration_count += 1
        if not self._available:
            return WindowListing((), False, 0, "Windows 窗口接口仅在 Windows 上可用")
        if not self._targets:
            self._process_states = {}
            return WindowListing((), True, 0, "没有已登记且通过身份复核的应用")

        process_listing = self._registered_processes()
        if process_listing is None:
            self._process_states = {int(row["target_id"]): "unknown" for row in self._targets.values()}
            return WindowListing((), False, 1, "已登记应用进程无法完整核验")
        candidates, states, skipped = process_listing
        self._process_states = states

        windows: list[WindowInfo] = []
        callback_error = False
        ctypes, wintypes, user32 = self._ctypes, self._wintypes, self._user32

        @self._wnd_enum_proc
        def visit(hwnd, _lparam):
            nonlocal skipped, callback_error
            try:
                if not user32.IsWindow(hwnd) or not user32.IsWindowVisible(hwnd):
                    return True
                if user32.GetWindow(hwnd, self.GW_OWNER):
                    return True
                if int(self._get_window_long_ptr(hwnd, self.GWL_EXSTYLE)) & self.WS_EX_TOOLWINDOW:
                    return True
                if self._is_cloaked(hwnd):
                    return True
                process_id = wintypes.DWORD()
                thread_id = int(user32.GetWindowThreadProcessId(hwnd, ctypes.byref(process_id)))
                pid = int(process_id.value)
                if not pid or not thread_id:
                    skipped += 1
                    return True
                process = candidates.get(pid)
                if process is None:
                    # Do not open unrelated processes or read their window text.
                    return True
                class_buffer = ctypes.create_unicode_buffer(512)
                if not user32.GetClassNameW(hwnd, class_buffer, len(class_buffer)):
                    skipped += 1
                    return True
                if is_known_system_auxiliary_window_class(class_buffer.value):
                    return True
                path, created, _snapshot_target = process
                # Re-bind this specific HWND owner PID; never by image path alone.
                target = self._target_for_process(pid, path, created)
                if target is None:
                    return True
                if not user32.IsWindowEnabled(hwnd):
                    operable, reason = False, "窗口当前不可操作"
                else:
                    operable, reason = True, "可尝试切换"
                title_length = max(0, int(user32.GetWindowTextLengthW(hwnd)))
                title_buffer = ctypes.create_unicode_buffer(min(title_length + 1, 32768))
                user32.GetWindowTextW(hwnd, title_buffer, len(title_buffer))
                identity = WindowIdentity(
                    int(hwnd), pid, thread_id, created, path, class_buffer.value,
                )
                windows.append(WindowInfo(
                    identity,
                    sanitize_window_title(str(target.get("display_name", "已登记应用")), 80),
                    sanitize_window_title(title_buffer.value),
                    bool(user32.IsIconic(hwnd)), operable, reason,
                ))
                target_id = int(target["target_id"])
                if self._process_states.get(target_id) != "unknown":
                    current_state = self._process_states.get(target_id)
                    if not bool(user32.IsIconic(hwnd)):
                        self._process_states[target_id] = "window_available"
                    elif current_state != "window_available":
                        self._process_states[target_id] = "window_minimized"
                if len(windows) > _MAX_WINDOWS:
                    callback_error = True
                    return False
            except Exception:
                callback_error = True
                skipped += 1
            return True

        ctypes.set_last_error(0)
        success = bool(user32.EnumWindows(visit, 0))
        error = ctypes.get_last_error()
        if not success and error:
            return WindowListing((), False, skipped, "Windows 窗口枚举未能完成")
        bounded = len(windows) > _MAX_WINDOWS
        if bounded:
            windows = windows[:_MAX_WINDOWS]
        return WindowListing(
            tuple(windows), success and not callback_error and not skipped,
            skipped + int(bounded),
            "窗口枚举部分结果未能核验" if callback_error or skipped or bounded else "",
        )

    def _registered_processes(self):
        """Snapshot only process metadata needed to distinguish registered apps."""
        import ctypes
        from ctypes import wintypes

        kernel32 = self._kernel32
        snapshot_fn = kernel32.CreateToolhelp32Snapshot
        snapshot_fn.argtypes = [wintypes.DWORD, wintypes.DWORD]
        snapshot_fn.restype = wintypes.HANDLE
        invalid = ctypes.c_void_p(-1).value
        snapshot = snapshot_fn(0x00000002, 0)  # TH32CS_SNAPPROCESS
        if not snapshot or ctypes.cast(snapshot, ctypes.c_void_p).value == invalid:
            return None

        class PROCESSENTRY32W(ctypes.Structure):
            _fields_ = [
                ("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD),
                ("th32ProcessID", wintypes.DWORD), ("th32DefaultHeapID", ctypes.c_size_t),
                ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
                ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", ctypes.c_long),
                ("dwFlags", wintypes.DWORD), ("szExeFile", wintypes.WCHAR * 260),
            ]

        first = kernel32.Process32FirstW
        next_item = kernel32.Process32NextW
        first.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
        next_item.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
        first.restype = next_item.restype = wintypes.BOOL
        names: dict[str, set[int]] = {}
        for target in self._targets.values():
            names.setdefault(ntpath.basename(str(target["path"])).casefold(), set()).add(int(target["target_id"]))
        candidates: dict[int, tuple[str, int, dict]] = {}
        states = {int(target["target_id"]): "not_running" for target in self._targets.values()}
        skipped = 0
        parents: dict[int, int] = {}
        pending: dict[int, tuple[str, int]] = {}
        self._process_identities = {}
        self._bind_refusal = ""
        try:
            entry = PROCESSENTRY32W()
            entry.dwSize = ctypes.sizeof(entry)
            ok = bool(first(snapshot, ctypes.byref(entry)))
            count = 0
            while ok and count < 10000:
                count += 1
                pid = int(entry.th32ProcessID)
                parents[pid] = int(entry.th32ParentProcessID)
                matching_ids = names.get(str(entry.szExeFile).casefold())
                if matching_ids:
                    process_identity = self._process_identity(pid)
                    if process_identity is None:
                        for target_id in matching_ids:
                            states[target_id] = "unknown"
                        skipped += 1
                    else:
                        path, created = process_identity
                        # Use exact/samefile only here to avoid a descendant
                        # lookup that would snapshot processes again.
                        target = self._target_for_exact_or_samefile(path)
                        if target is not None:
                            target_id = int(target["target_id"])
                            candidates[pid] = (path, created, target)
                            self._process_identities[pid] = (int(created), path, target_id)
                            if states.get(target_id) != "unknown":
                                states[target_id] = "process_no_window"
                        else:
                            pending[pid] = (path, created)
                ok = bool(next_item(snapshot, ctypes.byref(entry)))
            if count >= 10000 and ok:
                return None
        finally:
            kernel32.CloseHandle(snapshot)
        # Attach only processes that have a live registered ancestor in this snapshot.
        # A same-image interpreter with no such ancestor is left unbound.
        for pid, (path, created) in pending.items():
            bound = self._registered_ancestor_target(
                pid, parents, candidates, child_created=created,
            )
            if bound is None:
                continue
            target_id = int(bound["target_id"])
            candidates[pid] = (path, created, bound)
            if states.get(target_id) != "unknown":
                states[target_id] = "process_no_window"
        return candidates, states, skipped

    def _registered_ancestor_target(
        self,
        process_id: int,
        parents: dict[int, int],
        candidates: dict[int, tuple[str, int, dict]],
        child_created: int | None = None,
    ) -> dict | None:
        if int(process_id) not in parents:
            self._bind_refusal = "进程树断裂，无法确认祖先关系"
            return None
        descendant_created = child_created
        ancestor = int(parents.get(int(process_id), 0) or 0)
        seen: set[int] = {int(process_id)}
        found: list[dict] = []
        validated_ancestors: list[tuple[int, int, str]] = []
        while ancestor and ancestor not in seen:
            seen.add(ancestor)
            row = candidates.get(ancestor)
            live = self._process_identity(ancestor)
            if live is None:
                self._bind_refusal = "祖先身份不可确认或进程树断裂"
                return None
            ancestor_path, ancestor_created = live
            recorded_created = None
            recorded_target_id = None
            cached = self._process_identities.get(ancestor)
            if cached is not None:
                recorded_created, recorded_path, recorded_target_id = cached
                if recorded_path and not self._same_image_path(recorded_path, ancestor_path):
                    self._bind_refusal = "祖先进程映像与登记记录不一致，可能已发生 PID 复用"
                    return None
            if row is not None:
                snapshot_path, snapshot_created, target = row
                if (int(snapshot_created) != int(ancestor_created)
                        or not self._same_image_path(snapshot_path, ancestor_path)):
                    self._bind_refusal = "祖先进程创建时间与进程快照不一致，可能已发生 PID 复用"
                    return None
            else:
                target = self._target_for_exact_or_samefile(ancestor_path)
            if descendant_created is not None:
                ok, reason = self._creation_relationship_ok(
                    descendant_created, ancestor_created, recorded_created,
                )
                if not ok:
                    self._bind_refusal = reason
                    return None
            validated_ancestors.append((ancestor, int(ancestor_created), ancestor_path))
            if target is not None:
                target_id = int(target["target_id"])
                if recorded_target_id is not None and int(recorded_target_id) != target_id:
                    self._bind_refusal = "祖先登记目标与已记录身份不一致"
                    return None
                for ancestor_pid, ancestor_stamp, ancestor_image in validated_ancestors:
                    self._process_identities[ancestor_pid] = (
                        ancestor_stamp, ancestor_image, target_id,
                    )
                found.append(target)
                break
            descendant_created = int(ancestor_created)
            ancestor = int(parents.get(ancestor, 0) or 0)
        ids = {int(item["target_id"]) for item in found}
        return found[0] if len(ids) == 1 else None

    def target_for_identity(self, identity: WindowIdentity) -> dict | None:
        if not self._identity_matches(identity):
            return None
        return self._target_for_process(
            identity.process_id, identity.executable_path, identity.process_created,
        )

    def _same_image_path(self, left: str, right: str) -> bool:
        if not left or not right:
            return False
        if ntpath.normcase(ntpath.normpath(left)) == ntpath.normcase(ntpath.normpath(right)):
            return True
        if os.name != "nt":
            return False
        try:
            return os.path.samefile(left, right)
        except (OSError, ValueError):
            return False

    def _target_for_exact_or_samefile(self, value: str) -> dict | None:
        if not value:
            return None
        key = ntpath.normcase(ntpath.normpath(value))
        target = self._targets.get(key)
        if target is not None:
            return target
        # Windows can expose an 8.3 spelling. Compare file identity only against
        # the already registered, already revalidated paths.
        if os.name != "nt":
            return None
        matches = []
        for row in self._targets.values():
            try:
                if os.path.samefile(value, str(row["path"])):
                    matches.append(row)
            except (OSError, ValueError):
                continue
        return matches[0] if len(matches) == 1 else None

    def _target_for_path(self, value: str) -> dict | None:
        # Path-only lookup never attaches descendants. Same-image unrelated
        # interpreters must not inherit another process's registration.
        return self._target_for_exact_or_samefile(value)

    def _creation_relationship_ok(
        self,
        child_created: int,
        ancestor_created: int,
        recorded_ancestor_created: int | None = None,
    ) -> tuple[bool, str]:
        """Require a comparable parent/child timeline; detect ancestor PID reuse."""
        try:
            child_stamp = int(child_created)
            ancestor_stamp = int(ancestor_created)
        except (TypeError, ValueError):
            return False, "祖先或子进程创建时间不可比较"
        if child_stamp <= 0 or ancestor_stamp <= 0:
            return False, "祖先或子进程创建时间不可确认"
        if recorded_ancestor_created is not None:
            try:
                recorded = int(recorded_ancestor_created)
            except (TypeError, ValueError):
                return False, "已记录的祖先创建时间不可比较"
            if recorded != ancestor_stamp:
                return False, "祖先进程创建时间与登记记录不一致，可能已发生 PID 复用"
        if child_stamp < ancestor_stamp:
            return False, "子进程创建时间早于已登记祖先，时间关系异常"
        return True, ""

    def _target_for_process(self, process_id: int, path: str, created: int) -> dict | None:
        """Bind one live PID and its creation stamp to a registered application."""
        self._bind_refusal = ""
        if not process_id or not path:
            self._bind_refusal = "窗口进程身份不完整"
            return None
        live = self._process_identity(int(process_id))
        if live is None:
            self._bind_refusal = "窗口进程身份不可确认"
            return None
        live_path, live_created = live
        try:
            if int(live_created) != int(created):
                self._bind_refusal = "窗口进程创建时间与登记身份不一致，可能已发生 PID 复用"
                return None
        except (TypeError, ValueError):
            self._bind_refusal = "窗口进程创建时间不可比较"
            return None
        if not self._same_image_path(path, live_path):
            self._bind_refusal = "窗口进程映像与登记身份不一致"
            return None
        direct = self._target_for_exact_or_samefile(live_path)
        if direct is not None:
            self._process_identities[int(process_id)] = (
                int(live_created), live_path, int(direct["target_id"]),
            )
            return direct
        return self._target_for_registered_descendant(int(process_id), live_path, int(live_created))

    def _target_for_registered_descendant(
        self, process_id: int, path: str, created: int,
    ) -> dict | None:
        """Bind a venv-launched interpreter only if THIS PID has a live registered ancestor.

        The window owner's PID and process_created are re-checked first. Ancestor
        lookup starts from this PID alone; other processes that happen to share
        the same image path are never consulted. The live ancestor creation
        stamp is compared with any previously recorded stamp and with the
        child's process_created. If the registered ancestor has exited, its
        PID was reused, the parent/child timeline is inverted or incomparable,
        or the binding would be ambiguous, the operation is refused.
        """
        del path  # image already verified by _target_for_process
        parents = self._process_parent_map()
        if not parents or int(process_id) not in parents:
            self._bind_refusal = "进程树断裂，无法确认祖先关系"
            return None
        found: list[dict] = []
        ancestor = int(parents.get(int(process_id), 0) or 0)
        seen: set[int] = {int(process_id)}
        descendant_created = int(created)
        validated_ancestors: list[tuple[int, int, str]] = []
        while ancestor and ancestor not in seen:
            seen.add(ancestor)
            live = self._process_identity(ancestor)
            if live is None:
                # Hole in the tree (exit or access denied): fail closed.
                self._bind_refusal = "祖先身份不可确认或进程树断裂"
                break
            ancestor_path, ancestor_created = live
            recorded_created = None
            recorded_target_id = None
            cached = self._process_identities.get(int(ancestor))
            if cached is not None:
                recorded_created, recorded_path, recorded_target_id = cached
                if recorded_path and not self._same_image_path(recorded_path, ancestor_path):
                    self._bind_refusal = "祖先进程映像与登记记录不一致，可能已发生 PID 复用"
                    return None
            ok, reason = self._creation_relationship_ok(
                descendant_created, ancestor_created, recorded_created,
            )
            if not ok:
                self._bind_refusal = reason
                return None
            target = self._target_for_exact_or_samefile(ancestor_path)
            validated_ancestors.append((ancestor, int(ancestor_created), ancestor_path))
            if target is not None:
                target_id = int(target["target_id"])
                if recorded_target_id is not None and int(recorded_target_id) != target_id:
                    self._bind_refusal = "祖先登记目标与已记录身份不一致"
                    return None
                for ancestor_pid, ancestor_stamp, ancestor_image in validated_ancestors:
                    self._process_identities[ancestor_pid] = (
                        ancestor_stamp, ancestor_image, target_id,
                    )
                found.append(target)
                break
            descendant_created = int(ancestor_created)
            ancestor = int(parents.get(ancestor, 0) or 0)
        ids = {int(row["target_id"]) for row in found}
        return found[0] if len(ids) == 1 else None

    def _process_parent_map(self) -> dict[int, int] | None:
        """Snapshot PID -> parent PID only. Image paths are queried per ancestor."""
        import ctypes
        from ctypes import wintypes

        kernel32 = self._kernel32
        snapshot_fn = kernel32.CreateToolhelp32Snapshot
        snapshot_fn.argtypes = [wintypes.DWORD, wintypes.DWORD]
        snapshot_fn.restype = wintypes.HANDLE
        invalid = ctypes.c_void_p(-1).value
        snapshot = snapshot_fn(0x00000002, 0)
        if not snapshot or ctypes.cast(snapshot, ctypes.c_void_p).value == invalid:
            return None

        class PROCESSENTRY32W(ctypes.Structure):
            _fields_ = [
                ("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD),
                ("th32ProcessID", wintypes.DWORD), ("th32DefaultHeapID", ctypes.c_size_t),
                ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
                ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", ctypes.c_long),
                ("dwFlags", wintypes.DWORD), ("szExeFile", wintypes.WCHAR * 260),
            ]

        first = kernel32.Process32FirstW
        next_item = kernel32.Process32NextW
        first.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
        next_item.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
        first.restype = next_item.restype = wintypes.BOOL
        parent: dict[int, int] = {}
        try:
            entry = PROCESSENTRY32W()
            entry.dwSize = ctypes.sizeof(entry)
            ok = bool(first(snapshot, ctypes.byref(entry)))
            count = 0
            while ok and count < 10000:
                count += 1
                parent[int(entry.th32ProcessID)] = int(entry.th32ParentProcessID)
                ok = bool(next_item(snapshot, ctypes.byref(entry)))
            if count >= 10000 and ok:
                return None
        finally:
            kernel32.CloseHandle(snapshot)
        return parent

    def current_window(self, identity: WindowIdentity) -> WindowInfo | None:
        listing = self.enumerate_windows()
        if not listing.enumeration_ok or listing.skipped_unidentified:
            return None
        return next((row for row in listing.windows
                     if same_window_identity(identity, row.identity) and row.operable), None)

    def activate_window(self, identity: WindowIdentity) -> WindowSwitchResult:
        self._activation_count += 1
        if not self._identity_matches(identity):
            return WindowSwitchResult(False, "stale_window_identity", detail="窗口已关闭或身份发生变化")
        target = self._target_for_process(
            identity.process_id, identity.executable_path, identity.process_created,
        )
        if target is None:
            detail = self._bind_refusal or "无法确认该窗口进程与已登记应用之间的有效祖先关系，已拒绝操作"
            return WindowSwitchResult(False, "stale_window_identity", detail=detail)
        target_id = int(target["target_id"])
        if not self._application_adapter.validate_file_fingerprint(target_id):
            return WindowSwitchResult(False, "stale_window_identity", detail="应用文件身份或内容指纹已变化")
        try:
            with self._application_adapter.pin_file_for_launch(target_id):
                if not self._identity_matches(identity):
                    return WindowSwitchResult(False, "stale_window_identity", detail="窗口身份发生变化")
                # V1 owns restore, SetForegroundWindow, and foreground readback.
                return super().activate_window(identity)
        except Exception:
            return WindowSwitchResult(False, "stale_window_identity", detail="应用登记身份复核失败")
