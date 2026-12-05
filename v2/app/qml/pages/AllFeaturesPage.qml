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
            return (typeof appCatalog !== "undefined" && appCatalog !== null && appCatalog.enabled)
                || (typeof workspaceUserApplication !== "undefined" && workspaceUserApplication !== null
                    && workspaceUserApplication.enabled)
                || (typeof applicationDirectLaunch !== "undefined" && applicationDirectLaunch !== null
                    && applicationDirectLaunch.enabled)
                || (typeof appLaunchPreview !== "undefined" && appLaunchPreview !== null
                    && appLaunchPreview.enabled)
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
                    ? "当前为隔离合成会话；目录只显示当前已接入入口。" : "入口根据当前会话服务显示；导航不会启动或执行功能。"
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
                                            Layout.preferredWidth: 118
                                            Layout.minimumWidth: 104
                                            spacing: 5
                                            StatusDot {
                                                state: feature.route && root.capabilityEnabled(feature.capability)
                                                    ? "available" : "warning"
                                            }
                                            Label {
                                                objectName: "featureStatus_" + feature.id
                                                text: root.statusFor(feature)
                                                color: feature.route && root.capabilityEnabled(feature.capability)
                                                    ? Theme.Palette.infoText : Theme.Palette.warningStatus
                                                font.pixelSize: Theme.Metrics.metadataText
                                                font.weight: Font.DemiBold
                                                wrapMode: Text.Wrap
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
