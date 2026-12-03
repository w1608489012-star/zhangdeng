import QtQuick
import QtQuick.Controls
import "../theme" as Theme

Dialog {
    id: control
    padding: 20
    topPadding: 16
    bottomPadding: 16
    leftPadding: 20
    rightPadding: 20
    spacing: 12
    modal: true

    header: Item {
        visible: control.title.length > 0
        implicitHeight: visible ? 58 : 0
        Rectangle {
            anchors.fill: parent
            color: "transparent"
            Rectangle {
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.bottom: parent.bottom
                height: 1
                color: Theme.Palette.divider
            }
        }
        Label {
            anchors.fill: parent
            anchors.leftMargin: 20
            anchors.rightMargin: 20
            text: control.title
            color: Theme.Palette.textPrimary
            font.family: Theme.Palette.fontFamily
            font.pixelSize: Theme.Palette.fontSection
            font.weight: Font.DemiBold
            verticalAlignment: Text.AlignVCenter
            elide: Text.ElideRight
        }
    }

    background: Rectangle {
        color: "transparent"
        radius: Theme.Palette.dialogRadius
        Rectangle {
            x: 0
            y: 4
            width: parent.width
            height: parent.height
            radius: parent.radius
            color: Qt.alpha(Theme.Palette.ink, 0.12)
        }
        Rectangle {
            anchors.fill: parent
            radius: parent.radius
            color: Theme.Palette.surface
            border.color: Theme.Palette.border
            border.width: 1
        }
    }
}
