"""Static, non-persistent catalog for the unified feature navigator."""

from __future__ import annotations

from dataclasses import dataclass

from .diagnostics import DiagnosticSnapshot, ModuleStatus, SkillStatus


@dataclass(frozen=True)
class NavigationGroup:
    group_id: str
    title: str


@dataclass(frozen=True)
class NavigationFeature:
    feature_id: str
    group_id: str
    title: str
    description: str
    module_id: str
    skill_ids: tuple[str, ...] = ()


NAVIGATION_GROUPS = (
    NavigationGroup("device", "设备状态与健康诊断"),
    NavigationGroup("files", "文件搜索与安全整理"),
    NavigationGroup("desktop", "应用启动、工作空间与窗口切换"),
    NavigationGroup("automation", "自动化、工作流与任务协调"),
    NavigationGroup("quick", "快速命令中心与剪贴板工具"),
    NavigationGroup("diagnostics", "本地自检与脱敏诊断"),
)

NAVIGATION_FEATURES = (
    NavigationFeature("device.home", "device", "设备监测主界面", "返回实时采样、诊断状态和最近异常。", "device_monitoring"),
    NavigationFeature("device.profile", "device", "设备档案中心", "查看自动采集、人工补录和设备档案变化。", "device_monitoring"),
    NavigationFeature("device.trends", "device", "历史趋势分析", "查看已记录的 CPU、频率、电源和异常历史。", "device_monitoring"),
    NavigationFeature("device.health", "device", "故障与健康记录", "管理本地健康案例、处理记录和待确认问题。", "device_monitoring"),
    NavigationFeature("device.report", "device", "生成健康报告", "由用户主动生成离线 HTML 健康报告。", "device_monitoring"),
    NavigationFeature("files.center", "files", "本地文件搜索与安全整理", "搜索授权目录；重命名仅使用已有预览与逐次授权流程。", "file_tools", ("file.search", "file.rename")),
    NavigationFeature("apps.center", "desktop", "应用登记与授权启动", "登记应用并通过现有权限和逐次确认流程启动。", "application_launch", ("app.launch",)),
    NavigationFeature("workspaces.center", "desktop", "工作空间与常用入口", "管理工作空间和收藏；启动计划仍逐项复核授权。", "workspaces", ("workspace.launch",)),
    NavigationFeature("windows.center", "desktop", "运行窗口与快速切换", "按需列出并切换经重新核验的现有窗口。", "window_center", ("desktop.window.switch",)),
    NavigationFeature("skills.center", "automation", "技能与任务记录", "查看内置技能状态、授权审计和执行任务记录。", "skills_tasks"),
    NavigationFeature("rules.center", "automation", "自动化规则中心", "管理本地规则、触发记录和待确认请求。", "automation", ("automation.rules",)),
    NavigationFeature("workflows.center", "automation", "持久化工作流中心", "查看步骤进度、审批检查点和恢复状态。", "workflows", ("workflow.engine",)),
    NavigationFeature("coordination.center", "automation", "任务协调与设备提醒", "查看助手任务队列、调度决定和本地提醒。", "task_coordination"),
    NavigationFeature("scenario.center", "automation", "情境建议与场景卡", "按需读取设备与任务状态，给出现有功能入口建议。", "scenarios"),
    NavigationFeature("commands.center", "quick", "快速命令中心", "按关键词查找已有能力；选择后仍进入原业务流程。", "quick_commands"),
    NavigationFeature("clipboard.center", "quick", "剪贴板文本整理", "主动读取、预览后确认写回；不记录剪贴板正文。", "clipboard_tools", ("clipboard.transform_text",)),
    NavigationFeature("personal.center", "quick", "闪记与私人资料箱", "在独立本地资料库保存闪记；正文索引还需逐目录单独同意并主动建立。", "quick_commands"),
    NavigationFeature("personal.skills", "quick", "个人技能模板", "创建并复用受审核的工作空间或工作流配置模板；不执行模板中的动作。", "quick_commands"),
    NavigationFeature("ai.local", "quick", "本地 AI（实验）", "默认关闭；只把用户手动输入的文本发送到用户指定端口上的 127.0.0.1 服务。", "local_ai_experiment"),
    NavigationFeature("diagnostics.center", "diagnostics", "本地自检与脱敏诊断", "按需只读检查应用状态，用户确认后生成本地诊断包。", "self_diagnostics"),
)

_PLATFORM_LABELS = {
    "supported": "当前平台支持",
    "unsupported": "当前平台不支持",
    "unknown": "平台状态未知",
}
_PERMISSION_LABELS = {
    "configured": "已有授权配置（使用时仍会复核）",
    "not_configured": "尚无有效授权目标",
    "per_operation": "每次操作均需按原流程确认",
    "not_applicable": "不需要独立目标授权",
    "unknown": "授权状态未知",
}
_EXECUTION_LABELS = {
    "available": "入口可用",
    "blocked": "当前不可执行",
    "target_recheck_required": "使用前需重新核验目标与授权",
    "runtime_check_required": "使用前需核验实时设备状态",
    "unknown": "执行状态未知",
}


def feature_status(snapshot: DiagnosticSnapshot | None, feature: NavigationFeature) -> str:
    """Return a short status backed by the latest local diagnostic snapshot."""
    status = _module_status(snapshot, feature.module_id)
    if status is None:
        return "状态未知"
    if status.platform_support == "unsupported":
        return "平台不支持"
    if (status.present is False or status.dependencies_available is False
            or status.permission_configured == "not_configured" or status.can_execute == "blocked"):
        return "需要注意"
    if snapshot is not None:
        skill_map = {item.skill_id: item for item in snapshot.skills}
        for skill_id in feature.skill_ids:
            skill = skill_map.get(skill_id)
            if skill is not None and (skill.registered is False or skill.enabled is False):
                return "需要注意"
    if (status.present is None or status.dependencies_available is None
            or status.platform_support == "unknown" or status.permission_configured == "unknown"
            or status.can_execute == "unknown"):
        return "状态未知"
    if snapshot is not None:
        skill_map = {item.skill_id: item for item in snapshot.skills}
        if any(skill_map.get(skill_id) is None
               or skill_map[skill_id].registered is None
               or skill_map[skill_id].enabled is None for skill_id in feature.skill_ids):
            return "状态未知"
    if status.can_execute == "runtime_check_required":
        return "运行时复核"
    if status.can_execute == "target_recheck_required" or status.permission_configured == "per_operation":
        return "使用时复核"
    if status.can_execute == "blocked":
        return "当前不可用"
    return "可打开"


def feature_detail_lines(
    snapshot: DiagnosticSnapshot | None, feature: NavigationFeature,
) -> tuple[str, ...]:
    """Build human-readable status details without exposing paths or raw errors."""
    if snapshot is None:
        return (
            feature.description,
            "功能已登记；当前平台、技能和授权状态尚未检查。",
            "打开此入口只进行导航，不代表执行授权。",
        )
    status = _module_status(snapshot, feature.module_id)
    if status is None:
        return (feature.description, "模块状态未知或无法读取。", "打开此入口不会改变权限。")

    dependencies = _bool_label(status.dependencies_available, yes="可导入", no="不可用")
    platform_label = _PLATFORM_LABELS.get(status.platform_support, "平台状态未知")
    permission_label = _PERMISSION_LABELS.get(status.permission_configured, "授权状态未知")
    execution_label = _EXECUTION_LABELS.get(status.can_execute, "执行状态未知")
    lines = [
        feature.description,
        f"功能模块：{'已安装' if status.present is True else '未安装' if status.present is False else '状态未知'}；"
        f"依赖：{dependencies}；平台：{platform_label}。",
    ]
    skill_map = {item.skill_id: item for item in snapshot.skills}
    if feature.skill_ids:
        lines.append("技能状态：" + "；".join(
            _skill_label(skill_id, skill_map.get(skill_id)) for skill_id in feature.skill_ids
        ))
    else:
        lines.append("技能状态：此入口本身不直接调用执行技能。")
    lines.extend((f"授权：{permission_label}。", f"执行状态：{execution_label}。"))
    reasons = _unavailable_reasons(snapshot, feature, status)
    if reasons:
        lines.append("当前不可用原因：" + "；".join(reasons) + "。")
    else:
        lines.append("当前不可用原因：未发现明确阻止项；操作时仍以原服务复核结果为准。")
    lines.append("导航不会修改系统权限，也不会绕过技能、审批或目标检查。")
    return tuple(lines)


def _module_status(snapshot: DiagnosticSnapshot | None, module_id: str) -> ModuleStatus | None:
    if snapshot is None:
        return None
    return next((item for item in snapshot.modules if item.module_id == module_id), None)


def _unavailable_reasons(
    snapshot: DiagnosticSnapshot | None, feature: NavigationFeature, status: ModuleStatus,
) -> list[str]:
    reasons: list[str] = []
    if status.present is False:
        reasons.append("功能模块代码未找到")
    elif status.present is None:
        reasons.append("功能安装状态未知")
    if status.dependencies_available is False:
        reasons.append("模块依赖无法导入")
    elif status.dependencies_available is None:
        reasons.append("模块依赖状态未知")
    if status.platform_support == "unsupported":
        reasons.append("当前平台不支持")
    elif status.platform_support == "unknown":
        reasons.append("当前平台支持状态未知")
    if snapshot is not None:
        skill_map = {item.skill_id: item for item in snapshot.skills}
        for skill_id in feature.skill_ids:
            skill = skill_map.get(skill_id)
            if skill is None or skill.registered is None or skill.enabled is None:
                reasons.append(f"技能 {skill_id} 状态未知")
            elif skill.registered is False:
                reasons.append(f"技能 {skill_id} 未登记")
            elif skill.enabled is False:
                reasons.append(f"技能 {skill_id} 已停用")
    if status.permission_configured == "not_configured":
        reasons.append("尚未配置可用授权")
    elif status.permission_configured == "unknown":
        reasons.append("授权配置状态未知")
    if status.can_execute == "blocked" and not reasons:
        reasons.append("当前执行条件不满足")
    elif status.can_execute == "unknown":
        reasons.append("当前状态未知")
    return list(dict.fromkeys(reasons))


def _skill_label(skill_id: str, status: SkillStatus | None) -> str:
    if status is None or status.registered is None or status.enabled is None:
        return f"{skill_id} 状态未知"
    if not status.registered:
        return f"{skill_id} 未登记"
    return f"{skill_id} {'已启用' if status.enabled else '已停用'}"


def _bool_label(value: bool | None, *, yes: str = "存在", no: str = "缺失") -> str:
    if value is None:
        return "未知"
    return yes if value else no
