"""On-demand scenario cards: bounded recommendations and navigation only."""

from __future__ import annotations

import threading
import tkinter as tk
from concurrent.futures import Future
from tkinter import messagebox, ttk
from .ui_copy import safe_error_message
from typing import Callable

from .scenarios import (
    MAX_DESCRIPTION_CHARS,
    MAX_NAME_CHARS,
    MAX_RECOMMENDATIONS,
    ScenarioRecommendation,
    ScenarioService,
)
from .scenario_advice import ScenarioAdviceEvaluation, ScenarioAdviceService
from .ui_preferences import create_scrolled_treeview
from .scenario_explanation import assess_evidence_timing, explain_recommendation

_STATE_LABELS = {
    "recommended": "符合条件",
    "not_matched": "条件未匹配",
    "unknown": "状态未知",
    "unavailable": "不可用",
    "attention": "需要注意",
    "caution": "谨慎查看",
    "disabled": "已停用",
    "ready": "可导航",
}


def _advice_control_message(settings: dict[str, bool]) -> str:
    if settings.get("paused"):
        return "情境建议已暂停；旧提示已清除。"
    if settings.get("do_not_disturb"):
        return "勿扰已开启；旧提示已清除。"
    return "情境提醒设置已更新；旧提示已清除。"


class ScenarioCenterWindow:
    """A modeless Tk window whose async jobs are cancellable and bounded."""

    def __init__(
        self,
        parent: tk.Misc,
        service: ScenarioService,
        executor,
        on_open: Callable[[str, str], None],
        *,
        on_prepare_target: Callable[[str, str], None] | None = None,
        on_close: Callable[[], None] | None = None,
        advice_service: ScenarioAdviceService | None = None,
        on_evaluation: Callable[[ScenarioAdviceEvaluation], None] | None = None,
        on_advice_controls_changed: Callable[[str], None] | None = None,
    ) -> None:
        self.service = service
        self.advice_service = advice_service or ScenarioAdviceService(service)
        self.executor = executor
        self.on_open = on_open
        self.on_prepare_target = on_prepare_target
        self.on_close = on_close
        self.on_evaluation = on_evaluation
        self.on_advice_controls_changed = on_advice_controls_changed
        self.window = tk.Toplevel(parent)
        self.window.title("掌灯 · 情境建议与场景卡")
        self.window.geometry("900x650")
        self.window.minsize(760, 520)
        self.window.transient(parent)
        self.window.protocol("WM_DELETE_WINDOW", self.close)
        self._closed = False
        self._routing = False
        self._refresh_event = threading.Event()
        self._route_event = threading.Event()
        self._route_action = "open"
        self._refresh_future: Future | None = None
        self._route_future: Future | None = None
        self._poll_id: str | None = None
        self._recommendations: tuple[ScenarioRecommendation, ...] = ()
        self._by_id: dict[str, ScenarioRecommendation] = {}
        self._item_by_iid: dict[str, tuple[ScenarioRecommendation, int]] = {}
        self._new_candidate_ids: set[str] = set()
        self._pending_card_id: str | None = None
        self._build()
        self._set_detail("正在读取本地场景状态；没有场景卡时会显示明确提示。")
        self.refresh()

    def _build(self) -> None:
        outer = ttk.Frame(self.window, padding=12, style="SB.TFrame")
        outer.pack(fill="both", expand=True)
        ttk.Label(outer, text="情境建议与场景卡", style="SB.PageTitle.TLabel").pack(anchor="w")
        ttk.Label(
            outer,
            text=("建议只在本应用既有事件发生时评估；主动提示默认关闭。"
                  "状态未知不视为符合条件；选择入口只打开原有模块，不会启动应用、工作空间或工作流。"),
            wraplength=850, style="SB.Subtitle.TLabel",
        ).pack(anchor="w", pady=(4, 10))

        advice_settings = ttk.LabelFrame(
            outer, text="主动建议控制", padding=(8, 4), style="SB.Card.TLabelframe",
        )
        advice_settings.pack(fill="x", pady=(0, 8))
        self.pause_all_var = tk.BooleanVar(value=False)
        self.do_not_disturb_var = tk.BooleanVar(value=False)
        self.pause_all_button = ttk.Checkbutton(
            advice_settings, text="暂停全部情境建议", variable=self.pause_all_var,
            command=self._toggle_pause_all, state="disabled",
        )
        self.pause_all_button.pack(side="left")
        self.do_not_disturb_button = ttk.Checkbutton(
            advice_settings, text="勿扰（不显示主动标记）", variable=self.do_not_disturb_var,
            command=self._toggle_do_not_disturb, state="disabled",
        )
        self.do_not_disturb_button.pack(side="left", padx=(12, 0))
        ttk.Button(
            advice_settings, text="清除提示状态…", command=self.clear_advice_state,
        ).pack(side="right")

        body = ttk.Panedwindow(outer, orient="horizontal", style="SB.Paned.TPanedwindow")
        body.pack(fill="both", expand=True)
        left = ttk.Frame(body, padding=(0, 0, 8, 0), style="SB.TFrame")
        right = ttk.Frame(body, padding=(8, 0, 0, 0), style="SB.TFrame")
        body.add(left, weight=1)
        body.add(right, weight=2)
        self.card_list, self.card_list_vscroll, self.card_list_hscroll = create_scrolled_treeview(
            left, columns=("state", "enabled"), show="tree headings", selectmode="browse",
            horizontal=True,
        )
        self.card_list.heading("#0", text="场景卡")
        self.card_list.heading("state", text="建议状态")
        self.card_list.heading("enabled", text="配置")
        self.card_list.column("#0", width=200, anchor="w")
        self.card_list.column("state", width=105, anchor="w")
        self.card_list.column("enabled", width=70, anchor="w")
        self.card_list.bind("<<TreeviewSelect>>", self._render_selected)
        self.card_advice_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            left, text="对此卡启用主动建议（默认关闭）", variable=self.card_advice_var,
            command=self._toggle_card_advice,
        ).pack(anchor="w", pady=(6, 0))

        detail_frame = ttk.Frame(right, style="SB.CardInner.TFrame")
        detail_frame.pack(fill="both", expand=True)
        self.detail = tk.Text(detail_frame, wrap="word", state="disabled", height=14)
        detail_scroll = ttk.Scrollbar(detail_frame, orient="vertical", command=self.detail.yview)
        self.detail.configure(yscrollcommand=detail_scroll.set)
        self.detail.pack(side="left", fill="both", expand=True)
        detail_scroll.pack(side="right", fill="y")
        ttk.Label(right, text="卡片入口（双击或选中后点击“打开原模块”）").pack(anchor="w", pady=(8, 3))
        self.items, self.items_vscroll, self.items_hscroll = create_scrolled_treeview(
            right, columns=("target", "state", "permission"), show="headings", height=7,
            selectmode="browse",
        )
        for key, title, width in (
            ("target", "入口", 260), ("state", "当前状态", 110), ("permission", "权限说明", 180),
        ):
            self.items.heading(key, text=title)
            self.items.column(key, width=width, anchor="w", stretch=key == "target")
        self.items.bind("<Double-1>", lambda _event: self.open_selected())
        self.items.bind("<<TreeviewSelect>>", lambda _event: self._render_prepare_button())

        self.status_var = tk.StringVar(value="正在读取本地状态…")
        ttk.Label(
            outer, textvariable=self.status_var, wraplength=850, style="SB.Subtitle.TLabel",
        ).pack(anchor="w", pady=(8, 3))
        advice_actions = ttk.Frame(outer, style="SB.TFrame")
        advice_actions.pack(fill="x", pady=(4, 0))
        self.ignore_button = ttk.Button(
            advice_actions, text="忽略当前状态", command=self.ignore_current, state="disabled",
        )
        self.ignore_button.pack(side="left")
        self.snooze_button = ttk.Button(
            advice_actions, text="稍后提醒…", command=self.snooze_current, state="disabled",
        )
        self.snooze_button.pack(side="left", padx=(6, 0))
        controls = ttk.Frame(outer, style="SB.TFrame")
        controls.pack(fill="x", pady=(7, 0))
        self.refresh_button = ttk.Button(controls, text="刷新建议", command=self.refresh)
        self.refresh_button.pack(side="left")
        ttk.Button(controls, text="新建场景卡…", command=self.create_card).pack(side="left", padx=(6, 0))
        self.edit_button = ttk.Button(controls, text="编辑…", command=self.edit_card, state="disabled")
        self.edit_button.pack(side="left", padx=(6, 0))
        self.toggle_button = ttk.Button(controls, text="启用 / 停用", command=self.toggle_card, state="disabled")
        self.toggle_button.pack(side="left", padx=(6, 0))
        self.delete_button = ttk.Button(controls, text="删除…", command=self.delete_card, state="disabled")
        self.delete_button.pack(side="left", padx=(6, 0))
        self.open_button = ttk.Button(controls, text="打开原模块", command=self.open_selected, state="disabled")
        self.open_button.pack(side="left", padx=(6, 0))
        self.prepare_button = ttk.Button(
            controls, text="准备 / 预览", command=self.prepare_selected, state="disabled",
            style="SB.Primary.TButton",
        )
        self.prepare_button.pack(side="left", padx=(6, 0))
        ttk.Button(controls, text="关闭", command=self.close).pack(side="right")

    def refresh(self) -> None:
        if self._closed or (self._refresh_future and not self._refresh_future.done()):
            return
        self._refresh_event = threading.Event()
        self.refresh_button.configure(state="disabled")
        self.pause_all_button.configure(state="disabled")
        self.do_not_disturb_button.configure(state="disabled")
        self.status_var.set("正在按需检查设备、任务队列和已登记目标；界面保持可操作。")
        try:
            self._refresh_future = self.executor.submit(
                self.advice_service.evaluate_and_revalidate, "manual_refresh", self._refresh_event,
                manual_view=True,
            )
        except RuntimeError:
            self._refresh_future = None
            self.refresh_button.configure(state="normal")
            self.status_var.set("当前无法读取设备状态；没有执行操作。请重新打开掌灯后再试。")
            return
        self._schedule_poll()

    def _schedule_poll(self) -> None:
        if not self._closed and self._poll_id is None:
            try:
                self._poll_id = self.window.after(100, self._poll)
            except tk.TclError:
                self._poll_id = None

    def _poll(self) -> None:
        self._poll_id = None
        if self._closed:
            return
        if self._refresh_future is not None and self._refresh_future.done():
            future, self._refresh_future = self._refresh_future, None
            self.refresh_button.configure(state="normal")
            try:
                evaluation = future.result()
                if not evaluation.controls_are_current():
                    self.status_var.set("提醒设置或场景卡已变更；旧结果已丢弃，正在重新检查。")
                    self.refresh()
                else:
                    self.pause_all_var.set(evaluation.paused)
                    self.do_not_disturb_var.set(evaluation.do_not_disturb)
                    self.pause_all_button.configure(state="normal")
                    self.do_not_disturb_button.configure(state="normal")
                    self._set_recommendations(
                        evaluation.recommendations, evaluation.newly_presented_ids,
                    )
                    if self.on_evaluation is not None:
                        self.on_evaluation(evaluation)
            except Exception:
                self.status_var.set("读取失败或状态不可用；未执行任何操作。可稍后重试。")
                self._recommendations = ()
                self._by_id.clear()
                self._render_cards()
        if self._route_future is not None and self._route_future.done():
            future, self._route_future = self._route_future, None
            self._routing = False
            self.open_button.configure(state="normal")
            self.prepare_button.configure(state="normal" if self._prepare_selection_is_current() else "disabled")
            try:
                check = future.result()
            except Exception:
                self._route_action = "open"
                self.status_var.set("入口复核失败；没有打开模块或创建任务。请刷新后重试。")
            else:
                if check.allowed and check.target_type and check.target_id:
                    callback = self.on_prepare_target if self._route_action == "prepare" else self.on_open
                    self._route_action = "open"
                    if callback is None:
                        self.status_var.set("没有配置安全预览入口；未执行任何操作。")
                    else:
                        callback(check.target_type, check.target_id)
                        self.close()
                else:
                    self._route_action = "open"
                    self.status_var.set(check.reason)
                    self.refresh()
        if self._refresh_future is not None or self._route_future is not None:
            self._schedule_poll()

    def _set_recommendations(
        self, recommendations: tuple[ScenarioRecommendation, ...],
        newly_presented_ids: tuple[str, ...] = (),
    ) -> None:
        self._recommendations = tuple(recommendations[:MAX_RECOMMENDATIONS])
        self._new_candidate_ids = set(newly_presented_ids)
        self._by_id = {item.scenario_id: item for item in self._recommendations}
        self._render_cards()
        pending, self._pending_card_id = self._pending_card_id, None
        if pending in self._by_id:
            self.card_list.selection_set(pending)
            self._render_selected()
        suffix = f"本次有 {len(newly_presented_ids)} 条新建议。" if newly_presented_ids else ""
        self.status_var.set(suffix + "状态为本次只读快照；未知不视为符合条件。入口执行时还会重新核验。")

    def select_card(self, scenario_id: str) -> bool:
        """Focus one existing card after the normal read-only refresh."""
        if not isinstance(scenario_id, str) or len(scenario_id) != 32 or self._closed:
            return False
        if scenario_id in self._by_id:
            self.card_list.selection_clear(0, tk.END)
            self.card_list.selection_set(scenario_id)
            self.card_list.activate(scenario_id)
            self._render_selected()
            return True
        self._pending_card_id = scenario_id
        if self._refresh_future is None:
            self.refresh()
        return True

    def _render_cards(self) -> None:
        selected = self.selected_recommendation()
        self.card_list.delete(*self.card_list.get_children())
        for recommendation in self._recommendations:
            timing = self._evidence_timing(recommendation)
            if timing.status == "expired":
                state_label = "证据已过期"
            elif timing.status == "unknown":
                state_label = "证据未知"
            elif recommendation.scenario_id in self._new_candidate_ids:
                state_label = "本次符合"
            else:
                state_label = _STATE_LABELS.get(recommendation.state, "未知")
            self.card_list.insert(
                "", "end", iid=recommendation.scenario_id,
                text=recommendation.name,
                values=(state_label, "启用" if recommendation.enabled else "停用"),
            )
        if selected and selected.scenario_id in self._by_id:
            self.card_list.selection_set(selected.scenario_id)
        elif self._recommendations:
            self.card_list.selection_set(self._recommendations[0].scenario_id)
        self._render_selected()

    def selected_recommendation(self) -> ScenarioRecommendation | None:
        selection = self.card_list.selection()
        return self._by_id.get(selection[0]) if selection else None

    def _render_selected(self, _event: object = None) -> None:
        recommendation = self.selected_recommendation()
        enabled = recommendation is not None
        for button in (self.edit_button, self.toggle_button, self.delete_button):
            button.configure(state="normal" if enabled else "disabled")
        self.items.delete(*self.items.get_children())
        self._item_by_iid.clear()
        if recommendation is None:
            self.open_button.configure(state="disabled")
            self.prepare_button.configure(state="disabled")
            self.ignore_button.configure(state="disabled")
            self.snooze_button.configure(state="disabled")
            self.card_advice_var.set(False)
            self._set_detail("没有场景卡，或尚未完成本次状态检查。创建一张卡后可以生成确定性的本地建议。")
            return
        self.card_advice_var.set(recommendation.proactive_enabled)
        self.ignore_button.configure(
            state="normal" if recommendation.proactive_enabled and recommendation.state == "recommended" else "disabled",
        )
        self.snooze_button.configure(
            state="normal" if recommendation.proactive_enabled and recommendation.state == "recommended" else "disabled",
        )
        explanation = explain_recommendation(
            recommendation, self.service.max_sample_age_seconds,
            paused=self.pause_all_var.get(), do_not_disturb=self.do_not_disturb_var.get(),
        )
        detail = f"{recommendation.name}\n卡片说明：{recommendation.description or '无'}"
        self._set_detail(detail + "\n\n" + explanation.render())
        for item in recommendation.items:
            iid = f"{recommendation.scenario_id}:{item.item_order}"
            self._item_by_iid[iid] = (recommendation, item.item_order)
            self.items.insert("", "end", iid=iid, values=(
                item.label, _STATE_LABELS.get(item.state, "状态未知"),
                _permission_label(item.permission_state),
            ))
        if recommendation.items:
            self.items.selection_set(f"{recommendation.scenario_id}:{recommendation.items[0].item_order}")
        current_evidence = explanation.timing.status == "fresh"
        self.open_button.configure(
            state="normal" if (
                current_evidence and recommendation.enabled
                and recommendation.state not in {"unknown", "disabled"}
                and recommendation.items
            ) else "disabled",
        )
        self._render_prepare_button()

    def _evidence_timing(self, recommendation: ScenarioRecommendation):
        return assess_evidence_timing(recommendation, self.service.max_sample_age_seconds)

    def _prepare_selection_is_current(self) -> bool:
        selection = self.items.selection()
        if not selection:
            return False
        item_info = self._item_by_iid.get(selection[0])
        if item_info is None:
            return False
        recommendation, item_order = item_info
        item = next((entry for entry in recommendation.items if entry.item_order == item_order), None)
        return bool(
            self._evidence_timing(recommendation).status == "fresh"
            and recommendation.enabled and recommendation.state not in {"unknown", "disabled"}
            and item is not None and item.state == "ready"
            and item.target_type in {"workspace", "workflow"}
        )

    def _render_prepare_button(self) -> None:
        if not hasattr(self, "prepare_button"):
            return
        enabled = self._prepare_selection_is_current()
        self.prepare_button.configure(state="normal" if enabled and not self._routing else "disabled")

    def _toggle_pause_all(self) -> None:
        try:
            settings = self.advice_service.set_global(paused=self.pause_all_var.get())
        except Exception as exc:
            self.pause_all_var.set(not self.pause_all_var.get())
            self.status_var.set(safe_error_message("全局提示设置", exc))
            return
        self._notify_advice_controls_changed(_advice_control_message(settings))
        self.refresh()

    def _toggle_do_not_disturb(self) -> None:
        try:
            settings = self.advice_service.set_global(do_not_disturb=self.do_not_disturb_var.get())
        except Exception as exc:
            self.do_not_disturb_var.set(not self.do_not_disturb_var.get())
            self.status_var.set(safe_error_message("勿扰设置", exc))
            return
        self._notify_advice_controls_changed(_advice_control_message(settings))
        self.refresh()

    def _toggle_card_advice(self) -> None:
        recommendation = self.selected_recommendation()
        if recommendation is None:
            self.card_advice_var.set(False)
            return
        try:
            self.advice_service.set_card_enabled(recommendation.scenario_id, self.card_advice_var.get())
        except Exception as exc:
            self.card_advice_var.set(recommendation.proactive_enabled)
            self.status_var.set(safe_error_message("卡片设置", exc))
            return
        self._notify_advice_controls_changed("主动提示设置已变更；旧提示已取消，正在重新检查。")
        self.refresh()

    def ignore_current(self) -> None:
        recommendation = self.selected_recommendation()
        if recommendation is None:
            return
        try:
            self.advice_service.ignore(recommendation)
        except (ValueError, RuntimeError) as exc:
            self.status_var.set(safe_error_message("情境提示", exc))
            return
        self._notify_advice_controls_changed("当前提示已忽略；旧提示已取消。")
        self.status_var.set("已忽略此状态签名；状态证据变化后仍可重新建议。")
        self.refresh()

    def snooze_current(self) -> None:
        from tkinter import simpledialog

        recommendation = self.selected_recommendation()
        if recommendation is None:
            return
        minutes = simpledialog.askinteger(
            "稍后提醒", "输入稍后提醒时长（分钟，1 至 10080）：",
            parent=self.window, minvalue=1, maxvalue=10080,
        )
        if minutes is None:
            return
        try:
            self.advice_service.snooze(recommendation, minutes)
        except (ValueError, RuntimeError) as exc:
            self.status_var.set(safe_error_message("情境提示", exc))
            return
        self._notify_advice_controls_changed("稍后提醒设置已更新；旧提示已取消。")
        self.status_var.set("已暂缓当前状态；到期不会唤醒程序，到期后的下一次合格事件可重新提示。")
        self.refresh()

    def clear_advice_state(self) -> None:
        if not messagebox.askyesno(
            "清除情境提示状态", "只清除去重、忽略和稍后提醒状态，不删除场景卡或操作审计。继续？",
            parent=self.window,
        ):
            return
        try:
            self.advice_service.clear_state()
        except Exception as exc:
            self.status_var.set(safe_error_message("提示状态清除", exc))
            return
        self._new_candidate_ids.clear()
        self._notify_advice_controls_changed("提示状态已清除；旧提示已取消。")
        self.status_var.set("情境提示状态已清除；下一次允许事件会重新评估。")

    def _notify_advice_controls_changed(self, message: str) -> None:
        callback = self.on_advice_controls_changed
        if callback is not None:
            callback(message)

    def _set_detail(self, value: str) -> None:
        self.detail.configure(state="normal")
        self.detail.delete("1.0", tk.END)
        self.detail.insert("1.0", value)
        self.detail.configure(state="disabled")

    def open_selected(self) -> None:
        self._route_selected("open")

    def prepare_selected(self) -> None:
        self._route_selected("prepare")

    def _route_selected(self, action: str) -> None:
        if self._closed or self._routing or (self._route_future and not self._route_future.done()):
            return
        selection = self.items.selection()
        recommendation = self.selected_recommendation()
        if not selection or recommendation is None:
            return
        item_info = self._item_by_iid.get(selection[0])
        if item_info is None:
            return
        original, item_order = item_info
        if not original.enabled or original.state in {"unknown", "disabled"}:
            self.status_var.set("场景卡状态未知或已停用；没有打开入口或准备任务。请刷新或查看自检。")
            self._render_selected()
            return
        timing = self._evidence_timing(original)
        if timing.status != "fresh":
            self.status_var.set(
                "当前证据已过期或未知；未打开入口，也未创建任务。请先刷新建议。"
            )
            self._render_selected()
            return
        if action == "prepare":
            current_item = next((item for item in original.items if item.item_order == item_order), None)
            if (self.on_prepare_target is None or current_item is None
                    or current_item.state != "ready"
                    or current_item.target_type not in {"workspace", "workflow"}):
                self.status_var.set("所选入口没有当前可用的安全计划预览；没有执行任何操作。")
                return
        self._route_action = action
        self._route_event = threading.Event()
        self._routing = True
        self.open_button.configure(state="disabled")
        self.prepare_button.configure(state="disabled")
        self.status_var.set("正在重新核验卡片版本、目标和当前只读状态…")
        try:
            self._route_future = self.executor.submit(
                self.service.revalidate_route, original, item_order, self._route_event,
            )
        except RuntimeError:
            self._routing = False
            self._route_future = None
            self.open_button.configure(state="normal")
            self._render_prepare_button()
            self._route_action = "open"
            self.status_var.set("当前无法核对入口状态；没有启动目标。请重新打开掌灯后再试。")
            return
        self._schedule_poll()

    def create_card(self) -> None:
        self._edit_dialog(None)

    def edit_card(self) -> None:
        recommendation = self.selected_recommendation()
        if recommendation is None:
            return
        self._edit_dialog(recommendation)

    def _edit_dialog(self, recommendation: ScenarioRecommendation | None) -> None:
        options = self.service.available_targets()
        by_key = {(item.target_type, item.target_id): item for item in options}
        current = self.service.store.scenario_card(recommendation.scenario_id) if recommendation else None
        dialog = tk.Toplevel(self.window)
        dialog.title("编辑场景卡" if current else "新建场景卡")
        dialog.geometry("650x610")
        dialog.minsize(560, 500)
        dialog.transient(self.window)
        dialog.grab_set()
        form = ttk.Frame(dialog, padding=12)
        form.pack(fill="both", expand=True)
        ttk.Label(form, text=f"名称（最多 {MAX_NAME_CHARS} 字）").pack(anchor="w")
        name_var = tk.StringVar(value=str(current["name"]) if current else "")
        name_entry = ttk.Entry(form, textvariable=name_var)
        name_entry.pack(fill="x", pady=(2, 8))
        ttk.Label(form, text=f"说明（最多 {MAX_DESCRIPTION_CHARS} 字）").pack(anchor="w")
        description_var = tk.StringVar(value=str(current["description"]) if current else "")
        ttk.Entry(form, textvariable=description_var).pack(fill="x", pady=(2, 8))

        ttk.Label(form, text="卡片入口（稳定的现有 ID；最多 8 项）").pack(anchor="w")
        display_values = [
            f"{_target_kind(item.target_type)}｜{item.label} [{item.target_id}]"
            + ("（当前停用 / 未授权）" if not item.available else "")
            for item in options
        ]
        target_var = tk.StringVar()
        chooser = ttk.Combobox(form, textvariable=target_var, values=display_values, state="readonly")
        chooser.pack(fill="x", pady=(2, 5))
        if self.service.target_catalog_notice:
            ttk.Label(
                form, text=self.service.target_catalog_notice, wraplength=600,
                style="SB.Warning.TLabel",
            ).pack(anchor="w", pady=(0, 4))
        reverse = {display: key for display, key in zip(display_values, by_key)}
        selected_keys: list[tuple[str, str]] = [
            (str(item["target_type"]), str(item["target_id"])) for item in (current["items"] if current else [])
        ]
        listbox = tk.Listbox(form, height=7, activestyle="none", exportselection=False)
        listbox.pack(fill="both", expand=True)
        def render_refs() -> None:
            listbox.delete(0, tk.END)
            for key in selected_keys:
                option = by_key.get(key)
                listbox.insert(tk.END, option.label if option else f"无效目标（{key[0]}）｜{key[1]}")
        render_refs()

        ref_controls = ttk.Frame(form)
        ref_controls.pack(fill="x", pady=(4, 8))
        def add_ref() -> None:
            key = reverse.get(target_var.get())
            if key is None:
                return
            if len(selected_keys) >= 8:
                messagebox.showwarning("入口数量已满", "每张卡最多添加 8 个入口。", parent=dialog)
                return
            if key in selected_keys:
                messagebox.showinfo("重复入口", "该入口已在卡片中。", parent=dialog)
                return
            selected_keys.append(key)
            render_refs()
        def remove_ref() -> None:
            selection = listbox.curselection()
            if selection:
                selected_keys.pop(selection[0])
                render_refs()
        ttk.Button(ref_controls, text="添加所选入口", command=add_ref).pack(side="left")
        ttk.Button(ref_controls, text="移除所选入口", command=remove_ref).pack(side="left", padx=(6, 0))

        conditions = dict(current["conditions"] if current else {})
        condition_frame = ttk.LabelFrame(form, text="可选的只读建议条件", padding=7)
        condition_frame.pack(fill="x", pady=(2, 8))
        power_value = {"plugged_in": "已接电", "unplugged": "未接电"}
        device_value = {"normal": "未发现已确认异常", "severe": "已确认严重异常"}
        power_var = tk.StringVar(value=power_value.get(conditions.get("power_state"), "不限制"))
        device_var = tk.StringVar(value=device_value.get(conditions.get("device_state"), "不限制"))
        queue_var = tk.StringVar(value=_bool_option(conditions.get("queue_congested")))
        targets_var = tk.StringVar(value=_bool_option(conditions.get("targets_configured")))
        condition_fields = (
            ("供电", power_var, ("不限制", "已接电", "未接电")),
            ("设备状态", device_var, ("不限制", "未发现已确认异常", "已确认严重异常")),
            ("队列拥堵", queue_var, ("不限制", "是", "否")),
            ("目标配置", targets_var, ("不限制", "全部可用", "存在不可用目标")),
        )
        for label, variable, values in condition_fields:
            row = ttk.Frame(condition_frame)
            row.pack(fill="x", pady=1)
            ttk.Label(row, text=label, width=12).pack(side="left")
            ttk.Combobox(row, textvariable=variable, values=values, state="readonly", width=28).pack(side="left")

        def save() -> None:
            conditions_value: dict[str, object] = {}
            if power_var.get() != "不限制":
                conditions_value["power_state"] = {v: k for k, v in power_value.items()}[power_var.get()]
            if device_var.get() != "不限制":
                conditions_value["device_state"] = {v: k for k, v in device_value.items()}[device_var.get()]
            for key, variable in (("queue_congested", queue_var), ("targets_configured", targets_var)):
                if variable.get() != "不限制":
                    conditions_value[key] = variable.get() in {"是", "全部可用"}
            try:
                if current is None:
                    self.service.create_card(name_var.get(), description_var.get(), selected_keys, conditions_value)
                else:
                    if not messagebox.askyesno(
                        "确认保存新版本", "保存后将生成新的场景卡版本，并使旧建议失效。继续？", parent=dialog,
                    ):
                        return
                    self.service.update_card(
                        recommendation.scenario_id, recommendation.version,
                        name_var.get(), description_var.get(), selected_keys, conditions_value,
                    )
            except (ValueError, RuntimeError) as exc:
                messagebox.showwarning("场景卡未保存", safe_error_message("当前操作", exc), parent=dialog)
                return
            self._notify_advice_controls_changed("场景卡已变更；基于旧版本的提示已取消。")
            dialog.destroy()
            self.refresh()
        footer = ttk.Frame(form)
        footer.pack(fill="x", pady=(5, 0))
        ttk.Button(footer, text="保存", command=save).pack(side="left")
        ttk.Button(footer, text="取消", command=dialog.destroy).pack(side="right")
        name_entry.focus_set()

    def toggle_card(self) -> None:
        recommendation = self.selected_recommendation()
        if recommendation is None:
            return
        enabled = not recommendation.enabled
        if not messagebox.askyesno(
            "确认状态变更", f"确定要{'启用' if enabled else '停用'}“{recommendation.name}”吗？",
            parent=self.window,
        ):
            return
        try:
            self.service.set_enabled(recommendation.scenario_id, recommendation.version, enabled)
        except (ValueError, RuntimeError) as exc:
            messagebox.showwarning("状态未改变", safe_error_message("当前操作", exc), parent=self.window)
        else:
            self._notify_advice_controls_changed("场景卡状态已变更；旧提示已取消。")
        self.refresh()

    def delete_card(self) -> None:
        recommendation = self.selected_recommendation()
        if recommendation is None:
            return
        if not messagebox.askyesno(
            "确认删除场景卡", f"删除“{recommendation.name}”配置？运行历史不受影响。",
            parent=self.window,
        ):
            return
        try:
            self.service.delete_card(
                recommendation.scenario_id, recommendation.version, user_confirmed=True,
            )
        except (ValueError, RuntimeError) as exc:
            messagebox.showwarning("场景卡未删除", safe_error_message("当前操作", exc), parent=self.window)
        else:
            self._notify_advice_controls_changed("场景卡已删除；旧提示已取消。")
        self.refresh()

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        self._route_action = "open"
        self._refresh_event.set()
        self._route_event.set()
        for future in (self._refresh_future, self._route_future):
            if future is not None:
                future.cancel()
        self._refresh_future = None
        self._route_future = None
        self._recommendations = ()
        self._by_id.clear()
        self._item_by_iid.clear()
        if self._poll_id is not None:
            try:
                self.window.after_cancel(self._poll_id)
            except tk.TclError:
                pass
            self._poll_id = None
        try:
            self.window.destroy()
        except tk.TclError:
            pass
        callback, self.on_close = self.on_close, None
        if callback is not None:
            callback()


def _target_kind(value: str) -> str:
    return {"feature": "功能", "workspace": "工作空间", "workflow": "工作流"}.get(value, "目标")


def _age_label(age: float | None) -> str:
    if age is None or age < 0:
        return "未知"
    return f"{age:.0f} 秒"


def _power_label(value: str) -> str:
    return {"plugged_in": "已接电", "unplugged": "未接电", "unknown": "未知"}.get(value, "未知")


def _device_label(value: str) -> str:
    return {"normal": "未发现已确认异常", "severe": "已确认严重异常", "unknown": "未知"}.get(value, "未知")


def _queue_label(waiting: int | None, capacity: int | None, congested: bool | None) -> str:
    if congested is None or waiting is None or capacity is None:
        return "未知 / 无法读取"
    return f"{'拥堵' if congested else '未拥堵'}（{waiting}/{capacity}）"


def _permission_label(value: str) -> str:
    return {
        "configured": "已有授权配置；使用时仍复核",
        "not_configured": "尚无有效授权目标",
        "per_operation": "每次操作仍需确认",
        "not_applicable": "不需要独立目标授权",
        "unknown": "授权状态未知",
        "不可用": "目标不可用",
        "需检查": "需要重新检查权限",
        "需重新核验": "执行时重新核验目标与权限",
        "执行时逐项复核": "执行时逐项复核",
        "运行时复核": "运行时复核版本和权限",
        "拒绝": "已拒绝",
    }.get(value, "权限状态未知")


def _bool_option(value: object) -> str:
    if type(value) is not bool:
        return "不限制"
    return ("是" if value else "否")

