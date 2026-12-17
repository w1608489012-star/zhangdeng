"""V2 adapter around the inherited V1 monitor and device profile services.

The caller creates a session only after an explicit device-lab action. The session
owns one LocalStore connection to the isolated database; MonitorController closes
that connection exactly once.
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Callable

from super_brain.config import MonitorConfig
from super_brain.device_profile import DeviceProfileService
from super_brain.monitor import MonitorController
from super_brain.sampler import create_system_sampler
from super_brain.storage import LocalStore

_FACT_LABELS = {
    "operating_system": "操作系统",
    "architecture": "系统架构",
    "cpu_name": "处理器名称",
    "physical_memory_bytes": "物理内存",
    "manufacturer": "设备制造商",
    "system_model": "设备型号",
}
_ALLOWED_FACT_KEYS = frozenset(_FACT_LABELS)


class DeviceMonitorSession:
    """One foreground monitoring session backed by V1 storage/controller APIs."""

    def __init__(
        self,
        database_path: Path,
        *,
        sampler_factory: Callable[[], object] = create_system_sampler,
        sample_interval_seconds: int = 10,
    ) -> None:
        self.database_path = Path(database_path)
        self.store = LocalStore(self.database_path)
        try:
            self.sampler = sampler_factory()
            config = MonitorConfig(
                sample_interval_seconds=sample_interval_seconds,
                observation_window_seconds=max(60, sample_interval_seconds),
            )
            config.validate()
            self.monitor = MonitorController(self.store, self.sampler, config)
            self.profile = DeviceProfileService(self.store, self.sampler)
        except BaseException:
            self.store.close()
            raise
        self.closed = False
        self.sample_count = 0
        self.last_sample = None
        self.last_sample_duration_ms = 0.0

    def start(self) -> None:
        self._ensure_open()
        self.monitor.start()

    def tick(self):
        self._ensure_open()
        result = self.monitor.tick()
        if result is None:
            return None
        sample, _transition = result
        self.sample_count += 1
        self.last_sample = sample
        return sample

    def pause(self) -> None:
        self._ensure_open()
        self.monitor.pause()

    def refresh_automatic_facts(self) -> tuple[list[dict[str, str]], int]:
        """Explicitly refresh V1 automatic facts; omit manual target notes."""
        self._ensure_open()
        inserted = self.profile.refresh_automatic_facts()
        rows = self.store.latest_device_facts()
        facts: list[dict[str, str]] = []
        for row in rows:
            key = str(row["fact_key"])
            if (key not in _ALLOWED_FACT_KEYS
                    or str(row["provenance"]) != "automatic"):
                continue
            value = str(row["fact_value"])
            if key == "physical_memory_bytes":
                try:
                    gib = int(value) / (1024 ** 3)
                    value = f"{gib:.1f} GiB"
                except (ValueError, OverflowError):
                    value = "读取值格式无效"
            facts.append({
                "key": key,
                "label": _FACT_LABELS[key],
                "value": value,
                "provenance": str(row["provenance"]),
                "recorded_at": str(row["recorded_at_utc"]),
                "source": str(row["evidence_source"]),
            })
        return facts, len(inserted)

    def close(self) -> None:
        if self.closed:
            return
        self.closed = True
        # MonitorController is the sole owner/closer of this session's store.
        self.monitor.close()

    def _ensure_open(self) -> None:
        if self.closed:
            raise RuntimeError("设备采样会话已关闭")
