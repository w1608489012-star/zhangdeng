"""Launch the real V2 entry point for visible Windows REM-011/012 UAT."""
from __future__ import annotations

import argparse
import ast
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
import tempfile
import uuid


SOURCE_ROOT = Path(__file__).resolve().parents[3]
APP_ROOT = SOURCE_ROOT / "v2" / "app"
APP_ENTRY = APP_ROOT / "main.py"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence-dir", required=True, type=Path,
                        help="Existing evidence directory, outside the source tree")
    parser.add_argument("--isolated-local-app-data", required=True, type=Path,
                        help="Existing user-private empty directory for isolated app data")
    parser.add_argument("--window-size", default="1366x768", choices=("1366x768", "900x650"))
    return parser.parse_args(argv)


def _resolved_existing_directory(path: Path, name: str) -> Path:
    if ".." in path.parts:
        raise ValueError(f"{name} cannot contain parent traversal")
    resolved = path.expanduser().resolve(strict=True)
    if not resolved.is_dir():
        raise ValueError(f"{name} must be an existing directory")
    if any(part.is_symlink() for part in (path.expanduser(), *path.expanduser().parents)
           if part.exists()):
        raise ValueError(f"{name} cannot traverse a symbolic link")
    return resolved


def validate_paths(evidence_dir: Path, local_app_data: Path) -> tuple[Path, Path]:
    if not APP_ENTRY.is_file() or not APP_ENTRY.resolve().is_relative_to(SOURCE_ROOT):
        raise ValueError("the real application entry is missing or outside the source root")
    evidence = _resolved_existing_directory(evidence_dir, "evidence directory")
    isolated = _resolved_existing_directory(local_app_data, "isolated LocalAppData")
    if any(isolated.iterdir()):
        raise ValueError("isolated LocalAppData must be fresh and empty")
    actual_local = os.environ.get("LOCALAPPDATA")
    if actual_local:
        actual = Path(actual_local).expanduser().resolve(strict=False)
        if isolated == actual or isolated.is_relative_to(actual) or actual.is_relative_to(isolated):
            raise ValueError("isolated LocalAppData must be separate from the user's real LocalAppData")
    if evidence.is_relative_to(SOURCE_ROOT) or SOURCE_ROOT.is_relative_to(evidence):
        raise ValueError("evidence directory must be separate from the source tree")
    if isolated.is_relative_to(SOURCE_ROOT) or SOURCE_ROOT.is_relative_to(isolated):
        raise ValueError("isolated LocalAppData must be separate from the source tree")
    if isolated == evidence or isolated.is_relative_to(evidence) or evidence.is_relative_to(isolated):
        raise ValueError("evidence and isolated LocalAppData directories must be separate")
    if str(isolated).startswith("\\\\"):
        raise ValueError("isolated LocalAppData cannot be a UNC path")
    return evidence, isolated


def preflight(evidence_dir: Path, local_app_data: Path) -> tuple[Path, Path]:
    # Parse both launch code and the actual app entry before creating any evidence.
    for source in (Path(__file__).resolve(), APP_ENTRY):
        ast.parse(source.read_text(encoding="utf-8"), filename=str(source))
    return validate_paths(evidence_dir, local_app_data)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        evidence_dir, local_app_data = preflight(args.evidence_dir, args.isolated_local_app_data)
    except (OSError, UnicodeError, SyntaxError, ValueError) as exc:
        print(f"ERROR: preflight failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    if os.name != "nt":
        print("BLOCKED: real Windows GUI acceptance requires native Windows, not WSL/offscreen.",
              file=sys.stderr)
        return 3

    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:8]
    run_root = evidence_dir / f"run-{run_id}"
    run_root.mkdir(mode=0o700, exist_ok=False)
    log_path = run_root / "runtime.jsonl"
    for key in ("QT_QPA_PLATFORM", "QT_QUICK_BACKEND", "PYTHONUTF8"):
        os.environ.pop(key, None)
    os.environ["LOCALAPPDATA"] = str(local_app_data)
    tempfile.tempdir = str(run_root)
    sys.path.insert(0, str(APP_ROOT))
    sys.path.insert(0, str(SOURCE_ROOT / "src"))

    def record(event: dict) -> None:
        value = {"utc": datetime.now(timezone.utc).isoformat(timespec="milliseconds"), **event}
        with log_path.open("a", encoding="utf-8", newline="\n") as stream:
            stream.write(json.dumps(value, ensure_ascii=True, sort_keys=True) + "\n")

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
                "event": "real_qt_window_check", "qt_platform": platform,
                "window_visible": visible,
                "window_title": str(window.title()) if window and hasattr(window, "title") else "",
                "qt_logical_size": [int(window.width()), int(window.height())] if window else None,
                "isolated_local_app_data_selected": True,
                "qt_platform_env": os.environ.get("QT_QPA_PLATFORM"),
            })
            if platform != "windows" or not visible:
                record({"event": "visible_window_gate", "status": "BLOCKED"})
                QTimer.singleShot(0, app.quit if app else lambda: None)
            else:
                record({"event": "visible_window_gate", "status": "PASS"})

    app_main.QQmlApplicationEngine = ObservedApplicationEngine
    sys.argv = [
        str(APP_ENTRY), "--dev-isolated-db", "--dev-workspace-user-app-lab",
        "--dev-app-workspace-persistent", "--dev-window-size", args.window_size,
    ]
    record({"event": "launch", "entry": "v2/app/main.py", "args": sys.argv[1:],
            "run_id": run_id, "source_root_separate": True,
            "evidence_dir_separate": True, "isolated_local_app_data_selected": True})
    try:
        exit_code = int(app_main.main())
    except BaseException as exc:
        record({"event": "fatal", "exception_type": type(exc).__name__, "message": str(exc)[:400]})
        raise
    else:
        record({"event": "process_exit", "exit_code": exit_code})
        return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
