"""Run the reviewed migration CLI through a private Windows ConPTY.

This helper accepts only the synthetic V1 source and fresh LOCALAPPDATA path
created by test_final_batch01.  The child command is fixed to this checkout's
v2/tools/migrate_profile.py; no shell, arbitrary executable, or extra CLI
argument is accepted.
"""
from __future__ import annotations

import ctypes
import json
import os
from pathlib import Path
import re
import secrets
import sys
import tempfile
import time
from ctypes import wintypes


_CONPTY_CLI_BOOTSTRAP = (
    "import runpy,sys; "
    "sys.stdin=open('CONIN$', 'r', encoding='utf-8', buffering=1); "
    "sys.stdout=open('CONOUT$', 'w', encoding='utf-8', buffering=1); "
    "sys.stderr=open('CONOUT$', 'w', encoding='utf-8', buffering=1); "
    "script=sys.argv[1]; sys.argv=[script, *sys.argv[2:]]; "
    "runpy.run_path(script, run_name='__main__')"
)


class COORD(ctypes.Structure):
    _fields_ = [("X", ctypes.c_short), ("Y", ctypes.c_short)]


class STARTUPINFOW(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD), ("lpReserved", wintypes.LPWSTR),
        ("lpDesktop", wintypes.LPWSTR), ("lpTitle", wintypes.LPWSTR),
        ("dwX", wintypes.DWORD), ("dwY", wintypes.DWORD),
        ("dwXSize", wintypes.DWORD), ("dwYSize", wintypes.DWORD),
        ("dwXCountChars", wintypes.DWORD), ("dwYCountChars", wintypes.DWORD),
        ("dwFillAttribute", wintypes.DWORD), ("dwFlags", wintypes.DWORD),
        ("wShowWindow", wintypes.WORD), ("cbReserved2", wintypes.WORD),
        ("lpReserved2", ctypes.POINTER(ctypes.c_ubyte)),
        ("hStdInput", wintypes.HANDLE), ("hStdOutput", wintypes.HANDLE),
        ("hStdError", wintypes.HANDLE),
    ]


class STARTUPINFOEXW(ctypes.Structure):
    _fields_ = [("StartupInfo", STARTUPINFOW), ("lpAttributeList", ctypes.c_void_p)]


class PROCESS_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("hProcess", wintypes.HANDLE), ("hThread", wintypes.HANDLE),
        ("dwProcessId", wintypes.DWORD), ("dwThreadId", wintypes.DWORD),
    ]


def _inside_private_temp(path: Path, temp_root: Path) -> bool:
    try:
        resolved = path.resolve(strict=True)
        if not resolved.is_relative_to(temp_root):
            return False
        current = path
        while True:
            info = current.lstat()
            if current.is_symlink() or getattr(info, "st_file_attributes", 0) & 0x400:
                return False
            if current == temp_root:
                return True
            if current.parent == current:
                return False
            current = current.parent
    except (OSError, ValueError):
        return False


def _environment_block(extra_local_app_data: Path) -> ctypes.Array:
    env = dict(os.environ)
    env.pop("PYTHONPATH", None)
    env["LOCALAPPDATA"] = str(extra_local_app_data)
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    content = "\0".join(f"{key}={value}" for key, value in sorted(env.items(), key=lambda item: item[0].casefold()))
    return ctypes.create_unicode_buffer(content + "\0\0")


def _run_in_conpty(source: Path, local_app_data: Path) -> dict[str, object]:
    if os.name != "nt":
        return {"exit_code": 2, "confirmed": False, "transcript": "Windows ConPTY is unavailable."}
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    handle = wintypes.HANDLE
    size_t = ctypes.c_size_t

    kernel.CreatePipe.argtypes = [ctypes.POINTER(handle), ctypes.POINTER(handle), ctypes.c_void_p, wintypes.DWORD]
    kernel.CreatePipe.restype = wintypes.BOOL
    kernel.CreatePseudoConsole.argtypes = [COORD, handle, handle, wintypes.DWORD, ctypes.POINTER(handle)]
    kernel.CreatePseudoConsole.restype = ctypes.c_long
    kernel.ClosePseudoConsole.argtypes = [handle]
    kernel.ClosePseudoConsole.restype = None
    kernel.CloseHandle.argtypes = [handle]
    kernel.CloseHandle.restype = wintypes.BOOL
    kernel.InitializeProcThreadAttributeList.argtypes = [ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(size_t)]
    kernel.InitializeProcThreadAttributeList.restype = wintypes.BOOL
    kernel.UpdateProcThreadAttribute.argtypes = [ctypes.c_void_p, wintypes.DWORD, size_t, ctypes.c_void_p, size_t, ctypes.c_void_p, ctypes.c_void_p]
    kernel.UpdateProcThreadAttribute.restype = wintypes.BOOL
    kernel.DeleteProcThreadAttributeList.argtypes = [ctypes.c_void_p]
    kernel.DeleteProcThreadAttributeList.restype = None
    kernel.CreateProcessW.argtypes = [
        wintypes.LPCWSTR, wintypes.LPWSTR, ctypes.c_void_p, ctypes.c_void_p,
        wintypes.BOOL, wintypes.DWORD, ctypes.c_void_p, wintypes.LPCWSTR,
        ctypes.POINTER(STARTUPINFOW), ctypes.POINTER(PROCESS_INFORMATION),
    ]
    kernel.CreateProcessW.restype = wintypes.BOOL
    kernel.PeekNamedPipe.argtypes = [handle, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p, ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
    kernel.PeekNamedPipe.restype = wintypes.BOOL
    kernel.ReadFile.argtypes = [handle, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
    kernel.ReadFile.restype = wintypes.BOOL
    kernel.WriteFile.argtypes = [handle, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
    kernel.WriteFile.restype = wintypes.BOOL
    kernel.WaitForSingleObject.argtypes = [handle, wintypes.DWORD]
    kernel.WaitForSingleObject.restype = wintypes.DWORD
    kernel.GetExitCodeProcess.argtypes = [handle, ctypes.POINTER(wintypes.DWORD)]
    kernel.GetExitCodeProcess.restype = wintypes.BOOL
    kernel.TerminateProcess.argtypes = [handle, wintypes.UINT]
    kernel.TerminateProcess.restype = wintypes.BOOL

    def check(ok: object, label: str) -> None:
        if not ok:
            raise OSError(label)

    handles: list[object] = []
    pseudoconsole = None
    attributes = None
    process_info = PROCESS_INFORMATION()
    confirmed = False
    output = bytearray()
    try:
        input_read, input_write = handle(), handle()
        output_read, output_write = handle(), handle()
        check(kernel.CreatePipe(ctypes.byref(input_read), ctypes.byref(input_write), None, 0), "input pipe")
        handles.extend((input_read, input_write))
        check(kernel.CreatePipe(ctypes.byref(output_read), ctypes.byref(output_write), None, 0), "output pipe")
        handles.extend((output_read, output_write))
        pseudoconsole = handle()
        result = kernel.CreatePseudoConsole(COORD(120, 32), input_read, output_write, 0, ctypes.byref(pseudoconsole))
        if result < 0:
            raise OSError("pseudo console")

        required = size_t(0)
        kernel.InitializeProcThreadAttributeList(None, 1, 0, ctypes.byref(required))
        attributes = ctypes.create_string_buffer(required.value)
        check(kernel.InitializeProcThreadAttributeList(attributes, 1, 0, ctypes.byref(required)), "attribute list")
        check(kernel.UpdateProcThreadAttribute(
            attributes, 0, size_t(0x00020016), pseudoconsole,
            ctypes.sizeof(pseudoconsole), None, None,
        ), "pseudoconsole attribute")

        repository_root = Path(__file__).resolve().parents[4]
        migration_script = repository_root / "v2" / "tools" / "migrate_profile.py"
        command = subprocess_list2cmdline([
            sys.executable, "-B", "-c", _CONPTY_CLI_BOOTSTRAP,
            str(migration_script), str(source),
        ])
        startup = STARTUPINFOEXW()
        startup.StartupInfo.cb = ctypes.sizeof(STARTUPINFOEXW)
        startup.lpAttributeList = ctypes.cast(attributes, ctypes.c_void_p)
        info = PROCESS_INFORMATION()
        env = _environment_block(local_app_data)
        check(kernel.CreateProcessW(
            sys.executable, ctypes.create_unicode_buffer(command), None, None, False,
            0x00080000 | 0x00000400, ctypes.cast(env, ctypes.c_void_p),
            str(repository_root), ctypes.byref(startup.StartupInfo), ctypes.byref(info),
        ), "migration child")
        # Microsoft ConPTY guidance closes the host-side peer handles only after
        # CreateProcess has attached the client to the pseudoconsole.
        kernel.CloseHandle(input_read)
        kernel.CloseHandle(output_write)
        handles.remove(input_read)
        handles.remove(output_write)
        process_info = info
        handles.extend((info.hProcess, info.hThread))
        kernel.CloseHandle(info.hThread)
        handles.remove(info.hThread)
        deadline = time.monotonic() + 40
        phrase_sent = False
        while time.monotonic() < deadline:
            available = wintypes.DWORD(0)
            if kernel.PeekNamedPipe(output_read, None, 0, None, ctypes.byref(available), None) and available.value:
                chunk = (ctypes.c_ubyte * min(available.value, 4096))()
                read = wintypes.DWORD(0)
                if kernel.ReadFile(output_read, chunk, len(chunk), ctypes.byref(read), None) and read.value:
                    output.extend(bytes(chunk[:read.value]))
            transcript = output.decode("utf-8", errors="replace")
            match = re.search(r"一次性确认短语：\s*(迁移\s+[A-Za-z0-9_-]+)", transcript)
            if match and not phrase_sent:
                data = (match.group(1) + "\r").encode("utf-8")
                written = wintypes.DWORD(0)
                check(kernel.WriteFile(input_write, data, len(data), ctypes.byref(written), None), "confirmation input")
                if written.value != len(data):
                    raise OSError("short confirmation write")
                phrase_sent = True
            wait_result = kernel.WaitForSingleObject(info.hProcess, 50)
            if wait_result == 0:
                time.sleep(0.1)
                available = wintypes.DWORD(0)
                if kernel.PeekNamedPipe(output_read, None, 0, None, ctypes.byref(available), None) and available.value:
                    chunk = (ctypes.c_ubyte * min(available.value, 4096))()
                    read = wintypes.DWORD(0)
                    if kernel.ReadFile(output_read, chunk, len(chunk), ctypes.byref(read), None) and read.value:
                        output.extend(bytes(chunk[:read.value]))
                code = wintypes.DWORD(1)
                check(kernel.GetExitCodeProcess(info.hProcess, ctypes.byref(code)), "exit code")
                transcript = output.decode("utf-8", errors="replace")
                return {"exit_code": int(code.value), "confirmed": phrase_sent, "transcript": transcript}
            if wait_result != 0x00000102:
                raise OSError("process wait")
        kernel.TerminateProcess(info.hProcess, 124)
        kernel.WaitForSingleObject(info.hProcess, 5000)
        return {"exit_code": 124, "confirmed": phrase_sent,
                "transcript": output.decode("utf-8", errors="replace")}
    finally:
        if attributes is not None:
            kernel.DeleteProcThreadAttributeList(attributes)
        if pseudoconsole:
            kernel.ClosePseudoConsole(pseudoconsole)
        for item in reversed(handles):
            try:
                kernel.CloseHandle(item)
            except Exception:
                pass


def subprocess_list2cmdline(arguments: list[str]) -> str:
    import subprocess
    return subprocess.list2cmdline(arguments)


def main(argv: list[str]) -> int:
    if len(argv) != 3 or os.name != "nt":
        return 2
    source, local_app_data = Path(argv[0]), Path(argv[1])
    marker = argv[2]
    temp_root = Path(tempfile.gettempdir()).resolve(strict=True)
    try:
        source_root = source.parent.resolve(strict=True)
        local_root = local_app_data.parent.resolve(strict=True)
        marker_path = source_root / ".final-batch01-cli-source-marker"
        if (source_root != local_root or source_root.parent != temp_root
                or not source_root.name.startswith("b01-")
                or source.name != "selected-v1" or local_app_data.name != "local-app-data"
                or not re.fullmatch(r"[0-9a-f]{48}", marker)
                or marker_path.read_text(encoding="ascii") != marker
                or not _inside_private_temp(source, temp_root)
                or not _inside_private_temp(local_app_data, temp_root)):
            return 2
    except (OSError, ValueError):
        return 2
    result = _run_in_conpty(source.resolve(strict=True), local_app_data.resolve(strict=True))
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0 if result["exit_code"] == 0 and result["confirmed"] else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
