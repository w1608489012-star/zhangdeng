from __future__ import annotations

import secrets

from PySide6.QtCore import QObject, Property, QTimer, Signal, Slot


class ApplicationDirectLaunchBridge(QObject):
    changed = Signal()

    def __init__(self, adapter=None, parent=None):
        super().__init__(parent)
        self._adapter = adapter
        self._timer = QTimer(self)
        self._timer.setInterval(150)
        self._timer.timeout.connect(self._poll)
        self._timer.start()

    @Property(bool, notify=changed)
    def enabled(self):
        return bool(self._adapter and self._adapter.enabled)

    @Property(bool, notify=changed)
    def canPrepare(self):
        return bool(self._adapter and self._adapter.can_prepare)

    @Property(bool, notify=changed)
    def previewOpen(self):
        return bool(self._adapter and self._adapter.preview_open)

    @Property(bool, notify=changed)
    def confirmationAvailable(self):
        return bool(self._adapter and self._adapter.confirmation_available)

    @Property(bool, notify=changed)
    def busy(self):
        return bool(self._adapter and self._adapter.busy)

    @Property(bool, notify=changed)
    def unresolved(self):
        return bool(self._adapter and self._adapter.unresolved)

    @Property(bool, notify=changed)
    def navigationBlocked(self):
        return bool(self._adapter and self._adapter.navigation_blocked)

    @Property(bool, notify=changed)
    def processCreated(self):
        return bool(self._adapter and self._adapter.process_created)

    @Property(bool, notify=changed)
    def processActiveKnown(self):
        return bool(self._adapter and self._adapter.process_active is not None)

    @Property(bool, notify=changed)
    def processActive(self):
        return bool(self._adapter and self._adapter.process_active)

    @Property(int, notify=changed)
    def processId(self):
        return int(self._adapter.process_id or 0) if self._adapter else 0

    @Property(str, notify=changed)
    def state(self):
        return self._adapter.state if self._adapter else "disabled"

    @Property(str, notify=changed)
    def status(self):
        return self._adapter.status if self._adapter else "普通演示模式未连接单应用启动服务。"

    @Property("QVariantMap", notify=changed)
    def preview(self):
        return self._adapter.preview if self._adapter else {}

    @Slot(int, result=bool)
    def preparePreview(self, target_id: int):
        result = bool(self._adapter and self._adapter.prepare_preview(int(target_id)))
        self.changed.emit()
        return result

    @Slot(str, bool, result=bool)
    def confirm(self, token: str, acknowledge_warning: bool):
        if not self._adapter or not self._matches_token(token):
            return False
        result = self._adapter.confirm(str(token), bool(acknowledge_warning))
        self.changed.emit()
        return bool(result)

    @Slot(str, result=bool)
    def cancelPreview(self, token: str):
        if not self._adapter or not self._matches_token(token):
            return False
        result = self._adapter.cancel_preview(str(token))
        self.changed.emit()
        return bool(result)

    @Slot(result=bool)
    def recoverReadOnly(self):
        result = bool(self._adapter and self._adapter.recover_readonly())
        self.changed.emit()
        return result

    @Slot(result=bool)
    def prepareClose(self):
        result = bool(self._adapter and self._adapter.prepare_close()) if self._adapter else True
        self.changed.emit()
        return result

    @Slot(result=bool)
    def close(self):
        result = bool(self._adapter and self._adapter.close()) if self._adapter else True
        if result:
            self._timer.stop()
        self.changed.emit()
        return result

    def _matches_token(self, token: str) -> bool:
        if not isinstance(token, str) or not token or self._adapter is None:
            return False
        expected = str(self._adapter.preview.get("token", ""))
        return bool(expected and secrets.compare_digest(expected, token))

    def _poll(self):
        if self._adapter and self._adapter.busy:
            self._adapter.poll()
            self.changed.emit()
