import QtQuick
import QtQuick.Layouts
import "../theme" as Theme

Rectangle {
    id: root
    default property alias content: row.data
    property int leadingGap: 8
    implicitHeight: Math.max(48, row.implicitHeight + 24)
    color: "transparent"
    border.width: 0

    RowLayout {
        id: row
        anchors.fill: parent
        anchors.leftMargin: Theme.Metrics.space2
        anchors.rightMargin: Theme.Metrics.space2
        anchors.topMargin: 10
        anchors.bottomMargin: 10
        spacing: root.leadingGap
    }
}
