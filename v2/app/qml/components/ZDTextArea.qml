import QtQuick
import QtQuick.Controls
import "../theme" as Theme

TextArea {
    id: control
    property bool invalid: false
    property string helpText: ""
    property string errorText: ""
    color: Theme.Palette.ink
    placeholderTextColor: Theme.Palette.textPlaceholder
    selectionColor: Theme.Palette.primary
    selectedTextColor: Theme.Palette.primaryText
    font.family: Theme.Palette.fontFamily
    font.pixelSize: Theme.Palette.fontBody
    padding: 11
    Accessible.description: invalid ? errorText : helpText

    background: Rectangle {
        radius: Theme.Palette.controlRadius
        color: control.enabled ? Theme.Palette.surface : Theme.Palette.surfaceRaised
        border.width: control.activeFocus ? 2 : 1
        border.color: control.invalid ? Theme.Palette.danger
            : (control.activeFocus ? Theme.Palette.focus : Theme.Palette.controlBorder)
    }
}
