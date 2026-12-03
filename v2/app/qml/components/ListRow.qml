import QtQuick
import QtQuick.Layouts
import "../theme" as Theme

Rectangle {
    id: root
    default property alias content: row.data
    property bool selected: false
    property bool interactive: false
    property bool compact: Theme.Palette.compactDensity
    implicitHeight: Math.max(compact ? 40 : 48, row.implicitHeight + (compact ? 12 : 16))
    radius: Theme.Palette.rowRadius
    color: selected ? Theme.Palette.surfaceAccentSoft
         : interactive ? Theme.Palette.surfaceHover : "transparent"
    border.width: selected ? 1 : 0
    border.color: Theme.Palette.borderAccent

    RowLayout {
        id: row
        anchors.fill: parent
        anchors.leftMargin: compact ? 10 : 12
        anchors.rightMargin: compact ? 10 : 12
        anchors.topMargin: compact ? 6 : 8
        anchors.bottomMargin: compact ? 6 : 8
        spacing: compact ? 8 : 12
    }
}
