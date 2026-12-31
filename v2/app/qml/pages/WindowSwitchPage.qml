import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../components/ProductText.js" as ProductText
import "../theme" as Theme

Item {
    Accessible.role: Accessible.Grouping
    Accessible.name: "窗口切换"
    id: root
    objectName: "runningWindowsPage"
    property string confirmationToken: ""
    property var lab: (typeof windowSwitchLab !== "undefined" && windowSwitchLab !== null)
        ? windowSwitchLab : ({
            enabled: false, status: "当前模式未连接窗口实验。", modeNotice: "不会读取真实桌面。",
            liveMode: false, selectedWorkspaceToken: "", viewMode: "all",
            windowRows: [], workspaceRows: [], scenarioOptions: [], scenario: "disabled",
            query: "",
            selectedToken: "", selected: {}, preview: {}, previewOpen: false,
            historyRows: [], historyTruncated: false, historyNotice: "", listingPartial: false,
            listingNotice: "当前没有读取窗口列表。", lastResult: {}, unresolved: false,
            closePrompt: "", refresh: function() {}, refreshWorkspaceRuntime: function() {}, setScenario: function() {},
            setSearchQuery: function() {}, setViewMode: function() {}, selectWorkspace: function() {},
            showAllWindows: function() {}, selectWindow: function() {}, preparePreview: function() {},
            cancelPreview: function() {}, confirmSwitch: function() {}, refreshHistory: function() {},
            cancelUnattempted: function() {}, setPageActive: function() {}
        })

    ScrollView {
        id: pageScroll
        objectName: "runningWindowsScrollView"
        anchors.fill: parent
        clip: true
        contentWidth: availableWidth
        ScrollBar.vertical: ZDScrollBar { policy: ScrollBar.AsNeeded }

        GridLayout {
            x: 22
            width: Math.max(0, pageScroll.availableWidth - 44)
            columns: pageScroll.availableWidth >= 1040 ? 2 : 1
            rowSpacing: 12
            columnSpacing: 16

            RowLayout {
                Layout.fillWidth: true
                Layout.columnSpan: pageScroll.availableWidth >= 1040 ? 2 : 1
                Layout.topMargin: 18
                ZDButton { objectName: "runningWindowsBack"; text: "返回应用与权限"; onClicked: shell.navigate("apps") }
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 3
                    Label {
                        objectName: "runningWindowsTitle"
                        text: "运行窗口"
                        color: Theme.Palette.textPrimary
                        font.pixelSize: 23
                        font.weight: Font.Bold
                    }
                    Label {
                        text: root.lab.liveMode
                            ? "按需查看已登记应用的运行窗口；只有明确确认后才请求切换到所选窗口。"
                            : (typeof shell !== "undefined" && shell !== null && shell.sessionMode === "product"
                                ? "当前未连接本机窗口服务；不会读取或操作本机窗口。"
                                : "当前仅显示示例窗口；切换操作不会作用于真实桌面。")
                        color: Theme.Palette.textMuted
                        font.pixelSize: 11
                        wrapMode: Text.Wrap
                        Layout.fillWidth: true
                    }
                }
            }

            StatusNotice {
                objectName: "windowLabSafetyNotice"
                Layout.fillWidth: true
                Layout.columnSpan: pageScroll.availableWidth >= 1040 ? 2 : 1
                warning: true
                text: typeof shell !== "undefined" && shell !== null && shell.sessionMode === "product"
                    ? (root.lab.enabled && root.lab.liveMode
                        ? "仅在你点击刷新后核验已登记应用的窗口；每次切换都需明确确认，并核对应用与窗口身份、启动时间、文件身份及前台状态。不启动或关闭应用，也不会持续扫描。"
                        : "运行窗口切换当前未连接本机服务；不会扫描、恢复或激活窗口。")
                    : root.lab.modeNotice
            }

            SectionCard {
                objectName: "windowLabControlsCard"
                Layout.alignment: Qt.AlignTop
                Layout.fillWidth: true
                title: "窗口与工作空间"
                subtitle: root.lab.enabled
                    ? (root.lab.liveMode
                        ? "仅在你点击刷新后读取已登记应用窗口。相同名称可能对应不同窗口；掌灯会按当前选择核对目标。"
                        : "窗口清单只在按下刷新后读取固定示例。相同名称可能对应不同窗口实例。")
                    : (typeof shell !== "undefined" && shell !== null && shell.sessionMode === "product"
                        ? "当前未连接本机窗口服务；不会扫描本机窗口，也不会发送切换请求。"
                        : "此功能仅在单独启动的隔离窗口实验中启用。默认模式不会扫描本机窗口。")

                RowLayout {
                    Layout.fillWidth: true
                    ZDButton {
                        objectName: "refreshSyntheticWindows"
                        text: root.lab.liveMode ? "刷新已登记应用窗口"
                            : (typeof shell !== "undefined" && shell !== null && shell.sessionMode === "product"
                                ? "刷新窗口列表" : "刷新示例列表")
                        enabled: root.lab.enabled && !root.lab.unresolved
                        onClicked: root.lab.refresh()
                    }
                    ZDComboBox {
                        accessibleLabel: "窗口切换场景"
                        id: scenarioBox
                        objectName: "windowScenarioSelector"
                        Layout.fillWidth: true
                        enabled: root.lab.enabled && !root.lab.unresolved
                        visible: !root.lab.liveMode
                        textRole: "label"
                        valueRole: "id"
                        model: root.lab.scenarioOptions
                        currentIndex: {
                            for (let index = 0; index < model.length; index++)
                                if (model[index].id === root.lab.scenario) return index
                            return 0
                        }
                        onActivated: root.lab.setScenario(currentValue)
                    }
                }

                RowLayout {
                    Layout.fillWidth: true
                    Label { text: "筛选"; color: Theme.Palette.textBody; font.pixelSize: 11 }
                    ZDTextField {
                        objectName: "windowSearchField"
                        Layout.fillWidth: true
                        enabled: root.lab.enabled
                        placeholderText: root.lab.liveMode
                            ? "按已登记应用名称或其窗口标题筛选"
                            : "按合成应用名称或窗口标题筛选"
                        text: root.lab.query
                        onTextEdited: root.lab.setSearchQuery(text)
                    }
                    ZDButton {
                        objectName: "showAllSyntheticWindows"
                        text: "查看全部窗口"
                        enabled: root.lab.enabled
                        visible: root.lab.viewMode === "workspaces"
                        onClicked: { root.lab.setViewMode("all"); root.lab.showAllWindows() }
                    }
                }

                Label {
                    objectName: "windowListingNotice"
                    text: ProductText.statusMessage(root.lab.listingNotice)
                    color: root.lab.listingPartial ? Theme.Palette.warningText : Theme.Palette.textMuted
                    font.pixelSize: 10
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }

                Label { text: "工作空间运行视图"; color: Theme.Palette.textPrimary; font.pixelSize: 13; font.weight: Font.DemiBold }
                Repeater {
                    model: root.lab.workspaceRows
                    delegate: ZDButton {
                        required property var modelData
                        required property int index
                        objectName: "runtimeWorkspace_" + String(index)
                        Layout.fillWidth: true
                        implicitHeight: runtimeWorkspaceSummary.implicitHeight + 18
                        enabled: root.lab.enabled
                        highlighted: modelData.token === root.lab.selectedWorkspaceToken
                        onClicked: { root.lab.setViewMode("workspaces"); root.lab.selectWorkspace(modelData.token) }
                        contentItem: ColumnLayout {
                            id: runtimeWorkspaceSummary
                            spacing: 3
                            Label {
                                text: modelData.name + " · v" + modelData.version
                                color: modelData.token === root.lab.selectedWorkspaceToken
                                    ? Theme.Palette.cardAccentInk : Theme.Palette.textPrimary
                                font.pixelSize: 11
                                font.weight: Font.DemiBold
                                wrapMode: Text.Wrap
                                Layout.fillWidth: true
                            }
                            Label {
                            text: ProductText.statusMessage(modelData.status_text + " · " + modelData.enabled_text)
                                    + " · " + modelData.window_count + (root.lab.liveMode ? " 个关联窗口" : " 个示例窗口")
                                    + (modelData.application_summary ? " · " + modelData.application_summary : "")
                                color: Theme.Palette.textMuted
                                font.pixelSize: 10
                                wrapMode: Text.Wrap
                                Layout.fillWidth: true
                            }
                        }
                    }
                }

                Label { text: root.lab.liveMode ? "运行窗口" : "示例窗口"; color: Theme.Palette.textPrimary; font.pixelSize: 13; font.weight: Font.DemiBold }
                ListView {
                    id: windowList
                    objectName: "syntheticWindowList"
                    Layout.fillWidth: true
                    Layout.preferredHeight: Math.min(250, Math.max(0, contentHeight))
                    interactive: contentHeight > height
                    clip: true
                    spacing: 5
                    model: root.lab.windowRows
                    delegate: ZDButton {
                        required property var modelData
                        required property int index
                        objectName: "syntheticWindow_" + index
                        width: windowList.width
                        height: 72
                        enabled: root.lab.enabled && Boolean(modelData.operable) && !root.lab.unresolved
                        highlighted: Boolean(modelData.selected)
                        onClicked: root.lab.selectWindow(modelData.token)
                        contentItem: ColumnLayout {
                            spacing: 1
                            Label {
                                text: modelData.application_name + " · " + modelData.title
                                color: Theme.Palette.textPrimary
                                font.pixelSize: 11
                                font.weight: Font.DemiBold
                                wrapMode: Text.Wrap
                                Layout.fillWidth: true
                            }
                            Label {
                                text: modelData.minimized_text + " · " + modelData.workspace_labels + " · " + modelData.operable_text
                                color: Theme.Palette.textMuted
                                font.pixelSize: 10
                                wrapMode: Text.Wrap
                                Layout.fillWidth: true
                            }
                        }
                    }
                }

                Flow {
                    objectName: "windowLabActionFlow"
                    Layout.fillWidth: true
                    Label {
                        objectName: "windowLabSelectedSummary"
                        width: Math.min(460, Math.max(180, root.width - 270))
                        text: root.lab.selected.title
                              ? (root.lab.selected.application_name + " · " + root.lab.selected.title)
                              : "尚未选择窗口"
                        color: Theme.Palette.textMuted
                        font.pixelSize: 10
                        wrapMode: Text.Wrap
                    }
                    ZDButton {
                        objectName: "prepareWindowSwitchPreview"
                        text: "生成切换预览"
                        enabled: root.lab.enabled && root.lab.selectedToken.length > 0 && !root.lab.unresolved
                        highlighted: true
                        onClicked: {
                            root.lab.preparePreview(root.lab.selectedToken)
                            if (root.lab.previewOpen) {
                                root.confirmationToken = root.lab.preview.token
                                previewDialog.open()
                            }
                        }
                    }
                }
            }

            SectionCard {
                objectName: "windowLabHistoryCard"
                Layout.alignment: Qt.AlignTop
                Layout.fillWidth: true
                Layout.bottomMargin: 22
                title: root.lab.liveMode ? "真实窗口切换历史" : "切换任务历史"
                subtitle: root.lab.liveMode
                    ? "这里只查看已记录的切换结果；浏览历史不会切换窗口或更改数据。"
                    : "这里只查看示例切换记录；刷新历史不会创建任务或更改数据。"
                RowLayout {
                    Layout.fillWidth: true
                    Label { Layout.fillWidth: true; text: ProductText.statusMessage(root.lab.historyNotice); color: Theme.Palette.textMuted; font.pixelSize: 10 }
                    ZDButton { objectName: "refreshWindowTaskHistory"; text: "刷新记录"; enabled: root.lab.enabled; onClicked: root.lab.refreshHistory() }
                }
                Repeater {
                    model: root.lab.historyRows
                    delegate: Rectangle {
                        required property var modelData
                        Layout.fillWidth: true
                        implicitHeight: historyText.implicitHeight + 18
                        radius: 8
                        color: Theme.Palette.surfaceSoft
                        border.color: Theme.Palette.borderSoft
                        Label {
                            id: historyText
                            anchors.fill: parent
                            anchors.margins: 9
                            text: modelData.label + " · " + modelData.verification
                            color: Theme.Palette.textBody
                            font.pixelSize: 10
                            wrapMode: Text.Wrap
                        }
                    }
                }
                Label {
                    visible: root.lab.historyRows.length === 0
                    text: "尚无窗口切换任务记录。"
                    color: Theme.Palette.textSubtle
                    font.pixelSize: 10
                }
            }

            StatusNotice {
                objectName: "windowLabStatus"
                Layout.fillWidth: true
                Layout.columnSpan: pageScroll.availableWidth >= 1040 ? 2 : 1
                Layout.bottomMargin: 18
                warning: root.lab.unresolved || root.lab.listingPartial
                text: ProductText.statusMessage(root.lab.status)
            }

            RowLayout {
                visible: root.lab.unresolved
                Layout.fillWidth: true
                Layout.columnSpan: pageScroll.availableWidth >= 1040 ? 2 : 1
                Layout.bottomMargin: 24
                Label { Layout.fillWidth: true; text: root.lab.closePrompt; color: Theme.Palette.warningText; wrapMode: Text.Wrap }
                ZDButton { objectName: "cancelUnattemptedWindowRequest"; text: "取消未尝试请求"; onClicked: root.lab.cancelUnattempted() }
            }
        }
    }

    ZDDialog {
        id: previewDialog
        objectName: "windowSwitchConfirmationDialog"
        modal: true
        focus: true
        dim: true
        title: root.lab.liveMode ? "确认切换到此运行窗口" : "确认模拟窗口切换"
        standardButtons: Dialog.NoButton
        closePolicy: Popup.CloseOnEscape
        width: Math.min(root.width - 36, 520)
        anchors.centerIn: Overlay.overlay
        onClosed: {
            if (root.confirmationToken.length > 0) {
                root.lab.cancelPreview(root.confirmationToken)
                root.confirmationToken = ""
            }
        }
        contentItem: ColumnLayout {
            spacing: 10
            Label {
                text: {
                    const preview = root.lab.preview || ({})
                    const applicationName = String(preview.application_name || "")
                    const title = String(preview.title || "")
                    return applicationName.length || title.length
                        ? applicationName + (title.length ? " · " + title : "")
                        : "尚无运行窗口预览。"
                }
                color: Theme.Palette.textPrimary
                font.pixelSize: 13
                font.weight: Font.DemiBold
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
            Label {
                text: "工作空间：" + String((root.lab.preview || ({})).workspace_label || "未关联")
                color: Theme.Palette.textBody
                font.pixelSize: 11
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
            Label {
                text: ProductText.statusMessage(String((root.lab.preview || ({})).minimized_text || ""))
                color: Theme.Palette.textMuted
                font.pixelSize: 11
                Layout.fillWidth: true
            }
            StatusNotice {
                Layout.fillWidth: true
                warning: true
                text: ProductText.statusMessage(String((root.lab.preview || ({})).notice || "当前没有可核验的切换预览。"))
            }
        }
        footer: RowLayout {
            ZDButton {
                objectName: "cancelWindowSwitchConfirmation"
                text: "取消"
                onClicked: {
                    const token = root.confirmationToken
                    root.confirmationToken = ""
                    root.lab.cancelPreview(token)
                    previewDialog.close()
                }
            }
            Item { Layout.fillWidth: true }
            ZDButton {
                objectName: "confirmSyntheticWindowSwitch"
                text: root.lab.liveMode ? "确认切换窗口" : "确认模拟切换"
                highlighted: true
                onClicked: {
                    const token = root.confirmationToken
                    root.confirmationToken = ""
                    root.lab.confirmSwitch(token)
                    previewDialog.close()
                }
            }
        }
    }
}
