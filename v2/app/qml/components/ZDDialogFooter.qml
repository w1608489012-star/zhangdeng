import QtQuick
import QtQuick.Layouts

Item {
    id: root
    default property alias content: row.data
    property alias spacing: row.spacing
    property int horizontalInset: 20
    property int topInset: 12
    property int bottomInset: 18

    implicitWidth: row.implicitWidth + horizontalInset * 2
    implicitHeight: row.implicitHeight + topInset + bottomInset

    RowLayout {
        id: row
        anchors.fill: parent
        anchors.leftMargin: root.horizontalInset
        anchors.rightMargin: root.horizontalInset
        anchors.topMargin: root.topInset
        anchors.bottomMargin: root.bottomInset
        spacing: 8
    }
}
