pragma Singleton
import QtQuick

QtObject {
    // Active appearance tokens only. SettingsPreferenceService owns the
    // optional V2-only preference file; this singleton never writes storage.
    property string themeMode: "light"
    property string densityMode: "standard"
    readonly property bool darkTheme: themeMode === "dark"
    readonly property bool compactDensity: densityMode === "compact"

    readonly property int pageMargin: compactDensity ? 14 : 22
    readonly property int sidebarMargin: compactDensity ? 12 : 17
    readonly property int sidebarGap: compactDensity ? 5 : 8
    readonly property int sidebarItemHeight: compactDensity ? 34 : 39
    readonly property int cardMargin: compactDensity ? 14 : 20
    readonly property int cardSpacing: compactDensity ? 9 : 13
    readonly property int contentSpacing: compactDensity ? 8 : 12
    readonly property int topBarHeight: compactDensity ? 60 : 72

    readonly property color window: darkTheme ? "#202631" : "#F6F8FB"
    readonly property color surface: darkTheme ? "#2A3341" : "#FFFFFF"
    readonly property color surfaceSoft: darkTheme ? "#313B4A" : "#F7F9FC"
    readonly property color surfaceHover: darkTheme ? "#394557" : "#F5F7FA"
    readonly property color surfaceAccent: darkTheme ? "#35436A" : "#EDF1FF"
    readonly property color surfaceAccentSoft: darkTheme ? "#303D62" : "#F0F3FF"
    readonly property color surfaceInfo: darkTheme ? "#2D3949" : "#F0F4FB"
    readonly property color surfaceWarning: darkTheme ? "#443A2A" : "#FFF5E5"
    readonly property color border: darkTheme ? "#485465" : "#E0E6EF"
    readonly property color borderSoft: darkTheme ? "#414C5D" : "#E1E7F0"
    readonly property color borderSubtle: darkTheme ? "#3B4656" : "#E7EBF1"
    readonly property color borderInfo: darkTheme ? "#4A5A70" : "#DDE5F0"
    readonly property color borderWarning: darkTheme ? "#82663C" : "#E8C98F"
    readonly property color borderAccent: darkTheme ? "#5B6FA9" : "#D6DFFF"
    readonly property color divider: darkTheme ? "#3E4857" : "#E8ECF2"
    readonly property color textPrimary: darkTheme ? "#F0F3F8" : "#253247"
    readonly property color textSecondary: darkTheme ? "#CCD5E1" : "#56657A"
    readonly property color textBody: darkTheme ? "#D4DCE7" : "#52627A"
    readonly property color textMuted: darkTheme ? "#ABB7C7" : "#728096"
    readonly property color textSubtle: darkTheme ? "#9BA8B8" : "#8793A4"
    readonly property color textFaint: darkTheme ? "#8391A3" : "#97A2B2"
    readonly property color textPlaceholder: darkTheme ? "#A0ADBD" : "#929EAE"
    readonly property color textIcon: darkTheme ? "#ABB7C7" : "#8996A8"
    readonly property color textLabel: darkTheme ? "#BECADA" : "#60718A"
    readonly property color accent: darkTheme ? "#637CD8" : "#4D68C8"
    readonly property color accentText: darkTheme ? "#B5C2FF" : "#3F59B4"
    readonly property color accentMuted: darkTheme ? "#A6B5F5" : "#536AAE"
    readonly property color focus: darkTheme ? "#A5B5FF" : "#7990E2"
    readonly property color warningText: darkTheme ? "#E8C982" : "#79531D"
    readonly property color warningMuted: darkTheme ? "#D9BB7E" : "#886126"
    readonly property color warningStatus: darkTheme ? "#E1BD75" : "#9B6818"
    readonly property color successText: darkTheme ? "#8ED0AA" : "#4A7B63"
    readonly property color infoText: darkTheme ? "#CAD7E9" : "#52647C"
    readonly property color cardInk: darkTheme ? "#E0E7F0" : "#34455F"
    readonly property color cardInkSoft: darkTheme ? "#DCE4EE" : "#34445C"
    readonly property color cardAccentInk: darkTheme ? "#C1CCFF" : "#344D99"
    readonly property color dataText: darkTheme ? "#D1D9E5" : "#586A82"
    readonly property color dataMuted: darkTheme ? "#BBC6D5" : "#64748A"
    readonly property color dataSoft: darkTheme ? "#B0BDCE" : "#66758B"
    readonly property color dataMid: darkTheme ? "#A8B6C8" : "#68788E"
    readonly property color dataFaint: darkTheme ? "#99A9BD" : "#738199"
    readonly property color dataSecondary: darkTheme ? "#AAB8CB" : "#76849A"
    readonly property color dataSubtle: darkTheme ? "#A4B1C2" : "#7C899B"
    readonly property color quickText: darkTheme ? "#ABB6C6" : "#8490A1"
    readonly property color metricMuted: darkTheme ? "#AEB9C8" : "#8A96A7"
}
