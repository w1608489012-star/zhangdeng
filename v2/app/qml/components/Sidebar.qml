import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../theme" as Theme

Rectangle {
    id: root
    property string currentPage: "home"
    property string modeLabel: "演示数据"
    property string modeNotice: "内存中的合成示例"
    signal navigate(string route)
    function directoryRoute(route) {
        return ["personal-knowledge", "personal-skills", "automation", "workflow-center",
            "coordination", "quick-control", "skills-catalog", "clipboard", "favorites"].indexOf(route) >= 0
    }
    color: Theme.Palette.surface
    border.color: Theme.Palette.borderSoft
    border.width: 1

    ListModel {
        id: navItems
        ListElement { route: "home"; label: "⌂  工作台" }
        ListElement { route: "device"; label: "▣  设备监测" }
        ListElement { route: "workspace"; label: "▤  工作空间" }
        ListElement { route: "files"; label: "▦  文件工具" }
        ListElement { route: "apps"; label: "◇  应用与权限" }
        ListElement { route: "settings"; label: "⚙  设置与状态" }
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 17
        spacing: 8

        RowLayout {
            Layout.fillWidth: true
            spacing: 11
            Rectangle {
                Layout.preferredWidth: 38
                Layout.preferredHeight: 38
                radius: 11
                color: Theme.Palette.accent
                Label {
                    anchors.centerIn: parent
                    text: "灯"
                    color: "white"
                    font.pixelSize: 19
                    font.weight: Font.Bold
                }
            }
            ColumnLayout {
                spacing: 1
                Label { text: "掌灯"; color: Theme.Palette.textPrimary; font.pixelSize: 19; font.weight: Font.Bold }
                Label { text: "本机工作台"; color: Theme.Palette.textMuted; font.pixelSize: 11 }
            }
        }

        Label {
            text: "工作台"
            color: Theme.Palette.textFaint
            font.pixelSize: 10
            font.weight: Font.DemiBold
            Layout.topMargin: 18
            Layout.leftMargin: 8
        }

        Repeater {
            model: navItems
            delegate: Button {
                id: navButton
                required property string route
                required property string label
                objectName: "nav_" + route
                Layout.fillWidth: true
                Layout.preferredHeight: 39
                text: label
                highlighted: (root.currentPage === "running-windows" ? "apps"
                    : (root.directoryRoute(root.currentPage) ? "all" : root.currentPage)) === route
                leftPadding: 12
                rightPadding: 10
                font.pixelSize: 13
                contentItem: Label {
                    text: navButton.text
                    color: navButton.highlighted ? Theme.Palette.accentText : Theme.Palette.textSecondary
                    font: navButton.font
                    verticalAlignment: Text.AlignVCenter
                    elide: Text.ElideRight
                }
                background: Rectangle {
                    radius: 8
                    color: navButton.highlighted ? Theme.Palette.surfaceAccent : (navButton.hovered ? Theme.Palette.surfaceHover : "transparent")
                    border.width: navButton.activeFocus ? 2 : 0
                    border.color: Theme.Palette.focus
                }
                onClicked: root.navigate(route)
            }
        }

        Label {
            text: "更多功能"
            color: Theme.Palette.textFaint
            font.pixelSize: 10
            font.weight: Font.DemiBold
            Layout.topMargin: 14
            Layout.leftMargin: 8
        }
        Button {
            objectName: "nav_all"
            Layout.fillWidth: true
            Layout.preferredHeight: 39
            text: "▧  全部功能"
            highlighted: root.currentPage === "all" || root.directoryRoute(root.currentPage)
            leftPadding: 12
            contentItem: Label {
                text: parent.text
                color: parent.highlighted ? Theme.Palette.accentText : Theme.Palette.textSecondary
                font.pixelSize: 13
                verticalAlignment: Text.AlignVCenter
            }
            background: Rectangle {
                radius: 8
                color: parent.highlighted ? Theme.Palette.surfaceAccent : (parent.hovered ? Theme.Palette.surfaceHover : "transparent")
                border.width: parent.activeFocus ? 2 : 0
                border.color: Theme.Palette.focus
            }
            onClicked: root.navigate("all")
        }

        Item { Layout.fillHeight: true }
        Rectangle { Layout.fillWidth: true; height: 1; color: Theme.Palette.divider }
        Label {
            objectName: "sidebarSessionMode"
            text: root.modeLabel
            color: Theme.Palette.textSecondary
            font.pixelSize: 10
            font.weight: Font.DemiBold
            wrapMode: Text.Wrap
            Layout.fillWidth: true
        }
        Label {
            objectName: "sidebarSessionNotice"
            text: root.modeNotice
            color: Theme.Palette.textSubtle
            font.pixelSize: 9
            wrapMode: Text.Wrap
            Layout.fillWidth: true
        }
    }
}
