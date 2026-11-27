"""REALUSE05 uses only temporary persistent stores and pinned test windows."""
from __future__ import annotations

import ctypes
from ctypes import wintypes
import os
from pathlib import Path
import subprocess
import sys
import time
import tempfile

import pytest

APP_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = APP_ROOT.parents[1]
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))
if str(REPOSITORY_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT / "src"))

from domain.registered_application_windows import (
    RegisteredApplicationWindowBackend,
    is_known_system_auxiliary_window_class,
)
from domain.user_application_workspace_lab import UserSelectedApplicationAdapter
from domain.window_switch_lab import WindowSwitchLabAdapter
from main import resolve_session_mode
from workspace_core_bridge import create_persistent_app_workspace_bridge

WINDOW_HELPER = APP_ROOT / "evidence" / "knowledge_core02_children" / "product_realuse05_window.py"
PYTHONW = Path(sys.executable).with_name("pythonw.exe")


def _process_parent_map():
    """Return {pid: (ppid, exe)} for a live Toolhelp snapshot."""
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    class PROCESSENTRY32W(ctypes.Structure):
        _fields_ = [
            ("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD),
            ("th32ProcessID", wintypes.DWORD), ("th32DefaultHeapID", ctypes.c_size_t),
            ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
            ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", ctypes.c_long),
            ("dwFlags", wintypes.DWORD), ("szExeFile", wintypes.WCHAR * 260),
        ]

    kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    kernel32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
    kernel32.Process32FirstW.restype = wintypes.BOOL
    kernel32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
    kernel32.Process32NextW.restype = wintypes.BOOL
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL
    snapshot = kernel32.CreateToolhelp32Snapshot(0x00000002, 0)
    invalid = ctypes.c_void_p(-1).value
    if not snapshot or ctypes.cast(snapshot, ctypes.c_void_p).value == invalid:
        return {}
    mapping = {}
    try:
        entry = PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(entry)
        ok = bool(kernel32.Process32FirstW(snapshot, ctypes.byref(entry)))
        while ok:
            mapping[int(entry.th32ProcessID)] = (
                int(entry.th32ParentProcessID), str(entry.szExeFile),
            )
            ok = bool(kernel32.Process32NextW(snapshot, ctypes.byref(entry)))
    finally:
        kernel32.CloseHandle(snapshot)
    return mapping


def _descendant_pids(root_pid: int) -> set[int]:
    mapping = _process_parent_map()
    found = {int(root_pid)}
    changed = True
    while changed:
        changed = False
        for pid, (ppid, _exe) in mapping.items():
            if ppid in found and pid not in found:
                found.add(pid)
                changed = True
    return found


def _fixture_owner_pid(process) -> int:
    cached = getattr(process, "_fixture_owner_pid", None)
    if cached:
        return int(cached)
    allowed = _descendant_pids(process.pid)
    status = str(getattr(process, "_window_fixture_status", ""))
    parts = status.split(":")
    if len(parts) >= 5 and parts[0] == "READY":
        try:
            reported = int(parts[4])
        except ValueError:
            reported = 0
        if reported in allowed:
            process._fixture_owner_pid = reported
            return reported
    python_descendants = [
        pid for pid, (_ppid, exe) in _process_parent_map().items()
        if pid in allowed and pid != int(process.pid)
        and exe.lower() in {"python.exe", "pythonw.exe"}
    ]
    if len(python_descendants) == 1:
        process._fixture_owner_pid = python_descendants[0]
        return python_descendants[0]
    process._fixture_owner_pid = int(process.pid)
    return int(process.pid)




@pytest.fixture
def isolated_app_data_root():
    evidence_root = REPOSITORY_ROOT / "v2" / "tools" / "evidence"
    with tempfile.TemporaryDirectory(prefix="pr05-", dir=evidence_root) as temporary:
        yield Path(temporary)


def _persistent_session(local_app_data: Path):
    local_app_data.mkdir(parents=True, exist_ok=True)
    core = create_persistent_app_workspace_bridge(
        REPOSITORY_ROOT, local_app_data_root=local_app_data,
    )
    registration = UserSelectedApplicationAdapter(
        core.tasks, core.editor, core._user_application_fixture,
        isolated_root=core.isolated_root, database_path=core.isolated_database_path,
    )
    registration.restore_registered_targets()
    core._user_application_adapter = registration
    return core, registration


def _register_two_apps(core, registration):
    assert PYTHONW.is_file(), "the reviewed test environment must include its sibling pythonw.exe"
    target_ids = []
    for executable in (Path(sys.executable), PYTHONW):
        assert registration.select_executable(str(executable)), registration.status
        assert registration.register_selected(), registration.status
        target_id = int(registration.target_id)
        assert registration.add_selected_target_to_workspace(), registration.status
        target_ids.append(target_id)
    assert core.editor.save(), core.editor.status
    saved = core.editor.saved
    assert saved is not None and [int(item.target_id) for item in saved.items] == target_ids
    return target_ids


def _spawn_window(executable: Path, label: str):
    process = subprocess.Popen(
        [str(executable), str(WINDOW_HELPER), "--window-fixture", label],
        cwd=str(APP_ROOT), shell=False, creationflags=0x08000000,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    process._window_fixture_label = label
    process._fixture_stdout_buffer = b""
    process._window_fixture_status = _wait_for_fixture_startup(process)
    return process


def _fixture_hwnd(process) -> int:
    parts = str(process._window_fixture_status).split(":")
    if len(parts) < 4 or parts[0] != "READY":
        raise AssertionError(f"controlled fixture did not report its HWND: {process._window_fixture_status}")
    return int(parts[1])


def _set_fixture_window_title(process, label: str, title: str) -> None:
    """Change only the title of the exact HWND created by the pinned helper."""
    hwnd = _fixture_hwnd(process)
    owner = wintypes.DWORD()
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, wintypes.LPDWORD]
    user32.GetWindowThreadProcessId.restype = wintypes.DWORD
    user32.SetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPCWSTR]
    user32.SetWindowTextW.restype = wintypes.BOOL
    assert _find_owned_window(_fixture_owner_pid(process), label) == hwnd
    user32.GetWindowThreadProcessId(wintypes.HWND(hwnd), ctypes.byref(owner))
    assert int(owner.value) == _fixture_owner_pid(process), "fixture HWND owner changed"
    assert user32.SetWindowTextW(wintypes.HWND(hwnd), title), "could not update the controlled fixture caption"


def _wait_for_fixture_startup(process, timeout: float = 3.0) -> str:
    import msvcrt

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.PeekNamedPipe.argtypes = [
        wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD,
        ctypes.c_void_p, ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p,
    ]
    kernel32.PeekNamedPipe.restype = wintypes.BOOL
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if process.stdout is None:
            return "stdout-unavailable"
        handle = msvcrt.get_osfhandle(process.stdout.fileno())
        available = wintypes.DWORD()
        if kernel32.PeekNamedPipe(
                wintypes.HANDLE(handle), None, 0, None, ctypes.byref(available), None):
            if available.value:
                process._fixture_stdout_buffer += os.read(
                    process.stdout.fileno(), min(int(available.value), 4096),
                )
                if b"\n" in process._fixture_stdout_buffer:
                    return process._fixture_stdout_buffer.decode("utf-8", errors="replace").splitlines()[0][:160]
        if process.poll() is not None:
            try:
                stdout, stderr = process.communicate(timeout=1)
            except Exception:
                return f"exited:{process.returncode}:diagnostic-unavailable"
            process._fixture_stdout_buffer += stdout or b""
            detail = (stderr or b"").decode("utf-8", errors="replace").splitlines()
            return (process._fixture_stdout_buffer.decode("utf-8", errors="replace").strip()
                    or (detail[-1][:160] if detail else f"exited:{process.returncode}"))
        time.sleep(0.02)
    return "startup-timeout"


def _owned_process_diagnostic(process):
    if process.poll() is None:
        return f"alive:{process._window_fixture_status}"
    try:
        _stdout, stderr = process.communicate(timeout=1)
    except Exception:
        return f"exited:{process.returncode}:diagnostic-unavailable"
    tail = (stderr or b"").decode("utf-8", errors="replace").splitlines()
    return f"exited:{process.returncode}:" + (tail[-1][:160] if tail else "no-stderr")


def _require_shared_fixture_windows(processes):
    facts = [_owned_window_facts(process) for process in processes]
    for process, row in zip(processes, facts):
        if not str(row.get("startup", "")).startswith("READY:") or not row.get("self_find_matches"):
            raise AssertionError(f"controlled native window fixture failed to create its HWND: {row}")
    if any(not row.get("parent_owner_matches") or not row.get("parent_found_hwnd") for row in facts):
        pytest.skip(
            "BLOCKED: controlled child HWNDs exist in their own Win32 process, but the test host cannot "
            "attribute those HWNDs to the child PIDs; the host and fixture do not share an operable window "
            f"namespace/desktop. Facts: {facts}"
        )


def _find_owned_window(pid: int, label: str):
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
    user32.FindWindowW.restype = wintypes.HWND
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, wintypes.LPDWORD]
    user32.GetWindowThreadProcessId.restype = wintypes.DWORD
    hwnd = user32.FindWindowW(f"ZhangdengRealuse05Fixture{label}", None)
    if not hwnd:
        return 0
    owner = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
    return int(hwnd) if int(owner.value) == int(pid) else 0


def _owned_window_facts(process):
    status = str(getattr(process, "_window_fixture_status", ""))
    parts = status.split(":")
    if len(parts) < 3 or parts[0] != "READY":
        return {"startup": status}
    try:
        hwnd_value = int(parts[1])
        self_find_value = int(parts[2])
    except ValueError:
        return {"startup": status}
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.IsWindow.argtypes = [wintypes.HWND]
    user32.IsWindow.restype = wintypes.BOOL
    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    user32.IsWindowVisible.restype = wintypes.BOOL
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, wintypes.LPDWORD]
    user32.GetWindowThreadProcessId.restype = wintypes.DWORD
    owner = wintypes.DWORD()
    hwnd = wintypes.HWND(hwnd_value)
    thread_id = int(user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner)))
    return {
        "startup": status,
        "child_pid": int(process.pid),
        "owner_pid": int(_fixture_owner_pid(process)),
        "parent_owner_pid": int(owner.value),
        "self_find_matches": self_find_value == hwnd_value,
        "parent_is_window": bool(user32.IsWindow(hwnd)),
        "parent_visible": bool(user32.IsWindowVisible(hwnd)),
        "parent_owner_matches": int(owner.value) == int(_fixture_owner_pid(process)),
        "parent_thread_id": thread_id,
        "parent_found_hwnd": _find_owned_window(_fixture_owner_pid(process), process._window_fixture_label),
    }


def _minimize_owned_window(pid: int, label: str) -> bool:
    """Minimize only the HWND created by this test's pinned helper process."""
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.ShowWindow.restype = wintypes.BOOL
    user32.IsIconic.argtypes = [wintypes.HWND]
    user32.IsIconic.restype = wintypes.BOOL
    deadline = time.monotonic() + 2.0
    hwnd = 0
    while not hwnd and time.monotonic() < deadline:
        hwnd = _find_owned_window(pid, label)
        if not hwnd:
            time.sleep(0.02)
    if not hwnd:
        return False
    user32.ShowWindow(hwnd, 6)  # SW_MINIMIZE, exact test-owned HWND only.
    deadline = time.monotonic() + 2.0
    while time.monotonic() < deadline:
        if user32.IsIconic(hwnd):
            return True
        time.sleep(0.02)
    return False


def _owned_window_is_minimized(pid: int, label: str) -> bool | None:
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.IsIconic.argtypes = [wintypes.HWND]
    user32.IsIconic.restype = wintypes.BOOL
    hwnd = _find_owned_window(pid, label)
    return bool(user32.IsIconic(hwnd)) if hwnd else None


def _close_owned_window(pid: int, label: str, timeout: float = 8.0):
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, wintypes.LPDWORD]
    user32.GetWindowThreadProcessId.restype = wintypes.DWORD
    user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.PostMessageW.restype = wintypes.BOOL
    user32.PostThreadMessageW.argtypes = [wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.PostThreadMessageW.restype = wintypes.BOOL
    deadline = time.monotonic() + min(max(float(timeout), 0.1), 10.0)
    hwnd = 0
    while not hwnd and time.monotonic() < deadline:
        hwnd = _find_owned_window(pid, label)
        if not hwnd:
            time.sleep(0.03)
    if not hwnd:
        return 0
    thread_id = int(user32.GetWindowThreadProcessId(hwnd, None))
    user32.PostMessageW(hwnd, 0x0010, 0, 0)  # WM_CLOSE to the exact test-owned window.
    # If a native close message is not delivered, quit only its owning thread.
    user32.PostThreadMessageW(thread_id, 0x0012, 0, 0)  # WM_QUIT
    return hwnd


def _cleanup_fixture_process(process):
    owner_pid = _fixture_owner_pid(process)
    if process.poll() is None:
        _close_owned_window(owner_pid, process._window_fixture_label, timeout=0.25)
    if process.poll() is None and owner_pid != int(process.pid):
        # The venv launcher may outlive or fail to close the interpreter child.
        _terminate_pid(owner_pid)
    if process.poll() is None:
        # This Popen handle belongs only to our fixed, reviewed test fixture.
        process.terminate()
        process.wait(timeout=5)
    assert process.poll() is not None, "owned test fixture did not exit during teardown"


def _terminate_pid(pid: int) -> None:
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
    kernel32.TerminateProcess.restype = wintypes.BOOL
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    PROCESS_TERMINATE = 0x0001
    handle = kernel32.OpenProcess(PROCESS_TERMINATE, False, int(pid))
    if not handle:
        return
    try:
        kernel32.TerminateProcess(handle, 1)
    finally:
        kernel32.CloseHandle(handle)


def _wait_for_windows(adapter, expected: int, timeout: float = 12.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        assert adapter.refresh(), adapter.status
        if len(adapter.window_rows) >= expected:
            return
        time.sleep(0.05)
    raise AssertionError(f"expected {expected} controlled test windows; saw {len(adapter.window_rows)}")


def test_window_management_capability_requires_realuse04_persistent_session():
    with pytest.raises(ValueError):
        resolve_session_mode(
            isolated_db=True, plan_lab=False, workspace_user_app_lab=True,
            persistent_app_workspace_lab=False, window_management_lab=True,
        )
    assert resolve_session_mode(
        isolated_db=True, plan_lab=False, workspace_user_app_lab=True,
        persistent_app_workspace_lab=True, window_management_lab=True,
    ) == "isolated_persistent_app_workspace"
    with pytest.raises(ValueError):
        resolve_session_mode(
            isolated_db=True, plan_lab=True, workspace_user_app_lab=True,
            persistent_app_workspace_lab=True, window_management_lab=True,
        )


def test_live_window_adapter_does_not_enumerate_until_explicit_refresh(isolated_app_data_root):
    core, registration = _persistent_session(isolated_app_data_root)
    adapter = None
    try:
        _register_two_apps(core, registration)
        backend = RegisteredApplicationWindowBackend(registration)
        adapter = WindowSwitchLabAdapter(
            core.tasks, isolated_root=core.isolated_root, fixture=None,
            live_backend=backend, application_adapter=registration, workspace_core=core,
        )
        assert backend.enumeration_count == 0
        assert not adapter.window_rows
        adapter.set_page_active(True)
        assert backend.enumeration_count == 0
        assert adapter.refresh(), adapter.status
        assert backend.enumeration_count == 1
        assert set(backend.process_states.values()) <= {
            "not_running", "process_no_window", "unknown",
        }
        assert "process_no_window" in backend.process_states.values()
    finally:
        if adapter is not None:
            adapter.close()
            assert adapter._closed
        assert registration.close()
        core.close()


def test_two_persistent_apps_remain_running_across_workspace_service_reopen(isolated_app_data_root):
    local_app_data = isolated_app_data_root
    core, registration = _persistent_session(local_app_data)
    adapter = None
    processes = []
    try:
        target_ids = _register_two_apps(core, registration)
        processes = [_spawn_window(Path(sys.executable), "A"), _spawn_window(PYTHONW, "B")]
        assert all(process.poll() is None for process in processes)
        registration.close()
        core.close()
        assert all(process.poll() is None for process in processes), "closing V2 terminated a test application"

        core, registration = _persistent_session(local_app_data)
        restored = {int(row["target_id"]): row for row in registration.registered_targets}
        assert set(target_ids) <= set(restored)
        assert core.editor.saved is not None
        assert [int(item.target_id) for item in core.editor.saved.items] == target_ids
        adapter = WindowSwitchLabAdapter(
            core.tasks, isolated_root=core.isolated_root, fixture=None,
            live_backend=RegisteredApplicationWindowBackend(registration),
            application_adapter=registration, workspace_core=core,
        )
        adapter.set_page_active(True)
        rows = adapter.refresh_workspace_runtime()
        assert len(rows) == 1
        workspace = rows[0]
        assert workspace["name"] == core.editor.saved.name
        assert "python：" in workspace["application_summary"]
        assert "pythonw：" in workspace["application_summary"]
        assert ("窗口可切换" in workspace["application_summary"]
                or "进程运行中 · 无可用窗口" in workspace["application_summary"])
        assert core.tasks.store.connection.execute(
            "SELECT COUNT(*) FROM tasks WHERE skill_id='desktop.window.switch'"
        ).fetchone()[0] == 0
    finally:
        if adapter is not None:
            adapter.close()
            assert adapter._closed
        if registration is not None:
            registration.close()
        if core is not None:
            core.close()
        for process in processes:
            _cleanup_fixture_process(process)


def test_window_search_workspace_identity_preview_and_v1_switch_are_real(isolated_app_data_root):
    core, registration = _persistent_session(isolated_app_data_root)
    processes = []
    adapter = None
    try:
        target_ids = _register_two_apps(core, registration)
        processes = [_spawn_window(Path(sys.executable), "A"), _spawn_window(PYTHONW, "B")]
        _set_fixture_window_title(processes[1], "B", "")
        _require_shared_fixture_windows(processes)
        assert _minimize_owned_window(_fixture_owner_pid(processes[0]), "A"), "could not minimize the exact controlled test window"
        backend = RegisteredApplicationWindowBackend(registration)
        adapter = WindowSwitchLabAdapter(
            core.tasks, isolated_root=core.isolated_root, fixture=None,
            live_backend=backend, application_adapter=registration, workspace_core=core,
        )
        adapter.set_page_active(True)
        _wait_for_windows(adapter, 2)
        assert len({row["token"] for row in adapter.window_rows}) == len(adapter.window_rows)
        enumerated = [entry.info for entry in adapter._entries.values()]
        expected_hwnds = {_fixture_hwnd(process) for process in processes}
        actual_hwnds = {info.identity.hwnd for info in enumerated}
        assert actual_hwnds == expected_hwnds, (
            "live window list must contain exactly the two controlled fixture HWNDs; "
            f"actual={[(info.identity.hwnd, info.identity.process_id, info.identity.class_name, info.title) for info in enumerated]}"
        )
        assert is_known_system_auxiliary_window_class("UAC Input Indicator")
        assert is_known_system_auxiliary_window_class("UAC_InputIndicatorOverlayWnd")
        blank_caption = next(info for info in enumerated if info.identity.hwnd == _fixture_hwnd(processes[1]))
        assert blank_caption.title == "", "a legitimate registered application window may have no title"
        assert not is_known_system_auxiliary_window_class(blank_caption.identity.class_name), (
            "the exact-class filter must keep an ordinary registered window class; "
            "an empty caption is not an exclusion criterion"
        )
        chosen = next(row for row in adapter.window_rows if row["application_name"].casefold() == "python")
        assert chosen["minimized"] is True
        adapter.set_search_query(chosen["application_name"])
        assert any(row["application_name"].casefold() == "python" for row in adapter.window_rows)
        chosen = next(row for row in adapter.window_rows if row["application_name"].casefold() == "python")
        adapter.set_search_query(chosen["title"])
        assert len(adapter.window_rows) >= 1
        chosen = next(row for row in adapter.window_rows if row["application_name"].casefold() == "python")
        before = core.tasks.store.connection.total_changes
        assert adapter.select_window(chosen["token"])
        assert adapter.prepare_preview(chosen["token"]), adapter.status
        preview = adapter.preview
        assert "确认后" in preview["notice"]
        assert "系统拒绝时如实反馈" in preview["notice"]
        assert "不绕过限制" in preview["notice"]
        assert adapter.cancel_preview(preview["token"])
        assert core.tasks.store.connection.total_changes == before
        assert adapter.select_window(chosen["token"])
        assert adapter.prepare_preview(chosen["token"]), adapter.status
        token = adapter.preview["token"]
        result = adapter.confirm_switch(token)
        assert not adapter.preview_open
        assert adapter.backend_activation_count == 1
        history = adapter.history_rows[0]
        assert history["verification"] in {"verified_live_success", "verified_live_failure"}
        audits = core.tasks.store.permission_audit(limit=100)
        # history_rows is privacy-safe and only exposes label/verification.
        task_row = core.tasks.store.connection.execute(
            "SELECT task_id FROM tasks WHERE skill_id='desktop.window.switch' "
            "ORDER BY created_at_utc DESC, task_id DESC LIMIT 1"
        ).fetchone()
        assert task_row is not None, "live switch should have written an isolated task"
        task_id = str(task_row["task_id"] if hasattr(task_row, "keys") else task_row[0])
        task_audits = [row for row in audits if str(row["task_id"]) == task_id]
        assert {row["action"] for row in task_audits} == {"window_switch_confirmation", "execution_gate"}
        assert all(row["action"] != "v2_window_switch_simulation" for row in task_audits)
        task = core.tasks.store.get_task(task_id)
        if result:
            assert task["status"] == "completed"
            assert adapter.last_result["state"] == "verified_live_success"
        else:
            assert task["status"] == "failed"
            assert adapter.last_result["state"] == "verified_live_failure"
        assert _owned_window_is_minimized(_fixture_owner_pid(processes[0]), "A") is False
        assert core.tasks.store.connection.execute(
            "SELECT COUNT(*) FROM tasks WHERE skill_id='desktop.window.switch'"
        ).fetchone()[0] == 1
    finally:
        if adapter is not None:
            adapter.close()
            assert adapter._closed
        registration.close()
        core.close()
        for process in processes:
            _cleanup_fixture_process(process)


def test_closed_window_invalidates_old_preview_without_creating_task(isolated_app_data_root):
    core, registration = _persistent_session(isolated_app_data_root)
    processes = []
    adapter = None
    try:
        _register_two_apps(core, registration)
        processes = [_spawn_window(Path(sys.executable), "A")]
        _require_shared_fixture_windows(processes)
        backend = RegisteredApplicationWindowBackend(registration)
        adapter = WindowSwitchLabAdapter(
            core.tasks, isolated_root=core.isolated_root, fixture=None,
            live_backend=backend, application_adapter=registration, workspace_core=core,
        )
        adapter.set_page_active(True)
        _wait_for_windows(adapter, 1)
        row = adapter.window_rows[0]
        assert adapter.select_window(row["token"])
        assert adapter.prepare_preview(row["token"])
        before = core.tasks.store.connection.execute(
            "SELECT COUNT(*) FROM tasks WHERE skill_id='desktop.window.switch'"
        ).fetchone()[0]
        _close_owned_window(_fixture_owner_pid(processes[0]), processes[0]._window_fixture_label)
        processes[0].wait(timeout=8)
        assert not adapter.confirm_switch(adapter.preview["token"])
        assert core.tasks.store.connection.execute(
            "SELECT COUNT(*) FROM tasks WHERE skill_id='desktop.window.switch'"
        ).fetchone()[0] == before == 0
        assert adapter.backend_activation_count == 0
    finally:
        if adapter is not None:
            adapter.close()
            assert adapter._closed
        registration.close()
        core.close()
        for process in processes:
            _cleanup_fixture_process(process)


def test_unknown_live_switch_is_locked_and_has_no_synthetic_success_audit(isolated_app_data_root, monkeypatch):
    core, registration = _persistent_session(isolated_app_data_root)
    processes = []
    adapter = None
    try:
        _register_two_apps(core, registration)
        processes = [_spawn_window(Path(sys.executable), "A")]
        _require_shared_fixture_windows(processes)
        backend = RegisteredApplicationWindowBackend(registration)
        adapter = WindowSwitchLabAdapter(
            core.tasks, isolated_root=core.isolated_root, fixture=None,
            live_backend=backend, application_adapter=registration, workspace_core=core,
        )
        adapter.set_page_active(True)
        _wait_for_windows(adapter, 1)
        row = adapter.window_rows[0]
        assert adapter.select_window(row["token"])
        assert adapter.prepare_preview(row["token"])
        monkeypatch.setattr(backend, "activate_window", lambda _identity: (_ for _ in ()).throw(RuntimeError("injected")))
        assert not adapter.confirm_switch(adapter.preview["token"])
        assert adapter.unresolved
        assert not adapter.prepare_preview(row["token"])
        task = core.tasks.store.connection.execute(
            "SELECT task_id FROM tasks WHERE skill_id='desktop.window.switch'"
        ).fetchone()
        actions = core.tasks.store.connection.execute(
            "SELECT action FROM permission_audit WHERE task_id=? ORDER BY id", (task["task_id"],)
        ).fetchall()
        assert [str(item[0]) for item in actions] == ["window_switch_confirmation", "execution_gate"]
        assert not adapter.prepare_close()
    finally:
        # This is persistent REALUSE04 storage. Keep UNKNOWN facts for read-only
        # recovery; do not mutate private locks or delete the database to clean up.
        if adapter is not None and not adapter.unresolved:
            adapter.close()
            assert adapter._closed
        if registration is not None:
            registration.close()
        if core is not None:
            core.close()
        for process in processes:
            _cleanup_fixture_process(process)


def test_workspace_runtime_status_is_bound_to_full_registered_target_identity(isolated_app_data_root):
    core, registration = _persistent_session(isolated_app_data_root)
    processes = []
    adapter = None
    try:
        target_ids = _register_two_apps(core, registration)
        processes = [_spawn_window(Path(sys.executable), "A"), _spawn_window(PYTHONW, "B")]
        adapter = WindowSwitchLabAdapter(
            core.tasks, isolated_root=core.isolated_root, fixture=None,
            live_backend=RegisteredApplicationWindowBackend(registration),
            application_adapter=registration, workspace_core=core,
        )
        rows = adapter.refresh_workspace_runtime()
        assert len(rows) == 1
        workspace = rows[0]
        assert workspace["name"] == core.editor.saved.name
        assert workspace["window_count"] in {0, 2}
        assert ("python：窗口可切换" in workspace["application_summary"]
                or "python：进程运行中 · 无可用窗口" in workspace["application_summary"])
        assert ("pythonw：窗口可切换" in workspace["application_summary"]
                or "pythonw：进程运行中 · 无可用窗口" in workspace["application_summary"])
        assert not any({"target_id", "workspace_id", "executable_path", "process_id", "hwnd"} & set(workspace))
        assert set(target_ids) == {int(item["target_id"]) for item in registration.registered_targets}
    finally:
        if adapter is not None:
            adapter.close()
            assert adapter._closed
        registration.close()
        core.close()
        for process in processes:
            _cleanup_fixture_process(process)
