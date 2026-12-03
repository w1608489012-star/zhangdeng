import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../theme" as Theme
import "FeatureCatalog.js" as FeatureCatalog

Item {
    id: root
    objectName: "allFeaturesPage"
    signal openFeature(string route)
    signal openFeatureSection(string route, string section)
    signal openSettingsCategory(string category)
    signal openSkills()
    signal openCommands()

    readonly property var catalogGroups: FeatureCatalog.groups
    property var selectedUnavailableFeature: null

    function capabilityEnabled(name) {
        if (name === "")
            return true
        if (name === "commands")
            return typeof commandNav !== "undefined" && commandNav !== null && commandNav.enabled
        if (name === "favorites")
            return typeof favoritesStore !== "undefined" && favoritesStore !== null
        if (name === "clipboard")
            return typeof clipboardReader !== "undefined" && clipboardReader !== null
                && clipboardReader.enabled
        if (name === "associations")
            return typeof workspaceAssociations !== "undefined" && workspaceAssociations !== null
                && workspaceAssociations.enabled
        if (name === "automation")
            return typeof automationRules !== "undefined" && automationRules !== null
                && automationRules.enabled
        if (name === "workflow")
            return typeof workflowCenter !== "undefined" && workflowCenter !== null
                && workflowCenter.enabled
        if (name === "coordination")
            return typeof scenarioInsight !== "undefined" && scenarioInsight !== null
                && scenarioInsight.enabled
        if (name === "preferences")
            return typeof preferences !== "undefined" && preferences !== null
        if (name === "workspace")
            return (typeof shell !== "undefined" && shell.sessionMode === "demo")
                || (typeof workspaceCore !== "undefined" && workspaceCore.enabled)
        if (name === "plan")
            return typeof planPreview !== "undefined" && planPreview.enabled
        if (name === "file-search")
            return typeof fileSearch !== "undefined" && fileSearch.enabled
        if (name === "file-rename-preview")
            return typeof fileRenamePreview !== "undefined" && fileRenamePreview.enabled
        if (name === "file-history")
            return typeof fileTaskHistory !== "undefined" && fileTaskHistory.enabled
        if (name === "device")
            return typeof shell !== "undefined" && shell.deviceEnabled
        if (name === "device-report")
            return typeof deviceCore04 !== "undefined" && deviceCore04.enabled
        if (name === "apps")
            return typeof appCatalog !== "undefined" && appCatalog.enabled
        if (name === "windows")
            return typeof windowSwitchLab !== "undefined" && windowSwitchLab.enabled
        if (name === "knowledge")
            return typeof personalKnowledge !== "undefined" && personalKnowledge.enabled
        if (name === "skills")
            return typeof personalSkills !== "undefined" && personalSkills.enabled
        if (name === "skills-catalog")
            return typeof skillCatalog !== "undefined" && skillCatalog !== null
        return false
    }

    function capabilityLabel(name) {
        if (name === "workspace") return "工作空间会话"
        if (name === "plan") return "启动前计划服务"
        if (name === "file-search") return "只读文件搜索"
        if (name === "file-rename-preview") return "合成文件预览"
        if (name === "file-history") return "文件任务历史"
        if (name === "device" || name === "device-report") return "设备服务"
        if (name === "apps") return "应用服务"
        if (name === "windows") return "窗口服务"
        if (name === "knowledge") return "私人资料服务"
        if (name === "skills") return "个人技能服务"
        if (name === "clipboard") return "剪贴板服务"
        if (name === "favorites") return "收藏服务"
        if (name === "automation") return "自动化服务"
        if (name === "workflow") return "工作流服务"
        if (name === "coordination") return "协调服务"
        if (name === "preferences") return "偏好服务"
        if (name === "associations") return "工作空间关联服务"
        if (name === "commands") return "快捷命令服务"
        return "当前会话"
    }

    function statusFor(feature) {
        if (!feature.route && !feature.settingsCategory)
            return "尚未接入"
        if (feature.capability && !capabilityEnabled(feature.capability))
            return "当前会话未连接"
        return feature.partial ? "页面已接入 · 操作按服务状态核验" : "当前会话可用"
    }

    function detailFor(feature) {
        if (feature.capability && !capabilityEnabled(feature.capability))
            return feature.detail + " 当前未连接" + capabilityLabel(feature.capability)
                + "；打开页面不会把缺失数据显示为成功或空结果。"
        return feature.detail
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
        ScrollBar.vertical: ZDScrollBar { policy: ScrollBar.AsNeeded }
        contentWidth: availableWidth
        ColumnLayout {
            width: allScroll.availableWidth
            spacing: 14

            ColumnLayout {
                Layout.fillWidth: true
                Layout.leftMargin: 24
                Layout.rightMargin: 24
                Layout.topMargin: 20
                spacing: 6
                Label {
                    objectName: "allFeaturesTitle"
                    text: "全部功能"
                    color: Theme.Palette.textPrimary
                    font.pixelSize: 25
                    font.weight: Font.Bold
                }
                Label {
                    text: "按任务查找功能、页面和对象。43 个稳定入口对应正式业务责任；服务未连接、权限受限与空结果分别显示。"
                    color: Theme.Palette.textMuted
                    font.pixelSize: 12
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }
            }

            StatusNotice {
                objectName: "allFeaturesSessionNotice"
                Layout.fillWidth: true
                Layout.leftMargin: 24
                Layout.rightMargin: 24
                warning: typeof shell !== "undefined" && shell.sessionMode === "demo"
                text: typeof shell !== "undefined" ? shell.modeNotice
                    : "功能状态由当前接入的隔离会话服务提供。"
            }

            Repeater {
                model: root.catalogGroups
                delegate: SectionCard {
                    id: groupCard
                    required property var modelData
                    property var group: modelData
                    objectName: "featureGroup_" + group.key
                    Layout.fillWidth: true
                    Layout.leftMargin: 24
                    Layout.rightMargin: 24
                    title: group.title
                    subtitle: group.subtitle

                    Repeater {
                        model: group.items
                        delegate: Rectangle {
                            id: featureRow
                            required property var modelData
                            property var feature: modelData
                            objectName: "featureRow_" + feature.id
                            Layout.fillWidth: true
                            implicitHeight: featureContent.implicitHeight + 18
                            radius: 10
                            color: feature.route && typeof shell !== "undefined"
                                && feature.route === shell.currentPage
                                ? Theme.Palette.surfaceAccentSoft : Theme.Palette.surfaceSoft
                            border.color: feature.route && typeof shell !== "undefined"
                                && feature.route === shell.currentPage
                                ? Theme.Palette.borderAccent : Theme.Palette.borderSubtle
                            border.width: 1

                            RowLayout {
                                id: featureContent
                                anchors.fill: parent
                                anchors.margins: 10
                                spacing: 10
                                ColumnLayout {
                                    Layout.fillWidth: true
                                    spacing: 3
                                    RowLayout {
                                        Layout.fillWidth: true
                                        spacing: 7
                                        Label {
                                            text: feature.label
                                            color: Theme.Palette.textPrimary
                                            font.pixelSize: 13
                                            font.weight: Font.DemiBold
                                            wrapMode: Text.Wrap
                                            Layout.fillWidth: true
                                        }
                                        Label {
                                            text: feature.kind
                                            color: Theme.Palette.textSubtle
                                            font.pixelSize: Theme.Palette.fontMetadata
                                        }
                                    }
                                    Label {
                                        objectName: "featureStatus_" + feature.id
                                        text: root.statusFor(feature)
                                        color: feature.route && root.capabilityEnabled(feature.capability)
                                            ? Theme.Palette.infoText : Theme.Palette.warningStatus
                                        font.pixelSize: Theme.Palette.fontSecondary
                                        font.weight: Font.DemiBold
                                    }
                                    Label {
                                        text: root.detailFor(feature)
                                        color: Theme.Palette.textMuted
                                        font.pixelSize: Theme.Palette.fontSecondary
                                        wrapMode: Text.Wrap
                                        Layout.fillWidth: true
                                    }
                                }
                                ZDButton {
                                    objectName: feature.id === "personal-skills"
                                        ? "openPersonalSkills"
                                        : feature.route === "commands"
                                            ? "featureAction_" + feature.id
                                            : feature.route.length > 0 ? "featureAction_" + feature.id : ""
                                    visible: feature.route.length > 0
                                    text: feature.route === "commands" ? "打开 Ctrl+K"
                                        : feature.route === "" ? "" : "打开页面"
                                    Layout.minimumWidth: 96
                                    Layout.preferredWidth: implicitWidth
                                    onClicked: {
                                        if (feature.id === "personal-skills")
                                            root.openSkills()
                                        else
                                            root.activateFeature(feature)
                                    }
                                }
                                ZDButton {
                                    objectName: feature.route.length === 0 ? "featureAction_" + feature.id : ""
                                    visible: feature.route.length === 0
                                    text: feature.partial ? "查看状态" : "了解状态"
                                    Layout.minimumWidth: 96
                                    Layout.preferredWidth: implicitWidth
                                    onClicked: root.activateFeature(feature)
                                }
                            }
                        }
                    }
                }
            }

            Item { Layout.preferredHeight: 18 }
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
        footer: ZDDialogFooter {
            Item { Layout.fillWidth: true }
            ZDButton { objectName: "closeUnavailableFeature"; text: "返回目录"; onClicked: unavailableFeatureDialog.close() }
        }
    }
}
