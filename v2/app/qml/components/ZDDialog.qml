import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../theme" as Theme

Dialog {
    id: control
    padding: 20
    topPadding: 0
    bottomPadding: 18
    leftPadding: 20
    rightPadding: 20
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
        color: Theme.Palette.surface
        radius: Theme.Palette.dialogRadius
        border.color: Theme.Palette.border
        border.width: 1
    }
}
