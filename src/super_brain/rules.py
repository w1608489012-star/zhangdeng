"""Deterministic local rules for suspected CPU frequency throttling."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from math import ceil
from statistics import mean
from typing import Any

from .config import MonitorConfig
from .models import AnomalyEvent, Sample


@dataclass(frozen=True)
class RuleTransition:
    started: AnomalyEvent | None = None
    ended_at: Sample | None = None
    end_reason: str | None = None
    end_evidence: dict[str, Any] | None = None


class CpuThrottlingRule:
    """Requires a full, gap-free window of plugged-in, low-frequency samples."""

    rule_name = "suspected_cpu_throttling"

    def __init__(self, config: MonitorConfig) -> None:
        config.validate()
        self.config = config
        self.samples: deque[Sample] = deque()
        self.active_event: AnomalyEvent | None = None
        # Permit small timer/UI scheduling jitter while rejecting long blind gaps.
        self.max_gap_seconds = config.sample_interval_seconds * 1.5

    def reset(self) -> None:
        self.samples.clear()
        self.active_event = None

    def ingest(self, sample: Sample) -> RuleTransition:
        self.samples.append(sample)
        cutoff = sample.monotonic_seconds - self.config.observation_window_seconds
        while len(self.samples) > 1 and self.samples[1].monotonic_seconds <= cutoff:
            self.samples.popleft()

        qualifies, window = self._qualifies(sample)
        if qualifies and self.active_event is None:
            assert window
            cpu_values = [item.cpu_percent for item in window]
            frequency_values = [item.cpu_frequency_ghz for item in window]
            evidence = {
                "rule": self.rule_name,
                "power_state": "plugged_in",
                "observation_window_seconds": self.config.observation_window_seconds,
                "configured_sample_interval_seconds": self.config.sample_interval_seconds,
                "frequency_threshold_ghz": self.config.max_frequency_ghz,
                "average_cpu_threshold_percent": self.config.min_average_cpu_percent,
                "average_cpu_percent": round(mean(value for value in cpu_values if value is not None), 3),
                "minimum_frequency_ghz": round(min(value for value in frequency_values if value is not None), 4),
                "maximum_frequency_ghz": round(max(value for value in frequency_values if value is not None), 4),
                "sample_count": len(window),
                "samples": [
                    {
                        "timestamp_utc": item.timestamp_utc,
                        "cpu_percent": item.cpu_percent,
                        "cpu_frequency_ghz": item.cpu_frequency_ghz,
                        "power_state": item.power_state,
                    }
                    for item in window
                ],
            }
            event = AnomalyEvent(
                started_at=window[0].collected_at,
                detected_at=sample.collected_at,
                evidence=evidence,
            )
            self.active_event = event
            return RuleTransition(started=event)

        if self.active_event and not qualifies:
            reason = self._end_reason(sample)
            evidence = {
                "timestamp_utc": sample.timestamp_utc,
                "power_state": sample.power_state,
                "cpu_percent": sample.cpu_percent,
                "cpu_frequency_ghz": sample.cpu_frequency_ghz,
                "reason": reason,
                "unavailable_reasons": dict(sample.unavailable_reasons),
            }
            self.active_event = None
            return RuleTransition(ended_at=sample, end_reason=reason, end_evidence=evidence)

        return RuleTransition()

    def _qualifies(self, current: Sample) -> tuple[bool, list[Sample]]:
        window = list(self.samples)
        if len(window) < 2:
            return False, window
        span = window[-1].monotonic_seconds - window[0].monotonic_seconds
        if span + 1e-6 < self.config.observation_window_seconds:
            return False, window
        # Include only samples in the completed observation window.
        cutoff = current.monotonic_seconds - self.config.observation_window_seconds
        # Retain a single sample just before the window boundary to prove that
        # the full interval was observed when the interval does not divide 60.
        window = [item for item in window if item.monotonic_seconds >= cutoff - self.max_gap_seconds]
        expected_minimum = ceil(self.config.observation_window_seconds / self.config.sample_interval_seconds) + 1
        if len(window) < expected_minimum:
            return False, window
        if window[0].monotonic_seconds > cutoff + self.max_gap_seconds:
            return False, window
        if any(
            later.monotonic_seconds - earlier.monotonic_seconds > self.max_gap_seconds
            for earlier, later in zip(window, window[1:])
        ):
            return False, window
        if any(
            item.power_state != "plugged_in"
            or item.cpu_frequency_ghz is None
            or item.cpu_percent is None
            or item.cpu_frequency_ghz > self.config.max_frequency_ghz
            for item in window
        ):
            return False, window
        return mean(item.cpu_percent for item in window if item.cpu_percent is not None) >= self.config.min_average_cpu_percent, window

    @staticmethod
    def _end_reason(sample: Sample) -> str:
        if sample.power_state == "unplugged":
            return "power_unplugged"
        if sample.power_state == "unknown":
            return sample.unavailable_reasons.get("power_state", "power_state_unavailable")
        if sample.cpu_frequency_ghz is None:
            return sample.unavailable_reasons.get("cpu_frequency_ghz", "cpu_frequency_unavailable")
        if sample.cpu_frequency_ghz > self.config.max_frequency_ghz:
            return "frequency_above_rule_limit"
        if sample.cpu_percent is None:
            return sample.unavailable_reasons.get("cpu_percent", "cpu_usage_unavailable")
        return "observation_window_no_longer_qualifies"
