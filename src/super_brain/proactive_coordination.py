"""Bounded, local-only aggregation of existing scenario and task status."""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import stat
import tempfile
import threading
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Mapping

from .scenario_advice import ScenarioAdviceEvaluation, ScenarioAdviceService
from .scenario_explanation import assess_evidence_timing

PREFERENCES_VERSION = 1
MAX_PREFERENCES_BYTES = 64 * 1024
MAX_LEDGER_ENTRIES = 128
MAX_SOURCE_ROWS = 30
MAX_CANDIDATES = 10
HOME_CANDIDATE_LIMIT = 3
MAX_STATUS_AGE_SECONDS = 7 * 24 * 60 * 60
FUTURE_TOLERANCE_SECONDS = 120

SOURCE_KINDS = frozenset({"scenario", "workflow", "automation"})
PRIORITIES = frozenset({"important", "general", "reference"})
FRESHNESS = frozenset({"fresh", "expired", "unknown"})
ROUTES = {
    "scenario": "scenario_center",
    "workflow": "workflow_center",
    "automation": "automation_center",
}
DISPOSITIONS = frozenset({"active", "snoozed", "ignored", "resolved"})
SCENARIO_STATES = frozenset({
    "scenario.recommended", "scenario.severe", "scenario.unknown",
    "scenario.not_matched", "scenario.disabled",
})
WORKFLOW_STATES = frozenset({
    "workflow.awaiting_approval", "workflow.failed", "workflow.needs_review", "workflow.unknown",
    "workflow.completed", "workflow.cancelled", "workflow.skipped", "workflow.running", "workflow.queued",
})
AUTOMATION_STATES = frozenset({
    "automation.awaiting_confirmation", "automation.failed", "automation.unknown",
    "automation.completed", "automation.cancelled", "automation.skipped",
})


class CoordinationConfigError(ValueError):
    """The bounded local coordination preference file is unsafe or invalid."""


@dataclass(frozen=True)
class AttentionCandidate:
    source_kind: str
    source_key_hash: str
    state_code: str
    priority: str
    evidence_time: str | None
    freshness: str
    why: str
    next_route: str
    signature: str

    @property
    def title(self) -> str:
        return _title(self.state_code)


@dataclass(frozen=True)
class LedgerEntry:
    source_kind: str
    source_key_hash: str
    signature: str
    state_code: str
    priority: str
    freshness: str
    evidence_time: str | None
    first_seen_utc: str
    last_seen_utc: str
    disposition: str
    snooze_until_utc: str | None = None


@dataclass(frozen=True)
class CoordinationPreferences:
    workflow_attention: bool = False
    automation_attention: bool = False
    ledger: tuple[LedgerEntry, ...] = ()
    truncated_count: int = 0
    updated_at_utc: str = ""


@dataclass(frozen=True)
class CoordinationSnapshot:
    candidates: tuple[AttentionCandidate, ...] = ()
    history: tuple[LedgerEntry, ...] = ()
    new_signatures: frozenset[str] = frozenset()
    paused: bool = False
    do_not_disturb: bool = False
    truncated_count: int = 0
    status: str = ""
    preferences: CoordinationPreferences = CoordinationPreferences()

    @property
    def home_candidates(self) -> tuple[AttentionCandidate, ...]:
        return self.candidates[:HOME_CANDIDATE_LIMIT]


@dataclass(frozen=True)
class RouteResolution:
    allowed: bool
    route: str | None = None
    target_id: str | None = None
    run_id: str | None = None
    reason: str = ""


def _iso_utc(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _parse_time(value: object) -> datetime | None:
    if type(value) is not str or len(value) > 48:
        return None
    try:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (ValueError, OverflowError):
        return None
    if result.tzinfo is None or result.utcoffset() is None:
        return None
    try:
        return result.astimezone(timezone.utc)
    except (ValueError, OverflowError):
        return None


def _timestamp(value: object) -> str | None:
    parsed = _parse_time(value)
    return _iso_utc(parsed) if parsed is not None else None


def _valid_hash(value: object) -> bool:
    return (type(value) is str and len(value) == 64
            and all(char in "0123456789abcdef" for char in value))


def _source_hash(source_kind: str, source_id: object) -> str | None:
    if source_kind not in SOURCE_KINDS or type(source_id) not in (str, int):
        return None
    text = str(source_id)
    if not 1 <= len(text) <= 128 or "\x00" in text:
        return None
    return hashlib.sha256((source_kind + ":" + text).encode("utf-8", errors="strict")).hexdigest()


def _status_signature(
    source_kind: str, source_key_hash: str, state_code: str, priority: str,
    freshness: str, evidence_signature: str,
) -> str:
    payload = json.dumps(
        [source_kind, source_key_hash, state_code, priority, freshness, evidence_signature],
        ensure_ascii=True, separators=(",", ":"),
    ).encode("ascii")
    return hashlib.sha256(payload).hexdigest()


def _title(state_code: str) -> str:
    return {
        "scenario.recommended": "有一条符合条件的情境建议",
        "scenario.severe": "严重设备异常相关情境需要查看",
        "scenario.unknown": "情境状态当前无法确认",
        "workflow.awaiting_approval": "工作流等待人工确认",
        "workflow.failed": "工作流有失败记录",
        "workflow.needs_review": "工作流结果需要人工核实",
        "workflow.unknown": "工作流状态当前无法确认",
        "automation.awaiting_confirmation": "自动化请求等待人工确认",
        "automation.failed": "自动化活动有失败记录",
        "automation.unknown": "自动化活动状态当前无法确认",
    }.get(state_code, "本地状态需要手动查看")


def _why(state_code: str, freshness: str) -> str:
    if freshness != "fresh":
        return "当前无法确认，建议手动检查；此摘要不会推断原因或执行操作。"
    return {
        "scenario.recommended": "已启用的本地规则与新鲜证据相符；此建议只会打开原情境卡。",
        "scenario.severe": "本地规则确认设备状态异常且证据仍新鲜；这里只提供查看入口。",
        "workflow.awaiting_approval": "原工作流记录显示等待人工确认；本摘要不会代为批准或继续。",
        "workflow.failed": "原工作流记录为失败；失败原因请在原工作流中心查看，不会自动重试。",
        "workflow.needs_review": "原工作流记录需要人工核实；不会自动重试。",
        "automation.awaiting_confirmation": "原自动化记录等待用户确认；本摘要不会替用户确认。",
        "automation.failed": "原自动化记录为失败；详情请在自动化规则中心查看。",
    }.get(state_code, "只读状态需要在原模块查看；本摘要不会自动操作电脑。")


class CoordinationPreferenceStore:
    """Small versioned JSON allowlist; never stores source IDs or user text."""

    def __init__(self, data_dir: Path):
        self.data_dir = Path(data_dir)
        self.path = self.data_dir / "proactive-coordination.json"
        self._lock = threading.RLock()

    def load(self) -> tuple[CoordinationPreferences, str | None]:
        with self._lock:
            try:
                payload = self._read_bytes()
                if payload is None:
                    return CoordinationPreferences(), None
                return _decode_preferences(payload), None
            except CoordinationConfigError as exc:
                return CoordinationPreferences(), str(exc)

    def set_subscription(
        self, *, workflow_attention: bool | None = None,
        automation_attention: bool | None = None,
    ) -> CoordinationPreferences:
        with self._lock:
            try:
                payload = self._read_bytes()
                current = _decode_preferences(payload) if payload is not None else CoordinationPreferences()
                updated = CoordinationPreferences(
                    workflow_attention=(current.workflow_attention if workflow_attention is None else workflow_attention),
                    automation_attention=(current.automation_attention if automation_attention is None else automation_attention),
                    ledger=current.ledger,
                    truncated_count=current.truncated_count,
                    updated_at_utc=_iso_utc(datetime.now(timezone.utc)),
                )
                if (type(updated.workflow_attention) is not bool
                        or type(updated.automation_attention) is not bool):
                    raise CoordinationConfigError("关注设置类型无效")
                self._write(updated)
                return updated
            except CoordinationConfigError:
                raise
            except OSError as exc:
                raise CoordinationConfigError("关注设置保存失败；原设置保持不变。") from exc

    def reconcile(
        self,
        candidates: list[AttentionCandidate],
        observations: list[tuple[str, str, str]],
        *, now: datetime, paused: bool, do_not_disturb: bool,
        truncated_count: int,
        external_dispositions: Mapping[str, tuple[str, str | None]] | None = None,
    ) -> tuple[CoordinationPreferences, frozenset[str], str | None]:
        with self._lock:
            try:
                payload = self._read_bytes()
                preferences = _decode_preferences(payload) if payload is not None else CoordinationPreferences()
                if paused or do_not_disturb:
                    return preferences, frozenset(), None
                current = {entry.signature: entry for entry in preferences.ledger}
                changed = False
                observed_by_key: dict[tuple[str, str], str] = {}
                for source_kind, source_key_hash, state_code in observations[:MAX_SOURCE_ROWS * 3]:
                    if source_kind in SOURCE_KINDS and _valid_hash(source_key_hash):
                        observed_by_key[(source_kind, source_key_hash)] = state_code
                for signature, old in tuple(current.items()):
                    observed_state = observed_by_key.get((old.source_kind, old.source_key_hash))
                    same_signature_exists = any(
                        item.signature == signature and item.source_key_hash == old.source_key_hash
                        for item in candidates
                    )
                    if observed_state is not None and (
                        observed_state != old.state_code or not same_signature_exists
                    ):
                        current[signature] = LedgerEntry(
                            **{**old.__dict__, "disposition": "resolved", "snooze_until_utc": None,
                               "last_seen_utc": _iso_utc(now)},
                        )
                        changed = True
                newly_seen: set[str] = set()
                external = external_dispositions or {}
                for candidate in candidates:
                    if not _candidate_valid(candidate):
                        continue
                    old = current.get(candidate.signature)
                    if old is None:
                        old = LedgerEntry(
                            candidate.source_kind, candidate.source_key_hash, candidate.signature,
                            candidate.state_code, candidate.priority, candidate.freshness,
                            candidate.evidence_time, _iso_utc(now), _iso_utc(now), "active", None,
                        )
                        current[candidate.signature] = old
                        newly_seen.add(candidate.signature)
                        changed = True
                    external_state = external.get(candidate.signature)
                    if external_state is not None:
                        disposition, until = external_state
                        if disposition in {"ignored", "snoozed", "active"}:
                            expiry = _timestamp(until) if disposition == "snoozed" else None
                            if old.disposition != disposition or old.snooze_until_utc != expiry:
                                current[candidate.signature] = LedgerEntry(
                                    **{**old.__dict__, "disposition": disposition,
                                       "snooze_until_utc": expiry, "last_seen_utc": _iso_utc(now)},
                                )
                                changed = True
                    elif old.disposition == "snoozed":
                        until = _parse_time(old.snooze_until_utc)
                        if until is None or until <= now.astimezone(timezone.utc):
                            current[candidate.signature] = LedgerEntry(
                                **{**old.__dict__, "disposition": "active", "snooze_until_utc": None,
                                   "last_seen_utc": _iso_utc(now)},
                            )
                            newly_seen.add(candidate.signature)
                            changed = True
                ordered = sorted(current.values(), key=lambda item: item.last_seen_utc, reverse=True)
                ordered = ordered[:MAX_LEDGER_ENTRIES]
                persisted_signatures = {entry.signature for entry in ordered}
                newly_seen.intersection_update(persisted_signatures)
                if tuple(ordered) != preferences.ledger or truncated_count != preferences.truncated_count:
                    changed = True
                updated = CoordinationPreferences(
                    preferences.workflow_attention, preferences.automation_attention,
                    tuple(ordered), max(0, min(100_000, int(truncated_count))),
                    _iso_utc(now) if changed else preferences.updated_at_utc,
                )
                if changed:
                    self._write(updated)
                return updated, frozenset(newly_seen), None
            except CoordinationConfigError as exc:
                return CoordinationPreferences(), frozenset(), str(exc)
            except (OSError, sqlite3.Error, TypeError, ValueError, OverflowError):
                return CoordinationPreferences(), frozenset(), "本地摘要状态无法安全保存；未显示新提示。"

    def set_disposition(
        self, signature: str, disposition: str, *, now: datetime,
        snooze_until: datetime | None = None,
    ) -> CoordinationPreferences:
        if not _valid_hash(signature) or disposition not in {"active", "ignored", "snoozed"}:
            raise CoordinationConfigError("提醒状态无效")
        if disposition == "snoozed":
            if snooze_until is None or snooze_until.tzinfo is None:
                raise CoordinationConfigError("稍后提醒需要有效到期时间")
            expiry = snooze_until.astimezone(timezone.utc)
            current = now.astimezone(timezone.utc)
            if not current < expiry <= current + timedelta(days=7):
                raise CoordinationConfigError("稍后提醒最多 7 天")
            expiry_text = _iso_utc(expiry)
        else:
            expiry_text = None
        with self._lock:
            payload = self._read_bytes()
            current_prefs = _decode_preferences(payload) if payload is not None else CoordinationPreferences()
            ledger = list(current_prefs.ledger)
            index = next((i for i, entry in enumerate(ledger) if entry.signature == signature), None)
            if index is None:
                raise CoordinationConfigError("该提醒已变化或不存在；请刷新后重试")
            entry = ledger[index]
            ledger[index] = LedgerEntry(
                **{**entry.__dict__, "disposition": disposition, "snooze_until_utc": expiry_text,
                   "last_seen_utc": _iso_utc(now)},
            )
            updated = CoordinationPreferences(
                current_prefs.workflow_attention, current_prefs.automation_attention,
                tuple(ledger), current_prefs.truncated_count, _iso_utc(now),
            )
            self._write(updated)
            return updated

    def _read_bytes(self) -> bytes | None:
        if not self.path.exists() and not self.path.is_symlink():
            return None
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
        try:
            descriptor = os.open(self.path, flags)
            try:
                info = os.fstat(descriptor)
                if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                    raise CoordinationConfigError("主动协调配置不是独立普通文件；未读取或覆盖。")
                if info.st_size > MAX_PREFERENCES_BYTES:
                    raise CoordinationConfigError("主动协调配置超过容量上限；未读取或覆盖。")
                chunks: list[bytes] = []
                remaining = MAX_PREFERENCES_BYTES + 1
                while remaining > 0:
                    chunk = os.read(descriptor, min(8192, remaining))
                    if not chunk:
                        break
                    chunks.append(chunk)
                    remaining -= len(chunk)
                payload = b"".join(chunks)
                if len(payload) > MAX_PREFERENCES_BYTES:
                    raise CoordinationConfigError("主动协调配置超过容量上限；未读取或覆盖。")
                return payload
            finally:
                os.close(descriptor)
        except FileNotFoundError:
            return None
        except CoordinationConfigError:
            raise
        except OSError as exc:
            raise CoordinationConfigError("主动协调配置无法读取；使用安全默认值且不覆盖。") from exc

    def _write(self, preferences: CoordinationPreferences) -> None:
        payload = _encode_preferences(preferences)
        try:
            self.data_dir.mkdir(parents=True, exist_ok=True)
            directory_info = self.data_dir.lstat()
            if not stat.S_ISDIR(directory_info.st_mode) or stat.S_ISLNK(directory_info.st_mode):
                raise CoordinationConfigError("主动协调数据目录不是普通目录；未保存。")
            if self.path.exists() or self.path.is_symlink():
                info = self.path.lstat()
                if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                    raise CoordinationConfigError("主动协调配置路径不安全；未覆盖。")
            fd, temporary = tempfile.mkstemp(prefix=".proactive-coordination-", suffix=".tmp", dir=self.data_dir)
            try:
                if os.name != "nt":
                    os.fchmod(fd, 0o600)
                with os.fdopen(fd, "wb") as stream:
                    fd = -1
                    stream.write(payload)
                    stream.flush()
                    os.fsync(stream.fileno())
                if _decode_preferences(Path(temporary).read_bytes()) != preferences:
                    raise CoordinationConfigError("主动协调配置回读校验失败；原设置保持不变。")
                if self.path.exists() or self.path.is_symlink():
                    info = self.path.lstat()
                    if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                        raise CoordinationConfigError("主动协调配置路径已变化；未覆盖。")
                os.replace(temporary, self.path)
                temporary = ""
                saved = self._read_bytes()
                if saved is None or _decode_preferences(saved) != preferences:
                    raise CoordinationConfigError("主动协调设置写入后回读校验失败；请重新打开检查。")
                if os.name != "nt":
                    try:
                        dir_fd = os.open(self.data_dir, os.O_RDONLY)
                        try:
                            os.fsync(dir_fd)
                        finally:
                            os.close(dir_fd)
                    except OSError:
                        pass
            finally:
                if fd >= 0:
                    os.close(fd)
                if temporary:
                    try:
                        os.unlink(temporary)
                    except OSError:
                        pass
        except CoordinationConfigError:
            raise
        except OSError as exc:
            raise CoordinationConfigError("主动协调设置保存失败；原文件保持不变。") from exc


def _entry_from_json(raw: object) -> LedgerEntry:
    required = {
        "source_kind", "source_key_hash", "signature", "state_code", "priority", "freshness",
        "evidence_time", "first_seen_utc", "last_seen_utc", "disposition", "snooze_until_utc",
    }
    if type(raw) is not dict or set(raw) != required:
        raise CoordinationConfigError("主动协调历史字段不符合白名单")
    kind, state = raw["source_kind"], raw["state_code"]
    if (type(kind) is not str or type(state) is not str
            or type(raw["priority"]) is not str or type(raw["freshness"]) is not str
            or type(raw["disposition"]) is not str):
        raise CoordinationConfigError("主动协调历史字段类型无效")
    allowed_states = SCENARIO_STATES if kind == "scenario" else WORKFLOW_STATES if kind == "workflow" else AUTOMATION_STATES if kind == "automation" else ()
    if (kind not in SOURCE_KINDS or state not in allowed_states
            or not _valid_hash(raw["source_key_hash"]) or not _valid_hash(raw["signature"])
            or raw["priority"] not in PRIORITIES or raw["freshness"] not in FRESHNESS
            or raw["disposition"] not in DISPOSITIONS):
        raise CoordinationConfigError("主动协调历史包含未知状态或类型")
    evidence = raw["evidence_time"]
    if evidence is not None and _timestamp(evidence) is None:
        raise CoordinationConfigError("主动协调证据时间无效")
    first, last = _timestamp(raw["first_seen_utc"]), _timestamp(raw["last_seen_utc"])
    if first is None or last is None:
        raise CoordinationConfigError("主动协调历史时间无效")
    expiry = raw["snooze_until_utc"]
    if expiry is not None and _timestamp(expiry) is None:
        raise CoordinationConfigError("主动协调稍后提醒时间无效")
    if (raw["disposition"] == "snoozed") != (expiry is not None):
        raise CoordinationConfigError("主动协调稍后提醒状态不一致")
    return LedgerEntry(
        kind, raw["source_key_hash"], raw["signature"], state, raw["priority"], raw["freshness"],
        _timestamp(evidence) if evidence else None, first, last, raw["disposition"], expiry,
    )


def _reject_duplicate_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise CoordinationConfigError("主动协调配置包含重复字段")
        result[key] = value
    return result


def _decode_preferences(payload: bytes) -> CoordinationPreferences:
    if not isinstance(payload, bytes) or len(payload) > MAX_PREFERENCES_BYTES:
        raise CoordinationConfigError("主动协调配置超过容量上限")
    try:
        raw = json.loads(payload.decode("utf-8", errors="strict"), object_pairs_hook=_reject_duplicate_keys)
    except (UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise CoordinationConfigError("主动协调配置不是有效 UTF-8 JSON") from exc
    fields = {"schema_version", "workflow_attention", "automation_attention", "ledger", "truncated_count", "updated_at_utc"}
    if type(raw) is not dict or set(raw) != fields:
        raise CoordinationConfigError("主动协调配置字段不符合白名单")
    if (type(raw["schema_version"]) is not int or raw["schema_version"] != PREFERENCES_VERSION
            or type(raw["workflow_attention"]) is not bool or type(raw["automation_attention"]) is not bool
            or type(raw["ledger"]) is not list or len(raw["ledger"]) > MAX_LEDGER_ENTRIES
            or type(raw["truncated_count"]) is not int or not 0 <= raw["truncated_count"] <= 100_000
            or _timestamp(raw["updated_at_utc"]) is None):
        raise CoordinationConfigError("主动协调配置类型、版本或数量无效")
    ledger = tuple(_entry_from_json(item) for item in raw["ledger"])
    signatures = [entry.signature for entry in ledger]
    if len(signatures) != len(set(signatures)):
        raise CoordinationConfigError("主动协调历史签名重复")
    return CoordinationPreferences(
        raw["workflow_attention"], raw["automation_attention"], ledger,
        raw["truncated_count"], _timestamp(raw["updated_at_utc"]) or "",
    )


def _encode_preferences(preferences: CoordinationPreferences) -> bytes:
    if len(preferences.ledger) > MAX_LEDGER_ENTRIES:
        raise CoordinationConfigError("主动协调历史达到容量上限")
    raw = {
        "schema_version": PREFERENCES_VERSION,
        "workflow_attention": preferences.workflow_attention,
        "automation_attention": preferences.automation_attention,
        "ledger": [entry.__dict__ for entry in preferences.ledger],
        "truncated_count": max(0, min(100_000, int(preferences.truncated_count))),
        "updated_at_utc": _timestamp(preferences.updated_at_utc) or _iso_utc(datetime.now(timezone.utc)),
    }
    payload = (json.dumps(raw, ensure_ascii=True, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")
    if len(payload) > MAX_PREFERENCES_BYTES:
        raise CoordinationConfigError("主动协调配置达到容量上限；原文件保持不变")
    return payload


def _candidate_valid(candidate: AttentionCandidate) -> bool:
    allowed_states = (SCENARIO_STATES if candidate.source_kind == "scenario" else
                      WORKFLOW_STATES if candidate.source_kind == "workflow" else
                      AUTOMATION_STATES if candidate.source_kind == "automation" else ())
    return bool(
        candidate.source_kind in SOURCE_KINDS and candidate.state_code in allowed_states
        and _valid_hash(candidate.source_key_hash) and _valid_hash(candidate.signature)
        and candidate.priority in PRIORITIES and candidate.freshness in FRESHNESS
        and candidate.next_route == ROUTES.get(candidate.source_kind)
        and type(candidate.why) is str and len(candidate.why) <= 240
        and (candidate.evidence_time is None or _timestamp(candidate.evidence_time) is not None)
    )


def _candidate(
    source_kind: str, source_id: object, state_code: str, priority: str,
    freshness: str, evidence_time: object, evidence_signature: str,
) -> AttentionCandidate | None:
    source_key_hash = _source_hash(source_kind, source_id)
    if source_key_hash is None or freshness not in FRESHNESS or priority not in PRIORITIES:
        return None
    allowed_states = (SCENARIO_STATES if source_kind == "scenario" else
                      WORKFLOW_STATES if source_kind == "workflow" else
                      AUTOMATION_STATES if source_kind == "automation" else ())
    if state_code not in allowed_states:
        state_code = {
            "scenario": "scenario.unknown", "workflow": "workflow.unknown", "automation": "automation.unknown",
        }.get(source_kind, "")
    signature = _status_signature(
        source_kind, source_key_hash, state_code, priority, freshness,
        evidence_signature[:128] if type(evidence_signature) is str else "unknown",
    )
    return AttentionCandidate(
        source_kind, source_key_hash, state_code, priority, _timestamp(evidence_time),
        freshness, _why(state_code, freshness), ROUTES[source_kind], signature,
    )


def _status_freshness(value: object, now: datetime) -> tuple[str, str | None]:
    parsed = _parse_time(value)
    if parsed is None:
        return "unknown", None
    age = (now.astimezone(timezone.utc) - parsed).total_seconds()
    if age < -FUTURE_TOLERANCE_SECONDS:
        return "unknown", _iso_utc(parsed)
    if age < 0 or age > MAX_STATUS_AGE_SECONDS:
        return "expired", _iso_utc(parsed)
    return "fresh", _iso_utc(parsed)


class ProactiveCoordinationService:
    """Build a bounded inbox from existing event/evidence services only."""

    def __init__(self, store, workflow_service, automation_service, data_dir: Path,
                 sample_interval_seconds: int = 10) -> None:
        self.store = store
        self.workflow_service = workflow_service
        self.automation_service = automation_service
        self.sample_interval_seconds = max(1, int(sample_interval_seconds))
        self.preferences = CoordinationPreferenceStore(data_dir)
        self._lock = threading.RLock()
        self._routes: dict[str, tuple[str, str, str | None]] = {}
        self._scenario_recommendations: dict[str, Any] = {}
        self._candidate_cache: dict[str, AttentionCandidate] = {}
        self._scenario_advice: ScenarioAdviceService | None = None
        self._scenario_evaluation: ScenarioAdviceEvaluation | None = None
        self._last_snapshot = CoordinationSnapshot()

    def set_subscription(self, source: str, enabled: bool) -> CoordinationPreferences:
        if type(enabled) is not bool or source not in {"workflow", "automation"}:
            raise CoordinationConfigError("关注来源无效")
        if source == "workflow":
            return self.preferences.set_subscription(workflow_attention=enabled)
        return self.preferences.set_subscription(automation_attention=enabled)

    def refresh(
        self, evaluation: ScenarioAdviceEvaluation | None = None, *,
        now: datetime | None = None,
    ) -> CoordinationSnapshot:
        current_time = now or datetime.now(timezone.utc)
        if current_time.tzinfo is None:
            current_time = current_time.replace(tzinfo=timezone.utc)
        current_time = current_time.astimezone(timezone.utc)
        prefs, pref_error = self.preferences.load()
        if pref_error:
            snapshot = CoordinationSnapshot(
                history=_history(prefs.ledger, include_active=True), status="关注配置无效；按关闭状态处理，未读取订阅源。",
                preferences=prefs,
            )
            self._publish(snapshot, {}, {}, {})
            return snapshot
        if (not prefs.workflow_attention and not prefs.automation_attention
                and (evaluation is None or getattr(evaluation, "active_card_count", 0) == 0)):
            paused = do_not_disturb = False
            db_status = ""
            try:
                with self.store._scenario_advice_connection(read_only=True) as connection:
                    settings = self.store._scenario_advice_settings_from(connection)
                    paused = bool(settings["paused"])
                    do_not_disturb = bool(settings["do_not_disturb"])
            except (sqlite3.Error, OSError, TypeError, KeyError):
                db_status = "本地状态读取失败或数据库繁忙；当前控制状态未知。"
            snapshot = CoordinationSnapshot(
                history=_history(prefs.ledger, include_active=paused or do_not_disturb),
                paused=paused, do_not_disturb=do_not_disturb,
                truncated_count=prefs.truncated_count,
                status=db_status or _control_status(paused, do_not_disturb, prefs.truncated_count),
                preferences=prefs,
            )
            self._publish(snapshot, {}, {}, {})
            return snapshot

        candidates: list[AttentionCandidate] = []
        observations: list[tuple[str, str, str]] = []
        routes: dict[str, tuple[str, str, str | None]] = {}
        scenario_recommendations: dict[str, Any] = {}
        external_dispositions: dict[str, tuple[str, str | None]] = {}
        source_saturated = 0
        db_status = ""
        try:
            with self.store._scenario_advice_connection(read_only=True) as connection:
                connection.execute("BEGIN")
                settings = self.store._scenario_advice_settings_from(connection)
                paused = bool(settings["paused"])
                do_not_disturb = bool(settings["do_not_disturb"])
                if not paused and not do_not_disturb:
                    self._collect_scenarios(
                        evaluation, connection, current_time, candidates, observations,
                        routes, scenario_recommendations, external_dispositions,
                    )
                    if prefs.workflow_attention:
                        runs = self.workflow_service.list_runs(
                            limit=MAX_SOURCE_ROWS, connection=connection, summary_only=True,
                        )
                        source_saturated += int(len(runs) >= MAX_SOURCE_ROWS)
                        for run in runs[:MAX_SOURCE_ROWS]:
                            event_time = self.workflow_service.latest_attention_event_time(
                                str(run.get("run_id", "")), connection=connection,
                            )
                            candidate, observation, route_id = self._workflow_candidate(
                                run, event_time, current_time,
                            )
                            if observation is not None:
                                observations.append(observation)
                            if candidate is not None:
                                candidates.append(candidate)
                                routes[candidate.signature] = ("workflow", route_id or "", None)
                    if prefs.automation_attention:
                        activities = self.automation_service.activities(
                            limit=MAX_SOURCE_ROWS, unacknowledged_only=False,
                            connection=connection, summary_only=True,
                        )
                        source_saturated += int(len(activities) >= MAX_SOURCE_ROWS)
                        for activity in activities[:MAX_SOURCE_ROWS]:
                            candidate, observation, route_id = self._automation_candidate(activity, current_time)
                            if observation is not None:
                                observations.append(observation)
                            if candidate is not None:
                                candidates.append(candidate)
                                routes[candidate.signature] = ("automation", route_id or "", None)
        except (sqlite3.Error, OSError, TypeError, ValueError, KeyError, OverflowError):
            db_status = "本地状态读取失败或数据库繁忙；新提示状态未知。"
            settings = {"paused": False, "do_not_disturb": False}

        paused = bool(settings["paused"])
        do_not_disturb = bool(settings["do_not_disturb"])
        if db_status:
            snapshot = CoordinationSnapshot(
                history=_history(prefs.ledger, include_active=paused or do_not_disturb),
                paused=paused, do_not_disturb=do_not_disturb,
                truncated_count=prefs.truncated_count, status=db_status, preferences=prefs,
            )
            self._publish(snapshot, {}, {}, {})
            return snapshot
        candidates = _sort_candidates(candidates)
        candidate_cache = {item.signature: item for item in candidates}
        overflow = max(0, len(candidates) - MAX_CANDIDATES) + source_saturated
        updated, new_signatures, ledger_error = self.preferences.reconcile(
            candidates, observations, now=current_time, paused=paused, do_not_disturb=do_not_disturb,
            truncated_count=overflow, external_dispositions=external_dispositions,
        )
        status = db_status or ledger_error or _control_status(paused, do_not_disturb, overflow)
        if db_status or ledger_error or paused or do_not_disturb:
            active: tuple[AttentionCandidate, ...] = ()
        else:
            active = tuple(
                candidate for candidate in candidates
                if _is_active(updated.ledger, candidate.signature, current_time)
            )[:MAX_CANDIDATES]
        snapshot = CoordinationSnapshot(
            candidates=active,
            history=_history(updated.ledger, include_active=paused or do_not_disturb),
            new_signatures=new_signatures,
            paused=paused, do_not_disturb=do_not_disturb,
            truncated_count=overflow, status=status, preferences=updated,
        )
        self._publish(snapshot, routes, scenario_recommendations, candidate_cache, evaluation)
        return snapshot

    def _collect_scenarios(
        self, evaluation, connection, now, candidates, observations, routes,
        recommendations, external_dispositions,
    ) -> None:
        if (evaluation is None or not getattr(evaluation, "presentation_revalidated", False)
                or not evaluation.controls_are_current()):
            return
        if self._scenario_advice is None:
            self._scenario_advice = ScenarioAdviceService(evaluation._revision_owner)
        ttl = max(15, self.sample_interval_seconds * 3)
        for item in tuple(evaluation.recommendations)[:MAX_SOURCE_ROWS]:
            scenario_id = getattr(item, "scenario_id", None)
            source_key_hash = _source_hash("scenario", scenario_id)
            if source_key_hash is None:
                continue
            try:
                evidence_signature = ScenarioAdviceService.status_signature(item)
            except Exception:
                evidence_signature = "unknown"
            timing = assess_evidence_timing(item, ttl, now=now)
            if not getattr(item, "enabled", False) or not getattr(item, "proactive_enabled", False):
                state_code = "scenario.disabled"
                observations.append(("scenario", source_key_hash, state_code))
                continue
            if item.state == "recommended" and timing.status == "fresh":
                severe = getattr(getattr(item, "evidence", None), "device_state", None) == "severe"
                state_code = "scenario.severe" if severe else "scenario.recommended"
                priority = "important" if severe else "reference"
                freshness = "fresh"
            elif item.state in {"unknown", "unavailable", "attention", "caution", "recommended"}:
                observations.append(("scenario", source_key_hash, "scenario.unknown"))
                continue
            else:
                state_code = "scenario.disabled" if item.state == "disabled" else "scenario.not_matched"
                observations.append(("scenario", source_key_hash, state_code))
                continue
            candidate = _candidate(
                "scenario", scenario_id, state_code, priority, freshness,
                timing.captured_at_utc, evidence_signature,
            )
            observations.append(("scenario", source_key_hash, state_code))
            if candidate is None:
                continue
            if state_code in {"scenario.recommended", "scenario.severe"}:
                suppression = self.store.scenario_advice_suppression_state(
                    str(scenario_id), int(item.version), evidence_signature, connection=connection, now=now,
                )
                if suppression["state"] not in {"active", "ignored", "snoozed"}:
                    continue
                external_dispositions[candidate.signature] = (
                    str(suppression["state"]), suppression.get("snooze_until_utc"),
                )
            candidates.append(candidate)
            routes[candidate.signature] = ("scenario", str(scenario_id), None)
            recommendations[candidate.signature] = item

    def _workflow_candidate(self, run: Mapping[str, Any], event_time: object, now: datetime):
        run_id = run.get("run_id")
        source_key_hash = _source_hash("workflow", run_id)
        if source_key_hash is None:
            return None, None, None
        raw_state = run.get("state")
        allowed_states = {
            "awaiting_approval", "failed", "needs_review", "unknown",
            "queued", "running", "completed", "cancelled", "skipped",
        }
        safe_state = (
            raw_state if type(raw_state) is str and len(raw_state) <= 32 and raw_state in allowed_states
            else "unknown"
        )
        raw_version = run.get("workflow_version")
        safe_version = raw_version if type(raw_version) is int and 1 <= raw_version <= 1_000_000 else 0
        freshness, stamp = _status_freshness(event_time, now)
        if safe_state == "awaiting_approval":
            state_code = "workflow.awaiting_approval"
            priority = "important" if freshness == "fresh" else "reference"
        elif safe_state == "failed":
            state_code, priority = "workflow.failed", "general" if freshness == "fresh" else "reference"
        elif safe_state == "needs_review":
            state_code, priority = "workflow.needs_review", "general" if freshness == "fresh" else "reference"
        elif safe_state == "unknown":
            state_code, priority = "workflow.unknown", "reference"
        elif safe_state in {"queued", "running", "completed", "cancelled", "skipped"}:
            state_code = f"workflow.{safe_state}"
            return None, ("workflow", source_key_hash, state_code), str(run_id)
        else:
            state_code, priority, freshness = "workflow.unknown", "reference", "unknown"
        candidate = _candidate(
            "workflow", run_id, state_code, priority, freshness, stamp,
            f"v{safe_version}:{safe_state}",
        )
        return candidate, ("workflow", source_key_hash, state_code), str(run_id)

    def _automation_candidate(self, activity: Mapping[str, Any], now: datetime):
        activity_id = activity.get("activity_id")
        run_id = activity.get("run_id")
        source_key_hash = _source_hash("automation", activity_id)
        if source_key_hash is None or type(run_id) is not str or len(run_id) > 64:
            return None, None, None
        if activity.get("acknowledged_at_utc") is not None:
            return None, ("automation", source_key_hash, "automation.acknowledged"), str(activity_id)
        activity_type = activity.get("activity_type")
        raw_state = activity.get("run_state")
        safe_activity_type = (
            activity_type if type(activity_type) is str and len(activity_type) <= 40 and activity_type in {
                "notification", "record_event", "diagnostic_summary", "workspace_confirmation",
            } else "unknown"
        )
        safe_state = (
            raw_state if type(raw_state) is str and len(raw_state) <= 32 and raw_state in {
                "awaiting_confirmation", "failed", "unknown", "completed", "cancelled", "skipped",
            } else "unknown"
        )
        freshness, stamp = _status_freshness(activity.get("created_at_utc"), now)
        if safe_activity_type == "workspace_confirmation" and safe_state == "awaiting_confirmation":
            state_code = "automation.awaiting_confirmation"
            priority = "important" if freshness == "fresh" else "reference"
        elif safe_state == "failed":
            state_code, priority = "automation.failed", "general" if freshness == "fresh" else "reference"
        elif safe_state == "unknown":
            state_code, priority, freshness = "automation.unknown", "reference", "unknown"
        elif safe_state in {"completed", "cancelled", "skipped"}:
            state_code = f"automation.{safe_state}"
            return None, ("automation", source_key_hash, state_code), str(activity_id)
        else:
            state_code, priority, freshness = "automation.unknown", "reference", "unknown"
        candidate = _candidate(
            "automation", activity_id, state_code, priority, freshness, stamp,
            f"{safe_activity_type}:{safe_state}",
        )
        return candidate, ("automation", source_key_hash, state_code), str(activity_id)

    def _publish(self, snapshot, routes, recommendations, candidates, evaluation=None) -> None:
        with self._lock:
            self._last_snapshot = snapshot
            self._routes = dict(routes)
            self._scenario_recommendations = dict(recommendations)
            self._candidate_cache = dict(candidates)
            self._scenario_evaluation = evaluation

    def latest(self) -> CoordinationSnapshot:
        with self._lock:
            return self._last_snapshot

    def candidate_for(self, signature: str) -> AttentionCandidate | None:
        with self._lock:
            return self._candidate_cache.get(signature)

    def resolve_route(self, signature: str) -> RouteResolution:
        with self._lock:
            candidate = next((item for item in self._last_snapshot.candidates if item.signature == signature), None)
            binding = self._routes.get(signature)
            scenario = self._scenario_recommendations.get(signature)
        if candidate is None or binding is None:
            return RouteResolution(False, reason="提醒已变化或不可用；请刷新后查看最新状态。")
        route, target_id, _unused = binding
        if route == "scenario":
            with self._lock:
                evaluation = self._scenario_evaluation
                advice = self._scenario_advice
            if (scenario is None or evaluation is None or advice is None
                    or not evaluation.controls_are_current()
                    or not scenario.enabled or not scenario.proactive_enabled):
                return RouteResolution(False, reason="情境设置或目标已变化；请刷新后手动查看。")
            try:
                current = next((item for item in advice.scenarios.recommendations()
                                if item.scenario_id == target_id), None)
                if (current is None or not current.enabled or not current.proactive_enabled
                        or current.version != scenario.version
                        or current.state != "recommended"
                        or ScenarioAdviceService.status_signature(current)
                        != ScenarioAdviceService.status_signature(scenario)
                        or any(item.state != "ready" for item in current.items)
                        or not _evidence_still_fresh(current, self.sample_interval_seconds)):
                    return RouteResolution(False, reason="情境证据已过期或无法确认；请重新检查。")
                evidence_signature = ScenarioAdviceService.status_signature(current)
                with self.store._scenario_advice_connection(read_only=True) as connection:
                    row = connection.execute(
                        "SELECT version, enabled, proactive_enabled FROM scenario_cards WHERE scenario_id = ?",
                        (target_id,),
                    ).fetchone()
                    settings = self.store._scenario_advice_settings_from(connection)
                    if (row is None or int(row["version"]) != int(current.version)
                            or not bool(row["enabled"]) or not bool(row["proactive_enabled"])
                            or bool(settings["paused"]) or bool(settings["do_not_disturb"])):
                        return RouteResolution(False, reason="情境设置或卡片版本已变化；请刷新后查看。")
                    suppression = self.store.scenario_advice_suppression_state(
                        str(target_id), int(current.version), evidence_signature,
                        connection=connection,
                    )
                if suppression.get("state") not in {"active", "ignored", "snoozed"}:
                    return RouteResolution(False, reason="情境提醒状态已变化；请刷新后查看。")
            except (sqlite3.Error, OSError, TypeError, ValueError, KeyError, AttributeError):
                return RouteResolution(False, reason="情境状态无法重新核验；未打开或执行操作。")
            return RouteResolution(True, ROUTES[route], target_id, reason="当前情境已重新读取；只打开原卡片。")
        try:
            with self.store._scenario_advice_connection(read_only=True) as connection:
                if route == "workflow":
                    row = self.workflow_service.attention_run_state(target_id, connection=connection)
                    if row is None:
                        return RouteResolution(False, reason="原工作流运行已不存在；没有执行操作。")
                    latest = self.workflow_service.latest_attention_event_time(target_id, connection=connection)
                    current, _obs, _id = self._workflow_candidate(row, latest, datetime.now(timezone.utc))
                    if current is None or current.signature != signature:
                        return RouteResolution(False, reason="工作流状态已变化或证据已过期；请刷新后查看。")
                    return RouteResolution(True, ROUTES[route], target_id, reason="工作流当前状态已复核；只打开原运行记录。")
                row = self.automation_service.attention_activity(int(target_id), connection=connection)
                if row is None or row.get("acknowledged_at_utc") is not None:
                    return RouteResolution(False, reason="自动化活动已变化或已确认；没有执行操作。")
                current, _obs, _id = self._automation_candidate(row, datetime.now(timezone.utc))
                if current is None or current.signature != signature:
                    return RouteResolution(False, reason="自动化状态已变化或证据已过期；请刷新后查看。")
                return RouteResolution(True, ROUTES[route], str(target_id), str(row.get("run_id")),
                                       "自动化状态已复核；只打开原记录。")
        except (sqlite3.Error, OSError, TypeError, ValueError, KeyError, OverflowError):
            return RouteResolution(False, reason="本地状态无法复核；未打开模块或执行操作。")

    def set_disposition(
        self, signature: str, disposition: str, *, minutes: int = 60,
    ) -> CoordinationSnapshot:
        candidate = self.candidate_for(signature)
        if candidate is None:
            raise CoordinationConfigError("提醒已变化；请刷新后重试")
        current = datetime.now(timezone.utc)
        if disposition == "snoozed":
            if type(minutes) is not int or not 1 <= minutes <= 7 * 24 * 60:
                raise CoordinationConfigError("稍后提醒时长无效")
            until = current + timedelta(minutes=minutes)
        else:
            until = None
        if candidate.source_kind == "scenario":
            with self._lock:
                recommendation = self._scenario_recommendations.get(signature)
                advice = self._scenario_advice
            if recommendation is None or advice is None:
                raise CoordinationConfigError("原情境卡已变化；请刷新后重试")
            if disposition == "ignored":
                advice.ignore(recommendation)
            elif disposition == "snoozed":
                advice.snooze(recommendation, minutes)
            elif disposition == "active":
                advice.restore(recommendation)
            else:
                raise CoordinationConfigError("不支持的提醒操作")
            return self.latest()
        self.preferences.set_disposition(
            signature, disposition, now=current, snooze_until=until,
        )
        return self.latest()


def _evidence_still_fresh(recommendation: Any, sample_interval_seconds: int) -> bool:
    try:
        timing = assess_evidence_timing(recommendation, max(15, int(sample_interval_seconds) * 3))
        return timing.status == "fresh" and recommendation.state == "recommended" and recommendation.enabled
    except Exception:
        return False


def _sort_candidates(candidates: list[AttentionCandidate]) -> list[AttentionCandidate]:
    priority_rank = {"important": 0, "general": 1, "reference": 2}
    freshness_rank = {"fresh": 0, "unknown": 1, "expired": 2}

    def key(item: AttentionCandidate):
        stamp = _parse_time(item.evidence_time)
        epoch = stamp.timestamp() if stamp is not None else float("-inf")
        return (priority_rank[item.priority], freshness_rank[item.freshness], -epoch, item.signature)
    return sorted((item for item in candidates if _candidate_valid(item)), key=key)


def _is_active(ledger: tuple[LedgerEntry, ...], signature: str, now: datetime) -> bool:
    entry = next((item for item in ledger if item.signature == signature), None)
    if entry is None:
        return False
    if entry.disposition == "active":
        return True
    if entry.disposition == "snoozed":
        until = _parse_time(entry.snooze_until_utc)
        return until is None or until <= now.astimezone(timezone.utc)
    return False


def _history(
    ledger: tuple[LedgerEntry, ...], *, include_active: bool = False,
) -> tuple[LedgerEntry, ...]:
    return tuple(sorted(
        (item for item in ledger if include_active or item.disposition != "active"),
        key=lambda item: item.last_seen_utc, reverse=True,
    )[:20])


def _control_status(paused: bool, do_not_disturb: bool, truncated: int) -> str:
    if paused:
        return "主动建议已暂停；收件箱仅显示已记录的历史摘要。"
    if do_not_disturb:
        return "勿扰已开启；没有新增提示，收件箱仅显示已记录的历史摘要。"
    if truncated:
        return f"有来源达到查询上限或候选超出显示容量（计数 {truncated}）；可能还有未纳入事项，可在原模块查看。"
    return "状态来自本地规则与现有服务；没有自动执行。"
