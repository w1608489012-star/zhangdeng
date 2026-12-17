from __future__ import annotations

from types import SimpleNamespace
import tkinter as tk
from tkinter import ttk

import pytest

from super_brain import app as app_module
from super_brain.s1_ui_theme import contrast_ratio, tokens_for_theme
from super_brain.ui_preferences import UIPreferences, apply_preferences, ui_palette


def _new_root():
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"Tk display initialization is unavailable: {exc}")
    root.geometry("320x180+10+10")
    return root


@pytest.fixture(scope="module")
def tk_root():
    root = _new_root()
    yield root
    root.destroy()


def _clear_toplevels(root):
    for widget in tuple(root.winfo_children()):
        if isinstance(widget, tk.Toplevel):
            widget.destroy()
    root.update_idletasks()


def _case(case_id: int, title: str, status: str = "monitoring") -> dict:
    return {
        "id": case_id, "title": title, "status": status,
        "category": "display_adapter", "occurrence_count": 3,
        "provenance": "automatic", "evidence_source": "合成测试来源：device-family",
        "confidence": 0.72, "created_at_utc": "2026-11-04T01:20:00",
        "updated_at_utc": "2026-11-04T02:40:00", "details": "合成长说明，用于测试可读与滚动。" * 50,
    }


def _make_app(root, theme="light", *, facts=None, history=None, cases=None, sample_count=0):
    preferences = UIPreferences(theme=theme)
    apply_preferences(ttk.Style(root), root, preferences)
    writes = []

    def forbidden(*_args, **_kwargs):
        writes.append("write")
        raise AssertionError("read-only UI tests must not execute business writes")

    case_values = list(cases or [])
    fact_values = list(facts or [])
    history_values = list(history or [])
    diagnostics = ([{
        "occurred_at_utc": "2026-11-04T02:43:00", "provider": "合成诊断器",
        "result": "合成诊断说明", "evidence_source": "synthetic-only://diagnostic",
        "confidence": 0.8, "health_case_id": case_values[0]["id"] if case_values else None,
    }] if case_values else [])
    store = SimpleNamespace(
        latest_device_facts=lambda: fact_values,
        device_fact_history=lambda: history_values,
        diagnostic_records=lambda *_args, **_kwargs: diagnostics,
        health_cases=lambda: list(case_values),
        case_occurrences=lambda case_id: ([{
            "occurred_at_utc": "2026-11-04T02:41:00", "evidence_source": "synthetic-only://occurrence",
        }] if any(item["id"] == case_id for item in case_values) else []),
        health_notes=lambda case_id: ([{
            "id": 8801, "note_kind": "question", "resolved_at_utc": None,
            "created_at_utc": "2026-11-04T02:42:00", "content": "合成待确认问题：不执行确认。",
        }] if any(item["id"] == case_id for item in case_values) else []),
        create_health_case=forbidden, add_health_note=forbidden,
        resolve_health_case=forbidden, resolve_health_note=forbidden,
        add_diagnostic_record=forbidden,
    )
    summary = {"sample_count": sample_count, "event_count": 0, "unresolved_cases": []}
    app = app_module.SuperBrainApp.__new__(app_module.SuperBrainApp)
    app.root = root
    app.ui_preferences = preferences
    app._simple_windows = {}
    app.store = store
    app.profile = SimpleNamespace(refresh_automatic_facts=lambda: None, add_manual_fact=forbidden)
    app.trends = SimpleNamespace(
        summarize=lambda: summary,
        format_text=lambda _summary: "合成趋势摘要（非实际设备数据）\n" + "样本说明。" * 30,
    )
    return app, writes, store, fact_values, history_values, summary


def _find_widgets(root, widget_type):
    found = []
    pending = list(root.winfo_children())
    while pending:
        widget = pending.pop()
        if isinstance(widget, widget_type):
            found.append(widget)
        pending.extend(widget.winfo_children())
    return found


def test_device_windows_are_singletons_and_native_text_controls_follow_theme(tk_root):
    root = tk_root
    _clear_toplevels(root)
    try:
        app, writes, _store, _facts, _history, _summary = _make_app(root, "light", cases=[_case(1, "第一条合成记录"), _case(2, "长名称 Example-Adapter-7000 Ti 第二条")])
        app.open_device_profile()
        app.open_trends()
        app.open_health_records()
        root.update_idletasks()
        root.update()

        assert set(app._simple_windows) == {"device_profile", "device_trends", "health_records"}
        before = {key: window.winfo_id() for key, window in app._simple_windows.items()}
        app.open_device_profile()
        app.open_trends()
        app.open_health_records()
        assert before == {key: window.winfo_id() for key, window in app._simple_windows.items()}

        texts = _find_widgets(root, tk.Text)
        lists = _find_widgets(root, tk.Listbox)
        assert len(texts) >= 4  # profile, diagnostic entry, trends, and health detail
        assert len(lists) == 1
        palette = ui_palette(app.ui_preferences)
        for widget in texts + lists:
            assert widget.cget("background") == palette["surface"]
            assert widget.cget("foreground") == palette["fg"]
            assert widget.cget("selectbackground") == palette["accent"]
            assert widget.cget("selectforeground") == palette["accent_fg"]
        assert lists[0].cget("xscrollcommand")
        assert lists[0].cget("yscrollcommand")

        identifiers = [widget.winfo_id() for widget in texts + lists]
        app.ui_preferences = UIPreferences(theme="dark")
        apply_preferences(ttk.Style(root), root, app.ui_preferences)
        root.update_idletasks()
        palette = ui_palette(app.ui_preferences)
        for widget in texts + lists:
            assert widget.cget("background") == palette["surface"]
            assert widget.cget("foreground") == palette["fg"]
            assert widget.cget("selectbackground") == palette["accent"]
            assert widget.cget("selectforeground") == palette["accent_fg"]
        assert identifiers == [widget.winfo_id() for widget in texts + lists]
        for theme in ("light", "dark"):
            tokens = tokens_for_theme(theme)
            assert contrast_ratio(tokens.text, tokens.surface) >= 4.5
            assert contrast_ratio(tokens.selection_fg, tokens.selection_bg) >= 4.5
        assert writes == []

        for key, window in tuple(app._simple_windows.items()):
            app._close_simple_window(key, window)
        root.focus_force()
        root.update()
        app.open_trends()
        first_trends = app._simple_windows["device_trends"]
        first_trends.focus_force()
        root.update()
        app._close_simple_window("device_trends", first_trends)
        root.update()
        assert "device_trends" not in app._simple_windows
        focused = root.focus_get()
        assert focused is None or focused.winfo_toplevel() is root
        app.open_trends()
        assert app._simple_windows["device_trends"] is not first_trends
    finally:
        _clear_toplevels(root)


def test_health_refresh_preserves_selected_record_and_detail_scroll(tk_root):
    root = tk_root
    _clear_toplevels(root)
    try:
        cases = [_case(1, "第一条记录"), _case(2, "第二条长记录 Example-Adapter-7000 Ti")]
        app, writes, _store, _facts, _history, _summary = _make_app(root, "dark", cases=cases)
        app.open_health_records()
        root.update_idletasks()
        root.update()
        listbox = _find_widgets(root, tk.Listbox)[0]
        detail = _find_widgets(root, tk.Text)[0]
        refresh = next(button for button in _find_widgets(root, ttk.Button) if button.cget("text") == "刷新")

        listbox.selection_clear(0, tk.END)
        listbox.selection_set(1)
        listbox.event_generate("<<ListboxSelect>>")
        root.update()
        assert "第二条长记录" in detail.get("1.0", "end")
        detail.yview_moveto(1.0)
        root.update_idletasks()
        detail_scroll = detail.yview()[0]
        assert detail_scroll > 0.2
        listbox.xview_moveto(1.0)
        refresh.invoke()
        root.update()

        assert listbox.curselection() == (1,)
        assert listbox.xview()[0] > 0.5
        assert "第二条长记录" in detail.get("1.0", "end")
        assert abs(detail.yview()[0] - detail_scroll) < 0.25
        assert detail.cget("yscrollcommand")
        assert writes == []
    finally:
        _clear_toplevels(root)


def test_device_profile_empty_and_dense_content_is_scrollable_and_reachable(tk_root):
    root = tk_root
    _clear_toplevels(root)
    try:
        app, writes, _store, facts, history, _summary = _make_app(root, "light")
        app.open_device_profile()
        root.update_idletasks()
        root.update()
        window = app._simple_windows["device_profile"]
        texts = _find_widgets(window, tk.Text)
        archive = next(widget for widget in texts if widget.cget("state") == "disabled")
        assert "暂无设备档案" in archive.get("1.0", "end")
        assert "暂无记录" in archive.get("1.0", "end")
        assert archive.cget("yscrollcommand")
        canvas = _find_widgets(window, tk.Canvas)[0]
        assert canvas.bbox("all")[3] > canvas.winfo_height()

        synthetic_fact = {
            "fact_key": "cpu_name", "fact_value": "合成 CPU Example-Processor-9000",
            "provenance": "automatic", "evidence_source": "synthetic-only://processor",
            "recorded_at_utc": "2026-11-04T02:11:00", "notes": "合成说明",
        }
        facts.append(synthetic_fact)
        history.append(synthetic_fact)
        refresh = next(button for button in _find_widgets(window, ttk.Button) if button.cget("text") == "重新读取当前可用硬件档案")
        refresh.invoke()
        root.update_idletasks()
        assert "Example-Processor-9000" in archive.get("1.0", "end")

        manual = next(
            widget for widget in _find_widgets(window, ttk.LabelFrame)
            if widget.cget("text") == "人工补录设备信息"
        )
        manual_right = manual.winfo_rootx() + manual.winfo_width()
        assert all(
            widget.winfo_rootx() + widget.winfo_width() <= manual_right - 2
            for widget in _find_widgets(manual, ttk.Entry)
        )
        canvas.yview_moveto(1.0)
        root.update_idletasks()
        save = next(button for button in _find_widgets(window, ttk.Button) if button.cget("text") == "保存诊断结果")
        assert canvas.winfo_rooty() <= save.winfo_rooty()
        assert save.winfo_rooty() + save.winfo_height() <= canvas.winfo_rooty() + canvas.winfo_height()
        assert writes == []
    finally:
        _clear_toplevels(root)


def test_trends_empty_state_and_sample_summary_are_truthful_and_scrollable(tk_root):
    root = tk_root
    _clear_toplevels(root)
    try:
        app, writes, _store, _facts, _history, summary = _make_app(root, "dark")
        app.open_trends()
        root.update_idletasks()
        root.update()
        text = _find_widgets(root, tk.Text)[0]
        assert text.cget("yscrollcommand")
        assert "暂无设备采样记录" in text.get("1.0", "end")
        assert "本页不会用 0 代替缺失数据" in text.get("1.0", "end")

        summary["sample_count"] = 36
        refresh = next(button for button in _find_widgets(root, ttk.Button) if button.cget("text") == "刷新趋势")
        refresh.invoke()
        root.update_idletasks()
        assert "已读取 36 条本机采样" in " ".join(widget.cget("text") for widget in _find_widgets(root, ttk.Label) if widget.cget("text"))
        assert "合成趋势摘要" in text.get("1.0", "end")
        assert writes == []
    finally:
        _clear_toplevels(root)
