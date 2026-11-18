import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../theme" as Theme

Rectangle {
    id: root
    property string title: ""
    property string subtitle: ""
    default property alias content: contentColumn.data
    radius: 14
    color: Theme.Palette.surface
    border.color: Theme.Palette.border
    border.width: 1
    implicitHeight: cardColumn.implicitHeight + 40

    ColumnLayout {
        id: cardColumn
        anchors.fill: parent
        anchors.margins: Theme.Palette.cardMargin
        spacing: Theme.Palette.cardSpacing

        Label {
            text: root.title
            color: Theme.Palette.textPrimary
            font.pixelSize: 16
            font.weight: Font.DemiBold
            Layout.fillWidth: true
            wrapMode: Text.Wrap
        }
        Label {
            visible: root.subtitle.length > 0
            text: root.subtitle
            color: Theme.Palette.textMuted
            font.pixelSize: 12
            Layout.fillWidth: true
            wrapMode: Text.Wrap
        }
        ColumnLayout {
            id: contentColumn
            Layout.fillWidth: true
            spacing: Theme.Palette.contentSpacing
        }
    }
}
