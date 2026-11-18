"""Visible FILE-LAB UAT04 instrumentation; only synthetic isolated data."""
from __future__ import annotations

import ctypes
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
EVIDENCE = Path(__file__).resolve().parent
LABEL = os.environ.get("UAT_LABEL", "run")
SIZE = os.environ.get("UAT_WINDOW_SIZE", "900x650")
WIDTH, HEIGHT = (int(part) for part in SIZE.lower().split("x", 1))
TEMP_PARENT = EVIDENCE / f"isolated-temp-{LABEL}"
TEMP_PARENT.mkdir(parents=True, exist_ok=True)
EVENTS = EVIDENCE / f"runtime-events-{LABEL}.jsonl"
EVENTS.unlink(missing_ok=True)
tempfile.tempdir = str(TEMP_PARENT)
for env_name in ("QT_QPA_PLATFORM", "QT_QUICK_BACKEND", "PYTHONUTF8"):
    os.environ.pop(env_name, None)
sys.path.insert(0, str(ROOT / "v2" / "app"))
sys.path.insert(0, str(ROOT / "src"))

def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")

def record(event: dict) -> None:
    payload = dict(event)
    payload["utc"] = utc_now()
    with EVENTS.open("a", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(payload, ensure_ascii=True, sort_keys=True) + "\n")

def write_json(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, ensure_ascii=True, sort_keys=True, indent=2) + "\n", encoding="utf-8")

def file_facts(root: Path | None) -> list[dict]:
    if root is None or not root.exists():
        return []
    facts = []
    for path in sorted(root.rglob("*")):
        try:
            if path.is_symlink() or not path.is_file():
                continue
            stat = path.stat()
            facts.append({
                "relative_name": path.relative_to(root).as_posix(),
                "size_bytes": stat.st_size,
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                "mtime_ns": stat.st_mtime_ns,
            })
        except OSError:
            facts.append({"relative_name": path.relative_to(root).as_posix(), "read_error": True})
    return facts

def db_snapshot(database_path: Path) -> dict:
    uri = database_path.resolve().as_uri() + "?mode=ro"
    connection = sqlite3.connect(uri, uri=True, timeout=2)
    try:
        connection.execute("PRAGMA query_only=ON")
        tables = [
            row[0] for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
            ).fetchall()
        ]
        counts = {}
        digest = hashlib.sha256()
        for table in tables:
            quoted = '"' + table.replace('"', '""') + '"'
            rows = connection.execute(f"SELECT * FROM {quoted}").fetchall()
            counts[table] = len(rows)
            for row in rows:
                normalized = []
                for value in row:
                    if isinstance(value, bytes):
                        normalized.append({"bytes_sha256": hashlib.sha256(value).hexdigest(), "length": len(value)})
                    else:
                        normalized.append(value)
                digest.update(json.dumps(normalized, ensure_ascii=True, sort_keys=True, default=str, separators=(",", ":")).encode("utf-8"))
                digest.update(b"\n")
        return {"table_counts": counts, "rows_sha256": digest.hexdigest()}
    finally:
        connection.close()

import main as app_main
from domain.file_task_history import FileTaskHistoryAdapter
from workspace_core_bridge import WorkspaceCoreBridge

original_create = app_main.create_isolated_bridge
original_close = WorkspaceCoreBridge.close
original_refresh = FileTaskHistoryAdapter.refresh
original_select = FileTaskHistoryAdapter.select_entry
original_clear = FileTaskHistoryAdapter.clear_selection

def instrumented_create(*args, **kwargs):
    bridge = original_create(*args, **kwargs)
    resource = bridge._isolated_resource
    before = file_facts(resource.file_fixture_root)
    write_json(EVIDENCE / f"file-facts-{LABEL}-before.json", before)
    record({
        "event": "isolated_session_created",
        "source_baseline": "57171a95779f7b779047dc07831b4af10d1df1f3",
        "file_fact_count": len(before),
        "isolated_database_inside_temp_root": resource.database_path.is_relative_to(resource.root),
        "synthetic_root_is_inside_evidence": resource.root.is_relative_to(EVIDENCE),
        "window_size_requested": [WIDTH, HEIGHT],
        "environment_qt_offscreen": os.environ.get("QT_QPA_PLATFORM"),
        "environment_qt_quick_backend": os.environ.get("QT_QUICK_BACKEND"),
        "environment_python_utf8": os.environ.get("PYTHONUTF8"),
    })
    return bridge

def observe_history(operation: str, adapter, callback):
    before = db_snapshot(adapter.database_path)
    changes_before = int(adapter.store.connection.total_changes)
    result = callback()
    changes_after = int(adapter.store.connection.total_changes)
    after = db_snapshot(adapter.database_path)
    record({
        "event": "history_read_observation",
        "operation": operation,
        "read_only_snapshot_equal": before == after,
        "application_connection_total_changes_before": changes_before,
        "application_connection_total_changes_after": changes_after,
        "table_counts_before": before["table_counts"],
        "table_counts_after": after["table_counts"],
        "database_rows_sha256_before": before["rows_sha256"],
        "database_rows_sha256_after": after["rows_sha256"],
        "result": bool(result) if result is not None else None,
    })
    return result

def observed_refresh(self):
    return observe_history("refresh", self, lambda: original_refresh(self))

def observed_select(self, selection_key):
    return observe_history("select_entry", self, lambda: original_select(self, selection_key))

def observed_clear(self):
    return observe_history("clear_selection", self, lambda: original_clear(self))

def observed_close(self):
    resource = getattr(self, "_isolated_resource", None)
    if resource is not None:
        after = file_facts(resource.file_fixture_root)
        write_json(EVIDENCE / f"file-facts-{LABEL}-after.json", after)
        database = db_snapshot(resource.database_path)
        write_json(EVIDENCE / f"database-facts-{LABEL}-after-actions.json", database)
        record({
            "event": "pre_shutdown_facts",
            "file_fact_count": len(after),
            "database_table_counts": database["table_counts"],
            "database_rows_sha256": database["rows_sha256"],
        })
    original_close(self)
    if resource is not None:
        record({
            "event": "resource_cleanup",
            "isolated_database_removed": not resource.database_path.exists(),
            "file_fixture_removed": resource.file_fixture_root is None or not resource.file_fixture_root.exists(),
            "isolated_root_removed": not resource.root.exists(),
        })

WorkspaceCoreBridge.close = observed_close
FileTaskHistoryAdapter.refresh = observed_refresh
FileTaskHistoryAdapter.select_entry = observed_select
FileTaskHistoryAdapter.clear_selection = observed_clear
app_main.create_isolated_bridge = instrumented_create

original_engine = app_main.QQmlApplicationEngine
class UatSizedEngine(original_engine):
    def load(self, url):
        super().load(url)
        roots = self.rootObjects()
        if not roots:
            return
        root = roots[0]
        root.resize(WIDTH, HEIGHT)
        root.show()
        try:
            user32 = ctypes.windll.user32
            class RECT(ctypes.Structure):
                _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                            ("right", ctypes.c_long), ("bottom", ctypes.c_long)]
            rect = RECT()
            hwnd = int(root.winId())
            ok = bool(user32.GetClientRect(hwnd, ctypes.byref(rect)))
            dpi = int(user32.GetDpiForWindow(hwnd))
            screen = [int(user32.GetSystemMetrics(0)), int(user32.GetSystemMetrics(1))]
            client = [rect.right - rect.left, rect.bottom - rect.top] if ok else None
        except Exception as exc:
            client, dpi, screen = None, None, None
            record({"event": "native_window_measurement_error", "error_type": type(exc).__name__})
        record({
            "event": "visible_window_shown",
            "qt_logical_size": [int(root.width()), int(root.height())],
            "win32_client_rect": client,
            "window_dpi": dpi,
            "screen_metrics": screen,
            "screenshot_frame_is_not_client_rect": True,
        })
        focus_signal = getattr(root, "activeFocusItemChanged", None)
        if focus_signal is not None:
            def on_focus_changed():
                item = root.activeFocusItem()
                record({
                    "event": "qt_focus_changed",
                    "object_name": str(item.objectName()) if item is not None else "",
                    "class_name": item.metaObject().className() if item is not None else "",
                    "active_focus": bool(item and item.hasActiveFocus()),
                })
            focus_signal.connect(on_focus_changed)

app_main.QQmlApplicationEngine = UatSizedEngine
sys.argv = [str(ROOT / "v2" / "app" / "main.py"), "--dev-isolated-db", "--dev-file-lab"]
record({"event": "launch", "args": sys.argv[1:], "label": LABEL, "requested_client_logical_size": [WIDTH, HEIGHT]})
try:
    exit_code = app_main.main()
except BaseException as exc:
    record({"event": "fatal_exception", "exception_type": type(exc).__name__, "message": str(exc)[:500]})
    raise
else:
    record({"event": "process_exit", "exit_code": int(exit_code)})
    raise SystemExit(exit_code)
