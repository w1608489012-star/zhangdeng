"""GUI-CLOSURE01 directory/navigation contract tests; offscreen only."""

from __future__ import annotations

import os
import hashlib
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QObject, Property, Signal, QCoreApplication, QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QQuickWindow
from PySide6.QtQuickControls2 import QQuickStyle

APP_ROOT = Path(__file__).resolve().parents[1]
QML_ROOT = APP_ROOT / "qml"
PAGE = QML_ROOT / "pages" / "AllFeaturesPage.qml"


class _Context(QObject):
    changed = Signal()

    def __init__(self, enabled: bool = False, session_mode: str = "demo"):
        super().__init__()
        self._enabled = enabled
        self._session_mode = session_mode
        self._device_summary = "设备状态未知"
        self._persistent_mode = False
        self._values = {}

    def set_enabled(self, value: bool):
        self._enabled = value
        self.changed.emit()

    def set_session_mode(self, value: str):
        self._session_mode = value
        self.changed.emit()

    def set_persistent_mode(self, value: bool):
        self._persistent_mode = value
        self.changed.emit()

    def set_values(self, **values):
        for key, value in values.items():
            if key == "deviceStatusSummary":
                self._device_summary = str(value)
            elif key == "enabled":
                self._enabled = bool(value)
            elif key == "sessionMode":
                self._session_mode = str(value)
            elif key == "persistentMode":
                self._persistent_mode = bool(value)
            else:
                self._values[key] = value
        self.changed.emit()

    @Property(bool, notify=changed)
    def enabled(self):
        return self._enabled

    @Property(str, notify=changed)
    def sessionMode(self):
        return self._session_mode

    @Property(str, notify=changed)
    def modeNotice(self):
        return "仅隔离界面测试"

    @Property(str, notify=changed)
    def modeLabel(self):
        return "演示数据"

    @Property(str, notify=changed)
    def deviceStatusSummary(self):
        return self._device_summary

    @Property(str, notify=changed)
    def currentPage(self):
        return "all"

    @Property(bool, notify=changed)
    def deviceEnabled(self):
        return self._enabled

    @Property(bool, notify=changed)
    def persistentMode(self):
        return self._persistent_mode

    @Property(str, notify=changed)
    def savedName(self):
        return str(self._values.get("savedName", ""))

    @Property(str, notify=changed)
    def homeRecentStatus(self):
        return str(self._values.get("homeRecentStatus", "无记录"))

    @Property(str, notify=changed)
    def homeDeviceStatus(self):
        return str(self._values.get("homeDeviceStatus", "未采样"))

    @Property(str, notify=changed)
    def homeRunStatus(self):
        return str(self._values.get("homeRunStatus", "无运行"))

    @Property(str, notify=changed)
    def deviceCpuText(self):
        return str(self._values.get("deviceCpuText", ""))

    @Property(str, notify=changed)
    def deviceMemoryText(self):
        return str(self._values.get("deviceMemoryText", ""))

    @Property(str, notify=changed)
    def deviceState(self):
        return str(self._values.get("deviceState", "idle"))

    @Property(int, notify=changed)
    def deviceSampleCount(self):
        return int(self._values.get("deviceSampleCount", 0))

    @Property(str, notify=changed)
    def selectedId(self):
        return str(self._values.get("selectedId", ""))

    @Property("QVariantList", notify=changed)
    def workspaces(self):
        return self._values.get("workspaces", [])

    @Property(bool, notify=changed)
    def stale(self):
        return bool(self._values.get("stale", False))

    @Property(bool, notify=changed)
    def dirty(self):
        return bool(self._values.get("dirty", False))

    @Property(str, notify=changed)
    def status(self):
        return str(self._values.get("status", ""))

    @Property(int, notify=changed)
    def version(self):
        return int(self._values.get("version", 0))

    @Property(bool, notify=changed)
    def selectedEnabled(self):
        return bool(self._values.get("selectedEnabled", False))

    @Property(str, notify=changed)
    def workspaceId(self):
        return str(self._values.get("workspaceId", ""))

    @Property("QVariantList", notify=changed)
    def runs(self):
        return self._values.get("runs", [])

    @Property(bool, notify=changed)
    def hasSelection(self):
        return bool(self._values.get("hasSelection", False))

    @Property(bool, notify=changed)
    def detailIsLatestForCurrentWorkspace(self):
        return bool(self._values.get("detailIsLatestForCurrentWorkspace", False))

    @Property(str, notify=changed)
    def detailConsistency(self):
        return str(self._values.get("detailConsistency", "unknown"))

    @Property(bool, notify=changed)
    def belongsToSelectedWorkspace(self):
        return bool(self._values.get("belongsToSelectedWorkspace", False))

    @Property(str, notify=changed)
    def lifecycle(self):
        return str(self._values.get("lifecycle", "none"))


class TestGuiClosure01:
    @classmethod
    def setup_class(cls):
        QQuickStyle.setStyle("Basic")
        cls.app = QGuiApplication.instance() or QGuiApplication([])

    def setup_method(self):
        self.engine = QQmlApplicationEngine()
        self.qml_warnings = []
        self.engine.warnings.connect(
            lambda warnings: self.qml_warnings.extend(warning.toString() for warning in warnings)
        )
        self.context = {
            "shell": _Context(False, "demo"),
            "workspaceCore": _Context(False),
            "planPreview": _Context(False),
            "fileSearch": _Context(False),
            "fileRenamePreview": _Context(False),
            "fileTaskHistory": _Context(False),
            "deviceCore04": _Context(False),
            "appCatalog": _Context(False),
            "windowSwitchLab": _Context(False),
            "personalKnowledge": _Context(False),
            "personalSkills": _Context(False),
        }
        for name, value in self.context.items():
            self.engine.rootContext().setContextProperty(name, value)
        self.engine.addImportPath(str(QML_ROOT))
        self.engine.load(QUrl.fromLocalFile(str(PAGE)))
        self.roots = self.engine.rootObjects()
        assert self.roots, "AllFeaturesPage must load in the reviewed offscreen Qt runtime"
        self.page = self.roots[0]
        self.window = QQuickWindow()
        self.window.setGeometry(0, 0, 900, 650)
        self.page.setParentItem(self.window.contentItem())
        self.page.setWidth(900)
        self.page.setHeight(650)
        self.window.show()
        QCoreApplication.processEvents()

    def teardown_method(self):
        self.window.close()
        QCoreApplication.processEvents()
        self.engine.clearComponentCache()
        self.engine.deleteLater()
        QCoreApplication.processEvents()

    def test_page_loads_without_qml_warnings(self):
        assert self.qml_warnings == []

    def test_reviewed_qml_sources_match_the_tested_ui_blobs(self):
        expected = {
            "pages/AllFeaturesPage.qml": "ab701f3163d094cf6ebcbe36fef8c1429cb64c4ccddd32f125b0b595cb2b122f",
            "pages/FeatureCatalog.js": "2e280ac67481ec36667ec9d848e14d37f1d63a04dc549d7471419f6e91cbf1ef",
            "pages/HomePage.qml": "e568ba11598c0c5edc6f9240f3f2ec0e8b8244575b3764ec31842b9e0f4c4564",
            # Pin the integrated shell with the Batch01 close guards; its
            # navigation and shortcut contracts are asserted below.
            "App.qml": "0efd74118c02cbcdba31983e1dbf16bccf8fd53e2a9366b2fc7d2da7f96133c7",
            "components/Sidebar.qml": "3464d01dd1066716265b613f780309872574b1fe3650a4fbd198efa389be0805",
        }
        for relative, digest in expected.items():
            path = QML_ROOT / relative
            assert hashlib.sha256(path.read_bytes()).hexdigest() == digest, relative

    def _named(self, prefix: str):
        result = []
        pending = [self.page]
        while pending:
            item = pending.pop()
            if str(item.objectName()).startswith(prefix):
                result.append(item)
            if hasattr(item, "childItems"):
                pending.extend(item.childItems())
        return result

    def _find(self, object_name: str):
        pending = [self.page]
        while pending:
            item = pending.pop()
            if str(item.objectName()) == object_name:
                return item
            if hasattr(item, "childItems"):
                pending.extend(item.childItems())
        return None

    def test_directory_renders_all_43_stable_responsibilities_once(self):
        ids = [
            "automation-rule-editor", "automation-rules", "automation-rules-activity",
            "automation-rules-runs", "automation-workspace-plan", "coordination",
            "device-profile", "device-trends", "diagnostics", "file-rename-preview",
            "file-task-details", "files", "health-question-confirmation", "health-records",
            "home", "insights", "navigation", "personal-knowledge",
            "personal-knowledge-index", "personal-skill-editor",
            "personal-skill-invocation-preview", "personal-skills", "proactive-coordination",
            "quick-commands", "quick-control", "running-windows",
            "running-windows-workspaces", "scenario-editor", "scenarios", "settings",
            "settings-shortcut-editor", "skills-apps-tasks", "skills-apps-tasks-apps",
            "skills-apps-tasks-skills", "skills-apps-tasks-tasks", "workflow",
            "workflow-approval-preview", "workflow-editor", "workspace-clipboard",
            "workspace-clipboard-text", "workspace-favorite-add", "workspace-favorites",
            "workspace-launch-preview",
        ]
        rows = self._named("featureRow_")
        rendered = [str(row.objectName()).removeprefix("featureRow_") for row in rows]
        assert len(rendered) == 43
        assert sorted(rendered) == sorted(ids)
        assert len(set(rendered)) == 43

    def test_directory_has_the_nine_task_groups(self):
        groups = self._named("featureGroup_")
        names = {str(group.objectName()) for group in groups}
        assert names == {
            "featureGroup_workbench", "featureGroup_workspace", "featureGroup_files",
            "featureGroup_devices", "featureGroup_apps_windows", "featureGroup_knowledge_skills",
            "featureGroup_automation_workflows", "featureGroup_coordination_suggestions",
            "featureGroup_settings_management",
        }
        expected_sizes = {
            "featureGroup_workbench": 4, "featureGroup_workspace": 5,
            "featureGroup_files": 3, "featureGroup_devices": 5,
            "featureGroup_apps_windows": 6, "featureGroup_knowledge_skills": 5,
            "featureGroup_automation_workflows": 8,
            "featureGroup_coordination_suggestions": 5,
            "featureGroup_settings_management": 2,
        }
        rows = self._named("featureRow_")
        for group_name, expected_count in expected_sizes.items():
            group = self._find(group_name)
            count = 0
            for row in rows:
                ancestor = row
                while ancestor is not None and ancestor != group:
                    ancestor = ancestor.parentItem()
                count += ancestor == group
            assert count == expected_count, group_name

    def test_isolated_capability_status_tracks_the_active_session(self):
        file_status = self._find("featureStatus_files")
        assert file_status is not None
        assert file_status.property("text") == "当前模式未启用"
        files_accessible = str(self._find("featureAction_files").property("accessibleLabel"))
        assert "不会读取正文或执行重命名" in files_accessible
        assert "缺失数据不会显示为成功或空结果" in files_accessible

        self.context["shell"].set_session_mode("isolated_filelab")
        self.context["fileSearch"].set_enabled(True)
        QCoreApplication.processEvents()
        assert file_status.property("text") == "结果待核对"
        rename_status = self._find("featureStatus_file-rename-preview")
        history_status = self._find("featureStatus_file-task-details")
        assert rename_status.property("text") == "暂未开放（安全复核中）"
        assert history_status.property("text") == "当前模式未启用"
        rename_accessible = str(self._find("featureAction_file-rename-preview").property("accessibleLabel"))
        assert "安全复核尚未完成，当前保持锁定" in rename_accessible
        self.context["fileRenamePreview"].set_enabled(True)
        self.context["fileTaskHistory"].set_enabled(True)
        QCoreApplication.processEvents()
        file_status = self._find("featureStatus_files")
        assert file_status.property("text") == "结果待核对"
        assert rename_status.property("text") == "暂未开放（安全复核中）"
        assert history_status.property("text") == "结果待核对"

    def test_unconnected_entries_show_status_without_claiming_a_route(self):
        assert self._find("featureAction_personal-skill-editor") is not None
        assert self._find("featureAction_files") is not None
        assert self._find("featureAction_workflow").property("text") == "打开页面"
        assert self._find("featureStatus_workflow").property("text") == "当前模式未启用"
        assert self._find("featureAction_workspace-clipboard-text") is not None

    def test_activation_uses_navigation_palette_or_status_without_side_effects(self):
        navigated = []
        skill_navigation = []
        command_opened = []
        self.page.openFeature.connect(navigated.append)
        self.page.openSkills.connect(lambda: skill_navigation.append("personal-skills"))
        self.page.openCommands.connect(lambda: command_opened.append(True))
        self.page.activateFeature({
            "id": "personal-skills", "label": "个人技能卡", "route": "personal-skills",
            "capability": "skills", "partial": True, "detail": "仅隔离实验",
        })
        assert navigated == ["personal-skills"]
        legacy_button = self._find("openPersonalSkills")
        assert legacy_button is not None
        legacy_button.click()
        QCoreApplication.processEvents()
        assert skill_navigation == ["personal-skills"]
        assert navigated == ["personal-skills"]
        self.page.activateFeature({
            "id": "quick-commands", "label": "快捷命令", "route": "commands",
            "capability": "", "partial": False, "detail": "Ctrl+K",
        })
        assert command_opened == [True]
        self.page.activateFeature({
            "id": "workflow", "label": "工作流中心", "route": "workflow-center",
            "capability": "", "partial": True, "detail": "仅草稿，不保存或运行",
        })
        assert navigated == ["personal-skills", "workflow-center"]
        assert "unavailableFeatureDialog.open()" in PAGE.read_text(encoding="utf-8")

    def test_command_directory_entry_uses_the_existing_palette_signal(self):
        source = PAGE.read_text(encoding="utf-8")
        assert "signal openCommands()" in source
        assert 'route === "commands"' in source
        assert "root.openCommands()" in source

    def test_navigation_is_routed_through_the_existing_shell_guard(self):
        app_qml = (QML_ROOT / "App.qml").read_text(encoding="utf-8")
        assert "onOpenFeature: function(route) { window.requestNavigate(route) }" in app_qml
        assert 'onOpenSkills: window.requestNavigate("personal-skills")' in app_qml
        assert "onOpenCommands: window.openCommandPalette()" in app_qml
        assert 'skillBridge.unresolved' in app_qml
        assert 'knowledgeBridge.dirty' in app_qml
        assert "preferences.openPaletteShortcutSequences" in app_qml
        assert 'preferences.openPaletteShortcutSequences : ["Ctrl+K"]' in app_qml
        assert 'preferences.closePaletteShortcut : "Escape"' in app_qml
        assert "context: Qt.ApplicationShortcut" in app_qml
        assert "onActivated: window.openCommandPalette()" in app_qml

    def test_sidebar_keeps_nested_feature_routes_under_their_parent_section(self):
        sidebar = (QML_ROOT / "components" / "Sidebar.qml").read_text(encoding="utf-8")
        assert "function sectionForPage(page)" in sidebar
        for page, section in (("workflow-center", "automation"), ("clipboard", "knowledge"),
                              ("running-windows", "all")):
            assert f'page === "{page}"' in sidebar or f'page === "{page}" ||' in sidebar
        assert 'ListElement { route: "home"; section: "home"; label: "工作台"' in sidebar
        assert 'ListElement { route: "workspace"; section: "workspace"; label: "工作空间"' in sidebar
        assert 'ListElement { route: "files"; section: "files"; label: "文件"' in sidebar
        assert 'ListElement { route: "automation"; section: "automation"; label: "自动化"' in sidebar
        assert 'ListElement { route: "personal-skills"; section: "knowledge"; label: "资料与技能"' in sidebar
        assert 'ListElement { route: "all"; section: "all"; label: "全部工具"' in sidebar
        assert 'objectName: "nav_settings"' in sidebar
        assert 'root.navigate("settings")' in sidebar

    def test_home_quick_entry_copy_is_derived_from_session_capabilities(self):
        home_qml = (QML_ROOT / "pages" / "HomePage.qml").read_text(encoding="utf-8")
        assert "function workspaceSummary()" in home_qml
        assert "function taskSummary()" in home_qml
        assert "workspaceCoreState.stale" in home_qml
        assert "workspaceHistoryState.enabled" in home_qml
        assert 'planPreviewState.lifecycle === "unknown"' in home_qml
        assert "当前计划状态未知，需核查" in home_qml
        assert 'text: "继续工作"' in home_qml
        assert 'title: "四次元口袋"' in home_qml
        assert 'objectName: "homePocketGrid"' in home_qml
        assert 'objectName: "homeFavorite_" + index' in home_qml
        assert "收藏服务未连接；没有显示虚构入口。" in home_qml

    def test_home_quick_entry_status_changes_with_experiment_bridges(self):
        engine = QQmlApplicationEngine()
        warnings = []
        engine.warnings.connect(
            lambda values: warnings.extend(warning.toString() for warning in values)
        )
        shell = _Context(False, "demo")
        shell.set_values(
            savedName="合成空间", homeRecentStatus="无记录", homeDeviceStatus="未采样",
            deviceStatusSummary="设备监测已开始", deviceSampleCount=1,
            deviceCpuText="合成测试", deviceMemoryText="合成测试", homeRunStatus="无运行",
            modeNotice="只读合成演示",
        )
        workspace = _Context(False)
        workspace.set_values(
            selectedId="", savedName="", workspaces=[], stale=False, dirty=False,
            status="", version=0, selectedEnabled=False,
        )
        history = _Context(False)
        history.set_values(
            workspaceId="", runs=[], status="", hasSelection=False,
            detailIsLatestForCurrentWorkspace=False, detailConsistency="unknown",
        )
        plan = _Context(False)
        plan.set_values(belongsToSelectedWorkspace=False, lifecycle="none")
        bridges = {
            "shell": shell, "workspaceCore": workspace, "workspaceHistory": history,
            "planPreview": plan, "fileSearch": _Context(False),
            "fileRenamePreview": _Context(False), "fileTaskHistory": _Context(False),
        }
        for name, bridge in bridges.items():
            engine.rootContext().setContextProperty(name, bridge)
        engine.load(QUrl.fromLocalFile(str(QML_ROOT / "pages" / "HomePage.qml")))
        roots = engine.rootObjects()
        assert roots
        page = roots[0]
        window = QQuickWindow()
        window.setGeometry(0, 0, 900, 650)
        page.setParentItem(window.contentItem())
        page.setWidth(900)
        page.setHeight(650)
        window.show()
        QCoreApplication.processEvents()
        try:
            assert warnings == []
            assert page.property("workspaceSummaryText") == "演示示例：合成空间 · 不代表已保存到用户数据。"
            assert page.property("taskSummaryText") == "演示示例：无记录（不是实际任务记录）。"
            shell.set_session_mode("isolated_filelab")
            bridges["fileSearch"].set_enabled(True)
            shell.set_session_mode("isolated_persistent_app_workspace")
            assert page.property("workspaceSummaryText") == "当前工作空间尚未接入；没有可核实状态。"
            workspace.set_enabled(True)
            workspace.set_values(selectedId="WS-001", savedName="合成空间", version=3,
                                 workspaces=[{"workspace_id": "WS-001"}], selectedEnabled=True, dirty=True)
            QCoreApplication.processEvents()
            assert "合成空间 · 编号 WS-001 · 已保存版本 v3 · 草稿未保存" == page.property("workspaceSummaryText")
            workspace.set_values(stale=True, status="工作空间版本已变化")
            QCoreApplication.processEvents()
            assert "版本冲突；草稿已保留" in page.property("workspaceSummaryText")
            workspace.set_values(stale=False, status="")
            QCoreApplication.processEvents()
            assert "草稿未保存" in page.property("workspaceSummaryText")
            assert "尚未接入任务历史" in page.property("taskSummaryText")
            history.set_enabled(True)
            history.set_values(workspaceId="WS-001", runs=[{"consistency": "unknown",
                               "run_state": "unknown", "task_state": "unknown"}], status="已读取",
                               hasSelection=False, detailIsLatestForCurrentWorkspace=False, detailConsistency="unknown")
            QCoreApplication.processEvents()
            assert "需核查" in page.property("taskSummaryText")
            plan.set_values(belongsToSelectedWorkspace=True, lifecycle="unknown")
            plan.set_enabled(True)
            QCoreApplication.processEvents()
            assert page.property("taskSummaryText") == "当前计划状态未知，需核查；取消结果未通过核验。"
            plan.set_values(belongsToSelectedWorkspace=False, lifecycle="none")
            plan.set_enabled(False)
            QCoreApplication.processEvents()
            assert page.property("taskSummaryText") == "最近一条任务记录需核查；没有确认其执行结果。"
        finally:
            window.close()
            engine.clearComponentCache()
            engine.deleteLater()
            QCoreApplication.processEvents()
