import QtQuick
import "../../../app/qml/pages" as ProductPages

Item {
    id: root
    width: 900
    height: 650
    property var conditions: ({})
    readonly property string summary: conditionPage.scenarioConditionSummary(root.conditions)
    readonly property string arraySummary: conditionPage.scenarioConditionSummary([1, 2])
    readonly property string nullSummary: conditionPage.scenarioConditionSummary(null)

    ProductPages.CoordinationPage {
        id: conditionPage
        width: 900
        height: 650
    }
}
