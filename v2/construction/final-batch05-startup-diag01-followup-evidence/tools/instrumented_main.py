"""Thin diagnostic wrapper around v2/app/main.py. Does not modify product source."""
from __future__ import annotations

import faulthandler
import os
import sys
import time
import traceback
from pathlib import Path

WORKTREE = Path(r"D:\codex\zhangdeng-final-batch03")
APP_ROOT = WORKTREE / "v2" / "app"
SRC_ROOT = WORKTREE / "src"
LOG = Path(os.environ.get("DIAG_TRACE_LOG", r"C:\Users\16084\agent-tools\batch05-followup\runtime\trace.txt"))
LOG.parent.mkdir(parents=True, exist_ok=True)
_log_f = LOG.open("a", encoding="utf-8", newline="\n")


def log(msg: str) -> None:
    line = f"{time.strftime('%H:%M:%S')}.{int((time.time() % 1) * 1000):03d} {msg}"
    print(line, flush=True)
    _log_f.write(line + "\n")
    _log_f.flush()


def install_qt_handler() -> None:
    try:
        from PySide6.QtCore import qInstallMessageHandler
    except Exception as exc:
        log(f"Qt handler import failed {type(exc).__name__}: {exc}")
        return

    def handler(mode, context, message):
        loc = ""
        try:
            if context is not None and getattr(context, "file", None):
                loc = f" {context.file}:{context.line}"
        except Exception:
            loc = ""
        log(f"QT {mode}{loc} {message}")

    qInstallMessageHandler(handler)
    log("Qt message handler installed")


def main() -> int:
    faulthandler.enable(file=_log_f, all_threads=True)
    log(f"wrapper start pid={os.getpid()} ppid={os.getppid()} exe={sys.executable}")
    try:
        import ctypes
        sid = ctypes.c_ulong()
        ctypes.windll.kernel32.ProcessIdToSessionId(os.getpid(), ctypes.byref(sid))
        log(f"session_id={sid.value}")
    except Exception as exc:
        log(f"session_id failed {type(exc).__name__}: {exc}")
    log(f"LOCALAPPDATA={os.environ.get('LOCALAPPDATA')}")
    log(f"TEMP={os.environ.get('TEMP')} QT_QPA_PLATFORM={os.environ.get('QT_QPA_PLATFORM')}")
    sys.path.insert(0, str(SRC_ROOT))
    sys.path.insert(0, str(APP_ROOT))
    os.chdir(str(WORKTREE))
    sys.argv = [str(APP_ROOT / "main.py"), "--dev-isolated-db", "--dev-window-size", "900x650"]
    install_qt_handler()
    import main as app_main
    log("imported app main; calling app_main.main()")
    try:
        rc = app_main.main()
    except SystemExit as exc:
        code = exc.code if isinstance(exc.code, int) else 1
        log(f"SystemExit {exc.code}")
        return code
    except Exception:
        log("FATAL\n" + traceback.format_exc())
        return 1
    log(f"app_main.main returned {rc!r}")
    return int(rc or 0)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    finally:
        log("wrapper process exiting")
        _log_f.close()
