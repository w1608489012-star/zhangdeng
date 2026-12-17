"""V2 adapter around the inherited V1 monitor and device profile services.

The caller creates a session only after an explicit device-lab action. The session
owns one LocalStore connection to the isolated database; MonitorController closes
that connection exactly once.
"""
from __future__ import annotations

from datetime import datetime, timezone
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


class _CapturedDeviceFacts:
    """Feed one already-read hardware snapshot through the V1 profile service."""

    def __init__(self, facts: dict[str, tuple[object, str]]) -> None:
        self._facts = facts

    def device_facts(self) -> dict[str, tuple[object, str]]:
        return dict(self._facts)


class ManualObservationPartialSave(RuntimeError):
    def __init__(self, case_id: int) -> None:
        super().__init__("观察记录已创建，但笔记未保存")
        self.case_id = case_id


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
        """Read hardware facts once, persist through V1, and report this-read freshness."""
        self._ensure_open()
        observed_at = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
        before = self._latest_automatic_facts()
        snapshot = self.sampler.device_facts()
        if not isinstance(snapshot, dict):
            raise TypeError("device_facts must return a mapping")

        normalized: dict[str, tuple[object, str]] = {}
        for key, value in snapshot.items():
            if key not in _ALLOWED_FACT_KEYS:
                continue
            if not isinstance(value, (tuple, list)) or len(value) != 2:
                continue
            fact_value, source = value
            if fact_value is None or not str(fact_value).strip():
                continue
            normalized[str(key)] = (fact_value, str(source))

        # V1's DeviceProfileService remains the writer; the captured adapter
        # prevents a second sampler.device_facts() call in the same refresh.
        captured_profile = DeviceProfileService(self.store, _CapturedDeviceFacts(normalized))
        inserted = captured_profile.refresh_automatic_facts()
        after = self._latest_automatic_facts()
        facts: list[dict[str, str]] = []
        for key in sorted(_ALLOWED_FACT_KEYS):
            current = normalized.get(key)
            previous = before.get(key)
            persisted = after.get(key) or previous
            if current is not None:
                value, current_source = current
                current_text = str(value).strip()
                previous_text = str(previous["fact_value"]) if previous is not None else None
                if previous_text is None:
                    refresh_state = "current_new"
                elif previous_text == current_text:
                    refresh_state = "current_unchanged"
                else:
                    refresh_state = "current_changed"
                record = persisted
                facts.append(self._fact_view(
                    key,
                    record,
                    refresh_state=refresh_state,
                    observed_at=observed_at,
                    current_source=str(current_source),
                    current_value=current_text,
                ))
            elif persisted is not None:
                facts.append(self._fact_view(
                    key,
                    persisted,
                    refresh_state="historical_unverified",
                    observed_at=observed_at,
                ))
            else:
                facts.append({
                    "key": key,
                    "label": _FACT_LABELS[key],
                    "value": "不可用",
                    "provenance": "unknown",
                    "recorded_at": "",
                    "source": "",
                    "current_source": "",
                    "observed_at": observed_at,
                    "refresh_state": "unavailable",
                })
        return facts, len(inserted)

    def latest_automatic_facts_unverified(self) -> list[dict[str, str]]:
        """Return saved automatic facts after a failed refresh without claiming freshness."""
        self._ensure_open()
        rows = self._latest_automatic_facts()
        observed_at = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
        return [
            self._fact_view(
                key,
                row,
                refresh_state="historical_unverified",
                observed_at=observed_at,
            )
            for key, row in sorted(rows.items())
        ]

    def _latest_automatic_facts(self) -> dict[str, object]:
        return {
            str(row["fact_key"]): row
            for row in self.store.latest_device_facts()
            if str(row["provenance"]) == "automatic"
            and str(row["fact_key"]) in _ALLOWED_FACT_KEYS
        }

    @staticmethod
    def _fact_view(
        key: str,
        row,
        *,
        refresh_state: str,
        observed_at: str,
        current_source: str = "",
        current_value: str | None = None,
    ) -> dict[str, str]:
        value = current_value if current_value is not None else str(row["fact_value"])
        if key == "physical_memory_bytes":
            try:
                value = f"{int(value) / (1024 ** 3):.1f} GiB"
            except (ValueError, OverflowError):
                value = "读取值格式无效"
                refresh_state = "current_invalid"
        return {
            "key": key,
            "label": _FACT_LABELS[key],
            "value": value,
            "provenance": str(row["provenance"]),
            "recorded_at": str(row["recorded_at_utc"]),
            "source": str(row["evidence_source"]),
            "current_source": current_source,
            "observed_at": observed_at,
            "refresh_state": refresh_state,
        }

    def create_manual_observation(
        self,
        title: str,
        category: str,
        details: str,
        observation_note: str,
    ) -> int:
        """Create an explicitly requested manual observation in the isolated store."""
        self._ensure_open()
        title, category = title.strip(), category.strip()
        details, observation_note = details.strip(), observation_note.strip()
        if not title or not category or not details or not observation_note:
            raise ValueError("请填写问题类别、标题、问题内容和观察笔记")
        if len(title) > 160 or len(category) > 80 or len(details) > 4000 or len(observation_note) > 4000:
            raise ValueError("记录内容超过允许长度")
        case_id = self.store.create_health_case(
            title,
            category,
            status="open",
            provenance="manual",
            evidence_source="用户在 V2 隔离设备实验中的人工观察",
            details=details,
        )
        try:
            self.store.add_health_note(
                case_id,
                "observation",
                observation_note,
                provenance="manual",
                evidence_source="用户在 V2 隔离设备实验中的观察笔记",
            )
        except Exception as exc:
            raise ManualObservationPartialSave(case_id) from exc
        return case_id


    def close(self) -> None:
        if self.closed:
            return
        self.closed = True
        # MonitorController is the sole owner/closer of this session's store.
        self.monitor.close()

    def _ensure_open(self) -> None:
        if self.closed:
            raise RuntimeError("设备采样会话已关闭")

