from __future__ import annotations

import os
from pathlib import Path
import sys
import sqlite3
import tempfile
import threading
import time
import unittest
import zipfile
from datetime import datetime, timezone
from types import SimpleNamespace
from urllib.parse import quote
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
APP_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP_ROOT))
sys.path.insert(0, str(APP_ROOT.parents[1] / "src"))

from PySide6.QtGui import QGuiApplication
from super_brain.storage import LocalStore
from super_brain.models import Sample
from super_brain.diagnostics import DiagnosticCancelled

from device_history_bridge import DeviceHistoryBridge
from device_monitor_bridge import DeviceMonitorBridge
from device_core04_bridge import DeviceCore04Bridge
from deferred_device_shutdown import DeferredDeviceShutdown
from domain.device_core04 import DeviceCore04Adapter
from domain.device_monitor import DeviceMonitorSession


class DeviceCore04PreconditionRedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QGuiApplication.instance() or QGuiApplication([])

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="v2-device-core04-red-")
        self.database = Path(self.temp.name) / "isolated.sqlite3"
        LocalStore(self.database).close()

    def tearDown(self):
        self.temp.cleanup()

    def test_shutdown_keeps_isolated_database_until_inflight_history_reader_exits(self):
        entered = threading.Event()
        release = threading.Event()

        class SlowHistory:
            def __init__(self, _database_path, cancel_event=None):
                self.cancel_event = cancel_event

            def load_snapshot(self):
                entered.set()
                release.wait(3)
                return {"summary": {}, "health_cases": [], "health_case_total": 0}

        bridge = DeviceHistoryBridge(enabled=True, database_path=self.database)
        try:
            with patch("device_history_bridge.DeviceHistoryService", SlowHistory):
                bridge.refresh()
                self.assertTrue(entered.wait(2), "controlled history reader did not start")
                self.assertFalse(bridge.shutdown(), "shutdown must report an in-flight read")
                self.assertFalse(bridge.shutdownComplete)
                self.assertTrue(self.database.is_file(), "database must remain while the worker is active")
                release.set()
                deadline = time.monotonic() + 3
                while not bridge.shutdownComplete and time.monotonic() < deadline:
                    self.app.processEvents()
                    time.sleep(0.002)
                self.assertTrue(bridge.shutdownComplete, "worker lifecycle did not close cleanly")
        finally:
            release.set()
            bridge.shutdown()

    def test_old_identical_note_is_not_misreported_as_a_new_success(self):
        monitor = DeviceMonitorBridge(
            enabled=True, database_path=self.database, sampler_factory=lambda: None
        )
        try:
            self.assertTrue(monitor.createManualObservation("Synthetic", "Other", "details", "initial"))
            case_id = monitor.take_last_created_case_id()
            session = monitor._ensure_session()
            session.store.add_health_note(
                case_id, "observation", "same text", provenance="manual",
                evidence_source="synthetic pre-existing note",
            )
            before = int(session.store.connection.execute(
                "SELECT COUNT(*) FROM health_notes WHERE health_case_id = ?", (case_id,)
            ).fetchone()[0])

            with patch.object(session, "append_health_note", side_effect=OSError("before write")):
                success = monitor.append_health_note_internal(case_id, "observation", "same text")
            self.assertFalse(success)

            self.assertEqual(int(session.store.connection.execute(
                "SELECT COUNT(*) FROM health_notes WHERE health_case_id = ?", (case_id,)
            ).fetchone()[0]), before)
        finally:
            monitor.shutdown()

    def test_post_commit_error_is_only_recovered_by_the_exact_new_note_identity(self):
        monitor = DeviceMonitorBridge(
            enabled=True, database_path=self.database, sampler_factory=lambda: None
        )
        try:
            self.assertTrue(monitor.createManualObservation("Synthetic", "Other", "details", "initial"))
            case_id = monitor.take_last_created_case_id()
            session = monitor._ensure_session()
            old_note_id = session.store.add_health_note(
                case_id, "question", "new exact note", provenance="manual",
                evidence_source="synthetic pre-existing duplicate",
            )
            original = session.append_health_note

            def commit_then_raise(case, kind, content):
                original(case, kind, content)
                raise OSError("reply interrupted after commit")

            with patch.object(session, "append_health_note", side_effect=commit_then_raise):
                self.assertTrue(monitor.append_health_note_internal(case_id, "question", "new exact note"))
            rows = session.store.connection.execute(
                "SELECT id, note_kind, content FROM health_notes WHERE health_case_id = ? AND content = ? ORDER BY id",
                (case_id, "new exact note"),
            ).fetchall()
            self.assertEqual(len(rows), 2)
            self.assertEqual(int(rows[0]["id"]), old_note_id)
            self.assertGreater(int(rows[1]["id"]), old_note_id)

            with patch.object(session, "append_health_note", side_effect=OSError("before second write")):
                self.assertFalse(monitor.append_health_note_internal(case_id, "question", "new exact note"))
            self.assertEqual(session.store.connection.execute(
                "SELECT COUNT(*) FROM health_notes WHERE health_case_id = ? AND content = ?",
                (case_id, "new exact note"),
            ).fetchone()[0], 2, "a prior exact receipt must not prove a later attempt")
            self.assertIn("精确", monitor.healthOperationStatus)
        finally:
            monitor.shutdown()

    def test_diagnostics_are_read_only_scoped_and_package_requires_confirmation(self):
        root = Path(self.temp.name)
        adapter = DeviceCore04Adapter(isolated_root=root, database_path=self.database)
        session = DeviceMonitorSession(self.database, sampler_factory=lambda: None)
        try:
            case_id = session.store.create_health_case(
                "SECRET CASE TITLE", "Synthetic", status="open", provenance="manual",
                evidence_source="C:/private/evidence.txt", details="SECRET HEALTH DETAIL",
            )
            session.store.add_health_note(
                case_id, "observation", "SECRET NOTE BODY", provenance="manual",
                evidence_source="C:/private/note.txt",
            )
        finally:
            session.close()
        before = _database_counts(self.database)
        with patch("super_brain.diagnostics.importlib.import_module") as importing:
            snapshot = adapter.run_local_diagnostics(threading.Event())
        importing.assert_not_called()
        self.assertEqual(_database_counts(self.database), before)
        self.assertFalse(adapter.data_dir.exists(), "diagnostics must not create a V1 config directory")
        self.assertIsNotNone(snapshot.overall_severity)

        self.assertIsNone(adapter.export_diagnostic_package(snapshot, confirmed=False))
        self.assertFalse(adapter.output_dir.exists(), "cancelled export must not create an output directory")
        result = adapter.export_diagnostic_package(snapshot, confirmed=True)
        self.assertIsNotNone(result)
        self.assertEqual(_database_counts(self.database), before)
        package_path = adapter.output_dir / result["filename"]
        self.assertTrue(package_path.is_file())
        with zipfile.ZipFile(package_path) as archive:
            raw = archive.read("diagnostic.json")
        self.assertNotIn(str(root).encode(), raw)
        self.assertNotIn(b"user_name", raw)
        for secret in (b"SECRET CASE TITLE", b"SECRET HEALTH DETAIL", b"SECRET NOTE BODY", b"C:/private"):
            self.assertNotIn(secret, raw)

    def test_v1_diagnostics_reports_missing_config_and_schema_objects_without_writes(self):
        root = Path(self.temp.name)
        adapter = DeviceCore04Adapter(isolated_root=root, database_path=self.database)
        before = _database_counts(self.database)
        snapshot = adapter.run_local_diagnostics(threading.Event())
        checks = {(item.check_id, item.code) for item in snapshot.checks}
        self.assertIn(("configuration", "configuration_file_missing"), checks)
        self.assertIn(("database", "database_read_only_open"), checks)
        self.assertFalse(adapter.data_dir.exists())
        self.assertEqual(_database_counts(self.database), before)

        partial = root / "partial-schema.sqlite3"
        connection = sqlite3.connect(partial)
        try:
            connection.execute("CREATE TABLE samples (id INTEGER PRIMARY KEY)")
            connection.commit()
        finally:
            connection.close()
        partial_snapshot = DeviceCore04Adapter(
            isolated_root=root, database_path=partial,
        ).run_local_diagnostics(threading.Event())
        partial_checks = {(item.check_id, item.code) for item in partial_snapshot.checks}
        self.assertIn(("database_objects", "required_database_objects_missing"), partial_checks)

    def test_diagnostics_refuses_a_non_directory_config_scope_before_reading(self):
        adapter = DeviceCore04Adapter(
            isolated_root=Path(self.temp.name), database_path=self.database,
        )
        adapter.data_dir.write_text("synthetic path collision", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "isolated_config_directory_invalid"):
            adapter.run_local_diagnostics(threading.Event())

    def test_v1_diagnostics_reports_read_failure_and_lock_contention_as_unknown(self):
        root = Path(self.temp.name)
        corrupt = root / "corrupt.sqlite3"
        corrupt.write_bytes(b"not a sqlite database")
        corrupt_snapshot = DeviceCore04Adapter(
            isolated_root=root, database_path=corrupt,
        ).run_local_diagnostics(threading.Event())
        self.assertIn(
            ("database", "database_read_failed"),
            {(item.check_id, item.code) for item in corrupt_snapshot.checks},
        )

        writer = sqlite3.connect(self.database, timeout=0.1)
        try:
            writer.execute("BEGIN EXCLUSIVE")
            busy_snapshot = DeviceCore04Adapter(
                isolated_root=root, database_path=self.database,
            ).run_local_diagnostics(threading.Event())
        finally:
            writer.rollback()
            writer.close()
        self.assertIn(
            ("database", "database_busy_or_check_timed_out"),
            {(item.check_id, item.code) for item in busy_snapshot.checks},
        )

    def test_v1_diagnostics_progress_timeout_is_unknown_not_success(self):
        adapter = DeviceCore04Adapter(
            isolated_root=Path(self.temp.name), database_path=self.database,
        )
        calls = []

        def advance_clock():
            calls.append(None)
            return 0.0 if len(calls) == 1 else 3.0

        diagnostics_clock = SimpleNamespace(monotonic=advance_clock)
        with patch("super_brain.diagnostics.time", diagnostics_clock):
            snapshot = adapter.run_local_diagnostics(threading.Event())
        self.assertIn(
            ("database", "database_busy_or_check_timed_out"),
            {(item.check_id, item.code) for item in snapshot.checks},
        )
        self.assertEqual(snapshot.database_state, "busy")

    def test_v1_diagnostics_cancellation_during_a_bounded_read_does_not_publish_result(self):
        entered = threading.Event()
        release = threading.Event()
        diagnostics = __import__("super_brain.diagnostics", fromlist=["DiagnosticsService"])
        original = diagnostics.DiagnosticsService._inspect_database

        def controlled_read(service, cancel_event):
            entered.set()
            release.wait(3)
            if cancel_event.is_set():
                raise DiagnosticCancelled("synthetic cancellation")
            return original(service, cancel_event)

        adapter = DeviceCore04Adapter(
            isolated_root=Path(self.temp.name), database_path=self.database,
        )
        bridge = DeviceCore04Bridge(adapter)
        try:
            with patch("super_brain.diagnostics.DiagnosticsService._inspect_database", controlled_read):
                self.assertTrue(bridge.startDiagnostics())
                self.assertTrue(entered.wait(2))
                bridge.cancel()
                release.set()
                _wait_for_bridge(self.app, bridge)
            self.assertEqual(bridge.state, "cancelled")
            self.assertEqual(bridge.diagnosticChecks, [])
        finally:
            release.set()
            bridge.shutdown()

    def test_health_report_preview_is_bounded_redacted_and_stale_safe(self):
        root = Path(self.temp.name)
        session = DeviceMonitorSession(self.database, sampler_factory=lambda: None)
        try:
            now = datetime.now(timezone.utc)
            session.store.record_sample(Sample(
                collected_at=now, monotonic_seconds=1.0, cpu_name="SECRET CPU NAME",
                cpu_percent=25.0, cpu_frequency_ghz=None, memory_total_bytes=1024,
                memory_percent=40.0, power_state="plugged_in", unavailable_reasons={},
            ))
            case_id = session.store.create_health_case(
                "SECRET CASE TITLE", "Synthetic", status="open", provenance="manual",
                evidence_source="C:/private/source.txt", details="SECRET DETAIL",
            )
            session.store.add_health_note(
                case_id, "observation", "SECRET NOTE BODY", provenance="manual",
                evidence_source="C:/private/note.txt",
            )
            session.store.record_device_fact(
                "system_model", "SECRET DEVICE MODEL", provenance="manual",
                evidence_source="C:/private/device.ini",
            )
            before = _database_counts(self.database)
            adapter = DeviceCore04Adapter(isolated_root=root, database_path=self.database)
            token, preview = adapter.preview_health_report(threading.Event())
            self.assertEqual(_database_counts(self.database), before)
            serialized = repr(preview)
            for secret in (str(root), "SECRET CASE TITLE", "SECRET DETAIL", "SECRET NOTE BODY",
                           "SECRET DEVICE MODEL", "C:/private"):
                self.assertNotIn(secret, serialized)
            self.assertEqual(preview["sampleCount"], 1)
            self.assertEqual(preview["frequencyMissing"], 1)
            self.assertEqual(preview["healthCounts"]["statuses"]["open"], 1)
            self.assertEqual(preview["healthCounts"]["pendingQuestions"], 0)
            self.assertIsNone(adapter.export_health_report(token, confirmed=False))
            self.assertFalse(adapter.output_dir.exists(), "cancelled report must not create a file")

            stale_token, _stale_preview = adapter.preview_health_report(threading.Event())
            session.store.add_health_note(
                case_id, "question", "new pending question after preview", provenance="manual",
                evidence_source="synthetic test only",
            )
            with self.assertRaises(ValueError):
                adapter.export_health_report(stale_token, confirmed=True)
            self.assertFalse(adapter.output_dir.exists(), "stale preview must not write an export")

            token, preview = adapter.preview_health_report(threading.Event())
            result = adapter.export_health_report(token, confirmed=True)
            self.assertEqual(_database_counts(self.database)["health_notes"], before["health_notes"] + 1)
            report_path = adapter.output_dir / result["filename"]
            document = report_path.read_text(encoding="utf-8")
            for secret in (str(root), "SECRET CASE TITLE", "SECRET DETAIL", "SECRET NOTE BODY",
                           "SECRET DEVICE MODEL", "C:/private"):
                self.assertNotIn(secret, document)
            self.assertIn("候选", document)
            self.assertNotIn("<script", document.casefold())
            self.assertNotIn("https://", document.casefold())
        finally:
            session.close()

    def test_cancellation_and_database_binding_are_explicit(self):
        event = threading.Event()
        event.set()
        adapter = DeviceCore04Adapter(isolated_root=Path(self.temp.name), database_path=self.database)
        with self.assertRaises(DiagnosticCancelled):
            adapter.run_local_diagnostics(event)
        with tempfile.TemporaryDirectory(prefix="v2-device-core04-outside-") as outside:
            outside_database = Path(outside) / "db.sqlite"
            LocalStore(outside_database).close()
            with self.assertRaises(ValueError):
                DeviceCore04Adapter(isolated_root=Path(self.temp.name), database_path=outside_database)

    def test_qt_bridge_runs_async_cancellable_jobs_and_waits_before_close(self):
        entered = threading.Event()
        release = threading.Event()

        class SlowAdapter:
            def run_local_diagnostics(self, cancel_event):
                entered.set()
                release.wait(3)
                if not cancel_event.is_set():
                    raise AssertionError("shutdown should signal cancellation")
                raise DiagnosticCancelled("synthetic cancellation")

            def preview_health_report(self, _cancel_event):
                raise AssertionError("cancelled self-check must not start a report")

        bridge = DeviceCore04Bridge(SlowAdapter())
        self.assertTrue(bridge.startDiagnostics())
        self.assertTrue(entered.wait(2))
        self.assertTrue(bridge.busy)
        self.assertTrue(bridge.shutdown() is False, "active worker must keep shutdown pending")
        self.assertFalse(bridge.shutdownComplete)
        release.set()
        deadline = time.monotonic() + 3
        while not bridge.shutdownComplete and time.monotonic() < deadline:
            self.app.processEvents()
            time.sleep(0.002)
        self.assertTrue(bridge.shutdownComplete)

    def test_enabled_bridge_connects_both_real_services_and_keeps_lab_mode_gate(self):
        disabled = DeviceCore04Bridge(None)
        self.assertFalse(disabled.enabled)
        self.assertFalse(disabled.startDiagnostics())
        self.assertFalse(disabled.previewHealthReport())

        adapter = DeviceCore04Adapter(
            isolated_root=Path(self.temp.name), database_path=self.database,
        )
        before = _database_counts(self.database)
        bridge = DeviceCore04Bridge(adapter)
        try:
            self.assertTrue(bridge.startDiagnostics())
            _wait_for_bridge(self.app, bridge)
            self.assertEqual(bridge.state, "completed")
            self.assertTrue(bridge.diagnosticChecks)
            self.assertTrue(bridge.diagnosticPackagePreview["excludedCategories"])

            self.assertTrue(bridge.previewHealthReport())
            _wait_for_bridge(self.app, bridge)
            self.assertEqual(bridge.state, "completed")
            self.assertIsNotNone(bridge.healthReportPreview["sampleCount"])
            self.assertEqual(_database_counts(self.database), before)
        finally:
            bridge.shutdown()
        self.assertTrue(bridge.shutdownComplete)

    def test_application_shutdown_defers_isolated_database_cleanup_until_reader_exit(self):
        entered = threading.Event()
        release = threading.Event()
        closed_at = []

        class SlowHistory:
            def __init__(self, _database_path, cancel_event=None):
                self.cancel_event = cancel_event

            def load_snapshot(self):
                entered.set()
                release.wait(3)
                return {"summary": {}, "health_cases": [], "health_case_total": 0}

        class IdleBridge:
            shutdownComplete = True

            @staticmethod
            def shutdown():
                return True

            @staticmethod
            def waitForShutdown(_timeout_ms):
                return True

        class AppStub:
            def __init__(self):
                self.quit_calls = 0

            def quit(self):
                self.quit_calls += 1

        app = AppStub()
        bridge = DeviceHistoryBridge(enabled=True, database_path=self.database)
        paused = []

        def close_resources():
            self.assertTrue(self.database.is_file(), "resource close is reached only after reader completion")
            closed_at.append("close")
            self.database.unlink()

        coordinator = DeferredDeviceShutdown(
            app, history_bridge=bridge, device_core04_bridge=IdleBridge(),
            close_resources=close_resources, pause_sampling=lambda: paused.append("paused"),
            warn_after_seconds=10,
        )
        try:
            with patch("device_history_bridge.DeviceHistoryService", SlowHistory):
                bridge.refresh()
                self.assertTrue(entered.wait(2))
                coordinator.request_shutdown()
                self.assertEqual(paused, ["paused"], "sampling must stop before waiting for reader exit")
                self.assertFalse(coordinator.complete)
                self.assertEqual(closed_at, [])
                self.assertTrue(self.database.is_file())
                release.set()
                deadline = time.monotonic() + 3
                while not coordinator.complete and time.monotonic() < deadline:
                    self.app.processEvents()
                    time.sleep(0.002)
                self.app.processEvents()
                self.assertTrue(coordinator.complete)
                self.assertEqual(closed_at, ["close"])
                self.assertFalse(self.database.exists())
                self.assertEqual(app.quit_calls, 1)
        finally:
            release.set()
            bridge.shutdown()

    def test_application_shutdown_waits_for_history_and_self_check_workers(self):
        history_entered = threading.Event()
        history_release = threading.Event()
        core_entered = threading.Event()
        core_release = threading.Event()
        closed_at = []

        class SlowHistory:
            def __init__(self, _database_path, cancel_event=None):
                self.cancel_event = cancel_event

            def load_snapshot(self):
                history_entered.set()
                history_release.wait(3)
                return {"summary": {}, "health_cases": [], "health_case_total": 0}

        class SlowCore04:
            def run_local_diagnostics(self, cancel_event):
                core_entered.set()
                core_release.wait(3)
                if cancel_event.is_set():
                    raise DiagnosticCancelled("synthetic cancellation")
                raise AssertionError("shutdown should cancel in-flight self-check")

            def preview_health_report(self, _cancel_event):
                raise AssertionError("a second report must not start while self-check is active")

        history = DeviceHistoryBridge(enabled=True, database_path=self.database)
        core04 = DeviceCore04Bridge(SlowCore04())
        coordinator = DeferredDeviceShutdown(
            self.app,
            history_bridge=history,
            device_core04_bridge=core04,
            pause_sampling=lambda: None,
            close_resources=lambda: (self.assertTrue(self.database.is_file()), closed_at.append("closed")),
            warn_after_seconds=10,
        )
        try:
            with patch("device_history_bridge.DeviceHistoryService", SlowHistory):
                history.refresh()
                self.assertTrue(history_entered.wait(2))
                self.assertTrue(core04.startDiagnostics())
                self.assertTrue(core_entered.wait(2))
                coordinator.request_shutdown()
                history_release.set()
                deadline = time.monotonic() + 3
                while history._thread_pool.activeThreadCount() and time.monotonic() < deadline:
                    self.app.processEvents()
                    time.sleep(0.002)
                self.assertFalse(coordinator.complete, "self-check still owns its worker and DB read")
                self.assertTrue(self.database.is_file())
                self.assertEqual(closed_at, [])
                core_release.set()
                while not coordinator.complete and time.monotonic() < deadline:
                    self.app.processEvents()
                    time.sleep(0.002)
                self.assertTrue(coordinator.complete)
                self.assertEqual(closed_at, ["closed"])
        finally:
            history_release.set()
            core_release.set()
            if not coordinator.complete:
                coordinator.wait_bounded_and_close(250)
            history.shutdown()
            core04.shutdown()

    def test_qml_self_check_and_health_report_are_explicit_and_path_free(self):
        page = APP_ROOT / "qml" / "pages" / "DeviceSelfCheckPanel.qml"
        source = page.read_text(encoding="utf-8")
        for object_name in (
            "runLocalDeviceDiagnostics", "cancelLocalDeviceDiagnostics",
            "previewDiagnosticPackage", "previewDeviceHealthReport", "confirmDeviceHealthReport",
        ):
            self.assertIn(object_name, source)
        self.assertIn("onAccepted: deviceCore04.createDiagnosticPackageForToken(root.diagnosticConfirmationToken, true)", source)
        self.assertEqual(source.count("onRejected: deviceCore04.createDiagnosticPackageForToken(root.diagnosticConfirmationToken, false)"), 1)
        self.assertIn("onAccepted: deviceCore04.createHealthReportForToken(root.healthConfirmationToken, true)", source)
        self.assertEqual(source.count("onRejected: deviceCore04.createHealthReportForToken(root.healthConfirmationToken, false)"), 1)
        self.assertNotIn("FileDialog", source)
        device_page = (APP_ROOT / "qml" / "pages" / "DevicePage.qml").read_text(encoding="utf-8")
        self.assertIn("DeviceSelfCheckPanel {}", device_page)
        self.assertIn("currentIndex < 3", device_page)


def _database_counts(path: Path) -> dict[str, int]:
    uri_path = quote(path.resolve().as_posix(), safe="/:")
    connection = sqlite3.connect(f"file:{uri_path}?mode=ro", uri=True)
    try:
        tables = [row[0] for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
        )]
        return {
            name: int(connection.execute(f'SELECT COUNT(*) FROM "{name.replace(chr(34), chr(34) * 2)}"').fetchone()[0])
            for name in tables
        }
    finally:
        connection.close()


def _wait_for_bridge(application, bridge, timeout_seconds: float = 5.0) -> None:
    deadline = time.monotonic() + timeout_seconds
    while bridge.busy and time.monotonic() < deadline:
        application.processEvents()
        time.sleep(0.002)
    application.processEvents()
    if bridge.busy:
        raise AssertionError("device self-check bridge did not finish within the bounded test wait")


if __name__ == "__main__":
    unittest.main()
