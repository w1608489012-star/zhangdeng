import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../theme" as Theme

Button {
    id: control
    property string tone: "auto" // auto, primary, secondary, quiet, danger
    readonly property string resolvedTone:
        tone === "auto" ? (highlighted ? "primary" : "secondary") : tone
    property string iconText: ""
    property string accessibleLabel: ""
    // Design-sample-only overrides let offscreen checks render states that need a native pointer.
    property bool visualHoverPreview: false
    property bool visualPressedPreview: false
    implicitHeight: Theme.Metrics.buttonHeight(Theme.Palette.compactDensity)
    implicitWidth: Math.max(72, Math.ceil(buttonTextMetrics.width) + 6
        + (iconText.length ? 30 : 0) + leftPadding + rightPadding)
    hoverEnabled: true
    leftPadding: 15
    rightPadding: 15
    topPadding: 0
    bottomPadding: 0
    // The icon item remains in the layout when hidden; only reserve its gap when an icon exists.
    spacing: iconText.length > 0 ? 8 : 0

    Accessible.name: accessibleLabel.length ? accessibleLabel : text
    TextMetrics {
        id: buttonTextMetrics
        font.family: Theme.Palette.fontFamily
        font.pixelSize: Theme.Metrics.bodyText
        font.weight: Font.DemiBold
        text: control.text
    }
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
            if (control.resolvedTone === "secondary") return (control.hovered || control.visualHoverPreview) ? Theme.Palette.infoSurface : Theme.Palette.surface
            return (control.hovered || control.visualHoverPreview) ? Theme.Palette.surfaceRaised : "transparent"
        }
        border.width: control.visualFocus ? 2
            : ((control.resolvedTone === "secondary" || control.resolvedTone === "quiet"
                || (!control.enabled && control.resolvedTone === "primary")) ? 1 : 0)
        border.color: control.visualFocus ? Theme.Palette.focus : Theme.Palette.border
        opacity: control.enabled ? 1 : 0.56
    }

    contentItem: RowLayout {
        spacing: control.spacing
        anchors.fill: parent
        anchors.leftMargin: control.leftPadding
        anchors.rightMargin: control.rightPadding
        anchors.topMargin: control.topPadding
        anchors.bottomMargin: control.bottomPadding
        clip: true
        Text {
            objectName: "zdButtonIcon"
            visible: control.iconText.length > 0
            text: control.iconText
            Layout.preferredWidth: visible ? 18 : 0
            Layout.preferredHeight: 18
            color: !control.enabled ? Theme.Palette.mutedInk : (control.resolvedTone === "primary" ? Theme.Palette.primaryText : (control.resolvedTone === "danger" ? Theme.Palette.dangerText : Theme.Palette.ink))
            font.pixelSize: 16
            font.weight: Font.DemiBold
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
        }
        Text {
            objectName: "zdButtonLabel"
            text: control.text
            Layout.fillWidth: true
            Layout.minimumWidth: 0
            color: !control.enabled ? Theme.Palette.mutedInk : (control.resolvedTone === "primary" ? Theme.Palette.primaryText : (control.resolvedTone === "danger" ? Theme.Palette.dangerText : Theme.Palette.ink))
            font.family: Theme.Palette.fontFamily
            font.pixelSize: Theme.Metrics.bodyText
            font.weight: Font.DemiBold
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            elide: Text.ElideRight
        }
    }
}
