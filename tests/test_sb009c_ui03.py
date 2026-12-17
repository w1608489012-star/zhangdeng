from __future__ import annotations

import ast
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from super_brain.app import SuperBrainApp
from super_brain.scenario_explanation import assess_evidence_timing, explain_recommendation
from super_brain.scenarios import ScenarioEvidence, ScenarioItemRecommendation, ScenarioRecommendation
from super_brain.scenarios_gui import ScenarioCenterWindow


NOW = datetime(2026, 10, 24, 12, 0, 0, tzinfo=timezone.utc)
ROOT = Path(__file__).parents[1]
_DEFAULT = object()


def _recommendation(
    *, state: str = "recommended", enabled: bool = True,
    captured: str | None | object = _DEFAULT, sample: str | None | object = _DEFAULT,
    age: float | None = 0.0, conditions=None, item_state: str = "ready",
) -> ScenarioRecommendation:
    if captured is _DEFAULT:
        captured = NOW.isoformat(timespec="seconds")
    if sample is _DEFAULT:
        sample = captured
    item = ScenarioItemRecommendation(
        0, "workspace", "workspace-id", r"C:\Private\workspace-name",
        item_state, "runtime-only private target", 1, "workspace", "运行时复核",
    )
    evidence = ScenarioEvidence(
        captured, sample, age, "plugged_in", "normal", "设备样本可用",
        False, 0, 8,
    )
    return ScenarioRecommendation(
        "scenario-id", "本地场景", "描述", 3, enabled, state,
        ("只读条件全部匹配", "队列状态未拥堵"), evidence, (item,),
        conditions or {"power_state": "plugged_in", "device_state": "normal"},
        ("stable-signature",), False,
    )


def test_explanation_groups_real_rule_reasons_and_never_infers_private_target_details():
    recommendation = _recommendation()
    rendered = explain_recommendation(recommendation, 30, now=NOW).render()

    assert "一、结论" in rendered
    assert "二、为什么" in rendered
    assert "三、证据与时效" in rendered
    assert "四、限制" in rendered
    assert "五、安全下一步" in rendered
    assert "符合：" in rendered and "供电状态：要求 已接电；记录值 已接电" in rendered
    assert "规则引擎记录的原因（对应本次快照）" in rendered
    assert "只读条件全部匹配" in rendered
    assert "C:\\Private\\workspace-name" not in rendered
    assert "runtime-only private target" not in rendered
    assert "机器学习预测" in rendered
    assert "不会代替底层逐次授权" in rendered
    assert "置信度" not in rendered and "AI" not in rendered


@pytest.mark.parametrize(
    ("state", "enabled", "expected"),
    [
        ("recommended", True, "当前规则条件符合（只读建议）"),
        ("attention", True, "需要注意"),
        ("caution", True, "谨慎查看"),
        ("not_matched", True, "条件未匹配"),
        ("unknown", True, "状态未知"),
        ("unavailable", True, "不可用"),
        ("disabled", False, "场景卡已停用"),
    ],
)
def test_explanation_preserves_each_existing_rule_state(state, enabled, expected):
    rec = _recommendation(state=state, enabled=enabled)
    assert explain_recommendation(rec, 30, now=NOW).conclusion == expected


def test_explanation_distinguishes_unmatched_and_unknown_conditions():
    rec = _recommendation(conditions={"power_state": "unplugged", "device_state": "normal"})
    rec = ScenarioRecommendation(
        rec.scenario_id, rec.name, rec.description, rec.version, rec.enabled,
        "not_matched", rec.reasons, rec.evidence, rec.items, rec.conditions,
        rec._signature, rec.proactive_enabled,
    )
    rendered = explain_recommendation(rec, 30, now=NOW).render()
    assert "未匹配：" in rendered and "要求 未接电；记录值 已接电" in rendered

    unknown_evidence = ScenarioEvidence(
        rec.evidence.captured_at_utc, rec.evidence.sample_time_utc,
        rec.evidence.sample_age_seconds, "unknown", "unknown", "sample unavailable",
        None, None, None,
    )
    unknown = ScenarioRecommendation(
        rec.scenario_id, rec.name, rec.description, rec.version, rec.enabled,
        "unknown", rec.reasons, unknown_evidence, rec.items, rec.conditions,
        rec._signature, rec.proactive_enabled,
    )
    unknown_rendered = explain_recommendation(unknown, 30, now=NOW).render()
    assert "未知 / 无法验证：" in unknown_rendered
    assert "不能据此判断为正常" in unknown_rendered


def test_malformed_condition_values_and_unknown_fields_are_never_guessed():
    rec = _recommendation(conditions={"queue_congested": True, "unexpected_private_field": "secret"})
    corrupt_evidence = ScenarioEvidence(
        rec.evidence.captured_at_utc, rec.evidence.sample_time_utc,
        rec.evidence.sample_age_seconds, "plugged_in", "normal", "设备样本可用",
        "yes", 1, 8,
    )
    corrupt = ScenarioRecommendation(
        rec.scenario_id, rec.name, rec.description, rec.version, rec.enabled,
        rec.state, rec.reasons, corrupt_evidence, rec.items, rec.conditions,
        rec._signature, rec.proactive_enabled,
    )
    rendered = explain_recommendation(corrupt, 30, now=NOW).render()
    assert "未知 / 数据不可用" in rendered
    assert "存在无法识别的条件字段" in rendered
    assert "secret" not in rendered
    assert "任务队列：要求 拥堵；记录值 未知 / 数据不可用" in rendered
    assert "任务队列：要求 拥堵；记录值 拥堵" not in rendered


def test_explanation_output_and_condition_reason_expansion_remain_bounded():
    rec = _recommendation()
    large = ScenarioRecommendation(
        rec.scenario_id, rec.name, rec.description, rec.version, rec.enabled,
        rec.state, tuple("R" * 20_000 for _ in range(200)), rec.evidence,
        tuple(rec.items * 100), {f"private-field-{i}": "private-value" for i in range(500)},
        rec._signature, rec.proactive_enabled,
    )
    rendered = explain_recommendation(large, 30, now=NOW).render()
    assert len(rendered) <= 12_000
    assert "private-value" not in rendered
    assert "条件数量超过解释上限" in rendered


def test_evidence_age_is_recomputed_and_ttl_boundary_is_inclusive():
    rec = _recommendation()
    at_limit = NOW + timedelta(seconds=30)
    fresh = assess_evidence_timing(rec, 30, now=at_limit)
    assert fresh.status == "fresh" and fresh.age_seconds == 30
    expired = assess_evidence_timing(rec, 30, now=at_limit + timedelta(microseconds=1))
    assert expired.status == "expired"
    assert explain_recommendation(rec, 30, now=at_limit + timedelta(seconds=1)).conclusion == "上次判断已过期；当前状态未知"


@pytest.mark.parametrize(
    ("captured", "sample", "age"),
    [
        (None, None, None),
        ("bad-time", NOW.isoformat(), 0.0),
        (NOW.replace(tzinfo=None).isoformat(), NOW.isoformat(), 0.0),
        ((NOW + timedelta(seconds=1)).isoformat(), NOW.isoformat(), 0.0),
        (NOW.isoformat(), (NOW + timedelta(seconds=1)).isoformat(), 0.0),
        (NOW.isoformat(), NOW.isoformat(), -1.0),
        (NOW.isoformat(), NOW.isoformat(), float("nan")),
        (NOW.isoformat(), NOW.isoformat(), 10**400),
        (NOW.isoformat(), NOW.isoformat(), 10.0),  # inconsistent age / timestamps
    ],
)
def test_missing_malformed_future_or_inconsistent_evidence_degrades_to_unknown(captured, sample, age):
    rec = _recommendation(captured=captured, sample=sample, age=age)
    timing = assess_evidence_timing(rec, 30, now=NOW)
    assert timing.status == "unknown"
    explanation = explain_recommendation(rec, 30, now=NOW)
    assert explanation.conclusion.startswith("当前状态未知")
    assert "刷新建议" in explanation.render()


def test_expired_home_snapshot_is_not_rendered_as_a_current_recommendation():
    render_now = datetime.now(timezone.utc)
    rec = _recommendation(
        captured=render_now.isoformat(timespec="seconds"),
        sample=render_now.isoformat(timespec="seconds"), age=0.0,
    )
    evaluation = SimpleNamespace(
        presentation_revalidated=True,
        controls_are_current=lambda: True,
        paused=False,
        do_not_disturb=False,
        newly_presented_ids=(rec.scenario_id,),
        recommendations=(rec,),
        evidence_expired=False,
        active_card_count=1,
    )

    class Var:
        value = ""

        def set(self, value):
            self.value = value

    ui = object.__new__(SuperBrainApp)
    ui._closing = False
    ui.config = SimpleNamespace(sample_interval_seconds=10)
    ui.scenario_advice_var = Var()
    SuperBrainApp._render_scenario_advice_evaluation(ui, evaluation)
    assert ui.scenario_advice_var.value == "有 1 条新情境建议（只读）"

    past = render_now - timedelta(seconds=60)
    old_rec = replace(
        _recommendation(captured=past.isoformat(), sample=past.isoformat(), age=0.0),
        proactive_enabled=True,
    )
    evaluation.recommendations = (old_rec,)
    evaluation.newly_presented_ids = (old_rec.scenario_id,)
    SuperBrainApp._render_scenario_advice_evaluation(ui, evaluation)
    assert "已过期" in ui.scenario_advice_var.value
    assert "新情境建议" not in ui.scenario_advice_var.value

    evaluation.newly_presented_ids = ()
    SuperBrainApp._render_scenario_advice_evaluation(ui, evaluation)
    assert "已过期" in ui.scenario_advice_var.value
    assert "当前无新的状态变化" not in ui.scenario_advice_var.value


def test_stale_scenario_route_is_refused_before_a_worker_or_route_is_started():
    old = NOW - timedelta(seconds=90)
    rec = _recommendation(captured=old.isoformat(), sample=old.isoformat(), age=0.0)

    class Items:
        def selection(self):
            return ("scenario-id:0",)

    class Var:
        value = ""

        def set(self, value):
            self.value = value

    class Executor:
        called = False

        def submit(self, *_args, **_kwargs):
            self.called = True
            raise AssertionError("stale request must not reach worker")

    view = object.__new__(ScenarioCenterWindow)
    view._closed = False
    view._routing = False
    view._route_future = None
    view._item_by_iid = {"scenario-id:0": (rec, 0)}
    view.items = Items()
    view.selected_recommendation = lambda: rec
    view.service = SimpleNamespace(max_sample_age_seconds=30)
    view.executor = Executor()
    view.status_var = Var()
    view._render_selected = lambda: None

    view._route_selected("open")

    assert view.executor.called is False
    assert "过期或未知" in view.status_var.value


def test_scenario_prepare_opens_workflow_review_without_starting_a_run():
    calls = []
    ui = object.__new__(SuperBrainApp)
    ui.open_workflow_center = lambda **kwargs: calls.append(kwargs)
    SuperBrainApp._prepare_scenario_target(ui, "workflow", "workflow-id")
    assert calls == [{"select_workflow_id": "workflow-id"}]
    assert all("start_selected_workflow" not in call for call in calls)


def test_unknown_scenario_state_does_not_submit_a_route_task():
    rec = _recommendation(state="unknown")
    class Items:
        def selection(self):
            return ("scenario-id:0",)
    class Var:
        value = ""
        def set(self, value):
            self.value = value
    class Executor:
        called = False
        def submit(self, *_args, **_kwargs):
            self.called = True
            raise AssertionError("unknown state must not be routed")

    view = object.__new__(ScenarioCenterWindow)
    view._closed = False
    view._routing = False
    view._route_future = None
    view._item_by_iid = {"scenario-id:0": (rec, 0)}
    view.items = Items()
    view.selected_recommendation = lambda: rec
    view.service = SimpleNamespace(max_sample_age_seconds=30)
    view.executor = Executor()
    view.status_var = Var()
    view._render_selected = lambda: None

    view._route_selected("open")

    assert view.executor.called is False
    assert "未知" in view.status_var.value


def test_home_contains_a_direct_view_why_route_and_quick_panel_has_bounded_scroll_access():
    app_source = (ROOT / "src/super_brain/app.py").read_text(encoding="utf-8")
    quick_source = (ROOT / "src/super_brain/quick_control_gui.py").read_text(encoding="utf-8")
    assert 'text="情境建议", style="SB.Home.Link.TButton"' in app_source
    assert "command=self.open_scenario_center" in app_source
    assert "tk.Canvas(shortcut_view" in quick_source
    assert "ttk.Scrollbar(" in quick_source
    assert 'button.bind("<FocusIn>", self._reveal_focused_shortcut' in quick_source
    assert "self.shortcut_canvas.yview_moveto" in quick_source
    assert "self.shortcut_canvas.yview_scroll" in quick_source
    assert "bind_all(" not in quick_source
    ast.parse(quick_source)
    ast.parse(app_source)

