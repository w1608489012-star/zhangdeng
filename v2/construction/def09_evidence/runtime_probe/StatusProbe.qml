import QtQuick
import QtQuick.Controls
import "../../../app/qml/pages" as Pages
import "../../../app/qml/pages/FeatureCatalog.js" as FeatureCatalog
ApplicationWindow {
    id: window
    width: 1366
    height: 768
    visible: true
    Pages.AllFeaturesPage { id: page; anchors.fill: parent }
    Component.onCompleted: Qt.callLater(function() {
        var items = {}
        for (var g = 0; g < FeatureCatalog.groups.length; ++g)
            for (var i = 0; i < FeatureCatalog.groups[g].items.length; ++i) {
                var item = FeatureCatalog.groups[g].items[i]
                items[item.id] = item
            }
        var expected = {}
        if (def09ProbeProfile === "nominal") {
            expected = {
                "home": "当前可用",
                "file-rename-preview": "安全复核中 · 保持锁定",
                "files": "需先授权",
                "workspace-clipboard": "部分可用 · 按对象与权限核验",
                "automation-rules": "状态待核验",
                "workspace-favorites": "服务失败",
                "settings-shortcut-editor": "服务失败",
                "skills-apps-tasks-apps": "当前可用",
                "workflow-approval-preview": "尚未接入",
                "running-windows": "待原生核验"
            }
        } else if (def09ProbeProfile === "service_failures") {
            expected = { "files": "服务失败", "diagnostics": "服务失败", "settings": "服务失败",
                         "running-windows": "状态待核验" }
        } else {
            expected = {
                "home": "演示模式",
                "quick-commands": "当前会话未连接",
                "workspace-clipboard": "演示模式",
                "personal-knowledge": "当前会话未连接",
                "files": "当前会话未连接",
                "skills-apps-tasks-apps": "当前会话未连接"
            }
        }
        var failures = 0
        function check(featureId, expectedValue, marker) {
            var actual = page.statusFor(items[featureId])
            def09ProbeRecorder.record("STATUS", marker + "/" + featureId, actual)
            if (actual !== expectedValue) {
                def09ProbeRecorder.record("MISMATCH", featureId,
                                          "expected=" + expectedValue + "; actual=" + actual)
                ++failures
            }
        }
        for (var id in expected)
            check(id, expected[id], def09ProbeProfile)
        var validStates = ["当前可用", "部分可用 · 按对象与权限核验", "需先授权",
                           "安全复核中 · 保持锁定", "尚未接入", "待原生核验",
                           "服务失败", "状态待核验", "演示模式", "当前会话未连接"]
        var validInternalStates = ["available", "partial", "authorization", "locked",
                                   "not_wired", "unverified", "failed", "unknown",
                                   "disconnected", "demo"]
        var featureCount = 0
        for (var g = 0; g < FeatureCatalog.groups.length; ++g) {
            for (var i = 0; i < FeatureCatalog.groups[g].items.length; ++i) {
                var feature = FeatureCatalog.groups[g].items[i]
                var state = page.featureState(feature)
                var status = page.statusFor(feature)
                ++featureCount
                if (validStates.indexOf(status) < 0 || validInternalStates.indexOf(state) < 0) {
                    def09ProbeRecorder.record("MISMATCH", feature.id,
                                              "invalid status=" + status)
                    ++failures
                }
                def09ProbeRecorder.record("MATRIX", feature.id,
                                          state + " | " + status + " | " + page.detailFor(feature))
            }
        }
        if (featureCount !== 43) {
            def09ProbeRecorder.record("MISMATCH", "catalog-count",
                                      "expected=43; actual=" + featureCount)
            ++failures
        }
        if (def09ProbeProfile === "nominal") {
            fileSearch.lifecycle = "failed"
            check("files", "服务失败", "runtime-change-failed")
            fileSearch.lifecycle = "idle"
            fileSearch.selectedSearchAuthorized = true
            check("files", "当前可用", "runtime-change-authorized")
            fileSearch.selectedSearchAuthorized = false
            check("files", "需先授权", "runtime-change-revoked")
            fileSearch.lifecycle = "unknown"
            check("files", "状态待核验", "runtime-change-unknown")
            fileSearch.lifecycle = "permission_denied"
            fileSearch.selectedSearchAuthorized = true
            check("files", "需先授权", "runtime-change-permission-denied")
            fileSearch.lifecycle = "idle"
            workspaceCore.stale = true
            check("workspace-clipboard", "状态待核验", "runtime-change-stale")
            workspaceCore.stale = false
            workspaceCore.managementUnresolved = true
            check("workspace-clipboard", "状态待核验", "runtime-change-management-unresolved")
            workspaceCore.managementUnresolved = false
            workspaceUserApplication.unresolved = true
            check("skills-apps-tasks-apps", "状态待核验", "runtime-change-unresolved")
            workspaceUserApplication.unresolved = false
            commandNav.catalogNotice = "catalog validation failed"
            check("quick-commands", "状态待核验", "runtime-change-catalog-error")
            commandNav.catalogNotice = ""
            check("quick-commands", "当前可用", "runtime-change-catalog-restored")
            applicationDirectLaunch.state = "failed"
            check("skills-apps-tasks", "服务失败", "runtime-change-app-launch-failed")
            applicationDirectLaunch.state = "idle"
            check("skills-apps-tasks", "部分可用 · 按对象与权限核验", "runtime-change-app-launch-restored")
            favoritesStore.statusCode = "path_unavailable"
            check("workspace-favorites", "部分可用 · 按对象与权限核验", "runtime-change-favorites-path")
            favoritesStore.statusCode = "loaded"
            check("workspace-favorites", "当前可用", "runtime-change-favorites-loaded")
            personalKnowledge.indexStatus = {"state":"first_layer_only", "bodyAuthorized":false}
            check("personal-knowledge-index", "需先授权", "runtime-change-index-body-consent")
            personalKnowledge.indexStatus = {"state":"ready", "bodyAuthorized":true}
            check("personal-knowledge-index", "部分可用 · 按对象与权限核验", "runtime-change-index-authorized")
            shell.sessionMode = "unexpected_mode"
            check("navigation", "状态待核验", "runtime-change-unknown-session-mode")
            shell.sessionMode = "product"
            check("navigation", "当前可用", "runtime-change-session-restored")
        }
        def09ProbeRecorder.record("RESULT", def09ProbeProfile,
                                  (failures === 0 ? "PASS" : "FAIL") + "; cases="
                                  + (Object.keys(expected).length
                                     + (def09ProbeProfile === "nominal" ? 18 : 0))
                                  + "; features=" + featureCount)
        Qt.exit(failures === 0 ? 0 : 1)
    })
}
