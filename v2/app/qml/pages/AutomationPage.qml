import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../components/ProductText.js" as ProductText
import "../theme" as Theme

Item {
    Accessible.role: Accessible.Grouping
    Accessible.name: "自动化"
    id: root
    objectName: "automationCenterPage"
    signal navigate(string route)
    readonly property bool productSession: typeof shell !== "undefined" && shell !== null && shell.sessionMode === "product"
    readonly property bool automationBridgeConnected:
        typeof automationRules !== "undefined" && automationRules !== null
    property var automationBridge: root.automationBridgeConnected ? automationRules : ({
        enabled: false, status: "自动化服务未连接；没有读取或运行规则。", statusCode: "unavailable",
        manualStatus: "手动运行服务未连接。", items: [], activityHistory: [], runHistory: [],
        selectedRuleId: "", selectedVersion: 0, selectedDetail: null, runDetails: null,
        manualPreview: null, globalEnabled: false, manualRunEnabled: false,
        scheduleMode: false, scheduleListenerActive: false, deviceEventEnabled: false,
        workflowLinkEnabled: false, unresolved: false, dirty: false, hasActiveRun: false,
        currentRunState: "unavailable", draftName: "", draftDescription: "",
        draftTriggerType: "manual", draftScheduleKind: "once", draftScheduleLocalDateTime: "",
        draftScheduleLocalTime: "", draftScheduleWeekdays: [], scheduleLocalDateTime: "",
        scheduleNextLocalTime: "", scheduleOccurrenceWarning: "", scheduleStatus: "服务未接入。",
        scheduleStatusCode: "unavailable", scheduleStatusLabel: "未接入",
        scheduleTimezone: "", draftActionType: "record_event", draftActionTitle: "",
        draftActionContent: "", draftDeviceEvent: "", draftWorkspaceId: "", draftWorkflowId: "",
        workspaceOptions: [], workflowOptions: [],
        beginNewRule: function() { return false }, cancelDraft: function() { return false },
        cancelIntent: function() { return false }, cancelManualRun: function() { return false },
        confirmIntent: function() { return false }, confirmManualRun: function() { return false },
        continueQueuedRun: function() { return false }, declineWorkspaceConfirmation: function() { return false },
        prepareGlobalToggle: function() { return "" }, prepareRuleToggle: function() { return "" },
        refreshHistory: function() { return false }, refreshRules: function() { return false },
        resumeScheduleListener: function() { return false }, reviewUnresolved: function() { return false },
        searchRules: function() { return false }, selectRule: function() { return false },
        selectRun: function() { return false }, setDraftActionContent: function() { return false },
        setDraftActionTitle: function() { return false }, setDraftActionType: function() { return false },
        setDraftDescription: function() { return false }, setDraftDeviceEvent: function() { return false },
        setDraftName: function() { return false }, setDraftScheduleKind: function() { return false },
        setDraftScheduleLocalDateTime: function() { return false },
        setDraftScheduleLocalTime: function() { return false },
        setDraftScheduleWeekdays: function() { return false }, setDraftTriggerType: function() { return false },
        setDraftWorkflowTarget: function() { return false }, setDraftWorkspaceTarget: function() { return false }
    })
    property bool automationLabEnabled: automationBridgeConnected && automationBridge.enabled
    property string selectedSection: "rules"
    property string ruleName: ""
    property string ruleTrigger: "手动条件草稿"
    property string ruleCondition: ""
    property string ruleSearch: ""
    property string ruleCategory: "all"
    property string draftStatus: "规则服务未连接；当前内容仅为本地草稿。"
    property string pendingAuthorizationToken: ""
    property string pendingManualRunToken: ""

    function actionTypeLabel(action) {
        const type = typeof action === "object" && action !== null ? String(action.type || "") : String(action || "")
        const labels = {
            record_event: "记录本地活动",
            diagnostic_summary: root.productSession ? "生成本地诊断摘要" : "生成隔离诊断摘要",
            notification: "显示应用内提醒",
            workspace_confirmation: "创建待确认的工作空间计划",
            start_workflow: "请求运行已授权工作流"
        }
        return labels[type] || "动作待核对"
    }

    function eventTypeLabel(value) {
        const labels = {
            approval_requested: "请求审批", approval_granted: "已批准",
            approval_denied: "已拒绝", run_started: "开始运行",
            run_completed: "运行完成", run_failed: "运行失败",
            run_cancelled: "已取消", step_started: "步骤开始",
            step_completed: "步骤完成", step_failed: "步骤失败",
            step_skipped: "步骤跳过", unresolved: "结果待核对"
        }
        return labels[String(value || "")] || "活动记录"
    }

    function automationStatusText(value) {
        const text = String(value || "")
        if (root.productSession
                && text === "隔离规则服务已接入；所有规则保持禁用，自动化总开关保持关闭。")
            return "自动化规则服务已连接；所有规则保持停用，自动化总开关保持关闭。"
        return ProductText.statusMessage(text).replace(/只读复核/g, "刷新核对")
    }

    function actionPreviewText(action) {
        if (!action || typeof action !== "object")
            return actionTypeLabel(action)
        const parts = [actionTypeLabel(action)]
        if (action.title) parts.push(String(action.title))
        if (action.note) parts.push(String(action.note))
        if (action.message) parts.push(String(action.message))
        return parts.join(" · ")
    }

    function authorizationActionText(detail) {
        const action = detail && detail.definition ? detail.definition.action : null
        if (!action)
            return "动作待核对"
        if (action.type === "workspace_confirmation")
            return "仅创建待确认工作空间计划 · " + String(action.workspace_id || "")
        if (action.type === "start_workflow")
            return "请求已授权工作流 · " + String(action.workflow_id || "")
        return root.actionPreviewText(action)
    }

    function selectSection(value) {
        if (["rules", "editor", "activity", "runs", "plan"].indexOf(value) < 0)
            return false
        // The old plan tab is a route into the existing, read-only run records.
        // It does not create a plan, authorize a request, or start a workspace.
        if (value === "plan")
            value = "runs"
        selectedSection = value
        return true
    }
    function scheduleDraftSummary() {
        if (!automationBridge || automationBridge.draftTriggerType !== "schedule")
            return "手动触发"
        if (automationBridge.draftScheduleKind === "once")
            return "一次性 · " + automationBridge.draftScheduleLocalDateTime + "（本机时间）"
        if (automationBridge.draftScheduleKind === "daily")
            return "每日 · " + automationBridge.draftScheduleLocalTime + "（本机时间）"
        return "每周 · " + scheduleWeekdaySummary() + " · "
            + automationBridge.draftScheduleLocalTime + "（本机时间）"
    }
    function selectedWeekdayNumbers() {
        const raw = automationBridge ? automationBridge.draftScheduleWeekdays : ""
        const parts = Array.isArray(raw) ? raw : String(raw || "").split(",")
        const selected = []
        for (let i = 0; i < parts.length; ++i) {
            const token = String(parts[i]).trim()
            if (!token.length)
                continue
            const value = Number(token)
            if (Number.isInteger(value) && value >= 0 && value <= 6 && selected.indexOf(value) < 0)
                selected.push(value)
        }
        return selected.sort(function(a, b) { return a - b })
    }
    function isWeekdaySelected(day) {
        return selectedWeekdayNumbers().indexOf(Number(day)) >= 0
    }
    function scheduleWeekdaySummary() {
        const labels = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
        const selected = selectedWeekdayNumbers()
        if (!selected.length)
            return "未选择星期"
        return selected.map(function(day) { return labels[day] }).join("、")
    }
    function setWeekdaySelected(day, checked) {
        let selected = selectedWeekdayNumbers()
        const target = Number(day)
        if (checked && selected.indexOf(target) < 0)
            selected.push(target)
        if (!checked)
            selected = selected.filter(function(value) { return value !== target })
        if (!selected.length)
            return false
        selected.sort(function(a, b) { return a - b })
        return automationBridge.setDraftScheduleWeekdays(selected.join(","))
    }
    function ruleMatches(item) {
        var categories = { manual: "手动", once: "一次性", daily: "每日", weekly: "每周",
            device_event: "设备事件" }
        if (root.ruleCategory !== "all" && item.category !== categories[root.ruleCategory])
            return false
        var needle = root.ruleSearch.trim().toLocaleLowerCase()
        return !needle || String(item.name).toLocaleLowerCase().indexOf(needle) >= 0
            || String(item.description).toLocaleLowerCase().indexOf(needle) >= 0
            || String(item.category).toLocaleLowerCase().indexOf(needle) >= 0
    }
    function copyRule(ruleId) {
        if (!automationLabEnabled || automationBridge.unresolved || automationBridge.dirty)
            return false
        if (!automationBridge.copyRule(ruleId))
            return false
        root.selectSection("editor")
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
        var detail = root.automationBridge.selectedDetail
        if (!enabled) {
            ruleConfirmDialog.previewSummary = "将停用自动化总开关或当前规则；尚未开始的排队项可能被跳过。不会启动新任务。"
        } else if (!root.automationBridge.scheduleMode) {
            ruleConfirmDialog.previewSummary = "将明确启用自动化总开关或当前规则授权。启用总开关不会启用全部规则；手动运行仍须逐次预览和确认。"
        } else if (!ruleAuthorization) {
            ruleConfirmDialog.previewSummary = "将仅开启自动化总开关，不会启用任何规则或立即执行。每条规则仍须单独授权。"
        } else if (detail && detail.definition.trigger.type === "schedule") {
            ruleConfirmDialog.previewSummary = "规则：“" + detail.name + "” · v" + detail.version
                + "\n触发条件：" + root.scheduleDraftSummary()
                + "\n本机时区：" + root.automationBridge.scheduleTimezone
                + "\n动作：" + root.authorizationActionText(detail)
                + "\n授权后，规则会在本程序运行期间到点自动执行，无需再次点击。"
                + (root.automationBridge.scheduleOccurrenceWarning
                    ? "\n" + root.automationBridge.scheduleOccurrenceWarning : "")
        } else if (detail && detail.definition.trigger.type === "device_event") {
            ruleConfirmDialog.previewSummary = "规则：“" + detail.name + "” · v" + detail.version
                + "\n触发条件：设备状态变化"
                + "\n动作：" + root.actionPreviewText(detail.definition.action)
                + "\n设备监测必须由用户显式开启；本规则不创建后台监听器。"
        } else {
            ruleConfirmDialog.previewSummary = "规则：“" + (detail ? detail.name : "未知规则")
                + "”当前为手动触发；不会由本机定时器自动执行。"
        }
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
                Layout.leftMargin: Theme.Metrics.pageInset(root.width)
                Layout.rightMargin: Theme.Metrics.pageInset(root.width)
                Layout.topMargin: Theme.Metrics.pageInset(root.width)
                Label {
                    Layout.fillWidth: true
                    text: "自动化规则"
                    color: Theme.Palette.textPrimary
                    font.pixelSize: 24
                    font.weight: Font.DemiBold
                }
                ZDButton { objectName: "automationBackToFeatures"; text: "全部功能"; onClicked: root.navigate("all") }
            }
            StatusNotice {
                objectName: "automationServiceNotice"
                visible: !root.automationLabEnabled
                Layout.fillWidth: true
                Layout.leftMargin: Theme.Metrics.pageInset(root.width)
                Layout.rightMargin: Theme.Metrics.pageInset(root.width)
                warning: true
                text: "自动化规则服务未接入。此页不保存规则、不申请权限、不启停或触发执行；当前规则仅作为可校验、可取消的页面草稿。"
            }
            StatusNotice {
                objectName: "automationLabNotice"
                visible: root.automationLabEnabled
                Layout.fillWidth: true
                Layout.leftMargin: Theme.Metrics.pageInset(root.width)
                Layout.rightMargin: Theme.Metrics.pageInset(root.width)
                warning: true
                text: root.automationBridge.scheduleMode
                    ? (root.productSession
                        ? "自动化规则保存在本地。总开关与每条规则分别授权；启用后仅在掌灯运行期间按设定时间触发，不会补执行错过的时段，也不会后台常驻。动作仍受各自权限与确认要求约束。"
                        : "临时测试模式：支持一次性、每日和每周规则及本地活动记录。总开关与每条规则分别授权；仅掌灯运行期间检查，不会补执行错过的时段，也不会联网或后台常驻。")
                    : root.automationBridge.manualRunEnabled
                        ? (root.productSession
                            ? "手动触发仍需逐次预览与确认。应用、文件、工作流及权限操作各自遵循独立授权，不会由此开放其他执行能力。"
                            : "隔离手动执行实验：仅逐次手动触发已授权的本地活动记录或历史摘要。不会启动应用、操作文件或执行工作流。")
                        : (root.productSession
                            ? "当前仅开放受限规则配置。保存不会授予运行权限或触发操作；自动执行与手动运行仍分别受授权和确认条件约束。"
                            : "本次隔离实验仅开放受限规则配置。保存不会授予运行权限或触发操作；不会启动应用、操作文件或执行工作流。")
            }
            SectionCard {
                objectName: "automationSectionsCard"
                Layout.fillWidth: true
                Layout.leftMargin: Theme.Metrics.pageInset(root.width)
                Layout.rightMargin: Theme.Metrics.pageInset(root.width)
                flat: true
                Flow {
                    Layout.fillWidth: true
                    spacing: 7
                    ButtonGroup {
                        id: automationSectionGroup
                        exclusive: true
                    }
                    Repeater {
                        model: [
                            { id: "rules", label: "规则中心" }, { id: "editor", label: "规则编辑" },
                            { id: "activity", label: "活动" }, { id: "runs", label: "运行历史" },
                            { id: "plan", label: "触发计划预览" }
                        ]
                        delegate: ZDButton {
                            required property var modelData
                            objectName: "automationTab_" + modelData.id
                            text: modelData.label
                            checkable: true
                            ButtonGroup.group: automationSectionGroup
                            checked: root.selectedSection === modelData.id
                            highlighted: root.selectedSection === modelData.id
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
                            ZDButton {
                                objectName: "automationRefreshRules"
                                text: "刷新规则"
                                onClicked: root.automationBridge.refreshRules()
                            }
                            ZDButton {
                                objectName: "automationStartNewRule"
                                text: root.automationBridge.scheduleMode ? "新建规则" : "新建禁用规则"
                                enabled: !root.automationBridge.unresolved
                                onClicked: {
                                    if (root.automationBridge.beginNewRule())
                                        root.selectSection("editor")
                                }
                            }
                        }
                        RowLayout {
                            Layout.fillWidth: true
                            ZDTextField {
                                objectName: "automationRuleSearch"
                                Layout.fillWidth: true
                                placeholderText: "搜索规则名称或说明"
                                text: root.ruleSearch
                                onTextEdited: root.ruleSearch = text
                            }
                            ZDComboBox {
                                accessibleLabel: "规则类型筛选"
                                objectName: "automationRuleCategory"
                                model: ["全部", "手动", "一次性", "每日", "每周", "设备事件"]
                                currentIndex: ["all", "manual", "once", "daily", "weekly", "device_event"].indexOf(root.ruleCategory)
                                onActivated: root.ruleCategory = ["all", "manual", "once", "daily", "weekly", "device_event"][index]
                            }
                        }
                        Label {
                            Layout.fillWidth: true
                            text: root.automationBridge.searchRules(root.ruleSearch, root.ruleCategory).length
                                ? "自动化规则（显示 " + root.automationBridge.searchRules(root.ruleSearch, root.ruleCategory).length
                                  + " / " + root.automationBridge.items.length + "）"
                                : root.automationBridge.items.length
                                    ? "没有符合当前搜索和分类的规则。"
                                    : "当前列表未显示规则；请先刷新并核对状态。"
                            color: Theme.Palette.textPrimary
                            wrapMode: Text.Wrap
                        }
                        Repeater {
                            objectName: "automationRulesRepeater"
                            model: root.automationBridge.items
                            delegate: RowLayout {
                                required property var modelData
                                Layout.fillWidth: true
                                visible: root.ruleMatches(modelData)
                                ZDButton {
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
                                ZDButton {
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
                                ZDButton {
                                    objectName: "automationCopyRule"
                                    text: "复制"
                                    enabled: !root.automationBridge.unresolved && !root.automationBridge.dirty
                                    onClicked: root.copyRule(modelData.ruleId)
                                }
                            }
                        }
                        StatusNotice {
                            objectName: "automationGlobalGateStatus"
                            Layout.fillWidth: true
                            warning: true
                            text: (root.productSession ? "自动化总开关：" : "临时测试自动化总开关：") + (root.automationBridge.globalEnabled
                                ? (root.automationBridge.scheduleMode
                                    ? "已明确开启；仍须单独授权每条定时规则，授权后到点自动执行。"
                                    : root.automationBridge.manualRunEnabled
                                        ? "已明确开启；仅允许逐次手动触发，不会自动调度。"
                                        : "异常开启；配置模式下新写入应被阻断。")
                                : "已关闭")
                        }
                        RowLayout {
                            visible: root.automationBridge.manualRunEnabled || root.automationBridge.scheduleMode
                            Layout.fillWidth: true
                            ZDButton {
                                objectName: "automationEnableGlobalGate"
                                text: root.automationBridge.scheduleMode ? "明确授权自动执行总开关" : "明确开启总开关"
                                enabled: !root.automationBridge.globalEnabled && !root.automationBridge.unresolved
                                onClicked: root.openAuthorizationConfirmation(
                                    root.automationBridge.prepareGlobalToggle(true), true, false)
                            }
                            ZDButton {
                                objectName: "automationDisableGlobalGate"
                                text: "关闭总开关"
                                enabled: root.automationBridge.globalEnabled && !root.automationBridge.unresolved
                                onClicked: root.openAuthorizationConfirmation(
                                    root.automationBridge.prepareGlobalToggle(false), false, false)
                            }
                        }
                        ColumnLayout {
                            objectName: "automationOnceScheduleStatusPanel"
                            Accessible.role: Accessible.Grouping
                            Accessible.name: "单次计划状态"
                            visible: root.automationBridge.scheduleMode
                            Layout.fillWidth: true
                            StatusNotice {
                                objectName: "automationOnceScheduleStatus"
                                Layout.fillWidth: true
                                warning: root.automationBridge.scheduleStatusCode !== "completed"
                                text: root.automationBridge.scheduleStatusLabel + " · " + ProductText.statusMessage(root.automationBridge.scheduleStatus)
                            }
                            Label {
                                Layout.fillWidth: true
                                text: "本机时区：" + root.automationBridge.scheduleTimezone
                                    + "\n计划时间：" + (root.automationBridge.scheduleNextLocalTime || root.automationBridge.scheduleLocalDateTime)
                                    + "\n仅当前程序运行期间检查；停机期间没有后台调度，错过后不补执行。"
                                color: Theme.Palette.textSecondary
                                wrapMode: Text.Wrap
                            }
                            ZDButton {
                                objectName: "automationScheduleUnknownReview"
                                visible: root.automationBridge.unresolved
                                text: "刷新核对定时运行结果"
                                onClicked: root.automationBridge.reviewUnresolved()
                            }
                            ZDButton {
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
                                visible: String(root.automationBridge.manualStatus || "").trim().length > 0
                                Layout.fillWidth: true
                                warning: root.automationBridge.statusCode !== "completed"
                                text: ProductText.statusMessage(root.automationBridge.manualStatus)
                            }
                            ZDButton {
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
                            ZDButton {
                                objectName: "automationContinueQueuedRun"
                                visible: root.automationBridge.currentRunState === "queued"
                                text: "再次检查资源状态"
                                enabled: root.automationBridge.manualRunEnabled
                                    && !root.automationBridge.unresolved
                                onClicked: root.automationBridge.continueQueuedRun()
                            }
                        }
                        StatusNotice {
                            objectName: "automationRuleLabStatus"
                            Layout.fillWidth: true
                            warning: root.automationBridge.unresolved || root.automationBridge.dirty
                            text: root.automationStatusText(root.automationBridge.status)
                        }
                        ZDButton {
                            objectName: "automationReviewUnknown"
                            visible: root.automationBridge.unresolved
                            text: "刷新核对未决结果"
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
                        ZDTextField {
                            objectName: "automationRuleName"
                            Layout.fillWidth: true
                            placeholderText: "规则名称"
                            text: root.ruleName
                            onTextEdited: root.ruleName = text
                        }
                        ZDComboBox {
                            accessibleLabel: "规则触发条件"
                            objectName: "automationRuleTriggerDraft"
                            Layout.fillWidth: true
                            model: ["手动条件草稿", "设备状态条件草稿", "时间条件草稿"]
                            currentIndex: Math.max(0, model.indexOf(root.ruleTrigger))
                            onActivated: root.ruleTrigger = currentText
                        }
                        ZDTextArea {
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
                            ZDButton { objectName: "validateAutomationRuleDraft"; text: "校验草稿"; onClicked: root.validateDraft() }
                            ZDButton { objectName: "cancelAutomationRuleDraft"; text: "取消草稿"; onClicked: root.cancelDraft() }
                            ZDButton { objectName: "saveAutomationRuleDisabled"; text: "保存规则（未接入）"; enabled: false }
                            ZDButton { objectName: "toggleAutomationRuleDisabled"; text: "启停（未接入）"; enabled: false }
                        }
                    }
                    GridLayout {
                        id: automationLabEditor
                        anchors.left: parent.left
                        anchors.right: parent.right
                        columns: width >= 1000 ? 2 : 1
                        rowSpacing: 9
                        columnSpacing: 16
                        visible: root.selectedSection === "editor" && root.automationLabEnabled
                        Label {
                            objectName: "automationLabRuleVersion"
                            Layout.fillWidth: true
                            Layout.columnSpan: automationLabEditor.columns
                            text: root.automationBridge.selectedRuleId
                                ? "已保存规则第 " + root.automationBridge.selectedVersion + " 版；保存新版本后仍保持禁用。"
                                : "新规则配置；确认后创建第 1 版，默认禁用。"
                            color: Theme.Palette.textPrimary
                            wrapMode: Text.Wrap
                        }
                        ZDTextField {
                            objectName: "automationLabRuleName"
                            Layout.fillWidth: true
                            placeholderText: "规则名称"
                            text: root.automationBridge.draftName
                            onTextEdited: root.automationBridge.setDraftName(text)
                        }
                        ZDTextArea {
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
                            Layout.columnSpan: automationLabEditor.columns
                            title: "固定规则定义"
                            subtitle: root.automationBridge.scheduleMode
                                ? "掌灯会核对手动、一次性、每日和每周触发条件，并按本地记录处理重复时段、资源状态与授权。"
                                : root.automationBridge.manualRunEnabled
                                    ? (root.productSession
                                        ? "仅允许手动触发本地记录或本机历史摘要；不开放脚本、通知或外部动作。"
                                        : "仅允许手动触发本地记录或隔离历史摘要；不开放脚本、通知或外部动作。")
                                    : "手动触发 → 本地记录；没有自由表达式或可执行脚本。"
                            Label {
                                Layout.fillWidth: true
                                text: root.automationBridge.scheduleMode
                                    ? (root.productSession
                                        ? "仅支持手动、一次性、每日或每周触发；动作限本地记录或本机历史摘要。启用前会展示触发条件和动作，并明确告知授权后会在程序运行期间自动执行。不会启动外部程序或操作文件。"
                                        : "仅支持手动、一次性、每日或每周触发；动作限本地记录或临时测试历史摘要。启用前会展示触发条件和动作，并明确告知授权后会在程序运行期间自动执行。不会启动外部程序或操作文件。")
                                    : root.automationBridge.manualRunEnabled
                                        ? (root.productSession
                                            ? "诊断摘要只使用本机保存的历史记录，不能代替设备自检。运行需分别授权总开关、规则，并在预览后再次手动确认。"
                                            : "诊断摘要只使用本次隔离实验中的历史记录，不能代替设备自检。运行需分别授权总开关、规则，并在预览后再次手动确认。")
                                        : (root.productSession
                                            ? "当前会话未开放自动调度和手动运行；保存仅更新受限配置，不会触发操作。"
                                            : "配置只保存在本次隔离实验中。单条规则禁用，自动化总开关关闭，不会调度或运行。")
                                color: Theme.Palette.textSecondary
                                wrapMode: Text.Wrap
                            }
                        }
                        ZDComboBox {
                            accessibleLabel: "触发方式"
                            objectName: "automationTriggerType"
                            visible: root.automationBridge.scheduleMode
                            Layout.fillWidth: true
                            model: root.automationBridge.deviceEventEnabled
                                ? ["手动触发", "本机定时", "设备事件"] : ["手动触发", "本机定时"]
                            currentIndex: root.automationBridge.draftTriggerType === "schedule" ? 1
                                : (root.automationBridge.draftTriggerType === "device_event" ? 2 : 0)
                            onActivated: root.automationBridge.setDraftTriggerType(
                                index === 0 ? "manual" : (index === 1 ? "schedule" : "device_event"))
                        }
                        ZDComboBox {
                            accessibleLabel: "设备事件类型"
                            objectName: "automationDeviceEvent"
                            visible: root.automationBridge.deviceEventEnabled
                                && root.automationBridge.draftTriggerType === "device_event"
                            Layout.fillWidth: true
                            model: ["持续异常开始", "持续异常解除", "供电状态变化"]
                            currentIndex: ["severe_anomaly_started", "severe_anomaly_ended", "power_changed"]
                                .indexOf(root.automationBridge.draftDeviceEvent)
                            onActivated: root.automationBridge.setDraftDeviceEvent(
                                ["severe_anomaly_started", "severe_anomaly_ended", "power_changed"][index])
                        }
                        Label {
                            visible: root.automationBridge.deviceEventEnabled
                                && root.automationBridge.draftTriggerType === "device_event"
                            Layout.fillWidth: true
                            Layout.columnSpan: automationLabEditor.columns
                            text: "仅使用已记录的设备采样变化，并按规则去重。须先明确开启设备监测，再分别授权总开关与规则；不会后台持续监听。"
                            color: Theme.Palette.textSecondary
                            wrapMode: Text.Wrap
                        }
                        ZDComboBox {
                            accessibleLabel: "定时方式"
                            objectName: "automationScheduleKind"
                            visible: root.automationBridge.scheduleMode
                                && root.automationBridge.draftTriggerType === "schedule"
                            Layout.fillWidth: true
                            model: ["一次性", "每日", "每周"]
                            currentIndex: ["once", "daily", "weekly"].indexOf(root.automationBridge.draftScheduleKind)
                            onActivated: root.automationBridge.setDraftScheduleKind(["once", "daily", "weekly"][index])
                        }
                        ZDTextField {
                            objectName: "automationOnceScheduleDateTime"
                            visible: root.automationBridge.scheduleMode
                                && root.automationBridge.draftTriggerType === "schedule"
                                && root.automationBridge.draftScheduleKind === "once"
                            Layout.fillWidth: true
                            placeholderText: "YYYY-MM-DDTHH:MM（本机时间）"
                            text: root.automationBridge.draftScheduleLocalDateTime
                            onTextEdited: root.automationBridge.setDraftScheduleLocalDateTime(text)
                        }
                        ZDTextField {
                            objectName: "automationScheduleLocalTime"
                            visible: root.automationBridge.scheduleMode
                                && root.automationBridge.draftTriggerType === "schedule"
                                && root.automationBridge.draftScheduleKind !== "once"
                            Layout.fillWidth: true
                            placeholderText: "HH:MM（本机时间，24小时制）"
                            text: root.automationBridge.draftScheduleLocalTime
                            onTextEdited: root.automationBridge.setDraftScheduleLocalTime(text)
                        }
                        Flow {
                            objectName: "automationScheduleWeekdays"
                            Layout.columnSpan: automationLabEditor.columns
                            visible: root.automationBridge.scheduleMode
                                && root.automationBridge.draftTriggerType === "schedule"
                                && root.automationBridge.draftScheduleKind === "weekly"
                            Layout.fillWidth: true
                            spacing: 6
                            Repeater {
                                model: [
                                    { day: 0, label: "周一" }, { day: 1, label: "周二" },
                                    { day: 2, label: "周三" }, { day: 3, label: "周四" },
                                    { day: 4, label: "周五" }, { day: 5, label: "周六" },
                                    { day: 6, label: "周日" }
                                ]
                                delegate: ZDCheckBox {
                                    required property var modelData
                                    objectName: "automationScheduleWeekday" + modelData.day
                                    text: modelData.label
                                    checked: root.isWeekdaySelected(modelData.day)
                                    enabled: !root.automationBridge.unresolved
                                        && (!checked || root.selectedWeekdayNumbers().length > 1)
                                    onToggled: root.setWeekdaySelected(modelData.day, checked)
                                }
                            }
                        }
                        Label {
                            visible: root.automationBridge.scheduleMode
                                && root.automationBridge.draftTriggerType === "schedule"
                            Layout.fillWidth: true
                            Layout.columnSpan: automationLabEditor.columns
                                text: "保存只建立禁用配置。总开关与规则分别授权后，掌灯才会检查触发时间；错过时段不会补执行，重复时段会按本地记录核对。"
                            color: Theme.Palette.textSecondary
                            wrapMode: Text.Wrap
                        }
                        ZDComboBox {
                            accessibleLabel: "自动化动作类型"
                            objectName: "automationLabActionType"
                            visible: root.automationBridge.manualRunEnabled || root.automationBridge.scheduleMode
                            Layout.fillWidth: true
                            model: root.automationBridge.scheduleMode
                                ? (root.automationBridge.workflowLinkEnabled
                                    ? ["本地记录", root.productSession ? "本地诊断摘要" : "隔离历史摘要", "应用内提醒", "工作空间待确认计划", "请求已授权工作流"]
                                    : ["本地记录", root.productSession ? "本地诊断摘要" : "隔离历史摘要", "应用内提醒", "工作空间待确认计划"])
                                : (root.automationBridge.workflowLinkEnabled
                                    ? ["本地记录", root.productSession ? "本地诊断摘要" : "隔离历史摘要", "请求已授权工作流"]
                                    : ["本地记录", root.productSession ? "本地诊断摘要" : "隔离历史摘要"])
                            currentIndex: root.automationBridge.draftActionType === "start_workflow"
                                ? (root.automationBridge.scheduleMode
                                    ? (root.automationBridge.workflowLinkEnabled ? 4 : -1) : 2)
                                : (root.automationBridge.draftActionType === "workspace_confirmation" ? 3
                                    : (root.automationBridge.draftActionType === "notification" ? 2
                                        : (root.automationBridge.draftActionType === "diagnostic_summary" ? 1 : 0)))
                            onActivated: {
                                var selected = "record_event"
                                if (root.automationBridge.scheduleMode) {
                                    selected = ["record_event", "diagnostic_summary", "notification",
                                        "workspace_confirmation", "start_workflow"][index]
                                } else {
                                    selected = ["record_event", "diagnostic_summary", "start_workflow"][index]
                                }
                                root.automationBridge.setDraftActionType(selected)
                            }
                        }
                        ZDComboBox {
                            accessibleLabel: "确认计划工作空间"
                            objectName: "automationWorkspaceConfirmationTarget"
                            visible: root.automationBridge.scheduleMode
                                && root.automationBridge.draftActionType === "workspace_confirmation"
                            Layout.fillWidth: true
                            model: root.automationBridge.workspaceOptions
                            textRole: "label"
                            currentIndex: {
                                for (var i = 0; i < root.automationBridge.workspaceOptions.length; ++i) {
                                    if (root.automationBridge.workspaceOptions[i].workspaceId
                                            === root.automationBridge.draftWorkspaceId)
                                        return i
                                }
                                return -1
                            }
                            onActivated: root.automationBridge.setDraftWorkspaceTarget(
                                root.automationBridge.workspaceOptions[index].workspaceId)
                        }
                        StatusNotice {
                            objectName: "automationWorkspaceConfirmationNotice"
                            visible: root.automationBridge.scheduleMode
                                && root.automationBridge.draftActionType === "workspace_confirmation"
                            Layout.fillWidth: true
                            Layout.columnSpan: automationLabEditor.columns
                            warning: true
                            text: "此动作只生成待确认工作空间计划。自动化不会授权或启动工作空间；实际启动仍须回到工作空间页面复核当前版本、权限并单独确认。"
                        }
                        ZDComboBox {
                            accessibleLabel: "关联工作流"
                            objectName: "automationWorkflowBinding"
                            visible: root.automationBridge.workflowLinkEnabled
                                && root.automationBridge.draftActionType === "start_workflow"
                            Layout.fillWidth: true
                            model: root.automationBridge.workflowOptions
                            textRole: "label"
                            currentIndex: {
                                for (var i = 0; i < root.automationBridge.workflowOptions.length; ++i) {
                                    if (root.automationBridge.workflowOptions[i].workflowId
                                            === root.automationBridge.draftWorkflowId)
                                        return i
                                }
                                return -1
                            }
                            onActivated: {
                                var option = root.automationBridge.workflowOptions[index]
                                root.automationBridge.setDraftWorkflowTarget(option.workflowId, option.version)
                            }
                        }
                        StatusNotice {
                            objectName: "automationWorkflowBoundaryNotice"
                            visible: root.automationBridge.workflowLinkEnabled
                                && root.automationBridge.draftActionType === "start_workflow"
                            Layout.fillWidth: true
                            Layout.columnSpan: automationLabEditor.columns
                            warning: true
                            text: "自动化只请求所选版本的工作流；不会代替工作流授权或人工审批。工作空间、应用及其他外部副作用仍由原有独立权限门控制。"
                        }
                        ZDTextField {
                            objectName: "automationLabActionTitle"
                            visible: (root.automationBridge.manualRunEnabled || root.automationBridge.scheduleMode)
                                && ["record_event", "notification"].indexOf(root.automationBridge.draftActionType) >= 0
                            Layout.fillWidth: true
                            placeholderText: root.automationBridge.draftActionType === "notification"
                                ? "应用内提醒标题" : "本地活动标题"
                            text: root.automationBridge.draftActionTitle
                            onTextEdited: root.automationBridge.setDraftActionTitle(text)
                        }
                        ZDTextArea {
                            objectName: "automationLabActionContent"
                            visible: (root.automationBridge.manualRunEnabled || root.automationBridge.scheduleMode)
                                && ["record_event", "notification"].indexOf(root.automationBridge.draftActionType) >= 0
                            Layout.fillWidth: true
                            Layout.preferredHeight: 76
                            placeholderText: root.automationBridge.draftActionType === "notification"
                                ? "应用内提醒正文；不会调用系统通知"
                                : (root.productSession ? "仅记录本机活动" : "仅写入本次隔离实验的活动记录")
                            text: root.automationBridge.draftActionContent
                            wrapMode: TextEdit.Wrap
                            onTextChanged: if (activeFocus) root.automationBridge.setDraftActionContent(text)
                        }
                        StatusNotice {
                            objectName: "automationLabEditorStatus"
                            Layout.fillWidth: true
                            Layout.columnSpan: automationLabEditor.columns
                            warning: root.automationBridge.unresolved
                            text: root.automationStatusText(root.automationBridge.status)
                        }
                        Flow {
                            Layout.fillWidth: true
                            Layout.columnSpan: automationLabEditor.columns
                            spacing: 8
                            ZDButton {
                                objectName: "automationSaveRuleDisabled"
                                text: "预览并确认保存"
                                enabled: !root.automationBridge.unresolved
                                onClicked: root.openRuleSaveConfirmation()
                            }
                            ZDButton {
                                objectName: "automationDeleteRule"
                                text: "删除规则"
                                enabled: Boolean(root.automationBridge.selectedRuleId) && !root.automationBridge.unresolved
                                onClicked: root.openRuleDeleteConfirmation()
                            }
                            ZDButton {
                                objectName: "automationCancelRuleDraft"
                                text: "取消草稿"
                                enabled: !root.automationBridge.unresolved
                                onClicked: root.automationBridge.cancelDraft()
                            }
                            ZDButton {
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
                                : (root.productSession
                                    ? "只读查看本机运行、事件与活动记录；查看历史不会触发操作。"
                                    : "只读查看本次隔离实验中的运行、事件与本地活动；查看历史不会再次触发。")
                        }
                        RowLayout {
                            visible: root.automationLabEnabled
                            Layout.fillWidth: true
                            ZDButton {
                                objectName: "automationRefreshHistory"
                                text: "刷新历史"
                                onClicked: root.automationBridge.refreshHistory()
                            }
                            Label {
                                Layout.fillWidth: true
                                text: ProductText.statusMessage(root.automationBridge.manualStatus)
                                color: Theme.Palette.textSecondary
                                wrapMode: Text.Wrap
                            }
                        }
                        Repeater {
                            model: root.automationLabEnabled ? root.automationBridge.runHistory : []
                            delegate: ZDButton {
                                required property var modelData
                                objectName: "automationRunHistoryItem_" + modelData.runId
                                Layout.fillWidth: true
                                text: modelData.ruleName + " · 第 " + modelData.version + " 版 · "
                                    + root.actionTypeLabel(modelData.actionType) + " · " + ProductText.statusMessage(modelData.stateLabel)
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
                                    ? "规则“" + root.automationBridge.runDetails.ruleName + "” · 第 "
                                        + root.automationBridge.runDetails.version + " 版 · "
                                        + ProductText.statusMessage(root.automationBridge.runDetails.stateLabel)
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
                                    text: root.eventTypeLabel(modelData.event_name) + " · " + ProductText.stateLabel(modelData.state)
                                    color: Theme.Palette.textSecondary
                                    wrapMode: Text.Wrap
                                }
                            }
                            ZDButton {
                                objectName: "automationDeclineWorkspaceConfirmation"
                                visible: Boolean(root.automationBridge.runDetails
                                    && root.automationBridge.runDetails.actionType === "workspace_confirmation"
                                    && root.automationBridge.runDetails.state === "awaiting_confirmation")
                                text: "明确拒绝待确认计划"
                                enabled: !root.automationBridge.unresolved
                                onClicked: root.automationBridge.declineWorkspaceConfirmation(
                                    root.automationBridge.runDetails.runId)
                            }
                            Label {
                                objectName: "automationRunActivityDetails"
                                visible: Boolean(root.automationBridge.runDetails
                                    && root.automationBridge.runDetails.activity)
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
                        ZDButton { objectName: "automationPlanDisabled"; text: "生成触发计划（未接入）"; enabled: false }
                    }
                }
            }
            Item { Layout.preferredHeight: 16 }
        }
    }

    ZDDialog {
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
                    ? "将移除规则“" + (root.automationBridge.selectedDetail ? root.automationBridge.selectedDetail.name : "未知规则")
                        + "”（第 " + root.automationBridge.selectedVersion + " 版）。本机历史与操作记录会保留；不会删除运行记录或执行动作。"
                    : "规则名称：“" + root.automationBridge.draftName + "”\n说明：" + root.automationBridge.draftDescription
                        + "\n定义：" + (root.automationBridge.scheduleMode
                            ? root.scheduleDraftSummary() + " → " + root.actionTypeLabel(root.automationBridge.draftActionType)
                            : root.automationBridge.manualRunEnabled
                                ? root.actionTypeLabel(root.automationBridge.draftActionType) : "手动触发 → 本地记录（固定）") + "\n版本："
                        + (root.automationBridge.selectedRuleId
                            ? "第 " + root.automationBridge.selectedVersion + " 版 → 第 " + (root.automationBridge.selectedVersion + 1) + " 版"
                            : "新建第 1 版")
                        + (root.automationBridge.scheduleMode
                            ? "\n此时只保存禁用规则配置；仍需分别明确授权总开关与规则。定时规则获授权后，到点会在本程序运行期间自动执行本地动作。"
                            : root.automationBridge.manualRunEnabled
                                ? (root.productSession
                                    ? "\n仅保存本地规则配置；保存不会自动触发。"
                                    : "\n仅保存本次隔离实验中的规则配置；不会自动触发。")
                                : (root.productSession
                                    ? "\n当前会话未开放自动调度和手动运行；保存仅更新受限配置，不会创建运行、计划或通知。"
                                    : "\n仅保存本次隔离实验配置；总开关关闭、规则禁用，不创建运行、计划或通知。"))
                        + (root.automationBridge.scheduleMode
                            && root.automationBridge.scheduleOccurrenceWarning
                            ? "\n" + root.automationBridge.scheduleOccurrenceWarning : "")
            }
            RowLayout {
                Layout.fillWidth: true
                ZDButton {
                    objectName: "automationRuleConfirm"
                    text: ruleConfirmDialog.intentKind === "delete" ? "确认删除"
                        : ruleConfirmDialog.intentKind === "authorization" ? "明确确认授权变化" : "确认保存"
                    onClicked: ruleConfirmDialog.accept()
                }
                ZDButton {
                    objectName: "automationRuleCancel"
                    text: "取消"
                    onClicked: ruleConfirmDialog.reject()
                }
            }
        }
        onAccepted: root.automationBridge.confirmIntent(intentToken)
        onRejected: root.automationBridge.cancelIntent(intentToken)
    }

    ZDDialog {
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
                    ? "规则：“" + root.automationBridge.manualPreview.ruleName + "” · 第 "
                        + root.automationBridge.manualPreview.version + " 版"
                        + "\n触发：用户手动触发；不会自动调度。\n动作："
                        + root.actionPreviewText(root.automationBridge.manualPreview.action)
                        + "\n这次操作不会执行应用、文件或工作流，也不会授予权限。"
                    : "预览已失效；没有创建运行。"
                color: Theme.Palette.textBody
            }
            StatusNotice {
                Layout.fillWidth: true
                warning: true
                text: "诊断摘要（如适用）只读取本地历史记录，不代表设备诊断结论。再次确认后仅会执行预览中明确列出的动作。"
            }
            RowLayout {
                Layout.fillWidth: true
                ZDButton {
                    objectName: "automationConfirmManualRun"
                    text: "再次确认并手动触发"
                    enabled: Boolean(root.pendingManualRunToken)
                        && root.automationBridge.manualRunEnabled
                        && !root.automationBridge.unresolved
                    onClicked: manualRunConfirmDialog.accept()
                }
                ZDButton {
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
