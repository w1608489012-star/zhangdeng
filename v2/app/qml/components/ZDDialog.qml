import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../theme" as Theme

Dialog {
    id: control
    padding: 0
    topPadding: 14
    bottomPadding: 14
    leftPadding: Theme.Metrics.dialogInset
    rightPadding: Theme.Metrics.dialogInset
    modal: true

    header: Item {
        visible: control.title.length > 0
        implicitHeight: visible ? 56 : 0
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
            anchors.leftMargin: Theme.Metrics.dialogInset
            anchors.rightMargin: Theme.Metrics.dialogInset
            text: control.title
            color: Theme.Palette.textPrimary
            font.family: Theme.Palette.fontFamily
            font.pixelSize: Theme.Metrics.sectionTitle
            font.weight: Font.DemiBold
            verticalAlignment: Text.AlignVCenter
            elide: Text.ElideRight
        }
    }

    background: Rectangle {
        color: Theme.Palette.surface
        radius: Theme.Metrics.dialogRadius
        border.color: Theme.Palette.border
        border.width: 1
    }
}
