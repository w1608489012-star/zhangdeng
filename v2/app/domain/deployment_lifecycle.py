"""Windows deployment lease for formal product entry points only.

The default is the existing portable build. The isolated NSIS build changes the
single literal below before freezing both executables. Runtime overrides are
intentionally unsupported.
"""
from __future__ import annotations

import ctypes
from ctypes import wintypes as W
import hashlib
import os
from pathlib import Path
import re
import stat
import sys

DEPLOYMENT_KIND = "PORTABLE"

_HANDLE_INVALID = ctypes.c_void_p(-1).value
_HEX32 = re.compile(r"[0-9a-f]{32}\Z")
_HEX64 = re.compile(r"[0-9a-f]{64}\Z")
_lease = None


class DeploymentRejected(RuntimeError):
    """A deployment could not safely acquire or verify its lease."""


class _FileInfo(ctypes.Structure):
    _fields_ = [
        ("attributes", W.DWORD), ("creation", W.FILETIME),
        ("access", W.FILETIME), ("write", W.FILETIME),
        ("volume", W.DWORD), ("size_hi", W.DWORD), ("size_lo", W.DWORD),
        ("links", W.DWORD), ("index_hi", W.DWORD), ("index_lo", W.DWORD),
    ]


class _Overlapped(ctypes.Structure):
    _fields_ = [
        ("internal", ctypes.c_size_t), ("internal_high", ctypes.c_size_t),
        ("offset", W.DWORD), ("offset_high", W.DWORD), ("event", W.HANDLE),
    ]


def _api():
    if os.name != "nt":
        raise DeploymentRejected("当前系统不支持掌灯的 Windows 部署保护。")
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateFileW.argtypes = [W.LPCWSTR, W.DWORD, W.DWORD, ctypes.c_void_p,
                              W.DWORD, W.DWORD, W.HANDLE]
    k.CreateFileW.restype = W.HANDLE
    k.GetFileInformationByHandle.argtypes = [W.HANDLE, ctypes.POINTER(_FileInfo)]
    k.GetFileInformationByHandle.restype = W.BOOL
    k.GetFinalPathNameByHandleW.argtypes = [W.HANDLE, W.LPWSTR, W.DWORD, W.DWORD]
    k.GetFinalPathNameByHandleW.restype = W.DWORD
    k.LockFileEx.argtypes = [W.HANDLE, W.DWORD, W.DWORD, W.DWORD, W.DWORD,
                             ctypes.POINTER(_Overlapped)]
    k.LockFileEx.restype = W.BOOL
    k.CloseHandle.argtypes = [W.HANDLE]
    k.CloseHandle.restype = W.BOOL
    return k


def _local_root() -> Path:
    shell = ctypes.WinDLL("shell32", use_last_error=True)
    shell.SHGetFolderPathW.argtypes = [W.HWND, ctypes.c_int, W.HANDLE, W.DWORD, W.LPWSTR]
    shell.SHGetFolderPathW.restype = ctypes.c_long
    buf = ctypes.create_unicode_buffer(260)
    if shell.SHGetFolderPathW(None, 0x1c | 0x4000, None, 0, buf) != 0:
        raise DeploymentRejected("无法确认当前用户的本地应用目录。")
    root = Path(buf.value)
    if not root.is_absolute() or len(str(root)) >= 260 or str(root).startswith("\\\\"):
        raise DeploymentRejected("本地应用目录不符合部署保护要求。")
    return root


def _ordinary(path: Path, *, directory: bool) -> None:
    info = path.lstat()
    if getattr(info, "st_file_attributes", 0) & 0x400:
        raise DeploymentRejected("部署路径包含重解析点。")
    if directory != stat.S_ISDIR(info.st_mode) or (not directory and not stat.S_ISREG(info.st_mode)):
        raise DeploymentRejected("部署路径对象类型不正确。")


def _chain(path: Path) -> None:
    if not path.is_absolute() or len(str(path)) >= 260 or str(path).startswith("\\\\"):
        raise DeploymentRejected("部署路径无效。")
    for part in reversed((path, *path.parents)):
        _ordinary(part, directory=True)


def _ensure_dir(path: Path) -> None:
    _chain(path.parent)
    try:
        path.mkdir()
    except FileExistsError:
        pass
    _chain(path)


def _handle_path(k, handle, path: Path) -> None:
    buf = ctypes.create_unicode_buffer(268)
    size = k.GetFinalPathNameByHandleW(handle, buf, len(buf), 0)
    prefix = chr(92) * 2 + "?" + chr(92)
    if (not size or size >= len(buf) or not buf.value.startswith(prefix)
            or os.path.normcase(buf.value[len(prefix):]) != os.path.normcase(str(path))):
        raise DeploymentRejected("部署对象的实际路径与批准路径不一致。")

def _identity(k, path: Path, directory: bool) -> tuple[int, int, int]:
    if directory:
        _chain(path)
    else:
        _chain(path.parent)
        _ordinary(path, directory=False)
    flags = 0x00200000 | (0x02000000 if directory else 0)
    h = k.CreateFileW(str(path), 0x80, 1 | 2 | 4, None, 3, flags, None)
    if h == _HANDLE_INVALID:
        raise DeploymentRejected("无法核验部署对象身份。")
    try:
        _handle_path(k, h, path)
        info = _FileInfo()
        if not k.GetFileInformationByHandle(h, ctypes.byref(info)) or info.attributes & 0x400:
            raise DeploymentRejected("无法核验部署对象身份。")
        if bool(info.attributes & 0x10) != directory:
            raise DeploymentRejected("部署对象类型不符。")
        return info.volume, info.index_hi, info.index_lo
    finally:
        k.CloseHandle(h)


def _small_text(path: Path) -> str:
    _chain(path.parent)
    _ordinary(path, directory=False)
    with path.open("rb") as f:
        raw = f.read(8193)
    if len(raw) > 8192 or not raw.startswith(b"\xff\xfe"):
        raise DeploymentRejected("部署记录格式无效。")
    return raw.decode("utf-16", errors="strict")


def _parse_record(text: str) -> dict[str, str]:
    lines = text.split("\r\n")
    keys = ("id", "root", "volume", "fileid", "manifest", "uninstall", "state")
    if len(lines) != 9 or lines[0] != "ZD-RECORD-1" or lines[-1] != "":
        raise DeploymentRejected("部署记录格式无效。")
    result = {}
    for key, line in zip(keys, lines[1:-1]):
        if not line.startswith(key + "="):
            raise DeploymentRejected("部署记录格式无效。")
        result[key] = line[len(key) + 1:]
    if (not _HEX32.fullmatch(result["id"]) or not _HEX64.fullmatch(result["manifest"])
            or not re.fullmatch(r"[0-9a-f]{8}", result["volume"])
            or not re.fullmatch(r"[0-9a-f]{16}", result["fileid"])
            or not (_HEX64.fullmatch(result["uninstall"]) or result["uninstall"] == "none")
            or result["state"] not in {"STAGING", "VERIFIED", "PREPARED", "COMMITTED",
                                       "FAILED", "REMOVE_PENDING", "REMOVED"}):
        raise DeploymentRejected("部署记录身份无效。")
    root = Path(result["root"])
    if not root.is_absolute() or str(root) != result["root"] or ".." in root.parts:
        raise DeploymentRejected("部署记录路径无效。")
    return result


def _sha(path: Path) -> str:
    _chain(path.parent)
    _ordinary(path, directory=False)
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _managed(k, control: Path) -> None:
    if not getattr(sys, "frozen", False):
        raise DeploymentRejected("受管版本缺少可核验的程序映像。")
    image = Path(sys.executable)
    if not image.is_absolute() or len(image.parents) < 3:
        raise DeploymentRejected("受管版本的程序位置无效。")
    root = image.parents[2]
    expected = ("payload", "app", "ZhangdengV2.exe"), ("payload", "migration", "MigrationWizard.exe")
    rel = image.relative_to(root)
    if tuple(p.casefold() for p in rel.parts) not in {
        tuple(p.casefold() for p in item) for item in expected
    }:
        raise DeploymentRejected("受管程序入口位置无效。")
    ident = _identity(k, root, True)
    marker = _small_text(root / "deployment.marker").split("\r\n")
    if (len(marker) != 4 or marker[0] != "ZD-MARKER-1" or marker[-1]
            or not marker[1].startswith("id=") or not marker[2].startswith("manifest=")):
        raise DeploymentRejected("受管版本标识无效。")
    deployment_id, digest = marker[1][3:], marker[2][9:]
    if not _HEX32.fullmatch(deployment_id) or not _HEX64.fullmatch(digest):
        raise DeploymentRejected("受管版本标识无效。")
    record = _parse_record(_small_text(control / "records" / (deployment_id + ".record")))
    if (record["id"] != deployment_id or record["state"] != "COMMITTED"
            or os.path.normcase(record["root"]) != os.path.normcase(str(root))
            or record["manifest"] != digest or record["uninstall"] == "none"
            or record["volume"] != f"{ident[0]:08x}"
            or record["fileid"] != f"{ident[1]:08x}{ident[2]:08x}"):
        raise DeploymentRejected("受管版本尚未完成发布或身份不匹配。")
    manifest = root / "install-manifest.tsv"
    if _sha(manifest) != digest:
        raise DeploymentRejected("受管版本清单校验失败。")
    _ordinary(manifest, directory=False)
    with manifest.open("rb") as stream:
        raw = stream.read(32 * 1024 * 1024 + 1)
    if len(raw) > 32 * 1024 * 1024 or hashlib.sha256(raw).hexdigest() != digest:
        raise DeploymentRejected("受管版本清单校验失败。")
    lines = raw.decode("utf-8", errors="strict").splitlines()
    if (len(lines) < 4 or lines[0] != "ZD-MANIFEST-1"
            or not re.fullmatch(r"version=\d+\.\d+\.\d+\.\d+", lines[1])
            or not re.fullmatch(r"build=[0-9a-f]{40}", lines[2])):
        raise DeploymentRejected("受管版本清单格式无效。")
    relname = "/".join(rel.parts).casefold()
    matches = []
    for line in lines[3:]:
        fields = line.split("\t")
        if len(fields) != 3:
            raise DeploymentRejected("受管版本清单格式无效。")
        if fields[2].casefold() == relname:
            matches.append(fields[:2])
    if (len(matches) != 1 or not _HEX64.fullmatch(matches[0][0])
            or not matches[0][1].isdigit() or image.stat().st_size != int(matches[0][1])
            or _sha(image) != matches[0][0]):
        raise DeploymentRejected("受管程序映像校验失败。")


def _portable(control: Path) -> None:
    if not getattr(sys, "frozen", False):
        return
    image = Path(sys.executable)
    if len(image.parents) < 3:
        raise DeploymentRejected("便携程序位置无法核验。")
    root = image.parents[2]
    _identity(_api(), root, True)
    # A nested portable copy must not escape the managed version boundary.
    for ancestor in (root, *root.parents):
        try:
            (ancestor / "deployment.marker").lstat()
        except FileNotFoundError:
            continue
        else:
            raise DeploymentRejected("受管版本不能以便携模式启动。")
    # A crash can precede the first durable record. Refuse a root containing
    # a reserved deployment directory even when its record is not yet present.
    for child in root.iterdir():
        if (re.fullmatch(r"\.stage-[0-9a-f]{32}", child.name, re.I)
                or re.fullmatch(r"\d+\.\d+\.\d+\.\d+-[0-9a-f]{32}", child.name, re.I)):
            raise DeploymentRejected("便携目录包含受管部署对象。")
    records = control / "records"
    _chain(records)
    for path in records.iterdir():
        # A leftover pre-fix transaction temporary file has no authority.
        if re.fullmatch(r"[0-9a-f]{32}-[0-9]+\.tmp", path.name):
            _ordinary(path, directory=False)
            continue
        if path.suffix != ".record" or not _HEX32.fullmatch(path.stem):
            raise DeploymentRejected("部署记录目录包含无法核验的对象。")
        record = _parse_record(_small_text(path))
        managed_root = Path(record["root"]).parent
        a, b = os.path.normcase(str(root)), os.path.normcase(str(managed_root))
        try:
            overlap = os.path.commonpath((a, b)) in (a, b)
        except ValueError:
            overlap = False  # Different local volumes.
        if overlap:
            raise DeploymentRejected("便携目录与已登记的受管安装根重叠。")


def acquire_product_lease() -> None:
    """Acquire before any profile initialization; retain until process termination.

    The OS closes the non-inheritable handle on process exit, including failed
    shutdowns that still have background resources. No profile lock is changed.
    """
    global _lease
    if _lease is not None:
        raise DeploymentRejected("产品生命周期租约已被当前进程持有。")
    k = _api()
    control = _local_root() / "ZhangdengV2-Deployment"
    handle = None
    try:
        _ensure_dir(control)
        _ensure_dir(control / "locks")
        _ensure_dir(control / "records")
        lock = control / "locks" / "lifecycle.lock"
        # CREATE_NEW and OPEN_EXISTING both share read/write but never delete.
        handle = k.CreateFileW(str(lock), 0x80000000 | 0x40000000, 1 | 2, None, 1,
                               0x80 | 0x00200000, None)
        if handle == _HANDLE_INVALID:
            if ctypes.get_last_error() != 80:
                raise DeploymentRejected("无法创建产品生命周期锁。")
            handle = k.CreateFileW(str(lock), 0x80000000 | 0x40000000, 1 | 2, None, 3,
                                   0x80 | 0x00200000, None)
        if handle == _HANDLE_INVALID:
            handle = None
            raise DeploymentRejected("安装或卸载正在进行，或生命周期锁不可用。")
        info = _FileInfo()
        _handle_path(k, handle, lock)
        if (not k.GetFileInformationByHandle(handle, ctypes.byref(info))
                or info.attributes & (0x400 | 0x10)):
            raise DeploymentRejected("生命周期锁对象无效。")
        ov = _Overlapped()
        if not k.LockFileEx(handle, 1, 0, 1, 0, ctypes.byref(ov)):
            raise DeploymentRejected("安装或卸载正在进行，请稍后启动掌灯。")
        if DEPLOYMENT_KIND == "MANAGED_NSIS":
            _managed(k, control)
        elif DEPLOYMENT_KIND == "PORTABLE":
            _portable(control)
        else:
            raise DeploymentRejected("未知部署类型，已拒绝启动。")
        _lease = handle
        handle = None
    except DeploymentRejected:
        raise
    except (OSError, ValueError, UnicodeError) as exc:
        raise DeploymentRejected("无法安全核验部署状态，已拒绝启动。") from exc
    finally:
        if handle not in (None, _HANDLE_INVALID):
            k.CloseHandle(handle)
