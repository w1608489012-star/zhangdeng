import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../theme" as Theme

Item {
    id: root
    objectName: "automationCenterPage"
    signal navigate(string route)
    property var automationBridge: typeof automationRules !== "undefined" ? automationRules : null
    property bool automationLabEnabled: automationBridge !== null && automationBridge.enabled
    property string selectedSection: "rules"
    property string ruleName: ""
    property string ruleTrigger: "手动条件草稿"
    property string ruleCondition: ""
    property string draftStatus: "规则服务未连接；当前内容仅为本地草稿。"

    function selectSection(value) {
        if (["rules", "editor", "activity", "runs", "plan"].indexOf(value) < 0)
            return false
        selectedSection = value
        return true
    }
    function validateDraft() {
        if (!ruleName.trim() || !ruleCondition.trim()) {
            draftStatus = "请填写规则名称和条件；没有保存或触发规则。"
            return false
        }
        draftStatus = "草稿字段完整；规则服务未接入，尚未保存、授权、启用或触发。"
        return true
    }
    function cancelDraft() {
        ruleName = ""
        ruleTrigger = "手动条件草稿"
        ruleCondition = ""
        draftStatus = "规则草稿已取消；没有写入规则或活动记录。"
    }
    function openRuleSaveConfirmation() {
        if (!automationLabEnabled)
            return
        var token = automationBridge.prepareSave()
        if (!token)
            return
        ruleConfirmDialog.intentToken = token
        ruleConfirmDialog.intentKind = "save"
        ruleConfirmDialog.open()
    }
    function openRuleDeleteConfirmation() {
        if (!automationLabEnabled)
            return
        var token = automationBridge.prepareDelete()
        if (!token)
            return
        ruleConfirmDialog.intentToken = token
        ruleConfirmDialog.intentKind = "delete"
        ruleConfirmDialog.open()
    }

    ScrollView {
        objectName: "automationPageScroll"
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
                Label {
                    Layout.fillWidth: true
                    text: "自动化规则"
                    color: Theme.Palette.textPrimary
                    font.pixelSize: 24
                    font.weight: Font.DemiBold
                }
                Button { objectName: "automationBackToFeatures"; text: "全部功能"; onClicked: root.navigate("all") }
            }
            StatusNotice {
                objectName: "automationServiceNotice"
                visible: !root.automationLabEnabled
                Layout.fillWidth: true
                Layout.leftMargin: Theme.Palette.pageMargin
                Layout.rightMargin: Theme.Palette.pageMargin
                warning: true
                text: "自动化规则服务未接入。此页不保存规则、不申请权限、不启停或触发执行；当前规则仅作为可校验、可取消的页面草稿。"
            }
            StatusNotice {
                objectName: "automationLabNotice"
                visible: root.automationLabEnabled
                Layout.fillWidth: true
                Layout.leftMargin: Theme.Palette.pageMargin
                Layout.rightMargin: Theme.Palette.pageMargin
                warning: true
                text: "隔离规则配置已接入。所有规则和自动化总开关保持关闭；这里只保存受限配置，不调度、不触发、不发送通知、不执行工作流或启动应用。"
            }
            SectionCard {
                objectName: "automationSectionsCard"
                Layout.fillWidth: true
                Layout.leftMargin: Theme.Palette.pageMargin
                Layout.rightMargin: Theme.Palette.pageMargin
                title: "规则与记录"
                subtitle: "活动记录、运行历史和规则触发计划需要独立的真实服务事实。"
                Flow {
                    Layout.fillWidth: true
                    spacing: 7
                    Repeater {
                        model: [
                            { id: "rules", label: "规则中心" }, { id: "editor", label: "规则编辑" },
                            { id: "activity", label: "活动" }, { id: "runs", label: "运行历史" },
                            { id: "plan", label: "触发计划预览" }
                        ]
                        delegate: Button {
                            required property var modelData
                            objectName: "automationTab_" + modelData.id
                            text: modelData.label
                            checkable: true
                            checked: root.selectedSection === modelData.id
                            onClicked: root.selectSection(modelData.id)
                        }
                    }
                }
                Item {
                    visible: root.selectedSection === "rules"
                    Layout.fillWidth: true
                    implicitHeight: root.automationLabEnabled ? automationLabPanel.implicitHeight : automationPanel.implicitHeight
                    ColumnLayout {
                        id: automationPanel
                        anchors.left: parent.left
                        anchors.right: parent.right
                        spacing: 10
                        visible: root.selectedSection === "rules" && !root.automationLabEnabled
                        Label { text: "自动化规则列表尚未连接"; color: Theme.Palette.textPrimary; font.weight: Font.DemiBold }
                        StatusNotice {
                            objectName: "automationRulesUnavailable"
                            Layout.fillWidth: true
                            warning: true
                            text: "没有读取规则服务，因此不能推断规则列表为空。可以打开“规则编辑”创建临时草稿。"
                        }
                    }
                    ColumnLayout {
                        id: automationLabPanel
                        anchors.left: parent.left
                        anchors.right: parent.right
                        spacing: 10
                        visible: root.selectedSection === "rules" && root.automationLabEnabled
                        RowLayout {
                            Layout.fillWidth: true
                            Button {
                                objectName: "automationRefreshRules"
                                text: "刷新规则"
                                onClicked: root.automationBridge.refreshRules()
                            }
                            Button {
                                objectName: "automationStartNewRule"
                                text: "新建禁用规则"
                                enabled: !root.automationBridge.unresolved
                                onClicked: {
                                    if (root.automationBridge.beginNewRule())
                                        root.selectSection("editor")
                                }
                            }
                        }
                        Label {
                            Layout.fillWidth: true
                            text: root.automationBridge.items.length
                                ? "隔离配置（" + root.automationBridge.items.length + "）"
                                : "当前没有已保存规则；空列表来自隔离数据库回读。"
                            color: Theme.Palette.textPrimary
                            wrapMode: Text.Wrap
                        }
                        Repeater {
                            model: root.automationBridge.items
                            delegate: Button {
                                required property var modelData
                                objectName: "automationRuleItem_" + modelData.ruleId
                                Layout.fillWidth: true
                                text: modelData.name + "  ·  v" + modelData.version + "  ·  " + modelData.statusLabel
                                checkable: true
                                checked: root.automationBridge.selectedRuleId === modelData.ruleId
                                onClicked: {
                                    if (root.automationBridge.selectRule(modelData.ruleId))
                                        root.selectSection("editor")
                                }
                            }
                        }
                        StatusNotice {
                            objectName: "automationGlobalGateStatus"
                            Layout.fillWidth: true
                            warning: true
                            text: "隔离自动化总开关：" + (root.automationBridge.globalEnabled ? "异常开启；写入应被阻断。" : "已关闭")
                        }
                        StatusNotice {
                            objectName: "automationRuleLabStatus"
                            Layout.fillWidth: true
                            warning: root.automationBridge.unresolved || root.automationBridge.dirty
                            text: root.automationBridge.status
                        }
                        Button {
                            objectName: "automationReviewUnknown"
                            visible: root.automationBridge.unresolved
                            text: "只读复核未决结果"
                            onClicked: root.automationBridge.reviewUnresolved()
                        }
                    }
                }
                Item {
                    visible: root.selectedSection === "editor"
                    Layout.fillWidth: true
                    implicitHeight: root.automationLabEnabled ? automationLabEditor.implicitHeight : ruleEditor.implicitHeight
                    ColumnLayout {
                        id: ruleEditor
                        anchors.left: parent.left
                        anchors.right: parent.right
                        spacing: 9
                        visible: root.selectedSection === "editor" && !root.automationLabEnabled
                        Label { text: "本地规则草稿"; color: Theme.Palette.textPrimary; font.weight: Font.DemiBold }
                        TextField {
                            objectName: "automationRuleName"
                            Layout.fillWidth: true
                            placeholderText: "规则名称"
                            text: root.ruleName
                            onTextEdited: root.ruleName = text
                        }
                        ComboBox {
                            objectName: "automationRuleTriggerDraft"
                            Layout.fillWidth: true
                            model: ["手动条件草稿", "设备状态条件草稿", "时间条件草稿"]
                            currentIndex: Math.max(0, model.indexOf(root.ruleTrigger))
                            onActivated: root.ruleTrigger = currentText
                        }
                        TextArea {
                            objectName: "automationRuleCondition"
                            Layout.fillWidth: true
                            Layout.preferredHeight: 100
                            placeholderText: "描述待校验的条件（不会被执行）"
                            text: root.ruleCondition
                            wrapMode: TextEdit.Wrap
                            onTextChanged: if (activeFocus) root.ruleCondition = text
                        }
                        Label {
                            objectName: "automationRuleDraftStatus"
                            Layout.fillWidth: true
                            text: root.draftStatus
                            color: Theme.Palette.warningStatus
                            wrapMode: Text.Wrap
                        }
                        Flow {
                            Layout.fillWidth: true
                            spacing: 8
                            Button { objectName: "validateAutomationRuleDraft"; text: "校验草稿"; onClicked: root.validateDraft() }
                            Button { objectName: "cancelAutomationRuleDraft"; text: "取消草稿"; onClicked: root.cancelDraft() }
                            Button { objectName: "saveAutomationRuleDisabled"; text: "保存规则（未接入）"; enabled: false }
                            Button { objectName: "toggleAutomationRuleDisabled"; text: "启停（未接入）"; enabled: false }
                        }
                    }
                    ColumnLayout {
                        id: automationLabEditor
                        anchors.left: parent.left
                        anchors.right: parent.right
                        spacing: 9
                        visible: root.selectedSection === "editor" && root.automationLabEnabled
                        Label {
                            objectName: "automationLabRuleVersion"
                            text: root.automationBridge.selectedRuleId
                                ? "已保存规则 v" + root.automationBridge.selectedVersion + "；保存新版本会使其继续保持禁用。"
                                : "新规则配置；确认后创建版本 v1，默认禁用。"
                            color: Theme.Palette.textPrimary
                            wrapMode: Text.Wrap
                        }
                        TextField {
                            objectName: "automationLabRuleName"
                            Layout.fillWidth: true
                            placeholderText: "规则名称"
                            text: root.automationBridge.draftName
                            onTextEdited: root.automationBridge.setDraftName(text)
                        }
                        TextArea {
                            objectName: "automationLabRuleDescription"
                            Layout.fillWidth: true
                            Layout.preferredHeight: 84
                            placeholderText: "规则说明"
                            text: root.automationBridge.draftDescription
                            wrapMode: TextEdit.Wrap
                            onTextChanged: if (activeFocus) root.automationBridge.setDraftDescription(text)
                        }
                        SectionCard {
                            Layout.fillWidth: true
                            title: "固定规则定义"
                            subtitle: "手动触发 → 本地记录；没有自由表达式或可执行脚本。"
                            Label {
                                Layout.fillWidth: true
                                text: "定义只保存在临时数据库。单条规则禁用，自动化总开关关闭，不会调度或运行。"
                                color: Theme.Palette.textSecondary
                                wrapMode: Text.Wrap
                            }
                        }
                        StatusNotice {
                            objectName: "automationLabEditorStatus"
                            Layout.fillWidth: true
                            warning: root.automationBridge.unresolved
                            text: root.automationBridge.status
                        }
                        Flow {
                            Layout.fillWidth: true
                            spacing: 8
                            Button {
                                objectName: "automationSaveRuleDisabled"
                                text: "预览并确认保存"
                                enabled: !root.automationBridge.unresolved
                                onClicked: root.openRuleSaveConfirmation()
                            }
                            Button {
                                objectName: "automationDeleteRule"
                                text: "删除规则"
                                enabled: Boolean(root.automationBridge.selectedRuleId) && !root.automationBridge.unresolved
                                onClicked: root.openRuleDeleteConfirmation()
                            }
                            Button {
                                objectName: "automationCancelRuleDraft"
                                text: "取消草稿"
                                enabled: !root.automationBridge.unresolved
                                onClicked: root.automationBridge.cancelDraft()
                            }
                            Button {
                                objectName: "automationReturnToRuleList"
                                text: "返回规则列表"
                                onClicked: root.selectSection("rules")
                            }
                        }
                    }
                }
                Item {
                    Layout.fillWidth: true
                    implicitHeight: 93
                    visible: root.selectedSection === "activity" || root.selectedSection === "runs"
                    ColumnLayout {
                        anchors.fill: parent
                        StatusNotice {
                            objectName: root.selectedSection === "activity" ? "automationActivityUnavailable" : "automationRunsUnavailable"
                            Layout.fillWidth: true
                            warning: true
                            text: root.selectedSection === "activity"
                                ? "活动来源未接入；当前无法读取活动事实，不代表没有活动。"
                                : "运行历史来源未接入；不能显示模拟运行、失败或完成记录。"
                        }
                    }
                }
                Item {
                    Layout.fillWidth: true
                    implicitHeight: 118
                    visible: root.selectedSection === "plan"
                    ColumnLayout {
                        anchors.fill: parent
                        spacing: 8
                        StatusNotice {
                            objectName: "automationPlanUnavailable"
                            Layout.fillWidth: true
                            warning: true
                            text: "规则触发计划不是用户主动生成的工作空间计划。规则服务和独立计划入口未接入，本页不会创建计划或任务。"
                        }
                        Button { objectName: "automationPlanDisabled"; text: "生成触发计划（未接入）"; enabled: false }
                    }
                }
            }
            Item { Layout.preferredHeight: 16 }
        }
    }

    Dialog {
        id: ruleConfirmDialog
        objectName: "automationRuleConfirmDialog"
        modal: true
        dim: true
        title: intentKind === "delete" ? "确认删除规则" : "确认保存禁用规则"
        property string intentToken: ""
        property string intentKind: "save"
        standardButtons: Dialog.NoButton
        contentItem: ColumnLayout {
            spacing: 10
            Label {
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                objectName: "automationRulePreviewSummary"
                text: ruleConfirmDialog.intentKind === "delete"
                    ? "将软删除规则“" + (root.automationBridge.selectedDetail ? root.automationBridge.selectedDetail.name : "未知规则")
                        + "”（v" + root.automationBridge.selectedVersion + "）。V1 会保留历史记录和审计；不会删除运行记录或执行动作。"
                    : "规则名称：“" + root.automationBridge.draftName + "”\n说明：" + root.automationBridge.draftDescription
                        + "\n定义：手动触发 → 本地记录（固定）\n版本："
                        + (root.automationBridge.selectedRuleId
                            ? "v" + root.automationBridge.selectedVersion + " → v" + (root.automationBridge.selectedVersion + 1)
                            : "新建 v1")
                        + "\n仅写入本次隔离 SQLite；总开关关闭、规则禁用，不创建运行、计划或通知。"
            }
            RowLayout {
                Layout.fillWidth: true
                Button {
                    objectName: "automationRuleConfirm"
                    text: ruleConfirmDialog.intentKind === "delete" ? "确认删除" : "确认保存"
                    onClicked: ruleConfirmDialog.accept()
                }
                Button {
                    objectName: "automationRuleCancel"
                    text: "取消"
                    onClicked: ruleConfirmDialog.reject()
                }
            }
        }
        onAccepted: root.automationBridge.confirmIntent(intentToken)
        onRejected: root.automationBridge.cancelIntent(intentToken)
    }
}
