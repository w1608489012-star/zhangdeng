import QtQuick
import QtQuick.Controls

CheckBox {
    id: control
    spacing: 9
    font.family: Tokens.fontFamily
    font.pixelSize: Tokens.fontBody
    Accessible.description: "空格键切换"
    contentItem: Text {
        text: control.text
        font: control.font
        color: control.enabled ? Tokens.ink : Tokens.mutedInk
        verticalAlignment: Text.AlignVCenter
        leftPadding: control.indicator.width + control.spacing
    }
    indicator: Rectangle {
        implicitWidth: 20
        implicitHeight: 20
        x: control.leftPadding
        y: parent.height / 2 - height / 2
        radius: 5
        color: control.checked ? Tokens.primary : Tokens.surface
        border.width: control.visualFocus ? 2 : 1
        border.color: control.visualFocus ? Tokens.focus : (control.checked ? Tokens.primary : Tokens.border)
        Text {
            anchors.centerIn: parent
            text: control.checked ? "✓" : ""
            color: Tokens.onPrimary
            font.pixelSize: 14
            font.bold: true
        }
    }
}
