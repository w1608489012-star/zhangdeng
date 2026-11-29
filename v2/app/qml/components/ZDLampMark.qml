import QtQuick
import "../theme" as Theme

Canvas {
    id: root
    implicitWidth: 24
    implicitHeight: 24
    Accessible.ignored: true
    onPaint: {
        const ctx = getContext("2d")
        ctx.reset()
        ctx.beginPath()
        ctx.moveTo(width * 0.5, height * 0.06)
        ctx.bezierCurveTo(width * 0.68, height * 0.28, width * 0.8, height * 0.42, width * 0.8, height * 0.62)
        ctx.bezierCurveTo(width * 0.8, height * 0.83, width * 0.66, height * 0.96, width * 0.5, height * 0.96)
        ctx.bezierCurveTo(width * 0.27, height * 0.96, width * 0.17, height * 0.76, width * 0.21, height * 0.58)
        ctx.bezierCurveTo(width * 0.25, height * 0.39, width * 0.41, height * 0.22, width * 0.5, height * 0.06)
        ctx.closePath()
        ctx.fillStyle = Theme.Palette.brandRed
        ctx.fill()
        ctx.beginPath()
        ctx.moveTo(width * 0.5, height * 0.34)
        ctx.bezierCurveTo(width * 0.62, height * 0.49, width * 0.68, height * 0.59, width * 0.64, height * 0.72)
        ctx.bezierCurveTo(width * 0.6, height * 0.84, width * 0.41, height * 0.86, width * 0.36, height * 0.74)
        ctx.bezierCurveTo(width * 0.31, height * 0.62, width * 0.41, height * 0.48, width * 0.5, height * 0.34)
        ctx.closePath()
        ctx.fillStyle = Theme.Palette.brandGold
        ctx.fill()
    }
}
