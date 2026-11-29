import QtQuick
import QtQuick.Controls

Switch {
    id: control
    spacing: 10
    font.family: Tokens.fontFamily
    font.pixelSize: Tokens.fontBody
    Accessible.description: checked ? "已开启；空格键切换" : "已关闭；空格键切换"
    contentItem: Text {
        text: control.text
        font: control.font
        color: control.enabled ? Tokens.ink : Tokens.mutedInk
        verticalAlignment: Text.AlignVCenter
        leftPadding: control.indicator.width + control.spacing
    }
    indicator: Rectangle {
        implicitWidth: 42
        implicitHeight: 24
        x: control.leftPadding
        y: parent.height / 2 - height / 2
        radius: height / 2
        color: control.checked ? Tokens.primary : Tokens.border
        border.width: control.visualFocus ? 2 : 0
        border.color: Tokens.focus
        Rectangle {
            width: 18
            height: 18
            radius: 9
            y: 3
            x: control.checked ? parent.width - width - 3 : 3
            color: control.checked ? Tokens.primaryText : Tokens.surface
            Behavior on x { enabled: !Tokens.reducedMotion; NumberAnimation { duration: Tokens.motionFast } }
        }
    }
}
