import QtQuick 2.15
import QtTest 1.2

TestCase {
    id: root
    name: "DefCentralFix01ExtractedProductionFunctions"
    property int acceptedCount: 0
    property string acceptedValue: ""
    property string selectedSection: "workflows"
    property var deviceCore04: null
    property var preferences: null
    property var shell: null
    property var fileTaskHistory: null
    property var paletteProbe: ({ textSubtle: "subtle", warningStatus: "warning", infoText: "info" })
    Item {
        id: dateField
        property string value: ""
        property string initialTime: "23:59:59"
        property bool dateSelected: false
        property date selectedDate: new Date()
        property date visibleMonth: new Date(selectedDate.getFullYear(), selectedDate.getMonth(), 1)
        property string timeText: initialTime
        property string validationMessage: ""
        property string lastAcceptedValue: ""
        property int acceptedCount: 0
        property string acceptedValue: ""
        signal valueAccepted(string value)
        onValueAccepted: function(v) { acceptedCount += 1; acceptedValue = v }
        QtObject {
            id: calendarPopup
            property int closeCount: 0
            function close() { closeCount += 1 }
        }
function pad(value) {
        return Number(value) < 10 ? "0" + Number(value) : String(value)
    }
function dateText(value) {
        return value.getFullYear() + "-" + pad(value.getMonth() + 1) + "-" + pad(value.getDate())
    }
function parsedTime() {
        const match = /^(\d{2}):(\d{2})(?::(\d{2}))?$/.exec(timeText)
        if (!match)
            return null
        const hour = Number(match[1])
        const minute = Number(match[2])
        const second = match[3] === undefined ? 0 : Number(match[3])
        if (hour > 23 || minute > 59 || second > 59)
            return null
        return { hour: hour, minute: minute, second: second }
    }
function clearValue() {
        dateSelected = false
        timeText = initialTime
        lastAcceptedValue = ""
        validationMessage = ""
        valueAccepted("")
    }
function commitCurrent() {
        if (!dateSelected)
            return false
        const time = parsedTime()
        if (!time) {
            validationMessage = "请输入 24 小时制时间，例如 09:30 或 09:30:00。"
            return false
        }
        const local = new Date(selectedDate.getFullYear(), selectedDate.getMonth(), selectedDate.getDate(),
            time.hour, time.minute, time.second, 0)
        if (local.getFullYear() !== selectedDate.getFullYear()
                || local.getMonth() !== selectedDate.getMonth()
                || local.getDate() !== selectedDate.getDate()
                || local.getHours() !== time.hour || local.getMinutes() !== time.minute
                || local.getSeconds() !== time.second) {
            validationMessage = "这个本机时间无效，请调整日期或时间。"
            return false
        }
        validationMessage = ""
        const nextValue = local.toISOString()
        if (nextValue === value || nextValue === lastAcceptedValue)
            return true
        lastAcceptedValue = nextValue
        valueAccepted(nextValue)
        return true
    }
function chooseDate(value) {
        selectedDate = new Date(value.getFullYear(), value.getMonth(), value.getDate())
        visibleMonth = new Date(selectedDate.getFullYear(), selectedDate.getMonth(), 1)
        dateSelected = true
        calendarPopup.close()
        commitCurrent()
    }
    }

function selectSection(value) {
        if (value === "preview")
            value = "workflows"
        if (["workflows", "editor"].indexOf(value) < 0)
            return false
        selectedSection = value
        return true
    }
function diagnosticsStatus() {
        const bridge = typeof deviceCore04 !== "undefined" ? deviceCore04 : null
        if (!bridge)
            return "设备页自检与健康报告服务状态待核验。"
        if (bridge.enabled !== true)
            return "设备页自检与健康报告当前未接入本会话。"
        const state = String(bridge.state || "unknown")
        if (state === "failed")
            return "最近一次设备自检或健康报告失败。"
        if (state === "blocked")
            return "设备页自检或健康报告当前被阻断，不能视为可用。"
        if (state === "unknown")
            return "设备自检状态待核验。"
        if (state === "running" || state === "cancelling")
            return "设备自检或健康报告正在处理。"
        return "设备页自检与健康报告服务已接入。"
    }
function diagnosticsStatusColor() {
        const bridge = typeof deviceCore04 !== "undefined" ? deviceCore04 : null
        if (!bridge || bridge.enabled !== true)
            return paletteProbe.textSubtle
        return String(bridge.state || "unknown") === "failed"
            || String(bridge.state || "unknown") === "blocked"
            || String(bridge.state || "unknown") === "unknown"
            ? paletteProbe.warningStatus : paletteProbe.infoText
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

    function test_date_clear_restores_default_time_and_emits_once() {
        dateField.dateSelected = true
        dateField.value = ""
        dateField.timeText = "99:99"
        dateField.lastAcceptedValue = ""
        dateField.validationMessage = "bad time"
        dateField.acceptedCount = 0
        dateField.acceptedValue = "sentinel"
        dateField.clearValue()
        compare(dateField.dateSelected, false)
        compare(dateField.timeText, dateField.initialTime)
        compare(dateField.lastAcceptedValue, "")
        compare(dateField.validationMessage, "")
        compare(dateField.acceptedCount, 1)
        compare(dateField.acceptedValue, "")

        // Re-select through the production chooseDate/commitCurrent bodies.
        dateField.acceptedCount = 1
        const selected = new Date(2026, 11, 9)
        dateField.chooseDate(selected)
        const expectedLocalValue = new Date(2026, 11, 9, 23, 59, 59).toISOString()
        compare(dateField.dateSelected, true)
        compare(dateField.dateText(dateField.selectedDate), "2026-12-09")
        compare(dateField.timeText, dateField.initialTime)
        compare(dateField.acceptedCount, 2)
        compare(dateField.acceptedValue, expectedLocalValue)
        compare(dateField.lastAcceptedValue, expectedLocalValue)
        compare(calendarPopup.closeCount, 1)
    }

    function test_workflow_legacy_preview_route_and_invalid_route() {
        selectedSection = "workflows"
        verify(selectSection("preview"))
        compare(selectedSection, "workflows")
        verify(selectSection("editor"))
        compare(selectedSection, "editor")
        verify(!selectSection("unmapped"))
        compare(selectedSection, "editor")
    }

    function test_blocked_diagnostics_remain_visible_warning() {
        deviceCore04 = ({ enabled: true, state: "blocked" })
        verify(diagnosticsStatus().indexOf("阻断") >= 0)
        compare(diagnosticsStatusColor(), paletteProbe.warningStatus)
        deviceCore04.state = "unknown"
        verify(diagnosticsStatus().indexOf("待核验") >= 0)
        compare(diagnosticsStatusColor(), paletteProbe.warningStatus)
        deviceCore04.state = "failed"
        verify(diagnosticsStatus().indexOf("失败") >= 0)
        compare(diagnosticsStatusColor(), paletteProbe.warningStatus)
    }

    function test_shortcut_status_pairs_use_observed_service_states() {
        shell = ({ sessionMode: "product" })
        preferences = ({ shortcutStatusCode: "loaded" })
        compare(serviceStateFor({ capability: "shortcuts" }), "ready")
        preferences = ({ shortcutStatusCode: "missing" })
        compare(serviceStateFor({ capability: "shortcuts" }), "ready")
        shell.sessionMode = "demo"
        preferences = ({ shortcutStatusCode: "loaded" })
        compare(serviceStateFor({ capability: "shortcuts" }), "ready")
        shell.sessionMode = "isolated_workflowlab"
        compare(serviceStateFor({ capability: "shortcuts" }), "ready")
        shell.sessionMode = "product"
        preferences = ({ shortcutStatusCode: "saved" })
        compare(serviceStateFor({ capability: "shortcuts" }), "ready")
        preferences = ({ shortcutStatusCode: "path_unavailable" })
        compare(serviceStateFor({ capability: "shortcuts" }), "partial")
        preferences = ({ shortcutStatusCode: "save_failed" })
        compare(serviceStateFor({ capability: "shortcuts" }), "failed")
        preferences = ({ shortcutStatusCode: "corrupt" })
        compare(serviceStateFor({ capability: "shortcuts" }), "failed")
        preferences = ({})
        compare(serviceStateFor({ capability: "shortcuts" }), "unknown")
    }

    function test_device_history_structured_states_are_distinguished() {
        shell = ({ deviceHistoryEnabled: true, deviceHistoryStatusCode: "not_loaded" })
        compare(serviceStateFor({ capability: "device-history" }), "partial")
        shell.deviceHistoryStatusCode = "ready"
        compare(serviceStateFor({ capability: "device-history" }), "ready")
        shell.deviceHistoryStatusCode = "stale"
        compare(serviceStateFor({ capability: "device-history" }), "partial")
        shell.deviceHistoryStatusCode = "read_failed"
        compare(serviceStateFor({ capability: "device-history" }), "failed")
        shell.deviceHistoryEnabled = false
        shell.deviceHistoryStatusCode = "disconnected"
        compare(serviceStateFor({ capability: "device-history" }), "disconnected")
        shell.deviceHistoryEnabled = true
        shell.deviceHistoryStatusCode = "unknown"
        compare(serviceStateFor({ capability: "device-history" }), "unknown")
    }

    function test_file_task_history_status_uses_real_bridge_facts() {
        fileTaskHistory = ({ enabled: true, status: "本次临时会话还没有可显示的文件搜索或预览记录。" })
        compare(serviceStateFor({ capability: "file-history" }), "ready")
        fileTaskHistory = ({ enabled: false, status: "文件历史仅在显式临时文件实验中可用；当前模式没有读取文件任务记录。" })
        compare(serviceStateFor({ capability: "file-history" }), "disconnected")
    }
}
