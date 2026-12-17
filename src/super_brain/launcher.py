"""Direct Windows executable launch API; no command shell is involved."""

from __future__ import annotations

import ctypes
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from .permissions import (
    AuthorizedApplicationLaunch,
    PermissionDenied,
    is_valid_application_launch_authorization,
)


@dataclass(frozen=True)
class LaunchOutcome:
    request_accepted: bool
    process_confirmed_running: bool
    process_id: int | None
    detail: str
    exit_code: int | None = None


class ApplicationLauncher(Protocol):
    def launch(self, authorization: AuthorizedApplicationLaunch) -> LaunchOutcome: ...


class WindowsApplicationLauncher:
    """Starts a registered executable via CreateProcessW and observes its initial state."""

    _WAIT_OBJECT_0 = 0
    _WAIT_TIMEOUT = 258
    _STILL_ACTIVE = 259

    def __init__(self, observation_milliseconds: int = 250) -> None:
        if not 50 <= observation_milliseconds <= 2000:
            raise ValueError("observation_milliseconds must be between 50 and 2000")
        self.observation_milliseconds = observation_milliseconds

    def launch(self, authorization: AuthorizedApplicationLaunch) -> LaunchOutcome:
        if not isinstance(authorization, AuthorizedApplicationLaunch):
            raise PermissionDenied("启动器只接受统一权限服务签发的启动授权")
        if not is_valid_application_launch_authorization(authorization):
            raise PermissionDenied("启动器拒绝未完成本次确认的操作")
        if sys.platform != "win32":
            raise OSError("应用启动真实执行仅支持 Windows；当前环境未执行系统启动操作")
        executable = Path(authorization.application.executable_path)
        if not executable.is_absolute() or executable.suffix.casefold() != ".exe":
            raise OSError("启动目标必须是登记过的绝对路径 .exe 文件")

        from ctypes import wintypes

        class StartupInfo(ctypes.Structure):
            _fields_ = [
                ("cb", wintypes.DWORD),
                ("lpReserved", wintypes.LPWSTR),
                ("lpDesktop", wintypes.LPWSTR),
                ("lpTitle", wintypes.LPWSTR),
                ("dwX", wintypes.DWORD),
                ("dwY", wintypes.DWORD),
                ("dwXSize", wintypes.DWORD),
                ("dwYSize", wintypes.DWORD),
                ("dwXCountChars", wintypes.DWORD),
                ("dwYCountChars", wintypes.DWORD),
                ("dwFillAttribute", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD),
                ("wShowWindow", wintypes.WORD),
                ("cbReserved2", wintypes.WORD),
                ("lpReserved2", ctypes.POINTER(ctypes.c_ubyte)),
                ("hStdInput", wintypes.HANDLE),
                ("hStdOutput", wintypes.HANDLE),
                ("hStdError", wintypes.HANDLE),
            ]

        class ProcessInformation(ctypes.Structure):
            _fields_ = [
                ("hProcess", wintypes.HANDLE),
                ("hThread", wintypes.HANDLE),
                ("dwProcessId", wintypes.DWORD),
                ("dwThreadId", wintypes.DWORD),
            ]

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        create_process = kernel32.CreateProcessW
        create_process.argtypes = [
            wintypes.LPCWSTR, wintypes.LPWSTR, ctypes.c_void_p, ctypes.c_void_p,
            wintypes.BOOL, wintypes.DWORD, ctypes.c_void_p, wintypes.LPCWSTR,
            ctypes.POINTER(StartupInfo), ctypes.POINTER(ProcessInformation),
        ]
        create_process.restype = wintypes.BOOL
        wait_for_single_object = kernel32.WaitForSingleObject
        wait_for_single_object.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        wait_for_single_object.restype = wintypes.DWORD
        get_exit_code = kernel32.GetExitCodeProcess
        get_exit_code.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
        get_exit_code.restype = wintypes.BOOL
        close_handle = kernel32.CloseHandle
        close_handle.argtypes = [wintypes.HANDLE]
        close_handle.restype = wintypes.BOOL

        startup = StartupInfo()
        startup.cb = ctypes.sizeof(StartupInfo)
        process = ProcessInformation()
        created = create_process(
            str(executable), None, None, None, False, 0, None,
            str(executable.parent), ctypes.byref(startup), ctypes.byref(process),
        )
        if not created:
            error_code = ctypes.get_last_error()
            raise OSError(error_code, ctypes.FormatError(error_code), str(executable))

        try:
            wait_result = int(wait_for_single_object(process.hProcess, self.observation_milliseconds))
            exit_code_value = wintypes.DWORD()
            got_exit_code = bool(get_exit_code(process.hProcess, ctypes.byref(exit_code_value)))
            if wait_result == self._WAIT_TIMEOUT and got_exit_code and exit_code_value.value == self._STILL_ACTIVE:
                return LaunchOutcome(
                    True, True, int(process.dwProcessId),
                    "启动请求已发起；进程在初次观察时仍运行。",
                )
            if wait_result == self._WAIT_OBJECT_0 and got_exit_code:
                return LaunchOutcome(
                    True, False, int(process.dwProcessId),
                    "启动请求已发起；目标进程已退出，不能确认其仍在运行。",
                    int(exit_code_value.value),
                )
            return LaunchOutcome(
                True, False, int(process.dwProcessId),
                "启动请求已发起；系统未能确认目标进程当前仍在运行。",
                int(exit_code_value.value) if got_exit_code else None,
            )
        finally:
            close_handle(process.hThread)
            close_handle(process.hProcess)
