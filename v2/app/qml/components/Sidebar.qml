pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../theme" as Theme

Rectangle {
    id: root
    property string currentPage: "home"
    property string modeLabel: "本地产品会话"
    property string modeNotice: "本机数据与操作状态按当前服务核验。"
    property bool compact: false
    signal navigate(string route)

    function sectionForPage(page) {
        if (page === "home") return "home"
        if (page === "workspace") return "workspace"
        if (page === "files") return "files"
        if (page === "automation" || page === "workflow-center") return "automation"
        if (page === "personal-skills") return "skills"
        if (page === "personal-knowledge" || page === "skills-catalog" || page === "clipboard") return "knowledge"
        if (page === "all" || page === "device" || page === "apps"
                || page === "running-windows" || page === "coordination"
                || page === "quick-control" || page === "favorites") return "all"
        return ""
    }

    color: Theme.Palette.railSurface
    border.width: 0

    ListModel {
        id: primaryItems
        ListElement { route: "home"; section: "home"; label: "工作台"; iconName: "home" }
        ListElement { route: "workspace"; section: "workspace"; label: "工作空间"; iconName: "workspace" }
        ListElement { route: "files"; section: "files"; label: "文件"; iconName: "files" }
    }
    ListModel {
        id: toolItems
        ListElement { route: "automation"; section: "automation"; label: "自动化"; iconName: "automation" }
        ListElement { route: "personal-knowledge"; section: "knowledge"; label: "资料与技能"; iconName: "knowledge" }
        ListElement { route: "personal-skills"; section: "skills"; label: "个人技能"; iconName: "knowledge" }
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
            Layout.bottomMargin: Theme.Palette.gap2
            Layout.alignment: root.compact ? Qt.AlignHCenter : Qt.AlignLeft
            spacing: Theme.Palette.gap2
            Rectangle {
                Layout.preferredWidth: 34
                Layout.preferredHeight: 34
                radius: 10
                color: Theme.Palette.surfaceElevated
                border.color: Theme.Palette.borderSubtle
                border.width: 1
                ZDLampMark {
                    anchors.centerIn: parent
                    width: 22
                    height: 22
                }
            }
            ColumnLayout {
                visible: !root.compact
                spacing: 1
                Label {
                    text: "掌灯"
                    color: Theme.Palette.textPrimary
                    font.family: Theme.Palette.fontFamily
                    font.pixelSize: Theme.Palette.fontTitle
                    font.weight: Font.Bold
                }
                Label {
                    text: "四次元 · 本机工作台"
                    color: Theme.Palette.textMuted
                    font.family: Theme.Palette.fontFamily
                    font.pixelSize: Theme.Palette.fontMetadata
                    elide: Text.ElideRight
                }
            }
        }

        Label {
            objectName: "sidebarPrimaryHeading"
            visible: !root.compact
            Layout.fillWidth: true
            Layout.leftMargin: 10
            Layout.topMargin: Theme.Palette.gap1
            text: "常用工作"
            color: Theme.Palette.textSubtle
            font.family: Theme.Palette.fontFamily
            font.pixelSize: Theme.Palette.fontMetadata
            font.weight: Font.DemiBold
        }
        Repeater {
            model: primaryItems
            delegate: ZDButton {
                id: navButton
                required property string route
                required property string section
                required property string label
                required property string iconName
                objectName: "nav_" + route
                Layout.fillWidth: true
                Layout.preferredHeight: Theme.Palette.navHeight
                tone: "quiet"
                text: label
                accessibleLabel: label
                leftPadding: root.compact ? 0 : 12
                rightPadding: root.compact ? 0 : 12
                ToolTip.visible: root.compact && (hovered || activeFocus)
                ToolTip.text: label
                ToolTip.delay: hovered ? 350 : 0
                contentItem: RowLayout {
                    spacing: root.compact ? 0 : Theme.Palette.gap3
                    ZDIcon {
                        Layout.preferredWidth: 19
                        Layout.preferredHeight: 19
                        Layout.fillWidth: root.compact
                        name: navButton.iconName
                        ink: root.sectionForPage(root.currentPage) === navButton.section
                            ? Theme.Palette.accent : Theme.Palette.textIcon
                    }
                    Label {
                        visible: !root.compact
                        Layout.fillWidth: true
                        text: navButton.label
                        color: root.sectionForPage(root.currentPage) === navButton.section
                            ? Theme.Palette.textPrimary : Theme.Palette.textSecondary
                        font.family: Theme.Palette.fontFamily
                        font.pixelSize: Theme.Palette.fontBody
                        font.weight: root.sectionForPage(root.currentPage) === navButton.section
                            ? Font.DemiBold : Font.Medium
                        verticalAlignment: Text.AlignVCenter
                        elide: Text.ElideRight
                    }
                }
                background: Rectangle {
                    radius: Theme.Palette.controlRadius
                    color: root.sectionForPage(root.currentPage) === navButton.section
                        ? Theme.Palette.surfaceAccentSoft
                        : (navButton.hovered ? Theme.Palette.surfaceHover : "transparent")
                    border.width: navButton.visualFocus ? 2
                        : (root.sectionForPage(root.currentPage) === navButton.section ? 1 : 0)
                    border.color: navButton.visualFocus ? Theme.Palette.focus : Theme.Palette.borderSubtle
                    Rectangle {
                        visible: root.sectionForPage(root.currentPage) === navButton.section && !root.compact
                        width: 3
                        radius: 2
                        color: Theme.Palette.accent
                        anchors.left: parent.left
                        anchors.leftMargin: 2
                        anchors.top: parent.top
                        anchors.bottom: parent.bottom
                        anchors.margins: 7
                    }
                }
                onClicked: root.navigate(route)
            }
        }

        Rectangle {
            visible: root.compact
            Layout.alignment: Qt.AlignHCenter
            Layout.preferredWidth: 24
            Layout.preferredHeight: 1
            color: Theme.Palette.divider
        }
        Label {
            objectName: "sidebarToolsHeading"
            visible: !root.compact
            Layout.fillWidth: true
            Layout.leftMargin: 10
            Layout.topMargin: Theme.Palette.gap2
            text: "效率与工具"
            color: Theme.Palette.textSubtle
            font.family: Theme.Palette.fontFamily
            font.pixelSize: Theme.Palette.fontMetadata
            font.weight: Font.DemiBold
        }
        Repeater {
            model: toolItems
            delegate: ZDButton {
                id: toolNavButton
                required property string route
                required property string section
                required property string label
                required property string iconName
                objectName: "nav_" + route
                Layout.fillWidth: true
                Layout.preferredHeight: Theme.Palette.navHeight
                tone: "quiet"
                text: label
                accessibleLabel: label
                leftPadding: root.compact ? 0 : 12
                rightPadding: root.compact ? 0 : 12
                ToolTip.visible: root.compact && (hovered || activeFocus)
                ToolTip.text: label
                ToolTip.delay: hovered ? 350 : 0
                contentItem: RowLayout {
                    spacing: root.compact ? 0 : Theme.Palette.gap3
                    ZDIcon {
                        Layout.preferredWidth: 19
                        Layout.preferredHeight: 19
                        Layout.fillWidth: root.compact
                        name: toolNavButton.iconName
                        ink: root.sectionForPage(root.currentPage) === toolNavButton.section
                            ? Theme.Palette.accent : Theme.Palette.textIcon
                    }
                    Label {
                        visible: !root.compact
                        Layout.fillWidth: true
                        text: toolNavButton.label
                        color: root.sectionForPage(root.currentPage) === toolNavButton.section
                            ? Theme.Palette.textPrimary : Theme.Palette.textSecondary
                        font.family: Theme.Palette.fontFamily
                        font.pixelSize: Theme.Palette.fontBody
                        font.weight: root.sectionForPage(root.currentPage) === toolNavButton.section
                            ? Font.DemiBold : Font.Medium
                        verticalAlignment: Text.AlignVCenter
                        elide: Text.ElideRight
                    }
                }
                background: Rectangle {
                    radius: Theme.Palette.controlRadius
                    color: root.sectionForPage(root.currentPage) === toolNavButton.section
                        ? Theme.Palette.surfaceAccentSoft
                        : (toolNavButton.hovered ? Theme.Palette.surfaceHover : "transparent")
                    border.width: toolNavButton.visualFocus ? 2
                        : (root.sectionForPage(root.currentPage) === toolNavButton.section ? 1 : 0)
                    border.color: toolNavButton.visualFocus ? Theme.Palette.focus : Theme.Palette.borderSubtle
                    Rectangle {
                        visible: root.sectionForPage(root.currentPage) === toolNavButton.section && !root.compact
                        width: 3
                        radius: 2
                        color: Theme.Palette.accent
                        anchors.left: parent.left
                        anchors.leftMargin: 2
                        anchors.top: parent.top
                        anchors.bottom: parent.bottom
                        anchors.margins: 7
                    }
                }
                onClicked: root.navigate(route)
            }
        }

        Item { Layout.fillHeight: true }
        Rectangle { Layout.fillWidth: true; height: 1; color: Theme.Palette.divider }
        ZDButton {
            objectName: "nav_settings"
            Layout.fillWidth: true
            Layout.preferredHeight: Theme.Palette.navHeight
            tone: root.currentPage === "settings" ? "secondary" : "quiet"
            text: "设置"
            accessibleLabel: "设置与状态"
            leftPadding: root.compact ? 0 : 12
            rightPadding: root.compact ? 0 : 12
            ToolTip.visible: root.compact && (hovered || activeFocus)
            ToolTip.text: "设置"
            ToolTip.delay: hovered ? 350 : 0
            contentItem: RowLayout {
                spacing: root.compact ? 0 : 11
                Item {
                    Layout.preferredWidth: 19
                    Layout.fillWidth: root.compact
                    Layout.preferredHeight: 19
                    ZDIcon {
                        anchors.centerIn: parent
                        width: 19
                        height: 19
                        name: "settings"
                        ink: Theme.Palette.textIcon
                    }
                }
                Label {
                    visible: !root.compact
                    Layout.fillWidth: true
                    text: "设置"
                    color: root.currentPage === "settings" ? Theme.Palette.textPrimary : Theme.Palette.textSecondary
                    font.family: Theme.Palette.fontFamily
                    font.pixelSize: Theme.Palette.fontBody
                    font.weight: root.currentPage === "settings" ? Font.DemiBold : Font.Medium
                    verticalAlignment: Text.AlignVCenter
                }
            }
            onClicked: root.navigate("settings")
        }
    }

}
