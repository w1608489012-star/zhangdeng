# Track X FIX01 acceptance-tool copy. Enumerates official GUI windows by the
# launcher process tree and window identity, not by Popen.pid alone.
# Writes only under the Track X evidence directory. Does not modify Batch 00
# business source, the Batch 00 git repo, WSL main, or handoff evidence.
from __future__ import annotations

import ctypes
import json
import os
import struct
import subprocess
import time
from ctypes import wintypes
from datetime import datetime, timedelta, timezone
from pathlib import Path

USER32 = ctypes.WinDLL("user32", use_last_error=True)
KERNEL32 = ctypes.WinDLL("kernel32", use_last_error=True)
GDI32 = ctypes.WinDLL("gdi32", use_last_error=True)
USER32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
USER32.GetWindowThreadProcessId.restype = wintypes.DWORD
PW_RENDERFULLCONTENT = 2
WM_CLOSE = 0x0010
SW_RESTORE = 9
VK_TAB, VK_DOWN, WM_KEYDOWN, WM_KEYUP = 0x09, 0x28, 0x0100, 0x0101
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
SW = timezone(timedelta(hours=8))


class RECT(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long), ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD), ("biWidth", ctypes.c_long), ("biHeight", ctypes.c_long),
        ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", ctypes.c_long), ("biYPelsPerMeter", ctypes.c_long),
        ("biClrUsed", wintypes.DWORD), ("biClrImportant", wintypes.DWORD),
    ]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", wintypes.DWORD * 3)]


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD),
        ("th32ProcessID", wintypes.DWORD), ("th32DefaultHeapID", ctypes.c_size_t),
        ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
        ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", ctypes.c_long),
        ("dwFlags", wintypes.DWORD), ("szExeFile", wintypes.WCHAR * 260),
    ]


class FILETIME(ctypes.Structure):
    _fields_ = [("dwLowDateTime", wintypes.DWORD), ("dwHighDateTime", wintypes.DWORD)]


WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)


def now() -> str:
    return datetime.now(SW).strftime("%Y-%m-%d %H:%M:%S %z") + " Asia/Shanghai (UTC+8)"


def title_of(hwnd) -> str:
    n = USER32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(n + 2)
    USER32.GetWindowTextW(hwnd, buf, n + 2)
    return buf.value


def class_of(hwnd) -> str:
    buf = ctypes.create_unicode_buffer(512)
    USER32.GetClassNameW(hwnd, buf, 512)
    return buf.value


def pid_of(hwnd) -> int:
    pid = wintypes.DWORD()
    USER32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return int(pid.value)


def process_identity(pid: int):
    handle = KERNEL32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return None
    try:
        size = wintypes.DWORD(32768)
        buf = ctypes.create_unicode_buffer(size.value)
        if not KERNEL32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
            return None
        created, exited, ktime, utime = (FILETIME() for _ in range(4))
        if not KERNEL32.GetProcessTimes(
            handle, ctypes.byref(created), ctypes.byref(exited), ctypes.byref(ktime), ctypes.byref(utime),
        ):
            return None
        stamp = (int(created.dwHighDateTime) << 32) | int(created.dwLowDateTime)
        return buf.value, stamp
    finally:
        KERNEL32.CloseHandle(handle)


def descendant_pids(root_pid: int) -> dict[int, int]:
    """Return {pid: parent} for root_pid and all current descendants."""
    snapshot_fn = KERNEL32.CreateToolhelp32Snapshot
    snapshot_fn.argtypes = [wintypes.DWORD, wintypes.DWORD]
    snapshot_fn.restype = wintypes.HANDLE
    invalid = ctypes.c_void_p(-1).value
    snapshot = snapshot_fn(0x00000002, 0)
    if not snapshot or ctypes.cast(snapshot, ctypes.c_void_p).value == invalid:
        return {int(root_pid): 0}
    first = KERNEL32.Process32FirstW
    nxt = KERNEL32.Process32NextW
    first.argtypes = nxt.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
    first.restype = nxt.restype = wintypes.BOOL
    parents: dict[int, int] = {}
    try:
        entry = PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(entry)
        ok = bool(first(snapshot, ctypes.byref(entry)))
        while ok:
            parents[int(entry.th32ProcessID)] = int(entry.th32ParentProcessID)
            ok = bool(nxt(snapshot, ctypes.byref(entry)))
    finally:
        KERNEL32.CloseHandle(snapshot)
    tree = {int(root_pid): int(parents.get(int(root_pid), 0))}
    changed = True
    while changed:
        changed = False
        for pid, parent in parents.items():
            if pid not in tree and parent in tree:
                tree[pid] = parent
                changed = True
    return tree


def list_windows_in_tree(tree_pids: set[int]) -> list[dict]:
    found: list[dict] = []

    @WNDENUMPROC
    def cb(hwnd, _lp):
        owner = pid_of(hwnd)
        if owner not in tree_pids:
            return True
        if not USER32.IsWindow(hwnd) or not USER32.IsWindowVisible(hwnd):
            return True
        if USER32.GetWindow(hwnd, 4):
            return True
        rc = RECT()
        USER32.GetWindowRect(hwnd, ctypes.byref(rc))
        ident = process_identity(owner)
        found.append({
            "hwnd": int(hwnd),
            "visible": True,
            "title": title_of(hwnd),
            "class_name": class_of(hwnd),
            "w": rc.right - rc.left,
            "h": rc.bottom - rc.top,
            "rect": [rc.left, rc.top, rc.right, rc.bottom],
            "owner_pid": owner,
            "owner_image": ident[0] if ident else None,
            "owner_created": ident[1] if ident else None,
            "in_launcher_tree": True,
        })
        return True

    USER32.EnumWindows(cb, 0)
    return found


def is_official_target(row: dict) -> bool:
    title = str(row.get("title") or "")
    return bool(
        row.get("visible")
        and int(row.get("w") or 0) >= 800
        and ("掌灯" in title or "UI施工" in title or int(row.get("h") or 0) >= 600)
    )


def capture_printwindow(hwnd, path: Path) -> dict:
    rc = RECT()
    USER32.GetWindowRect(hwnd, ctypes.byref(rc))
    w, h = rc.right - rc.left, rc.bottom - rc.top
    if w <= 1 or h <= 1:
        return {"ok": False, "error": "empty rect", "method": "printwindow"}
    hdc = USER32.GetWindowDC(hwnd)
    mem = GDI32.CreateCompatibleDC(hdc)
    bmp = GDI32.CreateCompatibleBitmap(hdc, w, h)
    old = GDI32.SelectObject(mem, bmp)
    ok = bool(USER32.PrintWindow(hwnd, mem, PW_RENDERFULLCONTENT)) or bool(USER32.PrintWindow(hwnd, mem, 0))
    bmi = BITMAPINFO()
    bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    bmi.bmiHeader.biWidth = w
    bmi.bmiHeader.biHeight = -h
    bmi.bmiHeader.biPlanes = 1
    bmi.bmiHeader.biBitCount = 32
    bmi.bmiHeader.biCompression = 0
    buf = (ctypes.c_ubyte * (w * h * 4))()
    GDI32.GetDIBits(mem, bmp, 0, h, ctypes.byref(buf), ctypes.byref(bmi), 0)
    raw = bytes(buf)
    nz = sum(1 for i in range(0, len(raw), 16) if raw[i] > 8 or raw[i + 1] > 8 or raw[i + 2] > 8)
    samples = max(1, len(raw) // 16)
    header = struct.pack("<2sIHHI", b"BM", 14 + 40 + len(raw), 0, 0, 14 + 40)
    dib = struct.pack("<IiiHHIIiiII", 40, w, -h, 1, 32, 0, len(raw), 0, 0, 0, 0)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(header + dib + raw)
    GDI32.SelectObject(mem, old)
    GDI32.DeleteObject(bmp)
    GDI32.DeleteDC(mem)
    USER32.ReleaseDC(hwnd, hdc)
    return {
        "ok": bool(ok),
        "method": "printwindow",
        "path": str(path),
        "bytes": path.stat().st_size,
        "width": w,
        "height": h,
        "rect": [rc.left, rc.top, rc.right, rc.bottom],
        "likely_blank": nz < max(8, samples // 200),
        "nonzero_samples": nz,
        "scope": "target_window_only",
    }


def click_client(hwnd, x, y) -> dict:
    pt = POINT(x, y)
    USER32.ClientToScreen(hwnd, ctypes.byref(pt))
    USER32.SetCursorPos(pt.x, pt.y)
    time.sleep(0.08)
    USER32.mouse_event(0x0002, 0, 0, 0, 0)
    time.sleep(0.04)
    USER32.mouse_event(0x0004, 0, 0, 0, 0)
    return {"client": [x, y], "screen": [pt.x, pt.y]}


def send_key(hwnd, vk) -> None:
    USER32.PostMessageW(hwnd, WM_KEYDOWN, vk, 0)
    time.sleep(0.04)
    USER32.PostMessageW(hwnd, WM_KEYUP, vk, 0)


def main() -> int:
    ev = Path(r"D:\codex\zhangdeng-track-x01\v2\construction\track-x01-evidence\batch00-capture-fix")
    ev.mkdir(parents=True, exist_ok=True)
    shots = ev / "screenshots"
    official = Path(
        r"C:\Users\16084\AppData\Local\final-batch00-official-gui"
        r"\v2\verification\final-batch00\launch_real_windows_gui.py"
    )
    python = Path(r"D:\codex\skill-core01-validation01-env01\venv\Scripts\python.exe")
    work = ev / "launch-cwd"
    work.mkdir(parents=True, exist_ok=True)
    report = {
        "started_at": now(),
        "official_launcher": str(official),
        "tool": "drive_official_wsl_gui_pidtree.py",
        "note": "Acceptance-tool verification only; not a full REM-011/012 pass of a future FIX01 bundle.",
        "window_opened": False,
        "operated": False,
        "screenshots": [],
        "status": "ERROR",
    }
    env = {k: v for k, v in os.environ.items() if k not in ("QT_QPA_PLATFORM", "QT_QUICK_BACKEND")}
    stdout_path = ev / "official-launcher-stdout.txt"
    stderr_path = ev / "official-launcher-stderr.txt"
    proc = subprocess.Popen(
        [str(python), str(official)],
        cwd=str(work),
        env=env,
        stdout=open(stdout_path, "w", encoding="utf-8"),
        stderr=open(stderr_path, "w", encoding="utf-8"),
    )
    report["popen_pid"] = proc.pid
    popen_ident = process_identity(proc.pid)
    report["popen_image"] = popen_ident[0] if popen_ident else None
    win = None
    last = []
    tree = {proc.pid: 0}
    deadline = time.time() + 60
    try:
        while time.time() < deadline:
            if proc.poll() is not None:
                break
            tree = descendant_pids(proc.pid)
            last = list_windows_in_tree(set(tree))
            for row in last:
                if is_official_target(row):
                    win = row
                    break
            if win:
                break
            time.sleep(0.4)
        report["process_tree"] = {
            "pids": tree,
            "popen_pid": proc.pid,
            "window_owner_pid": None if not win else win.get("owner_pid"),
            "owner_is_popen": bool(win and win.get("owner_pid") == proc.pid),
            "owner_is_descendant": bool(win and win.get("owner_pid") in tree and win.get("owner_pid") != proc.pid),
        }
        report["windows_seen"] = last
        if not win:
            report["status"] = "BLOCKED"
            report["error"] = "official launcher did not present a visible target window within 60s"
            report["launcher_exit"] = proc.poll()
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    proc.kill()
            report["stdout_tail"] = stdout_path.read_text(encoding="utf-8", errors="replace")[-4000:]
            report["stderr_tail"] = stderr_path.read_text(encoding="utf-8", errors="replace")[-8000:]
            report["finished_at"] = now()
            (ev / "official-gui-pidtree-verify.json").write_text(
                json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8",
            )
            print(json.dumps({k: report.get(k) for k in ("status", "error", "launcher_exit", "process_tree")}, ensure_ascii=False))
            return 2
        hwnd = win["hwnd"]
        # Re-verify identity immediately before capture/click.
        live_pid = pid_of(hwnd)
        live_ident = process_identity(live_pid)
        tree = descendant_pids(proc.pid)
        if live_pid not in tree or not USER32.IsWindow(hwnd) or not is_official_target({**win, "owner_pid": live_pid, "title": title_of(hwnd), "w": win["w"], "h": win["h"], "visible": bool(USER32.IsWindowVisible(hwnd))}):
            report["status"] = "BLOCKED"
            report["error"] = "window identity or process-tree membership failed re-validation"
            report["finished_at"] = now()
            (ev / "official-gui-pidtree-verify.json").write_text(
                json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8",
            )
            return 2
        win["owner_pid"] = live_pid
        if live_ident:
            win["owner_image"] = live_ident[0]
            win["owner_created"] = live_ident[1]
        win["title"] = title_of(hwnd)
        report["window_opened"] = True
        report["window"] = win
        report["process_tree"]["window_owner_pid"] = live_pid
        report["process_tree"]["owner_is_popen"] = live_pid == proc.pid
        report["process_tree"]["owner_is_descendant"] = live_pid in tree and live_pid != proc.pid
        USER32.ShowWindow(hwnd, SW_RESTORE)
        USER32.SetForegroundWindow(hwnd)
        time.sleep(1.0)
        report["screenshots"].append(capture_printwindow(hwnd, shots / "01-official-open-printwindow.bmp"))
        USER32.SetForegroundWindow(hwnd)
        clicks = [click_client(hwnd, 80, y) for y in (140, 200, 260, 320)]
        send_key(hwnd, VK_TAB)
        time.sleep(0.12)
        send_key(hwnd, VK_DOWN)
        time.sleep(0.12)
        send_key(hwnd, VK_DOWN)
        time.sleep(0.6)
        report["operated"] = True
        report["clicks"] = clicks
        report["screenshots"].append(capture_printwindow(hwnd, shots / "02-official-after-operate-printwindow.bmp"))
        USER32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
        try:
            proc.wait(timeout=30)
        except subprocess.TimeoutExpired:
            report["close_timeout"] = True
            proc.terminate()
            try:
                proc.wait(timeout=8)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5)
        report["launcher_exit"] = proc.returncode
        opened_ok = any(s.get("ok") and not s.get("likely_blank") for s in report["screenshots"])
        report["nonblank_screenshot"] = opened_ok
        report["status"] = "PASS" if (report["window_opened"] and report["operated"] and opened_ok) else "PARTIAL"
        report["finished_at"] = now()
        (ev / "official-gui-pidtree-verify.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8",
        )
        print(json.dumps({
            k: report.get(k)
            for k in ("status", "window_opened", "operated", "nonblank_screenshot", "window", "process_tree", "launcher_exit")
        }, ensure_ascii=False, indent=2))
        return 0 if report["status"] == "PASS" else 3
    finally:
        if proc.poll() is None:
            try:
                proc.terminate()
                proc.wait(timeout=5)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass


if __name__ == "__main__":
    raise SystemExit(main())
