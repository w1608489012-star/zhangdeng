import QtQuick
import QtQuick.Controls
import "../theme" as Theme

Column {
    id: root
    property string symbol: "◌"
    property string title: "这里还没有内容"
    property string detail: "数据由真实业务服务提供；读取失败不会显示成空列表。"
    spacing: 8
    horizontalAlignment: Qt.AlignHCenter
    Accessible.role: Accessible.StaticText
    Accessible.name: title + "。" + detail
    Rectangle {
        width: 48; height: 48; radius: 17
        color: Theme.Palette.infoSurface
        anchors.horizontalCenter: parent.horizontalCenter
        Text { anchors.centerIn: parent; text: root.symbol; color: Theme.Palette.primary; font.pixelSize: 24 }
    }
    Text { text: root.title; color: Theme.Palette.ink; font.family: Theme.Palette.fontFamily; font.pixelSize: Theme.Palette.fontSection; font.weight: Font.DemiBold; anchors.horizontalCenter: parent.horizontalCenter }
    Text { text: root.detail; color: Theme.Palette.mutedInk; font.family: Theme.Palette.fontFamily; font.pixelSize: Theme.Palette.fontSecondary; wrapMode: Text.WordWrap; horizontalAlignment: Text.AlignHCenter; width: Math.min(420, root.width); anchors.horizontalCenter: parent.horizontalCenter }
}
