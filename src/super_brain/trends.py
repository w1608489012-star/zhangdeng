"""Simple, explainable summaries built from locally stored samples and events."""

from __future__ import annotations

import json
from collections import Counter
from datetime import datetime
from typing import Any

from .storage import LocalStore

POWER_LABELS = {"plugged_in": "已插电", "unplugged": "未插电", "unknown": "未知"}
MAX_TREND_POINTS = 1000
MAX_REPORT_EVENTS = 500
MAX_POWER_CHANGES = 1000


class TrendAnalyzer:
    def __init__(self, store: LocalStore, sample_interval_seconds: int = 10) -> None:
        self.store = store
        self.sample_interval_seconds = max(1, int(sample_interval_seconds))

    def summarize(self) -> dict[str, Any]:
        aggregate = self.store.sample_aggregates()
        sample_count = int(aggregate["total"] or 0)
        cpu = _stats_from_row(aggregate, "cpu")
        frequency = _stats_from_row(aggregate, "frequency")
        memory = _stats_from_row(aggregate, "memory")
        missing = {
            "cpu_percent": int(aggregate["cpu_missing"] or 0),
            "cpu_frequency_ghz": int(aggregate["frequency_missing"] or 0),
            "memory_total_bytes": int(aggregate["memory_total_missing"] or 0),
            "memory_percent": int(aggregate["memory_missing"] or 0),
            "power_state": int(aggregate["power_unknown"] or 0),
        }
        invalid = {
            "cpu_percent": int(aggregate["cpu_invalid"] or 0),
            "cpu_frequency_ghz": int(aggregate["frequency_invalid"] or 0),
            "memory_total_bytes": int(aggregate["memory_total_invalid"] or 0),
            "memory_percent": int(aggregate["memory_invalid"] or 0),
            "power_state": int(aggregate["power_invalid"] or 0),
        }

        reasons: Counter[str] = Counter()
        power_changes: list[dict[str, str]] = []
        power_change_count = 0
        power_counts: Counter[str] = Counter()
        gap_count = 0
        largest_gap: float | None = None
        series: list[dict[str, Any]] = []
        previous_power: str | None = None
        previous_time: datetime | None = None
        point_slots = min(sample_count, MAX_TREND_POINTS)
        next_point_slot = 0
        gap_limit = self.sample_interval_seconds * 1.5

        # Stream the long history. Only the graph points and bounded detail lists
        # stay in memory, regardless of how many sampling rows the database holds.
        for index, row in enumerate(self.store.iter_samples()):
            power = str(row["power_state"])
            power_counts[power] += 1
            if previous_power is not None and power != previous_power:
                power_change_count += 1
                power_changes.append({
                    "time": str(row["collected_at_utc"]),
                    "from": POWER_LABELS.get(previous_power, previous_power),
                    "to": POWER_LABELS.get(power, power),
                })
                if len(power_changes) > MAX_POWER_CHANGES:
                    power_changes.pop(0)
            previous_power = power

            try:
                current_time = datetime.fromisoformat(str(row["collected_at_utc"]))
            except ValueError:
                current_time = None
            if current_time is not None:
                if previous_time is not None:
                    gap = (current_time - previous_time).total_seconds()
                    if gap > gap_limit:
                        gap_count += 1
                        largest_gap = gap if largest_gap is None else max(largest_gap, gap)
                previous_time = current_time

            try:
                values = json.loads(row["unavailable_reasons_json"] or "{}")
            except (TypeError, json.JSONDecodeError):
                reasons["不可用原因记录格式无效"] += 1
            else:
                if not isinstance(values, dict):
                    reasons["不可用原因记录格式无效"] += 1
                else:
                    for reason in values.values():
                        reasons[str(reason)] += 1

            if next_point_slot < point_slots:
                target_index = (
                    0 if point_slots == 1 else
                    round(next_point_slot * (sample_count - 1) / (point_slots - 1))
                )
                if index == target_index:
                    series.append(_sample_point(row))
                    next_point_slot += 1

        event_count, event_by_day = self.store.event_statistics()
        report_events = [dict(row) for row in self.store.report_events(MAX_REPORT_EVENTS)]
        unresolved = self.store.health_cases(unresolved_only=True)

        findings: list[str] = []
        if not sample_count:
            findings.append("尚无采样记录，当前没有历史趋势可分析。")
        else:
            if event_count:
                findings.append(
                    f"历史中记录了 {event_count} 次本地候选异常事件；这是规则记录，不是机器学习预测或硬件故障结论。"
                )
            else:
                findings.append("所存历史中未记录候选异常事件；这不代表不存在硬件问题。")
            if missing["cpu_frequency_ghz"]:
                findings.append(
                    f"有 {missing['cpu_frequency_ghz']} 条 CPU 频率缺失，频率统计只依据有效读数。"
                )
            if missing["cpu_percent"]:
                findings.append(
                    f"有 {missing['cpu_percent']} 条 CPU 使用率缺失，使用率统计只依据有效读数。"
                )
            invalid_total = sum(invalid.values())
            if invalid_total:
                findings.append(
                    f"发现 {invalid_total} 条越界或无效指标，趋势统计已剔除这些数值并单独计数。"
                )
            if gap_count:
                findings.append(
                    f"发现 {gap_count} 处采样间隔超过 {gap_limit:g} 秒的空档；空档时段不代表持续采样。"
                )
            if unresolved:
                findings.append(f"还有 {len(unresolved)} 条未解决或待观察的健康记录。")

        return {
            "sample_count": sample_count,
            "first_sample": aggregate["first_sample"],
            "last_sample": aggregate["last_sample"],
            "sample_interval_seconds": self.sample_interval_seconds,
            "cpu_percent": cpu,
            "cpu_frequency_ghz": frequency,
            "memory_percent": memory,
            "missing_counts": missing,
            "invalid_counts": invalid,
            "missing_reasons": reasons.most_common(),
            "gap_count": gap_count,
            "largest_gap_seconds": largest_gap,
            "power_counts": dict(power_counts),
            "power_change_count": power_change_count,
            "power_changes": power_changes,
            "power_changes_limited": power_change_count > len(power_changes),
            "event_count": event_count,
            "event_distribution_by_day": event_by_day,
            "events": report_events,
            "events_limited": event_count > len(report_events),
            "unresolved_cases": [dict(row) for row in unresolved],
            "sample_series": series,
            "sample_series_limited": sample_count > len(series),
            "findings": findings,
        }

    def format_text(self, summary: dict[str, Any] | None = None) -> str:
        data = summary or self.summarize()
        lines = ["历史趋势（基于本地 SQLite 记录）"]
        if data["sample_count"] == 0:
            lines.append("统计时间范围：暂无采样记录")
        else:
            lines.append(
                f"统计时间范围：{data['first_sample']} 至 {data['last_sample']} UTC；"
                f"共 {data['sample_count']} 条采样，配置间隔 {data['sample_interval_seconds']} 秒。"
            )
        lines.append(f"CPU 使用率：{_format_stats(data['cpu_percent'], '%')}")
        lines.append(f"CPU 频率：{_format_stats(data['cpu_frequency_ghz'], ' GHz')}")
        lines.append(f"内存使用率：{_format_stats(data['memory_percent'], '%')}")
        missing = data["missing_counts"]
        lines.append(
            "缺失数量：CPU 使用率 {cpu_percent}，CPU 频率 {cpu_frequency_ghz}，"
            "内存总量 {memory_total_bytes}，内存使用率 {memory_percent}，未知供电 {power_state}。".format(**missing)
        )
        invalid = data["invalid_counts"]
        lines.append(
            "无效 / 越界数量：CPU 使用率 {cpu_percent}，CPU 频率 {cpu_frequency_ghz}，"
            "内存总量 {memory_total_bytes}，内存使用率 {memory_percent}，电源状态 {power_state}。".format(**invalid)
        )
        lines.append(
            f"采样连续性：发现 {data['gap_count']} 个超过配置间隔 1.5 倍的空档；"
            f"最大空档 {_format_seconds(data['largest_gap_seconds'])}。"
        )
        lines.append(f"供电状态变化：{data['power_change_count']} 次。")
        for change in data["power_changes"][-10:]:
            lines.append(f"  {change['time']}：{change['from']} → {change['to']}")
        if data["power_changes_limited"]:
            lines.append("  仅保留最近 1000 次状态变化供展示；计数统计涵盖全部历史。")
        lines.append(f"疑似异常降频候选事件：{data['event_count']} 次。")
        for day, count in data["event_distribution_by_day"].items():
            lines.append(f"  {day}：{count} 次")
        if data["events_limited"]:
            lines.append("事件详情仅展示最近 500 条；次数及日期分布涵盖全部历史。")
        if data["missing_reasons"]:
            lines.append("数据不可用原因（按记录次数）：")
            lines.extend(f"  {reason}：{count} 次" for reason, count in data["missing_reasons"][:12])
        lines.append("可解释提示：")
        lines.extend(f"  - {finding}" for finding in data["findings"])
        lines.append("所有提示均来自规则与历史记录汇总，不构成预测或硬件故障诊断。")
        if data["sample_series"]:
            lines.append("采样走势图使用本地数据按时间均匀抽样，缺失值显示为 —；均匀抽样点末尾如下：")
            for sample in data["sample_series"][-30:]:
                cpu = _number(sample["cpu_percent"], "%")
                freq = _number(sample["cpu_frequency_ghz"], " GHz")
                power = POWER_LABELS.get(sample["power_state"], sample["power_state"])
                lines.append(f"  {sample['time']}｜CPU {cpu}｜频率 {freq}｜供电 {power}")
        return "\n".join(lines)


def _sample_point(row: Any) -> dict[str, Any]:
    cpu = _valid_number(row["cpu_percent"], 0.0, 100.0)
    frequency = _valid_number(row["cpu_frequency_ghz"], 0.1, 10.0)
    memory = _valid_number(row["memory_percent"], 0.0, 100.0)
    return {
        "time": str(row["collected_at_utc"]),
        "cpu_percent": cpu,
        "cpu_frequency_ghz": frequency,
        "memory_percent": memory,
        "power_state": str(row["power_state"]),
    }


def _stats_from_row(row: Any, prefix: str) -> dict[str, float | int | None]:
    return {
        "count": int(row[f"{prefix}_count"] or 0),
        "average": row[f"{prefix}_average"],
        "minimum": row[f"{prefix}_minimum"],
        "maximum": row[f"{prefix}_maximum"],
    }


def _valid_number(value: object, minimum: float, maximum: float) -> float | None:
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if minimum <= number <= maximum else None


def _format_stats(values: dict[str, float | int | None], suffix: str) -> str:
    if values["count"] == 0:
        return "数据不可用"
    return (
        f"有效 {values['count']} 条，平均 {float(values['average']):.2f}{suffix}，"
        f"最低 {float(values['minimum']):.2f}{suffix}，最高 {float(values['maximum']):.2f}{suffix}"
    )


def _number(value: object, suffix: str) -> str:
    return "—" if value is None else f"{float(value):.2f}{suffix}"


def _format_seconds(value: float | None) -> str:
    return "—" if value is None else f"{value:.1f} 秒"
