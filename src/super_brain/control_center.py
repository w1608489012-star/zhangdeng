"""Read-only UI01 control-center projection and searchable setting catalog."""

from __future__ import annotations

import math
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any


@dataclass(frozen=True)
class SettingEntry:
    entry_id: str
    title: str
    description: str
    keywords: tuple[str, ...] = ()
    route_id: str | None = None
    integrated: bool = False
    control_id: str | None = None


@dataclass(frozen=True)
class SettingCategory:
    category_id: str
    title: str
    description: str
    entries: tuple[SettingEntry, ...]


@dataclass(frozen=True)
class SettingSearchResult:
    category_id: str
    category_title: str
    entry_id: str
    entry_title: str
    description: str
    route_id: str | None
    integrated: bool
    control_id: str | None = None


@dataclass(frozen=True)
class ControlStatus:
    proactive: str
    do_not_disturb: str
    approvals: str
    monitoring: str
    diagnosis: str
    sample_freshness: str
    cpu: str
    frequency: str
    memory: str
    power: str
    captured_at: str


SETTINGS_CATEGORIES = (
    SettingCategory("proactive", "主动与判断", "显示已有情境建议控制，不新增主动触发源。", (
        SettingEntry("proactive.status", "主动建议状态", "读取现有暂停状态与已启用场景卡数量。", ("情境", "建议", "暂停"), integrated=True),
        SettingEntry("proactive.pause", "暂停主动建议", "立即保存到既有情境建议设置；保存后重新读取权威状态。", ("暂停", "恢复", "主动建议"), integrated=True, control_id="pause"),
        SettingEntry("proactive.manage", "管理情境建议", "在原情境建议面板查看、暂停或调整已有配置。", ("场景", "情境卡"), "scenarios", True),
    )),
    SettingCategory("approvals", "行动审批", "继续沿用现有权限、任务和工作流审批链。", (
        SettingEntry("approvals.count", "待确认操作", "来自统一协调队列的待授权/待审批数量。", ("审批", "授权", "待确认", "队列"), integrated=True),
        SettingEntry("approvals.queue", "任务与审批记录", "打开原任务协调中心查看真实状态与审计。", ("任务", "审计", "协调"), "coordination", True),
        SettingEntry("approvals.workflows", "工作流审批", "打开原工作流中心查看版本绑定的审批。", ("工作流", "运行", "版本"), "workflow", True),
    )),
    SettingCategory("privacy", "隐私与资料", "通过现有服务管理授权资料，不在状态投影中读取正文。", (
        SettingEntry("privacy.personal", "闪记与私人资料", "进入原私人资料中心；本控制台不读取资料正文。", ("笔记", "闪记", "资料箱"), "personal_knowledge", True),
        SettingEntry("privacy.files", "文件授权与搜索", "进入本地文件工具；目录权限和预览仍由原服务复核。", ("文件", "搜索", "目录", "索引"), "files", True),
        SettingEntry("privacy.clipboard", "剪贴板文本工具", "只在用户主动打开后使用现有预览和确认。", ("剪贴板", "文字"), "clipboard", True),
    )),
    SettingCategory("skills", "技能与工作流", "将常用入口路由到既有技能、自动化和流程服务。", (
        SettingEntry("skills.center", "技能与应用", "打开现有技能、应用登记与权限入口。", ("技能", "应用", "程序"), "skills", True),
        SettingEntry("skills.workspaces", "工作空间", "查看现有工作空间配置；启动仍逐项复核底层授权。", ("工作空间", "启动组合"), "workspaces", True),
        SettingEntry("skills.windows", "运行窗口中心", "按需读取当前窗口；切换前重新核验窗口身份。", ("窗口", "切换"), "window_center", True),
        SettingEntry("skills.workflows", "工作流", "查看已有持久化工作流与审批检查点。", ("工作流", "步骤"), "workflow", True),
        SettingEntry("skills.templates", "个人技能模板", "打开已有模板中心；模板调用仍经过原授权链。", ("模板", "个人技能"), "personal_skills", True),
        SettingEntry("skills.rules", "自动化规则", "查看已有规则，不在设置页执行规则。", ("自动化", "规则"), "automation_rules", True),
    )),
    SettingCategory("notifications", "通知与面板", "通知状态来自既有情境和设备提醒服务。", (
        SettingEntry("notifications.dnd", "勿扰模式", "使用既有情境建议服务保存；不会停止监测。", ("勿扰", "通知", "静默"), integrated=True, control_id="dnd"),
        SettingEntry("notifications.manage", "通知与情境面板", "在既有面板中查看并管理勿扰和建议状态。", ("提醒", "情境"), "scenarios", True),
        SettingEntry("notifications.layout", "卡片顺序与浮窗", "面板布局持久化与浮窗行为尚未接入。", ("面板", "卡片", "浮窗")),
    )),
    SettingCategory("device", "设备与资源", "只展示现有采样及诊断状态，不创建新的采样器。", (
        SettingEntry("device.sample", "设备状态与采样时效", "CPU、频率、内存、电源和最近样本时效。", ("设备", "CPU", "内存", "电源", "频率"), integrated=True),
        SettingEntry("device.health", "健康诊断与趋势", "打开现有诊断简报与历史趋势。", ("诊断", "趋势", "健康"), "insights", True),
        SettingEntry("device.resource_budget", "采样资源预算", "采样间隔和资源预算调整不在本批设置页中。", ("采样", "资源")),
    )),
    SettingCategory("appearance", "外观与操作", "外观、密度和有限的内置快捷入口保存在本机 UI 偏好文件。", (
        SettingEntry("appearance.theme", "界面主题", "浅色或深色 Tk 界面主题；不会改变 Windows 系统主题。", ("外观", "主题", "暗色", "深色主题"), integrated=True, control_id="theme"),
        SettingEntry("appearance.density", "内容密度", "选择标准或紧凑控件间距，不修改系统显示缩放。", ("字号", "字体", "DPI", "密度", "无障碍"), integrated=True, control_id="density"),
        SettingEntry("appearance.shortcuts", "常用快捷入口", "仅调整固定的六个内置入口显示和顺序；打开入口不会执行技能。", ("快捷键", "Ctrl K", "命令", "快捷入口"), integrated=True, control_id="shortcuts"),
        SettingEntry("appearance.reset", "恢复界面默认设置", "仅恢复掌灯 UI 偏好；不改动数据库、授权、任务或业务配置。", ("恢复默认", "重置界面", "UI 偏好"), integrated=True, control_id="reset"),
    )),
    SettingCategory("advanced", "高级与恢复", "展示版本和数据库结构状态，连接已有只读自检。", (
        SettingEntry("advanced.diagnostics", "本地自检", "运行已有只读自检并由用户决定是否导出脱敏包。", ("自检", "诊断包"), "diagnostics", True),
        SettingEntry("advanced.schema", "数据库兼容", "主库结构版本由当前 LocalStore 读取；本页不会迁移数据库。", ("SQLite", "schema", "版本"), integrated=True),
        SettingEntry("advanced.backup", "备份与回退", "查看已有本地备份与回退说明；自动恢复尚未接入。", ("备份", "恢复", "回滚")),
    )),
)

_CATEGORY_BY_ID = {item.category_id: item for item in SETTINGS_CATEGORIES}
_POWER_LABELS = {
    "plugged_in": "已接电源", "unplugged": "电池供电", "unknown": "未知",
}


def normalize_search_text(value: str) -> str:
    normalized = unicodedata.normalize("NFKC", str(value)).casefold().replace("+", " ")
    return " ".join(normalized.split())


def visible_setting_entries(category: SettingCategory) -> tuple[SettingEntry, ...]:
    """Return controls and routes that a user can actually open or change."""
    return tuple(
        entry for entry in category.entries
        if entry.integrated or entry.route_id is not None or entry.control_id is not None
    )


def search_settings(query: str, *, limit: int = 30) -> tuple[SettingSearchResult, ...]:
    """Search only the static, local setting catalog; never inspect user data."""
    if not isinstance(query, str):
        raise TypeError("设置搜索词必须是文本")
    if type(limit) is not int or not 1 <= limit <= 30:
        raise ValueError("设置搜索结果上限必须为 1 至 30")
    terms = normalize_search_text(query).split()
    if not terms:
        return ()
    results: list[SettingSearchResult] = []
    for category in SETTINGS_CATEGORIES:
        for entry in visible_setting_entries(category):
            searchable = normalize_search_text(" ".join((
                category.title, category.description, entry.title,
                entry.description, *entry.keywords,
            )))
            if all(term in searchable for term in terms):
                results.append(SettingSearchResult(
                    category.category_id, category.title, entry.entry_id,
                    entry.title, entry.description, entry.route_id, entry.integrated,
                    entry.control_id,
                ))
                if len(results) >= limit:
                    return tuple(results)
    return tuple(results)


def setting_category(category_id: str) -> SettingCategory:
    try:
        return _CATEGORY_BY_ID[category_id]
    except KeyError:
        raise ValueError("未知的设置分类") from None


def project_runtime_status(
    *,
    sample: Any = None,
    monitoring: bool | None = None,
    diagnosis: str | None = None,
    advice_settings: dict[str, bool] | None = None,
    active_advice_cards: int | None = None,
    total_advice_cards: int | None = None,
    pending_confirmations: int | None = None,
    sample_interval_seconds: int = 10,
    now: datetime | None = None,
) -> ControlStatus:
    """Project already-read service values into concise, truthful UI labels."""
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)

    settings_valid = (
        isinstance(advice_settings, dict)
        and type(advice_settings.get("paused")) is bool
        and type(advice_settings.get("do_not_disturb")) is bool
    )
    counts_valid = (
        (active_advice_cards is None or (type(active_advice_cards) is int and active_advice_cards >= 0))
        and (total_advice_cards is None or (type(total_advice_cards) is int and total_advice_cards >= 0))
        and (
            active_advice_cards is None or total_advice_cards is None
            or active_advice_cards <= total_advice_cards
        )
    )
    if not settings_valid or not counts_valid:
        proactive_label = "未知"
        dnd_label = "未知"
    else:
        assert advice_settings is not None
        paused = advice_settings["paused"]
        dnd = advice_settings["do_not_disturb"]
        dnd_label = "开启" if dnd else "关闭"
        if paused:
            proactive_label = "主动建议已暂停"
        elif dnd:
            proactive_label = "勿扰中"
        elif active_advice_cards is None:
            proactive_label = "状态未知"
        elif active_advice_cards > 0:
            proactive_label = f"已启用 · {active_advice_cards} 张场景卡"
        elif total_advice_cards == 0:
            proactive_label = "尚未创建场景卡"
        elif total_advice_cards is not None:
            proactive_label = "场景卡已创建，未启用"
        else:
            proactive_label = "场景卡数量未知"

    if pending_confirmations is None or type(pending_confirmations) is not int or pending_confirmations < 0:
        approval_label = "待确认数量未知"
    else:
        approval_label = "无待确认操作" if pending_confirmations == 0 else f"{pending_confirmations} 项待确认"

    sample_fields = _sample_values(sample)
    cpu = _percent(sample_fields["cpu_percent"])
    frequency = _frequency(sample_fields["cpu_frequency_ghz"])
    memory = _percent(sample_fields["memory_percent"])
    power = _POWER_LABELS.get(str(sample_fields["power_state"]), "未知")
    freshness, captured_at = _sample_freshness(
        sample_fields["timestamp_utc"], current,
        max(15, max(1, int(sample_interval_seconds)) * 3),
    )
    return ControlStatus(
        proactive=proactive_label,
        do_not_disturb=dnd_label,
        approvals=approval_label,
        monitoring=("监测中" if monitoring is True else "已暂停" if monitoring is False else "未知"),
        diagnosis=(diagnosis.strip() if isinstance(diagnosis, str) and diagnosis.strip() else "未知"),
        sample_freshness=freshness,
        cpu=cpu,
        frequency=frequency,
        memory=memory,
        power=power,
        captured_at=captured_at,
    )


def _sample_values(sample: Any) -> dict[str, Any]:
    names = ("cpu_percent", "cpu_frequency_ghz", "memory_percent", "power_state", "timestamp_utc")
    if sample is None:
        return dict.fromkeys(names)
    if isinstance(sample, dict):
        return {name: sample.get(name) for name in names}
    return {name: getattr(sample, name, None) for name in names}


def _percent(value: Any) -> str:
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return "未知"
    if not math.isfinite(number) or not 0 <= number <= 100:
        return "未知"
    return f"{number:.0f}%"


def _frequency(value: Any) -> str:
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return "未知"
    if not math.isfinite(number) or number <= 0 or number > 100:
        return "未知"
    return f"{number:.2f} GHz"


def _sample_freshness(value: Any, now: datetime, max_age_seconds: int) -> tuple[str, str]:
    if isinstance(value, datetime):
        captured = value
    elif isinstance(value, str):
        try:
            captured = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except (TypeError, ValueError, OverflowError):
            return "未知", "时间戳无效"
    else:
        return "未知", "尚无有效采样"
    if captured.tzinfo is None:
        return "未知", "采样时区未知"
    age = (now.astimezone(timezone.utc) - captured.astimezone(timezone.utc)).total_seconds()
    if not math.isfinite(age) or age < 0:
        return "未知", "采样时间无法核实"
    if age > max_age_seconds:
        return "过期", "数据已过期"
    if age < 60:
        return "新鲜", "刚刚采样"
    return "新鲜", f"{int(age // 60)} 分钟前"

