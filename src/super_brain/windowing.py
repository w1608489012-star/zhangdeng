"""On-demand, read-only description and safe activation of visible top-level windows.

Window captions are returned only in the current enumeration result. This module
never persists them, reads child controls, captures screen contents, or watches
for window events.
"""

from __future__ import annotations

import hashlib
import json
import ntpath
import os
import sys
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class WindowIdentity:
    hwnd: int
    process_id: int
    thread_id: int
    process_created: int
    executable_path: str
    class_name: str


@dataclass(frozen=True)
class WindowInfo:
    identity: WindowIdentity
    application_name: str
    title: str
    minimized: bool
    operable: bool
    reason: str


@dataclass(frozen=True)
class WindowListing:
    windows: tuple[WindowInfo, ...]
    enumeration_ok: bool = True
    skipped_unidentified: int = 0
    reason: str = ""


@dataclass(frozen=True)
class WindowSwitchResult:
    succeeded: bool
    category: str
    restored: bool = False
    foreground_confirmed: bool = False
    detail: str = ""


@dataclass(frozen=True)
class WorkspaceWindowStatus:
    workspace_id: str
    workspace_name: str
    item_index: int
    application_name: str
    status: str
    windows: tuple[WindowInfo, ...] = ()


class WindowBackend(Protocol):
    def enumerate_windows(self) -> WindowListing: ...

    def activate_window(self, identity: WindowIdentity) -> WindowSwitchResult: ...


def identity_token(identity: WindowIdentity) -> str:
    """Ephemeral binding for a user-confirmed request; never stored in SQLite."""
    payload = json.dumps(
        (identity.hwnd, identity.process_id, identity.thread_id,
         identity.process_created, ntpath.normcase(identity.executable_path), identity.class_name),
        ensure_ascii=True, separators=(",", ":"),
    ).encode("ascii", errors="strict")
    return hashlib.sha256(payload).hexdigest()


def same_window_identity(expected: WindowIdentity, current: WindowIdentity) -> bool:
    """Compare stable process/window facts so a recycled HWND is rejected."""
    return (
        expected.hwnd == current.hwnd
        and expected.process_id == current.process_id
        and expected.thread_id == current.thread_id
        and expected.process_created == current.process_created
        and ntpath.normcase(expected.executable_path) == ntpath.normcase(current.executable_path)
        and expected.class_name == current.class_name
    )


def sanitize_window_title(title: str, maximum_length: int = 512) -> str:
    """Bound live UI text and replace malformed/control characters safely."""
    result: list[str] = []
    for character in title[:max(0, maximum_length)]:
        codepoint = ord(character)
        if 0xD800 <= codepoint <= 0xDFFF:
            result.append("\ufffd")
        elif codepoint < 0x20 and character not in "\t":
            result.append(" ")
        elif 0x7F <= codepoint <= 0x9F:
            result.append(" ")
        else:
            result.append(character)
    return "".join(result)


def filter_and_sort_windows(
    windows: tuple[WindowInfo, ...] | list[WindowInfo], query: str = "",
) -> tuple[WindowInfo, ...]:
    term = query.strip().casefold()
    filtered = [item for item in windows if not term or
                term in item.application_name.casefold() or term in item.title.casefold()]
    return tuple(sorted(
        filtered,
        key=lambda item: (item.application_name.casefold(), item.title.casefold(),
                          item.identity.process_id, item.identity.hwnd),
    ))


def match_workspace_windows(
    workspaces: list[dict[str, object]], listing: WindowListing,
) -> tuple[WorkspaceWindowStatus, ...]:
    """Match workspace apps by path or Windows file identity, never by name alone.

    This is a read-only display status. Switching a window still uses the
    separately confirmed WindowIdentity and its original authorization checks.
    """
    rows: list[WorkspaceWindowStatus] = []
    for workspace in workspaces:
        workspace_id = str(workspace.get("workspace_id", ""))
        workspace_name = str(workspace.get("name", ""))
        items = workspace.get("items", [])
        if not isinstance(items, list):
            rows.append(WorkspaceWindowStatus(
                workspace_id, workspace_name, -1, "工作空间配置不完整", "unknown",
            ))
            continue
        for index, target in enumerate(items):
            if not isinstance(target, dict):
                rows.append(WorkspaceWindowStatus(
                    workspace_id, workspace_name, index, "目标配置不完整", "unknown",
                ))
                continue
            if target.get("target_type") != "application":
                continue
            display_name = str(target.get("display_name", "应用"))
            raw_path = target.get("target_path")
            if not isinstance(raw_path, str) or not raw_path.strip():
                rows.append(WorkspaceWindowStatus(
                    workspace_id, workspace_name, index, display_name, "unknown",
                ))
                continue
            matches_list: list[WindowInfo] = []
            identity_unknown = False
            malformed_path = False
            try:
                normalized_target = ntpath.normcase(ntpath.normpath(raw_path))
                for item in listing.windows:
                    observed_path = item.identity.executable_path
                    normalized_observed = ntpath.normcase(ntpath.normpath(observed_path))
                    if normalized_observed == normalized_target:
                        matches_list.append(item)
                    elif sys.platform == "win32":
                        try:
                            # Short (8.3) and long Windows paths can name the
                            # same executable. Compare filesystem identity for
                            # status only; this does not grant switch authority.
                            if os.path.samefile(raw_path, observed_path):
                                matches_list.append(item)
                        except FileNotFoundError:
                            # A stale registered path is a non-match in a complete listing.
                            # It does not make other windows unidentifiable.
                            pass
                        except (OSError, ValueError):
                            identity_unknown = True
            except (TypeError, ValueError):
                malformed_path = True
            matches = tuple(matches_list)
            if matches:
                status = "present"
            elif malformed_path or identity_unknown:
                status = "unknown"
            elif not listing.enumeration_ok or listing.skipped_unidentified:
                status = "unknown"
            else:
                status = "not_found"
            rows.append(WorkspaceWindowStatus(
                workspace_id, workspace_name, index, display_name, status, matches,
            ))
    return tuple(rows)


class WindowsWindowBackend:
    """Small ctypes adapter for documented Win32 top-level window APIs."""

    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    GW_OWNER = 4
    GWL_EXSTYLE = -20
    WS_EX_TOOLWINDOW = 0x00000080
    SW_RESTORE = 9
    DWMWA_CLOAKED = 14

    def __init__(self) -> None:
        self._available = sys.platform == "win32"
        if not self._available:
            self._user32 = None
            self._kernel32 = None
            self._dwmapi = None
            return
        import ctypes
        from ctypes import wintypes

        self._ctypes = ctypes
        self._wintypes = wintypes
        self._wnd_enum_proc = ctypes.WINFUNCTYPE(
            wintypes.BOOL, wintypes.HWND, wintypes.LPARAM,
        )
        self._user32 = ctypes.WinDLL("user32", use_last_error=True)
        self._kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        try:
            self._dwmapi = ctypes.WinDLL("dwmapi", use_last_error=True)
        except OSError:
            self._dwmapi = None
        self._configure_apis()

    def _configure_apis(self) -> None:
        if not self._available:
            return
        ctypes = self._ctypes
        user32, kernel32, wintypes = self._user32, self._kernel32, self._wintypes
        user32.EnumWindows.argtypes = [self._wnd_enum_proc, wintypes.LPARAM]
        user32.EnumWindows.restype = wintypes.BOOL
        user32.IsWindow.argtypes = [wintypes.HWND]
        user32.IsWindow.restype = wintypes.BOOL
        user32.IsWindowVisible.argtypes = [wintypes.HWND]
        user32.IsWindowVisible.restype = wintypes.BOOL
        user32.IsWindowEnabled.argtypes = [wintypes.HWND]
        user32.IsWindowEnabled.restype = wintypes.BOOL
        user32.IsIconic.argtypes = [wintypes.HWND]
        user32.IsIconic.restype = wintypes.BOOL
        user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, wintypes.LPDWORD]
        user32.GetWindowThreadProcessId.restype = wintypes.DWORD
        user32.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
        user32.GetWindow.restype = wintypes.HWND
        user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
        user32.GetWindowTextLengthW.restype = ctypes.c_int
        user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        user32.GetWindowTextW.restype = ctypes.c_int
        user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        user32.GetClassNameW.restype = ctypes.c_int
        try:
            get_long_ptr = user32.GetWindowLongPtrW
        except AttributeError:
            # GetWindowLongPtrW is an SDK alias for GetWindowLongW on 32-bit Windows.
            get_long_ptr = user32.GetWindowLongW
        get_long_ptr.argtypes = [wintypes.HWND, ctypes.c_int]
        get_long_ptr.restype = ctypes.c_ssize_t
        self._get_window_long_ptr = get_long_ptr
        user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
        user32.ShowWindow.restype = wintypes.BOOL
        user32.SetForegroundWindow.argtypes = [wintypes.HWND]
        user32.SetForegroundWindow.restype = wintypes.BOOL
        user32.GetForegroundWindow.argtypes = []
        user32.GetForegroundWindow.restype = wintypes.HWND
        kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel32.OpenProcess.restype = wintypes.HANDLE
        kernel32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD,
                                                        wintypes.LPWSTR, wintypes.LPDWORD]
        kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel32.CloseHandle.restype = wintypes.BOOL
        class FILETIME(ctypes.Structure):
            # FILETIME members are fixed-width DWORDs. Use fixed-width aliases so
            # ABI simulation remains correct even when tested off Windows.
            _fields_ = [("dwLowDateTime", ctypes.c_uint32),
                        ("dwHighDateTime", ctypes.c_uint32)]
        self._FILETIME = FILETIME
        kernel32.GetProcessTimes.argtypes = [wintypes.HANDLE, ctypes.POINTER(FILETIME),
                                             ctypes.POINTER(FILETIME), ctypes.POINTER(FILETIME),
                                             ctypes.POINTER(FILETIME)]
        kernel32.GetProcessTimes.restype = wintypes.BOOL
        if self._dwmapi is not None:
            try:
                self._dwmapi.DwmGetWindowAttribute.argtypes = [
                    wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD,
                ]
                # HRESULT is a signed 32-bit LONG on both Windows architectures.
                self._dwmapi.DwmGetWindowAttribute.restype = ctypes.c_int32
            except (AttributeError, OSError, TypeError):
                # DWM is an optional refinement; window enumeration remains usable.
                self._dwmapi = None

    def enumerate_windows(self) -> WindowListing:
        if not self._available:
            return WindowListing((), False, 0, "Windows 窗口接口仅在 Windows 上可用")
        windows: list[WindowInfo] = []
        skipped = 0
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
                process = self._process_identity(pid)
                if process is None:
                    skipped += 1
                    return True
                path, created = process
                title_length = max(0, int(user32.GetWindowTextLengthW(hwnd)))
                title_buffer = ctypes.create_unicode_buffer(min(title_length + 1, 32768))
                user32.GetWindowTextW(hwnd, title_buffer, len(title_buffer))
                class_buffer = ctypes.create_unicode_buffer(512)
                if not user32.GetClassNameW(hwnd, class_buffer, len(class_buffer)):
                    skipped += 1
                    return True
                identity = WindowIdentity(
                    int(hwnd), pid, thread_id, created, path, class_buffer.value,
                )
                enabled = bool(user32.IsWindowEnabled(hwnd))
                windows.append(WindowInfo(
                    identity, ntpath.basename(path), sanitize_window_title(title_buffer.value),
                    bool(user32.IsIconic(hwnd)), enabled,
                    "可尝试切换" if enabled else "窗口当前不可操作",
                ))
            except Exception:
                callback_error = True
                skipped += 1
            return True

        ctypes.set_last_error(0)
        success = bool(user32.EnumWindows(visit, 0))
        error = ctypes.get_last_error()
        if not success and error:
            return WindowListing((), False, skipped, "Windows 窗口枚举未能完成")
        return WindowListing(tuple(windows), success and not callback_error, skipped,
                             "部分窗口无法核验" if callback_error else "")

    def activate_window(self, identity: WindowIdentity) -> WindowSwitchResult:
        if not self._available:
            return WindowSwitchResult(False, "windows_only", detail="Windows 窗口接口仅在 Windows 上可用")
        if not self._identity_matches(identity):
            return WindowSwitchResult(False, "stale_window_identity", detail="窗口已关闭或身份发生变化")
        user32 = self._user32
        restored = False
        if user32.IsIconic(identity.hwnd):
            user32.ShowWindow(identity.hwnd, self.SW_RESTORE)
            restored = not bool(user32.IsIconic(identity.hwnd))
            if not restored:
                return WindowSwitchResult(False, "window_restore_failed", detail="Windows 未能恢复该最小化窗口")
        # Revalidate directly before the activation call to reject HWND reuse.
        if not self._identity_matches(identity):
            return WindowSwitchResult(False, "stale_window_identity", restored,
                                      detail="窗口身份在切换前发生变化")
        if not user32.SetForegroundWindow(identity.hwnd):
            return WindowSwitchResult(False, "foreground_activation_denied", restored,
                                      detail="Windows 未允许切换到该前台窗口")
        if int(user32.GetForegroundWindow() or 0) != identity.hwnd:
            return WindowSwitchResult(False, "foreground_not_confirmed", restored,
                                      detail="已请求前台切换，但 Windows 未确认目标窗口")
        return WindowSwitchResult(True, "foreground_confirmed", restored, True,
                                  "Windows 已确认目标窗口为前台窗口")

    def _identity_matches(self, identity: WindowIdentity) -> bool:
        user32 = self._user32
        if (not user32.IsWindow(identity.hwnd) or not user32.IsWindowVisible(identity.hwnd)
                or not user32.IsWindowEnabled(identity.hwnd)):
            return False
        process_id = self._wintypes.DWORD()
        thread_id = int(user32.GetWindowThreadProcessId(identity.hwnd, self._ctypes.byref(process_id)))
        if int(process_id.value) != identity.process_id or thread_id != identity.thread_id:
            return False
        class_buffer = self._ctypes.create_unicode_buffer(512)
        if not user32.GetClassNameW(identity.hwnd, class_buffer, len(class_buffer)):
            return False
        if class_buffer.value != identity.class_name:
            return False
        current = self._process_identity(identity.process_id)
        if current is None:
            return False
        path, created = current
        current = WindowIdentity(
            identity.hwnd, int(process_id.value), thread_id, created, path, class_buffer.value,
        )
        return same_window_identity(identity, current)

    def _process_identity(self, process_id: int) -> tuple[str, int] | None:
        ctypes, wintypes, kernel32 = self._ctypes, self._wintypes, self._kernel32
        process = kernel32.OpenProcess(self.PROCESS_QUERY_LIMITED_INFORMATION, False, process_id)
        if not process:
            return None
        try:
            size = wintypes.DWORD(32768)
            buffer = ctypes.create_unicode_buffer(size.value)
            if not kernel32.QueryFullProcessImageNameW(process, 0, buffer, ctypes.byref(size)):
                return None
            created, exited, kernel_time, user_time = (self._FILETIME() for _ in range(4))
            if not kernel32.GetProcessTimes(process, ctypes.byref(created), ctypes.byref(exited),
                                            ctypes.byref(kernel_time), ctypes.byref(user_time)):
                return None
            stamp = (int(created.dwHighDateTime) << 32) | int(created.dwLowDateTime)
            return buffer.value, stamp
        finally:
            kernel32.CloseHandle(process)

    def _is_cloaked(self, hwnd) -> bool:
        if self._dwmapi is None:
            return False
        value = self._wintypes.DWORD()
        result = self._dwmapi.DwmGetWindowAttribute(
            hwnd, self.DWMWA_CLOAKED, self._ctypes.byref(value), self._ctypes.sizeof(value),
        )
        return result == 0 and value.value != 0
