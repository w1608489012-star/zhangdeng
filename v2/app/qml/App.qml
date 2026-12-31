import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"
import "components/ProductText.js" as ProductText
import "pages"
import "theme" as Theme

ApplicationWindow {
    id: window
    objectName: "appWindow"
    visible: true
    width: 1366
    height: 820
    minimumWidth: 900
    minimumHeight: 650
    title: "掌灯"
    color: Theme.Palette.window
    font.family: Theme.Palette.fontFamily
    palette.window: Theme.Palette.canvas
    palette.windowText: Theme.Palette.ink
    palette.base: Theme.Palette.surface
    palette.alternateBase: Theme.Palette.surfaceRaised
    palette.text: Theme.Palette.ink
    palette.button: Theme.Palette.surface
    palette.buttonText: Theme.Palette.ink
    palette.highlight: Theme.Palette.primary
    palette.highlightedText: Theme.Palette.primaryText
    palette.placeholderText: Theme.Palette.textPlaceholder
    palette.mid: Theme.Palette.border
    property var focusBeforeCommandPalette: null
    property bool closeAuthorizedByLab: false
    property bool closingAfterGuards: false
    property string shutdownStatus: ""
    property bool shutdownDegraded: false
    readonly property bool shellAvailable: typeof shell !== "undefined" && shell !== null
    readonly property bool productSession: window.shellAvailable && shell.sessionMode === "product"
    readonly property string shellUiCurrentPage:
        !window.closingAfterGuards && window.shellAvailable ? shell.currentPage : ""
    readonly property string shellUiModeLabel:
        !window.closingAfterGuards && window.shellAvailable ? shell.modeLabel : ""
    readonly property string shellUiSessionMode:
        !window.closingAfterGuards && window.shellAvailable ? shell.sessionMode : "unavailable"
    readonly property string shellUiSidebarModeNotice:
        !window.closingAfterGuards && window.shellAvailable ? shell.sidebarModeNotice : ""
    readonly property string shellUiSessionDetails: window.sessionScopeSummary()
    readonly property var commandNavSource:
        (typeof commandNav !== "undefined" && commandNav !== null) ? commandNav : null
    readonly property var commandNavigationBridge: window.commandNavSource !== null
        ? window.commandNavSource : ({
            enabled: false, paletteOpen: false, restoreFocus: false,
            blockedNavigationAction: "", query: "", status: "本地命令服务未连接；没有读取或执行内容。",
            catalogNotice: "", resultCount: 0, results: [], selectedIndex: -1,
            openPalette: function() { return false }, closePalette: function() { return false },
            resumeBlockedNavigation: function() { return false },
            clearBlockedNavigation: function() { return false },
            completeTargetNavigation: function() { return false },
            completeFeatureNavigation: function() { return false },
            updateQuery: function() { return false }, moveSelection: function() { return false },
            confirmSelection: function() { return false }, selectResult: function() { return false }
        })
    readonly property var workspaceCoreState:
        (typeof workspaceCore !== "undefined" && workspaceCore !== null) ? workspaceCore : ({
            enabled: false, dirty: false, stale: false, managementUnresolved: false,
            refreshWorkspaces: function() { return false }, selectWorkspace: function() { return false },
            discardAndReload: function() { return false }, prepareClose: function() { return true },
            authorizeCloseDiscard: function() { return false }, clearCloseDiscardAuthorization: function() {},
            captureDraftSnapshot: function() { return ({valid: false}) },
            restoreDraftSnapshot: function() { return false },
            clearNavigationDiscardAuthorization: function() {}, status: "工作空间服务未连接。"
        })
    readonly property var workflowCenterState:
        (typeof workflowCenter !== "undefined" && workflowCenter !== null) ? workflowCenter : ({
            enabled: false, dirty: false, hasExecutionPending: false, executionUnresolved: false,
            hasPending: false, hasActiveRun: false, unresolved: false, scheduleMode: false,
            currentRunId: "", currentRunState: "unavailable", runnerBusy: false,
            closePrompt: "工作流服务未连接；没有待核验运行。",
            refresh: function() { return false }, selectRun: function() { return false },
            selectWorkflow: function() { return false }, cancelRun: function() { return false },
            reviewUnresolved: function() { return false }
        })
    readonly property var automationRulesState:
        (typeof automationRules !== "undefined" && automationRules !== null) ? automationRules : ({
            enabled: false, scheduleMode: false, currentRunState: "unavailable",
            hasPending: false, hasActiveRun: false, unresolved: false, dirty: false,
            status: "自动化服务未连接；没有待核验运行。",
            prepareClose: function() { return true }, resumeScheduleListener: function() { return false },
            noteNavigationBlocked: function() { return false }, prepareGlobalToggle: function() { return "" },
            cancelManualRun: function() { return false }, cancelIntent: function() { return false },
            cancelDraft: function() { return false }, reviewUnresolved: function() { return false },
            refreshRules: function() { return false }, selectRun: function() { return false },
            selectRule: function() { return false }
        })
    property var executionLabBridge: (typeof appExecution !== "undefined" && appExecution !== null) ? appExecution : null
    property var launchPreviewBridge: (typeof appLaunchPreview !== "undefined" && appLaunchPreview !== null) ? appLaunchPreview : null
    property var windowSwitchBridge: (typeof windowSwitchLab !== "undefined" && windowSwitchLab !== null) ? windowSwitchLab : null
    property var knowledgeBridge: (typeof personalKnowledge !== "undefined" && personalKnowledge !== null) ? personalKnowledge : null
    property var skillBridge: (typeof personalSkills !== "undefined" && personalSkills !== null) ? personalSkills : null
    property var automationBridge: (typeof automationRulesState !== "undefined" && automationRulesState !== null) ? automationRulesState : null
    property var workflowBridge: (typeof workflowCenterState !== "undefined" && workflowCenterState !== null) ? workflowCenterState : null
    property var workspaceExecutionBridge: (typeof workspaceExecution !== "undefined" && workspaceExecution !== null) ? workspaceExecution : null
    property var applicationDirectLaunchBridge:
        (typeof applicationDirectLaunch !== "undefined" && applicationDirectLaunch !== null)
            ? applicationDirectLaunch : null
    property string lastPageSeen: ""
    property string pendingWorkspaceRoute: ""
    property bool pendingWorkspaceClose: false
    property bool workspaceDraftDiscardAfterCloseAuthorized: false
    property var pendingWorkspaceQuickCommandTarget: null
    property string workspaceDraftDecisionStatus: ""
    property string pendingKnowledgeRoute: ""
    property bool pendingKnowledgeClose: false
    property string pendingPageSectionRoute: ""
    property string pendingPageSection: ""
    property string pendingWorkflowRoute: ""
    property string pendingAutomationRoute: ""
    property string automationCloseIntentToken: ""
    property string pendingFavoriteRoute: ""
    property string pendingFavoriteToken: ""
    property var pendingWorkspaceClipboardPreset: null
    property string pendingCoordinationRoute: ""
    property bool pendingCoordinationClose: false
    property var pendingCoordinationTarget: null

    function displayRunState(state) {
        const labels = {
            queued: "等待处理", claimed: "已开始", running: "正在处理",
            completed: "已完成", failed: "失败", skipped: "已跳过",
            cancelled: "已取消", not_started: "尚未开始",
            unknown: "结果待核对", needs_review: "结果待核对",
            awaiting_approval: "等待审批", approval_blocked: "等待审批",
            resource_blocked: "等待资源", unavailable: "当前不可用"
        }
        return labels[String(state || "")] || "状态待核对"
    }

    function displayCloseGuardMessage(value) {
        const message = ProductText.statusMessage(value)
        return window.productSession
            ? message.replace(/临时数据/g, "本地数据").replace(/隔离数据/g, "本地数据")
            : message
    }

    function sessionScopeSummary() {
        if (window.closingAfterGuards)
            return "应用正在关闭；未决操作不会自动恢复或重试。"
        if (!window.shellAvailable)
            return "会话尚未连接；没有读取数据，也不会恢复未决执行。"
        const mode = window.shellUiSessionMode
        const scopeSummary = mode === "product"
            ? "工作空间和业务记录保存在本地；私人资料保存在独立资料库。各项服务状态请在相应页面核对。"
            : mode === "demo"
                ? "此演示仅展示示例数据；未连接本地正式数据或私人资料库。"
                : String(mode).indexOf("isolated_") === 0
                    ? "此为临时测试会话；不会连接本地正式数据。"
                    : "当前会话模式待核对；不会据此显示正式数据或可用状态。"
        return shell.modeLabel + "\n\n" + shell.sidebarModeNotice
            + "\n\n" + scopeSummary
            + "\n导航只定位页面或对象；任务、工作流和外部操作需要各自授权与确认。"
            + "\n未知结果只允许核验，不会自动重试。"
            + "\n剪贴板不会在后台持续读取。"
    }

    Component.onCompleted: {
        if (typeof preferences !== "undefined" && preferences) {
            Theme.Palette.themeMode = preferences.theme
            Theme.Palette.densityMode = preferences.density
        }
        lastPageSeen = shell.currentPage
        syncKnowledgeLifecycle()
        if (typeof appCatalog !== "undefined")
            appCatalog.setPageActive(shell.currentPage === "apps")
        if (typeof appLaunchPreview !== "undefined")
            appLaunchPreview.setPageActive(shell.currentPage === "apps")
        if (typeof appExecution !== "undefined")
            appExecution.setPageActive(shell.currentPage === "apps")
        if (windowSwitchBridge)
            windowSwitchBridge.setPageActive(shell.currentPage === "running-windows")
        Qt.callLater(finishPendingCoordinationTarget)
        shell.setDeviceHistoryPageActive(false)
        if (typeof deviceCore04 !== "undefined" && deviceCore04 !== null)
            deviceCore04.setPageActive(false)
    }

    function requestNavigate(route) {
        if (closingAfterGuards)
            return false
        if (shell.currentPage === "personal-knowledge" && knowledgeBridge
                && knowledgeBridge.unresolved)
            return false
        if (shell.currentPage === "personal-skills" && skillBridge && skillBridge.unresolved)
            return false
        if (shell.currentPage === "personal-knowledge" && knowledgeBridge
                && knowledgeBridge.busy) {
            knowledgeBridge.cancelIndexBuild()
            return false
        }
        if (shell.currentPage === "personal-knowledge" && knowledgeBridge
                && knowledgeBridge.enabled && knowledgeBridge.dirty) {
            pendingKnowledgeRoute = route
            pendingKnowledgeClose = false
            unsavedKnowledgeLeave.open()
            return false
        }
        return shell.navigate(route)
    }

    function hasDeferredNavigation(route) {
        return pendingKnowledgeRoute === route || pendingWorkspaceRoute === route
            || pendingWorkflowRoute === route || pendingAutomationRoute === route
            || pendingCoordinationRoute === route
    }

    function handleWorkspaceNavigationBlocked(fromRoute, targetRoute) {
        if (fromRoute !== "workspace" || !workspaceCoreState.enabled || !workspaceCoreState.dirty)
            return
        // Earlier execution guards own their own dialogs and must remain the
        // first decision point. Never offer draft discard for another blocker.
        if ((workspaceExecutionBridge && workspaceExecutionBridge.enabled
                && workspaceExecutionBridge.navigationBlocked)
                || (applicationDirectLaunchBridge && applicationDirectLaunchBridge.navigationBlocked))
            return
        pendingWorkspaceRoute = targetRoute
        pendingWorkspaceClose = false
        pendingWorkspaceQuickCommandTarget = null
        workspaceDraftDecisionStatus = ""
        workspaceDraftNavigation.open()
    }

    function continueWorkspaceDraftEditing() {
        if (pendingWorkspaceClipboardPreset
                && pendingWorkspaceRoute === "clipboard")
            pendingWorkspaceClipboardPreset = null
        pendingWorkspaceRoute = ""
        pendingWorkspaceClose = false
        pendingWorkspaceQuickCommandTarget = null
        workspaceDraftDiscardAfterCloseAuthorized = false
        workspaceCoreState.clearNavigationDiscardAuthorization()
        if (workspaceCoreState.clearCloseDiscardAuthorization)
            workspaceCoreState.clearCloseDiscardAuthorization()
        workspaceDraftDecisionStatus = ""
        if (commandNavigationBridge && commandNavigationBridge.clearBlockedNavigation)
            commandNavigationBridge.clearBlockedNavigation()
        workspaceDraftNavigation.close()
    }

    function discardWorkspaceDraftAndContinue() {
        if (!workspaceCoreState.enabled || !workspaceCoreState.dirty) {
            workspaceDraftDecisionStatus = "当前草稿状态无法核验；没有离开或关闭。"
            return false
        }
        const shouldClose = pendingWorkspaceClose
        const route = pendingWorkspaceRoute
        const quickTarget = pendingWorkspaceQuickCommandTarget

        // Closing must first pass every existing task, UNKNOWN and resource
        // guard in onClosing. The user decision is recorded, but the draft is
        // retained until the session's final lifecycle checks succeed.
        if (shouldClose) {
            if (!workspaceCoreState.authorizeCloseDiscard
                    || !workspaceCoreState.authorizeCloseDiscard()) {
                workspaceDraftDecisionStatus = "工作空间关闭状态未能核验；草稿仍保留。"
                return false
            }
            workspaceDraftDecisionStatus = ""
            workspaceDraftDiscardAfterCloseAuthorized = true
            workspaceDraftNavigation.close()
            Qt.callLater(function() { window.close() })
            return true
        }

        const sourceRoute = shell.currentPage
        const targetRoute = quickTarget ? quickTarget.route : route
        const samePageRetarget = Boolean(quickTarget && targetRoute === sourceRoute)
        if (samePageRetarget) {
            if (workspaceCoreState.stale || workspaceCoreState.managementUnresolved) {
                workspaceDraftDecisionStatus = String(workspaceCoreState.status
                    || "工作空间状态尚未核验；草稿仍保留。")
                return false
            }
            if ((workspaceExecutionBridge && workspaceExecutionBridge.enabled
                    && workspaceExecutionBridge.navigationBlocked)
                    || (applicationDirectLaunchBridge && applicationDirectLaunchBridge.navigationBlocked)) {
                workspaceDraftDecisionStatus = "现有执行安全检查尚未通过；草稿仍保留。"
                return false
            }
        } else {
            const commandWorkspaceRetarget = Boolean(
                sourceRoute === "workspace" && targetRoute === "workspace"
                && commandNavigationBridge
                && commandNavigationBridge.blockedNavigationAction === "select"
            )
            if (!targetRoute || !workspaceCoreState.authorizeNavigationDiscard()) {
                workspaceCoreState.clearNavigationDiscardAuthorization()
                workspaceDraftDecisionStatus = "其他离页安全检查尚未通过；草稿仍保留。"
                return false
            }
            const prepared = commandWorkspaceRetarget
                ? shell.prepare_retarget_navigation(targetRoute)
                : shell.prepare_navigation(targetRoute)
            if (!prepared) {
                workspaceCoreState.clearNavigationDiscardAuthorization()
                workspaceDraftDecisionStatus = "其他离页安全检查尚未通过；草稿仍保留。"
                return false
            }
        }

        const draftSnapshot = workspaceCoreState.captureDraftSnapshot
            ? workspaceCoreState.captureDraftSnapshot() : null

        try {
            workspaceCoreState.discardAndReload()
        } catch (error) {
            workspaceCoreState.clearNavigationDiscardAuthorization()
            if (!samePageRetarget)
                shell.prepare_navigation(sourceRoute)
            workspaceDraftDecisionStatus = "重新读取失败；草稿仍保留。请继续编辑或稍后重试。"
            return false
        }
        if (workspaceCoreState.dirty) {
            workspaceCoreState.clearNavigationDiscardAuthorization()
            if (!samePageRetarget)
                shell.prepare_navigation(sourceRoute)
            workspaceDraftDecisionStatus = String(workspaceCoreState.status
                || "重新读取未能确认草稿已清除；草稿仍保留。")
            return false
        }

        let navigationCommitted = true
        if (quickTarget && samePageRetarget) {
            if (commandNavigationBridge && commandNavigationBridge.blockedNavigationAction.length > 0) {
                commandNavigationBridge.resumeBlockedNavigation()
                navigationCommitted = workspaceCoreState.selectedId === String(quickTarget.targetId)
            } else {
                Qt.callLater(function() {
                    window.openQuickCommandTarget(
                        quickTarget.route, quickTarget.targetId, quickTarget.targetType,
                        quickTarget.label, quickTarget.shortcutContext)
                })
            }
        } else if (commandNavigationBridge && commandNavigationBridge.blockedNavigationAction.length > 0) {
            commandNavigationBridge.resumeBlockedNavigation()
            navigationCommitted = shell.currentPage === targetRoute
        } else if (targetRoute.length > 0) {
            navigationCommitted = shell.navigate_prepared(targetRoute)
            if (navigationCommitted && commandNavigationBridge && commandNavigationBridge.paletteOpen)
                commandNavigationBridge.closePalette()
        }
        if (!navigationCommitted) {
            if (workspaceCoreState.restoreDraftSnapshot)
                workspaceCoreState.restoreDraftSnapshot(draftSnapshot || ({valid: false}))
            workspaceCoreState.clearNavigationDiscardAuthorization()
            workspaceDraftDecisionStatus = "页面导航未能提交；工作空间草稿已恢复并保留。请重新选择入口。"
            workspaceDraftNavigation.open()
            return false
        }
        pendingWorkspaceRoute = ""
        pendingWorkspaceClose = false
        pendingWorkspaceQuickCommandTarget = null
        workspaceDraftDecisionStatus = ""
        workspaceDraftNavigation.close()
        if (quickTarget && !samePageRetarget)
            Qt.callLater(window.finishPendingCoordinationTarget)
        return true
    }

    function cancelWorkspaceDraftCloseApproval() {
        if (workspaceCoreState.clearCloseDiscardAuthorization)
            workspaceCoreState.clearCloseDiscardAuthorization()
        if (!workspaceDraftDiscardAfterCloseAuthorized)
            return
        workspaceDraftDiscardAfterCloseAuthorized = false
        pendingWorkspaceClose = false
        pendingWorkspaceRoute = ""
        workspaceDraftDecisionStatus = "其他关闭检查尚未通过；工作空间草稿仍保留，请处理后重新确认。"
    }

    function rejectCloseForExistingGuard(closeEvent) {
        closeEvent.accepted = false
        cancelWorkspaceDraftCloseApproval()
    }

    function restoreAfterShutdownFailure(message) {
        closingAfterGuards = false
        closeAuthorizedByLab = false
        workspaceDraftDiscardAfterCloseAuthorized = false
        if (workspaceCoreState.clearCloseDiscardAuthorization)
            workspaceCoreState.clearCloseDiscardAuthorization()
        if (workspaceCoreState.clearNavigationDiscardAuthorization)
            workspaceCoreState.clearNavigationDiscardAuthorization()
        shutdownStatus = String(message || "关闭检查未完成；未决状态与草稿仍保留。")
        shutdownDegraded = shutdownStatus.indexOf("部分后台服务已停止") >= 0
        window.show()
        if (workspaceCoreState.enabled && workspaceCoreState.dirty) {
            pendingWorkspaceClose = true
            pendingWorkspaceRoute = ""
            pendingWorkspaceQuickCommandTarget = null
            workspaceDraftDecisionStatus = "关闭失败；草稿仍保留。请重新核验后再决定。"
            workspaceDraftNavigation.open()
        }
    }

    function handleCoordinationNavigationBlocked(fromRoute, targetRoute) {
        if (fromRoute !== "coordination" || typeof scenarioInsight === "undefined"
                || !scenarioInsight || !scenarioInsight.dirty)
            return
        pendingCoordinationRoute = targetRoute
        pendingCoordinationClose = false
        coordinationDraftNavigation.open()
    }

    function continueCoordinationNavigation() {
        const route = pendingCoordinationRoute
        pendingCoordinationRoute = ""
        if (commandNavigationBridge && commandNavigationBridge.blockedNavigationAction.length > 0)
            commandNavigationBridge.resumeBlockedNavigation()
        else if (route.length > 0)
            requestNavigate(route)
    }

    function discardCoordinationDraft() {
        const page = pageLoader.item
        if (page && page.cancelScenario)
            page.cancelScenario()
        if (typeof scenarioInsight !== "undefined" && scenarioInsight)
            scenarioInsight.setDraftDirty(false)
    }

    function openCoordinationTarget(route, targetId, targetType, runId, section, shortcutContext) {
        const allowedRoutes = ["home", "device", "files", "apps", "workspace", "running-windows",
                              "skills-catalog", "automation", "workflow-center", "coordination",
                              "commands", "clipboard", "personal-knowledge", "personal-skills",
                              "favorites", "settings"]
        if (allowedRoutes.indexOf(route) < 0)
            return false
        if (shortcutContext && !workspaceShortcutStillValid(shortcutContext))
            return false
        pendingCoordinationTarget = {
            route: route, targetId: targetId, targetType: targetType,
            runId: runId, section: section, shortcutContext: shortcutContext || null,
            commandNavigation: false
        }
        const previous = shell.currentPage
        if (!requestNavigate(route))
            return false
        if (previous === route && shell.currentPage === route)
            Qt.callLater(finishPendingCoordinationTarget)
        return true
    }

    function openQuickCommandTarget(route, targetId, targetType, label, shortcutContext) {
        const allowedRoutes = ["workspace", "files", "workflow-center"]
        if (allowedRoutes.indexOf(route) < 0)
            return false
        if (shortcutContext && !workspaceShortcutStillValid(shortcutContext))
            return false
        // ShellBridge does not run leave guards for a no-op same-page route.
        // Refuse an in-page retarget while that page owns unresolved user state;
        // the user can save/discard/recheck and confirm the command again.
        if (shell.currentPage === route) {
            if (route === "workspace" && workspaceCoreState
                    && workspaceCoreState.dirty) {
                pendingWorkspaceRoute = route
                pendingWorkspaceClose = false
                pendingWorkspaceQuickCommandTarget = {
                    route: route, targetId: String(targetId), targetType: targetType,
                    label: String(label || ""), shortcutContext: shortcutContext || null
                }
                workspaceDraftDecisionStatus = ""
                workspaceDraftNavigation.open()
                return false
            }
            if (route === "workspace" && workspaceCoreState
                    && (workspaceCoreState.stale || workspaceCoreState.managementUnresolved))
                return false
            if (route === "workflow-center" && workflowCenterState
                    && (workflowCenterState.dirty || workflowCenterState.hasExecutionPending
                        || workflowCenterState.executionUnresolved))
                return false
            if (route === "files" && fileSearch
                    && (fileSearch.busy || fileSearch.hasUnresolvedDirectoryOperation))
                return false
        }
        pendingCoordinationTarget = {
            route: route, targetId: String(targetId), targetType: targetType,
            runId: "", section: "", commandNavigation: !shortcutContext,
            commandLabel: String(label || ""), shortcutContext: shortcutContext || null
        }
        const previous = shell.currentPage
        if (!requestNavigate(route)) {
            if (!hasDeferredNavigation(route))
                pendingCoordinationTarget = null
            return false
        }
        if (previous === route && shell.currentPage === route)
            Qt.callLater(finishPendingCoordinationTarget)
        return true
    }

    function finishPendingCoordinationTarget() {
        if (closingAfterGuards)
            return false
        const target = pendingCoordinationTarget
        if (!target || target.route !== shell.currentPage)
            return false
        if (target.shortcutContext && !workspaceShortcutStillValid(target.shortcutContext)) {
            pendingCoordinationTarget = null
            return false
        }
        pendingCoordinationTarget = null
        if (target.section && pageLoader.item) {
            if (pageLoader.item.selectSection)
                pageLoader.item.selectSection(target.section)
            else if (target.route === "settings" && pageLoader.item.selectCategory)
                pageLoader.item.selectCategory(target.section)
        }
        var located = false
        if (target.targetType === "workspace" && target.targetId.length > 0) {
            workspaceCoreState.refreshWorkspaces()
            located = workspaceCoreState.selectWorkspace(target.targetId)
        } else if (target.route === "workflow-center") {
            located = Boolean(workflowCenterState.refresh && workflowCenterState.refresh())
            if (target.runId.length > 0)
                located = located && workflowCenterState.selectRun(target.runId)
            else if (target.targetId.length > 0)
                located = located && workflowCenterState.selectWorkflow(target.targetId)
        } else if (target.route === "automation") {
            if (automationRulesState.refreshRules)
                located = Boolean(automationRulesState.refreshRules())
            if (target.runId.length > 0)
                located = located && automationRulesState.selectRun(target.runId)
            else if (target.targetId.length > 0)
                located = located && automationRulesState.selectRule(target.targetId)
        }
        if (target.targetType === "application") {
            located = Boolean(typeof workspaceUserApplication !== "undefined"
                && workspaceUserApplication
                && workspaceUserApplication.selectRegisteredTarget(Number(target.targetId)))
        } else if (target.targetType === "directory") {
            located = Boolean(typeof fileSearch !== "undefined" && fileSearch
                && fileSearch.selectRegisteredDirectoryByV1Id(String(target.targetId)))
        } else if (target.targetType === "workflow" && target.route !== "workflow-center") {
            located = Boolean(typeof workflowCenterState !== "undefined" && workflowCenterState
                && workflowCenterState.refresh && workflowCenterState.refresh())
            if (located && workflowCenterState.selectWorkflow)
                located = workflowCenterState.selectWorkflow(target.targetId)
        }
        if (target.commandNavigation) {
            if (typeof commandNavigationBridge !== "undefined" && commandNavigationBridge)
                commandNavigationBridge.completeTargetNavigation(true, Boolean(located), target.commandLabel)
        }
        return true
    }

    function finishPendingFavoriteTarget() {
        if (pendingFavoriteToken.length === 0 || shell.currentPage !== pendingFavoriteRoute)
            return false
        const token = pendingFavoriteToken
        const item = (typeof favoritesStore !== "undefined" && favoritesStore)
            ? favoritesStore.resolveToken(token) : null
        if (!item || !item.available) {
            if (typeof favoritesStore !== "undefined" && favoritesStore)
                favoritesStore.refreshTargets()
            return false
        }
        if (item.kind !== "route" && !favoritesStore.selectTarget(token)) {
            pendingFavoriteToken = ""
            pendingFavoriteRoute = ""
            return false
        }
        pendingFavoriteToken = ""
        pendingFavoriteRoute = ""
        return true
    }

    function openFavoriteTarget(route, kind, token) {
        if (typeof favoritesStore === "undefined" || !favoritesStore)
            return requestNavigate(route)
        const item = favoritesStore.resolveToken(token)
        if (!item || !item.available || item.route !== route || item.kind !== kind)
            return false
        pendingFavoriteRoute = route
        pendingFavoriteToken = token
        const before = shell.currentPage
        if (!requestNavigate(route)) {
            if (!hasDeferredNavigation(route)) {
                pendingFavoriteRoute = ""
                pendingFavoriteToken = ""
            }
            return false
        }
        if (before === route && shell.currentPage === route)
            return finishPendingFavoriteTarget()
        return true
    }

    function finishPendingWorkspaceClipboardPreset() {
        const pending = pendingWorkspaceClipboardPreset
        if (!pending || shell.currentPage !== "clipboard")
            return false
        const verified = (typeof workspaceAssociations !== "undefined" && workspaceAssociations)
            ? workspaceAssociations.prepareClipboardPreset(
                String(pending.preset_id), String(pending.workspace_id)) : null
        const page = pageLoader.item
        if (!verified || !verified.success || !page || !page.applyAssociatedPreset) {
            pendingWorkspaceClipboardPreset = null
            return false
        }
        pendingWorkspaceClipboardPreset = null
        return Boolean(page.applyAssociatedPreset(
            String(verified.preset_id), String(verified.name), verified.operations))
    }

    function openWorkspaceClipboardPreset(presetId, workspaceId) {
        if (typeof workspaceAssociations === "undefined" || !workspaceAssociations)
            return false
        const prepared = workspaceAssociations.prepareClipboardPreset(
            String(presetId), String(workspaceId))
        if (!prepared || !prepared.success)
            return false
        pendingWorkspaceClipboardPreset = {
            preset_id: String(prepared.preset_id),
            workspace_id: String(prepared.workspace_id)
        }
        const before = shell.currentPage
        if (!requestNavigate("clipboard")) {
            if (!hasDeferredNavigation("clipboard"))
                pendingWorkspaceClipboardPreset = null
            return false
        }
        if (before === "clipboard" && shell.currentPage === "clipboard")
            return finishPendingWorkspaceClipboardPreset()
        return true
    }

    function openWorkspaceShortcut(commandId, workspaceId) {
        if (typeof workspaceAssociations === "undefined" || !workspaceAssociations)
            return false
        const prepared = workspaceAssociations.prepareShortcut(
            String(commandId), String(workspaceId))
        if (!prepared || !prepared.success)
            return false
        const route = String(prepared.route || "")
        const section = String(prepared.section || "")
        const targetType = String(prepared.target_type || "")
        const targetId = String(prepared.target_id || "")
        const label = String(prepared.label || "快捷入口")
        const shortcutContext = {
            commandId: String(prepared.command_id || commandId),
            workspaceId: String(prepared.workspace_id || workspaceId),
            route: route, section: section,
            targetId: targetId, targetType: targetType
        }
        if (targetType === "ui_feature") {
            return openCoordinationTarget(route, "", "ui_feature", "", section, shortcutContext)
        }
        if (["application", "directory", "workflow", "workspace"].indexOf(targetType) < 0)
            return false
        return openQuickCommandTarget(route, targetId, targetType, label, shortcutContext)
    }

    function workspaceShortcutStillValid(context) {
        if (!context || typeof workspaceAssociations === "undefined" || !workspaceAssociations
                || !workspaceAssociations.prepareShortcut)
            return false
        const latest = workspaceAssociations.prepareShortcut(
            String(context.commandId || ""), String(context.workspaceId || ""))
        return Boolean(latest && latest.success
            && String(latest.route || "") === String(context.route || "")
            && String(latest.section || "") === String(context.section || "")
            && String(latest.target_id || "") === String(context.targetId || "")
            && String(latest.target_type || "") === String(context.targetType || ""))
    }

    function requestPageSection(route, section) {
        if (shell.currentPage === route) {
            const current = pageLoader.item
            return Boolean(current && current.selectSection && current.selectSection(section))
        }
        pendingPageSectionRoute = route
        pendingPageSection = section
        if (!requestNavigate(route)) {
            // A dirty private note opens a confirmation dialog and keeps the
            // requested destination for its explicit follow-up navigation.
            if (!hasDeferredNavigation(route)) {
                pendingPageSectionRoute = ""
                pendingPageSection = ""
            }
            return false
        }
        return true
    }

    function requestSettingsCategory(category) {
        if (shell.currentPage === "settings") {
            const current = pageLoader.item
            return Boolean(current && current.selectCategory && current.selectCategory(category))
        }
        pendingPageSectionRoute = "settings"
        pendingPageSection = category
        if (!requestNavigate("settings")) {
            if (!hasDeferredNavigation("settings")) {
                pendingPageSectionRoute = ""
                pendingPageSection = ""
            }
            return false
        }
        return true
    }

    function syncKnowledgeLifecycle() {
        const current = shell.currentPage
        if (lastPageSeen === "personal-knowledge" && current !== "personal-knowledge"
                && knowledgeBridge && knowledgeBridge.enabled)
            knowledgeBridge.setPageActive(false)
        if (current === "personal-knowledge" && lastPageSeen !== "personal-knowledge"
                && knowledgeBridge && knowledgeBridge.enabled)
            knowledgeBridge.setPageActive(true)
        lastPageSeen = current
    }

    function prepareAllLabClose() {
        let allowed = true
        if (workspaceCoreState && workspaceCoreState.prepareClose)
            allowed = workspaceCoreState.prepareClose() && allowed
        if (typeof fileSearch !== "undefined" && fileSearch && fileSearch.prepareClose)
            allowed = fileSearch.prepareClose() && allowed
        if (workspaceExecutionBridge && workspaceExecutionBridge.enabled)
            allowed = workspaceExecutionBridge.prepareClose() && allowed
        if (executionLabBridge && executionLabBridge.enabled)
            allowed = executionLabBridge.prepareClose() && allowed
        if (launchPreviewBridge && launchPreviewBridge.enabled)
            allowed = launchPreviewBridge.prepareClose() && allowed
        if (applicationDirectLaunchBridge && applicationDirectLaunchBridge.prepareClose)
            allowed = applicationDirectLaunchBridge.prepareClose() && allowed
        if (windowSwitchBridge && windowSwitchBridge.enabled)
            allowed = windowSwitchBridge.prepareClose() && allowed
        if (knowledgeBridge && knowledgeBridge.enabled)
            allowed = knowledgeBridge.prepareClose() && allowed
        if (skillBridge && skillBridge.enabled)
            allowed = skillBridge.prepareClose() && allowed
        if (workflowBridge && workflowBridge.enabled)
            allowed = workflowBridge.prepareClose() && allowed
        if (automationBridge && automationBridge.enabled)
            allowed = automationBridge.prepareClose() && allowed
        if (typeof clipboardReader !== "undefined" && clipboardReader
                && clipboardReader.prepareClose)
            allowed = clipboardReader.prepareClose() && allowed
        if (typeof deviceMonitor !== "undefined" && deviceMonitor
                && deviceMonitor.enabled && deviceMonitor.prepareClose)
            allowed = deviceMonitor.prepareClose() && allowed
        if (typeof skillCatalog !== "undefined" && skillCatalog
                && skillCatalog.connected && skillCatalog.prepareClose)
            allowed = skillCatalog.prepareClose() && allowed
        if (!allowed && automationBridge && automationBridge.scheduleMode)
            automationBridge.resumeScheduleListener()
        return allowed
    }

    function handleAutomationNavigationBlocked(fromRoute, targetRoute) {
        if (fromRoute !== "automation" || !automationBridge || !automationBridge.enabled)
            return
        pendingAutomationRoute = targetRoute
        automationBridge.noteNavigationBlocked()
        automationNavigationGuardDialog.open()
    }

    function resumeAutomationNavigation() {
        const route = pendingAutomationRoute
        pendingAutomationRoute = ""
        if (commandNavigationBridge && commandNavigationBridge.blockedNavigationAction.length > 0)
            commandNavigationBridge.resumeBlockedNavigation()
        else if (route.length > 0)
            shell.navigate(route)
    }

    function openAutomationStopForExit() {
        if (!automationBridge || automationBridge.currentRunState !== "queued")
            return
        automationCloseIntentToken = automationBridge.prepareGlobalToggle(false)
        if (automationCloseIntentToken)
            automationDisableCloseConfirm.open()
    }

    function cancelAutomationPending() {
        if (!automationBridge)
            return false
        if (automationBridge.manualPendingToken)
            return automationBridge.cancelManualRun(automationBridge.manualPendingToken)
        if (automationBridge.pendingToken)
            return automationBridge.cancelIntent(automationBridge.pendingToken)
        return false
    }

    function clearWorkflowNavigationRequest() {
        pendingWorkflowRoute = ""
        if (commandNavigationBridge && commandNavigationBridge.clearBlockedNavigation)
            commandNavigationBridge.clearBlockedNavigation()
    }

    function resumeWorkflowNavigation() {
        const route = pendingWorkflowRoute
        pendingWorkflowRoute = ""
        if (commandNavigationBridge && commandNavigationBridge.blockedNavigationAction.length > 0) {
            commandNavigationBridge.resumeBlockedNavigation()
            return
        }
        if (route.length > 0)
            shell.navigate(route)
    }

    function handleWorkflowNavigationBlocked(fromRoute, targetRoute) {
        if (fromRoute !== "workflow-center" || !workflowBridge || !workflowBridge.enabled)
            return
        pendingWorkflowRoute = targetRoute
        if (workflowBridge.unresolved)
            workflowUnknownNavigation.open()
        else if (workflowBridge.hasPending)
            workflowPendingNavigation.open()
        else if (workflowBridge.hasExecutionPending)
            workflowPendingNavigation.open()
        else if (workflowBridge.dirty)
            workflowDraftNavigation.open()
    }

    function cancelWorkflowPendingForSafety() {
        const page = pageLoader.item
        return Boolean(page && page.cancelPendingForSafety
                       && page.cancelPendingForSafety())
    }

    function confirmAllLabAbandon() {
        let accepted = false
        if (executionLabBridge && executionLabBridge.enabled)
            accepted = executionLabBridge.confirmAbandonTemporaryRecord() || accepted
        if (launchPreviewBridge && launchPreviewBridge.enabled)
            accepted = launchPreviewBridge.confirmAbandonTemporaryRecord() || accepted
        if (windowSwitchBridge && windowSwitchBridge.enabled)
            accepted = windowSwitchBridge.confirmAbandonTemporaryRecord() || accepted
        if (knowledgeBridge && knowledgeBridge.enabled)
            accepted = knowledgeBridge.confirmAbandonTemporaryRecord() || accepted
        if (skillBridge && skillBridge.enabled)
            accepted = skillBridge.confirmAbandonTemporaryRecord() || accepted
        return accepted
    }

    Connections {
        target: shell
        enabled: !window.closingAfterGuards
        function onNavigationBlocked(fromRoute, targetRoute) {
            window.handleWorkspaceNavigationBlocked(fromRoute, targetRoute)
            window.handleWorkflowNavigationBlocked(fromRoute, targetRoute)
            window.handleAutomationNavigationBlocked(fromRoute, targetRoute)
            window.handleCoordinationNavigationBlocked(fromRoute, targetRoute)
        }
        function onCurrentPageChanged() {
            if (window.skillBridge && window.skillBridge.enabled)
                window.skillBridge.setPageActive(shell.currentPage === "personal-skills")
            window.syncKnowledgeLifecycle()
            window.syncAppPageLifecycle()
            window.syncWindowPageLifecycle()
            if (shell.currentPage !== "device") {
                shell.setDeviceHistoryPageActive(false)
                shell.clearDeviceHealthDetail()
                if (typeof deviceCore04 !== "undefined" && deviceCore04 !== null)
                    deviceCore04.setPageActive(false)
            } else {
                Qt.callLater(window.syncDevicePageLifecycle)
            }
            Qt.callLater(window.finishPendingFavoriteTarget)
            Qt.callLater(window.finishPendingWorkspaceClipboardPreset)
            if (window.pendingWorkspaceClipboardPreset
                    && shell.currentPage !== "workspace" && shell.currentPage !== "clipboard")
                window.pendingWorkspaceClipboardPreset = null
        }
    }

    Connections {
        target: window.commandNavSource
        enabled: !window.closingAfterGuards && window.commandNavSource !== null
        function onFeatureNavigationRequested(route, section, label) {
            var accepted = false
            if (route === "settings" && section.length > 0) {
                accepted = window.requestSettingsCategory(section)
            } else if (section.length > 0) {
                accepted = window.openCoordinationTarget(route, "", "", "", section)
            } else {
                accepted = window.requestNavigate(route)
            }
            window.commandNavigationBridge.completeFeatureNavigation(accepted, label)
        }
        function onTargetNavigationRequested(route, targetId, targetType, label) {
            const accepted = window.openQuickCommandTarget(route, targetId, targetType, label)
            if (!accepted)
                window.commandNavigationBridge.completeTargetNavigation(false, false, label)
        }
    }

    Connections {
        // App.qml is also embedded by workspace-only tests which do not install
        // the file-lab catalog context property.
        target: typeof appCatalog !== "undefined" ? appCatalog : null
        enabled: !window.closingAfterGuards
        function onChanged() {
            if (shell.currentPage === "apps" && typeof appLaunchPreview !== "undefined")
                appLaunchPreview.refreshHistory()
            if (shell.currentPage === "apps" && typeof appExecution !== "undefined")
                appExecution.refreshHistory()
        }
    }

    function syncAppPageLifecycle() {
        const active = shell.currentPage === "apps"
        if (active) {
            if (typeof appCatalog !== "undefined")
                appCatalog.setPageActive(true)
            if (typeof appLaunchPreview !== "undefined")
                appLaunchPreview.setPageActive(true)
            if (typeof appExecution !== "undefined")
                appExecution.setPageActive(true)
        } else {
            // Cancel the exact pending launch task before the catalog invalidates its path token.
            if (typeof appLaunchPreview !== "undefined")
                appLaunchPreview.setPageActive(false)
            if (typeof appExecution !== "undefined")
                appExecution.setPageActive(false)
            if (typeof appCatalog !== "undefined")
                appCatalog.setPageActive(false)
        }
    }

    function syncWindowPageLifecycle() {
        if (windowSwitchBridge)
            windowSwitchBridge.setPageActive(shell.currentPage === "running-windows")
    }

    function openCommandPalette() {
        if (closingAfterGuards)
            return
        if (commandNavigationBridge.paletteOpen) {
            commandNavigationBridge.closePalette()
            return
        }
        focusBeforeCommandPalette = activeFocusItem
        commandNavigationBridge.openPalette(shell.currentPage)
    }

    function restoreCommandPaletteFocus() {
        if (commandNavigationBridge.restoreFocus && focusBeforeCommandPalette
                && focusBeforeCommandPalette.forceActiveFocus) {
            focusBeforeCommandPalette.forceActiveFocus()
        }
        focusBeforeCommandPalette = null
    }

    function syncDevicePageLifecycle() {
        const page = pageLoader.item
        if (shell.currentPage !== "device" || !page || page.objectName !== "devicePage")
            return
        const historyActive = Boolean(page.historySectionActive)
        shell.setDeviceHistoryPageActive(historyActive)
        if (historyActive)
            shell.refreshDeviceHistory()
        if (typeof deviceCore04 !== "undefined" && deviceCore04 !== null)
            deviceCore04.setPageActive(Boolean(page.selfCheckActive))
    }

    onClosing: function(closeEvent) {
        if (closeAuthorizedByLab && !(workspaceCoreState.enabled && workspaceCoreState.dirty)) {
            closingAfterGuards = true
            return
        }
        if (closeAuthorizedByLab)
            closeAuthorizedByLab = false
        if (!window.shellAvailable) {
            window.rejectCloseForExistingGuard(closeEvent)
            shutdownStatus = "页面状态暂不可读取；已暂缓关闭，以保留未决操作。"
            return
        }
        if (workspaceExecutionBridge && workspaceExecutionBridge.enabled
                && !workspaceExecutionBridge.prepareClose()) {
            window.rejectCloseForExistingGuard(closeEvent)
            workspaceExecutionCloseDialog.open()
            return
        }
        if (window.shellUiCurrentPage === "coordination" && typeof scenarioInsight !== "undefined"
                && scenarioInsight && scenarioInsight.dirty) {
            window.rejectCloseForExistingGuard(closeEvent)
            pendingCoordinationClose = true
            pendingCoordinationRoute = ""
            coordinationDraftNavigation.open()
            return
        }
        if (knowledgeBridge && knowledgeBridge.enabled && knowledgeBridge.dirty) {
            window.rejectCloseForExistingGuard(closeEvent)
            pendingKnowledgeClose = true
            pendingKnowledgeRoute = ""
            unsavedKnowledgeLeave.open()
            return
        }
        if (workflowBridge && workflowBridge.enabled && workflowBridge.unresolved) {
            window.rejectCloseForExistingGuard(closeEvent)
            unresolvedLabClose.open()
            return
        }
        if (workflowBridge && workflowBridge.enabled && workflowBridge.hasPending) {
            window.rejectCloseForExistingGuard(closeEvent)
            workflowPendingCloseDialog.open()
            return
        }
        if (workflowBridge && workflowBridge.enabled && workflowBridge.hasExecutionPending) {
            window.rejectCloseForExistingGuard(closeEvent)
            workflowPendingCloseDialog.open()
            return
        }
        if (workflowBridge && workflowBridge.enabled && workflowBridge.hasActiveRun) {
            window.rejectCloseForExistingGuard(closeEvent)
            workflowRunCloseDialog.open()
            return
        }
        if (workflowBridge && workflowBridge.enabled && workflowBridge.dirty) {
            window.rejectCloseForExistingGuard(closeEvent)
            workflowDraftCloseDialog.open()
            return
        }
        if (automationBridge && automationBridge.enabled && automationBridge.unresolved
                && !automationBridge.prepareClose()) {
            window.rejectCloseForExistingGuard(closeEvent)
            unresolvedLabClose.open()
            return
        }
        if (automationBridge && automationBridge.enabled && automationBridge.hasPending) {
            window.rejectCloseForExistingGuard(closeEvent)
            automationPendingCloseDialog.open()
            return
        }
        if (automationBridge && automationBridge.enabled && automationBridge.hasActiveRun) {
            window.rejectCloseForExistingGuard(closeEvent)
            automationRunCloseDialog.open()
            return
        }
        if (automationBridge && automationBridge.enabled && automationBridge.dirty) {
            window.rejectCloseForExistingGuard(closeEvent)
            automationDraftCloseDialog.open()
            return
        }
        if (workspaceCoreState.enabled && workspaceCoreState.dirty
                && !workspaceDraftDiscardAfterCloseAuthorized) {
            window.rejectCloseForExistingGuard(closeEvent)
            pendingWorkspaceRoute = ""
            pendingWorkspaceClose = true
            pendingWorkspaceQuickCommandTarget = null
            workspaceDraftDecisionStatus = ""
            workspaceDraftNavigation.open()
            return
        }
        const allowed = window.prepareAllLabClose()
        if (!allowed) {
            window.rejectCloseForExistingGuard(closeEvent)
            unresolvedLabClose.open()
            return
        }
        if (workspaceDraftDiscardAfterCloseAuthorized && workspaceCoreState.enabled
                && workspaceCoreState.dirty) {
            if (!workspaceCoreState.prepareClose()) {
                window.rejectCloseForExistingGuard(closeEvent)
                workspaceDraftDecisionStatus = String(workspaceCoreState.status
                    || "关闭决定与当前草稿不一致；草稿仍保留。")
                workspaceDraftNavigation.open()
                return
            }
        }
        workspaceDraftDiscardAfterCloseAuthorized = false
        pendingWorkspaceClose = false
        closingAfterGuards = true
    }

    ZDDialog {
        id: workspaceDraftNavigation
        objectName: "workspaceDraftNavigationDialog"
        modal: true
        focus: true
        title: "工作空间草稿尚未保存"
        standardButtons: Dialog.NoButton
        closePolicy: Popup.NoAutoClose
        width: Math.min(window.width - 40, 500)
        anchors.centerIn: Overlay.overlay
        contentItem: ColumnLayout {
            spacing: 8
            Label {
                objectName: "workspaceDraftDecisionExplanation"
                Layout.fillWidth: true
                text: "当前工作空间草稿尚未保存。可以继续编辑，或明确放弃草稿后离开；掌灯不会自动保存。"
                color: Theme.Palette.textBody
                wrapMode: Text.Wrap
            }
            Label {
                objectName: "workspaceDraftDecisionStatus"
                Layout.fillWidth: true
                visible: window.workspaceDraftDecisionStatus.length > 0
                text: window.workspaceDraftDecisionStatus
                color: Theme.Palette.warningStatus
                wrapMode: Text.Wrap
            }
        }
        footer: RowLayout {
            ZDButton {
                objectName: "continueWorkspaceDraftEditing"
                text: "继续编辑"
                onClicked: window.continueWorkspaceDraftEditing()
            }
            Item { Layout.fillWidth: true }
            ZDButton {
                objectName: "discardWorkspaceDraftAndContinue"
                text: window.pendingWorkspaceClose ? "放弃草稿并关闭" : "放弃草稿并离开"
                highlighted: true
                onClicked: window.discardWorkspaceDraftAndContinue()
            }
        }
    }

    ZDDialog {
        id: workspaceExecutionCloseDialog
        objectName: "workspaceExecutionCloseDialog"
        modal: true
        focus: true
        title: "启动结果尚未适合关闭"
        standardButtons: Dialog.NoButton
        closePolicy: Popup.CloseOnEscape
        width: Math.min(window.width - 40, 520)
        anchors.centerIn: Overlay.overlay
        contentItem: Label {
            text: workspaceExecutionBridge ? window.displayCloseGuardMessage(workspaceExecutionBridge.closePrompt)
                : "应用启动、任务或运行结果仍需核验。"
            color: Theme.Palette.warningStatus
            wrapMode: Text.Wrap
        }
        footer: RowLayout {
            Item { Layout.fillWidth: true }
            ZDButton {
                objectName: "continueWaitingWorkspaceExecution"
                text: "返回工作空间"
                onClicked: workspaceExecutionCloseDialog.close()
            }
        }
    }

    ZDDialog {
        id: unsavedKnowledgeLeave
        objectName: "unsavedKnowledgeLeaveDialog"
        modal: true
        focus: true
        title: "草稿尚未保存"
        standardButtons: Dialog.NoButton
        closePolicy: Popup.NoAutoClose
        width: Math.min(window.width - 40, 500)
        anchors.centerIn: Overlay.overlay
        contentItem: Label {
            text: "离开页面或关闭应用会放弃当前草稿。草稿不会自动保存；确认后只影响当前页面内存。"
            color: Theme.Palette.textBody
            wrapMode: Text.Wrap
        }
        footer: RowLayout {
            ZDButton {
                text: "继续编辑"
                onClicked: {
                    pendingKnowledgeRoute = ""
                    pendingKnowledgeClose = false
                    pendingPageSectionRoute = ""
                    pendingPageSection = ""
                    unsavedKnowledgeLeave.close()
                }
            }
            Item { Layout.fillWidth: true }
            ZDButton {
                text: pendingKnowledgeClose ? "放弃草稿并关闭" : "放弃并离开"
                highlighted: true
                onClicked: {
                    const route = window.pendingKnowledgeRoute
                    const shouldClose = window.pendingKnowledgeClose
                    if (knowledgeBridge)
                        knowledgeBridge.discardDraft()
                    window.pendingKnowledgeRoute = ""
                    window.pendingKnowledgeClose = false
                    unsavedKnowledgeLeave.close()
                    if (shouldClose)
                        Qt.callLater(function() { window.close() })
                    else if (route.length > 0)
                        Qt.callLater(function() { window.requestNavigate(route) })
                }
            }
        }
    }

    ZDDialog {
        id: coordinationDraftNavigation
        objectName: "coordinationDraftNavigationDialog"
        modal: true
        focus: true
        title: "情境卡草稿尚未保存"
        standardButtons: Dialog.NoButton
        closePolicy: Popup.NoAutoClose
        width: Math.min(window.width - 40, 500)
        anchors.centerIn: Overlay.overlay
        contentItem: Label {
            text: "当前情境卡草稿尚未保存。可以继续编辑，或明确放弃草稿后再离开；这不会改变情境卡以外的数据。"
            color: Theme.Palette.textBody
            wrapMode: Text.Wrap
        }
        footer: RowLayout {
            ZDButton {
                objectName: "continueScenarioEditing"
                text: "继续编辑"
                onClicked: {
                    window.pendingCoordinationRoute = ""
                    window.pendingCoordinationClose = false
                    coordinationDraftNavigation.close()
                }
            }
            Item { Layout.fillWidth: true }
            ZDButton {
                objectName: "discardScenarioDraftAndContinue"
                text: window.pendingCoordinationClose ? "放弃草稿并关闭" : "放弃草稿并继续"
                highlighted: true
                onClicked: {
                    const shouldClose = window.pendingCoordinationClose
                    coordinationDraftNavigation.close()
                    window.discardCoordinationDraft()
                    window.pendingCoordinationClose = false
                    if (shouldClose)
                        Qt.callLater(function() { window.close() })
                    else
                        Qt.callLater(window.continueCoordinationNavigation)
                }
            }
        }
    }

    ZDDialog {
        id: workflowDraftNavigation
        objectName: "workflowDraftNavigationDialog"
        modal: true
        focus: true
        title: "工作流草稿尚未保存"
        standardButtons: Dialog.NoButton
        closePolicy: Popup.NoAutoClose
        width: Math.min(window.width - 40, 500)
        anchors.centerIn: Overlay.overlay
        contentItem: Label {
            text: "当前工作流草稿尚未保存。可以继续编辑，或明确放弃草稿后再执行刚才的导航。"
            color: Theme.Palette.textBody
            wrapMode: Text.Wrap
        }
        footer: RowLayout {
            ZDButton {
                objectName: "continueWorkflowNavigation"
                text: "继续编辑"
                onClicked: {
                    window.clearWorkflowNavigationRequest()
                    workflowDraftNavigation.close()
                }
            }
            Item { Layout.fillWidth: true }
            ZDButton {
                objectName: "discardWorkflowDraftAndNavigate"
                text: "放弃草稿并继续"
                highlighted: true
                onClicked: {
                    if (!workflowBridge.cancelDraft())
                        return
                    workflowDraftNavigation.close()
                    Qt.callLater(window.resumeWorkflowNavigation)
                }
            }
        }
    }

    ZDDialog {
        id: workflowPendingNavigation
        objectName: "workflowPendingNavigationDialog"
        modal: true
        focus: true
        title: "工作流预览仍待处理"
        standardButtons: Dialog.NoButton
        closePolicy: Popup.NoAutoClose
        width: Math.min(window.width - 40, 520)
        anchors.centerIn: Overlay.overlay
        contentItem: Label {
            text: "请返回待确认预览，或明确取消该预览。取消后若仍有未保存草稿，还需要单独决定草稿去留。"
            color: Theme.Palette.textBody
            wrapMode: Text.Wrap
        }
        footer: RowLayout {
            ZDButton {
                objectName: "returnToWorkflowPreview"
                text: "返回预览"
                onClicked: {
                    window.clearWorkflowNavigationRequest()
                    workflowPendingNavigation.close()
                }
            }
            Item { Layout.fillWidth: true }
            ZDButton {
                objectName: "cancelWorkflowPreviewAndNavigate"
                text: "取消预览并继续"
                highlighted: true
                onClicked: {
                    if (!window.cancelWorkflowPendingForSafety())
                        return
                    workflowPendingNavigation.close()
                    Qt.callLater(window.resumeWorkflowNavigation)
                }
            }
        }
    }

    ZDDialog {
        id: workflowUnknownNavigation
        objectName: "workflowUnknownNavigationDialog"
        modal: true
        focus: true
        title: "工作流结果待核验"
        standardButtons: Dialog.NoButton
        closePolicy: Popup.NoAutoClose
        width: Math.min(window.width - 40, 520)
        anchors.centerIn: Overlay.overlay
        contentItem: Label {
            text: workflowBridge ? window.displayCloseGuardMessage(workflowBridge.closePrompt)
                                  : "工作流结果尚未核对；请先刷新核对，当前操作保护仍有效。"
            color: Theme.Palette.warningText
            wrapMode: Text.Wrap
        }
        footer: RowLayout {
            ZDButton {
                objectName: "keepWorkflowForReview"
                text: "留在工作流页"
                onClicked: {
                    window.clearWorkflowNavigationRequest()
                    workflowUnknownNavigation.close()
                }
            }
            Item { Layout.fillWidth: true }
            ZDButton {
                objectName: "reviewWorkflowAndNavigate"
                text: "刷新核对后继续"
                highlighted: true
                onClicked: {
                    if (!workflowBridge.reviewUnresolved())
                        return
                    workflowUnknownNavigation.close()
                    Qt.callLater(window.resumeWorkflowNavigation)
                }
            }
        }
    }

    ZDDialog {
        id: workflowRunCloseDialog
        objectName: "workflowRunCloseDialog"
        modal: true
        focus: true
        title: "工作流仍未结束"
        standardButtons: Dialog.NoButton
        closePolicy: Popup.NoAutoClose
        width: Math.min(window.width - 40, 520)
        anchors.centerIn: Overlay.overlay
        contentItem: Label {
            text: workflowBridge
                  ? window.displayCloseGuardMessage(workflowBridge.closePrompt) + " 当前状态：" + window.displayRunState(workflowBridge.currentRunState) + "。"
                  : "工作流仍在运行；当前数据保持打开。"
            color: Theme.Palette.warningText
            wrapMode: Text.Wrap
        }
        footer: RowLayout {
            ZDButton { text: "留在窗口等待"; onClicked: workflowRunCloseDialog.close() }
            Item { Layout.fillWidth: true }
            ZDButton {
                objectName: "cancelWorkflowRunBeforeClose"
                text: "取消"
                enabled: workflowBridge && workflowBridge.currentRunId.length > 0 && !workflowBridge.runnerBusy
                onClicked: workflowBridge.cancelRun(workflowBridge.currentRunId)
            }
            ZDButton {
                objectName: "closeAfterWorkflowRun"
                text: "运行结束后关闭"
                enabled: workflowBridge && !workflowBridge.hasActiveRun && !workflowBridge.unresolved
                onClicked: {
                    workflowRunCloseDialog.close()
                    Qt.callLater(function() { window.close() })
                }
            }
        }
    }

    ZDDialog {
        id: workflowPendingCloseDialog
        objectName: "workflowPendingCloseDialog"
        modal: true
        focus: true
        title: "工作流预览仍待处理"
        standardButtons: Dialog.NoButton
        closePolicy: Popup.NoAutoClose
        width: Math.min(window.width - 40, 520)
        anchors.centerIn: Overlay.overlay
        contentItem: Label {
            text: "关闭前必须返回预览，或明确取消待确认操作。取消预览不会保存配置；未保存草稿会另外询问。"
            color: Theme.Palette.textBody
            wrapMode: Text.Wrap
        }
        footer: RowLayout {
            ZDButton {
                objectName: "returnToWorkflowPreviewClose"
                text: "返回预览"
                onClicked: workflowPendingCloseDialog.close()
            }
            Item { Layout.fillWidth: true }
            ZDButton {
                objectName: "cancelWorkflowPreviewAndClose"
                text: "取消预览并继续关闭"
                highlighted: true
                onClicked: {
                    if (!window.cancelWorkflowPendingForSafety())
                        return
                    workflowPendingCloseDialog.close()
                    Qt.callLater(function() { window.close() })
                }
            }
        }
    }

    ZDDialog {
        id: workflowDraftCloseDialog
        objectName: "workflowDraftCloseDialog"
        modal: true
        focus: true
        title: "工作流草稿尚未保存"
        standardButtons: Dialog.NoButton
        closePolicy: Popup.NoAutoClose
        width: Math.min(window.width - 40, 500)
        anchors.centerIn: Overlay.overlay
        contentItem: Label {
            text: "关闭应用会放弃本次未保存的工作流草稿。请选择继续编辑，或明确放弃草稿并关闭。"
            color: Theme.Palette.textBody
            wrapMode: Text.Wrap
        }
        footer: RowLayout {
            ZDButton {
                objectName: "continueWorkflowClose"
                text: "继续编辑"
                onClicked: workflowDraftCloseDialog.close()
            }
            Item { Layout.fillWidth: true }
            ZDButton {
                objectName: "discardWorkflowDraftAndClose"
                text: "放弃草稿并关闭"
                highlighted: true
                onClicked: {
                    if (!workflowBridge.cancelDraft())
                        return
                    workflowDraftCloseDialog.close()
                    Qt.callLater(function() { window.close() })
                }
            }
        }
    }

    ZDDialog {
        id: unresolvedLabClose
        objectName: "unresolvedLabCloseDialog"
        modal: true
        focus: true
        dim: true
        title: "仍有任务需要核查"
        standardButtons: Dialog.NoButton
        closePolicy: Popup.CloseOnEscape
        width: Math.min(window.width - 40, 540)
        anchors.centerIn: Overlay.overlay
        contentItem: ColumnLayout {
            spacing: 10
            Label {
                objectName: "unresolvedLabCloseNotice"
                text: window.displayCloseGuardMessage(
                    window.automationBridge && window.automationBridge.unresolved ? window.automationBridge.manualStatus
                    : (executionLabBridge && executionLabBridge.enabled ? executionLabBridge.closePrompt
                      : (launchPreviewBridge && launchPreviewBridge.enabled ? launchPreviewBridge.closePrompt
                      : (windowSwitchBridge && windowSwitchBridge.enabled ? windowSwitchBridge.closePrompt
                          : (window.knowledgeBridge && window.knowledgeBridge.unresolved ? window.knowledgeBridge.closePrompt
                              : (window.skillBridge && window.skillBridge.unresolved ? window.skillBridge.closePrompt
                                  : (window.workflowBridge && window.workflowBridge.unresolved ? window.workflowBridge.closePrompt : "")))))))
                color: Theme.Palette.warningText
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
            Label {
                text: (window.knowledgeBridge && window.knowledgeBridge.unresolved)
                    || (window.skillBridge && window.skillBridge.unresolved)
                    || (window.automationBridge && window.automationBridge.unresolved)
                    || (window.workflowBridge && window.workflowBridge.unresolved)
                    ? (window.productSession
                        ? "操作结果尚未核对，现有本地数据不会被强制丢弃；请先刷新核对，关闭保护仍有效。"
                        : "未核验的临时数据不会被强制丢弃；请完成刷新核对后再关闭。")
                    : (window.productSession
                        ? "确认后将放弃本次未保存的编辑，不影响已有本地数据。"
                        : "确认后将结束本次临时会话并清理临时记录；无法恢复其中尚未保存的数据。")
                color: Theme.Palette.textMuted
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
        }
        footer: RowLayout {
            ZDButton {
                objectName: "retryLabCloseVerification"
                text: window.knowledgeBridge && window.knowledgeBridge.busy
                    ? "等待资料操作结束" : "刷新核对状态"
                enabled: !(window.knowledgeBridge && window.knowledgeBridge.busy)
                onClicked: {
                    if (window.skillBridge && window.skillBridge.unresolved)
                        window.skillBridge.verifyUnknown()
                    if (window.workflowBridge && window.workflowBridge.unresolved)
                        window.workflowBridge.reviewUnresolved()
                    if (window.automationBridge && window.automationBridge.unresolved)
                        window.automationBridge.reviewUnresolved()
                    const allowed = window.prepareAllLabClose()
                    if (allowed) {
                        closeAuthorizedByLab = true
                        unresolvedLabClose.close()
                        Qt.callLater(function() { window.close() })
                    }
                }
            }
            Item { Layout.fillWidth: true }
            ZDButton {
                objectName: "abandonLabRecordAndClose"
                text: window.knowledgeBridge && window.knowledgeBridge.busy
                    ? "等待资料操作结束" : "确认放弃并退出"
                highlighted: true
                enabled: !(window.knowledgeBridge && window.knowledgeBridge.busy)
                    && !(window.skillBridge && window.skillBridge.unresolved)
                    && !(window.automationBridge && window.automationBridge.unresolved)
                    && !(window.workflowBridge && window.workflowBridge.unresolved)
                onClicked: {
                    const accepted = window.confirmAllLabAbandon()
                    if (accepted) {
                        closeAuthorizedByLab = true
                        unresolvedLabClose.close()
                        Qt.callLater(function() { window.close() })
                    }
                }
            }
        }
    }

    ZDDialog {
        id: automationNavigationGuardDialog
        objectName: "automationNavigationGuardDialog"
        modal: true
        focus: true
        closePolicy: Popup.NoAutoClose
        title: "自动化操作尚未结束"
        width: Math.min(window.width - 40, 520)
        anchors.centerIn: Overlay.overlay
        contentItem: Label {
            text: window.automationBridge ? ProductText.statusMessage(window.automationBridge.status) : "自动化状态需要核对。"
            color: Theme.Palette.warningText
            wrapMode: Text.Wrap
        }
        footer: RowLayout {
            ZDButton { text: "留在当前页面"; onClicked: automationNavigationGuardDialog.close() }
            Item { Layout.fillWidth: true }
            ZDButton {
                visible: window.automationBridge && window.automationBridge.hasPending
                text: "取消预览并离开"
                onClicked: {
                    if (!window.cancelAutomationPending())
                        return
                    automationNavigationGuardDialog.close()
                    Qt.callLater(window.resumeAutomationNavigation)
                }
            }
            ZDButton {
                visible: window.automationBridge && window.automationBridge.dirty
                    && !window.automationBridge.hasPending
                text: "放弃草稿并离开"
                onClicked: {
                    if (!window.automationBridge.cancelDraft())
                        return
                    automationNavigationGuardDialog.close()
                    Qt.callLater(window.resumeAutomationNavigation)
                }
            }
            ZDButton {
                visible: window.automationBridge && window.automationBridge.unresolved
                text: "刷新核对"
                onClicked: {
                    if (!window.automationBridge.reviewUnresolved())
                        return
                    automationNavigationGuardDialog.close()
                    Qt.callLater(window.resumeAutomationNavigation)
                }
            }
        }
    }

    ZDDialog {
        id: automationPendingCloseDialog
        objectName: "automationPendingCloseDialog"
        modal: true
        focus: true
        closePolicy: Popup.NoAutoClose
        title: "自动化确认尚未处理"
        width: Math.min(window.width - 40, 520)
        anchors.centerIn: Overlay.overlay
        contentItem: Label {
            text: "请明确取消当前确认。取消保存或授权预览不会写入；取消手动运行预览不会创建工作流运行记录。"
            color: Theme.Palette.textBody
            wrapMode: Text.Wrap
        }
        footer: RowLayout {
            ZDButton { text: "继续编辑"; onClicked: automationPendingCloseDialog.close() }
            Item { Layout.fillWidth: true }
            ZDButton {
                text: "取消确认并退出"
                onClicked: {
                    if (!window.cancelAutomationPending())
                        return
                    automationPendingCloseDialog.close()
                    Qt.callLater(function() { window.close() })
                }
            }
        }
    }

    ZDDialog {
        id: automationDraftCloseDialog
        objectName: "automationDraftCloseDialog"
        modal: true
        focus: true
        closePolicy: Popup.NoAutoClose
        title: "自动化规则草稿尚未保存"
        width: Math.min(window.width - 40, 500)
        anchors.centerIn: Overlay.overlay
        contentItem: Label {
            text: "退出会放弃本次未保存的规则和动作内容。请选择继续编辑，或明确放弃草稿并退出。"
            color: Theme.Palette.textBody
            wrapMode: Text.Wrap
        }
        footer: RowLayout {
            ZDButton { text: "继续编辑"; onClicked: automationDraftCloseDialog.close() }
            Item { Layout.fillWidth: true }
            ZDButton {
                text: "放弃草稿并退出"
                onClicked: {
                    if (!window.automationBridge.cancelDraft())
                        return
                    automationDraftCloseDialog.close()
                    Qt.callLater(function() { window.close() })
                }
            }
        }
    }

    ZDDialog {
        id: automationRunCloseDialog
        objectName: "automationRunCloseDialog"
        modal: true
        focus: true
        closePolicy: Popup.NoAutoClose
        title: "手动运行仍待处理"
        width: Math.min(window.width - 40, 520)
        anchors.centerIn: Overlay.overlay
        contentItem: Label {
            text: window.automationBridge
                ? "运行状态：" + window.displayRunState(window.automationBridge.currentRunState)
                    + "。当前数据仍受保护；不会强制结束或删除排队任务。"
                : "运行状态待核对。"
            color: Theme.Palette.warningText
            wrapMode: Text.Wrap
        }
        footer: RowLayout {
            ZDButton { text: "留在窗口"; onClicked: automationRunCloseDialog.close() }
            ZDButton {
                visible: window.automationBridge && window.automationBridge.currentRunState === "queued"
                text: "关闭总开关并跳过排队项…"
                onClicked: window.openAutomationStopForExit()
            }
        }
    }

    ZDDialog {
        id: automationDisableCloseConfirm
        objectName: "automationDisableCloseConfirm"
        modal: true
        focus: true
        closePolicy: Popup.NoAutoClose
        title: "确认关闭自动化总开关"
        width: Math.min(window.width - 40, 520)
        anchors.centerIn: Overlay.overlay
        contentItem: Label {
            text: "将关闭自动化总开关，并按现有规则跳过尚未开始的排队项目。此操作不会执行动作；确认后才会继续退出。"
            color: Theme.Palette.textBody
            wrapMode: Text.Wrap
        }
        footer: RowLayout {
            ZDButton { text: "返回"; onClicked: automationDisableCloseConfirm.close() }
            Item { Layout.fillWidth: true }
            ZDButton {
                text: "明确关闭并继续退出"
                onClicked: {
                    if (!window.automationBridge.confirmIntent(window.automationCloseIntentToken))
                        return
                    window.automationCloseIntentToken = ""
                    automationDisableCloseConfirm.close()
                    automationRunCloseDialog.close()
                    Qt.callLater(function() { window.close() })
                }
            }
        }
    }

    RowLayout {
        anchors.fill: parent
        spacing: 0
        Sidebar {
            objectName: "appSidebar"
            compact: window.width < 1000
            Layout.preferredWidth: Theme.Metrics.sidebarWidth(window.width, Theme.Palette.compactDensity)
            Layout.fillHeight: true
            currentPage: window.shellUiCurrentPage
            modeLabel: window.shellUiModeLabel
            modeNotice: window.shellUiSidebarModeNotice
            onNavigate: function(route) { window.requestNavigate(route) }
        }
        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 0
            TopBar {
                Layout.fillWidth: true
                currentPage: window.shellUiCurrentPage
                sessionLabel: window.shellUiModeLabel
                sessionDetails: window.shellUiSessionDetails
                onOpenSearch: window.openCommandPalette()
            }
            StatusNotice {
                objectName: "shutdownResourceNotice"
                visible: window.shutdownStatus.length > 0
                Layout.fillWidth: true
                Layout.leftMargin: 12
                Layout.rightMargin: 12
                Layout.topMargin: 8
                warning: true
                text: window.displayCloseGuardMessage(window.shutdownStatus)
            }
            Item {
                id: pageViewport
                Layout.fillWidth: true
                Layout.fillHeight: true
                Loader {
                    id: pageLoader
                    objectName: "pageLoader"
                    active: !window.closingAfterGuards
                    anchors.top: parent.top
                    anchors.bottom: parent.bottom
                    anchors.horizontalCenter: parent.horizontalCenter
                    width: Math.min(parent.width, 1500)
                    sourceComponent: {
                        if (window.closingAfterGuards || !window.shellAvailable) return null
                        if (window.shellUiCurrentPage === "home") return homeComponent
                        if (window.shellUiCurrentPage === "workspace") return workspaceComponent
                        if (window.shellUiCurrentPage === "files") return filesComponent
                        if (window.shellUiCurrentPage === "settings") return settingsComponent
                        if (window.shellUiCurrentPage === "device") return deviceComponent
                        if (window.shellUiCurrentPage === "apps") return appsComponent
                        if (window.shellUiCurrentPage === "running-windows") return windowSwitchComponent
                        if (window.shellUiCurrentPage === "personal-knowledge") return knowledgeComponent
                        if (window.shellUiCurrentPage === "personal-skills") return skillComponent
                        if (window.shellUiCurrentPage === "automation") return automationComponent
                        if (window.shellUiCurrentPage === "workflow-center") return workflowCenterComponent
                        if (window.shellUiCurrentPage === "coordination") return coordinationComponent
                        if (window.shellUiCurrentPage === "quick-control") return quickControlComponent
                        if (window.shellUiCurrentPage === "skills-catalog") return skillsCatalogComponent
                        if (window.shellUiCurrentPage === "clipboard") return clipboardComponent
                        if (window.shellUiCurrentPage === "favorites") return favoritesComponent
                        return allComponent
                    }
                    onLoaded: {
                        if (window.closingAfterGuards || !window.shellAvailable)
                            return
                        const currentPage = window.shellUiCurrentPage
                        if (window.pendingPageSectionRoute === currentPage
                                && window.pendingPageSection.length > 0 && item) {
                            if (item.selectSection)
                                item.selectSection(window.pendingPageSection)
                            else if (currentPage === "settings" && item.selectCategory)
                                item.selectCategory(window.pendingPageSection)
                            window.pendingPageSectionRoute = ""
                            window.pendingPageSection = ""
                        }
                        window.syncDevicePageLifecycle()
                        if (typeof appCatalog !== "undefined")
                            appCatalog.setPageActive(currentPage === "apps")
                        if (typeof appLaunchPreview !== "undefined")
                            appLaunchPreview.setPageActive(currentPage === "apps")
                        if (typeof appExecution !== "undefined")
                            appExecution.setPageActive(currentPage === "apps")
                        window.syncWindowPageLifecycle()
                        Qt.callLater(window.finishPendingCoordinationTarget)
                        Qt.callLater(window.finishPendingWorkspaceClipboardPreset)
                    }
                }
            }
        }
    }

    Component { id: homeComponent; HomePage {
        onNavigate: function(route) { window.requestNavigate(route) }
        onNavigateFavorite: function(route, kind, token) {
            window.openFavoriteTarget(route, kind, token)
        }
    } }
    Component {
        id: workspaceComponent
        Loader {
            sourceComponent: workspaceCoreState.enabled ? coreWorkspacePage : syntheticWorkspacePage
        }
    }
    Component { id: syntheticWorkspacePage; WorkspacePage {} }
    Component { id: coreWorkspacePage; WorkspaceCorePage {
        onOpenAssociatedFavorite: function(route, kind, token) {
            window.openFavoriteTarget(route, kind, token)
        }
        onApplyAssociatedClipboardPreset: function(presetId, workspaceId) {
            window.openWorkspaceClipboardPreset(presetId, workspaceId)
        }
        onOpenAssociatedShortcut: function(commandId, workspaceId) {
            window.openWorkspaceShortcut(commandId, workspaceId)
        }
    } }
    Component { id: filesComponent; FilesPage {} }
    Component { id: settingsComponent; SettingsPage {} }
    Component { id: deviceComponent; DevicePage {} }
    Component { id: appsComponent; AppsPage { onNavigate: function(route) { window.requestNavigate(route) } } }
    Component { id: windowSwitchComponent; WindowSwitchPage {} }
    Component { id: knowledgeComponent; PersonalKnowledgePage {} }
    Component { id: skillComponent; PersonalSkillsPage {} }
    Component { id: automationComponent; AutomationPage { onNavigate: function(route) { window.requestNavigate(route) } } }
    Component { id: workflowCenterComponent; WorkflowCenterPage { onNavigate: function(route) { window.requestNavigate(route) } } }
    Component { id: coordinationComponent; CoordinationPage {
        onNavigate: function(route) { window.requestNavigate(route) }
        onNavigateTarget: function(route, targetId, targetType, runId, section) {
            window.openCoordinationTarget(route, targetId, targetType, runId, section)
        }
    } }
    Component { id: quickControlComponent; QuickControlPage {
        onNavigate: function(route) { window.requestNavigate(route) }
        onOpenCommands: window.openCommandPalette()
    } }
    Component { id: skillsCatalogComponent; SkillsCatalogPage { onNavigate: function(route) { window.requestNavigate(route) } } }
    Component { id: clipboardComponent; ClipboardPage { onNavigate: function(route) { window.requestNavigate(route) } } }
    Component { id: favoritesComponent; FavoritesPage {
        onNavigate: function(route) { window.requestNavigate(route) }
        onNavigateTarget: function(route, kind, token) { window.openFavoriteTarget(route, kind, token) }
    } }
    Component { id: allComponent; AllFeaturesPage {
        onOpenFeature: function(route) { window.requestNavigate(route) }
        onOpenFeatureSection: function(route, section) { window.requestPageSection(route, section) }
        onOpenSettingsCategory: function(category) { window.requestSettingsCategory(category) }
        onOpenSkills: window.requestNavigate("personal-skills")
        onOpenCommands: window.openCommandPalette()
    } }

    Shortcut {
        objectName: "commandPaletteShortcut"
        sequences: (typeof preferences !== "undefined" && preferences
                    && preferences.openPaletteShortcutSequences)
            ? preferences.openPaletteShortcutSequences : ["Ctrl+K"]
        context: Qt.ApplicationShortcut
        enabled: !window.closingAfterGuards
        onActivated: window.openCommandPalette()
    }
    Shortcut {
        objectName: "commandPaletteEscapeShortcut"
        sequence: (typeof preferences !== "undefined" && preferences)
            ? preferences.closePaletteShortcut : "Escape"
        context: Qt.ApplicationShortcut
        enabled: !window.closingAfterGuards && commandNavigationBridge.paletteOpen
        onActivated: commandNavigationBridge.closePalette()
    }
    Shortcut {
        objectName: "quickControlShortcut"
        sequence: "Ctrl+Shift+Space"
        context: Qt.ApplicationShortcut
        enabled: !window.closingAfterGuards && !commandNavigationBridge.paletteOpen
        onActivated: window.requestNavigate("quick-control")
    }

    Popup {
        id: commandPalette
        objectName: "commandPalette"
        readonly property int visibleResultRows: Math.min(commandNavigationBridge.resultCount, 5)
        parent: Overlay.overlay
        anchors.centerIn: Overlay.overlay
        width: Math.min(window.width - 32, 640)
        height: Math.min(window.height - 48, Math.min(480,
            Theme.Metrics.dialogInset * 2 + 44 + 22
            + (commandNavigationBridge.resultCount > 0
                ? commandPalette.visibleResultRows * 51 - 7 : 58)
            + (commandNavigationBridge.catalogNotice.length > 0 ? 36 : 0) + 44))
        modal: true
        focus: true
        dim: true
        visible: !window.closingAfterGuards && commandNavigationBridge.paletteOpen
        closePolicy: Popup.NoAutoClose
        onOpened: {
            if (commandNavigationBridge.enabled) {
                commandSearchInput.forceActiveFocus()
                commandSearchInput.selectAll()
            }
        }
        onClosed: window.restoreCommandPaletteFocus()
        background: Rectangle {
            radius: 16
            color: Theme.Palette.surface
            border.color: Theme.Palette.border
            border.width: 1
        }

        contentItem: ColumnLayout {
            anchors.fill: parent
            anchors.margins: Theme.Metrics.dialogInset
            spacing: Theme.Metrics.space2

            RowLayout {
                Layout.fillWidth: true
                spacing: 8
                ZDTextField {
                    id: commandSearchInput
                    objectName: "commandSearchInput"
                    Layout.fillWidth: true
                    Layout.preferredHeight: 44
                    Accessible.name: "搜索页面、功能或工作空间"
                    enabled: commandNavigationBridge.enabled
                    text: commandNavigationBridge.query
                    placeholderText: "搜索功能、页面或已登记对象"
                    selectByMouse: true
                    onTextEdited: {
                        commandNavigationBridge.updateQuery(text)
                        // Only page navigation may be selected automatically. The
                        // existing confirmation and navigation guards still run.
                        const results = commandNavigationBridge.results
                        if (commandNavigationBridge.selectedIndex < 0 && results.length > 0) {
                            // Exclude dialogs, previews and action entries even when
                            // their destination happens to be a page.
                            const pageIds = ["home", "navigation", "files", "device-profile",
                                "running-windows", "skills-apps-tasks", "personal-knowledge",
                                "personal-skills", "settings"]
                            for (let index = 0; index < results.length; ++index) {
                                const item = results[index]
                                if (item.target_type === "ui_feature" && item.catalog_enabled
                                        && !item.feature_section && pageIds.indexOf(item.target_id) >= 0) {
                                    commandNavigationBridge.selectResult(index)
                                    break
                                }
                            }
                        }
                    }
                    Keys.onPressed: function(event) {
                        if (!commandNavigationBridge.enabled)
                            return
                        if (event.key === Qt.Key_Down) {
                            commandNavigationBridge.moveSelection(1)
                            event.accepted = true
                        } else if (event.key === Qt.Key_Up) {
                            commandNavigationBridge.moveSelection(-1)
                            event.accepted = true
                        } else if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter) {
                            commandNavigationBridge.confirmSelection()
                            event.accepted = true
                        }
                    }
                }
                ZDButton {
                    objectName: "commandPaletteCloseButton"
                    text: "×"
                    tone: "quiet"
                    Accessible.name: "关闭命令面板"
                    Layout.preferredWidth: 32
                    Layout.preferredHeight: 32
                    contentItem: Text {
                        text: "×"
                        color: Theme.Palette.textPrimary
                        font.family: Theme.Palette.fontFamily
                        font.pixelSize: 22
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                    }
                    onClicked: commandNavigationBridge.closePalette()
                }
            }

            Label {
                objectName: "commandResultSummary"
                visible: true
                text: commandNavigationBridge.enabled
                    ? ProductText.statusMessage(commandNavigationBridge.status)
                    : "当前会话未连接命令目录；关闭面板不会影响任何业务数据。"
                color: Theme.Palette.textMuted
                font.pixelSize: 11
                wrapMode: Text.NoWrap
                elide: Text.ElideRight
                Layout.fillWidth: true
            }
            Label {
                objectName: "commandCatalogNotice"
                visible: commandNavigationBridge.enabled && commandNavigationBridge.catalogNotice.length > 0
                text: ProductText.statusMessage(commandNavigationBridge.catalogNotice)
                color: Theme.Palette.warningMuted
                font.pixelSize: 10
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }

            Item {
                Layout.fillWidth: true
                Layout.fillHeight: false
                Layout.preferredHeight: 58
                visible: commandNavigationBridge.enabled && commandNavigationBridge.resultCount === 0
                Label {
                    anchors.centerIn: parent
                    width: Math.min(parent.width - 24, 520)
                    horizontalAlignment: Text.AlignHCenter
                    text: commandNavigationBridge.enabled
                        ? (commandNavigationBridge.query.trim().length === 0
                            ? "输入关键词开始查找。空查询不会扫描文件或列出真实内容。"
                            : "没有匹配结果；可以调整关键词后重试。")
                        : ProductText.statusMessage(commandNavigationBridge.status)
                    color: Theme.Palette.textSubtle
                    font.pixelSize: 12
                    wrapMode: Text.Wrap
                }
            }

            ListView {
                id: commandResults
                objectName: "commandResultList"
                visible: commandNavigationBridge.resultCount > 0
                Layout.fillWidth: true
                Layout.fillHeight: false
                Layout.preferredHeight: Math.max(0, commandPalette.visibleResultRows * 51 - 7)
                clip: true
                spacing: 7
                model: commandNavigationBridge.results
                currentIndex: commandNavigationBridge.selectedIndex
                onCurrentIndexChanged: {
                    if (currentIndex >= 0)
                        positionViewAtIndex(currentIndex, ListView.Contain)
                }
                delegate: ZDButton {
                    required property var modelData
                    required property int index
                    objectName: "commandResult_" + index
                    width: commandResults.width
                    height: 44
                    highlighted: index === commandNavigationBridge.selectedIndex
                    Accessible.name: modelData.name
                    Accessible.description: ProductText.statusMessage(modelData.module) + "；"
                        + ProductText.statusMessage(modelData.purpose) + "；"
                        + ProductText.statusMessage(modelData.availability)
                    contentItem: RowLayout {
                        spacing: 8
                        Label {
                            text: modelData.name
                            color: Theme.Palette.textPrimary
                            font.pixelSize: Theme.Metrics.bodyText
                            font.weight: Font.DemiBold
                            elide: Text.ElideRight
                            Layout.fillWidth: true
                        }
                        Label {
                            Layout.preferredWidth: 110
                            text: modelData.module + (modelData.is_workspace
                                  ? " · v" + modelData.version : "")
                            color: Theme.Palette.dataSecondary
                            font.pixelSize: Theme.Metrics.metadataText
                            elide: Text.ElideRight
                        }
                        Label {
                            Layout.preferredWidth: 124
                            text: modelData.catalog_enabled ? "可查看" : "当前受限"
                            color: modelData.catalog_enabled
                                ? Theme.Palette.infoText : Theme.Palette.warningText
                            font.pixelSize: Theme.Metrics.metadataText
                            elide: Text.ElideRight
                        }
                        Label {
                            text: modelData.selection_label
                            color: modelData.is_workspace
                                ? Theme.Palette.accentText : Theme.Palette.textSubtle
                            font.pixelSize: Theme.Metrics.metadataText
                        }
                    }
                    background: Rectangle {
                        radius: 10
                        color: index === commandNavigationBridge.selectedIndex
                            ? Theme.Palette.surfaceAccentSoft
                            : (parent.hovered ? Theme.Palette.surfaceHover : Theme.Palette.surfaceSoft)
                        border.color: index === commandNavigationBridge.selectedIndex
                            ? Theme.Palette.borderAccent : Theme.Palette.borderSubtle
                        border.width: 1
                    }
                    onClicked: {
                        commandNavigationBridge.selectResult(index)
                    }
                }
            }

            Label {
                objectName: "commandPaletteModeNotice"
                text: commandNavigationBridge.enabled
                    ? "↑↓ 选择 · Enter 打开所选项 · Esc 关闭"
                    : "目录未连接 · 不执行 · Esc 关闭"
                color: Theme.Palette.textSubtle
                font.pixelSize: Theme.Metrics.metadataText
                horizontalAlignment: Text.AlignHCenter
                elide: Text.ElideRight
                Layout.fillWidth: true
            }
        }
    }
}

