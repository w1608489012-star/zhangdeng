import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../theme" as Theme

Rectangle {
    id: root
    property string currentPage: "home"
    property string modeLabel: "本地产品会话"
    property string modeNotice: "本机数据与操作状态按当前服务核验。"
    signal navigate(string route)

    function sectionForPage(page) {
        if (page === "home") return "home"
        if (page === "workspace") return "workspace"
        if (page === "files") return "files"
        if (page === "automation" || page === "workflow-center") return "automation"
        if (page === "personal-knowledge" || page === "personal-skills"
                || page === "skills-catalog" || page === "clipboard") return "knowledge"
        if (page === "all" || page === "device" || page === "apps"
                || page === "running-windows" || page === "coordination"
                || page === "quick-control" || page === "favorites") return "all"
        return ""
    }

    color: Theme.Palette.railSurface
    border.width: 0

    ListModel {
        id: navItems
        ListElement { route: "home"; section: "home"; label: "工作台"; iconName: "home" }
        ListElement { route: "workspace"; section: "workspace"; label: "工作空间"; iconName: "workspace" }
        ListElement { route: "files"; section: "files"; label: "文件"; iconName: "files" }
        ListElement { route: "automation"; section: "automation"; label: "自动化"; iconName: "automation" }
        ListElement { route: "personal-skills"; section: "knowledge"; label: "资料与技能"; iconName: "knowledge" }
        ListElement { route: "all"; section: "all"; label: "全部工具"; iconName: "all" }
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.leftMargin: Theme.Palette.sidebarMargin
        anchors.rightMargin: Theme.Palette.sidebarMargin
        anchors.topMargin: Theme.Palette.sidebarMargin
        anchors.bottomMargin: Theme.Palette.sidebarMargin
        spacing: Theme.Palette.sidebarGap

        RowLayout {
            Layout.fillWidth: true
            Layout.leftMargin: 4
            Layout.bottomMargin: 14
            spacing: 10
            ZDLampMark { Layout.preferredWidth: 30; Layout.preferredHeight: 30 }
            ColumnLayout {
                spacing: 1
                Label {
                    text: "掌灯"
                    color: Theme.Palette.textPrimary
                    font.family: Theme.Palette.fontFamily
                    font.pixelSize: 19
                    font.weight: Font.DemiBold
                }
                Label {
                    text: "本机工作台"
                    color: Theme.Palette.textMuted
                    font.family: Theme.Palette.fontFamily
                    font.pixelSize: Theme.Palette.fontMetadata
                }
            }
        }

        Repeater {
            model: navItems
            delegate: ZDNavItem {
                required property string route
                required property string section
                required property string label
                required property string iconName
                objectName: "nav_" + route
                Layout.fillWidth: true
                Layout.preferredHeight: Theme.Palette.navHeight
                text: label
                glyph: iconName
                selected: root.sectionForPage(root.currentPage) === section
                accessibleLabel: label
                onClicked: root.navigate(route)
            }
        }

        Item { Layout.fillHeight: true }
        Rectangle { Layout.fillWidth: true; height: 1; color: Theme.Palette.divider }
        ZDNavItem {
            objectName: "nav_settings"
            Layout.fillWidth: true
            Layout.preferredHeight: Theme.Palette.navHeight
            text: "设置"
            glyph: "settings"
            selected: root.currentPage === "settings"
            accessibleLabel: "设置与状态"
            onClicked: root.navigate("settings")
        }
        Label {
            objectName: "sidebarSessionMode"
            visible: false
            text: root.modeLabel
            color: Theme.Palette.textSecondary
            font.family: Theme.Palette.fontFamily
            font.pixelSize: Theme.Palette.fontMetadata
            font.weight: Font.DemiBold
            wrapMode: Text.Wrap
            Layout.fillWidth: true
            Layout.topMargin: 8
        }
        Label {
            objectName: "sidebarSessionNotice"
            text: root.modeNotice
            color: Theme.Palette.textMuted
            font.family: Theme.Palette.fontFamily
            font.pixelSize: Theme.Palette.fontMetadata
            wrapMode: Text.Wrap
            Layout.fillWidth: true
        }
    }
}
