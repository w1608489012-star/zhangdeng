#!/usr/bin/env python3
"""Track X HWND cross-process diagnostic. Synthetic windows only. No user data."""
from __future__ import annotations

import ctypes
import json
import os
import subprocess
import sys
import time
from ctypes import wintypes
from datetime import datetime, timezone, timedelta
from pathlib import Path

CREATE_NO_WINDOW = 0x08000000
SW_SHOWNORMAL = 5
SW_MINIMIZE = 6
SW_RESTORE = 9
WM_CLOSE = 0x0010
WM_DESTROY = 0x0002
WM_QUIT = 0x0012
WS_OVERLAPPEDWINDOW = 0x00CF0000
GW_OWNER = 4

TZ = timezone(timedelta(hours=8))


def now_text() -> str:
    return datetime.now(TZ).strftime("%Y-%m-%d %H:%M:%S %z") + " Asia/Shanghai (UTC+8)"


def user32():
    return ctypes.WinDLL("user32", use_last_error=True)


def kernel32():
    return ctypes.WinDLL("kernel32", use_last_error=True)


def object_name(handle) -> str:
    u = user32()
    u.GetUserObjectInformationW.argtypes = [
        wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)
    ]
    u.GetUserObjectInformationW.restype = wintypes.BOOL
    needed = wintypes.DWORD()
    uo_name = 2
    u.GetUserObjectInformationW(handle, uo_name, None, 0, ctypes.byref(needed))
    n = max(int(needed.value), 4)
    buf = ctypes.create_unicode_buffer(n // 2 + 2)
    if not u.GetUserObjectInformationW(handle, uo_name, buf, ctypes.sizeof(buf), ctypes.byref(needed)):
        return "UNKNOWN"
    return buf.value or "UNKNOWN"


def current_desktop_facts() -> dict:
    k = kernel32()
    u = user32()
    u.GetProcessWindowStation.restype = wintypes.HWINSTA
    u.GetThreadDesktop.argtypes = [wintypes.DWORD]
    u.GetThreadDesktop.restype = wintypes.HDESK
    k.GetCurrentThreadId.restype = wintypes.DWORD
    k.GetCurrentProcessId.restype = wintypes.DWORD
    station = u.GetProcessWindowStation()
    desktop = u.GetThreadDesktop(k.GetCurrentThreadId())
    session = None
    try:
        import ctypes.wintypes as wt
        # ProcessIdToSessionId
        k.ProcessIdToSessionId.argtypes = [wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
        k.ProcessIdToSessionId.restype = wintypes.BOOL
        sid = wintypes.DWORD()
        if k.ProcessIdToSessionId(k.GetCurrentProcessId(), ctypes.byref(sid)):
            session = int(sid.value)
    except Exception as exc:  # noqa: BLE001
        session = f"error:{exc}"
    integrity = "UNKNOWN"
    elevated = None
    appcontainer = None
    restricted = None
    try:
        adv = ctypes.WinDLL("advapi32", use_last_error=True)
        TOKEN_QUERY = 0x0008
        token = wintypes.HANDLE()
        adv.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)]
        adv.OpenProcessToken.restype = wintypes.BOOL
        k.GetCurrentProcess.restype = wintypes.HANDLE
        k.CloseHandle.argtypes = [wintypes.HANDLE]
        k.CloseHandle.restype = wintypes.BOOL
        if adv.OpenProcessToken(k.GetCurrentProcess(), TOKEN_QUERY, ctypes.byref(token)):
            try:
                adv.GetTokenInformation.argtypes = [
                    wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)
                ]
                adv.GetTokenInformation.restype = wintypes.BOOL
                adv.IsTokenRestricted.argtypes = [wintypes.HANDLE]
                adv.IsTokenRestricted.restype = wintypes.BOOL
                restricted = bool(adv.IsTokenRestricted(token))

                def token_info(klass, size_hint=16):
                    needed = wintypes.DWORD()
                    adv.GetTokenInformation(token, klass, None, 0, ctypes.byref(needed))
                    buf = ctypes.create_string_buffer(max(int(needed.value), size_hint))
                    if not adv.GetTokenInformation(token, klass, buf, len(buf), ctypes.byref(needed)):
                        return None
                    return buf

                # TokenElevation = 20, TokenIsAppContainer = 29, TokenIntegrityLevel = 25
                buf = token_info(20)
                if buf:
                    elevated = bool(ctypes.cast(buf, ctypes.POINTER(wintypes.DWORD)).contents.value)
                buf = token_info(29)
                if buf:
                    appcontainer = bool(ctypes.cast(buf, ctypes.POINTER(wintypes.DWORD)).contents.value)
                buf = token_info(25, 32)
                if buf:
                    # SID pointer at start of TOKEN_MANDATORY_LABEL
                    sid = ctypes.cast(buf, ctypes.POINTER(ctypes.c_void_p)).contents.value
                    conv = adv.ConvertSidToStringSidW
                    conv.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.LPWSTR)]
                    conv.restype = wintypes.BOOL
                    out = wintypes.LPWSTR()
                    if conv(sid, ctypes.byref(out)):
                        integrity = out.value
                        k.LocalFree.argtypes = [ctypes.c_void_p]
                        k.LocalFree(out)
            finally:
                k.CloseHandle(token)
    except Exception as exc:  # noqa: BLE001
        integrity = f"error:{exc}"
    return {
        "pid": int(k.GetCurrentProcessId()),
        "tid": int(k.GetCurrentThreadId()),
        "session_id": session,
        "window_station": object_name(station),
        "desktop": object_name(desktop),
        "integrity_sid": integrity,
        "elevated": elevated,
        "appcontainer": appcontainer,
        "is_token_restricted": restricted,
        "qt_qpa_platform": os.environ.get("QT_QPA_PLATFORM"),
        "executable": sys.executable,
        "argv": sys.argv,
        "time": now_text(),
    }


def enum_top_level_windows(*, filter_pid: int | None = None, class_prefix: str | None = None,
                           title_contains: tuple[str, ...] = ()) -> list[dict]:
    u = user32()
    WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    u.EnumWindows.argtypes = [WNDENUMPROC, wintypes.LPARAM]
    u.EnumWindows.restype = wintypes.BOOL
    u.IsWindow.argtypes = [wintypes.HWND]
    u.IsWindow.restype = wintypes.BOOL
    u.IsWindowVisible.argtypes = [wintypes.HWND]
    u.IsWindowVisible.restype = wintypes.BOOL
    u.IsIconic.argtypes = [wintypes.HWND]
    u.IsIconic.restype = wintypes.BOOL
    u.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
    u.GetWindow.restype = wintypes.HWND
    u.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    u.GetClassNameW.restype = ctypes.c_int
    u.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    u.GetWindowTextLengthW.restype = ctypes.c_int
    u.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    u.GetWindowTextW.restype = ctypes.c_int
    u.GetWindowThreadProcessId.argtypes = [wintypes.HWND, wintypes.LPDWORD]
    u.GetWindowThreadProcessId.restype = wintypes.DWORD
    found: list[dict] = []

    @WNDENUMPROC
    def cb(hwnd, _lp):
        pid = wintypes.DWORD()
        tid = int(u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid)))
        owner_pid = int(pid.value)
        if filter_pid is not None and owner_pid != int(filter_pid):
            return True
        cls = ctypes.create_unicode_buffer(512)
        u.GetClassNameW(hwnd, cls, 512)
        class_name = cls.value
        if class_prefix and not class_name.startswith(class_prefix):
            return True
        n = max(0, int(u.GetWindowTextLengthW(hwnd)))
        title_buf = ctypes.create_unicode_buffer(min(n + 1, 4096))
        if n:
            u.GetWindowTextW(hwnd, title_buf, len(title_buf))
        title = title_buf.value
        if title_contains and not any(part in title for part in title_contains):
            return True
        owned = u.GetWindow(hwnd, GW_OWNER)
        found.append({
            "hwnd": int(hwnd) if hwnd else 0,
            "hwnd_hex": hex(int(hwnd) if hwnd else 0),
            "pid": owner_pid,
            "tid": tid,
            "class": class_name,
            "title": title,
            "visible": bool(u.IsWindowVisible(hwnd)),
            "iconic": bool(u.IsIconic(hwnd)),
            "has_owner": bool(owned),
            "is_window": bool(u.IsWindow(hwnd)),
        })
        return True

    ctypes.set_last_error(0)
    ok = bool(u.EnumWindows(cb, 0))
    err = ctypes.get_last_error()
    for row in found:
        row["_enum_ok"] = ok
        row["_enum_error"] = err
    return found


def inspect_hwnd(hwnd_value: int) -> dict:
    u = user32()
    u.IsWindow.argtypes = [wintypes.HWND]
    u.IsWindow.restype = wintypes.BOOL
    u.IsWindowVisible.argtypes = [wintypes.HWND]
    u.IsWindowVisible.restype = wintypes.BOOL
    u.GetWindowThreadProcessId.argtypes = [wintypes.HWND, wintypes.LPDWORD]
    u.GetWindowThreadProcessId.restype = wintypes.DWORD
    hwnd = wintypes.HWND(hwnd_value)
    owner = wintypes.DWORD()
    tid = int(u.GetWindowThreadProcessId(hwnd, ctypes.byref(owner)))
    # Contrast: call WITHOUT argtypes, like the Batch 00 capture driver.
    bare = ctypes.windll.user32
    bare_owner = wintypes.DWORD(0xFFFFFFFF)
    try:
        bare.GetWindowThreadProcessId(hwnd, ctypes.byref(bare_owner))
        bare_pid = int(bare_owner.value)
        bare_ok = True
        bare_err = 0
    except Exception as exc:  # noqa: BLE001
        bare_pid = None
        bare_ok = False
        bare_err = str(exc)
    return {
        "hwnd_value": hwnd_value,
        "hwnd_hex": hex(hwnd_value),
        "is_window": bool(u.IsWindow(hwnd)),
        "visible": bool(u.IsWindowVisible(hwnd)),
        "typed_argtypes_owner_pid": int(owner.value),
        "typed_argtypes_tid": tid,
        "bare_windll_owner_pid": bare_pid,
        "bare_windll_ok": bare_ok,
        "bare_windll_error": bare_err,
    }


def native_child_main(label: str) -> int:
    facts = current_desktop_facts()
    u = user32()
    k = kernel32()
    lresult = ctypes.c_ssize_t
    wndproc_type = ctypes.WINFUNCTYPE(lresult, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
    u.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    u.DefWindowProcW.restype = lresult
    u.DestroyWindow.argtypes = [wintypes.HWND]
    u.DestroyWindow.restype = wintypes.BOOL
    u.PostQuitMessage.argtypes = [ctypes.c_int]
    u.RegisterClassW.restype = wintypes.ATOM
    u.CreateWindowExW.argtypes = [
        wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
        ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
        wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, ctypes.c_void_p,
    ]
    u.CreateWindowExW.restype = wintypes.HWND
    u.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    u.UpdateWindow.argtypes = [wintypes.HWND]
    u.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
    u.GetMessageW.restype = ctypes.c_int
    u.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
    u.FindWindowW.restype = wintypes.HWND
    k.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
    k.GetModuleHandleW.restype = wintypes.HMODULE

    @wndproc_type
    def window_proc(hwnd, message, wparam, lparam):
        if message == WM_CLOSE:
            u.DestroyWindow(hwnd)
            return 0
        if message == WM_DESTROY:
            u.PostQuitMessage(0)
            return 0
        return u.DefWindowProcW(hwnd, message, wparam, lparam)

    class_name = f"ZhangdengTrackX01Native{label}"
    title = f"TrackX01 合成测试窗口 {label}"
    instance = k.GetModuleHandleW(None)

    class WNDCLASSW(ctypes.Structure):
        _fields_ = [
            ("style", wintypes.UINT), ("lpfnWndProc", wndproc_type),
            ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int),
            ("hInstance", wintypes.HINSTANCE), ("hIcon", wintypes.HANDLE),
            ("hCursor", wintypes.HANDLE), ("hbrBackground", wintypes.HANDLE),
            ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR),
        ]

    definition = WNDCLASSW(0, window_proc, 0, 0, instance, None, None, None, None, class_name)
    u.RegisterClassW.argtypes = [ctypes.POINTER(WNDCLASSW)]
    if not u.RegisterClassW(ctypes.byref(definition)):
        print(json.dumps({"event": "REGISTER_FAILED", "error": ctypes.get_last_error(), **facts}), flush=True)
        return 3
    hwnd = u.CreateWindowExW(
        0, class_name, title, WS_OVERLAPPEDWINDOW,
        60 + (label == "B") * 80, 60 + (label == "B") * 80, 640, 420,
        None, None, instance, None,
    )
    if not hwnd:
        print(json.dumps({"event": "CREATE_FAILED", "error": ctypes.get_last_error(), **facts}), flush=True)
        return 4
    u.ShowWindow(hwnd, SW_SHOWNORMAL)
    u.UpdateWindow(hwnd)
    found = u.FindWindowW(class_name, None)
    raw = int(hwnd) if hwnd else 0
    print(json.dumps({
        "event": "READY",
        "label": label,
        "hwnd": raw,
        "hwnd_hex": hex(raw),
        "self_find_hwnd": int(found or 0),
        "class_name": class_name,
        "title": title,
        **facts,
    }, ensure_ascii=False), flush=True)
    message = wintypes.MSG()
    while True:
        status = int(u.GetMessageW(ctypes.byref(message), None, 0, 0))
        if status <= 0:
            break
        u.TranslateMessage(ctypes.byref(message))
        u.DispatchMessageW(ctypes.byref(message))
    return 0


def qt_child_main(platform: str, title: str) -> int:
    if platform == "offscreen":
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
    else:
        os.environ.pop("QT_QPA_PLATFORM", None)
        os.environ.pop("QT_QUICK_BACKEND", None)
    from PySide6.QtWidgets import QApplication, QWidget, QLabel
    from PySide6.QtCore import Qt, QTimer

    facts = current_desktop_facts()
    app = QApplication(sys.argv)
    win = QWidget()
    win.setWindowTitle(title)
    win.resize(640, 420)
    QLabel(f"Track X Qt synthetic\nplatform={app.platformName()}", win)
    win.show()
    hwnd = int(win.winId())
    payload = {
        "event": "READY",
        "kind": "qt",
        "requested_platform": platform,
        "qt_platform": app.platformName(),
        "window_visible": bool(win.isVisible()),
        "hwnd": hwnd,
        "hwnd_hex": hex(hwnd),
        "title": title,
        **facts,
        "pid_after_show": os.getpid(),
    }
    print(json.dumps(payload, ensure_ascii=False), flush=True)

    def quit_later():
        app.quit()

    # Stay up long enough for the parent to inspect, unless parent closes us earlier.
    QTimer.singleShot(20000, quit_later)
    return int(app.exec())


def _read_json_line(proc, timeout: float = 8.0) -> dict | str:
    deadline = time.monotonic() + timeout
    buf = b""
    while time.monotonic() < deadline:
        if proc.stdout is None:
            return "stdout-unavailable"
        line = proc.stdout.readline()
        if line:
            text = line.decode("utf-8", errors="replace").strip()
            try:
                return json.loads(text)
            except json.JSONDecodeError:
                return {"event": "NONJSON", "raw": text[:300]}
        if proc.poll() is not None:
            rest = (proc.stdout.read() or b"").decode("utf-8", errors="replace")
            err = (proc.stderr.read() if proc.stderr else b"") or b""
            return f"exited:{proc.returncode}:{rest[:300]}:{err.decode('utf-8', errors='replace')[:300]}"
        time.sleep(0.02)
    return "startup-timeout"


def spawn_self(args: list[str], *, no_window: bool) -> subprocess.Popen:
    cmd = [sys.executable, "-B", str(Path(__file__).resolve()), *args]
    flags = CREATE_NO_WINDOW if no_window else 0
    return subprocess.Popen(
        cmd, cwd=str(Path(__file__).resolve().parent), shell=False, creationflags=flags,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )


def close_hwnd(hwnd_value: int) -> None:
    u = user32()
    u.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    u.PostMessageW.restype = wintypes.BOOL
    u.PostMessageW(wintypes.HWND(hwnd_value), WM_CLOSE, 0, 0)


def try_minimize_restore_foreground(hwnd_value: int, expected_pid: int) -> dict:
    u = user32()
    u.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    u.ShowWindow.restype = wintypes.BOOL
    u.IsIconic.argtypes = [wintypes.HWND]
    u.IsIconic.restype = wintypes.BOOL
    u.IsWindowVisible.argtypes = [wintypes.HWND]
    u.IsWindowVisible.restype = wintypes.BOOL
    u.SetForegroundWindow.argtypes = [wintypes.HWND]
    u.SetForegroundWindow.restype = wintypes.BOOL
    u.GetForegroundWindow.restype = wintypes.HWND
    u.GetWindowThreadProcessId.argtypes = [wintypes.HWND, wintypes.LPDWORD]
    u.GetWindowThreadProcessId.restype = wintypes.DWORD
    hwnd = wintypes.HWND(hwnd_value)
    result = {"hwnd": hwnd_value, "expected_pid": expected_pid}
    owner = wintypes.DWORD()
    u.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
    if int(owner.value) != int(expected_pid):
        result["status"] = "REFUSED_OWNERSHIP_MISMATCH"
        result["actual_pid"] = int(owner.value)
        return result
    min_ok = bool(u.ShowWindow(hwnd, SW_MINIMIZE))
    time.sleep(0.2)
    result["minimize_called"] = min_ok
    result["is_iconic_after_minimize"] = bool(u.IsIconic(hwnd))
    rest_ok = bool(u.ShowWindow(hwnd, SW_RESTORE))
    time.sleep(0.2)
    result["restore_called"] = rest_ok
    result["is_iconic_after_restore"] = bool(u.IsIconic(hwnd))
    result["visible_after_restore"] = bool(u.IsWindowVisible(hwnd))
    # Honest foreground attempt: no AttachThreadInput / keybd_event bypass.
    fg_ok = bool(u.SetForegroundWindow(hwnd))
    time.sleep(0.15)
    fg = u.GetForegroundWindow()
    fg_pid = wintypes.DWORD()
    u.GetWindowThreadProcessId(fg, ctypes.byref(fg_pid))
    result["set_foreground_return"] = fg_ok
    result["foreground_hwnd"] = int(fg) if fg else 0
    result["foreground_pid"] = int(fg_pid.value)
    result["foreground_is_target"] = (int(fg) if fg else 0) == int(hwnd_value)
    if result["foreground_is_target"]:
        result["foreground_status"] = "PASS"
    elif not fg_ok:
        result["foreground_status"] = "WINDOWS_REFUSED_SETFOREGROUND"
    else:
        result["foreground_status"] = "RETURNED_TRUE_BUT_FOREGROUND_NOT_TARGET"
    return result


def parent_main(out_path: Path) -> int:
    report: dict = {
        "check": "TRACK_X01_HWND_CROSS_PROCESS_DIAG",
        "started_at": now_text(),
        "host": current_desktop_facts(),
        "cases": {},
    }
    # Read-only glance at any already-open 掌灯 windows (do not close or click them).
    report["preexisting_zhangdeng_windows"] = enum_top_level_windows(
        title_contains=("掌灯", "UI施工候选")
    )

    def observe_child(tag: str, args: list[str], no_window: bool, class_prefix: str | None,
                      expected_title_part: str | None, operate: bool) -> dict:
        proc = spawn_self(args, no_window=no_window)
        ready = _read_json_line(proc, timeout=12.0)
        row: dict = {
            "create_no_window": no_window,
            "launcher_pid": os.getpid(),
            "child_popen_pid": proc.pid,
            "ready": ready,
        }
        if not isinstance(ready, dict) or ready.get("event") != "READY":
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
            err = b""
            try:
                if proc.stderr:
                    err = proc.stderr.read() or b""
            except Exception:
                pass
            row["status"] = "CHILD_START_FAILED"
            row["stderr_tail"] = err.decode("utf-8", errors="replace")[-600:]
            return row
        hwnd = int(ready.get("hwnd") or 0)
        child_pid = int(ready.get("pid") or proc.pid)
        row["session_compare"] = {
            "host_session": report["host"].get("session_id"),
            "child_session": ready.get("session_id"),
            "host_station": report["host"].get("window_station"),
            "child_station": ready.get("window_station"),
            "host_desktop": report["host"].get("desktop"),
            "child_desktop": ready.get("desktop"),
            "same_session": report["host"].get("session_id") == ready.get("session_id"),
            "same_desktop": (
                report["host"].get("window_station") == ready.get("window_station")
                and report["host"].get("desktop") == ready.get("desktop")
            ),
        }
        row["inspect_reported_hwnd"] = inspect_hwnd(hwnd) if hwnd else None
        row["enum_by_child_pid"] = enum_top_level_windows(filter_pid=child_pid)
        row["enum_by_launcher_pid"] = enum_top_level_windows(filter_pid=os.getpid())
        if class_prefix:
            row["enum_by_class_prefix"] = enum_top_level_windows(class_prefix=class_prefix)
        if expected_title_part:
            row["enum_by_title"] = enum_top_level_windows(title_contains=(expected_title_part,))
        owner_pid = (row["inspect_reported_hwnd"] or {}).get("typed_argtypes_owner_pid")
        found_by_pid = [w for w in row["enum_by_child_pid"] if w.get("hwnd") == hwnd]
        row["attribution"] = {
            "reported_hwnd_owner_is_child": owner_pid == child_pid,
            "enum_by_child_pid_found_reported_hwnd": bool(found_by_pid),
            "enum_by_launcher_pid_found_reported_hwnd": any(w.get("hwnd") == hwnd for w in row["enum_by_launcher_pid"]),
            "launcher_pid_equals_child_pid": os.getpid() == child_pid,
        }
        if operate and owner_pid == child_pid and hwnd:
            row["operations"] = try_minimize_restore_foreground(hwnd, child_pid)
        else:
            row["operations"] = {"status": "SKIPPED_NO_CONFIRMED_OWNERSHIP_OR_NOT_REQUESTED"}
        # Close only our synthetic window, then confirm it disappears.
        if hwnd and owner_pid == child_pid:
            close_hwnd(hwnd)
            deadline = time.monotonic() + 5.0
            gone = False
            while time.monotonic() < deadline:
                if proc.poll() is not None:
                    gone = True
                    break
                living = enum_top_level_windows(filter_pid=child_pid)
                if not any(w.get("hwnd") == hwnd for w in living):
                    gone = True
                    break
                time.sleep(0.05)
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
            row["close"] = {
                "window_gone_or_process_exited": gone,
                "process_exit": proc.poll(),
                "old_hwnd_is_window_after": inspect_hwnd(hwnd).get("is_window"),
            }
        else:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
            row["close"] = {"status": "TERMINATED_WITHOUT_CONFIRMED_OWNERSHIP_CLOSE"}
        row["status"] = "OK"
        return row

    # Case A: official-style CREATE_NO_WINDOW native child (two same-app instances).
    report["cases"]["native_A_create_no_window"] = observe_child(
        "A", ["--native-child", "A"], True, "ZhangdengTrackX01Native", "合成测试窗口 A", True
    )
    report["cases"]["native_B_create_no_window"] = observe_child(
        "B", ["--native-child", "B"], True, "ZhangdengTrackX01Native", "合成测试窗口 B", False
    )
    # Case B: same native child WITHOUT CREATE_NO_WINDOW.
    report["cases"]["native_A_visible_console_flag"] = observe_child(
        "C", ["--native-child", "C"], False, "ZhangdengTrackX01Native", "合成测试窗口 C", False
    )

    # Case C: two instances overlapping in time, same class prefix, distinguish by HWND/PID.
    p1 = spawn_self(["--native-child", "D"], no_window=True)
    p2 = spawn_self(["--native-child", "E"], no_window=True)
    r1 = _read_json_line(p1)
    r2 = _read_json_line(p2)
    distinguish = {
        "ready_D": r1,
        "ready_E": r2,
    }
    if isinstance(r1, dict) and isinstance(r2, dict) and r1.get("event") == "READY" and r2.get("event") == "READY":
        listed = enum_top_level_windows(class_prefix="ZhangdengTrackX01Native")
        distinguish["enum_both"] = listed
        distinguish["distinct_hwnds"] = int(r1["hwnd"]) != int(r2["hwnd"])
        distinguish["distinct_pids"] = int(r1["pid"]) != int(r2["pid"])
        distinguish["both_found"] = sorted(w["hwnd"] for w in listed if w["hwnd"] in {int(r1["hwnd"]), int(r2["hwnd"])}) == sorted([int(r1["hwnd"]), int(r2["hwnd"])])
        distinguish["status"] = "PASS" if distinguish["distinct_hwnds"] and distinguish["both_found"] else "FAIL"
        for hwnd, proc in ((int(r1["hwnd"]), p1), (int(r2["hwnd"]), p2)):
            close_hwnd(hwnd)
            if proc.poll() is None:
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.terminate()
                    proc.wait(timeout=5)
    else:
        distinguish["status"] = "CHILD_START_FAILED"
        for proc in (p1, p2):
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
    report["cases"]["distinguish_two_same_app_instances"] = distinguish

    # Official REALUSE05 fixture, exact spawn flags.
    fixture = Path(r"D:\codex\zhangdeng-track-x01\v2\app\evidence\knowledge_core02_children\product_realuse05_window.py")
    app_root = Path(r"D:\codex\zhangdeng-track-x01\v2\app")

    def spawn_official_fixture(label: str) -> dict:
        proc = subprocess.Popen(
            [sys.executable, str(fixture), "--window-fixture", label],
            cwd=str(app_root), shell=False, creationflags=CREATE_NO_WINDOW,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
        line = _read_json_line.__wrapped__ if hasattr(_read_json_line, "__wrapped__") else None
        # Official fixture prints READY:hwnd:found:label, not JSON.
        deadline = time.monotonic() + 8.0
        text = "startup-timeout"
        while time.monotonic() < deadline:
            if proc.stdout is None:
                text = "stdout-unavailable"
                break
            raw = proc.stdout.readline()
            if raw:
                text = raw.decode("utf-8", errors="replace").strip()
                break
            if proc.poll() is not None:
                rest = (proc.stdout.read() or b"").decode("utf-8", errors="replace")
                err = (proc.stderr.read() or b"").decode("utf-8", errors="replace")
                text = f"exited:{proc.returncode}:{rest}:{err[:300]}"
                break
            time.sleep(0.02)
        row = {"startup": text, "child_popen_pid": proc.pid}
        parts = text.split(":")
        if len(parts) >= 4 and parts[0] == "READY":
            hwnd = int(parts[1])
            self_find = int(parts[2])
            row["reported_hwnd"] = hwnd
            row["self_find"] = self_find
            row["inspect"] = inspect_hwnd(hwnd)
            row["enum_by_child_pid"] = enum_top_level_windows(filter_pid=proc.pid)
            row["enum_by_class"] = enum_top_level_windows(class_prefix=f"ZhangdengRealuse05Fixture{label}")
            owner = row["inspect"]["typed_argtypes_owner_pid"]
            row["parent_owner_matches"] = owner == proc.pid
            row["parent_found_hwnd"] = next((w["hwnd"] for w in row["enum_by_class"] if w["pid"] == proc.pid), 0)
            row["self_find_matches"] = self_find == hwnd
            if row["parent_owner_matches"] and row["parent_found_hwnd"]:
                row["status"] = "PASS"
            else:
                row["status"] = "FAIL_ATTRIBUTION"
            close_hwnd(hwnd)
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.terminate()
                proc.wait(timeout=5)
        else:
            row["status"] = "CHILD_START_FAILED"
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
        return row

    report["cases"]["official_realuse05_fixture_A"] = spawn_official_fixture("A")
    report["cases"]["official_realuse05_fixture_B"] = spawn_official_fixture("B")

    # Qt real windows platform in a child process.
    report["cases"]["qt_child_windows_platform"] = observe_child(
        "QT", ["--qt-child", "windows", "TrackX01 Qt 合成窗口 Windows"], True,
        None, "TrackX01 Qt 合成窗口 Windows", True
    )
    # Offscreen contrast only — not a real-desktop acceptance result.
    report["cases"]["qt_child_offscreen_contrast_not_acceptance"] = observe_child(
        "QTOFF", ["--qt-child", "offscreen", "TrackX01 Qt offscreen"], True,
        None, None, False
    )

    # In-process Qt window: launcher PID == window PID (Batch 00 official pattern).
    qt_inproc = {"note": "same-process Qt window, equivalent process model to official launcher"}
    try:
        os.environ.pop("QT_QPA_PLATFORM", None)
        from PySide6.QtWidgets import QApplication, QWidget, QLabel
        app = QApplication.instance() or QApplication(["track-x01-hwnd-inproc"])
        win = QWidget()
        win.setWindowTitle("TrackX01 Qt 同进程合成窗口")
        win.resize(500, 320)
        QLabel("in-process", win)
        win.show()
        app.processEvents()
        time.sleep(0.2)
        app.processEvents()
        hwnd = int(win.winId())
        qt_inproc.update({
            "qt_platform": app.platformName(),
            "visible": bool(win.isVisible()),
            "hwnd": hwnd,
            "pid": os.getpid(),
            "inspect": inspect_hwnd(hwnd),
            "enum_by_this_pid": enum_top_level_windows(filter_pid=os.getpid()),
            "enum_by_title": enum_top_level_windows(title_contains=("TrackX01 Qt 同进程合成窗口",)),
        })
        owner = qt_inproc["inspect"]["typed_argtypes_owner_pid"]
        found = any(w["hwnd"] == hwnd for w in qt_inproc["enum_by_this_pid"])
        qt_inproc["attribution_pass"] = owner == os.getpid() and found
        qt_inproc["bare_pid_matches_typed"] = (
            qt_inproc["inspect"]["bare_windll_owner_pid"] == qt_inproc["inspect"]["typed_argtypes_owner_pid"]
        )
        qt_inproc["operations"] = try_minimize_restore_foreground(hwnd, os.getpid())
        win.close()
        app.processEvents()
        qt_inproc["status"] = "PASS" if qt_inproc["attribution_pass"] else "FAIL_ATTRIBUTION"
    except Exception as exc:  # noqa: BLE001
        qt_inproc["status"] = "ERROR"
        qt_inproc["error"] = f"{type(exc).__name__}: {exc}"
    report["cases"]["qt_inprocess_windows_platform"] = qt_inproc

    # Summaries
    def _stat(case: dict) -> str:
        return str(case.get("status") or case.get("attribution") or "UNKNOWN")

    report["summary"] = {
        "host_is_winsta0_default": (
            report["host"].get("window_station") == "WinSta0" and report["host"].get("desktop") == "Default"
        ),
        "official_fixture_A": report["cases"]["official_realuse05_fixture_A"].get("status"),
        "official_fixture_B": report["cases"]["official_realuse05_fixture_B"].get("status"),
        "native_create_no_window_A_attr": report["cases"]["native_A_create_no_window"].get("attribution"),
        "distinguish_two_instances": report["cases"]["distinguish_two_same_app_instances"].get("status"),
        "qt_child": report["cases"]["qt_child_windows_platform"].get("attribution"),
        "qt_inprocess": report["cases"]["qt_inprocess_windows_platform"].get("status"),
        "qt_offscreen_is_not_acceptance": True,
        "preexisting_zhangdeng_window_count": len(report["preexisting_zhangdeng_windows"]),
    }
    report["finished_at"] = now_text()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"wrote": str(out_path), "summary": report["summary"]}, ensure_ascii=False, indent=2))
    return 0


def main() -> int:
    if len(sys.argv) >= 3 and sys.argv[1] == "--native-child":
        return native_child_main(sys.argv[2])
    if len(sys.argv) >= 4 and sys.argv[1] == "--qt-child":
        return qt_child_main(sys.argv[2], sys.argv[3])
    out = Path(r"D:\codex\zhangdeng-track-x01\v2\construction\track-x01-evidence\hwnd_cross_process_diag.json")
    if len(sys.argv) >= 3 and sys.argv[1] == "--out":
        out = Path(sys.argv[2])
    return parent_main(out)


if __name__ == "__main__":
    raise SystemExit(main())
