import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../theme" as Theme

Button {
    id: control
    property string glyph: ""
    property bool selected: false
    property int badgeCount: 0
    property string accessibleLabel: ""
    implicitHeight: Theme.Palette.navHeight
    leftPadding: 12
    rightPadding: 12
    Accessible.name: accessibleLabel.length ? accessibleLabel : (glyph.length ? glyph + "，" : "") + text
    Accessible.checked: selected

    background: Rectangle {
        objectName: "zdNavBackground"
        radius: 10
        color: control.selected ? Theme.Palette.surfaceAccentSoft
            : (control.down ? Theme.Palette.surfaceAccent : (control.hovered ? Theme.Palette.surfaceHover : "transparent"))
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
    contentItem: RowLayout {
        anchors.fill: parent
        anchors.leftMargin: 10
        anchors.rightMargin: 10
        spacing: 11
        ZDIcon {
            name: control.glyph
            ink: (control.selected || control.hovered) ? Theme.Palette.accent : Theme.Palette.textIcon
            Layout.preferredWidth: 20
            Layout.preferredHeight: 20
        }
        Text {
            objectName: "zdNavLabel"
            text: control.text
            color: (control.selected || control.hovered) ? Theme.Palette.textPrimary : Theme.Palette.textSecondary
            font.family: Theme.Palette.fontFamily
            font.pixelSize: Theme.Palette.fontBody
            font.weight: (control.selected || control.hovered) ? Font.DemiBold : Font.Medium
            verticalAlignment: Text.AlignVCenter
            elide: Text.ElideRight
            Layout.fillWidth: true
        }
    }
}
