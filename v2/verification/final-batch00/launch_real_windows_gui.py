"""Launch the real V2 entry point for visible Windows REM-011/012 UAT."""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import tempfile
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[3]
APP = ROOT / "v2" / "app"
EVIDENCE = Path(__file__).resolve().parent
RUN_ID = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
RUN_ROOT = EVIDENCE / f"run-{RUN_ID}"
RUN_ROOT.mkdir(parents=True, exist_ok=False)
LOCAL_APP_DATA = RUN_ROOT / "LocalAppData"
LOCAL_APP_DATA.mkdir()
LOG = RUN_ROOT / "runtime.jsonl"

if os.name != "nt":
    raise SystemExit("BLOCKED: real Windows GUI acceptance requires native Windows, not WSL/offscreen.")

for key in ("QT_QPA_PLATFORM", "QT_QUICK_BACKEND", "PYTHONUTF8"):
    os.environ.pop(key, None)
os.environ["LOCALAPPDATA"] = str(LOCAL_APP_DATA)
tempfile.tempdir = str(RUN_ROOT)
sys.path.insert(0, str(APP))
sys.path.insert(0, str(ROOT / "src"))

def record(event: dict) -> None:
    event = {"utc": datetime.now(timezone.utc).isoformat(timespec="milliseconds"), **event}
    with LOG.open("a", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(event, ensure_ascii=True, sort_keys=True) + "\n")

import main as app_main  # noqa: E402 - mirror the repository's documented entry setup
from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402
from PySide6.QtQml import QQmlApplicationEngine  # noqa: E402

class ObservedApplicationEngine(QQmlApplicationEngine):
    def load(self, url):
        super().load(url)
        QTimer.singleShot(0, self.record_visible_window)

    def record_visible_window(self):
        app = QGuiApplication.instance()
        platform = app.platformName() if app else "missing-application"
        roots = self.rootObjects()
        window = roots[0] if roots else None
        visible = bool(window and window.isVisible())
        record({
            "event": "real_qt_window_check",
            "qt_platform": platform,
            "window_visible": visible,
            "window_title": str(window.title()) if window and hasattr(window, "title") else "",
            "qt_logical_size": [int(window.width()), int(window.height())] if window else None,
            "local_app_data_is_run_scoped": str(LOCAL_APP_DATA).startswith(str(RUN_ROOT)),
            "qt_platform_env": os.environ.get("QT_QPA_PLATFORM"),
        })
        if platform != "windows" or not visible:
            record({"event": "visible_window_gate", "status": "BLOCKED"})
            QTimer.singleShot(0, app.quit if app else lambda: None)
        else:
            record({"event": "visible_window_gate", "status": "PASS"})

app_main.QQmlApplicationEngine = ObservedApplicationEngine
size = os.environ.get("FINAL_BATCH00_WINDOW_SIZE", "1366x768")
sys.argv = [
    str(APP / "main.py"), "--dev-isolated-db", "--dev-workspace-user-app-lab",
    "--dev-app-workspace-persistent", "--dev-window-size", size,
]
record({
    "event": "launch",
    "entry": "v2/app/main.py",
    "args": sys.argv[1:],
    "run_root": str(RUN_ROOT),
    "local_app_data": str(LOCAL_APP_DATA),
})
try:
    exit_code = int(app_main.main())
except BaseException as exc:
    record({"event": "fatal", "exception_type": type(exc).__name__, "message": str(exc)[:400]})
    raise
else:
    record({"event": "process_exit", "exit_code": exit_code})
    raise SystemExit(exit_code)
