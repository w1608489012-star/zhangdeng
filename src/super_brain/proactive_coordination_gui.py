"""Low-disturbance, user-opened inbox for local coordination candidates."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable

from .ui_preferences import create_scrolled_treeview
from .proactive_coordination import (
    AttentionCandidate,
    CoordinationPreferences,
    CoordinationSnapshot,
    LedgerEntry,
)

_PRIORITY_LABELS = {"important": "重要", "general": "一般", "reference": "参考"}
_FRESHNESS_LABELS = {"fresh": "证据新鲜", "expired": "证据已过期", "unknown": "状态未知"}
_SOURCE_LABELS = {"scenario": "情境建议", "workflow": "工作流", "automation": "自动化"}
_DISPOSITION_LABELS = {
    "active": "未处理", "snoozed": "稍后提醒", "ignored": "已忽略", "resolved": "状态已变化",
}


class ProactiveCoordinationWindow:
    """A manually opened view; it creates no timers, listeners, or background jobs."""

    def __init__(
        self, parent: tk.Misc, snapshot: CoordinationSnapshot,
        on_refresh: Callable[[], None],
        on_route: Callable[[str], None],
        on_disposition: Callable[[str, str], None],
        on_subscription: Callable[[str, bool], tuple[bool, str, CoordinationPreferences]],
        on_close: Callable[[], None],
    ) -> None:
        self.on_refresh = on_refresh
        self.on_route = on_route
        self.on_disposition = on_disposition
        self.on_subscription = on_subscription
        self.on_close = on_close
        self._closed = False
        self._candidates: dict[str, AttentionCandidate] = {}
        self._history: dict[str, LedgerEntry] = {}
        self.window = tk.Toplevel(parent)
        self.window.title("值得关注｜本地规则与证据")
        self.window.geometry("860x620")
        self.window.minsize(680, 480)
        self.window.transient(parent)
        self.window.protocol("WM_DELETE_WINDOW", self.close)
        self.workflow_var = tk.BooleanVar(value=snapshot.preferences.workflow_attention)
        self.automation_var = tk.BooleanVar(value=snapshot.preferences.automation_attention)
        self.status_var = tk.StringVar(value=snapshot.status)
        self.detail_var = tk.StringVar(value="选择一条状态可查看其依据和原模块入口。")
        self._build()
        self.update_snapshot(snapshot)

    def set_status(self, text: str) -> None:
        if self._closed:
            return
        self.status_var.set(str(text)[:300])

    def _build(self) -> None:
        outer = ttk.Frame(self.window, padding=12, style="SB.TFrame")
        outer.pack(fill="both", expand=True)
        ttk.Label(
            outer, text="值得关注", style="SB.PageTitle.TLabel",
        ).pack(anchor="w")
        ttk.Label(
            outer,
            text="仅汇总现有本地规则和状态。这里不会弹系统通知、自动审批或执行电脑操作。",
            wraplength=820, style="SB.Subtitle.TLabel",
        ).pack(anchor="w", pady=(3, 8))
        settings = ttk.LabelFrame(
            outer, text="关注来源（默认关闭）", padding=6, style="SB.Card.TLabelframe",
        )
        settings.pack(fill="x", pady=(0, 8))
        self.workflow_check = ttk.Checkbutton(
            settings, text="关注工作流待确认、失败与待复核状态",
            variable=self.workflow_var, command=lambda: self._toggle("workflow"),
        )
        self.workflow_check.pack(side="left", padx=(0, 18))
        self.automation_check = ttk.Checkbutton(
            settings, text="关注未读自动化活动（只读）",
            variable=self.automation_var, command=lambda: self._toggle("automation"),
        )
        self.automation_check.pack(side="left")

        body = ttk.Panedwindow(outer, orient="vertical", style="SB.Paned.TPanedwindow")
        body.pack(fill="both", expand=True)
        current = ttk.LabelFrame(
            body, text="当前摘要（最多 10 条）", padding=6, style="SB.Card.TLabelframe",
        )
        history = ttk.LabelFrame(
            body, text="已忽略、稍后或状态变化的摘要", padding=6, style="SB.Card.TLabelframe",
        )
        body.add(current, weight=3)
        body.add(history, weight=2)
        self.candidate_tree, self.candidate_vscroll, self.candidate_hscroll = create_scrolled_treeview(
            current, columns=("priority", "source", "freshness", "time"),
            show="headings", height=8,
        )
        for key, title, width in (
            ("priority", "级别", 70), ("source", "来源", 100),
            ("freshness", "证据", 110), ("time", "记录时间", 185),
        ):
            self.candidate_tree.heading(key, text=title)
            self.candidate_tree.column(key, width=width, stretch=key == "time")
        self.candidate_tree.bind("<<TreeviewSelect>>", self._show_candidate)
        ttk.Label(
            current, textvariable=self.detail_var, wraplength=800, style="SB.Body.TLabel",
        ).pack(anchor="w", pady=(5, 4))
        actions = ttk.Frame(current, style="SB.CardInner.TFrame")
        actions.pack(fill="x")
        self.open_button = ttk.Button(
            actions, text="进入原模块并选中", command=self._route, style="SB.Primary.TButton",
        )
        self.open_button.pack(side="left")
        self.snooze_button = ttk.Button(actions, text="稍后 1 小时", command=lambda: self._disposition("snoozed"))
        self.snooze_button.pack(side="left", padx=(6, 0))
        self.ignore_button = ttk.Button(actions, text="忽略此状态", command=lambda: self._disposition("ignored"))
        self.ignore_button.pack(side="left", padx=(6, 0))
        ttk.Button(actions, text="刷新", command=self.on_refresh).pack(side="right")

        self.history_tree, self.history_vscroll, self.history_hscroll = create_scrolled_treeview(
            history, columns=("source", "state", "disposition", "time"),
            show="headings", height=5,
        )
        for key, title, width in (
            ("source", "来源", 100), ("state", "状态", 220),
            ("disposition", "处理", 100), ("time", "记录时间", 185),
        ):
            self.history_tree.heading(key, text=title)
            self.history_tree.column(key, width=width, stretch=key == "state")
        self.history_tree.bind("<<TreeviewSelect>>", self._show_history)
        self.restore_button = ttk.Button(
            history, text="撤销处理", command=lambda: self._restore(),
        )
        self.restore_button.pack(anchor="w", pady=(4, 0))
        ttk.Label(
            outer, textvariable=self.status_var, wraplength=820, style="SB.Subtitle.TLabel",
        ).pack(anchor="w", pady=(8, 0))

    def update_snapshot(self, snapshot: CoordinationSnapshot) -> None:
        if self._closed:
            return
        self._candidates = {item.signature: item for item in snapshot.candidates}
        self._history = {item.signature: item for item in snapshot.history}
        self.workflow_var.set(snapshot.preferences.workflow_attention)
        self.automation_var.set(snapshot.preferences.automation_attention)
        self.status_var.set(snapshot.status)
        for tree in (self.candidate_tree, self.history_tree):
            for item in tree.get_children():
                tree.delete(item)
        for item in snapshot.candidates:
            self.candidate_tree.insert(
                "", "end", iid=item.signature,
                text=item.title,
                values=(
                    _PRIORITY_LABELS.get(item.priority, "参考"),
                    _SOURCE_LABELS.get(item.source_kind, "本地状态"),
                    _FRESHNESS_LABELS.get(item.freshness, "状态未知"),
                    item.evidence_time or "时间未知",
                ),
            )
        for entry in snapshot.history:
            self.history_tree.insert(
                "", "end", iid=entry.signature,
                text=_title_for_entry(entry),
                values=(
                    _SOURCE_LABELS.get(entry.source_kind, "本地状态"),
                    _title_for_entry(entry),
                    _DISPOSITION_LABELS.get(entry.disposition, "状态未知"),
                    entry.last_seen_utc,
                ),
            )
        candidate = next(iter(snapshot.candidates), None)
        if candidate is not None:
            self.candidate_tree.selection_set(candidate.signature)
            self._show_candidate()
        else:
            self.detail_var.set("没有当前可提示的事项。暂停或勿扰时仅显示已记录的历史摘要。")
            self.open_button.configure(state="disabled")
            self.snooze_button.configure(state="disabled")
            self.ignore_button.configure(state="disabled")
        if not snapshot.history:
            self.restore_button.configure(state="disabled")

    def _selected_candidate(self) -> AttentionCandidate | None:
        selection = self.candidate_tree.selection()
        return self._candidates.get(str(selection[0])) if selection else None

    def _show_candidate(self, _event: object = None) -> None:
        item = self._selected_candidate()
        if item is None:
            self.open_button.configure(state="disabled")
            self.snooze_button.configure(state="disabled")
            self.ignore_button.configure(state="disabled")
            return
        self.open_button.configure(state="normal")
        can_manage_scenario = (
            item.source_kind != "scenario"
            or (item.freshness == "fresh"
                and item.state_code in {"scenario.recommended", "scenario.severe"})
        )
        self.snooze_button.configure(state="normal" if can_manage_scenario else "disabled")
        self.ignore_button.configure(state="normal" if can_manage_scenario else "disabled")
        self.detail_var.set(
            f"发生了什么：{item.title}。依据与时间：{_FRESHNESS_LABELS.get(item.freshness, '状态未知')}，"
            f"{item.evidence_time or '时间未知'}。为什么现在提示：{item.why} "
            f"去哪里处理：{_ROUTE_LABELS.get(item.next_route, '原功能模块')}。"
        )

    def _selected_history(self) -> LedgerEntry | None:
        selection = self.history_tree.selection()
        return self._history.get(str(selection[0])) if selection else None

    def _show_history(self, _event: object = None) -> None:
        entry = self._selected_history()
        self.restore_button.configure(state="normal" if entry and entry.disposition in {"ignored", "snoozed"} else "disabled")

    def _route(self) -> None:
        item = self._selected_candidate()
        if item is not None:
            self.on_route(item.signature)

    def _disposition(self, disposition: str) -> None:
        item = self._selected_candidate()
        if item is not None:
            self.on_disposition(item.signature, disposition)

    def _restore(self) -> None:
        item = self._selected_history()
        if item is not None:
            self.on_disposition(item.signature, "active")

    def _toggle(self, source: str) -> None:
        variable = self.workflow_var if source == "workflow" else self.automation_var
        value = bool(variable.get())
        ok, message, preferences = self.on_subscription(source, value)
        if not ok:
            variable.set(
                preferences.workflow_attention if source == "workflow"
                else preferences.automation_attention
            )
        if message:
            self.status_var.set(message)

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            self.window.destroy()
        except tk.TclError:
            pass
        self.on_close()


_ROUTE_LABELS = {
    "scenario_center": "原情境建议中心",
    "workflow_center": "原工作流中心",
    "automation_center": "原自动化规则中心",
}


def _title_for_entry(entry: LedgerEntry) -> str:
    return {
        "scenario.recommended": "情境建议状态",
        "scenario.severe": "设备异常相关建议",
        "scenario.unknown": "情境状态未知",
        "workflow.awaiting_approval": "工作流待确认",
        "workflow.failed": "工作流失败",
        "workflow.needs_review": "工作流待复核",
        "workflow.unknown": "工作流状态未知",
        "automation.awaiting_confirmation": "自动化待确认",
        "automation.failed": "自动化失败",
        "automation.unknown": "自动化状态未知",
    }.get(entry.state_code, "本地状态")
