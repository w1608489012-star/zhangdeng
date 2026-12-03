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
    property var userApplicationBridge: (typeof workspaceUserApplication !== "undefined"
        && workspaceUserApplication !== null) ? workspaceUserApplication : ({
            enabled: false, registeredTargets: [], selectedTargetId: 0,
            status: "当前会话未连接本机应用登记。",
            canAuthorizeStandalone: false,
            selectRegisteredTarget: function(_targetId) { return false }
        })
    property var directLaunchBridge: (typeof applicationDirectLaunch !== "undefined"
        && applicationDirectLaunch !== null) ? applicationDirectLaunch : ({
            enabled: false, canPrepare: false, previewOpen: false,
            confirmationAvailable: false, busy: false, unresolved: false,
            navigationBlocked: false, processCreated: false,
            processActiveKnown: false, processActive: false, processId: 0,
            state: "disabled", status: "普通演示模式未连接单应用启动服务。", preview: {},
            preparePreview: function(_targetId) { return false },
            confirm: function(_token, _acknowledge) { return false },
            cancelPreview: function(_token) { return false },
            recoverReadOnly: function() { return false }
        })

    ScrollView {
        id: pageScroll
        objectName: "appCatalogScrollView"
        anchors.fill: parent
        clip: true
        contentWidth: availableWidth
        ScrollBar.vertical: ZDScrollBar { policy: ScrollBar.AsNeeded }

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
                        font.pixelSize: Theme.Palette.fontSecondary
                        wrapMode: Text.Wrap
                        Layout.fillWidth: true
                    }
                }
                Rectangle {
                    radius: 9
                    visible: false
                    color: appCatalog.enabled ? Theme.Palette.surfaceWarning : Theme.Palette.surfaceSoft
                    implicitWidth: modeLabel.implicitWidth + 18
                    implicitHeight: modeLabel.implicitHeight + 12
                    Label {
                        id: modeLabel
                        text: appCatalog.enabled ? "临时应用实验"
                            : root.userApplicationBridge.enabled ? "持久化会话" : "功能演示"
                        color: appCatalog.enabled || root.userApplicationBridge.enabled
                            ? Theme.Palette.warningMuted : Theme.Palette.textMuted
                        font.pixelSize: Theme.Palette.fontSecondary
                        anchors.centerIn: parent
                    }
                }
                ZDButton {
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
                text: root.userApplicationBridge.enabled
                    ? root.userApplicationBridge.status
                        + " 应用登记与授权来自同一服务；登记不等于授权，授权也不等于启动。"
                    : appCatalog.modeNotice
            }

            SectionCard {
                objectName: "appRegisteredTargetsCard"
                visible: root.userApplicationBridge.enabled
                Layout.fillWidth: true
                Layout.leftMargin: 22
                Layout.rightMargin: 22
                title: "已登记的本机应用"
                subtitle: "每个目标都按当前文件身份和权限事实重新核验。独立启动和工作空间启动都须分别预览并逐次确认。"

                Flow {
                    Layout.fillWidth: true
                    spacing: 8
                    ZDButton {
                        objectName: "manageRegisteredAppsInWorkspace"
                        text: "前往工作空间登记或管理授权"
                        highlighted: true
                        onClicked: root.navigate("workspace")
                    }
                }

                Repeater {
                    objectName: "appRegisteredTargets"
                    model: root.userApplicationBridge.registeredTargets
                    delegate: Rectangle {
                        required property var modelData
                        Layout.fillWidth: true
                        implicitHeight: registeredTargetColumn.implicitHeight + 18
                        radius: 8
                        color: Theme.Palette.surfaceSoft
                        border.color: Theme.Palette.borderSubtle
                        RowLayout {
                            anchors.fill: parent
                            anchors.margins: 9
                            spacing: 10
                            ColumnLayout {
                                id: registeredTargetColumn
                                Layout.fillWidth: true
                                spacing: 3
                                Label {
                                    text: modelData.display_name || "未命名应用"
                                    color: Theme.Palette.textPrimary
                                    font.pixelSize: Theme.Palette.fontSecondary
                                    font.weight: Font.DemiBold
                                    wrapMode: Text.Wrap
                                    Layout.fillWidth: true
                                }
                                Label {
                                    text: modelData.authorized
                                        ? "目标启动授权已启用；仍需工作空间逐次确认。"
                                        : (modelData.reason || "当前不可启动；请重新核验。")
                                    color: modelData.authorized
                                        ? Theme.Palette.dataSecondary : Theme.Palette.warningText
                                    font.pixelSize: Theme.Palette.fontMetadata
                                    wrapMode: Text.Wrap
                                    Layout.fillWidth: true
                                }
                            }
                            ZDButton {
                                objectName: "appRegisteredTargetSelect_" + modelData.target_id
                                text: Number(modelData.target_id) === root.userApplicationBridge.selectedTargetId
                                    ? "当前选中" : "选择"
                                enabled: Number(modelData.target_id) !== root.userApplicationBridge.selectedTargetId
                                onClicked: root.userApplicationBridge.selectRegisteredTarget(modelData.target_id)
                            }
                        }
                    }
                }

                Label {
                    visible: root.userApplicationBridge.registeredTargets.length === 0
                    text: "没有已登记的本机应用。需要添加时，请在工作空间页面通过文件选择器逐个选择。"
                    color: Theme.Palette.textSubtle
                    font.pixelSize: Theme.Palette.fontMetadata
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }
            }

            SectionCard {
                objectName: "appDirectLaunchCard"
                visible: root.userApplicationBridge.enabled
                Layout.fillWidth: true
                Layout.leftMargin: 22
                Layout.rightMargin: 22
                title: "单应用独立启动"
                subtitle: "使用应用登记服务、应用权限和 Windows 启动器；登记不等于授权，授权不等于本次启动。"

                StatusNotice {
                    objectName: "appDirectLaunchSafetyNotice"
                    Layout.fillWidth: true
                    warning: true
                    text: "仅启动当前明确选择、已登记且文件身份重新核验的单个应用。不会使用工作空间启动路径，也不会自动重试。"
                }
                Flow {
                    Layout.fillWidth: true
                    spacing: 8
                    ZDButton {
                        objectName: "authorizeStandaloneApplication"
                        text: "单独确认此应用的启动权限…"
                        visible: root.userApplicationBridge.canAuthorizeStandalone
                        enabled: root.userApplicationBridge.canAuthorizeStandalone
                        onClicked: standalonePermissionConfirmation.open()
                    }
                    ZDButton {
                        objectName: "prepareDirectApplicationLaunch"
                        text: "生成单应用启动预览"
                        enabled: root.directLaunchBridge.canPrepare
                                 && Number(root.userApplicationBridge.selectedTargetId) > 0
                        highlighted: true
                        onClicked: root.directLaunchBridge.preparePreview(
                                       Number(root.userApplicationBridge.selectedTargetId))
                    }
                    ZDButton {
                        objectName: "confirmDirectApplicationLaunch"
                        text: "审阅本次启动确认"
                        visible: root.directLaunchBridge.confirmationAvailable
                        enabled: root.directLaunchBridge.confirmationAvailable
                        onClicked: directLaunchConfirmation.open()
                    }
                    ZDButton {
                        objectName: "cancelDirectApplicationPreview"
                        text: "取消预览"
                        visible: root.directLaunchBridge.previewOpen
                        enabled: root.directLaunchBridge.previewOpen
                        onClicked: root.directLaunchBridge.cancelPreview(
                                       String(root.directLaunchBridge.preview.token || ""))
                    }
                    ZDButton {
                        objectName: "recoverDirectApplicationLaunch"
                        text: "只读核验 UNKNOWN"
                        visible: root.directLaunchBridge.unresolved
                        enabled: root.directLaunchBridge.unresolved
                        onClicked: root.directLaunchBridge.recoverReadOnly()
                    }
                }
                GridLayout {
                    objectName: "appDirectLaunchFacts"
                    visible: root.directLaunchBridge.previewOpen
                    columns: 2
                    Layout.fillWidth: true
                    Label { text: "本次目标"; color: Theme.Palette.textMuted; font.pixelSize: Theme.Palette.fontSecondary }
                    Label {
                        objectName: "appDirectLaunchTarget"
                        text: (root.directLaunchBridge.preview.name || "")
                              + " · ID " + String(root.directLaunchBridge.preview.target_id || "")
                        color: Theme.Palette.textBody
                        wrapMode: Text.Wrap
                        Layout.fillWidth: true
                    }
                    Label { text: "身份与权限"; color: Theme.Palette.textMuted; font.pixelSize: Theme.Palette.fontSecondary }
                    Label {
                        text: (root.directLaunchBridge.preview.identity_text || "") + "\n"
                              + (root.directLaunchBridge.preview.permission_text || "")
                        color: Theme.Palette.infoText
                        wrapMode: Text.Wrap
                        Layout.fillWidth: true
                    }
                    Label { text: "资源状态"; color: Theme.Palette.textMuted; font.pixelSize: Theme.Palette.fontSecondary }
                    Label {
                        text: root.directLaunchBridge.preview.resource_text || ""
                        color: root.directLaunchBridge.preview.warning_required
                            ? Theme.Palette.warningText : Theme.Palette.textBody
                        wrapMode: Text.Wrap
                        Layout.fillWidth: true
                    }
                    Label { text: "任务结果"; color: Theme.Palette.textMuted; font.pixelSize: Theme.Palette.fontSecondary }
                    Label {
                        objectName: "appDirectLaunchStatus"
                        text: root.directLaunchBridge.status
                        color: root.directLaunchBridge.unresolved
                            ? Theme.Palette.warningText : Theme.Palette.textBody
                        wrapMode: Text.Wrap
                        Layout.fillWidth: true
                    }
                }
                Label {
                    objectName: "appDirectLaunchLifecycle"
                    visible: root.directLaunchBridge.state === "completed"
                             || root.directLaunchBridge.state === "failed"
                             || root.directLaunchBridge.unresolved
                    text: root.directLaunchBridge.processCreated
                        ? (root.directLaunchBridge.processActiveKnown
                           ? (root.directLaunchBridge.processActive
                              ? "已证明进程创建；当前仍运行。" : "已证明进程创建；当前已退出。")
                           : "已证明进程创建；当前运行状态未知。")
                        : (root.directLaunchBridge.unresolved
                           ? "进程创建事实未知；不可重试。"
                           : "未确认进程创建。")
                    color: root.directLaunchBridge.unresolved
                        ? Theme.Palette.warningText : Theme.Palette.textMuted
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }
                Label {
                    objectName: "appDirectLaunchStatusNotice"
                    text: root.directLaunchBridge.status
                    color: root.directLaunchBridge.unresolved
                        ? Theme.Palette.warningText : Theme.Palette.textMuted
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }
            }

            SectionCard {
                objectName: "appCatalogCandidateCard"
                visible: !root.userApplicationBridge.enabled || appCatalog.enabled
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
                        font.pixelSize: Theme.Palette.fontMetadata
                        Layout.fillWidth: true
                    }
                    ZDButton {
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
                        ScrollBar.vertical: ZDScrollBar { policy: ScrollBar.AsNeeded }
                        delegate: ZDButton {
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
                                        font.pixelSize: Theme.Palette.fontMetadata
                                        font.weight: Font.DemiBold
                                        elide: Text.ElideRight
                                        Layout.fillWidth: true
                                    }
                                    Label {
                                        text: modelData.location_label + " · " + modelData.fixture_label
                                        color: Theme.Palette.dataSecondary
                                        font.pixelSize: Theme.Palette.fontMetadata
                                        elide: Text.ElideRight
                                        Layout.fillWidth: true
                                    }
                                }
                                Label {
                                    text: modelData.registration_text
                                    color: modelData.registered
                                        ? Theme.Palette.infoText : Theme.Palette.textSubtle
                                    font.pixelSize: Theme.Palette.fontMetadata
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
                    font.pixelSize: Theme.Palette.fontMetadata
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
                    columns: width >= 920 ? 4 : (width >= 560 ? 2 : 1)
                    columnSpacing: 14
                    rowSpacing: 5

                    Label { text: "登记状态"; color: Theme.Palette.textMuted; font.pixelSize: Theme.Palette.fontMetadata }
                    Label {
                        objectName: "appRegistrationState"
                        text: appCatalog.selected.registration_text || "未选择"
                        color: Theme.Palette.textBody
                        font.pixelSize: Theme.Palette.fontSecondary
                        wrapMode: Text.Wrap
                    }
                    Label { text: "目标授权"; color: Theme.Palette.textMuted; font.pixelSize: Theme.Palette.fontSecondary }
                    Label {
                        objectName: "appGrantState"
                        text: appCatalog.selected.grant_text || "未选择"
                        color: appCatalog.selected.has_conflict
                            ? Theme.Palette.warningText : Theme.Palette.textBody
                        font.pixelSize: Theme.Palette.fontSecondary
                        wrapMode: Text.Wrap
                    }
                    Label { text: "全局启动技能"; color: Theme.Palette.textMuted; font.pixelSize: Theme.Palette.fontSecondary }
                    Label {
                        objectName: "appGlobalSkillState"
                        text: appCatalog.selected.skill_text || "状态未知"
                        color: Theme.Palette.textBody
                        font.pixelSize: Theme.Palette.fontSecondary
                    }
                    Label { text: "文件身份"; color: Theme.Palette.textMuted; font.pixelSize: Theme.Palette.fontSecondary }
                    Label {
                        objectName: "appFileIdentityState"
                        text: appCatalog.selected.identity_text || "未核验"
                        color: appCatalog.selected.file_safe
                            ? Theme.Palette.textBody : Theme.Palette.warningText
                        font.pixelSize: Theme.Palette.fontSecondary
                        wrapMode: Text.Wrap
                    }
                    Label { text: "启动权限"; color: Theme.Palette.textMuted; font.pixelSize: Theme.Palette.fontSecondary }
                    Label {
                        objectName: "appPermissionCheckState"
                        text: appCatalog.selected.permission_check_text || "未核验"
                        color: Theme.Palette.textBody
                        font.pixelSize: Theme.Palette.fontSecondary
                        wrapMode: Text.Wrap
                    }
                    Label { text: "实际执行"; color: Theme.Palette.textMuted; font.pixelSize: Theme.Palette.fontSecondary }
                    Label {
                        objectName: "appExecutionState"
                        text: appCatalog.selected.execution_text || "当前没有可核验的启动状态"
                        color: Theme.Palette.warningText
                        font.pixelSize: Theme.Palette.fontMetadata
                    }
                }

                Label {
                    objectName: "appSelectedStatus"
                    text: appCatalog.selected.status_text || "应用目录未连接"
                    color: appCatalog.selected.has_conflict
                        ? Theme.Palette.warningText : Theme.Palette.textMuted
                    font.pixelSize: Theme.Palette.fontSecondary
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }

                Flow {
                    Layout.fillWidth: true
                    spacing: 7

                    ZDButton {
                        objectName: "appRegisterPreviewButton"
                        text: appCatalog.selected.registered
                            ? "预览重新登记并恢复授权" : "预览登记并授权"
                        enabled: appCatalog.enabled && Boolean(appCatalog.selected.can_register)
                        onClicked: appCatalog.prepareAction(appCatalog.selected.token, "register")
                    }
                    ZDButton {
                        objectName: "appDisablePreviewButton"
                        text: "预览停用并撤权"
                        enabled: appCatalog.enabled && Boolean(appCatalog.selected.can_disable)
                        onClicked: appCatalog.prepareAction(appCatalog.selected.token, "disable")
                    }
                    ZDButton {
                        objectName: "appEnablePreviewButton"
                        text: "预览重新启用授权"
                        enabled: appCatalog.enabled && Boolean(appCatalog.selected.can_enable)
                        onClicked: appCatalog.prepareAction(appCatalog.selected.token, "enable")
                    }
                }

                ZDButton {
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
                    ZDButton {
                        objectName: "appLaunchPrepareButton"
                        text: "生成启动前预览（写入临时任务）"
                        enabled: appCatalog.enabled && appLaunchPreview.enabled
                                 && Boolean(appCatalog.selected.can_launch_preview)
                                 && !appLaunchPreview.previewOpen
                                 && !appLaunchPreview.recoveryAvailable
                        onClicked: appLaunchPreview.preparePreview(appCatalog.selected.token)
                    }
                    ZDButton {
                        objectName: "appLaunchContinueConfirmationButton"
                        visible: appLaunchPreview.previewOpen && !appLaunchPreview.confirmationVisible
                        text: "继续核对当前确认"
                        onClicked: appLaunchPreview.openConfirmation()
                    }
                    ZDButton {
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
                    Label { text: "当前目标"; color: Theme.Palette.textMuted; font.pixelSize: Theme.Palette.fontMetadata }
                    Label {
                        objectName: "appLaunchTargetLabel"
                        text: (appLaunchPreview.preview.target_name || "") + " · "
                              + (appLaunchPreview.preview.target_location || "")
                        color: Theme.Palette.textBody
                        font.pixelSize: Theme.Palette.fontSecondary
                        wrapMode: Text.Wrap
                        Layout.fillWidth: true
                    }
                    Label { text: "身份与目标授权"; color: Theme.Palette.textMuted; font.pixelSize: Theme.Palette.fontSecondary }
                    Label {
                        text: (appLaunchPreview.preview.identity_text || "等待核验")
                              + " · " + (appLaunchPreview.preview.permission_text || "")
                        color: Theme.Palette.infoText
                        font.pixelSize: Theme.Palette.fontSecondary
                        wrapMode: Text.Wrap
                        Layout.fillWidth: true
                    }
                    Label { text: "资源状态"; color: Theme.Palette.textMuted; font.pixelSize: Theme.Palette.fontSecondary }
                    Label {
                        objectName: "appLaunchResourceState"
                        text: appLaunchPreview.preview.resource_text || "尚未检查"
                        color: appLaunchPreview.preview.warning_required
                            ? Theme.Palette.warningText : Theme.Palette.textBody
                        font.pixelSize: Theme.Palette.fontSecondary
                        wrapMode: Text.Wrap
                        Layout.fillWidth: true
                    }
                    Label { text: "实际执行"; color: Theme.Palette.textMuted; font.pixelSize: Theme.Palette.fontSecondary }
                    Label {
                        text: appLaunchPreview.preview.execution_text || "真实启动已锁定"
                        color: Theme.Palette.warningText
                        font.pixelSize: Theme.Palette.fontSecondary
                        wrapMode: Text.Wrap
                        Layout.fillWidth: true
                    }
                }

                Label {
                    objectName: "appLaunchPreviewStatus"
                    text: appLaunchPreview.status
                    color: appLaunchPreview.status.startsWith("未知")
                        ? Theme.Palette.warningText : Theme.Palette.textMuted
                    font.pixelSize: Theme.Palette.fontSecondary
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
                    font.pixelSize: Theme.Palette.fontSecondary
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
                            font.pixelSize: Theme.Palette.fontMetadata
                            elide: Text.ElideRight
                            Layout.fillWidth: true
                        }
                        Label {
                            text: modelData.occurred_at
                            color: Theme.Palette.textSubtle
                            font.pixelSize: Theme.Palette.fontMetadata
                        }
                    }
                }
                Label {
                    visible: appCatalog.history.length === 0
                    text: appCatalog.enabled
                        ? "所选目标暂无登记或授权变更记录。"
                        : "当前模式没有应用授权历史。"
                    color: Theme.Palette.textSubtle
                    font.pixelSize: Theme.Palette.fontMetadata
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
                subtitle: "按当前合成目标读取任务、任务事件与权限审计；仅浏览不会创建任务或写入数据库。"

                RowLayout {
                    Layout.fillWidth: true
                    Label {
                        objectName: "appLaunchHistoryNotice"
                        visible: appLaunchPreview.historyTruncated
                        text: appLaunchPreview.historyNotice
                        color: Theme.Palette.warningText
                        font.pixelSize: Theme.Palette.fontSecondary
                        Layout.fillWidth: true
                    }
                    ZDButton {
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
                            font.pixelSize: Theme.Palette.fontMetadata
                        }
                        Label {
                            text: modelData.status_text
                            color: modelData.status_text.startsWith("未知")
                                ? Theme.Palette.warningText : Theme.Palette.textMuted
                            font.pixelSize: Theme.Palette.fontSecondary
                            wrapMode: Text.Wrap
                            Layout.fillWidth: true
                        }
                        Label {
                            text: modelData.occurred_at
                            color: Theme.Palette.textSubtle
                            font.pixelSize: Theme.Palette.fontMetadata
                        }
                    }
                }
                Label {
                    visible: appLaunchPreview.history.length === 0
                    text: "当前合成目标尚无启动预览任务。"
                    color: Theme.Palette.textSubtle
                    font.pixelSize: Theme.Palette.fontMetadata
                }
            }

            SectionCard {
                objectName: "appExecutionLabCard"
                visible: root.executionBridge.enabled
                Layout.fillWidth: true
                Layout.leftMargin: 22
                Layout.rightMargin: 22
                title: "固定测试替身模拟"
                subtitle: "明确确认会消费一次性授权并记录本次隔离执行结果。只调用进程内固定替身，不启动真实应用。"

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
                    ZDComboBox {
                        id: simulationScenario
                        objectName: "appExecutionScenario"
                        width: Math.min(360, Math.max(240, root.width - 64))
                        model: root.executionBridge.scenarios
                        textRole: "label"
                        currentIndex: 0
                    }
                    ZDButton {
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
                    ZDButton {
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
                    Label { text: "当前目标"; color: Theme.Palette.textMuted; font.pixelSize: Theme.Palette.fontMetadata }
                    Label {
                        objectName: "appExecutionTargetLabel"
                        text: (root.executionBridge.preview.target_name || "") + " · "
                              + (root.executionBridge.preview.target_location || "")
                        color: Theme.Palette.textBody
                        wrapMode: Text.Wrap
                        Layout.fillWidth: true
                    }
                    Label { text: "固定场景"; color: Theme.Palette.textMuted; font.pixelSize: Theme.Palette.fontSecondary }
                    Label {
                        text: root.executionBridge.preview.scenario_text || ""
                        color: Theme.Palette.infoText
                        wrapMode: Text.Wrap
                        Layout.fillWidth: true
                    }
                    Label { text: "授权与执行"; color: Theme.Palette.textMuted; font.pixelSize: Theme.Palette.fontSecondary }
                    Label {
                        text: (root.executionBridge.preview.permission_text || "") + "\n"
                              + (root.executionBridge.preview.execution_text || "")
                        color: Theme.Palette.warningText
                        wrapMode: Text.Wrap
                        Layout.fillWidth: true
                    }
                    Label { text: "资源状态"; color: Theme.Palette.textMuted; font.pixelSize: Theme.Palette.fontSecondary }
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
                    ZDButton {
                        objectName: "appExecutionRecoveryButton"
                        visible: root.executionBridge.recoveryAvailable
                        text: "只读核查结果"
                        onClicked: root.executionBridge.recoverReadOnly()
                    }
                    ZDButton {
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
                    font.pixelSize: Theme.Palette.fontSecondary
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
                subtitle: "只读显示所选合成目标的任务、执行门和结果审计核验；浏览不会新增记录。"
                RowLayout {
                    Layout.fillWidth: true
                    Label {
                        visible: root.executionBridge.historyTruncated
                        text: root.executionBridge.historyNotice
                        color: Theme.Palette.warningText
                        font.pixelSize: Theme.Palette.fontSecondary
                        Layout.fillWidth: true
                    }
                    ZDButton {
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
                        Label { text: modelData.task_text; color: Theme.Palette.textBody; font.pixelSize: Theme.Palette.fontSecondary }
                        Label {
                            text: modelData.status_text
                            color: modelData.status_text.startsWith("未知")
                                ? Theme.Palette.warningText : Theme.Palette.textMuted
                            font.pixelSize: Theme.Palette.fontSecondary
                            wrapMode: Text.Wrap
                            Layout.fillWidth: true
                        }
                        Label { text: modelData.occurred_at; color: Theme.Palette.textSubtle; font.pixelSize: Theme.Palette.fontMetadata }
                    }
                }
                Label {
                    visible: root.executionBridge.history.length === 0
                    text: "当前合成目标暂无可核验应用任务。"
                    color: Theme.Palette.textSubtle
                    font.pixelSize: Theme.Palette.fontMetadata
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
                font.pixelSize: Theme.Palette.fontSecondary
                wrapMode: Text.Wrap
            }
        }
    }

    ZDDialog {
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
                font.pixelSize: Theme.Palette.fontSecondary
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
            Label {
                text: actionDialog.openedPreview.token_hint || ""
                color: Theme.Palette.textMuted
                font.pixelSize: Theme.Palette.fontMetadata
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
        }
        footer: ZDDialogFooter {
            spacing: 8
            ZDButton {
                objectName: "appActionCancelButton"
                text: "取消"
                onClicked: appCatalog.cancelPreview(actionDialog.openedToken)
            }
            Item { Layout.fillWidth: true }
            ZDButton {
                objectName: "appActionConfirmButton"
                text: actionDialog.openedPreview.action_label || "确认"
                highlighted: true
                onClicked: appCatalog.confirmAction(actionDialog.openedToken)
            }
        }
    }

    ZDDialog {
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
                font.pixelSize: Theme.Palette.fontSecondary
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
            StatusNotice {
                objectName: "appExecutionResourceNotice"
                Layout.fillWidth: true
                warning: Boolean(executionConfirmationDialog.openedPreview.warning_required)
                text: (executionConfirmationDialog.openedPreview.resource_text || "")
            }
            ZDCheckBox {
                id: executionWarningAcknowledgement
                objectName: "appExecutionWarningAcknowledgement"
                visible: Boolean(executionConfirmationDialog.openedPreview.warning_required)
                text: "我已阅读资源说明，理解将消费一次性授权并写入模拟结果。"
                checked: false
            }
            Label {
                text: "确认只会调用进程内固定测试替身；不会启动程序、创建系统进程或激活窗口。"
                color: Theme.Palette.warningText
                font.pixelSize: Theme.Palette.fontSecondary
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
        }
        footer: ZDDialogFooter {
            ZDButton {
                objectName: "appExecutionCancelPreviewButton"
                text: "取消并核验未尝试任务"
                onClicked: root.executionBridge.cancelPreview(executionConfirmationDialog.openedToken)
            }
            Item { Layout.fillWidth: true }
            ZDButton {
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

    ZDDialog {
        id: standalonePermissionConfirmation
        objectName: "standaloneApplicationPermissionConfirmation"
        modal: true
        focus: true
        dim: true
        width: Math.min(root.width - 36, 500)
        anchors.centerIn: Overlay.overlay
        title: "单独确认应用启动权限"
        standardButtons: Dialog.NoButton
        closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
        contentItem: ColumnLayout {
            spacing: 10
            Label {
                text: "此操作只为当前已登记应用授予启动权限。它不会启动应用；以后每次启动仍需重新生成预览并明确确认。"
                color: Theme.Palette.textBody
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
            Label {
                text: root.userApplicationBridge.status
                color: Theme.Palette.warningText
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
        }
        footer: ZDDialogFooter {
            spacing: 8
            ZDButton { text: "返回"; onClicked: standalonePermissionConfirmation.close() }
            Item { Layout.fillWidth: true }
            ZDButton {
                objectName: "confirmStandaloneApplicationPermission"
                text: "明确授予权限"
                highlighted: true
                enabled: root.userApplicationBridge.canAuthorizeStandalone
                onClicked: {
                    if (root.userApplicationBridge.authorizeSelectedTargetStandalone())
                        standalonePermissionConfirmation.close()
                }
            }
        }
    }

    ZDDialog {
        id: directLaunchConfirmation
        objectName: "directApplicationLaunchConfirmation"
        property string openedToken: ""
        property var openedPreview: ({})
        modal: true
        focus: true
        dim: true
        width: Math.min(root.width - 36, 540)
        anchors.centerIn: Overlay.overlay
        title: "确认本次单应用启动"
        standardButtons: Dialog.NoButton
        closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
        onOpened: {
            openedToken = root.directLaunchBridge.preview.token || ""
            openedPreview = Object.assign({}, root.directLaunchBridge.preview)
            directLaunchWarningAcknowledgement.checked = false
        }
        onRejected: {
            if (openedToken.length > 0)
                root.directLaunchBridge.cancelPreview(openedToken)
        }
        onClosed: {
            if (openedToken.length > 0 && root.directLaunchBridge.previewOpen
                    && root.directLaunchBridge.preview.token === openedToken)
                root.directLaunchBridge.cancelPreview(openedToken)
            openedToken = ""
            openedPreview = ({})
        }
        Connections {
            target: root.directLaunchBridge && root.directLaunchBridge.changed
                ? root.directLaunchBridge : null
            function onChanged() {
                if (directLaunchConfirmation.visible && directLaunchConfirmation.openedToken.length > 0) {
                    if (!root.directLaunchBridge.previewOpen) {
                        directLaunchConfirmation.close()
                    } else if (String(root.directLaunchBridge.preview.token || "")
                               === directLaunchConfirmation.openedToken) {
                        directLaunchConfirmation.openedPreview = Object.assign(
                            {}, root.directLaunchBridge.preview)
                    }
                }
            }
        }
        contentItem: ColumnLayout {
            spacing: 10
            Label {
                objectName: "directApplicationLaunchConfirmationSummary"
                text: (directLaunchConfirmation.openedPreview.name || "")
                      + " · 目标 ID " + String(directLaunchConfirmation.openedPreview.target_id || "")
                      + "\n\n" + (directLaunchConfirmation.openedPreview.identity_text || "")
                      + "\n" + (directLaunchConfirmation.openedPreview.permission_text || "")
                      + "\n" + (directLaunchConfirmation.openedPreview.execution_text || "")
                color: Theme.Palette.textBody
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
            StatusNotice {
                objectName: "directApplicationLaunchResourceNotice"
                Layout.fillWidth: true
                warning: Boolean(directLaunchConfirmation.openedPreview.warning_required)
                text: directLaunchConfirmation.openedPreview.resource_text || ""
            }
            ZDCheckBox {
                id: directLaunchWarningAcknowledgement
                objectName: "directApplicationLaunchWarningAcknowledgement"
                visible: Boolean(directLaunchConfirmation.openedPreview.warning_required)
                text: "我已阅读资源状态；确认后将尝试创建本次应用进程。"
                checked: false
            }
            Label {
                text: "确认后启动服务会消费一次性授权并创建真实进程。掌灯不保证应用完成加载，也不会在失败或未知时自动重试。"
                color: Theme.Palette.warningText
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
        }
        footer: ZDDialogFooter {
            spacing: 8
            ZDButton {
                objectName: "directApplicationLaunchCancelButton"
                text: "取消并核验"
                onClicked: {
                    root.directLaunchBridge.cancelPreview(directLaunchConfirmation.openedToken)
                    directLaunchConfirmation.close()
                }
            }
            Item { Layout.fillWidth: true }
            ZDButton {
                objectName: "directApplicationLaunchConfirmButton"
                text: "明确确认并启动"
                highlighted: true
                enabled: root.directLaunchBridge.confirmationAvailable
                         && (!Boolean(directLaunchConfirmation.openedPreview.warning_required)
                             || directLaunchWarningAcknowledgement.checked)
                onClicked: {
                    if (root.directLaunchBridge.confirm(
                            directLaunchConfirmation.openedToken,
                            directLaunchWarningAcknowledgement.checked))
                        directLaunchConfirmation.close()
                }
            }
        }
    }

    ZDDialog {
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
                font.pixelSize: Theme.Palette.fontSecondary
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
            StatusNotice {
                objectName: "appLaunchResourceWarning"
                Layout.fillWidth: true
                warning: Boolean(launchConfirmationDialog.openedPreview.warning_required)
                text: (launchConfirmationDialog.openedPreview.resource_text || "") + "\n" + (launchConfirmationDialog.openedPreview.resource_warning || "")
            }
            ZDCheckBox {
                id: acknowledgeResourceWarning
                objectName: "appLaunchResourceAcknowledgement"
                visible: Boolean(launchConfirmationDialog.openedPreview.warning_required)
                text: "我已阅读资源状态说明；本次只验证授权记录，不启动应用。"
                checked: false
            }
            Label {
                text: appLaunchPreview.drillAvailable
                    ? "确认后系统会写入批准审计并尝试取消所选任务；启动器与执行许可消费均未接线。"
                    : "执行消费者隔离未能证明；本次仅可取消预览，肯定授权演练已锁定。"
                color: Theme.Palette.warningText
                font.pixelSize: Theme.Palette.fontSecondary
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
        }
        footer: ZDDialogFooter {
            spacing: 8
            ZDButton {
                objectName: "appLaunchCancelButton"
                text: "取消预览并核验"
                onClicked: appLaunchPreview.cancelPreview(launchConfirmationDialog.openedToken)
            }
            Item { Layout.fillWidth: true }
            ZDButton {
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
