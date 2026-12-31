.pragma library

// Presentation-only labels for service-owned status messages. Business state,
// permissions and diagnostic records remain unchanged in their owning services.
function statusMessage(value) {
    let text = String(value || "")
    // Translate complete display labels, leaving real version numbers intact.
    if (text === "workspace") return "工作空间"
    if (text === "application") return "应用"
    const replacements = [
        [/临时隔离数据库|临时数据库|隔离数据库|隔离\s+SQLite/gi, "当前数据"],
        [/V1\s+PermissionService/gi, "本地权限服务"],
        [/V1\s+TaskService/gi, "本地任务服务"],
        [/V1\s+SQLite/gi, "本地数据"],
        [/掌灯\s+V2\b/gi, "掌灯"],
        [/V2\s+专属本地数据库|V2\s+本地数据区|掌灯\s+V2\s+独立/gi, "本地数据"],
        [/SQLite/gi, "本地数据"],
        [/SkillRegistry/gi, "技能清单"],
        [/LocalStore/gi, "本地数据服务"],
        [/TaskService/gi, "任务服务"],
        [/PermissionService/gi, "权限服务"],
        [/Bridge/gi, "服务"],
        [/QML/gi, "界面"],
        [/本批/g, "当前"],
        [/V1 资源上限/gi, "单次安全扫描上限"],
        [/文件大小必须是非负整数/g, "文件大小请输入非负数字（KB）"],
        [/64\s*KiB/gi, "约 66 KB"],
        [/1,000,000\s*字节/g, "约 1 MB"],
        [/UTF-8\s*字节/gi, "文字大小"],
        [/\b0\s*至\s*6\b/g, "周一至周日"],
        [/unknown_needs_review/gi, "结果待核对"],
        [/\b(?:HWND|PID)\b/gi, "窗口或进程标识"],
        [/UNKNOWN/gi, "结果待核对"],
        [/\bnot_started\b/gi, "尚未开始"],
        [/\bqueued\b/gi, "等待处理"],
        [/\bawaiting_approval\b/gi, "等待审批"],
        [/\bcompleted\b/gi, "已完成"],
        [/\bfailed\b/gi, "失败"],
        [/\bcancelled\b/gi, "已取消"],
        [/\bblocked\b/gi, "已阻断"],
        [/\brevoked\b/gi, "已撤销"],
        [/\bunavailable\b/gi, "当前不可用"],
        [/\bunresolved\b/gi, "尚未解决"],
        [/\bdisconnected\b/gi, "当前未连接"],
        [/\bread_failed\b/gi, "读取失败"],
        [/\bnot_authorized\b/gi, "尚未授权"],
        [/\brecord_event\b/gi, "本地活动记录"],
        [/只读核验/g, "刷新核对"],
        [/隔离实验/g, "临时测试"],
        [/合成目标/g, "示例目标"],
        [/合成应用/g, "示例应用"],
        [/合成目录/g, "示例目录"],
        [/合成窗口/g, "示例窗口"]
    ]
    for (let i = 0; i < replacements.length; ++i)
        text = text.replace(replacements[i][0], replacements[i][1])
    return text
}

function stateLabel(value) {
    const labels = {
        not_started: "尚未开始", queued: "等待处理", awaiting_approval: "等待审批",
        running: "正在运行", completed: "已完成", failed: "失败", cancelled: "已取消",
        blocked: "已阻断", revoked: "已撤销", not_authorized: "尚未授权",
        permission_denied: "权限未授予", unknown: "结果待核对",
        execution_unknown: "结果待核对", unknown_needs_review: "结果待核对",
        disconnected: "当前未连接", unavailable: "当前不可用",
        stale: "需要刷新核对", read_failed: "读取失败", partial: "部分完成",
        open: "待观察", monitoring: "观察中", resolved: "已解决（历史状态）"
    }
    const key = String(value || "unknown")
    return Object.prototype.hasOwnProperty.call(labels, key) ? labels[key] : "结果待核对"
}

function byteSize(value) {
    const bytes = Number(value)
    if (!isFinite(bytes) || bytes < 0)
        return "大小待核对"
    if (bytes === 0)
        return "0 KB"
    if (bytes < 1000)
        return "不足 1 KB"
    if (bytes < 1000000)
        return "约 " + (bytes / 1000).toFixed(bytes < 10000 ? 1 : 0) + " KB"
    return "约 " + (bytes / 1000000).toFixed(bytes < 10000000 ? 1 : 0) + " MB"
}
