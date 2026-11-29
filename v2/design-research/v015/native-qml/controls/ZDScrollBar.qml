import QtQuick
import QtQuick.Controls

ScrollBar {
    id: control
    policy: ScrollBar.AsNeeded
    width: 10
    contentItem: Rectangle {
        implicitWidth: 4
        radius: 4
        color: control.pressed ? Tokens.primary : (control.hovered ? Tokens.mutedInk : Qt.alpha(Tokens.mutedInk, 0.55))
        opacity: control.active ? 1 : 0.56
    }
}
