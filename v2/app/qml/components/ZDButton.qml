import QtQuick
import QtQuick.Controls
import "../theme" as Theme

Button {
    id: control
    property string tone: "auto" // auto, primary, secondary, quiet, danger, danger-outline
    readonly property string resolvedTone:
        tone === "auto" ? (highlighted ? "primary" : "secondary") : tone
    property string iconText: ""
    property string accessibleLabel: ""
    property bool compactWidth: false
    // Deterministic state injection retained for approved offscreen visual checks.
    property bool visualHoverPreview: false
    property bool visualPressedPreview: false
    implicitHeight: Theme.Palette.controlHeight
    implicitWidth: Math.max(compactWidth ? 72 : 88, contentItem.implicitWidth + leftPadding + rightPadding)
    hoverEnabled: true
    leftPadding: compactWidth ? 9 : 15
    rightPadding: compactWidth ? 9 : 15
    topPadding: 0
    bottomPadding: 0
    spacing: 8

    Accessible.name: accessibleLabel.length ? accessibleLabel : text
    Keys.priority: Keys.BeforeItem
    Keys.onPressed: function(event) {
        if ((event.key === Qt.Key_Return || event.key === Qt.Key_Enter) && control.enabled) {
            event.accepted = true
            if (!event.isAutoRepeat) control.clicked()
        }
    }

    background: Rectangle {
        objectName: "zdButtonBackground"
        radius: Theme.Palette.controlRadius
        color: {
            if (!control.enabled) return Theme.Palette.surfaceRaised
            if (control.resolvedTone === "primary") return (control.down || control.visualPressedPreview) ? Qt.darker(Theme.Palette.primary, 1.12) : ((control.hovered || control.visualHoverPreview) ? Qt.lighter(Theme.Palette.primary, 1.08) : Theme.Palette.primary)
            if (control.resolvedTone === "danger") return (control.down || control.visualPressedPreview) ? Qt.darker(Theme.Palette.danger, 1.12) : ((control.hovered || control.visualHoverPreview) ? Qt.lighter(Theme.Palette.danger, 1.04) : Theme.Palette.danger)
            if (control.resolvedTone === "danger-outline") return (control.down || control.visualPressedPreview || control.hovered || control.visualHoverPreview) ? Theme.Palette.surfaceDanger : Theme.Palette.surface
            if (control.resolvedTone === "secondary") return (control.down || control.visualPressedPreview) ? Theme.Palette.surfaceAccentSoft : ((control.hovered || control.visualHoverPreview) ? Theme.Palette.surfaceHover : Theme.Palette.surface)
            return (control.down || control.visualPressedPreview) ? Theme.Palette.surfaceAccentSoft : ((control.hovered || control.visualHoverPreview) ? Theme.Palette.surfaceHover : "transparent")
        }
        border.width: control.visualFocus ? 2 : ((control.resolvedTone === "secondary" || control.resolvedTone === "quiet" || control.resolvedTone === "danger-outline" || !control.enabled) ? 1 : 0)
        border.color: control.visualFocus ? Theme.Palette.focus
            : (control.resolvedTone === "danger-outline" ? Theme.Palette.danger
                : ((control.resolvedTone === "secondary" || control.resolvedTone === "quiet" || !control.enabled)
                    ? Theme.Palette.controlBorder : Theme.Palette.border))
        opacity: control.enabled ? 1 : 0.68
    }

    contentItem: Item {
        id: contentHost
        implicitWidth: contentRow.implicitWidth
        implicitHeight: contentRow.implicitHeight
        clip: true

        Row {
            id: contentRow
            spacing: control.iconText.length ? control.spacing : 0
            width: Math.min(implicitWidth, contentHost.width)
            anchors.centerIn: parent

            Text {
                objectName: "zdButtonIcon"
                visible: control.iconText.length > 0
                text: control.iconText
                color: !control.enabled ? Theme.Palette.mutedInk : (control.resolvedTone === "primary" ? Theme.Palette.primaryText : (control.resolvedTone === "danger" ? Theme.Palette.dangerText : control.resolvedTone === "danger-outline" ? Theme.Palette.danger : Theme.Palette.ink))
                font.pixelSize: 18
                font.weight: Font.DemiBold
                anchors.verticalCenter: parent.verticalCenter
            }
            Text {
                objectName: "zdButtonLabel"
                text: control.text
                width: Math.min(implicitWidth, Math.max(0, contentHost.width - (control.iconText.length ? contentRow.spacing + contentRow.children[0].implicitWidth : 0)))
                color: !control.enabled ? Theme.Palette.mutedInk : (control.resolvedTone === "primary" ? Theme.Palette.primaryText : (control.resolvedTone === "danger" ? Theme.Palette.dangerText : control.resolvedTone === "danger-outline" ? Theme.Palette.danger : Theme.Palette.ink))
                font.family: Theme.Palette.fontFamily
                font.pixelSize: Theme.Palette.fontBody
                font.weight: Font.DemiBold
                horizontalAlignment: Text.AlignHCenter
                elide: Text.ElideRight
                anchors.verticalCenter: parent.verticalCenter
            }
        }
    }
}
