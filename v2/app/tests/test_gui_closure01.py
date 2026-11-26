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
                self.changed.emit()
            else:
                self.setProperty(key, value)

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
            "pages/AllFeaturesPage.qml": "2ffe6baaad3616fd84b62c86a7cfd646ad71060932272f4f7913ca82eb8dbab6",
            "pages/FeatureCatalog.js": "f741554f7386662855b6b285e9f33c44a14513408bfe7df6cc42b6a2e120425e",
            "pages/HomePage.qml": "de090d5e06c4c152eac211b12abe703ea8b89dbbbb30e6e6d0242e816b2cc355",
            # App.qml has since gained the reviewed scenario/session wiring. Its
            # navigation and shortcut contracts are asserted below, while this
            # digest pins the current integrated shell source.
            "App.qml": "966ab8389bc919685536fe9acea09883ac564d29861d6f59145dea37d45172e7",
            "components/Sidebar.qml": "42e4083ffdfe260623c9e529e3cb5cf97e412e14f5d3a9620a97adcbeb3c9d81",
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
        assert "隔离实验" in str(file_status.property("text"))

        self.context["shell"].set_session_mode("isolated_filelab")
        self.context["fileSearch"].set_enabled(True)
        QCoreApplication.processEvents()
        assert "本次实验可用" in str(file_status.property("text"))
        rename_status = self._find("featureStatus_file-rename-preview")
        history_status = self._find("featureStatus_file-task-details")
        assert "隔离实验专用" in str(rename_status.property("text"))
        assert "隔离实验专用" in str(history_status.property("text"))
        self.context["fileRenamePreview"].set_enabled(True)
        self.context["fileTaskHistory"].set_enabled(True)
        QCoreApplication.processEvents()
        file_status = self._find("featureStatus_files")
        assert "本次实验可用" in str(file_status.property("text"))

    def test_unconnected_entries_show_status_without_claiming_a_route(self):
        assert self._find("featureAction_personal-skill-editor") is not None
        assert self._find("featureAction_files") is not None
        assert self._find("featureAction_workflow").property("text") == "打开页面"
        assert self._find("featureStatus_workflow").property("text") == "部分接入"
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
        assert 'preferences.openPaletteShortcut : "Ctrl+K"' in app_qml
        assert 'preferences.closePaletteShortcut : "Escape"' in app_qml
        assert "context: Qt.ApplicationShortcut" in app_qml
        assert "onActivated: window.openCommandPalette()" in app_qml

    def test_sidebar_keeps_nested_feature_routes_under_their_parent_section(self):
        sidebar = (QML_ROOT / "components" / "Sidebar.qml").read_text(encoding="utf-8")
        assert 'root.currentPage === "running-windows" ? "apps"' in sidebar
        assert 'function directoryRoute(route)' in sidebar
        assert '"personal-knowledge", "personal-skills", "automation", "workflow-center"' in sidebar
        assert 'objectName: "nav_all"' in sidebar
        assert 'root.navigate("all")' in sidebar

    def test_home_quick_entry_copy_is_derived_from_session_capabilities(self):
        home_qml = (QML_ROOT / "pages" / "HomePage.qml").read_text(encoding="utf-8")
        assert "function quickEntryNote(route)" in home_qml
        assert "fileSearch.enabled" in home_qml
        assert "shell.deviceEnabled" in home_qml
        assert "主题、密度与掌灯窗口快捷键可保存到 V2 专属偏好" in home_qml
        assert "不注册系统全局热键" in home_qml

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
            assert page.quickEntryNote("files") == "当前会话未接入文件搜索；打开页面可查看真实状态"
            shell.set_session_mode("isolated_filelab")
            bridges["fileSearch"].set_enabled(True)
            assert "只读搜索可用" in page.quickEntryNote("files")
            bridges["fileSearch"].set_persistent_mode(True)
            shell.set_session_mode("isolated_persistent_app_workspace")
            assert "持久化文件搜索已接入" in page.quickEntryNote("files")
            assert "重命名执行保持锁定" in page.quickEntryNote("files")
            assert page.quickEntryNote("settings").startswith("主题、密度与掌灯窗口快捷键可保存到 V2 专属偏好")
            assert "不注册系统全局热键" in page.quickEntryNote("settings")
            shell.set_enabled(True)
            assert page.quickEntryNote("device") == "设备监测已开始"
        finally:
            window.close()
            engine.clearComponentCache()
            engine.deleteLater()
            QCoreApplication.processEvents()
