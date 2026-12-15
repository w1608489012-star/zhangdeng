import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../components/ProductText.js" as ProductText
import "../theme" as Theme

Item {
    Accessible.role: Accessible.Grouping
    Accessible.name: "收藏"
    id: root
    objectName: "favoritesPage"
    signal navigate(string route)
    signal navigateTarget(string route, string kind, string token)
    readonly property var favoritesBridge: typeof favoritesStore !== "undefined" ? favoritesStore : null
    property var favoriteEntries: []
    property var candidateRows: []
    property string selectedCandidateToken: ""
    property string statusText: "常用入口仅保存在本次页面会话；当前没有已添加入口。"
    property string selectedRoute: "home"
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

    function syncPersistentState() {
        if (!favoritesBridge)
            return
        favoriteEntries = favoritesBridge.entries
        candidateRows = favoritesBridge.candidates
        statusText = favoritesBridge.status
        if (candidateRows.length > 0 && selectedCandidateToken.length === 0)
            selectedCandidateToken = String(candidateRows[0].token)
    }

    Component.onCompleted: syncPersistentState()
    Connections {
        target: root.favoritesBridge
        function onChanged() { root.syncPersistentState() }
    }

    function selectSection(value) {
        if (value === "add") {
            addFavoriteDialog.open()
            return true
        }
        return value === "list"
    }

    function addSelected() {
        if (favoritesBridge) {
            const saved = favoritesBridge.addCandidate(selectedCandidateToken)
            syncPersistentState()
            addFavoriteDialog.close()
            return Boolean(saved)
        }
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
        if (favoritesBridge) {
            const moved = favoritesBridge.move(index, delta)
            syncPersistentState()
            return Boolean(moved)
        }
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
        if (favoritesBridge) {
            const removed = favoritesBridge.remove(index)
            syncPersistentState()
            return Boolean(removed)
        }
        if (index < 0 || index >= favoriteEntries.length)
            return false
        var copy = favoriteEntries.slice(0)
        var removed = copy.splice(index, 1)[0]
        favoriteEntries = copy
        statusText = "已从本次会话移除“" + removed.label + "”；原页面与权限未更改。"
        return true
    }

    function renameFavorite(index, label) {
        if (favoritesBridge) {
            const renamed = favoritesBridge.rename(index, String(label))
            syncPersistentState()
            return Boolean(renamed)
        }
        if (index < 0 || index >= favoriteEntries.length || String(label).trim().length < 1)
            return false
        var copy = favoriteEntries.slice(0)
        copy[index] = Object.assign({}, copy[index], {label: String(label).trim()})
        favoriteEntries = copy
        statusText = "常用入口名称已在本次会话更新。"
        return true
    }

    function openFavorite(index) {
        if (!favoritesBridge) {
            if (index >= 0 && index < favoriteEntries.length)
                navigate(favoriteEntries[index].route)
            return index >= 0 && index < favoriteEntries.length
        }
        const item = favoritesBridge.resolve(index)
        if (!item || !item.available) {
            statusText = item && item.availability
                ? ProductText.statusMessage(item.availability) : "入口已失效；没有导航。"
            return false
        }
        navigateTarget(String(item.route), String(item.kind), String(item.token))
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
                Layout.leftMargin: Theme.Metrics.pageInset(root.width)
                Layout.rightMargin: Theme.Metrics.pageInset(root.width)
                Layout.topMargin: Theme.Metrics.pageInset(root.width)
                Item { Layout.fillWidth: true }
                ZDButton { objectName: "favoritesBackToFeatures"; text: "全部功能"; onClicked: root.navigate("all") }
            }
            StatusNotice {
                objectName: "favoritesSessionNotice"
                Layout.fillWidth: true
                Layout.leftMargin: Theme.Metrics.pageInset(root.width)
                Layout.rightMargin: Theme.Metrics.pageInset(root.width)
                text: root.favoritesBridge
                    ? ProductText.statusMessage(root.favoritesBridge.diskStatus) + " 收藏仅保存入口身份与显示名称；打开目标仍经过页面安全守卫，不授予权限。"
                    : "选择、排序和移除只改变本次页面会话中的入口列表。当前页面不连接持久化收藏；导航仍由统一守卫处理，不改变目标权限。"
            }
            SectionCard {
                Layout.fillWidth: true
                Layout.leftMargin: Theme.Metrics.pageInset(root.width)
                Layout.rightMargin: Theme.Metrics.pageInset(root.width)
                flat: true
                ZDButton { objectName: "openAddFavoriteDialog"; text: "添加常用入口"; onClicked: addFavoriteDialog.open() }
                FavoriteEmptyWell {
                    objectName: "favoritesEmptyWell"
                    visible: root.favoriteEntries.length === 0
                    Layout.fillWidth: true
                    labelObjectName: "favoritesEmptyState"
                    message: root.favoritesBridge ? "还没有已保存的常用入口。" : "本次会话尚未添加入口。"
                }
                StatusNotice {
                    objectName: "favoritesActionStatus"
                    Layout.fillWidth: true
                    visible: root.statusText.length > 0
                    text: ProductText.statusMessage(root.statusText)
                    warning: root.statusText.indexOf("失败") >= 0
                        || root.statusText.indexOf("不可用") >= 0
                        || root.statusText.indexOf("失效") >= 0
                }
                Flow {
                    id: favoritesEntriesFlow
                    objectName: "favoritesEntriesFlow"
                    Layout.fillWidth: true
                    spacing: 12
                    Repeater {
                        model: root.favoriteEntries
                        delegate: SectionCard {
                            required property var modelData
                            required property int index
                            objectName: "favoriteRow_" + index
                            width: favoritesEntriesFlow.width >= 920
                                ? Math.floor((favoritesEntriesFlow.width - favoritesEntriesFlow.spacing) / 2)
                                : favoritesEntriesFlow.width
                            title: modelData.label
                            subtitle: {
                                if (!root.favoritesBridge)
                                    return "本次会话入口"
                                const source = String(modelData.source || "")
                                const availability = ProductText.statusMessage(modelData.availability)
                                return [source, availability].filter(function(value) {
                                    return value.length > 0
                                }).join(" · ")
                            }
                            Label {
                                visible: Boolean(root.favoritesBridge)
                                Layout.fillWidth: true
                                text: "对象名称"
                                color: Theme.Palette.textMuted
                            }
                            ZDTextField {
                                id: labelEditor
                                objectName: "favoriteLabel_" + index
                                Layout.fillWidth: true
                                visible: Boolean(root.favoritesBridge)
                                text: modelData.label
                                maximumLength: 120
                            }
                            Flow {
                                Layout.fillWidth: true
                                spacing: 8
                                ZDButton {
                                    objectName: "saveFavoriteLabel_" + index
                                    visible: Boolean(root.favoritesBridge)
                                    text: "保存名称"
                                    onClicked: root.renameFavorite(index, labelEditor.text)
                                }
                                ZDButton {
                                    objectName: "openFavorite_" + index
                                    text: "打开"
                                    enabled: !root.favoritesBridge || modelData.available
                                    onClicked: root.openFavorite(index)
                                }
                                ZDButton {
                                    objectName: "favoriteUp_" + index
                                    text: "上移"
                                    enabled: index > 0
                                    onClicked: root.moveFavorite(index, -1)
                                }
                                ZDButton {
                                    objectName: "favoriteDown_" + index
                                    text: "下移"
                                    enabled: index < root.favoriteEntries.length - 1
                                    onClicked: root.moveFavorite(index, 1)
                                }
                                ZDButton {
                                    objectName: "removeFavorite_" + index
                                    text: "移除"
                                    onClicked: root.removeFavorite(index)
                                }
                            }
                            Label {
                                visible: Boolean(root.favoritesBridge) && !modelData.available
                                Layout.fillWidth: true
                                text: "目标不可用；打开操作已禁用。"
                                color: Theme.Palette.warningText
                                wrapMode: Text.Wrap
                            }
                        }
                    }
                }
            }
            Item { Layout.preferredHeight: 16 }
        }
    }

    ZDDialog {
        id: addFavoriteDialog
        objectName: "addFavoriteDialog"
        modal: true
        title: "添加常用入口"
        width: Math.min(root.width - 40, 480)
        anchors.centerIn: Overlay.overlay
        standardButtons: Dialog.NoButton
        contentItem: ColumnLayout {
            spacing: 8
            Label {
                Layout.fillWidth: true
                text: root.favoritesBridge
                    ? "选择功能入口、已登记应用、授权目录、工作空间或个人技能卡。收藏只保存对象身份和显示名称，不授权、不启动目标。"
                    : "选择要加入本次会话常用列表的掌灯页面。该操作不授予权限或执行目标。"
                color: Theme.Palette.textBody
                wrapMode: Text.Wrap
            }
            ZDComboBox {
                accessibleLabel: "选择收藏入口"
                objectName: "favoriteRouteChoice"
                Layout.fillWidth: true
                model: root.favoritesBridge ? root.candidateRows : root.choices
                textRole: "label"
                onActivated: {
                    if (root.favoritesBridge && root.candidateRows[currentIndex])
                        root.selectedCandidateToken = String(root.candidateRows[currentIndex].token)
                    else if (root.choices[currentIndex])
                        root.selectedRoute = root.choices[currentIndex].route
                }
                Component.onCompleted: {
                    if (root.favoritesBridge && root.candidateRows.length > 0)
                        root.selectedCandidateToken = String(root.candidateRows[0].token)
                }
            }
        }
        footer: RowLayout {
            ZDButton { objectName: "cancelAddFavorite"; text: "取消"; onClicked: addFavoriteDialog.close() }
            Item { Layout.fillWidth: true }
            ZDButton { objectName: "confirmAddFavorite"; text: root.favoritesBridge ? "保存常用入口" : "添加到本次会话"; highlighted: true; onClicked: root.addSelected() }
        }
    }
}
