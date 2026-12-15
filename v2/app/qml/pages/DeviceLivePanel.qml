import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../theme" as Theme
import "../components/LocalTime.js" as LocalTime
import "../components/ProductText.js" as ProductText

Item {
    Accessible.role: Accessible.Grouping
    Accessible.name: "设备实时状态"
    id: root
    objectName: "deviceLivePanel"
    readonly property string intervalPreferenceLabel:
        (typeof deviceMonitor !== "undefined" && deviceMonitor !== null)
            ? ProductText.statusMessage(deviceMonitor.intervalPreferenceStatus || "当前会话未提供设备监测偏好状态。")
            : "当前会话未接入设备监测偏好。"

    ScrollView {
        id: scroll
        anchors.fill: parent
        clip: true
        contentWidth: availableWidth

        GridLayout {
            x: 28
            width: Math.max(0, scroll.availableWidth - 56)
            columns: scroll.availableWidth >= 1040 ? 2 : 1
            rowSpacing: 14
            columnSpacing: 16

            RowLayout {
                Layout.fillWidth: true
                Layout.columnSpan: scroll.availableWidth >= 1040 ? 2 : 1
                Layout.topMargin: 22
                spacing: 10
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 4
                    Label {
                        objectName: "devicePageTitle"
                        text: "设备与档案"
                        color: Theme.Palette.textPrimary
                        font.pixelSize: 25
                        font.weight: Font.Bold
                    }
                    Label {
                        text: "按需查看本机只读指标；开始监测后约每 "
                            + deviceMonitor.intervalSeconds + " 秒采样一次。"
                        color: Theme.Palette.textMuted
                        font.pixelSize: 12
                        wrapMode: Text.Wrap
                        Layout.fillWidth: true
                    }
                }
                Rectangle {
                    radius: 10
                    color: shell.deviceEnabled ? Theme.Palette.surfaceInfo : Theme.Palette.surfaceWarning
                    implicitWidth: deviceModeLabel.implicitWidth + 18
                    implicitHeight: 30
                    Label {
                        id: deviceModeLabel
                        objectName: "deviceModeLabel"
                        anchors.centerIn: parent
                        text: shell.sessionMode === "product"
                            ? (shell.deviceEnabled ? "本机监测 · 按需开启" : "监测当前不可用")
                            : (shell.deviceEnabled ? "隔离设备实验" : "当前模式未启用")
                        color: shell.deviceEnabled ? Theme.Palette.infoText : Theme.Palette.warningText
                        font.pixelSize: 10
                        font.weight: Font.DemiBold
                    }
                }
            }

            StatusNotice {
                objectName: "deviceSafetyNotice"
                Layout.fillWidth: true
                Layout.columnSpan: scroll.availableWidth >= 1040 ? 2 : 1
                warning: !shell.deviceEnabled
                text: shell.sessionMode === "product"
                    ? (!shell.deviceEnabled
                        ? "设备监测当前不可用；没有读取本机指标。"
                        : (shell.deviceMonitoring
                            ? "正在按设定间隔读取本机 CPU、内存与供电指标。采样偏好保存在本地，不联网、不读取个人文件。"
                            : "尚未开始监测。点击“开始监测”后读取本机 CPU、内存与供电指标；采样偏好保存在本地，不联网、不读取个人文件。"))
                    : shell.deviceModeNotice
            }

            SectionCard {
                objectName: "deviceMonitorCard"
                Layout.fillWidth: true
                title: "本机监测"
                subtitle: shell.deviceStatusSummary
                Label {
                    objectName: "deviceMonitorState"
                    text: shell.deviceStateText
                    color: shell.deviceState === "failed" ? Theme.Palette.warningStatus
                        : shell.deviceState === "monitoring" || shell.deviceState === "waiting"
                            ? Theme.Palette.accentText : Theme.Palette.textMuted
                    font.pixelSize: 13
                    font.weight: Font.DemiBold
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 8
                    ZDButton {
                        objectName: "deviceStartButton"
                        text: shell.deviceState === "paused" ? "继续监测" : "开始监测"
                        enabled: shell.deviceEnabled && !shell.deviceMonitoring
                        onClicked: shell.startDeviceMonitoring()
                    }
                    ZDButton {
                        objectName: "devicePauseButton"
                        text: "暂停监测"
                        enabled: shell.deviceEnabled && shell.deviceMonitoring
                        onClicked: shell.pauseDeviceMonitoring()
                    }
                    ZDComboBox {
                        accessibleLabel: "设备采样间隔"
                        objectName: "deviceSampleIntervalSelector"
                        model: [
                            { display: "每 5 秒", seconds: 5 },
                            { display: "每 10 秒", seconds: 10 },
                            { display: "每 30 秒", seconds: 30 },
                            { display: "每 60 秒", seconds: 60 },
                            { display: "每 5 分钟", seconds: 300 },
                            { display: "每 15 分钟", seconds: 900 },
                            { display: "每 60 分钟", seconds: 3600 }
                        ]
                        currentIndex: {
                            const values = [5, 10, 30, 60, 300, 900, 3600]
                            const index = values.indexOf(deviceMonitor.intervalSeconds)
                            return index >= 0 ? index : 1
                        }
                        textRole: "display"
                        displayText: model[currentIndex].display
                        enabled: shell.deviceEnabled && !shell.deviceMonitoring
                        onActivated: function(index) {
                            deviceMonitor.setSampleInterval(model[index].seconds)
                        }
                    }
                    Label {
                        objectName: "deviceIntervalLabel"
                        text: root.intervalPreferenceLabel
                        color: Theme.Palette.textSubtle
                        font.pixelSize: 10
                        Layout.fillWidth: true
                        wrapMode: Text.Wrap
                    }
                }

                GridLayout {
                    id: metricGrid
                    objectName: "deviceMetricGrid"
                    Layout.fillWidth: true
                    columns: width >= 760 ? 2 : 1
                    columnSpacing: 12
                    rowSpacing: 10

                    Repeater {
                        model: [
                            { key: "cpu", label: "CPU 使用率", value: shell.deviceCpuText },
                            { key: "frequency", label: "CPU 频率", value: shell.deviceFrequencyText },
                            { key: "memory", label: "内存使用率", value: shell.deviceMemoryText },
                            { key: "memoryTotal", label: "物理内存总量", value: shell.deviceMemoryTotalText },
                            { key: "power", label: "供电状态", value: shell.devicePowerText },
                            { key: "sampleTime", label: "最后采样", value: shell.deviceLastSampleTime }
                        ]
                        delegate: Rectangle {
                            required property var modelData
                            objectName: "deviceMetric_" + modelData.key
                            Layout.fillWidth: true
                            implicitHeight: 62
                            radius: 9
                            color: Theme.Palette.surfaceSoft
                            border.color: Theme.Palette.borderSubtle
                            ColumnLayout {
                                anchors.fill: parent
                                anchors.margins: 10
                                spacing: 4
                                Label {
                                    text: modelData.label
                                    color: Theme.Palette.textMuted
                                    font.pixelSize: 10
                                }
                                Label {
                                    objectName: "deviceMetricValue_" + modelData.key
                                    text: modelData.value
                                    color: Theme.Palette.textPrimary
                                    font.pixelSize: 13
                                    font.weight: Font.DemiBold
                                    wrapMode: Text.Wrap
                                    Layout.fillWidth: true
                                }
                            }
                        }
                    }
                }

                Label {
                    objectName: "deviceUnavailableSummary"
                    text: shell.deviceUnavailableSummary
                    color: shell.deviceUnavailableSummary.indexOf("不可用") >= 0
                        || shell.deviceUnavailableSummary.indexOf("失败") >= 0
                        ? Theme.Palette.warningMuted : Theme.Palette.textSubtle
                    font.pixelSize: 10
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }
                Label {
                    objectName: "deviceSampleCount"
                    text: "本次样本 " + shell.deviceSampleCount
                        + " 条 · 上次采样耗时 " + shell.deviceSampleDurationMs.toFixed(1) + " ms"
                    color: Theme.Palette.textSubtle
                    font.pixelSize: 10
                    Layout.fillWidth: true
                }
            }

            SectionCard {
                objectName: "deviceProfileCard"
                Layout.fillWidth: true
                Layout.bottomMargin: 24
                title: "设备档案"
                subtitle: "只有显式刷新后才读取本机设备事实；只显示自动来源，不会把人工目标型号当成本机信息。"
                RowLayout {
                    Layout.fillWidth: true
                    Label {
                        objectName: "deviceProfileStatus"
                        text: ProductText.statusMessage(shell.deviceProfileStatus)
                        color: Theme.Palette.textMuted
                        font.pixelSize: 11
                        wrapMode: Text.Wrap
                        Layout.fillWidth: true
                    }
                    ZDButton {
                        objectName: "deviceRefreshProfileButton"
                        text: "刷新设备档案"
                        enabled: shell.deviceEnabled
                        onClicked: shell.refreshDeviceProfile()
                    }
                }
                Repeater {
                    model: shell.deviceProfileFacts
                    delegate: Rectangle {
                        required property var modelData
                        objectName: "deviceProfileFact_" + modelData.key
                        Layout.fillWidth: true
                        implicitHeight: profileFact.implicitHeight + 18
                        radius: 8
                        color: Theme.Palette.surfaceSoft
                        ColumnLayout {
                            id: profileFact
                            anchors.fill: parent
                            anchors.margins: 9
                            spacing: 3
                            RowLayout {
                                Layout.fillWidth: true
                                Label {
                                    text: modelData.label
                                    color: Theme.Palette.cardInk
                                    font.pixelSize: 11
                                    font.weight: Font.DemiBold
                                    Layout.fillWidth: true
                                }
                                Label {
                                    text: modelData.provenance === "automatic" ? "自动采集" : "未知来源"
                                    color: modelData.provenance === "automatic"
                                        ? Theme.Palette.infoText : Theme.Palette.warningText
                                    font.pixelSize: 10
                                }
                            }
                            Label {
                                text: modelData.value
                                color: Theme.Palette.textPrimary
                                font.pixelSize: 11
                                wrapMode: Text.Wrap
                                Layout.fillWidth: true
                            }
                            Label {
                                objectName: "deviceProfileFreshness_" + modelData.key
                                text: modelData.refresh_label + " · 本次刷新（本机时间） " + LocalTime.fromIso(modelData.observed_at, true)
                                color: modelData.refresh_state === "historical_unverified"
                                    || modelData.refresh_state === "unavailable"
                                    ? Theme.Palette.warningText : Theme.Palette.infoText
                                font.pixelSize: 10
                                wrapMode: Text.Wrap
                                Layout.fillWidth: true
                            }
                            Label {
                                text: "原始来源 " + (modelData.source_label || "未归类来源")
                                    + " · 记录时间 " + (modelData.recorded_at || "无历史记录")
                                    + (modelData.current_source_label
                                        ? " · 本次来源 " + modelData.current_source_label : "")
                                color: Theme.Palette.textSubtle
                                font.pixelSize: 10
                                wrapMode: Text.Wrap
                                Layout.fillWidth: true
                            }
                        }
                    }
                }
                Label {
                    visible: shell.deviceProfileFacts.length === 0
                    text: "尚无可展示的自动设备事实；未知状态会保留为空，不会用品牌规格补值。"
                    color: Theme.Palette.textSubtle
                    font.pixelSize: 10
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }
            }
        }
    }
}

