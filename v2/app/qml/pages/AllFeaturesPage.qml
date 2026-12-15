import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../theme" as Theme
import "FeatureCatalog.js" as FeatureCatalog

Item {
    Accessible.role: Accessible.Grouping
    Accessible.name: "全部工具"
    id: root
    objectName: "allFeaturesPage"
    signal openFeature(string route)
    signal openFeatureSection(string route, string section)
    signal openSettingsCategory(string category)
    signal openSkills()
    signal openCommands()

    readonly property var catalogGroups: FeatureCatalog.groups
    property string filterQuery: ""
    property string selectedGroupKey: ""
    readonly property var visibleCatalogGroups: root.filteredCatalogGroups()
    property var selectedUnavailableFeature: null

    function filteredCatalogGroups() {
        const query = String(root.filterQuery || "").trim().toLowerCase()
        return root.catalogGroups.map(function(group) {
            const items = group.items.filter(function(feature) {
                const haystack = String(feature.label || "") + " " + String(feature.kind || "")
                    + " " + String(feature.detail || "") + " " + String(feature.route || "")
                    + " " + String(feature.settingsCategory || "")
                return (!query || haystack.toLowerCase().indexOf(query) >= 0)
                    && (!root.selectedGroupKey || group.key === root.selectedGroupKey)
            })
            return ({ key: group.key, title: group.title, subtitle: group.subtitle, items: items })
        }).filter(function(group) { return group.items.length > 0 })
    }

    function capabilityLabel(name) {
        if (name === "workspace") return "工作空间会话"
        if (name === "plan") return "启动前计划服务"
        if (name === "file-search") return "只读文件搜索"
        if (name === "file-rename-preview") return "文件预览服务"
        if (name === "file-history") return "文件任务历史"
        if (name === "device" || name === "device-history" || name === "device-report") return "设备服务"
        if (name === "apps") return "应用服务"
        if (name === "app-registration") return "应用登记服务"
        if (name === "windows") return "窗口服务"
        if (name === "knowledge") return "私人资料服务"
        if (name === "knowledge-index") return "私人资料索引服务"
        if (name === "skills") return "个人技能服务"
        if (name === "clipboard") return "剪贴板服务"
        if (name === "favorites") return "收藏服务"
        if (name === "automation") return "自动化服务"
        if (name === "workflow") return "工作流服务"
        if (name === "coordination") return "协调服务"
        if (name === "preferences") return "偏好服务"
        if (name === "shortcuts") return "快捷键偏好服务"
        if (name === "task-history") return "任务与权限记录服务"
        if (name === "associations") return "工作空间关联服务"
        if (name === "commands") return "快捷命令服务"
        return "当前会话"
    }

    function bridgeBooleanFact(bridge, propertyName) {
        if (bridge === undefined || bridge === null)
            return null
        try {
            const value = bridge[propertyName]
            return typeof value === "boolean" ? value : null
        } catch (error) {
            return null
        }
    }

    function bridgeConnectionState(bridge, propertyName) {
        if (bridge === undefined || bridge === null)
            return "disconnected"
        const enabled = root.bridgeBooleanFact(bridge, propertyName)
        if (enabled === null)
            return "unknown"
        return enabled ? "ready" : "disconnected"
    }

    function unresolvedFlag(bridge, propertyName) {
        const value = root.bridgeBooleanFact(bridge, propertyName)
        return value !== false
    }

    function bridgeString(bridge, propertyName, fallback) {
        if (bridge === undefined || bridge === null)
            return fallback
        try {
            const value = bridge[propertyName]
            return value === undefined || value === null ? fallback : String(value)
        } catch (error) {
            return fallback
        }
    }

    function bridgeValue(bridge, propertyName, fallback) {
        if (bridge === undefined || bridge === null)
            return fallback
        try {
            const value = bridge[propertyName]
            return value === undefined || value === null ? fallback : value
        } catch (error) {
            return fallback
        }
    }

    // This reports the connected service fact for the specific stable entry.
    // Object presence alone is never treated as an available capability.
    function serviceStateFor(feature) {
        const name = String(feature.capability || "")
        if (name === "session") {
            const bridge = typeof shell === "undefined" ? null : shell
            if (!bridge)
                return "disconnected"
            const mode = bridgeString(bridge, "sessionMode", "__unknown__")
            if (!mode || mode === "__unknown__") return "unknown"
            if (mode === "demo") return "demo"
            const validModes = ["product", "isolated_workspace", "isolated_planlab",
                "isolated_workspace_execution_lab", "isolated_workspace_user_app_lab",
                "isolated_persistent_app_workspace", "isolated_filelab", "isolated_devicelab",
                "isolated_applab", "isolated_app_execution_lab", "isolated_windowlab",
                "isolated_knowledgelab", "isolated_skilllab", "isolated_automationlab",
                "isolated_automation_manual_run_lab", "isolated_automation_once_schedule_lab",
                "isolated_workflowlab", "isolated_workflow_manual_run_lab"]
            return validModes.indexOf(mode) >= 0 ? "ready" : "unknown"
        }
        if (name === "commands") {
            const bridge = typeof commandNav === "undefined" ? null : commandNav
            const connection = bridgeConnectionState(bridge, "enabled")
            if (connection !== "ready") return connection
            const notice = bridgeString(bridge, "catalogNotice", "__unknown__")
            return notice === "__unknown__" || notice ? "unknown" : "ready"
        }
        if (name === "workspace") {
            const shellBridge = typeof shell === "undefined" ? null : shell
            if (!shellBridge) return "disconnected"
            const mode = bridgeString(shellBridge, "sessionMode", "__unknown__")
            if (!mode || mode === "__unknown__") return "unknown"
            if (mode === "demo")
                return "demo"
            if (mode && mode !== "product"
                    && ["isolated_workspace", "isolated_planlab", "isolated_workspace_execution_lab",
                        "isolated_workspace_user_app_lab", "isolated_persistent_app_workspace",
                        "isolated_filelab", "isolated_devicelab", "isolated_applab",
                        "isolated_app_execution_lab", "isolated_windowlab", "isolated_knowledgelab",
                        "isolated_skilllab", "isolated_automationlab", "isolated_automation_manual_run_lab",
                        "isolated_automation_once_schedule_lab", "isolated_workflowlab",
                        "isolated_workflow_manual_run_lab"].indexOf(mode) < 0)
                return "unknown"
            const bridge = typeof workspaceCore === "undefined" ? null : workspaceCore
            const connection = bridgeConnectionState(bridge, "enabled")
            if (connection !== "ready") return connection
            if (unresolvedFlag(bridge, "managementUnresolved")
                    || unresolvedFlag(bridge, "stale")) return "unknown"
            return "ready"
        }
        if (name === "clipboard") {
            const connection = bridgeConnectionState(
                typeof clipboardReader === "undefined" ? null : clipboardReader, "enabled")
            return connection
        }
        if (name === "favorites") {
            if (typeof favoritesStore === "undefined" || favoritesStore === null)
                return "disconnected"
            const code = bridgeString(favoritesStore, "statusCode", "unknown")
            if (code === "missing" || code === "loaded") return "ready"
            if (code === "path_unavailable") return "partial"
            if (["corrupt", "invalid_fields", "unsupported_version", "too_large",
                    "unreadable", "unsafe_existing_data", "save_failed"].indexOf(code) >= 0)
                return "failed"
            return "unknown"
        }
        if (name === "plan") {
            const bridge = typeof planPreview === "undefined" ? null : planPreview
            const connection = bridgeConnectionState(bridge, "enabled")
            if (connection !== "ready") return connection
            const lifecycle = bridgeString(bridge, "lifecycle", "unknown")
            if (lifecycle === "failed") return "failed"
            if (["unknown", "execution_unknown", "blocked", "stale"].indexOf(lifecycle) >= 0)
                return "unknown"
            if (lifecycle === "awaiting_authorization") return "authorization"
            if (lifecycle === "partial_cancelled") return "partial"
            return ["idle", "ready", "cancelled"].indexOf(lifecycle) >= 0 ? "ready" : "unknown"
        }
        if (name === "file-rename-preview") {
            const bridge = typeof fileRenamePreview === "undefined" ? null : fileRenamePreview
            const connection = bridgeConnectionState(bridge, "enabled")
            if (connection !== "ready") return connection
            const lifecycle = bridgeString(bridge, "lifecycle", "unknown")
            if (lifecycle === "failed") return "failed"
            if (["unknown", "conflict", "blocked"].indexOf(lifecycle) >= 0) return "unknown"
            if (["awaiting_authorization", "permission_denied"].indexOf(lifecycle) >= 0)
                return "authorization"
            return ["idle", "ready", "cancelled"].indexOf(lifecycle) >= 0 ? "ready" : "unknown"
        }
        if (name === "file-history") {
            const bridge = typeof fileTaskHistory === "undefined" ? null : fileTaskHistory
            const connection = bridgeConnectionState(bridge, "enabled")
            if (connection !== "ready") return connection
            const status = bridgeString(bridge, "status", "__unknown__")
            if (status === "__unknown__") return "unknown"
            if (status === "历史查看已关闭。") return "disconnected"
            if (status.indexOf("文件搜索正在进行") === 0) return "partial"
            if (["刷新可读取已登记目录", "刷新可读取本次临时会话",
                    "显示已登记目录最近", "已登记目录还没有可显示",
                    "显示本次临时会话最近", "本次临时会话还没有可显示",
                    "已重新读取所选任务", "已清除历史详情"].some(function(prefix) {
                        return status.indexOf(prefix) === 0
                    }))
                return "ready"
            return "unknown"
        }
        if (name === "file-search") {
            const bridge = typeof fileSearch === "undefined" ? null : fileSearch
            const connection = bridgeConnectionState(bridge, "enabled")
            if (connection !== "ready") return connection
            const lifecycle = bridgeString(bridge, "lifecycle", "unknown")
            if (lifecycle === "failed") return "failed"
            if (lifecycle === "unknown" || lifecycle === "unresolved") return "unknown"
            const authorized = bridgeBooleanFact(bridge, "selectedSearchAuthorized")
            if (authorized === false) return "authorization"
            if (authorized === null) return "unknown"
            if (["pending", "running", "cancelling"].indexOf(lifecycle) >= 0) return "partial"
            return ["idle", "permission_denied", "completed", "cancelled"].indexOf(lifecycle) >= 0
                ? (lifecycle === "permission_denied" ? "authorization" : "ready") : "unknown"
        }
        if (name === "device") {
            const connection = bridgeConnectionState(typeof shell === "undefined" ? null : shell,
                                                     "deviceEnabled")
            if (connection !== "ready") return connection
            const state = bridgeString(shell, "deviceState", "unknown")
            if (state === "failed") return "failed"
            if (state === "closed") return "disconnected"
            if (state === "paused") return "partial"
            return ["idle", "waiting", "monitoring"].indexOf(state) >= 0
                ? "ready" : "unknown"
        }
        if (name === "device-history") {
            const connection = bridgeConnectionState(typeof shell === "undefined" ? null : shell,
                                                     "deviceHistoryEnabled")
            if (connection !== "ready") return connection
            const state = bridgeString(shell, "deviceHistoryStatusCode", "unknown")
            if (state === "ready") return "ready"
            if (["not_loaded", "loading", "stale"].indexOf(state) >= 0) return "partial"
            if (state === "read_failed") return "failed"
            if (state === "disconnected") return "disconnected"
            return "unknown"
        }
        if (name === "device-report") {
            const bridge = typeof deviceCore04 === "undefined" ? null : deviceCore04
            const connection = bridgeConnectionState(bridge, "enabled")
            if (connection !== "ready") return connection
            const state = bridgeString(bridge, "state", "unknown")
            if (state === "failed") return "failed"
            if (["unknown", "blocked"].indexOf(state) >= 0) return "unknown"
            return ["idle", "running", "cancelling", "cancelled", "completed"].indexOf(state) >= 0
                ? "ready" : "unknown"
        }
        if (name === "windows")
            return bridgeConnectionState(typeof windowSwitchLab === "undefined" ? null : windowSwitchLab,
                                         "enabled")
        if (name === "apps") {
            const serviceStates = [
                bridgeConnectionState(typeof appCatalog === "undefined" ? null : appCatalog, "enabled"),
                bridgeConnectionState(typeof workspaceUserApplication === "undefined" ? null : workspaceUserApplication, "enabled"),
                bridgeConnectionState(typeof applicationDirectLaunch === "undefined" ? null : applicationDirectLaunch, "enabled"),
                bridgeConnectionState(typeof appLaunchPreview === "undefined" ? null : appLaunchPreview, "enabled"),
                bridgeConnectionState(typeof appExecution === "undefined" ? null : appExecution, "enabled")
            ]
            if (serviceStates.indexOf("unknown") >= 0) return "unknown"
            const count = serviceStates.filter(function(value) { return value === "ready" }).length
            const appBridge = typeof workspaceUserApplication === "undefined" ? null : workspaceUserApplication
            const directBridge = typeof applicationDirectLaunch === "undefined" ? null : applicationDirectLaunch
            const appUnresolved = bridgeBooleanFact(appBridge, "unresolved")
            const directUnresolved = bridgeBooleanFact(directBridge, "unresolved")
            if ((appBridge && appUnresolved === null) || (directBridge && directUnresolved === null))
                return "unknown"
            const unresolved = appUnresolved === true || directUnresolved === true
            const directState = bridgeString(
                directBridge,
                "state", "unknown")
            if (directState === "failed") return "failed"
            if (directState === "unknown") return "unknown"
            if (unresolved) return "unknown"
            return count === 0 ? "disconnected" : (count < 5 ? "partial" : "ready")
        }
        if (name === "app-registration") {
            const bridge = typeof workspaceUserApplication === "undefined"
                ? null : workspaceUserApplication
            const connection = bridgeConnectionState(bridge, "enabled")
            if (connection !== "ready") return connection
            return unresolvedFlag(bridge, "unresolved") ? "unknown" : "ready"
        }
        if (name === "skills-catalog") {
            const bridge = typeof skillCatalog === "undefined" ? null : skillCatalog
            const connection = bridgeConnectionState(bridge, "connected")
            if (connection !== "ready")
                return connection
            const shellBridge = typeof shell === "undefined" ? null : shell
            if (!shellBridge)
                return "unknown"
            const mode = bridgeString(shellBridge, "sessionMode", "__unknown__")
            if (!mode || mode === "unknown" || mode === "__unknown__")
                return "unknown"
            return mode === "demo" ? "demo" : "ready"
        }
        if (name === "task-history") {
            const bridge = typeof scenarioInsight === "undefined" ? null : scenarioInsight
            const connection = bridgeConnectionState(bridge, "enabled")
            if (connection !== "ready") return connection
            const error = bridgeString(bridge, "lastError", "__unknown__")
            return error === "__unknown__" || error ? "unknown" : "ready"
        }
        if (name === "knowledge") {
            if (typeof personalKnowledge === "undefined" || personalKnowledge === null)
                return "disconnected"
            const state = bridgeString(personalKnowledge, "state", "unknown")
            if (state === "error") return "failed"
            const unresolved = bridgeBooleanFact(personalKnowledge, "unresolved")
            if (["unknown", "blocked", "stale", "conflict"].indexOf(state) >= 0
                    || unresolved !== false)
                return "unknown"
            const connection = bridgeConnectionState(personalKnowledge, "enabled")
            if (connection !== "ready") return connection
            if (["searching", "draft", "preview", "inactive"].indexOf(state) >= 0)
                return "partial"
            return ["ready", "empty", "no_results", "not_initialized"].indexOf(state) >= 0
                ? "ready" : "unknown"
        }
        if (name === "knowledge-index") {
            if (typeof personalKnowledge === "undefined" || personalKnowledge === null)
                return "disconnected"
            const actualIndexState = bridgeValue(personalKnowledge, "indexStatus", null)
            if (!actualIndexState || typeof actualIndexState !== "object") return "unknown"
            const state = String(actualIndexState.state || "unknown")
            const unresolved = bridgeBooleanFact(personalKnowledge, "unresolved")
            if (["unknown", "blocked", "stale", "unresolved"].indexOf(state) >= 0
                    || unresolved !== false)
                return "unknown"
            if (state === "error") return "failed"
            const connection = bridgeConnectionState(personalKnowledge, "enabled")
            if (connection !== "ready") return connection
            if (state === "not_authorized" || state === "first_layer_only")
                return "authorization"
            const bodyAuthorized = bridgeBooleanFact(actualIndexState, "bodyAuthorized")
            if (state === "disabled")
                return bodyAuthorized === true ? "partial" : (bodyAuthorized === false ? "authorization" : "unknown")
            if (bodyAuthorized !== true) return "unknown"
            const indexEnabled = bridgeBooleanFact(personalKnowledge, "indexEnabled")
            if (indexEnabled === false) return "partial"
            if (indexEnabled === null) return "unknown"
            return ["ready", "empty", "no_results", "completed"].indexOf(state) >= 0
                ? "ready" : "unknown"
        }
        if (name === "skills") {
            if (typeof personalSkills === "undefined" || personalSkills === null)
                return "disconnected"
            const state = bridgeString(personalSkills, "state", "unknown")
            if (state === "error" || state === "failed") return "failed"
            const unresolved = bridgeBooleanFact(personalSkills, "unresolved")
            if (["unknown", "conflict", "blocked"].indexOf(state) >= 0
                    || unresolved !== false)
                return "unknown"
            const connection = bridgeConnectionState(personalSkills, "enabled")
            if (connection !== "ready") return connection
            return ["ready", "success", "disabled", "awaiting_confirmation", "starting", "running",
                    "completed", "cancelled"].indexOf(state) >= 0 ? "ready" : "unknown"
        }
        if (name === "automation") {
            const bridge = typeof automationRules === "undefined" ? null : automationRules
            const connection = bridgeConnectionState(bridge, "enabled")
            if (connection !== "ready") return connection
            return unresolvedFlag(bridge, "unresolved") ? "unknown" : "ready"
        }
        if (name === "workflow") {
            const bridge = typeof workflowCenter === "undefined" ? null : workflowCenter
            const connection = bridgeConnectionState(bridge, "enabled")
            if (connection !== "ready") return connection
            return unresolvedFlag(bridge, "unresolved")
                    || unresolvedFlag(bridge, "executionUnresolved") ? "unknown" : "ready"
        }
        if (name === "coordination") {
            const bridge = typeof scenarioInsight === "undefined" ? null : scenarioInsight
            const connection = bridgeConnectionState(bridge, "enabled")
            if (connection !== "ready") return connection
            const error = bridgeString(bridge, "lastError", "__unknown__")
            return error === "__unknown__" || error ? "unknown" : "ready"
        }
        if (name === "preferences") {
            if (typeof preferences === "undefined" || preferences === null)
                return "disconnected"
            const code = bridgeString(preferences, "statusCode", "unknown")
            if (["loaded", "saved", "missing"].indexOf(code) >= 0) return "ready"
            if (["save_failed", "unreadable", "corrupt", "unsupported_version", "invalid_fields", "too_large"].indexOf(code) >= 0)
                return "failed"
            if (code === "path_unavailable") return "partial"
            return "unknown"
        }
        if (name === "shortcuts") {
            if (typeof preferences === "undefined" || preferences === null)
                return "disconnected"
            const code = bridgeString(preferences, "shortcutStatusCode", "unknown")
            if (["loaded", "saved", "missing"].indexOf(code) >= 0) return "ready"
            if (["save_failed", "unreadable", "corrupt", "unsupported_version", "invalid_fields", "too_large"].indexOf(code) >= 0)
                return "failed"
            if (code === "path_unavailable") return "partial"
            return "unknown"
        }
        return "unknown"
    }

    function featureState(feature) {
        if (!feature.route && !feature.settingsCategory)
            return "not_wired"
        if (feature.availability === "not_wired")
            return "not_wired"
        if (feature.availability === "review_pending")
            return "locked"

        const serviceState = root.serviceStateFor(feature)
        if (serviceState === "failed" || serviceState === "unknown"
                || serviceState === "disconnected" || serviceState === "demo"
                || serviceState === "authorization")
            return serviceState
        if (feature.availability === "unverified")
            return "unverified"
        if (serviceState === "partial" || feature.availability === "conditional")
            return "partial"
        return "available"
    }

    function statusFor(feature) {
        const state = root.featureState(feature)
        if (state === "not_wired") return "暂未开放"
        if (state === "locked") return "暂未开放（安全复核中）"
        if (state === "unverified") return "待本机环境核验"
        if (state === "disconnected") return "当前模式未启用"
        if (state === "demo") return "演示模式（示例数据）"
        if (state === "authorization") return "需先授权"
        if (state === "failed") return "读取或操作失败"
        if (state === "unknown") return "结果待核对"
        if (state === "partial") return "部分功能可用 · 其余按对象与权限核对"
        return "当前可用"
    }

    function detailFor(feature) {
        const state = root.featureState(feature)
        if (state === "not_wired")
            return feature.detail + " 该功能暂未开放；此入口仅用于查看说明。"
        if (state === "locked")
            return feature.detail + " 安全复核尚未完成，当前保持锁定，不提供执行入口。"
        if (state === "unverified")
            return feature.detail + " 仍需在目标 Windows 环境中核验。"
        if (state === "disconnected")
            return feature.detail + " 当前服务未连接" + capabilityLabel(feature.capability)
                + "；缺失数据不会显示为成功或空结果。"
        if (state === "demo")
            return feature.detail + " 当前为演示模式，示例数据不代表真实业务状态。"
        if (state === "authorization")
            return feature.detail + " 当前尚未满足授权条件；不会自动扩大访问范围。"
        if (state === "failed")
            return feature.detail + " 当前读取或操作失败；不会将失败显示为空记录或成功。"
        if (state === "unknown")
            return feature.detail + " 当前结果待核对；不会推定为成功或空结果。"
        if (state === "partial")
            return feature.detail + " 当前仅部分功能可用；具体操作仍按对象状态、授权和安全确认核对。"
        return feature.detail
    }

    function statusDotState(feature) {
        const state = root.featureState(feature)
        if (state === "available") return "available"
        if (state === "failed") return "failed"
        if (state === "unknown") return "unknown"
        if (state === "disconnected" || state === "demo" || state === "not_wired")
            return "neutral"
        return "warning"
    }

    function statusTextColor(feature) {
        const state = root.featureState(feature)
        if (state === "available") return Theme.Palette.infoText
        if (state === "failed") return Theme.Palette.danger
        if (state === "disconnected" || state === "demo" || state === "not_wired")
            return Theme.Palette.textMuted
        return Theme.Palette.warningStatus
    }

    function activateFeature(feature) {
        if (feature.settingsCategory) {
            root.openSettingsCategory(feature.settingsCategory)
            return
        }
        if (feature.route === "commands") {
            root.openCommands()
            return
        }
        if (feature.route.length > 0) {
            if (feature.section)
                root.openFeatureSection(feature.route, feature.section)
            else
                root.openFeature(feature.route)
            return
        }
        selectedUnavailableFeature = feature
        unavailableFeatureDialog.open()
    }

    ScrollView {
        id: allScroll
        anchors.fill: parent
        clip: true
        contentWidth: availableWidth
        ColumnLayout {
            width: allScroll.availableWidth
            spacing: Theme.Metrics.space3
            Item { Layout.preferredHeight: Theme.Metrics.space2 }

            RowLayout {
                Layout.fillWidth: true
                Layout.leftMargin: Theme.Metrics.pageInset(root.width)
                Layout.rightMargin: Theme.Metrics.pageInset(root.width)
                spacing: Theme.Metrics.space2
                ZDTextField {
                    objectName: "allFeaturesSearch"
                    Layout.fillWidth: true
                    Layout.preferredHeight: 36
                    placeholderText: "搜索功能、页面或已登记对象"
                    Accessible.name: "搜索全部工具"
                    text: root.filterQuery
                    onTextEdited: root.filterQuery = text
                }
                ZDButton {
                    objectName: "clearAllFeaturesSearch"
                    visible: root.filterQuery.length > 0
                    text: "清除"
                    onClicked: root.filterQuery = ""
                }
            }

            Flow {
                objectName: "allFeaturesCategoryFilters"
                Layout.fillWidth: true
                Layout.leftMargin: Theme.Metrics.pageInset(root.width)
                Layout.rightMargin: Theme.Metrics.pageInset(root.width)
                spacing: 6
                ZDButton {
                    objectName: "allFeaturesCategory_all"
                    text: "全43"
                    Accessible.name: "全部工具，43 项"
                    tone: "quiet"
                    highlighted: root.selectedGroupKey.length === 0
                    onClicked: root.selectedGroupKey = ""
                }
                Repeater {
                    model: root.catalogGroups
                    delegate: ZDButton {
                        id: categoryButton
                        required property var modelData
                        objectName: "allFeaturesCategory_" + modelData.key
                        readonly property string fullCategoryLabel: modelData.title + " · " + modelData.items.length
                        text: fullCategoryLabel
                        Accessible.name: modelData.title + "，" + modelData.items.length + " 项"
                        tone: "quiet"
                        highlighted: root.selectedGroupKey === modelData.key
                        width: Math.ceil(categoryLabelMetrics.width + leftPadding + rightPadding)
                        height: Theme.Palette.compactDensity ? 30 : 32
                        TextMetrics {
                            id: categoryLabelMetrics
                            font.family: Theme.Palette.fontFamily
                            font.pixelSize: Theme.Metrics.bodyText
                            font.weight: Font.DemiBold
                            text: categoryButton.fullCategoryLabel
                        }
                        contentItem: Label {
                            text: categoryButton.fullCategoryLabel
                            color: !categoryButton.enabled ? Theme.Palette.mutedInk : Theme.Palette.ink
                            font.family: Theme.Palette.fontFamily
                            font.pixelSize: Theme.Metrics.bodyText
                            font.weight: Font.DemiBold
                            horizontalAlignment: Text.AlignHCenter
                            verticalAlignment: Text.AlignVCenter
                            elide: Text.ElideNone
                        }
                        onClicked: root.selectedGroupKey = modelData.key
                    }
                }
            }

            InlineBanner {
                objectName: "allFeaturesSessionNotice"
                visible: false
                Layout.fillWidth: true
                Layout.leftMargin: Theme.Metrics.pageInset(root.width)
                Layout.rightMargin: Theme.Metrics.pageInset(root.width)
                tone: typeof shell !== "undefined" && shell.sessionMode === "demo" ? "warning" : "info"
                text: typeof shell !== "undefined" && shell.sessionMode === "demo"
                    ? "当前为演示模式；目录显示示例入口。" : "入口根据当前服务状态显示；导航不会启动或执行功能。"
                detailText: (typeof shell !== "undefined" ? shell.modeNotice : "当前会话状态尚未连接。")
                    + " 搜索与定位不授予权限，不会启动应用、打开文件或执行任务。"
            }

            InlineBanner {
                objectName: "allFeaturesNoMatches"
                visible: root.filterQuery.trim().length > 0 && root.visibleCatalogGroups.length === 0
                Layout.fillWidth: true
                Layout.leftMargin: Theme.Metrics.pageInset(root.width)
                Layout.rightMargin: Theme.Metrics.pageInset(root.width)
                tone: "info"
                text: "没有匹配结果。调整关键词后重试；搜索不会启动任务或打开文件。"
            }

            GridLayout {
                objectName: "allFeaturesGroupGrid"
                Layout.fillWidth: true
                Layout.leftMargin: Theme.Metrics.pageInset(root.width)
                Layout.rightMargin: Theme.Metrics.pageInset(root.width)
                columns: allScroll.availableWidth >= 960 ? 2 : 1
                columnSpacing: Theme.Metrics.space3
                rowSpacing: Theme.Metrics.space3

                Repeater {
                    model: root.visibleCatalogGroups
                    delegate: SectionCard {
                        id: groupCard
                        required property var modelData
                        property var group: modelData
                        objectName: "featureGroup_" + group.key
                        Layout.fillWidth: true
                        Layout.alignment: Qt.AlignTop
                        title: group.title + " · " + group.items.length
                        subtitle: ""
                        contentSpacing: Theme.Palette.compactDensity ? 7 : 9

                        Repeater {
                            model: group.items
                            delegate: Item {
                                id: rowHost
                                required property var modelData
                                property var feature: modelData
                                objectName: "featureRow_" + feature.id
                                Layout.fillWidth: true
                                implicitHeight: rowAction.implicitHeight

                                Item {
                                    objectName: "featureRowContent_" + feature.id
                                    anchors.fill: parent
                                    implicitHeight: rowAction.implicitHeight
                                    ListRow {
                                        id: rowAction
                                        objectName: feature.id === "personal-skills"
                                            ? "openPersonalSkills" : "featureAction_" + feature.id
                                        anchors.fill: parent
                                        text: feature.id === "workflow" ? "打开页面" : feature.label
                                        selected: Boolean(feature.route && typeof shell !== "undefined"
                                            && feature.route === shell.currentPage)
                                        accessibleLabel: feature.label + "；" + root.statusFor(feature)
                                            + "；" + root.detailFor(feature)
                                        Accessible.description: "只导航到页面或显示该入口状态；不会执行任务。"

                                        RowLayout {
                                        Layout.fillWidth: true
                                        spacing: Theme.Metrics.space3
                                        ColumnLayout {
                                            Layout.fillWidth: true
                                            Layout.minimumWidth: 0
                                            spacing: 3
                                            Label {
                                                text: feature.label
                                                color: Theme.Palette.textPrimary
                                                font.family: Theme.Palette.fontFamily
                                                font.pixelSize: Theme.Metrics.bodyText
                                                font.weight: Font.DemiBold
                                                elide: Text.ElideRight
                                                Layout.fillWidth: true
                                            }
                                            Label {
                                                text: root.detailFor(feature)
                                                color: Theme.Palette.textMuted
                                                font.family: Theme.Palette.fontFamily
                                                font.pixelSize: Theme.Metrics.secondaryText
                                                wrapMode: Text.Wrap
                                                maximumLineCount: 2
                                                elide: Text.ElideRight
                                                Accessible.name: root.detailFor(feature)
                                                ToolTip.text: root.detailFor(feature)
                                                ToolTip.visible: rowAction.hovered || rowAction.activeFocus
                                                Layout.fillWidth: true
                                            }
                                        }
                                        RowLayout {
                                            Layout.preferredWidth: 152
                                            Layout.minimumWidth: 152
                                            spacing: 5
                                            StatusDot {
                                                state: root.statusDotState(feature)
                                            }
                                            Label {
                                                objectName: "featureStatus_" + feature.id
                                                text: root.statusFor(feature)
                                                color: root.statusTextColor(feature)
                                                font.pixelSize: Theme.Metrics.metadataText
                                                font.weight: Font.DemiBold
                                                wrapMode: Text.NoWrap
                                                elide: Text.ElideRight
                                                Accessible.name: root.statusFor(feature)
                                                ToolTip.text: root.statusFor(feature)
                                                ToolTip.visible: rowAction.hovered || rowAction.activeFocus
                                                Layout.fillWidth: true
                                            }
                                        }
                                        ZDIcon {
                                            name: "chevron-right"
                                            ink: Theme.Palette.textSubtle
                                            Layout.preferredWidth: 16
                                            Layout.preferredHeight: 16
                                        }
                                    }

                                        onClicked: {
                                            if (feature.id === "personal-skills")
                                                root.openSkills()
                                            else
                                                root.activateFeature(feature)
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
            Item { Layout.preferredHeight: Theme.Metrics.space4 }
        }
    }

    ZDDialog {
        id: unavailableFeatureDialog
        objectName: "unavailableFeatureDialog"
        modal: true
        focus: true
        title: selectedUnavailableFeature ? selectedUnavailableFeature.label : "功能状态"
        width: Math.min(root.width - 36, 500)
        anchors.centerIn: Overlay.overlay
        standardButtons: Dialog.NoButton
        contentItem: ColumnLayout {
            spacing: 9
            Label {
                text: selectedUnavailableFeature ? root.statusFor(selectedUnavailableFeature) : ""
                color: Theme.Palette.warningStatus
                font.weight: Font.DemiBold
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
            Label {
                text: selectedUnavailableFeature ? root.detailFor(selectedUnavailableFeature) : ""
                color: Theme.Palette.textBody
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
        }
        footer: RowLayout {
            Item { Layout.fillWidth: true }
            ZDButton { objectName: "closeUnavailableFeature"; text: "返回目录"; onClicked: unavailableFeatureDialog.close() }
        }
    }
}
