import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../theme" as Theme

Item {
    id: root
    objectName: "favoritesPage"
    signal navigate(string route)
    property var favoriteEntries: []
    property string statusText: "常用入口仅保存在本次页面会话；当前没有已添加入口。"
    readonly property var choices: [
        {route:"home",label:"工作台"}, {route:"workspace",label:"工作空间"},
        {route:"files",label:"文件工具"}, {route:"device",label:"设备监测"},
        {route:"apps",label:"应用与权限"}, {route:"running-windows",label:"运行窗口"},
        {route:"settings",label:"设置与状态"}, {route:"personal-knowledge",label:"私人资料"},
        {route:"personal-skills",label:"个人技能卡"}, {route:"automation",label:"自动化规则"},
        {route:"workflow-center",label:"工作流中心"}, {route:"coordination",label:"协调与洞察"},
        {route:"quick-control",label:"快捷控制"}, {route:"skills-catalog",label:"通用技能目录"},
        {route:"clipboard",label:"剪贴板文本"}
    ]
    property string selectedRoute: "home"

    function selectSection(value) {
        if (value === "add") {
            addFavoriteDialog.open()
            return true
        }
        if (value === "list")
            return true
        return false
    }
    function addSelected() {
        for (var i = 0; i < favoriteEntries.length; i++) {
            if (favoriteEntries[i].route === selectedRoute) {
                statusText = "该入口已在当前会话常用列表中。"
                addFavoriteDialog.close()
                return false
            }
        }
        var label = selectedRoute
        for (var j = 0; j < choices.length; j++)
            if (choices[j].route === selectedRoute) label = choices[j].label
        favoriteEntries = favoriteEntries.concat([{route:selectedRoute, label:label}])
        statusText = "已添加“" + label + "”到本次会话；关闭应用后不保留，也不改变权限。"
        addFavoriteDialog.close()
        return true
    }
    function moveFavorite(index, delta) {
        var target = index + delta
        if (target < 0 || target >= favoriteEntries.length)
            return false
        var copy = favoriteEntries.slice(0)
        var item = copy[index]
        copy[index] = copy[target]
        copy[target] = item
        favoriteEntries = copy
        statusText = "常用入口顺序已在本次会话更新。"
        return true
    }
    function removeFavorite(index) {
        if (index < 0 || index >= favoriteEntries.length)
            return false
        var copy = favoriteEntries.slice(0)
        var removed = copy.splice(index, 1)[0]
        favoriteEntries = copy
        statusText = "已从本次会话移除“" + removed.label + "”；原页面与权限未更改。"
        return true
    }

    ScrollView {
        objectName: "favoritesPageScroll"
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
                Label { Layout.fillWidth: true; text: "常用入口"; color: Theme.Palette.textPrimary; font.pixelSize: 24; font.weight: Font.DemiBold }
                Button { objectName: "favoritesBackToFeatures"; text: "全部功能"; onClicked: root.navigate("all") }
            }
            StatusNotice {
                objectName: "favoritesSessionNotice"
                Layout.fillWidth: true
                Layout.leftMargin: Theme.Palette.pageMargin
                Layout.rightMargin: Theme.Palette.pageMargin
                text: "选择、排序和移除只改变本次页面会话中的入口列表。当前尚无常用入口偏好存储；导航仍由统一守卫处理，不改变目标权限。"
            }
            SectionCard {
                Layout.fillWidth: true
                Layout.leftMargin: Theme.Palette.pageMargin
                Layout.rightMargin: Theme.Palette.pageMargin
                title: "我的入口"
                subtitle: root.statusText
                Button { objectName: "openAddFavoriteDialog"; text: "添加常用入口"; onClicked: addFavoriteDialog.open() }
                Label {
                    objectName: "favoritesEmptyState"
                    visible: root.favoriteEntries.length === 0
                    Layout.fillWidth: true
                    text: "本次会话尚未添加入口。"
                    color: Theme.Palette.textMuted
                }
                Repeater {
                    model: root.favoriteEntries
                    delegate: RowLayout {
                        required property var modelData
                        required property int index
                        objectName: "favoriteRow_" + index
                        Layout.fillWidth: true
                        Label { Layout.fillWidth: true; text: modelData.label; color: Theme.Palette.textPrimary; elide: Text.ElideRight }
                        Button { objectName: "openFavorite_" + index; text: "打开"; onClicked: root.navigate(modelData.route) }
                        Button { objectName: "favoriteUp_" + index; text: "上移"; enabled: index > 0; onClicked: root.moveFavorite(index, -1) }
                        Button { objectName: "favoriteDown_" + index; text: "下移"; enabled: index < root.favoriteEntries.length - 1; onClicked: root.moveFavorite(index, 1) }
                        Button { objectName: "removeFavorite_" + index; text: "移除"; onClicked: root.removeFavorite(index) }
                    }
                }
            }
            Item { Layout.preferredHeight: 16 }
        }
    }

    Dialog {
        id: addFavoriteDialog
        objectName: "addFavoriteDialog"
        modal: true
        title: "添加常用入口"
        width: Math.min(root.width - 40, 480)
        anchors.centerIn: Overlay.overlay
        standardButtons: Dialog.NoButton
        contentItem: ColumnLayout {
            spacing: 8
            Label { Layout.fillWidth: true; text: "选择要加入本次会话常用列表的掌灯页面。该操作不授予权限或执行目标。"; color: Theme.Palette.textBody; wrapMode: Text.Wrap }
            ComboBox {
                objectName: "favoriteRouteChoice"
                Layout.fillWidth: true
                model: root.choices
                textRole: "label"
                onActivated: root.selectedRoute = root.choices[currentIndex].route
            }
        }
        footer: RowLayout {
            Button { objectName: "cancelAddFavorite"; text: "取消"; onClicked: addFavoriteDialog.close() }
            Item { Layout.fillWidth: true }
            Button { objectName: "confirmAddFavorite"; text: "添加到本次会话"; highlighted: true; onClicked: root.addSelected() }
        }
    }
}
