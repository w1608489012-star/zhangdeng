import QtQuick
import QtQuick.Controls

Rectangle {
    id: root
    property string tone: "info" // info, success, warning, danger
    property string title: ""
    property string detail: ""
    property string symbol: tone === "success" ? "✓" : (tone === "warning" ? "!" : (tone === "danger" ? "×" : "i"))
    property color ink: tone === "success" ? Tokens.success : (tone === "warning" ? Tokens.warning : (tone === "danger" ? Tokens.danger : Tokens.info))
    property color wash: tone === "success" ? Tokens.successSurface : (tone === "warning" ? Tokens.warningSurface : (tone === "danger" ? Tokens.dangerSurface : Tokens.infoSurface))
    implicitHeight: content.implicitHeight + 22
    radius: 12
    color: wash
    border.color: Qt.darker(wash, Tokens.night ? 1.15 : 1.05)
    border.width: 1
    Accessible.name: title + (detail.length ? ". " + detail : "")
    Accessible.description: "状态：" + tone

    Row {
        id: content
        anchors.fill: parent
        anchors.margins: 11
        spacing: 10
        Rectangle {
            width: 25; height: 25; radius: 9
            color: root.ink
            anchors.top: parent.top
            Text { anchors.centerIn: parent; text: root.symbol; color: Tokens.surface; font.bold: true; font.pixelSize: 15 }
        }
        Column {
            width: root.width - 63
            spacing: 2
            Text { text: root.title; color: root.ink; font.family: Tokens.fontFamily; font.pixelSize: Tokens.fontBody; font.weight: Font.DemiBold; wrapMode: Text.WordWrap; width: parent.width }
            Text { text: root.detail; visible: text.length > 0; color: Tokens.ink; font.family: Tokens.fontFamily; font.pixelSize: Tokens.fontSecondary; wrapMode: Text.WordWrap; width: parent.width }
        }
    }
}
