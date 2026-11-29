import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ApplicationWindow {
    id: window
    objectName: "spikeWindow"
    visible: true
    width: 1100
    height: 720
    minimumWidth: 760
    minimumHeight: 560
    title: "掌灯 V2 · 原生 QML Spike"

    property string themeName: "sky"
    property string densityName: "standard"
    property bool compact: densityName === "compact"
    property int liveDelegates: 0
    property int peakDelegates: 0
    property int previewOpenCount: 0
    property color effectiveWindowColor: palette.window
    property color effectiveTextColor: palette.windowText
    property string lastInput: ""
    property string lastKey: ""
    property int spacingUnit: compact ? 8 : 13
    property color skyWindow: "#d8effd"
    property color skySurface: "#ffffff"
    property color skyInk: "#182c40"
    property color skyMuted: "#526575"
    property color nightWindow: "#0a1a32"
    property color nightSurface: "#192a3a"
    property color nightInk: "#ecf5ff"
    property color nightMuted: "#b7c8d8"
    property string effectiveFontFamily: font.family

    color: themeName === "night" ? nightWindow : skyWindow
    palette.window: color
    palette.windowText: themeName === "night" ? nightInk : skyInk
    palette.base: themeName === "night" ? nightSurface : skySurface
    palette.text: themeName === "night" ? nightInk : skyInk
    palette.button: themeName === "night" ? "#20364a" : "#f1f8fd"
    palette.buttonText: themeName === "night" ? nightInk : skyInk
    palette.highlight: themeName === "night" ? "#305779" : "#d9effe"
    palette.highlightedText: themeName === "night" ? nightInk : skyInk
    palette.mid: themeName === "night" ? "#526a80" : "#70879b"

    onLiveDelegatesChanged: peakDelegates = Math.max(peakDelegates, liveDelegates)

    font.family: "Microsoft YaHei"
    font.pointSize: compact ? 10 : 11

    header: ToolBar {
        background: Rectangle { color: window.themeName === "night" ? "#122944" : "#075d99" }
        RowLayout {
            anchors.fill: parent
            anchors.margins: window.spacingUnit
            spacing: window.spacingUnit
            Item {
                objectName: "lampMark"
                width: 28; height: 28
                Rectangle { width: 18; height: 18; radius: 9; color: "#f5c752"; anchors.horizontalCenter: parent.horizontalCenter; y: 1 }
                Rectangle { width: 10; height: 7; radius: 3; color: "#d7edf9"; anchors.horizontalCenter: parent.horizontalCenter; y: 15 }
                Rectangle { width: 3; height: 6; color: "#d7edf9"; anchors.horizontalCenter: parent.horizontalCenter; y: 21 }
            }
            Label { text: "掌灯"; color: "#eaf7ff"; font.bold: true; font.pixelSize: window.compact ? 15 : 18 }
            Label { text: "原生界面样板 · 合成数据"; color: "#d8edff"; Layout.fillWidth: true }
            ComboBox {
                objectName: "themePicker"
                model: ["蓝天", "星夜"]
                currentIndex: window.themeName === "night" ? 1 : 0
                onActivated: window.themeName = currentIndex === 1 ? "night" : "sky"
                Accessible.name: "主题"
            }
            ComboBox {
                objectName: "densityPicker"
                model: ["标准", "紧凑"]
                currentIndex: window.compact ? 1 : 0
                onActivated: window.densityName = currentIndex === 1 ? "compact" : "standard"
                Accessible.name: "内容密度"
            }
        }
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: window.spacingUnit * 1.5
        spacing: window.spacingUnit

        RowLayout {
            Layout.fillWidth: true
            Label {
                text: "界面基础组件"
                font.pixelSize: window.compact ? 20 : 24
                font.bold: true
                color: window.themeName === "night" ? window.nightInk : window.skyInk
                Accessible.name: "页面标题"
            }
            Item { Layout.fillWidth: true }
            Label { text: window.themeName + " · " + window.densityName; color: window.themeName === "night" ? window.nightMuted : window.skyMuted }
        }

        RowLayout {
            Layout.fillWidth: true
            Layout.preferredHeight: window.compact ? 142 : 174
            Layout.fillHeight: false
            Layout.maximumHeight: window.compact ? 142 : 174
            spacing: window.spacingUnit

            Frame {
                Layout.fillWidth: true
                Layout.fillHeight: true
                background: Rectangle { color: window.themeName === "night" ? window.nightSurface : window.skySurface; radius: 12; border.color: window.themeName === "night" ? "#34475a" : "#d6e4ee" }
                ColumnLayout {
                    anchors.fill: parent
                    Label { text: "输入、选择与焦点"; font.bold: true; color: window.palette.text }
                    TextField { objectName: "inputField"; Layout.fillWidth: true; placeholderText: "合成输入，不保存到磁盘"; onTextChanged: window.lastInput = text; Accessible.name: "合成文本输入" }
                    RowLayout {
                        Button {
                            objectName: "previewButton"
                            text: "打开确认预览"
                            Accessible.name: "打开确认预览"
                            Keys.priority: Keys.BeforeItem
                            Keys.onPressed: function(event) {
                                if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter) {
                                    event.accepted = true
                                    click()
                                }
                            }
                            onClicked: {
                                window.previewOpenCount += 1
                                previewDialog.open()
                            }
                        }
                        Button { objectName: "cancelButton"; text: "取消"; onClicked: statusLabel.text = "已取消；没有业务写入" }
                    }
                    Label { id: statusLabel; text: "等待操作"; color: window.palette.text }
                }
            }

            Frame {
                Layout.preferredWidth: 310
                Layout.fillHeight: true
                background: Rectangle { color: window.themeName === "night" ? window.nightSurface : window.skySurface; radius: 12; border.color: window.themeName === "night" ? "#34475a" : "#d6e4ee" }
                ColumnLayout {
                    anchors.fill: parent
                    Label { text: "样板状态"; font.bold: true; color: window.palette.text }
                    Label { text: "字体：Microsoft YaHei\n样式：Qt Quick Controls Basic\n列表模型：10,000 项\n当前委托：" + window.liveDelegates; color: window.palette.text; Layout.fillWidth: true; wrapMode: Text.WordWrap }
                    Label { objectName: "fontStatus"; text: "中文字体由系统字体回退规则渲染"; color: window.themeName === "night" ? window.nightMuted : window.skyMuted; wrapMode: Text.WordWrap }
                }
            }
        }

        Label { text: "10,000 条合成项目（ListView 虚拟化）"; font.bold: true; color: window.palette.text }
        ListView {
            id: dataList
            objectName: "virtualList"
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.minimumHeight: 120
            clip: true
            model: 10000
            reuseItems: true
            spacing: 2
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar { objectName: "virtualScrollBar"; policy: ScrollBar.AsNeeded }
            delegate: Rectangle {
                required property int index
                width: dataList.width
                height: window.compact ? 29 : 35
                radius: 5
                color: index % 2 ? (window.themeName === "night" ? "#20364a" : "#f1f8fd") : (window.themeName === "night" ? "#192a3a" : "#ffffff")
                border.color: window.themeName === "night" ? "#34475a" : "#d6e4ee"
                Component.onCompleted: window.liveDelegates += 1
                Component.onDestruction: window.liveDelegates -= 1
                Label { anchors.fill: parent; anchors.leftMargin: 10; verticalAlignment: Text.AlignVCenter; text: "合成条目 " + (index + 1); color: window.palette.text; elide: Text.ElideRight }
            }
        }
    }

    Dialog {
        id: previewDialog
        objectName: "previewDialog"
        title: "操作预览"
        modal: true
        anchors.centerIn: parent
        width: 390
        standardButtons: Dialog.Ok | Dialog.Cancel
        background: Rectangle { color: window.themeName === "night" ? window.nightSurface : window.skySurface; radius: 12; border.color: window.themeName === "night" ? "#7891a8" : "#70879b" }
        Label { text: "这是原生 Qt 弹窗交互样板。确认按钮仅关闭样板，不调用业务服务。"; width: 330; wrapMode: Text.WordWrap; color: window.palette.text }
        onRejected: statusLabel.text = "已取消预览；没有业务写入"
    }
}
