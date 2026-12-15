import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../theme" as Theme

Rectangle {
    id: root
    property string title: ""
    property string subtitle: ""
    property bool flat: false
    property string variant: "standard" // standard, secondary, stage
    property int contentSpacing: Theme.Palette.contentSpacing
    Accessible.role: Accessible.Grouping
    Accessible.name: title
    Accessible.ignored: title.length === 0
    default property alias content: contentColumn.data

    radius: flat ? 0
        : variant === "stage" ? Theme.Palette.stageRadius
        : variant === "secondary" ? Theme.Palette.subCardRadius
        : Theme.Palette.panelRadius
    color: flat ? "transparent"
        : variant === "secondary" ? Theme.Palette.surfaceSecondary
        : variant === "stage" ? Theme.Palette.pocketStageStart
        : Theme.Palette.surface
    gradient: !flat && variant === "stage" ? stageGradient : null
    border.color: flat ? "transparent"
        : variant === "stage" ? Theme.Palette.borderAccent
        : variant === "secondary" ? Theme.Palette.borderSubtle
        : Theme.Palette.borderSubtle
    border.width: flat ? 0 : 1
    implicitHeight: cardColumn.implicitHeight + (flat ? 0 : Theme.Palette.cardMargin * 2)

    Gradient {
        id: stageGradient
        GradientStop { position: 0.0; color: Theme.Palette.pocketStageStart }
        GradientStop { position: 1.0; color: Theme.Palette.pocketStageEnd }
    }

    ColumnLayout {
        id: cardColumn
        anchors.fill: parent
        anchors.margins: root.flat ? 0 : Theme.Palette.cardMargin
        spacing: root.flat ? Theme.Palette.gap2 : Theme.Palette.cardSpacing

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
