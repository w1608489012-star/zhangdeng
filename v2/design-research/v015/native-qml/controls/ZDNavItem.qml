import QtQuick
import QtQuick.Controls

Button {
    id: control
    property string glyph: ""
    property bool selected: false
    property int badgeCount: 0
    // Design-sample-only override for rendering hover state in offscreen visual checks.
    property bool visualHoverPreview: false
    implicitHeight: Tokens.navHeight
    leftPadding: 12
    rightPadding: 12
    Accessible.name: (glyph.length ? glyph + "，" : "") + text
    Accessible.checked: selected

    background: Rectangle {
        objectName: "zdNavBackground"
        radius: 10
        color: control.selected ? Tokens.infoSurface : ((control.hovered || control.visualHoverPreview) ? Tokens.surfaceRaised : "transparent")
        Rectangle {
            width: 3
            height: parent.height - 14
            radius: 2
            anchors.left: parent.left
            anchors.leftMargin: 3
            anchors.verticalCenter: parent.verticalCenter
            color: Tokens.primary
            visible: control.selected
        }
        border.width: control.visualFocus ? 2 : 0
        border.color: Tokens.focus
    }
    contentItem: Row {
        spacing: 11
        anchors.verticalCenter: parent.verticalCenter
        ZDIcon {
            name: control.glyph
            ink: (control.selected || control.hovered || control.visualHoverPreview) ? Tokens.primary : Tokens.mutedInk
            width: 20
            height: 20
            anchors.verticalCenter: parent.verticalCenter
        }
        Text {
            objectName: "zdNavLabel"
            text: control.text
            color: (control.selected || control.hovered || control.visualHoverPreview) ? Tokens.ink : Tokens.mutedInk
            font.family: Tokens.fontFamily
            font.pixelSize: Tokens.fontBody
            font.weight: (control.selected || control.hovered || control.visualHoverPreview) ? Font.DemiBold : Font.Medium
            verticalAlignment: Text.AlignVCenter
            anchors.verticalCenter: parent.verticalCenter
        }
    }
}
