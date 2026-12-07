import QtQuick
import "../../../app/qml/pages" as Pages

Pages.AllFeaturesPage {
    id: probePage
    property string def13SkillState: probePage.featureState({
        id: "skills-apps-tasks-skills",
        label: "通用技能目录",
        route: "skills-catalog",
        capability: "skills-catalog",
        availability: "conditional"
    })
    property string def13SkillStatus: probePage.statusFor({
        id: "skills-apps-tasks-skills",
        label: "通用技能目录",
        route: "skills-catalog",
        capability: "skills-catalog",
        availability: "conditional"
    })
}
