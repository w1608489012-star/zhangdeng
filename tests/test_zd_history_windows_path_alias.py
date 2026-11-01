from __future__ import annotations

import ctypes
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import pytest

import super_brain.windowing as windowing


def _workspace(target_path: str) -> dict[str, object]:
    return {
        "workspace_id": "synthetic-workspace",
        "name": "Synthetic workspace",
        "items": [{
            "target_type": "application",
            "display_name": "Synthetic app",
            "target_path": target_path,
        }],
    }


def _listing(executable_path: str) -> windowing.WindowListing:
    info = windowing.WindowInfo(
        windowing.WindowIdentity(11, 22, 33, 44, executable_path, "SyntheticWindow"),
        "Synthetic app", "", False, True, "",
    )
    return windowing.WindowListing((info,))


def test_windows_file_identity_matches_short_and_long_aliases_for_status_only():
    short_path = r"C:\Users\RUNNER~1\AppData\Local\Temp\Synthetic.exe"
    long_path = r"C:\Users\runneradmin\AppData\Local\Temp\Synthetic.exe"
    with patch.object(windowing.sys, "platform", "win32"), patch.object(
        windowing.os.path, "samefile", return_value=True,
    ) as samefile:
        statuses = windowing.match_workspace_windows([_workspace(short_path)], _listing(long_path))

    assert statuses[0].status == "present"
    assert statuses[0].windows[0].identity.executable_path == long_path
    samefile.assert_called_once_with(short_path, long_path)


def test_windows_unresolvable_alias_reports_unknown_instead_of_false_not_found():
    short_path = r"C:\Users\RUNNER~1\AppData\Local\Temp\Missing.exe"
    long_path = r"C:\Users\runneradmin\AppData\Local\Temp\Missing.exe"
    with patch.object(windowing.sys, "platform", "win32"), patch.object(
        windowing.os.path, "samefile", side_effect=PermissionError("synthetic"),
    ):
        statuses = windowing.match_workspace_windows([_workspace(short_path)], _listing(long_path))

    assert statuses[0].status == "unknown"


def test_windows_missing_registered_path_is_not_found_after_complete_listing():
    missing_path = r"C:\Apps\Missing.exe"
    unrelated_path = r"C:\Other\Editor.exe"
    with patch.object(windowing.sys, "platform", "win32"), patch.object(
        windowing.os.path, "samefile", side_effect=FileNotFoundError("synthetic"),
    ):
        statuses = windowing.match_workspace_windows(
            [_workspace(missing_path)], _listing(unrelated_path),
        )

    assert statuses[0].status == "not_found"


@pytest.mark.skipif(sys.platform != "win32", reason="requires Windows 8.3 path API")
def test_real_windows_short_path_alias_matches_without_starting_executable():
    with TemporaryDirectory(prefix="Zhangdeng Synthetic Window Alias ") as temporary:
        long_path = Path(temporary) / "Synthetic Registered Editor.exe"
        long_path.write_bytes(b"synthetic path identity fixture; never executed")

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        get_short_path = kernel32.GetShortPathNameW
        get_short_path.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint]
        get_short_path.restype = ctypes.c_uint
        buffer = ctypes.create_unicode_buffer(32768)
        length = get_short_path(str(long_path), buffer, len(buffer))
        if not length or buffer.value.casefold() == str(long_path).casefold():
            pytest.skip("8.3 alias generation is unavailable on this test volume")

        short_path = buffer.value
        assert Path(short_path).exists()
        assert Path(short_path).samefile(long_path)
        statuses = windowing.match_workspace_windows([_workspace(short_path)], _listing(str(long_path)))

    assert statuses[0].status == "present"
    assert statuses[0].windows[0].identity.executable_path == str(long_path)

