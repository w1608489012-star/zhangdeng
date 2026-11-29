import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../theme" as Theme

Rectangle {
    id: root
    property string title: ""
    property string subtitle: ""
    default property alias content: contentColumn.data
    radius: Theme.Palette.panelRadius
    color: Theme.Palette.surface
    border.color: Theme.Palette.borderSubtle
    border.width: 1
    implicitHeight: cardColumn.implicitHeight + Theme.Palette.cardMargin * 2

    ColumnLayout {
        id: cardColumn
        anchors.fill: parent
        anchors.margins: Theme.Palette.cardMargin
        spacing: Theme.Palette.cardSpacing

        Label {
            text: root.title
            color: Theme.Palette.textPrimary
            font.family: Theme.Palette.fontFamily
            font.pixelSize: Theme.Palette.fontSection
            font.weight: Font.DemiBold
            Layout.fillWidth: true
            wrapMode: Text.Wrap
        }
        Label {
            visible: root.subtitle.length > 0
            text: root.subtitle
            color: Theme.Palette.textMuted
            font.family: Theme.Palette.fontFamily
            font.pixelSize: Theme.Palette.fontSecondary
            Layout.fillWidth: true
            wrapMode: Text.Wrap
        }
        ColumnLayout {
            id: contentColumn
            Layout.fillWidth: true
            spacing: 12
        }
    }
}
