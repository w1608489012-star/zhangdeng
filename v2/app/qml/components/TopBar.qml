import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../theme" as Theme

Rectangle {
    id: root
    objectName: "topBar"
    signal openSearch()
    color: Theme.Palette.window
    implicitHeight: Theme.Palette.topBarHeight
    RowLayout {
        anchors.fill: parent
        anchors.leftMargin: Theme.Palette.compactDensity ? 16 : 25
        anchors.rightMargin: Theme.Palette.compactDensity ? 16 : 25
        spacing: Theme.Palette.compactDensity ? 10 : 16
        Button {
            id: searchButton
            objectName: "topSearchButton"
            Layout.fillWidth: true
            Layout.maximumWidth: 520
            Layout.preferredHeight: Theme.Palette.compactDensity ? 34 : 38
            leftPadding: 12
            rightPadding: 12
            contentItem: RowLayout {
                spacing: 10
                Label { text: "⌕"; color: Theme.Palette.textIcon; font.pixelSize: 19 }
                Label { text: "搜索命令与工作空间"; color: Theme.Palette.textPlaceholder; font.pixelSize: 12; Layout.fillWidth: true; elide: Text.ElideRight }
                Label { text: "Ctrl + K"; color: Theme.Palette.textFaint; font.pixelSize: 10 }
            }
            background: Rectangle {
                radius: 9
                color: searchButton.hovered ? Theme.Palette.surfaceHover : Theme.Palette.surface
                border.color: searchButton.activeFocus ? Theme.Palette.focus : Theme.Palette.border
                border.width: searchButton.activeFocus ? 2 : 1
            }
            onClicked: root.openSearch()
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
