pragma Singleton
import QtQuick

// ZhangDeng Four-Dimensional Design System V1.0.
// Legacy semantic aliases remain available to every existing page.
QtObject {
    property string themeMode: "light"
    property string densityMode: "standard"
    readonly property bool darkTheme: themeMode === "dark"
    readonly property bool compactDensity: densityMode === "compact"
    readonly property bool night: darkTheme
    readonly property bool compact: compactDensity
    readonly property bool reducedMotion: false

    // L0-L3 surfaces and the Four-Dimensional Pocket stage.
    readonly property color canvas: darkTheme ? "#0C1726" : "#EAF3FA"
    readonly property color railSurface: darkTheme ? "#101E30" : "#F5FAFE"
    readonly property color window: canvas
    readonly property color surface: darkTheme ? "#152538" : "#FFFFFF"
    readonly property color surfaceSecondary: darkTheme ? "#112032" : "#F6FBFE"
    readonly property color surfaceRaised: darkTheme ? "#1B2E44" : "#F3F9FD"
    readonly property color surfaceSoft: surfaceRaised
    readonly property color surfaceElevated: darkTheme ? "#1C324A" : "#FFFFFF"
    readonly property color surfaceHover: darkTheme ? "#213852" : "#EBF5FC"
    readonly property color pocketStageStart: darkTheme ? "#1B334D" : "#FFFFFF"
    readonly property color pocketStageEnd: darkTheme ? "#122336" : "#EBF6FD"
    readonly property color pocketGlow: darkTheme ? "#244D72" : "#D2ECFB"
    readonly property color pocketOrbit: darkTheme ? "#3375A0" : "#7BAEC9"
    readonly property color pocketConnector: darkTheme ? "#4B8DB6" : "#6A9EB9"
    readonly property color surfaceAccent: darkTheme ? "#21405C" : "#D7EDF9"
    readonly property color surfaceAccentSoft: darkTheme ? "#19334B" : "#E4F3FB"
    readonly property color surfaceInfo: darkTheme ? "#16334A" : "#E5F4FB"
    readonly property color surfaceWarning: darkTheme ? "#45341B" : "#FFF3D6"
    readonly property color surfaceSuccess: darkTheme ? "#163A31" : "#E4F4EA"
    readonly property color surfaceDanger: darkTheme ? "#45232E" : "#FCE9EC"

    // Text roles.
    readonly property color ink: darkTheme ? "#ECF5FD" : "#152D44"
    readonly property color textPrimary: ink
    readonly property color mutedInk: darkTheme ? "#BBD0E0" : "#364E62"
    readonly property color textSecondary: mutedInk
    readonly property color textBody: mutedInk
    readonly property color textMuted: darkTheme ? "#A5BACB" : "#4B6376"
    readonly property color subtleInk: textMuted
    readonly property color textSubtle: darkTheme ? "#9AB0C2" : "#556E80"
    readonly property color textFaint: textSubtle
    readonly property color textPlaceholder: darkTheme ? "#94ABC0" : "#5A7284"
    readonly property color textIcon: darkTheme ? "#AEC4D6" : "#425D73"
    readonly property color textLabel: textSecondary

    // Brand, action and semantic status colors.
    readonly property color primary: darkTheme ? "#7DC9FF" : "#076BA8"
    readonly property color primaryHover: darkTheme ? "#97D6FF" : "#0A7BC0"
    readonly property color primaryPressed: darkTheme ? "#5EB9FA" : "#055A8E"
    readonly property color accent: primary
    readonly property color accentText: primary
    readonly property color accentMuted: primary
    readonly property color primaryText: darkTheme ? "#0B2234" : "#FFFFFF"
    readonly property color dangerText: darkTheme ? "#3D101A" : "#FFFFFF"
    readonly property color brandRed: darkTheme ? "#FF7689" : "#DF4358"
    readonly property color brandGold: darkTheme ? "#F5CD76" : "#F5C752"
    readonly property color focus: darkTheme ? "#A3DCFF" : "#075F98"
    readonly property color success: darkTheme ? "#86DEB4" : "#1F6B46"
    readonly property color successText: success
    readonly property color successSurface: surfaceSuccess
    readonly property color warning: darkTheme ? "#FFD57E" : "#785100"
    readonly property color warningText: warning
    readonly property color warningMuted: warning
    readonly property color warningStatus: warning
    readonly property color warningSurface: surfaceWarning
    readonly property color danger: darkTheme ? "#FF95A2" : "#A9364A"
    readonly property color dangerSurface: surfaceDanger
    readonly property color info: darkTheme ? "#8FD7FF" : "#0E6290"
    readonly property color infoText: info
    readonly property color infoSurface: surfaceInfo
    readonly property color neutralDot: darkTheme ? "#8DA4B8" : "#5B7385"

    // Borders and dividers.
    readonly property color border: darkTheme ? "#2C435B" : "#CFE0EC"
    readonly property color borderSoft: border
    readonly property color borderSubtle: darkTheme ? "#22364B" : "#DCE9F2"
    readonly property color borderRail: darkTheme ? "#1E3145" : "#D3E3EF"
    readonly property color borderElevated: darkTheme ? "#32506E" : "#C3DBEA"
    readonly property color borderInfo: borderSubtle
    readonly property color borderWarning: darkTheme ? "#7C6236" : "#E6C789"
    readonly property color borderAccent: darkTheme ? "#3A668A" : "#9BCBE3"
    readonly property color divider: borderSubtle

    // Compatibility aliases consumed by existing pages.
    readonly property color cardInk: darkTheme ? "#DCEAF4" : "#344D5D"
    readonly property color cardInkSoft: cardInk
    readonly property color cardAccentInk: darkTheme ? "#B5DFFF" : "#145F88"
    readonly property color dataText: mutedInk
    readonly property color dataMuted: textMuted
    readonly property color dataSoft: textMuted
    readonly property color dataMid: textMuted
    readonly property color dataFaint: textSubtle
    readonly property color dataSecondary: textMuted
    readonly property color dataSubtle: textMuted
    readonly property color quickText: textMuted
    readonly property color metricMuted: textMuted

    readonly property int gap1: 4
    readonly property int gap2: 8
    readonly property int gap3: 12
    readonly property int gap4: 16
    readonly property int gap6: 24
    readonly property int gap8: 32
    readonly property int pageMargin: compactDensity ? 18 : 24
    readonly property int sidebarMargin: compactDensity ? 12 : 16
    readonly property int sidebarGap: compactDensity ? 5 : 8
    readonly property int sidebarItemHeight: compactDensity ? 32 : 36
    readonly property int cardMargin: compactDensity ? 14 : 18
    readonly property int railCardPadding: compactDensity ? 12 : 16
    readonly property int cardSpacing: compactDensity ? 10 : 14
    readonly property int contentSpacing: compactDensity ? 10 : 14
    readonly property int topBarHeight: compactDensity ? 48 : 54
    readonly property int controlHeight: compactDensity ? 32 : 36
    readonly property int navHeight: compactDensity ? 32 : 36
    readonly property int panelRadius: 14
    readonly property int stageRadius: 18
    readonly property int subCardRadius: 12
    readonly property int pillRadius: 999
    readonly property int keyboardRadius: 5
    readonly property int dialogRadius: 16
    readonly property int controlRadius: 8
    readonly property int rowRadius: 12
    readonly property real fontTitle: 20
    readonly property real fontPage: 20
    readonly property real fontSection: 15
    readonly property real fontBody: 13.5
    readonly property real fontSecondary: 12.5
    readonly property int fontMetadata: 12
    readonly property int motionFast: reducedMotion ? 0 : 120
    readonly property int motionPanel: reducedMotion ? 0 : 160
    readonly property string fontFamily: "Microsoft YaHei UI"
}
