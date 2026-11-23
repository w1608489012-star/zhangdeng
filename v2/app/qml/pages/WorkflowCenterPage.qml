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
    property string newStepChoice: "device_status"
    property var stepOptions: [
        {type: "device_status", label: "设备状态摘要"},
        {type: "diagnostic_summary", label: "本地诊断摘要"},
        {type: "execution_summary", label: "执行记录摘要"}
    ]

    function stepLabel(type) {
        for (var i = 0; i < stepOptions.length; ++i)
            if (stepOptions[i].type === type)
                return stepOptions[i].label
        return "不支持的步骤"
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
                Button { objectName: "workflowBackToFeatures"; text: "全部功能"; onClicked: root.navigate("all") }
            }
            StatusNotice {
                objectName: "workflowServiceNotice"
                Layout.fillWidth: true
                Layout.leftMargin: Theme.Palette.pageMargin
                Layout.rightMargin: Theme.Palette.pageMargin
                warning: !workflowCenter.enabled || workflowCenter.unresolved
                text: workflowCenter.enabled
                      ? (workflowCenter.manualRunEnabled
                         ? "隔离手动运行模式：只有用户分别确认授权与运行后，V1 才处理三类批准的本地步骤；不启动外部程序、工作空间或自动调度。"
                         : "仅管理隔离数据库中的工作流定义。保存后的配置仍停用且未经授权；当前未开放授权、调度或运行。")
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
                        delegate: Button {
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
                    Button { objectName: "reviewWorkflowUnknown"; text: "只读复核"; onClicked: workflowCenter.reviewUnresolved() }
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
                            Button { objectName: "refreshWorkflows"; text: "刷新"; enabled: workflowCenter.enabled; onClicked: workflowCenter.refresh() }
                            Button { objectName: "newWorkflow"; text: "新建工作流"; enabled: workflowCenter.enabled && !workflowCenter.unresolved; onClicked: { if (workflowCenter.beginNew()) root.selectedSection = "editor" } }
                        }
                        Repeater {
                            model: workflowCenter.items
                            delegate: Button {
                                required property var modelData
                                objectName: "workflowRow_" + index
                                Layout.fillWidth: true
                                text: modelData.name + "  ·  v" + modelData.version + "  ·  "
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
                            Button { objectName: "editSelectedWorkflow"; text: "继续编辑"; enabled: workflowCenter.enabled && !workflowCenter.unresolved; onClicked: root.selectedSection = "editor" }
                            Button { objectName: "deleteSelectedWorkflow"; text: "软删除"; enabled: workflowCenter.enabled && !workflowCenter.dirty && !workflowCenter.unresolved; onClicked: root.prepareDelete() }
                        }
                        Flow {
                            visible: workflowCenter.manualRunEnabled && Boolean(workflowCenter.selectedDetail)
                            Layout.fillWidth: true
                            spacing: 8
                            Button {
                                objectName: "authorizeWorkflow"
                                text: "明确授权并启用"
                                enabled: workflowCenter.manualRunEnabled && workflowCenter.selectedDetail
                                         && !workflowCenter.selectedDetail.enabled && !workflowCenter.unresolved
                                         && !workflowCenter.hasActiveRun
                                onClicked: root.prepareExecution("enable")
                            }
                            Button {
                                objectName: "disableWorkflow"
                                text: "停用并撤销授权"
                                enabled: workflowCenter.manualRunEnabled && workflowCenter.selectedDetail
                                         && workflowCenter.selectedDetail.enabled && !workflowCenter.unresolved
                                         && !workflowCenter.hasActiveRun
                                onClicked: root.prepareExecution("disable")
                            }
                            Button {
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
                                Button { objectName: "refreshWorkflowRunHistory"; text: "刷新历史"; onClicked: workflowCenter.refreshRuns() }
                                Button {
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
                                delegate: Button {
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
                        TextField {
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
                        Label { Layout.fillWidth: true; text: "步骤限制为 V1 已定义的 2–8 项确定性只读摘要；工作流启动、审批和其他步骤不会在此保存。"; color: Theme.Palette.textMuted; wrapMode: Text.Wrap }
                        RowLayout {
                            Layout.fillWidth: true
                            ComboBox {
                                id: stepTypeChoice
                                objectName: "workflowDraftStepChoice"
                                Layout.fillWidth: true
                                model: root.stepOptions
                                textRole: "label"
                                onActivated: root.newStepChoice = model[index].type
                            }
                            Button { objectName: "addWorkflowDraftStep"; text: "添加步骤"; enabled: workflowCenter.enabled && !workflowCenter.unresolved; onClicked: workflowCenter.addStep(root.newStepChoice) }
                        }
                        Repeater {
                            model: workflowCenter.draftSteps
                            delegate: RowLayout {
                                required property var modelData
                                required property int index
                                objectName: "workflowDraftStep_" + index
                                Layout.fillWidth: true
                                Label { Layout.fillWidth: true; text: (index + 1) + ". " + root.stepLabel(modelData.type) + "  [" + modelData.id + "]"; color: Theme.Palette.textBody; wrapMode: Text.Wrap }
                                Button { objectName: "workflowStepUp_" + index; text: "上移"; enabled: index > 0 && !workflowCenter.unresolved; onClicked: workflowCenter.moveStep(index, -1) }
                                Button { objectName: "workflowStepDown_" + index; text: "下移"; enabled: index < workflowCenter.draftSteps.length - 1 && !workflowCenter.unresolved; onClicked: workflowCenter.moveStep(index, 1) }
                                Button { objectName: "workflowStepRemove_" + index; text: "移除"; enabled: workflowCenter.draftSteps.length > 2 && !workflowCenter.unresolved; onClicked: workflowCenter.removeStep(index) }
                            }
                        }
                        Label { objectName: "workflowDraftStatus"; Layout.fillWidth: true; text: workflowCenter.status; color: workflowCenter.unresolved ? Theme.Palette.warningStatus : Theme.Palette.textMuted; wrapMode: Text.Wrap }
                        Flow {
                            Layout.fillWidth: true
                            spacing: 8
                            Button { objectName: "validateWorkflowDraft"; text: "使用 V1 校验"; enabled: workflowCenter.enabled && !workflowCenter.unresolved; onClicked: workflowCenter.validateDraft() }
                            Button { objectName: "openWorkflowDraftPreview"; text: "预览并保存"; enabled: workflowCenter.enabled && !workflowCenter.unresolved; onClicked: root.prepareSavePreview() }
                            Button { objectName: "cancelWorkflowDraft"; text: "取消草稿"; enabled: !workflowCenter.unresolved; onClicked: { workflowCenter.cancelDraft(); root.selectedSection = "workflows" } }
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
                        Button { objectName: "showWorkflowDraftPreview"; text: "预览并保存当前草稿"; enabled: workflowCenter.enabled && !workflowCenter.unresolved; onClicked: root.prepareSavePreview() }
                    }
                }
            }
            Item { Layout.preferredHeight: 16 }
        }
    }

    Dialog {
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
            Button { objectName: "cancelWorkflowExecution"; text: "取消"; onClicked: root.cancelExecution() }
            Item { Layout.fillWidth: true }
            Button {
                objectName: "confirmWorkflowExecution"
                text: executionOperation === "enable" ? "确认授权并启用"
                      : (executionOperation === "disable" ? "确认停用" : "明确确认并创建手动运行")
                enabled: Boolean(root.executionIntentToken) && !workflowCenter.unresolved
                highlighted: true
                onClicked: root.confirmExecution()
            }
        }
    }

    Dialog {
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
            Button { objectName: "cancelWorkflowPreview"; text: "取消"; onClicked: root.cancelPreview() }
            Item { Layout.fillWidth: true }
            Button { objectName: "confirmWorkflowSave"; text: "明确确认并保存"; enabled: Boolean(root.intentToken); onClicked: root.confirmSave() }
        }
    }

    Dialog {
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
            Button { objectName: "cancelWorkflowDelete"; text: "返回"; onClicked: root.cancelDelete() }
            Item { Layout.fillWidth: true }
            Button { objectName: "confirmWorkflowDelete"; text: "确认软删除"; enabled: Boolean(root.intentToken); onClicked: root.confirmDelete() }
        }
    }
}
