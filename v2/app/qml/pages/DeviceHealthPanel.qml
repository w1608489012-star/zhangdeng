import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../components/LocalTime.js" as LocalTime
import "../theme" as Theme
import "../components/ProductText.js" as ProductText

Item {
    Accessible.role: Accessible.Grouping
    Accessible.name: "设备健康"
    id: root
    objectName: "deviceHealthPanel"
    property bool restoringHealthNoteDraft: false
    property string lastHealthNoteDraftToken: ""

    function restoreHealthNoteDraft(token) {
        if (!token || token === lastHealthNoteDraftToken)
            return
        restoringHealthNoteDraft = true
        continueNoteText.text = shell.deviceHealthNoteDraft(token)
        restoringHealthNoteDraft = false
        lastHealthNoteDraftToken = token
    }

    ScrollView {
        id: healthScroll
        objectName: "deviceHealthScrollView"
        anchors.fill: parent
        ScrollBar.vertical: ZDScrollBar { objectName: "deviceHealthVerticalScrollBar" }
        clip: true
        contentWidth: availableWidth

        GridLayout {
            x: 24
            width: Math.max(0, healthScroll.availableWidth - 48)
            columns: healthScroll.availableWidth >= 1040 ? 2 : 1
            rowSpacing: 12
            columnSpacing: 16

            RowLayout {
                Layout.fillWidth: true
                Layout.columnSpan: healthScroll.availableWidth >= 1040 ? 2 : 1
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
                ZDButton {
                    objectName: "deviceHealthRefreshButton"
                    text: shell.deviceHistoryLoading ? "正在读取…" : "刷新记录"
                    enabled: shell.deviceHistoryEnabled && !shell.deviceHistoryLoading
                    onClicked: shell.refreshDeviceHistory()
                }
            }

            StatusNotice {
                objectName: "deviceHealthModeNotice"
                Layout.fillWidth: true
                Layout.columnSpan: healthScroll.availableWidth >= 1040 ? 2 : 1
                warning: !shell.deviceHistoryEnabled
                text: shell.deviceHistoryEnabled
                    ? "查看记录不会修改内容。点击“保存”后，人工观察和笔记会写入本地记录；这不代表问题已确诊，也不会诊断、修复或启动程序。"
                    : "当前模式未启用设备历史或人工记录；不会读取设备数据。"
            }

            SectionCard {
                objectName: "deviceObservationForm"
                Layout.fillWidth: true
                Layout.columnSpan: healthScroll.availableWidth >= 1040 ? 2 : 1
                title: "新增人工观察"
                subtitle: "保存后记录为“待观察”；来源标记为人工。"
                Label {
                    text: "问题类别"
                    color: Theme.Palette.textMuted
                    font.pixelSize: 10
                }
                ZDComboBox {
                    accessibleLabel: "观察类别"
                    id: categoryBox
                    objectName: "deviceObservationCategory"
                    Layout.fillWidth: true
                    model: ["性能观察", "温度观察", "电源观察", "硬件外观", "其他"]
                    currentIndex: 0
                }
                ZDTextField {
                    id: titleField
                    objectName: "deviceObservationTitle"
                    Layout.fillWidth: true
                    maximumLength: 160
                    placeholderText: "记录标题"
                    selectByMouse: true
                }
                ZDTextArea {
                    id: detailsField
                    objectName: "deviceObservationDetails"
                    Layout.fillWidth: true
                    Layout.preferredHeight: 84
                    placeholderText: "观察到的问题或情况"
                    wrapMode: TextEdit.Wrap
                    selectByMouse: true
                    onTextChanged: if (text.length > 4000) text = text.slice(0, 4000)
                }
                ZDTextArea {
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
                    ZDButton {
                        objectName: "deviceObservationSaveButton"
                        text: "保存观察记录"
                        property bool formValid: titleField.text.trim().length > 0
                            && detailsField.text.trim().length > 0
                            && noteField.text.trim().length > 0
                        property bool modeAllowsSave: shell.deviceHistoryEnabled && !shell.deviceHistoryLoading
                        enabled: modeAllowsSave && formValid
                        onClicked: {
                            const saved = shell.saveDeviceObservation(
                                titleField.text,
                                categoryBox.currentText,
                                detailsField.text,
                                noteField.text
                            )
                            if (saved) {
                                titleField.text = ""
                                detailsField.text = ""
                                noteField.text = ""
                            }
                        }
                    }
                    Label {
                        objectName: "deviceObservationSaveStatus"
                        text: ProductText.statusMessage(shell.deviceHealthOperationStatus)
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
                Layout.row: 3
                Layout.column: 0
                Layout.columnSpan: healthScroll.availableWidth >= 1040 && !deviceHealthDetailCard.visible ? 2 : 1
                Layout.alignment: Qt.AlignTop
                title: "记录列表"
                subtitle: ProductText.statusMessage(shell.deviceHistoryStatus)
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
                    delegate: ZDButton {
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
                                text: modelData.title + " · " + ProductText.statusMessage(modelData.status_label)
                                color: Theme.Palette.textPrimary
                                font.pixelSize: 11
                                font.weight: Font.DemiBold
                                elide: Text.ElideRight
                                Layout.fillWidth: true
                            }
                            Label {
                                text: modelData.category + " · " + _provenance(modelData.provenance)
                                    + " · 记录时间（本机）" + LocalTime.fromIso(modelData.created_at_utc, true)
                                    + (modelData.occurrence_count > 0
                                        ? " · 关联候选事件 " + modelData.occurrence_count + " 次" : "")
                                color: Theme.Palette.textMuted
                                font.pixelSize: 10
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
                id: deviceHealthDetailCard
                objectName: "deviceHealthDetailCard"
                visible: Object.keys(shell.deviceHealthDetail || ({})).length > 0
                Layout.fillWidth: true
                Layout.row: healthScroll.availableWidth >= 1040 ? 3 : 4
                Layout.column: healthScroll.availableWidth >= 1040 ? 1 : 0
                Layout.bottomMargin: 20
                title: (shell.deviceHealthDetail.case || ({})).title || "记录详情"
                subtitle: {
                    const c = shell.deviceHealthDetail.case || ({})
                    return c.category + " · " + _provenance(c.provenance)
                        + " · " + ProductText.stateLabel(c.status) + " · 来源：" + c.evidence_source
                }
                RowLayout {
                    Layout.fillWidth: true
                    Label {
                        text: {
                            const c = shell.deviceHealthDetail.case || ({})
                            return "创建（本机时间）" + LocalTime.fromIso(c.created_at_utc, true) + " · 最近更新（本机时间）"
                                + LocalTime.fromIso(c.updated_at_utc, true)
                                + (c.resolved_at_utc ? " · 历史解决时间（本机时间）" + LocalTime.fromIso(c.resolved_at_utc, true) : "")
                        }
                        color: Theme.Palette.textMuted
                        font.pixelSize: 10
                        wrapMode: Text.Wrap
                        Layout.fillWidth: true
                    }
                    ZDButton {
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
                                text: modelData.kind_label + (modelData.pending_confirmation ? " · 待确认" : "")
                                    + (modelData.note_kind === "question" && modelData.resolved_at_utc ? " · 已确认" : "")
                                color: modelData.pending_confirmation ? Theme.Palette.warningText : Theme.Palette.cardInk
                                font.pixelSize: 10
                                font.weight: Font.DemiBold
                                Layout.fillWidth: true
                            }
                            Label {
                                text: modelData.content
                                color: Theme.Palette.textPrimary
                                font.pixelSize: 10
                                wrapMode: Text.Wrap
                                Layout.fillWidth: true
                            }
                            Label {
                                text: _provenance(modelData.provenance) + " · " + modelData.evidence_source
                                    + " · 记录时间（本机）" + LocalTime.fromIso(modelData.created_at_utc, true)
                                    + (modelData.resolved_at_utc ? " · 确认时间（本机）" + LocalTime.fromIso(modelData.resolved_at_utc, true) : "")
                                color: Theme.Palette.textSubtle
                                font.pixelSize: 10
                                wrapMode: Text.Wrap
                                Layout.fillWidth: true
                            }
                            ZDButton {
                                objectName: "deviceHealthConfirmQuestionButton_" + modelData.token
                                visible: modelData.pending_confirmation === true
                                text: "确认这条问题"
                                onClicked: {
                                    confirmQuestionDialog.caseToken = shell.deviceHealthSelectedToken
                                    confirmQuestionDialog.noteToken = modelData.token
                                    confirmQuestionDialog.questionText = modelData.content
                                    confirmQuestionDialog.open()
                                }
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
                SectionCard {
                    objectName: "deviceHealthContinueNoteCard"
                    flat: true
                    visible: (shell.deviceHealthDetail.case || ({})).status !== "resolved"
                    Layout.fillWidth: true
                    title: "继续记录"
                    subtitle: "记录人工观察、处理动作、结果或待确认问题；不会代你执行处理动作。未保存草稿按记录分别暂存于本次运行，关闭应用后清空。"
                    ZDComboBox {
                        accessibleLabel: "自检备注类别"
                        id: noteKindBox
                        objectName: "deviceHealthNoteKind"
                        Layout.fillWidth: true
                        model: ["继续观察", "处理动作", "处理结果", "待确认问题"]
                    }
                    ZDTextArea {
                        id: continueNoteText
                        objectName: "deviceHealthContinueNoteText"
                        Layout.fillWidth: true
                        Layout.preferredHeight: 72
                        placeholderText: "填写本次人工记录"
                        wrapMode: TextEdit.Wrap
                        selectByMouse: true
                        onTextChanged: {
                            if (text.length > 4000) {
                                text = text.slice(0, 4000)
                                return
                            }
                            if (!root.restoringHealthNoteDraft && shell.deviceHealthSelectedToken)
                                shell.setDeviceHealthNoteDraft(shell.deviceHealthSelectedToken, text)
                        }
                    }
                    Label {
                        objectName: "deviceHealthDraftNotice"
                        visible: continueNoteText.text.length > 0
                        text: "草稿只关联当前记录；离开后仍保留在本次运行内存中，保存前不会写入数据库。"
                        color: Theme.Palette.textSubtle
                        font.pixelSize: 10
                        wrapMode: Text.Wrap
                        Layout.fillWidth: true
                    }
                    ZDButton {
                        objectName: "deviceHealthContinueNoteSaveButton"
                        text: "添加记录"
                        enabled: shell.deviceHistoryEnabled && !shell.deviceHistoryLoading
                            && shell.deviceHealthSelectedToken.length > 0
                            && (root.lastHealthNoteDraftToken.length === 0
                                || root.lastHealthNoteDraftToken === shell.deviceHealthSelectedToken)
                            && continueNoteText.text.trim().length > 0
                        onClicked: {
                            const kinds = ["observation", "action", "result", "question"]
                            if (shell.addDeviceHealthNote(
                                    shell.deviceHealthSelectedToken,
                                    kinds[noteKindBox.currentIndex], continueNoteText.text))
                            {
                                continueNoteText.text = ""
                                root.lastHealthNoteDraftToken = ""
                            }
                        }
                    }
                }
                RowLayout {
                    Layout.fillWidth: true
                    visible: (shell.deviceHealthDetail.case || ({})).status !== "resolved"
                    ZDButton {
                        objectName: "deviceHealthResolveCaseButton"
                        text: "标记记录已解决"
                        onClicked: {
                            resolveHealthCaseDialog.caseToken = shell.deviceHealthSelectedToken
                            resolveHealthCaseDialog.pendingQuestions = (shell.deviceHealthDetail.notes || [])
                                .filter(function(note) { return note.pending_confirmation }).length
                            resolveHealthCaseDialog.open()
                        }
                    }
                    Label {
                        text: "此操作仅更新记录状态，不表示设备已修复。"
                        color: Theme.Palette.textMuted
                        font.pixelSize: 10
                        wrapMode: Text.Wrap
                        Layout.fillWidth: true
                    }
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
                        text: LocalTime.fromIso(modelData.occurred_at_utc, true) + "（本机时间） · " + _provenance(modelData.provenance)
                            + (modelData.linked_candidate_event ? " · 关联规则候选事件（未确诊）" : "")
                            + " · " + modelData.evidence_source
                        color: Theme.Palette.textMuted
                        font.pixelSize: 10
                        wrapMode: Text.Wrap
                        Layout.fillWidth: true
                    }
                }
                Label {
                    text: "问题确认只标记问题已确认，不代表设备已修复；解决记录也不等于设备健康已证实。"
                    color: Theme.Palette.warningText
                    font.pixelSize: 10
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }
            }
        }
    }

    ZDDialog {
        id: confirmQuestionDialog
        objectName: "deviceHealthConfirmQuestionDialog"
        title: "确认这条问题？"
        modal: true
        property string caseToken: ""
        property string noteToken: ""
        property string questionText: ""
        width: Math.min(420, root.width - 32)
        Label {
            text: "问题：" + confirmQuestionDialog.questionText
                + "\n\n确认只改变这条问题记录的确认状态，不代表设备已修复，也不会自动解决所属健康记录。"
            wrapMode: Text.Wrap
            width: parent ? parent.width : 360
        }
        footer: RowLayout {
            spacing: 8
            Item { Layout.fillWidth: true }
            ZDButton {
                objectName: "deviceHealthConfirmCancelButton"
                text: "暂不确认"
                onClicked: confirmQuestionDialog.close()
            }
            ZDButton {
                objectName: "deviceHealthConfirmAcceptButton"
                text: "确认问题"
                highlighted: true
                onClicked: {
                    if (shell.currentPage === "device"
                            && shell.deviceHealthSelectedToken === confirmQuestionDialog.caseToken
                            && (shell.deviceHealthDetail.notes || []).some(function(note) {
                                return note.token === confirmQuestionDialog.noteToken
                                    && note.pending_confirmation === true
                            }))
                        shell.confirmDeviceHealthQuestion(
                            confirmQuestionDialog.caseToken, confirmQuestionDialog.noteToken)
                    confirmQuestionDialog.close()
                }
            }
        }
    }

    ZDDialog {
        id: resolveHealthCaseDialog
        objectName: "deviceHealthResolveCaseDialog"
        title: "标记这条记录已解决？"
        modal: true
        property string caseToken: ""
        property int pendingQuestions: 0
        width: Math.min(420, root.width - 32)
        Label {
            text: "这只会更新健康记录的历史状态，不会执行系统修复或证明设备健康。"
                + (resolveHealthCaseDialog.pendingQuestions > 0
                    ? "\n\n当前仍有 " + resolveHealthCaseDialog.pendingQuestions
                        + " 条问题未确认，它们会继续保持待确认。"
                    : "")
            wrapMode: Text.Wrap
            width: parent ? parent.width : 360
        }
        footer: RowLayout {
            spacing: 8
            Item { Layout.fillWidth: true }
            ZDButton {
                objectName: "deviceHealthResolveCancelButton"
                text: "保留记录"
                onClicked: resolveHealthCaseDialog.close()
            }
            ZDButton {
                objectName: "deviceHealthResolveAcceptButton"
                text: "标记已解决"
                highlighted: true
                onClicked: {
                    if (shell.currentPage === "device"
                            && shell.deviceHealthSelectedToken === resolveHealthCaseDialog.caseToken
                            && (shell.deviceHealthDetail.case || ({})).status !== "resolved")
                        shell.resolveDeviceHealthCase(resolveHealthCaseDialog.caseToken)
                    resolveHealthCaseDialog.close()
                }
            }
        }
    }

    Connections {
        target: shell
        function onDeviceHistoryChanged() {
            const selected = shell.deviceHealthSelectedToken
            if (selected && selected !== root.lastHealthNoteDraftToken)
                root.restoreHealthNoteDraft(selected)
            if (confirmQuestionDialog.visible) {
                const currentQuestion = (shell.deviceHealthDetail.notes || []).some(function(note) {
                    return note.token === confirmQuestionDialog.noteToken
                        && note.pending_confirmation === true
                })
                if (shell.currentPage !== "device"
                        || selected !== confirmQuestionDialog.caseToken || !currentQuestion)
                    confirmQuestionDialog.close()
            }
            if (resolveHealthCaseDialog.visible) {
                const pending = (shell.deviceHealthDetail.notes || []).filter(function(note) {
                    return note.pending_confirmation === true
                }).length
                if (shell.currentPage !== "device"
                        || selected !== resolveHealthCaseDialog.caseToken
                        || !(shell.deviceHealthDetail.case || {}).status
                        || pending !== resolveHealthCaseDialog.pendingQuestions)
                    resolveHealthCaseDialog.close()
            }
        }
        function onCurrentPageChanged() {
            if (shell.currentPage !== "device") {
                confirmQuestionDialog.close()
                resolveHealthCaseDialog.close()
            }
        }
    }

    Component.onDestruction: {
        confirmQuestionDialog.close()
        resolveHealthCaseDialog.close()
    }

    function _provenance(value) {
        if (value === "manual") return "人工记录"
        if (value === "automatic") return "自动采集"
        if (value === "inferred") return "规则推断/候选"
        return "来源未知"
    }
}
