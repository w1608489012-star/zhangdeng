import QtQuick
import QtQuick.Controls
import "../theme" as Theme

Item {
    id: root
    property var model: []
    property var measuredTabWidths: ({})
    property string currentId: ""
    property string objectPrefix: "tab_"
    readonly property int totalTabWidth: {
        var total = Math.max(0, model.length - 1) * 4
        for (var i = 0; i < model.length; ++i)
            total += measuredTabWidths[String(model[i].id)] !== undefined
                ? measuredTabWidths[String(model[i].id)]
                : Math.max(72, String(model[i].label || "").length * Theme.Metrics.secondaryText + 40)
        return total
    }
    // Reserve overflow only when all measured tabs truly exceed the row.
    // The overflow button is an alternative representation, not a permanent
    // 48px deduction from the available tab width.
    readonly property bool overflowed: width > 0 && totalTabWidth > width
    signal selected(string id)

    function updateMeasuredWidth(id, textWidth) {
        var next = Object.assign({}, root.measuredTabWidths)
        var width = Math.ceil(Math.max(72, textWidth + 40))
        if (next[String(id)] === width)
            return
        next[String(id)] = width
        root.measuredTabWidths = next
    }
    implicitWidth: totalTabWidth
    implicitHeight: Theme.Palette.compactDensity ? 30 : 32
    Accessible.role: Accessible.PageTabList

    Row {
        id: tabRow
        anchors.left: parent.left
        anchors.top: parent.top
        spacing: 4

        Repeater {
            model: root.model
            delegate: ZDButton {
                id: tabButton
                required property var modelData
                objectName: root.objectPrefix + modelData.id
                visible: !root.overflowed
                width: Math.max(72, tabTextMetrics.width + 40)
                height: Theme.Palette.compactDensity ? 30 : 32
                text: modelData.label
                tone: "quiet"
                leftPadding: 12
                rightPadding: 12
                TextMetrics {
                    id: tabTextMetrics
                    font.family: Theme.Palette.fontFamily
                    font.pixelSize: Theme.Metrics.secondaryText
                    text: tabButton.text
                    Component.onCompleted: root.updateMeasuredWidth(modelData.id, width)
                    onWidthChanged: root.updateMeasuredWidth(modelData.id, width)
                }
                contentItem: Label {
                    text: tabButton.text
                    color: root.currentId === modelData.id
                        ? Theme.Palette.textPrimary : Theme.Palette.textSecondary
                    font.family: Theme.Palette.fontFamily
                    font.pixelSize: Theme.Metrics.secondaryText
                    font.weight: root.currentId === modelData.id ? Font.DemiBold : Font.Medium
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                    elide: Text.ElideRight
                }
                background: Rectangle {
                    radius: 7
                    color: root.currentId === modelData.id ? Theme.Palette.surface
                        : (tabButton.hovered ? Theme.Palette.surfaceHover : "transparent")
                    border.color: root.currentId === modelData.id
                        ? Theme.Palette.borderAccent : "transparent"
                    border.width: root.currentId === modelData.id || tabButton.visualFocus ? 1 : 0
                }
                Accessible.role: Accessible.PageTab
                Accessible.name: modelData.label
                Accessible.checked: root.currentId === modelData.id
                onClicked: root.selected(modelData.id)
            }
        }

        ZDButton {
            id: overflowButton
            objectName: root.objectPrefix + "overflow"
            visible: root.overflowed
            width: Math.max(72, implicitWidth)
            height: Theme.Palette.compactDensity ? 30 : 32
            text: "切换页签  ▾"
            accessibleLabel: "切换页签；当前为" + root.currentLabel()
            ToolTip.text: root.currentLabel() + "；打开后可选择全部页签"
            ToolTip.visible: hovered || activeFocus
            tone: "secondary"
            onClicked: overflowMenu.open()
            Menu {
                id: overflowMenu
                Repeater {
                    model: root.model
                    delegate: MenuItem {
                        id: overflowItem
                        required property var modelData
                        objectName: root.objectPrefix + "overflow_" + modelData.id
                        text: modelData.label
                        Accessible.name: modelData.label
                        checkable: true
                        checked: root.currentId === modelData.id
                        onTriggered: {
                            overflowItem.checked = Qt.binding(function() { return root.currentId === modelData.id })
                            root.selected(modelData.id)
                        }
                    }
                }
            }
        }
    }

    function currentLabel() {
        for (var i = 0; i < model.length; ++i)
            if (model[i].id === currentId) return String(model[i].label || "选项")
        return "选择"
    }

    function currentCompactLabel() {
        for (var i = 0; i < model.length; ++i)
            if (model[i].id === currentId)
                return String(model[i].compactLabel || model[i].label || "选项")
        return "选择"
    }
}
