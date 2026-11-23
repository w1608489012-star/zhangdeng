"""Narrow Qt bridge for isolated V1-backed automation-rule configuration."""

from __future__ import annotations

from PySide6.QtCore import Property, QObject, Signal, Slot


class AutomationRuleBridge(QObject):
    changed = Signal()

    def __init__(self, adapter=None, parent=None):
        super().__init__(parent)
        self._adapter = adapter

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
        return bool(self._adapter and self._adapter.manual_run_enabled)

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

    @Slot()
    def noteNavigationBlocked(self) -> None:
        if self._adapter:
            self._adapter.note_navigation_blocked()
        self.changed.emit()

    @Slot(result=bool)
    def prepareClose(self) -> bool:
        ok = True if self._adapter is None else self._adapter.prepare_close()
        self.changed.emit()
        return bool(ok)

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
