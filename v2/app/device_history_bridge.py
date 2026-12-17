"""Asynchronous Qt bridge for read-only device history views."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QObject, Property, QThread, Signal, Slot

from domain.device_history import DeviceHistoryService


class _HistoryWorker(QObject):
    finished = Signal(int, object, str)

    def __init__(self, request_id: int, kind: str, database_path: Path, case_id: int | None):
        super().__init__()
        self.request_id = request_id
        self.kind = kind
        self.database_path = Path(database_path)
        self.case_id = case_id

    @Slot()
    def run(self) -> None:
        try:
            service = DeviceHistoryService(self.database_path)
            if self.kind == "snapshot":
                result = service.load_snapshot()
                if self.case_id is not None:
                    result["selected_detail"] = service.load_case_detail(self.case_id)
            else:
                result = service.load_case_detail(self.case_id)
            self.finished.emit(self.request_id, result, "")
        except Exception as exc:
            self.finished.emit(self.request_id, None, type(exc).__name__)


class DeviceHistoryBridge(QObject):
    changed = Signal()

    def __init__(
        self,
        *,
        enabled: bool,
        database_path: Path | None,
        synthetic_fixture: bool = False,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._enabled = bool(enabled)
        self._database_path = Path(database_path) if database_path is not None else None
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
        self._case_ids: dict[str, int] = {}
        self._selected_detail: dict = {}
        self._selected_token = ""
        self._thread: QThread | None = None
        self._worker: _HistoryWorker | None = None
        self._request_id = 0
        self._pending_refresh = False
        self._pending_case_id: int | None = None
        self._closed = False

    @Property(bool, notify=changed)
    def enabled(self) -> bool:
        return self._enabled

    @Property(bool, notify=changed)
    def loading(self) -> bool:
        return self._loading

    @Property(str, notify=changed)
    def status(self) -> str:
        return self._status

    @Property(str, notify=changed)
    def sourceLabel(self) -> str:
        if not self._enabled:
            return "当前模式未启用设备历史"
        return "合成测试夹具" if self._synthetic_fixture else "隔离设备实验 · 本地记录"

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

    @Slot()
    def refresh(self) -> None:
        if not self._enabled or self._closed:
            self._status = "当前模式未启用设备历史；不会读取设备数据。"
            self.changed.emit()
            return
        if self._loading:
            self._pending_refresh = True
            self.changed.emit()
            return
        if self._database_path is None or not self._database_path.is_file():
            self._summary = {}
            self._health_cases = []
            self._case_ids = {}
            self._health_cases_limited = False
            self._data_fresh = True
            self._selected_detail = {}
            self._selected_token = ""
            self._status = "尚无隔离历史数据库；本次只读浏览没有创建数据库或采样。"
            self.changed.emit()
            return
        self._selected_detail = {}
        self._selected_token = ""
        self._data_fresh = False
        self._status = "正在只读读取本次隔离会话的历史；现有内容（若有）为上次读取结果。"
        self._start_worker("snapshot", None)

    @Slot(str)
    def selectHealthCase(self, token: str) -> None:
        if not self._enabled or self._closed:
            return
        case_id = self._case_ids.get(str(token))
        if case_id is None:
            self._selected_detail = {}
            self._selected_token = ""
            self._status = "所选记录已过期；请刷新列表后重试。"
            self.changed.emit()
            return
        self._selected_detail = {}
        self._selected_token = str(token)
        if self._loading:
            self._pending_case_id = case_id
            self._status = "正在读取所选记录详情…"
            self.changed.emit()
            return
        self._status = "正在只读读取记录详情…"
        self._start_worker("detail", case_id)

    @Slot()
    def clearHealthDetail(self) -> None:
        self._selected_detail = {}
        self._selected_token = ""
        self.changed.emit()

    def refresh_after_save(self, case_id: int) -> None:
        if self._closed or not self._enabled:
            return
        numeric = int(case_id)
        if self._loading:
            self._pending_refresh = True
            self._pending_case_id = numeric
        else:
            self._selected_detail = {}
            self._selected_token = ""
            self._status = "人工观察已保存；正在重新读取隔离记录。"
            self._start_worker("snapshot", numeric)

    @Slot()
    def shutdown(self) -> None:
        if self._closed:
            return
        self._closed = True
        self._pending_refresh = False
        self._pending_case_id = None
        thread = self._thread
        if thread is not None and thread.isRunning():
            thread.quit()
            thread.wait()
        self._loading = False
        self._worker = None
        self._status = "设备历史读取已关闭。"
        self.changed.emit()

    def _start_worker(self, kind: str, case_id: int | None) -> None:
        if self._database_path is None or self._closed:
            return
        self._request_id += 1
        request_id = self._request_id
        thread = self._thread
        if thread is None:
            thread = QThread(self)
            self._thread = thread
        elif thread.isRunning():
            # A completed result may reach the GUI just before its worker thread
            # exits. Joining that short tail makes reuse and shutdown deterministic.
            thread.quit()
            if not thread.wait(5000):
                self._status = "历史读取线程未能及时结束；没有启动重复读取。"
                self.changed.emit()
                return
        worker = _HistoryWorker(request_id, kind, self._database_path, case_id)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.finished.connect(self._on_worker_finished)
        worker.finished.connect(thread.quit)
        worker.finished.connect(worker.deleteLater)
        self._worker = worker
        self._loading = True
        thread.start()
        self.changed.emit()

    @Slot(int, object, str)
    def _on_worker_finished(self, request_id: int, result, error_type: str) -> None:
        if request_id != self._request_id or self._closed:
            return
        worker = self._worker
        kind = worker.kind if worker is not None else ""
        if error_type:
            self._selected_detail = {}
            self._status = f"历史只读读取失败（{error_type}）；数据库内容未修改。"
        elif kind == "snapshot":
            self._apply_snapshot(result)
        else:
            self._selected_detail = _safe_detail(result or {})
            self._status = "已读取记录详情；查看不会更改状态或记录。"
        self._loading = False
        pending_refresh = self._pending_refresh
        pending_case_id = self._pending_case_id
        self._pending_refresh = False
        self._pending_case_id = None
        self.changed.emit()
        if pending_refresh and not self._closed:
            self.refresh_after_save(pending_case_id) if pending_case_id is not None else self.refresh()
        elif pending_case_id is not None and not self._closed:
            token = next((key for key, value in self._case_ids.items() if value == pending_case_id), "")
            if token:
                self._selected_token = token
                self._status = "正在读取所选记录详情…"
                self._start_worker("detail", pending_case_id)

    def _apply_snapshot(self, result: dict | None) -> None:
        snapshot = result or {}
        self._summary = dict(snapshot.get("summary") or {})
        self._health_cases = []
        self._case_ids = {}
        self._health_cases_limited = bool(snapshot.get("health_cases_limited"))
        self._data_fresh = True
        for index, row in enumerate(snapshot.get("health_cases") or []):
            case_id = int(row.get("id", 0))
            if case_id <= 0:
                continue
            token = f"record-{index + 1}"
            self._case_ids[token] = case_id
            safe_row = {key: value for key, value in row.items() if key != "id"}
            self._health_cases.append({
                **safe_row, "token": token, "status_label": _status_label(row.get("status"))
            })
        total = int(snapshot.get("health_case_total", len(self._health_cases)))
        shown = len(self._health_cases)
        limited = bool(snapshot.get("health_cases_limited"))
        read_ms = float(self._summary.get("read_duration_ms", 0.0))
        self._status = (
            f"历史只读刷新完成：{self._summary.get('sample_count', 0)} 条采样、"
            f"{total} 条健康记录（显示 {shown}{'，列表已截取' if limited else ''}），"
            f"查询 {read_ms:.1f} ms。未创建任务或改变历史。"
        )
        selected_detail = snapshot.get("selected_detail")
        selected_id = None
        if selected_detail:
            selected_id = int((selected_detail.get("case") or {}).get("id", 0))
            self._selected_detail = _safe_detail(selected_detail)
            self._selected_token = next((token for token, value in self._case_ids.items() if value == selected_id), "")
        else:
            self._selected_detail = {}
            self._selected_token = ""

def _status_label(status: object) -> str:
    return {
        "open": "待观察",
        "monitoring": "观察中",
        "resolved": "已解决（历史状态）",
    }.get(str(status), "状态未知")


def _safe_detail(value: dict) -> dict:
    result = dict(value or {})
    case = dict(result.get("case") or {})
    case.pop("id", None)
    result["case"] = case
    return result
