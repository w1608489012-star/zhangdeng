"""Bounded read-only device explanations and local brief summaries."""

from __future__ import annotations

import json
import math
import sqlite3
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterator

from .config import MonitorConfig
from .resource_policy import DeviceHealthSnapshot, DeviceStatusProvider
from .rules import CpuThrottlingRule
from .storage import SCHEMA_VERSION

SQLITE_BUSY_TIMEOUT_MS = 150
MAX_READ_SECONDS = 0.75
MAX_EVIDENCE_BYTES = 128 * 1024
MAX_BRIEF_ITEMS = 5
MAX_RECENT_EVENTS = 5

_END_REASONS = {
    "power_unplugged": "记录到供电状态变为未插电。",
    "frequency_above_rule_limit": "后续采样频率高于当时规则阈值，候选事件结束。",
    "power_state_unavailable": "后续采样无法读取供电状态。",
    "cpu_frequency_unavailable": "后续采样无法读取 CPU 频率。",
    "cpu_usage_unavailable": "后续采样无法读取 CPU 使用率。",
    "observation_window_no_longer_qualifies": "后续观察窗口不再满足候选规则。",
    "monitoring_paused": "监测被暂停；该记录不代表硬件异常已经恢复。",
    "previous_session_not_closed": "上一程序会话中断；数据库未记录实际结束时间。",
    "rule_no_longer_qualifies": "后续观察窗口不再满足候选规则。",
}
_ALERT_LABELS = {
    "device:suspected_cpu_throttling": "疑似持续异常降频提醒",
    "device:power_changed": "供电状态变化提醒",
}
_ALERT_STATES = {
    "new": "新提醒", "ongoing": "持续中", "acknowledged": "已确认", "unknown": "状态未知",
}
_ALLOWED_TABLES = {
    "samples", "anomaly_events", "health_cases", "tasks", "workflow_approvals",
    "coordination_jobs", "coordination_alerts", "scenario_advice_settings",
}


class InsightCancelled(RuntimeError):
    """Raised when a user closes an in-progress read-only summary."""


@dataclass(frozen=True)
class DiagnosticExplanation:
    generated_at_local: str
    state: str
    current_summary: str
    current_sample_id: int | None
    current_sample_time_utc: str | None
    sample_age_seconds: float | None
    event_id: int | None
    event_status: str | None
    event_started_at_utc: str | None
    event_detected_at_utc: str | None
    event_ended_at_utc: str | None
    event_summary: str
    evidence_lines: tuple[str, ...]
    limitations: tuple[str, ...]
    next_steps: tuple[str, ...]
    unavailable_reason: str = ""


@dataclass(frozen=True)
class BriefItem:
    item_id: str
    category: str
    title: str
    summary: str
    timestamp_utc: str | None
    source_id: str | None
    entry_point: str


@dataclass(frozen=True)
class DailyBrief:
    generated_at_local: str
    state: str
    items: tuple[BriefItem, ...]
    notices: tuple[str, ...]
    unavailable_reason: str = ""


class LocalInsightService:
    """Use a short-lived SQLite read-only connection for each explicit view."""

    def __init__(self, database_path: Path, config: MonitorConfig, *, now=None) -> None:
        config.validate()
        self.database_path = Path(database_path)
        self.config = config
        self.now = now or (lambda: datetime.now(timezone.utc))

    @contextmanager
    def _connection(self, cancel_event: threading.Event | None) -> Iterator[sqlite3.Connection]:
        self._check_cancel(cancel_event)
        if not self.database_path.is_file():
            raise FileNotFoundError("database_unavailable")
        started = time.monotonic()
        uri = self.database_path.resolve().as_uri() + "?mode=ro"
        connection = sqlite3.connect(uri, uri=True, timeout=SQLITE_BUSY_TIMEOUT_MS / 1000)
        try:
            connection.row_factory = sqlite3.Row
            connection.execute(f"PRAGMA busy_timeout = {SQLITE_BUSY_TIMEOUT_MS}")
            connection.execute("PRAGMA query_only = ON")

            def stop_query() -> int:
                return int(
                    (cancel_event is not None and cancel_event.is_set())
                    or time.monotonic() - started > MAX_READ_SECONDS
                )

            connection.set_progress_handler(stop_query, 500)
            connection.execute("BEGIN")
            yield connection
        finally:
            try:
                if connection.in_transaction:
                    connection.rollback()
            finally:
                connection.close()

    def explain_device(self, cancel_event: threading.Event | None = None) -> DiagnosticExplanation:
        generated = self._generated_local()
        try:
            with self._connection(cancel_event) as connection:
                if not self._schema_is_current(connection):
                    return self._unknown_explanation(generated, "数据库结构版本未知或与当前程序不一致。")
                sample_columns = {"id", "collected_at_utc", "cpu_percent", "cpu_frequency_ghz", "power_state"}
                event_columns = {
                    "id", "rule_name", "started_at_utc", "detected_at_utc", "ended_at_utc",
                    "status", "start_evidence_json", "end_evidence_json",
                }
                if not self._has_columns(connection, "samples", sample_columns):
                    return self._unknown_explanation(generated, "采样表缺少必要字段。")
                if not self._has_columns(connection, "anomaly_events", event_columns):
                    return self._unknown_explanation(generated, "候选事件表缺少必要字段。")
                sample = connection.execute(
                    """SELECT id, collected_at_utc, cpu_percent, cpu_frequency_ghz, power_state
                         FROM samples ORDER BY collected_at_utc DESC, id DESC LIMIT 1"""
                ).fetchone()
                events = connection.execute(
                    """SELECT id, rule_name, started_at_utc, detected_at_utc, ended_at_utc,
                              status, length(start_evidence_json) AS start_size,
                              substr(start_evidence_json, 1, ?) AS start_evidence,
                              length(end_evidence_json) AS end_size,
                              substr(end_evidence_json, 1, ?) AS end_evidence
                         FROM anomaly_events WHERE rule_name = ?
                         ORDER BY started_at_utc DESC, id DESC LIMIT ?""",
                    (MAX_EVIDENCE_BYTES + 1, MAX_EVIDENCE_BYTES + 1,
                     CpuThrottlingRule.rule_name, MAX_RECENT_EVENTS),
                ).fetchall()
                snapshot = DeviceStatusProvider.current_from_connection(
                    connection, max_age_seconds=max(15, self.config.sample_interval_seconds * 3),
                    now=self.now(),
                )
                return self._build_explanation(generated, sample, events, snapshot)
        except InsightCancelled:
            raise
        except sqlite3.Error as exc:
            if cancel_event is not None and cancel_event.is_set():
                raise InsightCancelled("summary_cancelled") from None
            reason = ("本地数据库正忙，诊断暂不可判定。" if _is_busy_or_interrupted(exc)
                      else "本地诊断数据暂不可读取。")
            return self._unknown_explanation(generated, reason)
        except (OSError, ValueError, TypeError):
            return self._unknown_explanation(generated, "本地诊断数据暂不可读取。")
        except Exception:
            return self._unknown_explanation(generated, "诊断数据结构无法确认，当前状态未知。")

    def today_brief(self, cancel_event: threading.Event | None = None) -> DailyBrief:
        generated = self._generated_local()
        try:
            with self._connection(cancel_event) as connection:
                if not self._schema_is_current(connection):
                    return self._unknown_brief(generated, "数据库结构版本未知或与当前程序不一致。")
                items: list[BriefItem] = []
                notices: list[str] = []
                source_unknown = False
                sample = None
                snapshot = DeviceHealthSnapshot("unknown", None, None, "设备数据不可读取")
                device_columns = {"id", "collected_at_utc", "cpu_percent", "cpu_frequency_ghz", "power_state"}
                event_columns = {
                    "id", "rule_name", "started_at_utc", "detected_at_utc", "ended_at_utc",
                    "status", "start_evidence_json", "end_evidence_json",
                }
                device_available = (
                    self._has_columns(connection, "samples", device_columns)
                    and self._has_columns(connection, "anomaly_events", event_columns)
                )
                if device_available:
                    sample = connection.execute(
                        """SELECT id, collected_at_utc, cpu_percent, cpu_frequency_ghz, power_state
                             FROM samples ORDER BY collected_at_utc DESC, id DESC LIMIT 1"""
                    ).fetchone()
                    snapshot = DeviceStatusProvider.current_from_connection(
                        connection, max_age_seconds=max(15, self.config.sample_interval_seconds * 3),
                        now=self.now(),
                    )
                    recent_events = connection.execute(
                        """SELECT id, started_at_utc, ended_at_utc, status
                             FROM anomaly_events WHERE rule_name = ?
                             ORDER BY started_at_utc DESC, id DESC LIMIT ?""",
                        (CpuThrottlingRule.rule_name, MAX_RECENT_EVENTS),
                    ).fetchall()
                    item = self._brief_device_item(sample, recent_events, snapshot)
                    if item is not None:
                        items.append(item)
                else:
                    notices.append("设备采样或候选事件结构不可读取；设备状态未知。")
                    source_unknown = True

                if self._has_columns(connection, "health_cases", {"id", "status"}):
                    count = self._count_statuses(
                        connection, "health_cases", "status", ("open", "monitoring"),
                    )
                    if count:
                        health_source = self._latest_source(
                            connection, "health_cases", "id", "updated_at_utc", "status",
                            ("open", "monitoring"),
                        )
                        if health_source is None:
                            source_unknown = True
                        items.append(BriefItem(
                            "health_cases", "健康记录", "有未解决或观察中的健康记录",
                            f"本地记录 {count} 条；简报不读取标题、详情或人工备注正文。",
                            health_source[1] if health_source else None,
                            f"health_cases#{health_source[0]}" if health_source else None,
                            "health_records",
                        ))
                else:
                    notices.append("健康记录数量暂不可读取。")
                    source_unknown = True

                pending_tasks = (
                    self._count_statuses(connection, "tasks", "status", ("pending", "awaiting_authorization"))
                    if self._has_columns(connection, "tasks", {"status"}) else None
                )
                pending_approvals = self._count_pending_approvals(connection)
                queue_waiting = (
                    self._count_statuses(
                        connection, "coordination_jobs", "state",
                        ("queued", "deferred", "waiting_authorization", "waiting_approval"),
                    ) if self._has_columns(connection, "coordination_jobs", {"state"}) else None
                )
                needs_review = (
                    self._count_statuses(
                        connection, "coordination_jobs", "state", ("needs_review", "unknown"),
                    ) if self._has_columns(connection, "coordination_jobs", {"state"}) else None
                )
                if any(value is None for value in
                       (pending_tasks, pending_approvals, queue_waiting, needs_review)):
                    source_unknown = True
                if any(value is not None and value > 0 for value in
                       (pending_tasks, pending_approvals, queue_waiting, needs_review)):
                    pending_source = self._latest_pending_source(
                        connection, pending_tasks, pending_approvals, queue_waiting, needs_review,
                    )
                    if pending_source is None:
                        source_unknown = True
                    detail = (
                        f"待处理任务 {pending_tasks if pending_tasks is not None else '未知'}；"
                        f"未过期工作流审批 {pending_approvals if pending_approvals is not None else '未知'}；"
                        f"队列等待 {queue_waiting if queue_waiting is not None else '未知'}；"
                        f"需复核队列项 {needs_review if needs_review is not None else '未知'}。"
                        + (f"最近来源：{pending_source[0]}。" if pending_source else "来源时间暂不可读取。")
                    )
                    items.append(BriefItem(
                        "pending_work", "任务状态", "存在待处理任务或审批",
                        detail, pending_source[2] if pending_source else None,
                        pending_source[1] if pending_source else None,
                        "workflows" if pending_source and pending_source[1].startswith("workflow_approvals#")
                        else "coordination",
                    ))
                elif any(value is None for value in
                         (pending_tasks, pending_approvals, queue_waiting, needs_review)):
                    notices.append("部分任务或审批数量暂不可读取。")

                settings = self._scenario_settings(connection)
                if settings is None:
                    notices.append("情境建议的暂停 / 勿扰状态未知；简报未生成情境卡或提醒。")
                    source_unknown = True
                elif settings["paused"]:
                    notices.append("现有情境建议处于暂停状态；本简报没有生成情境建议。")
                elif settings["do_not_disturb"]:
                    notices.append("现有情境建议启用了勿扰；本简报没有生成情境建议。")

                alerts = self._active_alerts(connection)
                if alerts is None:
                    notices.append("现有设备提醒暂不可读取。")
                    source_unknown = True
                else:
                    device_event = next((item for item in items if item.category == "设备事件"), None)
                    current_event_id = (
                        device_event.source_id if device_event is not None
                        else (str(snapshot.anomaly_event_id) if snapshot.state == "severe"
                              and snapshot.anomaly_event_id is not None else None)
                    )
                    for alert in alerts:
                        title = _ALERT_LABELS.get(str(alert["dedupe_key"]))
                        if title is None:
                            continue
                        evidence_id = alert["current_evidence_id"]
                        if current_event_id is not None and str(current_event_id) == str(evidence_id):
                            continue
                        state_label = _ALERT_STATES.get(str(alert["state"]), "状态未知")
                        if str(alert["evidence_state"]) != "valid":
                            state_label = "证据状态未知"
                        items.append(BriefItem(
                            f"alert:{int(alert['alert_id'])}", "设备提醒", title,
                            f"{state_label}；最近记录时间 {self._display_timestamp(alert['last_seen_at_utc'])}。",
                            self._safe_timestamp(alert["last_seen_at_utc"]),
                            str(int(alert["alert_id"])), "coordination",
                        ))
                        if len(items) >= MAX_BRIEF_ITEMS:
                            break

                self._check_cancel(cancel_event)
                result_items = tuple(items[:MAX_BRIEF_ITEMS])
                if not result_items:
                    if source_unknown:
                        notices.append("部分摘要来源不可读取；目前没有足够信息确认不存在待关注事项。")
                    else:
                        notices.append("暂无需要关注的已记录事项；这不代表电脑完全正常。")
                return DailyBrief(
                    generated, "partial" if source_unknown else "available",
                    result_items, tuple(notices),
                )
        except InsightCancelled:
            raise
        except sqlite3.Error as exc:
            if cancel_event is not None and cancel_event.is_set():
                raise InsightCancelled("summary_cancelled") from None
            reason = ("本地数据库正忙，简报暂不可判定。" if _is_busy_or_interrupted(exc)
                      else "简报数据暂不可读取。")
            return self._unknown_brief(generated, reason)
        except (OSError, ValueError, TypeError):
            return self._unknown_brief(generated, "简报数据暂不可读取。")
        except Exception:
            return self._unknown_brief(generated, "简报数据结构无法确认，当前状态未知。")

    def _build_explanation(self, generated, sample, events, snapshot):
        sample_id = int(sample["id"]) if sample is not None and type(sample["id"]) is int else None
        sample_time = self._safe_timestamp(sample["collected_at_utc"]) if sample is not None else None
        age = snapshot.age_seconds
        if sample is None:
            state, current = "unknown_no_sample", "暂无本地采样记录；当前设备状态未知。"
        elif sample_time is None:
            state, current = "unknown_invalid_time", "最近采样时间格式无效；当前设备状态未知。"
        elif snapshot.state == "unknown":
            state = self._unknown_sample_state(sample, snapshot)
            current = self._current_unknown_summary(sample, snapshot)
        elif snapshot.state == "severe":
            state = "severe_candidate"
            current = "最新有效采样与现有持续异常规则事件共同满足严重候选条件；这不是硬件故障确认。"
        else:
            state, current = self._no_current_event_summary(sample)

        selected = None
        if snapshot.anomaly_event_id is not None:
            selected = next((row for row in events if row["id"] == snapshot.anomaly_event_id), None)
        if selected is None and events:
            selected = events[0]
        event_id = int(selected["id"]) if selected is not None and type(selected["id"]) is int else None
        raw_event_status = str(selected["status"]) if selected is not None else None
        event_status = raw_event_status if raw_event_status in {"active", "ended", "interrupted"} else (
            "unknown" if selected is not None else None
        )
        event_start = self._safe_timestamp(selected["started_at_utc"]) if selected is not None else None
        event_detected = self._safe_timestamp(selected["detected_at_utc"]) if selected is not None else None
        event_ended = self._safe_timestamp(selected["ended_at_utc"]) if selected is not None else None
        evidence_lines: list[str] = []
        event_summary = "没有找到已记录的疑似异常降频事件。无历史事件不代表电脑完全健康。"
        if selected is not None:
            facts = self._decode_event_evidence(selected)
            if facts is None:
                event_summary = "找到候选事件记录，但其证据缺失、超限或格式无效；不能据此判定故障。"
                if state not in {"unknown_stale_sample", "unknown_no_sample", "unknown_invalid_time"}:
                    state = "unknown_event_evidence"
            else:
                evidence_lines.extend(self._evidence_lines(facts))
                if event_status == "active":
                    if snapshot.state == "severe" and snapshot.anomaly_event_id == event_id:
                        event_summary = "候选规则事件仍在记录中，且最新有效采样与规则证据一致；只能称为持续严重候选。"
                    else:
                        event_summary = "数据库保留进行中事件，但最新证据不能确认其当前仍持续；状态未知。"
                        if state not in {"unknown_stale_sample", "unknown_no_sample", "unknown_invalid_time"}:
                            state = "unknown_active_event"
                elif event_status == "ended":
                    if event_ended is None:
                        event_summary = "事件状态标记为已结束，但实际结束时间缺失；不能确认结束时间。"
                        if state not in {"unknown_stale_sample", "unknown_no_sample", "unknown_invalid_time"}:
                            state = "unknown_event_time"
                    else:
                        reason = self._decode_end_reason(selected)
                        event_summary = "历史候选事件已记录结束时间。" + (reason or "结束原因证据不可用。")
                elif event_status == "interrupted":
                    event_ended = None
                    event_summary = "上一程序会话留下中断记录；没有记录实际结束时间，不能断言异常已经恢复。"
                else:
                    event_summary = "事件状态值无法识别；当前不能解释该历史记录。"
                    if state not in {"unknown_stale_sample", "unknown_no_sample", "unknown_invalid_time"}:
                        state = "unknown_event_state"
            if event_start:
                evidence_lines.append(f"候选事件开始时间（UTC）：{event_start}")
            if event_detected:
                evidence_lines.append(f"规则记录时间（UTC）：{event_detected}")
            if event_status == "ended" and event_ended:
                evidence_lines.append(f"记录的结束时间（UTC）：{event_ended}")
            evidence_lines.append(f"本地可追溯记录：anomaly_events #{event_id if event_id is not None else '未知'}")
        if sample_time:
            evidence_lines.insert(0, f"最新样本时间（UTC）：{sample_time}；采样行 ID：{sample_id or '未知'}")
        if age is not None and math.isfinite(age):
            age_line = (f"样本年龄：{age:.0f} 秒" if age >= 0
                        else "样本时间位于当前时间之后；时钟或记录时间异常。")
            evidence_lines.insert(1 if sample_time else 0, age_line)
        if sample is not None:
            evidence_lines.extend(self._sample_metric_lines(sample))
        return DiagnosticExplanation(
            generated, state, current, sample_id, sample_time, age,
            event_id, event_status, event_start, event_detected, event_ended,
            event_summary, tuple(evidence_lines),
            (
                "该规则只识别特定供电、负载、频率和连续观察条件下的候选现象；阈值尚未针对目标电脑校准。",
                "频率记录不能单独证明适配器、主板、散热或其他硬件损坏；本说明没有故障概率。",
                "温度仅在现有采样接口实际提供时才可参考；当前不会新增温度采集。",
            ),
            (
                "先人工查看当前电源连接，并核对适配器型号与规格；本程序不会更改供电或保护设置。",
                "可在历史趋势中核对频率、负载与采样间隔；需要时打开健康记录查看关联证据。",
                "如需交给维修人员，可在现有本地自检中心生成脱敏诊断包并检查预览内容。",
            ),
        )

    def _brief_device_item(self, sample, events, snapshot):
        now = self.now()
        if now.tzinfo is None:
            now = now.replace(tzinfo=timezone.utc)
        now = now.astimezone(timezone.utc)
        sample_time = self._safe_timestamp(sample["collected_at_utc"]) if sample is not None else None
        if sample is None:
            if events and str(events[0]["status"]) == "active":
                event = events[0]
                return BriefItem(
                    f"event:{int(event['id'])}", "设备事件", "候选事件状态未知",
                    "数据库保留进行中候选事件，但没有可用的最新采样；不能确认当前是否持续或已经恢复。",
                    self._safe_timestamp(event["started_at_utc"]), str(int(event["id"])), "health_records",
                )
            return BriefItem(
                "device:unknown", "设备状态", "当前设备状态未知",
                "尚无本地采样记录；简报不会把缺少数据说成正常。",
                None, None, "device_trends",
            )
        if sample_time is None or snapshot.state == "unknown":
            reason = self._current_unknown_summary(sample, snapshot)
            if events and str(events[0]["status"]) == "active":
                event = events[0]
                return BriefItem(
                    f"event:{int(event['id'])}", "设备事件", "候选事件状态未知",
                    f"数据库保留进行中候选事件，但最新证据不可用或已过期（{reason}）；不能确认当前是否持续或已经恢复。",
                    self._safe_timestamp(event["started_at_utc"]), str(int(event["id"])), "health_records",
                )
            return BriefItem(
                "device:unknown", "设备状态", "当前设备状态暂不可判定",
                f"{reason} 最近样本时间（UTC）：{sample_time or '无效'}。",
                sample_time, str(sample["id"]) if type(sample["id"]) is int else None,
                "device_trends",
            )
        if snapshot.state == "severe":
            return BriefItem(
                f"event:{snapshot.anomaly_event_id}", "设备事件", "有持续严重异常降频候选",
                "现有规则与新鲜采样共同支持候选状态；需继续排查，不能据此确认硬件故障。",
                sample_time,
                str(snapshot.anomaly_event_id) if snapshot.anomaly_event_id is not None else None,
                "health_records",
            )
        if not events:
            return None
        event = events[0]
        status = str(event["status"])
        if status == "active":
            return BriefItem(
                f"event:{int(event['id'])}", "设备事件", "候选事件当前状态未知",
                "数据库仍保留进行中事件，但有效样本未能与其证据共同确认持续状态。",
                self._safe_timestamp(event["started_at_utc"]),
                str(int(event["id"])), "health_records",
            )
        if status not in {"ended", "interrupted"}:
            return BriefItem(
                f"event:{int(event['id'])}", "设备事件", "候选事件记录状态未知",
                "历史事件的状态值不受当前程序识别；简报不会推断它是否结束或已经恢复。",
                self._safe_timestamp(event["started_at_utc"]), str(int(event["id"])), "health_records",
            )
        if status == "ended" and self._safe_timestamp(event["ended_at_utc"]) is None:
            return BriefItem(
                f"event:{int(event['id'])}", "设备事件", "候选事件结束时间未知",
                "事件状态标记为已结束，但数据库没有可用的实际结束时间。",
                self._safe_timestamp(event["started_at_utc"]), str(int(event["id"])), "health_records",
            )
        event_time = self._safe_timestamp(
            event["ended_at_utc"] if status == "ended" else event["started_at_utc"]
        )
        parsed = self._parse_timestamp(event_time)
        if parsed is None or parsed > now:
            return BriefItem(
                f"event:{int(event['id'])}", "设备事件", "候选事件时间未知",
                "候选事件时间格式无效或位于当前时间之后；不能推断事件是否仍需关注。",
                None, str(int(event["id"])), "health_records",
            )
        if parsed is not None:
            age = now - parsed
            cutoff = timedelta(days=7 if status == "interrupted" else 1)
            if timedelta(0) <= age <= cutoff:
                summary = (
                    "上一会话的候选事件被标记为中断；未记录实际结束时间，当前数据不能证明已恢复。"
                    if status == "interrupted"
                    else "近期候选事件已记录结束；这只是规则事件记录，不是硬件故障诊断。"
                )
                return BriefItem(
                    f"event:{int(event['id'])}", "设备事件", "近期疑似异常降频记录",
                    summary, event_time, str(int(event["id"])), "health_records",
                )
        return None

    def _no_current_event_summary(self, sample):
        try:
            load = self._finite_number(sample["cpu_percent"], 0, 100)
            frequency = self._finite_number(sample["cpu_frequency_ghz"], 0.1, 10)
        except ValueError:
            return "unknown_invalid_metric", "样本指标无效；当前状态未知。"
        power = str(sample["power_state"])
        if power == "unknown":
            return "unknown_power", "最近采样的供电状态未知；不能判断插电条件。"
        if frequency is None:
            return "unknown_frequency", "最近采样缺少 CPU 频率；不能判断低频候选条件。"
        if load is None:
            return "unknown_load", "最近采样缺少 CPU 使用率；不能评估规则所需负载。"
        if load < self.config.min_average_cpu_percent:
            return (
                "insufficient_load",
                f"最近单次 CPU 使用率为 {load:.1f}%，低于当前规则的窗口平均负载门槛 "
                f"{self.config.min_average_cpu_percent:.1f}%；单点低频不能构成候选故障证据。",
            )
        return (
            "no_current_candidate",
            "最新有效采样没有关联到活动规则事件；单个样本不能替代完整观察窗口，也不能证明电脑整体健康。",
        )

    def _current_unknown_summary(self, sample, snapshot):
        if sample is None:
            return "暂无本地采样，状态未知。"
        if self._safe_timestamp(sample["collected_at_utc"]) is None:
            return "最近采样时间无效；状态未知。"
        if snapshot.reason == "最近监测数据已过期或时间异常":
            return "最近监测数据已过期或时间异常，不能用于当前判断。"
        if str(sample["power_state"]) not in {"plugged_in", "unplugged"}:
            return "供电状态不可用，不能验证插电条件。"
        try:
            frequency = self._finite_number(sample["cpu_frequency_ghz"], 0.1, 10)
        except ValueError:
            return "CPU 频率指标无效，当前状态未知。"
        if frequency is None:
            return "CPU 频率数据缺失，不能验证频率条件。"
        try:
            load = self._finite_number(sample["cpu_percent"], 0, 100)
        except ValueError:
            return "CPU 使用率指标无效，当前状态未知。"
        if load is None:
            return "CPU 使用率数据缺失，不能验证负载条件。"
        if "证据损坏" in snapshot.reason or "历史异常记录格式无效" in snapshot.reason:
            return "历史候选事件证据损坏或不完整；状态未知。"
        if snapshot.reason in {
            "最近样本指标格式无效", "最近样本缺少有效的负载、频率或供电数据",
        }:
            return "最新样本存在无效指标；状态未知。"
        return "现有监测证据不足或不一致；状态未知。"

    def _unknown_sample_state(self, sample, snapshot):
        reason = self._current_unknown_summary(sample, snapshot)
        if "过期" in reason:
            return "unknown_stale_sample"
        if "供电状态" in reason:
            return "unknown_power"
        if "频率" in reason:
            return "unknown_frequency"
        if "使用率" in reason or "负载" in reason:
            return "unknown_load"
        if "时间" in reason:
            return "unknown_invalid_time"
        return "unknown_evidence"

    def _decode_event_evidence(self, event):
        if event["start_size"] is None or event["start_size"] > MAX_EVIDENCE_BYTES:
            return None
        raw = event["start_evidence"]
        if not isinstance(raw, str):
            return None
        try:
            evidence = json.loads(raw)
        except (TypeError, ValueError, json.JSONDecodeError):
            return None
        if not isinstance(evidence, dict) or evidence.get("rule") != CpuThrottlingRule.rule_name:
            return None
        try:
            window = self._finite_number(evidence.get("observation_window_seconds"), 1, 86400)
            freq_limit = self._finite_number(evidence.get("frequency_threshold_ghz"), 0.1, 10)
            load_limit = self._finite_number(evidence.get("average_cpu_threshold_percent"), 0, 100)
            avg_load = self._finite_number(evidence.get("average_cpu_percent"), 0, 100)
            min_freq = self._finite_number(evidence.get("minimum_frequency_ghz"), 0.1, 10)
            max_freq = self._finite_number(evidence.get("maximum_frequency_ghz"), 0.1, 10)
            count = evidence.get("sample_count")
            if (type(count) is not int or not 2 <= count <= 100000
                    or evidence.get("power_state") != "plugged_in"
                    or window is None or freq_limit is None or load_limit is None or avg_load is None
                    or min_freq is None or max_freq is None
                    or avg_load < load_limit or min_freq > freq_limit
                    or max_freq > freq_limit or min_freq > max_freq):
                return None
        except ValueError:
            return None
        return {
            "window": window, "frequency_limit": freq_limit, "load_limit": load_limit,
            "average_load": avg_load, "min_frequency": min_freq, "max_frequency": max_freq,
            "sample_count": count,
        }

    def _decode_end_reason(self, event):
        if event["end_size"] is None or event["end_size"] > MAX_EVIDENCE_BYTES:
            return None
        raw = event["end_evidence"]
        if not isinstance(raw, str):
            return None
        try:
            evidence = json.loads(raw)
        except (TypeError, ValueError, json.JSONDecodeError):
            return None
        if not isinstance(evidence, dict):
            return None
        reason = evidence.get("reason")
        return _END_REASONS.get(reason) if isinstance(reason, str) else None

    @staticmethod
    def _evidence_lines(facts):
        return (
            f"规则证据：观察窗 {facts['window']:g} 秒，共 {facts['sample_count']} 个样本。",
            f"插电状态记录；当时 CPU 平均使用率 {facts['average_load']:.1f}% "
            f"（候选门槛 {facts['load_limit']:.1f}%）。",
            f"当时 CPU 频率范围 {facts['min_frequency']:.2f}–{facts['max_frequency']:.2f} GHz "
            f"（规则阈值 {facts['frequency_limit']:.2f} GHz）。",
        )

    @staticmethod
    def _sample_metric_lines(sample):
        lines = []
        for key, label, low, high, suffix, precision in (
            ("cpu_percent", "最新样本 CPU 使用率", 0, 100, "%", 1),
            ("cpu_frequency_ghz", "最新样本 CPU 频率", 0.1, 10, " GHz", 2),
        ):
            try:
                value = LocalInsightService._finite_number(sample[key], low, high)
            except ValueError:
                value = None
            lines.append(
                f"{label}：{value:.{precision}f}{suffix}" if value is not None
                else f"{label}：数据不可用"
            )
        power = str(sample["power_state"])
        lines.append("最新样本供电状态：" + {
            "plugged_in": "已插电", "unplugged": "未插电",
        }.get(power, "未知"))
        return lines

    def _count_pending_approvals(self, connection):
        if not self._has_columns(connection, "workflow_approvals", {"status", "expires_at_utc"}):
            return None
        now = self.now()
        if now.tzinfo is None:
            now = now.replace(tzinfo=timezone.utc)
        timestamp = now.astimezone(timezone.utc).isoformat(timespec="seconds")
        row = connection.execute(
            "SELECT COUNT(*) FROM workflow_approvals WHERE status = 'pending' AND expires_at_utc > ?",
            (timestamp,),
        ).fetchone()
        return max(0, int(row[0]))

    def _latest_pending_source(
        self, connection, pending_tasks, pending_approvals, queue_waiting, needs_review,
    ):
        candidates = []
        if pending_tasks:
            source = self._latest_source(
                connection, "tasks", "task_id", "created_at_utc", "status",
                ("pending", "awaiting_authorization"),
            )
            if source:
                candidates.append((f"待处理任务 #{source[0]}", f"tasks#{source[0]}", source[1]))
        if pending_approvals:
            if not self._has_columns(
                connection, "workflow_approvals", {"approval_id", "status", "requested_at_utc", "expires_at_utc"},
            ):
                return None
            now = self.now()
            if now.tzinfo is None:
                now = now.replace(tzinfo=timezone.utc)
            current = now.astimezone(timezone.utc).isoformat(timespec="seconds")
            row = connection.execute(
                """SELECT approval_id, requested_at_utc FROM workflow_approvals
                    WHERE status = 'pending' AND expires_at_utc > ?
                    ORDER BY requested_at_utc DESC, approval_id DESC LIMIT 1""",
                (current,),
            ).fetchone()
            if row is not None:
                source_id = self._safe_source_id(row["approval_id"])
                if source_id is None:
                    return None
                candidates.append((
                    f"待处理审批 #{source_id}", f"workflow_approvals#{source_id}",
                    self._safe_timestamp(row["requested_at_utc"]),
                ))
        if (queue_waiting or needs_review):
            queue_states = ("queued", "deferred", "waiting_authorization", "waiting_approval",
                            "needs_review", "unknown")
            source = self._latest_source(
                connection, "coordination_jobs", "queue_id", "updated_at_utc", "state", queue_states,
            )
            if source:
                candidates.append((f"协调队列 #{source[0]}", f"coordination_jobs#{source[0]}", source[1]))
        candidates = [candidate for candidate in candidates if candidate[0] is not None]
        if not candidates:
            return None
        candidates.sort(key=lambda item: item[2], reverse=True)
        return candidates[0]

    @staticmethod
    def _latest_source(connection, table, id_column, timestamp_column, status_column, statuses):
        required = {id_column, timestamp_column, status_column}
        if table not in _ALLOWED_TABLES or not LocalInsightService._has_columns(
            connection, table, required,
        ):
            return None
        placeholders = ",".join("?" for _ in statuses)
        row = connection.execute(
            f'''SELECT "{id_column}" AS source_id, "{timestamp_column}" AS source_time
                  FROM "{table}" WHERE "{status_column}" IN ({placeholders})
                 ORDER BY "{timestamp_column}" DESC, "{id_column}" DESC LIMIT 1''',
            tuple(statuses),
        ).fetchone()
        if row is None:
            return None
        source_id = LocalInsightService._safe_source_id(row["source_id"])
        timestamp = LocalInsightService._safe_timestamp(row["source_time"])
        if source_id is None or timestamp is None:
            return None
        return source_id, timestamp

    @staticmethod
    def _safe_source_id(value):
        if type(value) is int and value >= 0:
            return str(value)
        if (isinstance(value, str) and 1 <= len(value) <= 64 and value.isascii()
                and all(character.isalnum() or character in "-_" for character in value)):
            return value
        return None

    def _active_alerts(self, connection):
        required = {
            "alert_id", "dedupe_key", "category", "state", "last_seen_at_utc",
            "current_evidence_id", "evidence_state",
        }
        if not self._has_columns(connection, "coordination_alerts", required):
            return None
        return connection.execute(
            """SELECT alert_id, dedupe_key, state, last_seen_at_utc,
                      current_evidence_id, evidence_state
                 FROM coordination_alerts
                WHERE category = 'device_health' AND state IN ('new','ongoing','acknowledged','unknown')
                ORDER BY last_seen_at_utc DESC, alert_id DESC LIMIT 3"""
        ).fetchall()

    def _scenario_settings(self, connection):
        required = {"singleton_id", "paused", "do_not_disturb"}
        if not self._has_columns(connection, "scenario_advice_settings", required):
            return None
        row = connection.execute(
            "SELECT paused, do_not_disturb FROM scenario_advice_settings WHERE singleton_id = 1 LIMIT 1"
        ).fetchone()
        if row is None or any(type(row[key]) is not int or row[key] not in (0, 1)
                              for key in ("paused", "do_not_disturb")):
            return None
        return {"paused": bool(row["paused"]), "do_not_disturb": bool(row["do_not_disturb"])}

    @staticmethod
    def _count_statuses(connection, table, column, states):
        if not states or not LocalInsightService._has_columns(connection, table, {column}):
            return None
        placeholders = ",".join("?" for _ in states)
        row = connection.execute(
            f"SELECT COUNT(*) FROM {table} WHERE {column} IN ({placeholders})", tuple(states),
        ).fetchone()
        return max(0, int(row[0]))

    @staticmethod
    def _schema_is_current(connection):
        return int(connection.execute("PRAGMA user_version").fetchone()[0]) == SCHEMA_VERSION

    @staticmethod
    def _has_columns(connection, table, required):
        if table not in _ALLOWED_TABLES:
            return False
        present = {
            str(row["name"]) for row in connection.execute(f'PRAGMA table_info("{table}")')
        }
        return required <= present

    def _generated_local(self):
        value = self.now()
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone().isoformat(timespec="seconds")

    @staticmethod
    def _display_timestamp(value):
        return LocalInsightService._safe_timestamp(value) or "时间未知"

    @staticmethod
    def _safe_timestamp(value):
        if not isinstance(value, str) or len(value) > 64:
            return None
        try:
            parsed = datetime.fromisoformat(value)
        except ValueError:
            return None
        if parsed.tzinfo is None:
            return None
        return parsed.astimezone(timezone.utc).isoformat(timespec="seconds")

    @staticmethod
    def _parse_timestamp(value):
        if value is None:
            return None
        try:
            parsed = datetime.fromisoformat(value)
        except (TypeError, ValueError):
            return None
        return parsed.astimezone(timezone.utc) if parsed.tzinfo is not None else None

    @staticmethod
    def _finite_number(value, minimum, maximum):
        if value is None:
            return None
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError("invalid numeric evidence")
        number = float(value)
        if not math.isfinite(number) or not minimum <= number <= maximum:
            raise ValueError("numeric evidence out of range")
        return number

    @staticmethod
    def _check_cancel(cancel_event):
        if cancel_event is not None and cancel_event.is_set():
            raise InsightCancelled("summary_cancelled")

    @staticmethod
    def _unknown_explanation(generated, reason):
        return DiagnosticExplanation(
            generated, "unknown", reason, None, None, None, None, None,
            None, None, None, "历史事件状态不可判定。", (),
            ("数据读取失败不表示硬件故障或电脑正常。",), (), reason,
        )

    @staticmethod
    def _unknown_brief(generated, reason):
        return DailyBrief(
            generated, "unknown", (), ("数据库读取失败；没有生成提醒或执行操作。",), reason,
        )


def _is_busy_or_interrupted(error: sqlite3.Error) -> bool:
    message = str(error).casefold()
    return "locked" in message or "busy" in message or "interrupt" in message
