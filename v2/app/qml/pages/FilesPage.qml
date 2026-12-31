import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Dialogs
import "../components"
import "../theme" as Theme
import "../components/LocalTime.js" as LocalTime
import "../components/ProductText.js" as ProductText

Item {
    Accessible.role: Accessible.Grouping
    Accessible.name: "文件"
    id: root
    objectName: "filesPage"
    property string minimumSizeInputText: ""
    property string maximumSizeInputText: ""
    property string organizationPendingGrantToken: ""
    property string organizationPendingGrantRole: ""
    property string organizationPendingRevokeId: ""
    property string organizationPendingRecoveryPlanId: ""
    property string organizationPendingRecoveryReceipt: ""
    property bool organizationPendingRecoveryCanAccept: false
    property var limitedReview: ({})
    property string limitedReviewMessage: ""
    property bool organizationPendingSkillValue: false
    property string organizationActivationToken: ""
    property bool showOrganizationReadOnlyDetails: false
    property var organizationBridge: typeof fileOrganization !== "undefined"
        ? fileOrganization : disconnectedFileOrganization

    QtObject {
        id: disconnectedFileOrganization
        readonly property bool serviceAvailable: false
        readonly property bool connected: false
        readonly property bool executionEnabled: false
        readonly property bool executionActivationAvailable: false
        readonly property bool planningAuthorizationEnabled: false
        readonly property bool profileRecoveryBlocked: true
        readonly property bool busy: false
        readonly property bool canRequestDirectoryGrant: false
        readonly property string statusText: "文件整理服务未接入当前会话；未操作文件。"
        readonly property string selectedDirectoryLabel: "未接入"
        readonly property string currentPlanId: ""
        readonly property string currentPlanState: ""
        readonly property string currentPlanStateText: "尚未生成文件整理规划。"
        readonly property var sourceGrants: []
        readonly property var destinationGrants: []
        readonly property var currentPlanItems: []
        readonly property var recoveryObservations: []
        function refreshCurrentPlan() { return ({"ok": false}) }
        function refreshRecovery() { return [] }
        function requestDirectoryGrantConfirmation() { return ({"ok": false}) }
        function prepareOrganizationPlan() { return ({"ok": false}) }
        function setPlanningAuthorization() { return ({"ok": false}) }
        function requestExecutionActivation() { return ({"ok": false}) }
        function confirmExecutionActivation() { return ({"ok": false}) }
        function cancelExecutionActivation() {}
        function disableExecution() { return false }
        function executeCurrentPlan(confirmed) { return ({"ok": false}) }
        function executePlan(planId, confirmed) { return ({"ok": false}) }
        function cancelFinalConfirmation(planId) { return false }
        function confirmDirectoryGrant() { return ({"ok": false}) }
        function cancelDirectoryGrantConfirmation() { return false }
        function revokeDirectoryGrant() { return ({"ok": false}) }
        function reviewCurrentPlan() { return ({"ok": false}) }
        function checkFinalConfirmationGate() { return ({"ok": false}) }
        function cancelCurrentPlan() { return ({"ok": false}) }
        function recordRecoveryReview() { return ({"ok": false}) }
        function inspectRecoveryWithConsent() { return ({"ok": false}) }
        function confirmLimitedRecovery() { return ({"ok": false}) }
        function cancelLimitedRecovery() { return false }
    }

    Component.onCompleted: {
        minimumSizeInputText = sizeFilterKilobytes(fileSearch.minimumSizeFilter)
        maximumSizeInputText = sizeFilterKilobytes(fileSearch.maximumSizeFilter)
        if (root.organizationBridge) {
            root.organizationBridge.refreshCurrentPlan()
            root.organizationBridge.refreshRecovery()
        }
    }

    function requestOrganizationGrant(role) {
        const recursive = fileSearch.selectedScope === "包含子目录"
        const result = root.organizationBridge.requestDirectoryGrantConfirmation(role, recursive)
        if (result && result.ok) {
            organizationPendingGrantToken = String(result.token || "")
            organizationPendingGrantRole = String(result.roleLabel || "目录")
            organizationGrantDialog.open()
        }
    }

    function requestOrganizationPlan() {
        return root.organizationBridge.prepareOrganizationPlan(
            String(sourceGrantSelector.currentValue || ""),
            String(destinationGrantSelector.currentValue || ""))
    }

    function openRecoveryReview(planId) {
        organizationPendingRecoveryPlanId = String(planId || "")
        limitedReview = ({})
        limitedReviewMessage = ""
        recoveryConsentDialog.open()
    }

    function inspectLimitedRecovery() {
        const r = organizationBridge.inspectRecoveryWithConsent(organizationPendingRecoveryPlanId, true)
        if (!r || !r.ok || !r.review_token) {
            limitedReviewMessage = r && r.status ? String(r.status) : "无法安全核查；保持阻断。"
            return
        }
        limitedReview = r
        recoveryAcknowledgement.checked = false
        recoveryPhrase.text = ""
        limitedDecision.currentIndex = 0
        recoveryFactsDialog.open()
    }

    function recoveryOutcomeText(item) {
        if (!item) return "无法核实当前状态"
        const labels = {
            observed_no_effect: "来源仍在，未发现目标文件",
            observed_target_only: "仅发现身份匹配的同卷目标",
            observed_temp_only: "发现临时文件，需人工核对",
            temp_cleanup_confirmed: "审计确认本次临时对象已清理",
            observed_source_and_target: "来源和目标身份匹配，历史复制校验记录一致",
            identity_changed: "文件或目录身份发生变化",
            access_denied: "无法取得核查许可",
            unreadable: "无法读取目录状态",
            ambiguous: "软件无法确认该文件当前状态"
        }
        return labels[item.outcome] || "软件无法确认该文件当前状态"
    }

    function historicalRecoveryText(role) {
        const status = (limitedReview.historical_grant_status || {})[role]
        const labels = {
            snapshot_current: "历史授权版本仍匹配",
            revoked_or_disabled: "原授权已撤销或停用",
            revision_changed: "原授权版本已变化",
            unverifiable: "原授权无法核实"
        }
        return labels[status] || "原授权无法核实"
    }

    function submitLimitedRecovery() {
        const r = organizationBridge.confirmLimitedRecovery(organizationPendingRecoveryPlanId,
            String(limitedReview.review_token || ""), String(limitedDecision.currentValue || "maintain_block"),
            true, recoveryAcknowledgement.checked, recoveryPhrase.text)
        limitedReviewMessage = r && r.ok ? "人工核对决定已记录。" : "复核条件不满足；保持阻断，请重新核查。"
        limitedReview = ({})
        recoveryFactsDialog.close()
    }

    function sizeFilterKilobytes(value) {
        if (value === undefined || value === null)
            return ""
        const raw = String(value).trim()
        if (raw.length === 0)
            return ""
        const bytes = Number(value)
        if (!isFinite(bytes) || bytes < 0)
            return raw
        let text = (bytes / 1000).toFixed(3)
        text = text.replace(/0+$/, "").replace(/\.$/, "")
        return text.length ? text : "0"
    }

    function sizeFilterBytes(value) {
        const raw = String(value || "").trim()
        if (raw.length === 0)
            return ""
        if (!/^\d+(?:\.\d{1,3})?$/.test(raw))
            return raw
        const kilobytes = Number(raw)
        const bytes = Math.round(kilobytes * 1000)
        return isFinite(bytes) && bytes <= Number.MAX_SAFE_INTEGER
            ? String(bytes) : raw
    }

    function syncMetadataFilters() {
        fileSearch.updateMetadataFilters(sizeFilterBytes(minimumSizeInput.text), sizeFilterBytes(maximumSizeInput.text),
            modifiedAfterInput.value, modifiedBeforeInput.value)
    }

    function formatFileSize(value) {
        const size = Math.max(0, Number(value) || 0)
        if (size === 0)
            return "0 KB"
        if (size < 1000)
            return "不足 1 KB"
        if (size < 1000000)
            return "约 " + (size / 1000).toFixed(size < 10000 ? 1 : 0) + " KB"
        return "约 " + (size / 1000000).toFixed(size < 10000000 ? 1 : 0) + " MB"
    }

    function searchFiles() {
        if (!modifiedAfterInput.inputValid || !modifiedBeforeInput.inputValid)
            return false
        return fileSearch.search()
    }

    ScrollView {
        id: scroll
        objectName: "fileSearchScrollView"
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.bottom: fileSearchActionBar.top
        clip: true
        contentWidth: availableWidth
        ScrollBar.vertical: ZDScrollBar {
            objectName: "fileSearchVerticalScrollBar"
            policy: ScrollBar.AsNeeded
        }

        GridLayout {
            id: pageColumn
            objectName: "fileSearchPageColumn"
            x: 24
            width: Math.max(0, scroll.availableWidth - 48)
            columns: scroll.availableWidth >= 1000 ? 2 : 1
            rowSpacing: 14
            columnSpacing: 16

            RowLayout {
                Layout.fillWidth: true
                Layout.columnSpan: scroll.availableWidth >= 1000 ? 2 : 1
                Layout.topMargin: 20
                spacing: 12
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 4
                    Label {
                        text: "本地文件搜索"
                        color: Theme.Palette.textPrimary
                        font.pixelSize: 23
                        font.weight: Font.Bold
                    }
                    Label {
                        text: fileSearch.persistentMode
                            ? "只在你选择并授权的本机目录中读取文件名和基本信息；搜索与打开所在文件夹使用独立授权。"
                            : fileSearch.enabled
                            ? "仅读取本次合成目录中的文件名与基本信息；重命名预览权限与搜索授权分开核对。"
                            : "此模式尚未接入搜索；不会扫描任何目录。"
                        color: Theme.Palette.textMuted
                        font.pixelSize: 11
                        wrapMode: Text.Wrap
                        Layout.fillWidth: true
                    }
                }
                Rectangle {
                    radius: 9
                    color: Theme.Palette.surfaceAccentSoft
                    border.color: Theme.Palette.borderAccent
                    border.width: 1
                    implicitWidth: modeLabel.implicitWidth + 18
                    implicitHeight: modeLabel.implicitHeight + 12
                    Label {
                        id: modeLabel
                        anchors.centerIn: parent
                        text: fileSearch.persistentMode ? "本机目录 · 明确授权"
                            : fileSearch.enabled ? "临时测试模式" : "演示模式"
                        color: Theme.Palette.textSecondary
                        font.pixelSize: Theme.Metrics.metadataText
                        font.weight: Font.DemiBold
                    }
                }
            }

            StatusNotice {
                Layout.fillWidth: true
                Layout.columnSpan: scroll.availableWidth >= 1000 ? 2 : 1
                text: fileSearch.persistentMode
                    ? "搜索已授权目录的文件名和基本信息，不读取正文。定位需单独授权，搜索记录保存在本机。"
                    : fileSearch.enabled
                    ? "搜索只读取文件名和基本信息。只有标明可预览的示例目录，才能生成名称预览；预览和取消会写入本次临时数据。不会确认执行、读取正文或修改文件。"
                    : fileSearch.status
            }

            SectionCard {
                objectName: "fileSearchControls"
                Layout.fillWidth: true
                Layout.columnSpan: scroll.availableWidth >= 1000 ? 2 : 1
                Layout.bottomMargin: 24
                contentSpacing: Theme.Palette.compactDensity ? 6 : 8
                title: "选择搜索范围"
                subtitle: fileSearch.persistentMode
                    ? "登记只记录所选目录；搜索及打开所在文件夹分别授权，并在操作时重新核验。"
                    : fileSearch.enabled
                    ? "授权状态会在搜索前及扫描时再次核对。"
                    : "只有明确启用临时测试模式后才会创建示例目录。"

                Label {
                    text: fileSearch.persistentMode ? "已登记的本机目录" : "合成目录"
                    color: Theme.Palette.textBody; font.pixelSize: 11
                }
                RowLayout {
                    Layout.fillWidth: true
                    ZDButton {
                        objectName: "fileDirectoryRegisterButton"
                        visible: fileSearch.persistentMode
                        enabled: fileSearch.canManageSelectedDirectory
                        text: "添加本机目录"
                        onClicked: directoryPicker.open()
                    }
                    ZDComboBox {
                        accessibleLabel: "搜索目录"
                        id: directorySelector
                        objectName: "fileSearchDirectorySelector"
                        emptyStateText: fileSearch.enabled
                            ? (fileSearch.persistentMode ? "选择已登记目录" : "选择合成目录")
                            : "当前模式未连接目录服务"
                        Layout.fillWidth: true
                        enabled: fileSearch.enabled && !fileSearch.busy
                        model: fileSearch.directories
                        textRole: "label"
                        currentIndex: Math.max(0, fileSearch.selectedDirectoryIndex - 1)
                        delegate: ItemDelegate {
                            required property var modelData
                            required property int index
                            width: directorySelector.width
                            text: modelData.label + " · " + modelData.scope_label
                                + " · " + modelData.authorization_status
                                + (modelData.registered
                                    ? (modelData.search_authorized ? " · 搜索已授权" : " · 搜索未授权")
                                    : (modelData.rename_preview_enabled ? " · 可生成重命名预览" : " · 仅搜索"))
                            highlighted: directorySelector.highlightedIndex === index
                        }
                        onActivated: function(index) {
                            if (fileSearch.directories.length > index)
                                fileSearch.selectDirectory(fileSearch.directories[index].selection_index)
                        }
                    }
                    ZDButton {
                        objectName: "fileSearchRefreshButton"
                        text: "刷新目录状态"
                        enabled: fileSearch.enabled && !fileSearch.busy
                        onClicked: fileSearch.refreshDirectories()
                    }
                }

                Label {
                    objectName: "fileSearchScopeNotice"
                    text: fileSearch.enabled
                        ? "范围：" + fileSearch.selectedAuthorizationStatus
                            + (fileSearch.selectedScope.length > 0 ? " · " + fileSearch.selectedScope : "")
                        : "默认模式没有连接文件目录服务。"
                    color: fileSearch.canSearch ? Theme.Palette.successText
                        : fileSearch.enabled ? Theme.Palette.warningText : Theme.Palette.textSubtle
                    font.pixelSize: Theme.Metrics.metadataText
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }

                RowLayout {
                    objectName: "fileDirectoryPermissionActions"
                    visible: fileSearch.persistentMode
                    Layout.fillWidth: true
                    ZDButton {
                        objectName: "fileSearchPermissionButton"
                        text: fileSearch.selectedSearchAuthorized ? "搜索权限已授予" : "单独授予搜索权限"
                        enabled: fileSearch.canManageSelectedDirectory && fileSearch.selectedRegistered
                            && !fileSearch.selectedSearchAuthorized
                        onClicked: {
                            fileSearch.requestPermissionConfirmation("filesystem.search")
                            if (fileSearch.pendingAuthorization.token) directoryPermissionDialog.open()
                        }
                    }
                    ZDButton {
                        objectName: "fileOpenDirectoryPermissionButton"
                        text: fileSearch.selectedOpenDirectoryAuthorized ? "定位权限已授予" : "单独授权打开所在文件夹"
                        enabled: fileSearch.canManageSelectedDirectory && fileSearch.selectedSearchAuthorized
                            && !fileSearch.selectedOpenDirectoryAuthorized
                        onClicked: {
                            fileSearch.requestPermissionConfirmation("filesystem.open_directory")
                            if (fileSearch.pendingAuthorization.token) directoryPermissionDialog.open()
                        }
                    }
                    ZDCheckBox {
                        objectName: "fileDirectoryActiveCheckBox"
                        visible: fileSearch.selectedRegistered
                        enabled: fileSearch.canManageSelectedDirectory
                        text: "目录登记启用"
                        checked: fileSearch.selectedActive
                        onToggled: fileSearch.setDirectoryActive(fileSearch.selectedDirectoryIndex, checked)
                    }
                }

                RowLayout {
                    visible: fileSearch.persistentMode
                    Layout.fillWidth: true
                    ZDButton {
                        objectName: "fileSearchPermissionRevokeButton"
                        text: "撤销搜索权限"
                        enabled: fileSearch.canManageSelectedDirectory && fileSearch.selectedSearchAuthorized
                        onClicked: fileSearch.revokePermission("filesystem.search")
                    }
                    ZDButton {
                        objectName: "fileOpenDirectoryPermissionRevokeButton"
                        text: "撤销定位权限"
                        enabled: fileSearch.canManageSelectedDirectory && fileSearch.selectedOpenDirectoryAuthorized
                        onClicked: fileSearch.revokePermission("filesystem.open_directory")
                    }
                    ZDButton {
                        objectName: "fileDirectoryUnknownVerifyButton"
                        visible: fileSearch.hasUnresolvedDirectoryOperation
                        text: "刷新核对登记与授权"
                        enabled: !fileSearch.busy
                        onClicked: fileSearch.verifyDirectoryOperation()
                    }
                }

                GridLayout {
                    id: fileSearchFilterGrid
                    Layout.fillWidth: true
                    columns: width >= 620 ? 2 : 1
                    columnSpacing: 12
                    rowSpacing: 8
                    Label { text: "文件名关键词（可留空）"; color: Theme.Palette.textBody; font.pixelSize: Theme.Metrics.metadataText }
                    Label { text: "扩展名（可选，逗号分隔）"; color: Theme.Palette.textBody; font.pixelSize: Theme.Metrics.metadataText }
                    ZDTextField {
                        id: keywordInput
                        objectName: "fileSearchKeywordInput"
                        Layout.fillWidth: true
                        enabled: fileSearch.enabled && !fileSearch.busy
                        text: fileSearch.keyword
                        placeholderText: "例如：报告"
                        selectByMouse: true
                        onTextEdited: fileSearch.updateKeyword(text)
                        Keys.onReturnPressed: root.searchFiles()
                        Keys.onEnterPressed: root.searchFiles()
                    }
                    ZDTextField {
                        id: extensionInput
                        objectName: "fileSearchExtensionInput"
                        Layout.fillWidth: true
                        enabled: fileSearch.enabled && !fileSearch.busy
                        text: fileSearch.extensionFilter
                        placeholderText: "例如：.txt,.md"
                        selectByMouse: true
                        onTextEdited: fileSearch.updateExtensionFilter(text)
                        Keys.onReturnPressed: root.searchFiles()
                        Keys.onEnterPressed: root.searchFiles()
                    }
                    Rectangle {
                        objectName: "fileSearchOptionalFilterDivider"
                        Layout.fillWidth: true
                        Layout.columnSpan: fileSearchFilterGrid.columns
                        Layout.topMargin: Theme.Metrics.space2
                        height: 1
                        color: Theme.Palette.borderSubtle
                    }
                    Label {
                        text: "可选筛选 · 文件大小与修改时间"
                        color: Theme.Palette.textMuted
                        font.pixelSize: Theme.Metrics.secondaryText
                        font.weight: Font.DemiBold
                        Layout.columnSpan: fileSearchFilterGrid.columns
                        Layout.topMargin: Theme.Metrics.space1
                    }
                    Label { text: "最小大小（KB）"; color: Theme.Palette.textBody; font.pixelSize: Theme.Metrics.metadataText }
                    Label { text: "最大大小（KB）"; color: Theme.Palette.textBody; font.pixelSize: Theme.Metrics.metadataText }
                    ZDTextField {
                        id: minimumSizeInput
                        objectName: "fileSearchMinimumSizeInput"
                        Layout.fillWidth: true
                        enabled: fileSearch.enabled && !fileSearch.busy
                        text: root.minimumSizeInputText
                        placeholderText: "例如：1.5"
                        selectByMouse: true
                        inputMethodHints: Qt.ImhFormattedNumbersOnly
                        onTextEdited: { root.minimumSizeInputText = text; root.syncMetadataFilters() }
                        Keys.onReturnPressed: root.searchFiles()
                        Keys.onEnterPressed: root.searchFiles()
                    }
                    ZDTextField {
                        id: maximumSizeInput
                        objectName: "fileSearchMaximumSizeInput"
                        Layout.fillWidth: true
                        enabled: fileSearch.enabled && !fileSearch.busy
                        text: root.maximumSizeInputText
                        placeholderText: "例如：1024"
                        selectByMouse: true
                        inputMethodHints: Qt.ImhFormattedNumbersOnly
                        onTextEdited: { root.maximumSizeInputText = text; root.syncMetadataFilters() }
                        Keys.onReturnPressed: root.searchFiles()
                        Keys.onEnterPressed: root.searchFiles()
                    }
                    Label { text: "修改时间起点（本机时间）"; color: Theme.Palette.textBody; font.pixelSize: Theme.Metrics.metadataText }
                    Label { text: "修改时间终点（本机时间）"; color: Theme.Palette.textBody; font.pixelSize: Theme.Metrics.metadataText }
                    ZDDateTimeFilterField {
                        id: modifiedAfterInput
                        objectName: "fileSearchModifiedAfterControl"
                        inputObjectName: "fileSearchModifiedAfterInput"
                        Layout.fillWidth: true
                        enabled: fileSearch.enabled && !fileSearch.busy
                        value: fileSearch.modifiedAfterFilter
                        initialTime: "00:00:00"
                        onValueAccepted: function(value) {
                            fileSearch.updateMetadataFilters(root.sizeFilterBytes(minimumSizeInput.text), root.sizeFilterBytes(maximumSizeInput.text),
                                value, modifiedBeforeInput.value)
                        }
                    }
                    ZDDateTimeFilterField {
                        id: modifiedBeforeInput
                        objectName: "fileSearchModifiedBeforeControl"
                        inputObjectName: "fileSearchModifiedBeforeInput"
                        Layout.fillWidth: true
                        enabled: fileSearch.enabled && !fileSearch.busy
                        value: fileSearch.modifiedBeforeFilter
                        initialTime: "23:59:59"
                        onValueAccepted: function(value) {
                            fileSearch.updateMetadataFilters(root.sizeFilterBytes(minimumSizeInput.text), root.sizeFilterBytes(maximumSizeInput.text),
                                modifiedAfterInput.value, value)
                        }
                    }
                }

                Label {
                    objectName: "fileSearchPageLabel"
                    Layout.fillWidth: true
                    text: fileSearch.enabled && fileSearch.totalMatches > 0
                        ? "第 " + fileSearch.page + " 页 · 每页最多 " + fileSearch.pageSize + " 项"
                        : ""
                    color: Theme.Palette.textSubtle
                    font.pixelSize: 10
                }

                Label {
                    objectName: "fileSearchStatus"
                    text: ProductText.statusMessage(fileSearch.status)
                    color: fileSearch.lifecycle === "failed" || fileSearch.lifecycle === "permission_denied"
                        ? Theme.Palette.warningText : Theme.Palette.textMuted
                    font.pixelSize: 11
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }

                Label {
                    objectName: "fileSearchMetrics"
                    visible: fileSearch.totalMatches > 0 || fileSearch.scannedEntries > 0
                        || fileSearch.skippedLinks > 0 || fileSearch.errorCount > 0 || fileSearch.truncated
                    text: "匹配 " + fileSearch.totalMatches
                        + " · 扫描 " + fileSearch.scannedEntries
                        + " · 跳过链接 " + fileSearch.skippedLinks
                        + " · 受限项 " + fileSearch.errorCount
                        + (fileSearch.truncated ? " · 已达到扫描上限" : "")
                    color: Theme.Palette.dataSecondary
                    font.pixelSize: 10
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }

                Label {
                    visible: fileSearch.truncated
                    text: "已达到本次安全扫描上限；上方结果不代表尚未检查范围内的情况。"
                    color: Theme.Palette.warningText
                    font.pixelSize: 10
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }
            }

            SectionCard {
                objectName: "fileSearchResultsCard"
                Layout.fillWidth: true
                Layout.columnSpan: scroll.availableWidth >= 1000 ? 2 : 1
                visible: fileSearch.enabled && (fileSearch.results.length > 0
                    || fileSearch.lifecycle === "completed")
                Layout.bottomMargin: 24
                Layout.preferredHeight: fileSearch.results.length > 0 ? 450 : 190
                title: "搜索结果"
                subtitle: fileSearch.persistentMode
                    ? "只显示文件名和基本信息；所在文件夹仅在另行授权后由你主动打开。"
                    : "只显示文件名和基本信息；不会打开或修改文件。"

                Label {
                    objectName: "fileSearchNoResults"
                    visible: fileSearch.results.length === 0
                    text: fileSearch.errorCount > 0 || fileSearch.truncated
                        ? "扫描受限；目前没有显示匹配项，不能确认未检查范围的结果。"
                        : "当前授权范围内没有匹配项；这不代表其它目录没有匹配。"
                    color: Theme.Palette.textSubtle
                    font.pixelSize: 11
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }

                ListView {
                    id: resultsView
                    objectName: "fileSearchResults"
                    Layout.fillWidth: true
                    Layout.preferredHeight: 300
                    height: 300
                    model: fileSearch.results
                    interactive: true
                    clip: true
                    spacing: 6
                    ScrollBar.vertical: ZDScrollBar { policy: ScrollBar.AsNeeded }
                    delegate: Rectangle {
                        required property var modelData
                        required property int index
                        width: resultsView.width
                        implicitHeight: Math.max(58, resultColumn.implicitHeight + 18)
                        radius: 9
                        color: Theme.Palette.surfaceSoft
                        border.color: Theme.Palette.borderSubtle
                        RowLayout {
                            anchors.fill: parent
                            anchors.margins: 9
                            spacing: 10
                            ColumnLayout {
                                id: resultColumn
                                Layout.fillWidth: true
                                spacing: 3
                                Label {
                                    text: modelData.name
                                    color: Theme.Palette.textPrimary
                                    font.pixelSize: 11
                                    font.weight: Font.DemiBold
                                    wrapMode: Text.Wrap
                                    Layout.fillWidth: true
                                }
                                Label {
                                    text: modelData.relative_path + " · " + modelData.extension
                                    color: Theme.Palette.dataSecondary
                                    font.pixelSize: 10
                                    wrapMode: Text.Wrap
                                    Layout.fillWidth: true
                                }
                                Label {
                                    text: root.formatFileSize(modelData.size_bytes) + " · 修改时间（本机） "
                                        + LocalTime.fromIso(modelData.modified_at, true)
                                    color: Theme.Palette.textSubtle
                                    font.pixelSize: 10
                                    Layout.fillWidth: true
                                }
                                Label {
                                    visible: fileSearch.persistentMode && !!modelData.organization_key
                                    text: "整理建议：" + modelData.organization_suggestion
                                        + (modelData.organization_adopted ? " · 已加入本次草稿" : "")
                                    color: Theme.Palette.dataSecondary
                                    font.pixelSize: 10
                                    wrapMode: Text.Wrap
                                    Layout.fillWidth: true
                                }
                            }
                            ZDCheckBox {
                                objectName: "fileRenameSelection_" + index
                                visible: fileSearch.selectedRenameEnabled && modelData.selectable
                                enabled: fileRenamePreview.enabled
                                checked: modelData.selected
                                text: "选择预览"
                                onToggled: fileRenamePreview.toggleResultSelection(modelData.selection_key, checked)
                            }
                            ZDButton {
                                objectName: "fileOrganizationSuggestion_" + index
                                visible: fileSearch.persistentMode && !!modelData.organization_key
                                enabled: fileSearch.selectedSearchAuthorized && !fileSearch.busy
                                text: modelData.organization_adopted ? "移出整理草稿" : "采纳建议"
                                onClicked: fileSearch.acceptOrganizationSuggestion(
                                    modelData.organization_key, !modelData.organization_adopted)
                            }
                            ZDButton {
                                objectName: "fileOpenContainingFolder_" + index
                                visible: fileSearch.persistentMode && !!modelData.location_key
                                enabled: fileSearch.selectedLocationEnabled
                                text: "打开所在文件夹"
                                onClicked: fileSearch.openResultLocation(modelData.location_key)
                            }
                        }
                    }
                }
            }

            SectionCard {
                objectName: "fileOrganizationPlanCard"
                Layout.fillWidth: true
                Layout.columnSpan: scroll.availableWidth >= 1000 ? 2 : 1
                visible: fileSearch.persistentMode
                title: "文件整理规划"
                subtitle: "只根据当前已授权搜索结果，核对按扩展名归类的目标位置；规划只保留在本次会话。"

                Label {
                    objectName: "fileOrganizationPlanSafetyNotice"
                    text: "规划仅供预览，不会修改文件。授权或搜索结果变化时会清除，5 分钟后失效。"
                    color: Theme.Palette.warningText
                    font.pixelSize: 11
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }

                RowLayout {
                    Layout.fillWidth: true
                    ZDButton {
                        objectName: "prepareFileOrganizationPlanButton"
                        text: fileSearch.hasOrganizationPlan ? "重新核对规划" : "生成只读规划"
                        enabled: fileSearch.canPrepareOrganizationPlan
                        onClicked: fileSearch.prepareOrganizationPlan()
                    }
                    ZDButton {
                        objectName: "cancelFileOrganizationPlanButton"
                        visible: fileSearch.canCancelOrganizationPlan
                        text: "取消本次规划"
                        enabled: fileSearch.organizationPlanState !== "cancelling"
                        onClicked: fileSearch.cancelOrganizationPlan()
                    }
                    Item { Layout.fillWidth: true }
                    Label {
                        text: fileSearch.organizationPlan.length > 0
                            ? "规划项目 " + fileSearch.organizationPlan.length
                            : "仅检查当前结果中已采纳的项目"
                        color: Theme.Palette.textSubtle
                        font.pixelSize: 10
                        wrapMode: Text.Wrap
                    }
                }

                Label {
                    objectName: "fileOrganizationPlanStatus"
                    text: fileSearch.organizationPlanStatus
                    color: fileSearch.organizationPlanState === "ready"
                        ? Theme.Palette.dataSecondary : Theme.Palette.warningText
                    font.pixelSize: 11
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }

                Repeater {
                    objectName: "fileOrganizationPlanRows"
                    model: fileSearch.organizationPlan
                    delegate: Rectangle {
                        required property var modelData
                        Layout.fillWidth: true
                        implicitHeight: planRow.implicitHeight + 16
                        radius: 8
                        color: Theme.Palette.surfaceSoft
                        border.color: Theme.Palette.borderSubtle
                        RowLayout {
                            id: planRow
                            anchors.fill: parent
                            anchors.margins: 8
                            spacing: 10
                            ColumnLayout {
                                Layout.fillWidth: true
                                spacing: 3
                                Label {
                                    text: modelData.source + "  →  " + modelData.target
                                    color: Theme.Palette.textPrimary
                                    font.pixelSize: 11
                                    wrapMode: Text.Wrap
                                    Layout.fillWidth: true
                                }
                                Label {
                                    text: modelData.basis
                                    color: Theme.Palette.textMuted
                                    font.pixelSize: 10
                                    wrapMode: Text.Wrap
                                    Layout.fillWidth: true
                                }
                                Label {
                                    text: modelData.state_label + " · " + modelData.message
                                    color: modelData.state === "ready"
                                        ? Theme.Palette.dataSecondary : Theme.Palette.warningText
                                    font.pixelSize: 10
                                    wrapMode: Text.Wrap
                                    Layout.fillWidth: true
                                }
                            }
                            ZDCheckBox {
                                objectName: "fileOrganizationPlanInclude_" + modelData.item_id
                                text: "纳入规划"
                                checked: modelData.included
                                enabled: fileSearch.organizationPlanState === "ready" && modelData.editable
                                onToggled: fileSearch.setOrganizationPlanItemIncluded(
                                    modelData.item_id, checked)
                            }
                        }
                    }
                }
            }

            SectionCard {
                objectName: "fileOrganizationLockedNotice"
                Layout.fillWidth: true
                Layout.columnSpan: scroll.availableWidth >= 1000 ? 2 : 1
                visible: root.organizationBridge && root.organizationBridge.serviceAvailable
                    && !root.organizationBridge.executionActivationAvailable
                title: "文件整理"
                subtitle: "本版本暂未开放整理执行。你可以继续使用本页已开放的搜索和名称预览，文件不会被自动整理。"

                ZDButton {
                    text: root.showOrganizationReadOnlyDetails ? "收起只读规划与记录" : "查看只读规划与记录"
                    onClicked: root.showOrganizationReadOnlyDetails = !root.showOrganizationReadOnlyDetails
                }
                ZDButton {
                    visible: root.organizationBridge.profileRecoveryBlocked
                    text: "查看已有整理记录"
                    onClicked: root.organizationBridge.refreshRecovery()
                }
                Repeater {
                    model: root.organizationBridge.recoveryObservations
                    delegate: Label {
                        required property var modelData
                        Layout.fillWidth: true
                        text: modelData.planStateLabel || "已有记录需要人工核查，请保留现场。"
                        color: Theme.Palette.textBody
                        wrapMode: Text.Wrap
                    }
                }
            }

            SectionCard {
                objectName: "fileOrganizationDetails"
                Layout.fillWidth: true
                Layout.columnSpan: scroll.availableWidth >= 1000 ? 2 : 1
                visible: root.organizationBridge && root.organizationBridge.serviceAvailable
                    && (root.organizationBridge.executionActivationAvailable || root.showOrganizationReadOnlyDetails)
                title: root.organizationBridge.executionActivationAvailable ? "文件整理执行准备" : "只读规划与记录"
                subtitle: root.organizationBridge.executionActivationAvailable
                    ? "来源和目标授权分别记录。规划不会修改文件，执行需要单独启用并逐次确认。"
                    : "可以查看和准备只读规划。当前版本无法执行文件整理。"

                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 10
                    Label {
                        Layout.fillWidth: true
                        text: root.organizationBridge.statusText
                        color: root.organizationBridge.executionEnabled
                            ? Theme.Palette.warningText : Theme.Palette.infoText
                        wrapMode: Text.Wrap
                    }
                    Label {
                        Layout.fillWidth: true
                        text: "执行能力：" + (root.organizationBridge.executionEnabled ? "已开放"
                            : root.organizationBridge.executionActivationAvailable ? "关闭" : "本版本已锁定")
                            + "。生成建议或复核规划不会修改文件。跨卷执行只复制并保留来源文件。"
                        color: Theme.Palette.warningText
                        wrapMode: Text.Wrap
                    }

                    RowLayout {
                        Layout.fillWidth: true
                        ZDButton {
                            objectName: "fileOrganizationActivation"
                            visible: root.organizationBridge.executionActivationAvailable
                            text: root.organizationBridge.executionEnabled ? "关闭本次执行能力" : "启用本次执行能力"
                            enabled: root.organizationBridge.executionEnabled
                                || (root.organizationBridge.executionActivationAvailable
                                    && root.organizationBridge.planningAuthorizationEnabled
                                    && !root.organizationBridge.profileRecoveryBlocked && !root.organizationBridge.busy)
                            onClicked: {
                                if (root.organizationBridge.executionEnabled) {
                                    root.organizationBridge.disableExecution()
                                } else {
                                    var result = root.organizationBridge.requestExecutionActivation()
                                    if (result.ok) {
                                        root.organizationActivationToken = result.token
                                        organizationActivationDialog.open()
                                    }
                                }
                            }
                        }
                        Label {
                            Layout.fillWidth: true
                            text: "整理规划授权：" + (root.organizationBridge.planningAuthorizationEnabled
                                ? "已启用（不代表执行授权）" : "未启用")
                            color: Theme.Palette.textBody
                            wrapMode: Text.Wrap
                        }
                        ZDButton {
                            text: root.organizationBridge.planningAuthorizationEnabled
                                ? "停用整理规划授权" : "启用只读规划授权"
                            enabled: root.organizationBridge.serviceAvailable && !root.organizationBridge.busy
                            onClicked: {
                                root.organizationPendingSkillValue = !root.organizationBridge.planningAuthorizationEnabled
                                organizationSkillDialog.open()
                            }
                        }
                    }

                    Label {
                        Layout.fillWidth: true
                        text: "当前已登记目录：" + root.organizationBridge.selectedDirectoryLabel
                            + "；范围：" + (fileSearch.selectedScope || "未确认")
                        color: Theme.Palette.textSubtle
                        wrapMode: Text.Wrap
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        ZDButton {
                            Layout.fillWidth: true
                            text: "单独授权为整理来源"
                            enabled: root.organizationBridge.canRequestDirectoryGrant
                                && fileSearch.selectedRegistered && fileSearch.selectedSearchAuthorized
                            onClicked: root.requestOrganizationGrant("filesystem.organize_source")
                        }
                        ZDButton {
                            Layout.fillWidth: true
                            text: "单独授权为整理目标"
                            enabled: root.organizationBridge.canRequestDirectoryGrant
                                && fileSearch.selectedRegistered
                            onClicked: root.requestOrganizationGrant("filesystem.organize_dest")
                        }
                    }

                    Label {
                        Layout.fillWidth: true
                        text: "已记录的授权（撤销需要再次确认）"
                        color: Theme.Palette.textBody
                        wrapMode: Text.Wrap
                    }
                    Repeater {
                        model: root.organizationBridge.sourceGrants.concat(root.organizationBridge.destinationGrants)
                        delegate: RowLayout {
                            required property var modelData
                            Layout.fillWidth: true
                            Label {
                                Layout.fillWidth: true
                                text: (modelData.role === "filesystem.organize_source" ? "来源" : "目标")
                                    + " · " + modelData.label
                                    + (modelData.recursive ? " · 含子目录" : " · 仅当前目录")
                                    + (modelData.enabled ? " · 有效" : " · 已撤销")
                                color: modelData.enabled ? Theme.Palette.textBody : Theme.Palette.textMuted
                                wrapMode: Text.Wrap
                            }
                            ZDButton {
                                visible: modelData.enabled
                                text: "撤销"
                                onClicked: {
                                    root.organizationPendingRevokeId = String(modelData.grantId)
                                    organizationRevokeDialog.open()
                                }
                            }
                        }
                    }

                    RowLayout {
                        Layout.fillWidth: true
                        ColumnLayout {
                            Layout.fillWidth: true
                            Label { text: "来源授权"; color: Theme.Palette.textBody }
                            ComboBox {
                                id: sourceGrantSelector
                                Layout.fillWidth: true
                                model: root.organizationBridge.sourceGrants.filter(function(item) { return item.enabled })
                                textRole: "label"
                                valueRole: "grantId"
                                currentIndex: count > 0 ? 0 : -1
                                enabled: root.organizationBridge.planningAuthorizationEnabled
                            }
                        }
                        ColumnLayout {
                            Layout.fillWidth: true
                            Label { text: "目标授权"; color: Theme.Palette.textBody }
                            ComboBox {
                                id: destinationGrantSelector
                                Layout.fillWidth: true
                                model: root.organizationBridge.destinationGrants.filter(function(item) { return item.enabled })
                                textRole: "label"
                                valueRole: "grantId"
                                currentIndex: count > 0 ? 0 : -1
                                enabled: root.organizationBridge.planningAuthorizationEnabled
                            }
                        }
                    }

                    Label {
                        Layout.fillWidth: true
                        text: fileSearch.hasOrganizationPlan
                            ? "现有只读搜索规划已准备；可继续绑定独立来源和目标授权。"
                            : "请先完成上方的只读整理建议，再生成绑定授权的执行规划。"
                        color: Theme.Palette.textSubtle
                        wrapMode: Text.Wrap
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        ZDButton {
                            text: "生成文件整理规划"
                            enabled: root.organizationBridge.planningAuthorizationEnabled
                                && fileSearch.hasOrganizationPlan
                                && fileSearch.organizationPlanState === "ready"
                                && !root.organizationBridge.profileRecoveryBlocked
                                && sourceGrantSelector.currentValue
                                && destinationGrantSelector.currentValue
                            onClicked: root.requestOrganizationPlan()
                        }
                        ZDButton {
                            text: "重新读取规划"
                            visible: root.organizationBridge.currentPlanId.length > 0
                            onClicked: root.organizationBridge.refreshCurrentPlan()
                        }
                        ZDButton {
                            text: "复核此版规划"
                            enabled: root.organizationBridge.currentPlanState === "planned"
                                && !root.organizationBridge.profileRecoveryBlocked
                            onClicked: root.organizationBridge.reviewCurrentPlan()
                        }
                        ZDButton {
                            objectName: "fileOrganizationSecondConfirmation"
                            visible: root.organizationBridge.executionActivationAvailable
                            text: "进入第二次确认"
                            enabled: root.organizationBridge.currentPlanState === "reviewed"
                                && root.organizationBridge.executionEnabled
                                && !root.organizationBridge.profileRecoveryBlocked
                            onClicked: organizationFinalConfirmationDialog.open()
                        }
                        ZDButton {
                            text: "取消规划"
                            enabled: ["planned", "reviewed", "ready"].indexOf(root.organizationBridge.currentPlanState) >= 0
                            onClicked: organizationCancelDialog.open()
                        }
                    }
                    Label {
                        Layout.fillWidth: true
                        text: (root.organizationBridge.profileRecoveryBlocked
                               ? "此档案有未决整理记录或状态无法核实。请先读取并人工复核；新规划及确认已阻断。\n" : "")
                            + root.organizationBridge.currentPlanStateText + "\n" + root.organizationBridge.statusText
                        color: Theme.Palette.warningText
                        wrapMode: Text.Wrap
                    }
                    Repeater {
                        model: root.organizationBridge.currentPlanItems
                        delegate: Rectangle {
                            required property var modelData
                            Layout.fillWidth: true
                            implicitHeight: planItemColumn.implicitHeight + 16
                            radius: 8
                            color: Theme.Palette.surfaceSoft
                            border.color: Theme.Palette.borderSubtle
                            ColumnLayout {
                                id: planItemColumn
                                anchors.fill: parent
                                anchors.margins: 8
                                Label {
                                    Layout.fillWidth: true
                                    text: modelData.sourceName + " → " + modelData.targetCategory
                                        + "/" + modelData.targetName
                                    color: Theme.Palette.textPrimary
                                    wrapMode: Text.Wrap
                                }
                                Label {
                                    Layout.fillWidth: true
                                    text: modelData.operationText + " · " + modelData.stateText
                                    color: Theme.Palette.warningText
                                    wrapMode: Text.Wrap
                                }
                            }
                        }
                    }

                    RowLayout {
                        Layout.fillWidth: true
                        ZDButton {
                            text: "查看未决记录与恢复状态"
                            onClicked: root.organizationBridge.refreshRecovery()
                        }
                        Label {
                            Layout.fillWidth: true
                            text: "恢复核验只读取授权目录事实；不会自动重试、续跑、回滚、补偿或清理。"
                            color: Theme.Palette.warningText
                            wrapMode: Text.Wrap
                        }
                    }
                    Repeater {
                        model: root.organizationBridge.recoveryObservations
                        delegate: RowLayout {
                            required property var modelData
                            Layout.fillWidth: true
                            Label {
                                Layout.fillWidth: true
                                text: "待人工核验 · " + (modelData.planStateLabel || "计划状态无法核实")
                                    + " · " + (modelData.outcomeLabel || "观察结果无法识别，需人工核验")
                                    + " · " + modelData.reason
                                    + (modelData.fileContentsRead ? "（核验读取了正文并计算哈希）" : "（未读取正文）")
                                color: Theme.Palette.warningText
                                wrapMode: Text.Wrap
                            }
                            ZDButton {
                                visible: modelData.planId.length > 0
                                text: "申请只读核查"
                                onClicked: root.openRecoveryReview(modelData.planId)
                            }
                        }
                    }
                    Label {
                        Layout.fillWidth: true
                        visible: root.limitedReviewMessage.length > 0
                        text: root.limitedReviewMessage
                        wrapMode: Text.Wrap
                    }
                    Label {
                        Layout.fillWidth: true
                        visible: root.organizationBridge.executionActivationAvailable
                        text: "实际执行按钮保持禁用；当前产品没有执行票据，任何调用都会被服务端拒绝。取消规划不代表已发生操作会回滚。"
                        color: Theme.Palette.warningText
                        wrapMode: Text.Wrap
                    }
                    ZDButton {
                        objectName: "fileOrganizationExecute"
                        visible: root.organizationBridge.executionActivationAvailable
                        text: "执行文件整理（当前关闭）"
                        enabled: false
                    }
                }
            }

            SectionCard {
                objectName: "fileRenamePreviewCard"
                Layout.fillWidth: true
                Layout.columnSpan: scroll.availableWidth >= 1000 ? 2 : 1
                visible: fileSearch.renameCapabilityEnabled
                Layout.bottomMargin: 24
                title: fileRenamePreview.readOnlyMode ? "文件整理建议与名称预览" : "文件整理与重命名规则"
                subtitle: fileRenamePreview.readOnlyMode
                    ? "仅使用已授权搜索目录中的当前结果。只生成名称预览，不读取正文、不修改文件，也不会创建执行任务。"
                    : "只使用当前搜索页的合成文件结果。选择项目和修改规则不会创建任务。"

                Label {
                    text: fileRenamePreview.readOnlyMode
                        ? "预览只在本次会话保留。搜索结果、目录授权或文件状态变化后，旧预览会清除；需要重新搜索再生成。"
                        : "预览权限独立于搜索授权；每次生成前都会重新核对目录和文件身份。"
                    color: Theme.Palette.textMuted
                    font.pixelSize: 10
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }

                GridLayout {
                    objectName: "fileRenameRuleGrid"
                    Layout.fillWidth: true
                    columns: width >= 760 ? 2 : 1
                    columnSpacing: 12
                    rowSpacing: 8
                    ColumnLayout {
                        Layout.fillWidth: true
                        Label { text: "规则"; color: Theme.Palette.textBody; font.pixelSize: 11 }
                        RowLayout {
                            Layout.fillWidth: true
                            ZDComboBox {
                                accessibleLabel: "重命名规则"
                                id: renameRuleSelector
                                objectName: "fileRenameRuleSelector"
                                model: ["前缀", "后缀", "替换"]
                                currentIndex: fileRenamePreview.ruleMode === "suffix" ? 1
                                    : fileRenamePreview.ruleMode === "replace" ? 2 : 0
                                onActivated: function(index) { root.applyRenameRule() }
                            }
                            ZDTextField {
                                id: renameValueInput
                                objectName: "fileRenameRuleValue"
                                Layout.fillWidth: true
                                text: fileRenamePreview.ruleValue
                                placeholderText: renameRuleSelector.currentIndex === 2 ? "查找内容" : "规则内容"
                                maximumLength: 80
                                selectByMouse: true
                                onEditingFinished: root.applyRenameRule()
                            }
                        }
                    }
                    ColumnLayout {
                        Layout.fillWidth: true
                        visible: renameRuleSelector.currentIndex === 2
                        Label { text: "替换为"; color: Theme.Palette.textBody; font.pixelSize: 11 }
                        ZDTextField {
                            id: renameReplacementInput
                            objectName: "fileRenameReplacementValue"
                            Layout.fillWidth: true
                            text: fileRenamePreview.replacementValue
                            placeholderText: "替换为"
                            maximumLength: 80
                            selectByMouse: true
                            onEditingFinished: root.applyRenameRule()
                        }
                    }
                }

                Label {
                    objectName: "fileRenameSelectionCount"
                    text: "已选择 " + fileRenamePreview.selectedCount + " 项 · 最多 20 项"
                    color: Theme.Palette.dataSecondary
                    font.pixelSize: 10
                }

                Flow {
                    objectName: "fileRenameActionFlow"
                    Layout.fillWidth: true
                    spacing: 8
                    ZDButton {
                        objectName: "fileRenameGenerateButton"
                        text: fileRenamePreview.readOnlyMode ? "生成名称预览" : "生成重命名预览"
                        highlighted: true
                        enabled: fileRenamePreview.canGenerate
                        onClicked: fileRenamePreview.generatePreview()
                    }
                    ZDButton {
                        objectName: "fileRenameCancelButton"
                        text: fileRenamePreview.readOnlyMode ? "取消预览" : "取消并核验"
                        enabled: fileRenamePreview.canCancel
                        onClicked: fileRenamePreview.cancelPreview()
                    }
                    Label {
                        objectName: "fileRenameCancellationVerified"
                        visible: !fileRenamePreview.readOnlyMode && fileRenamePreview.lifecycle === "cancelled"
                            && fileRenamePreview.cancellationVerified
                        text: fileRenamePreview.cancellationVerified ? "最近取消已核验" : ""
                        color: Theme.Palette.successText
                        font.pixelSize: 10
                    }
                }

                Label {
                    objectName: "fileRenamePreviewSummary"
                    visible: fileRenamePreview.hasCurrentPlan
                        || fileRenamePreview.hasUnresolvedPlan
                        || ["conflict", "failed", "permission_denied", "invalid", "stale", "unavailable", "expired"]
                            .indexOf(fileRenamePreview.lifecycle) >= 0
                    text: fileRenamePreview.readOnlyMode
                        ? (fileRenamePreview.hasCurrentPlan
                            ? "名称预览：" + fileRenamePreview.items.length + " 项 · 需核查 "
                                + fileRenamePreview.conflictCount + " 项"
                            : "尚未生成名称预览。")
                        : fileRenamePreview.hasCurrentPlan
                        ? "当前临时计划版本 " + fileRenamePreview.planVersion
                            + " · " + (fileRenamePreview.conflictCountKnown
                                ? "冲突 " + fileRenamePreview.conflictCount + " 项"
                                : "冲突数量未核验")
                            + (fileRenamePreview.conflictCountKnown
                                ? " · 未纳入 " + fileRenamePreview.omittedCount + " 项" : "")
                        : fileRenamePreview.hasUnresolvedPlan
                            ? "当前计划记录未核验 · 已阻止新预览"
                            : "本次未生成计划 · 冲突数量未核验"
                    color: (fileRenamePreview.readOnlyMode
                        && fileRenamePreview.hasCurrentPlan
                        && fileRenamePreview.conflictCount > 0)
                        || fileRenamePreview.hasUnresolvedPlan
                        || ["conflict", "failed", "permission_denied", "invalid", "stale", "unavailable", "expired"]
                            .indexOf(fileRenamePreview.lifecycle) >= 0
                        ? Theme.Palette.warningText : Theme.Palette.dataSecondary
                    font.pixelSize: 10
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }

                Label {
                    objectName: "fileRenamePreviewHistory"
                    visible: !fileRenamePreview.readOnlyMode && fileRenamePreview.historicalPlanVersion > 0
                    text: "历史计划版本 " + fileRenamePreview.historicalPlanVersion + " · 取消并核验"
                        + (fileRenamePreview.historicalConflictCountKnown
                            ? " · 冲突 " + fileRenamePreview.historicalConflictCount + " 项"
                                + " · 未纳入 " + fileRenamePreview.historicalOmittedCount + " 项"
                            : " · 逐项数量未核验")
                    color: Theme.Palette.dataSecondary
                    font.pixelSize: 10
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }

                Label {
                    objectName: "fileRenamePreviewStatus"
                    text: ProductText.statusMessage(fileRenamePreview.status)
                    color: fileRenamePreview.lifecycle === "unknown"
                        || fileRenamePreview.lifecycle === "permission_denied"
                        || fileRenamePreview.lifecycle === "conflict"
                        || fileRenamePreview.lifecycle === "stale"
                        || fileRenamePreview.lifecycle === "unavailable"
                        || fileRenamePreview.lifecycle === "expired"
                        || fileRenamePreview.lifecycle === "invalid"
                        ? Theme.Palette.warningText : Theme.Palette.textMuted
                    font.pixelSize: 11
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }

                ListView {
                    objectName: "fileRenamePreviewItems"
                    visible: fileRenamePreview.hasCurrentPlan && fileRenamePreview.items.length > 0
                    Layout.fillWidth: true
                    Layout.preferredHeight: Math.min(240, contentHeight)
                    model: fileRenamePreview.items
                    clip: true
                    delegate: Rectangle {
                        required property var modelData
                        width: ListView.view.width
                        implicitHeight: previewItemColumn.implicitHeight + 14
                        color: Theme.Palette.surfaceSoft
                        radius: 7
                        ColumnLayout {
                            id: previewItemColumn
                            anchors.fill: parent
                            anchors.margins: 7
                            Label {
                                text: modelData.source_name + "  →  " + modelData.destination_name
                                color: Theme.Palette.textPrimary
                                font.pixelSize: 10
                                wrapMode: Text.Wrap
                                Layout.fillWidth: true
                            }
                            Label {
                                text: ProductText.statusMessage(modelData.precheck_status)
                                color: modelData.status_code === "ready"
                                    ? Theme.Palette.successText : Theme.Palette.warningText
                                font.pixelSize: 10
                            }
                        }
                    }
                }
            }

            SectionCard {
                objectName: "fileTaskHistoryCard"
                Layout.fillWidth: true
                Layout.columnSpan: scroll.availableWidth >= 1000 ? 2 : 1
                visible: fileTaskHistory.enabled
                Layout.bottomMargin: 24
                title: fileSearch.persistentMode ? "已登记目录的搜索历史" : "本次临时会话的文件历史"
                subtitle: "只读取搜索、预览与取消记录；历史事实不代表当前授权，也不提供文件操作。"

                RowLayout {
                    Layout.fillWidth: true
                    ZDButton {
                        objectName: "fileTaskHistoryRefreshButton"
                        text: "刷新历史"
                        enabled: fileTaskHistory.canRefresh
                        onClicked: fileTaskHistory.refresh()
                    }
                    Item { Layout.fillWidth: true }
                    Label {
                        objectName: "fileTaskHistoryLimitNotice"
                        visible: fileTaskHistory.hasMore
                        text: "仅显示最近 20 条"
                        color: Theme.Palette.dataSecondary
                        font.pixelSize: 10
                    }
                }

                Label {
                    objectName: "fileTaskHistoryStatus"
                    text: ProductText.statusMessage(fileTaskHistory.status)
                    color: Theme.Palette.textMuted
                    font.pixelSize: 10
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }

                ListView {
                    id: fileHistoryList
                    objectName: "fileTaskHistoryEntries"
                    Layout.fillWidth: true
                    Layout.preferredHeight: contentHeight > 0 ? Math.min(260, contentHeight) : 0
                    model: fileTaskHistory.entries
                    clip: true
                    spacing: 6
                    ScrollBar.vertical: ZDScrollBar { policy: ScrollBar.AsNeeded }

                    delegate: ZDButton {
                        required property var modelData
                        required property int index
                        objectName: "fileTaskHistoryEntry_" + index
                        width: fileHistoryList.width
                        implicitHeight: 68
                        activeFocusOnTab: true
                        onClicked: fileTaskHistory.selectEntry(modelData.selection_key)
                        contentItem: ColumnLayout {
                            spacing: 3
                            Label {
                                text: modelData.kind + " · " + modelData.occurred_at
                                    + " · " + modelData.task_status
                                color: Theme.Palette.textPrimary
                                font.pixelSize: 10
                                font.weight: Font.DemiBold
                                wrapMode: Text.Wrap
                                Layout.fillWidth: true
                            }
                            Label {
                                text: modelData.directory_label + " · " + modelData.verification_label
                                    + " · " + modelData.summary
                                color: modelData.verification === "verified"
                                    ? Theme.Palette.dataSecondary : Theme.Palette.warningText
                                font.pixelSize: 10
                                wrapMode: Text.Wrap
                                Layout.fillWidth: true
                            }
                        }
                    }
                }

                ColumnLayout {
                    objectName: "fileTaskHistoryDetail"
                    visible: Object.keys(fileTaskHistory.selectedDetail).length > 0
                    Layout.fillWidth: true
                    spacing: 4
                    Label {
                        objectName: "fileTaskHistoryDetailHeading"
                        text: fileTaskHistory.selectedDetail.kind + " · "
                            + fileTaskHistory.selectedDetail.task_status + " · "
                            + fileTaskHistory.selectedDetail.verification_label
                        color: Theme.Palette.textPrimary
                        font.pixelSize: 11
                        font.weight: Font.DemiBold
                        wrapMode: Text.Wrap
                        Layout.fillWidth: true
                    }
                    Label {
                        objectName: "fileTaskHistoryDetailSummary"
                        text: fileTaskHistory.selectedDetail.directory_label + " · "
                            + fileTaskHistory.selectedDetail.summary
                        color: Theme.Palette.dataSecondary
                        font.pixelSize: 10
                        wrapMode: Text.Wrap
                        Layout.fillWidth: true
                    }
                    Label {
                        objectName: "fileTaskHistoryDetailCounts"
                        text: (fileTaskHistory.selectedDetail.kind === "文件搜索"
                            ? "匹配结果 " : "预览条目 ")
                            + fileTaskHistory.selectedDetail.item_count
                            + " · 计划 " + fileTaskHistory.selectedDetail.plan_status
                            + " · 任务事件 " + fileTaskHistory.selectedDetail.event_count
                            + " · 权限记录 " + fileTaskHistory.selectedDetail.audit_count
                        color: Theme.Palette.textSubtle
                        font.pixelSize: 10
                        wrapMode: Text.Wrap
                        Layout.fillWidth: true
                    }
                    Label {
                        objectName: "fileTaskHistoryDetailNotice"
                        text: ProductText.statusMessage(String(fileTaskHistory.selectedDetail.history_notice || ""))
                        color: Theme.Palette.warningText
                        font.pixelSize: 10
                        wrapMode: Text.Wrap
                        Layout.fillWidth: true
                    }
                    ZDButton {
                        objectName: "fileTaskHistoryClearSelectionButton"
                        text: "收起详情"
                        activeFocusOnTab: true
                        onClicked: fileTaskHistory.clearSelection()
                    }
                }
            }
            Item {
                objectName: "fileSearchScrollEndInset"
                Layout.fillWidth: true
                Layout.columnSpan: scroll.availableWidth >= 1000 ? 2 : 1
                Layout.preferredHeight: Theme.Palette.compactDensity
                    ? Theme.Metrics.space2 : Theme.Metrics.space8
            }
        }
    }

    ActionBar {
        id: fileSearchActionBar
        objectName: "fileSearchActionBar"
        fixed: true
        height: fileSearchActionGrid.width >= 900 ? 56 : 102
        border.color: Theme.Palette.divider
        border.width: 1
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        GridLayout {
            id: fileSearchActionGrid
            objectName: "fileSearchActionGrid"
            Layout.fillWidth: true
            columns: width >= 900 ? 4 : 2
            columnSpacing: 8
            rowSpacing: 6
            ZDButton {
                objectName: "fileSearchButton"
                tone: "primary"
                text: fileSearch.busy ? "正在搜索…" : "搜索文件"
                highlighted: true
                enabled: fileSearch.canSearch && modifiedAfterInput.inputValid
                    && modifiedBeforeInput.inputValid
                Layout.fillWidth: true
                onClicked: root.searchFiles()
            }
            ZDButton {
                objectName: "fileSearchCancelButton"
                text: "取消"
                enabled: fileSearch.canCancel
                Layout.fillWidth: true
                onClicked: fileSearch.cancel()
            }
            ZDButton {
                objectName: "fileSearchPreviousPage"
                text: "上一页"
                enabled: fileSearch.canPreviousPage
                Layout.fillWidth: true
                onClicked: fileSearch.previousPage()
            }
            ZDButton {
                objectName: "fileSearchNextPage"
                text: "下一页"
                enabled: fileSearch.canNextPage
                Layout.fillWidth: true
                onClicked: fileSearch.nextPage()
            }
        }
    }

    ZDDialog {
        id: organizationSkillDialog
        modal: true
        title: root.organizationPendingSkillValue ? "启用只读整理规划授权" : "停用整理规划授权"
        standardButtons: Dialog.Ok | Dialog.Cancel
        contentItem: ColumnLayout {
            Label {
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                text: root.organizationPendingSkillValue
                    ? "确认后，可在来源与目标授权齐备时生成和复核规划。实际执行仍须单独启用并逐次确认。"
                    : "确认后将停用整理规划授权，并使受影响规划按安全合同失效。不会操作文件。"
            }
            Label {
                Layout.fillWidth: true
                color: Theme.Palette.warningText
                wrapMode: Text.Wrap
                text: "授权、审批或规划均不等于文件操作许可。"
            }
        }
        onAccepted: root.organizationBridge.setPlanningAuthorization(root.organizationPendingSkillValue, true)
    }

    ZDDialog {
        id: organizationGrantDialog
        modal: true
        title: "确认授予" + root.organizationPendingGrantRole + "权限"
        standardButtons: Dialog.Ok | Dialog.Cancel
        contentItem: ColumnLayout {
            Label {
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                text: "目录：" + root.organizationBridge.selectedDirectoryLabel
                    + " · 范围：" + (fileSearch.selectedScope || "当前登记范围")
            }
            Label {
                Layout.fillWidth: true
                color: Theme.Palette.warningText
                wrapMode: Text.Wrap
                text: "确认后只记录独立的整理来源或目标授权。执行能力仍关闭；不会移动、复制、创建、删除或修改文件。"
            }
        }
        onAccepted: {
            if (root.organizationPendingGrantToken.length > 0)
                root.organizationBridge.confirmDirectoryGrant(root.organizationPendingGrantToken, true)
            root.organizationPendingGrantToken = ""
        }
        onRejected: {
            if (root.organizationPendingGrantToken.length > 0)
                root.organizationBridge.cancelDirectoryGrantConfirmation(root.organizationPendingGrantToken)
            root.organizationPendingGrantToken = ""
        }
    }

    ZDDialog {
        id: organizationRevokeDialog
        modal: true
        title: "确认撤销整理目录授权"
        standardButtons: Dialog.Ok | Dialog.Cancel
        contentItem: Label {
            wrapMode: Text.Wrap
            text: "撤销所选授权后，绑定该授权的规划可能失效。不会尝试执行、回滚或清理任何文件。"
        }
        onAccepted: {
            if (root.organizationPendingRevokeId.length > 0)
                root.organizationBridge.revokeDirectoryGrant(root.organizationPendingRevokeId, true)
            root.organizationPendingRevokeId = ""
        }
        onRejected: root.organizationPendingRevokeId = ""
    }

    ZDDialog {
        id: organizationActivationDialog
        modal: true
        title: "启用本次整理执行"
        standardButtons: Dialog.Ok | Dialog.Cancel
        contentItem: Label {
            wrapMode: Text.Wrap
            text: "启用后，仍需分别授权来源和目标，并对每份规划复核及最终确认。文件可能被移至目标；跨卷仅复制并保留来源，不覆盖已有文件。"
        }
        onAccepted: {
            root.organizationBridge.confirmExecutionActivation(root.organizationActivationToken, true)
            root.organizationActivationToken = ""
        }
        onRejected: {
            root.organizationBridge.cancelExecutionActivation()
            root.organizationActivationToken = ""
        }
    }

    ZDDialog {
        id: organizationExecuteDialog
        property string planId: ""
        modal: true
        title: "确认执行这份规划"
        standardButtons: Dialog.Ok | Dialog.Cancel
        contentItem: Label {
            wrapMode: Text.Wrap
            text: "同卷文件将移至目标，跨卷文件将复制并保留来源。已有目标不会覆盖。取消不会撤销已发生的操作。"
        }
        onAccepted: {
            root.organizationBridge.executePlan(planId, true)
            planId = ""
        }
        onRejected: {
            root.organizationBridge.cancelFinalConfirmation(planId)
            planId = ""
        }
    }

    ZDDialog {
        id: organizationFinalConfirmationDialog
        modal: true
        title: "第二次确认门禁"
        standardButtons: Dialog.Ok | Dialog.Cancel
        contentItem: ColumnLayout {
            Label {
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                text: "请核对这版规划的来源、目标和操作方式。继续后将显示执行确认，文件尚未改变。"
            }
            Label {
                Layout.fillWidth: true
                color: Theme.Palette.warningText
                wrapMode: Text.Wrap
                text: "跨卷规划表示复制且保留来源文件；取消不会撤销已发生的文件操作。"
            }
        }
        onAccepted: {
            var result = root.organizationBridge.checkFinalConfirmationGate()
            if (result.ok) {
                organizationExecuteDialog.planId = root.organizationBridge.lastPlanId
                organizationExecuteDialog.open()
            }
        }
    }

    ZDDialog {
        id: organizationCancelDialog
        modal: true
        title: "取消当前规划"
        standardButtons: Dialog.Ok | Dialog.Cancel
        contentItem: Label {
            wrapMode: Text.Wrap
            text: "确认取消这份规划？规划会被标记取消；这不是文件回滚，也不会清理文件。"
        }
        onAccepted: root.organizationBridge.cancelCurrentPlan()
    }

    ZDDialog {
        id: recoveryConsentDialog
        modal: true
        title: "授权一次只读核查"
        standardButtons: Dialog.NoButton
        contentItem: ColumnLayout {
            Label {
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                text: "允许本次核查原规划关联目录的身份及文件元数据，许可最多持续120秒。不会读取正文、修改文件或恢复执行。"
            }
            RowLayout {
                ZDButton { text: "取消"; onClicked: recoveryConsentDialog.close() }
                ZDButton {
                    text: "授权并核查"
                    onClicked: { recoveryConsentDialog.close(); root.inspectLimitedRecovery() }
                }
            }
        }
    }

    ZDDialog {
        id: recoveryFactsDialog
        modal: true
        width: Math.min(540, Math.max(280, root.width - 32))
        title: "人工核对未决整理"
        standardButtons: Dialog.NoButton
        contentItem: ColumnLayout {
            ScrollView {
                Layout.fillWidth: true
                Layout.preferredHeight: Math.min(200, Math.max(70, (root.limitedReview.file_names || []).length * 34))
                contentWidth: availableWidth
                ColumnLayout {
                    width: parent.width
                    Label {
                        Layout.fillWidth: true
                        wrapMode: Text.Wrap
                        text: "原规划涉及 " + (root.limitedReview.file_names || []).length + " 个文件。"
                    }
                    Repeater {
                        model: root.limitedReview.file_names || []
                        delegate: Label {
                            required property string modelData
                            required property int index
                            Layout.fillWidth: true
                            wrapMode: Text.Wrap
                            text: modelData + " · " + root.recoveryOutcomeText(
                                (root.limitedReview.items || [])[index])
                        }
                    }
                }
            }
            Label {
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                text: (root.limitedReview.reason || "无法核实当前现场。")
                    + "\n来源：" + root.historicalRecoveryText("source")
                    + " · 目标：" + root.historicalRecoveryText("destination")
                    + "。历史授权不代表本次可以执行。"
            }
            Label {
                Layout.fillWidth: true
                color: Theme.Palette.warningText
                wrapMode: Text.Wrap
                text: "部分文件状态可能无法确认。软件不会自动重试、删除或还原。归档未决记录仅解除后续阻断，不代表旧文件已修复。"
            }
            ComboBox {
                id: limitedDecision
                Layout.fillWidth: true
                model: {
                    let choices = [{label: "保持阻断并记录核查", value: "maintain_block"}]
                    if (root.limitedReview.can_accept)
                        choices.push({label: "按已核实事实收敛", value: "accept_observed_facts"})
                    if (root.limitedReview.can_archive)
                        choices.push({label: "归档未决记录并解除阻断", value: "acknowledge_unresolved_archive"})
                    return choices
                }
                textRole: "label"
                valueRole: "value"
            }
            CheckBox {
                id: recoveryAcknowledgement
                visible: limitedDecision.currentValue === "acknowledge_unresolved_archive"
                text: "我已自行检查本地文件并知悉软件不会自动修复"
            }
            TextField {
                id: recoveryPhrase
                Layout.fillWidth: true
                visible: limitedDecision.currentValue === "acknowledge_unresolved_archive"
                placeholderText: "请输入：已人工核对归档"
            }
            RowLayout {
                ZDButton { text: "取消"; onClicked: recoveryFactsDialog.close() }
                ZDButton {
                    text: "记录决定"
                    enabled: limitedDecision.currentValue !== "acknowledge_unresolved_archive"
                        || (recoveryAcknowledgement.checked && recoveryPhrase.text === "已人工核对归档")
                    onClicked: root.submitLimitedRecovery()
                }
            }
        }
        onClosed: {
            if (root.limitedReview.review_token && root.limitedReview.recovery_grant_id) {
                const cancelled = root.organizationBridge.cancelLimitedRecovery(
                    String(root.limitedReview.review_token), String(root.limitedReview.recovery_grant_id))
                root.limitedReviewMessage = cancelled ? "已取消核查，凭据已失效。" : "凭据已停止使用；撤销记录未能确认。"
            }
            root.limitedReview = ({})
        }
    }

    FolderDialog {
        id: directoryPicker
        objectName: "fileDirectoryPicker"
        title: "选择要登记的本机目录"
        onAccepted: fileSearch.registerDirectory(selectedFolder.toLocalFile())
    }

    ZDDialog {
        id: directoryPermissionDialog
        objectName: "fileDirectoryPermissionDialog"
        modal: true
        title: fileSearch.pendingAuthorization.permission === "filesystem.search"
            ? "确认授予搜索权限" : "确认授予文件夹定位权限"
        standardButtons: Dialog.Ok | Dialog.Cancel
        contentItem: ColumnLayout {
            Label {
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                text: "目录：" + (fileSearch.pendingAuthorization.directory_label || "已登记目录")
                    + " · 范围：" + (fileSearch.pendingAuthorization.scope_label || "当前目录")
            }
            Label {
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                color: Theme.Palette.warningText
                text: fileSearch.pendingAuthorization.permission === "filesystem.search"
                    ? "确认后，仅在你每次点击搜索时读取该目录中的文件名与基本信息；不会读取正文或修改文件。"
                    : "确认后，只有在你点击结果上的“打开所在文件夹”时，才会请求 Windows 打开该文件的父文件夹。"
            }
        }
        onAccepted: {
            const token = fileSearch.pendingAuthorization.token || ""
            if (token.length > 0) fileSearch.confirmPermission(token)
        }
        onRejected: {
            const token = fileSearch.pendingAuthorization.token || ""
            if (token.length > 0) fileSearch.cancelPermissionConfirmation(token)
        }
    }

    function applyRenameRule() {
        var mode = renameRuleSelector.currentIndex === 1 ? "suffix"
            : renameRuleSelector.currentIndex === 2 ? "replace" : "prefix"
        fileRenamePreview.setRule(mode, renameValueInput.text, renameReplacementInput.text)
    }
}

