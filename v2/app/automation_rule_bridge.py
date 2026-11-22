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
