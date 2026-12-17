"""Event-triggered, opt-in scenario advice with privacy-bounded state."""

from __future__ import annotations

import hashlib
import json
import math
import threading
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any

from .diagnostics import DiagnosticCancelled
from .scenarios import MAX_RECOMMENDATIONS, ScenarioRecommendation, ScenarioService

ALLOWED_TRIGGERS = frozenset({
    "app_open", "app_return", "manual_refresh", "device_state_changed", "task_state_changed",
})
MAX_SNOOZE_MINUTES = 7 * 24 * 60


@dataclass(frozen=True)
class ScenarioAdviceEvaluation:
    recommendations: tuple[ScenarioRecommendation, ...]
    newly_presented_ids: tuple[str, ...]
    paused: bool
    do_not_disturb: bool
    active_card_count: int
    evidence_expired: bool
    presentation_revalidated: bool
    _revision_owner: ScenarioService = field(repr=False, compare=False)
    _revision: tuple[int, int] = field(repr=False, compare=False)

    def controls_are_current(self) -> bool:
        return self._revision_owner.advice_state_revision == self._revision


class ScenarioAdviceService:
    """Re-evaluate cards only at an existing, explicit application event."""

    def __init__(self, scenarios: ScenarioService) -> None:
        self.scenarios = scenarios
        self.store = scenarios.store

    def settings(self) -> dict[str, bool]:
        return self.store.scenario_advice_settings()

    def has_enabled_cards(self) -> bool:
        return self.store.scenario_advice_enabled_count() > 0

    def evaluate(
        self,
        trigger: str,
        cancel_event: threading.Event | None = None,
        *,
        manual_view: bool = False,
    ) -> ScenarioAdviceEvaluation:
        if trigger not in ALLOWED_TRIGGERS:
            raise ValueError("情境建议触发来源不属于本地事件白名单")
        revision = self.scenarios.advice_state_revision
        settings = self.settings()
        active_count = self.store.scenario_advice_enabled_count()
        if not manual_view and (settings["paused"] or active_count == 0):
            return self._evaluation((), (), settings, revision, active_count)
        recommendations = self.scenarios.recommendations(cancel_event)
        if cancel_event is not None and cancel_event.is_set():
            raise DiagnosticCancelled("情境建议已取消")
        if settings["paused"]:
            # An explicitly opened panel may still show a read-only snapshot;
            # global pause prevents background state transitions and markers.
            return self._evaluation(
                recommendations, (), settings, revision,
                sum(item.enabled and item.proactive_enabled for item in recommendations),
            )
        entries = [self._entry(item) for item in recommendations[:MAX_RECOMMENDATIONS]]
        surfaced = self.store.record_scenario_advice_evaluation(
            entries, evaluated_at_utc=self.scenarios.now().astimezone(timezone.utc).isoformat(),
        ) if entries else ()
        return self._evaluation(
            recommendations, surfaced, settings, revision,
            sum(item.enabled and item.proactive_enabled for item in recommendations),
        )

    def evaluate_and_revalidate(
        self,
        trigger: str,
        cancel_event: threading.Event | None = None,
        *,
        manual_view: bool = False,
    ) -> ScenarioAdviceEvaluation:
        """Evaluate and then read the latest persisted reminder controls off-UI."""
        result = self.evaluate(trigger, cancel_event, manual_view=manual_view)
        return self.revalidate_presentation(result)

    def revalidate_presentation(
        self, evaluation: ScenarioAdviceEvaluation,
    ) -> ScenarioAdviceEvaluation:
        """Filter a completed result against current controls on a worker thread."""
        if evaluation._revision_owner is not self.scenarios:
            return self._evaluation(
                (), (), {"paused": True, "do_not_disturb": True},
                self.scenarios.advice_state_revision, 0,
            )
        revision = evaluation._revision
        by_id = {item.scenario_id: item for item in evaluation.recommendations}
        entries: list[dict[str, object]] = []
        evidence_expired = False
        for scenario_id in evaluation.newly_presented_ids:
            item = by_id.get(scenario_id)
            if item is None or not item.enabled or item.state != "recommended":
                continue
            if not self._evidence_is_fresh_now(item):
                evidence_expired = True
                continue
            entries.append({
                "scenario_id": item.scenario_id,
                "version": item.version,
                "signature": self.status_signature(item),
            })
        settings, current_ids, active_count = self.store.revalidate_scenario_advice_presentations(entries)
        # The persisted reminder signature only describes the snapshot that was
        # claimed when the candidate was first evaluated. Re-read the canonical
        # recommendation view before presenting it: that view resolves current
        # workspace entries, application / directory grants, and workflow
        # versions using the same logic as navigation. This runs on the caller's
        # worker thread and is bounded by the scenario card / item limits.
        current_recommendations = evaluation.recommendations
        if entries:
            current_recommendations = self.scenarios.recommendations()
        current_by_id = {item.scenario_id: item for item in current_recommendations}
        current_ids_set = set(current_ids)
        still_current: list[str] = []
        for entry in entries:
            scenario_id = str(entry["scenario_id"])
            old = by_id.get(scenario_id)
            current = current_by_id.get(scenario_id)
            if (scenario_id not in current_ids_set or old is None or current is None
                    or not current.enabled or not current.proactive_enabled
                    or current.version != old.version
                    or current.state != "recommended"
                    or current._signature != old._signature):
                continue
            # Check both the candidate evidence and the re-read snapshot. A
            # refreshed but materially changed snapshot must not revive an old
            # presentation edge.
            if not self._evidence_is_fresh_now(current):
                evidence_expired = True
                continue
            still_current.append(scenario_id)
        # A local setting/card mutation concurrent with the DB check invalidates
        # this snapshot. The caller will discard it rather than revive a marker.
        return self._evaluation(
            current_recommendations,
            tuple(still_current) if revision == self.scenarios.advice_state_revision else (),
            settings,
            revision,
            active_count,
            evidence_expired,
            True,
        )

    def _evaluation(
        self, recommendations, newly_presented_ids, settings, revision, active_count,
        evidence_expired: bool = False, presentation_revalidated: bool = False,
    ) -> ScenarioAdviceEvaluation:
        return ScenarioAdviceEvaluation(
            tuple(recommendations), tuple(newly_presented_ids),
            bool(settings["paused"]), bool(settings["do_not_disturb"]),
            max(0, int(active_count)),
            bool(evidence_expired),
            bool(presentation_revalidated),
            self.scenarios, revision,
        )

    def _evidence_is_fresh_now(self, recommendation: ScenarioRecommendation) -> bool:
        evidence = recommendation.evidence
        sample_age = evidence.sample_age_seconds
        if (type(sample_age) not in (int, float)
                or not math.isfinite(sample_age) or sample_age < 0):
            return False
        try:
            captured = datetime.fromisoformat(evidence.captured_at_utc)
            now = self.scenarios.now()
            if captured.tzinfo is None or now.tzinfo is None:
                return False
            elapsed = (now.astimezone(timezone.utc) - captured.astimezone(timezone.utc)).total_seconds()
        except (TypeError, ValueError, OverflowError):
            return False
        current_age = sample_age + elapsed
        return 0 <= current_age <= self.scenarios.max_sample_age_seconds

    def set_card_enabled(self, scenario_id: str, enabled: bool) -> None:
        self.store.set_scenario_proactive_enabled(scenario_id, enabled)
        self.scenarios.invalidate_advice_state()

    def set_global(self, *, paused: bool | None = None,
                   do_not_disturb: bool | None = None) -> dict[str, bool]:
        settings = self.store.set_scenario_advice_settings(
            paused=paused, do_not_disturb=do_not_disturb,
        )
        self.scenarios.invalidate_advice_state()
        return settings

    def clear_state(self) -> None:
        self.store.clear_scenario_advice_state()
        self.scenarios.invalidate_advice_state()

    def ignore(self, recommendation: ScenarioRecommendation) -> None:
        self._suppress(recommendation, mode="ignore")

    def snooze(self, recommendation: ScenarioRecommendation, minutes: int) -> None:
        if type(minutes) is not int or not 1 <= minutes <= MAX_SNOOZE_MINUTES:
            raise ValueError("稍后提醒时长必须为 1 分钟至 7 天")
        until = datetime.now(timezone.utc) + timedelta(minutes=minutes)
        self._suppress(recommendation, mode="snooze", until=until.isoformat(timespec="seconds"))

    def restore(self, recommendation: ScenarioRecommendation) -> None:
        """Undo an existing suppression through the original version/evidence gate."""
        if not recommendation.enabled or not recommendation.proactive_enabled:
            raise ValueError("当前场景卡未启用主动建议；没有撤销旧状态")
        if recommendation.state != "recommended":
            raise ValueError("当前建议已变化；没有撤销旧状态，请重新评估")
        self.store.restore_scenario_advice_suppression(
            recommendation.scenario_id, recommendation.version,
            self.status_signature(recommendation),
        )
        self.scenarios.invalidate_advice_state()

    @staticmethod
    def status_signature(recommendation: ScenarioRecommendation) -> str:
        """Hash only bounded state fields; never include display or user text."""
        include_queue_evidence = "queue_congested" in recommendation.conditions
        payload: dict[str, Any] = {
            "scenario_id": recommendation.scenario_id,
            "version": recommendation.version,
            "state": recommendation.state,
            "conditions": _safe_conditions(recommendation.conditions),
            "evidence": [
                recommendation.evidence.power_state,
                recommendation.evidence.device_state,
                *(
                    [recommendation.evidence.queue_congested,
                     recommendation.evidence.queue_waiting,
                     recommendation.evidence.queue_capacity]
                    if include_queue_evidence else []
                ),
            ],
            "items": [
                [item.item_order, item.target_type, item.target_id, item.state,
                 item.target_version, item.permission_state]
                for item in recommendation.items
            ],
        }
        encoded = json.dumps(payload, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(encoded.encode("utf-8")).hexdigest()

    def _suppress(
        self, recommendation: ScenarioRecommendation, *, mode: str,
        until: str | None = None,
    ) -> None:
        if not recommendation.enabled or recommendation.state != "recommended":
            raise ValueError("当前状态不是有效建议，不能忽略或暂缓")
        self.store.suppress_scenario_advice(
            recommendation.scenario_id, recommendation.version,
            self.status_signature(recommendation), mode=mode,
            snooze_until_utc=until,
        )
        self.scenarios.invalidate_advice_state()

    def _entry(self, recommendation: ScenarioRecommendation) -> dict[str, object]:
        evidence = recommendation.evidence
        fresh = (
            evidence.sample_age_seconds is not None
            and 0 <= evidence.sample_age_seconds <= self.scenarios.max_sample_age_seconds
            and evidence.device_state in {"normal", "severe"}
        )
        if "power_state" in recommendation.conditions:
            fresh = fresh and evidence.power_state in {"plugged_in", "unplugged"}
        if "queue_congested" in recommendation.conditions:
            fresh = fresh and evidence.queue_congested is not None
        eligible = (
            recommendation.enabled and recommendation.state == "recommended"
            and fresh and bool(recommendation.items)
            and all(item.state == "ready" for item in recommendation.items)
        )
        return {
            "scenario_id": recommendation.scenario_id,
            "version": recommendation.version,
            "state": recommendation.state,
            "signature": self.status_signature(recommendation),
            "eligible": eligible,
        }


def _safe_conditions(conditions: object) -> dict[str, str | bool]:
    if not isinstance(conditions, dict):
        return {}
    result: dict[str, str | bool] = {}
    for key, value in conditions.items():
        if (key in {"power_state", "device_state"} and isinstance(value, str)
                and value in {"plugged_in", "unplugged", "normal", "severe"}):
            result[key] = value
        elif key in {"queue_congested", "targets_configured"} and type(value) is bool:
            result[key] = value
    return result
