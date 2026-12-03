import QtQuick
import QtQuick.Layouts
import "../theme" as Theme

Rectangle {
    id: root
    default property alias content: row.data
    property bool fixed: false
    implicitHeight: fixed ? 56 : row.implicitHeight + (Theme.Palette.compactDensity ? 12 : 16)
    color: Theme.Palette.surface
    border.color: Theme.Palette.divider
    border.width: fixed ? 0 : 1
    radius: fixed ? 0 : Theme.Palette.controlRadius

    RowLayout {
        id: row
        anchors.fill: parent
        anchors.leftMargin: Theme.Palette.compactDensity ? 12 : 20
        anchors.rightMargin: Theme.Palette.compactDensity ? 12 : 20
        anchors.topMargin: fixed ? 8 : (Theme.Palette.compactDensity ? 6 : 8)
        anchors.bottomMargin: fixed ? 8 : (Theme.Palette.compactDensity ? 6 : 8)
        spacing: Theme.Palette.compactDensity ? 6 : 8
    }
}
