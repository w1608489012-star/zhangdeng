"""Two concrete, offline workflow examples composed from built-in steps."""

from __future__ import annotations

from typing import Any


def device_health_example() -> tuple[str, str, dict[str, Any]]:
    return (
        "设备健康巡查",
        "读取最近有效状态、汇总本地健康记录，并在界面留下摘要。",
        {
            "on_failure": "stop",
            "steps": [
                {"id": "device", "type": "device_status"},
                {"id": "diagnostics", "type": "diagnostic_summary"},
                {"id": "summary", "type": "execution_summary"},
            ],
        },
    )


def local_health_followup_example() -> tuple[str, str, dict[str, Any]]:
    return (
        "健康巡查并记录本地跟进",
        "读取设备状态与本地趋势，保存一条明确的本地事件，再生成执行摘要。",
        {
            "on_failure": "stop",
            "steps": [
                {"id": "device", "type": "device_status"},
                {"id": "diagnostics", "type": "diagnostic_summary"},
                {"id": "followup", "type": "record_event", "title": "健康巡查已执行",
                 "note": "本地规则巡查完成；请结合诊断摘要查看数据来源与缺失情况。"},
                {"id": "summary", "type": "execution_summary"},
            ],
        },
    )


def workspace_review_example(workspace_id: str) -> tuple[str, str, dict[str, Any]]:
    return (
        "检查后审批启动工作空间",
        "检查已保存配置与底层授权；展示完整路径计划，得到本次审批后调用原工作空间执行关口。",
        {
            "on_failure": "stop",
            "steps": [
                {"id": "workspace", "type": "workspace_check", "workspace_id": workspace_id},
                {"id": "targets", "type": "authorized_targets_check", "workspace_id": workspace_id},
                {"id": "approve", "type": "approval", "workspace_id": workspace_id,
                 "prompt": "核对完整目标与权限后，是否启动该工作空间？"},
                {"id": "launch", "type": "workspace_launch", "workspace_id": workspace_id},
                {"id": "summary", "type": "execution_summary"},
            ],
        },
    )
