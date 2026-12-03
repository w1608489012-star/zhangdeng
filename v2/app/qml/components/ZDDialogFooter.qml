import QtQuick
import QtQuick.Layouts
import "../theme" as Theme

Rectangle {
    id: root
    default property alias content: row.data
    property int leadingGap: 8
    implicitHeight: row.implicitHeight + 16
    color: "transparent"
    border.width: 0

    RowLayout {
        id: row
        anchors.fill: parent
        anchors.leftMargin: Theme.Metrics.space1
        anchors.rightMargin: Theme.Metrics.space1
        anchors.topMargin: 8
        anchors.bottomMargin: 8
        spacing: root.leadingGap
    }
}
