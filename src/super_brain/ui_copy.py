"""Small presentation helpers for plain-language local UI copy."""

from __future__ import annotations

from collections.abc import Mapping
import re


_TASK_STATES = {
    "pending": "等待处理",
    "awaiting_authorization": "等待你确认",
    "running": "正在处理",
    "completed": "已完成",
    "failed": "未完成",
    "cancelled": "已取消",
    "deferred": "已暂缓",
    "queued": "等待处理",
    "claimed": "已开始处理",
    "unknown": "结果未知",
    "needs_review": "需要核实",
    "skipped": "未执行",
    "missed": "错过，未补执行",
    "expired": "已失效",
    "awaiting_confirmation": "等待你确认",
    "awaiting_approval": "等待你确认",
    "waiting_authorization": "等待授权",
    "waiting_approval": "等待你确认",
}
_SAFE_PERSONAL_ERROR_CATEGORIES = {
    "invalid_text": "内容格式无法安全保存，请检查后再试。",
    "invalid_note": "闪记内容格式不符合要求，请检查标题、标签和来源说明。",
    "invalid_query": "搜索词格式不符合要求，请检查后再搜索。",
    "note_too_large": "闪记内容超过允许大小，没有生成预览。",
    "note_limit": "闪记数量已达到上限；现有内容未删除。",
    "confirmation_required": "这项操作需要你在当前窗口明确确认。",
    "manual_action_required": "请从当前窗口手动启动这项操作。",
    "not_initialized": "私人资料库尚未建立；没有创建或修改内容。",
    "index_not_initialized": "正文索引尚未建立；没有返回正文。",
    "index_not_authorized": "正文读取没有获得单独授权；没有返回内容。",
    "index_stale": "搜索结果或授权已失效；没有打开文件位置。",
    "directory_changed": "授权目录状态已变化；本次操作已停止。",
    "source_changed": "文件状态已变化或无法核实；没有打开文件位置。",
    "file_changed": "文件状态已变化或无法核实；本次读取已停止。",
    "unsupported_directory": "此目录类型暂不支持建立本地正文索引。",
    "network_path": "网络共享路径暂不支持此操作。",
    "path_escape": "目标超出已授权目录；本次操作已拒绝。",
}
_SAFE_REASON_LABELS = {
    "verified_power_state_change": "已核实的供电变化",
    "two_fresh_normal_samples": "连续有效样本显示状态恢复",
    "ownership_lost": "任务状态需要重新核实",
    "resource_recovered_requeued": "设备状态恢复后重新排入",
    "device_unknown": "设备状态暂时无法确认",
    "summary_generation_failed": "摘要未能生成",
    "maintenance_job_created": "本地只读摘要已加入队列",
    "scheduler_wait": "正在等待可执行条件",
    "queue_entry_missing": "任务记录当前无法读取",
    "job_not_queued": "任务当前不在可执行队列中",
    "coordinator_settings_missing": "任务协调状态无法核实",
    "wait_condition_expired": "等待条件已失效，任务不会执行",
    "resource_declaration_invalid": "任务信息需要人工核实",
}
_SKILL_LABELS = {
    "app.launch": "启动已登记应用",
    "filesystem.search": "搜索已授权目录",
    "filesystem.rename": "按确认计划重命名",
    "filesystem.open_directory": "打开已授权目录",
    "workspace.launch": "打开已确认的工作空间",
    "desktop.window.switch": "切换到已确认的窗口",
    "automation.rules": "管理本地自动化规则",
    "workflow.engine": "运行本地工作流",
    "clipboard.transform_text": "处理本次选中的文本",
}


def safe_error_message(
    action: str,
    error: BaseException | None = None,
    *,
    uncertain: bool = False,
) -> str:
    """Return a local, plain-language message without echoing exception details."""
    action = str(action or "操作").strip() or "操作"
    if uncertain:
        return f"{action}结果尚未确认。请勿重复提交；先查看本页任务记录并核对当前状态。"

    category = getattr(error, "category", None)
    if isinstance(category, str) and category in _SAFE_PERSONAL_ERROR_CATEGORIES:
        return f"{action}未完成。{_SAFE_PERSONAL_ERROR_CATEGORIES[category]}"
    if isinstance(category, str) and category.startswith(("database_", "index_")):
        return f"{action}未完成。私人资料或授权状态暂时无法核实；没有把未知状态当成成功。"
    if isinstance(category, str) and category in {"file_permission", "authorization_busy"}:
        return f"{action}未完成。文件授权或目标状态已变化；请重新核对授权后再操作。"
    if isinstance(category, str) and category in {"file_open", "file_path_unknown", "reparse_or_directory"}:
        return f"{action}未完成。文件无法通过安全检查；没有打开原件。"
    if isinstance(error, PermissionError):
        return f"{action}未完成。请重新查看目标和当前授权；未确认前不要继续。"
    if isinstance(error, (ValueError, TypeError)):
        return f"{action}未完成。请检查所选内容或输入，并确认当前状态后再操作。"
    return f"{action}未完成。请先核对当前状态或任务记录，确认是否已生效后再决定下一步。"


def state_label(value: object, labels: Mapping[str, str], fallback: str = "需要核对") -> str:
    """Translate a known persisted state; never display an unknown internal code."""
    key = str(value) if value is not None else ""
    return labels.get(key, fallback)


def task_state_label(value: object, fallback: str = "需要核对") -> str:
    return state_label(value, _TASK_STATES, fallback)


def reason_label(value: object, fallback: str = "原因需在详细记录中核对") -> str:
    """Translate known reason codes and retain already localized explanations."""
    if value is None or value == "":
        return "原因尚未记录"
    text = str(value).strip()
    if text in _SAFE_REASON_LABELS:
        return _SAFE_REASON_LABELS[text]
    if any("\u3400" <= char <= "\u9fff" for char in text):
        if (text.startswith("技能已停用：") or len(text) > 400 or "\n" in text
                or "{" in text or "}" in text
                or re.search(r"(?:[A-Za-z]:[\\/]|\\\\|[A-Za-z_][A-Za-z0-9_]*\.[A-Za-z0-9_.]+|SQLITE_[A-Z0-9_]+|WinError\s+\d+)", text)):
            return fallback
        return text
    return fallback


def skill_label(value: object, fallback: str = "其他本地操作") -> str:
    return _SKILL_LABELS.get(str(value), fallback)


def decision_label(value: object, fallback: str = "待核对") -> str:
    return {
        "approved": "已确认",
        "allow": "允许",
        "allowed": "允许",
        "denied": "未获授权",
        "reject": "已拒绝",
        "rejected": "已拒绝",
        "cancelled": "已取消",
        "none": "尚未确认",
        "unknown": "结果未知",
    }.get(str(value), fallback)


def event_label(value: object, fallback: str = "状态已更新") -> str:
    return {
        "manual_run_requested": "已提交手动运行请求",
        "scheduled_run_queued": "已加入计划运行队列",
        "verified_device_event_queued": "已加入设备事件处理队列",
        "run_claimed": "已开始处理",
        "run_completed": "本次运行已完成",
        "run_failed": "本次运行未完成",
        "run_cancelled": "本次运行已取消",
        "file_search_requested": "已提交文件搜索请求",
        "file_search_queued": "已加入搜索队列",
        "file_search_completed": "文件搜索已结束",
        "file_search_failed": "文件搜索未完成",
        "file_plan_declined": "已取消文件计划",
        "file_plan_cancelled_before_execution": "已取消文件计划",
        "execution_approved_waiting": "已确认并等待处理",
        "user_cancelled": "已取消",
    }.get(str(value), fallback)
