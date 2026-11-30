# -*- coding: utf-8 -*-
"""Second closed-loop attempt: fix DPI, title id prefix, focus ownership, Enter fallback."""
import ctypes
import ctypes.wintypes as wt
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

# Per-monitor DPI awareness so click coordinates match the window.
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass

# Reuse helpers from the first script
sys.path.insert(0, r"C:\Users\16084\agent-tools\batch05-poc01")
import poc_closed_loop as L

user32 = ctypes.WinDLL("user32", use_last_error=True)

REPO = L.REPO
OFFICIAL_PY = L.OFFICIAL_PY
WRAPPER = L.WRAPPER
OUT_ROOT = L.OUT_ROOT


def title_of(tree):
    for r in tree:
        aid = r.get("automation_id") or ""
        if aid.endswith("currentPageTitle") or aid.endswith(".currentPageTitle"):
            return r
    return None


def switched(tree):
    t = title_of(tree)
    if t and t.get("name") == "工作空间":
        return True, "currentPageTitle==工作空间", t
    names = [r.get("name") or "" for r in tree]
    if any("场景工作空间" in n for n in names) or any("当前临时数据中没有工作空间" in n for n in names):
        return True, "workspace unique text", t
    return False, "still not workspace page", t


def find_nav(tree):
    for r in tree:
        aid = r.get("automation_id") or ""
        if aid.endswith("nav_workspace") and r.get("control_type") == "Button":
            return r
    return None


def live_nav(win, nav):
    aid = nav.get("automation_id")
    w = win.child_window(auto_id=aid, found_index=0)
    if w.exists(timeout=2):
        return w
    for d in win.descendants():
        if (d.element_info.automation_id or "") == aid:
            return d
    return None


def focused_info(target_hwnd):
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
    aid = rec["automation_id"] or ""
    # Qt Quick children often have HWND 0; treat Qt appWindow ids as in-app.
    rec["belongs_to_target"] = aid.startswith("QGuiApplication.appWindow") or rec["handle"] == int(target_hwnd)
    if rec["handle"]:
        root = user32.GetAncestor(rec["handle"], 2)
        if int(root or 0) == int(target_hwnd):
            rec["belongs_to_target"] = True
    return rec


def main():
    from pywinauto import Application
    import subprocess

    stamp = datetime.now().strftime("%Y%m%dT%H%M%S")
    ev = OUT_ROOT / f"loop-evidence-{stamp}"
    ev.mkdir(parents=True)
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
    report = {"stamp": stamp, "evidence_dir": str(ev), "iso_root": str(iso), "attempt": "v2-dpi-enter", "actions": []}

    env = os.environ.copy()
    env["LOCALAPPDATA"] = str(local)
    env["TEMP"] = str(temp)
    env["TMP"] = str(temp)
    env["POC01_TRACE_PATH"] = str(trace)
    env["POC01_REPO"] = REPO
    for k in ("QT_QPA_PLATFORM", "QT_QUICK_BACKEND", "PYTHONUTF8"):
        env.pop(k, None)
    cmd = [OFFICIAL_PY, "-u", "-B", WRAPPER, "--dev-isolated-db", "--dev-window-size", "900x650"]
    proc = subprocess.Popen(cmd, cwd=REPO, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    launcher = proc.pid
    found = None
    t0 = time.time()
    for _ in range(30):
        time.sleep(0.25)
        desc = L.descendants(launcher)
        wins = [w for w in L.enum_windows() if w["title"] == "掌灯"]
        child_pids = {d["pid"] for d in desc if "python" in d["exe"].lower()}
        preferred = [w for w in wins if w["pid"] in child_pids] or [w for w in wins if w["pid"] == launcher]
        if preferred:
            found = preferred[0]
            report["visible_after_s"] = round(time.time() - t0, 3)
            report["descendants"] = desc
            break
    remain = 3.0 - (time.time() - t0)
    if remain > 0:
        time.sleep(remain)
    if not found:
        report["blocker"] = "window not found"
        (ev / "loop-summary.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 2
    hwnd = found["hwnd"]
    child_pid = found["pid"]
    child_handle = L.open_process(child_pid)
    report["window"] = found
    report["launcher_pid"] = launcher
    report["child_pid"] = child_pid
    report["sessions"] = {
        "bot": L.session_id(os.getpid()),
        "launcher": L.session_id(launcher),
        "child": L.session_id(child_pid),
    }
    report["shot_B"] = L.capture_printwindow(hwnd, shots / "B-home.bmp")

    app = Application(backend="uia").connect(process=child_pid, timeout=10)
    win = app.window(handle=hwnd)
    tree_home = L.dump_tree(win)
    (logs / "control-tree-home.json").write_text(json.dumps(tree_home, ensure_ascii=False, indent=2), encoding="utf-8")
    nav = find_nav(tree_home)
    report["home_title"] = title_of(tree_home)
    report["nav"] = nav
    user32.SetForegroundWindow(hwnd)
    time.sleep(0.2)
    wrapper = live_nav(win, nav) if nav else None
    report["wrapper_found"] = wrapper is not None

    did_switch = False
    method = None
    tree_now = tree_home

    def snapshot(tag):
        nonlocal tree_now
        time.sleep(1.0)
        tree_now = L.dump_tree(win)
        ok, why, t = switched(tree_now)
        shot = L.capture_printwindow(hwnd, shots / f"{tag}.bmp")
        rec = {"tag": tag, "switched": ok, "why": why, "title": t, "shot": shot}
        report["actions"].append(rec)
        return ok

    if wrapper is not None:
        try:
            wrapper.invoke()
            report["actions"].append({"tag": "invoke", "ok": True, "evidence": "UIA Invoke (semantic)"})
        except Exception as e:
            report["actions"].append({"tag": "invoke", "ok": False, "error": f"{type(e).__name__}: {e}"})
        if snapshot("after-invoke"):
            did_switch, method = True, "UIA Invoke (semantic)"

    if not did_switch and wrapper is not None:
        try:
            user32.SetForegroundWindow(hwnd)
            time.sleep(0.15)
            wrapper.click_input()
            report["actions"].append({
                "tag": "click_input",
                "ok": True,
                "evidence": "real mouse input (pywinauto click_input / SendInput)",
                "rect": nav.get("rectangle") if nav else None,
            })
        except Exception as e:
            report["actions"].append({"tag": "click_input", "ok": False, "error": f"{type(e).__name__}: {e}"})
        if snapshot("after-mouse"):
            did_switch, method = True, "real mouse input (click_input/SendInput)"

    if not did_switch and wrapper is not None:
        # Product ZDButton explicitly fires clicked() on Enter/Return when focused.
        try:
            user32.SetForegroundWindow(hwnd)
            time.sleep(0.15)
            wrapper.set_focus()
            time.sleep(0.15)
            foc = focused_info(hwnd)
            report["actions"].append({"tag": "focus-before-enter", "focus": foc})
            win.type_keys("{ENTER}", pause=0.1)
            report["actions"].append({
                "tag": "enter",
                "ok": True,
                "evidence": "real keyboard input (type_keys Enter / SendInput) — activation, not the later Tab test",
            })
        except Exception as e:
            report["actions"].append({"tag": "enter", "ok": False, "error": f"{type(e).__name__}: {e}"})
        if snapshot("after-enter"):
            did_switch, method = True, "real keyboard input (Enter/SendInput)"

    report["switched"] = did_switch
    report["method_that_switched"] = method
    (logs / "control-tree-after.json").write_text(json.dumps(tree_now, ensure_ascii=False, indent=2), encoding="utf-8")
    report["shot_F"] = L.capture_printwindow(hwnd, shots / ("F-after-switch.bmp" if did_switch else "F-still-home.bmp"))
    report["after_title"] = title_of(tree_now)

    # G: side-effect-free Tab if we still own the window
    kb = {"attempted": False}
    try:
        win.set_focus()
        time.sleep(0.15)
        before = focused_info(hwnd)
        if before.get("belongs_to_target"):
            win.type_keys("{TAB}", pause=0.15)
            time.sleep(0.25)
            after = focused_info(hwnd)
            kb = {
                "attempted": True,
                "keys": "{TAB}",
                "evidence": "real keyboard input (type_keys Tab / SendInput)",
                "before": before,
                "after": after,
                "focus_changed": (before.get("automation_id"), before.get("name")) != (after.get("automation_id"), after.get("name")),
                "still_in_app": after.get("belongs_to_target"),
            }
        else:
            kb = {"attempted": False, "skipped": "focus not in isolated 掌灯", "before": before}
    except Exception as e:
        kb = {"attempted": True, "error": f"{type(e).__name__}: {e}"}
    report["keyboard_tab"] = kb
    report["shot_G"] = L.capture_printwindow(hwnd, shots / "G-after-tab.bmp")

    user32.PostMessageW(hwnd, L.WM_CLOSE, 0, 0)
    stdout = b""
    stderr = b""
    launcher_exit = None
    try:
        stdout, stderr = proc.communicate(timeout=30)
        launcher_exit = proc.returncode
    except subprocess.TimeoutExpired:
        launcher_exit = "timeout-not-killed"
    child_exit = None
    if child_handle:
        ctypes.windll.kernel32.WaitForSingleObject(child_handle, 5000)
        child_exit = L.get_exit(child_handle)
        ctypes.windll.kernel32.CloseHandle(child_handle)
    (logs / "launcher-stdout.txt").write_bytes(stdout or b"")
    (logs / "launcher-stderr.txt").write_bytes(stderr or b"")
    qml = {"app_exit": None, "typeerror_count": 0, "samples": []}
    if trace.exists():
        for ln in trace.read_text(encoding="utf-8", errors="replace").splitlines():
            if "SystemExit" in ln or "returned" in ln:
                qml["app_exit"] = ln
            if "TypeError" in ln:
                qml["typeerror_count"] += 1
                if len(qml["samples"]) < 5:
                    qml["samples"].append(ln)
    temp_after = [p.name for p in temp.iterdir()] if temp.exists() else "missing"
    report["close"] = {
        "launcher_exit": L.format_exit(launcher_exit),
        "child_exit": L.format_exit(child_exit),
        "temp_after": temp_after,
        "temp_released": temp_after == [],
        "qml": qml,
    }
    path = ev / "loop-summary.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({
        "stamp": stamp,
        "evidence_dir": str(ev),
        "window": found,
        "home_title": report.get("home_title"),
        "after_title": report.get("after_title"),
        "switched": did_switch,
        "method": method,
        "actions": [{k: a[k] for k in a if k != "shot"} for a in report["actions"]],
        "keyboard_tab": kb,
        "close": report["close"],
    }, ensure_ascii=False, indent=2, default=str))
    print("WROTE", path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
