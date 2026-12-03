import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../theme" as Theme

Item {
    id: root
    objectName: "genericSkillsCatalogPage"
    signal navigate(string route)
    readonly property var bridge: typeof skillCatalog !== "undefined" ? skillCatalog : null
    readonly property var entries: typeof skillCatalog !== "undefined" && skillCatalog
        ? skillCatalog.items : []
    property string pendingToken: ""
    property string pendingName: ""
    property bool pendingEnabled: false
    property string actionStatus: ""

    function statusColor(value) {
        const text = String(value || "")
        if (/(未知|不可用|未授权|失败|冲突|阻断|撤销|未接入)/.test(text))
            return Theme.Palette.warningText
        if (/(已启用|已完成|可用|通过)/.test(text))
            return Theme.Palette.infoText
        return Theme.Palette.textSecondary
    }

    function requestStateChange(skillId, enabled) {
        if (!skillCatalog || !skillCatalog.prepareStateChange) return
        const intent = skillCatalog.prepareStateChange(skillId, enabled)
        if (!intent || !intent.success) {
            actionStatus = intent && intent.message ? String(intent.message) : "无法准备技能状态变更。"
            return
        }
        pendingToken = String(intent.token || "")
        pendingName = String(intent.name || "")
        pendingEnabled = Boolean(intent.enabled)
        actionStatus = String(intent.message || "")
        skillStateDialog.open()
    }

    function confirmStateChange() {
        const token = pendingToken
        pendingToken = ""
        const ok = Boolean(skillCatalog && skillCatalog.confirmStateChange
            && skillCatalog.confirmStateChange(token))
        actionStatus = ok ? "技能登记状态已更新；对应权限仍需在具体功能中单独确认。"
            : (skillCatalog && skillCatalog.status ? String(skillCatalog.status) : "技能状态未改变。")
        skillStateDialog.close()
    }

    function cancelStateChange() {
        const token = pendingToken
        pendingToken = ""
        if (skillCatalog && skillCatalog.cancelStateChange) skillCatalog.cancelStateChange(token)
        actionStatus = "已取消技能状态变更；没有写入。"
        skillStateDialog.close()
    }

    function invokeSkill(skillId) {
        if (!skillCatalog || !skillCatalog.invokeSkill) {
            actionStatus = "统一技能调用入口不可用；没有执行操作。"
            return
        }
        const result = skillCatalog.invokeSkill(String(skillId || ""))
        actionStatus = result && result.message
            ? String(result.message) : "技能路由结果未知；没有重试。"
    }
    ScrollView {
        objectName: "skillsCatalogScroll"
        anchors.fill: parent
        clip: true
        ScrollBar.vertical: ZDScrollBar { policy: ScrollBar.AsNeeded }
        contentWidth: availableWidth
        ColumnLayout {
            width: parent.width
            spacing: Theme.Palette.contentSpacing
            RowLayout {
                Layout.fillWidth: true
                Layout.leftMargin: Theme.Palette.pageMargin
                Layout.rightMargin: Theme.Palette.pageMargin
                Layout.topMargin: Theme.Palette.pageMargin
                Label { Layout.fillWidth: true; text: "通用技能目录"; color: Theme.Palette.textPrimary; font.pixelSize: 24; font.weight: Font.DemiBold }
                ZDButton { objectName: "skillsCatalogBackToFeatures"; text: "全部功能"; onClicked: root.navigate("all") }
            }
            StatusNotice {
                objectName: "skillsCatalogNotice"
                Layout.fillWidth: true
                Layout.leftMargin: Theme.Palette.pageMargin
                Layout.rightMargin: Theme.Palette.pageMargin
                warning: true
                text: root.bridge && root.bridge.connected
                    ? "目录状态来自掌灯内置技能列表。启用/停用需明确确认；登记状态不授予权限、不启动目标，具体调用仍由对应业务模块复核。个人技能卡由另一页面管理。"
                    : "此目录显示应用随附的技能声明；当前会话未连接注册表，状态不可核验。这里不能启动任意技能。"
            }
            GridLayout {
                id: skillsGrid
                objectName: "skillsCatalogGrid"
                Layout.fillWidth: true
                Layout.leftMargin: Theme.Palette.pageMargin
                Layout.rightMargin: Theme.Palette.pageMargin
                columns: width >= 1040 ? 2 : 1
                columnSpacing: Theme.Palette.contentSpacing
                rowSpacing: Theme.Palette.contentSpacing
                Repeater {
                    model: root.entries
                    delegate: SectionCard {
                        required property var modelData
                        objectName: "genericSkill_" + modelData.skill_id
                        Layout.fillWidth: true
                        Layout.minimumWidth: 0
                        Layout.preferredWidth: skillsGrid.columns === 2
                            ? (skillsGrid.width - skillsGrid.columnSpacing) / 2
                            : skillsGrid.width
                        title: modelData.name + " · v" + modelData.version
                        subtitle: modelData.purpose
                        ColumnLayout {
                            Layout.fillWidth: true
                            Label {
                                Layout.fillWidth: true
                                text: "来源：" + modelData.source
                                color: Theme.Palette.textMuted
                                wrapMode: Text.Wrap
                            }
                            Label {
                                Layout.fillWidth: true
                                text: "声明权限：" + modelData.permissions.join("、")
                                color: Theme.Palette.textBody
                                wrapMode: Text.Wrap
                            }
                            Label {
                                Layout.fillWidth: true
                                text: "启用状态：" + modelData.enabled_status
                                color: root.statusColor(modelData.enabled_status)
                                wrapMode: Text.Wrap
                            }
                            Label {
                                Layout.fillWidth: true
                                text: "执行资格：" + modelData.execution_eligibility
                                color: root.statusColor(modelData.execution_eligibility)
                                wrapMode: Text.Wrap
                            }
                            Flow {
                                Layout.fillWidth: true
                                spacing: 8
                                ZDButton {
                                    visible: Boolean(root.bridge && root.bridge.connected)
                                    objectName: "toggleSkill_" + modelData.skill_id
                                    text: modelData.enabled ? "停用登记" : "启用登记"
                                    onClicked: root.requestStateChange(modelData.skill_id, !modelData.enabled)
                                }
                                ZDButton {
                                    visible: Boolean(modelData.route)
                                    objectName: "openSkillRoute_" + modelData.skill_id
                                    text: modelData.invocation_available === false
                                        ? "调用不可用" : "进入统一调用流程"
                                    onClicked: root.invokeSkill(modelData.skill_id)
                                }
                            }
                        }
                    }
                }
            }
            StatusNotice {
                visible: root.actionStatus.length > 0 || Boolean(root.bridge && root.bridge.connected)
                Layout.fillWidth: true
                Layout.leftMargin: Theme.Palette.pageMargin
                Layout.rightMargin: Theme.Palette.pageMargin
                text: root.actionStatus.length > 0 ? root.actionStatus
                    : (root.bridge && root.bridge.status ? String(root.bridge.status) : "技能状态不可用。")
            }
            StatusNotice {
                visible: root.entries.length === 0
                Layout.fillWidth: true
                Layout.leftMargin: Theme.Palette.pageMargin
                Layout.rightMargin: Theme.Palette.pageMargin
                warning: !(root.bridge && root.bridge.connected)
                text: root.bridge && root.bridge.connected
                    ? "当前没有可显示的技能声明。"
                    : "技能清单不可用；当前无法读取声明。"
            }
            Item { Layout.preferredHeight: 16 }
        }
    }

    ZDDialog {
        id: skillStateDialog
        objectName: "skillStateConfirmation"
        modal: true
        focus: true
        title: root.pendingEnabled ? "确认启用技能登记" : "确认停用技能登记"
        width: Math.min(root.width - 40, 500)
        anchors.centerIn: Overlay.overlay
        standardButtons: Dialog.NoButton
        contentItem: Label {
            objectName: "skillStateConfirmationNotice"
            width: parent.width
            wrapMode: Text.Wrap
            color: Theme.Palette.textBody
            text: "将" + (root.pendingEnabled ? "启用" : "停用") + "“" + root.pendingName
                + "”的登记状态。此操作不会授予权限、调用技能或启动任何目标。"
        }
        footer: ZDDialogFooter {
            ZDButton { objectName: "cancelSkillStateChange"; text: "取消"; onClicked: root.cancelStateChange() }
            Item { Layout.fillWidth: true }
            ZDButton { objectName: "confirmSkillStateChange"; text: "确认"; highlighted: true; onClicked: root.confirmStateChange() }
        }
    }
}
