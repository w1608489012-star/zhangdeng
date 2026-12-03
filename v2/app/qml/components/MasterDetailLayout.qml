import QtQuick
import QtQuick.Layouts

Item {
    id: root
    default property alias content: contentLayout.data
    property int breakpoint: 1000
    property int masterWidth: 280
    property int detailMinimumWidth: 420
    readonly property bool sideBySide: width >= breakpoint
    readonly property int columns: sideBySide ? 2 : 1
    readonly property int columnSpacing: 20
    implicitHeight: contentLayout.implicitHeight

    GridLayout {
        id: contentLayout
        anchors.fill: parent
        columns: root.sideBySide ? 2 : 1
        rowSpacing: 16
        columnSpacing: 20
    }
}
