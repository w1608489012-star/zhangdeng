import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ApplicationWindow {
    id: root
    objectName: "v09_window"
    visible: true
    width: 1100
    height: 720
    minimumWidth: 900
    minimumHeight: 650
    title: "掌灯 V2 · Qt Quick 技术样机"
    color: demoBridge.theme === "dark" ? "#1B2230" : "#F6F8FB"
    property color ink: demoBridge.theme === "dark" ? "#E8ECF4" : "#253247"
    property color surface: demoBridge.theme === "dark" ? "#263143" : "#FFFFFF"
    property color accent: "#4D68C8"
    property int inset: demoBridge.density === "compact" ? 12 : 22
    font.family: "Microsoft YaHei"

    RowLayout {
        anchors.fill: parent; spacing: 0
        Rectangle {
            Layout.preferredWidth: 215
            Layout.fillHeight: true
            color: root.surface
            border.color: "#D7E0EB"
            ColumnLayout {
                anchors.fill: parent; anchors.margins: 20; spacing: 15
                Label { text: "掌灯"; font.pixelSize: 23; font.bold: true; color: root.ink }
                Label { text: "独立技术验证样机"; color: "#7D8A9B"; font.pixelSize: 12 }
                Repeater {
                    model: ["首页", "工作空间", "文件工具", "设置中心"]
                    delegate: Button { required property string modelData; Layout.fillWidth: true; text: modelData; highlighted: demoBridge.page === modelData; onClicked: demoBridge.navigate(modelData) }
                }
                Item { Layout.fillHeight: true }
                Label { text: "合成数据 · 不接真实业务"; wrapMode: Text.Wrap; color: "#7D8A9B"; font.pixelSize: 11 }
            }
        }
        ScrollView {
            Layout.fillHeight: true; Layout.fillWidth: true
            contentWidth: availableWidth
            ColumnLayout {
                id: body
                width: parent.width
                spacing: 16
                anchors.margins: root.inset
                Item { height: 1 }
                Label { text: demoBridge.page; font.pixelSize: 26; font.bold: true; color: root.ink; Layout.leftMargin: root.inset }
                Label { text: "A/B/C 技术路线使用相同的四页面、合成数据与安全语义"; color: "#728299"; Layout.leftMargin: root.inset }
                Rectangle { Layout.fillWidth: true; Layout.leftMargin: root.inset; Layout.rightMargin: root.inset; height: 1; color: "#DDE4EF" }
                ColumnLayout {
                    objectName: "v09_page_home"
                    visible: demoBridge.page === "首页"
                    Layout.leftMargin: root.inset; Layout.rightMargin: root.inset; Layout.fillWidth: true; spacing: 12
                    Label { text: "研究基准 · B视觉秩序"; color: root.ink; font.pixelSize: 18 }
                    Label { text: "统一导航、工作空间草稿、文件预览、设置偏好；本样机不执行真实任务。"; color: root.ink; wrapMode: Text.Wrap; Layout.fillWidth: true }
                    Button { text: "查看任务停止演示"; onClicked: demoBridge.cancelDemo() }
                }
                ColumnLayout {
                    objectName: "v09_page_workspace"
                    visible: demoBridge.page === "工作空间"
                    Layout.leftMargin: root.inset; Layout.rightMargin: root.inset; Layout.fillWidth: true; spacing: 12
                    Label { text: "已保存版本：" + demoBridge.saved; color: root.ink; wrapMode: Text.Wrap }
                    Label { objectName: "v09_dirty"; text: "编辑状态：" + (demoBridge.dirty ? "未保存草稿" : "与已保存版一致"); color: demoBridge.dirty ? "#BE7310" : root.ink }
                    TextField { id: workspaceName; Layout.fillWidth: true; text: demoBridge.draft; placeholderText: "工作空间名称"; onTextEdited: demoBridge.edit(text) }
                    RowLayout { Button { text: "保存配置"; onClicked: demoBridge.save() } Button { text: "预览已保存版"; onClicked: demoBridge.previewWorkspace() } }
                    Label { text: "不会启动浏览器或访问目录。"; color: "#7D8A9B" }
                }
                ColumnLayout {
                    objectName: "v09_page_files"
                    visible: demoBridge.page === "文件工具"
                    Layout.leftMargin: root.inset; Layout.rightMargin: root.inset; Layout.fillWidth: true; spacing: 12
                    Label { text: "合成目录：演示/资料（不是真实硬盘路径）"; color: root.ink }
                    TextField { id: fileQuery; Layout.fillWidth: true; text: "报告"; placeholderText: "文件名关键词" }
                    RowLayout { Button { text: "搜索演示数据"; onClicked: demoBridge.searchFiles(fileQuery.text) } Button { text: "重命名预览"; onClicked: demoBridge.previewRename() } Button { text: "模拟确认（不写文件）"; onClicked: demoBridge.confirmRename() } }
                    Button { text: "停止与部分完成结果演示"; onClicked: demoBridge.cancelDemo() }
                }
                ColumnLayout {
                    objectName: "v09_page_settings"
                    visible: demoBridge.page === "设置中心"
                    Layout.leftMargin: root.inset; Layout.rightMargin: root.inset; Layout.fillWidth: true; spacing: 12
                    Label { text: "主题（仅内存演示）"; color: root.ink }
                    RowLayout { Button { text: "浅色"; onClicked: demoBridge.setTheme("light") } Button { text: "深色"; onClicked: demoBridge.setTheme("dark") } }
                    Label { text: "布局密度"; color: root.ink }
                    RowLayout { Button { text: "标准"; onClicked: demoBridge.setDensity("standard") } Button { text: "紧凑"; onClicked: demoBridge.setDensity("compact") } }
                    Button { text: "恢复界面默认（模拟）"; onClicked: demoBridge.resetSettings() }
                }
                Rectangle {
                    Layout.fillWidth: true; Layout.leftMargin: root.inset; Layout.rightMargin: root.inset; Layout.topMargin: 16
                    implicitHeight: statusColumn.implicitHeight + 30; color: root.surface; radius: 12; border.color: "#DDE4EF"
                    ColumnLayout {
                        id: statusColumn; anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top; anchors.margins: 15
                        Label { text: "状态反馈"; font.bold: true; color: root.ink }
                        Label { objectName: "v09_status"; text: demoBridge.status; wrapMode: Text.Wrap; Layout.fillWidth: true; color: root.ink }
                        Label { objectName: "v09_result"; text: demoBridge.result; wrapMode: Text.Wrap; Layout.fillWidth: true; color: root.ink }
                    }
                }
                Item { height: 12 }
            }
        }
    }
}
