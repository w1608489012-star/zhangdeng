import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../theme" as Theme

Button {
    id: control
    property string tone: "auto" // auto, primary, secondary, quiet, danger
    property bool elevated: false // Optional L4 surface for branded floating entries.
    readonly property string resolvedTone:
        tone === "auto" ? (highlighted ? "primary" : "secondary") : tone
    property string iconText: ""
    property string accessibleLabel: ""
    // Offscreen state previews are non-interactive and do not replace real focus.
    property bool visualHoverPreview: false
    property bool visualPressedPreview: false
    implicitHeight: Theme.Palette.controlHeight
    implicitWidth: Math.max(72, Math.ceil(buttonTextMetrics.width) + 6
        + (iconText.length ? 30 : 0) + leftPadding + rightPadding)
    hoverEnabled: true
    leftPadding: 14
    rightPadding: 14
    topPadding: 0
    bottomPadding: 0
    spacing: iconText.length > 0 ? 8 : 0

    Accessible.name: accessibleLabel.length ? accessibleLabel : text
    TextMetrics {
        id: buttonTextMetrics
        font.family: Theme.Palette.fontFamily
        font.pixelSize: Theme.Palette.fontBody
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
            if (control.resolvedTone === "primary") {
                if (control.down || control.visualPressedPreview) return Theme.Palette.primaryPressed
                if (control.hovered || control.visualHoverPreview) return Theme.Palette.primaryHover
                return Theme.Palette.primary
            }
            if (control.resolvedTone === "danger") {
                if (control.down || control.visualPressedPreview) return Qt.darker(Theme.Palette.danger, 1.12)
                if (control.hovered || control.visualHoverPreview) return Qt.lighter(Theme.Palette.danger, 1.04)
                return Theme.Palette.danger
            }
            if (control.elevated)
                return (control.hovered || control.visualHoverPreview)
                    ? Theme.Palette.surfaceHover : Theme.Palette.surfaceElevated
            if (control.resolvedTone === "secondary")
                return (control.hovered || control.visualHoverPreview) ? Theme.Palette.surfaceHover : Theme.Palette.surface
            return (control.hovered || control.visualHoverPreview) ? Theme.Palette.surfaceHover : "transparent"
        }
        border.width: control.visualFocus ? 2
            : (control.resolvedTone === "primary" && control.enabled ? 0 : 1)
        border.color: control.visualFocus ? Theme.Palette.focus
            : (!control.enabled ? Theme.Palette.border
            : control.elevated ? Theme.Palette.borderElevated
            : control.resolvedTone === "primary" ? "transparent"
            : control.resolvedTone === "danger" ? Theme.Palette.danger
            : Theme.Palette.borderSubtle)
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
            color: !control.enabled ? Theme.Palette.textSubtle
                : (control.resolvedTone === "primary" ? Theme.Palette.primaryText
                : (control.resolvedTone === "danger" ? Theme.Palette.dangerText : Theme.Palette.textPrimary))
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
            color: !control.enabled ? Theme.Palette.textSubtle
                : (control.resolvedTone === "primary" ? Theme.Palette.primaryText
                : (control.resolvedTone === "danger" ? Theme.Palette.dangerText : Theme.Palette.textPrimary))
            font.family: Theme.Palette.fontFamily
            font.pixelSize: Theme.Palette.fontBody
            font.weight: Font.DemiBold
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            elide: Text.ElideRight
        }
    }
}
