import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../theme" as Theme

Item {
    id: root
    objectName: "workspaceCorePage"
    property string historyWorkspaceId: ""

    function stateLabel(state) {
        switch (state) {
        case "awaiting_authorization": return "等待授权"
        case "pending": return "待处理"
        case "running": return "运行中"
        case "completed": return "已完成"
        case "partial_failure": return "部分受限"
        case "deferred": return "待继续"
        case "failed": return "失败"
        case "cancelled": return "已取消"
        case "ready": return "可通过预检"
        case "blocked": return "预检受限"
        case "not_attempted": return "未尝试"
        case "unknown": return "未知状态"
        default: return "需核查"
        }
    }

    function targetLabel(targetType) {
        if (targetType === "application") return "应用"
        if (targetType === "directory") return "文件夹"
        return "未识别目标"
    }

    function safeStatus(value) {
        return String(value || "")
            .replace(/task\/run/gi, "任务与计划")
            .replace(/task 与 run/gi, "任务与计划")
            .replace(/SQLite/gi, "临时数据库")
            .replace(/V1/gi, "本地服务")
            .replace(/CORE03/gi, "计划预览")
            .replace(/本地服务 预检 ready/gi, "检查通过")
            .replace(/本地服务 预检 blocked/gi, "检查未通过")
            .replace(/UNKNOWN \/ 需核查/gi, "状态未知，需核查")
            .replace(/preflight_blocked/gi, "预检受限")
            .replace(/not_attempted/gi, "未尝试")
    }

    function planStatusText() {
        switch (planPreview.lifecycle) {
        case "awaiting_authorization":
            return "预检已生成，等待授权；本批没有授权或执行。"
        case "stale":
            return "计划可能已过期；请先取消并重新核对，草稿仍保留。"
        case "unknown":
            return "计划或取消状态未知，需核查；不会自动重试。"
        case "cancelled":
            return "取消已核验，关联记录与审计一致；本实验没有执行。"
        case "partial_cancelled":
            return "生成中断；已核验现有记录取消，本实验没有执行。"
        case "failed":
            return "未生成可核实的计划；请查看当前状态后再决定。"
        default:
            return "尚未生成计划。点击后会在临时数据库写入预检记录；不会授权或执行。"
        }
    }

    Component.onCompleted: Qt.callLater(function() {
        root.historyWorkspaceId = workspaceCore.selectedId
        workspaceHistory.refreshForWorkspace(workspaceCore.selectedId)
    })
    Component.onDestruction: planPreview.leavePage()

    Connections {
        target: workspaceCore
        function onChanged() {
            Qt.callLater(function() {
                if (root.historyWorkspaceId !== workspaceCore.selectedId) {
                    root.historyWorkspaceId = workspaceCore.selectedId
                    workspaceHistory.setWorkspaceId(workspaceCore.selectedId)
                }
            })
        }
    }

    ScrollView {
        objectName: "workspaceCoreScrollView"
        anchors.fill: parent
        clip: true
        contentWidth: availableWidth

        ColumnLayout {
            width: parent.width
            spacing: 15

            RowLayout {
                Layout.fillWidth: true
                Layout.leftMargin: 26
                Layout.rightMargin: 26
                Layout.topMargin: 20
                spacing: 12
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 4
                    Label {
                        objectName: "coreWorkspaceTitle"
                        text: "工作空间配置"
                        color: Theme.Palette.textPrimary
                        font.pixelSize: 24
                        font.weight: Font.Bold
                    }
                    Label {
                        objectName: "coreWorkspaceSubtitle"
                        text: "查看和编辑当前空间；已登记目标保持只读。"
                        color: Theme.Palette.textMuted
                        font.pixelSize: 12
                        wrapMode: Text.Wrap
                        Layout.fillWidth: true
                    }
                }
                Button {
                    objectName: "returnToCommandSearch"
                    visible: commandNav.returnAvailable
                    text: "返回搜索结果"
                    onClicked: commandNav.returnToSearch()
                }
                Rectangle {
                    radius: 10
                    color: Theme.Palette.surfaceWarning
                    implicitWidth: isolatedLabel.implicitWidth + 20
                    implicitHeight: 30
                    Label {
                        id: isolatedLabel
                        objectName: "workspaceModeBadge"
                        anchors.centerIn: parent
                        text: shell.modeLabel
                        color: Theme.Palette.warningMuted
                        font.pixelSize: 10
                    }
                }
            }

            StatusNotice {
                objectName: "workspaceSessionNotice"
                Layout.fillWidth: true
                Layout.leftMargin: 26
                Layout.rightMargin: 26
                warning: true
                text: shell.sessionMode === "isolated_planlab"
                    ? "本次会话使用临时测试数据。保存配置会写入临时空间数据；显式生成或取消计划会写入任务、计划和审计记录。正常退出后清理，崩溃时不保证清理，也不能作为持久审计。目标保持只读，不会授权、启动程序或打开个人文件。"
                    : "本次会话使用临时测试数据。保存只影响当前空间；正常退出后清理，崩溃时不保证清理。目标保持只读，不会启动程序或打开个人文件。"
            }

            GridLayout {
                id: coreGrid
                objectName: "workspaceCoreGrid"
                Layout.fillWidth: true
                Layout.leftMargin: 26
                Layout.rightMargin: 26
                Layout.bottomMargin: 24
                columns: width >= 980 ? 2 : 1
                columnSpacing: 15
                rowSpacing: 15

                SectionCard {
                    objectName: "coreWorkspaceListCard"
                    Layout.fillWidth: true
                    Layout.alignment: Qt.AlignTop
                    Layout.preferredWidth: coreGrid.columns === 2 ? 320 : coreGrid.width
                    title: "选择工作空间"
                    subtitle: workspaceCore.workspaces.length + " 个空间；按编号区分同名空间。"

                    Repeater {
                        model: workspaceCore.workspaces
                        delegate: Button {
                            required property var modelData
                            objectName: "coreWorkspace_" + modelData.workspace_id
                            Layout.fillWidth: true
                            Layout.preferredHeight: 72
                            highlighted: modelData.workspace_id === workspaceCore.selectedId
                            contentItem: ColumnLayout {
                                spacing: 4
                                Label {
                                    text: modelData.name
                                    color: parent.parent.highlighted ? Theme.Palette.cardAccentInk : Theme.Palette.textPrimary
                                    font.pixelSize: 12
                                    font.weight: Font.DemiBold
                                    wrapMode: Text.Wrap
                                    elide: Text.ElideRight
                                    Layout.fillWidth: true
                                }
                                Label {
                                    text: "v" + modelData.version + " · 编号 " + String(modelData.workspace_id).slice(0, 8)
                                    color: Theme.Palette.dataSecondary
                                    font.pixelSize: 10
                                    elide: Text.ElideMiddle
                                    Layout.fillWidth: true
                                }
                            }
                            onClicked: workspaceCore.selectWorkspace(modelData.workspace_id)
                        }
                    }

                    Label {
                        visible: workspaceCore.workspaces.length === 0
                        text: "当前临时数据中没有工作空间。"
                        color: Theme.Palette.textMuted
                        font.pixelSize: 12
                        Layout.fillWidth: true
                    }

                    Button {
                        objectName: "refreshCoreWorkspaces"
                        text: "刷新列表"
                        onClicked: workspaceCore.refreshWorkspaces()
                    }
                }

                ColumnLayout {
                    Layout.fillWidth: true
                    Layout.alignment: Qt.AlignTop
                    Layout.preferredWidth: coreGrid.columns === 2 ? Math.max(420, coreGrid.width - 335) : coreGrid.width
                    spacing: 15

                    SectionCard {
                        objectName: "coreWorkspaceEditorCard"
                        Layout.fillWidth: true
                        title: "编辑当前空间"
                        subtitle: workspaceCore.selectedId.length > 0
                            ? "已保存版本 v" + workspaceCore.version + "；保存前会原子校验稳定 ID 与版本。"
                            : "请先从左侧选择工作空间。"

                        RowLayout {
                            Layout.fillWidth: true
                            Label { text: "草稿状态"; color: Theme.Palette.textMuted; font.pixelSize: 11 }
                            Item { Layout.fillWidth: true }
                            Label {
                                objectName: "coreDirtyState"
                                text: workspaceCore.stale ? "版本冲突，草稿保留"
                                    : workspaceCore.dirty ? "草稿未保存" : "与已保存版本一致"
                                color: (workspaceCore.dirty || workspaceCore.stale)
                                    ? Theme.Palette.warningStatus : Theme.Palette.successText
                                font.pixelSize: 11
                                font.weight: Font.DemiBold
                            }
                        }

                        Label { text: "名称"; color: Theme.Palette.textBody; font.pixelSize: 11 }
                        TextField {
                            objectName: "coreWorkspaceNameInput"
                            Layout.fillWidth: true
                            enabled: workspaceCore.selectedId.length > 0
                                && workspaceCore.selectedEnabled
                            text: workspaceCore.draftName
                            selectByMouse: true
                            onTextEdited: workspaceCore.editName(text)
                        }

                        Label { text: "说明"; color: Theme.Palette.textBody; font.pixelSize: 11 }
                        TextField {
                            objectName: "coreWorkspaceDescriptionInput"
                            Layout.fillWidth: true
                            enabled: workspaceCore.selectedId.length > 0
                                && workspaceCore.selectedEnabled
                            text: workspaceCore.draftDescription
                            selectByMouse: true
                            onTextEdited: workspaceCore.editDescription(text)
                        }

                        Label {
                            text: "已登记目标（只读）"
                            color: Theme.Palette.textBody
                            font.pixelSize: 11
                        }
                        Repeater {
                            model: workspaceCore.items
                            delegate: Rectangle {
                                required property var modelData
                                Layout.fillWidth: true
                                implicitHeight: coreTargetLabel.implicitHeight + 18
                                radius: 8
                                color: Theme.Palette.surfaceSoft
                                border.color: Theme.Palette.borderSubtle
                                Label {
                                    id: coreTargetLabel
                                    objectName: "coreTarget_" + modelData.target_type + "_" + modelData.target_id
                                    anchors.fill: parent
                                    anchors.margins: 9
                                    text: modelData.display_name + " · " + modelData.target_type
                                        + " #" + modelData.target_id + " · "
                                        + (modelData.state === "available" ? "可用"
                                            : modelData.state === "missing" ? "缺失" : "已停用")
                                    color: Theme.Palette.dataSoft
                                    font.pixelSize: 10
                                    wrapMode: Text.Wrap
                                    verticalAlignment: Text.AlignVCenter
                                }
                            }
                        }
                        Label {
                            visible: workspaceCore.items.length === 0
                            text: "没有已登记目标；本批不新增或启动目标。"
                            color: Theme.Palette.textSubtle
                            font.pixelSize: 10
                            wrapMode: Text.Wrap
                            Layout.fillWidth: true
                        }

                        Flow {
                            objectName: "workspaceEditActionFlow"
                            Layout.fillWidth: true
                            spacing: 8
                            Button {
                                objectName: "saveCoreWorkspace"
                                text: "保存修改"
                                highlighted: true
                                enabled: workspaceCore.selectedEnabled && !workspaceCore.stale
                                onClicked: workspaceCore.saveWorkspace()
                            }
                            Button {
                                objectName: "reloadCoreWorkspace"
                                text: "重新读取"
                                enabled: workspaceCore.selectedId.length > 0
                                onClicked: {
                                    if (workspaceCore.dirty)
                                        confirmDiscardDialog.open()
                                    else
                                        workspaceCore.reloadSelected()
                                }
                            }
                        }
                    }

                    StatusNotice {
                        objectName: "coreWorkspaceStatus"
                        Layout.fillWidth: true
                        warning: workspaceCore.dirty || workspaceCore.stale
                        text: root.safeStatus(workspaceCore.status)
                    }

                    SectionCard {
                        objectName: "workspacePlanCard"
                        Layout.fillWidth: true
                        title: "启动前预检"
                        subtitle: planPreview.hasPreview
                            ? planPreview.workspaceName + " · 编号 " + planPreview.workspaceIdShort
                                + " · 已保存 v" + planPreview.workspaceVersion
                            : "只检查已保存版本；只有点击后才会生成计划。"

                        StatusNotice {
                            objectName: "planSideEffectNotice"
                            Layout.fillWidth: true
                            warning: true
                            text: planPreview.enabled
                                ? "生成预览会在临时数据库写入任务、计划、逐项检查和权限审计；这不是只读查询。此处不会授权或执行。"
                                : "计划预览仅在独立实验模式提供；当前不会生成计划、授权或执行。"
                        }

                        StatusNotice {
                            objectName: "planDraftExcludedNotice"
                            visible: planPreview.draftExcluded
                            Layout.fillWidth: true
                            warning: true
                            text: "未保存草稿不在计划中；本次预览只使用上方显示的已保存版本。"
                        }

                        Flow {
                            objectName: "workspacePlanActionFlow"
                            Layout.fillWidth: true
                            spacing: 8
                            Button {
                                objectName: "generateLaunchPlan"
                                text: "生成启动前计划"
                                highlighted: true
                                enabled: planPreview.canGenerate
                                    && workspaceCore.selectedId.length > 0
                                    && workspaceCore.selectedEnabled
                                    && workspaceCore.items.length > 0
                                    && !workspaceCore.stale
                                onClicked: planPreview.generate()
                            }
                            Button {
                                objectName: "cancelLaunchPlan"
                                text: "取消计划并核查"
                                visible: planPreview.canCancel
                                enabled: planPreview.canCancel
                                onClicked: planPreview.cancelPlan()
                            }
                            Button {
                                objectName: "recheckLaunchPlan"
                                text: "复核计划状态"
                                visible: planPreview.canRecheck
                                enabled: planPreview.canRecheck
                                onClicked: planPreview.recheck()
                            }
                            Label {
                                objectName: "planExecutionDisabledNotice"
                                text: "不会授权或启动程序"
                                color: Theme.Palette.warningStatus
                                font.pixelSize: 10
                                font.weight: Font.DemiBold
                            }
                        }

                        Label {
                            objectName: "planDeviceNotice"
                            visible: planPreview.hasPreview && planPreview.hasDeviceWarning
                            Layout.fillWidth: true
                            text: "设备状态有提示；原始详情未显示。计划仍未授权、未执行。"
                            color: Theme.Palette.warningMuted
                            font.pixelSize: 10
                            wrapMode: Text.Wrap
                        }

                        Repeater {
                            model: planPreview.items
                            delegate: Rectangle {
                                required property var modelData
                                objectName: "planItem_" + modelData.order
                                Layout.fillWidth: true
                                implicitHeight: 68
                                radius: 9
                                color: Theme.Palette.surfaceSoft
                                border.color: modelData.state === "blocked" || modelData.state === "unknown"
                                    ? Theme.Palette.borderWarning : Theme.Palette.borderSubtle

                                ColumnLayout {
                                    anchors.fill: parent
                                    anchors.margins: 10
                                    spacing: 4
                                    RowLayout {
                                        Layout.fillWidth: true
                                        Label {
                                            text: modelData.order + " · " + modelData.display_name
                                            color: Theme.Palette.textPrimary
                                            font.pixelSize: 11
                                            font.weight: Font.DemiBold
                                            Layout.fillWidth: true
                                            elide: Text.ElideRight
                                        }
                                        Label {
                                            text: root.targetLabel(modelData.target_type)
                                            color: Theme.Palette.dataSecondary
                                            font.pixelSize: 10
                                        }
                                        Label {
                                            objectName: "planItemState_" + modelData.order
                                            text: root.stateLabel(modelData.state)
                                            color: modelData.state === "ready"
                                                ? Theme.Palette.successText
                                                : modelData.state === "not_attempted"
                                                    ? Theme.Palette.textMuted
                                                    : Theme.Palette.warningStatus
                                            font.pixelSize: 10
                                            font.weight: Font.DemiBold
                                        }
                                    }
                                    Label {
                                        text: root.safeStatus(modelData.status_text)
                                        color: Theme.Palette.textSubtle
                                        font.pixelSize: 10
                                        Layout.fillWidth: true
                                        wrapMode: Text.Wrap
                                    }
                                }
                            }
                        }

                        StatusNotice {
                            objectName: "planPreviewStatus"
                            Layout.fillWidth: true
                            warning: planPreview.lifecycle === "unknown"
                                || planPreview.lifecycle === "stale"
                            text: root.planStatusText()
                        }
                    }

                    SectionCard {
                        objectName: "workspaceHistoryCard"
                        Layout.fillWidth: true
                        title: "最近任务记录"
                        subtitle: "只显示当前空间；选择一条记录查看状态和核验详情。"

                        StatusNotice {
                            objectName: "historyReadOnlyNotice"
                            Layout.fillWidth: true
                            warning: true
                            text: workspaceHistory.enabled
                                ? "只读记录：刷新和查看不会创建任务、授权、取消或执行。"
                                : "当前模式尚未接入任务历史；没有读取记录。"
                        }

                        RowLayout {
                            Layout.fillWidth: true
                            Label {
                                objectName: "historyScopeLabel"
                                Layout.fillWidth: true
                                text: workspaceCore.selectedId.length > 0
                                    ? "筛选范围：当前工作空间 · 最近 20 条"
                                    : "请先选择工作空间。"
                                color: Theme.Palette.textMuted
                                font.pixelSize: 10
                            }
                            Button {
                                objectName: "refreshWorkspaceHistory"
                                text: "刷新历史"
                                enabled: workspaceHistory.enabled && workspaceCore.selectedId.length > 0
                                onClicked: workspaceHistory.refreshForWorkspace(workspaceCore.selectedId)
                            }
                        }

                        Label {
                            objectName: "workspaceHistoryStatus"
                            Layout.fillWidth: true
                            text: workspaceHistory.status
                            color: workspaceHistory.status.indexOf("需核查") >= 0
                                || workspaceHistory.status.indexOf("失败") >= 0
                                ? Theme.Palette.warningStatus : Theme.Palette.textSubtle
                            font.pixelSize: 10
                            wrapMode: Text.Wrap
                        }

                        Repeater {
                            model: workspaceHistory.runs
                            delegate: Rectangle {
                                required property var modelData
                                objectName: "historyRunRow_" + modelData.index
                                Layout.fillWidth: true
                                implicitHeight: 58
                                radius: 8
                                color: Theme.Palette.surfaceSoft
                                border.color: modelData.consistency === "unknown"
                                    ? Theme.Palette.borderWarning : Theme.Palette.borderSubtle

                                RowLayout {
                                    anchors.fill: parent
                                    anchors.margins: 7
                                    spacing: 8
                                    ColumnLayout {
                                        Layout.fillWidth: true
                                        spacing: 2
                                        Label {
                                            text: "记录编号 " + modelData.run_id_short + " · v" + modelData.workspace_version
                                                + " · " + modelData.created_at
                                            color: Theme.Palette.textPrimary
                                            font.pixelSize: 10
                                            font.weight: Font.DemiBold
                                            Layout.fillWidth: true
                                            elide: Text.ElideRight
                                        }
                                        Label {
                                            text: "计划：" + root.stateLabel(modelData.run_state)
                                                + " · 任务：" + root.stateLabel(modelData.task_state)
                                                + " · " + root.safeStatus(modelData.status_text)
                                            color: modelData.consistency === "unknown"
                                                ? Theme.Palette.warningStatus : Theme.Palette.textSubtle
                                            font.pixelSize: 10
                                            Layout.fillWidth: true
                                            wrapMode: Text.Wrap
                                        }
                                    }
                                    Button {
                                        objectName: "selectHistoryRun_" + modelData.index
                                        text: "查看详情"
                                        onClicked: workspaceHistory.selectRunForWorkspace(modelData.index, workspaceCore.selectedId)
                                    }
                                }
                            }
                        }

                        Label {
                            objectName: "emptyWorkspaceHistory"
                            visible: workspaceHistory.enabled && workspaceHistory.runs.length === 0
                            Layout.fillWidth: true
                            text: workspaceHistory.status.indexOf("没有任务记录") >= 0
                                ? "当前工作空间还没有任务记录。"
                                : "没有可显示的历史记录。"
                            color: Theme.Palette.textMuted
                            font.pixelSize: 10
                        }

                        Rectangle {
                            objectName: "workspaceHistoryDetail"
                            visible: workspaceHistory.hasSelection
                            Layout.fillWidth: true
                            implicitHeight: historyDetailColumn.implicitHeight + 20
                            radius: 10
                            color: Theme.Palette.surfaceRaised
                            border.color: workspaceHistory.detailConsistency === "unknown"
                                ? Theme.Palette.borderWarning : Theme.Palette.borderSubtle

                            ColumnLayout {
                                id: historyDetailColumn
                                anchors.fill: parent
                                anchors.margins: 10
                                spacing: 7

                                Label {
                                    objectName: "historyDetailHeading"
                                    text: "记录详情 · 计划编号 " + workspaceHistory.detailRunIdShort
                                        + " · 任务编号 " + workspaceHistory.detailTaskIdShort
                                    color: Theme.Palette.textPrimary
                                    font.pixelSize: 11
                                    font.weight: Font.DemiBold
                                    Layout.fillWidth: true
                                    wrapMode: Text.Wrap
                                }
                                Button {
                                    objectName: "workspaceHistoryClearSelection"
                                    text: "收起详情"
                                    Layout.alignment: Qt.AlignRight
                                    onClicked: workspaceHistory.clearSelection()
                                }
                                Label {
                                    text: "工作空间版本 v" + workspaceHistory.detailWorkspaceVersion
                                        + " · 计划：" + root.stateLabel(workspaceHistory.detailRunState)
                                        + " / 任务：" + root.stateLabel(workspaceHistory.detailTaskState)
                                        + " · 创建 " + workspaceHistory.detailCreatedAt
                                        + (workspaceHistory.detailEndedAt.length > 0
                                            ? " · 结束 " + workspaceHistory.detailEndedAt : "")
                                    color: Theme.Palette.dataSecondary
                                    font.pixelSize: 10
                                    Layout.fillWidth: true
                                    wrapMode: Text.Wrap
                                }
                                StatusNotice {
                                    objectName: "historyDetailStatus"
                                    Layout.fillWidth: true
                                    warning: workspaceHistory.detailConsistency === "unknown"
                                        || !workspaceHistory.cancellationVerified
                                    text: root.safeStatus(workspaceHistory.detailStatus)
                                }

                                Label {
                                    visible: workspaceHistory.items.length > 0
                                    text: "逐项结果"
                                    color: Theme.Palette.textBody
                                    font.pixelSize: 10
                                    font.weight: Font.DemiBold
                                }
                                Repeater {
                                    model: workspaceHistory.items
                                    delegate: Label {
                                        required property var modelData
                                        objectName: "historyItem_" + modelData.order
                                        Layout.fillWidth: true
                                        text: modelData.order + " · " + modelData.display_name
                                            + " · " + root.targetLabel(modelData.target_type)
                                            + " · " + root.stateLabel(modelData.state)
                                            + " · " + root.safeStatus(modelData.status_text)
                                        color: modelData.state === "blocked" || modelData.state === "unknown"
                                            ? Theme.Palette.warningStatus : Theme.Palette.textSubtle
                                        font.pixelSize: 10
                                        wrapMode: Text.Wrap
                                    }
                                }

                                Label {
                                    visible: workspaceHistory.audits.length > 0
                                    text: "审计结论"
                                    color: Theme.Palette.textBody
                                    font.pixelSize: 10
                                    font.weight: Font.DemiBold
                                }
                                Repeater {
                                    model: workspaceHistory.audits
                                    delegate: Label {
                                        required property var modelData
                                        objectName: "historyAudit_" + modelData.kind
                                        Layout.fillWidth: true
                                        text: modelData.occurred_at + " · " + modelData.label
                                        color: modelData.kind === "unknown"
                                            ? Theme.Palette.warningStatus : Theme.Palette.textSubtle
                                        font.pixelSize: 10
                                        wrapMode: Text.Wrap
                                    }
                                }

                                Label {
                                    visible: workspaceHistory.events.length > 0
                                    text: "任务状态事件"
                                    color: Theme.Palette.textBody
                                    font.pixelSize: 10
                                    font.weight: Font.DemiBold
                                }
                                Repeater {
                                    model: workspaceHistory.events
                                    delegate: Label {
                                        required property var modelData
                                        objectName: "historyEvent_" + modelData.kind
                                        Layout.fillWidth: true
                                        text: modelData.occurred_at + " · " + modelData.label
                                            + " · " + root.stateLabel(modelData.status)
                                        color: modelData.kind === "unknown"
                                            ? Theme.Palette.warningStatus : Theme.Palette.textSubtle
                                        font.pixelSize: 10
                                        wrapMode: Text.Wrap
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    Dialog {
        id: confirmDiscardDialog
        objectName: "confirmCoreDiscardDialog"
        title: "丢弃未保存草稿？"
        modal: true
        Label {
            text: "重新读取会丢弃当前名称或说明草稿。只有确认后，才会读取已保存版本。"
            wrapMode: Text.Wrap
            width: 360
        }
        footer: RowLayout {
            spacing: 8
            Item { Layout.fillWidth: true }
            Button {
                text: "保留草稿"
                onClicked: confirmDiscardDialog.close()
            }
            Button {
                text: "丢弃并重新读取"
                highlighted: true
                onClicked: {
                    workspaceCore.discardAndReload()
                    confirmDiscardDialog.close()
                }
            }
        }
    }
}
