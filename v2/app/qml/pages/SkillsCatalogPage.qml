import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../components/ProductText.js" as ProductText
import "../theme" as Theme

Item {
    Accessible.role: Accessible.Grouping
    Accessible.name: "技能目录"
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
            : "技能状态未改变；请刷新后核对当前记录。"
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
        contentWidth: availableWidth
        ColumnLayout {
            width: parent.width
            spacing: Theme.Palette.contentSpacing
            RowLayout {
                Layout.fillWidth: true
                Layout.leftMargin: Theme.Metrics.pageInset(root.width)
                Layout.rightMargin: Theme.Metrics.pageInset(root.width)
                Layout.topMargin: Theme.Metrics.pageInset(root.width)
                Label { Layout.fillWidth: true; text: "通用技能目录"; color: Theme.Palette.textPrimary; font.pixelSize: 24; font.weight: Font.DemiBold }
                ZDButton { objectName: "skillsCatalogBackToFeatures"; text: "全部功能"; onClicked: root.navigate("all") }
            }
            StatusNotice {
                objectName: "skillsCatalogNotice"
                Layout.fillWidth: true
                Layout.leftMargin: Theme.Metrics.pageInset(root.width)
                Layout.rightMargin: Theme.Metrics.pageInset(root.width)
                warning: true
                text: root.bridge && root.bridge.connected
                    ? "目录状态来自掌灯内置技能清单。启用或停用需明确确认；登记状态不授予权限、不启动目标，具体调用仍由相应功能单独核对。个人技能卡在独立页面管理。"
                    : "此目录显示应用随附的技能声明；当前会话未连接注册表，状态不可核验。这里不能启动任意技能。"
            }
            Flow {
                objectName: "skillsCatalogCardFlow"
                Layout.fillWidth: true
                Layout.leftMargin: Theme.Metrics.pageInset(root.width)
                Layout.rightMargin: Theme.Metrics.pageInset(root.width)
                spacing: 16
                Repeater {
                    model: root.entries
                    delegate: SectionCard {
                        required property var modelData
                        objectName: "genericSkill_" + modelData.skill_id
                        width: root.width >= 1120 ? Math.floor((parent.width - 16) / 2) : parent.width
                        title: modelData.name + " · v" + modelData.version
                        subtitle: modelData.purpose
                        ColumnLayout {
                            Layout.fillWidth: true
                            Label { Layout.fillWidth: true; text: "来源：" + modelData.source; color: Theme.Palette.textMuted; wrapMode: Text.Wrap }
                            Label { Layout.fillWidth: true; text: "声明权限：" + modelData.permissions.join("、"); color: Theme.Palette.textBody; wrapMode: Text.Wrap }
                            Label { Layout.fillWidth: true; text: "启用状态：" + ProductText.statusMessage(modelData.enabled_status); color: Theme.Palette.warningStatus; wrapMode: Text.Wrap }
                            Label { Layout.fillWidth: true; text: "执行资格：" + ProductText.statusMessage(modelData.execution_eligibility); color: Theme.Palette.warningStatus; wrapMode: Text.Wrap }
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
                Layout.leftMargin: Theme.Metrics.pageInset(root.width)
                Layout.rightMargin: Theme.Metrics.pageInset(root.width)
                text: root.actionStatus.length > 0 ? ProductText.statusMessage(root.actionStatus)
                    : (root.bridge && root.bridge.status ? String(root.bridge.status) : "技能状态不可用。")
            }
            StatusNotice {
                visible: root.entries.length === 0
                Layout.fillWidth: true
                Layout.leftMargin: Theme.Metrics.pageInset(root.width)
                Layout.rightMargin: Theme.Metrics.pageInset(root.width)
                warning: true
                text: "技能清单不可用；当前无法读取声明。"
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
        footer: RowLayout {
            ZDButton { objectName: "cancelSkillStateChange"; text: "取消"; onClicked: root.cancelStateChange() }
            Item { Layout.fillWidth: true }
            ZDButton { objectName: "confirmSkillStateChange"; text: "确认"; highlighted: true; onClicked: root.confirmStateChange() }
        }
    }
}
