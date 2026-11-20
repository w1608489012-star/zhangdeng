"""Offscreen QQuickWindow smoke; this is not visible GUI acceptance."""

import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

APP_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = APP_ROOT.parents[1]
for candidate in (APP_ROOT, REPOSITORY_ROOT / "src"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from PySide6.QtCore import QObject, QCoreApplication, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuickControls2 import QQuickStyle
from PySide6.QtTest import QTest

from shell_bridge import ShellBridge
from command_nav_bridge import CommandNavigationBridge
from plan_preview_bridge import PlanPreviewBridge
from workspace_history_bridge import WorkspaceHistoryBridge
from workspace_core_bridge import WorkspaceCoreBridge
from device_core04_bridge import DeviceCore04Bridge
from personal_knowledge_bridge import PersonalKnowledgeBridge
from domain.personal_knowledge_lab import PersonalKnowledgeLabAdapter
from super_brain.storage import LocalStore
from super_brain.tasking import TaskService


QML_FILE = APP_ROOT / "qml" / "App.qml"


class QmlShellSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        QQuickStyle.setStyle("Basic")
        cls.app = QGuiApplication.instance() or QGuiApplication([])

    def setUp(self):
        self.engine = QQmlApplicationEngine()
        self.qml_warnings = []
        self.engine.warnings.connect(
            lambda warnings: self.qml_warnings.extend(warning.toString() for warning in warnings)
        )
        self.bridge = ShellBridge()
        self.workspace_core = WorkspaceCoreBridge()
        self.command_nav = CommandNavigationBridge(
            workspace_core=self.workspace_core,
            shell=self.bridge,
        )
        self.plan_preview = PlanPreviewBridge()
        self.workspace_history = WorkspaceHistoryBridge()
        self.device_core04 = DeviceCore04Bridge(None)
        self.personal_knowledge = PersonalKnowledgeBridge(None)
        self._knowledge_fixture = None
        self.engine.rootContext().setContextProperty("shell", self.bridge)
        self.engine.rootContext().setContextProperty("workspaceCore", self.workspace_core)
        self.engine.rootContext().setContextProperty("commandNav", self.command_nav)
        self.engine.rootContext().setContextProperty("planPreview", self.plan_preview)
        self.engine.rootContext().setContextProperty("workspaceHistory", self.workspace_history)
        self.engine.rootContext().setContextProperty("deviceCore04", self.device_core04)
        self.engine.rootContext().setContextProperty("personalKnowledge", self.personal_knowledge)
        self.engine.addImportPath(str(APP_ROOT / "qml"))
        self.engine.load(QML_FILE.as_uri())
        self.assertTrue(
            self.engine.rootObjects(),
            "App.qml failed to create a QQuickWindow: " + " | ".join(self.qml_warnings),
        )
        self.window = self.engine.rootObjects()[0]
        self.window.show()
        self.window.requestActivate()
        self.window.raise_()
        QCoreApplication.processEvents()
        QTest.qWait(30)

    def tearDown(self):
        self.window.close()
        QCoreApplication.processEvents()
        self._cleanup_knowledge_fixture()
        self.engine.clearComponentCache()
        self.engine.deleteLater()
        self.workspace_core.close()
        self.device_core04.shutdown()
        self.personal_knowledge.close()
        QCoreApplication.processEvents()

    def _attach_knowledge_fixture(self):
        temporary = tempfile.TemporaryDirectory(prefix="knowledge-closure01-qml-")
        root = Path(temporary.name)
        main_path = root / "isolated-main.sqlite3"
        store = LocalStore(main_path)
        tasks = TaskService(store, sample_interval_seconds=5)
        adapter = PersonalKnowledgeLabAdapter.from_isolated_paths(root, main_path, tasks=tasks)
        adapter.attach_fixed_index_lab(tasks)
        self._knowledge_fixture = (temporary, store, tasks, adapter)
        self.personal_knowledge._adapter = adapter
        self.personal_knowledge.changed.emit()
        self.bridge.navigate("personal-knowledge")
        QCoreApplication.processEvents()
        tabs = self.find("knowledgeModeTabs")
        self.assertTrue(tabs.setProperty("currentIndex", 1))
        QCoreApplication.processEvents()
        QTest.qWait(30)
        self.assertTrue(adapter._index_view_active)
        return adapter

    def _cleanup_knowledge_fixture(self):
        fixture = self._knowledge_fixture
        if fixture is None:
            return
        temporary, store, _tasks, adapter = fixture
        future = adapter._index_future
        if future is not None:
            try:
                future.result(timeout=20)
            except BaseException:
                pass
            if adapter._index_busy:
                try:
                    adapter.finish_index_job(adapter._index_job_generation, future)
                except BaseException:
                    pass
        if adapter.unresolved:
            adapter._abandoned_for_close = True
        if not adapter._closed:
            adapter.close()
        self.personal_knowledge._adapter = None
        store.close()
        temporary.cleanup()
        self._knowledge_fixture = None

    def _click(self, object_name):
        item = self.find(object_name)
        self.assertTrue(item.property("enabled"), object_name + " must be enabled")
        item.click()
        QCoreApplication.processEvents()
        QTest.qWait(15)
        return item

    def _open_index_dialog(self, button_name):
        self._click(button_name)
        dialog = self.find("knowledgeIndexAuthorizationDialog")
        self.assertTrue(dialog.property("visible"))
        token = str(dialog.property("capturedToken"))
        self.assertTrue(token)
        return dialog, token

    def _confirm_index_dialog(self):
        self._click("confirmKnowledgeIndexAuthorization")
        QCoreApplication.processEvents()
        QTest.qWait(25)

    def _wait_index_idle(self, timeout_seconds=15):
        _temporary, _store, _tasks, adapter = self._knowledge_fixture
        deadline = time.monotonic() + timeout_seconds
        while adapter._index_busy and time.monotonic() < deadline:
            QCoreApplication.processEvents()
            pending = self.personal_knowledge._index_pending
            if pending is not None and pending[1].done():
                self.personal_knowledge._poll_search()
            QTest.qWait(10)
        QCoreApplication.processEvents()
        QTest.qWait(40)
        pending = self.personal_knowledge._index_pending
        if adapter._index_busy and pending is not None and pending[1].done():
            self.personal_knowledge._poll_search()
        self.assertFalse(
            adapter._index_busy,
            f"index job did not settle: kind={adapter._index_job_kind}, "
            f"future_done={bool(adapter._index_future and adapter._index_future.done())}, "
            f"timer_active={self.personal_knowledge._timer.isActive()}",
        )

    def _private_index_snapshot(self, directory_id):
        _temporary, _store, _tasks, adapter = self._knowledge_fixture
        connection = sqlite3.connect(adapter._database_path)
        try:
            consent = connection.execute(
                """SELECT state,consent_recursive,first_layer_audit_id
                   FROM directory_index_consents WHERE directory_id=?""",
                (directory_id,),
            ).fetchone()
            cache = connection.execute(
                """SELECT COUNT(*),SUM(CASE WHEN instr(relative_path,'/')>0
                               OR instr(relative_path,char(92))>0 THEN 1 ELSE 0 END)
                   FROM indexed_text_files WHERE directory_id=?""",
                (directory_id,),
            ).fetchone()
            return consent, int(cache[0] or 0), int(cache[1] or 0)
        finally:
            connection.close()

    def find(self, name):
        item = self.window.findChild(QObject, name)
        if item is None:
            stack = [self.window.contentItem()]
            while stack and item is None:
                candidate = stack.pop()
                if candidate.objectName() == name:
                    item = candidate
                    break
                stack.extend(candidate.childItems())
        self.assertIsNotNone(item, f"QML object not found: {name}")
        return item

    def test_real_qquick_window_and_all_research_pages_load(self):
        self.assertEqual(self.window.objectName(), "appWindow")
        for route, object_name in (
            ("home", "homePage"),
            ("workspace", "workspacePage"),
            ("files", "filesPage"),
            ("settings", "settingsPage"),
        ):
            self.bridge.navigate(route)
            QCoreApplication.processEvents()
            QTest.qWait(20)
            self.find(object_name)

    def test_only_one_navigation_item_is_selected(self):
        self.bridge.navigate("workspace")
        QCoreApplication.processEvents()
        selected = []
        for route in ("home", "device", "workspace", "files", "apps", "settings", "all"):
            item = self.find("nav_" + route)
            if item.property("highlighted"):
                selected.append(route)
        self.assertEqual(selected, ["workspace"])

    def test_running_window_route_loads_disabled_without_an_explicit_lab_bridge(self):
        self.bridge.navigate("running-windows")
        QCoreApplication.processEvents()
        self.find("runningWindowsPage")
        self.find("windowLabSafetyNotice")
        refresh = self.find("refreshSyntheticWindows")
        self.assertFalse(refresh.property("enabled"))
        selected = []
        for route in ("home", "device", "workspace", "files", "apps", "settings", "all"):
            item = self.find("nav_" + route)
            if item.property("highlighted"):
                selected.append(route)
        self.assertEqual(selected, ["apps"])

    def test_personal_knowledge_route_loads_confirmation_controls_without_lab_access(self):
        self.bridge.navigate("personal-knowledge")
        QCoreApplication.processEvents()
        QTest.qWait(20)
        self.find("personalKnowledgePage")
        self.find("knowledgeModeTabs")
        self.find("knowledgeIndexAuthorizationDialog")
        self.assertFalse(self.personal_knowledge.enabled)
        self.assertFalse(self.find("buildKnowledgeIndex").property("enabled"))

    def test_apps_page_exposes_second_level_running_window_entry(self):
        self.bridge.navigate("apps")
        QCoreApplication.processEvents()
        self.find("openRunningWindows").click()
        QCoreApplication.processEvents()
        self.find("runningWindowsPage")

    def test_device_self_check_panel_loads_but_stays_disabled_outside_device_lab(self):
        self.bridge.navigate("device")
        QCoreApplication.processEvents()
        self.find("deviceSelfCheckTab")
        sections = self.find("deviceSectionTabs")
        self.assertTrue(sections.setProperty("currentIndex", 3))
        QCoreApplication.processEvents()
        self.find("deviceSelfCheckPanel")
        run_button = self.find("runLocalDeviceDiagnostics")
        report_button = self.find("previewDeviceHealthReport")
        self.assertFalse(run_button.property("enabled"))
        self.assertFalse(report_button.property("enabled"))
        self.assertFalse(self.device_core04.enabled)

    def test_workspace_grid_adapts_at_design_window_sizes(self):
        self.bridge.navigate("workspace")
        QCoreApplication.processEvents()
        QTest.qWait(30)
        grid = self.find("workspaceGrid")
        self.window.resize(1366, 768)
        QCoreApplication.processEvents()
        QTest.qWait(30)
        self.assertEqual(self.window.width(), 1366)
        self.assertEqual(self.window.height(), 768)
        self.assertEqual(grid.property("columns"), 2)
        self.window.resize(900, 650)
        QCoreApplication.processEvents()
        QTest.qWait(50)
        self.assertEqual(self.window.width(), 900)
        self.assertEqual(self.window.height(), 650)
        self.assertEqual(grid.property("columns"), 1)

    def test_window_close_hides_application_window(self):
        self.window.close()
        QCoreApplication.processEvents()
        self.assertFalse(self.window.isVisible())

    def test_ctrl_k_in_default_mode_explains_isolation_requirement_without_catalog(self):
        QTest.keyClick(self.window, Qt.Key_K, Qt.ControlModifier)
        QCoreApplication.processEvents()
        self.assertTrue(self.command_nav.paletteOpen)
        self.assertFalse(self.command_nav.enabled)
        self.assertIn("演示模式", self.command_nav.status)
        self.assertFalse(self.find("commandSearchInput").property("enabled"))
        self.assertEqual(self.command_nav.results, [])
        QTest.keyClick(self.window, Qt.Key_Escape)
        QCoreApplication.processEvents()
        self.assertFalse(self.command_nav.paletteOpen)

    def test_bridge_preserves_dirty_draft_across_navigation_and_saved_preview(self):
        state = self.bridge.workspace
        saved_name = state.saved.name
        self.bridge.editName("T02 合成草稿")
        self.bridge.navigate("home")
        self.bridge.navigate("workspace")
        self.bridge.previewWorkspace()
        self.assertTrue(self.bridge.dirty)
        self.assertTrue(self.bridge.previewHasDirtyWarning)
        self.assertEqual(self.bridge.previewName, saved_name)

    def test_workspace_controls_and_state_bindings(self):
        self.window.resize(1366, 1000)
        self.bridge.navigate("workspace")
        QCoreApplication.processEvents()
        QTest.qWait(50)

        for control in (
            "workspaceNameInput",
            "workspaceDescriptionInput",
            "workspaceTarget_0",
            "workspaceTarget_1",
            "saveWorkspace",
            "previewSavedWorkspace",
            "dirtyState",
            "previewSavedName",
            "previewDirtyWarning",
            "workspaceStatus",
        ):
            self.find(control)

        previous_name = self.bridge.savedName
        revision = self.bridge.revision
        self.bridge.editName("SHELL01 draft")
        QCoreApplication.processEvents()
        QTest.qWait(20)
        self.assertEqual(self.find("workspaceNameInput").property("text"), "SHELL01 draft")
        self.assertEqual(self.bridge.workspaceName, "SHELL01 draft")
        self.assertTrue(self.bridge.dirty)
        self.assertEqual(self.find("dirtyState").property("text"), "草稿未保存")

        self.bridge.previewWorkspace()
        QCoreApplication.processEvents()
        self.assertEqual(self.bridge.previewName, previous_name)
        self.assertTrue(self.bridge.previewHasDirtyWarning)
        self.assertTrue(self.find("previewDirtyWarning").property("visible"))

        self.bridge.saveWorkspace()
        QCoreApplication.processEvents()
        self.assertEqual(self.bridge.savedName, "SHELL01 draft")
        self.assertFalse(self.bridge.dirty)
        self.assertEqual(self.bridge.revision, revision + 1)
        self.assertEqual(self.bridge.previewName, previous_name)

        self.bridge.previewWorkspace()
        QCoreApplication.processEvents()
        self.assertEqual(self.bridge.previewName, "SHELL01 draft")
        self.assertFalse(self.bridge.previewHasDirtyWarning)

    def test_closure01_qml_directory_scope_change_and_duplicate_are_verified(self):
        self.window.resize(1366, 1000)
        adapter = self._attach_knowledge_fixture()
        scope = self.find("knowledgeIndexRecursiveScope")
        self.assertTrue(scope.setProperty("checked", True))
        _, _token = self._open_index_dialog("authorizeKnowledgeSearchDirectory")
        self._confirm_index_dialog()
        self.assertFalse(adapter.unresolved)

        self._open_index_dialog("authorizeKnowledgeIndexBody")
        self._confirm_index_dialog()
        directory_id = adapter._index_directory_ids["research"]
        initial_build = adapter._service.build_index(directory_id, user_requested=True)
        self.assertGreater(initial_build.file_count, 0)
        consent, rows, nested = self._private_index_snapshot(directory_id)
        self.assertIsNotNone(consent)
        self.assertEqual(str(consent[0]), "incomplete")
        self.assertGreater(rows, 0)
        self.assertGreater(nested, 0)

        self.assertTrue(scope.setProperty("checked", False))
        self._open_index_dialog("authorizeKnowledgeSearchDirectory")
        self._confirm_index_dialog()
        self.assertFalse(adapter.unresolved, adapter.status)
        consent, _rows, nested = self._private_index_snapshot(directory_id)
        self.assertIsNotNone(consent)
        self.assertEqual(int(consent[1]), 0)
        self.assertEqual(nested, 0)
        self.assertTrue(adapter.index_status["bodyAuthorized"])

        self.assertTrue(scope.setProperty("checked", True))
        self._open_index_dialog("authorizeKnowledgeSearchDirectory")
        self._confirm_index_dialog()
        self.assertFalse(adapter.unresolved, adapter.status)
        consent, _rows, nested = self._private_index_snapshot(directory_id)
        self.assertIsNotNone(consent)
        self.assertEqual(int(consent[1]), 0)
        self.assertEqual(nested, 0)

        self._open_index_dialog("authorizeKnowledgeIndexBody")
        self._confirm_index_dialog()
        consent, _rows, nested = self._private_index_snapshot(directory_id)
        self.assertEqual(int(consent[1]), 1)
        self.assertEqual(nested, 0)

        self._open_index_dialog("authorizeKnowledgeSearchDirectory")
        self._confirm_index_dialog()
        self.assertFalse(adapter.unresolved, adapter.status)
        consent, _rows, nested = self._private_index_snapshot(directory_id)
        self.assertEqual(int(consent[1]), 0)
        self.assertEqual(nested, 0)

    def test_closure01_qml_discards_results_after_worker_then_consent_cycle(self):
        self.window.resize(1366, 1000)
        adapter = self._attach_knowledge_fixture()
        self._open_index_dialog("authorizeKnowledgeSearchDirectory")
        self._confirm_index_dialog()
        self._open_index_dialog("authorizeKnowledgeIndexBody")
        self._confirm_index_dialog()
        directory_id = adapter._index_directory_ids["research"]
        build = adapter._service.build_index(directory_id, user_requested=True)
        self.assertGreater(build.file_count, 0)

        query = self.find("knowledgeIndexQuery")
        self.assertTrue(query.setProperty("text", "纸灯"))
        self.assertTrue(self.personal_knowledge.searchIndex("纸灯"))
        self.personal_knowledge._timer.stop()
        future = adapter._index_future
        self.assertIsNotNone(future)
        result = future.result(timeout=20)
        self.assertTrue(result.hits)
        directory_id = adapter._index_directory_ids["research"]

        self.assertTrue(adapter._service.disable_indexing(directory_id))
        adapter._service.enable_indexing(directory_id, user_confirmed=True)
        consent, rows, _nested = self._private_index_snapshot(directory_id)
        self.assertIsNotNone(consent)
        self.assertEqual(str(consent[0]), "never")
        self.assertEqual(rows, 0)

        self.personal_knowledge._poll_search()
        QCoreApplication.processEvents()
        self.assertEqual(self.personal_knowledge.indexResults, [])
        empty_state = self.find("knowledgeIndexEmptyState")
        self.assertTrue(empty_state.property("visible"))
        self.assertFalse(self.personal_knowledge.indexStatus["bodyAuthorized"])

    def test_closure01_qml_stale_dialog_callbacks_leave_replacement_confirmation(self):
        adapter = self._attach_knowledge_fixture()
        self._open_index_dialog("authorizeKnowledgeSearchDirectory")
        self._confirm_index_dialog()

        dialog, token_a = self._open_index_dialog("authorizeKnowledgeIndexBody")
        self._click("cancelKnowledgeIndexAuthorization")
        self.assertFalse(dialog.property("visible"))
        self.assertEqual(adapter._index_intent, {})

        dialog, token_b = self._open_index_dialog("authorizeKnowledgeIndexBody")
        self.assertNotEqual(token_a, token_b)
        self.assertFalse(self.personal_knowledge.confirmIndexBodyConsent(token_a))
        self.assertFalse(self.personal_knowledge.cancelIndexConfirmation(token_a))
        self.assertEqual(adapter._index_intent.get("token"), token_b)
        self.assertEqual(str(dialog.property("capturedToken")), token_b)

        self._confirm_index_dialog()
        self.assertEqual(adapter._index_intent, {})
        directory_id = adapter._index_directory_ids["research"]
        consent, _rows, _nested = self._private_index_snapshot(directory_id)
        self.assertIsNotNone(consent)


if __name__ == "__main__":
    unittest.main()
