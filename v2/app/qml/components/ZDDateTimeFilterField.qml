pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../theme" as Theme

Item {
    id: root
    objectName: "zdDateTimeFilterField"

    property string inputObjectName: ""
    property string value: ""
    property string initialTime: "00:00:00"
    property bool dateSelected: false
    property date selectedDate: new Date()
    property date visibleMonth: new Date(selectedDate.getFullYear(), selectedDate.getMonth(), 1)
    property string timeText: initialTime
    property string validationMessage: ""
    property string lastAcceptedValue: ""
    readonly property bool inputValid: (!value && !dateSelected)
        || (dateSelected && isLocalTimeValid())

    signal valueAccepted(string value)

    implicitWidth: row.implicitWidth
    implicitHeight: row.implicitHeight + (validationMessage.length ? validationLabel.implicitHeight + 4 : 0)

    function pad(value) {
        return Number(value) < 10 ? "0" + Number(value) : String(value)
    }

    function dateText(value) {
        return value.getFullYear() + "-" + pad(value.getMonth() + 1) + "-" + pad(value.getDate())
    }

    function monthText(value) {
        return value.getFullYear() + "年" + pad(value.getMonth() + 1) + "月"
    }

    function sameDate(left, right) {
        return left.getFullYear() === right.getFullYear()
            && left.getMonth() === right.getMonth()
            && left.getDate() === right.getDate()
    }

    function dateForCell(index) {
        const first = new Date(visibleMonth.getFullYear(), visibleMonth.getMonth(), 1)
        const mondayOffset = (first.getDay() + 6) % 7
        return new Date(visibleMonth.getFullYear(), visibleMonth.getMonth(), 1 - mondayOffset + index)
    }

    function parsedTime() {
        const match = /^(\d{2}):(\d{2})(?::(\d{2}))?$/.exec(timeText)
        if (!match)
            return null
        const hour = Number(match[1])
        const minute = Number(match[2])
        const second = match[3] === undefined ? 0 : Number(match[3])
        if (hour > 23 || minute > 59 || second > 59)
            return null
        return { hour: hour, minute: minute, second: second }
    }

    function isLocalTimeValid() {
        const time = parsedTime()
        if (!time)
            return false
        const local = new Date(selectedDate.getFullYear(), selectedDate.getMonth(), selectedDate.getDate(),
            time.hour, time.minute, time.second, 0)
        return local.getFullYear() === selectedDate.getFullYear()
            && local.getMonth() === selectedDate.getMonth()
            && local.getDate() === selectedDate.getDate()
            && local.getHours() === time.hour && local.getMinutes() === time.minute
            && local.getSeconds() === time.second
    }

    function syncFromValue() {
        if (!value) {
            dateSelected = false
            selectedDate = new Date()
            visibleMonth = new Date(selectedDate.getFullYear(), selectedDate.getMonth(), 1)
            timeText = initialTime
            validationMessage = ""
            return
        }
        const parsed = new Date(value)
        if (isNaN(parsed.getTime())) {
            dateSelected = false
            validationMessage = "当前日期无法识别，请重新选择。"
            return
        }
        selectedDate = new Date(parsed.getFullYear(), parsed.getMonth(), parsed.getDate())
        visibleMonth = new Date(parsed.getFullYear(), parsed.getMonth(), 1)
        timeText = pad(parsed.getHours()) + ":" + pad(parsed.getMinutes()) + ":" + pad(parsed.getSeconds())
        dateSelected = true
        validationMessage = ""
    }

    function commitCurrent() {
        if (!dateSelected)
            return false
        const time = parsedTime()
        if (!time) {
            validationMessage = "请输入 24 小时制时间，例如 09:30 或 09:30:00。"
            return false
        }
        const local = new Date(selectedDate.getFullYear(), selectedDate.getMonth(), selectedDate.getDate(),
            time.hour, time.minute, time.second, 0)
        if (local.getFullYear() !== selectedDate.getFullYear()
                || local.getMonth() !== selectedDate.getMonth()
                || local.getDate() !== selectedDate.getDate()
                || local.getHours() !== time.hour || local.getMinutes() !== time.minute
                || local.getSeconds() !== time.second) {
            validationMessage = "这个本机时间无效，请调整日期或时间。"
            return false
        }
        validationMessage = ""
        const nextValue = local.toISOString()
        if (nextValue === value || nextValue === lastAcceptedValue)
            return true
        lastAcceptedValue = nextValue
        valueAccepted(nextValue)
        return true
    }

    function clearValue() {
        dateSelected = false
        timeText = initialTime
        lastAcceptedValue = ""
        validationMessage = ""
        valueAccepted("")
    }

    function chooseDate(value) {
        selectedDate = new Date(value.getFullYear(), value.getMonth(), value.getDate())
        visibleMonth = new Date(selectedDate.getFullYear(), selectedDate.getMonth(), 1)
        dateSelected = true
        calendarPopup.close()
        commitCurrent()
    }

    onValueChanged: {
        lastAcceptedValue = value
        syncFromValue()
    }
    Component.onCompleted: syncFromValue()

    RowLayout {
        id: row
        anchors.left: parent.left
        anchors.right: parent.right
        spacing: 6

        ZDButton {
            objectName: root.inputObjectName + "CalendarButton"
            text: root.dateSelected ? root.dateText(root.selectedDate) : "选择日期"
            accessibleLabel: root.dateSelected
                ? "选择日期，当前为 " + root.dateText(root.selectedDate)
                : "选择修改时间日期"
            tone: "secondary"
            onClicked: {
                root.visibleMonth = new Date(root.selectedDate.getFullYear(), root.selectedDate.getMonth(), 1)
                calendarPopup.open()
            }
        }

        ZDTextField {
            objectName: root.inputObjectName
            Layout.fillWidth: true
            enabled: root.dateSelected
            text: root.timeText
            placeholderText: "时间 HH:mm:ss"
            Accessible.name: "本机时间，24 小时制"
            onTextEdited: root.timeText = text
            onEditingFinished: root.commitCurrent()
            Keys.onReturnPressed: function(event) {
                root.commitCurrent()
                event.accepted = true
            }
            Keys.onEnterPressed: function(event) {
                root.commitCurrent()
                event.accepted = true
            }
        }

        ZDButton {
            objectName: root.inputObjectName + "ClearButton"
            text: "清除"
            accessibleLabel: "清除修改时间筛选"
            tone: "quiet"
            enabled: root.dateSelected
            onClicked: root.clearValue()
        }
    }

    Label {
        id: validationLabel
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: row.bottom
        anchors.topMargin: 4
        visible: root.validationMessage.length > 0
        text: root.validationMessage
        color: Theme.Palette.warningText
        font.pixelSize: Theme.Metrics.metadataText
        wrapMode: Text.Wrap
    }

    Popup {
        id: calendarPopup
        objectName: root.inputObjectName + "CalendarPopup"
        x: 0
        y: root.height
        width: 304
        padding: 12
        modal: true
        focus: true
        closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside

        background: Rectangle {
            radius: Theme.Palette.panelRadius
            color: Theme.Palette.surface
            border.color: Theme.Palette.border
            border.width: 1
        }

        contentItem: ColumnLayout {
            spacing: 8

            RowLayout {
                Layout.fillWidth: true
                ZDButton {
                    objectName: root.inputObjectName + "PreviousMonth"
                    text: "上月"
                    accessibleLabel: "显示上一个月"
                    tone: "quiet"
                    onClicked: root.visibleMonth = new Date(root.visibleMonth.getFullYear(),
                        root.visibleMonth.getMonth() - 1, 1)
                }
                Label {
                    Layout.fillWidth: true
                    text: root.monthText(root.visibleMonth)
                    color: Theme.Palette.textPrimary
                    font.weight: Font.DemiBold
                    horizontalAlignment: Text.AlignHCenter
                }
                ZDButton {
                    objectName: root.inputObjectName + "NextMonth"
                    text: "下月"
                    accessibleLabel: "显示下一个月"
                    tone: "quiet"
                    onClicked: root.visibleMonth = new Date(root.visibleMonth.getFullYear(),
                        root.visibleMonth.getMonth() + 1, 1)
                }
            }

            GridLayout {
                Layout.fillWidth: true
                columns: 7
                columnSpacing: 2
                rowSpacing: 2
                Repeater {
                    model: ["一", "二", "三", "四", "五", "六", "日"]
                    delegate: Label {
                        required property string modelData
                        Layout.fillWidth: true
                        text: modelData
                        color: Theme.Palette.textMuted
                        horizontalAlignment: Text.AlignHCenter
                        Accessible.name: "星期" + modelData
                    }
                }
                Repeater {
                    model: 42
                    delegate: ZDButton {
                        required property int index
                        property date cellDate: root.dateForCell(index)
                        objectName: root.inputObjectName + "Day" + root.dateText(cellDate)
                        Layout.preferredWidth: 36
                        Layout.minimumWidth: 36
                        implicitWidth: 36
                        Layout.preferredHeight: 32
                        leftPadding: 2
                        rightPadding: 2
                        text: String(cellDate.getDate())
                        accessibleLabel: root.dateText(cellDate)
                        highlighted: root.dateSelected && root.sameDate(cellDate, root.selectedDate)
                        tone: highlighted ? "primary"
                            : (cellDate.getMonth() === root.visibleMonth.getMonth() ? "secondary" : "quiet")
                        onClicked: root.chooseDate(cellDate)
                    }
                }
            }
        }
    }
}
