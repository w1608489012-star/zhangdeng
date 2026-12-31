import QtQuick
import QtQuick.Layouts

Item {
    id: root
    default property alias content: contentLayout.data
    property int breakpoint: 960
    property int masterWidth: 268
    property int detailMinimumWidth: 420
    readonly property bool sideBySide: width >= breakpoint
    readonly property int columns: sideBySide ? 2 : 1
    readonly property int columnSpacing: 16
    implicitHeight: contentLayout.implicitHeight

    GridLayout {
        id: contentLayout
        anchors.fill: parent
        columns: root.sideBySide ? 2 : 1
        rowSpacing: 12
        columnSpacing: root.columnSpacing
    }
}
