import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../theme" as Theme

Rectangle {
    id: root
    property string text: ""
    property string detailText: ""
    property string tone: "info" // info, warning, danger, success
    property bool detailsExpanded: false
    property bool compact: false
    property string detailsButtonObjectName: "inlineBannerDetails"
    property string detailLabelObjectName: "inlineBannerDetail"
    signal detailsRequested()
    readonly property bool warning: tone === "warning" || tone === "danger"
    implicitHeight: (compact && !detailsExpanded)
        ? 36 : body.implicitHeight + (compact ? 12 : 20)
    radius: Theme.Metrics.controlRadius
    color: tone === "warning" ? Theme.Palette.surfaceWarning
         : tone === "danger" ? Theme.Palette.surfaceDanger
         : tone === "success" ? Theme.Palette.surfaceSuccess
         : Theme.Palette.surfaceInfo
    border.color: tone === "warning" ? Theme.Palette.borderWarning
         : tone === "danger" ? Theme.Palette.danger
         : tone === "success" ? Theme.Palette.success
         : Theme.Palette.borderInfo
    Accessible.name: (warning ? "需要注意：" : "信息：") + text

    ColumnLayout {
        id: body
        anchors.fill: parent
        anchors.leftMargin: root.compact ? 12 : 10
        anchors.rightMargin: root.compact ? 12 : 10
        anchors.topMargin: root.compact ? 4 : 10
        anchors.bottomMargin: root.compact ? 4 : 10
        spacing: (root.compact && !root.detailsExpanded) ? 0 : 6
        RowLayout {
            Layout.fillWidth: true
            spacing: 8
            StatusDot {
                state: root.tone
                Layout.preferredWidth: 8
                Layout.preferredHeight: 8
            }
            Label {
                objectName: "inlineBannerSummary"
                text: root.text
                color: root.tone === "warning" ? Theme.Palette.warningText
                     : root.tone === "danger" ? Theme.Palette.danger
                     : root.tone === "success" ? Theme.Palette.successText
                     : Theme.Palette.infoText
                font.family: Theme.Palette.fontFamily
                font.pixelSize: Theme.Metrics.secondaryText
                wrapMode: root.compact ? Text.NoWrap : Text.Wrap
                elide: root.compact ? Text.ElideRight : Text.ElideNone
                Layout.fillWidth: true
            }
            ZDButton {
                objectName: root.detailsButtonObjectName
                visible: root.detailText.length > 0
                text: root.detailsExpanded ? "收起" : "详情"
                tone: "quiet"
                Layout.preferredHeight: root.compact ? 28 : (Theme.Palette.compactDensity ? 28 : 30)
                onClicked: {
                    root.detailsExpanded = !root.detailsExpanded
                    if (root.detailsExpanded) root.detailsRequested()
                }
            }
        }
        Label {
            objectName: root.detailLabelObjectName
            visible: root.detailsExpanded && root.detailText.length > 0
            text: root.detailText
            color: Theme.Palette.textBody
            font.family: Theme.Palette.fontFamily
            font.pixelSize: Theme.Metrics.secondaryText
            wrapMode: Text.Wrap
            Layout.fillWidth: true
            Layout.leftMargin: 16
        }
    }
}
