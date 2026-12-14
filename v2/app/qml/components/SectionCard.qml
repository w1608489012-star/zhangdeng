import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../theme" as Theme

Rectangle {
    id: root
    property string title: ""
    property string subtitle: ""
    property bool flat: false
    property int contentSpacing: 12
    default property alias content: contentColumn.data
    radius: flat ? 0 : Theme.Palette.panelRadius
    color: flat ? "transparent" : Theme.Palette.surface
    border.color: Theme.Palette.borderSubtle
    border.width: flat ? 0 : 1
    implicitHeight: cardColumn.implicitHeight + (flat ? 0 : Theme.Palette.cardMargin * 2)

    ColumnLayout {
        id: cardColumn
        anchors.fill: parent
        anchors.margins: root.flat ? 0 : Theme.Palette.cardMargin
        spacing: root.flat ? 8 : Theme.Palette.cardSpacing

        Label {
            text: root.title
            visible: root.title.length > 0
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
            spacing: root.contentSpacing
        }
    }
}
