"""Standalone Win32 window-namespace diagnostic for REALUSE05, v2.

Creates one hidden helper window, records parent/child desktop identity, and
exits. It does not show, activate, minimize, close, or type into any window.
It does not import the Zhangdeng repository.

On non-Windows this file writes windows_execution=NOT_RUN and performs no
measurement. A Linux syntax run is not a Windows result.
"""
from __future__ import annotations

import argparse
import ast
import ctypes
from ctypes import wintypes
import json
import os
import subprocess
import sys
import threading
import time


SCHEMA = "zhangdeng-hwnd-diag-2"
CLASS_PREFIX = "ZDHwndDiag_"
WS_OVERLAPPEDWINDOW = 0x00CF0000
WS_EX_NOACTIVATE = 0x08000000
WM_CLOSE = 0x0010
WM_MOUSEACTIVATE = 0x0021
MA_NOACTIVATE = 3
UOI_NAME = 2
ENUM_CAP = 5000
STDOUT_CAP = 65536

# Export ownership follows the Win32 headers. Static check rejects a name on the
# wrong DLL. GetProcessWindowStation, GetThreadDesktop and
# GetUserObjectInformationW are user32 exports; kernel32 does not provide them.
USER32_EXPORTS = frozenset({
    "CreateWindowExW",
    "DefWindowProcW",
    "DestroyWindow",
    "EnumWindows",
    "FindWindowW",
    "GetClassNameW",
    "GetProcessWindowStation",
    "GetThreadDesktop",
    "GetUserObjectInformationW",
    "GetWindowThreadProcessId",
    "IsWindow",
    "IsWindowVisible",
    "RegisterClassW",
    "UnregisterClassW",
})
KERNEL32_EXPORTS = frozenset({
    "GetCurrentProcessId",
    "GetCurrentThreadId",
    "GetModuleHandleW",
    "PeekNamedPipe",
    "ProcessIdToSessionId",
})

LAST_ERROR_CONTRACT = {
    "FindWindowW": {
        "documented": True,
        "not_found_code_defined": False,
        "note": (
            "FindWindowW documents calling GetLastError when the return is NULL. "
            "It does not define an error code that means the class was absent. "
            "A cleared value of 0 means no error was stored, not that a window "
            "was found and not a diagnosed cause."
        ),
    },
    "EnumWindows": {
        "documented": True,
        "note": (
            "EnumWindows documents GetLastError only when it returns FALSE. "
            "FALSE is also what happens when the callback stops the walk. "
            "That last-error is then not evidence of an API failure."
        ),
    },
    "GetClassNameW": {
        "documented": True,
        "note": "GetClassNameW documents GetLastError when it returns 0.",
    },
    "CreateWindowExW": {
        "documented": True,
        "note": "CreateWindowExW documents GetLastError when it returns NULL.",
    },
    "RegisterClassW": {
        "documented": True,
        "note": "RegisterClassW documents GetLastError when it returns 0.",
    },
    "ProcessIdToSessionId": {
        "documented": True,
        "note": "ProcessIdToSessionId documents GetLastError when it returns FALSE.",
    },
    "GetProcessWindowStation": {
        "documented": True,
        "note": "GetProcessWindowStation documents GetLastError when it returns NULL.",
    },
    "GetThreadDesktop": {
        "documented": True,
        "note": "GetThreadDesktop documents GetLastError when it returns NULL. The handle is not closed.",
    },
    "GetUserObjectInformationW": {
        "documented": True,
        "note": "GetUserObjectInformationW documents GetLastError when it returns FALSE.",
    },
    "GetWindowThreadProcessId": {
        "documented": False,
        "note": "GetWindowThreadProcessId does not document GetLastError. This script does not read one.",
    },
    "IsWindow": {
        "documented": False,
        "note": "IsWindow does not document GetLastError. The BOOL return is the whole result.",
    },
    "IsWindowVisible": {
        "documented": False,
        "note": "IsWindowVisible does not document GetLastError. The BOOL return is the whole result.",
    },
}


def hwnd_int(value):
    if value is None:
        return None
    number = int(value)
    if number == 0:
        return None
    return number


class Win32BindError(AttributeError):
    def __init__(self, missing):
        self.missing = list(missing)
        super().__init__("exports not found: " + ", ".join(self.missing))


class Win32:
    def __init__(self):
        try:
            self.user32 = ctypes.WinDLL("user32", use_last_error=True)
            self.kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        except OSError as exc:
            raise Win32BindError(["<dll-load>:" + str(exc)]) from exc
        self.resolved_exports = self._probe()
        self._bind_signatures()
        self.enum_proc_type = ctypes.WINFUNCTYPE(
            wintypes.BOOL, wintypes.HWND, wintypes.LPARAM,
        )
        self.wnd_proc_type = ctypes.WINFUNCTYPE(
            ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM,
        )

    def _probe(self):
        """Resolve every declared export before any signature use or window call."""
        missing = []
        resolved = []
        for dll, dll_name, names in (
            (self.user32, "user32", USER32_EXPORTS),
            (self.kernel32, "kernel32", KERNEL32_EXPORTS),
        ):
            for name in sorted(names):
                try:
                    getattr(dll, name)
                except AttributeError:
                    missing.append(dll_name + "." + name)
                else:
                    resolved.append(dll_name + "." + name)
        if missing:
            raise Win32BindError(missing)
        return resolved

    def _bind_signatures(self):
        user32, kernel32 = self.user32, self.kernel32
        user32.UnregisterClassW.argtypes = [wintypes.LPCWSTR, wintypes.HINSTANCE]
        user32.UnregisterClassW.restype = wintypes.BOOL
        user32.CreateWindowExW.argtypes = [
            wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
            ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
            wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, ctypes.c_void_p,
        ]
        user32.CreateWindowExW.restype = wintypes.HWND
        user32.DestroyWindow.argtypes = [wintypes.HWND]
        user32.DestroyWindow.restype = wintypes.BOOL
        user32.DefWindowProcW.argtypes = [
            wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM,
        ]
        user32.DefWindowProcW.restype = ctypes.c_ssize_t
        user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
        user32.FindWindowW.restype = wintypes.HWND
        user32.IsWindow.argtypes = [wintypes.HWND]
        user32.IsWindow.restype = wintypes.BOOL
        user32.IsWindowVisible.argtypes = [wintypes.HWND]
        user32.IsWindowVisible.restype = wintypes.BOOL
        user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        user32.GetClassNameW.restype = ctypes.c_int
        user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, wintypes.LPDWORD]
        user32.GetWindowThreadProcessId.restype = wintypes.DWORD
        # user32 window-station APIs. HWINSTA and HDESK are HANDLE-sized and must not be closed.
        user32.GetProcessWindowStation.argtypes = []
        user32.GetProcessWindowStation.restype = wintypes.HANDLE
        user32.GetThreadDesktop.argtypes = [wintypes.DWORD]
        user32.GetThreadDesktop.restype = wintypes.HANDLE
        user32.GetUserObjectInformationW.argtypes = [
            wintypes.HANDLE, ctypes.c_int, wintypes.LPWSTR, wintypes.DWORD, wintypes.LPDWORD,
        ]
        user32.GetUserObjectInformationW.restype = wintypes.BOOL
        kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
        kernel32.GetModuleHandleW.restype = wintypes.HMODULE
        kernel32.GetCurrentProcessId.argtypes = []
        kernel32.GetCurrentProcessId.restype = wintypes.DWORD
        kernel32.GetCurrentThreadId.argtypes = []
        kernel32.GetCurrentThreadId.restype = wintypes.DWORD
        kernel32.ProcessIdToSessionId.argtypes = [wintypes.DWORD, wintypes.LPDWORD]
        kernel32.ProcessIdToSessionId.restype = wintypes.BOOL
        kernel32.PeekNamedPipe.argtypes = [
            wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD,
            ctypes.c_void_p, wintypes.LPDWORD, ctypes.c_void_p,
        ]
        kernel32.PeekNamedPipe.restype = wintypes.BOOL

    def documented(self, func, *args):
        ctypes.set_last_error(0)
        result = func(*args)
        return result, int(ctypes.get_last_error())

    def plain(self, func, *args):
        return func(*args)


def bind_enum(win):
    win.user32.EnumWindows.argtypes = [win.enum_proc_type, wintypes.LPARAM]
    win.user32.EnumWindows.restype = wintypes.BOOL


def object_name(win, handle):
    if not handle:
        return {"ok": False, "name": None, "last_error": None, "last_error_documented": True}
    buffer = ctypes.create_unicode_buffer(256)
    needed = wintypes.DWORD(0)
    ok, err = win.documented(
        win.user32.GetUserObjectInformationW,
        handle, UOI_NAME, buffer, ctypes.sizeof(buffer), ctypes.byref(needed),
    )
    if not ok:
        return {"ok": False, "name": None, "last_error": err, "last_error_documented": True}
    return {"ok": True, "name": buffer.value, "last_error": err, "last_error_documented": True}


def own_identity(win):
    pid = int(win.plain(win.kernel32.GetCurrentProcessId))
    tid = int(win.plain(win.kernel32.GetCurrentThreadId))
    session_id = wintypes.DWORD(0)
    session_ok, session_err = win.documented(
        win.kernel32.ProcessIdToSessionId, pid, ctypes.byref(session_id),
    )
    station = win.documented(win.user32.GetProcessWindowStation)
    desktop = win.documented(win.user32.GetThreadDesktop, tid)
    return {
        "pid": pid,
        "thread_id": tid,
        "pointer_bits": int(ctypes.sizeof(ctypes.c_void_p) * 8),
        "session": {
            "ok": bool(session_ok),
            "id": int(session_id.value) if session_ok else None,
            "last_error": session_err,
            "last_error_documented": True,
            "queried_pid": "self",
        },
        "window_station": {
            "handle_present": bool(station[0]),
            "last_error": station[1],
            "last_error_documented": True,
            "name": object_name(win, station[0]),
            "handle_closed": False,
        },
        "desktop": {
            "handle_present": bool(desktop[0]),
            "last_error": desktop[1],
            "last_error_documented": True,
            "name": object_name(win, desktop[0]),
            "handle_closed": False,
        },
        "qt_qpa_platform": os.environ.get("QT_QPA_PLATFORM"),
        "session_name_env": os.environ.get("SESSIONNAME"),
    }


def class_name_of(win, hwnd):
    buffer = ctypes.create_unicode_buffer(256)
    copied, err = win.documented(
        win.user32.GetClassNameW, int(hwnd), buffer, len(buffer),
    )
    return {
        "ok": bool(copied),
        "name": buffer.value if copied else None,
        "last_error": err,
        "last_error_documented": True,
    }


def class_name_quiet(win, hwnd):
    """Class compare used inside EnumWindows. Does not clear the thread last-error."""
    buffer = ctypes.create_unicode_buffer(256)
    copied = int(win.plain(win.user32.GetClassNameW, int(hwnd), buffer, len(buffer)) or 0)
    if not copied:
        return None
    return buffer.value


def owner_of(win, hwnd):
    owner = wintypes.DWORD(0)
    thread_id = int(win.plain(
        win.user32.GetWindowThreadProcessId, int(hwnd), ctypes.byref(owner),
    ))
    return {
        "thread_id": thread_id,
        "process_id": int(owner.value),
        "last_error_read": False,
        "last_error_documented": False,
    }


def inspect_hwnd(win, hwnd):
    number = hwnd_int(hwnd)
    if number is None:
        return None
    is_window = bool(win.plain(win.user32.IsWindow, number))
    visible = bool(win.plain(win.user32.IsWindowVisible, number)) if is_window else False
    queried = class_name_of(win, number) if is_window else {
        "ok": False, "name": None, "last_error": None, "last_error_documented": True,
        "skipped": "IsWindow returned false; class query skipped",
    }
    owner = owner_of(win, number) if is_window else None
    return {
        "hwnd": number,
        "passed_as": "python_int",
        "is_window": is_window,
        "is_window_visible": visible,
        "class": queried,
        "owner": owner,
    }


def find_by_class(win, class_name):
    found, err = win.documented(win.user32.FindWindowW, class_name, None)
    number = hwnd_int(found)
    info = inspect_hwnd(win, number) if number is not None else None
    return {
        "returned_hwnd": number,
        "returned_null": number is None,
        "last_error": err,
        "last_error_documented": True,
        "not_found_code_defined": False,
        "inspected": info,
    }


def enum_helper_class(win, class_name):
    state = {"visited": 0, "matches": [], "truncated": False, "callback_error": False}

    @win.enum_proc_type
    def visit(hwnd, _lparam):
        try:
            state["visited"] += 1
            if state["visited"] > ENUM_CAP:
                state["truncated"] = True
                return False
            number = hwnd_int(hwnd)
            if number is None:
                return True
            if class_name_quiet(win, number) != class_name:
                return True
            owner = owner_of(win, number)
            state["matches"].append({
                "hwnd": number,
                "class_name": class_name,
                "process_id": owner["process_id"],
                "thread_id": owner["thread_id"],
                "is_window_visible": bool(win.plain(win.user32.IsWindowVisible, number)),
            })
        except Exception:
            state["callback_error"] = True
        return True

    # Keep the callback alive for the duration of the foreign call.
    win._enum_callback = visit
    returned, err = win.documented(win.user32.EnumWindows, visit, 0)
    stopped = bool(state["truncated"])
    return {
        "visited_toplevel": state["visited"],
        "helper_class_matches": state["matches"],
        "truncated": stopped,
        "callback_error": state["callback_error"],
        "api_returned": bool(returned),
        "stopped_by_callback": stopped,
        "last_error": err,
        "last_error_documented": True,
        "last_error_applicable": (not bool(returned)) and not stopped,
        "pid_filter_applied": False,
        "title_read": False,
        "non_helper_records_stored": False,
    }


def pipe_available(win, file_obj):
    import msvcrt
    handle = msvcrt.get_osfhandle(file_obj.fileno())
    available = wintypes.DWORD(0)
    ok = win.plain(
        win.kernel32.PeekNamedPipe,
        int(handle), None, 0, None, ctypes.byref(available), None,
    )
    if not ok:
        return None
    return int(available.value)


def script_sha256():
    import hashlib
    digest = hashlib.sha256()
    with open(__file__, "rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def base_document(version_note, windows_execution):
    return {
        "schema": SCHEMA,
        "windows_execution": windows_execution,
        "measured": windows_execution == "RUN",
        "platform": sys.platform,
        "python": sys.version.split()[0],
        "pointer_bits": int(ctypes.sizeof(ctypes.c_void_p) * 8),
        "script_sha256": script_sha256(),
        "project_version_check": version_note or "NOT_RECORDED",
        "project_version_source": "operator_note_only",
        "safety": {
            "shows_window": False,
            "activates_window": False,
            "injects_input": False,
            "minimizes_window": False,
            "scans_process_list": False,
            "opens_unrelated_process": False,
            "reads_window_titles": False,
            "network": False,
            "changes_system_settings": False,
            "creationflags": 0,
            "extended_style": "WS_EX_NOACTIVATE",
            "window_style_visible_bit": False,
            "differs_from_product_helper": [
                "hidden window; product helper displays its window with nCmdShow 5",
                "creationflags 0; product test uses 0x08000000",
                "WS_EX_NOACTIVATE; product helper uses extended style 0",
                "parent and child use the same interpreter",
                "environment is inherited; EE01 replaces it with an allowlist",
            ],
        },
        "last_error_contract": LAST_ERROR_CONTRACT,
        "limits": [
            "Facts in this file are not a root-cause verdict.",
            "FindWindowW last-error 0 is not a documented not-found code.",
            "GetWindowThreadProcessId, IsWindow, and IsWindowVisible have no documented last-error.",
            "A hidden helper is visible to FindWindowW and EnumWindows, and it is not a foreground test.",
            "Foreign process image names are intentionally absent.",
            "Matching desktop names do not mean the product suite would pass.",
            "Equal window-station or desktop names are not a session proof; compare session.id as well.",
            "declared_export_dll is the script source map, not proof that Windows loaded those exports.",
            "INIT_FAILED and NOT_RUN contain no window, session, or desktop measurements.",
        ],
        "declared_export_dll": {
            "user32": sorted(USER32_EXPORTS),
            "kernel32": sorted(KERNEL32_EXPORTS),
        },
    }


def prepare_output(path_text):
    if path_text:
        path = os.path.abspath(path_text)
    else:
        path = os.path.join(
            os.environ.get("TEMP") or os.environ.get("TMP") or os.getcwd(),
            "zhangdeng-realuse05-hwnd-diag",
            "diag.json",
        )
    parent = os.path.dirname(path)
    cursor = parent
    while True:
        marker = os.path.join(cursor, "v2", "construction", "PRODUCT_REALUSE05_REPORT.md")
        if os.path.exists(marker):
            raise SystemExit("refusing to write inside a Zhangdeng project tree: " + path)
        next_cursor = os.path.dirname(cursor)
        if next_cursor == cursor:
            break
        cursor = next_cursor
    os.makedirs(parent, exist_ok=True)
    return path


def write_json(path, document):
    temporary = path + ".partial"
    with open(temporary, "w", encoding="utf-8", newline="\n") as stream:
        json.dump(document, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    os.replace(temporary, path)


def emit_not_run(args):
    document = base_document(args.version_note, "NOT_RUN")
    document["measured"] = False
    document["pointer_bits"] = None
    document["win32_measurements"] = None
    document["parent"] = None
    document["child"] = None
    document["parent_observations"] = None
    document["helper_created"] = False
    document["reason"] = "sys.platform is not win32; no window was created and no Win32 API was called"
    text = json.dumps(document, ensure_ascii=False, indent=2)
    if args.output:
        write_json(prepare_output(args.output), document)
    else:
        print(text)
    return 2


def make_window(win, class_name):
    instance = win.plain(win.kernel32.GetModuleHandleW, None)

    @win.wnd_proc_type
    def window_proc(hwnd, message, wparam, lparam):
        if message == WM_CLOSE:
            return 0
        if message == WM_MOUSEACTIVATE:
            return MA_NOACTIVATE
        return win.user32.DefWindowProcW(hwnd, message, wparam, lparam)

    win._window_proc = window_proc

    class WNDCLASSW(ctypes.Structure):
        _fields_ = [
            ("style", wintypes.UINT),
            ("lpfnWndProc", win.wnd_proc_type),
            ("cbClsExtra", ctypes.c_int),
            ("cbWndExtra", ctypes.c_int),
            ("hInstance", wintypes.HINSTANCE),
            ("hIcon", wintypes.HANDLE),
            ("hCursor", wintypes.HANDLE),
            ("hbrBackground", wintypes.HANDLE),
            ("lpszMenuName", wintypes.LPCWSTR),
            ("lpszClassName", wintypes.LPCWSTR),
        ]

    definition = WNDCLASSW(
        0, window_proc, 0, 0, instance, None, None, None, None, class_name,
    )
    win.user32.RegisterClassW.argtypes = [ctypes.POINTER(WNDCLASSW)]
    win.user32.RegisterClassW.restype = wintypes.ATOM
    atom, register_error = win.documented(
        win.user32.RegisterClassW, ctypes.byref(definition),
    )
    if not atom:
        return {"ok": False, "stage": "RegisterClassW", "last_error": register_error, "hwnd": None}
    hwnd, create_error = win.documented(
        win.user32.CreateWindowExW,
        WS_EX_NOACTIVATE, class_name, "", WS_OVERLAPPEDWINDOW,
        0, 0, 16, 16, None, None, instance, None,
    )
    number = hwnd_int(hwnd)
    if number is None:
        win.plain(win.user32.UnregisterClassW, class_name, instance)
        return {"ok": False, "stage": "CreateWindowExW", "last_error": create_error, "hwnd": None}
    return {
        "ok": True,
        "stage": "created",
        "hwnd": number,
        "class_name": class_name,
        "register_last_error": register_error,
        "create_last_error": create_error,
        "instance": instance,
        "definition": definition,
    }


def destroy_window(win, created):
    if not created or not created.get("ok"):
        return {"destroyed": False, "unregistered": False}
    hwnd = int(created["hwnd"])
    class_name = created["class_name"]
    instance = created["instance"]
    destroyed = bool(win.plain(win.user32.DestroyWindow, hwnd))
    unregistered = bool(win.plain(win.user32.UnregisterClassW, class_name, instance))
    return {"destroyed": destroyed, "unregistered": unregistered}


def helper_main(token, timeout):
    if not token or len(token) != 16 or any(ch not in "0123456789abcdef" for ch in token):
        print("ZDDIAG " + json.dumps({"ok": False, "stage": "token"}), flush=True)
        return 2
    try:
        win = Win32()
        bind_enum(win)
    except Exception as exc:
        print("ZDDIAG " + json.dumps({
            "ok": False,
            "stage": "bind",
            "error_type": type(exc).__name__,
            "missing_exports": getattr(exc, "missing", None),
            "window_created": False,
        }), flush=True)
        return 1
    class_name = CLASS_PREFIX + token
    created = make_window(win, class_name)
    identity = own_identity(win)
    report = {"role": "helper", "ok": bool(created.get("ok")), "identity": identity}
    if created.get("ok"):
        report["window"] = {
            "hwnd": created["hwnd"],
            "class_name": class_name,
            "intentionally_hidden": True,
            "create_last_error": created["create_last_error"],
            "register_last_error": created["register_last_error"],
        }
        report["self_find_window"] = find_by_class(win, class_name)
        report["self_enum_before_pid_filter"] = enum_helper_class(win, class_name)
        report["self_owner"] = owner_of(win, created["hwnd"])
    else:
        report["window"] = created
    print("ZDDIAG " + json.dumps(report, ensure_ascii=False), flush=True)
    raw_stdin = sys.stdin.buffer
    deadline = time.monotonic() + max(1.0, float(timeout))
    pending = b""
    try:
        while time.monotonic() < deadline:
            available = pipe_available(win, raw_stdin)
            if available:
                pending += raw_stdin.read(min(int(available), 4000))
                if b"\n" in pending and pending.splitlines()[0].strip() == b"QUIT":
                    break
            time.sleep(0.05)
    finally:
        destroy_window(win, created)
    return 0


def read_helper_report(win, process, timeout):
    deadline = time.monotonic() + timeout
    buffer = b""
    while time.monotonic() < deadline and b"\n" not in buffer and len(buffer) <= STDOUT_CAP:
        available = pipe_available(win, process.stdout) if process.stdout else 0
        if available:
            buffer += os.read(process.stdout.fileno(), min(int(available), 4096))
        elif process.poll() is not None:
            if process.stdout:
                buffer += process.stdout.read() or b""
            break
        else:
            time.sleep(0.02)
    if len(buffer) > STDOUT_CAP:
        return None, "stdout-cap"
    text = buffer.decode("utf-8", errors="replace")
    for line in text.splitlines():
        if line.startswith("ZDDIAG "):
            try:
                return json.loads(line[7:]), None
            except json.JSONDecodeError as exc:
                return None, "json:" + exc.msg
    if process.poll() is not None:
        return None, "helper-exited:" + str(process.returncode)
    return None, "startup-timeout"


def comparisons(parent_identity, child_report, parent_find, parent_enum, serialized):
    child_identity = (child_report or {}).get("identity") or {}
    child_window = (child_report or {}).get("window") or {}
    child_pid = child_identity.get("pid")
    child_hwnd = child_window.get("hwnd")

    def name_of(identity, key):
        return ((identity.get(key) or {}).get("name") or {}).get("name")

    def session_of(identity):
        return (identity.get("session") or {}).get("id")

    find_hwnd = parent_find.get("returned_hwnd") if parent_find else None
    serialized_owner = ((serialized or {}).get("owner") or {}).get("process_id")
    enum_matches = (parent_enum or {}).get("helper_class_matches") or []
    enum_child = [row for row in enum_matches if row.get("process_id") == child_pid]
    return {
        "child_self_pid_equals_os_pid": child_pid == (child_report or {}).get("os_pid"),
        "session_id_equal": (
            None if session_of(parent_identity) is None or session_of(child_identity) is None
            else session_of(parent_identity) == session_of(child_identity)
        ),
        "window_station_name_equal": (
            None if not name_of(parent_identity, "window_station") or not name_of(child_identity, "window_station")
            else name_of(parent_identity, "window_station") == name_of(child_identity, "window_station")
        ),
        "desktop_name_equal": (
            None if not name_of(parent_identity, "desktop") or not name_of(child_identity, "desktop")
            else name_of(parent_identity, "desktop") == name_of(child_identity, "desktop")
        ),
        "child_self_find_equals_created": (
            None if child_hwnd is None else
            ((child_report or {}).get("self_find_window") or {}).get("returned_hwnd") == child_hwnd
        ),
        "parent_find_equals_child_hwnd": None if child_hwnd is None else find_hwnd == child_hwnd,
        "serialized_owner_equals_child": None if child_pid is None or serialized_owner is None
        else serialized_owner == child_pid,
        "serialized_class_equals_helper": (
            None if not serialized else
            ((serialized.get("class") or {}).get("name") == child_window.get("class_name"))
        ),
        "parent_enum_match_count": len(enum_matches),
        "parent_enum_matches_owned_by_child": len(enum_child),
    }


def init_failure_document(version_note, exc):
    document = base_document(version_note, "INIT_FAILED")
    document["measured"] = False
    document["pointer_bits"] = None
    document["win32_measurements"] = None
    document["parent"] = None
    document["child"] = None
    document["parent_observations"] = None
    document["comparisons"] = None
    document["helper_created"] = False
    document["reason"] = "Win32 binding failed before any helper was created; no window measurements were taken"
    document["init_error"] = {
        "type": type(exc).__name__,
        "message": str(exc)[:500],
        "missing_exports": getattr(exc, "missing", None),
    }
    document["interpreter"] = {
        "python": sys.version.split()[0],
        "pointer_bits": int(ctypes.sizeof(ctypes.c_void_p) * 8),
        "note": "interpreter fact only; not a Win32 observation",
    }
    return document


def parent_main(args):
    import secrets
    output = prepare_output(args.output)
    try:
        win = Win32()
        bind_enum(win)
    except Exception as exc:
        document = init_failure_document(args.version_note, exc)
        try:
            write_json(output, document)
        except OSError as write_exc:
            print("init-failure-json-not-written: " + str(write_exc), file=sys.stderr)
            return 1
        print(output)
        return 1
    token = secrets.token_hex(8)
    timeout = min(max(float(args.timeout), 5.0), 60.0)
    started = time.time()
    state = {"done": False}
    lock = threading.Lock()
    process = subprocess.Popen(
        [sys.executable, os.path.abspath(__file__), "--helper", token, str(timeout + 10.0)],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        creationflags=0, shell=False,
    )

    def finish(document, code):
        with lock:
            if state["done"]:
                return
            state["done"] = True
            try:
                write_json(output, document)
            except OSError:
                pass
        print(output)
        raise SystemExit(code)

    def watchdog():
        time.sleep(timeout)
        with lock:
            if state["done"]:
                return
            state["done"] = True
        if process.poll() is None:
            process.terminate()
        document = base_document(args.version_note, "PARTIAL")
        document["measured"] = False
        document["reason"] = "timeout; helper cleanup requested; observations may be absent"
        document["cleanup"] = {"terminated": True}
        try:
            write_json(output, document)
        except OSError:
            pass
        os._exit(3)

    threading.Thread(target=watchdog, daemon=True).start()
    child_report = None
    child_error = None
    stderr_text = ""
    cleanup = {"terminated": False, "quit_sent": False, "destroyed_by_helper": None}
    try:
        child_report, child_error = read_helper_report(win, process, min(8.0, timeout))
        if child_report is not None:
            child_report["os_pid"] = int(process.pid)
        parent_identity = own_identity(win)
        class_name = CLASS_PREFIX + token
        child_hwnd = ((child_report or {}).get("window") or {}).get("hwnd")
        serialized = inspect_hwnd(win, child_hwnd) if child_hwnd else None
        parent_find = find_by_class(win, class_name)
        parent_enum = enum_helper_class(win, class_name)
        if process.stdin:
            process.stdin.write(b"QUIT\n")
            process.stdin.flush()
            cleanup["quit_sent"] = True
        try:
            _stdout, stderr = process.communicate(timeout=3)
            stderr_text = (stderr or b"").decode("utf-8", errors="replace")[-400:]
        except subprocess.TimeoutExpired:
            process.terminate()
            cleanup["terminated"] = True
            _stdout, stderr = process.communicate(timeout=3)
            stderr_text = (stderr or b"").decode("utf-8", errors="replace")[-400:]
        cleanup["child_exit_code"] = process.returncode
        document = base_document(args.version_note, "RUN" if child_report and child_report.get("ok") else "PARTIAL")
        document["measured"] = document["windows_execution"] == "RUN"
        document["binding"] = {
            "resolved_exports": win.resolved_exports,
            "probe": "GetProcAddress only; exports were not called during the probe",
        }
        document["duration_seconds"] = round(time.time() - started, 3)
        document["parent"] = parent_identity
        document["child"] = child_report
        document["child_read_error"] = child_error
        document["child_stderr_tail"] = stderr_text or None
        document["parent_observations"] = {
            "serialized_hwnd": serialized,
            "find_window_raw": parent_find,
            "enum_windows_before_pid_filter": parent_enum,
        }
        document["comparisons"] = comparisons(
            parent_identity, child_report, parent_find, parent_enum, serialized,
        )
        document["cleanup"] = cleanup
        code = 0 if document["windows_execution"] == "RUN" else 1
        finish(document, code)
    except SystemExit:
        raise
    except Exception as exc:
        if process.poll() is None:
            process.terminate()
            cleanup["terminated"] = True
        document = base_document(args.version_note, "PARTIAL")
        document["measured"] = False
        document["reason"] = type(exc).__name__ + ": " + str(exc)[:300]
        document["child"] = child_report
        document["child_read_error"] = child_error
        document["cleanup"] = cleanup
        finish(document, 1)
    return 1


def _attr_owner(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return ""


def static_check():
    source = open(__file__, "r", encoding="utf-8").read()
    tree = ast.parse(source)
    allowed_imports = {
        "__future__", "argparse", "ast", "ctypes", "hashlib", "json", "msvcrt",
        "os", "secrets", "subprocess", "sys", "threading", "time",
    }
    violations = []
    used_user32 = set()
    used_kernel32 = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                if root not in allowed_imports:
                    violations.append("import " + alias.name)
        elif isinstance(node, ast.ImportFrom):
            root = (node.module or "").split(".")[0]
            if root not in {"ctypes", "__future__"}:
                violations.append("from " + (node.module or ""))
        elif isinstance(node, ast.Attribute) and _attr_owner(node.value) == "user32":
            used_user32.add(node.attr)
            if node.attr not in USER32_EXPORTS:
                violations.append("user32." + node.attr)
        elif isinstance(node, ast.Attribute) and _attr_owner(node.value) == "kernel32":
            used_kernel32.add(node.attr)
            if node.attr not in KERNEL32_EXPORTS:
                violations.append("kernel32." + node.attr)
    missing_user = sorted(USER32_EXPORTS - used_user32)
    missing_kernel = sorted(KERNEL32_EXPORTS - used_kernel32)
    if missing_user:
        violations.append("unbound user32 " + ",".join(missing_user))
    if missing_kernel:
        violations.append("unbound kernel32 " + ",".join(missing_kernel))
    overlap = sorted(USER32_EXPORTS & KERNEL32_EXPORTS)
    if overlap:
        violations.append("dll overlap " + ",".join(overlap))
    if violations:
        print("static-check failed: " + ", ".join(violations[:20]))
        return 1
    print("static-check ok")
    return 0


def parse_args(argv):
    parser = argparse.ArgumentParser(description="Read-only REALUSE05 window namespace diagnostic")
    parser.add_argument("--output", help="Absolute JSON path outside the project tree")
    parser.add_argument("--timeout", type=float, default=20.0, help="Seconds before self-stop (5-60)")
    parser.add_argument("--version-note", default="", help="Operator-supplied version marker; the script does not discover it")
    parser.add_argument("--static-check", action="store_true", help="Check this file's API allowlist and exit")
    parser.add_argument("--helper", help=argparse.SUPPRESS)
    parser.add_argument("helper_timeout", nargs="?", help=argparse.SUPPRESS)
    return parser.parse_args(argv)


def main(argv):
    args = parse_args(argv)
    if args.static_check:
        return static_check()
    if args.helper:
        if sys.platform != "win32":
            print("ZDDIAG " + json.dumps({"ok": False, "stage": "not-windows"}))
            return 2
        return helper_main(args.helper, float(args.helper_timeout or "8"))
    if sys.platform != "win32":
        return emit_not_run(args)
    return parent_main(args)


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except SystemExit as exc:
        code = exc.code
        if code is None:
            raise
        if isinstance(code, int):
            sys.exit(code)
        raise
