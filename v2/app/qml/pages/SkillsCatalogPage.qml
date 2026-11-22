import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../theme" as Theme

Item {
    id: root
    objectName: "genericSkillsCatalogPage"
    signal navigate(string route)
    readonly property var entries: typeof skillCatalog !== "undefined" && skillCatalog
        ? skillCatalog.items : []
    ScrollView {
        objectName: "skillsCatalogScroll"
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
                Label { Layout.fillWidth: true; text: "通用技能目录"; color: Theme.Palette.textPrimary; font.pixelSize: 24; font.weight: Font.DemiBold }
                Button { objectName: "skillsCatalogBackToFeatures"; text: "全部功能"; onClicked: root.navigate("all") }
            }
            StatusNotice {
                objectName: "skillsCatalogNotice"
                Layout.fillWidth: true
                Layout.leftMargin: Theme.Palette.pageMargin
                Layout.rightMargin: Theme.Palette.pageMargin
                warning: true
                text: "此目录显示应用随附的技能声明，不代表技能已启用或具备执行资格。当前页面只读；个人技能卡由另一模块管理，本目录不能启动任意技能。"
            }
            Repeater {
                model: root.entries
                delegate: SectionCard {
                    required property var modelData
                    objectName: "genericSkill_" + modelData.skill_id
                    Layout.fillWidth: true
                    Layout.leftMargin: Theme.Palette.pageMargin
                    Layout.rightMargin: Theme.Palette.pageMargin
                    title: modelData.name + " · v" + modelData.version
                    subtitle: modelData.purpose
                    ColumnLayout {
                        Layout.fillWidth: true
                        Label { Layout.fillWidth: true; text: "来源：" + modelData.source; color: Theme.Palette.textMuted; wrapMode: Text.Wrap }
                        Label { Layout.fillWidth: true; text: "声明权限：" + modelData.permissions.join("、"); color: Theme.Palette.textBody; wrapMode: Text.Wrap }
                        Label { Layout.fillWidth: true; text: "启用状态：" + modelData.enabled_status; color: Theme.Palette.warningStatus; wrapMode: Text.Wrap }
                        Label { Layout.fillWidth: true; text: "执行资格：" + modelData.execution_eligibility; color: Theme.Palette.warningStatus; wrapMode: Text.Wrap }
                    }
                }
            }
            StatusNotice {
                visible: root.entries.length === 0
                Layout.fillWidth: true
                Layout.leftMargin: Theme.Palette.pageMargin
                Layout.rightMargin: Theme.Palette.pageMargin
                warning: true
                text: "技能清单不可用；当前无法读取声明。"
            }
            Item { Layout.preferredHeight: 16 }
        }
    }
}
