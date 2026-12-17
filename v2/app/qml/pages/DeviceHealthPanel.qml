import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../theme" as Theme

Item {
    id: root
    objectName: "deviceHealthPanel"

    ScrollView {
        anchors.fill: parent
        clip: true
        contentWidth: availableWidth

        ColumnLayout {
            width: parent.width
            spacing: 12

            RowLayout {
                Layout.fillWidth: true
                Layout.leftMargin: 24
                Layout.rightMargin: 24
                Layout.topMargin: 16
                spacing: 10
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 3
                    Label {
                        text: "故障与健康记录"
                        color: Theme.Palette.textPrimary
                        font.pixelSize: 20
                        font.weight: Font.Bold
                    }
                    Label {
                        text: "本页记录设备观察，不是医疗健康，也不构成故障诊断。"
                        color: Theme.Palette.textMuted
                        font.pixelSize: 11
                        wrapMode: Text.Wrap
                        Layout.fillWidth: true
                    }
                }
                Button {
                    objectName: "deviceHealthRefreshButton"
                    text: shell.deviceHistoryLoading ? "正在读取…" : "刷新记录"
                    enabled: shell.deviceHistoryEnabled && !shell.deviceHistoryLoading
                    onClicked: shell.refreshDeviceHistory()
                }
            }

            StatusNotice {
                objectName: "deviceHealthModeNotice"
                Layout.fillWidth: true
                Layout.leftMargin: 24
                Layout.rightMargin: 24
                warning: !shell.deviceHistoryEnabled
                text: shell.deviceHistoryEnabled
                    ? "查看记录为只读。只有点击保存时，才会把人工观察和笔记写入本次临时隔离数据库；不会确认问题、诊断、修复或启动程序。"
                    : "当前模式未启用设备历史或人工记录；不会读取设备数据。"
            }

            SectionCard {
                objectName: "deviceObservationForm"
                Layout.fillWidth: true
                Layout.leftMargin: 24
                Layout.rightMargin: 24
                title: "新增人工观察"
                subtitle: "保存后记录为“待观察”；来源标记为人工。"
                Label {
                    text: "问题类别"
                    color: Theme.Palette.textMuted
                    font.pixelSize: 10
                }
                ComboBox {
                    id: categoryBox
                    objectName: "deviceObservationCategory"
                    Layout.fillWidth: true
                    model: ["性能观察", "温度观察", "电源观察", "硬件外观", "其他"]
                    currentIndex: 0
                }
                TextField {
                    id: titleField
                    objectName: "deviceObservationTitle"
                    Layout.fillWidth: true
                    maximumLength: 160
                    placeholderText: "记录标题"
                    selectByMouse: true
                }
                TextArea {
                    id: detailsField
                    objectName: "deviceObservationDetails"
                    Layout.fillWidth: true
                    Layout.preferredHeight: 84
                    placeholderText: "观察到的问题或情况"
                    wrapMode: TextEdit.Wrap
                    selectByMouse: true
                    onTextChanged: if (text.length > 4000) text = text.slice(0, 4000)
                }
                TextArea {
                    id: noteField
                    objectName: "deviceObservationNote"
                    Layout.fillWidth: true
                    Layout.preferredHeight: 70
                    placeholderText: "补充观察笔记"
                    wrapMode: TextEdit.Wrap
                    selectByMouse: true
                    onTextChanged: if (text.length > 4000) text = text.slice(0, 4000)
                }
                RowLayout {
                    Layout.fillWidth: true
                    Button {
                        objectName: "deviceObservationSaveButton"
                        text: "保存观察记录"
                        enabled: shell.deviceHistoryEnabled && !shell.deviceHistoryLoading
                            && titleField.text.trim().length > 0
                            && detailsField.text.trim().length > 0
                            && noteField.text.trim().length > 0
                        onClicked: {
                            const id = shell.saveDeviceObservation(
                                titleField.text,
                                categoryBox.currentText,
                                detailsField.text,
                                noteField.text
                            )
                            if (id > 0 && shell.deviceHealthOperationStatus.indexOf("人工观察与笔记已写入") === 0) {
                                titleField.text = ""
                                detailsField.text = ""
                                noteField.text = ""
                            }
                        }
                    }
                    Label {
                        objectName: "deviceObservationSaveStatus"
                        text: shell.deviceHealthOperationStatus
                        color: shell.deviceHealthOperationStatus.indexOf("失败") >= 0
                            ? Theme.Palette.warningStatus : Theme.Palette.textMuted
                        font.pixelSize: 10
                        wrapMode: Text.Wrap
                        Layout.fillWidth: true
                    }
                }
            }

            SectionCard {
                objectName: "deviceHealthListCard"
                Layout.fillWidth: true
                Layout.leftMargin: 24
                Layout.rightMargin: 24
                title: "记录列表"
                subtitle: shell.deviceHistoryStatus
                Label {
                    objectName: "deviceHealthEmptyState"
                    visible: shell.deviceHealthCases.length === 0
                    text: shell.deviceHistoryEnabled
                        ? "暂无健康记录。候选规则事件与人工观察会分别标注；空列表不代表设备完全健康。"
                        : "当前会话未启用设备健康记录。"
                    color: Theme.Palette.textSubtle
                    font.pixelSize: 11
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }
                Repeater {
                    model: shell.deviceHealthCases
                    delegate: Button {
                        required property var modelData
                        objectName: "deviceHealthCase_" + modelData.token
                        Layout.fillWidth: true
                        implicitHeight: 62
                        focusPolicy: Qt.StrongFocus
                        onClicked: shell.selectDeviceHealthCase(modelData.token)
                        background: Rectangle {
                            radius: 8
                            color: shell.deviceHealthSelectedToken === modelData.token
                                ? Theme.Palette.surfaceInfo : Theme.Palette.surfaceSoft
                            border.color: shell.deviceHealthSelectedToken === modelData.token
                                ? Theme.Palette.accent : Theme.Palette.borderSubtle
                        }
                        contentItem: ColumnLayout {
                            spacing: 3
                            Label {
                                text: modelData.title + " · " + modelData.status_label
                                color: Theme.Palette.textPrimary
                                font.pixelSize: 11
                                font.weight: Font.DemiBold
                                elide: Text.ElideRight
                                Layout.fillWidth: true
                            }
                            Label {
                                text: modelData.category + " · " + _provenance(modelData.provenance)
                                    + " · " + modelData.created_at_utc + " UTC"
                                    + (modelData.occurrence_count > 0
                                        ? " · 关联候选事件 " + modelData.occurrence_count + " 次" : "")
                                color: Theme.Palette.textMuted
                                font.pixelSize: 9
                                elide: Text.ElideRight
                                Layout.fillWidth: true
                            }
                        }
                    }
                }
                Label {
                    visible: Boolean(shell.deviceHistorySummaryLimited)
                    text: "记录列表为有界展示；可刷新后查看最近记录。"
                    color: Theme.Palette.textSubtle
                    font.pixelSize: 10
                    Layout.fillWidth: true
                }
            }

            SectionCard {
                objectName: "deviceHealthDetailCard"
                visible: Object.keys(shell.deviceHealthDetail || ({})).length > 0
                Layout.fillWidth: true
                Layout.leftMargin: 24
                Layout.rightMargin: 24
                Layout.bottomMargin: 20
                title: (shell.deviceHealthDetail.case || ({})).title || "记录详情"
                subtitle: {
                    const c = shell.deviceHealthDetail.case || ({})
                    return c.category + " · " + _provenance(c.provenance)
                        + " · " + c.status + " · 来源：" + c.evidence_source
                }
                RowLayout {
                    Layout.fillWidth: true
                    Label {
                        text: {
                            const c = shell.deviceHealthDetail.case || ({})
                            return "创建 " + c.created_at_utc + " UTC · 最近更新 "
                                + c.updated_at_utc + " UTC"
                                + (c.resolved_at_utc ? " · 历史解决时间 " + c.resolved_at_utc + " UTC" : "")
                        }
                        color: Theme.Palette.textMuted
                        font.pixelSize: 10
                        wrapMode: Text.Wrap
                        Layout.fillWidth: true
                    }
                    Button {
                        objectName: "deviceHealthCloseDetailButton"
                        text: "收起详情"
                        onClicked: shell.clearDeviceHealthDetail()
                    }
                }
                Label {
                    text: (shell.deviceHealthDetail.case || ({})).details || "没有额外的问题描述。"
                    color: Theme.Palette.textPrimary
                    font.pixelSize: 11
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }
                Label {
                    text: "观察笔记"
                    color: Theme.Palette.cardInk
                    font.pixelSize: 11
                    font.weight: Font.DemiBold
                    Layout.fillWidth: true
                }
                Repeater {
                    model: shell.deviceHealthDetail.notes || []
                    delegate: Rectangle {
                        required property var modelData
                        Layout.fillWidth: true
                        implicitHeight: noteContent.implicitHeight + 16
                        radius: 7
                        color: Theme.Palette.surfaceSoft
                        ColumnLayout {
                            id: noteContent
                            anchors.fill: parent
                            anchors.margins: 8
                            Label {
                                text: modelData.content
                                color: Theme.Palette.textPrimary
                                font.pixelSize: 10
                                wrapMode: Text.Wrap
                                Layout.fillWidth: true
                            }
                            Label {
                                text: _provenance(modelData.provenance) + " · " + modelData.evidence_source
                                    + " · " + modelData.created_at_utc + " UTC"
                                color: Theme.Palette.textSubtle
                                font.pixelSize: 9
                                wrapMode: Text.Wrap
                                Layout.fillWidth: true
                            }
                        }
                    }
                }
                Label {
                    visible: (shell.deviceHealthDetail.notes || []).length === 0
                    text: "暂无观察笔记。"
                    color: Theme.Palette.textSubtle
                    font.pixelSize: 10
                    Layout.fillWidth: true
                }
                Label {
                    text: "关联监测记录"
                    color: Theme.Palette.cardInk
                    font.pixelSize: 11
                    font.weight: Font.DemiBold
                    Layout.fillWidth: true
                }
                Repeater {
                    model: shell.deviceHealthDetail.occurrences || []
                    delegate: Label {
                        required property var modelData
                        text: modelData.occurred_at_utc + " UTC · " + _provenance(modelData.provenance)
                            + (modelData.linked_candidate_event ? " · 关联规则候选事件（未确诊）" : "")
                            + " · " + modelData.evidence_source
                        color: Theme.Palette.textMuted
                        font.pixelSize: 9
                        wrapMode: Text.Wrap
                        Layout.fillWidth: true
                    }
                }
                Label {
                    text: "本批未执行诊断或确认；如详情中出现已有诊断记录，只表示数据库中已有事实。"
                    color: Theme.Palette.warningText
                    font.pixelSize: 10
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }
            }
        }
    }

    function _provenance(value) {
        if (value === "manual") return "人工记录"
        if (value === "automatic") return "自动采集"
        if (value === "inferred") return "规则推断/候选"
        return "来源未知"
    }
}

