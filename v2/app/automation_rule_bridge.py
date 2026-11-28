"""Narrow Qt bridge for isolated V1-backed automation-rule configuration."""

from __future__ import annotations

from PySide6.QtCore import Property, QObject, QTimer, Signal, Slot


class AutomationRuleBridge(QObject):
    changed = Signal()

    def __init__(self, adapter=None, parent=None):
        super().__init__(parent)
        self._adapter = adapter
        self._workflow_center = None
        self._device_monitor = None
        self._schedule_timer = QTimer(self)
        self._schedule_timer.setInterval(1000)
        self._schedule_timer.timeout.connect(self._on_schedule_timeout)
        self.changed.connect(self._sync_schedule_timer)

    def bind_workflow_center(self, workflow_center) -> bool:
        if (not self._adapter or not self._adapter.workflow_link_available
                or workflow_center is None or not workflow_center.automationSourceEnabled):
            return False
        if not workflow_center.bind_automation_source(self._adapter):
            return False
        if not self._adapter.bind_workflow_center_bridge(workflow_center):
            return False
        self._workflow_center = workflow_center
        self.changed.emit()
        return True

    def bind_device_monitor(self, device_monitor) -> bool:
        if (not self._adapter or not self._adapter.device_event_enabled
                or device_monitor is None
                or not device_monitor.bind_automation_event_handler(self._on_device_observation)):
            return False
        self._device_monitor = device_monitor
        return True

    def _on_device_observation(self, previous, sample, transition) -> None:
        if self._adapter and self._adapter.device_event_enabled:
            self._adapter.submit_device_observation(previous, sample, transition)
            self.changed.emit()

    @Property(bool, notify=changed)
    def enabled(self) -> bool:
        return bool(self._adapter and self._adapter.enabled)

    @Property(bool, notify=changed)
    def unresolved(self) -> bool:
        return bool(self._adapter and self._adapter.unresolved)

    @Property(bool, notify=changed)
    def dirty(self) -> bool:
        return bool(self._adapter and self._adapter.dirty)

    @Property(bool, notify=changed)
    def protected(self) -> bool:
        return bool(self._adapter and self._adapter.protected)

    @Property(bool, notify=changed)
    def manualRunEnabled(self) -> bool:
        return bool(self._adapter and self._adapter.manual_execution_available)

    @Property(bool, notify=changed)
    def scheduleMode(self) -> bool:
        return bool(self._adapter and getattr(self._adapter, "schedule_mode_enabled", False))

    @Property(bool, notify=changed)
    def deviceEventEnabled(self) -> bool:
        return bool(self._adapter and getattr(self._adapter, "device_event_enabled", False))

    @Property(bool, notify=changed)
    def workflowLinkEnabled(self) -> bool:
        return bool(self._adapter and self._adapter.workflow_service_bound)

    @Property("QVariantList", notify=changed)
    def workflowOptions(self) -> list[dict]:
        return self._adapter.workflow_options if self.workflowLinkEnabled else []

    @Property(str, notify=changed)
    def draftWorkflowId(self) -> str:
        return self._adapter.draft_workflow_id if self._adapter else ""

    @Property(int, notify=changed)
    def draftWorkflowVersion(self) -> int:
        return self._adapter.draft_workflow_version if self._adapter else 0

    @Property(bool, notify=changed)
    def scheduleListenerActive(self) -> bool:
        return bool(self._adapter and getattr(self._adapter, "schedule_listener_active", False))

    @Property(bool, notify=changed)
    def scheduleWorkerActive(self) -> bool:
        return bool(self._adapter and getattr(self._adapter, "schedule_worker_active", False))

    @Property(str, notify=changed)
    def scheduleStatus(self) -> str:
        return self._adapter.schedule_status if self.scheduleMode else "当前模式未接入定时调度。"

    @Property(str, notify=changed)
    def scheduleStatusCode(self) -> str:
        return self._adapter.schedule_status_code if self.scheduleMode else "unavailable"

    @Property(str, notify=changed)
    def scheduleStatusLabel(self) -> str:
        return self._adapter.schedule_status_label if self.scheduleMode else "未接入"

    @Property(str, notify=changed)
    def draftScheduleLocalDateTime(self) -> str:
        return self._adapter.draft_schedule_local_datetime if self.scheduleMode else ""

    @Property(str, notify=changed)
    def draftTriggerType(self) -> str:
        return self._adapter.draft_trigger_type if self._adapter else "manual"

    @Property(str, notify=changed)
    def draftScheduleKind(self) -> str:
        return self._adapter.draft_schedule_kind if self.scheduleMode else "once"

    @Property(str, notify=changed)
    def draftScheduleLocalTime(self) -> str:
        return self._adapter.draft_schedule_local_time if self.scheduleMode else ""

    @Property(str, notify=changed)
    def draftScheduleWeekdays(self) -> str:
        if not self.scheduleMode:
            return ""
        return self._adapter.draft_schedule_weekdays

    @Property(str, notify=changed)
    def scheduleLocalDateTime(self) -> str:
        return self._adapter.draft_schedule_local_datetime if self.scheduleMode else ""

    @Property(str, notify=changed)
    def scheduleTimezone(self) -> str:
        return self._adapter.schedule_timezone if self.scheduleMode else ""

    @Property(str, notify=changed)
    def scheduleOccurrenceWarning(self) -> str:
        return self._adapter.schedule_occurrence_warning if self.scheduleMode else ""

    @Property(str, notify=changed)
    def scheduleNextLocalTime(self) -> str:
        return self._adapter.schedule_next_local_time if self.scheduleMode else ""

    @Property(str, notify=changed)
    def scheduleRunId(self) -> str:
        return self._adapter.current_run_id if self.scheduleMode else ""

    @Property(int, notify=changed)
    def schedulePollMilliseconds(self) -> int:
        if not self.scheduleMode:
            return 60000
        return self._adapter.next_schedule_poll_seconds * 1000

    def _sync_schedule_timer(self) -> None:
        if not self.scheduleMode or self._adapter is None:
            self._schedule_timer.stop()
            return
        if self._adapter.schedule_worker_active:
            self._schedule_timer.setInterval(250)
        elif self._adapter.schedule_listener_active:
            self._schedule_timer.setInterval(self._adapter.next_schedule_poll_seconds * 1000)
        else:
            self._schedule_timer.stop()
            return
        if not self._schedule_timer.isActive():
            self._schedule_timer.start()

    def _on_schedule_timeout(self) -> None:
        if not self.scheduleMode or self._adapter is None:
            self._schedule_timer.stop()
            return
        result = self._adapter.take_schedule_worker_result()
        if result and result.get("status") == "workflow_requested" and self._workflow_center:
            workflow_run_id = self._adapter.workflow_run_for_automation(str(result.get("runId", "")))
            if workflow_run_id:
                self._workflow_center.startAutomationRun(workflow_run_id, live_dispatch=True)
            else:
                self._adapter.note_workflow_link_not_dispatchable(str(result.get("runId", "")))
        if result is None and not self._adapter.schedule_worker_active:
            self._adapter.schedule_tick()
        self.changed.emit()

    @Property(bool, notify=changed)
    def hasPending(self) -> bool:
        return bool(self._adapter and self._adapter.has_pending)

    @Property(bool, notify=changed)
    def hasActiveRun(self) -> bool:
        return bool(self._adapter and self._adapter.has_active_run)

    @Property(str, notify=changed)
    def manualStatus(self) -> str:
        return self._adapter.manual_status if self._adapter else "当前模式未开放手动运行。"

    @Property(str, notify=changed)
    def statusCode(self) -> str:
        return self._adapter.status_code if self._adapter else "unavailable"

    @Property(str, notify=changed)
    def manualPendingToken(self) -> str:
        return self._adapter.manual_pending_token if self._adapter else ""

    @Property(str, notify=changed)
    def pendingToken(self) -> str:
        return self._adapter.pending_token if self._adapter else ""

    @Property(str, notify=changed)
    def currentRunId(self) -> str:
        return self._adapter.current_run_id if self._adapter else ""

    @Property(str, notify=changed)
    def currentRunState(self) -> str:
        return self._adapter.current_run_state if self._adapter else "unknown"

    @Property("QVariant", notify=changed)
    def currentRun(self):
        return self._adapter.current_run if self._adapter else None

    @Property("QVariant", notify=changed)
    def manualPreview(self):
        return self._adapter.manual_preview if self._adapter else None

    @Property("QVariantList", notify=changed)
    def runHistory(self) -> list[dict]:
        return self._adapter.run_history if self._adapter else []

    @Property("QVariantList", notify=changed)
    def activityHistory(self) -> list[dict]:
        return self._adapter.activity_history if self._adapter else []

    @Property("QVariant", notify=changed)
    def runDetails(self):
        return self._adapter.run_details if self._adapter else None

    @Property(str, notify=changed)
    def draftActionType(self) -> str:
        return self._adapter.draft_action_type if self._adapter else ""

    @Property(str, notify=changed)
    def draftActionTitle(self) -> str:
        return self._adapter.draft_action_title if self._adapter else ""

    @Property(str, notify=changed)
    def draftActionContent(self) -> str:
        return self._adapter.draft_action_content if self._adapter else ""

    @Property(str, notify=changed)
    def draftWorkspaceId(self) -> str:
        return self._adapter.draft_workspace_id if self._adapter else ""

    @Property("QVariantList", notify=changed)
    def workspaceOptions(self) -> list[dict]:
        return self._adapter.workspace_options if self._adapter else []

    @Property(str, notify=changed)
    def draftDeviceEvent(self) -> str:
        return self._adapter.draft_device_event if self._adapter else ""

    @Slot(str, int, result=bool)
    def setDraftWorkflowTarget(self, workflow_id: str, version: int) -> bool:
        ok = bool(self._adapter and self._workflow_center
                  and self._adapter.set_draft_workflow_target(str(workflow_id), int(version)))
        self.changed.emit()
        return ok

    @Property(bool, notify=changed)
    def globalEnabled(self) -> bool:
        return bool(self._adapter and self._adapter.global_enabled)

    @Property("QVariantList", notify=changed)
    def items(self) -> list[dict]:
        return self._adapter.list_items() if self._adapter else []

    @Property(str, notify=changed)
    def status(self) -> str:
        return self._adapter.status if self._adapter else "当前模式未接入规则配置服务；不会读取正式规则。"

    @Property(str, notify=changed)
    def selectedRuleId(self) -> str:
        return self._adapter.selected_rule_id if self._adapter else ""

    @Property(int, notify=changed)
    def selectedVersion(self) -> int:
        return self._adapter.selected_version if self._adapter else 0

    @Property(str, notify=changed)
    def draftName(self) -> str:
        return self._adapter.draft_name if self._adapter else ""

    @Property(str, notify=changed)
    def draftDescription(self) -> str:
        return self._adapter.draft_description if self._adapter else ""

    @Property("QVariant", notify=changed)
    def selectedDetail(self):
        return self._adapter.selected_detail if self._adapter else None

    @Slot(str, result=bool)
    def selectRule(self, rule_id: str) -> bool:
        ok = bool(self._adapter and self._adapter.select_rule(rule_id))
        self.changed.emit()
        return ok

    @Slot(result=bool)
    def beginNewRule(self) -> bool:
        ok = bool(self._adapter and self._adapter.begin_new())
        self.changed.emit()
        return ok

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
    def setDraftActionType(self, value: str) -> bool:
        ok = bool(self._adapter and self._adapter.set_draft_action_type(value))
        self.changed.emit()
        return ok

    @Slot(str)
    def setDraftActionTitle(self, value: str) -> None:
        if self._adapter:
            self._adapter.set_draft_action_title(value)
        self.changed.emit()

    @Slot(str)
    def setDraftActionContent(self, value: str) -> None:
        if self._adapter:
            self._adapter.set_draft_action_content(value)
        self.changed.emit()

    @Slot(str, result=bool)
    def setDraftWorkspaceTarget(self, workspace_id: str) -> bool:
        ok = bool(self._adapter and self._adapter.set_draft_workspace_target(str(workspace_id)))
        self.changed.emit()
        return ok

    @Slot(str, result=bool)
    def setDraftDeviceEvent(self, value: str) -> bool:
        ok = bool(self._adapter and self._adapter.set_draft_device_event(str(value)))
        self.changed.emit()
        return ok

    @Slot(str)
    def setDraftScheduleLocalDateTime(self, value: str) -> None:
        if self.scheduleMode:
            self._adapter.set_draft_schedule_local_datetime(value)
        self.changed.emit()

    @Slot(str, result=bool)
    def setDraftTriggerType(self, value: str) -> bool:
        ok = bool(self._adapter and self._adapter.set_draft_trigger_type(value))
        self.changed.emit()
        return ok

    @Slot(str, result=bool)
    def setDraftScheduleKind(self, value: str) -> bool:
        ok = bool(self.scheduleMode and self._adapter.set_draft_schedule_kind(value))
        self.changed.emit()
        return ok

    @Slot(str, result=bool)
    def setDraftScheduleLocalTime(self, value: str) -> bool:
        if not self.scheduleMode:
            return False
        self._adapter.set_draft_schedule_local_time(value)
        self.changed.emit()
        return True

    @Slot(str, result=bool)
    def setDraftScheduleWeekdays(self, value: str) -> bool:
        ok = bool(self.scheduleMode and self._adapter.set_draft_schedule_weekdays(value))
        self.changed.emit()
        return ok

    @Slot(str, str, result="QVariantList")
    def searchRules(self, query: str, category: str) -> list[dict]:
        return self._adapter.search_rules(query, category) if self._adapter else []

    @Slot(str, result=bool)
    def copyRule(self, rule_id: str) -> bool:
        ok = bool(self._adapter and self._adapter.copy_rule(rule_id))
        self.changed.emit()
        return ok

    @Slot(bool, result=str)
    def prepareGlobalToggle(self, enabled: bool) -> str:
        token = self._adapter.prepare_global_toggle(enabled) if self._adapter else ""
        self.changed.emit()
        return token

    @Slot(str, bool, result=str)
    def prepareRuleToggle(self, rule_id: str, enabled: bool) -> str:
        token = self._adapter.prepare_rule_toggle(rule_id, enabled) if self._adapter else ""
        self.changed.emit()
        return token

    @Slot(result=str)
    def prepareManualRun(self) -> str:
        token = self._adapter.prepare_manual_run() if self._adapter else ""
        self.changed.emit()
        return token

    @Slot(str, result=bool)
    def confirmManualRun(self, token: str) -> bool:
        ok = bool(self._adapter and self._adapter.confirm_manual_run(token))
        if (ok and self._adapter and self._adapter.current_run_action_type == "start_workflow"
                and self._workflow_center):
            workflow_run_id = self._adapter.workflow_run_for_automation(self._adapter.current_run_id)
            if workflow_run_id:
                if not self._workflow_center.startAutomationRun(workflow_run_id, live_dispatch=True):
                    self._adapter.note_workflow_link_not_dispatchable(self._adapter.current_run_id)
                    ok = False
            else:
                self._adapter.note_workflow_link_not_dispatchable(self._adapter.current_run_id)
                ok = False
        self.changed.emit()
        return ok

    @Slot(str, result=bool)
    def cancelManualRun(self, token: str) -> bool:
        ok = bool(self._adapter and self._adapter.cancel_manual_run(token))
        self.changed.emit()
        return ok

    @Slot(result=bool)
    def continueQueuedRun(self) -> bool:
        ok = bool(self._adapter and self._adapter.continue_queued_run())
        self.changed.emit()
        return ok

    @Slot(result=bool)
    def refreshHistory(self) -> bool:
        result = self._adapter.refresh_history() if self._adapter else False
        self.changed.emit()
        return bool(result is not False)

    @Slot(str, result="QVariant")
    def selectRun(self, run_id: str):
        result = self._adapter.select_run(run_id) if self._adapter else None
        self.changed.emit()
        return result

    @Slot(str, result=bool)
    def declineWorkspaceConfirmation(self, run_id: str) -> bool:
        ok = bool(self._adapter and self._adapter.decline_workspace_confirmation(str(run_id)))
        self.changed.emit()
        return ok

    @Slot()
    def noteNavigationBlocked(self) -> None:
        if self._adapter:
            self._adapter.note_navigation_blocked()
        self.changed.emit()

    @Slot(result=bool)
    def prepareClose(self) -> bool:
        ok = True if self._adapter is None else self._adapter.prepare_close()
        if ok:
            self._schedule_timer.stop()
        self.changed.emit()
        return bool(ok)

    @Slot(result=bool)
    def resumeScheduleListener(self) -> bool:
        ok = bool(self.scheduleMode and self._adapter.resume_schedule_listener())
        self.changed.emit()
        return ok

    @Slot(result=bool)
    def cancelDraft(self) -> bool:
        ok = bool(self._adapter and self._adapter.cancel_draft())
        self.changed.emit()
        return ok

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
        ok = bool(self._adapter and self._adapter.confirm_intent(token))
        self.changed.emit()
        return ok

    @Slot(str, result=bool)
    def cancelIntent(self, token: str) -> bool:
        ok = bool(self._adapter and self._adapter.cancel_intent(token))
        self.changed.emit()
        return ok

    @Slot(result=bool)
    def refreshRules(self) -> bool:
        ok = bool(self._adapter and self._adapter.refresh())
        self.changed.emit()
        return ok

    @Slot(result=bool)
    def reviewUnresolved(self) -> bool:
        ok = bool(self._adapter and self._adapter.review_unresolved())
        self.changed.emit()
        return ok

    @Slot(result=bool)
    def close(self) -> bool:
        if not self._adapter:
            return True
        return bool(self._adapter.close())
