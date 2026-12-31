"""Qt bridge for explicit local self-checks and offline health reports."""
from __future__ import annotations

import threading
import secrets

from PySide6.QtCore import QObject, Property, QRunnable, QThreadPool, QTimer, Qt, Signal, Slot

class _Core04WorkerSignals(QObject):
    finished = Signal(int, str, object, str, bool)


class _Core04Worker(QRunnable):
    def __init__(self, request_id, kind, adapter, cancel_event, signals):
        super().__init__()
        self.setAutoDelete(False)
        self.request_id = request_id
        self.kind = kind
        self.adapter = adapter
        self.cancel_event = cancel_event
        self.signals = signals

    @Slot()
    def run(self):
        from super_brain.diagnostics import DiagnosticCancelled

        try:
            result = (
                self.adapter.run_local_diagnostics(self.cancel_event)
                if self.kind == "diagnostics" else
                self.adapter.preview_health_report(self.cancel_event)
            )
            self.signals.finished.emit(self.request_id, self.kind, result, "", False)
        except DiagnosticCancelled:
            self.signals.finished.emit(self.request_id, self.kind, None, "", True)
        except Exception as exc:
            self.signals.finished.emit(self.request_id, self.kind, None, type(exc).__name__, False)


class DeviceCore04Bridge(QObject):
    changed = Signal()

    def __init__(self, adapter=None, *, parent=None):
        super().__init__(parent)
        self._adapter = adapter
        self._enabled = adapter is not None
        self._closed = False
        self._page_active = True
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(1)
        self._cancel_event = threading.Event()
        self._worker = None
        self._signals = None
        self._request_id = 0
        self._active_request_id = 0
        self._queued_result = None
        self._busy = False
        self._operation = ""
        self._state = "idle"
        self._status = self._mode_notice()
        self._diagnostic_snapshot = None
        self._diagnostic_snapshot_token = ""
        self._diagnostic_checks: list[dict] = []
        self._diagnostic_summary: dict = {}
        self._diagnostic_package_status = "尚未生成诊断包。"
        self._health_preview: dict = {}
        self._health_preview_token = ""
        self._health_report_status = "尚未生成设备健康报告。"
        self._shutdown_status = "设备工具仍可使用。"

    def _mode_notice(self) -> str:
        if self._closed:
            return "本地自检与报告服务已关闭；当前会话不再接收请求。"
        return (
            "仅在本次隔离设备实验中启用。自检读取隔离 SQLite 与隔离配置位置；"
            "不扫描硬件、不读取个人目录、不联网、不启动程序。"
            if self._enabled else
            "当前模式未启用本地设备自检或报告；不会读取设备数据库。"
        )

    @Property(bool, notify=changed)
    def enabled(self):
        return self._enabled and not self._closed

    @Property(bool, notify=changed)
    def pageActive(self):
        return self._page_active

    @Property(str, notify=changed)
    def diagnosticSnapshotToken(self):
        return self._diagnostic_snapshot_token

    @Property(str, notify=changed)
    def healthReportPreviewToken(self):
        return self._health_preview_token

    @Property(bool, notify=changed)
    def busy(self):
        return self._busy

    @Property(str, notify=changed)
    def state(self):
        return self._state

    @Property(str, notify=changed)
    def stateLabel(self):
        return {
            "idle": "尚未开始", "running": "检查中", "cancelling": "正在取消",
            "cancelled": "已取消", "completed": "已完成", "failed": "失败", "unknown": "状态未知",
        }.get(self._state, "状态未知")

    @Property(str, notify=changed)
    def status(self):
        if self._closed:
            return self._shutdown_status
        return self._status

    @Property(str, notify=changed)
    def modeNotice(self):
        return self._mode_notice()

    @Property(str, notify=changed)
    def operation(self):
        return self._operation

    @Property("QVariantList", notify=changed)
    def diagnosticChecks(self):
        return [dict(row) for row in self._diagnostic_checks]

    @Property("QVariantMap", notify=changed)
    def diagnosticSummary(self):
        return dict(self._diagnostic_summary)

    @Property("QVariantMap", notify=changed)
    def diagnosticPackagePreview(self):
        if not self.enabled:
            return {}
        return self._adapter.diagnostic_package_preview()

    @Property(str, notify=changed)
    def diagnosticPackageStatus(self):
        return self._diagnostic_package_status

    @Property("QVariantMap", notify=changed)
    def healthReportPreview(self):
        return dict(self._health_preview)

    @Property(str, notify=changed)
    def healthReportStatus(self):
        return self._health_report_status

    @Property(bool, notify=changed)
    def shutdownComplete(self):
        return self._closed and self._pool.activeThreadCount() == 0 and self._pool.waitForDone(0)

    @Property(str, notify=changed)
    def shutdownStatus(self):
        return self._shutdown_status

    @Slot(result=bool)
    def startDiagnostics(self):
        if not self._enabled or self._closed or self._busy:
            return False
        self._diagnostic_snapshot = None
        self._diagnostic_snapshot_token = ""
        self._diagnostic_checks = []
        self._diagnostic_summary = {}
        self._diagnostic_package_status = "本次自检结果尚未生成诊断包。"
        self._start("diagnostics")
        self._state = "running"
        self._status = "正在异步检查本次隔离 SQLite、隔离配置状态与已部署源码清单。"
        self.changed.emit()
        return True

    @Slot(result=bool)
    def previewHealthReport(self):
        if not self._enabled or self._closed or self._busy:
            return False
        self._health_preview = {}
        self._health_preview_token = ""
        self._start("health_report")
        self._state = "running"
        self._status = "正在读取有界的隔离历史，以生成本地健康报告预览。"
        self.changed.emit()
        return True

    def _start(self, kind):
        self._cancel_event.clear()
        self._request_id += 1
        request = self._request_id
        signals = _Core04WorkerSignals(self)
        worker = _Core04Worker(request, kind, self._adapter, self._cancel_event, signals)
        signals.finished.connect(self._queue_result, Qt.ConnectionType.QueuedConnection)
        self._signals = signals
        self._worker = worker
        self._queued_result = None
        self._active_request_id = request
        self._operation = kind
        self._busy = True
        self._pool.start(worker)

    @Slot()
    def cancel(self):
        if not self._busy or self._closed:
            return
        self._cancel_event.set()
        self._state = "cancelling"
        self._status = "已请求取消；等待当前只读步骤安全退出并关闭连接。"
        self.changed.emit()

    @Slot(bool)
    def createDiagnosticPackage(self, confirmed):
        self.createDiagnosticPackageForToken(self._diagnostic_snapshot_token, confirmed)

    @Slot(str, bool)
    def createDiagnosticPackageForToken(self, token, confirmed):
        self._createDiagnosticPackage(token, None, confirmed)

    @Slot(str, str, bool)
    def createDiagnosticPackageToPath(self, token, destination_path, confirmed):
        if confirmed and not str(destination_path):
            self._diagnostic_package_status = "必须先选择本地保存位置；没有创建文件。"
            self.changed.emit()
            return
        self._createDiagnosticPackage(token, str(destination_path) if destination_path else None, confirmed)

    def _createDiagnosticPackage(self, token, destination_path, confirmed):
        if (not self._enabled or self._closed or not self._page_active
                or not token or token != self._diagnostic_snapshot_token
                or self._diagnostic_snapshot is None):
            self._diagnostic_package_status = "尚无可导出的自检结果。"
            self.changed.emit()
            return
        if not confirmed:
            self._diagnostic_package_status = "已取消；没有创建诊断包。"
            self.changed.emit()
            return
        try:
            result = self._adapter.export_diagnostic_package(
                self._diagnostic_snapshot, confirmed=True,
                destination_path=destination_path,
            )
            self._diagnostic_snapshot_token = ""
            self._diagnostic_package_status = (
                f"{result['status']} 文件 {result['filename']}，{result['sizeBytes']} 字节，"
                f"SHA-256 {result['sha256']}。"
            )
        except Exception as exc:
            self._diagnostic_snapshot_token = ""
            self._diagnostic_package_status = (
                "输出清理状态未知；未能证明文件仍属于本次操作，请勿重复确认，保留本次隔离目录待检查。"
                if type(exc).__name__ == "OutputCleanupUnverified" else
                f"诊断包未能生成（{type(exc).__name__}）；未上传文件。"
            )
        self.changed.emit()

    @Slot(bool)
    def createHealthReport(self, confirmed):
        self.createHealthReportForToken(self._health_preview_token, confirmed)

    @Slot(str, bool)
    def createHealthReportForToken(self, token, confirmed):
        self._createHealthReport(token, None, confirmed)

    @Slot(str, str, bool)
    def createHealthReportToPath(self, token, destination_path, confirmed):
        if confirmed and not str(destination_path):
            self._health_report_status = "必须先选择本地保存位置；没有创建文件。"
            self.changed.emit()
            return
        self._createHealthReport(token, str(destination_path) if destination_path else None, confirmed)

    def _createHealthReport(self, token, destination_path, confirmed):
        if (not self._enabled or self._closed or not self._page_active
                or not token or token != self._health_preview_token):
            self._health_report_status = "没有有效的健康报告预览；请重新预览。"
            self.changed.emit()
            return
        if not confirmed:
            self._health_report_status = "已取消；没有创建健康报告。"
            self.changed.emit()
            return
        try:
            result = self._adapter.export_health_report(
                token, confirmed=True,
                destination_path=destination_path,
            )
            self._health_preview_token = ""
            self._health_report_status = (
                f"{result['status']} 文件 {result['filename']}，{result['sizeBytes']} 字节，"
                f"SHA-256 {result['sha256']}。"
            )
        except Exception as exc:
            self._health_preview_token = ""
            self._health_preview = {}
            self._health_report_status = (
                "报告预览已过期或无法核验；没有写入输出，请重新预览。"
                if isinstance(exc, ValueError) else
                "输出清理状态未知；未能证明文件仍属于本次操作，请勿重复确认，保留本次隔离目录待检查。"
                if type(exc).__name__ == "OutputCleanupUnverified" else
                f"离线健康报告未能生成（{type(exc).__name__}）。"
            )
        self.changed.emit()

    @Slot(int, str, object, str, bool)
    def _queue_result(self, request_id, kind, result, error_type, cancelled):
        if self._closed:
            return
        self._queued_result = (request_id, kind, result, error_type, cancelled)
        QTimer.singleShot(0, lambda current=request_id: self._publish_when_worker_stops(current))

    def _publish_when_worker_stops(self, request_id):
        if self._closed or request_id != self._active_request_id:
            return
        if self._pool.activeThreadCount():
            QTimer.singleShot(1, lambda current=request_id: self._publish_when_worker_stops(current))
            return
        payload = self._queued_result
        self._worker = None
        self._signals = None
        self._queued_result = None
        self._busy = False
        if not self._page_active and payload is not None and not payload[4]:
            _request, kind, result, _error_type, _cancelled = payload
            if kind == "health_report" and isinstance(result, tuple) and self._adapter is not None:
                invalidate = getattr(self._adapter, "invalidate_health_report_preview", None)
                if invalidate is not None:
                    invalidate(result[0])
            self._health_preview_token = ""
            self._health_preview = {}
            self._diagnostic_snapshot = None
            self._diagnostic_snapshot_token = ""
            self._state = "cancelled"
            self._status = "已离开设备自检页；本次只读结果未保留，对话框不会重新打开。"
        elif payload is None:
            self._state = "unknown"
            self._status = "读取结束但未取得结果；请重新运行检查。"
        else:
            _request, kind, result, error_type, cancelled = payload
            if cancelled:
                self._state = "cancelled"
                self._status = "已取消；没有执行系统修复或外部操作。"
            elif error_type:
                self._state = "failed"
                self._status = f"本地只读操作失败（{error_type}）；没有执行系统操作。"
            elif kind == "diagnostics":
                self._accept_diagnostics(result)
                self._state = "completed"
                self._status = "本地自检完成；结果仅代表当前隔离会话可读取的范围。"
            else:
                self._health_preview_token, self._health_preview = result
                self._health_report_status = "健康报告预览已生成；预览本身未创建文件。"
                self._state = "completed"
                self._status = "健康报告预览已就绪；隔离数据库未改变。"
        self._operation = ""
        self.changed.emit()

    def _accept_diagnostics(self, snapshot):
        if snapshot is None:
            self._state = "unknown"
            self._status = "自检没有返回可核验结果。"
            return
        self._diagnostic_snapshot = snapshot
        self._diagnostic_snapshot_token = secrets.token_hex(16)
        document = snapshot.to_export_document()
        self._diagnostic_checks = [
            {
                "id": item["id"],
                "label": _CHECK_LABELS.get(item["id"], "检查项"),
                "severity": item["severity"],
                "severityLabel": _SEVERITY_LABELS.get(item["severity"], "状态未知"),
                "detail": _CHECK_CODE_LABELS.get(item["code"], "结果未知；请保留此状态并重新检查。"),
            }
            for item in document.get("checks", [])
        ]
        database = document.get("database", {})
        self._diagnostic_summary = {
            "severity": document.get("overall_severity", "unknown"),
            "severityLabel": _SEVERITY_LABELS.get(document.get("overall_severity", "unknown"), "状态未知"),
            "generatedAtUtc": document.get("generated_at_utc", "未知"),
            "databaseState": database.get("state", "unknown"),
            "databaseStateLabel": {
                "read_only_success": "只读可用", "busy": "繁忙", "unavailable": "不可用",
                "unknown": "未知",
            }.get(database.get("state", "unknown"), "未知"),
            "schemaVersion": database.get("schema_version"),
            "tablesPresent": database.get("tables_present"),
            "tablesExpected": database.get("tables_expected"),
            "missingTables": database.get("missing_tables"),
            "deviceState": document.get("device_state", "unknown"),
        }

    @Slot(bool)
    def setPageActive(self, active):
        active = bool(active)
        if self._closed or active == self._page_active:
            return
        self._page_active = active
        if not active:
            if self._health_preview_token and self._adapter is not None:
                self._adapter.invalidate_health_report_preview(self._health_preview_token)
            self._health_preview_token = ""
            self._health_preview = {}
            self._diagnostic_snapshot = None
            self._diagnostic_snapshot_token = ""
            if self._busy:
                self.cancel()
            self._diagnostic_package_status = "已离开设备自检页；需重新自检后才能创建诊断包。"
            self._health_report_status = "已离开设备自检页；报告预览已失效，请重新预览。"
        self.changed.emit()

    @Slot(result=bool)
    def shutdown(self):
        if self._closed:
            return self.shutdownComplete
        self._closed = True
        self._cancel_event.set()
        self._diagnostic_snapshot = None
        self._diagnostic_snapshot_token = ""
        self._health_preview = {}
        self._health_preview_token = ""
        complete = self.shutdownComplete
        self._shutdown_status = (
            "本地自检与报告工作已退出；临时数据库可以安全关闭。" if complete else
            "正在取消本地只读工作；保留临时数据库等待连接关闭。"
        )
        self.changed.emit()
        return complete

    @Slot(int, result=bool)
    def waitForShutdown(self, timeout_ms=250):
        self.shutdown()
        self._pool.waitForDone(min(250, max(0, int(timeout_ms))))
        complete = self.shutdownComplete
        if complete:
            self._shutdown_status = "本地自检与报告工作已退出；临时数据库可以安全关闭。"
            self.changed.emit()
        return complete


_CHECK_LABELS = {
    "configuration": "本次隔离配置",
    "database": "本次隔离数据库",
    "schema": "数据库版本",
    "database_objects": "数据库结构",
    "task_aggregates": "本地记录汇总",
    "module_dependencies": "随应用部署的模块清单",
    "module_platform": "平台能力提示",
    "skills": "内置能力登记",
    "manual_review": "待人工复核记录",
    "device_snapshot": "已有设备状态记录",
}
_SEVERITY_LABELS = {
    "normal": "正常", "attention": "需留意", "unknown": "未知", "error": "异常",
}
_CHECK_CODE_LABELS = {
    "configuration_file_missing": "尚无隔离配置文件；本检查不会创建配置。",
    "configuration_exceeds_size_limit": "隔离配置超过读取上限。",
    "configuration_invalid_or_unreadable": "隔离配置格式异常或无法读取。",
    "configuration_valid": "隔离配置读取正常。",
    "database_file_unavailable": "隔离数据库文件不可用。",
    "database_read_only_open": "隔离数据库已只读打开。",
    "database_busy_or_check_timed_out": "数据库繁忙或检查达到时间上限。",
    "database_read_failed": "隔离数据库读取失败。",
    "schema_unavailable": "数据库版本信息不可用。",
    "schema_version_current": "数据库版本与当前工具匹配。",
    "schema_version_older": "数据库版本较旧。",
    "schema_version_newer_than_supported": "数据库版本高于当前工具支持范围。",
    "database_objects_unavailable": "数据库结构检查不可用。",
    "required_database_objects_missing": "发现缺少的数据库结构项。",
    "required_database_objects_present": "所需数据库结构项均存在。",
    "some_task_tables_unavailable": "部分本地记录表不可用。",
    "task_aggregates_available": "本地记录汇总可读取。",
    "task_aggregates_unavailable": "本地记录汇总不可用。",
    "module_code_missing": "有应用源码清单项缺失。",
    "module_dependency_missing": "有依赖项不可用。",
    "module_dependency_check_unknown": "依赖项未运行探测；状态未知。",
    "module_dependencies_available": "依赖项检查已完成。",
    "platform_limited": "部分能力受当前平台限制。",
    "builtin_skill_configuration_missing": "有内置能力登记缺失。",
    "builtin_skill_state_unknown": "内置能力状态未知。",
    "builtin_skill_registry_available": "内置能力登记可读取。",
    "records_need_manual_review": "存在需要人工复核的记录。",
    "review_count_unavailable": "人工复核记录数量未知。",
    "no_manual_review_records": "没有待人工复核记录。",
    "existing_device_alert_active": "本地记录中有候选事件；不表示硬件故障已确诊。",
    "device_snapshot_unavailable": "没有可用的本地设备状态记录。",
    "device_snapshot_current": "本地设备状态记录可读取。",
}
