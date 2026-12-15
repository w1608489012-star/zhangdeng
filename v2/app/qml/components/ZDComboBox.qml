pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import "../theme" as Theme

ComboBox {
    id: control
    property string emptyStateText: ""
    property string accessibleLabel: ""
    implicitHeight: Theme.Palette.controlHeight
    leftPadding: 13
    rightPadding: 36
    font.family: Theme.Palette.fontFamily
    font.pixelSize: Theme.Palette.fontBody
    Accessible.name: control.accessibleLabel
    Accessible.description: "使用方向键选择，Enter 确认，Esc 关闭列表"

    contentItem: Text {
        text: control.displayText.length > 0 ? control.displayText : control.emptyStateText
        color: control.displayText.length > 0
            ? (control.enabled ? Theme.Palette.textPrimary : Theme.Palette.textSubtle)
            : (control.enabled ? Theme.Palette.textMuted : Theme.Palette.textSubtle)
        font: control.font
        verticalAlignment: Text.AlignVCenter
        elide: Text.ElideRight
    }
    indicator: ZDIcon {
        name: "chevron-down"
        ink: !control.enabled ? Theme.Palette.textSubtle
            : control.visualFocus ? Theme.Palette.primary : Theme.Palette.textIcon
        width: 16
        height: 16
        anchors.right: parent.right
        anchors.rightMargin: 12
        anchors.verticalCenter: parent.verticalCenter
    }
    background: Rectangle {
        radius: Theme.Palette.controlRadius
        color: !control.enabled ? Theme.Palette.surfaceRaised
            : control.hovered ? Theme.Palette.surfaceHover : Theme.Palette.surface
        border.width: control.visualFocus ? 2 : 1
        border.color: control.visualFocus ? Theme.Palette.focus
            : !control.enabled ? Theme.Palette.borderSubtle
            : control.hovered ? Theme.Palette.borderAccent : Theme.Palette.border
    }
    delegate: ItemDelegate {
        id: comboDelegate
        required property int index
        width: control.width - 8
        height: Theme.Palette.controlHeight
        highlighted: control.highlightedIndex === index
        contentItem: Text {
            text: control.textAt(comboDelegate.index)
            color: comboDelegate.highlighted ? Theme.Palette.textPrimary : Theme.Palette.textSecondary
            font.family: Theme.Palette.fontFamily
            font.pixelSize: Theme.Palette.fontBody
            verticalAlignment: Text.AlignVCenter
            leftPadding: 10
        }
        background: Rectangle {
            radius: 7
            color: comboDelegate.highlighted ? Theme.Palette.surfaceAccentSoft : "transparent"
        }
    }
    popup: Popup {
        y: control.height + 5
        width: control.width
        implicitHeight: Math.min(contentItem.implicitHeight + topPadding + bottomPadding, 300)
        padding: 4
        closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
        background: Rectangle {
            radius: Theme.Palette.subCardRadius
            color: Theme.Palette.surfaceElevated
            border.color: Theme.Palette.borderElevated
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
