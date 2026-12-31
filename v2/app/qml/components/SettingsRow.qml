import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../theme" as Theme

Rectangle {
    id: root
    property string title: ""
    property string description: ""
    property string statusText: ""
    property color statusColor: Theme.Palette.textMuted
    property int controlWidth: 205
    default property alias controls: actionColumn.data

    Layout.fillWidth: true
    implicitHeight: row.implicitHeight + (Theme.Palette.compactDensity ? 12 : 14)
    color: "transparent"
    border.width: 0

    RowLayout {
        id: row
        anchors.fill: parent
        anchors.leftMargin: Theme.Palette.compactDensity ? 8 : 10
        anchors.rightMargin: Theme.Palette.compactDensity ? 8 : 10
        anchors.topMargin: Theme.Palette.compactDensity ? 6 : 7
        anchors.bottomMargin: Theme.Palette.compactDensity ? 6 : 7
        spacing: Theme.Palette.compactDensity ? 8 : 14

        ColumnLayout {
            Layout.fillWidth: true
            Layout.minimumWidth: 150
            spacing: Theme.Palette.compactDensity ? 2 : 4
            Label {
                text: root.title
                color: Theme.Palette.textPrimary
                font.pixelSize: Theme.Palette.compactDensity ? 13 : 14
                font.weight: Font.DemiBold
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
            Label {
                text: root.description
                color: Theme.Palette.textMuted
                font.pixelSize: Theme.Palette.compactDensity ? 11 : 12
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
            Label {
                visible: root.statusText.length > 0
                text: root.statusText
                color: root.statusColor
                font.pixelSize: 11
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
        }

        ColumnLayout {
            id: actionColumn
            Layout.preferredWidth: root.controlWidth
            Layout.minimumWidth: Math.min(root.controlWidth, 132)
            Layout.alignment: Qt.AlignVCenter
            spacing: 5
        }
    }
    Rectangle {
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        height: 1
        color: Theme.Palette.divider
    }
}
