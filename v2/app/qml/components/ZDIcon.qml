import QtQuick
import "../theme" as Theme

Canvas {
    id: root
    property string name: "home"
    property color ink: Theme.Palette.primary
    implicitWidth: 20
    implicitHeight: 20
    Accessible.ignored: true

    onNameChanged: requestPaint()
    onInkChanged: requestPaint()
    onWidthChanged: requestPaint()
    onHeightChanged: requestPaint()
    onVisibleChanged: if (visible) requestPaint()

    onPaint: {
        const ctx = getContext("2d")
        ctx.reset()
        ctx.strokeStyle = root.ink
        ctx.fillStyle = root.ink
        ctx.lineWidth = 1.7
        ctx.lineCap = "round"
        ctx.lineJoin = "round"
        const p = (x, y) => Qt.point(x * width / 24, y * height / 24)
        const line = (a, b) => { ctx.beginPath(); ctx.moveTo(p(a[0], a[1]).x, p(a[0], a[1]).y); ctx.lineTo(p(b[0], b[1]).x, p(b[0], b[1]).y); ctx.stroke() }
        if (name === "home") {
            ctx.beginPath(); ctx.moveTo(p(3, 11).x, p(3, 11).y); ctx.lineTo(p(12, 4).x, p(12, 4).y); ctx.lineTo(p(21, 11).x, p(21, 11).y); ctx.lineTo(p(19, 11).x, p(19, 11).y); ctx.lineTo(p(19, 20).x, p(19, 20).y); ctx.lineTo(p(14, 20).x, p(14, 20).y); ctx.lineTo(p(14, 15).x, p(14, 15).y); ctx.lineTo(p(10, 15).x, p(10, 15).y); ctx.lineTo(p(10, 20).x, p(10, 20).y); ctx.lineTo(p(5, 20).x, p(5, 20).y); ctx.lineTo(p(5, 11).x, p(5, 11).y); ctx.closePath(); ctx.stroke()
        } else if (name === "workspace") {
            ctx.strokeRect(p(3, 5).x, p(3, 5).y, width * 13 / 24, height * 14 / 24)
            ctx.strokeRect(p(9, 9).x, p(9, 9).y, width * 12 / 24, height * 12 / 24)
        } else if (name === "files") {
            ctx.beginPath(); ctx.moveTo(p(6, 3).x, p(6, 3).y); ctx.lineTo(p(14, 3).x, p(14, 3).y); ctx.lineTo(p(19, 8).x, p(19, 8).y); ctx.lineTo(p(19, 21).x, p(19, 21).y); ctx.lineTo(p(6, 21).x, p(6, 21).y); ctx.closePath(); ctx.stroke(); line([14, 3], [14, 8]); line([14, 8], [19, 8]); line([9, 13], [16, 13]); line([9, 17], [16, 17])
        } else if (name === "automation") {
            line([6, 6], [17, 8]); line([6, 18], [17, 16]); line([8, 8], [8, 16]); ctx.beginPath(); ctx.arc(p(6, 6).x, p(6, 6).y, width * 2.3 / 24, 0, Math.PI * 2); ctx.stroke(); ctx.beginPath(); ctx.arc(p(18, 8).x, p(18, 8).y, width * 2.3 / 24, 0, Math.PI * 2); ctx.stroke(); ctx.beginPath(); ctx.arc(p(18, 16).x, p(18, 16).y, width * 2.3 / 24, 0, Math.PI * 2); ctx.stroke(); ctx.beginPath(); ctx.arc(p(8, 18).x, p(8, 18).y, width * 2.3 / 24, 0, Math.PI * 2); ctx.stroke()
        } else if (name === "knowledge") {
            ctx.beginPath(); ctx.moveTo(p(3, 5).x, p(3, 5).y); ctx.quadraticCurveTo(p(8, 3).x, p(8, 3).y, p(12, 6).x, p(12, 6).y); ctx.quadraticCurveTo(p(16, 3).x, p(16, 3).y, p(21, 5).x, p(21, 5).y); ctx.lineTo(p(21, 19).x, p(21, 19).y); ctx.quadraticCurveTo(p(16, 17).x, p(16, 17).y, p(12, 20).x, p(12, 20).y); ctx.quadraticCurveTo(p(8, 17).x, p(8, 17).y, p(3, 19).x, p(3, 19).y); ctx.closePath(); ctx.stroke(); line([12, 6], [12, 20])
        } else if (name === "all") {
            [4, 13].forEach(x => [4, 13].forEach(y => ctx.strokeRect(p(x, y).x, p(x, y).y, width * 6 / 24, height * 6 / 24)))
        } else if (name === "settings") {
            const c = p(12, 12); ctx.beginPath(); ctx.arc(c.x, c.y, width * 5 / 24, 0, Math.PI * 2); ctx.stroke(); ctx.beginPath(); ctx.arc(c.x, c.y, width * 1.4 / 24, 0, Math.PI * 2); ctx.stroke(); [[12, 2, 12, 5], [12, 19, 12, 22], [2, 12, 5, 12], [19, 12, 22, 12], [5, 5, 7, 7], [17, 17, 19, 19], [19, 5, 17, 7], [7, 17, 5, 19]].forEach(v => line([v[0], v[1]], [v[2], v[3]]))
        } else if (name === "search") {
            const c = p(10, 10); ctx.beginPath(); ctx.arc(c.x, c.y, width * 6 / 24, 0, Math.PI * 2); ctx.stroke(); line([14.5, 14.5], [21, 21])
        } else if (name === "chevron-down") {
            line([6, 9], [12, 15]); line([12, 15], [18, 9])
        } else if (name === "chevron-right") {
            line([9, 6], [15, 12]); line([15, 12], [9, 18])
        } else if (name === "check") {
            ctx.beginPath(); ctx.moveTo(p(4, 12).x, p(4, 12).y); ctx.lineTo(p(10, 18).x, p(10, 18).y); ctx.lineTo(p(20, 6).x, p(20, 6).y); ctx.stroke()
        } else if (name === "alert") {
            ctx.beginPath(); ctx.moveTo(p(12, 3).x, p(12, 3).y); ctx.lineTo(p(22, 20).x, p(22, 20).y); ctx.lineTo(p(2, 20).x, p(2, 20).y); ctx.closePath(); ctx.stroke(); line([12, 8], [12, 14]); ctx.beginPath(); ctx.arc(p(12, 17).x, p(12, 17).y, width * 0.8 / 24, 0, Math.PI * 2); ctx.fill()
        } else if (name === "error") {
            const c = p(12, 12); ctx.beginPath(); ctx.arc(c.x, c.y, width * 9 / 24, 0, Math.PI * 2); ctx.stroke(); line([8, 8], [16, 16]); line([16, 8], [8, 16])
        } else if (name === "info") {
            const c = p(12, 12); ctx.beginPath(); ctx.arc(c.x, c.y, width * 9 / 24, 0, Math.PI * 2); ctx.stroke(); ctx.beginPath(); ctx.arc(p(12, 7).x, p(12, 7).y, width * 0.8 / 24, 0, Math.PI * 2); ctx.fill(); line([12, 10], [12, 17])
        } else if (name === "device") {
            const c = p(12, 12); ctx.beginPath(); ctx.arc(c.x, c.y, width * 8 / 24, 0, Math.PI * 2); ctx.stroke(); ctx.beginPath(); ctx.arc(c.x, c.y, width * 2.6 / 24, 0, Math.PI * 2); ctx.fill()
        } else if (name === "favorite") {
            ctx.beginPath(); ctx.moveTo(p(12, 3).x, p(12, 3).y); ctx.lineTo(p(14.7, 9).x, p(14.7, 9).y); ctx.lineTo(p(21, 9.6).x, p(21, 9.6).y); ctx.lineTo(p(16.2, 13.8).x, p(16.2, 13.8).y); ctx.lineTo(p(17.5, 20).x, p(17.5, 20).y); ctx.lineTo(p(12, 16.8).x, p(12, 16.8).y); ctx.lineTo(p(6.5, 20).x, p(6.5, 20).y); ctx.lineTo(p(7.8, 13.8).x, p(7.8, 13.8).y); ctx.lineTo(p(3, 9.6).x, p(3, 9.6).y); ctx.lineTo(p(9.3, 9).x, p(9.3, 9).y); ctx.closePath(); ctx.stroke()
        } else {
            ctx.beginPath(); ctx.arc(p(12, 12).x, p(12, 12).y, width * 7 / 24, 0, Math.PI * 2); ctx.stroke()
        }
    }
}
