import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../theme" as Theme

Item {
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
    property string scenarioStatus: "情境服务未接入；页面草稿不会保存到本地服务。"
    property string actionStatus: ""
    property var conditionOptions: [
        { label: "不附加设备条件", key: "" },
        { label: "供电状态", key: "power_state" },
        { label: "设备状态", key: "device_state" },
        { label: "任务队列拥挤", key: "queue_congested" },
        { label: "已配置目标", key: "targets_configured" }
    ]

    function selectSection(value) {
        if (["tasks", "insights", "proactive", "scenarios", "scenario-editor"].indexOf(value) < 0)
            return false
        selectedSection = value
        return true
    }

    function draftSignature() {
        return JSON.stringify([scenarioId, scenarioVersion, scenarioName, scenarioDescription,
                               draftItems, conditionsForSave()])
    }

    function syncDraftDirty() {
        scenarioInsight.setDraftDirty(draftSignature() !== savedDraftSignature)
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
        return labels[String(value || "")] || String(value || "状态未知")
    }

    function beginNewScenario() {
        scenarioId = ""
        scenarioVersion = 0
        scenarioName = ""
        scenarioDescription = ""
        draftItems = []
        conditionType.currentIndex = 0
        conditionValue.currentIndex = 0
        savedDraftSignature = draftSignature()
        scenarioInsight.setDraftDirty(false)
        scenarioStatus = "新情境卡草稿；尚未保存，也不会触发建议。"
        selectSection("scenario-editor")
    }

    function editScenario(card) {
        scenarioId = String(card.scenarioId || "")
        scenarioVersion = Number(card.version || 0)
        scenarioName = String(card.name || "")
        scenarioDescription = String(card.description || "")
        draftItems = (card.items || []).map(function (item) {
            return { target_type: String(item.targetType), target_id: String(item.targetId) }
        })
        const conditions = card.conditions || {}
        const keys = Object.keys(conditions)
        conditionType.currentIndex = 0
        if (keys.length) {
            for (let index = 0; index < conditionOptions.length; index++) {
                if (conditionOptions[index].key === keys[0]) {
                    conditionType.currentIndex = index
                    break
                }
            }
            Qt.callLater(function () {
                const value = conditions[keys[0]]
                for (let index = 0; index < conditionValue.model.length; index++) {
                    if (conditionValue.model[index].value === value) {
                        conditionValue.currentIndex = index
                        break
                    }
                }
                root.savedDraftSignature = root.draftSignature()
                scenarioInsight.setDraftDirty(false)
            })
        } else {
            savedDraftSignature = draftSignature()
            scenarioInsight.setDraftDirty(false)
        }
        scenarioStatus = "正在编辑已保存版本 v" + scenarioVersion + "；保存时会按版本核验。"
        selectSection("scenario-editor")
    }

    function 