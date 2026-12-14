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
        function onShortcutsChanged() {
            if (!root.shortcutDraftDirty)
                root.loadCurrentShortcuts()
        }
    }
    property string selectedCategory: "appearance"
    property string categorySearch: ""
    property string statusMessage: ""
    property bool safetyDetailsExpanded: false
    property bool preferenceDetailsExpanded: false
    readonly property string currentTheme: Theme.Palette.themeMode
    readonly property string currentDensity: Theme.Palette.densityMode
    readonly property int categoryCount: categoryRepeater.count
    readonly property int categoryTotalCount: categories.length
    property string shortcutOpenPaletteDraft: preferenceService ? preferenceService.openPaletteShortcut : "Ctrl+K"
    property string shortcutClosePaletteDraft: preferenceService ? preferenceService.closePaletteShortcut : "Escape"
    property string shortcutDraftMessage: "尚未检查快捷键草稿。"
    property bool shortcutDraftDirty: false
    property var categories: [
        { id: "appearance", label: "外观与操作", keywords: "主题 浅色 深色 密度 标准 紧凑 外观" },
        { id: "shortcuts", label: "快捷键编辑", keywords: "快捷键 ctrl k esc 输入 冲突" },
        { id: "workspace", label: "工作空间", keywords: "工作区 应用 目标 启动 配置" },
        { id: "files", label: "文件与记录", keywords: "目录 文件 搜索 历史 重命名 预览" },
        { id: "security", label: "权限与安全", keywords: "权限 授权 安全 撤销 确认 隐私" },
        { id: "system", label: "设备与应用", keywords: "设备 监测 采样 CPU 电池 应用" },
        { id: "advanced", label: "高级与恢复", keywords: "恢复 默认 迁移 诊断 窗口 缩放" },
        { id: "coordination", label: "协调与提醒", keywords: "协调 情境 建议 暂停 免打扰 提醒 工作流 自动化" },
        { id: "storage", label: "数据与隐私", keywords: "数据 数据目录 存储 数据库 私人资料 本地 路径" }
    ]

    function filteredCategories() {
        const query = String(categorySearch || "").trim().toLowerCase()
        if (!query)
            return categories
        return categories.filter(function(category) {
            return (category.label + " " + category.keywords).toLowerCase().indexOf(query) >= 0
        })
    }

    function applyCategorySearch(query) {
        categorySearch = String(query || "")
        const matches = filteredCategories()
        if (matches.length > 0 && !matches.some(function(category) { return category.id === selectedCategory }))
            selectedCategory = matches[0].id
    }

    function coordinationSnapshot() {
        if (typeof scenarioInsight === "undefined" || !scenarioInsight || !scenarioInsight.snapshot)
            return ({ paused: false, doNotDisturb: false })
        return scenarioInsight.snapshot
    }

    function updateCoordinationControls(paused, doNotDisturb) {
        if (typeof scenarioInsight === "undefined" || !scenarioInsight || !scenarioInsight.enabled) {
            statusMessage = "协调服务未接入；没有保存设置。"
            return
        }
        if (!scenarioInsight.setGlobalControls(Boolean(paused), Boolean(doNotDisturb)))
            statusMessage = "协调设置未确认保存；请核验当前状态。"
        else
            statusMessage = "协调控制已与当前会话同步；不会处理底层任务。"
    }

    function dataDirectoryStatus() {
        const core = typeof workspaceCore !== "undefined" ? workspaceCore : null
        if (!core || !core.dataDirectoryPath)
            return "当前会话未连接可显示的数据目录。"
        return String(core.dataDirectoryPath)
    }

    function selectCategory(categoryId) {
        for (var index = 0; index < categories.length; index++) {
            if (categories[index].id === categoryId) {
                selectedCategory = categoryId
                return true
            }
        }
        return false
    }

    function categoryLabel(categoryId) {
        for (var index = 0; index < categories.length; index++)
            if (categories[index].id === categoryId)
                return categories[index].label
        return "设置"
    }

    function loadCurrentShortcuts() {
        if (!preferenceService)
            return
        shortcutOpenPaletteDraft = String(preferenceService.openPaletteShortcut || "Ctrl+K")
        shortcutClosePaletteDraft = String(preferenceService.closePaletteShortcut || "Escape")
        shortcutDraftDirty = false
    }

    Component.onCompleted: loadCurrentShortcuts()

    function modeName() {
        return typeof shell !== "undefined" && shell ? shell.modeLabel : "当前会话状态未知"
    }

    function modeSummary() {
        return typeof shell !== "undefined" && shell ? shell.modeNotice : "当前会话状态尚未连接。"
    }

    function isProductSession() {
        return typeof shell !== "undefined" && shell && shell.sessionMode === "product"
    }

    function workspaceStatus() {
        const currentShell = typeof shell !== "undefined" ? shell : null
        const currentWorkspace = typeof workspaceCore !== "undefined" ? workspaceCore : null
        if (currentShell && currentShell.sessionMode === "demo")
            return currentWorkspace && currentWorkspace.enabled
                ? "服务已连接，但默认演示模式不开放" : "默认演示模式 · 尚未接入"
        return currentWorkspace && currentWorkspace.enabled
            ? "当前会话可用" : "工作空间服务尚未接入当前会话"
    }

    function planStatus() {
        const connected = typeof planPreview !== "undefined" && planPreview && planPreview.enabled
        if (connected)
            return "启动前计划服务已接入当前会话；具体操作仍按本会话授权流程核验"
        return "尚未接入当前会话"
    }

    function fileStatus() {
        const search = typeof fileSearch !== "undefined" ? fileSearch : null
        if (search && search.enabled)
            return search.persistentMode
                ? "持久化文件搜索已接入；目录与授权需逐项核验"
                : "合成目录只读搜索已接入；显式操作才会搜索"
        return "尚未接入当前会话"
    }

    function renameStatus() {
        const preview = typeof fileRenamePreview !== "undefined" ? fileRenamePreview : null
        if (!preview || !preview.enabled)
            return "预览服务未连接；不会修改文件。"
        if (preview.readOnlyMode === true)
            return "可查看已授权目录的只读重命名预览；实际修改文件暂未开放，目录安全核查仍未完成。"
        return "当前仅提供受限预览；不会修改文件。"
    }

    function historyStatus() {
        if (typeof fileTaskHistory !== "undefined" && fileTaskHistory && fileTaskHistory.enabled)
            return "文件任务历史已接入当前会话 · 只读"
        if (typeof workspaceHistory !== "undefined" && workspaceHistory && workspaceHistory.enabled)
            return "工作空间任务历史已接入当前会话 · 只读"
        return "尚未接入当前会话"
    }

    function favoriteStatus() {
        const currentFavorites = typeof favoritesStore !== "undefined" ? favoritesStore : null
        if (!currentFavorites)
            return "收藏服务未连接到当前会话。"
        const status = String(currentFavorites.diskStatus || "")
        return status || "收藏状态待核验；没有执行操作。"
    }

    function favoriteStatusColor() {
        const currentFavorites = typeof favoritesStore !== "undefined" ? favoritesStore : null
        if (!currentFavorites)
            return Theme.Palette.textSubtle
        const code = String(currentFavorites.statusCode || "unknown")
        if (code === "loaded")
            return Theme.Palette.infoText
        if (code === "missing")
            return Theme.Palette.textSubtle
        return Theme.Palette.warningStatus
    }

    function diagnosticsStatus() {
        const bridge = typeof deviceCore04 !== "undefined" ? deviceCore04 : null
        if (!bridge)
            return "设备页自检与健康报告服务状态待核验。"
        if (bridge.enabled !== true)
            return "设备页自检与健康报告当前未接入本会话。"
        const state = String(bridge.state || "unknown")
        if (state === "failed")
            return "最近一次设备自检或健康报告失败。"
        if (state === "blocked")
            return "设备页自检或健康报告当前被阻断，不能视为可用。"
        if (state === "unknown")
            return "设备自检状态待核验。"
        if (state === "running" || state === "cancelling")
            return "设备自检或健康报告正在处理。"
        return "设备页自检与健康报告服务已接入。"
    }

    function diagnosticsStatusColor() {
        const bridge = typeof deviceCore04 !== "undefined" ? deviceCore04 : null
        if (!bridge || bridge.enabled !== true)
            return Theme.Palette.textSubtle
        return String(bridge.state || "unknown") === "failed"
            || String(bridge.state || "unknown") === "blocked"
            || String(bridge.state || "unknown") === "unknown"
            ? Theme.Palette.warningStatus : Theme.Palette.infoText
    }

    function deviceStatus() {
        const connected = typeof deviceCore04 !== "undefined" && deviceCore04
            && deviceCore04.enabled
        if (connected)
            return "设备只读服务已接入；采样需由用户显式操作"
        return "当前会话尚未接入设备监测"
    }

    function applicationStatus() {
        const connected = typeof appCatalog !== "undefined" && appCatalog && appCatalog.enabled
        const selectedApps = typeof workspaceUserApplication !== "undefined"
            && workspaceUserApplication && workspaceUserApplication.enabled
        const sessionMode = typeof shell !== "undefined" && shell ? shell.sessionMode : ""
        if (sessionMode === "isolated_applab" && connected)
            return "当前合成应用登记实验已接入；不启动应用"
        if (sessionMode === "isolated_app_execution_lab" && connected)
            return "当前为隔离演练模式；不启动真实应用"
        if (connected)
            return "应用登记服务已接入；程序启动仍需独立操作与权限核验"
        if (sessionMode === "product" && selectedApps)
            return "本机应用登记与工作空间执行已接入；目标每次按身份、授权和确认复核"
        return "当前会话尚未接入应用登记"
    }

    function normalizedShortcut(value) {
        return String(value || "").replace(/\s+/g, "").toLowerCase()
    }

    function validShortcut(value) {
        return /^(?:(?:ctrl|alt|shift)\+)*(?:[a-z0-9]|f(?:[1-9]|1[0-2])|esc|escape|enter|space|tab|backspace|delete)$/i.test(String(value || "").replace(/\s+/g, ""))
    }

    function validateShortcutDrafts() {
        if (preferenceService && preferenceService.validateShortcuts) {
            const checked = preferenceService.validateShortcuts(
                shortcutOpenPaletteDraft, shortcutClosePaletteDraft)
            shortcutDraftMessage = String(checked.message || "快捷键校验完成。")
            return Boolean(checked.success)
        }
        const openKey = normalizedShortcut(shortcutOpenPaletteDraft)
        const closeKey = normalizedShortcut(shortcutClosePaletteDraft)
        if (!validShortcut(shortcutOpenPaletteDraft) || !validShortcut(shortcutClosePaletteDraft)) {
            shortcutDraftMessage = "格式暂不支持；本页仅接受常见按键组合草稿。"
            return false
        }
        if (openKey === closeKey) {
            shortcutDraftMessage = "存在冲突：两个操作使用了同一组快捷键。"
            return false
        }
        shortcutDraftMessage = "未发现这两项草稿之间的冲突；草稿未注册、未保存，也不会生效。"
        return true
    }

    function saveShortcutDrafts() {
        if (!validateShortcutDrafts())
            return false
        if (!preferenceService || !preferenceService.saveShortcuts) {
            shortcutDraftMessage = "当前没有安全的快捷键保存服务；草稿未应用。"
            return false
        }
        if (!preferenceService.saveShortcuts(shortcutOpenPaletteDraft, shortcutClosePaletteDraft)) {
            shortcutDraftMessage = preferenceService.shortcutStatus
            return false
        }
        loadCurrentShortcuts()
        shortcutDraftMessage = preferenceService.shortcutStatus
        return true
    }

    function cancelShortcutDrafts() {
        if (preferenceService)
            loadCurrentShortcuts()
        else {
            shortcutOpenPaletteDraft = "Ctrl+K"
            shortcutClosePaletteDraft = "Esc"
        }
        shortcutDraftDirty = false
        shortcutDraftMessage = "草稿已取消；已恢复到当前已应用快捷键。"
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
                    objectName: "settingsCurrentCategoryTitle"
                    Accessible.role: Accessible.Heading
                    text: root.categoryLabel(root.selectedCategory)
                    color: Theme.Palette.textPrimary
                    font.pixelSize: 16
                    font.weight: Font.DemiBold
                    Layout.fillWidth: true
                }
            }
        }

        Rectangle {
            Layout.fillWidth: true
            implicitHeight: noticeColumn.implicitHeight + 12
            radius: 10
            color: Theme.Palette.surfaceInfo
            border.color: Theme.Palette.borderInfo
            ColumnLayout {
                id: noticeColumn
                anchors.fill: parent
                anchors.margins: 6
                spacing: 3
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 8
                    Label {
                        text: "外观偏好仅保存在本机，不影响工作数据。"
                        color: Theme.Palette.infoText
                        font.pixelSize: Theme.Metrics.secondaryText
                        elide: Text.ElideRight
                        Layout.fillWidth: true
                    }
                    ZDButton {
                        objectName: "settingsSafetyDetailsToggle"
                        text: root.safetyDetailsExpanded ? "收起范围" : "安全范围"
                        tone: "quiet"
                        Layout.preferredHeight: 28
                        onClicked: root.safetyDetailsExpanded = !root.safetyDetailsExpanded
                    }
                }
                Label {
                    objectName: "settingsSafetyNotice"
                    visible: root.safetyDetailsExpanded
                    text: root.modeSummary() + "主题和密度保存在界面偏好设置中；如果保存失败，当前窗口仍立即生效并会明确提示下次启动无法恢复。本页不修改本地数据，也不改变 Windows 显示缩放，不会触发搜索、任务、计划、取消、授权、程序启动或文件操作。"
                    color: Theme.Palette.textMuted
                    font.pixelSize: Theme.Metrics.secondaryText
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }
            }
        }

        MasterDetailLayout {
            id: settingsLayout
            objectName: "settingsMasterDetailLayout"
            Layout.fillWidth: true
            Layout.fillHeight: true
            breakpoint: 780
            masterWidth: 232
            detailMinimumWidth: 380

            Rectangle {
                id: settingsCategoryPanel
                objectName: "settingsCategoryPanel"
                property int innerMargins: Theme.Palette.compactDensity ? 8 : 11
                implicitHeight: categoryContent.implicitHeight + innerMargins * 2
                Layout.preferredWidth: settingsLayout.sideBySide ? 220 : settingsLayout.width
                Layout.preferredHeight: settingsLayout.sideBySide ? 0 : implicitHeight
                Layout.minimumWidth: 0
                Layout.fillHeight: settingsLayout.sideBySide
                radius: 12
                color: Theme.Palette.surface
                border.color: Theme.Palette.borderSoft
                ColumnLayout {
                    id: categoryContent
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.top: parent.top
                    anchors.margins: settingsCategoryPanel.innerMargins
                    spacing: 6
                    Label {
                        text: "设置分类"
                        color: Theme.Palette.textSubtle
                        font.pixelSize: Theme.Metrics.metadataText
                        font.weight: Font.DemiBold
                        Layout.leftMargin: 7
                        Layout.bottomMargin: 2
                    }
                    ZDTextField {
                        objectName: "settingsCategorySearch"
                        Layout.fillWidth: true
                        placeholderText: "搜索设置关键词"
                        text: root.categorySearch
                        onTextChanged: if (text !== root.categorySearch) root.applyCategorySearch(text)
                        Accessible.name: "搜索九类设置"
                    }
                    Flow {
                        id: settingsCategoryChoices
                        objectName: "settingsCategoryChoices"
                        Layout.fillWidth: true
                        Layout.preferredHeight: implicitHeight
                        spacing: 4
                        Repeater {
                            id: categoryRepeater
                            model: root.filteredCategories()
                            delegate: ZDButton {
                                required property var modelData
                                objectName: modelData.id === "shortcuts" ? "settingsShortcuts"
                                    : ("settings" + modelData.id.charAt(0).toUpperCase()
                                        + modelData.id.slice(1) + "Category")
                                width: settingsLayout.sideBySide ? settingsCategoryChoices.width
                                    : (settingsCategoryChoices.width - settingsCategoryChoices.spacing * 2) / 3
                                height: Theme.Palette.compactDensity ? 34 : 38
                                text: modelData.label
                                highlighted: root.selectedCategory === modelData.id
                                leftPadding: 9
                                rightPadding: 7
                                font.pixelSize: Theme.Metrics.secondaryText
                                Accessible.name: modelData.label
                                contentItem: Label {
                                    text: parent.text
                                    color: parent.highlighted ? Theme.Palette.accentText : Theme.Palette.textSecondary
                                    font: parent.font
                                    horizontalAlignment: settingsLayout.sideBySide ? Text.AlignLeft : Text.AlignHCenter
                                    verticalAlignment: Text.AlignVCenter
                                    elide: Text.ElideRight
                                }
                                background: Rectangle {
                                    radius: 7
                                    color: parent.highlighted ? Theme.Palette.surfaceAccent
                                        : (parent.hovered ? Theme.Palette.surfaceHover : "transparent")
                                    border.width: parent.visualFocus ? 2 : (parent.highlighted ? 1 : 0)
                                    border.color: parent.visualFocus ? Theme.Palette.focus : Theme.Palette.borderAccent
                                }
                                onClicked: root.selectedCategory = modelData.id
                            }
                        }
                    }
                    Label {
                        objectName: "settingsCategorySearchEmpty"
                        visible: root.categorySearch.trim().length > 0 && categoryRepeater.count === 0
                        text: "没有匹配的设置分类。"
                        color: Theme.Palette.textMuted
                        wrapMode: Text.Wrap
                        Layout.fillWidth: true
                    }
                    Item { visible: settingsLayout.sideBySide; Layout.fillHeight: true }
                }
            }

            ScrollView {
                id: settingsScroll
                objectName: "settingsContentScrollView"
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                contentWidth: availableWidth
                ScrollBar.vertical.policy: ScrollBar.AsNeeded
                background: Rectangle {
                    radius: 12
                    color: Theme.Palette.surface
                    border.color: Theme.Palette.borderSoft
                }

                ColumnLayout {
                    width: Math.max(0, Math.min(settingsScroll.availableWidth, 720)
                                    - (Theme.Palette.compactDensity ? 24 : 32))
                    x: Math.max(0, (settingsScroll.availableWidth - width) / 2)
                    spacing: Theme.Palette.compactDensity ? 8 : 11

                    ColumnLayout {
                        visible: root.selectedCategory === "appearance"
                        Layout.fillWidth: true
                        spacing: Theme.Palette.compactDensity ? 4 : 7
                        Label {
                            text: "外观调整立即作用于当前窗口；当前值、磁盘保存状态及下次启动行为分别显示如下。"
                            color: Theme.Palette.textMuted
                            font.pixelSize: Theme.Metrics.secondaryText
                            wrapMode: Text.Wrap
                            Layout.fillWidth: true
                            Layout.topMargin: Theme.Metrics.space3
                            Layout.preferredHeight: implicitHeight + 4
                            Layout.minimumHeight: implicitHeight + 4
                        }

                        SettingsRow {
                            objectName: "settingsThemeRow"
                            title: "界面主题"
                            description: "浅色或深色，保存到界面偏好设置；不会自动跟随 Windows 系统主题。"
                            statusText: Theme.Palette.themeMode === "dark" ? "深色" : "浅色"
                            statusColor: Theme.Palette.accentText
                            controlWidth: 208
                            RowLayout {
                                spacing: 5
                                ButtonGroup { id: themeGroup }
                                ZDButton {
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
                                        border.color: parent.visualFocus ? Theme.Palette.focus
                                            : parent.checked ? Theme.Palette.primary : Theme.Palette.border
                                        border.width: parent.visualFocus ? 2 : parent.checked ? 2 : 1
                                    }
                                    contentItem: Label {
                                        text: parent.text
                                        color: parent.checked ? Theme.Palette.accentText : Theme.Palette.textSecondary
                                        horizontalAlignment: Text.AlignHCenter
                                        verticalAlignment: Text.AlignVCenter
                                        font.pixelSize: Theme.Metrics.metadataText
                                        font.weight: parent.checked ? Font.DemiBold : Font.Normal
                                    }
                                }
                                ZDButton {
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
                                        border.color: parent.visualFocus ? Theme.Palette.focus
                                            : parent.checked ? Theme.Palette.primary : Theme.Palette.border
                                        border.width: parent.visualFocus ? 2 : parent.checked ? 2 : 1
                                    }
                                    contentItem: Label {
                                        text: parent.text
                                        color: parent.checked ? Theme.Palette.accentText : Theme.Palette.textSecondary
                                        horizontalAlignment: Text.AlignHCenter
                                        verticalAlignment: Text.AlignVCenter
                                        font.pixelSize: Theme.Metrics.metadataText
                                        font.weight: parent.checked ? Font.DemiBold : Font.Normal
                                    }
                                }
                            }
                        }
                        SettingsRow {
                            objectName: "settingsDensityRow"
                            title: "内容密度"
                            description: "标准或紧凑控件间距，保存到界面偏好设置；不会修改系统显示缩放。"
                            statusText: Theme.Palette.densityMode === "compact" ? "紧凑" : "标准"
                            statusColor: Theme.Palette.accentText
                            controlWidth: 208
                            RowLayout {
                                spacing: 5
                                ButtonGroup { id: densityGroup }
                                ZDButton {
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
                                        border.color: parent.visualFocus ? Theme.Palette.focus
                                            : parent.checked ? Theme.Palette.primary : Theme.Palette.border
                                        border.width: parent.visualFocus ? 2 : parent.checked ? 2 : 1
                                    }
                                    contentItem: Label {
                                        text: parent.text
                                        color: parent.checked ? Theme.Palette.accentText : Theme.Palette.textSecondary
                                        horizontalAlignment: Text.AlignHCenter
                                        verticalAlignment: Text.AlignVCenter
                                        font.pixelSize: Theme.Metrics.metadataText
                                        font.weight: parent.checked ? Font.DemiBold : Font.Normal
                                    }
                                }
                                ZDButton {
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
                                        border.color: parent.visualFocus ? Theme.Palette.focus
                                            : parent.checked ? Theme.Palette.primary : Theme.Palette.border
                                        border.width: parent.visualFocus ? 2 : parent.checked ? 2 : 1
                                    }
                                    contentItem: Label {
                                        text: parent.text
                                        color: parent.checked ? Theme.Palette.accentText : Theme.Palette.textSecondary
                                        horizontalAlignment: Text.AlignHCenter
                                        verticalAlignment: Text.AlignVCenter
                                        font.pixelSize: Theme.Metrics.metadataText
                                        font.weight: parent.checked ? Font.DemiBold : Font.Normal
                                    }
                                }
                            }
                        }
                        SettingsRow {
                            title: "常用入口"
                            description: "在首页或收藏页管理；收藏只用于定位，不会改变权限。"
                            statusText: root.favoriteStatus()
                            statusColor: root.favoriteStatusColor()
                        }
                        SettingsRow {
                            title: "恢复默认界面设置"
                            description: "恢复主题、内容密度及掌灯应用内快捷键默认值；保存与影响范围见确认框。"
                            statusText: root.preferenceService ? root.preferenceService.diskStatus : "偏好服务未连接"
                            statusColor: Theme.Palette.infoText
                            controlWidth: 156
                            ZDButton {
                                objectName: "restoreSettingsButton"
                                tone: "primary"
                                text: "恢复默认界面设置"
                                Layout.fillWidth: true
                                Layout.preferredHeight: 32
                                onClicked: restoreSettingsDialog.open()
                                background: Rectangle {
                                    radius: 7
                                    color: parent.down ? Qt.darker(Theme.Palette.primary, 1.12)
                                        : parent.hovered ? Qt.lighter(Theme.Palette.primary, 1.08)
                                        : Theme.Palette.primary
                                    border.color: parent.visualFocus ? Theme.Palette.focus : Theme.Palette.borderAccent
                                    border.width: parent.visualFocus ? 2 : 1
                                }
                                contentItem: Label {
                                    text: parent.text
                                    color: Theme.Palette.primaryText
                                    horizontalAlignment: Text.AlignHCenter
                                    verticalAlignment: Text.AlignVCenter
                                    font.pixelSize: Theme.Metrics.metadataText
                                    font.weight: Font.DemiBold
                                }
                            }
                        }
                        SettingsRow {
                            objectName: "settingsPreferenceStorageSummary"
                            title: "本地保存状态"
                            description: "只保存界面偏好；不包含业务或个人数据。"
                            statusText: root.preferenceService
                                ? root.preferenceService.diskStatus : "偏好服务未连接"
                            statusColor: root.preferenceService && root.preferenceService.statusCode === "save_failed"
                                ? Theme.Palette.warningText : Theme.Palette.infoText
                            ZDButton {
                                objectName: "settingsPreferenceDetailsToggle"
                                text: root.preferenceDetailsExpanded ? "收起" : "会话与下次启动"
                                tone: "quiet"
                                Layout.preferredHeight: Theme.Metrics.buttonHeight(Theme.Palette.compactDensity)
                                onClicked: root.preferenceDetailsExpanded = !root.preferenceDetailsExpanded
                            }
                        }
                        ColumnLayout {
                            objectName: "settingsPreferenceDetails"
                            visible: root.preferenceDetailsExpanded
                            Layout.fillWidth: true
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
                            font.pixelSize: Theme.Metrics.metadataText
                            wrapMode: Text.Wrap
                            Layout.fillWidth: true
                        }
                    }

                    ColumnLayout {
                        visible: root.selectedCategory === "shortcuts"
                        Layout.fillWidth: true
                        spacing: Theme.Palette.compactDensity ? 5 : 8
                        StatusNotice {
                            objectName: "shortcutDraftScopeNotice"
                            warning: true
                            Layout.fillWidth: true
                            text: "这里只编辑掌灯应用内快捷键；不会注册系统热键（包括全局热键）或修改 Windows 设置。草稿不会保存或更改当前快捷键，只有显式点击“保存并应用”后才生效。"
                        }
                        SettingsRow {
                            objectName: "shortcutOpenPaletteRow"
                            title: "打开快捷命令"
                            description: "仅在掌灯窗口内打开快捷命令，不注册系统全局热键。"
                            statusText: root.preferenceService ? root.preferenceService.openPaletteShortcut : "Ctrl+K"
                            controlWidth: 210
                            ZDTextField {
                                objectName: "shortcutOpenPaletteDraft"
                                text: root.shortcutOpenPaletteDraft
                                maximumLength: 32
                                selectByMouse: true
                                onTextChanged: { root.shortcutOpenPaletteDraft = text; root.shortcutDraftDirty = true }
                                Layout.fillWidth: true
                            }
                        }
                        SettingsRow {
                            objectName: "shortcutClosePaletteRow"
                            title: "关闭快捷命令"
                            description: "仅在快捷命令面板打开时关闭面板。"
                            statusText: root.preferenceService ? root.preferenceService.closePaletteShortcut : "Escape"
                            controlWidth: 210
                            ZDTextField {
                                objectName: "shortcutClosePaletteDraft"
                                text: root.shortcutClosePaletteDraft
                                maximumLength: 32
                                selectByMouse: true
                                onTextChanged: { root.shortcutClosePaletteDraft = text; root.shortcutDraftDirty = true }
                                Layout.fillWidth: true
                            }
                        }
                        Label {
                            objectName: "shortcutDraftStatus"
                            text: root.shortcutDraftMessage
                            color: root.shortcutDraftMessage.indexOf("冲突") >= 0
                                || root.shortcutDraftMessage.indexOf("不支持") >= 0
                                ? Theme.Palette.warningText : Theme.Palette.infoText
                            wrapMode: Text.Wrap
                            Layout.fillWidth: true
                        }
                        Flow {
                            Layout.fillWidth: true
                            spacing: 8
                            ZDButton {
                                objectName: "validateShortcutDrafts"
                                text: "检查冲突"
                                onClicked: root.validateShortcutDrafts()
                            }
                            ZDButton {
                                objectName: "cancelShortcutDrafts"
                                text: "取消草稿"
                                onClicked: root.cancelShortcutDrafts()
                            }
                            ZDButton {
                                objectName: "saveShortcutDrafts"
                                text: "保存并应用"
                                enabled: Boolean(root.preferenceService && root.preferenceService.saveShortcuts)
                                highlighted: true
                                onClicked: root.saveShortcutDrafts()
                            }
                            Label {
                                objectName: "shortcutPersistenceStatus"
                                visible: Boolean(root.preferenceService)
                                text: root.preferenceService ? root.preferenceService.shortcutStatus : ""
                                color: Theme.Palette.infoText
                                wrapMode: Text.Wrap
                            }
                        }
                    }

                    ColumnLayout {
                        visible: root.selectedCategory === "workspace"
                        Layout.fillWidth: true
                        spacing: Theme.Palette.compactDensity ? 5 : 8
                        SettingsRow {
                            objectName: "settingsWorkspaceStatus"
                            title: "工作空间列表与保存"
                            description: root.isProductSession()
                                ? "工作空间保存在本地数据中；启动仍需单独预览和逐次确认。"
                                : (typeof shell !== "undefined" && shell && shell.sessionMode === "demo"
                                    ? "默认演示数据保存在内存中，不会提交到本机配置。"
                                    : "临时测试模式可能保存工作空间示例；关闭应用后清理。")
                            statusText: root.workspaceStatus()
                            statusColor: typeof workspaceCore !== "undefined" && workspaceCore && workspaceCore.enabled
                                && !(typeof shell !== "undefined" && shell && shell.sessionMode === "demo")
                                ? Theme.Palette.successText : Theme.Palette.textSubtle
                        }
                        SettingsRow {
                            objectName: "settingsPlanStatus"
                            title: "启动前计划"
                            description: typeof planPreview !== "undefined" && planPreview && planPreview.enabled
                                ? "显式生成或取消会写入临时任务、计划和审计；不会启动程序。"
                                : "设置中心不会生成或取消计划，也不会请求授权。"
                            statusText: root.planStatus()
                            statusColor: typeof planPreview !== "undefined" && planPreview && planPreview.enabled
                                ? Theme.Palette.successText : Theme.Palette.textSubtle
                        }
                        SettingsRow {
                            title: "工作空间任务历史"
                            description: "历史详情按原有服务只读读取，不在浏览时创建任务。"
                            statusText: typeof workspaceHistory !== "undefined" && workspaceHistory && workspaceHistory.enabled
                                ? "工作空间任务历史已接入当前会话 · 只读" : "尚未接入当前会话"
                            statusColor: typeof workspaceHistory !== "undefined" && workspaceHistory && workspaceHistory.enabled
                                ? Theme.Palette.successText : Theme.Palette.textSubtle
                        }
                        Label {
                            text: "未保存草稿和未解决计划的切换保护仍由工作空间页面处理；本页不会绕过保护。"
                            color: Theme.Palette.warningText
                            font.pixelSize: Theme.Metrics.secondaryText
                            wrapMode: Text.Wrap
                            Layout.fillWidth: true
                        }
                    }

                    ColumnLayout {
                        visible: root.selectedCategory === "files"
                        Layout.fillWidth: true
                        spacing: Theme.Palette.compactDensity ? 5 : 8
                        SettingsRow {
                            objectName: "settingsFileStatus"
                            title: "只读文件搜索"
                            description: "搜索范围和授权状态由文件工具再次核验；仅显示文件名和元数据。"
                            statusText: root.fileStatus()
                            statusColor: typeof fileSearch !== "undefined" && fileSearch && fileSearch.enabled
                                ? Theme.Palette.successText : Theme.Palette.textSubtle
                        }
                        SettingsRow {
                            objectName: "settingsRenameStatus"
                            title: "重命名预览"
                            description: "在已授权目录中查看重命名预览；不执行文件修改。"
                            statusText: root.renameStatus()
                            statusColor: typeof fileRenamePreview !== "undefined" && fileRenamePreview && fileRenamePreview.enabled
                                ? Theme.Palette.infoText : Theme.Palette.warningText
                        }
                        SettingsRow {
                            title: "文件任务历史"
                            description: "读取搜索、预览与取消记录；查看过程不新增任务或写入记录。"
                            statusText: typeof fileTaskHistory !== "undefined" && fileTaskHistory && fileTaskHistory.enabled
                                ? "文件任务历史已接入当前会话 · 只读" : "尚未接入当前会话"
                            statusColor: typeof fileTaskHistory !== "undefined" && fileTaskHistory && fileTaskHistory.enabled
                                ? Theme.Palette.successText : Theme.Palette.textSubtle
                        }
                    }

                    ColumnLayout {
                        visible: root.selectedCategory === "security"
                        Layout.fillWidth: true
                        spacing: Theme.Palette.compactDensity ? 5 : 8
                        SettingsRow {
                            title: "操作授权"
                            description: "授权仅在原有业务操作中按目标和权限逐次核验。"
                            statusText: "本页不提供批准开关"
                            statusColor: Theme.Palette.warningText
                        }
                        SettingsRow {
                            title: "程序启动与文件修改"
                            description: "应用启动需要身份核验、对应授权与本次确认；文件重命名继续锁定。"
                            statusText: root.isProductSession()
                                ? "按需启动需确认 · 文件写入仍锁定" : "真实执行未开放"
                            statusColor: Theme.Palette.textSubtle
                        }
                        SettingsRow {
                            title: "历史与审计"
                            description: "查看当前会话已接入的任务历史；查询为只读，不会创建任务。"
                            statusText: root.historyStatus()
                            statusColor: (typeof workspaceHistory !== "undefined" && workspaceHistory && workspaceHistory.enabled)
                                || (typeof fileTaskHistory !== "undefined" && fileTaskHistory && fileTaskHistory.enabled)
                                ? Theme.Palette.infoText : Theme.Palette.textSubtle
                        }
                    }

                    ColumnLayout {
                        visible: root.selectedCategory === "system"
                        Layout.fillWidth: true
                        spacing: Theme.Palette.compactDensity ? 5 : 8
                        SettingsRow {
                            objectName: "settingsDeviceStatus"
                            title: "设备监测与系统资源"
                            description: "状态来自当前会话中的设备服务；设置页不会启动采样或自检。"
                            statusText: root.deviceStatus()
                            statusColor: typeof deviceCore04 !== "undefined" && deviceCore04 && deviceCore04.enabled
                                ? Theme.Palette.successText : Theme.Palette.textSubtle
                        }
                        SettingsRow {
                            objectName: "settingsDeviceInterval"
                            title: "设备采样间隔"
                            description: "只调整已接入设备服务的采样间隔，不会开始或恢复监测；运行中或状态未核实时不可修改。"
                            statusText: typeof deviceMonitor !== "undefined" && deviceMonitor
                                ? deviceMonitor.intervalSeconds + " 秒 · " + deviceMonitor.intervalPreferenceStatus
                                : "设备监测服务未接入"
                            statusColor: typeof deviceMonitor !== "undefined" && deviceMonitor && deviceMonitor.enabled
                                ? Theme.Palette.infoText : Theme.Palette.textSubtle
                            SpinBox {
                                objectName: "settingsDeviceIntervalValue"
                                from: 5
                                to: 3600
                                stepSize: 5
                                editable: true
                                value: typeof deviceMonitor !== "undefined" && deviceMonitor
                                    ? deviceMonitor.intervalSeconds : 10
                                enabled: typeof deviceMonitor !== "undefined" && deviceMonitor
                                    && deviceMonitor.enabled && !deviceMonitor.monitoring
                                    && !deviceMonitor.historyCleanupUnknown
                                onValueModified: {
                                    if (!deviceMonitor.setSampleInterval(value)) {
                                        value = deviceMonitor.intervalSeconds
                                        root.statusMessage = deviceMonitor.status
                                    }
                                }
                            }
                        }
                        SettingsRow {
                            objectName: "settingsApplicationStatus"
                            title: "应用与权限管理"
                            description: "状态来自当前会话的应用登记桥接；本页不扫描、授权或启动应用。"
                            statusText: root.applicationStatus()
                            statusColor: typeof shell !== "undefined" && shell && shell.sessionMode === "isolated_applab"
                                && typeof appCatalog !== "undefined" && appCatalog && appCatalog.enabled
                                ? Theme.Palette.successText : Theme.Palette.textSubtle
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
                            description: root.isProductSession()
                                ? "界面偏好设置保存在本机；只包含主题、密度与应用内快捷键。"
                                : "当前临时会话的界面偏好仅供本次使用；不会写入正式个人资料。"
                            statusText: root.preferenceService ? root.preferenceService.diskStatus : "偏好服务未连接"
                            statusColor: Theme.Palette.infoText
                        }
                        SettingsRow {
                            title: "窗口与系统缩放"
                            description: "窗口可按 Windows 常规方式调整大小；掌灯不会修改系统显示设置。"
                            statusText: "不会改变 Windows 显示缩放"
                            statusColor: Theme.Palette.infoText
                        }
                        SettingsRow {
                            title: "诊断与日志"
                            description: "本页不提供日志导出或清理；本地自检与健康报告从设备页发起。"
                            statusText: root.diagnosticsStatus()
                            statusColor: root.diagnosticsStatusColor()
                        }
                        SettingsRow {
                            objectName: "settingsMigrationStatus"
                            title: "导入旧版本地资料"
                            description: "迁移须在首次正常启动前执行。离线迁移助手只处理经你明确选择目录中的固定数据清单，会先预览、保留数据库备份并验证新副本；不会删除或修改来源。"
                            statusText: "需用户显式选择来源并二次确认"
                            statusColor: Theme.Palette.infoText
                        }
                    }

                    ColumnLayout {
                        visible: root.selectedCategory === "coordination"
                        Layout.fillWidth: true
                        spacing: Theme.Palette.compactDensity ? 5 : 8
                        Label {
                            text: "这些选项与协调中心共用同一偏好事实；暂停或免打扰只影响提醒展示，不授权、取消或完成底层任务。"
                            color: Theme.Palette.textMuted
                            wrapMode: Text.Wrap
                            Layout.fillWidth: true
                        }
                        SettingsRow {
                            objectName: "settingsCoordinationControls"
                            title: "协调状态"
                            description: "更改后立即写入当前已接入的协调服务，并由同一服务回读。"
                            statusText: typeof scenarioInsight !== "undefined" && scenarioInsight
                                ? scenarioInsight.status : "协调服务未接入"
                            statusColor: typeof scenarioInsight !== "undefined" && scenarioInsight && scenarioInsight.enabled
                                ? Theme.Palette.infoText : Theme.Palette.textSubtle
                            ZDCheckBox {
                                objectName: "settingsPauseSuggestions"
                                text: "暂停建议更新"
                                checked: root.coordinationSnapshot().paused
                                enabled: typeof scenarioInsight !== "undefined" && scenarioInsight && scenarioInsight.enabled
                                onToggled: root.updateCoordinationControls(checked, root.coordinationSnapshot().doNotDisturb)
                            }
                            ZDCheckBox {
                                objectName: "settingsDoNotDisturb"
                                text: "免打扰"
                                checked: root.coordinationSnapshot().doNotDisturb
                                enabled: typeof scenarioInsight !== "undefined" && scenarioInsight && scenarioInsight.enabled
                                onToggled: root.updateCoordinationControls(root.coordinationSnapshot().paused, checked)
                            }
                        }
                        Label {
                            objectName: "settingsCoordinationActionStatus"
                            visible: root.statusMessage.length > 0
                            text: root.statusMessage
                            color: Theme.Palette.infoText
                            wrapMode: Text.Wrap
                            Layout.fillWidth: true
                        }
                    }

                    ColumnLayout {
                        visible: root.selectedCategory === "storage"
                        Layout.fillWidth: true
                        spacing: Theme.Palette.compactDensity ? 5 : 8
                        Label {
                            text: "数据与隐私"
                            color: Theme.Palette.textPrimary
                            font.pixelSize: 16
                            font.weight: Font.DemiBold
                            Layout.fillWidth: true
                        }
                        SettingsRow {
                            objectName: "settingsDataDirectory"
                            title: "当前业务数据目录（只读）"
                            description: "显示由当前持久会话持有的数据目录；本页不移动、迁移、清理或修改数据库。私人资料仍由独立资料库服务管理。"
                            statusText: root.dataDirectoryStatus()
                            statusColor: root.dataDirectoryStatus().indexOf("未连接") >= 0
                                ? Theme.Palette.textSubtle : Theme.Palette.infoText
                        }
                        SettingsRow {
                            title: "偏好数据"
                            description: "主题、密度与应用内快捷键保存在独立的界面偏好设置中，与本地业务数据分开。"
                            statusText: root.preferenceService ? root.preferenceService.diskStatus : "偏好服务未连接"
                            statusColor: Theme.Palette.infoText
                        }
                    }
                }
            }
        }
    }

    ZDDialog {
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
                text: "确认后将主题和内容密度恢复为浅色、标准，并将掌灯应用内快捷键恢复为 Ctrl+K / Escape。只会更新界面偏好设置，不会删除或修改工作空间、任务、历史记录、审计、授权、收藏、文件或本地业务数据。若保存失败，当前显示值仍生效，但相应设置可能无法在下次启动恢复。"
                color: Theme.Palette.textBody
                font.pixelSize: Theme.Metrics.secondaryText
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
            RowLayout {
                Layout.fillWidth: true
                Item { Layout.fillWidth: true }
                ZDButton {
                    objectName: "cancelRestoreSettings"
                    text: "保留当前设置"
                    onClicked: restoreSettingsDialog.close()
                }
                ZDButton {
                    objectName: "confirmRestoreSettings"
                    text: "确认恢复默认"
                    onClicked: {
                        if (root.preferenceService) {
                            root.preferenceService.restoreDefaults()
                            root.shortcutDraftMessage = root.preferenceService.shortcutStatus
                            root.loadCurrentShortcuts()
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
