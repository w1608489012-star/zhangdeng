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
                path, created, target = process
                target = self._target_for_path(path)
                if target is None:
                    # Filter before calling GetWindowTextW.
                    return True
                if not user32.IsWindowEnabled(hwnd):
                    operable, reason = False, "窗口当前不可操作"
                else:
                    operable, reason = True, "可尝试切换"
                class_buffer = ctypes.create_unicode_buffer(512)
                if not user32.GetClassNameW(hwnd, class_buffer, len(class_buffer)):
                    skipped += 1
                    return True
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
                            if states.get(target_id) != "unknown":
                                states[target_id] = "process_no_window"
                        else:
                            pending[pid] = (path, created)
                ok = bool(next_item(snapshot, ctypes.byref(entry)))
            if count >= 10000 and ok:
                return None
        finally:
            kernel32.CloseHandle(snapshot)
        # Attach venv-launched interpreter children to the registered launcher.
        for pid, (path, created) in pending.items():
            ancestor = int(parents.get(pid, 0) or 0)
            seen: set[int] = {int(pid)}
            bound = None
            while ancestor and ancestor not in seen:
                seen.add(ancestor)
                if ancestor in candidates:
                    bound = candidates[ancestor][2]
                    break
                ancestor = int(parents.get(ancestor, 0) or 0)
            if bound is None:
                continue
            target_id = int(bound["target_id"])
            candidates[pid] = (path, created, bound)
            if states.get(target_id) != "unknown":
                states[target_id] = "process_no_window"
        return candidates, states, skipped

    def target_for_identity(self, identity: WindowIdentity) -> dict | None:
        if not self._identity_matches(identity):
            return None
        return self._target_for_path(identity.executable_path)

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
        direct = self._target_for_exact_or_samefile(value)
        if direct is not None:
            return direct
        if os.name != "nt":
            return None
        return self._target_for_registered_descendant(value)

    def _target_for_registered_descendant(self, value: str) -> dict | None:
        """Bind a venv-launched interpreter image to its registered launcher.

        On this Windows venv, python.exe/pythonw.exe under Scripts is a launcher
        whose child (the window owner) has the base interpreter image path.
        Only ancestor processes that already match a registered target are used;
        unrelated interpreters are not accepted.
        """
        listing = self._process_parent_images()
        if not listing:
            return None
        parent, images = listing
        matched_pids: list[int] = []
        want = ntpath.normcase(ntpath.normpath(value))
        for pid, path in images.items():
            if ntpath.normcase(ntpath.normpath(path)) == want:
                matched_pids.append(pid)
                continue
            try:
                if os.path.samefile(value, path):
                    matched_pids.append(pid)
            except (OSError, ValueError):
                continue
        found: list[dict] = []
        for pid in matched_pids:
            ancestor = int(pid)
            seen: set[int] = set()
            while ancestor and ancestor not in seen:
                seen.add(ancestor)
                target = self._target_for_exact_or_samefile(images.get(ancestor, ""))
                if target is not None:
                    found.append(target)
                    break
                ancestor = int(parent.get(ancestor, 0) or 0)
        ids = {int(row["target_id"]) for row in found}
        return found[0] if len(ids) == 1 else None

    def _process_parent_images(self) -> tuple[dict[int, int], dict[int, str]] | None:
        """Snapshot PID, parent PID, and image path for live processes."""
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
        images: dict[int, str] = {}
        try:
            entry = PROCESSENTRY32W()
            entry.dwSize = ctypes.sizeof(entry)
            ok = bool(first(snapshot, ctypes.byref(entry)))
            count = 0
            while ok and count < 10000:
                count += 1
                pid = int(entry.th32ProcessID)
                parent[pid] = int(entry.th32ParentProcessID)
                identity = self._process_identity(pid)
                if identity is not None:
                    images[pid] = identity[0]
                ok = bool(next_item(snapshot, ctypes.byref(entry)))
            if count >= 10000 and ok:
                return None
        finally:
            kernel32.CloseHandle(snapshot)
        return parent, images

    def current_window(self, identity: WindowIdentity) -> WindowInfo | None:
        listing = self.enumerate_windows()
        if not listing.enumeration_ok or listing.skipped_unidentified:
            return None
        return next((row for row in listing.windows
                     if same_window_identity(identity, row.identity) and row.operable), None)

    def activate_window(self, identity: WindowIdentity) -> WindowSwitchResult:
        self._activation_count += 1
        target = self._target_for_path(identity.executable_path)
        if target is None:
            return WindowSwitchResult(False, "stale_window_identity", detail="应用登记身份已失效")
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
