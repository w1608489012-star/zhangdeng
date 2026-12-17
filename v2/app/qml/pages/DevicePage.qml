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
            onCurrentIndexChanged: {
                if (currentIndex !== 2)
                    shell.clearDeviceHealthDetail()
                if (currentIndex > 0)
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
        }
    }

    Connections {
        target: shell
        function onCurrentPageChanged() {
            if (shell.currentPage !== "device")
                shell.clearDeviceHealthDetail()
        }
    }
}
