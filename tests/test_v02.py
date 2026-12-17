from __future__ import annotations

import json
import sqlite3
import tempfile
import unittest
import uuid
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

from super_brain.device_profile import DeviceProfileService, TARGET_MODEL_KEY
from super_brain.models import AnomalyEvent, Sample
from super_brain.report import build_html_report, write_html_report
from super_brain.session import open_monitor_store
from super_brain.single_instance import SingleInstanceGuard
from super_brain.storage import LocalStore
from super_brain.trends import TrendAnalyzer


def _sample(
    offset: int,
    *,
    cpu: float | None = 20.0,
    frequency: float | None = 0.4,
    power: str = "plugged_in",
    reasons: dict[str, str] | None = None,
) -> Sample:
    return Sample(
        collected_at=datetime(2026, 10, 22, tzinfo=timezone.utc) + timedelta(seconds=offset),
        monotonic_seconds=float(offset),
        cpu_name="Simulated CPU",
        cpu_percent=cpu,
        cpu_frequency_ghz=frequency,
        memory_total_bytes=16 * 1024**3,
        memory_percent=40.0,
        power_state=power,
        unavailable_reasons=reasons or {},
    )


def _create_v1_database(
    path: Path, *, sample: bool = True, event: bool = True, event_status: str = "interrupted"
) -> None:
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.executescript(
            """
            CREATE TABLE samples (
                id INTEGER PRIMARY KEY, collected_at_utc TEXT NOT NULL, cpu_name TEXT,
                cpu_percent REAL, cpu_frequency_ghz REAL, memory_total_bytes INTEGER,
                memory_percent REAL, power_state TEXT NOT NULL,
                unavailable_reasons_json TEXT NOT NULL
            );
            CREATE INDEX idx_samples_time ON samples(collected_at_utc DESC);
            CREATE TABLE anomaly_events (
                id INTEGER PRIMARY KEY, rule_name TEXT NOT NULL, started_at_utc TEXT NOT NULL,
                detected_at_utc TEXT NOT NULL, ended_at_utc TEXT, status TEXT NOT NULL,
                start_evidence_json TEXT NOT NULL, end_evidence_json TEXT
            );
            CREATE INDEX idx_anomaly_events_time ON anomaly_events(started_at_utc DESC);
            PRAGMA user_version = 1;
            """
        )
        if sample:
            connection.execute(
                """INSERT INTO samples VALUES
                   (1, '2026-10-22T00:00:00+00:00', 'Legacy CPU', 12.0, 0.4,
                    17179869184, 42.0, 'plugged_in', '{}')"""
            )
        if event:
            connection.execute(
                """INSERT INTO anomaly_events VALUES
                   (7, 'suspected_cpu_throttling', '2026-10-22T00:00:00+00:00',
                    '2026-10-22T00:01:00+00:00', NULL, 'interrupted',
                    '{"average_cpu_percent":12}', '{"reason":"previous_session_not_closed"}')""".replace(
                    "'interrupted'", f"'{event_status}'"
                )
            )


class FakeProfileSampler:
    def __init__(self) -> None:
        self.value = "Simulated CPU"

    def device_facts(self) -> dict[str, tuple[object, str]]:
        return {
            "cpu_name": (self.value, "模拟的本地系统 API"),
            "physical_memory_bytes": (16 * 1024**3, "模拟 GlobalMemoryStatusEx"),
        }


class FailingV2MigrationStore(LocalStore):
    def _create_v2_schema(self) -> None:
        super()._create_v2_schema()
        raise sqlite3.OperationalError("injected migration failure")


class V02DatabaseMigrationTests(unittest.TestCase):
    def test_v1_history_survives_upgrade_and_is_linked_to_health_case(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            database = Path(temporary) / "legacy.sqlite3"
            _create_v1_database(database)
            store = LocalStore(database)
            try:
                self.assertEqual(store.schema_version, 12)
                self.assertEqual(store.sample_count(), 1)
                event = store.recent_events(1)[0]
                self.assertEqual(event["id"], 7)
                self.assertEqual(event["status"], "interrupted")
                cases = store.health_cases()
                self.assertEqual(len(cases), 1)
                self.assertEqual(cases[0]["occurrence_count"], 1)
                occurrence = store.case_occurrences(int(cases[0]["id"]))[0]
                self.assertEqual(occurrence["anomaly_event_id"], 7)
                migrated_evidence = json.loads(occurrence["evidence_json"])
                self.assertEqual(migrated_evidence["event_status_at_migration"], "interrupted")
            finally:
                store.close()

    def test_failed_migration_rolls_back_schema_and_preserves_v1_rows(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            database = Path(temporary) / "legacy.sqlite3"
            _create_v1_database(database)
            with self.assertRaisesRegex(sqlite3.OperationalError, "injected migration failure"):
                FailingV2MigrationStore(database)
            with closing(sqlite3.connect(database)) as connection, connection:
                version = connection.execute("PRAGMA user_version").fetchone()[0]
                sample_count = connection.execute("SELECT COUNT(*) FROM samples").fetchone()[0]
                event_count = connection.execute("SELECT COUNT(*) FROM anomaly_events").fetchone()[0]
                v2_table = connection.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='health_cases'"
                ).fetchone()
            self.assertEqual(version, 1)
            self.assertEqual((sample_count, event_count), (1, 1))
            self.assertIsNone(v2_table)

    def test_v1_active_event_is_recovered_only_after_migration_under_lock(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            database = root / "active-v1.sqlite3"
            _create_v1_database(database, event_status="active")
            guard = SingleInstanceGuard(
                f"Local\\SuperBrain.V02.Migration.{uuid.uuid4().hex}",
                root / "migration.lock",
            )
            self.assertTrue(guard.acquire())
            store = open_monitor_store(database, guard)
            try:
                event = store.recent_events(1)[0]
                self.assertEqual(store.schema_version, 12)
                self.assertEqual(event["status"], "interrupted")
                self.assertIsNone(event["ended_at_utc"])
                case = store.health_cases()[0]
                self.assertEqual(case["occurrence_count"], 1)
                occurrence = store.case_occurrences(int(case["id"]))[0]
                self.assertEqual(occurrence["anomaly_event_id"], event["id"])
            finally:
                store.close()
                guard.release()

    def test_future_schema_is_refused_without_mutation(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            database = Path(temporary) / "future.sqlite3"
            with closing(sqlite3.connect(database)) as connection, connection:
                connection.execute("CREATE TABLE marker (value TEXT)")
                connection.execute("INSERT INTO marker VALUES ('keep')")
                connection.execute("PRAGMA user_version = 99")
            with self.assertRaisesRegex(RuntimeError, "高于本程序支持的版本"):
                LocalStore(database)
            with closing(sqlite3.connect(database)) as connection, connection:
                self.assertEqual(connection.execute("PRAGMA user_version").fetchone()[0], 99)
                self.assertEqual(connection.execute("SELECT value FROM marker").fetchone()[0], "keep")


class V02ProfileAndHealthTests(unittest.TestCase):
    def test_latest_fact_uses_recorded_time_then_id_across_sources(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            store = LocalStore(Path(temporary) / "db.sqlite3")
            try:
                older = datetime(2026, 10, 20, tzinfo=timezone.utc)
                latest = datetime(2026, 10, 22, tzinfo=timezone.utc)

                store.record_device_fact(
                    "cpu_name", "自动采集旧值", provenance="automatic",
                    evidence_source="模拟系统 API", recorded_at=older,
                )
                store.record_device_fact(
                    "cpu_name", "自动采集新值", provenance="automatic",
                    evidence_source="模拟系统 API", recorded_at=latest,
                )
                # A manually backfilled older value is inserted later, but must not
                # replace the newer current value in the device profile.
                store.record_device_fact(
                    "cpu_name", "人工补录历史值", provenance="manual",
                    evidence_source="旧诊断记录", recorded_at=older + timedelta(hours=1),
                )
                current = next(row for row in store.latest_device_facts() if row["fact_key"] == "cpu_name")
                self.assertEqual(current["fact_value"], "自动采集新值")
                self.assertEqual(current["provenance"], "automatic")

                # Equal timestamps use the later ID as a deterministic tie-breaker.
                store.record_device_fact(
                    "cpu_name", "同一时间自动值", provenance="automatic",
                    evidence_source="模拟系统 API", recorded_at=latest,
                )
                store.record_device_fact(
                    "cpu_name", "同一时间人工更正", provenance="manual",
                    evidence_source="人工更正", recorded_at=latest,
                )
                current = next(row for row in store.latest_device_facts() if row["fact_key"] == "cpu_name")
                self.assertEqual(current["fact_value"], "同一时间人工更正")
                self.assertEqual(current["provenance"], "manual")
            finally:
                store.close()

    def test_resolving_case_does_not_confirm_questions_and_report_tracks_each_state(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            database = Path(temporary) / "db.sqlite3"
            store = LocalStore(database)
            reopened: LocalStore | None = None
            try:
                case_id = store.create_health_case(
                    "CPU 频率偏低", "suspected_cpu_throttling", evidence_source="本地规则",
                )
                first_id = store.add_health_note(case_id, "question", "是否在插电状态复现？")
                second_id = store.add_health_note(case_id, "question", "是否记录了负载？")
                store.resolve_health_case(
                    case_id, datetime(2026, 10, 22, 1, tzinfo=timezone.utc),
                )

                notes = store.health_notes(case_id)
                self.assertEqual([int(note["id"]) for note in notes], [first_id, second_id])
                self.assertTrue(all(note["resolved_at_utc"] is None for note in notes))
                self.assertEqual(store.health_cases()[0]["status"], "resolved")
                report = build_html_report(store)
                self.assertEqual(report.count("<td>待确认</td>"), 2)
                self.assertEqual(report.count("<td>已确认</td>"), 0)
                self.assertIn("关闭健康记录不会自动确认其中的问题", report)

                store.resolve_health_note(
                    first_id, datetime(2026, 10, 22, 2, tzinfo=timezone.utc),
                )
                self.assertIsNotNone(store.health_notes(case_id)[0]["resolved_at_utc"])
                self.assertIsNone(store.health_notes(case_id)[1]["resolved_at_utc"])
                report = build_html_report(store)
                self.assertEqual(report.count("<td>待确认</td>"), 1)
                self.assertEqual(report.count("<td>已确认</td>"), 1)
                self.assertEqual(store.health_cases()[0]["status"], "resolved")

                store.close()
                reopened = LocalStore(database)
                reopened_notes = reopened.health_notes(case_id)
                self.assertEqual(len(reopened_notes), 2)
                self.assertIsNotNone(reopened_notes[0]["resolved_at_utc"])
                self.assertIsNone(reopened_notes[1]["resolved_at_utc"])
            finally:
                store.close()
                if reopened is not None:
                    reopened.close()

    def test_automatic_fact_changes_are_appended_and_model_note_is_not_live_reading(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            store = LocalStore(Path(temporary) / "db.sqlite3")
            sampler = FakeProfileSampler()
            profile = DeviceProfileService(store, sampler)
            profile.initialize_profile()
            profile.initialize_profile()
            sampler.value = "Changed CPU"
            profile.refresh_automatic_facts()
            cpu_history = store.device_fact_history("cpu_name")
            model = next(row for row in store.latest_device_facts() if row["fact_key"] == TARGET_MODEL_KEY)
            try:
                self.assertEqual(len(cpu_history), 2)
                self.assertEqual(cpu_history[-1]["fact_value"], "Changed CPU")
                self.assertEqual(cpu_history[-1]["provenance"], "automatic")
                self.assertEqual(model["fact_value"], "惠普光影精灵 6 Pro")
                self.assertEqual(model["provenance"], "manual")
                self.assertIn("不是本机实时硬件检测值", model["notes"])
                self.assertEqual(store.device_fact_history(TARGET_MODEL_KEY).__len__(), 1)
            finally:
                store.close()

    def test_same_kind_anomalies_are_correlated_and_manual_notes_persist(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            store = LocalStore(Path(temporary) / "db.sqlite3")
            first = datetime(2026, 10, 22, tzinfo=timezone.utc)
            one = store.begin_event(AnomalyEvent(first, first, {"cpu_frequency_ghz": 0.4}))
            two_time = first + timedelta(days=1)
            two = store.begin_event(AnomalyEvent(two_time, two_time, {"cpu_frequency_ghz": 0.4}))
            open_cases = store.health_cases(unresolved_only=True)
            self.assertEqual(len(open_cases), 1)
            case_id = int(open_cases[0]["id"])
            self.assertEqual(open_cases[0]["occurrence_count"], 2)
            linked_ids = [int(item["anomaly_event_id"]) for item in store.case_occurrences(case_id)]
            self.assertEqual(linked_ids, [one, two])
            question_id = store.add_health_note(case_id, "question", "是否需要厂商诊断？")
            store.add_health_note(case_id, "action", "记录适配器状态")
            store.add_diagnostic_record(
                "本地手工检查", "结果待确认", evidence_source="用户补录",
                health_case_id=case_id,
            )
            self.assertEqual(len(store.health_notes(case_id)), 2)
            self.assertEqual(store.diagnostic_records()[0]["health_case_id"], case_id)
            store.resolve_health_case(case_id)
            self.assertEqual(store.health_cases(unresolved_only=True), [])
            self.assertIsNone(
                next(note for note in store.health_notes(case_id) if note["id"] == question_id)["resolved_at_utc"]
            )
            three_time = first + timedelta(days=2)
            store.begin_event(AnomalyEvent(three_time, three_time, {"cpu_frequency_ghz": 0.4}))
            remaining = store.health_cases(unresolved_only=True)
            self.assertEqual(len(remaining), 1)
            self.assertEqual(remaining[0]["occurrence_count"], 1)
            store.close()

    def test_v2_records_reopen_intact_and_invalid_provenance_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            database = Path(temporary) / "db.sqlite3"
            store = LocalStore(database)
            store.record_device_fact(
                "battery_health", "待检测", provenance="manual",
                evidence_source="人工补录", confidence=None,
            )
            case_id = store.create_health_case(
                "电池状态待核实", "battery_health", evidence_source="人工记录",
            )
            store.add_health_note(case_id, "question", "是否需要第三方检测？")
            store.add_diagnostic_record(
                "测试工具", "尚未检测", evidence_source="用户人工记录", health_case_id=case_id,
            )
            with self.assertRaises(ValueError):
                store.record_device_fact(
                    "bad", "value", provenance="invented", evidence_source="test"
                )
            with self.assertRaises(ValueError):
                store.create_health_case(
                    "bad", "bad", evidence_source="test", confidence=1.1
                )
            store.close()

            reopened = LocalStore(database)
            try:
                self.assertEqual(reopened.schema_version, 12)
                self.assertEqual(reopened.latest_device_facts()[0]["fact_key"], "battery_health")
                self.assertEqual(reopened.health_notes(case_id)[0]["content"], "是否需要第三方检测？")
                self.assertEqual(reopened.diagnostic_records()[0]["health_case_id"], case_id)
                self.assertEqual(len(reopened.health_cases(unresolved_only=True)), 1)
            finally:
                reopened.close()


class V02TrendAndReportTests(unittest.TestCase):
    def test_trends_explain_gaps_missing_data_power_and_events(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            store = LocalStore(Path(temporary) / "db.sqlite3")
            store.record_sample(_sample(0))
            store.record_sample(_sample(
                10, cpu=None, frequency=None, power="unknown",
                reasons={"cpu_percent": "计时器无效", "cpu_frequency_ghz": "PDH unavailable"},
            ))
            store.record_sample(_sample(40, power="unplugged"))
            now = datetime(2026, 10, 22, tzinfo=timezone.utc)
            store.begin_event(AnomalyEvent(now, now, {"average_cpu_percent": 20.0}))
            summary = TrendAnalyzer(store, 10).summarize()
            text = TrendAnalyzer(store, 10).format_text(summary)
            self.assertEqual(summary["sample_count"], 3)
            self.assertEqual(summary["missing_counts"]["cpu_percent"], 1)
            self.assertEqual(summary["missing_counts"]["cpu_frequency_ghz"], 1)
            self.assertEqual(summary["gap_count"], 1)
            self.assertEqual(len(summary["power_changes"]), 2)
            self.assertEqual(summary["event_count"], 1)
            self.assertIn("数据不可用原因", text)
            self.assertIn("PDH unavailable", text)
            self.assertIn("不是机器学习预测", text)
            store.close()

    def test_empty_database_report_is_valid_offline_html(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            store = LocalStore(Path(temporary) / "empty.sqlite3")
            report = build_html_report(
                store, generated_at=datetime(2026, 10, 22, tzinfo=timezone.utc)
            )
            self.assertIn("暂无采样记录", report)
            self.assertIn("本地健康报告", report)
            self.assertNotIn("https://", report)
            self.assertNotIn("http://", report)
            store.close()

    def test_report_escapes_manual_input_and_includes_pending_evidence(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            store = LocalStore(Path(temporary) / "db.sqlite3")
            store.record_device_fact(
                "manual:test", "<script>alert(1)</script>", provenance="manual",
                evidence_source="用户记录", notes="保留来源说明",
            )
            case_id = store.create_health_case(
                "待确认问题", "manual:question", evidence_source="用户人工记录",
            )
            store.add_health_note(case_id, "question", "是否复现？")
            report = build_html_report(store)
            try:
                self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", report)
                self.assertNotIn("<script>alert(1)</script>", report)
                self.assertIn("待确认问题", report)
                self.assertIn("是否复现？", report)
                self.assertIn("人工记录", report)
                self.assertIn("未解决", report)
                self.assertNotIn("https://", report)
                path = write_html_report(Path(temporary) / "report" / "health.html", store)
                self.assertTrue(path.is_file())
                self.assertIn("是否复现？", path.read_text(encoding="utf-8"))
            finally:
                store.close()

    def test_long_history_summary_streams_and_limits_chart_detail(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            store = LocalStore(Path(temporary) / "long-history.sqlite3")
            with store.connection:
                store.connection.executemany(
                    """INSERT INTO samples (
                           collected_at_utc, cpu_name, cpu_percent, cpu_frequency_ghz,
                           memory_total_bytes, memory_percent, power_state, unavailable_reasons_json
                       ) VALUES (?, 'Test CPU', ?, 1.0, 17179869184, 40.0, ?, '{}')""",
                    (
                        (
                            (datetime(2026, 10, 22, tzinfo=timezone.utc) + timedelta(seconds=10 * index)).isoformat(),
                            10.0 + index % 10,
                            "plugged_in" if index % 2 else "unplugged",
                        )
                        for index in range(2105)
                    ),
                )
            summary = TrendAnalyzer(store, 10).summarize()
            try:
                self.assertEqual(summary["sample_count"], 2105)
                self.assertLessEqual(len(summary["sample_series"]), 1000)
                self.assertTrue(summary["sample_series_limited"])
                self.assertEqual(summary["power_change_count"], 2104)
                self.assertLessEqual(len(summary["power_changes"]), 1000)
                self.assertTrue(summary["power_changes_limited"])
                self.assertEqual(summary["cpu_percent"]["count"], 2105)
            finally:
                store.close()

    def test_invalid_persisted_metrics_are_excluded_and_reported(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            store = LocalStore(Path(temporary) / "invalid.sqlite3")
            with store.connection:
                store.connection.execute(
                    """INSERT INTO samples (
                           collected_at_utc, cpu_name, cpu_percent, cpu_frequency_ghz,
                           memory_total_bytes, memory_percent, power_state, unavailable_reasons_json
                       ) VALUES (?, 'Corrupt CPU', 140, -1, 0, 101, 'plugged_in', '[]')""",
                    (datetime(2026, 10, 22, tzinfo=timezone.utc).isoformat(),),
                )
            summary = TrendAnalyzer(store, 10).summarize()
            try:
                self.assertEqual(summary["cpu_percent"]["count"], 0)
                self.assertEqual(summary["invalid_counts"]["cpu_percent"], 1)
                self.assertEqual(summary["invalid_counts"]["cpu_frequency_ghz"], 1)
                self.assertEqual(summary["invalid_counts"]["memory_total_bytes"], 1)
                self.assertEqual(summary["invalid_counts"]["memory_percent"], 1)
                self.assertIsNone(summary["sample_series"][0]["cpu_percent"])
                self.assertIn("不可用原因记录格式无效", dict(summary["missing_reasons"]))
                self.assertIn("无效 / 越界数量", TrendAnalyzer(store).format_text(summary))
            finally:
                store.close()

    def test_sample_model_rejects_invalid_live_values(self) -> None:
        with self.assertRaisesRegex(ValueError, "cpu_percent"):
            _sample(0, cpu=101.0)
        with self.assertRaisesRegex(ValueError, "cpu_frequency_ghz"):
            _sample(0, frequency=0.0)


if __name__ == "__main__":
    unittest.main()
