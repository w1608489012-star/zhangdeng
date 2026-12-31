import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../components/LocalTime.js" as LocalTime
import "../theme" as Theme
import "../components/ProductText.js" as ProductText

Item {
    Accessible.role: Accessible.Grouping
    Accessible.name: "设备趋势"
    id: root
    objectName: "deviceTrendsPanel"
    function historySourceText() {
        const source = String(shell.deviceHistorySourceLabel || "")
        return shell.sessionMode === "product" && source === "V2 持久化隔离会话 · 本地记录"
            ? "本机保存的设备历史记录" : source
    }
    function trendSummaryText() {
        const summary = String(shell.deviceTrendSummary.formatted_text || "")
        return shell.sessionMode === "product"
            ? summary.replace(/^历史趋势（基于本地 SQLite 记录）/, "历史趋势（依据本机保存的记录）")
            : summary
    }
    function historyStatusText() {
        const status = String(shell.deviceHistoryStatus || "")
        if (shell.sessionMode === "product") {
            const productLabels = {
                "尚无隔离历史数据库；本次只读浏览没有创建数据库或采样。":
                    "尚无本机设备历史记录；此次查看不会创建记录或启动采样。",
                "正在只读读取本次隔离会话的历史；现有内容（若有）为上次读取结果。":
                    "正在读取本机保存的设备历史；若本次读取未完成，仍显示上次已核对的内容。",
                "记录已提交；正在重新读取并核验隔离数据库。":
                    "记录已保存；正在重新读取并核对本机设备历史。"
            }
            if (Object.prototype.hasOwnProperty.call(productLabels, status))
                return productLabels[status]
        }
        return ProductText.statusMessage(status)
    }
    property int cleanupRetentionDays: 90
    readonly property bool cleanupServiceAvailable:
        typeof deviceMonitor !== "undefined" && deviceMonitor !== null
    readonly property bool cleanupUnknown:
        root.cleanupServiceAvailable ? Boolean(deviceMonitor.historyCleanupUnknown) : false
    readonly property string cleanupStatus:
        root.cleanupServiceAvailable
            ? String(deviceMonitor.historyCleanupStatus || "")
            : "当前会话未接入设备历史清理服务；没有生成清理预览。"
    readonly property var cleanupPreview:
        root.cleanupServiceAvailable ? deviceMonitor.historyCleanupPreview : ({})

    ScrollView {
        id: scroll
        anchors.fill: parent
        clip: true
        contentWidth: availableWidth

        GridLayout {
            x: 24
            width: Math.max(0, scroll.availableWidth - 48)
            columns: scroll.availableWidth >= 1040 ? 2 : 1
            rowSpacing: 12
            columnSpacing: 16

            RowLayout {
                Layout.fillWidth: true
                Layout.columnSpan: scroll.availableWidth >= 1040 ? 2 : 1
                Layout.topMargin: 16
                spacing: 10

                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 3
                    Label {
                        text: "历史趋势"
                        color: Theme.Palette.textPrimary
                        font.pixelSize: 20
                        font.weight: Font.Bold
                    }
                    Label {
                        text: root.historySourceText()
                        color: Theme.Palette.textMuted
                        font.pixelSize: 11
                        wrapMode: Text.Wrap
                        Layout.fillWidth: true
                    }
                }
                ZDButton {
                    objectName: "deviceHistoryRefreshButton"
                    text: shell.deviceHistoryLoading ? "正在读取…" : "刷新历史"
                    enabled: shell.deviceHistoryEnabled && !shell.deviceHistoryLoading
                    onClicked: shell.refreshDeviceHistory()
                }
            }

            StatusNotice {
                objectName: "deviceHistoryStatusNotice"
                Layout.fillWidth: true
                Layout.columnSpan: scroll.availableWidth >= 1040 ? 2 : 1
                warning: shell.deviceHistoryStatus.indexOf("失败") >= 0
                    || shell.deviceHistoryStatus.indexOf("尚无") >= 0
                text: root.historyStatusText()
            }

            SectionCard {
                objectName: "deviceHistoryCleanupCard"
                Layout.alignment: Qt.AlignTop
                Layout.fillWidth: true
                title: "设备历史保留"
                subtitle: "不会自动删除历史。清理只作用于预览中明确列出的旧采样，其他设备档案、候选事件和健康记录保留。"
                RowLayout {
                    Layout.fillWidth: true
                    ZDComboBox {
                        accessibleLabel: "历史记录保留天数"
                        objectName: "deviceHistoryRetentionSelector"
                        model: [30, 90, 180, 365]
                        currentIndex: [30, 90, 180, 365].indexOf(root.cleanupRetentionDays)
                        displayText: "保留 " + root.cleanupRetentionDays + " 天"
                        onActivated: function(index) {
                            root.cleanupRetentionDays = model[index]
                        }
                    }
                    ZDButton {
                        objectName: "deviceHistoryCleanupPreviewButton"
                        text: "预览清理范围"
                        enabled: root.cleanupServiceAvailable && shell.deviceHistoryEnabled
                            && !shell.deviceHistoryLoading && !shell.deviceMonitoring
                            && !root.cleanupUnknown
                        onClicked: {
                            const preview = root.cleanupServiceAvailable
                                ? deviceMonitor.previewHistoryCleanup(root.cleanupRetentionDays) : ({})
                            if (preview.token) cleanupDialog.open()
                        }
                    }
                    ZDButton {
                        objectName: "deviceHistoryCleanupRecheckButton"
                        visible: root.cleanupUnknown
                        text: "刷新核对清理结果"
                        enabled: root.cleanupServiceAvailable
                            && !shell.deviceMonitoring && !shell.deviceHistoryLoading
                        onClicked: {
                            if (root.cleanupServiceAvailable)
                                deviceMonitor.recheckHistoryCleanup()
                        }
                    }
                }
                Label {
                    objectName: "deviceHistoryCleanupStatus"
                    text: ProductText.statusMessage(root.cleanupStatus)
                    color: root.cleanupUnknown ? Theme.Palette.warningStatus : Theme.Palette.textMuted
                    font.pixelSize: 11
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }
            }

            SectionCard {
                objectName: "deviceTrendSummaryCard"
                Layout.alignment: Qt.AlignTop
                Layout.fillWidth: true
                title: "采样范围与数据质量"
                subtitle: {
                    const s = shell.deviceTrendSummary
                    if (s.sample_count === undefined)
                        return "尚未读取历史。点击“刷新”读取本地记录，不会触发新采样。"
                    if (!s.sample_count)
                        return "暂无样本；没有伪造趋势或用 0 填补缺失。"
                    return "采样时间（本机） " + LocalTime.fromIso(s.first_sample, true) + " 至 "
                        + LocalTime.fromIso(s.last_sample, true)
                        + " · " + (s.history_sample_limited ? "最近最多 " : "")
                        + s.sample_count + " 条原始样本"
                }
                Label {
                    objectName: "deviceTrendDataCounts"
                    text: {
                        const s = shell.deviceTrendSummary
                        if (s.sample_count === undefined || !s.sample_count) return "有效数据将在开始监测后按真实时间记录。"
                        const m = s.missing_counts || ({})
                        const invalid = s.invalid_counts || ({})
                        return "CPU 有效 " + (s.cpu_percent ? s.cpu_percent.count : 0)
                            + " / 缺失 " + (m.cpu_percent || 0) + " / 无效 " + (invalid.cpu_percent || 0)
                            + "；内存有效 " + (s.memory_percent ? s.memory_percent.count : 0)
                            + " / 缺失 " + (m.memory_percent || 0) + " / 无效 " + (invalid.memory_percent || 0)
                            + "；频率有效 " + (s.cpu_frequency_ghz ? s.cpu_frequency_ghz.count : 0)
                            + " / 缺失 " + (m.cpu_frequency_ghz || 0)
                    }
                    color: Theme.Palette.textMuted
                    font.pixelSize: 11
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }
                Label {
                    objectName: "deviceTrendGapNotice"
                    visible: shell.deviceTrendSummary.sample_count > 0
                    text: {
                        const s = shell.deviceTrendSummary
                        const largest = s.largest_gap_seconds === null || s.largest_gap_seconds === undefined
                            ? "—" : Number(s.largest_gap_seconds).toFixed(1) + " 秒"
                        return "采样空档 " + (s.gap_count || 0) + " 处 · 最大空档 " + largest
                            + "；空档时段不代表持续采样。读取耗时 "
                            + Number(s.read_duration_ms || 0).toFixed(1) + " ms。"
                    }
                    color: Theme.Palette.textSubtle
                    font.pixelSize: 10
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }
                Label {
                    objectName: "deviceTrendSampleLimitNotice"
                    visible: Boolean(shell.deviceTrendSummary.sample_series_limited)
                        || Boolean(shell.deviceTrendSummary.history_sample_limited)
                    text: {
                        const s = shell.deviceTrendSummary
                        if (s.history_sample_limited)
                            return "趋势统计仅分析最近最多 " + s.history_sample_limit
                                + " 条样本；更旧样本未纳入。图表再从该范围均匀抽样为最多 1000 点。"
                        return "统计覆盖当前样本；图表仅展示最多 1000 个均匀抽样点。"
                    }
                    color: Theme.Palette.textSubtle
                    font.pixelSize: 10
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }
                Label {
                    objectName: "deviceTrendEventLimitNotice"
                    visible: Boolean(shell.deviceTrendSummary.history_event_limited)
                    text: "候选事件统计只涵盖最近最多 10000 条；更早事件未纳入，不代表没有发生。"
                    color: Theme.Palette.textSubtle
                    font.pixelSize: 10
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }
            }

            SectionCard {
                objectName: "deviceCpuTrendCard"
                Layout.alignment: Qt.AlignTop
                Layout.fillWidth: true
                title: "CPU 使用率"
                subtitle: _statsText(shell.deviceTrendSummary.cpu_percent, "%")
                TrendLineChart {
                    objectName: "deviceCpuTrendChart"
                    Layout.fillWidth: true
                    Layout.preferredHeight: 116
                    points: shell.deviceTrendSummary.sample_series || []
                    metricKey: "cpu_percent"
                    lineColor: Theme.Palette.accent
                }
            }

            SectionCard {
                objectName: "deviceMemoryTrendCard"
                Layout.alignment: Qt.AlignTop
                Layout.fillWidth: true
                title: "内存使用率"
                subtitle: _statsText(shell.deviceTrendSummary.memory_percent, "%")
                TrendLineChart {
                    objectName: "deviceMemoryTrendChart"
                    Layout.fillWidth: true
                    Layout.preferredHeight: 116
                    points: shell.deviceTrendSummary.sample_series || []
                    metricKey: "memory_percent"
                    lineColor: Theme.Palette.infoText
                }
            }

            SectionCard {
                objectName: "deviceFrequencyTrendCard"
                Layout.alignment: Qt.AlignTop
                Layout.fillWidth: true
                visible: Number((shell.deviceTrendSummary.cpu_frequency_ghz || ({})).count || 0) > 0
                title: "CPU 频率"
                subtitle: _statsText(shell.deviceTrendSummary.cpu_frequency_ghz, " GHz")
                TrendLineChart {
                    objectName: "deviceFrequencyTrendChart"
                    Layout.fillWidth: true
                    Layout.preferredHeight: 116
                    points: shell.deviceTrendSummary.sample_series || []
                    metricKey: "cpu_frequency_ghz"
                    lineColor: Theme.Palette.warningStatus
                }
            }

            SectionCard {
                objectName: "deviceFrequencyUnavailableCard"
                Layout.alignment: Qt.AlignTop
                Layout.fillWidth: true
                visible: Number((shell.deviceTrendSummary.cpu_frequency_ghz || ({})).count || 0) === 0
                    && shell.deviceTrendSummary.sample_count > 0
                title: "CPU 频率"
                subtitle: "没有有效频率读数；不把不可用值当作降频。"
                Label {
                    text: "缺失 " + Number((shell.deviceTrendSummary.missing_counts || ({})).cpu_frequency_ghz || 0)
                        + " 条 · 无效 " + Number((shell.deviceTrendSummary.invalid_counts || ({})).cpu_frequency_ghz || 0)
                    color: Theme.Palette.textMuted
                    font.pixelSize: 11
                    Layout.fillWidth: true
                }
            }

            SectionCard {
                objectName: "devicePowerHistoryCard"
                Layout.alignment: Qt.AlignTop
                Layout.fillWidth: true
                title: "供电状态"
                subtitle: {
                    const counts = shell.deviceTrendSummary.power_counts || ({})
                    const names = Object.keys(counts)
                    return names.length ? names.map(k => _powerName(k) + " " + counts[k] + " 次").join(" · ")
                        : "尚无供电状态记录"
                }
                Repeater {
                    model: (shell.deviceTrendSummary.power_changes || []).slice(-10)
                    delegate: Label {
                        required property var modelData
                        text: LocalTime.fromIso(modelData.time, true) + "（本机时间） · " + modelData.from + " → " + modelData.to
                        color: Theme.Palette.textMuted
                        font.pixelSize: 10
                        wrapMode: Text.Wrap
                        Layout.fillWidth: true
                    }
                }
                Label {
                    visible: Number(shell.deviceTrendSummary.power_change_count || 0) === 0
                        && Number(shell.deviceTrendSummary.sample_count || 0) > 0
                    text: "当前记录中未见状态变化；这不表示设备没有其他问题。"
                    color: Theme.Palette.textSubtle
                    font.pixelSize: 10
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }
                Label {
                    visible: Boolean(shell.deviceTrendSummary.power_changes_limited)
                    text: "列表只显示最近状态变化；总次数基于完整历史。"
                    color: Theme.Palette.textSubtle
                    font.pixelSize: 10
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }
            }

            SectionCard {
                objectName: "deviceTrendCandidatesCard"
                Layout.alignment: Qt.AlignTop
                Layout.fillWidth: true
                title: "规则候选事件"
                subtitle: Number(shell.deviceTrendSummary.event_count || 0) > 0
                    ? "候选事件来自既有本地规则，不能作为已确诊硬件故障。"
                    : "未记录候选异常；这不等于设备完全健康。"
                Repeater {
                    model: shell.deviceTrendSummary.candidate_events || []
                    delegate: Rectangle {
                        required property var modelData
                        objectName: "deviceCandidateEvent_" + modelData.token
                        Layout.fillWidth: true
                        implicitHeight: candidateText.implicitHeight + 16
                        radius: 8
                        color: Theme.Palette.surfaceWarning
                        ColumnLayout {
                            id: candidateText
                            anchors.fill: parent
                            anchors.margins: 8
                            Label {
                                text: modelData.label
                                color: Theme.Palette.warningText
                                font.pixelSize: 10
                                font.weight: Font.DemiBold
                                Layout.fillWidth: true
                            }
                            Label {
                                text: modelData.rule + " · " + LocalTime.fromIso(modelData.started_at_utc, true) + "（本机时间）"
                                    + (modelData.ended_at_utc ? " · " + ProductText.statusMessage(modelData.status) : " · 尚未结束")
                                color: Theme.Palette.textMuted
                                font.pixelSize: 10
                                wrapMode: Text.Wrap
                                Layout.fillWidth: true
                            }
                        }
                    }
                }
                Label {
                    visible: Number(shell.deviceTrendSummary.event_count || 0)
                        > (shell.deviceTrendSummary.candidate_events || []).length
                    text: shell.deviceTrendSummary.history_event_limited
                        ? "候选事件统计仅分析最近最多 10000 条；更旧事件未纳入。详情另限最近 50 条。"
                        : "候选事件详情已截取；当前已分析事件范围内的计数有效。"
                    color: Theme.Palette.textSubtle
                    font.pixelSize: 10
                    Layout.fillWidth: true
                }
            }

            SectionCard {
                objectName: "deviceTrendExplanationCard"
                Layout.alignment: Qt.AlignTop
                Layout.fillWidth: true
                Layout.columnSpan: scroll.availableWidth >= 1040 ? 2 : 1
                Layout.bottomMargin: 20
                title: "解释与数据边界"
                subtitle: "候选异常不等于硬件故障结论；空档不代表持续采样。"
                Label {
                    text: root.trendSummaryText() || "刷新历史后显示趋势分析说明。"
                    color: Theme.Palette.textMuted
                    font.pixelSize: 10
                    wrapMode: Text.Wrap
                    textFormat: Text.PlainText
                    Layout.fillWidth: true
                }
                Label {
                    visible: Boolean(shell.deviceTrendSummary.formatted_text_limited)
                    text: "文字摘要为控制界面长度而截断；上方数量和图表范围保持明确。"
                    color: Theme.Palette.textSubtle
                    font.pixelSize: 10
                    Layout.fillWidth: true
                }
            }
        }
    }

    ZDDialog {
        id: cleanupDialog
        objectName: "deviceHistoryCleanupConfirmation"
        modal: true
        title: "确认清理旧设备样本"
        standardButtons: Dialog.Ok | Dialog.Cancel
        property string confirmationToken: ""
        onOpened: confirmationToken = String(root.cleanupPreview.token || "")
        onAccepted: {
            if (root.cleanupServiceAvailable)
                deviceMonitor.confirmHistoryCleanup(confirmationToken, true)
            confirmationToken = ""
        }
        onRejected: {
            if (confirmationToken && root.cleanupServiceAvailable)
                deviceMonitor.confirmHistoryCleanup(confirmationToken, false)
            confirmationToken = ""
        }
        contentItem: ColumnLayout {
            Label {
                objectName: "deviceHistoryCleanupConfirmationSummary"
                text: {
                    const p = root.cleanupPreview || ({})
                    return "将删除早于 " + String(p.cutoffUtc || "未知时间") + " 的 "
                        + (p.count || 0) + " 条最早采样。"
                        + (p.hasMore ? "更旧记录不会包含在本次确认内。" : "")
                }
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
            Label {
                text: "本次只删除设备采样行；不会删除档案事实、规则候选事件、诊断记录、人工健康记录或任务审计。确认后无法撤销。"
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
        }
    }

    function _statsText(stats, suffix) {
        if (!stats || !Number(stats.count || 0)) return "暂无有效数据"
        return "有效 " + stats.count + " 条 · 平均 " + Number(stats.average).toFixed(2) + suffix
            + " · 最低 " + Number(stats.minimum).toFixed(2) + suffix
            + " · 最高 " + Number(stats.maximum).toFixed(2) + suffix
    }

    function _powerName(value) {
        if (value === "plugged_in") return "已接电"
        if (value === "unplugged") return "未接电"
        if (value === "unknown") return "未知"
        return "未识别状态"
    }
}
