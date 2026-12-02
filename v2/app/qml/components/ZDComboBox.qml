import QtQuick
import QtQuick.Controls
import "../theme" as Theme

ComboBox {
    id: control
    property string placeholderText: ""
    implicitHeight: Theme.Palette.controlHeight
    leftPadding: 13
    rightPadding: 36
    font.family: Theme.Palette.fontFamily
    font.pixelSize: Theme.Palette.fontBody
    Accessible.description: "使用方向键选择，Enter 确认，Esc 关闭列表"

    contentItem: Text {
        leftPadding: control.leftPadding
        rightPadding: control.rightPadding
        text: control.currentIndex < 0 || control.displayText.length === 0
            ? (control.placeholderText.length ? control.placeholderText : (control.count > 0 ? "请选择" : "当前没有可选项"))
            : control.displayText
        color: !control.enabled ? Theme.Palette.mutedInk
            : (control.currentIndex < 0 || control.displayText.length === 0 ? Theme.Palette.textPlaceholder : Theme.Palette.ink)
        font: control.font
        verticalAlignment: Text.AlignVCenter
        elide: Text.ElideRight
    }
    indicator: ZDIcon {
        name: "chevron-down"
        ink: control.visualFocus ? Theme.Palette.primary : Theme.Palette.mutedInk
        width: 16
        height: 16
        anchors.right: parent.right
        anchors.rightMargin: 12
        anchors.verticalCenter: parent.verticalCenter
    }
    background: Rectangle {
        radius: Theme.Palette.controlRadius
        color: Theme.Palette.surface
        border.width: control.visualFocus ? 2 : 1
        border.color: control.visualFocus ? Theme.Palette.focus : Theme.Palette.controlBorder
    }
    delegate: ItemDelegate {
        id: itemDelegate
        required property int index
        width: control.width - 8
        height: Theme.Palette.controlHeight
        highlighted: control.highlightedIndex === index
        contentItem: Text {
            text: control.textAt(index)
            color: itemDelegate.highlighted ? Theme.Palette.ink : Theme.Palette.mutedInk
            font.family: Theme.Palette.fontFamily
            font.pixelSize: Theme.Palette.fontBody
            verticalAlignment: Text.AlignVCenter
            leftPadding: 10
        }
        background: Rectangle {
            radius: 7
            color: itemDelegate.highlighted ? Theme.Palette.infoSurface : "transparent"
        }
    }
    popup: Popup {
        y: control.height + 5
        width: control.width
        implicitHeight: Math.min(contentItem.implicitHeight + topPadding + bottomPadding, 300)
        padding: 4
        closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
        background: Rectangle {
            radius: 12
            color: Theme.Palette.surface
            border.color: Theme.Palette.border
            border.width: 1
        }
        contentItem: ListView {
            clip: true
            implicitHeight: contentHeight
            model: control.popup.visible ? control.delegateModel : null
            currentIndex: control.highlightedIndex
            ScrollBar.vertical: ZDScrollBar { }
        }
    }
}
