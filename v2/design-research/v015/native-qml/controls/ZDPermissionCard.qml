import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Rectangle {
    id: root
    property string title: ""
    property string detail: ""
    property string stateText: "需要确认"
    property bool allowed: false
    implicitHeight: 94
    radius: Tokens.panelRadius
    color: Tokens.surface
    border.width: 1
    border.color: Tokens.border
    Accessible.name: title + "；" + stateText
    Accessible.description: detail

    Row {
        anchors.fill: parent
        anchors.margins: 16
        spacing: 13
        Rectangle {
            width: 36; height: 36; radius: 12
            color: root.allowed ? Tokens.successSurface : Tokens.warningSurface
            Text { anchors.centerIn: parent; text: root.allowed ? "✓" : "!"; color: root.allowed ? Tokens.success : Tokens.warning; font.bold: true; font.pixelSize: 18 }
        }
        Column {
            width: root.width - 91
            spacing: 4
            RowLayout {
                width: parent.width
                Text { Layout.fillWidth: true; text: root.title; color: Tokens.ink; font.family: Tokens.fontFamily; font.pixelSize: Tokens.fontBody; font.weight: Font.DemiBold; elide: Text.ElideRight }
                Text { text: root.stateText; color: root.allowed ? Tokens.success : Tokens.warning; font.family: Tokens.fontFamily; font.pixelSize: Tokens.fontSecondary; font.weight: Font.DemiBold }
            }
            Text { text: root.detail; color: Tokens.mutedInk; font.family: Tokens.fontFamily; font.pixelSize: Tokens.fontSecondary; wrapMode: Text.WordWrap; width: parent.width }
        }
    }
}
