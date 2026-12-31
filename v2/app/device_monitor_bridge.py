"""Qt bridge for explicit, foreground-only V1-backed device monitoring."""
from __future__ import annotations

import time
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QObject, Property, QTimer, Signal, Slot


def _health_case_state(session, case_id: int):
    """Capture the scoped case and its notes for post-commit result verification."""
    connection = session.store.connection
    case = connection.execute(
        "SELECT * FROM health_cases WHERE id = ?",
        (int(case_id),),
    ).fetchone()
    if case is None:
        return None
    case_state = dict(case)
    notes = connection.execute(
        "SELECT id, health_case_id, note_kind, content, provenance, evidence_source, "
        "confidence, created_at_utc, resolved_at_utc FROM health_notes "
        "WHERE health_case_id = ? ORDER BY id", (int(case_id),),
    ).fetchall()
    return case_state, tuple(tuple(row) for row in notes)


def _case_matches_except_update_time(before, after) -> bool:
    if set(before) != set(after):
        return False
    return all(
        before[key] == after[key]
        for key in before
        if key != "updated_at_utc"
    )


def _append_matches_exact_commit(before, after, note_id: int, note_kind: str, content: str) -> bool:
    old_case, old_notes = before
    new_case, new_notes = after
    if (old_case.get("status") == "resolved"
            or not _case_matches_except_update_time(old_case, new_case)):
        return False
    old_by_id = {int(row[0]): row for row in old_notes}
    new_by_id = {int(row[0]): row for row in new_notes}
    added = set(new_by_id) - set(old_by_id)
    if added != {int(note_id)} or set(old_by_id) - set(new_by_id):
        return False
    if any(old_by_id[key] != new_by_id[key] for key in old_by_id):
        return False
    row = new_by_id[int(note_id)]
    return (int(row[1]) > 0 and row[2] == note_kind and row[3] == content
            and row[4] == "manual" and bool(row[5]))


def _confirm_matches_exact_commit(before, after, note_id: int) -> bool:
    old_case, old_notes = before
    new_case, new_notes = after
    if (old_case.get("status") == "resolved"
            or not _case_matches_except_update_time(old_case, new_case)):
        return False
    old_by_id = {int(row[0]): row for row in old_notes}
    new_by_id = {int(row[0]): row for row in new_notes}
    if set(old_by_id) != set(new_by_id) or int(note_id) not in old_by_id:
        return False
    for key, old in old_by_id.items():
        new = new_by_id[key]
        if key == int(note_id):
            if (old[2] != "question" or old[8] is not None or new[:8] != old[:8]
                    or new[8] is None):
                return False
        elif new != old:
            return False
    return True


def _resolve_matches_exact_commit(before, after) -> bool:
    old_case, old_notes = before
    new_case, new_notes = after
    unchanged_fields = set(old_case) - {"status", "updated_at_utc", "resolved_at_utc"}
    if (old_case.get("status") == "resolved" or new_case.get("status") != "resolved"
            or new_case.get("resolved_at_utc") is None
            or new_case.get("updated_at_utc") != new_case.get("resolved_at_utc")
            or any(old_case.get(key) != new_case.get(key) for key in unchanged_fields)
            or set(old_case) != set(new_case)
            or tuple(old_notes) != tuple(new_notes)):
        return False
    return True


def _default_sampler_factory():
    from super_brain.sampler import create_system_sampler

    return create_system_sampler()


class DeviceMonitorBridge(QObject):
    changed = Signal()

    def __init__(
        self,
        *,
        enabled: bool,
        database_path: Path | None,
        isolated_root: Path | None = None,
        sampler_factory=None,
        sample_interval_seconds: int = 10,
        preference_store=None,
        persistent_session: bool = False,
        preference_status: str = "volatile",
        timer_interval_ms: int | None = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._enabled = bool(enabled)
        self._database_path = Path(database_path) if database_path is not None else None
        self._cleanup_service = None
        if self._enabled and self._database_path is not None and isolated_root is not None:
            from domain.device_history_cleanup import DeviceHistoryCleanupService
            self._cleanup_service = DeviceHistoryCleanupService(
                self._database_path, Path(isolated_root),
            )
        self._cleanup_preview: dict = {}
        if self._enabled and self._database_path is None:
            raise ValueError("设备实验模式必须绑定临时隔离数据库")
        self._sampler_factory = sampler_factory or _default_sampler_factory
        self._sample_interval_seconds = int(sample_interval_seconds)
        if not 5 <= self._sample_interval_seconds <= 3600:
            raise ValueError("采样间隔必须在 5 到 3600 秒之间")
        self._preference_store = preference_store
        self._persistent_session = bool(persistent_session)
        self._preference_status = str(preference_status)
        self._timer = QTimer(self)
        self._timer.setInterval(
            int(timer_interval_ms) if timer_interval_ms is not None
            else self._sample_interval_seconds * 1000
        )
        self._timer.timeout.connect(self._on_timeout)
        self._session = None
        self._automation_event_handler = None
        self._state = "idle"
        self._status = ""
        self._profile_status = "尚未刷新设备档案。"
        self._profile_facts: list[dict[str, str]] = []
        self._health_operation_status = "仅在设备隔离实验中记录用户明确提交的内容；不会诊断或操作系统。"
        self._last_created_case_id: int | None = None
        self._last_sample_time = ""
        self._cpu_text = "等待采样"
        self._frequency_text = "等待采样"
        self._memory_text = "等待采样"
        self._memory_total_text = "等待采样"
        self._power_text = "等待采样"
        self._unavailable_summary = "尚无采样。"
        self._sample_count = 0
        self._last_sample_duration_ms = 0.0
        self._sample_in_progress = False
        self._closed = False
        if not self._enabled:
            self._status = "当前模式不会读取设备数据；需要显式启动隔离设备实验。"
        elif self._persistent_session:
            self._status = "设备实验已加入 V2 持久化隔离会话；尚未采样。点击“开始监测”后才读取本机指标。"
        else:
            self._status = "设备实验已准备；尚未采样。点击“开始监测”后才读取本机指标。"

    @Property(bool, notify=changed)
    def enabled(self) -> bool:
        return self._enabled and not self._closed

    @Property(str, notify=changed)
    def modeNotice(self) -> str:
        if self._closed:
            return "设备监测服务已关闭；当前会话不会继续采样或接受记录操作。"
        if not self._enabled:
            return "默认演示与其它实验模式不会读取设备数据。"
        if self._persistent_session:
            return (
                "设备监测已显式加入 V2 持久化隔离会话，并复用同一 SQLite；默认不采样。"
                "只有手动开始或刷新后才读取本机只读指标。采样间隔偏好只保存在 V2 隔离目录，"
                "不写入 V1 配置；不会读取个人目录、联网或执行系统操作。"
            )
        return (
            "本次设备实验只写入临时隔离数据库。开始或刷新后才调用本机只读接口；"
            "不读取个人目录、网络或序列号，不执行诊断、启动或文件操作。"
        )

    @Property(str, notify=changed)
    def statusSummary(self) -> str:
        if not self._enabled:
            return "当前会话未启用设备采样；演示模式不会自动读取本机状态。"
        if self._state == "idle":
            return "尚未开始监测。只有点击开始后才读取设备指标。"
        if self._state == "waiting":
            return "监测已开始，正在等待首个样本。"
        if self._state == "monitoring":
            if self._sample_count == 0:
                return "监测中，正在等待首个样本。"
            return f"监测中 · 最近样本 {self._last_sample_time}"
        if self._state == "paused":
            if self._sample_count:
                return f"已暂停 · 最近样本 {self._last_sample_time}；不会继续新增样本。"
            return "已暂停 · 尚无样本；不会继续新增采样。"
        if self._state == "failed":
            return self._status
        if self._state == "closed":
            return "设备采样会话已关闭。"
        return self._status

    @Property(str, notify=changed)
    def state(self) -> str:
        return self._state

    @Property(str, notify=changed)
    def status(self) -> str:
        if self._closed:
            return "设备监测服务已关闭；当前会话不会继续采样。"
        return self._status

    @Property(bool, notify=changed)
    def monitoring(self) -> bool:
        return self._timer.isActive()

    @Property(bool, notify=changed)
    def timerActive(self) -> bool:
        return self._timer.isActive()

    @Property(int, notify=changed)
    def timerCount(self) -> int:
        # Exactly one QTimer belongs to this app-level bridge.
        return 1

    @Property(int, notify=changed)
    def intervalSeconds(self) -> int:
        return self._sample_interval_seconds

    @Property(str, notify=changed)
    def intervalPreferenceStatus(self) -> str:
        return {
            "loaded": "已从 V2 隔离偏好恢复",
            "saved": "已保存到 V2 隔离偏好",
            "missing": "使用默认间隔；尚未保存偏好",
            "corrupt": "偏好损坏；本次使用默认间隔",
            "invalid": "偏好值无效；本次使用默认间隔",
            "too_large": "偏好文件超过读取限制；本次使用默认间隔",
            "unsafe_path": "偏好路径不安全；本次使用默认间隔",
            "unreadable": "偏好无法读取；本次使用默认间隔",
            "save_failed": "本次间隔已生效，但未能保存到下次启动",
            "volatile": "仅本次临时实验生效，退出后不保留",
        }.get(self._preference_status, "偏好状态未知")

    @Property(bool, notify=changed)
    def historyCleanupUnknown(self) -> bool:
        return bool(self._cleanup_service and self._cleanup_service.unresolved)

    @Property(str, notify=changed)
    def historyCleanupStatus(self) -> str:
        return (
            self._cleanup_service.status if self._cleanup_service is not None
            else "当前模式没有可清理的设备历史。"
        )

    @Property("QVariantMap", notify=changed)
    def historyCleanupPreview(self) -> dict:
        return dict(self._cleanup_preview)

    @Property(int, notify=changed)
    def sampleCount(self) -> int:
        return self._sample_count

    @Property(float, notify=changed)
    def lastSampleDurationMs(self) -> float:
        return self._last_sample_duration_ms

    @Property(str, notify=changed)
    def lastSampleTime(self) -> str:
        return self._last_sample_time or "尚无采样"

    @Property(str, notify=changed)
    def cpuText(self) -> str:
        return self._cpu_text

    @Property(str, notify=changed)
    def frequencyText(self) -> str:
        return self._frequency_text

    @Property(str, notify=changed)
    def memoryText(self) -> str:
        return self._memory_text

    @Property(str, notify=changed)
    def memoryTotalText(self) -> str:
        return self._memory_total_text

    @Property(str, notify=changed)
    def powerText(self) -> str:
        return self._power_text

    @Property(str, notify=changed)
    def unavailableSummary(self) -> str:
        return self._unavailable_summary

    @Property(str, notify=changed)
    def profileStatus(self) -> str:
        return self._profile_status

    @Property("QVariantList", notify=changed)
    def profileFacts(self) -> list[dict[str, str]]:
        return list(self._profile_facts)

    @Property(str, notify=changed)
    def healthOperationStatus(self) -> str:
        return self._health_operation_status

    def _ensure_session(self):
        if self._closed:
            raise RuntimeError("设备采样会话已关闭")
        if not self._enabled or self._database_path is None:
            raise RuntimeError("当前模式未启用设备采样")
        if self._session is None:
            from domain.device_monitor import DeviceMonitorSession

            self._session = DeviceMonitorSession(
                self._database_path,
                sampler_factory=self._sampler_factory,
                sample_interval_seconds=self._sample_interval_seconds,
            )
        return self._session

    @Slot()
    def startMonitoring(self) -> None:
        if not self._enabled:
            self._status = "当前模式未启用设备采样。"
            self.changed.emit()
            return
        if self._closed:
            self._state = "failed"
            self._status = "采样会话已经关闭；请重新启动应用。"
            self.changed.emit()
            return
        if self._timer.isActive():
            return
        try:
            self._ensure_session().start()
            self._state = "waiting" if self._sample_count == 0 else "monitoring"
            self._status = (
                f"监测已开始；首个样本预计在 {self._sample_interval_seconds} 秒内到达。"
                if self._sample_count == 0
                else f"监测已恢复；下次采样间隔约 {self._sample_interval_seconds} 秒。"
            )
            self._timer.start()
        except Exception as exc:
            self._state = "failed"
            self._status = f"无法开始本机采样：{type(exc).__name__}。"
            self._timer.stop()
        self.changed.emit()

    def bind_automation_event_handler(self, handler) -> bool:
        if not self._enabled or self._closed or not callable(handler):
            return False
        self._automation_event_handler = handler
        return True

    @Slot()
    def pauseMonitoring(self) -> None:
        self._timer.stop()
        if self._session is not None and not self._closed:
            try:
                self._session.pause()
                self._state = "paused"
                self._status = "监测已暂停；不会继续新增样本。"
            except Exception as exc:
                self._state = "failed"
                self._status = f"暂停采样时发生错误：{type(exc).__name__}。"
        self.changed.emit()

    @Slot(int, result=bool)
    def setSampleInterval(self, seconds: int) -> bool:
        if (not self._enabled or self._closed or self._timer.isActive()
                or self._sample_in_progress or self.historyCleanupUnknown
                or isinstance(seconds, bool)
                or not isinstance(seconds, int) or not 5 <= seconds <= 3600):
            return False
        value = int(seconds)
        if value == self._sample_interval_seconds:
            return True
        # MonitorController keeps its own rule configuration. Close a paused
        # session before changing it so the next explicit start owns one fresh
        # V1 controller with the new configured interval.
        if self._session is not None:
            try:
                self._session.close()
                self._session = None
            except Exception as exc:
                self._status = f"无法安全重建 V1 采样控制器（{type(exc).__name__}）；间隔未改变。"
                self.changed.emit()
                return False
        self._sample_interval_seconds = value
        self._timer.setInterval(value * 1000)
        if self._preference_store is None:
            self._preference_status = "volatile"
        else:
            self._preference_status = (
                "saved" if self._preference_store.save(value) else "save_failed"
            )
        self._status = (
            f"采样间隔已改为约每 {value} 秒；{self.intervalPreferenceStatus}。"
            "此项更改不会开始采样。"
        )
        self.changed.emit()
        return True

    @Slot(int, result="QVariantMap")
    def previewHistoryCleanup(self, retention_days: int) -> dict:
        if (self._cleanup_service is None or self._closed or self._timer.isActive()
                or self._sample_in_progress or self.historyCleanupUnknown):
            self._cleanup_preview = {}
            status = "请先暂停监测并解决未核验状态；没有生成清理预览。"
            if self._cleanup_service is not None:
                self._cleanup_service.status = status
            self.changed.emit()
            return {"token": "", "count": 0, "hasMore": False, "status": status}
        try:
            self._cleanup_preview = self._cleanup_service.preview(int(retention_days))
        except Exception as exc:
            self._cleanup_preview = {}
            self._cleanup_service.status = f"无法安全读取清理范围（{type(exc).__name__}）；没有删除记录。"
        self.changed.emit()
        return dict(self._cleanup_preview)

    @Slot(str, bool, result="QVariantMap")
    def confirmHistoryCleanup(self, token: str, confirmed: bool) -> dict:
        if self._cleanup_service is None or self._closed:
            return {"status": "blocked", "message": "当前模式没有清理权限；数据库未改变。"}
        if self._timer.isActive() or self._sample_in_progress:
            return {"status": "blocked", "message": "监测仍在运行；本次没有清理样本。"}
        result = self._cleanup_service.confirm(str(token), confirmed=bool(confirmed))
        self._cleanup_preview = {}
        self.changed.emit()
        return result

    @Slot(result="QVariantMap")
    def recheckHistoryCleanup(self) -> dict:
        if self._cleanup_service is None or self._closed:
            return {"status": "blocked", "message": "当前模式没有清理核验状态。"}
        result = self._cleanup_service.recheck()
        self.changed.emit()
        return result

    @Slot(result=bool)
    def prepareClose(self) -> bool:
        return self._closed or self._cleanup_service is None or self._cleanup_service.can_close()

    @Slot()
    def refreshProfile(self) -> None:
        if self._closed:
            self._profile_status = "设备监测服务已关闭；没有读取档案。"
            self.changed.emit()
            return
        if not self._enabled:
            self._profile_status = "当前模式未启用设备档案读取。"
            self.changed.emit()
            return
        try:
            session = self._ensure_session()
            facts, inserted = session.refresh_automatic_facts()
            self._profile_facts = [
                {
                    **fact,
                    "source_label": self._source_label(fact.get("source", "")),
                    "current_source_label": self._source_label(fact.get("current_source", "")),
                    "refresh_label": self._freshness_label(fact.get("refresh_state", "")),
                }
                for fact in facts
            ]
            counts = {state: sum(1 for fact in facts if fact.get("refresh_state") == state)
                      for state in ("current_new", "current_changed", "current_unchanged",
                                    "historical_unverified", "unavailable", "current_invalid")}
            self._profile_status = (
                f"本次读取 {counts['current_new'] + counts['current_changed'] + counts['current_unchanged']} 项成功；"
                f"{counts['current_unchanged']} 项未变化，{inserted} 项新增记录；"
                f"{counts['historical_unverified']} 项仅保留历史值，{counts['unavailable']} 项仍未知。"
            )
        except Exception as exc:
            if self._session is not None and not self._closed:
                try:
                    stale_facts = self._session.latest_automatic_facts_unverified()
                    self._profile_facts = [
                        {
                            **fact,
                            "source_label": self._source_label(fact.get("source", "")),
                            "current_source_label": "",
                            "refresh_label": self._freshness_label("historical_unverified"),
                        }
                        for fact in stale_facts
                    ]
                except Exception:
                    self._profile_facts = [
                        {
                            **fact,
                            "refresh_state": "historical_unverified",
                            "refresh_label": self._freshness_label("historical_unverified"),
                            "current_source_label": "",
                        }
                        for fact in self._profile_facts
                    ]
            self._profile_status = (
                f"设备档案刷新失败（{type(exc).__name__}）；显示的历史值未经本次确认。"
            )
        self.changed.emit()

    @Slot(str, str, str, str, result=bool)
    def createManualObservation(
        self, title: str, category: str, details: str, observation_note: str
    ) -> bool:
        """Create a manual observation without returning its database ID to QML."""
        self._last_created_case_id = None
        if not self._enabled or self._closed:
            self._health_operation_status = "当前会话未启用隔离设备实验；没有创建记录。"
            self.changed.emit()
            return False
        try:
            case_id = self._ensure_session().create_manual_observation(
                title, category, details, observation_note
            )
            self._last_created_case_id = case_id
            self._health_operation_status = (
                "人工观察与笔记已写入并核验；记录状态为待观察，不代表确诊。"
            )
            success = True
        except Exception as exc:
            case_id = int(getattr(exc, "case_id", 0) or 0)
            self._last_created_case_id = case_id or None
            if case_id:
                self._health_operation_status = (
                    "人工观察已创建，但初始笔记保存失败；记录仍保留，可从列表查看。"
                )
            else:
                self._health_operation_status = (
                    f"观察记录未能保存（{type(exc).__name__}）；没有确认或诊断问题。"
                )
            success = False
        self.changed.emit()
        return success

    def take_last_created_case_id(self) -> int | None:
        """Internal bridge handoff; the numeric database ID never crosses to QML."""
        value = self._last_created_case_id
        self._last_created_case_id = None
        return value

    def report_health_operation_status(self, value: str) -> None:
        self._health_operation_status = str(value)
        self.changed.emit()

    def append_health_note_internal(self, case_id: int, note_kind: str, content: str) -> bool:
        if not self._enabled or self._closed:
            self._health_operation_status = "当前会话未启用隔离设备实验；没有添加记录。"
            self.changed.emit()
            return False
        receipt = None
        before = None
        try:
            session = self._ensure_session()
            before = _health_case_state(session, case_id)
            session.clear_append_receipt()
            session.append_health_note(case_id, note_kind, content)
            self._health_operation_status = "人工记录已写入并核验；未执行其中描述的系统操作。"
            success = True
        except Exception as exc:
            session = self._session
            if session is not None and not session.closed:
                try:
                    receipt = session.take_append_receipt()
                    if (receipt is not None and receipt[:3] == (
                            int(case_id), str(note_kind).strip(), str(content).strip())):
                        note_id = receipt[3]
                        after = _health_case_state(session, case_id)
                    else:
                        note_id, after = None, None
                    if (before is not None and after is not None and note_id is not None
            and _append_matches_exact_commit(
                                before, after, note_id, str(note_kind).strip(), str(content).strip(),
                            )):
                        self._health_operation_status = (
                            "记录写入后响应异常；已按精确的新记录身份及关联状态重新读取核验。"
                        )
                        success = True
                    else:
                        self._health_operation_status = (
                            "没有本次写入的精确记录证据；保存状态未确认，请先刷新历史，不要重复提交。"
                        )
                        success = False
                except Exception:
                    self._health_operation_status = "记录写入结果未知；请先刷新历史核验，不要重复提交。"
                    success = False
            else:
                self._health_operation_status = f"记录未能保存（{type(exc).__name__}）。"
                success = False
        self.changed.emit()
        return success

    def confirm_health_question_internal(self, case_id: int, note_id: int) -> bool:
        if not self._enabled or self._closed:
            self._health_operation_status = "当前会话未启用隔离设备实验；问题未确认。"
            self.changed.emit()
            return False
        session = None
        before = None
        try:
            session = self._ensure_session()
            before = _health_case_state(session, case_id)
            result = session.confirm_health_question(case_id, note_id)
            self._health_operation_status = (
                "问题已确认并重新读取核验；这不表示设备已修复，也不会自动解决记录。"
                if result == "confirmed" else
                "该问题此前已确认；重新读取核验后未重复写入。"
            )
            success = True
        except Exception as exc:
            try:
                after = _health_case_state(session, case_id) if session is not None and not session.closed else None
                if before is not None and after is not None and _confirm_matches_exact_commit(
                        before, after, int(note_id)):
                    self._health_operation_status = (
                        "确认响应中断；问题、父记录及同一记录的其他问题状态均已重新读取核验。"
                    )
                    success = True
                else:
                    self._health_operation_status = (
                        f"确认操作结果未确认（{type(exc).__name__}）；请刷新后核验，不要重复操作。"
                    )
                    success = False
            except Exception:
                self._health_operation_status = "问题确认结果未知；请刷新核验，不要重复操作。"
                success = False
        self.changed.emit()
        return success

    def resolve_health_case_internal(self, case_id: int) -> bool:
        if not self._enabled or self._closed:
            self._health_operation_status = "当前会话未启用隔离设备实验；记录未解决。"
            self.changed.emit()
            return False
        session = None
        before = None
        try:
            session = self._ensure_session()
            before = _health_case_state(session, case_id)
            result = session.resolve_health_case(case_id)
            self._health_operation_status = (
                "记录已标记为已解决并重新读取核验；未确认问题仍保留，设备未被诊断或修复。"
                if result == "resolved" else
                "该记录此前已解决；重新读取核验后未改写原解决时间。"
            )
            success = True
        except Exception as exc:
            try:
                after = _health_case_state(session, case_id) if session is not None and not session.closed else None
                if before is not None and after is not None and _resolve_matches_exact_commit(before, after):
                    self._health_operation_status = (
                        "解决响应中断；记录状态、解决时间及待确认问题状态均已重新读取核验；未代表系统修复。"
                    )
                    success = True
                else:
                    self._health_operation_status = (
                        f"解决操作结果未确认（{type(exc).__name__}）；请刷新后核验，不要重复操作。"
                    )
                    success = False
            except Exception:
                self._health_operation_status = "记录解决结果未知；请刷新核验，不要重复操作。"
                success = False
        self.changed.emit()
        return success

    @staticmethod
    def _freshness_label(state: str) -> str:
        return {
            "current_new": "本次读取成功 · 首次记录",
            "current_changed": "本次读取成功 · 数值已变化",
            "current_unchanged": "本次读取成功 · 数值未变化",
            "historical_unverified": "历史值 · 本次未取得或刷新失败",
            "unavailable": "本次未取得 · 暂无历史记录",
            "current_invalid": "本次读取值无效",
        }.get(str(state), "读取状态未知")

    @Slot()
    def shutdown(self) -> None:
        if self._closed:
            return
        if not self.prepareClose():
            raise RuntimeError("device_history_cleanup_unresolved")
        self._closed = True
        self._timer.stop()
        if self._session is not None:
            try:
                self._session.close()
            finally:
                self._session = None
        self._state = "closed"
        self._status = "设备监测服务已关闭；本次会话不会继续采样。"
        self.changed.emit()

    @staticmethod
    def _source_label(source: str) -> str:
        value = str(source).casefold()
        if value.startswith("python platform api"):
            return "系统平台信息"
        if "globalmemorystatusex" in value:
            return "Windows 内存接口"
        if "registry" in value:
            return "Windows 本机登记信息"
        if "synthetic" in value or "合成" in value:
            return "合成测试来源"
        return "未归类来源"

    def _on_timeout(self) -> None:
        if self._sample_in_progress or self._closed or not self._timer.isActive():
            return
        self._sample_in_progress = True
        started = time.perf_counter()
        try:
            session = self._ensure_session()
            sample = session.tick()
            if sample is None:
                return
            self._sample_count += 1
            self._last_sample_time = sample.collected_at.astimezone().strftime("%Y-%m-%d %H:%M:%S %Z")
            self._cpu_text = self._value(sample.cpu_percent, "%")
            self._frequency_text = self._value(sample.cpu_frequency_ghz, " GHz")
            self._memory_text = self._value(sample.memory_percent, "%")
            self._memory_total_text = self._memory_total(sample.memory_total_bytes)
            self._power_text = {
                "plugged_in": "已接通电源",
                "unplugged": "未接通电源",
                "unknown": "未知",
            }.get(sample.power_state, "未知")
            reasons = sample.unavailable_reasons
            fields = (
                ("cpu_percent", "CPU 使用率"),
                ("cpu_frequency_ghz", "CPU 频率"),
                ("memory", "内存"),
                ("power_state", "供电状态"),
            )
            self._unavailable_summary = "；".join(
                f"{label}：{reasons[key]}"
                for key, label in fields if reasons.get(key)
            ) or "本次样本未报告不可用项。"
            self._state = "monitoring" if self._timer.isActive() else "paused"
            self._status = (
                f"采样完成 · 间隔约 {self._sample_interval_seconds} 秒；"
                "采样状态不构成诊断结论。"
            )
            if self._automation_event_handler is not None and session.last_transition is not None:
                try:
                    self._automation_event_handler(
                        session.previous_sample, sample, session.last_transition,
                    )
                except Exception:
                    # Device monitoring remains accurate; event delivery failure
                    # is reported by the automation owner and never inferred as
                    # a completed rule run.
                    pass
        except Exception as exc:
            self._timer.stop()
            if self._session is not None and not self._closed:
                try:
                    self._session.pause()
                except Exception:
                    pass
            self._state = "failed"
            self._status = f"采样失败：{type(exc).__name__}；监测已停止。"
            self._unavailable_summary = "未能取得本次样本；请查看本机权限或系统 API 状态。"
        finally:
            self._last_sample_duration_ms = (time.perf_counter() - started) * 1000.0
            self._sample_in_progress = False
            self.changed.emit()

    @staticmethod
    def _value(value, suffix: str) -> str:
        return "不可用" if value is None else f"{float(value):.1f}{suffix}"

    @staticmethod
    def _memory_total(value) -> str:
        if value is None:
            return "不可用"
        return f"{int(value) / (1024 ** 3):.1f} GiB"
