import QtQuick
import "../theme" as Theme
import "LocalTime.js" as LocalTime

Item {
    id: root
    property var points: []
    property string metricKey: ""
    property color lineColor: Theme.Palette.accent
    property var normalizedTimePositions: []
    property real timeRangeStart: 0
    property real timeRangeEnd: 0
    property bool renderEnabled: true

    function _rebuildTimePositions() {
        const series = points || []
        let first = Infinity
        let last = -Infinity
        for (let i = 0; i < series.length; i++) {
            const stamp = series[i].timestamp_epoch
            if (series[i].timestamp_valid && typeof stamp === "number" && isFinite(stamp)) {
                first = Math.min(first, stamp)
                last = Math.max(last, stamp)
            }
        }
        timeRangeStart = isFinite(first) ? first : 0
        timeRangeEnd = isFinite(last) ? last : 0
        const span = last - first
        const positions = []
        for (let i = 0; i < series.length; i++) {
            const stamp = series[i].timestamp_epoch
            positions.push(series[i].timestamp_valid && typeof stamp === "number" && isFinite(stamp)
                ? (span > 0 ? (stamp - first) / span : 0.5) : null)
        }
        normalizedTimePositions = positions
    }

    Canvas {
        id: canvas
        objectName: root.objectName + "Canvas"
        visible: root.renderEnabled
        anchors.fill: parent
        onPaint: {
            const ctx = getContext("2d")
            ctx.clearRect(0, 0, width, height)
            ctx.fillStyle = Theme.Palette.surfaceSoft
            ctx.fillRect(0, 0, width, height)
            const left = 38
            const right = Math.max(left + 1, width - 8)
            const top = 10
            const bottom = Math.max(top + 1, height - 25)
            const series = root.points || []
            const positions = root.normalizedTimePositions || []
            const key = root.metricKey
            let minValue = Infinity
            let maxValue = -Infinity
            for (let i = 0; i < series.length; i++) {
                const value = series[i][key]
                if (typeof value === "number" && isFinite(value)) {
                    minValue = Math.min(minValue, value)
                    maxValue = Math.max(maxValue, value)
                }
            }
            ctx.strokeStyle = Theme.Palette.borderSubtle
            ctx.lineWidth = 1
            ctx.fillStyle = Theme.Palette.textSubtle
            ctx.font = "9px sans-serif"
            if (!isFinite(minValue) || !isFinite(maxValue)) {
                for (let grid = 0; grid < 3; grid++) {
                    const y = top + (bottom - top) * grid / 2
                    ctx.beginPath(); ctx.moveTo(left, y); ctx.lineTo(right, y); ctx.stroke()
                }
                ctx.fillText("暂无有效读数", left + 8, Math.max(22, height / 2))
                ctx.fillText("时间（本机）", left, height - 6)
                return
            }

            let axisMin = 0
            let axisMax = key === "cpu_percent" || key === "memory_percent"
                ? 100 : Math.max(maxValue * 1.08, 1)
            if (axisMax <= axisMin) axisMax = 1
            for (let grid = 0; grid < 3; grid++) {
                const fraction = grid / 2
                const y = top + (bottom - top) * fraction
                const value = axisMax - (axisMax - axisMin) * fraction
                ctx.beginPath(); ctx.moveTo(left, y); ctx.lineTo(right, y); ctx.stroke()
                ctx.textAlign = "right"
                ctx.fillText(value.toFixed(key === "cpu_frequency_ghz" ? 1 : 0)
                    + (key === "cpu_frequency_ghz" ? " GHz" : "%"), left - 4, y + 3)
            }

            ctx.beginPath()
            ctx.strokeStyle = root.lineColor
            ctx.lineWidth = 2
            const breakKey = "break_before_" + key
            let activeSegment = false
            for (let i = 0; i < series.length; i++) {
                const value = series[i][key]
                const normalizedX = positions[i]
                if (typeof value !== "number" || !isFinite(value)
                        || typeof normalizedX !== "number" || !isFinite(normalizedX)
                        || !series[i].timestamp_valid) {
                    activeSegment = false
                    continue
                }
                if (series[i][breakKey]) activeSegment = false
                const x = left + (right - left) * normalizedX
                const y = bottom - (bottom - top) * (value - axisMin) / (axisMax - axisMin)
                if (!activeSegment) {
                    ctx.moveTo(x, y)
                    ctx.arc(x, y, 2.5, 0, Math.PI * 2)
                    activeSegment = true
                } else {
                    ctx.lineTo(x, y)
                }
            }
            ctx.stroke()

            const start = root.timeRangeStart
            const end = root.timeRangeEnd
            ctx.fillStyle = Theme.Palette.textSubtle
            ctx.font = "9px sans-serif"
            ctx.textAlign = "right"
            ctx.fillText("时间（本机）", right, height - 20)
            if (end > start) {
                const tickValues = [start, (start + end) / 2, end]
                for (let i = 0; i < tickValues.length; i++) {
                    const x = left + (right - left) * i / 2
                    const label = LocalTime.fromEpochSeconds(tickValues[i], false)
                    ctx.textAlign = i === 0 ? "left" : (i === 2 ? "right" : "center")
                    ctx.fillText(label, x, height - 7)
                }
            } else {
                ctx.textAlign = "left"
                ctx.fillText("单个时间点 · 本机时间", left, height - 7)
            }
        }
        Component.onCompleted: requestPaint()
        onWidthChanged: requestPaint()
        onHeightChanged: requestPaint()
    }

    Component.onCompleted: _rebuildTimePositions()
    onPointsChanged: { _rebuildTimePositions(); canvas.requestPaint() }
    onMetricKeyChanged: canvas.requestPaint()
    onLineColorChanged: canvas.requestPaint()
}
