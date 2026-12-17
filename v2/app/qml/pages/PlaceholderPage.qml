import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../theme" as Theme

Item {
    id: root
    property string pageTitle: ""
    property string description: ""
    objectName: "placeholderPage"
    ScrollView {
        id: scroll
        anchors.fill: parent
        contentWidth: availableWidth
        ColumnLayout {
            width: scroll.availableWidth
            spacing: 18
            Label { text: root.pageTitle; color: Theme.Palette.textPrimary; font.pixelSize: 25; font.weight: Font.Bold; Layout.topMargin: 22; Layout.leftMargin: 28; Layout.rightMargin: 28 }
            StatusNotice { Layout.fillWidth: true; Layout.leftMargin: 28; Layout.rightMargin: 28; warning: true; text: "此功能尚未接入；当前页面不会读取设备、文件、授权或设置数据。" }
            SectionCard {
                Layout.fillWidth: true
                Layout.leftMargin: 28
                Layout.rightMargin: 28
                Layout.bottomMargin: 28
                title: "功能状态"
                subtitle: root.description
                Label { text: "尚未接入"; color: Theme.Palette.warningStatus; font.pixelSize: 15; font.weight: Font.DemiBold }
                Label { text: "此占位页不会读取设备、文件、授权或设置数据。"; color: Theme.Palette.textMuted; font.pixelSize: 12; wrapMode: Text.Wrap; Layout.fillWidth: true }
            }
        }
    }
}
