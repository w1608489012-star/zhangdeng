import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../theme" as Theme

RowLayout {
    id: root
    property var model: []
    property string currentId: ""
    property string objectPrefix: "tab_"
    signal selected(string id)
    spacing: 4
    Accessible.role: Accessible.PageTabList

    Repeater {
        model: root.model
        delegate: ZDButton {
            required property var modelData
            objectName: root.objectPrefix + modelData.id
            text: modelData.label
            highlighted: root.currentId === modelData.id
            Layout.fillWidth: true
            Layout.minimumWidth: 0
            Layout.preferredHeight: Theme.Metrics.buttonHeight(Theme.Palette.compactDensity)
            Accessible.role: Accessible.PageTab
            Accessible.name: modelData.label
            Accessible.checked: root.currentId === modelData.id
            onClicked: root.selected(modelData.id)
        }
    }
}
