import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../theme" as Theme

Item {
    id: root
    objectName: "automationCenterPage"
    signal navigate(string route)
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
                Layout.fillWidth: true
                Layout.leftMargin: Theme.Palette.pageMargin
                Layout.rightMargin: Theme.Palette.pageMargin
                warning: true
                text: "自动化规则服务未接入。此页不保存规则、不申请权限、不启停或触发执行；当前规则仅作为可校验、可取消的页面草稿。"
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
                    implicitHeight: automationPanel.implicitHeight
                    ColumnLayout {
                        id: automationPanel
                        anchors.left: parent.left
                        anchors.right: parent.right
                        spacing: 10
                        visible: root.selectedSection === "rules"
                        Label { text: "自动化规则列表尚未连接"; color: Theme.Palette.textPrimary; font.weight: Font.DemiBold }
                        StatusNotice {
                            objectName: "automationRulesUnavailable"
                            Layout.fillWidth: true
                            warning: true
                            text: "没有读取规则服务，因此不能推断规则列表为空。可以打开“规则编辑”创建临时草稿。"
                        }
                    }
                }
                Item {
                    visible: root.selectedSection === "editor"
                    Layout.fillWidth: true
                    implicitHeight: ruleEditor.implicitHeight
                    ColumnLayout {
                        id: ruleEditor
                        anchors.left: parent.left
                        anchors.right: parent.right
                        spacing: 9
                        visible: root.selectedSection === "editor"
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
}
