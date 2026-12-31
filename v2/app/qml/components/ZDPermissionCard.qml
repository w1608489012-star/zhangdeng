import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../theme" as Theme

Rectangle {
    id: root
    property string title: ""
    property string detail: ""
    property string stateText: "需要确认"
    property bool allowed: false
    implicitHeight: 94
    radius: Theme.Palette.panelRadius
    color: Theme.Palette.surface
    border.width: 1
    border.color: Theme.Palette.border
    Accessible.name: title + "；" + stateText
    Accessible.description: detail

    Row {
        anchors.fill: parent
        anchors.margins: 16
        spacing: 13
        Rectangle {
            width: 36; height: 36; radius: 12
            color: root.allowed ? Theme.Palette.successSurface : Theme.Palette.warningSurface
            ZDIcon {
                anchors.centerIn: parent
                width: 18
                height: 18
                name: root.allowed ? "check" : "alert"
                ink: root.allowed ? Theme.Palette.success : Theme.Palette.warning
            }
        }
        Column {
            width: root.width - 91
            spacing: 4
            RowLayout {
                width: parent.width
                Text { Layout.fillWidth: true; text: root.title; color: Theme.Palette.ink; font.family: Theme.Palette.fontFamily; font.pixelSize: Theme.Palette.fontBody; font.weight: Font.DemiBold; elide: Text.ElideRight }
                Text { text: root.stateText; color: root.allowed ? Theme.Palette.success : Theme.Palette.warning; font.family: Theme.Palette.fontFamily; font.pixelSize: Theme.Palette.fontSecondary; font.weight: Font.DemiBold }
            }
            Text { text: root.detail; color: Theme.Palette.mutedInk; font.family: Theme.Palette.fontFamily; font.pixelSize: Theme.Palette.fontSecondary; wrapMode: Text.WordWrap; width: parent.width }
        }
    }
}
