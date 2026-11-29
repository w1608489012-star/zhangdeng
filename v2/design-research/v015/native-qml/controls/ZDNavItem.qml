import QtQuick
import QtQuick.Controls

Button {
    id: control
    property string glyph: ""
    property bool selected: false
    property int badgeCount: 0
    implicitHeight: Tokens.navHeight
    leftPadding: 12
    rightPadding: 12
    Accessible.name: (glyph.length ? glyph + "，" : "") + text
    Accessible.checked: selected

    background: Rectangle {
        radius: 10
        color: control.selected ? Tokens.infoSurface : (control.hovered ? Tokens.surfaceRaised : "transparent")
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
        Text {
            text: control.glyph
            color: control.selected ? Tokens.primary : Tokens.mutedInk
            font.pixelSize: 18
            font.weight: control.selected ? Font.DemiBold : Font.Normal
            width: 22
            horizontalAlignment: Text.AlignHCenter
            anchors.verticalCenter: parent.verticalCenter
        }
        Text {
            text: control.text
            color: control.selected ? Tokens.ink : Tokens.mutedInk
            font.family: Tokens.fontFamily
            font.pixelSize: Tokens.fontBody
            font.weight: control.selected ? Font.DemiBold : Font.Medium
            verticalAlignment: Text.AlignVCenter
            anchors.verticalCenter: parent.verticalCenter
        }
    }
}
