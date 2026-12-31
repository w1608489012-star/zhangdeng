import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Dialogs
import "../components"
import "../theme" as Theme
import "../components/LocalTime.js" as LocalTime
import "../components/ProductText.js" as ProductText

Item {
    Accessible.role: Accessible.Grouping
    Accessible.name: "设备自检"
    id: root
    objectName: "deviceSelfCheckPanel"
    readonly property bool deviceServiceAvailable:
        typeof deviceCore04 !== "undefined" && deviceCore04 !== null
    readonly property var deviceCore04Bridge: root.deviceServiceAvailable
        ? deviceCore04 : ({
            enabled: false, busy: false,
            modeNotice: "当前会话未接入本地自检服务；没有读取设备或数据库事实。",
            state: "unavailable", stateLabel: "服务未接入",
            status: "本地自检不可用。", diagnosticSummary: ({}), diagnosticChecks: [],
            diagnosticPackagePreview: ({ includedCategoriesText: "", excludedCategoriesText: "", maxPackageBytes: 0 }),
            diagnosticPackageStatus: "尚无诊断包操作。", diagnosticSnapshotToken: "",
            healthReportPreview: ({}), healthReportPreviewToken: "",
            healthReportStatus: "尚无完整健康报告预览。",
            startDiagnostics: function() { return false },
            cancel: function() { return false },
            createDiagnosticPackageToPath: function() { return false },
            previewHealthReport: function() { return false },
            createHealthReportToPath: function() { return false }
        })
    property string diagnosticConfirmationToken: ""
    property string healthConfirmationToken: ""
    property string diagnosticOutputPath: ""
    property string healthOutputPath: ""

    FileDialog {
        id: diagnosticSaveDialog
        objectName: "diagnosticPackageSaveDialog"
        title: "选择已脱敏的问题排查包保存位置"
        fileMode: FileDialog.SaveFile
        defaultSuffix: "zip"
        nameFilters: ["已脱敏的问题排查包 (*.zip)"]
        onAccepted: {
            root.diagnosticOutputPath = selectedFile.toLocalFile()
            root.diagnosticConfirmationToken = root.deviceCore04Bridge.diagnosticSnapshotToken
            packageConfirm.open()
        }
    }

    FileDialog {
        id: healthSaveDialog
        objectName: "healthReportSaveDialog"
        title: "选择本机完整健康报告保存位置"
        fileMode: FileDialog.SaveFile
        defaultSuffix: "html"
        nameFilters: ["本机完整健康报告 (*.html)"]
        onAccepted: {
            root.healthOutputPath = selectedFile.toLocalFile()
            root.healthConfirmationToken = root.deviceCore04Bridge.healthReportPreviewToken
            healthConfirm.open()
        }
    }

    function metricLine(name, valid, missing, average, minimum, maximum, unit) {
        const valueText = valid > 0 && average !== null && average !== undefined
            ? "平均 " + Number(average).toFixed(2) + unit + "；范围 "
                + Number(minimum).toFixed(2) + "–" + Number(maximum).toFixed(2) + unit
            : "暂无有效读数"
        return name + "：有效 " + valid + "，缺失 " + missing + "；" + valueText
    }
    function deviceSelfCheckStatusText() {
        const status = String(root.deviceCore04Bridge.status || "")
        if (shell.sessionMode === "product"
                && status === "仅在本次隔离设备实验中启用。自检读取隔离 SQLite 与隔离配置位置；不扫描硬件、不读取个人目录、不联网、不启动程序。")
            return "尚未开始自检。开始后将只读核对本机数据完整性与运行配置，不扫描硬件或个人文件、不修改系统、不联网。"
        return ProductText.statusMessage(status)
    }

    ZDDialog {
        id: packageConfirm
        objectName: "diagnosticPackageConfirm"
        modal: true
        title: "创建已脱敏的问题排查包？"
        standardButtons: Dialog.Ok | Dialog.Cancel
        onOpened: root.diagnosticConfirmationToken = root.deviceCore04Bridge.diagnosticSnapshotToken
        onAccepted: {
            root.deviceCore04Bridge.createDiagnosticPackageToPath(
                root.diagnosticConfirmationToken, root.diagnosticOutputPath, true)
            root.diagnosticOutputPath = ""
        }
        onRejected: {
            root.deviceCore04Bridge.createDiagnosticPackageToPath(
                root.diagnosticConfirmationToken, root.diagnosticOutputPath, false)
            root.diagnosticOutputPath = ""
        }
        contentItem: ColumnLayout {
            width: Math.min(root.width - 48, 520)
            Label {
                objectName: "diagnosticPackageIncludedCategories"
                Layout.fillWidth: true
                text: "包含：" + String(root.deviceCore04Bridge.diagnosticPackagePreview.includedCategoriesText || "")
                wrapMode: Text.Wrap
                color: Theme.Palette.textPrimary
            }
            Label {
                objectName: "diagnosticPackageExcludedCategories"
                Layout.fillWidth: true
                text: "排除：" + String(root.deviceCore04Bridge.diagnosticPackagePreview.excludedCategoriesText || "")
                wrapMode: Text.Wrap
                color: Theme.Palette.textMuted
            }
            Label {
                Layout.fillWidth: true
                text: "将在本机新建文件，不覆盖已有文件；最大 "
                    + ProductText.byteSize(root.deviceCore04Bridge.diagnosticPackagePreview.maxPackageBytes || 0)
                    + "；不会上传。\n目标文件：" + root.diagnosticOutputPath
                wrapMode: Text.Wrap
                color: Theme.Palette.warningText
            }
        }
    }

    ZDDialog {
        id: healthConfirm
        objectName: "healthReportConfirm"
        modal: true
        title: "生成本机完整健康报告？"
        standardButtons: Dialog.Ok | Dialog.Cancel
        onOpened: root.healthConfirmationToken = root.deviceCore04Bridge.healthReportPreviewToken
        onAccepted: {
            root.deviceCore04Bridge.createHealthReportToPath(
                root.healthConfirmationToken, root.healthOutputPath, true)
            root.healthOutputPath = ""
        }
        onRejected: {
            root.deviceCore04Bridge.createHealthReportToPath(
                root.healthConfirmationToken, root.healthOutputPath, false)
            root.healthOutputPath = ""
        }
        contentItem: Label {
            width: Math.min(root.width - 48, 520)
            text: "本机完整报告汇总可读取范围内的趋势、缺测与空档、设备事实来源时间及健康记录状态。"
                + "统计范围有上限；不含人工笔记正文、设备型号值、序列号、路径或日志。只写入用户选定的本机 HTML 文件，不上传，并新建文件，不覆盖已有文件。\n目标文件："
                + root.healthOutputPath
            wrapMode: Text.Wrap
            color: Theme.Palette.textPrimary
        }
    }

    ScrollView {
        id: scroll
        anchors.fill: parent
        clip: true
        ScrollBar.vertical.policy: ScrollBar.AsNeeded

        GridLayout {
            x: 24
            width: Math.max(0, scroll.availableWidth - 48)
            columns: scroll.availableWidth >= 1040 ? 2 : 1
            rowSpacing: 14
            columnSpacing: 16

            SectionCard {
                Layout.fillWidth: true
                Layout.fillHeight: true
                title: "本地自检"
                subtitle: shell.sessionMode === "product"
                    ? (root.deviceCore04Bridge.enabled
                        ? "开始后检查本机数据完整性与运行配置；不扫描硬件或个人文件，不修改系统，也不会联网。"
                        : "当前会话未接入本地自检服务；不会读取设备或数据库事实。")
                    : "显式运行有界的只读检查。检查对象为本次隔离数据、配置位置与随应用部署的文件清单；不扫描硬件或系统，不修复、不联网。"

                Label {
                    text: shell.sessionMode === "product"
                        ? (root.deviceCore04Bridge.enabled
                            ? "本机自检服务已连接。检查仅读取本机数据完整性与运行配置；不扫描硬件或个人文件，不修改系统，也不会联网。"
                            : "自检服务未连接；没有读取或核验本机设备信息。")
                        : root.deviceCore04Bridge.modeNotice
                    color: root.deviceCore04Bridge.enabled ? Theme.Palette.infoText : Theme.Palette.warningText
                    font.pixelSize: 11
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }
                RowLayout {
                    Layout.fillWidth: true
                    ZDButton {
                        objectName: "runLocalDeviceDiagnostics"
                        text: root.deviceCore04Bridge.busy ? "检查中…" : "开始自检"
                        enabled: root.deviceCore04Bridge.enabled && !root.deviceCore04Bridge.busy
                        onClicked: root.deviceCore04Bridge.startDiagnostics()
                    }
                    ZDButton {
                        objectName: "cancelLocalDeviceDiagnostics"
                        text: "取消"
                        enabled: root.deviceCore04Bridge.busy
                        onClicked: root.deviceCore04Bridge.cancel()
                    }
                    Label {
                        objectName: "localDeviceDiagnosticsState"
                        text: root.deviceCore04Bridge.stateLabel
                        color: root.deviceCore04Bridge.state === "failed" || root.deviceCore04Bridge.state === "unknown"
                            ? Theme.Palette.warningText : Theme.Palette.textMuted
                        font.pixelSize: 11
                        Layout.fillWidth: true
                    }
                }
                Label {
                    objectName: "localDeviceDiagnosticsStatus"
                    text: root.deviceSelfCheckStatusText()
                    color: Theme.Palette.textPrimary
                    font.pixelSize: 11
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }
                Label {
                    visible: root.deviceCore04Bridge.diagnosticSummary.generatedAtUtc !== undefined
                    text: visible
                        ? "结果：" + ProductText.statusMessage(root.deviceCore04Bridge.diagnosticSummary.severityLabel)
                            + " · 生成于（本机时间）" + LocalTime.fromIso(root.deviceCore04Bridge.diagnosticSummary.generatedAtUtc, true)
                            + " · 数据状态 " + ProductText.statusMessage(root.deviceCore04Bridge.diagnosticSummary.databaseStateLabel)
                            + " · 表 " + root.deviceCore04Bridge.diagnosticSummary.tablesPresent
                            + "/" + root.deviceCore04Bridge.diagnosticSummary.tablesExpected
                        : "尚无本次自检结果。"
                    color: Theme.Palette.dataSecondary
                    font.pixelSize: 10
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }
                Repeater {
                    model: root.deviceCore04Bridge.diagnosticChecks
                    delegate: Label {
                        required property var modelData
                        Layout.fillWidth: true
                        text: modelData.label + " · " + ProductText.statusMessage(modelData.severityLabel)
                            + " · " + ProductText.statusMessage(modelData.detail)
                        color: modelData.severity === "error" || modelData.severity === "attention"
                            ? Theme.Palette.warningText : Theme.Palette.textMuted
                        font.pixelSize: 10
                        wrapMode: Text.Wrap
                    }
                }
                ZDButton {
                    objectName: "previewDiagnosticPackage"
                    text: "选择位置并创建诊断包…"
                    enabled: root.deviceCore04Bridge.enabled && !root.deviceCore04Bridge.busy
                        && root.deviceCore04Bridge.diagnosticSummary.generatedAtUtc !== undefined
                    onClicked: diagnosticSaveDialog.open()
                }
                Label {
                    objectName: "diagnosticPackageStatus"
                    text: ProductText.statusMessage(root.deviceCore04Bridge.diagnosticPackageStatus)
                    color: Theme.Palette.textMuted
                    font.pixelSize: 10
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }
            }

            SectionCard {
                Layout.fillWidth: true
                Layout.fillHeight: true
                title: "本机完整健康报告"
                subtitle: "与已脱敏的问题排查包分开，汇总本机可读取范围内的历史。预览不会创建文件；确认后生成离线 HTML。候选事件不是确诊故障。"

                ZDButton {
                    objectName: "previewDeviceHealthReport"
                    text: root.deviceCore04Bridge.busy ? "读取中…" : "生成报告预览"
                    enabled: root.deviceCore04Bridge.enabled && !root.deviceCore04Bridge.busy
                    onClicked: root.deviceCore04Bridge.previewHealthReport()
                }
                Label {
                    objectName: "deviceHealthReportStatus"
                    text: ProductText.statusMessage(root.deviceCore04Bridge.healthReportStatus)
                    color: Theme.Palette.textPrimary
                    font.pixelSize: 11
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }
                Label {
                    visible: root.deviceCore04Bridge.healthReportPreview.sampleCount !== undefined
                    text: visible
                        ? "趋势范围：" + root.deviceCore04Bridge.healthReportPreview.sampleRangeStart
                            + " 至 " + root.deviceCore04Bridge.healthReportPreview.sampleRangeEnd
                            + " · 纳入 " + root.deviceCore04Bridge.healthReportPreview.sampleCount
                            + "/" + root.deviceCore04Bridge.healthReportPreview.sampleTotal + " 条"
                            + (root.deviceCore04Bridge.healthReportPreview.sampleLimited ? "（最近有界样本）" : "")
                        : "尚无报告预览。"
                    color: Theme.Palette.dataSecondary
                    font.pixelSize: 10
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }
                Label {
                    visible: root.deviceCore04Bridge.healthReportPreview.sampleCount !== undefined
                    text: visible
                        ? root.metricLine("CPU 使用率", root.deviceCore04Bridge.healthReportPreview.cpuValid,
                              root.deviceCore04Bridge.healthReportPreview.cpuMissing,
                              root.deviceCore04Bridge.healthReportPreview.cpuAverage,
                              root.deviceCore04Bridge.healthReportPreview.cpuMinimum,
                              root.deviceCore04Bridge.healthReportPreview.cpuMaximum, "%")
                            + "\n" + root.metricLine("内存使用率", root.deviceCore04Bridge.healthReportPreview.memoryValid,
                              root.deviceCore04Bridge.healthReportPreview.memoryMissing,
                              root.deviceCore04Bridge.healthReportPreview.memoryAverage,
                              root.deviceCore04Bridge.healthReportPreview.memoryMinimum,
                              root.deviceCore04Bridge.healthReportPreview.memoryMaximum, "%")
                            + "\n" + root.metricLine("CPU 频率", root.deviceCore04Bridge.healthReportPreview.frequencyValid,
                              root.deviceCore04Bridge.healthReportPreview.frequencyMissing,
                              root.deviceCore04Bridge.healthReportPreview.frequencyAverage,
                              root.deviceCore04Bridge.healthReportPreview.frequencyMinimum,
                              root.deviceCore04Bridge.healthReportPreview.frequencyMaximum, " GHz")
                            + "\n采样空档 " + root.deviceCore04Bridge.healthReportPreview.gapCount
                            + " · 候选异常 " + root.deviceCore04Bridge.healthReportPreview.candidateEventCount
                            + " · 供电变化 " + root.deviceCore04Bridge.healthReportPreview.powerChangeCount
                        : ""
                    color: Theme.Palette.textMuted
                    font.pixelSize: 10
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }
                Repeater {
                    model: root.deviceCore04Bridge.healthReportPreview.deviceFactSources || []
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
                    visible: root.deviceCore04Bridge.healthReportPreview.healthCounts !== undefined
                    text: visible
                        ? "健康记录 · 待观察 " + root.deviceCore04Bridge.healthReportPreview.healthCounts.statuses.open
                            + " · 观察中 " + root.deviceCore04Bridge.healthReportPreview.healthCounts.statuses.monitoring
                            + " · 已解决 " + root.deviceCore04Bridge.healthReportPreview.healthCounts.statuses.resolved
                            + " · 待确认问题 " + root.deviceCore04Bridge.healthReportPreview.healthCounts.pendingQuestions
                        : "记录状态尚未读取。"
                    color: Theme.Palette.textMuted
                    font.pixelSize: 10
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }
                Label {
                    visible: root.deviceCore04Bridge.healthReportPreview.interpretation !== undefined
                    text: root.deviceCore04Bridge.healthReportPreview.interpretation || ""
                    color: Theme.Palette.warningText
                    font.pixelSize: 10
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }
                ZDButton {
                    objectName: "confirmDeviceHealthReport"
                    text: "选择位置并生成离线报告…"
                    enabled: root.deviceCore04Bridge.enabled && !root.deviceCore04Bridge.busy
                        && root.deviceCore04Bridge.healthReportPreview.sampleCount !== undefined
                    onClicked: healthSaveDialog.open()
                }
            }
        }
    }

    Connections {
        target: deviceCore04
        function onChanged() {
            if (!root.deviceCore04Bridge.pageActive) {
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
