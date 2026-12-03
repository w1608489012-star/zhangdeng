pragma Singleton
import QtQuick

// V0.16 shared geometry and typography. Responsive page insets are selected
// from the logical viewport; they are not physical-pixel/DPI measurements.
QtObject {
    readonly property int space1: 4
    readonly property int space2: 8
    readonly property int space3: 12
    readonly property int space4: 16
    readonly property int space6: 24
    readonly property int space8: 32

    readonly property int bodyText: 14
    readonly property int secondaryText: 12
    readonly property int metadataText: 12
    readonly property int pageTitle: 26
    readonly property int sectionTitle: 16
    readonly property int standardButtonHeight: 40
    readonly property int compactButtonHeight: 32
    readonly property int standardFieldHeight: 36
    readonly property int compactFieldHeight: 32
    readonly property int dialogInset: 24
    readonly property int dialogRadius: 16
    readonly property int cardRadius: 14
    readonly property int controlRadius: 8
    readonly property int sidebarRailWidth: 64
    readonly property int sidebarRegularWidth: 220
    readonly property int sidebarWideWidth: 240

    function pageInset(logicalWidth) {
        if (logicalWidth < 1000) return 16
        if (logicalWidth < 1600) return 24
        return 32
    }

    function detailBreakpoint(logicalWidth) {
        return logicalWidth < 1000 ? 1 : 2
    }

    function fieldHeight(compact) {
        return compact ? compactFieldHeight : standardFieldHeight
    }

    function buttonHeight(compact) {
        return compact ? compactButtonHeight : standardButtonHeight
    }
}
