# -*- coding: utf-8 -*-
"""Official-venv launcher wrapper: Qt message log only. Does not change product source.

Runs v2/app/main.py the same way as a direct script invocation so its local
imports (shell_bridge, etc.) resolve. Forwards app flags via sys.argv.
"""
import os
import runpy
import sys
from datetime import datetime
from pathlib import Path

log_path = Path(os.environ["POC01_TRACE_PATH"])
log_path.parent.mkdir(parents=True, exist_ok=True)


def log(msg):
    with log_path.open("a", encoding="utf-8") as f:
        f.write(f"{datetime.now().strftime('%H:%M:%S.%f')[:-3]} {msg}\n")
        f.flush()


def qt_handler(mode, ctx, message):
    loc = ""
    try:
        loc = f"{ctx.file}:{ctx.line}"
    except Exception:
        loc = ""
    log(f"QT {int(mode)} {loc} {message}")


def main():
    log(f"wrapper start pid={os.getpid()} ppid={os.getppid()} exe={sys.executable}")
    repo = os.environ.get("POC01_REPO", os.getcwd())
    app_dir = str(Path(repo) / "v2" / "app")
    main_py = str(Path(app_dir) / "main.py")
    os.chdir(repo)
    if app_dir not in sys.path:
        sys.path.insert(0, app_dir)
    # Keep only flags after the wrapper path in argv, then look like official entry.
    flags = []
    dropped = 0
    for a in sys.argv[1:]:
        if dropped == 0 and Path(a).name == Path(__file__).name:
            dropped = 1
            continue
        flags.append(a)
    sys.argv = [main_py] + flags
    log(f"session cwd={os.getcwd()} argv={sys.argv!r}")
    from PySide6.QtCore import qInstallMessageHandler
    qInstallMessageHandler(qt_handler)
    try:
        runpy.run_path(main_py, run_name="__main__")
        log("app main returned (run_path finished)")
        return 0
    except SystemExit as e:
        code = e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
        log(f"app_main SystemExit {code}")
        return code


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        import traceback
        log("WRAPPER_EXCEPTION " + traceback.format_exc())
        raise
