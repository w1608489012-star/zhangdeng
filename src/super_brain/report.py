"""Generate user-requested, fully local HTML health reports."""

from __future__ import annotations

import html
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .device_profile import fact_label, provenance_label
from .storage import LocalStore
from .trends import POWER_LABELS, TrendAnalyzer


def build_html_report(
    store: LocalStore,
    *,
    sample_interval_seconds: int = 10,
    generated_at: datetime | None = None,
) -> str:
    analyzer = TrendAnalyzer(store, sample_interval_seconds)
    summary = analyzer.summarize()
    facts = store.latest_device_facts()
    fact_history = store.device_fact_history()
    automatic_times = [
        str(fact["recorded_at_utc"])
        for fact in fact_history
        if fact["provenance"] == "automatic"
    ]
    first_auto_detection = min(automatic_times) if automatic_times else None
    cases = store.health_cases()
    notes = store.health_notes()
    diagnostics = store.diagnostic_records()
    timestamp = (generated_at or datetime.now(timezone.utc)).astimezone(timezone.utc).isoformat(
        timespec="seconds"
    )
    report_period = (
        "暂无采样记录"
        if not summary["sample_count"]
        else f"{summary['first_sample']} 至 {summary['last_sample']} UTC"
    )

    fact_rows = []
    if facts:
        for fact in facts:
            note = str(fact["notes"] or "")
            value = str(fact["fact_value"])
            if fact["fact_key"] == "physical_memory_bytes":
                try:
                    value = f"{int(value) / (1024 ** 3):.2f} GiB ({value} 字节)"
                except ValueError:
                    pass
            fact_rows.append(
                "<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td></tr>".format(
                    _e(fact_label(str(fact["fact_key"]))), _e(value),
                    _e(provenance_label(str(fact["provenance"]))),
                    _e(str(fact["evidence_source"])), _e(str(fact["recorded_at_utc"])),
                    _e(note or _confidence(fact["confidence"])),
                )
            )
    else:
        fact_rows.append('<tr><td colspan="6">暂无设备档案记录</td></tr>')

    fact_history_rows = []
    for fact in fact_history:
        value = str(fact["fact_value"])
        if fact["fact_key"] == "physical_memory_bytes":
            try:
                value = f"{int(value) / (1024 ** 3):.2f} GiB ({value} 字节)"
            except ValueError:
                pass
        fact_history_rows.append(
            "<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td></tr>".format(
                _e(str(fact["recorded_at_utc"])), _e(fact_label(str(fact["fact_key"]))),
                _e(value), _e(provenance_label(str(fact["provenance"]))),
                _e(str(fact["evidence_source"])),
            )
        )
    if not fact_history_rows:
        fact_history_rows.append('<tr><td colspan="5">暂无档案变化记录</td></tr>')

    case_rows = []
    for case in cases:
        status = {"open": "待处理", "monitoring": "观察中", "resolved": "已解决"}.get(
            str(case["status"]), str(case["status"])
        )
        case_rows.append(
            "<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td></tr>".format(
                _e(str(case["title"])), _e(str(case["category"])), _e(status),
                _e(str(case["occurrence_count"])), _e(provenance_label(str(case["provenance"]))),
                _e(str(case["evidence_source"])), _e(_confidence(case["confidence"])),
            )
        )
    if not case_rows:
        case_rows.append('<tr><td colspan="7">暂无故障或健康记录</td></tr>')

    note_rows = []
    case_titles = {int(case["id"]): str(case["title"]) for case in cases}
    for note in notes:
        note_status = _health_note_status(note)
        note_rows.append(
            "<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td></tr>".format(
                _e(case_titles.get(int(note["health_case_id"]), f"记录 #{note['health_case_id']}")),
                _e(_note_label(str(note["note_kind"]))), _e(str(note["content"])),
                _e(note_status),
                _e(provenance_label(str(note["provenance"]))),
                _e(str(note["evidence_source"])), _e(_confidence(note["confidence"])),
                _e(str(note["created_at_utc"])),
            )
        )
    if not note_rows:
        note_rows.append('<tr><td colspan="8">暂无处理过程或待确认问题</td></tr>')

    pending_items = []
    for case in cases:
        if case["status"] != "resolved":
            status = "待处理" if case["status"] == "open" else "观察中"
            pending_items.append(
                f"<li>{_e(case['title'])}（{status}；关联发生 {case['occurrence_count']} 次；"
                f"来源：{_e(provenance_label(str(case['provenance'])))}）</li>"
            )
    for note in notes:
        if note["note_kind"] == "question" and note["resolved_at_utc"] is None:
            pending_items.append(
                f"<li>待确认问题：{_e(note['content'])}（关联："
                f"{_e(case_titles.get(int(note['health_case_id']), '健康记录'))}）</li>"
            )
    if not pending_items:
        pending_items.append("<li>当前没有标记为未解决的健康记录。</li>")

    diagnostic_rows = []
    for record in diagnostics:
        diagnostic_rows.append(
            "<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td></tr>".format(
                _e(str(record["provider"])), _e(str(record["result"])),
                _e(str(record["occurred_at_utc"])),
                _e(provenance_label(str(record["provenance"]))),
                _e(str(record["evidence_source"])), _e(_confidence(record["confidence"])),
                _e(str(record["notes"])),
            )
        )
    if not diagnostic_rows:
        diagnostic_rows.append('<tr><td colspan="7">暂无人工补录的第三方诊断结果</td></tr>')

    missing_rows = [
        f"<tr><td>{_e(_metric_label(metric))}</td><td>{count}</td></tr>"
        for metric, count in summary["missing_counts"].items()
    ]
    invalid_rows = [
        f"<tr><td>{_e(_metric_label(metric))}</td><td>{count}</td></tr>"
        for metric, count in summary["invalid_counts"].items()
    ]
    reason_rows = [
        f"<tr><td>{_e(reason)}</td><td>{count}</td></tr>"
        for reason, count in summary["missing_reasons"]
    ] or ['<tr><td colspan="2">没有记录到不可用原因</td></tr>']
    power_changes = [
        f"<li>{_e(item['time'])}：{_e(item['from'])} → {_e(item['to'])}</li>"
        for item in summary["power_changes"]
    ] or ["<li>未记录供电状态变化</li>"]
    findings = [f"<li>{_e(item)}</li>" for item in summary["findings"]]
    if summary["event_distribution_by_day"]:
        day_rows = [
            f"<tr><td>{_e(day)}</td><td>{count}</td></tr>"
            for day, count in summary["event_distribution_by_day"].items()
        ]
    else:
        day_rows = ['<tr><td colspan="2">暂无候选异常事件</td></tr>']
    event_rows = []
    for event in summary["events"]:
        status = {"active": "进行中", "ended": "已结束", "interrupted": "监测中断"}.get(
            str(event["status"]), str(event["status"])
        )
        start_evidence = _pretty_json(event["start_evidence_json"])
        end_evidence = _pretty_json(event["end_evidence_json"])
        event_rows.append(
            "<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td><code>{}</code></td><td><code>{}</code></td></tr>".format(
                _e(str(event["rule_name"])), _e(str(event["started_at_utc"])),
                _e(str(event["detected_at_utc"])),
                _e(str(event["ended_at_utc"] or "结束时间未知")), _e(status),
                _e(start_evidence), _e(end_evidence),
            )
        )
    if not event_rows:
        event_rows.append('<tr><td colspan="7">暂无候选异常事件</td></tr>')

    cpu_svg = _line_svg(summary["sample_series"], "cpu_percent", 100.0, "%")
    frequency_max = max(
        [float(item["cpu_frequency_ghz"]) for item in summary["sample_series"]
         if item["cpu_frequency_ghz"] is not None] or [1.0]
    )
    frequency_svg = _line_svg(
        summary["sample_series"], "cpu_frequency_ghz", max(1.0, frequency_max * 1.1), " GHz"
    )
    cpu_stats = _stats_text(summary["cpu_percent"], "%")
    frequency_stats = _stats_text(summary["cpu_frequency_ghz"], " GHz")
    memory_stats = _stats_text(summary["memory_percent"], "%")
    power_counts = "，".join(
        f"{_e(POWER_LABELS.get(state, state))} {count} 条"
        for state, count in summary["power_counts"].items()
    ) or "暂无记录"
    largest_gap = summary["largest_gap_seconds"]
    largest_gap_text = "—" if largest_gap is None else f"{largest_gap:.1f} 秒"

    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src data:;">
<title>掌灯本地健康报告</title>
<style>
body{{font-family:"Microsoft YaHei UI",sans-serif;max-width:1100px;margin:28px auto;padding:0 20px;color:#172033;line-height:1.55}}
h1,h2{{color:#17365d}}h2{{margin-top:30px;border-bottom:1px solid #dbe3ef;padding-bottom:6px}}
.notice{{background:#f1f5f9;padding:12px 16px;border-left:4px solid #64748b}}
table{{border-collapse:collapse;width:100%;margin:12px 0 20px}}th,td{{border:1px solid #d8dee9;padding:7px 9px;text-align:left;vertical-align:top;overflow-wrap:anywhere}}th{{background:#eef2f7}}
.stats{{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:12px}}.card{{border:1px solid #d8dee9;border-radius:6px;padding:12px}}
svg{{width:100%;max-width:900px;height:180px;border:1px solid #e2e8f0;background:#fff}}.muted{{color:#526174;font-size:.92em}}
</style>
</head>
<body>
<h1>掌灯 · 本地健康报告</h1>
<p>生成时间：{_e(timestamp)} UTC<br>统计时间范围：{_e(report_period)}</p>
<p class="notice">本报告由用户主动在本机生成，仅使用本地 SQLite 记录。规则提示不构成机器学习预测或硬件故障结论；未校准的可信程度不以数值代替。</p>

<h2>设备档案</h2>
<p>设备事实按自动采集、人工记录或推断结果标注。用户提供的惠普光影精灵 6 Pro 型号说明不代表本次自动检测结果。</p>
<p>本地档案首次自动检测时间：{_e(first_auto_detection or "暂无自动档案记录")}{" UTC" if first_auto_detection else ""}</p>
<table><thead><tr><th>项目</th><th>记录值</th><th>来源类型</th><th>证据来源</th><th>记录时间 UTC</th><th>说明 / 可信程度</th></tr></thead><tbody>{''.join(fact_rows)}</tbody></table>
<h3>档案变化历史</h3><table><thead><tr><th>记录时间 UTC</th><th>项目</th><th>记录值</th><th>来源类型</th><th>证据来源</th></tr></thead><tbody>{''.join(fact_history_rows)}</tbody></table>

<h2>核心监测指标</h2>
<div class="stats">
<div class="card"><strong>CPU 使用率</strong><br>{_e(cpu_stats)}<br>{cpu_svg}</div>
<div class="card"><strong>CPU 频率</strong><br>{_e(frequency_stats)}<br>{frequency_svg}</div>
<div class="card"><strong>内存使用率</strong><br>{_e(memory_stats)}<br>有效记录 {summary['memory_percent']['count']} 条</div>
</div>
<p class="muted">图形展示最多使用 1000 个均匀分布的历史点；均值、最大 / 最小值及趋势统计涵盖全部采样记录。</p>
<p class="muted">数据来源：CPU 使用率来自 Windows GetSystemTimes 计时差；当前频率来自 Windows PDH Processor Frequency 计数器；内存来自 GlobalMemoryStatusEx；供电来自 GetSystemPowerStatus。缺失值不以标称值或猜测值替代。</p>

<h2>数据完整性与连续性</h2>
<p>共 {summary['sample_count']} 条采样，配置采样间隔 {summary['sample_interval_seconds']} 秒；发现 {summary['gap_count']} 处超过配置间隔 1.5 倍的空档，最大空档 {largest_gap_text}。空档期间没有连续监测证据。</p>
<table><thead><tr><th>指标</th><th>缺失 / 未知条数</th></tr></thead><tbody>{''.join(missing_rows)}</tbody></table>
<table><thead><tr><th>指标</th><th>已剔除的无效 / 越界条数</th></tr></thead><tbody>{''.join(invalid_rows)}</tbody></table>
<table><thead><tr><th>数据不可用原因</th><th>出现次数</th></tr></thead><tbody>{''.join(reason_rows)}</tbody></table>
<p>供电状态采样：{power_counts}</p>
<p>历史中共记录 {summary['power_change_count']} 次状态变化。{"下表仅展示最近 1000 次。" if summary['power_changes_limited'] else ""}</p>
<ul>{''.join(power_changes)}</ul>

<h2>异常事件摘要与时间分布</h2>
<p>记录的候选异常事件共 {summary['event_count']} 次。</p>
<table><thead><tr><th>日期 UTC</th><th>次数</th></tr></thead><tbody>{''.join(day_rows)}</tbody></table>
<table><thead><tr><th>规则</th><th>开始时间 UTC</th><th>检测时间 UTC</th><th>结束时间 UTC</th><th>状态</th><th>起始证据</th><th>结束证据</th></tr></thead><tbody>{''.join(event_rows)}</tbody></table>
{"<p>事件详情仅展示最近 500 条；次数与日期分布涵盖全部历史。</p>" if summary['events_limited'] else ""}
<table><thead><tr><th>健康记录</th><th>类别</th><th>状态</th><th>关联发生次数</th><th>来源类型</th><th>证据来源</th><th>可信程度</th></tr></thead><tbody>{''.join(case_rows)}</tbody></table>

<h2>处理记录与待确认事项</h2>
<p>问题状态按每条问题的确认记录展示；关闭健康记录不会自动确认其中的问题。</p>
<h3>仍未解决或待观察</h3><ul>{''.join(pending_items)}</ul>
<table><thead><tr><th>关联记录</th><th>类型</th><th>内容</th><th>问题状态</th><th>来源类型</th><th>证据来源</th><th>可信程度</th><th>记录时间 UTC</th></tr></thead><tbody>{''.join(note_rows)}</tbody></table>
<h3>第三方诊断结果（人工补录）</h3>
<table><thead><tr><th>机构 / 工具</th><th>结果</th><th>时间 UTC</th><th>来源类型</th><th>证据来源</th><th>可信程度</th><th>备注</th></tr></thead><tbody>{''.join(diagnostic_rows)}</tbody></table>

<h2>可解释提示与排查建议</h2>
<ul>{''.join(findings)}</ul>
<ul><li>若规则事件反复出现，可记录发生时的供电状态、CPU 负载和已有第三方诊断结果，再由用户选择合适的厂商诊断或专业维修途径核实。</li><li>本程序不会修改 BIOS、驱动或电源保护设置；候选阈值尚未针对目标电脑校准。</li></ul>
</body></html>"""


def write_html_report(path: Path, store: LocalStore, *, sample_interval_seconds: int = 10) -> Path:
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(
        build_html_report(store, sample_interval_seconds=sample_interval_seconds),
        encoding="utf-8",
    )
    return destination


def _line_svg(series: list[dict[str, Any]], key: str, maximum: float, unit: str) -> str:
    width, height, padding = 800, 160, 32
    values = [item[key] for item in series if item[key] is not None]
    if not values:
        return '<svg viewBox="0 0 800 160" role="img" aria-label="无有效数据"><text x="32" y="82">暂无有效数据</text></svg>'
    maximum = max(maximum, max(float(value) for value in values) * 1.05, 0.01)
    denominator = max(1, len(series) - 1)
    segments: list[list[str]] = []
    points: list[str] = []
    for index, item in enumerate(series):
        value = item[key]
        if value is None:
            if points:
                segments.append(points)
                points = []
            continue
        x = padding + (width - padding * 2) * index / denominator
        y = height - padding - (height - padding * 2) * min(max(float(value), 0.0), maximum) / maximum
        points.append(f"{x:.1f},{y:.1f}")
    if points:
        segments.append(points)
    polylines = "".join(
        f'<polyline points="{" ".join(segment)}" fill="none" stroke="#2563eb" stroke-width="2" />'
        for segment in segments
    )
    label = _e(unit.strip() or "值")
    return (
        f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="{label}历史趋势">'
        f'<line x1="{padding}" y1="{height-padding}" x2="{width-padding}" y2="{height-padding}" stroke="#94a3b8" />'
        f'<text x="{padding}" y="18" font-size="12">0 至 {maximum:.2f}{label}</text>'
        f'{polylines}</svg>'
    )


def _e(value: object) -> str:
    return html.escape(str(value), quote=True)


def _pretty_json(value: object) -> str:
    if not value:
        return "无"
    try:
        return json.dumps(json.loads(str(value)), ensure_ascii=False, sort_keys=True)
    except (TypeError, json.JSONDecodeError):
        return str(value)


def _confidence(value: object) -> str:
    if value is None:
        return "未量化 / 未校准"
    return f"{float(value):.2f}（人工填写的 0–1 记录值）"


def _stats_text(data: dict[str, Any], suffix: str) -> str:
    if not data["count"]:
        return "暂无有效读数"
    return (
        f"{data['count']} 条有效值；平均 {data['average']:.2f}{suffix}，"
        f"范围 {data['minimum']:.2f}–{data['maximum']:.2f}{suffix}"
    )


def _metric_label(metric: str) -> str:
    return {
        "cpu_percent": "CPU 使用率",
        "cpu_frequency_ghz": "CPU 频率",
        "memory_total_bytes": "物理内存总量",
        "memory_percent": "内存使用率",
        "power_state": "电源状态",
    }.get(metric, metric)


def _note_label(kind: str) -> str:
    return {
        "observation": "观察",
        "action": "处理动作",
        "result": "处理结果",
        "question": "待确认问题",
    }.get(kind, kind)


def _health_note_status(note: Any) -> str:
    if note["note_kind"] != "question":
        return "—"
    return "待确认" if note["resolved_at_utc"] is None else "已确认"

