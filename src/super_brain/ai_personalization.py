"""Explicit, volatile personal context and bounded collaboration preferences.

Private notes and skill cards are read only after the user selects them for the
current AI request. Their content is never written by this module to the main
database, preference file, or logs.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import tempfile
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping


MAX_FLASH_NOTE_CONTEXT_BYTES = 2 * 1024
MAX_SELECTED_SKILL_CARDS = 2
MAX_REFERENCE_PAYLOAD_BYTES = 6 * 1024
MAX_PREFERENCE_FILE_BYTES = 16 * 1024
MAX_FEEDBACK_ENTRIES = 100
PREFERENCE_SCHEMA_VERSION = 1
_CARD_ID = re.compile(r"\A[0-9a-f]{32}\Z", re.ASCII)
_NOTE_ID_MAX_CHARS = 128
_VERBOSITY = frozenset({"balanced", "concise", "detailed"})
_OUTCOMES = frozenset({"completed", "rejected"})
_RATINGS = frozenset({"useful", "unsuitable"})


class PersonalizationError(ValueError):
    """Content-free error from the explicit personal-context boundary."""

    def __init__(self, category: str):
        self.category = category
        super().__init__(category)


# Public domain name used by the AICore boundary; keep the short internal alias
# for this module's validation helpers.
PersonalContextError = PersonalizationError


class CollaborationPreferencesError(ValueError):
    """Unsafe or invalid local preference/feedback file."""

    def __init__(self, category: str):
        self.category = category
        super().__init__(category)


@dataclass(frozen=True)
class PersonalContextSelection:
    note_id: str | None = field(default=None, repr=False)
    skill_card_ids: tuple[str, ...] = field(default=(), repr=False)


@dataclass(frozen=True)
class PersonalContextBinding:
    selection: PersonalContextSelection = field(repr=False)
    fingerprint: str = field(repr=False)


@dataclass(frozen=True)
class PersonalContextSnapshot:
    binding: PersonalContextBinding = field(repr=False)
    prompt_payload_json: str = field(repr=False)


@dataclass(frozen=True)
class FlashNoteOption:
    note_id: str = field(repr=False)
    title: str = field(repr=False)
    updated_at_utc: str = field(repr=False)


@dataclass(frozen=True)
class SkillCardOption:
    card_id: str = field(repr=False)
    name: str = field(repr=False)
    kind: str
    description: str = field(repr=False)
    enabled: bool


def _canonical_json(value: object) -> bytes:
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8", errors="strict")


class PersonalContextService:
    """Read selected G3/G4 data through their existing controlled services."""

    def __init__(self, knowledge_service: Any, skill_template_service: Any):
        self.knowledge_service = knowledge_service
        self.skill_template_service = skill_template_service

    def flash_note_options(self) -> tuple[FlashNoteOption, ...]:
        # G3's initialized check is a path check only. A missing private DB is
        # never initialized or created by browsing this selector.
        try:
            if not bool(self.knowledge_service.initialized):
                return ()
            rows = self.knowledge_service.list_notes(limit=500)
            return tuple(FlashNoteOption(
                str(row.note_id), str(row.title), str(row.updated_at_utc),
            ) for row in rows[:500])
        except Exception:
            raise PersonalizationError("notes_unavailable") from None

    def skill_card_options(self) -> tuple[SkillCardOption, ...]:
        try:
            rows = self.skill_template_service.list_cards()
            options: list[SkillCardOption] = []
            for card in rows[:100]:
                enabled = type(card.get("enabled")) is bool and card["enabled"]
                options.append(SkillCardOption(
                    str(card.get("card_id", "")),
                    str(card.get("name", "")),
                    str(card.get("kind", "")),
                    str(card.get("description", "")),
                    enabled,
                ))
            return tuple(options)
        except Exception:
            raise PersonalizationError("skill_cards_unavailable") from None

    @staticmethod
    def _validate_selection(selection: PersonalContextSelection) -> None:
        if not isinstance(selection, PersonalContextSelection):
            raise PersonalizationError("selection_invalid")
        if selection.note_id is not None:
            if (type(selection.note_id) is not str or not selection.note_id
                    or len(selection.note_id) > _NOTE_ID_MAX_CHARS or "\x00" in selection.note_id):
                raise PersonalizationError("selection_invalid")
        if (type(selection.skill_card_ids) is not tuple
                or len(selection.skill_card_ids) > MAX_SELECTED_SKILL_CARDS
                or any(type(item) is not str or _CARD_ID.fullmatch(item) is None
                       for item in selection.skill_card_ids)
                or len(set(selection.skill_card_ids)) != len(selection.skill_card_ids)):
            raise PersonalizationError("selection_invalid")

    def capture(self, selection: PersonalContextSelection) -> PersonalContextSnapshot:
        self._validate_selection(selection)
        if selection.note_id is None and not selection.skill_card_ids:
            raise PersonalizationError("selection_empty")

        note_snapshot: dict[str, str] | None = None
        note_fingerprint: str | None = None
        if selection.note_id is not None:
            try:
                note = self.knowledge_service.get_note(selection.note_id)
            except Exception:
                raise PersonalizationError("note_unavailable") from None
            if note is None:
                raise PersonalizationError("note_missing")
            try:
                body_bytes = note.body.encode("utf-8", errors="strict")
                if len(body_bytes) > MAX_FLASH_NOTE_CONTEXT_BYTES:
                    raise PersonalizationError("note_too_large")
                # Only the selected note's title and body are sent. Tags, source
                # annotations, note IDs, and timestamps remain local.
                note_snapshot = {"title": str(note.title), "body": note.body}
                note_fingerprint = hashlib.sha256(_canonical_json({
                    "note_id": selection.note_id,
                    "title": str(note.title),
                    "tags": list(note.tags),
                    "source_note": str(note.source_note),
                    "created_at_utc": str(note.created_at_utc),
                    "updated_at_utc": str(note.updated_at_utc),
                    "body": note.body,
                })).hexdigest()
            except PersonalizationError:
                raise
            except (AttributeError, TypeError, ValueError, UnicodeError):
                raise PersonalizationError("note_invalid") from None

        card_material: list[dict[str, str]] = []
        card_fingerprints: list[tuple[str, int, str]] = []
        for card_id in selection.skill_card_ids:
            try:
                card = self.skill_template_service.get_card(card_id)
                if card is None:
                    raise PersonalizationError("skill_card_missing")
                if type(card.get("enabled")) is not bool or not card["enabled"]:
                    raise PersonalizationError("skill_card_disabled")
                status = self.skill_template_service.card_status(card)
                if type(status.get("available")) is not bool or not status["available"]:
                    raise PersonalizationError("skill_card_unavailable")
                name = card.get("name")
                description = card.get("description")
                kind = card.get("kind")
                version = card.get("version")
                if (type(name) is not str or not name or len(name) > 100
                        or type(description) is not str or len(description) > 240
                        or kind not in {"workspace", "workflow"}
                        or type(version) is not int or version < 1):
                    raise PersonalizationError("skill_card_invalid")
                card_digest = hashlib.sha256(_canonical_json(card)).hexdigest()
                card_fingerprints.append((card_id, version, card_digest))
                card_material.append({
                    "name": name,
                    "type": "工作空间技能卡" if kind == "workspace" else "工作流技能卡",
                    "description": description,
                    "status": "已启用且当前绑定有效",
                })
            except PersonalizationError:
                raise
            except Exception:
                raise PersonalizationError("skill_card_unavailable") from None

        payload = _canonical_json({
            "flash_note": note_snapshot,
            "skill_cards": card_material,
        })
        if len(payload) > MAX_REFERENCE_PAYLOAD_BYTES:
            raise PersonalizationError("reference_payload_too_large")
        fingerprint = hashlib.sha256(_canonical_json({
            "selection": {
                "note_id": selection.note_id,
                "skill_card_ids": list(selection.skill_card_ids),
            },
            "note_fingerprint": note_fingerprint,
            "card_fingerprints": card_fingerprints,
        })).hexdigest()
        return PersonalContextSnapshot(
            PersonalContextBinding(selection, fingerprint), payload.decode("utf-8"),
        )

    def is_current(self, binding: PersonalContextBinding) -> bool:
        if not isinstance(binding, PersonalContextBinding):
            return False
        try:
            current = self.capture(binding.selection)
            return current.binding.fingerprint == binding.fingerprint
        except Exception:
            return False


@dataclass(frozen=True)
class CollaborationPreferences:
    verbosity: str = "balanced"
    read_only_checks_first: bool = False


@dataclass(frozen=True)
class FeedbackEntry:
    outcome: str
    rating: str
    recorded_at_utc: str


@dataclass(frozen=True)
class CollaborationState:
    preferences: CollaborationPreferences = CollaborationPreferences()
    feedback: tuple[FeedbackEntry, ...] = ()


def _now_utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _reject_duplicate_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate key")
        result[key] = value
    return result


def _is_reparse_or_link(info: os.stat_result) -> bool:
    attrs = getattr(info, "st_file_attributes", 0)
    reparse_point = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
    return bool(stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode)
                or info.st_nlink != 1 or attrs & reparse_point)


class CollaborationPreferencesStore:
    """Versioned, atomic JSON allowlist with explicit-only feedback writes."""

    def __init__(self, data_dir: Path):
        self.data_dir = Path(data_dir)
        self.path = self.data_dir / "ai-collaboration-preferences.json"
        self._lock = threading.RLock()

    def _read_locked(self) -> CollaborationState:
        try:
            info = self.path.lstat()
        except FileNotFoundError:
            return CollaborationState()
        except OSError:
            raise CollaborationPreferencesError("file_unavailable") from None
        if _is_reparse_or_link(info):
            raise CollaborationPreferencesError("unsafe_file")
        if info.st_size > MAX_PREFERENCE_FILE_BYTES:
            raise CollaborationPreferencesError("file_too_large")
        try:
            payload = self.path.read_bytes()
            if len(payload) > MAX_PREFERENCE_FILE_BYTES:
                raise CollaborationPreferencesError("file_too_large")
            root = json.loads(
                payload.decode("utf-8", errors="strict"),
                object_pairs_hook=_reject_duplicate_keys,
            )
            return self._validate_root(root)
        except CollaborationPreferencesError:
            raise
        except (OSError, UnicodeError, ValueError, TypeError, json.JSONDecodeError):
            raise CollaborationPreferencesError("invalid_file") from None

    @staticmethod
    def _validate_root(root: object) -> CollaborationState:
        if (not isinstance(root, dict)
                or set(root) != {"schema_version", "preferences", "feedback"}
                or type(root.get("schema_version")) is not int
                or root["schema_version"] != PREFERENCE_SCHEMA_VERSION):
            raise CollaborationPreferencesError("invalid_file")
        raw_preferences = root["preferences"]
        if (not isinstance(raw_preferences, dict)
                or set(raw_preferences) != {"verbosity", "read_only_checks_first"}
                or raw_preferences.get("verbosity") not in _VERBOSITY
                or type(raw_preferences.get("read_only_checks_first")) is not bool):
            raise CollaborationPreferencesError("invalid_file")
        raw_feedback = root["feedback"]
        if not isinstance(raw_feedback, list) or len(raw_feedback) > MAX_FEEDBACK_ENTRIES:
            raise CollaborationPreferencesError("invalid_file")
        feedback: list[FeedbackEntry] = []
        for row in raw_feedback:
            if (not isinstance(row, dict)
                    or set(row) != {"outcome", "rating", "recorded_at_utc"}
                    or row.get("outcome") not in _OUTCOMES
                    or row.get("rating") not in _RATINGS
                    or type(row.get("recorded_at_utc")) is not str
                    or len(row["recorded_at_utc"]) > 48):
                raise CollaborationPreferencesError("invalid_file")
            try:
                parsed = datetime.fromisoformat(row["recorded_at_utc"].replace("Z", "+00:00"))
                if parsed.tzinfo is None or parsed.utcoffset() is None:
                    raise ValueError("timezone")
            except (ValueError, TypeError, OverflowError):
                raise CollaborationPreferencesError("invalid_file") from None
            feedback.append(FeedbackEntry(
                row["outcome"], row["rating"], row["recorded_at_utc"],
            ))
        return CollaborationState(
            CollaborationPreferences(
                raw_preferences["verbosity"], raw_preferences["read_only_checks_first"],
            ),
            tuple(feedback),
        )

    @staticmethod
    def _encode(state: CollaborationState) -> bytes:
        payload = _canonical_json({
            "schema_version": PREFERENCE_SCHEMA_VERSION,
            "preferences": {
                "verbosity": state.preferences.verbosity,
                "read_only_checks_first": state.preferences.read_only_checks_first,
            },
            "feedback": [
                {"outcome": item.outcome, "rating": item.rating,
                 "recorded_at_utc": item.recorded_at_utc}
                for item in state.feedback
            ],
        })
        if len(payload) > MAX_PREFERENCE_FILE_BYTES:
            raise CollaborationPreferencesError("file_too_large")
        return payload

    def _write_locked(self, state: CollaborationState) -> None:
        payload = self._encode(state)
        temporary: str | None = None
        try:
            self.data_dir.mkdir(parents=True, exist_ok=True)
            try:
                info = self.path.lstat()
            except FileNotFoundError:
                info = None
            if info is not None and _is_reparse_or_link(info):
                raise CollaborationPreferencesError("unsafe_file")
            if info is not None and info.st_size > MAX_PREFERENCE_FILE_BYTES:
                raise CollaborationPreferencesError("file_too_large")
            fd, temporary = tempfile.mkstemp(prefix=".ai-collaboration-", suffix=".tmp", dir=self.data_dir)
            if os.name != "nt":
                os.fchmod(fd, 0o600)
            with os.fdopen(fd, "wb") as stream:
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
            try:
                current = self.path.lstat()
            except FileNotFoundError:
                current = None
            if current is not None and _is_reparse_or_link(current):
                raise CollaborationPreferencesError("unsafe_file")
            os.replace(temporary, self.path)
            temporary = None
            if os.name != "nt":
                try:
                    directory_fd = os.open(self.data_dir, os.O_RDONLY)
                    try:
                        os.fsync(directory_fd)
                    finally:
                        os.close(directory_fd)
                except OSError:
                    pass
            # Read-after-write catches truncation/corruption before returning.
            self._read_locked()
        except CollaborationPreferencesError:
            raise
        except OSError:
            raise CollaborationPreferencesError("write_failed") from None
        finally:
            if temporary is not None:
                try:
                    os.unlink(temporary)
                except OSError:
                    pass

    def load(self) -> CollaborationState:
        with self._lock:
            return self._read_locked()

    def preferences_fingerprint(self) -> str:
        state = self.load()
        return hashlib.sha256(_canonical_json({
            "verbosity": state.preferences.verbosity,
            "read_only_checks_first": state.preferences.read_only_checks_first,
        })).hexdigest()

    def update_preferences(
        self, *, verbosity: str, read_only_checks_first: bool,
    ) -> CollaborationState:
        if (type(verbosity) is not str or verbosity not in _VERBOSITY
                or type(read_only_checks_first) is not bool):
            raise CollaborationPreferencesError("invalid_preferences")
        with self._lock:
            current = self._read_locked()
            updated = CollaborationState(
                CollaborationPreferences(verbosity, read_only_checks_first), current.feedback,
            )
            self._write_locked(updated)
            return updated

    def restore_defaults(self) -> CollaborationState:
        with self._lock:
            current = self._read_locked()
            updated = CollaborationState(CollaborationPreferences(), current.feedback)
            self._write_locked(updated)
            return updated

    def record_feedback(self, *, outcome: str, rating: str) -> CollaborationState:
        if (type(outcome) is not str or outcome not in _OUTCOMES
                or type(rating) is not str or rating not in _RATINGS):
            raise CollaborationPreferencesError("invalid_feedback")
        with self._lock:
            current = self._read_locked()
            if len(current.feedback) >= MAX_FEEDBACK_ENTRIES:
                raise CollaborationPreferencesError("feedback_limit")
            updated = CollaborationState(
                current.preferences,
                (*current.feedback, FeedbackEntry(outcome, rating, _now_utc())),
            )
            self._write_locked(updated)
            return updated

    def clear_feedback(self) -> CollaborationState:
        with self._lock:
            current = self._read_locked()
            updated = CollaborationState(current.preferences, ())
            self._write_locked(updated)
            return updated
