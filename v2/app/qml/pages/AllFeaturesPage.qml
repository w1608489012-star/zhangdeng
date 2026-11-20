import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../theme" as Theme

Item {
    id: root
    objectName: "allFeaturesPage"
    signal openKnowledge()

    ScrollView {
        id: allScroll
        anchors.fill: parent
        contentWidth: availableWidth
        ColumnLayout {
            width: allScroll.availableWidth
            spacing: 16
            Label {
                text: "功能目录"
                color: Theme.Palette.textPrimary
                font.pixelSize: 25
                font.weight: Font.Bold
                Layout.topMargin: 24
                Layout.leftMargin: 28
                Layout.rightMargin: 28
            }
            SectionCard {
                Layout.fillWidth: true
                Layout.leftMargin: 28
                Layout.rightMargin: 28
                title: "私人闪记"
                subtitle: "把临时想法记录在独立的本地私人资料库中。"
                StatusNotice {
                    warning: !personalKnowledge.enabled
                    text: personalKnowledge.enabled
                        ? "当前已接入隔离实验；数据仅写入本次临时私人资料库，正常退出后清理。请勿输入真实私人信息。"
                        : "当前模式未接入私人闪记；不会读取、创建或修改私人资料库。"
                    Layout.fillWidth: true
                }
                Label {
                    text: personalKnowledge.enabled
                        ? "支持本地搜索、草稿保护、保存预览确认和明确删除。"
                        : "需要显式启动私人闪记隔离实验后才能使用。"
                    color: Theme.Palette.textMuted
                    font.pixelSize: 12
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }
                Button {
                    objectName: "openPersonalKnowledge"
                    text: "打开私人闪记"
                    enabled: personalKnowledge.enabled
                    highlighted: true
                    onClicked: root.openKnowledge()
                }
            }
            SectionCard {
                Layout.fillWidth: true
                Layout.leftMargin: 28
                Layout.rightMargin: 28
                Layout.bottomMargin: 28
                title: "其他功能"
                subtitle: "其余目录能力仍按各自实际接入状态提供；本批不以静态入口宣称功能完成。"
            }
        }
    }
}
