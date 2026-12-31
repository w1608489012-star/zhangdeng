import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../components/ProductText.js" as ProductText
import "../components/LocalTime.js" as LocalTime
import "../theme" as Theme

Item {
    Accessible.role: Accessible.Grouping
    Accessible.name: "协同"
    id: root
    objectName: "coordinationInsightsPage"
    signal navigate(string route)
    signal navigateTarget(string route, string targetId, string targetType, string runId, string section)
    property string selectedSection: "tasks"
    property string scenarioName: ""
    property string scenarioDescription: ""
    property string scenarioId: ""
    property int scenarioVersion: 0
    property var draftItems: []
    property string savedDraftSignature: ""
    property bool suppressDraftTracking: false
    property string scenarioStatus: "情境服务未接入；页面草稿不会保存到本地服务。"
    property string actionStatus: ""
    property var conditionDrafts: [{ key: "", value: null }]
    property var pendingScenarioPreview: null
    readonly property bool productSession:
        typeof shell !== "undefined" && shell !== null && shell.sessionMode === "product"
    property var conditionOptions: [
        { label: "不附加此条件", key: "" },
        { label: "供电状态", key: "power_state" },
        { label: "设备状态", key: "device_state" },
        { label: "任务队列拥挤", key: "queue_congested" },
        { label: "已配置目标", key: "targets_configured" }
    ]

    function hasScenarioInsight() {
        return typeof scenarioInsight !== "undefined" && scenarioInsight !== null
    }

    function scenarioServiceEnabled() {
        return hasScenarioInsight() && scenarioInsight.enabled
    }

    function insightSnapshot() {
        if (!hasScenarioInsight() || !scenarioInsight.snapshot)
            return {
                readable: false, paused: false, doNotDisturb: false,
                workflowAttention: false, automationAttention: false, truncatedCount: 0
            }
        return scenarioInsight.snapshot
    }

    function insightTargets() { return hasScenarioInsight() ? scenarioInsight.targets : [] }
    function insightCards() { return hasScenarioInsight() ? scenarioInsight.cards : [] }
    function insightCandidates() { return hasScenarioInsight() ? scenarioInsight.candidates : [] }
    function insightHistory() { return hasScenarioInsight() ? scenarioInsight.history : [] }
    function insightRecommendations() { return hasScenarioInsight() ? scenarioInsight.recommendations : [] }
    function insightInsights() { return (hasScenarioInsight() && scenarioInsight.insights) ? scenarioInsight.insights : ({}) }
    function insightStatus() {
        return hasScenarioInsight() ? scenarioInsight.status : "情境服务未连接；页面草稿不会保存到本地数据。"
    }
    function insightLastError() { return hasScenarioInsight() ? String(scenarioInsight.lastError || "") : "" }

    onWidthChanged: dismissScenarioTargetPopup()
    onHeightChanged: dismissScenarioTargetPopup()

    function dismissScenarioTargetPopup() {
        const popup = scenarioTarget.popup
        if (popup && popup.visible)
            popup.close()
    }

    function positionScenarioTargetPopup() {
        const popup = scenarioTarget.popup
        if (!popup)
            return
        if (!popup.parent && Overlay.overlay)
            popup.parent = Overlay.overlay
        const popupHost = popup.parent
        if (!popupHost || popupHost.width <= 0 || popupHost.height <= 0)
            return

        const margin = 8
        const maxWidth = Math.max(0, popupHost.width - margin * 2)
        if (maxWidth <= 0)
            return

        const targetTop = scenarioTarget.mapToItem(popupHost, 0, 0)
        const targetBottom = scenarioTarget.mapToItem(popupHost, 0, scenarioTarget.height)
        const popupWidth = Math.min(Math.max(120, scenarioTarget.width), maxWidth)
        popup.width = popupWidth

        const clampedTopY = Math.max(margin, Math.min(targetTop.y, popupHost.height - margin))
        const clampedBottomY = Math.max(margin, Math.min(targetBottom.y, popupHost.height - margin))
        const availableBelow = Math.max(0, popupHost.height - clampedBottomY - margin)
        const availableAbove = Math.max(0, clampedTopY - margin)

        const listItem = popup.contentItem
        const paddingY = (popup.topPadding || 0) + (popup.bottomPadding || 0)
        const rawContentHeight = (listItem && typeof listItem.contentHeight === "number"
                                  && listItem.contentHeight > 0)
            ? listItem.contentHeight + paddingY
            : popup.implicitHeight
        const contentHeight = rawContentHeight > 0 ? rawContentHeight : 40
        const desiredHeight = Math.min(Math.max(contentHeight, 40), 320)
        const showBelow = availableBelow >= desiredHeight || availableBelow >= availableAbove
        const available = showBelow ? availableBelow : availableAbove
        const popupHeight = Math.min(desiredHeight, available)
        if (popupHeight <= 0)
            return

        popup.height = popupHeight
        const rawY = showBelow ? clampedBottomY : clampedTopY - popupHeight
        const maxY = Math.max(margin, popupHost.height - popupHeight - margin)
        popup.y = Math.max(margin, Math.min(rawY, maxY))

        const maxX = Math.max(margin, popupHost.width - popupWidth - margin)
        popup.x = Math.max(margin, Math.min(targetTop.x, maxX))
    }

    function markDraftDirty(value) {
        if (hasScenarioInsight())
            scenarioInsight.setDraftDirty(value)
    }

    function unconnectedDraftStatus(detail) {
        const prefix = "情境服务未接入；页面草稿不会保存到本地服务。"
        return detail ? prefix + " " + detail : prefix
    }


    function selectSection(value) {
        if (["tasks", "queue", "task-history", "insights", "proactive", "scenarios", "scenario-editor"].indexOf(value) < 0)
            return false
        selectedSection = value
        return true
    }

    function draftSignature() {
        return JSON.stringify([scenarioId, scenarioVersion, scenarioName, scenarioDescription,
                               draftItems, conditionsForSave()])
    }

    function conditionDraft(index) {
        return index >= 0 && index < conditionDrafts.length
            ? conditionDrafts[index] : { key: "", value: null }
    }

    function conditionTypeOptions(index) {
        const current = conditionDraft(index)
        const used = {}
        for (let i = 0; i < conditionDrafts.length; i++) {
            if (i !== index && conditionDrafts[i].key)
                used[conditionDrafts[i].key] = true
        }
        const available = conditionOptions.filter(function(option) {
            return option.key && (option.key === current.key || !used[option.key])
        })
        if (!current.key)
            available.unshift(conditionOptions[0])
        return available
    }

    function conditionTypeIndex(index) {
        const options = conditionTypeOptions(index)
        const key = conditionDraft(index).key
        for (let i = 0; i < options.length; i++)
            if (options[i].key === key) return i
        return 0
    }

    function conditionValueOptions(index) {
        const key = conditionDraft(index).key
        if (key === "power_state")
            return [{label:"已接电",value:"plugged_in"},{label:"未接电",value:"unplugged"}]
        if (key === "device_state")
            return [{label:"正常状态",value:"normal"},{label:"严重候选状态",value:"severe"}]
        if (key === "queue_congested" || key === "targets_configured")
            return [{label:"否",value:false},{label:"是",value:true}]
        return [{label:"未附加",value:null}]
    }

    function conditionValueIndex(index) {
        const options = conditionValueOptions(index)
        const value = conditionDraft(index).value
        for (let i = 0; i < options.length; i++)
            if (options[i].value === value) return i
        return 0
    }

    function defaultConditionValue(key) {
        if (key === "power_state") return "plugged_in"
        if (key === "device_state") return "normal"
        if (key === "queue_congested" || key === "targets_configured") return false
        return null
    }

    function updateConditionType(index, key) {
        if (suppressDraftTracking || index < 0 || index >= conditionDrafts.length)
            return false
        const old = conditionDraft(index)
        if (old.key === key) return true
        if (key && conditionDrafts.some(function(item, i) { return i !== index && item.key === key }))
            return false
        const next = conditionDrafts.slice()
        next[index] = { key: key, value: defaultConditionValue(key) }
        conditionDrafts = next
        syncDraftDirty()
        return true
    }

    function updateConditionValue(index, value) {
        if (suppressDraftTracking || index < 0 || index >= conditionDrafts.length)
            return false
        const current = conditionDraft(index)
        if (conditionValueOptions(index).every(function(option) { return option.value !== value }))
            return false
        if (current.value === value) return true
        const next = conditionDrafts.slice()
        next[index] = { key: current.key, value: value }
        conditionDrafts = next
        syncDraftDirty()
        return true
    }

    function addScenarioCondition() {
        if (!scenarioServiceEnabled() || conditionDrafts.length >= conditionOptions.length)
            return false
        const used = {}
        for (let i = 0; i < conditionDrafts.length; i++)
            if (conditionDrafts[i].key) used[conditionDrafts[i].key] = true
        const nextOption = conditionOptions.find(function(option) {
            return option.key && !used[option.key]
        })
        if (!nextOption) return false
        const emptyIndex = conditionDrafts.findIndex(function(item) { return !item.key })
        if (emptyIndex >= 0) {
            return updateConditionType(emptyIndex, nextOption.key)
        }
        conditionDrafts = conditionDrafts.concat([{
            key: nextOption.key, value: defaultConditionValue(nextOption.key)
        }])
        syncDraftDirty()
        return true
    }

    function removeScenarioCondition(index) {
        if (index < 0 || index >= conditionDrafts.length)
            return false
        const next = conditionDrafts.filter(function(_item, i) { return i !== index })
        conditionDrafts = next.length ? next : [{ key: "", value: null }]
        syncDraftDirty()
        return true
    }

    function syncDraftDirty() {
        if (suppressDraftTracking)
            return
        markDraftDirty(draftSignature() !== savedDraftSignature)
    }

    function stateLabel(value) {
        const labels = {
            recommended: "符合条件的建议", caution: "建议需谨慎查看", unknown: "证据未知",
            not_matched: "当前不匹配", disabled: "已停用", unavailable: "目标不可用",
            "scenario.recommended": "符合条件的建议", "scenario.severe": "设备候选事项",
            "scenario.unknown": "状态未知", "scenario.not_matched": "当前不匹配",
            "scenario.disabled": "已停用", "workflow.awaiting_approval": "等待审批",
            "workflow.failed": "工作流失败", "workflow.needs_review": "需要核查",
            "workflow.unknown": "状态未知", "workflow.running": "工作流运行中",
            "workflow.queued": "等待资源处理", "workflow.completed": "已有完成记录",
            "workflow.cancelled": "已取消", "workflow.skipped": "已跳过",
            "automation.awaiting_confirmation": "等待确认", "automation.failed": "自动化失败",
            "automation.unknown": "状态未知", "automation.completed": "已有完成记录",
            "automation.cancelled": "已取消", "automation.skipped": "已跳过"
        }
        return labels[String(value || "")] || "结果待核对"
    }

    function historyStatusLabel(value) {
        const labels = {
            completed: "已完成", failed: "失败", cancelled: "已取消",
            skipped: "已跳过", running: "正在处理", queued: "等待处理",
            pending: "等待处理", awaiting_authorization: "等待授权",
            waiting_authorization: "等待授权", awaiting_approval: "等待审批",
            waiting_approval: "等待审批", deferred: "已暂缓", claimed: "已开始处理",
            expired: "已失效", unknown: "结果待核对", needs_review: "结果待核对",
            execution_unknown: "结果待核对", unknown_needs_review: "结果待核对",
            unknown_status: "状态待核对", "等待处理": "等待处理",
            "等待授权": "等待授权", "正在执行": "正在执行", "已完成记录": "已完成记录",
            "失败记录": "失败记录", "已取消记录": "已取消记录", "等待资源": "等待资源",
            "需核查": "结果待核对", "结果待核对": "结果待核对"
        }
        return labels[String(value || "")] || "状态待核对"
    }

    function historyEventLabel(value) {
        const labels = {
            task_created: "已创建任务", task_started: "开始处理", task_completed: "处理完成",
            task_failed: "处理失败", task_cancelled: "已取消", permission_checked: "已核对权限",
            permission_granted: "已授予权限", permission_revoked: "已撤销权限",
            manual_run_requested: "已提交手动运行请求", scheduled_run_queued: "已加入定时队列",
            verified_device_event_queued: "已加入设备事件处理队列", run_claimed: "已开始处理",
            run_completed: "本次运行已完成", run_failed: "本次运行未完成",
            run_cancelled: "本次运行已取消", file_search_requested: "已提交文件搜索请求",
            file_search_queued: "已加入搜索队列", file_search_completed: "文件搜索已结束",
            file_search_failed: "文件搜索未完成", file_plan_declined: "已取消文件计划",
            file_plan_cancelled_before_execution: "已取消文件计划",
            execution_approved_waiting: "已确认并等待处理", user_cancelled: "已取消"
        }
        return labels[String(value || "")] || "事件待核对"
    }

    function historyActionLabel(value) {
        const labels = {
            workspace_created: "创建工作空间", workspace_updated: "更新工作空间",
            workspace_deleted: "删除工作空间", workspace_enabled: "更改工作空间状态",
            workspace_disabled: "停用工作空间", workspace_confirmation_recheck: "重新核对工作空间确认",
            workspace_item_confirmation: "确认工作空间目标",
            file_directory_authorization: "文件目录授权", file_directory_grant_changed: "更改目录许可",
            file_directory_state_changed: "更改目录状态", application_grant_changed: "更改应用许可",
            application_registered: "登记应用", application_reauthorized: "重新核对应用许可",
            favorite_added: "添加常用入口", favorite_deleted: "移除常用入口",
            favorite_enabled: "更改常用入口状态", skill_state_changed: "更改技能状态",
            user_confirmation: "用户确认", user_confirmation_recheck: "重新核对确认",
            user_cancel: "取消请求", execution_gate: "执行许可检查", preflight: "启动前检查",
            user_search_request: "提交本地请求", simulation_result: "模拟结果",
            organization_preview: "整理预览", directory_open_preview: "打开目录预览",
            directory_open_confirmation: "打开目录确认", workspace_preview: "工作空间预览",
            workspace_user_confirmation: "工作空间确认", workspace_cancel: "取消工作空间请求",
            directory_open_confirmation_recheck: "重新核对目录打开确认",
            clipboard_preview: "剪贴板预览", clipboard_confirmation: "剪贴板确认",
            clipboard_result: "剪贴板处理结果", window_switch_confirmation: "运行窗口确认",
            window_switch_cancel: "取消运行窗口切换", v2_window_switch_simulation: "模拟窗口切换",
            file_item_authorization_timeout: "文件许可状态待核对",
            profile_migration_private_index_consent_revoked: "迁移时停用正文索引许可",
            profile_migration_private_index_cache_cleared: "迁移时清除正文索引缓存"
        }
        return labels[String(value || "")] || "权限操作待核对"
    }

    function historyDecisionLabel(value) {
        const labels = {
            approved: "已确认", allow: "允许", allowed: "允许",
            granted: "已授予", revoked: "已撤销", denied: "未获授权",
            blocked: "已阻止", completed: "已完成", failed: "失败",
            cancelled: "已取消", deleted: "已删除", enabled: "已启用",
            disabled: "已停用", cleared: "已清除", not_granted: "未获授权",
            not_committed: "未写入", awaiting_user_confirmation: "等待你确认",
            none: "尚未确认", simulated: "模拟结果", unknown: "结果待核对",
            unknown_decision: "状态待核对"
        }
        return labels[String(value || "")] || "记录待核对"
    }

    function scenarioConditionSummary(conditions) {
        if (conditions === null || typeof conditions !== "object" || Array.isArray(conditions))
            return "条件信息无法核实"

        const labels = {
            power_state: "供电状态",
            device_state: "设备状态",
            queue_congested: "任务队列拥挤",
            targets_configured: "已配置目标"
        }
        const keys = Object.keys(conditions).sort()
        if (keys.length === 0)
            return "未附加条件"

        const summaries = []
        let unknownCount = 0
        for (let i = 0; i < keys.length; i++) {
            const key = keys[i]
            const value = conditions[key]
            let valueLabel = ""
            if (key === "power_state") {
                valueLabel = value === "plugged_in" ? "已接电"
                    : (value === "unplugged" ? "未接电" : "未知，需核查")
            } else if (key === "device_state") {
                valueLabel = value === "normal" ? "正常状态"
                    : (value === "severe" ? "严重候选状态" : "未知，需核查")
            } else if (key === "queue_congested" || key === "targets_configured") {
                valueLabel = value === true ? "是" : (value === false ? "否" : "未知，需核查")
            } else {
                unknownCount += 1
                continue
            }
            summaries.push(labels[key] + "：" + valueLabel)
        }
        if (unknownCount > 0)
            summaries.push("未识别条件 " + unknownCount + " 项，需核查")
        return summaries.join("；")
    }

    function beginNewScenario() {
        suppressDraftTracking = true
        scenarioId = ""
        scenarioVersion = 0
        scenarioName = ""
        scenarioDescription = ""
        draftItems = []
        conditionDrafts = [{ key: "", value: null }]
        savedDraftSignature = draftSignature()
        suppressDraftTracking = false
        markDraftDirty(false)
        scenarioStatus = scenarioServiceEnabled()
            ? "新情境卡草稿；尚未保存，也不会触发建议。"
            : unconnectedDraftStatus("新情境卡草稿；尚未保存，也不会触发建议。")
        selectSection("scenario-editor")
    }

    function editScenario(card) {
        suppressDraftTracking = true
        scenarioId = String(card.scenarioId || "")
        scenarioVersion = Number(card.version || 0)
        scenarioName = String(card.name || "")
        scenarioDescription = String(card.description || "")
        draftItems = (card.items || []).map(function (item) {
            return { target_type: String(item.targetType), target_id: String(item.targetId) }
        })
        const conditions = card.conditions || {}
        const keys = Object.keys(conditions).sort()
        conditionDrafts = keys.length
            ? keys.map(function(key) { return { key: key, value: conditions[key] } })
            : [{ key: "", value: null }]
        Qt.callLater(function () {
            root.savedDraftSignature = root.draftSignature()
            root.suppressDraftTracking = false
            markDraftDirty(false)
        })
        scenarioStatus = "正在编辑已保存情境卡（第 " + scenarioVersion + " 版）；保存时会按版本核验。"
        selectSection("scenario-editor")
    }

    function cancelScenario() {
        suppressDraftTracking = true
        scenarioId = ""
        scenarioVersion = 0
        scenarioName = ""
        scenarioDescription = ""
        draftItems = []
        conditionDrafts = [{ key: "", value: null }]
        savedDraftSignature = draftSignature()
        suppressDraftTracking = false
        markDraftDirty(false)
        scenarioStatus = "草稿已取消；没有创建建议或任务。"
        selectSection("scenarios")
    }

    function moveTarget(index, offset) {
        const destination = index + offset
        if (index < 0 || destination < 0 || index >= draftItems.length
                || destination >= draftItems.length || Math.abs(offset) !== 1)
            return false
        const items = draftItems.slice(0)
        const item = items[index]
        items[index] = items[destination]
        items[destination] = item
        draftItems = items
        syncDraftDirty()
        return true
    }

    function addTarget() {
        if (scenarioTarget.currentIndex < 0 || scenarioTarget.currentIndex >= insightTargets().length)
            return
        const selected = insightTargets()[scenarioTarget.currentIndex]
        const items = draftItems.slice(0)
        for (let index = 0; index < items.length; index++) {
            if (items[index].target_type === selected.targetType && items[index].target_id === selected.targetId) {
                scenarioStatus = "同一目标不能重复添加。"
                return
            }
        }
        items.push({ target_type: String(selected.targetType), target_id: String(selected.targetId) })
        draftItems = items
        syncDraftDirty()
        scenarioStatus = "目标已加入草稿；尚未保存。"
    }

    function removeTarget(index) {
        const items = draftItems.slice(0)
        if (index < 0 || index >= items.length)
            return
        items.splice(index, 1)
        draftItems = items
        syncDraftDirty()
    }

    function targetLabel(item) {
        const options = insightTargets()
        for (let index = 0; index < options.length; index++) {
            if (options[index].targetType === item.target_type && options[index].targetId === item.target_id)
                return options[index].label + (options[index].available ? "" : "（当前不可用）")
        }
        return "入口身份待核对；请刷新后重新选择。"
    }

    function conditionsForSave() {
        const result = {}
        for (let i = 0; i < conditionDrafts.length; i++) {
            const item = conditionDrafts[i]
            if (!item.key) continue
            if (Object.prototype.hasOwnProperty.call(result, item.key)) return null
            result[item.key] = item.value
        }
        return result
    }

    function saveScenario() {
        if (!scenarioServiceEnabled()) {
            scenarioStatus = unconnectedDraftStatus("不允许未经授权的保存操作。")
            return
        }
        if (!scenarioName.trim() || draftItems.length === 0) {
            scenarioStatus = "请填写名称并至少添加一个入口；尚未保存。"
            return
        }
        const conditions = conditionsForSave()
        if (conditions === null || Object.keys(conditions).length > 4) {
            scenarioStatus = "条件重复或超过当前支持的条件数量；尚未保存。"
            return
        }
        const result = scenarioInsight.saveScenarioCard(
            scenarioName, scenarioDescription, draftItems, conditions, scenarioId, scenarioVersion
        )
        scenarioStatus = String(result.message || "保存状态需核验。")
        if (result.ok) {
            scenarioId = String(result.card.scenarioId)
            scenarioVersion = Number(result.card.version)
            savedDraftSignature = draftSignature()
            markDraftDirty(false)
            scenarioInsight.refreshCards()
            selectSection("scenarios")
        }
    }

    function prepareScenarioTarget(card, item) {
        if (!scenarioServiceEnabled()) {
            actionStatus = unconnectedDraftStatus("不允许未经授权的保存操作。")
            return
        }
        const result = scenarioInsight.resolveScenarioRoute(card.scenarioId, item.itemOrder)
        if (!result.allowed) {
            actionStatus = String(result.reason || "目标已变化；没有导航或执行。")
            return
        }
        pendingScenarioPreview = {
            scenarioId: String(card.scenarioId), itemOrder: Number(item.itemOrder),
            label: String(item.label || "入口目标"), route: String(result.route),
            targetId: String(result.targetId || ""), targetType: String(result.targetType || "feature")
        }
        scenarioTargetPreview.open()
    }

    function confirmScenarioTargetPreview() {
        const pending = pendingScenarioPreview
        if (!pending || !scenarioServiceEnabled()) {
            actionStatus = "预览已失效；没有导航或执行。"
            return false
        }
        const result = scenarioInsight.resolveScenarioRoute(pending.scenarioId, pending.itemOrder)
        if (!result.allowed || String(result.route) !== pending.route
                || String(result.targetId || "") !== pending.targetId
                || String(result.targetType || "feature") !== pending.targetType) {
            actionStatus = String(result.reason || "目标身份或状态已变化；请重新预览。")
            pendingScenarioPreview = null
            scenarioTargetPreview.close()
            return false
        }
        pendingScenarioPreview = null
        scenarioTargetPreview.close()
        actionStatus = "已重新核验来源；只打开对应页面，不授予权限或执行操作。"
        navigateTarget(String(result.route), String(result.targetId || ""),
                       String(result.targetType || "feature"), "", "")
        return true
    }

    function openBriefItem(itemId) {
        if (!scenarioServiceEnabled()) {
            actionStatus = "今日简报服务不可用；没有导航。"
            return false
        }
        const result = scenarioInsight.resolveBriefRoute(String(itemId))
        if (!result.allowed) {
            actionStatus = String(result.reason || "简报来源无法核验；没有导航。")
            return false
        }
        actionStatus = "已从本地简报重新核验来源；只打开查看页面，不授权或执行。"
        navigateTarget(String(result.route), "", "brief", "", String(result.section || ""))
        return true
    }

    function openAttention(candidate) {
        if (!scenarioServiceEnabled()) {
            actionStatus = unconnectedDraftStatus("不允许未经授权的保存操作。")
            return
        }
        const result = scenarioInsight.resolveAttentionRoute(candidate.signature)
        if (!result.allowed) {
            actionStatus = String(result.reason || "来源已变化；没有导航或执行。")
            return
        }
        navigateTarget(String(result.route), String(result.targetId || ""),
                       String(candidate.sourceKind || ""), String(result.runId || ""),
                       String(result.section || ""))
    }

    function updateDisposition(candidate, disposition) {
        if (!scenarioServiceEnabled()) {
            actionStatus = unconnectedDraftStatus("不允许未经授权的保存操作。")
            return
        }
        const ok = scenarioInsight.setDisposition(candidate.signature, disposition, 60)
        actionStatus = insightLastError() || (ok ? "状态已更新。" : "状态未核验。")
    }

    Component.onCompleted: {
        if (scenarioServiceEnabled())
            scenarioInsight.refreshCards()
    }

    ZDDialog {
        id: deleteConfirmation
        objectName: "scenarioDeleteConfirmation"
        modal: true
        title: "删除情境卡？"
        standardButtons: Dialog.Ok | Dialog.Cancel
        Label {
            width: Math.min(root.width - 72, 460)
            wrapMode: Text.Wrap
            text: "将删除选中的情境卡配置。它不会删除工作空间、工作流或其他目标。"
            color: Theme.Palette.textPrimary
        }
        onAccepted: {
            const card = root.pendingDeleteCard
            if (card && root.scenarioServiceEnabled())
                root.scenarioStatus = scenarioInsight.deleteScenarioCard(card.scenarioId, card.version, true)
                    ? "情境卡已删除并经读取核对。" : root.insightLastError()
            else if (card)
                root.scenarioStatus = root.unconnectedDraftStatus("不允许未经授权的保存操作。")
            root.pendingDeleteCard = null
            if (root.scenarioServiceEnabled())
                scenarioInsight.refreshCards()
        }
        onRejected: root.pendingDeleteCard = null
    }
    property var pendingDeleteCard: null

    ZDDialog {
        id: scenarioTargetPreview
        objectName: "scenarioTargetPreview"
        modal: true
        title: "预览建议入口"
        closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
        contentItem: Label {
            objectName: "scenarioTargetPreviewText"
            width: Math.min(root.width - 72, 460)
            wrapMode: Text.Wrap
            color: Theme.Palette.textPrimary
            text: root.pendingScenarioPreview
                ? "情境建议：" + root.pendingScenarioPreview.label
                    + "\n目标页面：" + root.pendingScenarioPreview.route
                    + "\n目标身份：" + root.pendingScenarioPreview.targetType
                    + (root.pendingScenarioPreview.targetId.length
                        ? " · " + root.pendingScenarioPreview.targetId : "")
                    + "\n确认后会重新读取来源与目标；此操作只导航，不授予权限或执行。"
                : "没有待预览的目标。"
        }
        footer: RowLayout {
            spacing: 8
            Item { Layout.fillWidth: true }
            ZDButton {
                objectName: "scenarioTargetPreviewCancel"
                text: "取消"
                onClicked: {
                    root.pendingScenarioPreview = null
                    scenarioTargetPreview.close()
                    root.actionStatus = "入口预览已取消；没有导航或执行。"
                }
            }
            ZDButton {
                objectName: "scenarioTargetPreviewConfirm"
                text: "重新核验并打开"
                enabled: root.pendingScenarioPreview !== null && root.scenarioServiceEnabled()
                onClicked: root.confirmScenarioTargetPreview()
            }
        }
        onClosed: root.pendingScenarioPreview = null
    }

    ScrollView {
        id: coordinationScroll
        objectName: "coordinationPageScroll"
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
                Item { Layout.fillWidth: true }
                ZDButton { objectName: "coordinationRefresh"; text: "刷新本地状态"; enabled: root.scenarioServiceEnabled(); onClicked: { if (root.scenarioServiceEnabled()) { scenarioInsight.refresh(); actionStatus = root.insightStatus() } } }
                ZDButton { objectName: "coordinationBackToFeatures"; text: "全部功能"; onClicked: root.navigate("all") }
            }
            StatusNotice {
                objectName: "coordinationServiceNotice"
                Layout.fillWidth: true
                Layout.leftMargin: Theme.Metrics.pageInset(root.width)
                Layout.rightMargin: Theme.Metrics.pageInset(root.width)
                warning: !root.scenarioServiceEnabled() || !root.insightSnapshot().readable
                text: ProductText.statusMessage(root.insightStatus()) + " 建议只提供入口，不是授权或执行。"
            }
            Label {
                objectName: "coordinationEvidenceStatus"
                Layout.fillWidth: true
                Layout.leftMargin: Theme.Metrics.pageInset(root.width)
                Layout.rightMargin: Theme.Metrics.pageInset(root.width)
                wrapMode: Text.Wrap
                color: root.insightSnapshot().readable
                    ? Theme.Palette.textMuted : Theme.Palette.warningStatus
                text: root.insightSnapshot().readable
                    ? "本地证据已读取；建议仍需回到来源复核。"
                    : "本地证据不可用或尚未读取：" + ProductText.statusMessage(root.insightStatus())
            }
            Label {
                objectName: "coordinationActionStatus"
                visible: root.actionStatus.length > 0 || root.insightLastError().length > 0
                Layout.fillWidth: true
                Layout.leftMargin: Theme.Metrics.pageInset(root.width)
                Layout.rightMargin: Theme.Metrics.pageInset(root.width)
                wrapMode: Text.Wrap
                color: Theme.Palette.warningStatus
                text: ProductText.statusMessage(root.actionStatus.length > 0 ? root.actionStatus : root.insightLastError())
            }
            SectionCard {
                Layout.fillWidth: true
                Layout.leftMargin: Theme.Metrics.pageInset(root.width)
                Layout.rightMargin: Theme.Metrics.pageInset(root.width)
                flat: true
                Flow {
                    Layout.fillWidth: true
                    spacing: 7
                    ButtonGroup {
                        id: coordinationSectionGroup
                        exclusive: true
                    }
                    Repeater {
                        model: [
                            {id:"tasks",label:"待处理事项"}, {id:"queue",label:"协调队列"},
                            {id:"task-history",label:"任务历史"},
                            {id:"insights",label:"本地洞察"},
                            {id:"proactive",label:"主动协调"}, {id:"scenarios",label:"情境卡"},
                            {id:"scenario-editor",label:"编辑情境卡"}
                        ]
                        delegate: ZDButton {
                            required property var modelData
                            objectName: "coordinationTab_" + modelData.id
                            text: modelData.label
                            checkable: true
                            ButtonGroup.group: coordinationSectionGroup
                            checked: root.selectedSection === modelData.id
                            highlighted: root.selectedSection === modelData.id
                            onClicked: root.selectSection(modelData.id)
                        }
                    }
                }

                ColumnLayout {
                    objectName: "coordinationQueueSection"
                    visible: root.selectedSection === "queue"
                    Layout.fillWidth: true
                    ZDButton {
                        objectName: "coordinationRefreshQueue"
                        text: "刷新队列与设备提醒"
                        enabled: root.scenarioServiceEnabled()
                        onClicked: if (root.scenarioServiceEnabled()) scenarioInsight.refreshCoordination()
                    }
                    Label {
                        objectName: "coordinationQueueStatus"
                        Layout.fillWidth: true
                        wrapMode: Text.Wrap
                        color: root.scenarioServiceEnabled() ? Theme.Palette.textMuted : Theme.Palette.warningStatus
                        text: root.scenarioServiceEnabled()
                            ? ProductText.statusMessage(scenarioInsight.coordinationStatus)
                            : "协调服务未连接；没有读取或处理任务。"
                    }
                    Label {
                        Layout.fillWidth: true
                        text: "队列仅作状态展示；本页不领取、不执行、不自动重试任务。"
                        color: Theme.Palette.textSubtle
                        wrapMode: Text.Wrap
                    }
                    Repeater {
                        model: root.scenarioServiceEnabled() ? scenarioInsight.coordinationJobs : []
                        delegate: Rectangle {
                            required property var modelData
                            Layout.fillWidth: true
                            implicitHeight: queueJobCard.implicitHeight + 20
                            radius: 9
                            color: Theme.Palette.surface
                            border.color: modelData.state === "unknown" ? Theme.Palette.borderWarning : Theme.Palette.borderSoft
                            ColumnLayout {
                                id: queueJobCard
                                anchors.fill: parent
                                anchors.margins: 10
                                Label {
                                    Layout.fillWidth: true
                                    text: modelData.priorityLabel + " · " + modelData.sourceLabel + " · " + modelData.jobLabel
                                    color: Theme.Palette.textPrimary
                                    font.weight: Font.DemiBold
                                    wrapMode: Text.Wrap
                                }
                                Label {
                                    Layout.fillWidth: true
                                    text: ProductText.statusMessage(modelData.stateLabel + (modelData.waitReason ? " · " + modelData.waitReason : ""))
                                        + (modelData.longWait ? " · 长时间等待需人工核验" : "")
                                    color: modelData.state === "unknown" || modelData.longWait
                                        ? Theme.Palette.warningStatus : Theme.Palette.textMuted
                                    wrapMode: Text.Wrap
                                }
                            }
                        }
                    }
                    Label {
                        visible: root.scenarioServiceEnabled() && scenarioInsight.coordinationJobs.length === 0
                            && !scenarioInsight.coordinationStatus.includes("失败")
                        Layout.fillWidth: true
                        text: "本次核验没有可展示的协调任务。"
                        color: Theme.Palette.textMuted
                        wrapMode: Text.Wrap
                    }
                    Label { Layout.fillWidth: true; text: "设备告警 · 确认只记录用户已查看；静默只影响提醒，不会解决底层事件。"; color: Theme.Palette.textPrimary; font.weight: Font.DemiBold; wrapMode: Text.Wrap }
                    Repeater {
                        model: root.scenarioServiceEnabled() ? scenarioInsight.coordinationAlerts : []
                        delegate: Rectangle {
                            required property var modelData
                            Layout.fillWidth: true
                            implicitHeight: alertCard.implicitHeight + 20
                            radius: 9
                            color: Theme.Palette.surface
                            border.color: modelData.state === "unknown" ? Theme.Palette.borderWarning : Theme.Palette.borderSoft
                            ColumnLayout {
                                id: alertCard
                                anchors.fill: parent
                                anchors.margins: 10
                                Label { Layout.fillWidth: true; text: modelData.title + " · " + ProductText.statusMessage(modelData.stateLabel) + " · " + ProductText.statusMessage(modelData.evidenceState); color: Theme.Palette.textPrimary; wrapMode: Text.Wrap }
                                Label { Layout.fillWidth: true; text: "出现次数 " + modelData.occurrenceCount + "；候选提醒不等于已确诊故障。"; color: Theme.Palette.textMuted; wrapMode: Text.Wrap }
                                Flow {
                                    Layout.fillWidth: true
                                    ZDButton {
                                        text: "确认已查看"
                                        enabled: root.scenarioServiceEnabled() && ["new", "ongoing", "silenced", "acknowledged"].indexOf(modelData.state) >= 0
                                        onClicked: scenarioInsight.acknowledgeCoordinationAlert(modelData.selectionKey)
                                    }
                                    ZDButton {
                                        text: "静默一小时"
                                        enabled: root.scenarioServiceEnabled() && ["new", "ongoing", "acknowledged", "silenced"].indexOf(modelData.state) >= 0
                                        onClicked: scenarioInsight.silenceCoordinationAlert(modelData.selectionKey)
                                    }
                                }
                            }
                        }
                    }
                    Label {
                        visible: root.scenarioServiceEnabled() && scenarioInsight.coordinationAlerts.length === 0
                        Layout.fillWidth: true
                        text: "没有可显示的设备提醒；若读取失败，请检查上方状态。"
                        color: Theme.Palette.textMuted
                        wrapMode: Text.Wrap
                    }
                }

                ColumnLayout {
                    visible: root.selectedSection === "tasks"
                    Layout.fillWidth: true
                    Label { Layout.fillWidth: true; wrapMode: Text.Wrap; color: Theme.Palette.textMuted; text: "以下仅列出已订阅的工作流或自动化事项；这不是完整任务表。" }
                    Repeater {
                        model: root.insightCandidates().filter(function(item) { return item.sourceKind !== "scenario" })
                        delegate: Rectangle {
                            required property var modelData
                            Layout.fillWidth: true
                            implicitHeight: attentionCard.implicitHeight + 22
                            radius: 10
                            color: Theme.Palette.surface
                            border.color: Theme.Palette.borderSoft
                            ColumnLayout {
                                id: attentionCard
                                anchors.fill: parent
                                anchors.margins: 10
                                Label { Layout.fillWidth: true; text: modelData.title + " · " + root.stateLabel(modelData.stateCode); color: Theme.Palette.textPrimary; font.weight: Font.DemiBold; wrapMode: Text.Wrap }
                                Label { Layout.fillWidth: true; text: modelData.why; color: Theme.Palette.textMuted; wrapMode: Text.Wrap }
                                ZDButton { text: "重新核验并打开来源"; onClicked: root.openAttention(modelData) }
                            }
                        }
                    }
                    Label { visible: root.insightSnapshot().readable && root.insightCandidates().filter(function(item) { return item.sourceKind !== "scenario" }).length === 0; text: "当前未读取到已订阅的待处理事项；这不代表整个任务系统无待办。"; color: Theme.Palette.textMuted; wrapMode: Text.Wrap; Layout.fillWidth: true }
                }

                ColumnLayout {
                    objectName: "coordinationTaskHistorySection"
                    visible: root.selectedSection === "task-history"
                    Layout.fillWidth: true
                    ZDButton {
                        objectName: "coordinationRefreshTaskHistory"
                        text: "刷新统一任务历史"
                        enabled: root.scenarioServiceEnabled()
                        onClicked: scenarioInsight.refreshTaskHistory()
                    }
                    Label {
                        objectName: "coordinationTaskHistoryStatus"
                        Layout.fillWidth: true
                        wrapMode: Text.Wrap
                        color: Theme.Palette.textMuted
                        text: root.scenarioServiceEnabled()
                            ? scenarioInsight.taskHistoryStatus
                            : "当前会话未连接任务历史；没有读取业务任务。"
                    }
                    Flow {
                        Layout.fillWidth: true
                        spacing: 8
                        ZDComboBox {
                            accessibleLabel: "任务类型筛选"
                            objectName: "coordinationTaskHistoryTypeFilter"
                            model: ["全部类型", "应用启动", "工作空间启动", "文件搜索", "文件预览",
                                "工作流", "自动化规则", "设备监测", "私人资料", "本地任务"]
                            currentIndex: Math.max(0, model.indexOf(scenarioInsight.taskHistoryTypeFilter))
                            enabled: root.scenarioServiceEnabled()
                            onActivated: scenarioInsight.setTaskHistoryTypeFilter(currentText)
                        }
                        ZDComboBox {
                            accessibleLabel: "任务状态筛选"
                            objectName: "coordinationTaskHistoryStatusFilter"
                            model: ["全部状态", "等待处理", "等待授权", "正在执行", "已完成记录",
                                "失败记录", "已取消记录", "等待资源", "需核查"]
                            currentIndex: Math.max(0, model.indexOf(scenarioInsight.taskHistoryStatusFilter))
                            enabled: root.scenarioServiceEnabled()
                            onActivated: scenarioInsight.setTaskHistoryStatusFilter(currentText)
                        }
                    }
                    Label {
                        objectName: "coordinationTaskApprovalSummary"
                        Layout.fillWidth: true
                        wrapMode: Text.Wrap
                        color: Theme.Palette.textMuted
                        text: root.scenarioServiceEnabled()
                            ? ("工作流审批记录 · 待处理 " + (scenarioInsight.taskHistoryApprovalSummary.pending || 0)
                                + "（当前有效 " + (scenarioInsight.taskHistoryApprovalSummary.activePending || 0)
                                + "）· 已同意 " + (scenarioInsight.taskHistoryApprovalSummary.approved || 0)
                                + " · 已拒绝 " + (scenarioInsight.taskHistoryApprovalSummary.rejected || 0)
                                + " · 已取消 " + (scenarioInsight.taskHistoryApprovalSummary.cancelled || 0)
                                + " · 已过期 " + (scenarioInsight.taskHistoryApprovalSummary.expired || 0)
                                + " · 已替代 " + (scenarioInsight.taskHistoryApprovalSummary.superseded || 0))
                            : "工作流审批记录未连接；没有读取业务数据库。"
                    }
                    Repeater {
                        model: root.scenarioServiceEnabled() ? scenarioInsight.taskHistory : []
                        delegate: Rectangle {
                            required property var modelData
                            objectName: "coordinationTaskHistory_" + modelData.selectionKey
                            Layout.fillWidth: true
                            implicitHeight: taskHistoryCard.implicitHeight + 20
                            radius: 9
                            color: Theme.Palette.surface
                            border.color: modelData.verification === "verified"
                                ? Theme.Palette.borderSoft : Theme.Palette.borderWarning
                            ColumnLayout {
                                id: taskHistoryCard
                                anchors.fill: parent
                                anchors.margins: 10
                                Label {
                                    Layout.fillWidth: true
                                    text: String(modelData.skill || "任务") + " · " + root.historyStatusLabel(modelData.status)
                                    color: Theme.Palette.textPrimary
                                    font.weight: Font.DemiBold
                                    wrapMode: Text.Wrap
                                }
                                Label {
                                    Layout.fillWidth: true
                                    text: "记录时间（本机） " + LocalTime.fromIso(modelData.createdAtUtc, true)
                                        + " · 事件 " + modelData.eventCount
                                        + " · 权限记录 " + modelData.auditCount
                                        + (modelData.auditTruncated ? "（仅显示最近部分）" : "")
                                    color: Theme.Palette.textMuted
                                    wrapMode: Text.Wrap
                                }
                                ZDButton {
                                    text: "查看脱敏事件与权限摘要"
                                    enabled: root.scenarioServiceEnabled()
                                    onClicked: scenarioInsight.selectTaskHistoryItem(modelData.selectionKey)
                                }
                            }
                        }
                    }
                    Label {
                        visible: root.scenarioServiceEnabled() && scenarioInsight.taskHistory.length === 0
                            && !scenarioInsight.taskHistoryStatus.includes("失败")
                        text: "当前筛选没有匹配记录；来源列表最多读取最近 50 条，审批汇总单独只读统计。"
                        color: Theme.Palette.textMuted
                        wrapMode: Text.Wrap
                        Layout.fillWidth: true
                    }
                    ColumnLayout {
                        objectName: "coordinationTaskHistoryDetail"
                        visible: Boolean(scenarioInsight.selectedTask.selectionKey)
                        Layout.fillWidth: true
                        Label {
                            Layout.fillWidth: true
                            text: "只读任务详情 · " + String(scenarioInsight.selectedTask.skill || "")
                                + " · " + String(scenarioInsight.selectedTask.status || "需核查")
                            color: Theme.Palette.textPrimary
                            font.weight: Font.DemiBold
                            wrapMode: Text.Wrap
                        }
                        Repeater {
                            model: scenarioInsight.selectedTask.events || []
                            delegate: Label {
                                required property var modelData
                                Layout.fillWidth: true
                                text: "事件：" + root.historyEventLabel(modelData.event) + " · " + root.historyStatusLabel(modelData.status)
                                    + " · 本机时间 " + LocalTime.fromIso(modelData.timeUtc, true)
                                color: Theme.Palette.textMuted
                                wrapMode: Text.Wrap
                            }
                        }
                        Repeater {
                            model: scenarioInsight.selectedTask.permissionDecisions || []
                            delegate: Label {
                                required property var modelData
                                Layout.fillWidth: true
                                text: "权限记录：" + root.historyActionLabel(modelData.action) + " · " + root.historyDecisionLabel(modelData.decision)
                                    + " · 本机时间 " + LocalTime.fromIso(modelData.timeUtc, true)
                                color: Theme.Palette.textMuted
                                wrapMode: Text.Wrap
                            }
                        }
                        Label {
                            Layout.fillWidth: true
                            text: "不显示任务正文、结果详细载荷、本机路径或审计原因；历史只读，不会重试任务。"
                            color: Theme.Palette.textSubtle
                            wrapMode: Text.Wrap
                        }
                    }
                    ColumnLayout {
                        objectName: "coordinationStandalonePermissionHistory"
                        Layout.fillWidth: true
                        spacing: 8
                        Label {
                            objectName: "coordinationStandalonePermissionHeading"
                            Layout.fillWidth: true
                            text: "独立权限记录（不关联任务）"
                            color: Theme.Palette.textPrimary
                            font.weight: Font.DemiBold
                        }
                        Label {
                            objectName: "coordinationStandalonePermissionStatus"
                            Layout.fillWidth: true
                            text: root.scenarioServiceEnabled()
                                ? scenarioInsight.standalonePermissionAuditStatus
                                : (!root.hasScenarioInsight()
                                    ? "当前会话未连接权限记录；没有读取业务数据库。"
                                    : scenarioInsight.standalonePermissionAuditStatus)
                            color: Theme.Palette.textMuted
                            wrapMode: Text.Wrap
                        }
                        Repeater {
                            model: root.scenarioServiceEnabled()
                                ? scenarioInsight.standalonePermissionAudits : []
                            delegate: Rectangle {
                                required property var modelData
                                objectName: "coordinationStandalonePermission_" + modelData.recordKey
                                Layout.fillWidth: true
                                implicitHeight: standaloneAuditColumn.implicitHeight + 16
                                radius: 8
                                color: Theme.Palette.surface
                                border.color: modelData.verification === "verified"
                                    ? Theme.Palette.borderSoft : Theme.Palette.borderWarning
                                ColumnLayout {
                                    id: standaloneAuditColumn
                                    anchors.fill: parent
                                    anchors.margins: 8
                                    Label {
                                        Layout.fillWidth: true
                                        text: modelData.category + " · " + modelData.action
                                        color: Theme.Palette.textPrimary
                                        font.weight: Font.DemiBold
                                        wrapMode: Text.Wrap
                                    }
                                    Label {
                                        Layout.fillWidth: true
                                        text: root.historyDecisionLabel(modelData.decision) + " · 本机时间 " + LocalTime.fromIso(modelData.timeUtc, true)
                                        color: modelData.verification === "verified"
                                            ? Theme.Palette.textMuted : Theme.Palette.warningStatus
                                        wrapMode: Text.Wrap
                                    }
                                }
                            }
                        }
                        ZDButton {
                            objectName: "coordinationLoadMoreStandalonePermissionAudits"
                            visible: root.scenarioServiceEnabled()
                                && scenarioInsight.standalonePermissionAuditHasMore
                            enabled: visible
                            text: "读取更早的权限记录"
                            onClicked: scenarioInsight.loadMoreStandalonePermissionAudits()
                        }
                        Label {
                            visible: root.scenarioServiceEnabled()
                                && scenarioInsight.standalonePermissionAudits.length === 0
                                && scenarioInsight.standalonePermissionAuditStatus.includes("没有独立权限审计记录")
                            text: "暂无不关联具体任务的权限记录。"
                            color: Theme.Palette.textMuted
                            wrapMode: Text.Wrap
                            Layout.fillWidth: true
                        }
                        Label {
                            Layout.fillWidth: true
                            text: "独立权限记录为只读摘要；不显示目标路径、正文、审计原因或原始数据库字段。"
                            color: Theme.Palette.textSubtle
                            wrapMode: Text.Wrap
                        }
                    }
                }

                ColumnLayout {
                    visible: root.selectedSection === "insights"
                    Layout.fillWidth: true
                    Label { Layout.fillWidth: true; text: "设备状态说明"; color: Theme.Palette.textPrimary; font.weight: Font.DemiBold }
                    Label { objectName: "localDeviceInsightSummary"; Layout.fillWidth: true; text: root.insightInsights().device ? root.insightInsights().device.summary : "尚未刷新；状态未知。"; color: Theme.Palette.dataText; wrapMode: Text.Wrap }
                    Label { Layout.fillWidth: true; text: "设备结论状态：" + root.stateLabel(root.insightInsights().device ? root.insightInsights().device.state : "unknown") + "。候选异常不等于确诊故障。"; color: Theme.Palette.warningStatus; wrapMode: Text.Wrap }
                    Repeater { model: root.insightInsights().device ? root.insightInsights().device.evidence || [] : []; delegate: Label { required property string modelData; Layout.fillWidth: true; text: "证据：" + modelData; color: Theme.Palette.textMuted; wrapMode: Text.Wrap } }
                    Label { Layout.fillWidth: true; text: "今日摘要"; color: Theme.Palette.textPrimary; font.weight: Font.DemiBold }
                    Repeater {
                        model: root.insightInsights().brief ? root.insightInsights().brief.items || [] : []
                        delegate: Rectangle {
                            required property var modelData
                            Layout.fillWidth: true
                            implicitHeight: briefCard.implicitHeight + 20
                            radius: 8
                            color: Theme.Palette.surfaceInfo
                            ColumnLayout {
                                id: briefCard
                                anchors.fill: parent
                                anchors.margins: 10
                                Label {
                                    Layout.fillWidth: true
                                    text: modelData.title + "\n" + modelData.summary
                                        + (modelData.timestampUtc ? "\n记录时间（本机）：" + LocalTime.fromIso(modelData.timestampUtc, true) : "")
                                    color: Theme.Palette.infoText
                                    wrapMode: Text.Wrap
                                }
                                ZDButton {
                                    objectName: "todayBriefEntry_" + String(modelData.itemId || "")
                                    Layout.alignment: Qt.AlignLeft
                                    text: "打开对应模块"
                                    enabled: root.scenarioServiceEnabled()
                                    onClicked: root.openBriefItem(modelData.itemId)
                                }
                            }
                        }
                    }
                    Repeater { model: root.insightInsights().brief ? root.insightInsights().brief.notices || [] : []; delegate: Label { required property string modelData; Layout.fillWidth: true; text: modelData; color: Theme.Palette.textMuted; wrapMode: Text.Wrap } }
                    Label { visible: root.insightSnapshot().readable && root.insightInsights().brief && root.insightInsights().brief.items.length === 0; Layout.fillWidth: true; text: "本次摘要没有可显示的条目；请结合明示的未知或不可用说明判断。"; color: Theme.Palette.textMuted; wrapMode: Text.Wrap }
                }

                ColumnLayout {
                    visible: root.selectedSection === "proactive"
                    Layout.fillWidth: true
                    Flow {
                        Layout.fillWidth: true
                        ZDCheckBox { objectName: "coordinationPaused"; text: "暂停建议更新"; checked: root.insightSnapshot().paused; enabled: root.scenarioServiceEnabled(); onToggled: if (root.scenarioServiceEnabled()) scenarioInsight.setGlobalControls(checked, root.insightSnapshot().doNotDisturb) }
                        ZDCheckBox { objectName: "coordinationDoNotDisturb"; text: "免打扰"; checked: root.insightSnapshot().doNotDisturb; enabled: root.scenarioServiceEnabled(); onToggled: if (root.scenarioServiceEnabled()) scenarioInsight.setGlobalControls(root.insightSnapshot().paused, checked) }
                        ZDCheckBox { objectName: "workflowAttentionSubscription"; text: "关注工作流"; checked: root.insightSnapshot().workflowAttention; enabled: root.scenarioServiceEnabled(); onToggled: if (root.scenarioServiceEnabled()) scenarioInsight.setSubscription("workflow", checked) }
                        ZDCheckBox { objectName: "automationAttentionSubscription"; text: "关注自动化"; checked: root.insightSnapshot().automationAttention; enabled: root.scenarioServiceEnabled(); onToggled: if (root.scenarioServiceEnabled()) scenarioInsight.setSubscription("automation", checked) }
                    }
                    Repeater {
                        model: root.insightCandidates()
                        delegate: Rectangle {
                            required property var modelData
                            Layout.fillWidth: true
                            implicitHeight: proactiveCard.implicitHeight + 22
                            radius: 10
                            color: Theme.Palette.surface
                            border.color: Theme.Palette.borderSoft
                            ColumnLayout {
                                id: proactiveCard
                                anchors.fill: parent
                                anchors.margins: 10
                                Label { Layout.fillWidth: true; text: modelData.title + " · " + root.stateLabel(modelData.stateCode); color: Theme.Palette.textPrimary; font.weight: Font.DemiBold; wrapMode: Text.Wrap }
                                Label { Layout.fillWidth: true; text: "重要程度：" + modelData.priority + " · 证据时效：" + modelData.freshness + (modelData.evidenceTime ? " · " + modelData.evidenceTime : ""); color: Theme.Palette.textMuted; wrapMode: Text.Wrap }
                                Label { Layout.fillWidth: true; text: modelData.why; color: Theme.Palette.dataText; wrapMode: Text.Wrap }
                                Flow {
                                    Layout.fillWidth: true
                                    spacing: 6
                                    ZDButton { text: "重新核验并打开"; onClicked: root.openAttention(modelData) }
                                    ZDButton { text: "忽略提醒"; onClicked: root.updateDisposition(modelData, "ignored") }
                                    ZDButton { text: "稍后提醒"; onClicked: root.updateDisposition(modelData, "snoozed") }
                                    ZDButton { visible: modelData.sourceKind !== "scenario"; text: "标记已处理"; onClicked: root.updateDisposition(modelData, "resolved") }
                                }
                            }
                        }
                    }
                    Label { visible: root.insightSnapshot().readable && root.insightCandidates().length === 0; Layout.fillWidth: true; text: "本地来源本次没有活动提醒；来源仍由各自模块管理。"; color: Theme.Palette.textMuted; wrapMode: Text.Wrap }
                    Label { text: "最近处理状态"; color: Theme.Palette.textPrimary; font.weight: Font.DemiBold }
                    Repeater {
                        model: root.insightHistory()
                        delegate: Label {
                            required property var modelData
                            Layout.fillWidth: true
                            text: root.stateLabel(modelData.stateCode) + " · " + ProductText.statusMessage(modelData.disposition) + " · " + ProductText.statusMessage(modelData.freshness)
                            color: Theme.Palette.textMuted
                            wrapMode: Text.Wrap
                        }
                    }
                    Label { visible: root.insightSnapshot().truncatedCount > 0; text: "部分历史超出当前有界展示，未全部载入。"; color: Theme.Palette.warningStatus; wrapMode: Text.Wrap }
                }

                ColumnLayout {
                    visible: root.selectedSection === "scenarios"
                    Layout.fillWidth: true
                    RowLayout {
                        Layout.fillWidth: true
                        Label { Layout.fillWidth: true; text: "情境卡 · 仅显示当前已读取的记录"; color: Theme.Palette.textMuted; wrapMode: Text.Wrap }
                        ZDButton { objectName: "newScenarioCard"; text: "新建情境卡"; enabled: true; onClicked: root.beginNewScenario() }
                        ZDButton { text: "刷新目录"; enabled: root.scenarioServiceEnabled(); onClicked: if (root.scenarioServiceEnabled()) scenarioInsight.refreshCards() }
                    }
                    Repeater {
                        model: root.insightCards()
                        delegate: SectionCard {
                            id: scenarioCardDelegate
                            required property var modelData
                            Layout.fillWidth: true
                            title: modelData.name + " · v" + modelData.version
                            subtitle: modelData.description + "\n规则状态：" + (modelData.enabled ? "启用" : "停用") + " · 主动建议：" + (modelData.proactiveEnabled ? "开启" : "关闭")
                            Label { Layout.fillWidth: true; text: root.scenarioConditionSummary(modelData.conditions); color: Theme.Palette.textMuted; wrapMode: Text.Wrap }
                            Repeater {
                                model: modelData.items || []
                                delegate: Label {
                                    required property var modelData
                                    required property int index
                                    Layout.fillWidth: true
                                    text: "入口 " + (modelData.itemOrder + 1) + "：" + root.targetLabel({target_type:modelData.targetType,target_id:modelData.targetId})
                                    color: Theme.Palette.dataText
                                    wrapMode: Text.Wrap
                                }
                            }
                            Flow {
                                Layout.fillWidth: true
                                spacing: 6
                                ZDButton { text: "编辑"; onClicked: root.editScenario(scenarioCardDelegate.modelData) }
                                ZDButton { text: scenarioCardDelegate.modelData.enabled ? "停用" : "启用"; enabled: root.scenarioServiceEnabled(); onClicked: { if (root.scenarioServiceEnabled()) { scenarioInsight.setCardEnabled(scenarioCardDelegate.modelData.scenarioId, scenarioCardDelegate.modelData.version, !scenarioCardDelegate.modelData.enabled); scenarioInsight.refreshCards() } } }
                                ZDButton { text: scenarioCardDelegate.modelData.proactiveEnabled ? "关闭主动建议" : "开启主动建议"; enabled: root.scenarioServiceEnabled() && scenarioCardDelegate.modelData.enabled; onClicked: if (root.scenarioServiceEnabled()) scenarioInsight.setProactiveEnabled(scenarioCardDelegate.modelData.scenarioId, !scenarioCardDelegate.modelData.proactiveEnabled) }
                                ZDButton { text: "删除…"; enabled: root.scenarioServiceEnabled(); onClicked: { root.pendingDeleteCard = scenarioCardDelegate.modelData; deleteConfirmation.open() } }
                            }
                            Label { visible: root.insightSnapshot().readable; Layout.fillWidth: true; text: "本次建议状态：" + root.stateLabel(root.recommendationState(scenarioCardDelegate.modelData.scenarioId)); color: Theme.Palette.warningStatus; wrapMode: Text.Wrap }
                            Label {
                                objectName: "scenarioFivePartExplanation_" + scenarioCardDelegate.modelData.scenarioId
                                visible: root.insightSnapshot().readable && Object.keys(root.recommendationExplanation(scenarioCardDelegate.modelData.scenarioId)).length > 0
                                Layout.fillWidth: true
                                text: {
                                    const value = root.recommendationExplanation(scenarioCardDelegate.modelData.scenarioId)
                                    return "结论：" + String(value.conclusion || "状态未知")
                                           + "\n依据：" + String(value.basis || "无可用依据")
                                           + "\n时效：" + String(value.timeliness || "未知")
                                           + "\n限制：" + String(value.limitations || "状态未知；不能推断正常")
                                           + "\n安全下一步：" + String(value.safeNextStep || "回到原业务页面核验")
                                }
                                color: Theme.Palette.textBody
                                wrapMode: Text.Wrap
                            }
                            Repeater {
                                model: root.recommendationItems(scenarioCardDelegate.modelData.scenarioId)
                                delegate: RowLayout {
                                    required property var modelData
                                    Layout.fillWidth: true
                                    Label { Layout.fillWidth: true; text: "证据状态：" + root.stateLabel(modelData.state) + " · " + modelData.label + "\n" + ProductText.statusMessage(modelData.reason); color: Theme.Palette.textMuted; wrapMode: Text.Wrap }
                                    ZDButton {
                                        objectName: "scenarioTargetPreview_" + String(scenarioCardDelegate.modelData.scenarioId)
                                            + "_" + String(modelData.itemOrder)
                                        text: "预览入口…"
                                        enabled: ["available", "ready", "attention"].indexOf(modelData.state) >= 0
                                        onClicked: root.prepareScenarioTarget(scenarioCardDelegate.modelData, modelData)
                                    }
                                }
                            }
                        }
                    }
                    Label { visible: root.scenarioServiceEnabled() && root.insightCards().length === 0; text: "当前没有已保存情境卡；目录读取与刷新状态见上方。"; color: Theme.Palette.textMuted; wrapMode: Text.Wrap }
                }

                GridLayout {
                    id: scenarioEditorGrid
                    visible: root.selectedSection === "scenario-editor"
                    Layout.fillWidth: true
                    columns: root.width >= 1000 ? 2 : 1
                    rowSpacing: 9
                    columnSpacing: 16
                    Label { text: root.scenarioId.length ? "编辑已保存情境卡 · 第 " + root.scenarioVersion + " 版" : "新情境卡草稿"; color: Theme.Palette.textPrimary; font.weight: Font.DemiBold; Layout.columnSpan: scenarioEditorGrid.columns }
                    ZDTextField { objectName: "scenarioDraftName"; Layout.fillWidth: true; Layout.columnSpan: scenarioEditorGrid.columns; placeholderText: "情境名称"; text: root.scenarioName; onTextEdited: { root.scenarioName = text; root.syncDraftDirty() } }
                    ZDTextArea { objectName: "scenarioDraftDescription"; Layout.fillWidth: true; Layout.preferredHeight: 64; Layout.columnSpan: scenarioEditorGrid.columns; placeholderText: "说明（不代表事实或执行许可）"; text: root.scenarioDescription; wrapMode: TextEdit.Wrap; onTextChanged: if (activeFocus && !root.suppressDraftTracking) { root.scenarioDescription = text; root.syncDraftDirty() } }
                    Label { text: "入口目标"; color: Theme.Palette.textMuted; Layout.columnSpan: scenarioEditorGrid.columns }
                    RowLayout {
                        Layout.fillWidth: true
                        Layout.columnSpan: scenarioEditorGrid.columns
                        ZDComboBox {
                            accessibleLabel: "情境目标"
                            id: scenarioTarget
                            objectName: "scenarioTargetSelector"
                            Layout.fillWidth: true
                            model: root.insightTargets()
                            textRole: "label"
                            enabled: root.scenarioServiceEnabled()
                            Component.onCompleted: {
                                popup.objectName = "scenarioTargetPopup"
                                if (Overlay.overlay)
                                    popup.parent = Overlay.overlay
                            }
                        }
                        ZDButton { objectName: "addScenarioTarget"; text: "添加入口"; enabled: root.scenarioServiceEnabled(); onClicked: root.addTarget() }
                    }
                    Repeater {
                        model: root.draftItems
                        delegate: RowLayout {
                            required property var modelData
                            required property int index
                            Layout.fillWidth: true
                            Layout.columnSpan: scenarioEditorGrid.columns
                            Label { Layout.fillWidth: true; text: (index + 1) + ". " + root.targetLabel(modelData); color: Theme.Palette.dataText; wrapMode: Text.Wrap }
                            ZDButton { objectName: "scenarioTargetMoveUp_" + index; text: "上移"; enabled: index > 0; onClicked: root.moveTarget(index, -1) }
                            ZDButton { objectName: "scenarioTargetMoveDown_" + index; text: "下移"; enabled: index < root.draftItems.length - 1; onClicked: root.moveTarget(index, 1) }
                            ZDButton { text: "移除"; onClicked: root.removeTarget(index) }
                        }
                    }
                    Label { text: "固定条件（最多4项，全部满足才推荐；不执行自由表达式）"; color: Theme.Palette.textMuted; wrapMode: Text.Wrap; Layout.columnSpan: scenarioEditorGrid.columns }
                    Repeater {
                        objectName: "scenarioConditionRows"
                        model: root.conditionDrafts
                        delegate: RowLayout {
                            objectName: "scenarioConditionRow_" + index
                            required property var modelData
                            required property int index
                            Layout.fillWidth: true
                            Layout.columnSpan: scenarioEditorGrid.columns
                            ZDComboBox {
                                accessibleLabel: "条件类型"
                                objectName: index === 0 ? "scenarioConditionType" : "scenarioConditionType_" + index
                                Layout.fillWidth: true
                                model: root.conditionTypeOptions(index)
                                textRole: "label"
                                currentIndex: root.conditionTypeIndex(index)
                                onCurrentIndexChanged: {
                                    const options = root.conditionTypeOptions(index)
                                    const selected = options[currentIndex]
                                    if (selected && selected.key !== root.conditionDraft(index).key)
                                        root.updateConditionType(index, selected.key)
                                }
                            }
                            ZDComboBox {
                                accessibleLabel: "条件取值"
                                objectName: index === 0 ? "scenarioConditionValue" : "scenarioConditionValue_" + index
                                Layout.fillWidth: true
                                model: root.conditionValueOptions(index)
                                textRole: "label"
                                currentIndex: root.conditionValueIndex(index)
                                enabled: Boolean(root.conditionDraft(index).key)
                                onCurrentIndexChanged: {
                                    const options = root.conditionValueOptions(index)
                                    const selected = options[currentIndex]
                                    if (selected && selected.value !== root.conditionDraft(index).value)
                                        root.updateConditionValue(index, selected.value)
                                }
                            }
                            ZDButton {
                                objectName: "removeScenarioCondition_" + index
                                text: "移除条件"
                                enabled: root.conditionDrafts.length > 1 || Boolean(modelData.key)
                                onClicked: root.removeScenarioCondition(index)
                            }
                        }
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        Layout.columnSpan: scenarioEditorGrid.columns
                        ZDButton {
                            objectName: "addScenarioCondition"
                            text: "添加固定条件"
                            enabled: root.scenarioServiceEnabled()
                                && root.conditionDrafts.length < root.conditionOptions.length
                                && Object.keys(root.conditionsForSave() || {}).length < 4
                            onClicked: root.addScenarioCondition()
                        }
                        Label {
                            Layout.fillWidth: true
                            text: "最多4个固定条件；全部满足才推荐，证据缺失仍显示未知。"
                            color: Theme.Palette.textSubtle
                            wrapMode: Text.Wrap
                        }
                    }
                    Label { objectName: "scenarioDraftStatus"; Layout.fillWidth: true; Layout.columnSpan: scenarioEditorGrid.columns; text: root.scenarioStatus; color: Theme.Palette.warningStatus; wrapMode: Text.Wrap }
                    Flow {
                        Layout.fillWidth: true
                        Layout.columnSpan: scenarioEditorGrid.columns
                        spacing: 8
                        ZDButton { objectName: "cancelScenarioDraft"; text: "取消草稿"; onClicked: root.cancelScenario() }
                        ZDButton { objectName: "saveScenarioCard"; text: "保存情境卡"; enabled: root.scenarioServiceEnabled(); onClicked: root.saveScenario() }
                    }
                    Label { Layout.fillWidth: true; Layout.columnSpan: scenarioEditorGrid.columns; text: "保存或启用情境卡只影响本地建议；打开目标仍会重新核验，不会启动或批准任何操作。"; color: Theme.Palette.textMuted; wrapMode: Text.Wrap }
                }
            }
            Item { Layout.preferredHeight: 16 }
        }
    }

    Connections {
        target: scenarioTarget.popup
        function onAboutToShow() { root.positionScenarioTargetPopup() }
        function onOpened() { Qt.callLater(root.positionScenarioTargetPopup) }
    }

    Connections {
        target: coordinationScroll.contentItem
        ignoreUnknownSignals: true
        function onContentYChanged() { root.dismissScenarioTargetPopup() }
        function onContentXChanged() { root.dismissScenarioTargetPopup() }
    }

    Connections {
        target: scenarioTarget.popup ? scenarioTarget.popup.parent : null
        ignoreUnknownSignals: true
        function onWidthChanged() { root.dismissScenarioTargetPopup() }
        function onHeightChanged() { root.dismissScenarioTargetPopup() }
    }

    function recommendationFor(scenario_id) {
        const rows = insightRecommendations()
        for (let index = 0; index < rows.length; index++)
            if (rows[index].scenarioId === scenario_id) return rows[index]
        return null
    }
    function recommendationState(scenario_id) {
        const row = recommendationFor(scenario_id)
        return row ? row.state : "unknown"
    }
    function recommendationItems(scenario_id) {
        const row = recommendationFor(scenario_id)
        return row ? row.items : []
    }
    function recommendationExplanation(scenario_id) {
        const row = recommendationFor(scenario_id)
        return row && row.explanation ? row.explanation : ({})
    }
}
