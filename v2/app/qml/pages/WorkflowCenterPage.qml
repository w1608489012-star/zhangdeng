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
    property string draftName: ""
    property var draftSteps: ["人工检查步骤（草稿）", "人工审批检查点（草稿）"]
    property var stepOptions: ["人工检查步骤（草稿）", "人工审批检查点（草稿）", "只读状态摘要草稿"]
    property string newStepChoice: "人工检查步骤（草稿）"
    property string draftStatus: "通用工作流服务未连接；草稿不会保存或运行。"

    function selectSection(value) {
        if (["workflows", "editor", "preview"].indexOf(value) < 0)
            return false
        selectedSection = value
        return true
    }
    function moveStep(index, delta) {
        var target = index + delta
        if (target < 0 || target >= draftSteps.length)
            return false
        var copy = draftSteps.slice(0)
        var item = copy[index]
        copy[index] = copy[target]
        copy[target] = item
        draftSteps = copy
        draftStatus = "草稿步骤顺序已调整；没有创建工作流配置。"
        return true
    }
    function addDraftStep(value) {
        if (stepOptions.indexOf(value) < 0)
            return false
        draftSteps = draftSteps.concat([value])
        draftStatus = "已加入受限步骤草稿；没有保存或运行工作流。"
        return true
    }
    function removeDraftStep(index) {
        if (index < 0 || index >= draftSteps.length)
            return false
        var copy = draftSteps.slice(0)
        copy.splice(index, 1)
        draftSteps = copy
        draftStatus = "已从本地草稿移除步骤；没有更改已保存工作流。"
        return true
    }
    function validateDraft() {
        if (!draftName.trim() || draftSteps.length < 1) {
            draftStatus = "工作流草稿需要名称和至少一个步骤。"
            return false
        }
        draftStatus = "本地步骤草稿有效；没有正式保存、审批或运行服务。"
        return true
    }
    function cancelDraft() {
        draftName = ""
        draftSteps = ["人工检查步骤（草稿）", "人工审批检查点（草稿）"]
        draftStatus = "工作流草稿已取消；没有写入配置、任务或运行记录。"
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
                warning: true
                text: "此页提供固定的本地工作流草稿与预览。当前没有连接通用工作流持久化、权限或运行服务；不会生成配置、创建任务、批准、授权或执行步骤。"
            }
            SectionCard {
                Layout.fillWidth: true
                Layout.leftMargin: Theme.Palette.pageMargin
                Layout.rightMargin: Theme.Palette.pageMargin
                title: "工作流状态与草稿"
                subtitle: "个人技能卡中的固定模板与通用工作流中心是不同功能。"
                Flow {
                    Layout.fillWidth: true
                    spacing: 7
                    Repeater {
                        model: [{id:"workflows",label:"工作流列表"},{id:"editor",label:"编辑草稿"},{id:"preview",label:"审批预览"}]
                        delegate: Button {
                            required property var modelData
                            objectName: "workflowTab_" + modelData.id
                            text: modelData.label
                            checkable: true
                            checked: root.selectedSection === modelData.id
                            onClicked: root.selectSection(modelData.id)
                        }
                    }
                }
                Item {
                    visible: root.selectedSection === "workflows"
                    Layout.fillWidth: true
                    implicitHeight: 82
                    ColumnLayout {
                        anchors.fill: parent
                        Label { text: "尚未读取工作流列表"; color: Theme.Palette.textPrimary; font.weight: Font.DemiBold }
                        Label {
                            objectName: "workflowRunStateContract"
                            Layout.fillWidth: true
                            text: "运行状态名称（仅供识别，不是实际记录）：等待处理 · 失败 · 已取消 · 部分完成 · 未知"
                            color: Theme.Palette.textMuted
                            wrapMode: Text.Wrap
                        }
                        StatusNotice {
                            objectName: "workflowListUnavailable"
                            Layout.fillWidth: true
                            warning: true
                            text: "通用工作流服务未连接；这是未知/不可读取状态，不表示工作流列表为空。"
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
                            placeholderText: "本地草稿名称"
                            text: root.draftName
                            onTextEdited: root.draftName = text
                        }
                        Label { text: "固定草稿步骤（只可排序，不开放任意代码或执行类型）"; color: Theme.Palette.textMuted; wrapMode: Text.Wrap; Layout.fillWidth: true }
                        RowLayout {
                            Layout.fillWidth: true
                            ComboBox {
                                objectName: "workflowDraftStepChoice"
                                Layout.fillWidth: true
                                model: root.stepOptions
                                onActivated: root.newStepChoice = currentText
                            }
                            Button { objectName: "addWorkflowDraftStep"; text: "添加受限步骤"; onClicked: root.addDraftStep(root.newStepChoice) }
                        }
                        Repeater {
                            model: root.draftSteps
                            delegate: RowLayout {
                                required property string modelData
                                required property int index
                                objectName: "workflowDraftStep_" + index
                                Layout.fillWidth: true
                                Label { Layout.fillWidth: true; text: (index + 1) + ". " + modelData; color: Theme.Palette.textBody; wrapMode: Text.Wrap }
                                Button { objectName: "workflowStepUp_" + index; text: "上移"; enabled: index > 0; onClicked: root.moveStep(index, -1) }
                                Button { objectName: "workflowStepDown_" + index; text: "下移"; enabled: index < root.draftSteps.length - 1; onClicked: root.moveStep(index, 1) }
                                Button { objectName: "workflowStepRemove_" + index; text: "移除"; onClicked: root.removeDraftStep(index) }
                            }
                        }
                        Label { objectName: "workflowDraftStatus"; Layout.fillWidth: true; text: root.draftStatus; color: Theme.Palette.warningStatus; wrapMode: Text.Wrap }
                        Flow {
                            Layout.fillWidth: true
                            spacing: 8
                            Button { objectName: "validateWorkflowDraft"; text: "校验草稿"; onClicked: root.validateDraft() }
                            Button { objectName: "openWorkflowDraftPreview"; text: "预览当前草稿"; onClicked: workflowPreview.open() }
                            Button { objectName: "cancelWorkflowDraft"; text: "取消草稿"; onClicked: root.cancelDraft() }
                            Button { objectName: "saveWorkflowDisabled"; text: "保存工作流（未接入）"; enabled: false }
                        }
                    }
                }
                Item {
                    visible: root.selectedSection === "preview"
                    Layout.fillWidth: true
                    implicitHeight: 90
                    ColumnLayout {
                        anchors.fill: parent
                        StatusNotice {
                            objectName: "workflowApprovalUnavailable"
                            Layout.fillWidth: true
                            warning: true
                            text: "审批服务与已保存版本未接入。可以查看下方本地草稿结构，但没有可核验的版本差异；预览不代表审批或执行许可。"
                        }
                        Button { objectName: "showWorkflowDraftPreview"; text: "查看草稿步骤"; onClicked: workflowPreview.open() }
                    }
                }
            }
            Item { Layout.preferredHeight: 16 }
        }
    }

    Dialog {
        id: workflowPreview
        objectName: "workflowDraftPreviewDialog"
        modal: true
        title: "工作流草稿预览"
        width: Math.min(root.width - 40, 520)
        anchors.centerIn: Overlay.overlay
        standardButtons: Dialog.NoButton
        contentItem: ColumnLayout {
            spacing: 8
            Label { objectName: "workflowPreviewName"; Layout.fillWidth: true; text: "名称：" + (root.draftName.trim() || "（未填写）"); color: Theme.Palette.textPrimary; wrapMode: Text.Wrap }
            Label { Layout.fillWidth: true; text: "版本差异：未知（没有已保存版本可比较）"; color: Theme.Palette.warningStatus; wrapMode: Text.Wrap }
            Repeater {
                model: root.draftSteps
                delegate: Label { required property string modelData; required property int index; Layout.fillWidth: true; text: (index + 1) + ". " + modelData; color: Theme.Palette.textBody; wrapMode: Text.Wrap }
            }
            StatusNotice { Layout.fillWidth: true; warning: true; text: "仅为当前页面的草稿预览。不会生成配置、授权工作流、创建运行或启动步骤。" }
        }
        footer: Button { objectName: "closeWorkflowPreview"; text: "关闭预览"; onClicked: workflowPreview.close() }
    }
}
