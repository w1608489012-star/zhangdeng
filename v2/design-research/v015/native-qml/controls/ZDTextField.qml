import QtQuick
import QtQuick.Controls

TextField {
    id: control
    property bool invalid: false
    property string helpText: ""
    property string errorText: ""
    implicitHeight: Tokens.controlHeight
    leftPadding: 13
    rightPadding: 13
    topPadding: 0
    bottomPadding: 0
    color: Tokens.ink
    selectionColor: Tokens.primary
    selectedTextColor: Tokens.primaryText
    font.family: Tokens.fontFamily
    font.pixelSize: Tokens.fontBody
    Accessible.description: invalid ? errorText : helpText

    background: Rectangle {
        radius: Tokens.controlRadius
        color: Tokens.surface
        border.width: control.visualFocus ? 2 : 1
        border.color: control.invalid ? Tokens.danger : (control.visualFocus ? Tokens.focus : Tokens.border)
    }
}
