import QtQuick
import QtQuick.Controls
import "../theme" as Theme

TabBar {
    id: control
    padding: 4
    spacing: 4
    implicitHeight: Theme.Palette.controlHeight + 8

    background: Rectangle {
        radius: 11
        color: Theme.Palette.surfaceRaised
        border.color: Theme.Palette.border
        border.width: 1
    }
}
