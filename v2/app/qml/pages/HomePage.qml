import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../theme" as Theme

Item {
    id: root
    objectName: "homePage"
    signal navigate(string route)

    ListModel {
        id: quickEntries
        ListElement { route: "workspace"; label: "工作空间"; note: "编辑合成草稿并预览已保存版本" }
        ListElement { route: "files"; label: "文件工具"; note: "尚未接入" }
        ListElement { route: "device"; label: "设备监测"; note: "尚未接入" }
        ListElement { route: "settings"; label: "设置与状态"; note: "尚未接入" }
    }

    ScrollView {
        id: scroll
        anchors.fill: parent
        clip: true
        contentWidth: availableWidth
        ColumnLayout {
            width: scroll.availableWidth
            spacing: 18

            ColumnLayout {
                Layout.fillWidth: true
                Layout.leftMargin: 28
                Layout.rightMargin: 28
                Layout.topMargin: 22
                spacing: 5
                Label { text: "本机工作台"; color: Theme.Palette.textPrimary; font.pixelSize: 27; font.weight: Font.Bold }
                Label { text: "查看设备状态、继续整理工作空间。当前只展示已接入的合成信息。"; color: Theme.Palette.textMuted; font.pixelSize: 13; wrapMode: Text.Wrap; Layout.fillWidth: true }
            }

            StatusNotice {
                Layout.fillWidth: true
                Layout.leftMargin: 28
                Layout.rightMargin: 28
                text: "SHELL01 隔离样机 · 使用合成数据；不会启动应用、访问本机文件或写入数据库。"
            }

            GridLayout {
                Layout.fillWidth: true
                Layout.leftMargin: 28
                Layout.rightMargin: 28
                columns: width >= 820 ? 2 : 1
                columnSpacing: 16
                rowSpacing: 16
                SectionCard {
                    Layout.fillWidth: true
                    title: "设备状态"
                    subtitle: "真实设备监测尚未接入"
                    Label { text: shell.homeDeviceStatus; color: Theme.Palette.dataText; font.pixelSize: 13; wrapMode: Text.Wrap; Layout.fillWidth: true }
                    Label { text: "CPU、内存与设备趋势：尚未采样"; color: Theme.Palette.metricMuted; font.pixelSize: 11; wrapMode: Text.Wrap; Layout.fillWidth: true }
                }
                SectionCard {
                    Layout.fillWidth: true
                    title: "运行概览"
                    subtitle: "本轮没有接入任务执行器"
                    Label { text: shell.homeRunStatus; color: Theme.Palette.dataText; font.pixelSize: 13; wrapMode: Text.Wrap; Layout.fillWidth: true }
                    Label { text: "已完成、运行中与待处理数量：尚未接入"; color: Theme.Palette.metricMuted; font.pixelSize: 11; wrapMode: Text.Wrap; Layout.fillWidth: true }
                }
            }

            SectionCard {
                Layout.fillWidth: true
                Layout.leftMargin: 28
                Layout.rightMargin: 28
                title: "常用入口"
                subtitle: "可打开本轮样机页面；尚未实现的模块会明确显示状态。"
                Flow {
                    Layout.fillWidth: true
                    spacing: 10
                    Repeater {
                        model: quickEntries
                        delegate: Button {
                            id: entry
                            required property string route
                            required property string label
                            required property string note
                            objectName: "quick_" + route
                            width: Math.min(implicitWidth, root.width - 90)
                            height: 76
                            padding: 12
                            contentItem: ColumnLayout {
                                spacing: 4
                                Label { text: entry.label; color: Theme.Palette.cardInk; font.pixelSize: 13; font.weight: Font.DemiBold }
                                Label { text: entry.note; color: Theme.Palette.quickText; font.pixelSize: 10; wrapMode: Text.Wrap; Layout.fillWidth: true }
                            }
                            background: Rectangle {
                                radius: 9
                                color: entry.hovered ? Theme.Palette.surfaceInfo : Theme.Palette.surface
                                border.color: entry.activeFocus ? Theme.Palette.focus : Theme.Palette.borderSoft
                                border.width: entry.activeFocus ? 2 : 1
                            }
                            onClicked: root.navigate(route)
                        }
                    }
                }
            }

            SectionCard {
                Layout.fillWidth: true
                Layout.leftMargin: 28
                Layout.rightMargin: 28
                Layout.bottomMargin: 24
                title: "近期记录"
                subtitle: "仅呈现可核实并已采样的记录"
                Label { text: shell.homeRecentStatus; color: Theme.Palette.dataMuted; font.pixelSize: 13; Layout.fillWidth: true }
            }
        }
    }
}
