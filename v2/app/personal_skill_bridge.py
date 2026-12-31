"""Narrow Qt bridge for isolated personal skill cards."""
from __future__ import annotations

from PySide6.QtCore import Property, QObject, Signal, Slot


class PersonalSkillBridge(QObject):
    changed = Signal()

    def __init__(self, adapter=None, parent=None):
        super().__init__(parent)
        self._adapter = adapter
        self._status = "当前模式未接入个人技能卡；不会读取正式个人配置。"
        self._bridge_error = False
        self._execution_bridge = None

    def set_adapter(self, adapter) -> None:
        self._adapter = adapter
        self._bridge_error = False
        self.changed.emit()

    def bind_workspace_execution(self, execution_bridge) -> None:
        self._execution_bridge = execution_bridge
        if execution_bridge is not None:
            execution_bridge.changed.connect(self._execution_changed)

    def _execution_changed(self) -> None:
        self.changed.emit()

    @Property(bool, notify=changed)
    def enabled(self) -> bool:
        return bool(self._adapter and self._adapter.enabled)

    @Property(bool, notify=changed)
    def unresolved(self) -> bool:
        return bool(self._adapter and self._adapter.unresolved)

    @Property(bool, notify=changed)
    def writable(self) -> bool:
        return bool(self._adapter and self._adapter.writable and not self._bridge_error)

    @Property(bool, notify=changed)
    def persistentWorkspaceBinding(self) -> bool:
        return bool(self._adapter and self._adapter.persistent_workspace_binding)

    @Property(bool, notify=changed)
    def workspaceExecutionActive(self) -> bool:
        return bool(self._adapter and self._adapter.workspace_execution_active)

    @Property(str, notify=changed)
    def closePrompt(self) -> str:
        return self._adapter.close_prompt if self._adapter else ""

    @Property("QVariantList", notify=changed)
    def cards(self) -> list[dict[str, object]]:
        return self._adapter.cards if self._adapter else []

    @property
    def favoriteTargets(self) -> list[dict[str, object]]:
        """Python-side stable identity view consumed only by FavoritesBridge."""
        return self._adapter.favorite_targets if self._adapter else []

    def selectByStableId(self, card_id: str) -> bool:
        if not self._adapter or self._bridge_error:
            return False
        try:
            selected = bool(self._adapter.select_by_stable_id(str(card_id)))
            if selected:
                self.changed.emit()
            return selected
        except Exception:
            self._bridge_error = True
            self._status = "个人技能状态无法安全核验；没有选择收藏目标。"
            self.changed.emit()
            return False

    @Property("QVariantList", notify=changed)
    def targetChoices(self) -> list[dict[str, object]]:
        return self._adapter.target_choices if self._adapter else []

    @Property("QVariantList", notify=changed)
    def workspaceChoices(self) -> list[dict[str, object]]:
        return self._adapter.workspace_choices if self._adapter else []

    @Property("QVariantMap", notify=changed)
    def preview(self) -> dict[str, object]:
        return self._adapter.preview if self._adapter else {}

    @Property(str, notify=changed)
    def status(self) -> str:
        if self._bridge_error:
            return self._status
        return self._adapter.status if self._adapter else self._status

    @Property(str, notify=changed)
    def state(self) -> str:
        if self._bridge_error and not (self._adapter and self._adapter.unresolved):
            return "blocked"
        return self._adapter.state if self._adapter else "disabled"

    @Property(str, notify=changed)
    def selectedToken(self) -> str:
        return self._adapter.selected_token if self._adapter else ""

    @Slot(str, result=bool)
    def refresh(self, selectedToken: str = "") -> bool:
        result = self._call(lambda: self._adapter.refresh(selectedToken), allow_blocked=True) if self._adapter else False
        if result:
            self._bridge_error = False
        self.changed.emit()
        return bool(result)

    @Slot(str, result=bool)
    def selectCard(self, token: str) -> bool:
        result = bool(self._adapter and self._adapter.select_card(token))
        self.changed.emit()
        return result

    @Slot(str, result="QVariantMap")
    def beginEdit(self, token: str) -> dict[str, object]:
        result = self._call(lambda: self._adapter.begin_edit(token)) if self._adapter else {}
        self.changed.emit()
        return dict(result or {})

    @Slot(str, str, "QVariantList", result=bool)
    def createCard(self, name: str, description: str, targetTokens: list) -> bool:
        result = self._call(lambda: self._adapter.create_card(name, description, list(targetTokens))) if self._adapter else False
        self.changed.emit()
        return bool(result)

    @Slot(str, str, "QVariantList", str, result=bool)
    def createBoundCard(self, name: str, description: str, targetTokens: list,
                        workspaceToken: str) -> bool:
        result = self._call(lambda: self._adapter.create_card(
            name, description, list(targetTokens), str(workspaceToken),
        )) if self._adapter else False
        self.changed.emit()
        return bool(result)

    @Slot(str, str, str, str, "QVariantList", result=bool)
    def createWorkflowCard(self, templateKey: str, name: str, description: str,
                           approvalPrompt: str, workspaceTokens: list) -> bool:
        result = self._call(lambda: self._adapter.create_workflow_card(
            templateKey, name, description, approvalPrompt, list(workspaceTokens),
        )) if self._adapter else False
        self.changed.emit()
        return bool(result)

    @Slot(str, str, "QVariantList", "QVariantList", result=bool)
    def createStructuredWorkflowCard(self, name: str, description: str,
                                     workflowSteps: list, workspaceTokens: list) -> bool:
        result = self._call(lambda: self._adapter.create_structured_workflow_card(
            str(name), str(description), list(workflowSteps), list(workspaceTokens),
        )) if self._adapter else False
        self.changed.emit()
        return bool(result)

    @Slot(str, str, str, "QVariantList", result=bool)
    def updateCard(self, token: str, name: str, description: str, targetTokens: list) -> bool:
        result = self._call(lambda: self._adapter.update_card(
            token, name, description, list(targetTokens),
        )) if self._adapter else False
        self.changed.emit()
        return bool(result)

    @Slot(str, str, str, "QVariantList", str, result=bool)
    def updateBoundCard(self, token: str, name: str, description: str,
                        targetTokens: list, workspaceToken: str) -> bool:
        result = self._call(lambda: self._adapter.update_card(
            token, name, description, list(targetTokens), str(workspaceToken),
        )) if self._adapter else False
        self.changed.emit()
        return bool(result)

    @Slot(str, str, str, str, str, "QVariantList", result=bool)
    def updateWorkflowCard(self, token: str, templateKey: str, name: str, description: str,
                           approvalPrompt: str, workspaceTokens: list) -> bool:
        result = self._call(lambda: self._adapter.update_workflow_card(
            token, templateKey, name, description, approvalPrompt, list(workspaceTokens),
        )) if self._adapter else False
        self.changed.emit()
        return bool(result)

    @Slot(str, str, str, "QVariantList", "QVariantList", result=bool)
    def updateStructuredWorkflowCard(self, token: str, name: str, description: str,
                                     workflowSteps: list, workspaceTokens: list) -> bool:
        result = self._call(lambda: self._adapter.update_structured_workflow_card(
            str(token), str(name), str(description), list(workflowSteps), list(workspaceTokens),
        )) if self._adapter else False
        self.changed.emit()
        return bool(result)

    @Slot(str, result=bool)
    def copyCard(self, token: str) -> bool:
        result = self._call(lambda: self._adapter.copy_card(token)) if self._adapter else False
        self.changed.emit()
        return bool(result)

    @Slot(str, bool, result=bool)
    def setCardEnabled(self, token: str, enabled: bool) -> bool:
        result = self._call(lambda: self._adapter.set_enabled(token, enabled)) if self._adapter else False
        self.changed.emit()
        return bool(result)

    @Slot(str, bool, result=bool)
    def deleteCard(self, token: str, confirmed: bool) -> bool:
        result = self._call(lambda: self._adapter.delete_card(token, confirmed)) if self._adapter else False
        self.changed.emit()
        return bool(result)

    @Slot(str, str, result="QVariantMap")
    def prepareInvocation(self, token: str, outputName: str) -> dict[str, object]:
        result = self._call(lambda: self._adapter.prepare_invocation(token, outputName)) if self._adapter else {}
        self.changed.emit()
        return dict(result or {})

    @Slot(str, str, str, result="QVariantMap")
    def prepareWorkflowInvocation(self, token: str, outputName: str,
                                  workspaceToken: str) -> dict[str, object]:
        result = self._call(lambda: self._adapter.prepare_invocation(
            token, outputName, workspaceToken,
        )) if self._adapter else {}
        self.changed.emit()
        return dict(result or {})

    @Slot(str, result=bool)
    def cancelPreview(self, token: str) -> bool:
        result = self._call(lambda: self._adapter.cancel_preview(token)) if self._adapter else False
        self.changed.emit()
        return bool(result)

    @Slot(str, result=bool)
    def confirmInvocation(self, token: str) -> bool:
        result = self._call(lambda: self._adapter.confirm_invocation(token)) if self._adapter else False
        self.changed.emit()
        return bool(result)

    @Slot(result=bool)
    def verifyUnknown(self) -> bool:
        result = self._call(self._adapter.verify_unknown) if self._adapter else False
        self.changed.emit()
        return bool(result)

    @Slot(bool, result=bool)
    def setPageActive(self, active: bool) -> bool:
        result = self._call(lambda: self._adapter.set_page_active(active)) if self._adapter else False
        self.changed.emit()
        return bool(result)

    @Slot(result=bool)
    def prepareClose(self) -> bool:
        result = self._call(self._adapter.prepare_close) if self._adapter else True
        self.changed.emit()
        return bool(result)

    @Slot(result=bool)
    def confirmAbandonTemporaryRecord(self) -> bool:
        result = self._call(self._adapter.confirm_abandon) if self._adapter else True
        self.changed.emit()
        return bool(result)

    def _call(self, operation, *, allow_blocked: bool = False):
        if self._bridge_error and not allow_blocked:
            return False
        try:
            return operation()
        except Exception:
            self._bridge_error = True
            self._status = "技能卡状态无法安全读取；本次操作已阻止，请刷新复核。"
            return False
