import QtQuick
import QtQuick.Controls
import "../theme" as Theme

CheckBox {
    id: control
    spacing: 9
    font.family: Theme.Palette.fontFamily
    font.pixelSize: Theme.Palette.fontBody
    Accessible.name: control.text
    Accessible.description: "空格键切换"
    contentItem: Text {
        text: control.text
        font: control.font
        color: control.enabled ? Theme.Palette.ink : Theme.Palette.mutedInk
        verticalAlignment: Text.AlignVCenter
        leftPadding: control.indicator.width + control.spacing
    }
    indicator: Rectangle {
        implicitWidth: 20
        implicitHeight: 20
        x: control.leftPadding
        y: parent.height / 2 - height / 2
        radius: 5
        color: control.checked ? Theme.Palette.primary : Theme.Palette.surface
        border.width: control.visualFocus ? 2 : 1
        border.color: control.visualFocus ? Theme.Palette.focus : (control.checked ? Theme.Palette.primary : Theme.Palette.border)
        ZDIcon { anchors.centerIn: parent; name: "check"; ink: Theme.Palette.primaryText; width: 14; height: 14; visible: control.checked }
    }
}
