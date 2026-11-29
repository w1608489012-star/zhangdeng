import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "controls" as ZD

ApplicationWindow {
    id: app
    objectName: "mainWindow"
    width: 1366
    height: 768
    minimumWidth: 900
    minimumHeight: 650
    visible: true
    title: "掌灯 · 四次元现代生产力 V0.15 样板"
    color: ZD.Tokens.canvas

    property string themeName: "sky"
    property string densityName: "standard"
    property string route: "home"
    property string selectedWorkspace: "四次元工作台"
    property bool reduceMotionEnabled: false
    property int previewOpenCount: 0
    property int navWidth: width < 1100 ? 190 : 222
    property int pagePad: width < 1100 ? 20 : 32
    property int pageMaxWidth: 1460

    function navigate(next) {
        route = next
        previewDialog.close()
        commandDialog.close()
    }

    function routeLabel(next) {
        if (next === "home") return "工作台"
        if (next === "workspace") return "工作空间"
        if (next === "files") return "文件"
        if (next === "automation") return "自动化"
        if (next === "knowledge") return "资料与技能"
        if (next === "all") return "全部工具"
        if (next === "settings") return "设置"
        if (next === "components") return "组件样板"
        return "工作台"
    }

    onThemeNameChanged: ZD.Tokens.theme = themeName
    onDensityNameChanged: ZD.Tokens.density = densityName
    onReduceMotionEnabledChanged: ZD.Tokens.reducedMotion = reduceMotionEnabled

    Component.onCompleted: {
        ZD.Tokens.theme = themeName
        ZD.Tokens.density = densityName
        ZD.Tokens.reducedMotion = reduceMotionEnabled
    }

    RowLayout {
        anchors.fill: parent
        spacing: 0

        Rectangle {
            id: sideRail
            Layout.preferredWidth: app.navWidth
            Layout.fillHeight: true
            color: ZD.Tokens.railSurface
            border.width: 0

            ColumnLayout {
                anchors.fill: parent
                anchors.leftMargin: 12
                anchors.rightMargin: 12
                anchors.topMargin: 17
                anchors.bottomMargin: 12
                spacing: 13

                RowLayout {
                    Layout.fillWidth: true
                    Layout.leftMargin: 7
                    spacing: 10
                    Rectangle {
                        width: 32; height: 32; radius: 11
                        color: ZD.Tokens.brandGold
                        ZD.ZDLampMark { anchors.centerIn: parent; width: 23; height: 23 }
                    }
                    ColumnLayout {
                        spacing: 0
                        Text { text: "掌灯"; color: ZD.Tokens.ink; font.family: ZD.Tokens.fontFamily; font.pixelSize: 16; font.weight: Font.DemiBold }
                        Text { text: "四次元 · 本地工作台"; color: ZD.Tokens.mutedInk; font.family: ZD.Tokens.fontFamily; font.pixelSize: 10 }
                    }
                }

                ZD.ZDButton {
                    Layout.fillWidth: true
                    tone: "secondary"
                    text: "搜索　Ctrl+K"
                    accessibleLabel: "打开命令面板，Ctrl 加 K"
                    onClicked: commandDialog.open()
                }

                Text {
                    text: "工作空间"
                    color: ZD.Tokens.mutedInk
                    font.family: ZD.Tokens.fontFamily
                    font.pixelSize: 10
                    leftPadding: 10
                }

                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 4
                    ZD.ZDNavItem { objectName: "navHome"; Layout.fillWidth: true; text: "工作台"; glyph: "home"; selected: app.route === "home"; onClicked: app.navigate("home") }
                    ZD.ZDNavItem { objectName: "navWorkspace"; Layout.fillWidth: true; text: "工作空间"; glyph: "workspace"; selected: app.route === "workspace"; onClicked: app.navigate("workspace") }
                    ZD.ZDNavItem { objectName: "navFiles"; Layout.fillWidth: true; text: "文件"; glyph: "files"; selected: app.route === "files"; onClicked: app.navigate("files") }
                    ZD.ZDNavItem { Layout.fillWidth: true; text: "自动化"; glyph: "automation"; selected: app.route === "automation"; onClicked: app.navigate("automation") }
                    ZD.ZDNavItem { Layout.fillWidth: true; text: "资料与技能"; glyph: "knowledge"; selected: app.route === "knowledge"; onClicked: app.navigate("knowledge") }
                    ZD.ZDNavItem { Layout.fillWidth: true; text: "全部工具"; glyph: "all"; selected: app.route === "all"; onClicked: app.navigate("all") }
                }

                Item { Layout.fillHeight: true }

                ZD.ZDCard {
                    Layout.fillWidth: true
                    implicitHeight: 77
                    color: ZD.Tokens.surface
                    border.color: ZD.Tokens.border
                    Column {
                        anchors.fill: parent
                        anchors.margins: 11
                        spacing: 4
                        Text { text: "本地优先"; color: ZD.Tokens.ink; font.family: ZD.Tokens.fontFamily; font.pixelSize: 12; font.weight: Font.DemiBold }
                        Text { text: "决策、授权和执行状态各有来源。"; color: ZD.Tokens.mutedInk; font.family: ZD.Tokens.fontFamily; font.pixelSize: 10; wrapMode: Text.WordWrap; width: parent.width }
                    }
                }

                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 3
                    ZD.ZDNavItem { objectName: "navSettings"; Layout.fillWidth: true; text: "设置"; glyph: "settings"; selected: app.route === "settings"; onClicked: app.navigate("settings") }
                    ZD.ZDNavItem { objectName: "navComponents"; Layout.fillWidth: true; text: "组件样板"; glyph: "all"; selected: app.route === "components"; onClicked: app.navigate("components") }
                }
            }
        }

        Rectangle { Layout.preferredWidth: 1; Layout.fillHeight: true; color: ZD.Tokens.border }

        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 0

            Rectangle {
                Layout.fillWidth: true
                Layout.preferredHeight: 58
                color: ZD.Tokens.canvas
                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: app.pagePad
                    anchors.rightMargin: app.pagePad
                    Text { Layout.fillWidth: true; text: app.route === "home" ? "工作台　/　今天" : app.routeLabel(app.route); color: ZD.Tokens.mutedInk; font.family: ZD.Tokens.fontFamily; font.pixelSize: 12 }
                    ZD.ZDButton { objectName: "themePicker"; tone: "quiet"; text: app.themeName === "sky" ? "蓝天" : "星夜"; onClicked: app.themeName = app.themeName === "sky" ? "night" : "sky" }
                    ZD.ZDButton { objectName: "densityPicker"; tone: "quiet"; text: app.densityName === "standard" ? "标准" : "紧凑"; onClicked: app.densityName = app.densityName === "standard" ? "compact" : "standard" }
                    Rectangle { width: 29; height: 29; radius: 10; color: ZD.Tokens.brandGold; Text { anchors.centerIn: parent; text: "灯"; color: "#554113"; font.pixelSize: 12; font.weight: Font.DemiBold } }
                }
            }

            Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: ZD.Tokens.border }

            Flickable {
                id: pageScroll
                objectName: "pageScroll"
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                contentWidth: width
                contentHeight: pageLoader.item ? pageLoader.item.implicitHeight : height
                boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: ZD.ZDScrollBar { objectName: "pageScrollBar" }

                Loader {
                    id: pageLoader
                    width: Math.min(pageScroll.width, app.pageMaxWidth)
                    x: Math.round((pageScroll.width - width) / 2)
                    sourceComponent: app.route === "home" ? homePage :
                                     app.route === "workspace" ? workspacePage :
                                     app.route === "components" ? componentsPage :
                                     app.route === "settings" ? settingsPage : genericPage
                }
            }
        }
    }

    Component {
        id: homePage
        Item {
            implicitHeight: column.implicitHeight + 54
            Column {
                id: column
                width: parent.width - app.pagePad * 2
                x: app.pagePad
                y: 25
                spacing: 18
                Row {
                    spacing: 8
                Text { text: "本地会话 · 今日"; color: ZD.Tokens.primary; font.family: ZD.Tokens.fontFamily; font.pixelSize: 11; font.weight: Font.DemiBold }
                }
                Text { objectName: "homePageHeadline"; text: "把今天的事情，放进顺手的位置"; color: ZD.Tokens.ink; font.family: ZD.Tokens.fontFamily; font.pixelSize: ZD.Tokens.fontTitle; font.weight: Font.DemiBold; wrapMode: Text.WordWrap; width: parent.width }
                Text { text: "继续上次的工作，或从四次元口袋打开一个工具。"; color: ZD.Tokens.mutedInk; font.family: ZD.Tokens.fontFamily; font.pixelSize: ZD.Tokens.fontBody; wrapMode: Text.WordWrap; width: parent.width }

                GridLayout {
                    objectName: "homeHeroGrid"
                    width: parent.width
                    columns: app.width < 1100 ? 1 : 2
                    rowSpacing: 16
                    columnSpacing: 16

                    ZD.ZDCard {
                        Layout.fillWidth: true
                        Layout.preferredWidth: app.width < 1100 ? parent.width : 1.2
                        Layout.preferredHeight: 206
                        color: ZD.Tokens.surface
                        Column {
                            anchors.fill: parent
                            anchors.margins: 22
                            spacing: 12
                            Text { objectName: "welcomeEyebrow"; text: "今天先做一件重要的事"; color: ZD.Tokens.primary; font.family: ZD.Tokens.fontFamily; font.pixelSize: 11; font.weight: Font.DemiBold }
                            Text { objectName: "welcomeHeadline"; text: "让手边的工作，\n自然地向前一步。"; color: ZD.Tokens.ink; font.family: ZD.Tokens.fontFamily; font.pixelSize: 25; font.weight: Font.DemiBold; lineHeightMode: Text.ProportionalHeight; lineHeight: 1.18 }
                            Text { text: "工作空间、资料和自动化都在本机协作。"; color: ZD.Tokens.mutedInk; font.family: ZD.Tokens.fontFamily; font.pixelSize: 12; wrapMode: Text.WordWrap }
                            Row { spacing: 8
                                ZD.ZDButton { text: "继续：产品规划"; tone: "primary"; onClicked: app.navigate("workspace") }
                                ZD.ZDButton { text: "新建工作空间"; tone: "secondary"; onClicked: previewDialog.open() }
                            }
                        }
                    }

                    ZD.ZDCard {
                        Layout.fillWidth: true
                        Layout.preferredWidth: app.width < 1100 ? parent.width : 0.8
                        Layout.preferredHeight: 206
                        color: ZD.Tokens.surface
                        Column {
                            anchors.fill: parent
                            anchors.margins: 17
                            spacing: 8
                            RowLayout { width: parent.width; Text { Layout.fillWidth: true; text: "四次元口袋"; color: ZD.Tokens.ink; font.family: ZD.Tokens.fontFamily; font.pixelSize: 14; font.weight: Font.DemiBold } Text { text: "四条轻巧入口"; color: ZD.Tokens.mutedInk; font.pixelSize: 10 } }
                            Item {
                                width: parent.width
                                height: 145
                                Rectangle { objectName: "pocketOrbit"; width: 118; height: 118; radius: 59; anchors.centerIn: parent; color: "transparent"; border.color: ZD.Tokens.border; border.width: 1 }
                                Rectangle { width: 88; height: 88; radius: 44; anchors.centerIn: parent; color: "transparent"; border.color: ZD.Tokens.brandGold; border.width: 1; opacity: 0.7 }
                                Rectangle { objectName: "pocketCenter"; width: 58; height: 58; radius: 20; anchors.centerIn: parent; color: ZD.Tokens.brandGold; ZD.ZDLampMark { anchors.centerIn: parent; width: 34; height: 34 } }
                                ZD.ZDButton { objectName: "pocketWorkButton"; anchors.left: parent.left; anchors.top: parent.top; text: "工作"; tone: "quiet"; onClicked: app.navigate("workspace") }
                                ZD.ZDButton { objectName: "pocketKnowledgeButton"; anchors.right: parent.right; anchors.top: parent.top; text: "资料"; tone: "quiet"; onClicked: app.navigate("knowledge") }
                                ZD.ZDButton { objectName: "pocketAutomationButton"; anchors.left: parent.left; anchors.bottom: parent.bottom; text: "自动化"; tone: "quiet"; onClicked: app.navigate("automation") }
                                ZD.ZDButton { objectName: "pocketDevicesButton"; anchors.right: parent.right; anchors.bottom: parent.bottom; text: "设备与协同"; tone: "quiet"; onClicked: app.navigate("all") }
                            }
                        }
                    }
                }

                RowLayout {
                    width: parent.width
                    spacing: 16
                    ZD.ZDCard {
                        Layout.fillWidth: true
                        Layout.preferredWidth: 1.35
                        Layout.preferredHeight: 158
                        color: ZD.Tokens.surface
                        Column {
                            anchors.fill: parent; anchors.margins: 18; spacing: 8
                            RowLayout { width: parent.width; Text { Layout.fillWidth: true; text: "继续工作"; color: ZD.Tokens.ink; font.family: ZD.Tokens.fontFamily; font.pixelSize: 14; font.weight: Font.DemiBold } ZD.ZDButton { text: "查看全部"; tone: "quiet"; onClicked: app.navigate("workspace") } }
                            Rectangle { width: parent.width; height: 45; radius: 9; color: ZD.Tokens.surfaceRaised
                                Row { anchors.fill: parent; anchors.margins: 8; spacing: 9
                                Rectangle { width: 28; height: 28; radius: 8; color: ZD.Tokens.infoSurface; ZD.ZDIcon { anchors.centerIn: parent; name: "workspace"; ink: ZD.Tokens.primary; width: 17; height: 17 } }
                                    Column { anchors.verticalCenter: parent.verticalCenter; spacing: 2; Text { text: "产品规划 · 工作空间"; color: ZD.Tokens.ink; font.pixelSize: 11; font.weight: Font.DemiBold } Text { text: "2 个目标 · 配置 v4"; color: ZD.Tokens.mutedInk; font.pixelSize: 9 } }
                                }
                            }
                            Rectangle { width: parent.width; height: 45; radius: 9; color: "transparent"
                                Row { anchors.fill: parent; anchors.margins: 8; spacing: 9
                                    Rectangle { width: 28; height: 28; radius: 8; color: ZD.Tokens.warningSurface; ZD.ZDIcon { anchors.centerIn: parent; name: "knowledge"; ink: ZD.Tokens.warning; width: 17; height: 17 } }
                                    Column { anchors.verticalCenter: parent.verticalCenter; spacing: 2; Text { text: "本周资料整理"; color: ZD.Tokens.ink; font.pixelSize: 11; font.weight: Font.DemiBold } Text { text: "索引来源需要重新核验"; color: ZD.Tokens.mutedInk; font.pixelSize: 9 } }
                                }
                            }
                        }
                    }
                    ZD.ZDCard {
                        Layout.fillWidth: true
                        Layout.preferredWidth: 0.65
                        Layout.preferredHeight: 158
                        color: ZD.Tokens.surface
                        Column {
                            anchors.fill: parent; anchors.margins: 18; spacing: 9
                            Text { text: "本地状态"; color: ZD.Tokens.ink; font.family: ZD.Tokens.fontFamily; font.pixelSize: 14; font.weight: Font.DemiBold }
                            ZD.ZDStatusBanner { width: parent.width; tone: "success"; title: "会话已就绪"; detail: "仅为合成状态；真实状态来自业务服务。" }
                            Text { text: "配色与布局为离线候选样板。"; color: ZD.Tokens.mutedInk; font.pixelSize: 10; wrapMode: Text.WordWrap; width: parent.width }
                        }
                    }
                }
            }
        }
    }

    Component {
        id: workspacePage
        Item {
            implicitHeight: app.width < 1100 ? 960 : 660
            Column {
                width: parent.width - app.pagePad * 2
                x: app.pagePad; y: 23; spacing: 16
                RowLayout {
                    width: parent.width
                    ColumnLayout { Layout.fillWidth: true; spacing: 4
                        Text { text: "工作空间"; color: ZD.Tokens.ink; font.family: ZD.Tokens.fontFamily; font.pixelSize: ZD.Tokens.fontPage; font.weight: Font.DemiBold }
                        Text { text: "配置与执行分开显示；启动目标前仍需核验并逐次确认。"; color: ZD.Tokens.mutedInk; font.family: ZD.Tokens.fontFamily; font.pixelSize: 12 }
                    }
                    ZD.ZDButton { text: "＋ 新建工作空间"; tone: "primary"; onClicked: previewDialog.open() }
                }
                GridLayout {
                    objectName: "workspaceGrid"
                    width: parent.width
                    columns: app.width < 1100 ? 1 : 2
                    rowSpacing: 13
                    columnSpacing: 13
                    ZD.ZDCard {
                        objectName: "workspaceListCard"
                        Layout.preferredWidth: app.width < 1100 ? parent.width : (parent.width - 13) * 0.28
                        Layout.preferredHeight: app.width < 1100 ? 220 : 450
                        Layout.fillWidth: true
                        color: ZD.Tokens.surface
                        ColumnLayout {
                            anchors.fill: parent; anchors.margins: 13; spacing: 8
                            RowLayout { Layout.fillWidth: true; Text { Layout.fillWidth: true; text: "已保存配置"; color: ZD.Tokens.ink; font.pixelSize: 13; font.weight: Font.DemiBold } Text { text: "3"; color: ZD.Tokens.mutedInk; font.pixelSize: 11 } }
                            ZD.ZDTextField { Layout.fillWidth: true; placeholderText: "筛选工作空间"; Accessible.name: "筛选工作空间" }
                            ListView {
                                id: workspaceList
                                objectName: "workspaceList"
                                Layout.fillWidth: true; Layout.fillHeight: true
                                Layout.bottomMargin: 8
                                model: ["四次元工作台", "内容整理", "周会准备"]
                                spacing: 5
                                clip: true
                                delegate: ZD.ZDNavItem {
                                    required property string modelData
                                    required property int index
                                    width: workspaceList.width
                                    height: 59
                                    text: modelData + "\n" + (index === 0 ? "2 个目标 · 版本 v4" : index === 1 ? "1 个目录 · 版本 v2" : "3 个入口 · 版本 v1")
                                    glyph: "workspace"
                                    selected: app.selectedWorkspace === modelData
                                    onClicked: app.selectedWorkspace = modelData
                                }
                                ScrollBar.vertical: ZD.ZDScrollBar { }
                                footer: Item { objectName: "workspaceListFooter"; width: 1; height: 10 }
                            }
                        }
                    }
                    ZD.ZDCard {
                        objectName: "workspaceDetailCard"
                        Layout.preferredWidth: app.width < 1100 ? parent.width : (parent.width - 13) * 0.72
                        Layout.fillWidth: true
                        Layout.preferredHeight: app.width < 1100 ? 492 : 450
                        color: ZD.Tokens.surface
                        ColumnLayout {
                            anchors.fill: parent; anchors.margins: app.pagePad; spacing: 12
                            RowLayout { Layout.fillWidth: true
                                ColumnLayout { Layout.fillWidth: true; spacing: 4
                                    Text { text: app.selectedWorkspace; color: ZD.Tokens.ink; font.family: ZD.Tokens.fontFamily; font.pixelSize: 19; font.weight: Font.DemiBold }
                                    Text { text: "已保存配置 · 版本 4 · 最近核验 10:42"; color: ZD.Tokens.mutedInk; font.pixelSize: 11 }
                                }
                                Rectangle { objectName: "workspaceStatusOverall"; implicitWidth: 82; implicitHeight: 27; radius: 9; color: ZD.Tokens.successSurface
                                    Text { anchors.centerIn: parent; text: "配置可用"; color: ZD.Tokens.success; font.family: ZD.Tokens.fontFamily; font.pixelSize: 11; font.weight: Font.DemiBold }
                                }
                            }
                            Rectangle { Layout.fillWidth: true; height: 1; color: ZD.Tokens.border }
                            Text { text: "目标顺序"; color: ZD.Tokens.mutedInk; font.pixelSize: 11; font.weight: Font.DemiBold }
                            Repeater {
                                model: ["掌灯资料台", "授权资料目录"]
                                delegate: Rectangle {
                                    required property string modelData
                                    required property int index
                                    Layout.fillWidth: true
                                    height: 58
                                    radius: 10
                                    color: index === 0 ? ZD.Tokens.surfaceRaised : "transparent"
                                    border.color: ZD.Tokens.border; border.width: 1
                                    RowLayout { anchors.fill: parent; anchors.margins: 10; spacing: 10
                                        Rectangle { width: 27; height: 27; radius: 8; color: ZD.Tokens.infoSurface; Text { anchors.centerIn: parent; text: index === 0 ? "01" : "02"; color: ZD.Tokens.primary; font.pixelSize: 10 } }
                                        ColumnLayout { Layout.fillWidth: true; spacing: 3
                                            Text { text: modelData; color: ZD.Tokens.ink; font.pixelSize: 12; font.weight: Font.DemiBold }
                                            Text { text: index === 0 ? "已登记应用 · 独立权限已核验" : "授权目录 · 只读搜索"; color: ZD.Tokens.mutedInk; font.pixelSize: 10 }
                                        }
                                        Rectangle { objectName: "workspaceTargetStatus" + index; implicitWidth: 54; implicitHeight: 24; radius: 8; color: index === 0 ? ZD.Tokens.successSurface : ZD.Tokens.infoSurface
                                            Text { anchors.centerIn: parent; text: index === 0 ? "可用" : "只读"; color: index === 0 ? ZD.Tokens.success : ZD.Tokens.info; font.family: ZD.Tokens.fontFamily; font.pixelSize: 10; font.weight: Font.DemiBold }
                                        }
                                    }
                                }
                            }
                            Item { Layout.fillHeight: true }
                            RowLayout { Layout.fillWidth: true
                                Layout.topMargin: 5
                                ZD.ZDButton { text: "编辑配置"; tone: "secondary" }
                                ZD.ZDButton { text: "启动前预览"; tone: "primary"; objectName: "previewButton"; onClicked: { app.previewOpenCount += 1; previewDialog.open() } }
                                Item { Layout.fillWidth: true }
                                ZD.ZDButton { text: "查看历史"; tone: "quiet" }
                            }
                            Text { text: "预览 ≠ 启动。合成样板不会提交任务。"; color: ZD.Tokens.mutedInk; font.pixelSize: 10 }
                        }
                    }
                }
            }
        }
    }

    Component {
        id: componentsPage
        Item {
            implicitHeight: 880
            Column {
                id: showcase
                width: parent.width - app.pagePad * 2
                x: app.pagePad; y: 24; spacing: 14
                Text { text: "公共组件样板"; color: ZD.Tokens.ink; font.family: ZD.Tokens.fontFamily; font.pixelSize: ZD.Tokens.fontPage; font.weight: Font.DemiBold }
                Text { text: "一套有语义的控件，一致地表达状态。键盘焦点、禁用态与状态说明保留。"; color: ZD.Tokens.mutedInk; font.pixelSize: 12; wrapMode: Text.WordWrap; width: parent.width }
                GridLayout {
                    width: parent.width; columns: app.width < 1100 ? 1 : 2; rowSpacing: 12; columnSpacing: 12
                    ZD.ZDCard { Layout.fillWidth: true; Layout.preferredHeight: 152; color: ZD.Tokens.surface
                        Column { anchors.fill: parent; anchors.margins: 15; spacing: 10
                            Text { text: "按钮层级"; color: ZD.Tokens.ink; font.pixelSize: 13; font.weight: Font.DemiBold }
                            Row { spacing: 7; ZD.ZDButton { objectName: "primaryDemoButton"; text: "主要操作"; tone: "primary" } ZD.ZDButton { text: "次要"; tone: "secondary" } ZD.ZDButton { text: "文字"; tone: "quiet" } ZD.ZDButton { objectName: "dangerDemoButton"; text: "危险操作"; tone: "danger" } }
                            ZD.ZDButton { text: "不可用"; enabled: false; tone: "secondary" }
                        }
                    }
                    ZD.ZDCard { Layout.fillWidth: true; Layout.preferredHeight: 152; color: ZD.Tokens.surface
                        Column { anchors.fill: parent; anchors.margins: 15; spacing: 8
                            Text { text: "输入与选择"; color: ZD.Tokens.ink; font.pixelSize: 13; font.weight: Font.DemiBold }
                            ZD.ZDTextField { objectName: "inputField"; width: parent.width; placeholderText: "搜索工作空间"; Accessible.name: "搜索工作空间" }
                            ZD.ZDComboBox { objectName: "demoCombo"; model: ["全部类别", "工作空间", "资料"] ; width: 220; Accessible.name: "内容类别" }
                        }
                    }
                    ZD.ZDCard { Layout.fillWidth: true; Layout.preferredHeight: 290; color: ZD.Tokens.surface
                        Column { anchors.fill: parent; anchors.margins: 15; spacing: 8
                            Text { text: "状态与权限"; color: ZD.Tokens.ink; font.pixelSize: 13; font.weight: Font.DemiBold }
                            ZD.ZDStatusBanner { width: parent.width; tone: "success"; title: "已保存"; detail: "配置 v4" }
                            ZD.ZDStatusBanner { width: parent.width; tone: "warning"; title: "需核验"; detail: "来源权限状态有独立事实来源。" }
                            ZD.ZDPermissionCard { width: parent.width; title: "应用启动权限"; detail: "仅对当前登记身份有效，调用前再次核验。"; stateText: "单独授权"; allowed: false }
                        }
                    }
                    ZD.ZDCard { Layout.fillWidth: true; Layout.preferredHeight: 190; color: ZD.Tokens.surface
                        Column { anchors.fill: parent; anchors.margins: 15; spacing: 8
                            Text { text: "复选与开关"; color: ZD.Tokens.ink; font.pixelSize: 13; font.weight: Font.DemiBold }
                            ZD.ZDCheckBox { objectName: "demoCheck"; text: "只显示已保存项目" }
                            ZD.ZDSwitch { objectName: "demoSwitch"; text: "减少动态效果"; checked: app.reduceMotionEnabled; onToggled: app.reduceMotionEnabled = checked }
                            ZD.ZDTabButton { text: "已选中的标签页"; checked: true }
                        }
                    }
                }
                ZD.ZDCard {
                    width: parent.width; height: 280; color: ZD.Tokens.surface
                    Column { anchors.fill: parent; anchors.margins: 14; spacing: 7
                        RowLayout { width: parent.width; Text { Layout.fillWidth: true; text: "虚拟化列表 · 10,000 条合成记录"; color: ZD.Tokens.ink; font.pixelSize: 13; font.weight: Font.DemiBold } Text { text: "仅创建可见委托"; color: ZD.Tokens.mutedInk; font.pixelSize: 10 } }
                        ListView {
                            id: virtualList
                            objectName: "virtualList"
                            width: parent.width; height: 235; clip: true; model: 10000; spacing: 3
                            delegate: Rectangle {
                                required property int index
                                objectName: "virtualDelegate"
                                width: virtualList.width; height: 32; radius: 8
                                color: index % 2 ? "transparent" : ZD.Tokens.surfaceRaised
                                Row { anchors.fill: parent; anchors.leftMargin: 10; anchors.rightMargin: 10; spacing: 14
                                    Text { text: "%1".arg((index + 1).toString().padStart(5, "0")); width: 46; color: ZD.Tokens.primary; font.pixelSize: 10; anchors.verticalCenter: parent.verticalCenter }
                                    Text { text: "合成条目 · %1".arg(index + 1); color: ZD.Tokens.ink; font.pixelSize: 10; anchors.verticalCenter: parent.verticalCenter }
                                }
                            }
                            ScrollBar.vertical: ZD.ZDScrollBar { objectName: "virtualScrollBar" }
                        }
                    }
                }
            }
        }
    }

    Component {
        id: settingsPage
        Item {
            implicitHeight: 530
            ColumnLayout { x: app.pagePad; y: 24; width: parent.width - app.pagePad * 2; spacing: 14
                Text { text: "外观与操作"; color: ZD.Tokens.ink; font.family: ZD.Tokens.fontFamily; font.pixelSize: ZD.Tokens.fontPage; font.weight: Font.DemiBold }
                Text { text: "候选样板中的外观偏好不修改业务数据。"; color: ZD.Tokens.mutedInk; font.pixelSize: 12 }
                ZD.ZDCard { Layout.fillWidth: true; Layout.preferredHeight: 180; color: ZD.Tokens.surface
                    ColumnLayout { anchors.fill: parent; anchors.margins: 18; spacing: 10
                        RowLayout { Layout.fillWidth: true; Text { Layout.fillWidth: true; text: "主题"; color: ZD.Tokens.ink } ZD.ZDComboBox { model: ["蓝天", "星夜"]; currentIndex: app.themeName === "sky" ? 0 : 1; onActivated: app.themeName = currentIndex === 0 ? "sky" : "night" } }
                        Rectangle { Layout.fillWidth: true; height: 1; color: ZD.Tokens.border }
                        RowLayout { Layout.fillWidth: true; Text { Layout.fillWidth: true; text: "内容密度"; color: ZD.Tokens.ink } ZD.ZDComboBox { model: ["标准", "紧凑"]; currentIndex: app.densityName === "standard" ? 0 : 1; onActivated: app.densityName = currentIndex === 0 ? "standard" : "compact" } }
                        Rectangle { Layout.fillWidth: true; height: 1; color: ZD.Tokens.border }
                        RowLayout { Layout.fillWidth: true; Text { Layout.fillWidth: true; text: "减少动态效果"; color: ZD.Tokens.ink } ZD.ZDSwitch { checked: app.reduceMotionEnabled; onToggled: app.reduceMotionEnabled = checked } }
                    }
                }
                ZD.ZDStatusBanner { Layout.fillWidth: true; tone: "info"; title: "本地候选状态"; detail: "正式目录与实际权限仍以业务服务回读为准。" }
            }
        }
    }

    Component {
        id: genericPage
        Item {
            implicitHeight: 450
            Column { x: app.pagePad; y: 24; width: parent.width - app.pagePad * 2; spacing: 12
                Text { text: app.route === "all" ? "全部工具" : app.route === "workspace" ? "工作空间" : app.route; color: ZD.Tokens.ink; font.pixelSize: ZD.Tokens.fontPage; font.weight: Font.DemiBold }
                Text { text: "功能入口映射保留43项稳定 UI ID。此原生样板用于展示路由和状态组件。"; color: ZD.Tokens.mutedInk; font.pixelSize: 12; wrapMode: Text.WordWrap; width: parent.width }
                ZD.ZDStatusBanner { width: parent.width; tone: "info"; title: "离线设计样板"; detail: "不连接业务数据库，不提交任务，不访问剪贴板或文件。" }
                ZD.ZDButton { text: "回到工作台"; tone: "secondary"; onClicked: app.navigate("home") }
            }
        }
    }

    Dialog {
        id: previewDialog
        objectName: "previewDialog"
        title: "授权范围确认"
        modal: true
        focus: true
        anchors.centerIn: Overlay.overlay
        width: Math.min(520, app.width - 32)
        padding: 20
        onOpened: forceActiveFocus()
        background: Rectangle { objectName: "previewDialogBackground"; radius: 19; color: ZD.Tokens.surface; border.color: ZD.Tokens.border; border.width: 1 }
        contentItem: ColumnLayout {
            spacing: 12
            RowLayout { Layout.fillWidth: true; spacing: 12
                Rectangle { width: 36; height: 36; radius: 12; color: ZD.Tokens.warningSurface; Text { anchors.centerIn: parent; text: "!"; color: ZD.Tokens.warning; font.bold: true } }
                ColumnLayout { Layout.fillWidth: true; spacing: 3
                    Text { text: "工作空间启动预览"; color: ZD.Tokens.ink; font.pixelSize: 17; font.weight: Font.DemiBold }
                    Text { text: "请核对目标、版本与权限范围"; color: ZD.Tokens.mutedInk; font.pixelSize: 11 }
                }
            }
            Rectangle { Layout.fillWidth: true; implicitHeight: previewDetail.implicitHeight + 22; radius: 10; color: ZD.Tokens.surfaceRaised
                Column { id: previewDetail; anchors.fill: parent; anchors.margins: 11; spacing: 5
                    Text { text: "目标：四次元工作台 · 两个登记目标"; color: ZD.Tokens.ink; font.pixelSize: 11 }
                    Text { text: "版本：工作空间 v4 · 应用身份有效"; color: ZD.Tokens.ink; font.pixelSize: 11 }
                    Text { text: "权限：目录只读 · 运行授权单独确认"; color: ZD.Tokens.ink; font.pixelSize: 11 }
                    Text { text: "本样板只展示预览，不会启动任何对象。"; color: ZD.Tokens.mutedInk; font.pixelSize: 10; wrapMode: Text.WordWrap; width: parent.width }
                }
            }
        }
        footer: Item {
            objectName: "previewDialogFooter"
            implicitHeight: 60
            RowLayout {
                anchors.fill: parent
                anchors.bottomMargin: 18
                spacing: 8
                Item { Layout.fillWidth: true }
                ZD.ZDButton { text: "取消并返回"; tone: "secondary"; onClicked: previewDialog.reject() }
                ZD.ZDButton { text: "确认预览内容"; tone: "primary"; onClicked: { previewDialog.close(); } }
            }
        }
        Keys.onEscapePressed: reject()
    }

    Dialog {
        id: commandDialog
        objectName: "commandDialog"
        modal: true
        focus: true
        anchors.centerIn: Overlay.overlay
        width: Math.min(590, app.width - 30)
        padding: 0
        background: Rectangle { radius: 17; color: ZD.Tokens.surface; border.color: ZD.Tokens.border; border.width: 1 }
        contentItem: ColumnLayout {
            spacing: 0
            ZD.ZDTextField {
                id: commandSearch
                objectName: "commandSearch"
                Layout.fillWidth: true
                placeholderText: "搜索页面、对象或稳定入口"
                Accessible.name: "搜索页面和对象"
                Keys.onEscapePressed: commandDialog.close()
                Keys.onReturnPressed: { app.navigate("workspace") }
            }
            Rectangle { Layout.fillWidth: true; height: 1; color: ZD.Tokens.border }
            ColumnLayout { Layout.fillWidth: true; Layout.margins: 10; spacing: 4
                Repeater {
                    model: ["工作空间　·　配置详情", "文件　·　搜索入口", "个人技能　·　模板", "自动化　·　规则与运行记录"]
                    delegate: ZD.ZDNavItem {
                        required property string modelData
                        required property int index
                        Layout.fillWidth: true
                        text: modelData
                        glyph: "search"
                        onClicked: app.navigate(index === 0 ? "workspace" : index === 1 ? "files" : index === 2 ? "knowledge" : "automation")
                    }
                }
            }
            Rectangle { Layout.fillWidth: true; height: 1; color: ZD.Tokens.border }
            Text { Layout.margins: 12; text: "↑ ↓ 选择　·　Enter 定位　·　Esc 关闭　·　只导航，不执行"; color: ZD.Tokens.mutedInk; font.pixelSize: 10 }
        }
        onOpened: commandSearch.forceActiveFocus()
        Keys.onEscapePressed: close()
    }

    Shortcut {
        sequence: "Ctrl+K"
        context: Qt.ApplicationShortcut
        onActivated: commandDialog.open()
    }
}
