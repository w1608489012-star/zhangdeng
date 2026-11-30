import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../theme" as Theme
import "../components"

Item {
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
                font.pixelSize: 10
                contentItem: Text {
                    text: deviceMonitorTab.text
                    font: deviceMonitorTab.font
                    color: deviceMonitorTab.checked ? Theme.Palette.textPrimary : Theme.Palette.textMuted
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                    wrapMode: Text.Wrap
                    maximumLineCount: 2
                }
            }
            ZDTabButton {
                id: deviceTrendsTab
                objectName: "deviceTrendsTab"
                text: "历史趋势"
                Layout.fillWidth: true
                implicitHeight: 48
                font.pixelSize: 10
                contentItem: Text {
                    text: deviceTrendsTab.text
                    font: deviceTrendsTab.font
                    color: deviceTrendsTab.checked ? Theme.Palette.textPrimary : Theme.Palette.textMuted
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                    wrapMode: Text.Wrap
                    maximumLineCount: 2
                }
            }
            ZDTabButton {
                id: deviceHealthTab
                objectName: "deviceHealthTab"
                text: "故障与健康记录"
                Layout.fillWidth: true
                implicitHeight: 48
                font.pixelSize: 10
                contentItem: Text {
                    text: deviceHealthTab.text
                    font: deviceHealthTab.font
                    color: deviceHealthTab.checked ? Theme.Palette.textPrimary : Theme.Palette.textMuted
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                    wrapMode: Text.Wrap
                    maximumLineCount: 2
                }
            }
            ZDTabButton {
                id: deviceSelfCheckTab
                objectName: "deviceSelfCheckTab"
                text: "本地自检与报告"
                Layout.fillWidth: true
                implicitHeight: 48
                font.pixelSize: 10
                contentItem: Text {
                    text: deviceSelfCheckTab.text
                    font: deviceSelfCheckTab.font
                    color: deviceSelfCheckTab.checked ? Theme.Palette.textPrimary : Theme.Palette.textMuted
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                    wrapMode: Text.Wrap
                    maximumLineCount: 2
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
