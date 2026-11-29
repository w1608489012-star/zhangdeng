import QtQuick
import QtQuick.Controls
import "../theme" as Theme

ScrollBar {
    id: control
    policy: ScrollBar.AsNeeded
    width: 10
    contentItem: Rectangle {
        implicitWidth: 4
        radius: 4
        color: control.pressed ? Theme.Palette.primary : (control.hovered ? Theme.Palette.mutedInk : Qt.alpha(Theme.Palette.mutedInk, 0.55))
        opacity: control.active ? 1 : 0.56
    }
}
