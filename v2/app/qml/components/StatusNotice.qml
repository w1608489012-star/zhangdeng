import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../theme" as Theme

Rectangle {
    id: root
    property string text: ""
    property bool warning: false
    radius: Theme.Palette.controlRadius
    color: warning ? Theme.Palette.surfaceWarning : Theme.Palette.surfaceInfo
    border.color: warning ? Theme.Palette.borderWarning : Theme.Palette.borderInfo
    implicitHeight: noticeRow.implicitHeight + 24
    Accessible.name: (warning ? "需要注意：" : "信息：") + text

    RowLayout {
        id: noticeRow
        anchors.fill: parent
        anchors.margins: 12
        spacing: 10
        ZDIcon {
            Layout.preferredWidth: 18
            Layout.preferredHeight: 18
            name: warning ? "alert" : "info"
            ink: warning ? Theme.Palette.warningText : Theme.Palette.infoText
        }
        Label {
            text: root.text
            color: root.warning ? Theme.Palette.warningText : Theme.Palette.infoText
            font.family: Theme.Palette.fontFamily
            font.pixelSize: Theme.Palette.fontSecondary
            wrapMode: Text.Wrap
            verticalAlignment: Text.AlignVCenter
            Layout.fillWidth: true
        }
    }
}
