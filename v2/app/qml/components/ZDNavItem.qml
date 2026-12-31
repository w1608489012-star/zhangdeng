import QtQuick
import QtQuick.Controls
import "../theme" as Theme

Button {
    id: control
    property string glyph: ""
    property bool selected: false
    property int badgeCount: 0
    // Design-sample-only override for rendering hover state in offscreen visual checks.
    property bool visualHoverPreview: false
    implicitHeight: Theme.Palette.navHeight
    leftPadding: 12
    rightPadding: 12
    Accessible.name: (glyph.length ? glyph + "，" : "") + text
    Accessible.checked: selected
    Keys.priority: Keys.BeforeItem
    Keys.onPressed: function(event) {
        if ((event.key === Qt.Key_Return || event.key === Qt.Key_Enter) && control.enabled) {
            event.accepted = true
            if (!event.isAutoRepeat) control.clicked()
        }
    }

    background: Rectangle {
        objectName: "zdNavBackground"
        radius: 10
        color: control.selected ? Theme.Palette.infoSurface : ((control.hovered || control.visualHoverPreview) ? Theme.Palette.surfaceRaised : "transparent")
        Rectangle {
            width: 3
            height: parent.height - 14
            radius: 2
            anchors.left: parent.left
            anchors.leftMargin: 3
            anchors.verticalCenter: parent.verticalCenter
            color: Theme.Palette.primary
            visible: control.selected
        }
        border.width: control.visualFocus ? 2 : 0
        border.color: Theme.Palette.focus
    }
    contentItem: Row {
        spacing: 11
        anchors.verticalCenter: parent.verticalCenter
        ZDIcon {
            name: control.glyph
            ink: (control.selected || control.hovered || control.visualHoverPreview) ? Theme.Palette.primary : Theme.Palette.mutedInk
            width: 20
            height: 20
            anchors.verticalCenter: parent.verticalCenter
        }
        Text {
            objectName: "zdNavLabel"
            text: control.text
            color: (control.selected || control.hovered || control.visualHoverPreview) ? Theme.Palette.ink : Theme.Palette.mutedInk
            font.family: Theme.Palette.fontFamily
            font.pixelSize: Theme.Palette.fontBody
            font.weight: (control.selected || control.hovered || control.visualHoverPreview) ? Font.DemiBold : Font.Medium
            verticalAlignment: Text.AlignVCenter
            anchors.verticalCenter: parent.verticalCenter
        }
    }
}
