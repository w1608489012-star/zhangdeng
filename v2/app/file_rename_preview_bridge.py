"""Qt bridge for safe synthetic-file rename previews; exposes no paths or V1 IDs."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import Property, QObject, QTimer, Signal, Slot

if TYPE_CHECKING:
    from domain.file_rename_preview import FileRenamePreviewAdapter
    from file_search_bridge import FileSearchBridge


class FileRenamePreviewBridge(QObject):
    changed = Signal()

    def __init__(self, adapter: FileRenamePreviewAdapter | None = None,
                 search_bridge: FileSearchBridge | None = None, shell=None, parent=None):
        super().__init__(parent)
        self.adapter = adapter
        self.search_bridge = search_bridge
        self.shell = shell
        self._closed = False
        self._expiry_timer = QTimer(self)
        self._expiry_timer.setSingleShot(True)
        self._expiry_timer.timeout.connect(self._expire_preview)
        if self.search_bridge is not None:
            self.search_bridge.changed.connect(self._on_search_changed)
        if self.shell is not None:
            self.shell.add_navigation_guard(self._before_navigation)

    @Property(bool, notify=changed)
    def enabled(self) -> bool:
        return self.adapter is not None and not self._closed

    @Property(bool, notify=changed)
    def readOnlyMode(self) -> bool:
        return bool(self.adapter and getattr(self.adapter, "read_only_mode", False))

    @Property(str, notify=changed)
    def lifecycle(self) -> str:
        return self.adapter.lifecycle if self.adapter is not None else "disabled"

    @Property(str, notify=changed)
    def status(self) -> str:
        if self.adapter is not None:
            return self.adapter.status
        return "当前模式没有连接重命名预览；不会创建文件计划。"

    @Property(str, notify=changed)
    def ruleMode(self) -> str:
        return self.adapter.rule_mode if self.adapter is not None else "prefix"

    @Property(str, notify=changed)
    def ruleValue(self) -> str:
        return self.adapter.rule.value if self.adapter is not None else "copy-"

    @Property(str, notify=changed)
    def replacementValue(self) -> str:
        return self.adapter.rule.replacement if self.adapter is not None else ""

    @Property(int, notify=changed)
    def selectedCount(self) -> int:
        return self.adapter.selected_count if self.adapter is not None else 0

    @Property(int, notify=changed)
    def conflictCount(self) -> int:
        return self.adapter.conflict_count if self.adapter is not None else 0

    @Property(bool, notify=changed)
    def conflictCountKnown(self) -> bool:
        return bool(self.adapter and self.adapter.conflict_count_known)

    @Property(int, notify=changed)
    def omittedCount(self) -> int:
        return self.adapter.omitted_count if self.adapter is not None else 0

    @Property(int, notify=changed)
    def historicalPlanVersion(self) -> int:
        return self.adapter.historical_plan_version if self.adapter is not None else 0

    @Property(int, notify=changed)
    def historicalConflictCount(self) -> int:
        return self.adapter.historical_conflict_count if self.adapter is not None else 0

    @Property(int, notify=changed)
    def historicalOmittedCount(self) -> int:
        return self.adapter.historical_omitted_count if self.adapter is not None else 0

    @Property(bool, notify=changed)
    def historicalConflictCountKnown(self) -> bool:
        return bool(self.adapter and self.adapter.historical_conflict_count_known)

    @Property(bool, notify=changed)
    def hasCurrentPlan(self) -> bool:
        return bool(self.adapter and self.adapter.has_current_plan)

    @Property(bool, notify=changed)
    def hasUnresolvedPlan(self) -> bool:
        return bool(self.adapter and self.adapter.has_unresolved_plan)

    @Property(int, notify=changed)
    def planVersion(self) -> int:
        return self.adapter.plan_version if self.adapter is not None else 0

    @Property(bool, notify=changed)
    def cancellationVerified(self) -> bool:
        return bool(self.adapter and self.adapter.cancellation_verified)

    @Property(bool, notify=changed)
    def canGenerate(self) -> bool:
        return bool(self.adapter and not self._closed and self.adapter.can_generate)

    @Property(bool, notify=changed)
    def canCancel(self) -> bool:
        return bool(self.adapter and not self._closed and self.adapter.can_cancel)

    @Property("QVariantList", notify=changed)
    def items(self) -> list[dict[str, str]]:
        return list(self.adapter.items) if self.adapter is not None else []

    @Slot(str, str, str)
    def setRule(self, mode: str, value: str, replacement: str) -> None:
        if self.adapter is not None and not self._closed:
            self.adapter.set_rule(mode, value, replacement)
        self._emit_changed()

    @Slot()
    def generatePreview(self) -> None:
        if self.adapter is not None and not self._closed:
            self.adapter.generate_preview()
            ttl = int(getattr(self.adapter, "preview_ttl_ms", 0) or 0)
            if ttl > 0 and self.adapter.has_current_plan:
                self._expiry_timer.start(ttl)
            else:
                self._expiry_timer.stop()
        self._emit_changed()

    @Slot()
    def cancelPreview(self) -> None:
        self._expiry_timer.stop()
        if self.adapter is not None and not self._closed:
            self.adapter.cancel_preview()
        self._emit_changed()

    @Slot(str, bool)
    def toggleResultSelection(self, selection_key: str, selected: bool) -> None:
        if self.search_bridge is not None:
            self.search_bridge.toggleResultSelection(selection_key, selected)
        self._emit_changed()

    @Slot()
    def shutdown(self) -> None:
        if self._closed:
            return
        self._closed = True
        self._expiry_timer.stop()
        if self.adapter is not None:
            self.adapter.close()
        self.changed.emit()

    @Slot()
    def _on_search_changed(self) -> None:
        if self.adapter is not None and not self._closed:
            handler = getattr(self.adapter, "on_search_changed", None)
            if callable(handler):
                handler()
            if not self.adapter.has_current_plan:
                self._expiry_timer.stop()
        self.changed.emit()

    @Slot()
    def _expire_preview(self) -> None:
        if self.adapter is not None and not self._closed:
            expire = getattr(self.adapter, "expire_preview", None)
            if callable(expire):
                expire()
        self.changed.emit()

    def _before_navigation(self) -> bool:
        if self.adapter is None or self._closed:
            return True
        if self.shell is not None and self.shell.currentPage != "files":
            return True
        allowed = self.adapter.guard_before_source_change()
        self._emit_changed()
        return allowed

    def _emit_changed(self) -> None:
        self.changed.emit()
        if self.search_bridge is not None:
            self.search_bridge.changed.emit()
