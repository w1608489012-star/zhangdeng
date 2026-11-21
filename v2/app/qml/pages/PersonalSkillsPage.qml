import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../theme" as Theme

Item {
    id: root
    objectName: "personalSkillsPage"
    property string selectedToken: personalSkills.selectedToken
    property string editingToken: ""
    property bool creating: true
    property var editTargetTokens: []
    property string deleteToken: ""
    property string invocationToken: ""
    property bool invocationConsumed: false

    function selectedCard() {
        const rows = personalSkills.cards
        for (let index = 0; index < rows.length; index++)
            if (rows[index].token === selectedToken) return rows[index]
        return null
    }
    function targetLabel(token) {
        const rows = personalSkills.targetChoices
        for (let index = 0; index < rows.length; index++)
            if (rows[index].token === token) return rows[index].kind + "｜" + rows[index].displayLabel
        return "目标身份已失效；移除或重新选择"
    }
    function targetAvailable(token) {
        const rows = personalSkills.targetChoices
        for (let index = 0; index < rows.length; index++)
            if (rows[index].token === token) return rows[index].available
        return false
    }
    function beginCreate() {
        creating = true
        editingToken = ""
        editName.text = ""
        editDescription.text = ""
        editTargetTokens = []
        editDialog.open()
        editName.forceActiveFocus()
    }
    function beginUpdate() {
        const card = selectedCard()
        if (!card) return
        const draft = personalSkills.beginEdit(card.token)
        if (!draft || !draft.token) return
        creating = false
        editingToken = draft.token
        editName.text = draft.name || ""
        editDescription.text = draft.description || ""
        editTargetTokens = draft.targets || []
        editDialog.open()
        editName.forceActiveFocus()
    }
    function openInvocation() {
        const card = selectedCard()
        if (!card) return
        const preview = personalSkills.prepareInvocation(card.token, outputName.text)
        if (!preview || !preview.token) return
        invocationToken = String(preview.token)
        invocationConsumed = false
        invocationTitle.text = String(preview.name || "")
        invocationVersion.text = "技能卡版本 v" + String(preview.version || "") + " → 新工作空间初始版本 v1"
        invocationTargets.model = preview.targets || []
        invocationNotice.text = String(preview.notice || "")
        invocationDialog.open()
    }
    function saveCard() {
        let succeeded = false
        if (creating)
            succeeded = personalSkills.createCard(editName.text, editDescription.text, editTargetTokens)
        else
            succeeded = personalSkills.updateCard(editingToken, editName.text, editDescription.text, editTargetTokens)
        if (succeeded) {
            editDialog.close()
            selectedToken = personalSkills.selectedToken
        }
    }

    Connections {
        target: personalSkills
        function onChanged() {
            const rows = personalSkills.cards
            let current = false
            for (let index = 0; index < rows.length; index++)
                if (rows[index].token === root.selectedToken) current = true
            if (!current)
                root.selectedToken = personalSkills.selectedToken
        }
    }

    Component.onCompleted: personalSkills.setPageActive(true)
    Component.onDestruction: personalSkills.setPageActive(false)

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 18
        spacing: 10

        RowLayout {
            Layout.fillWidth: true
            Label {
                text: "个人技能卡"
                color: Theme.Palette.textPrimary
                font.pixelSize: 23
                font.weight: Font.Bold
                Layout.fillWidth: true
            }
            Button { objectName: "refreshPersonalSkills"; text: "刷新"; enabled: personalSkills.enabled; onClicked: { personalSkills.refresh(selectedToken); selectedToken = personalSkills.selectedToken } }
            Button { objectName: "newPersonalSkill"; text: "新建技能卡"; highlighted: true; enabled: personalSkills.writable; onClicked: root.beginCreate() }
        }

        StatusNotice {
            objectName: "skillPrivacyNotice"
            Layout.fillWidth: true
            warning: true
            text: personalSkills.enabled
                ? "仅在本次隔离实验中使用合成目标。启动实验已在临时数据库登记不可运行的合成应用与目录，并预置对应 V1 权限记录；这些记录只用于权限复核。技能卡启停不会改变权限。配置与临时数据库由同一会话清理；不要录入真实个人资料。确认调用只生成工作空间配置。"
                : "当前模式没有接入个人技能卡；不会读取或创建正式个人技能配置。"
        }

        RowLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 12

            SectionCard {
                objectName: "skillCardListPanel"
                Layout.preferredWidth: Math.max(250, Math.min(330, root.width * 0.32))
                Layout.fillHeight: true
                title: "技能卡"
                subtitle: "选择后查看当前授权与目标状态。"

                ListView {
                    id: cardList
                    objectName: "personalSkillCardList"
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    clip: true
                    model: personalSkills.cards
                    spacing: 6
                    delegate: Button {
                        required property var modelData
                        objectName: "skillCardDelegate"
                        property string skillCardName: modelData.name
                        width: cardList.width
                        height: 72
                        text: modelData.name + "\n" + modelData.kind + " · v" + modelData.version
                              + " · " + (modelData.enabled ? "启用" : "停用")
                              + " · " + (modelData.available ? "目标可用" : "目标不可用")
                        highlighted: modelData.token === root.selectedToken
                        onClicked: {
                            root.selectedToken = String(modelData.token)
                            personalSkills.selectCard(root.selectedToken)
                        }
                        contentItem: Label {
                            text: parent.text
                            color: parent.highlighted ? Theme.Palette.accentText : Theme.Palette.textSecondary
                            font.pixelSize: 12
                            wrapMode: Text.Wrap
                            elide: Text.ElideRight
                            verticalAlignment: Text.AlignVCenter
                        }
                    }
                    Label {
                        anchors.centerIn: parent
                        visible: personalSkills.enabled && personalSkills.cards.length === 0
                        text: "暂无工作空间型技能卡"
                        color: Theme.Palette.textMuted
                    }
                }
            }

            SectionCard {
                objectName: "skillCardDetailsPanel"
                Layout.fillWidth: true
                Layout.fillHeight: true
                title: "卡片详情"
                subtitle: "模板只保存目标引用及顺序，不启动或打开目标。"

                ScrollView {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    clip: true
                    ColumnLayout {
                        width: parent.width
                        spacing: 9
                        Label { objectName: "skillSelectedName"; text: root.selectedCard() ? root.selectedCard().name : "未选择技能卡"; color: Theme.Palette.textPrimary; font.pixelSize: 17; font.weight: Font.DemiBold; wrapMode: Text.Wrap; Layout.fillWidth: true }
                        Label { objectName: "skillSelectedDescription"; text: root.selectedCard() ? (root.selectedCard().description || "（无说明）") : "新建或选择一张卡片。"; color: Theme.Palette.textMuted; font.pixelSize: 12; wrapMode: Text.Wrap; Layout.fillWidth: true }
                        Label {
                            objectName: "skillSelectedStatus"
                            text: root.selectedCard()
                                ? "版本 v" + root.selectedCard().version + " · " + (root.selectedCard().enabled ? "已启用" : "已停用") + " · " + (root.selectedCard().available ? "目标可用" : (root.selectedCard().reason || "目标状态未知"))
                                : "工作流技能卡不在本页面显示或调用。"
                            color: root.selectedCard() && !root.selectedCard().available ? Theme.Palette.warningText : Theme.Palette.textSecondary
                            font.pixelSize: 12
                            wrapMode: Text.Wrap
                            Layout.fillWidth: true
                        }
                        Label { text: "绑定目标顺序"; color: Theme.Palette.textPrimary; font.pixelSize: 13; font.weight: Font.DemiBold; Layout.topMargin: 8 }
                        Repeater {
                            model: root.selectedCard() ? root.selectedCard().targets : []
                            delegate: Label { required property string modelData; required property int index; text: (index + 1) + ". " + modelData; color: Theme.Palette.textBody; font.pixelSize: 12; wrapMode: Text.Wrap; Layout.fillWidth: true }
                        }
                        RowLayout {
                            Layout.fillWidth: true
                            Button { objectName: "editPersonalSkill"; text: "编辑"; enabled: root.selectedCard() && personalSkills.writable; onClicked: root.beginUpdate() }
                            Button { objectName: "copyPersonalSkill"; text: "复制"; enabled: root.selectedCard() && personalSkills.writable; onClicked: { personalSkills.copyCard(root.selectedToken); root.selectedToken = personalSkills.selectedToken } }
                            Button { objectName: "togglePersonalSkill"; text: root.selectedCard() && root.selectedCard().enabled ? "停用" : "启用"; enabled: root.selectedCard() && personalSkills.writable && (root.selectedCard().enabled || root.selectedCard().available); onClicked: { personalSkills.setCardEnabled(root.selectedToken, !root.selectedCard().enabled); root.selectedToken = personalSkills.selectedToken } }
                        }
                        RowLayout {
                            Layout.fillWidth: true
                            TextField { id: outputName; objectName: "skillOutputName"; Layout.fillWidth: true; placeholderText: "新工作空间名称"; enabled: personalSkills.writable && root.selectedCard() && root.selectedCard().enabled && root.selectedCard().available }
                            Button { objectName: "previewPersonalSkill"; text: "预览生成配置"; highlighted: true; enabled: personalSkills.writable && root.selectedCard() && root.selectedCard().enabled && root.selectedCard().available && outputName.text.trim().length > 0; onClicked: root.openInvocation() }
                            Button { objectName: "deletePersonalSkill"; text: "删除"; enabled: root.selectedCard() && personalSkills.writable; onClicked: { root.deleteToken = root.selectedToken; deleteDialog.open() } }
                        }
                        StatusNotice { objectName: "skillUnknownNotice"; Layout.fillWidth: true; visible: personalSkills.unresolved; warning: true; text: personalSkills.status }
                        Button { objectName: "verifyUnknownSkillResult"; text: "只读核验本次生成结果"; visible: personalSkills.unresolved; highlighted: true; onClicked: personalSkills.verifyUnknown() }
                        StatusNotice { objectName: "personalSkillStatus"; Layout.fillWidth: true; warning: personalSkills.state === "error" || personalSkills.state === "conflict" || personalSkills.state === "unknown" || personalSkills.state === "blocked"; text: personalSkills.status }
                        Label { text: "启用技能卡不授予权限；生成配置不等于启动工作空间、应用或目录。"; color: Theme.Palette.textSubtle; font.pixelSize: 11; wrapMode: Text.Wrap; Layout.fillWidth: true }
                    }
                }
            }
        }
    }

    Dialog {
        id: editDialog
        objectName: "personalSkillEditorDialog"
        modal: true
        focus: true
        title: root.creating ? "新建工作空间型技能卡" : "编辑工作空间型技能卡"
        standardButtons: Dialog.NoButton
        closePolicy: Popup.CloseOnEscape
        width: Math.min(root.width - 32, 650)
        height: Math.min(root.height - 32, 600)
        anchors.centerIn: Overlay.overlay
        contentItem: ColumnLayout {
            spacing: 9
            TextField { id: editName; objectName: "skillEditorName"; Layout.fillWidth: true; placeholderText: "技能卡名称"; maximumLength: 100 }
            TextArea { id: editDescription; objectName: "skillEditorDescription"; Layout.fillWidth: true; Layout.preferredHeight: 75; placeholderText: "说明（可留空）"; wrapMode: TextEdit.Wrap }
            Label { text: "目标旁会标明本实验预置的 V1 权限；选择目标只编辑模板，不新增或撤销权限。"; color: Theme.Palette.textMuted; font.pixelSize: 11; wrapMode: Text.Wrap; Layout.fillWidth: true }
            RowLayout {
                Layout.fillWidth: true
                ComboBox { id: targetCombo; objectName: "skillTargetChoice"; Layout.fillWidth: true; model: personalSkills.targetChoices; textRole: "displayLabel"; valueRole: "token" }
                Button { objectName: "addSkillTarget"; text: "添加"; enabled: targetCombo.currentIndex >= 0 && root.targetAvailable(String(targetCombo.currentValue || "")) && root.editTargetTokens.indexOf(String(targetCombo.currentValue || "")) < 0; onClicked: root.editTargetTokens = root.editTargetTokens.concat([String(targetCombo.currentValue)]) }
            }
            ListView {
                id: editTargetList
                objectName: "skillEditorTargetOrder"
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                model: root.editTargetTokens
                delegate: RowLayout {
                    required property string modelData
                    required property int index
                    width: editTargetList.width
                    Label { text: (index + 1) + ". " + root.targetLabel(modelData) + (root.targetAvailable(modelData) ? "" : " · 不可用"); color: root.targetAvailable(modelData) ? Theme.Palette.textBody : Theme.Palette.warningText; wrapMode: Text.Wrap; Layout.fillWidth: true }
                    Button { objectName: "moveSkillTargetUp"; text: "↑"; enabled: index > 0; onClicked: { let copy = root.editTargetTokens.slice(); const item = copy[index]; copy[index] = copy[index - 1]; copy[index - 1] = item; root.editTargetTokens = copy } }
                    Button { objectName: "moveSkillTargetDown"; text: "↓"; enabled: index < root.editTargetTokens.length - 1; onClicked: { let copy = root.editTargetTokens.slice(); const item = copy[index]; copy[index] = copy[index + 1]; copy[index + 1] = item; root.editTargetTokens = copy } }
                    Button { objectName: "removeSkillTarget"; text: "移除"; onClicked: { let copy = root.editTargetTokens.slice(); copy.splice(index, 1); root.editTargetTokens = copy } }
                }
                Label { anchors.centerIn: parent; visible: root.editTargetTokens.length === 0; text: "至少添加一个可用目标"; color: Theme.Palette.textMuted }
            }
        }
        footer: RowLayout {
            Label { text: personalSkills.status; color: Theme.Palette.warningText; wrapMode: Text.Wrap; Layout.fillWidth: true }
            Button { text: "取消"; onClicked: editDialog.close() }
            Button { objectName: "savePersonalSkill"; text: "保存"; highlighted: true; enabled: editName.text.trim().length > 0 && root.editTargetTokens.length > 0 && root.editTargetTokens.length <= 30; onClicked: root.saveCard() }
        }
    }

    Dialog {
        id: deleteDialog
        objectName: "deleteSkillConfirmation"
        modal: true
        focus: true
        title: "删除技能卡？"
        standardButtons: Dialog.NoButton
        closePolicy: Popup.CloseOnEscape
        anchors.centerIn: Overlay.overlay
        contentItem: Label { text: "只删除选中的技能卡。已经生成的工作空间配置及其历史记录会保留。"; color: Theme.Palette.textBody; wrapMode: Text.Wrap }
        footer: RowLayout {
            Item { Layout.fillWidth: true }
            Button { text: "取消"; onClicked: deleteDialog.close() }
            Button { objectName: "confirmDeleteSkill"; text: "确认删除"; highlighted: true; onClicked: { personalSkills.deleteCard(root.deleteToken, true); root.selectedToken = personalSkills.selectedToken; deleteDialog.close() } }
        }
    }

    Dialog {
        id: invocationDialog
        objectName: "skillInvocationConfirmation"
        property string capturedToken: ""
        property bool consumed: false
        modal: true
        focus: true
        title: "确认生成工作空间配置"
        standardButtons: Dialog.NoButton
        closePolicy: Popup.CloseOnEscape
        width: Math.min(root.width - 32, 520)
        anchors.centerIn: Overlay.overlay
        onClosed: {
            if (capturedToken.length && !consumed)
                personalSkills.cancelPreview(capturedToken)
            capturedToken = ""
            consumed = false
        }
        onOpened: { capturedToken = root.invocationToken; consumed = false }
        contentItem: ColumnLayout {
            spacing: 8
            Label { text: invocationTitle.text; color: Theme.Palette.textPrimary; font.pixelSize: 16; font.weight: Font.DemiBold; wrapMode: Text.Wrap; Layout.fillWidth: true }
            Label { text: invocationVersion.text; color: Theme.Palette.textMuted; font.pixelSize: 11 }
            Repeater { id: invocationTargets; delegate: Label { required property string modelData; text: "• " + modelData; color: Theme.Palette.textBody; wrapMode: Text.Wrap; Layout.fillWidth: true } }
            StatusNotice { text: invocationNotice.text; warning: true; Layout.fillWidth: true }
            Label { text: "继续只会创建新的隔离工作空间配置；不会启动应用、打开目录或执行工作流。"; color: Theme.Palette.textMuted; wrapMode: Text.Wrap; Layout.fillWidth: true }
        }
        footer: RowLayout {
            Label { id: invocationVersion; visible: false }
            Label { id: invocationNotice; visible: false }
            Label { id: invocationTitle; visible: false }
            Item { Layout.fillWidth: true }
            Button { objectName: "cancelSkillInvocation"; text: "取消预览"; onClicked: invocationDialog.close() }
            Button { objectName: "confirmSkillInvocation"; text: "确认生成配置"; highlighted: true; onClicked: { invocationDialog.consumed = true; personalSkills.confirmInvocation(invocationDialog.capturedToken); invocationDialog.close() } }
        }
    }
}
