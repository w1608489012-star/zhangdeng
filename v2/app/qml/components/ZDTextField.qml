import QtQuick
import QtQuick.Controls
import "../theme" as Theme

TextField {
    id: control
    property bool invalid: false
    property string helpText: ""
    property string errorText: ""
    property string accessibleLabel: ""
    implicitHeight: Theme.Metrics.fieldHeight(Theme.Palette.compactDensity)
    leftPadding: 12
    rightPadding: 12
    topPadding: 0
    bottomPadding: 0
    color: Theme.Palette.ink
    placeholderTextColor: Theme.Palette.textPlaceholder
    selectionColor: Theme.Palette.primary
    selectedTextColor: Theme.Palette.primaryText
    font.family: Theme.Palette.fontFamily
    font.pixelSize: Theme.Metrics.bodyText
    Accessible.description: invalid ? errorText : helpText
    Accessible.name: accessibleLabel.length ? accessibleLabel : placeholderText

    background: Rectangle {
        radius: Theme.Palette.controlRadius
        color: Theme.Palette.surface
        border.width: control.visualFocus ? 2 : 1
        border.color: control.invalid ? Theme.Palette.danger : (control.visualFocus ? Theme.Palette.focus : Theme.Palette.border)
    }
}
