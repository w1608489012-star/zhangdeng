import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../theme" as Theme

Item {
    id: root
    objectName: "homePage"
    signal navigate(string route)
    property string workspaceSummaryText: root.workspaceSummary()
    property string taskSummaryText: root.taskSummary()

    function safeWorkspaceName(value) {
        var text = String(value || "").trim()
        if (text.indexOf("/") >= 0 || text.indexOf("\\") >= 0) {
            text = text.replace(/\\/g, "/").split("/").pop()
        }
        return text || "已登记工作空间"
    }

    function quickEntryNote(route) {
        if (route === "workspace") {
            if (shell.sessionMode === "demo")
                return "演示空间只保存在内存中"
            return workspaceCore.enabled ? "继续查看当前隔离工作空间" : "工作空间页面可查看演示状态"
        }
        if (route === "files") {
            var fileLabReady = typeof fileSearch !== "undefined" && fileSearch.enabled
                && typeof fileRenamePreview !== "undefined" && fileRenamePreview.enabled
                && typeof fileTaskHistory !== "undefined" && fileTaskHistory.enabled
            return fileLabReady ? "本次合成文件实验可用；不执行重命名"
                : "仅文件隔离实验连接合成目录；当前未启用"
        }
        if (route === "device") {
            return shell.deviceEnabled ? shell.deviceStatusSummary
                : (shell.sessionMode === "demo" ? "演示模式不会自动采集设备数据"
                    : "当前会话未启用设备采样")
        }
        if (route === "settings")
            return "主题、密度与掌灯窗口快捷键可保存到 V2 专属偏好；不注册系统全局热键"
        return "打开现有页面查看当前状态"
    }

    function workspaceSummary() {
        if (shell.sessionMode === "demo")
            return "演示示例：" + safeWorkspaceName(shell.savedName) + " · 不代表已保存到用户数据。"
        if (!workspaceCore.enabled)
            return "当前工作空间尚未接入；没有可核实状态。"
        if (!workspaceCore.selectedId.length)
            return "尚无可核实状态。打开工作空间列表后选择一个空间继续。"
        if (!String(workspaceCore.savedName || "").trim().length)
            return "当前工作空间状态无法读取；草稿仍保留。"

        var name = safeWorkspaceName(workspaceCore.savedName)
        var selectedIsListed = false
        var workspaceRows = workspaceCore.workspaces
        for (var index = 0; index < workspaceRows.length; index++) {
            if (workspaceRows[index].workspace_id === workspaceCore.selectedId) {
                selectedIsListed = true
                break
            }
        }
        var status = "未保存修改"
        if (workspaceCore.stale && String(workspaceCore.status || "").indexOf("删除") >= 0)
            status = workspaceCore.dirty ? "工作空间已删除；草稿仍保留" : "工作空间已删除；需核查"
        else if (workspaceCore.stale)
            status = "版本冲突；草稿已保留"
        else if (String(workspaceCore.status || "").indexOf("失败") >= 0)
            status = workspaceCore.dirty ? "读取或保存失败；草稿仍保留" : "读取失败；当前状态需核查"
        else if (!selectedIsListed && !workspaceCore.selectedEnabled)
            status = "空间已停用；需重新读取核对"
        else if (!selectedIsListed)
            status = "空间尚未列入当前列表；需重新读取核对"
        else if (workspaceCore.dirty)
            status = "草稿未保存"
        else if (!workspaceCore.selectedEnabled)
            status = "空间已停用"
        else
            status = "没有未保存修改"
        return name + " · 编号 " + workspaceCore.selectedId.slice(0, 8)
            + " · 已保存版本 v" + workspaceCore.version + " · " + status
    }

    function taskSummary() {
        if (shell.sessionMode === "demo")
            return "演示示例：" + shell.homeRecentStatus + "（不是实际任务记录）。"
        if (!workspaceCore.enabled)
            return "尚未接入工作空间状态；没有可核实任务摘要。"
        if (!workspaceHistory.enabled)
            return "暂无已读取记录；当前模式尚未接入任务历史。"
        if (!workspaceCore.selectedId.length)
            return "当前未选择工作空间；暂无可核实任务摘要。"
        if (workspaceHistory.workspaceId !== workspaceCore.selectedId)
            return "暂无已读取记录；当前工作空间的历史尚未读取。"

        if (planPreview.enabled
                && planPreview.belongsToSelectedWorkspace
                && planPreview.lifecycle === "unknown")
            return "当前计划状态未知，需核查；取消结果未通过核验。"

        var rows = workspace