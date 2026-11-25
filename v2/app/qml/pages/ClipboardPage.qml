import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../theme" as Theme

Item {
    id: root
    objectName: "clipboardTextPage"
    signal navigate(string route)
    property string displayedText: ""
    property string snapshotToken: ""
    property string statusText: "尚未读取剪贴板。"
    readonly property var bridge: typeof clipboardReader !== "undefined" ? clipboardReader : null

    function invalidateSnapshot() {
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
            statusText = "已按本次点击读取纯文本（" + Number(result.byte_count || 0)
                + " 字节）；内容仅在当前页面内存显示。"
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
        if (!bridge || !bridge.clearClipboard || snapshotToken.length === 0) {
            clearClipboardDialog.close()
            statusText = "清空确认已过期；没有改动系统剪贴板。请重新读取。"
            return false
        }
        const result = bridge.clearClipboard(snapshotToken)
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

    Component.onDestruction: invalidateSnapshot()

    ScrollView {
        objectName: "clipboardPageScroll"
        anchors.fill: parent
        clip: true
        contentWidth: availableWidth
        ColumnLayout {
            width: parent.width
            spacing: Theme.Palette.contentSpacing
            RowLayout {
                Layout.fillWidth: true
                Layout.leftMargin: Theme.Palette.pageMargin
                Layout.rightMargin: Theme.Palette.pageMargin
                Layout.topMargin: Theme.Palette.pageMargin
                Label { Layout.fillWidth: true; text: "剪贴板文本"; color: Theme.Palette.textPrimary; font.pixelSize: 24; font.weight: Font.DemiBold }
                Button { objectName: "clipboardBackToFeatures"; text: "全部功能"; onClicked: root.navigate("all") }
            }
            StatusNotice {
                objectName: "clipboardPrivacyNotice"
                Layout.fillWidth: true
                Layout.leftMargin: Theme.Palette.pageMargin
                Layout.rightMargin: Theme.Palette.pageMargin
                warning: true
                text: "剪贴板不会自动读取或持续监听。只有点击“读取一次”才会将不超过 1,000,000 字节的纯文本放入本页内存。复制和清空要求使用未过期快照；清空需二次确认，内容变化时会拒绝覆盖。不会保存正文到掌灯数据或日志。请勿在验收时读取真实私人内容。"
            }
            SectionCard {
                Layout.fillWidth: true
                Layout.leftMargin: Theme.Palette.pageMargin
                Layout.rightMargin: Theme.Palette.pageMargin
                title: "一次性读取"
                subtitle: "读取只由下方按钮显式触发。清除本页显示不会修改系统剪贴板。"
                Label { objectName: "clipboardReadStatus"; Layout.fillWidth: true; text: root.statusText; color: Theme.Palette.infoText; wrapMode: Text.Wrap }
                TextArea {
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
                    Button { objectName: "readClipboardOnce"; text: "读取一次"; enabled: root.bridge !== null; highlighted: true; onClicked: root.readExplicitly() }
                    Button { objectName: "copyClipboardPreview"; text: "复制预览文本"; enabled: Boolean(root.bridge && root.bridge.copyPreview && root.snapshotToken.length > 0); onClicked: root.copyPreview() }
                    Button { objectName: "confirmClearClipboard"; text: "清空系统剪贴板…"; enabled: Boolean(root.bridge && root.bridge.clearClipboard && root.snapshotToken.length > 0); onClicked: clearClipboardDialog.open() }
                    Button { objectName: "clearClipboardDisplay"; text: "清除本页显示"; enabled: root.displayedText.length > 0; onClicked: root.clearDisplayedText() }
                }
            }
            Item { Layout.preferredHeight: 16 }
        }
    }

    Dialog {
        id: clearClipboardDialog
        objectName: "clearClipboardDialog"
        modal: true
        focus: true
        title: "确认清空系统剪贴板"
        width: Math.min(root.width - 40, 500)
        anchors.centerIn: Overlay.overlay
        standardButtons: Dialog.NoButton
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
            Button { objectName: "cancelClearClipboard"; text: "取消"; onClicked: clearClipboardDialog.close() }
            Item { Layout.fillWidth: true }
            Button { objectName: "applyClearClipboard"; text: "确认清空"; highlighted: true; onClicked: root.confirmClearClipboard() }
        }
    }
}

