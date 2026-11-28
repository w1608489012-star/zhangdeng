"""Narrow Qt bridge for explicit per-application selection and authorization."""
from __future__ import annotations

from PySide6.QtCore import QObject, Property, Signal, Slot


class UserApplicationWorkspaceBridge(QObject):
    changed = Signal()

    def __init__(self, adapter=None, parent=None):
        super().__init__(parent)
        self.adapter = adapter

    @Property(bool, notify=changed)
    def enabled(self):
        return bool(self.adapter and self.adapter.enabled)

    @Property(str, notify=changed)
    def status(self):
        return self.adapter.status if self.adapter else "当前模式未开放本机应用登记。"

    @Property(str, notify=changed)
    def selectedName(self):
        return self.adapter.selected_name if self.adapter else ""

    @Property(int, notify=changed)
    def selectedTargetId(self):
        target_id = self.adapter.target_id if self.adapter else None
        return int(target_id or 0)

    @Property("QVariantList", notify=changed)
    def registeredTargets(self):
        return [dict(item) for item in self.adapter.registered_targets] if self.adapter else []

    @Property(bool, notify=changed)
    def registered(self):
        return bool(self.adapter and self.adapter.registered)

    @Property(bool, notify=changed)
    def authorized(self):
        return bool(self.adapter and self.adapter.authorized)

    @Property(bool, notify=changed)
    def unresolved(self):
        return bool(self.adapter and self.adapter.unresolved)

    @Property(bool, notify=changed)
    def canRegister(self):
        return bool(self.adapter and self.adapter.can_register)

    @Property(bool, notify=changed)
    def canAddToWorkspace(self):
        return bool(self.adapter and self.adapter.can_add_to_workspace)

    @Property(bool, notify=changed)
    def canAuthorize(self):
        return bool(self.adapter and self.adapter.can_authorize)

    @Property(bool, notify=changed)
    def canAuthorizeStandalone(self):
        return bool(self.adapter and self.adapter.can_authorize_standalone)

    @Property(bool, notify=changed)
    def canRevoke(self):
        return bool(self.adapter and self.adapter.can_revoke)

    @Slot(str, result=bool)
    def selectExecutable(self, path: str) -> bool:
        ok = bool(self.adapter and self.adapter.select_executable(path))
        self.changed.emit()
        return ok

    @Slot(int, result=bool)
    def selectRegisteredTarget(self, target_id: int) -> bool:
        ok = bool(self.adapter and self.adapter.select_registered_target(int(target_id)))
        self.changed.emit()
        return ok

    @Slot(result=bool)
    def registerSelected(self) -> bool:
        ok = bool(self.adapter and self.adapter.register_selected())
        self.changed.emit()
        return ok

    @Slot(result=bool)
    def addSelectedTargetToWorkspace(self) -> bool:
        ok = bool(self.adapter and self.adapter.add_selected_target_to_workspace())
        self.changed.emit()
        return ok

    @Slot(result=bool)
    def authorizeSelectedTarget(self) -> bool:
        ok = bool(self.adapter and self.adapter.authorize_selected_target())
        self.changed.emit()
        return ok

    @Slot(result=bool)
    def authorizeSelectedTargetStandalone(self) -> bool:
        ok = bool(self.adapter and self.adapter.authorize_selected_target_standalone())
        self.changed.emit()
        return ok

    @Slot(result=bool)
    def revokeSelectedTarget(self) -> bool:
        ok = bool(self.adapter and self.adapter.revoke_selected_target())
        self.changed.emit()
        return ok

    @Slot(result=bool)
    def recheck(self) -> bool:
        ok = bool(self.adapter and self.adapter.recheck())
        self.changed.emit()
        return ok
