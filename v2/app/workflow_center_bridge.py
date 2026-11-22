"""Small Qt surface for isolated, disabled workflow configuration management."""

from __future__ import annotations

from PySide6.QtCore import Property, QObject, Signal, Slot


class WorkflowCenterBridge(QObject):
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
    def hasPending(self) -> bool:
        return bool(self._adapter and self._adapter.has_pending)

    @Property(str, notify=changed)
    def closePrompt(self) -> str:
        return self._adapter.close_prompt if self._adapter else "当前模式没有隔离工作流资源。"

    @Property(str, notify=changed)
    def status(self) -> str:
        return self._adapter.status if self._adapter else "当前模式未接入隔离工作流配置；不会读取正式配置。"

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

    @Slot(result=bool)
    def refresh(self) -> bool:
        result = bool(self._adapter and self._adapter.refresh())
        self.changed.emit()
        return result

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
