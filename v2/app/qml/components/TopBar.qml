import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Window
import "../theme" as Theme

Rectangle {
    id: root
    property string currentPage: "home"
    property string sessionLabel: "本地会话"
    property string sessionDetails: "当前会话范围尚未连接。"
    signal openSearch()

    function pageTitle(route) {
        if (route === "home") return "工作台"
        if (route === "workspace") return "工作空间"
        if (route === "files") return "文件"
        if (route === "automation") return "自动化"
        if (route === "workflow-center") return "工作流"
        if (route === "personal-knowledge") return "私人资料"
        if (route === "personal-skills") return "个人技能"
        if (route === "skills-catalog") return "技能目录"
        if (route === "clipboard") return "剪贴板文本"
        if (route === "device") return "设备"
        if (route === "apps") return "应用与权限"
        if (route === "running-windows") return "运行窗口"
        if (route === "coordination") return "协调与洞察"
        if (route === "quick-control") return "快捷控制"
        if (route === "favorites") return "常用入口"
        if (route === "settings") return "设置"
        return "全部工具"
    }

    color: Theme.Palette.window
    implicitHeight: Theme.Palette.topBarHeight
    RowLayout {
        anchors.fill: parent
        anchors.leftMargin: Theme.Palette.pageMargin
        anchors.rightMargin: Theme.Palette.pageMargin
        spacing: 18

        Label {
            objectName: "currentPageTitle"
            Accessible.role: Accessible.Heading
            Layout.minimumWidth: 116
            Layout.preferredWidth: 176
            text: root.pageTitle(root.currentPage)
            color: Theme.Palette.textPrimary
            font.family: Theme.Palette.fontFamily
            font.pixelSize: 19
            font.weight: Font.DemiBold
            elide: Text.ElideRight
            verticalAlignment: Text.AlignVCenter
        }

        Item { Layout.fillWidth: true }

        ZDButton {
            id: searchButton
            objectName: "topSearchButton"
            tone: "secondary"
            Layout.fillWidth: false
            Layout.maximumWidth: 440
            Layout.minimumWidth: 280
            Layout.preferredWidth: Math.min(420, Math.max(280, parent.width * 0.32))
            Layout.preferredHeight: Theme.Palette.controlHeight
            leftPadding: 12
            rightPadding: 12
            contentItem: RowLayout {
                spacing: 10
                ZDIcon { Layout.preferredWidth: 18; Layout.preferredHeight: 18; name: "search"; ink: Theme.Palette.textIcon }
                Label {
                    Layout.fillWidth: true
                    text: "搜索功能与已登记对象"
                    color: Theme.Palette.textPlaceholder
                    font.family: Theme.Palette.fontFamily
                    font.pixelSize: Theme.Palette.fontSecondary
                    elide: Text.ElideRight
                }
                Rectangle {
                    radius: 5
                    color: Theme.Palette.surfaceSoft
                    border.color: Theme.Palette.borderSubtle
                    border.width: 1
                    implicitWidth: shortcutHint.implicitWidth + 12
                    implicitHeight: 23
                    Label {
                        id: shortcutHint
                        anchors.centerIn: parent
                        text: "Ctrl+K"
                        color: Theme.Palette.textMuted
                        font.family: Theme.Palette.fontFamily
                        font.pixelSize: Theme.Palette.fontMetadata
                    }
                }
            }
            background: Rectangle {
                radius: Theme.Palette.controlRadius
                color: searchButton.hovered ? Theme.Palette.surfaceHover : Theme.Palette.surface
                border.color: searchButton.activeFocus ? Theme.Palette.focus : Theme.Palette.border
                border.width: searchButton.activeFocus ? 2 : 1
            }
            onClicked: root.openSearch()
        }

        ZDButton {
            id: sessionStatusChip
            objectName: "sessionStatusChip"
            text: "●  " + root.sessionLabel + "  ▾"
            accessibleLabel: "查看当前会话、数据与安全范围"
            tone: "quiet"
            Layout.minimumWidth: sessionStatusTextMetrics.width + 38
            Layout.preferredWidth: sessionStatusTextMetrics.width + 38
            Layout.preferredHeight: 32
            highlighted: true
            background: Rectangle {
                radius: 11
                color: sessionStatusChip.hovered ? Theme.Palette.surfaceAccent : Theme.Palette.surfaceAccentSoft
                border.width: sessionStatusChip.activeFocus ? 2 : 1
                border.color: sessionStatusChip.activeFocus ? Theme.Palette.focus : Theme.Palette.borderAccent
            }
            onClicked: sessionDetailsDialog.open()
        }
    }
    TextMetrics {
        id: sessionStatusTextMetrics
        font.family: Theme.Palette.fontFamily
        font.pixelSize: Theme.Metrics.bodyText
        font.weight: Font.DemiBold
        text: sessionStatusChip.text
    }
    ZDDialog {
        id: sessionDetailsDialog
        objectName: "sessionDetailsDialog"
        title: "本次会话范围"
        modal: true
        focus: true
        width: Math.min(520, Window.window ? Window.window.width - 32 : 520)
        anchors.centerIn: Overlay.overlay
        contentItem: Label {
            objectName: "sessionDetailsText"
            text: root.sessionDetails
            color: Theme.Palette.textBody
            font.family: Theme.Palette.fontFamily
            font.pixelSize: Theme.Metrics.bodyText
            wrapMode: Text.Wrap
        }
        footer: ZDDialogFooter {
            ZDButton { objectName: "closeSessionDetails"; text: "关闭"; onClicked: sessionDetailsDialog.close() }
        }
    }
    Rectangle {
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        height: 1
        color: Theme.Palette.divider
    }
}
