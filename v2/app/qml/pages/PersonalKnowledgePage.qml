import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../components/ProductText.js" as ProductText
import "../theme" as Theme

Item {
    Accessible.role: Accessible.Grouping
    Accessible.name: "个人资料"
    id: root
    objectName: "personalKnowledgePage"
    property string pendingSelectionToken: ""

    function formatUserBytes(value) {
        return ProductText.byteSize(value)
    }

    function syncIndexTab() {
        const active = root.visible && knowledgeTabs.currentIndex === 1
        personalKnowledge.setIndexViewActive(active)
        if (!active && indexAuthorizationDialog.visible)
            indexAuthorizationDialog.close()
        if (!active && indexSourceOpenDialog.visible)
            indexSourceOpenDialog.close()
        if (active && personalKnowledge.indexEnabled && personalKnowledge.indexSelectedAlias === "") {
            const directories = personalKnowledge.indexDirectories
            if (directories.length > 0)
                personalKnowledge.selectIndexDirectory(String(directories[0].key))
        }
    }

    function openIndexConfirmation(preview, kind) {
        if (!preview || !preview.token)
            return
        indexAuthorizationDialog.capturedPreview = JSON.parse(JSON.stringify(preview))
        indexAuthorizationDialog.capturedToken = String(preview.token)
        indexAuthorizationDialog.capturedKind = kind
        indexAuthorizationDialog.open()
    }

    function openIndexedSourcePreview(resultToken) {
        const preview = personalKnowledge.previewIndexSourceOpen(String(resultToken || ""))
        if (!preview || !preview.token)
            return
        indexSourceOpenDialog.capturedPreview = JSON.parse(JSON.stringify(preview))
        indexSourceOpenDialog.capturedToken = String(preview.token)
        indexSourceOpenDialog.open()
    }

    Component.onCompleted: Qt.callLater(syncIndexTab)
    onVisibleChanged: syncIndexTab()

    function requestSelection(token) {
        if (personalKnowledge.selectNote(token, false))
            return
        if (personalKnowledge.dirty) {
            pendingSelectionToken = token
            discardDialog.action = "select"
            discardDialog.open()
        }
    }

    function requestNewNote() {
        if (personalKnowledge.newNote(false))
            return
        if (personalKnowledge.dirty) {
            pendingSelectionToken = ""
            discardDialog.action = "new"
            discardDialog.open()
        }
    }

    function openSavePreview() {
        personalKnowledge.prepareSave()
        const data = personalKnowledge.confirmation
        if (data && data.token) {
            confirmationDialog.capturedToken = data.token
            confirmationDialog.capturedKind = "save"
            confirmationDialog.open()
        }
    }

    function openDeletePreview() {
        if (personalKnowledge.prepareDelete()) {
            confirmationDialog.capturedToken = personalKnowledge.confirmation.token
            confirmationDialog.capturedKind = "delete"
            confirmationDialog.open()
        }
    }

    function openClearPreview() {
        if (personalKnowledge.prepareClear()) {
            confirmationDialog.capturedToken = personalKnowledge.confirmation.token
            confirmationDialog.capturedKind = "clear"
            confirmationDialog.open()
        }
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 22
        spacing: 12

        TabBar {
            id: knowledgeTabs
            objectName: "knowledgeModeTabs"
            Layout.fillWidth: true
            onCurrentIndexChanged: root.syncIndexTab()
            ZDTabButton { objectName: "flashNotesTab"; text: "闪记" }
            ZDTabButton { objectName: "textIndexTab"; text: "本地资料索引" }
        }

        RowLayout {
            Layout.fillWidth: true
            visible: knowledgeTabs.currentIndex === 0
            Label {
                text: "私人闪记"
                color: Theme.Palette.textPrimary
                font.pixelSize: 23
                font.weight: Font.Bold
                Layout.fillWidth: true
            }
            Label {
                objectName: "knowledgeCount"
                text: personalKnowledge.count + " / " + personalKnowledge.capacity + " 条"
                color: Theme.Palette.textMuted
                font.pixelSize: 11
            }
            ZDButton {
                objectName: "refreshKnowledgeNotes"
                text: "刷新"
                enabled: !personalKnowledge.busy
                onClicked: personalKnowledge.refresh()
            }
        }

        StatusNotice {
            objectName: "knowledgePrivacyNotice"
            Layout.fillWidth: true
            visible: knowledgeTabs.currentIndex === 0
            warning: true
            text: personalKnowledge.persistentMode
                ? "闪记保存在独立私人资料库中，可在下次启动后读取。资料正文不会进入本地业务数据、任务记录或日志；只在本机处理，不读取剪贴板、不联网。"
                : "仅限本次临时测试和示例文本；不要录入真实私人信息。内容保存在独立临时资料中，正常退出后清理，异常退出不保证清理。这里不会读取剪贴板、扫描文件或联网。"
        }

        StatusNotice {
            objectName: "knowledgeStatus"
            Layout.fillWidth: true
            visible: knowledgeTabs.currentIndex === 0
            warning: personalKnowledge.state === "error"
                || personalKnowledge.state === "conflict"
                || personalKnowledge.state === "stale"
                || personalKnowledge.state === "unknown"
                || personalKnowledge.state === "blocked"
            text: ProductText.statusMessage(personalKnowledge.status)
        }

        ScrollView {
            id: knowledgeNotesScroll
            objectName: "knowledgeNotesScroll"
            Layout.fillWidth: true
            Layout.fillHeight: true
            visible: knowledgeTabs.currentIndex === 0
            clip: true
            contentWidth: availableWidth
            contentHeight: knowledgeNotesContent.height
            ScrollBar.vertical: ZDScrollBar { objectName: "knowledgeNotesVerticalScrollBar" }

            ColumnLayout {
                id: knowledgeNotesContent
                width: knowledgeNotesScroll.availableWidth
                // Keep the column at least as tall as its viewport while
                // allowing its natural content height to drive vertical scroll.
                // Do not derive this from ScrollView.availableHeight: that
                // value depends on contentHeight and would create a loop.
                height: Math.max(0, root.height - 180, implicitHeight)
                spacing: 12

                MasterDetailLayout {
                    id: knowledgeSplit
                    breakpoint: 820
                    Layout.fillWidth: true
                    Layout.fillHeight: knowledgeSplit.sideBySide
                    Layout.preferredHeight: knowledgeSplit.sideBySide
                        ? Math.max(root.height - 180,
                                   knowledgeListPanel.implicitHeight,
                                   knowledgeEditorPanel.implicitHeight)
                        : implicitHeight
                    onSideBySideChanged: knowledgeNotesScroll.contentItem.contentY = 0

                    SectionCard {
                        id: knowledgeListPanel
                        objectName: "knowledgeListPanel"
                        Layout.preferredWidth: Math.max(250, Math.min(360, root.width * 0.31))
                        Layout.minimumWidth: knowledgeSplit.sideBySide ? 250 : 0
                        Layout.maximumWidth: knowledgeSplit.sideBySide
                            ? Math.max(250, Math.min(360, root.width * 0.31)) : 100000
                        Layout.fillWidth: !knowledgeSplit.sideBySide
                        Layout.fillHeight: knowledgeSplit.sideBySide
                        Layout.preferredHeight: knowledgeSplit.sideBySide ? 0 : 320
                        title: "本地闪记"
                        subtitle: "列表只显示标题和标签；选择后才读取正文。"

                        RowLayout {
                            Layout.fillWidth: true
                            ZDTextField {
                                id: searchInput
                                objectName: "knowledgeSearchInput"
                                Layout.fillWidth: true
                                enabled: !personalKnowledge.busy
                                placeholderText: "搜索标题、正文或标签"
                                selectByMouse: true
                                onAccepted: personalKnowledge.search(text)
                            }
                            ZDButton {
                                objectName: "searchKnowledge"
                                text: "搜索"
                                enabled: !personalKnowledge.busy
                                onClicked: personalKnowledge.search(searchInput.text)
                            }
                        }

                        RowLayout {
                            Layout.fillWidth: true
                            ZDButton {
                                objectName: "newKnowledgeNote"
                                text: "新建闪记"
                                highlighted: true
                                enabled: !personalKnowledge.busy
                                onClicked: root.requestNewNote()
                            }
                            Item { Layout.fillWidth: true }
                            ZDButton {
                                objectName: "clearKnowledgeNotes"
                                text: "清空本次"
                                enabled: !personalKnowledge.busy && personalKnowledge.count > 0
                                onClicked: root.openClearPreview()
                            }
                        }

                        Label {
                            objectName: "knowledgeEmptyState"
                            visible: personalKnowledge.rows.length === 0
                            text: personalKnowledge.state === "not_initialized"
                                ? "尚未创建私人资料库；浏览不会创建数据库。"
                                : (personalKnowledge.state === "no_results"
                                    ? "没有匹配的闪记。可以更改条件后重新搜索。"
                                    : (personalKnowledge.state === "error"
                                        ? "当前无法读取列表；请查看上方状态。"
                                        : "还没有闪记。新建草稿并预览确认后即可保存。"))
                            color: Theme.Palette.textSubtle
                            font.pixelSize: 11
                            wrapMode: Text.Wrap
                            Layout.fillWidth: true
                            Layout.topMargin: 6
                        }

                        ScrollView {
                            objectName: "knowledgeListScroll"
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            clip: true
                            contentWidth: availableWidth
                            ListView {
                                id: noteList
                                objectName: "knowledgeNoteList"
                                width: parent.width
                                model: personalKnowledge.rows
                                spacing: 6
                                delegate: ZDButton {
                                    required property var modelData
                                    required property int index
                                    objectName: "knowledgeNote_" + index
                                    width: noteList.width
                                    height: 70
                                    highlighted: modelData.token === personalKnowledge.selectedToken
                                    onClicked: root.requestSelection(modelData.token)
                                    contentItem: ColumnLayout {
                                        spacing: 3
                                        Label {
                                            text: modelData.title
                                            textFormat: Text.PlainText
                                            color: Theme.Palette.textPrimary
                                            font.pixelSize: 12
                                            font.weight: Font.DemiBold
                                            elide: Text.ElideRight
                                            Layout.fillWidth: true
                                        }
                                        Label {
                                            text: (modelData.tags || []).join(" · ")
                                            textFormat: Text.PlainText
                                            color: Theme.Palette.textMuted
                                            font.pixelSize: 10
                                            elide: Text.ElideRight
                                            Layout.fillWidth: true
                                        }
                                        Label {
                                            text: modelData.updatedAt
                                            color: Theme.Palette.textSubtle
                                            font.pixelSize: 9
                                            Layout.fillWidth: true
                                        }
                                    }
                                    background: Rectangle {
                                        radius: 8
                                        color: parent.highlighted ? Theme.Palette.surfaceAccent : Theme.Palette.surfaceSoft
                                        border.color: parent.highlighted ? Theme.Palette.borderAccent : Theme.Palette.borderSubtle
                                        border.width: 1
                                    }
                                }
                            }
                        }
                    }

                    SectionCard {
                        id: knowledgeEditorPanel
                        objectName: "knowledgeEditorPanel"
                        Layout.preferredWidth: 420
                        Layout.minimumWidth: 0
                        Layout.fillWidth: true
                        Layout.fillHeight: knowledgeSplit.sideBySide
                        title: "编辑与保存"
                        subtitle: "来源说明只是文字备注，不会打开或读取来源。"

                        Label { text: "标题"; color: Theme.Palette.textLabel; font.pixelSize: 11 }
                        ZDTextField {
                            objectName: "knowledgeTitleInput"
                            Layout.fillWidth: true
                            enabled: !personalKnowledge.busy
                            text: personalKnowledge.draftTitle
                            placeholderText: "为这条闪记命名"
                            selectByMouse: true
                            onTextEdited: personalKnowledge.editTitle(text)
                        }

                        Label { text: "标签（用逗号分隔）"; color: Theme.Palette.textLabel; font.pixelSize: 11 }
                        ZDTextField {
                            objectName: "knowledgeTagsInput"
                            Layout.fillWidth: true
                            enabled: !personalKnowledge.busy
                            text: personalKnowledge.draftTagsText
                            placeholderText: "例如：灵感，待整理"
                            selectByMouse: true
                            onTextEdited: personalKnowledge.editTags(text)
                        }

                        Label { text: "来源说明"; color: Theme.Palette.textLabel; font.pixelSize: 11 }
                        ZDTextField {
                            objectName: "knowledgeSourceInput"
                            Layout.fillWidth: true
                            enabled: !personalKnowledge.busy
                            text: personalKnowledge.draftSource
                            placeholderText: "可选的纯文字说明"
                            selectByMouse: true
                            onTextEdited: personalKnowledge.editSource(text)
                        }

                        Label { text: "正文"; color: Theme.Palette.textLabel; font.pixelSize: 11 }
                        ScrollView {
                            objectName: "knowledgeBodyScroll"
                            Layout.fillWidth: true
                            Layout.fillHeight: knowledgeSplit.sideBySide
                            Layout.minimumHeight: 140
                            clip: true
                            ZDTextArea {
                                objectName: "knowledgeBodyInput"
                                enabled: !personalKnowledge.busy
                                text: personalKnowledge.draftBody
                                placeholderText: personalKnowledge.persistentMode
                                    ? "在本地记录闪记内容；上限约 64 KB"
                                    : "输入本次实验的示例内容；上限约 64 KB"
                                textFormat: TextEdit.PlainText
                                wrapMode: TextEdit.Wrap
                                selectByMouse: true
                                onTextChanged: if (activeFocus) personalKnowledge.editBody(text)
                            }
                        }

                        Label {
                            text: "标题最多 160 字；标签最多 20 个、每个最多 50 字；来源说明最多 1000 字。"
                            color: Theme.Palette.textSubtle
                            font.pixelSize: 10
                            wrapMode: Text.Wrap
                            Layout.fillWidth: true
                        }

                        RowLayout {
                            Layout.fillWidth: true
                            ZDButton {
                                objectName: "previewSaveKnowledge"
                                text: "预览并保存"
                                highlighted: true
                                enabled: personalKnowledge.dirty && !personalKnowledge.busy
                                onClicked: root.openSavePreview()
                            }
                            ZDButton {
                                objectName: "deleteKnowledgeNote"
                                text: "删除所选"
                                enabled: personalKnowledge.selectedToken.length > 0
                                    && !personalKnowledge.dirty && !personalKnowledge.busy
                                onClicked: root.openDeletePreview()
                            }
                            Item { Layout.fillWidth: true }
                            ZDButton {
                                objectName: "verifyKnowledgeResult"
                                text: "只读复核"
                                enabled: personalKnowledge.state === "unknown"
                                onClicked: personalKnowledge.verifyUncertain()
                            }
                        }
                    }
                }
            }
        }

        ColumnLayout {
            objectName: "knowledgeIndexPanel"
            Layout.fillWidth: true
            Layout.fillHeight: true
            visible: knowledgeTabs.currentIndex === 1 && personalKnowledge.indexEnabled
            spacing: 10

            Label {
                text: "本地文本索引"
                color: Theme.Palette.textPrimary
                font.pixelSize: 21
                font.weight: Font.Bold
            }
            StatusNotice {
                objectName: "knowledgeIndexPrivacyNotice"
                Layout.fillWidth: true
                warning: true
                text: personalKnowledge.persistentMode
                    ? "仅使用你在文件工具中登记并授予搜索权限的本机目录。目录搜索权限与读取文件正文是两次独立授权；正文索引仅限 TXT、MD、CSV，在本地处理并与闪记保存在独立私人资料库中。撤回正文或搜索授权后，可确认清理对应缓存；来源文件不会修改。"
                    : "仅对本次实验内的固定合成目录有效。目录搜索授权与读取文件正文是两次独立授权。建立或更新索引会在本地读取 TXT、MD、CSV；索引与闪记共用本次隔离私人资料库。撤权会清除对应缓存，不修改来源文件。"
            }
            StatusNotice {
                objectName: "knowledgeRegisterDirectoryHint"
                Layout.fillWidth: true
                visible: personalKnowledge.persistentMode && personalKnowledge.indexDirectories.length === 0
                warning: false
                text: "请先在“文件工具”中选择并登记本机目录，再单独授予目录搜索权限。这里不会扫描未登记目录。"
            }
            StatusNotice {
                objectName: "knowledgeIndexStatus"
                Layout.fillWidth: true
                warning: personalKnowledge.indexStatus.state === "blocked"
                    || personalKnowledge.indexStatus.state === "unknown"
                    || personalKnowledge.indexStatus.state === "incomplete"
                text: ProductText.statusMessage(personalKnowledge.status) + "\n"
                    + ProductText.statusMessage(personalKnowledge.indexStatus.reason || "")
            }

            RowLayout {
                Layout.fillWidth: true
                Label {
                    text: personalKnowledge.persistentMode ? "已登记目录" : "固定实验目录"
                    color: Theme.Palette.textLabel
                }
                ZDComboBox {
                    accessibleLabel: "资料索引目录"
                    id: indexDirectoryChoice
                    objectName: "knowledgeIndexDirectoryChoice"
                    Layout.fillWidth: true
                    model: personalKnowledge.indexDirectories
                    textRole: "label"
                    valueRole: "key"
                    onActivated: {
                        if (!personalKnowledge.selectIndexDirectory(currentValue))
                            currentIndex = Math.max(0, indexOfValue(personalKnowledge.indexSelectedAlias))
                    }
                }
                ZDCheckBox {
                    id: recursiveScope
                    objectName: "knowledgeIndexRecursiveScope"
                    text: "包含子目录"
                    checked: false
                    visible: !personalKnowledge.persistentMode
                    enabled: indexDirectoryChoice.currentValue === "research"
                }
                ZDButton {
                    objectName: "authorizeKnowledgeSearchDirectory"
                    text: "预览目录授权"
                    visible: !personalKnowledge.persistentMode
                    enabled: !personalKnowledge.busy && !personalKnowledge.indexUnresolved
                        && personalKnowledge.indexStatus.state !== "stale"
                    onClicked: {
                        const preview = personalKnowledge.previewIndexDirectoryAuthorization(
                            indexDirectoryChoice.currentValue, recursiveScope.checked)
                        root.openIndexConfirmation(preview, "directory")
                    }
                }
            }

            Flow {
                objectName: "knowledgeIndexAuthorizationActions"
                Layout.fillWidth: true
                spacing: 8
                ZDButton {
                    objectName: "authorizeKnowledgeIndexBody"
                    text: "单独授权正文"
                    enabled: !personalKnowledge.busy && !personalKnowledge.indexUnresolved
                        && personalKnowledge.indexStatus.state !== "not_authorized"
                        && personalKnowledge.indexStatus.state !== "stale"
                    onClicked: {
                        const preview = personalKnowledge.previewIndexBodyConsent()
                        root.openIndexConfirmation(preview, "body")
                    }
                }
                ZDButton {
                    objectName: "buildKnowledgeIndex"
                    text: "主动建立 / 更新索引"
                    highlighted: true
                    enabled: !personalKnowledge.busy && !personalKnowledge.indexUnresolved
                        && personalKnowledge.indexStatus.bodyAuthorized
                    onClicked: root.openIndexConfirmation(personalKnowledge.previewIndexBuild(), "build")
                }
                ZDButton {
                    objectName: "cancelKnowledgeIndexBuild"
                    text: "取消索引"
                    visible: personalKnowledge.indexBusy
                    enabled: personalKnowledge.indexBusy
                    onClicked: personalKnowledge.cancelIndexBuild()
                }
                ZDButton {
                    objectName: "refreshKnowledgeIndexStatus"
                    text: "复核状态"
                    enabled: !personalKnowledge.busy && indexDirectoryChoice.currentValue !== ""
                    onClicked: personalKnowledge.refreshIndexStatus()
                }
                ZDButton {
                    objectName: "revokeKnowledgeIndexBody"
                    text: "撤回正文授权并清缓存"
                    enabled: !personalKnowledge.busy && !personalKnowledge.indexUnresolved
                        && (personalKnowledge.indexStatus.bodyAuthorized
                            || Number(personalKnowledge.indexStatus.fileCount || 0) > 0)
                    onClicked: root.openIndexConfirmation(personalKnowledge.previewIndexBodyRevoke(), "revoke_body")
                }
                ZDButton {
                    objectName: "revokeKnowledgeSearchDirectory"
                    text: "撤回目录搜索授权"
                    enabled: !personalKnowledge.busy && !personalKnowledge.indexUnresolved
                        && personalKnowledge.indexStatus.state !== "stale" && indexDirectoryChoice.currentValue !== ""
                        && personalKnowledge.indexDirectories.some(function(row) {
                            return row.key === indexDirectoryChoice.currentValue && row.authorized
                        })
                    onClicked: root.openIndexConfirmation(personalKnowledge.previewIndexDirectoryRevoke(), "revoke_directory")
                }
                ZDButton {
                    objectName: "retryKnowledgeIndexCacheCleanup"
                    text: "重试清理旧缓存"
                    visible: personalKnowledge.indexCleanupRetryAvailable
                    enabled: visible && !personalKnowledge.busy && personalKnowledge.indexUnresolved
                    onClicked: root.openIndexConfirmation(personalKnowledge.previewIndexCleanupRetry(), "cleanup_retry")
                }
            }

            RowLayout {
                Layout.fillWidth: true
                ZDTextField {
                    id: indexQuery
                    objectName: "knowledgeIndexQuery"
                    Layout.fillWidth: true
                    text: personalKnowledge.indexQuery
                    enabled: !personalKnowledge.busy && personalKnowledge.indexStatus.bodyAuthorized
                    placeholderText: "在已授权正文中搜索（最多 120 字）"
                    maximumLength: 120
                    selectByMouse: true
                    onTextEdited: personalKnowledge.setIndexQuery(text)
                    onAccepted: personalKnowledge.searchIndex(text)
                }
                ZDButton {
                    objectName: "searchKnowledgeIndex"
                    text: "搜索正文"
                    enabled: !personalKnowledge.busy && personalKnowledge.indexStatus.bodyAuthorized
                    onClicked: personalKnowledge.searchIndex(indexQuery.text)
                }
                Label {
                    text: "文件 " + (personalKnowledge.indexStatus.fileCount || 0)
                        + " · 正文 " + root.formatUserBytes(personalKnowledge.indexStatus.textBytes || 0)
                    color: Theme.Palette.textMuted
                }
            }

            Label {
                objectName: "knowledgeIndexEmptyState"
                Layout.fillWidth: true
                visible: personalKnowledge.indexResults.length === 0
            text: personalKnowledge.indexStatus.state === "not_authorized"
                    ? (personalKnowledge.persistentMode
                        ? "先在文件工具中登记目录并授予搜索权限；随后还需单独确认正文读取授权。"
                        : "先选择固定合成目录并确认第一层目录搜索授权。")
                    : (personalKnowledge.indexStatus.state === "stale"
                        ? "索引页重新打开后，请先主动复核授权状态。"
                    : (personalKnowledge.indexStatus.state === "never"
                        ? "目录已授权；读取正文前还需单独确认，然后主动建立索引。"
                        : (personalKnowledge.indexStatus.state === "incomplete"
                            ? "索引范围不完整；原因见上方状态。"
                            : "没有匹配结果，或尚未执行本地搜索。")))
                color: Theme.Palette.textSubtle
                wrapMode: Text.Wrap
            }

            ScrollView {
                objectName: "knowledgeIndexResultsScroll"
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                contentWidth: availableWidth
                ListView {
                    id: indexResultList
                    objectName: "knowledgeIndexResultList"
                    width: parent.width
                    model: personalKnowledge.indexResults
                    spacing: 8
                    delegate: SectionCard {
                        required property var modelData
                        width: indexResultList.width
                        title: modelData.fileName
                        subtitle: modelData.relativePath
                        Label {
                            text: modelData.snippet
                            textFormat: Text.PlainText
                            color: Theme.Palette.textBody
                            wrapMode: Text.Wrap
                            maximumLineCount: 4
                            elide: Text.ElideRight
                            Layout.fillWidth: true
                        }
                        ZDButton {
                            objectName: "openAuthorizedKnowledgeSource"
                            text: "确认后打开原件"
                            enabled: personalKnowledge.persistentMode
                                && personalKnowledge.indexStatus.bodyAuthorized
                                && !personalKnowledge.busy && !personalKnowledge.indexUnresolved
                                && Boolean(modelData.sourceToken)
                            onClicked: root.openIndexedSourcePreview(modelData.sourceToken)
                        }
                    }
                }
            }
        }

        Label {
            objectName: "knowledgeIndexUnavailable"
            Layout.fillWidth: true
            visible: knowledgeTabs.currentIndex === 1 && !personalKnowledge.indexEnabled
            text: "本地资料索引仅在临时测试或正式会话中提供；当前模式不会登记目录或读取文件。"
            color: Theme.Palette.textMuted
            wrapMode: Text.Wrap
        }

        Item {
            objectName: "knowledgeIndexUnavailableFill"
            Layout.fillHeight: true
            visible: knowledgeTabs.currentIndex === 1 && !personalKnowledge.indexEnabled
        }
    }

    ZDDialog {
        id: indexSourceOpenDialog
        objectName: "knowledgeIndexSourceOpenDialog"
        property string capturedToken: ""
        property var capturedPreview: ({})
        modal: true
        focus: true
        title: "确认打开资料原件？"
        width: Math.min(root.width - 40, 520)
        anchors.centerIn: Overlay.overlay
        closePolicy: Popup.CloseOnEscape
        onClosed: {
            if (capturedToken.length > 0) {
                personalKnowledge.cancelIndexSourceOpen(capturedToken)
                capturedToken = ""
            }
            capturedPreview = ({})
        }
        contentItem: ColumnLayout {
            Label {
                Layout.fillWidth: true
                text: "文件：" + (indexSourceOpenDialog.capturedPreview.fileName || "")
                    + "\n登记目录内位置："
                    + (indexSourceOpenDialog.capturedPreview.relativePath || "")
                color: Theme.Palette.textPrimary
                wrapMode: Text.Wrap
                textFormat: Text.PlainText
            }
            Label {
                Layout.fillWidth: true
                text: "确认后将再次核验目录搜索授权、单独的正文同意与源文件身份，并请求 Windows 使用默认关联程序打开。该操作可能启动关联应用；不读取或保存新的正文，也不保证应用已完成加载。"
                color: Theme.Palette.warningText
                wrapMode: Text.Wrap
            }
        }
        footer: RowLayout {
            ZDButton {
                objectName: "cancelOpenKnowledgeSource"
                text: "取消"
                onClicked: indexSourceOpenDialog.close()
            }
            Item { Layout.fillWidth: true }
            ZDButton {
                objectName: "confirmOpenKnowledgeSource"
                text: "确认打开原件"
                highlighted: true
                enabled: Boolean(indexSourceOpenDialog.capturedToken)
                    && !personalKnowledge.busy && !personalKnowledge.indexUnresolved
                onClicked: {
                    const token = indexSourceOpenDialog.capturedToken
                    indexSourceOpenDialog.capturedToken = ""
                    personalKnowledge.confirmIndexSourceOpen(token)
                    indexSourceOpenDialog.close()
                }
            }
        }
    }

    ZDDialog {
        id: indexAuthorizationDialog
        objectName: "knowledgeIndexAuthorizationDialog"
        property string capturedToken: ""
        property string capturedKind: ""
        property var capturedPreview: ({})
        modal: true
        focus: true
        title: {
            if (capturedKind === "directory") return "确认目录搜索授权"
            if (capturedKind === "body") return "确认正文索引授权"
            if (capturedKind === "build") return "确认建立或更新索引"
            if (capturedKind === "revoke_body" || capturedKind === "revoke_directory") return "确认撤回授权并清理缓存"
            if (capturedKind === "cleanup_retry") return "确认重试清理旧缓存"
            return "确认本地资料操作"
        }
        width: Math.min(root.width - 40, 520)
        anchors.centerIn: Overlay.overlay
        closePolicy: Popup.CloseOnEscape
        onClosed: {
            if (capturedToken.length > 0) {
                personalKnowledge.cancelIndexConfirmation(capturedToken)
                capturedToken = ""
            }
            capturedPreview = ({})
            capturedKind = ""
        }
        contentItem: ColumnLayout {
            Label {
                text: "操作：" + (indexAuthorizationDialog.capturedPreview.operation || "")
                    + (indexAuthorizationDialog.capturedPreview.label
                        ? "\n目标：" + indexAuthorizationDialog.capturedPreview.label : "")
                    + (indexAuthorizationDialog.capturedKind === "directory"
                        ? "\n范围：" + (indexAuthorizationDialog.capturedPreview.recursive ? "包含子目录" : "仅当前目录")
                            + "。不允许重命名或打开文件。" : "")
                    + (indexAuthorizationDialog.capturedPreview.clearsCache
                        ? "\n确认后会清理该目录已有索引缓存（当前约 "
                            + (indexAuthorizationDialog.capturedPreview.cacheRows || 0) + " 项）。"
                        : "\n预览显示不会清除现有索引缓存。")
                color: Theme.Palette.warningText
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
            Label {
                text: indexAuthorizationDialog.capturedKind === "cleanup_retry"
                    ? "当前访问已阻止。此操作只重试索引缓存清理；不会重新开放授权，也不修改来源文件。"
                    : (personalKnowledge.persistentMode
                        ? "后续索引和搜索只访问文件工具中已登记且仍获授权的本机目录。正文读取仍需单独确认；授权变化或目录身份变化会使旧结果失效。"
                        : "后续索引和搜索只访问应用创建的固定合成目录；不接受任意路径。正文授权与目录授权彼此独立。")
                color: Theme.Palette.textBody
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
        }
        footer: RowLayout {
            ZDButton {
                objectName: "cancelKnowledgeIndexAuthorization"
                text: "取消"
                onClicked: {
                    const token = indexAuthorizationDialog.capturedToken
                    indexAuthorizationDialog.capturedToken = ""
                    personalKnowledge.cancelIndexConfirmation(token)
                    indexAuthorizationDialog.close()
                }
            }
            Item { Layout.fillWidth: true }
            ZDButton {
                objectName: "confirmKnowledgeIndexAuthorization"
                text: indexAuthorizationDialog.capturedKind === "build" ? "确认建立 / 更新索引"
                    : (indexAuthorizationDialog.capturedKind.indexOf("revoke") === 0
                        || indexAuthorizationDialog.capturedKind === "cleanup_retry" ? "确认撤权与缓存清理" : "确认授权")
                highlighted: true
                onClicked: {
                    const token = indexAuthorizationDialog.capturedToken
                    const kind = indexAuthorizationDialog.capturedKind
                    indexAuthorizationDialog.capturedToken = ""
                    if (kind === "directory")
                        personalKnowledge.confirmIndexDirectoryAuthorization(token)
                    else if (kind === "body")
                        personalKnowledge.confirmIndexBodyConsent(token)
                    else if (kind === "build")
                        personalKnowledge.confirmIndexBuild(token)
                    else if (kind === "revoke_body")
                        personalKnowledge.confirmIndexBodyRevoke(token)
                    else if (kind === "revoke_directory")
                        personalKnowledge.confirmIndexDirectoryRevoke(token)
                    else if (kind === "cleanup_retry")
                        personalKnowledge.confirmIndexCleanupRetry(token)
                    indexAuthorizationDialog.close()
                }
            }
        }
    }

    ZDDialog {
        id: discardDialog
        objectName: "discardKnowledgeDraftDialog"
        property string action: ""
        modal: true
        focus: true
        title: "草稿尚未保存"
        width: Math.min(root.width - 40, 470)
        anchors.centerIn: Overlay.overlay
        closePolicy: Popup.CloseOnEscape
        contentItem: Label {
            text: "继续编辑不会改变当前草稿。确认放弃后才会切换；草稿不会自动保存。"
            color: Theme.Palette.textBody
            wrapMode: Text.Wrap
        }
        footer: RowLayout {
            ZDButton { text: "继续编辑"; onClicked: discardDialog.close() }
            Item { Layout.fillWidth: true }
            ZDButton {
                text: "放弃并继续"
                highlighted: true
                onClicked: {
                    const action = discardDialog.action
                    const token = root.pendingSelectionToken
                    personalKnowledge.discardDraft()
                    discardDialog.close()
                    if (action === "select")
                        personalKnowledge.selectNote(token, true)
                    else
                        personalKnowledge.newNote(true)
                    root.pendingSelectionToken = ""
                }
            }
        }
    }

    ZDDialog {
        id: confirmationDialog
        objectName: "knowledgeConfirmationDialog"
        property string capturedToken: ""
        property string capturedKind: ""
        modal: true
        focus: true
        title: capturedKind === "save" ? "保存前核对"
            : (capturedKind === "delete" ? "确认删除闪记" : "确认清空闪记")
        width: Math.min(root.width - 40, 620)
        height: Math.min(root.height - 40, 560)
        anchors.centerIn: Overlay.overlay
        closePolicy: Popup.CloseOnEscape
        onClosed: {
            if (capturedToken.length > 0) {
                personalKnowledge.cancelConfirmation(capturedToken)
                capturedToken = ""
            }
        }
        contentItem: ColumnLayout {
            spacing: 10
            Label {
                text: confirmationDialog.capturedKind === "save"
                    ? (personalKnowledge.persistentMode
                        ? "以下内容将在你确认后写入独立私人资料库。"
                        : "以下内容将在你确认后写入本次临时私人资料库。")
                    : (confirmationDialog.capturedKind === "delete"
                        ? "只删除这条已选闪记，不会删除任何来源文件。"
                        : (personalKnowledge.persistentMode
                            ? "仅删除独立私人资料库中的闪记；此操作不可撤销。"
                            : "仅删除本次临时私人资料库中的闪记；此操作不可撤销。"))
                color: Theme.Palette.warningText
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
            Label {
                visible: confirmationDialog.capturedKind === "save"
                text: personalKnowledge.confirmation.operation + " · 正文 "
                    + personalKnowledge.confirmation.characters + " 字 · "
                    + root.formatUserBytes(personalKnowledge.confirmation.utf8Bytes) + " · "
                    + personalKnowledge.confirmation.lines + " 行"
                color: Theme.Palette.textMuted
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
            Label {
                visible: confirmationDialog.capturedKind === "delete"
                text: "将删除：" + (personalKnowledge.confirmation.title || "")
                textFormat: Text.PlainText
                color: Theme.Palette.textPrimary
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
            Label {
                visible: confirmationDialog.capturedKind === "clear"
                text: "待清空数量：" + (personalKnowledge.confirmation.count || 0)
                color: Theme.Palette.textPrimary
                Layout.fillWidth: true
            }
            Label {
                visible: confirmationDialog.capturedKind === "save"
                text: "标题：" + (personalKnowledge.confirmation.title || "")
                textFormat: Text.PlainText
                color: Theme.Palette.textPrimary
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
            Label {
                visible: confirmationDialog.capturedKind === "save"
                text: "标签：" + (personalKnowledge.confirmation.tags || []).join("，")
                textFormat: Text.PlainText
                color: Theme.Palette.textMuted
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
            Label {
                visible: confirmationDialog.capturedKind === "save"
                text: "来源说明：" + (personalKnowledge.confirmation.source || "")
                textFormat: Text.PlainText
                color: Theme.Palette.textMuted
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
            ScrollView {
                visible: confirmationDialog.capturedKind === "save"
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                TextArea {
                    id: knowledgeSavePreviewBody
                    objectName: "knowledgeSavePreviewBody"
                    readOnly: true
                    text: personalKnowledge.confirmation.body || ""
                    textFormat: TextEdit.PlainText
                    wrapMode: TextEdit.Wrap
                    selectByMouse: true
                    color: Theme.Palette.textPrimary
                    selectionColor: Theme.Palette.surfaceAccent
                    selectedTextColor: Theme.Palette.textPrimary
                    font.family: Theme.Palette.fontFamily
                    font.pixelSize: Theme.Palette.fontBody
                    padding: Theme.Palette.gap3
                    background: Rectangle {
                        color: Theme.Palette.surface
                        radius: Theme.Palette.controlRadius
                        border.color: knowledgeSavePreviewBody.activeFocus
                            ? Theme.Palette.focus : Theme.Palette.borderSubtle
                        border.width: knowledgeSavePreviewBody.activeFocus ? 2 : 1
                    }
                }
            }
        }
        footer: RowLayout {
            ZDButton {
                objectName: "cancelKnowledgeConfirmation"
                text: "取消"
                onClicked: {
                    const token = confirmationDialog.capturedToken
                    confirmationDialog.capturedToken = ""
                    personalKnowledge.cancelConfirmation(token)
                    confirmationDialog.close()
                }
            }
            Item { Layout.fillWidth: true }
            ZDButton {
                objectName: "confirmKnowledgeOperation"
                text: confirmationDialog.capturedKind === "save" ? "确认保存"
                    : (confirmationDialog.capturedKind === "delete" ? "确认删除" : "确认清空")
                highlighted: true
                onClicked: {
                    const token = confirmationDialog.capturedToken
                    const kind = confirmationDialog.capturedKind
                    confirmationDialog.capturedToken = ""
                    if (kind === "save")
                        personalKnowledge.confirmSave(token)
                    else if (kind === "delete")
                        personalKnowledge.confirmDelete(token)
                    else if (kind === "clear")
                        personalKnowledge.confirmClear(token)
                    confirmationDialog.close()
                }
            }
        }
    }
}
