pragma ComponentBehavior: Bound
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

    color: Theme.Palette.surface
    implicitHeight: Theme.Palette.topBarHeight
    RowLayout {
        anchors.fill: parent
        anchors.leftMargin: Theme.Metrics.pageInset(root.width)
        anchors.rightMargin: Theme.Metrics.pageInset(root.width)
        spacing: Theme.Palette.gap3

        Label {
            objectName: "currentPageTitle"
            Accessible.role: Accessible.Heading
            Layout.minimumWidth: 116
            Layout.preferredWidth: 176
            Layout.maximumWidth: 210
            text: root.pageTitle(root.currentPage)
            color: Theme.Palette.textPrimary
            font.family: Theme.Palette.fontFamily
            font.pixelSize: Theme.Metrics.pageTitle
            font.weight: Font.Bold
            elide: Text.ElideRight
            verticalAlignment: Text.AlignVCenter
        }

        Item { Layout.fillWidth: true }

        ZDButton {
            id: searchButton
            objectName: "topSearchButton"
            tone: "secondary"
            Layout.fillWidth: true
            Layout.maximumWidth: 420
            Layout.minimumWidth: 220
            Layout.preferredWidth: Math.min(420, Math.max(220, parent.width * 0.32))
            Layout.preferredHeight: Theme.Palette.controlHeight
            leftPadding: 12
            rightPadding: 12
            accessibleLabel: "搜索功能与已登记对象，快捷键 Ctrl+K"
            contentItem: RowLayout {
                spacing: Theme.Palette.gap2
                ZDIcon {
                    Layout.preferredWidth: 18
                    Layout.preferredHeight: 18
                    name: "search"
                    ink: Theme.Palette.textIcon
                }
                Label {
                    Layout.fillWidth: true
                    Layout.minimumWidth: 0
                    text: "搜索功能与已登记对象"
                    color: Theme.Palette.textPlaceholder
                    font.family: Theme.Palette.fontFamily
                    font.pixelSize: Theme.Palette.fontSecondary
                    elide: Text.ElideRight
                }
                Row {
                    spacing: 3
                    Rectangle {
                        radius: 5
                        color: Theme.Palette.surfaceSoft
                        border.color: Theme.Palette.borderSubtle
                        border.width: 1
                        implicitWidth: ctrlHint.implicitWidth + 12
                        implicitHeight: 23
                        Label {
                            id: ctrlHint
                            anchors.centerIn: parent
                            text: "Ctrl"
                            color: Theme.Palette.textMuted
                            font.family: Theme.Palette.fontFamily
                            font.pixelSize: Theme.Palette.fontMetadata
                        }
                    }
                    Rectangle {
                        radius: 5
                        color: Theme.Palette.surfaceSoft
                        border.color: Theme.Palette.borderSubtle
                        border.width: 1
                        implicitWidth: keyHint.implicitWidth + 12
                        implicitHeight: 23
                        Label {
                            id: keyHint
                            anchors.centerIn: parent
                            text: "K"
                            color: Theme.Palette.textMuted
                            font.family: Theme.Palette.fontFamily
                            font.pixelSize: Theme.Palette.fontMetadata
                        }
                    }
                }
            }
            onClicked: root.openSearch()
        }

        ZDButton {
            id: sessionStatusChip
            objectName: "sessionStatusChip"
            text: root.sessionLabel
            accessibleLabel: "查看当前会话、数据与安全范围"
            tone: "quiet"
            Layout.minimumWidth: sessionStatusTextMetrics.width + 72
            Layout.preferredWidth: sessionStatusTextMetrics.width + 72
            Layout.maximumWidth: 260
            Layout.preferredHeight: Theme.Palette.controlHeight
            contentItem: RowLayout {
                anchors.fill: parent
                anchors.leftMargin: sessionStatusChip.leftPadding
                anchors.rightMargin: sessionStatusChip.rightPadding
                spacing: Theme.Palette.gap2
                StatusDot {
                    state: "neutral"
                    Layout.preferredWidth: 8
                    Layout.preferredHeight: 8
                }
                Label {
                    objectName: "sessionStatusLabel"
                    Layout.fillWidth: true
                    Layout.minimumWidth: 0
                    text: root.sessionLabel
                    color: Theme.Palette.textSecondary
                    font.family: Theme.Palette.fontFamily
                    font.pixelSize: Theme.Palette.fontMetadata
                    font.weight: Font.DemiBold
                    elide: Text.ElideRight
                }
                ZDIcon {
                    Layout.preferredWidth: 13
                    Layout.preferredHeight: 13
                    name: "chevron-down"
                    ink: Theme.Palette.textMuted
                }
            }
            onClicked: sessionDetailsDialog.open()
        }
    }
    TextMetrics {
        id: sessionStatusTextMetrics
        font.family: Theme.Palette.fontFamily
        font.pixelSize: Theme.Palette.fontMetadata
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
