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
    property string pendingAuthorizationToken: ""
    property string pendingManualRunToken: ""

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
    function openAuthorizationConfirmation(token, enabled, ruleAuthorization) {
        if (!token)
            return
        pendingAuthorizationToken = token
        ruleConfirmDialog.intentToken = token
        ruleConfirmDialog.intentKind = "authorization"
        ruleConfirmDialog.previewSummary = enabled
            ? (root.automationBridge.scheduleMode
                ? (ruleAuthorization
                    ? ("规则：“" + (root.automationBridge.selectedDetail ? root.automationBridge.selectedDetail.name : "未知规则")
                        + "” · v" + root.automationBridge.selectedVersion
                        + "\n本机计划时间：" + root.automationBridge.scheduleLocalDateTime
                        + "\n本机时区：" + root.automationBridge.scheduleTimezone
                        + "\n动作：" + (root.automationBridge.selectedDetail
                            && root.automationBridge.selectedDetail.definition.action.type === "record_event"
                            ? root.automationBridge.selectedDetail.definition.action.title + " · "
                                + root.automationBridge.selectedDetail.definition.action.note
                            : "隔离历史诊断摘要")
                        + "\n授权后，到点将自动执行此本地动作，无需再次点击。仅限本次隔离数据库及程序运行期间。"
                        + (root.automationBridge.scheduleOccurrenceWarning
                            ? "\n" + root.automationBridge.scheduleOccurrenceWarning : ""))
                    : "将仅开启自动化总开关，不会启用任何规则或立即执行。仍需单独选择并授权指定的一次性规则；授权后，到点将自动执行该本地动作。")
                : "将明确启用自动化总开关或当前规则授权。启用总开关不会启用全部规则；启用规则不会自动触发。")
            : "将按 V1 原有授权服务停用总开关或当前规则；排队项可能被跳过。不会启动新任务。"
        ruleConfirmDialog.open()
    }
    function openManualRunPreview() {
        if (!automationLabEnabled || !automationBridge.manualRunEnabled)
            return
        var token = automationBridge.prepareManualRun()
        if (!token)
            return
        pendingManualRunToken = token
        manualRunConfirmDialog.open()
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
                text: root.automationBridge.scheduleMode
                    ? "一次性定时隔离实验：只允许本机单次日期时间和本地记录/隔离历史摘要。需分别授权总开关与规则；授权后到点将自动执行本地动作。仅程序运行期间监听，关闭期间错过的日程不补执行。无通知、文件操作、应用启动、联网或后台常驻。"
                    : root.automationBridge.manualRunEnabled
                        ? "隔离手动执行实验：仅逐次手动触发已授权的本地记录或隔离历史摘要。没有定时器、设备监听器或后台消费者；不启动应用、操作文件、执行工作流或读取正式规则。"
                        : "隔离规则配置已接入。自动化总开关及规则保持关闭；这里只保存受限配置，不调度、不触发、不发送通知、不执行工作流或启动应用。"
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
                                text: root.automationBridge.scheduleMode ? "新建一次性定时规则" : "新建禁用规则"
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
                            delegate: RowLayout {
                                required property var modelData
                                Layout.fillWidth: true
                                Button {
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
                                Button {
                                    objectName: "automationRuleAuthorization_" + modelData.ruleId
                                    visible: root.automationBridge.manualRunEnabled || root.automationBridge.scheduleMode
                                    enabled: !root.automationBridge.unresolved && !root.automationBridge.dirty
                                    text: modelData.enabled ? "停用" : "启用"
                                    onClicked: {
                                        if (root.automationBridge.selectRule(modelData.ruleId)) {
                                            var token = root.automationBridge.prepareRuleToggle(modelData.ruleId, !modelData.enabled)
                                            root.openAuthorizationConfirmation(token, !modelData.enabled, true)
                                        }
                                    }
                                }
                            }
                        }
                        StatusNotice {
                            objectName: "automationGlobalGateStatus"
                            Layout.fillWidth: true
                            warning: true
                            text: "隔离自动化总开关：" + (root.automationBridge.globalEnabled
                                ? (root.automationBridge.scheduleMode
                                    ? "已明确开启；仍须单独授权一次性规则，授权后到点自动执行。"
                                    : root.automationBridge.manualRunEnabled
                                        ? "已明确开启；仅允许逐次手动触发，不会自动调度。"
                                        : "异常开启；配置模式下新写入应被阻断。")
                                : "已关闭")
                        }
                        RowLayout {
                            visible: root.automationBridge.manualRunEnabled || root.automationBridge.scheduleMode
                            Layout.fillWidth: true
                            Button {
                                objectName: "automationEnableGlobalGate"
                                text: root.automationBridge.scheduleMode ? "明确授权自动执行总开关" : "明确开启总开关"
                                enabled: !root.automationBridge.globalEnabled && !root.automationBridge.unresolved
                                onClicked: root.openAuthorizationConfirmation(
                                    root.automationBridge.prepareGlobalToggle(true), true, false)
                            }
                            Button {
                                objectName: "automationDisableGlobalGate"
                                text: "关闭总开关"
                                enabled: root.automationBridge.globalEnabled && !root.automationBridge.unresolved
                                onClicked: root.openAuthorizationConfirmation(
                                    root.automationBridge.prepareGlobalToggle(false), false, false)
                            }
                        }
                        ColumnLayout {
                            objectName: "automationOnceScheduleStatusPanel"
                            visible: root.automationBridge.scheduleMode
                            Layout.fillWidth: true
                            StatusNotice {
                                objectName: "automationOnceScheduleStatus"
                                Layout.fillWidth: true
                                warning: root.automationBridge.scheduleStatusCode !== "completed"
                                text: root.automationBridge.scheduleStatusLabel + " · " + root.automationBridge.scheduleStatus
                            }
                            Label {
                                Layout.fillWidth: true
                                text: "本机时区：" + root.automationBridge.scheduleTimezone
                                    + "\n计划时间：" + (root.automationBridge.scheduleNextLocalTime || root.automationBridge.scheduleLocalDateTime)
                                    + "\n仅当前程序运行期间监听；停机错过不补执行。"
                                color: Theme.Palette.textSecondary
                                wrapMode: Text.Wrap
                            }
                            Button {
                                objectName: "automationScheduleUnknownReview"
                                visible: root.automationBridge.unresolved
                                text: "只读核验定时运行结果"
                                onClicked: root.automationBridge.reviewUnresolved()
                            }
                            Button {
                                objectName: "automationScheduleResumeAfterReview"
                                visible: !root.automationBridge.unresolved
                                    && root.automationBridge.scheduleStatusCode === "waiting_resource"
                                    && !root.automationBridge.scheduleListenerActive
                                text: "恢复已核验的到期运行"
                                onClicked: root.automationBridge.resumeScheduleListener()
                            }
                        }
                        ColumnLayout {
                            visible: root.automationBridge.manualRunEnabled || root.automationBridge.scheduleMode
                                && Boolean(root.automationBridge.selectedRuleId)
                            Layout.fillWidth: true
                            StatusNotice {
                                objectName: "automationManualStatus"
                                Layout.fillWidth: true
                                warning: root.automationBridge.statusCode !== "completed"
                                text: root.automationBridge.manualStatus
                            }
                            Button {
                                objectName: "automationManualTrigger"
                                text: "手动触发 · 查看预览"
                                enabled: root.automationBridge.manualRunEnabled
                                    && root.automationBridge.globalEnabled
                                    && Boolean(root.automationBridge.selectedDetail)
                                    && root.automationBridge.selectedDetail.enabled
                                    && !root.automationBridge.unresolved
                                    && !root.automationBridge.dirty
                                    && !root.automationBridge.hasActiveRun
                                onClicked: root.openManualRunPreview()
                            }
                            Button {
                                objectName: "automationContinueQueuedRun"
                                visible: root.automationBridge.currentRunState === "queued"
                                text: "再次尝试 V1 资源准入"
                                enabled: root.automationBridge.manualRunEnabled
                                    && !root.automationBridge.unresolved
                                onClicked: root.automationBridge.continueQueuedRun()
                            }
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
                            subtitle: root.automationBridge.scheduleMode
                                ? "仅支持本机一次性日程；V1 负责到期识别、去重、准入、锁与本地动作。"
                                : root.automationBridge.manualRunEnabled
                                    ? "仅允许手动触发的本地记录或隔离历史摘要；不开放脚本、通知或外部动作。"
                                    : "手动触发 → 本地记录；没有自由表达式或可执行脚本。"
                            Label {
                                Layout.fillWidth: true
                                text: root.automationBridge.scheduleMode
                                    ? "只允许 schedule/once、本机时间以及本地记录或隔离历史摘要。启用前必须确认：授权后，到点将自动执行本地动作；不会启动外部程序或操作文件。"
                                    : root.automationBridge.manualRunEnabled
                                        ? "诊断摘要只使用隔离库中的本地历史，不是正式设备诊断。运行需分别授权总开关、规则，并在预览后再次手动确认。"
                                        : "定义只保存在临时数据库。单条规则禁用，自动化总开关关闭，不会调度或运行。"
                                color: Theme.Palette.textSecondary
                                wrapMode: Text.Wrap
                            }
                        }
                        TextField {
                            objectName: "automationOnceScheduleDateTime"
                            visible: root.automationBridge.scheduleMode
                            Layout.fillWidth: true
                            placeholderText: "YYYY-MM-DDTHH:MM（本机时间）"
                            text: root.automationBridge.draftScheduleLocalDateTime
                            onTextEdited: root.automationBridge.setDraftScheduleLocalDateTime(text)
                        }
                        Label {
                            visible: root.automationBridge.scheduleMode
                            Layout.fillWidth: true
                            text: "保存只建立禁用配置。总开关和规则分别授权后，本程序才会唤醒；V1 的20秒迟到宽限、错过状态和日程去重保持生效。"
                            color: Theme.Palette.textSecondary
                            wrapMode: Text.Wrap
                        }
                        ComboBox {
                            objectName: "automationLabActionType"
                            visible: root.automationBridge.manualRunEnabled
                            Layout.fillWidth: true
                            model: ["本地记录", "隔离历史摘要"]
                            currentIndex: root.automationBridge.draftActionType === "diagnostic_summary" ? 1 : 0
                            onActivated: root.automationBridge.setDraftActionType(index === 0 ? "record_event" : "diagnostic_summary")
                        }
                        TextField {
                            objectName: "automationLabActionTitle"
                            visible: (root.automationBridge.manualRunEnabled || root.automationBridge.scheduleMode)
                                && root.automationBridge.draftActionType === "record_event"
                            Layout.fillWidth: true
                            placeholderText: "本地活动标题"
                            text: root.automationBridge.draftActionTitle
                            onTextEdited: root.automationBridge.setDraftActionTitle(text)
                        }
                        TextArea {
                            objectName: "automationLabActionContent"
                            visible: (root.automationBridge.manualRunEnabled || root.automationBridge.scheduleMode)
                                && root.automationBridge.draftActionType === "record_event"
                            Layout.fillWidth: true
                            Layout.preferredHeight: 76
                            placeholderText: "仅写入本地隔离活动记录"
                            text: root.automationBridge.draftActionContent
                            wrapMode: TextEdit.Wrap
                            onTextChanged: if (activeFocus) root.automationBridge.setDraftActionContent(text)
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
                    implicitHeight: root.automationLabEnabled ? automationHistoryPanel.implicitHeight : 93
                    visible: root.selectedSection === "activity" || root.selectedSection === "runs"
                    ColumnLayout {
                        id: automationHistoryPanel
                        anchors.fill: parent
                        spacing: 8
                        StatusNotice {
                            objectName: root.automationLabEnabled ? "automationHistorySourceNotice"
                                : (root.selectedSection === "activity" ? "automationActivityUnavailable" : "automationRunsUnavailable")
                            Layout.fillWidth: true
                            warning: true
                            text: !root.automationLabEnabled
                                ? (root.selectedSection === "activity"
                                    ? "活动来源未接入；当前无法读取活动事实，不代表没有活动。"
                                    : "运行历史来源未接入；不能显示模拟运行、失败或完成记录。")
                                : "只读展示 V1 隔离 SQLite 的手动运行、事件与本地活动；查看历史不会再次触发。"
                        }
                        RowLayout {
                            visible: root.automationLabEnabled
                            Layout.fillWidth: true
                            Button {
                                objectName: "automationRefreshHistory"
                                text: "刷新历史"
                                onClicked: root.automationBridge.refreshHistory()
                            }
                            Label {
                                Layout.fillWidth: true
                                text: root.automationBridge.manualStatus
                                color: Theme.Palette.textSecondary
                                wrapMode: Text.Wrap
                            }
                        }
                        Repeater {
                            model: root.automationLabEnabled ? root.automationBridge.runHistory : []
                            delegate: Button {
                                required property var modelData
                                objectName: "automationRunHistoryItem_" + modelData.runId
                                Layout.fillWidth: true
                                text: modelData.ruleName + " · v" + modelData.version + " · "
                                    + modelData.actionType + " · " + modelData.stateLabel
                                onClicked: root.automationBridge.selectRun(modelData.runId)
                            }
                        }
                        ColumnLayout {
                            visible: root.automationLabEnabled && root.selectedSection === "runs"
                                && Boolean(root.automationBridge.runDetails)
                            Layout.fillWidth: true
                            objectName: "automationLocalRunHistory"
                            Label {
                                Layout.fillWidth: true
                                text: root.automationBridge.runDetails
                                    ? "运行 " + root.automationBridge.runDetails.runId
                                        + " · 规则 " + root.automationBridge.runDetails.ruleId
                                        + " · v" + root.automationBridge.runDetails.version
                                        + " · " + root.automationBridge.runDetails.stateLabel
                                    : "选择一条本地运行记录查看详情。"
                                color: Theme.Palette.textPrimary
                                wrapMode: Text.Wrap
                            }
                            Repeater {
                                model: root.automationBridge.runDetails
                                    ? root.automationBridge.runDetails.events : []
                                delegate: Label {
                                    required property var modelData
                                    Layout.fillWidth: true
                                    text: modelData.event_name + " · " + modelData.state
                                    color: Theme.Palette.textSecondary
                                    wrapMode: Text.Wrap
                                }
                            }
                            Label {
                                visible: root.automationBridge.runDetails
                                    && Boolean(root.automationBridge.runDetails.activity)
                                Layout.fillWidth: true
                                text: root.automationBridge.runDetails
                                    && root.automationBridge.runDetails.activity
                                    ? "本地活动：" + root.automationBridge.runDetails.activity.title
                                        + "\n" + root.automationBridge.runDetails.activity.content : ""
                                color: Theme.Palette.textBody
                                wrapMode: Text.Wrap
                            }
                        }
                        Repeater {
                            model: root.automationLabEnabled && root.selectedSection === "activity"
                                ? root.automationBridge.activityHistory : []
                            delegate: Label {
                                required property var modelData
                                objectName: "automationActivityItem_" + modelData.activityId
                                Layout.fillWidth: true
                                text: modelData.title + " · " + modelData.type + "\n" + modelData.content
                                color: Theme.Palette.textBody
                                wrapMode: Text.Wrap
                            }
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
        title: intentKind === "delete" ? "确认删除规则"
            : intentKind === "authorization" ? "确认自动化授权变更" : "确认保存规则配置"
        property string intentToken: ""
        property string intentKind: "save"
        property string previewSummary: ""
        standardButtons: Dialog.NoButton
        contentItem: ColumnLayout {
            spacing: 10
            Label {
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                objectName: "automationRulePreviewSummary"
                text: ruleConfirmDialog.intentKind === "authorization" ? ruleConfirmDialog.previewSummary
                    : ruleConfirmDialog.intentKind === "delete"
                    ? "将软删除规则“" + (root.automationBridge.selectedDetail ? root.automationBridge.selectedDetail.name : "未知规则")
                        + "”（v" + root.automationBridge.selectedVersion + "）。V1 会保留历史记录和审计；不会删除运行记录或执行动作。"
                    : "规则名称：“" + root.automationBridge.draftName + "”\n说明：" + root.automationBridge.draftDescription
                        + "\n定义：" + (root.automationBridge.scheduleMode
                            ? "本机一次性日程 " + root.automationBridge.draftScheduleLocalDateTime + " → " + root.automationBridge.draftActionType
                            : root.automationBridge.manualRunEnabled
                                ? root.automationBridge.draftActionType : "手动触发 → 本地记录（固定）") + "\n版本："
                        + (root.automationBridge.selectedRuleId
                            ? "v" + root.automationBridge.selectedVersion + " → v" + (root.automationBridge.selectedVersion + 1)
                            : "新建 v1")
                        + (root.automationBridge.scheduleMode
                            ? "\n此时只保存禁用规则配置；仍需分别明确授权总开关与规则。授权后，到点将自动执行本地动作。"
                            : root.automationBridge.manualRunEnabled
                                ? "\n仅保存本次隔离规则配置，不会自动触发。"
                                : "\n仅写入本次隔离 SQLite；总开关关闭、规则禁用，不创建运行、计划或通知。")
                        + (root.automationBridge.scheduleMode
                            && root.automationBridge.scheduleOccurrenceWarning
                            ? "\n" + root.automationBridge.scheduleOccurrenceWarning : "")
            }
            RowLayout {
                Layout.fillWidth: true
                Button {
                    objectName: "automationRuleConfirm"
                    text: ruleConfirmDialog.intentKind === "delete" ? "确认删除"
                        : ruleConfirmDialog.intentKind === "authorization" ? "明确确认授权变化" : "确认保存"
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

    Dialog {
        id: manualRunConfirmDialog
        objectName: "automationManualRunConfirmDialog"
        modal: true
        dim: true
        title: "确认手动触发本地规则"
        standardButtons: Dialog.NoButton
        closePolicy: Popup.CloseOnEscape
        width: Math.min(root.width - 40, 560)
        anchors.centerIn: Overlay.overlay
        contentItem: ColumnLayout {
            spacing: 10
            Label {
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                text: root.automationBridge.manualPreview
                    ? "规则：“" + root.automationBridge.manualPreview.ruleName + "” · ID "
                        + root.automationBridge.manualPreview.ruleId + " · v"
                        + root.automationBridge.manualPreview.version
                        + "\n触发：用户手动触发；不会自动调度。\n动作："
                        + JSON.stringify(root.automationBridge.manualPreview.action)
                        + "\n预计仅写入一条隔离 V1 运行事件链和一条本地活动。不会执行应用、文件、工作流或权限消费。"
                    : "预览已失效；没有创建运行。"
                color: Theme.Palette.textBody
            }
            StatusNotice {
                Layout.fillWidth: true
                warning: true
                text: "诊断摘要（如适用）只读取隔离数据库历史，不是正式设备诊断。再次确认将调用 V1 运行链。"
            }
            RowLayout {
                Layout.fillWidth: true
                Button {
                    objectName: "automationConfirmManualRun"
                    text: "再次确认并手动触发"
                    enabled: Boolean(root.pendingManualRunToken)
                        && root.automationBridge.manualRunEnabled
                        && !root.automationBridge.unresolved
                    onClicked: manualRunConfirmDialog.accept()
                }
                Button {
                    objectName: "automationCancelManualRun"
                    text: "取消预览"
                    onClicked: manualRunConfirmDialog.reject()
                }
            }
        }
        onAccepted: {
            root.automationBridge.confirmManualRun(root.pendingManualRunToken)
            root.pendingManualRunToken = ""
        }
        onRejected: {
            if (root.pendingManualRunToken)
                root.automationBridge.cancelManualRun(root.pendingManualRunToken)
            root.pendingManualRunToken = ""
        }
    }
}
