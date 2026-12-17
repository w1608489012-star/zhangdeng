"""Bounded V1-backed diagnostics and health-report adapters for V2 lab mode."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import html
import json
import os
from pathlib import Path
import re
import stat
import threading
import time
import uuid
import zipfile

from super_brain.diagnostics import (
    DiagnosticCancelled,
    DiagnosticSnapshot,
    DiagnosticsService,
    export_diagnostic_package,
    export_preview as v1_export_preview,
)
from super_brain.device_profile import fact_label, provenance_label
from super_brain.trends import TrendAnalyzer
from super_brain.config import config_path as v1_config_path

from domain.device_history import ReadOnlyLocalStore

MAX_REPORT_SAMPLES = 5000
MAX_REPORT_CASES = 500
MAX_REPORT_FACTS = 32
MAX_DIAGNOSTIC_MODULE_NAME = re.compile(r"^[a-z][a-z0-9_]{0,63}$")
_FACT_KEYS = (
    "operating_system", "architecture", "cpu_name", "physical_memory_bytes",
    "manufacturer", "system_model",
)
_CASE_STATES = ("open", "monitoring", "resolved")
_PROVENANCE = ("automatic", "manual", "inferred")


class DeviceCore04Adapter:
    """Use only the current temporary database and output folder."""

    def __init__(self, *, isolated_root: Path, database_path: Path) -> None:
        self.isolated_root = Path(isolated_root).resolve(strict=True)
        self.database_path = Path(database_path).resolve(strict=True)
        if not self.database_path.is_file() or not _is_within(self.database_path, self.isolated_root):
            raise ValueError("设备自检必须绑定当前隔离 SQLite")
        self.data_dir = self.isolated_root / "v2-local-diagnostics-scope"
        self.output_dir = self.isolated_root / "device-core04-output"
        self._health_preview_token: str | None = None
        self._health_preview: dict | None = None
        self._health_preview_fingerprint: str | None = None

    @staticmethod
    def diagnostic_package_preview() -> dict[str, object]:
        """Return V1's fixed package manifest with no chosen path or data values."""
        source = v1_export_preview()
        return {
            "files": tuple(str(item) for item in source.get("files", ())),
            "includedCategories": tuple(str(item) for item in source.get("included_categories", ())),
            "excludedCategories": tuple(str(item) for item in source.get("excluded_categories", ())),
            "maxPackageBytes": int(source.get("max_package_bytes", 0)),
            "status": "预览仅说明固定字段白名单；创建前仍需明确确认。",
        }

    def run_local_diagnostics(self, cancel_event: threading.Event) -> DiagnosticSnapshot:
        self._check_cancel(cancel_event)
        self._validate_diagnostics_scope()
        source_root = Path(__file__).resolve().parents[3] / "src" / "super_brain"

        def safe_source_probe(module_name: str):
            # Source-presence only: deliberately do not import V1 modules here,
            # because their import-time behavior is outside the diagnostics scope.
            if not MAX_DIAGNOSTIC_MODULE_NAME.fullmatch(str(module_name)):
                return None, None
            return (source_root / f"{module_name}.py").is_file(), None

        service = DiagnosticsService(
            self.database_path,
            self.data_dir,
            module_probe=safe_source_probe,
        )
        try:
            result = service.run(cancel_event)
        except DiagnosticCancelled:
            raise
        except Exception as exc:
            raise RuntimeError(type(exc).__name__) from None
        self._check_cancel(cancel_event)
        return result

    def _validate_diagnostics_scope(self) -> None:
        """Reject any config path that could escape or resolve outside the lab root."""
        root = self.isolated_root.resolve(strict=True)
        if not self.database_path.is_file() or not _is_within(self.database_path, root):
            raise ValueError("isolated_database_binding_changed")
        data_dir = self.data_dir
        if data_dir.is_symlink() or _is_reparse_point(data_dir):
            raise ValueError("isolated_config_directory_is_reparse_point")
        if data_dir.exists():
            info = data_dir.lstat()
            if not stat.S_ISDIR(info.st_mode) or not _is_within(data_dir.resolve(strict=True), root):
                raise ValueError("isolated_config_directory_invalid")
        config_file = v1_config_path(data_dir)
        if config_file.is_symlink() or _is_reparse_point(config_file):
            raise ValueError("isolated_config_file_is_reparse_point")
        if config_file.exists():
            info = config_file.lstat()
            if (not stat.S_ISREG(info.st_mode) or getattr(info, "st_nlink", 1) > 1
                    or not _is_within(config_file.resolve(strict=True), root)):
                raise ValueError("isolated_config_file_invalid")

    @staticmethod
    def _check_cancel(cancel_event: threading.Event) -> None:
        if cancel_event.is_set():
            raise DiagnosticCancelled("diagnostic_cancelled")

    def export_diagnostic_package(
        self, snapshot: DiagnosticSnapshot, *, confirmed: bool,
    ) -> dict[str, object] | None:
        if not confirmed:
            return None
        self._ensure_output_dir()
        filename = f"diagnostics-{uuid.uuid4().hex}.zip"
        destination = self._safe_output_path(filename)
        try:
            size = export_diagnostic_package(
                snapshot, confirmed=True, destination=destination,
            )
            if size is None:
                return None
            self._verify_diagnostic_package(destination, size)
            return {
                "filename": filename,
                "sizeBytes": int(size),
                "sha256": _sha256(destination),
                "status": "脱敏诊断包已写入本次隔离实验目录；不会上传或覆盖文件。",
            }
        except Exception as exc:
            _unlink_owned(destination)
            raise RuntimeError(type(exc).__name__) from None

    def preview_health_report(self, cancel_event: threading.Event) -> tuple[str, dict[str, object]]:
        self._check_cancel(cancel_event)
        store = ReadOnlyLocalStore.open_existing(self.database_path, cancel_event)
        try:
            started = time.monotonic()
            store.connection.set_progress_handler(
                lambda: int(cancel_event.is_set() or time.monotonic() - started > 2.0), 1000
            )
            store.connection.execute("BEGIN")
            fingerprint = self._health_data_fingerprint(store.connection, cancel_event)
            bounded_store = _BoundedTrendStore(store, cancel_event)
            summary = TrendAnalyzer(bounded_store, sample_interval_seconds=10).summarize()
            self._check_cancel(cancel_event)
            total_samples = int(store.connection.execute("SELECT COUNT(*) FROM samples").fetchone()[0])
            facts = self._read_device_fact_sources(store.connection, cancel_event)
            health_counts = self._read_health_counts(store.connection, cancel_event)
            preview_token = uuid.uuid4().hex
            preview = {
                "generatedAtUtc": _safe_time(datetime.now(timezone.utc).isoformat()),
                "sampleRangeStart": _safe_time(summary.get("first_sample")),
                "sampleRangeEnd": _safe_time(summary.get("last_sample")),
                "sampleCount": int(summary.get("sample_count", 0)),
                "sampleTotal": total_samples,
                "sampleLimit": MAX_REPORT_SAMPLES,
                "sampleLimited": total_samples > int(summary.get("sample_count", 0)),
                "cpuValid": int(summary["cpu_percent"]["count"]),
                "cpuMissing": int(summary["missing_counts"]["cpu_percent"]),
                "cpuAverage": summary["cpu_percent"]["average"],
                "cpuMinimum": summary["cpu_percent"]["minimum"],
                "cpuMaximum": summary["cpu_percent"]["maximum"],
                "memoryValid": int(summary["memory_percent"]["count"]),
                "memoryMissing": int(summary["missing_counts"]["memory_percent"]),
                "memoryAverage": summary["memory_percent"]["average"],
                "memoryMinimum": summary["memory_percent"]["minimum"],
                "memoryMaximum": summary["memory_percent"]["maximum"],
                "frequencyValid": int(summary["cpu_frequency_ghz"]["count"]),
                "frequencyMissing": int(summary["missing_counts"]["cpu_frequency_ghz"]),
                "frequencyAverage": summary["cpu_frequency_ghz"]["average"],
                "frequencyMinimum": summary["cpu_frequency_ghz"]["minimum"],
                "frequencyMaximum": summary["cpu_frequency_ghz"]["maximum"],
                "gapCount": int(summary["gap_count"]),
                "largestGapSeconds": summary["largest_gap_seconds"],
                "candidateEventCount": int(summary["event_count"]),
                "candidateEventsLimited": bool(summary["events_limited"]),
                "powerChangeCount": int(summary["power_change_count"]),
                "powerCounts": {
                    key: int(summary["power_counts"].get(key, 0))
                    for key in ("plugged_in", "unplugged", "unknown")
                },
                "deviceFactSources": facts,
                "healthCounts": health_counts,
                "interpretation": (
                    "规则事件仅为候选线索，不是已确诊硬件故障；本报告不包含人工笔记正文、"
                    "设备型号值、序列号、文件路径或原始日志。"
                ),
                "scope": (
                    f"趋势使用最近最多 {MAX_REPORT_SAMPLES} 条隔离样本；记录状态按隔离数据库聚合。"
                ),
            }
            self._health_preview_token = preview_token
            self._health_preview = preview
            self._health_preview_fingerprint = fingerprint
            return preview_token, dict(preview)
        finally:
            try:
                store.connection.rollback()
            finally:
                store.close()

    def export_health_report(self, preview_token: str, *, confirmed: bool) -> dict[str, object] | None:
        if not confirmed:
            return None
        if (not self._health_preview_token or preview_token != self._health_preview_token
                or self._health_preview is None or self._health_preview_fingerprint is None):
            raise ValueError("health_report_preview_expired")
        store = ReadOnlyLocalStore.open_existing(self.database_path)
        try:
            started = time.monotonic()
            store.connection.set_progress_handler(
                lambda: int(time.monotonic() - started > 2.0), 1000
            )
            current = self._health_data_fingerprint(store.connection, threading.Event())
        finally:
            store.close()
        if current != self._health_preview_fingerprint:
            self._health_preview_token = None
            self._health_preview = None
            self._health_preview_fingerprint = None
            raise ValueError("health_report_preview_stale")
        self._ensure_output_dir()
        filename = f"health-report-{uuid.uuid4().hex}.html"
        destination = self._safe_output_path(filename)
        payload = _health_report_html(self._health_preview).encode("utf-8")
        if len(payload) > 512 * 1024:
            raise ValueError("health_report_too_large")
        try:
            flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY
            if hasattr(os, "O_BINARY"):
                flags |= os.O_BINARY
            descriptor = os.open(destination, flags, 0o600)
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
            self._verify_html_report(destination)
            self._health_preview_token = None
            self._health_preview = None
            self._health_preview_fingerprint = None
            return {
                "filename": filename,
                "sizeBytes": destination.stat().st_size,
                "sha256": _sha256(destination),
                "status": "离线健康报告已写入本次隔离实验目录；报告仅含汇总，不含人工笔记正文。",
            }
        except Exception as exc:
            _unlink_owned(destination)
            raise RuntimeError(type(exc).__name__) from None

    def _ensure_output_dir(self) -> None:
        root = self.isolated_root.resolve(strict=True)
        if not self.database_path.is_file() or not _is_within(self.database_path, root):
            raise ValueError("isolated_database_binding_changed")
        self.output_dir.mkdir(exist_ok=True)
        info = self.output_dir.lstat()
        if (self.output_dir.is_symlink()
                or getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
                or not self.output_dir.is_dir()
                or not _is_within(self.output_dir.resolve(strict=True), root)):
            raise ValueError("isolated_output_directory_invalid")

    def _safe_output_path(self, filename: str) -> Path:
        if not re.fullmatch(r"(?:diagnostics|health-report)-[0-9a-f]{32}\.(?:zip|html)", filename):
            raise ValueError("invalid_generated_filename")
        target = self.output_dir / filename
        if target.exists() or target.is_symlink():
            raise FileExistsError("generated_output_already_exists")
        if not _is_within(target.parent.resolve(strict=True), self.isolated_root):
            raise ValueError("generated_output_escaped_isolated_root")
        return target

    @staticmethod
    def _verify_diagnostic_package(path: Path, reported_size: int) -> None:
        if not path.is_file() or path.stat().st_size != reported_size or reported_size > 256 * 1024:
            raise ValueError("diagnostic_package_verification_failed")
        with zipfile.ZipFile(path, "r") as archive:
            if set(archive.namelist()) != {"diagnostic.json", "README.txt"}:
                raise ValueError("diagnostic_package_contents_invalid")
            document = json.loads(archive.read("diagnostic.json").decode("utf-8"))
        if not isinstance(document, dict) or set(document) != {
            "diagnostic_format_version", "tool_version", "generated_at_utc", "application",
            "runtime", "database", "checks", "overall_severity", "skills", "modules",
            "aggregates", "device_state",
        }:
            raise ValueError("diagnostic_package_schema_invalid")

    @staticmethod
    def _verify_html_report(path: Path) -> None:
        if not path.is_file() or path.stat().st_size > 512 * 1024:
            raise ValueError("health_report_verification_failed")
        document = path.read_text(encoding="utf-8")
        if ("<html" not in document or "<script" in document.casefold()
                or "http://" in document.casefold() or "https://" in document.casefold()):
            raise ValueError("health_report_must_be_offline_html")

    @staticmethod
    def _health_data_fingerprint(connection, cancel_event: threading.Event) -> str:
        facts = []
        for table, time_column in (
            ("samples", "collected_at_utc"), ("anomaly_events", "started_at_utc"),
            ("device_facts", "recorded_at_utc"), ("health_cases", "updated_at_utc"),
            ("health_notes", "created_at_utc"), ("diagnostic_records", "occurred_at_utc"),
        ):
            if cancel_event.is_set():
                raise DiagnosticCancelled("diagnostic_cancelled")
            row = connection.execute(
                f"SELECT COUNT(*) AS total, MAX(id) AS max_id, MAX({time_column}) AS latest "
                f"FROM {table}"
            ).fetchone()
            facts.append((table, int(row["total"] or 0), int(row["max_id"] or 0), str(row["latest"] or "")))
        return hashlib.sha256(repr(facts).encode("utf-8")).hexdigest()

    @staticmethod
    def _read_device_fact_sources(connection, cancel_event: threading.Event) -> list[dict[str, str]]:
        placeholders = ",".join("?" for _ in _FACT_KEYS)
        rows = connection.execute(
            f"SELECT fact_key, provenance, recorded_at_utc FROM ("
            f"SELECT fact_key, provenance, recorded_at_utc, "
            f"ROW_NUMBER() OVER (PARTITION BY fact_key ORDER BY recorded_at_utc DESC, id DESC) AS position "
            f"FROM device_facts WHERE fact_key IN ({placeholders})"
            f") WHERE position = 1 ORDER BY fact_key LIMIT ?",
            (*_FACT_KEYS, MAX_REPORT_FACTS),
        ).fetchall()
        if cancel_event.is_set():
            raise DiagnosticCancelled("diagnostic_cancelled")
        latest: set[str] = set()
        result = []
        for row in rows:
            key = str(row["fact_key"])
            if key in latest:
                continue
            latest.add(key)
            result.append({
                "label": fact_label(key),
                "source": provenance_label(str(row["provenance"])),
                "recordedAtUtc": _safe_time(row["recorded_at_utc"]),
            })
        return result

    @staticmethod
    def _read_health_counts(connection, cancel_event: threading.Event) -> dict[str, object]:
        case_rows = connection.execute(
            "SELECT status, provenance, COUNT(*) AS total FROM health_cases GROUP BY status, provenance"
        ).fetchall()
        note_row = connection.execute(
            "SELECT SUM(CASE WHEN note_kind = 'question' AND resolved_at_utc IS NULL THEN 1 ELSE 0 END) AS pending, "
            "SUM(CASE WHEN note_kind = 'question' AND resolved_at_utc IS NOT NULL THEN 1 ELSE 0 END) AS confirmed "
            "FROM health_notes"
        ).fetchone()
        if cancel_event.is_set():
            raise DiagnosticCancelled("diagnostic_cancelled")
        statuses = {key: 0 for key in _CASE_STATES}
        sources = {key: 0 for key in _PROVENANCE}
        total = 0
        for row in case_rows:
            count = int(row["total"] or 0)
            total += count
            if str(row["status"]) in statuses:
                statuses[str(row["status"])] += count
            if str(row["provenance"]) in sources:
                sources[str(row["provenance"])] += count
        return {
            "total": total,
            "statuses": statuses,
            "sources": sources,
            "pendingQuestions": int(note_row["pending"] or 0),
            "confirmedQuestions": int(note_row["confirmed"] or 0),
        }


class _BoundedTrendStore:
    """Small V1 TrendAnalyzer facade capped to recent rows and safe fields."""

    def __init__(self, store: ReadOnlyLocalStore, cancel_event: threading.Event) -> None:
        self.store = store
        self.cancel_event = cancel_event
        self.connection = store.connection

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
            (MAX_REPORT_SAMPLES,),
        ).fetchone()

    def iter_samples(self):
        if self.cancel_event.is_set():
            raise DiagnosticCancelled("diagnostic_cancelled")
        return self.connection.execute(
            """SELECT collected_at_utc, cpu_percent, cpu_frequency_ghz, memory_percent,
                      memory_total_bytes, power_state, '{}' AS unavailable_reasons_json
                 FROM (SELECT id, collected_at_utc, cpu_percent, cpu_frequency_ghz,
                              memory_percent, memory_total_bytes, power_state
                       FROM samples ORDER BY collected_at_utc DESC, id DESC LIMIT ?)
                 ORDER BY collected_at_utc, id""",
            (MAX_REPORT_SAMPLES,),
        )

    def event_statistics(self):
        total = int(self.connection.execute("SELECT COUNT(*) FROM anomaly_events").fetchone()[0])
        since = (datetime.now(timezone.utc) - timedelta(days=90)).isoformat(timespec="seconds")
        by_day = {
            str(row["day"]): int(row["count"])
            for row in self.connection.execute(
                """SELECT substr(started_at_utc, 1, 10) AS day, COUNT(*) AS count
                     FROM anomaly_events WHERE started_at_utc >= ?
                     GROUP BY day ORDER BY day DESC LIMIT 90""", (since,)
            )
        }
        return total, dict(sorted(by_day.items()))

    def report_events(self, _limit=500):
        return []

    def health_cases(self, unresolved_only=False):
        where = "WHERE status != 'resolved'" if unresolved_only else ""
        return self.connection.execute(
            f"SELECT status FROM health_cases {where} ORDER BY updated_at_utc DESC, id DESC LIMIT ?",
            (MAX_REPORT_CASES,),
        ).fetchall()


def _health_report_html(preview: dict[str, object]) -> str:
    def esc(value: object) -> str:
        return html.escape(str(value), quote=True)

    metrics = (
        ("CPU 使用率", preview["cpuValid"], preview["cpuMissing"],
         preview["cpuAverage"], preview["cpuMinimum"], preview["cpuMaximum"], "%"),
        ("内存使用率", preview["memoryValid"], preview["memoryMissing"],
         preview["memoryAverage"], preview["memoryMinimum"], preview["memoryMaximum"], "%"),
        ("CPU 频率（仅有效值）", preview["frequencyValid"], preview["frequencyMissing"],
         preview["frequencyAverage"], preview["frequencyMinimum"], preview["frequencyMaximum"], " GHz"),
    )
    metric_rows = "".join(
        f"<tr><th>{esc(name)}</th><td>{int(valid)}</td><td>{int(missing)}</td>"
        f"<td>{_format_metric(valid, average, minimum, maximum, unit)}</td></tr>"
        for name, valid, missing, average, minimum, maximum, unit in metrics
    )
    facts = preview.get("deviceFactSources") or []
    fact_rows = "".join(
        f"<tr><td>{esc(item['label'])}</td><td>{esc(item['source'])}</td>"
        f"<td>{esc(item['recordedAtUtc'])}</td></tr>" for item in facts
    ) or '<tr><td colspan="3">没有可列示的设备档案来源。</td></tr>'
    health = preview["healthCounts"]
    status_labels = (("open", "待观察"), ("monitoring", "观察中"), ("resolved", "已解决"))
    status_rows = "".join(
        f"<tr><th>{label}</th><td>{int(health['statuses'][key])}</td></tr>"
        for key, label in status_labels
    )
    return f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>掌灯设备健康报告</title>
<style>body{{font-family:Segoe UI,Microsoft YaHei,sans-serif;max-width:920px;margin:32px auto;padding:0 20px;color:#173041}}h1,h2{{color:#14666a}}table{{border-collapse:collapse;width:100%;margin:12px 0 24px}}th,td{{border:1px solid #cbd8dc;padding:8px;text-align:left}}.note{{background:#edf5f4;padding:12px;border-radius:8px}}small{{color:#526a73}}</style>
</head><body><h1>设备健康报告</h1><p>生成时间（UTC）：{esc(preview['generatedAtUtc'])}</p>
<p>{esc(preview['scope'])}</p><h2>历史范围</h2><p>{esc(preview['sampleRangeStart'])} 至 {esc(preview['sampleRangeEnd'])}；
纳入 {int(preview['sampleCount'])} / {int(preview['sampleTotal'])} 条样本。</p>
<h2>指标摘要</h2><table><thead><tr><th>指标</th><th>有效数量</th><th>缺失数量</th><th>有效值统计</th></tr></thead><tbody>{metric_rows}</tbody></table>
<p>采样空档：{int(preview['gapCount'])} 处；最大 {esc(preview['largestGapSeconds'])} 秒。供电变化：{int(preview['powerChangeCount'])} 次。供电状态计数：插电 {int(preview['powerCounts']['plugged_in'])}，未插电 {int(preview['powerCounts']['unplugged'])}，未知 {int(preview['powerCounts']['unknown'])}。</p>
<p>规则候选异常：{int(preview['candidateEventCount'])} 条。</p>
<h2>设备档案来源</h2><table><thead><tr><th>事实类别</th><th>来源类型</th><th>记录时间 UTC</th></tr></thead><tbody>{fact_rows}</tbody></table>
<h2>健康记录状态</h2><table><tbody>{status_rows}</tbody></table>
<p>待确认问题 {int(health['pendingQuestions'])} 项；已确认问题 {int(health['confirmedQuestions'])} 项。</p>
<p>记录来源分类：自动采集 {int(health['sources']['automatic'])} 项、人工记录 {int(health['sources']['manual'])} 项、推断记录 {int(health['sources']['inferred'])} 项。</p>
<p class="note">{esc(preview['interpretation'])}</p><small>此文件为离线 HTML 汇总。未包含原始笔记、设备型号值、序列号、路径或日志；不会联网或自动打开。</small>
</body></html>"""


def _safe_time(value: object) -> str:
    if not isinstance(value, str) or not value:
        return "暂无"
    try:
        parsed = datetime.fromisoformat(value)
        if parsed.tzinfo is None:
            return "时间未知"
        return parsed.astimezone(timezone.utc).isoformat(timespec="seconds")
    except (TypeError, ValueError, OverflowError):
        return "时间未知"


def _format_metric(count: int, average: object, minimum: object, maximum: object, unit: str) -> str:
    if count <= 0 or average is None or minimum is None or maximum is None:
        return "暂无有效读数"
    try:
        return f"平均 {float(average):.2f}{unit}；范围 {float(minimum):.2f}–{float(maximum):.2f}{unit}"
    except (TypeError, ValueError, OverflowError):
        return "统计结果未知"


def _is_within(path: Path, root: Path) -> bool:
    try:
        path.resolve(strict=False).relative_to(root.resolve(strict=False))
        return True
    except (ValueError, OSError):
        return False


def _is_reparse_point(path: Path) -> bool:
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    return bool(
        getattr(info, "st_file_attributes", 0)
        & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
    )


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _unlink_owned(path: Path) -> None:
    try:
        if path.parent.exists() and _is_within(path, path.parent) and path.is_file() and not path.is_symlink():
            path.unlink()
    except OSError:
        pass
