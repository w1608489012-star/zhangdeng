import QtQuick
import QtQuick.Controls
import "../theme" as Theme

Rectangle {
    id: root
    property string tone: "info" // info, success, warning, danger
    property string title: ""
    property string detail: ""
    property color ink: tone === "success" ? Theme.Palette.success : (tone === "warning" ? Theme.Palette.warning : (tone === "danger" ? Theme.Palette.danger : Theme.Palette.info))
    property color wash: tone === "success" ? Theme.Palette.successSurface : (tone === "warning" ? Theme.Palette.warningSurface : (tone === "danger" ? Theme.Palette.dangerSurface : Theme.Palette.infoSurface))
    implicitHeight: content.implicitHeight + 22
    radius: 12
    color: wash
    border.color: Qt.darker(wash, Theme.Palette.night ? 1.15 : 1.05)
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
            ZDIcon {
                anchors.centerIn: parent
                width: 16
                height: 16
                name: root.tone === "success" ? "check" : (root.tone === "warning" ? "alert" : (root.tone === "danger" ? "error" : "info"))
                ink: root.tone === "warning" ? Theme.Palette.warningSurface : Theme.Palette.surface
            }
        }
        Column {
            width: root.width - 63
            spacing: 2
            Text { text: root.title; color: root.ink; font.family: Theme.Palette.fontFamily; font.pixelSize: Theme.Palette.fontBody; font.weight: Font.DemiBold; wrapMode: Text.WordWrap; width: parent.width }
            Text { text: root.detail; visible: text.length > 0; color: Theme.Palette.ink; font.family: Theme.Palette.fontFamily; font.pixelSize: Theme.Palette.fontSecondary; wrapMode: Text.WordWrap; width: parent.width }
        }
    }
}
