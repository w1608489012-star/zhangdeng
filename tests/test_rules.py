from __future__ import annotations

import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

from super_brain.config import MonitorConfig
from super_brain.models import AnomalyEvent, Sample
from super_brain.monitor import MonitorController
from super_brain.rules import CpuThrottlingRule
from super_brain.single_instance import SingleInstanceGuard
from super_brain.storage import LocalStore
from super_brain.session import open_monitor_store


def make_sample(
    offset: int,
    *,
    cpu_percent: float | None = 20.0,
    frequency: float | None = 0.40,
    power: str = "plugged_in",
    reasons: dict[str, str] | None = None,
) -> Sample:
    return Sample(
        collected_at=datetime(2026, 10, 22, tzinfo=timezone.utc) + timedelta(seconds=offset),
        monotonic_seconds=float(offset),
        cpu_name="Simulated CPU",
        cpu_percent=cpu_percent,
        cpu_frequency_ghz=frequency,
        memory_total_bytes=16 * 1024**3,
        memory_percent=42.0,
        power_state=power,
        unavailable_reasons=reasons or {},
    )


class SequenceSampler:
    def __init__(self, samples: list[Sample]) -> None:
        self.samples = iter(samples)

    def reset(self) -> None:
        pass

    def sample(self) -> Sample:
        return next(self.samples)


class CpuThrottlingRuleTests(unittest.TestCase):
    def setUp(self) -> None:
        self.config = MonitorConfig()

    def test_plugged_low_frequency_with_sustained_workload_triggers(self) -> None:
        rule = CpuThrottlingRule(self.config)
        transitions = [rule.ingest(make_sample(offset)) for offset in range(0, 61, 10)]
        starts = [transition.started for transition in transitions if transition.started]
        self.assertEqual(len(starts), 1)
        event = starts[0]
        self.assertEqual(event.started_at, make_sample(0).collected_at)
        self.assertEqual(event.detected_at, make_sample(60).collected_at)
        self.assertEqual(event.evidence["average_cpu_percent"], 20.0)
        self.assertEqual(event.evidence["minimum_frequency_ghz"], 0.4)
        self.assertEqual(event.evidence["sample_count"], 7)

    def test_unplugged_and_recovered_frequency_ends_event(self) -> None:
        rule = CpuThrottlingRule(self.config)
        for offset in range(0, 61, 10):
            rule.ingest(make_sample(offset))
        transition = rule.ingest(make_sample(70, cpu_percent=20.0, frequency=2.63, power="unplugged"))
        self.assertIsNotNone(transition.ended_at)
        self.assertEqual(transition.end_reason, "power_unplugged")

    def test_low_cpu_with_low_frequency_does_not_flag(self) -> None:
        rule = CpuThrottlingRule(self.config)
        transitions = [
            rule.ingest(make_sample(offset, cpu_percent=2.0, frequency=0.40))
            for offset in range(0, 121, 10)
        ]
        self.assertFalse(any(item.started for item in transitions))

    def test_unknown_power_does_not_flag(self) -> None:
        rule = CpuThrottlingRule(self.config)
        transitions = [
            rule.ingest(make_sample(offset, power="unknown", reasons={"power_state": "API failure"}))
            for offset in range(0, 121, 10)
        ]
        self.assertFalse(any(item.started for item in transitions))

    def test_missing_frequency_does_not_flag(self) -> None:
        rule = CpuThrottlingRule(self.config)
        transitions = [
            rule.ingest(make_sample(offset, frequency=None, reasons={"cpu_frequency_ghz": "counter missing"}))
            for offset in range(0, 121, 10)
        ]
        self.assertFalse(any(item.started for item in transitions))

    def test_large_sampling_gap_does_not_claim_continuous_condition(self) -> None:
        rule = CpuThrottlingRule(self.config)
        offsets = [0, 10, 20, 30, 40, 50, 70, 80, 90, 100, 110, 120]
        transitions = [rule.ingest(make_sample(offset)) for offset in offsets]
        self.assertFalse(any(item.started for item in transitions))


class LocalPersistenceTests(unittest.TestCase):
    def test_unclosed_event_is_marked_interrupted_without_fake_end_time(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            database = Path(temporary) / "db.sqlite3"
            store = LocalStore(database)
            timestamp = make_sample(0).collected_at
            event_id = store.begin_event(AnomalyEvent(timestamp, timestamp, {"cpu_frequency_ghz": 0.4}))
            store.close()

            guard = SingleInstanceGuard(
                f"Local\\SuperBrain.Tests.InterruptedRecovery.{uuid4().hex}",
                Path(temporary) / "instance.lock",
            )
            self.assertTrue(guard.acquire())
            reopened = open_monitor_store(database, guard)
            event = reopened.recent_events(1)[0]
            end_evidence = json.loads(event["end_evidence_json"])
            self.assertEqual(event["id"], event_id)
            self.assertEqual(event["status"], "interrupted")
            self.assertIsNone(event["ended_at_utc"])
            self.assertEqual(end_evidence["reason"], "previous_session_not_closed")
            reopened.close()
            guard.release()

    def test_recovery_requires_an_acquired_instance_guard(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            store = LocalStore(Path(temporary) / "db.sqlite3")
            with self.assertRaises(RuntimeError):
                store.mark_interrupted_events()
            store.close()

    def test_event_evidence_power_change_and_history_survive_reopen(self) -> None:
        samples = [make_sample(offset) for offset in range(0, 61, 10)]
        samples.append(make_sample(70, cpu_percent=20.0, frequency=2.63, power="unplugged"))
        with tempfile.TemporaryDirectory() as temporary:
            database = Path(temporary) / "super-brain.sqlite3"
            store = LocalStore(database)
            controller = MonitorController(store, SequenceSampler(samples), MonitorConfig())
            controller.start()
            for _ in samples:
                controller.tick()
            controller.close()

            reopened = LocalStore(database)
            event = reopened.recent_events(1)[0]
            start_evidence = json.loads(event["start_evidence_json"])
            end_evidence = json.loads(event["end_evidence_json"])
            latest_sample = reopened.latest_sample()
            self.assertEqual(event["status"], "ended")
            self.assertIsNotNone(event["ended_at_utc"])
            self.assertEqual(start_evidence["average_cpu_percent"], 20.0)
            self.assertEqual(start_evidence["samples"][0]["cpu_frequency_ghz"], 0.4)
            self.assertEqual(end_evidence["reason"], "power_unplugged")
            self.assertEqual(latest_sample["power_state"], "unplugged")
            self.assertEqual(latest_sample["cpu_frequency_ghz"], 2.63)
            self.assertEqual(reopened.sample_count(), 8)
            reopened.close()

    def test_missing_metric_reason_is_persisted(self) -> None:
        sample = make_sample(0, frequency=None, reasons={"cpu_frequency_ghz": "PDH unavailable"})
        with tempfile.TemporaryDirectory() as temporary:
            store = LocalStore(Path(temporary) / "db.sqlite3")
            store.record_sample(sample)
            store.close()
            reopened = LocalStore(Path(temporary) / "db.sqlite3")
            row = reopened.latest_sample()
            self.assertIsNone(row["cpu_frequency_ghz"])
            self.assertEqual(json.loads(row["unavailable_reasons_json"])["cpu_frequency_ghz"], "PDH unavailable")
            reopened.close()


if __name__ == "__main__":
    unittest.main()
