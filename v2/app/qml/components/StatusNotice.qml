import QtQuick
import QtQuick.Controls
import "../theme" as Theme

Rectangle {
    id: root
    property string text: ""
    property bool warning: false
    radius: 9
    color: warning ? Theme.Palette.surfaceWarning : Theme.Palette.surfaceInfo
    border.color: warning ? Theme.Palette.borderWarning : Theme.Palette.borderInfo
    implicitHeight: notice.implicitHeight + 22
    Label {
        id: notice
        anchors.fill: parent
        anchors.margins: 11
        text: root.text
        color: root.warning ? Theme.Palette.warningText : Theme.Palette.infoText
        font.pixelSize: 12
        wrapMode: Text.Wrap
        verticalAlignment: Text.AlignVCenter
    }
}
