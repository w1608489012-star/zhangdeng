import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Dialogs
import "../components"
import "../components/ProductText.js" as ProductText
import "../theme" as Theme

Item {
    Accessible.role: Accessible.Grouping
    Accessible.name: "工作空间"
    id: root
    objectName: "workspaceCorePage"
    signal openAssociatedFavorite(string route, string kind, string token)
    signal applyAssociatedClipboardPreset(string presetId, string workspaceId)
    signal openAssociatedShortcut(string commandId, string workspaceId)
    readonly property bool productSession: typeof shell !== "undefined" && shell !== null && shell.sessionMode === "product"
    property string historyWorkspaceId: ""
    property string executionConfirmToken: ""
    property string workspaceDetailTab: "overview"
    property bool pendingWorkspaceEnabled: true
    property var executionLab: (typeof workspaceExecution !== "undefined" && workspaceExecution !== null)
        ? workspaceExecution
        : ({ enabled: false, state: "disabled", status: "当前模式没有工作空间启动能力。",
             canPrepare: false, canRequestConfirmation: false, canRecheck: false,
             processActive: false, processId: 0, itemResults: [], resultSummary: "", closePrompt: "",
             canCancelRemaining: false, cancellationRequested: false,
             preparePreview: function() { return false },
             issueConfirmation: function() { return "" },
             cancelConfirmation: function(_token) { return false },
             recheck: function() { return false },
             cancelRemaining: function() { return false },
             confirmAndStart: function(_token) { return false } })
    property var userApplicationBridge:
        (typeof workspaceUserApplication !== "undefined" && workspaceUserApplication !== null)
        ? workspaceUserApplication
        : ({ enabled: false, status: "应用登记服务未连接；不会读取应用或登记目标。",
             selectedName: "", selectedTargetId: 0, registeredTargets: [], registered: false,
             authorized: false, unresolved: false, canRegister: false, canAddToWorkspace: false,
             canAuthorize: false, canAuthorizeStandalone: false, canRevoke: false,
             selectExecutable: function(_path) { return false },
             selectRegisteredTarget: function(_id) { return false },
             registerSelected: function() { return false },
             addSelectedTargetToWorkspace: function() { return false },
             authorizeSelectedTarget: function() { return false },
             authorizeSelectedTargetStandalone: function() { return false },
             revokeSelectedTarget: function() { return false },
             recheck: function() { return false } })
    property var windowLab: (typeof windowSwitchLab !== "undefined" && windowSwitchLab !== null)
        ? windowSwitchLab : ({ liveMode: false, workspaceRows: [], status: "", refreshWorkspaceRuntime: function() {} })
    property var associationBridge: (typeof workspaceAssociations !== "undefined" && workspaceAssociations !== null)
        ? workspaceAssociations : ({ enabled: false, status: "当前模式未接入工作空间关联保存。",
             associations: [], favoriteOptions: [], shortcutOptions: [], selectedWorkspaceId: "",
             prepareClipboardPreset: function() { return {success: false} },
             prepareShortcut: function() { return {success: false} },
             associateFavorite: function() { return false }, disassociateFavorite: function() { return false },
             associateClipboardPreset: function() { return false }, removeClipboardPreset: function() { return false },
             associateShortcut: function() { return false }, removeShortcut: function() { return false } })
    property var clipboardBridge: (typeof clipboardReader !== "undefined" && clipboardReader !== null)
        ? clipboardReader : ({ operationOptions: [] })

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
        case "execution_running": return "正在启动"
        case "execution_completed": return "已启动并核验"
        case "execution_partial_success": return "部分成功"
        case "partial_success": return "部分成功"
        case "execution_failed": return "失败"
        case "execution_cancelled": return "已取消"
        case "execution_unknown": return "未知状态，需核查"
        default: return "需核查"
        }
    }

    function targetLabel(targetType) {
        if (targetType === "application") return "应用"
        if (targetType === "directory") return "文件夹"
        return "未识别目标"
    }

    function draftHasDirectory(directoryId) {
        for (let i = 0; i < workspaceCore.draftItems.length; ++i) {
            const item = workspaceCore.draftItems[i]
            if (item.target_type === "directory" && Number(item.target_id) === Number(directoryId))
                return true
        }
        return false
    }

    function safeStatus(value) {
        return ProductText.statusMessage(String(value || "")
            .replace(/task\/run/gi, "任务与计划")
            .replace(/task 与 run/gi, "任务与计划")
            .replace(/CORE03/gi, "计划预览")
            .replace(/预检 ready/gi, "检查通过")
            .replace(/预检 blocked/gi, "检查未通过")
            .replace(/UNKNOWN \/ 需核查/gi, "状态未知，需核查")
            .replace(/preflight_blocked/gi, "预检受限")
            .replace(/not_attempted/gi, "未尝试"))
    }

    function workspaceStatusText() {
        const status = root.safeStatus(workspaceCore.status)
        if (workspaceCore.selectedId.length > 0
                && /^已选择工作空间(?: 本地服务)?[。.]?$/.test(status))
            return "已选择工作空间 v" + workspaceCore.version
                + " · 保存前会核对最新记录，避免覆盖更新。"
        return status
    }

    function workspaceIndexForId(workspaceId) {
        for (let i = 0; i < workspaceCore.workspaces.length; ++i) {
            if (String(workspaceCore.workspaces[i].workspace_id) === String(workspaceId))
                return i
        }
        return -1
    }

    function planStatusText() {
        switch (planPreview.lifecycle) {
        case "awaiting_authorization":
            return root.productSession
                ? "启动预览已生成，尚未授权或执行。"
                : "启动预览已生成；本次实验尚未授权或执行。"
        case "stale":
            return "计划可能已过期；请先取消并重新核对，草稿仍保留。"
        case "unknown":
            return "计划或取消状态未知，需核查；不会自动重试。"
        case "cancelled":
            return root.productSession
                ? "启动预览已取消；没有授权或启动应用。"
                : "启动预览已取消；没有授权或启动测试目标。"
        case "partial_cancelled":
            return root.productSession
                ? "启动预览已取消；没有授权或启动应用。"
                : "测试启动预览已取消；没有授权或启动目标。"
        case "failed":
            return "未生成可核实的计划；请查看当前状态后再决定。"
        case "execution_running":
            return "正在处理已确认的启动请求；请勿重复提交。"
        case "execution_completed": return "启动进程已创建；应用是否完全加载仍需由你确认。"
        case "execution_partial_success": return "执行存在部分结果；历史保留，不会自动重试。"
        case "execution_failed": return "启动请求未成功；不会显示为已启动。"
        case "execution_cancelled": return "启动请求已取消；不代表此前的影响已撤销。"
        case "execution_unknown": return "启动结果待核对；当前操作保持阻止，不会自动重试。"
        default:
            return root.productSession
                ? "尚未生成启动预览。生成预览不会授权或启动应用。"
                : "尚未生成启动预览。生成预览不会授权或启动固定测试目标。"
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
        anchors.bottomMargin: workspaceEditActionFlow.visible ? workspaceEditActionFlow.height : 0
        clip: true
        contentWidth: availableWidth

        ColumnLayout {
            width: parent.width
            spacing: Theme.Palette.contentSpacing

            RowLayout {
                Layout.fillWidth: true
                Layout.leftMargin: Theme.Metrics.pageInset(root.width)
                Layout.rightMargin: Theme.Metrics.pageInset(root.width)
                Layout.topMargin: 20
                spacing: 12
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 4
                    Label {
                        objectName: "coreWorkspaceTitle"
                        Accessible.role: Accessible.Heading
                        text: workspaceCore.selectedId.length > 0
                            ? workspaceCore.savedName : "选择工作空间"
                        color: Theme.Palette.textPrimary
                        font.pixelSize: 19
                        font.weight: Font.DemiBold
                    }
                    Label {
                        objectName: "coreWorkspaceSubtitle"
                        text: workspaceCore.selectedId.length > 0
                            ? "编号 " + workspaceCore.selectedId.slice(0, 8) + " · v" + workspaceCore.version
                                + " · " + (workspaceCore.selectedEnabled ? "已启用" : "已停用")
                            : "选择已有工作空间。"
                        color: Theme.Palette.textMuted
                        font.pixelSize: 12
                        wrapMode: Text.Wrap
                        Layout.fillWidth: true
                    }
                }
                ZDButton {
                    objectName: "returnToCommandSearch"
                    visible: commandNav.returnAvailable
                    text: "返回搜索结果"
                    onClicked: commandNav.returnToSearch()
                }
                ZDButton {
                    objectName: "workspaceManagementMenuButton"
                    text: "管理⌄"
                    tone: "secondary"
                    enabled: workspaceCore.canManageWorkspaces && workspaceCore.selectedId.length > 0
                    onClicked: workspaceManagementMenu.open()
                }
            }

            Menu {
                id: workspaceManagementMenu
                objectName: "workspaceManagementMenu"
                MenuItem {
                    objectName: "copyWorkspace"
                    text: "复制此工作空间"
                    enabled: workspaceCore.canManageWorkspaces && workspaceCore.selectedId.length > 0
                    onTriggered: {
                        workspaceManagementDialog.isCopy = true
                        workspaceManagementDialog.nameText = workspaceCore.savedName + "（副本）"
                        workspaceManagementDialog.descriptionText = workspaceCore.savedDescription
                        workspaceManagementDialog.open()
                    }
                }
                MenuItem {
                    objectName: "toggleWorkspaceEnabled"
                    text: workspaceCore.selectedEnabled ? "停用工作空间" : "启用工作空间"
                    enabled: workspaceCore.canManageWorkspaces && workspaceCore.selectedId.length > 0
                    onTriggered: {
                        root.pendingWorkspaceEnabled = !workspaceCore.selectedEnabled
                        workspaceEnabledDialog.open()
                    }
                }
                MenuItem {
                    objectName: "deleteWorkspace"
                    text: "删除工作空间…"
                    enabled: workspaceCore.canManageWorkspaces && workspaceCore.selectedId.length > 0
                    onTriggered: deleteWorkspaceDialog.open()
                }
            }

            InlineBanner {
                objectName: "workspaceSessionNotice"
                compact: true
                Layout.fillWidth: true
                Layout.leftMargin: Theme.Metrics.pageInset(root.width)
                Layout.rightMargin: Theme.Metrics.pageInset(root.width)
                tone: workspaceCore.stale || root.executionLab.enabled ? "warning" : "info"
                text: workspaceCore.persistentWorkspaceMode
                    ? "保存仅更新工作空间配置；不会授予权限或启动目标。"
                    : root.executionLab.enabled
                    ? "启动目标需逐次确认；保存配置不会启动程序。"
                    : "当前只允许编辑隔离配置；保存不会授权、启动目标或打开文件。"
                detailText: workspaceCore.persistentWorkspaceMode
                    ? workspaceCore.persistenceStatus
                    : root.executionLab.enabled && workspaceCore.userApplicationLabEnabled
                    ? (root.productSession
                        ? "使用本地工作空间和已登记应用。保存、启动请求及记录写入本地数据；只有逐项授权并明确确认后才会请求启动你选择的应用。关闭前会核对进程状态；掌灯只检查所选文件，不扫描其他目录。"
                        : "本次使用临时数据和你明确选择的单个本机应用文件。保存、预览及记录仅用于当前实验；只有明确确认后才会请求启动该目标。正常关闭前需核对进程状态，不扫描其他目录，也不访问正式资料。")
                    : root.executionLab.enabled
                    ? "本次使用临时数据和固定测试目标。保存、预览及记录仅用于当前实验；只有明确确认后才会请求启动固定目标。目标短时运行后自然退出；不会启动其他应用、打开文件夹或访问正式资料。"
                    : shell.sessionMode === "isolated_planlab"
                    ? "本次会话使用临时测试数据。保存配置会写入临时空间数据；显式生成或取消计划会写入任务、计划和审计记录。正常退出后清理，崩溃时不保证清理，也不能作为持久审计。目标保持只读，不会授权、启动程序或打开个人文件。"
                    : "本次会话使用临时测试数据。保存只影响当前空间；正常退出后清理，崩溃时不保证清理。目标保持只读，不会启动程序或打开个人文件。"
            }

            RowLayout {
                objectName: "workspaceCompactSelectorRow"
                visible: !coreGrid.sideBySide
                Layout.fillWidth: true
                Layout.leftMargin: Theme.Metrics.pageInset(root.width)
                Layout.rightMargin: Theme.Metrics.pageInset(root.width)
                spacing: 8

                ZDComboBox {
                    accessibleLabel: "选择工作空间"
                    objectName: "workspaceCompactSelector"
                    Layout.fillWidth: true
                    visible: workspaceCore.workspaces.length > 0
                    model: workspaceCore.workspaces
                    textRole: "name"
                    valueRole: "workspace_id"
                    currentIndex: root.workspaceIndexForId(workspaceCore.selectedId)
                    enabled: workspaceCore.workspaces.length > 0
                    Accessible.name: "选择工作空间"
                    onActivated: function(index) {
                        const item = workspaceCore.workspaces[index]
                        if (item)
                            workspaceCore.selectWorkspace(String(item.workspace_id))
                    }
                }
                Label {
                    objectName: "workspaceCompactSelectorEmpty"
                    visible: workspaceCore.workspaces.length === 0
                    Layout.fillWidth: true
                    text: "暂无已保存工作空间"
                    color: Theme.Palette.textMuted
                    font.pixelSize: Theme.Metrics.bodyText
                    verticalAlignment: Text.AlignVCenter
                }
                ZDButton {
                    objectName: "createWorkspaceCompact"
                    text: "新建"
                    enabled: workspaceCore.canManageWorkspaces
                    onClicked: {
                        workspaceManagementDialog.isCopy = false
                        workspaceManagementDialog.open()
                    }
                }
                ZDButton {
                    objectName: "refreshCoreWorkspacesCompact"
                    text: "刷新"
                    onClicked: workspaceCore.refreshWorkspaces()
                }
            }

            MasterDetailLayout {
                id: coreGrid
                objectName: "workspaceCoreGrid"
                Layout.fillWidth: true
                Layout.leftMargin: Theme.Metrics.pageInset(root.width)
                Layout.rightMargin: Theme.Metrics.pageInset(root.width)
                Layout.bottomMargin: Theme.Metrics.pageInset(root.width)
                breakpoint: 960
                masterWidth: 268
                detailMinimumWidth: 420

                SectionCard {
                    objectName: "coreWorkspaceListCard"
                    visible: coreGrid.sideBySide
                    flat: true
                    Layout.fillWidth: false
                    Layout.alignment: Qt.AlignTop
                    Layout.preferredWidth: coreGrid.columns === 2 ? coreGrid.masterWidth : coreGrid.width
                    Layout.minimumWidth: coreGrid.columns === 2 ? coreGrid.masterWidth - 8 : 0
                    Layout.maximumWidth: coreGrid.columns === 2 ? coreGrid.masterWidth + 8 : 100000
                    title: "已保存空间"
                    subtitle: workspaceCore.workspaces.length + " 个空间；按编号区分同名空间。"

                    RowLayout {
                        id: workspaceManagementActions
                        objectName: "workspaceManagementActions"
                        Layout.fillWidth: true
                        spacing: 8
                        ZDButton {
                            objectName: "createWorkspace"
                            Layout.fillWidth: true
                            text: "新建"
                            enabled: workspaceCore.canManageWorkspaces
                            onClicked: {
                                workspaceManagementDialog.isCopy = false
                                workspaceManagementDialog.open()
                            }
                        }
                    }

                    StatusNotice {
                        objectName: "workspaceManagementUnknownNotice"
                        visible: workspaceCore.managementUnresolved
                        Layout.fillWidth: true
                        warning: true
                        text: "工作空间管理结果待核对；暂停新建、复制、启停和删除。请先刷新核对状态。"
                    }

                    ZDButton {
                        objectName: "recheckWorkspaceManagement"
                        visible: workspaceCore.managementUnresolved
                        text: "刷新核对管理状态"
                        onClicked: workspaceCore.recheckWorkspaceManagement()
                    }

                    Repeater {
                        model: workspaceCore.workspaces
                        delegate: ZDButton {
                            id: workspaceOption
                            required property var modelData
                            objectName: "coreWorkspace_" + modelData.workspace_id
                            accessibleLabel: (modelData.workspace_id === workspaceCore.selectedId
                                ? "已选中，" : "选择，") + modelData.name + "，版本 v" + modelData.version
                                + "，" + (modelData.enabled ? "启用" : "停用")
                                + "，编号 " + String(modelData.workspace_id).slice(0, 8)
                            Layout.fillWidth: true
                            Layout.preferredHeight: 72
                            highlighted: modelData.workspace_id === workspaceCore.selectedId
                            background: Rectangle {
                                objectName: "coreWorkspaceBackground_" + modelData.workspace_id
                                radius: Theme.Palette.rowRadius
                                color: !workspaceOption.enabled ? Theme.Palette.surfaceRaised
                                    : workspaceOption.down ? Theme.Palette.surfaceAccent
                                    : workspaceOption.highlighted ? Theme.Palette.surfaceAccentSoft
                                    : workspaceOption.hovered ? Theme.Palette.surfaceHover : "transparent"
                                opacity: workspaceOption.enabled ? 1 : 0.56
                                border.width: workspaceOption.visualFocus ? 2 : (workspaceOption.highlighted ? 1 : 0)
                                border.color: workspaceOption.visualFocus
                                    ? Theme.Palette.focus : Theme.Palette.borderAccent
                            }
                            contentItem: ColumnLayout {
                                spacing: 4
                                Label {
                                    text: modelData.name
                                    color: workspaceOption.highlighted ? Theme.Palette.cardAccentInk : Theme.Palette.textPrimary
                                    font.pixelSize: 12
                                    font.weight: Font.DemiBold
                                    wrapMode: Text.Wrap
                                    elide: Text.ElideRight
                                    Layout.fillWidth: true
                                }
                                Label {
                                    text: "v" + modelData.version + " · " + (modelData.enabled ? "启用" : "停用")
                                        + " · 编号 " + String(modelData.workspace_id).slice(0, 8)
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

                    ZDButton {
                        objectName: "refreshCoreWorkspaces"
                        text: "刷新列表"
                        onClicked: workspaceCore.refreshWorkspaces()
                    }
                }

                ColumnLayout {
                    Layout.fillWidth: true
                    Layout.alignment: Qt.AlignTop
                    Layout.preferredWidth: coreGrid.columns === 2
                        ? (coreGrid.width - coreGrid.columnSpacing) * 0.64 : coreGrid.width
                    spacing: Theme.Palette.contentSpacing

                    ZDTabBar {
                        objectName: "workspaceDetailTabs"
                        Layout.fillWidth: false
                        Layout.minimumWidth: 0
                        Layout.preferredWidth: Math.min(parent.width, 340)
                        model: [
                            {id:"overview", label:"基本信息", compactLabel:"基本"},
                            {id:"associations", label:"关联与快捷入口", compactLabel:"关联"},
                            {id:"activity", label:"计划与历史", compactLabel:"计划"}
                        ]
                        currentId: root.workspaceDetailTab
                        objectPrefix: "workspaceDetailTab_"
                        onSelected: function(id) { root.workspaceDetailTab = id }
                    }

                    SectionCard {
                        objectName: "coreWorkspaceEditorCard"
                        visible: root.workspaceDetailTab === "overview"
                        Layout.fillWidth: true
                        Layout.maximumWidth: 640
                        Layout.alignment: Qt.AlignLeft
                        title: "编辑当前空间"
                        subtitle: workspaceCore.selectedId.length > 0
                            ? "已保存版本 v" + workspaceCore.version + "；保存前会核对最新记录，避免覆盖更新。"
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
                        ZDTextField {
                            objectName: "coreWorkspaceNameInput"
                            accessibleLabel: "工作空间名称"
                            Layout.fillWidth: true
                            enabled: workspaceCore.selectedId.length > 0
                                && workspaceCore.selectedEnabled
                            text: workspaceCore.draftName
                            selectByMouse: true
                            onTextEdited: workspaceCore.editName(text)
                        }

                        Label { text: "说明"; color: Theme.Palette.textBody; font.pixelSize: 11 }
                        ZDTextArea {
                            objectName: "coreWorkspaceDescriptionInput"
                            Layout.fillWidth: true
                            Layout.preferredHeight: 78
                            minimumTextHeight: 70
                            enabled: workspaceCore.selectedId.length > 0
                                && workspaceCore.selectedEnabled
                            text: workspaceCore.draftDescription
                            selectByMouse: true
                            Accessible.name: "工作空间说明"
                            onTextChanged: if (activeFocus) workspaceCore.editDescription(text)
                        }

                        Label {
                            text: workspaceCore.userApplicationLabEnabled ? "工作空间目标顺序（草稿）" : "已登记目标（只读）"
                            color: Theme.Palette.textBody
                            font.pixelSize: 11
                        }
                        Repeater {
                            model: workspaceCore.userApplicationLabEnabled
                                ? workspaceCore.draftItems : workspaceCore.items
                            delegate: Rectangle {
                                required property var modelData
                                required property int index
                                Layout.fillWidth: true
                                implicitHeight: Math.max(66, coreTargetColumns.implicitHeight + 16)
                                radius: 8
                                color: Theme.Palette.surfaceSoft
                                border.color: Theme.Palette.borderSubtle
                                RowLayout {
                                    anchors.fill: parent
                                    anchors.margins: 8
                                    spacing: 6
                                    Label {
                                        objectName: "coreTargetOrder_" + modelData.target_type + "_" + modelData.target_id
                                        visible: workspaceCore.userApplicationLabEnabled
                                        Layout.preferredWidth: 26
                                        text: String(index + 1).padStart(2, "0")
                                        color: Theme.Palette.textSubtle
                                        font.family: Theme.Palette.fontFamily
                                        font.pixelSize: Theme.Palette.fontSecondary
                                        font.weight: Font.DemiBold
                                        horizontalAlignment: Text.AlignHCenter
                                        verticalAlignment: Text.AlignVCenter
                                    }
                                    ColumnLayout {
                                        id: coreTargetColumns
                                        Layout.fillWidth: true
                                        spacing: 3
                                        Label {
                                            objectName: "coreTargetName_" + modelData.target_type + "_" + modelData.target_id
                                            Layout.fillWidth: true
                                            text: modelData.display_name
                                            color: Theme.Palette.textPrimary
                                            font.family: Theme.Palette.fontFamily
                                            font.pixelSize: Theme.Palette.fontBody
                                            font.weight: Font.Medium
                                            wrapMode: Text.Wrap
                                        }
                                        Label {
                                            objectName: "coreTargetIdentity_" + modelData.target_type + "_" + modelData.target_id
                                            Layout.fillWidth: true
                                            text: modelData.target_type + " · 编号 " + modelData.target_id
                                            color: Theme.Palette.textMuted
                                            font.family: Theme.Palette.fontFamily
                                            font.pixelSize: Theme.Palette.fontMetadata
                                            elide: Text.ElideMiddle
                                        }
                                    }
                                    Label {
                                        objectName: "coreTargetState_" + modelData.target_type + "_" + modelData.target_id
                                        Layout.preferredWidth: 64
                                        text: modelData.state === "available" ? "可用"
                                            : modelData.state === "missing" ? "缺失" : "已停用"
                                        color: modelData.state === "available"
                                            ? Theme.Palette.successText : Theme.Palette.warningStatus
                                        font.family: Theme.Palette.fontFamily
                                        font.pixelSize: Theme.Palette.fontSecondary
                                        font.weight: Font.DemiBold
                                        horizontalAlignment: Text.AlignHCenter
                                        verticalAlignment: Text.AlignVCenter
                                    }
                                    RowLayout {
                                        visible: workspaceCore.userApplicationLabEnabled
                                        spacing: 4
                                        ZDButton {
                                            objectName: "moveWorkspaceTargetUp_" + modelData.target_type + "_" + modelData.target_id
                                            text: "上移"
                                            enabled: index > 0 && !workspaceCore.stale
                                            onClicked: workspaceCore.moveDraftTargetByType(modelData.target_type,
                                                                                           modelData.target_id, -1)
                                        }
                                        ZDButton {
                                            objectName: "moveWorkspaceTargetDown_" + modelData.target_type + "_" + modelData.target_id
                                            text: "下移"
                                            enabled: index < workspaceCore.draftItems.length - 1 && !workspaceCore.stale
                                            onClicked: workspaceCore.moveDraftTargetByType(modelData.target_type,
                                                                                           modelData.target_id, 1)
                                        }
                                        ZDButton {
                                            objectName: "removeWorkspaceTarget_" + modelData.target_type + "_" + modelData.target_id
                                            text: "移除"
                                            enabled: !workspaceCore.stale
                                            onClicked: workspaceCore.removeDraftTargetByType(modelData.target_type,
                                                                                             modelData.target_id)
                                        }
                                    }
                                }
                            }
                        }
                        Label {
                            objectName: "workspaceAuthorizedDirectoriesTitle"
                            visible: workspaceCore.userApplicationLabEnabled
                                && workspaceCore.workspaceDirectoryTargets.length > 0
                            text: "可加入的已授权目录"
                            color: Theme.Palette.textBody
                            font.pixelSize: 11
                        }
                        Repeater {
                            model: workspaceCore.userApplicationLabEnabled
                                ? workspaceCore.workspaceDirectoryTargets : []
                            delegate: ZDButton {
                                required property var modelData
                                objectName: "addWorkspaceDirectory_" + modelData.directory_id
                                Layout.fillWidth: true
                                text: (root.draftHasDirectory(modelData.directory_id) ? "已加入 · " : "加入 · ")
                                    + modelData.label + "（授权有效）"
                                enabled: !root.draftHasDirectory(modelData.directory_id)
                                    && !workspaceCore.stale
                                onClicked: workspaceCore.addRegisteredDirectoryTarget(modelData.directory_id)
                            }
                        }
                        Label {
                            visible: workspaceCore.items.length === 0
                            text: root.executionLab.enabled
                                && workspaceCore.userApplicationLabEnabled
                                ? "已保存配置中没有目标；可先将已登记并单独授权的所选应用加入草稿，再保存。"
                                : root.executionLab.enabled
                                ? "已保存配置中没有目标；可先将固定测试目标加入草稿，再保存。"
                                : "没有已登记目标；本模式不新增或启动目标。"
                            color: Theme.Palette.textSubtle
                            font.pixelSize: 10
                            wrapMode: Text.Wrap
                            Layout.fillWidth: true
                        }

                        StatusNotice {
                            objectName: "executionFixtureDraftNotice"
                            visible: workspaceCore.executionLabEnabled
                                && workspaceCore.selectedId === workspaceCore.executionFixtureWorkspaceId
                            Layout.fillWidth: true
                            warning: workspaceCore.executionFixtureInDraft && workspaceCore.dirty
                            text: workspaceCore.executionFixtureInDraft
                                ? (workspaceCore.dirty
                                   ? "固定测试目标只在未保存草稿中；保存并回读后才可预览。"
                                   : "固定测试目标已包含在当前已保存版本中。")
                                : "固定测试目标尚未加入；添加操作只修改草稿，不授权或启动。"
                        }

                        ZDButton {
                            objectName: "addFixedWorkspaceExecutionTarget"
                            visible: workspaceCore.executionLabEnabled
                                && workspaceCore.selectedId === workspaceCore.executionFixtureWorkspaceId
                            enabled: !workspaceCore.executionFixtureInDraft && !workspaceCore.stale
                            text: "加入固定测试目标（草稿）"
                            onClicked: workspaceCore.addExecutionFixtureToDraft()
                        }

                    }

                    StatusNotice {
                        objectName: "coreWorkspaceStatus"
                        Layout.fillWidth: true
                        warning: workspaceCore.dirty || workspaceCore.stale
                        text: root.workspaceStatusText()
                    }

                    SectionCard {
                        objectName: "workspaceAssociationsCard"
                        visible: root.workspaceDetailTab === "associations"
                        Layout.fillWidth: true
                        title: "关联收藏、剪贴板预设与快捷入口"
                        subtitle: workspaceCore.selectedId.length > 0
                            ? "工作空间编号 " + workspaceCore.selectedId.slice(0, 8)
                                + "；关联仅保存稳定身份，不授予权限或自动执行。"
                            : "选择已保存的工作空间后管理关联。"

                        StatusNotice {
                            objectName: "workspaceAssociationsSafetyNotice"
                            Layout.fillWidth: true
                            warning: true
                            text: "剪贴板只保存经审核的转换操作，不读取、写入或清空剪贴板正文。启动工作空间不会执行关联收藏、转换预设或快捷入口。目标失效时会标明并允许解除关联。"
                        }

                        StatusNotice {
                            objectName: "workspaceAssociationsStatus"
                            Layout.fillWidth: true
                            warning: root.associationBridge.status.indexOf("失败") >= 0
                                || root.associationBridge.status.indexOf("未知") >= 0
                            text: root.safeStatus(root.associationBridge.status)
                        }

                        Repeater {
                            objectName: "workspaceAssociationRows"
                            model: root.associationBridge.associations
                            delegate: RowLayout {
                                required property var modelData
                                Layout.fillWidth: true
                                Label {
                                    objectName: "workspaceAssociationLabel_" + modelData.identity
                                    Layout.fillWidth: true
                                    text: (modelData.kind === "favorite" ? "收藏 · "
                                        : modelData.kind === "clipboard_preset" ? "剪贴板预设 · "
                                        : "快捷入口 · ") + modelData.label
                                        + (modelData.available ? "" : "（当前不可用）")
                                    color: modelData.available
                                        ? Theme.Palette.textBody : Theme.Palette.warningStatus
                                    font.pixelSize: 11
                                    wrapMode: Text.Wrap
                                }
                                ZDButton {
                                    objectName: "openWorkspaceAssociation_" + modelData.kind
                                        + "_" + modelData.reference_id
                                    visible: modelData.kind === "favorite"
                                        || modelData.kind === "shortcut"
                                    text: modelData.kind === "shortcut" ? "打开入口" : "打开收藏"
                                    enabled: modelData.available && root.associationBridge.enabled
                                        && (modelData.kind === "shortcut"
                                            || String(modelData.favorite_token || "").length > 0)
                                    onClicked: {
                                        if (modelData.kind === "shortcut")
                                            root.openAssociatedShortcut(modelData.reference_id,
                                                root.associationBridge.selectedWorkspaceId)
                                        else
                                            root.openAssociatedFavorite(modelData.favorite_route,
                                                modelData.reference_kind, modelData.favorite_token)
                                    }
                                }
                                ZDButton {
                                    objectName: "useWorkspaceClipboardPreset_" + modelData.reference_id
                                    visible: modelData.kind === "clipboard_preset"
                                    text: "使用预设"
                                    enabled: modelData.available && root.associationBridge.enabled
                                    onClicked: root.applyAssociatedClipboardPreset(
                                        modelData.reference_id,
                                        root.associationBridge.selectedWorkspaceId)
                                }
                                ZDButton {
                                    objectName: "removeWorkspaceAssociation_" + modelData.kind
                                        + "_" + modelData.reference_id
                                    text: "解除关联"
                                    enabled: root.associationBridge.enabled
                                        && workspaceCore.selectedId.length > 0
                                    onClicked: {
                                        if (modelData.kind === "favorite")
                                            root.associationBridge.disassociateFavorite(
                                                modelData.reference_kind, modelData.reference_id)
                                        else if (modelData.kind === "clipboard_preset")
                                            root.associationBridge.removeClipboardPreset(modelData.reference_id)
                                        else
                                            root.associationBridge.removeShortcut(modelData.reference_id)
                                    }
                                }
                            }
                        }

                        Label {
                            visible: root.associationBridge.associations.length === 0
                            text: "当前工作空间没有关联对象。"
                            color: Theme.Palette.textMuted
                            font.pixelSize: 11
                        }

                        Label { text: "关联现有收藏"; color: Theme.Palette.textBody; font.pixelSize: 11 }
                        RowLayout {
                            Layout.fillWidth: true
                            ZDComboBox {
                                accessibleLabel: "关联收藏"
                                id: workspaceFavoriteChoice
                                objectName: "workspaceFavoriteChoice"
                                Layout.fillWidth: true
                                model: root.associationBridge.favoriteOptions
                                textRole: "label"
                                enabled: root.associationBridge.enabled && workspaceCore.selectedEnabled
                            }
                            ZDButton {
                                objectName: "addWorkspaceFavoriteAssociation"
                                text: "关联收藏"
                                enabled: workspaceFavoriteChoice.currentIndex >= 0
                                    && root.associationBridge.enabled && workspaceCore.selectedEnabled
                                onClicked: {
                                    const item = root.associationBridge.favoriteOptions[workspaceFavoriteChoice.currentIndex]
                                    if (item)
                                        root.associationBridge.associateFavorite(item.kind, item.target_id)
                                }
                            }
                        }

                        Label { text: "保存剪贴板转换预设（不含正文）"; color: Theme.Palette.textBody; font.pixelSize: 11 }
                        ZDTextField {
                            id: workspacePresetName
                            objectName: "workspaceClipboardPresetName"
                            Layout.fillWidth: true
                            placeholderText: "预设名称"
                            enabled: root.associationBridge.enabled && workspaceCore.selectedEnabled
                        }
                        RowLayout {
                            Layout.fillWidth: true
                            ZDComboBox {
                                accessibleLabel: "剪贴板预设操作"
                                id: workspacePresetOperation
                                objectName: "workspaceClipboardPresetOperation"
                                Layout.fillWidth: true
                                model: root.clipboardBridge.operationOptions
                                textRole: "label"
                                valueRole: "id"
                                enabled: root.associationBridge.enabled && workspaceCore.selectedEnabled
                            }
                            ZDButton {
                                objectName: "addWorkspaceClipboardPreset"
                                text: "保存预设关联"
                                enabled: workspacePresetName.text.trim().length > 0
                                    && workspacePresetOperation.currentIndex >= 0
                                    && root.associationBridge.enabled && workspaceCore.selectedEnabled
                                onClicked: {
                                    const operation = workspacePresetOperation.currentValue
                                    if (operation && root.associationBridge.associateClipboardPreset(
                                            workspacePresetName.text, "", [operation]))
                                        workspacePresetName.clear()
                                }
                            }
                        }

                        Label { text: "关联快捷入口"; color: Theme.Palette.textBody; font.pixelSize: 11 }
                        RowLayout {
                            Layout.fillWidth: true
                            ZDComboBox {
                                accessibleLabel: "关联快捷入口"
                                id: workspaceShortcutChoice
                                objectName: "workspaceShortcutChoice"
                                Layout.fillWidth: true
                                model: root.associationBridge.shortcutOptions
                                textRole: "label"
                                enabled: root.associationBridge.enabled && workspaceCore.selectedEnabled
                            }
                            ZDButton {
                                objectName: "addWorkspaceShortcutAssociation"
                                text: "关联入口"
                                enabled: workspaceShortcutChoice.currentIndex >= 0
                                    && root.associationBridge.enabled && workspaceCore.selectedEnabled
                                onClicked: {
                                    const item = root.associationBridge.shortcutOptions[workspaceShortcutChoice.currentIndex]
                                    if (item)
                                        root.associationBridge.associateShortcut(item.command_id)
                                }
                            }
                        }
                    }

                    SectionCard {
                        objectName: "workspaceRuntimeWindowCard"
                        visible: root.workspaceDetailTab === "activity" && root.windowLab.liveMode
                        Layout.fillWidth: true
                        title: "应用运行与窗口状态"
                        subtitle: "状态只在你点击刷新时读取；不会自动启动、关闭或切换应用。"
                        RowLayout {
                            Layout.fillWidth: true
                            Label { Layout.fillWidth: true; text: root.safeStatus(root.windowLab.status); color: Theme.Palette.textMuted; wrapMode: Text.Wrap; font.pixelSize: 10 }
                            ZDButton {
                                objectName: "refreshWorkspaceRuntimeWindows"
                                text: "刷新运行状态"
                                enabled: root.windowLab.liveMode
                                onClicked: root.windowLab.refreshWorkspaceRuntime()
                            }
                        }
                        Repeater {
                            model: root.windowLab.workspaceRows
                            delegate: Rectangle {
                                required property var modelData
                                visible: modelData.name === workspaceCore.savedName
                                Layout.fillWidth: true
                                implicitHeight: workspaceRuntimeText.implicitHeight + 16
                                radius: 8
                                color: Theme.Palette.surfaceSoft
                                border.color: Theme.Palette.borderSubtle
                                Label {
                                    id: workspaceRuntimeText
                                    anchors.fill: parent
                                    anchors.margins: 8
                                    text: modelData.name + " · v" + modelData.version + "\n" + modelData.application_summary
                                    color: Theme.Palette.textBody
                                    font.pixelSize: 10
                                    wrapMode: Text.Wrap
                                }
                            }
                        }
                    }

                    SectionCard {
                        objectName: "workspacePlanCard"
                        visible: root.workspaceDetailTab === "activity"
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
                                ? (root.productSession
                                    ? "生成预览会在本机保存任务、计划、逐项检查和权限记录；这不是只读查询。此处不会授权或执行。"
                                    : "生成预览会在本次临时数据中写入任务、计划、逐项检查和权限记录；这不是只读查询。此处不会授权或执行。")
                                : (root.productSession
                                    ? "当前启动前计划服务未启用；不会生成计划、授权或执行。"
                                    : "计划预览仅在明确启用的临时测试模式提供；当前不会生成计划、授权或执行。")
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
                            ZDButton {
                                objectName: "generateLaunchPlan"
                                width: Math.max(160, implicitWidth)
                                text: "生成启动前计划"
                                highlighted: true
                                visible: !root.executionLab.enabled
                                enabled: planPreview.canGenerate
                                    && workspaceCore.selectedId.length > 0
                                    && workspaceCore.selectedEnabled
                                    && workspaceCore.items.length > 0
                                    && !workspaceCore.stale
                                onClicked: planPreview.generate()
                            }
                            ZDButton {
                                objectName: "cancelLaunchPlan"
                                text: "取消计划并核查"
                                visible: planPreview.canCancel
                                enabled: planPreview.canCancel
                                onClicked: planPreview.cancelPlan()
                            }
                            ZDButton {
                                objectName: "recheckLaunchPlan"
                                text: "复核计划状态"
                                visible: planPreview.canRecheck
                                enabled: planPreview.canRecheck
                                onClicked: planPreview.recheck()
                            }
                            Label {
                                objectName: "planExecutionDisabledNotice"
                                text: "不会授权或启动程序"
                                visible: !root.executionLab.enabled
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
                        objectName: "userSelectedApplicationCard"
                        visible: root.workspaceDetailTab === "overview"
                            && root.userApplicationBridge.enabled && workspaceCore.userApplicationLabEnabled
                        Layout.fillWidth: true
                        title: "登记本机应用"
                        subtitle: "逐个选择并登记 .exe；支持多个目标，但不扫描、不接受命令参数。"

                        StatusNotice {
                            objectName: "userSelectedApplicationRiskNotice"
                            Layout.fillWidth: true
                            warning: true
                    text: root.productSession
                        ? "每个目标需单独登记与授权，随后还要核对完整启动预览并逐项确认。掌灯只检查你选中的应用文件，不扫描其他目录。"
                        : "临时测试模式允许在明确确认后按工作空间顺序启动所选应用。每个目标需单独登记与授权，之后还需对完整预览再次确认。只检查所选应用文件。"
                        }

                        Label {
                            objectName: "userSelectedApplicationName"
                            Layout.fillWidth: true
                            text: root.userApplicationBridge.selectedName.length > 0
                                ? "当前选择：" + root.userApplicationBridge.selectedName
                                : "尚未选择应用。"
                            color: Theme.Palette.textBody
                            wrapMode: Text.Wrap
                        }

                        StatusNotice {
                            objectName: "userSelectedApplicationStatus"
                            Layout.fillWidth: true
                            warning: root.userApplicationBridge.unresolved
                            text: root.safeStatus(root.userApplicationBridge.status)
                        }

                        Repeater {
                            objectName: "registeredWorkspaceApplications"
                            model: root.userApplicationBridge.registeredTargets
                            delegate: Rectangle {
                                required property var modelData
                                Layout.fillWidth: true
                                implicitHeight: registeredApplicationFacts.implicitHeight + 16
                                radius: 8
                                color: Theme.Palette.surfaceSoft
                                border.color: modelData.target_id === root.userApplicationBridge.selectedTargetId
                                    ? Theme.Palette.borderAccent : Theme.Palette.borderSubtle
                                RowLayout {
                                    anchors.fill: parent
                                    anchors.margins: 8
                                    Label {
                                        id: registeredApplicationFacts
                                        Layout.fillWidth: true
                                        text: modelData.display_name + " · #" + modelData.target_id + " · "
                                            + (modelData.authorized ? "已单独授权" : "尚未授权") + " · "
                                            + (modelData.available ? "文件身份可用" : "文件身份需核验")
                                            + (String(modelData.reason || "").length > 0
                                                ? "\n" + modelData.reason : "")
                                        color: Theme.Palette.textBody
                                        font.pixelSize: 11
                                        wrapMode: Text.Wrap
                                    }
                                    ZDButton {
                                        objectName: "selectRegisteredWorkspaceApplication_" + modelData.target_id
                                        text: modelData.target_id === root.userApplicationBridge.selectedTargetId
                                            ? "当前目标" : "选择"
                                        enabled: modelData.target_id !== root.userApplicationBridge.selectedTargetId
                                            && !root.userApplicationBridge.unresolved
                                        onClicked: root.userApplicationBridge.selectRegisteredTarget(modelData.target_id)
                                    }
                                }
                            }
                        }

                        Flow {
                            Layout.fillWidth: true
                            spacing: 8
                            ZDButton {
                                objectName: "chooseUserApplicationExecutable"
                                text: "选择 .exe 文件"
                                enabled: !root.userApplicationBridge.unresolved
                                onClicked: userApplicationFileDialog.open()
                            }
                            ZDButton {
                                objectName: "registerUserApplication"
                                text: "登记所选应用"
                                enabled: root.userApplicationBridge.canRegister
                                onClicked: registerUserApplicationDialog.open()
                            }
                            ZDButton {
                                objectName: "addUserApplicationToWorkspace"
                                text: "加入工作空间草稿"
                                visible: root.userApplicationBridge.registered
                                enabled: root.userApplicationBridge.canAddToWorkspace
                                onClicked: root.userApplicationBridge.addSelectedTargetToWorkspace()
                            }
                            ZDButton {
                                objectName: "authorizeUserApplication"
                                text: "单独授权此目标"
                                visible: root.userApplicationBridge.registered
                                    && !root.userApplicationBridge.authorized
                                enabled: root.userApplicationBridge.canAuthorize
                                onClicked: authorizeUserApplicationDialog.open()
                            }
                            ZDButton {
                                objectName: "revokeUserApplication"
                                text: "撤销目标授权"
                                visible: root.userApplicationBridge.authorized
                                enabled: root.userApplicationBridge.canRevoke
                                onClicked: revokeUserApplicationDialog.open()
                            }
                            ZDButton {
                                objectName: "recheckUserApplication"
                                text: "刷新核对登记状态"
                                visible: root.userApplicationBridge.unresolved
                                onClicked: root.userApplicationBridge.recheck()
                            }
                        }

                        Label {
                            objectName: "userApplicationSaveInstruction"
                            visible: root.userApplicationBridge.registered
                                && !root.userApplicationBridge.authorized
                            Layout.fillWidth: true
                            text: "加入草稿后请先用工作空间的“保存”按钮。保存完成后才可单独授权；授权不会自动启动应用。"
                            color: Theme.Palette.textSubtle
                            wrapMode: Text.Wrap
                            font.pixelSize: 11
                        }
                    }

                    SectionCard {
                        objectName: "workspaceExecutionCard"
                        visible: root.workspaceDetailTab === "activity" && root.executionLab.enabled
                        Layout.fillWidth: true
                        title: workspaceCore.userApplicationLabEnabled
                            ? "多应用工作空间启动" : "固定测试目标启动"
                        subtitle: "仅限已保存的隔离工作空间 v" + workspaceCore.version

                        StatusNotice {
                            objectName: "workspaceExecutionRiskNotice"
                            Layout.fillWidth: true
                            warning: true
                            text: workspaceCore.userApplicationLabEnabled
                                ? "本模式会按工作空间保存顺序调用本地启动服务，可能真实启动多个明确选择的本机 .exe。每个目标需单独授权，并对完整列表再次确认；单项失败或结果未知不会自动重试或终止其他应用。进程创建不代表应用已完全加载。"
                                : "本次实验会启动固定的本机测试程序。必须先保存配置、生成启动预览，再逐次明确授权。目标运行后会自行退出；不启动其他应用、不执行命令或打开文件夹。"
                        }

                        StatusNotice {
                            objectName: "workspaceExecutionStatus"
                            Layout.fillWidth: true
                            warning: root.executionLab.state === "unknown"
                                || root.executionLab.state === "failed"
                                || root.executionLab.state === "stale"
                            text: root.safeStatus(root.executionLab.status)
                        }

                        Label {
                            objectName: "workspaceExecutionResult"
                            visible: root.executionLab.resultSummary.length > 0
                            Layout.fillWidth: true
                            text: root.safeStatus(root.executionLab.resultSummary)
                            color: root.executionLab.state === "completed"
                                ? Theme.Palette.successText : Theme.Palette.textBody
                            font.pixelSize: 11
                            wrapMode: Text.Wrap
                        }

                        Repeater {
                            objectName: "workspaceExecutionItemResults"
                            model: root.executionLab.itemResults
                            delegate: Rectangle {
                                required property var modelData
                                Layout.fillWidth: true
                                implicitHeight: itemResultText.implicitHeight + 18
                                radius: 8
                                color: Theme.Palette.surfaceSoft
                                border.color: Theme.Palette.borderSubtle
                                Label {
                                    id: itemResultText
                                    anchors.fill: parent
                                    anchors.margins: 9
                                    text: (Number(modelData.item_index) + 1) + ". " + modelData.display_name
                                        + " · " + root.stateLabel(modelData.state)
                                        + (modelData.target_type === "directory"
                                            ? (modelData.shell_request_submitted === true
                                                ? " · 已提交打开请求（不代表资源管理器已就绪）"
                                                : modelData.shell_request_submitted === false
                                                    ? " · 未提交打开请求" : " · 需核查")
                                            : modelData.process_created === true
                                                ? (modelData.process_active === true ? " · 当前运行" : " · 已创建进程")
                                                : modelData.process_created === false ? " · 未创建进程" : " · 需核查")
                                    color: modelData.state === "completed"
                                        ? Theme.Palette.successText : Theme.Palette.textBody
                                    font.pixelSize: 11
                                    wrapMode: Text.Wrap
                                    verticalAlignment: Text.AlignVCenter
                                }
                            }
                        }

                        Flow {
                            Layout.fillWidth: true
                            spacing: 8
                            ZDButton {
                                objectName: "prepareWorkspaceExecutionPreview"
                                text: "生成启动预览"
                                highlighted: true
                                enabled: root.executionLab.canPrepare
                                    && (workspaceCore.selectedId === workspaceCore.executionFixtureWorkspaceId
                                        || (workspaceCore.userApplicationLabEnabled
                                            && root.userApplicationBridge.enabled))
                                    && !workspaceCore.dirty && !workspaceCore.stale
                                onClicked: root.executionLab.preparePreview()
                            }
                            ZDButton {
                                objectName: "authorizeWorkspaceExecution"
                                text: "核对并授权启动"
                                enabled: root.executionLab.canRequestConfirmation
                                onClicked: {
                                    const token = root.executionLab.issueConfirmation()
                                    if (token.length > 0) {
                                        root.executionConfirmToken = token
                                        confirmWorkspaceExecution.open()
                                    }
                                }
                            }
                            ZDButton {
                                objectName: "recheckWorkspaceExecution"
                                visible: root.executionLab.canRecheck
                                text: "刷新核对结果"
                                onClicked: root.executionLab.recheck()
                            }
                            ZDButton {
                                objectName: "cancelWorkspaceExecutionRemaining"
                                visible: root.executionLab.canCancelRemaining
                                text: "取消尚未开始的目标"
                                onClicked: cancelWorkspaceExecutionRemainingDialog.open()
                            }
                            Label {
                                objectName: "workspaceExecutionNoRepeatNotice"
                                text: root.executionLab.cancellationRequested
                                    ? "已请求停止后续目标；正在核对当前项目与剩余项目。"
                                    : root.executionLab.state === "running"
                                    || root.executionLab.state === "starting"
                                    ? "正在执行；重复启动已锁定。"
                                    : root.executionLab.state === "unknown"
                                      ? "结果待核对；当前操作保持阻止，不会重试。"
                                      : "生成预览会写入任务和审计；未确认前不会启动。"
                                color: Theme.Palette.warningStatus
                                font.pixelSize: 10
                                wrapMode: Text.Wrap
                            }
                        }
                    }

                    SectionCard {
                        objectName: "workspaceHistoryCard"
                        visible: root.workspaceDetailTab === "activity"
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
                            ZDButton {
                                objectName: "refreshWorkspaceHistory"
                                text: "刷新历史"
                                enabled: workspaceHistory.enabled && workspaceCore.selectedId.length > 0
                                onClicked: workspaceHistory.refreshForWorkspace(workspaceCore.selectedId)
                            }
                        }

                        Label {
                            objectName: "workspaceHistoryStatus"
                            visible: workspaceHistory.enabled
                                || workspaceHistory.status !== "当前模式尚未接入任务历史；没有读取记录。"
                            Layout.fillWidth: true
                            text: root.safeStatus(workspaceHistory.status)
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
                                    ZDButton {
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
                            text: root.safeStatus(workspaceHistory.status).indexOf("没有任务记录") >= 0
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
                                ZDButton {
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

    // Keep workspace management available from both the wide detail header and
    // the compact selector layout. The list itself can collapse at narrow widths.

    ActionBar {
        id: workspaceEditActionFlow
        objectName: "workspaceEditActionFlow"
        fixed: true
        visible: root.workspaceDetailTab === "overview"
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        Label {
            objectName: "workspaceActionBarStatus"
            Layout.fillWidth: true
            text: workspaceCore.stale ? "版本冲突 · 草稿已保留"
                : workspaceCore.dirty ? "草稿未保存 · v" + workspaceCore.version
                : workspaceCore.selectedId.length > 0 ? "已保存版本 v" + workspaceCore.version
                    : "请选择工作空间"
            color: workspaceCore.dirty || workspaceCore.stale
                ? Theme.Palette.warningStatus : Theme.Palette.textMuted
            font.pixelSize: Theme.Metrics.secondaryText
            Accessible.role: Accessible.StatusBar
            elide: Text.ElideRight
        }
        ZDButton {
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
        ZDButton {
            objectName: "saveCoreWorkspace"
            text: "保存修改"
            accessibleLabel: "保存修改；仅在草稿有效且未发生版本冲突时可用"
            highlighted: true
            enabled: workspaceCore.selectedEnabled && workspaceCore.dirty && !workspaceCore.stale
            onClicked: workspaceCore.saveWorkspace()
        }
    }

    ZDDialog {
        id: workspaceManagementDialog
        objectName: "workspaceManagementDialog"
        property bool isCopy: false
        property string nameText: ""
        property string descriptionText: ""
        modal: true
        focus: true
        title: isCopy ? "复制工作空间" : "新建工作空间"
        standardButtons: Dialog.NoButton
        closePolicy: Popup.CloseOnEscape
        width: Math.min(root.width - 40, 520)
        anchors.centerIn: Overlay.overlay
        contentItem: ColumnLayout {
            Label { text: "名称"; color: Theme.Palette.textBody }
            ZDTextField {
                objectName: "workspaceManagementNameInput"
                Layout.fillWidth: true
                text: workspaceManagementDialog.nameText
                selectByMouse: true
                onTextEdited: workspaceManagementDialog.nameText = text
            }
            Label { text: "说明"; color: Theme.Palette.textBody }
            TextArea {
                objectName: "workspaceManagementDescriptionInput"
                Layout.fillWidth: true
                Layout.preferredHeight: 90
                text: workspaceManagementDialog.descriptionText
                wrapMode: TextArea.Wrap
                selectByMouse: true
                onTextChanged: if (activeFocus) workspaceManagementDialog.descriptionText = text
            }
            Label {
                Layout.fillWidth: true
                text: workspaceManagementDialog.isCopy
                    ? "副本仅复制配置目标，不授予目标权限，也不会启动应用。"
                    : "新建的工作空间为空且不授予任何目标权限。"
                color: Theme.Palette.textMuted
                wrapMode: Text.Wrap
            }
        }
        footer: RowLayout {
            Item { Layout.fillWidth: true }
            ZDButton { text: "取消"; onClicked: workspaceManagementDialog.close() }
            ZDButton {
                objectName: "confirmWorkspaceManagement"
                text: workspaceManagementDialog.isCopy ? "确认复制" : "创建"
                highlighted: true
                enabled: workspaceManagementDialog.nameText.trim().length > 0
                onClicked: {
                    if (workspaceManagementDialog.isCopy)
                        workspaceCore.copySelectedWorkspace(workspaceManagementDialog.nameText)
                    else
                        workspaceCore.createWorkspace(workspaceManagementDialog.nameText,
                                                      workspaceManagementDialog.descriptionText)
                    workspaceManagementDialog.close()
                }
            }
        }
        onOpened: {
            if (!isCopy) {
                nameText = ""
                descriptionText = ""
            }
        }
    }

    ZDDialog {
        id: workspaceEnabledDialog
        objectName: "workspaceEnabledDialog"
        modal: true
        focus: true
        title: root.pendingWorkspaceEnabled ? "启用此工作空间？" : "停用此工作空间？"
        standardButtons: Dialog.NoButton
        closePolicy: Popup.CloseOnEscape
        width: Math.min(root.width - 40, 500)
        anchors.centerIn: Overlay.overlay
        contentItem: Label {
            text: root.pendingWorkspaceEnabled
                ? "启用只恢复工作空间配置的可用状态，不会授予应用或目录权限，也不会启动任何目标。"
                : "停用会使新预览拒绝该工作空间；已启动的外部应用不会被关闭。"
            color: Theme.Palette.textBody
            wrapMode: Text.Wrap
        }
        footer: RowLayout {
            Item { Layout.fillWidth: true }
            ZDButton { text: "取消"; onClicked: workspaceEnabledDialog.close() }
            ZDButton {
                objectName: "confirmWorkspaceEnabledChange"
                text: root.pendingWorkspaceEnabled ? "确认启用" : "确认停用"
                highlighted: true
                onClicked: {
                    workspaceCore.setSelectedWorkspaceEnabled(root.pendingWorkspaceEnabled)
                    workspaceEnabledDialog.close()
                }
            }
        }
    }

    ZDDialog {
        id: deleteWorkspaceDialog
        objectName: "deleteWorkspaceDialog"
        modal: true
        focus: true
        title: "删除此工作空间？"
        standardButtons: Dialog.NoButton
        closePolicy: Popup.CloseOnEscape
        width: Math.min(root.width - 40, 520)
        anchors.centerIn: Overlay.overlay
        contentItem: Label {
            text: "将删除“" + workspaceCore.savedName + "”的配置。应用登记、目录权限及既有历史不会因此删除；若现有记录仍有关联，删除会被拒绝。"
            color: Theme.Palette.textBody
            wrapMode: Text.Wrap
        }
        footer: RowLayout {
            Item { Layout.fillWidth: true }
            ZDButton { text: "保留"; onClicked: deleteWorkspaceDialog.close() }
            ZDButton {
                objectName: "confirmDeleteWorkspace"
                text: "确认删除配置"
                onClicked: {
                    workspaceCore.deleteSelectedWorkspace()
                    deleteWorkspaceDialog.close()
                }
            }
        }
    }

    ZDDialog {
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
            ZDButton {
                text: "保留草稿"
                onClicked: confirmDiscardDialog.close()
            }
            ZDButton {
                text: "丢弃并重新读取"
                highlighted: true
                onClicked: {
                    workspaceCore.discardAndReload()
                    confirmDiscardDialog.close()
                }
            }
        }
    }

    FileDialog {
        id: userApplicationFileDialog
        objectName: "userApplicationFileDialog"
        title: "选择一个本机 Windows 应用"
        fileMode: FileDialog.OpenFile
        nameFilters: ["Windows 应用程序 (*.exe)"]
        onAccepted: {
            if (selectedFile && selectedFile.toLocalFile().length > 0)
                root.userApplicationBridge.selectExecutable(selectedFile.toLocalFile())
        }
    }

    ZDDialog {
        id: registerUserApplicationDialog
        objectName: "registerUserApplicationDialog"
        modal: true
        focus: true
        title: "登记所选应用？"
        standardButtons: Dialog.NoButton
        closePolicy: Popup.CloseOnEscape
        width: Math.min(root.width - 40, 520)
        anchors.centerIn: Overlay.overlay
        contentItem: Label {
            text: root.productSession
                ? "只登记当前选中的单个应用文件，不扫描其他目录。登记不会授予启动权限，也不会启动程序；之后仍需单独授权。"
                : "只登记当前选中的单个测试应用文件，不扫描其他目录。此步骤不会启动程序；后续操作仍需单独确认。"
            color: Theme.Palette.textBody
            wrapMode: Text.Wrap
        }
        footer: RowLayout {
            Item { Layout.fillWidth: true }
            ZDButton { text: "返回"; onClicked: registerUserApplicationDialog.close() }
            ZDButton {
                objectName: "confirmRegisterUserApplication"
                text: "确认登记"
                highlighted: true
                onClicked: {
                    root.userApplicationBridge.registerSelected()
                    registerUserApplicationDialog.close()
                }
            }
        }
    }

    ZDDialog {
        id: authorizeUserApplicationDialog
        objectName: "authorizeUserApplicationDialog"
        modal: true
        focus: true
        title: "单独授权此目标？"
        standardButtons: Dialog.NoButton
        closePolicy: Popup.CloseOnEscape
        width: Math.min(root.width - 40, 520)
        anchors.centerIn: Overlay.overlay
        contentItem: Label {
            text: root.productSession
                ? "确认后，掌灯可将此已登记应用纳入启动预览。授权不会启动程序；启动前仍需再次核对并明确确认。"
                : "确认后，此测试应用可进入当前实验的启动预览。授权不会启动程序；启动前仍需再次明确确认。"
            color: Theme.Palette.textBody
            wrapMode: Text.Wrap
        }
        footer: RowLayout {
            Item { Layout.fillWidth: true }
            ZDButton { text: "取消"; onClicked: authorizeUserApplicationDialog.close() }
            ZDButton {
                objectName: "confirmAuthorizeUserApplication"
                text: "确认目标授权"
                highlighted: true
                onClicked: {
                    root.userApplicationBridge.authorizeSelectedTarget()
                    authorizeUserApplicationDialog.close()
                }
            }
        }
    }

    ZDDialog {
        id: revokeUserApplicationDialog
        objectName: "revokeUserApplicationDialog"
        modal: true
        focus: true
        title: "撤销此应用授权？"
        standardButtons: Dialog.NoButton
        closePolicy: Popup.CloseOnEscape
        width: Math.min(root.width - 40, 480)
        anchors.centerIn: Overlay.overlay
        contentItem: Label {
            text: "撤销后，未开始的旧预览不能继续使用。此操作不删除已保存的工作空间或任务历史。"
            color: Theme.Palette.textBody
            wrapMode: Text.Wrap
        }
        footer: RowLayout {
            Item { Layout.fillWidth: true }
            ZDButton { text: "保留授权"; onClicked: revokeUserApplicationDialog.close() }
            ZDButton {
                objectName: "confirmRevokeUserApplication"
                text: "确认撤权"
                onClicked: {
                    root.userApplicationBridge.revokeSelectedTarget()
                    revokeUserApplicationDialog.close()
                }
            }
        }
    }

    ZDDialog {
        id: cancelWorkspaceExecutionRemainingDialog
        objectName: "cancelWorkspaceExecutionRemainingDialog"
        modal: true
        focus: true
        title: "取消尚未开始的目标？"
        standardButtons: Dialog.NoButton
        closePolicy: Popup.CloseOnEscape
        width: Math.min(root.width - 40, 520)
        anchors.centerIn: Overlay.overlay
        contentItem: Label {
            objectName: "cancelWorkspaceExecutionRemainingNotice"
            text: root.productSession
                ? "此操作会请求停止尚未开始的后续目标。已经启动的应用不会被关闭或撤销；页面将核对当前及剩余目标的结果。"
                : "此操作会请求停止尚未开始的后续测试目标。已经启动的程序不会被关闭；页面将核对当前及剩余目标的结果。"
            color: Theme.Palette.textBody
            wrapMode: Text.Wrap
        }
        footer: RowLayout {
            Item { Layout.fillWidth: true }
            ZDButton { text: "继续执行"; onClicked: cancelWorkspaceExecutionRemainingDialog.close() }
            ZDButton {
                objectName: "confirmCancelWorkspaceExecutionRemaining"
                text: "确认取消后续目标"
                onClicked: {
                    root.executionLab.cancelRemaining()
                    cancelWorkspaceExecutionRemainingDialog.close()
                }
            }
        }
    }

    ZDDialog {
        id: confirmWorkspaceExecution
        objectName: "confirmWorkspaceExecutionDialog"
        modal: true
        focus: true
        title: workspaceCore.userApplicationLabEnabled
            ? "授权并启动所选应用？" : "授权并启动固定测试目标？"
        standardButtons: Dialog.NoButton
        closePolicy: Popup.CloseOnEscape
        width: Math.min(root.width - 40, 540)
        anchors.centerIn: Overlay.overlay
        contentItem: Label {
            objectName: "workspaceExecutionConfirmationText"
            text: workspaceCore.userApplicationLabEnabled
                ? (root.productSession
                    ? "即将按顺序请求启动你选择并登记的应用。掌灯会核对保存版本、文件身份和逐项目标权限，并使用本次单次许可。结果只说明启动请求和首次观察，不保证应用已完全加载；记录保存在本地数据中。启动后的应用可能按自身行为访问数据；掌灯仅检查你选择的应用文件。"
                    : "即将按顺序请求启动你选择并登记的测试应用。掌灯会核对保存版本、文件身份和逐项目标权限；结果只说明启动请求和首次观察，不保证应用已完全加载。")
                : "即将请求启动本次临时测试中的固定示例目标。目标会自行退出；本次启动与记录仅用于测试，不会启动其他应用、执行脚本或打开目录。"
            color: Theme.Palette.textBody
            wrapMode: Text.Wrap
        }
        footer: RowLayout {
            spacing: 8
            Item { Layout.fillWidth: true }
            ZDButton {
                objectName: "cancelWorkspaceExecutionConfirmation"
                text: "取消授权"
                onClicked: {
                    if (root.executionConfirmToken.length > 0)
                        root.executionLab.cancelConfirmation(root.executionConfirmToken)
                    root.executionConfirmToken = ""
                    confirmWorkspaceExecution.close()
                }
            }
            ZDButton {
                objectName: "confirmWorkspaceExecutionStart"
                text: "明确授权并启动"
                highlighted: true
                onClicked: {
                    const token = root.executionConfirmToken
                    root.executionConfirmToken = ""
                    root.executionLab.confirmAndStart(token)
                    confirmWorkspaceExecution.close()
                }
            }
        }
        onClosed: {
            if (root.executionConfirmToken.length > 0) {
                root.executionLab.cancelConfirmation(root.executionConfirmToken)
                root.executionConfirmToken = ""
            }
        }
    }
}
