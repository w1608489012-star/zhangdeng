"""Pinned, harmless Win32 test window used only by the EE01 REALUSE05 scope."""
from __future__ import annotations

import ctypes
from ctypes import wintypes
import sys


def main() -> int:
    if len(sys.argv) != 3 or sys.argv[1] != "--window-fixture" or sys.argv[2] not in {"A", "B"}:
        return 2
    label = sys.argv[2]
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    # ctypes.wintypes does not define LRESULT on all supported Python builds;
    # it is pointer-sized signed integer on both 32-bit and 64-bit Windows.
    lresult = ctypes.c_ssize_t
    wndproc_type = ctypes.WINFUNCTYPE(
        lresult, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM,
    )

    class WNDCLASSW(ctypes.Structure):
        _fields_ = [
            ("style", wintypes.UINT),
            ("lpfnWndProc", wndproc_type),
            ("cbClsExtra", ctypes.c_int),
            ("cbWndExtra", ctypes.c_int),
            ("hInstance", wintypes.HINSTANCE),
            ("hIcon", wintypes.HANDLE),
            ("hCursor", wintypes.HANDLE),
            ("hbrBackground", wintypes.HANDLE),
            ("lpszMenuName", wintypes.LPCWSTR),
            ("lpszClassName", wintypes.LPCWSTR),
        ]

    WM_CLOSE, WM_DESTROY, WS_OVERLAPPEDWINDOW = 0x0010, 0x0002, 0x00CF0000
    user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.DefWindowProcW.restype = lresult
    user32.DestroyWindow.argtypes = [wintypes.HWND]
    user32.DestroyWindow.restype = wintypes.BOOL
    user32.PostQuitMessage.argtypes = [ctypes.c_int]
    user32.RegisterClassW.argtypes = [ctypes.POINTER(WNDCLASSW)]
    user32.RegisterClassW.restype = wintypes.ATOM
    user32.CreateWindowExW.argtypes = [
        wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
        ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
        wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, ctypes.c_void_p,
    ]
    user32.CreateWindowExW.restype = wintypes.HWND
    user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.UpdateWindow.argtypes = [wintypes.HWND]
    user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
    user32.GetMessageW.restype = ctypes.c_int
    user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
    user32.FindWindowW.restype = wintypes.HWND
    kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
    kernel32.GetModuleHandleW.restype = wintypes.HMODULE

    @wndproc_type
    def window_proc(hwnd, message, wparam, lparam):
        if message == WM_CLOSE:
            user32.DestroyWindow(hwnd)
            return 0
        if message == WM_DESTROY:
            user32.PostQuitMessage(0)
            return 0
        return user32.DefWindowProcW(hwnd, message, wparam, lparam)

    class_name = f"ZhangdengRealuse05Fixture{label}"
    instance = kernel32.GetModuleHandleW(None)
    definition = WNDCLASSW(
        0, window_proc, 0, 0, instance, None, None, None, None, class_name,
    )
    if not user32.RegisterClassW(ctypes.byref(definition)):
        print(f"REGISTER_CLASS_FAILED:{ctypes.get_last_error()}", flush=True)
        return 3
    title = f"Zhangdeng REALUSE05 控制测试窗口 {label}"
    hwnd = user32.CreateWindowExW(
        0, class_name, title, WS_OVERLAPPEDWINDOW,
        80 + (label == "B") * 60, 80 + (label == "B") * 60, 640, 420,
        None, None, instance, None,
    )
    if not hwnd:
        print(f"CREATE_WINDOW_FAILED:{ctypes.get_last_error()}", flush=True)
        return 4
    user32.ShowWindow(hwnd, 5)
    user32.UpdateWindow(hwnd)
    found = user32.FindWindowW(class_name, None)
    print(f"READY:{int(hwnd)}:{int(found or 0)}:{label}", flush=True)
    message = wintypes.MSG()
    while True:
        status = int(user32.GetMessageW(ctypes.byref(message), None, 0, 0))
        if status <= 0:
            break
        user32.TranslateMessage(ctypes.byref(message))
        user32.DispatchMessageW(ctypes.byref(message))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
