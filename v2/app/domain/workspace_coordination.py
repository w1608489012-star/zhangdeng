"""Small application-layer guard shared by workspace list and Ctrl+K."""

from __future__ import annotations

import threading
from typing import Any, Callable


class WorkspaceCoordinator:
    """Coordinate editor selection with a single plan and read-only history."""

    def __init__(
        self,
        editor: Any,
        plan_adapter: Any,
        history_bridge: Any | None = None,
        *,
        plan_view_changed: Callable[[], None] | None = None,
    ) -> None:
        if plan_adapter.editor is not editor:
            raise ValueError("WorkspaceCoordinator and PlanPreviewAdapter must share WorkspaceEditor")
        if history_bridge is not None and history_bridge.adapter is not None:
            if history_bridge.adapter.store is not plan_adapter.store:
                raise ValueError("WorkspaceCoordinator history must share the plan LocalStore")
        self.editor = editor
        self.plan_adapter = plan_adapter
        self.history_bridge = history_bridge
        self._plan_view_changed = plan_view_changed
        self._owner_thread = threading.get_ident()

    def select_workspace(self, workspace_id: str) -> bool:
        """Apply one guard to both navigation routes without implicit writes."""
        self._assert_owner_thread()
        target_id = str(workspace_id or "")
        current_id = self.editor.selected_workspace_id or ""

        # Same-ID reselect deliberately remains under WorkspaceEditor so the
        # CORE02 version refresh and dirty-draft conflict checks still run.
        if target_id == current_id:
            return self.editor.select_workspace(target_id)

        if self.plan_adapter.has_unresolved_plan:
            self.editor.status = (
                "存在未解决的启动前计划；请先取消并核查该计划，不能直接切换工作空间。"
            )
            return False

        if not self.editor.select_workspace(target_id):
            return False

        if self.plan_adapter.clear_terminal_view_for_workspace_switch(current_id):
            if self._plan_view_changed is not None:
                self._plan_view_changed()
        return True

    def run_plan_action(self, operation: Callable[[], Any]) -> Any:
        """Run an explicit V1 action and refresh current history only on DB writes."""
        self._assert_owner_thread()
        before = int(self.plan_adapter.store.connection.total_changes)
        try:
            return operation()
        finally:
            after = int(self.plan_adapter.store.connection.total_changes)
            if after > before and self.history_bridge is not None:
                selected_id = self.editor.selected_workspace_id or ""
                if selected_id:
                    self.history_bridge.refreshForWorkspace(selected_id)

    def _assert_owner_thread(self) -> None:
        if threading.get_ident() != self._owner_thread:
            raise RuntimeError("工作空间切换协调仅允许在创建它的界面线程运行。")
