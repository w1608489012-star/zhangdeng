import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../theme" as Theme

Item {
    id: root
    objectName: "deviceSelfCheckPanel"
    property string diagnosticConfirmationToken: ""
    property string healthConfirmationToken: ""

    function metricLine(name, valid, missing, average, minimum, maximum, unit) {
        const valueText = valid > 0 && average !== null && average !== undefined
            ? "平均 " + Number(average).toFixed(2) + unit + "；范围 "
                + Number(minimum).toFixed(2) + "–" + Number(maximum).toFixed(2) + unit
            : "暂无有效读数"
        return name + "：有效 " + valid + "，缺失 " + missing + "；" + valueText
    }

    Dialog {
        id: packageConfirm
        objectName: "diagnosticPackageConfirm"
        modal: true
        title: "创建脱敏诊断包？"
        standardButtons: Dialog.Ok | Dialog.Cancel
        onOpened: root.diagnosticConfirmationToken = deviceCore04.diagnosticSnapshotToken
        onAccepted: deviceCore04.createDiagnosticPackageForToken(root.diagnosticConfirmationToken, true)
        onRejected: deviceCore04.createDiagnosticPackageForToken(root.diagnosticConfirmationToken, false)
        contentItem: ColumnLayout {
            width: Math.min(root.width - 48, 520)
            Label {
                Layout.fillWidth: true
                text: "包含：" + (deviceCore04.diagnosticPackagePreview.includedCategories || []).join("；")
                wrapMode: Text.Wrap
                color: Theme.Palette.textPrimary
            }
            Label {
                Layout.fillWidth: true
                text: "排除：" + (deviceCore04.diagnosticPackagePreview.excludedCategories || []).join("；")
                wrapMode: Text.Wrap
                color: Theme.Palette.textMuted
            }
            Label {
                Layout.fillWidth: true
                text: "只写入本次隔离实验临时目录，最大 "
                    + (deviceCore04.diagnosticPackagePreview.maxPackageBytes || 0)
                    + " 字节；不会上传或覆盖已有文件。"
                wrapMode: Text.Wrap
                color: Theme.Palette.warningText
            }
        }
    }

    Dialog {
        id: healthConfirm
        objectName: "healthReportConfirm"
        modal: true
        title: "生成离线设备健康报告？"
        standardButtons: Dialog.Ok | Dialog.Cancel
        onOpened: root.healthConfirmationToken = deviceCore04.healthReportPreviewToken
        onAccepted: deviceCore04.createHealthReportForToken(root.healthConfirmationToken, true)
        onRejected: deviceCore04.createHealthReportForToken(root.healthConfirmationToken, false)
        contentItem: Label {
            width: Math.min(root.width - 48, 520)
            text: "报告仅包含有界趋势、缺测与空档汇总、设备事实来源时间及健康记录状态。"
                + "不含人工笔记正文、设备型号值、路径或日志。仅在本机隔离临时目录生成离线 HTML。"
            wrapMode: Text.Wrap
            color: Theme.Palette.textPrimary
        }
    }

    ScrollView {
        id: scroll
        anchors.fill: parent
        clip: true
        ScrollBar.vertical.policy: ScrollBar.AsNeeded

        ColumnLayout {
            width: scroll.availableWidth
            spacing: 14

            SectionCard {
                title: "本地自检"
                subtitle: "显式运行有界的只读检查。检查对象为本次隔离 SQLite、隔离配置位置与随应用部署的源码清单；不扫描硬件或系统，不修复、不联网。"
                Layout.fillWidth: true

                Label {
                    text: deviceCore04.modeNotice
                    color: deviceCore04.enabled ? Theme.Palette.infoText : Theme.Palette.warningText
                    font.pixelSize: 11
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }
                RowLayout {
                    Layout.fillWidth: true
                    Button {
                        objectName: "runLocalDeviceDiagnostics"
                        text: deviceCore04.busy ? "检查中…" : "开始自检"
                        enabled: deviceCore04.enabled && !deviceCore04.busy
                        onClicked: deviceCore04.startDiagnostics()
                    }
                    Button {
                        objectName: "cancelLocalDeviceDiagnostics"
                        text: "取消"
                        enabled: deviceCore04.busy
                        onClicked: deviceCore04.cancel()
                    }
                    Label {
                        objectName: "localDeviceDiagnosticsState"
                        text: deviceCore04.stateLabel
                        color: deviceCore04.state === "failed" || deviceCore04.state === "unknown"
                            ? Theme.Palette.warningText : Theme.Palette.textMuted
                        font.pixelSize: 11
                        Layout.fillWidth: true
                    }
                }
                Label {
                    objectName: "localDeviceDiagnosticsStatus"
                    text: deviceCore04.status
                    color: Theme.Palette.textPrimary
                    font.pixelSize: 11
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }
                Label {
                    visible: deviceCore04.diagnosticSummary.generatedAtUtc !== undefined
                    text: visible
                        ? "结果：" + deviceCore04.diagnosticSummary.severityLabel
                            + " · 生成于 " + deviceCore04.diagnosticSummary.generatedAtUtc
                            + " · 数据库状态 " + deviceCore04.diagnosticSummary.databaseStateLabel
                            + " · 表 " + deviceCore04.diagnosticSummary.tablesPresent
                            + "/" + deviceCore04.diagnosticSummary.tablesExpected
                        : "尚无本次自检结果。"
                    color: Theme.Palette.dataSecondary
                    font.pixelSize: 10
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }
                Repeater {
                    model: deviceCore04.diagnosticChecks
                    delegate: Label {
                        required property var modelData
                        Layout.fillWidth: true
                        text: modelData.label + " · " + modelData.severityLabel + " · " + modelData.detail
                        color: modelData.severity === "error" || modelData.severity === "attention"
                            ? Theme.Palette.warningText : Theme.Palette.textMuted
                        font.pixelSize: 10
                        wrapMode: Text.Wrap
                    }
                }
                Button {
                    objectName: "previewDiagnosticPackage"
                    text: "查看诊断包内容并创建…"
                    enabled: deviceCore04.enabled && !deviceCore04.busy
                        && deviceCore04.diagnosticSummary.generatedAtUtc !== undefined
                    onClicked: packageConfirm.open()
                }
                Label {
                    objectName: "diagnosticPackageStatus"
                    text: deviceCore04.diagnosticPackageStatus
                    color: Theme.Palette.textMuted
                    font.pixelSize: 10
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }
            }

            SectionCard {
                title: "设备健康报告"
                subtitle: "独立于脱敏诊断包，汇总本地隔离历史。预览不会创建文件；确认后生成离线 HTML。候选事件不是确诊故障。"
                Layout.fillWidth: true

                Button {
                    objectName: "previewDeviceHealthReport"
                    text: deviceCore04.busy ? "读取中…" : "生成报告预览"
                    enabled: deviceCore04.enabled && !deviceCore04.busy
                    onClicked: deviceCore04.previewHealthReport()
                }
                Label {
                    objectName: "deviceHealthReportStatus"
                    text: deviceCore04.healthReportStatus
                    color: Theme.Palette.textPrimary
                    font.pixelSize: 11
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }
                Label {
                    visible: deviceCore04.healthReportPreview.sampleCount !== undefined
                    text: visible
                        ? "趋势范围：" + deviceCore04.healthReportPreview.sampleRangeStart
                            + " 至 " + deviceCore04.healthReportPreview.sampleRangeEnd
                            + " · 纳入 " + deviceCore04.healthReportPreview.sampleCount
                            + "/" + deviceCore04.healthReportPreview.sampleTotal + " 条"
                            + (deviceCore04.healthReportPreview.sampleLimited ? "（最近有界样本）" : "")
                        : "尚无报告预览。"
                    color: Theme.Palette.dataSecondary
                    font.pixelSize: 10
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }
                Label {
                    visible: deviceCore04.healthReportPreview.sampleCount !== undefined
                    text: visible
                        ? root.metricLine("CPU 使用率", deviceCore04.healthReportPreview.cpuValid,
                              deviceCore04.healthReportPreview.cpuMissing,
                              deviceCore04.healthReportPreview.cpuAverage,
                              deviceCore04.healthReportPreview.cpuMinimum,
                              deviceCore04.healthReportPreview.cpuMaximum, "%")
                            + "\n" + root.metricLine("内存使用率", deviceCore04.healthReportPreview.memoryValid,
                              deviceCore04.healthReportPreview.memoryMissing,
                              deviceCore04.healthReportPreview.memoryAverage,
                              deviceCore04.healthReportPreview.memoryMinimum,
                              deviceCore04.healthReportPreview.memoryMaximum, "%")
                            + "\n" + root.metricLine("CPU 频率", deviceCore04.healthReportPreview.frequencyValid,
                              deviceCore04.healthReportPreview.frequencyMissing,
                              deviceCore04.healthReportPreview.frequencyAverage,
                              deviceCore04.healthReportPreview.frequencyMinimum,
                              deviceCore04.healthReportPreview.frequencyMaximum, " GHz")
                            + "\n采样空档 " + deviceCore04.healthReportPreview.gapCount
                            + " · 候选异常 " + deviceCore04.healthReportPreview.candidateEventCount
                            + " · 供电变化 " + deviceCore04.healthReportPreview.powerChangeCount
                        : ""
                    color: Theme.Palette.textMuted
                    font.pixelSize: 10
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }
                Repeater {
                    model: deviceCore04.healthReportPreview.deviceFactSources || []
                    delegate: Label {
                        required property var modelData
                        Layout.fillWidth: true
                        text: modelData.label + " · " + modelData.source + " · " + modelData.recordedAtUtc
                        color: Theme.Palette.textMuted
                        font.pixelSize: 10
                        wrapMode: Text.Wrap
                    }
                }
                Label {
                    visible: deviceCore04.healthReportPreview.healthCounts !== undefined
                    text: visible
                        ? "健康记录 · 待观察 " + deviceCore04.healthReportPreview.healthCounts.statuses.open
                            + " · 观察中 " + deviceCore04.healthReportPreview.healthCounts.statuses.monitoring
                            + " · 已解决 " + deviceCore04.healthReportPreview.healthCounts.statuses.resolved
                            + " · 待确认问题 " + deviceCore04.healthReportPreview.healthCounts.pendingQuestions
                        : "记录状态尚未读取。"
                    color: Theme.Palette.textMuted
                    font.pixelSize: 10
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }
                Label {
                    visible: deviceCore04.healthReportPreview.interpretation !== undefined
                    text: deviceCore04.healthReportPreview.interpretation || ""
                    color: Theme.Palette.warningText
                    font.pixelSize: 10
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }
                Button {
                    objectName: "confirmDeviceHealthReport"
                    text: "确认生成离线报告…"
                    enabled: deviceCore04.enabled && !deviceCore04.busy
                        && deviceCore04.healthReportPreview.sampleCount !== undefined
                    onClicked: healthConfirm.open()
                }
            }
        }
    }

    Connections {
        target: deviceCore04
        function onChanged() {
            if (!deviceCore04.pageActive) {
                packageConfirm.close()
                healthConfirm.close()
                root.diagnosticConfirmationToken = ""
                root.healthConfirmationToken = ""
            }
        }
    }

    Component.onDestruction: {
        packageConfirm.close()
        healthConfirm.close()
    }
}
