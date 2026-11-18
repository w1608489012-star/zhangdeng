import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../theme" as Theme

Item {
    id: root
    objectName: "settingsPage"
    readonly property var preferenceService: typeof preferences === "undefined" ? null : preferences

    Connections {
        target: root.preferenceService
        function onThemeChanged(value) { Theme.Palette.themeMode = value }
        function onDensityChanged(value) { Theme.Palette.densityMode = value }
    }
    property string selectedCategory: "appearance"
    property string statusMessage: ""
    readonly property string currentTheme: Theme.Palette.themeMode
    readonly property string currentDensity: Theme.Palette.densityMode
    readonly property int categoryCount: categoryRepeater.count
    property var categories: [
        { id: "appearance", label: "外观与操作" },
        { id: "workspace", label: "工作空间" },
        { id: "files", label: "文件与记录" },
        { id: "security", label: "权限与安全" },
        { id: "system", label: "设备与应用" },
        { id: "advanced", label: "高级与恢复" }
    ]

    function modeName() {
        if (shell.sessionMode === "isolated_filelab") return "临时文件实验"
        if (shell.sessionMode === "isolated_planlab") return "启动前计划实验"
        if (shell.sessionMode === "isolated_workspace") return "临时 SQLite 工作空间实验"
        return "默认演示模式"
    }

    function modeSummary() {
        if (shell.sessionMode === "isolated_filelab")
            return "使用专属临时数据库与合成目录。搜索只读取文件名和元数据，预览与取消核验写入临时记录；不读取正文、不确认执行、不修改文件。"
        if (shell.sessionMode === "isolated_planlab")
            return "使用临时 SQLite。保存、生成计划和取消核验会写入本次会话数据；不授权、不启动程序。"
        if (shell.sessionMode === "isolated_workspace")
            return "使用临时 SQLite 工作空间数据；保存会写入本次会话，正常关闭后清理。未接入正式数据库或个人文件。"
        return "仅显示内存中的合成示例，不连接数据库、不读取个人文件、不授权或执行。"
    }

    function workspaceStatus() {
        if (shell.sessionMode === "demo")
            return workspaceCore.enabled ? "服务已连接，但默认演示模式不开放" : "默认演示模式 · 尚未接入"
        return workspaceCore.enabled ? "当前隔离会话可用" : "工作空间服务尚未接入当前会话"
    }

    function planStatus() {
        if (shell.sessionMode === "isolated_planlab" && planPreview.enabled)
            return "当前启动前计划实验可用"
        if (planPreview.enabled)
            return "桥接已存在，但当前运行模式不开放"
        return "尚未接入当前会话"
    }

    function fileStatus() {
        if (shell.sessionMode === "isolated_filelab" && fileSearch.enabled)
            return "当前临时文件实验可用"
        if (fileSearch.enabled)
            return "桥接已存在，但当前运行模式不开放"
        return "尚未接入当前会话"
    }

    function renameStatus() {
        if (shell.sessionMode === "isolated_filelab" && fileRenamePreview.enabled)
            return "仅可生成并核查临时预览，不会修改文件"
        if (fileRenamePreview.enabled)
            return "桥接已存在，但当前运行模式不开放"
        return "尚未接入当前会话"
    }

    function historyStatus() {
        if (shell.sessionMode === "isolated_filelab" && fileTaskHistory.enabled)
            return "临时文件任务历史可只读查看"
        if (shell.sessionMode === "isolated_planlab" && workspaceHistory.enabled)
            return "临时工作空间任务历史可只读查看"
        return "尚未接入当前会话"
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: Theme.Palette.pageMargin
        spacing: Theme.Palette.compactDensity ? 8 : 13

        RowLayout {
            Layout.fillWidth: true
            spacing: 12
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 2
                Label {
                    text: "设置中心"
                    color: Theme.Palette.textPrimary
                    font.pixelSize: 23
                    font.weight: Font.DemiBold
                    Layout.fillWidth: true
                }
                Label {
                    text: "调整当前窗口外观，并查看本次会话实际接入的功能。"
                    color: Theme.Palette.textMuted
                    font.pixelSize: 11
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }
            }
            Rectangle {
                Layout.alignment: Qt.AlignRight | Qt.AlignVCenter
                implicitWidth: modeBadge.implicitWidth + 20
                implicitHeight: modeBadge.implicitHeight + 14
                radius: 9
                color: Theme.Palette.surfaceAccent
                border.color: Theme.Palette.borderAccent
                Label {
                    id: modeBadge
                    objectName: "settingsModeStatus"
                    anchors.centerIn: parent
                    text: root.modeName()
                    color: Theme.Palette.accentText
                    font.pixelSize: 10
                    font.weight: Font.DemiBold
                    wrapMode: Text.Wrap
                }
            }
        }

        Rectangle {
            Layout.fillWidth: true
            implicitHeight: noticeColumn.implicitHeight + (Theme.Palette.compactDensity ? 16 : 22)
            radius: 10
            color: Theme.Palette.surfaceInfo
            border.color: Theme.Palette.borderInfo
            ColumnLayout {
                id: noticeColumn
                anchors.fill: parent
                anchors.margins: Theme.Palette.compactDensity ? 8 : 11
                spacing: 4
                Label {
                    text: root.modeSummary()
                    color: Theme.Palette.infoText
                    font.pixelSize: 10
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }
                Label {
                    objectName: "settingsSafetyNotice"
                    text: "主题和密度保存在 V2 专属的本机偏好文件中；如果保存失败，当前窗口仍立即生效并会明确提示下次启动无法恢复。本页不写入 V1 配置或业务数据库、不改变 Windows 显示缩放，也不会触发搜索、任务、计划、取消、授权、程序启动或文件操作。"
                    color: Theme.Palette.textMuted
                    font.pixelSize: 10
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }
            }
        }

        RowLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: Theme.Palette.compactDensity ? 10 : 14

            Rectangle {
                objectName: "settingsCategoryPanel"
                Layout.preferredWidth: Theme.Palette.compactDensity ? 150 : 170
                Layout.minimumWidth: 138
                Layout.fillHeight: true
                radius: 12
                color: Theme.Palette.surface
                border.color: Theme.Palette.borderSoft
                ColumnLayout {
                    anchors.fill: parent
                    anchors.margins: Theme.Palette.compactDensity ? 8 : 11
                    spacing: 6
                    Label {
                        text: "设置分类"
                        color: Theme.Palette.textSubtle
                        font.pixelSize: 10
                        font.weight: Font.DemiBold
                        Layout.leftMargin: 7
                        Layout.bottomMargin: 2
                    }
                    Repeater {
                        id: categoryRepeater
                        model: root.categories
                        delegate: Button {
                            required property var modelData
                            objectName: "settings" + modelData.id.charAt(0).toUpperCase()
                                + modelData.id.slice(1) + "Category"
                            Layout.fillWidth: true
                            Layout.preferredHeight: Theme.Palette.compactDensity ? 34 : 38
                            text: modelData.label
                            highlighted: root.selectedCategory === modelData.id
                            leftPadding: 9
                            rightPadding: 7
                            font.pixelSize: Theme.Palette.compactDensity ? 10 : 11
                            contentItem: Label {
                                text: parent.text
                                color: parent.highlighted ? Theme.Palette.accentText : Theme.Palette.textSecondary
                                font: parent.font
                                verticalAlignment: Text.AlignVCenter
                                elide: Text.ElideRight
                            }
                            background: Rectangle {
                                radius: 7
                                color: parent.highlighted ? Theme.Palette.surfaceAccent : (parent.hovered ? Theme.Palette.surfaceHover : "transparent")
                                border.width: parent.activeFocus ? 2 : 0
                                border.color: Theme.Palette.focus
                            }
                            onClicked: root.selectedCategory = modelData.id
                        }
                    }
                    Item { Layout.fillHeight: true }
                }
            }

            ScrollView {
                id: settingsScroll
                objectName: "settingsContentScrollView"
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                ScrollBar.vertical.policy: ScrollBar.AsNeeded
                background: Rectangle {
                    radius: 12
                    color: Theme.Palette.surface
                    border.color: Theme.Palette.borderSoft
                }

                ColumnLayout {
                    width: settingsScroll.availableWidth
                    anchors.margins: Theme.Palette.compactDensity ? 12 : 16
                    spacing: Theme.Palette.compactDensity ? 8 : 11

                    ColumnLayout {
                        visible: root.selectedCategory === "appearance"
                        Layout.fillWidth: true
                        spacing: Theme.Palette.compactDensity ? 4 : 7
                        Label {
                            text: "外观与操作"
                            color: Theme.Palette.textPrimary
                            font.pixelSize: 16
                            font.weight: Font.DemiBold
                            Layout.fillWidth: true
                        }
                        Label {
                            text: "外观调整立即作用于当前窗口；当前值、磁盘保存状态及下次启动行为分别显示如下。"
                            color: Theme.Palette.textMuted
                            font.pixelSize: 10
                            wrapMode: Text.Wrap
                            Layout.fillWidth: true
                        }

                        SettingsRow {
                            objectName: "settingsThemeRow"
                            title: "界面主题"
                            description: "浅色或深色，保存为 V2 专属界面偏好；不跟随 Windows 系统主题自动切换。"
                            statusText: "当前值：" + (Theme.Palette.themeMode === "dark" ? "深色" : "浅色")
                            statusColor: Theme.Palette.accentText
                            controlWidth: 208
                            RowLayout {
                                spacing: 5
                                ButtonGroup { id: themeGroup }
                                Button {
                                    objectName: "themeLightButton"
                                    ButtonGroup.group: themeGroup
                                    checkable: true
                                    checked: Theme.Palette.themeMode === "light"
                                    text: "浅色"
                                    onClicked: { if (root.preferenceService) root.preferenceService.setTheme("light"); else Theme.Palette.themeMode = "light" }
                                    Layout.fillWidth: true
                                    Layout.preferredHeight: Theme.Palette.compactDensity ? 28 : 32
                                    background: Rectangle {
                                        radius: 7
                                        color: parent.checked ? Theme.Palette.surfaceAccent : Theme.Palette.surfaceSoft
                                        border.color: parent.checked ? Theme.Palette.borderAccent : Theme.Palette.border
                                        border.width: 1
                                    }
                                    contentItem: Label {
                                        text: parent.text
                                        color: parent.checked ? Theme.Palette.accentText : Theme.Palette.textSecondary
                                        horizontalAlignment: Text.AlignHCenter
                                        verticalAlignment: Text.AlignVCenter
                                        font.pixelSize: 11
                                    }
                                }
                                Button {
                                    objectName: "themeDarkButton"
                                    ButtonGroup.group: themeGroup
                                    checkable: true
                                    checked: Theme.Palette.themeMode === "dark"
                                    text: "深色"
                                    onClicked: { if (root.preferenceService) root.preferenceService.setTheme("dark"); else Theme.Palette.themeMode = "dark" }
                                    Layout.fillWidth: true
                                    Layout.preferredHeight: Theme.Palette.compactDensity ? 28 : 32
                                    background: Rectangle {
                                        radius: 7
                                        color: parent.checked ? Theme.Palette.surfaceAccent : Theme.Palette.surfaceSoft
                                        border.color: parent.checked ? Theme.Palette.borderAccent : Theme.Palette.border
                                        border.width: 1
                                    }
                                    contentItem: Label {
                                        text: parent.text
                                        color: parent.checked ? Theme.Palette.accentText : Theme.Palette.textSecondary
                                        horizontalAlignment: Text.AlignHCenter
                                        verticalAlignment: Text.AlignVCenter
                                        font.pixelSize: 11
                                    }
                                }
                            }
                        }
                        SettingsRow {
                            objectName: "settingsDensityRow"
                            title: "内容密度"
                            description: "标准或紧凑控件间距，保存为 V2 专属界面偏好；不会修改系统显示缩放。"
                            statusText: "当前值：" + (Theme.Palette.densityMode === "compact" ? "紧凑" : "标准")
                            statusColor: Theme.Palette.accentText
                            controlWidth: 208
                            RowLayout {
                                spacing: 5
                                ButtonGroup { id: densityGroup }
                                Button {
                                    objectName: "densityStandardButton"
                                    ButtonGroup.group: densityGroup
                                    checkable: true
                                    checked: Theme.Palette.densityMode === "standard"
                                    text: "标准"
                                    onClicked: { if (root.preferenceService) root.preferenceService.setDensity("standard"); else Theme.Palette.densityMode = "standard" }
                                    Layout.fillWidth: true
                                    Layout.preferredHeight: Theme.Palette.compactDensity ? 28 : 32
                                    background: Rectangle {
                                        radius: 7
                                        color: parent.checked ? Theme.Palette.surfaceAccent : Theme.Palette.surfaceSoft
                                        border.color: parent.checked ? Theme.Palette.borderAccent : Theme.Palette.border
                                        border.width: 1
                                    }
                                    contentItem: Label {
                                        text: parent.text
                                        color: parent.checked ? Theme.Palette.accentText : Theme.Palette.textSecondary
                                        horizontalAlignment: Text.AlignHCenter
                                        verticalAlignment: Text.AlignVCenter
                                        font.pixelSize: 11
                                    }
                                }
                                Button {
                                    objectName: "densityCompactButton"
                                    ButtonGroup.group: densityGroup
                                    checkable: true
                                    checked: Theme.Palette.densityMode === "compact"
                                    text: "紧凑"
                                    onClicked: { if (root.preferenceService) root.preferenceService.setDensity("compact"); else Theme.Palette.densityMode = "compact" }
                                    Layout.fillWidth: true
                                    Layout.preferredHeight: Theme.Palette.compactDensity ? 28 : 32
                                    background: Rectangle {
                                        radius: 7
                                        color: parent.checked ? Theme.Palette.surfaceAccent : Theme.Palette.surfaceSoft
                                        border.color: parent.checked ? Theme.Palette.borderAccent : Theme.Palette.border
                                        border.width: 1
                                    }
                                    contentItem: Label {
                                        text: parent.text
                                        color: parent.checked ? Theme.Palette.accentText : Theme.Palette.textSecondary
                                        horizontalAlignment: Text.AlignHCenter
                                        verticalAlignment: Text.AlignVCenter
                                        font.pixelSize: 11
                                    }
                                }
                            }
                        }
                        SettingsRow {
                            title: "常用入口"
                            description: "入口显示与排序保持现状；本页没有虚设可操作开关。"
                            statusText: "尚未接入"
                            statusColor: Theme.Palette.textSubtle
                        }
                        SettingsRow {
                            title: "恢复默认界面设置"
                            description: "仅恢复主题为浅色、密度为标准；会在确认前再次说明范围。"
                            statusText: root.preferenceService ? root.preferenceService.diskStatus : "偏好服务未连接"
                            statusColor: Theme.Palette.infoText
                            controlWidth: 156
                            Button {
                                objectName: "restoreSettingsButton"
                                text: "恢复默认…"
                                Layout.fillWidth: true
                                Layout.preferredHeight: 32
                                onClicked: restoreSettingsDialog.open()
                                background: Rectangle {
                                    radius: 7
                                    color: parent.hovered ? Theme.Palette.surfaceHover : Theme.Palette.surfaceSoft
                                    border.color: Theme.Palette.border
                                    border.width: 1
                                }
                                contentItem: Label {
                                    text: parent.text
                                    color: Theme.Palette.textSecondary
                                    horizontalAlignment: Text.AlignHCenter
                                    verticalAlignment: Text.AlignVCenter
                                    font.pixelSize: 11
                                }
                            }
                        }
                        SettingsRow {
                            objectName: "settingsPreferenceSession"
                            title: "本次会话"
                            description: "当前窗口实际使用的界面偏好。"
                            statusText: root.preferenceService ? root.preferenceService.sessionStatus : "偏好服务未连接"
                            statusColor: Theme.Palette.accentText
                        }
                        SettingsRow {
                            objectName: "settingsPreferenceDiskStatus"
                            title: "磁盘保存状态"
                            description: "只保存版本、主题和内容密度，不包含业务或个人数据。"
                            statusText: root.preferenceService ? root.preferenceService.diskStatus : "偏好服务未连接"
                            statusColor: root.preferenceService && root.preferenceService.statusCode === "save_failed"
                                ? Theme.Palette.warningText : Theme.Palette.infoText
                        }
                        SettingsRow {
                            objectName: "settingsPreferenceNextLaunch"
                            title: "下次启动"
                            description: "读取失败时会安全回退，不会伪称已保存。"
                            statusText: root.preferenceService ? root.preferenceService.nextLaunchStatus : "下次启动状态未知"
                            statusColor: root.preferenceService && root.preferenceService.statusCode === "save_failed"
                                ? Theme.Palette.warningText : Theme.Palette.infoText
                        }
                        Label {
                            objectName: "settingsPreferenceFeedback"
                            visible: root.preferenceService
                                ? root.preferenceService.feedback.length > 0
                                : root.statusMessage.length > 0
                            text: root.preferenceService
                                ? root.preferenceService.feedback : root.statusMessage
                            color: root.preferenceService
                                    && ["corrupt", "unsupported_version", "invalid_fields", "too_large",
                                        "unreadable", "path_unavailable", "save_failed"].indexOf(
                                        root.preferenceService.statusCode) >= 0
                                ? Theme.Palette.warningText : Theme.Palette.successText
                            font.pixelSize: 10
                            wrapMode: Text.Wrap
                            Layout.fillWidth: true
                        }
                    }

                    ColumnLayout {
                        visible: root.selectedCategory === "workspace"
                        Layout.fillWidth: true
                        spacing: Theme.Palette.compactDensity ? 5 : 8
                        Label {
                            text: "工作空间"
                            color: Theme.Palette.textPrimary
                            font.pixelSize: 16
                            font.weight: Font.DemiBold
                            Layout.fillWidth: true
                        }
                        SettingsRow {
                            objectName: "settingsWorkspaceStatus"
                            title: "工作空间列表与保存"
                            description: shell.sessionMode === "demo"
                                ? "默认演示数据保存在内存中，不会提交到正式配置。"
                                : "本次隔离实验可能写入临时工作空间数据库；关闭应用后清理。"
                            statusText: root.workspaceStatus()
                            statusColor: workspaceCore.enabled && shell.sessionMode !== "demo"
                                ? Theme.Palette.successText : Theme.Palette.textSubtle
                        }
                        SettingsRow {
                            objectName: "settingsPlanStatus"
                            title: "启动前计划"
                            description: planPreview.enabled
                                ? "显式生成或取消会写入临时任务、计划和审计；不会启动程序。"
                                : "设置中心不会生成或取消计划，也不会请求授权。"
                            statusText: root.planStatus()
                            statusColor: planPreview.enabled && shell.sessionMode === "isolated_planlab"
                                ? Theme.Palette.successText : Theme.Palette.textSubtle
                        }
                        SettingsRow {
                            title: "工作空间任务历史"
                            description: "历史详情按原有服务只读读取，不在浏览时创建任务。"
                            statusText: workspaceHistory.enabled && shell.sessionMode === "isolated_planlab"
                                ? "仅计划实验可用 · 只读" : "尚未接入当前会话"
                            statusColor: workspaceHistory.enabled ? Theme.Palette.successText : Theme.Palette.textSubtle
                        }
                        Label {
                            text: "未保存草稿和未解决计划的切换保护仍由工作空间页面处理；本页不会绕过保护。"
                            color: Theme.Palette.warningText
                            font.pixelSize: 10
                            wrapMode: Text.Wrap
                            Layout.fillWidth: true
                        }
                    }

                    ColumnLayout {
                        visible: root.selectedCategory === "files"
                        Layout.fillWidth: true
                        spacing: Theme.Palette.compactDensity ? 5 : 8
                        Label {
                            text: "文件与记录"
                            color: Theme.Palette.textPrimary
                            font.pixelSize: 16
                            font.weight: Font.DemiBold
                            Layout.fillWidth: true
                        }
                        SettingsRow {
                            objectName: "settingsFileStatus"
                            title: "只读文件搜索"
                            description: "搜索范围和授权状态由文件工具再次核验；仅显示文件名和元数据。"
                            statusText: root.fileStatus()
                            statusColor: fileSearch.enabled && shell.sessionMode === "isolated_filelab"
                                ? Theme.Palette.successText : Theme.Palette.textSubtle
                        }
                        SettingsRow {
                            objectName: "settingsRenameStatus"
                            title: "重命名预览"
                            description: "只在明确启用的合成目录生成预览并核查取消；不确认执行。"
                            statusText: root.renameStatus()
                            statusColor: fileRenamePreview.enabled && shell.sessionMode === "isolated_filelab"
                                ? Theme.Palette.successText : Theme.Palette.textSubtle
                        }
                        SettingsRow {
                            title: "文件任务历史"
                            description: "读取搜索、预览与取消记录；查看过程不新增任务或写入记录。"
                            statusText: fileTaskHistory.enabled && shell.sessionMode === "isolated_filelab"
                                ? "临时文件实验可用 · 只读" : "尚未接入当前会话"
                            statusColor: fileTaskHistory.enabled && shell.sessionMode === "isolated_filelab"
                                ? Theme.Palette.successText : Theme.Palette.textSubtle
                        }
                    }

                    ColumnLayout {
                        visible: root.selectedCategory === "security"
                        Layout.fillWidth: true
                        spacing: Theme.Palette.compactDensity ? 5 : 8
                        Label {
                            text: "权限与安全"
                            color: Theme.Palette.textPrimary
                            font.pixelSize: 16
                            font.weight: Font.DemiBold
                            Layout.fillWidth: true
                        }
                        SettingsRow {
                            title: "操作授权"
                            description: "授权仅在原有业务操作中按目标和权限逐次核验。"
                            statusText: "本页不提供批准开关"
                            statusColor: Theme.Palette.warningText
                        }
                        SettingsRow {
                            title: "程序启动与文件修改"
                            description: "本批次没有实际启动或文件修改入口。"
                            statusText: "真实执行未开放"
                            statusColor: Theme.Palette.textSubtle
                        }
                        SettingsRow {
                            title: "历史与审计"
                            description: "只有实验模式下已接入的历史页面可以查看对应临时记录。"
                            statusText: root.historyStatus()
                            statusColor: workspaceHistory.enabled || fileTaskHistory.enabled
                                ? Theme.Palette.infoText : Theme.Palette.textSubtle
                        }
                    }

                    ColumnLayout {
                        visible: root.selectedCategory === "system"
                        Layout.fillWidth: true
                        spacing: Theme.Palette.compactDensity ? 5 : 8
                        Label {
                            text: "设备与应用"
                            color: Theme.Palette.textPrimary
                            font.pixelSize: 16
                            font.weight: Font.DemiBold
                            Layout.fillWidth: true
                        }
                        SettingsRow {
                            title: "设备监测与系统资源"
                            description: "当前候选未连接设备采样或系统监测服务。"
                            statusText: "尚未接入"
                            statusColor: Theme.Palette.textSubtle
                        }
                        SettingsRow {
                            title: "应用与权限管理"
                            description: "这里不会显示虚假的启用开关；管理流程仍需原有服务提供。"
                            statusText: "尚未接入"
                            statusColor: Theme.Palette.textSubtle
                        }
                    }

                    ColumnLayout {
                        visible: root.selectedCategory === "advanced"
                        Layout.fillWidth: true
                        spacing: Theme.Palette.compactDensity ? 5 : 8
                        Label {
                            text: "高级与恢复"
                            color: Theme.Palette.textPrimary
                            font.pixelSize: 16
                            font.weight: Font.DemiBold
                            Layout.fillWidth: true
                        }
                        SettingsRow {
                            title: "偏好保存"
                            description: "保存到 %LOCALAPPDATA%\\ZhangdengV2-Lab\\preferences.json；仅含版本号、主题和内容密度。演示、文件与计划模式共用界面偏好，业务数据仍彼此隔离。"
                            statusText: root.preferenceService ? root.preferenceService.diskStatus : "偏好服务未连接"
                            statusColor: Theme.Palette.infoText
                        }
                        SettingsRow {
                            title: "窗口与系统缩放"
                            description: "窗口可按 Windows 常规方式调整大小；V2 不会修改系统 DPI。"
                            statusText: "不会改变 Windows 显示缩放"
                            statusColor: Theme.Palette.infoText
                        }
                        SettingsRow {
                            title: "诊断与日志"
                            description: "本设置中心没有日志导出或清理入口。"
                            statusText: "尚未接入"
                            statusColor: Theme.Palette.textSubtle
                        }
                    }
                }
            }
        }
    }

    Dialog {
        id: restoreSettingsDialog
        objectName: "restoreSettingsDialog"
        anchors.centerIn: Overlay.overlay
        width: Math.min(root.width - 40, 470)
        modal: true
        title: "恢复默认界面设置？"
        padding: 18
        background: Rectangle {
            radius: 12
            color: Theme.Palette.surface
            border.color: Theme.Palette.border
            border.width: 1
        }
        contentItem: ColumnLayout {
            spacing: 12
            Label {
                objectName: "restoreSettingsScope"
                text: "确认后将主题和内容密度恢复为浅色/标准，并保存到 V2 专属偏好文件。不会删除或修改工作空间、任务、历史记录、审计、授权、文件、数据库或其他配置。若保存失败，当前窗口仍恢复默认，但下次启动无法恢复该变更。"
                color: Theme.Palette.textBody
                font.pixelSize: 11
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
            RowLayout {
                Layout.fillWidth: true
                Item { Layout.fillWidth: true }
                Button {
                    objectName: "cancelRestoreSettings"
                    text: "保留当前设置"
                    onClicked: restoreSettingsDialog.close()
                }
                Button {
                    objectName: "confirmRestoreSettings"
                    text: "确认恢复默认"
                    onClicked: {
                        if (root.preferenceService) {
                            root.preferenceService.restoreDefaults()
                        } else {
                            Theme.Palette.themeMode = "light"
                            Theme.Palette.densityMode = "standard"
                            root.statusMessage = "本次窗口已恢复默认，但偏好服务未连接，未保存到下次启动。"
                        }
                        restoreSettingsDialog.close()
                    }
                }
            }
        }
    }

    Label {
        objectName: "settingsThemeValue"
        visible: false
        text: Theme.Palette.themeMode === "dark" ? "深色" : "浅色"
    }
    Label {
        objectName: "settingsDensityValue"
        visible: false
        text: Theme.Palette.densityMode === "compact" ? "紧凑" : "标准"
    }
}
