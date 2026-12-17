"""Conservative resource coordination based only on fresh samples and existing events."""

from __future__ import annotations

import json
import math
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from .skills import SkillManifest
from .storage import LocalStore


@dataclass(frozen=True)
class DeviceHealthSnapshot:
    state: str  # normal, severe, or unknown
    observed_at_utc: datetime | None
    age_seconds: float | None
    reason: str
    anomaly_event_id: int | None = None


@dataclass(frozen=True)
class ResourceDecision:
    defer: bool
    warn_user: bool
    reason: str


class DeviceStatusProvider:
    def __init__(self, store: LocalStore, sample_interval_seconds: int) -> None:
        if sample_interval_seconds < 1:
            raise ValueError("sample_interval_seconds must be positive")
        self.store = store
        self.max_age_seconds = max(15, sample_interval_seconds * 3)

    def current(self, now: datetime | None = None) -> DeviceHealthSnapshot:
        return self.current_from_connection(
            self.store.connection, max_age_seconds=self.max_age_seconds, now=now,
        )

    @staticmethod
    def current_from_connection(
        connection: sqlite3.Connection,
        *,
        max_age_seconds: float,
        now: datetime | None = None,
    ) -> DeviceHealthSnapshot:
        """Evaluate the shared sample/event tables on a caller's transaction.

        This lets a scheduler make its resource decision atomically with a
        task claim, without opening another connection or taking a second
        hardware sample.
        """
        current_time = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
        sample = connection.execute(
            "SELECT * FROM samples ORDER BY collected_at_utc DESC, id DESC LIMIT 1"
        ).fetchone()
        if sample is None:
            return DeviceHealthSnapshot("unknown", None, None, "尚无本地监测样本")
        try:
            timestamp = datetime.fromisoformat(str(sample["collected_at_utc"])).astimezone(timezone.utc)
        except (TypeError, ValueError):
            return DeviceHealthSnapshot("unknown", None, None, "最近样本时间格式无效")
        age = (current_time - timestamp).total_seconds()
        if age < 0 or age > max_age_seconds:
            return DeviceHealthSnapshot("unknown", timestamp, age, "最近监测数据已过期或时间异常")

        cpu_percent = sample["cpu_percent"]
        frequency = sample["cpu_frequency_ghz"]
        power = str(sample["power_state"])
        if cpu_percent is None or frequency is None or power not in {"plugged_in", "unplugged"}:
            return DeviceHealthSnapshot("unknown", timestamp, age, "最近样本缺少有效的负载、频率或供电数据")
        try:
            cpu_value = float(cpu_percent)
            frequency_value = float(frequency)
        except (TypeError, ValueError, OverflowError):
            return DeviceHealthSnapshot("unknown", timestamp, age, "最近样本指标格式无效")
        if (
            not math.isfinite(cpu_value) or not 0.0 <= cpu_value <= 100.0
            or not math.isfinite(frequency_value) or not 0.1 <= frequency_value <= 10.0
        ):
            return DeviceHealthSnapshot("unknown", timestamp, age, "最近样本缺少有效的负载、频率或供电数据")

        try:
            active = next(
                (
                    event for event in connection.execute(
                        "SELECT * FROM anomaly_events ORDER BY started_at_utc DESC, id DESC LIMIT 100"
                    ).fetchall()
                    if event["status"] == "active"
                    and event["rule_name"] == "suspected_cpu_throttling"
                ),
                None,
            )
        except (sqlite3.Error, KeyError, IndexError, TypeError):
            return DeviceHealthSnapshot("unknown", timestamp, age, "历史异常记录格式无效，无法确认设备状态")
        if active is None:
            return DeviceHealthSnapshot("normal", timestamp, age, "有效新样本未关联进行中的严重异常规则")

        evidence: object
        frequency_threshold: float
        try:
            raw_evidence = active["start_evidence_json"]
            if not isinstance(raw_evidence, str):
                raise ValueError("异常证据必须是 JSON 文本")
            evidence = json.loads(raw_evidence)
            if not isinstance(evidence, dict) or evidence.get("rule") != "suspected_cpu_throttling":
                raise ValueError("异常证据结构或规则标识无效")

            numeric: dict[str, float] = {}
            for key in (
                "average_cpu_percent",
                "average_cpu_threshold_percent",
                "minimum_frequency_ghz",
                "frequency_threshold_ghz",
            ):
                value = evidence.get(key)
                if isinstance(value, bool) or not isinstance(value, (int, float)):
                    raise ValueError(f"异常证据字段类型无效：{key}")
                number = float(value)
                if not math.isfinite(number):
                    raise ValueError(f"异常证据字段不是有限数值：{key}")
                numeric[key] = number

            average_cpu = numeric["average_cpu_percent"]
            cpu_threshold = numeric["average_cpu_threshold_percent"]
            minimum_frequency = numeric["minimum_frequency_ghz"]
            frequency_threshold = numeric["frequency_threshold_ghz"]
            if (
                not 0.0 <= cpu_threshold <= average_cpu <= 100.0
                or not 0.1 <= minimum_frequency <= frequency_threshold <= 10.0
            ):
                raise ValueError("异常证据数值超出规则范围或彼此不一致")
        except (sqlite3.Error, KeyError, IndexError, TypeError, ValueError, OverflowError, json.JSONDecodeError):
            return DeviceHealthSnapshot(
                "unknown", timestamp, age, "历史异常证据损坏或不完整，无法确认设备状态",
                int(active["id"]),
            )

        if power == "plugged_in" and frequency_value <= frequency_threshold:
            return DeviceHealthSnapshot(
                "severe", timestamp, age,
                "有效新样本与现有 CPU 异常降频规则事件共同确认异常仍在持续",
                int(active["id"]),
            )
        return DeviceHealthSnapshot(
            "unknown", timestamp, age, "活动规则事件与最新样本证据不一致，不能用于自动暂缓",
            int(active["id"]),
        )


def evaluate_resource_policy(
    manifest: SkillManifest | None,
    *,
    origin: str,
    device_status: DeviceHealthSnapshot,
) -> ResourceDecision:
    """Only assistant-scheduled, explicitly nonessential/high-resource work may defer."""
    if origin == "user":
        return ResourceDecision(
            defer=False,
            warn_user=device_status.state in {"severe", "unknown"},
            reason=device_status.reason,
        )
    if origin != "assistant_background":
        return ResourceDecision(False, True, "任务来源未知，未自动暂缓")
    if manifest is None:
        return ResourceDecision(False, True, "任务资源声明未知，未自动暂缓")
    if manifest.essential or not manifest.high_resource:
        return ResourceDecision(False, False, "技能未同时标记为非必要和高资源消耗")
    if device_status.state == "severe":
        return ResourceDecision(True, False, "有效监测样本和既有规则共同确认严重异常")
    if device_status.state == "unknown":
        return ResourceDecision(False, True, f"设备状态未知，未自动暂缓：{device_status.reason}")
    return ResourceDecision(False, False, "当前没有已确认的严重异常")
