"""Narrow Qt bridge for the private flash-note experiment."""
from __future__ import annotations

from concurrent.futures import Future

from PySide6.QtCore import Property, QObject, QTimer, Signal, Slot

from domain.personal_knowledge_lab import PersonalKnowledgeLabAdapter


class PersonalKnowledgeBridge(QObject):
    changed = Signal()

    def __init__(self, adapter: PersonalKnowledgeLabAdapter | None = None, parent=None):
        super().__init__(parent)
        self._adapter = adapter
        self._pending: tuple[int, Future] | None = None
        self._clear_pending: Future | None = None
        self._index_pending: tuple[int, Future] | None = None
        self._timer = QTimer(self)
        self._timer.setInterval(25)
        self._timer.timeout.connect(self._poll_search)

    @Property(bool, notify=changed)
    def enabled(self) -> bool:
        return bool(self._adapter and self._adapter.enabled)

    @Property(bool, notify=changed)
    def busy(self) -> bool:
        return bool(self._adapter and self._adapter.busy)

    @Property(bool, notify=changed)
    def dirty(self) -> bool:
        return bool(self._adapter and self._adapter.dirty)

    @Property(bool, notify=changed)
    def initialized(self) -> bool:
        return bool(self._adapter and self._adapter.initialized)

    @Property(bool, notify=changed)
    def unresolved(self) -> bool:
        return bool(self._adapter and self._adapter.unresolved)

    @Property(str, notify=changed)
    def closePrompt(self) -> str:
        return self._adapter.close_prompt if self._adapter else ""

    @Property(bool, notify=changed)
    def indexEnabled(self) -> bool:
        return bool(self._adapter and self._adapter.index_enabled)

    @Property(bool, notify=changed)
    def persistentMode(self) -> bool:
        return bool(self._adapter and self._adapter.persistent_mode)

    @Property("QVariantList", notify=changed)
    def indexDirectories(self) -> list[dict[str, object]]:
        return list(self._adapter.index_directories) if self._adapter else []

    @Property(str, notify=changed)
    def indexSelectedAlias(self) -> str:
        return self._adapter.index_selected_alias if self._adapter else ""

    @Property("QVariantMap", notify=changed)
    def indexStatus(self) -> dict[str, object]:
        return self._adapter.index_status if self._adapter else {
            "state": "disabled", "bodyAuthorized": False,
            "fileCount": 0, "textBytes": 0,
            "reason": "当前模式没有接入隔离资料索引。",
        }

    @Property("QVariantList", notify=changed)
    def indexResults(self) -> list[dict[str, str]]:
        return list(self._adapter.index_results) if self._adapter else []

    @Property("QVariantMap", notify=changed)
    def indexConfirmation(self) -> dict[str, object]:
        return self._adapter.index_confirmation if self._adapter else {}

    @Property(bool, notify=changed)
    def indexBusy(self) -> bool:
        return bool(self._adapter and self._adapter.index_busy)

    @Property(bool, notify=changed)
    def indexUnresolved(self) -> bool:
        return bool(self._adapter and self._adapter.index_unresolved)

    @Property(bool, notify=changed)
    def indexCleanupRetryAvailable(self) -> bool:
        return bool(self._adapter and self._adapter.index_cleanup_retry_available)

    @Property(str, notify=changed)
    def indexQuery(self) -> str:
        return self._adapter.index_query if self._adapter else ""

    @Property(int, notify=changed)
    def count(self) -> int:
        return self._adapter.count if self._adapter else 0

    @Property(int, notify=changed)
    def capacity(self) -> int:
        return self._adapter.capacity if self._adapter else 500

    @Property(str, notify=changed)
    def status(self) -> str:
        return self._adapter.status if self._adapter else "当前模式未接入私人闪记；不会读取或创建私人资料库。"

    @Property(str, notify=changed)
    def state(self) -> str:
        return self._adapter.state if self._adapter else "disabled"

    @Property("QVariantList", notify=changed)
    def rows(self) -> list[dict[str, object]]:
        return list(self._adapter.rows) if self._adapter else []

    @Property(str, notify=changed)
    def selectedToken(self) -> str:
        return self._adapter.selected_token if self._adapter else ""

    @Property(str, notify=changed)
    def draftTitle(self) -> str:
        return self._adapter.draft_title if self._adapter else ""

    @Property(str, notify=changed)
    def draftBody(self) -> str:
        return self._adapter.draft_body if self._adapter else ""

    @Property(str, notify=changed)
    def draftTagsText(self) -> str:
        return ", ".join(self._adapter.draft_tags) if self._adapter else ""

    @Property(str, notify=changed)
    def draftSource(self) -> str:
        return self._adapter.draft_source if self._adapter else ""

    @Property("QVariantMap", notify=changed)
    def confirmation(self) -> dict[str, object]:
        return self._adapter.preview if self._adapter else {}

    @Slot()
    def refresh(self) -> None:
        if self._adapter:
            self._safe_call(self._adapter.refresh)
        self.changed.emit()

    @Slot(str)
    def search(self, query: str) -> None:
        if not self._adapter:
            self.changed.emit()
            return
        try:
            generation, future = self._adapter.begin_search(query)
            if future is not None:
                self._pending = (generation, future)
                self._timer.start()
        except BaseException:
            pass
        self.changed.emit()

    @Slot()
    def _poll_search(self) -> None:
        changed = False
        if self._pending is not None:
            generation, future = self._pending
            if future.done():
                self._pending = None
                if self._adapter:
                    self._safe_call(lambda: self._adapter.finish_search(generation, future))
                changed = True
        if self._clear_pending is not None and self._clear_pending.done():
            future = self._clear_pending
            self._clear_pending = None
            if self._adapter:
                self._safe_call(lambda: self._adapter.finish_clear(future))
            changed = True
        if self._index_pending is not None:
            generation, future = self._index_pending
            if future.done():
                self._index_pending = None
                if self._adapter:
                    self._safe_call(lambda: self._adapter.finish_index_job(generation, future))
                changed = True
        if self._pending is None and self._clear_pending is None and self._index_pending is None:
            self._timer.stop()
        if changed:
            self.changed.emit()

    def _start_index_poll(self) -> None:
        if self._adapter is None:
            self.changed.emit()
            return
        future = self._adapter._index_future
        if future is not None:
            self._index_pending = (self._adapter._index_job_generation, future)
            self._timer.start()
        self.changed.emit()

    @Slot(str)
    def selectIndexDirectory(self, alias: str) -> bool:
        result = self._safe_call(lambda: self._adapter.select_index_directory(alias)) if self._adapter else False
        self._start_index_poll()
        return bool(result)

    @Slot(str, bool, result="QVariantMap")
    def previewIndexDirectoryAuthorization(self, alias: str, recursive: bool = False) -> dict[str, object]:
        result = self._safe_call(
            lambda: self._adapter.preview_index_directory_authorization(alias, recursive),
        ) if self._adapter else {}
        self.changed.emit()
        return dict(result or {})

    @Slot(str, result=bool)
    def confirmIndexDirectoryAuthorization(self, token: str) -> bool:
        result = self._safe_call(
            lambda: self._adapter.confirm_index_directory_authorization(token),
        ) if self._adapter else False
        self.changed.emit()
        return bool(result)

    @Slot(result="QVariantMap")
    def previewIndexBodyConsent(self) -> dict[str, object]:
        result = self._safe_call(self._adapter.preview_index_body_consent) if self._adapter else {}
        self.changed.emit()
        return dict(result or {})

    @Slot(str, result=bool)
    def confirmIndexBodyConsent(self, token: str) -> bool:
        result = self._safe_call(
            lambda: self._adapter.confirm_index_body_consent(token),
        ) if self._adapter else False
        self.changed.emit()
        return bool(result)

    @Slot(str, result=bool)
    def cancelIndexConfirmation(self, token: str) -> bool:
        result = self._safe_call(
            lambda: self._adapter.cancel_index_confirmation(token),
        ) if self._adapter else False
        self.changed.emit()
        return bool(result)

    @Slot(result=bool)
    def refreshIndexStatus(self) -> bool:
        result = self._safe_call(self._adapter.refresh_index_status) if self._adapter else False
        self._start_index_poll()
        return bool(result)

    @Slot(result=bool)
    def startIndexBuild(self) -> bool:
        result = self._safe_call(self._adapter.start_index_build) if self._adapter else False
        self._start_index_poll()
        return bool(result)

    @Slot(result="QVariantMap")
    def previewIndexBuild(self) -> dict[str, object]:
        result = self._safe_call(self._adapter.preview_index_build) if self._adapter else {}
        self.changed.emit()
        return dict(result or {})

    @Slot(str, result=bool)
    def confirmIndexBuild(self, token: str) -> bool:
        result = self._safe_call(lambda: self._adapter.confirm_index_build(token)) if self._adapter else False
        self._start_index_poll()
        return bool(result)

    @Slot(result=bool)
    def cancelIndexBuild(self) -> bool:
        result = self._safe_call(self._adapter.cancel_index_build) if self._adapter else False
        self.changed.emit()
        return bool(result)

    @Slot(str, result=bool)
    def searchIndex(self, query: str) -> bool:
        result = self._safe_call(lambda: self._adapter.search_index(query)) if self._adapter else False
        self._start_index_poll()
        return bool(result)

    @Slot(str, result="QVariantMap")
    def previewIndexSourceOpen(self, resultToken: str) -> dict[str, object]:
        result = self._safe_call(
            lambda: self._adapter.preview_index_source_open(resultToken),
        ) if self._adapter else {}
        self.changed.emit()
        return dict(result or {})

    @Slot(str, result=bool)
    def confirmIndexSourceOpen(self, token: str) -> bool:
        result = self._safe_call(
            lambda: self._adapter.confirm_index_source_open(token),
        ) if self._adapter else False
        self.changed.emit()
        return bool(result)

    @Slot(str, result=bool)
    def cancelIndexSourceOpen(self, token: str) -> bool:
        result = self._safe_call(
            lambda: self._adapter.cancel_index_source_open(token),
        ) if self._adapter else False
        self.changed.emit()
        return bool(result)

    @Slot(str, result=bool)
    def setIndexQuery(self, query: str) -> bool:
        result = self._safe_call(lambda: self._adapter.set_index_query(query)) if self._adapter else False
        self.changed.emit()
        return bool(result)

    @Slot(result=bool)
    def revokeIndexBodyConsent(self) -> bool:
        result = self._safe_call(self._adapter.revoke_index_body_consent) if self._adapter else False
        self._start_index_poll()
        return bool(result)

    @Slot(result="QVariantMap")
    def previewIndexBodyRevoke(self) -> dict[str, object]:
        result = self._safe_call(self._adapter.preview_index_body_revoke) if self._adapter else {}
        self.changed.emit()
        return dict(result or {})

    @Slot(str, result=bool)
    def confirmIndexBodyRevoke(self, token: str) -> bool:
        result = self._safe_call(lambda: self._adapter.confirm_index_body_revoke(token)) if self._adapter else False
        self._start_index_poll()
        return bool(result)

    @Slot(result=bool)
    def revokeIndexDirectorySearch(self) -> bool:
        result = self._safe_call(self._adapter.revoke_index_directory_search) if self._adapter else False
        self._start_index_poll()
        return bool(result)

    @Slot(result="QVariantMap")
    def previewIndexDirectoryRevoke(self) -> dict[str, object]:
        result = self._safe_call(self._adapter.preview_index_directory_revoke) if self._adapter else {}
        self.changed.emit()
        return dict(result or {})

    @Slot(str, result=bool)
    def confirmIndexDirectoryRevoke(self, token: str) -> bool:
        result = self._safe_call(lambda: self._adapter.confirm_index_directory_revoke(token)) if self._adapter else False
        self._start_index_poll()
        return bool(result)

    @Slot(result="QVariantMap")
    def previewIndexCleanupRetry(self) -> dict[str, object]:
        result = self._safe_call(self._adapter.preview_index_cleanup_retry) if self._adapter else {}
        self.changed.emit()
        return dict(result or {})

    @Slot(str, result=bool)
    def confirmIndexCleanupRetry(self, token: str) -> bool:
        result = self._safe_call(lambda: self._adapter.confirm_index_cleanup_retry(token)) if self._adapter else False
        self._start_index_poll()
        return bool(result)

    @Slot(bool, result=bool)
    def setIndexViewActive(self, active: bool) -> bool:
        result = self._safe_call(lambda: self._adapter.set_index_view_active(active)) if self._adapter else False
        self.changed.emit()
        return bool(result)

    @Slot(result=bool)
    def verifyIndexState(self) -> bool:
        result = self._safe_call(self._adapter.verify_index_state) if self._adapter else False
        self._start_index_poll()
        return bool(result)

    @Slot(str, bool)
    def selectNote(self, token: str, discardDirty: bool = False) -> bool:
        result = self._safe_call(lambda: self._adapter.select_note(token, discard_dirty=discardDirty)) if self._adapter else False
        self.changed.emit()
        return bool(result)

    @Slot(bool)
    def newNote(self, discardDirty: bool = False) -> bool:
        result = self._safe_call(lambda: self._adapter.new_note(discard_dirty=discardDirty)) if self._adapter else False
        self.changed.emit()
        return bool(result)

    @Slot(str, result=bool)
    def importClipboardDraft(self, text: str) -> bool:
        result = self._safe_call(
            lambda: self._adapter.import_clipboard_text_to_draft(str(text))
        ) if self._adapter else False
        self.changed.emit()
        return bool(result)

    @Slot(str)
    def editTitle(self, value: str) -> None:
        if self._adapter:
            self._safe_call(lambda: self._adapter.edit_draft(title=value))
        self.changed.emit()

    @Slot(str)
    def editBody(self, value: str) -> None:
        if self._adapter:
            self._safe_call(lambda: self._adapter.edit_draft(body=value))
        self.changed.emit()

    @Slot(str)
    def editTags(self, value: str) -> None:
        if self._adapter:
            tags = tuple(part.strip() for part in value.replace("，", ",").split(","))
            self._safe_call(lambda: self._adapter.edit_draft(tags=tags))
        self.changed.emit()

    @Slot(str)
    def editSource(self, value: str) -> None:
        if self._adapter:
            self._safe_call(lambda: self._adapter.edit_draft(source_note=value))
        self.changed.emit()

    @Slot()
    def prepareSave(self) -> None:
        if self._adapter:
            self._safe_call(self._adapter.preview_save)
        self.changed.emit()

    @Slot(str, result=bool)
    def confirmSave(self, token: str) -> bool:
        result = self._safe_call(lambda: self._adapter.confirm_save(token)) if self._adapter else False
        self.changed.emit()
        return bool(result)

    @Slot(result=bool)
    def prepareDelete(self) -> bool:
        result = self._safe_call(self._adapter.prepare_delete) if self._adapter else {}
        self.changed.emit()
        return bool(result)

    @Slot(str, result=bool)
    def confirmDelete(self, token: str) -> bool:
        result = self._safe_call(lambda: self._adapter.confirm_delete(token)) if self._adapter else False
        self.changed.emit()
        return bool(result)

    @Slot(result=bool)
    def prepareClear(self) -> bool:
        result = self._safe_call(self._adapter.prepare_clear) if self._adapter else {}
        self.changed.emit()
        return bool(result)

    @Slot(str, result=bool)
    def confirmClear(self, token: str) -> bool:
        result = self._safe_call(lambda: self._adapter.confirm_clear(token)) if self._adapter else False
        if result and self._adapter and self._adapter._clear_future is not None:
            self._clear_pending = self._adapter._clear_future
            self._timer.start()
        self.changed.emit()
        return bool(result)

    @Slot(str)
    def cancelConfirmation(self, token: str) -> None:
        if self._adapter:
            self._safe_call(lambda: self._adapter.cancel_confirmation(token))
        self.changed.emit()

    @Slot()
    def discardDraft(self) -> None:
        if self._adapter:
            self._safe_call(self._adapter.discard_draft)
        self.changed.emit()

    @Slot()
    def verifyUncertain(self) -> bool:
        result = self._safe_call(self._adapter.verify_uncertain) if self._adapter else False
        self.changed.emit()
        return bool(result)

    @Slot(result=bool)
    def prepareClose(self) -> bool:
        result = self._safe_call(self._adapter.prepare_close) if self._adapter else True
        self.changed.emit()
        return bool(result)

    @Slot()
    def beginShutdown(self) -> None:
        if self._adapter:
            self._safe_call(self._adapter.begin_shutdown)
        self.changed.emit()

    @Property(bool, notify=changed)
    def shutdownReady(self) -> bool:
        return self._adapter.shutdown_ready if self._adapter else True

    @Slot(result=bool)
    def confirmAbandonTemporaryRecord(self) -> bool:
        result = self._safe_call(self._adapter.confirm_abandon_temporary_record) if self._adapter else False
        self.changed.emit()
        return bool(result)

    @Slot(bool)
    def setPageActive(self, active: bool) -> bool:
        if not self._adapter:
            return False
        if active:
            result = self._safe_call(self._adapter.activate)
        else:
            result = self._safe_call(self._adapter.leave_page)
        self.changed.emit()
        return bool(result)

    def clearTransientState(self) -> bool:
        if self._adapter:
            result = self._safe_call(self._adapter.leave_page)
            self.changed.emit()
            return bool(result)
        return True

    def close(self) -> bool:
        self._timer.stop()
        if self._adapter:
            if not self._adapter.close():
                self.changed.emit()
                return False
            self._adapter = None
        self.changed.emit()
        return True

    @staticmethod
    def _safe_call(callback):
        try:
            return callback()
        except BaseException:
            return False
