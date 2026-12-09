import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: root
    objectName: "devicePage"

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

            TabButton {
                objectName: "deviceMonitorTab"
                text: "实时监测与档案"
            }
            TabButton {
                objectName: "deviceTrendsTab"
                text: "历史趋势"
            }
            TabButton {
                objectName: "deviceHealthTab"
                text: "故障与健康记录"
            }
            TabButton {
                objectName: "deviceSelfCheckTab"
                text: "本地自检与报告"
            }
            onCurrentIndexChanged: {
                shell.setDeviceHistoryPageActive(currentIndex > 0 && currentIndex < 3
                                                 && shell.currentPage === "device")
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

    Component.onCompleted: shell.setDeviceHistoryPageActive(false)

    Connections {
        target: shell
        function onCurrentPageChanged() {
            const active = shell.currentPage === "device"
                && sections.currentIndex > 0 && sections.currentIndex < 3
            shell.setDeviceHistoryPageActive(active)
            if (!active)
                shell.clearDeviceHealthDetail()
            else if (active)
                shell.refreshDeviceHistory()
        }
    }
}
