"""Bounded V1-backed diagnostics and health-report adapters for V2 lab mode."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import html
import io
import json
import os
from pathlib import Path
import re
import stat
import threading
import time
import uuid
import zipfile
import ctypes
from ctypes import wintypes
try:  # Only the Windows target needs a native file handle.
    import msvcrt
except ImportError:  # pragma: no cover - safe output is blocked on non-Windows.
    msvcrt = None

from super_brain.diagnostics import (
    DiagnosticCancelled,
    DiagnosticSnapshot,
    DiagnosticsService,
    export_preview as v1_export_preview,
    DIAGNOSTIC_TOOL_VERSION,
    MAX_JSON_BYTES,
    MAX_PACKAGE_BYTES,
    PACKAGE_FILES,
)
from super_brain.device_profile import fact_label, provenance_label
from super_brain.trends import TrendAnalyzer
from super_brain.config import config_path as v1_config_path

from domain.device_history import ReadOnlyLocalStore

MAX_REPORT_SAMPLES = 5000
MAX_REPORT_EVENTS = 10_000
MAX_REPORT_CASES = 500
MAX_REPORT_NOTES = 5000
MAX_REPORT_FACTS = 32
MAX_DIAGNOSTIC_MODULE_NAME = re.compile(r"^[a-z][a-z0-9_]{0,63}$")
_FACT_KEYS = (
    "operating_system", "architecture", "cpu_name", "physical_memory_bytes",
    "manufacturer", "system_model",
)
_CASE_STATES = ("open", "monitoring", "resolved")
_PROVENANCE = ("automatic", "manual", "inferred")


def _category_tuple(value: object) -> tuple[str, ...]:
    """The legacy manifest may contain a single description or a sequence."""
    if value is None:
        return ()
    if isinstance(value, str):
        return (value,) if value else ()
    if not isinstance(value, (list, tuple)):
        raise ValueError("diagnostic_category_format_invalid")
    return tuple(str(item) for item in value)


class DeviceCore04Adapter:
    """Use only the current temporary database and output folder."""

    def __init__(
        self, *, isolated_root: Path, database_path: Path,
        sample_interval_seconds: int = 10,
    ) -> None:
        self.isolated_root = Path(isolated_root).resolve(strict=True)
        self.database_path = Path(database_path).resolve(strict=True)
        if not self.database_path.is_file() or not _is_within(self.database_path, self.isolated_root):
            raise ValueError("设备自检必须绑定当前隔离 SQLite")
        self.sample_interval_seconds = max(1, int(sample_interval_seconds))
        self.data_dir = self.isolated_root / "v2-local-diagnostics-scope"
        self.output_dir = self.isolated_root / "device-core04-output"
        self._health_preview_token: str | None = None
        self._health_preview: dict | None = None
        self._health_preview_fingerprint: str | None = None
        self._health_preview_anchor: datetime | None = None

    @staticmethod
    def diagnostic_package_preview() -> dict[str, object]:
        """Return V1's fixed package manifest with no chosen path or data values."""
        source = v1_export_preview()
        included = _category_tuple(source.get("included_categories"))
        excluded = _category_tuple(source.get("excluded_categories"))
        return {
            "files": tuple(str(item) for item in source.get("files", ())),
            "includedCategories": included,
            "excludedCategories": excluded,
            # QML receives these bridge values as PyObjectWrapper tuples. Keep
            # the typed source fields for Python callers and expose strings for
            # predictable, safe rendering in Qt Quick.
            "includedCategoriesText": "；".join(included),
            "excludedCategoriesText": "；".join(excluded),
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
        destination_path: str | Path | None = None,
    ) -> dict[str, object] | None:
        if not confirmed:
            return None
        if destination_path is None:
            self._ensure_output_dir()
            filename = f"diagnostics-{uuid.uuid4().hex}.zip"
            destination = self._safe_output_path(filename)
        else:
            destination = self._user_selected_output_path(destination_path, ".zip")
            filename = destination.name
        owned = None
        try:
            payload = json.dumps(
                snapshot.to_export_document(), ensure_ascii=False,
                sort_keys=True, separators=(",", ":"),
            ).encode("utf-8")
            if len(payload) > MAX_JSON_BYTES:
                raise ValueError("diagnostic_payload_too_large")
            readme = (
                "Super Brain 本地脱敏诊断包\n"
                f"诊断工具版本：{DIAGNOSTIC_TOOL_VERSION}\n"
                "此包仅含固定字段白名单构造的结构版本、检查状态、内置技能状态和聚合数量。\n"
                "不含文件路径、窗口标题、剪贴板正文、文档正文、原始数据库或原始日志。\n"
                "诊断包由用户主动创建；程序不会上传或发送此文件。\n"
            ).encode("utf-8")
            owned = _ExclusiveOutputFile(destination)
            with zipfile.ZipFile(
                owned.stream, mode="w", compression=zipfile.ZIP_DEFLATED,
                compresslevel=6,
            ) as archive:
                archive.writestr(PACKAGE_FILES[0], payload)
                archive.writestr(PACKAGE_FILES[1], readme)
            owned.flush()
            size = owned.size_bytes()
            if size > MAX_PACKAGE_BYTES:
                raise ValueError("diagnostic_package_too_large")
            content = owned.read_bytes()
            self._verify_diagnostic_package(destination, size, content)
            digest = hashlib.sha256(content).hexdigest()
            owned.verify_path_identity()
            owned.close_success()
            return {
                "filename": filename,
                "sizeBytes": int(size),
                "sha256": digest,
                "status": "脱敏诊断包已写入用户明确选定的本地位置；不会上传或覆盖文件。",
            }
        except Exception as exc:
            if owned is not None and not owned.cleanup_if_owned():
                raise OutputCleanupUnverified("diagnostic_output_cleanup_unverified") from None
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
            generated_at = datetime.now(timezone.utc)
            preview = self._build_health_preview(store.connection, cancel_event, generated_at)
            fingerprint = _health_preview_fingerprint(preview)
            preview_token = uuid.uuid4().hex
            self._health_preview_token = preview_token
            self._health_preview = preview
            self._health_preview_fingerprint = fingerprint
            self._health_preview_anchor = generated_at
            return preview_token, dict(preview)
        finally:
            try:
                store.connection.rollback()
            finally:
                store.close()

    def export_health_report(
        self, preview_token: str, *, confirmed: bool,
        destination_path: str | Path | None = None,
    ) -> dict[str, object] | None:
        if not confirmed:
            return None
        if (not self._health_preview_token or preview_token != self._health_preview_token
                or self._health_preview is None or self._health_preview_fingerprint is None
                or self._health_preview_anchor is None):
            raise ValueError("health_report_preview_expired")
        cancel_event = threading.Event()
        store = ReadOnlyLocalStore.open_existing(self.database_path, cancel_event)
        try:
            started = time.monotonic()
            store.connection.set_progress_handler(
                lambda: int(cancel_event.is_set() or time.monotonic() - started > 2.0), 1000
            )
            store.connection.execute("BEGIN")
            current_preview = self._build_health_preview(
                store.connection, cancel_event, self._health_preview_anchor,
            )
            current = _health_preview_fingerprint(current_preview)
        except Exception:
            self._clear_health_preview()
            raise ValueError("health_report_preview_unverifiable") from None
        finally:
            try:
                store.connection.rollback()
            finally:
                store.close()
        if current != self._health_preview_fingerprint:
            self._clear_health_preview()
            raise ValueError("health_report_preview_stale")
        if destination_path is None:
            self._ensure_output_dir()
            filename = f"health-report-{uuid.uuid4().hex}.html"
            destination = self._safe_output_path(filename)
        else:
            destination = self._user_selected_output_path(destination_path, ".html")
            filename = destination.name
        payload = _health_report_html(self._health_preview).encode("utf-8")
        if len(payload) > 512 * 1024:
            raise ValueError("health_report_too_large")
        owned = None
        try:
            owned = _ExclusiveOutputFile(destination)
            owned.stream.write(payload)
            owned.flush()
            content = owned.read_bytes()
            self._verify_html_report(destination, content)
            owned.verify_path_identity()
            size = owned.size_bytes()
            digest = hashlib.sha256(content).hexdigest()
            owned.close_success()
            self._clear_health_preview()
            return {
                "filename": filename,
                "sizeBytes": size,
                "sha256": digest,
                "status": "离线健康报告已写入用户明确选定的本地位置；报告仅含汇总，不含人工笔记正文。",
            }
        except Exception as exc:
            if owned is not None and not owned.cleanup_if_owned():
                raise OutputCleanupUnverified("health_output_cleanup_unverified") from None
            raise RuntimeError(type(exc).__name__) from None

    def _clear_health_preview(self) -> None:
        self._health_preview_token = None
        self._health_preview = None
        self._health_preview_fingerprint = None
        self._health_preview_anchor = None

    def invalidate_health_report_preview(self, preview_token: str | None = None) -> None:
        if preview_token is None or preview_token == self._health_preview_token:
            self._clear_health_preview()

    def _build_health_preview(self, connection, cancel_event: threading.Event,
                              generated_at: datetime) -> dict[str, object]:
        bounded_store = _BoundedTrendStore(
            connection, cancel_event,
            event_window_anchor=generated_at,
        )
        summary = TrendAnalyzer(
            bounded_store, sample_interval_seconds=self.sample_interval_seconds,
        ).summarize()
        self._check_cancel(cancel_event)
        sample_probe = int(connection.execute(
            "SELECT COUNT(*) FROM (SELECT id FROM samples ORDER BY collected_at_utc DESC, id DESC LIMIT ?)",
            (MAX_REPORT_SAMPLES + 1,),
        ).fetchone()[0])
        sample_total_limited = sample_probe > MAX_REPORT_SAMPLES
        sample_total = min(sample_probe, MAX_REPORT_SAMPLES)
        facts = self._read_device_fact_sources(connection, cancel_event)
        health_counts = self._read_health_counts(connection, cancel_event)
        event_statuses = {key: 0 for key in ("active", "ended", "interrupted")}
        recent_event_statuses = connection.execute(
            """SELECT status FROM anomaly_events
               ORDER BY started_at_utc DESC, id DESC LIMIT ?""",
            (MAX_REPORT_EVENTS + 1,),
        ).fetchall()
        event_statuses_limited = len(recent_event_statuses) > MAX_REPORT_EVENTS
        for row in recent_event_statuses[:MAX_REPORT_EVENTS]:
            if str(row["status"]) in event_statuses:
                event_statuses[str(row["status"])] += 1
        return {
            "generatedAtUtc": _safe_time(generated_at.isoformat()),
            "sampleRangeStart": _safe_time(summary.get("first_sample")),
            "sampleRangeEnd": _safe_time(summary.get("last_sample")),
            "sampleCount": int(summary.get("sample_count", 0)),
            "sampleTotal": sample_total,
            "sampleTotalAtLeast": sample_total_limited,
            "sampleLimit": MAX_REPORT_SAMPLES,
            "sampleLimited": sample_total_limited or sample_total > int(summary.get("sample_count", 0)),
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
            "candidateEventsLimited": bool(summary["events_limited"] or event_statuses_limited),
            "candidateEventStatusesLimited": event_statuses_limited,
            "candidateEventStatuses": event_statuses,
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
                f"趋势使用最近最多 {MAX_REPORT_SAMPLES} 条隔离样本；候选事件状态最多统计最近 "
                f"{MAX_REPORT_EVENTS} 条事件；健康记录最多统计最近 {MAX_REPORT_CASES} 条记录及 "
                f"{MAX_REPORT_NOTES} 条笔记。超过这些范围时按下限显示。"
            ),
        }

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
    def _user_selected_output_path(destination_path: str | Path, expected_suffix: str) -> Path:
        """Validate a picker-selected file target; actual creation remains CREATE_NEW by handle."""
        if not isinstance(destination_path, (str, Path)):
            raise ValueError("selected_output_path_invalid")
        target = Path(destination_path)
        if (not target.is_absolute() or target.suffix.lower() != expected_suffix
                or target.name in {"", ".", ".."} or len(target.name) > 180):
            raise ValueError("selected_output_path_invalid")
        parent = target.parent
        parent_info = parent.lstat()
        if (not stat.S_ISDIR(parent_info.st_mode) or parent.is_symlink() or _is_reparse_point(parent)):
            raise ValueError("selected_output_directory_invalid")
        canonical_parent = parent.resolve(strict=True)
        if not canonical_parent.is_dir():
            raise ValueError("selected_output_directory_invalid")
        target = canonical_parent / target.name
        if target.exists() or target.is_symlink() or _is_reparse_point(target):
            raise FileExistsError("selected_output_already_exists")
        return target

    @staticmethod
    def _verify_diagnostic_package(path: Path, reported_size: int, content: bytes | None = None) -> None:
        if not path.is_file() or path.stat().st_size != reported_size or reported_size > 256 * 1024:
            raise ValueError("diagnostic_package_verification_failed")
        with zipfile.ZipFile(io.BytesIO(content) if content is not None else path, "r") as archive:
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
    def _verify_html_report(path: Path, content: bytes | None = None) -> None:
        if not path.is_file() or path.stat().st_size > 512 * 1024:
            raise ValueError("health_report_verification_failed")
        document = (content.decode("utf-8") if content is not None
                    else path.read_text(encoding="utf-8"))
        if ("<html" not in document or "<script" in document.casefold()
                or "http://" in document.casefold() or "https://" in document.casefold()):
            raise ValueError("health_report_must_be_offline_html")

    @staticmethod
    def _read_device_fact_sources(connection, cancel_event: threading.Event) -> list[dict[str, str]]:
        rows = []
        for key in _FACT_KEYS[:MAX_REPORT_FACTS]:
            if cancel_event.is_set():
                raise DiagnosticCancelled("diagnostic_cancelled")
            row = connection.execute(
                "SELECT fact_key, provenance, recorded_at_utc FROM device_facts "
                "WHERE fact_key = ? ORDER BY recorded_at_utc DESC, id DESC LIMIT 1",
                (key,),
            ).fetchone()
            if row is not None:
                rows.append(row)
        result = []
        for row in rows:
            key = str(row["fact_key"])
            result.append({
                "label": fact_label(key),
                "source": provenance_label(str(row["provenance"])),
                "recordedAtUtc": _safe_time(row["recorded_at_utc"]),
            })
        return result

    @staticmethod
    def _read_health_counts(connection, cancel_event: threading.Event) -> dict[str, object]:
        case_rows = connection.execute(
            """SELECT status, provenance FROM health_cases
               ORDER BY updated_at_utc DESC, id DESC LIMIT ?""",
            (MAX_REPORT_CASES + 1,),
        ).fetchall()
        cases_limited = len(case_rows) > MAX_REPORT_CASES
        case_rows = case_rows[:MAX_REPORT_CASES]
        note_rows = connection.execute(
            """SELECT note_kind, resolved_at_utc FROM health_notes
               ORDER BY id DESC LIMIT ?""",
            (MAX_REPORT_NOTES + 1,),
        ).fetchall()
        notes_limited = len(note_rows) > MAX_REPORT_NOTES
        note_rows = note_rows[:MAX_REPORT_NOTES]
        if cancel_event.is_set():
            raise DiagnosticCancelled("diagnostic_cancelled")
        statuses = {key: 0 for key in _CASE_STATES}
        sources = {key: 0 for key in _PROVENANCE}
        total = 0
        for row in case_rows:
            total += 1
            if str(row["status"]) in statuses:
                statuses[str(row["status"])] += 1
            if str(row["provenance"]) in sources:
                sources[str(row["provenance"])] += 1
        pending = sum(1 for row in note_rows
                      if row["note_kind"] == "question" and row["resolved_at_utc"] is None)
        confirmed = sum(1 for row in note_rows
                        if row["note_kind"] == "question" and row["resolved_at_utc"] is not None)
        return {
            "total": total,
            "totalAtLeast": cases_limited,
            "statuses": statuses,
            "sources": sources,
            "questionsWindowLimited": notes_limited,
            "pendingQuestions": pending,
            "confirmedQuestions": confirmed,
        }


class _BoundedTrendStore:
    """Small V1 TrendAnalyzer facade capped to recent rows and safe fields."""

    def __init__(self, store, cancel_event: threading.Event, *,
                 event_window_anchor: datetime | None = None) -> None:
        self.store = store
        self.cancel_event = cancel_event
        self.connection = getattr(store, "connection", store)
        self.event_window_anchor = event_window_anchor or datetime.now(timezone.utc)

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
        probe = self.connection.execute(
            """SELECT id FROM anomaly_events ORDER BY started_at_utc DESC, id DESC LIMIT ?""",
            (MAX_REPORT_EVENTS + 1,),
        ).fetchall()
        self.event_limited = len(probe) > MAX_REPORT_EVENTS
        total = min(len(probe), MAX_REPORT_EVENTS)
        since = (self.event_window_anchor - timedelta(days=90)).isoformat(timespec="seconds")
        by_day = {
            str(row["day"]): int(row["count"])
            for row in self.connection.execute(
                """SELECT day, COUNT(*) AS count FROM (
                       SELECT substr(started_at_utc, 1, 10) AS day FROM anomaly_events
                       WHERE started_at_utc >= ? ORDER BY started_at_utc DESC, id DESC LIMIT ?
                   ) GROUP BY day ORDER BY day DESC LIMIT 90""", (since, MAX_REPORT_EVENTS)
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
    sample_range_label = (
        f"最近最多 {int(preview['sampleLimit'])} 条中的 {int(preview['sampleCount'])} 条；"
        f"样本总量至少 {int(preview['sampleTotal'])} 条"
        if preview.get("sampleTotalAtLeast") else
        f"{int(preview['sampleCount'])} / {int(preview['sampleTotal'])} 条"
    )
    event_limit_label = (
        f"（状态仅统计最近 {MAX_REPORT_EVENTS} 条）"
        if preview.get("candidateEventStatusesLimited") else ""
    )
    health_limit_label = (
        f"（健康记录计数限最近 {MAX_REPORT_CASES} 条；问题计数限最近 {MAX_REPORT_NOTES} 条笔记）"
        if health.get("totalAtLeast") or health.get("questionsWindowLimited") else ""
    )
    return f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>掌灯设备健康报告</title>
<style>body{{font-family:Segoe UI,Microsoft YaHei,sans-serif;max-width:920px;margin:32px auto;padding:0 20px;color:#173041}}h1,h2{{color:#14666a}}table{{border-collapse:collapse;width:100%;margin:12px 0 24px}}th,td{{border:1px solid #cbd8dc;padding:8px;text-align:left}}.note{{background:#edf5f4;padding:12px;border-radius:8px}}small{{color:#526a73}}</style>
</head><body><h1>设备健康报告</h1><p>生成时间（UTC）：{esc(preview['generatedAtUtc'])}</p>
<p>{esc(preview['scope'])}</p><h2>历史范围</h2><p>{esc(preview['sampleRangeStart'])} 至 {esc(preview['sampleRangeEnd'])}；
{esc(sample_range_label)}。</p>
<h2>指标摘要</h2><table><thead><tr><th>指标</th><th>有效数量</th><th>缺失数量</th><th>有效值统计</th></tr></thead><tbody>{metric_rows}</tbody></table>
<p>采样空档：{int(preview['gapCount'])} 处；最大 {esc(preview['largestGapSeconds'])} 秒。供电变化：{int(preview['powerChangeCount'])} 次。供电状态计数：插电 {int(preview['powerCounts']['plugged_in'])}，未插电 {int(preview['powerCounts']['unplugged'])}，未知 {int(preview['powerCounts']['unknown'])}。</p>
<p>规则候选异常：{int(preview['candidateEventCount'])} 条；活动 {int(preview['candidateEventStatuses']['active'])}，已结束 {int(preview['candidateEventStatuses']['ended'])}，中断 {int(preview['candidateEventStatuses']['interrupted'])}{esc(event_limit_label)}。候选记录不是已确诊故障。</p>
<h2>设备档案来源</h2><table><thead><tr><th>事实类别</th><th>来源类型</th><th>记录时间 UTC</th></tr></thead><tbody>{fact_rows}</tbody></table>
<h2>健康记录状态</h2><table><tbody>{status_rows}</tbody></table>
<p>最近最多 {MAX_REPORT_NOTES} 条笔记中的待确认问题 {int(health['pendingQuestions'])} 项、已确认问题 {int(health['confirmedQuestions'])} 项{esc(health_limit_label)}。</p>
<p>记录来源分类：自动采集 {int(health['sources']['automatic'])} 项、人工记录 {int(health['sources']['manual'])} 项、推断记录 {int(health['sources']['inferred'])} 项。</p>
<p class="note">{esc(preview['interpretation'])}</p><small>此文件为离线 HTML 汇总。未包含原始笔记、设备型号值、序列号、路径或日志；不会联网或自动打开。</small>
</body></html>"""


def _health_preview_fingerprint(preview: dict[str, object]) -> str:
    """Hash only the sanitized values that the confirmed HTML can contain."""
    content = {key: value for key, value in preview.items() if key != "generatedAtUtc"}
    canonical = json.dumps(content, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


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


class OutputCleanupUnverified(RuntimeError):
    """The output path no longer matches the file handle created by this call."""


class _ByHandleFileInformation(ctypes.Structure):
    _fields_ = [
        ("dwFileAttributes", wintypes.DWORD),
        ("ftCreationTime", wintypes.FILETIME),
        ("ftLastAccessTime", wintypes.FILETIME),
        ("ftLastWriteTime", wintypes.FILETIME),
        ("dwVolumeSerialNumber", wintypes.DWORD),
        ("nFileSizeHigh", wintypes.DWORD),
        ("nFileSizeLow", wintypes.DWORD),
        ("nNumberOfLinks", wintypes.DWORD),
        ("nFileIndexHigh", wintypes.DWORD),
        ("nFileIndexLow", wintypes.DWORD),
    ]


class _FileDispositionInformation(ctypes.Structure):
    _fields_ = [("DeleteFile", wintypes.BOOLEAN)]


class _ExclusiveOutputFile:
    """Create-new output with a held identity handle and non-replaceable parent.

    The V2 target is Windows. We intentionally block output on other operating
    systems because portable path-based unlink cannot provide the required
    replacement-race guarantee here.
    """

    _GENERIC_READ = 0x80000000
    _GENERIC_WRITE = 0x40000000
    _DELETE = 0x00010000
    _FILE_READ_ATTRIBUTES = 0x0080
    _SHARE_READ_WRITE = 0x00000001 | 0x00000002
    _OPEN_EXISTING = 3
    _CREATE_NEW = 1
    _FILE_ATTRIBUTE_NORMAL = 0x00000080
    _FILE_FLAG_OPEN_REPARSE_POINT = 0x00200000
    _FILE_FLAG_BACKUP_SEMANTICS = 0x02000000
    _FILE_ATTRIBUTE_DIRECTORY = 0x00000010
    _FILE_ATTRIBUTE_REPARSE_POINT = 0x00000400
    _FILE_DISPOSITION_INFO = 4

    def __init__(self, path: Path) -> None:
        if os.name != "nt" or msvcrt is None:
            raise OSError("owned_output_requires_windows_handle")
        self.path = Path(path)
        self.fd: int | None = None
        self.parent_handle = None
        self.stream = None
        self._closed = False
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        self._kernel = kernel
        self._configure_api(kernel)

        parent_info = self.path.parent.lstat()
        if (not stat.S_ISDIR(parent_info.st_mode) or self.path.parent.is_symlink()
                or _is_reparse_point(self.path.parent)):
            raise ValueError("isolated_output_directory_invalid")
        self.parent_handle = self._open_handle(
            self.path.parent, self._FILE_READ_ATTRIBUTES,
            self._OPEN_EXISTING,
            self._FILE_FLAG_BACKUP_SEMANTICS | self._FILE_FLAG_OPEN_REPARSE_POINT,
        )
        parent_native = self._information(self.parent_handle)
        if not (parent_native.dwFileAttributes & self._FILE_ATTRIBUTE_DIRECTORY) or (
                parent_native.dwFileAttributes & self._FILE_ATTRIBUTE_REPARSE_POINT):
            self._close_parent()
            raise ValueError("isolated_output_directory_invalid")
        self.parent_identity = self._identity(parent_native)

        try:
            raw_handle = self._open_handle(
                self.path,
                self._GENERIC_READ | self._GENERIC_WRITE | self._DELETE,
                self._CREATE_NEW,
                self._FILE_ATTRIBUTE_NORMAL | self._FILE_FLAG_OPEN_REPARSE_POINT,
            )
        except OSError as exc:
            self._close_parent()
            if getattr(exc, "winerror", None) in {80, 183}:
                raise FileExistsError("generated_output_already_exists") from None
            raise
        try:
            self.fd = msvcrt.open_osfhandle(int(raw_handle), os.O_RDWR | os.O_BINARY)
            self.file_identity = self._identity(self._information(
                msvcrt.get_osfhandle(self.fd)
            ))
            self.stream = os.fdopen(self.fd, "w+b", closefd=False)
        except Exception:
            kernel.CloseHandle(raw_handle)
            self._close_parent()
            self.fd = None
            raise

    @classmethod
    def _configure_api(cls, kernel) -> None:
        kernel.CreateFileW.argtypes = [
            wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
            wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE,
        ]
        kernel.CreateFileW.restype = wintypes.HANDLE
        kernel.GetFileInformationByHandle.argtypes = [
            wintypes.HANDLE, ctypes.POINTER(_ByHandleFileInformation),
        ]
        kernel.GetFileInformationByHandle.restype = wintypes.BOOL
        kernel.SetFileInformationByHandle.argtypes = [
            wintypes.HANDLE, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD,
        ]
        kernel.SetFileInformationByHandle.restype = wintypes.BOOL
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel.CloseHandle.restype = wintypes.BOOL

    @classmethod
    def _open_handle(cls, path: Path, access: int, disposition: int, flags: int):
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.CreateFileW.argtypes = [
            wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
            wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE,
        ]
        kernel.CreateFileW.restype = wintypes.HANDLE
        handle = kernel.CreateFileW(
            str(path), access, cls._SHARE_READ_WRITE, None, disposition, flags, None,
        )
        invalid = ctypes.c_void_p(-1).value
        if handle in (None, invalid):
            error = ctypes.get_last_error()
            raise ctypes.WinError(error, "CreateFileW failed", str(path))
        return handle

    def _information(self, handle) -> _ByHandleFileInformation:
        value = _ByHandleFileInformation()
        if not self._kernel.GetFileInformationByHandle(handle, ctypes.byref(value)):
            raise OSError(ctypes.get_last_error(), "GetFileInformationByHandle failed")
        return value

    @staticmethod
    def _identity(info: _ByHandleFileInformation) -> tuple[int, int]:
        return (
            int(info.dwVolumeSerialNumber),
            (int(info.nFileIndexHigh) << 32) | int(info.nFileIndexLow),
        )

    def _path_matches_open_file(self) -> bool:
        if self.fd is None or self.parent_handle is None:
            return False
        try:
            parent_now = self._information(self.parent_handle)
            if self._identity(parent_now) != self.parent_identity:
                return False
            own = self._information(msvcrt.get_osfhandle(self.fd))
            if (self._identity(own) != self.file_identity
                    or own.nNumberOfLinks != 1
                    or own.dwFileAttributes & (
                        self._FILE_ATTRIBUTE_DIRECTORY | self._FILE_ATTRIBUTE_REPARSE_POINT
                    )):
                return False
            path_handle = self._open_handle(
                self.path, self._FILE_READ_ATTRIBUTES, self._OPEN_EXISTING,
                self._FILE_FLAG_OPEN_REPARSE_POINT,
            )
            try:
                current_path = self._information(path_handle)
                return (
                    self._identity(current_path) == self.file_identity
                    and current_path.nNumberOfLinks == 1
                    and not current_path.dwFileAttributes & self._FILE_ATTRIBUTE_REPARSE_POINT
                )
            finally:
                self._kernel.CloseHandle(path_handle)
        except OSError:
            return False

    def verify_path_identity(self) -> None:
        if not self._path_matches_open_file():
            raise OutputCleanupUnverified("output_identity_verification_failed")

    def flush(self) -> None:
        if self.stream is None or self.fd is None:
            raise OSError("output_handle_closed")
        self.stream.flush()
        os.fsync(self.fd)

    def size_bytes(self) -> int:
        if self.fd is None:
            raise OSError("output_handle_closed")
        return int(os.fstat(self.fd).st_size)

    def read_bytes(self) -> bytes:
        if self.fd is None or self.stream is None:
            raise OSError("output_handle_closed")
        self.stream.flush()
        position = self.stream.tell()
        self.stream.seek(0)
        content = self.stream.read()
        self.stream.seek(position)
        return content

    def close_success(self) -> None:
        self.verify_path_identity()
        self._close_file()
        self._close_parent()
        self._closed = True

    def cleanup_if_owned(self) -> bool:
        if self._closed:
            return True
        if self.fd is None:
            self._close_parent()
            self._closed = True
            return True
        if not self._path_matches_open_file():
            self._close_file()
            self._close_parent()
            self._closed = True
            return False
        disposition = _FileDispositionInformation(True)
        handle = msvcrt.get_osfhandle(self.fd)
        deleted = bool(self._kernel.SetFileInformationByHandle(
            handle, self._FILE_DISPOSITION_INFO, ctypes.byref(disposition), ctypes.sizeof(disposition),
        ))
        self._close_file()
        self._close_parent()
        self._closed = True
        return deleted

    def _close_file(self) -> None:
        if self.stream is not None:
            try:
                self.stream.close()
            except OSError:
                pass
            self.stream = None
        if self.fd is not None:
            try:
                os.close(self.fd)
            except OSError:
                pass
            self.fd = None

    def _close_parent(self) -> None:
        if self.parent_handle is not None:
            self._kernel.CloseHandle(self.parent_handle)
            self.parent_handle = None
