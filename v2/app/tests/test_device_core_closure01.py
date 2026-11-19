from __future__ import annotations

import hashlib
import os
from pathlib import Path
import sqlite3
import tempfile
import threading
import unittest
from datetime import datetime, timezone
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
APP_ROOT = Path(__file__).resolve().parents[1]
import sys
sys.path.insert(0, str(APP_ROOT))
sys.path.insert(0, str(APP_ROOT.parents[1] / "src"))

from PySide6.QtGui import QGuiApplication
from super_brain.storage import LocalStore
from super_brain.models import Sample

from device_monitor_bridge import DeviceMonitorBridge
from device_monitor_bridge import _append_matches_exact_commit, _health_case_state
from domain.device_core04 import DeviceCore04Adapter, _ExclusiveOutputFile
from main import main


def _identity(path: Path):
    data = path.read_bytes()
    info = path.stat()
    return path.name, data, hashlib.sha256(data).hexdigest(), info.st_mtime_ns


class DeviceCoreClosure01RedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QGuiApplication.instance() or QGuiApplication([])

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="v2-device-closure01-")
        self.root = Path(self.temp.name)
        self.database = self.root / "isolated.sqlite3"
        LocalStore(self.database).close()
        self.adapter = DeviceCore04Adapter(isolated_root=self.root, database_path=self.database)

    def tearDown(self):
        self.temp.cleanup()

    def _install_racing_sentinel(self, prefix: str):
        original = self.adapter._safe_output_path
        # Use a syntactically valid name returned by the adapter and create it
        # precisely after the absence check, before exclusive creation.
        state = {}

        def race(filename):
            target = original(filename)
            target.write_bytes(b"synthetic sentinel: must remain untouched")
            state["path"] = target
            state["before"] = _identity(target)
            return target

        return race, state

    def test_diagnostic_creation_race_does_not_delete_preexisting_sentinel(self):
        snapshot = self.adapter.run_local_diagnostics(threading.Event())
        race, state = self._install_racing_sentinel("diagnostics")
        self.adapter._safe_output_path = race
        with self.assertRaises(RuntimeError):
            self.adapter.export_diagnostic_package(snapshot, confirmed=True)
        self.assertEqual(_identity(state["path"]), state["before"])

    def test_health_report_creation_race_does_not_delete_preexisting_sentinel(self):
        token, _preview = self.adapter.preview_health_report(threading.Event())
        race, state = self._install_racing_sentinel("health-report")
        self.adapter._safe_output_path = race
        with self.assertRaises(RuntimeError):
            self.adapter.export_health_report(token, confirmed=True)
        self.assertEqual(_identity(state["path"]), state["before"])

    def test_health_report_expires_when_existing_question_state_changes(self):
        store = LocalStore(self.database)
        case_id = store.create_health_case(
            "Synthetic observation", "Synthetic", evidence_source="synthetic",
        )
        note_id = store.add_health_note(
            case_id, "question", "synthetic question", evidence_source="synthetic",
        )
        store.close()
        token, preview = self.adapter.preview_health_report(threading.Event())
        self.assertEqual(preview["healthCounts"]["pendingQuestions"], 1)
        connection = sqlite3.connect(self.database)
        try:
            connection.execute(
                "UPDATE health_notes SET resolved_at_utc = ? WHERE id = ?",
                ("2026-11-19T00:00:00+00:00", note_id),
            )
            connection.commit()
        finally:
            connection.close()
        with self.assertRaisesRegex(ValueError, "stale"):
            self.adapter.export_health_report(token, confirmed=True)
        self.assertFalse(self.adapter.output_dir.exists())

    def test_health_report_expires_when_existing_case_status_changes_at_same_timestamp(self):
        store = LocalStore(self.database)
        case_id = store.create_health_case(
            "Synthetic observation", "Synthetic", evidence_source="synthetic",
            created_at=__import__("datetime").datetime.fromisoformat("2026-11-18T00:00:00+00:00"),
        )
        store.close()
        token, preview = self.adapter.preview_health_report(threading.Event())
        self.assertEqual(preview["healthCounts"]["statuses"]["open"], 1)
        connection = sqlite3.connect(self.database)
        try:
            connection.execute(
                "UPDATE health_cases SET status='monitoring', updated_at_utc='2026-11-18T00:00:00+00:00' WHERE id=?",
                (case_id,),
            )
            connection.commit()
        finally:
            connection.close()
        with self.assertRaisesRegex(ValueError, "stale"):
            self.adapter.export_health_report(token, confirmed=True)
        self.assertFalse(self.adapter.output_dir.exists())

    def test_health_report_expires_when_candidate_event_status_changes(self):
        connection = sqlite3.connect(self.database)
        try:
            connection.execute(
                "INSERT INTO anomaly_events (rule_name, started_at_utc, detected_at_utc, status, "
                "start_evidence_json) VALUES (?, ?, ?, ?, ?)",
                ("synthetic-rule", "2026-11-19T00:00:00+00:00", "2026-11-19T00:00:00+00:00", "active", "{}"),
            )
            connection.commit()
            event_id = int(connection.execute("SELECT MAX(id) FROM anomaly_events").fetchone()[0])
        finally:
            connection.close()
        token, preview = self.adapter.preview_health_report(threading.Event())
        self.assertEqual(preview["candidateEventStatuses"]["active"], 1)
        connection = sqlite3.connect(self.database)
        try:
            connection.execute("UPDATE anomaly_events SET status='ended' WHERE id=?", (event_id,))
            connection.commit()
        finally:
            connection.close()
        with self.assertRaisesRegex(ValueError, "stale"):
            self.adapter.export_health_report(token, confirmed=True)
        self.assertFalse(self.adapter.output_dir.exists())

    def test_health_report_expires_when_a_sample_is_added_after_preview(self):
        store = LocalStore(self.database)
        store.record_sample(Sample(
            collected_at=datetime.fromisoformat("2026-11-18T00:00:00+00:00"),
            monotonic_seconds=1.0, cpu_name="Synthetic CPU", cpu_percent=10.0,
            cpu_frequency_ghz=None, memory_total_bytes=1024, memory_percent=20.0,
            power_state="unknown", unavailable_reasons={},
        ))
        store.close()
        token, preview = self.adapter.preview_health_report(threading.Event())
        self.assertEqual(preview["sampleTotal"], 1)
        store = LocalStore(self.database)
        store.record_sample(Sample(
            collected_at=datetime.fromisoformat("2026-11-18T00:00:10+00:00"),
            monotonic_seconds=11.0, cpu_name="Synthetic CPU", cpu_percent=15.0,
            cpu_frequency_ghz=None, memory_total_bytes=1024, memory_percent=25.0,
            power_state="plugged_in", unavailable_reasons={},
        ))
        store.close()
        with self.assertRaisesRegex(ValueError, "stale"):
            self.adapter.export_health_report(token, confirmed=True)
        self.assertFalse(self.adapter.output_dir.exists())

    def test_report_token_is_replaced_and_unchanged_snapshot_exports_confirmed_content(self):
        old_token, _old_preview = self.adapter.preview_health_report(threading.Event())
        current_token, preview = self.adapter.preview_health_report(threading.Event())
        with self.assertRaisesRegex(ValueError, "expired"):
            self.adapter.export_health_report(old_token, confirmed=True)
        self.assertFalse(self.adapter.output_dir.exists())
        result = self.adapter.export_health_report(current_token, confirmed=True)
        document = (self.adapter.output_dir / result["filename"]).read_text(encoding="utf-8")
        self.assertIn(str(preview["sampleCount"]), document)
        self.assertIn("活动 0，已结束 0，中断 0", document)

    def test_output_created_by_this_call_is_cleaned_after_verification_failure(self):
        token, _preview = self.adapter.preview_health_report(threading.Event())
        with patch.object(self.adapter, "_verify_html_report", side_effect=ValueError("synthetic verification failure")):
            with self.assertRaises(RuntimeError):
                self.adapter.export_health_report(token, confirmed=True)
        self.assertEqual(list(self.adapter.output_dir.iterdir()), [])

        snapshot = self.adapter.run_local_diagnostics(threading.Event())
        with patch.object(self.adapter, "_verify_diagnostic_package", side_effect=ValueError("synthetic verification failure")):
            with self.assertRaises(RuntimeError):
                self.adapter.export_diagnostic_package(snapshot, confirmed=True)
        self.assertEqual(list(self.adapter.output_dir.iterdir()), [])

    def test_existing_output_name_is_never_overwritten_or_removed(self):
        self.adapter._ensure_output_dir()
        destination = self.adapter.output_dir / ("health-report-" + "a" * 32 + ".html")
        destination.write_bytes(b"synthetic existing output")
        before = _identity(destination)
        with self.assertRaises(FileExistsError):
            self.adapter._safe_output_path(destination.name)
        self.assertEqual(_identity(destination), before)

    def test_open_output_handle_blocks_path_replacement_until_verified_close(self):
        self.adapter._ensure_output_dir()
        destination = self.adapter.output_dir / ("health-report-" + "b" * 32 + ".html")
        replacement = self.adapter.output_dir / "synthetic-replacement.html"
        owned = _ExclusiveOutputFile(destination)
        owned.stream.write(b"synthetic owned output")
        owned.flush()
        try:
            with self.assertRaises(OSError):
                os.replace(destination, replacement)
            self.assertTrue(owned._path_matches_open_file())
        finally:
            self.assertTrue(owned.cleanup_if_owned())
        self.assertFalse(destination.exists())
        self.assertFalse(replacement.exists())

    def test_unverified_output_identity_is_retained_for_manual_review(self):
        self.adapter._ensure_output_dir()
        destination = self.adapter.output_dir / ("health-report-" + "d" * 32 + ".html")
        owned = _ExclusiveOutputFile(destination)
        try:
            owned.stream.write(b"synthetic output with uncertain path identity")
            owned.flush()
            expected_bytes = owned.read_bytes()
            expected = (
                destination.name,
                expected_bytes,
                hashlib.sha256(expected_bytes).hexdigest(),
                destination.stat().st_mtime_ns,
            )
            with patch.object(owned, "_path_matches_open_file", return_value=False):
                self.assertFalse(owned.cleanup_if_owned())
            self.assertTrue(destination.exists())
            self.assertEqual(_identity(destination), expected)
        finally:
            if not owned._closed:
                owned.cleanup_if_owned()

    def test_hard_link_outside_output_name_is_not_deleted_during_cleanup(self):
        self.adapter._ensure_output_dir()
        destination = self.adapter.output_dir / ("health-report-" + "c" * 32 + ".html")
        linked = self.root / "synthetic-second-link.html"
        owned = _ExclusiveOutputFile(destination)
        owned.stream.write(b"synthetic output with second link")
        owned.flush()
        try:
            try:
                os.link(destination, linked)
            except OSError as exc:
                self.skipTest(f"hard-link fixture unsupported: {type(exc).__name__}")
            self.assertFalse(owned.cleanup_if_owned())
            self.assertTrue(linked.is_file())
            self.assertTrue(destination.is_file())
            self.assertEqual(linked.read_bytes(), b"synthetic output with second link")
        finally:
            if not owned._closed:
                owned.cleanup_if_owned()

    def test_output_directory_symlink_is_rejected_and_target_is_untouched(self):
        outside = self.root / "synthetic-outside"
        outside.mkdir()
        sentinel = outside / "sentinel.txt"
        sentinel.write_bytes(b"synthetic directory target remains unchanged")
        before = _identity(sentinel)
        try:
            os.symlink(outside, self.adapter.output_dir, target_is_directory=True)
        except OSError as exc:
            self.skipTest(f"directory symlink fixture unsupported: {type(exc).__name__}")
        try:
            with self.assertRaises(ValueError):
                self.adapter._ensure_output_dir()
            self.assertEqual(_identity(sentinel), before)
        finally:
            if self.adapter.output_dir.is_symlink():
                self.adapter.output_dir.unlink()

    def test_file_symlink_race_is_not_removed_or_followed(self):
        token, _preview = self.adapter.preview_health_report(threading.Event())
        outside = self.root / "synthetic-outside.txt"
        outside.write_bytes(b"synthetic file target remains unchanged")
        before = _identity(outside)
        original = self.adapter._safe_output_path
        state = {}

        def race(filename):
            target = original(filename)
            try:
                os.symlink(outside, target)
            except OSError as exc:
                self.skipTest(f"file symlink fixture unsupported: {type(exc).__name__}")
            state["target"] = target
            return target

        self.adapter._safe_output_path = race
        with self.assertRaises(RuntimeError):
            self.adapter.export_health_report(token, confirmed=True)
        self.assertTrue(state["target"].is_symlink())
        self.assertEqual(_identity(outside), before)
        state["target"].unlink()

    def test_confirm_exception_does_not_claim_success_if_parent_state_also_changed(self):
        monitor = DeviceMonitorBridge(
            enabled=True, database_path=self.database, sampler_factory=lambda: None,
        )
        try:
            self.assertTrue(monitor.createManualObservation(
                "Synthetic", "Other", "details", "initial observation",
            ))
            case_id = monitor.take_last_created_case_id()
            session = monitor._ensure_session()
            note_id = session.store.add_health_note(
                case_id, "question", "synthetic question", evidence_source="synthetic",
            )
            original = session.confirm_health_question

            def committed_then_extra_change(selected_case, selected_note):
                original(selected_case, selected_note)
                session.store.connection.execute(
                    "UPDATE health_cases SET status='resolved', resolved_at_utc='2026-11-19T00:00:00+00:00' WHERE id=?",
                    (case_id,),
                )
                session.store.connection.commit()
                raise OSError("post-commit reply interruption")

            with patch.object(
                session, "confirm_health_question", side_effect=committed_then_extra_change,
            ):
                self.assertFalse(monitor.confirm_health_question_internal(case_id, note_id))
            self.assertIn("未确认", monitor.healthOperationStatus)
            case = session.store.connection.execute(
                "SELECT status FROM health_cases WHERE id=?", (case_id,),
            ).fetchone()
            note = session.store.connection.execute(
                "SELECT resolved_at_utc FROM health_notes WHERE id=?", (note_id,),
            ).fetchone()
            self.assertEqual(case["status"], "resolved")
            self.assertIsNotNone(note["resolved_at_utc"])
        finally:
            monitor.shutdown()

    def test_append_commit_does_not_claim_success_if_an_unrelated_case_field_changes(self):
        monitor = DeviceMonitorBridge(
            enabled=True, database_path=self.database, sampler_factory=lambda: None,
        )
        try:
            self.assertTrue(monitor.createManualObservation(
                "Synthetic", "Other", "details", "initial observation",
            ))
            case_id = monitor.take_last_created_case_id()
            session = monitor._ensure_session()
            # Ensure the inherited append updates the parent timestamp even on
            # filesystems/clocks with coarse timestamp precision.
            session.store.connection.execute(
                "UPDATE health_cases SET updated_at_utc='2000-01-01T00:00:00+00:00' WHERE id=?",
                (case_id,),
            )
            session.store.connection.commit()
            before = _health_case_state(session, case_id)
            session.clear_append_receipt()
            session.append_health_note(case_id, "question", "synthetic exact note")
            receipt = session.take_append_receipt()
            self.assertIsNotNone(receipt)
            session.store.connection.execute(
                "UPDATE health_cases SET title='concurrent synthetic change' WHERE id=?",
                (case_id,),
            )
            session.store.connection.commit()
            after = _health_case_state(session, case_id)
            self.assertFalse(_append_matches_exact_commit(
                before, after, receipt[3], "question", "synthetic exact note",
            ))
        finally:
            monitor.shutdown()

    def test_resolve_exception_does_not_claim_success_if_question_was_also_changed(self):
        monitor = DeviceMonitorBridge(
            enabled=True, database_path=self.database, sampler_factory=lambda: None,
        )
        try:
            self.assertTrue(monitor.createManualObservation(
                "Synthetic", "Other", "details", "initial observation",
            ))
            case_id = monitor.take_last_created_case_id()
            session = monitor._ensure_session()
            note_id = session.store.add_health_note(
                case_id, "question", "synthetic question", evidence_source="synthetic",
            )
            original = session.resolve_health_case

            def committed_then_extra_change(selected_case):
                original(selected_case)
                session.store.connection.execute(
                    "UPDATE health_notes SET resolved_at_utc='2026-11-19T00:00:00+00:00' WHERE id=?",
                    (note_id,),
                )
                session.store.connection.commit()
                raise OSError("post-commit reply interruption")

            with patch.object(
                session, "resolve_health_case", side_effect=committed_then_extra_change,
            ):
                self.assertFalse(monitor.resolve_health_case_internal(case_id))
            self.assertIn("未确认", monitor.healthOperationStatus)
            case = session.store.connection.execute(
                "SELECT status FROM health_cases WHERE id=?", (case_id,),
            ).fetchone()
            note = session.store.connection.execute(
                "SELECT resolved_at_utc FROM health_notes WHERE id=?", (note_id,),
            ).fetchone()
            self.assertEqual(case["status"], "resolved")
            self.assertIsNotNone(note["resolved_at_utc"])
        finally:
            monitor.shutdown()

    def test_device_lab_missing_isolated_database_is_an_argparse_error(self):
        from contextlib import redirect_stderr
        from io import StringIO
        import sys

        error = StringIO()
        with patch.object(sys, "argv", ["main.py", "--dev-device-lab"]):
            with redirect_stderr(error), self.assertRaises(SystemExit) as raised:
                main()
        self.assertEqual(raised.exception.code, 2)
        self.assertIn("--dev-device-lab requires --dev-isolated-db", error.getvalue())


if __name__ == "__main__":
    unittest.main()
