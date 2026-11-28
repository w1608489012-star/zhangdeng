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
        self.previous_sample = None
        self.last_transition = None
        self.last_sample_duration_ms = 0.0
        self._last_append_receipt: tuple[int, str, str, int] | None = None

    def start(self) -> None:
        self._ensure_open()
        self.monitor.start()

    def tick(self):
        self._ensure_open()
        result = self.monitor.tick()
        if result is None:
            return None
        sample, transition = result
        self.previous_sample = self.last_sample
        self.last_transition = transition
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


    def append_health_note(self, case_id: int, note_kind: str, content: str) -> int:
        """Append one explicit manual note through the inherited V1 LocalStore API."""
        self._ensure_open()
        self._last_append_receipt = None
        case_id = _positive_internal_id(case_id, "健康记录")
        note_kind = str(note_kind).strip()
        content = str(content).strip()
        if note_kind not in {"observation", "action", "result", "question"}:
            raise ValueError("记录类型无效")
        if not content:
            raise ValueError("记录内容不能为空")
        if len(content) > 4000:
            raise ValueError("记录内容超过允许长度")
        connection = self.store.connection
        try:
            connection.execute("BEGIN IMMEDIATE")
            case = connection.execute(
                "SELECT status FROM health_cases WHERE id = ?", (case_id,)
            ).fetchone()
            if case is None:
                raise ValueError("所选健康记录已不存在")
            if str(case["status"]) == "resolved":
                raise ValueError("已解决的记录不能继续添加笔记")
            note_id = self.store.add_health_note(
                case_id,
                note_kind,
                content,
                provenance="manual",
                evidence_source="用户在 V2 隔离设备实验中的人工记录",
            )
            # LocalStore's inherited context manager may commit before this
            # method's verification completes. Preserve the exact new identity
            # so the bridge can distinguish this operation from an older match.
            self._last_append_receipt = (case_id, note_kind, content, int(note_id))
            saved = connection.execute(
                "SELECT health_case_id, note_kind, content, provenance FROM health_notes WHERE id = ?",
                (note_id,),
            ).fetchone()
            if (saved is None or int(saved["health_case_id"]) != case_id
                    or str(saved["note_kind"]) != note_kind
                    or str(saved["content"]) != content
                    or str(saved["provenance"]) != "manual"):
                raise RuntimeError("笔记写入后未能核验目标记录")
            return note_id
        except Exception:
            if connection.in_transaction:
                connection.rollback()
            raise

    def clear_append_receipt(self) -> None:
        """Invalidate prior operation evidence before a new bridge attempt."""
        self._last_append_receipt = None

    def take_append_receipt(self) -> tuple[int, str, str, int] | None:
        value = self._last_append_receipt
        self._last_append_receipt = None
        return value

    def confirm_health_question(self, case_id: int, note_id: int) -> str:
        """Confirm exactly one pending question; never changes the parent case state."""
        self._ensure_open()
        case_id = _positive_internal_id(case_id, "健康记录")
        note_id = _positive_internal_id(note_id, "问题")
        connection = self.store.connection
        try:
            connection.execute("BEGIN IMMEDIATE")
            case = connection.execute(
                "SELECT status FROM health_cases WHERE id = ?", (case_id,)
            ).fetchone()
            note = connection.execute(
                "SELECT health_case_id, note_kind, resolved_at_utc FROM health_notes WHERE id = ?",
                (note_id,),
            ).fetchone()
            if case is None or note is None:
                raise ValueError("健康记录或问题已不存在")
            if int(note["health_case_id"]) != case_id:
                raise ValueError("问题不属于当前健康记录")
            if str(note["note_kind"]) != "question":
                raise ValueError("只能确认待确认问题")
            if note["resolved_at_utc"] is not None:
                connection.rollback()
                return "already_confirmed"
            parent_status = str(case["status"])
            self.store.resolve_health_note(note_id)
            confirmed = connection.execute(
                "SELECT health_case_id, note_kind, resolved_at_utc FROM health_notes WHERE id = ?",
                (note_id,),
            ).fetchone()
            parent_after = connection.execute(
                "SELECT status FROM health_cases WHERE id = ?", (case_id,)
            ).fetchone()
            if (confirmed is None or confirmed["resolved_at_utc"] is None
                    or int(confirmed["health_case_id"]) != case_id
                    or str(confirmed["note_kind"]) != "question"
                    or parent_after is None or str(parent_after["status"]) != parent_status):
                raise RuntimeError("问题确认写入后未能核验对象或父记录状态")
            return "confirmed"
        except Exception:
            if connection.in_transaction:
                connection.rollback()
            raise

    def resolve_health_case(self, case_id: int) -> str:
        """Mark a selected record resolved without confirming its outstanding questions."""
        self._ensure_open()
        case_id = _positive_internal_id(case_id, "健康记录")
        connection = self.store.connection
        try:
            connection.execute("BEGIN IMMEDIATE")
            case = connection.execute(
                "SELECT status, resolved_at_utc FROM health_cases WHERE id = ?", (case_id,)
            ).fetchone()
            if case is None:
                raise ValueError("所选健康记录已不存在")
            if str(case["status"]) == "resolved":
                connection.rollback()
                return "already_resolved"
            question_states = [
                (int(row["id"]), row["resolved_at_utc"])
                for row in connection.execute(
                    "SELECT id, resolved_at_utc FROM health_notes "
                    "WHERE health_case_id = ? AND note_kind = 'question' ORDER BY id",
                    (case_id,),
                )
            ]
            self.store.resolve_health_case(case_id)
            current = connection.execute(
                "SELECT status, resolved_at_utc FROM health_cases WHERE id = ?", (case_id,)
            ).fetchone()
            questions_after = [
                (int(row["id"]), row["resolved_at_utc"])
                for row in connection.execute(
                    "SELECT id, resolved_at_utc FROM health_notes "
                    "WHERE health_case_id = ? AND note_kind = 'question' ORDER BY id",
                    (case_id,),
                )
            ]
            if (current is None or str(current["status"]) != "resolved"
                    or current["resolved_at_utc"] is None or question_states != questions_after):
                raise RuntimeError("记录状态写入后未能核验；待确认问题状态未被保证")
            return "resolved"
        except Exception:
            if connection.in_transaction:
                connection.rollback()
            raise

    def close(self) -> None:
        if self.closed:
            return
        self.closed = True
        # MonitorController is the sole owner/closer of this session's store.
        self.monitor.close()

    def _ensure_open(self) -> None:
        if self.closed:
            raise RuntimeError("设备采样会话已关闭")




def _positive_internal_id(value: int, label: str) -> int:
    if isinstance(value, bool):
        raise ValueError(f"{label}身份无效")
    try:
        result = int(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"{label}身份无效") from exc
    if result <= 0:
        raise ValueError(f"{label}身份无效")
    return result
