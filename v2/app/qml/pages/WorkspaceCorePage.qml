import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../theme" as Theme

Item {
    id: root
    objectName: "workspaceCorePage"

    ScrollView {
        anchors.fill: parent
        clip: true
        contentWidth: availableWidth

        ColumnLayout {
            width: parent.width
            spacing: 15

            RowLayout {
                Layout.fillWidth: true
                Layout.leftMargin: 26
                Layout.rightMargin: 26
                Layout.topMargin: 20
                spacing: 12
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 4
                    Label {
                        text: "工作空间配置"
                        color: Theme.Palette.textPrimary
                        font.pixelSize: 24
                        font.weight: Font.Bold
                    }
                    Label {
                        text: "通过 V1 WorkspaceService 读取隔离 SQLite；仅编辑名称与说明。"
                        color: Theme.Palette.textMuted
                        font.pixelSize: 12
                        wrapMode: Text.Wrap
                        Layout.fillWidth: true
                    }
                }
                Button {
                    objectName: "returnToCommandSearch"
                    visible: commandNav.returnAvailable
                    text: "返回搜索结果"
                    onClicked: commandNav.returnToSearch()
                }
                Rectangle {
                    radius: 10
                    color: Theme.Palette.surfaceWarning
                    implicitWidth: isolatedLabel.implicitWidth + 20
                    implicitHeight: 30
                    Label {
                        id: isolatedLabel
                        anchors.centerIn: parent
                        text: "隔离测试数据库 · 不执行"
                        color: Theme.Palette.warningMuted
                        font.pixelSize: 10
                    }
                }
            }

            StatusNotice {
                Layout.fillWidth: true
                Layout.leftMargin: 26
                Layout.rightMargin: 26
                warning: true
                text: "此模式只使用本次启动创建的临时数据库和合成记录；应用关闭后临时库会删除。目标只读显示，不启动程序、不访问用户文件。"
            }

            GridLayout {
                id: coreGrid
                objectName: "workspaceCoreGrid"
                Layout.fillWidth: true
                Layout.leftMargin: 26
                Layout.rightMargin: 26
                Layout.bottomMargin: 24
                columns: width >= 980 ? 2 : 1
                columnSpacing: 15
                rowSpacing: 15

                SectionCard {
                    objectName: "coreWorkspaceListCard"
                    Layout.fillWidth: true
                    Layout.alignment: Qt.AlignTop
                    Layout.preferredWidth: coreGrid.columns === 2 ? 320 : coreGrid.width
                    title: "1 · 工作空间列表"
                    subtitle: workspaceCore.workspaces.length + " 条隔离记录；按稳定 ID 选择。"

                    Repeater {
                        model: workspaceCore.workspaces
                        delegate: Button {
                            required property var modelData
                            objectName: "coreWorkspace_" + modelData.workspace_id
                            Layout.fillWidth: true
                            Layout.preferredHeight: 72
                            highlighted: modelData.workspace_id === workspaceCore.selectedId
                            contentItem: ColumnLayout {
                                spacing: 4
                                Label {
                                    text: modelData.name
                                    color: parent.parent.highlighted ? Theme.Palette.cardAccentInk : Theme.Palette.textPrimary
                                    font.pixelSize: 12
                                    font.weight: Font.DemiBold
                                    wrapMode: Text.Wrap
                                    elide: Text.ElideRight
                                    Layout.fillWidth: true
                                }
                                Label {
                                    text: "v" + modelData.version + " · ID " + modelData.workspace_id
                                    color: Theme.Palette.dataSecondary
                                    font.pixelSize: 9
                                    elide: Text.ElideMiddle
                                    Layout.fillWidth: true
                                }
                            }
                            onClicked: workspaceCore.selectWorkspace(modelData.workspace_id)
                        }
                    }

                    Label {
                        visible: workspaceCore.workspaces.length === 0
                        text: "隔离数据库中没有工作空间。"
                        color: Theme.Palette.textMuted
                        font.pixelSize: 12
                        Layout.fillWidth: true
                    }

                    Button {
                        objectName: "refreshCoreWorkspaces"
                        text: "刷新列表"
                        onClicked: workspaceCore.refreshWorkspaces()
                    }
                }

                ColumnLayout {
                    Layout.fillWidth: true
                    Layout.alignment: Qt.AlignTop
                    Layout.preferredWidth: coreGrid.columns === 2 ? Math.max(420, coreGrid.width - 335) : coreGrid.width
                    spacing: 15

                    SectionCard {
                        objectName: "coreWorkspaceEditorCard"
                        Layout.fillWidth: true
                        title: "2 · 编辑配置"
                        subtitle: workspaceCore.selectedId.length > 0
                            ? "已保存版本 v" + workspaceCore.version + "；保存前会原子校验稳定 ID 与版本。"
                            : "请先从左侧选择工作空间。"

                        RowLayout {
                            Layout.fillWidth: true
                            Label { text: "草稿状态"; color: Theme.Palette.textMuted; font.pixelSize: 11 }
                            Item { Layout.fillWidth: true }
                            Label {
                                objectName: "coreDirtyState"
                                text: workspaceCore.stale ? "版本冲突，草稿保留"
                                    : workspaceCore.dirty ? "草稿未保存" : "与已保存版本一致"
                                color: (workspaceCore.dirty || workspaceCore.stale)
                                    ? Theme.Palette.warningStatus : Theme.Palette.successText
                                font.pixelSize: 11
                                font.weight: Font.DemiBold
                            }
                        }

                        Label { text: "名称"; color: Theme.Palette.textBody; font.pixelSize: 11 }
                        TextField {
                            objectName: "coreWorkspaceNameInput"
                            Layout.fillWidth: true
                            enabled: workspaceCore.selectedId.length > 0
                                && workspaceCore.selectedEnabled
                            text: workspaceCore.draftName
                            selectByMouse: true
                            onTextEdited: workspaceCore.editName(text)
                        }

                        Label { text: "说明"; color: Theme.Palette.textBody; font.pixelSize: 11 }
                        TextField {
                            objectName: "coreWorkspaceDescriptionInput"
                            Layout.fillWidth: true
                            enabled: workspaceCore.selectedId.length > 0
                                && workspaceCore.selectedEnabled
                            text: workspaceCore.draftDescription
                            selectByMouse: true
                            onTextEdited: workspaceCore.editDescription(text)
                        }

                        Label {
                            text: "已登记目标（只读）"
                            color: Theme.Palette.textBody
                            font.pixelSize: 11
                        }
                        Repeater {
                            model: workspaceCore.items
                            delegate: Rectangle {
                                required property var modelData
                                Layout.fillWidth: true
                                implicitHeight: coreTargetLabel.implicitHeight + 18
                                radius: 8
                                color: Theme.Palette.surfaceSoft
                                border.color: Theme.Palette.borderSubtle
                                Label {
                                    id: coreTargetLabel
                                    objectName: "coreTarget_" + modelData.target_type + "_" + modelData.target_id
                                    anchors.fill: parent
                                    anchors.margins: 9
                                    text: modelData.display_name + " · " + modelData.target_type
                                        + " #" + modelData.target_id + " · "
                                        + (modelData.state === "available" ? "可用"
                                            : modelData.state === "missing" ? "缺失" : "已停用")
                                    color: Theme.Palette.dataSoft
                                    font.pixelSize: 10
                                    wrapMode: Text.Wrap
                                    verticalAlignment: Text.AlignVCenter
                                }
                            }
                        }
                        Label {
                            visible: workspaceCore.items.length === 0
                            text: "没有已登记目标；本批不新增或启动目标。"
                            color: Theme.Palette.textSubtle
                            font.pixelSize: 10
                            wrapMode: Text.Wrap
                            Layout.fillWidth: true
                        }

                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 8
                            Button {
                                objectName: "saveCoreWorkspace"
                                text: "保存并重新读取"
                                highlighted: true
                                enabled: workspaceCore.selectedEnabled && !workspaceCore.stale
                                onClicked: workspaceCore.saveWorkspace()
                            }
                            Button {
                                objectName: "reloadCoreWorkspace"
                                text: "重新读取"
                                enabled: workspaceCore.selectedId.length > 0
                                onClicked: {
                                    if (workspaceCore.dirty)
                                        confirmDiscardDialog.open()
                                    else
                                        workspaceCore.reloadSelected()
                                }
                            }
                        }
                    }

                    StatusNotice {
                        objectName: "coreWorkspaceStatus"
                        Layout.fillWidth: true
                        warning: workspaceCore.dirty || workspaceCore.stale
                        text: workspaceCore.status
                    }
                }
            }
        }
    }

    Dialog {
        id: confirmDiscardDialog
        objectName: "confirmCoreDiscardDialog"
        title: "丢弃未保存草稿？"
        modal: true
        Label {
            text: "重新读取会丢弃当前名称或说明草稿。确认后才会读取数据库版本。"
            wrapMode: Text.Wrap
            width: 360
        }
        footer: RowLayout {
            spacing: 8
            Item { Layout.fillWidth: true }
            Button {
                text: "保留草稿"
                onClicked: confirmDiscardDialog.close()
            }
            Button {
                text: "丢弃并重新读取"
                highlighted: true
                onClicked: {
                    workspaceCore.discardAndReload()
                    confirmDiscardDialog.close()
                }
            }
        }
    }
}
