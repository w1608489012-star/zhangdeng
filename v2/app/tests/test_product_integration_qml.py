"""Offscreen cross-mode and home/workspace continuity checks; not visible GUI UAT."""

import os
from datetime import datetime, timedelta
from pathlib import Path
import sys
import tempfile
import unittest
from uuid import UUID
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QObject, QCoreApplication, QEvent, QPoint, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402
from PySide6.QtQml import QQmlApplicationEngine  # noqa: E402
from PySide6.QtQuickControls2 import QQuickStyle  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

APP_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = APP_ROOT.parents[1]
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))
if str(REPOSITORY_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT / "src"))

from command_nav_bridge import CommandNavigationBridge  # noqa: E402
from file_search_bridge import FileSearchBridge  # noqa: E402
from file_rename_preview_bridge import FileRenamePreviewBridge  # noqa: E402
from file_task_history_bridge import FileTaskHistoryBridge  # noqa: E402
from plan_preview_bridge import PlanPreviewBridge  # noqa: E402
from shell_bridge import ShellBridge  # noqa: E402
from workspace_core_bridge import WorkspaceCoreBridge, create_isolated_bridge  # noqa: E402
from workspace_history_bridge import WorkspaceHistoryBridge  # noqa: E402
from domain.settings_preferences import PreferenceStore, SettingsPreferenceService  # noqa: E402


class ProductIntegrationQmlTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        QQuickStyle.setStyle("Basic")
        cls.app = QGuiApplication.instance() or QGuiApplication([])

    def setUp(self):
        self.session = None
        self.preference_temp = tempfile.TemporaryDirectory()
        self.preference_root = Path(self.preference_temp.name) / "shared-preferences"

    def tearDown(self):
        self._close_session()
        self.preference_temp.cleanup()

    def _close_session(self):
        if self.session is None:
            return
        session = self.session
        self.session = None
        if session["plan_adapter"] is not None:
            session["plan_adapter"].shutdown()
        session["window"].close()
        QCoreApplication.processEvents()
        session["engine"].clearComponentCache()
        session["engine"].deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        QCoreApplication.processEvents()
        session["core"].close()
        if session["temporary"] is not None:
            session["temporary"].cleanup()

    def start_session(self, mode, *, select_workspace=True, file_enabled=False):
        self._close_session()
        temporary = None
        core = WorkspaceCoreBridge()
        plan_adapter = None
        history_adapter = None
        coordinator = None
        navigator = None
        if mode != "demo":
            core = create_isolated_bridge(
                REPOSITORY_ROOT, include_plan_fixture=(mode == "isolated_planlab"),
            )
            if mode == "isolated_workspace" and select_workspace:
                self.assertTrue(core.editor.select_workspace(core.editor.workspaces[0].workspace_id))

            history_bridge = WorkspaceHistoryBridge()
            plan_bridge = PlanPreviewBridge()
            if mode == "isolated_planlab":
                from domain.plan_preview import PlanPreviewAdapter
                from domain.workspace_history import WorkspaceHistoryAdapter
                from domain.command_navigation import CommandNavigation
                from super_brain.quick_commands import QuickCommandService

                service = core.editor.repository.workspace_service
                plan_adapter = PlanPreviewAdapter(service, core.editor.repository, core.editor)
                history_adapter = WorkspaceHistoryAdapter(core.tasks.store)
                history_bridge = WorkspaceHistoryBridge(history_adapter)
                plan_bridge = PlanPreviewBridge(plan_adapter)
                from domain.workspace_coordination import WorkspaceCoordinator

                coordinator = WorkspaceCoordinator(
                    core.editor, plan_adapter, history_bridge,
                    plan_view_changed=plan_bridge.notify_changed,
                )
                core.set_coordinator(coordinator)
                plan_bridge.set_coordinator(coordinator)
                navigator = CommandNavigation(
                    QuickCommandService(core.tasks), core.editor.repository, core.editor,
                    workspace_coordinator=coordinator,
                )
            else:
                from domain.command_navigation import CommandNavigation
                from super_brain.quick_commands import QuickCommandService

                navigator = CommandNavigation(
                    QuickCommandService(core.tasks), core.editor.repository, core.editor,
                )
        else:
            history_bridge = WorkspaceHistoryBridge()
            plan_bridge = PlanPreviewBridge()

        try:
            shell = ShellBridge(session_mode=mode)
        except TypeError:
            # Let the baseline app load so the RED reflects missing mode-aware UI,
            # while keeping the synthetic V1 store and QML harness alive.
            shell = ShellBridge()
        command_bridge = CommandNavigationBridge(navigator, core, shell)
        preferences = SettingsPreferenceService(
            PreferenceStore(root_dir=self.preference_root)
        )
        file_bridge = FileSearchBridge(object() if file_enabled else None)
        file_rename_bridge = FileRenamePreviewBridge(None, file_bridge, shell)
        file_history_bridge = FileTaskHistoryBridge(None, file_bridge)
        engine = QQmlApplicationEngine()
        warnings = []
        engine.warnings.connect(
            lambda messages: warnings.extend(message.toString() for message in messages)
        )
        engine.rootContext().setContextProperty("preferences", preferences)
        engine.rootContext().setContextProperty("shell", shell)
        engine.rootContext().setContextProperty("workspaceCore", core)
        engine.rootContext().setContextProperty("commandNav", command_bridge)
        engine.rootContext().setContextProperty("planPreview", plan_bridge)
        engine.rootContext().setContextProperty("workspaceHistory", history_bridge)
        engine.rootContext().setContextProperty("fileSearch", file_bridge)
        engine.rootContext().setContextProperty("fileRenamePreview", file_rename_bridge)
        engine.rootContext().setContextProperty("fileTaskHistory", file_history_bridge)
        engine.addImportPath(str(APP_ROOT / "qml"))
        engine.load((APP_ROOT / "qml" / "App.qml").as_uri())
        self.assertEqual(warnings, [], "QML warnings: " + " | ".join(warnings))
        self.assertTrue(engine.rootObjects(), "App.qml did not create a QQuickWindow")
        window = engine.rootObjects()[0]
        window.show()
        QCoreApplication.processEvents()
        QTest.qWait(35)
        self.session = {
            "temporary": temporary, "core": core, "plan_adapter": plan_adapter,
            "history_adapter": history_adapter, "history": history_bridge,
            "plan": plan_bridge, "shell": shell, "command": command_bridge,
            "navigator": navigator, "engine": engine, "window": window,
            "warnings": warnings,
            "preferences": preferences,
            "file_bridge": file_bridge,
            "file_rename_bridge": file_rename_bridge,
            "file_history_bridge": file_history_bridge,
        }
        return self.session

    def test_settings_status_uses_mode_and_connected_service_state(self):
        for mode, file_enabled in (
            ("demo", False),
            ("isolated_workspace", False),
            ("isolated_planlab", False),
            ("isolated_filelab", True),
        ):
            with self.subTest(mode=mode):
                session = self.start_session(mode, file_enabled=file_enabled)
                self.navigate("settings")
                QCoreApplication.processEvents()
                self.assertIn(mode, session["shell"].sessionMode)
                self.assertEqual(
                    self.find("settingsPage").property("categoryCount"), 6
                )
                workspace_status = self.find("settingsWorkspaceStatus").property("statusText")
                plan_status = self.find("settingsPlanStatus").property("statusText")
                file_status = self.find("settingsFileStatus").property("statusText")
                if mode == "demo":
                    self.assertIn("默认演示模式", workspace_status)
                    self.assertIn("尚未接入", plan_status)
                elif mode == "isolated_workspace":
                    self.assertIn("当前隔离会话可用", workspace_status)
                    self.assertIn("尚未接入", plan_status)
                elif mode == "isolated_planlab":
                    self.assertIn("当前启动前计划实验可用", plan_status)
                elif mode == "isolated_filelab":
                    self.assertIn("临时文件实验可用", file_status)

    def test_appearance_changes_and_reset_only_change_window_preferences(self):
        session = self.start_session("isolated_workspace")
        self.navigate("settings")
        QCoreApplication.processEvents()
        before_changes = session["core"].tasks.store.connection.total_changes
        color_before = session["window"].property("color")
        topbar_before = self.find("topBar").property("height")

        self.click("themeDarkButton")
        self.click("densityCompactButton")
        QCoreApplication.processEvents()
        QTest.qWait(25)
        self.assertNotEqual(session["window"].property("color"), color_before)
        self.assertLess(self.find("topBar").property("height"), topbar_before)
        self.assertEqual(
            session["core"].tasks.store.connection.total_changes, before_changes
        )

        self.click("restoreSettingsButton")
        self.click("cancelRestoreSettings")
        self.assertEqual(self.find("settingsPage").property("currentTheme"), "dark")
        self.assertEqual(self.find("settingsPage").property("currentDensity"), "compact")
        self.click("restoreSettingsButton")
        self.click("confirmRestoreSettings")
        QCoreApplication.processEvents()
        self.assertEqual(self.find("settingsPage").property("currentTheme"), "light")
        self.assertEqual(self.find("settingsPage").property("currentDensity"), "standard")
        self.assertEqual(
            session["core"].tasks.store.connection.total_changes, before_changes
        )

    def test_interface_preferences_are_shared_across_modes_without_business_writes(self):
        seed = SettingsPreferenceService(PreferenceStore(root_dir=self.preference_root))
        self.assertTrue(seed.setTheme("dark"))
        self.assertTrue(seed.setDensity("compact"))
        database_paths = []

        for mode, file_enabled in (
            ("demo", False),
            ("isolated_filelab", True),
            ("isolated_planlab", False),
        ):
            with self.subTest(mode=mode):
                session = self.start_session(mode, file_enabled=file_enabled)
                self.assertEqual(
                    (session["preferences"].theme, session["preferences"].density),
                    ("dark", "compact"),
                )
                self.navigate("settings")
                if mode != "demo":
                    database_paths.append(session["core"].isolated_database_path)
                    before_changes = session["core"].tasks.store.connection.total_changes
                    self.click("themeLightButton")
                    self.click("themeDarkButton")
                    self.click("densityStandardButton")
                    self.click("densityCompactButton")
                    self.assertEqual(
                        session["core"].tasks.store.connection.total_changes,
                        before_changes,
                    )

        self.assertEqual(len(set(database_paths)), 2)
        reloaded = SettingsPreferenceService(PreferenceStore(root_dir=self.preference_root))
        self.assertEqual((reloaded.theme, reloaded.density), ("dark", "compact"))

    def test_settings_navigation_keeps_dirty_draft_and_safely_cancels_pending_plan(self):
        session = self.start_session("isolated_planlab")
        self.navigate("workspace")
        original_id = session["core"].selectedId
        session["core"].editName("留在当前会话的未保存草稿")
        self.click("nav_settings")
        QCoreApplication.processEvents()
        self.assertEqual(session["shell"].currentPage, "settings")
        self.assertTrue(session["core"].dirty)
        self.assertEqual(session["core"].draftName, "留在当前会话的未保存草稿")
        self.click("nav_workspace")
        QCoreApplication.processEvents()
        self.assertEqual(session["shell"].currentPage, "workspace")
        self.assertEqual(session["core"].selectedId, original_id)
        self.assertEqual(session["core"].draftName, "留在当前会话的未保存草稿")

        session = self.start_session("isolated_planlab")
        self.navigate("workspace")
        plan_workspace_id = session["core"].selectedId
        self.find("generateLaunchPlan").click()
        QCoreApplication.processEvents()
        QTest.qWait(25)
        self.assertEqual(session["plan"].lifecycle, "awaiting_authorization")
        self.click("nav_settings")
        QCoreApplication.processEvents()
        QTest.qWait(25)
        self.assertEqual(session["shell"].currentPage, "settings")
        self.assertEqual(session["plan"].lifecycle, "cancelled")
        self.assertEqual(len(session["history"].runs), 1)
        self.assertEqual(session["core"].selectedId, plan_workspace_id)
        self.click("nav_workspace")
        QTest.qWait(35)
        self.assertEqual(session["shell"].currentPage, "workspace")
        self.assertEqual(session["plan"].lifecycle, "cancelled")
        self.assertEqual(session["history"].runs[0]["run_state"], "cancelled")

    def test_file_home_entry_reflects_explicit_mode_and_enabled_service(self):
        for mode, enabled, expected in (
            ("demo", False, "尚未接入"),
            ("isolated_workspace", False, "尚未接入"),
            ("isolated_planlab", False, "尚未接入"),
            ("isolated_filelab", False, "尚未接入"),
            ("isolated_filelab", True, "本次临时实验可用"),
            ("demo", True, "尚未接入"),
        ):
            with self.subTest(mode=mode, enabled=enabled):
                self.start_session(mode, file_enabled=enabled)
                self.assertEqual(self.find("quick_note_files").property("text"), expected)

    def find(self, name):
        item = self.session["window"].findChild(QObject, name)
        if item is None:
            stack = [self.session["window"].contentItem()]
            while stack and item is None:
                candidate = stack.pop()
                if candidate.objectName() == name:
                    item = candidate
                    break
                stack.extend(candidate.childItems())
        self.assertIsNotNone(item, f"QML object not found: {name}")
        return item

    def click(self, name):
        item = self.find(name)
        point = item.mapToScene(QPointF(item.width() / 2, item.height() / 2))
        QTest.mouseClick(
            self.session["window"], Qt.LeftButton, Qt.NoModifier,
            QPoint(round(point.x()), round(point.y())),
        )
        QCoreApplication.processEvents()
        QTest.qWait(25)

    def navigate(self, route):
        self.session["shell"].navigate(route)
        QCoreApplication.processEvents()
        QTest.qWait(35)

    def test_all_three_modes_are_consistent_on_home_and_sidebar(self):
        cases = (
            ("demo", "演示数据", "合成示例", "仅保存在内存"),
            ("isolated_workspace", "临时测试数据", "临时测试数据库", "保存会写入本次会话"),
            ("isolated_planlab", "启动前计划实验", "临时测试数据库", "显式生成或取消计划会写入任务、计划"),
        )
        for mode, label, notice_phrase, effect_phrase in cases:
            with self.subTest(mode=mode):
                self.start_session(mode)
                self.assertEqual(self.find("homeSessionMode").property("text"), label)
                self.assertEqual(self.find("sidebarSessionMode").property("text"), label)
                notice = self.find("homeSessionNotice").property("text")
                self.assertIn(notice_phrase, notice)
                self.assertIn(effect_phrase, notice)
                self.assertNotIn("不会写入数据库", notice)
                self.assertIn("授权", notice)
                self.assertIn("执行", notice)
                self.assertNotIn("--dev-", notice)
                self.assertNotIn("--dev-", self.find("sidebarSessionNotice").property("text"))

    def test_home_uses_saved_version_draft_and_continue_without_database_writes(self):
        session = self.start_session("isolated_workspace")
        core = session["core"]
        saved_name = core.savedName
        selected_id = core.selectedId
        core.editName("尚未保存的合成草稿")
        before = core.tasks.store.connection.total_changes
        summary = self.find("homeWorkspaceSummary").property("text")
        self.assertIn(saved_name, summary)
        self.assertIn("v1", summary)
        self.assertIn("草稿未保存", summary)
        self.assertIn(selected_id[:8], summary)
        self.click("homeContinueWorkspace")
        self.assertEqual(session["shell"].currentPage, "workspace")
        self.assertEqual(core.selectedId, selected_id)
        self.assertEqual(core.draftName, "尚未保存的合成草稿")
        self.assertTrue(core.dirty)
        self.assertEqual(core.tasks.store.connection.total_changes, before)

    def test_home_handles_no_selection_disabled_and_path_like_name_without_invention(self):
        session = self.start_session("isolated_workspace", select_workspace=False)
        core = session["core"]
        # Model the legitimate empty-editor state independently from the
        # factory's seeded list so the home view cannot invent a selection.
        core.editor.selected_workspace_id = None
        core.editor.saved = None
        core.editor.draft_name = ""
        core.editor.draft_description = ""
        core.changed.emit()
        self.assertEqual(core.selectedId, "")
        self.assertIn("尚无可核实状态", self.find("homeWorkspaceSummary").property("text"))
        self.assertIn("尚未接入任务历史", self.find("homeTaskSummary").property("text"))

        service = core.editor.repository.workspace_service
        workspace_id = service.create_workspace(
            r"C:\Users\Private\合成名称", "Synthetic path-like workspace name", [],
        )
        service.set_workspace_enabled(workspace_id, False)
        self.assertTrue(core.editor.select_workspace(workspace_id))
        core.changed.emit()
        QCoreApplication.processEvents()
        summary = self.find("homeWorkspaceSummary").property("text")
        self.assertIn("合成名称", summary)
        self.assertIn("已停用", summary)
        self.assertNotIn("C:\\Users", summary)
        self.assertNotIn("Private", summary)
        self.assertIn(workspace_id[:8], summary)

    def test_home_preserves_a_conflict_with_an_external_saved_version(self):
        session = self.start_session("isolated_workspace")
        core = session["core"]
        workspace_id = core.selectedId
        original_saved_name = core.savedName
        core.editName("留在本地的合成草稿")

        service = core.editor.repository.workspace_service
        service.update_workspace(workspace_id, "外部合成更新", "合成版本二", [])
        core.selectWorkspace(workspace_id)
        QCoreApplication.processEvents()

        self.assertTrue(core.stale)
        self.assertTrue(core.dirty)
        self.assertEqual(core.draftName, "留在本地的合成草稿")
        summary = self.find("homeWorkspaceSummary").property("text")
        self.assertIn(original_saved_name, summary)
        self.assertIn("已保存版本 v1", summary)
        self.assertIn("版本冲突；草稿已保留", summary)
        self.assertNotIn("外部合成更新", summary)

    def test_home_keeps_same_named_workspaces_distinct_by_stable_id(self):
        session = self.start_session("isolated_workspace")
        core = session["core"]
        first_id = core.selectedId
        name = core.savedName
        service = core.editor.repository.workspace_service
        second_id = service.create_workspace(name, "A second synthetic workspace", [])

        self.assertTrue(core.editor.select_workspace(second_id))
        core.changed.emit()
        QCoreApplication.processEvents()

        summary = self.find("homeWorkspaceSummary").property("text")
        self.assertEqual(core.selectedId, second_id)
        self.assertIn(name, summary)
        self.assertIn(second_id[:8], summary)
        self.assertNotIn(first_id[:8], summary)

    def test_home_reports_deleted_workspace_and_keeps_its_draft(self):
        session = self.start_session("isolated_workspace")
        core = session["core"]
        workspace_id = core.selectedId
        core.editName("删除后仍保留的合成草稿")
        core.editor.repository.workspace_service.delete_workspace(workspace_id)
        core.refreshWorkspaces()
        QCoreApplication.processEvents()

        self.assertTrue(core.dirty)
        self.assertTrue(core.stale)
        self.assertEqual(core.draftName, "删除后仍保留的合成草稿")
        summary = self.find("homeWorkspaceSummary").property("text")
        self.assertIn("工作空间已删除", summary)
        self.assertIn("草稿仍保留", summary)

    def test_home_reports_workspace_read_failure_without_claiming_fresh_state(self):
        session = self.start_session("isolated_workspace")
        core = session["core"]
        with patch.object(core.editor.repository, "list_workspaces", side_effect=RuntimeError("synthetic read failure")):
            core.refreshWorkspaces()
        QCoreApplication.processEvents()

        summary = self.find("homeWorkspaceSummary").property("text")
        self.assertIn("读取失败", summary)
        self.assertIn("需核查", summary)

    def test_planlab_home_shows_cached_verified_cancel_and_unknown_honestly(self):
        session = self.start_session("isolated_planlab")
        core = session["core"]
        self.assertIn("暂无已读取记录", self.find("homeTaskSummary").property("text"))
        self.navigate("workspace")
        before_navigation = core.tasks.store.connection.total_changes
        self.assertEqual(session["plan"].lifecycle, "idle")
        self.assertEqual(core.tasks.store.connection.total_changes, before_navigation)

        self.find("generateLaunchPlan").click()
        QCoreApplication.processEvents()
        self.assertEqual(session["history"].runs[0]["run_state"], "awaiting_authorization")
        self.find("cancelLaunchPlan").click()
        QCoreApplication.processEvents()
        self.assertEqual(session["history"].runs[0]["run_state"], "cancelled")
        self.assertEqual(session["history"].runs[0]["consistency"], "detail_pending")
        self.navigate("home")
        summary = self.find("homeTaskSummary").property("text")
        self.assertIn("详情尚未完成核对", summary)
        self.assertNotIn("已核验取消", summary)

        self.navigate("workspace")
        self.session["history"].selectRunForWorkspace(0, core.selectedId)
        QCoreApplication.processEvents()
        self.assertEqual(session["history"].detailConsistency, "verified_cancelled")
        self.navigate("home")
        summary = self.find("homeTaskSummary").property("text")
        self.assertIn("已核验取消", summary)
        self.assertIn("不推断实际影响已撤销", summary)

        self.navigate("workspace")
        self.find("generateLaunchPlan").click()
        QCoreApplication.processEvents()
        service = core.editor.repository.workspace_service
        with patch.object(service, "cancel", side_effect=RuntimeError("synthetic cancellation uncertainty")):
            self.find("cancelLaunchPlan").click()
            QCoreApplication.processEvents()
        self.assertEqual(session["plan"].lifecycle, "unknown")
        self.navigate("home")
        summary = self.find("homeTaskSummary").property("text")
        self.assertIn("需核查", summary)
        self.assertNotIn("已核验取消", summary)

    def test_home_never_reuses_verified_detail_for_latest_run_with_same_short_id(self):
        session = self.start_session("isolated_planlab")
        core = session["core"]
        self.navigate("workspace")
        service = core.editor.repository.workspace_service
        base_items = [
            (item.target_type, item.target_id)
            for item in core.editor.saved.items
        ]
        workspace_a = "d00d0001-0000-4000-8000-000000000001"
        workspace_b = "d00d0001-0000-4000-8000-000000000002"
        with patch(
            "super_brain.automation.uuid.uuid4",
            side_effect=[UUID(workspace_a), UUID(workspace_b)],
        ):
            service.create_workspace("同前缀空间 A", "Owner A", base_items)
            service.create_workspace("同前缀空间 B", "Selected B", base_items)
        core.refreshWorkspaces()
        self.assertTrue(core.editor.select_workspace(workspace_a))
        core.changed.emit()
        QCoreApplication.processEvents()
        QTest.qWait(40)

        run_b = "e11ce001-0000-4000-8000-000000000002"
        task_b = "f11ce001-0000-4000-8000-000000000002"
        run_a = "e11ce001-0000-4000-8000-000000000001"
        task_a = "f11ce001-0000-4000-8000-000000000001"
        with patch(
            "super_brain.automation.uuid.uuid4",
            side_effect=[UUID(run_b), UUID(task_b)],
        ):
            self.find("generateLaunchPlan").click()
        self.find("cancelLaunchPlan").click()
        QCoreApplication.processEvents()
        self.find("selectHistoryRun_0").click()
        QCoreApplication.processEvents()
        self.assertEqual(session["history"].detailConsistency, "verified_cancelled")
        self.assertTrue(session["history"].detailIsLatestForCurrentWorkspace)

        with patch(
            "super_brain.automation.uuid.uuid4",
            side_effect=[UUID(run_a), UUID(task_a)],
        ):
            self.find("generateLaunchPlan").click()
        self.find("cancelLaunchPlan").click()
        QCoreApplication.processEvents()
        latest_timestamp = datetime.fromisoformat(
            core.tasks.store.workspace_run(run_b)["created_at_utc"]
        ) + timedelta(seconds=1)
        core.tasks.store.connection.execute(
            "UPDATE workspace_runs SET created_at_utc = ? WHERE run_id = ?",
            (latest_timestamp.isoformat(), run_a),
        )
        session["history"].refresh()
        QCoreApplication.processEvents()

        self.assertNotEqual(run_a, run_b)
        self.assertEqual(run_a[:8], run_b[:8])
        self.assertEqual(session["history"].adapter._entries[0]["run_id"], run_a)
        self.assertEqual(session["history"].adapter._detail_run_id, run_b)
        self.assertFalse(session["history"].detailIsLatestForCurrentWorkspace)
        self.assertEqual(session["history"].runs[0]["run_id_short"], run_a[:8])
        self.assertEqual(session["history"].detailRunIdShort, run_b[:8])
        self.assertEqual(session["history"].detailConsistency, "verified_cancelled")
        self.assertNotIn(run_a, repr(session["history"].runs))
        self.assertNotIn(task_a, repr(session["history"].runs))
        self.assertNotIn(run_b, repr(session["history"].detailStatus))
        self.assertEqual(session["plan"].workspaceIdShort, workspace_a[:8])
        self.assertEqual(core.selectedId, workspace_a)
        before_home = core.tasks.store.connection.total_changes
        self.navigate("home")
        summary = self.find("homeTaskSummary").property("text")

        self.assertNotIn("已核验取消", summary)
        self.assertIn("详情尚未完成核对", summary)
        self.assertEqual(core.tasks.store.connection.total_changes, before_home)

    def test_home_does_not_attribute_unknown_plan_to_workspace_with_same_short_id(self):
        session = self.start_session("isolated_planlab")
        core = session["core"]
        self.navigate("workspace")
        service = core.editor.repository.workspace_service
        base_items = [
            (item.target_type, item.target_id)
            for item in core.editor.saved.items
        ]
        workspace_a = "d00d0002-0000-4000-8000-000000000001"
        workspace_b = "d00d0002-0000-4000-8000-000000000002"
        with patch(
            "super_brain.automation.uuid.uuid4",
            side_effect=[UUID(workspace_a), UUID(workspace_b)],
        ):
            service.create_workspace("未知计划所属 A", "Owner A", base_items)
            service.create_workspace("当前空间 B", "Selected B", base_items)
        core.refreshWorkspaces()
        self.assertTrue(core.editor.select_workspace(workspace_a))
        core.changed.emit()
        QCoreApplication.processEvents()
        QTest.qWait(40)

        with patch.object(service, "cancel", side_effect=RuntimeError("synthetic cancellation uncertainty")):
            self.find("generateLaunchPlan").click()
            self.find("cancelLaunchPlan").click()
            QCoreApplication.processEvents()
        self.assertEqual(session["plan"].lifecycle, "unknown")
        self.assertTrue(session["plan"].belongsToSelectedWorkspace)
        self.assertFalse(core.coordinator.select_workspace(workspace_b))
        self.assertEqual(core.selectedId, workspace_a)

        # The coordinator rejection above remains in force; represent a stale
        # view only to verify that QML never associates A's unknown state with B.
        self.assertTrue(core.editor.select_workspace(workspace_b))
        core.changed.emit()
        self.assertFalse(session["plan"].belongsToSelectedWorkspace)
        QCoreApplication.processEvents()
        QTest.qWait(60)
        self.assertEqual(workspace_a[:8], workspace_b[:8])
        self.assertEqual(session["plan"].workspaceIdShort, workspace_b[:8])
        self.assertEqual(core.selectedId, workspace_b)
        before_home = core.tasks.store.connection.total_changes
        self.navigate("home")
        summary = self.find("homeTaskSummary").property("text")

        self.assertNotIn("当前计划状态未知", summary)
        self.assertNotIn("取消结果未通过核验", summary)
        self.assertEqual(core.tasks.store.connection.total_changes, before_home)

    def test_page_navigation_does_not_prepare_cancel_or_write_sqlite(self):
        session = self.start_session("isolated_planlab")
        core = session["core"]
        selected_id = core.selectedId
        service = core.editor.repository.workspace_service
        before = core.tasks.store.connection.total_changes
        with patch.object(service, "prepare_launch", side_effect=AssertionError("navigation must not prepare")) as prepare, \
             patch.object(service, "cancel", side_effect=AssertionError("navigation must not cancel")) as cancel:
            self.click("homeContinueWorkspace")
            self.navigate("home")
            self.click("homeContinueWorkspace")
            prepare.assert_not_called()
            cancel.assert_not_called()
        self.assertEqual(core.tasks.store.connection.total_changes, before)
        self.assertEqual(core.selectedId, selected_id)

    def test_workspace_page_uses_plain_language_and_keeps_safety_controls(self):
        session = self.start_session("isolated_planlab")
        self.navigate("workspace")
        subtitle = self.find("coreWorkspaceSubtitle").property("text")
        self.assertNotIn("WorkspaceService", subtitle)
        self.assertNotIn("CORE03", subtitle)
        self.assertNotIn("SQLite", subtitle)
        self.assertIn("临时测试数据", self.find("workspaceSessionNotice").property("text"))
        self.assertIn("写入任务、计划", self.find("planSideEffectNotice").property("text"))
        self.assertIn("授权", self.find("planSideEffectNotice").property("text"))
        self.assertIn("只读", self.find("historyReadOnlyNotice").property("text"))
        self.assertEqual(self.find("cancelLaunchPlan").property("text"), "取消计划并核查")
        self.assertTrue(self.find("confirmCoreDiscardDialog"))

        self.session["window"].resize(1366, 768)
        QCoreApplication.processEvents()
        QTest.qWait(40)
        self.assertEqual(self.session["window"].width(), 1366)
        self.assertEqual(self.session["window"].height(), 768)
        self.assertTrue(self.find("workspaceCoreScrollView").property("visible"))
        self.assertTrue(self.find("refreshWorkspaceHistory").property("visible"))

        self.session["window"].resize(900, 650)
        QCoreApplication.processEvents()
        QTest.qWait(40)
        self.assertEqual(self.session["window"].width(), 900)
        self.assertEqual(self.session["window"].height(), 650)
        self.assertTrue(self.find("workspaceCoreScrollView").property("visible"))
        self.assertTrue(self.find("refreshWorkspaceHistory").property("visible"))


if __name__ == "__main__":
    unittest.main()
