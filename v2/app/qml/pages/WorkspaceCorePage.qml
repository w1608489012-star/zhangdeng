import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../theme" as Theme

Item {
    id: root
    objectName: "workspaceCorePage"
    Component.onDestruction: planPreview.leavePage()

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

                    SectionCard {
                        objectName: "workspacePlanCard"
                        Layout.fillWidth: true
                        title: "3 · 启动前计划预览"
                        subtitle: planPreview.hasPreview
                            ? planPreview.workspaceName + " · ID " + planPreview.workspaceIdShort
                                + " · 已保存 v" + planPreview.workspaceVersion
                            : "仅在用户显式点击后调用 V1 逐项预检。"

                        StatusNotice {
                            objectName: "planSideEffectNotice"
                            Layout.fillWidth: true
                            warning: true
                            text: planPreview.enabled
                                ? "生成预览会在隔离 SQLite 写入 task、run、逐项计划和权限审计；这不是无副作用查询。此处不会授权或执行。"
                                : "计划预览需显式运行 --dev-isolated-db --dev-plan-lab；默认模式不加载 V1 数据库。"
                        }

                        StatusNotice {
                            objectName: "planDraftExcludedNotice"
                            visible: planPreview.draftExcluded
                            Layout.fillWidth: true
                            warning: true
                            text: "未保存草稿不在计划中；本次预览只使用上方显示的已保存版本。"
                        }

                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 8
                            Button {
                                objectName: "generateLaunchPlan"
                                text: "生成启动前计划"
                                highlighted: true
                                enabled: planPreview.canGenerate
                                    && workspaceCore.selectedId.length > 0
                                    && workspaceCore.selectedEnabled
                                    && workspaceCore.items.length > 0
                                    && !workspaceCore.stale
                                onClicked: planPreview.generate()
                            }
                            Button {
                                objectName: "cancelLaunchPlan"
                                text: "取消计划并核查"
                                visible: planPreview.canCancel
                                enabled: planPreview.canCancel
                                onClicked: planPreview.cancelPlan()
                            }
                            Button {
                                objectName: "recheckLaunchPlan"
                                text: "复核计划状态"
                                visible: planPreview.canRecheck
                                enabled: planPreview.canRecheck
                                onClicked: planPreview.recheck()
                            }
                            Item { Layout.fillWidth: true }
                            Label {
                                objectName: "planExecutionDisabledNotice"
                                text: "CORE03 不接入执行"
                                color: Theme.Palette.warningStatus
                                font.pixelSize: 10
                                font.weight: Font.DemiBold
                            }
                        }

                        Label {
                            objectName: "planDeviceNotice"
                            visible: planPreview.hasPreview && planPreview.hasDeviceWarning
                            Layout.fillWidth: true
                            text: "V1 设备状态有提示；原始详情未显示。计划仍未授权、未执行。"
                            color: Theme.Palette.warningMuted
                            font.pixelSize: 10
                            wrapMode: Text.Wrap
                        }

                        Repeater {
                            model: planPreview.items
                            delegate: Rectangle {
                                required property var modelData
                                objectName: "planItem_" + modelData.order
                                Layout.fillWidth: true
                                implicitHeight: 68
                                radius: 9
                                color: Theme.Palette.surfaceSoft
                                border.color: modelData.state === "blocked" || modelData.state === "unknown"
                                    ? Theme.Palette.borderWarning : Theme.Palette.borderSubtle

                                ColumnLayout {
                                    anchors.fill: parent
                                    anchors.margins: 10
                                    spacing: 4
                                    RowLayout {
                                        Layout.fillWidth: true
                                        Label {
                                            text: modelData.order + " · " + modelData.display_name
                                            color: Theme.Palette.textPrimary
                                            font.pixelSize: 11
                                            font.weight: Font.DemiBold
                                            Layout.fillWidth: true
                                            elide: Text.ElideRight
                                        }
                                        Label {
                                            text: modelData.target_type
                                            color: Theme.Palette.dataSecondary
                                            font.pixelSize: 9
                                        }
                                        Label {
                                            objectName: "planItemState_" + modelData.order
                                            text: modelData.state
                                                + (modelData.result_category.length > 0
                                                    ? " · " + modelData.result_category : "")
                                            color: modelData.state === "ready"
                                                ? Theme.Palette.successText
                                                : modelData.state === "not_attempted"
                                                    ? Theme.Palette.textMuted
                                                    : Theme.Palette.warningStatus
                                            font.pixelSize: 9
                                            font.weight: Font.DemiBold
                                        }
                                    }
                                    Label {
                                        text: modelData.status_text
                                        color: Theme.Palette.textSubtle
                                        font.pixelSize: 9
                                        Layout.fillWidth: true
                                        wrapMode: Text.Wrap
                                    }
                                }
                            }
                        }

                        StatusNotice {
                            objectName: "planPreviewStatus"
                            Layout.fillWidth: true
                            warning: planPreview.lifecycle === "unknown"
                                || planPreview.lifecycle === "stale"
                            text: planPreview.status
                        }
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
