import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../theme" as Theme

Button {
    id: root
    default property alias content: row.data
    property bool selected: false
    property bool compact: Theme.Palette.compactDensity
    property string accessibleLabel: ""
    implicitHeight: Math.max(compact ? 64 : 72, row.implicitHeight + (compact ? 16 : 20))
    hoverEnabled: true
    Accessible.role: Accessible.Button
    Accessible.name: accessibleLabel.length ? accessibleLabel : text
    Keys.priority: Keys.BeforeItem
    Keys.onPressed: function(event) {
        if ((event.key === Qt.Key_Return || event.key === Qt.Key_Enter) && root.enabled) {
            event.accepted = true
            if (!event.isAutoRepeat) root.clicked()
        }
    }

    background: Rectangle {
        radius: Theme.Palette.rowRadius
        color: !root.enabled ? Theme.Palette.surfaceRaised
            : root.selected ? Theme.Palette.surfaceAccentSoft
            : (root.down ? Theme.Palette.surfaceAccent
               : root.hovered ? Theme.Palette.surfaceHover : Theme.Palette.surface)
        border.width: root.visualFocus ? 2 : (root.selected ? 1 : 0)
        border.color: root.visualFocus ? Theme.Palette.focus : Theme.Palette.borderAccent
        opacity: root.enabled ? 1 : 0.8
    }

    contentItem: RowLayout {
        id: row
        anchors.fill: parent
        anchors.leftMargin: compact ? 10 : 12
        anchors.rightMargin: compact ? 10 : 12
        anchors.topMargin: compact ? 8 : 10
        anchors.bottomMargin: compact ? 8 : 10
        spacing: compact ? 8 : 12
        clip: true
    }
}
