import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../components/ProductText.js" as ProductText
import "../theme" as Theme
import "../components/LocalTime.js" as LocalTime

Item {
    Accessible.role: Accessible.Grouping
    Accessible.name: "工作流"
    id: root
    objectName: "workflowCenterPage"
    signal navigate(string route)
    readonly property bool productSession: typeof shell !== "undefined" && shell !== null && shell.sessionMode === "product"
    readonly property bool workflowBridgeConnected:
        typeof workflowCenter !== "undefined" && workflowCenter !== null
    readonly property var workflowBridge: root.workflowBridgeConnected ? workflowCenter : ({
        enabled: false, status: "工作流服务未连接；不会读取正式工作流数据。",
        dirty: false, hasExecutionPending: false, executionUnresolved: false,
        hasPending: false, hasActiveRun: false, unresolved: false, runnerBusy: false,
        crossModuleEnabled: false, manualRunEnabled: false, automationSourceEnabled: false,
        persistentConfigurationEnabled: false,
        listReadSucceeded: false, listReadCount: -1, searchQuery: "", categoryFilter: "all",
        currentRun: null, currentRunId: "", currentRunState: "unavailable",
        pendingApproval: null, pendingApprovalStatus: "审批服务未接入。",
        automationRecoveryCandidates: [], automationRecoveryStatus: "自动化恢复服务未接入。",
        canLoadOfflineExample: false, canResumeApprovedRun: false,
        canEditSelected: false, canEditDraft: false, hasEditConflict: false,
        draftDescription: "", draftName: "", draftSteps: [], items: [], workspaces: [],
        executionPreview: null, preview: null, selectedDetail: null, selectedRun: null,
        selectedRunEvents: [], runHistory: [], selectedWorkflowId: "", selectedVersion: 0,
        selectRun: function() { return false }, selectWorkflow: function() { return false },
        addStep: function() { return false }, addWorkspaceFlow: function() { return false },
        beginCopySelected: function() { return false }, beginNew: function() { return false },
        cancelDraft: function() { return false }, cancelExecutionIntent: function() { return false },
        cancelIntent: function() { return false }, cancelRun: function() { return false },
        confirmExecution: function() { return false }, confirmIntent: function() { return false },
        decideApproval: function() { return false }, loadOfflineExample: function() { return false },
        moveStep: function() { return false }, prepareDelete: function() { return "" },
        prepareDisable: function() { return "" }, prepareEnable: function() { return "" },
        prepareManualRun: function() { return "" }, prepareSave: function() { return "" },
        recoverAutomationRun: function() { return false }, refresh: function() { return false },
        refreshApprovals: function() { return false }, refreshRuns: function() { return false },
        removeStep: function() { return false }, resumeApprovedRun: function() { return false },
        reviewUnresolved: function() { return false }, setCategoryFilter: function() { return false },
        setDraftDescription: function() { return false }, setDraftName: function() { return false },
        setDraftStepField: function() { return false }, setSearchQuery: function() { return false },
        validateDraft: function() { return false }
    })
    property string selectedSection: "workflows"
    property string intentToken: ""
    property string executionIntentToken: ""
    property string executionOperation: ""
    property string approvalId: ""
    property string approvalRunId: ""
    property string approvalPlanVersion: ""
    property bool approvalDecision: false
    property string workspaceApprovalPrompt: "确认后按已保存顺序启动当前已授权应用"
    property string newStepChoice: "device_status"
    onWorkflowBridgeChanged: root.syncWorkflowSearchFromBridge()
    // The input buffer may contain leading/trailing spaces while the user edits.
    // The Bridge remains the sole source for the normalized filtering query.
    property string workflowSearchDraft: ""
    property string workflowSearchAcceptedQuery: ""
    property bool workflowSearchEditInProgress: false
    readonly property var workflowCategoryOptions: [
        {id:"all",label:"全部分类"},
        {id:"local",label:"本地摘要"},
        {id:"workspace",label:"工作空间审批"},
        {id:"combined",label:"跨模块"}
    ]
    readonly property string workflowListState: root.workflowListStateKind()
    property int selectedDraftStepIndex: -1
    readonly property var selectedDraftStep: {
        const steps = root.workflowBridge.draftSteps
        return root.selectedDraftStepIndex >= 0 && root.selectedDraftStepIndex < steps.length
            ? steps[root.selectedDraftStepIndex] : null
    }
    property var stepOptions: [
        {type: "device_status", label: "设备状态摘要"},
        {type: "diagnostic_summary", label: "本地诊断摘要"},
        {type: "execution_summary", label: "执行记录摘要"},
        {type: "notification", label: "本地提醒记录（不发送系统通知）"},
        {type: "record_event", label: "本地事件记录"}
    ]

    function stepLabel(type) {
        for (var i = 0; i < stepOptions.length; ++i)
            if (stepOptions[i].type === type)
                return stepOptions[i].label
        if (type === "workspace_check") return "核对工作空间"
        if (type === "authorized_targets_check") return "核对目标授权"
        if (type === "approval") return "等待人工审批"
        if (type === "workspace_launch") return "按授权启动工作空间"
        if (type === "notification") return "本地提醒记录（不发送系统通知）"
        if (type === "record_event") return "本地事件记录"
        return "不支持的步骤"
    }
    function runStateLabel(state) {
        const labels = {
            not_started: "尚未开始", queued: "等待处理", awaiting_approval: "等待审批",
            running: "正在运行", completed: "已完成", failed: "失败", cancelled: "已取消",
            blocked: "已阻断", revoked: "已撤销", stale: "需要刷新核对",
            unknown: "结果待核对", execution_unknown: "结果待核对",
            unavailable: "当前模式未启用"
        }
        return labels[String(state || "unknown")] || "结果待核对"
    }
    function eventLabel(eventName) {
        const labels = {
            approval_requested: "请求审批", approval_granted: "已批准",
            approval_denied: "已拒绝", run_started: "开始运行", run_completed: "运行完成",
            run_failed: "运行失败", run_cancelled: "已取消", step_started: "步骤开始",
            step_completed: "步骤完成", step_failed: "步骤失败", step_skipped: "步骤跳过",
            unresolved: "结果待核对"
        }
        return labels[String(eventName || "")] || "工作流记录"
    }
    function approvalPermissionLabel(permission) {
        const labels = {
            "application.launch": "启动已登记的应用",
            "filesystem.search": "在已授权目录搜索文件名和基础信息（不读取正文）",
            "filesystem.rename": "按已确认的计划重命名文件",
            "workspace.launch": "按已确认的计划启动工作空间",
            "filesystem.open_directory": "打开单独授权的本地目录",
            "clipboard.transform_text": "在预览和确认后处理当前剪贴板文本",
            "automation.rules": "管理本地自动化规则",
            "workflow.execute": "运行本地工作流；审批步骤仍需逐次确认",
            "desktop.window.activate": "切换到本次确认的运行窗口"
        }
        const key = String(permission || "")
        return Object.prototype.hasOwnProperty.call(labels, key)
            ? labels[key] : "未识别的权限（需核对）"
    }
    function displayWorkflowText(value) {
        const raw = value === undefined || value === null ? "" : String(value)
        const historyLabels = {
            "软删除此配置；V1 版本及配置事件历史保留。": "从当前列表移除此配置；既有版本和配置历史会保留。",
            "软删除预览已准备；确认前没有数据库写入。": "移除预览已准备；确认前没有写入。",
            "工作流创建事实已核实；该对象随后被软删除，当前未选择可编辑配置。": "工作流已从当前列表移除；当前没有可编辑的选择。",
            "工作流软删除已由事务标记及独立 SQLite 事实核实；V1 历史保留。": "工作流已从当前列表移除；已核对版本和配置历史仍保留。",
            "隔离工作流配置已连接；新配置默认停用且未经授权。": root.productSession
                ? "本机工作流配置已连接；新配置默认停用且未经授权。"
                : "当前临时会话中的工作流配置已连接；新配置默认停用且未经授权。",
            "工作流已接入同一持久隔离会话；工作空间步骤仍需逐项授权及独立审批。": root.productSession
                ? "工作流已接入本机工作空间；工作空间步骤仍需逐项授权及独立审批。"
                : "工作流已接入当前临时工作空间；相关步骤仍需逐项授权及独立审批。",
            "当前仅管理临时测试中的停用、未授权工作流配置。": "当前仅管理停用且未经授权的工作流配置。"
        }
        if (Object.prototype.hasOwnProperty.call(historyLabels, raw))
            return historyLabels[raw]
        const removedVersion = raw.match(/^版本 (\d+) 的写入已核实；对象随后被软删除。$/)
        if (removedVersion)
            return "工作流版本 " + removedVersion[1] + " 的写入已核实；该对象随后已从当前列表移除。"
        const readCount = raw.match(/^已读取 (\d+) 条隔离工作流配置；全部保持停用。$/)
        if (readCount)
            return "已读取 " + readCount[1] + " 项本机工作流配置；全部保持停用。"
        // Unknown service copy and preview text remain byte-for-byte visible;
        // do not run broad substitutions over user-defined names or paths.
        return raw
    }
    function prepareApprovalDecision(approved) {
        var item = root.workflowBridge.pendingApproval
        if (!item || !root.workflowBridge.crossModuleEnabled)
            return false
        approvalId = item.approval_id
        approvalRunId = item.run_id
        approvalPlanVersion = item.plan_version
        approvalDecision = approved
        workflowApprovalConfirmation.open()
        return true
    }
    function decideApproval() {
        var id = approvalId
        var runId = approvalRunId
        var planVersion = approvalPlanVersion
        var approved = approvalDecision
        approvalId = ""
        approvalRunId = ""
        approvalPlanVersion = ""
        workflowApprovalConfirmation.close()
        var ok = root.workflowBridge.decideApproval(id, runId, planVersion, approved)
        root.workflowBridge.refreshRuns()
        return ok
    }
    function selectSection(value) {
        if (value === "preview")
            value = "workflows"
        if (["workflows", "editor"].indexOf(value) < 0)
            return false
        selectedSection = value
        return true
    }
    function workflowBannerSummary() {
        if (!root.workflowBridge.enabled)
            return root.displayWorkflowText(root.workflowBridge.status || "工作流服务未连接；不会读取正式配置。")
                + "\n不会读取正式工作流数据或创建运行。"
        if (root.workflowBridge.unresolved)
            return "结果待核对；刷新核对前保持阻断。"
        const listState = root.workflowListStateKind()
        if (listState === "unverified" || listState === "mismatch")
            return "工作流列表与读取结果不一致；请查看上方状态详情，不能据此认定为空。"
        if (root.selectedSection === "editor") {
            return root.workflowBridge.canEditDraft
                ? "当前编辑的是工作流配置草稿；保存不会授予运行权或替代人工审批。"
                : "当前对象处于只读或受保护状态；编辑资格按对象状态核验。"
        }
        return root.workflowBridge.persistentConfigurationEnabled
            ? "本机工作流配置已连接；对象状态决定是否可编辑，配置不会授予运行权。"
            : (root.productSession
                ? "当前仅查看本机工作流状态；配置编辑尚未启用。"
                : "当前仅管理临时测试中的停用、未授权工作流配置。")
    }
    function workflowStatusIsWarning() {
        const runState = String(root.workflowBridge.currentRunState || "not_started")
        const warningStates = ["failed", "cancelled", "blocked", "revoked", "stale",
            "unknown", "execution_unknown", "unavailable"]
        const knownStates = ["not_started", "queued", "awaiting_approval", "running", "completed"]
        return warningStates.indexOf(runState) >= 0 || knownStates.indexOf(runState) < 0
    }
    function workflowListReadCount() {
        return root.workflowBridge.listReadSucceeded
            ? Number(root.workflowBridge.listReadCount) : -1
    }
    function workflowListHasFilters() {
        return String(root.workflowBridge.searchQuery || "").trim().length > 0
            || String(root.workflowBridge.categoryFilter || "all") !== "all"
    }
    function workflowCategoryIndex() {
        const category = String(root.workflowBridge.categoryFilter || "all")
        for (let i = 0; i < root.workflowCategoryOptions.length; ++i) {
            if (root.workflowCategoryOptions[i].id === category)
                return i
        }
        return -1
    }
    function syncWorkflowSearchFromBridge() {
        const accepted = String(root.workflowBridge.searchQuery || "")
        root.workflowSearchAcceptedQuery = accepted
        root.workflowSearchDraft = accepted
        if (workflowSearchField && workflowSearchField.text !== accepted)
            workflowSearchField.text = accepted
    }
    function workflowListStateKind() {
        if (!root.workflowBridge.enabled)
            return "unavailable"
        if (root.workflowBridge.unresolved)
            return "unresolved"
        if (!root.workflowBridge.listReadSucceeded || Number(root.workflowBridge.listReadCount) < 0)
            return "unverified"

        const total = Number(root.workflowBridge.listReadCount)
        const visibleCount = (root.workflowBridge.items || []).length
        const statusCount = root.workflowListReadCount()
        if (statusCount >= 0 && statusCount !== total)
            return "mismatch"
        if ((total === 0 && visibleCount !== 0)
                || (total > 0 && visibleCount === 0 && !root.workflowListHasFilters())
                || (total === 0 && String(root.workflowBridge.selectedWorkflowId || "").length > 0))
            return "mismatch"

        if (total === 0 && visibleCount === 0)
            return "confirmed-empty"
        if (total > 0 && visibleCount === 0 && root.workflowListHasFilters())
            return "filtered-no-match"
        return "none"
    }
    function workflowListEmptyIsConfirmed() {
        return root.workflowListStateKind() === "confirmed-empty"
    }
    function workflowCurrentStateIsWarning() {
        const listState = root.workflowListStateKind()
        return !root.workflowBridge.enabled
            || root.workflowBridge.unresolved
            || root.workflowBridge.executionUnresolved
            || root.workflowBridge.hasEditConflict
            || root.workflowStatusIsWarning()
            || listState === "unverified" || listState === "mismatch"
    }
    function enterDraftEditor(selectFirstStep) {
        const steps = root.workflowBridge.draftSteps || []
        root.selectedDraftStepIndex = selectFirstStep && steps.length > 0 ? 0 : -1
        root.selectedSection = "editor"
    }
    function prepareSavePreview() {
        if (!root.workflowBridge.validateDraft())
            return false
        var token = root.workflowBridge.prepareSave()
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
        var ok = root.workflowBridge.confirmIntent(token)
        workflowPreview.close()
        selectedSection = "workflows"
        return ok
    }
    function cancelPreview() {
        if (intentToken) {
            root.workflowBridge.cancelIntent(intentToken)
            intentToken = ""
        }
        workflowPreview.close()
    }
    function prepareDelete() {
        var token = root.workflowBridge.prepareDelete()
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
        var ok = root.workflowBridge.confirmIntent(token)
        deleteWorkflowDialog.close()
        selectedSection = "workflows"
        return ok
    }
    function cancelDelete() {
        if (intentToken) {
            root.workflowBridge.cancelIntent(intentToken)
            intentToken = ""
        }
        deleteWorkflowDialog.close()
    }
    function cancelPendingForSafety() {
        if (root.workflowBridge.hasExecutionPending) {
            if (!executionIntentToken || !root.workflowBridge.cancelExecutionIntent(executionIntentToken))
                return false
            executionIntentToken = ""
            executionOperation = ""
            workflowExecutionConfirmation.close()
            return true
        }
        if (!root.workflowBridge.hasPending)
            return true
        if (!intentToken)
            return false
        var preview = root.workflowBridge.preview
        var token = intentToken
        if (!root.workflowBridge.cancelIntent(token))
            return false
        intentToken = ""
        workflowPreview.close()
        deleteWorkflowDialog.close()
        selectedSection = preview && preview.operation === "delete" ? "workflows" : "editor"
        return true
    }

    function prepareExecution(operation) {
        if (!root.workflowBridge.manualRunEnabled || !root.workflowBridge.selectedDetail)
            return false
        var selected = root.workflowBridge.selectedDetail
        var token = operation === "enable"
                ? root.workflowBridge.prepareEnable(selected.workflow_id, selected.version)
                : (operation === "disable"
                   ? root.workflowBridge.prepareDisable(selected.workflow_id, selected.version)
                   : root.workflowBridge.prepareManualRun(selected.workflow_id, selected.version))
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
        var ok = root.workflowBridge.confirmExecution(token)
        workflowExecutionConfirmation.close()
        root.workflowBridge.refreshRuns()
        return ok
    }

    function cancelExecution() {
        if (executionIntentToken)
            root.workflowBridge.cancelExecutionIntent(executionIntentToken)
        executionIntentToken = ""
        executionOperation = ""
        workflowExecutionConfirmation.close()
    }

    Component.onCompleted: {
        if (root.workflowBridge.enabled)
            root.workflowBridge.refresh()
    }

    ScrollView {
        objectName: "workflowCenterScroll"
        anchors.fill: parent
        anchors.bottomMargin: workflowEditorActionBar.visible ? workflowEditorActionBar.height : 0
        clip: true
        contentWidth: availableWidth
        ColumnLayout {
            width: parent.width
            spacing: root.selectedSection === "editor"
                ? 8
                : Theme.Palette.contentSpacing
            InlineBanner {
                objectName: "workflowServiceNotice"
                compact: false
                Layout.fillWidth: true
                Layout.leftMargin: Theme.Metrics.pageInset(root.width)
                Layout.rightMargin: Theme.Metrics.pageInset(root.width)
                tone: !root.workflowBridge.enabled || root.workflowCurrentStateIsWarning() ? "warning" : "info"
                text: root.workflowBannerSummary()
                detailText: (root.workflowBridge.enabled
                    ? (root.workflowBridge.crossModuleEnabled
                        ? "工作流关联的应用会逐项核对身份与权限，并在运行中单独审批；后续步骤不会自动批准。"
                        : (root.workflowBridge.manualRunEnabled
                            ? "临时测试模式下，只有分别确认授权与运行后才会处理已批准的本地步骤；不会启动外部程序、工作空间或自动调度。"
                            : (root.productSession
                                ? "仅管理本机工作流配置。保存后的配置保持停用且未授权；当前未开放授权、调度或运行。"
                                : "仅管理本次临时测试中的工作流定义。保存后的配置保持停用且未授权；不会调度或运行。")))
                    : (root.productSession
                        ? "当前工作流服务未启用；不会读取或更改工作流数据。"
                        : "当前模式未启用工作流配置；不会读取正式工作流数据。"))
                    + (root.selectedSection === "editor"
                        ? "\n\n" + (root.workflowBridge.crossModuleEnabled
                            ? "生成运行请求不等于批准；外部启动仍须逐步审批。摘要和本机记录按既定规则处理。"
                            : (root.workflowBridge.persistentConfigurationEnabled
                                ? "工作流编辑说明：仅允许编辑并保存禁用态草稿；不会核验或授予目标执行权限，也不允许启用、运行或恢复工作流。提醒只写本地，不发送系统通知。"
                                : "仅允许配置现有的本地摘要与本地活动步骤。工作空间步骤编辑需要独立的正式配置会话。"))
                        : "")
                    + (root.selectedSection === "editor" && root.selectedDraftStep
                       && root.selectedDraftStep.type !== "notification"
                       && root.selectedDraftStep.type !== "record_event"
                         ? "\n\n步骤说明：步骤仍受工作流授权、任务权限、审批及未知结果核对要求约束。编辑此配置不会取得运行资格。"
                        : "")
            }
            SectionCard {
                flat: true
                Layout.fillWidth: true
                Layout.leftMargin: Theme.Metrics.pageInset(root.width)
                Layout.rightMargin: Theme.Metrics.pageInset(root.width)
                RowLayout {
                    Layout.fillWidth: true
                    ZDTabBar {
                        objectName: "workflowSectionTabs"
                        Layout.fillWidth: true
                        Layout.minimumWidth: 0
                        Layout.maximumWidth: 420
                        model: [{id:"workflows",label:"配置列表",compactLabel:"列表"},
                                {id:"editor",label:"编辑配置",compactLabel:"编辑"}]
                        currentId: root.selectedSection
                        objectPrefix: "workflowTab_"
                        onSelected: function(id) { root.selectSection(id) }
                    }
                    Item { Layout.fillWidth: true }
                    ZDButton {
                        objectName: "workflowBackToFeatures"
                        text: "全部工具"
                        onClicked: root.navigate("all")
                    }
                }
                StatusNotice {
                    id: workflowCenterStatusNotice
                    objectName: "workflowCenterStatus"
                    visible: root.workflowBridge.enabled
                        && String(root.workflowBridge.status || "").length > 0
                    Layout.fillWidth: true
                    warning: root.workflowCurrentStateIsWarning()
                    text: root.displayWorkflowText(root.workflowBridge.status)
                }
                RowLayout {
                    visible: root.workflowBridge.unresolved
                    Layout.fillWidth: true
                    spacing: 8
                    StatusNotice {
                        objectName: "workflowUnresolvedNotice"
                        Layout.fillWidth: true
                        Layout.minimumWidth: 0
                        warning: true
                        text: "写入结果尚未核实。禁止重复保存；请刷新核对后再继续。"
                    }
                    ZDButton {
                        objectName: "reviewWorkflowUnknown"
                        text: "刷新核对"
                        accessibleLabel: "刷新核对工作流写入状态"
                        Layout.minimumWidth: implicitWidth
                        onClicked: root.workflowBridge.reviewUnresolved()
                    }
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
                            Label { Layout.fillWidth: true; text: root.workflowBridge.manualRunEnabled ? "已保存工作流配置" : "已保存配置（均为停用状态）"; color: Theme.Palette.textPrimary; font.weight: Font.DemiBold }
                            ZDButton { objectName: "refreshWorkflows"; text: "刷新"; enabled: root.workflowBridge.enabled; onClicked: root.workflowBridge.refresh() }
                            ZDButton { objectName: "newWorkflow"; text: "新建工作流"; enabled: root.workflowBridge.enabled && !root.workflowBridge.unresolved; onClicked: { if (root.workflowBridge.beginNew()) root.enterDraftEditor(true) } }
                        }
                        RowLayout {
                            Layout.fillWidth: true
                            ZDTextField {
                                id: workflowSearchField
                                objectName: "workflowSearch"
                                Layout.fillWidth: true
                                enabled: root.workflowBridge.enabled
                                maximumLength: 120
                                placeholderText: "搜索名称、说明或步骤"
                                Component.onCompleted: root.syncWorkflowSearchFromBridge()
                                onTextEdited: {
                                    root.workflowSearchDraft = text
                                    root.workflowSearchEditInProgress = true
                                    const accepted = root.workflowBridge.setSearchQuery(text)
                                    root.workflowSearchAcceptedQuery = String(root.workflowBridge.searchQuery || "")
                                    root.workflowSearchEditInProgress = false
                                    if (!accepted)
                                        root.syncWorkflowSearchFromBridge()
                                }
                                onEditingFinished: root.syncWorkflowSearchFromBridge()
                            }
                            Connections {
                                target: root.workflowBridgeConnected ? root.workflowBridge : null
                                function onChanged() {
                                    const accepted = String(root.workflowBridge.searchQuery || "")
                                    if (root.workflowSearchEditInProgress) {
                                        root.workflowSearchAcceptedQuery = accepted
                                    } else if (accepted !== root.workflowSearchAcceptedQuery) {
                                        root.syncWorkflowSearchFromBridge()
                                    }
                                }
                            }
                            ZDComboBox {
                                accessibleLabel: "工作流类别"
                                objectName: "workflowCategory"
                                enabled: root.workflowBridge.enabled
                                model: root.workflowCategoryOptions
                                textRole: "label"
                                currentIndex: root.workflowCategoryIndex()
                                onActivated: root.workflowBridge.setCategoryFilter(model[index].id)
                            }
                        }
                        Repeater {
                            model: root.workflowBridge.items
                            delegate: ZDButton {
                                required property var modelData
                                required property int index
                                objectName: "workflowRow_" + index
                                Layout.fillWidth: true
                                text: modelData.name + "  ·  " + modelData.category_label + " · v" + modelData.version + "  ·  "
                                      + (modelData.supported ? (modelData.step_summary || "步骤摘要缺失") : "包含本页不支持的步骤")
                                      + (root.workflowBridge.manualRunEnabled
                                         ? (modelData.enabled && modelData.authorized ? "  ·  已启用 / 已授权" : "  ·  停用 / 未授权")
                                         : "  ·  停用 / 未授权")
                                highlighted: root.workflowBridge.selectedWorkflowId === modelData.workflow_id
                                enabled: root.workflowBridge.enabled && !root.workflowBridge.dirty && !root.workflowBridge.unresolved
                                onClicked: root.workflowBridge.selectWorkflow(modelData.workflow_id)
                            }
                        }
                        StatusNotice {
                            objectName: "workflowListUnavailable"
                            visible: root.workflowListStateKind() === "filtered-no-match"
                            Layout.fillWidth: true
                            text: root.workflowListStateKind() === "confirmed-empty"
                                ? root.displayWorkflowText(root.workflowBridge.status)
                                : "没有匹配的工作流配置；已保存数据未删除。"
                            warning: false
                        }
                        StatusNotice {
                            objectName: "workflowListIntegrityNotice"
                            visible: root.workflowListStateKind() === "unverified"
                                || root.workflowListStateKind() === "mismatch"
                            Layout.fillWidth: true
                            text: root.workflowListStateKind() === "mismatch"
                                ? "工作流状态与当前列表数据不一致；未显示为空结果，请刷新或核查。"
                                : "当前工作流列表读取尚未确认；不能据此认定为空结果，请查看上方状态。"
                            warning: true
                        }
                        Label {
                            objectName: "workflowRunStateContract"
                            visible: root.workflowBridge.enabled
                            Layout.fillWidth: true
                            text: root.workflowBridge.manualRunEnabled
                                  ? "运行状态来自本机保存记录：等待处理、资源受阻、正在运行、已完成、失败、已取消或结果待核对。"
                                  : "运行历史状态仅作识别说明；当前模式不会创建运行记录。"
                            color: Theme.Palette.textMuted
                            wrapMode: Text.Wrap
                        }
                        RowLayout {
                            visible: Boolean(root.workflowBridge.selectedDetail)
                            Layout.fillWidth: true
                            Label {
                                Layout.fillWidth: true
                                text: root.workflowBridge.selectedDetail
                                      ? "当前选择：" + root.workflowBridge.selectedDetail.name + "，版本 " + root.workflowBridge.selectedVersion
                                      : ""
                                color: Theme.Palette.textBody
                                wrapMode: Text.Wrap
                            }
                            ZDButton { objectName: "editSelectedWorkflow"; text: "继续编辑"; enabled: root.workflowBridge.enabled && root.workflowBridge.canEditSelected && !root.workflowBridge.unresolved; onClicked: root.enterDraftEditor(true) }
                            ZDButton { objectName: "copySelectedWorkflow"; text: "复制为草稿"; enabled: root.workflowBridge.enabled && root.workflowBridge.canEditSelected && !root.workflowBridge.unresolved && !root.workflowBridge.dirty; onClicked: { if (root.workflowBridge.beginCopySelected()) root.enterDraftEditor(true) } }
                            ZDButton { objectName: "deleteSelectedWorkflow"; text: "移除"; enabled: root.workflowBridge.enabled && root.workflowBridge.canEditSelected && !root.workflowBridge.dirty && !root.workflowBridge.unresolved; onClicked: root.prepareDelete() }
                        }
                        Flow {
                            visible: root.workflowBridge.manualRunEnabled && Boolean(root.workflowBridge.selectedDetail)
                            Layout.fillWidth: true
                            spacing: 8
                            ZDButton {
                                objectName: "authorizeWorkflow"
                                text: "明确授权并启用"
                                enabled: root.workflowBridge.manualRunEnabled && Boolean(root.workflowBridge.selectedDetail)
                                         && !Boolean(root.workflowBridge.selectedDetail.enabled) && !root.workflowBridge.unresolved
                                         && !root.workflowBridge.hasActiveRun
                                onClicked: root.prepareExecution("enable")
                            }
                            ZDButton {
                                objectName: "disableWorkflow"
                                text: "停用并撤销授权"
                                enabled: root.workflowBridge.manualRunEnabled && Boolean(root.workflowBridge.selectedDetail)
                                         && Boolean(root.workflowBridge.selectedDetail.enabled) && !root.workflowBridge.unresolved
                                         && !root.workflowBridge.hasActiveRun
                                onClicked: root.prepareExecution("disable")
                            }
                            ZDButton {
                                objectName: "prepareManualWorkflowRun"
                                text: "预览手动运行"
                                enabled: root.workflowBridge.manualRunEnabled && Boolean(root.workflowBridge.selectedDetail)
                                         && Boolean(root.workflowBridge.selectedDetail.enabled) && !root.workflowBridge.unresolved
                                         && !root.workflowBridge.hasActiveRun
                                onClicked: root.prepareExecution("run")
                            }
                        }
                        SectionCard {
                            objectName: "workflowRunHistory"
                            visible: root.workflowBridge.manualRunEnabled
                            Layout.fillWidth: true
                            title: "运行历史（只读）"
                            subtitle: "读取本机保存的运行、步骤、事件和结果；查看历史不会重新运行。"
                            StatusNotice {
                                objectName: "workflowApprovalStatus"
                                visible: root.workflowBridge.crossModuleEnabled
                                Layout.fillWidth: true
                                warning: Boolean(root.workflowBridge.pendingApproval)
                                text: root.workflowBridge.pendingApproval
                                      ? root.displayWorkflowText(root.workflowBridge.pendingApprovalStatus)
                                      : root.displayWorkflowText(root.workflowBridge.pendingApprovalStatus)
                            }
                            SectionCard {
                                objectName: "automationWorkflowRecovery"
                                visible: root.workflowBridge.automationSourceEnabled
                                Layout.fillWidth: true
                                title: "重启后待核验的自动化工作流"
                                subtitle: "核对自动化来源、授权、版本、审批和步骤记录；不会自动继续。后续处理需要你逐项明确选择。"
                                StatusNotice {
                                    objectName: "automationWorkflowRecoveryStatus"
                                    Layout.fillWidth: true
                                    warning: root.workflowBridge.automationRecoveryCandidates.length > 0
                                    text: root.displayWorkflowText(root.workflowBridge.automationRecoveryStatus)
                                }
                                Repeater {
                                    model: root.workflowBridge.automationRecoveryCandidates
                                    delegate: RowLayout {
                                        required property var modelData
                                        Layout.fillWidth: true
                                        Label {
                                            Layout.fillWidth: true
                                            text: modelData.workflow_name + " · 版本 " + modelData.workflow_version
                                                  + " · " + modelData.label + " · " + root.runStateLabel(modelData.state)
                                            color: Theme.Palette.textBody
                                            wrapMode: Text.Wrap
                                        }
                                        ZDButton {
                                            objectName: "recoverAutomationWorkflowRun"
                                            text: "刷新核对后继续处理"
                                            enabled: !root.workflowBridge.runnerBusy && !root.workflowBridge.unresolved
                                                     && !root.workflowBridge.executionUnresolved
                                                     && !root.workflowBridge.dirty
                                            onClicked: root.workflowBridge.recoverAutomationRun(modelData.run_id)
                                        }
                                    }
                                }
                            }
                            SectionCard {
                                objectName: "workflowPendingApproval"
                                visible: root.workflowBridge.crossModuleEnabled && Boolean(root.workflowBridge.pendingApproval)
                                Layout.fillWidth: true
                                title: "待人工审批"
                                subtitle: "批准只放行此审批步骤；随后仍会重新核对工作空间版本、应用身份与权限。"
                                Label {
                                    Layout.fillWidth: true
                                    text: root.workflowBridge.pendingApproval
                                          ? root.workflowBridge.pendingApproval.workflow_name + " · v"
                                            + root.workflowBridge.pendingApproval.workflow_version
                                            + " · " + root.workflowBridge.pendingApproval.workspace_name
                                            + " · 工作空间版本 " + root.workflowBridge.pendingApproval.workspace_version
                                          : ""
                                    color: Theme.Palette.textPrimary
                                    wrapMode: Text.Wrap
                                }
                                Label {
                                    Layout.fillWidth: true
                                    text: root.workflowBridge.pendingApproval
                                          ? root.workflowBridge.pendingApproval.prompt
                                            + "\n目标：" + root.workflowBridge.pendingApproval.targets.map(function(x) {
                                                return x.name + "（" + root.runStateLabel(x.state) + "）"
                                              }).join("、")
                                            + "\n所需权限：" + root.workflowBridge.pendingApproval.required_permissions.map(root.approvalPermissionLabel).join("、")
                                            + "\n到期（本机时间）：" + LocalTime.fromIso(root.workflowBridge.pendingApproval.expires_at_utc, true)
                                          : ""
                                    color: Theme.Palette.textBody
                                    wrapMode: Text.Wrap
                                }
                                Flow {
                                    Layout.fillWidth: true
                                    spacing: 8
                                    ZDButton {
                                        objectName: "approveWorkflowWorkspaceStep"
                                        text: "审核并批准此启动步骤"
                                        enabled: Boolean(root.workflowBridge.crossModuleEnabled && root.workflowBridge.pendingApproval)
                                                 && !root.workflowBridge.unresolved && !root.workflowBridge.runnerBusy
                                        onClicked: root.prepareApprovalDecision(true)
                                    }
                                    ZDButton {
                                        objectName: "rejectWorkflowWorkspaceStep"
                                        text: "拒绝并取消本次运行"
                                        enabled: Boolean(root.workflowBridge.crossModuleEnabled && root.workflowBridge.pendingApproval)
                                                 && !root.workflowBridge.unresolved && !root.workflowBridge.runnerBusy
                                        onClicked: root.prepareApprovalDecision(false)
                                    }
                                    ZDButton {
                                        objectName: "refreshWorkflowApprovals"
                                        text: "刷新审批状态"
                                        onClicked: root.workflowBridge.refreshApprovals()
                                    }
                                }
                            }
                            ZDButton {
                                objectName: "resumeApprovedWorkflowRun"
                                visible: root.workflowBridge.crossModuleEnabled && root.workflowBridge.canResumeApprovedRun
                                text: "继续处理已批准步骤"
                                enabled: !root.workflowBridge.runnerBusy
                                onClicked: root.workflowBridge.resumeApprovedRun()
                            }
                            RowLayout {
                                Layout.fillWidth: true
                                Label {
                                    Layout.fillWidth: true
                                    text: root.workflowBridge.currentRunId
                                           ? "当前运行结果：" + root.runStateLabel(root.workflowBridge.currentRunState)
                                          : "尚无当前运行"
                                    color: Theme.Palette.textBody
                                    wrapMode: Text.Wrap
                                }
                                ZDButton { objectName: "refreshWorkflowRunHistory"; text: "刷新历史"; onClicked: root.workflowBridge.refreshRuns() }
                                ZDButton {
                                    objectName: "cancelCurrentWorkflowRun"
                                    text: root.workflowBridge.currentRun && root.workflowBridge.currentRun.cancel_requested
                                          ? "已请求取消"
                                          : "请求取消"
                                    visible: root.workflowBridge.hasActiveRun
                                    enabled: root.workflowBridge.currentRunId.length > 0
                                             && !(root.workflowBridge.currentRun
                                                  && root.workflowBridge.currentRun.cancel_requested)
                                    onClicked: root.workflowBridge.cancelRun(root.workflowBridge.currentRunId)
                                }
                            }
                            Repeater {
                                model: root.workflowBridge.runHistory
                                delegate: ZDButton {
                                    required property var modelData
                                    required property int index
                                    objectName: "workflowRunRow_" + index
                                    Layout.fillWidth: true
                                    text: "工作流运行 · 版本 " + modelData.workflow_version
                                        + " · " + root.runStateLabel(modelData.state)
                                    onClicked: root.workflowBridge.selectRun(modelData.run_id)
                                }
                            }
                            Label {
                                visible: root.workflowBridge.selectedRun !== null
                                Layout.fillWidth: true
                                text: root.workflowBridge.selectedRun
                                      ? "详情：" + root.workflowBridge.selectedRun.workflow_name + " · 版本 " + root.workflowBridge.selectedRun.workflow_version
                                        + " · " + root.runStateLabel(root.workflowBridge.selectedRun.state) : ""
                                color: Theme.Palette.textBody
                                wrapMode: Text.Wrap
                            }
                            Repeater {
                                model: root.workflowBridge.selectedRun ? root.workflowBridge.selectedRun.steps : []
                                delegate: Label {
                                    required property var modelData
                                    required property int index
                                    Layout.fillWidth: true
                                    text: (index + 1) + ". " + root.stepLabel(modelData.step.type) + " · " + root.runStateLabel(modelData.state)
                                    color: Theme.Palette.textMuted
                                    wrapMode: Text.Wrap
                                }
                            }
                            Repeater {
                                model: root.workflowBridge.selectedRunEvents
                                delegate: Label {
                                    required property var modelData
                                    Layout.fillWidth: true
                                    text: root.eventLabel(modelData.event_name) + " · " + root.runStateLabel(modelData.state)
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
                    implicitHeight: workflowEditorSplit.implicitHeight
                    MasterDetailLayout {
                        id: workflowEditorSplit
                        objectName: "workflowEditorSplit"
                        anchors.left: parent.left
                        anchors.right: parent.right
                        breakpoint: 700
                        masterWidth: 276
                        detailMinimumWidth: 360

                        ColumnLayout {
                            Layout.fillWidth: true
                            Layout.alignment: Qt.AlignTop
                            Layout.minimumWidth: workflowEditorSplit.sideBySide
                                ? workflowEditorSplit.masterWidth : 0
                            Layout.maximumWidth: workflowEditorSplit.sideBySide
                                ? workflowEditorSplit.masterWidth : 100000
                            Layout.preferredWidth: workflowEditorSplit.sideBySide
                                ? workflowEditorSplit.masterWidth : workflowEditorSplit.width
                            spacing: 10

                            ZDTextField {
                                objectName: "workflowDraftName"
                                Layout.fillWidth: true
                                placeholderText: "工作流名称"
                                enabled: root.workflowBridge.enabled && root.workflowBridge.canEditDraft
                                text: root.workflowBridge.draftName
                                onTextEdited: root.workflowBridge.setDraftName(text)
                            }
                            ZDTextArea {
                                objectName: "workflowDraftDescription"
                                Layout.fillWidth: true
                                Layout.preferredHeight: 72
                                minimumTextHeight: 72
                                placeholderText: "工作流说明（最多 500 字）"
                                wrapMode: TextEdit.Wrap
                                enabled: root.workflowBridge.enabled && root.workflowBridge.canEditDraft
                                text: root.workflowBridge.draftDescription
                                onTextChanged: if (activeFocus) root.workflowBridge.setDraftDescription(text)
                            }
                            RowLayout {
                                Layout.fillWidth: true
                                ZDComboBox {
                                    accessibleLabel: "步骤类型"
                                    id: stepTypeChoice
                                    objectName: "workflowDraftStepChoice"
                                    Layout.fillWidth: true
                                    model: root.stepOptions
                                    textRole: "label"
                                    enabled: root.workflowBridge.canEditDraft
                                    onActivated: root.newStepChoice = model[index].type
                                }
                                ZDButton {
                                    objectName: "addWorkflowDraftStep"
                                    text: "添加步骤"
                                    enabled: root.workflowBridge.enabled && root.workflowBridge.canEditDraft
                                    onClicked: {
                                        const added = root.workflowBridge.addStep(root.newStepChoice)
                                        if (added)
                                            root.selectedDraftStepIndex = root.workflowBridge.draftSteps.length - 1
                                    }
                                }
                            }
                            SectionCard {
                                objectName: "workflowStepSequence"
                                Layout.fillWidth: true
                                title: "步骤顺序"
                                Repeater {
                                    model: root.workflowBridge.draftSteps
                                    delegate: Rectangle {
                                        required property var modelData
                                        required property int index
                                        objectName: "workflowDraftStep_" + index
                                        Layout.fillWidth: true
                                        implicitHeight: Math.max(46, workflowStepRow.implicitHeight + 8)
                                        radius: Theme.Palette.rowRadius
                                        color: index === root.selectedDraftStepIndex
                                            ? Theme.Palette.surfaceAccentSoft : Theme.Palette.surfaceSoft
                                        border.color: index === root.selectedDraftStepIndex
                                            ? Theme.Palette.borderAccent : "transparent"
                                        border.width: 1
                                        RowLayout {
                                            id: workflowStepRow
                                            anchors.fill: parent
                                            anchors.leftMargin: 8
                                            anchors.rightMargin: 6
                                            spacing: 4
                                            Label {
                                                text: String(index + 1).padStart(2, "0")
                                                color: Theme.Palette.textSubtle
                                                font.pixelSize: Theme.Metrics.metadataText
                                            }
                                            ZDButton {
                                                id: workflowDraftStepSelectButton
                                                objectName: "workflowDraftStepSelect_" + index
                                                Layout.fillWidth: true
                                                Layout.minimumWidth: 0
                                                Layout.preferredHeight: Math.max(32, workflowStepLabel.implicitHeight + 8)
                                                text: root.stepLabel(modelData.type)
                                                tone: "quiet"
                                                highlighted: index === root.selectedDraftStepIndex
                                                accessibleLabel: "选择第 " + (index + 1) + " 步，" + root.stepLabel(modelData.type)
                                                ToolTip.text: root.stepLabel(modelData.type)
                                                ToolTip.visible: hovered || activeFocus
                                                contentItem: Label {
                                                    id: workflowStepLabel
                                                    text: workflowDraftStepSelectButton.text
                                                    color: !workflowDraftStepSelectButton.enabled
                                                        ? Theme.Palette.mutedInk
                                                        : (workflowDraftStepSelectButton.highlighted
                                                            ? Theme.Palette.accentText : Theme.Palette.textSecondary)
                                                    font.family: Theme.Palette.fontFamily
                                                    font.pixelSize: Theme.Metrics.bodyText
                                                    font.weight: Font.Medium
                                                    horizontalAlignment: Text.AlignLeft
                                                    verticalAlignment: Text.AlignVCenter
                                                    wrapMode: Text.WordWrap
                                                    elide: Text.ElideNone
                                                }
                                                onClicked: root.selectedDraftStepIndex = index
                                            }
                                            ZDButton {
                                                objectName: "workflowStepUp_" + index
                                                text: "↑"
                                                accessibleLabel: "上移第 " + (index + 1) + " 步"
                                                ToolTip.text: "上移第 " + (index + 1) + " 步"
                                                ToolTip.visible: hovered || activeFocus
                                                implicitWidth: 30
                                                implicitHeight: 30
                                                leftPadding: 0
                                                rightPadding: 0
                                                Layout.preferredWidth: 30
                                                Layout.minimumWidth: 30
                                                Layout.maximumWidth: 30
                                                enabled: root.workflowBridge.canEditDraft && index > 0
                                                onClicked: {
                                                    if (root.workflowBridge.moveStep(index, -1))
                                                        root.selectedDraftStepIndex = index - 1
                                                }
                                            }
                                            ZDButton {
                                                objectName: "workflowStepDown_" + index
                                                text: "↓"
                                                accessibleLabel: "下移第 " + (index + 1) + " 步"
                                                ToolTip.text: "下移第 " + (index + 1) + " 步"
                                                ToolTip.visible: hovered || activeFocus
                                                implicitWidth: 30
                                                implicitHeight: 30
                                                leftPadding: 0
                                                rightPadding: 0
                                                Layout.preferredWidth: 30
                                                Layout.minimumWidth: 30
                                                Layout.maximumWidth: 30
                                                enabled: root.workflowBridge.canEditDraft
                                                    && index < root.workflowBridge.draftSteps.length - 1
                                                onClicked: {
                                                    if (root.workflowBridge.moveStep(index, 1))
                                                        root.selectedDraftStepIndex = index + 1
                                                }
                                            }
                                            ZDButton {
                                                objectName: "workflowStepRemove_" + index
                                                text: "×"
                                                accessibleLabel: "移除第 " + (index + 1) + " 步"
                                                ToolTip.text: "移除第 " + (index + 1) + " 步"
                                                ToolTip.visible: hovered || activeFocus
                                                implicitWidth: 30
                                                implicitHeight: 30
                                                leftPadding: 0
                                                rightPadding: 0
                                                Layout.preferredWidth: 30
                                                Layout.minimumWidth: 30
                                                Layout.maximumWidth: 30
                                                enabled: root.workflowBridge.canEditDraft
                                                    && root.workflowBridge.draftSteps.length > 2
                                                onClicked: {
                                                    if (root.workflowBridge.removeStep(index))
                                                        root.selectedDraftStepIndex = Math.min(index,
                                                            root.workflowBridge.draftSteps.length - 1)
                                                }
                                            }
                                        }
                                    }
                                }
                            }



                        }

                        ColumnLayout {
                            Layout.fillWidth: true
                            Layout.alignment: Qt.AlignTop
                            Layout.preferredWidth: workflowEditorSplit.sideBySide
                                ? workflowEditorSplit.width - workflowEditorSplit.masterWidth
                                    - workflowEditorSplit.columnSpacing
                                : workflowEditorSplit.width
                            spacing: 10
                            SectionCard {
                                objectName: "workflowStepPropertyEditor"
                                Layout.fillWidth: true
                                Layout.alignment: Qt.AlignTop
                                title: root.selectedDraftStep
                                    ? (root.selectedDraftStepIndex + 1) + ". " + root.stepLabel(root.selectedDraftStep.type)
                                    : "步骤属性"
                                Label {
                                    objectName: "workflowStepPropertyEmpty"
                                    visible: !root.selectedDraftStep
                                    Layout.fillWidth: true
                                    text: "当前草稿没有可选步骤。添加步骤后可在此查看属性。"
                                    color: Theme.Palette.textMuted
                                    wrapMode: Text.Wrap
                                }
                                ZDTextField {
                                    objectName: "workflowLocalActivityTitle_" + root.selectedDraftStepIndex
                                    visible: Boolean(root.selectedDraftStep)
                                        && (root.selectedDraftStep.type === "notification"
                                            || root.selectedDraftStep.type === "record_event")
                                    Layout.fillWidth: true
                                    placeholderText: "本地记录标题（最多 100 字）"
                                    text: root.selectedDraftStep
                                        ? (root.selectedDraftStep.title || "") : ""
                                    enabled: root.workflowBridge.canEditDraft && Boolean(root.selectedDraftStep)
                                    onTextEdited: root.workflowBridge.setDraftStepField(
                                        root.selectedDraftStepIndex, "title", text)
                                }
                                ZDTextArea {
                                    objectName: "workflowLocalActivityContent_" + root.selectedDraftStepIndex
                                    visible: Boolean(root.selectedDraftStep)
                                        && (root.selectedDraftStep.type === "notification"
                                            || root.selectedDraftStep.type === "record_event")
                                    Layout.fillWidth: true
                                    Layout.preferredHeight: 120
                                    minimumTextHeight: 120
                                    placeholderText: root.selectedDraftStep
                                        && root.selectedDraftStep.type === "notification"
                                        ? "本地提醒内容（最多 1000 字）" : "事件记录内容（最多 1000 字）"
                                    text: root.selectedDraftStep
                                        ? (root.selectedDraftStep.type === "notification"
                                            ? (root.selectedDraftStep.message || "")
                                            : (root.selectedDraftStep.note || "")) : ""
                                    wrapMode: TextEdit.Wrap
                                    enabled: root.workflowBridge.canEditDraft && Boolean(root.selectedDraftStep)
                                    onTextChanged: if (activeFocus && root.selectedDraftStep)
                                        root.workflowBridge.setDraftStepField(root.selectedDraftStepIndex,
                                            root.selectedDraftStep.type === "notification" ? "message" : "note", text)
                                }
                                Label {
                                    objectName: "workflowStepPropertyReadonly"
                                    visible: Boolean(root.selectedDraftStep)
                                        && root.selectedDraftStep.type !== "notification"
                                        && root.selectedDraftStep.type !== "record_event"
                                    Layout.fillWidth: true
                                    text: root.workflowBridge.unresolved
                                  ? "结果待核对；此步骤保持只读。"
                                  : "此步骤读取摘要；当前没有额外可编辑参数。"
                                    color: root.workflowCurrentStateIsWarning()
                                        ? Theme.Palette.warningStatus : Theme.Palette.textMuted
                                    font.family: Theme.Palette.fontFamily
                                    font.pixelSize: Theme.Metrics.secondaryText
                                    wrapMode: Text.Wrap
                                }
                                Label {
                                    objectName: "workflowDraftStatus"
                                    property bool warningState: root.workflowCurrentStateIsWarning()
                                    visible: root.workflowBridge.enabled
                                        && root.selectedSection === "editor"
                                        && String(root.workflowBridge.status || "").length > 0
                                    Layout.fillWidth: true
                                    text: root.displayWorkflowText(root.workflowBridge.status)
                                    color: warningState
                                        ? Theme.Palette.warningStatus : Theme.Palette.textMuted
                                    wrapMode: Text.Wrap
                                }
                            }
                            SectionCard {
                                objectName: "workflowOfflineExamples"
                                visible: root.workflowBridge.canLoadOfflineExample
                                flat: true
                                Layout.fillWidth: true
                                title: "内置离线示例"
                                subtitle: "载入后仍为草稿；不会授权或运行。"
                                Flow {
                                    Layout.fillWidth: true
                                    spacing: 8
                                    ZDButton {
                                        objectName: "loadDeviceHealthWorkflowExample"
                                        text: "设备健康巡查"
                                        enabled: root.workflowBridge.canLoadOfflineExample
                                        onClicked: {
                                            root.workflowBridge.loadOfflineExample("device_health")
                                            root.selectedDraftStepIndex = 0
                                        }
                                    }
                                    ZDButton {
                                        objectName: "loadLocalHealthFollowupWorkflowExample"
                                        text: "巡查并记录本地跟进"
                                        enabled: root.workflowBridge.canLoadOfflineExample
                                        onClicked: {
                                            root.workflowBridge.loadOfflineExample("local_health_followup")
                                            root.selectedDraftStepIndex = 0
                                        }
                                    }
                                }
                            }
                            Label {
                                objectName: "workflowDraftPermissionNotice"
                                Layout.fillWidth: true
                                text: root.workflowBridge.crossModuleEnabled
                                    ? "生成运行请求不等于批准；外部启动仍需逐步审批。提醒只写本地。"
                                    : "保存配置不授予运行权；提醒只写本地，不发送系统通知。"
                                color: root.workflowBridge.unresolved
                                    ? Theme.Palette.warningStatus : Theme.Palette.infoText
                                font.family: Theme.Palette.fontFamily
                                font.pixelSize: Theme.Metrics.secondaryText
                                font.weight: Font.DemiBold
                                wrapMode: Text.Wrap
                            }
                            SectionCard {
                                objectName: "workflowWorkspaceFlowEditor"
                                visible: root.workflowBridge.crossModuleEnabled
                                         || root.workflowBridge.persistentConfigurationEnabled
                                flat: true
                                Layout.fillWidth: true
                                title: "工作空间步骤"
                                subtitle: root.workflowBridge.crossModuleEnabled
                                    ? "选择完整工作空间身份；保存不代替运行授权。"
                                    : "仅编辑禁用态草稿，不核验或授予执行权限。"
                                ColumnLayout {
                                    objectName: "workflowWorkspaceFlowLayout"
                                    Layout.fillWidth: true
                                    ZDComboBox {
                                        accessibleLabel: "工作流关联空间"
                                        id: workspaceFlowChoice
                                        objectName: "workflowWorkspaceChoice"
                                        Layout.fillWidth: true
                                        model: root.workflowBridge.workspaces
                                        textRole: "label"
                                        valueRole: "workspace_id"
                                        enabled: root.workflowBridge.canEditDraft
                                            && (root.workflowBridge.crossModuleEnabled
                                                || root.workflowBridge.persistentConfigurationEnabled)
                                            && !root.workflowBridge.unresolved
                                    }
                                    Label {
                                        Layout.fillWidth: true
                                        visible: workspaceFlowChoice.currentIndex >= 0
                                        text: workspaceFlowChoice.currentIndex >= 0
                                            ? root.workflowBridge.workspaces[workspaceFlowChoice.currentIndex].reason
                                                + (root.workflowBridge.workspaces[workspaceFlowChoice.currentIndex].targets.length
                                                   ? " · 目标：" + root.workflowBridge.workspaces[workspaceFlowChoice.currentIndex].targets.join("、") : "")
                                            : "没有可选工作空间"
                                        color: workspaceFlowChoice.currentIndex >= 0
                                            && !root.workflowBridge.workspaces[workspaceFlowChoice.currentIndex].available
                                            ? Theme.Palette.warningStatus : Theme.Palette.textMuted
                                        wrapMode: Text.Wrap
                                    }
                                    ZDTextField {
                                        objectName: "workflowWorkspaceApprovalPrompt"
                                        Layout.fillWidth: true
                                        placeholderText: root.workflowBridge.crossModuleEnabled
                                            ? "本次启动审批提示（1 至 300 字）"
                                            : "工作流审批提示（仅草稿配置）"
                                        text: root.workspaceApprovalPrompt
                                        enabled: root.workflowBridge.canEditDraft
                                            && (root.workflowBridge.crossModuleEnabled
                                                || root.workflowBridge.persistentConfigurationEnabled)
                                        onTextEdited: root.workspaceApprovalPrompt = text
                                    }
                                    ZDButton {
                                        objectName: "addWorkspaceApprovalLaunchSteps"
                                        text: root.workflowBridge.crossModuleEnabled
                                            ? "添加检查、审批和启动步骤" : "添加工作空间步骤配置"
                                        enabled: root.workflowBridge.canEditDraft
                                            && (root.workflowBridge.crossModuleEnabled
                                                || root.workflowBridge.persistentConfigurationEnabled)
                                            && workspaceFlowChoice.currentIndex >= 0
                                            && root.workflowBridge.workspaces[workspaceFlowChoice.currentIndex].available
                                        onClicked: {
                                            const added = root.workflowBridge.addWorkspaceFlow(
                                                workspaceFlowChoice.currentValue, root.workspaceApprovalPrompt)
                                            if (added)
                                                root.selectedDraftStepIndex = root.workflowBridge.draftSteps.length - 1
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
            Item { Layout.preferredHeight: root.selectedSection === "editor" ? 0 : 16 }
        }
    }

    ActionBar {
        id: workflowEditorActionBar
        objectName: "workflowEditorActionBar"
        fixed: true
        visible: root.selectedSection === "editor"
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        Label {
            Layout.fillWidth: true
            text: root.workflowBridge.unresolved
                    ? "结果待核对 · 刷新核对后再继续"
                : root.workflowBridge.dirty ? "草稿未保存" : root.displayWorkflowText(root.workflowBridge.status)
            color: root.workflowCurrentStateIsWarning() || root.workflowBridge.dirty
                ? Theme.Palette.warningStatus : Theme.Palette.textMuted
            font.pixelSize: Theme.Metrics.secondaryText
            elide: Text.ElideRight
        }
        ZDButton {
            objectName: "validateWorkflowDraft"
            text: "检查步骤"
            enabled: root.workflowBridge.enabled && root.workflowBridge.canEditDraft
            onClicked: root.workflowBridge.validateDraft()
        }
        ZDButton {
            objectName: "cancelWorkflowDraft"
            text: "取消草稿"
            enabled: root.workflowBridge.enabled && !root.workflowBridge.unresolved
            onClicked: {
                if (root.workflowBridge.cancelDraft())
                    root.selectedSection = "workflows"
            }
        }
        ZDButton {
            objectName: "openWorkflowDraftPreview"
            text: "预览并保存"
            highlighted: true
            enabled: root.workflowBridge.enabled && root.workflowBridge.canEditDraft
            onClicked: root.prepareSavePreview()
        }
    }

    ZDDialog {
        id: workflowApprovalConfirmation
        objectName: "workflowApprovalConfirmation"
        modal: true
        title: root.approvalDecision ? "确认批准工作空间启动步骤" : "确认拒绝并取消本次运行"
        width: Math.min(root.width - 40, 560)
        anchors.centerIn: Overlay.overlay
        standardButtons: Dialog.NoButton
        closePolicy: Popup.NoAutoClose
        contentItem: ColumnLayout {
            spacing: 8
            Label {
                Layout.fillWidth: true
                text: root.workflowBridge.pendingApproval
                      ? "工作流：" + root.workflowBridge.pendingApproval.workflow_name
                        + " · 工作空间：" + root.workflowBridge.pendingApproval.workspace_name
                        + " · 目标：" + root.workflowBridge.pendingApproval.targets.map(function(x) { return x.name }).join("、")
                        + (root.approvalDecision
                           ? "\n批准仅放行此审批步骤。系统会再次检查版本、权限和文件身份；如果计划变化，将要求重新审批。"
                           : "\n拒绝将取消当前工作流剩余步骤，不会启动任何目标。")
                      : "审批已失效；没有处理"
                color: Theme.Palette.textPrimary
                wrapMode: Text.Wrap
            }
            Flow {
                Layout.fillWidth: true
                spacing: 8
                ZDButton { objectName: "confirmWorkflowApproval"; text: root.approvalDecision ? "确认批准" : "确认拒绝"; onClicked: root.decideApproval() }
                ZDButton { objectName: "cancelWorkflowApproval"; text: "返回"; onClicked: workflowApprovalConfirmation.close() }
            }
        }
    }

    ZDDialog {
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
                text: root.workflowBridge.executionPreview
                      ? "工作流：" + root.workflowBridge.executionPreview.name + " · 版本 " + root.workflowBridge.executionPreview.version
                      : "授权与运行预览不可用"
                color: Theme.Palette.textPrimary
                wrapMode: Text.Wrap
            }
            Label {
                Layout.fillWidth: true
                text: root.workflowBridge.executionPreview
                      ? "完整身份：" + root.workflowBridge.executionPreview.workflow_id
                      : ""
                color: Theme.Palette.textMuted
                wrapMode: Text.WrapAnywhere
            }
            Repeater {
                model: root.workflowBridge.executionPreview ? root.workflowBridge.executionPreview.workspace_plans : []
                delegate: Label {
                    required property var modelData
                    Layout.fillWidth: true
                    text: "工作空间：" + modelData.name + " · v" + modelData.version
                          + " · 应用：" + modelData.targets.join("、")
                          + " · 运行时另需人工审批"
                    color: Theme.Palette.warningStatus
                    wrapMode: Text.Wrap
                }
            }
            Repeater {
                model: root.workflowBridge.executionPreview ? root.workflowBridge.executionPreview.steps : []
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
                text: root.workflowBridge.executionPreview ? root.displayWorkflowText(root.workflowBridge.executionPreview.state)
                     : "没有操作可确认。"
            }
        }
        footer: ZDDialogFooter {
            ZDButton { objectName: "cancelWorkflowExecution"; text: "取消"; onClicked: root.cancelExecution() }
            Item { Layout.fillWidth: true }
            ZDButton {
                objectName: "confirmWorkflowExecution"
                text: executionOperation === "enable" ? "确认授权并启用"
                      : (executionOperation === "disable" ? "确认停用" : "明确确认并创建手动运行")
                enabled: Boolean(root.executionIntentToken) && !root.workflowBridge.unresolved
                highlighted: true
                onClicked: root.confirmExecution()
            }
        }
    }

    ZDDialog {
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
            Label { objectName: "workflowPreviewName"; Layout.fillWidth: true; text: root.workflowBridge.preview ? "名称：" + root.workflowBridge.preview.name : ""; color: Theme.Palette.textPrimary; wrapMode: Text.Wrap }
            Label { Layout.fillWidth: true; text: root.workflowBridge.preview ? root.displayWorkflowText(root.workflowBridge.preview.diff) : "版本差异不可用"; color: Theme.Palette.warningStatus; wrapMode: Text.Wrap }
            Label {
                Layout.fillWidth: true
                visible: Boolean(root.workflowBridge.preview
                    && root.workflowBridge.preview.operation === "update")
                text: root.workflowBridge.preview && root.workflowBridge.preview.old_name !== root.workflowBridge.preview.name
                      ? "名称变化：" + root.workflowBridge.preview.old_name + " → " + root.workflowBridge.preview.name
                      : "名称保持不变"
                color: Theme.Palette.textMuted
                wrapMode: Text.Wrap
            }
            Label {
                Layout.fillWidth: true
                visible: Boolean(root.workflowBridge.preview
                    && root.workflowBridge.preview.operation === "update")
                text: root.workflowBridge.preview && root.workflowBridge.preview.old_description !== root.workflowBridge.preview.description
                      ? "说明已修改"
                      : "说明保持不变"
                color: Theme.Palette.textMuted
            }
            Label { Layout.fillWidth: true; visible: Boolean(root.workflowBridge.preview && root.workflowBridge.preview.operation === "update"); text: "原步骤顺序："; color: Theme.Palette.textMuted }
            Repeater {
                model: root.workflowBridge.preview && root.workflowBridge.preview.operation === "update" ? root.workflowBridge.preview.old_steps : []
                delegate: Label { required property var modelData; required property int index; Layout.fillWidth: true; text: (index + 1) + ". " + root.stepLabel(modelData.type); color: Theme.Palette.textMuted; wrapMode: Text.Wrap }
            }
            Label { Layout.fillWidth: true; text: root.workflowBridge.preview ? "保存后步骤顺序：" : ""; color: Theme.Palette.textBody }
            Label { Layout.fillWidth: true; text: root.workflowBridge.preview ? "步骤顺序（" + root.workflowBridge.preview.steps.length + " 项）：" : ""; color: Theme.Palette.textBody }
            Repeater {
                model: root.workflowBridge.preview ? root.workflowBridge.preview.steps : []
                delegate: Label { required property var modelData; required property int index; Layout.fillWidth: true; text: (index + 1) + ". " + root.stepLabel(modelData.type); color: Theme.Palette.textBody; wrapMode: Text.Wrap }
            }
            StatusNotice { Layout.fillWidth: true; warning: true; text: root.workflowBridge.preview ? root.displayWorkflowText(root.workflowBridge.preview.state) : "" }
        }
        footer: ZDDialogFooter {
            ZDButton { objectName: "cancelWorkflowPreview"; text: "取消"; onClicked: root.cancelPreview() }
            Item { Layout.fillWidth: true }
            ZDButton { objectName: "confirmWorkflowSave"; text: "明确确认并保存"; enabled: Boolean(root.intentToken); onClicked: root.confirmSave() }
        }
    }

    ZDDialog {
        id: deleteWorkflowDialog
        objectName: "deleteWorkflowConfirmation"
        modal: true
        title: "确认移除工作流"
        width: Math.min(root.width - 40, 520)
        anchors.centerIn: Overlay.overlay
        standardButtons: Dialog.NoButton
        onRejected: root.cancelDelete()
        onClosed: if (root.intentToken) root.cancelDelete()
        contentItem: ColumnLayout {
            Label { Layout.fillWidth: true; text: root.workflowBridge.preview ? "将从当前列表移除“" + root.workflowBridge.preview.name + "”；既有版本、配置历史和运行记录会保留。" : "当前没有可移除的预览。"; color: Theme.Palette.textPrimary; wrapMode: Text.Wrap }
            StatusNotice { Layout.fillWidth: true; warning: true; text: "此操作不删除运行记录，也不执行工作流。确认前没有写入。" }
        }
        footer: ZDDialogFooter {
            ZDButton { objectName: "cancelWorkflowDelete"; text: "返回"; onClicked: root.cancelDelete() }
            Item { Layout.fillWidth: true }
            ZDButton { objectName: "confirmWorkflowDelete"; text: "确认移除"; enabled: Boolean(root.intentToken); onClicked: root.confirmDelete() }
        }
    }
}
