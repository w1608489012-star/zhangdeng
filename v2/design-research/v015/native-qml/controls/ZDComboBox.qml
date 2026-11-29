import QtQuick
import QtQuick.Controls

ComboBox {
    id: control
    implicitHeight: Tokens.controlHeight
    leftPadding: 13
    rightPadding: 36
    font.family: Tokens.fontFamily
    font.pixelSize: Tokens.fontBody
    Accessible.description: "使用方向键选择，Enter 确认，Esc 关闭列表"

    contentItem: Text {
        leftPadding: control.leftPadding
        rightPadding: control.rightPadding
        text: control.displayText
        color: control.enabled ? Tokens.ink : Tokens.mutedInk
        font: control.font
        verticalAlignment: Text.AlignVCenter
        elide: Text.ElideRight
    }
    indicator: Text {
        text: control.popup.visible ? "⌃" : "⌄"
        color: control.visualFocus ? Tokens.primary : Tokens.mutedInk
        font.pixelSize: 20
        anchors.right: parent.right
        anchors.rightMargin: 12
        anchors.verticalCenter: parent.verticalCenter
    }
    background: Rectangle {
        radius: Tokens.controlRadius
        color: Tokens.surface
        border.width: control.visualFocus ? 2 : 1
        border.color: control.visualFocus ? Tokens.focus : Tokens.border
    }
    delegate: ItemDelegate {
        required property int index
        width: control.width - 8
        height: Tokens.controlHeight
        highlighted: control.highlightedIndex === index
        contentItem: Text {
            text: control.textAt(index)
            color: highlighted ? Tokens.ink : Tokens.mutedInk
            font.family: Tokens.fontFamily
            font.pixelSize: Tokens.fontBody
            verticalAlignment: Text.AlignVCenter
            leftPadding: 10
        }
        background: Rectangle {
            radius: 7
            color: parent.highlighted ? Tokens.infoSurface : "transparent"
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
            color: Tokens.surface
            border.color: Tokens.border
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
