"""Narrow Qt bridge for FILE-CORE01; it never exposes paths, task IDs or permits."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import Property, QObject, QTimer, Signal, Slot

if TYPE_CHECKING:
    from domain.file_search import FileSearchAdapter


class FileSearchBridge(QObject):
    changed = Signal()

    def __init__(self, adapter: FileSearchAdapter | None = None, shell=None, parent=None):
        super().__init__(parent)
        self.adapter = adapter
        self.shell = shell
        self._closed = False
        self._disabled_status = "当前模式尚未接入文件搜索；当前没有读取任何目录，也不会扫描任何目录。"
        self._timer = QTimer(self)
        self._timer.setInterval(80)
        self._timer.timeout.connect(self._poll)
        if self.shell is not None:
            self.shell.changed.connect(self._on_shell_changed)

    @Property(bool, notify=changed)
    def enabled(self) -> bool:
        return self.adapter is not None and not self._closed

    @Property("QVariantList", notify=changed)
    def directories(self) -> list[dict[str, object]]:
        return list(self.adapter.directories) if self.adapter is not None else []

    @Property(bool, notify=changed)
    def persistentMode(self) -> bool:
        return bool(self.adapter and self.adapter.persistent_mode)

    @Property(bool, notify=changed)
    def renameCapabilityEnabled(self) -> bool:
        return bool(self.adapter and self.adapter.rename_capability_enabled)

    @Property("QVariantMap", notify=changed)
    def pendingAuthorization(self) -> dict[str, object]:
        return dict(self.adapter.pending_authorization) if self.adapter is not None else {}

    @Property(bool, notify=changed)
    def hasUnresolvedDirectoryOperation(self) -> bool:
        return bool(self.adapter and self.adapter.has_unresolved_directory_operation)

    @Property(int, notify=changed)
    def selectedDirectoryIndex(self) -> int:
        return self.adapter.selected_directory_index if self.adapter is not None else 0

    @Property(str, notify=changed)
    def selectedScope(self) -> str:
        if self.adapter is None:
            return ""
        selected = next((item for item in self.adapter.directories
                         if item["selection_index"] == self.adapter.selected_directory_index), None)
        return str(selected["scope_label"]) if selected is not None else ""

    @Property(str, notify=changed)
    def selectedAuthorizationStatus(self) -> str:
        if self.adapter is None:
            return "未接入"
        selected = next((item for item in self.adapter.directories
                         if item["selection_index"] == self.adapter.selected_directory_index), None)
        return str(selected["authorization_status"]) if selected is not None else "未选择目录"

    @Property(bool, notify=changed)
    def selectedRegistered(self) -> bool:
        selected = self._selected_record()
        return bool(selected and selected.get("registered", False))

    @Property(bool, notify=changed)
    def selectedActive(self) -> bool:
        selected = self._selected_record()
        return bool(selected and selected.get("active", False))

    @Property(bool, notify=changed)
    def selectedSearchAuthorized(self) -> bool:
        selected = self._selected_record()
        return bool(selected and selected.get("search_authorized", False))

    @Property(bool, notify=changed)
    def selectedOpenDirectoryAuthorized(self) -> bool:
        selected = self._selected_record()
        return bool(selected and selected.get("open_directory_authorized", False))

    @Property(bool, notify=changed)
    def selectedLocationEnabled(self) -> bool:
        selected = self._selected_record()
        return bool(selected and selected.get("location_enabled", False))

    @Property(bool, notify=changed)
    def canManageSelectedDirectory(self) -> bool:
        return bool(self.adapter and self.adapter.persistent_mode and not self.adapter.busy
                    and not self.adapter.has_unresolved_directory_operation)

    @Property(bool, notify=changed)
    def selectedRenameEnabled(self) -> bool:
        return bool(self.adapter and self.adapter.selected_directory_rename_enabled)

    def _selected_record(self):
        if self.adapter is None:
            return None
        return next((item for item in self.adapter.directories
                     if item["selection_index"] == self.adapter.selected_directory_index), None)

    @Property(int, notify=changed)
    def selectedCount(self) -> int:
        return self.adapter.selected_count if self.adapter is not None else 0

    @Property(str, notify=changed)
    def keyword(self) -> str:
        return self.adapter.keyword if self.adapter is not None else ""

    @Property(str, notify=changed)
    def extensionFilter(self) -> str:
        return self.adapter.extension_filter if self.adapter is not None else ""

    @Property(str, notify=changed)
    def minimumSizeFilter(self) -> str:
        return self.adapter.minimum_size_filter if self.adapter is not None else ""

    @Property(str, notify=changed)
    def maximumSizeFilter(self) -> str:
        return self.adapter.maximum_size_filter if self.adapter is not None else ""

    @Property(str, notify=changed)
    def modifiedAfterFilter(self) -> str:
        return self.adapter.modified_after_filter if self.adapter is not None else ""

    @Property(str, notify=changed)
    def modifiedBeforeFilter(self) -> str:
        return self.adapter.modified_before_filter if self.adapter is not None else ""

    @Property("QVariantList", notify=changed)
    def results(self) -> list[dict[str, object]]:
        return list(self.adapter.results) if self.adapter is not None else []

    @Property(str, notify=changed)
    def lifecycle(self) -> str:
        return self.adapter.lifecycle if self.adapter is not None else "disabled"

    @Property(str, notify=changed)
    def status(self) -> str:
        return self.adapter.status if self.adapter is not None else self._disabled_status

    @Property(bool, notify=changed)
    def canSearch(self) -> bool:
        return bool(self.adapter and self.adapter.can_search)

    @Property(bool, notify=changed)
    def canCancel(self) -> bool:
        return bool(self.adapter and self.adapter.can_cancel)

    @Property(bool, notify=changed)
    def busy(self) -> bool:
        return bool(self.adapter and self.adapter.busy)

    @Slot(result=bool)
    def prepareClose(self) -> bool:
        """Do not tear down the store while a search or directory change is unresolved."""
        if self.adapter is None:
            return True
        return not bool(
            self.adapter.busy
            or self.adapter.has_unresolved_directory_operation
            or self.adapter.has_unresolved_pending_task
        )

    @Property(bool, notify=changed)
    def canNextPage(self) -> bool:
        return bool(self.adapter and self.adapter.can_next_page)

    @Property(bool, notify=changed)
    def canPreviousPage(self) -> bool:
        return bool(self.adapter and self.adapter.can_previous_page)

    @Property(int, notify=changed)
    def page(self) -> int:
        return self.adapter.page if self.adapter is not None else 1

    @Property(int, notify=changed)
    def pageSize(self) -> int:
        return self.adapter.page_size if self.adapter is not None else 0

    @Property(int, notify=changed)
    def totalMatches(self) -> int:
        return self.adapter.total_matches if self.adapter is not None else 0

    @Property(int, notify=changed)
    def scannedEntries(self) -> int:
        return self.adapter.scanned_entries if self.adapter is not None else 0

    @Property(int, notify=changed)
    def skippedLinks(self) -> int:
        return self.adapter.skipped_links if self.adapter is not None else 0

    @Property(int, notify=changed)
    def errorCount(self) -> int:
        return self.adapter.error_count if self.adapter is not None else 0

    @Property(bool, notify=changed)
    def truncated(self) -> bool:
        return bool(self.adapter and self.adapter.truncated)

    @Property("QVariantList", notify=changed)
    def organizationPlan(self) -> list[dict[str, object]]:
        return list(self.adapter.organization_plan) if self.adapter is not None else []

    @Property(str, notify=changed)
    def organizationPlanState(self) -> str:
        return self.adapter.organization_plan_state if self.adapter is not None else "disabled"

    @Property(str, notify=changed)
    def organizationPlanStatus(self) -> str:
        return self.adapter.organization_plan_status if self.adapter is not None else "当前模式未接入文件整理规划。"

    @Property(bool, notify=changed)
    def hasOrganizationPlan(self) -> bool:
        return bool(self.adapter and self.adapter.has_organization_plan)

    @Property(bool, notify=changed)
    def canPrepareOrganizationPlan(self) -> bool:
        return bool(self.adapter and self.adapter.can_prepare_organization_plan)

    @Property(bool, notify=changed)
    def canCancelOrganizationPlan(self) -> bool:
        return bool(self.adapter and self.adapter.can_cancel_organization_plan)

    @Slot()
    def refreshDirectories(self) -> None:
        if self.adapter is not None:
            self.adapter.refresh_directories()
            self.changed.emit()

    @Slot(str, result=bool)
    def registerDirectory(self, path: str) -> bool:
        result = bool(self.adapter and self.adapter.register_directory(path))
        self.changed.emit()
        return result

    @Slot(str)
    def requestPermissionConfirmation(self, permission: str) -> None:
        if self.adapter is not None:
            self.adapter.request_permission_confirmation(permission)
            self.changed.emit()

    @Slot(str, result=bool)
    def confirmPermission(self, token: str) -> bool:
        result = bool(self.adapter and self.adapter.confirm_permission(token))
        self.changed.emit()
        return result

    @Slot(str, result=bool)
    def cancelPermissionConfirmation(self, token: str) -> bool:
        result = bool(self.adapter and self.adapter.cancel_permission_confirmation(token))
        self.changed.emit()
        return result

    @Slot(int, bool, result=bool)
    def setDirectoryActive(self, selection_index: int, active: bool) -> bool:
        result = bool(self.adapter and self.adapter.set_directory_active(selection_index, active))
        self.changed.emit()
        return result

    @Slot(str, result=bool)
    def revokePermission(self, permission: str) -> bool:
        result = bool(self.adapter and self.adapter.revoke_permission(permission))
        self.changed.emit()
        return result

    @Slot(result=bool)
    def verifyDirectoryOperation(self) -> bool:
        result = bool(self.adapter and self.adapter.verify_directory_operation())
        self.changed.emit()
        return result

    @Slot(str, result=bool)
    def openResultLocation(self, location_key: str) -> bool:
        result = bool(self.adapter and self.adapter.open_result_location(location_key))
        self.changed.emit()
        return result

    @Slot(str, bool, result=bool)
    def acceptOrganizationSuggestion(self, location_key: str, accepted: bool) -> bool:
        result = bool(self.adapter and self.adapter.accept_organization_suggestion(location_key, accepted))
        self.changed.emit()
        return result

    @Slot(result=bool)
    def prepareOrganizationPlan(self) -> bool:
        result = bool(self.adapter and self.adapter.prepare_organization_plan())
        self.changed.emit()
        self._start_polling_if_needed()
        return result

    @Slot()
    def cancelOrganizationPlan(self) -> None:
        if self.adapter is not None:
            self.adapter.cancel_organization_plan()
            self.changed.emit()
            self._start_polling_if_needed()

    @Slot(str, bool, result=bool)
    def setOrganizationPlanItemIncluded(self, item_id: str, included: bool) -> bool:
        result = bool(self.adapter and self.adapter.toggle_organization_plan_item(item_id, included))
        self.changed.emit()
        self._start_polling_if_needed()
        return result

    @Slot(int)
    def selectDirectory(self, selection_index: int) -> None:
        if self.adapter is not None:
            self.adapter.select_directory(selection_index)
            self.changed.emit()
            self._start_polling_if_needed()

    @Slot(str, result=bool)
    def selectRegisteredDirectory(self, directory_key: str) -> bool:
        if self.adapter is None:
            return False
        result = bool(self.adapter.select_registered_directory(str(directory_key)))
        self.changed.emit()
        return result

    @Slot(str, result=bool)
    def selectRegisteredDirectoryByV1Id(self, target_id: str) -> bool:
        """Resolve a catalog ID afresh, then delegate identity and grant checks."""
        if self.adapter is None or self.adapter.directory_registry is None:
            return False
        try:
            numeric_id = int(str(target_id))
            matches = [row for row in self.adapter.directory_registry.records()
                       if row.get("v1_directory_id") == numeric_id]
            if len(matches) != 1:
                return False
            result = bool(self.adapter.select_registered_directory(str(matches[0]["key"])))
        except (TypeError, ValueError, OSError, RuntimeError):
            result = False
        self.changed.emit()
        return result

    @Slot(str, bool)
    def toggleResultSelection(self, selection_key: str, selected: bool) -> None:
        if self.adapter is not None:
            self.adapter.toggle_result_selection(selection_key, selected)
            self.changed.emit()

    @Slot(str)
    def updateKeyword(self, value: str) -> None:
        if self.adapter is not None:
            self.adapter.update_keyword(value)
            self.changed.emit()
            self._start_polling_if_needed()

    @Slot(str)
    def updateExtensionFilter(self, value: str) -> None:
        if self.adapter is not None:
            self.adapter.update_extension_filter(value)
            self.changed.emit()
            self._start_polling_if_needed()

    @Slot(str, str, str, str)
    def updateMetadataFilters(self, minimum_size: str, maximum_size: str,
                              modified_after: str, modified_before: str) -> None:
        if self.adapter is not None:
            self.adapter.update_metadata_filters(
                minimum_size, maximum_size, modified_after, modified_before,
            )
            self.changed.emit()
            self._start_polling_if_needed()

    @Slot()
    def search(self) -> None:
        if self.adapter is not None:
            self.adapter.start_search()
            self.changed.emit()
            self._start_polling_if_needed()

    @Slot()
    def nextPage(self) -> None:
        if self.adapter is not None:
            self.adapter.next_page()
            self.changed.emit()
            self._start_polling_if_needed()

    @Slot()
    def previousPage(self) -> None:
        if self.adapter is not None:
            self.adapter.previous_page()
            self.changed.emit()
            self._start_polling_if_needed()

    @Slot()
    def cancel(self) -> None:
        if self.adapter is not None:
            self.adapter.cancel()
            self.changed.emit()
            self._start_polling_if_needed()

    @Slot()
    def leavePage(self) -> None:
        if self.adapter is not None and not self._closed:
            self.adapter.leave_page()
            self.changed.emit()
            self._start_polling_if_needed()

    @Slot()
    def shutdown(self) -> None:
        if self._closed:
            return
        self._closed = True
        self._timer.stop()
        if self.adapter is not None:
            self.adapter.close()
        self.changed.emit()

    @Slot()
    def _poll(self) -> None:
        if self.adapter is None or self._closed:
            self._timer.stop()
            return
        self.adapter.poll()
        self.changed.emit()
        if not self.adapter.busy and self.adapter.has_organization_plan:
            self._timer.setInterval(1000)
        elif not self.adapter.busy:
            self._timer.stop()
        else:
            self._timer.setInterval(80)

    @Slot()
    def _on_shell_changed(self) -> None:
        if self.adapter is None or self._closed or self.shell is None:
            return
        if self.shell.currentPage != "files":
            self.adapter.leave_page()
            self.changed.emit()
            self._start_polling_if_needed()

    def _start_polling_if_needed(self) -> None:
        if self.adapter is None or self._closed:
            return
        if self.adapter.busy or self.adapter.has_organization_plan:
            self._timer.setInterval(80 if self.adapter.busy else 1000)
            if not self._timer.isActive():
                self._timer.start()
