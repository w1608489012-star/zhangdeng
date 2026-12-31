import QtQuick
import "../theme" as Theme

Rectangle {
    id: root
    property bool raised: false
    property bool selected: false
    radius: Theme.Palette.panelRadius
    color: raised ? Theme.Palette.surfaceRaised : Theme.Palette.surface
    border.width: selected ? 2 : 1
    border.color: selected ? Theme.Palette.primary : Theme.Palette.border
}
