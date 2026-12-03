import QtQuick
import QtQuick.Layouts
import "../theme" as Theme

Rectangle {
    id: root
    default property alias content: row.data
    property bool fixed: false
    implicitHeight: row.implicitHeight + (Theme.Palette.compactDensity ? 12 : 16)
    color: Theme.Palette.surface
    border.color: Theme.Palette.divider
    border.width: 1
    radius: Theme.Palette.controlRadius

    RowLayout {
        id: row
        anchors.fill: parent
        anchors.leftMargin: Theme.Palette.compactDensity ? 10 : 12
        anchors.rightMargin: Theme.Palette.compactDensity ? 10 : 12
        anchors.topMargin: Theme.Palette.compactDensity ? 6 : 8
        anchors.bottomMargin: Theme.Palette.compactDensity ? 6 : 8
        spacing: Theme.Palette.compactDensity ? 6 : 8
    }
}
