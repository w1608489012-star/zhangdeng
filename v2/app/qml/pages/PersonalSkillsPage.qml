import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../theme" as Theme

Item {
    id: root
    objectName: "personalSkillsPage"
    property string selectedToken: personalSkills.selectedToken
    property string invocationInputsToken: ""
    property bool pageReady: false
    property string editingToken: ""
    property bool creating: true
    property var editTargetTokens: []
    property var editWorkspaceTokens: []
    property string editorTypeKey: "workspace"
    property string deleteToken: ""
    property string invocationToken: ""
    property bool invocationConsumed: false
    property string invocationKind: "workspace"
    property string skillSearchText: ""
    property string skillCategory: "全部类型"
    property string skillSort: "名称"

    function selectedCard() {
        const rows = personalSkills.cards
        for (let index = 0; index < rows.length; index++)
            if (rows[index].token === selectedToken) return rows[index]
        return null
    }
    function visibleCards() {
        const query = skillSearchText.trim().toLocaleLowerCase()
        let rows = personalSkills.cards.slice()
        rows = rows.filter(function(card) {
            const categoryMatches = skillCategory === "全部类型"
                || (skillCategory === "工作空间型" && card.typeKey === "workspace")
                || (skillCategory === "工作流模板" && card.typeKey === "workflow")
            const searchMatches = !query || String(card.name + " " + card.description + " " + card.kind)
                .toLocaleLowerCase().indexOf(query) >= 0
            return categoryMatches && searchMatches
        })
        rows.sort(function(a, b) {
            if (skillSort === "最近更新") return String(b.updatedAt || "").localeCompare(String(a.updatedAt || ""))
            return String(a.name).localeCompare(String(b.name), "zh-CN")
        })
        return rows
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
    function workspaceAvailable(token) {
        const rows = personalSkills.workspaceChoices
        for (let index = 0; index < rows.length; index++)
            if (rows[index].token === token) return rows[index].available
        return false
    }
    function workspaceLabel(token) {
        const rows = personalSkills.workspaceChoices
        for (let index = 0; index < rows.length; index++)
            if (rows[index].token === token)
                return rows[index].label + (rows[index].available ? "" : " · " + rows[index].reason)
        return "工作空间身份或版本已失效"
    }
    function beginCreate() {
        creating = true
        editingToken = ""
        editorTypeKey = "workspace"
        templateCombo.currentIndex = 0
        editName.text = ""
        editDescription.text = ""
        editApprovalPrompt.text = "请检查启动计划并决定是否继续。"
        editTargetTokens = []
        editWorkspaceTokens = []
        boundWorkspaceChoice.currentIndex = -1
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
        editorTypeKey = draft.templateKey || "workspace"
        templateCombo.currentIndex = editorTypeKey === "workspace" ? 0
            : (editorTypeKey === "device_info" ? 1 : 2)
        editName.text = draft.name || ""
        editDescription.text = draft.description || ""
        editTargetTokens = draft.targets || []
        editWorkspaceTokens = draft.workspaceTokens || []
        boundWorkspaceChoice.currentIndex = -1
        const boundToken = String(draft.workspaceToken || "")
        for (let index = 0; index < personalSkills.workspaceChoices.length; index++) {
            if (personalSkills.workspaceChoices[index].token === boundToken)
                boundWorkspaceChoice.currentIndex = index
        }
        editApprovalPrompt.text = draft.approvalPrompt || ""
        editDialog.open()
        editName.forceActiveFocus()
    }
    function openInvocation() {
        if (invocationDialog.visible)
            return
        const card = selectedCard()
        if (!card) return
        const preview = card.typeKey === "workflow"
            ? personalSkills.prepareWorkflowInvocation(
                  card.token, outputName.text,
                  card.templateKey === "workspace_approval" ? String(workflowWorkspace.currentValue || "") : "")
            : personalSkills.prepareInvocation(card.token,
                  personalSkills.persistentWorkspaceBinding ? "" : outputName.text)
        if (!preview || !preview.token) return
        invocationKind = String(preview.kind || "workspace")
        invocationToken = String(preview.token)
        invocationConsumed = false
        invocationTitle.text = String(preview.name || "")
        invocationVersion.text = preview.kind === "workspace_execution"
            ? "技能卡 v" + String(preview.version || "") + " → 已保存工作空间 v" + String(preview.workspaceVersion || "")
            : "技能卡版本 v" + String(preview.version || "") + (preview.kind === "workflow"
                ? " → 工作流配置 v1（停用、未授权）" : " → 新工作空间初始版本 v1")
        invocationTargets.model = preview.targets || []
        invocationSteps.model = preview.steps || []
        invocationNotice.text = String(preview.notice || "")
        invocationDialog.open()
    }
    function saveCard() {
        let succeeded = false
        if (editorTypeKey === "workspace") {
            if (personalSkills.persistentWorkspaceBinding && creating)
                succeeded = personalSkills.createBoundCard(editName.text, editDescription.text, [], String(boundWorkspaceChoice.currentValue || ""))
            else if (personalSkills.persistentWorkspaceBinding)
                succeeded = personalSkills.updateBoundCard(editingToken, editName.text, editDescription.text, [], String(boundWorkspaceChoice.currentValue || ""))
            else if (creating)
                succeeded = personalSkills.createCard(editName.text, editDescription.text, editTargetTokens)
            else
                succeeded = personalSkills.updateCard(editingToken, editName.text, editDescription.text, editTargetTokens)
        } else if (creating) {
            succeeded = personalSkills.createWorkflowCard(
                editorTypeKey, editName.text, editDescription.text,
                editorTypeKey === "workspace_approval" ? editApprovalPrompt.text : "", editWorkspaceTokens)
        } else {
            succeeded = personalSkills.updateWorkflowCard(
                editingToken, editorTypeKey, editName.text, editDescription.text,
                editorTypeKey === "workspace_approval" ? editApprovalPrompt.text : "", editWorkspaceTokens)
        }
        if (succeeded) {
            editDialog.close()
            selectedToken = personalSkills.selectedToken
        }
    }

    onSelectedTokenChanged: {
        const nextToken = String(selectedToken)
        if (pageReady && invocationInputsToken !== nextToken) {
            outputName.text = ""
            workflowWorkspace.currentIndex = -1
        }
        invocationInputsToken = nextToken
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

    Component.onCompleted: {
        pageReady = true
        invocationInputsToken = selectedToken
        personalSkills.setPageActive(true)
    }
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
                ? (personalSkills.persistentWorkspaceBinding
                    ? "技能卡配置保存在 V2 专属本地目录；工作空间、应用身份和授权来自当前持久化实验数据库。启用技能卡不会授权执行；调用预览后仍须再次明确确认，实际启动由工作空间原有 V1 权限链负责。"
                    : "仅在本次隔离实验中使用合成目标。实验已在临时数据库登记不可运行的合成应用与目录，并预置对应 V1 权限记录；这些记录只用于权限复核。技能卡启停不会改变权限。确认调用只生成隔离配置，不执行工作流步骤。")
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
                subtitle: "选择后查看卡片类型、步骤、绑定目标与当前状态。"

                TextField {
                    objectName: "personalSkillSearch"
                    Layout.fillWidth: true
                    placeholderText: "搜索技能名称或说明"
                    onTextChanged: root.skillSearchText = text
                }
                RowLayout {
                    Layout.fillWidth: true
                    ComboBox {
                        objectName: "personalSkillCategory"
                        Layout.fillWidth: true
                        model: ["全部类型", "工作空间型", "工作流模板"]
                        onCurrentTextChanged: root.skillCategory = currentText
                    }
                    ComboBox {
                        objectName: "personalSkillSort"
                        Layout.fillWidth: true
                        model: ["名称", "最近更新"]
                        onCurrentTextChanged: root.skillSort = currentText
                    }
                }

                ListView {
                    id: cardList
                    objectName: "personalSkillCardList"
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    clip: true
                    model: root.visibleCards()
                    spacing: 6
                    delegate: Button {
                        id: cardDelegate
                        required property var modelData
                        objectName: "skillCardDelegate"
                        property string skillCardName: modelData.name
                        property bool disabledCardText: !modelData.available || !modelData.enabled
                        width: cardList.width
                        height: 72
                        text: modelData.name + "\n" + modelData.kind + " · v" + modelData.version
                              + " · " + (modelData.enabled ? "启用" : "停用")
                              + " · " + (modelData.available ? "目标可用" : "目标不可用")
                        highlighted: modelData.token === root.selectedToken
                        onClicked: {
                            root.selectedToken = String(modelData.token)
                            workflowWorkspace.currentIndex = -1
                            personalSkills.selectCard(root.selectedToken)
                        }
                        background: Rectangle {
                            objectName: "skillCardBackground"
                            property color visibleBorderColor: cardDelegate.activeFocus
                                ? Theme.Palette.focus
                                : (cardDelegate.highlighted ? Theme.Palette.borderAccent : Theme.Palette.borderSoft)
                            property real visibleBorderWidth: cardDelegate.activeFocus ? 2 : 1
                            radius: 9
                            color: cardDelegate.highlighted ? Theme.Palette.surfaceAccent
                                : (cardDelegate.hovered ? Theme.Palette.surfaceHover : Theme.Palette.surfaceSoft)
                            border.color: visibleBorderColor
                            border.width: visibleBorderWidth
                        }
                        contentItem: Label {
                            objectName: "skillCardLabel"
                            property bool disabledCardText: cardDelegate.disabledCardText
                            text: parent.text
                            color: cardDelegate.highlighted ? Theme.Palette.accentText : Theme.Palette.textSecondary
                            font.pixelSize: 12
                            font.italic: cardDelegate.disabledCardText
                            wrapMode: Text.Wrap
                            elide: Text.ElideRight
                            verticalAlignment: Text.AlignVCenter
                            leftPadding: 12
                            rightPadding: 12
                        }
                    }
                    Label {
                        anchors.centerIn: parent
                        visible: personalSkills.enabled && personalSkills.cards.length === 0
                        text: "暂无个人技能卡"
                        color: Theme.Palette.textMuted
                    }
                }
            }

            SectionCard {
                objectName: "skillCardDetailsPanel"
                Layout.fillWidth: true
                Layout.fillHeight: true
                title: "卡片详情"
                subtitle: "卡片保存固定模板与目标引用；工作流步骤仅作定义，不会在本页运行。"

                ScrollView {
                    id: skillDetailsScrollView
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    clip: true
                    contentWidth: availableWidth
                    ColumnLayout {
                        width: skillDetailsScrollView.availableWidth
                        spacing: 9
                        Label { objectName: "skillSelectedName"; text: root.selectedCard() ? root.selectedCard().name : "未选择技能卡"; color: Theme.Palette.textPrimary; font.pixelSize: 17; font.weight: Font.DemiBold; wrapMode: Text.Wrap; Layout.fillWidth: true }
                        Label { objectName: "skillSelectedDescription"; text: root.selectedCard() ? (root.selectedCard().description || "（无说明）") : "新建或选择一张卡片。"; color: Theme.Palette.textMuted; font.pixelSize: 12; wrapMode: Text.Wrap; Layout.fillWidth: true }
                        Label { objectName: "skillWorkspaceBinding"; visible: personalSkills.persistentWorkspaceBinding && root.selectedCard() && root.selectedCard().typeKey === "workspace"; text: root.selectedCard() ? "绑定工作空间：" + (root.selectedCard().binding || "未绑定") : ""; color: root.selectedCard() && !root.selectedCard().available ? Theme.Palette.warningText : Theme.Palette.textSecondary; wrapMode: Text.Wrap; Layout.fillWidth: true }
                        Label {
                            objectName: "skillSelectedStatus"
                            text: root.selectedCard()
                                ? root.selectedCard().kind + " · 版本 v" + root.selectedCard().version + " · "
                                  + (root.selectedCard().enabled ? "技能卡已启用" : "技能卡已停用") + " · "
                                  + (root.selectedCard().available ? "目标可用" : (root.selectedCard().reason || "目标状态未知"))
                                : "工作空间配置与工作流配置只会在明确确认后生成。"
                            color: root.selectedCard() && !root.selectedCard().available ? Theme.Palette.warningText : Theme.Palette.textSecondary
                            font.pixelSize: 12
                            wrapMode: Text.Wrap
                            Layout.fillWidth: true
                        }
                        Label { text: root.selectedCard() && root.selectedCard().typeKey === "workflow" ? "绑定工作空间" : "绑定目标顺序"; color: Theme.Palette.textPrimary; font.pixelSize: 13; font.weight: Font.DemiBold; Layout.topMargin: 8 }
                        Repeater {
                            model: root.selectedCard() ? root.selectedCard().targets : []
                            delegate: Label { required property string modelData; required property int index; text: (index + 1) + ". " + modelData; color: Theme.Palette.textBody; font.pixelSize: 12; wrapMode: Text.Wrap; Layout.fillWidth: true }
                        }
                        Label { visible: root.selectedCard() && root.selectedCard().typeKey === "workflow"; text: "固定工作流步骤（仅保存定义，本页不运行）"; color: Theme.Palette.textPrimary; font.pixelSize: 13; font.weight: Font.DemiBold; Layout.topMargin: 6 }
                        Repeater {
                            model: root.selectedCard() && root.selectedCard().typeKey === "workflow" ? root.selectedCard().steps : []
                            delegate: Label { required property string modelData; required property int index; text: modelData; color: Theme.Palette.textBody; font.pixelSize: 12; wrapMode: Text.Wrap; Layout.fillWidth: true }
                        }
                        RowLayout {
                            Layout.fillWidth: true
                            Button { objectName: "editPersonalSkill"; text: "编辑"; enabled: root.selectedCard() && personalSkills.writable; onClicked: root.beginUpdate() }
                            Button { objectName: "copyPersonalSkill"; text: "复制"; enabled: root.selectedCard() && personalSkills.writable; onClicked: { personalSkills.copyCard(root.selectedToken); root.selectedToken = personalSkills.selectedToken } }
                            Button { objectName: "togglePersonalSkill"; text: root.selectedCard() && root.selectedCard().enabled ? "停用" : "启用"; enabled: root.selectedCard() && personalSkills.writable && (root.selectedCard().enabled || root.selectedCard().available); onClicked: { personalSkills.setCardEnabled(root.selectedToken, !root.selectedCard().enabled); root.selectedToken = personalSkills.selectedToken } }
                        }
                        TextField {
                            id: outputName
                            objectName: "skillOutputName"
                            visible: !(personalSkills.persistentWorkspaceBinding && root.selectedCard() && root.selectedCard().typeKey === "workspace")
                            Layout.fillWidth: true
                            placeholderText: root.selectedCard() && root.selectedCard().typeKey === "workflow" ? "新工作流配置名称" : "新工作空间名称"
                            enabled: personalSkills.writable && root.selectedCard() && root.selectedCard().enabled && root.selectedCard().available
                        }
                        ComboBox {
                            id: workflowWorkspace
                            objectName: "workflowWorkspaceChoice"
                            visible: root.selectedCard() && root.selectedCard().typeKey === "workflow" && root.selectedCard().templateKey === "workspace_approval"
                            enabled: visible && personalSkills.writable && root.selectedCard().enabled && root.selectedCard().available
                            Layout.fillWidth: true
                            model: personalSkills.workspaceChoices
                            textRole: "label"
                            valueRole: "token"
                            currentIndex: -1
                        }
                        RowLayout {
                            Layout.fillWidth: true
                            Button {
                                objectName: "previewPersonalSkill"
                                text: "查看调用预览"
                                highlighted: true
                                enabled: personalSkills.writable && root.selectedCard() && root.selectedCard().enabled && root.selectedCard().available
                                    && (personalSkills.persistentWorkspaceBinding && root.selectedCard().typeKey === "workspace"
                                        ? (!personalSkills.workspaceExecutionActive || !["starting", "running", "unknown", "awaiting_authorization"].includes(personalSkills.state))
                                        : outputName.text.trim().length > 0)
                                    && (root.selectedCard().typeKey !== "workflow" || root.selectedCard().templateKey !== "workspace_approval" || (workflowWorkspace.currentIndex >= 0 && root.workspaceAvailable(String(workflowWorkspace.currentValue || ""))))
                                onClicked: root.openInvocation()
                                Keys.onReturnPressed: function(event) { event.accepted = true; root.openInvocation() }
                                Keys.onEnterPressed: function(event) { event.accepted = true; root.openInvocation() }
                            }
                            Button {
                                objectName: "deletePersonalSkill"
                                text: "删除"
                                enabled: root.selectedCard() && personalSkills.writable
                                onClicked: { root.deleteToken = root.selectedToken; deleteDialog.open() }
                            }
                            Item { Layout.fillWidth: true }
                        }
                        StatusNotice { objectName: "skillUnknownNotice"; Layout.fillWidth: true; visible: personalSkills.unresolved; warning: true; text: personalSkills.status }
                        Button { objectName: "verifyUnknownSkillResult"; text: "只读核验本次生成结果"; visible: personalSkills.unresolved; highlighted: true; onClicked: personalSkills.verifyUnknown() }
                        StatusNotice { objectName: "personalSkillStatus"; Layout.fillWidth: true; warning: personalSkills.state === "error" || personalSkills.state === "conflict" || personalSkills.state === "unknown" || personalSkills.state === "blocked"; text: personalSkills.status }
                        Label { text: personalSkills.persistentWorkspaceBinding
                            ? "启用技能卡不授予权限；每次调用都要生成新的 V1 预览并明确确认。"
                            : "启用技能卡不授予权限；生成配置不等于启动工作空间、应用或目录。"
                            color: Theme.Palette.textSubtle; font.pixelSize: 11; wrapMode: Text.Wrap; Layout.fillWidth: true }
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
        title: root.creating ? "新建个人技能卡" : "编辑个人技能卡"
        standardButtons: Dialog.NoButton
        closePolicy: Popup.CloseOnEscape
        width: Math.min(root.width - 32, 650)
        height: Math.min(root.height - 32, 600)
        anchors.centerIn: Overlay.overlay
        contentItem: ColumnLayout {
            spacing: 9
            ComboBox {
                id: templateCombo
                objectName: "skillTemplateKind"
                Layout.fillWidth: true
                model: ["工作空间型", "设备信息整理", "工作空间审批"]
                enabled: root.creating
                onCurrentIndexChanged: {
                    root.editorTypeKey = templateCombo.currentIndex === 0 ? "workspace" : (templateCombo.currentIndex === 1 ? "device_info" : "workspace_approval")
                    root.editTargetTokens = []
                    root.editWorkspaceTokens = []
                }
            }
            TextField { id: editName; objectName: "skillEditorName"; Layout.fillWidth: true; placeholderText: "技能卡名称"; maximumLength: 100 }
            TextArea { id: editDescription; objectName: "skillEditorDescription"; Layout.fillWidth: true; Layout.preferredHeight: 75; placeholderText: "说明（可留空）"; wrapMode: TextEdit.Wrap }
            Label { visible: root.editorTypeKey === "device_info"; text: "固定步骤：读取已有设备状态 → 诊断摘要。本批只保存步骤定义，不读取设备信息或运行步骤。"; color: Theme.Palette.textMuted; wrapMode: Text.Wrap; Layout.fillWidth: true }
            TextArea { id: editApprovalPrompt; objectName: "skillApprovalPrompt"; visible: root.editorTypeKey === "workspace_approval"; Layout.fillWidth: true; Layout.preferredHeight: 64; placeholderText: "工作空间审批提示语（最多 300 字）"; wrapMode: TextEdit.Wrap }
            Label { text: "目标旁会标明本实验预置的 V1 权限；选择目标只编辑模板，不新增或撤销权限。"; color: Theme.Palette.textMuted; font.pixelSize: 11; wrapMode: Text.Wrap; Layout.fillWidth: true }
            RowLayout {
                Layout.fillWidth: true
                ComboBox { id: targetCombo; objectName: "skillTargetChoice"; visible: root.editorTypeKey === "workspace" && !personalSkills.persistentWorkspaceBinding; Layout.fillWidth: true; model: personalSkills.targetChoices; textRole: "displayLabel"; valueRole: "token" }
                Button { objectName: "addSkillTarget"; visible: root.editorTypeKey === "workspace" && !personalSkills.persistentWorkspaceBinding; text: "添加"; enabled: targetCombo.currentIndex >= 0 && root.targetAvailable(String(targetCombo.currentValue || "")) && root.editTargetTokens.indexOf(String(targetCombo.currentValue || "")) < 0; onClicked: root.editTargetTokens = root.editTargetTokens.concat([String(targetCombo.currentValue)]) }
                ComboBox { id: editorWorkspaceChoice; objectName: "skillWorkspaceChoice"; visible: root.editorTypeKey === "workspace_approval"; Layout.fillWidth: true; model: personalSkills.workspaceChoices; textRole: "label"; valueRole: "token" }
                Button { objectName: "addSkillWorkspace"; visible: root.editorTypeKey === "workspace_approval"; text: "绑定"; enabled: editorWorkspaceChoice.currentIndex >= 0 && root.workspaceAvailable(String(editorWorkspaceChoice.currentValue || "")) && root.editWorkspaceTokens.indexOf(String(editorWorkspaceChoice.currentValue || "")) < 0; onClicked: root.editWorkspaceTokens = root.editWorkspaceTokens.concat([String(editorWorkspaceChoice.currentValue)]) }
            }
            ComboBox {
                id: boundWorkspaceChoice
                objectName: "personalSkillWorkspaceBindingChoice"
                visible: personalSkills.persistentWorkspaceBinding && root.editorTypeKey === "workspace"
                Layout.fillWidth: true
                model: personalSkills.workspaceChoices
                textRole: "label"
                valueRole: "token"
                currentIndex: -1
            }
            ListView {
                id: editTargetList
                objectName: "skillEditorTargetOrder"
                visible: root.editorTypeKey === "workspace" && !personalSkills.persistentWorkspaceBinding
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
                Label { anchors.centerIn: parent; visible: root.editorTypeKey === "workspace" && root.editTargetTokens.length === 0; text: "至少添加一个可用目标"; color: Theme.Palette.textMuted }
            }
            ListView {
                id: editWorkspaceList
                objectName: "skillEditorWorkspaceBindings"
                visible: root.editorTypeKey === "workspace_approval"
                Layout.fillWidth: true; Layout.preferredHeight: 100; clip: true
                model: root.editWorkspaceTokens
                delegate: RowLayout {
                    required property string modelData
                    required property int index
                    width: editWorkspaceList.width
                    Label { text: (index + 1) + ". " + root.workspaceLabel(modelData); color: Theme.Palette.textBody; wrapMode: Text.Wrap; Layout.fillWidth: true }
                    Button { objectName: "removeSkillWorkspace"; text: "移除"; onClicked: { let copy = root.editWorkspaceTokens.slice(); copy.splice(index, 1); root.editWorkspaceTokens = copy } }
                }
                Label { anchors.centerIn: parent; visible: root.editWorkspaceTokens.length === 0; text: "至少绑定一个可用的隔离工作空间"; color: Theme.Palette.textMuted }
            }
        }
        footer: RowLayout {
            Label { text: personalSkills.status; color: Theme.Palette.warningText; wrapMode: Text.Wrap; Layout.fillWidth: true }
            Button { text: "取消"; onClicked: editDialog.close() }
            Button { objectName: "savePersonalSkill"; text: "保存技能卡"; highlighted: true; enabled: editName.text.trim().length > 0 && (root.editorTypeKey === "workspace" ? (personalSkills.persistentWorkspaceBinding ? boundWorkspaceChoice.currentIndex >= 0 && root.workspaceAvailable(String(boundWorkspaceChoice.currentValue || "")) : root.editTargetTokens.length > 0 && root.editTargetTokens.length <= 30) : (root.editorTypeKey === "device_info" || (root.editorTypeKey === "workspace_approval" && root.editWorkspaceTokens.length > 0 && root.editWorkspaceTokens.length <= 30 && editApprovalPrompt.text.trim().length > 0))); onClicked: root.saveCard() }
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
        contentItem: Label { text: "只删除选中的技能卡。已经生成的工作空间或工作流配置及其历史记录会保留。"; color: Theme.Palette.textBody; wrapMode: Text.Wrap }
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
        title: root.invocationKind === "workspace_execution" ? "确认启动已保存工作空间"
            : (root.invocationKind === "workflow" ? "确认生成工作流配置" : "确认生成工作空间配置")
        standardButtons: Dialog.NoButton
        closePolicy: Popup.CloseOnEscape
        width: Math.min(root.width - 32, 520)
        anchors.centerIn: Overlay.overlay
        onClosed: {
            if (capturedToken.length && !consumed)
                personalSkills.cancelPreview(capturedToken)
            capturedToken = ""
            consumed = false
            workflowWorkspace.currentIndex = -1
        }
        onOpened: { capturedToken = root.invocationToken; consumed = false }
        contentItem: ColumnLayout {
            spacing: 8
            Label { text: invocationTitle.text; color: Theme.Palette.textPrimary; font.pixelSize: 16; font.weight: Font.DemiBold; wrapMode: Text.Wrap; Layout.fillWidth: true }
            Label { text: invocationVersion.text; color: Theme.Palette.textMuted; font.pixelSize: 11 }
            Repeater { id: invocationTargets; delegate: Label { required property string modelData; text: "• " + modelData; color: Theme.Palette.textBody; wrapMode: Text.Wrap; Layout.fillWidth: true } }
            Repeater { id: invocationSteps; delegate: Label { required property string modelData; text: "步骤：" + modelData; color: Theme.Palette.textBody; wrapMode: Text.Wrap; Layout.fillWidth: true } }
            StatusNotice { text: invocationNotice.text; warning: true; Layout.fillWidth: true }
            Label {
                text: root.invocationKind === "workspace_execution"
                    ? "确认后才会调用 V1 工作空间执行链；每个应用仍会复核独立权限和文件身份。应用进程创建不等于应用已完全加载。"
                    : (root.invocationKind === "workflow" ? "继续只会生成 version=1、停用且未经授权的隔离工作流配置；不会执行步骤或创建运行记录。" : "继续只会创建新的隔离工作空间配置；不会启动应用或打开目录。")
                color: Theme.Palette.textMuted
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
        }
        footer: RowLayout {
            Label { id: invocationVersion; visible: false }
            Label { id: invocationNotice; visible: false }
            Label { id: invocationTitle; visible: false }
            Item { Layout.fillWidth: true }
            Button { objectName: "cancelSkillInvocation"; text: "取消预览"; onClicked: invocationDialog.close() }
            Button { objectName: "confirmSkillInvocation"; text: root.invocationKind === "workspace_execution" ? "确认启动" : "确认生成配置"; highlighted: true; onClicked: { invocationDialog.consumed = true; personalSkills.confirmInvocation(invocationDialog.capturedToken); invocationDialog.close() } }
        }
    }
}
