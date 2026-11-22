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
    property string statusText: "尚未读取剪贴板。"
    readonly property var bridge: typeof clipboardReader !== "undefined" ? clipboardReader : null

    function readExplicitly() {
        if (!bridge) {
            statusText = "剪贴板读取服务不可用；没有读取内容。"
            return false
        }
        const result = bridge.readText()
        if (result && result.success) {
            displayedText = String(result.text || "")
            statusText = "已按本次点击读取纯文本（" + Number(result.byte_count || 0) + " 字节）；内容仅在当前页面内存显示。"
            return true
        }
        statusText = result && result.message ? String(result.message) : "未能安全读取剪贴板。"
        return false
    }
    function clearDisplayedText() {
        displayedText = ""
        statusText = "已清除本页显示；没有改动系统剪贴板。"
    }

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
                text: "剪贴板不会自动读取或持续监听。只有点击“读取一次”才会将受限纯文本放入本页内存；本页不会写回系统剪贴板、任务、审计或诊断日志。请勿在验收时读取真实私人内容。"
            }
            SectionCard {
                Layout.fillWidth: true
                Layout.leftMargin: Theme.Palette.pageMargin
                Layout.rightMargin: Theme.Palette.pageMargin
                title: "一次性读取"
                subtitle: "读取只由下方按钮显式触发。清除显示不会修改系统剪贴板。"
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
                    Button { objectName: "clearClipboardDisplay"; text: "清除本页显示"; enabled: root.displayedText.length > 0; onClicked: root.clearDisplayedText() }
                }
            }
            Item { Layout.preferredHeight: 16 }
        }
    }
}
