"""Small QML bridge for the fixed-target workspace execution experiment."""

from __future__ import annotations

from PySide6.QtCore import QObject, Property, QTimer, Signal, Slot


class WorkspaceExecutionBridge(QObject):
    changed = Signal()

    def __init__(self, adapter=None, plan_bridge=None, parent=None):
        super().__init__(parent)
        self.adapter = adapter
        self.plan_bridge = plan_bridge
        self._timer = QTimer(self)
        self._timer.setInterval(100)
        self._timer.timeout.connect(self._poll)
        if plan_bridge is not None:
            plan_bridge.changed.connect(self._sync_plan_state)
        if adapter is not None and adapter.workspace_core is not None:
            adapter.workspace_core.changed.connect(self._sync_workspace_state)

    @Property(bool, notify=changed)
    def enabled(self) -> bool:
        return bool(self.adapter and self.adapter.enabled)

    @Property(str, notify=changed)
    def state(self) -> str:
        return self.adapter.state if self.adapter else "disabled"

    @Property(str, notify=changed)
    def status(self) -> str:
        return self.adapter.status if self.adapter else "当前模式没有工作空间启动能力。"

    @Property(bool, notify=changed)
    def canPrepare(self) -> bool:
        return bool(self.adapter and self.adapter.can_prepare)

    @Property(bool, notify=changed)
    def canRequestConfirmation(self) -> bool:
        return bool(self.adapter and self.adapter.state == "awaiting_authorization"
                    and self.adapter.plan.lifecycle == "awaiting_authorization")

    @Property(bool, notify=changed)
    def canRecheck(self) -> bool:
        return bool(self.adapter and self.adapter.state == "unknown")

    @Property(bool, notify=changed)
    def processActive(self) -> bool:
        return bool(self.adapter and self.adapter.process_active)

    @Property(int, notify=changed)
    def processId(self) -> int:
        result = self.adapter.result if self.adapter else {}
        return int(result.get("process_id") or 0)

    @Property(str, notify=changed)
    def resultSummary(self) -> str:
        result = self.adapter.result if self.adapter else {}
        if not result:
            return ""
        if result.get("state") == "completed":
            return (f"任务与计划均已完成；单项目标已由 V1 首次观察核验。进程编号 {result.get('process_id')}；"
                    f"独立回读 {result.get('event_count')} 条任务事件、{result.get('audit_count')} 条相关审计。")
        return (f"任务：{result.get('task_state')} · 计划：{result.get('run_state')} · "
                f"目标：{result.get('item_state')} · 事件 {result.get('event_count')} 条 · "
                f"审计 {result.get('audit_count')} 条。")

    @Property(str, notify=changed)
    def closePrompt(self) -> str:
        return self.adapter.status if self.adapter else ""

    @Slot(result=bool)
    def preparePreview(self) -> bool:
        if self.adapter is None:
            return False
        ok = self.adapter.prepare_preview()
        if self.plan_bridge is not None:
            self.plan_bridge.notify_changed()
        self.changed.emit()
        return bool(ok)

    @Slot(result=str)
    def issueConfirmation(self) -> str:
        token = self.adapter.issue_confirmation() if self.adapter else ""
        self.changed.emit()
        return str(token or "")

    @Slot(str, result=bool)
    def confirmAndStart(self, token: str) -> bool:
        if self.adapter is None:
            return False
        ok = self.adapter.confirm_and_start(token)
        if ok:
            self._timer.start()
        self.changed.emit()
        if self.plan_bridge is not None:
            self.plan_bridge.notify_changed()
        return bool(ok)

    @Slot(str, result=bool)
    def cancelConfirmation(self, token: str) -> bool:
        ok = bool(self.adapter and self.adapter.cancel_confirmation(token))
        self.changed.emit()
        return ok

    @Slot(result=bool)
    def recheck(self) -> bool:
        ok = bool(self.adapter and self.adapter.recheck())
        self.changed.emit()
        if self.plan_bridge is not None:
            self.plan_bridge.notify_changed()
        return ok

    @Slot(result=bool)
    def prepareClose(self) -> bool:
        ok = True if self.adapter is None else self.adapter.prepare_close()
        self.changed.emit()
        return bool(ok)

    def _poll(self) -> None:
        changed = bool(self.adapter and self.adapter.poll())
        if self.adapter is None or not self.adapter.process_active:
            if self.adapter is None or self.adapter.state not in {"running", "starting"}:
                self._timer.stop()
        if changed and self.plan_bridge is not None:
            self.plan_bridge.notify_changed()
        self.changed.emit()

    def _sync_plan_state(self) -> None:
        if self.adapter is not None and self.adapter.sync_plan_state():
            self.changed.emit()

    def _sync_workspace_state(self) -> None:
        if self.adapter is not None:
            self.adapter.sync_plan_state()
        self.changed.emit()
