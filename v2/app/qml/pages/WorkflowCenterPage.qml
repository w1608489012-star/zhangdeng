import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../theme" as Theme

Item {
    id: root
    objectName: "workflowCenterPage"
    signal navigate(string route)
    readonly property bool workflowBridgeConnected:
        typeof workflowCenter !== "undefined" && workflowCenter !== null
    readonly property var workflowBridge: root.workflowBridgeConnected ? workflowCenter : ({
        enabled: false, status: "工作流服务未连接；不会读取正式工作流数据。",
        dirty: false, hasExecutionPending: false, executionUnresolved: false,
        hasPending: false, hasActiveRun: false, unresolved: false, runnerBusy: false,
        crossModuleEnabled: false, manualRunEnabled: false, automationSourceEnabled: false,
        persistentConfigurationEnabled: false,
        currentRun: null, currentRunId: "", currentRunState: "unavailable",
        pendingApproval: null, pendingApprovalStatus: "审批服务未接入。",
        automationRecoveryCandidates: [], automationRecoveryStatus: "自动化恢复服务未接入。",
        canLoadOfflineExample: false, canResumeApprovedRun: false,
        canEditSelected: false, canEditDraft: false, hasEditConflict: false,
        draftDescription: "", draftName: "", draftSteps: [], items: [], workspaces: [],
        executionPreview: ({}), preview: ({}), selectedDetail: null, selectedRun: null,
        selectedRunEvents: [], runHistory: [], selectedWorkflowId: "", selectedVersion: 0,
        selectRun: function() { return false }, selectWorkflow: function() { return false },
        addStep: function() { return false }, addWorkspaceFlow: function() { return false },
        beginCopySelected: function() { return false }, beginNew: function() { return false },
        cancelDraft: function() { return false }, cancelExecutionIntent: function() { return false },
        cancelIntent: function() { return false }, cancelRun: function() { return false },
        confirmExecution: function() { return false }, confirmIntent: function() { return false },
        decideApproval: function() { return false }, loadOfflineExample: function() { return false },
        moveStep: function() { return false }, prepareDelete: function() { return "" },
        prepareDisable: function() { return "" }, prepareEnable: function() { return "" },
        prepareManualRun: function() { return "" }, prepareSave: function() { return "" },
        recoverAutomationRun: function() { return false }, refresh: function() { return false },
        refreshApprovals: function() { return false }, refreshRuns: function() { return false },
        removeStep: function() { return false }, resumeApprovedRun: function() { return false },
        reviewUnresolved: function() { return false }, setCategoryFilter: function() { return false },
        setDraftDescription: function() { return false }, setDraftName: function() { return false },
        setDraftStepField: function() { return false }, setSearchQuery: function() { return false },
        validateDraft: function() { return false }
    })
    property string selectedSection: "workflows"
    property string intentToken: ""
    property string executionIntentToken: ""
    property string executionOperation: ""
    property string approvalId: ""
    property string approvalRunId: ""
    property string approvalPlanVersion: ""
    property bool approvalDecision: false
    property string workspaceApprovalPrompt: "确认后按已保存顺序启动当前已授权应用"
    property string newStepChoice: "device_status"
    property var stepOptions: [
        {type: "device_status", label: "设备状态摘要"},
        {type: "diagnostic_summary", label: "本地诊断摘要"},
        {type: "execution_summary", label: "执行记录摘要"},
        {type: "notification", label: "本地提醒记录（不发送系统通知）"},
        {type: "record_event", label: "本地事件记录"}
    ]

    function stepLabel(type) {
        for (var i = 0; i < stepOptions.length; ++i)
            if (stepOptions[i].type === type)
                return stepOptions[i].label
        if (type === "workspace_check") return "核对工作空间"
        if (type === "authorized_targets_check") return "核对目标授权"
        if (type === "approval") return "等待人工审批"
        if (type === "workspace_launch") return "按授权启动工作空间"
        if (type === "notification") return "本地提醒记录（不发送系统通知）"
        if (type === "record_event") return "本地事件记录"
        return "不支持的步骤"
    }
    function prepareApprovalDecision(approved) {
        var item = root.workflowBridge.pendingApproval
        if (!item || !root.workflowBridge.crossModuleEnabled)
            return false
        approvalId = item.approval_id
        approvalRunId = item.run_id
        approvalPlanVersion = item.plan_version
        approvalDecision = approved
        workflowApprovalConfirmation.open()
        return true
    }
    function decideApproval() {
        var id = approvalId
        var runId = approvalRunId
        var planVersion = approvalPlanVersion
        var approved = approvalDecision
        approvalId = ""
        approvalRunId = ""
        approvalPlanVersion = ""
        workflowApprovalConfirmation.close()
        var ok = root.workflowBridge.decideApproval(id, runId, planVersion, approved)
        root.workflowBridge.refreshRuns()
        return ok
    }
    function selectSection(value) {
        if (["workflows", "editor", "preview"].indexOf(value) < 0)
            return false
        selectedSection = value
        return true
    }
    function prepareSavePreview() {
        if (!root.workflowBridge.validateDraft())
            return false
        var token = root.workflowBridge.prepareSave()
        if (!token)
            return false
        intentToken = token
        workflowPreview.open()
        return true
    }
    function confirmSave() {
        var token = intentToken
        if (!token)
            return false
        intentToken = ""
        var ok = root.workflowBridge.confirmIntent(token)
        workflowPreview.close()
        selectedSection = "workflows"
        return ok
    }
    function cancelPreview() {
        if (intentToken) {
            root.workflowBridge.cancelIntent(intentToken)
            intentToken = ""
        }
        workflowPreview.close()
    }
    function prepareDelete() {
        var token = root.workflowBridge.prepareDelete()
        if (!token)
            return false
        intentToken = token
        deleteWorkflowDialog.open()
        return true
    }
    function confirmDelete() {
        var token = intentToken
        if (!token)
            return false
        intentToken = ""
        var ok = root.workflowBridge.confirmIntent(token)
        deleteWorkflowDialog.close()
        selectedSection = "workflows"
        return ok
    }
    function cancelDelete() {
        if (intentToken) {
            root.workflowBridge.cancelIntent(intentToken)
            intentToken = ""
        }
        deleteWorkflowDialog.close()
    }
    function cancelPendingForSafety() {
        if (root.workflowBridge.hasExecutionPending) {
            if (!executionIntentToken || !root.workflowBridge.cancelExecutionIntent(executionIntentToken))
                return false
            executionIntentToken = ""
            executionOperation = ""
            workflowExecutionConfirmation.close()
            return true
        }
        if (!root.workflowBridge.hasPending)
            return true
        if (!intentToken)
            return false
        var preview = root.workflowBridge.preview
        var token = intentToken
        if (!root.workflowBridge.cancelIntent(token))
            return false
        intentToken = ""
        workflowPreview.close()
        deleteWorkflowDialog.close()
        selectedSection = preview && preview.operation === "delete" ? "workflows" : "editor"
        return true
    }

    function prepareExecution(operation) {
        if (!root.workflowBridge.manualRunEnabled || !root.workflowBridge.selectedDetail)
            return false
        var selected = root.workflowBridge.selectedDetail
        var token = operation === "enable"
                ? root.workflowBridge.prepareEnable(selected.workflow_id, selected.version)
                : (operation === "disable"
                   ? root.workflowBridge.prepareDisable(selected.workflow_id, selected.version)
                   : root.workflowBridge.prepareManualRun(selected.workflow_id, selected.version))
        if (!token)
            return false
        executionIntentToken = token
        executionOperation = operation
        workflowExecutionConfirmation.open()
        return true
    }

    function confirmExecution() {
        var token = executionIntentToken
        if (!token)
            return false
        executionIntentToken = ""
        var ok = root.workflowBridge.confirmExecution(token)
        workflowExecutionConfirmation.close()
        root.workflowBridge.refreshRuns()
        return ok
    }

    function cancelExecution() {
        if (executionIntentToken)
            root.workflowBridge.cancelExecutionIntent(executionIntentToken)
        executionIntentToken = ""
        executionOperation = ""
        workflowExecutionConfirmation.close()
    }

    Component.onCompleted: {
        if (root.workflowBridge.enabled)
            root.workflowBridge.refresh()
    }

    ScrollView {
        objectName: "workflowCenterScroll"
        anchors.fill: parent
        clip: true
        contentWidth: availableWidth
        ScrollBar.vertical: ZDScrollBar { policy: ScrollBar.AsNeeded }
        ColumnLayout {
            width: parent.width
            spacing: Theme.Palette.contentSpacing
            RowLayout {
                Layout.fillWidth: true
                Layout.leftMargin: Theme.Palette.pageMargin
                Layout.rightMargin: Theme.Palette.pageMargin
                Layout.topMargin: Theme.Palette.pageMargin
                Label { Layout.fillWidth: true; text: "工作流中心"; color: Theme.Palette.textPrimary; font.pixelSize: 24; font.weight: Font.DemiBold }
                ZDButton { objectName: "workflowBackToFeatures"; text: "全部功能"; onClicked: root.navigate("all") }
            }
            StatusNotice {
                objectName: "workflowServiceNotice"
                Layout.fillWidth: true
                Layout.leftMargin: Theme.Palette.pageMargin
                Layout.rightMargin: Theme.Palette.pageMargin
                warning: !root.workflowBridge.enabled || root.workflowBridge.unresolved
                text: root.workflowBridge.enabled
                      ? (root.workflowBridge.crossModuleEnabled
                         ? "持久隔离会话：工作流由本地服务运行。工作空间启动需先授权工作流，再逐项核对应用身份与权限，并在运行中单独人工审批；不会自动批准后续步骤。"
                         : (root.workflowBridge.manualRunEnabled
                            ? "隔离手动运行模式：只有用户分别确认授权与运行后，本地服务才处理批准的步骤；不启动外部程序、工作空间或自动调度。"
                            : "仅管理隔离数据库中的工作流定义。保存后的配置仍停用且未经授权；当前未开放授权、调度或运行。"))
                      : "当前模式未接入隔离工作流配置；不会读取正式工作流数据。"
            }
            SectionCard {
                Layout.fillWidth: true
                Layout.leftMargin: Theme.Palette.pageMargin
                Layout.rightMargin: Theme.Palette.pageMargin
                title: "配置与版本"
                subtitle: "工作流配置与个人技能卡不同；本页仅保存经本地服务校验的步骤定义。"
                ZDTabBar {
                    id: workflowSectionTabs
                    objectName: "workflowSectionTabs"
                    Layout.fillWidth: true
                    currentIndex: ["workflows", "editor", "preview"].indexOf(root.selectedSection)
                    Repeater {
                        model: [{id:"workflows",label:"配置列表"},{id:"editor",label:"编辑配置"},{id:"preview",label:"保存预览"}]
                        delegate: ZDTabButton {
                            required property var modelData
                            objectName: "workflowTab_" + modelData.id
                            text: modelData.label
                            Layout.fillWidth: true
                            onClicked: root.selectSection(modelData.id)
                        }
                    }
                }
                StatusNotice {
                    id: workflowCenterStatusNotice
                    objectName: "workflowCenterStatus"
                    visible: root.workflowBridge.enabled || root.workflowBridge.unresolved
                    Layout.fillWidth: true
                    warning: root.workflowBridge.unresolved || !root.workflowBridge.enabled
                    text: root.workflowBridge.status
                }
                StatusNotice {
                    objectName: "workflowUnresolvedNotice"
                    visible: root.workflowBridge.unresolved
                    warning: true
                    Layout.fillWidth: true
                    text: "写入结果尚未核实。禁止重复保存；请使用只读复核恢复。"
                    ZDButton { objectName: "reviewWorkflowUnknown"; text: "只读复核"; onClicked: root.workflowBridge.reviewUnresolved() }
                }

                Item {
                    visible: root.selectedSection === "workflows"
                    Layout.fillWidth: true
                    implicitHeight: workflowList.implicitHeight
                    ColumnLayout {
                        id: workflowList
                        anchors.left: parent.left
                        anchors.right: parent.right
                        spacing: 8
                        RowLayout {
                            Layout.fillWidth: true
                            Label { Layout.fillWidth: true; text: root.workflowBridge.manualRunEnabled ? "已保存工作流配置" : "已保存配置（均为停用状态）"; color: Theme.Palette.textPrimary; font.weight: Font.DemiBold }
                            ZDButton { objectName: "refreshWorkflows"; text: "刷新"; enabled: root.workflowBridge.enabled; onClicked: root.workflowBridge.refresh() }
                            ZDButton { objectName: "newWorkflow"; text: "新建工作流"; enabled: root.workflowBridge.enabled && !root.workflowBridge.unresolved; onClicked: { if (root.workflowBridge.beginNew()) root.selectedSection = "editor" } }
                        }
                        RowLayout {
                            Layout.fillWidth: true
                            ZDTextField {
                                objectName: "workflowSearch"
                                Layout.fillWidth: true
                                placeholderText: "搜索名称、说明或步骤"
                                onTextEdited: root.workflowBridge.setSearchQuery(text)
                            }
                            ZDComboBox {
                                objectName: "workflowCategory"
                                model: [
                                    {id:"all",label:"全部分类"},
                                    {id:"local",label:"本地摘要"},
                                    {id:"workspace",label:"工作空间审批"},
                                    {id:"combined",label:"跨模块"}
                                ]
                                textRole: "label"
                                onActivated: root.workflowBridge.setCategoryFilter(model[index].id)
                            }
                        }
                        Repeater {
                            model: root.workflowBridge.items
                            delegate: ZDButton {
                                required property var modelData
                                required property int index
                                objectName: "workflowRow_" + index
                                Layout.fillWidth: true
                                text: modelData.name + "  ·  " + modelData.category_label + " · v" + modelData.version + "  ·  "
                                      + (modelData.supported ? (modelData.step_summary || "步骤摘要缺失") : "包含本页不支持的步骤")
                                      + (root.workflowBridge.manualRunEnabled
                                         ? (modelData.enabled && modelData.authorized ? "  ·  已启用 / 已授权" : "  ·  停用 / 未授权")
                                         : "  ·  停用 / 未授权")
                                highlighted: root.workflowBridge.selectedWorkflowId === modelData.workflow_id
                                enabled: root.workflowBridge.enabled && !root.workflowBridge.dirty && !root.workflowBridge.unresolved
                                onClicked: root.workflowBridge.selectWorkflow(modelData.workflow_id)
                            }
                        }
                        StatusNotice {
                            objectName: "workflowListUnavailable"
                            visible: root.workflowBridge.enabled && root.workflowBridge.items.length === 0
                                     && !workflowCenterStatusNotice.visible
                            Layout.fillWidth: true
                            text: root.workflowBridge.status
                            warning: root.workflowBridge.status.indexOf("失败") >= 0 || root.workflowBridge.status.indexOf("未知") >= 0
                        }
                        Label {
                            objectName: "workflowRunStateContract"
                            visible: root.workflowBridge.enabled
                            Layout.fillWidth: true
                            text: root.workflowBridge.manualRunEnabled
                                  ? "运行状态来自本地记录：等待运行、资源准入受阻、正在运行、已完成、失败、已取消或需要核查。"
                                  : "运行历史状态仅作识别说明；当前模式不会创建运行记录。"
                            color: Theme.Palette.textMuted
                            wrapMode: Text.Wrap
                        }
                        RowLayout {
                            visible: Boolean(root.workflowBridge.selectedDetail)
                            Layout.fillWidth: true
                            Label {
                                Layout.fillWidth: true
                                text: root.workflowBridge.selectedDetail
                                      ? "当前选择：" + root.workflowBridge.selectedDetail.name + "，版本 " + root.workflowBridge.selectedVersion
                                      : ""
                                color: Theme.Palette.textBody
                                wrapMode: Text.Wrap
                            }
                            ZDButton { objectName: "editSelectedWorkflow"; text: "继续编辑"; enabled: root.workflowBridge.enabled && root.workflowBridge.canEditSelected && !root.workflowBridge.unresolved; onClicked: root.selectedSection = "editor" }
                            ZDButton { objectName: "copySelectedWorkflow"; text: "复制为草稿"; enabled: root.workflowBridge.enabled && root.workflowBridge.canEditSelected && !root.workflowBridge.unresolved && !root.workflowBridge.dirty; onClicked: { if (root.workflowBridge.beginCopySelected()) root.selectedSection = "editor" } }
                            ZDButton { objectName: "deleteSelectedWorkflow"; text: "软删除"; enabled: root.workflowBridge.enabled && root.workflowBridge.canEditSelected && !root.workflowBridge.dirty && !root.workflowBridge.unresolved; onClicked: root.prepareDelete() }
                        }
                        Flow {
                            visible: root.workflowBridge.manualRunEnabled && Boolean(root.workflowBridge.selectedDetail)
                            Layout.fillWidth: true
                            spacing: 8
                            ZDButton {
                                objectName: "authorizeWorkflow"
                                text: "明确授权并启用"
                                enabled: root.workflowBridge.manualRunEnabled && root.workflowBridge.selectedDetail
                                         && !root.workflowBridge.selectedDetail.enabled && !root.workflowBridge.unresolved
                                         && !root.workflowBridge.hasActiveRun
                                onClicked: root.prepareExecution("enable")
                            }
                            ZDButton {
                                objectName: "disableWorkflow"
                                text: "停用并撤销授权"
                                enabled: root.workflowBridge.manualRunEnabled && root.workflowBridge.selectedDetail
                                         && root.workflowBridge.selectedDetail.enabled && !root.workflowBridge.unresolved
                                         && !root.workflowBridge.hasActiveRun
                                onClicked: root.prepareExecution("disable")
                            }
                            ZDButton {
                                objectName: "prepareManualWorkflowRun"
                                text: "预览手动运行"
                                enabled: root.workflowBridge.manualRunEnabled && root.workflowBridge.selectedDetail
                                         && root.workflowBridge.selectedDetail.enabled && !root.workflowBridge.unresolved
                                         && !root.workflowBridge.hasActiveRun
                                onClicked: root.prepareExecution("run")
                            }
                        }
                        SectionCard {
                            objectName: "workflowRunHistory"
                            visible: root.workflowBridge.manualRunEnabled
                            Layout.fillWidth: true
                            title: "运行历史（只读）"
                            subtitle: "读取本地隔离数据中的运行、步骤、事件和结果；选择历史不会重新运行。"
                            StatusNotice {
                                objectName: "workflowApprovalStatus"
                                visible: root.workflowBridge.crossModuleEnabled
                                Layout.fillWidth: true
                                warning: Boolean(root.workflowBridge.pendingApproval)
                                text: root.workflowBridge.pendingApproval
                                      ? root.workflowBridge.pendingApprovalStatus
                                      : root.workflowBridge.pendingApprovalStatus
                            }
                            SectionCard {
                                objectName: "automationWorkflowRecovery"
                                visible: root.workflowBridge.automationSourceEnabled
                                Layout.fillWidth: true
                                title: "重启后待核验的自动化工作流"
                                subtitle: "只读核对自动化来源、授权、版本、审批和步骤记录；不会自动继续。继续处理需要你逐项明确选择。"
                                StatusNotice {
                                    objectName: "automationWorkflowRecoveryStatus"
                                    Layout.fillWidth: true
                                    warning: root.workflowBridge.automationRecoveryCandidates.length > 0
                                    text: root.workflowBridge.automationRecoveryStatus
                                }
                                Repeater {
                                    model: root.workflowBridge.automationRecoveryCandidates
                                    delegate: RowLayout {
                                        required property var modelData
                                        Layout.fillWidth: true
                                        Label {
                                            Layout.fillWidth: true
                                            text: modelData.workflow_name + " · v" + modelData.workflow_version
                                                  + " · " + modelData.label + " · " + modelData.state
                                            color: Theme.Palette.textBody
                                            wrapMode: Text.Wrap
                                        }
                                        ZDButton {
                                            objectName: "recoverAutomationWorkflowRun"
                                            text: "只读核验后继续"
                                            enabled: !root.workflowBridge.runnerBusy && !root.workflowBridge.unresolved
                                                     && !root.workflowBridge.executionUnresolved
                                                     && !root.workflowBridge.dirty
                                            onClicked: root.workflowBridge.recoverAutomationRun(modelData.run_id)
                                        }
                                    }
                                }
                            }
                            SectionCard {
                                objectName: "workflowPendingApproval"
                                visible: root.workflowBridge.crossModuleEnabled && Boolean(root.workflowBridge.pendingApproval)
                                Layout.fillWidth: true
                                title: "待人工审批"
                                subtitle: "批准只处理此审批步骤；本地服务随后还会重新核验工作空间版本、应用身份与权限。"
                                Label {
                                    Layout.fillWidth: true
                                    text: root.workflowBridge.pendingApproval
                                          ? root.workflowBridge.pendingApproval.workflow_name + " · v"
                                            + root.workflowBridge.pendingApproval.workflow_version
                                            + " · " + root.workflowBridge.pendingApproval.workspace_name
                                            + " · 工作空间 v" + root.workflowBridge.pendingApproval.workspace_version
                                          : ""
                                    color: Theme.Palette.textPrimary
                                    wrapMode: Text.Wrap
                                }
                                Label {
                                    Layout.fillWidth: true
                                    text: root.workflowBridge.pendingApproval
                                          ? root.workflowBridge.pendingApproval.prompt
                                            + "\n目标：" + root.workflowBridge.pendingApproval.targets.map(function(x) {
                                                return x.name + "（" + x.state + "）"
                                              }).join("、")
                                            + "\n权限：" + root.workflowBridge.pendingApproval.required_permissions.join("、")
                                            + "\n到期：" + root.workflowBridge.pendingApproval.expires_at_utc
                                          : ""
                                    color: Theme.Palette.textBody
                                    wrapMode: Text.Wrap
                                }
                                Flow {
                                    Layout.fillWidth: true
                                    spacing: 8
                                    ZDButton {
                                        objectName: "approveWorkflowWorkspaceStep"
                                        text: "审核并批准此启动步骤"
                                        enabled: root.workflowBridge.crossModuleEnabled && root.workflowBridge.pendingApproval
                                                 && !root.workflowBridge.unresolved && !root.workflowBridge.runnerBusy
                                        onClicked: root.prepareApprovalDecision(true)
                                    }
                                    ZDButton {
                                        objectName: "rejectWorkflowWorkspaceStep"
                                        text: "拒绝并取消本次运行"
                                        enabled: root.workflowBridge.crossModuleEnabled && root.workflowBridge.pendingApproval
                                                 && !root.workflowBridge.unresolved && !root.workflowBridge.runnerBusy
                                        onClicked: root.prepareApprovalDecision(false)
                                    }
                                    ZDButton {
                                        objectName: "refreshWorkflowApprovals"
                                        text: "刷新审批状态"
                                        onClicked: root.workflowBridge.refreshApprovals()
                                    }
                                }
                            }
                            ZDButton {
                                objectName: "resumeApprovedWorkflowRun"
                                visible: root.workflowBridge.crossModuleEnabled && root.workflowBridge.canResumeApprovedRun
                                text: "继续处理已批准步骤"
                                enabled: !root.workflowBridge.runnerBusy
                                onClicked: root.workflowBridge.resumeApprovedRun()
                            }
                            RowLayout {
                                Layout.fillWidth: true
                                Label {
                                    Layout.fillWidth: true
                                    text: root.workflowBridge.currentRunId
                                          ? "当前运行：" + root.workflowBridge.currentRunId + " · " + root.workflowBridge.currentRunState
                                          : "尚无当前运行"
                                    color: Theme.Palette.textBody
                                    wrapMode: Text.Wrap
                                }
                                ZDButton { objectName: "refreshWorkflowRunHistory"; text: "刷新历史"; onClicked: root.workflowBridge.refreshRuns() }
                                ZDButton {
                                    objectName: "cancelCurrentWorkflowRun"
                                    text: root.workflowBridge.currentRun && root.workflowBridge.currentRun.cancel_requested
                                          ? "已请求取消"
                                          : "请求取消"
                                    visible: root.workflowBridge.hasActiveRun
                                    enabled: root.workflowBridge.currentRunId.length > 0
                                             && !(root.workflowBridge.currentRun
                                                  && root.workflowBridge.currentRun.cancel_requested)
                                    onClicked: root.workflowBridge.cancelRun(root.workflowBridge.currentRunId)
                                }
                            }
                            Repeater {
                                model: root.workflowBridge.runHistory
                                delegate: ZDButton {
                                    required property var modelData
                                    objectName: "workflowRunRow_" + index
                                    Layout.fillWidth: true
                                    text: "运行 " + modelData.run_id + " · v" + modelData.workflow_version + " · " + modelData.state
                                    onClicked: root.workflowBridge.selectRun(modelData.run_id)
                                }
                            }
                            Label {
                                visible: root.workflowBridge.selectedRun !== null
                                Layout.fillWidth: true
                                text: root.workflowBridge.selectedRun
                                      ? "详情：" + root.workflowBridge.selectedRun.workflow_name + " · v" + root.workflowBridge.selectedRun.workflow_version
                                        + " · " + root.workflowBridge.selectedRun.state : ""
                                color: Theme.Palette.textBody
                                wrapMode: Text.Wrap
                            }
                            Repeater {
                                model: root.workflowBridge.selectedRun ? root.workflowBridge.selectedRun.steps : []
                                delegate: Label {
                                    required property var modelData
                                    required property int index
                                    Layout.fillWidth: true
                                    text: (index + 1) + ". " + root.stepLabel(modelData.step.type) + " · " + modelData.state
                                    color: Theme.Palette.textMuted
                                    wrapMode: Text.Wrap
                                }
                            }
                            Repeater {
                                model: root.workflowBridge.selectedRunEvents
                                delegate: Label {
                                    required property var modelData
                                    Layout.fillWidth: true
                                    text: "事件：" + modelData.event_name + " · " + modelData.state
                                    color: Theme.Palette.textMuted
                                    wrapMode: Text.Wrap
                                }
                            }
                        }
                    }
                }

                Item {
                    visible: root.selectedSection === "editor"
                    Layout.fillWidth: true
                    implicitHeight: workflowEditor.implicitHeight
                    ColumnLayout {
                        id: workflowEditor
                        anchors.left: parent.left
                        anchors.right: parent.right
                        spacing: 8
                        ZDTextField {
                            objectName: "workflowDraftName"
                            Layout.fillWidth: true
                            placeholderText: "工作流名称"
                            enabled: root.workflowBridge.enabled && root.workflowBridge.canEditDraft
                            text: root.workflowBridge.draftName
                            onTextEdited: root.workflowBridge.setDraftName(text)
                        }
                        ZDTextArea {
                            objectName: "workflowDraftDescription"
                            Layout.fillWidth: true
                            Layout.preferredHeight: 74
                            placeholderText: "工作流说明（最多 500 字）"
                            wrapMode: TextEdit.Wrap
                            enabled: root.workflowBridge.enabled && root.workflowBridge.canEditDraft
                            text: root.workflowBridge.draftDescription
                            onTextChanged: if (activeFocus) root.workflowBridge.setDraftDescription(text)
                        }
                        SectionCard {
                            objectName: "workflowOfflineExamples"
                            visible: root.workflowBridge.canLoadOfflineExample
                            Layout.fillWidth: true
                            title: "内置离线示例"
                            subtitle: "只载入经过定义校验的步骤草稿；保存需另行预览确认，载入不会授权或运行。"
                            Flow {
                                Layout.fillWidth: true
                                spacing: 8
                                ZDButton {
                                    objectName: "loadDeviceHealthWorkflowExample"
                                    text: "设备健康巡查"
                                    enabled: root.workflowBridge.canLoadOfflineExample
                                    onClicked: root.workflowBridge.loadOfflineExample("device_health")
                                }
                                ZDButton {
                                    objectName: "loadLocalHealthFollowupWorkflowExample"
                                    text: "健康巡查并记录本地跟进"
                                    enabled: root.workflowBridge.canLoadOfflineExample
                                    onClicked: root.workflowBridge.loadOfflineExample("local_health_followup")
                                }
                            }
                        }
                        Label {
                            Layout.fillWidth: true
                            text: root.workflowBridge.crossModuleEnabled
                                  ? "可添加经校验的摘要和本地记录，或将一个已授权工作空间作为“检查 → 人工审批 → 启动”固定步骤组。提醒仅写入本地活动；不发送系统通知。生成运行请求不等于批准；每个外部启动仍需单独审批。"
                                  : (root.workflowBridge.persistentConfigurationEnabled
                                     ? "当前允许编辑并保存禁用态工作流草稿，包括已保存工作空间的步骤配置。此权限不核验目标身份或运行资格，也不允许启用、运行或恢复工作流；实际执行仍需单独许可、目标授权与审批。提醒仅写入隔离数据库，不发送系统通知。"
                                     : "当前允许既有的本地摘要与本地活动步骤；提醒仅写入隔离数据，不发送系统通知。工作空间步骤编辑需要独立的持久配置会话。")
                            color: Theme.Palette.textMuted
                            wrapMode: Text.Wrap
                        }
                        RowLayout {
                            Layout.fillWidth: true
                            ZDComboBox {
                                id: stepTypeChoice
                                objectName: "workflowDraftStepChoice"
                                Layout.fillWidth: true
                                model: root.stepOptions
                                textRole: "label"
                                enabled: root.workflowBridge.canEditDraft
                                onActivated: root.newStepChoice = model[index].type
                            }
                            ZDButton { objectName: "addWorkflowDraftStep"; text: "添加步骤"; enabled: root.workflowBridge.enabled && root.workflowBridge.canEditDraft; onClicked: root.workflowBridge.addStep(root.newStepChoice) }
                        }
                        SectionCard {
                            objectName: "workflowWorkspaceFlowEditor"
                            visible: root.workflowBridge.crossModuleEnabled
                                     || root.workflowBridge.persistentConfigurationEnabled
                            Layout.fillWidth: true
                            title: "添加受控工作空间步骤"
                            subtitle: root.workflowBridge.crossModuleEnabled
                                      ? "选择完整工作空间身份。编辑时重新核验应用登记、文件身份与各自启动权限。"
                                      : "仅配置禁用态工作流草稿中的工作空间步骤；不会核验或授予目标执行权限。"
                            ColumnLayout {
                                objectName: "workflowWorkspaceFlowLayout"
                                Layout.fillWidth: true
                                ZDComboBox {
                                    id: workspaceFlowChoice
                                    objectName: "workflowWorkspaceChoice"
                                    Layout.fillWidth: true
                                    model: root.workflowBridge.workspaces
                                    textRole: "label"
                                    valueRole: "workspace_id"
                                    enabled: root.workflowBridge.canEditDraft
                                             && (root.workflowBridge.crossModuleEnabled
                                              || root.workflowBridge.persistentConfigurationEnabled)
                                             && !root.workflowBridge.unresolved
                                }
                                Label {
                                    Layout.fillWidth: true
                                    visible: workspaceFlowChoice.currentIndex >= 0
                                    text: workspaceFlowChoice.currentIndex >= 0
                                          ? root.workflowBridge.workspaces[workspaceFlowChoice.currentIndex].reason
                                            + (root.workflowBridge.workspaces[workspaceFlowChoice.currentIndex].targets.length
                                               ? " · 目标：" + root.workflowBridge.workspaces[workspaceFlowChoice.currentIndex].targets.join("、") : "")
                                          : "没有可选工作空间"
                                    color: workspaceFlowChoice.currentIndex >= 0
                                           && !root.workflowBridge.workspaces[workspaceFlowChoice.currentIndex].available
                                           ? Theme.Palette.warningStatus : Theme.Palette.textMuted
                                    wrapMode: Text.Wrap
                                }
                                ZDTextField {
                                    objectName: "workflowWorkspaceApprovalPrompt"
                                    Layout.fillWidth: true
                                    placeholderText: root.workflowBridge.crossModuleEnabled
                                                     ? "本次启动审批提示（1 至 300 字）"
                                                     : "工作流保存后的审批提示（配置草稿）"
                                    text: root.workspaceApprovalPrompt
                                    enabled: root.workflowBridge.canEditDraft
                                             && (root.workflowBridge.crossModuleEnabled
                                              || root.workflowBridge.persistentConfigurationEnabled)
                                    onTextEdited: root.workspaceApprovalPrompt = text
                                }
                                ZDButton {
                                    objectName: "addWorkspaceApprovalLaunchSteps"
                                    text: root.workflowBridge.crossModuleEnabled
                                          ? "添加检查、审批和启动步骤" : "添加工作空间步骤配置"
                                    enabled: root.workflowBridge.canEditDraft
                                             && (root.workflowBridge.crossModuleEnabled
                                              || root.workflowBridge.persistentConfigurationEnabled)
                                             && workspaceFlowChoice.currentIndex >= 0
                                             && root.workflowBridge.workspaces[workspaceFlowChoice.currentIndex].available
                                    onClicked: root.workflowBridge.addWorkspaceFlow(
                                                   workspaceFlowChoice.currentValue,
                                                   root.workspaceApprovalPrompt)
                                }
                            }
                        }
                        Repeater {
                            model: root.workflowBridge.draftSteps
                            delegate: ColumnLayout {
                                required property var modelData
                                required property int index
                                objectName: "workflowDraftStep_" + index
                                Layout.fillWidth: true
                                RowLayout {
                                    Layout.fillWidth: true
                                    Label { Layout.fillWidth: true; text: (index + 1) + ". " + root.stepLabel(modelData.type) + "  [" + modelData.id + "]"; color: Theme.Palette.textBody; wrapMode: Text.Wrap }
                                    ZDButton { objectName: "workflowStepUp_" + index; text: "上移"; enabled: root.workflowBridge.canEditDraft && index > 0; onClicked: root.workflowBridge.moveStep(index, -1) }
                                    ZDButton { objectName: "workflowStepDown_" + index; text: "下移"; enabled: root.workflowBridge.canEditDraft && index < root.workflowBridge.draftSteps.length - 1; onClicked: root.workflowBridge.moveStep(index, 1) }
                                    ZDButton { objectName: "workflowStepRemove_" + index; text: "移除"; enabled: root.workflowBridge.canEditDraft && root.workflowBridge.draftSteps.length > 2; onClicked: root.workflowBridge.removeStep(index) }
                                }
                                ZDTextField {
                                    objectName: "workflowLocalActivityTitle_" + index
                                    Layout.fillWidth: true
                                    visible: modelData.type === "notification" || modelData.type === "record_event"
                                    placeholderText: "本地记录标题（最多 100 字）"
                                    text: modelData.title || ""
                                    enabled: root.workflowBridge.canEditDraft
                                    onTextEdited: root.workflowBridge.setDraftStepField(index, "title", text)
                                }
                                ZDTextArea {
                                    objectName: "workflowLocalActivityContent_" + index
                                    Layout.fillWidth: true
                                    Layout.preferredHeight: 64
                                    visible: modelData.type === "notification" || modelData.type === "record_event"
                                    placeholderText: modelData.type === "notification" ? "本地提醒内容（最多 1000 字）" : "事件记录内容（最多 1000 字）"
                                    text: modelData.type === "notification" ? (modelData.message || "") : (modelData.note || "")
                                    wrapMode: TextEdit.Wrap
                                    enabled: root.workflowBridge.canEditDraft
                                    onTextChanged: if (activeFocus) root.workflowBridge.setDraftStepField(
                                                       index, modelData.type === "notification" ? "message" : "note", text)
                                }
                            }
                        }
                        Label { objectName: "workflowDraftStatus"; Layout.fillWidth: true; text: root.workflowBridge.status; color: root.workflowBridge.unresolved ? Theme.Palette.warningStatus : Theme.Palette.textMuted; wrapMode: Text.Wrap }
                        Flow {
                            Layout.fillWidth: true
                            spacing: 8
                            ZDButton { objectName: "validateWorkflowDraft"; text: "检查工作流配置"; enabled: root.workflowBridge.enabled && root.workflowBridge.canEditDraft; onClicked: root.workflowBridge.validateDraft() }
                            ZDButton { objectName: "openWorkflowDraftPreview"; text: "预览并保存"; enabled: root.workflowBridge.enabled && root.workflowBridge.canEditDraft; onClicked: root.prepareSavePreview() }
                            ZDButton { objectName: "cancelWorkflowDraft"; text: "取消草稿"; enabled: !root.workflowBridge.unresolved; onClicked: { if (root.workflowBridge.cancelDraft()) root.selectedSection = "workflows" } }
                        }
                    }
                }

                Item {
                    visible: root.selectedSection === "preview"
                    Layout.fillWidth: true
                    implicitHeight: previewSection.implicitHeight
                    ColumnLayout {
                        id: previewSection
                        anchors.left: parent.left
                        anchors.right: parent.right
                        StatusNotice {
                            objectName: "workflowApprovalUnavailable"
                            Layout.fillWidth: true
                            warning: true
                            text: "审批与执行未开放。保存仅生成停用、未经授权的工作流配置；不能启动或运行步骤。"
                        }
                        ZDButton { objectName: "showWorkflowDraftPreview"; text: "预览并保存当前草稿"; enabled: root.workflowBridge.enabled && root.workflowBridge.canEditDraft; onClicked: root.prepareSavePreview() }
                    }
                }
            }
            Item { Layout.preferredHeight: 16 }
        }
    }

    ZDDialog {
        id: workflowApprovalConfirmation
        objectName: "workflowApprovalConfirmation"
        modal: true
        title: root.approvalDecision ? "确认批准工作空间启动步骤" : "确认拒绝并取消本次运行"
        width: Math.min(root.width - 40, 560)
        anchors.centerIn: Overlay.overlay
        standardButtons: Dialog.NoButton
        closePolicy: Popup.NoAutoClose
        contentItem: ColumnLayout {
            spacing: 8
            Label {
                Layout.fillWidth: true
                text: root.workflowBridge.pendingApproval
                      ? "工作流：" + root.workflowBridge.pendingApproval.workflow_name
                        + " · 工作空间：" + root.workflowBridge.pendingApproval.workspace_name
                        + " · 目标：" + root.workflowBridge.pendingApproval.targets.map(function(x) { return x.name }).join("、")
                        + (root.approvalDecision
                           ? "\n批准仅放行此审批步骤。本地服务会再次检查版本、权限和文件身份；如果计划变化，将要求重新审批。"
                           : "\n拒绝将取消当前工作流剩余步骤，不会启动任何目标。")
                      : "审批已失效；没有处理"
                color: Theme.Palette.textPrimary
                wrapMode: Text.Wrap
            }
            Flow {
                Layout.fillWidth: true
                spacing: 8
                ZDButton { objectName: "confirmWorkflowApproval"; text: root.approvalDecision ? "确认批准" : "确认拒绝"; onClicked: root.decideApproval() }
                ZDButton { objectName: "cancelWorkflowApproval"; text: "返回"; onClicked: workflowApprovalConfirmation.close() }
            }
        }
    }

    ZDDialog {
        id: workflowExecutionConfirmation
        objectName: "workflowExecutionConfirmation"
        modal: true
        title: executionOperation === "enable" ? "确认授权并启用工作流"
              : (executionOperation === "disable" ? "确认停用并撤销授权" : "确认手动运行工作流")
        width: Math.min(root.width - 40, 560)
        anchors.centerIn: Overlay.overlay
        standardButtons: Dialog.NoButton
        closePolicy: Popup.NoAutoClose
        onRejected: root.cancelExecution()
        onClosed: if (root.executionIntentToken) root.cancelExecution()
        contentItem: ColumnLayout {
            spacing: 8
            Label {
                Layout.fillWidth: true
                text: root.workflowBridge.executionPreview
                      ? "工作流：" + root.workflowBridge.executionPreview.name + " · 版本 " + root.workflowBridge.executionPreview.version
                      : "授权与运行预览不可用"
                color: Theme.Palette.textPrimary
                wrapMode: Text.Wrap
            }
            Label {
                Layout.fillWidth: true
                text: root.workflowBridge.executionPreview
                      ? "完整身份：" + root.workflowBridge.executionPreview.workflow_id
                      : ""
                color: Theme.Palette.textMuted
                wrapMode: Text.WrapAnywhere
            }
            Repeater {
                model: root.workflowBridge.executionPreview ? root.workflowBridge.executionPreview.workspace_plans : []
                delegate: Label {
                    required property var modelData
                    Layout.fillWidth: true
                    text: "工作空间：" + modelData.name + " · v" + modelData.version
                          + " · 应用：" + modelData.targets.join("、")
                          + " · 运行时另需人工审批"
                    color: Theme.Palette.warningStatus
                    wrapMode: Text.Wrap
                }
            }
            Repeater {
                model: root.workflowBridge.executionPreview ? root.workflowBridge.executionPreview.steps : []
                delegate: Label {
                    required property var modelData
                    required property int index
                    Layout.fillWidth: true
                    text: (index + 1) + ". " + root.stepLabel(modelData.type) + "  [" + modelData.id + "]"
                    color: Theme.Palette.textBody
                    wrapMode: Text.Wrap
                }
            }
            StatusNotice {
                Layout.fillWidth: true
                warning: true
                text: root.workflowBridge.executionPreview ? root.workflowBridge.executionPreview.state
                     : "没有操作可确认。"
            }
        }
        footer: ZDDialogFooter {
            ZDButton { objectName: "cancelWorkflowExecution"; text: "取消"; onClicked: root.cancelExecution() }
            Item { Layout.fillWidth: true }
            ZDButton {
                objectName: "confirmWorkflowExecution"
                text: executionOperation === "enable" ? "确认授权并启用"
                      : (executionOperation === "disable" ? "确认停用" : "明确确认并创建手动运行")
                enabled: Boolean(root.executionIntentToken) && !root.workflowBridge.unresolved
                highlighted: true
                onClicked: root.confirmExecution()
            }
        }
    }

    ZDDialog {
        id: workflowPreview
        objectName: "workflowDraftPreviewDialog"
        modal: true
        title: "确认保存工作流配置"
        width: Math.min(root.width - 40, 560)
        anchors.centerIn: Overlay.overlay
        standardButtons: Dialog.NoButton
        onRejected: root.cancelPreview()
        onClosed: if (root.intentToken) root.cancelPreview()
        contentItem: ColumnLayout {
            spacing: 8
            Label { objectName: "workflowPreviewName"; Layout.fillWidth: true; text: root.workflowBridge.preview ? "名称：" + root.workflowBridge.preview.name : ""; color: Theme.Palette.textPrimary; wrapMode: Text.Wrap }
            Label { Layout.fillWidth: true; text: root.workflowBridge.preview ? root.workflowBridge.preview.diff : "版本差异不可用"; color: Theme.Palette.warningStatus; wrapMode: Text.Wrap }
            Label {
                Layout.fillWidth: true
                visible: Boolean(root.workflowBridge.preview
                    && root.workflowBridge.preview.operation === "update")
                text: root.workflowBridge.preview && root.workflowBridge.preview.old_name !== root.workflowBridge.preview.name
                      ? "名称变化：" + root.workflowBridge.preview.old_name + " → " + root.workflowBridge.preview.name
                      : "名称保持不变"
                color: Theme.Palette.textMuted
                wrapMode: Text.Wrap
            }
            Label {
                Layout.fillWidth: true
                visible: Boolean(root.workflowBridge.preview
                    && root.workflowBridge.preview.operation === "update")
                text: root.workflowBridge.preview && root.workflowBridge.preview.old_description !== root.workflowBridge.preview.description
                      ? "说明已修改"
                      : "说明保持不变"
                color: Theme.Palette.textMuted
            }
            Label { Layout.fillWidth: true; visible: Boolean(root.workflowBridge.preview && root.workflowBridge.preview.operation === "update"); text: "原步骤顺序："; color: Theme.Palette.textMuted }
            Repeater {
                model: root.workflowBridge.preview && root.workflowBridge.preview.operation === "update" ? root.workflowBridge.preview.old_steps : []
                delegate: Label { required property var modelData; required property int index; Layout.fillWidth: true; text: (index + 1) + ". " + root.stepLabel(modelData.type) + "  [" + modelData.id + "]"; color: Theme.Palette.textMuted; wrapMode: Text.Wrap }
            }
            Label { Layout.fillWidth: true; text: root.workflowBridge.preview ? "保存后步骤顺序：" : ""; color: Theme.Palette.textBody }
            Label { Layout.fillWidth: true; text: root.workflowBridge.preview ? "步骤顺序（" + root.workflowBridge.preview.steps.length + " 项）：" : ""; color: Theme.Palette.textBody }
            Repeater {
                model: root.workflowBridge.preview ? root.workflowBridge.preview.steps : []
                delegate: Label { required property var modelData; required property int index; Layout.fillWidth: true; text: (index + 1) + ". " + root.stepLabel(modelData.type) + "  [" + modelData.id + "]"; color: Theme.Palette.textBody; wrapMode: Text.Wrap }
            }
            StatusNotice { Layout.fillWidth: true; warning: true; text: root.workflowBridge.preview ? root.workflowBridge.preview.state : "" }
        }
        footer: ZDDialogFooter {
            ZDButton { objectName: "cancelWorkflowPreview"; text: "取消"; onClicked: root.cancelPreview() }
            Item { Layout.fillWidth: true }
            ZDButton { objectName: "confirmWorkflowSave"; text: "明确确认并保存"; enabled: Boolean(root.intentToken); onClicked: root.confirmSave() }
        }
    }

    ZDDialog {
        id: deleteWorkflowDialog
        objectName: "deleteWorkflowConfirmation"
        modal: true
        title: "确认软删除工作流"
        width: Math.min(root.width - 40, 520)
        anchors.centerIn: Overlay.overlay
        standardButtons: Dialog.NoButton
        onRejected: root.cancelDelete()
        onClosed: if (root.intentToken) root.cancelDelete()
        contentItem: ColumnLayout {
            Label { Layout.fillWidth: true; text: root.workflowBridge.preview ? "将软删除“" + root.workflowBridge.preview.name + "”，保留版本和配置历史。" : "当前没有可删除的预览。"; color: Theme.Palette.textPrimary; wrapMode: Text.Wrap }
            StatusNotice { Layout.fillWidth: true; warning: true; text: "此操作不删除运行记录，也不执行工作流。确认前没有写入。" }
        }
        footer: ZDDialogFooter {
            ZDButton { objectName: "cancelWorkflowDelete"; text: "返回"; onClicked: root.cancelDelete() }
            Item { Layout.fillWidth: true }
            ZDButton { objectName: "confirmWorkflowDelete"; text: "确认软删除"; tone: "danger-outline"; enabled: Boolean(root.intentToken); onClicked: root.confirmDelete() }
        }
    }
}
