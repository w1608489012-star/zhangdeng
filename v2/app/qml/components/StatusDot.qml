import QtQuick
import "../theme" as Theme

Rectangle {
    id: root
    property string state: "info"
    implicitWidth: 8
    implicitHeight: 8
    radius: width / 2
    color: state === "success" || state === "available" ? Theme.Palette.success
         : state === "warning" || state === "unknown" ? Theme.Palette.warning
         : state === "danger" || state === "failed" ? Theme.Palette.danger
         : state === "neutral" ? Theme.Palette.textSubtle
         : Theme.Palette.info
    Accessible.ignored: true
}
