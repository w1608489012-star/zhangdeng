import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../theme" as Theme

Rectangle {
    color: Theme.Palette.window
    implicitHeight: 72
    RowLayout {
        anchors.fill: parent
        anchors.leftMargin: 25
        anchors.rightMargin: 25
        spacing: 16
        Rectangle {
            Layout.fillWidth: true
            Layout.maximumWidth: 520
            Layout.preferredHeight: 38
            radius: 9
            color: Theme.Palette.surface
            border.color: Theme.Palette.border
            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 12
                anchors.rightMargin: 12
                Label { text: "⌕"; color: Theme.Palette.textIcon; font.pixelSize: 19 }
                Label { text: "搜索功能、文件、设备…（本轮未接入）"; color: Theme.Palette.textPlaceholder; font.pixelSize: 12; Layout.fillWidth: true; elide: Text.ElideRight }
                Label { text: "Ctrl + K"; color: Theme.Palette.textFaint; font.pixelSize: 10 }
            }
        }
        Item { Layout.fillWidth: true }
        Label { text: "V2 UI施工候选"; color: Theme.Palette.textMuted; font.pixelSize: 11 }
        Rectangle {
            radius: 12
            color: Theme.Palette.surfaceInfo
            implicitWidth: statusLabel.implicitWidth + 20
            implicitHeight: 30
            Label { id: statusLabel; anchors.centerIn: parent; text: "研究样机"; color: Theme.Palette.accentMuted; font.pixelSize: 11 }
        }
    }
}
