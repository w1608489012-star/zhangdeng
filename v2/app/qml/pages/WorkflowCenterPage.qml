import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../theme" as Theme

Item {
    id: root
    objectName: "workflowCenterPage"
    signal navigate(string route)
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
        var item = workflowCenter.pendingApproval
        if (!item || !workflowCenter.crossModuleEnabled)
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
        var ok = workflowCenter.decideApproval(id, runId, planVersion, approved)
        workflowCenter.refreshRuns()
        return ok
    }
    function selectSection(value) {
        if (["workflows", "editor", "preview"].indexOf(value) < 0)
            return false
        selectedSection = value
        return true
    }
    function prepareSavePreview() {
        if (!workflowCenter.validateDraft())
            return false
        var token = workflowCenter.prepareSave()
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
        var ok = workflowCenter.confirmIntent(token)
        workflowPreview.close()
        selectedSection = "workflows"
        return ok
    }
    function cancelPreview() {
        if (intentToken) {
            workflowCenter.cancelIntent(intentToken)
            intentToken = ""
        }
        workflowPreview.close()
    }
    function prepareDelete() {
        var token = workflowCenter.prepareDelete()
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
        var ok = workflowCenter.confirmIntent(token)
        deleteWorkflowDialog.close()
        selectedSection = "workflows"
        return ok
    }
    function cancelDelete() {
        if (intentToken) {
            workflowCenter.cancelIntent(intentToken)
            intentToken = ""
        }
        deleteWorkflowDialog.close()
    }
    function cancelPendingForSafety() {
        if (workflowCenter.hasExecutionPending) {
            if (!executionIntentToken || !workflowCenter.cancelExecutionIntent(executionIntentToken))
                return false
            executionIntentToken = ""
            executionOperation = ""
            workflowExecutionConfirmation.close()
            return true
        }
        if (!workflowCenter.hasPending)
            return true
        if (!intentToken)
            return false
        var preview = workflowCenter.preview
        var token = intentToken
        if (!workflowCenter.cancelIntent(token))
            return false
        intentToken = ""
        workflowPreview.close()
        deleteWorkflowDialog.close()
        selectedSection = preview && preview.operation === "delete" ? "workflows" : "editor"
        return true
    }

    function prepareExecution(operation) {
        if (!workflowCenter.manualRunEnabled || !workflowCenter.selectedDetail)
            return false
        var selected = workflowCenter.selectedDetail
        var token = operation === "enable"
                ? workflowCenter.prepareEnable(selected.workflow_id, selected.version)
                : (operation === "disable"
                   ? workflowCenter.prepareDisable(selected.workflow_id, selected.version)
                   : workflowCenter.prepareManualRun(selected.workflow_id, selected.version))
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
        var ok = workflowCenter.confirmExecution(token)
        workflowExecutionConfirmation.close()
        workflowCenter.refreshRuns()
        return ok
    }

    function cancelExecution() {
        if (executionIntentToken)
            workflowCenter.cancelExecutionIntent(executionIntentToken)
        executionIntentToken = ""
        executionOperation = ""
        workflowExecutionConfirmation.close()
    }

    Component.onCompleted: {
        if (workflowCenter.enabled)
            workflowCenter.refresh()
    }

    ScrollView {
        objectName: "workflowCenterScroll"
        anchors.fill: parent
        clip: true
        contentWidth: availableWidth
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
                warning: !workflowCenter.enabled || workflowCenter.unresolved
                text: workflowCenter.enabled
                      ? (workflowCenter.crossModuleEnabled
                         ? "持久隔离会话：工作流使用 V1 运行器。工作空间启动需先授权工作流，再逐项核对应用身份与权限，并在运行中单独人工审批；不会自动批准后续步骤。"
                         : (workflowCenter.manualRunEnabled
                            ? "隔离手动运行模式：只有用户分别确认授权与运行后，V1 才处理批准的本地步骤；不启动外部程序、工作空间或自动调度。"
                            : "仅管理隔离数据库中的工作流定义。保存后的配置仍停用且未经授权；当前未开放授权、调度或运行。"))
                      : "当前模式未接入隔离工作流配置；不会读取正式工作流数据。"
            }
            SectionCard {
                Layout.fillWidth: true
                Layout.leftMargin: Theme.Palette.pageMargin
                Layout.rightMargin: Theme.Palette.pageMargin
                title: "配置与版本"
                subtitle: "工作流配置与个人技能卡不同；本页仅保存经 V1 校验的只读步骤定义。"
                Flow {
                    Layout.fillWidth: true
                    spacing: 7
                    Repeater {
                        model: [{id:"workflows",label:"配置列表"},{id:"editor",label:"编辑配置"},{id:"preview",label:"保存预览"}]
                        delegate: ZDButton {
                            required property var modelData
                            objectName: "workflowTab_" + modelData.id
                            text: modelData.label
                            highlighted: root.selectedSection === modelData.id
                            onClicked: root.selectSection(modelData.id)
                        }
                    }
                }
                StatusNotice {
                    objectName: "workflowCenterStatus"
                    Layout.fillWidth: true
                    warning: workflowCenter.unresolved || !workflowCenter.enabled
                    text: workflowCenter.status
                }
                StatusNotice {
                    objectName: "workflowUnresolvedNotice"
                    visible: workflowCenter.unresolved
                    warning: true
                    Layout.fillWidth: true
                    text: "写入结果尚未核实。禁止重复保存；请使用只读复核恢复。"
                    ZDButton { objectName: "reviewWorkflowUnknown"; text: "只读复核"; onClicked: workflowCenter.reviewUnresolved() }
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
                            Label { Layout.fillWidth: true; text: workflowCenter.manualRunEnabled ? "已保存工作流配置" : "已保存配置（均为停用状态）"; color: Theme.Palette.textPrimary; font.weight: Font.DemiBold }
                            ZDButton { objectName: "refreshWorkflows"; text: "刷新"; enabled: workflowCenter.enabled; onClicked: workflowCenter.refresh() }
                            ZDButton { objectName: "newWorkflow"; text: "新建工作流"; enabled: workflowCenter.enabled && !workflowCenter.unresolved; onClicked: { if (workflowCenter.beginNew()) root.selectedSection = "editor" } }
                        }
                        RowLayout {
                            Layout.fillWidth: true
                            ZDTextField {
                                objectName: "workflowSearch"
                                Layout.fillWidth: true
                                placeholderText: "搜索名称、说明或步骤"
                                onTextEdited: workflowCenter.setSearchQuery(text)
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
                                onActivated: workflowCenter.setCategoryFilter(model[index].id)
                            }
                        }
                        Repeater {
                            model: workflowCenter.items
                            delegate: ZDButton {
                                required property var modelData
                                objectName: "workflowRow_" + index
                                Layout.fillWidth: true
                                text: modelData.name + "  ·  " + modelData.category_label + " · v" + modelData.version + "  ·  "
                                      + (modelData.supported ? (modelData.step_summary || "步骤摘要缺失") : "包含本页不支持的步骤")
                                      + (workflowCenter.manualRunEnabled
                                         ? (modelData.enabled && modelData.authorized ? "  ·  已启用 / 已授权" : "  ·  停用 / 未授权")
                                         : "  ·  停用 / 未授权")
                                highlighted: workflowCenter.selectedWorkflowId === modelData.workflow_id
                                enabled: workflowCenter.enabled && !workflowCenter.dirty && !workflowCenter.unresolved
                                onClicked: workflowCenter.selectWorkflow(modelData.workflow_id)
                            }
                        }
                        StatusNotice {
                            objectName: "workflowListUnavailable"
                            visible: workflowCenter.enabled && workflowCenter.items.length === 0
                            Layout.fillWidth: true
                            text: workflowCenter.status
                            warning: workflowCenter.status.indexOf("失败") >= 0 || workflowCenter.status.indexOf("未知") >= 0
                        }
                        Label {
                            objectName: "workflowRunStateContract"
                            visible: workflowCenter.enabled
                            Layout.fillWidth: true
                            text: workflowCenter.manualRunEnabled
                                  ? "运行状态来自 V1 SQLite：等待运行、资源准入受阻、正在运行、已完成、失败、已取消或需要核查。"
                                  : "运行历史状态仅作识别说明；当前模式不会创建运行记录。"
                            color: Theme.Palette.textMuted
                            wrapMode: Text.Wrap
                        }
                        RowLayout {
                            visible: Boolean(workflowCenter.selectedDetail)
                            Layout.fillWidth: true
                            Label {
                                Layout.fillWidth: true
                                text: workflowCenter.selectedDetail
                                      ? "当前选择：" + workflowCenter.selectedDetail.name + "，版本 " + workflowCenter.selectedVersion
                                      : ""
                                color: Theme.Palette.textBody
                                wrapMode: Text.Wrap
                            }
                            ZDButton { objectName: "editSelectedWorkflow"; text: "继续编辑"; enabled: workflowCenter.enabled && !workflowCenter.unresolved; onClicked: root.selectedSection = "editor" }
                            ZDButton { objectName: "copySelectedWorkflow"; text: "复制为草稿"; enabled: workflowCenter.enabled && !workflowCenter.unresolved && !workflowCenter.dirty; onClicked: { if (workflowCenter.beginCopySelected()) root.selectedSection = "editor" } }
                            ZDButton { objectName: "deleteSelectedWorkflow"; text: "软删除"; enabled: workflowCenter.enabled && !workflowCenter.dirty && !workflowCenter.unresolved; onClicked: root.prepareDelete() }
                        }
                        Flow {
                            visible: workflowCenter.manualRunEnabled && Boolean(workflowCenter.selectedDetail)
                            Layout.fillWidth: true
                            spacing: 8
                            ZDButton {
                                objectName: "authorizeWorkflow"
                                text: "明确授权并启用"
                                enabled: workflowCenter.manualRunEnabled && workflowCenter.selectedDetail
                                         && !workflowCenter.selectedDetail.enabled && !workflowCenter.unresolved
                                         && !workflowCenter.hasActiveRun
                                onClicked: root.prepareExecution("enable")
                            }
                            ZDButton {
                                objectName: "disableWorkflow"
                                text: "停用并撤销授权"
                                enabled: workflowCenter.manualRunEnabled && workflowCenter.selectedDetail
                                         && workflowCenter.selectedDetail.enabled && !workflowCenter.unresolved
                                         && !workflowCenter.hasActiveRun
                                onClicked: root.prepareExecution("disable")
                            }
                            ZDButton {
                                objectName: "prepareManualWorkflowRun"
                                text: "预览手动运行"
                                enabled: workflowCenter.manualRunEnabled && workflowCenter.selectedDetail
                                         && workflowCenter.selectedDetail.enabled && !workflowCenter.unresolved
                                         && !workflowCenter.hasActiveRun
                                onClicked: root.prepareExecution("run")
                            }
                        }
                        SectionCard {
                            objectName: "workflowRunHistory"
                            visible: workflowCenter.manualRunEnabled
                            Layout.fillWidth: true
                            title: "运行历史（只读）"
                            subtitle: "读取 V1 隔离 SQLite 运行、步骤、事件和结果；选择历史不会重新运行。"
                            StatusNotice {
                                objectName: "workflowApprovalStatus"
                                visible: workflowCenter.crossModuleEnabled
                                Layout.fillWidth: true
                                warning: Boolean(workflowCenter.pendingApproval)
                                text: workflowCenter.pendingApproval
                                      ? workflowCenter.pendingApprovalStatus
                                      : workflowCenter.pendingApprovalStatus
                            }
                            SectionCard {
                                objectName: "automationWorkflowRecovery"
                                visible: workflowCenter.automationSourceEnabled
                                Layout.fillWidth: true
                                title: "重启后待核验的自动化工作流"
                                subtitle: "只读核对 V1 自动化来源、授权、版本、审批和步骤事实；不会自动继续。继续处理需要你逐项明确选择。"
                                StatusNotice {
                                    objectName: "automationWorkflowRecoveryStatus"
                                    Layout.fillWidth: true
                                    warning: workflowCenter.automationRecoveryCandidates.length > 0
                                    text: workflowCenter.automationRecoveryStatus
                                }
                                Repeater {
                                    model: workflowCenter.automationRecoveryCandidates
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
                                            enabled: !workflowCenter.runnerBusy && !workflowCenter.unresolved
                                                     && !workflowCenter.executionUnresolved
                                                     && !workflowCenter.dirty
                                            onClicked: workflowCenter.recoverAutomationRun(modelData.run_id)
                                        }
                                    }
                                }
                            }
                            SectionCard {
                                objectName: "workflowPendingApproval"
                                visible: workflowCenter.crossModuleEnabled && Boolean(workflowCenter.pendingApproval)
                                Layout.fillWidth: true
                                title: "待人工审批"
                                subtitle: "批准只处理此审批步骤；V1 随后还会重新核验工作空间版本、应用身份与权限。"
                                Label {
                                    Layout.fillWidth: true
                                    text: workflowCenter.pendingApproval
                                          ? workflowCenter.pendingApproval.workflow_name + " · v"
                                            + workflowCenter.pendingApproval.workflow_version
                                            + " · " + workflowCenter.pendingApproval.workspace_name
                                            + " · 工作空间 v" + workflowCenter.pendingApproval.workspace_version
                                          : ""
                                    color: Theme.Palette.textPrimary
                                    wrapMode: Text.Wrap
                                }
                                Label {
                                    Layout.fillWidth: true
                                    text: workflowCenter.pendingApproval
                                          ? workflowCenter.pendingApproval.prompt
                                            + "\n目标：" + workflowCenter.pendingApproval.targets.map(function(x) {
                                                return x.name + "（" + x.state + "）"
                                              }).join("、")
                                            + "\n权限：" + workflowCenter.pendingApproval.required_permissions.join("、")
                                            + "\n到期：" + workflowCenter.pendingApproval.expires_at_utc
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
                                        enabled: workflowCenter.crossModuleEnabled && workflowCenter.pendingApproval
                                                 && !workflowCenter.unresolved && !workflowCenter.runnerBusy
                                        onClicked: root.prepareApprovalDecision(true)
                                    }
                                    ZDButton {
                                        objectName: "rejectWorkflowWorkspaceStep"
                                        text: "拒绝并取消本次运行"
                                        enabled: workflowCenter.crossModuleEnabled && workflowCenter.pendingApproval
                                                 && !workflowCenter.unresolved && !workflowCenter.runnerBusy
                                        onClicked: root.prepareApprovalDecision(false)
                                    }
                                    ZDButton {
                                        objectName: "refreshWorkflowApprovals"
                                        text: "刷新审批状态"
                                        onClicked: workflowCenter.refreshApprovals()
                                    }
                                }
                            }
                            ZDButton {
                                objectName: "resumeApprovedWorkflowRun"
                                visible: workflowCenter.crossModuleEnabled && workflowCenter.canResumeApprovedRun
                                text: "继续处理已批准步骤"
                                enabled: !workflowCenter.runnerBusy
                                onClicked: workflowCenter.resumeApprovedRun()
                            }
                            RowLayout {
                                Layout.fillWidth: true
                                Label {
                                    Layout.fillWidth: true
                                    text: workflowCenter.currentRunId
                                          ? "当前运行：" + workflowCenter.currentRunId + " · " + workflowCenter.currentRunState
                                          : "尚无当前运行"
                                    color: Theme.Palette.textBody
                                    wrapMode: Text.Wrap
                                }
                                ZDButton { objectName: "refreshWorkflowRunHistory"; text: "刷新历史"; onClicked: workflowCenter.refreshRuns() }
                                ZDButton {
                                    objectName: "cancelCurrentWorkflowRun"
                                    text: workflowCenter.currentRun && workflowCenter.currentRun.cancel_requested
                                          ? "已请求取消"
                                          : "请求取消"
                                    visible: workflowCenter.hasActiveRun
                                    enabled: workflowCenter.currentRunId.length > 0
                                             && !(workflowCenter.currentRun
                                                  && workflowCenter.currentRun.cancel_requested)
                                    onClicked: workflowCenter.cancelRun(workflowCenter.currentRunId)
                                }
                            }
                            Repeater {
                                model: workflowCenter.runHistory
                                delegate: ZDButton {
                                    required property var modelData
                                    objectName: "workflowRunRow_" + index
                                    Layout.fillWidth: true
                                    text: "运行 " + modelData.run_id + " · v" + modelData.workflow_version + " · " + modelData.state
                                    onClicked: workflowCenter.selectRun(modelData.run_id)
                                }
                            }
                            Label {
                                visible: workflowCenter.selectedRun !== null
                                Layout.fillWidth: true
                                text: workflowCenter.selectedRun
                                      ? "详情：" + workflowCenter.selectedRun.workflow_name + " · v" + workflowCenter.selectedRun.workflow_version
                                        + " · " + workflowCenter.selectedRun.state : ""
                                color: Theme.Palette.textBody
                                wrapMode: Text.Wrap
                            }
                            Repeater {
                                model: workflowCenter.selectedRun ? workflowCenter.selectedRun.steps : []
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
                                model: workflowCenter.selectedRunEvents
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
                            enabled: workflowCenter.enabled && !workflowCenter.unresolved
                            text: workflowCenter.draftName
                            onTextEdited: workflowCenter.setDraftName(text)
                        }
                        TextArea {
                            objectName: "workflowDraftDescription"
                            Layout.fillWidth: true
                            Layout.preferredHeight: 74
                            placeholderText: "工作流说明（最多 500 字）"
                            wrapMode: TextEdit.Wrap
                            enabled: workflowCenter.enabled && !workflowCenter.unresolved
                            text: workflowCenter.draftDescription
                            onTextChanged: if (activeFocus) workflowCenter.setDraftDescription(text)
                        }
                        SectionCard {
                            objectName: "workflowOfflineExamples"
                            visible: workflowCenter.canLoadOfflineExample
                            Layout.fillWidth: true
                            title: "V1 内置离线示例"
                            subtitle: "只载入经过 V1 定义校验的步骤草稿；保存需另行预览确认，载入不会授权或运行。"
                            Flow {
                                Layout.fillWidth: true
                                spacing: 8
                                ZDButton {
                                    objectName: "loadDeviceHealthWorkflowExample"
                                    text: "设备健康巡查"
                                    enabled: workflowCenter.canLoadOfflineExample
                                    onClicked: workflowCenter.loadOfflineExample("device_health")
                                }
                                ZDButton {
                                    objectName: "loadLocalHealthFollowupWorkflowExample"
                                    text: "健康巡查并记录本地跟进"
                                    enabled: workflowCenter.canLoadOfflineExample
                                    onClicked: workflowCenter.loadOfflineExample("local_health_followup")
                                }
                            }
                        }
                        Label {
                            Layout.fillWidth: true
                            text: workflowCenter.crossModuleEnabled
                                  ? "可添加经 V1 校验的摘要和本地记录，或将一个已授权工作空间作为“检查 → 人工审批 → 启动”固定步骤组。提醒仅写入本地活动；不发送系统通知。生成运行请求不等于批准；每个外部启动仍需单独审批。"
                                  : "当前允许 V1 已定义的本地摘要与本地活动步骤；提醒仅写入隔离数据库，不发送系统通知。工作空间步骤仍需持久会话和独立权限。"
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
                                onActivated: root.newStepChoice = model[index].type
                            }
                            ZDButton { objectName: "addWorkflowDraftStep"; text: "添加步骤"; enabled: workflowCenter.enabled && !workflowCenter.unresolved; onClicked: workflowCenter.addStep(root.newStepChoice) }
                        }
                        SectionCard {
                            objectName: "workflowWorkspaceFlowEditor"
                            visible: workflowCenter.crossModuleEnabled
                            Layout.fillWidth: true
                            title: "添加受控工作空间步骤"
                            subtitle: "选择完整工作空间身份。编辑时重新核验应用登记、文件身份与各自启动权限。"
                            ColumnLayout {
                                anchors.left: parent.left
                                anchors.right: parent.right
                                ZDComboBox {
                                    id: workspaceFlowChoice
                                    objectName: "workflowWorkspaceChoice"
                                    Layout.fillWidth: true
                                    model: workflowCenter.workspaces
                                    textRole: "label"
                                    valueRole: "workspace_id"
                                    enabled: workflowCenter.crossModuleEnabled && !workflowCenter.unresolved
                                }
                                Label {
                                    Layout.fillWidth: true
                                    visible: workspaceFlowChoice.currentIndex >= 0
                                    text: workspaceFlowChoice.currentIndex >= 0
                                          ? workflowCenter.workspaces[workspaceFlowChoice.currentIndex].reason
                                            + (workflowCenter.workspaces[workspaceFlowChoice.currentIndex].targets.length
                                               ? " · 目标：" + workflowCenter.workspaces[workspaceFlowChoice.currentIndex].targets.join("、") : "")
                                          : "没有可选工作空间"
                                    color: workspaceFlowChoice.currentIndex >= 0
                                           && !workflowCenter.workspaces[workspaceFlowChoice.currentIndex].available
                                           ? Theme.Palette.warningStatus : Theme.Palette.textMuted
                                    wrapMode: Text.Wrap
                                }
                                ZDTextField {
                                    objectName: "workflowWorkspaceApprovalPrompt"
                                    Layout.fillWidth: true
                                    placeholderText: "本次启动审批提示（1 至 300 字）"
                                    text: root.workspaceApprovalPrompt
                                    enabled: workflowCenter.crossModuleEnabled && !workflowCenter.unresolved
                                    onTextEdited: root.workspaceApprovalPrompt = text
                                }
                                ZDButton {
                                    objectName: "addWorkspaceApprovalLaunchSteps"
                                    text: "添加检查、审批和启动步骤"
                                    enabled: workflowCenter.crossModuleEnabled && workspaceFlowChoice.currentIndex >= 0
                                             && workflowCenter.workspaces[workspaceFlowChoice.currentIndex].available
                                             && !workflowCenter.unresolved
                                    onClicked: workflowCenter.addWorkspaceFlow(
                                                   workspaceFlowChoice.currentValue,
                                                   root.workspaceApprovalPrompt)
                                }
                            }
                        }
                        Repeater {
                            model: workflowCenter.draftSteps
                            delegate: ColumnLayout {
                                required property var modelData
                                required property int index
                                objectName: "workflowDraftStep_" + index
                                Layout.fillWidth: true
                                RowLayout {
                                    Layout.fillWidth: true
                                    Label { Layout.fillWidth: true; text: (index + 1) + ". " + root.stepLabel(modelData.type) + "  [" + modelData.id + "]"; color: Theme.Palette.textBody; wrapMode: Text.Wrap }
                                    ZDButton { objectName: "workflowStepUp_" + index; text: "上移"; enabled: index > 0 && !workflowCenter.unresolved; onClicked: workflowCenter.moveStep(index, -1) }
                                    ZDButton { objectName: "workflowStepDown_" + index; text: "下移"; enabled: index < workflowCenter.draftSteps.length - 1 && !workflowCenter.unresolved; onClicked: workflowCenter.moveStep(index, 1) }
                                    ZDButton { objectName: "workflowStepRemove_" + index; text: "移除"; enabled: workflowCenter.draftSteps.length > 2 && !workflowCenter.unresolved; onClicked: workflowCenter.removeStep(index) }
                                }
                                ZDTextField {
                                    objectName: "workflowLocalActivityTitle_" + index
                                    Layout.fillWidth: true
                                    visible: modelData.type === "notification" || modelData.type === "record_event"
                                    placeholderText: "本地记录标题（最多 100 字）"
                                    text: modelData.title || ""
                                    enabled: !workflowCenter.unresolved
                                    onTextEdited: workflowCenter.setDraftStepField(index, "title", text)
                                }
                                TextArea {
                                    objectName: "workflowLocalActivityContent_" + index
                                    Layout.fillWidth: true
                                    Layout.preferredHeight: 64
                                    visible: modelData.type === "notification" || modelData.type === "record_event"
                                    placeholderText: modelData.type === "notification" ? "本地提醒内容（最多 1000 字）" : "事件记录内容（最多 1000 字）"
                                    text: modelData.type === "notification" ? (modelData.message || "") : (modelData.note || "")
                                    wrapMode: TextEdit.Wrap
                                    enabled: !workflowCenter.unresolved
                                    onTextChanged: if (activeFocus) workflowCenter.setDraftStepField(
                                                       index, modelData.type === "notification" ? "message" : "note", text)
                                }
                            }
                        }
                        Label { objectName: "workflowDraftStatus"; Layout.fillWidth: true; text: workflowCenter.status; color: workflowCenter.unresolved ? Theme.Palette.warningStatus : Theme.Palette.textMuted; wrapMode: Text.Wrap }
                        Flow {
                            Layout.fillWidth: true
                            spacing: 8
                            ZDButton { objectName: "validateWorkflowDraft"; text: "使用 V1 校验"; enabled: workflowCenter.enabled && !workflowCenter.unresolved; onClicked: workflowCenter.validateDraft() }
                            ZDButton { objectName: "openWorkflowDraftPreview"; text: "预览并保存"; enabled: workflowCenter.enabled && !workflowCenter.unresolved; onClicked: root.prepareSavePreview() }
                            ZDButton { objectName: "cancelWorkflowDraft"; text: "取消草稿"; enabled: !workflowCenter.unresolved; onClicked: { workflowCenter.cancelDraft(); root.selectedSection = "workflows" } }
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
                        ZDButton { objectName: "showWorkflowDraftPreview"; text: "预览并保存当前草稿"; enabled: workflowCenter.enabled && !workflowCenter.unresolved; onClicked: root.prepareSavePreview() }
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
                text: workflowCenter.pendingApproval
                      ? "工作流：" + workflowCenter.pendingApproval.workflow_name
                        + " · 工作空间：" + workflowCenter.pendingApproval.workspace_name
                        + " · 目标：" + workflowCenter.pendingApproval.targets.map(function(x) { return x.name }).join("、")
                        + (root.approvalDecision
                           ? "\n批准仅放行此审批步骤。V1 会再次检查版本、权限和文件身份；如果计划变化，将要求重新审批。"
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
                text: workflowCenter.executionPreview
                      ? "工作流：" + workflowCenter.executionPreview.name + " · 版本 " + workflowCenter.executionPreview.version
                      : "授权与运行预览不可用"
                color: Theme.Palette.textPrimary
                wrapMode: Text.Wrap
            }
            Label {
                Layout.fillWidth: true
                text: workflowCenter.executionPreview
                      ? "完整身份：" + workflowCenter.executionPreview.workflow_id
                      : ""
                color: Theme.Palette.textMuted
                wrapMode: Text.WrapAnywhere
            }
            Repeater {
                model: workflowCenter.executionPreview ? workflowCenter.executionPreview.workspace_plans : []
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
                model: workflowCenter.executionPreview ? workflowCenter.executionPreview.steps : []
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
                text: workflowCenter.executionPreview ? workflowCenter.executionPreview.state
                     : "没有操作可确认。"
            }
        }
        footer: RowLayout {
            ZDButton { objectName: "cancelWorkflowExecution"; text: "取消"; onClicked: root.cancelExecution() }
            Item { Layout.fillWidth: true }
            ZDButton {
                objectName: "confirmWorkflowExecution"
                text: executionOperation === "enable" ? "确认授权并启用"
                      : (executionOperation === "disable" ? "确认停用" : "明确确认并创建手动运行")
                enabled: Boolean(root.executionIntentToken) && !workflowCenter.unresolved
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
            Label { objectName: "workflowPreviewName"; Layout.fillWidth: true; text: workflowCenter.preview ? "名称：" + workflowCenter.preview.name : ""; color: Theme.Palette.textPrimary; wrapMode: Text.Wrap }
            Label { Layout.fillWidth: true; text: workflowCenter.preview ? workflowCenter.preview.diff : "版本差异不可用"; color: Theme.Palette.warningStatus; wrapMode: Text.Wrap }
            Label {
                Layout.fillWidth: true
                visible: workflowCenter.preview && workflowCenter.preview.operation === "update"
                text: workflowCenter.preview && workflowCenter.preview.old_name !== workflowCenter.preview.name
                      ? "名称变化：" + workflowCenter.preview.old_name + " → " + workflowCenter.preview.name
                      : "名称保持不变"
                color: Theme.Palette.textMuted
                wrapMode: Text.Wrap
            }
            Label {
                Layout.fillWidth: true
                visible: workflowCenter.preview && workflowCenter.preview.operation === "update"
                text: workflowCenter.preview && workflowCenter.preview.old_description !== workflowCenter.preview.description
                      ? "说明已修改"
                      : "说明保持不变"
                color: Theme.Palette.textMuted
            }
            Label { Layout.fillWidth: true; visible: workflowCenter.preview && workflowCenter.preview.operation === "update"; text: "原步骤顺序："; color: Theme.Palette.textMuted }
            Repeater {
                model: workflowCenter.preview && workflowCenter.preview.operation === "update" ? workflowCenter.preview.old_steps : []
                delegate: Label { required property var modelData; required property int index; Layout.fillWidth: true; text: (index + 1) + ". " + root.stepLabel(modelData.type) + "  [" + modelData.id + "]"; color: Theme.Palette.textMuted; wrapMode: Text.Wrap }
            }
            Label { Layout.fillWidth: true; text: workflowCenter.preview ? "保存后步骤顺序：" : ""; color: Theme.Palette.textBody }
            Label { Layout.fillWidth: true; text: workflowCenter.preview ? "步骤顺序（" + workflowCenter.preview.steps.length + " 项）：" : ""; color: Theme.Palette.textBody }
            Repeater {
                model: workflowCenter.preview ? workflowCenter.preview.steps : []
                delegate: Label { required property var modelData; required property int index; Layout.fillWidth: true; text: (index + 1) + ". " + root.stepLabel(modelData.type) + "  [" + modelData.id + "]"; color: Theme.Palette.textBody; wrapMode: Text.Wrap }
            }
            StatusNotice { Layout.fillWidth: true; warning: true; text: workflowCenter.preview ? workflowCenter.preview.state : "" }
        }
        footer: RowLayout {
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
            Label { Layout.fillWidth: true; text: workflowCenter.preview ? "将软删除“" + workflowCenter.preview.name + "”，保留 V1 版本和配置历史。" : "当前没有可删除的预览。"; color: Theme.Palette.textPrimary; wrapMode: Text.Wrap }
            StatusNotice { Layout.fillWidth: true; warning: true; text: "此操作不删除运行记录，也不执行工作流。确认前没有写入。" }
        }
        footer: RowLayout {
            ZDButton { objectName: "cancelWorkflowDelete"; text: "返回"; onClicked: root.cancelDelete() }
            Item { Layout.fillWidth: true }
            ZDButton { objectName: "confirmWorkflowDelete"; text: "确认软删除"; enabled: Boolean(root.intentToken); onClicked: root.confirmDelete() }
        }
    }
}
