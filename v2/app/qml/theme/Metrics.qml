pragma Singleton
import QtQuick
import "." as Design

// Shared V1.0 geometry in logical pixels. Responsive insets are selected from
// the window's logical width, independently of physical DPI.
QtObject {
    readonly property int space1: 4
    readonly property int space2: 8
    readonly property int space3: 12
    readonly property int space4: 16
    readonly property int space6: 24
    readonly property int space8: 32

    readonly property real bodyText: 13.5
    readonly property real secondaryText: 12.5
    readonly property int metadataText: 12
    readonly property real pageTitle: 20
    readonly property int sectionTitle: 15
    readonly property int standardButtonHeight: 36
    readonly property int compactButtonHeight: 32
    readonly property int standardFieldHeight: 36
    readonly property int compactFieldHeight: 32
    readonly property int dialogInset: 24
    readonly property int dialogRadius: 16
    readonly property int cardRadius: 14
    readonly property int stageRadius: 18
    readonly property int subCardRadius: 12
    readonly property int controlRadius: 8
    readonly property int sidebarRailWidth: 64
    readonly property int sidebarRegularWidth: 216
    readonly property int sidebarWideWidth: 216
    readonly property int sidebarCompactWidth: 204

    function sidebarWidth(logicalWidth, compactDensity) {
        if (logicalWidth < 1000) return sidebarRailWidth
        return compactDensity ? sidebarCompactWidth : sidebarRegularWidth
    }

    function pageInset(logicalWidth) {
        const compact = Design.Palette.compactDensity
        if (logicalWidth < 1000) return compact ? 14 : 16
        if (logicalWidth < 1600) return compact ? 18 : 24
        return compact ? 24 : 32
    }

    function detailBreakpoint(logicalWidth) {
        return logicalWidth < 960 ? 1 : 2
    }

    function settingsBreakpoint(logicalWidth) {
        return logicalWidth < 780 ? 1 : 2
    }

    function fieldHeight(compact) {
        return compact ? compactFieldHeight : standardFieldHeight
    }

    function buttonHeight(compact) {
        return compact ? compactButtonHeight : standardButtonHeight
    }
}
