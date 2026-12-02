pragma Singleton
import QtQuick

// The running application has one appearance source. SettingsPreferenceService
// persists the user's choice; this singleton only exposes the current values.
QtObject {
    property string themeMode: "light" // light / dark; maps to V0.15 sky / night
    property string densityMode: "standard"
    readonly property bool darkTheme: themeMode === "dark"
    readonly property bool compactDensity: densityMode === "compact"
    readonly property bool night: darkTheme
    readonly property bool compact: compactDensity
    readonly property bool reducedMotion: false

    // ZhangDeng Design System V0.15: soft surfaces, deep readable ink, and
    // brand colors reserved for action and small identity accents.
    readonly property color canvas: darkTheme ? "#101E30" : "#E9F4FB"
    readonly property color railSurface: darkTheme ? "#14263A" : "#F4F9FD"
    readonly property color window: canvas
    readonly property color surface: darkTheme ? "#192A3A" : "#FFFFFF"
    readonly property color surfaceRaised: darkTheme ? "#203548" : "#F7FBFE"
    readonly property color surfaceSoft: surfaceRaised
    readonly property color surfaceHover: darkTheme ? "#254057" : "#EEF6FA"
    readonly property color surfaceAccent: darkTheme ? "#23415A" : "#DCEFF8"
    readonly property color surfaceAccentSoft: darkTheme ? "#20394C" : "#EAF5FA"
    readonly property color surfaceInfo: darkTheme ? "#17344A" : "#E5F4FB"
    readonly property color surfaceWarning: darkTheme ? "#4B3A20" : "#FFF2D4"
    readonly property color surfaceSuccess: darkTheme ? "#173B32" : "#E4F4EA"
    readonly property color surfaceDanger: darkTheme ? "#462530" : "#FCE9EC"

    readonly property color ink: darkTheme ? "#EAF4FC" : "#17314A"
    readonly property color textPrimary: ink
    readonly property color mutedInk: darkTheme ? "#B8C8D6" : "#3C5365"
    readonly property color textSecondary: mutedInk
    readonly property color textBody: mutedInk
    readonly property color textMuted: darkTheme ? "#AFC2D1" : "#496273"
    readonly property color subtleInk: textMuted
    readonly property color textSubtle: darkTheme ? "#A9BDCD" : "#536A7A"
    readonly property color textFaint: darkTheme ? "#A4B9CA" : "#536A7A"
    readonly property color textPlaceholder: darkTheme ? "#A9BDCD" : "#566E7D"
    readonly property color textIcon: darkTheme ? "#B8C8D6" : "#476275"
    readonly property color textLabel: darkTheme ? "#C3D2DE" : "#415E72"

    readonly property color primary: darkTheme ? "#83CCFF" : "#076BA8"
    readonly property color accent: primary
    readonly property color accentText: primary
    readonly property color accentMuted: darkTheme ? "#9BD8FF" : "#076BA8"
    readonly property color primaryText: darkTheme ? "#10283A" : "#FFFFFF"
    readonly property color dangerText: darkTheme ? "#3D101A" : "#FFFFFF"
    readonly property color brandRed: darkTheme ? "#FF7689" : "#DF4358"
    readonly property color brandGold: darkTheme ? "#F5CD76" : "#F5C752"
    readonly property color focus: darkTheme ? "#9BD8FF" : "#075F98"

    readonly property color border: darkTheme ? "#344B60" : "#D5E3EC"
    readonly property color borderSoft: darkTheme ? "#30465B" : "#D5E3EC"
    readonly property color borderSubtle: darkTheme ? "#2C4154" : "#DCE8EF"
    readonly property color borderInfo: darkTheme ? "#34536A" : "#C8E0EC"
    readonly property color borderWarning: darkTheme ? "#80663A" : "#E8C98F"
    readonly property color borderAccent: darkTheme ? "#3A627A" : "#A6CFDF"
    // Stronger control boundary (target >= 3:1 against adjacent surfaces).
    readonly property color controlBorder: darkTheme ? "#718DA3" : "#7B95A8"
    readonly property color divider: darkTheme ? "#2E465B" : "#DCE8EF"

    readonly property color success: darkTheme ? "#8DE0B8" : "#246947"
    readonly property color successText: success
    readonly property color successSurface: darkTheme ? "#173B32" : "#E4F4EA"
    readonly property color warning: darkTheme ? "#FFD47B" : "#745000"
    readonly property color warningText: warning
    readonly property color warningMuted: darkTheme ? "#FFD47B" : "#745000"
    readonly property color warningStatus: darkTheme ? "#FFD47B" : "#745000"
    readonly property color warningSurface: surfaceWarning
    readonly property color danger: darkTheme ? "#FF94A0" : "#A9364A"
    readonly property color dangerSurface: surfaceDanger
    readonly property color info: darkTheme ? "#8FD7FF" : "#145F88"
    readonly property color infoText: info
    readonly property color infoSurface: surfaceInfo

    // Legacy semantic aliases are kept so existing business pages can migrate
    // without changing their behavior or losing status distinctions.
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
    readonly property int pageMargin: compactDensity ? 20 : 32
    readonly property int sidebarMargin: compactDensity ? 12 : 16
    readonly property int sidebarGap: compactDensity ? 5 : 8
    readonly property int sidebarItemHeight: compactDensity ? 34 : 40
    readonly property int cardMargin: compactDensity ? 14 : 20
    readonly property int cardSpacing: compactDensity ? 8 : 12
    readonly property int contentSpacing: compactDensity ? 8 : 12
    readonly property int topBarHeight: compactDensity ? 60 : 72
    readonly property int controlHeight: compactDensity ? 32 : 40
    readonly property int navHeight: compactDensity ? 34 : 40
    readonly property int panelRadius: 16
    readonly property int dialogRadius: 20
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
    readonly property string fontFamily: "Microsoft YaHei UI"
}
