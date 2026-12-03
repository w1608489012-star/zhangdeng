import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../theme" as Theme

Item {
    id: root
    objectName: "workspacePage"

    ScrollView {
        id: scroll
        anchors.fill: parent
        clip: true
        ScrollBar.vertical: ZDScrollBar { policy: ScrollBar.AsNeeded }
        contentWidth: availableWidth
        ColumnLayout {
            id: pageColumn
            width: scroll.availableWidth
            spacing: 16

            RowLayout {
                Layout.fillWidth: true
                Layout.leftMargin: 28
                Layout.rightMargin: 28
                Layout.topMargin: 22
                spacing: 14
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 5
                    Label { text: "场景工作空间"; color: Theme.Palette.textPrimary; font.pixelSize: 25; font.weight: Font.Bold }
                    Label { text: "编辑合成启动目标与顺序；预览只读取已保存版本。"; color: Theme.Palette.textMuted; font.pixelSize: 12; wrapMode: Text.Wrap; Layout.fillWidth: true }
                }
                Rectangle {
                    Layout.alignment: Qt.AlignRight | Qt.AlignTop
                    radius: 11
                    color: Theme.Palette.surfaceWarning
                    implicitWidth: sampleLabel.implicitWidth + 20
                    implicitHeight: 28
                    Label { id: sampleLabel; anchors.centerIn: parent; text: "示例数据 · 不会启动程序"; color: Theme.Palette.warningMuted; font.pixelSize: Theme.Palette.fontSecondary }
                }
            }

            StatusNotice {
                Layout.fillWidth: true
                Layout.leftMargin: 28
                Layout.rightMargin: 28
                text: "草稿、保存版本与预览均只存在于当前进程内存。离开页面不会自动保存或丢弃草稿。"
            }

            GridLayout {
                id: workspaceGrid
                objectName: "workspaceGrid"
                Layout.fillWidth: true
                Layout.leftMargin: 28
                Layout.rightMargin: 28
                Layout.bottomMargin: 26
                columns: width >= 960 ? 2 : 1
                columnSpacing: 16
                rowSpacing: 16
                property bool twoColumn: columns === 2

                SectionCard {
                    objectName: "workspaceListCard"
                    Layout.fillWidth: true
                    Layout.alignment: Qt.AlignTop
                    Layout.preferredWidth: workspaceGrid.twoColumn ? 320 : workspaceGrid.width
                    title: "1 · 选择工作空间"
                    subtitle: "1 个合成工作空间"
                    ZDButton {
                        Layout.fillWidth: true
                        Layout.preferredHeight: 72
                        highlighted: true
                        contentItem: ColumnLayout {
                            spacing: 4
                            Label { text: shell.savedName; color: Theme.Palette.cardAccentInk; font.pixelSize: 12; font.weight: Font.DemiBold; wrapMode: Text.Wrap; Layout.fillWidth: true }
                            Label { text: "已保存 v" + shell.revision + " · 2 个合成目标"; color: Theme.Palette.dataSecondary; font.pixelSize: Theme.Palette.fontSecondary }
                        }
                        background: Rectangle { radius: 9; color: Theme.Palette.surfaceAccentSoft; border.color: Theme.Palette.borderAccent }
                        onClicked: shell.navigate("workspace")
                    }
                    Label {
                        text: "工作空间目标"
                        color: Theme.Palette.textLabel
                        font.pixelSize: Theme.Palette.fontMetadata
                        font.weight: Font.DemiBold
                        Layout.topMargin: 4
                    }
                    Repeater {
                        model: shell.savedTargets
                        delegate: Rectangle {
                            required property string modelData
                            Layout.fillWidth: true
                            implicitHeight: targetLabel.implicitHeight + 18
                            radius: 8
                            color: Theme.Palette.surfaceSoft
                            border.color: Theme.Palette.borderSubtle
                            Label {
                                id: targetLabel
                                anchors.fill: parent
                                anchors.margins: 9
                                text: modelData
                                color: Theme.Palette.dataSoft
                                font.pixelSize: Theme.Palette.fontSecondary
                                wrapMode: Text.Wrap
                                verticalAlignment: Text.AlignVCenter
                            }
                        }
                    }
                    StatusNotice { Layout.fillWidth: true; text: "新增、复制与删除尚未接入。当前唯一条目为合成样例。" }
                }

                ColumnLayout {
                    objectName: "workspaceEditorColumn"
                    Layout.fillWidth: true
                    Layout.alignment: Qt.AlignTop
                    Layout.preferredWidth: workspaceGrid.twoColumn ? Math.max(500, workspaceGrid.width - 336) : workspaceGrid.width
                    spacing: 16
                    SectionCard {
                        objectName: "workspaceEditorCard"
                        Layout.fillWidth: true
                        title: "2 · 编辑启动顺序并保存"
                        subtitle: "所有字段只修改内存中的合成草稿。"

                        RowLayout {
                            Layout.fillWidth: true
                            Label { text: "草稿状态"; color: Theme.Palette.textMuted; font.pixelSize: Theme.Palette.fontSecondary }
                            Item { Layout.fillWidth: true }
                            Label {
                                objectName: "dirtyState"
                                text: shell.dirty ? "草稿未保存" : "与已保存版本一致"
                                color: shell.dirty ? Theme.Palette.warningStatus : Theme.Palette.successText
                                font.pixelSize: Theme.Palette.fontSecondary
                                font.weight: Font.DemiBold
                            }
                        }

                        Label { text: "工作空间名称"; color: Theme.Palette.textBody; font.pixelSize: Theme.Palette.fontMetadata }
                        ZDTextField {
                            objectName: "workspaceNameInput"
                            Layout.fillWidth: true
                            text: shell.workspaceName
                            placeholderText: "输入合成工作空间名称"
                            selectByMouse: true
                            onTextEdited: shell.editName(text)
                        }

                        Label { text: "说明"; color: Theme.Palette.textBody; font.pixelSize: Theme.Palette.fontMetadata }
                        ZDTextField {
                            objectName: "workspaceDescriptionInput"
                            Layout.fillWidth: true
                            text: shell.workspaceDescription
                            placeholderText: "输入合成说明"
                            selectByMouse: true
                            onTextEdited: shell.editDescription(text)
                        }

                        Label { text: "启动目标顺序（仅示例标签，不显示真实目标）"; color: Theme.Palette.textBody; font.pixelSize: Theme.Palette.fontMetadata }
                        Repeater {
                            model: shell.workspaceTargets
                            delegate: RowLayout {
                                required property int index
                                required property string modelData
                                Layout.fillWidth: true
                                spacing: 6
                                Label { text: (parent.index + 1) + "　"; color: Theme.Palette.dataFaint; font.pixelSize: Theme.Palette.fontMetadata }
                                ZDTextField {
                                    objectName: "workspaceTarget_" + parent.index
                                    Layout.fillWidth: true
                                    text: parent.modelData
                                    selectByMouse: true
                                    onTextEdited: shell.editTarget(parent.index, text)
                                }
                                ZDButton {
                                    text: "↑"
                                    enabled: parent.index > 0
                                    Accessible.name: "上移目标"
                                    onClicked: shell.moveTarget(parent.index, -1)
                                }
                                ZDButton {
                                    text: "↓"
                                    enabled: parent.index < 1
                                    Accessible.name: "下移目标"
                                    onClicked: shell.moveTarget(parent.index, 1)
                                }
                            }
                        }

                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 9
                            ZDButton {
                                objectName: "saveWorkspace"
                                text: "保存配置"
                                highlighted: true
                                onClicked: shell.saveWorkspace()
                            }
                            Label { text: "保存只更新当前进程的合成版本"; color: Theme.Palette.textSubtle; font.pixelSize: Theme.Palette.fontMetadata; wrapMode: Text.Wrap; Layout.fillWidth: true }
                        }
                    }

                    SectionCard {
                        objectName: "workspacePreviewCard"
                        Layout.fillWidth: true
                        title: "3 · 预览已保存版本"
                        subtitle: "预览不启动应用，也不访问目录。"
                        RowLayout {
                            Layout.fillWidth: true
                            Label { text: "最近预览"; color: Theme.Palette.dataText; font.pixelSize: Theme.Palette.fontSecondary; font.weight: Font.DemiBold }
                            Item { Layout.fillWidth: true }
                            Label { visible: shell.hasPreview; text: shell.hasPreview ? "v" + shell.previewRevision : ""; color: Theme.Palette.dataSubtle; font.pixelSize: Theme.Palette.fontMetadata }
                        }
                        Label {
                            objectName: "previewSavedName"
                            visible: shell.hasPreview
                            text: shell.previewName
                            color: Theme.Palette.cardInkSoft
                            font.pixelSize: 13
                            font.weight: Font.DemiBold
                            wrapMode: Text.Wrap
                            Layout.fillWidth: true
                        }
                        Label {
                            visible: shell.hasPreview
                            text: shell.previewDescription
                            color: Theme.Palette.dataMid
                            font.pixelSize: Theme.Palette.fontSecondary
                            wrapMode: Text.Wrap
                            Layout.fillWidth: true
                        }
                        Repeater {
                            model: shell.previewTargets
                            delegate: Label {
                                required property int index
                                required property string modelData
                                visible: shell.hasPreview
                                text: (index + 1) + " · " + modelData
                                color: Theme.Palette.dataMid
                                font.pixelSize: Theme.Palette.fontSecondary
                                wrapMode: Text.Wrap
                                Layout.fillWidth: true
                            }
                        }
                        StatusNotice {
                            objectName: "previewDirtyWarning"
                            visible: shell.hasPreview && shell.previewHasDirtyWarning
                            Layout.fillWidth: true
                            warning: true
                            text: "当前存在未保存草稿；本次预览只包含上方显示的已保存版本。"
                        }
                        Label {
                            visible: !shell.hasPreview
                            text: "尚无预览。选择“预览已保存版本”查看已保存内容。"
                            color: Theme.Palette.textSubtle
                            font.pixelSize: Theme.Palette.fontMetadata
                            wrapMode: Text.Wrap
                            Layout.fillWidth: true
                        }
                        ZDButton {
                            objectName: "previewSavedWorkspace"
                            text: "预览已保存版本"
                            onClicked: shell.previewWorkspace()
                        }
                        Label {
                            objectName: "workspaceStatus"
                            text: shell.status
                            color: Theme.Palette.textMuted
                            font.pixelSize: Theme.Palette.fontSecondary
                            wrapMode: Text.Wrap
                            Layout.fillWidth: true
                        }
                    }
                }
            }
        }
    }
}
