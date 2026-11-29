pragma Singleton
import QtQuick

QtObject {
    property string theme: "sky"
    property string density: "standard"
    property bool reducedMotion: false
    readonly property bool night: theme === "night"
    readonly property bool compact: density === "compact"

    readonly property color canvas: night ? "#101E30" : "#E9F4FB"
    readonly property color railSurface: night ? "#14263A" : "#F4F9FD"
    readonly property color surface: night ? "#192A3A" : "#FFFFFF"
    readonly property color surfaceRaised: night ? "#203548" : "#F7FBFE"
    readonly property color ink: night ? "#EAF4FC" : "#17314A"
    readonly property color mutedInk: night ? "#B8C8D6" : "#3C5365"
    readonly property color subtleInk: night ? "#B8C8D6" : "#3C5365"
    readonly property color primary: night ? "#83CCFF" : "#076BA8"
    // Avoid QML's on<Property> signal-handler naming convention for value properties.
    readonly property color primaryText: night ? "#10283A" : "#FFFFFF"
    readonly property color dangerText: night ? "#3D101A" : "#FFFFFF"
    readonly property color brandRed: night ? "#FF7689" : "#DF4358"
    readonly property color brandGold: night ? "#F5CD76" : "#F5C752"
    readonly property color border: night ? "#344B60" : "#D5E3EC"
    readonly property color focus: night ? "#9BD8FF" : "#075F98"
    readonly property color success: night ? "#8DE0B8" : "#246947"
    readonly property color successSurface: night ? "#173B32" : "#E4F4EA"
    readonly property color warning: night ? "#FFD47B" : "#875700"
    readonly property color warningSurface: night ? "#4B3A20" : "#FFF2D4"
    readonly property color danger: night ? "#FF94A0" : "#A9364A"
    readonly property color dangerSurface: night ? "#462530" : "#FCE9EC"
    readonly property color info: night ? "#8FD7FF" : "#145F88"
    readonly property color infoSurface: night ? "#17344A" : "#E5F4FB"

    readonly property int gap1: 4
    readonly property int gap2: 8
    readonly property int gap3: 12
    readonly property int gap4: 16
    readonly property int gap6: 24
    readonly property int gap8: 32
    readonly property int pagePadding: compact ? 20 : 32
    readonly property int rowGap: compact ? 8 : 12
    readonly property int controlHeight: compact ? 32 : 40
    readonly property int navHeight: compact ? 34 : 40
    readonly property int panelRadius: 16
    readonly property int controlRadius: 8
    readonly property int rowRadius: 10
    readonly property int fontTitle: 26
    readonly property int fontPage: 22
    readonly property int fontSection: 16
    readonly property int fontBody: 15
    readonly property int fontSecondary: 13
    readonly property int fontMetadata: 12
    readonly property int motionFast: reducedMotion ? 0 : 120
    readonly property int motionPanel: reducedMotion ? 0 : 160
    // Qt resolves the remaining families through the platform font fallback chain.
    readonly property string fontFamily: "Microsoft YaHei UI"
}
