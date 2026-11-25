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
            if not ok:
                self._error = str(result.get("status", "本地状态未知；没有显示为空记录。"))[:240]
        except Exception:
            ok = False
            self._error = "刷新失败或结果未知；未执行建议或改动目标。"
        self.changed.emit()
        return ok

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
                str(name), str(description), list(items), dict(condit