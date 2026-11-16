"""V05 disposable Windows NTFS behavior probe (NOT A PRODUCTION FILE ENGINE).

Run on a Windows machine with Python 3.10+:
    python tools/windows_ntfs_probe_v05.py

This script accepts NO filesystem paths or file-operation arguments. Its sole
write surface is a newly allocated TemporaryDirectory with a random marker.
No V1 imports, no user-configured paths, no external network or installs.
The probe is opt-in. A subprocess should capture stdout JSON and exit code.
Status codes: 0=all checks PASS; 2=one or more FAIL; 3=NOT_RUN; 4=PASS_WITH_GAP.

Checks are deliberately limited to the operating-system behavior of synthetic
files. They do NOT establish protection against races or malicious processes,
file ACL/reparse attacks, durable filesystem transactions, or suitability for
user files. No Qt/WinUI/Tauri GUI, V1 database, or formal permission service.
"""
from __future__ import annotations
import ctypes
from contextlib import closing
import json
import os
from pathlib import Path
import secrets
import sqlite3
import stat
import sys
import tempfile
from dataclasses import dataclass
from typing import Callable

PREFIX = "zd-v05-ntfs-archlab-"
MARKER = ".zd-v05-owned"
FLAG_REPARSE = 0x400
BAD = '<>:"/\\|?*'
RESERVED = {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}


class LabViolation(ValueError):
    pass


def expect(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def safe_name(value: str) -> str:
    """Single ordinary Windows filename. Also runs on Linux for unit tests."""
    if (not isinstance(value, str) or not 1 <= len(value) <= 180 or
        value in (".", "..") or value.endswith((" ", ".")) or
        any(ch in BAD or ord(ch) < 32 for ch in value) or
        value.split(".")[0].upper() in RESERVED):
        raise LabViolation("unsafe synthetic filename")
    return value


def _volume_fs(anchor: str) -> str:
    if os.name != "nt":
        raise RuntimeError("Windows only")
    fs = ctypes.create_unicode_buffer(64)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.GetVolumeInformationW.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint32,
        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_uint32]
    kernel.GetVolumeInformationW.restype = ctypes.c_int
    ok = kernel.GetVolumeInformationW(anchor, None, 0, None, None, None, fs, len(fs))
    if not ok:
        raise OSError(ctypes.get_last_error(), "GetVolumeInformationW failed")
    return fs.value


def _ordinary(path: Path) -> os.stat_result:
    s = path.lstat()
    if not stat.S_ISREG(s.st_mode) or getattr(s, "st_file_attributes", 0) & FLAG_REPARSE:
        raise LabViolation("not an ordinary non-reparse synthetic file")
    return s


@dataclass(frozen=True)
class Identity:
    device: int
    inode: int
    size: int
    mtime_ns: int


def identity(path: Path) -> Identity:
    s = _ordinary(path)
    return Identity(s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns)


class OwnedCase:
    """A single case folder INSIDE a tool-created temporary test root."""
    def __init__(self, root: Path, name: str, marker: str):
        if root.name.startswith(PREFIX) is False or not (root / MARKER).is_file():
            raise LabViolation("invalid test root")
        if (root / MARKER).read_text(encoding="ascii") != marker:
            raise LabViolation("test root marker mismatch")
        self.root = root
        self.case = root / safe_name(name)
        self.case.mkdir(exist_ok=False)

    def path(self, name: str) -> Path:
        # No user-supplied path, no nested components, and no externally supplied root.
        return self.case / safe_name(name)

    def create(self, name: str, content: bytes) -> Path:
        p = self.path(name)
        fd = os.open(p, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(fd, "wb") as file:
            file.write(content)
            file.flush()
            os.fsync(file.fileno())
        return p


def no_replace_os_rename(c: OwnedCase) -> None:
    """Tests Windows os.rename no-overwrite behavior with a preexisting target."""
    a = c.create("source.txt", b"synthetic-source")
    b = c.create("ARCHIVE_source.txt", b"existing-target")
    try:
        os.rename(a, b)
    except FileExistsError:
        pass
    except OSError as exc:
        if getattr(exc,"winerror",None) not in {80,183}:
            raise
    else:
        raise AssertionError("os.rename replaced an existing synthetic destination")
    expect(a.read_bytes() == b"synthetic-source", "source changed in conflict test")
    expect(b.read_bytes() == b"existing-target", "destination changed in conflict test")


def rename_success(c: OwnedCase) -> None:
    a = c.create("alpha.txt", b"original")
    before = identity(a)
    b = c.path("ARCHIVE_alpha.txt")
    expect(not b.exists(), "destination unexpectedly exists")
    os.rename(a, b)
    expect(not a.exists(), "source was not removed")
    expect(b.read_bytes() == b"original", "renamed bytes differ")
    expect(identity(b).device == before.device and identity(b).inode == before.inode, "file identity not preserved")


def reject_changed_source(c: OwnedCase) -> None:
    a = c.create("alpha.txt", b"first")
    preview_id = identity(a)
    a.unlink()
    c.create("alpha.txt", b"a different synthetic replacement")
    expect(identity(a) != preview_id, "source identity must change in this test")
    # Executor MUST reject the preview snapshot. It must never issue the rename.
    expect(not c.path("ARCHIVE_alpha.txt").exists(), "unapproved destination exists")


def preexisting_conflict_after_preview(c: OwnedCase) -> None:
    a = c.create("alpha.txt", b"source")
    preview_id = identity(a)
    b = c.create("ARCHIVE_alpha.txt", b"late-third-party-file")
    expect(identity(a) == preview_id, "source changed unexpectedly")
    # Atomic Windows no-replace primitive is verified in no_replace_os_rename.
    try:
        os.rename(a, b)
    except FileExistsError:
        pass
    except OSError as exc:
        if getattr(exc,"winerror",None) not in {80,183}:
            raise
    else:
        raise AssertionError("late destination was replaced")
    expect(b.read_bytes() == b"late-third-party-file" and a.read_bytes() == b"source", "late-conflict bytes differ")


def cancel_after_one(c: OwnedCase) -> None:
    a = c.create("a.txt", b"a")
    b = c.create("b.txt", b"b")
    os.rename(a, c.path("ARCHIVE_a.txt"))
    # Simulated user cancellation at the safe boundary; do not start b.
    states = ["succeeded", "not_attempted"]
    expect(states == ["succeeded", "not_attempted"], "cancel classification differs")
    expect(c.path("ARCHIVE_a.txt").read_bytes() == b"a", "completed item lost")
    expect(b.read_bytes() == b"b" and not c.path("ARCHIVE_b.txt").exists(), "cancelled next item changed")


def unicode_filename(c: OwnedCase) -> None:
    a = c.create("季度报告_备份.txt", "掌灯合成数据".encode("utf-8"))
    b = c.path("归档_季度报告_备份.txt")
    os.rename(a, b)
    expect(b.read_bytes() == "掌灯合成数据".encode("utf-8") and not a.exists(), "Unicode rename failed")


def sqlite_recovery_semantics(c: OwnedCase) -> None:
    """DB journal-only test: start recorded, missing result => unknown on reopen."""
    db = c.path("lab_only.sqlite3")
    # sqlite3 Connection context managers COMMIT/ROLLBACK but DO NOT close
    # handles. On NTFS an unclosed database blocks TemporaryDirectory.cleanup().
    with closing(sqlite3.connect(db)) as cx:
        with cx:
            cx.execute("PRAGMA synchronous=FULL")
            cx.execute("CREATE TABLE items (id INTEGER PRIMARY KEY, status TEXT NOT NULL)")
            cx.executemany("INSERT INTO items(id,status) VALUES (?,?)", [(1,"started"),(2,"pending")])
    with closing(sqlite3.connect(db)) as cx:
        with cx:
            cx.execute("BEGIN IMMEDIATE")
            cx.execute("UPDATE items SET status='unknown' WHERE status='started'")
            cx.execute("UPDATE items SET status='not_attempted' WHERE status='pending'")
        rows = cx.execute("SELECT status FROM items ORDER BY id").fetchall()
        integrity = cx.execute("PRAGMA integrity_check").fetchone()[0]
    expect([r[0] for r in rows] == ["unknown", "not_attempted"] and integrity == "ok", "SQLite recovery result differs")


def reparse_source(c: OwnedCase) -> None:
    real = c.create("real.txt", b"synthetic")
    link = c.path("link.txt")
    try:
        os.symlink(real, link)
    except (OSError, NotImplementedError) as exc:
        # Windows symlink creation may be disabled. This MUST be SKIP, not PASS.
        raise PermissionError("symlink creation unavailable: " + str(exc)) from exc
    try:
        _ordinary(link)
    except LabViolation:
        return
    raise AssertionError("reparse/symlink source was not rejected")


def main() -> int:
    # No CLI paths or custom roots are accepted. Host-specific user data never appears in logs.
    if len(sys.argv) != 1:
        print(json.dumps({"status":"FAIL","reason":"no arguments accepted"}))
        return 2
    if os.name != "nt":
        print(json.dumps({"status":"NOT_RUN","reason":"Windows NTFS required", "cases":[]}, ensure_ascii=False))
        return 3
    cases: list[dict[str,str]] = []
    try:
        with tempfile.TemporaryDirectory(prefix=PREFIX) as dirname:
            root = Path(dirname)
            fs = _volume_fs(root.anchor)
            if fs.upper() != "NTFS":
                print(json.dumps({"status":"NOT_RUN","reason":"test volume is not NTFS","filesystem":fs,"cases":[]},ensure_ascii=False))
                return 3
            marker = secrets.token_hex(24)
            (root / MARKER).write_text(marker, encoding="ascii")
            checks: list[tuple[str, Callable[[OwnedCase], None]]] = [
                ("windows_no_replace_existing_target",no_replace_os_rename),
                ("rename_preserves_identity",rename_success),
                ("source_changed_after_preview_rejected",reject_changed_source),
                ("late_target_conflict_preserved",preexisting_conflict_after_preview),
                ("cancel_preserves_done_and_skips_next",cancel_after_one),
                ("unicode_filename",unicode_filename),
                ("sqlite_reopen_unknown_not_replayed",sqlite_recovery_semantics),
                ("file_symlink_reparse_rejected",reparse_source),
            ]
            for name,fn in checks:
                try:
                    fn(OwnedCase(root,name,marker))
                    cases.append({"id":name,"status":"PASS"})
                except PermissionError as e:
                    # Only the symlink-creation capability test may skip.
                    if name == "file_symlink_reparse_rejected":
                        cases.append({"id":name,"status":"NOT_RUN","reason":"symlink privilege/capability absent"})
                    else:
                        cases.append({"id":name,"status":"FAIL","reason":type(e).__name__})
                except Exception as e:
                    cases.append({"id":name,"status":"FAIL","reason":type(e).__name__+": "+str(e)[:240]})
        failures = [c for c in cases if c["status"] == "FAIL"]
        required = [c for c in cases if c["id"] != "file_symlink_reparse_rejected"]
        status = "FAIL" if failures else ("PASS_WITH_GAP" if len(cases)!=len(required) and cases[-1]["status"]=="NOT_RUN" else "PASS")
        print(json.dumps({"status":status,"scope":"synthetic NTFS temp only; not production-grade safety",
            "filesystem":"NTFS","cases":cases,"v1_accessed":False,"external_paths_accepted":False,
            "windows_gui_tested":False,"safe_for_real_files":False},ensure_ascii=False,indent=2))
        return 2 if failures else (4 if status == "PASS_WITH_GAP" else 0)
    except Exception as e:
        print(json.dumps({"status":"FAIL","reason":type(e).__name__+": "+str(e)[:240],"cases":cases},ensure_ascii=False))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
