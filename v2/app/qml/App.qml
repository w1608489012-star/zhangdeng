import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"
import "pages"
import "theme" as Theme

ApplicationWindow {
    id: window
    objectName: "appWindow"
    visible: true
    width: 1366
    height: 820
    minimumWidth: 900
    minimumHeight: 650
    title: "掌灯 V2 · UI施工候选"
    color: Theme.Palette.window
    font.family: "Microsoft YaHei"

    RowLayout {
        anchors.fill: parent
        spacing: 0
        Sidebar {
            objectName: "appSidebar"
            Layout.preferredWidth: window.width < 1050 ? 190 : 224
            Layout.fillHeight: true
            currentPage: shell.currentPage
            onNavigate: function(route) { shell.navigate(route) }
        }
        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 0
            TopBar { Layout.fillWidth: true }
            Loader {
                id: pageLoader
                objectName: "pageLoader"
                Layout.fillWidth: true
                Layout.fillHeight: true
                sourceComponent: {
                    if (shell.currentPage === "home") return homeComponent
                    if (shell.currentPage === "workspace") return workspaceComponent
                    if (shell.currentPage === "files") return filesComponent
                    if (shell.currentPage === "settings") return settingsComponent
                    if (shell.currentPage === "device") return deviceComponent
                    if (shell.currentPage === "apps") return appsComponent
                    return allComponent
                }
            }
        }
    }

    Component { id: homeComponent; HomePage { onNavigate: function(route) { shell.navigate(route) } } }
    Component {
        id: workspaceComponent
        Loader {
            sourceComponent: workspaceCore.enabled ? coreWorkspacePage : syntheticWorkspacePage
        }
    }
    Component { id: syntheticWorkspacePage; WorkspacePage {} }
    Component { id: coreWorkspacePage; WorkspaceCorePage {} }
    Component { id: filesComponent; FilesPage {} }
    Component { id: settingsComponent; SettingsPage {} }
    Component { id: deviceComponent; PlaceholderPage { pageTitle: "设备监测"; description: "设备采样与趋势记录目前未接入。" } }
    Component { id: appsComponent; PlaceholderPage { pageTitle: "应用与权限"; description: "应用登记与授权管理目前未接入。" } }
    Component { id: allComponent; PlaceholderPage { pageTitle: "全部功能"; description: "功能目录目前未接入。" } }
}
