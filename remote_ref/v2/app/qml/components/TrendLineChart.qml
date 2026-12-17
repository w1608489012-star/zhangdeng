import QtQuick
import "../theme" as Theme

Item {
    id: root
    property var points: []
    property string metricKey: ""
    property color lineColor: Theme.Palette.accent

    Canvas {
        id: canvas
        anchors.fill: parent
        onPaint: {
            const ctx = getContext("2d")
            ctx.clearRect(0, 0, width, height)
            ctx.fillStyle = Theme.Palette.surfaceSoft
            ctx.fillRect(0, 0, width, height)
            const left = 12
            const right = Math.max(left + 1, width - 8)
            const top = 8
            const bottom = Math.max(top + 1, height - 16)
            ctx.strokeStyle = Theme.Palette.borderSubtle
            ctx.lineWidth = 1
            for (let grid = 0; grid < 4; grid++) {
                const y = top + (bottom - top) * grid / 3
                ctx.beginPath()
                ctx.moveTo(left, y)
                ctx.lineTo(right, y)
                ctx.stroke()
            }
            const series = root.points || []
            let minValue = Infinity
            let maxValue = -Infinity
            for (let i = 0; i < series.length; i++) {
                const value = series[i][root.metricKey]
                if (typeof value === "number" && isFinite(value)) {
                    minValue = Math.min(minValue, value)
                    maxValue = Math.max(maxValue, value)
                }
            }
            if (!isFinite(minValue) || !isFinite(maxValue)) {
                ctx.fillStyle = Theme.Palette.textMuted
                ctx.font = "12px sans-serif"
                ctx.fillText("暂无有效读数", left, Math.max(20, height / 2))
                return
            }
            let span = maxValue - minValue
            if (span === 0) span = Math.max(Math.abs(maxValue) * 0.1, 1)
            const pad = span * 0.08
            minValue -= pad
            maxValue += pad
            ctx.beginPath()
            ctx.strokeStyle = root.lineColor
            ctx.lineWidth = 2
            let activeSegment = false
            for (let i = 0; i < series.length; i++) {
                const value = series[i][root.metricKey]
                if (typeof value !== "number" || !isFinite(value)) {
                    activeSegment = false
                    continue
                }
                const x = series.length <= 1 ? (left + right) / 2
                    : left + (right - left) * i / (series.length - 1)
                const y = bottom - (bottom - top) * (value - minValue) / (maxValue - minValue)
                if (!activeSegment) {
                    ctx.moveTo(x, y)
                    activeSegment = true
                } else {
                    ctx.lineTo(x, y)
                }
            }
            ctx.stroke()
        }
        Component.onCompleted: requestPaint()
    }

    onPointsChanged: canvas.requestPaint()
    onMetricKeyChanged: canvas.requestPaint()
    onLineColorChanged: canvas.requestPaint()
}
