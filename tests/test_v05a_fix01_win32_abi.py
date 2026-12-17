from __future__ import annotations

import ctypes
from ctypes import wintypes
import unittest
from unittest import mock

from super_brain.windowing import WindowsWindowBackend


class FakeFunction:
    def __init__(self) -> None:
        self.argtypes = None
        self.restype = None


class FakeDLL:
    def __init__(self, missing: set[str] | None = None) -> None:
        self.functions: dict[str, FakeFunction] = {}
        self.missing = missing or set()

    def __getattr__(self, name: str) -> FakeFunction:
        if name in self.missing:
            raise AttributeError(name)
        if name not in self.functions:
            self.functions[name] = FakeFunction()
        return self.functions[name]


def configured_backend(*, missing_user32: set[str] | None = None,
                       missing_dwm: set[str] | None = None) -> WindowsWindowBackend:
    backend = object.__new__(WindowsWindowBackend)
    backend._available = True
    backend._ctypes = ctypes
    backend._wintypes = wintypes
    backend._wnd_enum_proc = ctypes.c_void_p
    backend._user32 = FakeDLL(missing_user32)
    backend._kernel32 = FakeDLL()
    backend._dwmapi = FakeDLL(missing_dwm)
    backend._configure_apis()
    return backend


class Win32RegistrationTests(unittest.TestCase):
    def test_dwm_hresult_uses_defined_signed_32_bit_type(self) -> None:
        backend = configured_backend()
        result_type = backend._dwmapi.DwmGetWindowAttribute.restype
        self.assertIs(result_type, ctypes.c_int32)
        self.assertEqual(ctypes.sizeof(result_type), 4)
        self.assertEqual(result_type(-1).value, -1)

    def test_constructor_initializes_all_apis_when_dwm_is_present(self) -> None:
        libraries = {
            "user32": FakeDLL(),
            "kernel32": FakeDLL(),
            "dwmapi": FakeDLL(),
        }
        with mock.patch("super_brain.windowing.sys.platform", "win32"), \
             mock.patch.object(ctypes, "WinDLL", create=True,
                               side_effect=lambda name, **_kwargs: libraries[name]), \
             mock.patch.object(ctypes, "WINFUNCTYPE", create=True,
                               new=lambda *_args: ctypes.c_void_p):
            backend = WindowsWindowBackend()
        self.assertTrue(backend._available)
        self.assertIs(backend._dwmapi, libraries["dwmapi"])
        self.assertIs(backend._dwmapi.DwmGetWindowAttribute.restype, ctypes.c_int32)

    def test_constructor_degrades_when_dwm_library_cannot_be_loaded(self) -> None:
        libraries = {"user32": FakeDLL(), "kernel32": FakeDLL()}

        def load_library(name: str, **_kwargs):
            if name == "dwmapi":
                raise OSError("optional DWM library unavailable")
            return libraries[name]

        with mock.patch("super_brain.windowing.sys.platform", "win32"), \
             mock.patch.object(ctypes, "WinDLL", create=True, side_effect=load_library), \
             mock.patch.object(ctypes, "WINFUNCTYPE", create=True,
                               new=lambda *_args: ctypes.c_void_p):
            backend = WindowsWindowBackend()
        self.assertTrue(backend._available)
        self.assertIsNone(backend._dwmapi)
        self.assertFalse(backend._is_cloaked(123))

    def test_missing_optional_dwm_entry_point_degrades_safely(self) -> None:
        backend = configured_backend(missing_dwm={"DwmGetWindowAttribute"})
        self.assertIsNone(backend._dwmapi)
        self.assertFalse(backend._is_cloaked(123))

    def test_pointer_and_process_api_declarations_match_win32_abi_widths(self) -> None:
        backend = configured_backend(missing_user32={"GetWindowLongPtrW"})
        self.assertIs(backend._get_window_long_ptr,
                      backend._user32.functions["GetWindowLongW"])
        self.assertIs(backend._get_window_long_ptr.restype, ctypes.c_ssize_t)
        self.assertEqual(ctypes.sizeof(ctypes.c_ssize_t), ctypes.sizeof(ctypes.c_void_p))

        filetime = backend._FILETIME
        self.assertEqual(ctypes.sizeof(filetime), 8)
        self.assertEqual(filetime.dwHighDateTime.offset, 4)
        self.assertEqual(backend._kernel32.QueryFullProcessImageNameW.argtypes, [
            wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, wintypes.LPDWORD,
        ])
        self.assertIs(backend._kernel32.QueryFullProcessImageNameW.restype, wintypes.BOOL)
        self.assertEqual(backend._kernel32.GetProcessTimes.argtypes, [
            wintypes.HANDLE, ctypes.POINTER(filetime), ctypes.POINTER(filetime),
            ctypes.POINTER(filetime), ctypes.POINTER(filetime),
        ])
        self.assertIs(backend._kernel32.GetProcessTimes.restype, wintypes.BOOL)

    def test_all_required_win32_api_signatures_are_registered(self) -> None:
        backend = configured_backend()
        user32, kernel32 = backend._user32, backend._kernel32
        hwnd_bool = [wintypes.HWND]
        for name in ("IsWindow", "IsWindowVisible", "IsWindowEnabled", "IsIconic"):
            self.assertEqual(getattr(user32, name).argtypes, hwnd_bool, name)
            self.assertIs(getattr(user32, name).restype, wintypes.BOOL, name)
        expected_user32 = {
            "EnumWindows": ([ctypes.c_void_p, wintypes.LPARAM], wintypes.BOOL),
            "GetWindowThreadProcessId": ([wintypes.HWND, wintypes.LPDWORD], wintypes.DWORD),
            "GetWindow": ([wintypes.HWND, wintypes.UINT], wintypes.HWND),
            "GetWindowTextLengthW": ([wintypes.HWND], ctypes.c_int),
            "GetWindowTextW": ([wintypes.HWND, wintypes.LPWSTR, ctypes.c_int], ctypes.c_int),
            "GetClassNameW": ([wintypes.HWND, wintypes.LPWSTR, ctypes.c_int], ctypes.c_int),
            "GetWindowLongPtrW": ([wintypes.HWND, ctypes.c_int], ctypes.c_ssize_t),
            "ShowWindow": ([wintypes.HWND, ctypes.c_int], wintypes.BOOL),
            "SetForegroundWindow": ([wintypes.HWND], wintypes.BOOL),
            "GetForegroundWindow": ([], wintypes.HWND),
        }
        for name, (argtypes, restype) in expected_user32.items():
            function = getattr(user32, name)
            self.assertEqual(function.argtypes, argtypes, name)
            self.assertIs(function.restype, restype, name)

        expected_kernel32 = {
            "OpenProcess": ([wintypes.DWORD, wintypes.BOOL, wintypes.DWORD], wintypes.HANDLE),
            "QueryFullProcessImageNameW": ([
                wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, wintypes.LPDWORD,
            ], wintypes.BOOL),
            "CloseHandle": ([wintypes.HANDLE], wintypes.BOOL),
            "GetProcessTimes": ([
                wintypes.HANDLE, ctypes.POINTER(backend._FILETIME),
                ctypes.POINTER(backend._FILETIME), ctypes.POINTER(backend._FILETIME),
                ctypes.POINTER(backend._FILETIME),
            ], wintypes.BOOL),
        }
        for name, (argtypes, restype) in expected_kernel32.items():
            function = getattr(kernel32, name)
            self.assertEqual(function.argtypes, argtypes, name)
            self.assertIs(function.restype, restype, name)
        self.assertEqual(backend._dwmapi.DwmGetWindowAttribute.argtypes, [
            wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD,
        ])
        self.assertIs(backend._dwmapi.DwmGetWindowAttribute.restype, ctypes.c_int32)


if __name__ == "__main__":
    unittest.main()
