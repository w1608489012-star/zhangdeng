import QtQuick
import QtQuick.Controls

Button {
    id: control
    property string tone: "primary" // primary, secondary, quiet, danger
    property string iconText: ""
    property string accessibleLabel: ""
    // Design-sample-only overrides let offscreen checks render states that need a native pointer.
    property bool visualHoverPreview: false
    property bool visualPressedPreview: false
    implicitHeight: Tokens.controlHeight
    implicitWidth: Math.max(88, contentItem.implicitWidth + leftPadding + rightPadding)
    leftPadding: 15
    rightPadding: 15
    topPadding: 0
    bottomPadding: 0
    spacing: 8

    Accessible.name: accessibleLabel.length ? accessibleLabel : text
    Keys.priority: Keys.BeforeItem
    Keys.onPressed: {
        if ((event.key === Qt.Key_Return || event.key === Qt.Key_Enter) && control.enabled) {
            event.accepted = true
            if (!event.isAutoRepeat) control.clicked()
        }
    }

    background: Rectangle {
        objectName: "zdButtonBackground"
        radius: Tokens.controlRadius
        color: {
            if (!control.enabled) return Tokens.surfaceRaised
            if (control.tone === "primary") return (control.down || control.visualPressedPreview) ? Qt.darker(Tokens.primary, 1.12) : ((control.hovered || control.visualHoverPreview) ? Qt.lighter(Tokens.primary, 1.08) : Tokens.primary)
            if (control.tone === "danger") return (control.down || control.visualPressedPreview) ? Qt.darker(Tokens.danger, 1.12) : ((control.hovered || control.visualHoverPreview) ? Qt.lighter(Tokens.danger, 1.04) : Tokens.danger)
            if (control.tone === "secondary") return (control.hovered || control.visualHoverPreview) ? Tokens.infoSurface : Tokens.surface
            return (control.hovered || control.visualHoverPreview) ? Tokens.surfaceRaised : "transparent"
        }
        border.width: control.visualFocus ? 2 : ((control.tone === "secondary" || control.tone === "quiet") ? 1 : 0)
        border.color: control.visualFocus ? Tokens.focus : Tokens.border
        opacity: control.enabled ? 1 : 0.56
    }

    contentItem: Row {
        spacing: control.spacing
        anchors.centerIn: parent
        Text {
            objectName: "zdButtonIcon"
            visible: control.iconText.length > 0
            text: control.iconText
            color: !control.enabled ? Tokens.mutedInk : (control.tone === "primary" ? Tokens.primaryText : (control.tone === "danger" ? Tokens.dangerText : Tokens.ink))
            font.pixelSize: 18
            font.weight: Font.DemiBold
            anchors.verticalCenter: parent.verticalCenter
        }
        Text {
            objectName: "zdButtonLabel"
            text: control.text
            color: !control.enabled ? Tokens.mutedInk : (control.tone === "primary" ? Tokens.primaryText : (control.tone === "danger" ? Tokens.dangerText : Tokens.ink))
            font.family: Tokens.fontFamily
            font.pixelSize: Tokens.fontBody
            font.weight: Font.DemiBold
            anchors.verticalCenter: parent.verticalCenter
        }
    }
}
