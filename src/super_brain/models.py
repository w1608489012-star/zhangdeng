"""Small data types shared by the sampler, rule engine, and storage layer."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Mapping


@dataclass(frozen=True)
class Sample:
    collected_at: datetime
    monotonic_seconds: float
    cpu_name: str | None = None
    cpu_percent: float | None = None
    cpu_frequency_ghz: float | None = None
    memory_total_bytes: int | None = None
    memory_percent: float | None = None
    power_state: str = "unknown"
    unavailable_reasons: Mapping[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.collected_at.tzinfo is None:
            raise ValueError("collected_at must include a timezone")
        if self.power_state not in {"plugged_in", "unplugged", "unknown"}:
            raise ValueError(f"unsupported power state: {self.power_state}")
        _validate_range(self.cpu_percent, 0.0, 100.0, "cpu_percent")
        _validate_range(self.cpu_frequency_ghz, 0.1, 10.0, "cpu_frequency_ghz")
        _validate_range(self.memory_percent, 0.0, 100.0, "memory_percent")
        if self.memory_total_bytes is not None and self.memory_total_bytes <= 0:
            raise ValueError("memory_total_bytes must be positive or unavailable")

    @property
    def timestamp_utc(self) -> str:
        return self.collected_at.astimezone(timezone.utc).isoformat(timespec="seconds")


@dataclass(frozen=True)
class AnomalyEvent:
    started_at: datetime
    detected_at: datetime
    evidence: Mapping[str, object]


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _validate_range(value: float | None, minimum: float, maximum: float, name: str) -> None:
    if value is None:
        return
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"{name} must be a finite number or unavailable") from exc
    if not math.isfinite(number) or not minimum <= number <= maximum:
        raise ValueError(f"{name} must be between {minimum} and {maximum} or unavailable")
