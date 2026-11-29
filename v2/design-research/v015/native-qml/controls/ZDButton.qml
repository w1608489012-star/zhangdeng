import QtQuick
import QtQuick.Controls

Button {
    id: control
    property string tone: "primary" // primary, secondary, quiet, danger
    property string iconText: ""
    property string accessibleLabel: ""
    implicitHeight: Tokens.controlHeight
    implicitWidth: Math.max(88, contentItem.implicitWidth + leftPadding + rightPadding)
    leftPadding: 15
    rightPadding: 15
    topPadding: 0
    bottomPadding: 0
    spacing: 8

    Accessible.name: accessibleLabel.length ? accessibleLabel : text

    background: Rectangle {
        radius: Tokens.controlRadius
        color: {
            if (!control.enabled) return Tokens.surfaceRaised
            if (control.tone === "primary") return control.down ? Qt.darker(Tokens.primary, 1.12) : (control.hovered ? Qt.lighter(Tokens.primary, 1.08) : Tokens.primary)
            if (control.tone === "danger") return control.down ? Qt.darker(Tokens.danger, 1.12) : Tokens.danger
            if (control.tone === "secondary") return control.hovered ? Tokens.infoSurface : Tokens.surface
            return control.hovered ? Tokens.surfaceRaised : "transparent"
        }
        border.width: control.visualFocus ? 2 : ((control.tone === "secondary" || control.tone === "quiet") ? 1 : 0)
        border.color: control.visualFocus ? Tokens.focus : Tokens.border
        opacity: control.enabled ? 1 : 0.56
    }

    contentItem: Row {
        spacing: control.spacing
        anchors.centerIn: parent
        Text {
            visible: control.iconText.length > 0
            text: control.iconText
            color: control.tone === "primary" ? Tokens.onPrimary : (control.tone === "danger" ? "#FFFFFF" : Tokens.ink)
            font.pixelSize: 18
            font.weight: Font.DemiBold
            anchors.verticalCenter: parent.verticalCenter
        }
        Text {
            text: control.text
            color: control.tone === "primary" ? Tokens.onPrimary : (control.tone === "danger" ? "#FFFFFF" : Tokens.ink)
            font.family: Tokens.fontFamily
            font.pixelSize: Tokens.fontBody
            font.weight: Font.DemiBold
            anchors.verticalCenter: parent.verticalCenter
        }
    }
}
