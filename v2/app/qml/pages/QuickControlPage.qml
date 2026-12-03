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

    function insightAvailable() {
        return typeof scenarioInsight !== "undefined" && scenarioInsight && scenarioInsight.enabled
    }

    function currentInsightSnapshot() {
        return insightAvailable() ? scenarioInsight.snapshot : ({ paused: false, doNotDisturb: false })
    }
    ScrollView {
        objectName: "quickControlScroll"
        anchors.fill: parent
        clip: true
        ScrollBar.vertical: ZDScrollBar { policy: ScrollBar.AsNeeded }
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
                ZDButton { objectName: "quickControlBackToFeatures"; text: "全部功能"; onClicked: root.navigate("all") }
            }
            StatusNotice {
                Layout.fillWidth: true
                Layout.leftMargin: Theme.Palette.pageMargin
                Layout.rightMargin: Theme.Palette.pageMargin
                text: "快捷控制复用现有导航与 Ctrl+K 本地命令面板。入口只打开对应页面，不变更模块权限，也不新增命令解析或执行系统。"
            }
            SectionCard {
                objectName: "quickControlCoordinationSection"
                Layout.fillWidth: true
                Layout.leftMargin: Theme.Palette.pageMargin
                Layout.rightMargin: Theme.Palette.pageMargin
                title: "建议与提醒控制"
                subtitle: "只改变本地协调偏好，不会暂停底层任务或自动处理提醒。"
                RowLayout {
                    Layout.fillWidth: true
                    ZDButton {
                        objectName: "quickControlRefreshCoordination"
                        text: "读取当前状态"
                        enabled: root.insightAvailable()
                        onClicked: scenarioInsight.refresh()
                    }
                    ZDCheckBox {
                        objectName: "quickControlPauseSuggestions"
                        text: "暂停建议更新"
                        enabled: root.insightAvailable()
                        checked: Boolean(root.currentInsightSnapshot().paused)
                        onToggled: if (root.insightAvailable())
                            scenarioInsight.setGlobalControls(checked, root.currentInsightSnapshot().doNotDisturb)
                    }
                    ZDCheckBox {
                        objectName: "quickControlDoNotDisturb"
                        text: "免打扰"
                        enabled: root.insightAvailable()
                        checked: Boolean(root.currentInsightSnapshot().doNotDisturb)
                        onToggled: if (root.insightAvailable())
                            scenarioInsight.setGlobalControls(root.currentInsightSnapshot().paused, checked)
                    }
                }
                Label {
                    objectName: "quickControlCoordinationStatus"
                    Layout.fillWidth: true
                    wrapMode: Text.Wrap
                    color: Theme.Palette.textMuted
                    text: root.insightAvailable()
                        ? scenarioInsight.status
                        : "当前会话未连接协调偏好；没有读取或修改提醒状态。"
                }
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
                        delegate: ZDButton {
                            required property var modelData
                            objectName: "quickControlRoute_" + modelData.route
                            text: modelData.label
                            onClicked: root.navigate(modelData.route)
                        }
                    }
                    ZDButton { objectName: "quickControlOpenCommandPalette"; text: "打开 Ctrl+K 命令面板"; highlighted: true; onClicked: root.openCommands() }
                }
            }
            Item { Layout.preferredHeight: 16 }
        }
    }
}
