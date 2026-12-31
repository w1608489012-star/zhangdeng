"""Small QML bridge for the isolated ordered workspace execution experiment."""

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

    @Property(bool, notify=changed)
    def navigationBlocked(self) -> bool:
        return bool(self.adapter and self.adapter.navigation_blocked)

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
    def canCancelRemaining(self) -> bool:
        return bool(self.adapter and self.adapter.can_cancel_remaining)

    @Property(bool, notify=changed)
    def cancellationRequested(self) -> bool:
        return bool(self.adapter and self.adapter.cancellation_requested)

    @Property(bool, notify=changed)
    def processActive(self) -> bool:
        return bool(self.adapter and self.adapter.process_active)

    @Property(bool, notify=changed)
    def processStatusKnown(self) -> bool:
        return True if self.adapter is None else bool(self.adapter.process_status_known)

    @Property(int, notify=changed)
    def processId(self) -> int:
        result = self.adapter.result if self.adapter else {}
        return int(result.get("process_id") or 0)

    @Property("QVariantList", notify=changed)
    def itemResults(self) -> list[dict]:
        result = self.adapter.result if self.adapter else {}
        return [dict(item) for item in result.get("item_results", ())]

    @Property(str, notify=changed)
    def resultSummary(self) -> str:
        result = self.adapter.result if self.adapter else {}
        if not result:
            return ""
        if result.get("state") == "partial_success":
            completed = sum(1 for item in result.get("item_results", ()) if item.get("state") == "completed")
            failed = sum(1 for item in result.get("item_results", ()) if item.get("state") == "failed")
            unresolved = sum(1 for item in result.get("item_results", ()) if item.get("state") == "unknown")
            return (f"V1 已按顺序回读 {result.get('target_count')} 个目标："
                    f"完成 {completed} 项、失败 {failed} 项、待核查 {unresolved} 项。没有自动重试。")
        if result.get("state") == "unknown":
            return "至少一个目标结果无法独立核实；整体保持未知并阻止重试。已确认项目仍按项显示。"
        if result.get("state") == "completed":
            items = result.get("item_results", ())
            directory_items = [item for item in items if item.get("target_type") == "directory"]
            app_items = [item for item in items if item.get("target_type") == "application"]
            if directory_items:
                return (f"V1 已独立回读 {result.get('target_count')} 个目标。"
                        f"应用项 {sum(1 for item in app_items if item.get('process_created') is True)} 项已证明创建进程；"
                        f"目录项 {sum(1 for item in directory_items if item.get('shell_request_submitted') is True)} 项已提交 Windows Shell 请求，"
                        "不代表资源管理器已经就绪。进程创建也不代表应用已完全加载。")
            if result.get("target_count", 1) > 1:
                return (f"V1 已独立核验全部 {result.get('target_count')} 个应用进程曾创建；"
                        "当前运行状态逐项显示。进程创建不表示应用已完全加载。")
            if self.adapter and not self.adapter.process_status_known:
                process_status = "当前进程状态无法核验"
            elif self.adapter and self.adapter.process_active:
                process_status = "当前仍在运行"
            else:
                process_status = "当前已退出或不再运行"
            return (f"任务与计划均已完成；V1 已证明创建目标进程（PID {result.get('process_id')}），"
                    f"{process_status}。进程创建不表示应用已完全加载；独立回读 "
                    f"{result.get('event_count')} 条任务事件、{result.get('audit_count')} 条相关审计。")
        if result.get("state") == "failed" and result.get("process_created") is True:
            if self.adapter and not self.adapter.process_status_known:
                process_status = "当前进程状态无法核验"
            elif self.adapter and self.adapter.process_active:
                process_status = "当前仍在运行"
            else:
                process_status = f"当前已退出（退出码 {result.get('exit_code')}）"
            return (f"启动尝试失败：V1 有证据表明曾创建进程，但首次观察未确认其持续运行，"
                    f"{process_status}。这不表示应用正常启动；独立回读 "
                    f"{result.get('event_count')} 条任务事件、{result.get('audit_count')} 条相关审计。")
        if result.get("state") == "failed":
            if result.get("target_count", 1) > 1:
                failed = sum(1 for item in result.get("item_results", ()) if item.get("state") == "failed")
                not_attempted = sum(1 for item in result.get("item_results", ()) if item.get("state") == "not_attempted")
                return (f"V1 已回读 {failed} 项失败、{not_attempted} 项未尝试；"
                        "没有显示为整体成功，也没有自动重试。")
            if result.get("process_created") is False:
                return ("启动失败：V1 明确回读启动请求未提交，未创建目标进程。"
                        "任务和审计已核验；没有重试。")
            return ("V1 已记录启动尝试失败，但没有可独立确认的进程创建结果；"
                    "不报告为启动成功。相关任务与审计已完成只读回读。")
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
    def cancelRemaining(self) -> bool:
        ok = bool(self.adapter and self.adapter.cancel_remaining())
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
