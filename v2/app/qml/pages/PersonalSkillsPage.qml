import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../components/ProductText.js" as ProductText
import "../theme" as Theme

Item {
    Accessible.role: Accessible.Grouping
    Accessible.name: "个人技能"
    id: root
    objectName: "personalSkillsPage"
    readonly property bool productSession: typeof shell !== "undefined" && shell.sessionMode === "product"
    property string selectedToken: personalSkills.selectedToken
    property string invocationInputsToken: ""
    property bool pageReady: false
    property string editingToken: ""
    property bool creating: true
    property var editTargetTokens: []
    property var editWorkspaceTokens: []
    property var editWorkflowSteps: []
    property string editorTypeKey: "workspace"
    property string newWorkflowStepType: "device_status"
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
    function workflowStepsRequireWorkspace(steps) {
        for (let index = 0; index < steps.length; index++)
            if (steps[index] && steps[index].workspace_id !== undefined) return true
        return false
    }
    function makeWorkflowStep(stepType, stepId) {
        const step = { id: stepId, type: stepType }
        if (["workspace_check", "authorized_targets_check", "approval", "workspace_launch"].indexOf(stepType) >= 0)
            step.workspace_id = "$workspace_target"
        if (stepType === "approval") step.prompt = "请核对目标与权限后再决定是否继续。"
        if (stepType === "notification" || stepType === "record_event") {
            step.title = stepType === "notification" ? "本地提醒" : "本地事件"
            step[stepType === "notification" ? "message" : "note"] = "请编辑此本地记录内容。"
        }
        return step
    }
    function addWorkflowStep() {
        if (editWorkflowSteps.length >= 8) return
        let number = 1
        let candidate = "skill_step_" + number
        while (editWorkflowSteps.some(function(item) { return item.id === candidate })) {
            number++
            candidate = "skill_step_" + number
        }
        editWorkflowSteps = editWorkflowSteps.concat([makeWorkflowStep(newWorkflowStepType, candidate)])
    }
    function setWorkflowStepType(index, stepType) {
        if (index < 0 || index >= editWorkflowSteps.length) return
        let copy = editWorkflowSteps.slice()
        copy[index] = makeWorkflowStep(stepType, String(copy[index].id))
        editWorkflowSteps = copy
        if (!workflowStepsRequireWorkspace(copy)) editWorkspaceTokens = []
    }
    function setWorkflowStepField(index, field, value) {
        if (index < 0 || index >= editWorkflowSteps.length) return
        let copy = editWorkflowSteps.slice()
        let step = Object.assign({}, copy[index])
        if (["title", "message", "note", "prompt"].indexOf(field) < 0) return
        step[field] = value
        copy[index] = step
        editWorkflowSteps = copy
    }
    function moveWorkflowStep(index, delta) {
        const target = index + delta
        if (target < 0 || target >= editWorkflowSteps.length) return
        let copy = editWorkflowSteps.slice()
        const item = copy[index]
        copy[index] = copy[target]
        copy[target] = item
        editWorkflowSteps = copy
    }
    function removeWorkflowStep(index) {
        if (editWorkflowSteps.length <= 2) return
        let copy = editWorkflowSteps.slice()
        copy.splice(index, 1)
        editWorkflowSteps = copy
        if (!workflowStepsRequireWorkspace(copy)) editWorkspaceTokens = []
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
        editWorkflowSteps = []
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
        editorTypeKey = draft.templateKey === "custom" ? "custom_workflow" : (draft.templateKey || "workspace")
        templateCombo.currentIndex = editorTypeKey === "workspace" ? 0
            : (editorTypeKey === "device_info" ? 1 : (editorTypeKey === "custom_workflow" ? 3 : 2))
        editName.text = draft.name || ""
        editDescription.text = draft.description || ""
        editTargetTokens = draft.targets || []
        editWorkspaceTokens = draft.workspaceTokens || []
        editWorkflowSteps = draft.workflowSteps || []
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
                  card.requiresWorkspace ? String(workflowWorkspace.currentValue || "") : "")
            : personalSkills.prepareInvocation(card.token,
                  personalSkills.persistentWorkspaceBinding ? "" : outputName.text)
        if (!preview || !preview.token) return
        invocationKind = String(preview.kind || "workspace")
        invocationToken = String(preview.token)
        invocationConsumed = false
        invocationTitle.text = String(preview.name || "")
        invocationVersion.text = preview.kind === "workspace_execution"
            ? "技能卡版本 " + String(preview.version || "") + " → 已保存工作空间版本 " + String(preview.workspaceVersion || "")
            : "技能卡版本 " + String(preview.version || "") + (preview.kind === "workflow"
                ? " → 工作流初始配置（版本 1，停用且未授权）" : " → 新工作空间初始配置（版本 1）")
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
        } else if (editorTypeKey === "custom_workflow") {
            succeeded = creating
                ? personalSkills.createStructuredWorkflowCard(
                      editName.text, editDescription.text, editWorkflowSteps, editWorkspaceTokens)
                : personalSkills.updateStructuredWorkflowCard(
                      editingToken, editName.text, editDescription.text, editWorkflowSteps, editWorkspaceTokens)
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
            ZDButton { objectName: "refreshPersonalSkills"; text: "刷新"; enabled: personalSkills.enabled; onClicked: { personalSkills.refresh(selectedToken); selectedToken = personalSkills.selectedToken } }
            ZDButton { objectName: "newPersonalSkill"; text: "新建技能卡"; highlighted: true; enabled: personalSkills.writable; onClicked: root.beginCreate() }
        }

        StatusNotice {
            objectName: "skillPrivacyNotice"
            Layout.fillWidth: true
            warning: true
            text: personalSkills.enabled
                ? (personalSkills.persistentWorkspaceBinding
                    ? "技能卡配置保存在本地。工作空间、应用身份和授权均按当前记录核对。启用技能卡不会授予执行权限；每次调用仍须重新预览并明确确认。"
                    : "仅在本次临时测试中使用示例目标。示例应用与目录不可运行；预置记录只用于核对权限。技能卡启停不会改变权限。确认调用只生成临时配置，不执行工作流步骤。")
                : "当前模式没有接入个人技能卡；不会读取或创建正式个人技能配置。"
        }

        ScrollView {
            id: skillsSplitScroll
            objectName: "personalSkillsSplitScroll"
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            contentWidth: availableWidth
            contentHeight: skillsSplitContent.height
            ScrollBar.vertical: ZDScrollBar { objectName: "personalSkillsVerticalScrollBar" }

            ColumnLayout {
                id: skillsSplitContent
                width: skillsSplitScroll.availableWidth
                // Keep the content at least as tall as its viewport, but let
                // stacked panels contribute their full natural height.
                height: Math.max(0, root.height - 150, implicitHeight)
                spacing: 10

                MasterDetailLayout {
                    id: skillsSplit
                    breakpoint: 820
                    Layout.fillWidth: true
                    Layout.fillHeight: skillsSplit.sideBySide
                    Layout.preferredHeight: skillsSplit.sideBySide
                        ? Math.max(root.height - 150,
                                   skillCardListPanel.implicitHeight,
                                   skillCardDetailsPanel.implicitHeight)
                        : implicitHeight
                    onSideBySideChanged: skillsSplitScroll.contentItem.contentY = 0

                    SectionCard {
                        id: skillCardListPanel
                        objectName: "skillCardListPanel"
                        Layout.preferredWidth: Math.max(250, Math.min(330, root.width * 0.32))
                        Layout.minimumWidth: skillsSplit.sideBySide ? 250 : 0
                        Layout.maximumWidth: skillsSplit.sideBySide
                            ? Math.max(250, Math.min(330, root.width * 0.32)) : 100000
                        Layout.fillWidth: !skillsSplit.sideBySide
                        Layout.fillHeight: skillsSplit.sideBySide
                        Layout.preferredHeight: skillsSplit.sideBySide ? 0 : implicitHeight
                        title: "技能卡"
                        subtitle: "选择后查看卡片类型、步骤、绑定目标与当前状态。"

                        ZDTextField {
                            objectName: "personalSkillSearch"
                            Layout.fillWidth: true
                            placeholderText: "搜索技能名称或说明"
                            onTextChanged: root.skillSearchText = text
                        }
                        RowLayout {
                            Layout.fillWidth: true
                            ZDComboBox {
                                accessibleLabel: "技能类别筛选"
                                objectName: "personalSkillCategory"
                                Layout.fillWidth: true
                                model: ["全部类型", "工作空间型", "工作流模板"]
                                onCurrentTextChanged: root.skillCategory = currentText
                            }
                            ZDComboBox {
                                accessibleLabel: "技能排序"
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
                            Layout.fillHeight: skillsSplit.sideBySide
                            Layout.preferredHeight: skillsSplit.sideBySide ? 0 : 170
                            clip: true
                            model: root.visibleCards()
                            spacing: 6
                            delegate: ZDButton {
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
                        id: skillCardDetailsPanel
                        objectName: "skillCardDetailsPanel"
                        Layout.preferredWidth: 420
                        Layout.minimumWidth: 0
                        Layout.fillWidth: true
                        Layout.fillHeight: skillsSplit.sideBySide
                        Layout.preferredHeight: skillsSplit.sideBySide ? 0 : 560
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
                                          + (root.selectedCard().available ? "目标可用" : ProductText.statusMessage(root.selectedCard().reason || "目标状态未知"))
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
                                    ZDButton { objectName: "editPersonalSkill"; text: "编辑"; enabled: root.selectedCard() && personalSkills.writable; onClicked: root.beginUpdate() }
                                    ZDButton { objectName: "copyPersonalSkill"; text: "复制"; enabled: root.selectedCard() && personalSkills.writable; onClicked: { personalSkills.copyCard(root.selectedToken); root.selectedToken = personalSkills.selectedToken } }
                                    ZDButton { objectName: "togglePersonalSkill"; text: root.selectedCard() && root.selectedCard().enabled ? "停用" : "启用"; enabled: root.selectedCard() && personalSkills.writable && (root.selectedCard().enabled || root.selectedCard().available); onClicked: { personalSkills.setCardEnabled(root.selectedToken, !root.selectedCard().enabled); root.selectedToken = personalSkills.selectedToken } }
                                }
                                ZDTextField {
                                    id: outputName
                                    objectName: "skillOutputName"
                                    visible: !(personalSkills.persistentWorkspaceBinding && root.selectedCard() && root.selectedCard().typeKey === "workspace")
                                    Layout.fillWidth: true
                                    placeholderText: root.selectedCard() && root.selectedCard().typeKey === "workflow" ? "新工作流配置名称" : "新工作空间名称"
                                    enabled: personalSkills.writable && root.selectedCard() && root.selectedCard().enabled && root.selectedCard().available
                                }
                                ZDComboBox {
                                    accessibleLabel: "工作流工作空间"
                                    id: workflowWorkspace
                                    objectName: "workflowWorkspaceChoice"
                                    visible: root.selectedCard() && root.selectedCard().typeKey === "workflow" && root.selectedCard().requiresWorkspace
                                    enabled: visible && personalSkills.writable && root.selectedCard().enabled && root.selectedCard().available
                                    Layout.fillWidth: true
                                    model: personalSkills.workspaceChoices
                                    textRole: "label"
                                    valueRole: "token"
                                    currentIndex: -1
                                }
                                RowLayout {
                                    Layout.fillWidth: true
                                    ZDButton {
                                        objectName: "previewPersonalSkill"
                                        text: "查看调用预览"
                                        highlighted: true
                                        enabled: personalSkills.writable && root.selectedCard() && root.selectedCard().enabled && root.selectedCard().available
                                            && (personalSkills.persistentWorkspaceBinding && root.selectedCard().typeKey === "workspace"
                                                ? (!personalSkills.workspaceExecutionActive || !["starting", "running", "unknown", "awaiting_authorization"].includes(personalSkills.state))
                                                : outputName.text.trim().length > 0)
                                            && (root.selectedCard().typeKey !== "workflow" || !root.selectedCard().requiresWorkspace || (workflowWorkspace.currentIndex >= 0 && root.workspaceAvailable(String(workflowWorkspace.currentValue || ""))))
                                        onClicked: root.openInvocation()
                                        Keys.onReturnPressed: function(event) { event.accepted = true; root.openInvocation() }
                                        Keys.onEnterPressed: function(event) { event.accepted = true; root.openInvocation() }
                                    }
                                    ZDButton {
                                        objectName: "deletePersonalSkill"
                                        text: "删除"
                                        enabled: root.selectedCard() && personalSkills.writable
                                        onClicked: { root.deleteToken = root.selectedToken; deleteDialog.open() }
                                    }
                                    Item { Layout.fillWidth: true }
                                }
                                StatusNotice { objectName: "skillUnknownNotice"; Layout.fillWidth: true; visible: personalSkills.unresolved; warning: true; text: ProductText.statusMessage(personalSkills.status) }
                                ZDButton { objectName: "verifyUnknownSkillResult"; text: "刷新核对本次结果"; visible: personalSkills.unresolved; highlighted: true; onClicked: personalSkills.verifyUnknown() }
                                StatusNotice { objectName: "personalSkillStatus"; Layout.fillWidth: true; warning: personalSkills.state === "error" || personalSkills.state === "conflict" || personalSkills.state === "unknown" || personalSkills.state === "blocked"; text: ProductText.statusMessage(personalSkills.status) }
                                Label { text: personalSkills.persistentWorkspaceBinding
                                    ? "启用技能卡不授予权限；每次调用都要生成新的预览并明确确认。"
                                    : "启用技能卡不授予权限；生成配置不等于启动工作空间、应用或目录。"
                                    color: Theme.Palette.textSubtle; font.pixelSize: 11; wrapMode: Text.Wrap; Layout.fillWidth: true }
                            }
                        }
                    }
                }
            }
        }
    }

    ZDDialog {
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
            ZDComboBox {
                accessibleLabel: "技能模板类型"
                id: templateCombo
                objectName: "skillTemplateKind"
                Layout.fillWidth: true
                model: ["工作空间型", "设备信息整理", "工作空间审批", "自定义工作流（2–8 步）"]
                enabled: root.creating
                onCurrentIndexChanged: {
                    root.editorTypeKey = templateCombo.currentIndex === 0 ? "workspace"
                        : (templateCombo.currentIndex === 1 ? "device_info"
                           : (templateCombo.currentIndex === 2 ? "workspace_approval" : "custom_workflow"))
                    root.editTargetTokens = []
                    root.editWorkspaceTokens = []
                    if (root.editorTypeKey === "custom_workflow")
                        root.editWorkflowSteps = [root.makeWorkflowStep("device_status", "step_device"),
                                                  root.makeWorkflowStep("diagnostic_summary", "step_summary")]
                }
            }
            ZDTextField { id: editName; objectName: "skillEditorName"; Layout.fillWidth: true; placeholderText: "技能卡名称"; maximumLength: 100 }
            ZDTextArea { id: editDescription; objectName: "skillEditorDescription"; Layout.fillWidth: true; Layout.preferredHeight: 75; placeholderText: "说明（可留空）"; wrapMode: TextEdit.Wrap }
            Label { visible: root.editorTypeKey === "device_info"; text: "固定步骤：读取已有设备状态并生成摘要。当前仅保存步骤配置，不读取设备信息或运行步骤。"; color: Theme.Palette.textMuted; wrapMode: Text.Wrap; Layout.fillWidth: true }
            ZDTextArea { id: editApprovalPrompt; objectName: "skillApprovalPrompt"; visible: root.editorTypeKey === "workspace_approval"; Layout.fillWidth: true; Layout.preferredHeight: 64; placeholderText: "工作空间审批提示语（最多 300 字）"; wrapMode: TextEdit.Wrap }
            Label {
                objectName: "structuredWorkflowEditorNotice"
                visible: root.editorTypeKey === "custom_workflow"
                text: "步骤类型与字段仅限页面提供的选项；本页只保存模板定义。提醒和事件写入本地活动，不发送系统通知。工作空间步骤仅生成配置，仍需独立授权与审批。"
                color: Theme.Palette.textMuted
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
            RowLayout {
                visible: root.editorTypeKey === "custom_workflow"
                Layout.fillWidth: true
                ZDComboBox {
                    accessibleLabel: "添加工作流步骤"
                    id: workflowTemplateStepChoice
                    objectName: "skillWorkflowStepChoice"
                    Layout.fillWidth: true
                    textRole: "label"
                    valueRole: "type"
                    model: [
                        {type:"device_status",label:"设备状态摘要"},
                        {type:"diagnostic_summary",label:"本地诊断摘要"},
                        {type:"execution_summary",label:"执行记录摘要"},
                        {type:"notification",label:"本地提醒记录"},
                        {type:"record_event",label:"本地事件记录"},
                        {type:"workspace_check",label:"检查工作空间"},
                        {type:"authorized_targets_check",label:"检查目标授权"},
                        {type:"approval",label:"人工审批"},
                        {type:"workspace_launch",label:"工作空间启动步骤定义"}
                    ]
                    onActivated: root.newWorkflowStepType = model[index].type
                }
                ZDButton {
                    objectName: "addSkillWorkflowStep"
                    text: "添加步骤"
                    enabled: root.editWorkflowSteps.length < 8
                    onClicked: root.addWorkflowStep()
                }
            }
            Repeater {
                model: root.editorTypeKey === "custom_workflow" ? root.editWorkflowSteps : []
                delegate: ColumnLayout {
                    required property var modelData
                    required property int index
                    objectName: "skillWorkflowTemplateStep_" + index
                    Layout.fillWidth: true
                    RowLayout {
                        Layout.fillWidth: true
                        Label { Layout.fillWidth: true; text: (index + 1) + ". " + modelData.type + " · " + modelData.id; color: Theme.Palette.textBody; wrapMode: Text.Wrap }
                        ZDButton { text: "上移"; enabled: index > 0; onClicked: root.moveWorkflowStep(index, -1) }
                        ZDButton { text: "下移"; enabled: index < root.editWorkflowSteps.length - 1; onClicked: root.moveWorkflowStep(index, 1) }
                        ZDButton { text: "移除"; enabled: root.editWorkflowSteps.length > 2; onClicked: root.removeWorkflowStep(index) }
                    }
                    ZDComboBox {
                        accessibleLabel: "步骤类型"
                        objectName: "skillWorkflowStepType_" + index
                        Layout.fillWidth: true
                        textRole: "label"
                        valueRole: "type"
                        model: workflowTemplateStepChoice.model
                        currentIndex: {
                            for (let option = 0; option < model.length; option++)
                                if (model[option].type === modelData.type) return option
                            return -1
                        }
                        onActivated: root.setWorkflowStepType(index, model[index].type)
                    }
                    ZDTextField {
                        objectName: "skillWorkflowStepTitle_" + index
                        Layout.fillWidth: true
                        visible: modelData.type === "notification" || modelData.type === "record_event"
                        text: modelData.title || ""
                        placeholderText: "记录标题（最多 100 字）"
                        maximumLength: 100
                        onTextEdited: root.setWorkflowStepField(index, "title", text)
                    }
                    ZDTextArea {
                        objectName: "skillWorkflowStepContent_" + index
                        Layout.fillWidth: true
                        Layout.preferredHeight: 60
                        visible: modelData.type === "notification" || modelData.type === "record_event"
                        text: modelData.type === "notification" ? (modelData.message || "") : (modelData.note || "")
                        placeholderText: modelData.type === "notification" ? "本地提醒内容（最多 1000 字）" : "事件内容（最多 1000 字）"
                        wrapMode: TextEdit.Wrap
                        onTextChanged: {
                            if (!activeFocus)
                                return
                            if (text.length > 1000) {
                                text = text.slice(0, 1000)
                                return
                            }
                            root.setWorkflowStepField(
                                index, modelData.type === "notification" ? "message" : "note", text)
                        }
                    }
                    ZDTextArea {
                        objectName: "skillWorkflowStepPrompt_" + index
                        Layout.fillWidth: true
                        Layout.preferredHeight: 60
                        visible: modelData.type === "approval"
                        text: modelData.prompt || ""
                        placeholderText: "审批提示（最多 300 字）"
                        wrapMode: TextEdit.Wrap
                        onTextChanged: {
                            if (!activeFocus)
                                return
                            if (text.length > 300) {
                                text = text.slice(0, 300)
                                return
                            }
                            root.setWorkflowStepField(index, "prompt", text)
                        }
                    }
                }
            }
            Label { text: root.productSession
                ? "选择目标只编辑模板，不会新增或撤销权限。"
                : "目标旁会标明本次实验预置的权限；选择目标只编辑模板，不新增或撤销权限。"
                color: Theme.Palette.textMuted; font.pixelSize: 11; wrapMode: Text.Wrap; Layout.fillWidth: true }
            RowLayout {
                Layout.fillWidth: true
                ZDComboBox {
                    accessibleLabel: "技能目标"
                    id: targetCombo; objectName: "skillTargetChoice"; visible: root.editorTypeKey === "workspace" && !personalSkills.persistentWorkspaceBinding; Layout.fillWidth: true; model: personalSkills.targetChoices; textRole: "displayLabel"; valueRole: "token" }
                ZDButton { objectName: "addSkillTarget"; visible: root.editorTypeKey === "workspace" && !personalSkills.persistentWorkspaceBinding; text: "添加"; enabled: targetCombo.currentIndex >= 0 && root.targetAvailable(String(targetCombo.currentValue || "")) && root.editTargetTokens.indexOf(String(targetCombo.currentValue || "")) < 0; onClicked: root.editTargetTokens = root.editTargetTokens.concat([String(targetCombo.currentValue)]) }
                ZDComboBox {
                    accessibleLabel: "技能工作空间"
                    id: editorWorkspaceChoice; objectName: "skillWorkspaceChoice"; visible: root.editorTypeKey === "workspace_approval" || (root.editorTypeKey === "custom_workflow" && root.workflowStepsRequireWorkspace(root.editWorkflowSteps)); Layout.fillWidth: true; model: personalSkills.workspaceChoices; textRole: "label"; valueRole: "token" }
                ZDButton { objectName: "addSkillWorkspace"; visible: root.editorTypeKey === "workspace_approval" || (root.editorTypeKey === "custom_workflow" && root.workflowStepsRequireWorkspace(root.editWorkflowSteps)); text: "绑定"; enabled: editorWorkspaceChoice.currentIndex >= 0 && root.workspaceAvailable(String(editorWorkspaceChoice.currentValue || "")) && root.editWorkspaceTokens.indexOf(String(editorWorkspaceChoice.currentValue || "")) < 0; onClicked: root.editWorkspaceTokens = root.editWorkspaceTokens.concat([String(editorWorkspaceChoice.currentValue)]) }
            }
            ZDComboBox {
                accessibleLabel: "绑定工作空间"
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
                    ZDButton { objectName: "moveSkillTargetUp"; text: "↑"; enabled: index > 0; onClicked: { let copy = root.editTargetTokens.slice(); const item = copy[index]; copy[index] = copy[index - 1]; copy[index - 1] = item; root.editTargetTokens = copy } }
                    ZDButton { objectName: "moveSkillTargetDown"; text: "↓"; enabled: index < root.editTargetTokens.length - 1; onClicked: { let copy = root.editTargetTokens.slice(); const item = copy[index]; copy[index] = copy[index + 1]; copy[index + 1] = item; root.editTargetTokens = copy } }
                    ZDButton { objectName: "removeSkillTarget"; text: "移除"; onClicked: { let copy = root.editTargetTokens.slice(); copy.splice(index, 1); root.editTargetTokens = copy } }
                }
                Label { anchors.centerIn: parent; visible: root.editorTypeKey === "workspace" && root.editTargetTokens.length === 0; text: "至少添加一个可用目标"; color: Theme.Palette.textMuted }
            }
            ListView {
                id: editWorkspaceList
                objectName: "skillEditorWorkspaceBindings"
                visible: root.editorTypeKey === "workspace_approval" || (root.editorTypeKey === "custom_workflow" && root.workflowStepsRequireWorkspace(root.editWorkflowSteps))
                Layout.fillWidth: true; Layout.preferredHeight: 100; clip: true
                model: root.editWorkspaceTokens
                delegate: RowLayout {
                    required property string modelData
                    required property int index
                    width: editWorkspaceList.width
                    Label { text: (index + 1) + ". " + root.workspaceLabel(modelData); color: Theme.Palette.textBody; wrapMode: Text.Wrap; Layout.fillWidth: true }
                    ZDButton { objectName: "removeSkillWorkspace"; text: "移除"; onClicked: { let copy = root.editWorkspaceTokens.slice(); copy.splice(index, 1); root.editWorkspaceTokens = copy } }
                }
                Label { anchors.centerIn: parent; visible: root.editWorkspaceTokens.length === 0; text: "至少绑定一个可用的隔离工作空间"; color: Theme.Palette.textMuted }
            }
        }
        footer: RowLayout {
            Label { text: ProductText.statusMessage(personalSkills.status); color: Theme.Palette.warningText; wrapMode: Text.Wrap; Layout.fillWidth: true }
            ZDButton { text: "取消"; onClicked: editDialog.close() }
            ZDButton {
                objectName: "savePersonalSkill"
                text: "保存技能卡"
                highlighted: true
                enabled: editName.text.trim().length > 0 && (root.editorTypeKey === "workspace"
                    ? (personalSkills.persistentWorkspaceBinding
                       ? boundWorkspaceChoice.currentIndex >= 0 && root.workspaceAvailable(String(boundWorkspaceChoice.currentValue || ""))
                       : root.editTargetTokens.length > 0 && root.editTargetTokens.length <= 30)
                    : (root.editorTypeKey === "device_info"
                       || (root.editorTypeKey === "workspace_approval" && root.editWorkspaceTokens.length > 0
                           && root.editWorkspaceTokens.length <= 30 && editApprovalPrompt.text.trim().length > 0)
                       || (root.editorTypeKey === "custom_workflow" && root.editWorkflowSteps.length >= 2
                           && root.editWorkflowSteps.length <= 8
                           && (!root.workflowStepsRequireWorkspace(root.editWorkflowSteps)
                                || (root.editWorkspaceTokens.length > 0 && root.editWorkspaceTokens.length <= 30)))))
                onClicked: root.saveCard()
            }
        }
    }

    ZDDialog {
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
            ZDButton { text: "取消"; onClicked: deleteDialog.close() }
            ZDButton { objectName: "confirmDeleteSkill"; text: "确认删除"; highlighted: true; onClicked: { personalSkills.deleteCard(root.deleteToken, true); root.selectedToken = personalSkills.selectedToken; deleteDialog.close() } }
        }
    }

    ZDDialog {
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
            StatusNotice { text: ProductText.statusMessage(invocationNotice.text); warning: true; Layout.fillWidth: true }
            Label {
                text: root.invocationKind === "workspace_execution"
                    ? "确认后才会请求启动工作空间中的应用；每个应用仍会核对独立权限和文件身份。进程创建不等于应用已完全加载。"
                    : (root.invocationKind === "workflow" ? "继续只会生成版本 1 的工作流初始配置；该配置保持停用且未授权，不会执行步骤或创建运行记录。" : "继续只会创建新的隔离工作空间配置；不会启动应用或打开目录。")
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
            ZDButton { objectName: "cancelSkillInvocation"; text: "取消预览"; onClicked: invocationDialog.close() }
            ZDButton { objectName: "confirmSkillInvocation"; text: root.invocationKind === "workspace_execution" ? "确认启动" : "确认生成配置"; highlighted: true; onClicked: { invocationDialog.consumed = true; personalSkills.confirmInvocation(invocationDialog.capturedToken); invocationDialog.close() } }
        }
    }
}
