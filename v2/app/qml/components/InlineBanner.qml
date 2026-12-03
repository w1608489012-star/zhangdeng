import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../theme" as Theme

Rectangle {
    id: root
    property string text: ""
    property string tone: "info" // info, warning, danger, success
    readonly property bool warning: tone === "warning" || tone === "danger"
    implicitHeight: row.implicitHeight + 20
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

    RowLayout {
        id: row
        anchors.fill: parent
        anchors.margins: 10
        spacing: 10
        StatusDot {
            state: root.tone
            Layout.preferredWidth: 8
            Layout.preferredHeight: 8
        }
        Label {
            text: root.text
            color: root.tone === "warning" ? Theme.Palette.warningText
                 : root.tone === "danger" ? Theme.Palette.danger
                 : root.tone === "success" ? Theme.Palette.successText
                 : Theme.Palette.infoText
            font.family: Theme.Palette.fontFamily
            font.pixelSize: Theme.Metrics.secondaryText
            wrapMode: Text.Wrap
            Layout.fillWidth: true
        }
    }
}
