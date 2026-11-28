"""Narrow Qt bridge for persistent-session scenario and local insight views."""

from __future__ import annotations

from PySide6.QtCore import Property, QObject, Signal, Slot


class ScenarioInsightBridge(QObject):
    changed = Signal()

    def __init__(self, adapter=None, parent=None):
        super().__init__(parent)
        self._adapter = adapter
        self._status = "默认模式未连接情境与协调服务；不会读取正式数据。"
        self._error = ""
        self._draft_dirty = False

    @Property(bool, notify=changed)
    def enabled(self) -> bool:
        return bool(self._adapter and self._adapter.enabled)

    @Property(str, notify=changed)
    def status(self) -> str:
        if self._error:
            return self._error
        return self._adapter.status if self.enabled else self._status

    @Property(str, notify=changed)
    def homeSummary(self) -> str:
        return (self._adapter.home_summary if self.enabled else
                "当前会话没有连接本地情境与协调状态；没有生成健康结论。")

    @Property("QVariant", notify=changed)
    def snapshot(self):
        return self._adapter.snapshot() if self.enabled else self._empty_snapshot()

    @Property("QVariantList", notify=changed)
    def cards(self) -> list[dict]:
        return self._guarded_list("cards")

    @Property("QVariantList", notify=changed)
    def targets(self) -> list[dict]:
        return self._guarded_list("targets")

    @Property("QVariantList", notify=changed)
    def recommendations(self) -> list[dict]:
        return list(self.snapshot.get("recommendations", ()))

    @Property("QVariantList", notify=changed)
    def candidates(self) -> list[dict]:
        return list(self.snapshot.get("candidates", ()))

    @Property("QVariantList", notify=changed)
    def history(self) -> list[dict]:
        return list(self.snapshot.get("history", ()))

    @Property("QVariant", notify=changed)
    def insights(self):
        return self.snapshot.get("insights", {})

    @Property("QVariantList", notify=changed)
    def taskHistory(self) -> list[dict]:
        if not self.enabled:
            return []
        try:
            return list(self._adapter.task_history)
        except Exception:
            self._error = "统一任务历史读取失败或状态未知；没有显示为空记录。"
            return []

    @Property("QVariant", notify=changed)
    def selectedTask(self):
        if not self.enabled:
            return {}
        try:
            return self._adapter.selected_task
        except Exception:
            self._error = "所选任务详情读取失败或状态未知。"
            return {}

    @Property(str, notify=changed)
    def taskHistoryStatus(self) -> str:
        if not self.enabled:
            return "当前会话没有连接统一任务历史。"
        try:
            return str(self._adapter.task_history_status)
        except Exception:
            return "统一任务历史状态未知；没有显示为空记录。"

    @Property(str, notify=changed)
    def lastError(self) -> str:
        return self._error

    @Property(bool, notify=changed)
    def dirty(self) -> bool:
        return self._draft_dirty

    @Slot(bool)
    def setDraftDirty(self, value: bool) -> None:
        self._draft_dirty = bool(value)
        self.changed.emit()

    def _guarded_list(self, method: str) -> list[dict]:
        if not self.enabled:
            return []
        try:
            return list(getattr(self._adapter, method)())
        except Exception:
            self._error = "本地资料读取失败或状态未知；没有将未知显示为空记录。"
            return []

    @staticmethod
    def _empty_snapshot() -> dict:
        return {
            "readable": False,
            "status": "当前会话未连接；状态未知。",
            "recommendations": [], "candidates": [], "homeCandidates": [], "history": [],
            "paused": False, "doNotDisturb": False, "workflowAttention": False,
            "automationAttention": False, "truncatedCount": 0, "evidenceExpired": False,
            "activeCardCount": 0, "insights": {},
        }

    @Slot(result=bool)
    def refresh(self) -> bool:
        self._error = ""
        if not self.enabled:
            self._error = "此功能仅在明确启用的持久化实验会话中可用。"
            self.changed.emit()
            return False
        try:
            result = self._adapter.refresh()
            ok = bool(result.get("readable", False))
            self._adapter.refresh_task_history()
            if not ok:
                self._error = str(result.get("status", "本地状态未知；没有显示为空记录。"))[:240]
        except Exception:
            ok = False
            self._error = "刷新失败或结果未知；未执行建议或改动目标。"
        self.changed.emit()
        return ok

    @Slot(result=bool)
    def refreshTaskHistory(self) -> bool:
        if not self.enabled:
            self._error = "统一任务历史仅在持久化产品会话中可用。"
            self.changed.emit()
            return False
        try:
            ok = bool(self._adapter.refresh_task_history())
            if not ok:
                self._error = self._adapter.task_history_status
            else:
                self._error = ""
        except Exception:
            ok = False
            self._error = "统一任务历史读取失败或状态未知；没有显示为空记录。"
        self.changed.emit()
        return ok

    @Slot(str, result=bool)
    def selectTaskHistoryItem(self, selection_key: str) -> bool:
        try:
            ok = bool(self.enabled and self._adapter.select_task_history_item(str(selection_key)))
            self._error = "" if ok else "任务记录已变化或不可用；请刷新后重新选择。"
        except Exception:
            ok = False
            self._error = "任务详情无法核验；未显示原始结果或路径。"
        self.changed.emit()
        return ok

    @Slot()
    def clearSelectedTaskHistoryItem(self) -> None:
        if self.enabled:
            try:
                self._adapter.clear_selected_task_history_item()
            except Exception:
                pass
        self.changed.emit()

    @Slot(result=bool)
    def refreshCards(self) -> bool:
        self._error = ""
        if not self.enabled:
            self._error = "此功能仅在明确启用的持久化实验会话中可用。"
            self.changed.emit()
            return False
        try:
            self._adapter.cards()
            self._adapter.targets()
            self.changed.emit()
            return True
        except Exception:
            self._error = "情境目录读取失败或结构未知；没有显示为空目录。"
            self.changed.emit()
            return False

    @Slot(str, str, "QVariantList", "QVariantMap", str, int, result="QVariant")
    def saveScenarioCard(self, name, description, items, conditions, scenario_id, expected_version):
        self._error = ""
        if not self.enabled:
            self._error = "情境卡保存仅在明确启用的持久化实验会话中可用。"
            self.changed.emit()
            return {"ok": False, "message": self._error}
        try:
            result = self._adapter.save_card(
                str(name), str(description), list(items), dict(conditions),
                scenario_id=str(scenario_id), expected_version=int(expected_version),
            )
            self._adapter.cards()
            self._error = ""
            self.changed.emit()
            return {"ok": True, "card": result, "message": "情境卡已保存并从本地服务回读。"}
        except Exception as exc:
            message = str(exc)
            self._error = message[:200] if len(message) < 200 and "\\" not in message else "保存失败；请刷新核对版本与状态。"
            self.changed.emit()
            return {"ok": False, "message": self._error}

    @Slot(str, int, bool, result=bool)
    def setCardEnabled(self, scenario_id: str, version: int, enabled: bool) -> bool:
        try:
            if not self.enabled:
                raise RuntimeError("当前模式未连接情境服务")
            self._adapter.set_card_enabled(str(scenario_id), int(version), bool(enabled))
            self._adapter.cards()
            self._error = "情境卡状态已更新；这不会授予执行权限。"
            ok = True
        except Exception:
            self._error = "状态更新失败或版本已变化；请刷新后核对。"
            ok = False
        self.changed.emit()
        return ok

    @Slot(str, bool, result=bool)
    def setProactiveEnabled(self, scenario_id: str, enabled: bool) -> bool:
        try:
            if not self.enabled:
                raise RuntimeError("当前模式未连接情境服务")
            self._adapter.set_proactive_enabled(str(scenario_id), bool(enabled))
            self._adapter.cards()
            self._error = "主动建议状态已更新；建议不会自动执行。"
            ok = True
        except Exception:
            self._error = "主动建议状态未更改；请刷新并检查卡片是否仍启用。"
            ok = False
        self.changed.emit()
        return ok

    @Slot(str, int, bool, result=bool)
    def deleteScenarioCard(self, scenario_id: str, version: int, confirmed: bool) -> bool:
        try:
            if not self.enabled:
                raise RuntimeError("当前模式未连接情境服务")
            self._adapter.delete_card(str(scenario_id), int(version), user_confirmed=bool(confirmed))
            self._adapter.cards()
            self._error = "情境卡已删除并回读确认。"
            ok = True
        except Exception:
            self._error = "删除未完成或结果未知；请刷新核对，不要重复确认。"
            ok = False
        self.changed.emit()
        return ok

    @Slot(bool, bool, result=bool)
    def setGlobalControls(self, paused: bool, do_not_disturb: bool) -> bool:
        try:
            if not self.enabled:
                raise RuntimeError("当前模式未连接情境服务")
            self._adapter.set_global_controls(paused=bool(paused), do_not_disturb=bool(do_not_disturb))
            self._adapter.refresh()
            self._error = "全局建议控制已保存；没有处理底层任务。"
            ok = True
        except Exception:
            self._error = "全局控制保存或回读失败；状态需核验。"
            ok = False
        self.changed.emit()
        return ok

    @Slot(str, bool, result=bool)
    def setSubscription(self, source: str, enabled: bool) -> bool:
        try:
            if not self.enabled:
                raise RuntimeError("当前模式未连接情境服务")
            self._adapter.set_subscription(str(source), bool(enabled))
            self._adapter.refresh()
            self._error = "来源关注状态已保存；不改变来源任务状态。"
            ok = True
        except Exception:
            self._error = "来源关注状态保存失败；请刷新核对。"
            ok = False
        self.changed.emit()
        return ok

    @Slot(str, str, int, result=bool)
    def setDisposition(self, signature: str, disposition: str, minutes: int) -> bool:
        try:
            if not self.enabled:
                raise RuntimeError("当前模式未连接协调服务")
            result = self._adapter.set_disposition(str(signature), str(disposition), int(minutes))
            if disposition == "resolved" and not result.get("history"):
                raise ValueError("没有读取到更新后的状态记录")
            self._error = "提醒状态已更新；忽略或稍后提醒不等于来源问题已解决。"
            ok = True
        except Exception:
            self._error = "提醒状态未确认；来源事实未被更改。请刷新核验。"
            ok = False
        self.changed.emit()
        return ok

    @Slot(str, result="QVariant")
    def resolveAttentionRoute(self, signature: str):
        if not self.enabled:
            return {"allowed": False, "reason": "当前模式没有本地协调服务；没有导航。"}
        try:
            return self._adapter.resolve_attention_route(str(signature))
        except Exception:
            return {"allowed": False, "reason": "来源状态无法重新核验；没有导航或执行。"}

    @Slot(str, int, result="QVariant")
    def resolveScenarioRoute(self, scenario_id: str, item_order: int):
        if not self.enabled:
            return {"allowed": False, "reason": "当前模式没有情境服务；没有导航。"}
        try:
            return self._adapter.resolve_scenario_route(str(scenario_id), int(item_order))
        except Exception:
            return {"allowed": False, "reason": "情境证据或目标身份无法重新核验；没有导航或执行。"}

    @Slot()
    def clearError(self) -> None:
        self._error = ""
        self.changed.emit()
