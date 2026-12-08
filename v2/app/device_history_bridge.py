"""Asynchronous, identity-bound Qt bridge for read-only device history."""
from __future__ import annotations

from pathlib import Path
import secrets
import threading

from PySide6.QtCore import QObject, Property, QRunnable, QThreadPool, QTimer, Qt, Signal, Slot

from domain.device_history import DeviceHistoryService


class _HistoryWorkerSignals(QObject):
    finished = Signal(int, int, int, str, object, str)


class _HistoryWorker(QRunnable):
    def __init__(
        self, request_id: int, generation: int, selection_epoch: int, kind: str,
        database_path: Path, case_id: int | None, signals: _HistoryWorkerSignals,
        sample_interval_seconds: int,
        cancel_event: threading.Event,
    ):
        super().__init__()
        self.setAutoDelete(False)
        self.request_id = request_id
        self.generation = generation
        self.selection_epoch = selection_epoch
        self.kind = kind
        self.database_path = Path(database_path)
        self.case_id = case_id
        self.signals = signals
        self.sample_interval_seconds = int(sample_interval_seconds)
        self.cancel_event = cancel_event

    @Slot()
    def run(self) -> None:
        try:
            service = DeviceHistoryService(
                self.database_path, sample_interval_seconds=self.sample_interval_seconds,
                cancel_event=self.cancel_event,
            )
            if self.kind == "snapshot":
                result = service.load_snapshot()
                if self.case_id is not None:
                    result["selected_detail"] = service.load_case_detail(self.case_id)
            else:
                result = service.load_case_detail(self.case_id)
            self.signals.finished.emit(
                self.request_id, self.generation, self.selection_epoch, self.kind, result, ""
            )
        except Exception as exc:
            self.signals.finished.emit(
                self.request_id, self.generation, self.selection_epoch, self.kind,
                None, type(exc).__name__,
            )

class DeviceHistoryBridge(QObject):
    changed = Signal()

    def __init__(
        self,
        *,
        enabled: bool,
        database_path: Path | None,
        sample_interval_seconds: int = 10,
        persistent_session: bool = False,
        synthetic_fixture: bool = False,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._enabled = bool(enabled)
        self._database_path = Path(database_path) if database_path is not None else None
        self._sample_interval_seconds = max(1, int(sample_interval_seconds))
        self._persistent_session = bool(persistent_session)
        if self._enabled and self._database_path is None:
            raise ValueError("设备历史必须绑定临时隔离数据库")
        self._synthetic_fixture = bool(synthetic_fixture)
        self._status = (
            "合成测试夹具；只读查询，不采样。"
            if self._synthetic_fixture else
            "尚未读取设备历史；浏览不会创建采样或写入数据库。"
        )
        self._loading = False
        self._summary: dict = {}
        self._health_cases: list[dict] = []
        self._health_cases_limited = False
        self._data_fresh = False
        self._has_snapshot = False
        self._last_read_error = False
        self._case_ids: dict[str, tuple[int, int]] = {}
        self._health_note_drafts: dict[int, str] = {}
        self._note_ids: dict[str, tuple[int, int, int, str]] = {}
        self._selected_detail: dict = {}
        self._selected_token = ""
        self._thread = None  # compatibility: history work is owned by the pool
        self._thread_pool = QThreadPool(self)
        self._thread_pool.setMaxThreadCount(1)
        self._worker: _HistoryWorker | None = None
        self._worker_signals: _HistoryWorkerSignals | None = None
        self._completed_payload: tuple | None = None
        self._request_id = 0
        self._active_request_id = 0
        self._active_token = ""
        self._generation = 0
        self._selection_epoch = 0
        self._view_active = True
        self._pending_refresh = False
        self._pending_case_id: int | None = None
        self._pending_selection: tuple[int, str, int, int] | None = None
        self._closed = False
        self._cancel_event = threading.Event()
        self._shutdown_status = "设备历史只读服务仍可使用。"

    @Property(bool, notify=changed)
    def enabled(self) -> bool:
        return self._enabled and not self._closed

    @Property(bool, notify=changed)
    def loading(self) -> bool:
        return self._loading

    @Property(str, notify=changed)
    def status(self) -> str:
        if self._closed:
            return self._shutdown_status
        return self._status

    @Property(str, notify=changed)
    def statusCode(self) -> str:
        if not self._enabled or self._closed:
            return "disconnected"
        if self._loading:
            return "stale" if self._has_snapshot and not self._data_fresh else "loading"
        if self._last_read_error:
            return "read_failed"
        if self._data_fresh:
            return "ready"
        if self._has_snapshot:
            return "stale"
        return "not_loaded"

    @Property(str, notify=changed)
    def sourceLabel(self) -> str:
        if self._closed:
            return "设备历史服务已关闭"
        if not self._enabled:
            return "当前模式未启用设备历史"
        if self._synthetic_fixture:
            return "合成测试夹具"
        return (
            "V2 持久化隔离会话 · 本地记录"
            if self._persistent_session else "隔离设备实验 · 本地记录"
        )

    @Property("QVariantMap", notify=changed)
    def trendSummary(self) -> dict:
        return dict(self._summary)

    @Property("QVariantList", notify=changed)
    def healthCases(self) -> list[dict]:
        return [dict(item) for item in self._health_cases]

    @Property(bool, notify=changed)
    def healthCasesLimited(self) -> bool:
        return self._health_cases_limited

    @Property(bool, notify=changed)
    def dataFresh(self) -> bool:
        return self._data_fresh

    @Property("QVariantMap", notify=changed)
    def selectedHealthDetail(self) -> dict:
        return dict(self._selected_detail)

    @Property(str, notify=changed)
    def selectedHealthToken(self) -> str:
        return self._selected_token

    @Property(bool, notify=changed)
    def shutdownComplete(self) -> bool:
        if not self._closed:
            return False
        return self._finish_shutdown_if_idle()

    @Property(str, notify=changed)
    def shutdownStatus(self) -> str:
        return self._shutdown_status

    @Slot()
    def refresh(self) -> None:
        if not self._enabled or self._closed:
            self._status = "当前模式未启用设备历史；不会读取设备数据。"
            self.changed.emit()
            return
        if not self._view_active:
            self._status = "设备历史页面未激活；本次没有读取记录。"
            self.changed.emit()
            return
        self._generation += 1
        self._selection_epoch += 1
        self._pending_case_id = None
        self._pending_selection = None
        self._selected_detail = {}
        self._selected_token = ""
        self._note_ids.clear()
        self._data_fresh = False
        if self._loading:
            self._pending_refresh = True
            self._status = "正在切换到最新只读刷新；较早结果不会覆盖新状态。"
            self.changed.emit()
            return
        if self._database_path is None or not self._database_path.is_file():
            self._summary = {}
            self._health_cases = []
            self._case_ids = {}
            self._health_cases_limited = False
            self._data_fresh = True
            self._has_snapshot = True
            self._last_read_error = False
            self._status = "尚无隔离历史数据库；本次只读浏览没有创建数据库或采样。"
            self.changed.emit()
            return
        self._status = "正在只读读取本次隔离会话的历史；现有内容（若有）为上次读取结果。"
        self._start_worker("snapshot", None)

    @Slot(bool)
    def setHistoryPageActive(self, active: bool) -> None:
        active = bool(active)
        if active == self._view_active or self._closed:
            return
        self._view_active = active
        self._generation += 1
        self._selection_epoch += 1
        self._pending_refresh = False
        self._pending_case_id = None
        self._pending_selection = None
        self._selected_detail = {}
        self._selected_token = ""
        self._note_ids.clear()
        if not active:
            self._case_ids.clear()
            self._status = "已离开设备历史页面；在途读取结果不会恢复旧详情。"
        self.changed.emit()

    @Slot(str)
    def selectHealthCase(self, token: str) -> None:
        if not self._enabled or self._closed or not self._view_active:
            return
        identity = self._case_ids.get(str(token))
        if identity is None or identity[1] != self._generation:
            self._selection_epoch += 1
            self._pending_selection = None
            self._selected_detail = {}
            self._selected_token = ""
            self._status = "所选记录已过期；请刷新列表后重试。"
            self.changed.emit()
            return
        case_id = identity[0]
        self._selection_epoch += 1
        self._selected_detail = {}
        self._selected_token = str(token)
        self._note_ids.clear()
        epoch = self._selection_epoch
        if self._loading:
            self._pending_selection = (case_id, str(token), self._generation, epoch)
            self._status = "正在切换所选记录；旧详情不会覆盖当前选择。"
            self.changed.emit()
            return
        self._status = "正在只读读取记录详情…"
        self._start_worker("detail", case_id, token=str(token), selection_epoch=epoch)

    @Slot()
    def clearHealthDetail(self) -> None:
        self._selection_epoch += 1
        self._pending_selection = None
        self._selected_detail = {}
        self._selected_token = ""
        self._note_ids.clear()
        self._status = "详情已收起；在途结果不会重新显示。"
        self.changed.emit()

    def setHealthNoteDraft(self, token: str, text: str) -> None:
        identity = self._case_ids.get(str(token))
        if identity is None or identity[1] != self._generation or not self._view_active:
            return
        value = str(text)
        if len(value) > 4000:
            value = value[:4000]
        case_id = int(identity[0])
        if value:
            self._health_note_drafts[case_id] = value
        else:
            self._health_note_drafts.pop(case_id, None)

    def healthNoteDraft(self, token: str) -> str:
        identity = self._case_ids.get(str(token))
        if identity is None or identity[1] != self._generation:
            return ""
        return self._health_note_drafts.get(int(identity[0]), "")

    def clearHealthNoteDraftForCase(self, case_id: int) -> None:
        self._health_note_drafts.pop(int(case_id), None)

    def case_id_for_token(self, token: str) -> int | None:
        identity = self._case_ids.get(str(token))
        if (identity is None or identity[1] != self._generation
                or str(token) != self._selected_token or not self._selected_detail):
            return None
        return identity[0]

    def note_id_for_token(self, case_token: str, note_token: str) -> tuple[int, int] | None:
        identity = self._note_ids.get(str(note_token))
        case_id = self.case_id_for_token(case_token)
        if (case_id is None or identity is None or identity[2] != self._generation
                or identity[3] != str(case_token) or identity[1] != case_id):
            return None
        return identity[0], case_id

    def refresh_after_save(self, case_id: int) -> None:
        if self._closed or not self._enabled or not self._view_active:
            return
        self._generation += 1
        self._selection_epoch += 1
        self._pending_case_id = int(case_id)
        self._pending_selection = None
        self._selected_detail = {}
        self._selected_token = ""
        self._note_ids.clear()
        self._data_fresh = False
        self._status = "记录已提交；正在重新读取并核验隔离数据库。"
        if self._loading:
            self._pending_refresh = True
            self.changed.emit()
            return
        self._start_worker("snapshot", int(case_id))

    @Slot(result=bool)
    def shutdown(self) -> bool:
        if self._closed:
            return self._finish_shutdown_if_idle()
        self._closed = True
        self._view_active = False
        self._cancel_event.set()
        self._generation += 1
        self._selection_epoch += 1
        self._pending_refresh = False
        self._pending_case_id = None
        self._pending_selection = None
        self._note_ids.clear()
        self._data_fresh = False
        self._status = "设备历史服务已关闭；当前会话不再读取或更新记录。"
        complete = self._finish_shutdown_if_idle()
        self._shutdown_status = (
            "设备历史读取已退出；只读连接可以安全释放。" if complete else
            "正在取消设备历史只读读取；保留临时数据库，等待读取连接退出。"
        )
        self.changed.emit()
        return complete

    def _finish_shutdown_if_idle(self) -> bool:
        if self._thread_pool.activeThreadCount() != 0:
            return False
        if not self._thread_pool.waitForDone(0):
            return False
        self._worker = None
        self._worker_signals = None
        self._completed_payload = None
        return True

    @Slot(int, result=bool)
    def waitForShutdown(self, timeout_ms: int = 250) -> bool:
        """Bounded escape-path wait; normal window closing polls asynchronously."""
        self.shutdown()
        bounded = min(250, max(0, int(timeout_ms)))
        self._thread_pool.waitForDone(bounded)
        complete = self._finish_shutdown_if_idle()
        if complete:
            self._shutdown_status = "设备历史读取已退出；只读连接可以安全释放。"
            self.changed.emit()
        return complete

    def _start_worker(
        self, kind: str, case_id: int | None,
        *, token: str = "", selection_epoch: int | None = None,
    ) -> None:
        if self._closed or not self._enabled or self._database_path is None:
            return
        if self._thread_pool.activeThreadCount():
            return
        self._request_id += 1
        request_id = self._request_id
        epoch = self._selection_epoch if selection_epoch is None else selection_epoch
        signals = _HistoryWorkerSignals(self)
        worker = _HistoryWorker(
            request_id, self._generation, epoch, kind, self._database_path,
            case_id, signals, self._sample_interval_seconds, self._cancel_event,
        )
        signals.finished.connect(self._queue_worker_result, Qt.ConnectionType.QueuedConnection)
        self._worker_signals = signals
        self._worker = worker
        self._completed_payload = None
        self._active_request_id = request_id
        self._loading = True
        self._active_token = token
        self._thread_pool.start(worker)
        self.changed.emit()
    @Slot(int, int, int, str, object, str)
    def _queue_worker_result(
        self, request_id: int, generation: int, selection_epoch: int,
        kind: str, result, error_type: str,
    ) -> None:
        if self._closed:
            return
        self._completed_payload = (
            request_id, generation, selection_epoch, kind, result, error_type
        )
        QTimer.singleShot(0, lambda current=request_id: self._finish_worker_after_exit(current))

    def _finish_worker_after_exit(self, request_id: int) -> None:
        if self._closed or request_id != self._active_request_id:
            return
        if self._thread_pool.activeThreadCount():
            QTimer.singleShot(1, lambda current=request_id: self._finish_worker_after_exit(current))
            return
        self._worker = None
        self._worker_signals = None
        payload = self._completed_payload
        if payload is not None and payload[0] == request_id:
            self._completed_payload = None
            self._on_worker_finished(*payload)
    @Slot(int, int, int, str, object, str)
    def _on_worker_finished(
        self, request_id: int, generation: int, selection_epoch: int,
        kind: str, result, error_type: str,
    ) -> None:
        if self._closed or request_id != self._active_request_id:
            return
        self._loading = False
        context_current = generation == self._generation and self._view_active
        selection_current = (
            context_current and selection_epoch == self._selection_epoch
            and self._active_token == self._selected_token
        )
        if context_current and error_type:
            self._last_read_error = True
            if kind == "snapshot":
                self._data_fresh = False
            if selection_epoch == self._selection_epoch:
                self._selected_detail = {}
            self._status = f"历史只读读取失败（{error_type}）；数据库内容未修改。"
        elif context_current and kind == "snapshot":
            self._apply_snapshot(
                result,
                include_selected=selection_epoch == self._selection_epoch,
            )
        elif selection_current and kind == "detail":
            self._selected_detail = self._safe_detail(result or {}, self._selected_token)
            self._status = "已读取记录详情；查看不会更改状态或记录。"
        # A stale result only closes its own loading state; it cannot replace data.
        pending_refresh = self._pending_refresh
        pending_case_id = self._pending_case_id
        pending_selection = self._pending_selection
        self._pending_refresh = False
        self._pending_case_id = None
        self._pending_selection = None
        self._worker = None
        self.changed.emit()
        if self._closed or not self._view_active:
            return
        if pending_refresh:
            self._start_worker("snapshot", pending_case_id)
        elif pending_selection is not None:
            case_id, token, pending_generation, pending_epoch = pending_selection
            if (pending_generation == self._generation and pending_epoch == self._selection_epoch
                    and token == self._selected_token):
                self._status = "正在只读读取记录详情…"
                self._start_worker("detail", case_id, token=token, selection_epoch=pending_epoch)

    def _apply_snapshot(self, result: dict | None, *, include_selected: bool) -> None:
        snapshot = result or {}
        self._summary = dict(snapshot.get("summary") or {})
        self._health_cases = []
        self._case_ids = {}
        self._note_ids.clear()
        self._health_cases_limited = bool(snapshot.get("health_cases_limited"))
        self._data_fresh = True
        self._has_snapshot = True
        self._last_read_error = False
        for row in snapshot.get("health_cases") or []:
            case_id = int(row.get("id", 0))
            if case_id <= 0:
                continue
            token = secrets.token_hex(16)
            self._case_ids[token] = (case_id, self._generation)
            safe_row = {key: value for key, value in row.items() if key != "id"}
            self._health_cases.append({
                **safe_row, "token": token, "status_label": _status_label(row.get("status"))
            })
        total = int(snapshot.get("health_case_total", len(self._health_cases)))
        shown = len(self._health_cases)
        limited = bool(snapshot.get("health_cases_limited"))
        read_ms = float(self._summary.get("read_duration_ms", 0.0))
        case_total_label = f"至少 {total}" if limited else str(total)
        sample_count = int(self._summary.get("sample_count", 0))
        if self._summary.get("history_sample_limited"):
            sample_label = f"最近最多 {sample_count} 条采样"
        else:
            sample_label = f"{sample_count} 条采样"
        self._status = (
            f"历史只读刷新完成：{sample_label}、"
            f"{case_total_label} 条健康记录（显示 {shown}{'，列表已截取' if limited else ''}），"
            f"查询 {read_ms:.1f} ms。未创建任务或改变历史。"
        )
        selected_detail = snapshot.get("selected_detail") if include_selected else None
        if selected_detail:
            selected_id = int((selected_detail.get("case") or {}).get("id", 0))
            token = next((key for key, (value, _gen) in self._case_ids.items()
                          if value == selected_id), "")
            if token:
                self._selected_detail = self._safe_detail(selected_detail, token)
                self._selected_token = token
                return
        self._selected_detail = {}
        self._selected_token = ""

    def _safe_detail(self, value: dict, case_token: str) -> dict:
        result = dict(value or {})
        case = dict(result.get("case") or {})
        case.pop("id", None)
        case["status_label"] = _status_label(case.get("status"))
        result["case"] = case
        safe_notes = []
        case_identity = self._case_ids.get(case_token)
        if case_identity is None or case_identity[1] != self._generation:
            return {}
        case_id = case_identity[0]
        for row in result.get("notes") or []:
            item = dict(row)
            note_id = item.pop("id", None)
            if isinstance(note_id, int) and note_id > 0:
                note_token = secrets.token_hex(16)
                self._note_ids[note_token] = (note_id, case_id, self._generation, case_token)
                item["token"] = note_token
            item["kind_label"] = {
                "observation": "人工观察", "action": "人工处理记录",
                "result": "处理结果记录", "question": "待确认问题",
            }.get(str(item.get("note_kind")), "类型未知")
            item["pending_confirmation"] = (
                item.get("note_kind") == "question" and not item.get("resolved_at_utc")
            )
            safe_notes.append(item)
        result["notes"] = safe_notes
        return result


def _status_label(status: object) -> str:
    return {
        "open": "待观察",
        "monitoring": "观察中",
        "resolved": "已解决（历史状态）",
    }.get(str(status), "状态未知")
