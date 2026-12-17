"""Bounded, deterministic explanations for existing scenario rule results.

This module is a presentation projection only. It does not evaluate rules,
read storage, grant permissions, or route actions.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Mapping

from .scenarios import (
    ScenarioRecommendation,
    _condition_label,
    _condition_value,
)

_STATE_LABELS = {
    "recommended": "当前规则条件符合（只读建议）",
    "attention": "需要注意",
    "caution": "谨慎查看",
    "not_matched": "条件未匹配",
    "unknown": "状态未知",
    "unavailable": "不可用",
    "disabled": "已停用",
}
_CONDITION_KEYS = frozenset({
    "power_state", "device_state", "queue_congested", "targets_configured",
})
_ITEM_STATES = frozenset({"ready", "attention", "unknown", "unavailable"})
_MAX_REASON_COUNT = 16
_MAX_REASON_CHARS = 320
_MAX_OUTPUT_CHARS = 12_000


@dataclass(frozen=True)
class EvidenceTiming:
    status: str  # fresh, expired, unknown
    captured_at_utc: str | None
    sample_time_utc: str | None
    age_seconds: float | None
    max_age_seconds: int
    note: str


@dataclass(frozen=True)
class ExplanationSection:
    title: str
    lines: tuple[str, ...]


@dataclass(frozen=True)
class RecommendationExplanation:
    conclusion: str
    timing: EvidenceTiming
    sections: tuple[ExplanationSection, ...]

    def render(self) -> str:
        lines = [self.conclusion]
        for section in self.sections:
            lines.extend(("", section.title))
            lines.extend(f"• {line}" for line in section.lines)
        rendered = "\n".join(lines)
        if len(rendered) > _MAX_OUTPUT_CHARS:
            rendered = rendered[:_MAX_OUTPUT_CHARS - 18].rstrip() + "\n…（内容已截断）"
        return rendered


def assess_evidence_timing(
    recommendation: ScenarioRecommendation,
    max_sample_age_seconds: int,
    *,
    now: datetime | None = None,
) -> EvidenceTiming:
    """Recalculate freshness from the recorded snapshot time at display time.

    Missing, malformed, naive, future, or internally inconsistent timestamps
    produce unknown. The reported age is advanced by elapsed time since capture
    so a previously fresh result naturally becomes expired when rendered later.
    """

    ttl = max(1, int(max_sample_age_seconds)) if type(max_sample_age_seconds) is int else 1
    evidence = getattr(recommendation, "evidence", None)
    if evidence is None:
        return EvidenceTiming("unknown", None, None, None, ttl, "设备样本与检查时间缺失")
    captured = _parse_aware_utc(getattr(evidence, "captured_at_utc", None))
    sample = _parse_aware_utc(getattr(evidence, "sample_time_utc", None))
    raw_age = getattr(evidence, "sample_age_seconds", None)
    current = now or datetime.now(timezone.utc)
    if not isinstance(current, datetime) or not _is_aware(current):
        return EvidenceTiming("unknown", _safe_timestamp(captured), _safe_timestamp(sample), None, ttl,
                              "当前时钟没有有效时区")
    current = current.astimezone(timezone.utc)

    if captured is None or sample is None:
        return EvidenceTiming("unknown", _safe_timestamp(captured), _safe_timestamp(sample), None, ttl,
                              "检查时间或设备样本时间缺失或格式无效")
    if captured > current or sample > current:
        return EvidenceTiming("unknown", _safe_timestamp(captured), _safe_timestamp(sample), None, ttl,
                              "记录时间晚于当前时间")
    if sample > captured:
        return EvidenceTiming("unknown", _safe_timestamp(captured), _safe_timestamp(sample), None, ttl,
                              "设备样本晚于检查时间")
    if type(raw_age) not in (int, float):
        return EvidenceTiming("unknown", _safe_timestamp(captured), _safe_timestamp(sample), None, ttl,
                              "样本年龄缺失或无效")
    try:
        reported = float(raw_age)
    except (TypeError, ValueError, OverflowError):
        return EvidenceTiming("unknown", _safe_timestamp(captured), _safe_timestamp(sample), None, ttl,
                              "样本年龄缺失或无效")
    if not math.isfinite(reported) or reported < 0:
        return EvidenceTiming("unknown", _safe_timestamp(captured), _safe_timestamp(sample), None, ttl,
                              "样本年龄缺失或无效")
    elapsed = (current - captured).total_seconds()
    observed_age = (current - sample).total_seconds()
    projected_age = reported + elapsed
    # The source stores timestamps to seconds. Allow at most a small rounding
    # difference, but reject a damaged or inconsistent age rather than trusting it.
    if abs(projected_age - observed_age) > 3:
        return EvidenceTiming("unknown", _safe_timestamp(captured), _safe_timestamp(sample), None, ttl,
                              "记录的样本年龄与时间戳不一致")
    age = max(projected_age, observed_age)
    status = "fresh" if age <= ttl else "expired"
    note = "在有效时间范围内" if status == "fresh" else "已超过有效时间上限"
    return EvidenceTiming(status, _safe_timestamp(captured), _safe_timestamp(sample), age, ttl, note)


def explain_recommendation(
    recommendation: ScenarioRecommendation,
    max_sample_age_seconds: int,
    *,
    now: datetime | None = None,
    paused: bool = False,
    do_not_disturb: bool = False,
) -> RecommendationExplanation:
    """Explain the supplied rule result using only its existing evidence."""

    timing = assess_evidence_timing(recommendation, max_sample_age_seconds, now=now)
    state = str(getattr(recommendation, "state", "unknown"))
    if timing.status == "expired":
        conclusion = "上次判断已过期；当前状态未知"
    elif timing.status == "unknown":
        conclusion = "当前状态未知；证据时效无法确认"
    else:
        conclusion = _STATE_LABELS.get(state, "状态未知")
    enabled = getattr(recommendation, "enabled", None) is True
    items = getattr(recommendation, "items", ())
    if not isinstance(items, (tuple, list)):
        items = ()
    if not enabled or state == "disabled":
        conclusion = "场景卡已停用" if timing.status == "fresh" else conclusion + "；场景卡已停用"

    matched: list[str] = []
    unmatched: list[str] = []
    unknown: list[str] = []
    conditions = getattr(recommendation, "conditions", {})
    conditions_valid = isinstance(conditions, Mapping)
    if not conditions_valid:
        conditions = {}
        unknown.append("条件结构损坏，无法解释")
    evidence = getattr(recommendation, "evidence", None)
    if evidence is None:
        evidence = object()
    actual: Mapping[str, object] = {
        "power_state": getattr(evidence, "power_state", "unknown"),
        "device_state": getattr(evidence, "device_state", "unknown"),
        "queue_congested": getattr(evidence, "queue_congested", None),
        "targets_configured": _target_configuration_value(recommendation),
    }
    for index, (key, expected) in enumerate(conditions.items()):
        if index >= 8:
            unknown.append("条件数量超过解释上限；其余条件未展开")
            break
        if key not in _CONDITION_KEYS:
            unknown.append("存在无法识别的条件字段")
            continue
        observed = actual[key]
        label = _condition_label(key)
        expected_label = _safe_condition_value(key, expected)
        observed_label = _safe_condition_value(key, observed)
        line = f"{label}：要求 {expected_label}；记录值 {observed_label}"
        if not _condition_is_valid(key, expected) or not _condition_is_valid(key, observed):
            unknown.append(line)
        elif timing.status != "fresh":
            unknown.append(f"{label}：证据时效未知或已过期")
        elif observed is None or observed == "unknown":
            unknown.append(line)
        elif type(expected) is not type(observed) or expected != observed:
            unmatched.append(line)
        else:
            matched.append(line)
    raw_reasons = getattr(recommendation, "reasons", ())
    if not isinstance(raw_reasons, (tuple, list)):
        raw_reasons = ()
    reasons = tuple(
        _bounded_line(reason)
        for reason in raw_reasons[:_MAX_REASON_COUNT]
        if isinstance(reason, str) and reason.strip()
    )
    if not reasons:
        reasons = ("规则引擎没有提供可展示的判定原因",)
    if not conditions and conditions_valid:
        if any("场景条件数据损坏" in reason for reason in reasons):
            unknown.append("规则条件配置已被记录为损坏，不能据此判断符合条件")
        else:
            matched.append("没有配置额外匹配条件；此项本身不代表设备健康或获得执行权限")

    device_state = getattr(evidence, "device_state", "unknown")
    device_reason = getattr(evidence, "device_reason", "")
    queue_state = getattr(evidence, "queue_congested", None)
    if timing.status != "fresh":
        device_lines = ["设备状态：未知（上次证据已过期或无法验证时效）"]
        queue_state = None
    else:
        device_lines = [f"设备状态：{_safe_condition_value('device_state', device_state)}"]
    if isinstance(device_reason, str) and device_reason.strip():
        device_lines.append("设备记录依据（本次快照）：" + _bounded_line(device_reason))
    if queue_state is None:
        device_lines.append("任务队列：状态未知")
    else:
        device_lines.append("任务队列：" + _safe_condition_value("queue_congested", queue_state))
    target_counts = _target_state_counts(recommendation)
    if timing.status != "fresh":
        target_counts = ["目标状态（上次检查快照，非当前授权或可执行性）：" + line for line in target_counts]
    else:
        target_counts = ["目标状态（上次检查快照）：" + line for line in target_counts]
    device_lines.extend(target_counts)

    timing_lines = [
        f"本次检查时间：{timing.captured_at_utc or '不可用'}",
        f"设备样本时间：{timing.sample_time_utc or '不可用'}",
        f"显示时样本年龄：{_age_text(timing.age_seconds)}；有效上限：{timing.max_age_seconds} 秒",
        f"时效结论：{timing.note}",
    ]

    limitations: list[str] = []
    if timing.status == "unknown":
        limitations.append("关键时间或样本数据缺失、无效或互相矛盾；不能据此判断为正常。")
    elif timing.status == "expired":
        limitations.append("本次快照已过期；不能作为当前状态或当前可执行性的依据。")
    if state in {"unknown", "unavailable"} or not enabled:
        limitations.append("卡片状态未知、不可用或已停用时，不得把入口视为可执行。")
    if state == "unknown":
        limitations.append("规则引擎无法验证当前条件；不能据此判断为正常或无风险。")
    if timing.status != "fresh":
        limitations.append("入口和权限状态只对应旧快照；不能代表当前目标或当前可执行性。")
    if any(getattr(item, "permission_state", "unknown") != "已配置" for item in items):
        limitations.append("入口授权仍由原模块在操作时检查；此处展示不授予权限。")
    limitations.append("这是既有本地确定性规则的解释，不是机器学习预测，也不保证结果。")
    if paused:
        limitations.append("全局情境建议已暂停。")
    if do_not_disturb:
        limitations.append("勿扰模式已开启；不会由此恢复主动提醒。")

    next_steps: list[str] = []
    if timing.status != "fresh":
        next_steps.append("使用现有“刷新建议”手动重新读取状态。")
    elif not enabled or state in {"disabled", "unavailable", "unknown"}:
        next_steps.append("进入现有模块或本地自检查看目标、技能和授权状态。")
    else:
        if items:
            next_steps.append("选择入口后可打开原模块查看；工作空间或工作流可进入现有准备 / 预览流程。")
        else:
            next_steps.append("可手动刷新后再检查；当前没有可打开的已配置入口。")
    next_steps.append("查看依据或准备预览不会执行操作，也不会代替底层逐次授权。")

    why_lines: list[str] = []
    if matched:
        why_lines.append("符合：")
        why_lines.extend("  " + line for line in matched)
    if unmatched:
        why_lines.append("未匹配：")
        why_lines.extend("  " + line for line in unmatched)
    if unknown:
        why_lines.append("未知 / 无法验证：")
        why_lines.extend("  " + line for line in unknown)
    why_lines.append("规则引擎记录的原因（对应本次快照）：")
    why_lines.extend("  " + line for line in reasons)
    why_lines.append("设备、队列与引用目标（本次检查快照）：")
    why_lines.extend("  " + line for line in device_lines)

    sections = (
        ExplanationSection("一、结论", (conclusion,)),
        ExplanationSection("二、为什么", tuple(why_lines[:40])),
        ExplanationSection("三、证据与时效", tuple(timing_lines)),
        ExplanationSection("四、限制", tuple(dict.fromkeys(limitations))[:12]),
        ExplanationSection("五、安全下一步", tuple(dict.fromkeys(next_steps))),
    )
    return RecommendationExplanation(conclusion, timing, sections)


def _target_configuration_value(recommendation: ScenarioRecommendation) -> bool | None:
    items = getattr(recommendation, "items", ())
    if not isinstance(items, (tuple, list)):
        return None
    if not items:
        return False
    if any(getattr(item, "state", "unknown") == "unknown" for item in items):
        return None
    return all(getattr(item, "state", "unknown") == "ready" for item in items)


def _target_state_counts(recommendation: ScenarioRecommendation) -> list[str]:
    counts = {state: 0 for state in _ITEM_STATES}
    items = getattr(recommendation, "items", ())
    if not isinstance(items, (tuple, list)):
        return ["引用目标状态：未知"]
    for item in items[:8]:
        state = getattr(item, "state", "unknown")
        counts[state if state in counts else "unknown"] += 1
    if not items:
        return ["引用目标：没有配置"]
    return [
        "引用目标状态：" + "、".join(
            f"{label} {counts[key]} 项" for key, label in (
                ("ready", "可用"), ("attention", "需注意"),
                ("unknown", "未知"), ("unavailable", "不可用"),
            ) if counts[key]
        )
    ]


def _parse_aware_utc(value: object) -> datetime | None:
    if not isinstance(value, str) or len(value) > 64:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (TypeError, ValueError, OverflowError):
        return None
    if not _is_aware(parsed):
        return None
    try:
        return parsed.astimezone(timezone.utc)
    except (ValueError, OverflowError):
        return None


def _is_aware(value: datetime) -> bool:
    return value.tzinfo is not None and value.utcoffset() is not None


def _safe_timestamp(value: datetime | None) -> str | None:
    return value.isoformat(timespec="seconds") if value is not None else None


def _age_text(value: float | None) -> str:
    return f"{value:.1f} 秒" if value is not None and math.isfinite(value) else "未知"


def _bounded_line(value: str) -> str:
    clean = " ".join(value.split())
    return clean[:_MAX_REASON_CHARS] + ("…" if len(clean) > _MAX_REASON_CHARS else "")


def _condition_is_valid(key: str, value: object) -> bool:
    if key == "power_state":
        return isinstance(value, str) and value in {"plugged_in", "unplugged"}
    if key == "device_state":
        return isinstance(value, str) and value in {"normal", "severe"}
    if key in {"queue_congested", "targets_configured"}:
        return type(value) is bool
    return False


def _safe_condition_value(key: str, value: object) -> str:
    if not _condition_is_valid(key, value):
        return "未知 / 数据不可用"
    return _condition_value(key, value)
