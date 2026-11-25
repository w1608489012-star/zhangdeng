import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"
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
    title: "掌灯 V2 · UI施工候选"
    color: Theme.Palette.window
    font.family: "Microsoft YaHei"
    property var focusBeforeCommandPalette: null
    property bool closeAuthorizedByLab: false
    property var executionLabBridge: (typeof appExecution !== "undefined" && appExecution !== null) ? appExecution : null
    property var launchPreviewBridge: (typeof appLaunchPreview !== "undefined" && appLaunchPreview !== null) ? appLaunchPreview : null
    property var windowSwitchBridge: (typeof windowSwitchLab !== "undefined" && windowSwitchLab !== null) ? windowSwitchLab : null
    property var knowledgeBridge: (typeof personalKnowledge !== "undefined" && personalKnowledge !== null) ? personalKnowledge : null
    property var skillBridge: (typeof personalSkills !== "undefined" && personalSkills !== null) ? personalSkills : null
    property var automationBridge: (typeof automationRules !== "undefined" && automationRules !== null) ? automationRules : null
    property var workflowBridge: (typeof workflowCenter !== "undefined" && workflowCenter !== null) ? workflowCenter : null
    property var workspaceExecutionBridge: (typeof workspaceExecution !== "undefined" && workspaceExecution !== null) ? workspaceExecution : null
    property string lastPageSeen: ""
    property string pendingKnowledgeRoute: ""
    property bool pendingKnowledgeClose: false
    property string pendingPageSectionRoute: ""
    property string pendingPageSection: ""
    property string pendingWorkflowRoute: ""
    property string pendingAutomationRoute: ""
    property string automationCloseIntentToken: ""
    property string pendingFavoriteRoute: ""
    property string pendingFavoriteToken: ""
    property string pendingCoordinationRoute: ""
    property bool pendingCoordinationClose: false
    property var pendingCoordinationTarget: null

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
        if (typeof deviceCore04 !== "undefined")
            deviceCore04.setPageActive(false)
    }

    function requestNavigate(route) {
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
        if (commandNav && commandNav.blockedNavigationAction.length > 0)
            commandNav.resumeBlockedNavigation()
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

    function openCoordinationTarget(route, targetId, tar