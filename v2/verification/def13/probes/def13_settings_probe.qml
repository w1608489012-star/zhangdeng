import QtQuick
import "../../../app/qml/pages" as Pages

Pages.SettingsPage {
    id: probePage
    property string def13FavoriteStatus: probePage.favoriteStatus()
    property string def13HistoryStatus: probePage.historyStatus()
    property string def13DiagnosticsStatus: probePage.diagnosticsStatus()
    property string def13FavoriteColor: String(probePage.favoriteStatusColor())
    property string def13DiagnosticsColor: String(probePage.diagnosticsStatusColor())
}
