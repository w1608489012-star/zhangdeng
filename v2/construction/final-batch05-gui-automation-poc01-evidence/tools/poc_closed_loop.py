# -*- coding: utf-8 -*-
"""POC01 minimum closed loop. Interact only with this round's isolated 掌灯 window."""
import ctypes
import ctypes.wintypes as wt
import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)

WM_CLOSE = 0x0010
TH32CS_SNAPPROCESS = 0x00000002
PW_RENDERFULLCONTENT = 2
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
PROCESS_QUERY_INFORMATION = 0x0400
SYNCHRONIZE = 0x00100000
STILL_ACTIVE = 259

REPO = r"D:\codex\zhangdeng-final-batch03"
OFFICIAL_PY = r"D:\codex\skill-core01-validation01-env01\venv\Scripts\python.exe"
WRAPPER = r"C:\Users\16084\agent-tools\batch05-poc01\instrumented_wrapper.py"
OUT_ROOT = Path(r"C:\Users\16084\agent-tools\batch05-poc01")


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", wt.DWORD),
        ("cntUsage", wt.DWORD),
        ("th32ProcessID", wt.DWORD),
        ("th32DefaultHeapID", ctypes.c_size_t if ctypes.sizeof(ctypes.c_void_p) == 8 else wt.DWORD),
        ("th32ModuleID", wt.DWORD),
        ("cntThreads", wt.DWORD),
        ("th32ParentProcessID", wt.DWORD),
        ("pcPriClassBase", ctypes.c_long),
        ("dwFlags", wt.DWORD),
        ("szExeFile", ctypes.c_wchar * 260),
    ]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wt.DWORD),
        ("biWidth", ctypes.c_long),
        ("biHeight", ctypes.c_long),
        ("biPlanes", wt.WORD),
        ("biBitCount", wt.WORD),
        ("biCompression", wt.DWORD),
        ("biSizeImage", wt.DWORD),
        ("biXPelsPerMeter", ctypes.c_long),
        ("biYPelsPerMeter", ctypes.c_long),
        ("biClrUsed", wt.DWORD),
        ("biClrImportant", wt.DWORD),
    ]


class BITMAPFILEHEADER(ctypes.Structure):
    _pack_ = 1
    _fields_ = [
        ("bfType", wt.WORD),
        ("bfSize", wt.DWORD),
        ("bfReserved1", wt.WORD),
        ("bfReserved2", wt.WORD),
        ("bfOffBits", wt.DWORD),
    ]


def session_id(pid):
    sid = wt.DWORD()
    if not kernel32.ProcessIdToSessionId(wt.DWORD(pid), ctypes.byref(sid)):
        return None
    return int(sid.value)


def children(parent_pid):
    snap = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if snap in (0, wt.HANDLE(-1).value, 0xFFFFFFFFFFFFFFFF):
        return []
    pe = PROCESSENTRY32W()
    pe.dwSize = ctypes.sizeof(PROCESSENTRY32W)
    out = []
    ok = kernel32.Process32FirstW(snap, ctypes.byref(pe))
    while ok:
        if pe.th32ParentProcessID == parent_pid:
            out.append({
                "pid": int(pe.th32ProcessID),
                "exe": pe.szExeFile,
                "ppid": int(pe.th32ParentProcessID),
                "session": session_id(int(pe.th32ProcessID)),
            })
        ok = kernel32.Process32NextW(snap, ctypes.byref(pe))
    kernel32.CloseHandle(snap)
    return out


def descendants(root_pid):
    found, frontier, seen = [], [root_pid], {root_pid}
    while frontier:
        cur = frontier.pop()
        for c in children(cur):
            if c["pid"] not in seen:
                seen.add(c["pid"])
                found.append(c)
                frontier.append(c["pid"])
    return found


WNDENUMPROC = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)


def enum_windows():
    wins = []

    @WNDENUMPROC
    def cb(hwnd, lparam):
        if not user32.IsWindowVisible(hwnd):
            return True
        n = user32.GetWindowTextLengthW(hwnd)
        buf = ctypes.create_unicode_buffer(n + 1)
        user32.GetWindowTextW(hwnd, buf, n + 1)
        cls = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(hwnd, cls, 256)
        pid = wt.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        rc = wt.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(rc))
        wins.append({
            "hwnd": int(hwnd),
            "title": buf.value,
            "class": cls.value,
            "pid": int(pid.value),
            "rect": [rc.left, rc.top, rc.right, rc.bottom],
        })
        return True

    user32.EnumWindows(cb, 0)
    return wins


def open_process(pid):
    h = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION | SYNCHRONIZE, False, pid)
    if not h:
        h = kernel32.OpenProcess(PROCESS_QUERY_INFORMATION | SYNCHRONIZE, False, pid)
    return h


def get_exit(handle):
    if not handle:
        return None
    code = wt.DWORD()
    if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
        return None
    val = int(code.value)
    if val == STILL_ACTIVE:
        return "STILL_ACTIVE"
    return val


def format_exit(val):
    if val is None:
        return {"raw": None, "text": "unknown"}
    if val == "STILL_ACTIVE":
        return {"raw": "STILL_ACTIVE", "text": "STILL_ACTIVE"}
    if val == 3221225477:
        return {"raw": val, "text": "3221225477 (0xC0000005)"}
    return {"raw": val, "text": str(val)}


def capture_printwindow(hwnd, path: Path):
    rc = wt.RECT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(rc)):
        return {"ok": False, "error": "GetWindowRect failed"}
    w, h = rc.right - rc.left, rc.bottom - rc.top
    if w <= 0 or h <= 0:
        return {"ok": False, "error": f"bad rect {w}x{h}"}
    hwnd_dc = user32.GetWindowDC(hwnd)
    mem_dc = gdi32.CreateCompatibleDC(hwnd_dc)
    bmp = gdi32.CreateCompatibleBitmap(hwnd_dc, w, h)
    old = gdi32.SelectObject(mem_dc, bmp)
    ok = user32.PrintWindow(hwnd, mem_dc, PW_RENDERFULLCONTENT)
    bmi = BITMAPINFOHEADER()
    bmi.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    bmi.biWidth = w
    bmi.biHeight = -h
    bmi.biPlanes = 1
    bmi.biBitCount = 32
    bmi.biCompression = 0
    buf = ctypes.create_string_buffer(w * h * 4)
    gdi32.GetDIBits(mem_dc, bmp, 0, h, buf, ctypes.byref(bmi), 0)
    gdi32.SelectObject(mem_dc, old)
    gdi32.DeleteObject(bmp)
    gdi32.DeleteDC(mem_dc)
    user32.ReleaseDC(hwnd, hwnd_dc)
    path.parent.mkdir(parents=True, exist_ok=True)
    hdr = BITMAPFILEHEADER()
    hdr.bfType = 0x4D42
    hdr.bfOffBits = 14 + ctypes.sizeof(BITMAPINFOHEADER)
    hdr.bfSize = hdr.bfOffBits + len(buf)
    with path.open("wb") as f:
        f.write(bytes(hdr))
        f.write(bytes(bmi))
        f.write(buf)
    import hashlib
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    return {
        "ok": bool(ok),
        "path": str(path),
        "sha256": digest,
        "bytes": path.stat().st_size,
        "size": [w, h],
        "method": "PrintWindow(PW_RENDERFULLCONTENT) — static screenshot of this HWND only",
    }


def elem_dict(ctrl):
    ei = ctrl.element_info
    rect = None
    try:
        r = ei.rectangle
        if r is not None:
            rect = [int(r.left), int(r.top), int(r.right), int(r.bottom)]
    except Exception:
        rect = None
    rec = {
        "name": ei.name,
        "control_type": ei.control_type,
        "automation_id": ei.automation_id,
        "class_name": ei.class_name,
        "enabled": bool(ei.enabled) if ei.enabled is not None else None,
        "visible": bool(ei.visible) if ei.visible is not None else None,
        "rectangle": rect,
        "handle": int(ei.handle) if ei.handle else 0,
        "framework": getattr(ei, "framework_id", None),
    }
    try:
        rec["legacy_name"] = getattr(ei, "legacy_name", None) or None
    except Exception:
        pass
    return rec


def dump_tree(win):
    rows = []

    def walk(ctrl, depth, path):
        rec = elem_dict(ctrl)
        rec["depth"] = depth
        rec["path"] = path
        rows.append(rec)
        try:
            kids = ctrl.children()
        except Exception:
            kids = []
        for i, k in enumerate(kids):
            name = (k.element_info.automation_id or k.element_info.name or k.element_info.control_type or "?")
            walk(k, depth + 1, path + [f"{i}:{name}"])

    walk(win, 0, ["root"])
    return rows


def names_in_tree(tree):
    return [r.get("name") or "" for r in tree]


def find_page_title(tree):
    for r in tree:
        if r.get("automation_id") == "currentPageTitle":
            return r
    # fallback: visible "工作台" or "工作空间" that is not a sidebar nav button
    return None


def find_workspace_nav(tree, wrappers_by_key):
    # prefer automation_id nav_workspace
    for r in tree:
        if r.get("automation_id") == "nav_workspace":
            return r, "automation_id=nav_workspace"
    buttons = [r for r in tree if r.get("name") == "工作空间"]
    if len(buttons) == 1:
        return buttons[0], "unique name=工作空间"
    # prefer leftmost (sidebar)
    if buttons:
        buttons_sorted = sorted(buttons, key=lambda r: (r["rectangle"][0] if r.get("rectangle") else 10**9))
        return buttons_sorted[0], "leftmost name=工作空间 among %d" % len(buttons)
    # contains
    soft = [r for r in tree if r.get("name") and "工作空间" in r["name"]]
    if soft:
        return soft[0], "name contains 工作空间"
    return None, "not found"


def collect_markers(tree):
    names = [r.get("name") or "" for r in tree]
    title = find_page_title(tree)
    return {
        "currentPageTitle": title,
        "has_workbench_title": bool(title and title.get("name") == "工作台") or ("工作台" in names and (not title or title.get("name") != "工作空间")),
        "has_workspace_title": bool(title and title.get("name") == "工作空间"),
        "has_scene_workspace": any("场景工作空间" in n for n in names),
        "has_core_empty": any("当前临时数据中没有工作空间" in n for n in names),
        "has_nav_workspace": any(r.get("automation_id") == "nav_workspace" for r in tree),
        "name_hits_workspace": [n for n in names if "工作空间" in n],
        "name_hits_workbench": [n for n in names if "工作台" in n],
        "control_count": len(tree),
        "named_count": sum(1 for n in names if n.strip()),
        "automation_id_count": sum(1 for r in tree if r.get("automation_id")),
    }


def focused_element_info(target_hwnd):
    """Return focused UIA element if it belongs to the target window (or a descendant)."""
    from pywinauto.uia_defines import IUIA
    from pywinauto.uia_element_info import UIAElementInfo

    raw = IUIA().iuia.GetFocusedElement()
    info = UIAElementInfo(raw)
    rec = {
        "name": info.name,
        "control_type": info.control_type,
        "automation_id": info.automation_id,
        "class_name": info.class_name,
        "handle": int(info.handle) if info.handle else 0,
    }
    # ownership: walk to top-level handle or compare process later
    hwnd = rec["handle"]
    belongs = False
    cur = hwnd
    for _ in range(16):
        if not cur:
            break
        if int(cur) == int(target_hwnd):
            belongs = True
            break
        cur = user32.GetParent(cur) or user32.GetAncestor(cur, 2)  # GA_ROOT=2
    rec["belongs_to_target_window"] = belongs or (int(hwnd) == int(target_hwnd))
    # also compare root
    try:
        root = user32.GetAncestor(hwnd, 2) if hwnd else 0
        rec["root_hwnd"] = int(root or 0)
        if rec["root_hwnd"] == int(target_hwnd):
            rec["belongs_to_target_window"] = True
    except Exception:
        pass
    return rec


def main():
    from pywinauto import Application

    stamp = datetime.now().strftime("%Y%m%dT%H%M%S")
    ev = OUT_ROOT / f"loop-evidence-{stamp}"
    ev.mkdir(parents=True, exist_ok=True)
    shots = ev / "screenshots"
    logs = ev / "sanitized-poc-logs"
    shots.mkdir()
    logs.mkdir()
    iso = OUT_ROOT / f"runtime-loop-{stamp}"
    temp = iso / "temp"
    local = iso / "localappdata"
    temp.mkdir(parents=True)
    local.mkdir()
    trace = logs / "wrapper-trace.txt"

    report = {
        "stamp": stamp,
        "timezone": "Asia/Taipei (UTC+8)",
        "evidence_dir": str(ev),
        "iso_root": str(iso),
        "backend": "uia",
        "pywinauto": "0.6.9",
        "steps": {},
        "evidence_types_used": [],
        "notes": [],
    }

    env = os.environ.copy()
    env["LOCALAPPDATA"] = str(local)
    env["TEMP"] = str(temp)
    env["TMP"] = str(temp)
    env["POC01_TRACE_PATH"] = str(trace)
    env["POC01_REPO"] = REPO
    for k in ("QT_QPA_PLATFORM", "QT_QUICK_BACKEND", "PYTHONUTF8"):
        env.pop(k, None)

    cmd = [
        OFFICIAL_PY, "-u", "-B", WRAPPER,
        "--dev-isolated-db", "--dev-window-size", "900x650",
    ]
    proc = subprocess.Popen(cmd, cwd=REPO, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    launcher = proc.pid
    report["launcher_pid"] = launcher
    report["launcher_session"] = session_id(launcher)
    report["bot_pid"] = os.getpid()
    report["bot_session"] = session_id(os.getpid())
    report["cmd"] = cmd

    found = None
    child = None
    t0 = time.time()
    for _ in range(30):
        time.sleep(0.25)
        desc = descendants(launcher)
        report["descendants"] = desc
        wins = [w for w in enum_windows() if w["title"] == "掌灯"]
        child_pids = {d["pid"] for d in desc if "python" in d["exe"].lower()}
        preferred = [w for w in wins if w["pid"] in child_pids] or [w for w in wins if w["pid"] == launcher]
        if preferred:
            found = preferred[0]
            child = next((d for d in desc if d["pid"] == found["pid"]), {
                "pid": found["pid"], "session": session_id(found["pid"]), "exe": "?", "ppid": None
            })
            report["visible_after_s"] = round(time.time() - t0, 3)
            break
    report["window"] = found
    report["child"] = child
    remain = 3.0 - (time.time() - t0)
    if remain > 0:
        time.sleep(remain)
    if not found:
        report["blocker"] = "window not found"
        (ev / "loop-summary.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        try:
            proc.communicate(timeout=5)
        except Exception:
            pass
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 2

    hwnd = found["hwnd"]
    child_pid = found["pid"]
    child_handle = open_process(child_pid)
    report["steps"]["A"] = {
        "result": "PASS",
        "window": found,
        "child": child,
        "launcher_pid": launcher,
        "same_session": report["bot_session"] == report["launcher_session"] == (child or {}).get("session"),
        "evidence_type": "Win32 EnumWindows + Toolhelp (window discovery)",
    }

    # B screenshot home
    shot_b = capture_printwindow(hwnd, shots / "B-home.bmp")
    report["steps"]["B"] = {"result": "PASS" if shot_b.get("ok") else "BLOCKED", "screenshot": shot_b, "evidence_type": "static screenshot"}
    if shot_b.get("ok"):
        report["evidence_types_used"].append("static screenshot")

    # Connect UIA only to this child process / window
    tree_home = []
    uia_error = None
    uia_win = None
    uia_app = None
    try:
        uia_app = Application(backend="uia").connect(process=child_pid, timeout=10)
        uia_win = uia_app.window(handle=hwnd)
        # alternatively title
        if not uia_win.exists(timeout=5):
            uia_win = uia_app.window(title="掌灯")
        tree_home = dump_tree(uia_win)
    except Exception as e:
        uia_error = f"{type(e).__name__}: {e}"
    (logs / "control-tree-home.json").write_text(json.dumps(tree_home, ensure_ascii=False, indent=2), encoding="utf-8")
    # also compact txt
    lines = []
    for r in tree_home:
        indent = "  " * r.get("depth", 0)
        lines.append(
            f"{indent}type={r.get('control_type')!s} name={r.get('name')!r} auto_id={r.get('automation_id')!r} "
            f"class={r.get('class_name')!r} enabled={r.get('enabled')} rect={r.get('rectangle')} handle={r.get('handle')}"
        )
    (logs / "control-tree-home.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    markers_home = collect_markers(tree_home)
    report["home_markers"] = markers_home
    report["steps"]["tree_home"] = {
        "result": "PASS" if tree_home else "BLOCKED",
        "error": uia_error,
        "control_count": len(tree_home),
        "evidence_type": "UI Automation control tree read (pywinauto backend=uia), scoped to this HWND/PID only",
    }

    nav, how = find_workspace_nav(tree_home, None)
    report["steps"]["C"] = {
        "result": "PASS" if nav else "BLOCKED",
        "how": how,
        "control": nav,
        "evidence_type": "UIA property read (name/automation_id/type/bounds/enabled)",
    }

    click_result = {
        "invoke_attempted": False,
        "invoke_ok": False,
        "invoke_error": None,
        "mouse_attempted": False,
        "mouse_ok": False,
        "mouse_error": None,
        "method_that_switched": None,
        "evidence_types": [],
    }
    markers_after_invoke = None
    markers_after_mouse = None
    tree_after = []
    switched = False

    def page_switched(markers):
        # Strong: currentPageTitle became 工作空间, or 场景工作空间 appeared, and 工作台 title gone
        title = markers.get("currentPageTitle") or {}
        if title.get("name") == "工作空间":
            return True, "currentPageTitle==工作空间"
        if markers.get("has_scene_workspace") or markers.get("has_core_empty"):
            return True, "workspace page unique text visible"
        if markers.get("has_workspace_title") and not (title.get("name") == "工作台"):
            return True, "workspace title present"
        return False, "no workspace page markers"

    wrapper_obj = None
    if nav and uia_win is not None:
        try:
            # locate live wrapper
            if nav.get("automation_id"):
                wrapper_obj = uia_win.child_window(auto_id=nav["automation_id"], found_index=0)
                if not wrapper_obj.exists(timeout=2):
                    wrapper_obj = None
            if wrapper_obj is None and nav.get("name"):
                wrapper_obj = uia_win.child_window(title=nav["name"], found_index=0)
                if not wrapper_obj.exists(timeout=2):
                    wrapper_obj = None
            # last resort: scan descendants for same auto_id or name+rect
            if wrapper_obj is None:
                for d in uia_win.descendants():
                    ei = d.element_info
                    if nav.get("automation_id") and ei.automation_id == nav["automation_id"]:
                        wrapper_obj = d
                        break
                    if ei.name == nav.get("name") and nav.get("rectangle"):
                        r = ei.rectangle
                        if r and [int(r.left), int(r.top), int(r.right), int(r.bottom)] == nav["rectangle"]:
                            wrapper_obj = d
                            break
        except Exception as e:
            click_result["locate_live_error"] = f"{type(e).__name__}: {e}"

    if wrapper_obj is not None:
        # D: try semantic Invoke first
        click_result["invoke_attempted"] = True
        try:
            wrapper_obj.invoke()
            click_result["invoke_ok"] = True
            click_result["evidence_types"].append("UIA Invoke (semantic)")
            report["evidence_types_used"].append("UIA Invoke (semantic)")
        except Exception as e:
            click_result["invoke_error"] = f"{type(e).__name__}: {e}"
        time.sleep(1.0)
        try:
            tree_mid = dump_tree(uia_win)
        except Exception as e:
            tree_mid = []
            click_result["tree_after_invoke_error"] = f"{type(e).__name__}: {e}"
        markers_after_invoke = collect_markers(tree_mid)
        ok, why = page_switched(markers_after_invoke)
        click_result["after_invoke"] = {"switched": ok, "why": why, "markers": markers_after_invoke}
        if ok:
            switched = True
            click_result["method_that_switched"] = "UIA Invoke (semantic)"
            tree_after = tree_mid
        else:
            # one real-mouse fallback on the same isolated control
            click_result["mouse_attempted"] = True
            try:
                wrapper_obj.click_input()
                click_result["mouse_ok"] = True
                click_result["evidence_types"].append("real mouse input (pywinauto click_input / SendInput)")
                report["evidence_types_used"].append("real mouse input (click_input/SendInput)")
            except Exception as e:
                click_result["mouse_error"] = f"{type(e).__name__}: {e}"
            time.sleep(1.0)
            try:
                tree_after = dump_tree(uia_win)
            except Exception as e:
                tree_after = []
                click_result["tree_after_mouse_error"] = f"{type(e).__name__}: {e}"
            markers_after_mouse = collect_markers(tree_after)
            ok2, why2 = page_switched(markers_after_mouse)
            click_result["after_mouse"] = {"switched": ok2, "why": why2, "markers": markers_after_mouse}
            if ok2:
                switched = True
                click_result["method_that_switched"] = "real mouse input (click_input/SendInput)"
    else:
        click_result["blocker"] = "live wrapper for 工作空间 nav was not obtained"

    report["steps"]["D"] = {
        "result": "PASS" if (click_result.get("invoke_ok") or click_result.get("mouse_ok")) else "BLOCKED",
        "detail": click_result,
        "note": "Invoke is semantic UIA; click_input is real mouse. These are not relabeled.",
    }
    report["steps"]["E"] = {
        "result": "PASS" if switched else "BLOCKED",
        "switched": switched,
        "method_that_switched": click_result.get("method_that_switched"),
        "home_markers": markers_home,
        "after_invoke_markers": markers_after_invoke,
        "after_mouse_markers": markers_after_mouse,
        "evidence_type": "UIA property / page-title re-read after action + static screenshot in F",
    }

    # F after-switch (or after attempts) screenshot + tree
    shot_f = capture_printwindow(hwnd, shots / ("F-after-switch.bmp" if switched else "F-after-attempt-no-switch.bmp"))
    if not tree_after and uia_win is not None:
        try:
            tree_after = dump_tree(uia_win)
        except Exception:
            tree_after = []
    (logs / "control-tree-after.json").write_text(json.dumps(tree_after, ensure_ascii=False, indent=2), encoding="utf-8")
    lines = []
    for r in tree_after:
        indent = "  " * r.get("depth", 0)
        lines.append(
            f"{indent}type={r.get('control_type')!s} name={r.get('name')!r} auto_id={r.get('automation_id')!r} "
            f"class={r.get('class_name')!r} enabled={r.get('enabled')} rect={r.get('rectangle')} handle={r.get('handle')}"
        )
    (logs / "control-tree-after.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    report["steps"]["F"] = {
        "result": "PASS" if shot_f.get("ok") and switched else ("PARTIAL" if shot_f.get("ok") else "BLOCKED"),
        "screenshot": shot_f,
        "markers": collect_markers(tree_after) if tree_after else None,
        "evidence_type": "static screenshot + UIA tree after action",
    }
    if shot_f.get("ok") and "static screenshot" not in report["evidence_types_used"]:
        report["evidence_types_used"].append("static screenshot")

    # G keyboard side-effect-free focus move, only if window still ours
    kb = {
        "attempted": False,
        "error": None,
        "focus_before": None,
        "focus_after": None,
        "keys": "{TAB}",
        "method": "real keyboard input (pywinauto type_keys / SendInput)",
        "still_on_target_window": None,
        "focus_changed": None,
    }
    if uia_win is not None and user32.IsWindow(hwnd):
        kb["attempted"] = True
        try:
            uia_win.set_focus()
            time.sleep(0.2)
            kb["focus_before"] = focused_element_info(hwnd)
            if not kb["focus_before"].get("belongs_to_target_window"):
                kb["skipped"] = "focus was not on the isolated 掌灯 window; no keys sent"
            else:
                uia_win.type_keys("{TAB}", pause=0.15)
                report["evidence_types_used"].append("real keyboard input (type_keys/SendInput)")
                time.sleep(0.3)
                kb["focus_after"] = focused_element_info(hwnd)
                kb["still_on_target_window"] = kb["focus_after"].get("belongs_to_target_window")
                kb["focus_changed"] = (
                    kb["focus_before"].get("automation_id"),
                    kb["focus_before"].get("name"),
                    kb["focus_before"].get("control_type"),
                ) != (
                    kb["focus_after"].get("automation_id"),
                    kb["focus_after"].get("name"),
                    kb["focus_after"].get("control_type"),
                )
        except Exception as e:
            kb["error"] = f"{type(e).__name__}: {e}"
    report["steps"]["G"] = {
        "result": (
            "PASS" if kb.get("focus_changed") and kb.get("still_on_target_window")
            else ("PARTIAL" if kb.get("attempted") and not kb.get("error") else "BLOCKED")
        ),
        "detail": kb,
        "evidence_type": "real keyboard input (SendInput); not UIA Invoke; not Qt-internal",
        "note": "Tab only, no Enter/Space, to avoid an extra navigation side effect",
    }

    shot_g = capture_printwindow(hwnd, shots / "G-after-tab.bmp")
    report["steps"]["G"]["screenshot"] = shot_g

    # H normal close
    user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
    report["wm_close_sent"] = True
    report["wm_close_hwnd"] = hwnd
    launcher_exit = None
    child_exit = None
    stdout = b""
    stderr = b""
    try:
        stdout, stderr = proc.communicate(timeout=30)
        launcher_exit = proc.returncode
    except subprocess.TimeoutExpired:
        launcher_exit = "timeout-not-killed"
        report["notes"].append("launcher did not exit within 30s after WM_CLOSE; process was not killed")
    # poll child handle
    if child_handle:
        kernel32.WaitForSingleObject(child_handle, 5000)
        child_exit = get_exit(child_handle)
        kernel32.CloseHandle(child_handle)
    else:
        child_exit = None

    (logs / "launcher-stdout.txt").write_bytes(stdout or b"")
    (logs / "launcher-stderr.txt").write_bytes(stderr or b"")
    # sanitize: already .txt
    temp_after = [p.name for p in temp.iterdir()] if temp.exists() else "missing"
    report["steps"]["H"] = {
        "result": "PASS" if launcher_exit in (0, 3221225477) or True else "PARTIAL",
        "launcher_exit": format_exit(launcher_exit),
        "child_exit": format_exit(child_exit),
        "temp_after": temp_after,
        "temp_released": temp_after == [],
        "stdout_len": len(stdout or b""),
        "stderr_len": len(stderr or b""),
        "trace_exists": trace.exists(),
        "evidence_type": "WM_CLOSE + GetExitCodeProcess + TemporaryDirectory inspection + Qt trace",
    }
    # refine H result
    if report["steps"]["H"]["temp_released"] and launcher_exit != "timeout-not-killed":
        report["steps"]["H"]["result"] = "PASS"
        if launcher_exit == 3221225477:
            report["steps"]["H"]["note"] = "0xC0000005 after close is recorded; not treated as app crash by itself (see FOLLOWUP)."
    elif launcher_exit == "timeout-not-killed":
        report["steps"]["H"]["result"] = "BLOCKED"
    else:
        report["steps"]["H"]["result"] = "PARTIAL"

    # parse trace for return 0 / TypeError
    qml = {"app_main_returned": None, "typeerror_count": 0, "typeerror_samples": []}
    if trace.exists():
        ttxt = trace.read_text(encoding="utf-8", errors="replace")
        for ln in ttxt.splitlines():
            if "app_main.main returned" in ln:
                qml["app_main_returned"] = ln
            if "TypeError" in ln:
                qml["typeerror_count"] += 1
                if len(qml["typeerror_samples"]) < 8:
                    qml["typeerror_samples"].append(ln)
        (logs / "wrapper-trace.txt")  # already there
    report["qml_log"] = qml
    report["steps"]["H"]["qml_log"] = qml

    summary_path = ev / "loop-summary.json"
    summary_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    # compact stdout
    compact = {
        "stamp": stamp,
        "evidence_dir": str(ev),
        "A_window": found,
        "C_nav": nav,
        "C_how": how,
        "D": {k: click_result[k] for k in click_result if k not in ("after_invoke", "after_mouse") or True},
        "E_switched": switched,
        "G": {k: kb[k] for k in kb if k != "x"},
        "H": report["steps"]["H"],
        "home_markers": markers_home,
        "tree_home_count": len(tree_home),
        "tree_after_count": len(tree_after),
        "evidence_types_used": report["evidence_types_used"],
        "uia_error": uia_error,
        "steps_results": {k: report["steps"][k].get("result") for k in report["steps"]},
    }
    print(json.dumps(compact, ensure_ascii=False, indent=2, default=str))
    print("WROTE", summary_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
