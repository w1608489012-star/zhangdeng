import QtQuick
import QtQuick.Controls
import "../theme" as Theme

TabButton {
    id: control
    implicitHeight: Theme.Palette.controlHeight
    leftPadding: 13
    rightPadding: 13
    font.family: Theme.Palette.fontFamily
    font.pixelSize: Theme.Palette.fontBody
    contentItem: Text {
        text: control.text
        color: control.checked ? Theme.Palette.textPrimary : Theme.Palette.textSecondary
        font.family: control.font.family
        font.pixelSize: Theme.Palette.fontSecondary
        font.weight: control.checked ? Font.DemiBold : Font.Medium
        verticalAlignment: Text.AlignVCenter
        horizontalAlignment: Text.AlignHCenter
    }
    background: Rectangle {
        radius: Theme.Palette.controlRadius
        color: control.checked ? Theme.Palette.surface : (control.hovered ? Theme.Palette.surfaceHover : "transparent")
        border.width: control.visualFocus ? 2 : (control.checked ? 1 : 0)
        border.color: control.visualFocus ? Theme.Palette.focus : Theme.Palette.border
        Rectangle {
            visible: control.checked
            width: 3
            height: parent.height - 14
            radius: 2
            color: Theme.Palette.primary
            anchors.left: parent.left
            anchors.leftMargin: 3
            anchors.verticalCenter: parent.verticalCenter
        }
    }
}
