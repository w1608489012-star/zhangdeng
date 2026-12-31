"""Narrow Qt bridge for isolated V1 workflow runs and explicit automation links."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Property, QObject, QThread, QTimer, Signal, Slot


class _WorkflowRunThread(QThread):
    completed = Signal(str, object)

    def __init__(self, database_path: Path, run_id: str, *, cross_module_enabled=False,
                 automation_source_enabled=False, launcher_factory=None, parent=None):
        super().__init__(parent)
        self._database_path = Path(database_path)
        self._run_id = str(run_id)
        self._cross_module_enabled = bool(cross_module_enabled)
        self._automation_source_enabled = bool(automation_source_enabled)
        self._launcher_factory = launcher_factory

    def run(self) -> None:
        try:
            from domain.workflow_manual_run import ApprovedWorkflowRunner
            launcher = self._launcher_factory() if self._cross_module_enabled and self._launcher_factory else None
            result = ApprovedWorkflowRunner(
                self._database_path, cross_module_enabled=self._cross_module_enabled,
                automation_source_enabled=self._automation_source_enabled,
                launcher=launcher,
            ).run_to_checkpoint(self._run_id)
        except BaseException:
            result = {"run_id": self._run_id, "state": "unknown"}
        self.completed.emit(self._run_id, result)


class WorkflowCenterBridge(QObject):
    changed = Signal()

    def __init__(self, adapter=None, parent=None):
        super().__init__(parent)
        self._adapter = adapter
        self._automation_adapter = None
        self._worker = None
        self._worker_result = None
        self._automation_queue: list[tuple[str, bool, bool, bool]] = []
        self._automation_queued: set[str] = set()
        self._active_automation_run_id = ""
        self._automation_recovery_candidates: list[dict] = []

    def bind_automation_source(self, adapter) -> bool:
        """Bind the read-only source verifier from the same isolated service graph."""
        if (not self._adapter or not self._adapter.automation_source_enabled
                or adapter is None or not getattr(adapter, "workflow_link_available", False)
                or getattr(adapter, "store", None) is not self._adapter.store
                or getattr(adapter, "_workflow_service", None) is not self._adapter._service):
            return False
        self._automation_adapter = adapter
        if self._adapter.manual_run_enabled:
            self._adapter.refresh_pending_approval()
            self._verify_pending_approval_source()
        self._refresh_automation_recovery()
        self.changed.emit()
        return True

    def _verify_pending_approval_source(self) -> bool:
        """Keep an automation-linked approval visible only while its durable grant remains valid."""
        if not self._adapter or not self._adapter.pending_approval:
            return True
        pending = self._adapter.pending_approval
        try:
            source = self._adapter.store.connection.execute(
                "SELECT source_kind,source_id FROM workflow_runs WHERE run_id=?",
                (str(pending["run_id"]),),
            ).fetchone()
            if source is None or str(source["source_kind"]) != "automation":
                return True
            if self._automation_adapter is None:
                raise RuntimeError("automation source verifier is not bound")
            verified = self._automation_adapter.workflow_run_for_automation(
                str(source["source_id"]), allow_pending_approval=True,
            )
            if verified != str(pending["run_id"]):
                raise RuntimeError("automation source authorization changed")
            return True
        except Exception:
            self._adapter._pending_approval_snapshot = None
            self._adapter._pending_approval_status = (
                "自动化来源、规则授权或工作流版本无法独立核验；审批入口保持阻断。"
            )
            self._adapter._status = self._adapter._pending_approval_status
            return False

    def _refresh_automation_recovery(self) -> None:
        if self._adapter and self._automation_adapter:
            self._automation_recovery_candidates = self._adapter.automation_recovery_candidates(
                self._automation_adapter,
            )
        else:
            self._automation_recovery_candidates = []

    @Property(bool, notify=changed)
    def enabled(self) -> bool:
        return bool(self._adapter and self._adapter.enabled)

    @Property(bool, notify=changed)
    def unresolved(self) -> bool:
        return bool(self._adapter and self._adapter.unresolved)

    @Property(bool, notify=changed)
    def executionUnresolved(self) -> bool:
        return bool(self._adapter and self._adapter.execution_unresolved)

    @Property(bool, notify=changed)
    def dirty(self) -> bool:
        return bool(self._adapter and self._adapter.dirty)

    @Property(bool, notify=changed)
    def canLoadOfflineExample(self) -> bool:
        return bool(self._adapter and self._adapter.can_load_offline_example)

    @Property(bool, notify=changed)
    def hasPending(self) -> bool:
        return bool(self._adapter and self._adapter.has_pending)

    @Property(bool, notify=changed)
    def hasExecutionPending(self) -> bool:
        return bool(self._adapter and self._adapter.has_execution_pending)

    @Property(bool, notify=changed)
    def manualRunEnabled(self) -> bool:
        return bool(self._adapter and self._adapter.manual_run_enabled)

    @Property(bool, notify=changed)
    def crossModuleEnabled(self) -> bool:
        return bool(self._adapter and self._adapter.cross_module_enabled)

    @Property(bool, notify=changed)
    def persistentConfigurationEnabled(self) -> bool:
        return bool(self._adapter and self._adapter.persistent_configuration_enabled)

    @Property(bool, notify=changed)
    def automationSourceEnabled(self) -> bool:
        return bool(self._adapter and self._adapter.automation_source_enabled)

    @Property(bool, notify=changed)
    def canResumeApprovedRun(self) -> bool:
        return bool(self._adapter and self._adapter.can_resume_approved_run)

    @Property("QVariantList", notify=changed)
    def stepTypes(self) -> list[dict]:
        return self._adapter.step_types if self._adapter else []

    @Property("QVariantList", notify=changed)
    def workspaces(self) -> list[dict]:
        return self._adapter.available_workspaces if self._adapter else []

    @Property("QVariant", notify=changed)
    def pendingApproval(self):
        return self._adapter.pending_approval if self._adapter else None

    @Property(str, notify=changed)
    def pendingApprovalStatus(self) -> str:
        return self._adapter.pending_approval_status if self._adapter else "当前模式未接入工作流审批。"

    def bind_workspace_execution(self, adapter) -> None:
        if self._adapter:
            self._adapter.bind_workspace_execution(adapter)
        self.changed.emit()

    @Slot(str, result=str)
    def workspaceLabel(self, workspace_id: str) -> str:
        if not self._adapter:
            return "工作空间不可用"
        for item in self._adapter.available_workspaces:
            if str(item.get("workspace_id")) == str(workspace_id):
                return str(item.get("name", "工作空间"))
        return "工作空间身份待核验"

    @Property(bool, notify=changed)
    def runnerBusy(self) -> bool:
        return bool(self._adapter and self._adapter.runner_busy)

    @Property(bool, notify=changed)
    def hasActiveRun(self) -> bool:
        return bool(self._adapter and self._adapter.has_active_run)

    @Property(str, notify=changed)
    def closePrompt(self) -> str:
        return self._adapter.close_prompt if self._adapter else "当前模式没有隔离工作流资源。"

    @Property(str, notify=changed)
    def status(self) -> str:
        return self._adapter.status if self._adapter else "当前模式未接入隔离工作流配置；不会读取正式配置。"

    @Property(bool, notify=changed)
    def listReadSucceeded(self) -> bool:
        return bool(self._adapter and self._adapter.list_read_succeeded)

    @Property(int, notify=changed)
    def listReadCount(self) -> int:
        return int(self._adapter.list_read_count) if self._adapter else -1

    @Property(str, notify=changed)
    def searchQuery(self) -> str:
        return str(self._adapter.search_query) if self._adapter else ""

    @Property(str, notify=changed)
    def categoryFilter(self) -> str:
        return str(self._adapter.category_filter) if self._adapter else "all"

    @Property("QVariantList", notify=changed)
    def items(self) -> list[dict]:
        return self._adapter.list_items() if self._adapter else []

    @Property(str, notify=changed)
    def selectedWorkflowId(self) -> str:
        return self._adapter.selected_workflow_id if self._adapter else ""

    @Property(int, notify=changed)
    def selectedVersion(self) -> int:
        return self._adapter.selected_version if self._adapter else 0

    @Property("QVariant", notify=changed)
    def selectedDetail(self):
        return self._adapter.selected_detail if self._adapter else None

    @Property(bool, notify=changed)
    def canEditSelected(self) -> bool:
        return bool(self._adapter and self._adapter.can_edit_selected)

    @Property(bool, notify=changed)
    def canEditDraft(self) -> bool:
        return bool(self._adapter and self._adapter.can_edit_draft)

    @Property(bool, notify=changed)
    def hasEditConflict(self) -> bool:
        return bool(self._adapter and self._adapter.has_edit_conflict)

    @Property(str, notify=changed)
    def draftName(self) -> str:
        return self._adapter.draft_name if self._adapter else ""

    @Property(str, notify=changed)
    def draftDescription(self) -> str:
        return self._adapter.draft_description if self._adapter else ""

    @Property("QVariantList", notify=changed)
    def draftSteps(self) -> list[dict]:
        return self._adapter.draft_steps if self._adapter else []

    @Property("QVariant", notify=changed)
    def preview(self):
        return self._adapter.preview if self._adapter else None

    @Property("QVariant", notify=changed)
    def executionPreview(self):
        return self._adapter.execution_preview if self._adapter else None

    @Property(str, notify=changed)
    def currentRunId(self) -> str:
        return self._adapter.current_run_id if self._adapter else ""

    @Property(str, notify=changed)
    def currentRunState(self) -> str:
        return self._adapter.display_state if self._adapter else "not_started"

    @Property("QVariant", notify=changed)
    def currentRun(self):
        return self._adapter.current_run if self._adapter else None

    @Property("QVariantList", notify=changed)
    def runHistory(self):
        return self._adapter.run_history if self._adapter else []

    @Property("QVariant", notify=changed)
    def selectedRun(self):
        return self._adapter.selected_run if self._adapter else None

    @Property("QVariantList", notify=changed)
    def selectedRunEvents(self):
        return self._adapter.selected_run_events if self._adapter else []

    @Slot(result=bool)
    def refresh(self) -> bool:
        result = bool(self._adapter and self._adapter.refresh())
        if self._adapter and self._adapter.manual_run_enabled:
            self._adapter.refresh_runs()
            self._adapter.refresh_pending_approval()
            self._verify_pending_approval_source()
            self._refresh_automation_recovery()
        self.changed.emit()
        return result

    @Slot(str, result=bool)
    def setSearchQuery(self, value: str) -> bool:
        result = bool(self._adapter and self._adapter.set_search_query(value))
        self.changed.emit()
        return result

    @Slot(str, result=bool)
    def setCategoryFilter(self, value: str) -> bool:
        result = bool(self._adapter and self._adapter.set_category_filter(value))
        self.changed.emit()
        return result

    @Slot(result=bool)
    def beginCopySelected(self) -> bool:
        result = bool(self._adapter and self._adapter.begin_copy_selected())
        self.changed.emit()
        return result

    @Slot(result=bool)
    def refreshRuns(self) -> bool:
        result = bool(self._adapter and self._adapter.refresh_runs())
        self.changed.emit()
        return result

    @Slot(str, result=bool)
    def selectRun(self, run_id: str) -> bool:
        result = bool(self._adapter and self._adapter.select_run(run_id))
        self.changed.emit()
        return result

    @Slot(str, int, result=str)
    def prepareEnable(self, workflow_id: str, version: int) -> str:
        token = self._adapter.prepare_enable(workflow_id, version) if self._adapter else ""
        self.changed.emit()
        return token

    @Slot(str, int, result=str)
    def prepareDisable(self, workflow_id: str, version: int) -> str:
        token = self._adapter.prepare_disable(workflow_id, version) if self._adapter else ""
        self.changed.emit()
        return token

    @Slot(str, int, result=str)
    def prepareManualRun(self, workflow_id: str, version: int) -> str:
        token = self._adapter.prepare_manual_run(workflow_id, version) if self._adapter else ""
        self.changed.emit()
        return token

    @Slot(str, result=bool)
    def confirmExecution(self, token: str) -> bool:
        operation = (self._adapter.execution_preview or {}).get("operation") if self._adapter else None
        result = bool(self._adapter and self._adapter.confirm_execution(token))
        if result and operation == "run":
            self._start_runner(self._adapter.current_run_id)
        self.changed.emit()
        return result

    def _start_runner(self, run_id: str, *, automation_source_enabled: bool = False,
                      approved_resume: bool = False) -> bool:
        if (not self._adapter or not self._adapter.manual_run_enabled
                or self._worker is not None or not run_id):
            return False
        source = self._adapter.store.connection.execute(
            "SELECT source_kind FROM workflow_runs WHERE run_id=?", (str(run_id),),
        ).fetchone()
        source_kind = str(source["source_kind"]) if source is not None else ""
        if source_kind == "automation":
            if (not automation_source_enabled or not self._adapter.automation_source_enabled
                    or not self._automation_run_is_current(
                        str(run_id), allow_approved_resume=approved_resume,
                    )):
                return False
        elif source_kind != "manual" or automation_source_enabled:
            return False
        self._adapter.set_runner_busy(True)
        self._adapter._current_run_id = str(run_id)
        self._active_automation_run_id = str(run_id) if source_kind == "automation" else ""
        worker = _WorkflowRunThread(
            self._adapter.database_path, run_id,
            cross_module_enabled=self._adapter.cross_module_enabled,
            automation_source_enabled=bool(automation_source_enabled and source_kind == "automation"),
            launcher_factory=self._adapter._launcher_factory,
            parent=self,
        )
        worker.completed.connect(self._runner_completed)
        worker.finished.connect(self._runner_thread_finished)
        worker.finished.connect(worker.deleteLater)
        self._worker = worker
        try:
            worker.start()
        except RuntimeError:
            self._worker = None
            self._active_automation_run_id = ""
            self._adapter.set_runner_busy(False)
            self._adapter.runner_start_failed(run_id)
            return False
        return True

    def _automation_run_is_current(self, run_id: str, *, allow_approved_resume: bool = False) -> bool:
        if (not self._adapter or not self._adapter.automation_source_enabled
                or self._automation_adapter is None):
            return False
        try:
            row = self._adapter.store.connection.execute(
                "SELECT source_kind,source_id,state FROM workflow_runs WHERE run_id=?", (str(run_id),),
            ).fetchone()
            if row is None or str(row["source_kind"]) != "automation" or str(row["state"]) != "queued":
                return False
            return self._automation_adapter.workflow_run_for_automation(
                str(row["source_id"]), allow_approved_resume=allow_approved_resume,
            ) == str(run_id)
        except Exception:
            return False

    def _queue_automation_run(self, run_id: str, *, approved_resume: bool = False,
                              explicit_recovery: bool = False,
                              live_dispatch: bool = False) -> bool:
        run_id = str(run_id)
        # Every automation dispatch must originate from this session's freshly
        # confirmed V1 callback or the explicit read-only recovery action. A
        # failed candidate read must never make a persisted request dispatchable.
        if not (explicit_recovery or live_dispatch):
            return False
        if not self._automation_run_is_current(
                run_id, allow_approved_resume=approved_resume):
            return False
        if run_id in self._automation_queued or self._active_automation_run_id == run_id:
            return True
        if len(self._automation_queue) >= 64:
            return False
        self._automation_queue.append((run_id, bool(approved_resume), bool(explicit_recovery), bool(live_dispatch)))
        self._automation_queued.add(run_id)
        return self._drain_automation_queue()

    def _drain_automation_queue(self) -> bool:
        if self._worker is not None or not self._automation_queue:
            return True
        run_id, approved_resume, explicit_recovery, live_dispatch = self._automation_queue.pop(0)
        self._automation_queued.discard(run_id)
        if not (explicit_recovery or live_dispatch):
            return False
        if not self._start_runner(run_id, automation_source_enabled=True,
                                  approved_resume=approved_resume):
            if self._adapter:
                self._adapter.runner_start_failed(run_id)
            return False
        return True

    def startAutomationRun(self, run_id: str, *, live_dispatch: bool = False) -> bool:
        """Queue exactly one V1 automation-sourced workflow on the sole workflow worker."""
        ok = self._queue_automation_run(str(run_id), live_dispatch=bool(live_dispatch))
        self.changed.emit()
        return ok

    @Property("QVariantList", notify=changed)
    def automationRecoveryCandidates(self) -> list[dict]:
        return list(self._automation_recovery_candidates)

    @Property(str, notify=changed)
    def automationRecoveryStatus(self) -> str:
        return (self._adapter.automation_recovery_status if self._adapter
                else "当前模式未接入自动化恢复状态。")

    @Slot(str, result=bool)
    def recoverAutomationRun(self, run_id: str) -> bool:
        """Resume one cross-source run only after durable read-only verification and a user click."""
        if (not self._adapter or not self._adapter.manual_run_enabled
                or self._worker is not None or self._adapter.dirty
                or self._adapter.unresolved or self._adapter.execution_unresolved
                or self._adapter._execution_pending is not None):
            return False
        candidate = self._adapter.verify_automation_recovery(str(run_id), self._automation_adapter)
        if candidate is None:
            self.changed.emit()
            return False
        approved_resume = candidate["recovery_kind"] == "approved_resume"
        self._adapter._current_run_id = str(run_id)
        self._adapter.refresh_runs()
        self._adapter.select_run(str(run_id))
        if not self._adapter.refresh_runs() or not self._adapter.select_run(str(run_id)):
            self._adapter._status = "工作流恢复对象未能从当前只读历史中选中；没有继续执行。"
            self.changed.emit()
            return False
        accepted = self._queue_automation_run(
            str(run_id), approved_resume=approved_resume, explicit_recovery=True,
        )
        if accepted:
            self._adapter._status = "重启后的工作流来源、授权、版本和步骤已由 V1 只读事实核验；本次用户明确选择继续处理。"
        self.changed.emit()
        return accepted

    @Slot(str, object)
    def _runner_completed(self, run_id: str, result: object) -> None:
        if self._adapter:
            self._worker_result = result if isinstance(result, dict) else {"state": "unknown"}
            self._adapter.record_runner_result(run_id, self._worker_result)
            self._adapter.refresh_pending_approval()
            self._verify_pending_approval_source()
            self._refresh_automation_recovery()
        self.changed.emit()

    @Slot()
    def _runner_thread_finished(self) -> None:
        if self._adapter:
            self._adapter.set_runner_busy(False)
        self._worker = None
        self._active_automation_run_id = ""
        self._worker_result = None
        self.changed.emit()
        QTimer.singleShot(0, self._drain_automation_queue)

    @Slot(str, result=bool)
    def cancelExecutionIntent(self, token: str) -> bool:
        result = bool(self._adapter and self._adapter.cancel_execution_intent(token))
        self.changed.emit()
        return result

    @Slot(str, result=bool)
    def cancelRun(self, run_id: str) -> bool:
        result = bool(self._adapter and self._adapter.cancel_run(run_id))
        self.changed.emit()
        return result

    @Slot(str, str, str, bool, result=bool)
    def decideApproval(self, approval_id: str, run_id: str, plan_version: str, approved: bool) -> bool:
        if (not self._adapter or not self._adapter.cross_module_enabled
                or not self._adapter.refresh_pending_approval()
                or not self._verify_pending_approval_source()):
            self.changed.emit()
            return False
        result = bool(self._adapter and self._adapter.decide_approval(
            approval_id, run_id, plan_version, approved,
        ))
        if result and approved and self._adapter:
            source = self._adapter.store.connection.execute(
                "SELECT source_kind FROM workflow_runs WHERE run_id=?", (str(run_id),),
            ).fetchone()
            if source is not None and str(source["source_kind"]) == "automation":
                self._queue_automation_run(
                    str(run_id), approved_resume=True, explicit_recovery=True,
                )
            else:
                self._start_runner(str(run_id))
            self._refresh_automation_recovery()
        self.changed.emit()
        return result

    @Slot(result=bool)
    def refreshApprovals(self) -> bool:
        result = bool(self._adapter and self._adapter.refresh_pending_approval())
        if result:
            result = self._verify_pending_approval_source()
        self.changed.emit()
        return result

    @Slot(result=bool)
    def resumeApprovedRun(self) -> bool:
        if (not self._adapter or not self._adapter.manual_run_enabled
                or not self._adapter.can_resume_approved_run):
            return False
        run_id = self._adapter.current_run_id
        source = self._adapter.store.connection.execute(
            "SELECT source_kind FROM workflow_runs WHERE run_id=?", (str(run_id),),
        ).fetchone()
        if source is not None and str(source["source_kind"]) == "automation":
            self._queue_automation_run(
                run_id, approved_resume=True, explicit_recovery=True,
            )
        else:
            self._start_runner(run_id)
        self.changed.emit()
        return bool(self._worker)

    @Slot(str, result=bool)
    def selectWorkflow(self, workflow_id: str) -> bool:
        result = bool(self._adapter and self._adapter.select_workflow(workflow_id))
        self.changed.emit()
        return result

    @Slot(result=bool)
    def beginNew(self) -> bool:
        result = bool(self._adapter and self._adapter.begin_new())
        self.changed.emit()
        return result

    @Slot(str, result=bool)
    def loadOfflineExample(self, example_id: str) -> bool:
        result = bool(self._adapter and self._adapter.load_offline_example(example_id))
        self.changed.emit()
        return result

    @Slot(str)
    def setDraftName(self, value: str) -> None:
        if self._adapter:
            self._adapter.set_draft_name(value)
        self.changed.emit()

    @Slot(str)
    def setDraftDescription(self, value: str) -> None:
        if self._adapter:
            self._adapter.set_draft_description(value)
        self.changed.emit()

    @Slot(str, result=bool)
    def addStep(self, step_type: str) -> bool:
        result = bool(self._adapter and self._adapter.add_draft_step(step_type))
        self.changed.emit()
        return result

    @Slot(int, str, str, result=bool)
    def setDraftStepField(self, index: int, field: str, value: str) -> bool:
        result = bool(self._adapter and self._adapter.set_draft_step_field(index, field, value))
        self.changed.emit()
        return result

    @Slot(str, str, result=bool)
    def addWorkspaceFlow(self, workspace_id: str, prompt: str) -> bool:
        result = bool(self._adapter and self._adapter.add_workspace_flow(workspace_id, prompt))
        self.changed.emit()
        return result

    @Slot(int, int, result=bool)
    def moveStep(self, index: int, delta: int) -> bool:
        result = bool(self._adapter and self._adapter.move_draft_step(index, delta))
        self.changed.emit()
        return result

    @Slot(int, result=bool)
    def removeStep(self, index: int) -> bool:
        result = bool(self._adapter and self._adapter.remove_draft_step(index))
        self.changed.emit()
        return result

    @Slot(result=bool)
    def validateDraft(self) -> bool:
        result = bool(self._adapter and self._adapter.validate_draft())
        self.changed.emit()
        return result

    @Slot(result=str)
    def prepareSave(self) -> str:
        token = self._adapter.prepare_save() if self._adapter else ""
        self.changed.emit()
        return token

    @Slot(result=str)
    def prepareDelete(self) -> str:
        token = self._adapter.prepare_delete() if self._adapter else ""
        self.changed.emit()
        return token

    @Slot(str, result=bool)
    def confirmIntent(self, token: str) -> bool:
        result = bool(self._adapter and self._adapter.confirm_intent(token))
        self.changed.emit()
        return result

    @Slot(str, result=bool)
    def cancelIntent(self, token: str) -> bool:
        result = bool(self._adapter and self._adapter.cancel_intent(token))
        self.changed.emit()
        return result

    @Slot(result=bool)
    def cancelDraft(self) -> bool:
        result = bool(self._adapter and self._adapter.cancel_draft())
        self.changed.emit()
        return result

    @Slot(result=bool)
    def reviewUnresolved(self) -> bool:
        result = bool(self._adapter and self._adapter.review_unresolved())
        self.changed.emit()
        return result

    @Slot(result=bool)
    def reviewExecutionUnresolved(self) -> bool:
        result = bool(self._adapter and self._adapter.review_execution_unresolved())
        self.changed.emit()
        return result

    @Slot()
    def noteNavigationBlocked(self) -> None:
        if self._adapter:
            self._adapter.note_navigation_blocked()
        self.changed.emit()

    @Slot(result=bool)
    def prepareClose(self) -> bool:
        result = True if self._adapter is None else bool(self._adapter.prepare_close())
        self.changed.emit()
        return result

    @Slot(result=bool)
    def close(self) -> bool:
        result = True if self._adapter is None else bool(self._adapter.close())
        self.changed.emit()
        return result
