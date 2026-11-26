"""Synthetic counterexamples for registered-window binding.

Does not launch or touch the user's real applications. Uses temporary Win32
windows owned by isolated interpreter processes.
"""
from __future__ import annotations

import ctypes
import json
import os
import subprocess
import sys
import time
from ctypes import wintypes
from datetime import datetime, timedelta, timezone
from pathlib import Path

SW = timezone(timedelta(hours=8))


def now() -> str:
    return datetime.now(SW).strftime("%Y-%m-%d %H:%M:%S %z") + " Asia/Shanghai (UTC+8)"


def child_window() -> int:
    """Create one top-level visible window and wait until the parent closes stdin."""
    title = sys.argv[2]
    class_name = sys.argv[3]
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    class WNDCLASSW(ctypes.Structure):
        _fields_ = [
            ("style", wintypes.UINT),
            ("lpfnWndProc", ctypes.c_void_p),
            ("cbClsExtra", ctypes.c_int),
            ("cbWndExtra", ctypes.c_int),
            ("hInstance", wintypes.HINSTANCE),
            ("hIcon", wintypes.HANDLE),
            ("hCursor", wintypes.HANDLE),
            ("hbrBackground", wintypes.HANDLE),
            ("lpszMenuName", wintypes.LPCWSTR),
            ("lpszClassName", wintypes.LPCWSTR),
        ]

    user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.DefWindowProcW.restype = ctypes.c_ssize_t
    WNDPROC = ctypes.WINFUNCTYPE(
        ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM,
    )

    def _proc(hwnd, msg, wparam, lparam):
        if msg == 0x0010:  # WM_CLOSE
            user32.DestroyWindow(hwnd)
            return 0
        if msg == 0x0002:  # WM_DESTROY
            user32.PostQuitMessage(0)
            return 0
        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    cproc = WNDPROC(_proc)
    inst = kernel32.GetModuleHandleW(None)
    wc = WNDCLASSW()
    wc.lpfnWndProc = ctypes.cast(cproc, ctypes.c_void_p)
    wc.hInstance = inst
    wc.hbrBackground = 5
    wc.lpszClassName = class_name
    if not user32.RegisterClassW(ctypes.byref(wc)):
        raise ctypes.WinError(ctypes.get_last_error())
    hwnd = user32.CreateWindowExW(
        0, class_name, title, 0x00CF0000, 80, 80, 480, 320, None, None, inst, None,
    )
    if not hwnd:
        raise ctypes.WinError(ctypes.get_last_error())
    user32.ShowWindow(hwnd, 1)
    user32.UpdateWindow(hwnd)
    identity = _live_identity(int(hwnd))
    sys.stdout.write(json.dumps(identity, ensure_ascii=False) + "\n")
    sys.stdout.flush()
    msg = wintypes.MSG()
    # Stay alive until stdin is closed or WM_QUIT.
    import select
    while True:
        while user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
            if msg.message == 0x0012:
                return 0
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))
        if sys.stdin.closed:
            break
        try:
            if sys.stdin.readable() and not sys.stdin.buffer.peek(1):
                # peek may not work on pipes; fall back to a short wait
                pass
        except Exception:
            pass
        # If the parent closed the pipe, read() returns empty after nonblocking? Use a timeout wait.
        time.sleep(0.05)
        # Parent death: if PPID changes or pipe breaks we still loop; parent will terminate us.
    user32.PostMessageW(hwnd, 0x0010, 0, 0)
    return 0


def _live_identity(hwnd: int) -> dict:
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    pid = wintypes.DWORD()
    tid = int(user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid)))
    proc = kernel32.OpenProcess(0x1000, False, pid.value)
    if not proc:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        size = wintypes.DWORD(32768)
        buf = ctypes.create_unicode_buffer(size.value)
        kernel32.QueryFullProcessImageNameW(proc, 0, buf, ctypes.byref(size))
        class FT(ctypes.Structure):
            _fields_ = [("dwLowDateTime", wintypes.DWORD), ("dwHighDateTime", wintypes.DWORD)]
        created, exited, ktime, utime = (FT() for _ in range(4))
        kernel32.GetProcessTimes(proc, ctypes.byref(created), ctypes.byref(exited), ctypes.byref(ktime), ctypes.byref(utime))
        stamp = (int(created.dwHighDateTime) << 32) | int(created.dwLowDateTime)
    finally:
        kernel32.CloseHandle(proc)
    cls = ctypes.create_unicode_buffer(512)
    user32.GetClassNameW(hwnd, cls, 512)
    title = ctypes.create_unicode_buffer(512)
    user32.GetWindowTextW(hwnd, title, 512)
    return {
        "hwnd": int(hwnd),
        "process_id": int(pid.value),
        "thread_id": tid,
        "process_created": stamp,
        "executable_path": buf.value,
        "class_name": cls.value,
        "title": title.value,
        "os_pid": os.getpid(),
        "ppid": os.getppid(),
    }


def _spawn(python: str, title: str, class_name: str, extra_env=None):
    env = dict(os.environ)
    if extra_env:
        env.update(extra_env)
    env.pop("QT_QPA_PLATFORM", None)
    proc = subprocess.Popen(
        [python, str(Path(__file__).resolve()), "--child", title, class_name],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=env,
        cwd=str(Path(python).anchor),
    )
    line = proc.stdout.readline()
    if not line:
        err = proc.stderr.read().decode("utf-8", "replace")
        proc.kill()
        raise RuntimeError(f"child produced no identity: {err}")
    info = json.loads(line.decode("utf-8"))
    info["popen_pid"] = proc.pid
    return proc, info


def _target_row(path: str, target_id: int) -> dict:
    return {
        "available": True,
        "path": path,
        "canonical_path": path,
        "target_id": target_id,
        "display_name": "TrackX01Fix01 合成登记应用",
        "file_identity": {"dev": 1, "ino": 1, "size": 1, "mtime_ns": 1},
    }


def _summarize_target(target):
    if target is None:
        return None
    return {"target_id": int(target.get("target_id")), "path": target.get("path")}


def run() -> int:
    from contextlib import nullcontext

    repo = Path(r"D:\codex\zhangdeng-track-x01")
    sys.path.insert(0, str(repo / "src"))
    sys.path.insert(0, str(repo / "v2" / "app"))
    os.chdir(repo)
    from domain.registered_application_windows import RegisteredApplicationWindowBackend
    from super_brain.windowing import WindowIdentity

    class Adapter:
        def validate_file_fingerprint(self, target_id: int) -> bool:
            return True

        def pin_file_for_launch(self, target_id: int):
            return nullcontext()

    venv_py = r"D:\codex\skill-core01-validation01-env01\venv\Scripts\python.exe"
    base_py = r"C:\Users\16084\anaconda3\python.exe"
    import shutil, tempfile
    staging = Path(tempfile.mkdtemp(prefix="trackx01-fix01-reg-"))
    scripts = staging / "Scripts"
    scripts.mkdir()
    isolated_launcher = scripts / "python.exe"
    shutil.copy2(venv_py, isolated_launcher)
    cfg_src = Path(r"D:\codex\skill-core01-validation01-env01\venv\pyvenv.cfg")
    if cfg_src.is_file():
        shutil.copy2(cfg_src, staging / "pyvenv.cfg")
    registered = str(isolated_launcher)
    backend = RegisteredApplicationWindowBackend(Adapter())
    backend.set_targets([_target_row(registered, 101)])

    owned_proc = unrelated_proc = None
    report = {
        "check": "TRACK_X01_FIX01_HWND_BINDING_COUNTEREXAMPLE",
        "started_at": now(),
        "registered_launcher": registered,
        "harness_python": venv_py,
        "unrelated_interpreter": base_py,
        "cases": {},
    }
    try:
        owned_proc, owned = _spawn(registered, "TrackX01Fix01 合成窗口-已登记子进程", "TrackX01Fix01Owned")
        unrelated_proc, unrelated = _spawn(base_py, "TrackX01Fix01 合成窗口-同映像无关进程", "TrackX01Fix01Unrelated")
        report["owned"] = owned
        report["unrelated"] = unrelated
        # Path-only descendant lookup (the risky API)
        path_only = backend._target_for_path(unrelated["executable_path"])
        report["cases"]["path_only_same_image_unrelated"] = {
            "api": "_target_for_path(unrelated_image)",
            "bound": _summarize_target(path_only),
            "risk_reproduced": path_only is not None and int(path_only["target_id"]) == 101,
        }
        # Identity of the unrelated window
        ident_unrelated = WindowIdentity(
            unrelated["hwnd"], unrelated["process_id"], unrelated["thread_id"],
            unrelated["process_created"], unrelated["executable_path"], unrelated["class_name"],
        )
        ident_owned = WindowIdentity(
            owned["hwnd"], owned["process_id"], owned["thread_id"],
            owned["process_created"], owned["executable_path"], owned["class_name"],
        )
        via_identity_unrelated = backend.target_for_identity(ident_unrelated)
        via_identity_owned = backend.target_for_identity(ident_owned)
        report["cases"]["target_for_identity_unrelated"] = {
            "bound": _summarize_target(via_identity_unrelated),
            "risk_reproduced": via_identity_unrelated is not None and int(via_identity_unrelated["target_id"]) == 101,
        }
        report["cases"]["target_for_identity_owned_descendant"] = {
            "bound": _summarize_target(via_identity_owned),
            "legitimate_bind": via_identity_owned is not None and int(via_identity_owned["target_id"]) == 101,
        }
        act_unrelated = backend.activate_window(ident_unrelated)
        report["cases"]["activate_unrelated_same_image"] = {
            "succeeded": bool(act_unrelated.succeeded),
            "category": act_unrelated.category,
            "detail": act_unrelated.detail,
            "risk_reproduced": bool(act_unrelated.succeeded) or act_unrelated.category not in (
                "stale_window_identity", "windows_only",
            ),
        }
        # If the new process-scoped API exists, use it too.
        process_api = getattr(backend, "_target_for_process", None)
        if callable(process_api):
            report["cases"]["process_api_unrelated"] = {
                "bound": _summarize_target(process_api(
                    unrelated["process_id"], unrelated["executable_path"], unrelated["process_created"],
                )),
            }
            report["cases"]["process_api_owned"] = {
                "bound": _summarize_target(process_api(
                    owned["process_id"], owned["executable_path"], owned["process_created"],
                )),
            }
            report["cases"]["process_api_stale_created"] = {
                "bound": _summarize_target(process_api(
                    owned["process_id"], owned["executable_path"], 0,
                )),
            }
        listing = backend.enumerate_windows()
        titles = [row.title for row in listing.windows]
        report["cases"]["enumerate_does_not_list_unrelated"] = {
            "enumeration_ok": listing.enumeration_ok,
            "titles": titles,
            "owned_listed": any("已登记子进程" in t for t in titles),
            "unrelated_listed": any("无关进程" in t for t in titles),
        }
        # Ancestor exit: terminate the venv launcher, keep the window-owning child.
        launcher_pid = owned["popen_pid"]
        child_pid = owned["process_id"]
        if launcher_pid != child_pid:
            k32 = ctypes.WinDLL("kernel32", use_last_error=True)
            handle = k32.OpenProcess(0x0001, False, launcher_pid)  # PROCESS_TERMINATE
            if handle:
                k32.TerminateProcess(handle, 1)
                k32.CloseHandle(handle)
            time.sleep(0.4)
            still = backend._process_identity(child_pid)
            after = None
            if callable(process_api) and still is not None:
                after = process_api(child_pid, still[0], still[1])
            elif still is not None:
                after = backend._target_for_path(still[0])
            ident_after = None
            if still is not None:
                ident_after = backend.target_for_identity(WindowIdentity(
                    owned["hwnd"], child_pid, owned["thread_id"], still[1], still[0], owned["class_name"],
                ))
            report["cases"]["ancestor_exited"] = {
                "launcher_pid": launcher_pid,
                "child_pid": child_pid,
                "child_still_alive": still is not None,
                "bound_after": _summarize_target(after),
                "target_for_identity_after": _summarize_target(ident_after),
                "fail_closed": after is None and ident_after is None,
            }
        else:
            report["cases"]["ancestor_exited"] = {
                "skipped": True,
                "reason": "launcher pid equals window owner pid; no descendant tree to orphan",
            }
    finally:
        for proc in (owned_proc, unrelated_proc):
            if proc is None:
                continue
            if proc.poll() is None:
                try:
                    if proc.stdin:
                        proc.stdin.close()
                except Exception:
                    pass
                proc.terminate()
                try:
                    proc.wait(timeout=3)
                except Exception:
                    proc.kill()
    risk = any(
        bool(report["cases"].get(name, {}).get("risk_reproduced"))
        for name in (
            "path_only_same_image_unrelated",
            "target_for_identity_unrelated",
            "activate_unrelated_same_image",
        )
    )
    report["risk_reproduced"] = risk
    report["finished_at"] = now()
    out = Path(r"D:\codex\zhangdeng-track-x01\v2\construction\track-x01-evidence\hwnd-binding-counterexample.json")
    # If a prior result exists, keep it as before-fix when this is the after run.
    prior = out if False else Path(str(out).replace(".json", "-latest.json"))
    stamp = "before" if "registered_descendant" in open(
        r"D:\codex\zhangdeng-track-x01\v2\app\domain\registered_application_windows.py",
        encoding="utf-8",
    ).read() and "_target_for_process" not in open(
        r"D:\codex\zhangdeng-track-x01\v2\app\domain\registered_application_windows.py",
        encoding="utf-8",
    ).read() else "after"
    dest = Path(r"D:\codex\zhangdeng-track-x01\v2\construction\track-x01-evidence") / f"hwnd-binding-counterexample-{stamp}.json"
    dest.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({
        "wrote": str(dest),
        "stamp": stamp,
        "risk_reproduced": report["risk_reproduced"],
        "cases": {k: {ik: iv for ik, iv in v.items() if ik not in ("titles",)} for k, v in report["cases"].items()},
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "--child":
        raise SystemExit(child_window())
    raise SystemExit(run())
