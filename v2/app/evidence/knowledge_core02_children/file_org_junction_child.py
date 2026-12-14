"""Create one fixed NTFS Junction inside a marked TG01 native test root.

This helper has no shell or arbitrary path interface. It is intended only for
the unapproved native candidate suite and never removes objects on failure.
"""
from __future__ import annotations

import argparse
import ctypes
from ctypes import wintypes
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import sys

EXIT_CREATED = 0
EXIT_ENV_UNSUPPORTED = 20
EXIT_REFUSED = 64
EXIT_HELPER_ERROR = 70

FILE_ATTRIBUTE_DIRECTORY = 0x10
FILE_ATTRIBUTE_REPARSE_POINT = 0x400
FILE_READ_ATTRIBUTES = 0x80
FILE_WRITE_ATTRIBUTES = 0x100
FILE_SHARE_READ = 0x1
FILE_SHARE_WRITE = 0x2
OPEN_EXISTING = 3
FILE_FLAG_OPEN_REPARSE_POINT = 0x00200000
FILE_FLAG_BACKUP_SEMANTICS = 0x02000000
FSCTL_SET_REPARSE_POINT = 0x000900A4
FSCTL_GET_REPARSE_POINT = 0x000900A8
IO_REPARSE_TAG_MOUNT_POINT = 0xA0000003
FILE_ID_INFO_CLASS = 18
ERROR_INVALID_FUNCTION = 1
ERROR_NOT_SUPPORTED = 50

PLACEMENTS = {"root", "intermediate", "leaf-parent", "destination-category"}
PROFILE_SUFFIX = re.compile(r"^[0-9a-f]{32}$")
EXPECTED_CANDIDATE_FILES = {
    "candidate/native_tests/test_file_organization_native_windows_candidate.py",
    "candidate/native_tests/native_support.py",
    "candidate/helpers/file_org_native_crash_child.py",
    "candidate/helpers/file_org_junction_child.py",
    "candidate/contracts/product_source_pins.json",
}
FORMAL_CANDIDATE_FILES = {
    "v2/app/tests/file_organization_native/test_file_organization_native_windows_candidate.py",
    "v2/app/tests/file_organization_native/native_support.py",
    "v2/app/evidence/knowledge_core02_children/file_org_native_crash_child.py",
    "v2/app/evidence/knowledge_core02_children/file_org_junction_child.py",
    "v2/app/evidence/knowledge_core02_children/product_source_pins.json",
}


class Refused(Exception):
    pass


class EnvironmentUnsupported(Exception):
    pass


class HelperFailure(Exception):
    pass


def _inside(path: Path, root: Path) -> bool:
    try:
        return os.path.commonpath((os.path.abspath(str(path)), os.path.abspath(str(root)))).casefold() == \
            os.path.abspath(str(root)).casefold()
    except (OSError, ValueError):
        return False


def _reparse(path: Path) -> bool:
    info = path.lstat()
    return path.is_symlink() or bool(getattr(info, "st_file_attributes", 0) & FILE_ATTRIBUTE_REPARSE_POINT)


def _assert_no_reparse_ancestry(path: Path) -> None:
    current = Path(os.path.abspath(str(path)))
    while True:
        if _reparse(current):
            raise Refused(f"reparse point in synthetic path ancestry: {current}")
        if current.parent == current:
            return
        current = current.parent


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _source_bundle() -> tuple[Path, Path, Path, dict[str, str], bool]:
    source_root = Path(os.environ.get("ZD_TG01_NATIVE_SOURCE_ROOT", "")).absolute()
    source_map = json.loads(os.environ.get("ZD_TG01_NATIVE_SOURCE_SHA256_JSON", "{}"))
    if not source_root.is_dir() or not isinstance(source_map, dict):
        raise Refused("fixed candidate source root or hash map is unavailable")
    formal_layout = set(source_map) == FORMAL_CANDIDATE_FILES
    if not formal_layout and set(source_map) != EXPECTED_CANDIDATE_FILES:
        raise Refused("candidate source hash map differs from the fixed candidate or formal layout")
    if formal_layout and os.path.normcase(str(source_root)) != os.path.normcase(
            r"D:\codex\zhangdeng-final-batch05-layout-redesign-implement01"):
        raise Refused("formal source root is not the approved product checkout")
    helper_rel = ("v2/app/evidence/knowledge_core02_children/file_org_junction_child.py"
                  if formal_layout else "candidate/helpers/file_org_junction_child.py")
    native_test_rel = ("v2/app/tests/file_organization_native"
                       if formal_layout else "candidate/native_tests")
    manifest_rel = ("v2/app/evidence/knowledge_core02_children/product_source_pins.json"
                    if formal_layout else "candidate/contracts/product_source_pins.json")
    try:
        if Path(__file__).resolve() != (source_root / Path(*helper_rel.split("/"))).resolve():
            raise Refused("junction helper is not at its exact approved source path")
    except OSError as exc:
        raise Refused("junction helper source path cannot be resolved") from exc
    manifest_path = source_root / Path(*manifest_rel.split("/"))
    if not manifest_path.is_file() or _reparse(manifest_path):
        raise Refused("fixed product source pin manifest is missing or redirected")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    product = manifest.get("product", {})
    repo = Path(str(product.get("repository", ""))).absolute()
    if os.path.normcase(os.path.abspath(str(repo))) != os.path.normcase(
            r"D:\codex\zhangdeng-final-batch05-layout-redesign-implement01"):
        raise Refused("product repository identity path does not match the approved baseline")
    expected_product = {
        "branch": "v2-final-batch05-layout-redesign-implement01",
        "commit": "bd95b204bd07f3ff225e1f6ab881805b7fc9f3f8",
        "tree": "25fa3bf5b5d0da25950f49086d28e1ea5d0e76ea",
        "parent": "cc6a42ac2105b95cbec4724f590dc262d2968141",
        "app_tree": "eb2eeafba489b27647fdec42fa2ce5938899efdd",
        "repository": str(repo).replace("\\", "/"),
    }
    if product != expected_product:
        raise Refused("fixed product Git identity manifest differs from the approved baseline")
    expected = manifest.get("source_sha256", {})
    if not isinstance(expected, dict) or len(expected) != 6:
        raise Refused("fixed product source pin manifest is incomplete")
    for relative, digest in expected.items():
        if not re.fullmatch(r"v2/app/domain/file_organization_[a-z_]+\.py", str(relative)):
            raise Refused("unexpected product source path in fixed source manifest")
        if not re.fullmatch(r"[0-9a-f]{64}", str(digest)):
            raise Refused("malformed product source SHA-256 in fixed source manifest")
        source = repo / Path(*str(relative).split("/"))
        if not source.is_file() or _reparse(source) or _sha256(source) != digest:
            raise Refused(f"product source identity mismatch: {relative}")
    if set(source_map) != (FORMAL_CANDIDATE_FILES if formal_layout else EXPECTED_CANDIDATE_FILES):
        raise Refused("native candidate source identity map changed during validation")
    for relative, digest in source_map.items():
        if not re.fullmatch(r"[A-Za-z0-9_./-]+", relative) or ".." in Path(relative).parts:
            raise Refused("candidate source identity path is not a fixed relative path")
        candidate_path = source_root / Path(*relative.split("/"))
        if (not candidate_path.is_file() or _reparse(candidate_path)
                or not re.fullmatch(r"[0-9a-f]{64}", str(digest))
                or _sha256(candidate_path) != digest):
            raise Refused(f"candidate source identity mismatch: {relative}")
    app_root = repo / "v2" / "app"
    if not app_root.is_dir():
        raise Refused("approved product application source is missing")
    return source_root, app_root, source_root / native_test_rel, expected, formal_layout


# Verify the copied package and product module files before importing the code
# that can later open native test directories. This also makes --help a useful
# no-file-operation child startup smoke check.
_SOURCE_ROOT, _APP_ROOT, _NATIVE_TEST_ROOT, _PRODUCT_SOURCE_HASHES, _FORMAL_LAYOUT = _source_bundle()
_expected_identity = {
    "HEAD": "bd95b204bd07f3ff225e1f6ab881805b7fc9f3f8",
    "tree": "25fa3bf5b5d0da25950f49086d28e1ea5d0e76ea",
    "parent": "cc6a42ac2105b95cbec4724f590dc262d2968141",
    "app_tree": "eb2eeafba489b27647fdec42fa2ce5938899efdd",
}
try:
    if json.loads(os.environ.get("ZD_TG01_PRODUCT_IDENTITY_JSON", "{}")) != _expected_identity:
        raise RuntimeError("child product Git identity does not match the approved baseline")
except json.JSONDecodeError as exc:
    raise RuntimeError("child product identity record is malformed") from exc
if str(Path(os.environ.get("ZD_PRODUCT_REPO", "")).absolute()).casefold() != str(
        Path(r"D:\codex\zhangdeng-final-batch05-layout-redesign-implement01")).casefold():
    raise RuntimeError("child product repository path is not the approved baseline")
sys.path.insert(0, str(_APP_ROOT))
if _FORMAL_LAYOUT:
    sys.path.insert(0, str(_NATIVE_TEST_ROOT))
    from native_support import build_native_plan, read_plan_and_items, target_path  # noqa: E402
else:
    sys.path.insert(0, str(_SOURCE_ROOT))
    from candidate.native_tests.native_support import (  # noqa: E402
        build_native_plan,
        read_plan_and_items,
        target_path,
    )


def _win_api():
    if os.name != "nt":
        raise EnvironmentUnsupported("NTFS Junction helper requires Windows")
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateDirectoryW.argtypes = [wintypes.LPCWSTR, wintypes.LPVOID]
    kernel.CreateDirectoryW.restype = wintypes.BOOL
    kernel.CreateFileW.argtypes = [
        wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
        wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE,
    ]
    kernel.CreateFileW.restype = wintypes.HANDLE
    kernel.DeviceIoControl.argtypes = [
        wintypes.HANDLE, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD,
        wintypes.LPVOID, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), wintypes.LPVOID,
    ]
    kernel.DeviceIoControl.restype = wintypes.BOOL
    kernel.GetFileAttributesW.argtypes = [wintypes.LPCWSTR]
    kernel.GetFileAttributesW.restype = wintypes.DWORD
    kernel.GetVolumePathNameW.argtypes = [wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD]
    kernel.GetVolumePathNameW.restype = wintypes.BOOL
    kernel.GetVolumeInformationW.argtypes = [
        wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD), ctypes.POINTER(wintypes.DWORD),
        ctypes.POINTER(wintypes.DWORD), wintypes.LPWSTR, wintypes.DWORD,
    ]
    kernel.GetVolumeInformationW.restype = wintypes.BOOL
    kernel.GetFileInformationByHandleEx.argtypes = [
        wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD,
    ]
    kernel.GetFileInformationByHandleEx.restype = wintypes.BOOL
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.CloseHandle.restype = wintypes.BOOL
    return kernel


class _FileIdInfo(ctypes.Structure):
    _fields_ = [("VolumeSerialNumber", ctypes.c_ulonglong), ("FileId", ctypes.c_ubyte * 16)]


def _file_id(kernel, handle) -> dict[str, str]:
    info = _FileIdInfo()
    if not kernel.GetFileInformationByHandleEx(
            handle, FILE_ID_INFO_CLASS, ctypes.byref(info), ctypes.sizeof(info)):
        raise HelperFailure(f"GetFileInformationByHandleEx failed: {ctypes.get_last_error()}")
    return {
        "volume_serial_hex": f"{info.VolumeSerialNumber:016x}",
        "file_id_hex": bytes(info.FileId).hex(),
    }


def _open_directory_guard(kernel, path: Path, access: int, held: list) -> object:
    handle = kernel.CreateFileW(
        str(path), access, FILE_SHARE_READ | FILE_SHARE_WRITE, None, OPEN_EXISTING,
        FILE_FLAG_BACKUP_SEMANTICS | FILE_FLAG_OPEN_REPARSE_POINT, None,
    )
    invalid = ctypes.c_void_p(-1).value
    if handle == invalid or handle is None:
        raise HelperFailure(f"CreateFileW directory handle failed: {ctypes.get_last_error()}")
    held.append(handle)
    attributes = kernel.GetFileAttributesW(str(path))
    if attributes == 0xFFFFFFFF:
        raise HelperFailure(f"GetFileAttributesW failed: {ctypes.get_last_error()}")
    if not attributes & FILE_ATTRIBUTE_DIRECTORY or attributes & FILE_ATTRIBUTE_REPARSE_POINT:
        raise Refused(f"directory identity changed or is a reparse point: {path}")
    return handle


def _hold_path_chain(kernel, path: Path, held: list) -> None:
    absolute = Path(os.path.abspath(str(path)))
    chain = list(reversed(absolute.parents)) + [absolute]
    seen: set[str] = set()
    for item in chain:
        normalized = os.path.normcase(os.path.abspath(str(item)))
        if normalized in seen:
            continue
        seen.add(normalized)
        if not item.exists() or not item.is_dir() or _reparse(item):
            raise Refused(f"non-directory or reparse point in approved path: {item}")
        _open_directory_guard(kernel, item, FILE_READ_ATTRIBUTES, held)


def _marker_bound_root(args) -> Path:
    if not re.fullmatch(r"[0-9a-f]{32}", args.marker):
        raise Refused("root marker must be 32 lowercase hexadecimal characters")
    root = Path(args.root)
    if not root.is_absolute() or ".." in root.parts:
        raise Refused("root path must be absolute and contain no parent traversal")
    root = Path(os.path.abspath(str(root)))
    env_root = Path(os.environ.get("ZD_FO_NATIVE_ROOT", ""))
    if not env_root.is_absolute() or os.path.normcase(str(root)) != os.path.normcase(
            os.path.abspath(str(env_root))):
        raise Refused("root does not match the runner-bound synthetic root")
    if args.marker != os.environ.get("ZD_FO_NATIVE_MARKER"):
        raise Refused("root marker does not match the runner-bound marker")
    evidence_root = Path(os.environ.get("ZD_FO_EVIDENCE_ROOT", "")).absolute()
    if root.parent != evidence_root or not root.is_dir():
        raise Refused("root is not a unique direct child of this candidate run evidence directory")
    product = Path(os.environ["ZD_PRODUCT_REPO"]).absolute()
    user_home = Path.home().absolute()
    if _inside(root, product) or _inside(root, user_home):
        raise Refused("test root intersects product or user data")
    _assert_no_reparse_ancestry(root)
    marker = root / ".zd-tg01-native-owned"
    if not marker.is_file() or _reparse(marker) or marker.read_text(encoding="ascii") != args.marker:
        raise Refused("synthetic root ownership marker mismatch")
    return root


def _expected_paths(root: Path, case_name: str, placement: str) -> tuple[Path, Path]:
    if placement not in PLACEMENTS or not re.fullmatch(
            rf"junction-{re.escape(placement)}-[0-9a-f]{{32}}", case_name):
        raise Refused("case name and placement do not match the fixed Junction contract")
    case = root / case_name
    if case.parent != root or not case.is_dir():
        raise Refused("Junction case must be an existing direct child of the synthetic root")
    _assert_no_reparse_ancestry(case)
    target = case / "unapproved-target"
    if placement == "root":
        link = case / "link"
    elif placement == "intermediate":
        link = case / "approved-root" / "intermediate-junction"
    elif placement == "leaf-parent":
        link = case / "approved-root" / "ordinary-parent" / "leaf-parent-junction"
    else:
        link = case / "destination-root" / "category-junction"
    for directory in (target, link.parent):
        if not directory.is_dir() or _reparse(directory):
            raise Refused(f"expected ordinary test-owned directory is missing: {directory}")
        _assert_no_reparse_ancestry(directory)
        if not _inside(directory, case):
            raise Refused("Junction target or parent escaped its fixed case directory")
    if target.is_symlink() or _reparse(target):
        raise Refused("Junction target is a reparse point")
    try:
        link.lstat()
    except FileNotFoundError:
        pass
    else:
        raise Refused("Junction link path already exists")
    return link, target


def _volume_filesystem(kernel, path: Path) -> str:
    volume_path = ctypes.create_unicode_buffer(32768)
    if not kernel.GetVolumePathNameW(str(path), volume_path, len(volume_path)):
        raise HelperFailure(f"GetVolumePathNameW failed: {ctypes.get_last_error()}")
    filesystem = ctypes.create_unicode_buffer(64)
    serial = wintypes.DWORD()
    maximum_component = wintypes.DWORD()
    flags = wintypes.DWORD()
    if not kernel.GetVolumeInformationW(
            volume_path.value, None, 0, ctypes.byref(serial), ctypes.byref(maximum_component),
            ctypes.byref(flags), filesystem, len(filesystem)):
        raise HelperFailure(f"GetVolumeInformationW failed: {ctypes.get_last_error()}")
    return filesystem.value


def _mount_point_buffer(target: Path) -> bytes:
    target_text = os.path.abspath(str(target))
    if not re.match(r"^[A-Za-z]:\\", target_text):
        raise Refused("Junction target must be a local drive-letter path")
    substitute = "\\??\\" + target_text
    substitute_bytes = substitute.encode("utf-16-le")
    print_bytes = target_text.encode("utf-16-le")
    substitute_length = len(substitute_bytes)
    print_offset = substitute_length + 2
    print_length = len(print_bytes)
    reparse_data_length = 8 + substitute_length + 2 + print_length + 2
    header = struct.pack(
        "<IHHHHHH", IO_REPARSE_TAG_MOUNT_POINT, reparse_data_length,
        0, 0, substitute_length, print_offset, print_length,
    )
    return header + substitute_bytes + b"\x00\x00" + print_bytes + b"\x00\x00"


def _set_reparse_point(kernel, link_handle, input_buffer, input_size: int) -> None:
    """Set the fixed mount-point buffer using the synchronous Win32 ABI."""
    bytes_returned = wintypes.DWORD()
    if not kernel.DeviceIoControl(
            link_handle, FSCTL_SET_REPARSE_POINT, ctypes.byref(input_buffer),
            input_size, None, 0, ctypes.byref(bytes_returned), None):
        error = ctypes.get_last_error()
        if error in {ERROR_INVALID_FUNCTION, ERROR_NOT_SUPPORTED}:
            raise EnvironmentUnsupported(f"filesystem/API does not support Junction creation: {error}")
        raise HelperFailure(f"FSCTL_SET_REPARSE_POINT failed: {error}")


def _create(root: Path, link: Path, target: Path, placement: str) -> dict[str, object]:
    kernel = _win_api()
    if _volume_filesystem(kernel, root).casefold() != "ntfs":
        raise EnvironmentUnsupported("synthetic Junction root is not on NTFS")
    held: list[object] = []
    close_errors: list[int] = []
    result: dict[str, object] | None = None
    operation_error: BaseException | None = None
    try:
        _hold_path_chain(kernel, root, held)
        _hold_path_chain(kernel, link.parent, held)
        _hold_path_chain(kernel, target, held)
        target_handle = _open_directory_guard(kernel, target, FILE_READ_ATTRIBUTES, held)
        target_id = _file_id(kernel, target_handle)
        if not kernel.CreateDirectoryW(str(link), None):
            raise HelperFailure(f"CreateDirectoryW failed: {ctypes.get_last_error()}")
        link_handle = _open_directory_guard(
            kernel, link, FILE_READ_ATTRIBUTES | FILE_WRITE_ATTRIBUTES, held
        )
        input_bytes = _mount_point_buffer(target)
        input_buffer = ctypes.create_string_buffer(input_bytes)
        _set_reparse_point(kernel, link_handle, input_buffer, len(input_bytes))
        attributes = kernel.GetFileAttributesW(str(link))
        if attributes == 0xFFFFFFFF or not attributes & FILE_ATTRIBUTE_REPARSE_POINT:
            raise HelperFailure("created object did not report FILE_ATTRIBUTE_REPARSE_POINT")
        output = ctypes.create_string_buffer(16384)
        bytes_returned = wintypes.DWORD()
        if not kernel.DeviceIoControl(
                link_handle, FSCTL_GET_REPARSE_POINT, None, 0, output, len(output),
                ctypes.byref(bytes_returned), None):
            raise HelperFailure(f"FSCTL_GET_REPARSE_POINT failed: {ctypes.get_last_error()}")
        if bytes_returned.value < 4 or struct.unpack_from("<I", output.raw)[0] != IO_REPARSE_TAG_MOUNT_POINT:
            raise HelperFailure("created reparse object is not an NTFS mount-point Junction")
        result = {
            "status": "created",
            "placement": placement,
            "link": str(link),
            "target": str(target),
            "target_file_id": target_id,
            "link_file_id": _file_id(kernel, link_handle),
            "attributes": attributes,
            "reparse_tag": f"0x{IO_REPARSE_TAG_MOUNT_POINT:08x}",
        }
    except BaseException as exc:
        operation_error = exc
    finally:
        # Each handle has one owner and is attempted at most once. A failed
        # close is surfaced to the test process; no path cleanup is attempted.
        for handle in reversed(held):
            if not kernel.CloseHandle(handle):
                close_errors.append(ctypes.get_last_error())
    if close_errors:
        detail = f"one or more directory handle closes failed: {close_errors}"
        if operation_error is not None:
            raise HelperFailure(detail) from operation_error
        raise HelperFailure(detail)
    if operation_error is not None:
        raise operation_error
    assert result is not None
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", required=True)
    parser.add_argument("--marker", required=True)
    parser.add_argument("--case-name", required=True)
    parser.add_argument("--placement", required=True, choices=sorted(PLACEMENTS))
    args = parser.parse_args()
    try:
        root = _marker_bound_root(args)
        link, target = _expected_paths(root, args.case_name, args.placement)
        result = _create(root, link, target, args.placement)
        print(json.dumps(result, sort_keys=True))
        return EXIT_CREATED
    except EnvironmentUnsupported as exc:
        print(json.dumps({"status": "environment_unsupported", "reason": str(exc)}, sort_keys=True))
        return EXIT_ENV_UNSUPPORTED
    except Refused as exc:
        print(json.dumps({"status": "refused", "reason": str(exc)}, sort_keys=True))
        return EXIT_REFUSED
    except Exception as exc:
        print(json.dumps({
            "status": "helper_error", "error": type(exc).__name__, "reason": str(exc),
        }, sort_keys=True))
        return EXIT_HELPER_ERROR


if __name__ == "__main__":
    raise SystemExit(main())
