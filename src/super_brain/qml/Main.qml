import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ApplicationWindow {
    id: window
    objectName: "qtMainWindow"
    visible: true
    width: 1440
    height: 900
    minimumWidth: 920
    minimumHeight: 620
    title: "掌灯 · 本机工作台"
    font.family: "Microsoft YaHei UI"

    property bool isDark: controller.theme === "dark"
    property bool compactNav: width < 1120
    property color pageColor: isDark ? "#14161B" : "#FAF7F2"
    property color surfaceColor: isDark ? "#1C1F26" : "#FFFFFF"
    property color textColor: isDark ? "#ECE8DF" : "#1F2430"
    property color mutedColor: isDark ? "#A5ACB8" : "#5E6573"
    property color lineColor: isDark ? "#2D323C" : "#E7E1D6"
    property color accentColor: isDark ? "#AFC0F0" : "#1E2A4A"
    property color accentTextColor: isDark ? "#121830" : "#FFFFFF"
    property color softColor: isDark ? "#242832" : "#F1ECE2"

    color: pageColor

    onClosing: function(close) {
        close.accepted = false
        visible = false
        controller.shutdown()
    }

    component MetricCard: Rectangle {
        required property string label
        required property string value
        Layout.fillWidth: true
        Layout.preferredHeight: 104
        radius: 16
        color: window.surfaceColor
        border.color: window.lineColor
        ColumnLayout {
            anchors.fill: parent
            anchors.margins: 16
            spacing: 8
            Text { text: parent.parent.label; color: window.mutedColor; font.pixelSize: 13 }
            Text {
                text: parent.parent.value
                color: window.textColor
                font.pixelSize: 19
                font.weight: Font.DemiBold
                elide: Text.ElideRight
                Layout.fillWidth: true
            }
        }
    }

    RowLayout {
        anchors.fill: parent
        spacing: 0

        Rectangle {
            id: sidebar
            objectName: "sideNav"
            Layout.fillHeight: true
            Layout.preferredWidth: window.compactNav ? 72 : 214
            color: window.surfaceColor
            border.color: window.lineColor
            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 14
                spacing: 12
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 9
                    Text { text: "🪔"; font.pixelSize: 25 }
                    ColumnLayout {
                        visible: !window.compactNav
                        spacing: 0
                        Text { text: "掌灯"; color: window.textColor; font.pixelSize: 19; font.weight: Font.DemiBold }
                        Text { text: "本机工作台"; color: window.mutedColor; font.pixelSize: 11 }
                    }
                }
                Rectangle { Layout.fillWidth: true; height: 1; color: window.lineColor }
                Repeater {
                    model: [
                        { id: "overview", label: "总览", mark: "⌂" },
                        { id: "device", label: "设备状态", mark: "◉" },
                        { id: "safety", label: "AI 与授权", mark: "◇" },
                        { id: "about", label: "关于与回退", mark: "⋯" }
                    ]
                    delegate: Button {
                        id: navButton
                        objectName: "navButton-" + modelData.id
                        required property var modelData
                        Layout.fillWidth: true
                        Layout.preferredHeight: 42
                        text: window.compactNav ? modelData.mark : modelData.mark + "   " + modelData.label
                        hoverEnabled: true
                        background: Rectangle {
                            radius: 10
                            color: controller.currentPage === modelData.id ? window.softColor : (parent.hovered ? window.softColor : "transparent")
                        }
                        contentItem: Text {
                            text: navButton.text
                            color: controller.currentPage === modelData.id ? window.textColor : window.mutedColor
                            font.pixelSize: 14
                            font.weight: controller.currentPage === modelData.id ? Font.DemiBold : Font.Normal
                            horizontalAlignment: window.compactNav ? Text.AlignHCenter : Text.AlignLeft
                            verticalAlignment: Text.AlignVCenter
                            leftPadding: window.compactNav ? 0 : 12
                        }
                        Accessible.name: modelData.label
                        onClicked: controller.selectPage(modelData.id)
                    }
                }
                Item { Layout.fillHeight: true }
                Text {
                    visible: !window.compactNav
                    Layout.fillWidth: true
                    text: "本界面只读\n操作仍走原授权流程"
                    color: window.mutedColor
                    font.pixelSize: 11
                    wrapMode: Text.WordWrap
                }
                Button {
                    id: legacyButton
                    objectName: "openLegacyButton"
                    Layout.fillWidth: true
                    Layout.preferredHeight: 42
                    text: window.compactNav ? "Tk" : "打开旧版工作台"
                    onClicked: controller.showLegacy()
                    background: Rectangle { radius: 10; color: window.softColor }
                    contentItem: Text {
                        text: legacyButton.text
                        color: window.textColor
                        font.pixelSize: 12
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                    }
                }
            }
        }

        ColumnLayout {
            id: centerColumn
            objectName: "mainContent"
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.minimumWidth: 480
            Layout.maximumWidth: 1040
            Layout.alignment: Qt.AlignHCenter
            spacing: 0

            RowLayout {
                Layout.fillWidth: true
                Layout.margins: 22
                Layout.bottomMargin: 12
                Text {
                    text: controller.currentPageTitle
                    color: window.textColor
                    font.pixelSize: 23
                    font.weight: Font.DemiBold
                    Layout.fillWidth: true
                }
                Rectangle {
                    radius: 999
                    color: window.softColor
                    implicitWidth: badgeText.implicitWidth + 22
                    implicitHeight: 30
                    Text {
                        id: badgeText
                        anchors.centerIn: parent
                        text: "只读 Qt Quick 候选"
                        color: window.mutedColor
                        font.pixelSize: 11
                    }
                }
                Button {
                    id: refreshButton
                    objectName: "refreshButton"
                    text: "刷新"
                    onClicked: controller.manualRefresh()
                    background: Rectangle { radius: 10; color: window.surfaceColor; border.color: window.lineColor }
                    contentItem: Text { text: refreshButton.text; color: window.textColor; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter; leftPadding: 12; rightPadding: 12 }
                }
            }

            Text {
                objectName: "refreshFeedbackText"
                visible: controller.refreshFeedback.length > 0
                text: controller.refreshFeedback
                color: window.mutedColor
                font.pixelSize: 12
                wrapMode: Text.WordWrap
                Layout.fillWidth: true
                Layout.leftMargin: 22
                Layout.rightMargin: 22
                Layout.bottomMargin: 8
            }

            ScrollView {
                Layout.fillWidth: true
                Layout.fillHeight: true
                contentWidth: availableWidth
                clip: true
                ScrollBar.vertical.policy: ScrollBar.AsNeeded
                ColumnLayout {
                    width: parent.width
                    spacing: 14

                    StackLayout {
                        id: pageStack
                        objectName: "pageStack"
                        Layout.fillWidth: true
                        currentIndex: controller.currentPageIndex

                        ColumnLayout {
                            spacing: 14
                            Rectangle {
                                Layout.fillWidth: true
                                Layout.preferredHeight: 148
                                radius: 20
                                color: window.surfaceColor
                                border.color: window.lineColor
                                ColumnLayout {
                                    anchors.fill: parent
                                    anchors.margins: 22
                                    spacing: 8
                                    Text { text: "你好，欢迎回来"; color: window.textColor; font.pixelSize: 21; font.weight: Font.DemiBold }
                                    Text {
                                        Layout.fillWidth: true
                                        text: "这里读取掌灯现有的本机状态。Qt 界面不新增采样、任务执行、授权或审计逻辑。"
                                        color: window.mutedColor
                                        font.pixelSize: 14
                                        wrapMode: Text.WordWrap
                                    }
                                    Text { text: "监测：" + controller.monitoring + "    ·    " + controller.sampleFreshness; color: window.mutedColor; font.pixelSize: 12 }
                                }
                            }
                            Text { text: "设备概况"; color: window.textColor; font.pixelSize: 16; font.weight: Font.DemiBold; Layout.topMargin: 2 }
                            GridLayout {
                                objectName: "overviewMetricGrid"
                                Layout.fillWidth: true
                                columns: window.width < 1040 ? 2 : 4
                                columnSpacing: 10
                                rowSpacing: 10
                                MetricCard { label: "CPU 使用率"; value: controller.cpu }
                                MetricCard { label: "处理器频率"; value: controller.frequency }
                                MetricCard { label: "内存使用率"; value: controller.memory }
                                MetricCard { label: "电源状态"; value: controller.power }
                            }
                            Rectangle {
                                Layout.fillWidth: true
                                Layout.preferredHeight: 76
                                radius: 14
                                color: window.softColor
                                Text {
                                    anchors.fill: parent
                                    anchors.margins: 16
                                    text: "最近采样：" + controller.capturedAt + "    ·    " + controller.diagnosis
                                    color: window.mutedColor
                                    font.pixelSize: 12
                                    verticalAlignment: Text.AlignVCenter
                                    wrapMode: Text.WordWrap
                                }
                            }
                        }

                        ColumnLayout {
                            spacing: 14
                            Text { text: "来自当前运行实例的状态投影；缺失或过期数据会如实显示为未知。"; color: window.mutedColor; font.pixelSize: 13; wrapMode: Text.WordWrap; Layout.fillWidth: true }
                            GridLayout {
                                Layout.fillWidth: true
                                columns: window.width < 1040 ? 2 : 3
                                columnSpacing: 10
                                rowSpacing: 10
                                MetricCard { label: "CPU 使用率"; value: controller.cpu }
                                MetricCard { label: "处理器频率"; value: controller.frequency }
                                MetricCard { label: "内存使用率"; value: controller.memory }
                                MetricCard { label: "电源状态"; value: controller.power }
                                MetricCard { label: "采样时效"; value: controller.sampleFreshness }
                                MetricCard { label: "最近采样"; value: controller.capturedAt }
                            }
                            Rectangle {
                                Layout.fillWidth: true
                                Layout.preferredHeight: 92
                                radius: 16
                                color: window.surfaceColor
                                border.color: window.lineColor
                                ColumnLayout { anchors.fill: parent; anchors.margins: 18; spacing: 6
                                    Text { text: "当前判断"; color: window.mutedColor; font.pixelSize: 12 }
                                    Text { text: controller.diagnosis; color: window.textColor; font.pixelSize: 14; wrapMode: Text.WordWrap; Layout.fillWidth: true }
                                }
                            }
                        }

                        ColumnLayout {
                            spacing: 14
                            Text { text: "这些是现有服务的状态摘要；查看页面不会授予权限，也不会启动操作。"; color: window.mutedColor; font.pixelSize: 13; wrapMode: Text.WordWrap; Layout.fillWidth: true }
                            MetricCard { label: "本机 AI"; value: controller.ai }
                            MetricCard { label: "主动建议"; value: controller.proactive }
                            MetricCard { label: "勿扰模式"; value: controller.doNotDisturb }
                            MetricCard { label: "审批队列"; value: controller.approvals }
                            Rectangle {
                                Layout.fillWidth: true
                                Layout.preferredHeight: 100
                                radius: 16
                                color: window.softColor
                                ColumnLayout { anchors.fill: parent; anchors.margins: 16; spacing: 5
                                    Text { text: "安全边界"; color: window.textColor; font.pixelSize: 14; font.weight: Font.DemiBold }
                                    Text { text: "文件搜索、移动、删除、应用启动和审批仍只由原 Python 服务执行，并沿用原有逐次授权与审计。此 Qt 页面没有这些调用入口。"; color: window.mutedColor; font.pixelSize: 12; wrapMode: Text.WordWrap; Layout.fillWidth: true }
                                }
                            }
                        }

                        ColumnLayout {
                            spacing: 14
                            Rectangle {
                                Layout.fillWidth: true
                                Layout.preferredHeight: 170
                                radius: 18
                                color: window.surfaceColor
                                border.color: window.lineColor
                                ColumnLayout { anchors.fill: parent; anchors.margins: 20; spacing: 9
                                    Text { text: "渐进式界面适配"; color: window.textColor; font.pixelSize: 18; font.weight: Font.DemiBold }
                                    Text { text: "掌灯 Python 业务核心、权限、审批和审计继续由正式应用负责。当前 Qt Quick 候选只接入既有只读状态投影。"; color: window.mutedColor; font.pixelSize: 13; wrapMode: Text.WordWrap; Layout.fillWidth: true }
                                    Text { text: "视觉参考：INTERACTION-FIX02 已验收 HTML；本界面尚未经过 Windows 人工验收。"; color: window.mutedColor; font.pixelSize: 12; wrapMode: Text.WordWrap; Layout.fillWidth: true }
                                }
                            }
                            Button {
                                id: aboutLegacyButton
                                objectName: "aboutLegacyButton"
                                text: "打开旧版 Tk 工作台"
                                onClicked: controller.showLegacy()
                                background: Rectangle { radius: 12; color: window.accentColor }
                                contentItem: Text { text: aboutLegacyButton.text; color: window.accentTextColor; font.pixelSize: 14; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter; padding: 12 }
                            }
                            Text { text: "回退方式：关闭 Qt 窗口后，使用原启动方式；也可直接运行 --ui tk。"; color: window.mutedColor; font.pixelSize: 12; wrapMode: Text.WordWrap; Layout.fillWidth: true }
                        }
                    }
                    Item { Layout.fillWidth: true; Layout.preferredHeight: 10 }
                }
            }
        }

        Rectangle {
            id: contextRail
            objectName: "contextRail"
            visible: window.width >= 1320
            Layout.fillHeight: true
            Layout.preferredWidth: visible ? 300 : 0
            color: window.surfaceColor
            border.color: window.lineColor
            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 20
                spacing: 12
                Text { text: "本机状态"; color: window.textColor; font.pixelSize: 17; font.weight: Font.DemiBold }
                Text { text: "来自已有运行服务"; color: window.mutedColor; font.pixelSize: 12 }
                Rectangle { Layout.fillWidth: true; height: 1; color: window.lineColor }
                Text { text: "AI"; color: window.mutedColor; font.pixelSize: 12 }
                Text { text: controller.ai; color: window.textColor; font.pixelSize: 14; wrapMode: Text.WordWrap; Layout.fillWidth: true }
                Text { text: "主动建议"; color: window.mutedColor; font.pixelSize: 12; Layout.topMargin: 5 }
                Text { text: controller.proactive; color: window.textColor; font.pixelSize: 14; wrapMode: Text.WordWrap; Layout.fillWidth: true }
                Text { text: "勿扰"; color: window.mutedColor; font.pixelSize: 12; Layout.topMargin: 5 }
                Text { text: controller.doNotDisturb; color: window.textColor; font.pixelSize: 14 }
                Text { text: "待确认"; color: window.mutedColor; font.pixelSize: 12; Layout.topMargin: 5 }
                Text { text: controller.approvals; color: window.textColor; font.pixelSize: 14; wrapMode: Text.WordWrap; Layout.fillWidth: true }
                Item { Layout.fillHeight: true }
                Rectangle {
                    Layout.fillWidth: true
                    radius: 14
                    color: window.softColor
                    implicitHeight: note.implicitHeight + 26
                    Text {
                        id: note
                        anchors.fill: parent
                        anchors.margins: 13
                        text: "只读界面\n刷新只重新读取现有状态，不会改变授权或任务。"
                        color: window.mutedColor
                        font.pixelSize: 11
                        wrapMode: Text.WordWrap
                    }
                }
            }
        }
    }
}
