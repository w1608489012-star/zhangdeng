import QtQuick
import QtQuick.Controls
import "../theme" as Theme

Rectangle {
    id: root
    property string message: ""
    property string labelObjectName: ""

    implicitHeight: Math.max(54, emptyLabel.implicitHeight + 20)
    radius: Theme.Palette.subCardRadius
    color: Theme.Palette.surfaceSecondary
    border.width: 0

    Canvas {
        id: dashedBorder
        anchors.fill: parent
        antialiasing: true
        onPaint: {
            const ctx = getContext("2d")
            const inset = 0.5
            const radius = 10
            ctx.reset()
            ctx.setLineDash([4, 4])
            ctx.lineWidth = 1
            ctx.strokeStyle = Theme.Palette.borderAccent
            ctx.beginPath()
            ctx.moveTo(inset + radius, inset)
            ctx.lineTo(width - inset - radius, inset)
            ctx.quadraticCurveTo(width - inset, inset, width - inset, inset + radius)
            ctx.lineTo(width - inset, height - inset - radius)
            ctx.quadraticCurveTo(width - inset, height - inset,
                                 width - inset - radius, height - inset)
            ctx.lineTo(inset + radius, height - inset)
            ctx.quadraticCurveTo(inset, height - inset, inset, height - inset - radius)
            ctx.lineTo(inset, inset + radius)
            ctx.quadraticCurveTo(inset, inset, inset + radius, inset)
            ctx.closePath()
            ctx.stroke()
            ctx.setLineDash([])
        }
        onWidthChanged: requestPaint()
        onHeightChanged: requestPaint()
        Connections {
            target: Theme.Palette
            function onThemeModeChanged() { dashedBorder.requestPaint() }
        }
    }

    Label {
        id: emptyLabel
        objectName: root.labelObjectName
        anchors.fill: parent
        anchors.margins: 10
        text: root.message
        color: Theme.Palette.textMuted
        font.family: Theme.Palette.fontFamily
        font.pixelSize: Theme.Metrics.secondaryText
        wrapMode: Text.Wrap
        verticalAlignment: Text.AlignVCenter
    }
}
