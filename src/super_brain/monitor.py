"""Synchronous monitor lifecycle; the GUI owns the only sampling timer."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Protocol

from .config import MonitorConfig
from .models import Sample
from .rules import CpuThrottlingRule, RuleTransition
from .storage import LocalStore


class Sampler(Protocol):
    def reset(self) -> None: ...
    def sample(self) -> Sample: ...


class MonitorController:
    """Coordinates sampling and persistence without starting worker processes."""

    def __init__(self, store: LocalStore, sampler: Sampler, config: MonitorConfig) -> None:
        self.store = store
        self.sampler = sampler
        self.rule = CpuThrottlingRule(config)
        self.running = False
        self.active_event_id: int | None = None

    def start(self) -> None:
        if self.running:
            return
        self.sampler.reset()
        self.rule.reset()
        self.running = True

    def tick(self) -> tuple[Sample, RuleTransition] | None:
        if not self.running:
            return None
        sample = self.sampler.sample()
        self.store.record_sample(sample)
        transition = self.rule.ingest(sample)
        if transition.started:
            self.active_event_id = self.store.begin_event(transition.started)
        elif transition.ended_at and self.active_event_id is not None:
            self.store.end_event(
                self.active_event_id,
                transition.ended_at.collected_at,
                transition.end_evidence or {"reason": transition.end_reason or "rule_no_longer_qualifies"},
            )
            self.active_event_id = None
        return sample, transition

    def pause(self) -> None:
        if not self.running:
            return
        try:
            if self.active_event_id is not None:
                now = datetime.now(timezone.utc)
                self.store.end_event(
                    self.active_event_id,
                    now,
                    {"timestamp_utc": now.isoformat(timespec="seconds"), "reason": "monitoring_paused"},
                )
        finally:
            self.active_event_id = None
            self.rule.reset()
            self.running = False

    def close(self) -> None:
        try:
            self.pause()
        finally:
            self.store.close()
