"""Exact regression coverage for the isolated fixed-target workspace launch lab."""

from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import time
import unittest
from datetime import datetime, timezone

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication, QObject
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuickControls2 import QQuickStyle
from PySide6.QtTest import QTest

APP_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = APP_ROOT.parents[1]
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))
if str(REPOSITORY_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT / "src"))

from super_brain.storage import LocalStore  # noqa: E402
from domain.workspace_execution_lab import WorkspaceExecutionLabAdapter  # noqa: E402
from domain.workspace_coordination import WorkspaceCoordinator  # noqa: E402
from domain.plan_preview import PlanPreviewAdapter  # noqa: E402
from domain.workspace_history import WorkspaceHistoryAdapter  # noqa: E402
from domain.command_navigation import CommandNavigation  # noqa: E402
from super_brain.quick_commands import QuickCommandService  # noqa: E402
from workspace_core_bridge import create_isolated_bridge  # noqa: E402
from workspace_history_bridge import WorkspaceHistoryBridge  # noqa: E402
from plan_preview_bridge import PlanPreviewBridge  # noqa: E402
from workspace_execution_bridge import WorkspaceExecutionBridge  # noqa: E402
from command_nav_bridge import CommandNavigationBridge  # noqa: E402
from shell_bridge import ShellBridge  # noqa: E402
from main import resolve_session_mode  # noqa: E402



class WorkspaceExecutionAuditContractTests(unittest.TestCase):
    def test_v1_execution_gate_audit_requires_exact_approved_permission_and_target(self):
        row = {
            "task_id": "child-task-full-id",
            "action": "execution_gate",
            "decision": "approved",
            "permission": "application.launch",
            "target_id": 73,
        }
        self.assertTrue(WorkspaceExecutionLabAdapter._is_v1_execution_gate_audit(
            row, "child-task-full-id", 73,
        ))
        for changed in (
            {**row, "decision": "claimed"},
            {**row, "permission": "workspace.launch"},
            {**row, "target_id": 74},
            {**row, "task_id": "different-task"},
        ):
            self.assertFalse(WorkspaceExecutionLabAdapter._is_v1_execution_gate_audit(
                changed, "child-task-full-id", 73,
            ))


class WorkspaceExecutionModeTests(unittest.TestCase):
    def test_workspace_execution_mode_requires_isolated_exclusive_permission(self):
        self.assertEqual(resolve_session_mode(
            isolated_db=True, plan_lab=False, workspace_execution_lab=True,
        ), "isolated_workspace_execution_lab")
        with self.assertRaises(ValueError):
            resolve_session_mode(isolated_db=False, plan_lab=False,
                                 workspace_execution_lab=True)
        with self.assertRaises(ValueError):
            resolve_session_mode(isolated_db=True, plan_lab=True,
                                 workspace_execution_lab=True)
        self.assertEqual(resolve_session_mode(
            isolated_db=True, plan_lab=False,
        ), "isolated_workspace")
        self.assertEqual(resolve_session_mode(
            isolated_db=False, plan_lab=False,
        ), "demo")


class WorkspaceExecutionQmlTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        QQuickStyle.setStyle("Basic")
        cls.app = QGuiApplication.instance() or QGuiApplication([])

    def setUp(self):
        self.core = create_isolated_bridge(REPOSITORY_ROOT, include_execution_fixture=True)
        self.addCleanup(self._cleanup_resources)
        self.fixture = self.core._execution_fixture
        self.assertIsNotNone(self.fixture)
        self.core.selectWorkspace(self.fixture["workspace_id"])
        self.assertEqual(self.core.selectedId, str(self.fixture["workspace_id"]))
        self.plan_adapter = PlanPreviewAdapter(
            self.core.editor.repository.workspace_service,
            self.core.editor.repository,
            self.core.editor,
        )
        self.history_adapter = WorkspaceHistoryAdapter(self.core.tasks.store)
        self.workspace_history = WorkspaceHistoryBridge(self.history_adapter)
        self.plan_preview = PlanPreviewBridge(self.plan_adapter)
        self.coordinator = WorkspaceCoordinator(
            self.core.editor, self.plan_adapter, self.workspace_history,
            plan_view_changed=self.plan_preview.notify_changed,
            workspace_status_changed=self.core.changed.emit,
        )
        self.core.set_coordinator(self.coordinator)
        self.plan_preview.set_coordinator(self.coordinator)
        self.execution_adapter = WorkspaceExecutionLabAdapter(
            self.core, self.plan_adapter, self.workspace_history,
        )
        self.workspace_execution = WorkspaceExecutionBridge(
            self.execution_adapter, self.plan_preview,
        )
        self.shell = ShellBridge(session_mode="isolated_workspace_execution_lab")
        self.shell.add_navigation_guard(
            lambda: not self.execution_adapter.navigation_blocked
        )
        self.command_nav = CommandNavigationBridge(
            CommandNavigation(
                QuickCommandService(self.core.tasks),
                self.core.editor.repository,
                self.core.editor,
                workspace_coordinator=self.coordinator,
            ),
            self.core,
            self.shell,
        )
        self.engine = QQmlApplicationEngine()
        self.qml_warnings = []
        self.engine.warnings.connect(
            lambda warnings: self.qml_warnings.extend(warning.toString() for warning in warnings)
        )
        context = self.engine.rootContext()
        context.setContextProperty("shell", self.shell)
        context.setContextProperty("workspaceCore", self.core)
        context.setContextProperty("commandNav", self.command_nav)
        context.setContextProperty("planPreview", self.plan_preview)
        context.setContextProperty("workspaceHistory", self.workspace_history)
        context.setContextProperty("workspaceExecution", self.workspace_execution)
        self.engine.addImportPath(str(APP_ROOT / "qml"))
        self.engine.load((APP_ROOT / "qml" / "App.qml").as_uri())
        self.assertEqual(self.qml_warnings, [], "QML warnings: " + " | ".join(self.qml_warnings))
        self.assertTrue(self.engine.rootObjects(), "App.qml did not create a QQuickWindow")
        self.window = self.engine.rootObjects()[0]
        self.window.show()
        self.shell.navigate("workspace")
        QCoreApplication.processEvents()
        QTest.qWait(30)

    def _cleanup_resources(self):
        if getattr(self, "workspace_execution", None) is not None:
            self.workspace_execution._timer.stop()
        if getattr(self, "execution_adapter", None) is not None:
            if self.execution_adapter._worker is not None and self.execution_adapter._worker.is_alive():
                self.execution_adapter._worker.join(timeout=12)
                self.execution_adapter.poll()
            original_verify = getattr(self, "_original_verify_execution_facts", None)
            if original_verify is not None:
                self.execution_adapter._verify_execution_facts = original_verify
            if self.execution_adapter.state == "unknown" and not (
                self.execution_adapter._worker is not None
                and self.execution_adapter._worker.is_alive()
            ):
                self.execution_adapter.recheck()
            if self.execution_adapter._token:
                self.execution_adapter.cancel_confirmation(self.execution_adapter._token)
        if getattr(self, "plan_adapter", None) is not None and self.plan_adapter.can_cancel:
            self.plan_adapter.cancel()
        if getattr(self, "window", None) is not None:
            self.window.close()
        if getattr(self, "engine", None) is not None:
            self.engine.clearComponentCache()
            self.engine.deleteLater()
        QCoreApplication.processEvents()
        if getattr(self, "execution_adapter", None) is not None:
            if self.execution_adapter._result.get("process_id"):
                deadline = time.monotonic() + 12
                while self.execution_adapter.process_active and time.monotonic() < deadline:
                    QTest.qWait(100)
            self.assertTrue(self.execution_adapter.prepare_close(), self.execution_adapter.status)
        self.core.close()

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

    def click(self, name):
        control = self.find(name)
        self.assertTrue(control.property("enabled"), f"{name} is disabled")
        control.click()
        QCoreApplication.processEvents()
        QTest.qWait(25)
        QCoreApplication.processEvents()
        return control

    def add_and_save_fixed_target(self):
        self.click("addFixedWorkspaceExecutionTarget")
        self.assertTrue(self.core.dirty)
        self.assertTrue(self.core.executionFixtureInDraft)
        self.click("saveCoreWorkspace")
        self.assertFalse(self.core.dirty)
        self.assertEqual(self.core.version, 2)
        saved = self.core.editor.saved
        self.assertEqual(len(saved.items), 1)
        self.assertEqual(saved.items[0].target_id, self.fixture["target_id"])
        self.assertEqual(saved.items[0].display_name, "掌灯固定启动测试目标")

    def prepare_and_open_confirmation(self):
        self.assertTrue(
            self.execution_adapter.can_prepare,
            "execution preview unexpectedly disabled: "
            f"enabled={self.execution_adapter.enabled}; "
            f"plan_can_generate={self.plan_adapter.can_generate}; "
            f"dirty={self.core.dirty}; stale={self.core.stale}; "
            f"selected_enabled={self.core.selectedEnabled}; "
            f"state={self.execution_adapter.state}; "
            f"plan_state={self.plan_adapter.lifecycle}",
        )
        preview_button = self.find("prepareWorkspaceExecutionPreview")
        page = self.find("workspaceCorePage")
        page_lab = page.property("executionLab")
        bridge_values = {}
        if hasattr(page_lab, "property"):
            bridge_values = {
                "enabled": page_lab.property("enabled"),
                "canPrepare": page_lab.property("canPrepare"),
            }
        ancestors = []
        ancestor = preview_button
        while ancestor is not None:
            ancestors.append((ancestor.objectName(), ancestor.isEnabled(), ancestor.isVisible()))
            ancestor = ancestor.parentItem()
        self.assertTrue(
            preview_button.property("enabled"),
            "QML preview gate differs from adapter: "
            f"selected_matches_fixture={self.core.selectedId == self.core.executionFixtureWorkspaceId}; "
            f"enabled={self.execution_adapter.can_prepare}; dirty={self.core.dirty}; stale={self.core.stale}; "
            f"page_lab_type={type(page_lab).__name__}; bridge_values={bridge_values}; ancestors={ancestors}",
        )
        preview_button.click()
        QCoreApplication.processEvents()
        self.assertEqual(self.plan_adapter.lifecycle, "awaiting_authorization")
        self.assertEqual(self.execution_adapter.state, "awaiting_authorization")
        self.click("authorizeWorkspaceExecution")
        dialog = self.find("confirmWorkspaceExecutionDialog")
        self.assertTrue(dialog.property("visible"))
        return dialog

    def test_fixed_target_qml_preview_cancel_and_unknown_recovery_launch_exact_process_once(self):
        evidence_path = (REPOSITORY_ROOT / "v2" / "verification"
                         / "product-realuse01-evidence" / "real-launch-facts.json")
        evidence_path.parent.mkdir(parents=True, exist_ok=True)
        evidence_path.unlink(missing_ok=True)
        self.add_and_save_fixed_target()
        self.assertEqual(self.core.tasks.store.list_tasks(limit=100), [])
        self.assertEqual(self.core.tasks.store.workspace_runs(limit=100), [])
        self.assertFalse(self.execution_adapter.confirm_and_start("forged-without-preview-token"))
        self.assertEqual(self.core.tasks.store.list_tasks(limit=100), [])

        self.prepare_and_open_confirmation()
        self.click("cancelWorkspaceExecutionConfirmation")
        audit_after_preview_cancel = self.core.tasks.store.permission_audit(limit=100)
        self.assertFalse(any(
            row["action"] == "workspace_user_confirmation"
            and row["decision"] == "approved"
            for row in audit_after_preview_cancel
        ))
        self.click("cancelLaunchPlan")
        cancelled_task = self.plan_adapter._preview.task_id
        cancelled_run = self.plan_adapter._preview.run_id
        self.assertEqual(self.core.tasks.store.get_task(cancelled_task)["status"], "cancelled")
        self.assertEqual(self.core.tasks.store.workspace_run(cancelled_run)["state"], "cancelled")
        self.assertTrue(any(
            row["action"] == "workspace_cancel" and row["decision"] == "denied"
            for row in self.core.tasks.store.permission_audit(limit=100)
        ))
        task_rows = self.core.tasks.store.list_tasks(limit=100)
        self.assertEqual(len(task_rows), 1)
        self.assertEqual(task_rows[0]["task_id"], cancelled_task)
        self.assertEqual(task_rows[0]["status"], "cancelled")
        self.assertIsNone(self.core.tasks.store.workspace_run_items(cancelled_run)[0]["child_task_id"])
        self.assertEqual(self.execution_adapter.state, "cancelled")

        self.prepare_and_open_confirmation()
        token = self.execution_adapter._token
        self.assertTrue(token)
        self.click("confirmWorkspaceExecutionStart")
        self.assertIn(self.execution_adapter.state, {"starting", "running"})
        self.assertFalse(self.execution_adapter.confirm_and_start(token))

        original_verify = self.execution_adapter._verify_execution_facts
        self._original_verify_execution_facts = original_verify
        injected = {"once": True}

        def lose_first_readback():
            if injected["once"]:
                injected["once"] = False
                return None
            return original_verify()

        self.execution_adapter._verify_execution_facts = lose_first_readback
        deadline = time.monotonic() + 18
        while (self.execution_adapter._worker is not None
               and self.execution_adapter._worker.is_alive()
               and time.monotonic() < deadline):
            QCoreApplication.processEvents()
            QTest.qWait(40)
        if self.execution_adapter.state in {"starting", "running"}:
            self.execution_adapter.poll()
        self.assertEqual(self.execution_adapter.state, "unknown")
        self.assertFalse(self.workspace_execution.prepareClose())
        self.assertTrue(self.execution_adapter.navigation_blocked)
        self.assertFalse(self.shell.navigate("home"))
        before_runs = len(self.core.tasks.store.workspace_runs(self.fixture["workspace_id"], limit=20))
        self.assertFalse(self.execution_adapter.confirm_and_start(token))
        self.assertEqual(len(self.core.tasks.store.workspace_runs(self.fixture["workspace_id"], limit=20)), before_runs)

        self.execution_adapter._verify_execution_facts = original_verify
        verify_store = LocalStore(self.core.isolated_database_path)
        try:
            request = self.execution_adapter._request
            run = verify_store.workspace_run(request.run_id)
            task = verify_store.get_task(request.task_id)
            item = verify_store.workspace_run_items(request.run_id)[0]
            child = verify_store.get_task(str(item["child_task_id"]))
            child_events = verify_store.task_events(str(item["child_task_id"]))
            audits = verify_store.permission_audit(limit=100)
            facts = {
                "run_state": str(run["state"]), "task_state": str(task["status"]),
                "item_state": str(item["state"]), "target_type": str(item["target_type"]),
                "target_id_matches": int(item["target_id"]) == int(self.fixture["target_id"]),
                "target_path_matches": str(item["target_path"]) == self.fixture["executable_path"],
                "child_state": str(child["status"]),
                "child_events": [str(row["event_name"]) for row in child_events],
                "execution_audits": [
                    (str(row["action"]), str(row["decision"]), str(row["permission"]),
                     int(row["target_id"] or -1))
                    for row in audits if str(row["task_id"] or "") == str(item["child_task_id"])
                ],
            }
        finally:
            verify_store.close()
        self.assertTrue(self.workspace_execution.recheck(), f"read-only recovery facts: {facts}")
        self.assertEqual(self.execution_adapter.state, "completed")
        result = self.execution_adapter.result
        self.assertTrue(result["process_image_verified"])
        self.assertGreater(result["process_id"], 0)
        self.assertTrue(result["process_active"])
        process_facts = self.execution_adapter._process_facts(result["process_id"])
        self.assertTrue(process_facts["active"])
        self.assertEqual(os.path.normcase(process_facts["image_path"]),
                         os.path.normcase(self.fixture["canonical_path"]))

        verify_store = LocalStore(self.core.isolated_database_path)
        try:
            run = verify_store.workspace_run(self.execution_adapter._request.run_id)
            task = verify_store.get_task(self.execution_adapter._request.task_id)
            items = verify_store.workspace_run_items(self.execution_adapter._request.run_id)
            self.assertEqual((run["state"], task["status"]), ("completed", "completed"))
            self.assertEqual(len(items), 1)
            self.assertEqual(items[0]["state"], "completed")
            self.assertTrue(items[0]["request_submitted"])
            self.assertTrue(items[0]["process_confirmed_running"])
            child_id = items[0]["child_task_id"]
            child = verify_store.get_task(child_id)
            self.assertEqual(child["status"], "completed")
            child_result = json.loads(child["result_json"])
            self.assertEqual(child_result["process_id"], result["process_id"])
            self.assertIsNotNone(verify_store.task_events(self.execution_adapter._request.task_id))
            self.assertIsNotNone(verify_store.task_events(child_id))
            audits = [row for row in verify_store.permission_audit(limit=100)
                      if str(row["task_id"] or "") in {
                          self.execution_adapter._request.task_id, child_id,
                      }]
            self.assertTrue(any(row["action"] == "workspace_user_confirmation"
                                and row["permission"] == "workspace.launch"
                                and row["decision"] == "approved" for row in audits))
            self.assertTrue(any(row["action"] == "user_confirmation"
                                and row["permission"] == "application.launch"
                                and row["decision"] == "approved" for row in audits))
            self.assertTrue(any(row["action"] == "execution_gate"
                                and row["permission"] == "application.launch"
                                and row["decision"] == "approved" for row in audits))
            self.assertEqual(len(verify_store.workspace_runs(self.fixture["workspace_id"], limit=20)), 2)
        finally:
            verify_store.close()

        self.workspace_history.refreshForWorkspace(self.fixture["workspace_id"])
        completed_index = next(
            row.index for row in self.history_adapter.runs if row.run_state == "completed"
        )
        self.workspace_history.selectRunForWorkspace(completed_index, self.fixture["workspace_id"])
        self.assertTrue(self.workspace_history.hasSelection)
        self.assertEqual(self.workspace_history.detailRunState, "completed")
        self.assertGreaterEqual(len(self.workspace_history.events), 1)
        self.assertGreaterEqual(len(self.workspace_history.audits), 2)

        deadline = time.monotonic() + 12
        while self.execution_adapter.process_active and time.monotonic() < deadline:
            QCoreApplication.processEvents()
            QTest.qWait(100)
        self.assertFalse(self.execution_adapter.process_active)
        close_ready = self.execution_adapter.prepare_close()
        self.assertTrue(
            close_ready,
            "close guard remains active after the test process became inactive: "
            f"state={self.execution_adapter.state}; "
            f"process_active={self.execution_adapter.process_active}; "
            f"process_status_known={self.execution_adapter.process_status_known}; "
            f"status={self.execution_adapter.status}",
        )
        final_store = LocalStore(self.core.isolated_database_path)
        try:
            final_runs = final_store.workspace_runs(self.fixture["workspace_id"], limit=20)
            final_parent_task = final_store.get_task(self.execution_adapter._request.task_id)
            final_items = final_store.workspace_run_items(self.execution_adapter._request.run_id)
            final_child = final_store.get_task(str(final_items[0]["child_task_id"]))
            final_child_events = final_store.task_events(str(final_items[0]["child_task_id"]))
            final_audits = [row for row in final_store.permission_audit(limit=100)
                            if str(row["task_id"] or "") in {
                                self.execution_adapter._request.task_id,
                                str(final_items[0]["child_task_id"]),
                            }]
            final_run = final_store.workspace_run(self.execution_adapter._request.run_id)
        finally:
            final_store.close()
        evidence = {
            "schema_version": 1,
            "captured_at_utc": datetime.now(timezone.utc).isoformat(),
            "scope": "product_realuse01",
            "interaction": "Qt Quick offscreen mouse clicks through the workspace page; not visible GUI acceptance",
            "target_sha256": "db374c2e6db8c372bd6393be5fad02c7dede91be960f17f4c61d1b5488540907",
            "v1_launcher": "WindowsApplicationLauncher/CreateProcessW",
            "process": {
                "process_id": int(result["process_id"]),
                "image_matches_fixed_target": bool(result["process_image_verified"]),
                "active_at_independent_readback": bool(result["process_active"]),
                "exited_before_resource_close": not self.execution_adapter.process_active,
            },
            "independent_sqlite": {
                "workspace_run_states": [str(row["state"]) for row in final_runs],
                "completed_run_state": str(final_run["state"]),
                "parent_task_state": str(final_parent_task["status"]),
                "target_item_state": str(final_items[0]["state"]),
                "target_item_path_matches_registered_executable": (
                    str(final_items[0]["target_path"]) == self.fixture["executable_path"]
                ),
                "child_task_state": str(final_child["status"]),
                "child_event_names": [str(row["event_name"]) for row in
                    final_child_events],
                "audit_facts": sorted({
                    f"{row['action']}|{row['permission']}|{row['decision']}" for row in final_audits
                }),
                "history_detail_state": self.workspace_history.detailRunState,
            },
            "resource_close_allowed": True,
        }
        pending_evidence_path = evidence_path.with_suffix(".json.tmp")
        pending_evidence_path.write_text(
            json.dumps(evidence, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
        )
        pending_evidence_path.replace(evidence_path)

    def test_unsaved_draft_cannot_be_used_for_v1_launch_preview(self):
        self.add_and_save_fixed_target()
        self.core.editName("尚未保存的名称")
        preview_button = self.find("prepareWorkspaceExecutionPreview")
        self.assertFalse(preview_button.property("enabled"))
        self.assertFalse(self.execution_adapter.prepare_preview())
        self.assertEqual(self.core.tasks.store.list_tasks(limit=100), [])
        self.assertEqual(self.core.tasks.store.workspace_runs(limit=100), [])
        self.assertEqual(self.core.draftName, "尚未保存的名称")
        self.core.discardAndReload()
        self.assertFalse(self.core.dirty)

    def test_stale_workspace_version_invalidates_confirmation_without_launch(self):
        self.add_and_save_fixed_target()
        self.prepare_and_open_confirmation()
        token = self.execution_adapter._token
        self.core.editor.repository.workspace_service.update_workspace(
            self.fixture["workspace_id"], "外部修改的合成空间", "版本变化", [
                ("application", self.fixture["target_id"]),
            ],
        )
        self.assertFalse(self.workspace_execution.confirmAndStart(token))
        self.assertEqual(self.execution_adapter.state, "stale")
        self.assertEqual(self.plan_adapter.lifecycle, "stale")
        self.assertEqual(len(self.core.tasks.store.list_tasks(limit=100)), 1)
        audits = self.core.tasks.store.permission_audit(limit=100)
        self.assertFalse(any(row["action"] == "workspace_user_confirmation" for row in audits))
        self.click("cancelLaunchPlan")
        self.assertTrue(self.execution_adapter.prepare_close())

    def test_target_revocation_invalidates_preview_before_execution(self):
        self.add_and_save_fixed_target()
        self.click("prepareWorkspaceExecutionPreview")
        self.assertEqual(self.execution_adapter.state, "awaiting_authorization")
        self.core.tasks.set_application_enabled(self.fixture["target_id"], False)
        self.click("authorizeWorkspaceExecution")
        self.assertEqual(self.execution_adapter.state, "stale")
        self.assertFalse(self.find("confirmWorkspaceExecutionDialog").property("visible"))
        rows = self.core.tasks.store.list_tasks(limit=100)
        self.assertEqual(len(rows), 1)
        run = self.plan_adapter._preview
        self.assertIsNone(self.core.tasks.store.workspace_run_items(run.run_id)[0]["child_task_id"])
        self.assertFalse(any(
            row["action"] == "workspace_user_confirmation" and row["decision"] == "approved"
            for row in self.core.tasks.store.permission_audit(limit=100)
        ))
        self.click("cancelLaunchPlan")
        self.assertEqual(self.execution_adapter.state, "cancelled")
        self.assertTrue(self.execution_adapter.prepare_close())

    def test_v1_launcher_failure_is_read_back_as_failed_not_success(self):
        self.add_and_save_fixed_target()

        class FixedFailureLauncher:
            def launch(self, _authorization):
                from super_brain.launcher import LaunchOutcome
                return LaunchOutcome(
                    False, False, None, "fixed isolated rejection before request submission",
                )

        self.execution_adapter._launcher_factory = FixedFailureLauncher
        self.prepare_and_open_confirmation()
        self.click("confirmWorkspaceExecutionStart")
        deadline = time.monotonic() + 18
        while (self.execution_adapter._worker is not None
               and self.execution_adapter._worker.is_alive()
               and time.monotonic() < deadline):
            QCoreApplication.processEvents()
            QTest.qWait(30)
        if self.execution_adapter.state in {"starting", "running"}:
            self.execution_adapter.poll()
        self.workspace_execution._poll()
        self.assertEqual(self.execution_adapter.state, "failed")
        self.assertIn("失败", self.find("workspaceExecutionStatus").property("text"))
        self.assertEqual(len(self.core.tasks.store.workspace_runs(self.fixture["workspace_id"], limit=10)), 1)
        run = self.core.tasks.store.workspace_runs(self.fixture["workspace_id"], limit=10)[0]
        self.assertIn(run["state"], {"partial_failure", "failed"})
        self.assertFalse(self.execution_adapter.process_active)
        self.assertIs(self.execution_adapter.result["process_created"], False)
        self.assertTrue(self.execution_adapter.prepare_close())


if __name__ == "__main__":
    unittest.main()
