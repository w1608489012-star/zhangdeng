import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../theme" as Theme
import "../components/ProductText.js" as ProductText

Item {
    Accessible.role: Accessible.Grouping
    Accessible.name: "剪贴板"
    id: root
    objectName: "clipboardTextPage"
    signal navigate(string route)
    property string displayedText: ""
    property string snapshotToken: ""
    property string clearConfirmationToken: ""
    property string transformPreviewToken: ""
    property var selectedTransformOperations: []
    property string statusText: "尚未读取剪贴板。"
    readonly property var bridge: typeof clipboardReader !== "undefined" ? clipboardReader : null
    readonly property var knowledgeBridge: typeof personalKnowledge !== "undefined" ? personalKnowledge : null

    function applyAssociatedPreset(presetId, presetName, operations) {
        if (!bridge || !bridge.enabled || !bridge.transformEnabled) {
            statusText = "剪贴板转换服务不可用；预设没有应用，也没有读取剪贴板。"
            return false
        }
        if (clearConfirmationToken.length > 0 || transformPreviewToken.length > 0) {
            statusText = "当前有待处理的剪贴板操作；先处理或取消后再应用预设。"
            return false
        }
        if (!operations || typeof operations === "string"
                || typeof operations.length !== "number"
                || !Number.isInteger(operations.length) || operations.length === 0) {
            statusText = "预设内容无法核验；没有应用任何转换项。"
            return false
        }
        const allowed = {}
        for (const option of bridge.operationOptions || [])
            allowed[String(option.id)] = true
        const selected = []
        for (let index = 0; index < operations.length; index++) {
            const operation = String(operations[index])
            if (!allowed[operation] || selected.indexOf(operation) >= 0) {
                statusText = "预设包含无效或重复的转换项；没有应用。"
                return false
            }
            selected.push(operation)
        }
        selectedTransformOperations = selected
        statusText = "已填入“" + String(presetName || presetId)
            + "”的转换选项；尚未读取或更改剪贴板。请主动读取后再单独预览。"
        return true
    }

    function importSnapshotToPrivateNote() {
        if (!bridge || !knowledgeBridge || !knowledgeBridge.enabled || !snapshotToken
                || transformPreviewToken.length > 0 || clearConfirmationToken.length > 0) {
            statusText = "需要有效的原始读取快照和已连接的私人闪记；没有导入内容。"
            return false
        }
        const captured = bridge.snapshotTextForPrivateImport(snapshotToken)
        if (!captured || !captured.success) {
            statusText = captured && captured.message ? String(captured.message) : "读取快照不可用；没有导入。"
            return false
        }
        if (!knowledgeBridge.importClipboardDraft(String(captured.text || ""))) {
            statusText = "私人闪记拒绝替换当前草稿；请先处理未保存或未核验状态。剪贴板快照仍在本页。"
            return false
        }
        const token = snapshotToken
        snapshotToken = ""
        bridge.discardSnapshot(token)
        displayedText = ""
        statusText = "已将本次显式读取内容放入私人闪记草稿；未写入数据库，请检查后单独确认保存。"
        navigate("personal-knowledge")
        return true
    }

    function setTransformOperation(operationId, checked) {
        var next = selectedTransformOperations.slice(0)
        var index = next.indexOf(operationId)
        if (checked && index < 0) next.push(operationId)
        if (!checked && index >= 0) next.splice(index, 1)
        selectedTransformOperations = next
        if (transformPreviewToken.length > 0) {
            if (bridge && bridge.cancelTransformPreview)
                bridge.cancelTransformPreview(transformPreviewToken)
            transformPreviewToken = ""
            statusText = "转换选择已变化；旧预览失效，没有写回剪贴板。"
        }
    }

    function previewTransform() {
        if (!bridge || !bridge.previewTransform || snapshotToken.length === 0) {
            statusText = "请先主动读取纯文本，再生成转换预览。"
            return false
        }
        const result = bridge.previewTransform(snapshotToken, selectedTransformOperations)
        if (!result || !result.success) {
            statusText = result && result.message ? String(result.message) : "转换预览失败；剪贴板未改变。"
            return false
        }
        displayedText = String(result.text || "")
        transformPreviewToken = String(result.preview_token || "")
        statusText = "转换预览（" + ProductText.byteSize(result.input_bytes || 0) + " → "
            + ProductText.byteSize(result.output_bytes || 0) + "）；尚未写回剪贴板。"
        return true
    }

    function confirmTransform() {
        if (!bridge || !bridge.confirmTransformPreview || transformPreviewToken.length === 0) {
            transformConfirmDialog.close()
            statusText = "转换预览已过期；没有写回剪贴板。"
            return false
        }
        const token = transformPreviewToken
        transformPreviewToken = ""
        const accepted = Boolean(bridge.confirmTransformPreview(token))
        transformConfirmDialog.close()
        statusText = bridge.status || (accepted
            ? "已确认写回；正在读取本地任务结果。"
            : "写回没有启动；请查看状态，系统不会自动重试。")
        snapshotToken = ""
        return accepted
    }

    function invalidateSnapshot() {
        cancelClearConfirmation()
        if (bridge && bridge.cancelTransformPreview && transformPreviewToken.length > 0)
            bridge.cancelTransformPreview(transformPreviewToken)
        transformPreviewToken = ""
        if (bridge && bridge.discardSnapshot && snapshotToken.length > 0)
            bridge.discardSnapshot(snapshotToken)
        snapshotToken = ""
    }

    function readExplicitly() {
        if (!bridge) {
            statusText = "剪贴板读取服务不可用；没有读取内容。"
            return false
        }
        invalidateSnapshot()
        const result = bridge.readText()
        if (result && result.success) {
            displayedText = String(result.text || "")
            snapshotToken = String(result.snapshot_token || "")
            transformPreviewToken = ""
            statusText = "已按本次点击读取纯文本（" + ProductText.byteSize(result.byte_count || 0)
                + "）；内容仅在当前页面内存显示。"
            return true
        }
        displayedText = ""
        snapshotToken = ""
        statusText = result && result.message ? String(result.message) : "未能安全读取剪贴板。"
        return false
    }

    function clearDisplayedText() {
        invalidateSnapshot()
        displayedText = ""
        statusText = "已清除本页显示；没有改动系统剪贴板。"
    }

    function copyPreview() {
        if (!bridge || !bridge.copyPreview || snapshotToken.length === 0) {
            statusText = "当前预览无法安全复制；请重新读取。"
            return false
        }
        const result = bridge.copyPreview(snapshotToken)
        snapshotToken = ""
        statusText = result && result.message ? String(result.message)
            : (result && result.success ? "已复制预览文本。" : "复制失败；请重新读取核验。")
        return Boolean(result && result.success)
    }

    function confirmClearClipboard() {
        if (!bridge || !bridge.clearClipboard || snapshotToken.length === 0
                || clearConfirmationToken.length === 0) {
            cancelClearConfirmation()
            clearClipboardDialog.close()
            statusText = "清空确认已过期；没有改动系统剪贴板。请重新读取。"
            return false
        }
        const snapshot = snapshotToken
        const confirmation = clearConfirmationToken
        clearConfirmationToken = ""
        const result = bridge.clearClipboard(snapshot, confirmation)
        snapshotToken = ""
        clearClipboardDialog.close()
        if (result && result.success) {
            displayedText = ""
            statusText = "已按确认清空本次读取且内容未变化的系统剪贴板文本。"
            return true
        }
        statusText = result && result.message ? String(result.message)
            : "未能确认剪贴板清空结果；请重新读取核验。"
        return false
    }

    function requestClearClipboard() {
        if (!bridge || !bridge.prepareClearClipboard || snapshotToken.length === 0) {
            statusText = "清空预览已过期；没有改动系统剪贴板。请重新读取。"
            return false
        }
        cancelClearConfirmation()
        const prepared = bridge.prepareClearClipboard(snapshotToken)
        if (!prepared || !prepared.success || !prepared.confirmation_token) {
            statusText = prepared && prepared.message ? String(prepared.message)
                : "无法准备本次清空确认；剪贴板未改变。"
            return false
        }
        clearConfirmationToken = String(prepared.confirmation_token)
        clearClipboardDialog.open()
        return true
    }

    function cancelClearConfirmation() {
        if (bridge && bridge.cancelClearClipboard && clearConfirmationToken.length > 0)
            bridge.cancelClearClipboard(clearConfirmationToken)
        clearConfirmationToken = ""
    }

    Component.onDestruction: invalidateSnapshot()

    ScrollView {
        objectName: "clipboardPageScroll"
        anchors.fill: parent
        clip: true
        contentWidth: availableWidth
        GridLayout {
            x: Theme.Metrics.pageInset(root.width)
            width: Math.max(0, parent.width - Theme.Metrics.pageInset(root.width) * 2)
            columns: root.width >= 960 ? 2 : 1
            rowSpacing: Theme.Palette.contentSpacing
            columnSpacing: Theme.Palette.contentSpacing
            RowLayout {
                Layout.fillWidth: true
                Layout.columnSpan: root.width >= 960 ? 2 : 1
                Layout.topMargin: Theme.Metrics.pageInset(root.width)
                Label { Layout.fillWidth: true; text: "剪贴板文本"; color: Theme.Palette.textPrimary; font.pixelSize: 24; font.weight: Font.DemiBold }
                ZDButton { objectName: "clipboardBackToFeatures"; text: "全部功能"; onClicked: root.navigate("all") }
            }
            StatusNotice {
                objectName: "clipboardPrivacyNotice"
                Layout.fillWidth: true
                Layout.columnSpan: root.width >= 960 ? 2 : 1
                warning: true
                text: "剪贴板不会自动读取或在后台监听。只有点击“读取一次”才会将不超过约 1 MB 的纯文本载入本页内存，不会保存到本地数据或日志。写回和清空前会核对当前内容；内容变化时拒绝覆盖，清空还需再次确认。"
            }
            SectionCard {
                Layout.alignment: Qt.AlignTop
                Layout.fillWidth: true
                title: "一次性读取"
                subtitle: "读取只由下方按钮显式触发。清除本页显示不会修改系统剪贴板。"
                Label { objectName: "clipboardReadStatus"; Layout.fillWidth: true; text: ProductText.statusMessage(root.statusText); color: Theme.Palette.infoText; wrapMode: Text.Wrap }
                ZDTextArea {
                    objectName: "clipboardTextContent"
                    Layout.fillWidth: true
                    Layout.preferredHeight: 240
                    readOnly: true
                    selectByMouse: true
                    textFormat: TextEdit.PlainText
                    wrapMode: TextEdit.Wrap
                    placeholderText: "尚未读取。"
                    text: root.displayedText
                }
                Flow {
                    Layout.fillWidth: true
                    spacing: 8
                    ZDButton { objectName: "readClipboardOnce"; text: "读取一次"; enabled: root.bridge !== null; highlighted: true; onClicked: root.readExplicitly() }
                    ZDButton { objectName: "copyClipboardPreview"; text: "复制预览文本"; enabled: Boolean(root.bridge && root.bridge.copyPreview && root.snapshotToken.length > 0); onClicked: root.copyPreview() }
                    ZDButton {
                        objectName: "importClipboardToPrivateNote"
                        text: "导入为闪记草稿"
                        enabled: Boolean(root.bridge && root.knowledgeBridge && root.knowledgeBridge.enabled
                            && root.snapshotToken.length > 0 && root.transformPreviewToken.length === 0
                            && root.clearConfirmationToken.length === 0)
                        onClicked: root.importSnapshotToPrivateNote()
                    }
                    ZDButton { objectName: "confirmClearClipboard"; text: "清空系统剪贴板…"; enabled: Boolean(root.bridge && root.bridge.prepareClearClipboard && root.snapshotToken.length > 0); onClicked: root.requestClearClipboard() }
                    ZDButton { objectName: "clearClipboardDisplay"; text: "清除本页显示"; enabled: root.displayedText.length > 0; onClicked: root.clearDisplayedText() }
                }
            }
            SectionCard {
                Layout.alignment: Qt.AlignTop
                Layout.fillWidth: true
                title: "本地文本转换"
                subtitle: "只处理上方这次主动读取的纯文本；选择顺序按固定服务规则执行。预览不会写回，确认时会再次核对剪贴板快照。"
                Flow {
                    Layout.fillWidth: true
                    spacing: 8
                    Repeater {
                        model: root.bridge && root.bridge.transformEnabled
                            ? root.bridge.operationOptions : []
                        delegate: ZDCheckBox {
                            required property var modelData
                            objectName: "clipboardTransform_" + modelData.id
                            text: modelData.label
                            checked: root.selectedTransformOperations.indexOf(modelData.id) >= 0
                            onToggled: root.setTransformOperation(modelData.id, checked)
                        }
                    }
                }
                Flow {
                    Layout.fillWidth: true
                    spacing: 8
                    ZDButton {
                        objectName: "previewClipboardTransform"
                        text: "生成转换预览"
                        enabled: Boolean(root.bridge && root.bridge.transformEnabled && root.snapshotToken.length > 0)
                        highlighted: true
                        onClicked: root.previewTransform()
                    }
                    ZDButton {
                        objectName: "confirmClipboardTransform"
                        text: "确认写回转换结果…"
                        enabled: root.transformPreviewToken.length > 0
                        onClicked: transformConfirmDialog.open()
                    }
                    ZDButton {
                        objectName: "cancelClipboardTransform"
                        text: "取消转换预览"
                        enabled: root.transformPreviewToken.length > 0
                        onClicked: {
                            if (root.bridge && root.bridge.cancelTransformPreview)
                                root.bridge.cancelTransformPreview(root.transformPreviewToken)
                            root.transformPreviewToken = ""
                            root.statusText = "已取消转换预览；剪贴板未改变。"
                        }
                    }
                }
                Label {
                    objectName: "clipboardTransformStatus"
                    Layout.fillWidth: true
                    text: ProductText.statusMessage(root.bridge && root.bridge.status ? String(root.bridge.status) : root.statusText)
                    color: Theme.Palette.infoText
                    wrapMode: Text.Wrap
                }
            }
            Item { Layout.preferredHeight: 16 }
        }
    }

    ZDDialog {
        id: clearClipboardDialog
        objectName: "clearClipboardDialog"
        modal: true
        focus: true
        title: "确认清空系统剪贴板"
        width: Math.min(root.width - 40, 500)
        anchors.centerIn: Overlay.overlay
        standardButtons: Dialog.NoButton
        onClosed: root.cancelClearConfirmation()
        contentItem: ColumnLayout {
            Label {
                objectName: "clearClipboardScopeNotice"
                Layout.fillWidth: true
                text: "确认后将仅清空上次读取的纯文本。若剪贴板内容已变化，系统会拒绝覆盖；其他非文本剪贴板内容不会被本功能读取或改动。"
                color: Theme.Palette.warningText
                wrapMode: Text.Wrap
            }
        }
        footer: RowLayout {
            ZDButton { objectName: "cancelClearClipboard"; text: "取消"; onClicked: { root.cancelClearConfirmation(); clearClipboardDialog.close() } }
            Item { Layout.fillWidth: true }
            ZDButton { objectName: "applyClearClipboard"; text: "确认清空"; highlighted: true; onClicked: root.confirmClearClipboard() }
        }
    }

    ZDDialog {
        id: transformConfirmDialog
        objectName: "clipboardTransformConfirmation"
        modal: true
        focus: true
        title: "确认写回转换结果"
        width: Math.min(root.width - 40, 520)
        anchors.centerIn: Overlay.overlay
        standardButtons: Dialog.NoButton
        contentItem: Label {
            objectName: "clipboardTransformConfirmationNotice"
            width: parent.width
            wrapMode: Text.Wrap
            color: Theme.Palette.warningText
            text: "确认后将用预览文本替换剪贴板内容。写入前会再次核对原内容未变化；任务记录只保存操作名称与字节数，不保存正文。"
        }
        footer: RowLayout {
            ZDButton { objectName: "cancelClipboardTransformConfirmation"; text: "返回修改"; onClicked: transformConfirmDialog.close() }
            Item { Layout.fillWidth: true }
            ZDButton { objectName: "applyClipboardTransform"; text: "确认写回"; highlighted: true; onClicked: root.confirmTransform() }
        }
    }
}
