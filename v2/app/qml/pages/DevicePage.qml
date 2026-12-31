import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../theme" as Theme
import "../components"

Item {
    Accessible.role: Accessible.Grouping
    Accessible.name: "设备"
    id: root
    objectName: "devicePage"
    property bool historySectionActive: sections.currentIndex > 0 && sections.currentIndex < 3
    property bool selfCheckActive: sections.currentIndex === 3

    function selectSection(value) {
        const indexes = { "monitor": 0, "trends": 1, "health": 2, "self-check": 3 }
        if (!Object.prototype.hasOwnProperty.call(indexes, value))
            return false
        sections.currentIndex = indexes[value]
        return true
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 0

        TabBar {
            id: sections
            objectName: "deviceSectionTabs"
            Layout.fillWidth: true
            Layout.leftMargin: 20
            Layout.rightMargin: 20
            Layout.topMargin: 6
            currentIndex: 0
            implicitHeight: 48

            ZDTabButton {
                id: deviceMonitorTab
                objectName: "deviceMonitorTab"
                text: "实时监测与档案"
                Layout.fillWidth: true
                implicitHeight: 48
                font.pixelSize: Theme.Metrics.secondaryText
                contentItem: Text {
                    text: deviceMonitorTab.text
                    font.family: Theme.Palette.fontFamily
                    font.pixelSize: deviceMonitorTab.font.pixelSize
                    color: deviceMonitorTab.checked ? Theme.Palette.textPrimary : Theme.Palette.textSecondary
                    font.weight: deviceMonitorTab.checked ? Font.DemiBold : Font.Medium
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                    wrapMode: Text.Wrap
                    maximumLineCount: 2
                }
                background: Rectangle {
                    radius: 8
                    color: deviceMonitorTab.checked ? Theme.Palette.surfaceAccentSoft
                        : (deviceMonitorTab.hovered ? Theme.Palette.surfaceHover : "transparent")
                    border.width: deviceMonitorTab.visualFocus || deviceMonitorTab.checked ? 2 : 0
                    border.color: deviceMonitorTab.visualFocus ? Theme.Palette.focus
                        : (deviceMonitorTab.checked ? Theme.Palette.primary : "transparent")
                }
            }
            ZDTabButton {
                id: deviceTrendsTab
                objectName: "deviceTrendsTab"
                text: "历史趋势"
                Layout.fillWidth: true
                implicitHeight: 48
                font.pixelSize: Theme.Metrics.secondaryText
                contentItem: Text {
                    text: deviceTrendsTab.text
                    font.family: Theme.Palette.fontFamily
                    font.pixelSize: deviceTrendsTab.font.pixelSize
                    color: deviceTrendsTab.checked ? Theme.Palette.textPrimary : Theme.Palette.textSecondary
                    font.weight: deviceTrendsTab.checked ? Font.DemiBold : Font.Medium
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                    wrapMode: Text.Wrap
                    maximumLineCount: 2
                }
                background: Rectangle {
                    radius: 8
                    color: deviceTrendsTab.checked ? Theme.Palette.surfaceAccentSoft
                        : (deviceTrendsTab.hovered ? Theme.Palette.surfaceHover : "transparent")
                    border.width: deviceTrendsTab.visualFocus || deviceTrendsTab.checked ? 2 : 0
                    border.color: deviceTrendsTab.visualFocus ? Theme.Palette.focus
                        : (deviceTrendsTab.checked ? Theme.Palette.primary : "transparent")
                }
            }
            ZDTabButton {
                id: deviceHealthTab
                objectName: "deviceHealthTab"
                text: "故障与健康记录"
                Layout.fillWidth: true
                implicitHeight: 48
                font.pixelSize: Theme.Metrics.secondaryText
                contentItem: Text {
                    text: deviceHealthTab.text
                    font.family: Theme.Palette.fontFamily
                    font.pixelSize: deviceHealthTab.font.pixelSize
                    color: deviceHealthTab.checked ? Theme.Palette.textPrimary : Theme.Palette.textSecondary
                    font.weight: deviceHealthTab.checked ? Font.DemiBold : Font.Medium
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                    wrapMode: Text.Wrap
                    maximumLineCount: 2
                }
                background: Rectangle {
                    radius: 8
                    color: deviceHealthTab.checked ? Theme.Palette.surfaceAccentSoft
                        : (deviceHealthTab.hovered ? Theme.Palette.surfaceHover : "transparent")
                    border.width: deviceHealthTab.visualFocus || deviceHealthTab.checked ? 2 : 0
                    border.color: deviceHealthTab.visualFocus ? Theme.Palette.focus
                        : (deviceHealthTab.checked ? Theme.Palette.primary : "transparent")
                }
            }
            ZDTabButton {
                id: deviceSelfCheckTab
                objectName: "deviceSelfCheckTab"
                text: "本地自检与报告"
                Layout.fillWidth: true
                implicitHeight: 48
                font.pixelSize: Theme.Metrics.secondaryText
                contentItem: Text {
                    text: deviceSelfCheckTab.text
                    font.family: Theme.Palette.fontFamily
                    font.pixelSize: deviceSelfCheckTab.font.pixelSize
                    color: deviceSelfCheckTab.checked ? Theme.Palette.textPrimary : Theme.Palette.textSecondary
                    font.weight: deviceSelfCheckTab.checked ? Font.DemiBold : Font.Medium
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                    wrapMode: Text.Wrap
                    maximumLineCount: 2
                }
                background: Rectangle {
                    radius: 8
                    color: deviceSelfCheckTab.checked ? Theme.Palette.surfaceAccentSoft
                        : (deviceSelfCheckTab.hovered ? Theme.Palette.surfaceHover : "transparent")
                    border.width: deviceSelfCheckTab.visualFocus || deviceSelfCheckTab.checked ? 2 : 0
                    border.color: deviceSelfCheckTab.visualFocus ? Theme.Palette.focus
                        : (deviceSelfCheckTab.checked ? Theme.Palette.primary : "transparent")
                }
            }
            onCurrentIndexChanged: {
                shell.setDeviceHistoryPageActive(currentIndex > 0 && currentIndex < 3
                                                 && shell.currentPage === "device")
                if (typeof deviceCore04 !== "undefined" && deviceCore04 !== null)
                    deviceCore04.setPageActive(currentIndex === 3 && shell.currentPage === "device")
                if (currentIndex !== 2)
                    shell.clearDeviceHealthDetail()
                if (currentIndex > 0 && currentIndex < 3)
                    shell.refreshDeviceHistory()
            }
        }

        StackLayout {
            id: pages
            objectName: "deviceSectionPages"
            Layout.fillWidth: true
            Layout.fillHeight: true
            currentIndex: sections.currentIndex

            DeviceLivePanel {}
            DeviceTrendsPanel {}
            DeviceHealthPanel {}
            DeviceSelfCheckPanel {}
        }
    }

}
