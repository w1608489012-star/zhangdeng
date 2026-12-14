import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../theme" as Theme

Item {
    id: root
    objectName: "homePage"
    readonly property bool productSession: typeof shell !== "undefined" && shell.sessionMode === "product"
    readonly property bool dashboardWideLayout: width >= 1040
    Accessible.name: "本机工作台"
    signal navigate(string route)
    signal navigateFavorite(string route, string kind, string token)
    readonly property var workspaceCoreState:
        (typeof workspaceCore !== "undefined" && workspaceCore !== null) ? workspaceCore : ({
            enabled: false, selectedId: "", savedName: "", workspaces: [], stale: false,
            status: "工作空间服务未连接。", dirty: false, selectedEnabled: false, version: 0
        })
    readonly property var workspaceHistoryState:
        (typeof workspaceHistory !== "undefined" && workspaceHistory !== null) ? workspaceHistory : ({
            enabled: false, workspaceId: "", runs: [], status: "任务历史服务未连接。",
            hasSelection: false, detailIsLatestForCurrentWorkspace: false, detailConsistency: "unknown"
        })
    readonly property var planPreviewState:
        (typeof planPreview !== "undefined" && planPreview !== null) ? planPreview : ({
            enabled: false, belongsToSelectedWorkspace: false, lifecycle: "unavailable"
        })
    readonly property var scenarioInsightState:
        (typeof scenarioInsight !== "undefined" && scenarioInsight !== null) ? scenarioInsight : ({
            enabled: false, homeSummary: "情境与协调服务未连接；状态未知。",
            snapshot: ({ readable: false }), refresh: function() { return false }
        })
    readonly property var favoriteRows: (typeof favoritesStore !== "undefined" && favoritesStore)
        ? favoritesStore.entries : []
    property string workspaceSummaryText: root.workspaceSummary()
    property string taskSummaryText: root.taskSummary()

    function safeWorkspaceName(value) {
        var text = String(value || "").trim()
        if (text.indexOf("/") >= 0 || text.indexOf("\\") >= 0) {
            text = text.replace(/\\/g, "/").split("/").pop()
        }
        return text || "已登记工作空间"
    }

    function workspaceSummary() {
        if (shell.sessionMode === "demo")
            return "演示示例：" + safeWorkspaceName(shell.savedName) + " · 不代表已保存到用户数据。"
        if (!workspaceCoreState.enabled)
            return "当前工作空间尚未接入；没有可核实状态。"
        if (!workspaceCoreState.selectedId.length)
            return "尚无可核实状态。打开工作空间列表后选择一个空间继续。"
        if (!String(workspaceCoreState.savedName || "").trim().length)
            return "当前工作空间状态无法读取；草稿仍保留。"

        var name = safeWorkspaceName(workspaceCoreState.savedName)
        var selectedIsListed = false
        var workspaceRows = workspaceCoreState.workspaces
        for (var index = 0; index < workspaceRows.length; index++) {
            if (workspaceRows[index].workspace_id === workspaceCoreState.selectedId) {
                selectedIsListed = true
                break
            }
        }
        var status = "未保存修改"
        if (workspaceCoreState.stale && String(workspaceCoreState.status || "").indexOf("删除") >= 0)
            status = workspaceCoreState.dirty ? "工作空间已删除；草稿仍保留" : "工作空间已删除；需核查"
        else if (workspaceCoreState.stale)
            status = "版本冲突；草稿已保留"
        else if (String(workspaceCoreState.status || "").indexOf("失败") >= 0)
            status = workspaceCoreState.dirty ? "读取或保存失败；草稿仍保留" : "读取失败；当前状态需核查"
        else if (!selectedIsListed && !workspaceCoreState.selectedEnabled)
            status = "空间已停用；需重新读取核对"
        else if (!selectedIsListed)
            status = "空间尚未列入当前列表；需重新读取核对"
        else if (workspaceCoreState.dirty)
            status = "草稿未保存"
        else if (!workspaceCoreState.selectedEnabled)
            status = "空间已停用"
        else
            status = "没有未保存修改"
        return name + " · 编号 " + workspaceCoreState.selectedId.slice(0, 8)
            + " · 已保存版本 v" + workspaceCoreState.version + " · " + status
    }

    function taskSummary() {
        if (shell.sessionMode === "demo")
            return "演示示例：" + shell.homeRecentStatus + "（不是实际任务记录）。"
        if (!workspaceCoreState.enabled)
            return "尚未接入工作空间状态；没有可核实任务摘要。"
        if (!workspaceHistoryState.enabled)
            return "暂无已读取记录；当前模式尚未接入任务历史。"
        if (!workspaceCoreState.selectedId.length)
            return "当前未选择工作空间；暂无可核实任务摘要。"
        if (workspaceHistoryState.workspaceId !== workspaceCoreState.selectedId)
            return "暂无已读取记录；当前工作空间的历史尚未读取。"

        if (planPreviewState.enabled
                && planPreviewState.belongsToSelectedWorkspace
                && planPreviewState.lifecycle === "unknown")
            return "当前计划状态未知，需核查；取消结果未通过核验。"

        var rows = workspaceHistoryState.runs
        if (rows.length === 0) {
            if (workspaceHistoryState.status.indexOf("没有任务记录") >= 0)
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
            if (workspaceHistoryState.hasSelection
                    && workspaceHistoryState.detailIsLatestForCurrentWorkspace) {
                if (workspaceHistoryState.detailConsistency === "verified_cancelled")
                    return "最近一条计划已核验取消；只确认记录一致，不推断实际影响已撤销。"
                if (workspaceHistoryState.detailConsistency === "unknown")
                    return "最近一条记录详情需核查；未确认取消结果。"
                if (workspaceHistoryState.detailConsistency === "consistent_cancelled_unverified")
                    return "取消记录未能核验实际未执行；需核查。"
            }
            return "记录显示已取消；详情尚未完成核对。"
        }
        return "最近一条记录：" + safeHistoryStatus(latest.status_text)
    }

    function safeHistoryStatus(value) {
        return String(value || "")
            .replace(/task\/run/gi, "任务与计划")
            .replace(/SQLite/gi, root.productSession ? "本地数据" : "临时数据")
            .replace(/V1/gi, "本地服务")
    }

    function refreshHomeHistory() {
        const currentShell = typeof shell === "undefined" ? null : shell
        const currentWorkspace = typeof workspaceCore === "undefined" ? null : workspaceCore
        const currentHistory = typeof workspaceHistory === "undefined" ? null : workspaceHistory
        if (!currentShell || currentShell.sessionMode === "demo"
                || !currentWorkspace || currentWorkspace.enabled !== true
                || !currentHistory || currentHistory.enabled !== true)
            return false
        const workspaceId = String(currentWorkspace.selectedId || "")
        if (!workspaceId || typeof currentHistory.refreshForWorkspace !== "function")
            return false
        currentHistory.refreshForWorkspace(workspaceId)
        return true
    }

    Component.onCompleted: Qt.callLater(function() { root.refreshHomeHistory() })

    ScrollView {
        id: scroll
        anchors.fill: parent
        clip: true
        contentWidth: availableWidth
        GridLayout {
            width: scroll.availableWidth
            columns: root.dashboardWideLayout ? 2 : 1
            columnSpacing: Theme.Palette.contentSpacing
            rowSpacing: Theme.Palette.contentSpacing

            StatusNotice {
                objectName: "homeSessionNotice"
                visible: false
                Layout.columnSpan: root.dashboardWideLayout ? 2 : 1
                Layout.fillWidth: true
                Layout.leftMargin: Theme.Metrics.pageInset(root.width)
                Layout.rightMargin: Theme.Metrics.pageInset(root.width)
                Layout.topMargin: Theme.Metrics.space3
                text: shell.modeNotice
            }

            Rectangle {
                objectName: "homeWorkspaceCard"
                Layout.fillWidth: true
                Layout.row: 0
                Layout.column: 0
                Layout.columnSpan: root.dashboardWideLayout ? 2 : 1
                Layout.leftMargin: Theme.Metrics.pageInset(root.width)
                Layout.rightMargin: Theme.Metrics.pageInset(root.width)
                Layout.topMargin: Theme.Metrics.space3
                Layout.preferredHeight: 68
                radius: Theme.Metrics.cardRadius
                color: Theme.Palette.surface
                border.color: Theme.Palette.borderSoft
                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 16
                    anchors.rightMargin: 14
                    anchors.topMargin: 8
                    anchors.bottomMargin: 8
                    Layout.fillWidth: true
                    spacing: Theme.Palette.gap2
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 1
                        Label {
                            text: "继续工作"
                            color: Theme.Palette.textPrimary
                            font.family: Theme.Palette.fontFamily
                            font.pixelSize: Theme.Metrics.bodyText
                            font.weight: Font.DemiBold
                        }
                        Label {
                            objectName: "homeWorkspaceSummary"
                            text: root.workspaceSummaryText
                            color: workspaceCoreState.stale ? Theme.Palette.warningStatus : Theme.Palette.textMuted
                            font.family: Theme.Palette.fontFamily
                            font.pixelSize: Theme.Metrics.secondaryText
                            elide: Text.ElideRight
                            Layout.fillWidth: true
                            Accessible.name: root.workspaceSummaryText
                        }
                    }
                    ZDButton {
                        objectName: "homeContinueWorkspace"
                        tone: "primary"
                        text: shell.sessionMode === "demo" ? "查看演示空间"
                            : workspaceCoreState.selectedId.length > 0 ? "继续当前工作空间" : "打开工作空间列表"
                        onClicked: root.navigate("workspace")
                    }
                }
            }

            SectionCard {
                objectName: "homeFourDimensionalPocket"
                Layout.fillWidth: true
                Layout.preferredWidth: root.dashboardWideLayout
                    ? Math.max(560, root.width - 420) : root.width
                Layout.minimumWidth: root.dashboardWideLayout ? 560 : 0
                Layout.row: 1
                Layout.column: 0
                Layout.leftMargin: Theme.Metrics.pageInset(root.width)
                Layout.rightMargin: Theme.Metrics.pageInset(root.width)
                title: "四次元口袋"
                subtitle: "快速进入常用工作领域。导航不代替授权或启动确认。"
                Item {
                    Layout.fillWidth: true
                    implicitHeight: homePocketGrid.implicitHeight
                    GridLayout {
                        id: homePocketGrid
                        objectName: "homePocketGrid"
                        anchors.horizontalCenter: parent.horizontalCenter
                        width: Math.min(540, parent.width)
                        columns: 3
                        columnSpacing: 8
                        rowSpacing: 8

                        Item { Layout.row: 0; Layout.column: 0; Layout.preferredWidth: 172; Layout.preferredHeight: 64 }
                        ZDButton {
                            id: pocketWorkButton
                            objectName: "homePocketWork"
                            text: "工作空间"
                            tone: "quiet"
                            Layout.row: 0; Layout.column: 1
                            Layout.preferredWidth: 172; Layout.preferredHeight: 64
                            contentItem: RowLayout {
                                spacing: 7
                                ZDIcon { name: "workspace"; Layout.preferredWidth: 20; Layout.preferredHeight: 20; ink: Theme.Palette.textIcon }
                                ColumnLayout { spacing: 1
                                    Label { text: "工作空间"; color: Theme.Palette.textPrimary; font.pixelSize: Theme.Metrics.secondaryText; font.weight: Font.DemiBold }
                                    Label { text: "继续与管理"; color: Theme.Palette.textMuted; font.pixelSize: Theme.Metrics.metadataText }
                                }
                            }
                            onClicked: root.navigate("workspace")
                        }
                        Item { Layout.row: 0; Layout.column: 2; Layout.preferredWidth: 172; Layout.preferredHeight: 64 }

                        ZDButton {
                            id: pocketKnowledgeButton
                            objectName: "homePocketKnowledge"
                            text: "资料与技能"
                            tone: "quiet"
                            Layout.row: 1; Layout.column: 0
                            Layout.preferredWidth: 172; Layout.preferredHeight: 64
                            contentItem: RowLayout {
                                spacing: 7
                                ZDIcon { name: "knowledge"; Layout.preferredWidth: 20; Layout.preferredHeight: 20; ink: Theme.Palette.textIcon }
                                ColumnLayout { spacing: 1
                                    Label { text: "资料与技能"; color: Theme.Palette.textPrimary; font.pixelSize: Theme.Metrics.secondaryText; font.weight: Font.DemiBold }
                                    Label { text: "闪记与本地资料"; color: Theme.Palette.textMuted; font.pixelSize: Theme.Metrics.metadataText; elide: Text.ElideRight }
                                }
                            }
                            onClicked: root.navigate("personal-knowledge")
                        }
                        Item {
                            objectName: "homePocketCenter"
                            Accessible.ignored: true
                            Layout.row: 1; Layout.column: 1
                            Layout.preferredWidth: 150; Layout.preferredHeight: 150
                            Layout.alignment: Qt.AlignCenter
                            clip: false

                            Canvas {
                                id: pocketIllustration
                                objectName: "homePocketIllustration"
                                anchors.fill: parent
                                antialiasing: true
                                Accessible.ignored: true

                                function drawTool(context, centerX, centerY, angle) {
                                    context.save()
                                    context.translate(centerX, centerY)
                                    context.rotate(angle * Math.PI / 180)
                                    context.beginPath()
                                    context.moveTo(-6, -17)
                                    context.quadraticCurveTo(-8, -17, -8, -14)
                                    context.lineTo(-8, 10)
                                    context.quadraticCurveTo(-8, 14, -4, 14)
                                    context.lineTo(4, 14)
                                    context.quadraticCurveTo(8, 14, 8, 10)
                                    context.lineTo(8, -14)
                                    context.quadraticCurveTo(8, -17, 5, -17)
                                    context.closePath()
                                    context.fillStyle = Theme.Palette.surface
                                    context.strokeStyle = Theme.Palette.primary
                                    context.lineWidth = 1.5
                                    context.fill()
                                    context.stroke()
                                    context.beginPath()
                                    context.moveTo(-4, -7)
                                    context.lineTo(4, -7)
                                    context.moveTo(-4, -2)
                                    context.lineTo(4, -2)
                                    context.stroke()
                                    context.restore()
                                }

                                onPaint: {
                                    const ctx = getContext("2d")
                                    ctx.reset()
                                    ctx.lineCap = "round"
                                    ctx.lineJoin = "round"
                                    ctx.scale(width / 96, height / 96)

                                    ctx.save()
                                    ctx.globalAlpha = 0.30
                                    ctx.strokeStyle = Theme.Palette.primary
                                    ctx.lineWidth = 1.2
                                    ctx.beginPath()
                                    ctx.ellipse(48, 48, 43, 39, -0.12, 0, Math.PI * 2)
                                    ctx.stroke()
                                    ctx.restore()

                                    drawTool(ctx, 30, 39, -12)
                                    drawTool(ctx, 66, 38, 12)

                                    ctx.beginPath()
                                    ctx.moveTo(14, 50)
                                    ctx.lineTo(82, 50)
                                    ctx.lineTo(82, 58)
                                    ctx.bezierCurveTo(82, 75, 67, 88, 48, 88)
                                    ctx.bezierCurveTo(29, 88, 14, 75, 14, 58)
                                    ctx.closePath()
                                    ctx.fillStyle = Theme.Palette.surfaceAccentSoft
                                    ctx.strokeStyle = Theme.Palette.primary
                                    ctx.lineWidth = 1.8
                                    ctx.fill()
                                    ctx.stroke()

                                    ctx.beginPath()
                                    ctx.moveTo(15, 57)
                                    ctx.lineTo(81, 57)
                                    ctx.strokeStyle = Theme.Palette.primary
                                    ctx.lineWidth = 1.5
                                    ctx.stroke()

                                    ctx.beginPath()
                                    ctx.moveTo(34, 49)
                                    ctx.lineTo(62, 49)
                                    ctx.quadraticCurveTo(64, 49, 64, 51)
                                    ctx.quadraticCurveTo(64, 53, 62, 53)
                                    ctx.lineTo(34, 53)
                                    ctx.quadraticCurveTo(32, 53, 32, 51)
                                    ctx.quadraticCurveTo(32, 49, 34, 49)
                                    ctx.closePath()
                                    ctx.fillStyle = Theme.Palette.brandRed
                                    ctx.fill()

                                    ctx.beginPath()
                                    ctx.moveTo(82, 10)
                                    ctx.lineTo(84, 16)
                                    ctx.lineTo(90, 18)
                                    ctx.lineTo(84, 20)
                                    ctx.lineTo(82, 26)
                                    ctx.lineTo(80, 20)
                                    ctx.lineTo(74, 18)
                                    ctx.lineTo(80, 16)
                                    ctx.closePath()
                                    ctx.fillStyle = Theme.Palette.brandGold
                                    ctx.fill()
                                }
                            }

                            Connections {
                                target: Theme.Palette
                                function onThemeModeChanged() { pocketIllustration.requestPaint() }
                                function onDensityModeChanged() { pocketIllustration.requestPaint() }
                            }

                            ZDLampMark {
                                anchors.centerIn: parent
                                width: 30
                                height: 30
                            }
                        }
                        ZDButton {
                            id: pocketAutomationButton
                            objectName: "homePocketAutomation"
                            text: "自动化与工作流"
                            tone: "quiet"
                            Layout.row: 1; Layout.column: 2
                            Layout.preferredWidth: 172; Layout.preferredHeight: 64
                            contentItem: RowLayout {
                                spacing: 7
                                ZDIcon { name: "automation"; Layout.preferredWidth: 20; Layout.preferredHeight: 20; ink: Theme.Palette.textIcon }
                                ColumnLayout { spacing: 1
                                    Label { text: "自动化"; color: Theme.Palette.textPrimary; font.pixelSize: Theme.Metrics.secondaryText; font.weight: Font.DemiBold }
                                    Label { text: "规则与工作流"; color: Theme.Palette.textMuted; font.pixelSize: Theme.Metrics.metadataText }
                                }
                            }
                            onClicked: root.navigate("automation")
                        }

                        Item { Layout.row: 2; Layout.column: 0; Layout.preferredWidth: 172; Layout.preferredHeight: 64 }
                        ZDButton {
                            id: pocketToolsButton
                            objectName: "homePocketTools"
                            text: "设备与协同"
                            tone: "quiet"
                            Layout.row: 2; Layout.column: 1
                            Layout.preferredWidth: 172; Layout.preferredHeight: 64
                            contentItem: RowLayout {
                                spacing: 7
                                ZDIcon { name: "device"; Layout.preferredWidth: 20; Layout.preferredHeight: 20; ink: Theme.Palette.textIcon }
                                ColumnLayout { spacing: 1
                                    Label { text: "设备与协同"; color: Theme.Palette.textPrimary; font.pixelSize: Theme.Metrics.secondaryText; font.weight: Font.DemiBold }
                                    Label { text: "状态与本地洞察"; color: Theme.Palette.textMuted; font.pixelSize: Theme.Metrics.metadataText; elide: Text.ElideRight }
                                }
                            }
                            onClicked: root.navigate("device")
                        }
                        Item { Layout.row: 2; Layout.column: 2; Layout.preferredWidth: 172; Layout.preferredHeight: 64 }
                    }
                }
            }

            GridLayout {
                objectName: "homeStatusRail"
                Layout.row: root.dashboardWideLayout ? 1 : 2
                Layout.column: root.dashboardWideLayout ? 1 : 0
                Layout.rowSpan: 1
                Layout.preferredWidth: root.dashboardWideLayout
                    ? 320 : Math.max(0, root.width - 2 * Theme.Metrics.pageInset(root.width))
                Layout.maximumWidth: root.dashboardWideLayout
                    ? 360 : Math.max(0, root.width - 2 * Theme.Metrics.pageInset(root.width))
                Layout.rightMargin: Theme.Metrics.pageInset(root.width)
                Layout.leftMargin: root.dashboardWideLayout ? 0 : Theme.Metrics.pageInset(root.width)
                Layout.fillWidth: true
                Layout.alignment: Qt.AlignTop
                columns: 1
                columnSpacing: Theme.Palette.contentSpacing
                rowSpacing: Theme.Palette.contentSpacing
                SectionCard {
                    Layout.fillWidth: true
                    title: "设备状态"
                    subtitle: shell.deviceEnabled
                        ? "用户开始监测后读取本机指标；采样可暂停或停止。"
                        : "当前会话未运行采样；不会在打开首页时自动读取。"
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
                    ZDButton {
                        objectName: "homeOpenDevice"
                        text: "查看设备与档案"
                        onClicked: root.navigate("device")
                    }
                }
            }

            SectionCard {
                objectName: "homeFavoritesCard"
                Layout.row: root.dashboardWideLayout ? 2 : 3
                Layout.column: 0
                Layout.fillWidth: true
                Layout.leftMargin: Theme.Metrics.pageInset(root.width)
                Layout.rightMargin: Theme.Metrics.pageInset(root.width)
                title: "常用入口"
                subtitle: typeof favoritesStore !== "undefined" && favoritesStore
                    ? favoritesStore.diskStatus + " 收藏仅用于定位，不会改变权限。"
                    : "当前会话未连接收藏服务。"
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 8
                    Repeater {
                        model: root.favoriteRows.slice(0, 4)
                        delegate: ZDButton {
                            required property var modelData
                            required property int index
                            objectName: "homeFavorite_" + index
                            Layout.fillWidth: true
                            enabled: Boolean(modelData.available)
                            text: modelData.label + " · " + modelData.source
                            Accessible.name: modelData.label + "，" + modelData.availability
                            onClicked: root.navigateFavorite(
                                String(modelData.route), String(modelData.kind), String(modelData.token))
                        }
                    }
                    Label {
                        objectName: "homeFavoritesEmpty"
                        visible: root.favoriteRows.length === 0
                        text: typeof favoritesStore !== "undefined" && favoritesStore
                            ? "还没有已保存的常用入口。"
                            : "收藏服务未连接；没有显示虚构入口。"
                        color: Theme.Palette.textMuted
                        font.pixelSize: Theme.Palette.fontSecondary
                        wrapMode: Text.Wrap
                        Layout.fillWidth: true
                    }
                    ZDButton {
                        objectName: "homeManageFavorites"
                        text: "管理常用入口"
                        enabled: typeof favoritesStore !== "undefined" && Boolean(favoritesStore)
                        onClicked: root.navigate("favorites")
                    }
                }
            }

            SectionCard {
                objectName: "homeRecentTasksCard"
                Layout.row: root.dashboardWideLayout ? 2 : 4
                Layout.column: root.dashboardWideLayout ? 1 : 0
                Layout.fillWidth: true
                Layout.leftMargin: root.dashboardWideLayout ? 0 : Theme.Metrics.pageInset(root.width)
                Layout.rightMargin: Theme.Metrics.pageInset(root.width)
                Layout.bottomMargin: 24
                title: "近期任务摘要与运行概览"
                subtitle: shell.sessionMode === "demo" ? "演示文字，不是实际任务记录。"
                    : "仅概括当前工作空间中已读取的记录；未核验状态会明确提示。"
                Label {
                    objectName: "homeRunSummary"
                    Layout.fillWidth: true
                    text: shell.sessionMode === "demo"
                        ? "演示示例：" + shell.homeRunStatus
                        : !workspaceHistoryState.enabled
                            ? "任务历史服务未接入当前会话。"
                        : !workspaceCoreState.selectedId.length
                            ? "尚未选择工作空间。"
                        : workspaceHistoryState.workspaceId !== workspaceCoreState.selectedId
                            ? "当前工作空间历史尚未读取。"
                            : "当前工作空间已读取 " + workspaceHistoryState.runs.length + " 条运行记录。"
                    color: Theme.Palette.dataText
                    font.pixelSize: 13
                    wrapMode: Text.Wrap
                }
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
                Layout.row: root.dashboardWideLayout ? 3 : 5
                Layout.column: 0
                Layout.columnSpan: root.dashboardWideLayout ? 2 : 1
                Layout.fillWidth: true
                Layout.leftMargin: Theme.Metrics.pageInset(root.width)
                Layout.rightMargin: Theme.Metrics.pageInset(root.width)
                Layout.bottomMargin: 24
                title: "本地关注与建议"
                subtitle: "只汇总已读取的本地事实；需用户主动刷新，不会自动执行建议。"
                Label {
                    objectName: "homeCoordinationSummary"
                    Layout.fillWidth: true
                    text: typeof scenarioInsightState !== "undefined" && scenarioInsightState
                        ? scenarioInsightState.homeSummary : "情境与协调服务未连接；状态未知。"
                    color: typeof scenarioInsightState !== "undefined" && scenarioInsightState
                            && !scenarioInsightState.snapshot.readable
                        ? Theme.Palette.warningStatus : Theme.Palette.textPrimary
                    wrapMode: Text.Wrap
                }
                Flow {
                    Layout.fillWidth: true
                    spacing: 8
                    ZDButton {
                        objectName: "homeRefreshCoordination"
                        text: "刷新本地摘要"
                        enabled: typeof scenarioInsightState !== "undefined" && scenarioInsightState.enabled
                        onClicked: scenarioInsightState.refresh()
                    }
                    ZDButton {
                        objectName: "homeOpenCoordination"
                        text: "打开协调与洞察"
                        onClicked: root.navigate("coordination")
                    }
                }
            }
        }
    }
}

