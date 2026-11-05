"""Read-only Windows token precheck for the isolated rename UAT."""

from __future__ import annotations

import ctypes
import json
import sys
from ctypes import wintypes


TOKEN_QUERY = 0x0008
TOKEN_ELEVATION = 20
TOKEN_INTEGRITY_LEVEL = 25
TOKEN_IS_APP_CONTAINER = 29
WIN_BUILTIN_ADMINISTRATORS_SID = 26


class SidAndAttributes(ctypes.Structure):
    _fields_ = [("sid", ctypes.c_void_p), ("attributes", wintypes.DWORD)]


def _token_value(advapi32, token, information_class: int, value_type):
    value = value_type()
    returned = wintypes.DWORD()
    if not advapi32.GetTokenInformation(
        token, information_class, ctypes.byref(value), ctypes.sizeof(value),
        ctypes.byref(returned),
    ):
        raise ctypes.WinError(ctypes.get_last_error())
    return value.value


def main() -> int:
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    advapi32.OpenProcessToken.argtypes = [
        wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE),
    ]
    advapi32.OpenProcessToken.restype = wintypes.BOOL
    advapi32.GetTokenInformation.argtypes = [
        wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD),
    ]
    advapi32.GetTokenInformation.restype = wintypes.BOOL
    advapi32.CreateWellKnownSid.argtypes = [
        ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(wintypes.DWORD),
    ]
    advapi32.CreateWellKnownSid.restype = wintypes.BOOL
    advapi32.CheckTokenMembership.argtypes = [
        wintypes.HANDLE, ctypes.c_void_p, ctypes.POINTER(wintypes.BOOL),
    ]
    advapi32.CheckTokenMembership.restype = wintypes.BOOL
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL
    token = wintypes.HANDLE()
    if not advapi32.OpenProcessToken(kernel32.GetCurrentProcess(), TOKEN_QUERY, ctypes.byref(token)):
        raise ctypes.WinError(ctypes.get_last_error())

    is_app_container = bool(_token_value(advapi32, token, TOKEN_IS_APP_CONTAINER, wintypes.BOOL))
    is_elevated = bool(_token_value(advapi32, token, TOKEN_ELEVATION, wintypes.DWORD))
    is_admin_member = None
    if not is_app_container:
        sid_buffer = ctypes.create_string_buffer(68)
        sid_size = wintypes.DWORD(len(sid_buffer))
        if not advapi32.CreateWellKnownSid(
            WIN_BUILTIN_ADMINISTRATORS_SID, None, sid_buffer, ctypes.byref(sid_size),
        ):
            raise ctypes.WinError(ctypes.get_last_error())
        member = wintypes.BOOL()
        if not advapi32.CheckTokenMembership(
            token, ctypes.cast(sid_buffer, ctypes.c_void_p), ctypes.byref(member),
        ):
            raise ctypes.WinError(ctypes.get_last_error())
        is_admin_member = bool(member.value)

    needed = wintypes.DWORD()
    advapi32.GetTokenInformation(token, TOKEN_INTEGRITY_LEVEL, None, 0, ctypes.byref(needed))
    if not needed.value:
        raise ctypes.WinError(ctypes.get_last_error())
    integrity_buffer = ctypes.create_string_buffer(needed.value)
    if not advapi32.GetTokenInformation(
        token, TOKEN_INTEGRITY_LEVEL, integrity_buffer, needed.value, ctypes.byref(needed),
    ):
        raise ctypes.WinError(ctypes.get_last_error())
    sid = SidAndAttributes.from_buffer(integrity_buffer).sid
    advapi32.GetSidSubAuthorityCount.argtypes = [ctypes.c_void_p]
    advapi32.GetSidSubAuthorityCount.restype = ctypes.POINTER(ctypes.c_ubyte)
    advapi32.GetSidSubAuthority.argtypes = [ctypes.c_void_p, wintypes.DWORD]
    advapi32.GetSidSubAuthority.restype = ctypes.POINTER(wintypes.DWORD)
    count = int(advapi32.GetSidSubAuthorityCount(sid).contents.value)
    integrity_rid = int(advapi32.GetSidSubAuthority(sid, count - 1).contents.value)
    kernel32.CloseHandle(token)
    eligible_process = (
        not is_app_container and not is_elevated and is_admin_member is False
        and 0x2000 <= integrity_rid < 0x3000
    )
    print(json.dumps({
        "is_app_container": is_app_container,
        "is_elevated": is_elevated,
        "is_administrator_member": is_admin_member,
        "integrity_rid": f"0x{integrity_rid:04X}",
        "eligible_process_token": eligible_process,
        "account_type_must_also_be_confirmed_in_windows_settings": True,
    }, ensure_ascii=False, sort_keys=True))
    return 0 if eligible_process else 2


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except OSError as exc:
        print(json.dumps({"token_check_error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        raise SystemExit(3)
