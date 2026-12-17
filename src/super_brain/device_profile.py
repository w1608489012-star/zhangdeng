"""Device profile capture and provenance-aware local fact recording."""

from __future__ import annotations

from typing import Protocol

from .storage import LocalStore

TARGET_MODEL_KEY = "user_confirmed_target_model"
FACT_LABELS = {
    TARGET_MODEL_KEY: "用户确认的目标机型说明",
    "cpu_name": "CPU 名称",
    "physical_memory_bytes": "物理内存总量（字节）",
    "manufacturer": "制造商",
    "system_model": "系统型号",
    "operating_system": "操作系统",
    "architecture": "系统架构",
}


class DeviceFactSampler(Protocol):
    def device_facts(self) -> dict[str, tuple[object, str]]: ...


class DeviceProfileService:
    """Persists changes to hardware facts while keeping manual notes distinct."""

    def __init__(self, store: LocalStore, sampler: DeviceFactSampler) -> None:
        self.store = store
        self.sampler = sampler

    def initialize_profile(self) -> list[int]:
        """Capture facts available now and seed only the user-confirmed model note."""
        inserted = self.store.record_automatic_device_facts(self.sampler.device_facts())
        if not self.store.has_device_fact(TARGET_MODEL_KEY):
            self.store.record_device_fact(
                TARGET_MODEL_KEY,
                "惠普光影精灵 6 Pro",
                provenance="manual",
                evidence_source="用户在 SB-002 施工令中确认的目标设备型号",
                notes="这是用户提供的机型说明，不是本机实时硬件检测值。",
            )
        return inserted

    def refresh_automatic_facts(self) -> list[int]:
        return self.store.record_automatic_device_facts(self.sampler.device_facts())

    def add_manual_fact(
        self,
        key: str,
        value: str,
        source: str,
        notes: str = "",
        confidence: float | None = None,
    ) -> int:
        return self.store.record_device_fact(
            key,
            value,
            provenance="manual",
            evidence_source=source,
            confidence=confidence,
            notes=notes,
        )


def provenance_label(value: str) -> str:
    return {"automatic": "自动采集", "manual": "人工记录", "inferred": "推断结果"}.get(
        value, "未知来源"
    )


def fact_label(key: str) -> str:
    return FACT_LABELS.get(key, key)
