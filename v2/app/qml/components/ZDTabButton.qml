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
    Accessible.name: control.text
    contentItem: Text {
        text: control.text
        color: control.checked ? Theme.Palette.ink : Theme.Palette.mutedInk
        font.family: control.font.family
        font.pixelSize: control.font.pixelSize
        font.weight: control.checked ? Font.DemiBold : Font.Medium
        verticalAlignment: Text.AlignVCenter
        horizontalAlignment: Text.AlignHCenter
    }
    background: Rectangle {
        radius: 9
        color: control.checked ? Theme.Palette.surface : (control.hovered ? Theme.Palette.surfaceRaised : "transparent")
        border.width: control.visualFocus ? 2 : (control.checked ? 1 : 0)
        border.color: control.visualFocus ? Theme.Palette.focus : Theme.Palette.border
    }
}
