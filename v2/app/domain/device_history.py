"""Read-only V2 views over the inherited V1 device history tables.

The only write path for manual observations is DeviceMonitorSession and V1 LocalStore.
History queries open a SQLite mode=ro connection and never construct LocalStore normally,
because its constructor performs schema checks/migrations.
"""
from __future__ import annotations

import sqlite3
import time
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable
from urllib.parse import quote

from super_brain.storage import LocalStore
from super_brain.trends import TrendAnalyzer

MAX_HEALTH_CASES = 100
MAX_HEALTH_NOTES = 100
MAX_CASE_OCCURRENCES = 100
MAX_CANDIDATE_EVENTS = 50
MAX_EVENT_DAYS = 90
MAX_TREND_POINTS = 1000
MAX_HISTORY_SAMPLES = 12_000
MAX_HISTORY_EVENTS = 10_000
_TREND_METRICS = ("cpu_percent", "cpu_frequency_ghz", "memory_percent")


class BoundedRows:
    """Expose a bounded count marker while iterating only recent rows."""

    def __init__(
        self, total_count: int, rows: Iterable[sqlite3.Row], *, total_is_lower_bound: bool = False,
    ) -> None:
        self.total_count = max(0, int(total_count))
        self.rows = tuple(rows)
        self.total_is_lower_bound = bool(total_is_lower_bound)

    def __len__(self) -> int:
        return self.total_count

    def __bool__(self) -> bool:
        return self.total_count > 0

    def __iter__(self):
        return iter(self.rows)


class ReadOnlyLocalStore(LocalStore):
    """Use inherited LocalStore query methods without migration or write capability."""

    @classmethod
    def open_existing(
        cls, database_path: Path, cancel_event: threading.Event | None = None,
    ) -> "ReadOnlyLocalStore":
        path = Path(database_path).resolve()
        if not path.is_file():
            raise FileNotFoundError("隔离历史数据库尚未创建")
        uri_path = quote(path.as_posix(), safe="/:")
        connection = sqlite3.connect(
            f"file:{uri_path}?mode=ro",
            uri=True,
            timeout=1.0,
        )
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA query_only = ON")
        if cancel_event is not None:
            connection.set_progress_handler(lambda: int(cancel_event.is_set()), 1000)
        if int(connection.execute("PRAGMA query_only").fetchone()[0]) != 1:
            connection.close()
            raise RuntimeError("历史连接未进入只读状态")
        instance = cls.__new__(cls)
        instance.database_path = path
        instance.connection = connection
        return instance

    def health_cases(self, unresolved_only: bool = False) -> BoundedRows:
        where = "WHERE c.status != 'resolved'" if unresolved_only else ""
        bounded = self.connection.execute(
            f"""SELECT c.*,
                       (SELECT COUNT(*) FROM (
                            SELECT 1 FROM health_case_occurrences o
                            WHERE o.health_case_id = c.id LIMIT ?
                        )) AS occurrence_count
                FROM health_cases c {where}
                ORDER BY c.updated_at_utc DESC, c.id DESC LIMIT ?""",
            (MAX_CASE_OCCURRENCES + 1, MAX_HEALTH_CASES + 1),
        ).fetchall()
        rows = bounded[:MAX_HEALTH_CASES]
        lower_bound = len(bounded) > MAX_HEALTH_CASES
        total = MAX_HEALTH_CASES + 1 if lower_bound else len(rows)
        return BoundedRows(total, rows, total_is_lower_bound=lower_bound)

    def case_occurrences(self, health_case_id: int | None = None) -> BoundedRows:
        if health_case_id is None:
            bounded = self.connection.execute(
                """SELECT * FROM health_case_occurrences
                   ORDER BY occurred_at_utc DESC, id DESC LIMIT ?""",
                (MAX_CASE_OCCURRENCES + 1,),
            ).fetchall()
        else:
            bounded = self.connection.execute(
                """SELECT * FROM health_case_occurrences WHERE health_case_id = ?
                   ORDER BY occurred_at_utc, id LIMIT ?""",
                (health_case_id, MAX_CASE_OCCURRENCES + 1),
            ).fetchall()
        rows = bounded[:MAX_CASE_OCCURRENCES]
        lower_bound = len(bounded) > MAX_CASE_OCCURRENCES
        total = MAX_CASE_OCCURRENCES + 1 if lower_bound else len(rows)
        return BoundedRows(total, rows, total_is_lower_bound=lower_bound)

    def event_statistics(self) -> tuple[int, dict[str, int]]:
        recent = self.connection.execute(
            """SELECT id, started_at_utc FROM anomaly_events
               ORDER BY started_at_utc DESC, id DESC LIMIT ?""",
            (MAX_HISTORY_EVENTS + 1,),
        ).fetchall()
        limited = len(recent) > MAX_HISTORY_EVENTS
        recent = recent[:MAX_HISTORY_EVENTS]
        total = MAX_HISTORY_EVENTS + 1 if limited else len(recent)
        if not recent:
            return total, {}
        rows = self.connection.execute(
            """SELECT day, COUNT(*) AS count FROM (
                    SELECT substr(started_at_utc, 1, 10) AS day FROM anomaly_events
                    ORDER BY started_at_utc DESC, id DESC LIMIT ?
                ) GROUP BY day ORDER BY day DESC LIMIT ?""",
            (MAX_HISTORY_EVENTS, MAX_EVENT_DAYS),
        )
        return total, {str(row["day"]): int(row["count"]) for row in rows}


class DeviceHistoryService:
    """Produce bounded, privacy-filtered snapshots through V1 analysis/query APIs."""

    def __init__(
        self, database_path: Path, sample_interval_seconds: int = 10,
        *, cancel_event: threading.Event | None = None,
    ) -> None:
        self.database_path = Path(database_path)
        self.sample_interval_seconds = max(1, int(sample_interval_seconds))
        self.cancel_event = cancel_event

    def load_snapshot(self) -> dict:
        started = time.perf_counter()
        store = ReadOnlyLocalStore.open_existing(self.database_path, self.cancel_event)
        try:
            self._check_cancelled()
            store.connection.execute("BEGIN")
            trend_store = _BoundedTrendStore(store)
            analyzer = TrendAnalyzer(trend_store, self.sample_interval_seconds)
            raw = analyzer.summarize()
            self._check_cancelled()
            event_total = int(raw["event_count"])
            event_days = dict(raw["event_distribution_by_day"])
            sample_series = _chart_series(
                store.iter_samples(),
                int(raw["sample_count"]),
                self.sample_interval_seconds,
            )
            event_days_limited = len(event_days) >= MAX_EVENT_DAYS and event_total > sum(event_days.values())
            cases = store.health_cases()
            visible_cases = list(cases.rows)
            summary = {
                key: raw[key]
                for key in (
                    "sample_count", "first_sample", "last_sample",
                    "sample_interval_seconds", "cpu_percent", "cpu_frequency_ghz",
                    "memory_percent", "missing_counts", "invalid_counts",
                    "missing_reasons", "gap_count", "largest_gap_seconds",
                    "power_counts", "power_change_count", "power_changes",
                    "power_changes_limited", "sample_series_limited",
                    "event_count", "events_limited",
                )
            }
            summary["sample_series"] = sample_series
            summary["sample_series_count"] = len(sample_series)
            summary["time_axis_zone"] = "UTC"
            summary["gap_threshold_seconds"] = self.sample_interval_seconds * 1.5
            summary["event_count"] = event_total
            summary["event_distribution_by_day"] = event_days
            summary["event_distribution_limited"] = event_days_limited
            summary["history_sample_limited"] = trend_store.sample_limited
            summary["history_sample_limit"] = MAX_HISTORY_SAMPLES
            summary["history_event_limited"] = trend_store.event_limited
            unresolved_cases = store.health_cases(unresolved_only=True)
            summary["unresolved_case_count"] = unresolved_cases.total_count
            summary["unresolved_case_count_lower_bound"] = unresolved_cases.total_is_lower_bound
            summary["health_cases_limited"] = cases.total_count > len(visible_cases)
            summary["health_case_count_lower_bound"] = cases.total_is_lower_bound
            summary["candidate_events"] = [
                _candidate_event(row, index)
                for index, row in enumerate(raw["events"][:MAX_CANDIDATE_EVENTS], start=1)
            ]
            summary["candidate_events_limited"] = raw["event_count"] > len(summary["candidate_events"])
            format_source = dict(raw)
            format_source["event_distribution_by_day"] = event_days
            formatted_text = analyzer.format_text(format_source)
            if summary["unresolved_case_count_lower_bound"]:
                formatted_text = formatted_text.replace(
                    f"还有 {summary['unresolved_case_count']} 条未解决或待观察的健康记录。",
                    f"至少有 {MAX_HEALTH_CASES} 条未解决或待观察的健康记录；数量统计已达到显示上限。",
                )
            if "次数及日期分布涵盖全部历史。" in formatted_text:
                formatted_text = formatted_text.replace(
                    "次数及日期分布涵盖全部历史。",
                    f"事件次数及日期分布仅涵盖最近最多 {MAX_HISTORY_EVENTS} 条记录。",
                )
            limit_notes = []
            if trend_store.sample_limited:
                limit_notes.append(
                    f"采样统计仅分析最近 {MAX_HISTORY_SAMPLES} 条样本；更旧样本未纳入。"
                )
            if trend_store.event_limited:
                limit_notes.append(
                    f"事件统计仅分析最近 {MAX_HISTORY_EVENTS} 条事件；更旧事件未纳入。"
                )
            if event_days_limited:
                limit_notes.append(f"按日事件分布只显示最近 {MAX_EVENT_DAYS} 天。")
            if limit_notes:
                formatted_text += "\n数据范围限制：" + "；".join(limit_notes) + "。"
            summary["formatted_text"] = formatted_text[:16000]
            summary["formatted_text_limited"] = len(formatted_text) > 16000
            summary["read_duration_ms"] = (time.perf_counter() - started) * 1000.0
            summary["source_mode"] = "真实隔离设备实验"
            return {
                "summary": summary,
                "health_cases": [_case_list_item(row) for row in visible_cases],
                "health_case_total": cases.total_count,
                "health_cases_limited": cases.total_count > len(visible_cases),
            }
        finally:
            try:
                store.connection.rollback()
            finally:
                store.close()

    def load_case_detail(self, case_id: int) -> dict:
        numeric_id = _validate_case_id(case_id)
        store = ReadOnlyLocalStore.open_existing(self.database_path, self.cancel_event)
        try:
            self._check_cancelled()
            store.connection.execute("BEGIN")
            cases = store.health_cases()
            row = next((item for item in cases.rows if int(item["id"]) == numeric_id), None)
            if row is None:
                raise LookupError("所选健康记录已不存在或超出当前可见范围")
            notes = store.health_notes(numeric_id, limit=MAX_HEALTH_NOTES)
            note_probe = store.connection.execute(
                "SELECT id FROM health_notes WHERE health_case_id = ? ORDER BY id DESC LIMIT ?",
                (numeric_id, MAX_HEALTH_NOTES + 1),
            ).fetchall()
            notes_limited = len(note_probe) > MAX_HEALTH_NOTES
            occurrences = store.case_occurrences(numeric_id)
            diagnostics = store.connection.execute(
                """SELECT provider, result, occurred_at_utc, provenance,
                          evidence_source, confidence, notes
                   FROM diagnostic_records WHERE health_case_id = ?
                   ORDER BY occurred_at_utc DESC, id DESC LIMIT ?""",
                (numeric_id, MAX_HEALTH_NOTES),
            ).fetchall()
            return {
                "case": _case_detail_item(row),
                "notes": [_note_item(note) for note in notes[:MAX_HEALTH_NOTES]],
                "notes_limited": notes_limited,
                "notes_count_lower_bound": MAX_HEALTH_NOTES + 1 if notes_limited else len(note_probe),
                "occurrences": [_occurrence_item(item) for item in occurrences.rows],
                "occurrences_total": occurrences.total_count,
                "occurrences_limited": occurrences.total_count > len(occurrences.rows),
                "diagnostics": [_diagnostic_item(item) for item in diagnostics],
            }
        finally:
            try:
                store.connection.rollback()
            finally:
                store.close()

    def _check_cancelled(self) -> None:
        if self.cancel_event is not None and self.cancel_event.is_set():
            raise InterruptedError("历史只读读取已取消")


class _BoundedTrendStore:
    """TrendAnalyzer facade whose sample and event reads have hard SQL limits."""

    def __init__(self, store: ReadOnlyLocalStore) -> None:
        self.store = store
        self.connection = store.connection
        self.sample_limited = self._has_older_sample()
        self.event_limited = self._has_older_event()

    def _has_older_sample(self) -> bool:
        return self.connection.execute(
            """SELECT 1 FROM samples
               ORDER BY collected_at_utc DESC, id DESC LIMIT 1 OFFSET ?""",
            (MAX_HISTORY_SAMPLES,),
        ).fetchone() is not None

    def _has_older_event(self) -> bool:
        return self.connection.execute(
            """SELECT 1 FROM anomaly_events
               ORDER BY started_at_utc DESC, id DESC LIMIT 1 OFFSET ?""",
            (MAX_HISTORY_EVENTS,),
        ).fetchone() is not None

    def sample_aggregates(self):
        return self.connection.execute(
            """SELECT COUNT(*) AS total,
                      COUNT(CASE WHEN cpu_percent BETWEEN 0 AND 100 THEN 1 END) AS cpu_count,
                      AVG(CASE WHEN cpu_percent BETWEEN 0 AND 100 THEN cpu_percent END) AS cpu_average,
                      MIN(CASE WHEN cpu_percent BETWEEN 0 AND 100 THEN cpu_percent END) AS cpu_minimum,
                      MAX(CASE WHEN cpu_percent BETWEEN 0 AND 100 THEN cpu_percent END) AS cpu_maximum,
                      COUNT(CASE WHEN cpu_frequency_ghz BETWEEN 0.1 AND 10 THEN 1 END) AS frequency_count,
                      AVG(CASE WHEN cpu_frequency_ghz BETWEEN 0.1 AND 10 THEN cpu_frequency_ghz END) AS frequency_average,
                      MIN(CASE WHEN cpu_frequency_ghz BETWEEN 0.1 AND 10 THEN cpu_frequency_ghz END) AS frequency_minimum,
                      MAX(CASE WHEN cpu_frequency_ghz BETWEEN 0.1 AND 10 THEN cpu_frequency_ghz END) AS frequency_maximum,
                      COUNT(CASE WHEN memory_percent BETWEEN 0 AND 100 THEN 1 END) AS memory_count,
                      AVG(CASE WHEN memory_percent BETWEEN 0 AND 100 THEN memory_percent END) AS memory_average,
                      MIN(CASE WHEN memory_percent BETWEEN 0 AND 100 THEN memory_percent END) AS memory_minimum,
                      MAX(CASE WHEN memory_percent BETWEEN 0 AND 100 THEN memory_percent END) AS memory_maximum,
                      SUM(CASE WHEN cpu_percent IS NULL THEN 1 ELSE 0 END) AS cpu_missing,
                      SUM(CASE WHEN cpu_frequency_ghz IS NULL THEN 1 ELSE 0 END) AS frequency_missing,
                      SUM(CASE WHEN memory_total_bytes IS NULL THEN 1 ELSE 0 END) AS memory_total_missing,
                      SUM(CASE WHEN memory_percent IS NULL THEN 1 ELSE 0 END) AS memory_missing,
                      SUM(CASE WHEN cpu_percent IS NOT NULL AND cpu_percent NOT BETWEEN 0 AND 100 THEN 1 ELSE 0 END) AS cpu_invalid,
                      SUM(CASE WHEN cpu_frequency_ghz IS NOT NULL AND cpu_frequency_ghz NOT BETWEEN 0.1 AND 10 THEN 1 ELSE 0 END) AS frequency_invalid,
                      SUM(CASE WHEN memory_percent IS NOT NULL AND memory_percent NOT BETWEEN 0 AND 100 THEN 1 ELSE 0 END) AS memory_invalid,
                      SUM(CASE WHEN memory_total_bytes IS NOT NULL AND memory_total_bytes <= 0 THEN 1 ELSE 0 END) AS memory_total_invalid,
                      SUM(CASE WHEN power_state = 'unknown' THEN 1 ELSE 0 END) AS power_unknown,
                      SUM(CASE WHEN power_state NOT IN ('plugged_in', 'unplugged', 'unknown') THEN 1 ELSE 0 END) AS power_invalid,
                      MIN(collected_at_utc) AS first_sample, MAX(collected_at_utc) AS last_sample
                 FROM (SELECT collected_at_utc, cpu_percent, cpu_frequency_ghz, memory_percent,
                              memory_total_bytes, power_state
                         FROM samples ORDER BY collected_at_utc DESC, id DESC LIMIT ?)""",
            (MAX_HISTORY_SAMPLES,),
        ).fetchone()

    def iter_samples(self):
        return self.connection.execute(
            """SELECT collected_at_utc, cpu_percent, cpu_frequency_ghz, memory_percent,
                      memory_total_bytes, power_state, unavailable_reasons_json
                 FROM (SELECT id, collected_at_utc, cpu_percent, cpu_frequency_ghz,
                              memory_total_bytes, memory_percent, power_state, unavailable_reasons_json
                         FROM samples ORDER BY collected_at_utc DESC, id DESC LIMIT ?)
                 ORDER BY collected_at_utc, id""",
            (MAX_HISTORY_SAMPLES,),
        )

    def event_statistics(self):
        total = int(self.connection.execute(
            """SELECT COUNT(*) FROM (SELECT id FROM anomaly_events
                 ORDER BY started_at_utc DESC, id DESC LIMIT ?)""",
            (MAX_HISTORY_EVENTS,),
        ).fetchone()[0])
        rows = self.connection.execute(
            """SELECT day, COUNT(*) AS count FROM (
                    SELECT substr(started_at_utc, 1, 10) AS day FROM anomaly_events
                    ORDER BY started_at_utc DESC, id DESC LIMIT ?
                 ) GROUP BY day ORDER BY day DESC LIMIT ?""",
            (MAX_HISTORY_EVENTS, MAX_EVENT_DAYS),
        )
        return total, {str(row["day"]): int(row["count"]) for row in rows}

    def report_events(self, limit: int = 500):
        return self.connection.execute(
            """SELECT * FROM anomaly_events ORDER BY started_at_utc DESC, id DESC LIMIT ?""",
            (min(MAX_CANDIDATE_EVENTS, max(0, int(limit))),),
        )

    def health_cases(self, unresolved_only: bool = False):
        return self.store.health_cases(unresolved_only=unresolved_only)


def _chart_series(rows: Iterable[sqlite3.Row], sample_count: int, interval: int) -> list[dict]:
    """Build at most 1,000 real-time points with raw-stream discontinuities preserved."""
    total = max(0, int(sample_count))
    slots = min(total, MAX_TREND_POINTS)
    if not slots:
        return []
    targets = {
        (0 if slots == 1 else round(slot * (total - 1) / (slots - 1))): slot
        for slot in range(slots)
    }
    selected: list[dict] = []
    pending_break = {metric: False for metric in _TREND_METRICS}
    previous_time: datetime | None = None
    gap_limit = max(1, int(interval)) * 1.5

    for index, row in enumerate(rows):
        raw_time = str(row["collected_at_utc"] or "")
        timestamp_epoch: float | None = None
        try:
            parsed = datetime.fromisoformat(raw_time)
            if parsed.tzinfo is not None:
                timestamp_epoch = parsed.astimezone(timezone.utc).timestamp()
        except (TypeError, ValueError, OverflowError):
            parsed = None

        edge_break = timestamp_epoch is None
        if parsed is not None and previous_time is not None:
            delta = (parsed - previous_time).total_seconds()
            edge_break = edge_break or delta <= 0 or delta > gap_limit
        if previous_time is None and index > 0:
            edge_break = True

        values = {
            "cpu_percent": _bounded_number(row["cpu_percent"], 0.0, 100.0),
            "cpu_frequency_ghz": _bounded_number(row["cpu_frequency_ghz"], 0.1, 10.0),
            "memory_percent": _bounded_number(row["memory_percent"], 0.0, 100.0),
        }
        for metric, value in values.items():
            pending_break[metric] = pending_break[metric] or edge_break or value is None

        if index in targets:
            point = {
                "time": raw_time,
                "timestamp_epoch": timestamp_epoch,
                "timestamp_valid": timestamp_epoch is not None,
                "power_state": str(row["power_state"]),
            }
            for metric, value in values.items():
                point[metric] = value
                point[f"break_before_{metric}"] = bool(pending_break[metric])
                # A selected missing value must also break the segment after itself.
                pending_break[metric] = value is None
            selected.append(point)
        previous_time = parsed

    return selected


def _bounded_number(value: object, minimum: float, maximum: float) -> float | None:
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if minimum <= number <= maximum else None


def _validate_case_id(value: int) -> int:
    if isinstance(value, bool):
        raise ValueError("健康记录身份无效")
    try:
        numeric = int(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("健康记录身份无效") from exc
    if numeric <= 0:
        raise ValueError("健康记录身份无效")
    return numeric


def _case_list_item(row: sqlite3.Row) -> dict:
    return {
        "id": int(row["id"]),
        "category": str(row["category"]),
        "title": str(row["title"]),
        "status": str(row["status"]),
        "provenance": str(row["provenance"]),
        "evidence_source": str(row["evidence_source"]),
        "created_at_utc": str(row["created_at_utc"]),
        "updated_at_utc": str(row["updated_at_utc"]),
        "resolved_at_utc": str(row["resolved_at_utc"] or ""),
        "occurrence_count": int(row["occurrence_count"]),
    }


def _case_detail_item(row: sqlite3.Row) -> dict:
    item = _case_list_item(row)
    item.update({
        "details": str(row["details"]),
        "confidence": row["confidence"],
    })
    return item


def _note_item(row: sqlite3.Row) -> dict:
    return {
        # Internal identity; DeviceHistoryBridge must replace it with an opaque token
        # before crossing into QML.
        "id": int(row["id"]),
        "note_kind": str(row["note_kind"]),
        "content": str(row["content"]),
        "provenance": str(row["provenance"]),
        "evidence_source": str(row["evidence_source"]),
        "confidence": row["confidence"],
        "created_at_utc": str(row["created_at_utc"]),
        "resolved_at_utc": str(row["resolved_at_utc"] or ""),
    }


def _occurrence_item(row: sqlite3.Row) -> dict:
    return {
        "occurred_at_utc": str(row["occurred_at_utc"]),
        "provenance": str(row["provenance"]),
        "evidence_source": str(row["evidence_source"]),
        "linked_candidate_event": row["anomaly_event_id"] is not None,
    }


def _diagnostic_item(row: sqlite3.Row) -> dict:
    return {
        "provider": str(row["provider"]),
        "result": str(row["result"]),
        "occurred_at_utc": str(row["occurred_at_utc"]),
        "provenance": str(row["provenance"]),
        "evidence_source": str(row["evidence_source"]),
        "confidence": row["confidence"],
        "notes": str(row["notes"]),
    }


def _candidate_event(row: dict, index: int) -> dict[str, str]:
    return {
        "token": f"candidate-{index}",
        "rule": str(row.get("rule_name") or "本地规则"),
        "started_at_utc": str(row.get("started_at_utc") or ""),
        "detected_at_utc": str(row.get("detected_at_utc") or ""),
        "ended_at_utc": str(row.get("ended_at_utc") or ""),
        "status": str(row.get("status") or "unknown"),
        "label": "规则候选事件 · 未确诊硬件故障",
    }
