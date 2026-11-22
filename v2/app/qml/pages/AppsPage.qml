import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../theme" as Theme

Item {
    id: root
    objectName: "appsPage"
    signal navigate(string route)
    // App.qml is also loaded by narrow tests that exercise the existing approval drill.
    property var executionBridge: (typeof appExecution !== "undefined" && appExecution !== null)
        ? appExecution : ({
            enabled: false, available: false, scenarios: [], preview: {},
            previewOpen: false, confirmationVisible: false, modeNotice: "",
            status: "", history: [], historyTruncated: false, historyNotice: "",
            recoveryAvailable: false,
            prepareSimulation: function() {}, openConfirmation: function() {},
            recoverReadOnly: function() {}, cancelUnattempted: function() {},
            refreshHistory: function() {}, cancelPreview: function() {},
            confirmSimulation: function() {}, setPageActive: function() {}
        })

    ScrollView {
        id: pageScroll
        objectName: "appCatalogScrollView"
        anchors.fill: parent
        clip: true
        contentWidth: availableWidth
        ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }

        ColumnLayout {
            id: pageColumn
            width: pageScroll.availableWidth
            spacing: 12

            RowLayout {
                Layout.fillWidth: true
                Layout.leftMargin: 22
                Layout.rightMargin: 22
                Layout.topMargin: 18
                spacing: 12

                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 3
                    Label {
                        objectName: "appCatalogTitle"
                        text: "应用与权限"
                        color: Theme.Palette.textPrimary
                        font.pixelSize: 23
                        font.weight: Font.Bold
                    }
                    Label {
                        text: "查看合成应用登记状态，明确预览并管理单个目标授权。"
                        color: Theme.Palette.textMuted
                        font.pixelSize: 11
                        wrapMode: Text.Wrap
                        Layout.fillWidth: true
                    }
                }
                Rectangle {
                    radius: 9
                    color: appCatalog.enabled ? Theme.Palette.surfaceWarning : Theme.Palette.surfaceSoft
                    implicitWidth: modeLabel.implicitWidth + 18
                    implicitHeight: modeLabel.implicitHeight + 12
                    Label {
                        id: modeLabel
                        text: appCatalog.enabled ? "临时应用实验" : "功能演示"
                        color: appCatalog.enabled ? Theme.Palette.warningMuted : Theme.Palette.textMuted
                        font.pixelSize: 10
                        anchors.centerIn: parent
                    }
                }
                Button {
                    objectName: "openRunningWindows"
                    text: "运行窗口"
                    onClicked: root.navigate("running-windows")
                }
            }

            StatusNotice {
                objectName: "appCatalogSafetyNotice"
                Layout.fillWidth: true
                Layout.leftMargin: 22
                Layout.rightMargin: 22
                warning: true
                text: appCatalog.modeNotice
            }

            SectionCard {
                objectName: "appCatalogCandidateCard"
                Layout.fillWidth: true
                Layout.leftMargin: 22
                Layout.rightMargin: 22
                title: "应用登记"
                subtitle: appCatalog.enabled
                    ? "目录只含本次临时实验创建的不可运行 .exe。相同名称可能属于不同合成位置，请核对位置标签。"
                    : "默认模式没有连接本地应用目录。显式隔离应用实验才会建立合成目标。"

                RowLayout {
                    Layout.fillWidth: true
                    Label {
                        text: "合成目标"
                        color: Theme.Palette.textBody
                        font.pixelSize: 11
                        Layout.fillWidth: true
                    }
                    Button {
                        objectName: "appCatalogRefreshButton"
                        text: "刷新登记与授权"
                        enabled: appCatalog.enabled
                        onClicked: appCatalog.refresh()
                    }
                }

                Item {
                    Layout.fillWidth: true
                    Layout.preferredHeight: Math.min(190, Math.max(72, candidateList.contentHeight))
                    visible: appCatalog.enabled && appCatalog.candidates.length > 0
                    ListView {
                        id: candidateList
                        objectName: "appCatalogCandidateList"
                        anchors.fill: parent
                        clip: true
                        spacing: 5
                        model: appCatalog.candidates
                        ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                        delegate: Button {
                            id: candidateButton
                            required property var modelData
                            required property int index
                            objectName: "appCatalogCandidate_" + index
                            width: candidateList.width
                            height: 50
                            highlighted: Boolean(modelData.selected)
                            contentItem: RowLayout {
                                spacing: 8
                                ColumnLayout {
                                    Layout.fillWidth: true
                                    spacing: 1
                                    Label {
                                        text: modelData.display_name
                                        color: modelData.selected
                                            ? Theme.Palette.cardAccentInk : Theme.Palette.textPrimary
                                        font.pixelSize: 11
                                        font.weight: Font.DemiBold
                                        elide: Text.ElideRight
                                        Layout.fillWidth: true
                                    }
                                    Label {
                                        text: modelData.location_label + " · " + modelData.fixture_label
                                        color: Theme.Palette.dataSecondary
                                        font.pixelSize: 10
                                        elide: Text.ElideRight
                                        Layout.fillWidth: true
                                    }
                                }
                                Label {
                                    text: modelData.registration_text
                                    color: modelData.registered
                                        ? Theme.Palette.infoText : Theme.Palette.textSubtle
                                    font.pixelSize: 10
                                }
                            }
                            background: Rectangle {
                                radius: 8
                                color: modelData.selected
                                    ? Theme.Palette.surfaceAccent
                                    : (candidateButton.hovered ? Theme.Palette.surfaceHover : Theme.Palette.surfaceSoft)
                                border.color: modelData.selected
                                    ? Theme.Palette.borderAccent : Theme.Palette.borderSubtle
                                border.width: modelData.selected ? 1 : 0
                            }
                            onClicked: appCatalog.selectCandidate(modelData.token)
                        }
                    }
                }

                Label {
                    visible: !appCatalog.enabled || appCatalog.candidates.length === 0
                    text: appCatalog.enabled
                        ? "当前没有可显示的合成应用样例。"
                        : "未读取任何真实应用；登记与授权操作在当前模式不可用。"
                    color: Theme.Palette.textSubtle
                    font.pixelSize: 11
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }
            }

            SectionCard {
                objectName: "appCatalogDetailsCard"
                Layout.fillWidth: true
                Layout.leftMargin: 22
                Layout.rightMargin: 22
                title: "当前目标"
                subtitle: appCatalog.selected.display_name
                    ? appCatalog.selected.display_name + " · " + appCatalog.selected.location_label
                    : "选择一个合成目标查看当前状态。"

                GridLayout {
                    Layout.fillWidth: true
                    columns: width >= 600 ? 2 : 1
                    columnSpacing: 14
                    rowSpacing: 5

                    Label { text: "登记状态"; color: Theme.Palette.textMuted; font.pixelSize: 10 }
                    Label {
                        objectName: "appRegistrationState"
                        text: appCatalog.selected.registration_text || "未选择"
                        color: Theme.Palette.textBody
                        font.pixelSize: 10
                        wrapMode: Text.Wrap
                    }
                    Label { text: "目标授权"; color: Theme.Palette.textMuted; font.pixelSize: 10 }
                    Label {
                        objectName: "appGrantState"
                        text: appCatalog.selected.grant_text || "未选择"
                        color: appCatalog.selected.has_conflict
                            ? Theme.Palette.warningText : Theme.Palette.textBody
                        font.pixelSize: 10
                        wrapMode: Text.Wrap
                    }
                    Label { text: "全局启动技能"; color: Theme.Palette.textMuted; font.pixelSize: 10 }
                    Label {
                        objectName: "appGlobalSkillState"
                        text: appCatalog.selected.skill_text || "状态未知"
                        color: Theme.Palette.textBody
                        font.pixelSize: 10
                    }
                    Label { text: "文件身份"; color: Theme.Palette.textMuted; font.pixelSize: 10 }
                    Label {
                        objectName: "appFileIdentityState"
                        text: appCatalog.selected.identity_text || "未核验"
                        color: appCatalog.selected.file_safe
                            ? Theme.Palette.textBody : Theme.Palette.warningText
                        font.pixelSize: 10
                        wrapMode: Text.Wrap
                    }
                    Label { text: "V1 权限门"; color: Theme.Palette.textMuted; font.pixelSize: 10 }
                    Label {
                        objectName: "appPermissionCheckState"
                        text: appCatalog.selected.permission_check_text || "未核验"
                        color: Theme.Palette.textBody
                        font.pixelSize: 10
                        wrapMode: Text.Wrap
                    }
                    Label { text: "实际执行"; color: Theme.Palette.textMuted; font.pixelSize: 10 }
                    Label {
                        objectName: "appExecutionState"
                        text: appCatalog.selected.execution_text || "本批应用启动锁定"
                        color: Theme.Palette.warningText
                        font.pixelSize: 10
                    }
                }

                Label {
                    objectName: "appSelectedStatus"
                    text: appCatalog.selected.status_text || "应用目录未连接"
                    color: appCatalog.selected.has_conflict
                        ? Theme.Palette.warningText : Theme.Palette.textMuted
                    font.pixelSize: 10
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }

                Flow {
                    Layout.fillWidth: true
                    spacing: 7

                    Button {
                        objectName: "appRegisterPreviewButton"
                        text: appCatalog.selected.registered
                            ? "预览重新登记并恢复授权" : "预览登记并授权"
                        enabled: appCatalog.enabled && Boolean(appCatalog.selected.can_register)
                        onClicked: appCatalog.prepareAction(appCatalog.selected.token, "register")
                    }
                    Button {
                        objectName: "appDisablePreviewButton"
                        text: "预览停用并撤权"
                        enabled: appCatalog.enabled && Boolean(appCatalog.selected.can_disable)
                        onClicked: appCatalog.prepareAction(appCatalog.selected.token, "disable")
                    }
                    Button {
                        objectName: "appEnablePreviewButton"
                        text: "预览重新启用授权"
                        enabled: appCatalog.enabled && Boolean(appCatalog.selected.can_enable)
                        onClicked: appCatalog.prepareAction(appCatalog.selected.token, "enable")
                    }
                }

                Button {
                    objectName: "appResumeConfirmationButton"
                    visible: appCatalog.previewOpen && !appCatalog.confirmationVisible
                    text: "继续核对当前预览"
                    onClicked: appCatalog.openConfirmation()
                }
            }

            SectionCard {
                objectName: "appLaunchPreviewCard"
                visible: !root.executionBridge.enabled
                Layout.fillWidth: true
                Layout.leftMargin: 22
                Layout.rightMargin: 22
                title: "启动前检查与授权演练"
                subtitle: "生成预览会创建真实临时任务与预检审计；授权演练只在确认执行通道隔离后开放，并立即取消未执行任务。"

                StatusNotice {
                    objectName: "appLaunchSafetyNotice"
                    Layout.fillWidth: true
                    warning: true
                    text: appLaunchPreview.modeNotice
                }

                Flow {
                    objectName: "appLaunchActionFlow"
                    Layout.fillWidth: true
                    spacing: 8
                    Button {
                        objectName: "appLaunchPrepareButton"
                        text: "生成启动前预览（写入临时任务）"
                        enabled: appCatalog.enabled && appLaunchPreview.enabled
                                 && Boolean(appCatalog.selected.can_launch_preview)
                                 && !appLaunchPreview.previewOpen
                                 && !appLaunchPreview.recoveryAvailable
                        onClicked: appLaunchPreview.preparePreview(appCatalog.selected.token)
                    }
                    Button {
                        objectName: "appLaunchContinueConfirmationButton"
                        visible: appLaunchPreview.previewOpen && !appLaunchPreview.confirmationVisible
                        text: "继续核对当前确认"
                        onClicked: appLaunchPreview.openConfirmation()
                    }
                    Button {
                        objectName: "appLaunchRecoveryButton"
                        visible: appLaunchPreview.recoveryAvailable
                        text: "核查并安全终止该任务"
                        onClicked: appLaunchPreview.recoverCancellation()
                    }
                }

                GridLayout {
                    objectName: "appLaunchPreviewFacts"
                    visible: appLaunchPreview.previewOpen
                    columns: 2
                    Layout.fillWidth: true
                    Label { text: "当前目标"; color: Theme.Palette.textMuted; font.pixelSize: 10 }
                    Label {
                        objectName: "appLaunchTargetLabel"
                        text: (appLaunchPreview.preview.target_name || "") + " · "
                              + (appLaunchPreview.preview.target_location || "")
                        color: Theme.Palette.textBody
                        font.pixelSize: 10
                        wrapMode: Text.Wrap
                        Layout.fillWidth: true
                    }
                    Label { text: "身份与目标授权"; color: Theme.Palette.textMuted; font.pixelSize: 10 }
                    Label {
                        text: (appLaunchPreview.preview.identity_text || "等待核验")
                              + " · " + (appLaunchPreview.preview.permission_text || "")
                        color: Theme.Palette.infoText
                        font.pixelSize: 10
                        wrapMode: Text.Wrap
                        Layout.fillWidth: true
                    }
                    Label { text: "资源状态"; color: Theme.Palette.textMuted; font.pixelSize: 10 }
                    Label {
                        objectName: "appLaunchResourceState"
                        text: appLaunchPreview.preview.resource_text || "尚未检查"
                        color: appLaunchPreview.preview.warning_required
                            ? Theme.Palette.warningText : Theme.Palette.textBody
                        font.pixelSize: 10
                        wrapMode: Text.Wrap
                        Layout.fillWidth: true
                    }
                    Label { text: "实际执行"; color: Theme.Palette.textMuted; font.pixelSize: 10 }
                    Label {
                        text: appLaunchPreview.preview.execution_text || "真实启动已锁定"
                        color: Theme.Palette.warningText
                        font.pixelSize: 10
                        wrapMode: Text.Wrap
                        Layout.fillWidth: true
                    }
                }

                Label {
                    objectName: "appLaunchPreviewStatus"
                    text: appLaunchPreview.status
                    color: appLaunchPreview.status.startsWith("未知")
                        ? Theme.Palette.warningText : Theme.Palette.textMuted
                    font.pixelSize: 10
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }
            }

            SectionCard {
                objectName: "appCatalogHistoryCard"
                Layout.fillWidth: true
                Layout.leftMargin: 22
                Layout.rightMargin: 22
                Layout.bottomMargin: 20
                title: "本应用的相关授权历史"
                subtitle: "只读取当前选中目标的登记、重新授权与启停记录；不显示路径原文或审计详情。"

                Label {
                    objectName: "appHistoryTruncatedNotice"
                    visible: appCatalog.historyTruncated
                    text: appCatalog.historyNotice
                    color: Theme.Palette.warningText
                    font.pixelSize: 10
                }
                ListView {
                    id: historyList
                    objectName: "appCatalogHistoryList"
                    Layout.fillWidth: true
                    Layout.preferredHeight: Math.min(116, Math.max(34, contentHeight))
                    clip: true
                    spacing: 3
                    model: appCatalog.history
                    delegate: RowLayout {
                        required property var modelData
                        required property int index
                        width: historyList.width
                        height: 34
                        Label {
                            text: modelData.action_text + " · " + modelData.decision_text
                            color: Theme.Palette.textBody
                            font.pixelSize: 10
                            elide: Text.ElideRight
                            Layout.fillWidth: true
                        }
                        Label {
                            text: modelData.occurred_at
                            color: Theme.Palette.textSubtle
                            font.pixelSize: 10
                        }
                    }
                }
                Label {
                    visible: appCatalog.history.length === 0
                    text: appCatalog.enabled
                        ? "所选目标暂无登记或授权变更记录。"
                        : "当前模式没有应用授权历史。"
                    color: Theme.Palette.textSubtle
                    font.pixelSize: 10
                }
            }

            SectionCard {
                objectName: "appLaunchHistoryCard"
                visible: !root.executionBridge.enabled
                Layout.fillWidth: true
                Layout.leftMargin: 22
                Layout.rightMargin: 22
                Layout.bottomMargin: 20
                title: "启动预览任务历史"
                subtitle: "按当前合成目标读取 V1 任务、任务事件与权限审计；仅浏览不会创建任务或写入数据库。"

                RowLayout {
                    Layout.fillWidth: true
                    Label {
                        objectName: "appLaunchHistoryNotice"
                        visible: appLaunchPreview.historyTruncated
                        text: appLaunchPreview.historyNotice
                        color: Theme.Palette.warningText
                        font.pixelSize: 10
                        Layout.fillWidth: true
                    }
                    Button {
                        objectName: "appLaunchHistoryRefreshButton"
                        text: "只读刷新"
                        enabled: appLaunchPreview.enabled
                        onClicked: appLaunchPreview.refreshHistory()
                    }
                }
                ListView {
                    id: launchHistoryList
                    objectName: "appLaunchHistoryList"
                    Layout.fillWidth: true
                    Layout.preferredHeight: Math.min(150, Math.max(34, contentHeight))
                    clip: true
                    spacing: 3
                    model: appLaunchPreview.history
                    delegate: RowLayout {
                        required property var modelData
                        required property int index
                        width: launchHistoryList.width
                        height: 36
                        Label {
                            text: modelData.task_text
                            color: Theme.Palette.textBody
                            font.pixelSize: 10
                        }
                        Label {
                            text: modelData.status_text
                            color: modelData.status_text.startsWith("未知")
                                ? Theme.Palette.warningText : Theme.Palette.textMuted
                            font.pixelSize: 10
                            wrapMode: Text.Wrap
                            Layout.fillWidth: true
                        }
                        Label {
                            text: modelData.occurred_at
                            color: Theme.Palette.textSubtle
                            font.pixelSize: 10
                        }
                    }
                }
                Label {
                    visible: appLaunchPreview.history.length === 0
                    text: "当前合成目标尚无启动预览任务。"
                    color: Theme.Palette.textSubtle
                    font.pixelSize: 10
                }
            }

            SectionCard {
                objectName: "appExecutionLabCard"
                visible: root.executionBridge.enabled
                Layout.fillWidth: true
                Layout.leftMargin: 22
                Layout.rightMargin: 22
                title: "固定测试替身模拟"
                subtitle: "明确确认会消费 V1 一次性授权并记录模拟结果。只调用进程内固定替身，不启动真实应用。"

                StatusNotice {
                    objectName: "appExecutionSafetyNotice"
                    Layout.fillWidth: true
                    warning: true
                    text: root.executionBridge.modeNotice
                }
                Flow {
                    objectName: "appExecutionActionFlow"
                    Layout.fillWidth: true
                    spacing: 8
                    ComboBox {
                        id: simulationScenario
                        objectName: "appExecutionScenario"
                        width: Math.min(360, Math.max(240, root.width - 64))
                        model: root.executionBridge.scenarios
                        textRole: "label"
                        currentIndex: 0
                    }
                    Button {
                        objectName: "appExecutionPrepareButton"
                        text: "生成模拟预览"
                        enabled: root.executionBridge.available && appCatalog.enabled
                                 && Boolean(appCatalog.selected.can_launch_preview)
                                 && !root.executionBridge.previewOpen && !root.executionBridge.recoveryAvailable
                        onClicked: {
                            const option = root.executionBridge.scenarios[simulationScenario.currentIndex]
                            if (option)
                                root.executionBridge.prepareSimulation(appCatalog.selected.token, option.key)
                        }
                    }
                    Button {
                        objectName: "appExecutionResumeButton"
                        visible: root.executionBridge.previewOpen && !root.executionBridge.confirmationVisible
                        text: "继续审阅"
                        onClicked: root.executionBridge.openConfirmation()
                    }
                }
                GridLayout {
                    objectName: "appExecutionPreviewFacts"
                    visible: root.executionBridge.previewOpen
                    columns: 2
                    Layout.fillWidth: true
                    Label { text: "当前目标"; color: Theme.Palette.textMuted; font.pixelSize: 10 }
                    Label {
                        objectName: "appExecutionTargetLabel"
                        text: (root.executionBridge.preview.target_name || "") + " · "
                              + (root.executionBridge.preview.target_location || "")
                        color: Theme.Palette.textBody
                        wrapMode: Text.Wrap
                        Layout.fillWidth: true
                    }
                    Label { text: "固定场景"; color: Theme.Palette.textMuted; font.pixelSize: 10 }
                    Label {
                        text: root.executionBridge.preview.scenario_text || ""
                        color: Theme.Palette.infoText
                        wrapMode: Text.Wrap
                        Layout.fillWidth: true
                    }
                    Label { text: "授权与执行"; color: Theme.Palette.textMuted; font.pixelSize: 10 }
                    Label {
                        text: (root.executionBridge.preview.permission_text || "") + "\n"
                              + (root.executionBridge.preview.execution_text || "")
                        color: Theme.Palette.warningText
                        wrapMode: Text.Wrap
                        Layout.fillWidth: true
                    }
                    Label { text: "资源状态"; color: Theme.Palette.textMuted; font.pixelSize: 10 }
                    Label {
                        text: root.executionBridge.preview.resource_text || "尚未读取"
                        color: root.executionBridge.preview.warning_required
                            ? Theme.Palette.warningText : Theme.Palette.textBody
                        wrapMode: Text.Wrap
                        Layout.fillWidth: true
                    }
                }
                Flow {
                    objectName: "appExecutionRecoveryFlow"
                    Layout.fillWidth: true
                    spacing: 8
                    Button {
                        objectName: "appExecutionRecoveryButton"
                        visible: root.executionBridge.recoveryAvailable
                        text: "只读核查结果"
                        onClicked: root.executionBridge.recoverReadOnly()
                    }
                    Button {
                        objectName: "appExecutionCancelUnattemptedButton"
                        visible: root.executionBridge.recoveryAvailable
                        text: "取消未尝试任务"
                        onClicked: root.executionBridge.cancelUnattempted()
                    }
                }
                Label {
                    objectName: "appExecutionStatus"
                    text: root.executionBridge.status
                    color: root.executionBridge.status.startsWith("未知")
                           || root.executionBridge.status.startsWith("执行结果")
                        ? Theme.Palette.warningText : Theme.Palette.textMuted
                    font.pixelSize: 10
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }
            }

            SectionCard {
                objectName: "appExecutionHistoryCard"
                visible: root.executionBridge.enabled
                Layout.fillWidth: true
                Layout.leftMargin: 22
                Layout.rightMargin: 22
                Layout.bottomMargin: 20
                title: "模拟任务与结果"
                subtitle: "只读显示所选合成目标的 V1 任务、执行门和结果审计核验；浏览不会新增记录。"
                RowLayout {
                    Layout.fillWidth: true
                    Label {
                        visible: root.executionBridge.historyTruncated
                        text: root.executionBridge.historyNotice
                        color: Theme.Palette.warningText
                        font.pixelSize: 10
                        Layout.fillWidth: true
                    }
                    Button {
                        objectName: "appExecutionHistoryRefreshButton"
                        text: "只读刷新"
                        enabled: root.executionBridge.available
                        onClicked: root.executionBridge.refreshHistory()
                    }
                }
                ListView {
                    id: executionHistoryList
                    objectName: "appExecutionHistoryList"
                    Layout.fillWidth: true
                    Layout.preferredHeight: Math.min(150, Math.max(34, contentHeight))
                    clip: true
                    spacing: 3
                    model: root.executionBridge.history
                    delegate: RowLayout {
                        required property var modelData
                        required property int index
                        width: executionHistoryList.width
                        height: 36
                        Label { text: modelData.task_text; color: Theme.Palette.textBody; font.pixelSize: 10 }
                        Label {
                            text: modelData.status_text
                            color: modelData.status_text.startsWith("未知")
                                ? Theme.Palette.warningText : Theme.Palette.textMuted
                            font.pixelSize: 10
                            wrapMode: Text.Wrap
                            Layout.fillWidth: true
                        }
                        Label { text: modelData.occurred_at; color: Theme.Palette.textSubtle; font.pixelSize: 10 }
                    }
                }
                Label {
                    visible: root.executionBridge.history.length === 0
                    text: "当前合成目标暂无可核验应用任务。"
                    color: Theme.Palette.textSubtle
                    font.pixelSize: 10
                }
            }

            Label {
                objectName: "appCatalogStatus"
                Layout.fillWidth: true
                Layout.leftMargin: 22
                Layout.rightMargin: 22
                Layout.bottomMargin: 16
                text: appCatalog.status
                color: Theme.Palette.textMuted
                font.pixelSize: 10
                wrapMode: Text.Wrap
            }
        }
    }

    Dialog {
        id: actionDialog
        objectName: "appActionConfirmation"
        property string openedToken: ""
        property var openedPreview: ({})
        property bool closingStalePreview: false
        modal: true
        focus: true
        dim: true
        visible: appCatalog.confirmationVisible
        width: Math.min(root.width - 36, 500)
        anchors.centerIn: Overlay.overlay
        title: openedPreview.title || "应用权限确认"
        standardButtons: Dialog.NoButton
        closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
        onOpened: {
            openedToken = appCatalog.preview.token || ""
            openedPreview = Object.assign({}, appCatalog.preview)
        }
        onRejected: {
            if (openedToken.length > 0)
                appCatalog.cancelPreview(openedToken)
        }
        onClosed: {
            if (openedToken.length > 0 && appCatalog.confirmationVisible
                    && appCatalog.preview.token === openedToken)
                appCatalog.cancelPreview(openedToken)
            openedToken = ""
            openedPreview = ({})
        }
        Connections {
            target: appCatalog
            function onChanged() {
                if (!actionDialog.closingStalePreview && actionDialog.visible
                        && actionDialog.openedToken.length > 0
                        && appCatalog.preview.token !== actionDialog.openedToken) {
                    actionDialog.closingStalePreview = true
                    appCatalog.dismissConfirmation(actionDialog.openedToken)
                    actionDialog.close()
                    actionDialog.closingStalePreview = false
                }
            }
        }
        contentItem: ColumnLayout {
            spacing: 10
            Label {
                objectName: "appActionConfirmationSummary"
                text: (actionDialog.openedPreview.summary || "")
                    + "\n\n此处只修改本次隔离实验记录；应用启动仍锁定。"
                color: Theme.Palette.textBody
                font.pixelSize: 11
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
            Label {
                text: actionDialog.openedPreview.token_hint || ""
                color: Theme.Palette.textMuted
                font.pixelSize: 10
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
        }
        footer: RowLayout {
            spacing: 8
            Button {
                objectName: "appActionCancelButton"
                text: "取消"
                onClicked: appCatalog.cancelPreview(actionDialog.openedToken)
            }
            Item { Layout.fillWidth: true }
            Button {
                objectName: "appActionConfirmButton"
                text: actionDialog.openedPreview.action_label || "确认"
                highlighted: true
                onClicked: appCatalog.confirmAction(actionDialog.openedToken)
            }
        }
    }

    Dialog {
        id: executionConfirmationDialog
        objectName: "appExecutionConfirmationDialog"
        property string openedToken: ""
        property var openedPreview: ({})
        property bool closingStalePreview: false
        modal: true
        focus: true
        dim: true
        visible: root.executionBridge.confirmationVisible
        width: Math.min(root.width - 36, 560)
        anchors.centerIn: Overlay.overlay
        title: "仅确认固定测试替身模拟"
        standardButtons: Dialog.NoButton
        closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
        onOpened: {
            openedToken = root.executionBridge.preview.token || ""
            openedPreview = Object.assign({}, root.executionBridge.preview)
            executionWarningAcknowledgement.checked = false
        }
        onRejected: {
            if (openedToken.length > 0)
                root.executionBridge.cancelPreview(openedToken)
        }
        onClosed: {
            if (openedToken.length > 0 && root.executionBridge.confirmationVisible
                    && root.executionBridge.preview.token === openedToken)
                root.executionBridge.cancelPreview(openedToken)
            openedToken = ""
            openedPreview = ({})
        }
        Connections {
            target: root.executionBridge && root.executionBridge.changed ? root.executionBridge : null
            function onChanged() {
                if (!executionConfirmationDialog.closingStalePreview
                        && executionConfirmationDialog.visible
                        && executionConfirmationDialog.openedToken.length > 0
                        && root.executionBridge.preview.token !== executionConfirmationDialog.openedToken) {
                    executionConfirmationDialog.closingStalePreview = true
                    executionConfirmationDialog.close()
                    executionConfirmationDialog.closingStalePreview = false
                }
            }
        }
        contentItem: ColumnLayout {
            spacing: 10
            Label {
                objectName: "appExecutionConfirmationSummary"
                text: (executionConfirmationDialog.openedPreview.target_name || "") + " · " + (executionConfirmationDialog.openedPreview.target_location || "")
                      + "\n场景：" + (executionConfirmationDialog.openedPreview.scenario_text || "")
                      + "\n\n" + (executionConfirmationDialog.openedPreview.identity_text || "")
                      + "\n" + (executionConfirmationDialog.openedPreview.permission_text || "")
                      + "\n" + (executionConfirmationDialog.openedPreview.task_state_text || "")
                      + "\n" + (executionConfirmationDialog.openedPreview.execution_text || "")
                color: Theme.Palette.textBody
                font.pixelSize: 11
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
            StatusNotice {
                objectName: "appExecutionResourceNotice"
                Layout.fillWidth: true
                warning: Boolean(executionConfirmationDialog.openedPreview.warning_required)
                text: (executionConfirmationDialog.openedPreview.resource_text || "")
            }
            CheckBox {
                id: executionWarningAcknowledgement
                objectName: "appExecutionWarningAcknowledgement"
                visible: Boolean(executionConfirmationDialog.openedPreview.warning_required)
                text: "我已阅读资源说明，理解将消费一次性授权并写入模拟结果。"
                checked: false
            }
            Label {
                text: "确认只会调用进程内固定测试替身；不会启动程序、创建系统进程或激活窗口。"
                color: Theme.Palette.warningText
                font.pixelSize: 10
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
        }
        footer: RowLayout {
            Button {
                objectName: "appExecutionCancelPreviewButton"
                text: "取消并核验未尝试任务"
                onClicked: root.executionBridge.cancelPreview(executionConfirmationDialog.openedToken)
            }
            Item { Layout.fillWidth: true }
            Button {
                objectName: "appExecutionConfirmButton"
                text: "确认并运行测试替身"
                enabled: root.executionBridge.available
                         && (!Boolean(executionConfirmationDialog.openedPreview.warning_required)
                             || executionWarningAcknowledgement.checked)
                highlighted: true
                onClicked: root.executionBridge.confirmSimulation(
                               executionConfirmationDialog.openedToken,
                               executionWarningAcknowledgement.checked)
            }
        }
    }

    Dialog {
        id: launchConfirmationDialog
        objectName: "appLaunchConfirmationDialog"
        property string openedToken: ""
        property var openedPreview: ({})
        property bool closingStalePreview: false
        modal: true
        focus: true
        dim: true
        visible: appLaunchPreview.confirmationVisible
        width: Math.min(root.width - 36, 540)
        anchors.centerIn: Overlay.overlay
        title: "启动前授权演练（不启动应用）"
        standardButtons: Dialog.NoButton
        closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
        onOpened: {
            openedToken = appLaunchPreview.preview.token || ""
            openedPreview = Object.assign({}, appLaunchPreview.preview)
            acknowledgeResourceWarning.checked = false
        }
        onRejected: {
            if (openedToken.length > 0)
                appLaunchPreview.cancelPreview(openedToken)
        }
        onClosed: {
            if (openedToken.length > 0 && appLaunchPreview.confirmationVisible
                    && appLaunchPreview.preview.token === openedToken)
                appLaunchPreview.cancelPreview(openedToken)
            openedToken = ""
            openedPreview = ({})
        }
        Connections {
            target: appLaunchPreview
            function onChanged() {
                if (!launchConfirmationDialog.closingStalePreview
                        && launchConfirmationDialog.visible
                        && launchConfirmationDialog.openedToken.length > 0
                        && appLaunchPreview.preview.token !== launchConfirmationDialog.openedToken) {
                    launchConfirmationDialog.closingStalePreview = true
                    appLaunchPreview.dismissConfirmation(launchConfirmationDialog.openedToken)
                    launchConfirmationDialog.close()
                    launchConfirmationDialog.closingStalePreview = false
                }
            }
        }
        contentItem: ColumnLayout {
            spacing: 10
            Label {
                objectName: "appLaunchConfirmationSummary"
                text: (launchConfirmationDialog.openedPreview.target_name || "") + " · " + (launchConfirmationDialog.openedPreview.target_location || "")
                      + "\n\n" + (launchConfirmationDialog.openedPreview.identity_text || "")
                      + "\n" + (launchConfirmationDialog.openedPreview.permission_text || "")
                      + "\n" + (launchConfirmationDialog.openedPreview.task_state_text || "")
                      + "\n" + (launchConfirmationDialog.openedPreview.execution_text || "")
                color: Theme.Palette.textBody
                font.pixelSize: 11
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
            StatusNotice {
                objectName: "appLaunchResourceWarning"
                Layout.fillWidth: true
                warning: Boolean(launchConfirmationDialog.openedPreview.warning_required)
                text: (launchConfirmationDialog.openedPreview.resource_text || "") + "\n" + (launchConfirmationDialog.openedPreview.resource_warning || "")
            }
            CheckBox {
                id: acknowledgeResourceWarning
                objectName: "appLaunchResourceAcknowledgement"
                visible: Boolean(launchConfirmationDialog.openedPreview.warning_required)
                text: "我已阅读资源状态说明；本次只验证授权记录，不启动应用。"
                checked: false
            }
            Label {
                text: appLaunchPreview.drillAvailable
                    ? "确认后 V1 会写入批准审计，系统立即尝试取消准确任务；启动器与执行许可消费均未接线。"
                    : "执行消费者隔离未能证明；本次仅可取消预览，肯定授权演练已锁定。"
                color: Theme.Palette.warningText
                font.pixelSize: 10
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
        }
        footer: RowLayout {
            spacing: 8
            Button {
                objectName: "appLaunchCancelButton"
                text: "取消预览并核验"
                onClicked: appLaunchPreview.cancelPreview(launchConfirmationDialog.openedToken)
            }
            Item { Layout.fillWidth: true }
            Button {
                objectName: "appLaunchDrillConfirmButton"
                text: "确认授权演练（不启动）"
                enabled: appLaunchPreview.drillAvailable
                         && (!Boolean(launchConfirmationDialog.openedPreview.warning_required)
                             || acknowledgeResourceWarning.checked)
                highlighted: true
                onClicked: appLaunchPreview.confirmAuthorizationDrill(
                               launchConfirmationDialog.openedToken,
                               acknowledgeResourceWarning.checked)
            }
        }
    }
}
