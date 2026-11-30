"""Limited native launch/close retests. Tracks launcher vs child exit codes. No UI clicking."""
from __future__ import annotations

import ctypes
from ctypes import wintypes
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time

WORKTREE = Path(r"D:\codex\zhangdeng-final-batch03")
PYTHON = Path(r"D:\codex\skill-core01-validation01-env01\venv\Scripts\python.exe")
WRAPPER = Path(r"C:\Users\16084\agent-tools\batch05-followup\instrumented_main.py")
BASE = Path(r"C:\Users\16084\agent-tools\batch05-followup")
REAL_LOCALAPPDATA = Path(os.environ.get("LOCALAPPDATA", r"C:\Users\16084\AppData\Local"))

kernel32 = ctypes.windll.kernel32
user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32

TH32CS_SNAPPROCESS = 0x2
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
STILL_ACTIVE = 259
WM_CLOSE = 0x0010
PW_RENDERFULLCONTENT = 0x00000002
SRCCOPY = 0x00CC0020


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("cntUsage", wintypes.DWORD),
        ("th32ProcessID", wintypes.DWORD),
        ("th32DefaultHeapID", ctypes.POINTER(ctypes.c_ulong)),
        ("th32ModuleID", wintypes.DWORD),
        ("cntThreads", wintypes.DWORD),
        ("th32ParentProcessID", wintypes.DWORD),
        ("pcPriClassBase", ctypes.c_long),
        ("dwFlags", wintypes.DWORD),
        ("szExeFile", wintypes.WCHAR * 260),
    ]


class RECT(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", ctypes.c_long),
        ("biHeight", ctypes.c_long),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", ctypes.c_long),
        ("biYPelsPerMeter", ctypes.c_long),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", wintypes.DWORD * 3)]


def session_id(pid):
    sid = wintypes.DWORD()
    if kernel32.ProcessIdToSessionId(pid, ctypes.byref(sid)):
        return int(sid.value)
    return None


def exit_code(pid):
    if not pid:
        return None
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return None
    try:
        code = wintypes.DWORD()
        if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
            return None
        return int(code.value)
    finally:
        kernel32.CloseHandle(handle)


def fmt_code(code):
    if code is None:
        return "unknown"
    if code == STILL_ACTIVE:
        return "STILL_ACTIVE"
    if code >= 0xC0000000:
        return f"{code} (0x{code:08X})"
    return str(code)


def snapshot_processes():
    snap = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if snap in (-1, ctypes.c_void_p(-1).value):
        return []
    rows = []
    try:
        entry = PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
        if not kernel32.Process32FirstW(snap, ctypes.byref(entry)):
            return []
        while True:
            rows.append({
                "pid": int(entry.th32ProcessID),
                "ppid": int(entry.th32ParentProcessID),
                "name": entry.szExeFile,
                "threads": int(entry.cntThreads),
            })
            if not kernel32.Process32NextW(snap, ctypes.byref(entry)):
                break
        return rows
    finally:
        kernel32.CloseHandle(snap)


def descendants(root_pid, rows):
    by_parent = {}
    for row in rows:
        by_parent.setdefault(row["ppid"], []).append(row)
    out = []
    queue = [root_pid]
    seen = set()
    while queue:
        pid = queue.pop(0)
        if pid in seen:
            continue
        seen.add(pid)
        for child in by_parent.get(pid, []):
            out.append(child)
            queue.append(child["pid"])
    return out


EnumWindows = user32.EnumWindows
EnumWindowsProc = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
GetWindowTextW = user32.GetWindowTextW
GetWindowTextLengthW = user32.GetWindowTextLengthW
GetClassNameW = user32.GetClassNameW
IsWindowVisible = user32.IsWindowVisible
GetWindowRect = user32.GetWindowRect
GetWindowThreadProcessId = user32.GetWindowThreadProcessId
IsIconic = user32.IsIconic
PostMessageW = user32.PostMessageW
PrintWindow = user32.PrintWindow
GetDC = user32.GetDC
ReleaseDC = user32.ReleaseDC
CreateCompatibleDC = gdi32.CreateCompatibleDC
CreateCompatibleBitmap = gdi32.CreateCompatibleBitmap
SelectObject = gdi32.SelectObject
DeleteObject = gdi32.DeleteObject
DeleteDC = gdi32.DeleteDC
GetDIBits = gdi32.GetDIBits
BitBlt = gdi32.BitBlt


def enumerate_windows(pid_set):
    results = []

    def callback(hwnd, _lparam):
        proc_id = wintypes.DWORD()
        GetWindowThreadProcessId(hwnd, ctypes.byref(proc_id))
        pid = int(proc_id.value)
        length = GetWindowTextLengthW(hwnd)
        buf = ctypes.create_unicode_buffer(length + 2)
        GetWindowTextW(hwnd, buf, length + 2)
        cls = ctypes.create_unicode_buffer(256)
        GetClassNameW(hwnd, cls, 256)
        title = buf.value
        klass = cls.value
        if pid not in pid_set and "掌灯" not in title and "Qt683" not in klass:
            return True
        rect = RECT()
        GetWindowRect(hwnd, ctypes.byref(rect))
        results.append({
            "hwnd": int(hwnd),
            "pid": pid,
            "title": title,
            "class": klass,
            "visible": bool(IsWindowVisible(hwnd)),
            "iconic": bool(IsIconic(hwnd)),
            "rect": [rect.left, rect.top, rect.right, rect.bottom],
            "width": rect.right - rect.left,
            "height": rect.bottom - rect.top,
        })
        return True

    EnumWindows(EnumWindowsProc(callback), 0)
    return results


def capture_hwnd_bmp(hwnd, dest):
    rect = RECT()
    if not GetWindowRect(hwnd, ctypes.byref(rect)):
        return {"ok": False, "error": "GetWindowRect failed"}
    width = rect.right - rect.left
    height = rect.bottom - rect.top
    if width <= 0 or height <= 0:
        return {"ok": False, "error": f"invalid size {width}x{height}"}
    hdc = GetDC(hwnd)
    if not hdc:
        hdc = user32.GetWindowDC(hwnd)
    if not hdc:
        return {"ok": False, "error": "GetDC failed"}
    memdc = CreateCompatibleDC(hdc)
    hbmp = CreateCompatibleBitmap(hdc, width, height)
    old = SelectObject(memdc, hbmp)
    ok = bool(PrintWindow(hwnd, memdc, PW_RENDERFULLCONTENT))
    method = "PrintWindow(PW_RENDERFULLCONTENT)"
    if not ok:
        ok = bool(PrintWindow(hwnd, memdc, 0))
        method = "PrintWindow(0)"
    if not ok:
        ok = bool(BitBlt(memdc, 0, 0, width, height, hdc, 0, 0, SRCCOPY))
        method = "BitBlt"
    info = BITMAPINFO()
    info.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    info.bmiHeader.biWidth = width
    info.bmiHeader.biHeight = -height
    info.bmiHeader.biPlanes = 1
    info.bmiHeader.biBitCount = 24
    info.bmiHeader.biCompression = 0
    row = (width * 3 + 3) & ~3
    buf = (ctypes.c_ubyte * (row * height))()
    got = GetDIBits(memdc, hbmp, 0, height, ctypes.byref(buf), ctypes.byref(info), 0)
    SelectObject(memdc, old)
    DeleteObject(hbmp)
    DeleteDC(memdc)
    ReleaseDC(hwnd, hdc)
    if not ok or not got:
        return {"ok": False, "error": "capture failed", "method": method, "got": int(got or 0)}
    pixel_size = row * height
    header = bytearray(54)
    header[0:2] = b"BM"
    size = 54 + pixel_size
    header[2:6] = size.to_bytes(4, "little")
    header[10:14] = (54).to_bytes(4, "little")
    header[14:18] = (40).to_bytes(4, "little")
    header[18:22] = int(width).to_bytes(4, "little", signed=True)
    header[22:26] = int(-height).to_bytes(4, "little", signed=True)
    header[26:28] = (1).to_bytes(2, "little")
    header[28:30] = (24).to_bytes(2, "little")
    dest.write_bytes(bytes(header) + bytes(buf))
    digest = hashlib.sha256(dest.read_bytes()).hexdigest()
    return {"ok": True, "method": method, "path": str(dest), "width": width,
            "height": height, "bytes": dest.stat().st_size, "sha256": digest}


def list_tree(path):
    if not path.exists():
        return []
    out = []
    for p in sorted(path.rglob("*")):
        item = {"path": str(p.relative_to(path)), "is_dir": p.is_dir()}
        if p.is_file():
            item["size"] = p.stat().st_size
        out.append(item)
    return out


def one_run(run_id):
    stamp = time.strftime("%Y%m%dT%H%M%S")
    run_root = BASE / ("runtime-run%d-%s" % (run_id, stamp))
    local = run_root / "localappdata"
    temp = run_root / "temp"
    logs = run_root / "sanitized-diag-logs"
    shots = run_root / "screenshots"
    for d in (local, temp, logs, shots):
        d.mkdir(parents=True)
    if local.is_relative_to(Path(r"D:\codex")) or local.is_relative_to(REAL_LOCALAPPDATA):
        raise SystemExit("bad isolation path")
    stdout_log = logs / ("run%d.stdout.txt" % run_id)
    stderr_log = logs / ("run%d.stderr.txt" % run_id)
    trace_log = logs / ("run%d.trace.txt" % run_id)
    env = os.environ.copy()
    for key in ("QT_QPA_PLATFORM", "QT_QUICK_BACKEND", "PYTHONUTF8"):
        env.pop(key, None)
    env["LOCALAPPDATA"] = str(local)
    env["TEMP"] = str(temp)
    env["TMP"] = str(temp)
    env["TMPDIR"] = str(temp)
    env["PYTHONUNBUFFERED"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    env["DIAG_TRACE_LOG"] = str(trace_log)
    record = {
        "run_id": run_id,
        "started_local": time.strftime("%Y-%m-%d %H:%M:%S"),
        "python": str(PYTHON),
        "wrapper": str(WRAPPER),
        "cwd": str(WORKTREE),
        "app_entry": "v2/app/main.py --dev-isolated-db --dev-window-size 900x650",
        "localappdata": str(local),
        "temp": str(temp),
        "supervisor_pid": os.getpid(),
        "supervisor_session": session_id(os.getpid()),
        "snapshots": [],
    }
    stdout_f = stdout_log.open("w", encoding="utf-8", newline="\n")
    stderr_f = stderr_log.open("w", encoding="utf-8", newline="\n")
    proc = subprocess.Popen(
        [str(PYTHON), "-u", str(WRAPPER)],
        cwd=str(WORKTREE), env=env,
        stdout=stdout_f, stderr=stderr_f, stdin=subprocess.DEVNULL,
    )
    launcher_pid = proc.pid
    record["launcher_pid"] = launcher_pid
    record["launcher_session"] = session_id(launcher_pid)
    print("RUN%d launch launcher=%s" % (run_id, launcher_pid), flush=True)
    start = time.time()
    child_pid = None
    first_visible = None
    hang_timeout = 40.0
    settle = 6.0
    try:
        while True:
            elapsed = time.time() - start
            rows = snapshot_processes()
            kids = descendants(launcher_pid, rows)
            pids = {launcher_pid}
            for c in kids:
                pids.add(c["pid"])
            if child_pid is None:
                py_kids = [c for c in kids if c["name"].lower() == "python.exe"]
                if py_kids:
                    child_pid = py_kids[0]["pid"]
                    record["child_pid"] = child_pid
                    record["child_session"] = session_id(child_pid)
                    record["child_discovered_s"] = round(elapsed, 3)
            windows = enumerate_windows(pids)
            snap = {
                "elapsed_s": round(elapsed, 3),
                "launcher_code": fmt_code(exit_code(launcher_pid)),
                "child_code": fmt_code(exit_code(child_pid) if child_pid else None),
                "children": kids,
                "windows": windows,
            }
            record["snapshots"].append(snap)
            print("RUN%d t=%.1fs launcher=%s child=%s:%s windows=%s" % (
                run_id, elapsed, fmt_code(exit_code(launcher_pid)),
                child_pid, fmt_code(exit_code(child_pid) if child_pid else None),
                len(windows)), flush=True)
            for w in windows:
                if w.get("title") or "Qt" in (w.get("class") or ""):
                    print("  win", w, flush=True)
            targets = [w for w in windows if w.get("visible") and "掌灯" in (w.get("title") or "")]
            if targets and first_visible is None:
                first_visible = elapsed
                record["first_visible_elapsed_s"] = round(elapsed, 3)
                record["first_visible_window"] = targets[0]
                shot = shots / ("run%d-zhangdeng.bmp" % run_id)
                try:
                    cap = capture_hwnd_bmp(targets[0]["hwnd"], shot)
                except Exception as exc:
                    cap = {"ok": False, "error": "%s: %s" % (type(exc).__name__, exc)}
                record["screenshot"] = cap
                print("  screenshot", cap, flush=True)
            if first_visible is not None and elapsed - first_visible >= settle:
                record["stop_reason"] = "visible-window-settled-normal-close"
                break
            launcher_now = exit_code(launcher_pid)
            child_now = exit_code(child_pid) if child_pid else None
            if launcher_now not in (None, STILL_ACTIVE) and (child_pid is None or child_now not in (None, STILL_ACTIVE)):
                record["stop_reason"] = "processes-exited-before-close"
                break
            if elapsed >= hang_timeout:
                record["stop_reason"] = "timeout"
                break
            time.sleep(1.0)
    finally:
        record["temp_before_close"] = list_tree(temp)
        pids = {launcher_pid}
        if child_pid:
            pids.add(child_pid)
        windows = enumerate_windows(pids)
        closed = False
        for w in windows:
            if w.get("visible") and "掌灯" in (w.get("title") or ""):
                PostMessageW(w["hwnd"], WM_CLOSE, 0, 0)
                closed = True
                record["posted_wm_close_hwnd"] = w["hwnd"]
                record["posted_wm_close_at"] = time.strftime("%H:%M:%S")
        record["wm_close_posted"] = closed
        deadline = time.time() + 20
        while time.time() < deadline:
            lcode = exit_code(launcher_pid)
            ccode = exit_code(child_pid) if child_pid else None
            if lcode not in (None, STILL_ACTIVE) and (child_pid is None or ccode not in (None, STILL_ACTIVE)):
                break
            time.sleep(0.2)
        try:
            proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            record["popen_still_running_after_wait"] = True
        record["elapsed_s"] = round(time.time() - start, 3)
        record["launcher_exit_code"] = exit_code(launcher_pid)
        record["launcher_exit_code_fmt"] = fmt_code(record["launcher_exit_code"])
        record["child_exit_code"] = exit_code(child_pid) if child_pid else None
        record["child_exit_code_fmt"] = fmt_code(record["child_exit_code"])
        record["popen_returncode"] = proc.returncode
        record["popen_returncode_fmt"] = fmt_code(proc.returncode if proc.returncode is not None else None)
        stdout_f.flush()
        stderr_f.flush()
        stdout_f.close()
        stderr_f.close()
        time.sleep(0.5)
        record["temp_after_close"] = list_tree(temp)
        leftover = list(temp.iterdir()) if temp.exists() else []
        record["isolated_temp_released"] = temp.exists() and not any(
            p.is_dir() and p.name.startswith("zhangdeng-v2-workspace-core01-") for p in leftover
        )
        record["localappdata_after_close"] = list_tree(local)
        record["stdout_text"] = stdout_log.read_text(encoding="utf-8", errors="replace")[-20000:]
        record["stderr_text"] = stderr_log.read_text(encoding="utf-8", errors="replace")[-20000:]
        record["trace_text"] = trace_log.read_text(encoding="utf-8", errors="replace")[-20000:] if trace_log.exists() else ""
        blob = record["stdout_text"] + "\n" + record["stderr_text"] + "\n" + record["trace_text"]
        record["homepage_qml_68_typeerror_seen"] = ("HomePage.qml:68" in blob and "TypeError" in blob)
        record["qml_error_lines"] = [ln for ln in blob.splitlines() if "HomePage.qml" in ln or "TypeError" in ln][:40]
        json_path = logs / ("run%d.json" % run_id)
        json_path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
        record["_json_path"] = str(json_path)
        print("RUN%d done reason=%s launcher=%s child=%s released=%s typeerror=%s" % (
            run_id, record.get("stop_reason"), record["launcher_exit_code_fmt"],
            record["child_exit_code_fmt"], record["isolated_temp_released"],
            record["homepage_qml_68_typeerror_seen"]), flush=True)
    return record


def main():
    summary = {"started_local": time.strftime("%Y-%m-%d %H:%M:%S"), "runs": []}
    for i in (1, 2, 3):
        rec = one_run(i)
        slim = {k: rec[k] for k in rec if k not in {"snapshots", "stdout_text", "stderr_text", "trace_text"}}
        slim["snapshot_count"] = len(rec.get("snapshots", []))
        summary["runs"].append(slim)
        time.sleep(1.0)
    out = BASE / "followup-summary.json"
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print("SUMMARY", out, flush=True)
    print(json.dumps({
        "runs": [
            {
                "run_id": r["run_id"],
                "launcher_pid": r.get("launcher_pid"),
                "child_pid": r.get("child_pid"),
                "first_visible": r.get("first_visible_window"),
                "stop_reason": r.get("stop_reason"),
                "launcher_exit": r.get("launcher_exit_code_fmt"),
                "child_exit": r.get("child_exit_code_fmt"),
                "popen": r.get("popen_returncode_fmt"),
                "released": r.get("isolated_temp_released"),
                "typeerror": r.get("homepage_qml_68_typeerror_seen"),
                "screenshot_ok": (r.get("screenshot") or {}).get("ok"),
            }
            for r in summary["runs"]
        ]
    }, ensure_ascii=False, indent=2), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
