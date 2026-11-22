import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../theme" as Theme

Item {
    id: root
    objectName: "coordinationInsightsPage"
    signal navigate(string route)
    property string selectedSection: "tasks"
    property string scenarioName: ""
    property string scenarioCondition: ""
    property string scenarioSuggestion: ""
    property string scenarioStatus: "情境服务未接入；草稿仅留在当前页面。"

    function selectSection(value) {
        if (["tasks", "insights", "proactive", "scenarios", "scenario-editor"].indexOf(value) < 0)
            return false
        selectedSection = value
        return true
    }
    function validateScenario() {
        if (!scenarioName.trim() || !scenarioCondition.trim() || !scenarioSuggestion.trim()) {
            scenarioStatus = "请填写名称、条件和建议内容；草稿未保存或触发。"
            return false
        }
        scenarioStatus = "草稿字段完整；没有已连接的规则保存或建议触发服务。"
        return true
    }
    function cancelScenario() {
        scenarioName = ""
        scenarioCondition = ""
        scenarioSuggestion = ""
        scenarioStatus = "情境草稿已取消；没有创建任务、提醒或建议事实。"
    }

    ScrollView {
        objectName: "coordinationPageScroll"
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
                Label { Layout.fillWidth: true; text: "协调与洞察"; color: Theme.Palette.textPrimary; font.pixelSize: 24; font.weight: Font.DemiBold }
                Button { objectName: "coordinationBackToFeatures"; text: "全部功能"; onClicked: root.navigate("all") }
            }
            StatusNotice {
                objectName: "coordinationServiceNotice"
                Layout.fillWidth: true
                Layout.leftMargin: Theme.Palette.pageMargin
                Layout.rightMargin: Theme.Palette.pageMargin
                warning: true
                text: "当前未连接任务协调、洞察或情境建议服务。界面会区分不可读取与无记录；建议不等于确认或执行许可。"
            }
            SectionCard {
                Layout.fillWidth: true
                Layout.leftMargin: Theme.Palette.pageMargin
                Layout.rightMargin: Theme.Palette.pageMargin
                title: "任务、建议与情境"
                subtitle: "来源证据和推测分开展示；当前没有连接可核验的任务事实来源。"
                Flow {
                    Layout.fillWidth: true
                    spacing: 7
                    Repeater {
                        model: [
                            {id:"tasks",label:"任务协调"}, {id:"insights",label:"只读洞察"},
                            {id:"proactive",label:"主动协调"}, {id:"scenarios",label:"情境目录"},
                            {id:"scenario-editor",label:"情境规则草稿"}
                        ]
                        delegate: Button {
                            required property var modelData
                            objectName: "coordinationTab_" + modelData.id
                            text: modelData.label
                            checkable: true
                            checked: root.selectedSection === modelData.id
                            onClicked: root.selectSection(modelData.id)
                        }
                    }
                }
                Item {
                    visible: ["tasks", "insights", "proactive", "scenarios"].indexOf(root.selectedSection) >= 0
                    Layout.fillWidth: true
                    implicitHeight: coordinationStatusColumn.implicitHeight
                    ColumnLayout {
                        id: coordinationStatusColumn
                        anchors.left: parent.left
                        anchors.right: parent.right
                        spacing: 8
                        StatusNotice {
                            objectName: "coordinationEvidenceStatus"
                            Layout.fillWidth: true
                            warning: true
                            text: root.selectedSection === "tasks"
                                ? "任务协调：任务事实服务未连接；状态未知，不能以空列表断言没有任务。"
                                : root.selectedSection === "insights"
                                    ? "只读洞察：证据来源未连接；没有生成诊断、趋势结论或情境推测。"
                                    : root.selectedSection === "proactive"
                                        ? "主动协调：建议策略服务未接入；没有自动创建待办、计划或权限。"
                                        : "情境目录：没有连接已保存的情境规则；当前不是空目录的确认结果。"
                        }
                        Label {
                            objectName: "coordinationInferenceBoundary"
                            Layout.fillWidth: true
                            text: "建议状态：未生成 · 来源证据：不可用 · 用户确认：未发生 · 执行许可：未授予"
                            color: Theme.Palette.textMuted
                            wrapMode: Text.Wrap
                        }
                    }
                }
                Item {
                    visible: root.selectedSection === "scenario-editor"
                    Layout.fillWidth: true
                    implicitHeight: scenarioEditor.implicitHeight
                    ColumnLayout {
                        id: scenarioEditor
                        anchors.left: parent.left
                        anchors.right: parent.right
                        spacing: 8
                        Label { text: "情境规则本地草稿"; color: Theme.Palette.textPrimary; font.weight: Font.DemiBold }
                        TextField { objectName: "scenarioDraftName"; Layout.fillWidth: true; placeholderText: "情境名称"; text: root.scenarioName; onTextEdited: root.scenarioName = text }
                        TextArea { objectName: "scenarioDraftCondition"; Layout.fillWidth: true; Layout.preferredHeight: 75; placeholderText: "条件草稿（不会触发）"; text: root.scenarioCondition; wrapMode: TextEdit.Wrap; onTextChanged: if (activeFocus) root.scenarioCondition = text }
                        TextArea { objectName: "scenarioDraftSuggestion"; Layout.fillWidth: true; Layout.preferredHeight: 75; placeholderText: "建议草稿（不代表事实或许可）"; text: root.scenarioSuggestion; wrapMode: TextEdit.Wrap; onTextChanged: if (activeFocus) root.scenarioSuggestion = text }
                        Label { objectName: "scenarioDraftStatus"; Layout.fillWidth: true; text: root.scenarioStatus; color: Theme.Palette.warningStatus; wrapMode: Text.Wrap }
                        Flow {
                            Layout.fillWidth: true
                            spacing: 8
                            Button { objectName: "validateScenarioDraft"; text: "校验草稿"; onClicked: root.validateScenario() }
                            Button { objectName: "cancelScenarioDraft"; text: "取消草稿"; onClicked: root.cancelScenario() }
                            Button { objectName: "saveScenarioDisabled"; text: "保存规则（未接入）"; enabled: false }
                            Button { objectName: "triggerScenarioDisabled"; text: "触发建议（未接入）"; enabled: false }
                        }
                    }
                }
            }
            Item { Layout.preferredHeight: 16 }
        }
    }
}
