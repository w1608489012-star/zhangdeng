import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../qml/theme" as Theme
import "../qml/components"
import "../qml/pages"

ApplicationWindow {
    id: testWindow
    objectName: "settingsTestWindow"
    visible: true
    width: 900
    height: 650
    color: Theme.Palette.window
    palette.window: Theme.Palette.window
    palette.base: Theme.Palette.surface
    palette.text: Theme.Palette.textPrimary
    palette.button: Theme.Palette.surface
    palette.buttonText: Theme.Palette.textPrimary
    palette.highlight: Theme.Palette.surfaceAccent
    palette.highlightedText: Theme.Palette.accentText

    RowLayout {
        anchors.fill: parent
        spacing: 0
        Sidebar {
            objectName: "settingsTestSidebar"
            Layout.preferredWidth: 210
            Layout.fillHeight: true
            currentPage: "settings"
            modeLabel: shell.modeLabel
            modeNotice: shell.sidebarModeNotice
        }
        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 0
            TopBar {
                Layout.fillWidth: true
                Layout.preferredHeight: Theme.Palette.topBarHeight
            }
            SettingsPage {
                objectName: "settingsPage"
                Layout.fillWidth: true
                Layout.fillHeight: true
            }
        }
    }
}
