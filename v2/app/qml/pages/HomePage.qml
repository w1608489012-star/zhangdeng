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

        var rows = workspaceHistory.runs
        if (rows.length === 0) {
            if (workspaceHistory.status.indexOf("没有任务记录") >= 0)
                return "当前工作空间暂无任务记录。"
            return "当前工作空间暂无可核实的已读取记录。"
        }

        var latest = rows[0]
        if (latest.consistency === "unknown" || latest.run_state === "unknown"
                || latest.task_state === "unknown")
            return "最近一条任务记录需核查；没有确认其执行结果。"
        if (latest.run_state === "awaiting_authorization")
            return "最近一条计划等待授权；当前未授权、未执行。"
        if (latest.run_state === "cancelled") {
            if (workspaceHistory.hasSelection
                    && workspaceHistory.detailIsLatestForCurrentWorkspace) {
                if (workspaceHistory.detailConsistency === "verified_cancelled")
                    return "最近一条计划已核验取消；只确认记录一致，不推断实际影响已撤销。"
                if (workspaceHistory.detailConsistency === "unknown")
                    return "最近一条记录详情需核查；未确认取消结果。"
                if (workspaceHistory.detailConsistency === "consistent_cancelled_unverified")
                    return "取消记录未能核验实际未执行；需核查。"
            }
            return "记录显示已取消；详情尚未完成核对。"
        }
        return "最近一条记录：" + safeHistoryStatus(latest.status_text)
    }

    function safeHistoryStatus(value) {
        return String(value || "")
            .replace(/task\/run/gi, "任务与计划")
            .replace(/SQLite/gi, "临时数据库")
            .replace(/V1/gi, "本地服务")
    }

    ListModel {
        id: quickEntries
        ListElement { route: "workspace"; label: "工作空间"; note: "查看并整理工作空间" }
        ListElement { route: "files"; label: "文件工具"; note: "尚未接入" }
        ListElement { route: "device"; label: "设备监测"; note: "尚未接入" }
        ListElement { route: "settings"; label: "设置与状态"; note: "尚未接入" }
    }

    ScrollView {
        id: scroll
        anchors.fill: parent
        clip: true
        contentWidth: availableWidth
        ColumnLayout {
            width: scroll.availableWidth
            spacing: 16

            RowLayout {
                Layout.fillWidth: true
                Layout.leftMargin: 28
                Layout.rightMargin: 28
                Layout.topMargin: 22
                spacing: 10
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 5
                    Label {
                        text: "本机工作台"
                        color: Theme.Palette.textPrimary
                        font.pixelSize: 27
                        font.weight: Font.Bold
                    }
                    Label {
                        text: "查看当前会话状态，或继续整理工作空间。"
                        color: Theme.Palette.textMuted
                        font.pixelSize: 13
                        wrapMode: Text.Wrap
                        Layout.fillWidth: true
                    }
                }
                Rectangle {
                    objectName: "homeSessionModeBadge"
                    radius: 10
                    color: Theme.Palette.surfaceInfo
                    implicitWidth: homeSessionMode.implicitWidth + 20
                    implicitHeight: 32
                    Label {
                        id: homeSessionMode
                        objectName: "homeSessionMode"
                        anchors.centerIn: parent
                        text: shell.modeLabel
                        color: Theme.Palette.infoText
                        font.pixelSize: 10
                        font.weight: Font.DemiBold
                    }
                }
            }

            StatusNotice {
                objectName: "homeSessionNotice"
                Layout.fillWidth: true
                Layout.leftMargin: 28
                Layout.rightMargin: 28
                text: shell.modeNotice
            }

            SectionCard {
                objectName: "homeWorkspaceCard"
                Layout.fillWidth: true
                Layout.leftMargin: 28
                Layout.rightMargin: 28
                title: "继续工作"
                subtitle: shell.sessionMode === "demo"
                    ? "以下为空间示例，不代表真实用户数据。"
                    : "状态来自当前隔离会话；这里仅读取已在页面中缓存的内容。"
                Label {
                    objectName: "homeWorkspaceSummary"
                    Layout.fillWidth: true
                    text: root.workspaceSummaryText
                    color: workspaceCore.stale ? Theme.Palette.warningStatus : Theme.Palette.textPrimary
                    font.pixelSize: 12
                    wrapMode: Text.Wrap
                }
                Button {
                    objectName: "homeContinueWorkspace"
                    text: shell.sessionMode === "demo" ? "查看演示空间"
                        : workspaceCore.selectedId.length > 0 ? "继续当前工作空间" : "打开工作空间列表"
                    onClicked: root.navigate("workspace")
                }
            }

            GridLayout {
                Layout.fillWidth: true
                Layout.leftMargin: 28
                Layout.rightMargin: 28
                columns: width >= 820 ? 2 : 1
                columnSpacing: 16
                rowSpacing: 16
                SectionCard {
                    Layout.fillWidth: true
                    title: "设备状态"
                    subtitle: shell.deviceEnabled
                        ? "本次隔离实验 · 显式开始后读取本机指标"
                        : "默认演示及其它实验不会自动采样"
                    Label {
                        objectName: "homeDeviceSummary"
                        text: shell.deviceEnabled
                            ? shell.deviceStatusSummary
                            : shell.sessionMode === "demo"
                                ? "演示示例：" + shell.homeDeviceStatus
                                : "当前模式未启用设备采样。"
                        color: shell.deviceState === "failed"
                            ? Theme.Palette.warningStatus : Theme.Palette.dataText
                        font.pixelSize: 13
                        wrapMode: Text.Wrap
                        Layout.fillWidth: true
                    }
                    Label {
                        objectName: "homeDeviceMetrics"
                        text: shell.deviceEnabled && shell.deviceSampleCount > 0
                            ? "CPU " + shell.deviceCpuText + " · 内存 " + shell.deviceMemoryText
                            : shell.deviceEnabled
                                ? "CPU、内存与供电状态等待用户开始监测。"
                                : "CPU、内存与设备趋势：尚未采样"
                        color: Theme.Palette.metricMuted
                        font.pixelSize: 11
                        wrapMode: Text.Wrap
                        Layout.fillWidth: true
                    }
                    Button {
                        objectName: "homeOpenDevice"
                        text: "查看设备与档案"
                        onClicked: root.navigate("device")
                    }
                }
                SectionCard {
                    Layout.fillWidth: true
                    title: "运行概览"
                    subtitle: "真实执行功能尚未接入"
                    Label {
                        objectName: "homeRunSummary"
                        text: shell.sessionMode === "demo"
                            ? "演示示例：" + shell.homeRunStatus
                            : "当前没有真实任务执行器。"
                        color: Theme.Palette.dataText
                        font.pixelSize: 13
                        wrapMode: Text.Wrap
                        Layout.fillWidth: true
                    }
                    Label {
                        text: "任务计数与执行趋势：尚未接入"
                        color: Theme.Palette.metricMuted
                        font.pixelSize: 11
                        wrapMode: Text.Wrap
                        Layout.fillWidth: true
                    }
                }
            }

            SectionCard {
                Layout.fillWidth: true
                Layout.leftMargin: 28
                Layout.rightMargin: 28
                title: "常用入口"
                subtitle: "尚未接入的功能会明确标注。"
                Flow {
                    Layout.fillWidth: true
                    spacing: 10
                    Repeater {
                        model: quickEntries
                        delegate: Button {
                            id: entry
                            required property string route
                            required property string label
                            required property string note
                            objectName: "quick_" + route
                            width: Math.min(implicitWidth, root.width - 90)
                            height: 76
                            padding: 12
                            contentItem: ColumnLayout {
                                spacing: 4
                                Label {
                                    text: entry.label
                                    color: Theme.Palette.cardInk
                                    font.pixelSize: 13
                                    font.weight: Font.DemiBold
                                }
                                Label {
                                    objectName: "quickNote_" + entry.route
                                    text: root.quickEntryNote(entry.route)
                                    color: Theme.Palette.quickText
                                    font.pixelSize: 10
                                    wrapMode: Text.Wrap
                                    Layout.fillWidth: true
                                }
                            }
                            background: Rectangle {
                                radius: 9
                                color: entry.hovered ? Theme.Palette.surfaceInfo : Theme.Palette.surface
                                border.color: entry.activeFocus ? Theme.Palette.focus : Theme.Palette.borderSoft
                                border.width: entry.activeFocus ? 2 : 1
                            }
                            onClicked: root.navigate(route)
                        }
                    }
                }
            }

            SectionCard {
                Layout.fillWidth: true
                Layout.leftMargin: 28
                Layout.rightMargin: 28
                Layout.bottomMargin: 24
                title: "近期任务摘要"
                subtitle: shell.sessionMode === "demo" ? "演示文字，不是实际任务记录。"
                    : "仅概括当前工作空间中已读取的记录；未核验状态会明确提示。"
                Label {
                    objectName: "homeTaskSummary"
                    Layout.fillWidth: true
                    text: root.taskSummaryText
                    color: root.taskSummaryText.indexOf("需核查") >= 0
                        || root.taskSummaryText.indexOf("未知") >= 0
                        ? Theme.Palette.warningStatus : Theme.Palette.dataMuted
                    font.pixelSize: 12
                    wrapMode: Text.Wrap
                }
            }

            SectionCard {
                objectName: "homeCoordinationSummaryCard"
                Layout.fillWidth: true
                Layout.leftMargin: 28
                Layout.rightMargin: 28
                Layout.bottomMargin: 24
                title: "本地关注与建议"
                subtitle: "只汇总已读取的本地事实；需用户主动刷新，不会自动执行建议。"
                Label {
                    objectName: "homeCoordinationSummary"
                    Layout.fillWidth: true
                    text: typeof scenarioInsight !== "undefined" && scenarioInsight
                        ? scenarioInsight.homeSummary : "情境与协调服务未连接；状态未知。"
                    color: typeof scenarioInsight !== "undefined" && scenarioInsight
                            && !scenarioInsight.snapshot.readable
                        ? Theme.Palette.warningStatus : Theme.Palette.textPrimary
                    wrapMode: Text.Wrap
                }
                Flow {
                    Layout.fillWidth: true
                    spacing: 8
                    Button {
                        objectName: "homeRefreshCoordination"
                        text: "刷新本地摘要"
                        enabled: typeof scenarioInsight !== "undefined" && scenarioInsight.enabled
                        onClicked: scenarioInsight.refresh()
                    }
                    Button {
                        objectName: "homeOpenCoordination"
                        text: "打开协调与洞察"
                        onClicked: root.navigate("coordination")
                    }
                }
            }
        }
    }
}

