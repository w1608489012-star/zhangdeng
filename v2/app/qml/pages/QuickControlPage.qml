import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../theme" as Theme

Item {
    id: root
    objectName: "quickControlPage"
    signal navigate(string route)
    signal openCommands()
    ScrollView {
        objectName: "quickControlScroll"
        anchors.fill: parent
        clip: true
        contentWidth: availableWidth
        ColumnLayout {
            width: parent.width
            spacing: Theme.Palette.contentSpacing
            RowLayout {
                Layout.fillWidth: true
                Layout.leftMargin: Theme.Palette.pageMargin
                Layout.rightMargin: Theme.Palette.pageMargin
                Layout.topMargin: Theme.Palette.pageMargin
                Label { Layout.fillWidth: true; text: "快捷控制"; color: Theme.Palette.textPrimary; font.pixelSize: 24; font.weight: Font.DemiBold }
                Button { objectName: "quickControlBackToFeatures"; text: "全部功能"; onClicked: root.navigate("all") }
            }
            StatusNotice {
                Layout.fillWidth: true
                Layout.leftMargin: Theme.Palette.pageMargin
                Layout.rightMargin: Theme.Palette.pageMargin
                text: "快捷控制复用现有导航与 Ctrl+K 本地命令面板。入口只打开对应页面，不变更模块权限，也不新增命令解析或执行系统。"
            }
            SectionCard {
                Layout.fillWidth: true
                Layout.leftMargin: Theme.Palette.pageMargin
                Layout.rightMargin: Theme.Palette.pageMargin
                title: "常用操作"
                subtitle: "选择后由统一导航守卫处理草稿和未决状态。"
                Flow {
                    Layout.fillWidth: true
                    spacing: 8
                    Repeater {
                        model: [
                            {route:"workspace",label:"工作空间"}, {route:"files",label:"文件工具"},
                            {route:"device",label:"设备"}, {route:"apps",label:"应用与权限"},
                            {route:"running-windows",label:"运行窗口"}, {route:"personal-knowledge",label:"私人资料"},
                            {route:"personal-skills",label:"个人技能卡"}, {route:"settings",label:"设置"}
                        ]
                        delegate: Button {
                            required property var modelData
                            objectName: "quickControlRoute_" + modelData.route
                            text: modelData.label
                            onClicked: root.navigate(modelData.route)
                        }
                    }
                    Button { objectName: "quickControlOpenCommandPalette"; text: "打开 Ctrl+K 命令面板"; highlighted: true; onClicked: root.openCommands() }
                }
            }
            Item { Layout.preferredHeight: 16 }
        }
    }
}
