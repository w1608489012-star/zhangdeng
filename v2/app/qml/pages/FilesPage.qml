import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../theme" as Theme

Item {
    id: root
    objectName: "filesPage"

    ScrollView {
        id: scroll
        objectName: "fileSearchScrollView"
        anchors.fill: parent
        clip: true
        contentWidth: availableWidth
        ScrollBar.vertical.policy: ScrollBar.AsNeeded

        ColumnLayout {
            id: pageColumn
            objectName: "fileSearchPageColumn"
            width: scroll.availableWidth
            spacing: 14

            RowLayout {
                Layout.fillWidth: true
                Layout.leftMargin: 24
                Layout.rightMargin: 24
                Layout.topMargin: 20
                spacing: 12
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 4
                    Label {
                        text: "本地文件搜索"
                        color: Theme.Palette.textPrimary
                        font.pixelSize: 23
                        font.weight: Font.Bold
                    }
                    Label {
                        text: fileSearch.enabled
                            ? "只读取已授权合成目录中的文件名与基本信息。"
                            : "此模式尚未接入搜索；不会扫描任何目录。"
                        color: Theme.Palette.textMuted
                        font.pixelSize: 11
                        wrapMode: Text.Wrap
                        Layout.fillWidth: true
                    }
                }
                Rectangle {
                    radius: 9
                    color: Theme.Palette.surfaceWarning
                    implicitWidth: modeLabel.implicitWidth + 18
                    implicitHeight: modeLabel.implicitHeight + 12
                    Label {
                        id: modeLabel
                        anchors.centerIn: parent
                        text: fileSearch.enabled ? "临时文件搜索实验" : "功能演示"
                        color: Theme.Palette.warningMuted
                        font.pixelSize: 10
                    }
                }
            }

            StatusNotice {
                Layout.fillWidth: true
                Layout.leftMargin: 24
                Layout.rightMargin: 24
                text: fileSearch.enabled
                    ? "搜索只读取文件名和元数据，不读取正文，也不会修改文件。每次点击搜索或翻页都会在本次临时数据库中记录任务与权限审计。未开放重命名、打开文件或真实用户目录。"
                    : fileSearch.status
            }

            SectionCard {
                objectName: "fileSearchControls"
                Layout.fillWidth: true
                Layout.leftMargin: 24
                Layout.rightMargin: 24
                Layout.bottomMargin: 24
                title: "选择搜索范围"
                subtitle: fileSearch.enabled
                    ? "授权状态会在搜索前及扫描时再次核对。"
                    : "只有明确启用隔离实验后才会创建合成目录。"

                Label { text: "合成目录"; color: Theme.Palette.textBody; font.pixelSize: 11 }
                RowLayout {
                    Layout.fillWidth: true
                    ComboBox {
                        id: directorySelector
                        objectName: "fileSearchDirectorySelector"
                        Layout.fillWidth: true
                        enabled: fileSearch.enabled && !fileSearch.busy
                        model: fileSearch.directories
                        textRole: "label"
                        currentIndex: Math.max(0, fileSearch.selectedDirectoryIndex - 1)
                        delegate: ItemDelegate {
                            required property var modelData
                            required property int index
                            width: directorySelector.width
                            text: modelData.label + " · " + modelData.scope_label
                                + " · " + modelData.authorization_status
                            highlighted: directorySelector.highlightedIndex === index
                        }
                        onActivated: function(index) {
                            if (fileSearch.directories.length > index)
                                fileSearch.selectDirectory(fileSearch.directories[index].selection_index)
                        }
                    }
                    Button {
                        objectName: "fileSearchRefreshButton"
                        text: "刷新授权"
                        enabled: fileSearch.enabled && !fileSearch.busy
                        onClicked: fileSearch.refreshDirectories()
                    }
                }

                Label {
                    objectName: "fileSearchScopeNotice"
                    text: fileSearch.enabled
                        ? "范围：" + fileSearch.selectedAuthorizationStatus
                            + (fileSearch.selectedScope.length > 0 ? " · " + fileSearch.selectedScope : "")
                        : "默认模式没有连接文件目录服务。"
                    color: fileSearch.canSearch ? Theme.Palette.successText : Theme.Palette.warningText
                    font.pixelSize: 10
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }

                GridLayout {
                    Layout.fillWidth: true
                    columns: width >= 620 ? 2 : 1
                    columnSpacing: 12
                    rowSpacing: 8
                    Label { text: "文件名关键词（可留空）"; color: Theme.Palette.textBody; font.pixelSize: 11 }
                    Label { text: "扩展名（可选，逗号分隔）"; color: Theme.Palette.textBody; font.pixelSize: 11 }
                    TextField {
                        id: keywordInput
                        objectName: "fileSearchKeywordInput"
                        Layout.fillWidth: true
                        enabled: fileSearch.enabled && !fileSearch.busy
                        text: fileSearch.keyword
                        placeholderText: "例如：报告"
                        selectByMouse: true
                        onTextEdited: fileSearch.updateKeyword(text)
                        Keys.onReturnPressed: fileSearch.search()
                        Keys.onEnterPressed: fileSearch.search()
                    }
                    TextField {
                        id: extensionInput
                        objectName: "fileSearchExtensionInput"
                        Layout.fillWidth: true
                        enabled: fileSearch.enabled && !fileSearch.busy
                        text: fileSearch.extensionFilter
                        placeholderText: "例如：.txt,.md"
                        selectByMouse: true
                        onTextEdited: fileSearch.updateExtensionFilter(text)
                        Keys.onReturnPressed: fileSearch.search()
                        Keys.onEnterPressed: fileSearch.search()
                    }
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 9
                    Button {
                        objectName: "fileSearchButton"
                        text: fileSearch.busy ? "正在搜索…" : "搜索文件（只读）"
                        highlighted: true
                        enabled: fileSearch.canSearch
                        onClicked: fileSearch.search()
                    }
                    Button {
                        objectName: "fileSearchCancelButton"
                        text: "请求取消"
                        enabled: fileSearch.canCancel
                        onClicked: fileSearch.cancel()
                    }
                    Button {
                        objectName: "fileSearchPreviousPage"
                        text: "上一页"
                        enabled: fileSearch.canPreviousPage
                        onClicked: fileSearch.previousPage()
                    }
                    Button {
                        objectName: "fileSearchNextPage"
                        text: "下一页"
                        enabled: fileSearch.canNextPage
                        onClicked: fileSearch.nextPage()
                    }
                    Item { Layout.fillWidth: true }
                    Label {
                        objectName: "fileSearchPageLabel"
                        text: fileSearch.enabled && fileSearch.totalMatches > 0
                            ? "第 " + fileSearch.page + " 页 · 每页最多 " + fileSearch.pageSize + " 项"
                            : ""
                        color: Theme.Palette.textSubtle
                        font.pixelSize: 10
                    }
                }

                Label {
                    objectName: "fileSearchStatus"
                    text: fileSearch.status
                    color: fileSearch.lifecycle === "failed" || fileSearch.lifecycle === "permission_denied"
                        ? Theme.Palette.warningText : Theme.Palette.textMuted
                    font.pixelSize: 11
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }

                Label {
                    objectName: "fileSearchMetrics"
                    visible: fileSearch.totalMatches > 0 || fileSearch.scannedEntries > 0
                        || fileSearch.skippedLinks > 0 || fileSearch.errorCount > 0 || fileSearch.truncated
                    text: "匹配 " + fileSearch.totalMatches
                        + " · 扫描 " + fileSearch.scannedEntries
                        + " · 跳过链接 " + fileSearch.skippedLinks
                        + " · 受限项 " + fileSearch.errorCount
                        + (fileSearch.truncated ? " · 已达到扫描上限" : "")
                    color: Theme.Palette.dataSecondary
                    font.pixelSize: 10
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }

                Label {
                    visible: fileSearch.truncated
                    text: "扫描触及 V1 资源上限；上方匹配数仅适用于当前受限扫描。"
                    color: Theme.Palette.warningText
                    font.pixelSize: 10
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }
            }

            SectionCard {
                objectName: "fileSearchResultsCard"
                visible: fileSearch.enabled && (fileSearch.results.length > 0
                    || fileSearch.lifecycle === "completed")
                Layout.fillWidth: true
                Layout.leftMargin: 24
                Layout.rightMargin: 24
                Layout.bottomMargin: 24
                Layout.preferredHeight: fileSearch.results.length > 0 ? 450 : 190
                title: "搜索结果"
                subtitle: "只显示文件名和基本信息；不会打开或修改文件。"

                Label {
                    objectName: "fileSearchNoResults"
                    visible: fileSearch.results.length === 0
                    text: fileSearch.errorCount > 0 || fileSearch.truncated
                        ? "扫描受限；目前没有显示匹配项，不能确认未检查范围的结果。"
                        : "当前授权范围内没有匹配项；这不代表其它目录没有匹配。"
                    color: Theme.Palette.textSubtle
                    font.pixelSize: 11
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }

                ListView {
                    id: resultsView
                    objectName: "fileSearchResults"
                    Layout.fillWidth: true
                    Layout.preferredHeight: 300
                    height: 300
                    model: fileSearch.results
                    interactive: true
                    clip: true
                    spacing: 6
                    ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                    delegate: Rectangle {
                        required property var modelData
                        width: resultsView.width
                        implicitHeight: Math.max(58, resultColumn.implicitHeight + 18)
                        radius: 9
                        color: Theme.Palette.surfaceSoft
                        border.color: Theme.Palette.borderSubtle
                        ColumnLayout {
                            id: resultColumn
                            anchors.fill: parent
                            anchors.margins: 9
                            spacing: 3
                            Label {
                                text: modelData.name
                                color: Theme.Palette.textPrimary
                                font.pixelSize: 11
                                font.weight: Font.DemiBold
                                wrapMode: Text.Wrap
                                Layout.fillWidth: true
                            }
                            Label {
                                text: modelData.relative_path + " · " + modelData.extension
                                color: Theme.Palette.dataSecondary
                                font.pixelSize: 10
                                wrapMode: Text.Wrap
                                Layout.fillWidth: true
                            }
                            Label {
                                text: modelData.size_bytes + " 字节 · " + modelData.modified_at
                                color: Theme.Palette.textSubtle
                                font.pixelSize: 9
                                Layout.fillWidth: true
                            }
                        }
                    }
                }
            }
        }
    }
}
