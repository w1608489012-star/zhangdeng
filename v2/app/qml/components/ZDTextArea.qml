import QtQuick
import QtQuick.Controls
import "../theme" as Theme

TextArea {
    id: control
    property bool invalid: false
    property string helpText: ""
    property string errorText: ""
    property string accessibleLabel: ""
    property int minimumTextHeight: 96
    implicitHeight: Math.max(minimumTextHeight, contentHeight + topPadding + bottomPadding)
    padding: 12
    clip: true
    wrapMode: TextEdit.Wrap
    color: Theme.Palette.ink
    placeholderTextColor: Theme.Palette.textPlaceholder
    selectionColor: Theme.Palette.primary
    selectedTextColor: Theme.Palette.primaryText
    font.family: Theme.Palette.fontFamily
    font.pixelSize: Theme.Metrics.bodyText
    Accessible.description: invalid ? errorText : helpText
    Accessible.name: accessibleLabel.length ? accessibleLabel : placeholderText

    background: Rectangle {
        radius: Theme.Metrics.controlRadius
        color: Theme.Palette.surface
        border.width: control.visualFocus ? 2 : 1
        border.color: control.invalid ? Theme.Palette.danger
                       : control.visualFocus ? Theme.Palette.focus : Theme.Palette.border
    }
}
