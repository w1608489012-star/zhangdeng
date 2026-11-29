import QtQuick
import QtQuick.Controls

TabButton {
    id: control
    implicitHeight: Tokens.controlHeight
    leftPadding: 13
    rightPadding: 13
    font.family: Tokens.fontFamily
    font.pixelSize: Tokens.fontBody
    contentItem: Text {
        text: control.text
        color: control.checked ? Tokens.ink : Tokens.mutedInk
        font.family: control.font.family
        font.pixelSize: control.font.pixelSize
        font.weight: control.checked ? Font.DemiBold : Font.Medium
        verticalAlignment: Text.AlignVCenter
        horizontalAlignment: Text.AlignHCenter
    }
    background: Rectangle {
        radius: 9
        color: control.checked ? Tokens.surface : (control.hovered ? Tokens.surfaceRaised : "transparent")
        border.width: control.visualFocus ? 2 : (control.checked ? 1 : 0)
        border.color: control.visualFocus ? Tokens.focus : Tokens.border
    }
}
