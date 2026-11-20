import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../theme" as Theme

Item {
    id: root
    objectName: "personalKnowledgePage"
    property string pendingSelectionToken: ""

    Component.onCompleted: {
        if (personalKnowledge.indexEnabled)
            personalKnowledge.selectIndexDirectory("research")
    }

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
            TabButton { objectName: "flashNotesTab"; text: "闪记" }
            TabButton { objectName: "textIndexTab"; text: "本地资料索引" }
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
            Button {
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
            text: "仅限本次隔离实验和合成文本；不要录入真实私人信息。内容保存在独立临时资料库，正常退出后清理，异常退出不保证清理。这里不会读取剪贴板、扫描文件或联网。"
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
            text: personalKnowledge.status
        }

        RowLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            visible: knowledgeTabs.currentIndex === 0
            spacing: 12

            SectionCard {
                objectName: "knowledgeListPanel"
                Layout.preferredWidth: Math.max(250, Math.min(360, root.width * 0.31))
                Layout.fillHeight: true
                title: "本地闪记"
                subtitle: "列表只显示标题和标签；选择后才读取正文。"

                RowLayout {
                    Layout.fillWidth: true
                    TextField {
                        id: searchInput
                        objectName: "knowledgeSearchInput"
                        Layout.fillWidth: true
                        enabled: !personalKnowledge.busy
                        placeholderText: "搜索标题、正文或标签"
                        selectByMouse: true
                        onAccepted: personalKnowledge.search(text)
                    }
                    Button {
                        objectName: "searchKnowledge"
                        text: "搜索"
                        enabled: !personalKnowledge.busy
                        onClicked: personalKnowledge.search(searchInput.text)
                    }
                }

                RowLayout {
                    Layout.fillWidth: true
                    Button {
                        objectName: "newKnowledgeNote"
                        text: "新建闪记"
                        highlighted: true
                        enabled: !personalKnowledge.busy
                        onClicked: root.requestNewNote()
                    }
                    Item { Layout.fillWidth: true }
                    Button {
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
                        delegate: Button {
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
                objectName: "knowledgeEditorPanel"
                Layout.fillWidth: true
                Layout.fillHeight: true
                title: "编辑与保存"
                subtitle: "来源说明只是文字备注，不会打开或读取来源。"

                Label { text: "标题"; color: Theme.Palette.textLabel; font.pixelSize: 11 }
                TextField {
                    objectName: "knowledgeTitleInput"
                    Layout.fillWidth: true
                    enabled: !personalKnowledge.busy
                    text: personalKnowledge.draftTitle
                    placeholderText: "为这条闪记命名"
                    selectByMouse: true
                    onTextEdited: personalKnowledge.editTitle(text)
                }

                Label { text: "标签（用逗号分隔）"; color: Theme.Palette.textLabel; font.pixelSize: 11 }
                TextField {
                    objectName: "knowledgeTagsInput"
                    Layout.fillWidth: true
                    enabled: !personalKnowledge.busy
                    text: personalKnowledge.draftTagsText
                    placeholderText: "例如：灵感，待整理"
                    selectByMouse: true
                    onTextEdited: personalKnowledge.editTags(text)
                }

                Label { text: "来源说明"; color: Theme.Palette.textLabel; font.pixelSize: 11 }
                TextField {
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
                    Layout.fillHeight: true
                    Layout.minimumHeight: 140
                    clip: true
                    TextArea {
                        objectName: "knowledgeBodyInput"
                        enabled: !personalKnowledge.busy
                        text: personalKnowledge.draftBody
                        placeholderText: "输入本次实验的合成内容；上限 64 KiB UTF-8"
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
                    Button {
                        objectName: "previewSaveKnowledge"
                        text: "预览并保存"
                        highlighted: true
                        enabled: personalKnowledge.dirty && !personalKnowledge.busy
                        onClicked: root.openSavePreview()
                    }
                    Button {
                        objectName: "deleteKnowledgeNote"
                        text: "删除所选"
                        enabled: personalKnowledge.selectedToken.length > 0
                            && !personalKnowledge.dirty && !personalKnowledge.busy
                        onClicked: root.openDeletePreview()
                    }
                    Item { Layout.fillWidth: true }
                    Button {
                        objectName: "verifyKnowledgeResult"
                        text: "只读复核"
                        enabled: personalKnowledge.state === "unknown"
                        onClicked: personalKnowledge.verifyUncertain()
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
                text: "仅对本次实验内的固定合成目录有效。目录搜索授权与读取文件正文是两次独立授权。建立或更新索引会在本地读取 TXT、MD、CSV；索引与闪记共用本次隔离私人资料库。撤权会清除对应缓存，不修改来源文件。"
            }
            StatusNotice {
                objectName: "knowledgeIndexStatus"
                Layout.fillWidth: true
                warning: personalKnowledge.indexStatus.state === "blocked"
                    || personalKnowledge.indexStatus.state === "unknown"
                    || personalKnowledge.indexStatus.state === "incomplete"
                text: personalKnowledge.status + "\n" + (personalKnowledge.indexStatus.reason || "")
            }

            RowLayout {
                Layout.fillWidth: true
                Label { text: "固定实验目录"; color: Theme.Palette.textLabel }
                ComboBox {
                    id: indexDirectoryChoice
                    objectName: "knowledgeIndexDirectoryChoice"
                    Layout.fillWidth: true
                    model: personalKnowledge.indexDirectories
                    textRole: "label"
                    valueRole: "key"
                    onActivated: personalKnowledge.selectIndexDirectory(currentValue)
                }
                CheckBox {
                    id: recursiveScope
                    objectName: "knowledgeIndexRecursiveScope"
                    text: "包含子目录"
                    checked: false
                    enabled: indexDirectoryChoice.currentValue === "research"
                }
                Button {
                    objectName: "authorizeKnowledgeSearchDirectory"
                    text: "预览目录授权"
                    enabled: !personalKnowledge.busy
                    onClicked: {
                        const preview = personalKnowledge.previewIndexDirectoryAuthorization(
                            indexDirectoryChoice.currentValue, recursiveScope.checked)
                        if (preview && preview.token) {
                            indexAuthorizationDialog.capturedToken = preview.token
                            indexAuthorizationDialog.capturedKind = "directory"
                            indexAuthorizationDialog.open()
                        }
                    }
                }
            }

            RowLayout {
                Layout.fillWidth: true
                Button {
                    objectName: "authorizeKnowledgeIndexBody"
                    text: "单独授权正文"
                    enabled: !personalKnowledge.busy && personalKnowledge.indexStatus.state !== "not_authorized"
                    onClicked: {
                        const preview = personalKnowledge.previewIndexBodyConsent()
                        if (preview && preview.token) {
                            indexAuthorizationDialog.capturedToken = preview.token
                            indexAuthorizationDialog.capturedKind = "body"
                            indexAuthorizationDialog.open()
                        }
                    }
                }
                Button {
                    objectName: "buildKnowledgeIndex"
                    text: "主动建立 / 更新索引"
                    highlighted: true
                    enabled: !personalKnowledge.busy && personalKnowledge.indexStatus.bodyAuthorized
                    onClicked: personalKnowledge.startIndexBuild()
                }
                Button {
                    objectName: "cancelKnowledgeIndexBuild"
                    text: "取消索引"
                    visible: personalKnowledge.indexBusy
                    enabled: personalKnowledge.indexBusy
                    onClicked: personalKnowledge.cancelIndexBuild()
                }
                Button {
                    objectName: "refreshKnowledgeIndexStatus"
                    text: "复核状态"
                    enabled: !personalKnowledge.busy && indexDirectoryChoice.currentValue !== ""
                    onClicked: personalKnowledge.refreshIndexStatus()
                }
                Item { Layout.fillWidth: true }
                Button {
                    objectName: "revokeKnowledgeIndexBody"
                    text: "撤回正文授权并清缓存"
                    enabled: !personalKnowledge.busy && personalKnowledge.indexStatus.bodyAuthorized
                    onClicked: personalKnowledge.revokeIndexBodyConsent()
                }
                Button {
                    objectName: "revokeKnowledgeSearchDirectory"
                    text: "撤回目录搜索授权"
                    enabled: !personalKnowledge.busy && indexDirectoryChoice.currentValue !== ""
                        && personalKnowledge.indexDirectories.some(function(row) {
                            return row.key === indexDirectoryChoice.currentValue && row.authorized
                        })
                    onClicked: personalKnowledge.revokeIndexDirectorySearch()
                }
            }

            RowLayout {
                Layout.fillWidth: true
                TextField {
                    id: indexQuery
                    objectName: "knowledgeIndexQuery"
                    Layout.fillWidth: true
                    enabled: !personalKnowledge.busy && personalKnowledge.indexStatus.bodyAuthorized
                    placeholderText: "在已授权正文中搜索（最多 120 字）"
                    maximumLength: 120
                    selectByMouse: true
                    onAccepted: personalKnowledge.searchIndex(text)
                }
                Button {
                    objectName: "searchKnowledgeIndex"
                    text: "搜索正文"
                    enabled: !personalKnowledge.busy && personalKnowledge.indexStatus.bodyAuthorized
                    onClicked: personalKnowledge.searchIndex(indexQuery.text)
                }
                Label {
                    text: "文件 " + (personalKnowledge.indexStatus.fileCount || 0)
                        + " · 正文 " + (personalKnowledge.indexStatus.textBytes || 0) + " 字节"
                    color: Theme.Palette.textMuted
                }
            }

            Label {
                objectName: "knowledgeIndexEmptyState"
                Layout.fillWidth: true
                visible: personalKnowledge.indexResults.length === 0
                text: personalKnowledge.indexStatus.state === "not_authorized"
                    ? "先选择固定合成目录并确认第一层目录搜索授权。"
                    : (personalKnowledge.indexStatus.state === "never"
                        ? "目录已授权；读取正文前还需单独确认，然后主动建立索引。"
                        : (personalKnowledge.indexStatus.state === "incomplete"
                            ? "索引范围不完整；原因见上方状态。"
                            : "没有匹配结果，或尚未执行本地搜索。"))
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
                    }
                }
            }
        }

        Label {
            objectName: "knowledgeIndexUnavailable"
            Layout.fillWidth: true
            visible: knowledgeTabs.currentIndex === 1 && !personalKnowledge.indexEnabled
            text: "本地资料索引只在显式隔离知识实验中可用；当前模式不会登记目录或读取文件。"
            color: Theme.Palette.textMuted
            wrapMode: Text.Wrap
        }
    }

    Dialog {
        id: indexAuthorizationDialog
        objectName: "knowledgeIndexAuthorizationDialog"
        property string capturedToken: ""
        property string capturedKind: ""
        modal: true
        focus: true
        title: capturedKind === "directory" ? "确认目录搜索授权" : "确认正文索引授权"
        width: Math.min(root.width - 40, 520)
        anchors.centerIn: Overlay.overlay
        closePolicy: Popup.CloseOnEscape
        onClosed: {
            if (capturedToken.length > 0) {
                personalKnowledge.cancelIndexConfirmation(capturedToken)
                capturedToken = ""
            }
        }
        contentItem: ColumnLayout {
            Label {
                text: indexAuthorizationDialog.capturedKind === "directory"
                    ? "将为“" + (personalKnowledge.indexConfirmation.label || "")
                        + "”登记 V1 第一层 file.search 权限；不允许重命名或打开文件。范围："
                        + (personalKnowledge.indexConfirmation.recursive ? "包含子目录" : "仅当前目录") + "。"
                    : "将通过 V1 PersonalKnowledgeService 单独同意读取“"
                        + (personalKnowledge.indexConfirmation.label || "")
                        + "”正文。此确认不会开始索引。重新确认会先清除该目录现有缓存。"
                color: Theme.Palette.warningText
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
            Label {
                text: "后续索引和搜索只访问应用创建的固定合成目录；不接受任意路径。"
                color: Theme.Palette.textBody
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
        }
        footer: RowLayout {
            Button {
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
            Button {
                objectName: "confirmKnowledgeIndexAuthorization"
                text: "确认授权"
                highlighted: true
                onClicked: {
                    const token = indexAuthorizationDialog.capturedToken
                    const kind = indexAuthorizationDialog.capturedKind
                    indexAuthorizationDialog.capturedToken = ""
                    if (kind === "directory")
                        personalKnowledge.confirmIndexDirectoryAuthorization(token)
                    else
                        personalKnowledge.confirmIndexBodyConsent(token)
                    indexAuthorizationDialog.close()
                }
            }
        }
    }

    Dialog {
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
            Button { text: "继续编辑"; onClicked: discardDialog.close() }
            Item { Layout.fillWidth: true }
            Button {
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

    Dialog {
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
                text: capturedKind === "save"
                    ? "以下内容将在你确认后写入本次隔离私人资料库。"
                    : (capturedKind === "delete"
                        ? "只删除这条已选闪记，不会删除任何来源文件。"
                        : "仅删除本次隔离私人资料库中的闪记；此操作不可撤销。")
                color: Theme.Palette.warningText
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
            Label {
                visible: capturedKind === "save"
                text: personalKnowledge.confirmation.operation + " · 正文 "
                    + personalKnowledge.confirmation.characters + " 字符 · "
                    + personalKnowledge.confirmation.utf8Bytes + " UTF-8 字节 · "
                    + personalKnowledge.confirmation.lines + " 行"
                color: Theme.Palette.textMuted
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
            Label {
                visible: capturedKind === "delete"
                text: "将删除：" + (personalKnowledge.confirmation.title || "")
                textFormat: Text.PlainText
                color: Theme.Palette.textPrimary
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
            Label {
                visible: capturedKind === "clear"
                text: "待清空数量：" + (personalKnowledge.confirmation.count || 0)
                color: Theme.Palette.textPrimary
                Layout.fillWidth: true
            }
            Label {
                visible: capturedKind === "save"
                text: "标题：" + (personalKnowledge.confirmation.title || "")
                textFormat: Text.PlainText
                color: Theme.Palette.textPrimary
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
            Label {
                visible: capturedKind === "save"
                text: "标签：" + (personalKnowledge.confirmation.tags || []).join("，")
                textFormat: Text.PlainText
                color: Theme.Palette.textMuted
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
            Label {
                visible: capturedKind === "save"
                text: "来源说明：" + (personalKnowledge.confirmation.source || "")
                textFormat: Text.PlainText
                color: Theme.Palette.textMuted
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
            ScrollView {
                visible: capturedKind === "save"
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                TextArea {
                    objectName: "knowledgeSavePreviewBody"
                    readOnly: true
                    text: personalKnowledge.confirmation.body || ""
                    textFormat: TextEdit.PlainText
                    wrapMode: TextEdit.Wrap
                    selectByMouse: true
                }
            }
        }
        footer: RowLayout {
            Button {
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
            Button {
                objectName: "confirmKnowledgeOperation"
                text: capturedKind === "save" ? "确认保存"
                    : (capturedKind === "delete" ? "确认删除" : "确认清空")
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
